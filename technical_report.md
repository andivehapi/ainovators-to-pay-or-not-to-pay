# Technical report: team AInovators

- **Challenge partner:** Artificialy
- **Challenge:** To Pay, or Not to Pay, that is the question
- **Event:** On-site Basel, 4 to 5 December 2026
- **Team:** AInovators: Andi Vehapi, Edin Grazhda, Gresa Muqaj
- **Demo:** [AInovators_demo.mp4](https://github.com/andivehapi/ainovators-to-pay-or-not-to-pay/releases/download/demo/AInovators_demo.mp4)
  (1 min 55 s), attached to the repository's release `demo`
- **Repository:** <https://github.com/andivehapi/ainovators-to-pay-or-not-to-pay>
- **Final commit:** code `74b9335`. The uploaded `submission.csv` (v14) was written by `74b9335`
  (file in `5cbc4ed`): v13 with the two dates of one invoice corrected (section 6, step 26)

## 1. Summary

Elsinore Research AG receives invoices as PDFs. About nine in ten are scans or phone photos, in
German, French, Italian or English. For each invoice our system returns the printed fields and a
`pay` / `not_pay` decision with its reasons.

PaddleOCR, with open models that run locally, turns each scan into text. Apertus v1.5 70B reads 15
fields from that text: it copies each value as printed and computes nothing. Deterministic code
then checks every value against something it can verify: the payment QR code, IBAN and reference
check digits, the UID check digit, Elsinore's vendor registry and payment history, and the
invoice's own VAT arithmetic. Twelve named rules turn the checks into the decision. Any rule that
fires refuses the invoice, so the system fails closed.

On the 400 training invoices the pipeline scores **1.000**: every field and every decision is
right. We got there in 24 measured steps from a 0.691 baseline (section 6). The submitted v14
scores **1.000** on the public leaderboard. The largest single gain was the text, not the rules:
replacing Tesseract with PaddleOCR raised train from 0.958 to 0.985 with the same prompt and code.
With Apertus 8B instead of 70B all 400 training decisions stay right and the extraction falls from
1.000 to 0.997.

## 2. Architecture

```
PDF ─► text layer (pypdf), or page images (pypdfium2) ─► PaddleOCR, PP-OCRv6 models
       (lines rebuilt from the word boxes)
    ─► payment QR code (zxing-cpp): Swiss QR-bill or EPC
    ─► Apertus v1.5 70B: copy 15 fields as printed (JSON)
    ─► code: convert, repair and verify each field
    ─► second OCR look (Tesseract) where a check fails
    ─► checks against Elsinore's registry (SQLite) and the invoice's arithmetic
    ─► 12 rules ─► pay / not_pay + reasons ─► submission.csv and a JSONL trace
```

PaddleOCR returns words with their boxes but no lines. `paddle_lines.py` removes the page tilt,
rebuilds the lines, keeps a value printed between the two lines of its label with that label, and
pairs a row of headings with the row of values under it ("Date of issue: 2026-01-18; Pay by:
2026-01-28"). `docs/architecture.md` has the flow as a diagram and lists the modules.

### Target architecture

The system can run in all three target architectures. Its one network dependency at runtime is
the OpenAI-compatible endpoint named by `LLM_BASE_URL`. No invoice data goes anywhere else.

| Part | Runtime | Network at runtime |
|---|---|---|
| Apertus v1.5 70B | Any OpenAI-compatible server, e.g. vLLM with `swiss-ai/Apertus-v1.5-70B` | Only to that server |
| PaddleOCR 3.8 (PP-OCRv6 models), PaddlePaddle 3.3.1 | Local, CPU or GPU | None (models fetched at build time) |
| Tesseract 5.5, zxing-cpp, pypdf, pypdfium2 | Local libraries | None |
| Vendor registry, payment history, blacklist | Local SQLite file (`data/elsinore.sqlite`) | None |
| Model-answer cache, OCR cache, results | Local files under `cache/` | None |

- **a) On-premise:** serve Apertus on the organisation's own GPUs and set `LLM_BASE_URL` to that
  server. The 70B has 72 billion parameters, about 145 GB in bf16, so two 80 GB cards hold it with
  a small KV cache, enough for our short requests (about 1,650 tokens). The 8B needs about 18 GB
  and made the same 400 training decisions.
- **b) Air-gapped:** install the Python packages, the PaddleOCR models, Tesseract and its language
  files, and the Apertus weights at build time. The pipeline then makes no call outside the local
  network.
