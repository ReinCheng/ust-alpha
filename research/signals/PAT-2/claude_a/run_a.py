"""PAT-2 screener A: chart patterns CP01-CP24 on 5/15/30/60-minute bars (intraday book).

Rules: ``research/signals/PAT-2/README.md`` and ``research/lit/technical_analysis/
pattern_rules_catalogue_2026-12-08.md`` sections 1-3, default parameters only. Rulings where the
texts are silent are numbered in ``REPORT.md`` (R1, R2, ...) and cited in comments here.

Steps (each a sub-command; run from the repo root):

- ``detect``  causal bars, pivots and pattern confirmations for 2010-2018 (development); writes
  ``counts.csv`` (detected / confirmed / eligible per pattern, bar size and contract). No return.
- ``plots``   ten sampled ZN geometry plots per pattern (one PNG per pattern, bars up to the
  confirmation bar only). No return.
- ``stage1``  trades, daily net, Romano-Wolf / SPA / BH over the ZN family (development).
- ``stage2``  2019-2024 for the stage-2 settings only (validation 2019-2022, recent 2023-2024).
- ``diag``    LMW Kolmogorov-Smirnov, post-confirmation volatility and volume (ZN, development).
- ``sens``    the catalogue's "no risk cap" alternative for the blocked patterns (reported only).
- ``finish``  ``results.json`` and ``trials.jsonl`` from the step outputs.

Environment: ``USTALPHA_DATA_DIR`` (data tree, read-only), ``PAT2A_CACHE`` (scratch directory
for intermediate files, outside the repo), ``PAT2A_DESK_V2_BP`` (desk-v2 cost per order in yield
bp; private, never written to a committed file). Units: prices in points, returns in yield bp
(``gross_bp = side x (exit / entry - 1) x 1e4 / duration``), sizes USD 3k DV01 per order.
"""

# ruff: noqa: N803, N806, PLR0911, PLR0912, PLR0915, PLR0917
# (pattern detectors are long state machines written to mirror the catalogue text)

import hashlib
import itertools
import json
import math
import os
import pickle
import sys
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as sst

from ustalpha.cashrv.cards import se_floor
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.ta.stats import family_test, nw_t

