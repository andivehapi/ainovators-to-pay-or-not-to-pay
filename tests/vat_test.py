import pytest

from elsinore import vat


@pytest.mark.parametrize(
    "text,net,gross,balance,amounts",
    [
        ("VAT 8.1% on 1'000.00 81.00", 1000, 1081, True, True),
        ("TVA 8,1 % sur 1 000,00 81,00", 1000, 1081, True, True),
        ("MwSt. 8.1% von 1’000.- 81.00", 1000, 1081, True, True),
        ("IVA 8.1% di 1000.00 81.00", 1000, 1081, True, True),
        ("Plus VAT 8.1 % on 1000.00 81.00", 1000, 1081, True, True),
        ("VAT 8% EUR 8,00", 100, 110, False, True),
        ("VAT 8% 10.00", 100, 110, True, False),
        ("VAT amount CHF 8.00", 100, 108, True, None),
        ("VAT 0% on 0.00 0.00", 0, 0, True, True),
        ("VAT 8% on −100.00 −8.00", -100, -108, True, True),
        ("VAT 8% 8.00", 100, 108.01, True, True),
        ("VAT 8% 8.00", 100, 108.02, False, True),
        ("VAT 2.6% on 100.00 2.60\nVAT 8.1% on 200.00 16.20", 300, 318.80, True, True),
        ("VAT 2.6% on 100.00 2.60\nVAT 8.1% on 200.00 16.20", 300, 320, False, True),
    ],
)
def test_printed_vat(text, net, gross, balance, amounts):
    result = vat.compare(text, net, gross)
    assert result["vat_balance_ok"] is balance
    assert result["vat_amounts_ok"] is amounts
    assert result["vat_evidence"]


@pytest.mark.parametrize(
    "text,net,gross",
    [
        ("VAT breakdown Net total 100.00", 100, 108),
        ("VAT No.: CHE-123.456.789", 100, 108),
        ("VAT 8.1%", 100, 108),
        ("VAT 8% 8.00\nVAT 2.6% unreadable", 100, 108),
        ("VAT 8% 8.00\nVAT 8% 8.00", 100, 116),
        ("VAT 8% on 50.00 4.00", 100, 108),
        ("VAT 8% 8.00\nDiscount 2.00", 100, 106),
        ("VAT 8% 8.00\nArrondi 0.02", 100, 108.02),
        ("VAT 8% 8.00", None, 108),
        ("VAT 8% 8.00", 100, None),
        ("VAT 8% 8.00", float("nan"), 108),
        ("VAT 8% 8.00", 100, float("inf")),
    ],
)
def test_ambiguous_vat_is_unknown(text, net, gross):
    assert vat.compare(text, net, gross) == {
        "vat_balance_ok": None,
        "vat_amounts_ok": None,
        "vat_evidence": [],
    }


def test_comparison_scores_validated_decisions_and_preserves_extractions():
    from elsinore.vat_comparison import compare
    from utils.models import GroundTruth, InvoiceExtraction

    extraction = InvoiceExtraction(subtotal=100, total=110)
    rows = [
        {"id": "a", "extraction": extraction.model_dump(), "disposition": "pay"},
        {"id": "b", "extraction": extraction.model_dump(), "disposition": "pay"},
    ]
    truths = [
        GroundTruth(id="a", extraction=extraction, disposition="not_pay"),
        GroundTruth(id="b", extraction=extraction, disposition="pay"),
    ]
    summary, details, candidates = compare(rows, truths, {"a": "VAT 8% 8.00", "b": ""})
    assert summary["baseline"]["classification_score"] == 0.5
    assert summary["candidate"]["classification_score"] == 1.0
    assert summary["corrected"] == 1 and summary["regressed"] == 0
    assert summary["baseline"]["extraction_score"] == summary["candidate"]["extraction_score"]
    assert rows[0]["disposition"] == "pay"
    assert candidates[0].extraction == extraction
    assert details[1]["candidate"] == "pay"


@pytest.mark.parametrize("problem", ["duplicate", "missing", "transcript", "empty"])
def test_comparison_rejects_incomplete_inputs(problem):
    from elsinore.vat_comparison import compare
    from utils.models import GroundTruth, InvoiceExtraction

    x = InvoiceExtraction(subtotal=100, total=108)
    rows = [{"id": "a", "extraction": x.model_dump(), "disposition": "pay"}]
    truths = [GroundTruth(id="a", extraction=x, disposition="pay")]
    texts = {"a": "VAT 8% 8.00"}
    if problem == "duplicate":
        rows *= 2
    elif problem == "missing":
        rows = []
    elif problem == "transcript":
        texts = {}
    else:
        rows[0]["extraction"] = None
    with pytest.raises(ValueError):
        compare(rows, truths, texts)


def test_rate_ocr_error_alone_does_not_refuse_payment():
    from elsinore import decide

    result = vat.compare("VAT 81% on 100.00 8.10", 100, 108.10)
    assert result["vat_amounts_ok"] is False
    assert not any(rule(result) for rule in decide.VAT_RULES.values())


def test_process_passes_transcript_to_checks_and_refuses_mismatched_vat(monkeypatch):
    from pathlib import Path

    from elsinore import company, extract, run
    from utils.models import InvoiceExtraction

    monkeypatch.setattr(
        company,
        "tables",
        lambda: {"vendor_by_uid": {}, "black_uid": {}, "black_iban": {}, "black_name": {}},
    )
    x = InvoiceExtraction(subtotal=100, total=110)
    monkeypatch.setattr(run.documents, "load", lambda _: {"kind": "text", "text": "VAT 8% 8.00"})
    monkeypatch.setattr(extract, "extract", lambda *a, **kw: (x, {}))
    result = run.process(Path("example.pdf"))
    assert result["checks"]["vat_balance_ok"] is False
    assert result["disposition"] == "not_pay"
    assert "vat_total_mismatch" in result["reasons"]


def test_unknown_vat_does_not_change_existing_decisions():
    from elsinore import decide

    valid = {"iban_valid": True, "uid_valid": True, "vendor_known": True, "totals_ok": True}
    assert decide.decide(valid) == ("pay", [])
    for state in (None, True):
        assert decide.decide({**valid, "vat_balance_ok": state}) == ("pay", [])
    assert decide.decide({**valid, "vat_balance_ok": False}) == ("not_pay", ["vat_total_mismatch"])
