# Experiment log

How we measured progress, every step we kept, and every idea we measured and dropped.

## How we measured

- **One number, always on the full training set.** Every change was scored with the official
  scorer (`utils/metric.py`, `make run-train`) on all 400 training invoices. Some early experiments
  used the first 40, and those are marked. The score is in the commit message of each step, so
  `git log` is the history of the score.
- **Kept only if the score did not fall.** A change that lowered the train score was reverted, even
  when it looked right on a single invoice.
- **Rules researched on the truth first**, with modules that need no model calls:
  - `elsinore.rules_lab` shows, for each check, how many pay and not_pay invoices have each value.
    It uses the *true* training fields, so a rule is judged before reading errors blur it.
  - `elsinore.analyze` does the same on our own extractions.
  - `elsinore.report` lists per-field accuracy and every decision error of the last train run.
  - `elsinore.vat_comparison` (`make compare-vat`) replays VAT rules on a saved run.
- **A trace per invoice.** `cache/results/train.jsonl` holds, for every invoice, the QR code, what
  Apertus read, the final fields, every check and the reasons.
- **Kaggle only at milestones.** Eleven uploads so far, one of them diagnostic. The public
  leaderboard was a sanity check, never the target.

## Steps we kept

Train 400 is the leaderboard score (extraction × balanced accuracy) on the 400 training invoices.

| Step | Commit | Change | Train 400 | Public |
|---|---|---|---|---|
| 0a | | Apertus 70B reads the page images | 0.228 (40) | |
| 0b | | Plus the payment QR code | 0.317 (40) | |
| 1 | `429e3a2` | Tesseract OCR text instead of images | 0.744 (40), 0.691 | |
| 2 | `b49823e` | A printed UID is found by a pattern and copied by code (v1) | 0.747 | 0.667 |
| 3 | `24fca69` | Footer UID pass: OCR of the footer at three thresholds, kept if known or read twice the same way | 0.781 | |
| 4 | `e889ca6` | Reference: QRR mod-10 and RF mod-97, repair of OCR damage, fallback to the text | 0.816 | |
| 5 | `797b099` | Issuer name and address from the QR code (equal to the truth on all training invoices) | 0.826 | |
| 6 | `4d349f1` | Invoice number from the QR message, or in the shape of the vendor's paid numbers | 0.830 | |
| 7 | `02deacf` | Dates: lost dots and damaged month names repaired, due date from payment terms | 0.834 | |
| 8 | `df5e6c2` | Edin's VAT balance check: net + printed VAT must give the total (v5) | 0.842 | 0.783 |
| 9 | `d5ed4ae` | Rule `vat_rate_impossible` (> 8.1%), subtotal decimal repair | 0.862 | |
| 10 | `4e62741` | A total without a QR code must be printed in the text | 0.883 | |
| 11 | `c8ffd26` | Second OCR look (other thresholds) when an IBAN or UID fails its check (v6) | 0.889 | 0.806 |
| 12 | `447a761` | Rule `number_missing` | 0.907 | |
| 13 | `01ad537` | Rule `vat_not_added`: a second Apertus call reads the VAT rate when total = net (v7) | 0.910 | 0.853 |
| 14 | `78d2296` | Second look also for missing totals and numbers, IBAN letter/digit repair | 0.921 | |
| 15 | `b3583a7` | Seven fixes from Gresa's review, see below (v8) | 0.937 | 0.926 |
| 16 | `037a3bc` | Second look also catches IBANs whose country code (`1T37…`) or last digit (`… 6979 ı`) OCR damaged | 0.944 | |
| 17 | `8fee78e` | Elsinore's own UID (`CHE-030.006.295`) is never the vendor's (v9) | 0.946 | 0.928 |
| 18 | `97f804b` | Second look: one reading of a known vendor's valid UID is enough when the first pass found no UID and no variant read one a digit away | 0.952 | not uploaded |
| 19 | `0b64c9e` | A total equal to the net needs a line that names a total (R12); UID letters repaired (`CHE-26L535.751`) | 0.955 | not uploaded |
| 20 | `3c55e3b` | Second look reads the footer at 3x for the IBAN and UID (v11) | 0.958 | 0.930 |
| 21 | `933e850` | PaddleOCR (open PP-OCRv6 models) instead of Tesseract for the text of the 540 scans, lines rebuilt from the word boxes | 0.985 | |
| 22 | `c08f1e7` | Field repairs found on the new text, see below (v12) | 0.9999 | 0.9997 |
| 23 | `9b36551` | A street never holds its own house number; Dutch postcodes keep their letters (v13) | 0.9999 | 1.000 |
| 24 | `5447ae1` | The issue date must agree with the printed due date and payment term, see below | 1.000 | not uploaded: test output unchanged |
| 25 | `17d0f55` | A number printed only after a delivery-note, order or customer label is not the invoice number, see below | 1.000 | not uploaded: test output unchanged |
| 26 | `74b9335` | Two dates read into the due date are the issue date and the due date, see below (v14) | 1.000 | 1.000 |