- **c) Sovereign Swiss cloud:** point `LLM_BASE_URL` at an Apertus endpoint operated in
  Switzerland. At the event we used the organisers' gateway (`gateway.keera.ch`, with CSCS).

**Build time** needs network access for the `uv` packages, the PaddleOCR models, the Tesseract
language data and the Kaggle download. **Runtime** needs none of these.

### Latency and throughput

Measured on an Apple M3 Pro laptop, the shared gateway, and one rented NVIDIA L40S (Hugging Face
Jobs) for the OCR:

| Stage | Measured |
|---|---|
| PaddleOCR on the L40S, 182 test scans | 0.77 s per scan (median; at most 1.79 s), 6.9 GB of GPU memory: about 4,500 scans per hour per worker |
| PaddleOCR, one CPU worker on the laptop | 82 s per scan (mean), up to 4 GB of memory |
| Apertus 70B on the gateway | One call at a time: 6.4 s (median of 10 test invoices). 6 parallel calls: 200 test invoices in 3.5 minutes on 5 December (about 10 minutes on 4 December) |
| Apertus 8B on the gateway | One call at a time: 1.5 s (median of 10 test invoices) |
| QR code, checks and rules (OCR and answers cached) | 17 s for all 200 test invoices, under 0.1 s each; 3 s with the QR codes cached too |

**One invoice, from PDF to decision.** The sum of the stages above, not timed as one run:

| Invoice | With Apertus 70B (submitted) | With Apertus 8B |
|---|---|---|
| Scan: OCR on the GPU, one Apertus call, QR code, checks and rules | 0.77 + 6.4 + 0.1 = **7.3 s** | 0.77 + 1.5 + 0.1 = **2.4 s** |
| Text layer (about one invoice in ten): no OCR | **6.5 s** | **1.6 s** |

With the 70B on the shared gateway a scanned invoice takes 7 to 8 s, which is above 4 s. The
Apertus call is 6.4 s of the 7.3 s; the OCR on a GPU, the QR code, the checks and the rules
together stay under 1 s. The answer is short (a JSON object of about 460 characters), so a shorter
answer would gain little: the time is the 70B on a shared endpoint. A second OCR look, on invoices
where a check fails, comes on top; we did not time it alone. How to get under 4 s:

- **Serve the 8B: 2.4 s per scan, from measured stages.** It is one setting
  (`LLM_NAME=apertus-v1-5-8b`), with the same prompts and code. The 8B made the same 400 training
  decisions as the 70B. It read 29 of the 6,000 training fields wrong (22 of them dates and address
  parts), and none changed a decision. Its weights (about 18 GB) and one OCR worker (6.9 GB) would
  fit on a single 48 GB card (not tested).
- **Serve the 70B on dedicated GPUs: not measured.** Our 6.4 s comes from a shared gateway,
  where the same 200 invoices took about 10 minutes one day and 3.5 minutes the next. We
  had no GPUs of our own for the 70B, so we give no number for it.
- **Keep the OCR on a GPU.** 0.77 s per scan against 82 s on a laptop CPU, and the GPU text gave a
  `submission.csv` byte-identical to v13.

We would serve the 8B where a person waits for the answer, and keep the 70B for batch runs, where
its 29 fields matter more than the seconds.

**1,000 invoices per hour.** Throughput does not depend on the latency of one invoice, because
the calls run in parallel. With 6 parallel calls the 70B answered the 200 test invoices in 3.5
minutes, about 3,400 per hour (about 1,200 per hour on the slower day), and one GPU worker reads
about 4,500 scans per hour. On CPUs alone the OCR needs about 23 laptop workers for 1,000 scans
per hour.

## 3. Use of Apertus

- **Model:** Apertus v1.5 70B (`apertus-v1-5-70b` on the gateway, `swiss-ai/Apertus-v1.5-70B` on
  Hugging Face), selected by `LLM_NAME`.
