"""Reference tables in ``data/ref/v1``, built from ``data/norm/v1`` with DuckDB.

Layout: docs/DATA_LAYOUT.md.

- ``instruments.parquet``: one row per (instrument_id, raw_symbol) with root, class (F future,
  S spread, C/P option), expiry, strike, underlying and tick data; ``first_seen``/``last_seen`` give
  the dates the definition was published, so an instrument is only usable inside that window.
- ``daily_stats/root=<R>/``: per instrument and CME trade date: settlement (``settle_px`` = the
  final value, or the last value received when CME sent no final flag, as before MDP 3;
  ``settle_final`` says which; ``settle_at`` = when that value was received), the first
  preliminary settlement, open interest and cleared volume, each with its own ``*_at``
  availability time. Records without a trade date (OI and volume before 2015-11-20) take the
  instrument's last settled trade date published before them (``oi_date_inferred``).
- ``session_volume/root=<R>/``: electronic volume per outright and session from 1-minute bars,
  known at the session close.
- ``rolls_volume.parquet``: front and second outright per root and session, chosen by the previous
  session's electronic volume (known before the session opens), never rolling back to an earlier
  expiry.

Statistics record types follow ``databento.StatType`` (3 settlement, 6 cleared volume, 9 open
interest); ``stat_flags`` bit 0 = final, bit 1 = actual (not theoretical).
"""

from __future__ import annotations

import datetime as dt
import itertools
from pathlib import Path

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR

DATA = DATA_DIR
NORM = DATA / "norm" / "v1"
REF = DATA / "ref" / "v1"

SETTLE, CLEARED_VOLUME, OPEN_INTEREST = 3, 6, 9
FINAL, ACTUAL = 1, 2  # stat_flags bits


def _glob(schema: str, norm: Path = NORM) -> str:
    return str(norm / schema / "**" / "*.parquet")


def _has(schema: str, norm: Path = NORM) -> bool:
    return any((norm / schema).glob("**/*.parquet"))


def _con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


INSTRUMENTS_SQL = """
WITH d AS (
    SELECT * FROM read_parquet(?, hive_partitioning = true, union_by_name = true)
    WHERE coalesce(leg_index, 0) = 0
)
SELECT
    instrument_id, raw_symbol, root,
    arg_max(instrument_class, ts_recv) AS instrument_class,
    arg_max(security_type, ts_recv) AS security_type,
    arg_max(cfi, ts_recv) AS cfi,
    arg_max(expiration, ts_recv) AS expiration,
    arg_max(activation, ts_recv) AS activation,
    arg_max(strike_price, ts_recv) AS strike_price,
    arg_max(underlying, ts_recv) AS underlying,
    arg_max(underlying_id, ts_recv) AS underlying_id,
    arg_max(min_price_increment, ts_recv) AS min_price_increment,
    arg_max(display_factor, ts_recv) AS display_factor,
    arg_max(contract_multiplier, ts_recv) AS contract_multiplier,
    arg_max(unit_of_measure_qty, ts_recv) AS unit_of_measure_qty,
    arg_max(currency, ts_recv) AS currency,
    arg_max("group", ts_recv) AS cme_group,
    arg_max(exchange, ts_recv) AS exchange,
    arg_max(user_defined_instrument, ts_recv) AS user_defined_instrument,
    arg_max(leg_count, ts_recv) AS leg_count,
    min(ts_recv) AS first_seen,
    max(ts_recv) AS last_seen
FROM d
GROUP BY instrument_id, raw_symbol, root
"""


def build_instruments(norm: Path = NORM, ref: Path = REF) -> pd.DataFrame:
    """Write ``instruments.parquet`` and return it."""
    con = _con()
    df = con.execute(INSTRUMENTS_SQL, [_glob("definition", norm)]).df()
    ref.mkdir(parents=True, exist_ok=True)
    df.to_parquet(ref / "instruments.parquet", index=False)
    return df


