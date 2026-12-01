"""Causal minute grids for OFI-1. One contract per session; no cross-session window.

A decision at minute-end t uses bars whose start is strictly before t. The fill is
the open of the bar that starts at t. Yield bp = 1e4 * dP / P / duration.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, ClassVar

import numpy as np
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar

from ustalpha.eval.desk_cost import DeskCost
from ustalpha.studies import ofi1

NY = "America/New_York"
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
POINT_VALUE: dict[str, float] = {
    "ZT": 2_000.0,
    "ZF": 1_000.0,
    "ZN": 1_000.0,
    "TN": 1_000.0,
    "ZB": 1_000.0,
    "UB": 1_000.0,
}
FEE_USD = 2.50
TN_START = date(2016, 1, 12)
DEV_START, DEV_END = date(2010, 6, 7), date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2022, 12, 31)
CAL_START, CAL_END = date(2025, 12, 1), date(2026, 11, 27)
M0 = 7 * 60
N_MIN = 16 * 60 - M0
CLOCKS = np.arange(8 * 60 + 35, 14 * 60 + 55 + 1, dtype=np.int16)
CLOCK_I = CLOCKS - M0
N_CLOCK = int(CLOCKS.size)


class _HolidayCalendar(AbstractHolidayCalendar):
    """Federal holidays plus Good Friday, used only to locate first-notice days."""

    rules: ClassVar[list[Any]] = [*USFederalHolidayCalendar.rules, GoodFriday]


def _as_dates(values: pd.Series) -> pd.Series:
    """Calendar dates. Timestamps are converted; plain dates pass through."""
    return pd.to_datetime(values).dt.date


def window_name(day: date) -> str | None:
    """Development, validation, calibration, or None when the day is outside."""
    if DEV_START <= day <= DEV_END:
        return "development"
    if VAL_START <= day <= VAL_END:
        return "validation"
    if CAL_START <= day <= CAL_END:
        return "calibration"
    return None


def _business_days(start: date, end: date) -> list[date]:
    """Weekdays in ``[start, end]`` that are not federal holidays or Good Friday."""
    if end < start:
        return []
    holidays = {
        pd.Timestamp(day).date() for day in _HolidayCalendar().holidays(start=start, end=end)
    }
    out: list[date] = []
    cursor = start
    while cursor <= end:
        if cursor.weekday() < 5 and cursor not in holidays:
            out.append(cursor)
        cursor += timedelta(days=1)
    return out


def _last_business(regular: list[date]) -> dict[tuple[int, int], date]:
    """Last business day of each month. Extract sessions fill the middle of the span."""
    if not regular:
        return {}
    before = _business_days(date(2009, 1, 1), regular[0] - timedelta(days=1))
    after = _business_days(regular[-1] + timedelta(days=1), date(2028, 6, 30))
    last: dict[tuple[int, int], date] = {}
    for day in before + regular + after:
        last[(day.year, day.month)] = day
    return last


def _first_notice(expiration: date, last_business: dict[tuple[int, int], date]) -> date:
    """Last business day of the month before the contract month (CME Treasury notice)."""
    year = expiration.year if expiration.month > 1 else expiration.year - 1
    month = expiration.month - 1 if expiration.month > 1 else 12
    found = last_business.get((year, month))
    if found is not None:
        return found
    fallback = date(year, month, 1) + timedelta(days=32)
    fallback = fallback.replace(day=1) - timedelta(days=1)
    while fallback.weekday() >= 5:
        fallback -= timedelta(days=1)
    return fallback


def _load_rolls(path: pd.DataFrame) -> tuple[dict[tuple[str, date], tuple[int, str]], dict]:
    """Front and second ``(instrument_id, symbol)`` keyed by root and session date."""
    rolls = path.loc[path["root"].isin(ROOTS)].copy()
    rolls["session_date"] = _as_dates(rolls["session_date"])
    fronts: dict[tuple[str, date], tuple[int, str]] = {}
    seconds: dict[tuple[str, date], tuple[int, str]] = {}
    for row in rolls.itertuples(index=False):
        key = (str(row.root), row.session_date)
        fronts[key] = (int(row.front_id), str(row.front_symbol))
        if pd.notna(row.second_id) and pd.notna(row.second_symbol):
            seconds[key] = (int(row.second_id), str(row.second_symbol))
    return fronts, seconds


def _load_expiry_and_ticks(
    inst: pd.DataFrame,
) -> tuple[
    dict[tuple[int, str], date],
    dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
]:
    """Expiry date and dated tick sizes, matched on instrument id and raw symbol."""
    book = inst.loc[inst["instrument_class"].eq("F") & inst["root"].isin(ROOTS)].copy()
    expiry_ts = pd.to_datetime(book["expiration"], utc=True).dt.tz_convert(NY)
    expiries: dict[tuple[int, str], date] = {}
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]] = {}
    first = pd.to_datetime(book["first_seen"], utc=True)
    last = pd.to_datetime(book["last_seen"], utc=True)
    for instrument_id, symbol, exp, seen_a, seen_b, tick in zip(
        book["instrument_id"].astype("int64"),
        book["raw_symbol"].astype(str),
        expiry_ts.dt.date,
        first,
        last,
        book["min_price_increment"].astype(float),
        strict=True,
    ):
        key = (int(instrument_id), str(symbol))
        if pd.notna(exp):
            previous = expiries.get(key)
            expiries[key] = exp if previous is None else min(previous, exp)
        ticks.setdefault(key, []).append((seen_a, seen_b, float(tick)))
    return expiries, ticks


def _tick_on(
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
    instrument_id: int,
    symbol: str,
    day: date,
) -> float:
    """Tick valid on ``day``. Zero or several matches return NaN rather than a guess."""
    lives = ticks.get((instrument_id, symbol), [])
    start = pd.Timestamp(day, tz="UTC")
    end = start + pd.Timedelta(days=1)
    found = [tick for first, last, tick in lives if first < end and last >= start]
    if len(found) == 1 and found[0] > 0.0:
        return found[0]
    return math.nan


def _choose(
    root: str,
    day: date,
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    *,
    last_business: dict[tuple[int, int], date],
) -> tuple[int, str, str] | None:
    """Front, or the second when first notice is on or before ``day``. None if unknown."""
    if root == "TN" and day < TN_START:
        return None
    front = fronts.get((root, day))
    if front is None:
        return None
    expiry = expiries.get(front)
    if expiry is None:
        return None
    if _first_notice(expiry, last_business) <= day:
        second = seconds.get((root, day))
        if second is None:
            return None
        return second[0], second[1], "second"
    return front[0], front[1], "front"


def _yield_bp(entry: np.ndarray, exit_: np.ndarray, duration: float) -> np.ndarray:
    """Long-futures yield bp. Positive when the price rises. Missing prices stay NaN."""
    out = np.full(np.shape(entry), np.nan, dtype=np.float64)
    ok = (entry > 0.0) & np.isfinite(entry) & np.isfinite(exit_)
    out[ok] = 1e4 * (exit_[ok] - entry[ok]) / entry[ok] / duration
    return out


def _window_sum(cs: np.ndarray, length: int) -> np.ndarray:
    """Sum of the ``length`` minutes ending at each decision clock. Today only, along axis 1."""
    if length < 1 or int(CLOCK_I[0]) - length < 0:
        msg = f"lookback {length} reaches before 07:00"
        raise ValueError(msg)
    end = int(CLOCK_I[0])  # first decision index; the window ends at end (exclusive)
    right = cs[:, end - 1 : end - 1 + N_CLOCK]
    left = cs[:, end - 1 - length : end - 1 - length + N_CLOCK]
    return right - left


@dataclass
class Panel:
    """Aligned session grids. Desk round-trip yield bp is in memory and is not serialised."""

    days: list[date]
    window: np.ndarray
    segment: np.ndarray
    open: dict[str, np.ndarray]
    close: dict[str, np.ndarray]
    cs_buy: dict[str, np.ndarray]
    cs_sell: dict[str, np.ndarray]
    cs_bad: dict[str, np.ndarray]
    tick: dict[str, np.ndarray]
    cost_bp: dict[str, float]
    audit: dict[str, Any]
    _cache: dict[tuple[object, ...], np.ndarray] = field(default_factory=dict)

    def imbalance(self, root: str, length: int) -> np.ndarray:
        """I_L at decision clocks, in [-1, 1]. NaN if the window has no volume or a gap."""
        key = ("imbalance", root, length)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        buy = _window_sum(self.cs_buy[root], length)
        sell = _window_sum(self.cs_sell[root], length)
        bad = _window_sum(self.cs_bad[root], length)
        denom = buy + sell
        out = np.full_like(denom, np.nan)
        ok = (denom > 0.0) & (bad == 0.0)
        out[ok] = (buy[ok] - sell[ok]) / denom[ok]
        self._cache[key] = out
        return out

    def window_volume(self, root: str, length: int) -> np.ndarray:
        """Buy plus sell volume over the L minutes ending at the decision. Gaps are NaN."""
        key = ("volume", root, length)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        bad = _window_sum(self.cs_bad[root], length)
        total = _window_sum(self.cs_buy[root], length) + _window_sum(self.cs_sell[root], length)
        out = np.where(bad == 0.0, total, np.nan)
        self._cache[key] = out
        return out

    def signed_volume(self, root: str, length: int) -> np.ndarray:
        """Buy minus sell over the L minutes ending at the decision. A gap is NaN."""
        key = ("signed", root, length)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        bad = _window_sum(self.cs_bad[root], length)
        signed = _window_sum(self.cs_buy[root], length) - _window_sum(self.cs_sell[root], length)
        out = np.where(bad == 0.0, signed, np.nan)
        self._cache[key] = out
        return out

    def past_return(self, root: str, length: int) -> np.ndarray:
        """Yield bp from the open of t-L to the close of the bar that ends at t."""
        key = ("past", root, length)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        j0 = int(CLOCK_I[0])
        start = self.open[root][:, j0 - length : j0 - length + N_CLOCK]
        end = self.close[root][:, j0 - 1 : j0 - 1 + N_CLOCK]
        out = _yield_bp(start, end, DURATION[root])
        self._cache[key] = out
        return out

    def forward(self, root: str, horizon: int) -> np.ndarray:
        """Yield bp from the open at t to the open at t+h, else the last close in [t, t+h)."""
        key = ("forward", root, horizon)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        opened = self.open[root]
        closed = self.close[root]
        j0 = int(CLOCK_I[0])
        entry = opened[:, j0 : j0 + N_CLOCK]
        filled = np.array(opened[:, j0 + horizon : j0 + horizon + N_CLOCK], copy=True)
        for back in range(1, horizon + 1):
            still = ~np.isfinite(filled)
            if not bool(still.any()):
                break
            cand = closed[:, j0 + horizon - back : j0 + horizon - back + N_CLOCK]
            take = still & np.isfinite(cand)
            filled[take] = cand[take]
        out = _yield_bp(entry, filled, DURATION[root])
        self._cache[key] = out
        return out

    def stress_bp(self, root: str) -> np.ndarray:
        """One tick plus USD 2.50, in yield bp, at each decision's own open and tick."""
        key = ("stress", root)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        j0 = int(CLOCK_I[0])
        entry = self.open[root][:, j0 : j0 + N_CLOCK]
        tick = self.tick[root][:, None]
        out = np.full(entry.shape, np.nan, dtype=np.float64)
        ok = (entry > 0.0) & np.isfinite(entry) & np.isfinite(tick) & (tick > 0.0)
        point = POINT_VALUE[root]
        priced = 1e4 * (tick + FEE_USD / point) / entry / DURATION[root]
        out[ok] = priced[ok]
        self._cache[key] = out
        return out

    def day_mask(self, name: str) -> np.ndarray:
        """Boolean mask of sessions in a named window."""
        return self.window == name

    def years(self) -> np.ndarray:
        """Calendar year of each session, aligned with the daily rows."""
        return np.asarray([day.year for day in self.days], dtype=np.int16)


