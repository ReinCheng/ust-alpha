# ruff: noqa: PLR0915
# (the loader is one explicit sequence of steps)
"""PAT-2 screener B: data, sessions, calendars and causal bars (intraday book).

Front-contract one-minute bars of one root, actual prices (no back-adjustment), sessions keyed by
the Globex session date. Bars:

- 5, 15, 30 minutes: RTH only (08:20-15:00 New York), anchored at 08:20; the last 15- and
  30-minute bar is a stub ending at 15:00.
- 60 minutes: all hours, anchored at 18:00 New York (23 bars a Globex day).

A bar is known at its close (``ts_close``, UTC ns). ``atr_prev[t]`` is Wilder's ATR(14) through bar
t-1 (the value a decision at the close of bar t may use); it restarts at every contract segment.
``rvol[t]`` is bar t's volume over the median volume of the same bar-of-day in the prior 20
sessions (today excluded; at least 10 sessions).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

type F64 = npt.NDArray[np.float64]
type I64 = npt.NDArray[np.int64]
type B1 = npt.NDArray[np.bool_]

NY: Final = "America/New_York"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
SEAL: Final = date(2025, 1, 1)
RTH_LO: Final = 8 * 60 + 20  # 08:20 New York, minute of day
RTH_HI: Final = 15 * 60  # 15:00
OPEN_LO: Final = RTH_LO  # entries only at decision times in 08:20..14:30 (inclusive)
OPEN_HI: Final = 14 * 60 + 30
FLAT_AT: Final = 14 * 60 + 55
DAILY_WINDOWS: Final = ((8 * 60, 9 * 60), (9 * 60 + 30, 10 * 60 + 30))
AUCTION_WINDOW: Final = (12 * 60 + 30, 13 * 60 + 30)
FOMC_FROM: Final = 13 * 60 + 30
FOMC_LEAD: Final = 30
DAY_END: Final = 24 * 60
ATR_N: Final = 14
RVOL_N: Final = 20
RVOL_MIN: Final = 10
ROOTS: Final = ("ZN", "ZT", "ZF", "ZB", "UB")
BAR_SIZES: Final = (5, 15, 30, 60)
# Duration proxies (yield bp = price return / duration): batch 7 (ZF, ZN, ZB, UB); ZT from
# ustalpha.book.mtm_sources (ZT is not in batch 7).
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.4, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}
# Round-number grid (catalogue CP21): ZT 1/8, ZF 1/4, ZN 1/2, ZB and UB one point.
GRID: Final[dict[str, float]] = {"ZT": 0.125, "ZF": 0.25, "ZN": 0.5, "ZB": 1.0, "UB": 1.0}
SPEC_TICK: Final[dict[str, float]] = {
    "ZT": 1 / 256,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
_NS_MIN: Final = 60_000_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class Minutes:
    """Front-contract one-minute bars of one root (rows in time order)."""

    ts: I64  # minute start, UTC ns
    mod: I64  # New York minute of day of the minute start
    sess: I64  # session index
    op: F64
    hi: F64
    lo: F64
    cl: F64
    vol: F64


@dataclass(frozen=True, slots=True, kw_only=True)
class Sessions:
    """Per-session facts of one root."""

    dates: tuple[date, ...]
    seg: I64  # contract segment id (changes at every roll)
    symbol: tuple[str, ...]
    tick: F64  # minimum tick of the session's contract (price points)
    regular: B1  # full RTH session (not an early close or holiday)
    roll_skip: B1  # two sessions before a roll through the roll session
    blocked: tuple[tuple[tuple[int, int], ...], ...]  # quiet windows (NY minutes, half-open)
    rth_open: F64  # open of the first RTH minute (NaN if none)
    start_ns: I64  # 18:00 New York of the day before the session date, UTC ns


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Bars of one size for one root, with causal ATR and relative volume."""

    size: int
    ts_close: I64  # UTC ns
    close_mod: I64  # New York minute of day of the close
    sess: I64
    seg: I64
    bod: I64  # bar of day (bin)
    op: F64
    hi: F64
    lo: F64
    cl: F64
    vol: F64
    atr_prev: F64  # ATR(14) through t-1
    rvol: F64


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars (New York dates and minutes)."""

    fomc_from: dict[date, int]
    auction_days: frozenset[date]
    bls_days: frozenset[date]


def _hhmm(s: str) -> int:
    t = time.fromisoformat(s.strip())
    return t.hour * 60 + t.minute


def load_calendars(repo: Path) -> Calendars:
    """FOMC block start (min of 13:30 and statement - 30 min), coupon auction days, BLS days."""
    fomc = pd.read_csv(repo / "configs/calendars/fomc_events.csv", dtype=str)
    fb: dict[date, int] = {}
    for d, st in zip(fomc["date"], fomc["statement_et"], strict=True):
        day = date.fromisoformat(d)
        fb[day] = min(fb.get(day, DAY_END), FOMC_FROM, _hhmm(st) - FOMC_LEAD)
    auc = pd.read_csv(repo / "configs/calendars/treasury_auctions_notes_bonds.csv", dtype=str)
    bls = pd.read_csv(repo / "configs/events/us_bls_0830_2009_2026.csv", dtype=str)
    return Calendars(
        fomc_from=fb,
        auction_days=frozenset(date.fromisoformat(d) for d in auc["auction_date"]),
        bls_days=frozenset(date.fromisoformat(d) for d in bls["date"]),
    )


def blocked_windows(day: date, cal: Calendars) -> tuple[tuple[int, int], ...]:
    """Quiet windows of a session date (catalogue 3.3; wave-1 reading: daily windows every day)."""
    out = list(DAILY_WINDOWS)
    if day in cal.auction_days:
        out.append(AUCTION_WINDOW)
    if day in cal.fomc_from:
        out.append((cal.fomc_from[day], DAY_END))
    return tuple(sorted(out))


def infer_tick(prices: F64, spec: float) -> float:
    """Coarsest tick in {spec, 2 spec, 4 spec} on whose grid every price lies (date-true tick)."""
    for mult in (4.0, 2.0):
        g = spec * mult
        if np.all(np.abs(prices / g - np.round(prices / g)) < 1e-6):
            return g
    return spec


def load_minutes(
    data_dir: Path, root: str, cal: Calendars, *, end: date
) -> tuple[Minutes, Sessions]:
    """Front-contract one-minute bars of ``root`` for sessions DEV_START..end (end < 2025-01-01).

    Raises:
        ValueError: if ``end`` reaches the seal or no data is found.
    """
    if end >= SEAL:
        msg = f"session end {end} reaches the sealed window ({SEAL})"
        raise ValueError(msg)
    rolls = pd.read_parquet(data_dir / "ref/v1/rolls_volume.parquet")
    rolls = rolls.loc[rolls["root"] == root, ["session_date", "front_symbol", "rolled"]]
    rolls = rolls.assign(session_date=rolls["session_date"].dt.date)
    rolls = rolls.sort_values("session_date").reset_index(drop=True)
    # roll skip: two sessions before each roll session through the roll session
    skip = np.zeros(len(rolls), dtype=bool)
    for i in np.flatnonzero(rolls["rolled"].to_numpy()):
        skip[max(0, i - 2) : i + 1] = True
    rolls = rolls.assign(roll_skip=skip)
    rolls = rolls[(rolls["session_date"] >= DEV_START) & (rolls["session_date"] <= end)]
    frames = []
    base = data_dir / f"norm/v1/ohlcv-1m/root={root}"
    for y in range(DEV_START.year, end.year + 1):
        part = base / f"year={y}"
        if not part.is_dir():
            continue
        frames.append(
            pd.read_parquet(
                part,
                columns=[
                    "ts_event",
                    "open",
                    "high",
                    "low",
                    "close",
                    "volume",
                    "symbol",
                    "session_date",
                ],
            )
        )
    if not frames:
        msg = f"no one-minute data for {root}"
        raise ValueError(msg)
    raw = pd.concat(frames, ignore_index=True)
    raw = raw.merge(rolls, on="session_date", how="inner")
    raw = raw[raw["symbol"] == raw["front_symbol"]].sort_values("ts_event")
    raw = raw.reset_index(drop=True)
    if raw.empty:
        msg = f"no front-contract rows for {root}"
        raise ValueError(msg)
    if max(raw["session_date"]) >= SEAL:
        msg = "sealed data loaded"
        raise ValueError(msg)
    ny = raw["ts_event"].dt.tz_convert(NY)
    mod = (ny.dt.hour * 60 + ny.dt.minute).to_numpy(dtype=np.int64)
    sdates = sorted(set(raw["session_date"]))
    sidx = {d: i for i, d in enumerate(sdates)}
    sess = raw["session_date"].map(sidx).to_numpy(dtype=np.int64)
    info = rolls.set_index("session_date").loc[sdates]
    syms = tuple(str(s) for s in info["front_symbol"])
    seg = np.zeros(len(sdates), dtype=np.int64)
    for i in range(1, len(sdates)):
        seg[i] = seg[i - 1] + (syms[i] != syms[i - 1])
    cl = raw["close"].to_numpy(dtype=float)
    tick_by_sym: dict[str, float] = {}
    for s, g in raw.groupby("symbol", sort=False):
        tick_by_sym[str(s)] = infer_tick(g["close"].to_numpy(dtype=float), SPEC_TICK[root])
    rth = (mod >= RTH_LO) & (mod < RTH_HI)
    cnt = np.bincount(sess[rth], minlength=len(sdates))
    last = np.full(len(sdates), -1, dtype=np.int64)
    np.maximum.at(last, sess[rth], mod[rth])
    first_rth = np.full(len(sdates), -1, dtype=np.int64)
    rth_idx = np.flatnonzero(rth)
    _, first_pos = np.unique(sess[rth_idx], return_index=True)
    rth_open = np.full(len(sdates), np.nan)
    first_rth[np.unique(sess[rth_idx])] = rth_idx[first_pos]
    ok = first_rth >= 0
    rth_open[ok] = raw["open"].to_numpy(dtype=float)[first_rth[ok]]
    regular = (cnt >= 300) & (last >= RTH_HI - 10)
    start = (
        pd.to_datetime(pd.Series(sdates)) - pd.Timedelta(days=1) + pd.Timedelta(hours=18)
    ).dt.tz_localize(NY)
    sessions = Sessions(
        dates=tuple(sdates),
        seg=seg,
        symbol=syms,
        tick=np.array([tick_by_sym[s] for s in syms]),
        regular=regular,
        roll_skip=info["roll_skip"].to_numpy(dtype=bool),
        blocked=tuple(blocked_windows(d, cal) for d in sdates),
        rth_open=rth_open,
        start_ns=start.dt.tz_convert("UTC").dt.as_unit("ns").astype("int64").to_numpy(),
    )
    minutes = Minutes(
        ts=raw["ts_event"].dt.as_unit("ns").astype("int64").to_numpy(),
        mod=mod,
        sess=sess,
        op=raw["open"].to_numpy(dtype=float),
        hi=raw["high"].to_numpy(dtype=float),
        lo=raw["low"].to_numpy(dtype=float),
        cl=cl,
        vol=raw["volume"].to_numpy(dtype=float),
    )
    return minutes, sessions


def wilder_atr_prev(hi: F64, lo: F64, cl: F64, seg: I64, n: int = ATR_N) -> F64:
    """Wilder ATR(n) through bar t-1 at each t, restarted at every segment (NaN in warm-up)."""
    out = np.full(len(hi), np.nan)
    starts = np.flatnonzero(np.r_[True, seg[1:] != seg[:-1]])
    ends = np.r_[starts[1:], len(hi)]
    for a, b in zip(starts, ends, strict=True):
        h, lw, c = hi[a:b], lo[a:b], cl[a:b]
        pc = np.r_[np.nan, c[:-1]]
        tr = np.fmax(h - lw, np.fmax(np.abs(h - pc), np.abs(lw - pc)))
        tr[0] = h[0] - lw[0]
        m = len(tr)
        if m <= n:
            continue
        atr = np.full(m, np.nan)
        atr[n - 1] = tr[:n].mean()
        for i in range(n, m):
            atr[i] = (atr[i - 1] * (n - 1) + tr[i]) / n
        out[a + 1 : b] = atr[:-1]
    return out


def relative_volume(vol: F64, sess: I64, bod: I64) -> F64:
    """Volume over the median of the same bar-of-day in the prior 20 sessions (>= 10 needed)."""
    df = pd.DataFrame({"v": vol, "s": sess, "b": bod, "i": np.arange(len(vol))})
    df = df.sort_values(["b", "s"])
    med = (
        df.groupby("b")["v"]
        .transform(lambda x: x.rolling(RVOL_N, min_periods=RVOL_MIN).median().shift(1))
        .to_numpy()
    )
    out = np.full(len(vol), np.nan)
    out[df["i"].to_numpy()] = np.where(med > 0, df["v"].to_numpy() / med, np.nan)
    return out


def make_bars(minutes: Minutes, sessions: Sessions, size: int) -> Bars:
    """Causal bars of ``size`` minutes (RTH 08:20 grid for 5-30, all-hours 18:00 grid for 60)."""
    m = minutes
    if size == 60:
        sm = (m.mod - 18 * 60) % DAY_END
        keep = sm < 23 * 60
        binv = sm // 60
        close_off = (binv + 1) * 60  # minutes after the 18:00 session start
    elif size in {5, 15, 30}:
        keep = (m.mod >= RTH_LO) & (m.mod < RTH_HI)
        binv = (m.mod - RTH_LO) // size
        close_off = np.minimum((binv + 1) * size, RTH_HI - RTH_LO) + (RTH_LO - 18 * 60 + DAY_END)
    else:
        msg = f"unsupported bar size {size}"
        raise ValueError(msg)
    idx = np.flatnonzero(keep)
    key = m.sess[idx] * 64 + binv[idx]
    brk = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    ends = np.r_[brk[1:], len(idx)]
    first, lastm = idx[brk], idx[ends - 1]
    op = m.op[first]
    cl = m.cl[lastm]
    hi = np.maximum.reduceat(m.hi[idx], brk)
    lo = np.minimum.reduceat(m.lo[idx], brk)
    vol = np.add.reduceat(m.vol[idx], brk)
    sess = m.sess[first]
    bod = binv[first]
    # close time: session start (18:00 NY the day before) + offset, in local wall-clock minutes
    off = close_off[first]
    local = (
        pd.to_datetime(pd.Series(np.array(sessions.dates, dtype="datetime64[D]")[sess]))
        - pd.Timedelta(days=1)
        + pd.Timedelta(hours=18)
        + pd.to_timedelta(off, unit="min")
    )
    ts_close = (
        local.dt.tz_localize(NY, nonexistent="shift_forward", ambiguous=True)
        .dt.tz_convert("UTC")
        .dt.as_unit("ns")
        .astype("int64")
        .to_numpy()
    )
    close_mod = (18 * 60 + off) % DAY_END
    seg = sessions.seg[sess]
    return Bars(
        size=size,
        ts_close=ts_close,
        close_mod=close_mod.astype(np.int64),
        sess=sess,
        seg=seg,
        bod=bod.astype(np.int64),
        op=op,
        hi=hi,
        lo=lo,
        cl=cl,
        vol=vol,
        atr_prev=wilder_atr_prev(hi, lo, cl, seg),
        rvol=relative_volume(vol, sess, bod),
    )


def price_at(minutes: Minutes, t_ns: I64 | Sequence[int]) -> tuple[I64, F64]:
    """Index of the last minute starting before ``t_ns`` and its close (the price at t_ns)."""
    i = np.searchsorted(minutes.ts, np.asarray(t_ns), side="left") - 1
    return i, minutes.cl[np.maximum(i, 0)]


def ny_ns(sessions: Sessions, s: int, mod: int) -> int:
    """UTC ns of New York minute-of-day ``mod`` on session ``s``'s date."""
    ts = pd.Timestamp(sessions.dates[s]) + pd.Timedelta(minutes=mod)
    return int(ts.tz_localize(NY).tz_convert("UTC").as_unit("ns").value)
