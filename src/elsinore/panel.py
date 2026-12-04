"""Serve the local invoice review panel and read-only invoice data API."""

import argparse
import csv
import hashlib
import io
import json
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import checks, config, decide, documents, extract

ROOT = config.ROOT
PANEL_DIST = ROOT / "panel" / "dist"
VALID_ID = re.compile(r"^[a-zA-Z0-9_-]+$")
_DATASET_CACHE: dict[str, tuple[tuple[int, ...], list[dict], str]] = {}
_PDF_INDEX_CACHE: dict[str, dict[str, Path]] = {}
_OCR_TEXT_CACHE: dict[str, str] = {}


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _invoice_pdf(split: str, invoice_id: str) -> Path | None:
    if split not in {"train", "test"} or not VALID_ID.fullmatch(invoice_id):
        return None
    data_root = config.DATA.resolve()
    return next(
        (
            path
            for path in data_root.glob(f"**/{split}/{invoice_id}.pdf")
            if path.resolve().is_relative_to(data_root)
        ),
        None,
    )


def _pdf_index(split: str) -> dict[str, Path]:
    if split not in _PDF_INDEX_CACHE:
        data_root = config.DATA.resolve()
        _PDF_INDEX_CACHE[split] = {
            path.stem: path
            for path in data_root.glob(f"**/{split}/*.pdf")
            if path.resolve().is_relative_to(data_root)
        }
    return _PDF_INDEX_CACHE[split]


def _ocr_text(pdf: Path) -> str:
    key = hashlib.sha256(pdf.read_bytes()).hexdigest()[:24]
    if key not in _OCR_TEXT_CACHE:
        ocr_path = config.CACHE / "ocr" / f"{key}.txt"
        _OCR_TEXT_CACHE[key] = (
            ocr_path.read_text(encoding="utf-8") if ocr_path.is_file() else documents.read_text(pdf)
        )
    return _OCR_TEXT_CACHE[key]


def _recover_row(row: dict, text: str) -> bool:
    """Apply explicit OCR labels to fields the model missed and refresh their checks."""
    raw = dict(row.get("raw") or {})
    evidence = {}
    if not row.get("extraction", {}).get("issued_on"):
        date_evidence = extract.issue_date_from_text(text)
        if date_evidence:
            raw["issued_on"] = date_evidence["printed_date"]
            evidence["issued_on"] = date_evidence
    raw, labelled = extract.recover_labeled_fields(raw, text)
    evidence.update(labelled)
    if not evidence:
        return False

    corrected = extract.to_extraction(raw).model_dump(mode="json")
    extraction = dict(row.get("extraction") or {})
    for field in evidence:
        extraction[field] = corrected[field]
    row["raw"] = raw
    row["extraction"] = extraction
    row["field_evidence"] = evidence

    if not row.get("error"):
        invoice = extract.InvoiceExtraction.model_validate(extraction)
        results = checks.run_all(invoice, text)
        disposition, reasons = decide.decide(results)
        row["checks"] = results
        row["disposition"] = disposition
        row["reasons"] = reasons
    return True


def load_invoices(split: str) -> tuple[list[dict], str]:
    """Load the latest test run or the frozen train run plus its VAT comparison."""
    if split not in {"train", "test"}:
        raise ValueError("split must be 'train' or 'test'")
    if split == "train":
        baseline = config.CACHE / "vat-evaluation" / "baseline" / "train.jsonl"
        details_path = config.CACHE / "vat-evaluation" / "comparison" / "details.jsonl"
        result_path = baseline if baseline.is_file() else config.CACHE / "results" / "train.jsonl"
        source = str(result_path.relative_to(ROOT))
    else:
        result_path = config.CACHE / "results" / "test.jsonl"
        source = str(result_path.relative_to(ROOT))

    comparison_path = config.CACHE / "vat-evaluation" / "comparison" / "details.jsonl"
    signature = tuple(
        path.stat().st_mtime_ns if path.is_file() else 0
        for path in (result_path, comparison_path if split == "train" else result_path)
    )
    cached = _DATASET_CACHE.get(split)
    if cached and cached[0] == signature:
        return cached[1], cached[2]

    rows = _read_jsonl(result_path)
    if split == "train" and result_path == config.CACHE / "vat-evaluation" / "baseline" / "train.jsonl":
        details = {row["id"]: row for row in _read_jsonl(comparison_path)}
        for row in rows:
            detail = details.get(row.get("id"))
            if not detail:
                continue
            row["disposition"] = detail.get("candidate", row.get("disposition"))
            row["reasons"] = list(dict.fromkeys((row.get("reasons") or []) + (detail.get("reasons") or [])))
            row.setdefault("checks", {}).update(
                {
                    "vat_balance_ok": detail.get("vat_balance_ok"),
                    "vat_amounts_ok": detail.get("vat_amounts_ok"),
                    "vat_evidence": detail.get("vat_evidence", []),
                }
            )

    pdfs = _pdf_index(split)
    for row in rows:
        if pdf := pdfs.get(row.get("id", "")):
            _recover_row(row, _ocr_text(pdf))

    # Refusals and processing failures rise to the top of the work queue.
    rows.sort(key=lambda row: (0 if row.get("error") else 1 if row.get("disposition") == "not_pay" else 2, row.get("id", "")))
    _DATASET_CACHE[split] = (signature, rows, source)
    return rows, source


