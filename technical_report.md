# Technical report — Elsinore Invoice Triage, AInovators

- **Challenge partner:** Artificialy
- **Challenge:** To Pay, or Not to Pay, that is the question
- **Event:** On-site Basel
- **Team:** AInovators — `member`, `member`, `member`
- **Demo:** `link to video`

## 1. Summary

Elsinore Research AG receives vendor invoices in four languages, as PDFs, scans and phone photos,
and must decide which ones to pay. Our system reads each invoice and answers `pay` or `not_pay`.
**Apertus v1.5 70B reads** the fields as printed. **Plain code does everything that must be
exact**: Tesseract OCR turns scans and photos into text, the payment QR code gives the IBAN and
reference digit for digit, and the vendor UID is taken from the printed text with a pattern.
Deterministic checks then compare the invoice with the company database, and seven rules decide.
Every `not_pay` comes with the reasons a person can verify. On the 400 training invoices the
score (reading × decision) rose from 0.228 to **0.781**; the steps are in
[docs/experiments.md](docs/experiments.md).

## 2. Architecture

```
invoice.pdf
   │
   ├─ text layer? ── yes ─► page text ───────────────────┐
   │                                                      │
   └─ no (scan / photo) ─► page images ─► Tesseract OCR ─┤
                               │                          │
                               └─► payment QR code        ▼
                                   (zxing-cpp)      Apertus v1.5 70B
                                        │           reads 15 fields as printed (JSON)
                                        ▼                 │
                              code corrects: IBAN, reference, total from the QR;
                              UID from the printed text / footer OCR
                                        │
                              code normalises: dates, amounts, country, street/number
                                        │
                              checks against data/elsinore.sqlite
                              (vendors, blacklist, paid invoices)
                                        │
                              7 rules ──► pay / not_pay + reasons
```

| Step | Module | What it does |
| --- | --- | --- |
| Load | `src/elsinore/documents.py` | Reads the PDF text layer (pypdf). Under 80 characters means a scan or photo: every page (up to 4) is rendered (pypdfium2) and transcribed by Tesseract in German, French, Italian and English. |
| QR code | `src/elsinore/qrcode.py` | Decodes the Swiss QR-bill (`SPC`) or the European EPC/GiroCode (`BCD`) with zxing-cpp. |
| Read | `src/elsinore/extract.py`, `llm.py` | Apertus gets the text and returns 15 fields copied exactly as printed: no translation, no correction, no computing. Temperature 0, JSON mode. |
| Correct | `extract.py`, `uid.py` | Code overrides Apertus where code is exact: the QR code's IBAN, reference, total and currency; a UID printed in the text (`CHE-123.456.789`). When the page text shows no UID (about 1 invoice in 5, mostly photos), a second OCR pass reads the enlarged footer three ways and keeps a UID only if Elsinore knows it or two passes agree. |
| Normalise | `normalize.py` | Converts printed dates, amounts, currencies and countries into the schema of `utils/models.py`. A field that fails validation becomes null; the rest of the invoice is kept. |
| Check | `checks.py`, `company.py` | IBAN checksum (mod 97), UID check digit (mod 11), vendor known by UID, blacklist (UID, IBAN or name), IBAN equals the vendor's IBAN on file, invoice number already paid. |
| Decide | `decide.py` | `not_pay` if any rule fires, with the names of the rules that fired. |

**The decision rules** were found on the *true* extractions of train (`python -m elsinore.rules_lab`):
we kept only checks that never fire on an invoice that was paid. Together they explain 86% of the
refusals in train.

| Rule | Fires when |
| --- | --- |
| `iban_invalid_or_missing` | the IBAN fails its checksum, or is missing |
| `uid_invalid_or_missing` | the UID fails its check digit, or is missing |
| `vendor_unknown` | no Elsinore vendor has this UID |
| `blacklisted` | the UID, IBAN or name is on the blacklist |
| `amount_missing` | total or subtotal could not be read |
| `iban_not_vendors` | the IBAN differs from the one Elsinore has for this vendor |
| `already_paid` | this vendor's invoice number is already in the paid invoices |

A design choice: a printed UID is **never** replaced by a similar UID from the database. Eleven
refused train invoices print a fake UID one digit off a real vendor's; "correcting" it would hide
the fraud.

### Target architecture

**a) On-premise, and b) air-gapped.** Every component runs on the organisation's own machines:

| Component | Licence | Runtime network |
| --- | --- | --- |
| Apertus v1.5 70B (open weights) | Apache-2.0 | none, when served locally |
| Tesseract 5.5 + language packs | Apache-2.0 | none |
| zxing-cpp, pypdf, pypdfium2, pandas, pydantic | open source | none |
| Company database | SQLite file | none |

