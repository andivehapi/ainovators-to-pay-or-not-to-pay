"""A second OCR look for invoices whose IBAN, UID, total or number failed.

Runs only when the IBAN is invalid or missing, the UID is not a known vendor, the total was
dropped as not printed, or the invoice number is missing. It reads every page again, enlarged
and black-and-white in three variants, and keeps the texts (cache/ocr/<file>.variants.json).
What it may correct, strictly:
- IBAN: a candidate with a known country code, that country's exact length and a valid mod-97
  check, after repairing typical OCR confusions (S/5, O/0, I/1, B/8, Z/2). RF references and
  delivery-note text share the mod-97 check, hence the country and length rule.
- UID: only one Elsinore knows, read identically by two variants (fraud invoices print a fake UID
  one digit off a real vendor's; one misread must not turn it into the real one).
- Total: Apertus's total is restored only if its digits appear in the variant texts. A total
  that Apertus calculated for an invoice with an empty amount is not printed anywhere.
- Number: only for vendors whose number format has a separator ("2025-0056", "0002/2024"), and
  only a single match. Pure digit formats also match postal codes (unsafe on train).
Refusals for a missing IBAN, UID, total or number are real (all refused on train), so missing
values are never filled from Elsinore's records, only read from the page.
"""

import collections
import hashlib
import json
import re

import pytesseract
from PIL import Image, ImageFilter, ImageOps

from . import checks, company, config, normalize, uid
from .normalize import whole_franc_printed

OCR_LANGS = "deu+fra+ita+eng"
IBAN_LENGTH = {
    "CH": 21,
    "LI": 21,
    "DE": 22,
    "AT": 20,
    "FR": 27,
    "MC": 27,
    "IT": 27,
    "SM": 27,
    "BE": 16,
    "LU": 20,
    "NL": 18,
    "IE": 22,
    "ES": 24,
    "PT": 25,
    "FI": 18,
    "MT": 31,
    "GR": 27,
}
IBAN_IN_TEXT = re.compile(r"\b[A-Z]{2}\s?[0-9OSIBZ]{2}(?:\s?[A-Z0-9]{2,4}){3,8}\b")
# Looser, for the second look only: OCR may read the I of IT as 1, or split off the last digit
# ("CH64 1724 1806 3538 6979 1"). The candidate is cut to its country's length and repaired.
IBAN_LOOSE = re.compile(
    r"\b(?:[A-Z]{2}|[0-9][A-Z]|[A-Z][0-9])\s?[0-9OSIBZ]{2}(?:\s?[A-Z0-9]{1,4}){3,9}"
)
_TO_DIGIT = str.maketrans({"O": "0", "S": "5", "I": "1", "L": "1", "B": "8", "Z": "2"})
_NUMBER_TOKEN = re.compile(r"[A-Za-z]{0,4}[-/]?\d[\w/\-.]*\d|\d+")


def plausible_iban(s):
    return (
        bool(s) and IBAN_LENGTH.get(s[:2]) == len(s) and s[2:4].isdigit() and checks.iban_valid(s)
    )


_TO_DIGIT_MAP = {
    "O": "0",
    "D": "0",
    "Q": "0",
    "I": "1",
    "L": "1",
    "Z": "2",
    "A": "4",
    "S": "5",
    "G": "6",
    "T": "7",
    "B": "8",
}
_TO_LETTER_MAP = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "8": "B"}
_ALL_DIGIT_BBAN = {
    "CH",
    "LI",
    "DE",
    "AT",
    "BE",
    "LU",
    "FI",
    "PT",
    "ES",
    "GR",
    "NL",
}  # NL: 4 letters at 4-7


def repair_iban(value):
    """A plausible IBAN from an OCR reading, or None (Gresa's review).

    Letters and digits are swapped only where the IBAN format forces one: letters at 0-1, digits
    at 2-3, and digits in the account part for countries whose account part is all digits
    (NL from position 8). Kept only with a known country, its exact length and a valid mod-97.
    """
    s = re.sub(r"[\s\-]", "", str(value or "")).upper()
    s = s.removeprefix("IBAN")
    if len(s) < 15:
        return None
    if plausible_iban(s):
        return s
    chars = list(s)
    for k in (0, 1):
        if chars[k].isdigit():
            chars[k] = _TO_LETTER_MAP.get(chars[k], chars[k])
    for k in (2, 3):
        if chars[k].isalpha():
            chars[k] = _TO_DIGIT_MAP.get(chars[k], chars[k])
    country = "".join(chars[:2])
    if country in _ALL_DIGIT_BBAN:
        for k in range(8 if country == "NL" else 4, len(chars)):
            if chars[k].isalpha():
                chars[k] = _TO_DIGIT_MAP.get(chars[k], chars[k])
    out = "".join(chars)
    return out if plausible_iban(out) else None


