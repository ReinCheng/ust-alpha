# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
# (the fill simulation is one explicit sequence of order rules)
"""PAT-2 screener B: entry filters, order simulation on one-minute bars, daily P&L.

Timing: a confirmation at the close tau of bar t fills at the close of the one-minute bar starting
at tau (the price at tau + 1 minute). Stops and targets are checked on the following one-minute
bars: a stop fills at the worse of the stop and that minute's open, plus one tick against the
position; a target is a resting limit, filled at its price only if the minute trades through it by
one tick (stop first when both are hit in one minute). The time stop (bar t + hold) fills like an
entry; forced exits (14:55 New York and the start of each quiet window) fill at the price at that
minute. H1 follows the confirmation with the pattern's stop and target; H2 fades it: the opposite
side, H1's target as its stop order and H1's stop as its limit target, same time and forced exits.
Gross yield bp = side x (exit / entry - 1) x 1e4 / duration.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd
from pat2b_data import (
    DURATION,
    F64,
    FLAT_AT,
    I64,
    NY,
    OPEN_HI,
    OPEN_LO,
    Bars,
    Minutes,
    Sessions,
)
from pat2b_detect import RISK_CAP, Conf

_NS_MIN: Final = 60_000_000_000
PRECEDENCE: Final[dict[str, int]] = {
    "CP01": 4,
    "CP02": 4,
    "CP05": 3,
    "CP06": 3,
    "CP03": 2,
    "CP04": 2,
    "CP23": 1,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Trades of one setting (pattern x bar size x contract x hypothesis)."""

    sess: I64
    t: I64  # confirmation bar
    side: I64
    gross_bp: F64
    hold_min: F64
    exit_kind: tuple[str, ...]


def midnight_ns(sessions: Sessions) -> I64:
    """UTC ns of 00:00 New York on each session date (valid for RTH minutes)."""
    d = pd.to_datetime(pd.Series(np.array(sessions.dates, dtype="datetime64[D]")))
    return d.dt.tz_localize(NY).dt.tz_convert("UTC").dt.as_unit("ns").astype("int64").to_numpy()


def entry_reason(c: Conf, bars: Bars, sessions: Sessions, *, cap: bool = True) -> str:
    """Why a confirmation is not entered ("ok" if it is): the entry filters in order."""
    t = c.t
    s = int(bars.sess[t])
    mod = int(bars.close_mod[t])
    if not c.vol_ok:
        return "volume"
    if not sessions.regular[s] or sessions.roll_skip[s]:
        return "session"
    if not OPEN_LO <= mod <= OPEN_HI:
        return "window"
    if any(a <= mod < b for a, b in sessions.blocked[s]):
        return "quiet"
    if math.isnan(c.stop):
        return "no_stop"
    a = float(bars.atr_prev[t])
    dist = c.d * (float(bars.cl[t]) - c.stop)
    if not (dist > 0 and a > 0):
        return "stop_side"
    if cap and dist > RISK_CAP * a:
        return "risk_cap"
    return "ok"


def entry_ok(c: Conf, bars: Bars, sessions: Sessions, *, cap: bool = True) -> bool:
    """Entry filters before the order: volume, session, window, quiet windows, stop geometry."""
    return entry_reason(c, bars, sessions, cap=cap) == "ok"


def precedence_filter(confs: Sequence[Conf]) -> list[Conf]:
    """G7 precedence: on one bar and direction, H&S > triple > double > swing break."""
    best: dict[tuple[int, int], int] = {}
    for c in confs:
        p = PRECEDENCE.get(c.pattern, 0)
        if p and c.vol_ok:
            k = (c.t, c.d)
            best[k] = max(best.get(k, 0), p)
    out = []
    for c in confs:
        p = PRECEDENCE.get(c.pattern, 0)
        if p and best.get((c.t, c.d), 0) > p:
            continue
        out.append(c)
    return out