type F64 = npt.NDArray[np.float64]
type I64 = npt.NDArray[np.int64]
type B1 = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
MIN: Final = 60_000_000_000
SEAL: Final = date(2025, 1, 1)
DEV: Final = (date(2010, 6, 7), date(2018, 12, 31))
VAL: Final = (date(2019, 1, 1), date(2022, 12, 31))
REC: Final = (date(2023, 1, 1), date(2024, 12, 31))
ROOTS: Final = ("ZN", "ZT", "ZF", "ZB", "UB")
REPLICATION: Final = ("ZT", "ZF", "ZB", "UB")
BARS: Final = (5, 15, 30, 60)
TICK: Final = {"ZT": 1 / 256, "ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
DURATION: Final = {"ZT": 1.9, "ZF": 4.4, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}  # R13
ROUND_GRID: Final = {"ZT": 0.125, "ZF": 0.25, "ZN": 0.5, "ZB": 1.0, "UB": 1.0}
PATTERNS: Final = tuple(f"CP{i:02d}" for i in range(1, 25))
HYPS: Final = ("H1", "H2")
RUN_ID: Final = "claude-r0-20261208"
K_DEC: Final = 3.0  # USD k DV01 per order (decision size)

# common machinery defaults (catalogue section 1)
K_ZZ: Final = 2.0
ATR_N: Final = 14
TAU_TOUCH: Final = 0.25
WHITE: Final = 0.6
POKES: Final = 1
RISK_CAP: Final = 3.0
RVOL_MIN: Final = 1.5
TS_MIN, TS_MAX = 6, 78
MIN_ELIG: Final = 20  # R21: eligible development confirmations for a "best by t" pick
OPEN_LO, OPEN_HI, FLAT_AT = 500, 870, 895  # 08:20, 14:30, 14:55 New York minutes
RTH_LO, RTH_HI = 500, 900  # 08:20 .. 15:00
VOL_ON: Final = frozenset({"CP02", "CP11", "CP12", "CP16"})  # plus CP19 breakaway (per record)
PRECEDENCE: Final = ("CP01", "CP02", "CP05", "CP06", "CP03", "CP04", "CP23")  # G7 order (R9)


def data_dir() -> Path:
    """Data tree root (``USTALPHA_DATA_DIR`` or the repo's ``data``)."""
    return Path(os.environ.get("USTALPHA_DATA_DIR") or DATA_DIR)


def cache_dir() -> Path:
    """Scratch directory for intermediate files (never inside the repo)."""
    p = os.environ.get("PAT2A_CACHE")
    if not p:
        msg = "set PAT2A_CACHE to a scratch directory outside the repository"
        raise RuntimeError(msg)
    out = Path(p)
    if out.resolve().is_relative_to(REPO_ROOT):
        msg = "PAT2A_CACHE must lie outside the repository"
        raise RuntimeError(msg)
    out.mkdir(parents=True, exist_ok=True)
    return out


# =============================================================================================
# Data: one-minute front bars, bars, sessions, calendars
# =============================================================================================


class SealError(ValueError):
    """A row dated on or after the shared seal (2025-01-01) was requested or read."""


@dataclass(slots=True, kw_only=True)
class Minutes:
    """One root's front-contract one-minute bars, time-sorted (``start`` = bar start, UTC ns)."""

    root: str
    start: I64
    o: F64
    h: F64
    lo: F64
    c: F64
    v: F64
    sess: I64  # index into ``sessions``
    contract: I64
    mod: I64  # New York minute of day of the bar start
    on_day: B1  # New York date of the start equals the session date
    sessions: list[date]


def front_map(root: str) -> dict[date, int]:
    """Session date -> front contract (by volume) from ``rolls_volume.parquet``."""
    r = pd.read_parquet(data_dir() / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[(r["root"] == root) & r["front_id"].notna()]
    days = pd.DatetimeIndex(r["session_date"]).date
    return {d: int(f) for d, f in zip(days, r["front_id"].to_numpy(), strict=True)}


def load_minutes(root: str, years: Sequence[int]) -> Minutes:
    """Front one-minute bars of ``root`` for the given calendar-year partitions.

    Raises:
        SealError: a year >= 2025 is asked for, or a loaded session is >= 2025-01-01.
        ValueError: no file or no row.
    """
    if any(y >= SEAL.year for y in years):
        msg = f"years {list(years)} reach the sealed holdout"
        raise SealError(msg)
    base = data_dir() / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    files = [p for y in years for p in sorted((base / f"year={y}").glob("*.parquet"))]
    if not files:
        msg = f"no minute files for {root} {years}"
        raise ValueError(msg)
    cols = ["ts_event", "instrument_id", "open", "high", "low", "close", "volume", "session_date"]
    df = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    fm = front_map(root)
    want = df["session_date"].map(fm)
    keep = want.notna().to_numpy() & (
        df["instrument_id"].to_numpy(dtype=np.int64) == want.fillna(-1).to_numpy(dtype=np.int64)
    )
    df = df.loc[keep].sort_values("ts_event", kind="stable").reset_index(drop=True)
    if df.empty:
        msg = f"no front rows for {root}"
        raise ValueError(msg)
    if max(df["session_date"]) >= SEAL:
        msg = "a loaded session is in the sealed holdout"
        raise SealError(msg)
    ts = pd.DatetimeIndex(df["ts_event"])
    if str(ts.tz) != "UTC":
        msg = "ts_event must be UTC"
        raise ValueError(msg)
    ny = ts.tz_convert(NY)
    sessions = sorted(set(df["session_date"]))
    sidx = {d: i for i, d in enumerate(sessions)}
    ny_day = np.asarray(ny.tz_localize(None).normalize().date, dtype=object)
    sd = df["session_date"].to_numpy(dtype=object)
    start = ts.as_unit("ns").asi8.astype(np.int64)
    if (np.diff(start) <= 0).any():
        msg = "duplicate or unsorted minutes"
        raise ValueError(msg)
    return Minutes(
        root=root,
        start=start,
        o=df["open"].to_numpy(dtype=float),
        h=df["high"].to_numpy(dtype=float),
        lo=df["low"].to_numpy(dtype=float),
        c=df["close"].to_numpy(dtype=float),
        v=df["volume"].to_numpy(dtype=float),
        sess=np.asarray([sidx[d] for d in sd], dtype=np.int64),
        contract=df["instrument_id"].to_numpy(dtype=np.int64),
        mod=np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64),
        on_day=ny_day == sd,
        sessions=sessions,
    )


@dataclass(slots=True, kw_only=True)
class Bars:
    """B-minute bars (index = position); a bar is known at ``close_ns``."""

    size: int
    o: F64
    h: F64
    lo: F64
    c: F64
    v: F64
    sess: I64
    contract: I64
    close_ns: I64
    tod: I64  # New York minute of day of the close
    on_day: B1
    seg: I64  # segment id (constant front contract)
    atr_prev: F64  # Wilder ATR(14) of the previous bar (the value a decision at t may use)
    rvol: F64  # V_t / median V at the same bar-of-day over the prior 20 sessions


def _wilder_atr(h: F64, lo: F64, c: F64, seg: I64) -> F64:
    """Wilder ATR(14) per segment (value at t uses bars <= t); NaN during warm-up."""
    n = len(c)
    out = np.full(n, np.nan)
    hl, ll, cl, sl = h.tolist(), lo.tolist(), c.tolist(), seg.tolist()
    trs: list[float] = []
    atr = math.nan
    for i in range(n):
        if i == 0 or sl[i] != sl[i - 1]:
            trs = []
            atr = math.nan
            tr = hl[i] - ll[i]
        else:
            pc = cl[i - 1]
            tr = max(hl[i] - ll[i], abs(hl[i] - pc), abs(ll[i] - pc))
        if math.isnan(atr):
            trs.append(tr)
            if len(trs) == ATR_N:
                atr = sum(trs) / ATR_N
        else:
            atr = (atr * (ATR_N - 1) + tr) / ATR_N
        out[i] = atr
    return out


def _rvol(v: F64, sess: I64, tod: I64) -> F64:
    """Relative volume against the same bar-of-day median of the prior 20 sessions (R6)."""
    df = pd.DataFrame({"s": sess, "t": tod, "v": v})
    piv = df.pivot_table(index="s", columns="t", values="v", aggfunc="sum")
    med = piv.rolling(20, min_periods=10).median().shift(1)
    m = med.reset_index().melt(id_vars="s", var_name="t", value_name="m")
    m["t"] = m["t"].astype(np.int64)
    out = df.merge(m, how="left", left_on=["s", "t"], right_on=["s", "t"])
    return np.asarray(out["v"].to_numpy() / out["m"].to_numpy(), dtype=float)


def build_bars(m: Minutes, size: int) -> Bars:
    """Causal bars: RTH-only anchored at 08:20 for 5/15/30, all hours on the hour for 60 (R2).

    A bar never spans a session or a contract change; its close time is the end of its bucket
    (the 15- and 30-minute grids end with a stub bar closing at 15:00).
    """
    if size == 60:
        mask = np.ones(len(m.start), dtype=bool)
        bucket = m.mod // 60
        close_mod = (bucket + 1) * 60
    else:
        mask = m.on_day & (m.mod >= RTH_LO) & (m.mod < RTH_HI)
        bucket = (m.mod - RTH_LO) // size
        close_mod = np.minimum(RTH_LO + (bucket + 1) * size, RTH_HI)
    idx = np.flatnonzero(mask)
    sess, bk, ctr = m.sess[idx], bucket[idx], m.contract[idx]
    day = m.on_day[idx]
    change = np.ones(len(idx), dtype=bool)
    change[1:] = (
        (sess[1:] != sess[:-1])
        | (bk[1:] != bk[:-1])
        | (ctr[1:] != ctr[:-1])
        | (day[1:] != day[:-1])
    )
    first = np.flatnonzero(change)
    last = np.concatenate([first[1:] - 1, [len(idx) - 1]])
    gi_first, gi_last = idx[first], idx[last]
    close_ns = m.start[gi_first] + (close_mod[gi_first] - m.mod[gi_first]) * MIN
    ct = pd.DatetimeIndex(close_ns, tz="UTC").tz_convert(NY)
    tod = np.asarray(ct.hour * 60 + ct.minute, dtype=np.int64)
    cdate = np.asarray(ct.tz_localize(None).normalize().date, dtype=object)
    sd = np.asarray([m.sessions[s] for s in m.sess[gi_first]], dtype=object)
    contract = m.contract[gi_first]
    seg = np.concatenate([[0], np.cumsum(contract[1:] != contract[:-1])]).astype(np.int64)
    h = np.maximum.reduceat(m.h[idx], first)
    lo = np.minimum.reduceat(m.lo[idx], first)
    c = m.c[gi_last]
    v = np.add.reduceat(m.v[idx], first)
    atr = _wilder_atr(h, lo, c, seg)
    atr_prev = np.full(len(c), np.nan)
    atr_prev[1:] = atr[:-1]
    atr_prev[np.r_[True, seg[1:] != seg[:-1]]] = np.nan
    if (np.diff(close_ns) <= 0).any():
        msg = "bars overlap in time"
        raise ValueError(msg)
    return Bars(
        size=size,
        o=m.o[gi_first],
        h=h,
        lo=lo,
        c=c,
        v=v,
        sess=m.sess[gi_first],
        contract=contract,
        close_ns=close_ns,
        tod=tod,
        on_day=cdate == sd,
        seg=seg,
        atr_prev=atr_prev,
        rvol=_rvol(v, m.sess[gi_first], tod),
    )


@dataclass(slots=True, kw_only=True)
class SessionInfo:
    """Per-session levels and flags (index = session index of ``Minutes``)."""

    p0820: F64  # last trade at or before 08:20 New York
    prth_h: F64  # prior RTH high/low, prior Globex-day high/low, prior week RTH high/low
    prth_l: F64
    pglx_h: F64
    pglx_l: F64
    pwk_h: F64
    pwk_l: F64
    on_h: F64  # overnight 18:00-08:19 high/low (known at 08:20)
    on_l: F64
    skip: B1  # no entries: early close / holiday, roll window (R7)
    flat_ns: I64  # 14:55 New York of the session date
    windows: list[list[tuple[int, int]]]  # quiet windows, New York minutes, half-open
    window_ns: list[list[int]]  # forced-exit times (window starts inside the trading day)
    rth_ok: B1  # a minute in 08:20-14:30 on the session date (session counts in the daily series)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """FOMC block start, coupon-auction days and BLS 08:30 days."""

    fomc_from: dict[date, int]
    auctions: frozenset[date]
    bls: frozenset[date]


def load_calendars() -> Calendars:
    """Calendars from ``configs/`` (FOMC from the earlier of 13:30 and statement - 30 minutes)."""
    fo = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    ff: dict[date, int] = {}
    for d, st in zip(fo["date"], fo["statement_et"], strict=True):
        t = time.fromisoformat(str(st).strip())
        day = date.fromisoformat(str(d))
        ff[day] = min(ff.get(day, 1440), 810, t.hour * 60 + t.minute - 30)
    au = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    bl = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    return Calendars(
        fomc_from=ff,
        auctions=frozenset(date.fromisoformat(str(d)) for d in au["auction_date"]),
        bls=frozenset(date.fromisoformat(str(d)) for d in bl["date"]),
    )


def ny_ns(day: date, minute: int) -> int:
    """UTC ns of a New York minute of day on ``day``."""
    ts = pd.Timestamp(datetime.combine(day, time(minute // 60 % 24, minute % 60)), tz=NY)
    return int(ts.tz_convert("UTC").value) + (minute // 1440) * 86_400 * 10**9


def quiet_windows(day: date, cal: Calendars) -> list[tuple[int, int]]:
    """Quiet windows of a session date (catalogue 3.3; daily windows every session, R5)."""
    w = [(480, 540), (570, 630)]
    if day in cal.auctions:
        w.append((750, 810))
    if day in cal.fomc_from:
        w.append((cal.fomc_from[day], 1440))
    return w


def session_info(m: Minutes, cal: Calendars) -> SessionInfo:
    """Levels known before each session's 08:20, entry skips and quiet windows."""
    n = len(m.sessions)
    df = pd.DataFrame(
        {
            "s": m.sess,
            "h": m.h,
            "l": m.lo,
            "c": m.c,
            "k": m.contract,
            "rth": m.on_day & (m.mod >= RTH_LO) & (m.mod < RTH_HI),
            "pre": (~m.on_day) | (m.mod < RTH_LO),
            "open": m.on_day & (m.mod >= OPEN_LO) & (m.mod <= OPEN_HI),
            "late": m.on_day & (m.mod >= 890) & (m.mod < RTH_HI),
        }
    )
    contract = df.groupby("s")["k"].first().reindex(range(n)).to_numpy()
    rth = df.loc[df["rth"]].groupby("s").agg(h=("h", "max"), l=("l", "min"), n=("h", "size"))
    rth = rth.reindex(range(n))
    glx = df.groupby("s").agg(h=("h", "max"), l=("l", "min")).reindex(range(n))
    pre = df.loc[df["pre"]].groupby("s").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
    pre = pre.reindex(range(n))
    same_prev = np.r_[False, contract[1:] == contract[:-1]]

    def prev(x: npt.ArrayLike) -> F64:
        a = np.asarray(x, dtype=float)
        out = np.full(n, np.nan)
        out[1:] = a[:-1]
        return np.where(same_prev, out, np.nan)

    # prior completed week's RTH high/low, only if every session of that week is this contract
    iso = [d.isocalendar() for d in m.sessions]
    wk = np.asarray([y * 100 + w for y, w, _ in iso], dtype=np.int64)
    wdf = pd.DataFrame(
        {"wk": wk, "h": rth["h"].to_numpy(), "l": rth["l"].to_numpy(), "k": contract}
    )
    wagg = wdf.groupby("wk").agg(h=("h", "max"), l=("l", "min"), k=("k", "min"), k2=("k", "max"))
    wks = wagg.index.to_numpy()
    pos = np.searchsorted(wks, wk) - 1
    ok = pos >= 0
    pk = np.where(ok, wagg["k"].to_numpy()[np.maximum(pos, 0)], -1)
    pk2 = np.where(ok, wagg["k2"].to_numpy()[np.maximum(pos, 0)], -1)
    wvalid = ok & (pk == contract) & (pk2 == contract)
    pwk_h = np.where(wvalid, wagg["h"].to_numpy()[np.maximum(pos, 0)], np.nan)
    pwk_l = np.where(wvalid, wagg["l"].to_numpy()[np.maximum(pos, 0)], np.nan)
    # skips: early close / holiday (no minute in 14:50-15:00 or < 300 RTH minutes), roll window
    late = df.loc[df["late"]].groupby("s").size().reindex(range(n), fill_value=0).to_numpy()
    short = (late == 0) | (rth["n"].fillna(0).to_numpy() < 300)
    roll = np.flatnonzero(np.r_[False, contract[1:] != contract[:-1]])
    rollwin = np.zeros(n, dtype=bool)
    for r in roll.tolist():
        rollwin[max(0, r - 2) : r + 1] = True
    rth_ok = df.loc[df["open"]].groupby("s").size().reindex(range(n), fill_value=0).to_numpy() > 0
    flat_ns = np.asarray([ny_ns(d, FLAT_AT) for d in m.sessions], dtype=np.int64)
    windows = [quiet_windows(d, cal) for d in m.sessions]
    window_ns = [
        sorted(ny_ns(d, lo) for lo, _ in w if OPEN_LO <= lo < FLAT_AT)
        for d, w in zip(m.sessions, windows, strict=True)
    ]
    return SessionInfo(
        p0820=pre["c"].to_numpy(dtype=float),
        prth_h=prev(rth["h"]),
        prth_l=prev(rth["l"]),
        pglx_h=prev(glx["h"]),
        pglx_l=prev(glx["l"]),
        pwk_h=pwk_h,
        pwk_l=pwk_l,
        on_h=pre["h"].to_numpy(dtype=float),
        on_l=pre["l"].to_numpy(dtype=float),
        skip=short | rollwin,
        flat_ns=flat_ns,
        windows=windows,
        window_ns=window_ns,
        rth_ok=rth_ok,
    )


# =============================================================================================
# Pivots (G1): ATR zigzag, each pivot dated at its extreme and at its confirmation
# =============================================================================================


@dataclass(slots=True, kw_only=True)
class Pivots:
    """Confirmed pivots in time order: kind +1 high / -1 low, price, t_pivot, t_known."""

    kind: list[int] = field(default_factory=list)
    price: list[float] = field(default_factory=list)
    tp: list[int] = field(default_factory=list)
    tk: list[int] = field(default_factory=list)


def zigzag(
    h: Sequence[float],
    lo: Sequence[float],
    a_prev: Sequence[float],
    i0: int,
    i1: int,
    k: float = K_ZZ,
) -> Pivots:
    """ATR zigzag on bars ``i0..i1-1`` (one segment), causal (R3).

    A swing high at the running extreme is confirmed on the first later bar whose low is at least
    ``k x A`` below it (A = ATR of the previous bar); the confirming bar must come after the
    extreme bar. Mirror for lows. The new leg's running extreme starts from the bars after the
    confirmed pivot. Before the first pivot both directions are tracked; if both confirm on one
    bar, the older extreme wins.
    """
    pv = Pivots()
    state = 0
    hi, hi_t, lw, lw_t = -math.inf, -1, math.inf, -1
    for t in range(i0, i1):
        a = a_prev[t]
        ht, lt = h[t], lo[t]
        if state >= 0 and ht > hi:
            hi, hi_t = ht, t
        if state <= 0 and lt < lw:
            lw, lw_t = lt, t
        if not a > 0:
            continue
        conf_hi = state >= 0 and hi_t < t and lt <= hi - k * a
        conf_lo = state <= 0 and lw_t < t and ht >= lw + k * a
        if conf_hi and conf_lo:
            conf_hi, conf_lo = hi_t < lw_t, hi_t >= lw_t
        if conf_hi:
            pv.kind.append(1)
            pv.price.append(hi)
            pv.tp.append(hi_t)
            pv.tk.append(t)
            state = -1
            seg = lo[hi_t + 1 : t + 1]
            j = int(np.argmin(seg))
            lw, lw_t = float(seg[j]), hi_t + 1 + j
        elif conf_lo:
            pv.kind.append(-1)
            pv.price.append(lw)
            pv.tp.append(lw_t)
            pv.tk.append(t)
            state = 1
            seg = h[lw_t + 1 : t + 1]
            j = int(np.argmax(seg))
            hi, hi_t = float(seg[j]), lw_t + 1 + j
    return pv


# =============================================================================================
# Pattern records
# =============================================================================================


@dataclass(slots=True, kw_only=True)
class Line:
    """Boundary value ``a + b x t`` (t = bar position), optionally clipped.

    Up boundaries take ``min(line, clip)``, down boundaries ``max(line, clip)``.
    """

    a: float
    b: float = 0.0
    clip: float = math.nan

    def at(self, t: float | F64, up: bool) -> Any:
        """Boundary value at bar position(s) ``t``."""
        v = self.a + self.b * np.asarray(t, dtype=float)
        if math.isnan(self.clip):
            return v
        return np.minimum(v, self.clip) if up else np.maximum(v, self.clip)


def line2(t1: float, v1: float, t2: float, v2: float) -> Line:
    """Line through two points."""
    b = (v2 - v1) / (t2 - t1)
    return Line(a=v1 - b * t1, b=b)


@dataclass(slots=True, kw_only=True)
class Side:
    """One breakout side of a pending pattern."""

    line: Line
    stop: float  # structural stop price (tick included)
    target: float = math.nan  # fixed target price; NaN -> boundary +/- f x Ht
    opp: Line | None = None  # opposite side for CP24 (bust level)


@dataclass(slots=True, kw_only=True)
class Pending:
    """A detected pattern waiting for its confirmation close."""

    pid: str
    t_detect: int
    t_first: int  # first pivot bar (L is measured from here)
    ht: float
    up: Side | None
    dn: Side | None
    end: int  # last bar (inclusive) on which a confirmation may happen
    inval_up: float = math.inf  # a close above voids (before confirmation)
    inval_dn: float = -math.inf
    npiv: int = 0
    vol: bool = False
    ts_bars: int = -1  # explicit time stop in bars (else G6 L)
    void_kind: int | None = None  # next pivot of this kind voids (None: last pivot's; 0: any)
    piv: list[tuple[int, int, float]] = field(default_factory=list)


CONF_COLS: Final = (
    "pid",
    "t",
    "d",
    "stop",
    "target",
    "L",
    "ht",
    "B",
    "npiv",
    "vol",
    "t_first",
    "parent",
    "opp_a",
    "opp_b",
    "opp_clip",
    "piv",
)


@dataclass(slots=True)
class Out:
    """Detection output of one bar series."""

    conf: list[dict[str, Any]] = field(default_factory=list)
    detected: dict[str, int] = field(default_factory=dict)

    def det(self, pid: str, t: int, dev: Callable[[int], bool]) -> None:
        """Count one detection (development window only)."""
        if dev(t):
            self.detected[pid] = self.detected.get(pid, 0) + 1

    def add(
        self,
        pid: str,
        t: int,
        d: int,
        stop: float,
        target: float,
        length: int,
        ht: float,
        b: float,
        *,
        npiv: int = 0,
        vol: bool = False,
        t_first: int = -1,
        parent: str = "",
        opp: Line | None = None,
        piv: list[tuple[int, int, float]] | None = None,
    ) -> None:
        """Record one confirmation at the close of bar ``t``; ``d`` = +1 long / -1 short (H1)."""
        self.conf.append(
            {
                "pid": pid,
                "t": t,
                "d": d,
                "stop": stop,
                "target": target,
                "L": length,
                "ht": ht,
                "B": b,
                "npiv": npiv,
                "vol": vol,
                "t_first": t_first,
                "parent": parent,
                "opp_a": opp.a if opp else math.nan,
                "opp_b": opp.b if opp else math.nan,
                "opp_clip": opp.clip if opp else math.nan,
                "piv": piv or [],
            }
        )


# =============================================================================================
# Detection of one segment
# =============================================================================================


@dataclass(slots=True, kw_only=True)
class Seg:
    """Arrays of one bar series plus segment bounds, as Python lists for fast scalar loops."""

    root: str
    tick: float
    h: list[float]
    lo: list[float]
    c: list[float]
    a: list[float]
    i0: int
    i1: int
    hn: F64
    ln: F64
    cn: F64


def _expiry(t_detect: int, t_first: int) -> int:
    """G7: confirmation within E = max(3, L/2) bars of the last pivot's t_known (R8)."""
    return t_detect + max(3, (t_detect - t_first) // 2)


def _touch(line: Line, pts: Iterable[tuple[int, float]], tol: float) -> bool:
    return all(abs(p - line.a - line.b * t) <= tol for t, p in pts)


def _white_space(piv: Sequence[tuple[int, int, float]], up: Line, dn: Line) -> bool:
    """G2: each leg between consecutive pivots covers >= 60% of the line gap at its midpoint."""
    for (t1, _, p1), (t2, _, p2) in itertools.pairwise(piv):
        tm = 0.5 * (t1 + t2)
        gap = float(up.at(tm, True)) - float(dn.at(tm, False))
        if abs(p2 - p1) < WHITE * gap:
            return False
    return True


def _pokes_ok(s: Seg, t1: int, t2: int, up: Line, dn: Line) -> bool:
    """G2: at most one close strictly outside the boundaries between the first and last pivot."""
    tt = np.arange(t1, t2 + 1)
    cc = s.cn[t1 : t2 + 1]
    out = (cc > up.at(tt, True)) | (cc < dn.at(tt, False))
    return int(out.sum()) <= POKES


def _prior_low(s: Seg, t: int, n: int) -> float:
    """Lowest low of the ``n`` bars before ``t`` (inside the segment; NaN if not available)."""
    if t - n < s.i0 or n <= 0:
        return math.nan
    return float(s.ln[t - n : t].min())


def _prior_high(s: Seg, t: int, n: int) -> float:
    if t - n < s.i0 or n <= 0:
        return math.nan
    return float(s.hn[t - n : t].max())


def detect_pivot_patterns(s: Seg, pv: Pivots, out: Out, dev: Callable[[int], bool]) -> None:
    """CP01-CP10, CP13-CP16, CP18, CP23 from consecutive confirmed pivots (one segment)."""
    tick = s.tick
    pend: list[Pending] = []
    npv = len(pv.kind)
    kinds = pv.kind
    for j in range(npv):
        t_det = pv.tk[j]
        a = s.a[t_det]
        if not a > 0:
            continue
        P = [(pv.tp[i], pv.kind[i], pv.price[i]) for i in range(max(0, j - 8), j + 1)]
        _hs(s, P, a, t_det, pend, out, dev)
        _double_triple(s, P, a, t_det, pend, out, dev)
        _boundary(s, P, a, t_det, pend, out, dev)
        _cup(s, P, a, t_det, out, dev, pv)
        _channel(s, P, a, t_det, pend, out, dev)
        _swing_state(s, P, t_det, pend, out, dev)
    # scan pendings forward (void at the next pivot of the voiding kind: R8)
    tk = np.asarray(pv.tk, dtype=np.int64)
    kd = np.asarray(kinds, dtype=np.int64)
    for p in pend:
        end = min(p.end, s.i1 - 1)
        vkind = p.void_kind if p.void_kind is not None else int(p.piv[-1][1])
        # pivots confirmed after detection: the voiding kind ends the pattern (R8)
        later = np.flatnonzero(tk > p.t_detect)
        vk = later if vkind == 0 else later[kd[later] == vkind]
        if len(vk):
            end = min(end, int(tk[vk[0]]) - 1)
        if end < p.t_detect:
            continue
        tt = np.arange(p.t_detect, end + 1)
        cc = s.cn[p.t_detect : end + 1]
        up_hit = cc >= p.up.line.at(tt, True) + tick if p.up else np.zeros(len(tt), bool)
        dn_hit = cc <= p.dn.line.at(tt, False) - tick if p.dn else np.zeros(len(tt), bool)
        inval = (cc > p.inval_up) | (cc < p.inval_dn)
        ev = np.flatnonzero(up_hit | dn_hit | inval)
        if not len(ev):
            continue
        i = int(ev[0])
        t = int(tt[i])
        if not (up_hit[i] or dn_hit[i]):
            continue  # invalidated first
        d = 1 if up_hit[i] else -1
        sd = p.up if d == 1 else p.dn
        assert sd is not None
        b = float(sd.line.at(t, d == 1))
        tgt = sd.target if math.isfinite(sd.target) else b + d * p.ht
        length = p.ts_bars if p.ts_bars > 0 else t - p.t_first
        out.add(
            p.pid,
            t,
            d,
            sd.stop,
            tgt,
            length,
            p.ht,
            b,
            npiv=p.npiv,
            vol=p.vol,
            t_first=p.t_first,
            opp=sd.opp,
            piv=p.piv,
        )


def _hs(
    s: Seg,
    P: list[tuple[int, int, float]],
    a: float,
    t_det: int,
    pend: list[Pending],
    out: Out,
    dev: Callable[[int], bool],
) -> None:
    """CP01 head-and-shoulders top / CP02 inverse."""
    if len(P) < 5:
        return
    q = P[-5:]
    sgn = q[-1][1]  # +1: last pivot a high -> top
    (t1, _, ls), (t2, _, tr1), (t3, _, hd), (t4, _, tr2), (t5, _, rs) = q
    x = sgn  # mirror: work in "top" orientation with x multiplying prices
    LS, T1, HD, T2, RS = x * ls, x * tr1, x * hd, x * tr2, x * rs
    if not (HD > LS and HD > RS):
        return
    neck = line2(t2, T1, t4, T2)
    ht = HD - float(neck.at(t3, True))
    if ht < 3 * a:
        return
    sh = 0.5 * ((LS - float(neck.at(t1, True))) + (RS - float(neck.at(t5, True))))
    if not (0.25 * ht <= sh <= 0.70 * ht):
        return
    if abs(LS - RS) > 0.3 * ht or abs(T1 - T2) > 0.3 * ht:
        return
    gaps = [t2 - t1, t3 - t2, t4 - t3, t5 - t4]
    mg = sum(gaps) / 4
    if max(gaps) > 2.2 * mg:
        return
    length = t5 - t1
    if not 10 <= length <= 63:
        return
    pl = _prior_low(s, t1, length) if sgn == 1 else -_prior_high(s, t1, length)
    if not (math.isfinite(pl) and LS - pl >= ht):
        return
    pid = "CP01" if sgn == 1 else "CP02"
    out.det(pid, t_det, dev)
    tick = s.tick
    # boundary (top): B = max(neckline, T2); in price space for the mirror: min(neck, P2)
    nl = Line(a=x * neck.a, b=x * neck.b, clip=x * T2)
    side = Side(line=nl, stop=x * RS + sgn * tick, opp=Line(a=x * HD))
    p = Pending(
        pid=pid,
        t_detect=t_det,
        t_first=t1,
        ht=ht,
        up=None,
        dn=None,
        end=_expiry(t_det, t1),
        npiv=5,
        vol=pid in VOL_ON,
        piv=[(t, k, v) for t, k, v in q],
    )
    if sgn == 1:
        p.dn = side
        p.inval_up = x * HD
    else:
        p.up = side
        p.inval_dn = x * HD
    pend.append(p)


def _double_triple(
    s: Seg,
    P: list[tuple[int, int, float]],
    a: float,
    t_det: int,
    pend: list[Pending],
    out: Out,
    dev: Callable[[int], bool],
) -> None:
    """CP03/CP04 double top/bottom and CP05/CP06 triple top/bottom."""
    tick = s.tick
    sgn = P[-1][1]
    x = sgn
    if len(P) >= 3:
        (t1, _, p1), (_, _, v), (t3, _, p2) = P[-3:]
        P1, V, P2 = x * p1, x * v, x * p2
        dep = min(P1, P2) - V
        sep = t3 - t1
        if dep >= 3 * a and abs(P1 - P2) <= 0.3 * dep and 10 <= sep <= 63:
            pl = _prior_low(s, t1, sep) if sgn == 1 else -_prior_high(s, t1, sep)
            if math.isfinite(pl) and P1 - pl >= dep:
                pid = "CP03" if sgn == 1 else "CP04"
                out.det(pid, t_det, dev)
                top = max(P1, P2)
                ht = top - V
                side = Side(
                    line=Line(a=x * V),
                    stop=x * top + sgn * tick,
                    target=x * (V - ht),
                    opp=Line(a=x * top),
                )
                p = Pending(
                    pid=pid,
                    t_detect=t_det,
                    t_first=t1,
                    ht=ht,
                    up=None,
                    dn=None,
                    end=_expiry(t_det, t1),
                    npiv=3,
                    piv=list(P[-3:]),
                )
                if sgn == 1:
                    p.dn, p.inval_up = side, x * top
                else:
                    p.up, p.inval_dn = side, x * top
                pend.append(p)
    if len(P) >= 5:
        q = P[-5:]
        pk = [x * q[i][2] for i in (0, 2, 4)]
        vl = [x * q[i][2] for i in (1, 3)]
        mp = sum(pk) / 3
        dep = mp - min(vl)
        length = q[4][0] - q[0][0]
        if dep < 3 * a or not 10 <= length <= 63:
            return
        if any(abs(z - mp) > 0.3 * dep for z in pk):
            return
        if pk[1] - pk[0] > 0.3 * dep or pk[1] - pk[2] > 0.3 * dep:
            return
        pl = _prior_low(s, q[0][0], length) if sgn == 1 else -_prior_high(s, q[0][0], length)
        if not (math.isfinite(pl) and pk[0] - pl >= dep):
            return
        pid = "CP05" if sgn == 1 else "CP06"
        out.det(pid, t_det, dev)
        top, bot = max(pk), min(vl)
        ht = top - bot
        side = Side(
            line=Line(a=x * bot),
            stop=x * top + sgn * tick,
            target=x * (bot - ht),
            opp=Line(a=x * top),
        )
        p = Pending(
            pid=pid,
            t_detect=t_det,
            t_first=q[0][0],
            ht=ht,
            up=None,
            dn=None,
            end=_expiry(t_det, q[0][0]),
            npiv=5,
            piv=list(q),
        )
        if sgn == 1:
            p.dn, p.inval_up = side, x * top
        else:
            p.up, p.inval_dn = side, x * top
        pend.append(p)


def _boundary(
    s: Seg,
    P: list[tuple[int, int, float]],
    a: float,
    t_det: int,
    pend: list[Pending],
    out: Out,
    dev: Callable[[int], bool],
) -> None:
    """CP07-CP10 (triangles, rectangle), CP13-CP15 (wedges, broadening): largest valid n."""
    tick = s.tick
    tol = TAU_TOUCH * a
    found: set[str] = set()
    for n in range(min(9, len(P)), 4, -1):
        q = P[-n:]
        hs = [(t, p) for t, k, p in q if k == 1]
        ls_ = [(t, p) for t, k, p in q if k == -1]
        if len(hs) < 2 or len(ls_) < 2:
            continue
        t0, tn = q[0][0], q[-1][0]
        length = tn - t0
        hv = [p for _, p in hs]
        lv = [p for _, p in ls_]
        last_h, last_l = hs[-1][1], ls_[-1][1]
        cands: list[tuple[str, Line, Line, float, Side, Side, float]] = []
        up_l = line2(hs[0][0], hs[0][1], hs[-1][0], hs[-1][1])
        dn_l = line2(ls_[0][0], ls_[0][1], ls_[-1][0], ls_[-1][1])
        # CP07 ascending triangle
        r = max(hv)
        if (
            "CP07" not in found
            and 10 <= length <= 63
            and all(r - p <= tol for p in hv)
            and dn_l.b > 0
            and all(b > a_ for a_, b in itertools.pairwise(lv))
            and _touch(dn_l, ls_, tol)
        ):
            flat = Line(a=r)
            ht = r - min(lv)
            cands.append(
                (
                    "CP07",
                    flat,
                    dn_l,
                    ht,
                    Side(line=flat, stop=last_l - tick, opp=dn_l),
                    Side(line=dn_l, stop=r + tick, opp=flat),
                    (r - dn_l.a) / dn_l.b,
                )
            )
        # CP08 descending triangle
        sv = min(lv)
        if (
            "CP08" not in found
            and 10 <= length <= 63
            and all(p - sv <= tol for p in lv)
            and up_l.b < 0
            and all(b < a_ for a_, b in itertools.pairwise(hv))
            and _touch(up_l, hs, tol)
        ):
            flat = Line(a=sv)
            ht = max(hv) - sv
            cands.append(
                (
                    "CP08",
                    up_l,
                    flat,
                    ht,
                    Side(line=up_l, stop=sv - tick, opp=flat),
                    Side(line=flat, stop=last_h + tick, opp=up_l),
                    (sv - up_l.a) / up_l.b,
                )
            )
        # CP09 symmetrical triangle (n >= 5 pivots: four points and five touches, R10)
        if (
            "CP09" not in found
            and 15 <= length <= 63
            and up_l.b < 0 < dn_l.b
            and all(b < a_ for a_, b in itertools.pairwise(hv))
            and all(b > a_ for a_, b in itertools.pairwise(lv))
            and _touch(up_l, hs, tol)
            and _touch(dn_l, ls_, tol)
        ):
            ht = hv[0] - lv[0]
            cands.append(
                (
                    "CP09",
                    up_l,
                    dn_l,
                    ht,
                    Side(line=up_l, stop=last_l - tick, opp=dn_l),
                    Side(line=dn_l, stop=last_h + tick, opp=up_l),
                    (dn_l.a - up_l.a) / (up_l.b - dn_l.b),
                )
            )
        # CP10 rectangle
        mh, ml = sum(hv) / len(hv), sum(lv) / len(lv)
        htr = mh - ml
        if (
            "CP10" not in found
            and 15 <= length <= 126
            and htr >= 3 * a
            and min(hv) > max(lv)
            and all(abs(p - mh) <= 0.15 * htr for p in hv)
            and all(abs(p - ml) <= 0.15 * htr for p in lv)
        ):
            top, bot = Line(a=max(hv)), Line(a=min(lv))
            mid = 0.5 * (mh + ml)
            cands.append(
                (
                    "CP10",
                    top,
                    bot,
                    htr,
                    Side(line=top, stop=mid - tick, opp=bot),
                    Side(line=bot, stop=mid + tick, opp=top),
                    math.inf,
                )
            )
        # CP13 rising wedge / CP14 falling wedge
        conv = up_l.b != dn_l.b
        apex = (dn_l.a - up_l.a) / (up_l.b - dn_l.b) if conv else math.inf
        if 15 <= length <= 126 and _touch(up_l, hs, tol) and _touch(dn_l, ls_, tol):
            htw = max(hv) - min(lv)
            if "CP13" not in found and dn_l.b > up_l.b > 0:
                cands.append(
                    (
                        "CP13",
                        up_l,
                        dn_l,
                        htw,
                        Side(line=up_l, stop=last_l - tick, opp=dn_l),
                        Side(line=dn_l, stop=last_h + tick, target=min(lv), opp=up_l),
                        apex,
                    )
                )
            if "CP14" not in found and up_l.b < dn_l.b < 0:
                cands.append(
                    (
                        "CP14",
                        up_l,
                        dn_l,
                        htw,
                        Side(line=up_l, stop=last_l - tick, target=max(hv), opp=dn_l),
                        Side(line=dn_l, stop=last_h + tick, opp=up_l),
                        apex,
                    )
                )
        # CP15 broadening
        if (
            "CP15" not in found
            and 10 <= length <= 63
            and all(b > a_ for a_, b in itertools.pairwise(hv))
            and all(b < a_ for a_, b in itertools.pairwise(lv))
            and _touch(up_l, hs, tol)
            and _touch(dn_l, ls_, tol)
        ):
            top, bot = Line(a=max(hv)), Line(a=min(lv))
            htb = max(hv) - min(lv)
            cands.append(
                (
                    "CP15",
                    up_l,
                    dn_l,
                    htb,
                    Side(line=top, stop=last_l - tick, opp=bot),
                    Side(line=bot, stop=last_h + tick, opp=top),
                    math.inf,
                )
            )
        for pid, ul, dl, ht, su, sdn, apx in cands:
            if not ht > 0:
                continue
            if not _white_space(q, ul, dl) or not _pokes_ok(s, t0, tn, ul, dl):
                continue
            found.add(pid)
            out.det(pid, t_det, dev)
            end = _expiry(t_det, t0)
            if math.isfinite(apx):
                end = min(end, math.ceil(apx) - 1)  # void at the apex
            pend.append(
                Pending(
                    pid=pid,
                    t_detect=t_det,
                    t_first=t0,
                    ht=ht,
                    up=su,
                    dn=sdn,
                    end=end,
                    npiv=n,
                    piv=list(q),
                )
            )


def _cup(
    s: Seg,
    P: list[tuple[int, int, float]],
    a: float,
    t_det: int,
    out: Out,
    dev: Callable[[int], bool],
    pv: Pivots,
) -> None:
    """CP16 cup with handle (and the inverted cup): rims and bottom from pivots, then the handle."""
    if len(P) < 3:
        return
    (t1, _, rl), (_t2, _, bt), (t3, _, rr) = P[-3:]
    sgn = P[-1][1]
    x = sgn
    RL, BT, RR = x * rl, x * bt, x * rr
    dep = min(RL, RR) - BT
    cup = t3 - t1
    if dep < 3 * a or abs(RR - RL) > 0.3 * dep or not 30 <= cup <= 126:
        return
    pl = _prior_low(s, t1, cup) if sgn == 1 else -_prior_high(s, t1, cup)
    if not (math.isfinite(pl) and dep <= 0.5 * (RL - pl)):
        return
    cc = s.cn[t1 : t3 + 1]
    xs = np.arange(len(cc), dtype=float)
    coef = np.polyfit(xs, x * cc, 2)
    fit = np.polyval(coef, xs)
    ss = float(((x * cc - (x * cc).mean()) ** 2).sum())
    r2 = 1 - float(((x * cc - fit) ** 2).sum()) / ss if ss > 0 else 0.0
    vert = -coef[1] / (2 * coef[0]) if coef[0] != 0 else math.inf
    if not (coef[0] > 0 and r2 >= 0.6 and 0.2 * len(cc) <= vert <= 0.8 * len(cc)):
        return
    out.det("CP16", t_det, dev)
    hmax = cup // 4
    floor_ = BT + 0.5 * dep
    tick = s.tick
    for t in range(t_det, min(t3 + hmax + 1, s.i1 - 1) + 1):
        # handle = bars t3+1 .. t-1 (or ..t for the floor test of bar t's own extreme)
        hl = x * (s.ln[t3 + 1 : t + 1].min() if sgn == 1 else s.hn[t3 + 1 : t + 1].max())
        if t > t3 and hl < floor_:
            return  # handle fell into the lower half: void
        hlen = t - 1 - t3
        if x * s.c[t] >= RR + tick:
            if hlen >= 3:
                hlo = x * (s.ln[t3 + 1 : t].min() if sgn == 1 else s.hn[t3 + 1 : t].max())
                out.add(
                    "CP16",
                    t,
                    sgn,
                    x * hlo - sgn * tick,
                    x * (RR + (RR - BT)),
                    t - t1,
                    RR - BT,
                    x * RR,
                    npiv=3,
                    vol=True,
                    t_first=t1,
                    piv=list(P[-3:]),
                )
            return
    return


def _channel(
    s: Seg,
    P: list[tuple[int, int, float]],
    a: float,
    t_det: int,
    pend: list[Pending],
    out: Out,
    dev: Callable[[int], bool],
) -> None:
    """CP18 up/down channel, mode A (trendline break)."""
    tol = TAU_TOUCH * a
    tick = s.tick
    for sgn in (1, -1):
        # up channel (sgn=1): lows rising; down channel (sgn=-1): highs falling
        k_main = -sgn
        mains = [(t, p) for t, k, p in P if k == k_main]
        if len(mains) < 3:
            continue
        (ta, pa), (tb, pb), (tc, pc) = mains[-3:]
        if sgn == 1 and not pa < pb < pc:
            continue
        if sgn == -1 and not pa > pb > pc:
            continue
        tl = line2(tb, pb, tc, pc)
        if abs(pa - float(tl.at(ta, True))) > tol:
            continue
        others = [(t, p) for t, k, p in P if k == -k_main and t > ta]
        if len(others) < 2:
            continue
        ext_t, ext_p = max(others, key=lambda z: sgn * z[1])
        off = ext_p - float(tl.at(ext_t, True))
        ch = Line(a=tl.a + off, b=tl.b)
        if sum(abs(p - float(ch.at(t, True))) <= tol for t, p in others) < 2:
            continue
        tn = P[-1][0]
        if not 15 <= tn - ta <= 126:
            continue
        w = abs(off)
        out.det("CP18", t_det, dev)
        last_opp = others[-1][1]
        side = Side(line=tl, stop=last_opp + sgn * tick, target=math.nan, opp=ch)
        piv = [(t, k, p) for t, k, p in P if t >= ta]
        p = Pending(
            pid="CP18",
            t_detect=t_det,
            t_first=ta,
            ht=w,
            up=None,
            dn=None,
            end=_expiry(t_det, ta),
            npiv=len(piv),
            piv=piv,
        )
        if sgn == 1:
            p.dn = side
        else:
            p.up = side
        p.void_kind = k_main  # a new main-line pivot redraws the trendline
        pend.append(p)


def _swing_state(
    s: Seg,
    P: list[tuple[int, int, float]],
    t_det: int,
    pend: list[Pending],
    out: Out,
    dev: Callable[[int], bool],
) -> None:
    """CP23: two rising highs and lows -> short on a close below the last swing low (mirror)."""
    if len(P) < 4:
        return
    q = P[-4:]
    hs = [p for _, k, p in q if k == 1]
    ls_ = [p for _, k, p in q if k == -1]
    tick = s.tick
    gap = q[-1][0] - q[-2][0]
    ts = min(max(2 * gap, TS_MIN), TS_MAX)
    if hs[0] < hs[1] and ls_[0] < ls_[1]:
        out.det("CP23", t_det, dev)
        side = Side(line=Line(a=ls_[1]), stop=hs[1] + tick, target=ls_[1] - (hs[1] - ls_[1]))
        pend.append(
            Pending(
                pid="CP23",
                t_detect=t_det,
                t_first=q[0][0],
                ht=hs[1] - ls_[1],
                up=None,
                dn=side,
                end=10**12,
                npiv=4,
                ts_bars=ts,
                void_kind=0,
                piv=list(q),
            )
        )
    elif hs[0] > hs[1] and ls_[0] > ls_[1]:
        out.det("CP23", t_det, dev)
        side = Side(line=Line(a=hs[1]), stop=ls_[1] - tick, target=hs[1] + (hs[1] - ls_[1]))
        pend.append(
            Pending(
                pid="CP23",
                t_detect=t_det,
                t_first=q[0][0],
                ht=hs[1] - ls_[1],
                up=side,
                dn=None,
                end=10**12,
                npiv=4,
                ts_bars=ts,
                void_kind=0,
                piv=list(q),
            )
        )


def _ols(y: F64) -> tuple[float, float]:
    """Slope and intercept of y on 0..n-1."""
    n = len(y)
    x = np.arange(n, dtype=float)
    xm = (n - 1) / 2
    sxx = float(((x - xm) ** 2).sum())
    b = float(((x - xm) * (y - y.mean())).sum()) / sxx
    return b, float(y.mean()) - b * xm


def last_pivot_arrays(n: int, pv: Pivots) -> tuple[F64, F64, I64, I64]:
    """Per bar: price and t_pivot of the last confirmed high and low known at that bar."""
    lh, ll = np.full(n, np.nan), np.full(n, np.nan)
    th, tl = np.full(n, -1, dtype=np.int64), np.full(n, -1, dtype=np.int64)
    for k, p, tp, tk in zip(pv.kind, pv.price, pv.tp, pv.tk, strict=True):
        if k == 1:
            lh[tk:], th[tk:] = p, tp
        else:
            ll[tk:], tl[tk:] = p, tp
    return lh, ll, th, tl


def detect_flags(s: Seg, pv: Pivots, rv: F64, out: Out, dev: Callable[[int], bool]) -> None:
    """CP11 flags and CP12 pennants after a pole (pole end = running extreme, frozen, R11)."""
    tick = s.tick
    n_all = len(s.c)
    lh, ll, th, tl = last_pivot_arrays(n_all, pv)
    for sgn in (1, -1):
        x = sgn
        base_p = ll if sgn == 1 else lh
        base_t = tl if sgn == 1 else th
        hx = s.hn if sgn == 1 else -s.ln  # pole-side extreme in "bull" orientation
        lx = s.ln if sgn == 1 else -s.hn
        cx = x * s.cn
        done: set[tuple[str, int, int]] = set()
        seen: set[tuple[str, int, int]] = set()
        cur_t0 = -2
        run, t1 = -math.inf, -1
        for t in range(s.i0, s.i1):
            t0 = int(base_t[t])
            if t0 != cur_t0:
                cur_t0 = t0
                if t0 >= 0 and t - 1 > t0:
                    seg = hx[t0 + 1 : t]
                    j = int(np.argmax(seg))
                    run, t1 = float(seg[j]), t0 + 1 + j
                else:
                    run, t1 = -math.inf, -1
            a = s.a[t]
            if t0 >= 0 and t1 > 0 and a > 0:
                nf = t - 1 - t1
                p0 = x * base_p[t]
                pole = run - p0
                if 4 <= nf <= 15 and t1 - t0 <= 15 and pole >= 4 * a:
                    fh, fl, fc = hx[t1 + 1 : t], lx[t1 + 1 : t], cx[t1 + 1 : t]
                    bh, ah = _ols(fh)
                    bl, al = _ols(fl)
                    lo_f = float(fl.min())
                    retr = run - lo_f
                    height = float(fh.max()) - lo_f
                    xs = np.arange(nf, dtype=float)
                    outside = int(((fc > ah + bh * xs) | (fc < al + bl * xs)).sum())
                    common = retr <= 0.5 * pole and outside <= POKES
                    upper_t = ah + bh * nf
                    ok_flag = (
                        common
                        and height <= 0.5 * pole
                        and (
                            abs(bh - bl) <= 0.3 * max(abs(bh), abs(bl))
                            or (abs(bh) <= 0.05 * a and abs(bl) <= 0.05 * a)
                        )
                        and 0.5 * (bh + bl) <= 0.05 * a
                    )
                    rng = fh - fl
                    ok_pen = common and bh < 0 < bl and _ols(rng)[0] < 0
                    for pid, ok in (("CP11", ok_flag), ("CP12", ok_pen)):
                        key = (pid, t0, t1)
                        if key in done:
                            continue
                        if cx[t] < lo_f:
                            done.add(key)  # a close below the flag low voids the pole
                            continue
                        if not ok:
                            continue
                        if key not in seen:
                            seen.add(key)
                            out.det(pid, t, dev)
                        if cx[t] >= upper_t + tick:
                            done.add(key)
                            out.add(
                                pid,
                                t,
                                sgn,
                                x * lo_f - sgn * tick,
                                x * (upper_t + pole),
                                t - t0,
                                pole,
                                x * upper_t,
                                npiv=2,
                                vol=True,
                                t_first=t0,
                                piv=[(t0, -sgn, x * p0), (t1, sgn, x * run)],
                            )
            if hx[t] > run and t0 >= 0 and t > t0:
                run, t1 = float(hx[t]), t


def detect_bowls(s: Seg, pv: Pivots, out: Out, dev: Callable[[int], bool]) -> None:
    """CP17 rounding bottom (long above the left lip) and rounding top (short below it)."""
    tick = s.tick
    for sgn in (1, -1):
        x = sgn
        lips = [
            (tp, tk, x * p)
            for k, p, tp, tk in zip(pv.kind, pv.price, pv.tp, pv.tk, strict=True)
            if k == sgn
        ]
        lows = [
            (tp, tk, x * p)
            for k, p, tp, tk in zip(pv.kind, pv.price, pv.tp, pv.tk, strict=True)
            if k == -sgn
        ]
        cx = x * s.cn
        lx = s.ln if sgn == 1 else -s.hn
        used: set[int] = set()
        tks = np.asarray([lp[1] for lp in lips], dtype=np.int64)
        for t in range(s.i0 + 1, s.i1):
            hi_idx = int(np.searchsorted(tks, t, side="left"))  # lips known before t
            for li in range(hi_idx - 1, -1, -1):
                tp, _tk, lip = lips[li]
                nb = t - tp
                if nb > 126:
                    break
                if nb < 30 or li in used:
                    continue
                if cx[t] < lip + tick or cx[t - 1] >= lip + tick:
                    continue
                if float(cx[tp + 1 : t].max()) >= lip + tick:
                    continue
                used.add(li)
                out.det("CP17", t, dev)
                yy = cx[tp:t]
                xs = np.arange(len(yy), dtype=float)
                coef = np.polyfit(xs, yy, 2)
                fit = np.polyval(coef, xs)
                ss = float(((yy - yy.mean()) ** 2).sum())
                r2 = 1 - float(((yy - fit) ** 2).sum()) / ss if ss > 0 else 0.0
                vert = -coef[1] / (2 * coef[0]) if coef[0] != 0 else math.inf
                blow = float(lx[tp:t].min())
                ht = lip - blow
                quarter = float((yy <= blow + 0.25 * ht).mean()) if ht > 0 else 0.0
                n = len(yy)
                if not (
                    coef[0] > 0
                    and r2 >= 0.7
                    and n / 3 <= vert <= 2 * n / 3
                    and quarter >= 0.25
                    and ht > 0
                ):
                    continue
                rl = [p for q_tp, q_tk, p in lows if tp + n / 2 <= q_tp < t and q_tk <= t]
                stop_x = (rl[-1] if rl else blow) - tick
                out.add(
                    "CP17",
                    t,
                    sgn,
                    x * stop_x,
                    x * (lip + ht),
                    t - tp,
                    ht,
                    x * lip,
                    npiv=1,
                    t_first=tp,
                    piv=[(tp, sgn, x * lip)],
                )
                break


def detect_gaps(s: Seg, pv: Pivots, rv: F64, out: Out, dev: Callable[[int], bool]) -> None:
    """CP19 gaps (breakaway, runaway, exhaustion fill) and CP20 island reversals (R12)."""
    tick = s.tick
    n_all = len(s.c)
    lh, ll, _, _ = last_pivot_arrays(n_all, pv)
    h, lo, c = s.hn, s.ln, s.cn
    i0, i1 = s.i0, s.i1
    gap_up = np.zeros(n_all, dtype=bool)
    gap_dn = np.zeros(n_all, dtype=bool)
    gap_up[i0 + 1 : i1] = lo[i0 + 1 : i1] > h[i0 : i1 - 1]
    gap_dn[i0 + 1 : i1] = h[i0 + 1 : i1] < lo[i0 : i1 - 1]
    brk_up = np.zeros(n_all, dtype=bool)  # breakaway gaps (for runaway's "prior breakaway")
    brk_dn = np.zeros(n_all, dtype=bool)
    sb_up = np.zeros(n_all, dtype=bool)  # swing breaks: close above the last confirmed high
    sb_dn = np.zeros(n_all, dtype=bool)
    sb_up[i0:i1] = c[i0:i1] >= lh[i0:i1] + tick
    sb_dn[i0:i1] = c[i0:i1] <= ll[i0:i1] - tick
    dc_up = np.zeros(n_all, dtype=bool)
    dc_dn = np.zeros(n_all, dtype=bool)
    for t in range(i0 + 20, i1):
        dc_up[t] = c[t] > h[t - 20 : t].max()
        dc_dn[t] = c[t] < lo[t - 20 : t].min()
    for t in range(i0 + 21, i1):
        a = s.a[t]
        if not a > 0:
            continue
        for sgn, gap in ((1, gap_up), (-1, gap_dn)):
            if not gap[t]:
                continue
            out.det("CP19", t, dev)
            rh, rl = float(h[t - 20 : t].max()), float(lo[t - 20 : t].min())
            prev_edge = h[t - 1] if sgn == 1 else lo[t - 1]  # gap start (far edge for stops)
            sma = float(c[t - 19 : t + 1].mean())
            beyond = c[t] > rh if sgn == 1 else c[t] < rl
            dc = dc_up if sgn == 1 else dc_dn
            sb = sb_up if sgn == 1 else sb_dn
            brk = brk_up if sgn == 1 else brk_dn
            if rh - rl <= 3 * a and beyond:
                brk[t] = True
                tgt = rh + (rh - rl) if sgn == 1 else rl - (rh - rl)
                out.add(
                    "CP19",
                    t,
                    sgn,
                    prev_edge - sgn * tick,
                    tgt,
                    20,
                    rh - rl,
                    prev_edge,
                    vol=True,
                    t_first=t - 20,
                    piv=[(t - 1, -sgn, prev_edge)],
                    parent="breakaway",
                )
                continue
            stretched = sgn * (c[t] - sma) >= 3 * a or bool(gap[t - 20 : t].any())
            if stretched:
                for j in range(t + 1, min(t + 6, i1)):
                    if sgn * (c[j] - prev_edge) <= -tick:
                        ext = float(h[t : j + 1].max()) if sgn == 1 else float(lo[t : j + 1].min())
                        last_sw = ll[t] if sgn == 1 else lh[t]
                        tgt = last_sw if math.isfinite(last_sw) else math.nan
                        out.add(
                            "CP19",
                            j,
                            -sgn,
                            ext + sgn * tick,
                            tgt,
                            20,
                            abs(ext - prev_edge),
                            prev_edge,
                            t_first=t - 1,
                            piv=[(t, sgn, ext)],
                            parent="exhaustion",
                        )
                        break
                continue
            trend = bool(dc[t - 10 : t].any()) and bool(
                sb[t - 20 : t].any() or brk[t - 20 : t].any()
            )
            if trend:
                centre = 0.5 * (prev_edge + (lo[t] if sgn == 1 else h[t]))
                sw = ll[t] if sgn == 1 else lh[t]
                tgt = centre + (centre - sw) if math.isfinite(sw) else math.nan
                out.add(
                    "CP19",
                    t,
                    sgn,
                    prev_edge - sgn * tick,
                    tgt,
                    20,
                    abs(centre - sw) if math.isfinite(sw) else 0.0,
                    prev_edge,
                    t_first=t - 20,
                    piv=[(t - 1, -sgn, prev_edge)],
                    parent="runaway",
                )
    # CP20 islands: gap 1 at g1, island g1..g2-1 (1-10 bars), gap 2 the other way at g2
    for g2 in range(i0 + 22, i1):
        for sgn, g1arr, g2arr in ((1, gap_up, gap_dn), (-1, gap_dn, gap_up)):
            if not g2arr[g2]:
                continue
            for g1 in range(g2 - 1, max(i0 + 20, g2 - 10) - 1, -1):
                if not g1arr[g1]:
                    continue
                if sgn == 1:
                    if float(lo[g1:g2].min()) <= h[g1 - 1]:
                        continue
                    z_lo, z_hi = max(h[g1 - 1], h[g2]), min(lo[g1], lo[g2 - 1])
                else:
                    if float(h[g1:g2].max()) >= lo[g1 - 1]:
                        continue
                    z_lo, z_hi = max(h[g1], h[g2 - 1]), min(lo[g1 - 1], lo[g2])
                if z_hi - z_lo < tick:
                    continue
                prior = float(c[g1 - 20 : g1].mean())
                if sgn * (c[g1 - 1] - prior) <= 0:
                    continue
                out.det("CP20", g2, dev)
                ih, il = float(h[g1:g2].max()), float(lo[g1:g2].min())
                ht = ih - il
                if sgn == 1 and c[g2] < z_lo:
                    out.add(
                        "CP20",
                        g2,
                        -1,
                        ih + tick,
                        il - ht,
                        g2 - g1 + 1,
                        ht,
                        z_lo,
                        t_first=g1 - 1,
                        piv=[(g1, 1, ih), (g2 - 1, -1, il)],
                    )
                elif sgn == -1 and c[g2] > z_hi:
                    out.add(
                        "CP20",
                        g2,
                        1,
                        il - tick,
                        ih + ht,
                        g2 - g1 + 1,
                        ht,
                        z_hi,
                        t_first=g1 - 1,
                        piv=[(g1, -1, il), (g2 - 1, 1, ih)],
                    )
                break


def detect_levels(
    s: Seg, b: Bars, si: SessionInfo, pv: Pivots, out: Out, dev: Callable[[int], bool]
) -> None:
    """CP21 key-level breakouts and CP22 failed breakouts (2B) on one segment (R14, R15)."""
    tick = s.tick
    grid = ROUND_GRID[s.root]
    n_all = len(s.c)
    lh, ll, th, tl = last_pivot_arrays(n_all, pv)
    h, lo, c = s.h, s.lo, s.c
    sess = b.sess.tolist()
    tod = b.tod.tolist()
    on = b.on_day.tolist()
    cur = -1
    p0 = math.nan
    hi_lv: list[float] = []
    lo_lv: list[float] = []
    fired_hi: set[int] = set()
    fired_lo: set[int] = set()
    mx = mn = math.nan  # running max/min close since 08:20 (CP21)
    rh = rl = math.nan  # running high/low since 08:20 (CP22 round levels)
    poked_hi: set[int] = set()
    poked_lo: set[int] = set()
    setups: list[list[Any]] = []  # [side, level, t_poke, ext, a, session_bound]
    used_swing: set[tuple[int, int]] = set()
    for t in range(s.i0, s.i1):
        st = sess[t]
        a = s.a[t]
        in_day = on[t] and RTH_LO < tod[t] <= RTH_HI
        if st != cur:
            cur = st
            p0 = float(si.p0820[st])
            hi_lv = [float(v) for v in (si.prth_h[st], si.pglx_h[st], si.pwk_h[st], si.on_h[st])]
            lo_lv = [float(v) for v in (si.prth_l[st], si.pglx_l[st], si.pwk_l[st], si.on_l[st])]
            fired_hi, fired_lo = set(), set()
            poked_hi, poked_lo = set(), set()
            mx = mn = rh = rl = p0
            setups = [z for z in setups if not z[5]]
        # --- CP22: update open setups (poke bar itself included) -------------------------
        keep: list[list[Any]] = []
        conf22: list[tuple[int, float, float, float]] = []
        for z in setups:
            side, lvl, tpk, ext, az, _sb = z
            ext = max(ext, h[t]) if side == 1 else min(ext, lo[t])
            z[3] = ext
            if side * (ext - lvl) > az:
                continue
            if side * (c[t] - lvl) <= -tick:
                tgt = ll[t] if side == 1 else lh[t]
                conf22.append((-side, ext + side * tick, tgt, lvl))
                continue
            if t - tpk < 3:
                keep.append(z)
        setups = keep
        # --- new pokes -------------------------------------------------------------------
        if a > 0:
            cands: list[tuple[int, float, bool]] = []
            if math.isfinite(lh[t]) and th[t] >= 0:
                key = (1, int(th[t]))
                if key not in used_swing and h[t] >= lh[t] + tick:
                    used_swing.add(key)
                    if t - th[t] >= 5:
                        cands.append((1, float(lh[t]), False))
            if math.isfinite(ll[t]) and tl[t] >= 0:
                key = (-1, int(tl[t]))
                if key not in used_swing and lo[t] <= ll[t] - tick:
                    used_swing.add(key)
                    if t - tl[t] >= 5:
                        cands.append((-1, float(ll[t]), False))
            if in_day and math.isfinite(p0):
                for i, lv in enumerate(hi_lv):
                    if math.isfinite(lv) and p0 < lv and i not in poked_hi and h[t] >= lv + tick:
                        poked_hi.add(i)
                        cands.append((1, lv, True))
                for i, lv in enumerate(lo_lv):
                    if math.isfinite(lv) and p0 > lv and i not in poked_lo and lo[t] <= lv - tick:
                        poked_lo.add(i)
                        cands.append((-1, lv, True))
                r_up = (math.floor(rh / grid) + 1) * grid
                if h[t] >= r_up + tick:
                    cands.append((1, r_up, True))
                r_dn = (math.ceil(rl / grid) - 1) * grid
                if lo[t] <= r_dn - tick:
                    cands.append((-1, r_dn, True))
            for side, lvl, sb in cands:
                ext = h[t] if side == 1 else lo[t]
                if side * (ext - lvl) > a:
                    continue
                out.det("CP22", t, dev)
                if side * (c[t] - lvl) <= -tick:
                    tgt = ll[t] if side == 1 else lh[t]
                    conf22.append((-side, ext + side * tick, tgt, lvl))
                else:
                    setups.append([side, lvl, t, ext, a, sb])
        # one CP22 confirmation per bar and direction (the first level found)
        seen_d: set[int] = set()
        for d, stop, tgt, lvl in conf22:
            if d in seen_d:
                continue
            seen_d.add(d)
            tg = tgt if math.isfinite(tgt) and d * (tgt - c[t]) > 0 else math.nan
            out.add("CP22", t, d, stop, tg, 12, abs(stop - lvl), lvl, t_first=t, piv=[(t, -d, lvl)])
        # --- CP21: first close beyond a fresh level in the session -----------------------
        if in_day and math.isfinite(p0) and a > 0:
            longs: list[float] = []
            shorts: list[float] = []
            for i, lv in enumerate(hi_lv):
                if math.isfinite(lv) and p0 < lv and i not in fired_hi and c[t] >= lv + tick:
                    fired_hi.add(i)
                    longs.append(lv)
            for i, lv in enumerate(lo_lv):
                if math.isfinite(lv) and p0 > lv and i not in fired_lo and c[t] <= lv - tick:
                    fired_lo.add(i)
                    shorts.append(lv)
            lu = math.floor((c[t] - tick) / grid) * grid
            if lu > p0 and mx < lu + tick:
                longs.append(lu)
            ld = math.ceil((c[t] + tick) / grid) * grid
            if ld < p0 and mn > ld - tick:
                shorts.append(ld)
            for _ in longs + shorts:
                out.det("CP21", t, dev)
            if longs:
                lv = max(longs)
                stop = lv - a
                out.add(
                    "CP21",
                    t,
                    1,
                    stop,
                    c[t] + 2 * (c[t] - stop),
                    12,
                    c[t] - stop,
                    lv,
                    t_first=t,
                    piv=[(t, 1, lv)],
                )
            elif shorts:
                lv = min(shorts)
                stop = lv + a
                out.add(
                    "CP21",
                    t,
                    -1,
                    stop,
                    c[t] - 2 * (stop - c[t]),
                    12,
                    stop - c[t],
                    lv,
                    t_first=t,
                    piv=[(t, -1, lv)],
                )
        if in_day:
            mx, mn = max(mx, c[t]), min(mn, c[t])
            rh, rl = max(rh, h[t]), min(rl, lo[t])


BUST_PARENTS: Final = frozenset(
    {
        "CP01",
        "CP02",
        "CP03",
        "CP04",
        "CP05",
        "CP06",
        "CP07",
        "CP08",
        "CP09",
        "CP10",
        "CP13",
        "CP14",
        "CP15",
    }
)


def detect_busts(s: Seg, conf: list[dict[str, Any]], out: Out, dev: Callable[[int], bool]) -> None:
    """CP24: a parent's breakout fails (< 0.5 Ht favourable) and closes beyond the far side."""
    tick = s.tick
    for r in conf:
        if r["pid"] not in BUST_PARENTS or not math.isfinite(r["opp_a"]):
            continue
        tc, d, ht, b0, length = r["t"], r["d"], r["ht"], r["B"], max(int(r["L"]), 1)
        out.det("CP24", tc, dev)
        opp = Line(a=r["opp_a"], b=r["opp_b"], clip=r["opp_clip"])
        for j in range(tc + 1, min(tc + length, s.i1 - 1) + 1):
            fav = (s.hn[tc + 1 : j + 1].max() - b0) if d == 1 else (b0 - s.ln[tc + 1 : j + 1].min())
            if fav >= 0.5 * ht:
                break
            lvl = float(opp.at(j, d == -1))
            if -d * (s.c[j] - lvl) >= tick:
                ext = float(s.ln[tc : j + 1].min()) if d == -1 else float(s.hn[tc : j + 1].max())
                stop = ext - tick if d == -1 else ext + tick
                out.add(
                    "CP24",
                    j,
                    -d,
                    stop,
                    lvl - d * ht,
                    length,
                    ht,
                    lvl,
                    npiv=r["npiv"],
                    t_first=r["t_first"],
                    parent=r["pid"],
                    piv=r["piv"],
                )
                break


def apply_precedence(conf: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """G7: on one bar and direction, H&S > triple > double > swing break (R9)."""
    rank = {"CP01": 0, "CP02": 0, "CP05": 1, "CP06": 1, "CP03": 2, "CP04": 2, "CP23": 3}
    best: dict[tuple[int, int], int] = {}
    for r in conf:
        if r["pid"] in rank:
            k = (r["t"], r["d"])
            best[k] = min(best.get(k, 9), rank[r["pid"]])
    keep = [r for r in conf if r["pid"] not in rank or rank[r["pid"]] == best[(r["t"], r["d"])]]
    return keep, len(conf) - len(keep)


def detect_series(
    b: Bars, root: str, si: SessionInfo, dev: Callable[[int], bool]
) -> tuple[pd.DataFrame, dict[str, int], int]:
    """All 24 patterns on one bar series (segment by segment). Confirmations at bar closes."""
    tick = TICK[root]
    out = Out()
    segs = [*np.flatnonzero(np.r_[True, b.seg[1:] != b.seg[:-1]]).tolist(), len(b.c)]
    hl, ll_, cl, al = b.h.tolist(), b.lo.tolist(), b.c.tolist(), b.atr_prev.tolist()
    n_prec = 0
    for i0, i1 in itertools.pairwise(segs):
        s = Seg(
            root=root, tick=tick, h=hl, lo=ll_, c=cl, a=al, i0=i0, i1=i1, hn=b.h, ln=b.lo, cn=b.c
        )
        pv = zigzag(hl, ll_, al, i0, i1)
        o = Out(detected=out.detected)
        detect_pivot_patterns(s, pv, o, dev)
        detect_flags(s, pv, b.rvol, o, dev)
        detect_bowls(s, pv, o, dev)
        detect_gaps(s, pv, b.rvol, o, dev)
        detect_levels(s, b, si, pv, o, dev)
        kept, _ = apply_precedence(o.conf)
        n_prec += sum(1 for r in o.conf if dev(r["t"])) - sum(1 for r in kept if dev(r["t"]))
        busts = Out(detected=out.detected)
        detect_busts(s, kept, busts, dev)
        out.conf.extend(kept)
        out.conf.extend(busts.conf)
    df = pd.DataFrame(out.conf, columns=list(CONF_COLS))
    if len(df):
        # one confirmation per pattern and bar (several pivot sets can confirm on one bar)
        df = df.sort_values(["t", "npiv"], ascending=[True, False], kind="stable")
        df = df.drop_duplicates(["pid", "t"], keep="first").reset_index(drop=True)
    return df, out.detected, n_prec


# =============================================================================================
# Eligibility, fills and trades
# =============================================================================================


def eligibility(df: pd.DataFrame, b: Bars, si: SessionInfo, m: Minutes, root: str) -> pd.DataFrame:
    """Entry filters (window, quiet, skips, risk cap, volume) and the H1 entry estimate."""
    t = df["t"].to_numpy(dtype=np.int64)
    tod, on, sess = b.tod[t], b.on_day[t], b.sess[t]
    a = b.atr_prev[t]
    c = b.c[t]
    d = df["d"].to_numpy(dtype=np.int64)
    stop = df["stop"].to_numpy(dtype=float)
    ok_win = on & (tod >= OPEN_LO) & (tod <= OPEN_HI)
    quiet = np.ones(len(t), dtype=bool)
    for i, (s_, td) in enumerate(zip(sess.tolist(), tod.tolist(), strict=True)):
        quiet[i] = not any(lo_ <= td < hi_ for lo_, hi_ in si.windows[s_])
    skip = si.skip[sess]
    risk = d * (c - stop)
    ok_risk = (risk > 0) & (risk <= RISK_CAP * a) & np.isfinite(a)
    vol_need = df["vol"].to_numpy(dtype=bool)
    ok_vol = ~vol_need | (b.rvol[t] >= RVOL_MIN)
    tgt = df["target"].to_numpy(dtype=float)
    tgt = np.where(np.isfinite(tgt) & (d * (tgt - c) > 0), tgt, np.nan)  # R16
    days = np.asarray([m.sessions[x] for x in sess.tolist()], dtype=object)
    return df.assign(
        target=tgt,
        close_ns=b.close_ns[t],
        tod=tod,
        sess=sess,
        day=days,
        c=c,
        a=a,
        ok_win=ok_win & quiet & ~skip,
        ok_risk=ok_risk,
        ok_vol=ok_vol,
        eligible=ok_win & quiet & ~skip & ok_risk & ok_vol,
    )


@dataclass(slots=True, kw_only=True)
class Trade:
    """One simulated trade (yield bp at USD 3k DV01)."""

    day: date
    side: int
    entry: float
    exit: float
    gross_bp: float
    t_in: int
    t_out: int
    reason: str


def price_at(m: Minutes, t_ns: int, s: int) -> float:
    """Close of the last one-minute bar closing at or before ``t_ns`` in session ``s``."""
    i = int(np.searchsorted(m.start, t_ns - MIN, side="right")) - 1
    if i < 0 or m.sess[i] != s:
        return math.nan
    return float(m.c[i])


def simulate(
    rows: pd.DataFrame, hyp: str, m: Minutes, b: Bars, si: SessionInfo, root: str
) -> list[Trade]:
    """Trades of one setting: one position at a time, fills on one-minute bars (G5, G6, R4)."""
    tick = TICK[root]
    dur = DURATION[root]
    trades: list[Trade] = []
    busy_until = -1
    rows = rows.sort_values(["close_ns", "npiv"], ascending=[True, False], kind="stable")
    rows = rows.drop_duplicates("close_ns", keep="first")
    nb = len(b.c)
    for r in rows.itertuples(index=False):
        tau = int(r.close_ns)
        if tau < busy_until:
            continue
        s = int(r.sess)
        side = int(r.d)
        stop, target = float(r.stop), float(r.target)
        if hyp == "H2":
            side, stop, target = -side, target, stop  # R1: fade; stop and target swap
        fill_t = tau + MIN
        entry = price_at(m, fill_t, s)
        if not math.isfinite(entry):
            continue
        # scheduled exits: time stop (bar t + L, filled a minute after its close), forced flat
        length = min(max(int(r.L), TS_MIN), TS_MAX)
        tb = int(r.t) + length
        ts_t = int(b.close_ns[tb]) + MIN if tb < nb and b.seg[tb] == b.seg[int(r.t)] else 2**62
        forced = int(si.flat_ns[s])
        for w in si.window_ns[s]:
            if w > tau:
                forced = min(forced, w)
                break
        sched = min(ts_t, forced)
        if sched <= fill_t:
            continue
        reason = "time" if ts_t < forced else "flat"
        i0 = int(np.searchsorted(m.start, fill_t, side="left"))
        i1 = int(np.searchsorted(m.start, sched, side="left"))
        mo, mh, ml = m.o[i0:i1], m.h[i0:i1], m.lo[i0:i1]
        if side == 1:
            hit_s = ml <= stop if math.isfinite(stop) else np.zeros(i1 - i0, bool)
            hit_t = mh >= target + tick if math.isfinite(target) else np.zeros(i1 - i0, bool)
        else:
            hit_s = mh >= stop if math.isfinite(stop) else np.zeros(i1 - i0, bool)
            hit_t = ml <= target - tick if math.isfinite(target) else np.zeros(i1 - i0, bool)
        ev = np.flatnonzero(hit_s | hit_t)
        if len(ev):
            k = int(ev[0])
            if hit_s[k]:  # stop first when both in one minute (R4)
                px = min(stop, mo[k]) - tick if side == 1 else max(stop, mo[k]) + tick
                reason = "stop"
            else:
                px = target
                reason = "target"
            t_out = int(m.start[i0 + k]) + MIN
        else:
            px = price_at(m, sched, s)
            t_out = sched
        g = side * (px / entry - 1.0) * 1e4 / dur
        trades.append(
            Trade(
                day=m.sessions[s],
                side=side,
                entry=entry,
                exit=px,
                gross_bp=g,
                t_in=fill_t,
                t_out=t_out,
                reason=reason,
            )
        )
        busy_until = t_out
    return trades


# =============================================================================================
# Per-root pipeline (cached)
# =============================================================================================


def years_for(sample: str) -> list[int]:
    """Calendar-year partitions read by a step (lookback year included for stage 2)."""
    return list(range(2010, 2019)) if sample == "development" else list(range(2018, 2025))


def in_window(day: date, win: tuple[date, date]) -> bool:
    """Inclusive date window test."""
    return win[0] <= day <= win[1]


def _pack(obj: Any) -> dict[str, Any]:
    """Dataclass -> plain dict (cache files must not depend on the ``__main__`` module name)."""
    return {f: getattr(obj, f) for f in obj.__dataclass_fields__}


def prepare(root: str, sample: str) -> Path:
    """Load minutes, build bars and session info, detect all patterns; cache to a pickle."""
    path = cache_dir() / f"{root}_{sample}.pkl"
    if path.exists():
        return path
    cal = load_calendars()
    m = load_minutes(root, years_for(sample))
    si = session_info(m, cal)
    win = DEV if sample == "development" else (VAL[0], REC[1])
    res: dict[str, Any] = {"m": _pack(m), "si": _pack(si), "bars": {}}
    for size in BARS:
        b = build_bars(m, size)
        bday = [m.sessions[x] for x in b.sess.tolist()]

        def dev(t: int, bday: list[date] = bday) -> bool:
            return in_window(bday[t], win)

        conf, detected, n_prec = detect_series(b, root, si, dev)
        conf = eligibility(conf, b, si, m, root) if len(conf) else conf
        res["bars"][size] = {"b": _pack(b), "conf": conf, "detected": detected, "n_prec": n_prec}
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as f:
        pickle.dump(res, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.rename(path)
    return path


def load_prepared(root: str, sample: str) -> dict[str, Any]:
    """The cached per-root object of ``prepare`` (dataclasses rebuilt)."""
    with prepare(root, sample).open("rb") as f:
        res: dict[str, Any] = pickle.load(f)
    res["m"] = Minutes(**res["m"])
    res["si"] = SessionInfo(**res["si"])
    for x in res["bars"].values():
        x["b"] = Bars(**x["b"])
    return res


def _prep_job(args: tuple[str, str]) -> str:
    return str(prepare(*args))


def prepare_all(sample: str, roots: Sequence[str] = ROOTS) -> None:
    """Prepare every root in parallel."""
    todo = [(r, sample) for r in roots if not (cache_dir() / f"{r}_{sample}.pkl").exists()]
    if not todo:
        return
    with ProcessPoolExecutor(max_workers=min(len(todo), 5)) as ex:
        for p in ex.map(_prep_job, todo):
            print("prepared", Path(p).name, flush=True)


# =============================================================================================
# Step 2: integrity counts and geometry plots (no return)
# =============================================================================================


def cmd_detect() -> None:
    """Write ``counts.csv``: detected / confirmed / eligible per pattern, bar size and root."""
    prepare_all("development")
    rows = []
    for root in ROOTS:
        res = load_prepared(root, "development")
        m = res["m"]
        for size in BARS:
            x = res["bars"][size]
            conf = x["conf"]
            conf = conf.loc[[in_window(d, DEV) for d in conf["day"]]]
            nses = sum(1 for d in m.sessions if in_window(d, DEV))
            for pid in PATTERNS:
                cp = conf.loc[conf["pid"] == pid]
                el = cp.loc[cp["eligible"]]
                el_dedup = el.drop_duplicates("close_ns")
                rows.append(
                    {
                        "root": root,
                        "bar": size,
                        "pattern": pid,
                        "detected": int(x["detected"].get(pid, 0)),
                        "confirmed": len(cp),
                        "confirmed_long": int((cp["d"] == 1).sum()),
                        "in_window": int(cp["ok_win"].sum()),
                        "risk_ok": int((cp["ok_win"] & cp["ok_risk"]).sum()),
                        "eligible": len(el_dedup),
                        "sessions": nses,
                        "eligible_per_100_sessions": round(100 * len(el_dedup) / nses, 2),
                    }
                )
            rows.append(
                {
                    "root": root,
                    "bar": size,
                    "pattern": "precedence_dropped",
                    "detected": 0,
                    "confirmed": int(x["n_prec"]),
                    "confirmed_long": 0,
                    "in_window": 0,
                    "risk_ok": 0,
                    "eligible": 0,
                    "sessions": nses,
                    "eligible_per_100_sessions": 0.0,
                }
            )
    pd.DataFrame(rows).to_csv(HERE / "counts.csv", index=False)
    print("wrote counts.csv", flush=True)


def cmd_plots() -> None:
    """Ten sampled ZN confirmations per pattern (pooled bar sizes), up to the confirmation bar."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    res = load_prepared("ZN", "development")
    rng = np.random.default_rng(20261208)
    pool = []
    for size in BARS:
        c = res["bars"][size]["conf"]
        c = c.loc[[in_window(d, DEV) for d in c["day"]]].assign(size=size)
        pool.append(c)
    allc = pd.concat(pool, ignore_index=True)
    pdir = HERE / "plots"
    pdir.mkdir(exist_ok=True)
    for pid in PATTERNS:
        cp = allc.loc[allc["pid"] == pid]
        if cp.empty:
            continue
        pick = cp.iloc[rng.choice(len(cp), size=min(10, len(cp)), replace=False)]
        fig, axes = plt.subplots(2, 5, figsize=(15, 5.4), dpi=55)
        for ax, r in zip(axes.ravel(), pick.itertuples(index=False), strict=False):
            b = res["bars"][int(r.size)]["b"]
            t = int(r.t)
            t0 = max(min(int(r.t_first), t - 12) - 5, int(np.flatnonzero(b.seg == b.seg[t])[0]))
            xs = np.arange(t0, t + 1)
            ax.vlines(xs, b.lo[t0 : t + 1], b.h[t0 : t + 1], color="0.55", lw=0.8)
            ax.plot(xs, b.c[t0 : t + 1], color="0.15", lw=0.8)
            for tp, k, p in r.piv:
                if math.isfinite(p):
                    ax.plot(tp, p, "v" if k == 1 else "^", color="tab:blue", ms=5)
            ax.axhline(r.B, color="tab:orange", lw=0.8)
            ax.axhline(r.stop, color="tab:red", lw=0.7, ls="--")
            if math.isfinite(r.target):
                ax.axhline(r.target, color="tab:green", lw=0.7, ls="--")
            ax.plot(t, b.c[t], "o", color="tab:red" if r.d == -1 else "tab:green", ms=5)
            ax.set_title(f"{r.size}m {'long' if r.d == 1 else 'short'} {r.day}", fontsize=8)
            ax.tick_params(labelsize=6)
        for ax in axes.ravel()[len(pick) :]:
            ax.axis("off")
        fig.suptitle(
            f"PAT-2 claude_a {pid} on ZN: 10 random confirmations (bars to the "
            "confirmation close only; orange = boundary, red/green dashed = stop/target)",
            fontsize=9,
        )
        fig.supxlabel("bar index", fontsize=8)
        fig.supylabel("price (points)", fontsize=8)
        fig.tight_layout()
        fig.savefig(pdir / f"{pid}_zn.png")
        plt.close(fig)
    print("wrote plots", flush=True)


# =============================================================================================
# Step 3: stage 1 (development)
# =============================================================================================


def desk_v1_rt(root: str) -> float:
    """desk-v1 round trip at USD 3k DV01 (yield bp; never printed)."""
    path = data_dir() / "private" / "execution_cost_desk.toml"
    return desk_cost.load(path)[root].round_trip_bp(K_DEC)


def desk_v2_rt() -> float:
    """desk-v2 round trip (two orders at the private flat cost; never printed)."""
    v = os.environ.get("PAT2A_DESK_V2_BP")
    if not v:
        msg = "set PAT2A_DESK_V2_BP (private desk-v2 cost per order, yield bp)"
        raise RuntimeError(msg)
    return 2.0 * float(v)


def setting_id(hyp: str, pid: str, root: str, size: int) -> str:
    """Candidate id ``PAT-2/H1-CP01/zn-15m``."""
    return f"PAT-2/{hyp}-{pid}/{root.lower()}-{size}m"


def run_settings(
    res: dict[str, Any], root: str, win: tuple[date, date], keys: Iterable[tuple[str, str, int]]
) -> dict[tuple[str, str, int], list[Trade]]:
    """Trades per (hyp, pattern, size) for entries inside ``win``."""
    out: dict[tuple[str, str, int], list[Trade]] = {}
    m, si = res["m"], res["si"]
    for hyp, pid, size in keys:
        x = res["bars"][size]
        conf = x["conf"]
        if len(conf) == 0:
            out[hyp, pid, size] = []
            continue
        sel = conf.loc[(conf["pid"] == pid) & conf["eligible"]]
        sel = sel.loc[[in_window(d, win) for d in sel["day"]]]
        out[hyp, pid, size] = simulate(sel, hyp, m, x["b"], si, root)
    return out


def daily_matrix(
    trades: dict[Any, list[Trade]], days: list[date], cost: float, gross: bool = False
) -> tuple[list[Any], F64]:
    """Sessions x settings daily P&L (0 on flat days)."""
    idx = {d: i for i, d in enumerate(days)}
    keys = list(trades)
    x = np.zeros((len(days), len(keys)))
    for j, k in enumerate(keys):
        for tr in trades[k]:
            i = idx.get(tr.day)
            if i is not None:
                x[i, j] += tr.gross_bp - (0.0 if gross else cost)
    return keys, x


def sample_days(res: dict[str, Any], win: tuple[date, date]) -> list[date]:
    """Sessions of the daily series: a minute in 08:20-14:30 on the session date (wave 1)."""
    m, si = res["m"], res["si"]
    return [d for i, d in enumerate(m.sessions) if si.rth_ok[i] and in_window(d, win)]


def summarise(tr: list[Trade], daily: F64, rt: float, days: list[date]) -> dict[str, float]:
    """Per-setting statistics (desk-v1)."""
    g = np.asarray([t.gross_bp for t in tr], dtype=float)
    n = len(g)
    yrs = np.asarray([d.year for d in days])
    out: dict[str, float] = {"trades": float(n), "trades_per_day": n / len(days)}
    if n:
        out |= {
            "gross_bp_per_trade": float(g.mean()),
            "net_bp_per_trade": float(g.mean() - rt),
            "gross_over_round_trip": float(g.mean() / rt),
            "hit_rate": float((g > rt).mean()),
            "daily_net_mean_bp": float(daily.mean()),
            "daily_net_nw_t": nw_t(daily),
            "daily_net_floored_t": float(se_floor(daily).t),
            "usd_per_day": float(daily.mean()) * 1000 * K_DEC,
            "long_share": float(np.mean([t.side == 1 for t in tr])),
        }
        for lab, (y0, y1) in (
            ("2010-12", (2010, 2012)),
            ("2013-15", (2013, 2015)),
            ("2016-18", (2016, 2018)),
        ):
            sel = (yrs >= y0) & (yrs <= y1)
            if sel.any():
                out[f"sub_{lab}_daily_net_mean_bp"] = float(daily[sel].mean())
    return out


def cmd_stage1() -> None:
    """Stage 1 on development: every setting, ZN family tests, replication statistics."""
    prepare_all("development")
    keys = [(h, p, s) for h in HYPS for p in PATTERNS for s in BARS]
    v2 = desk_v2_rt()
    results: dict[str, Any] = {"stage1": {}, "family": {}}
    for root in ROOTS:
        res = load_prepared(root, "development")
        days = sample_days(res, DEV)
        rt = desk_v1_rt(root)
        trades = run_settings(res, root, DEV, keys)
        k1, x_net = daily_matrix(trades, days, rt)
        _, x_gross = daily_matrix(trades, days, 0.0, gross=True)
        _, x_v2 = daily_matrix(trades, days, v2)
        ft = family_test(x_net, draws=2000, mean_block=5.0, seed=20261208)
        per: dict[str, Any] = {}
        for j, k in enumerate(k1):
            hyp, pid, size = k
            st = summarise(trades[k], x_net[:, j], rt, days)
            if trades[k]:
                st |= {
                    "gross_daily_nw_t": nw_t(x_gross[:, j]),
                    "rw_p": float(ft.rw_p[j]) if math.isfinite(ft.rw_p[j]) else 1.0,
                    "q_bh": float(ft.q_bh[j]) if math.isfinite(ft.q_bh[j]) else 1.0,
                    "v2_net_bp_per_trade": float(np.mean([t.gross_bp for t in trades[k]]) - v2),
                    "v2_daily_net_nw_t": nw_t(x_v2[:, j]),
                    "exit_stop": float(np.mean([t.reason == "stop" for t in trades[k]])),
                    "exit_target": float(np.mean([t.reason == "target" for t in trades[k]])),
                    "exit_time": float(np.mean([t.reason == "time" for t in trades[k]])),
                    "exit_flat": float(np.mean([t.reason == "flat" for t in trades[k]])),
                }
            per[setting_id(hyp, pid, root, size)] = st
        results["stage1"][root] = per
        results["family"][root] = {
            "settings": len(k1),
            "tested": ft.n_tested,
            "rw_rejections": int(ft.rw_reject.sum()),
            "bh_q10": int((np.nan_to_num(ft.q_bh, nan=1) <= 0.10).sum()),
            "spa_p": ft.spa_p,
            "spa_best": setting_id(
                k1[ft.spa_best][0], k1[ft.spa_best][1], root, k1[ft.spa_best][2]
            ),
            "sessions": len(days),
        }
        print(root, results["family"][root], flush=True)
    zn = results["stage1"]["ZN"]
    cnt = pd.read_csv(HERE / "counts.csv")
    cnt = cnt.loc[cnt["root"] == "ZN"]
    elig = {(r.pattern, int(r.bar)): int(r.eligible) for r in cnt.itertuples(index=False)}
    testable = {k for k in zn if elig.get((parse_id(k)[1], parse_id(k)[3]), 0) >= MIN_ELIG}
    for k, v in zn.items():
        v["testable"] = k in testable
    rej = [k for k, v in zn.items() if v.get("rw_p", 1.0) <= 0.05]
    ranked = sorted(
        (
            k
            for k, v in zn.items()
            if k in testable and math.isfinite(v.get("daily_net_nw_t", math.nan))
        ),
        key=lambda k: -zn[k]["daily_net_nw_t"],
    )
    results["testable_zn"] = sorted(testable)
    top5 = ranked[:5]
    results["stage2_settings"] = sorted(set(rej) | set(top5))
    results["stage2_reason"] = {
        k: ("rw" if k in rej else "") + ("+top5" if k in top5 else "")
        for k in results["stage2_settings"]
    }
    _write_json(HERE / "stage1.json", results)
    print("stage 2 settings:", results["stage2_settings"], flush=True)


def _clean(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_clean(v) for v in o]
    if isinstance(o, float | np.floating):
        f = float(o)
        return round(f, 6) if math.isfinite(f) else None
    if isinstance(o, np.integer):
        return int(o)
    return o


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(_clean(obj), indent=1, sort_keys=False) + "\n")


# =============================================================================================
# Step 4: stage 2 (2019-2024, stage-2 settings only)
# =============================================================================================


def parse_id(cid: str) -> tuple[str, str, str, int]:
    """``PAT-2/H1-CP01/zn-15m`` -> (H1, CP01, ZN, 15)."""
    _, hp, rb = cid.split("/")
    hyp, pid = hp.split("-")
    root, size = rb.split("-")
    return hyp, pid, root.upper(), int(size.rstrip("m"))


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (m - r) * p[i]))
        adj[i] = run
    return adj.tolist()


def cmd_stage2() -> None:
    """Stage 2: the stage-2 settings only, on 2019-2022 and 2023-2024, all five contracts."""
    s1 = json.loads((HERE / "stage1.json").read_text())
    chosen = [parse_id(c) for c in s1["stage2_settings"]]
    prepare_all("stage2")
    v2 = desk_v2_rt()
    out: dict[str, Any] = {}
    for root in ROOTS:
        res = load_prepared(root, "stage2")
        rt = desk_v1_rt(root)
        keys = [(h, p, s) for h, p, _, s in chosen]
        for wname, win in (("validation", VAL), ("recent", REC), ("pooled", (VAL[0], REC[1]))):
            days = sample_days(res, win)
            trades = run_settings(res, root, win, keys)
            k1, x = daily_matrix(trades, days, rt)
            _, xv2 = daily_matrix(trades, days, v2)
            for j, k in enumerate(k1):
                cid = setting_id(k[0], k[1], "ZN", k[2])
                st = summarise(trades[k], x[:, j], rt, days)
                if trades[k]:
                    st["v2_daily_net_mean_bp"] = float(xv2[:, j].mean())
                    st["v2_net_bp_per_trade"] = float(np.mean([t.gross_bp for t in trades[k]]) - v2)
                    st["daily_net_floored_t"] = float(se_floor(x[:, j]).t)
                out.setdefault(cid, {}).setdefault(root, {})[wname] = st
    ids = list(out)
    pz = []
    for cid in ids:
        t = out[cid]["ZN"]["pooled"].get("daily_net_floored_t", math.nan)
        pz.append(float(sst.norm.sf(t)) if math.isfinite(t) else 1.0)
    hp = holm(pz)
    verdict: dict[str, Any] = {}
    for cid, p_raw, p_h in zip(ids, pz, hp, strict=True):
        z = out[cid]["ZN"]
        pooled, val, rec = z["pooled"], z["validation"], z["recent"]
        t = pooled.get("daily_net_floored_t", math.nan)
        reps = {r: out[cid][r]["pooled"].get("daily_net_mean_bp", math.nan) for r in REPLICATION}
        checks = {
            "pooled_mean_pos": pooled.get("daily_net_mean_bp", -1.0) > 0,
            "floored_t_ge_2": math.isfinite(t) and t >= 2.0,
            "holm_p_le_05": p_h <= 0.05,
            "val_pos": val.get("daily_net_mean_bp", -1.0) > 0,
            "recent_pos": rec.get("daily_net_mean_bp", -1.0) > 0,
            "gross_ge_3x": pooled.get("gross_over_round_trip", 0.0) >= 3.0,
            "replication_same_sign": any(math.isfinite(v) and v > 0 for v in reps.values()),
        }
        verdict[cid] = {
            "pass": all(checks.values()),
            "checks": checks,
            "p_raw": p_raw,
            "p_holm": p_h,
            "replication_daily_net_mean_bp": reps,
        }
    _write_json(HERE / "stage2.json", {"settings": out, "verdict": verdict})
    for cid, v in verdict.items():
        print(cid, "PASS" if v["pass"] else "fail", v["checks"], flush=True)


# =============================================================================================
# Step 5: diagnostics (ZN, development)
# =============================================================================================


def _ret_at(m: Minutes, t0: int, s: int, t1: int, s1: int, root: str) -> float:
    p0, p1 = price_at(m, t0, s), price_at(m, t1, s1)
    if not (math.isfinite(p0) and math.isfinite(p1)):
        return math.nan
    return (p1 / p0 - 1.0) * 1e4 / DURATION[root]


def _rv_vol(m: Minutes, t0: int, t1: int, s: int) -> tuple[float, float]:
    """Realised volatility (sqrt sum of squared minute log returns) and volume in [t0, t1)."""
    i0 = int(np.searchsorted(m.start, t0, side="left"))
    i1 = int(np.searchsorted(m.start, t1, side="left"))
    sel = m.sess[i0:i1] == s
    c = m.c[i0:i1][sel]
    if len(c) < 5:
        return math.nan, math.nan
    r = np.diff(np.log(c))
    return float(np.sqrt((r**2).sum())), float(m.v[i0:i1][sel].sum())


def cmd_diag() -> None:
    """LMW KS test by horizon; post-confirmation volatility and volume vs same-time medians."""
    res = load_prepared("ZN", "development")
    m = res["m"]
    root = "ZN"
    days = sample_days(res, DEV)
    day_idx = {d: i for i, d in enumerate(m.sessions)}
    horizons = {"15m": 15, "1h": 60, "1d": None}
    out: dict[str, Any] = {}
    # unconditional same-time-of-day returns, volatility and volume, per fill minute of day
    ref_cache: dict[int, dict[str, Any]] = {}

    def ref(tod_fill: int) -> dict[str, Any]:
        if tod_fill in ref_cache:
            return ref_cache[tod_fill]
        r: dict[str, Any] = {k: [] for k in horizons} | {"rv": {}, "vol": {}}
        for d in days:
            s = day_idx[d]
            t0 = ny_ns(d, tod_fill)
            for k, hmin in horizons.items():
                if hmin is None:
                    if s + 1 >= len(m.sessions) or not in_window(m.sessions[s + 1], DEV):
                        continue
                    if (
                        m.contract[np.searchsorted(m.sess, s + 1)]
                        != m.contract[np.searchsorted(m.sess, s)]
                    ):
                        continue
                    t1, s1 = ny_ns(m.sessions[s + 1], tod_fill), s + 1
                else:
                    t1, s1 = t0 + hmin * MIN, s
                r[k].append(_ret_at(m, t0, s, t1, s1, root))
            rv, vo = _rv_vol(m, t0, t0 + 60 * MIN, s)
            r["rv"][s], r["vol"][s] = rv, vo
        for k in horizons:
            a = np.asarray(r[k], dtype=float)
            r[k] = np.sort(a[np.isfinite(a)])
        ref_cache[tod_fill] = r
        return r

    for size in BARS:
        conf = res["bars"][size]["conf"]
        conf = conf.loc[conf["eligible"] & np.asarray([in_window(d, DEV) for d in conf["day"]])]
        conf = conf.drop_duplicates(["pid", "close_ns"])
        for pid in PATTERNS:
            cp = conf.loc[conf["pid"] == pid]
            if len(cp) < 5:
                out[f"{pid}/{size}m"] = {"n": len(cp)}
                continue
            row: dict[str, Any] = {"n": len(cp)}
            for k, hmin in horizons.items():
                cond, groups = [], []
                for r in cp.itertuples(index=False):
                    s = int(r.sess)
                    d = int(r.d)
                    t0 = int(r.close_ns) + MIN
                    if hmin is None:
                        if s + 1 >= len(m.sessions) or not in_window(m.sessions[s + 1], DEV):
                            continue
                        tod_f = int(r.tod) + 1
                        t1, s1 = ny_ns(m.sessions[s + 1], tod_f), s + 1
                    else:
                        t1, s1 = t0 + hmin * MIN, s
                    x = _ret_at(m, t0, s, t1, s1, root)
                    if math.isfinite(x):
                        cond.append(d * x)
                        groups.append((int(r.tod) + 1, d))
                if len(cond) < 5:
                    continue
                gw: dict[tuple[int, int], int] = {}
                for g in groups:
                    gw[g] = gw.get(g, 0) + 1
                refs = [
                    (ref(td)[k] * dd if dd == 1 else np.sort(-ref(td)[k]), w)
                    for (td, dd), w in gw.items()
                ]
                tot = sum(w for _, w in refs)

                def cdf(x: F64, refs: list[tuple[F64, int]] = refs, tot: int = tot) -> F64:
                    acc = np.zeros_like(np.asarray(x, dtype=float))
                    for arr, w in refs:
                        acc += w * np.searchsorted(arr, x, side="right") / max(len(arr), 1)
                    return acc / tot

                ks = sst.kstest(np.asarray(cond), cdf)
                ref_mean = sum(w * float(arr.mean()) for arr, w in refs) / tot
                row[k] = {
                    "n": len(cond),
                    "ks_stat": float(ks.statistic),
                    "ks_p": float(ks.pvalue),
                    "mean_signed_bp": float(np.mean(cond)),
                    "ref_mean_signed_bp": ref_mean,
                }
            # volatility and volume over the hour after the fill vs prior-20-session medians
            rv_ratio, vol_ratio = [], []
            for r in cp.itertuples(index=False):
                s = int(r.sess)
                t0 = int(r.close_ns) + MIN
                rv, vo = _rv_vol(m, t0, t0 + 60 * MIN, s)
                rf = ref(int(r.tod) + 1)
                prior = [x for x in range(s - 20, s) if x in rf["rv"]]
                if len(prior) < 10 or not math.isfinite(rv):
                    continue
                mrv = float(np.nanmedian([rf["rv"][x] for x in prior]))
                mvo = float(np.nanmedian([rf["vol"][x] for x in prior]))
                if mrv > 0 and mvo > 0:
                    rv_ratio.append(rv / mrv)
                    vol_ratio.append(vo / mvo)
            if rv_ratio:
                lr, lv = np.log(rv_ratio), np.log(np.maximum(vol_ratio, 1e-9))
                row["vol_after"] = {
                    "n": len(rv_ratio),
                    "median_ratio": float(np.median(rv_ratio)),
                    "mean_log_ratio": float(lr.mean()),
                    "t": float(lr.mean() / (lr.std(ddof=1) / math.sqrt(len(lr)))),
                }
                row["volume_after"] = {
                    "median_ratio": float(np.median(vol_ratio)),
                    "mean_log_ratio": float(lv.mean()),
                    "t": float(lv.mean() / (lv.std(ddof=1) / math.sqrt(len(lv)))),
                }
            out[f"{pid}/{size}m"] = row
        print("diag", size, flush=True)
    _write_json(HERE / "diagnostics.json", out)


# =============================================================================================
# Sensitivity (reported only): the catalogue's "no risk cap" alternative, ZN development
# =============================================================================================

NOCAP: Final = ("CP01", "CP02", "CP03", "CP04", "CP05", "CP06", "CP15", "CP17", "CP23", "CP24")


def cmd_sens() -> None:
    """Patterns the 3-ATR risk cap blocks, rerun with the cap off (never decides)."""
    res = load_prepared("ZN", "development")
    m, si = res["m"], res["si"]
    days = sample_days(res, DEV)
    rt = desk_v1_rt("ZN")
    out: dict[str, Any] = {}
    for size in BARS:
        conf = res["bars"][size]["conf"]
        in_dev = np.asarray([in_window(d, DEV) for d in conf["day"]])
        side_ok = conf["d"] * (conf["c"] - conf["stop"]) > 0
        for pid in NOCAP:
            sel = conf.loc[
                (conf["pid"] == pid) & conf["ok_win"] & conf["ok_vol"] & side_ok & in_dev
            ]
            for hyp in HYPS:
                tr = simulate(sel, hyp, m, res["bars"][size]["b"], si, "ZN")
                _, x = daily_matrix({0: tr}, days, rt)
                st = summarise(tr, x[:, 0], rt, days)
                out[setting_id(hyp, pid, "ZN", size) + "-nocap"] = st
    _write_json(HERE / "sensitivity_nocap.json", out)
    print("wrote sensitivity_nocap.json", flush=True)


# =============================================================================================
# Outputs: results.json and trials.jsonl
# =============================================================================================


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def cmd_finish() -> None:
    """Write ``results.json`` (aggregates) and ``trials.jsonl`` from the step outputs."""
    s1 = json.loads((HERE / "stage1.json").read_text())
    s2p = HERE / "stage2.json"
    s2 = json.loads(s2p.read_text()) if s2p.exists() else {"settings": {}, "verdict": {}}
    code = code_hash()
    rows: list[dict[str, Any]] = []

    def add(
        cid: str, sample: str, metric: str, value: Any, unit: str, n: int, cost: str, note: str = ""
    ) -> None:
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": cost,
                "code": code,
                "status": "ok",
                "note": note,
            }
        )

    v1_metrics = {
        "trades": "count",
        "gross_bp_per_trade": "yield bp per trade",
        "net_bp_per_trade": "yield bp per trade",
        "gross_over_round_trip": "ratio",
        "daily_net_mean_bp": "yield bp per session",
        "daily_net_nw_t": "t",
        "gross_daily_nw_t": "t",
        "rw_p": "p",
        "q_bh": "q",
    }
    for root, per in s1["stage1"].items():
        for cid0, st in per.items():
            hyp, pid, _, size = parse_id(cid0)
            cid = setting_id(hyp, pid, root, size)
            n = int(st.get("trades", 0))
            mets = (
                v1_metrics
                if root == "ZN"
                else {
                    k: v1_metrics[k]
                    for k in ("trades", "gross_bp_per_trade", "net_bp_per_trade", "daily_net_nw_t")
                }
            )
            for k, u in mets.items():
                add(
                    cid,
                    "development",
                    k,
                    st.get(k, 0.0 if k == "trades" else None),
                    u,
                    n,
                    "desk-v1",
                )
            add(
                cid,
                "development",
                "net_bp_per_trade",
                st.get("v2_net_bp_per_trade"),
                "yield bp per trade",
                n,
                "desk-v2",
            )
            if root == "ZN":
                add(
                    cid,
                    "development",
                    "daily_net_nw_t",
                    st.get("v2_daily_net_nw_t"),
                    "t",
                    n,
                    "desk-v2",
                )
    for cid0, per_root in s2["settings"].items():
        hyp, pid, _, size = parse_id(cid0)
        for root, per_w in per_root.items():
            cid = setting_id(hyp, pid, root, size)
            for wname, st in per_w.items():
                if wname == "pooled":
                    continue
                n = int(st.get("trades", 0))
                for k in (
                    "trades",
                    "gross_bp_per_trade",
                    "net_bp_per_trade",
                    "daily_net_mean_bp",
                    "daily_net_nw_t",
                    "daily_net_floored_t",
                ):
                    add(
                        cid,
                        wname,
                        k,
                        st.get(k, 0.0 if k == "trades" else None),
                        "count" if k == "trades" else ("t" if k.endswith("_t") else "yield bp"),
                        n,
                        "desk-v1",
                    )
                add(
                    cid,
                    wname,
                    "net_bp_per_trade",
                    st.get("v2_net_bp_per_trade"),
                    "yield bp per trade",
                    n,
                    "desk-v2",
                )
    sp = HERE / "sensitivity_nocap.json"
    sens = json.loads(sp.read_text()) if sp.exists() else {}
    for cid, st in sens.items():
        n = int(st.get("trades", 0))
        note = "sensitivity: risk cap off (catalogue alternative); never decides"
        add(cid, "development", "trades", float(n), "count", n, "desk-v1", note)
        for k, u in (
            ("gross_bp_per_trade", "yield bp per trade"),
            ("net_bp_per_trade", "yield bp per trade"),
            ("daily_net_nw_t", "t"),
        ):
            add(cid, "development", k, st.get(k), u, n, "desk-v1", note)
    with (HERE / "trials.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    summary = {
        "run_id": RUN_ID,
        "code_sha256": code,
        "family": s1["family"],
        "stage2_settings": s1["stage2_settings"],
        "stage2_reason": s1["stage2_reason"],
        "stage2_verdict": s2["verdict"],
        "testable_zn": s1["testable_zn"],
        "zn_stage1": s1["stage1"]["ZN"],
        "replication_stage1": {
            r: {
                k: {
                    m_: v.get(m_)
                    for m_ in ("trades", "gross_bp_per_trade", "net_bp_per_trade", "daily_net_nw_t")
                }
                for k, v in per.items()
            }
            for r, per in s1["stage1"].items()
            if r != "ZN"
        },
        "sensitivity_nocap": sens,
    }
    _write_json(HERE / "results.json", summary)
    print("trials rows", len(rows), flush=True)


def main(argv: Sequence[str]) -> None:
    """Dispatch a sub-command."""
    cmds: dict[str, Callable[[], None]] = {
        "detect": cmd_detect,
        "plots": cmd_plots,
        "stage1": cmd_stage1,
        "stage2": cmd_stage2,
        "diag": cmd_diag,
        "sens": cmd_sens,
        "finish": cmd_finish,
    }
    if len(argv) != 2 or argv[1] not in cmds:
        msg = f"usage: run_a.py {{{'|'.join(cmds)}}}"
        raise SystemExit(msg)
    cmds[argv[1]]()


if __name__ == "__main__":
    main(sys.argv)
