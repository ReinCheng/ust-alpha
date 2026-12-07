"""L0 batch screen 4 (Claude): MOM-1 and MOM-2 on the development-only extract ``l0b4``.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-06d.md``. Development sessions only
(2010-06-07..2018-12-31); ZN (H1, S2) and TN from 2016-01-01 (S1). UB is not read.

Run: ``USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/L0/claude/screen_b4.py``.
Writes ``results_b4.json`` and ``trials_b4.jsonl`` next to this file: aggregates only, no per-row
prices, no ledger on disk. ``nw_t`` and ``yield_bp`` come from the batch-1 screen ``screen.py``.

Clock and grid. Bars are stamped at their UTC start; minute ``i`` is the bar starting at ``i`` and
its close is known at the end of the minute. Each session uses only the bars of its front contract
(``rolls.parquet``, ``front_id``) and is put on a regular one-minute grid from its first to its last
bar; a minute without a bar repeats the last close (high = low = close). Every return, EMA, rolling
window and trade stays inside one session, so no contract change is ever crossed.

Readings where the card leaves a choice (fixed before any result was seen):

- Release windows are half-open by bar start: [08:00, 09:00) and [09:30, 10:30) on every session;
  [12:30, 13:30) on a coupon auction day (every date in the extract's
  ``coupon_auctions_to_2018.csv``: notes, bonds, TIPS and FRNs); from 13:30 on an FOMC statement
  day. ``configs/events/`` holds no FOMC row before 2025, so the statement dates come from the
  repo's ``configs/calendars/fomc_dates.csv`` (``kind == statement``). Entry trigger minutes:
  bar start in [08:20, 14:30].
- Forced flat ("14:55 or the start of a release window"): at the close of the minute before a
  window starts, i.e. the close of the 09:29 bar, of 12:29 on auction days, of 13:29 on FOMC days,
  and of the 14:54 bar (the 14:55 close); a session whose bars end earlier is flat at its last bar.
  The auction and FOMC windows count as release windows for this exit (the owner never holds
  through data). Scheduled exits fill at their own minute (no delay); signal entries and exits
  fill at the close of the minute after the trigger.
- An entry is taken only if its fill minute is before the next forced-flat minute (no zero-length
  trades); a trigger while a position is open is ignored; a new trigger may come at the exit fill
  minute of the previous trade.
- News shock at minute t: the largest one-minute absolute return over minutes t-29..t (the 30
  returns ending at t's close) is larger than 4 x the session's median. The median and the
  standard deviation of 20-minute changes are taken over the previous 20 sessions' quiet minutes,
  read as the minutes 08:20-14:30 outside the calendar windows (items 1-2); the news-shock item is
  not applied to this sample (it would be circular for the median). Both are pooled over the
  root's previous 20 sessions whatever the front contract (one-minute and 20-minute changes never
  cross a contract change). A session without 20 previous sessions is not eligible.
- Returns are simple price returns (close_t / close_t-k - 1); the 20-minute change is
  close_t / close_t-20 - 1; its standard deviation uses ddof = 1.
- MOM-1: EMA10 and EMA30 are recursive EMAs (alpha = 2 / (span + 1)) seeded at the session's first
  close. Up-trend: close > EMA10 > EMA30 and the 20-minute change >= 1.0 sd (strict on the EMA
  ordering); down-trend the mirror. Exits are read as states, which here equals "has crossed since
  the trigger minute": (a) not in profit (close <= entry fill) and the close on the wrong side of
  EMA10; (b) in profit (close > entry fill for a long) and EMA10 on the wrong side of EMA30.
- MOM-2: range = highest high and lowest low of minutes t-30..t-1; each of those minutes must pass
  items 1-3 of the quiet filter (the hours limit applies only to the trigger minute). A break is a
  close strictly beyond the range; no transition is required (a new high is an event already).
  Exit (a): not in profit and the close at or beyond the range midpoint (back inside by half the
  width); (b) the trailing stop is live once the trade's best close-to-close excursion is
  positive and fires when the current excursion is at most half of it (this includes a gap from a
  profit to a loss); (c) 60 minutes; (d) forced flat.
- S2 of MOM-1: the same trend transition, triggered only at in-hours minutes that fail the quiet
  filter, with every H1 exit including the forced flat at the next window start. S2 of MOM-2: H1
  entries, exit at fill + 30 minutes or the forced flat, no stops.
- Statistics: daily net P&L (yield bp at USD 3k DV01, sum of the session's trades) over every
  eligible session; Newey-West t lag 5. Validation MDE = 2.0 x sd(daily net) /
  sqrt(4 x eligible sessions per development year) against the daily net mean (the rule); the
  per-trade analogue is reported beside it. Sub-period "same sign" counts sub-periods with a
  positive daily net mean (as in ``screen.py``). P&L by hour uses the entry fill bar's start hour.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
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
RUN_ID: Final = "claude-r0-20261206"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "TN": 8.0}
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
TN_START: Final = date(2016, 1, 1)
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}

# Clock (New York minute of day, bar start)
ENTRY_LO: Final = 8 * 60 + 20
ENTRY_HI: Final = 14 * 60 + 30  # inclusive
RELEASE_WINDOWS: Final = ((8 * 60, 9 * 60), (9 * 60 + 30, 10 * 60 + 30))
AUCTION_WINDOW: Final = (12 * 60 + 30, 13 * 60 + 30)
FOMC_FROM: Final = 13 * 60 + 30
LAST_BAR: Final = 14 * 60 + 54  # its close is the 14:55 close
FLAT_ALWAYS: Final = (8 * 60 - 1, 9 * 60 + 29, LAST_BAR)

# Rules
LOOKBACK: Final = 20  # sessions
SHOCK_N: Final = 30
SHOCK_MULT: Final = 4.0
EMA_FAST: Final = 10
EMA_SLOW: Final = 30
CHG_N: Final = 20
TREND_K: Final = 1.0
RANGE_N: Final = 30
RANGE_BACK: Final = 0.5
TRAIL: Final = 0.5
MAX_HOLD: Final = 60
S2_HOLD: Final = 30
NW_LAG: Final = 5
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VAL_YEARS: Final = 4.0

BAR_COLS: Final = ("ts", "session_date", "instrument_id", "high", "low", "close")
type ExitRule = Callable[["Market", int, int, int, int], tuple[int, str]]


# ---------------------------------------------------------------------------------------------
# Minute grid and calendar
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One root on a regular one-minute grid, session by session (arrays per minute)."""

    sessions: tuple[date, ...]
    start: np.ndarray  # first minute index of each session
    sid: np.ndarray
    pos: np.ndarray  # minute index within the session
    tod: np.ndarray  # New York minute of day of the bar start
    close: np.ndarray
    high: np.ndarray
    low: np.ndarray
    in_hours: np.ndarray  # entry hours 08:20-14:30 on the session's own date
    cal_blocked: np.ndarray  # quiet items 1-2 (release, auction, FOMC windows)
    base_quiet: np.ndarray  # normaliser sample: in hours and not calendar-blocked
    flat_point: np.ndarray  # a forced-flat minute (close before a window, 14:54, last bar)
    next_flat: np.ndarray  # index of the first forced-flat minute at or after each minute
    absret: np.ndarray
    chg20: np.ndarray
    ema_fast: np.ndarray
    ema_slow: np.ndarray
    maxabs: np.ndarray  # largest one-minute |return| over minutes t-29..t
    range_hi: np.ndarray  # highest high of minutes t-30..t-1
    range_lo: np.ndarray


