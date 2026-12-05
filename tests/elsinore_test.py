"""Tests of our deterministic code: conversions and checks (no model calls)."""

import pytest

from elsinore import checks, extract, normalize, reference, repairs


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
    assert repairs.printed_uids(text) == ["CHE-626.912.324"]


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
    assert repairs.due_from_terms(raw, "Zahlbar innert 30 Tagen netto")["due_on"] == "2026-01-14"


INVOICE_WITH_TERMS = """CODICE CLIENTE 80.613 DATA 17.09.25
CONSEGNATO IL 14.09.25 SCADENZA 27.09.25
ENE-503 Teleriscaldamento 3250.00 kWh 0.17 552.50 Fr.
13.09.25· Documento di trasporto BL497688
Termine di pagamento: 10 giorni netti"""


def test_issue_date_must_agree_with_due_date_and_term():
    # Apertus took the delivery date of an item line; 27.09.25 minus 10 days is the DATA line.
    raw = {"issued_on": "13.09.25", "due_on": "27.09.25"}
    assert repairs.issue_date_from_terms(raw, INVOICE_WITH_TERMS)["issued_on"] == "17.09.25"


def test_issue_date_kept_when_it_agrees_or_nothing_labelled_fits():
    agrees = {"issued_on": "17.09.25", "due_on": "27.09.25"}
    assert repairs.issue_date_from_terms(agrees, INVOICE_WITH_TERMS) == agrees
    # 27.09.25 minus 10 days is printed only on an item line without a date label.
    unlabelled = INVOICE_WITH_TERMS.replace("DATA 17.09.25", "DATA 16.09.25").replace(
        "13.09.25·", "17.09.25·"
    )
    raw = {"issued_on": "16.09.25", "due_on": "27.09.25"}
    assert repairs.issue_date_from_terms(raw, unlabelled) == raw


INVOICE_WITHOUT_ISSUE_DATE = """Fattura 0001/2025
PERIODO DI RIFERIMENTO: 01.10.2025-31.10.2025; DATA DOCUMENTO: 04.11.2025
04.12.2025
17.10.2025 - Documento di trasporto LS-626308"""


def test_missing_issue_date_is_read_after_an_issue_date_label():
    # Apertus left the issue date empty; the page prints it after "DATA DOCUMENTO".
    raw = {"issued_on": None, "due_on": "04.12.2025"}
    fixed = repairs.apply_issue_date_from_text(raw, INVOICE_WITHOUT_ISSUE_DATE)
    assert fixed["issued_on"] == "04.11.2025"


def test_issue_date_label_over_a_row_of_dates_takes_its_own_column():
    text = "Order date Invoice date\n28.10.2025 04.11.2025"
    fixed = repairs.apply_issue_date_from_text({"issued_on": None}, text)
    assert fixed["issued_on"] == "04.11.2025"


def test_two_dates_in_the_due_date_are_the_issue_date_and_the_due_date():
    # "DATE DE FACTURATION  PAYABLE JUSQU'AU" above "30.06.24 10.07.24": Apertus put both dates
    # into the due date and left the issue date empty.
    fixed = repairs.split_date_pair({"issued_on": None, "due_on": "30.06.24 10.07.24"})
    assert (fixed["issued_on"], fixed["due_on"]) == ("30.06.24", "10.07.24")
    # The label fallback has filled the issue date already: only the due date is corrected.
    fixed = repairs.split_date_pair({"issued_on": "30.06.24", "due_on": "30.06.24 10.07.24"})
    assert (fixed["issued_on"], fixed["due_on"]) == ("30.06.24", "10.07.24")
    # One date, or an issue date that is not the earlier one of the pair: nothing changes.
    for raw in (
        {"issued_on": None, "due_on": "10.07.24"},
        {"issued_on": "01.06.24", "due_on": "30.06.24 10.07.24"},
    ):
        assert repairs.split_date_pair(raw) == raw


