"""PAT-2 screener D: trade simulation on one-minute bars and the daily P&L of the multi-day book.

Fill rules (catalogue G5, G6; rulings R30-R36 in ``REPORT.md``):

- Entry: decide at the confirmation bar's close ``T``; fill at the close of the first one-minute bar
  of the same root that starts at or after ``T`` (skip if none within 30 minutes).
- Stop: checked from the minute after the fill; triggered when the minute trades at or through the
  stop; fills at the worse of the stop and the minute's open, plus one tick. Target: a resting
  limit, filled at the target only when the minute trades through it by one tick. Stop first when
  both happen in one minute.
- Time stop: decide at the close of bar ``t + hold``; fill like an entry. Forced exit at the 15:00
  mark of the contract's last front session (roll) or of the window's last session.
- H2 (fade) takes the opposite side with the H1 target as its stop and the H1 stop as its target.
- P&L: yield bp per USD 3k DV01 unit = side x price change x ``bp_per_point`` of the entry session.
  Marked to market at every 15:00 mark in between; each piece is booked on the session of its end
  minute (a session without a mark books on the next calendar session). One order at entry and one
  at exit, each charged on its session.
"""

# ruff: noqa: PLR0911
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
import numpy.typing as npt
from pat2d_data import Bars, Minutes, SessionInfo, tick_size
from pat2d_detect import RISK_CAP_ATR, Signal

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

_MIN_NS = 60_000_000_000
FILL_WAIT_NS = 30 * _MIN_NS
EPS = 1e-9


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """One root's minutes and calendars for one sample window."""

    m: Minutes
    info: SessionInfo
    bpp: FloatArray  # yield bp per price point, by session
    cal_days: tuple[date, ...]  # calendar rows: sessions in the window with a 15:00 mark
    sess_to_cal: IntArray  # session index -> calendar row (-1 outside the window)
    force_minute: IntArray  # session index -> forced-exit minute index
    first: date
    last: date