def _repair_cut(match):
    """repair_iban on a loose match cut to the length of its (repaired) country code."""
    s = re.sub(r"\s", "", match)
    country = "".join(_TO_LETTER_MAP.get(c, c) for c in s[:2])
    length = IBAN_LENGTH.get(country)
    return repair_iban(s[:length]) if length and len(s) >= length else None


_IBAN_CANDIDATE = re.compile(r"\b([A-Z]{2}\d{2}(?:\s?[A-Z0-9]){10,30})")


def printed_ibans(text):
    """Every IBAN printed in the text with a known country, its length and valid check digits."""
    found = set()
    for m in _IBAN_CANDIDATE.finditer(text or ""):
        s = re.sub(r"\s", "", m.group(1))
        for cut in range(len(s), 14, -1):  # OCR may glue the next word on
            if plausible_iban(s[:cut]):
                found.add(s[:cut])
                break
    return found


def iban_from_text(iban, text):
    """When our IBAN fails, a valid IBAN printed in the text with the same country code and at most
    2 characters different (Gresa's review). Without the same-country guard an RF reference won once."""
    ours = re.sub(r"\s", "", str(iban or "")).upper()
    if not ours or plausible_iban(ours):
        return None
    found = printed_ibans(text)
    near = [
        f
        for f in found
        if f[:2] == ours[:2] and len(f) == len(ours) and sum(a != b for a, b in zip(f, ours)) <= 2
    ]
    return near[0] if len(near) == 1 else None


def _variants(page):
    gray = ImageOps.autocontrast(page.convert("L"), cutoff=2)
    big = gray.resize((int(gray.width * 1.5), int(gray.height * 1.5)), Image.LANCZOS)
    yield big.point(lambda v: 255 if v > 180 else 0)
    yield big.filter(ImageFilter.SHARPEN).point(lambda v: 255 if v > 170 else 0)
    yield big.point(lambda v: 255 if v > 200 else 0)


def variant_texts(path, pages):
    """OCR texts of the three variants of every page, cached per file content."""
    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    target = config.CACHE / "ocr" / f"{key}.variants.json"
    if target.exists():
        return json.loads(target.read_text())
    texts = [
        pytesseract.image_to_string(v, lang=OCR_LANGS, config="--psm 6")
        for page in pages
        for v in _variants(page)
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(texts, ensure_ascii=False))
    return texts


def _footer_variants(page):
    """The bottom 28% of a page, enlarged 3x: grey, unsharp-masked, and black-and-white at 150.

    Some vendors print their IBAN and UID only in a small light-grey footer line ("IBAN: CH64 1724
    1806 3538 6979 1  UID-Nr.: CHE-873.935.379") that the page OCR and the 1.5x variants skip.
    """
    width, height = page.size
    gray = ImageOps.autocontrast(
        page.crop((0, int(height * 0.72), width, height)).convert("L"), cutoff=2
    )
    big = gray.resize((gray.width * 3, gray.height * 3), Image.LANCZOS)
    yield big
    yield big.filter(ImageFilter.UnsharpMask(3, 200, 2))
    yield big.point(lambda v: 255 if v > 150 else 0)


def footer_texts(path, pages):
    """OCR texts (page modes 6 and 11) of the footer variants of every page, cached per file."""
    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    target = config.CACHE / "ocr" / f"{key}.footer.json"
    if target.exists():
        return json.loads(target.read_text())
    texts = [
        pytesseract.image_to_string(v, lang=OCR_LANGS, config=f"--psm {psm}")
        for page in pages
        for v in _footer_variants(page)
        for psm in (6, 11)
    ]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(texts, ensure_ascii=False))
    return texts


def _digits_apart(a, b):
    da, db = re.sub(r"\D", "", a), re.sub(r"\D", "", b)
    return sum(x != y for x, y in zip(da, db)) if len(da) == len(db) else len(da)


