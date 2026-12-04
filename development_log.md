# Development log, 4 December 2026

## Setup and baseline

Started from commit `429e3a2` on branch `feature/apertus-invoice-pipeline`. The existing repository supplied the official scorer, Pydantic schema, PDF reader, QR decoder, SQLite checks and the original model prompts. The downloaded competition archive was already extracted. The local Kaggle credential had mode 0600. The local development environment uses the locked Python 3.12 packages.

The machine required a sudo password. The Ubuntu Tesseract packages were downloaded and extracted into ignored `cache/ocr-runtime/`. A local wrapper in `.venv/bin/tesseract` selects those libraries and language files. Tesseract listed German, English, French, Italian and orientation detection. The checkout initially had zero OCR transcripts. The original benchmark created the first cache entries, which the revised reader reused.

The Keera gateway returned HTTP 401 to an unauthenticated models request. No gateway key was configured. The original `make run-train LIMIT=40` took about 342 seconds and produced 40 failed model calls at the document level. The benchmark process also encountered restricted DNS. Every exported prediction was the original error handler's empty extraction and default pay decision. Its local extraction score was 0.0654, balanced accuracy 0.5000 and product 0.0327. This measures failure handling. An authenticated Apertus baseline is outstanding.

## Competition data

The provided files contain 400 labeled training PDFs, 200 test PDFs, an empty sample submission, an extraction schema and the company SQLite registry. Each invoice has one to four pages. Documentation identifies four languages and the answer CSV has no language labels. Train has 168 pay and 232 not_pay labels, with 285 CHF and 115 EUR invoices. The annotations contain 140 missing payment references, 29 missing supplier UIDs, 20 missing IBANs, 14 missing totals and 8 missing invoice numbers. All other schema leaves are present on every training row.

## Implementation and experiments

- Preserved the scorer and extraction schema. Added an explicit offline engine for use during gateway outages. The default Apertus run checks the model before processing invoices.
- Reused legacy OCR transcripts, added word boxes and confidence to new OCR entries, cached document reads and added image input support.
- Added evidence-based multilingual labels, registry-assisted literal matching and issuer letterhead parsing. Kept QR-based payment extraction. Added Decimal arithmetic checks and internal field-support labels.
- Added structured JSON validation, bounded retries, rate-limit handling, request deduplication inside a process, endpoint-specific response caching and token usage accounting. The model can review a short field excerpt when readings disagree or a date, total or IBAN needs review.
- Replaced all-empty fallback predictions on pipeline failure with per-document checkpoints. Export checks the sample's column order, every test ID, uniqueness, disposition and Pydantic extraction before publishing. Each timestamped CSV has a manifest.

The following ablations used the fixed validation subset. The first row applies the original QR payment extraction and original decision rules with the model absent. Subsequent rows add the changes in order.

| Offline validation experiment | Local competition score |
| --- | ---: |
| Payment QR only | 0.1707 |
| Initial printed-field rules | 0.4517 |
| Expanded multilingual date, identifier, currency and subtotal labels | 0.6860 |
| Read postal prefixes and issuer letterheads | 0.7076 |
| Trigger the missing-total rule on the gross amount itself | 0.7332 |

## Frozen offline evaluation

Each group has 40 unique training invoices. The score is the official local metric. All three exports contained all 40 expected IDs and parseable JSON. These runs used zero LLM requests and tokens.

| Group | Weighted extraction | Balanced accuracy | Product | Decision errors |
| --- | ---: | ---: | ---: | ---: |
| First 40 IDs | 0.8529 | 0.8542 | 0.7286 | 6 |
| Fixed validation | 0.8906 | 0.8233 | 0.7332 | 7 |
| Separate holdout | 0.8052 | 0.8095 | 0.6518 | 7 |

| Scored field | First 40 | Validation | Holdout | Holdout missing | Holdout wrong or partial |
| --- | ---: | ---: | ---: | ---: | ---: |
| IBAN | .975 | 1.000 | .975 | 1 | 0 |
| Gross total | .825 | .925 | .825 | 6 | 1 |
| Currency | .975 | 1.000 | 1.000 | 0 | 0 |
| Payment reference | .900 | .925 | .800 | 8 | 0 |
| Issuer name | .850 | .875 | .975 | 1 | 0 |
| Invoice number | .900 | .925 | .725 | 9 | 2 |
| Due date | .550 | .725 | .450 | 22 | 0 |
| Issuer UID | .850 | .800 | .700 | 12 | 0 |
| Issue date | .625 | .675 | .675 | 13 | 0 |
| Subtotal | .825 | .800 | .550 | 18 | 0 |
| Issuer address | .825 | .840 | .755 | 0 | 13 |

The address group receives partial credit for matching components. Diagnostic mismatches can indicate a real invoice problem or an extraction error. In the holdout, two UID checksum checks and three printed tax-balance checks failed. In validation, those counts were two and four. In the first 40, one IBAN checksum and eight printed tax-balance checks failed.

On the measured six-worker run with document and OCR caches already populated, processing took 0.71 seconds for the first 40, 0.73 seconds for validation and 0.25 seconds for holdout, excluding interpreter startup, scoring and CSV export. Mean per-invoice processing times were 0.064, 0.072 and 0.012 seconds respectively. A repeat holdout run resumed all 40 checkpoints. These timings exclude cold OCR and model latency.

## Outstanding verification

Populate `LLM_API_KEY` privately and run the online first-40 and fixed validation workflows. Compare their archived predictions with these offline results and review the due-date and subtotal errors. Evaluate the model's correction prompts and token budget with live responses before choosing an entry for the challenge. The holdout should remain separate from tuning. The optional dashboard and any automatic submission are outside this run.
