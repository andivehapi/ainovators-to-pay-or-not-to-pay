"""Deterministic checks of an extraction against format rules and the company database.

Each check is True (fine), False (a problem) or None (could not be checked). The decision uses
only these results, so every not_pay has a reason a person can verify.
"""

import re

from . import company, vat, vat_amount


def iban_valid(iban):
    if not iban:
        return None
    s = company.norm_iban(iban)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}", s):
        return False
    return int("".join(str(int(ch, 36)) for ch in s[4:] + s[:4])) % 97 == 1


def uid_valid(uid):
    """Swiss UID CHE-123.456.789 has a mod-11 check digit; other formats are not checked."""
    m = re.search(r"CHE[-\s]?(\d{3})\.?(\d{3})\.?(\d{3})", (uid or "").upper())
    if not m:
        return None
    digits = [int(c) for c in "".join(m.groups())]
    check = 11 - sum(d * w for d, w in zip(digits[:8], [5, 4, 3, 2, 7, 6, 5, 4])) % 11
    check = 0 if check == 11 else check
    return check != 10 and check == digits[8]


def run_all(x, text=""):
    db = company.tables()
    uid = company.norm_uid(x.issuer.uid)
    iban = company.norm_iban(x.payment.iban)
    vendor = db["vendor_by_uid"].get(uid)
    a = x.issuer.address
    r = {
        "iban_valid": iban_valid(x.payment.iban),
        "uid_valid": uid_valid(x.issuer.uid),
        "vendor_known": vendor is not None if uid else None,
        "blacklisted": bool(
            db["black_uid"].get(uid)
            or db["black_iban"].get(iban)
            or db["black_name"].get(company.norm_text(x.issuer.name))
        ),
        "number_present": x.number is not None,
        "total_present": x.total is not None,
        "vat_amount_mismatch": vat_amount.mismatch(text, x.subtotal, x.total),
        "dates_ok": (x.due_on >= x.issued_on) if x.issued_on and x.due_on else None,
        "totals_ok": (x.total >= x.subtotal - 0.005)
        if x.total is not None and x.subtotal is not None
        else None,
        "vat_rate": round(x.total / x.subtotal - 1, 4)
        if x.total is not None and x.subtotal
        else None,
        **vat.compare(text, x.subtotal, x.total),
    }
    if vendor:
        r["iban_matches"] = (
            (company.norm_iban(vendor["iban"]) == iban) if vendor["iban"] and iban else None
        )
        r["name_similarity"] = company.similarity(vendor["name"], x.issuer.name)
        r["name_matches"] = (
            (company.norm_text(vendor["name"]) == company.norm_text(x.issuer.name))
            if vendor["name"] and x.issuer.name
            else None
        )
        parts = [
            ("street", a.street),
            ("house_number", a.house_number),
            ("zip", a.zip),
            ("city", a.city),
            ("country", a.country),
        ]
        compared = [
            company.norm_text(vendor[k]) == company.norm_text(v)
            for k, v in parts
            if vendor[k] and v
        ]
        r["address_matches"] = all(compared) if compared else None
        key = (vendor["vendor_key"], (x.number or "").strip().lower())
        r["already_paid"] = key in db["paid"]
        history = db["paid_by_vendor"].get(vendor["vendor_key"], [])
        r["currency_matches_history"] = (
            (x.currency in {p["currency"] for p in history}) if history and x.currency else None
        )
        totals = [p["total"] for p in history]
        r["total_vs_history"] = (
            round(x.total / (sum(totals) / len(totals)), 2) if totals and x.total else None
        )
        r["paid_count"] = len(history)
    return r
