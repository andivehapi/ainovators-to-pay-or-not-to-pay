"""Text lines from PaddleOCR's word boxes, in the same format as the Tesseract transcripts.

PaddleOCR returns each piece of text with its polygon, but no lines. The scans are tilted by a
few degrees, so words of one printed line have different y values. This module:

1. measures the page tilt: the median angle of the top edges of all boxes wider than 60 px;
2. rotates every box centre by minus that angle;
3. puts a word on the line whose mean centre is within half a word height of its own;
4. keeps a value between the two lines of its label with that label ("DATA" / "11 giugno 2025" /
   "EMISSIONE" becomes "DATA EMISSIONE 11 giugno 2025");
5. pairs a row of headings with the row of values under it when they line up
   ("Date of issue: 2026-01-18; Pay by: 2026-01-28").

Pure Python with no PaddleOCR import, so the pipeline and the tests use it without the OCR
environment. `ocr/paddle_ocr.py` runs the OCR and calls `transcript()`.
"""

import math
import re

DATE_HEADER = re.compile(
    r"dat|date|datum|data|f[äa]llig|[ée]ch[ée]ance|scadenza|due|pay by|zahlbar|issue|emissione",
    re.IGNORECASE,
)
DATE_VALUE = re.compile(r"\d{1,4}[./-]\d{1,2}[./-]\d{2,4}")


def page_angle(polys):
    """Median angle (radians) of the top edges of boxes wider than 60 px; 0 without any."""
    angles = []
    for p in polys:
        (x0, y0), (x1, y1) = p[0], p[1]
        if x1 - x0 > 60:
            angles.append(math.atan2(y1 - y0, x1 - x0))
    if not angles:
        return 0.0
    angles.sort()
    return angles[len(angles) // 2]


def _words(page):
    a = page_angle(page["polys"])
    c, s = math.cos(a), math.sin(a)
    words = []
    for text, p in zip(page["texts"], page["polys"], strict=False):
        if not text.strip():
            continue
        cx = sum(x for x, _ in p) / 4
        cy = sum(y for _, y in p) / 4
        h = (math.dist(p[0], p[3]) + math.dist(p[1], p[2])) / 2
        w = (math.dist(p[0], p[1]) + math.dist(p[3], p[2])) / 2
        x = cx * c + cy * s
        words.append(
            {"y": -cx * s + cy * c, "x": x, "x0": x - w / 2, "x1": x + w / 2, "h": h, "t": text}
        )
    words.sort(key=lambda w: (w["y"], w["x"]))
    return words


def _group(words):
    """Words into lines: each joins the nearest of the last 6 lines within half a height."""
    lines = []  # {"sy": sum of y, "n": count, "h": tallest word, "words": [...]}
    for wd in words:
        best = None
        for line in lines[-6:]:
            d = abs(wd["y"] - line["sy"] / line["n"])
            if d <= 0.5 * max(wd["h"], line["h"]) and (best is None or d < best[0]):
                best = (d, line)
        if best:
            line = best[1]
            line["sy"] += wd["y"]
            line["n"] += 1
            line["h"] = max(line["h"], wd["h"])
            line["words"].append(wd)
        else:
            lines.append({"sy": wd["y"], "n": 1, "h": wd["h"], "words": [wd]})
    lines.sort(key=lambda line: line["sy"] / line["n"])
    return lines


def join_wrapped_labels(lines):
    """A value printed between the two lines of its label joins that label.

    Only when the two label parts are words without digits, left-aligned, just above and just
    below the value and left of it, their lines have nothing else in the value's column, and
    the value starts with a digit (a date, a number).
    """
    for i in range(1, len(lines) - 1):
        line, above, below = lines[i], lines[i - 1], lines[i + 1]
        if not line["words"] or not above["words"] or not below["words"]:
            continue
        x0 = min(w["x0"] for w in line["words"])
        y = min(w["y"] for w in line["words"])
        h = max(w["h"] for w in line["words"])
        left_a = [w for w in above["words"] if w["x1"] < x0]
        left_b = [w for w in below["words"] if w["x1"] < x0]
        if not left_a or not left_b:
            continue
        if any(w["x0"] >= x0 - 0.5 * h for w in above["words"] + below["words"]):
            continue
        a = max(left_a, key=lambda w: w["x1"])
        b = max(left_b, key=lambda w: w["x1"])
        first = min(line["words"], key=lambda w: w["x"])
        if re.search(r"\d", a["t"] + b["t"]) or not re.search(r"\d", first["t"]):
            continue
        if abs(a["x0"] - b["x0"]) > 0.8 * h or x0 - max(a["x1"], b["x1"]) > 8 * h:
            continue
        if not (0.25 * h < y - a["y"] < 1.2 * h and 0.25 * h < b["y"] - y < 1.2 * h):
            continue
        if b["y"] - a["y"] > 2 * h:
            continue
        above["words"].remove(a)
        below["words"].remove(b)
        a["x"], b["x"] = first["x"] - 2, first["x"] - 1  # the label first, then the value
        line["words"] += [a, b]


def pair_header_row(head, row):
    """'Heading: value; ...' for a row of headings over a row of values, else None.

    Only when the headings have no digits and one names a date, a value is a date, both rows
    have the same number (3 or more) of cells, the values sit just under the headings, and
    every value starts where its heading starts.
    """
    hw = sorted(head["words"], key=lambda w: w["x0"])
    vw = sorted(row["words"], key=lambda w: w["x0"])
    if len(hw) < 3 or len(hw) != len(vw):
        return None
    h = max(w["h"] for w in hw + vw)
    if any(re.search(r"\d", w["t"]) for w in hw):
        return None
    if not DATE_HEADER.search(" ".join(w["t"] for w in hw)):
        return None
    if not any(DATE_VALUE.search(w["t"]) for w in vw):
        return None
    if any(not 0.5 * h < b["y"] - a["y"] < 2.5 * h for a, b in zip(hw, vw, strict=True)):
        return None
    if any(abs(a["x0"] - b["x0"]) > 0.6 * h for a, b in zip(hw, vw, strict=True)):
        return None
    return "; ".join(f"{a['t']}: {b['t']}" for a, b in zip(hw, vw, strict=True))


def lines_from_page(page):
    """One page of PaddleOCR output ({"texts", "polys", ...}) as a list of text lines."""
    lines = _group(_words(page))
    join_wrapped_labels(lines)
    out, i = [], 0
    while i < len(lines):
        if i + 1 < len(lines) and (paired := pair_header_row(lines[i], lines[i + 1])):
            out.append(paired)
            i += 2
            continue
        out.append(lines[i])
        i += 1
    return [
        line
        if isinstance(line, str)
        else " ".join(w["t"] for w in sorted(line["words"], key=lambda w: w["x"]))
        for line in out
        if isinstance(line, str) or line["words"]
    ]


def transcript(pages):
    """All pages, each under '--- page N ---', like the Tesseract transcripts in cache/ocr/."""
    return "\n".join(
        f"--- page {i + 1} ---\n" + "\n".join(lines_from_page(p)) for i, p in enumerate(pages)
    )
