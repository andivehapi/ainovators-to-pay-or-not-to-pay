"""An invoice PDF as text when it has a text layer, otherwise as page images (scans, photos)."""

import base64
import hashlib
import io
import json
import os
import threading

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageOps, ImageSequence
from pypdf import PdfReader

from . import config, qrcode
from .storage import write_atomic

# pdfium (and pypdf on the same file) is not thread-safe: PDF work runs one at a time,
# while the model calls still run in parallel.
_PDF_LOCK = threading.Lock()

MIN_TEXT_CHARS = 80  # less than this means a scan or a photo
MAX_SIDE = 1600


def read_text(path):
    try:
        reader = PdfReader(str(path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
    except Exception:  # noqa: BLE001 - a broken PDF falls back to its image
        return ""


def render(path, max_pages=4, scale=3.0):
    """Every page (up to max_pages) as a PIL image, sharp enough for the QR code."""
    pdf = pdfium.PdfDocument(str(path))
    return [
        pdf[i].render(scale=scale).to_pil().convert("RGB") for i in range(min(len(pdf), max_pages))
    ]


OCR_LANGS = "deu+fra+ita+eng"


def ocr_cached(path, images):
    """OCR once per file content; later runs read cache/ocr/ (same text, so the same submission)."""
    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    target = config.CACHE / "ocr" / f"{key}.txt"
    if target.exists():
        text = target.read_text(errors="replace")
        if "�" not in text and any(
            ch.isalnum()
            for line in text.splitlines()
            if not line.startswith("--- page")
            for ch in line
        ):
            return text
    texts, layout = [], []
    for number, image in enumerate(images, 1):
        gray = image.convert("L")
        words, quality = recognize(gray, 6)
        if quality < 60:
            alternate, score = recognize(ImageOps.autocontrast(gray), 3)
            if score > quality:
                words = alternate
        lines = {}
        for word in words:
            lines.setdefault(tuple(word["line"]), []).append(word["text"])
        page_text = "\n".join(" ".join(line) for line in lines.values())
        texts.append(f"--- page {number} ---\n{page_text}")
        layout.append(words)
    text = "\n".join(texts)
    write_atomic(target.with_suffix(".json"), json.dumps(layout, ensure_ascii=False))
    write_atomic(target, text)
    return text


def recognize(image, segmentation):
    data = pytesseract.image_to_data(
        image,
        lang=OCR_LANGS,
        config=f"--psm {segmentation}",
        output_type=pytesseract.Output.DICT,
        timeout=120,
    )
    words = [
        {
            "text": word,
            "confidence": float(data["conf"][i]),
            "line": [data[k][i] for k in ("block_num", "par_num", "line_num")],
            "box": [data[k][i] for k in ("left", "top", "width", "height")],
        }
        for i, word in enumerate(data["text"])
        if word.strip()
    ]
    quality = sum(w["confidence"] for w in words) / max(1, len(words))
    return words, quality if len(words) >= 12 else 0


def to_data_url(image):
    image = image.copy()
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def load(path):
    """{"kind": "text"|"image", "text": str, "images": [data urls]}"""
    mode = os.getenv("MODE", "ocr")
    key = hashlib.sha256(path.read_bytes()).hexdigest()
    cached = config.CACHE / "documents-v1" / f"{key}.json"
    if mode != "image" and cached.exists():
        try:
            doc = json.loads(cached.read_text())
            if doc["text"].strip() and doc["pages"] > 0:
                return doc
        except (ValueError, KeyError, TypeError):
            pass
    if path.suffix.lower() == ".pdf":
        with _PDF_LOCK:
            text = read_text(path)
            pages = render(path)
    else:
        text = ""
        with Image.open(path) as source:
            pages = [
                ImageOps.exif_transpose(frame).convert("RGB")
                for frame in ImageSequence.Iterator(source)
            ]
    qr = qrcode.decode_images(pages)
    scanned = len(text) < MIN_TEXT_CHARS
    with_images = scanned and mode == "image"
    doc = {
        "kind": ("image" if with_images else "ocr") if scanned else "text",
        "text": ocr_cached(path, pages) if scanned else text,
        "images": [to_data_url(p) for p in pages] if with_images else [],
        "qr": qr,
        "pages": len(pages),
    }
    if not with_images:
        write_atomic(cached, json.dumps(doc, ensure_ascii=False))
    return doc