- **How it is used:** inference only. No fine-tuning, no adapters.
- **Where it runs:** the Keera / CSCS gateway, through the OpenAI-compatible chat API
  (`src/elsinore/llm.py`). Temperature 0, `response_format: json_object`, at most 1,200 answer
  tokens, 6 parallel workers.
- **Calls per invoice:** one extraction call reads 15 fields (`RAW_FIELDS` in `extract.py`) and is
  repeated once if its answer is not valid JSON. A second, smaller call (`arithmetic.py`) reads the
  printed VAT rates and amounts, only when the total equals the net (13 of 400 training invoices).

**Text, not images.** On page images Apertus invented values: 0.228 on 40 training invoices and
0.317 with the payment QR code, against 0.744 with the OCR text and the QR code. We give it the text and keep the images for the OCR, the QR code
and the second look.

### Guardrails and context restriction

1. **Copy, don't compute.** The system prompt tells Apertus to copy each value as printed, not to
   translate, correct, compute or reformat, and to answer `null` when a value is not printed. Code
   does all conversion and arithmetic.
2. **One invoice per call, nothing else.** Apertus sees the text of one invoice, capped at 12,000
   characters. It never sees the registry, the payment history, other invoices or the answers, and
   it has no tools.
3. **Structured output.** A JSON object with fixed keys, validated with the pydantic models of
   `utils/models.py`. A value of the wrong type is dropped, not guessed.
4. **Deterministic sources win.** Where the payment QR code holds a value (IBAN, reference, amount,
   currency, name, address), the QR value replaces the model's reading.
5. **Every value must be verifiable.** IBANs must pass mod-97 and have their country's length, QR
   references mod-10, RF references mod-97, Swiss UIDs their mod-11 check digit. A total or an
   invoice number that is not in the QR code must appear in the OCR text, and a UID whose digits
   are not in the text is emptied. A failing field gets a second OCR pass, and a repair is accepted
   only if the check digit then passes.
6. **No silent filling.** A missing value is never copied from the registry, and a UID is never
   corrected to the nearest known vendor: 11 training invoices are frauds that use a UID one digit
   away from a real vendor's.
7. **Fail closed, and explain.** Any rule that fires refuses the invoice, and its name is the
   reason in the trace.
8. **Reproducible.** Model answers are cached by a hash of the request, OCR results by a hash of
   the file, and PaddleOCR's raw word boxes are committed with the transcripts.

### Decision rules

| Rule | Refuses when | Train: fires / wrong |
|---|---|---:|
| `vendor_unknown` | The UID is not in the vendor registry | 116 / 0 |
| `uid_invalid_or_missing` | No valid Swiss UID | 40 / 0 |
| `blacklisted` | The vendor is on Elsinore's blacklist | 37 / 0 |
| `already_paid` | The vendor's invoice number is already in the payment history | 31 / 0 |
| `iban_invalid_or_missing` | No IBAN that passes mod-97 | 30 / 0 |
| `vat_amount_mismatch` | The printed VAT amounts don't explain total minus net | 17 / 0 |
| `amount_missing` | No total | 14 / 0 |
| `vat_rate_impossible` | Total over net implies more than 8.1% VAT | 12 / 0 |
| `iban_not_vendors` | The IBAN is not the one the registry holds for this vendor | 10 / 0 |
| `number_missing` | No invoice number | 8 / 0 |
| `vat_not_added` | Total equals net although a VAT rate above 0% is printed | 6 / 0 |
| `vat_total_mismatch` | Net plus the printed VAT doesn't give the total | 5 / 0 |

"Wrong" counts the payable training invoices on which the rule fired; an invoice can fire several
rules. We designed every rule on the true training fields first, then kept it only if the full
pipeline score rose.

## 4. Data

- **Source:** the Kaggle competition `hackapertus-artificialy`: 400 training invoices with answers,
  200 test invoices without, and `elsinore.sqlite` with 140 vendors, 20 blacklisted vendors and 632
  paid invoices. All of it is synthetic, from a fictitious company: no personal data and no human
  subjects.