def make_book(m: Minutes, info: SessionInfo, bpp: FloatArray, first: date, last: date) -> Book:
    """Calendar and forced exits of the window ``first..last`` (sessions of ``m``)."""
    days = m.sessions
    in_win = np.array([first <= d <= last for d in days])
    marked = info.mark_minute >= 0
    cal_idx = np.flatnonzero(in_win & marked)
    cal_days = tuple(days[i] for i in cal_idx)
    sess_to_cal = np.full(len(days), -1, dtype=np.int64)
    pos = np.searchsorted(cal_idx, np.arange(len(days)), side="left")
    ok = in_win & (pos < len(cal_idx))
    sess_to_cal[ok] = pos[ok]
    last_sess = int(np.flatnonzero(in_win)[-1])
    last_min = np.full(len(days), -1, dtype=np.int64)
    np.maximum.at(last_min, m.sess, np.arange(len(m.sess), dtype=np.int64))
    force = np.full(len(days), -1, dtype=np.int64)
    for s in range(len(days)):
        e = (
            min(int(info.contract_last[s]), last_sess)
            if s <= last_sess
            else int(info.contract_last[s])
        )
        mk = int(info.mark_minute[e])
        force[s] = mk if mk >= 0 else int(last_min[e])
    return Book(
        m=m,
        info=info,
        bpp=bpp,
        cal_days=cal_days,
        sess_to_cal=sess_to_cal,
        force_minute=force,
        first=first,
        last=last,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One simulated trade (yield bp per USD 3k DV01 unit)."""

    t: int  # confirmation bar
    side: int
    i_in: int
    i_out: int
    px_in: float
    px_out: float
    gross_bp: float
    reason: str  # stop | target | time | force
    cal_in: int
    cal_out: int
    pieces: tuple[tuple[int, float], ...]  # (calendar row, gross bp)

    @property
    def hold_days(self) -> float:
        """Calendar rows spanned (0 = same session)."""
        return float(self.cal_out - self.cal_in)


def simulate_trade(
    g: Signal, bars: Bars, book: Book, *, side: int, stop: float, target: float
) -> Trade | None:
    """Simulate one trade of ``g`` on the minute bars; ``None`` if it cannot be entered."""
    m = book.m
    t_ns = int(bars.close_ns[g.t])
    i0 = int(np.searchsorted(m.ts_ns, t_ns, side="left"))
    if i0 >= len(m.ts_ns) or m.ts_ns[i0] - t_ns > FILL_WAIT_NS:
        return None
    s0 = int(m.sess[i0])
    if book.sess_to_cal[s0] < 0:
        return None
    i_force = int(book.force_minute[s0])
    if i_force <= i0:
        return None
    tb = g.t + g.hold
    i_time = len(m.ts_ns)
    if tb < len(bars) and bars.seg[tb] == bars.seg[g.t]:
        i_time = int(np.searchsorted(m.ts_ns, int(bars.close_ns[tb]), side="left"))
    i_end = min(i_time, i_force)
    tick = tick_size(m.root, m.sessions[s0])
    sl = slice(i0 + 1, i_end + 1)
    if side == 1:
        st = m.low[sl] <= stop + EPS
        tg = m.high[sl] >= target + tick - EPS
    else:
        st = m.high[sl] >= stop - EPS
        tg = m.low[sl] <= target - tick + EPS
    js = int(np.argmax(st)) if st.any() else 1 << 60
    jt = int(np.argmax(tg)) if tg.any() else 1 << 60
    if js <= jt and js < (1 << 60):
        i_out = i0 + 1 + js
        o = float(m.open[i_out])
        px_out = (min(stop, o) - tick) if side == 1 else (max(stop, o) + tick)
        reason = "stop"
    elif jt < (1 << 60):
        i_out = i0 + 1 + jt
        px_out = target
        reason = "target"
    else:
        i_out = i_end
        px_out = float(m.close[i_out])
        reason = "time" if i_end == i_time else "force"
    px_in = float(m.close[i0])
    bpp = float(book.bpp[s0])
    s1 = int(m.sess[i_out])
    pieces: list[tuple[int, float]] = []
    last_px = px_in
    for s in range(s0, s1 + 1):
        mk = int(book.info.mark_minute[s])
        if i0 < mk < i_out:
            px = float(m.close[mk])
            pieces.append((int(book.sess_to_cal[s]), side * (px - last_px) * bpp))
            last_px = px
    cal_out = int(book.sess_to_cal[s1])
    pieces.append((cal_out, side * (px_out - last_px) * bpp))
    return Trade(
        t=g.t,
        side=side,
        i_in=i0,
        i_out=i_out,
        px_in=px_in,
        px_out=px_out,
        gross_bp=side * (px_out - px_in) * bpp,
        reason=reason,
        cal_in=int(book.sess_to_cal[s0]),
        cal_out=cal_out,
        pieces=tuple(pieces),
    )


def tradable(g: Signal, eligible: npt.NDArray[np.bool_], bars: Bars, book: Book) -> str:
    """Why a confirmed signal is not traded ('' if it may be): before any price after the close."""
    if not eligible[g.t]:
        return "window"
    day = book.m.sessions[int(bars.sess[g.t])]
    if not book.first <= day <= book.last:
        return "sample"
    if not g.vol_ok:
        return "volume"
    if not (math.isfinite(g.stop) and math.isfinite(g.target)):
        return "no_level"
    risk = g.direction * (g.close - g.stop)
    if risk <= 0 or risk > RISK_CAP_ATR * g.atr + EPS:
        return "risk_cap"
    if g.direction * (g.target - g.close) <= 0:
        return "target_side"
    return ""


def run_setting(
    sigs: Sequence[Signal],
    eligible: npt.NDArray[np.bool_],
    bars: Bars,
    book: Book,
    hyp: str,
) -> list[Trade]:
    """Trades of one setting (one pattern, bar size, root, hypothesis), one position at a time."""
    out: list[Trade] = []
    busy_until = -1
    for g in sigs:
        if tradable(g, eligible, bars, book):
            continue
        if hyp == "H1":
            tr = simulate_trade(g, bars, book, side=g.direction, stop=g.stop, target=g.target)
        else:
            tr = simulate_trade(g, bars, book, side=-g.direction, stop=g.target, target=g.stop)
        if tr is None or tr.i_in <= busy_until:
            continue
        out.append(tr)
        busy_until = tr.i_out
    return out


def daily_series(trades: Sequence[Trade], n_days: int, order_cost_bp: float) -> FloatArray:
    """Daily net P&L (yield bp per USD 3k DV01) on the calendar, one order at entry and at exit."""
    x = np.zeros(n_days)
    for tr in trades:
        for row, v in tr.pieces:
            x[row] += v
        x[tr.cal_in] -= order_cost_bp
        x[tr.cal_out] -= order_cost_bp
    return x


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    n = len(x)
    if n < 3:
        return math.nan
    e = x - x.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s / n) if s > 0 else math.nan


def t_stats(x: FloatArray) -> tuple[float, float]:
    """NW t (lag 10) and the floored t (SE = max of iid, NW lag 10, NW lag 21; batch 19c)."""
    if len(x) < 3 or not np.any(x):
        return math.nan, math.nan
    mean = float(x.mean())
    se10 = nw_se(x, 10)
    se21 = nw_se(x, 21)
    iid = float(x.std(ddof=1)) / math.sqrt(len(x))
    floor = max(v for v in (iid, se10, se21) if math.isfinite(v))
    return (mean / se10 if se10 > 0 else math.nan), (mean / floor if floor > 0 else math.nan)