DAILY_STATS_SQL = f"""
WITH s0 AS (
    SELECT instrument_id, symbol, root, ts_recv, CAST(ts_ref AS DATE) AS ref_date, price,
           quantity, stat_type, stat_flags
    FROM read_parquet(?, hive_partitioning = true, union_by_name = true)
    WHERE update_action = 1 AND stat_type IN ({SETTLE}, {CLEARED_VOLUME}, {OPEN_INTEREST})
),
cal AS (  -- first publication time of each settled trade date, per instrument
    SELECT instrument_id, ref_date AS cal_date, min(ts_recv) AS first_at
    FROM s0 WHERE stat_type = {SETTLE} AND ref_date IS NOT NULL GROUP BY ALL
),
s AS (  -- records without a trade date (OI and volume before MDP 3) take the last settled date
    SELECT s0.*, coalesce(s0.ref_date, cal.cal_date) AS trade_date,
           s0.ref_date IS NULL AS date_inferred
    FROM s0 ASOF LEFT JOIN cal
        ON s0.instrument_id = cal.instrument_id AND s0.ts_recv >= cal.first_at
),
settle AS (
    SELECT instrument_id, root, trade_date,
        arg_max(price, ts_recv) FILTER (WHERE stat_flags & {FINAL} = {FINAL}) AS final_px,
        max(ts_recv) FILTER (WHERE stat_flags & {FINAL} = {FINAL}) AS final_at,
        arg_max(stat_flags, ts_recv) FILTER (WHERE stat_flags & {FINAL} = {FINAL}) AS final_flags,
        arg_max(price, ts_recv) AS last_px, max(ts_recv) AS last_at,
        arg_max(stat_flags, ts_recv) AS last_flags,
        arg_min(price, ts_recv) AS prelim_settle_px, min(ts_recv) AS prelim_settle_at
    FROM s WHERE stat_type = {SETTLE} AND trade_date IS NOT NULL GROUP BY ALL
),
oi AS (
    SELECT instrument_id, root, trade_date, arg_max(quantity, ts_recv) AS open_interest,
           max(ts_recv) AS open_interest_at, bool_or(date_inferred) AS oi_date_inferred
    FROM s WHERE stat_type = {OPEN_INTEREST} AND trade_date IS NOT NULL GROUP BY ALL
),
cv AS (
    SELECT instrument_id, root, trade_date, arg_max(quantity, ts_recv) AS cleared_volume,
           max(ts_recv) AS cleared_volume_at
    FROM s WHERE stat_type = {CLEARED_VOLUME} AND trade_date IS NOT NULL GROUP BY ALL
),
keys AS (
    SELECT instrument_id, root, trade_date, arg_max(symbol, ts_recv) AS symbol
    FROM s WHERE trade_date IS NOT NULL GROUP BY ALL
)
SELECT k.instrument_id, k.symbol, k.root, k.trade_date,
       coalesce(settle.final_px, settle.last_px) AS settle_px,
       settle.final_px IS NOT NULL AS settle_final,
       coalesce(settle.final_flags, settle.last_flags) AS settle_flags,
       coalesce(settle.final_at, settle.last_at) AS settle_at,
       settle.prelim_settle_px, settle.prelim_settle_at,
       oi.open_interest, oi.open_interest_at, oi.oi_date_inferred,
       cv.cleared_volume, cv.cleared_volume_at
FROM keys k
LEFT JOIN settle USING (instrument_id, root, trade_date)
LEFT JOIN oi USING (instrument_id, root, trade_date)
LEFT JOIN cv USING (instrument_id, root, trade_date)
"""


def build_daily_stats(norm: Path = NORM, ref: Path = REF) -> int:
    """Write ``daily_stats/root=<R>/data_0.parquet``; returns the row count."""
    con = _con()
    out = ref / "daily_stats"
    out.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"COPY ({DAILY_STATS_SQL}) TO '{out}' (FORMAT parquet, PARTITION_BY (root), "
        "OVERWRITE_OR_IGNORE true, COMPRESSION zstd)",
        [_glob("statistics", norm)],
    )
    n = con.execute(f"SELECT count(*) FROM read_parquet('{out}/**/*.parquet')").fetchone()
    return int(n[0]) if n else 0


SESSION_VOLUME_SQL = """
SELECT b.root, b.instrument_id, b.symbol, b.session_date, sum(b.volume) AS volume,
       max(b.ts_event) + INTERVAL 1 MINUTE AS known_at
FROM read_parquet(?, hive_partitioning = true, union_by_name = true) b
JOIN read_parquet(?) i ON i.instrument_id = b.instrument_id AND i.raw_symbol = b.symbol
WHERE i.instrument_class = 'F'
GROUP BY ALL
"""


def build_session_volume(norm: Path = NORM, ref: Path = REF) -> int:
    """Electronic volume per outright future and session from 1-minute bars."""
    con = _con()
    out = ref / "session_volume"
    out.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"COPY ({SESSION_VOLUME_SQL}) TO '{out}' (FORMAT parquet, PARTITION_BY (root), "
        "OVERWRITE_OR_IGNORE true, COMPRESSION zstd)",
        [_glob("ohlcv-1m", norm), str(ref / "instruments.parquet")],
    )
    n = con.execute(f"SELECT count(*) FROM read_parquet('{out}/**/*.parquet')").fetchone()
    return int(n[0]) if n else 0


