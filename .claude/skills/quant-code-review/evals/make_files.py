#!/usr/bin/env python3
"""Generate deterministic synthetic sources and tables for the three review evals."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path
from textwrap import dedent

HERE = Path(__file__).resolve().parent

CASES = {
    "feature-clock": {
        "signals.py": '''
            """Signal and outcome functions for a one-second research pipeline."""

            import pandas as pd


            def build_features(bars: pd.DataFrame) -> pd.DataFrame:
                """Compute the smoothed price at each signal bar."""
                smooth = bars["close"].rolling(3, min_periods=1, center=True).mean()
                return bars.assign(signal=smooth)


            def build_target(bars: pd.DataFrame) -> pd.Series:
                """Compute the next-close price change for offline scoring."""
                return bars["close"].shift(-1) - bars["close"]


            def decision_inputs(bars: pd.DataFrame, releases: pd.DataFrame) -> pd.DataFrame:
                """Combine completed signal bars and macro releases."""
                features = build_features(bars)
                requests = features.assign(
                    decision_at=features["bar_start"] + pd.Timedelta(seconds=1)
                )
                return pd.merge_asof(
                    requests.sort_values("decision_at"),
                    releases.sort_values("available_at"),
                    left_on="decision_at",
                    right_on="available_at",
                    direction="nearest",
                )


            def choose_exit(bars: pd.DataFrame, deadline: pd.Timestamp) -> float:
                """Use a completed close by the deadline."""
                return float(bars.loc[bars["bar_start"] <= deadline, "close"].iloc[-1])
        ''',
        "bars.csv": """
            bar_start,close
            2030-01-02T00:00:00Z,100
            2030-01-02T00:00:01Z,101
            2030-01-02T00:00:02Z,102
            2030-01-02T00:00:03Z,103
            2030-01-02T00:00:04Z,400
            2030-01-02T00:00:05Z,104
        """,
        "releases.csv": """
            observed_at,available_at,value
            2029-12-31T00:00:00Z,2030-01-02T00:00:00Z,1
            2030-01-01T00:00:00Z,2030-01-02T00:00:04Z,9
        """,
    },
    "universe-and-scale": {
        "portfolio.py": '''
            """Universe selection and position scaling for an equity study."""

            import pandas as pd


            def research_sample(outcomes: pd.DataFrame, current_members: list[str]) -> pd.DataFrame:
                """Select the rows used in the backtest."""
                return outcomes.loc[outcomes["asset_id"].isin(current_members)].copy()


            def center(signal: pd.Series) -> pd.Series:
                """Demean the daily raw score before sizing."""
                return signal - signal.mean()


            def size(signal: pd.Series, volatility: pd.Series) -> pd.Series:
                """Scale the daily score by forecast volatility."""
                return signal.fillna(0).div(volatility)
        ''',
        "membership.csv": """
            known_at,effective_on,asset_id,is_member
            2030-01-01T18:00:00Z,2030-01-02,A,true
            2030-01-01T18:00:00Z,2030-01-02,B,true
            2030-01-02T20:15:00Z,2030-01-03,A,false
            2030-01-02T20:15:00Z,2030-01-03,C,true
        """,
        "current_members.csv": """
            asset_id
            B
            C
        """,
        "outcomes.csv": """
            decision_at,asset_id,realized_return_decimal,is_terminal
            2030-01-02T14:30:00Z,A,-0.50,true
            2030-01-02T14:30:00Z,B,0.10,false
            2030-01-03T14:30:00Z,B,0.02,false
            2030-01-03T14:30:00Z,C,0.04,false
        """,
        "scores.csv": """
            decision_at,signal,volatility
            2030-01-02T14:30:00Z,1,0
            2030-01-03T14:30:00Z,,2
            2030-01-04T14:30:00Z,3,2
        """,
    },
    "futures-ledger": {
        "book.py": '''
            """Futures P&L estimates and run diagnostics."""

            import numpy as np
            import pandas as pd


            def projected_pnl(
                contracts: int, dv01_usd_per_bp: float, yield_move_pct: float
            ) -> float:
                """Estimate USD P&L from a yield change in percentage points."""
                return contracts * dv01_usd_per_bp * yield_move_pct


            def mapped_pnl(marks: pd.DataFrame) -> pd.Series:
                """Calculate the book's market P&L from the front series."""
                return marks["continuous_price"].diff() * 1_000


            def bootstrap(values: np.ndarray) -> np.ndarray:
                """Draw a sample of returns for a diagnostic."""
                return np.random.default_rng().choice(values, size=values.size, replace=True)


            def append_marks(chunks: list[pd.DataFrame]) -> pd.DataFrame:
                """Combine the input batches in arrival order."""
                combined = pd.DataFrame()
                for chunk in chunks:
                    combined = pd.concat([combined, chunk], ignore_index=True)
                return combined
        ''',
        "roll_tape.csv": """
            event,contract_id,price_points,traded_contracts,position_after_contracts
            start_mark,OLD,100.00,0,2
            roll_out,OLD,100.25,-2,0
            roll_in,NEW,104.00,2,2
            end_mark,NEW,104.125,0,2
        """,
        "mapped_marks.csv": """
            event,continuous_price
            start_mark,100.00
            roll_in,104.00
            end_mark,104.125
        """,
        "yield_move.csv": """
            contracts,dv01_usd_per_bp_per_contract,start_yield_pct,end_yield_pct
            2,40,4.00,4.01
        """,
    },
}


def main(argv: Sequence[str] | None = None) -> int:
    """Write the selected cases' files directories in UTF-8 with LF line endings."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE, help="parent of the case directories")
    parser.add_argument("--case", choices=tuple(CASES), help="generate only this case")
    args = parser.parse_args(argv)

    selected_cases = (args.case,) if args.case else CASES
    for case in selected_cases:
        directory = args.out / case / "files"
        directory.mkdir(parents=True, exist_ok=True)
        for filename, content in CASES[case].items():
            (directory / filename).write_text(
                dedent(content).lstrip("\n"), encoding="utf-8", newline="\n"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
