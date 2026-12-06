"""Concentration checks on the public pair rows."""

import json
from collections import defaultdict
from pathlib import Path

import study

results = json.loads((Path(__file__).resolve().parent / "results.json").read_text(encoding="utf-8"))
pairs = results["pairs"]


def mean(rows: list[dict[str, object]]) -> float:
    return sum(float(row["net_bp"]) for row in rows) / len(rows)


def daily_t(rows: list[dict[str, object]], days: list[str]) -> float:
    totals = dict.fromkeys(days, 0.0)
    for row in rows:
        totals[str(row["day"])] += float(row["net_bp"])
    values = study.np.array([totals[day] for day in days], dtype=float)
    return float(study.nw_t(values))


val_days = sorted({str(p["day"]) for p in pairs if p["window"] == "validation"})
# Eligible days include zeros. Use the recorded validation day count via the year blocks.
# Rebuild operation days from the by_year rows, which list every eligible day-year.
# Zeros are not in the pair file. The leave-one-year t in results already uses them.
val = [p for p in pairs if p["window"] == "validation"]
dev = [p for p in pairs if p["window"] == "development"]
val_ex_2021 = [p for p in val if not str(p["day"]).startswith("2021")]
dev_ex_ub = [p for p in dev if p["future"] != "UB"]
print("val ex 2021", len(val_ex_2021), mean(val_ex_2021))
print("dev ex UB", len(dev_ex_ub), mean(dev_ex_ub))
print("val ZF", mean([p for p in val if p["future"] == "ZF"]))
print("dev UB ZB", len([p for p in dev if p["future"] == "UB" and p["hedge"] == "ZB"]))
# Pair-level t is not the decision t. Report the pair means only.
dev_by_day: dict[str, float] = defaultdict(float)
for row in dev_ex_ub:
    dev_by_day[str(row["day"])] += float(row["net_bp"])
print("dev ex UB pair-days", len(dev_by_day))
