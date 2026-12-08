"""Bounded basis snapshots, dated outright closes and cash-lane front rolls."""

from collections.abc import Sequence
from datetime import date
from typing import cast

import numpy as np
import pandas as pd

from ustalpha.cashrv.marks import _published_par_curve, _year_parts
from ustalpha.cashrv.windows import NY, check_dates, resolve_range
from ustalpha.config import DATA_DIR
from ustalpha.data import basis, cash
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.engine import LegMarks
from ustalpha.screen.marks import held_contract_returns

_BASIS_COLUMNS = [
    "root",
    "session_date",
    "symbol",
    "contract_month",
    "contract_position",
    "futures_mark_at",
    "available_at",
    "cusip",
    "maturity",
    "conversion_factor",
    "last_delivery_date",
    "gross_basis_pts",
    "implied_repo_bp",
    "ctd_cusip",
    "futures_dv01_usd",
    "n_deliverables",
    "n_implied_repo",
]
_MASTER_COLUMNS = [
    "cusip",
    "security_type",
    "term_years",
    "coupon_pct",
    "issue_date",
    "dated_date",
    "first_coupon_date",
    "maturity",
    "call_date",
]
_CLOSES = """
WITH bars AS (
    SELECT root, session_date, instrument_id, symbol, ts_event, close,
           CAST(timezone('America/New_York', ts_event) AS TIME) AS ny_time
    FROM read_parquet($paths, hive_partitioning = true)
    WHERE session_date BETWEEN $lo AND $hi AND close > 0 AND isfinite(close)
      AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
      AND regexp_full_match(symbol, root || '[HMUZ][0-9]')
)
SELECT root, session_date, instrument_id, symbol, snapshot, close AS mark_px,
       ts_event + INTERVAL 1 MINUTE AS mark_at
FROM bars CROSS JOIN (VALUES ('afternoon'), ('reference')) AS clock(snapshot)
WHERE (snapshot = 'afternoon' AND ny_time BETWEEN TIME '14:59:00' AND TIME '15:29:00')
   OR (snapshot = 'reference' AND root = 'ZN'
       AND ny_time BETWEEN TIME '14:00:00' AND TIME '14:59:00')
QUALIFY row_number() OVER (PARTITION BY session_date, symbol, snapshot
                           ORDER BY ts_event DESC, instrument_id) = 1
ORDER BY session_date, symbol, snapshot
"""


def read_survey_basis(*, sample: str) -> pd.DataFrame:
    """Read bounded survey rows, with implied repo in annual bp and DV01 in USD per yield bp."""
    lo, hi = resolve_range(sample)
    rows = pd.concat(
        [
            pd.read_parquet(
                basis.BASIS_PATH / f"year={year}" / "part.parquet",
                columns=_BASIS_COLUMNS,
                filters=[
                    ("snapshot", "=", "survey"),
                    ("session_date", ">=", pd.Timestamp(lo)),
                    ("session_date", "<=", pd.Timestamp(hi)),
                ],
            )
            for year in range(lo.year, hi.year + 1)
        ],
        ignore_index=True,
    )
    check_dates(pd.DatetimeIndex(rows["session_date"]).date, sample)
    if rows.empty or rows.duplicated(["session_date", "root", "contract_month", "cusip"]).any():
        msg = "Basis survey needs unique dated contract and CUSIP rows"
        raise ValueError(msg)
    return rows


