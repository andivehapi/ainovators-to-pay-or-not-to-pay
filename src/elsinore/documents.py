"""An invoice PDF as text when it has a text layer, otherwise as page images (scans, photos)."""

import base64
import io
import os
import threading

import pypdfium2 as pdfium
import pytesseract
from pypdf import PdfReader

from . import qrcode, uid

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
    import hashlib

    from . import config

    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    target = config.CACHE / "ocr" / f"{key}.txt"
    if target.exists():
        return target.read_text()
    text = ocr(images)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
    return text


def ocr(images):
    """Tesseract (open weights, Apache-2.0) on every page: exact characters for Apertus to read."""
    texts = []
    for number, image in enumerate(images, 1):
        text = pytesseract.image_to_string(image.convert("L"), lang=OCR_LANGS, config="--psm 6")
        texts.append(f"--- page {number} ---\n{text.strip()}")
    return "\n".join(texts)


def to_data_url(image):
    image = image.copy()
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def footer_uid_cached(path, pages):
    """The footer UID pass (uid.footer_uid), once per file content; '' means none found."""
    import hashlib

    from . import company, config

    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    target = config.CACHE / "ocr" / f"{key}.footer-uid.txt"
    if target.exists():
        return target.read_text().strip() or None
    vendors = company.tables()["vendor_by_uid"]
    found = uid.footer_uid(pages, known=lambda u: company.norm_uid(u) in vendors)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(found or "")
    return found


def load(path):
    """{"kind": "text"|"ocr"|"image", "text": str, "images": [...], "qr": {...}, "footer_uid": str}"""
    with _PDF_LOCK:
        text = read_text(path)
        pages = render(path)
    qr = qrcode.decode_images(pages)
    if len(text) >= MIN_TEXT_CHARS:
        doc = {"kind": "text", "text": text, "images": [], "qr": qr, "pages": len(pages)}
    else:
        # MODE=ocr (default): Apertus reads the Tesseract transcript. MODE=image: the images too.
        with_images = os.getenv("MODE", "ocr") == "image"
        doc = {
            "kind": "image" if with_images else "ocr",
            "text": ocr_cached(path, pages),
            "images": [to_data_url(p) for p in pages] if with_images else [],
            "qr": qr,
            "pages": len(pages),
        }
    # Second look at the footer only when the page text shows no UID (about 1 invoice in 5).
    doc["footer_uid"] = None if uid.printed_uids(doc["text"]) else footer_uid_cached(path, pages)
    return doc