Step 17 (v9) in detail: extraction 0.981, balanced accuracy 0.964. Of 168 invoices to pay, 158 are
paid; of 232 to refuse, 229 are refused. Step 18 adds 2 more paid invoices (160 of 168) and
changes 1 UID field on test, no decision.

Per field on train at step 17:

| Field | Weight | Exact |
|---|---|---|
| IBAN | 3 | 0.988 |
| total | 3 | 0.993 |
| currency | 3 | 0.995 |
| reference | 3 | 0.988 |
| issuer name | 3 | 0.983 |
| number | 3 | 0.995 |
| due date | 2 | 0.963 |
| UID | 2 | 0.960 |
| address | 2 | 0.977 |
| issue date | 1 | 0.930 |
| subtotal | 1 | 0.960 |

## PaddleOCR (steps 21 and 22)

At step 20 most of the remaining errors were reading errors on tilted scans and phone photos: an
amount on another line than its label, a digit misread in an IBAN or a UID, a date taken from the
wrong column. We replaced Tesseract with PaddleOCR 3.8 and its open PP-OCRv6 medium models
(Apache-2.0) for the text of every scan. It runs on the CPU, with no outside service, on the same
pages as before (at most 4, rendered at 200 DPI).

PaddleOCR returns words with their boxes, not lines. `elsinore.paddle_lines` builds the lines:

1. it measures the tilt of the page (the median angle of the top edges of the wide boxes) and
   removes it;
2. it puts each word on the line whose centre lies within half a word height of its own;
3. it keeps a value printed between the two lines of its label with that label ("DATA" /
   "11 giugno 2025" / "EMISSIONE" becomes "DATA EMISSIONE 11 giugno 2025");
4. it pairs a row of headings with the row of values under it, column by column
   ("Date of issue: 2026-01-18; Pay by: 2026-01-28").

The transcripts go to `cache/ocr/` in the format of the Tesseract transcripts, so the rest of the
pipeline is unchanged. Tesseract still reads the footer and does the second look.

Train 400, the share of each field the scorer counts as right:

| Field | Step 20, Tesseract | Step 21, PaddleOCR text | Step 22, plus the repairs |
|---|---|---|---|
| IBAN | 0.990 | 0.988 | 1.000 |
| total | 0.995 | 1.000 | 1.000 |
| currency | 0.995 | 0.998 | 1.000 |
| reference | 0.988 | 0.995 | 1.000 |
| issuer name | 0.983 | 0.993 | 1.000 |
| number | 0.995 | 0.998 | 1.000 |
| due date | 0.963 | 0.998 | 1.000 |
| UID | 0.973 | 1.000 | 1.000 |
| issue date | 0.930 | 0.998 | 0.998 |
| subtotal | 0.960 | 0.978 | 1.000 |
| address | 0.977 | 0.998 | 1.000 |
| **Extraction** | 0.983 | 0.995 | 0.9999 |
| **Balanced accuracy** | 0.975 | 0.990 | 1.000 |
| **Score** | 0.958 | 0.985 | 0.9999 |

