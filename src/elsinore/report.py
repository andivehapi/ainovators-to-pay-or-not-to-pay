"""Evaluate a saved training export with the official scorer and field-level diagnostics."""

import argparse
import json
from collections import Counter

import pandas as pd

from utils.metric import Scorer, SubmissionReader

from . import config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("predictions", nargs="?", default=config.ROOT / "train_submission.csv")
    args = parser.parse_args()
    predictions = SubmissionReader.read_predictions(pd.read_csv(args.predictions, dtype=str))
    refs = SubmissionReader.read_ground_truths(pd.read_csv(config.DATA / "train.csv", dtype=str))
    score = Scorer.run(refs, predictions, only_submitted=True)
    refs = {r.id: r for r in refs}
    fields, missed, wrong = Counter(), Counter(), Counter()
    decision_errors = 0
    for row in predictions:
        truth = refs[row.id]
        decision_errors += row.disposition != truth.disposition
        metrics = Scorer.score_extraction(truth.extraction, row.extraction)
        for field, acc in metrics.field_scores.items():
            fields[field.value] += acc
            if acc < 1:
                value = row.extraction
                for part in field.value.split("."):
                    value = getattr(value, part, None)
                if value is None:
                    missed[field.value] += 1
                else:
                    wrong[field.value] += 1
    print(
        json.dumps(
            {
                **score.model_dump(),
                "decision_errors": decision_errors,
                "field_accuracy": {k: round(v / len(predictions), 4) for k, v in fields.items()},
                "missing_fields": dict(missed),
                "incorrect_or_partial_fields": dict(wrong),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
