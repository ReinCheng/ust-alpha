"""L0 batch screen 5 (Claude): LETF-1 and PIN-1 on the development-only extract ``l0b4``.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-06e.md``. Development sessions only
(2010-06-07..2018-12-31, filtered on load); ZN and UB only.

Run: ``USTALPHA_DATA_DIR=<repo>/data/studies/l0b4 .venv/bin/python
research/signals/L0/claude/screen_b5.py``. Writes ``results_b5.json`` and ``trials_b5.jsonl`` next
to this file: aggregates only, no price levels, no ledger on disk.

Clock. Bars are stamped at their UTC start and converted to America/New_York (``zoneinfo``, so
daylight saving is exact). "The HH:MM close" is the close of the bar starting at HH:MM New York,
known at HH:MM+1. When that bar is missing the close is the last bar of the same session starting
in the five minutes HH:MM-4..HH:MM; with none there the close is missing and the event is dropped
and counted. Every fill is the close of the minute after the trigger minute (one-minute delay).

Calendar exclusions (both cards). Early close: a session whose last ZN or UB bar starts before
15:00 New York (CME holiday and half-day sessions; read from the bars, there is no calendar file).
Roll day: ``rolled`` in ``rolls.parquet`` for the traded root. Exchange calendar: every session
with any ZN or UB bar.

LETF-1. z at the 15:29 close = (15:29 close / previous session's 15:59 close - 1) / sd, sd the
sample standard deviation of the previous 60 sessions' 15:59-to-15:59 returns (returns ending at
sessions t-60..t-1, a return across a contract change or a missing close is left out, at least 40
needed). Shock: |z| >= 2; calm (S2): |z| < 0.5. Side = sign of the day's move at 15:29 (long after a
rally); entry at the 15:30 close, exit at the 15:59 close. Month-end (the last three sessions of
each calendar month, EOM-1's clock) and FOMC statement days are excluded.

PIN-1. Fridays from 2012-01-06 (S2: Tuesdays and Thursdays from the same date). Excluded: early
closes, ZN roll days, and days with any FOMC release (statement or minutes; the only 14:00-15:00
events in the repo's calendars). Quiet: the 08:20-14:29 high-low range is at most the median of the
previous 20 sessions' ranges, and no news shock in 14:00-14:29 (batch-4 rule: a one-minute absolute
change larger than 4 times the median one-minute absolute change over the previous 20 sessions'
quiet minutes; changes measured in ticks, bar to bar within the session; quiet minutes are
08:20-14:29 outside 08:00-09:00 and 09:30-10:30, outside 13:30 onward on an FOMC statement day and
12:30-13:30 on a coupon auction day). Amendment 1 (coordinator, before results): the threshold is
max(4 x that median, 4 ticks), because the median is often 0 in 2012-18 ZN; FOMC days come from
``configs/calendars/fomc_dates.csv``.
Trigger at the 14:29 close: 1 to 4 ticks (1/64 point) from the nearest half-point strike (S1:
quarter-point); side toward the strike; entry at the 14:30 close, exit at the 14:59 close.

Units. Yield bp = side x 10^4 x (exit / entry - 1) / duration (ZN 6.3, UB 22). Net = gross minus two
desk-v1 orders at USD 3k DV01 (``desk_cost.toml``; never written). Statistics: per-event net series,
Newey-West t lag 5; the daily net series over eligible sessions (no trade = 0).
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Collection, Mapping
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost


def _load_b1() -> ModuleType:
    path = Path(__file__).with_name("screen.py")
    spec = importlib.util.spec_from_file_location("l0b1_claude_screen", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B1: Final = _load_b1()
nw_t = B1.nw_t
yield_bp = B1.yield_bp

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
REPO: Final = Path(__file__).resolve().parents[4]
FOMC_CSV: Final = REPO / "configs" / "calendars" / "fomc_dates.csv"
RUN_ID: Final = "claude-r0-20261206"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final[date] = B1.DEV_START
DEV_END: Final[date] = B1.DEV_END
SUBPERIODS: Final[dict[str, tuple[int, int]]] = B1.SUBPERIODS
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "UB": 22.0}
NW_LAG: Final = 5
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0
BEST_REMOVED: Final = 5
FILL_LOOKBACK: Final = 5  # minutes: HH:MM-4..HH:MM
EARLY_CLOSE_BEFORE: Final = 15 * 60  # last bar of the session starts before 15:00 New York
MONTH_END_LAST: Final = 3
BAR_COLS: Final = ("ts", "session_date", "instrument_id", "high", "low", "close")


def hm(text: str) -> int:
    """Minutes after New York midnight of ``"HH:MM"``."""
    h, m = text.split(":")
    return int(h) * 60 + int(m)


# LETF-1
LETF_TRIGGER: Final = hm("15:29")
LETF_ENTRY: Final = hm("15:30")
LETF_EXIT: Final = hm("15:59")
Z_WINDOW: Final = 60
Z_MIN_OBS: Final = 40
Z_SHOCK: Final = 2.0
Z_CALM: Final = 0.5

# PIN-1
PIN_START: Final = date(2012, 1, 6)
PIN_TRIGGER: Final = hm("14:29")
PIN_ENTRY: Final = hm("14:30")
PIN_EXIT: Final = hm("14:59")
RANGE_FROM: Final = hm("08:20")
RANGE_TO: Final = hm("14:29")  # inclusive
LOOKBACK_SESSIONS: Final = 20
NEWS_FROM: Final = hm("14:00")
NEWS_TO: Final = hm("14:29")  # inclusive
RELEASE_WINDOWS: Final = ((hm("08:00"), hm("09:00")), (hm("09:30"), hm("10:30")))
FOMC_QUIET_END: Final = hm("13:30")
AUCTION_WINDOW: Final = (hm("12:30"), hm("13:30"))
SHOCK_MULT: Final = 4.0
SHOCK_FLOOR_TICKS: Final = 4.0  # Amendment 1: threshold max(4 x median, 4 ticks)
TICKS_PER_POINT: Final = 64  # ZN tick = 1/64 point
HALF_POINT: Final = 32  # ticks
QUARTER_POINT: Final = 16
NEAR_TICKS: Final = 4
FRIDAY: Final = (4,)
TUE_THU: Final = (1, 3)


# ---------------------------------------------------------------------------------------------
# Bars, closes and calendars
# ---------------------------------------------------------------------------------------------


def prepare(bars: pd.DataFrame) -> pd.DataFrame:
    """Sort by time and add ``minute`` (New York minutes after midnight of the bar start).

    Args:
        bars: 1-minute bars with ``ts`` (tz-aware UTC bar start), ``session_date`` (date),
            ``instrument_id``, ``high``, ``low``, ``close``.

    Returns:
        A sorted copy with ``minute``.
    """
    missing = [c for c in BAR_COLS if c not in bars.columns]
    if missing:
        msg = f"bars: missing columns {missing}"
        raise KeyError(msg)
    if bars.empty:
        msg = "bars: no rows"
        raise ValueError(msg)
    if getattr(bars["ts"].dt, "tz", None) is None:
        msg = "bars: ts must be tz-aware UTC"
        raise ValueError(msg)
    out = bars.sort_values("ts", kind="stable").reset_index(drop=True)
    ny = out["ts"].dt.tz_convert(NY)
    return out.assign(minute=(ny.dt.hour * 60 + ny.dt.minute).to_numpy())


def close_at(bars: pd.DataFrame, minute: int, lookback: int = FILL_LOOKBACK) -> pd.DataFrame:
    """The ``minute`` close of each session: that bar, else the last bar of ``lookback`` minutes.

    Args:
        bars: output of ``prepare``.
        minute: New York minute of the bar whose close is wanted (known at ``minute`` + 1).
        lookback: window length; bars starting in ``minute - lookback + 1 .. minute`` qualify.

    Returns:
        Indexed by ``session_date`` (sessions with a close only): ``instrument_id``, ``price``,
        ``bar_minute``. Uses bars of that session starting at or before ``minute`` only.
    """
    sel = bars.loc[(bars["minute"] <= minute) & (bars["minute"] > minute - lookback)]
    last = sel.groupby("session_date", sort=True).tail(1)
    return pd.DataFrame(
        {
            "instrument_id": last["instrument_id"].to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
            "bar_minute": last["minute"].to_numpy(),
        },
        index=pd.Index(last["session_date"].to_numpy(), name="session_date"),
    ).sort_index()


def early_close_sessions(*all_bars: pd.DataFrame) -> set[date]:
    """Sessions whose last bar (in any of ``all_bars``) starts before 15:00 New York."""
    out: set[date] = set()
    for bars in all_bars:
        last = bars.groupby("session_date", sort=True)["minute"].last()
        out |= set(last.index[last.to_numpy() < EARLY_CLOSE_BEFORE])
    return out


def month_end_sessions(calendar: Collection[date], last: int = MONTH_END_LAST) -> set[date]:
    """The last ``last`` sessions of each calendar month of ``calendar`` (exchange calendar)."""
    cal = pd.Series(sorted(set(calendar)))
    month = cal.map(lambda d: (d.year, d.month))
    rank_from_end = cal.groupby(month).cumcount(ascending=False)
    return set(cal[rank_from_end < last])


def roll_days(rolls: pd.DataFrame, root: str) -> set[date]:
    """Sessions flagged ``rolled`` for ``root`` (the first session on the new front)."""
    r = rolls.loc[(rolls["root"] == root) & rolls["rolled"]]
    return set(pd.to_datetime(r["session_date"]).dt.date)


def fomc_days(fomc: pd.DataFrame, kinds: Collection[str]) -> set[date]:
    """FOMC calendar dates of the given ``kind`` values."""
    return set(pd.to_datetime(fomc.loc[fomc["kind"].isin(list(kinds)), "date"]).dt.date)


def _arr(days: Collection[date]) -> np.ndarray:
    return np.array(sorted(days), dtype=object)


def _span_years(first: date) -> float:
    return ((DEV_END - first).days + 1) / 365.25


# ---------------------------------------------------------------------------------------------
# LETF-1
# ---------------------------------------------------------------------------------------------


def letf_table(bars: pd.DataFrame, duration: float) -> pd.DataFrame:
    """Per session: the 15:29 shock z, the day's direction and the 15:30-to-15:59 trade.

    Args:
        bars: output of ``prepare`` for one root.
        duration: duration proxy for yield bp.

    Returns:
        One row per session of ``bars``: ``session_date``, ``ret_since`` (15:29 close over the
        previous session's 15:59 close, minus 1), ``sd60``, ``z``, ``side`` (sign of
        ``ret_since``), ``gross_bp`` (side x yield bp from the 15:30 to the 15:59 close; NaN when
        either close is missing), ``reason`` (why z is NaN: ``no_trigger_close``,
        ``no_prev_close``, ``contract_change``, ``short_history``; ``ok`` otherwise). z at
        session t uses closes up to t's 15:29 close only.
    """
    sessions = pd.Index(sorted(bars["session_date"].unique()), name="session_date")
    c_trig = close_at(bars, LETF_TRIGGER).reindex(sessions)
    c_in = close_at(bars, LETF_ENTRY).reindex(sessions)
    c_out = close_at(bars, LETF_EXIT).reindex(sessions)
    prev_px = c_out["price"].shift(1)
    prev_inst = c_out["instrument_id"].shift(1)
    step = (c_out["price"] / prev_px - 1.0).where(c_out["instrument_id"].eq(prev_inst))
    sd = step.shift(1).rolling(Z_WINDOW, min_periods=Z_MIN_OBS).std()
    same = c_trig["instrument_id"].eq(prev_inst)
    ret = (c_trig["price"] / prev_px - 1.0).where(same)
    z = ret / sd
    reason = np.select(
        [
            c_trig["price"].isna().to_numpy(),
            prev_px.isna().to_numpy(),
            ~same.to_numpy(),
            sd.isna().to_numpy() | ~(sd.to_numpy() > 0),
        ],
        ["no_trigger_close", "no_prev_close", "contract_change", "short_history"],
        default="ok",
    )
    side = np.sign(ret.to_numpy())
    one = c_in["instrument_id"].eq(c_out["instrument_id"]).to_numpy()
    trade_ret = np.where(one, (c_out["price"] / c_in["price"] - 1.0).to_numpy(), np.nan)
    return pd.DataFrame(
        {
            "session_date": sessions.to_numpy(),
            "ret_since": ret.to_numpy(),
            "sd60": sd.to_numpy(),
            "z": np.where(reason == "ok", z.to_numpy(), np.nan),
            "side": side,
            "gross_bp": side * yield_bp(trade_ret, duration),
            "reason": reason,
        }
    )


def letf_arm(
    tab: pd.DataFrame, exclusions: Mapping[str, set[date]], *, calm: bool
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Select LETF-1 events: shock days (|z| >= 2) or, with ``calm``, calm days (|z| < 0.5).

    Args:
        tab: output of ``letf_table``.
        exclusions: named session sets removed before anything else (first match counted).
        calm: S2 control instead of shock days.

    Returns:
        (events with ``session_date``, ``z``, ``side``, ``gross_bp``; eligible sessions with
        ``session_date`` and ``event``; counts of exclusions and drops). Eligible sessions pass
        every exclusion and have a z.
    """
    counts: dict[str, int] = {"sessions": len(tab)}
    keep = np.ones(len(tab), dtype=bool)
    sd = tab["session_date"].to_numpy()
    for name, excl in exclusions.items():
        hit = keep & np.isin(sd, _arr(excl))
        counts[f"excluded_{name}"] = int(hit.sum())
        keep &= ~hit
    for r in ("no_trigger_close", "no_prev_close", "contract_change", "short_history"):
        counts[f"no_z_{r}"] = int((keep & (tab["reason"].to_numpy() == r)).sum())
    keep &= tab["reason"].to_numpy() == "ok"
    elig = tab.loc[keep]
    az = elig["z"].abs()
    sel = elig.loc[az < Z_CALM] if calm else elig.loc[az >= Z_SHOCK]
    counts |= {
        "eligible_sessions": len(elig),
        "triggered": len(sel),
        "dropped_no_direction": int((sel["side"] == 0).sum()),
    }
    sel = sel.loc[sel["side"] != 0]
    counts["dropped_missing_fill_close"] = int(sel["gross_bp"].isna().sum())
    ev = sel.loc[sel["gross_bp"].notna(), ["session_date", "z", "side", "gross_bp"]]
    counts |= {"events": len(ev), "events_long": int((ev["side"] > 0).sum())}
    elig_days = elig[["session_date"]].assign(event=elig["session_date"].isin(ev["session_date"]))
    return ev.reset_index(drop=True), elig_days.reset_index(drop=True), counts