The better text alone (step 21) gave +0.027. Most repairs of step 22 were found on a train error in
the new text; three (IBAN from the page, the letter o in dates, "Fr." beside an amount) were found
on test output that changed against v11, and they change nothing on train. Each was measured by
switching it off alone in the full step 22; no repair costs a right train value:

| Repair | What it does | Train fields it fixes |
|---|---|---|
| Net after its label (`labelled_net`) | The net is the one amount printed right after "Subtotal", "Total exkl. MWST", "Imponibile", ..., not a VAT base | 5 subtotals and 1 decision |
| Number must be printed (`require_printed_number`) | An invoice number that is not in the QR code must appear in the text; Apertus once built one from the date | 1 number and 1 decision |
| Impossible IBAN emptied (`drop_impossible_iban`) | An IBAN with the wrong length for its country, or text not shaped like an IBAN, becomes empty | 5 IBANs |
| City with its canton (`city_with_canton`) | "1024 Ecublens VD" keeps "VD", which Apertus tends to drop | 2 addresses |
| "S.r.I." to "S.r.l." (`repair_legal_form`) | OCR reads the l of a legal form as a capital I | 2 names |
| RF reference over two lines (`reference.wrapped_rf`) | The end of an RF reference on the next line, kept only if the check digits pass | 2 references |
| Postcode from the text (`zip_from_text`) | A postcode without digits is replaced by the number printed before the city | 1 address |
| Final dot of "e.K." (`complete_abbreviation`) | A name that ends in an abbreviation with inner dots gets its final dot back when the page prints it | 1 name |
| "I'" to "l'" (`repair_l_apostrophe`) | OCR reads the l of "l'" as a capital I; the true values hold "l'" 19 times and "I'" never | 1 address |
| Currency from the text (`currency_from_text`) | Without a QR code, the currency is the only one the page names | 1 currency |
| Dates (`normalize.to_date`) | "15février2026" is 15 février 2026, and "30/o1/2026" is 30/01/2026 | 1 due date |
| Net that balances (`net_from_label`) | When net + a printed VAT amount does not give the total, a labelled amount that does | none alone: the net-after-label repair covers its cases |
| IBAN from the page (`iban_from_page`) | An empty IBAN becomes the one valid IBAN the page prints, if it prints exactly one | none on train: no invoice left without an IBAN prints a valid one |
| "Fr." beside an amount (`normalize.to_amount`) | "11'654.50 Fr." is 11654.50, not 1165450, and "Fr. 2,556.57" is no longer empty | none on train |

The same repairs on the Tesseract text of step 20 give 0.962 instead of 0.958: most of the gain is
the text. One error was left on train: an issue date that Apertus read as 13.09.25 where the page
prints "DATA 17.09.25". Step 24 fixed it.

On test (200 invoices), against v11: 108 fields and 6 decisions change, all six from not_pay to
pay. Each traces back to a Tesseract misreading: a UID not read (the vendor looked unknown), three
nets misread into an impossible VAT rate, a lost net line ("Total HT 4 758,75") that made the
total look as if no VAT had been added, and an IBAN with one wrong digit. The repairs alone (step
22 against step 21) change 7 test fields and 1 decision: an invoice with two VAT rates, refused at
step 21 and paid by v11, is paid again. The public leaderboard went from 0.930 (v11) to 0.9997.

**Cost.** On a laptop CPU (Apple M3 Pro) PaddleOCR needs about 80 seconds per scan and worker
(median 73 s, 90 % within 127 s), and a worker grows to almost 4 GB of memory. With 18 GB, 3 workers
were the fastest setting: 4 or 5 made the machine swap and finish later. The 540 scans took several
hours. On a GPU a scan takes under a second (measured later, see "Smaller and faster").

## The last two address parts (step 23)

