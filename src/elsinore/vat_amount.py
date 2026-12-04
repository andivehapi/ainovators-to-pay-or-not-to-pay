"""The printed VAT amount must explain total minus net (from Gresa's invoice review).

Deterministic, on the page text: every money amount on a VAT/MWST/TVA/IVA line is a candidate;
the gap total - net must equal one of them, or the sum of 2 to 4 of them, within 0.10. If not,
the invoice charges a VAT that does not add up: refuse. Guards, so unclear pages stay unchecked:
net and total must both be printed; a VAT line with an OCR-broken amount (a bare 4+ digit
number) makes the check skip; lines with a UID, a "Nr.", a product code or "Abrechnung" are
ignored; amounts equal to the net or the total, or above 20% of the net (a base, not a tax),
are dropped. On train it refused 14 of 14 correctly (Gresa's review, measured with the scorer).
"""

import re
from itertools import combinations

LABEL = re.compile(
    r"\b(MWST|MwSt|Mehrwertsteuer|USt|Umsatzsteuer|VAT|TAX|IVA|Imposta|TVA|Steuer)\b", re.IGNORECASE
)
SKIP = re.compile(r"CHE|UID|Nr\.?:|IDE|N°|No\.|[A-Z]{3}-\d{3}|Abrechnung")
MONEY = re.compile(
    r"(?<![\d%.,])(\d{1,3}(?:(?:[ '’.,°   ]|\" ?)\d{3})*[.,]\d{2}|\d+[.,]\d{2})(?![\d%])"
)
AMBIGUOUS = object()


def amount(s):
    s = re.sub(r"[ '’°\"   ]", "", s)
    s = s.replace(".", "").replace(",", ".") if re.search(r",\d{2}$", s) else s.replace(",", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def vat_values(text, net, total):
    values = []
    for line in text.splitlines():
        if not LABEL.search(line) or SKIP.search(line):
            continue
        if re.search(r"\b\d{4,}\b", MONEY.sub(" ", line)):
            return AMBIGUOUS
        for match in MONEY.finditer(line):
            a = amount(match.group(1))
            if (
                a is None
                or a == 0
                or abs(a - net) < 0.011
                or abs(a - total) < 0.011
                or a > 0.2 * net
            ):
                continue
            values.append(a)
    return values


def _printed(text, value):
    return any(
        a is not None and abs(a - value) < 0.011
        for a in (amount(m.group(1)) for m in MONEY.finditer(text))
    )


def mismatch(text, net, total):
    """True if the printed VAT does not explain total - net; None when it cannot be checked."""
    if not text or net is None or total is None or total - net <= 0.005:
        return None
    if not (_printed(text, net) and _printed(text, total)):
        return None
    values = vat_values(text, net, total)
    if values is AMBIGUOUS or not values:
        return None
    return not _explains(values, round(total - net, 2))


def _explains(values, gap):
    """One printed VAT amount, or a sum of 2 to 4 of them, equals the gap within 0.10."""
    if any(abs(v - gap) < 0.10 for v in values):
        return True
    return any(
        abs(sum(c) - gap) < 0.10
        for k in range(2, min(4, len(values)) + 1)
        for c in combinations(values, k)
    )


def explained(text, net, total):
    """True only if net + a printed VAT amount (or a sum of 2 to 4) gives the total."""
    if not text or net is None or total is None or total - net <= 0.005:
        return False
    values = vat_values(text, net, total)
    return values is not AMBIGUOUS and bool(values) and _explains(values, round(total - net, 2))
