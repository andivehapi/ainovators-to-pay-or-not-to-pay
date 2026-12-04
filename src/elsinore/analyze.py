"""Which checks predict not_pay on train? Prints, per check, how often it failed for pay vs not_pay invoices.

uv run python -m elsinore.analyze
"""

import json

import pandas as pd

from . import config


def main():
    truth = (
        pd.read_csv(config.DATA / "train.csv", dtype=str).set_index("id")["disposition"]
        if (config.DATA / "train.csv").exists()
        else None
    )
    rows = [
        json.loads(line)
        for line in (config.CACHE / "results" / "train.jsonl").read_text().splitlines()
        if line
    ]
    table = pd.DataFrame(
        [
            {
                "id": r["id"],
                "kind": r.get("kind"),
                **(r.get("checks") or {}),
                "predicted": r["disposition"],
            }
            for r in rows
        ]
    ).set_index("id")
    if truth is not None:
        table["truth"] = truth.reindex(table.index)
        for column in [c for c in table.columns if c not in ("kind", "predicted", "truth")]:
            print(f"\n{column}")
            print(pd.crosstab(table[column].astype(str), table["truth"]))
        print("\nscan/photo vs text:")
        print(pd.crosstab(table["kind"], table["truth"]))
        wrong = table[table["predicted"] != table["truth"]]
        print(f"\nwrong decisions: {len(wrong)} of {len(table)}")


if __name__ == "__main__":
    main()
