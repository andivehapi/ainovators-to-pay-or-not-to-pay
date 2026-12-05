# Technical report: team AInovators

- **Challenge partner:** Artificialy
- **Challenge:** To Pay, or Not to Pay, that is the question
- **Event:** On-site Basel, 4 to 5 December 2026
- **Team:** AInovators: Andi Vehapi, Edin Grazhda, Gresa Muqaj
- **Demo:** `link to video`
- **Final commit:** code `5447ae1`; its `make run-test` writes the uploaded `submission.csv` (v13,
  committed in `7bca77e`) byte for byte

## 1. Summary

Elsinore Research AG receives invoices as PDFs. About nine in ten are scans or phone photos, in
German, French, Italian or English. For each invoice our system returns the printed fields and a
`pay` / `not_pay` decision with its reasons.

PaddleOCR, with open models that run locally, turns each scan into text. Apertus v1.5 70B reads
the fields from that text. It copies each value as printed, and does not compute or correct
anything. Deterministic code then checks every value against something it can verify: the payment
QR code, IBAN and reference check digits, the UID check digit, Elsinore's vendor registry and
payment history, and the invoice's own VAT arithmetic. Twelve explicit rules turn the check
results into the decision. Any failed rule refuses the invoice, so the system fails closed.

On the 400 training invoices the pipeline scores **1.000**: every field and every decision is
right. We got there in 24 measured steps from a 0.691 baseline (section 6). On the public
leaderboard our submission (v13, which step 24 leaves unchanged) scores **1.000**.

The largest single gain was the text, not the rules. Replacing Tesseract with PaddleOCR raised the
train score from 0.958 to 0.985 with the same prompt and the same code (step 21).

Two measurements answer the cost questions. On one GPU the OCR takes 0.77 s per scan instead of
82 s on a laptop CPU, and gives the same submission. With Apertus 8B instead of 70B, about an
eighth of the GPU memory, all 400 training decisions stay right and the extraction falls from
1.000 to 0.997 (section 6).

## 2. Architecture

```
PDF ─► text layer (pypdf), or page images (pypdfium2) ─► PaddleOCR, PP-OCRv6 models
       (lines rebuilt from the word boxes)
    ─► payment QR code (zxing-cpp): Swiss QR-bill or EPC
    ─► Apertus v1.5 70B: copy 15 fields as printed (JSON)
    ─► code: convert, repair and verify each field
    ─► second OCR look (Tesseract) where a check fails
    ─► checks against Elsinore's registry (SQLite) and the invoice's arithmetic
    ─► 12 rules ─► pay / not_pay + reasons ─► submission.csv
```

PaddleOCR returns words with their boxes but no lines. `paddle_lines.py` removes the page tilt,
rebuilds the lines, keeps a value printed between the two lines of its label with that label, and
pairs a row of headings with the row of values under it ("Date of issue: 2026-01-18; Pay by:
2026-01-28"). The transcript then has the same format as before, so nothing after the OCR changed.

`docs/architecture.md` has the same flow as a diagram and lists the modules of `src/elsinore/`.
A JSONL trace per invoice records the fields, the checks and the reasons.

### Target architecture

The system can run in all three target architectures. It has one network dependency at runtime:
the OpenAI-compatible endpoint named by `LLM_BASE_URL`.

| Part | Runtime | Network at runtime |
|---|---|---|
| Apertus v1.5 70B | Any OpenAI-compatible server, for example vLLM with `swiss-ai/Apertus-v1.5-70B` | Only to that server |
| PaddleOCR 3.8 with the PP-OCRv6 models, PaddlePaddle 3.3.1 | Local, on the CPU | None (the models are fetched at build time) |
| Tesseract 5.5, zxing-cpp, pypdf, pypdfium2 | Local libraries | None |
| Vendor registry, payment history, blacklist | Local SQLite file (`data/elsinore.sqlite`) | None |
| Model answer cache, OCR cache, results | Local files under `cache/` | None |

- **a) On-premise:** serve Apertus on the organisation's own GPUs and set `LLM_BASE_URL` to that
  server. Apertus v1.5 70B has 72 billion parameters, so its weights take about 145 GB (135 GiB)
  in bf16. Two 80 GB cards hold them with a small KV cache, which is enough for our short requests
  (about 1,650 tokens each); more cards allow more parallel requests. Apertus 8B needs about 18 GB
  and made the same 400 training decisions (section 6). The OCR runs on CPUs, or on a GPU in under
  a second per scan.
