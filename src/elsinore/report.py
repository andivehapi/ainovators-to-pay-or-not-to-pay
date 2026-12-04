"""Per-field accuracy, by invoice kind, and the decision errors of the last train run.

    uv run python -m elsinore.report
Reads cache/results/train.jsonl (written by `elsinore.run --split train`) and data/train.csv.
"""

import json
from collections import defaultdict

import pandas as pd

from utils.metric import Scorer
from utils.models import InvoiceExtraction

from . import config


def main():
    truth = pd.read_csv(config.DATA / "train.csv", dtype=str).set_index("id")
    rows = [
        json.loads(line)
        for line in (config.CACHE / "results" / "train.jsonl").read_text().splitlines()
        if line
    ]
    fields, kinds, errors = defaultdict(list), defaultdict(list), []
    for r in rows:
        true_x = InvoiceExtraction.model_validate_json(truth.loc[r["id"], "extraction"])
        score = Scorer.score_extraction(true_x, InvoiceExtraction.model_validate(r["extraction"]))
        for field, value in score.field_scores.items():
            fields[field.value].append(value)
        right = r["disposition"] == truth.loc[r["id"], "disposition"]
        kinds[(r.get("kind"), bool(r.get("qr")))].append((score.weighted_mean, right))
        if not right:
            errors.append(
                (
                    r["id"],
                    truth.loc[r["id"], "disposition"],
                    r["disposition"],
                    ",".join(r.get("reasons") or []),
                )
            )
    print("field accuracy (worst first):")
    for name, values in sorted(fields.items(), key=lambda kv: sum(kv[1]) / len(kv[1])):
        print(f"  {name:18s} {sum(values) / len(values):.2f}")
    print("\nby kind (kind, has QR): n, extraction, decisions right")
    for key, values in sorted(kinds.items(), key=str):
        print(
            f"  {key}: n={len(values)} extraction={sum(v for v, _ in values) / len(values):.3f} right={sum(r for _, r in values)}/{len(values)}"
        )
    print(f"\ndecision errors: {len(errors)}")
    for e in errors:
        print("  ", *e)


if __name__ == "__main__":
    main()
