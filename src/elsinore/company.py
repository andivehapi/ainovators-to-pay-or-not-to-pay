"""The company database (data/elsinore.sqlite): vendors, blacklist, paid invoices."""

import re
import sqlite3
from difflib import SequenceMatcher
from functools import lru_cache

from . import config


def norm_uid(uid):
    if not uid:
        return None
    s = re.sub(
        r"\s*(MWST|TVA|IVA|VAT)\s*$", "", " ".join(str(uid).split()), flags=re.IGNORECASE
    ).upper()
    return re.sub(r"[\s.\-]", "", s)


def norm_iban(iban):
    return re.sub(r"\s+", "", str(iban)).upper() if iban else None


def norm_text(s):
    return " ".join(str(s).lower().split()) if s else None


def similarity(a, b):
    if not a or not b:
        return None
    return SequenceMatcher(None, norm_text(a), norm_text(b)).ratio()


@lru_cache(maxsize=1)
def tables():
    con = sqlite3.connect(f"file:{config.DATA / 'elsinore.sqlite'}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    vendors = [dict(r) for r in con.execute("select * from vendors")]
    blacklist = [dict(r) for r in con.execute("select * from blacklist")]
    paid = [dict(r) for r in con.execute("select * from paid_invoices")]
    con.close()
    return {
        "vendor_by_uid": {norm_uid(v["uid"]): v for v in vendors},
        "vendors": vendors,
        "black_uid": {norm_uid(b["uid"]): b["reason"] for b in blacklist},
        "black_iban": {norm_iban(b["iban"]): b["reason"] for b in blacklist},
        "black_name": {norm_text(b["name"]): b["reason"] for b in blacklist},
        "paid": {(p["vendor_key"], p["invoice_number"].strip().lower()): p for p in paid},
        "paid_by_vendor": _group(paid),
    }


def _group(paid):
    groups = {}
    for p in paid:
        groups.setdefault(p["vendor_key"], []).append(p)
    return groups