def test_date_de_facturation_is_an_issue_date_label():
    text = "DATE DE FACTURATION PAYABLE JUSQU'AU\n30.06.24 10.07.24"
    fixed = repairs.apply_issue_date_from_text({"issued_on": None}, text)
    assert fixed["issued_on"] == "30.06.24"


def test_issue_date_from_apertus_is_never_replaced_by_the_label():
    raw = {"issued_on": "05.11.2025"}
    assert repairs.apply_issue_date_from_text(raw, INVOICE_WITHOUT_ISSUE_DATE) == raw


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
    cleaned = repairs.clean_uid({"issuer_uid": printed_uid}, text, footer)["issuer_uid"]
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
    assert repairs.require_total_label(raw, net_only)["total"] is None
    with_total = {"text": "Imponibile 12 735.00\nTotale da pagare 12 735.00", "qr": None}
    assert repairs.require_total_label(raw, with_total)["total"] == "12735.00"
    from_qr = {"text": "Dettaglio IVA Imponibile 12 735.00", "qr": {"total": 12735.0}}
    assert repairs.require_total_label(raw, from_qr)["total"] == "12735.00"
    vat_added = {"total": "13766.54", "subtotal": "12735.00"}
    assert repairs.require_total_label(vat_added, net_only)["total"] == "13766.54"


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
    assert repairs.repair_uid_letters(raw, "UID:CHE-97L555.415")["issuer_uid"] == "CHE-261.535.751"
    assert repairs.repair_uid_letters({"issuer_uid": None}, "UID:CHE-26L535.751")["issuer_uid"] == (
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


SUMMARY_IT = """CASTELLETTO IVA SUBTOTALE 258'570.00
ALIQUOTA IMPONIBILE IMPOSTA IMPOSTA 20'830.32
8.1% 256'500.00 20'776.50
2.6% 2'070.00 53.82 IMPORTO TOTALE CHF 279'400.32"""

SUMMARY_DE = """Steuerbetrage Total exkl. MWST 3'673.-
Steuersatz Nettobetrag MWST MWST 295.98
8.1% 3'645.- 295.25
2.6 % 28.- 0.73 Total inkl. MWST 3'968.98 Fr."""


@pytest.mark.parametrize(
    "text, net, total, expected",
    [
        # Apertus took the base of the 8.1% row; the labelled subtotal balances with the VAT.
        (SUMMARY_IT, "256'500.00", "279'400.32", 258570.0),
        (SUMMARY_DE, "3'645.-", "3'968.98", 3673.0),
        # The net read already balances: unchanged.
        (SUMMARY_IT, "258'570.00", "279'400.32", "258'570.00"),
        # Printed numbers that really do not add up: no labelled amount balances, unchanged.
        (SUMMARY_IT, "256'500.00", "280'000.00", "256'500.00"),
        # Total = net (VAT not added) is left to its own rule.
        (SUMMARY_IT, "279'400.32", "279'400.32", "279'400.32"),
    ],
)
def test_net_from_label(text, net, total, expected):
    raw = {"subtotal": net, "total": total}
    assert repairs.net_from_label(raw, {"text": text})["subtotal"] == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("15février2026", "2026-02-15"),
        ("5décembre2025", "2025-12-05"),
        ("15 février 2026", "2026-02-15"),
    ],
)
def test_dates_without_spaces(raw, expected):
    assert normalize.to_date(raw) == expected


@pytest.mark.parametrize(
    "number, text, qr, kept",
    [
        ("0017/2025", "Rechnung Nr. 0017 / 2025", None, True),
        ("20241125-001", "Rechnung Nr.\nDatum 25.11.2024", None, False),  # made up by Apertus
        ("00033", "no number in the text", {"message": "Invoice 00033"}, True),
    ],
)
def test_require_printed_number(number, text, qr, kept):
    out = repairs.require_printed_number({"number": number}, {"text": text, "qr": qr})
    assert (out["number"] == number) is kept


