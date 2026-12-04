"""Decision research on the TRUE extractions of train.csv: which checks explain not_pay?

    uv run python -m elsinore.rules_lab
Shows, per check value, how many pay / not_pay invoices have it. No model calls.
"""

import pandas as pd

from utils.models import InvoiceExtraction

from . import checks, config


def table():
    train = pd.read_csv(config.DATA / "train.csv", dtype=str)
    rows = []
    for _, row in train.iterrows():
        x = InvoiceExtraction.model_validate_json(row["extraction"])
        rows.append({"id": row["id"], "truth": row["disposition"], **checks.run_all(x)})
    return pd.DataFrame(rows).set_index("id")


def main():
    t = table()
    pd.set_option("display.width", 160)
    for column in [
        "iban_valid",
        "uid_valid",
        "vendor_known",
        "blacklisted",
        "dates_ok",
        "totals_ok",
        "iban_matches",
        "name_matches",
        "address_matches",
        "already_paid",
        "currency_matches_history",
    ]:
        if column in t:
            print(f"\n{column}\n", pd.crosstab(t[column].astype(str), t["truth"]))
    print(
        "\nVAT rates (total/subtotal - 1):\n",
        pd.crosstab(t["vat_rate"].round(3).astype(str), t["truth"])
        .sort_values("pay", ascending=False)
        .head(15),
    )
    print(
        "\nname similarity buckets:\n",
        pd.crosstab(pd.cut(t["name_similarity"], [0, 0.8, 0.9, 0.95, 0.999, 1.0]), t["truth"]),
    )
    print(
        "\ntotal vs vendor history:\n",
        pd.crosstab(pd.cut(t["total_vs_history"], [0, 0.5, 0.8, 1.25, 2, 5, 1e9]), t["truth"]),
    )
    t.to_csv(config.CACHE / "rules_lab.csv")


if __name__ == "__main__":
    config.CACHE.mkdir(exist_ok=True)
    main()