def _shift(x: np.ndarray, k: int, pos: np.ndarray) -> np.ndarray:
    """x[t-k] within the session (NaN for the first k minutes)."""
    out = np.full(len(x), np.nan)
    out[k:] = x[:-k]
    out[pos < k] = np.nan
    return out


def _roll(x: np.ndarray, n: int, how: str, pos: np.ndarray, *, lag: int) -> np.ndarray:
    """Rolling ``how`` over minutes t-lag-n+1..t-lag of the same session (NaN when incomplete)."""
    s = pd.Series(x).rolling(n, min_periods=n)
    r = (s.max() if how == "max" else s.min() if how == "min" else s.sum()).to_numpy(
        dtype=float, copy=True
    )
    if lag:
        r = np.concatenate([np.full(lag, np.nan), r[:-lag]])
    r[pos < n - 1 + lag] = np.nan
    return r


def build_market(
    bars: pd.DataFrame,
    front: Mapping[date, int],
    fomc_days: set[date],
    auction_days: set[date],
) -> Market:
    """Front-contract bars on a regular minute grid with calendar flags and causal features.

    Args:
        bars: one root's 1-minute bars (``BAR_COLS``; ``session_date`` as ``date``).
        front: session date -> front ``instrument_id`` (``rolls.parquet``); sessions not in it
            are dropped, as are bars of any other contract.
        fomc_days: FOMC statement dates.
        auction_days: coupon auction dates.

    Returns:
        The ``Market``; every feature at minute t uses bars of its own session up to t only.
    """
    sd = bars["session_date"]
    want = sd.map(front)
    keep = want.notna().to_numpy() & (bars["instrument_id"].to_numpy() == want.to_numpy())
    b = bars.loc[keep, list(BAR_COLS)].sort_values("ts")
    if b.empty:
        msg = "no front-contract bars"
        raise ValueError(msg)
    span = b.groupby("session_date", sort=True)["ts"].agg(["min", "max"])
    n = ((span["max"] - span["min"]) // pd.Timedelta(minutes=1)).to_numpy(dtype=np.int64) + 1
    sid = np.repeat(np.arange(len(span)), n)
    start = np.concatenate([[0], np.cumsum(n)[:-1]])
    pos = np.arange(len(sid)) - start[sid]
    t0 = pd.DatetimeIndex(span["min"]).tz_convert("UTC").as_unit("ns").asi8
    ts = pd.DatetimeIndex(t0[sid] + pos * 60_000_000_000, tz="UTC")
    sessions = tuple(span.index)
    grid = pd.DataFrame({"session_date": np.asarray(sessions, dtype=object)[sid], "ts": ts})
    merged = grid.merge(b, on=["session_date", "ts"], how="left", validate="one_to_one")
    close = merged["close"].groupby(sid).ffill().to_numpy(dtype=float)
    high = merged["high"].fillna(pd.Series(close)).to_numpy(dtype=float)
    low = merged["low"].fillna(pd.Series(close)).to_numpy(dtype=float)
    ny = ts.tz_convert(NY)
    tod = np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64)
    sess_day = pd.to_datetime(pd.Series(sessions)).to_numpy()
    day = ny.tz_localize(None).normalize().to_numpy() == sess_day[sid]
    auc_s = np.array([d in auction_days for d in sessions])[sid]
    fomc_s = np.array([d in fomc_days for d in sessions])[sid]
    release = np.zeros(len(sid), dtype=bool)
    for lo, hi in RELEASE_WINDOWS:
        release |= (tod >= lo) & (tod < hi)
    auction_win = auc_s & (tod >= AUCTION_WINDOW[0]) & (tod < AUCTION_WINDOW[1])
    fomc_win = fomc_s & (tod >= FOMC_FROM)
    cal_blocked = day & (release | auction_win | fomc_win)
    in_hours = day & (tod >= ENTRY_LO) & (tod <= ENTRY_HI)
    last = np.zeros(len(sid), dtype=bool)
    last[np.concatenate([start[1:] - 1, [len(sid) - 1]])] = True
    flat_point = last | (
        day
        & (
            np.isin(tod, FLAT_ALWAYS)
            | (auc_s & (tod == AUCTION_WINDOW[0] - 1))
            | (fomc_s & (tod == FOMC_FROM - 1))
        )
    )
    fp = np.flatnonzero(flat_point)
    next_flat = fp[np.searchsorted(fp, np.arange(len(sid)))]
    prev = _shift(close, 1, pos)
    absret = np.abs(close / prev - 1.0)
    chg20 = close / _shift(close, CHG_N, pos) - 1.0
    cs = pd.Series(close)
    ema_f = cs.groupby(sid).transform(lambda s: s.ewm(span=EMA_FAST, adjust=False).mean())
    ema_s = cs.groupby(sid).transform(lambda s: s.ewm(span=EMA_SLOW, adjust=False).mean())
    return Market(
        sessions=sessions,
        start=start,
        sid=sid,
        pos=pos,
        tod=tod,
        close=close,
        high=high,
        low=low,
        in_hours=in_hours,
        cal_blocked=cal_blocked,
        base_quiet=in_hours & ~cal_blocked,
        flat_point=flat_point,
        next_flat=next_flat,
        absret=absret,
        chg20=chg20,
        ema_fast=ema_f.to_numpy(dtype=float),
        ema_slow=ema_s.to_numpy(dtype=float),
        maxabs=_roll(absret, SHOCK_N, "max", pos, lag=0),
        range_hi=_roll(high, RANGE_N, "max", pos, lag=1),
        range_lo=_roll(low, RANGE_N, "min", pos, lag=1),
    )


