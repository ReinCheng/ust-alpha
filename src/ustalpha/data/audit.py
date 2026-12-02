"""Audit historical panel coverage, quote spreads and trading volume.

Spreads are measured in ticks, volume in contracts and shares as fractions.
The legacy panel uses UTC bar-end timestamps and New York session dates.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date

import pandas as pd

from ustalpha.config import DatabentoLocal
from ustalpha.data import yahoo
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.databento_local import source


def panel_coverage(src: DatabentoLocal | None = None) -> pd.DataFrame:
    """Per symbol: sessions, bars, date range, contracts held, median spread in ticks."""
    s = src or source()
    sql = """
        SELECT symbol,
               count(DISTINCT session_date)            AS sessions,
               count(*)                                AS bars_1m,
               min(session_date)                       AS first_day,
               max(session_date)                       AS last_day,
               count(DISTINCT contract)                AS contracts,
               string_agg(DISTINCT contract, ' ' ORDER BY contract) AS contract_list,
               median(spread / tick_size)              AS median_spread_ticks,
               avg(CASE WHEN volume > 0 THEN 1 ELSE 0 END) AS share_bars_traded
        FROM read_parquet(?)
        GROUP BY symbol ORDER BY symbol
    """
    con = connect_utc()
    try:
        return con.execute(sql, [str(s.path("panel_1m"))]).df()
    finally:
        con.close()


def signed_flow_coverage(start: date, end: date, src: DatabentoLocal | None = None) -> pd.DataFrame:
    """Share of traded volume visible as the per-second last trade in ``bbo-1s``.

    ``bbo-1s`` records only the last trade in each second, so aggressor-signed volume
    built from it sees only part of the flow. Returns one row per symbol.
    """
    s = src or source()
    root = s.root.expanduser()
    bbo = f"{root / s.bbo}/**/*.parquet"
    bars = f"{root / s.bars}/**/*.parquet"
    # every traded second stays in the denominator (LEFT JOIN); signed = side known (A/B)
    sql = """
        WITH b AS (SELECT symbol, ts_utc, last_trade_sz, last_trade_side
                   FROM read_parquet(?, hive_partitioning = 1)
                   WHERE session_date BETWEEN ? AND ?),
             o AS (SELECT symbol, bar_end_utc, volume
                   FROM read_parquet(?, hive_partitioning = 1)
                   WHERE session_date BETWEEN ? AND ? AND volume > 0)
        SELECT o.symbol,
               sum(o.volume)                                              AS volume,
               coalesce(sum(b.last_trade_sz), 0)                          AS last_trade_volume,
               coalesce(sum(CASE WHEN b.last_trade_side IN ('A','B')
                                 THEN b.last_trade_sz END), 0)            AS signed_volume,
               coalesce(sum(b.last_trade_sz), 0) / sum(o.volume)          AS coverage,
               coalesce(sum(CASE WHEN b.last_trade_side IN ('A','B')
                                 THEN b.last_trade_sz END), 0) / sum(o.volume) AS signed_coverage
        FROM o LEFT JOIN b ON o.symbol = b.symbol AND o.bar_end_utc = b.ts_utc
        GROUP BY 1 ORDER BY 1
    """
    con = connect_utc()
    try:
        return con.execute(sql, [bbo, start, end, bars, start, end]).df()
    finally:
        con.close()


def intraday_volume_profile(src: DatabentoLocal | None = None) -> pd.DataFrame:
    """Average 1-minute volume by NY minute-of-day, one column per symbol."""
    s = src or source()
    sql = """
        SELECT symbol, minute_of_day_et, avg(volume) AS avg_volume
        FROM read_parquet(?) WHERE NOT is_outage_day
        GROUP BY 1, 2 ORDER BY 2
    """
    con = connect_utc()
    try:
        long = con.execute(sql, [str(s.path("panel_1m"))]).df()
    finally:
        con.close()
    wide = long.pivot_table(index="minute_of_day_et", columns="symbol", values="avg_volume")
    return wide.sort_index()


def yahoo_history_depth(symbols: Sequence[str], intervals: Sequence[str]) -> pd.DataFrame:
    """Probe how far back Yahoo serves each (symbol, interval). Needs internet."""
    rows = []
    now = pd.Timestamp.now(tz="UTC")
    for interval in intervals:
        lim = yahoo.MAX_LOOKBACK[interval]
        start = (
            now - (lim - pd.Timedelta(days=1))
            if lim is not None
            else pd.Timestamp("1960-01-01", tz="UTC")
        )
        if interval == "1m":
            start = now - pd.Timedelta(days=7)
        for sym in symbols:
            df = yahoo.fetch_bars(sym, interval, start, now)
            rows.append(
                {
                    "symbol": sym,
                    "interval": interval,
                    "first_bar_utc": df["ts_utc"].min() if len(df) else pd.NaT,
                    "sessions": df["ts_utc"].dt.date.nunique() if len(df) else 0,
                    "bars": len(df),
                    "zero_volume_share": float((df["volume"] == 0).mean()) if len(df) else None,
                }
            )
    return pd.DataFrame(rows)


def window_volume_share(
    windows: dict[str, tuple[int, int]], src: DatabentoLocal | None = None
) -> pd.DataFrame:
    """Share of each day's volume inside NY-time windows, month-end days vs the rest.

    Args:
        windows: name -> (first, last) minute-of-day in New York time, inclusive
            (e.g. ``{"16:00": (955, 965)}`` for 15:55-16:05).
        src: override the configured source.

    Returns:
        Rows per (symbol, day type) with the mean share (%) per window and day counts.
        Month-end = last session of each complete calendar month in the panel.
    """
    s = src or source()
    for name, (a, b) in windows.items():
        ok_name = re.fullmatch(r"[A-Za-z0-9_:() .\-]{1,48}", name)
        if not ok_name or not (0 <= int(a) <= int(b) < 1440):
            msg = f"bad window {name!r}: {(a, b)}"
            raise ValueError(msg)
    sums = ",\n".join(
        f"sum(CASE WHEN minute_of_day_et BETWEEN {int(a)} AND {int(b)} THEN volume END)"
        f' AS "w_{name}"'
        for name, (a, b) in windows.items()
    )
    means = ",\n".join(f'round(avg("w_{name}" / tot) * 100, 2) AS "{name}"' for name in windows)
    sql = f"""
        WITH p AS (SELECT * FROM read_parquet(?) WHERE NOT is_outage_day),
             me AS (SELECT max(session_date) AS d FROM p
                    GROUP BY date_trunc('month', session_date)
                    -- the panel's last month may be truncated: its last day is not a month-end
                    HAVING date_trunc('month', max(session_date))
                           < (SELECT date_trunc('month', max(session_date)) FROM p)),
             v AS (SELECT symbol, session_date, sum(volume) AS tot, {sums}
                   FROM p GROUP BY 1, 2)
        SELECT symbol,
               CASE WHEN session_date IN (SELECT d FROM me) THEN 'month_end' ELSE 'other' END
                   AS day_type,
               count(*) AS n_days, {means}
        FROM v GROUP BY 1, 2 ORDER BY 1, 2
    """
    con = connect_utc()
    try:
        return con.execute(sql, [str(s.path("panel_1m"))]).df()
    finally:
        con.close()
