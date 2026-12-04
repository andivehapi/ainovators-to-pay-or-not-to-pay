"""The payment reference: only a structured reference whose check digits are right.

On train, every one of the 260 printed references is either a Swiss QR reference (27 digits,
recursive mod-10 check digit) or an ISO 11649 creditor reference (RF + 2 check digits, mod 97),
and all 260 pass their check. The other 140 invoices have none. Apertus tended to fill the field
with the invoice number or a payment note, so a value is kept only if it validates. Typical OCR
confusions (O/0, S/5, I/1, B/8) are repaired only when the repaired value then validates.
"""

import re
from itertools import pairwise

_QRR_TABLE = [0, 9, 4, 6, 8, 2, 7, 1, 3, 5]
_OCR_DIGITS = str.maketrans(
    {
        "O": "0",
        "o": "0",
        "D": "0",
        "S": "5",
        "s": "5",
        "I": "1",
        "l": "1",
        "|": "1",
        "B": "8",
        "Z": "2",
    }
)
_RF_IN_TEXT = re.compile(r"R\s?F\s?[0-9OSIlB|]{2}(?:\s?[0-9A-Z]{1,4}){1,6}")
_QRR_IN_TEXT = re.compile(r"(?<![\dA-Z])[0-9OSIlB|]{2}(?:\s?[0-9OSIlB|]{5}){5}(?![\dA-Z])")


def qrr_valid(s):
    if not re.fullmatch(r"\d{27}", s or ""):
        return False
    carry = 0
    for ch in s[:-1]:
        carry = _QRR_TABLE[(carry + int(ch)) % 10]
    return (10 - carry) % 10 == int(s[-1])


def rf_valid(s):
    if not re.fullmatch(r"RF\d{2}[A-Z0-9]{1,21}", s or ""):
        return False
    return int("".join(str(int(c, 36)) for c in s[4:] + s[:4])) % 97 == 1


def _compact(value):
    return re.sub(r"\s+", "", str(value or "")).upper()


def repair(value):
    """A valid QR or RF reference made from value (as read), or None."""
    s = _compact(value)
    if not s:
        return None
    if s.startswith("RF"):
        candidates = [s, "RF" + s[2:].translate(_OCR_DIGITS).upper()]
        return next((c for c in candidates if rf_valid(c)), None)
    digits = s.translate(_OCR_DIGITS)
    return digits if qrr_valid(digits) else None


def from_text(text):
    """The first valid reference printed anywhere in the text."""
    for pattern in (_RF_IN_TEXT, _QRR_IN_TEXT):
        for match in pattern.finditer(text or ""):
            found = repair(match.group(0))
            if found:
                return found
    return wrapped_rf(text)


def wrapped_rf(text):
    """An RF reference whose end went to the next line ("Causale: RF58 0852" and then
    "Web www.ruffoni- 3495 0993"): the groups of 4 at the end of the next line complete it,
    kept only if the check digits then pass."""
    lines = (text or "").splitlines()
    for line, following in pairwise(lines):
        start = re.search(r"R\s?F\s?\d{2}(?:\s?[0-9A-Z]{4}){0,5}\s*$", line)
        if not start:
            continue
        tail = []
        for token in reversed(following.split()):
            if not re.fullmatch(r"[0-9A-Z]{4}", token):
                break
            tail.insert(0, token)
        for k in range(1, min(3, len(tail)) + 1):
            candidate = _compact(start.group(0)) + "".join(tail[-k:])
            if rf_valid(candidate):
                return candidate
    return None


def choose(qr, read_by_apertus, text):
    """QR code first (a QR-bill marked NON has no reference), then Apertus repaired, then the text."""
    if qr:
        if qr.get("source") == "SPC":
            return (
                repair(qr.get("reference")) if qr.get("reference_type") in ("QRR", "SCOR") else None
            )
        found = repair(qr.get("reference"))
        if found:
            return found
    return repair(read_by_apertus) or from_text(text)