class PanelHandler(SimpleHTTPRequestHandler):
    """Expose invoice records and their local PDFs without allowing file traversal."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PANEL_DIST), **kwargs)

    def _send_json(self, payload: object, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - standard library handler API
        parsed = urlparse(self.path)
        if parsed.path == "/api/invoices":
            split = parse_qs(parsed.query).get("split", ["test"])[0]
            if split not in {"train", "test"}:
                self._send_json({"error": "split must be 'train' or 'test'"}, 400)
                return
            invoices, source = load_invoices(split)
            self._send_json({"split": split, "source": source, "invoices": invoices})
            return
        if parsed.path == "/api/export":
            split = parse_qs(parsed.query).get("split", ["test"])[0]
            if split not in {"train", "test"}:
                self._send_json({"error": "split must be 'train' or 'test'"}, 400)
                return
            invoices, _ = load_invoices(split)
            output = io.StringIO(newline="")
            writer = csv.writer(output)
            writer.writerow(["id", "extraction", "disposition"])
            for invoice in sorted(invoices, key=lambda row: row.get("id", "")):
                writer.writerow(
                    [
                        invoice.get("id", ""),
                        json.dumps(invoice.get("extraction", {}), ensure_ascii=False),
                        invoice.get("disposition", ""),
                    ]
                )
            body = output.getvalue().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{split}_invoices.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path.startswith("/api/recover/"):
            parts = [unquote(part) for part in parsed.path.split("/")]
            if len(parts) != 5 or parts[2] != "recover":
                self.send_error(404)
                return
            split, invoice_id = parts[3], parts[4]
            pdf = _invoice_pdf(split, invoice_id)
            if pdf is None:
                self.send_error(404)
                return
            rows, _ = load_invoices(split)
            row = next((invoice for invoice in rows if invoice.get("id") == invoice_id), None)
            if row is None:
                self.send_error(404)
                return
            self._send_json(
                {
                    "extraction": row.get("extraction", {}),
                    "checks": row.get("checks", {}),
                    "disposition": row.get("disposition", "not_pay"),
                    "reasons": row.get("reasons", []),
                    "evidence": row.get("field_evidence", {}),
                }
            )
            return
        if parsed.path.startswith("/api/document/"):
            parts = [unquote(part) for part in parsed.path.split("/")]
            if len(parts) != 5 or parts[2] != "document":
                self.send_error(404)
                return
            # The route is /api/document/{split}/{invoice-id}; trailing slashes are rejected.
            split, invoice_id = parts[3], parts[4]
            if not VALID_ID.fullmatch(invoice_id) or split not in {"train", "test"}:
                self.send_error(404)
                return
            self._serve_pdf(split, invoice_id)
            return
        if parsed.path == "/" and not (PANEL_DIST / "index.html").is_file():
            self._send_json(
                {
                    "message": "The invoice panel has not been built yet.",
                    "next": "cd panel && npm install && npm run build",
                },
                503,
            )
            return
        super().do_GET()

    def _serve_pdf(self, split: str, invoice_id: str) -> None:
        pdf = _invoice_pdf(split, invoice_id)
        if pdf is None:
            self.send_error(404, "Source PDF is not available")
            return
        body = pdf.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'inline; filename="{invoice_id}.pdf"')
        self.send_header("Cache-Control", "private, max-age=300")
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Elsinore invoice review panel.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), PanelHandler)
    print(f"Invoice panel listening at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping invoice panel.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
