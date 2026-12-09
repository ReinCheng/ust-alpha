"""PAT-2 part L3, screener F: CP21 (key-level breakout) and CP22 (failed breakout) on bars.

Rulings 13-21 of ``REPORT.md``. Bars are built per session from front one-minute bars and are
known at their nominal close; ATR (Wilder 14) and zigzag pivots run per contract segment and use
only bars up to the previous close; a decision at a bar close fills at the close of the next
minute; stops and targets run on one-minute bars from the minute after the fill.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Final

import data_f
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta.indicators import atr

type I64 = npt.NDArray[np.int64]
type F64 = npt.NDArray[np.float64]
type B = npt.NDArray[np.bool_]

SIZES: Final[dict[str, tuple[str, int]]] = {
    "5m": ("rth", 5),
    "15m": ("rth", 15),
    "30m": ("rth", 30),
    "60m": ("all", 60),
    "2h": ("all", 120),
    "4h": ("all", 240),
    "1d": ("daily", 0),
}
INTRADAY: Final = frozenset({"5m", "15m", "30m", "60m"})
K_ZZ: Final = 2.0
ATR_N: Final = 14
TIME_STOP: Final = 12
RISK_CAP: Final = 3.0
CP21_STOP_A: Final = 1.0
CP21_TARGET_R: Final = 2.0
CP22_EXC_A: Final = 1.0
CP22_K: Final = 3
PIVOT_AGE: Final = 5
MAX_FILL_GAP: Final = 5
_MIN_NS: Final = 60_000_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One bar series (all sessions, time order); prices in ticks."""

    size: str
    o: I64
    h: I64
    lo: I64
    c: I64
    sess: I64
    close_off: I64  # nominal close, session offset (minutes after 18:00 the day before)
    close_ns: I64  # nominal close, UTC ns
    seg: I64
    atr_prev: F64  # ATR of the bar before (NaN until 14 bars of the segment exist)
    sunday: B  # bar closes on a Sunday (New York)


