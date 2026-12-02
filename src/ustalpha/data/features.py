"""Reduced research features in ``data/features/v1`` (docs/DATA_LAYOUT.md).

``flow_1m/root=<R>/date=<D>/``: per instrument and UTC minute (``minute`` = interval start, by
``ts_recv``), from ``norm/v1/tbbo``:
- ``buy_volume`` / ``sell_volume`` / ``unsigned_volume``: aggressor buy (``side = 'B'``), aggressor
  sell (``'A'``) and no-aggressor (``'N'``, e.g. implied or spread-leg fills) contracts;
- ``n_trades``, ``vwap_px``, ``last_px``, ``first_px``;
- ``mean_spread_px``: average pre-trade bid-ask spread over the minute's trades;
- ``available_at`` = ``minute`` + 1 minute (the row summarises the whole minute).
Prices and spread are in native contract points.
Every aggressor trade is in tbbo, so these are complete signed volumes (the 1-second BBO archive
used before saw only 9-16% of volume).
"""

from __future__ import annotations

from pathlib import Path

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc

DATA = DATA_DIR
NORM = DATA / "norm" / "v1"
FEATURES = DATA / "features" / "v1"

FLOW_SQL = """
SELECT
    instrument_id, any_value(symbol) AS symbol, root,
    time_bucket(INTERVAL 1 MINUTE, ts_recv) AS minute,
    sum(size) FILTER (WHERE side = 'B') AS buy_volume,
    sum(size) FILTER (WHERE side = 'A') AS sell_volume,
    sum(size) FILTER (WHERE side = 'N') AS unsigned_volume,
    count(*) AS n_trades,
    sum(price * size) / nullif(sum(size), 0) AS vwap_px,
    arg_min(price, ts_recv) AS first_px,
    arg_max(price, ts_recv) AS last_px,
    avg(ask_px_00 - bid_px_00) FILTER (WHERE ask_px_00 > bid_px_00) AS mean_spread_px,
    time_bucket(INTERVAL 1 MINUTE, ts_recv) + INTERVAL 1 MINUTE AS available_at,
    strftime(time_bucket(INTERVAL 1 MINUTE, ts_recv), '%Y-%m-%d') AS date
FROM read_parquet(?, hive_partitioning = true, union_by_name = true)
WHERE action = 'T'
GROUP BY instrument_id, root, minute
"""


def build_flow_1m(root: str, norm: Path = NORM, features: Path = FEATURES) -> int:
    """Rebuild ``flow_1m`` for one root from all of its tbbo parts; returns the row count."""
    src = norm / "tbbo" / f"root={root}"
    if not any(src.glob("**/*.parquet")):
        return 0
    out = features / "flow_1m" / f"root={root}"
    out.mkdir(parents=True, exist_ok=True)
    con = connect_utc()
    sql = f"SELECT * EXCLUDE (root) FROM ({FLOW_SQL})"
    con.execute(
        f"COPY ({sql}) TO '{out}' (FORMAT parquet, PARTITION_BY (date), OVERWRITE_OR_IGNORE true, "
        "COMPRESSION zstd)",
        [str(src / "**" / "*.parquet")],
    )
    n = con.execute(f"SELECT count(*) FROM read_parquet('{out}/**/*.parquet')").fetchone()
    return int(n[0]) if n else 0