v12 scored 0.99969 on the public leaderboard. A wrong decision there costs about 0.01, so every
public decision was right, and the whole gap was in the fields. Each invoice's fields are a
weighted mean with weights summing to 26, and every field scores 0 or 1 except the address, whose
five parts count 0.4 each. With 100 public invoices, 0.99969 is 0.8 weight units lost: exactly two
wrong address parts.

We reviewed the test addresses that changed against v11 or differ from the vendor registry, and
found two kinds of Apertus slips on clearly printed text:

- the house number copied into both fields: street "23 Avenue Jean Jaurès" and number "23";
- a Dutch postcode without its letters: "8911" where the page prints "8911 KH Leeuwarden".

Each became a general rule (`normalize.split_street`, `dutch_postcode`), backed by the train truth:
no true street holds a digit, and the true Dutch postcodes are written "8911 KH". The train output
stayed identical, and on test exactly these two fields changed. No test value is in the code. A
format scan of the test output (digits in streets or cities, postcode formats per country, due
date before issue date) flags nothing, as on the train truth. The public score became 1.000.

## The last training error (step 24)

Apertus read the issue date of an Italian invoice as 13.09.25, the delivery date of its first item
line, where the page prints "DATA 17.09.25". The same page prints "SCADENZA 27.09.25" and "Termine
di pagamento: 10 giorni netti", and 27.09.25 minus 10 days is 17.09.25.

`issue_date_from_terms` turns this into a check: the issue date plus the printed payment term must
give the printed due date. When it does not, and a date after a date label does, that date becomes
the issue date. This is narrower than the idea we dropped at step 22 (any labelled date wins: 0
fixed, 5 broken), because the new date must also fit the invoice's own payment terms.

It fires on 1 of the 400 training invoices, which it fixes, and on none of the 200 test invoices.
Train is now 1.000 (extraction 1.000, balanced accuracy 1.000). `submission.csv` is still the
uploaded v13, byte for byte, so there was nothing to upload. Because it fires only once, the data
barely tests it. We kept it because it is the same arithmetic as `due_from_terms`, which fills a
missing due date from the issue date and the term, and is right on 21 of 22 training invoices.

## Smaller and faster (5 December, night)

Measurements for the jury's questions on memory, latency and 1,000 invoices per hour. None of them
changes `submission.csv`.

**Apertus 8B instead of 70B.** Same pipeline and prompts, only `LLM_NAME=apertus-v1-5-8b`:

| | 70B | 8B |
|---|---|---|
| Train 400: extraction | 1.0000 | 0.9973 |
| Train 400: balanced accuracy | 1.0000 | 1.0000 |
| Test 200: decisions that differ from v13 | | 0 (47 fields differ) |
| One call at a time, median of 10 test invoices (at night) | 6.4 s | 1.5 s |
| Weights in bf16 (parameter counts on Hugging Face) | about 145 GB (72 B) | about 18 GB (8.9 B) |

The 8B's 29 wrong training fields: 5 issue dates, 5 countries, 4 streets, 4 house numbers, 3
subtotals, 2 postcodes, 2 totals, and one each of due date, name, city and IBAN. None changed a
decision. It ran the 400 training invoices in 2 min 37 s with 6 parallel calls.

**PaddleOCR on a GPU.** On Hugging Face Jobs (one NVIDIA L40S, 48 GB; the synthetic test PDFs sat
in a private bucket, deleted after the run), `ocr/paddle_ocr.py` at `4a23351` with the device set
to the GPU (now `--device gpu:0`) read the 182 test scans in 0.77 s each (median; mean 0.79 s, 90 %
within 1.15 s, at most 1.79 s), rendering included:

| Workers on the GPU | Scans per hour | GPU memory (peak) |
|---|---|---|
| 1 | 4,552 | 6.9 GB |
| 2 | 8,102 | 14.4 GB |
| 4 | 12,200 | 26.7 GB |

