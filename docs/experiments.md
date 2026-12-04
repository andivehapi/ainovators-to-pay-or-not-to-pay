# Experiment log

Every change we measured, in order. Scores come from `make score` on train (the official metric in
`utils/`). **Total = reading × decision.** Runs on 40 invoices are the first 40 of train
(`make run-train LIMIT=40`); runs on 400 are the whole of train.

| Time (2026-12-04) | Change | Invoices | Reading | Decision | Total |
| --- | --- | ---: | ---: | ---: | ---: |
| — | Apertus 70B reads the page images | 40 | 0.409 | 0.559 | 0.228 |
| — | + payment QR code, and all pages instead of the first | 40 | 0.590 | 0.537 | 0.317 |
| — | + Tesseract OCR transcript instead of the images | 40 | 0.879 | 0.847 | 0.744 |
| 11:22 | Same pipeline, all of train (commit `d07d5cb`) | 400 | 0.884 | 0.782 | 0.691 |
| 11:49 | UID taken from the printed text by code, not by Apertus (`b49823e`) | 400 | — | — | 0.747 |
| 12:20 | Second OCR pass on the page footer for the UID of photos (`24fca69`) | 400 | — | — | 0.781 |

— : not recorded at the time.

## What we learned

- **Reading drives everything.** Apertus read the page images poorly (0.409). Given an OCR
  transcript instead, the same model reads 0.879, and the decision improves with it (0.559 → 0.847)
  because the checks run on what was read.
- **Exact digits come from code, not from the model.** The QR code gives the IBAN and reference
  exactly; a regex on the printed text gives the vendor UID. UID right: 66.5% (Apertus) → 84.5%
  (printed text).
- **A wrong reading becomes a wrong decision.** A missing or misread UID makes the vendor unknown,
  and the rules refuse the invoice. That is why fixing the UID raised the total by 0.09.
