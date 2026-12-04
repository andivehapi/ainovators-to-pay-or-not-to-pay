"""A second OCR look for invoices whose IBAN or vendor UID failed the checks.

Only runs when the IBAN is invalid or missing, or the UID is not one of Elsinore's vendors (about
1 invoice in 8 on train). It reads the whole page again, enlarged and black-and-white in three
variants, and accepts strictly:
- an IBAN only with a valid mod-97 check (refused invoices print invalid IBANs on purpose, and
  those stay invalid because no variant can make them valid);
- a UID only if Elsinore knows it AND at least two variants read it identically (fraud invoices
  print a fake UID one digit off a real vendor's; one misread must not turn it into the real one).
"""

import collections
import hashlib
import json
import re

import pytesseract
from PIL import Image, ImageFilter, ImageOps

from . import checks, company, config, uid

OCR_LANGS = "deu+fra+ita+eng"
# IBAN length per country (the vendors' countries in Elsinore's records). RF creditor references
# share the mod-97 check, and random delivery-note text passes it 1 time in 97, so the country
# and its exact length must match too.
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


def plausible_iban(s):
    return (
        bool(s) and IBAN_LENGTH.get(s[:2]) == len(s) and s[2:4].isdigit() and checks.iban_valid(s)
    )


IBAN_IN_TEXT = re.compile(r"\b[A-Z]{2}\s?[0-9O]{2}(?:\s?[A-Z0-9]{2,4}){3,8}\b")


def _variants(page):
    gray = ImageOps.autocontrast(page.convert("L"), cutoff=2)
    big = gray.resize((int(gray.width * 1.5), int(gray.height * 1.5)), Image.LANCZOS)
    yield big.point(lambda v: 255 if v > 180 else 0)
    yield big.filter(ImageFilter.SHARPEN).point(lambda v: 255 if v > 170 else 0)
    yield big.point(lambda v: 255 if v > 200 else 0)


def _ibans(text):
    found = set()
    for m in IBAN_IN_TEXT.findall(text.upper().replace("IBAN", " ")):
        s = re.sub(r"\s", "", m)
        s = s[:2] + s[2:4].replace("O", "0") + s[4:]
        if plausible_iban(s):
            found.add(s)
    return found


def look(path, pages):
    """{"iban": valid IBAN or None, "uid": known UID read twice or None}, cached per file."""
    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    target = config.CACHE / "ocr" / f"{key}.second-look.json"
    if target.exists():
        return json.loads(target.read_text())
    ibans, uids = collections.Counter(), collections.Counter()
    for page in pages:
        for image in _variants(page):
            text = pytesseract.image_to_string(image, lang=OCR_LANGS, config="--psm 6")
            ibans.update(_ibans(text))
            uids.update(set(uid.printed_uids(text)))
    vendors = company.tables()["vendor_by_uid"]
    known = [u for u, n in uids.most_common() if n >= 2 and company.norm_uid(u) in vendors]
    result = {
        "iban": ibans.most_common(1)[0][0] if ibans else None,
        "uid": known[0] if known else None,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result))
    return result


def needed(extraction, results):
    return results.get("iban_valid") is not True or results.get("vendor_known") is not True


def apply(extraction, found, results):
    """Correct only the failing field, and only with what the second look accepted."""
    fixed = extraction.model_copy(deep=True)
    if results.get("iban_valid") is not True and plausible_iban(found.get("iban")):
        fixed.payment.iban = found["iban"]
    if results.get("vendor_known") is not True and found.get("uid"):
        fixed.issuer.uid = found["uid"]
    return fixed
