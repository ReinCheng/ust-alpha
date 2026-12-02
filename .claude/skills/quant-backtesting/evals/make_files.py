#!/usr/bin/env python3
"""Generate deterministic, synthetic CSV inputs for each skill eval."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent


def _bars(open_px: Sequence[float], close_px: Sequence[float], *, freq: str = "s") -> pd.DataFrame:
    starts = pd.date_range("2000-01-01", periods=len(open_px), freq=freq, tz="UTC")
    return pd.DataFrame(
        {
            "bar_start": starts,
            "bar_end": starts + pd.Timedelta(f"1{freq}"),
            "segment": "s",
            "open_px": open_px,
            "close_px": close_px,
        }
    )


def _decisions(bars: pd.DataFrame, rows: list[int], sizes: list[int]) -> pd.DataFrame:
    subset = bars.iloc[rows]
    return pd.DataFrame(
        {
            "decision_ts": subset["bar_start"],
            "available_at": subset["bar_start"],
            "segment": subset["segment"],
            "target_units": sizes,
        }
    )


def _next_open_timing(directory: Path) -> None:
    bars = _bars([100, 110, 120, 105, 108, 105, 107], [105, 115, 121, 106, 110, 104, 108])
    starts = bars["bar_start"]
    orders = _decisions(bars, [1, 3, 5], [2, 0, 9])
    orders["deadline_ts"] = pd.Series({3: starts.iloc[5], 5: starts.iloc[6]})
    bars.to_csv(directory / "bars.csv", index=False)
    orders.to_csv(directory / "decisions.csv", index=False)


def _roll_and_carry(directory: Path) -> None:
    futures = _bars([100, 101, 102, 140, 141, 139], [100, 103, 103, 140, 140, 140]).assign(
        segment=["old"] * 3 + ["new"] * 3,
        contract=["A"] * 3 + ["B"] * 3,
        dv01_quote_per_unit=[40, 40, 45, 60, 60, 60],
    )
    bond = _bars([100] * 4, [100] * 4, freq="D").assign(
        accrued_open_px=[0.6, 0.7, 0.0, 0.1],
        accrued_close_px=[0.7, 0.8, 0.1, 0.2],
        cash_flow_quote_per_unit=[0, 0, 1, 0],
        fx_to_base=[1.1, 1.2, 1.25, 1.3],
    )
    futures.to_csv(directory / "futures_bars.csv", index=False)
    _decisions(futures, [1, 2, 4, 5], [2, 0, -1, 0]).to_csv(
        directory / "futures_decisions.csv", index=False
    )
    bond.to_csv(directory / "bond_bars.csv", index=False)
    _decisions(bond, [1, 3], [10, 0]).to_csv(directory / "bond_decisions.csv", index=False)


def _refit_and_fill(directory: Path) -> None:
    bars = _bars([100] * 7 + [102, 103, 105], [100] * 6 + [102, 102, 103, 105], freq="min")
    bars = bars.assign(
        low_px=[99] * 4 + [98, 99, 99, 101, 102, 104],
        high_px=[101] * 6 + [102, 103, 104, 106],
        vwap_px=[100] * 6 + [101, 102, 103, 105],
        volume_units=[40] * 8 + [8, 40],
    )
    times = bars["bar_start"]
    rows = pd.DataFrame(
        {
            "decision_ts": times,
            "available_at": times,
            "label_ready_at": [times.iloc[i] for i in (2, 4, 5, 6, 7, 8, 9)] + [pd.NaT] * 3,
            "label": [2, 4, 6, 8, 10, 12, 14] + [None] * 3,
        }
    )
    bars.to_csv(directory / "bars.csv", index=False)
    rows.to_csv(directory / "training.csv", index=False)


def main(argv: Sequence[str] | None = None) -> int:
    """Write each input set under its case's ignored files directory."""
    cases: dict[str, Callable[[Path], None]] = {
        "next-open-timing": _next_open_timing,
        "roll-and-carry": _roll_and_carry,
        "refit-and-fill": _refit_and_fill,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=cases, help="generate only the selected case")
    parser.add_argument("--out", type=Path, default=HERE, help="root for case/files directories")
    args = parser.parse_args(argv)
    for name in [args.case] if args.case else cases:
        directory = args.out / name / "files"
        directory.mkdir(parents=True, exist_ok=True)
        cases[name](directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
