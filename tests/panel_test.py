"""The review panel shows the pipeline's saved decisions unchanged (no model calls, no re-deciding)."""

import json

import pandas as pd
import pytest

from elsinore import config, panel


@pytest.fixture
def results(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CACHE", tmp_path)
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    panel._DATASET_CACHE.clear()
    rows = [
        {"id": "doc-b", "disposition": "pay", "reasons": [], "extraction": {"total": 10.0}},
        {"id": "doc-c", "disposition": "not_pay", "reasons": ["vendor_unknown"], "extraction": {}},
        {
            "id": "doc-a",
            "disposition": "not_pay",
            "reasons": ["already_paid"],
            "extraction": {},
            "error": None,
        },
        {
            "id": "doc-d",
            "disposition": "not_pay",
            "reasons": [],
            "extraction": {},
            "error": "timeout",
        },
    ]
    (tmp_path / "results").mkdir()
    path = tmp_path / "results" / "test.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    yield rows, path
    panel._DATASET_CACHE.clear()


def test_rows_are_served_as_saved(results):
    rows, _ = results
    served, source = panel.load_invoices("test")
    assert source == "results/test.jsonl"
    assert sorted(served, key=lambda row: row["id"]) == sorted(rows, key=lambda row: row["id"])


def test_errors_then_refusals_then_payments(results):
    served, _ = panel.load_invoices("test")
    assert [row["id"] for row in served] == ["doc-d", "doc-a", "doc-c", "doc-b"]


def test_a_new_run_is_picked_up(results):
    _, path = results
    panel.load_invoices("test")
    path.write_text(
        json.dumps({"id": "doc-z", "disposition": "pay", "extraction": {}}) + "\n", encoding="utf-8"
    )
    served, _ = panel.load_invoices("test")
    assert [row["id"] for row in served] == ["doc-z"]


def test_unknown_split_is_refused(results):
    with pytest.raises(ValueError):
        panel.load_invoices("validation")


def test_export_is_the_csv_the_pipeline_writes(tmp_path):
    rows = [
        {"id": "doc-b", "disposition": "pay", "extraction": {"issuer": {"name": 'Zürich, "AG"'}}},
        {"id": "doc-a", "disposition": "not_pay", "extraction": {"total": 1.5}},
    ]
    # The same table elsinore.run builds and writes with pandas
    table = pd.DataFrame(
        [
            {
                "id": r["id"],
                "extraction": json.dumps(r["extraction"], ensure_ascii=False),
                "disposition": r["disposition"],
            }
            for r in sorted(rows, key=lambda r: r["id"])
        ]
    )
    table.to_csv(tmp_path / "submission.csv", index=False)
    assert panel.export_csv(rows) == (tmp_path / "submission.csv").read_text(encoding="utf-8")
