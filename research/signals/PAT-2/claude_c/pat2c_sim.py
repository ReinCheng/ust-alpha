"""PAT-2 screener C: entry windows, one-minute trade simulation and daily P&L on 15:00 marks.

- **Entries** (catalogue 3.3, multi-session book): 2 h and 4 h decisions at bar ends inside
  08:20-14:30 New York on the session date and outside the quiet windows (08:00-09:00, 09:30-10:30,
  coupon-auction days 12:30-13:30, FOMC days from min(13:30, statement - 30 min)); daily decisions
  at the 15:00 mark except on FOMC statement days. No entry on a session without a 15:00 mark
  (holidays, early closes), on the last two sessions of a contract before a roll, or on the first
  session of the new contract.
- **Fill**: the close of the first one-minute bar starting at or after the decision (within 5
  minutes, same session). Stops run on one-minute bars and fill at the worse of the stop and the
  minute's open, plus one tick (stops and targets sit on the tick grid, rounded away from the
  entry); a target is a resting limit filled at its price only if the minute
  trades through it by one tick; a stop and a target in the same minute: the stop. Time stop:
  market exit at the first minute after the close of bar t + lt. Rolls: every position is closed
  at the 15:00 mark of the contract's last front session; the window's last mark closes the rest.
- **One position per setting** (pattern x bar size x contract x hypothesis): a signal is skipped
  while that setting holds a position (catalogue G7).
- **P&L**: yield bp per USD 3k DV01 unit = price points x ``bp_per_point`` of the session (RISK-1
  DV01 from ``ustalpha.screen.marks``, dated before the session). A trade is marked at every 15:00
  mark it spans; each piece is booked on the session whose mark ends it. Costs per order (desk-v1
  at USD 3k DV01; desk-v2 flat), booked on the entry and the exit session.
"""

import math
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from pat2c_bars import MIN_NS, Bars, BoolArr, FloatArr, IntArr, Marks, Minutes, day_int
from pat2c_detect import Signal

ENTRY_LO: Final = 8 * 60 + 20
ENTRY_HI: Final = 14 * 60 + 30
SAME_DAY_OFF: Final = 14 * 60  # bar ends at least 14 h after the 18:00 open lie on the session date
DAILY_WINDOWS: Final = ((8 * 60, 9 * 60), (9 * 60 + 30, 10 * 60 + 30))
AUCTION_WINDOW: Final = (12 * 60 + 30, 13 * 60 + 30)
FOMC_FROM: Final = 13 * 60 + 30
FOMC_LEAD: Final = 30
FILL_MAX_NS: Final = 5 * MIN_NS
RISK_CAP_ATR: Final = 3.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """FOMC block start (New York minute) per statement day and coupon-auction days."""

    fomc_from: dict[int, int]
    auctions: frozenset[int]


def _hhmm(s: str) -> int:
    t = time.fromisoformat(s.strip())
    return t.hour * 60 + t.minute


def load_calendar(repo: Path) -> Calendar:
    """Calendars from ``configs/calendars`` (FOMC statements and note/bond auctions)."""
    fomc = pd.read_csv(repo / "configs" / "calendars" / "fomc_events.csv", dtype=str)
    auc = pd.read_csv(
        repo / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv",
        dtype=str,
        usecols=["auction_date"],
    )
    ff: dict[int, int] = {}
    for d, st in zip(fomc["date"], fomc["statement_et"], strict=True):
        k = day_int(date.fromisoformat(d))
        start = min(FOMC_FROM, _hhmm(st) - FOMC_LEAD)
        ff[k] = min(start, ff.get(k, 24 * 60))
    days = frozenset(day_int(date.fromisoformat(d)) for d in auc["auction_date"])
    return Calendar(fomc_from=ff, auctions=days)


def blocked(cal: Calendar, day: int, minute: int) -> bool:
    """True when ``minute`` (New York) of ``day`` lies in a quiet window (half-open)."""
    wins = list(DAILY_WINDOWS)
    if day in cal.auctions:
        wins.append(AUCTION_WINDOW)
    if day in cal.fomc_from:
        wins.append((cal.fomc_from[day], 24 * 60))
    return any(a <= minute < b for a, b in wins)


def roll_block(m: Minutes) -> set[int]:
    """Sessions without entries: the last two of a contract before a roll and the first after."""
    out: set[int] = set()
    for k in range(int(m.seg.max()) + 1):
        sess = np.unique(m.sess[m.seg == k])
        if m.seg_roll[k]:
            out.update(int(x) for x in sess[-2:])
        if k > 0:
            out.add(int(sess[0]))
    return out


