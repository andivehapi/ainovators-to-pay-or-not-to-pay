"""The vendor UID as printed: from the page text, and from a second OCR pass on the footer.

Code, not a model, so a printed UID is copied exactly. Measured on train (400):
  Apertus alone 66.5% right -> pattern in the page text 84.5% -> + footer pass (below) higher.
"""

import collections
import re

import pytesseract
from PIL import Image, ImageFilter, ImageOps

# A Swiss UID as printed; the OCR may put spaces, dots or a colon around its groups.
UID_PATTERN = re.compile(r"CHE[\s\-–—.:]*(\d{3})[\s.\-,]*(\d{3})[\s.\-,]*(\d{3})", re.IGNORECASE)
ELSINORE_UID = "CHE030006295"  # the customer's own number, printed on every invoice
OCR_LANGS = "deu+fra+ita+eng"


def printed_uids(text):
    """Vendor UIDs in the text; Elsinore's own number (and one-digit misreads of it) left out."""
    found = []
    for groups in UID_PATTERN.findall(text or ""):
        uid = "CHE-{}.{}.{}".format(*groups)
        digits = uid.replace("-", "").replace(".", "")
        if sum(a != b for a, b in zip(digits, ELSINORE_UID)) > 1 and uid not in found:
            found.append(uid)
    return found


def _footer_variants(page):
    """The bottom 40% of a page, enlarged and turned black-and-white three ways.

    On phone photos the footer is small light-grey text in several columns, which a whole-page
    OCR skips. Thresholds 180/200 and sharpen+170 read it; 150 misread digits in testing.
    """
    width, height = page.size
    gray = ImageOps.autocontrast(
        page.crop((0, int(height * 0.6), width, height)).convert("L"), cutoff=2
    )
    big = gray.resize((gray.width * 2, gray.height * 2), Image.LANCZOS)
    yield big.point(lambda v: 255 if v > 180 else 0)
    yield big.filter(ImageFilter.SHARPEN).point(lambda v: 255 if v > 170 else 0)
    yield big.point(lambda v: 255 if v > 200 else 0)


def footer_uid(pages, known):
    """A UID read in the footers, only if Elsinore knows it or two variants read it identically.

    That rule kept every pick right on the 88 train invoices whose page text showed no UID
    (49 right instead of 5). Returns None when unsure, so Apertus's reading stays.
    """
    votes = collections.Counter()
    for page in pages:
        for image in _footer_variants(page):
            text = pytesseract.image_to_string(image, lang=OCR_LANGS, config="--psm 6")
            votes.update(set(printed_uids(text)))
    in_db = [u for u in votes if known(u)]
    agreed = [u for u, n in votes.most_common() if n >= 2]
    return (in_db or agreed or [None])[0]
