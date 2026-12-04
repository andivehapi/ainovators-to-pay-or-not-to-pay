"""Turn values as printed (any of DE/FR/IT/EN) into the formats the scoring expects.

Apertus copies what the invoice prints; this code does the conversions, so they are exact
and testable. Example found in testing: models read 03.11.2026 as 2026-03-11, so dates are
never converted by the model.
"""

import re
from datetime import date

MONTHS = {
    # de
    "januar": 1,
    "jan": 1,
    "jänner": 1,
    "februar": 2,
    "feb": 2,
    "märz": 3,
    "maerz": 3,
    "mär": 3,
    "april": 4,
    "apr": 4,
    "mai": 5,
    "juni": 6,
    "jun": 6,
    "juli": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "oktober": 10,
    "okt": 10,
    "november": 11,
    "nov": 11,
    "dezember": 12,
    "dez": 12,
    # fr
    "janvier": 1,
    "janv": 1,
    "février": 2,
    "fevrier": 2,
    "févr": 2,
    "fevr": 2,
    "mars": 3,
    "avril": 4,
    "avr": 4,
    "juin": 6,
    "juillet": 7,
    "juil": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "oct": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
    "déc": 12,
    "dec": 12,
    # it
    "gennaio": 1,
    "gen": 1,
    "febbraio": 2,
    "marzo": 3,
    "mar": 3,
    "aprile": 4,
    "maggio": 5,
    "mag": 5,
    "giugno": 6,
    "giu": 6,
    "luglio": 7,
    "lug": 7,
    "agosto": 8,
    "ago": 8,
    "settembre": 9,
    "set": 9,
    "ottobre": 10,
    "ott": 10,
    "dicembre": 12,
    "dic": 12,
    # en
    "january": 1,
    "february": 2,
    "march": 3,
    "may": 5,
    "june": 6,
    "july": 7,
    "october": 10,
    "december": 12,
}

COUNTRIES = {
    "switzerland": "CH",
    "schweiz": "CH",
    "suisse": "CH",
    "svizzera": "CH",
    "liechtenstein": "LI",
    "germany": "DE",
    "deutschland": "DE",
    "allemagne": "DE",
    "germania": "DE",
    "austria": "AT",
    "österreich": "AT",
    "autriche": "AT",
    "france": "FR",
    "frankreich": "FR",
    "francia": "FR",
    "monaco": "MC",
    "belgium": "BE",
    "belgien": "BE",
    "belgique": "BE",
    "belgio": "BE",
    "luxembourg": "LU",
    "luxemburg": "LU",
    "lussemburgo": "LU",
    "netherlands": "NL",
    "niederlande": "NL",
    "pays-bas": "NL",
    "paesi bassi": "NL",
    "italy": "IT",
    "italien": "IT",
    "italie": "IT",
    "italia": "IT",
    "san marino": "SM",
    "ireland": "IE",
    "irland": "IE",
    "irlande": "IE",
    "irlanda": "IE",
    "spain": "ES",
    "spanien": "ES",
    "espagne": "ES",
    "spagna": "ES",
    "portugal": "PT",
    "portogallo": "PT",
    "finland": "FI",
    "finnland": "FI",
    "finlande": "FI",
    "finlandia": "FI",
    "malta": "MT",
    "malte": "MT",
    "greece": "GR",
    "griechenland": "GR",
    "grèce": "GR",
    "grecia": "GR",
}
COUNTRY_CODES = set(COUNTRIES.values())


def _month(word):
    """A month name, also when OCR damaged it: 'ettembre' (settembre), 'aoû t', 'Marz'."""
    from difflib import get_close_matches

    w = re.sub(r"[^a-zäéûèàôù]", "", word.lower())
    if w in MONTHS:
        return MONTHS[w]
    close = (
        get_close_matches(w, [m for m in MONTHS if len(m) >= 4], n=1, cutoff=0.75)
        if len(w) >= 4
        else []
    )
    return MONTHS[close[0]] if close else None


def to_date(raw):
    """'03.11.2026', '3/11/2026', '2026-11-03', '3. November 2026', '3 nov. 2026' -> '2026-11-03'.

    Also repairs OCR damage seen on train: lost dots ('1712.2025', '0106.25', '11.1225'),
    'll' for '11', and damaged month names ('3 ettembre 2024', '10 aoû t 2025').
    """
    if not raw:
        return None
    s = str(raw).strip().lower().replace("ll.", "11.").replace("€", "5")
    # OCR can read a zero as the letter o ("30/o1/2026"): only an o between digits or separators.
    s = re.sub(r"(?<=[\d./-])o(?=[\d./-])", "0", s)
    # OCR can drop the spaces around a month name: "15février2026" = 15 février 2026.
    s = re.sub(r"(?<=\d)(?=[a-zäéûèàôù]{3})|(?<=[a-zäéûèàôù]{3})(?=\d)", " ", s)
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{2,4})", s)
    if m:  # day first: European invoices
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        return _iso(y + 2000 if y < 100 else y, mo, d)
    m = re.search(r"(?<!\d)(\d{2})(\d{2})\s*\.\s*(\d{4}|\d{2})(?!\d)", s)  # 1712.2025 = 17.12.2025
    if m:
        y = int(m[3])
        return _iso(y + 2000 if y < 100 else y, int(m[2]), int(m[1]))
    m = re.search(r"(?<!\d)(\d{2})\s*\.\s*(\d{2})(\d{2})(?!\d)", s)  # 11.1225 = 11.12.25
    if m:
        return _iso(2000 + int(m[3]), int(m[2]), int(m[1]))
    m = re.search(r"(\d{1,2})\.?\s*(?:er\s+)?([a-zäéûèàôù][a-zäéûèàôù ]{1,12}?)\.?\s+(\d{4})", s)
    if m and _month(m[2]):
        return _iso(int(m[3]), _month(m[2]), int(m[1]))
    m = re.search(r"([a-zäéûè]+)\.?\s+(\d{1,2}),?\s+(\d{4})", s)  # 'November 3, 2026'
    if m and _month(m[1]):
        return _iso(int(m[3]), _month(m[1]), int(m[2]))
    return None


