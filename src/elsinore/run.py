"""Run the pipeline on a split and write the submission file.

uv run python -m elsinore.run --split train --limit 40   # -> train_submission.csv
uv run python -m elsinore.run --split test               # -> submission.csv
"""

import argparse
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from utils.logging_setup import setup_logger

from . import arithmetic, checks, config, decide, documents, extract, second_look

log = logging.getLogger("elsinore")


def find_pdfs(split):
    pdfs = sorted(p for p in config.DATA.glob(f"**/{split}/**/*.pdf"))
    if not pdfs:
        pdfs = sorted(
            p
            for p in config.DATA.glob("**/*.pdf")
            if split in str(p.relative_to(config.DATA)).lower()
        )
    return pdfs


def process(path, model=None):
    pdf = documents.Pdf(path)
    doc = documents.load(pdf)
    extraction, raw = extract.extract(doc, model=model)
    results = checks.run_all(extraction, doc.get("text", ""))
    if path.exists() and second_look.needed(extraction, results, raw):
        texts = second_look.variant_texts(pdf)
        extraction = second_look.apply(extraction, texts, results, raw)
        if results.get("iban_valid") is not True or results.get("vendor_known") is not True:
            footer = second_look.footer_texts(pdf)
            extraction = second_look.apply_footer(extraction, footer)
        results = checks.run_all(extraction, doc.get("text", ""))
    results["vat_not_added"] = arithmetic.vat_not_added(
        doc, extraction.subtotal, extraction.total, model
    )
    disposition, reasons = decide.decide(results)
    return {
        "id": path.stem,
        "kind": doc["kind"],
        "pages": doc.get("pages"),
        "qr": doc.get("qr"),
        "raw": raw,
        "extraction": json.loads(extraction.model_dump_json()),
        "checks": results,
        "disposition": disposition,
        "reasons": reasons,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="train", choices=["train", "test"])
    parser.add_argument("--limit", type=int, default=0, help="only the first N invoices (0 = all)")
    parser.add_argument("--model", default=None)
    parser.add_argument("--workers", type=int, default=config.WORKERS)
    args = parser.parse_args()
    setup_logger(config.LOGS)

    pdfs = find_pdfs(args.split)
    if args.limit:
        pdfs = pdfs[: args.limit]
    if not pdfs:
        raise SystemExit(
            f"No PDFs for '{args.split}' under {config.DATA}. Run `make download-data` first."
        )
    log.info("%d invoices, model %s", len(pdfs), args.model or config.LLM_NAME)

    rows = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(process, p, args.model): p for p in pdfs}
        for i, future in enumerate(as_completed(futures), 1):
            path = futures[future]
            try:
                rows[path.stem] = future.result()
            except Exception as error:  # noqa: BLE001 - one bad invoice must not stop the run
                # Fail closed: an invoice the pipeline could not process is held for a person.
                log.error("%s failed: %s", path.name, error)
                rows[path.stem] = {
                    "id": path.stem,
                    "extraction": json.loads(extract.to_extraction({}).model_dump_json()),
                    "disposition": "not_pay",
                    "reasons": ["processing_failed"],
                    "error": str(error),
                }
            if i % 20 == 0:
                log.info("%d/%d done", i, len(pdfs))

    out_dir = config.CACHE / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{args.split}.jsonl").write_text(
        "\n".join(json.dumps(rows[k], ensure_ascii=False) for k in sorted(rows))
    )
    table = pd.DataFrame(
        [
            {
                "id": r["id"],
                "extraction": json.dumps(r["extraction"], ensure_ascii=False),
                "disposition": r["disposition"],
            }
            for r in (rows[k] for k in sorted(rows))
        ]
    )
    target = "train_submission.csv" if args.split == "train" else "submission.csv"
    table.to_csv(config.ROOT / target, index=False)
    log.info("wrote %s (%d rows)", target, len(table))


if __name__ == "__main__":
    main()
