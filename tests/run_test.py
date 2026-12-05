from pathlib import Path

from elsinore import run


def test_an_invoice_that_cannot_be_processed_is_held(monkeypatch, tmp_path):
    def broken(path, model=None):
        raise ValueError("unreadable PDF")

    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "doc-broken.pdf").write_bytes(b"not a pdf")
    monkeypatch.setattr(run.config, "DATA", tmp_path)
    monkeypatch.setattr(run.config, "ROOT", tmp_path)
    monkeypatch.setattr(run.config, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(run.config, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(run, "process", broken)
    monkeypatch.setattr("sys.argv", ["run", "--split", "test"])
    run.main()
    row = (tmp_path / "submission.csv").read_text().splitlines()[1]
    assert row.startswith("doc-broken,") and row.endswith(",not_pay")
    assert (
        Path(tmp_path / "cache" / "results" / "test.jsonl").read_text().count("processing_failed")
        == 1
    )
