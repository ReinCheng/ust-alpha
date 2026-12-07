"""Audit dev/val boundary straddling across EQS-1 H1 and all other sleeves.

Never prints or writes desk costs, raw prices, or daily P&L series (aggregates only).
"""

import json
import math
import os
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.book.build import build_book, calendar_windows
from ustalpha.book.ledger import ADMISSION_WINDOWS
from ustalpha.combo.panel import cme_sessions

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("USTALPHA_DATA_DIR", str(REPO_ROOT / "data")))
BOOK_DIR = DATA_DIR / "book" / "v1"
SIGNALS = REPO_ROOT / "research" / "signals"
HOLDOUTS = tomllib.loads((REPO_ROOT / "configs/holdouts.toml").read_text())


def check_eqs1_boundary() -> None:
    """Check EQS-1 H1 book.csv dev/val straddling and true-window ex-best-5."""
    print("=== 1. EQS-1 H1 DEV/VAL BOUNDARY AUDIT ===")
    eqs = pd.read_csv(SIGNALS / "EQS-1/claude/book.csv")
    _, dev_b = (date.fromisoformat(x) for x in HOLDOUTS["eqs1"]["development"])
    val_a, val_b = (date.fromisoformat(x) for x in HOLDOUTS["eqs1"]["validation"])
    eqs["month_end"] = pd.PeriodIndex(eqs["month"], freq="M").to_timestamp(how="end").date

    dev_in_val = eqs.loc[eqs["window"].eq("development") & (eqs["month_end"] >= val_a)]
    val_after_val = eqs.loc[eqs["window"].eq("validation") & (eqs["month_end"] > val_b)]
    print(
        f"EQS-1 dev rows with month_end >= 2019-01-01: {len(dev_in_val)} "
        f"(months: {dev_in_val['month'].tolist()}, nonzero={(dev_in_val['net'] != 0).sum()})"
    )
    print(
        f"EQS-1 val rows with month_end > 2022-09-30: {len(val_after_val)} "
        f"(months: {val_after_val['month'].tolist()}, nonzero={(val_after_val['net'] != 0).sum()})"
    )
    print(
        f"  Sum of dev rows exiting in 2019 (reassigned to val): "
        f"{dev_in_val['net'].sum():+.6f} bp across {len(dev_in_val)} months"
    )
    print(
        f"  Sum of val rows exiting after 2022-09-30: "
        f"{val_after_val['net'].sum():+.6f} bp across {len(val_after_val)} months"
    )

    sessions = cme_sessions()
    val_970 = sessions[(sessions >= val_a) & (sessions <= val_b)]
    val_full = sessions[(sessions >= val_a) & (sessions <= date(2022, 12, 31))]
    val_only = eqs.loc[eqs["window"].eq("validation") & (eqs["net"] != 0)].copy()
    print(f"  EQS-1 true val nonzero months: {len(val_only)}, sum={val_only['net'].sum():+.6f} bp")
    for label, n_sess in (
        ("970 sessions (to 2022-09-30)", len(val_970)),
        ("1034 sessions (to 2022-12-30)", len(val_full)),
    ):
        arr = np.zeros(n_sess, dtype=float)
        vals = val_only["net"].to_numpy(dtype=float)
        arr[: len(vals)] = vals
        ex5 = float(np.sort(arr)[:-5].mean())
        print(f"  TRUE val ({label}): mean={arr.mean():+.6f}, ex5={ex5:+.6f} (PASS={ex5 > 0})")

    dev_only = eqs.loc[eqs["window"].eq("development") & (eqs["net"] != 0)].copy()
    dev_sess = sessions[(sessions >= date(2010, 8, 31)) & (sessions <= dev_b)]
    arr_d = np.zeros(len(dev_sess), dtype=float)
    arr_d[: len(dev_only)] = dev_only["net"].to_numpy(dtype=float)
    print(
        f"  TRUE dev (sum={dev_only['net'].sum():+.6f}, n_nonzero={len(dev_only)}): "
        f"mean={arr_d.mean():+.6f}, ex5={np.sort(arr_d)[:-5].mean():+.6f}"
    )
    overlap = set(eqs.loc[eqs["window"].eq("development"), "month"]) & set(
        eqs.loc[eqs["window"].eq("validation"), "month"]
    )
    print(f"  EQS-1 overlapping months in both dev and val: {sorted(overlap)}")


