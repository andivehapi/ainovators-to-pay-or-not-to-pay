"""Apertus reads the fields as printed; code converts and validates them into InvoiceExtraction."""

import json
import re

from pydantic import ValidationError

from utils.models import InvoiceExtraction

from . import llm, normalize, uid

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

ISSUE_DATE_LABEL = re.compile(
    r"\b(?:data\s+(?:di\s+)?(?:emissione|fattura|documento)"
    r"|date\s+(?:d['’]émission|d['’]emission|de\s+facture|of\s+issue|issued)"
    r"|invoice\s+date|ausstellungsdatum|rechnungsdatum)\b",
    re.IGNORECASE,
)
DATE_FIELD_MARKER = re.compile(
    r"\b(?:data|date|datum|fecha)\b", re.IGNORECASE
)
DATE_TOKEN = re.compile(
    r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{1,2}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{2,4}"
    r"|\d{1,2}\.?\s+[A-Za-zÀ-ÿ.]+\s+\d{4}"
    r"|[A-Za-zÀ-ÿ]+\s+\d{1,2},?\s+\d{4})\b"
)


def issue_date_from_text(text):
    """Read an issue date only when it follows an explicit invoice-date label."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        labels = list(ISSUE_DATE_LABEL.finditer(line))
        if not labels:
            continue
        label = labels[-1]
        direct = [match for match in DATE_TOKEN.finditer(line[label.end() :])]
        if direct:
            date_match = direct[0]
            printed = date_match.group(0)
            parsed = normalize.to_date(printed)
            if parsed:
                return {"date": parsed, "label": label.group(0), "printed_date": printed}

        next_line = next((candidate.strip() for candidate in lines[index + 1 :] if candidate.strip()), "")
        dates = list(DATE_TOKEN.finditer(next_line))
        if dates:
            # OCR often puts table headings on one line and their values below. Match the
            # corresponding date column instead of taking the first date (often order date).
            prior_date_columns = len(list(DATE_FIELD_MARKER.finditer(line[: label.start()])))
            date_match = dates[min(prior_date_columns, len(dates) - 1)]
            printed = date_match.group(0)
            parsed = normalize.to_date(printed)
            if parsed:
                return {"date": parsed, "label": label.group(0), "printed_date": printed}
    return None


def apply_issue_date_from_text(raw, text):
    """Fill a missing issue date from labeled OCR evidence, preserving model values."""
    if raw.get("issued_on"):
        return raw
    evidence = issue_date_from_text(text)
    if not evidence:
        return raw
    return {**raw, "issued_on": evidence["printed_date"]}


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


printed_uids = uid.printed_uids  # kept here for the tests and older callers


def apply_printed_uid(raw, text, footer=None):
    """Code corrects Apertus: a UID found verbatim in the printed text beats Apertus's reading.

    Measured on train (400): UID right 66.5% (Apertus) -> 84.5% (printed text). Among several,
    prefer one that exists in Elsinore's vendors, then one with a valid check digit. A printed
    UID is never replaced by a similar database UID: 11 refused train invoices print a fake UID
    one digit off a real vendor's, and correcting it would hide the fraud.
    """
    from . import checks, company

    candidates = printed_uids(text)
    if not candidates:
        if not footer:
            return raw
        fixed = dict(raw)
        fixed["issuer_uid"] = (
            footer  # from the footer pass (uid.footer_uid), when the page text had none
        )
        return fixed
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
    raw = apply_issue_date_from_text(raw, doc.get("text", ""))
    corrected = apply_printed_uid(
        apply_qr(raw, doc.get("qr")), doc.get("text"), doc.get("footer_uid")
    )
    return to_extraction(corrected), raw