The code talks to the model through any OpenAI-compatible endpoint, set by `LLM_BASE_URL`. During
the hackathon this was the event's hosted Apertus gateway. In production it points at a server on
the company's network (for example vLLM serving the open weights), and nothing leaves the building.

- **Build time** (needs a network once): `uv sync` installs the Python packages; the Apertus
  weights and Tesseract language packs are downloaded and copied in.
- **Runtime:** no external calls.

## 3. Use of Apertus

- **Model:** `swiss-ai/Apertus-v1.5-70B` (served as `apertus-v1-5-70b`)
- **How it is used:** inference, zero-shot field extraction
- **Where it runs:** the hackathon's hosted endpoint; deployable locally with the open weights
- **Settings:** temperature 0, `response_format: json_object`, at most 1200 output tokens, input
  text cut at 12 000 characters. One retry if the answer is not valid JSON.

**The prompt.** A system message tells Apertus it reads invoices received by Elsinore Research AG
in German, French, Italian or English, and must copy each value exactly as printed: no translation,
no correction, no computation, no reformatting; the issuer is the vendor, never Elsinore; null for
a value that is not shown. The user message lists the 15 keys with one line each (see `RAW_FIELDS`
in `src/elsinore/extract.py`) and appends the invoice text.

**Why Apertus reads text, not images.** We first gave Apertus the page images: reading scored
0.409 on 40 invoices. With the Tesseract transcript instead, the same 40 scored 0.879. The image
path is still in the code (`MODE=image`) but is not the default.

**Other models.** Tesseract 5.5 (OCR, not a language model). Claude Opus 5.5 was used only as a
coding assistant during development; it is not part of the system and sees no invoices at runtime.

## 4. Data

- **Source:** the competition data on Kaggle (`hackapertus-artificialy`): 400 train invoices with
  their answers, 200 test invoices, and `elsinore.sqlite` (vendors, blacklist, paid invoices).
- **Licence:** CDLA-Permissive-2.0.
- **Personal data:** none. The invoices, companies and people are synthetic and fictional.
- **In the repository:** the data itself is not committed (`/data/` is in `.gitignore`). We commit
  the Tesseract transcripts (`cache/ocr/`) so every rerun reads exactly the same text.

## 5. Limitations

- **The rules explain 86% of the refusals.** The other 14% of refused train invoices pass every
  rule, so we pay them. We did not find what marks them.
- **A reading error becomes a refusal.** If the UID or IBAN is misread, the vendor looks unknown or
  the IBAN looks wrong, and the invoice is refused. This errs on the safe side (hold, do not pay)
  but sends good invoices to a person.
- **Phone photos are the weakest input.** Light, small footer text is often missed by OCR; the
  footer pass recovers many UIDs but not all. Accents can be lost in OCR, which costs reading
  points on names and cities.
- **The rules were tuned on train only.** They are simple and few, which limits overfitting, but
  the test set may contain refusal reasons that train does not.
- **Not tested:** invoices longer than 4 pages, languages other than the four, currencies other
  than CHF and EUR, a locally served Apertus (we used the hosted endpoint).

## 6. Reproducibility

```bash
make install            # uv + Python environment
make download-data      # needs a Kaggle token; or unzip the data into data/
# create .env with LLM_NAME, LLM_BASE_URL, LLM_API_KEY
make run-train          # train: writes train_submission.csv and prints the score
make run-test           # test: writes submission.csv
```

Tesseract 5.5 with the `deu`, `fra`, `ita` and `eng` language packs must be installed.

- **Commit:** `24fca69` gives 0.781 on train (400).
- **Determinism:** temperature 0; every model answer is cached under `cache/llm/`, keyed by model,
  messages and options, so a rerun on the same machine gives the same submission without calling
  the model. The OCR transcripts are committed in `cache/ocr/`, so a rerun on any machine reads the
  same text.
- **Hardware and time:** `to fill in` (OCR of all 600 invoices takes about 25 minutes the first
  time; with the committed transcripts it is skipped).

## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References

- Apertus v1.5: <https://huggingface.co/swiss-ai/Apertus-v1.5-70B>
- Tesseract OCR: <https://github.com/tesseract-ocr/tesseract>
- zxing-cpp: <https://github.com/zxing-cpp/zxing-cpp>
- Swiss QR-bill specification (SIX): <https://www.six-group.com/en/products-services/banking-services/payment-standardization/standards/qr-bill.html>
