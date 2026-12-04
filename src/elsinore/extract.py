"""Apertus reads the fields as printed; code converts and validates them into InvoiceExtraction."""

import json
import re

from pydantic import ValidationError

from utils.models import InvoiceExtraction

from . import llm, normalize

# What Apertus fills: every value copied as printed, no conversions.
RAW_FIELDS = {
    "number": "invoice number, exactly as printed",
    "issued_on": "issue date, exactly as printed (do NOT reformat)",
    "due_on": "due date / payable by, exactly as printed (do NOT reformat). null if not printed",
    "currency": "billing currency as printed (CHF or EUR)",
    "issuer_name": "legal name of the company that ISSUED the invoice (the vendor, not the customer Elsinore)",
    "issuer_street": "vendor street name WITHOUT house number",
    "issuer_house_number": "vendor house number, as written",
    "issuer_zip": "vendor postal code",
    "issuer_city": "vendor city",
    "issuer_country": "vendor country as ISO code (CH, DE, FR, IT, AT, LI, ...)",
    "issuer_uid": "vendor company identifier (UID / VAT number), exactly as printed",
    "subtotal": "net total before VAT, as printed",
    "total": "gross total to pay, as printed (even if it looks wrong)",
    "iban": "IBAN to pay to, as printed",
    "reference": "payment reference printed with the payment details, as printed",
}

SYSTEM = (
    "You read invoices received by Elsinore Research AG (Basel). The invoice may be in German, "
    "French, Italian or English. Copy each value EXACTLY as printed on the invoice: do not translate, "
    "do not correct errors, do not compute anything, do not reformat dates or amounts. "
    "The issuer is the vendor who sends the invoice, never Elsinore Research AG. "
    "Use null for a value the invoice does not show. Answer with one JSON object only."
)


def _prompt(doc):
    fields = "\n".join(f'- "{k}": {v}' for k, v in RAW_FIELDS.items())
    head = f"Return a JSON object with exactly these keys:\n{fields}"
    if doc["kind"] in ("text", "ocr"):
        return [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"{head}\n\nINVOICE TEXT:\n{doc['text'][:12000]}"},
        ]
    intro = (
        "The invoice is in the page images. Below is also an OCR transcript of the same pages: use it "
        "for exact characters (digits of UID, IBAN, reference, invoice number, amounts, dates), but trust "
        "the image where they differ, for example missing accents in names.\n\nOCR TRANSCRIPT:\n"
        + doc["text"][:12000]
    )
    parts = [{"type": "text", "text": head + "\n\n" + intro}]
    parts += [{"type": "image_url", "image_url": {"url": url}} for url in doc["images"]]
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": parts}]


def _parse_json(text):
    text = text.strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1]) if start >= 0 and end > start else {}


def to_extraction(raw):
    """Raw values -> InvoiceExtraction; a field that fails validation becomes null, never the whole row."""
    street, number = normalize.split_street(
        normalize.clean_text(raw.get("issuer_street")),
        normalize.clean_text(raw.get("issuer_house_number")),
    )
    data = {
        "number": normalize.clean_text(raw.get("number")),
        "issued_on": normalize.to_date(raw.get("issued_on")),
        "due_on": normalize.to_date(raw.get("due_on")),
        "currency": normalize.to_currency(raw.get("currency"))
        or normalize.to_currency(raw.get("total")),
        "issuer": {
            "name": normalize.clean_text(raw.get("issuer_name")),
            "address": {
                "street": street,
                "house_number": number,
                "zip": normalize.clean_text(raw.get("issuer_zip")),
                "city": normalize.clean_text(raw.get("issuer_city")),
                "country": normalize.to_country(raw.get("issuer_country")),
            },
            "uid": normalize.clean_text(raw.get("issuer_uid")),
        },
        "subtotal": normalize.to_amount(raw.get("subtotal")),
        "total": normalize.to_amount(raw.get("total")),
        "payment": {
            "iban": normalize.clean_text(raw.get("iban")),
            "reference": normalize.clean_text(raw.get("reference")),
        },
    }
    try:
        return InvoiceExtraction.model_validate(data)
    except ValidationError as error:
        for problem in error.errors():  # drop only the bad fields
            target = data
            for part in problem["loc"][:-1]:
                target = target.get(part, {}) if isinstance(target, dict) else {}
            if isinstance(target, dict):
                target[problem["loc"][-1]] = None
        return InvoiceExtraction.model_validate(data)


def apply_qr(raw, qr):
    """Code corrects Apertus where the payment QR code holds the exact value.

    Only the payment block is taken from the QR: IBAN, reference, total and currency. Name and
    address stay as Apertus read them from the printed invoice (the scoring compares printed text).
    """
    if not qr:
        return raw
    fixed = dict(raw)
    for key in ("iban", "reference", "currency"):
        if qr.get(key):
            fixed[key] = qr[key]
    if qr.get("total") is not None:
        fixed["total"] = qr["total"]
    return fixed


# A Swiss UID as printed; the OCR may put spaces, dots or a colon around its groups.
UID_PATTERN = re.compile(
    r"CHE[\s\-\u2013\u2014.:]*(\d{3})[\s.\-,]*(\d{3})[\s.\-,]*(\d{3})", re.IGNORECASE
)
ELSINORE_UID = "CHE030006295"  # the customer's own number, printed on every invoice


def printed_uids(text):
    """Vendor UIDs printed in the text; Elsinore's own number (and one-digit misreads of it) left out."""
    found = []
    for groups in UID_PATTERN.findall(text or ""):
        uid = "CHE-{}.{}.{}".format(*groups)
        digits = uid.replace("-", "").replace(".", "")
        if sum(a != b for a, b in zip(digits, ELSINORE_UID)) > 1 and uid not in found:
            found.append(uid)
    return found


def apply_printed_uid(raw, text):
    """Code corrects Apertus: a UID found verbatim in the printed text beats Apertus's reading.

    Measured on train (400): UID right 66.5% (Apertus) -> 84.5% (printed text). Among several,
    prefer one that exists in Elsinore's vendors, then one with a valid check digit. A printed
    UID is never replaced by a similar database UID: 11 refused train invoices print a fake UID
    one digit off a real vendor's, and correcting it would hide the fraud.
    """
    from . import checks, company

    candidates = printed_uids(text)
    if not candidates:
        return raw
    vendors = company.tables()["vendor_by_uid"]
    in_db = [u for u in candidates if company.norm_uid(u) in vendors]
    valid = [u for u in candidates if checks.uid_valid(u)]
    fixed = dict(raw)
    fixed["issuer_uid"] = (in_db or valid or candidates)[0]
    return fixed


def extract(doc, model=None):
    """Returns (InvoiceExtraction, raw dict from Apertus)."""
    raw = {}
    for attempt in range(2):
        text = llm.chat(_prompt(doc), model=model, use_cache=(attempt == 0))
        try:
            raw = _parse_json(text)
            break
        except json.JSONDecodeError:
            raw = {}
    corrected = apply_printed_uid(apply_qr(raw, doc.get("qr")), doc.get("text"))
    return to_extraction(corrected), raw
