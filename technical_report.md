# Hack Apertus invoice extraction and validation

The pipeline reads synthetic supplier invoices for Elsinore Research AG. It returns the published invoice JSON and a decision to pay or hold each invoice. Apertus 1.5 70B is the configured inference model. The separately selectable offline engine provides measured predictions when the gateway is unavailable.

## Architecture and deployment

The Python process reads documents and the competition SQLite database locally. It extracts embedded PDF text or renders pages with PDFium, decodes payment QR codes with ZXing, and uses Tesseract for image-based invoices. PNG, JPEG and TIFF inputs use the same OCR path. The competition PDFs range from one to four pages.

A SHA-256 content key identifies each document. OCR reuses the original text cache format. New OCR entries also retain per-page word boxes, line membership and Tesseract confidence. If page confidence is low, the reader tries contrast enhancement and automatic page segmentation. It keeps the higher-confidence transcription. Cached document records also avoid repeated PDF rendering and QR decoding. TXT entries created with the original reader have no word boxes.

Apertus reads the text layer or transcript. The system prompt treats the invoice as untrusted evidence, distinguishes the supplier from the customer, preserves printed identifiers and asks for null when a value is unavailable. Python normalizes the printed values into the published Pydantic schema. Local parsing uses multilingual field labels, letterhead layout, payment QR data and literal registry matches. A narrow follow-up request can inspect labeled excerpts for an uncertain date, amount or IBAN. The correction path accepts a replacement only when it appears in that field's excerpt. A QR payment payload can supply payment fields. Word confidence and field-support labels are diagnostics and have no calibrated probability interpretation.

Deterministic checks examine IBAN and Swiss UID checksums, chronology, missing amounts, printed tax arithmetic, vendor identity, blacklist matches and previously paid invoices. Monetary checks use Decimal. Arithmetic discrepancies remain visible in diagnostics. With multiple taxes or a detected discount, the simple tax-balance check returns an unknown result. The competition schema scores net and gross totals and does not request line items, tax breakdowns or a customer object.

An on-premises deployment requires serving Apertus on an internal OpenAI-compatible endpoint and setting LLM_BASE_URL to that endpoint. The supplied Keera configuration sends invoice excerpts to the hosted gateway during online inference. Model weights and serving infrastructure are external deployment requirements. Download Python wheels, OCR packages, language data and competition files at setup time.

## Evaluation protocol

The official local scorer multiplies weighted field accuracy by balanced decision accuracy. Eleven field groups have total weight 26. The address group averages five address parts. The first 40 sorted training IDs reproduce the template benchmark. To select two additional non-overlapping groups, discard the first 40, sort the rest by SHA-256 of the document ID, then take positions 1–40 for validation and 41–80 for holdout. This partitions the current experiment. The repository already included decision rules investigated on training labels, so the holdout cannot establish independence from that earlier work.

Use the development log for measured scores, failures, timing and ablations. The official metric can be computed locally on labeled training rows. Only Kaggle can evaluate the test predictions. The model-backed path needs live evaluation with a valid gateway key.

## Reproduction

Install the environment and run the commands in the README. Each export writes a timestamped CSV and a JSON manifest under submissions/. The manifest records the extraction engine, model and endpoint when used, source digest, dependency lock digest, reference database digest, worker count, elapsed time, checkpoint hits, failed checks and available token usage. Per-document records in cache/results/ contain extraction evidence, decision reasons and timings. Rerunning the same command resumes completed invoices. A failed document prevents publishing an incomplete replacement CSV.

## Limitations

The date parser can miss labels split across complex tables. Printed payment references and subtotals can be absent or difficult to distinguish from order references and line totals. OCR can corrupt addresses and long identifiers. A printed value may itself be fraudulent, and payment QR data may disagree with the visible text. Decision reasons support manual review. The reading path uses document-level text-layer detection, so a PDF that mixes scanned and digital pages can omit scanned-page text. The renderer reads the first four pages for OCR. No live gateway accuracy or latency measurement was available during the recorded offline experiment.

## License

Creative Commons Attribution 4.0 (CC-BY-4.0).