# ---------------------------------------------------------------------------------------------
# PIN-1
# ---------------------------------------------------------------------------------------------


def quiet_minute_mask(
    bars: pd.DataFrame, fomc_statement: set[date], auctions: set[date]
) -> np.ndarray:
    """Batch-4 quiet minutes inside 08:20-14:29 (release, FOMC and auction windows removed)."""
    m = bars["minute"].to_numpy()
    sd = bars["session_date"].to_numpy()
    ok = (m >= RANGE_FROM) & (m <= RANGE_TO)
    for lo, hi in RELEASE_WINDOWS:
        ok &= ~((m >= lo) & (m < hi))
    ok &= ~(np.isin(sd, _arr(fomc_statement)) & (m >= FOMC_QUIET_END))
    lo, hi = AUCTION_WINDOW
    ok &= ~(np.isin(sd, _arr(auctions)) & (m >= lo) & (m < hi))
    return ok


def pin_table(bars: pd.DataFrame, fomc_statement: set[date], auctions: set[date]) -> pd.DataFrame:
    """Per session: the quiet gate, the news-shock test and the 14:29 strike distances.

    Args:
        bars: output of ``prepare`` for ZN.
        fomc_statement: FOMC statement days (quiet-minute definition).
        auctions: coupon auction days (quiet-minute definition).

    Returns:
        One row per session: ``session_date``, ``range_pts`` (08:20-14:29 high-low),
        ``range_med20`` (median of the previous 20 sessions' ranges), ``news_max_ticks`` (largest
        one-minute absolute change in 14:00-14:29), ``quiet_med_ticks`` (median absolute one-minute
        change over the previous 20 sessions' quiet minutes), ``shock`` (Amendment 1 rule),
        ``shock_literal`` (unfloored, diagnostic), ``dist_half``/``dist_quarter`` (strike minus
        the 14:29 close, ticks), ``ret_trade`` (14:30 to 14:59 close return, NaN if missing),
        ``has_trigger_close``. Row t uses bars of t up to 14:29 and earlier sessions only, except
        ``ret_trade``.
    """
    sessions = pd.Index(sorted(bars["session_date"].unique()), name="session_date")
    m = bars["minute"].to_numpy()
    win = bars.loc[(m >= RANGE_FROM) & (m <= RANGE_TO)]
    g = win.groupby("session_date", sort=True)
    rng = (g["high"].max() - g["low"].min()).reindex(sessions)
    roll = rng.dropna().shift(1).rolling(LOOKBACK_SESSIONS, min_periods=LOOKBACK_SESSIONS)
    med_rng = roll.median().reindex(sessions)
    ticks = pd.Series(np.rint(bars["close"].to_numpy() * TICKS_PER_POINT), index=bars.index)
    dticks = ticks.groupby(bars["session_date"].to_numpy()).diff().abs()
    quiet = quiet_minute_mask(bars, fomc_statement, auctions) & dticks.notna().to_numpy()
    pools = {
        d: v.to_numpy(dtype=float)
        for d, v in dticks[quiet].groupby(bars["session_date"].to_numpy()[quiet], sort=True)
    }
    qmed = np.full(len(sessions), np.nan)
    for i in range(LOOKBACK_SESSIONS, len(sessions)):
        prev = [pools.get(d, np.empty(0)) for d in sessions[i - LOOKBACK_SESSIONS : i]]
        pool = np.concatenate(prev)
        if pool.size:
            qmed[i] = float(np.median(pool))
    news = (m >= NEWS_FROM) & (m <= NEWS_TO) & dticks.notna().to_numpy()
    nmax_s = dticks[news].groupby(bars["session_date"].to_numpy()[news]).max()
    nmax = nmax_s.reindex(sessions).fillna(0.0).to_numpy(dtype=float)
    c_trig = close_at(bars, PIN_TRIGGER).reindex(sessions)
    c_in = close_at(bars, PIN_ENTRY).reindex(sessions)
    c_out = close_at(bars, PIN_EXIT).reindex(sessions)
    t = np.rint(c_trig["price"].to_numpy() * TICKS_PER_POINT)
    one = (
        c_in["instrument_id"].eq(c_out["instrument_id"])
        & c_trig["instrument_id"].eq(c_in["instrument_id"])
    ).to_numpy()
    return pd.DataFrame(
        {
            "session_date": sessions.to_numpy(),
            "range_pts": rng.to_numpy(),
            "range_med20": med_rng.to_numpy(),
            "news_max_ticks": nmax,
            "quiet_med_ticks": qmed,
            "shock": nmax > np.maximum(SHOCK_MULT * qmed, SHOCK_FLOOR_TICKS),
            "shock_literal": nmax > SHOCK_MULT * qmed,
            "dist_half": strike_distance(t, HALF_POINT),
            "dist_quarter": strike_distance(t, QUARTER_POINT),
            "ret_trade": np.where(one, (c_out["price"] / c_in["price"] - 1.0).to_numpy(), np.nan),
            "has_trigger_close": c_trig["price"].notna().to_numpy(),
        }
    )