def entry_ok(b: Bars, marks: Marks, cal: Calendar, block: set[int]) -> BoolArr:
    """Per bar: may a confirmation at this bar's close be entered (module docstring)."""
    has_mark = np.isin(b.sess, marks.sess)
    free = ~np.isin(b.sess, np.fromiter(block, dtype=np.int64, count=len(block)))
    if b.size == "1d":
        fomc = np.isin(b.sess, np.fromiter(cal.fomc_from, dtype=np.int64, count=len(cal.fomc_from)))
        return has_mark & free & ~fomc
    clock = (b.end_mod >= ENTRY_LO) & (b.end_mod <= ENTRY_HI) & (b.end_off >= SAME_DAY_OFF)
    quiet = np.array(
        [not blocked(cal, int(s), int(mm)) for s, mm in zip(b.sess, b.end_mod, strict=True)]
    )
    return has_mark & free & clock & quiet


def risk_ok(s: Signal) -> bool:
    """Structural stop on the loss side of the confirmation close and within 3 ATR of it."""
    if not (math.isfinite(s.stop) and math.isfinite(s.atr)):
        return False
    side = s.d * (s.close - s.stop) > 0
    return side and abs(s.close - s.stop) <= RISK_CAP_ATR * s.atr


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One simulated trade (prices in points; times UTC ns)."""

    cp: str
    hyp: str
    t: int
    d: int
    entry_min: int
    exit_min: int
    entry_ns: int
    exit_ns: int
    entry_px: float
    exit_px: float
    reason: str


def hypothesis_levels(s: Signal, hyp: str) -> tuple[int, float, float]:
    """Direction, stop and target of a signal under H1 (follow) or H2 (fade, levels swapped).

    H2 enters the other way at the same time; its stop is H1's target (no stop if H1 has none) and
    its target is H1's stop. A target on the wrong side of the confirmation close is dropped.
    """
    if hyp == "H1":
        d, stop, tgt = s.d, s.stop, s.target
    elif hyp == "H2":
        d, stop, tgt = -s.d, s.target, s.stop
    else:
        msg = f"unknown hypothesis {hyp!r}"
        raise ValueError(msg)
    if math.isfinite(tgt) and d * (tgt - s.close) <= 0:
        tgt = math.nan
    if math.isfinite(stop) and d * (s.close - stop) <= 0:
        stop = math.nan
    return d, stop, tgt


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Sessions ``start..end`` (day_int, inclusive)."""

    start: int
    end: int


def segment_exit_minutes(m: Minutes, marks: Marks, w: Window) -> dict[int, int]:
    """Per segment: minute index of its last 15:00 mark inside the window (roll or window end)."""
    out: dict[int, int] = {}
    inside = marks.sess <= w.end
    for seg, minute in zip(marks.seg[inside], marks.minute[inside], strict=True):
        out[int(seg)] = int(minute)
    return out


def simulate(  # noqa: PLR0917  (one setting's inputs, all required)
    sigs: list[Signal], b: Bars, m: Minutes, marks: Marks, ok: BoolArr, hyp: str, w: Window
) -> list[Trade]:
    """Trades of one setting (module docstring). ``sigs`` must be one pattern of one bar size."""
    seg_exit = segment_exit_minutes(m, marks, w)
    seg_last_bar = {
        seg: z - 1 for seg, (_, z) in zip(np.unique(b.seg), b.seg_bounds(), strict=True)
    }
    out: list[Trade] = []
    busy_until = -1
    for s in sigs:
        if not (ok[s.t] and risk_ok(s)):
            continue
        seg = int(b.seg[s.t])
        ie = int(np.searchsorted(m.ts, b.end_ns[s.t], side="left"))
        if ie >= len(m.ts) or m.seg[ie] != seg or m.sess[ie] != b.sess[s.t]:
            continue
        if m.ts[ie] - b.end_ns[s.t] > FILL_MAX_NS:
            continue
        entry_ns = int(m.ts[ie]) + MIN_NS
        k_entry = int(np.searchsorted(marks.ns, entry_ns, side="left"))
        if k_entry >= len(marks.ns) or not (w.start <= marks.sess[k_entry] <= w.end):
            continue
        if entry_ns <= busy_until or seg not in seg_exit or ie >= seg_exit[seg]:
            continue
        cap = seg_exit[seg]
        tb = s.t + s.lt
        if tb > seg_last_bar[seg]:
            i_end = cap
        else:
            i_end = min(int(np.searchsorted(m.ts, b.end_ns[tb], side="left")), cap)
        d, stop, tgt = hypothesis_levels(s, hyp)
        tick = float(m.seg_tick[seg])
        stop, tgt = on_grid(stop, -d, tick), on_grid(tgt, d, tick)
        ix, px, reason = exit_scan(m, ie, i_end, d, stop, tgt, tick)
        exit_ns = int(m.ts[ix]) + MIN_NS
        out.append(
            Trade(
                cp=s.cp,
                hyp=hyp,
                t=s.t,
                d=d,
                entry_min=ie,
                exit_min=ix,
                entry_ns=entry_ns,
                exit_ns=exit_ns,
                entry_px=float(m.c[ie]),
                exit_px=px,
                reason=reason,
            )
        )
        busy_until = exit_ns
    return out


