"""Apertus reads the fields as printed; code converts and validates them into InvoiceExtraction."""

import json
import re

from pydantic import ValidationError

from utils.models import InvoiceExtraction

from . import llm, normalize, reference, uid, vat, vat_amount
from .company import norm_iban as company_norm_iban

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
DATE_FIELD_MARKER = re.compile(r"\b(?:data|date|datum|fecha)\b", re.IGNORECASE)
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

        next_line = next(
            (candidate.strip() for candidate in lines[index + 1 :] if candidate.strip()), ""
        )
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


def issue_date_from_terms(raw, text):
    """The issue date must agree with the printed due date and payment term: issue date plus
    the term ("10 giorni netti") gives the due date. When Apertus's date does not, and a date
    after a date label ("DATA 17.09.25") does, that date is the issue date. On train this fires
    once: Apertus took the delivery date of the first item line (13.09.25) instead of the
    labelled 17.09.25, due 27.09.25 at 10 days.
    """
    from datetime import date, timedelta

    issued = normalize.to_date(raw.get("issued_on"))
    due = normalize.to_date(raw.get("due_on"))
    days = [int(d) for d in _TERMS.findall(text or "") if 0 < int(d) <= 120]
    if not issued or not due or not days:
        return raw
    term = timedelta(days=max(days))
    if date.fromisoformat(issued) + term == date.fromisoformat(due):
        return raw
    wanted = (date.fromisoformat(due) - term).isoformat()
    for line in text.splitlines():
        for match in DATE_TOKEN.finditer(line):
            if normalize.to_date(match.group(0)) == wanted and DATE_FIELD_MARKER.search(
                line[: match.start()]
            ):
                return {**raw, "issued_on": match.group(0)}
    return raw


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


NET_LABEL = re.compile(
    r"sub-?\s?totale?|sous-total|zwischensumme|nettosumme|summe\s+netto|imponibile|"
    r"totale?\s+(?:excl|exkl|ohne|hors|net|netto|ht\b|escl|iva\s+escl)|"
    r"net(?:to)?\s*(?:total|betrag|summe|amount)|montant\s+(?:ht|hors|net)",
    re.IGNORECASE,
)
LABEL_MONEY = re.compile(rf"(?<![\d.,'’])({vat.MONEY})(?![\d])")


def net_from_label(raw, doc):
    """Apertus sometimes copies the base of one VAT rate from a VAT summary as the net total.

    When the net read does not balance (a VAT above 8.1%, or no printed VAT amount explains
    total - net), take an amount printed after a net-total label ("Subtotal", "Total exkl.
    MWST", "SUBTOTALE", "Total HT") if it does balance: total - amount is a printed VAT amount
    (or a sum of 2 to 4) and at most 8.1% of it. Only a unique such amount is taken; an
    invoice whose printed numbers really do not add up has no such amount and stays refused.
    """
    text = doc.get("text") or ""
    net = normalize.to_amount(raw.get("subtotal"))
    total = normalize.to_amount(raw.get("total"))
    if total is None or (net is not None and total - net <= 0.005):
        return raw

    def balances(a):
        return 0 < total - a <= 0.0815 * a + 0.01 and vat_amount.explained(text, a, total)

    if net is not None and balances(net):
        return raw
    found = set()
    for line in text.splitlines():
        for label in NET_LABEL.finditer(line):
            for m in LABEL_MONEY.finditer(line, label.end()):
                try:
                    a = float(vat._money(m.group(1)))
                except (ArithmeticError, ValueError):
                    continue
                if (net is None or abs(a - net) > 0.005) and balances(a):
                    found.add(round(a, 2))
    if len(found) == 1:
        return {**raw, "subtotal": found.pop()}
    return raw


NET_LABEL_TAIL = r"(?:\.?\s*(?:MWST|MwSt|VAT|TVA|IVA|USt))?"
LABELLED_NET = re.compile(
    rf"(?:{NET_LABEL.pattern}){NET_LABEL_TAIL}\s*:?\s*(?:CHF|EUR|€|Fr\.)?\s*"
    rf"(?<![\d.,'’])({vat.MONEY})(?![\d%])",
    re.IGNORECASE,
)


