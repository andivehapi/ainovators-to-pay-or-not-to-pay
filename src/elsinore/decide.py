"""pay / not_pay from the check results.

Rules found on the true extractions of train (python -m elsinore.rules_lab): each one never fires
on an invoice that was paid, and together they explain 86% of the refusals.
"""

RULES = {
    "iban_invalid_or_missing": lambda c: c.get("iban_valid") is not True,
    "uid_invalid_or_missing": lambda c: c.get("uid_valid") is not True,
    "vendor_unknown": lambda c: c.get("vendor_known") is not True,
    "blacklisted": lambda c: c.get("blacklisted") is True,
    "amount_missing": lambda c: not c.get("has_total", c.get("totals_ok") is not None),
    "iban_not_vendors": lambda c: c.get("iban_matches") is False,
    "already_paid": lambda c: c.get("already_paid") is True,
}


def decide(checks):
    reasons = [name for name, rule in RULES.items() if rule(checks)]
    return ("not_pay" if reasons else "pay"), reasons