- **Repository:** `data/` is ignored by Git. `cache/ocr/` holds the transcripts of the 540 scans
  and the Tesseract readings plus the QR codes of all 600 PDFs, and `cache/paddle/` PaddleOCR's
  raw word boxes, so a rerun reads exactly our text. They are derived from the synthetic invoices; if the partner prefers, they can
  be removed, and `make ocr-paddle` rebuilds them.
- **Use of the test set.** We never labelled or answered test invoices by hand; `submission.csv` is
  written only by the pipeline. We reviewed test output five times, only to find *kinds* of
  reading errors, and every fix is general code with no test value in it: Gresa's review of 30 test
  invoices (step 15; five of its seven fixes raised the training score), three slips found by
  comparing the v12 output with v11 (step 22), the two address parts that v12's public score of
  0.99969 implied were wrong (step 23: a house number repeated in the street, a Dutch postcode
  without its letters), the one field a fresh-clone run changed (step 25: a delivery-note
  number taken as the invoice number), and the only empty issue date among the 600 invoices (step
  26: two dates read into the due date). The seven fixes of steps 22, 23, 25 and 26 leave the training
  output unchanged; we kept them because the printed text and the training truth support them.

## 5. Limitations

- **Bank accounts are only partly verifiable.** The registry holds an IBAN for 39 of the 140
  vendors, and `iban_not_vendors` refuses any other IBAN for them. For the other 101, an invoice
  carrying a fraudster's valid IBAN would be paid. In the data every changed IBAN fails its check
  digit (14 of 14 on train) and is refused for that; a real fraudster would not make that mistake.
  In production we would hold the first payment to an IBAN Elsinore has never paid.
- **Rules come from 400 invoices.** A fraud pattern that is not in the training set goes unnoticed.
  We measured the generic signals we compute but do not use: a name or address that differs from
  the registry occurs on 31 and 24 invoices to pay and on none to refuse, and the amount against
  the vendor's history spans the same range for both, so none of them can become a rule. Train
  against public: 0.946 against 0.928 for v9, 0.9999 against 0.9997 for v12, 0.9999 against 1.000
  for v13, 1.000 against 1.000 for v14.
- **Some repairs come from test review.** Train cannot confirm the fixes of steps 22, 23, 25 and 26
  (each has a unit test), and the private half of the test set is unseen. v13 scored 1.000 on the
  public half with the row of step 26 wrong, so the public score could not show that error.
- **Step 24 rests on one invoice.** It requires the issue date to agree with the printed due date
  and payment term. It fixes one training invoice and fires on no other training or test invoice.
- **Swiss VAT is enforced.** `vat_rate_impossible` refuses an implied rate above 8.1%, so an
  invoice with a foreign rate (19% German VAT) is held for a person to decide. Of the 84 training
  invoices from foreign vendors (11 countries), the 77 that print a net and a total all charge
  Swiss rates.
- **Apertus is not fully deterministic on a shared gateway**, even at temperature 0. A fresh run
  changed one field of 3,000 and no decision; a guard now handles that case (section 7). The
  answer cache pins the answers on reruns.
- **Not tested:** Apertus on GPUs of our own, a quantised Apertus, invoices longer than 4 pages
  (only the first 4 pages of a scan are read), and handwriting.

## 6. Evaluation procedure

Every change was measured with the official scorer (`utils/metric.py`) on all 400 training invoices
before it was committed, with the score in the commit message, and kept only if the score did not
fall. Rules were researched on the true training fields first (`elsinore.rules_lab`), then on our
own extractions (`elsinore.analyze`, `elsinore.report`). A JSONL trace per invoice records the QR
code, what Apertus read, the final fields, every check and the reasons. Test submissions went to
Kaggle only at milestones (eleven uploads, one of them diagnostic), so the public leaderboard was a
sanity check, not our target. `docs/experiments.md` lists every step and every rejected idea.