def labelled_net(raw, doc):
    """The net total is what the invoice prints right after its label ("Imponibile 6'804.-",
    "Subtotal CHF 1'200.00", "Total exkl. MWST 3'673.-"), not a base copied from a VAT line.

    A fraud on train prints a net that is not the sum of the lines, while the VAT line and the
    total use the true sum; Apertus copied the VAT base and the invoice looked consistent.
    Used only if exactly one distinct amount follows such a label directly.
    """
    found = set()
    for line in (doc.get("text") or "").splitlines():  # label and amount on the same line
        for m in LABELLED_NET.finditer(line):
            try:
                found.add(round(float(vat._money(m.group(1))), 2))
            except (ArithmeticError, ValueError):
                continue
    if len(found) == 1:
        a = found.pop()
        net = normalize.to_amount(raw.get("subtotal"))
        if net is None or abs(a - net) > 0.005:
            return {**raw, "subtotal": a}
    return raw


CANTONS = [
    "AG",
    "AI",
    "AR",
    "BE",
    "BL",
    "BS",
    "FR",
    "GE",
    "GL",
    "GR",
    "JU",
    "LU",
    "NE",
    "NW",
    "OW",
    "SG",
    "SH",
    "SO",
    "SZ",
    "TG",
    "TI",
    "UR",
    "VD",
    "VS",
    "ZG",
    "ZH",
]


def city_with_canton(raw, doc):
    """A Swiss city printed with its canton ("1024 Ecublens VD", "5610 Wohlen AG") keeps it:
    the canton is part of the printed city name, and Apertus tends to drop it."""
    if (doc.get("qr") or {}).get("city"):
        return raw
    city, zip_ = raw.get("issuer_city"), raw.get("issuer_zip")
    if not city or not zip_ or str(city).split()[-1] in CANTONS:
        return raw
    m = re.search(
        rf"\b{re.escape(str(zip_))}\s+{re.escape(str(city))}\s+({'|'.join(CANTONS)})\b",
        doc.get("text") or "",
    )
    return {**raw, "issuer_city": f"{city} {m[1]}"} if m else raw


def require_printed_number(raw, doc):
    """An invoice number that is not in the QR code must be printed: its characters (without
    spaces) must appear in the page text. Apertus once made up "20241125-001" from the invoice
    date for an invoice that prints no number (a refusal on train)."""
    number = raw.get("number")
    if not number:
        return raw
    if (doc.get("qr") or {}).get("message") and str(number) in str(doc["qr"]["message"]):
        return raw
    squeeze = lambda t: re.sub(r"\s+", "", str(t or "")).lower()
    return raw if squeeze(number) in squeeze(doc.get("text")) else {**raw, "number": None}


def drop_impossible_iban(raw):
    """An IBAN whose length is impossible for its country was not printed whole, and a value
    not shaped like an IBAN ("IBAN: UID-Nr.: ..." next to a blacked-out IBAN) is none at all:
    both become empty. Every true IBAN on train has the shape and its country's length;
    Apertus once built "CH44 2572 ..." from an RF reference."""
    from . import second_look

    iban = company_norm_iban(raw.get("iban"))
    if iban and (
        not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", iban)
        or (iban[:2] in second_look.IBAN_LENGTH and len(iban) != second_look.IBAN_LENGTH[iban[:2]])
    ):
        return {**raw, "iban": None}
    return raw


def iban_from_page(raw, doc):
    """An empty IBAN becomes the one valid IBAN the page prints, if it prints exactly one.

    Apertus once copied the Italian VAT number printed beside the IBAN ("IT17400050914" next to
    "IT37H9320287526839284227463"), and drop_impossible_iban emptied it. On train, none of the
    20 invoices left without an IBAN prints a valid one.
    """
    if raw.get("iban"):
        return raw
    from . import second_look

    found = second_look.printed_ibans(doc.get("text"))
    return {**raw, "iban": found.pop()} if len(found) == 1 else raw


def repair_legal_form(raw):
    """OCR reads the l of "S.r.l." / "S.à r.l." as a capital I ("S.r.I.s.", "S.à r.I.")."""
    name = raw.get("issuer_name")
    return {**raw, "issuer_name": re.sub(r"\br\.I\.", "r.l.", name)} if name else raw


def repair_l_apostrophe(raw):
    """OCR reads the l of "l'" as a capital I ("Rue de I'Industrie"). On train the true names,
    streets and cities hold "l'" 19 times and a lone "I'" never."""
    fixed = dict(raw)
    for key in ("issuer_name", "issuer_street", "issuer_city"):
        if fixed.get(key):
            fixed[key] = re.sub(r"(?<![A-Za-z])I(?=['’][A-Za-zÀ-ÿ])", "l", fixed[key])
    return fixed


