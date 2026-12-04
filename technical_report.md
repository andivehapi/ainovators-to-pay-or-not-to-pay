# Technical report: Elsinore Invoice Check, team AInovators

- **Challenge partner:** Artificialy
- **Challenge:** To Pay, or Not to Pay, that is the question
- **Event:** On-site Basel, 4 to 5 December 2026
- **Team:** AInovators: Andi Vehapi, Edin Grazhda, Gresa Muqaj
- **Demo:** `link to video`
- **Final commit:** `411266e` (code `8fee78e`, plus the `submission.csv` it produced)

## 1. Summary

Elsinore Research AG receives invoices as PDFs. About nine in ten are scans or phone photos, in
German, French, Italian or English. For each invoice our system returns the printed fields and a
`pay` / `not_pay` decision with its reasons.

Apertus v1.5 70B reads the fields. It copies each value as printed, and does not compute or
correct anything. Deterministic code then checks every value against something it can verify: the
payment QR code, IBAN and reference check digits, the UID check digit, Elsinore's vendor registry
and payment history, and the invoice's own VAT arithmetic. Twelve explicit rules turn the check
results into the decision. Any failed rule refuses the invoice, so the system fails closed.

On the 400 training invoices the pipeline scores **0.946**: extraction 0.981, balanced accuracy
0.964. We got there in 16 measured steps from a 0.691 baseline (section 6). On the public
leaderboard the same version (v9) scores **0.928**.

## 2. Architecture

```
PDF ─► text layer (pypdf), or page images (pypdfium2) ─► Tesseract OCR (deu+fra+ita+eng)
    ─► payment QR code (zxing-cpp): Swiss QR-bill or EPC
    ─► Apertus v1.5 70B: copy 15 fields as printed (JSON)
    ─► code: convert, repair and verify each field ─► second OCR look where a check fails
    ─► checks against Elsinore's registry (SQLite) and the invoice's arithmetic
    ─► 12 rules ─► pay / not_pay + reasons ─► submission.csv
```

`docs/architecture.md` has the same flow as a diagram and lists the modules of `src/elsinore/`.
A JSONL trace per invoice and a local review panel (`make panel`) show the fields, the checks and
the reasons next to the invoice.

### Target architecture

The system can run in all three target architectures. It has one network dependency at runtime:
the OpenAI-compatible endpoint named by `LLM_BASE_URL`.

| Part | Runtime | Network at runtime |
|---|---|---|
| Apertus v1.5 70B | Any OpenAI-compatible server, for example vLLM with `swiss-ai/Apertus-v1.5-70B` | Only to that server |
| Tesseract 5.5, zxing-cpp, pypdf, pypdfium2 | Local libraries | None |
| Vendor registry, payment history, blacklist | Local SQLite file (`data/elsinore.sqlite`) | None |
| Model answer cache, OCR cache, results | Local files under `cache/` | None |

- **a) On-premise:** serve Apertus on the organisation's own GPUs and set `LLM_BASE_URL` to that
  server. The 70B model in bf16 needs about 140 GB of GPU memory, for example two 80 GB cards.
- **b) Air-gapped:** install the Python packages, Tesseract and its language files, and the
  Apertus weights at build time. The pipeline then makes no call outside the local network.
- **c) Sovereign Swiss cloud:** point `LLM_BASE_URL` at an Apertus endpoint operated in
  Switzerland. At the event we used the organisers' gateway (`gateway.keera.ch`, provided with
  CSCS) because it was the 70B endpoint available to us.

**Build time** needs network access for `uv` packages, the Tesseract language data and the Kaggle
data download. **Runtime** needs none of these. No invoice data goes anywhere except the
configured model endpoint.

## 3. Use of Apertus

- **Model:** Apertus v1.5 70B (`apertus-v1-5-70b` on the gateway, `swiss-ai/Apertus-v1.5-70B` on
  Hugging Face). `LLM_NAME` selects it.
- **How it is used:** inference only. No fine-tuning, no adapters.
- **Where it runs:** the Keera / CSCS gateway at the event, called through the OpenAI-compatible
  chat API (`src/elsinore/llm.py`). Temperature 0, `response_format: json_object`, at most 1,200
  answer tokens, 6 parallel workers.