def build_bars(m: data_f.Minutes, size: str) -> Bars:
    """Bars of ``size`` (``SIZES``) from front minutes; a bar never spans a session or a roll."""
    kind, width = SIZES[size]
    match kind:
        case "rth":
            sel = (m.off >= data_f.OFF_RTH_LO) & (m.off < data_f.OFF_RTH_HI)
            bucket = (m.off - data_f.OFF_RTH_LO) // width
            cl = np.minimum(data_f.OFF_RTH_LO + (bucket + 1) * width, data_f.OFF_RTH_HI)
        case "all":
            sel = m.off < data_f.OFF_DAY_END
            bucket = m.off // width
            cl = np.minimum((bucket + 1) * width, data_f.OFF_DAY_END)
        case _:
            sel = m.off < data_f.OFF_RTH_HI
            bucket = np.zeros_like(m.off)
            cl = np.full_like(m.off, data_f.OFF_RTH_HI)
    idx = np.flatnonzero(sel)
    s, bk = m.sess[idx], bucket[idx]
    change = np.r_[True, (s[1:] != s[:-1]) | (bk[1:] != bk[:-1])]
    first = np.flatnonzero(change)
    last = np.r_[first[1:] - 1, len(idx) - 1]
    fi, la = idx[first], idx[last]
    close_off = cl[fi]
    close_ns = m.ts_ns[fi] + (close_off - m.off[fi]) * _MIN_NS
    sess = m.sess[fi]
    seg = m.seg[sess]
    h = np.maximum.reduceat(m.h[idx], first)
    lo = np.minimum.reduceat(m.lo[idx], first)
    c = m.c[la]
    a_prev = np.full(len(fi), np.nan)
    for g in np.unique(seg):
        j = np.flatnonzero(seg == g)
        a = atr(h[j].astype(float), lo[j].astype(float), c[j].astype(float), ATR_N)
        a_prev[j[1:]] = a[:-1]
    days = pd.DatetimeIndex(close_ns, tz="UTC").tz_convert(data_f.NY)
    return Bars(
        size=size,
        o=m.o[fi],
        h=h,
        lo=lo,
        c=c,
        sess=sess,
        close_off=close_off,
        close_ns=close_ns,
        seg=seg,
        atr_prev=a_prev,
        sunday=np.asarray(days.dayofweek == 6),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Pivots:
    """Confirmed zigzag pivots in confirmation order."""

    idx: I64  # bar of the extreme
    known: I64  # bar on whose close the pivot is confirmed
    price: I64
    high: B


def zigzag(b: Bars, k: float = K_ZZ) -> Pivots:
    """ATR zigzag pivots (catalogue G1), confirmed causally; resets at each roll.

    A swing high is confirmed on the first later bar whose low is at least ``k`` x ATR(prev) below
    the running high; mirror for lows.
    """
    out: list[tuple[int, int, int, bool]] = []
    n = len(b.c)
    mode = 0
    hv = lv = 0
    hi_i = lo_i = 0
    for t in range(n):
        if t == 0 or b.seg[t] != b.seg[t - 1]:
            mode, hv, hi_i, lv, lo_i = 0, int(b.h[t]), t, int(b.lo[t]), t
            continue
        a = b.atr_prev[t]
        if mode >= 0 and b.h[t] > hv:
            hv, hi_i = int(b.h[t]), t
        if mode <= 0 and b.lo[t] < lv:
            lv, lo_i = int(b.lo[t]), t
        if not np.isfinite(a):
            continue
        top = mode >= 0 and hi_i < t and b.lo[t] <= hv - k * a
        bot = mode <= 0 and lo_i < t and b.h[t] >= lv + k * a
        if top and bot:  # undetermined start: the earlier extreme wins
            top = hi_i < lo_i
            bot = not top
        if top:
            out.append((hi_i, t, hv, True))
            mode = -1
            j = int(np.argmin(b.lo[hi_i + 1 : t + 1])) + hi_i + 1
            lv, lo_i = int(b.lo[j]), j
        elif bot:
            out.append((lo_i, t, lv, False))
            mode = 1
            j = int(np.argmax(b.h[lo_i + 1 : t + 1])) + lo_i + 1
            hv, hi_i = int(b.h[j]), j
    arr = np.array(out, dtype=np.int64).reshape(-1, 4)
    return Pivots(idx=arr[:, 0], known=arr[:, 1], price=arr[:, 2], high=arr[:, 3].astype(bool))


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """A confirmed setup at the close of bar ``bar`` (H1 geometry, prices in ticks)."""

    bar: int
    side: int  # +1 long, -1 short
    level: int
    stop: float
    target: float | None
    kind: str  # level type that fired (for counts)


@dataclass(slots=True)
class Counts:
    """Detection counts of one rule on one bar series (before any filter or return)."""

    detected: int = 0  # CP21 first closes beyond; CP22 pokes
    confirmed: int = 0  # CP21 = detected; CP22 failed pokes confirmed
    signals: int = 0  # after risk cap and conflicts
    by_kind: dict[str, int] = field(default_factory=dict)


def _session_ranges(b: Bars) -> list[tuple[int, int, int]]:
    ch = np.flatnonzero(np.r_[True, b.sess[1:] != b.sess[:-1]])
    st = np.r_[ch[1:], len(b.sess)]
    return [(int(b.sess[x]), int(x), int(y)) for x, y in zip(ch, st, strict=True)]


def _levels(row: pd.Series, ref_open: int) -> list[tuple[int, int, int, str]]:
    """(price, known offset, reference price, type) of discrete levels; equal prices once."""
    out: dict[int, tuple[int, int, int, str]] = {}
    for t in data_f.PRIOR_TYPES:
        v = row[t]
        if np.isfinite(v) and int(v) not in out:
            out[int(v)] = (int(v), 0, ref_open, t)
    if np.isfinite(row["on_last"]):
        for t in data_f.ON_TYPES:
            v = row[t]
            if np.isfinite(v) and int(v) not in out:
                out[int(v)] = (int(v), data_f.OFF_RTH_LO, int(row["on_last"]), t)
    return list(out.values())


def cp21(b: Bars, table: pd.DataFrame, grid: int) -> tuple[list[Signal], Counts]:
    """CP21 signals (H1 geometry) and counts on one bar series (rulings 15-16)."""
    sigs: list[Signal] = []
    cnt = Counts()
    for s, x, y in _session_ranges(b):
        row = table.iloc[s]
        ref = int(b.o[x])
        ok = ~b.sunday[x:y]
        c = b.c[x:y]
        cand: dict[int, list[tuple[int, int, str]]] = {}
        for lv, known, rf, typ in _levels(row, ref):
            if rf == lv:
                continue
            side = 1 if rf < lv else -1
            hit = ok & (b.close_off[x:y] > known) & (side * (c - lv) >= 1)
            j = np.flatnonzero(hit)
            if len(j):
                cand.setdefault(int(j[0]), []).append((side, lv, typ))
        up, dn = ref, ref
        for j in np.flatnonzero(ok):
            cj = int(c[j])
            top = ((cj - 1) // grid) * grid
            if top > up:
                cand.setdefault(int(j), []).append((1, top, "ROUND"))
            bot = -((-(cj + 1)) // grid) * grid
            if bot < dn:
                cand.setdefault(int(j), []).append((-1, bot, "ROUND"))
            up, dn = max(up, cj - 1), min(dn, cj + 1)
        for j, lst in sorted(cand.items()):
            cnt.detected += len(lst)
            cnt.confirmed += len(lst)
            for _, _, typ in lst:
                cnt.by_kind[typ] = cnt.by_kind.get(typ, 0) + 1
            sides = {sd for sd, _, _ in lst}
            if len(sides) > 1:
                continue
            side = sides.pop()
            lv, typ = min(((v, t) for _, v, t in lst), key=lambda q: abs(int(c[j]) - q[0]))
            i = x + j
            a = b.atr_prev[i]
            if not np.isfinite(a):
                continue
            stop = lv - side * CP21_STOP_A * a
            r = side * (int(b.c[i]) - stop)
            if r <= 0 or r > RISK_CAP * a:
                continue
            sigs.append(
                Signal(
                    bar=i,
                    side=side,
                    level=lv,
                    stop=stop,
                    target=int(b.c[i]) + side * CP21_TARGET_R * r,
                    kind=typ,
                )
            )
            cnt.signals += 1
    return sigs, cnt


@dataclass(frozen=True, slots=True, kw_only=True)
class _Setup:
    level: int
    side: int  # side of the H1 trade: -1 fades a poke above, +1 a poke below
    poke: int  # bar index of the poke
    end: int  # last bar index (exclusive) the setup may use
    kind: str


def _resolve(b: Bars, st: _Setup) -> tuple[int, int] | None:
    """(confirmation bar, extreme) of a CP22 setup, or None if void or expired (ruling 17)."""
    a = b.atr_prev[st.poke]
    if not np.isfinite(a):
        return None
    for i in range(st.poke, min(st.poke + CP22_K + 1, st.end)):
        if b.sunday[i]:
            continue
        if st.side < 0:  # poke above a level: running high
            ext = int(b.h[st.poke : i + 1].max())
            excursion = ext - st.level
        else:
            ext = int(b.lo[st.poke : i + 1].min())
            excursion = st.level - ext
        if excursion > CP22_EXC_A * a:
            return None
        if st.side * (int(b.c[i]) - st.level) >= 1:
            return i, ext
    return None


def _session_setups(b: Bars, table: pd.DataFrame, grid: int) -> list[_Setup]:
    out: list[_Setup] = []
    for s, x, y in _session_ranges(b):
        row = table.iloc[s]
        ref = int(b.o[x])
        ok = ~b.sunday[x:y]
        h, lo = b.h[x:y], b.lo[x:y]
        lv_list = [(lv, k, rf, t) for lv, k, rf, t in _levels(row, ref) if rf != lv]
        cmax = np.maximum.accumulate(np.where(ok, h, np.iinfo(np.int64).min))
        cmin = np.minimum.accumulate(np.where(ok, lo, np.iinfo(np.int64).max))
        top = int(cmax[-1]) - 1
        bottom = int(cmin[-1]) + 1
        lv_list += [(g, 0, ref, "ROUND") for g in range((ref // grid + 1) * grid, top + 1, grid)]
        first_dn = ((ref - 1) // grid) * grid
        lv_list += [(g, 0, ref, "ROUND") for g in range(first_dn, bottom - 1, -grid)]
        for lv, known, rf, typ in lv_list:
            after = ok & (b.close_off[x:y] > known)
            if rf < lv:
                j = np.flatnonzero(after & (h >= lv + 1))
                side = -1
            else:
                j = np.flatnonzero(after & (lo <= lv - 1))
                side = 1
            if len(j):
                out.append(_Setup(level=lv, side=side, poke=x + int(j[0]), end=y, kind=typ))
    return out


def _pivot_setups(b: Bars, pv: Pivots) -> list[_Setup]:
    out: list[_Setup] = []
    last = np.r_[b.seg[1:] != b.seg[:-1], True]
    seg_end = np.flatnonzero(last)[np.searchsorted(np.flatnonzero(last), np.arange(len(b.c)))] + 1
    for want_high in (True, False):
        sel = np.flatnonzero(pv.high == want_high)
        for n, k in enumerate(sel):
            nxt = int(pv.known[sel[n + 1]]) if n + 1 < len(sel) else len(b.c)
            start = max(int(pv.known[k]) + 1, int(pv.idx[k]) + PIVOT_AGE)
            seg = b.seg[pv.idx[k]]
            stop = min(nxt, len(b.c))
            if start >= stop:
                continue
            rng = np.arange(start, stop)
            rng = rng[(b.seg[rng] == seg) & ~b.sunday[rng]]
            p = int(pv.price[k])
            hit = rng[b.h[rng] >= p + 1] if want_high else rng[b.lo[rng] <= p - 1]
            if len(hit):
                out.append(
                    _Setup(
                        level=p,
                        side=-1 if want_high else 1,
                        poke=int(hit[0]),
                        end=int(seg_end[hit[0]]),
                        kind="PIVOT",
                    )
                )
    return out


def _target(b: Bars, pv: Pivots, i: int, side: int) -> float | None:
    """Most recent confirmed opposite pivot known by bar ``i``, if on the profit side."""
    want_high = side > 0  # a long fade targets the last swing high
    sel = np.flatnonzero((pv.high == want_high) & (pv.known <= i) & (b.seg[pv.idx] == b.seg[i]))
    if not len(sel):
        return None
    p = float(pv.price[sel[-1]])
    return p if side * (p - float(b.c[i])) >= 1 else None


def cp22(b: Bars, table: pd.DataFrame, grid: int, pv: Pivots) -> tuple[list[Signal], Counts]:
    """CP22 signals (H1 = fade the failed poke) and counts on one bar series (ruling 17)."""
    cnt = Counts()
    found: dict[int, list[tuple[_Setup, int]]] = {}
    for st in [*_session_setups(b, table, grid), *_pivot_setups(b, pv)]:
        cnt.detected += 1
        res = _resolve(b, st)
        if res is None:
            continue
        cnt.confirmed += 1
        cnt.by_kind[st.kind] = cnt.by_kind.get(st.kind, 0) + 1
        found.setdefault(res[0], []).append((st, res[1]))
    sigs: list[Signal] = []
    for i, lst in sorted(found.items()):
        if len({st.side for st, _ in lst}) > 1:
            continue
        st, ext = min(lst, key=lambda q: abs(int(b.c[i]) - q[0].level))
        a = b.atr_prev[i]
        stop = ext - st.side * 1.0
        r = st.side * (int(b.c[i]) - stop)
        if not np.isfinite(a) or r <= 0 or r > RISK_CAP * a:
            continue
        sigs.append(
            Signal(
                bar=i,
                side=st.side,
                level=st.level,
                stop=stop,
                target=_target(b, pv, i, st.side),
                kind=st.kind,
            )
        )
        cnt.signals += 1
    return sigs, cnt


# ---------------------------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One simulated trade (prices in ticks, gross in yield bp)."""

    entry_sess: int
    exit_sess: int
    side: int
    entry: int
    exit: float
    gross_bp: float
    minutes: int
    reason: str
    exit_ns: int  # close time of the exit minute, UTC ns


@dataclass(frozen=True, slots=True, kw_only=True)
class Env:
    """What the simulator needs besides the bars."""

    m: data_f.Minutes
    table: pd.DataFrame
    fomc: dict[date, int]
    auctions: frozenset[date]
    quiet: bool
    first_entry_sess: int = 0  # entries only on sessions from this index (stage 2 lookback)


def _allowed(b: Bars, i: int, env: Env) -> bool:
    s = int(b.sess[i])
    row = env.table.iloc[s]
    if s < env.first_entry_sess or not row["full"] or row["roll_skip"] or b.sunday[i]:
        return False
    co = int(b.close_off[i])
    if b.size == "1d":
        ok = co == data_f.OFF_RTH_HI
    else:
        ok = data_f.OFF_RTH_LO <= co <= data_f.OFF_ENTRY_HI
    if ok and env.quiet:
        ok = all(
            not (w0 <= co < w1)
            for w0, w1 in data_f.blocked_offs(env.m.dates[s], env.fomc, env.auctions)
        )
    return bool(ok)


def _minute_at(m: data_f.Minutes, sess: int, off: int) -> int:
    """Index of the first minute with key >= (sess, off); len(m.key) if none."""
    return int(np.searchsorted(m.key, sess * 4096 + off, side="left"))


def _last_before(m: data_f.Minutes, sess: int, off: int) -> int:
    """Index of the last minute of ``sess`` starting before ``off`` (its close is <= off)."""
    return int(np.searchsorted(m.key, sess * 4096 + off, side="left")) - 1


def _forced_exit(b: Bars, i: int, fill: int, env: Env) -> int:
    m = env.m
    s = int(b.sess[i])
    cands = [len(m.c) - 1]
    if b.size in INTRADAY:
        cands.append(_last_before(m, s, data_f.OFF_FLAT))
        if env.quiet:
            starts = [
                w0
                for w0, _ in data_f.blocked_offs(m.dates[s], env.fomc, env.auctions)
                if w0 > int(b.close_off[i])
            ]
            if starts:
                cands.append(_last_before(m, s, min(starts)))
    else:
        seg = m.seg[s]
        last_sess = int(np.flatnonzero(m.seg == seg)[-1])
        cands.append(_last_before(m, last_sess, data_f.OFF_RTH_HI))
    return max(min(cands), fill)


def simulate(b: Bars, sig: Signal, env: Env, *, fade: bool) -> Trade | None:
    """Simulate one H1 (``fade=False``) or H2 (``fade=True``, opposite with swapped exits) trade."""
    m = env.m
    s = int(b.sess[sig.bar])
    f = _minute_at(m, s, int(b.close_off[sig.bar]))
    if f >= len(m.c) or m.sess[f] != s or m.off[f] - b.close_off[sig.bar] > MAX_FILL_GAP:
        return None
    side, stop, target = sig.side, sig.stop, sig.target
    if fade:
        side, stop, target = -side, target, sig.stop
    stop_t = None if stop is None else float(np.round(stop))
    tgt_t = None if target is None else float(np.round(target))
    end = _forced_exit(b, sig.bar, f, env)
    reason = "forced"
    ts_bar = sig.bar + TIME_STOP
    if ts_bar < len(b.c) and b.seg[ts_bar] == b.seg[sig.bar]:
        e = _minute_at(m, int(b.sess[ts_bar]), int(b.close_off[ts_bar]))
        if e < end:
            end, reason = max(e, f), "time"
    entry = int(m.c[f])
    px = float(m.c[end])
    if end > f:
        sl = slice(f + 1, end + 1)
        hi, lo, op = m.h[sl], m.lo[sl], m.o[sl]
        hs = (
            np.zeros(len(hi), bool)
            if stop_t is None
            else (lo <= stop_t if side > 0 else hi >= stop_t)
        )
        ht = (
            np.zeros(len(hi), bool)
            if tgt_t is None
            else (hi >= tgt_t + 1 if side > 0 else lo <= tgt_t - 1)
        )
        any_hit = hs | ht
        if any_hit.any():
            j = int(np.argmax(any_hit))
            end = f + 1 + j
            if hs[j] and stop_t is not None:
                px = (
                    (min(stop_t, float(op[j])) - 1) if side > 0 else (max(stop_t, float(op[j])) + 1)
                )
                reason = "stop"
            elif tgt_t is not None:
                px, reason = tgt_t, "target"
    gross = side * (px / entry - 1.0) * 1e4 / data_f.DURATION[m.root]
    return Trade(
        entry_sess=s,
        exit_sess=int(m.sess[end]),
        side=side,
        entry=entry,
        exit=px,
        gross_bp=gross,
        minutes=int((m.ts_ns[end] - m.ts_ns[f]) // _MIN_NS),
        reason=reason,
        exit_ns=int(m.ts_ns[end]) + _MIN_NS,
    )


def run_setting(b: Bars, sigs: Sequence[Signal], env: Env, *, fade: bool) -> list[Trade]:
    """Trades of one setting: eligible signals in time order, one position at a time."""
    out: list[Trade] = []
    free_ns = -1
    for sg in sigs:
        if b.close_ns[sg.bar] < free_ns or not _allowed(b, sg.bar, env):
            continue
        tr = simulate(b, sg, env, fade=fade)
        if tr is None:
            continue
        out.append(tr)
        free_ns = tr.exit_ns
    return out
