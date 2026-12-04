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
  Apertus read, the final fields, every check and the reasons. The review panel (`make panel`)
  shows the same next to the invoice.
- **Kaggle only at milestones.** Seven uploads so far, one of them diagnostic. The public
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
| 20 | `3c55e3b` | Second look reads the footer at 3x for the IBAN and UID (v11) | 0.958 | not uploaded |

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

## Reproducibility check

On 4 December we cloned `88abe3c` fresh and ran it with fresh Apertus calls (empty answer cache):

- test decisions identical on 200 of 200 invoices;
- 197 of 200 rows identical in every field (the 3 others differ in one field each);
- train 0.9098 against 0.9099.

## Open ideas, not measured

- A subtotal label fallback ("Zwischensumme", "Totale netto", "Imponibile", "Net total").
- More issue-date labels ("Fakturadatum", "Place, dd.mm.yy").
- A currency fallback when it is empty, and Italian month names in dates.
