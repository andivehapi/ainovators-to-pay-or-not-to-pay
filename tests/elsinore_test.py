"""Tests of our deterministic code: conversions and checks (no model calls)."""

import pytest

from elsinore import checks, extract, normalize


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("03.11.2026", "2026-11-03"),
        ("3/11/2026", "2026-11-03"),
        ("2026-11-03", "2026-11-03"),
        ("3. November 2026", "2026-11-03"),
        ("3 novembre 2026", "2026-11-03"),
        ("3 nov. 2026", "2026-11-03"),
        ("1er décembre 2026", "2026-12-01"),
        ("November 3, 2026", "2026-11-03"),
        ("31.02.2026", None),
        (None, None),
    ],
)
def test_dates(raw, expected):
    assert normalize.to_date(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("CHF 1'205.32", 1205.32),
        ("1.205,32 €", 1205.32),
        ("1 205,32", 1205.32),
        ("1,205.32", 1205.32),
        ("1205.-", 1205.0),
        ("EUR 88.5", 88.5),
        (204.31, 204.31),
        ("", None),
        ("1’205.30", 1205.3),
    ],
)
def test_amounts(raw, expected):
    assert normalize.to_amount(raw) == expected


def test_country_and_street():
    assert normalize.to_country("Schweiz") == "CH" and normalize.to_country("de") == "DE"
    assert normalize.split_street("Bahnhofstrasse 12a", None) == ("Bahnhofstrasse", "12a")
    assert normalize.split_street("12, rue du Lac", None) == ("rue du Lac", "12")


def test_iban_and_uid():
    assert checks.iban_valid("CH93 0076 2011 6238 5295 7") is True
    assert checks.iban_valid("CH93 0076 2011 6238 5295 8") is False
    assert checks.uid_valid("CHE-116.281.710 MWST") is True
    assert checks.uid_valid("CHE-116.281.711") is False


def test_bad_field_does_not_break_the_row():
    extraction = extract.to_extraction(
        {"number": "A-1", "currency": "USD", "issuer_country": "Narnia", "total": "1'000.00"}
    )
    assert extraction.number == "A-1" and extraction.currency is None and extraction.total == 1000.0


def test_printed_uid_skips_elsinore_and_keeps_fakes():
    text = "N° TVA client: CHE-030.006.295\nIDE: CHE-626.912.324 MWST\nCHE 030 006 296"
    assert extract.printed_uids(text) == ["CHE-626.912.324"]


def test_reference_only_when_check_digits_are_right():
    from elsinore import reference

    assert reference.repair("RFO5 2418 4957 7831") == "RF05241849577831"
    assert reference.repair("556389767527109851492531345") == "556389767527109851492531345"
    assert reference.repair("Fattura 2025-0048") is None
    assert (
        reference.choose(
            {"source": "SPC", "reference_type": "NON", "reference": None}, "Fattura 1", ""
        )
        is None
    )
    assert (
        reference.from_text("Referenz: 55 63897 67527 10985 14925 31345")
        == "556389767527109851492531345"
    )


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("1712.2025", "2025-12-17"),
        ("0106.25", "2025-06-01"),
        ("11.1225", "2025-12-11"),
        ("3 ettembre 2024", "2024-09-03"),
        ("Martigny, 10 aoû t 2025", "2025-08-10"),
        ("21. Marz 2025", "2025-03-21"),
        ("ll. Februar 2026", "2026-02-11"),
    ],
)
def test_damaged_dates(raw, expected):
    assert normalize.to_date(raw) == expected


def test_due_date_from_payment_terms():
    raw = {"issued_on": "15.12.2025", "due_on": None}
    assert extract.due_from_terms(raw, "Zahlbar innert 30 Tagen netto")["due_on"] == "2026-01-14"


@pytest.mark.parametrize(
    "line, expected",
    [
        # OCR read the I of IT as 1.
        (
            "Via Milano, 150 E-mail 1T37H9320287526839284227463 CHE-130.686.112 IVA",
            "IT37H9320287526839284227463",
        ),
        # The last digit split off and read as a dotless i.
        (
            "Biel buchhaltung@sutter. CH64 1724 1806 3538 6979 ı CHE-873.935.379",
            "CH6417241806353869791",
        ),
        # A real misread (3 -> 2) fails mod-97 and is not "repaired".
        ("CH64 1724 1806 2538 6979 ı CHE-873.935.379", None),
        # An RF reference is no IBAN.
        ("RF18 5390 0754 7034", None),
    ],
)
def test_second_look_loose_iban(line, expected):
    from elsinore import second_look

    upper = line.upper().replace("IBAN", " ")
    found = {c for m in second_look.IBAN_LOOSE.findall(upper) if (c := second_look._repair_cut(m))}
    assert found == ({expected} if expected else set())


@pytest.mark.parametrize(
    "printed_uid, text, footer, kept",
    [
        # A known vendor's UID is kept, even if the OCR text lost it.
        ("CHE-003.709.767 MWST", "Rechnung", None, True),
        # An unknown UID printed on the page is kept (fakes one digit off a vendor are evidence).
        ("CHE-111.222.334", "UID CHE-111.222.334 MWST", None, True),
        # The footer pass read it from the page image.
        ("CHE-111.222.334", "Rechnung", "CHE-111.222.334", True),
        # Elsinore's own number is the customer's, never the vendor's.
        ("CHE-030.006.295", "Customer UID: CHE-030.006.295", None, False),
        # Digits nowhere in the text: made up.
        ("CHE-111.222.334", "Rechnung Nr. 5", None, False),
        # Not a Swiss UID: phone numbers, foreign VAT numbers, "null".
        ("T +41 76 215 37 48", "T +41 76 215 37 48", None, False),
        ("IE8329912A", "VAT IE8329912A", None, False),
        ("null", "", None, False),
    ],
)
def test_clean_uid(printed_uid, text, footer, kept):
    cleaned = extract.clean_uid({"issuer_uid": printed_uid}, text, footer)["issuer_uid"]
    assert cleaned == (printed_uid if kept else None)