**Calls per invoice.** One extraction call reads 15 fields (`RAW_FIELDS` in `extract.py`). If its
answer is not valid JSON, the call is repeated once. A second, smaller call (`arithmetic.py`) reads
the printed VAT rates and amounts, but only when the total equals the net, which is about 15 of 400
invoices.

**Why text and not images.** Apertus accepts images on the gateway. On page images it invented
values: 0.228 on 40 training invoices, against 0.744 with the Tesseract transcript. We therefore
give it the OCR text and keep the images for the QR code and the second look.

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
5. **Every value must be verifiable.** IBANs must pass mod-97, QR references mod-10, RF
   references mod-97, Swiss UIDs their mod-11 check digit. A total without a QR code must appear in
   the OCR text. A UID whose digits are not in the text is emptied. A failing field gets a second
   OCR pass, and a repair is accepted only if the check digit then passes.
6. **No silent filling.** A missing value is never copied from the registry. A UID is never
   corrected to the nearest known vendor: 11 training invoices are frauds that use a UID one digit
   away from a real vendor's.
7. **Fail closed, and explain.** Twelve named rules (`decide.py`). Any rule that fires refuses the
   invoice, and its name is the reason shown in the trace and the review panel.
8. **Reproducible.** Model answers are cached by a hash of the request, and OCR results by a hash
   of the file. A rerun gives the same CSV.

### The decision rules

| Rule | Refuses when | On train: fires / wrong |
|---|---|---|
| `vendor_unknown` | The UID is not in the vendor registry | 126 / 6 |
| `uid_invalid_or_missing` | No valid Swiss UID | 56 / 6 |
| `iban_invalid_or_missing` | No IBAN that passes mod-97 | 33 / 2 |
| `blacklisted` | The vendor is on Elsinore's blacklist | 34 / 0 |
| `already_paid` | The vendor's invoice number is already in the payment history | 29 / 0 |
| `amount_missing` | No total | 15 / 1 |
| `vat_rate_impossible` | Total over net implies more than 8.1% VAT | 14 / 1 |
| `vat_amount_mismatch` | The printed VAT amounts don't explain total minus net | 14 / 0 |
| `iban_not_vendors` | The IBAN is not the one the registry holds for this vendor | 10 / 0 |
| `number_missing` | No invoice number | 9 / 0 |
| `vat_not_added` | Total equals net although a VAT rate above 0% is printed | 8 / 1 |
| `vat_total_mismatch` | Net plus the printed VAT doesn't give the total | 4 / 0 |

"Wrong" counts the paid training invoices on which the rule fired. Each wrong firing comes from a
reading error (mostly a UID or IBAN misread on a photo), not from the rule itself. We designed
every rule on the true training fields first, then kept it only if the full pipeline score rose.

## 4. Data

- **Source:** the Kaggle competition `hackapertus-artificialy` from Artificialy: 400 training
  invoices with answers, 200 test invoices without, and `elsinore.sqlite` with 140 vendors, 20
  blacklisted vendors and 632 paid invoices. All of it is synthetic, from a fictitious company.
- **Repository:** `data/` is ignored by Git. `cache/ocr/` holds the OCR transcripts of all 600
  invoices, so a rerun reads exactly our text. They are derived from the synthetic invoices. If the
  partner prefers, they can be removed, and Tesseract then rebuilds them (on another Tesseract build
  the text may differ slightly).
- **No personal data and no human subjects.** The challenge rules state the data is synthetic and
  will be open-sourced.
- **Use of the test set.** We never labelled or answered test invoices by hand, and
  `submission.csv` is written only by the pipeline. One teammate reviewed 30 test invoices to find
  *kinds* of reading errors. Each fix that came out of it is general code, and we kept it only if it
  raised the training score (`docs/experiments.md`, step 16).

## 5. Limitations

- **Photos.** On train, 10 invoices that should be paid are refused. Most have a UID, IBAN or total
  that OCR misread on a photo, so a check fails. The system then refuses rather than pays, which is
  the safe error, but it is still an error.
- **Missed refusals.** Three refusals on train are missed: line items that don't add up to the
  printed net, a wrong VAT amount that is not caught, and a missing total where we read the net
  ("Imponibile") as the total.