- **b) Air-gapped:** install the Python packages, the PaddleOCR models, Tesseract and its language
  files, and the Apertus weights at build time. The pipeline then makes no call outside the local
  network.
- **c) Sovereign Swiss cloud:** point `LLM_BASE_URL` at an Apertus endpoint operated in
  Switzerland. At the event we used the organisers' gateway (`gateway.keera.ch`, provided with
  CSCS) because it was the 70B endpoint available to us.

**Build time** needs network access for `uv` packages, the PaddleOCR models, the Tesseract
language data and the Kaggle data download. **Runtime** needs none of these. No invoice data goes
anywhere except the configured model endpoint.

### Throughput and cost

Measured at the event on an Apple M3 Pro laptop (18 GB) and the shared gateway, and for the OCR on
one rented NVIDIA L40S GPU (48 GB, Hugging Face Jobs, with the synthetic test invoices):

| Stage | Measured | For 1,000 invoices per hour |
|---|---|---|
| PaddleOCR on the GPU, same models and code (`--device gpu:0`), 182 test scans | 0.77 s per scan (median; 90 % within 1.15 s), 6.9 GB of GPU memory | One worker does about 4,500 scans per hour; 2 workers 8,100 (14.4 GB) |
| PaddleOCR, one CPU worker on the laptop | 82 s per scan on average (median 73 s), up to 4 GB of memory | About 23 CPU workers (estimate), so about 90 GB of memory |
| Apertus 70B, 6 parallel calls on the gateway | The 200 test invoices in about 10 minutes, so about 3 s per invoice | About 0.3 calls per second, within what we saw |
| Apertus 70B, one call at a time (10 test invoices, at night) | 6.4 s per invoice (median), with about 1,400 prompt and 240 answer tokens | |
| Apertus 8B, one call at a time (the same 10 invoices) | 1.5 s per invoice (median) | |
| Everything else (QR code, checks, rules), with OCR and model answers cached | 13 s for all 200 test invoices | Negligible |

On the GPU, 158 of the 182 transcripts were identical to the CPU ones (the rest differ mostly in
spacing), and the pipeline on that text wrote a `submission.csv` byte-identical to v13. A scanned
invoice then takes about 8 s from PDF to decision with the 70B (the sum of the measured stages, not
timed in one run), against about 1.5 minutes with the OCR on the laptop CPU. Invoices with a text
layer (one in ten) skip the OCR.

## 3. Use of Apertus

- **Model:** Apertus v1.5 70B (`apertus-v1-5-70b` on the gateway, `swiss-ai/Apertus-v1.5-70B` on
  Hugging Face). `LLM_NAME` selects it.
- **How it is used:** inference only. No fine-tuning, no adapters.
- **Where it runs:** the Keera / CSCS gateway at the event, called through the OpenAI-compatible
  chat API (`src/elsinore/llm.py`). Temperature 0, `response_format: json_object`, at most 1,200
  answer tokens, 6 parallel workers.

**Calls per invoice.** One extraction call reads 15 fields (`RAW_FIELDS` in `extract.py`). If its
answer is not valid JSON, the call is repeated once. A second, smaller call (`arithmetic.py`) reads
the printed VAT rates and amounts, but only when the total equals the net: 13 of the 400 training
invoices.

**Why text and not images.** Apertus accepts images on the gateway. On page images it invented
values: 0.228 on 40 training invoices, against 0.744 with the Tesseract transcript. We therefore
give it the OCR text and keep the images for the OCR, the QR code and the second look. Better text
helped Apertus more than any rule: with the PaddleOCR transcripts the same prompt went from 0.958
to 0.985 on train.

### Guardrails and context restriction

1. **Copy, don't compute.** The system prompt tells Apertus to copy each value as printed, not to
   translate, correct, compute or reformat, and to use `null` when a value is not printed. Code
   does all conversion and arithmetic.