def on_grid(px: float, side: int, tick: float) -> float:
    """Round a stop or target to the contract's tick grid, away from the entry (``side`` +1: up)."""
    if not math.isfinite(px):
        return px
    k = px / tick
    return (math.ceil(k - 1e-9) if side == 1 else math.floor(k + 1e-9)) * tick


def exit_scan(  # noqa: PLR0917  (a scan's inputs, all required)
    m: Minutes, ie: int, i_end: int, d: int, stop: float, tgt: float, tick: float
) -> tuple[int, float, str]:
    """First stop or target hit on minutes ie+1..i_end, else the close of minute i_end."""
    sl = slice(ie + 1, i_end + 1)
    hi, lo, op = m.h[sl], m.lo[sl], m.o[sl]
    n = len(hi)
    big = n + 1
    if math.isfinite(stop):
        hit = lo <= stop if d == 1 else hi >= stop
        i_s = int(np.argmax(hit)) if hit.any() else big
    else:
        i_s = big
    if math.isfinite(tgt):
        hit = hi >= tgt + tick if d == 1 else lo <= tgt - tick
        i_t = int(np.argmax(hit)) if hit.any() else big
    else:
        i_t = big
    if i_s < big and i_s <= i_t:
        fill = (min(stop, op[i_s]) - tick) if d == 1 else (max(stop, op[i_s]) + tick)
        return ie + 1 + i_s, float(fill), "stop"
    if i_t < big:
        return ie + 1 + i_t, float(tgt), "target"
    return i_end, float(m.c[i_end]), "time"


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """Daily P&L of one setting on the root's marks: gross and order counts per mark."""

    gross_bp: FloatArr
    orders: FloatArr
    trade_gross_bp: FloatArr
    trade_marks: IntArr  # sessions spanned per trade (marks crossed)
    trade_entry_mark: IntArr


def book(trades: list[Trade], marks: Marks, bpp: FloatArr) -> Booked:
    """Book trades on 15:00 marks (yield bp per USD 3k DV01 unit, before costs)."""
    n = len(marks.ns)
    gross = np.zeros(n)
    orders = np.zeros(n)
    tg = np.zeros(len(trades))
    tm = np.zeros(len(trades), dtype=np.int64)
    te = np.zeros(len(trades), dtype=np.int64)
    for j, tr in enumerate(trades):
        k0 = int(np.searchsorted(marks.ns, tr.entry_ns, side="left"))
        k1 = int(np.searchsorted(marks.ns, tr.exit_ns, side="left"))
        if k1 >= n:
            msg = "a trade exits after the last mark"
            raise ValueError(msg)
        prev = tr.entry_px
        total = 0.0
        for k in range(k0, k1):
            g = tr.d * (marks.px[k] - prev) * bpp[k]
            gross[k] += g
            total += g
            prev = marks.px[k]
        g = tr.d * (tr.exit_px - prev) * bpp[k1]
        gross[k1] += g
        total += g
        orders[k0] += 1
        orders[k1] += 1
        tg[j], tm[j], te[j] = total, k1 - k0, k0
    return Booked(
        gross_bp=gross, orders=orders, trade_gross_bp=tg, trade_marks=tm, trade_entry_mark=te
    )


def bpp_on_marks(marks: Marks, bpp_by_day: pd.Series) -> FloatArr:
    """Yield bp per price point on each mark's session (forward-filled over missing days)."""
    days = pd.Index([pd.Timestamp(np.datetime64(int(k), "D")).date() for k in marks.sess])
    s = bpp_by_day.reindex(bpp_by_day.index.union(days)).sort_index().ffill().bfill()
    out = s.reindex(days).to_numpy(dtype=float)
    if not np.isfinite(out).all():
        msg = "missing yield conversion on some sessions"
        raise ValueError(msg)
    return out