# ---------------------------------------------------------------------------------------------
# Quiet filter
# ---------------------------------------------------------------------------------------------


def rolling_norms(m: Market, lookback: int = LOOKBACK) -> tuple[np.ndarray, np.ndarray]:
    """Per session: median |1-minute return| and sd of 20-minute changes over the previous sessions.

    Both pool the base-quiet minutes of sessions s-lookback..s-1 (NaN for the first ``lookback``
    sessions); session s's own minutes are never used.
    """
    ns = len(m.sessions)
    cuts = m.start[1:]
    bq = np.split(m.base_quiet, cuts)
    a_by = [x[k & np.isfinite(x)] for x, k in zip(np.split(m.absret, cuts), bq, strict=True)]
    c_by = [x[k & np.isfinite(x)] for x, k in zip(np.split(m.chg20, cuts), bq, strict=True)]
    med = np.full(ns, np.nan)
    sd = np.full(ns, np.nan)
    for s in range(lookback, ns):
        a = np.concatenate(a_by[s - lookback : s])
        c = np.concatenate(c_by[s - lookback : s])
        if len(a):
            med[s] = float(np.median(a))
        if len(c) > 1:
            sd[s] = float(np.std(c, ddof=1))
    return med, sd


@dataclass(frozen=True, slots=True, kw_only=True)
class Quiet:
    """Quiet-filter state per minute given the session normalisers."""

    eligible: np.ndarray  # per session
    med: np.ndarray  # per session
    sd: np.ndarray  # per session
    quiet_any: np.ndarray  # items 1-3 at the minute (no hours limit), eligible session
    quiet: np.ndarray  # quiet trigger minute: in hours and quiet_any
    nonquiet: np.ndarray  # in hours, eligible session, not quiet_any
    range_quiet: np.ndarray  # minutes t-30..t-1 all quiet_any