def _segments(days: list[date]) -> np.ndarray:
    """History segments. A calendar gap above 10 days, or the calibration year, starts one."""
    seg = np.full(len(days), -1, dtype=np.int16)
    current = -1
    prev: date | None = None
    prev_group: str | None = None
    for i, day in enumerate(days):
        name = window_name(day)
        group = None if name is None else ("calibration" if name == "calibration" else "ofi1l")
        if group is None:
            prev = day
            prev_group = None
            continue
        crossed = prev is not None and (day - prev).days > 10
        if group != prev_group or crossed or current < 0:
            current += 1
        seg[i] = current
        prev = day
        prev_group = group
    return seg


def trading_days() -> tuple[list[date], dict[str, Any]]:
    """Regular ZN sessions with a bar at or after 14:59 New York on the session date."""
    sessions = ofi1.sessions()
    sessions["session_date"] = _as_dates(sessions["session_date"])
    regular = set(sessions.loc[sessions["regular"].astype(bool), "session_date"].tolist())
    bars = ofi1.bars_1m("ZN")
    ny = pd.to_datetime(bars["ts"], utc=True).dt.tz_convert(NY)
    own = ny.dt.date.eq(_as_dates(bars["session_date"]))
    minute = ny.dt.hour * 60 + ny.dt.minute
    late_days = _as_dates(bars.loc[own & minute.ge(14 * 60 + 59), "session_date"])
    exact_days = _as_dates(bars.loc[own & minute.eq(14 * 60 + 59), "session_date"])
    late = set(late_days.tolist())
    days = sorted(regular & late)
    outside = [day.isoformat() for day in days if window_name(day) is None]
    if outside:
        msg = f"trading days outside the three windows: {outside[:5]}"
        raise ValueError(msg)
    audit: dict[str, Any] = {
        "n_sessions": len(sessions),
        "n_regular": len(regular),
        "n_with_bar_at_or_after_1459": len(late),
        "n_with_exact_1459": int(exact_days.nunique()),
        "n_trading_days": len(days),
        "first": days[0].isoformat(),
        "last": days[-1].isoformat(),
        "rule": "regular ZN session (n_bars > 300) and a ZN bar at or after 14:59 NY",
    }
    return days, audit


