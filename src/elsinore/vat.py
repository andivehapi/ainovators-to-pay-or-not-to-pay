"""Compare printed VAT arithmetic; never infer a statutory rate from a country.

Unclear OCR, tax tables, adjustments and incomplete mixed-rate breakdowns are
uncheckable, not evidence that an invoice should be refused.
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
MONEY = r"[-−]?\d+(?:[ ’'.,]\d{3})*(?:[.,](?:\d{2}|[-–]))"
CURRENCY = r"(?:CHF|EUR|€|Fr\.)"
VALUE = rf"(?:{CURRENCY}\s*)?({MONEY})(?:\s*{CURRENCY})?"
TAX = r"(?:MWST\.?|VAT|IVA|TVA|IMPOSTA)"
PREFIX = rf"(?:(?:plus|zzgl\.?|zuzüglich)\s+)?{TAX}"
RATE_LINE = re.compile(
    rf"^{PREFIX}\s*(?:at\s+|à\s+)?(\d{{1,2}}(?:[.,]\d{{1,2}})?)\s*%"
    rf"\s*(?:(?:on|von|auf|sur|di|su)\s+{VALUE}\s+)?{VALUE}$",
    re.IGNORECASE,
)
AMOUNT_LINE = re.compile(
    rf"^{PREFIX}(?:\s+(?:amount|betrag|montant))?\s*:?\s*{VALUE}$", re.IGNORECASE
)
TAX_LINE = re.compile(rf"^{PREFIX}\b", re.IGNORECASE)
ADJUSTMENT = re.compile(
    r"\b(?:discount|rabatt|sconto|remise|arrondi|rundung|rounding|arrotondamento)\b",
    re.IGNORECASE,
)


def _decimal(value):
    if value is None:
        return None
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        return None
    return result if result.is_finite() else None


def _money(value):
    """Parse a fully matched money token without rounding through binary floats."""
    value = re.sub(r"[ ’']", "", value).replace("−", "-")
    value = re.sub(r"[.,][-–]$", ".00", value)
    head, cents = value[:-3], value[-2:]
    return Decimal(re.sub(r"[.,]", "", head) + "." + cents)


def compare(text, subtotal, total):
    """Return tri-state checks and the exact printed lines used as evidence."""
    result = {"vat_balance_ok": None, "vat_amounts_ok": None, "vat_evidence": []}
    subtotal, total = _decimal(subtotal), _decimal(total)
    if not text or subtotal is None or total is None or ADJUSTMENT.search(text):
        return result
    rows = []
    ambiguous = False
    for line in text.replace("\xa0", " ").splitlines():
        line = line.strip()
        if match := RATE_LINE.fullmatch(line):
            rate, base, amount = match.groups()
            rows.append(
                (
                    Decimal(rate.replace(",", ".")),
                    _money(base) if base else None,
                    _money(amount),
                    line,
                )
            )
        elif match := AMOUNT_LINE.fullmatch(line):
            rows.append((None, None, _money(match[1]), line))
        elif TAX_LINE.match(line) and not re.search(r"\bCHE\b|\binvoice\b", line, re.IGNORECASE):
            ambiguous = True
    if not rows or ambiguous:
        return result
    # Multiple rows require distinct explicit bases adding up to the net total.
    # This also rejects repeated headers, incomplete summaries and OCR duplicates.
    if len(rows) > 1 and (
        any(base is None for _, base, _, _ in rows)
        or len({line for _, _, _, line in rows}) != len(rows)
        or abs(sum(base for _, base, _, _ in rows) - subtotal) > CENT
    ):
        return result
    if len(rows) == 1 and rows[0][1] is not None and abs(rows[0][1] - subtotal) > CENT:
        return result
    result["vat_evidence"] = [line for _, _, _, line in rows]
    result["vat_balance_ok"] = abs(total - subtotal - sum(r[2] for r in rows)) <= CENT
    if all(rate is not None for rate, _, _, _ in rows):
        result["vat_amounts_ok"] = all(
            abs(
                ((base if base is not None else subtotal) * rate / 100).quantize(
                    CENT, rounding=ROUND_HALF_UP
                )
                - amount
            )
            <= CENT
            for rate, base, amount, _ in rows
        )
    return result
