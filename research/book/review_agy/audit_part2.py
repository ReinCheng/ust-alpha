"""Part 2 audit checks: signal completeness, EQS-1 coverage, and Book v1 concentration.

Never prints or writes desk costs, raw prices, or daily P&L series (aggregates only).
"""

import json
import os
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.book.ledger import DEVELOPMENT, VALIDATION

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("USTALPHA_DATA_DIR", str(REPO_ROOT / "data")))
BOOK_DIR = DATA_DIR / "book" / "v1"
SIGNALS = REPO_ROOT / "research" / "signals"


def check_completeness(ledger: dict[str, Any]) -> None:
    """Check every signal in registry.toml + in_study.toml is built or skipped."""
    print("=== 1. SIGNAL COVERAGE COMPLETENESS ===")
    reg = tomllib.loads((SIGNALS / "registry.toml").read_text())["signal"]
    inst = tomllib.loads((SIGNALS / "in_study.toml").read_text())["study"]
    all_declared = {r["id"] for r in reg} | {s["id"] for s in inst}
    accounted = {r["signal"] for r in ledger["sleeves"]} | {k["signal"] for k in ledger["skipped"]}
    print(f"Declared in registry+in_study: {len(all_declared)}")
    print(f"Accounted in built+skipped:    {len(accounted)}")
    print(f"Declared but NEITHER built NOR skipped: {sorted(all_declared - accounted)}")
    dirs = sorted(
        p.name
        for p in SIGNALS.iterdir()
        if p.is_dir() and p.name != "L0" and not p.name.startswith(".")
    )
    print(f"Signal dirs not in built+skipped: {sorted(set(dirs) - accounted)}")


def check_eqs1_and_ops_holdout(streams: pd.DataFrame) -> None:
    """Inspect EQS-1 H1 stream dates and OPS-1 holdout aggregate stats."""
    print("\n=== 2. EQS-1 H1 WINDOW/SNAPPING CHECK ===")
    eqs_csv = pd.read_csv(SIGNALS / "EQS-1/claude/book.csv")
    print(f"EQS-1 book.csv windows: {eqs_csv['window'].value_counts().to_dict()}")
    for w in (DEVELOPMENT, VALIDATION):
        sub = eqs_csv.loc[eqs_csv["window"].eq(w)]
        nz = int((sub["net"] != 0).sum())
        lo, hi = sub["month"].min(), sub["month"].max()
        print(f"  EQS-1 [{w}] months: {lo}..{hi} (n={len(sub)}, {nz=})")
    eqs_st = streams.loc[streams["sleeve"].eq("EQS-1 H1")].set_index("session_date").sort_index()
    for w in (DEVELOPMENT, VALIDATION):
        sub = eqs_st.loc[eqs_st["window"].eq(w)]
        exits = sub.loc[sub["n_trades"] > 0, "net_bp"]
        ex5 = float(np.sort(sub["net_bp"].to_numpy())[:-5].mean())
        print(
            f"  EQS-1 daily [{w}] {sub.index.min()}..{sub.index.max()} "
            f"(sess={len(sub)}, tr={int(sub['n_trades'].sum())}, "
            f"exit_days={len(exits)}, ex5={ex5:.6f})"
        )

    print("\n=== 3. OPS-1 HOLDOUT AGGREGATES (NO COST OR DAILY SERIES) ===")
    ops_ho = json.loads((SIGNALS / "OPS-1/holdout/results.json").read_text())
    st = ops_ho["rules"]["H1"]["stats"]
    print(
        f"  OPS-1 H1 holdout: pairs={st['pairs']}, eligible_days={st['eligible_days']}, "
        f"net_bp_per_pair={st['net_bp_per_pair_desk']:.4f}, "
        f"nw_t_daily={st['nw_t_daily_desk']:.4f}, SR={st['sharpe_annual_desk']:.4f}"
    )


def check_book_concentration() -> None:
    """Report Book v1 ex-best-5 and calendar-year concentration in dev and val."""
    print("\n=== 4. BOOK V1 CONCENTRATION (EX-BEST-5 & YEAR SHARE) ===")
    book_pq = pd.read_parquet(BOOK_DIR / "book_daily.parquet")
    b_idx = pd.Index(pd.to_datetime(pd.Series(book_pq.index)).dt.date)
    b_ser = pd.Series(book_pq["book_net_bp"].to_numpy(dtype=float), index=b_idx)
    for label, mask in (
        ("dev", b_ser.index <= date(2018, 12, 31)),
        ("val", b_ser.index >= date(2019, 1, 1)),
    ):
        sub = b_ser.loc[mask]
        ex5 = np.sort(sub.to_numpy())[:-5]
        by_yr = sub.groupby([d.year for d in sub.index]).sum()
        top_yr = int(by_yr.idxmax())
        top_sh = float(by_yr.max() / by_yr.sum())
        print(
            f"  Book [{label}] mean={sub.mean():.6f}, ex5={ex5.mean():.6f}, "
            f"top_year={top_yr} ({top_sh:.1%}), "
            f"worst_year={int(by_yr.idxmin())} ({by_yr.min():+.2f} bp)"
        )
        print("    by year (sum bp):", {int(k): round(float(v), 2) for k, v in by_yr.items()})


def main() -> None:
    """Run part-2 audit checks."""
    ledger = json.loads((REPO_ROOT / "research/book/ledger.json").read_text())
    streams = pd.read_parquet(BOOK_DIR / "daily_streams.parquet")
    streams = streams.assign(session_date=pd.to_datetime(streams["session_date"]).dt.date)
    check_completeness(ledger)
    check_eqs1_and_ops_holdout(streams)
    check_book_concentration()


if __name__ == "__main__":
    main()