def _iso(y, mo, d):
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def to_amount(raw):
    """ "CHF 1'205.32", '1.205,32 €', '1 205,32', '1,205.32', '1205.-' -> 1205.32"""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return round(float(raw), 2)
    s = str(raw).replace(" ", " ").replace("’", "'")
    negative = "-" in s.split(".")[0] and re.search(r"-\s*\d", s) is not None
    # strip(): the dot of a currency word ("Fr. 2,556.57", "11'654.50 Fr.") is no separator
    s = re.sub(r"[^\d.,' ]", "", s).strip(".,' ").replace("'", "").replace(" ", "")
    if not s:
        return None
    if "," in s and "." in s:
        s = (
            s.replace(".", "").replace(",", ".")
            if s.rfind(",") > s.rfind(".")
            else s.replace(",", "")
        )
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = head.replace(",", "") + ("." + tail if len(tail) in (1, 2) else tail)
    elif s.count(".") > 1:
        head, _, tail = s.rpartition(".")
        s = head.replace(".", "") + ("." + tail if len(tail) in (1, 2) else tail)
    s = s.rstrip(".")
    try:
        value = round(float(s), 2)
    except ValueError:
        return None
    return -value if negative else value


def to_currency(raw):
    if not raw:
        return None
    s = str(raw).upper()
    if "CHF" in s or "FR." in s or "SFR" in s:
        return "CHF"
    if "EUR" in s or "€" in s:
        return "EUR"
    return None


def to_country(raw):
    if not raw:
        return None
    s = str(raw).strip()
    if s.upper() in COUNTRY_CODES:
        return s.upper()
    return COUNTRIES.get(s.lower())


def split_street(street, house_number):
    """'Bahnhofstrasse 12' -> ('Bahnhofstrasse', '12') when the model left them together, and
    '23 Avenue Jean Jaurès' with the number '23' -> 'Avenue Jean Jaurès' when it copied the
    number into both (no true street on train holds a digit)."""
    if street and house_number:
        number = re.escape(str(house_number).strip())
        trimmed = re.sub(rf"^{number},?\s+|,?\s+{number}$", "", street.strip())
        if trimmed and trimmed != street.strip():
            return trimmed, house_number
    if street and not house_number:
        m = re.match(r"^(.*?\D)\s+(\d+\s?[a-zA-Z]?(?:[-/]\d+[a-zA-Z]?)?)$", street.strip())
        if m:
            return m[1].strip().rstrip(","), m[2]
        m = re.match(r"^(\d+\s?[a-zA-Z]?),?\s+(.*)$", street.strip())  # French: '12, rue de ...'
        if m:
            return m[2].strip(), m[1]
    return street, house_number


def clean_text(raw):
    if raw is None:
        return None
    s = " ".join(str(raw).split())
    return s or None


def whole_franc_printed(total, text):
    """A whole-franc total printed Swiss style: "347.-", "347.–", "17'376.-" (Gresa's review).
    The digit check looks for "34700", which these never show."""
    if total is None or abs(total - round(total)) > 0.001:
        return False
    digits = f"{round(total):,}".replace(",", "[’'., ]?")
    return re.search(rf"(?<![\d'’.,]){digits}\s?[.,]\s?[-–—]", text or "") is not None


_TOTAL_WORD = re.compile(
    r"total|gesamt|zu bezahlen|zahlbar|betrag|montant|importo|amount|à payer|a payer|da pagare"
    r"|summe|endbetrag|rechnungsbetrag|payer|pagare|due|fällig|überweisen",
    re.IGNORECASE,
)
_NET_WORD = re.compile(
    r"imponibile|netto|net\b|zwischensumme|subtotal|sous-total|\bHT\b|excl|exkl|before vat|ohne",
    re.IGNORECASE,
)
_GROSS_WORD = re.compile(r"total|gesamt|zu bezahlen|da pagare|à payer|amount due", re.IGNORECASE)


def on_total_line(text, amount):
    """The amount is printed on a line that names a total ("Totale", "Zu bezahlen", "Amount due"),
    not only on a net line ("Imponibile 12 735.00"). Whole francs may print as "12735" or "347.-"."""
    if amount is None:
        return False
    want = f"{amount:.2f}".replace(".", "")
    whole = f"{round(amount)}" if abs(amount - round(amount)) < 0.001 else None
    for line in (text or "").splitlines():
        digits = {re.sub(r"\D", "", m) for m in re.findall(r"\d[\d'’.,\s]{0,16}\d", line)}
        printed = any(want in d for d in digits) or (whole is not None and whole in digits)
        if not printed or not _TOTAL_WORD.search(line):
            continue
        if _NET_WORD.search(line) and not _GROSS_WORD.search(line):
            continue
        return True
    return False
