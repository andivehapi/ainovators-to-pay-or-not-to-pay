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
