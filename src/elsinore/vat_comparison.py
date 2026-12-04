"""Evaluate VAT refusal rules against frozen extractions, without model calls.

python -m elsinore.vat_comparison --baseline cache/results/train.jsonl
Writes review artifacts only; never replaces the live submission.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import pandas as pd

from utils.constants import Disposition
from utils.metric import Scorer
from utils.models import GroundTruth, Prediction

from . import config, decide, documents, vat


def compare(rows, truths, texts):
    """Keep saved extraction and decision inputs fixed for a paired comparison."""
    baseline = [Prediction.model_validate(row) for row in rows]
    ids = [row.id for row in baseline]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate baseline invoice IDs")
    if len(truths) != len({t.id for t in truths}):
        raise ValueError("Duplicate ground-truth invoice IDs")
    if not ids or set(ids) != {t.id for t in truths}:
        raise ValueError("Baseline must cover exactly the ground-truth invoice IDs")
    if any(p.extraction is None or p.disposition is None for p in baseline):
        raise ValueError("Every baseline row needs an extraction and disposition")
    if set(ids) - texts.keys():
        raise ValueError("Missing invoice transcripts")
    truth_by_id = {t.id: t for t in truths}
    candidates, details = [], []
    for prediction in baseline:
        x = prediction.extraction
        result = vat.compare(texts[prediction.id], x.subtotal, x.total)
        reasons = [name for name, rule in decide.VAT_RULES.items() if rule(result)]
        candidate = prediction.model_copy(
            update={"disposition": Disposition.NOT_PAY if reasons else prediction.disposition}
        )
        candidates.append(candidate)
        details.append(
            {
                "id": prediction.id,
                "truth": truth_by_id[prediction.id].disposition,
                "baseline": prediction.disposition,
                "candidate": candidate.disposition,
                "changed": candidate.disposition != prediction.disposition,
                "reasons": reasons,
                **result,
            }
        )
    changed = [d for d in details if d["changed"]]
    summary = {
        "baseline": Scorer.run(truths, baseline).model_dump(mode="json"),
        "candidate": Scorer.run(truths, candidates).model_dump(mode="json"),
        "changed": len(changed),
        "corrected": sum(d["candidate"] == d["truth"] for d in changed),
        "regressed": sum(d["baseline"] == d["truth"] for d in changed),
        "checks": {
            key: dict(
                Counter(
                    "unknown" if d[key] is None else "pass" if d[key] else "fail" for d in details
                )
            )
            for key in ("vat_balance_ok", "vat_amounts_ok")
        },
    }
    return summary, details, candidates


def transcript(path):
    """Use the same PDF/OCR text as the pipeline, without OCR or LLM reruns."""
    text = documents.read_text(path)
    if len(text) >= documents.MIN_TEXT_CHARS:
        return text
    key = hashlib.sha256(path.read_bytes()).hexdigest()[:24]
    cached = config.CACHE / "ocr" / f"{key}.txt"
    if not cached.exists():
        raise ValueError(f"Missing cached OCR for {path.stem}; run the pipeline first")
    return cached.read_text()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=config.CACHE / "results/train.jsonl")
    parser.add_argument("--truth", type=Path, default=config.DATA / "train.csv")
    parser.add_argument("--pdf-dir", type=Path, default=config.DATA / "train")
    parser.add_argument("--output", type=Path, default=config.CACHE / "vat-evaluation/comparison")
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.baseline.read_text().splitlines() if line.strip()]
    truth_rows = pd.read_csv(args.truth, dtype=str, keep_default_na=False).to_dict("records")
    truths = [
        GroundTruth(
            id=r["id"], extraction=json.loads(r["extraction"]), disposition=r["disposition"]
        )
        for r in truth_rows
    ]
    paths = list(args.pdf_dir.rglob("*.pdf"))
    by_id = {p.stem: p for p in paths}
    if len(by_id) != len(paths):
        raise ValueError("Duplicate PDF invoice IDs")
    ids = {r["id"] for r in rows}
    if missing := ids - by_id.keys():
        raise ValueError(f"Missing PDFs: {sorted(missing)}")
    texts = {ident: transcript(by_id[ident]) for ident in sorted(ids)}
    summary, details, candidates = compare(rows, truths, texts)
    summary["inputs"] = {
        "baseline": str(args.baseline),
        "baseline_sha256": hashlib.sha256(args.baseline.read_bytes()).hexdigest(),
        "truth_sha256": hashlib.sha256(args.truth.read_bytes()).hexdigest(),
        "transcripts_sha256": hashlib.sha256(
            json.dumps(texts, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest(),
        "vat_code_sha256": hashlib.sha256(Path(vat.__file__).read_bytes()).hexdigest(),
        "decision_code_sha256": hashlib.sha256(Path(decide.__file__).read_bytes()).hexdigest(),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (args.output / "details.jsonl").write_text(
        "\n".join(json.dumps(d, ensure_ascii=False) for d in details) + "\n"
    )
    pd.DataFrame(
        [
            {"id": p.id, "extraction": p.extraction.model_dump_json(), "disposition": p.disposition}
            for p in candidates
        ]
    ).to_csv(args.output / "candidate.csv", index=False)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