2. **One invoice per call, nothing else.** Apertus sees the text of one invoice, capped at 12,000
   characters. It never sees the registry, the payment history, other invoices or the answers, and
   it has no tools. The prompt states that the issuer is never Elsinore itself.
3. **Structured output.** A JSON object with fixed keys, parsed and validated with the pydantic
   models from `utils/models.py`. A value of the wrong type is dropped, not guessed.
4. **Deterministic sources win.** Where the payment QR code holds a value (IBAN, reference,
   amount, currency, name, address), the QR value replaces the model's reading.
5. **Every value must be verifiable.** IBANs must pass mod-97 and have their country's length, QR
   references mod-10, RF references mod-97, Swiss UIDs their mod-11 check digit. A total or an
   invoice number that is not in the QR code must appear in the OCR text. A UID whose digits are
   not in the text is emptied. A failing field gets a second OCR pass, and a repair is accepted
   only if the check digit then passes.
6. **No silent filling.** A missing value is never copied from the registry. A UID is never
   corrected to the nearest known vendor: 11 training invoices are frauds that use a UID one digit
   away from a real vendor's.
7. **Fail closed, and explain.** Twelve named rules (`decide.py`). Any rule that fires refuses the
   invoice, and its name is the reason shown in the trace and the review panel.
8. **Reproducible.** Model answers are cached by a hash of the request, and OCR results by a hash
   of the file. PaddleOCR's raw word boxes are committed with the transcripts. A rerun gives the
   same CSV, byte for byte.

### The decision rules

| Rule | Refuses when | On train: fires / wrong |
|---|---|---|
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

"Wrong" counts the paid training invoices on which the rule fired. An invoice can fire several
rules. With the Tesseract text (v11), 7 payable training invoices were refused and 2 invoices to
refuse were paid. With the PaddleOCR text and the same code, 2 and 2 remained, so 5 of the wrong
refusals came from misread text; the repairs of step 22 fixed the other 4 errors. We designed every
rule on the true training fields first, then kept it only if the full pipeline score rose.

## 4. Data

- **Source:** the Kaggle competition `hackapertus-artificialy` from Artificialy: 400 training
  invoices with answers, 200 test invoices without, and `elsinore.sqlite` with 140 vendors, 20
  blacklisted vendors and 632 paid invoices. All of it is synthetic, from a fictitious company.
- **Repository:** `data/` is ignored by Git. `cache/ocr/` holds the transcripts of the 540 scans
  and the Tesseract readings of the footer pass and the second look, and `cache/paddle/`
  PaddleOCR's raw word boxes, so
  a rerun reads exactly our text. They are derived from the synthetic invoices. If the partner
  prefers, they can be removed, and `make ocr-paddle` rebuilds them (on other hardware the text may
  differ slightly).
- **No personal data and no human subjects.** The challenge rules state the data is synthetic and
  will be open-sourced.
- **Use of the test set.** We never labelled or answered test invoices by hand, and
  `submission.csv` is written only by the pipeline. We reviewed test output three times, only to
  find *kinds* of reading errors, and every fix is general code with no test value in it:
  - Step 15: Gresa checked 30 test invoices by hand. Five of the seven fixes that came out of it
    raised the training score, and two changed nothing on train.
  - Step 22: comparing the test output with v11 showed three slips: Apertus copied the VAT number
    printed beside the IBAN, PaddleOCR read a zero as the letter o in a date, and the dot of "Fr."
    was taken as a decimal point.
  - Step 23: v12's public score of 0.99969 meant that exactly two address parts were wrong. The
    review of the test addresses found a house number repeated in the street and a Dutch postcode
    without its letters.

  The five fixes of steps 22 and 23 leave the training output unchanged, because no training
  invoice has these slips. We kept them because the printed text and the training truth support
  them; for example, no true street on train holds a digit.

## 5. Limitations

- **OCR cost on CPUs.** PaddleOCR needs about 80 seconds per scan per CPU worker and up to 4 GB of
  memory per worker, so 1,000 scans per hour would need about 23 such workers. One GPU worker does
  about 4,500 an hour; we measured that on a rented GPU, not on hardware of our own.
