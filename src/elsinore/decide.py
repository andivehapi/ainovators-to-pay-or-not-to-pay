"""pay / not_pay from the check results.

Registry rules were researched on the true training extractions. VAT compares
the extracted net/gross totals with an unambiguous printed tax breakdown.
"""

VAT_RULES = {
    "vat_total_mismatch": lambda c: c.get("vat_balance_ok") is False,
}

RULES = {
    "iban_invalid_or_missing": lambda c: c.get("iban_valid") is not True,
    "uid_invalid_or_missing": lambda c: c.get("uid_valid") is not True,
    "vendor_unknown": lambda c: c.get("vendor_known") is not True,
    "blacklisted": lambda c: c.get("blacklisted") is True,
    # Only a missing total (all 14 on train refused); the subtotal is never missing in train.
    "amount_missing": lambda c: c.get("total_present", c.get("totals_ok") is not None) is False,
    "iban_not_vendors": lambda c: c.get("iban_matches") is False,
    "already_paid": lambda c: c.get("already_paid") is True,
    # No invoice number: refused on all 8 such train invoices (like a missing total, UID or IBAN).
    "number_missing": lambda c: c.get("number_present") is False,
    # total = net while the invoice prints a VAT rate above 0%: VAT charged but not added.
    "vat_not_added": lambda c: c.get("vat_not_added") is True,
    # The printed VAT amount does not explain total - net (Gresa's review; 14/14 on train).
    "vat_amount_mismatch": lambda c: c.get("vat_amount_mismatch") is True,
    # Total / net implies more than the highest Swiss VAT rate (8.1%): a shifted decimal point,
    # a wrong total or a wrong tax. On the true train fields: 12 refusals, 0 paid invoices.
    "vat_rate_impossible": lambda c: c.get("vat_rate") is not None and c["vat_rate"] > 0.0815,
    **VAT_RULES,
}


def decide(checks):
    reasons = [name for name, rule in RULES.items() if rule(checks)]
    return ("not_pay" if reasons else "pay"), reasons