@pytest.mark.parametrize(
    "first_uid, expected",
    [
        # The first pass found no UID: one reading of a known vendor's valid UID is enough.
        (None, "CHE-003.709.767"),
        # It found another UID (perhaps a fake one digit off): one reading is not enough.
        ("CHE-003.709.768", "CHE-003.709.768"),
    ],
)
def test_second_look_single_uid_reading(first_uid, expected):
    from elsinore import second_look

    extraction = extract.to_extraction({"issuer_uid": first_uid})
    texts = ["Lieferant UID: CHE-003.709.767 MWST", "Lieferant UID: unreadable"]
    results = {"iban_valid": True, "vendor_known": False}
    fixed = second_look.apply(extraction, texts, results, {})
    assert fixed.issuer.uid.removesuffix(" MWST") == expected


def test_second_look_single_uid_reading_next_to_a_near_miss():
    """The first pass missed the UID; one variant reads a fake one digit off a vendor's, another
    misreads that digit into the vendor's real UID. One reading of the real UID is then not enough."""
    from elsinore import second_look

    extraction = extract.to_extraction({"issuer_uid": None})
    texts = ["Lieferant UID: CHE-003.709.767 MWST", "Lieferant UID: CHE-003.709.787 MWST"]
    results = {"iban_valid": True, "vendor_known": False}
    assert second_look.apply(extraction, texts, results, {}).issuer.uid is None


@pytest.mark.parametrize(
    "text, amount, expected",
    [
        # R12: the amount stands only on the net line; no total line is printed.
        ("Dettaglio IVA Imponibile 12 735.00\n0% 1273500 0.00", 12735.0, False),
        ("Totale da pagare CHF 347.-", 347.0, True),
        ("Importo totale CHF 17'376.-", 17376.0, True),
        ("Total CHF 1'234.50", 1234.5, True),
        ("Total netto 1'234.50", 1234.5, True),  # names a total, so it counts
    ],
)
def test_on_total_line(text, amount, expected):
    assert normalize.on_total_line(text, amount) is expected


def test_require_total_label():
    raw = {"total": "12735.00", "subtotal": "12735.00"}
    net_only = {"text": "Dettaglio IVA Imponibile 12 735.00", "qr": None}
    assert extract.require_total_label(raw, net_only)["total"] is None
    with_total = {"text": "Imponibile 12 735.00\nTotale da pagare 12 735.00", "qr": None}
    assert extract.require_total_label(raw, with_total)["total"] == "12735.00"
    from_qr = {"text": "Dettaglio IVA Imponibile 12 735.00", "qr": {"total": 12735.0}}
    assert extract.require_total_label(raw, from_qr)["total"] == "12735.00"
    vat_added = {"total": "13766.54", "subtotal": "12735.00"}
    assert extract.require_total_label(vat_added, net_only)["total"] == "13766.54"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("UID:CHE-26L535.751 _ Place of jurisdiction", ["CHE-261.535.751"]),
        ("UID: CHE-261.535.751", []),  # pure digits: printed_uids reads it
        ("UID:CHE-26L535.752", []),  # the repair fails the check digit
        ("Customer UID: CHE-O30.006.295", []),  # Elsinore's own number
    ],
)
def test_letter_repaired_uids(text, expected):
    from elsinore import uid

    assert uid.letter_repaired_uids(text) == expected


def test_repair_uid_letters_keeps_a_valid_uid():
    raw = {"issuer_uid": "CHE-261.535.751"}
    assert extract.repair_uid_letters(raw, "UID:CHE-97L555.415")["issuer_uid"] == "CHE-261.535.751"
    assert extract.repair_uid_letters({"issuer_uid": None}, "UID:CHE-26L535.751")["issuer_uid"] == (
        "CHE-261.535.751"
    )


def test_footer_iban_of_the_known_vendor_read_once():
    from elsinore import second_look

    extraction = extract.to_extraction({"issuer_uid": "CHE-873.935.379", "iban": None})
    footer = ["Sutter Folien GmbH  IBAN: CH64 1724 1806 3538 6979 1  UID-Nr.: CHE-873.935.379", ""]
    assert second_look.apply_footer(extraction, footer).payment.iban == "CH6417241806353869791"


def test_footer_other_iban_needs_two_readings():
    from elsinore import second_look

    extraction = extract.to_extraction({"issuer_uid": "CHE-873.935.379", "iban": None})
    once = ["IBAN: CH93 0076 2011 6238 5295 7", "nothing"]
    assert second_look.apply_footer(extraction, once).payment.iban is None
    twice = ["IBAN: CH93 0076 2011 6238 5295 7", "IBAN CH9300762011623852957"]
    assert second_look.apply_footer(extraction, twice).payment.iban == "CH9300762011623852957"


def test_footer_uid_not_taken_next_to_a_more_frequent_near_miss():
    """A fake printed one digit off a vendor's UID, read three times, and two misreads of it into the
    real UID: the real UID is not taken."""
    from elsinore import second_look

    extraction = extract.to_extraction({"issuer_uid": None})
    footer = ["UID CHE-003.709.787"] * 3 + ["UID CHE-003.709.767"] * 2
    assert second_look.apply_footer(extraction, footer).issuer.uid is None
    clean = ["UID CHE-003.709.767"] * 2 + ["unreadable"]
    assert second_look.apply_footer(extraction, clean).issuer.uid == "CHE-003.709.767"