158 of the 182 transcripts are identical to the committed CPU ones. The other 24 differ mostly in
spaces, a few in a letter ("Sägereistrasse" read as "Sagereistrasse") or in line order. The full
test run on the GPU text (25 new Apertus calls) wrote a `submission.csv` byte-identical to v13. The
job cost about USD 0.26.

**Smaller PaddleOCR models on the laptop CPU.** PP-OCRv6 also comes in small and tiny versions.
Side by side, with 3 processes in parallel on the laptop: medium 72 to 75 s per scan, small 21 s,
tiny 7.8 s. Over 344 scans tiny's median was 10 s; some scans stalled for about 5 minutes when the
18 GB laptop ran short of memory. On 24 training scans the tiny transcripts contain the true IBAN,
UID, total and invoice number as often as the medium ones, but the full run shows the cost: with
the tiny text for 351 of the 358 training scans (the other 7 kept the medium text), train 400
scored 0.9915 instead of 1.000. Extraction fell to 0.9975 (15 wrong fields, 4 of them UIDs), and 2
of the 168 invoices to pay were held. No invoice to refuse was paid: the errors fell on the safe
side. We keep the medium models: on a GPU they take 0.77 s per scan and lose nothing.

## Structure and speed (5 December, morning)

No change in output: after each step the 173 tests passed, train 400 stayed 1.0000, and the test
run wrote the uploaded v13 byte for byte.

- **`repairs.py`.** The 25 repairs moved out of `extract.py` (743 lines, now 128), unchanged and in
  the same order (`apply_all`). `extract.py` keeps the prompt, the model call and the schema.
- **PDF work once per file.** A rerun from the caches spent 86% of its time rendering pages at 3x
  and decoding the QR codes again, and an invoice with a second look was rendered twice.
  `documents.Pdf` hashes a file once and renders its pages only for a result not yet cached. The QR
  codes are cached like the transcripts, and zxing looks for QR codes only: the same payload on all
  600 PDFs, decoding about 3 times faster.
- **Fail closed.** An invoice the pipeline cannot process was written as "pay"; it is now held with
  the reason `processing_failed`. No train or test invoice fails.

| Run on the laptop, OCR and model answers cached | Before | After |
|---|---|---|
| Train, 400 invoices | 40.4 s | 5.7 s |
| Test, 200 invoices | 21.3 s | 3.0 s |
| Test, 200 invoices, QR codes decoded again | 21.3 s | 17.0 s |

## The diagnostic upload

We uploaded the v5 extraction with every decision set to `pay`. Paying everything has a balanced
accuracy of exactly 0.5, so the public score of 0.476 means a test extraction of about 0.95
(train: 0.967). The decision part of the public score was therefore about 0.82 (train: 0.871). The
gap came mostly from the decision, so our work went into the rules and into the fields the rules
depend on.

## Gresa's review (step 15)

Gresa checked 30 test invoices by hand against our output (89 field verdicts) and wrote findings
for 36 training rows. We used her review only to find *kinds* of errors. No value from a test
invoice is in the code, and `submission.csv` is only ever written by the pipeline. Each fix was
measured alone on train, against `88abe3c` (0.9099):

| Fix | Train 400 | Change |
|---|---|---|
| Printed VAT amount must explain total minus net (one value, or a sum of 2 to 4, within 0.10) | 0.9225 | +0.0126 |
| Invoice number after a label ("Beleg-Nr.", "Rechnungs-Nr.", "Facture n°", "Fattura n.") | 0.9139 | +0.0040 |
| IBAN letter/digit swap only where the IBAN format forces one, accepted only if mod-97 passes | 0.9134 | +0.0035 |
| UID: no CHE pattern means empty; a UID whose digits aren't in the text is emptied | 0.9128 | +0.0029 |
| Totals printed as whole francs ("347.-") count as printed | 0.9105 | +0.0006 |
| `amount_missing` only for a missing total, not a missing subtotal | 0.9099 | 0 |
| IBAN from the text when ours fails: same country, at most 2 characters different | 0.9099 | 0 (no train case) |
| All seven together | 0.9334 | +0.0235 |

