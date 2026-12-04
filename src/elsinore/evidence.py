"""Read unambiguous printed values from multilingual invoice lines."""

import re
from decimal import Decimal
from itertools import pairwise

from . import checks, company, normalize

MONEY = r"(?<![\w])[-−]?\d+(?:[ ’'.,]\d{3})*(?:[.,](?:\d{2}|[–-]))(?!\d)"
DATE = r"(?:\d{4}-\d\d?-\d\d?|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{1,2}\.?\s+[^\W\d_]+\.?\s+\d{4})"
LABELS = {
    "number": r"(?:invoice(?:\s*(?:number|no\.?|#))?|factur[ae](?:\s*n[°o.]*)?|fattura(?:\s*n[°.o]*)?|rechnung(?:snummer|s?-?nr\.?)?|faktura(?:-?nr\.?)?|beleg-?nr\.?|document\s*no\.?)",
    "issued_on": r"(?:invoice date|issue date|date de facture|date de facturation|rechnungsdatum|data (?:fattura|documento)|belegdatum|fakturadatu[mn])",
    "due_on": r"(?:due date|due on|payment due|payable by|payable jusqu[’']au|fällig(?:keit| am)?|zahlbar bis|[ée]ch[ée]ance|payable avant le|scadenza(?: pagamento)?|entro il)",
    "subtotal": r"(?:subtotale?|net amount|montant htva|totale escl\. IVA|total excl\. VAT|sub-total|net total|total net(?:to)?|totale netto|imponibile|zwischensumme|nettobetrag|total exkl\.?\s*(?:mwst)?|sous-total|total ht)",
    "total": r"(?:grand total|amount due|invoice total|totalbetrag|rechnungsbetrag|importo totale|totale da pagare|total ttc|montant total|gesamtbetrag|totale?|endbetrag)",
}


def unique(values):
    values = {v.strip() for v in values if v and v.strip()}
    return values.pop() if len(values) == 1 else None


