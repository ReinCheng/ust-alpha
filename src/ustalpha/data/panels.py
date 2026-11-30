"""Research panels in ``data/panels/<name>/v<N>`` (docs/DATA_LAYOUT.md).

``rates_1m/v1/root=<R>/year=<Y>/``: one row per traded minute of the front outright of a Treasury
(or other) futures root, full Globex session, since 2010:
- ``ts`` = bar start (UTC), ``available_at`` = ``ts`` + 1 minute (the bar is complete then);
- ``session_date`` (CME, 17:00 CT roll), ``instrument_id``, ``symbol``, ``second_symbol``;
- OHLCV of the front contract (prices in points, native units);
- ``roll_session`` = the front changed at this session's open (do not compute returns across it);
- ``mdp2_era`` = before 2015-11-20 (spread-leg prints can appear in bars);
- ``degraded`` = Databento marks the bar's UTC day degraded (``data/meta/dataset_condition``);
- signed flow from ``features/flow_1m`` where tbbo exists (``buy_volume``, ``sell_volume``,
  ``unsigned_volume``, ``n_trades``, ``mean_spread_px``), else null.
Minutes without a trade have no row (bars are trade-only); callers must not forward-fill across a
session break. Labels (future returns) are never stored here.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb

from ustalpha.config import REPO_ROOT

DATA = REPO_ROOT / "data"
NORM = DATA / "norm" / "v1"
REF = DATA / "ref" / "v1"
FEATURES = DATA / "features" / "v1"
PANELS = DATA / "panels"
MDP2_END = "2015-11-20"

RATES_1M_SQL = f"""
WITH bars AS (
    SELECT instrument_id, symbol, ts_event AS ts, open, high, low, close, volume, session_date
    FROM read_parquet(?, hive_partitioning = true, union_by_name = true)
),
fronts AS (SELECT * FROM read_parquet(?) WHERE root = ?)
SELECT
    b.ts, b.ts + INTERVAL 1 MINUTE AS available_at, b.session_date, b.instrument_id, b.symbol,
    f.second_symbol, b.open, b.high, b.low, b.close, b.volume,
    f.rolled AS roll_session, b.ts < TIMESTAMPTZ '{MDP2_END} 00:00:00+00' AS mdp2_era,
    coalesce(cond.condition <> 'available', false) AS degraded,
    fl.buy_volume, fl.sell_volume, fl.unsigned_volume, fl.n_trades, fl.mean_spread_px,
    year(b.ts) AS year
FROM bars b
JOIN fronts f ON f.session_date = b.session_date AND f.front_id = b.instrument_id
LEFT JOIN flow fl ON fl.instrument_id = b.instrument_id AND fl.minute = b.ts
LEFT JOIN cond ON cond.date = CAST(b.ts AS DATE)
"""


def _lit(path: Path | str) -> str:
    """SQL string literal for a path (views cannot take bound parameters)."""
    return "'" + str(path).replace("'", "''") + "'"


def build_rates_1m(
    root: str,
    version: str = "v1",
    *,
    norm: Path = NORM,
    ref: Path = REF,
    features: Path = FEATURES,
    panels: Path = PANELS,
    condition: Path = DATA / "meta" / "dataset_condition.parquet",
) -> int:
    """Build the front-contract 1-minute panel for one root; returns the row count.

    Raises:
        FileExistsError: if this version of the panel already exists for the root (versions are
            never overwritten; bump ``version`` instead).
    """
    out = panels / "rates_1m" / version / f"root={root}"
    if out.exists() and any(out.glob("**/*.parquet")):
        msg = f"{out} exists; panels are versioned, not overwritten"
        raise FileExistsError(msg)
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    flow = features / "flow_1m" / f"root={root}"
    if any(flow.glob("**/*.parquet")):
        con.execute(
            "CREATE VIEW flow AS SELECT * FROM read_parquet("
            + _lit(flow / "**" / "*.parquet")
            + ", hive_partitioning = true)"
        )
    else:
        con.execute(
            "CREATE VIEW flow AS SELECT NULL::UINTEGER AS instrument_id, "
            "NULL::TIMESTAMPTZ AS minute, NULL::BIGINT AS buy_volume, NULL::BIGINT AS sell_volume, "
            "NULL::BIGINT AS unsigned_volume, NULL::BIGINT AS n_trades, "
            "NULL::DOUBLE AS mean_spread_px WHERE false"
        )
    if condition.is_file():
        con.execute(
            "CREATE VIEW cond AS SELECT CAST(date AS DATE) AS date, condition FROM read_parquet("
            + _lit(condition)
            + ")"
        )
    else:
        con.execute(
            "CREATE VIEW cond AS SELECT NULL::DATE AS date, NULL::VARCHAR AS condition WHERE false"
        )
    con.execute(
        f"COPY ({RATES_1M_SQL}) TO '{out}' (FORMAT parquet, PARTITION_BY (year), COMPRESSION zstd)",
        [
            str(norm / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"),
            str(ref / "rolls_volume.parquet"),
            root,
        ],
    )
    n = con.execute(f"SELECT count(*) FROM read_parquet('{out}/**/*.parquet')").fetchone()
    rows = int(n[0]) if n else 0
    meta = {"panel": "rates_1m", "version": version, "root": root, "rows": rows}
    (out / "_build.json").write_text(json.dumps(meta, indent=1) + "\n")
    return rows