- **Some repairs come from test review.** The five fixes of steps 22 and 23 change nothing on
  train, so train cannot confirm them. The public score rose from 0.99969 to 1.000 with step 23;
  the private half of the test set is unseen.
- **Rules come from 400 invoices.** A fraud pattern that is not in the training set goes
  unnoticed, and a train score of 1.000 says nothing about it. Train against public: 0.946 against
  0.928 for v9, 0.9999 against 0.9997 for v12, and 0.9999 against 1.000 for v13.
- **Step 24 is tested on one invoice.** Apertus took a neighbouring date as the issue date
  (13.09.25 where the page prints "DATA 17.09.25"). Letting a labelled issue date overrule Apertus
  fixed none and broke 5. Step 24 instead requires the issue date to agree with the printed due date
  and payment term. It fixes this invoice and fires on no other training or test invoice, so the
  data barely tests it.
- **Swiss VAT assumed.** `vat_rate_impossible` refuses anything above 8.1%. A foreign vendor that
  correctly charges 19% German VAT would be refused. No such invoice was paid in train.
- **Not fully deterministic across runs.** With fresh model calls, 3 of 200 test rows differed in
  one field each, because Apertus on a shared gateway is not fully deterministic even at
  temperature 0. The decisions were identical. The answer cache removes this on reruns.
- **Not tested:** Apertus on GPUs of our own (we called it through the gateway), a quantised
  Apertus, invoices longer than 4 pages (only the first 4 pages of a scan are read), and
  handwriting.

## 6. Evaluation procedure

Every change was measured with the official scorer (`utils/metric.py`) on all 400 training
invoices before it was committed, and the score is in the commit message. We kept a change only if
the score did not fall. Test submissions went to Kaggle only at milestones (ten uploads in all), so
the public leaderboard was a sanity check, not our optimisation target. `docs/experiments.md` lists
every step and every rejected idea.

| Step | Commit | Change | Train 400 | Public |
|---|---|---|---|---|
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
| 16 | `037a3bc` | Second look also catches IBANs with a damaged country code or last digit | 0.944 | |
| 17 | `8fee78e` | Elsinore's own UID is never the vendor's (v9) | 0.946 | 0.928 |
| 18 | `97f804b` | Second look: one reading of a known vendor's valid UID, with guards | 0.952 | |
| 19 | `0b64c9e` | A total equal to the net needs a total line; UID letter repair | 0.955 | |
| 20 | `3c55e3b` | Second look reads the footer at 3x for the IBAN and UID (v11) | 0.958 | 0.930 |
| 21 | `933e850` | PaddleOCR text for the 540 scans, lines rebuilt from the word boxes | 0.985 | |
| 22 | `c08f1e7` | Field repairs on the new text (v12) | 0.9999 | 0.9997 |
| 23 | `9b36551` | A street never holds its own house number; Dutch postcodes keep their letters (v13) | 0.9999 | 1.000 |
| 24 | `5447ae1` | The issue date must agree with the printed due date and payment term (test output unchanged) | 1.000 | |

Train 400 at step 24: extraction 1.000, balanced accuracy 1.000 (168 of 168 invoices to pay are
paid, 232 of 232 invoices to refuse are refused). The two biggest public steps were Gresa's review
of the reading errors (v8: 0.853 to 0.926) and the switch to PaddleOCR with the repairs on its text
(v12: 0.930 to 0.9997).

Each repair of step 22 was measured by switching it off alone: none costs a correct training
value, and the largest fixes 5 subtotals and 1 decision. The same repairs on the Tesseract text
give only 0.958 to 0.962, so most of the gain from steps 21 and 22 is the text.

To read the public score, we uploaded one diagnostic submission that pays every invoice. Its
balanced accuracy is 0.5 by definition, so its score of 0.476 meant our test extraction was then
about 0.95, against 0.967 on train. The gap between train and public came mostly from the
decision, not from the reading.

**A smaller model.** With `LLM_NAME=apertus-v1-5-8b` and nothing else changed, train 400 scores
0.9973: all 400 decisions are still right (balanced accuracy 1.000), and 29 of the 6,000 fields are
wrong, mostly issue dates, countries and street parts. On test the 8B makes the same 200 decisions
as v13. The checks carry the decisions; the larger model reads the last fields.