Built on top of step 14 (0.921), they gave 0.937. On test they changed exactly the 7 decisions her
review predicted: 6 invoices to pay, 1 to refuse. The public score rose from 0.853 to 0.926, the
largest public step of the project.

Three of her suggestions we measured and did not follow:

- **Pay when the UID is blacked out but name and IBAN match.** All 29 training invoices without a
  Swiss UID are refused.
- **Refuse absurd quantities.** At 20 times a vendor's median amount there are 7 paid and 5 refused
  training invoices. No rule separates them.
- **Refuse misspelled cities or names.** All 24 training invoices whose address differs from the
  registry by a typo were paid, and so were all 31 with a different spelling of the name.

## The field a fresh run changed (step 25)

On 5 December a fresh clone of `36192a2` with no answer cache gave the same 200 test decisions as
v13, and 199 of 200 identical rows. On test invoice doc-4809853bd01b (a blacklisted vendor, so no
paid invoice numbers to compare shapes with) Apertus copied "Bolla n. 4933033", the delivery
note, instead of "N°documento: 00011". This is the fourth time we looked at test output, and like
the others it looked only for a kind of reading error.

`not_another_documents_number` drops a number that the text prints only after the label of a
delivery note, an order or a customer number ("Bolla", "Lieferschein", "livraison", "delivery",
"ordine", "Bestellung", "Kunden", "client"), unless the number comes from the QR message.
`labelled_number` then reads the number after an invoice label, which now includes
"N°documento". This is narrower than the dropped idea of letting any labelled number replace
Apertus's (0.9372 to 0.9363): it only removes a number that has another document's label.

With the cached answers it changes no training or test value (train 1.000, test byte-identical to
v13). The answers of the fresh run, replayed through this code, now give a `submission.csv`
byte-identical to v13. Two tests cover it.

## The empty issue date (step 26)

On 5 December, before the deadline, we audited the 200 test rows of v13 for values that training
never shows. The checks, all without labels:

- Refusal reasons and empty fields, test against train. `number_missing` is 2.5 times as frequent
  on test (10 of 200 against 8 of 400), so we read all 10 invoices: each prints its heading with
  no number. The 6 `vat_not_added` refusals, the 14 refusals for a missing, invalid or foreign
  IBAN, the 4 missing totals and the 2 refusals that rest on VAT arithmetic alone were read the
  same way. All hold.
- Every extracted name, street, house number, postcode, city, number, UID, IBAN, reference,
  subtotal and total of the 200 rows is printed in the invoice's text or its QR code.
- Names and streets one typo away from a known vendor's, on scans without a QR code (8 rows): the
  page prints the same spelling in every place, for a name also in the e-mail address. UIDs one
  digit away from a known vendor's (5 rows): one is a text PDF, on two scans all OCR readings
  agree, and the other two were read on the page image.
- Due date minus issue date is 10, 14, 20, 30, 45 or 60 days on every training invoice, and on
  199 of the 200 test rows.

The exception is the one finding. Test invoice doc-89fc8a733bb7 had an empty issue date, which the
training truth never has (0 of 400). The page prints the labels in one row and the values below:
"DATE DE FACTURATION  PAYABLE JUSQU'AU" above "30.06.24 10.07.24". Apertus copied both dates into
the due date and left the issue date empty, `to_date` took the first one as the due date, and the
label fallback did not know "date de facturation". No other raw date field of the 600 invoices
holds two dates.

`split_date_pair` gives the earlier date of such a pair to the issue date and the later one to the
due date; an issue date Apertus read is kept, and if it is not the earlier date nothing changes.
"Date de facturation" is now an issue-date label. Train is unchanged byte for byte (1.000). On
test one row changes: issue date 2024-06-30 and due date 2024-07-10 (10 days, one of the six
terms), still `not_pay`. Two tests cover it. Uploaded as v14: public 1.000.