| Step | Commit | Change | Train 400 | Public |
|---:|---|---|---:|---:|
| 0 | | Apertus reads page images (40 invoices) | 0.228 | |
| 1 | `429e3a2` | Tesseract text instead of images, payment QR code | 0.691 | |
| 2 | `b49823e` | Printed UID copied by code (v1) | 0.747 | 0.667 |
| 3 | `24fca69` | Footer UID pass | 0.781 | |
| 4 | `e889ca6` | References validated and repaired by check digit | 0.816 | |
| 5 | `797b099` | Name and address from the QR code | 0.826 | |
| 6 | `4d349f1` | Invoice number in the vendor's own format | 0.830 | |
| 7 | `02deacf` | Dates: OCR repair, due date from payment terms | 0.834 | |
| 8 | `df5e6c2` | Edin's VAT balance check (v5) | 0.842 | 0.783 |
| 9 | `d5ed4ae` | `vat_rate_impossible`, subtotal decimal repair | 0.862 | |
| 10 | `4e62741` | A total without a QR code must be printed | 0.883 | |
| 11 | `c8ffd26` | Second OCR look for failing IBANs and UIDs (v6) | 0.889 | 0.806 |
| 12 | `447a761` | `number_missing` | 0.907 | |
| 13 | `01ad537` | `vat_not_added` (v7) | 0.910 | 0.853 |
| 14 | `78d2296` | Second look for totals and numbers, IBAN character repair | 0.921 | |
| 15 | `b3583a7` | Seven fixes from Gresa's review (v8) | 0.937 | 0.926 |
| 16 | `037a3bc` | Second look catches IBANs with a damaged country code or last digit | 0.944 | |
| 17 | `8fee78e` | Elsinore's own UID is never the vendor's (v9) | 0.946 | 0.928 |
| 18 | `97f804b` | Second look: one reading of a known vendor's valid UID, with guards | 0.952 | |
| 19 | `0b64c9e` | A total equal to the net needs a total line; UID letter repair | 0.955 | |
| 20 | `3c55e3b` | Second look reads the footer at 3x for the IBAN and UID (v11) | 0.958 | 0.930 |
| 21 | `933e850` | PaddleOCR text for the 540 scans, lines rebuilt from the word boxes | 0.985 | |
| 22 | `c08f1e7` | Field repairs on the new text (v12) | 0.9999 | 0.9997 |
| 23 | `9b36551` | A street never holds its own house number; Dutch postcodes keep their letters (v13) | 0.9999 | 1.000 |
| 24 | `5447ae1` | The issue date must agree with the printed due date and payment term | 1.000 | |
| 25 | `17d0f55` | A number printed only after a delivery-note, order or customer label is not the invoice number | 1.000 | |
| 26 | `74b9335` | Two dates read into the due date are the issue date and the due date (v14) | 1.000 | 1.000 |

At step 24: extraction 1.000 and balanced accuracy 1.000 (168 of 168 invoices to pay are paid, 232
of 232 to refuse are refused). One diagnostic upload paid every invoice; its balanced accuracy is
0.5 by definition, so its score of 0.476 meant our test extraction was then about 0.95, against
0.967 on train: the gap between train and public came mostly from the decision. Each repair of
step 22 was measured by switching it off alone, and none costs a correct training value. The same
repairs on the Tesseract text give only 0.958 to 0.962, so most of the gain of steps 21 and 22 is
the text.

**Trade-offs.**

- We made the reading precise first: a wrong IBAN or UID cascades into a wrong decision.
- We kept the OCR local and open (PaddleOCR, Apache-2.0) instead of sending page images to Apertus,
  which invented values on them, or to a cloud OCR service, which would send every invoice out.
- We chose rules over a learned classifier: 400 examples are too few to trust a classifier on
  fraud, and every rule can be explained to an accountant.
- We accepted `require_printed_total`, which on the Tesseract text refused 3 payable invoices whose
  total OCR lost (none on the PaddleOCR text), because it removes invented totals.
- We submit the 70B's answers because it reads 29 more of the 6,000 training fields right. The 8B
  needs about an eighth of the GPU memory and brings a scan from 7.3 s to 2.4 s (section 2).
- We keep PaddleOCR's medium models. Its tiny models are about 7 times faster on a CPU, but train
  fell to 0.9915 with them (2 invoices to pay were held); on a GPU the medium models take 0.77 s.

## 7. Reproducibility

- **Commit:** `74b9335`. With the answer cache, its `make run-test` writes the uploaded
  `submission.csv` (v14) byte for byte.
