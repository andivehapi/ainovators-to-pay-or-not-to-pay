import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd
import pytest

from elsinore import config, documents, evidence, extract, llm, run


def test_gateway_retries_deduplicates_and_counts_usage(tmp_path, monkeypatch):
    calls = []

    def respond(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"total":"42"}'}}],
                "usage": {"total_tokens": 17},
            },
        )

    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(config, "LLM_API_KEY", "test-only")
    monkeypatch.setattr(llm, "_client", httpx.Client(transport=httpx.MockTransport(respond)))
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    monkeypatch.setattr(llm, "_stats", llm.Counter())
    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(lambda _: llm.chat([{"role": "user", "content": "test"}]), range(2)))
    assert len(calls) == 2 and result[0] == result[1]
    assert llm.stats() == {"requests": 2, "cache_hits": 1, "total_tokens": 17}


def test_local_evidence_and_decimal_tax(monkeypatch):
    monkeypatch.setattr(evidence.company, "tables", lambda: {"vendors": []})
    text = (
        "Invoice No 00042\nDate 04.09.2025\nSubtotal EUR 100,00\nVAT 8% EUR 8,00\nTotal EUR 110,00"
    )
    x, _ = extract.extract({"text": text}, offline=True)
    assert x.number == "00042" and x.issued_on.isoformat() == "2025-09-04"
    assert x.total == 110 and evidence.tax_balance(text, x.subtotal, x.total) is False
    assert evidence.tax_balance(text, 100, 108) is True


def test_targeted_correction_uses_only_short_excerpts(monkeypatch):
    monkeypatch.setattr(evidence.company, "tables", lambda: {"vendors": []})
    calls = []

    def chat(messages, **kwargs):
        calls.append(messages)
        return '{"total":"10.00"}' if len(calls) == 1 else '{"total":"12.00"}'

    monkeypatch.setattr(llm, "chat", chat)
    x, _ = extract.extract({"kind": "text", "text": "private unrelated line\nTotal EUR 12.00"})
    assert x.total == 12 and len(calls) == 2
    assert "INVOICE TEXT" not in calls[1][-1]["content"]


def test_train_partitions_disjoint():
    paths = [Path(str(i)) for i in range(400)]
    val = run.cohort(paths, "validation")
    hold = run.cohort(paths, "holdout")
    assert len(set(val) | set(hold) | set(paths[:40])) == 120


def test_checkpoint_and_sample_order(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "DATA", tmp_path)

    def process(path, *_):
        return {"id": path.stem, "extraction": {}, "disposition": "pay"}

    monkeypatch.setattr(run, "process", process)
    rows = {}
    for ident in ["b", "a"]:
        p = tmp_path / (ident + ".pdf")
        p.write_bytes(b"example")
        row, hit = run.checkpoint(p, tmp_path / "cache", "model", True)
        assert not hit
        assert run.checkpoint(p, tmp_path / "cache", "model", True) == (row, True)
        rows[ident] = row
    (tmp_path / "submission.csv").write_text("id,extraction,disposition\na,,\nb,,\n")
    with pytest.raises(ValueError, match="missing"):
        run.export({"a": rows["a"]}, ["a"], "test", {})
    archive = run.export(rows, list(rows), "test", {})
    table = pd.read_csv(archive)
    assert table.id.tolist() == ["a", "b"] and json.loads(table.extraction[0])["number"] is None


def test_cached_ocr_is_reused(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CACHE", tmp_path)
    p = tmp_path / "scan.pdf"
    p.write_bytes(b"scan")
    key = documents.hashlib.sha256(b"scan").hexdigest()[:24]
    target = tmp_path / "ocr" / f"{key}.txt"
    target.parent.mkdir()
    target.write_text("Invoice No 0029")
    assert documents.ocr_cached(p, []) == "Invoice No 0029"


def test_malformed_currency_values():
    from elsinore import normalize, qrcode

    assert normalize.to_amount("CHF 1.20 or 3.40") is None
    assert normalize.to_amount("EUR −1.05") == -1.05
    assert qrcode.parse("BCD\n002\n1\nSCT\n\nACME\nCH000000\nEURinvalid")["total"] is None


def test_permanent_auth_error_is_immediate(monkeypatch, tmp_path):
    calls = []

    def unauthorized(request):
        calls.append(request)
        return httpx.Response(401)

    monkeypatch.setattr(config, "LLM_API_KEY", "fake")
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(llm, "_client", httpx.Client(transport=httpx.MockTransport(unauthorized)))
    with pytest.raises(httpx.HTTPStatusError):
        llm.preflight("model")
    assert len(calls) == 1 and not list(tmp_path.rglob("*.json"))


def test_reject_invalid_completion_then_retry(monkeypatch, tmp_path):
    answers = iter(["{}", '{"number":"001"}'])

    def response(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": next(answers)}}]})

    monkeypatch.setattr(config, "LLM_API_KEY", "fake")
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(llm, "_client", httpx.Client(transport=httpx.MockTransport(response)))
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    assert json.loads(llm.chat([], expected=["number"])) == {"number": "001"}


def test_scanned_image_to_validated_invoice(tmp_path, monkeypatch):
    import shutil

    from PIL import Image, ImageDraw, ImageFont

    from elsinore import company

    if not shutil.which("tesseract"):
        pytest.skip("requires Tesseract")
    if not set(documents.OCR_LANGS.split("+")).issubset(documents.pytesseract.get_languages()):
        pytest.skip("requires four OCR language packs")
    monkeypatch.setattr(config, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(
        company,
        "tables",
        lambda: {
            "vendors": [],
            "vendor_by_uid": {},
            "black_uid": {},
            "black_iban": {},
            "black_name": {},
        },
    )
    page = Image.new("RGB", (1200, 500), "white")
    drawing = ImageDraw.Draw(page)
    drawing.multiline_text(
        (60, 40),
        "Invoice No 00042\nIssue date 04.09.2025\nSubtotal EUR 100.00\nTotal EUR 108.00",
        fill="black",
        font=ImageFont.load_default(size=42),
        spacing=12,
    )
    path = tmp_path / "invoice.png"
    page.save(path)
    row = run.process(path, offline=True)
    assert row["extraction"]["number"] == "00042" and row["extraction"]["total"] == 108
    assert row["field_support"]["number"] == "transcript_match"
    layout = json.loads(next((config.CACHE / "ocr").glob("*.json")).read_text())
    assert any(w["box"][2] > 0 for w in layout[0])
    assert run.process(path, offline=True)["extraction"] == row["extraction"]
