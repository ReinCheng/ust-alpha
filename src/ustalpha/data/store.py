"""Query the versioned local data tree through read-only DuckDB views (docs/DATA_LAYOUT.md).

``connect()`` returns an in-memory DuckDB connection with read-only views over the Parquet tree:

- ``norm_<schema>`` (e.g. ``norm_ohlcv_1m``, ``norm_statistics``, ``norm_tbbo``): decoded
  vendor records;
- ``instruments``, ``daily_stats``, ``session_volume``, ``rolls``: reference tables;
- ``flow_1m``: signed volume per instrument and minute;
- ``rates_1m``: the front-contract 1-minute panel (latest version unless one is named);
- ``dataset_condition``, ``quality``: Databento day conditions and the local blacklist.

Bar prices are in native contract points, and volume is in contracts. Bar bounds
refer to UTC bar starts. Panel bars carry ``available_at``, and ``stats_asof``
only returns values published strictly before ``asof``.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data._duckdb import connect_utc, sql_string_literal
from ustalpha.data.frames import utc_frame

DATA = DATA_DIR
QUALITY_CSV = CONFIG_DIR / "data_quality.csv"


def _view(con: duckdb.DuckDBPyConnection, name: str, path: Path, hive: bool = True) -> bool:
    if path.is_file():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet({sql_string_literal(path)})")
        return True
    if path.is_dir() and any(path.glob("**/*.parquet")):
        parts = sql_string_literal(path / "**" / "*.parquet")
        con.execute(
            f"CREATE VIEW {name} AS SELECT * FROM read_parquet({parts}, "
            f"hive_partitioning = {str(hive).lower()}, union_by_name = true)"
        )
        return True
    return False


def latest_version(panel: str, data: Path = DATA) -> str | None:
    """Highest ``v<N>`` directory of a panel, or None."""
    root = data / "panels" / panel
    vs = sorted(
        (p.name for p in root.glob("v*") if p.is_dir() and p.name[1:].isdigit()),
        key=lambda v: int(v[1:]),
    )
    return vs[-1] if vs else None


def connect(data: Path = DATA, panel_version: str | None = None) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with views over everything that exists under ``data``."""
    con = connect_utc()
    norm = data / "norm" / "v1"
    if norm.is_dir():
        for d in sorted(p for p in norm.iterdir() if p.is_dir()):
            _view(con, "norm_" + d.name.replace("-", "_"), d)
    ref = data / "ref" / "v1"
    _view(con, "instruments", ref / "instruments.parquet")
    _view(con, "daily_stats", ref / "daily_stats")
    _view(con, "session_volume", ref / "session_volume")
    _view(con, "rolls", ref / "rolls_volume.parquet")
    _view(con, "flow_1m", data / "features" / "v1" / "flow_1m")
    v = panel_version or latest_version("rates_1m", data)
    if v:
        _view(con, "rates_1m", data / "panels" / "rates_1m" / v)
    _view(con, "dataset_condition", data / "meta" / "dataset_condition.parquet")
    if QUALITY_CSV.is_file():
        con.execute(
            f"CREATE VIEW quality AS SELECT * FROM read_csv('{QUALITY_CSV}', header = true)"
        )
    return con


def _utc(t: str | dt.datetime | pd.Timestamp) -> pd.Timestamp:
    ts = pd.Timestamp(t)
    if ts.tzinfo is None:
        msg = f"timestamp {t!r} must be tz-aware (UTC)"
        raise ValueError(msg)
    return ts.tz_convert("UTC")


def bars(
    root: str,
    start: str | dt.datetime | pd.Timestamp,
    end: str | dt.datetime | pd.Timestamp,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Front-contract 1-minute bars of ``root`` with ``start <= ts < end`` (tz-aware bounds)."""
    c = con or connect()
    return utc_frame(
        c.execute(
            "SELECT * EXCLUDE (root, year) FROM rates_1m "
            "WHERE root = ? AND ts >= ? AND ts < ? ORDER BY ts",
            [root, _utc(start), _utc(end)],
        ).df()
    )


def stats_asof(
    root: str,
    asof: str | dt.datetime | pd.Timestamp,
    con: duckdb.DuckDBPyConnection | None = None,
) -> pd.DataFrame:
    """Latest settlement, OI and cleared volume per instrument published before ``asof``.

    Each field is filtered by its own publication time, so OI that prints the next morning is not
    visible at the previous evening's close.
    """
    c = con or connect()
    a = _utc(asof)
    out = c.execute(
        """
        SELECT instrument_id, any_value(symbol) AS symbol,
            arg_max(settle_px, trade_date) FILTER (WHERE settle_at < $a) AS settle_px,
            max(trade_date) FILTER (WHERE settle_at < $a) AS settle_date,
            arg_max(open_interest, trade_date) FILTER (WHERE open_interest_at < $a)
                AS open_interest,
            max(trade_date) FILTER (WHERE open_interest_at < $a) AS open_interest_date,
            arg_max(cleared_volume, trade_date) FILTER (WHERE cleared_volume_at < $a)
                AS cleared_volume
        FROM daily_stats WHERE root = $r
        GROUP BY instrument_id
        """,
        {"a": a, "r": root},
    ).df()
    return utc_frame(out)