**Trade-offs.**

- We made the reading precise first: a wrong IBAN or UID cascades into a wrong decision.
- We kept the OCR local and open (PaddleOCR, Apache-2.0) instead of sending page images to Apertus,
  which invented values on them, or to a cloud OCR service, which would send every invoice out.
- We chose rules over a learned classifier: 400 examples are too few to trust a classifier on
  fraud, and every rule can be explained to an accountant.
- We accepted the cost of `require_printed_total` (with the Tesseract text it refused 3 paid
  training invoices whose total OCR lost; with the PaddleOCR text it refuses none) because it
  removes invented totals.
- We submit the 70B's answers because it reads 29 more training fields right. The 8B would need
  about an eighth of the GPU memory and answers about four times faster, with the same decisions.
- We keep PaddleOCR's medium models. Its tiny models are about 7 times faster on a CPU, but train
  fell to 0.9915 with them (2 invoices to pay were held); on a GPU the medium models take 0.77 s.

## 7. Reproducibility

- **Commit:** `5447ae1`. Its `make run-test` writes the uploaded `submission.csv` (produced by
  `9b36551` and committed in `7bca77e`) byte for byte.
- **Steps:** `make install`, set `LLM_API_KEY` in `.env`, `make download-data`, `make run-test`
  (details in the README). The OCR transcripts are committed; `make ocr-paddle` is only needed for
  new scans.
- **Runtime:** Python 3.14 and uv, Tesseract 5.5.2 (deu, fra, ita, eng), and for new scans
  PaddleOCR 3.8.0 in its own Python 3.12 environment (PaddlePaddle has no wheels for 3.14 yet). A
  laptop is enough: the model runs on the endpoint. About 10 minutes for the 200 test invoices with
  fresh model calls.
- **Measured:** with the answer cache, a rerun of `5447ae1` writes the uploaded `submission.csv`
  byte for byte. Earlier, a fresh clone of `88abe3c` with fresh Apertus calls gave identical decisions on
  200 of 200 test invoices, 197 of 200 identical rows, and a train score of 0.9098 against 0.9099.
- **Tests:** `make test` runs 169 tests (the template's, ours and Edin's VAT tests).

## 8. Models used

| Model | Version | Where | Used for |
|---|---|---|---|
| Apertus | v1.5 70B (`apertus-v1-5-70b`) | Runtime, Keera / CSCS gateway | All field readings and the VAT reading |
| Apertus | v1.5 8B (`apertus-v1-5-8b`) | Keera / CSCS gateway, measured only | The same readings with a smaller model, for comparison (not in the submission) |
| PaddleOCR | 3.8.0 with the PP-OCRv6 medium detection and recognition models (Apache-2.0), PaddlePaddle 3.3.1 | Runtime, local CPU (also measured on an NVIDIA L40S GPU) | Text of scanned and photographed pages |
| Tesseract OCR | 5.5.2, `tessdata_fast` deu, fra, ita, eng | Runtime, local | Footer pass and second look at failing IBANs, UIDs, totals and numbers |
| Claude (Anthropic) | Opus 5.5 | Development only, never at runtime | Coding assistant: writing code, analysing errors on the training set, and reviewing test output for kinds of reading errors (steps 22 and 23), and running the GPU measurement |

zxing-cpp 3.2.1 (QR codes), pypdf 7.2.0 and pypdfium2 5.15.2 are libraries, not models. No model
was trained or fine-tuned, so there is nothing on the Hugging Face hub.

## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References

- Swiss Payment Standards, QR-bill implementation guidelines (SIX).
- EPC069-12, Quick Response Code guidelines for SEPA credit transfers (European Payments Council).
- ISO 13616 (IBAN) and ISO 11649 (RF creditor reference): mod-97 check digits.
- Swiss UID: Federal Statistical Office, UID check digit (mod 11).
- PaddleOCR, https://github.com/PaddlePaddle/PaddleOCR
- Tesseract OCR, https://github.com/tesseract-ocr/tesseract
- Apertus, https://huggingface.co/swiss-ai