def strike_distance(price_ticks: np.ndarray, grid_ticks: int) -> np.ndarray:
    """Nearest grid strike minus price, in ticks (positive: the strike is above, so go long)."""
    p = np.asarray(price_ticks, dtype=float)
    out: np.ndarray = np.rint(p / grid_ticks) * grid_ticks - p
    return out


def pin_arm(
    tab: pd.DataFrame,
    exclusions: Mapping[str, set[date]],
    weekdays: Collection[int],
    grid: str,
    duration: float,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Select PIN-1 events on ``weekdays`` from 2012-01-06 for strike grid ``grid`` (half/quarter).

    Returns:
        (events with ``session_date``, ``dist_ticks``, ``side``, ``gross_bp``; eligible sessions
        with ``session_date`` and ``event``; counts). Eligible sessions are the right weekday,
        pass every exclusion and have the quiet-gate inputs and a 14:29 close.
    """
    sd = tab["session_date"].to_numpy()
    keep = np.array([d >= PIN_START and d.weekday() in weekdays for d in sd], dtype=bool)
    counts: dict[str, int] = {"weekday_sessions": int(keep.sum())}
    for name, excl in exclusions.items():
        hit = keep & np.isin(sd, _arr(excl))
        counts[f"excluded_{name}"] = int(hit.sum())
        keep &= ~hit
    inputs = (
        tab["range_med20"].notna() & tab["quiet_med_ticks"].notna() & tab["has_trigger_close"]
    ).to_numpy()
    counts["dropped_no_gate_input_or_trigger_close"] = int((keep & ~inputs).sum())
    keep &= inputs
    elig = tab.loc[keep]
    quiet_range = elig["range_pts"].le(elig["range_med20"])
    counts |= {
        "eligible_sessions": len(elig),
        "not_quiet_range": int((~quiet_range).sum()),
        "news_shock": int((quiet_range & elig["shock"]).sum()),
        "news_shock_literal_unfloored": int((quiet_range & elig["shock_literal"]).sum()),
    }
    quiet = elig.loc[quiet_range & ~elig["shock"]]
    dist = quiet[f"dist_{grid}"]
    counts |= {
        "quiet_sessions": len(quiet),
        "on_strike": int((dist == 0).sum()),
        "within_4_ticks": int(((dist.abs() >= 1) & (dist.abs() <= NEAR_TICKS)).sum()),
    }
    trig = quiet.loc[(dist.abs() >= 1) & (dist.abs() <= NEAR_TICKS)]
    side = np.sign(trig[f"dist_{grid}"].to_numpy())
    gross = side * yield_bp(trig["ret_trade"].to_numpy(), duration)
    ev = pd.DataFrame(
        {
            "session_date": trig["session_date"].to_numpy(),
            "dist_ticks": trig[f"dist_{grid}"].to_numpy(),
            "side": side,
            "gross_bp": gross,
        }
    )
    counts["dropped_missing_fill_close"] = int(ev["gross_bp"].isna().sum())
    ev = ev.loc[ev["gross_bp"].notna()].reset_index(drop=True)
    counts |= {"events": len(ev), "events_long": int((ev["side"] > 0).sum())}
    elig_days = elig[["session_date"]].assign(event=elig["session_date"].isin(ev["session_date"]))
    return ev, elig_days.reset_index(drop=True), counts


# ---------------------------------------------------------------------------------------------
# Statistics and rules
# ---------------------------------------------------------------------------------------------


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else math.nan


def arm_stats(ev: pd.DataFrame, days: pd.DataFrame, rt: float, span_years: float) -> dict[str, Any]:
    """Per-event and daily statistics of one arm (yield bp, net of round trip ``rt``).

    Args:
        ev: events in time order with ``session_date`` and ``gross_bp``.
        days: eligible sessions with ``session_date`` and ``event``.
        rt: desk round trip, bp of yield.
        span_years: years from the first eligible session to the end of development.

    Returns:
        Counts, means, Newey-West t (lag 5), hit rate, sub-periods, largest-event share, the
        result without the five best events, the four-year validation MDE (t 2) and the daily
        series.
    """
    ev = ev.sort_values("session_date")
    g = ev["gross_bp"].to_numpy(dtype=float)
    net = g - rt
    n = len(g)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    per_year = n / span_years
    years = np.array([d.year for d in ev["session_date"]])
    sub = {}
    for name, (y0, y1) in SUBPERIODS.items():
        s = (years >= y0) & (years <= y1)
        sub[name] = {"n": int(s.sum()), "mean_gross_bp": _mean(g[s]), "mean_net_bp": _mean(net[s]),
                     "nw_t_net": nw_t(net[s], NW_LAG)}  # fmt: skip
    keep = np.ones(n, dtype=bool)
    keep[np.argsort(-net, kind="stable")[:BEST_REMOVED]] = False
    total = float(net.sum())
    net_by_day = pd.Series(net, index=ev["session_date"].to_numpy())
    daily = net_by_day.reindex(days["session_date"].to_numpy()).fillna(0.0).to_numpy()
    exp_n = per_year * VALIDATION_YEARS
    return {
        "events": n,
        "span_years": span_years,
        "events_per_year": per_year,
        "mean_gross_bp": _mean(g),
        "mean_net_bp": _mean(net),
        "sd_net_bp": sd,
        "nw_lag": NW_LAG,
        "nw_t_gross": nw_t(g, NW_LAG),
        "nw_t_net": nw_t(net, NW_LAG),
        "hit_rate_net": float((net > 0).mean()) if n else math.nan,
        "gross_over_round_trip": _mean(g) / rt,
        "usd_per_trade_net": _mean(net) * 1000.0 * DECISION_K,
        "largest_event_share_net": float(net.max() / total) if total > 0 else math.nan,
        "best5_removed_mean_net_bp": _mean(net[keep]),
        "best5_removed_nw_t_net": nw_t(net[keep], NW_LAG),
        "subperiods": sub,
        "validation_expected_n_4y": exp_n,
        "validation_mde_bp": T_GATE * sd / math.sqrt(exp_n) if exp_n > 0 else math.nan,
        "daily_sessions": len(daily),
        "daily_mean_net_bp": _mean(daily),
        "daily_nw_t_net": nw_t(daily, NW_LAG),
    }


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four pass rules of the batch file (net readings, as earlier screens)."""
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["mean_net_bp"] > 0)
    mde = st["validation_mde_bp"]
    out = {
        "net_t_ge_2": bool(st["nw_t_net"] >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= st["mean_net_bp"]),
    }
    keys = ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
            "validation_mde_le_dev_mean")  # fmt: skip
    out["all_pass"] = all(out[k] for k in keys)
    return out