CHF_MARK = re.compile(r"\bCHF\b|\bSFr\b|\bFr\.\s*\d|\bFr\.?\s*[\d']+[.,]\d{2}\b", re.IGNORECASE)
EUR_MARK = re.compile(r"\bEUR\b|€|\bEuro\b", re.IGNORECASE)


def currency_from_text(raw, doc):
    """Without a QR code, a currency the page never names gives way to the one it names.

    One train invoice prints only "Fr. 1'250.00" amounts and Apertus answered EUR. On train
    this changes that one currency and no other.
    """
    if (doc.get("qr") or {}).get("currency"):
        return raw
    text = doc.get("text") or ""
    has_chf, has_eur = bool(CHF_MARK.search(text)), bool(EUR_MARK.search(text))
    current = normalize.to_currency(raw.get("currency")) or normalize.to_currency(raw.get("total"))
    if current == "EUR" and has_chf and not has_eur:
        return {**raw, "currency": "CHF"}
    if current == "CHF" and has_eur and not has_chf:
        return {**raw, "currency": "EUR"}
    return raw


def complete_abbreviation(raw, doc):
    """A name ending in an abbreviation with inner dots ("e.K", "S.p.A") gets its final dot
    back when the page prints the name with it ("Krüger Gebäudereinigung e.K.")."""
    name = raw.get("issuer_name")
    if (doc.get("qr") or {}).get("name"):  # the QR name is the printed name (269 of 269)
        return raw
    if not name or name.endswith(".") or "." not in name.split()[-1]:
        return raw
    text = doc.get("text") or ""
    return {**raw, "issuer_name": name + "."} if re.search(re.escape(name) + r"\.", text) else raw


def zip_from_text(raw, doc):
    """A postcode without any digit ("Luxemburg" put into the zip) is replaced by the number
    printed right before the city ("2163 Luxemburg"), if there is exactly one."""
    zip_, city = raw.get("issuer_zip"), raw.get("issuer_city")
    if not zip_ or re.search(r"\d", str(zip_)) or not city:
        return raw
    found = set(re.findall(rf"\b(\d{{4,5}})[ \t]+{re.escape(str(city))}\b", doc.get("text") or ""))
    return {**raw, "issuer_zip": found.pop()} if len(found) == 1 else raw


def dutch_postcode(raw, doc):
    """A Dutch postcode keeps its two letters: Apertus once gave "8911" where the page prints
    "8911 KH Leeuwarden" (the true Dutch postcodes on train are written "8911 KH")."""
    zip_, city = str(raw.get("issuer_zip") or "").strip(), raw.get("issuer_city")
    if normalize.to_country(raw.get("issuer_country")) != "NL" or not city:
        return raw
    if not re.fullmatch(r"\d{4}", zip_):
        return raw
    pattern = rf"\b{zip_}\s?([A-Z]{{2}})\s+{re.escape(str(city))}\b"
    found = set(re.findall(pattern, doc.get("text") or ""))
    return {**raw, "issuer_zip": f"{zip_} {found.pop()}"} if len(found) == 1 else raw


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
    if any(want in digits for digits in printed) or normalize.whole_franc_printed(
        total, doc.get("text")
    ):
        return raw
    return {**raw, "total": None}


def require_total_label(raw, doc):
    """A total equal to the net, without a QR code, must stand on a line that names a total.

    R12: "Dettaglio IVA Imponibile 12 735.00" and no total line at all; Apertus copied the net as
    the total, and the invoice was paid although the true total is null (refused). On train this
    empties exactly that total and no right one.
    """
    if (doc.get("qr") or {}).get("total") is not None:
        return raw
    total = normalize.to_amount(raw.get("total"))
    net = normalize.to_amount(raw.get("subtotal"))
    if total is None or net is None or abs(total - net) > 0.005:
        return raw
    if normalize.on_total_line(doc.get("text"), total):
        return raw
    return {**raw, "total": None}


def repair_uid_letters(raw, text):
    """No valid UID yet: a UID whose digits OCR printed as letters ("CHE-26L535.751"), only if the
    repair passes the check digit and is the only one (train: 1 right, 0 wrong)."""
    from . import checks

    if raw.get("issuer_uid") and checks.uid_valid(raw.get("issuer_uid")):
        return raw
    found = uid.letter_repaired_uids(text)
    return {**raw, "issuer_uid": found[0]} if len(found) == 1 else raw