- **Steps:** `make install`; copy `.env.example` to `.env` and set `LLM_API_KEY`; `make
  download-data`; `make run-test` writes `submission.csv`, and `make run-train` scores train
  (details in the README). The OCR transcripts and QR codes are committed; `make ocr-paddle` is
  only needed for new scans.
- **Runtime:** Python 3.14 and uv, Tesseract 5.5.2 (deu, fra, ita, eng), and for new scans
  PaddleOCR 3.8.0 in its own Python 3.12 environment. A laptop is enough: the model runs on the
  endpoint.
- **Measured from a fresh clone** (5 December, `36192a2`, no answer cache): `make install` and the
  tests passed, and `make run-test` with fresh Apertus calls took 3.5 minutes. All 200 decisions
  were identical to v13, the upload at that time, and 199 of 200 rows: Apertus had copied a delivery-note
  number ("Bolla n. 4933033") as the invoice number. `not_another_documents_number` now drops a
  number printed only after a delivery-note, order or customer label; the answers of that fresh
  run, replayed through `17d0f55`, give a `submission.csv` byte-identical to v13.
- **Tests:** `make test` runs 182 tests (the template's, ours, Edin's VAT tests and the review
  panel's). Run it after `make download-data`: 11 of them read `data/elsinore.sqlite`.
- **Review panel:** `make panel-build` once, then `make panel` serves a local, read-only view of the
  saved decisions: why invoices were refused, and each invoice's 12 rules next to its PDF. It makes
  no model calls. The demo video shows it.

## 8. Models used

| Model | Version | Where | Used for |
|---|---|---|---|
| Apertus | v1.5 70B (`apertus-v1-5-70b`) | Runtime, Keera / CSCS gateway | All field readings and the VAT reading |
| Apertus | v1.5 8B (`apertus-v1-5-8b`) | Keera / CSCS gateway, measured only | The same readings for comparison (not in the submission) |
| PaddleOCR | 3.8.0, PP-OCRv6 medium detection and recognition models (Apache-2.0), PaddlePaddle 3.3.1 | Runtime, local CPU (also measured on an NVIDIA L40S) | Text of scanned and photographed pages |
| PaddleOCR | 3.8.0, PP-OCRv6 small and tiny detection and recognition models (Apache-2.0) | Laptop CPU, measured only | Speed comparison with the medium models (not in the submission) |
| Tesseract OCR | 5.5.2, `tessdata_fast` deu, fra, ita, eng | Runtime, local | Footer pass and second look at failing IBANs, UIDs, totals and numbers |
| Claude (Anthropic) | Opus 5.5; Fable 5.2 for the final audit | Development only, never at runtime | Coding assistant: writing code, analysing training errors, reviewing test output for kinds of reading errors (steps 22, 23, 25, 26), the GPU measurement, the review panel, and editing this report, the README, the pitch deck and the demo video. Fable 5.2 audited the submission and found the row step 26 corrects |
| Codex (OpenAI) | The latest Codex model on 4 December 2026 (name not recorded) | Development only, never at runtime | Coding assistant for Edin's contributions |
| Seedance and Seed Audio (ByteDance), via Higgsfield | 2.5 and 1.0 | Demo video only | Opening scene and drone shot; voice-over. Not part of the solution |
| Whisper (faster-whisper) | base.en | Demo video only, local | Timing the video's captions |

zxing-cpp 3.2.1 (QR codes), pypdf 7.2.0 and pypdfium2 5.15.2 are libraries, not models. No model
was trained or fine-tuned, so there is nothing on the Hugging Face hub.

## License

Report: CC-BY-4.0. Code: Apache-2.0 (`LICENSE`). All HackApertus projects are open-sourced.

## References

Swiss Payment Standards, QR-bill implementation guidelines (SIX). EPC069-12, QR code guidelines for
SEPA credit transfers (European Payments Council). ISO 13616 (IBAN) and ISO 11649 (RF creditor
reference): mod-97 check digits. Swiss UID check digit, mod 11 (Federal Statistical Office).
PaddleOCR, https://github.com/PaddlePaddle/PaddleOCR. Tesseract OCR,
https://github.com/tesseract-ocr/tesseract. Apertus, https://huggingface.co/swiss-ai.