def read(text: str, qr: dict | None) -> dict:
    text = text.replace("\xa0", " ")
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    raw = {}
    for field, label in LABELS.items():
        token = DATE if field.endswith("_on") else MONEY
        if field == "number":
            token = r"(?=[A-Z0-9./-]*\d)[A-Z0-9][A-Z0-9./-]*"
        pattern = rf"\b{label}\s*[:#]?\s*(?:(?:CHF|EUR|Fr\.|€)\s*)?({token})(?=\s|$|[,;])"
        value = unique(re.findall(pattern, text, re.IGNORECASE))
        if value:
            raw[field] = value
    # Column headers can share a line with no interleaved values.
    for heading, values in pairwise(lines):
        dates = re.findall(DATE, values)
        if len(dates) == 2 and re.search("date de facture.+payable", heading, re.IGNORECASE):
            raw["issued_on"], raw["due_on"] = dates
            remainder = values.split(dates[1], 1)[-1].strip(" |")
            if "facture n" in heading.lower() and re.fullmatch(
                r"[A-Z0-9/-]*\d[A-Z0-9/-]*", remainder
            ):
                raw["number"] = remainder
    if "issued_on" not in raw:
        raw["issued_on"] = unique(
            re.findall(rf"^(?:date|datum)\s*:?\s*({DATE})", text, re.IGNORECASE | re.MULTILINE)
        )
    if not raw.get("issued_on"):
        raw["issued_on"] = unique(
            re.findall(rf"^[^\d\n]{{2,40}},\s*({DATE})\s*$", text, re.MULTILINE)
        )
    raw["currency"] = unique(
        normalize.to_currency(s)
        for s in re.findall(r"\bCHF\b|\bEUR\b|\bFr\.(?=\s*\d)|€", text, re.IGNORECASE)
    )
    issuer_lines = [
        s for s in lines if not re.search(r"client|customer|kund|ihre uid|votre", s, re.IGNORECASE)
    ]
    raw["issuer_uid"] = unique(
        re.findall(r"\bCHE[- ]?\d{3}\.\d{3}\.\d{3}\b", "\n".join(issuer_lines), re.IGNORECASE)
    )
    raw["iban"] = unique(
        re.sub(r"\s", "", s)
        for s in re.findall(r"\b(?:CH|LI)\d{2}(?:[ ]?[A-Z0-9]{4}){4}[ ]?[A-Z0-9]\b", text)
    )
    if not raw["iban"]:
        lengths = {
            "CH": 21,
            "LI": 21,
            "DE": 22,
            "FR": 27,
            "IT": 27,
            "AT": 20,
            "BE": 16,
            "LU": 20,
            "NL": 18,
            "IE": 22,
            "ES": 24,
            "PT": 25,
            "FI": 18,
            "MT": 31,
            "GR": 27,
            "MC": 27,
            "SM": 27,
        }
        ibans = []
        for code, length in lengths.items():
            pattern = rf"\b{code}\d{{2}}(?:[ ]?[A-Z0-9]){{{length - 4}}}(?![A-Z0-9])"
            for match in re.finditer(pattern, text):
                if (
                    checks.iban_valid(match[0])
                    or "IBAN" in text[max(0, match.start() - 12) : match.start()].upper()
                ):
                    ibans.append(match[0].replace(" ", ""))
        raw["iban"] = unique(ibans)
    if not raw["issuer_uid"]:
        raw["issuer_uid"] = unique(
            v["uid"]
            for v in company.tables()["vendors"]
            if v["uid"] and any(v["uid"].casefold() in line.casefold() for line in issuer_lines)
        )
    raw["reference"] = unique(
        m for m in re.findall(r"\bRF\d{2}[A-Z0-9]{8,21}\b", text) if checks.iban_valid(m)
    )
    if qr:
        for k in ("name", "street", "house_number", "city", "zip", "country"):
            if qr.get(k):
                raw["issuer_" + k] = qr[k]
    # The registry helps locate a name only when the invoice actually prints it.
    if not raw.get("issuer_name"):
        raw["issuer_name"] = unique(
            v["name"]
            for v in company.tables()["vendors"]
            if v["name"]
            and v["name"].casefold() in text.casefold()
            and "elsinore" not in v["name"].lower()
        )
    # Examine the issuer letterhead up to the first customer block. A country prefix
    # attached to the issuer postal code also provides evidence for the country.
    header = []
    for line in lines[:18]:
        if "elsinore" in line.casefold():
            break
        header.append(line)
    if not raw.get("issuer_name"):
        for line in header[:6]:
            match = re.search(
                r"([A-ZÀ-Ý][\wÀ-ÿ&’' .-]+? (?:AG|GmbH|Ltd|SA|Sagl|Sàrl|NV|BV|SAS|Srl))\b", line
            )
            if match:
                raw["issuer_name"] = match[1].strip()
                break
    for i, line in enumerate(header):
        postal = re.match(
            r"^(?:(CH|DE|FR|IT|BE|LU|L|AT|NL)-)?(\d{4,5}(?: [A-Z]{2}(?= ))?)\s+([^\d|·]+)", line
        )
        if not postal:
            continue
        city = re.split(r"\s+(?:E-mail|Mail|Tel\.|Web|www\.)", postal[3], flags=re.IGNORECASE)[0]
        raw.setdefault("issuer_zip", postal[2])
        raw.setdefault("issuer_city", city.strip(" ·;|"))
        country = postal[1] or next(
            (normalize.to_country(s) for s in header[i + 1 : i + 3] if normalize.to_country(s)),
            None,
        )
        if country:
            raw.setdefault("issuer_country", "LU" if country == "L" else country)
        for before in reversed(header[max(0, i - 3) : i]):
            before = re.split(
                r"\s+(?:E-mail|Mail|Tel\.|Web|[WE] (?:www|[a-z]+@))", before, flags=re.IGNORECASE
            )[0].strip(" ;|")
            street, house = normalize.split_street(before, None)
            if house and street and not any(ch in street for ch in "@|"):
                raw.setdefault("issuer_street", street)
                raw.setdefault("issuer_house_number", house)
                break
        break
    return {k: v for k, v in raw.items() if v is not None}


def tax_balance(text: str, subtotal, total):
    """Compare to a single explicitly printed tax amount, skipping ambiguous tax summaries."""
    if subtotal is None or total is None:
        return None
    amounts = []
    for line in text.splitlines():
        if re.match(r"^\s*(MWST|VAT|IVA|TVA|IMPOSTA)\b", line, re.IGNORECASE):
            match = re.search(rf"({MONEY})\s*(?:CHF|EUR|€)?\s*$", line)
            if match and (value := normalize.to_amount(match[1])) is not None:
                amounts.append(Decimal(str(value)))
    if len(amounts) == 1 and not re.search(
        r"discount|rabatt|sconto|remise|arrondi|rundung", text, re.IGNORECASE
    ):
        return abs(Decimal(str(total)) - Decimal(str(subtotal)) - amounts[0]) <= Decimal("0.01")
    return None