def test_city_keeps_its_canton():
    raw = {"issuer_city": "Ecublens", "issuer_zip": "1024"}
    doc = {"text": "Chemin des Rosiers 129\n1024 Ecublens VD\nSwitzerland", "qr": None}
    assert repairs.city_with_canton(raw, doc)["issuer_city"] == "Ecublens VD"
    assert (
        repairs.city_with_canton(raw, {"text": "1024 Ecublens", "qr": None})["issuer_city"]
        == "Ecublens"
    )
    assert (
        repairs.city_with_canton(raw, {**doc, "qr": {"city": "Ecublens"}})["issuer_city"]
        == "Ecublens"
    )


@pytest.mark.parametrize(
    "iban, expected",
    [
        ("CH53 3163 9044 3756 4216 7", "CH53 3163 9044 3756 4216 7"),
        ("CH44 2572 1772 5480", None),  # 16 characters: a CH IBAN has 21
        ("IBAN: UID-Nr.: Gerichtsstand ist Biel/", None),
        ("CH53 3163 9044 3756 4216 8", "CH53 3163 9044 3756 4216 8"),  # wrong check digit: kept
    ],
)
def test_drop_impossible_iban(iban, expected):
    assert repairs.drop_impossible_iban({"iban": iban})["iban"] == expected


def test_repair_legal_form():
    assert (
        repairs.repair_legal_form({"issuer_name": "Moretti S.r.I.s."})["issuer_name"]
        == "Moretti S.r.l.s."
    )
    assert (
        repairs.repair_legal_form({"issuer_name": "Schiltz S.à r.I."})["issuer_name"]
        == "Schiltz S.à r.l."
    )
    assert repairs.repair_legal_form({"issuer_name": "Ivo Ruf AG"})["issuer_name"] == "Ivo Ruf AG"


def test_labelled_net_stays_on_its_line():
    # This layout prints every amount above its caption: "SUBTOTALE" is not followed by the net.
    text = "28'584.80\nSUBTOTALE\n2'315.37\nIMPORTO IVA\n30'900.17 EUR\nIMPORTO TOTALE"
    assert (
        repairs.labelled_net({"subtotal": "28'584.80"}, {"text": text})["subtotal"] == "28'584.80"
    )


def test_wrapped_rf_reference_needs_its_check_digits():
    text = "6987 Caslano regazzoni.ch Causale: RF58 0852\nWeb www.ruffoni- 3495 0993"
    assert reference.from_text(text) == "RF58085234950993"
    assert reference.from_text(text.replace("0993", "0994")) is None


def test_zip_from_text_only_when_the_zip_has_no_digit():
    doc = {"text": "EM 2163 Luxemburg 16, Rue de la Montagne"}
    raw = {"issuer_zip": "Luxemburg", "issuer_city": "Luxemburg"}
    assert repairs.zip_from_text(raw, doc)["issuer_zip"] == "2163"
    raw = {"issuer_zip": "2160", "issuer_city": "Luxemburg"}
    assert repairs.zip_from_text(raw, doc)["issuer_zip"] == "2160"


def test_complete_abbreviation():
    doc = {"text": "Krüger Gebäudereinigung e.K.\nTelephone", "qr": None}
    raw = {"issuer_name": "Krüger Gebäudereinigung e.K"}
    assert repairs.complete_abbreviation(raw, doc)["issuer_name"] == "Krüger Gebäudereinigung e.K."
    plain = {"issuer_name": "Ivo Ruf AG"}  # no inner dots: a dot after it ends a sentence
    assert repairs.complete_abbreviation(plain, {"text": "Ivo Ruf AG.", "qr": None}) == plain
    from_qr = {**doc, "qr": {"name": "Krüger Gebäudereinigung e.K"}}
    assert repairs.complete_abbreviation(raw, from_qr)["issuer_name"] == raw["issuer_name"]


def test_repair_l_apostrophe():
    raw = {"issuer_name": "Jacoby S.à r.l.", "issuer_street": "Rue de I'Industrie"}
    assert repairs.repair_l_apostrophe(raw)["issuer_street"] == "Rue de l'Industrie"
    kept = {"issuer_street": "Via dell'Industria", "issuer_name": "L'Atelier SA"}
    assert repairs.repair_l_apostrophe(kept) == kept