# ---------------------------------------------------------------------------------------------
# Logging, output and the run
# ---------------------------------------------------------------------------------------------


def trial_row(cand: str, st: Mapping[str, Any], rl: Mapping[str, Any], code: str) -> dict[str, Any]:
    """One trials row per arm (b3 row format): the decision metric, event net NW t."""
    t = float(st["nw_t_net"])
    ok = math.isfinite(t)
    failed = [k for k in ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                          "validation_mde_le_dev_mean") if not rl[k]]  # fmt: skip
    note = (
        f"event net NW t (lag {NW_LAG}); mean gross {st['mean_gross_bp']:.3f} bp, "
        f"net {st['mean_net_bp']:.3f} bp, {st['events_per_year']:.1f} events/yr, "
        f"MDE {st['validation_mde_bp']:.3f} bp; rules failed: {', '.join(failed) or 'none'}; "
        + ("passes to L1" if rl["all_pass"] else "stops at L0")
    )
    if not ok:
        note += "; not computable (too few events)"
    return {"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE, "metric": "nw_t",
            "value": round(t, 6) if ok else None, "unit": "t", "n_obs": int(st["events"]),
            "cost_id": COST_ID, "code": code, "status": "ok" if ok else "failed",
            "note": note}  # fmt: skip


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def read_bars(root: str) -> pd.DataFrame:
    """Development rows of one root from the extract (sessions outside are never loaded)."""
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    filt = [("session_date", ">=", DEV_START), ("session_date", "<=", DEV_END)]
    bars = pd.read_parquet(path, columns=list(BAR_COLS), filters=filt)
    return prepare(bars.assign(session_date=pd.to_datetime(bars["session_date"]).dt.date))