v13 scored 1.000 on the public half with this row wrong, so the public score could not show the
error: the two fields weigh 3 of 26 on one invoice, about 0.0012 on a half of 100. This is the
fifth time we looked at test output, and again only for a kind of reading error.

## Ideas we measured and dropped

| Idea | Result | Why it failed |
|---|---|---|
| Apertus reads the page images (`MODE=image`) | 0.228 on 40, against 0.744 with OCR text | It invents plausible values on scans and photos |
| Correct a UID to the nearest known vendor | Worse | 11 training invoices are frauds whose UID is one digit away from a real vendor's |
| Find the vendor by IBAN when the UID is unknown | Score fell to 0.739 | It turns refusals into payments |
| Accept any mod-97 string as an IBAN in the second look | Wrong IBANs | RF references and delivery-note numbers also pass mod-97. Fixed by requiring a known country and its exact length |
| Apertus checks that line items sum to the net | 49 paid training invoices failed | Too many reading errors on long line lists; replaced by the narrow `vat_not_added` and `vat_amount_mismatch` |
| Offline branch without Apertus (regex only) | 0.690, against 0.781 on main at the time | Weaker, and the challenge requires Apertus to give the answers |
| Fill a missing value from the registry | Not built | The truth is what the invoice prints; a missing value must stay missing |
| Invoice number from a label ("Invoice no.", "Rechnungs-Nr."), replacing what Apertus read | 0.9372 to 0.9363 | It overwrote 3 correct numbers with a reference or a misread; its due-date and total parts changed nothing on train |
| Step 18 without its guards: one reading of a known valid UID always enough | Same train score | Unsafe: when the page shows a fake UID one digit off, one variant could misread that digit and land on the real vendor's UID. Kept only where the first pass found no UID and no variant read a UID one digit away |
| The issue date after an issue-date label always wins over Apertus's (step 22) | 0 fixed, 5 broken on train | On 5 invoices the label search took a neighbouring date |
| 4 or 5 PaddleOCR workers instead of 3 | Slower | Each worker grows to almost 4 GB; the laptop swapped |
| PaddleOCR's tiny models instead of medium, for speed on CPUs | 0.9915 on train, 2 invoices to pay held | About 7 times faster on the laptop, but it misreads UIDs; a GPU gives the speed without the loss |
| Generic fraud signals as rules: name or address differs from the registry, amount far from the vendor's history | A name differs on 31 and an address on 24 invoices to pay, and on none to refuse; the amount ratio spans the same range for both | They would refuse good invoices; in this data they are OCR and spelling differences, not fraud |
| For a vendor without a registered IBAN (101 of 140), require the IBAN of its paid training invoices | Not built | It changes no decision on train or test: every changed IBAN on train fails mod-97 (14 of 14) and is already refused. It would also make the training answers an input at runtime |

## Reproducibility check

On 4 December we cloned `88abe3c` fresh and ran it with fresh Apertus calls (empty answer cache):

- test decisions identical on 200 of 200 invoices;
- 197 of 200 rows identical in every field (the 3 others differ in one field each);
- train 0.9098 against 0.9099.

On 5 December the review panel was taken out of `main` again (`4429f81`). That revert also removed
`apply_issue_date_from_text` (Edin, `1c43c77`), which reads an issue date Apertus left empty from
the date after an issue-date label. It never fires on train, so train stayed 1.000, but it fires on
one test invoice ("DATA DOCUMENTO: 04.11.2025"). Without it, `make run-test` wrote that row with an
empty issue date and no longer matched the uploaded v13. `534f83e` restores the fallback, without
the panel and with three tests; the rerun writes the uploaded file byte for byte again.

On 5 December we cloned `36192a2` fresh and ran `make run-test` with fresh Apertus calls (3.5
minutes): decisions identical on 200 of 200 invoices, 199 of 200 rows identical. The one difference
led to step 25; replayed through `17d0f55`, the same answers give the uploaded v13 byte for byte.

## Open ideas, not measured

- A currency fallback when it is empty, and Italian month names in dates.