- **Rules come from 400 invoices.** A fraud pattern that is not in the training set goes
  unnoticed. The test set may have rules we never saw. The gap between train and public was 0.06
  for v7 (0.910 against 0.853) and is 0.02 for v9 (0.946 against 0.928).
- **Swiss VAT assumed.** `vat_rate_impossible` refuses anything above 8.1%. A foreign vendor that
  correctly charges 19% German VAT would be refused. No such invoice was paid in train.
- **Not fully deterministic across runs.** With fresh model calls, 3 of 200 test rows differed in
  one field each, because Apertus on a shared gateway is not fully deterministic even at
  temperature 0. The decisions were identical. The answer cache removes this on reruns.
- **Not tested:** other OCR engines, the 8B model on the full set, invoices longer than 4 pages
  (only the first 4 pages of a scan are read), and handwriting.

## 6. Evaluation procedure

Every change was measured with the official scorer (`utils/metric.py`) on all 400 training
invoices before it was committed, and the score is in the commit message. We kept a change only if
the score rose. Test submissions went to Kaggle only at milestones, so the public leaderboard was
never our optimisation target. `docs/experiments.md` lists every step and every rejected idea.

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

Train 400 at step 17: extraction 0.981, balanced accuracy 0.964 (158 of 168 invoices to pay are
paid, 229 of 232 invoices to refuse are refused). The biggest public step came from Gresa's review
of the reading errors (v8): 0.853 to 0.926.

To read the public score, we uploaded one diagnostic submission that pays every invoice. Its
balanced accuracy is 0.5 by definition, so its score of 0.476 means our test extraction was about
0.95, against 0.967 on train. The gap between train and public therefore comes mostly from the
decision, not from the reading.

**Trade-offs.**

- We made the reading precise first: a wrong IBAN or UID cascades into a wrong decision.
- We chose rules over a learned classifier: 400 examples are too few to trust a classifier on
  fraud, and every rule can be explained to an accountant.
- We accepted the cost of `require_printed_total` (it refuses 3 paid training invoices whose total
  OCR lost) because it removes invented totals.

## 7. Reproducibility

- **Commit:** `411266e`, whose `submission.csv` was produced by `make run-test` on the code of
  `8fee78e`.
- **Steps:** `make install`, set `LLM_API_KEY` in `.env`, `make download-data`, `make run-test`
  (details in the README).
- **Runtime:** Python 3.14, uv, Tesseract 5.5.2 (deu, fra, ita, eng). A laptop is enough: the model
  runs on the endpoint. About 10 minutes for the 200 test invoices with fresh model calls.
- **Measured:** a fresh clone of `88abe3c` with fresh Apertus calls gave identical decisions on
  200 of 200 test invoices, 197 of 200 identical rows, and a train score of 0.9098 against 0.9099.
- **Tests:** `make test` runs 115 tests (the template's, ours and Edin's VAT tests).

## 8. Models used

| Model | Version | Where | Used for |
|---|---|---|---|
| Apertus | v1.5 70B (`apertus-v1-5-70b`) | Runtime, Keera / CSCS gateway | All field readings and the VAT reading |
| Tesseract OCR | 5.5.2, `tessdata_fast` deu, fra, ita, eng | Runtime, local | Text of scanned and photographed pages |
| Claude (Anthropic) | Opus 5.5 | Development only, never at runtime | Coding assistant: writing code and analysing errors on the training set |

zxing-cpp 3.2.1 (QR codes), pypdf 7.2.0 and pypdfium2 5.15.2 are libraries, not models. No model
was trained or fine-tuned, so there is nothing on the Hugging Face hub.

## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References

- Swiss Payment Standards, QR-bill implementation guidelines (SIX).
- EPC069-12, Quick Response Code guidelines for SEPA credit transfers (European Payments Council).
- ISO 13616 (IBAN) and ISO 11649 (RF creditor reference): mod-97 check digits.
- Swiss UID: Federal Statistical Office, UID check digit (mod 11).
- Tesseract OCR, https://github.com/tesseract-ocr/tesseract
- Apertus, https://huggingface.co/swiss-ai