def _arm(
    cand: str,
    *,
    ev: pd.DataFrame,
    days: pd.DataFrame,
    counts: dict[str, int],
    rt: float,
    code: str,
    log: list[dict[str, Any]],
) -> dict[str, Any]:
    first = min(days["session_date"]) if len(days) else DEV_END
    st = arm_stats(ev, days, rt, _span_years(first))
    rl = rules(st)
    log.append(trial_row(cand, st, rl, code))
    return {"stats": st, "rules": rl, "counts": counts}


def main() -> int:
    """Read the extract, screen LETF-1 and PIN-1, write results_b5.json and trials_b5.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    code_b1 = hashlib.sha256(Path(__file__).with_name("screen.py").read_bytes()).hexdigest()
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = {r: cost[r].round_trip_bp(DECISION_K) for r in ("ZN", "UB")}
    zn, ub = read_bars("ZN"), read_bars("UB")
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    fomc = pd.read_csv(FOMC_CSV)
    auc = pd.read_csv(DATA_DIR / "calendars" / "coupon_auctions_to_2018.csv")
    auctions = set(pd.to_datetime(auc["auction_date"]).dt.date)
    statements = fomc_days(fomc, ("statement", "unscheduled_statement"))
    fomc_any = fomc_days(fomc, ("statement", "unscheduled_statement", "minutes"))
    early = early_close_sessions(zn, ub)
    calendar = set(zn["session_date"]) | set(ub["session_date"])
    month_end = month_end_sessions(calendar)
    log: list[dict[str, Any]] = []

    letf: dict[str, Any] = {}
    for arm, root, calm in (("H1", "UB", False), ("S1", "ZN", False), ("S2", "UB", True)):
        tab = letf_table(zn if root == "ZN" else ub, DURATION[root])
        excl = {
            "early_close": early,
            "roll_day": roll_days(rolls, root),
            "month_end": month_end,
            "fomc_statement": statements,
        }
        ev, elig, counts = letf_arm(tab, excl, calm=calm)
        res = _arm(f"LETF-1/{arm}/l0b5", ev=ev, days=elig, counts=counts, rt=rt[root], code=code,
                   log=log)  # fmt: skip
        letf[arm] = {"root": root, **res}
    pin: dict[str, Any] = {}
    ptab = pin_table(zn, statements, auctions)
    pexcl = {"early_close": early, "roll_day": roll_days(rolls, "ZN"), "fomc_release": fomc_any}
    arms = (("H1", FRIDAY, "half"), ("S1", FRIDAY, "quarter"), ("S2", TUE_THU, "half"))
    for arm, weekdays, grid in arms:
        ev, elig, counts = pin_arm(ptab, pexcl, weekdays, grid, DURATION["ZN"])
        res = _arm(f"PIN-1/{arm}/l0b5", ev=ev, days=elig, counts=counts, rt=rt["ZN"], code=code,
                   log=log)  # fmt: skip
        pin[arm] = {"root": "ZN", "grid": grid, "weekdays": list(weekdays), **res}
    for card in (letf, pin):
        card["verdict"] = "passes to L1" if card["H1"]["rules"]["all_pass"] else "stops at L0"
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "helpers_screen_py_sha256": code_b1,
        "units": "yield bp per trade at USD 3k DV01 per order (ZN 6.3, UB 22); USD = 3,000 x bp",
        "calendar": {
            "sessions": len(calendar),
            "early_close_sessions": len(early),
            "month_end_sessions": len(month_end & calendar),
            "fomc_statement_days_in_window": len(statements & calendar),
            "fomc_any_release_days_in_window": len(fomc_any & calendar),
        },
        "LETF-1": letf,
        "PIN-1": pin,
    }
    (OUT / "results_b5.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials_b5.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
