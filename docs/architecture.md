# Architecture

Everything inside the box runs on the organisation's own machines. The only connection out of the
pipeline is the model endpoint, which in production is an Apertus server on the same network.

```mermaid
flowchart TD
    subgraph onprem["On-premise / air-gapped"]
        pdf["Invoice PDF"] --> text{"Text layer?"}
        text -- "yes (1 in 10)" --> txt["pypdf text"]
        text -- "no: scan or photo" --> img["Page images (pypdfium2)"]
        img --> ocr["PaddleOCR 3.8, open PP-OCRv6 models<br/>lines rebuilt from the word boxes"]
        img --> qr["Payment QR code (zxing-cpp)<br/>Swiss QR-bill, EPC"]
        txt --> llm
        ocr --> llm["Apertus v1.5 70B<br/>copies 15 fields as printed (JSON)"]
        llm --> fix["Code: convert, apply QR values,<br/>check digits, repairs"]
        qr --> fix
        fix -- "a field fails its check" --> second["Second OCR look<br/>Tesseract 5.5, other thresholds"]
        second --> fix
        fix --> checks["Checks: registry, history,<br/>blacklist, VAT arithmetic"]
        db[("elsinore.sqlite<br/>vendors, blacklist, paid invoices")] --> checks
        checks --> rules["12 rules (decide.py)"]
        rules --> out["pay / not_pay + reasons<br/>submission.csv, trace, review panel"]
    end
```

Apertus sees one invoice's text and nothing else: no registry, no history, no other invoices, no
tools. All checks and the decision are code.

## Modules

| Module | Job |
|---|---|
| `documents.py` | Text layer, or the OCR transcript, cached by file hash in `cache/ocr/` (Tesseract runs only for a scan that has no transcript there) |
| `ocr/paddle_ocr.py` | Runs PaddleOCR on the scans in its own Python 3.12 environment (`make ocr-paddle`) and writes the word boxes to `cache/paddle/` and the transcripts to `cache/ocr/` |
| `paddle_lines.py` | Builds text lines from PaddleOCR's word boxes: removes the tilt, groups words into lines, keeps a value with its label, pairs a row of headings with the row of values under it |
| `qrcode.py` | Reads the Swiss QR-bill (SPC) and the EPC (BCD) payment codes |
| `extract.py` | The Apertus call, then conversion of the printed values (dates, amounts, countries, street and number) |
| `reference.py`, `uid.py`, `second_look.py` | Check-digit repair, printed-UID search, a second OCR pass with other thresholds for failing fields |
| `checks.py`, `vat.py`, `vat_amount.py`, `arithmetic.py` | Registry checks and VAT arithmetic |
| `decide.py` | The rules, each with a name that becomes the reason |
| `run.py` | Runs the pipeline in parallel threads and writes the CSV and a JSONL trace per invoice |
| `panel.py` and `panel/` | A local review panel: the invoice, the fields, the checks and the reasons side by side |