def _forced_minute(sessions: Sessions, s: int, mod: int) -> int:
    x = FLAT_AT
    for a, _b in sessions.blocked[s]:
        if mod < a < x:
            x = a
    return x


def simulate(
    confs: Sequence[Conf],
    bars: Bars,
    minutes: Minutes,
    sessions: Sessions,
    root: str,
    hyp: str,
    midnight: I64,
    *,
    cap: bool = True,
) -> Trades:
    """Trades of one pattern's confirmations (sorted by bar), one position at a time."""
    dur = DURATION[root]
    m = minutes
    nb = len(bars.cl)
    out_s: list[int] = []
    out_t: list[int] = []
    out_side: list[int] = []
    out_g: list[float] = []
    out_h: list[float] = []
    out_k: list[str] = []
    busy_until = -1
    for c in confs:
        if not entry_ok(c, bars, sessions, cap=cap):
            continue
        t = c.t
        tau = int(bars.ts_close[t])
        if tau < busy_until:
            continue
        s = int(bars.sess[t])
        e = int(np.searchsorted(m.ts, tau, side="right")) - 1
        if e < 0 or m.sess[e] != s:
            continue
        entry = float(m.cl[e])
        x_mod = _forced_minute(sessions, s, int(bars.close_mod[t]))
        f = int(np.searchsorted(m.ts, int(midnight[s]) + x_mod * _NS_MIN, side="left")) - 1
        tb = t + c.hold
        tsi = 1 << 62
        if tb < nb and bars.sess[tb] == s:
            tsi = int(np.searchsorted(m.ts, int(bars.ts_close[tb]), side="right")) - 1
        end = min(f, tsi)
        if end <= e:
            continue
        tick = float(sessions.tick[s])
        if hyp == "H1":
            side, stop_lv, lim_lv = c.d, c.stop, c.target
        else:
            side, stop_lv, lim_lv = -c.d, c.target, c.stop
        j = slice(e + 1, end + 1)
        lo, hi, op = m.lo[j], m.hi[j], m.op[j]
        n = end - e
        i_stop = n
        i_lim = n
        if not math.isnan(stop_lv):
            hit = lo <= stop_lv if side == 1 else hi >= stop_lv
            w = np.flatnonzero(hit)
            if len(w):
                i_stop = int(w[0])
        if not math.isnan(lim_lv):
            hit = hi >= lim_lv + tick if side == 1 else lo <= lim_lv - tick
            w = np.flatnonzero(hit)
            if len(w):
                i_lim = int(w[0])
        if i_stop < n and i_stop <= i_lim:
            o = float(op[i_stop])
            px = min(stop_lv, o) - tick if side == 1 else max(stop_lv, o) + tick
            idx, kind = e + 1 + i_stop, "stop"
        elif i_lim < n:
            px, idx, kind = lim_lv, e + 1 + i_lim, "target"
        else:
            px, idx = float(m.cl[end]), end
            kind = "time" if tsi <= f else "forced"
        busy_until = int(m.ts[idx]) + _NS_MIN
        out_s.append(s)
        out_t.append(t)
        out_side.append(side)
        out_g.append(side * (px / entry - 1.0) * 1e4 / dur)
        out_h.append((busy_until - tau - _NS_MIN) / _NS_MIN)
        out_k.append(kind)
    return Trades(
        sess=np.array(out_s, dtype=np.int64),
        t=np.array(out_t, dtype=np.int64),
        side=np.array(out_side, dtype=np.int64),
        gross_bp=np.array(out_g),
        hold_min=np.array(out_h),
        exit_kind=tuple(out_k),
    )


def daily(tr: Trades, n_sess: int, cost_bp: float) -> F64:
    """Daily P&L (yield bp) per session index: sum of gross - 2 x cost-per-order of its trades."""
    out = np.zeros(n_sess)
    np.add.at(out, tr.sess, tr.gross_bp - 2.0 * cost_bp)
    return out
