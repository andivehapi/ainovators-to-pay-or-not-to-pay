"""An invoice PDF as text when it has a text layer, otherwise as page images (scans, photos)."""

import base64
import functools
import hashlib
import io
import json
import os
import threading
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from pypdf import PdfReader

from . import config, qrcode, uid

# pdfium (and pypdf on the same file) is not thread-safe: PDF work runs one at a time,
# while the model calls still run in parallel.
_PDF_LOCK = threading.Lock()

MIN_TEXT_CHARS = 80  # less than this means a scan or a photo
MAX_SIDE = 1600
MAX_PAGES = 4


def _json(value):
    return json.dumps(value, ensure_ascii=False)


class Pdf:
    """One invoice file: its cache key, computed once, and its page images, rendered only when a
    result is not cached yet (a rerun from the caches renders nothing)."""

    def __init__(self, path):
        self.path = Path(path)
        self._pages = None

    @functools.cached_property
    def key(self):
        return hashlib.sha256(self.path.read_bytes()).hexdigest()[:24]

    @property
    def pages(self):
        if self._pages is None:
            with _PDF_LOCK:
                self._pages = render(self.path)
        return self._pages

    @property
    def page_count(self):
        if self._pages is not None:
            return len(self._pages)
        with _PDF_LOCK:
            return min(len(pdfium.PdfDocument(str(self.path))), MAX_PAGES)

    def cached(self, suffix, compute, encode=_json, decode=json.loads):
        """compute() once per file content; later runs read cache/ocr/<key><suffix>."""
        target = config.CACHE / "ocr" / f"{self.key}{suffix}"
        if target.exists():
            return decode(target.read_text())
        value = compute()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(encode(value))
        return value


def read_text(path):
    try:
        reader = PdfReader(str(path))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
    except Exception:  # noqa: BLE001 - a broken PDF falls back to its image
        return ""


def render(path, max_pages=MAX_PAGES, scale=3.0):
    """Every page (up to max_pages) as a PIL image, sharp enough for the QR code."""
    pdf = pdfium.PdfDocument(str(path))
    return [
        pdf[i].render(scale=scale).to_pil().convert("RGB") for i in range(min(len(pdf), max_pages))
    ]


OCR_LANGS = "deu+fra+ita+eng"


def ocr_cached(pdf):
    """The page transcript, once per file content (same text, so the same submission)."""
    return pdf.cached(".txt", lambda: ocr(pdf.pages), encode=str, decode=str)


def ocr(images):
    """Tesseract (open weights, Apache-2.0) on every page: exact characters for Apertus to read."""
    texts = []
    for number, image in enumerate(images, 1):
        text = pytesseract.image_to_string(image.convert("L"), lang=OCR_LANGS, config="--psm 6")
        texts.append(f"--- page {number} ---\n{text.strip()}")
    return "\n".join(texts)


def qr_cached(pdf):
    """The payment QR code (qrcode.decode_images), once per file content; null means none."""
    return pdf.cached(".qr.json", lambda: qrcode.decode_images(pdf.pages))


def to_data_url(image):
    image = image.copy()
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def footer_uid_cached(pdf):
    """The footer UID pass (uid.footer_uid), once per file content; '' means none found."""
    from . import company

    def find():
        vendors = company.tables()["vendor_by_uid"]
        return uid.footer_uid(pdf.pages, known=lambda u: company.norm_uid(u) in vendors)

    return pdf.cached(
        ".footer-uid.txt",
        find,
        encode=lambda found: found or "",
        decode=lambda text: text.strip() or None,
    )


def load(pdf):
    """{"kind": "text"|"ocr"|"image", "text": str, "images": [...], "qr": {...}, "footer_uid": str}

    `pdf` is a Pdf or a path.
    """
    if not isinstance(pdf, Pdf):
        pdf = Pdf(pdf)
    with _PDF_LOCK:
        text = read_text(pdf.path)
    qr = qr_cached(pdf)
    if len(text) >= MIN_TEXT_CHARS:
        doc = {"kind": "text", "text": text, "images": [], "qr": qr, "pages": pdf.page_count}
    else:
        # MODE=ocr (default): Apertus reads the transcript. MODE=image: the page images too.
        with_images = os.getenv("MODE", "ocr") == "image"
        doc = {
            "kind": "image" if with_images else "ocr",
            "text": ocr_cached(pdf),
            "images": [to_data_url(p) for p in pdf.pages] if with_images else [],
            "qr": qr,
            "pages": pdf.page_count,
        }
    # Second look at the footer only when the page text shows no UID (about 1 invoice in 5).
    doc["footer_uid"] = None if uid.printed_uids(doc["text"]) else footer_uid_cached(pdf)
    return doc
