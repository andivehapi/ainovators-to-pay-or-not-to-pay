"""Process invoices with resumable checkpoints and validate the competition export."""

import argparse
import hashlib
import json
import logging
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from utils.constants import Disposition, SubmissionColumn
from utils.logging_setup import setup_logger
from utils.models import InvoiceExtraction

from . import checks, config, decide, documents, evidence, extract, llm
from .storage import write_atomic

log = logging.getLogger("elsinore")


def find_pdfs(split):
    return sorted(
        p
        for p in (config.DATA / split).rglob("*")
        if p.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
    )


def cohort(paths: list[Path], name: str) -> list[Path]:
    if name == "all":
        return paths
    ranked = sorted(paths[40:], key=lambda p: hashlib.sha256(p.stem.encode()).digest())
    return ranked[:40] if name == "validation" else ranked[40:80]


def fingerprint(model: str, offline: bool) -> tuple[str, dict]:
    source = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        source.update(path.name.encode() + path.read_bytes())
    options = {
        "source_sha256": source.hexdigest(),
        "engine": "rules" if offline else "apertus",
        "model": None if offline else model,
        "gateway": None if offline else config.LLM_BASE_URL,
        "mode": os.getenv("MODE", "ocr"),
        "database_sha256": hashlib.sha256(
            (config.DATA / "elsinore.sqlite").read_bytes()
        ).hexdigest(),
        "lock_sha256": hashlib.sha256((config.ROOT / "uv.lock").read_bytes()).hexdigest(),
    }
    return hashlib.sha256(json.dumps(options, sort_keys=True).encode()).hexdigest(), options


def process(path, model=None, offline=False):
    start = time.monotonic()
    doc = documents.load(path)
    extraction, raw = extract.extract(doc, model=model, offline=offline)
    results = checks.run_all(extraction)
    results["printed_tax_balance"] = evidence.tax_balance(
        doc["text"], extraction.subtotal, extraction.total
    )
    disposition, reasons = decide.decide(results)
    transcript = "".join(doc["text"].casefold().split())
    support = {}
    for field in extract.RAW_FIELDS:
        value = raw.get(field)
        if (
            field in ("iban", "reference", "currency", "total")
            and (doc.get("qr") or {}).get(field) is not None
        ):
            support[field] = "payment_qr"
        elif value is None:
            support[field] = "missing"
        elif "".join(str(value).casefold().split()) in transcript:
            support[field] = "transcript_match"
        else:
            support[field] = "unconfirmed"
    return {
        "id": path.stem,
        "kind": doc["kind"],
        "pages": doc["pages"],
        "qr": doc.get("qr"),
        "raw": raw,
        "field_support": support,
        "extraction": extraction.model_dump(mode="json"),
        "checks": results,
        "disposition": disposition,
        "reasons": reasons,
        "seconds": time.monotonic() - start,
    }


def checkpoint(path: Path, directory: Path, model: str, offline: bool):
    key = hashlib.sha256(path.read_bytes()).hexdigest()
    target = directory / f"{path.stem}-{key}.json"
    if target.exists():
        try:
            row = json.loads(target.read_text())
            if row["id"] == path.stem:
                InvoiceExtraction.model_validate(row["extraction"])
                Disposition(row["disposition"])
                return row, True
        except (KeyError, ValueError, TypeError):
            pass
    row = process(path, model, offline)
    write_atomic(target, json.dumps(row, ensure_ascii=False))
    return row, False


def export(rows: dict, ids: list[str], split: str, manifest: dict) -> Path:
    columns = [c.value for c in SubmissionColumn]
    if split == "test":
        sample = pd.read_csv(config.DATA / "submission.csv", dtype=str)
        if list(sample.columns) != columns:
            raise ValueError("Unexpected sample submission columns")
        ids = list(sample["id"])
    if len(set(ids)) != len(ids) or set(ids) != rows.keys():
        raise ValueError("Duplicate or missing invoice IDs")
    output = []
    for ident in ids:
        row = rows[ident]
        if row["id"] != ident:
            raise ValueError("Invoice identifier mismatch")
        x = InvoiceExtraction.model_validate(row["extraction"])
        output.append((ident, x.model_dump_json(), Disposition(row["disposition"]).value))
    csv = pd.DataFrame(output, columns=columns).to_csv(index=False)
    name = "train_submission" if split == "train" else "submission"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    archive = config.ROOT / "submissions" / f"{name}-{stamp}.csv"
    write_atomic(archive, csv)
    write_atomic(archive.with_suffix(".json"), json.dumps(manifest, indent=2))
    write_atomic(config.ROOT / f"{name}.csv", csv)
    return archive


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="train", choices=["train", "test"])
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--cohort", choices=["all", "validation", "holdout"], default="all")
    parser.add_argument("--model", default=config.LLM_NAME)
    parser.add_argument("--workers", type=int, default=config.WORKERS)
    parser.add_argument(
        "--offline", action="store_true", help="Evaluate the deterministic engine only"
    )
    args = parser.parse_args()
    if (
        args.workers < 1
        or args.limit < 0
        or (args.split == "test" and (args.limit or args.cohort != "all"))
    ):
        parser.error("Use positive workers, nonnegative limit, and the complete split for test")
    setup_logger(config.LOGS)
    paths = cohort(find_pdfs(args.split), args.cohort)
    paths = paths[: args.limit] if args.limit else paths
    ids = [p.stem for p in paths]
    if not ids or len(set(ids)) != len(ids):
        raise SystemExit("Empty split or duplicate document IDs")
    if not args.offline:
        try:
            llm.preflight(args.model)
        except Exception as exc:
            raise SystemExit(f"Apertus preflight failed: {exc}") from exc
    version, options = fingerprint(args.model, args.offline)
    start = time.monotonic()
    rows, errors, resumed = {}, [], 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(
                checkpoint, p, config.CACHE / "checkpoints" / version, args.model, args.offline
            ): p
            for p in paths
        }
        for i, future in enumerate(as_completed(futures), 1):
            try:
                row, hit = future.result()
                rows[row["id"]] = row
                resumed += hit
            except Exception as exc:  # noqa: BLE001 - retain successful invoice checkpoints
                errors.append(futures[future].name)
                log.error("%s failed: %s", errors[-1], exc)
            if i % 20 == 0:
                log.info("%d/%d processed", i, len(ids))
    if errors:
        raise SystemExit(f"{len(errors)} failed. Successful checkpoints saved. Rerun to retry.")
    metadata = {
        **options,
        "split": args.split,
        "cohort": args.cohort,
        "workers": args.workers,
        "count": len(rows),
        "resumed": resumed,
        "elapsed_seconds": time.monotonic() - start,
        "gateway_usage": llm.stats(),
    }
    metadata["mean_document_seconds"] = sum(row["seconds"] for row in rows.values()) / len(rows)
    metadata["failed_checks"] = dict(
        Counter(
            k
            for row in rows.values()
            for k, value in row["checks"].items()
            if value is False
            and k in {"iban_valid", "uid_valid", "dates_ok", "totals_ok", "printed_tax_balance"}
        )
    )
    target = export(rows, ids, args.split, metadata)
    write_atomic(
        config.CACHE / "results" / f"{args.split}.jsonl",
        "".join(json.dumps(rows[k], ensure_ascii=False) + "\n" for k in ids),
    )
    log.info("Wrote %s (%s)", target, json.dumps(metadata))


if __name__ == "__main__":
    main()