def _contracts(
    days: list[date],
    fronts: dict[tuple[str, date], tuple[int, str]],
    seconds: dict[tuple[str, date], tuple[int, str]],
    expiries: dict[tuple[int, str], date],
    last_business: dict[tuple[int, int], date],
    *,
    ticks: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]],
) -> pd.DataFrame:
    """One held contract per root and session. Missing contracts stay in the table."""
    rows: list[tuple[str, date, int, str, str, float]] = []
    for root in ROOTS:
        for day in days:
            chosen = _choose(root, day, fronts, seconds, expiries, last_business=last_business)
            if chosen is None:
                rows.append((root, day, -1, "", "missing", math.nan))
                continue
            instrument_id, symbol, slot = chosen
            rows.append(
                (
                    root,
                    day,
                    instrument_id,
                    symbol,
                    slot,
                    _tick_on(ticks, instrument_id, symbol, day),
                )
            )
    return pd.DataFrame(
        rows,
        columns=["root", "session_date", "instrument_id", "symbol", "slot", "tick"],
    )


def _fill_root(
    days: list[date],
    held: pd.DataFrame,
    bars: pd.DataFrame,
    flow: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, dict[str, int]]:
    """Scatter one root's chosen contract onto ``(n_days, minute)`` grids."""
    n_days = len(days)
    opened = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    closed = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
    buy = np.zeros((n_days, N_MIN), dtype=np.float64)
    sell = np.zeros((n_days, N_MIN), dtype=np.float64)
    bad = np.zeros((n_days, N_MIN), dtype=np.float64)
    use = held.loc[held["slot"].ne("missing")]
    if use.empty:
        return opened, closed, buy, sell, bad, {"n_rows": 0, "n_flow_gap": 0, "n_duplicate": 0}
    price = bars.loc[
        :, ["ts", "session_date", "instrument_id", "symbol", "open", "close", "volume"]
    ].copy()
    signed = flow.loc[:, ["ts", "instrument_id", "buy_volume", "sell_volume"]].copy()
    price["ts"] = pd.to_datetime(price["ts"], utc=True).astype("datetime64[ns, UTC]")
    signed["ts"] = pd.to_datetime(signed["ts"], utc=True).astype("datetime64[ns, UTC]")
    price["session_date"] = _as_dates(price["session_date"])
    price["instrument_id"] = price["instrument_id"].astype("int64")
    price["symbol"] = price["symbol"].astype(str)
    signed["instrument_id"] = signed["instrument_id"].astype("int64")
    merged = price.merge(signed, on=["ts", "instrument_id"], how="left")
    keep = use.loc[:, ["session_date", "instrument_id", "symbol"]]
    merged = merged.merge(keep, on=["session_date", "instrument_id", "symbol"], how="inner")
    ny = merged["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour.to_numpy() * 60 + ny.dt.minute.to_numpy()
    own = ny.dt.date.to_numpy() == merged["session_date"].to_numpy()
    day_to_i = {day: i for i, day in enumerate(days)}
    d_idx = merged["session_date"].map(day_to_i).to_numpy()
    m_idx = minute - M0
    ok = own & (m_idx >= 0) & (m_idx < N_MIN) & pd.notna(d_idx)
    di = d_idx[ok].astype(np.int64)
    mi = m_idx[ok].astype(np.int64)
    pairs = pd.MultiIndex.from_arrays([di, mi])
    n_dup = int(pairs.duplicated().sum())
    opened[di, mi] = merged.loc[ok, "open"].to_numpy(dtype=np.float64)
    closed[di, mi] = merged.loc[ok, "close"].to_numpy(dtype=np.float64)
    buy_v = merged.loc[ok, "buy_volume"].to_numpy(dtype=np.float64)
    sell_v = merged.loc[ok, "sell_volume"].to_numpy(dtype=np.float64)
    volume = merged.loc[ok, "volume"].to_numpy(dtype=np.float64)
    missing = ~np.isfinite(buy_v) & (volume > 0.0)
    buy_v = np.where(np.isfinite(buy_v), buy_v, 0.0)
    sell_v = np.where(np.isfinite(sell_v), sell_v, 0.0)
    buy[di, mi] = buy_v
    sell[di, mi] = sell_v
    bad[di, mi] = missing.astype(np.float64)
    info = {"n_rows": int(ok.sum()), "n_flow_gap": int(missing.sum()), "n_duplicate": n_dup}
    return opened, closed, buy, sell, bad, info


def build_panel(
    days: list[date],
    models: dict[str, DeskCost],
    flow_name: str,
) -> Panel:
    """Grids for ``flow_name`` (``tick`` or ``true``). True flow keeps the calibration year only."""
    if flow_name not in {"tick", "true"}:
        msg = f"unknown flow {flow_name}"
        raise ValueError(msg)
    use = (
        list(days)
        if flow_name == "tick"
        else [day for day in days if window_name(day) == "calibration"]
    )
    rolls = pd.read_parquet(ofi1.study_dir() / "rolls.parquet")
    inst = pd.read_parquet(ofi1.study_dir() / "instruments.parquet")
    fronts, seconds = _load_rolls(rolls)
    expiries, ticks = _load_expiry_and_ticks(inst)
    regular = sorted({day for day in use})
    # First notice needs the month-end of every month, including months the extract skips.
    notice_days = sorted(set(days))
    held = _contracts(use, fronts, seconds, expiries, _last_business(notice_days), ticks=ticks)
    missing_cost = [root for root in ROOTS if root not in models]
    if missing_cost:
        msg = "desk cost table is missing a futures root"
        raise KeyError(msg)
    opened: dict[str, np.ndarray] = {}
    closed: dict[str, np.ndarray] = {}
    cs_buy: dict[str, np.ndarray] = {}
    cs_sell: dict[str, np.ndarray] = {}
    cs_bad: dict[str, np.ndarray] = {}
    tick_of: dict[str, np.ndarray] = {}
    per_root: dict[str, Any] = {}
    for root in ROOTS:
        bars = ofi1.bars_1m(root)
        flow = ofi1.tickflow_1m(root) if flow_name == "tick" else ofi1.flow_1m(root)
        o, c, b, s, bad, info = _fill_root(use, held.loc[held["root"].eq(root)], bars, flow)
        opened[root] = o
        closed[root] = c
        cs_buy[root] = np.cumsum(b, axis=1)
        cs_sell[root] = np.cumsum(s, axis=1)
        cs_bad[root] = np.cumsum(bad, axis=1)
        part = held.loc[held["root"].eq(root)]
        tick_of[root] = part["tick"].to_numpy(dtype=np.float64)
        info["n_second"] = int(part["slot"].eq("second").sum())
        info["n_missing_contract"] = int(part["slot"].eq("missing").sum())
        info["n_tick_missing"] = int(
            (~np.isfinite(tick_of[root]) & part["slot"].ne("missing").to_numpy()).sum()
        )
        per_root[root] = info
        del bars, flow
    names = np.asarray([window_name(day) or "outside" for day in use], dtype=object)
    cost = {root: float(models[root].round_trip_bp(3.0)) for root in ROOTS}
    return Panel(
        days=use,
        window=names,
        segment=_segments(use),
        open=opened,
        close=closed,
        cs_buy=cs_buy,
        cs_sell=cs_sell,
        cs_bad=cs_bad,
        tick=tick_of,
        cost_bp=cost,
        audit={"flow": flow_name, "roots": per_root, "n_days": len(use), "unused": len(regular)},
    )