_LABELLED_NUMBER = re.compile(
    r"(?:Beleg|Rechnungs?|Invoice|Facture|Fattura|Factura)\s*[-.]?\s*(?:Nr|No|n°|N°|N\.|number|numéro|numero)\.?\s*:?\s*"
    r"([A-Za-z]{0,4}[-/]?\d[\w/\-.]*\d|\d+)",
    re.IGNORECASE,
)


def labelled_number(raw, text):
    """No number yet: the value after "Beleg-Nr.", "Rechnungs-Nr.", "Facture n°", "Fattura n." in the
    text (Gresa's review); for a known vendor it must have the shape of its paid invoice numbers."""
    from . import company

    if raw.get("number"):
        return raw
    db = company.tables()
    vendor = db["vendor_by_uid"].get(company.norm_uid(raw.get("issuer_uid")))
    shapes = (
        {_shape(p["invoice_number"]) for p in db["paid_by_vendor"].get(vendor["vendor_key"], [])}
        if vendor
        else set()
    )
    for match in _LABELLED_NUMBER.finditer(text or ""):
        token = match.group(1)
        if not shapes or _shape(token) in shapes:
            return {**raw, "number": token}
    return raw


def clean_uid(raw, text, footer):
    """Only a Swiss UID that is printed counts (Gresa's review): no CHE pattern means none (a foreign
    VAT number, an IBAN, "null"); Elsinore's own number is the customer's, so none; a known
    vendor's UID is kept; any other UID is dropped when its digits are not on the page (invented
    by the model)."""
    from . import company

    value = raw.get("issuer_uid")
    if not value:
        return raw
    match = uid.UID_PATTERN.search(str(value))
    if not match:
        return {**raw, "issuer_uid": None}
    digits = "".join(match.groups())
    # Elsinore's own number (or a one-digit misread of it) is the customer's, printed on every
    # invoice as "Customer UID" / "N° TVA client"; it is never the vendor's.
    if sum(a != b for a, b in zip(f"CHE{digits}", uid.ELSINORE_UID)) <= 1:
        return {**raw, "issuer_uid": None}
    if company.norm_uid(f"CHE{digits}") in company.tables()["vendor_by_uid"]:
        return raw
    page = (text or "") + "\n" + (footer or "")
    printed = {"".join(g) for g in uid.UID_PATTERN.findall(page)}
    if digits not in printed and digits not in re.sub(r"\D", "", page):
        return {**raw, "issuer_uid": None}
    return raw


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
    corrected = labelled_number(corrected, doc.get("text"))
    corrected = require_printed_number(corrected, doc)
    corrected = clean_uid(corrected, doc.get("text"), doc.get("footer_uid"))
    corrected = repair_uid_letters(corrected, doc.get("text"))
    corrected = issue_date_from_terms(corrected, doc.get("text"))
    corrected = due_from_terms(corrected, doc.get("text"))
    corrected = require_printed_total(corrected, doc)
    corrected = repair_subtotal(corrected)
    corrected = labelled_net(corrected, doc)
    corrected = city_with_canton(corrected, doc)
    corrected = zip_from_text(corrected, doc)
    corrected = dutch_postcode(corrected, doc)
    corrected = net_from_label(corrected, doc)
    corrected = require_total_label(corrected, doc)
    # An IBAN misread by OCR ("PTSO ...") is repaired only if it then has a valid country,
    # length and check digits.
    from . import checks as _checks
    from . import second_look

    if corrected.get("iban") and not _checks.iban_valid(corrected.get("iban")):
        corrected["iban"] = (
            second_look.repair_iban(corrected["iban"])
            or second_look.iban_from_text(corrected["iban"], doc.get("text"))
            or corrected["iban"]
        )
    corrected = drop_impossible_iban(corrected)
    corrected = iban_from_page(corrected, doc)
    corrected = repair_legal_form(corrected)
    corrected = complete_abbreviation(corrected, doc)
    corrected = repair_l_apostrophe(corrected)
    corrected = currency_from_text(corrected, doc)
    # Only a reference with valid check digits counts (train: all 260 printed ones are valid).
    corrected["reference"] = reference.choose(doc.get("qr"), raw.get("reference"), doc.get("text"))
    return to_extraction(corrected), raw