def attach_norms(m: Market, med: np.ndarray, sd: np.ndarray) -> Quiet:
    """Quiet flags from per-session medians and sds (NaN marks a session not eligible)."""
    has_hours = np.bincount(m.sid, weights=m.in_hours, minlength=len(m.sessions)) > 0
    eligible = np.isfinite(med) & np.isfinite(sd) & has_hours
    el = eligible[m.sid]
    thr = SHOCK_MULT * med[m.sid]
    no_shock = m.maxabs <= thr  # NaN (incomplete window or no median) counts as a shock
    quiet_any = el & ~m.cal_blocked & no_shock
    rq = _roll(quiet_any.astype(float), RANGE_N, "sum", m.pos, lag=1)
    return Quiet(
        eligible=eligible,
        med=med,
        sd=sd,
        quiet_any=quiet_any,
        quiet=quiet_any & m.in_hours,
        nonquiet=el & m.in_hours & ~quiet_any,
        range_quiet=rq == RANGE_N,
    )


# ---------------------------------------------------------------------------------------------
# Triggers and exits
# ---------------------------------------------------------------------------------------------


def mom1_trend(m: Market, q: Quiet) -> tuple[np.ndarray, np.ndarray]:
    """MOM-1 up- and down-trend states per minute."""
    thr = TREND_K * q.sd[m.sid]
    c, f, s = m.close, m.ema_fast, m.ema_slow
    up = (c > f) & (f > s) & (m.chg20 >= thr)
    down = (c < f) & (f < s) & (m.chg20 <= -thr)
    return up, down


def _turned_on(x: np.ndarray, pos: np.ndarray) -> np.ndarray:
    prev = np.concatenate([[False], x[:-1]])
    return x & ~(prev & (pos > 0))


