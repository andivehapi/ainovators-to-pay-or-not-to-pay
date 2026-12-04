import math

from elsinore import paddle_lines


def page(words, angle_deg=0.0):
    """A fake PaddleOCR page: words as (text, x0, y0, width, height) on a page tilted by angle."""
    a = math.radians(angle_deg)
    c, s = math.cos(a), math.sin(a)

    def turn(x, y):
        return [round(x * c - y * s), round(x * s + y * c)]

    texts, polys = [], []
    for text, x0, y0, w, h in words:
        texts.append(text)
        polys.append([turn(x0, y0), turn(x0 + w, y0), turn(x0 + w, y0 + h), turn(x0, y0 + h)])
    return {"texts": texts, "polys": polys}


def test_tilted_label_and_amount_stay_on_one_line():
    # At -2.7 degrees the amount 400 px to the right sits about 19 px higher than its label.
    p = page(
        [
            ("TOTAL EXCL. VAT", 700, 1920, 200, 32),
            ("Fr. 46'585.83", 1100, 1920, 160, 32),
            ("TOTAL", 700, 2020, 100, 34),
            ("Fr. 50'357.42", 1100, 2020, 190, 34),
        ],
        angle_deg=-2.7,
    )
    assert paddle_lines.lines_from_page(p) == [
        "TOTAL EXCL. VAT Fr. 46'585.83",
        "TOTAL Fr. 50'357.42",
    ]


def test_value_between_the_two_lines_of_its_label():
    p = page(
        [
            ("Svizzera", 294, 1010, 127, 33),
            ("DATA", 1052, 1017, 90, 34),
            ("11 giugno 2025", 1336, 1039, 215, 38),
            ("EMISSIONE", 1053, 1062, 182, 32),
            ("DATA DI", 1052, 1113, 138, 35),
            ("11 luglio 2025", 1338, 1134, 199, 38),
            ("SCADENZA", 1055, 1159, 172, 32),
        ]
    )
    assert paddle_lines.lines_from_page(p) == [
        "Svizzera",
        "DATA EMISSIONE 11 giugno 2025",
        "DATA DI SCADENZA 11 luglio 2025",
    ]


def test_address_lines_are_not_taken_for_a_wrapped_label():
    # Left: a street and a city with digits; right: a web address between them. No join.
    p = page(
        [
            ("Europalaan 78", 300, 500, 200, 32),
            ("Website www.friesland-foods.com", 900, 522, 420, 32),
            ("8911 KH Leeuwarden", 300, 545, 260, 32),
        ]
    )
    assert paddle_lines.lines_from_page(p) == [
        "Europalaan 78",
        "Website www.friesland-foods.com",
        "8911 KH Leeuwarden",
    ]


def test_headings_over_values_become_pairs():
    p = page(
        [
            ("Invoice #", 127, 872, 122, 32),
            ("Period", 318, 870, 89, 32),
            ("Date of issue", 670, 870, 165, 32),
            ("Pay by", 893, 870, 80, 32),
            ("0001/2026", 128, 907, 133, 32),
            ("2025-12-01-2025-12-31", 319, 906, 293, 32),
            ("2026-01-18", 668, 905, 141, 32),
            ("2026-01-28", 893, 905, 145, 32),
        ]
    )
    pairs = (
        "Invoice #: 0001/2026; Period: 2025-12-01-2025-12-31; "
        "Date of issue: 2026-01-18; Pay by: 2026-01-28"
    )
    assert paddle_lines.lines_from_page(p) == [pairs]


def test_headings_over_values_pair_column_by_column():
    # A slight leftover tilt: each value is 32 px under its heading, but the lowest heading
    # is only 14 px above the highest value.
    p = page(
        [
            ("Invoice #", 127, 860, 122, 32),
            ("Period", 318, 866, 89, 32),
            ("Date of issue", 670, 872, 165, 32),
            ("Pay by", 893, 878, 80, 32),
            ("0001/2026", 128, 892, 133, 32),
            ("2025-12-01-2025-12-31", 319, 898, 293, 32),
            ("2026-01-18", 668, 904, 141, 32),
            ("2026-01-28", 893, 910, 145, 32),
        ]
    )
    pairs = (
        "Invoice #: 0001/2026; Period: 2025-12-01-2025-12-31; "
        "Date of issue: 2026-01-18; Pay by: 2026-01-28"
    )
    assert paddle_lines.lines_from_page(p) == [pairs]


def test_item_table_header_is_not_paired():
    # No heading names a date: the first item row stays a row of its own.
    p = page(
        [
            ("Pos.", 100, 800, 60, 30),
            ("Description", 300, 800, 160, 30),
            ("Qty", 900, 800, 50, 30),
            ("Amount", 1200, 800, 110, 30),
            ("1", 100, 840, 15, 30),
            ("Servomotor", 300, 840, 150, 30),
            ("20", 900, 840, 30, 30),
            ("14'000.00", 1200, 840, 130, 30),
        ]
    )
    assert paddle_lines.lines_from_page(p) == [
        "Pos. Description Qty Amount",
        "1 Servomotor 20 14'000.00",
    ]


def test_transcript_has_page_markers():
    p = page([("Rechnung", 100, 100, 150, 30)])
    assert paddle_lines.transcript([p, p]) == "--- page 1 ---\nRechnung\n--- page 2 ---\nRechnung"