def check_all_trade_count_diffs(ledger: dict[str, Any]) -> None:
    """Compare reconciliation study trade counts/sums vs daily stream counts/sums."""
    print("\n=== 2. ALL 51 SLEEVES: REPLAY TRADE COUNT VS DAILY STREAM TRADE COUNT ===")
    for row in ledger["sleeves"]:
        name = row["sleeve"]
        rec = row["reconciliation"].get("per-trade net vs decision.json", {})
        rpt = rec.get("replay_per_trade", {})
        if not rpt:
            continue
        for w in ADMISSION_WINDOWS:
            if w not in rpt:
                continue
            r_mean, r_n = rpt[w]
            d_st = row["stats"][w]
            d_n = d_st["trades"]
            d_sum = d_st["mean_bp"] * d_st["sessions"]
            r_sum = r_mean * r_n if r_mean is not None else math.nan
            if d_n != r_n or (math.isfinite(r_sum) and abs(d_sum - r_sum) > 0.05):
                print(
                    f"  DIFF {name:14s} [{w:11s}]: study={r_n} ({r_sum:+.3f}) vs "
                    f"daily={d_n} ({d_sum:+.3f}), diff={d_sum - r_sum:+.3f}"
                )


def check_ops_holdout_and_eqs_cf(streams: pd.DataFrame) -> None:
    """Print OPS-1 holdout rule aggregates and EQS-1 3-sleeve counterfactual."""
    print("\n=== 3. OPS-1 HOLDOUT RULES AGGREGATE ===")
    ops_ho = json.loads((SIGNALS / "OPS-1/holdout/results.json").read_text())
    for k, v in ops_ho["rules"].items():
        print(f"  OPS-1 holdout rule {k}: keys={list(v.keys())}")
        if "summary" in v:
            print(f"    summary={v['summary']}")
        elif isinstance(v, dict):
            scalars = {sk: sv for sk, sv in v.items() if not isinstance(sv, (dict, list))}
            print(f"    scalars={scalars}")

    print("\n=== 4. COUNTERFACTUAL: IF EQS-1 H1 WERE ADMITTED (3-SLEEVE BOOK) ===")
    adm = streams.loc[streams["window"].isin(ADMISSION_WINDOWS)]
    net_w = adm.pivot_table(
        index="session_date", columns="sleeve", values="net_bp", aggfunc="first"
    )
    bw = calendar_windows(date(2010, 6, 7), date(2019, 1, 1), date(2022, 12, 31))
    three = ["EOM-1 ZF", "OPS-1 H1", "EQS-1 H1"]
    sd3 = pd.Series({n: float(net_w[n].dropna().std(ddof=1)) for n in three})
    b3 = build_book(net_w[three], sd3, bw)
    print(f"  3-sleeve weights: {b3.weights.weights.round(4).to_dict()}, shrink={b3.shrinkage:.4f}")
    for wn in ADMISSION_WINDOWS:
        st = b3.stats[wn]
        print(
            f"  [{wn}] sess={st.sessions}, mean={st.mean_bp:.5f}, "
            f"sd={st.sd_bp:.4f}, SR={st.sharpe:.4f}, nw_t={st.nw_t:.4f}"
        )


def main() -> None:
    """Run all boundary-straddling and counterfactual checks."""
    ledger = json.loads((REPO_ROOT / "research/book/ledger.json").read_text())
    streams = pd.read_parquet(BOOK_DIR / "daily_streams.parquet")
    streams = streams.assign(session_date=pd.to_datetime(streams["session_date"]).dt.date)
    check_eqs1_boundary()
    check_all_trade_count_diffs(ledger)
    check_ops_holdout_and_eqs_cf(streams)


if __name__ == "__main__":
    main()
