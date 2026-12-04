"""Apertus reads the invoice's own arithmetic; code checks that it adds up.

A separate Apertus call (cached), so the scored fields are not touched. It copies, as printed:
the VAT amount(s), the VAT rate(s) and the amount of every invoice line. Code then checks
net + VAT = total and sum of lines = net. Refused train invoices print VAT without adding it,
miscalculate it, or have lines that do not add up to the net total; regex on OCR text finds
those VAT lines only on about 1 invoice in 4, Apertus reads the layout.
"""

import json

from . import llm, normalize

PROMPT = (
    "From this invoice, copy these values exactly as printed. Do not calculate anything.\\n"
    '- "vat_amounts": list of every VAT/MWST/TVA/IVA tax amount printed in the totals area (not the rate)\\n'
    '- "vat_rates": list of every VAT rate printed, e.g. "8.1%"\\n'
    '- "line_amounts": list of the amount (line total) of every invoice line, in order\\n'
    '- "net_total": the printed net total (before VAT)\\n'
    '- "gross_total": the printed total to pay\\n'
    "Use [] or null when the invoice does not print it. Answer with one JSON object only.\\n\\nINVOICE TEXT:\\n"
)


def read(doc, model=None):
    """Apertus's reading of the invoice arithmetic, values converted by code."""
    text = llm.chat(
        [{"role": "user", "content": PROMPT + (doc.get("text") or "")[:12000]}],
        model=model,
        max_tokens=900,
    )
    try:
        start, end = text.find("{"), text.rfind("}")
        raw = json.loads(text[start : end + 1]) if start >= 0 else {}
    except json.JSONDecodeError:
        raw = {}

    def amounts(values):
        values = values if isinstance(values, list) else [values]
        return [
            a
            for a in (normalize.to_amount(v) for v in values if v not in (None, ""))
            if a is not None
        ]

    return {
        "vat_amounts": amounts(raw.get("vat_amounts")),
        "vat_rates": [str(v) for v in (raw.get("vat_rates") or []) if v]
        if isinstance(raw.get("vat_rates"), list)
        else [],
        "line_amounts": amounts(raw.get("line_amounts")),
        "net_total": normalize.to_amount(raw.get("net_total")),
        "gross_total": normalize.to_amount(raw.get("gross_total")),
    }


def checks(reading, subtotal, total):
    """Tri-state checks (None = not checkable)."""
    vat = sum(reading["vat_amounts"]) if reading["vat_amounts"] else None
    lines = sum(reading["line_amounts"]) if reading["line_amounts"] else None
    return {
        "ar_vat_added_ok": (abs(subtotal + vat - total) <= 0.011)
        if None not in (subtotal, total, vat)
        else None,
        "ar_lines_ok": (abs(lines - subtotal) <= 0.011) if None not in (subtotal, lines) else None,
        "ar_vat_amount": vat,
        "ar_lines_sum": lines,
    }


def charges_vat(reading):
    """True if the invoice prints a VAT rate above 0% ("8.1%", or "81%" where OCR lost the dot)."""
    import re

    for rate in reading.get("vat_rates") or []:
        digits = re.sub(r"\D", "", rate)
        if digits and int(digits) > 0:
            return True
    return False


def vat_not_added(doc, subtotal, total, model=None):
    """total = net although the invoice charges VAT: the VAT was printed but not added.

    Asked of Apertus only when total = net (about 15 of 400 train invoices). On the true train
    fields: 6 refused invoices, while every paid invoice with total = net prints 0% (VAT-exempt
    courses, a hotel). None when it cannot apply.
    """
    if subtotal is None or total is None or abs(total - subtotal) > 0.005:
        return None
    return charges_vat(read(doc, model=model))
