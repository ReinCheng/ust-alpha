"""Yahoo Finance bars via ``yfinance``, with the vendor's history limits made explicit.

Limits measured on 2026-11-27 (yfinance 1.8, see notebooks/00_data_audit.ipynb):
1m ≈ last 30 days (≤ 8 days per request), 5m/15m/30m ≈ last 60 days, 60m ≈ last 730 days,
1d = full history. FX and index symbols report zero volume. Futures symbols (``ZN=F``) are an
unlabelled front-month continuation without roll dates or bid/ask.

Bars keep vendor price and volume units. Intraday bar starts and ends are returned in UTC.
Naive daily dates are interpreted at midnight UTC, with the next midnight as the end.

Yahoo data is for personal research; do not redistribute it.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from itertools import pairwise
from typing import Final

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)

MAX_LOOKBACK: Final[dict[str, timedelta | None]] = {
    "1m": timedelta(days=30),
    "5m": timedelta(days=60),
    "15m": timedelta(days=60),
    "30m": timedelta(days=60),
    "60m": timedelta(days=730),
    "1d": None,
}
MAX_SPAN_PER_REQUEST: Final[dict[str, timedelta]] = {"1m": timedelta(days=7)}
BAR_LENGTH: Final[dict[str, timedelta]] = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "60m": timedelta(hours=1),
    "1d": timedelta(days=1),
}
TIDY_COLUMNS: Final = (
    "symbol",
    "ts_utc",
    "bar_end_utc",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "interval",
    "source",
)


class VendorLimitError(ValueError):
    """Requested range is outside what the vendor serves for this interval."""


def check_range(interval: str, start: pd.Timestamp, now: pd.Timestamp | None = None) -> None:
    """Raise :class:`VendorLimitError` if ``start`` is older than Yahoo serves."""
    if interval not in MAX_LOOKBACK:
        msg = f"unsupported interval {interval!r}; use one of {list(MAX_LOOKBACK)}"
        raise ValueError(msg)
    limit = MAX_LOOKBACK[interval]
    now = now or pd.Timestamp.now(tz="UTC")
    if limit is not None and start < now - limit:
        msg = f"Yahoo serves {interval} bars only for the last {limit.days} days; got start={start}"
        raise VendorLimitError(msg)


def tidy(raw: pd.DataFrame, symbol: str, interval: str) -> pd.DataFrame:
    """Convert a yfinance frame to the library's long bar schema (UTC, bar start/end)."""
    if raw.empty:
        return pd.DataFrame(columns=list(TIDY_COLUMNS))
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.lower)
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is None and interval != "1d":
        # a naive intraday index could be exchange-local or UTC; guessing would shift every bar
        msg = f"naive intraday index for {symbol} ({interval}); refusing to guess its time zone"
        raise ValueError(msg)
    # daily bars are dates: stamped at 00:00 UTC, so bar_end (+1 day) falls after the US close
    ts = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    out = pd.DataFrame(
        {
            "symbol": symbol,
            "ts_utc": ts,
            "bar_end_utc": ts + BAR_LENGTH[interval],
            "open": df["open"].to_numpy(dtype=float),
            "high": df["high"].to_numpy(dtype=float),
            "low": df["low"].to_numpy(dtype=float),
            "close": df["close"].to_numpy(dtype=float),
            "volume": df["volume"].to_numpy(dtype=float) if "volume" in df else float("nan"),
            "interval": interval,
            "source": "yahoo",
        }
    )
    return out.drop_duplicates(["symbol", "ts_utc"]).sort_values("ts_utc").reset_index(drop=True)


def fetch_bars(
    symbol: str,
    interval: str,
    start: pd.Timestamp,
    end: pd.Timestamp | None = None,
    prepost: bool = False,
) -> pd.DataFrame:
    """Download raw (unadjusted) bars for one symbol, chunking where Yahoo requires it.

    Args:
        symbol: Yahoo symbol, e.g. ``"TLT"``, ``"ZN=F"``, ``"JPY=X"``, ``"^VIX"``.
        interval: one of ``MAX_LOOKBACK``.
        start: tz-aware start (inclusive).
        end: tz-aware end (exclusive); default now.
        prepost: include pre/post-market bars (ETFs/stocks report ~zero volume there).

    Returns:
        Tidy long frame (see ``TIDY_COLUMNS``).
    """
    end = end or pd.Timestamp.now(tz="UTC")
    check_range(interval, start)
    span = MAX_SPAN_PER_REQUEST.get(interval)
    edges = [*pd.date_range(start, end, freq=span), end] if span is not None else [start, end]
    parts = []
    for a, b in pairwise(edges):
        if a >= b:
            continue
        raw = yf.download(
            symbol,
            start=a,
            end=b,
            interval=interval,
            progress=False,
            auto_adjust=False,
            prepost=prepost,
            threads=False,
        )
        parts.append(tidy(raw, symbol, interval))
        log.info("yahoo %s %s %s..%s rows=%d", symbol, interval, a, b, len(parts[-1]))
    frames = [p for p in parts if not p.empty]
    if not frames:
        return pd.DataFrame(columns=list(TIDY_COLUMNS))
    out = pd.concat(frames, ignore_index=True)
    return out.drop_duplicates(["symbol", "ts_utc"]).sort_values("ts_utc").reset_index(drop=True)