def apply_footer(extraction, footer):
    """IBAN and UID from the footer texts, when the page and the variants gave none that counts.

    UID: a known vendor's UID read at least twice and more often than any UID within two digits
    of it (a fake is one digit off a real vendor's); otherwise a UID with a valid check digit read
    at least three times. IBAN: the known vendor's own IBAN read once, or one IBAN read at least
    twice and more often than any other. Train: Sutter Folien's doc-48a40faeba6f no longer refused,
    no refused invoice paid, no UID or IBAN of the 163 footer-read invoices wrong because of it.
    Test: 3 UIDs corrected (T23 and T29 confirmed on paper by Gresa, doc-a79dbd48bc1f on the
    image), no decision changed.
    """
    fixed = extraction.model_copy(deep=True)
    vendors = company.tables()["vendor_by_uid"]
    if company.norm_uid(fixed.issuer.uid) not in vendors:
        votes = collections.Counter()
        for text in footer:
            votes.update(set(uid.printed_uids(text)) | set(uid.letter_repaired_uids(text)))
        ranked = votes.most_common()
        chosen = None
        for u, n in ranked:
            if company.norm_uid(u) in vendors and n >= 2:
                rival = max(
                    (m for v, m in ranked if v != u and _digits_apart(u, v) <= 2), default=0
                )
                if n > rival:
                    chosen = u
                    break
        if chosen is None:
            chosen = next((u for u, n in ranked if n >= 3 and checks.uid_valid(u)), None)
        if chosen:
            fixed.issuer.uid = chosen
    if not checks.iban_valid(fixed.payment.iban):
        votes = collections.Counter()
        for text in footer:
            upper = text.upper().replace("IBAN", " ")
            votes.update(
                {c for m in IBAN_IN_TEXT.findall(upper) if (c := repair_iban(m))}
                | {c for m in IBAN_LOOSE.findall(upper) if (c := _repair_cut(m))}
            )
        vendor = vendors.get(company.norm_uid(fixed.issuer.uid))
        own = company.norm_iban(vendor["iban"]) if vendor and vendor.get("iban") else None
        top = votes.most_common(2)
        if own and votes.get(own):
            fixed.payment.iban = own
        elif top and top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]):
            fixed.payment.iban = top[0][0]
    return fixed


def _one_digit_apart(a, b):
    """Two UIDs (CHE-ddd.ddd.ddd) whose 9 digits differ in exactly one place."""
    da, db = re.sub(r"\D", "", a), re.sub(r"\D", "", b)
    return len(da) == len(db) and sum(x != y for x, y in zip(da, db)) == 1


def needed(extraction, results, raw):
    return (
        results.get("iban_valid") is not True
        or results.get("vendor_known") is not True
        or (extraction.total is None and normalize.to_amount(raw.get("total")) is not None)
        or extraction.number is None
    )


def apply(extraction, texts, results, raw):
    """Correct only the failing fields, and only with what the second look accepts."""
    fixed = extraction.model_copy(deep=True)
    if results.get("iban_valid") is not True:
        ibans = collections.Counter()
        for text in texts:
            upper = text.upper().replace("IBAN", " ")
            ibans.update(
                {c for m in IBAN_IN_TEXT.findall(upper) if (c := repair_iban(m))}
                | {c for m in IBAN_LOOSE.findall(upper) if (c := _repair_cut(m))}
            )
        if ibans:
            fixed.payment.iban = ibans.most_common(1)[0][0]
    vendors = company.tables()["vendor_by_uid"]
    if results.get("vendor_known") is not True:
        votes = collections.Counter()
        for text in texts:
            votes.update(set(uid.printed_uids(text)))

        # Two readings, or one with a valid check digit when the first pass found no UID at all.
        # Not one when it found another UID, or when a variant read a UID one digit away: then a
        # fake may be printed, and a variant could misread its odd digit into the real vendor's.
        def single_ok(u):
            return (
                extraction.issuer.uid is None
                and checks.uid_valid(u)
                and not any(_one_digit_apart(u, other) for other in votes)
            )

        known = [
            u
            for u, n in votes.most_common()
            if company.norm_uid(u) in vendors and (n >= 2 or single_ok(u))
        ]
        if known:
            fixed.issuer.uid = known[0]
    apertus_total = normalize.to_amount(raw.get("total"))
    if fixed.total is None and apertus_total is not None:
        want = f"{apertus_total:.2f}".replace(".", "")
        printed = {
            re.sub(r"\D", "", m) for t in texts for m in re.findall(r"\d[\d'’.,\s]{0,16}\d", t)
        }
        equals_net = fixed.subtotal is not None and abs(apertus_total - fixed.subtotal) < 0.005
        if (
            any(want in digits for digits in printed)
            or any(whole_franc_printed(apertus_total, t) for t in texts)
        ) and not (
            # A total equal to the net needs a total line (R12: only "Imponibile" prints it).
            equals_net and not any(normalize.on_total_line(t, apertus_total) for t in texts)
        ):
            fixed.total = apertus_total
    if fixed.number is None:
        vendor = vendors.get(company.norm_uid(fixed.issuer.uid))
        history = company.tables()["paid_by_vendor"].get(vendor["vendor_key"], []) if vendor else []
        shapes = {re.sub(r"\d", "9", p["invoice_number"]) for p in history}
        if shapes and all(re.search(r"[^9]", s) for s in shapes):
            found = {
                t
                for text in texts
                for t in _NUMBER_TOKEN.findall(text)
                if re.sub(r"\d", "9", t) in shapes
            }
            if len(found) == 1:
                fixed.number = found.pop()
    return fixed
