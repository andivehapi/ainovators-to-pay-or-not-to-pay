"""Apertus reads the fields as printed; code converts and validates them into InvoiceExtraction."""

import json
import re

from pydantic import ValidationError

from utils.models import InvoiceExtraction

from . import llm, normalize, reference, uid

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
INVOICE_NUMBER_LABEL = re.compile(
    r"\b(?:invoice\s*(?:no\.?|number|#)|inv\.?\s*no\.?|"
    r"rechnungs(?:nummer|nr\.?)|fattura\s*(?:n\.?|nr\.?|numero)|"
    r"facture\s*(?:n[°o]?|num[eé]ro)|num[eé]ro\s+de\s+facture)(?=\s|:|$)",
    re.IGNORECASE,
)
DUE_DATE_LABEL = re.compile(
    r"\b(?:payable\s+by|pay\s+by|due\s+(?:date|by)|date\s+due|"
    r"f[aä]llig(?:keitsdatum|\s+am)?|zu\s+zahlen\s+bis|"
    r"data\s+(?:di\s+)?scadenza|pagare\s+entro|"
    r"date\s+d['’]échéance|date\s+d['’]echeance|échéance|echeance)\b",
    re.IGNORECASE,
)
GROSS_TOTAL_LABEL = re.compile(
    r"\b(?:total\s+(?:due|payable|to\s+pay|gross|ttc)|amount\s+due|"
    r"gross\s+total|grand\s+total|invoice\s+total|"
    r"montant\s+(?:total|à\s+payer|a\s+payer)|net\s+à\s+payer|net\s+a\s+payer|"
    r"total\s+ttc|gesamtbetrag|rechnungsbetrag|endbetrag|zu\s+zahlen|"
    r"totale(?:\s+(?:da\s+pagare|fattura))?|importo\s+totale|"
    r"importe\s+total|total)\b",
    re.IGNORECASE,
)
NET_TOTAL_LABEL = re.compile(
    r"\b(?:net\s+(?:amount|total)|netto|subtotal|sub-total|sous-total|"
    r"total\s+(?:net|ht)|montant\s+hors\s+taxes|imponibile)\b",
    re.IGNORECASE,
)
MONEY_TOKEN = re.compile(
    r"(?<!\d)(?:\d{1,3}(?:[ ’'.,]\d{3})+|\d+)(?:[.,]\d{2}|[.,][-–])?(?!\d)"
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


def invoice_number_from_text(text):
    """Read an invoice number adjacent to an explicit invoice-number label."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        labels = list(INVOICE_NUMBER_LABEL.finditer(line))
        if not labels:
            continue
        label = labels[-1]
        after_label = line[label.end() :]
        tokens = _NUMBER_TOKEN.findall(after_label)
        if tokens:
            return {"value": tokens[0], "label": label.group(0), "printed_value": tokens[0]}

        next_line = next((candidate.strip() for candidate in lines[index + 1 :] if candidate.strip()), "")
        without_dates = DATE_TOKEN.sub(" ", next_line)
        tokens = _NUMBER_TOKEN.findall(without_dates)
        if tokens:
            return {"value": tokens[-1], "label": label.group(0), "printed_value": tokens[-1]}
    return None


def due_date_from_text(text):
    """Read a due date only when an explicit payment-date label precedes it."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        labels = list(DUE_DATE_LABEL.finditer(line))
        if not labels:
            continue
        label = labels[-1]
        dates = list(DATE_TOKEN.finditer(line[label.end() :]))
        if not dates:
            next_line = next((candidate.strip() for candidate in lines[index + 1 :] if candidate.strip()), "")
            dates = list(DATE_TOKEN.finditer(next_line))
        for match in dates:
            printed = match.group(0)
            parsed = normalize.to_date(printed)
            if parsed:
                return {"value": printed, "label": label.group(0), "printed_value": printed}
    return None


def gross_total_from_text(text):
    """Read a gross total on a line carrying an explicit total label."""
    for line in text.splitlines():
        if NET_TOTAL_LABEL.search(line):
            continue
        labels = list(GROSS_TOTAL_LABEL.finditer(line))
        for label in reversed(labels):
            amounts = list(MONEY_TOKEN.finditer(line[label.end() :]))
            if not amounts:
                continue
            printed = amounts[0].group(0).strip()
            amount = normalize.to_amount(printed)
            if amount is not None:
                return {"value": amount, "label": label.group(0), "printed_value": printed}
    return None


def recover_labeled_fields(raw, text):
    """Recover key invoice fields only from nearby, explicit OCR labels."""
    fixed = dict(raw)
    evidence = {}

    number = invoice_number_from_text(text)
    if number:
        fixed["number"] = number["value"]
        evidence["number"] = number

    if not normalize.to_date(fixed.get("due_on")):
        due_date = due_date_from_text(text)
        if due_date:
            fixed["due_on"] = due_date["value"]
            evidence["due_on"] = due_date

    if normalize.to_amount(fixed.get("total")) is None:
        total = gross_total_from_text(text)
        if total:
            fixed["total"] = total["printed_value"]
            evidence["total"] = total

    return fixed, evidence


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

    Payment block: IBAN, reference, total, currency. Vendor name and structured address too:
    on train the QR name equals the printed name on 269 of 269 invoices and the QR address all
    five parts on 235 of 235, while OCR loses accents ("Sàrl" -> "Sarl") and misreads letters.
    """
    if not qr:
        return raw
    fixed = dict(raw)
    for key in ("iban", "reference", "currency"):
        if qr.get(key):
            fixed[key] = qr[key]
    if qr.get("total") is not None:
        fixed["total"] = qr["total"]
    if qr.get("name"):
        fixed["issuer_name"] = qr["name"]
    if qr.get("source") == "SPC" and qr.get("street"):
        for key in ("street", "house_number", "zip", "city", "country"):
            fixed[f"issuer_{key}"] = qr.get(key)
    return fixed


_NUMBER_TOKEN = re.compile(r"[A-Za-z]{0,4}[-/]?\d[\w/\-.]*\d|\d+")


def _shape(value):
    return re.sub(r"\d", "9", value)


def clean_number(raw, qr):
    """The invoice number alone, without the words around it.

    1. The QR message line ("Facture 2025-0025"): its last number is the invoice number on
       249 of 249 train invoices with a message.
    2. Otherwise the part of Apertus's reading with the shape of the vendor's earlier invoice
       numbers in paid_invoices (all 253 train invoices of known vendors follow their shape).
    3. Otherwise the longest number-like part. Apertus often added "RECHNUNGS-NR." or
       "Elsinore Research AG" to the number.
    """
    from . import company

    message = (qr or {}).get("message") or ""
    tokens = _NUMBER_TOKEN.findall(message)
    if tokens:
        return {**raw, "number": tokens[-1]}
    value = raw.get("number")
    if not value:
        return raw
    tokens = _NUMBER_TOKEN.findall(str(value))
    if not tokens:
        return {**raw, "number": None}
    db = company.tables()
    vendor = db["vendor_by_uid"].get(company.norm_uid(raw.get("issuer_uid")))
    shapes = (
        {_shape(p["invoice_number"]) for p in db["paid_by_vendor"].get(vendor["vendor_key"], [])}
        if vendor
        else set()
    )
    fitting = [t for t in tokens if _shape(t) in shapes]
    if shapes and not fitting:
        # A known vendor's numbers always follow its format (253/253 on train). A reading that does
        # not fit is a date, an order or delivery number: the invoice prints no number (5/5 on train).
        return {**raw, "number": None}
    return {**raw, "number": (fitting or sorted(tokens, key=len, reverse=True))[0]}


_TERMS = re.compile(r"(\d{1,3})\s*(?:Tage|Tagen|jours|giorni|days|gg\.?)\b", re.IGNORECASE)


def due_from_terms(raw, text):
    """No printed due date, but payment terms ("innert 30 Tagen", "30 jours", "30 giorni"):
    due date = issue date + those days. Right on 21 of the 22 such train invoices.
    With several terms (e.g. a discount period and the net period) the longest one is used.
    """
    from datetime import date, timedelta

    if raw.get("due_on") and normalize.to_date(raw.get("due_on")):
        return raw
    issued = normalize.to_date(raw.get("issued_on"))
    days = [int(d) for d in _TERMS.findall(text or "") if 0 < int(d) <= 120]
    if not issued or not days:
        return raw
    due = date.fromisoformat(issued) + timedelta(days=max(days))
    return {**raw, "due_on": due.isoformat()}


def repair_subtotal(raw):
    """A subtotal read without its decimal separator ("66215050" for 662'150.50) is 100x too big.

    Seen on 3 paid train invoices; it made the net larger than the gross total. Divided by 100
    only if no separator was read and the result then fits below the total within 8.1% VAT.
    """
    sub, total = normalize.to_amount(raw.get("subtotal")), normalize.to_amount(raw.get("total"))
    text = str(raw.get("subtotal") or "")
    if sub is None or total is None or sub <= total or re.search(r"[.,]", text):
        return raw
    fixed = round(sub / 100, 2)
    if total / 1.0815 - 0.01 <= fixed <= total + 0.005:
        return {**raw, "subtotal": fixed}
    return raw


def require_printed_total(raw, doc):
    """A gross total not in the QR code must appear as digits in the printed text.

    Some invoices print the total label with an empty amount ("Totale da pagare", "Amount due"),
    and Apertus then calculated a total although told to copy. On train: 13 of 14 such totals were
    not printed (the true answer is null, and the invoice is refused). Cost: 3 paid invoices
    whose printed total OCR damaged beyond one digit.
    """
    if (doc.get("qr") or {}).get("total") is not None:
        return raw
    total = normalize.to_amount(raw.get("total"))
    if total is None:
        return raw
    want = f"{total:.2f}".replace(".", "")
    printed = {
        re.sub(r"\D", "", m) for m in re.findall(r"\d[\d'’.,\s]{0,16}\d", doc.get("text") or "")
    }
    if any(want in digits for digits in printed):
        return raw
    return {**raw, "total": None}


def restore_accents(raw):
    """Without a QR name: take Elsinore's spelling only if the reading differs from it in accents alone.

    "Bugnon Sarl" -> "Bugnon Sàrl" (11 of 11 right on train). A difference in letters is kept,
    because invoices print typos ("Placement Schitlz") and the scoring wants them as printed.
    """
    import unicodedata

    from . import company

    vendor = company.tables()["vendor_by_uid"].get(company.norm_uid(raw.get("issuer_uid")))
    name = raw.get("issuer_name")
    if not vendor or not vendor["name"] or not name:
        return raw

    def plain(s):
        s = " ".join(str(s).lower().split())
        return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()

    if plain(name) == plain(vendor["name"]):
        return {**raw, "issuer_name": vendor["name"]}
    return raw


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
    if not (doc.get("qr") or {}).get("name"):
        corrected = restore_accents(corrected)
    corrected = clean_number(corrected, doc.get("qr"))
    corrected, _ = recover_labeled_fields(corrected, doc.get("text") or "")
    corrected = due_from_terms(corrected, doc.get("text"))
    corrected = require_printed_total(corrected, doc)
    corrected = repair_subtotal(corrected)
    # Only a reference with valid check digits counts (train: all 260 printed ones are valid).
    corrected["reference"] = reference.choose(doc.get("qr"), raw.get("reference"), doc.get("text"))
    return to_extraction(corrected), raw