def read_delivery_state(*, sample: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read static coupon terms and auction records dated no later than sample end."""
    lo, hi = resolve_range(sample)
    securities = pd.read_parquet(
        cash.SECURITIES_DIR / "securities.parquet",
        columns=_MASTER_COLUMNS,
        filters=[
            ("security_type", "in", ["note", "bond"]),
            ("maturity", ">", pd.Timestamp(lo)),
            ("issue_date", "<=", pd.Timestamp(hi)),
        ],
    )
    auctions = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip",
            "auction_date",
            "issue_date",
            "announcement_date",
            "security_type",
            "security_term",
            "reopening",
            "cash_management_bill",
            "term_years",
            "results_at_utc",
        ],
        filters=[
            ("security_type", "in", ["note", "bond"]),
            ("auction_date", "<=", pd.Timestamp(hi)),
        ],
    )
    return securities, auctions


def read_outright_closes(*, sample: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read dated futures closes in points and prior-volume front symbols, by UTC bar end."""
    lo, hi = resolve_range(sample)
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    paths = [path for root in basis.ROOTS for path in _year_parts(norm / f"root={root}", lo, hi)]
    with connect_utc() as con:
        closes = utc_frame(con.execute(_CLOSES, {"lo": lo, "hi": hi, "paths": paths}).df())
        fronts = utc_frame(
            con.execute(
                """
                SELECT root, session_date, front_symbol AS symbol, front_id AS instrument_id
                FROM read_parquet($path)
                WHERE session_date BETWEEN $lo AND $hi AND root = ANY($roots)
                  AND front_symbol IS NOT NULL AND front_id IS NOT NULL
                ORDER BY session_date, root
                """,
                {
                    "path": str(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"),
                    "lo": lo,
                    "hi": hi,
                    "roots": list(basis.ROOTS),
                },
            ).df()
        )
    if closes.empty or fronts.empty or fronts.duplicated(["root", "session_date"]).any():
        msg = "Outright marks and unique front symbols are required"
        raise ValueError(msg)
    return closes, fronts


def dated_paths(closes: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Afternoon marks of each dated contract, with no front-roll substitutions."""
    return {
        str(symbol): group.set_index("session_date")
        .sort_index()
        .assign(prev_px=lambda f: f["mark_px"].shift(), roll_out=False)
        for symbol, group in closes.loc[closes["snapshot"].eq("afternoon")].groupby("symbol")
    }


def rolled_front_paths(
    closes: pd.DataFrame,
    fronts: pd.DataFrame,
    risk: pd.DataFrame,
    full_days: Sequence[date],
    roots: Sequence[str],
) -> dict[str, pd.DataFrame]:
    """Daily front marks with both closes on switch days, using the old price for the interval."""
    priced = closes.loc[closes["snapshot"].eq("afternoon")].set_index(["session_date", "symbol"])
    paths = {}
    for root in roots:
        schedule = fronts.loc[
            fronts["root"].eq(root) & fronts["session_date"].isin(full_days)
        ].set_index(["session_date", "symbol"])
        current = schedule.join(priced[["mark_px", "mark_at"]], validate="one_to_one").dropna(
            subset=["mark_px"]
        )
        current = current.reset_index().set_index("session_date").sort_index()
        prev_symbol = current["symbol"].shift()
        roll = prev_symbol.notna() & prev_symbol.ne(current["symbol"])
        old_key = pd.MultiIndex.from_arrays([current.index, prev_symbol])
        old = priced.reindex(old_key).set_axis(current.index)
        daily_risk = risk.xs(root, level="root").reindex(current.index)
        ct_dv01 = daily_risk["dv01_bp"].where(daily_risk["symbol"].eq(current["symbol"]))
        paths[root] = current.assign(
            prev_px=current["mark_px"].shift(),
            roll_out=roll,
            next_px=current["mark_px"].where(roll),
            next_mark_at=current["mark_at"].where(roll),
            mark_px=current["mark_px"].where(~roll, old["mark_px"]),
            mark_at=current["mark_at"].where(~roll, old["mark_at"]),
            dv01_bp=ct_dv01,
        )
    return paths


def reference_marks(
    closes: pd.DataFrame, fronts: pd.DataFrame, cost_bp: float, *, sample: str
) -> LegMarks:
    """Build the bounded ZN 15:00 reference input for the futures harness's EOM-1 proxy."""
    lo, hi = resolve_range(sample)
    ref = closes.loc[closes["snapshot"].eq("reference")]
    front = fronts.loc[fronts["root"].eq("ZN")].merge(
        ref, on=["root", "session_date", "symbol", "instrument_id"], validate="one_to_one"
    )
    days = tuple(cast("Sequence[date]", front["session_date"].tolist()))
    check_dates(days, sample)
    other = ref.set_index(["session_date", "instrument_id"])["mark_px"]
    held = held_contract_returns(front, other)
    dv01 = futures_dv01_bp_series("ZN", days, curve=_published_par_curve(lo, hi)).shift()
    bp = 100 * (held["mark_px"] - held["prev_px"]).to_numpy(dtype=float) / dv01.to_numpy()
    clock = pd.DatetimeIndex(front["mark_at"]).tz_convert(NY)
    if (clock.hour > 15).any():
        msg = "EOM-1 proxy requires completed bars by 15:00 New York"
        raise ValueError(msg)
    return LegMarks(
        session_date=days,
        mark_ns=np.asarray(clock.as_unit("ns").asi8, dtype=np.int64),
        long_ret_bp=bp,
        roll_fraction=held["roll_out"].to_numpy(dtype=float),
        order_cost_bp=np.full(len(days), cost_bp),
    )