def test_currency_from_text():
    doc = {"text": "Total Fr. 1'250.00\nZahlbar innert 30 Tagen", "qr": None}
    assert repairs.currency_from_text({"currency": "EUR"}, doc)["currency"] == "CHF"
    both = {"text": "Total CHF 1'250.00 (EUR 1'310.00)", "qr": None}
    assert repairs.currency_from_text({"currency": "EUR"}, both)["currency"] == "EUR"
    euro = {"text": "Gesamtbetrag 980,00 €", "qr": None}
    assert repairs.currency_from_text({"currency": "CHF"}, euro)["currency"] == "EUR"
    from_qr = {"text": "Total Fr. 1'250.00", "qr": {"currency": "EUR"}}
    assert repairs.currency_from_text({"currency": "EUR"}, from_qr)["currency"] == "EUR"


def test_amount_with_currency_word_fr():
    assert normalize.to_amount("11'654.50 Fr.") == 11654.5
    assert normalize.to_amount("Fr. 2,556.57") == 2556.57
    assert normalize.to_amount("1.234,50.") == 1234.5
    assert normalize.to_amount("CHF 1'250.-") == 1250.0


def test_date_with_letter_o_for_zero():
    assert normalize.to_date("30/o1/2026") == "2026-01-30"
    assert normalize.to_date("3 ottobre 2025") == "2025-10-03"


def test_iban_from_page():
    text = "Via Milano, 150 IT37H9320287526839284227463 IT17400050914"
    doc = {"text": text}
    assert repairs.iban_from_page({"iban": None}, doc)["iban"] == "IT37H9320287526839284227463"
    two = {"text": text + "\nCH37 2256 3962 4072 4637 2"}
    assert repairs.iban_from_page({"iban": None}, two)["iban"] is None
    ours = {"iban": "CH3722563962407246372"}
    assert repairs.iban_from_page(ours, doc) == ours


def test_street_without_its_own_house_number():
    assert normalize.split_street("23 Avenue Jean Jaurès", "23") == ("Avenue Jean Jaurès", "23")
    assert normalize.split_street("Bahnhofstrasse 12", "12") == ("Bahnhofstrasse", "12")
    assert normalize.split_street("Via 4 Novembre", "12") == ("Via 4 Novembre", "12")


def test_dutch_postcode_keeps_its_letters():
    doc = {"text": "Europalaan 78\n8911 KH Leeuwarden"}
    raw = {"issuer_zip": "8911", "issuer_city": "Leeuwarden", "issuer_country": "NL"}
    assert repairs.dutch_postcode(raw, doc)["issuer_zip"] == "8911 KH"
    swiss = {"issuer_zip": "8004", "issuer_city": "Zürich", "issuer_country": "CH"}
    assert repairs.dutch_postcode(swiss, {"text": "8004 ZH Zürich"}) == swiss


# A fresh Apertus call on test invoice doc-4809853bd01b copied the delivery-note number.
PAGANI = """Bolla n. 4933033 Packaging Pagani SaglVia al Fiume 52 6926 Montagnola
Rif. ordine 749596 Austrasse 39
Fattura
Data: 2024-03-19; Pagabile entro il: 2024-04-18; N°documento: 00011
"""


def test_a_delivery_note_number_is_not_the_invoice_number():
    raw = repairs.not_another_documents_number({"number": "4933033"}, PAGANI)
    assert raw["number"] is None
    assert repairs.labelled_number(raw, PAGANI)["number"] == "00011"
    assert repairs.not_another_documents_number({"number": "749596"}, PAGANI)["number"] is None


def test_the_invoice_number_itself_is_kept():
    assert repairs.not_another_documents_number({"number": "00011"}, PAGANI)["number"] == "00011"
    # The QR message is a deterministic source: the guard leaves its number alone.
    qr = {"message": "Fattura 4933033"}
    assert (
        repairs.not_another_documents_number({"number": "4933033"}, PAGANI, qr)["number"]
        == "4933033"
    )