def mom1_triggers(m: Market, q: Quiet, *, control: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Long and short entry triggers: the trend turns on at a quiet (S2: non-quiet) minute."""
    up, down = mom1_trend(m, q)
    where = q.nonquiet if control else q.quiet
    return where & _turned_on(up, m.pos), where & _turned_on(down, m.pos)


def mom2_triggers(m: Market, q: Quiet) -> tuple[np.ndarray, np.ndarray]:
    """Long and short breakout triggers at quiet minutes whose previous 30 minutes are quiet."""
    ok = q.quiet & q.range_quiet
    return ok & (m.close > m.range_hi), ok & (m.close < m.range_lo)


def mom1_exit(m: Market, i: int, f: int, cap: int, side: int) -> tuple[int, str]:
    """First MOM-1 signal-exit trigger minute in [f, cap) and its reason (-1 if none)."""
    del i
    c = m.close[f:cap]
    exc = side * (c - m.close[f])
    gone = (exc <= 0) & (side * (c - m.ema_fast[f:cap]) < 0)
    rev = (exc > 0) & (side * (m.ema_fast[f:cap] - m.ema_slow[f:cap]) < 0)
    hit = np.flatnonzero(gone | rev)
    if not len(hit):
        return -1, ""
    k = int(hit[0])
    return f + k, "trend_gone" if gone[k] else "reversal"


def mom2_exit(m: Market, i: int, f: int, cap: int, side: int) -> tuple[int, str]:
    """First MOM-2 signal-exit trigger minute in [f, cap) and its reason (-1 if none)."""
    c = m.close[f:cap]
    exc = side * (c - m.close[f])
    hi, lo = m.range_hi[i], m.range_lo[i]
    level = hi - RANGE_BACK * (hi - lo) if side > 0 else lo + RANGE_BACK * (hi - lo)
    back = (exc <= 0) & (side * (c - level) <= 0)
    best = np.maximum.accumulate(exc)
    trail = (best > 0) & (exc <= TRAIL * best)
    hit = np.flatnonzero(back | trail)
    if not len(hit):
        return -1, ""
    k = int(hit[0])
    return f + k, "range_back" if back[k] else "trail"


def no_exit(m: Market, i: int, f: int, cap: int, side: int) -> tuple[int, str]:
    """No signal exit (fixed hold)."""
    del m, i, f, cap, side
    return -1, ""


TRADE_COLS: Final = ("session_date", "side", "trigger", "entry", "exit", "entry_tod", "hold_min",
                     "gross_bp", "reason")  # fmt: skip


def simulate(
    m: Market,
    longs: np.ndarray,
    shorts: np.ndarray,
    *,
    exit_rule: ExitRule,
    max_hold: int,
    duration: float,
) -> pd.DataFrame:
    """One position at a time: fill at the close after the trigger, exit at the first of the rules.

    Returns:
        One row per trade (``TRADE_COLS``): grid indices of trigger, entry fill and exit fill,
        the entry fill bar's New York minute, holding minutes, gross yield bp, exit reason.
    """
    cand = np.flatnonzero(longs | shorts)
    rows: list[dict[str, Any]] = []
    free = 0
    k = 0
    while k < len(cand):
        i = int(cand[k])
        if i < free:
            k = int(np.searchsorted(cand, free))
            continue
        k += 1
        f = i + 1
        flat = int(m.next_flat[i])
        if f >= flat:
            continue
        side = 1 if longs[i] else -1
        cap = min(f + max_hold, flat)
        j, reason = exit_rule(m, i, f, cap, side)
        if j >= 0:
            e = j + 1
        else:
            e = cap
            if f + max_hold < flat:
                reason = "max_hold"
            elif m.tod[flat] == LAST_BAR:
                reason = "close_1455"
            elif flat + 1 < len(m.sid) and m.sid[flat + 1] == m.sid[flat]:
                reason = "window"
            else:
                reason = "session_end"
        gross = side * float(yield_bp(np.array([m.close[e] / m.close[f] - 1.0]), duration)[0])
        rows.append({"session_date": m.sessions[m.sid[i]], "side": side, "trigger": i,
                     "entry": f, "exit": e, "entry_tod": int(m.tod[f]), "hold_min": e - f,
                     "gross_bp": gross, "reason": reason})  # fmt: skip
        free = e
    return pd.DataFrame(rows, columns=list(TRADE_COLS))


# ---------------------------------------------------------------------------------------------
# Statistics and rules
# ---------------------------------------------------------------------------------------------


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else math.nan


def _daily(v: np.ndarray, tr: pd.DataFrame, days: Sequence[date]) -> np.ndarray:
    """Per-trade values summed by session over ``days`` (0 on a session without a trade)."""
    per_day = pd.Series(v).groupby(tr["session_date"].to_numpy()).sum()
    daily = pd.Series(0.0, index=list(days)).add(per_day, fill_value=0.0)
    if len(daily) != len(days):
        msg = "trades on a session that is not eligible"
        raise ValueError(msg)
    return daily.to_numpy(dtype=float)


def stats(tr: pd.DataFrame, days: Sequence[date], rt: float) -> dict[str, Any]:
    """Trade and daily statistics of one trade list over the eligible sessions ``days``."""
    g = tr["gross_bp"].to_numpy(dtype=float)
    net = g - rt
    d = _daily(net, tr, days)
    years = np.array([x.year for x in days])
    tyears = np.array([x.year for x in tr["session_date"]], dtype=int)
    span_years = ((days[-1] - days[0]).days + 1) / 365.25 if days else math.nan
    days_py = len(days) / span_years
    trades_py = len(g) / span_years
    sd_d = float(d.std(ddof=1)) if len(d) > 1 else math.nan
    sd_t = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    total = float(d.sum())
    sub: dict[str, dict[str, float]] = {}
    for name, (y0, y1) in SUBPERIODS.items():
        sel = (years >= y0) & (years <= y1)
        tsel = (tyears >= y0) & (tyears <= y1)
        sub[name] = {"days": int(sel.sum()), "trades": int(tsel.sum()),
                     "daily_net_mean_bp": _mean(d[sel]), "daily_net_t": nw_t(d[sel], NW_LAG),
                     "net_per_trade_bp": _mean(net[tsel])}  # fmt: skip
    hours = tr["entry_tod"].to_numpy() // 60
    by_hour = {f"{h:02d}": {"trades": int((hours == h).sum()),
                            "gross_per_trade_bp": _mean(g[hours == h]),
                            "net_per_trade_bp": _mean(net[hours == h]),
                            "net_total_bp": float(net[hours == h].sum())}
               for h in sorted(set(hours.tolist()))}  # fmt: skip
    hold = tr["hold_min"].to_numpy(dtype=float)
    return {
        "trades": len(g),
        "days": len(d),
        "trades_per_day": len(g) / len(d) if len(d) else math.nan,
        "gross_per_trade_bp": _mean(g),
        "net_per_trade_bp": _mean(net),
        "hit_rate_net_share": float((net > 0).mean()) if len(net) else math.nan,
        "hit_rate_gross_share": float((g > 0).mean()) if len(g) else math.nan,
        "mean_win_net_bp": _mean(net[net > 0]),
        "mean_loss_net_bp": _mean(net[net <= 0]),
        "hold_median_min": float(np.median(hold)) if len(hold) else math.nan,
        "hold_p90_min": float(np.quantile(hold, 0.9)) if len(hold) else math.nan,
        "gross_over_round_trip_ratio": _mean(g) / rt,
        "daily_net_mean_bp": _mean(d),
        "daily_net_sd_bp": sd_d,
        "daily_net_t": nw_t(d, NW_LAG),
        "daily_gross_t": nw_t(_daily(g, tr, days), NW_LAG),
        "daily_net_mean_usd": _mean(d) * 1000.0 * DECISION_K,
        "largest_day_share": float(d.max() / total) if total > 0 else math.nan,
        "subperiods": sub,
        "by_entry_hour": by_hour,
        "exit_reasons": {str(k): int(v) for k, v in tr["reason"].value_counts().items()},
        "eligible_days_per_year": days_py,
        "trades_per_year": trades_py,
        "val_days": days_py * VAL_YEARS,
        "val_mde_daily_bp": T_GATE * sd_d / math.sqrt(days_py * VAL_YEARS),
        "val_trades": trades_py * VAL_YEARS,
        "val_mde_per_trade_bp": (
            T_GATE * sd_t / math.sqrt(trades_py * VAL_YEARS) if trades_py > 0 else math.nan
        ),
    }


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four pass rules of the card on one statistics block."""
    pos = sum(1 for v in st["subperiods"].values()
              if v["days"] and v["daily_net_mean_bp"] > 0)  # fmt: skip
    mde = st["val_mde_daily_bp"]
    out: dict[str, Any] = {
        "net_t_ge_2": bool(st["daily_net_t"] >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip_ratio"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= st["daily_net_mean_bp"]),
    }
    keys = ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
            "validation_mde_le_dev_mean")  # fmt: skip
    out["all_pass"] = all(out[k] for k in keys)
    out["failing"] = [k for k in keys if not out[k]]
    return out


def coverage(m: Market, q: Quiet) -> dict[str, Any]:
    """How much of the entry hours the quiet filter leaves, overall and by year."""
    el = q.eligible[m.sid] & m.in_hours
    years = np.array([d.year for d in m.sessions])[m.sid]
    zero_thr = q.eligible & (q.med == 0.0)
    sess_years = np.array([d.year for d in m.sessions])
    by_year = {}
    for y in sorted(set(sess_years[q.eligible].tolist())):
        sel = el & (years == y)
        ss = q.eligible & (sess_years == y)
        by_year[str(y)] = {"eligible_sessions": int(ss.sum()),
                           "zero_median_sessions": int((zero_thr & (sess_years == y)).sum()),
                           "quiet_share_of_hours": float(q.quiet[sel].mean())}  # fmt: skip
    return {
        "sessions": len(m.sessions),
        "eligible_sessions": int(q.eligible.sum()),
        "zero_median_sessions": int(zero_thr.sum()),
        "quiet_share_of_hours": float(q.quiet[el].mean()),
        "calendar_blocked_share_of_hours": float(m.cal_blocked[el].mean()),
        "by_year": by_year,
    }


# ---------------------------------------------------------------------------------------------
# Data, logging, main
# ---------------------------------------------------------------------------------------------


def fomc_statement_days(lo: date, hi: date) -> set[date]:
    """FOMC statement dates in [lo, hi] from ``configs/calendars/fomc_dates.csv``."""
    df = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv", dtype=str)
    d = pd.to_datetime(df.loc[df["kind"] == "statement", "date"]).dt.date
    return {x for x in d if lo <= x <= hi}


def events_fomc_rows(lo: date, hi: date) -> int:
    """FOMC rows in ``configs/events/`` (the card's named source) inside [lo, hi]."""
    from ustalpha.data.events import load_events  # noqa: PLC0415

    ev = load_events(["fomc"])
    d = ev["time_utc"].dt.tz_convert(NY).dt.date
    return int(((d >= lo) & (d <= hi)).sum())


def load_root(root: str) -> tuple[pd.DataFrame, dict[date, int]]:
    """Bars and the front map of one root inside development (TN from 2016-01-01)."""
    bars = pd.read_parquet(DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet",
                           columns=list(BAR_COLS))  # fmt: skip
    sd = pd.to_datetime(bars["session_date"]).dt.date
    if sd.min() < DEV_START or sd.max() > DEV_END:
        msg = f"{root}: sessions outside development ({DEV_START}..{DEV_END}) in the extract"
        raise ValueError(msg)
    lo = TN_START if root == "TN" else DEV_START
    bars = bars.assign(session_date=sd).loc[sd >= lo]
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    rr = rolls.loc[(rolls["root"] == root) & rolls["front_id"].notna()]
    front = dict(zip(pd.to_datetime(rr["session_date"]).dt.date,
                     rr["front_id"].astype(np.int64), strict=True))  # fmt: skip
    return bars, front


class Trials:
    """One trials row per computed number; a non-finite value is ``failed`` with a note."""

    def __init__(self, code: str) -> None:
        """Start an empty log for code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, n: int, *, note: str = ""
    ) -> None:
        """Log one number."""
        v = float(value)
        ok = math.isfinite(v)
        if not ok:
            note = (note + "; " if note else "") + "not computable (no or too few values)"
        self.rows.append({"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE,
                          "metric": metric, "value": round(v, 6) if ok else None, "unit": unit,
                          "n_obs": int(n), "cost_id": COST_ID, "code": self.code,
                          "status": "ok" if ok else "failed", "note": note})  # fmt: skip

    def block(self, cand: str, st: Mapping[str, Any], rl: Mapping[str, Any], note: str) -> None:
        """Log a statistics block and its rules."""
        nt, nd = int(st["trades"]), int(st["days"])
        for key, v in st.items():
            if isinstance(v, Mapping):
                continue
            unit = _unit(key)
            n = nd if key.startswith(("daily", "days", "val_days", "val_mde_daily",
                                      "eligible", "largest")) else nt  # fmt: skip
            why = "; net total not positive" if key == "largest_day_share" else ""
            self.add(cand, key, v, unit, n, note=note + why)
        for name, sub in st["subperiods"].items():
            why = "" if sub["days"] else "; no eligible session in this sub-period"
            for key, v in sub.items():
                n = int(sub["trades"]) if "trade" in key else int(sub["days"])
                self.add(cand, f"sub_{name}_{key}", v, _unit(key), n, note=note + why)
        for h, row in st["by_entry_hour"].items():
            for key, v in row.items():
                self.add(cand, f"hour_{h}_{key}", v, _unit(key), int(row["trades"]), note=note)
        for reason, c in st["exit_reasons"].items():
            self.add(cand, f"exit_{reason}_trades", c, "count", nt, note=note)
        for key in ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                    "validation_mde_le_dev_mean", "all_pass"):  # fmt: skip
            self.add(cand, f"rule_{key}", float(rl[key]), "pass", nd, note=note)
        self.add(cand, "rule_subperiods_positive", float(rl["subperiods_positive"]), "count", nd)


def _unit(key: str) -> str:
    for suffix, unit in (("_bp", "bp"), ("_t", "t"), ("_share", "share"), ("_min", "minutes"),
                         ("_usd", "USD"), ("_ratio", "ratio")):  # fmt: skip
        if key.endswith(suffix):
            return unit
    return "count"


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


def screen_root(
    root: str, fomc: set[date], auctions: set[date]
) -> tuple[Market, Quiet, list[date]]:
    """Market, quiet filter and eligible sessions of one root."""
    bars, front = load_root(root)
    m = build_market(bars, front, fomc, auctions)
    med, sd = rolling_norms(m)
    q = attach_norms(m, med, sd)
    days = [d for d, e in zip(m.sessions, q.eligible, strict=True) if e]
    return m, q, days


def run_all(rt: Mapping[str, float], log: Trials) -> dict[str, Any]:
    """Both cards, H1/S1/S2; logs every number."""
    auc = pd.read_csv(DATA_DIR / "calendars" / "coupon_auctions_to_2018.csv", dtype=str)
    auctions = set(pd.to_datetime(auc["auction_date"]).dt.date)
    fomc = fomc_statement_days(DEV_START, DEV_END)
    mk = {r: screen_root(r, fomc, auctions) for r in ("ZN", "TN")}
    out: dict[str, Any] = {
        "calendars": {"fomc_statement_days_dev": len(fomc),
                      "fomc_rows_in_configs_events_dev": events_fomc_rows(DEV_START, DEV_END),
                      "auction_days_dev": len({d for d in auctions
                                               if DEV_START <= d <= DEV_END})},
        "coverage": {r: coverage(m, q) for r, (m, q, _) in mk.items()},
    }  # fmt: skip
    plan: dict[str, list[tuple[str, str, str, str]]] = {
        "MOM-1": [("H1", "ZN", "quiet", "MOM-1 H1: ZN, quiet trend transition"),
                  ("S1", "TN", "quiet", "MOM-1 S1: TN 2016-18, H1 rule"),
                  ("S2", "ZN", "control", "MOM-1 S2: ZN, H1 rule at non-quiet minutes")],
        "MOM-2": [("H1", "ZN", "breakout", "MOM-2 H1: ZN, quiet 30-minute breakout"),
                  ("S1", "TN", "breakout", "MOM-2 S1: TN 2016-18, H1 rule"),
                  ("S2", "ZN", "fixed30", "MOM-2 S2: ZN, H1 entries, fixed 30-minute hold")],
    }  # fmt: skip
    for card, legs in plan.items():
        res: dict[str, Any] = {}
        for leg, root, mode, note in legs:
            m, q, days = mk[root]
            dur = DURATION[root]
            if card == "MOM-1":
                lo, sh = mom1_triggers(m, q, control=mode == "control")
                tr = simulate(m, lo, sh, exit_rule=mom1_exit, max_hold=MAX_HOLD, duration=dur)
            else:
                lo, sh = mom2_triggers(m, q)
                rule, hold = (no_exit, S2_HOLD) if mode == "fixed30" else (mom2_exit, MAX_HOLD)
                tr = simulate(m, lo, sh, exit_rule=rule, max_hold=hold, duration=dur)
            st = stats(tr, days, rt[root])
            st["long_share"] = float((tr["side"] > 0).mean()) if len(tr) else math.nan
            rl = rules(st)
            log.block(f"{card}/{leg}/l0b4", st, rl, note)
            res[leg] = {"root": root, "note": note, "stats": st, "rules": rl}
        res["verdict"] = "passes to L1" if res["H1"]["rules"]["all_pass"] else "stops at L0"
        out[card] = res
    for r, c in out["coverage"].items():
        for key in ("sessions", "eligible_sessions", "zero_median_sessions"):
            log.add(
                f"MOM-1/{'H1' if r == 'ZN' else 'S1'}/l0b4",
                f"coverage_{key}",
                c[key],
                "count",
                c["sessions"],
                note="quiet filter coverage (shared by MOM-1/2)",
            )
        log.add(f"MOM-1/{'H1' if r == 'ZN' else 'S1'}/l0b4", "coverage_quiet_share",
                c["quiet_share_of_hours"], "share", c["eligible_sessions"],
                note="share of eligible in-hours minutes that are quiet")  # fmt: skip
    return out


def main() -> int:
    """Read the extract, screen MOM-1 and MOM-2, write results_b4.json and trials_b4.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    code_b1 = hashlib.sha256(Path(__file__).with_name("screen.py").read_bytes()).hexdigest()
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = {r: cost[r].round_trip_bp(DECISION_K) for r in ("ZN", "TN")}
    log = Trials(code)
    body = run_all(rt, log)
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "tn_from": TN_START.isoformat(),
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "helpers_screen_py_sha256": code_b1,
        "units": "yield bp per trade or per day at USD 3k DV01 per order; USD = 3,000 x bp",
        **body,
    }
    (OUT / "results_b4.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials_b4.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in log.rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