def expiry_asof(g: pd.DataFrame, defs: pd.DataFrame, day: dt.date) -> pd.Series:
    """Expiration of each ``g`` row (instrument_id, symbol) per the definition valid on ``day``.

    CME reuses instrument ids across years, so the id alone is not a key: the definition must
    match the raw symbol and be published around ``day`` (first_seen - 1 day .. last_seen + 3).
    """
    d = pd.Timestamp(day, tz="UTC")
    m = g[["instrument_id", "symbol"]].merge(
        defs,
        left_on=["instrument_id", "symbol"],
        right_on=["instrument_id", "raw_symbol"],
        how="left",
    )
    ok = (m["first_seen"] <= d + pd.Timedelta(days=1)) & (
        m["last_seen"] >= d - pd.Timedelta(days=3)
    )
    m = m[ok].drop_duplicates(["instrument_id", "symbol"], keep="last")
    key = pd.MultiIndex.from_frame(g[["instrument_id", "symbol"]])
    exp = m.set_index(["instrument_id", "symbol"])["expiration"]
    return pd.Series(exp.reindex(key).to_numpy(), index=g.index)


def choose_fronts(vol: pd.DataFrame, defs: pd.DataFrame) -> pd.DataFrame:
    """Front and second outright per session from the previous session's volume.

    Args:
        vol: rows (session_date, instrument_id, symbol, volume) for one root.
        defs: outright definitions (instrument_id, raw_symbol, expiration, first_seen, last_seen),
            timestamps tz-aware UTC.

    Returns:
        One row per session after the first: session_date, front_id, front_symbol, second_id,
        second_symbol, rolled. The front for session S is the highest-volume contract of the
        previous session among contracts that expire after S starts, and never one that expires
        before the previous front (no roll-back).
    """
    sessions = sorted(vol["session_date"].unique())
    rows = []
    last_exp: pd.Timestamp | None = None
    last_front = None
    by_s = {s: g for s, g in vol.groupby("session_date")}  # noqa: C416 - dict(GroupBy) fails: GroupBy.keys is not a method
    for prev, cur in itertools.pairwise(sessions):
        g = by_s[prev].copy()
        g["exp"] = expiry_asof(g, defs, prev)
        start = pd.Timestamp(cur, tz="UTC")
        g = g[g["exp"].notna() & (g["exp"] > start)]
        if last_exp is not None:
            g = g[g["exp"] >= last_exp]
        if g.empty:
            continue
        g = g.sort_values(["volume", "exp"], ascending=[False, True])
        front = g.iloc[0]
        later = g[g["exp"] > front["exp"]].sort_values(["volume", "exp"], ascending=[False, True])
        second = later.iloc[0] if len(later) else None
        rows.append(
            {
                "session_date": cur,
                "front_id": int(front["instrument_id"]),
                "front_symbol": front["symbol"],
                "second_id": None if second is None else int(second["instrument_id"]),
                "second_symbol": None if second is None else second["symbol"],
                "rolled": last_front is not None and int(front["instrument_id"]) != last_front,
            }
        )
        last_exp, last_front = front["exp"], int(front["instrument_id"])
    return pd.DataFrame(rows)


def build_rolls(roots: list[str], ref: Path = REF) -> pd.DataFrame:
    """Write ``rolls_volume.parquet`` for ``roots`` and return it."""
    con = _con()
    inst = pd.read_parquet(ref / "instruments.parquet")
    inst = inst[inst["instrument_class"] == "F"]
    for c in ("expiration", "first_seen", "last_seen"):
        inst[c] = pd.to_datetime(inst[c], utc=True)  # stored UTC; DuckDB may hand it back naive
    out = []
    for root in roots:
        if not any((ref / "session_volume" / f"root={root}").glob("*.parquet")):
            continue  # no outright futures (e.g. spread-only products such as ICS)
        vol = con.execute(
            "SELECT session_date, instrument_id, symbol, volume FROM read_parquet(?) "
            "WHERE root = ?",
            [str(ref / "session_volume" / f"root={root}" / "*.parquet"), root],
        ).df()
        if vol.empty:
            continue
        defs = inst.loc[
            inst["root"] == root,
            ["instrument_id", "raw_symbol", "expiration", "first_seen", "last_seen"],
        ]
        f = choose_fronts(vol, defs)
        f.insert(0, "root", root)
        out.append(f)
    rolls = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    rolls.to_parquet(ref / "rolls_volume.parquet", index=False)
    return rolls
