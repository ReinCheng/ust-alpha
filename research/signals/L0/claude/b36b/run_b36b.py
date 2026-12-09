# ruff: noqa: PLR0912, PLR0915, PLR0917
"""L0 batch 36 screen B (Claude, second implementation): seven intraday practitioner cards.

TAILREV-1, SMT-1, ONINV-1, SETLVL-1, OPENVOL-1, FVG-1 and RELBRK-1, from
``research/signals/L0/batch_2026-12-08_b36_unconv_intraday.md``. The numbered rulings are in
``REPORT.md`` (written before any return was computed). Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b36b/run_b36b.py

Reads 1-minute bars of ZN, ZF, ZB and UB and 1-second bars of ZN, ZF and ZB, partitions
``year <= 2024`` only, rows filtered to sessions before 2025-01-01, plus front-contract
settlements from ``ref/v1/daily_stats``. Writes ``results.json`` and ``trials.jsonl`` next to this
file: aggregates only (no price level, no trade ledger, no desk-cost parameter).
"""

import hashlib
import json
import math
import os
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
K_DV01: Final = 3.0
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
EPOCH: Final = date(1970, 1, 1)
MIN_NS: Final = 60_000_000_000
SEC_NS: Final = 1_000_000_000
NMIN: Final = 1380  # one-minute slots of a session, 18:00 (previous day) to 17:00
EPS: Final = 1e-9
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DEV_YEARS: Final = (date(2018, 12, 31) - date(2010, 6, 7)).days / 365.25
ROOTS: Final = ("ZN", "ZF", "ZB", "UB")
SEC_ROOTS: Final = ("ZN", "ZB", "ZF")
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "ZF": 4.5, "ZB": 15.0, "UB": 22.0}
TICK: Final[dict[str, float]] = {"ZN": 1 / 64, "ZF": 1 / 128, "ZB": 1 / 32, "UB": 1 / 32}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
DQ_DAYS: Final = ("2014-10-03", "2020-02-27", "2020-02-28", "2020-06-30")
EARLY_CLOSE_COL: Final = 1350  # 16:30
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
ZZ_K: Final = 2.0
ATR_N: Final = 14
FVG_K: Final = 0.15
OV_HIST: Final = 60
OV_Q: Final = 90.0
ONINV_MIN_BARS: Final = 30
ONINV_VW: Final = 0.9
SET_MAX_GAP_DAYS: Final = 5
BOUNCE_LEVELS: Final = 20
BOUNCE_SEED: Final = 20261208


class SealError(AssertionError):
    """Raised when anything dated on or after 2025-01-01 would be read."""


# ---------------------------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------------------------


def col(h: int, m: int) -> int:
    """One-minute slot of New York wall time h:m in a session that opens at 18:00."""
    return ((h * 60 + m) - 18 * 60) % 1440


def eday(d: date) -> int:
    """Days since 1970-01-01."""
    return (d - EPOCH).days


def from_eday(k: int) -> date:
    """Inverse of ``eday``."""
    return EPOCH + timedelta(days=int(k))


def ny_ns(days: IntArray, sec: int) -> IntArray:
    """UTC ns of New York wall time ``sec`` s after midnight of each epoch day (may be < 0)."""
    base = pd.DatetimeIndex(np.asarray(days, dtype="int64").astype("datetime64[D]"))
    local = (base + pd.Timedelta(seconds=sec)).tz_localize(NY)
    return np.asarray(local.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def session_open_ns(days: IntArray) -> IntArray:
    """UTC ns of 18:00 New York on the calendar day before each session date."""
    return ny_ns(days, -6 * 3600)


def check_sealed(days: Iterable[int]) -> None:
    """Fail closed if any epoch day is on or after 2025-01-01."""
    arr = np.asarray(list(days), dtype=np.int64)
    if arr.size and int(arr.max()) >= eday(SEAL):
        msg = f"a session on or after {SEAL} was loaded"
        raise SealError(msg)


def window_of(day: int) -> str | None:
    """Window name of an epoch day, or None."""
    d = from_eday(day)
    for name, (lo, hi) in WINDOWS.items():
        if lo <= d <= hi:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Loading (sealed)
# ---------------------------------------------------------------------------------------------


def _partition(root: str, year: int, schema: str) -> Path:
    if year >= SEAL.year:
        msg = f"partition year={year} is sealed"
        raise SealError(msg)
    path = DATA_DIR / "norm" / "v1" / schema / f"root={root}" / f"year={year}"
    if not path.is_dir():
        msg = f"missing partition {schema} {root} {year}"
        raise FileNotFoundError(msg)
    return path


def read_bars(root: str, year: int, schema: str) -> dict[str, npt.NDArray[Any]]:
    """OHLCV rows of one root-year with session dates in that year and before the seal."""
    path = _partition(root, year, schema)
    lo = date(year, 1, 1)
    hi = min(date(year, 12, 31), SEAL - timedelta(days=1))
    flt = (pc.field("session_date") >= pa.scalar(lo, pa.date32())) & (
        pc.field("session_date") <= pa.scalar(hi, pa.date32())
    )
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=[
            "ts_event",
            "instrument_id",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "session_date",
        ],
        filter=flt,
    )
    out = {
        "ts": pc.cast(tbl["ts_event"], pa.int64()).to_numpy(),
        "iid": pc.cast(tbl["instrument_id"], pa.int64()).to_numpy(),
        "o": tbl["open"].to_numpy(),
        "h": tbl["high"].to_numpy(),
        "l": tbl["low"].to_numpy(),
        "c": tbl["close"].to_numpy(),
        "v": pc.cast(tbl["volume"], pa.float64()).to_numpy(),
        "day": pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()).to_numpy(),
    }
    check_sealed(out["day"])
    return out


def load_fronts(root: str) -> pd.Series:
    """Front instrument id by session epoch day (sessions before the seal only)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"] == root]
    day = r["session_date"].to_numpy().astype("datetime64[D]").astype(np.int64)
    s = pd.Series(r["front_id"].to_numpy(dtype=float), index=pd.Index(day, name="day"))
    s = s.loc[s.index < eday(SEAL)]
    return s.loc[~s.index.duplicated()]


@dataclass(slots=True)
class Grid:
    """One-minute front bars of a root on the ZN session calendar: arrays (session, slot)."""

    root: str
    days: IntArray
    iid: FloatArray  # front instrument per session (NaN if none)
    o: npt.NDArray[np.float32]
    h: npt.NDArray[np.float32]
    low: npt.NDArray[np.float32]
    c: npt.NDArray[np.float32]
    v: npt.NDArray[np.float32]
    cf: npt.NDArray[np.float32]  # close forward-filled along the session
    open_ns: IntArray
    dropped_outside_frame: int = 0


def ffill_rows(a: npt.NDArray[np.float32]) -> npt.NDArray[np.float32]:
    """Forward-fill NaN along axis 1 (within each session)."""
    n, m = a.shape
    idx = np.where(~np.isnan(a), np.arange(m)[None, :], 0)
    np.maximum.accumulate(idx, axis=1, out=idx)
    out = a[np.arange(n)[:, None], idx]
    first_nan = np.isnan(a[:, :1]) & (idx == 0)
    out[first_nan] = np.nan
    return out


def zn_session_days() -> IntArray:
    """Session epoch days with ZN front 1-minute bars, 2010-06-07..2024-12-31."""
    fronts = load_fronts("ZN")
    days: set[int] = set()
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        b = read_bars("ZN", year, "ohlcv-1m")
        fr = fronts.reindex(b["day"]).to_numpy()
        days.update(np.unique(b["day"][(b["iid"] == fr) & (b["v"] > 0)]).tolist())
    arr = np.array(sorted(days), dtype=np.int64)
    lo, hi = eday(WINDOWS["development"][0]), eday(WINDOWS["recent"][1])
    arr = arr[(arr >= lo) & (arr <= hi)]
    check_sealed(arr)
    return arr


def load_grid(root: str, days: IntArray) -> Grid:
    """Front 1-minute bars of ``root`` on the session calendar ``days`` (rulings 2-4)."""
    fronts = load_fronts(root)
    n = days.size
    shape = (n, NMIN)
    o = np.full(shape, np.nan, dtype=np.float32)
    h = np.full(shape, np.nan, dtype=np.float32)
    lo_ = np.full(shape, np.nan, dtype=np.float32)
    c = np.full(shape, np.nan, dtype=np.float32)
    v = np.zeros(shape, dtype=np.float32)
    open_ns = session_open_ns(days)
    dropped = 0
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        b = read_bars(root, year, "ohlcv-1m")
        fr = fronts.reindex(b["day"]).to_numpy()
        keep = (b["iid"] == fr) & (b["v"] > 0)
        row = np.searchsorted(days, b["day"])
        rowc = np.minimum(row, n - 1)
        on_cal = (row < n) & (days[rowc] == b["day"])
        keep &= on_cal
        slot = (b["ts"] - open_ns[rowc]) // MIN_NS
        inside = (slot >= 0) & (slot < NMIN)
        dropped += int(np.sum(keep & ~inside))
        keep &= inside
        r, s = rowc[keep], slot[keep]
        o[r, s] = b["o"][keep]
        h[r, s] = b["h"][keep]
        lo_[r, s] = b["l"][keep]
        c[r, s] = b["c"][keep]
        v[r, s] = b["v"][keep]
        print(f"loaded 1m {root} {year}", file=sys.stderr)
    iid = fronts.reindex(days).to_numpy(dtype=float)
    return Grid(
        root=root,
        days=days,
        iid=iid,
        o=o,
        h=h,
        low=lo_,
        c=c,
        v=v,
        cf=ffill_rows(c),
        open_ns=open_ns,
        dropped_outside_frame=dropped,
    )


@dataclass(frozen=True, slots=True)
class Tape:
    """Front 1-second bars of one root-year, sorted by start time."""

    root: str
    ts: IntArray
    o: FloatArray
    h: FloatArray
    low: FloatArray
    c: FloatArray


def load_tape(root: str, year: int) -> Tape:
    """Front-contract 1-second bars with volume of one root-year."""
    fronts = load_fronts(root)
    b = read_bars(root, year, "ohlcv-1s")
    fr = fronts.reindex(b["day"]).to_numpy()
    keep = (b["iid"] == fr) & (b["v"] > 0)
    order = np.argsort(b["ts"][keep], kind="stable")
    return Tape(
        root=root,
        ts=b["ts"][keep][order],
        o=b["o"][keep][order].astype(float),
        h=b["h"][keep][order].astype(float),
        low=b["l"][keep][order].astype(float),
        c=b["c"][keep][order].astype(float),
    )


@dataclass(frozen=True, slots=True)
class Settles:
    """Settlement prices by instrument: sorted trade epoch days and prices."""

    by_iid: Mapping[int, tuple[IntArray, FloatArray]]
    max_day: int


def load_settles(root: str) -> Settles:
    """Settlements of every instrument of ``root`` with trade dates before the seal (ruling 10)."""
    path = DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}"
    flt = pc.field("trade_date") < pa.scalar(SEAL, pa.date32())
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=["instrument_id", "trade_date", "settle_px"], filter=flt
    )
    df = pd.DataFrame(
        {
            "iid": pc.cast(tbl["instrument_id"], pa.int64()).to_numpy(),
            "day": pc.cast(pc.cast(tbl["trade_date"], pa.int32()), pa.int64()).to_numpy(),
            "px": tbl["settle_px"].to_numpy(zero_copy_only=False),
        }
    )
    df = df.loc[np.isfinite(df["px"].to_numpy(dtype=float))]
    df = df.sort_values(["iid", "day"]).drop_duplicates(["iid", "day"], keep="last")
    check_sealed(df["day"].to_numpy())
    by: dict[int, tuple[IntArray, FloatArray]] = {}
    for k, g in df.groupby("iid"):
        by[int(k)] = (g["day"].to_numpy(dtype=np.int64), g["px"].to_numpy(dtype=float))
    return Settles(by_iid=by, max_day=int(df["day"].max()))


def prior_settle(st: Settles, days: IntArray, iid: FloatArray) -> FloatArray:
    """Settlement of each session's instrument on its latest trade date before the session."""
    out = np.full(days.size, np.nan)
    for i, (d, k) in enumerate(zip(days, iid, strict=True)):
        if not np.isfinite(k) or int(k) not in st.by_iid:
            continue
        dd, px = st.by_iid[int(k)]
        j = int(np.searchsorted(dd, d, side="left")) - 1
        if j >= 0 and d - dd[j] <= SET_MAX_GAP_DAYS:
            out[i] = px[j]
    return out


def same_day_settle(st: Settles, days: IntArray, iid: FloatArray) -> tuple[FloatArray, FloatArray]:
    """Settlement of each session's instrument on the session date and on its previous date."""
    today = np.full(days.size, np.nan)
    prev = np.full(days.size, np.nan)
    for i, (d, k) in enumerate(zip(days, iid, strict=True)):
        if not np.isfinite(k) or int(k) not in st.by_iid:
            continue
        dd, px = st.by_iid[int(k)]
        j = int(np.searchsorted(dd, d, side="left"))
        if j < dd.size and dd[j] == d:
            today[i] = px[j]
            if j >= 1:
                prev[i] = px[j - 1]
    return today, prev


# ---------------------------------------------------------------------------------------------
# Calendars and exclusions
# ---------------------------------------------------------------------------------------------


def good_friday(year: int) -> date:
    """Good Friday (Gregorian Easter minus two days, anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = (h + ell - 7 * m + 114) % 31 + 1
    return date(year, month, day) - timedelta(days=2)


def bond_closures(lo: date, hi: date) -> frozenset[date]:
    """US federal holidays (observed) and Good Fridays between ``lo`` and ``hi``."""
    fed = {x.date() for x in USFederalHolidayCalendar().holidays(lo, hi)}
    gf = {good_friday(y) for y in range(lo.year, hi.year + 1)}
    return frozenset(x for x in fed | gf if lo <= x <= hi)


def _prev_business(d: date, closed: frozenset[date]) -> date:
    cur = d - timedelta(days=1)
    while cur.weekday() >= 5 or cur in closed:
        cur -= timedelta(days=1)
    return cur


def sifma_early(year: int) -> frozenset[date]:
    """SIFMA early-close rule list of one year (ruling 9)."""
    closed = bond_closures(date(year - 1, 12, 1), date(year + 1, 1, 31))
    out = {good_friday(year) - timedelta(days=1)}
    may31 = date(year, 5, 31)
    memorial = may31 - timedelta(days=may31.weekday())
    out.add(memorial - timedelta(days=3))
    out.add(_prev_business(date(year, 7, 4), closed))
    nov1 = date(year, 11, 1)
    thanks = nov1 + timedelta(days=(3 - nov1.weekday()) % 7 + 21)
    out.add(thanks + timedelta(days=1))
    out.add(_prev_business(date(year, 12, 25), closed))
    dec31 = date(year, 12, 31)
    while dec31.weekday() >= 5:
        dec31 -= timedelta(days=1)
    out.add(dec31)
    return frozenset(out)


def parse_hhmm(text: str) -> int:
    """Minutes after midnight of ``HH:MM`` or ``HH:MM AM/PM``."""
    t = text.strip()
    if t.endswith(("AM", "PM")):
        hm, ap = t[:-2].strip(), t[-2:]
        hh, mm = (int(x) for x in hm.split(":"))
        return (hh % 12 + (12 if ap == "PM" else 0)) * 60 + mm
    hh, mm = (int(x) for x in t.split(":"))
    return hh * 60 + mm


@dataclass(frozen=True, slots=True)
class Events:
    """Event calendars cut at the seal (epoch days; minutes after midnight New York)."""

    bls0830: frozenset[int]
    rel1000: frozenset[int]
    fomc: tuple[tuple[int, int], ...]  # (day, minute) of every statement
    fomc_sched: frozenset[int]
    auctions: tuple[tuple[int, int], ...]


def load_events() -> Events:
    """Read the release, FOMC and auction calendars (ruling 8), rows before 2025 only."""

    def _d(x: Any) -> date:
        return pd.Timestamp(x).date()

    ev = REPO_ROOT / "configs" / "events"
    cal = REPO_ROOT / "configs" / "calendars"
    bls = pd.read_csv(ev / "us_bls_0830_2009_2026.csv", comment="#")
    bls_days = frozenset(
        eday(_d(x))
        for x, t in zip(bls["date"], bls["time_et"], strict=True)
        if _d(x) < SEAL and str(t).strip() == "08:30"
    )
    r10 = pd.read_csv(ev / "us_1000_rule_releases.csv", comment="#")
    r10_days = frozenset(
        eday(_d(x))
        for x, t in zip(r10["date"], r10["time_et"], strict=True)
        if _d(x) < SEAL and str(t).strip() == "10:00"
    )
    fomc = pd.read_csv(cal / "fomc_events.csv")
    rows = [
        (eday(_d(x)), parse_hhmm(str(t)), int(s))
        for x, t, s in zip(fomc["date"], fomc["statement_et"], fomc["scheduled"], strict=True)
        if _d(x) < SEAL and isinstance(t, str) and ":" in t
    ]
    auc = pd.read_csv(cal / "treasury_auctions_notes_bonds.csv")
    auctions = tuple(
        (eday(_d(x)), parse_hhmm(t))
        for x, t in zip(auc["auction_date"], auc["closing_time_comp"], strict=True)
        if _d(x) < SEAL and isinstance(t, str) and ":" in t
    )
    return Events(
        bls0830=bls_days,
        rel1000=r10_days,
        fomc=tuple((d, m) for d, m, _ in rows),
        fomc_sched=frozenset(d for d, _, s in rows if s == 1),
        auctions=auctions,
    )


def rth_rows(zn: Grid) -> BoolArray:
    """Sessions with at least one ZN front bar starting 08:20-14:59."""
    return np.asarray(np.any(~np.isnan(zn.c[:, col(8, 20) : col(15, 0)]), axis=1))


def common_excluded(zn: Grid) -> tuple[BoolArray, dict[str, int]]:
    """Common session exclusions (ruling 9)."""
    days = zn.days
    dl = [from_eday(k) for k in days]
    lo, hi = dl[0], dl[-1]
    closed = bond_closures(lo - timedelta(days=7), hi + timedelta(days=7))
    sifma = set().union(*(sifma_early(y) for y in range(lo.year, hi.year + 1)))
    has = ~np.isnan(zn.c)
    last_col = np.where(has.any(axis=1), NMIN - 1 - np.argmax(has[:, ::-1], axis=1), -1)
    rth = rth_rows(zn)
    dq = {date.fromisoformat(x) for x in DQ_DAYS}
    flags = {
        "early_close": np.array(
            [(d in sifma) or (lc < EARLY_CLOSE_COL) for d, lc in zip(dl, last_col, strict=True)]
        ),
        "bond_closure": np.array([d in closed for d in dl]),
        "data_quality": np.array([d in dq for d in dl]),
        "no_rth": ~rth,
    }
    out = np.zeros(days.size, dtype=bool)
    for v in flags.values():
        out |= v
    return out, {k: int(v.sum()) for k, v in flags.items()}


# ---------------------------------------------------------------------------------------------
# Bar aggregation, ATR and zigzag (rulings 4, 12)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Bars:
    """Clock-aligned k-minute bars with a trade, flattened in time order."""

    k: int
    nslot: int
    flat: IntArray  # row * nslot + slot
    row: IntArray
    slot: IntArray
    o: FloatArray
    h: FloatArray
    low: FloatArray
    c: FloatArray
    first_col: IntArray  # one-minute slot of the first trade in the bar
    cid: FloatArray  # contract id
    atr_prev: FloatArray  # Wilder ATR(14) of the previous bar of the same contract


def aggregate(g: Grid, k: int) -> Bars:
    """K-minute bars from the one-minute grid (groups aligned to the clock)."""
    n = g.days.size
    m = NMIN // k
    has = ~np.isnan(g.c).reshape(n, m, k)
    anyb = has.any(axis=2)
    first = np.argmax(has, axis=2)
    last = k - 1 - np.argmax(has[:, :, ::-1], axis=2)
    oo = g.o.reshape(n, m, k)
    cc = g.c.reshape(n, m, k)
    ii, jj = np.meshgrid(np.arange(n), np.arange(m), indexing="ij")
    o = oo[ii, jj, first]
    c = cc[ii, jj, last]
    with np.errstate(all="ignore"):
        hh = np.nanmax(np.where(has, g.h.reshape(n, m, k), -np.inf), axis=2)
        ll = np.nanmin(np.where(has, g.low.reshape(n, m, k), np.inf), axis=2)
    rr, ss = np.nonzero(anyb)
    cid = g.iid[rr]
    ok = np.isfinite(cid)
    rr, ss, cid = rr[ok], ss[ok], cid[ok]
    h = hh[rr, ss].astype(float)
    lo = ll[rr, ss].astype(float)
    cl = c[rr, ss].astype(float)
    return Bars(
        k=k,
        nslot=m,
        flat=(rr * m + ss).astype(np.int64),
        row=rr.astype(np.int64),
        slot=ss.astype(np.int64),
        o=o[rr, ss].astype(float),
        h=h,
        low=lo,
        c=cl,
        first_col=(ss * k + first[rr, ss]).astype(np.int64),
        cid=cid,
        atr_prev=wilder_atr_prev(h, lo, cl, cid),
    )


def wilder_atr_prev(h: FloatArray, lo: FloatArray, c: FloatArray, cid: FloatArray) -> FloatArray:
    """ATR(14) of the previous bar of the same contract (NaN until defined)."""
    n = h.size
    out = np.full(n, np.nan)
    hl, ll_, cl, cd = h.tolist(), lo.tolist(), c.tolist(), cid.tolist()
    atr = math.nan
    trs: list[float] = []
    for i in range(n):
        if i > 0 and cd[i] == cd[i - 1]:
            out[i] = atr
            pc_ = cl[i - 1]
            tr = max(hl[i] - ll_[i], abs(hl[i] - pc_), abs(ll_[i] - pc_))
        else:
            atr = math.nan
            trs = []
            tr = hl[i] - ll_[i]
        if math.isnan(atr):
            trs.append(tr)
            if len(trs) == ATR_N:
                atr = sum(trs) / ATR_N
        else:
            atr = (atr * (ATR_N - 1) + tr) / ATR_N
    return out


@dataclass(frozen=True, slots=True)
class Pivots:
    """Confirmed zigzag pivots (indices into a Bars object)."""

    kind: IntArray  # +1 swing high, -1 swing low
    price: FloatArray
    i_ext: IntArray
    i_conf: IntArray


def zigzag(
    h: FloatArray, lo: FloatArray, atr_prev: FloatArray, cid: FloatArray, k: float = ZZ_K
) -> Pivots:
    """ATR zigzag (catalogue G1): pivots confirmed by a k x ATR counter-move (ruling 12)."""
    hl, ll_, al, cd = h.tolist(), lo.tolist(), atr_prev.tolist(), cid.tolist()
    kinds: list[int] = []
    prices: list[float] = []
    ext: list[int] = []
    conf: list[int] = []
    n = len(hl)
    state = 0
    hi = lo_v = math.nan
    hi_i = lo_i = -1
    for i in range(n):
        if i == 0 or cd[i] != cd[i - 1]:
            state, hi, hi_i, lo_v, lo_i = 0, hl[i], i, ll_[i], i
            continue
        a = al[i]
        if state >= 0 and hl[i] > hi:
            hi, hi_i = hl[i], i
        if state <= 0 and ll_[i] < lo_v:
            lo_v, lo_i = ll_[i], i
        if math.isnan(a):
            continue
        if state >= 0 and i > hi_i and ll_[i] <= hi - k * a + EPS:
            kinds.append(1)
            prices.append(hi)
            ext.append(hi_i)
            conf.append(i)
            seg = ll_[hi_i + 1 : i + 1]
            j = int(np.argmin(seg))
            lo_v, lo_i = seg[j], hi_i + 1 + j
            state = -1
        elif state <= 0 and i > lo_i and hl[i] >= lo_v + k * a - EPS:
            kinds.append(-1)
            prices.append(lo_v)
            ext.append(lo_i)
            conf.append(i)
            seg = hl[lo_i + 1 : i + 1]
            j = int(np.argmax(seg))
            hi, hi_i = seg[j], lo_i + 1 + j
            state = 1
    return Pivots(
        kind=np.array(kinds, dtype=np.int64),
        price=np.array(prices, dtype=float),
        i_ext=np.array(ext, dtype=np.int64),
        i_conf=np.array(conf, dtype=np.int64),
    )


@dataclass(frozen=True, slots=True)
class LastPivot:
    """For each bar: the last confirmed pivot of one kind (NaN / -1 when none)."""

    price: FloatArray
    i_ext: IntArray
    pid: IntArray


def last_pivot(bars: Bars, pv: Pivots, kind: int) -> LastPivot:
    """Last confirmed pivot of ``kind`` as of each bar (confirmed by then, same contract)."""
    n = bars.h.size
    price = np.full(n, np.nan)
    i_ext = np.full(n, -1, dtype=np.int64)
    pid = np.full(n, -1, dtype=np.int64)
    sel = np.flatnonzero(pv.kind == kind)
    price[pv.i_conf[sel]] = pv.price[sel]
    i_ext[pv.i_conf[sel]] = pv.i_ext[sel]
    pid[pv.i_conf[sel]] = sel
    seg = np.concatenate([[0], np.cumsum(bars.cid[1:] != bars.cid[:-1])])
    df = pd.DataFrame(
        {
            "p": price,
            "e": np.where(i_ext >= 0, i_ext, np.nan),
            "d": np.where(pid >= 0, pid, np.nan),
        }
    )
    f = df.groupby(seg).ffill()
    return LastPivot(
        price=f["p"].to_numpy(dtype=float),
        i_ext=np.nan_to_num(f["e"].to_numpy(dtype=float), nan=-1).astype(np.int64),
        pid=np.nan_to_num(f["d"].to_numpy(dtype=float), nan=-1).astype(np.int64),
    )


# ---------------------------------------------------------------------------------------------
# 1-second fill primitives (ruling 7)
# ---------------------------------------------------------------------------------------------


def price_before(tp: Tape, t_ns: int, sess_open: int) -> float:
    """P(T): close of the last 1-second bar starting before T in the session; NaN if none."""
    i = int(np.searchsorted(tp.ts, t_ns, side="left")) - 1
    if i < 0 or tp.ts[i] < sess_open:
        return math.nan
    return float(tp.c[i])


@dataclass(frozen=True, slots=True)
class Exit:
    """Outcome of a bracket."""

    px: float
    reason: str
    ns: int
    gap_px: float  # stop filled at the worse of the rule price and the electing bar's open


def bracket(
    tp: Tape,
    pos: int,
    t0: int,
    t1: int,
    stop: float,
    target: float,
    tick: float,
    sess_open: int,
    *,
    target_from_second_bar: bool = False,
) -> Exit:
    """Scan 1-second bars starting in [t0, t1) for the stop and the target, else P(t1)."""
    a = int(np.searchsorted(tp.ts, t0, side="left"))
    b = int(np.searchsorted(tp.ts, t1, side="left"))
    hs, ls = tp.h[a:b], tp.low[a:b]
    big = b - a + 1
    i_s = i_t = big
    if math.isfinite(stop):
        hit = (hs >= stop - EPS) if pos < 0 else (ls <= stop + EPS)
        if hit.any():
            i_s = int(np.argmax(hit))
    if math.isfinite(target):
        hit = (ls <= target - tick + EPS) if pos < 0 else (hs >= target + tick - EPS)
        if target_from_second_bar and hit.size:
            hit[0] = False
        if hit.any():
            i_t = int(np.argmax(hit))
    if i_s < big and i_s <= i_t:
        px = stop - pos * tick
        op = float(tp.o[a + i_s])
        gap = min(px, op) if pos > 0 else max(px, op)
        return Exit(px=px, reason="stop", ns=int(tp.ts[a + i_s]), gap_px=gap)
    if i_t < big:
        return Exit(px=target, reason="target", ns=int(tp.ts[a + i_t]), gap_px=target)
    px = price_before(tp, t1, sess_open)
    return Exit(px=px, reason="time", ns=t1, gap_px=px)


def limit_fill(tp: Tape, pos: int, level: float, t0: int, t1: int, tick: float) -> int:
    """Index of the first 1-second bar in [t0, t1) trading through ``level`` by a tick, or -1."""
    a = int(np.searchsorted(tp.ts, t0, side="left"))
    b = int(np.searchsorted(tp.ts, t1, side="left"))
    hit = (tp.low[a:b] <= level - tick + EPS) if pos > 0 else (tp.h[a:b] >= level + tick - EPS)
    return a + int(np.argmax(hit)) if hit.any() else -1


def first_break(tp: Tape, side: int, level: float, t0: int, t1: int) -> int:
    """Start ns of the first 1-second bar in [t0, t1) with low below (side -1) or high above."""
    a = int(np.searchsorted(tp.ts, t0, side="left"))
    b = int(np.searchsorted(tp.ts, t1, side="left"))
    hit = (tp.low[a:b] < level - EPS) if side < 0 else (tp.h[a:b] > level + EPS)
    return int(tp.ts[a + int(np.argmax(hit))]) if hit.any() else -1


# ---------------------------------------------------------------------------------------------
# P&L, costs
# ---------------------------------------------------------------------------------------------


def bp(p_from: Any, p_to: Any, dur: float) -> Any:
    """Yield-bp equivalent of a long move from ``p_from`` to ``p_to`` (ruling 5)."""
    return (np.asarray(p_to, dtype=float) / np.asarray(p_from, dtype=float) - 1.0) * 1e4 / dur


def load_order_costs() -> dict[str, float]:
    """desk-v1 order cost at USD 3k DV01 per root (ruling 19; never printed)."""
    extract = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    full = desk_cost.load()
    for r in ROOTS:
        if r in extract and not math.isclose(
            extract[r].order_cost_bp(K_DV01), full[r].order_cost_bp(K_DV01)
        ):
            msg = f"desk-v1 copies disagree for {r}"
            raise ValueError(msg)
    return {r: (extract[r] if r in extract else full[r]).order_cost_bp(K_DV01) for r in ROOTS}


def tick_stress_order_bp(root: str, px: Any) -> Any:
    """One tick plus USD 1.25 per contract for one order, bp of yield at price ``px``."""
    p = np.asarray(px, dtype=float)
    dur = DURATION[root]
    return TICK[root] / p * 1e4 / dur + FEE_USD_SIDE / (p * POINT_USD * dur * 1e-4)


@dataclass(slots=True)
class Trades:
    """Per-event outcomes of one arm."""

    day: IntArray
    pos: FloatArray
    gross: FloatArray
    rt: FloatArray  # desk-v1 round trip per event
    stress_rt: FloatArray  # one-tick stress round trip per event
    orders: FloatArray
    tags: dict[str, npt.NDArray[Any]] = field(default_factory=dict)

    @property
    def net(self) -> FloatArray:
        """Net of desk-v1."""
        return self.gross - self.rt

    @property
    def stress_net(self) -> FloatArray:
        """Net of the one-tick stress."""
        return self.gross - self.stress_rt

    def subset(self, m: BoolArray) -> Trades:
        """Events where ``m``."""
        return Trades(
            day=self.day[m],
            pos=self.pos[m],
            gross=self.gross[m],
            rt=self.rt[m],
            stress_rt=self.stress_rt[m],
            orders=self.orders[m],
            tags={k: v[m] for k, v in self.tags.items()},
        )


def concat(parts: Sequence[Trades]) -> Trades:
    """Concatenate trades (pooled arms), sorted by day."""
    parts = [p for p in parts if p.day.size]
    if not parts:
        return empty_trades()
    keys = set.intersection(*(set(p.tags) for p in parts))
    t = Trades(
        day=np.concatenate([p.day for p in parts]),
        pos=np.concatenate([p.pos for p in parts]),
        gross=np.concatenate([p.gross for p in parts]),
        rt=np.concatenate([p.rt for p in parts]),
        stress_rt=np.concatenate([p.stress_rt for p in parts]),
        orders=np.concatenate([p.orders for p in parts]),
        tags={k: np.concatenate([p.tags[k] for p in parts]) for k in keys},
    )
    return t.subset(np.argsort(t.day, kind="stable"))


def empty_trades() -> Trades:
    """No events."""
    z = np.zeros(0)
    return Trades(
        day=np.zeros(0, dtype=np.int64), pos=z, gross=z, rt=z, stress_rt=z, orders=z, tags={}
    )


def outright(
    root: str,
    day: Any,
    pos: Any,
    entry: Any,
    exit_: Any,
    costs: Mapping[str, float],
    tags: Mapping[str, Any] | None = None,
) -> Trades:
    """Outright trades of one root; rows with a non-finite price are dropped."""
    day = np.asarray(day, dtype=np.int64)
    pos = np.asarray(pos, dtype=float)
    e = np.asarray(entry, dtype=float)
    x = np.asarray(exit_, dtype=float)
    ok = np.isfinite(e) & np.isfinite(x) & (e > 0)
    gross = pos[ok] * bp(e[ok], x[ok], DURATION[root])
    n = int(ok.sum())
    return Trades(
        day=day[ok],
        pos=pos[ok],
        gross=np.asarray(gross, dtype=float),
        rt=np.full(n, 2.0 * costs[root]),
        stress_rt=np.asarray(2.0 * tick_stress_order_bp(root, e[ok]), dtype=float),
        orders=np.full(n, 2.0),
        tags={
            "root": np.full(n, root),
            **{k: np.asarray(v)[ok] for k, v in (tags or {}).items()},
        },
    )


# ---------------------------------------------------------------------------------------------
# Shared context
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Ctx:
    """Everything the cards share."""

    grids: dict[str, Grid]
    days: IntArray
    rth: BoolArray
    excl: BoolArray
    events: Events
    costs: dict[str, float]
    settle_prev: dict[str, FloatArray]
    prev_rth_row: IntArray  # previous session with RTH bars (-1 if none)
    next_rth_row: IntArray
    bars5: dict[str, Bars] = field(default_factory=dict)
    bars3: dict[str, Bars] = field(default_factory=dict)


def neighbour_rows(rth: BoolArray) -> tuple[IntArray, IntArray]:
    """Previous and next RTH session row of every row (-1 where none)."""
    rows = np.flatnonzero(rth)
    n = rth.size
    prev = np.full(n, -1, dtype=np.int64)
    nxt = np.full(n, -1, dtype=np.int64)
    pos = np.searchsorted(rows, np.arange(n), side="left")
    has_prev = pos > 0
    prev[has_prev] = rows[pos[has_prev] - 1]
    pos_r = np.searchsorted(rows, np.arange(n), side="right")
    has_next = pos_r < rows.size
    nxt[has_next] = rows[pos_r[has_next]]
    return prev, nxt


def pt(g: Grid, rows: IntArray, c_: int) -> FloatArray:
    """P(T) for T at slot ``c_``: the last close of a bar starting before T, per session row."""
    return np.asarray(g.cf[rows, c_ - 1], dtype=float)


def open_from(g: Grid, rows: IntArray, a: int, b: int) -> tuple[FloatArray, IntArray]:
    """Open and slot of the first bar starting in slots [a, b) per session row (NaN, -1)."""
    seg = ~np.isnan(g.o[rows, a:b])
    anyb = seg.any(axis=1)
    j = np.argmax(seg, axis=1)
    px = np.where(anyb, g.o[rows, a + j], np.nan).astype(float)
    return px, np.where(anyb, a + j, -1).astype(np.int64)


def rth_hilo(g: Grid) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    """Per session: 08:20-15:00 high and low, and the full-session high and low."""
    with np.errstate(all="ignore"):
        a, b = col(8, 20), col(15, 0)
        rh = np.nanmax(np.where(np.isnan(g.h[:, a:b]), -np.inf, g.h[:, a:b]), axis=1)
        rl = np.nanmin(np.where(np.isnan(g.low[:, a:b]), np.inf, g.low[:, a:b]), axis=1)
        sh = np.nanmax(np.where(np.isnan(g.h), -np.inf, g.h), axis=1)
        sl = np.nanmin(np.where(np.isnan(g.low), np.inf, g.low), axis=1)
    out = [np.where(np.isfinite(x), x, np.nan).astype(float) for x in (rh, rl, sh, sl)]
    return out[0], out[1], out[2], out[3]


def fomc_slots(ev: Events) -> dict[int, list[int]]:
    """FOMC statement minutes by day."""
    out: dict[int, list[int]] = {}
    for d, m in ev.fomc:
        out.setdefault(d, []).append(m)
    return out


# ---------------------------------------------------------------------------------------------
# TAILREV-1 (ruling 11)
# ---------------------------------------------------------------------------------------------


def tail_state(g: Grid) -> IntArray:
    """+1 bullish tail reversal, -1 bearish, 0 neither or undefined, per session row."""

    def wmean(a: int, b: int) -> FloatArray:
        seg = g.c[:, a:b].astype(float)
        cnt = np.sum(~np.isnan(seg), axis=1)
        s = np.nansum(seg, axis=1)
        return np.where(cnt > 0, s / np.maximum(cnt, 1), np.nan)

    wa = wmean(col(8, 20), col(13, 45))
    wb = wmean(col(13, 45), col(14, 10))
    wc = wmean(col(14, 10), col(14, 35))
    wd = wmean(col(14, 35), col(15, 0))
    bull = (wb < wa) & (wd > wc)
    bear = (wb > wa) & (wd < wc)
    return np.where(bull, 1, np.where(bear, -1, 0)).astype(np.int64)


def tailrev_signals(ctx: Ctx, g: Grid) -> tuple[IntArray, IntArray, IntArray]:
    """Rows d, d+1 and the signal sign of every TAILREV-1 signal of one root."""
    st = tail_state(g)
    rows = np.flatnonzero(ctx.rth)
    fomc_rth = {d for d, m in ctx.events.fomc if 8 * 60 + 20 <= m <= 15 * 60}
    fomc_days = set(ctx.events.fomc_sched) | fomc_rth
    out_d: list[int] = []
    out_n: list[int] = []
    out_s: list[int] = []
    for k in range(3, rows.size - 1):
        d = int(rows[k])
        s = int(st[d])
        if s == 0 or ctx.excl[d] or int(ctx.days[d]) in fomc_days:
            continue
        prior = st[rows[k - 3 : k]]
        if int(np.sum(prior == s)) < 2:
            continue
        n1 = int(rows[k + 1])
        if ctx.excl[n1]:
            continue
        out_d.append(d)
        out_n.append(n1)
        out_s.append(s)
    return (
        np.array(out_d, dtype=np.int64),
        np.array(out_n, dtype=np.int64),
        np.array(out_s, dtype=np.int64),
    )


def card_tailrev(ctx: Ctx) -> dict[str, Trades]:
    """TAILREV-1 H1, S1 and S2."""
    arms: dict[str, Trades] = {}
    per_root: dict[str, Trades] = {}
    for root in ROOTS:
        g = ctx.grids[root]
        d, n1, s = tailrev_signals(ctx, g)
        same = g.iid[d] == g.iid[n1]
        per_root[root] = outright(
            root,
            ctx.days[n1],
            s,
            pt(g, n1, col(8, 25)),
            pt(g, n1, col(15, 0)),
            ctx.costs,
        )
        if root == "ZN":
            arms["H1"] = per_root[root]
            arms["S1"] = outright(
                root,
                ctx.days[n1][same],
                s[same],
                pt(g, d[same], col(15, 0)),
                pt(g, n1[same], col(15, 0)),
                ctx.costs,
            )
    arms["S2"] = concat(list(per_root.values()))
    for root in ("ZF", "ZB", "UB"):
        arms[f"R_{root.lower()}_alone"] = per_root[root]
    return arms


# ---------------------------------------------------------------------------------------------
# SMT-1 (rulings 12, 13)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SmtTrigger:
    """Eligible triggers of one ZN-vs-correlate pairing (indices into ZN 5-minute bars)."""

    j: IntArray  # trigger bar
    side: IntArray  # position: -1 short (bearish), +1 long
    entry_j: IntArray  # next ZN bar with a trade
    stop: FloatArray
    target: FloatArray


def smt_triggers(ctx: Ctx, corr_root: str) -> SmtTrigger:
    """SMT-1 triggers of ZN against ``corr_root`` (ruling 13)."""
    zn, co = ctx.bars5["ZN"], ctx.bars5[corr_root]
    pz = zigzag(zn.h, zn.low, zn.atr_prev, zn.cid)
    pcz = zigzag(co.h, co.low, co.atr_prev, co.cid)
    tick = TICK["ZN"]
    fomc = fomc_slots(ctx.events)
    auc: dict[int, list[int]] = {}
    for d, m in ctx.events.auctions:
        auc.setdefault(d, []).append(m)
    out_j: list[int] = []
    out_side: list[int] = []
    out_e: list[int] = []
    out_stop: list[float] = []
    out_tgt: list[float] = []
    lo_slot, hi_slot = col(8, 20) // 5, col(14, 45) // 5
    blanket = {col(8, 30) // 5, col(10, 0) // 5}
    for kind in (1, -1):
        lz = last_pivot(zn, pz, kind)
        lzo = last_pivot(zn, pz, -kind)
        lc = last_pivot(co, pcz, kind)
        brk = (lz.pid >= 0) & ((zn.c > lz.price + EPS) if kind == 1 else (zn.c < lz.price - EPS))
        cand = np.flatnonzero(brk)
        if not cand.size:
            continue
        first = pd.Series(cand).groupby(lz.pid[cand]).min().to_numpy()
        for j in first.tolist():
            r = int(zn.row[j])
            sl = int(zn.slot[j])
            if ctx.excl[r] or not (lo_slot <= sl <= hi_slot) or sl in blanket:
                continue
            day = int(ctx.days[r])
            bad = {(m - 18 * 60) % 1440 // 5 for m in fomc.get(day, []) + auc.get(day, [])}
            if sl in bad:
                continue
            f = int(zn.flat[j])
            f_ext = int(zn.flat[lz.i_ext[j]])
            jc = int(np.searchsorted(co.flat, f, side="right")) - 1
            if jc < 0 or lc.pid[jc] < 0:
                continue
            jc0 = int(np.searchsorted(co.flat, f_ext, side="left"))
            if jc0 > jc or co.cid[jc0] != co.cid[jc]:
                continue
            if kind == 1:
                ext_c = float(np.max(co.h[jc0 : jc + 1]))
                diverge = ext_c < lc.price[jc] - EPS
            else:
                ext_c = float(np.min(co.low[jc0 : jc + 1]))
                diverge = ext_c > lc.price[jc] + EPS
            if not diverge:
                continue
            e = j + 1
            if e >= zn.h.size or zn.row[e] != r or zn.slot[e] * 5 >= col(14, 55):
                continue
            ie = int(lz.i_ext[j])
            if kind == 1:
                stop = float(np.max(zn.h[ie : j + 1])) + tick
                tgt = float(lzo.price[j]) if lzo.pid[j] >= 0 else math.nan
                tgt = tgt if tgt < zn.o[e] - EPS else math.nan
            else:
                stop = float(np.min(zn.low[ie : j + 1])) - tick
                tgt = float(lzo.price[j]) if lzo.pid[j] >= 0 else math.nan
                tgt = tgt if tgt > zn.o[e] + EPS else math.nan
            out_j.append(j)
            out_side.append(-kind)
            out_e.append(e)
            out_stop.append(stop)
            out_tgt.append(tgt)
    order = np.argsort(np.array(out_j, dtype=np.int64), kind="stable")
    return SmtTrigger(
        j=np.array(out_j, dtype=np.int64)[order],
        side=np.array(out_side, dtype=np.int64)[order],
        entry_j=np.array(out_e, dtype=np.int64)[order],
        stop=np.array(out_stop, dtype=float)[order],
        target=np.array(out_tgt, dtype=float)[order],
    )


def smt_candidates(ctx: Ctx, trg: SmtTrigger) -> pd.DataFrame:
    """Bracket requests of an SMT-1 outright arm (ZN traded)."""
    zn = ctx.bars5["ZN"]
    g = ctx.grids["ZN"]
    rows = zn.row[trg.entry_j]
    ent_ns = g.open_ns[rows] + zn.first_col[trg.entry_j] * MIN_NS
    t_flat = g.open_ns[rows] + col(14, 55) * MIN_NS
    return pd.DataFrame(
        {
            "row": rows,
            "day": ctx.days[rows],
            "pos": trg.side,
            "entry_ns": ent_ns,
            "entry_px": zn.o[trg.entry_j],
            "stop": trg.stop,
            "target": trg.target,
            "t_exit": np.minimum(ent_ns + 60 * MIN_NS, t_flat),
            "sess_open": g.open_ns[rows],
            "one_position": True,
        }
    )


def smt_curve(ctx: Ctx, trg: SmtTrigger) -> Trades:
    """SMT-1 S2: DV01-neutral ZN-ZB curve trade on H1 triggers, timed exit only."""
    zn, zb = ctx.bars5["ZN"], ctx.bars5["ZB"]
    gn, gb = ctx.grids["ZN"], ctx.grids["ZB"]
    rows: list[int] = []
    pos: list[int] = []
    en: list[float] = []
    xn: list[float] = []
    eb: list[float] = []
    xb: list[float] = []
    last_exit: dict[int, int] = {}
    for j, s, e in zip(trg.j.tolist(), trg.side.tolist(), trg.entry_j.tolist(), strict=True):
        r = int(zn.row[e])
        ent_col = int(zn.first_col[e])
        f = int(zn.flat[j])
        k = int(np.searchsorted(zb.flat, f, side="right"))
        if k >= zb.h.size or zb.row[k] != r or zb.slot[k] * 5 >= col(14, 55):
            continue
        b_col = int(zb.first_col[k])
        exit_col = min(ent_col + 60, col(14, 55))
        if last_exit.get(r, -1) > min(ent_col, b_col):
            continue
        last_exit[r] = exit_col
        rows.append(r)
        pos.append(s)
        en.append(float(zn.o[e]))
        xn.append(float(gn.cf[r, exit_col - 1]))
        eb.append(float(zb.o[k]))
        xb.append(float(gb.cf[r, exit_col - 1]))
    p = np.array(pos, dtype=float)
    e_n, x_n, e_b, x_b = (np.array(v, dtype=float) for v in (en, xn, eb, xb))
    ok = np.isfinite(e_n) & np.isfinite(x_n) & np.isfinite(e_b) & np.isfinite(x_b)
    gross = p * bp(e_n, x_n, DURATION["ZN"]) - p * bp(e_b, x_b, DURATION["ZB"])
    rt = 2.0 * (ctx.costs["ZN"] + ctx.costs["ZB"])
    stress = 2.0 * (tick_stress_order_bp("ZN", e_n) + tick_stress_order_bp("ZB", e_b))
    r_arr = np.array(rows, dtype=np.int64)
    n = int(ok.sum())
    return Trades(
        day=ctx.days[r_arr][ok] if r_arr.size else np.zeros(0, dtype=np.int64),
        pos=p[ok],
        gross=np.asarray(gross, dtype=float)[ok],
        rt=np.full(n, rt),
        stress_rt=np.asarray(stress, dtype=float)[ok],
        orders=np.full(n, 4.0),
        tags={"root": np.full(n, "ZN-ZB")},
    )


# ---------------------------------------------------------------------------------------------
# ONINV-1 (ruling 14)
# ---------------------------------------------------------------------------------------------


def oninv_signal(ctx: Ctx, root: str) -> tuple[IntArray, FloatArray]:
    """Rows and positions of ONINV-1 signals of one root (known at 08:19)."""
    g = ctx.grids[root]
    s = ctx.settle_prev[root]
    a, b = 0, col(8, 20)
    c = g.c[:, a:b].astype(float)
    v = g.v[:, a:b].astype(float)
    has = ~np.isnan(c)
    n_b = has.sum(axis=1)
    with np.errstate(all="ignore"):
        above = np.where(has, c > s[:, None] + EPS, False)
        below = np.where(has, c < s[:, None] - EPS, False)
        vol = np.where(has, v, 0.0).sum(axis=1)
        sa = above.sum(axis=1) / np.maximum(n_b, 1)
        sb = below.sum(axis=1) / np.maximum(n_b, 1)
        va = np.where(above, v, 0.0).sum(axis=1) / np.where(vol > 0, vol, np.nan)
        vb = np.where(below, v, 0.0).sum(axis=1) / np.where(vol > 0, vol, np.nan)
    ok = (n_b >= ONINV_MIN_BARS) & np.isfinite(s) & ~ctx.excl
    short = ok & ((sa >= 1.0 - EPS) | (va >= ONINV_VW - EPS))
    long_ = ok & ((sb >= 1.0 - EPS) | (vb >= ONINV_VW - EPS))
    both = short & long_
    short &= ~both
    long_ &= ~both
    rows = np.flatnonzero(short | long_)
    return rows.astype(np.int64), np.where(short[rows], -1.0, 1.0)


def oninv_candidates(ctx: Ctx, root: str, entry: str) -> pd.DataFrame:
    """ONINV-1 bracket requests: target at the prior settlement, exit 11:00."""
    g = ctx.grids[root]
    rows, pos = oninv_signal(ctx, root)
    s = ctx.settle_prev[root][rows]
    if entry == "0820":
        px, slot = open_from(g, rows, col(8, 20), col(8, 25))
        ent_ns = g.open_ns[rows] + slot * MIN_NS
    else:
        px = pt(g, rows, col(8, 35))
        ent_ns = g.open_ns[rows] + col(8, 35) * MIN_NS
    room = np.isfinite(px) & (pos * (s - px) > EPS)
    rel = np.isin(ctx.days[rows], np.array(sorted(ctx.events.bls0830), dtype=np.int64))
    df = pd.DataFrame(
        {
            "row": rows,
            "day": ctx.days[rows],
            "pos": pos,
            "entry_ns": ent_ns,
            "entry_px": px,
            "stop": np.nan,
            "target": s,
            "t_exit": g.open_ns[rows] + col(11, 0) * MIN_NS,
            "sess_open": g.open_ns[rows],
            "one_position": False,
            "release": rel,
        }
    )
    return df.loc[room].reset_index(drop=True)


# ---------------------------------------------------------------------------------------------
# SETLVL-1 (ruling 15)
# ---------------------------------------------------------------------------------------------


def first_touch(
    h: FloatArray, lo: FloatArray, levels: FloatArray, tick: float
) -> tuple[IntArray, IntArray]:
    """First near bar of each level and the approach side (+1 from below, -1 from above).

    Returns ``(j, side)``; j = -1 when the level is not touched or the first bar is already near.
    """
    valid = ~np.isnan(h)
    m = levels.size
    jj = np.full(m, -1, dtype=np.int64)
    side = np.zeros(m, dtype=np.int64)
    if not valid.any():
        return jj, side
    vidx = np.flatnonzero(valid)
    hv, lv = h[vidx], lo[vidx]
    near = (lv[None, :] <= levels[:, None] + tick + EPS) & (
        hv[None, :] >= levels[:, None] - tick - EPS
    )
    anyn = near.any(axis=1)
    k = np.argmax(near, axis=1)
    for i in range(m):
        if not anyn[i] or k[i] == 0:
            continue
        p = k[i] - 1
        if hv[p] < levels[i] - tick - EPS:
            side[i] = 1
        elif lv[p] > levels[i] + tick + EPS:
            side[i] = -1
        else:
            continue
        jj[i] = vidx[k[i]]
    return jj, side


def setlvl_candidates(ctx: Ctx, root: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """SETLVL-1 fade and break bracket requests of one root."""
    g = ctx.grids[root]
    tick = TICK[root]
    s_all = ctx.settle_prev[root]
    end = col(8, 20)
    fade: list[dict[str, Any]] = []
    brk: list[dict[str, Any]] = []
    for r in np.flatnonzero(~ctx.excl & np.isfinite(s_all)).tolist():
        s = float(s_all[r])
        h = g.h[r, :end].astype(float)
        lo = g.low[r, :end].astype(float)
        jj, side = first_touch(h, lo, np.array([s]), tick)
        j, ap = int(jj[0]), int(side[0])
        if j < 0:
            continue
        base = {"row": r, "day": int(ctx.days[r]), "sess_open": int(g.open_ns[r])}
        c = g.c[r, :end].astype(float)
        e = float(c[j])
        stop = s + ap * 3 * tick
        if ap * (e - stop) < -EPS:
            t0 = int(g.open_ns[r] + (j + 1) * MIN_NS)
            fade.append(
                base
                | {
                    "pos": -ap,
                    "entry_ns": t0,
                    "entry_px": e,
                    "stop": stop,
                    "target": e - ap * 6 * tick,
                    "t_exit": t0 + 60 * MIN_NS,
                    "one_position": False,
                }
            )
        thr = ap * (c[j:] - s) >= 3 * tick - EPS
        thr &= ~np.isnan(c[j:])
        if thr.any():
            k = j + int(np.argmax(thr))
            e2 = float(c[k])
            t0 = int(g.open_ns[r] + (k + 1) * MIN_NS)
            brk.append(
                base
                | {
                    "pos": ap,
                    "entry_ns": t0,
                    "entry_px": e2,
                    "stop": s,
                    "target": e2 + ap * 6 * tick,
                    "t_exit": t0 + 60 * MIN_NS,
                    "one_position": False,
                }
            )
    return pd.DataFrame(fade), pd.DataFrame(brk)


def bounce_diagnostic(ctx: Ctx, root: str) -> dict[str, Any]:
    """Bounce rate at S against 20 random levels from the overnight range (ruling 15)."""
    g = ctx.grids[root]
    tick = TICK[root]
    rng = np.random.default_rng(BOUNCE_SEED)
    end = col(8, 20)
    rows_out: list[tuple[int, float, float, int]] = []
    for r in np.flatnonzero(~ctx.excl & np.isfinite(ctx.settle_prev[root])).tolist():
        h = g.h[r, :end].astype(float)
        lo = g.low[r, :end].astype(float)
        if np.all(np.isnan(h)):
            continue
        top, bot = float(np.nanmax(h)), float(np.nanmin(lo))
        nt = round((top - bot) / tick)
        draws = bot + rng.integers(0, nt + 1, size=BOUNCE_LEVELS) * tick
        levels = np.concatenate([[float(ctx.settle_prev[root][r])], draws])
        jj, side = first_touch(h, lo, levels, tick)
        b = np.full(levels.size, np.nan)
        for i in range(levels.size):
            if jj[i] < 0:
                continue
            p = float(g.cf[r, jj[i] + 15])
            b[i] = float(side[i] * (p - levels[i]) <= EPS)
        if np.isnan(b[0]) or np.all(np.isnan(b[1:])):
            continue
        rows_out.append((int(ctx.days[r]), b[0], float(np.nanmean(b[1:])), int(r)))
    df = pd.DataFrame(rows_out, columns=["day", "s", "rand", "row"])
    out: dict[str, Any] = {}
    for w, (lo_d, hi_d) in WINDOWS.items():
        m = (df["day"] >= eday(lo_d)) & (df["day"] <= eday(hi_d))
        x = (df.loc[m, "s"] - df.loc[m, "rand"]).to_numpy(dtype=float)
        t, _ = floored_t(x)
        out[w] = {
            "sessions": int(m.sum()),
            "bounce_rate_settlement": finite(df.loc[m, "s"].mean()) if m.any() else None,
            "bounce_rate_random": finite(df.loc[m, "rand"].mean()) if m.any() else None,
            "excess_pp": finite(100 * x.mean()) if x.size else None,
            "excess_floored_t": finite(t),
        }
    return out


# ---------------------------------------------------------------------------------------------
# OPENVOL-1 (ruling 16)
# ---------------------------------------------------------------------------------------------


def openvol_trades(ctx: Ctx, root: str, tokyo_true: bool = False) -> dict[str, Trades]:
    """OPENVOL-1 trades of one root by window name."""
    g = ctx.grids[root]
    n = ctx.days.size
    dst = (g.open_ns // (3600 * SEC_NS)) % 24 == 22  # 18:00 EDT = 22:00 UTC
    if tokyo_true:
        tokyo = np.where(dst, col(20, 0), col(19, 0))
    else:
        tokyo = np.where(dst, col(19, 0), col(20, 0))
    starts = {
        "1800": np.full(n, col(18, 0)),
        "tokyo": tokyo,
        "0300": np.full(n, col(3, 0)),
        "0820": np.full(n, col(8, 20)),
    }
    rel = np.isin(ctx.days, np.array(sorted(ctx.events.bls0830), dtype=np.int64))
    out: dict[str, Trades] = {}
    allr = np.arange(n)
    for name, st in starts.items():
        idx = st[:, None] + np.arange(15)[None, :]
        vol = g.v[allr[:, None], idx].astype(float).sum(axis=1)
        o_seg = g.o[allr[:, None], idx]
        has = ~np.isnan(o_seg)
        anyb = has.any(axis=1)
        first_open = np.where(anyb, o_seg[allr, np.argmax(has, axis=1)], np.nan).astype(float)
        p_end = g.cf[allr, st + 14].astype(float)
        p_exit = g.cf[allr, st + 74].astype(float)
        change = p_end - first_open
        elig = ~ctx.excl & anyb
        if name == "0820":
            elig &= ~rel
        er = np.flatnonzero(elig)
        sig_rows: list[int] = []
        for k in range(OV_HIST, er.size):
            r = int(er[k])
            thr = float(np.percentile(vol[er[k - OV_HIST : k]], OV_Q))
            if vol[r] >= thr - EPS and abs(change[r]) > EPS:
                sig_rows.append(r)
        rr = np.array(sig_rows, dtype=np.int64)
        out[name] = outright(
            root,
            ctx.days[rr],
            np.sign(change[rr]),
            p_end[rr],
            p_exit[rr],
            ctx.costs,
            tags={"window": np.full(rr.size, name)},
        )
    return out


# ---------------------------------------------------------------------------------------------
# FVG-1 (ruling 17)
# ---------------------------------------------------------------------------------------------


def fvg_candidates(
    ctx: Ctx,
    bars: Bars,
    win: tuple[int, int],
    limit_win: tuple[int, int],
    skip_rel1000: bool,
) -> pd.DataFrame:
    """FVG-1 limit-order requests: one per session at most (the last qualifying FVG)."""
    g = ctx.grids["ZN"]
    tick = TICK["ZN"]
    k = bars.k
    s0, s1 = win[0] // k, win[1] // k
    rh, rl, _, _ = rth_hilo(g)
    rel = ctx.events.rel1000
    out: list[dict[str, Any]] = []
    row_start = np.searchsorted(bars.row, np.arange(ctx.days.size), side="left")
    row_end = np.searchsorted(bars.row, np.arange(ctx.days.size), side="right")
    for r in range(ctx.days.size):
        if ctx.excl[r] or (skip_rel1000 and int(ctx.days[r]) in rel):
            continue
        pr = int(ctx.prev_rth_row[r])
        if pr < 0 or g.iid[pr] != g.iid[r]:
            continue
        a, b = int(row_start[r]), int(row_end[r])
        sl = bars.slot[a:b]
        in_w = np.flatnonzero((sl >= s0) & (sl < s1)) + a
        if in_w.size < 3:
            continue
        p_end = float(g.cf[r, win[1] - 1])
        best: dict[str, Any] | None = None
        for t in in_w.tolist():
            if t - 2 < a or bars.slot[t - 2] < s0 or bars.slot[t] - bars.slot[t - 2] != 2:
                continue
            atr = float(bars.atr_prev[t])
            if not math.isfinite(atr):
                continue
            later = in_w[in_w > t]
            closes = bars.c[later]
            if bars.low[t] > bars.h[t - 2] + EPS:  # bullish
                top, bot = float(bars.low[t]), float(bars.h[t - 2])
                ok = top - bot >= FVG_K * atr - EPS
                ok &= not np.any(closes < bot - EPS)
                ok &= p_end > top + EPS
                tgt = float(rh[pr])
                ok &= tgt >= top + tick - EPS
                if ok:
                    best = {"pos": 1, "limit": top, "stop": bot - tick, "target": tgt}
            elif bars.h[t] < bars.low[t - 2] - EPS:  # bearish
                top, bot = float(bars.low[t - 2]), float(bars.h[t])
                ok = top - bot >= FVG_K * atr - EPS
                ok &= not np.any(closes > top + EPS)
                ok &= p_end < bot - EPS
                tgt = float(rl[pr])
                ok &= tgt <= bot - tick + EPS
                if ok:
                    best = {"pos": -1, "limit": bot, "stop": top + tick, "target": tgt}
        if best is None:
            continue
        out.append(
            best
            | {
                "row": r,
                "day": int(ctx.days[r]),
                "t_lim0": int(g.open_ns[r] + limit_win[0] * MIN_NS),
                "t_lim1": int(g.open_ns[r] + limit_win[1] * MIN_NS),
                "t_exit": int(g.open_ns[r] + col(14, 55) * MIN_NS),
                "sess_open": int(g.open_ns[r]),
            }
        )
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------------------------
# RELBRK-1 (ruling 18)
# ---------------------------------------------------------------------------------------------


def relbrk_candidates(ctx: Ctx, root: str, side: int) -> pd.DataFrame:
    """RELBRK-1 requests: levels per release session (side -1 lows, +1 highs)."""
    g = ctx.grids[root]
    rh, rl, sh, sl = rth_hilo(g)
    rel = ctx.events.bls0830
    pre = g.h[:, : col(8, 30)] if side > 0 else g.low[:, : col(8, 30)]
    with np.errstate(all="ignore"):
        pre_ext = (
            np.nanmax(np.where(np.isnan(pre), -np.inf, pre), axis=1)
            if side > 0
            else np.nanmin(np.where(np.isnan(pre), np.inf, pre), axis=1)
        )
    out: list[dict[str, Any]] = []
    for r in range(ctx.days.size):
        if ctx.excl[r] or int(ctx.days[r]) not in rel:
            continue
        pr = int(ctx.prev_rth_row[r])
        if pr < 0 or g.iid[pr] != g.iid[r] or not np.isfinite(g.iid[r]):
            continue
        lv = [rh[pr], sh[pr]] if side > 0 else [rl[pr], sl[pr]]
        fresh = [
            float(x)
            for x in lv
            if np.isfinite(x) and (pre_ext[r] <= x + EPS if side > 0 else pre_ext[r] >= x - EPS)
        ]
        if not fresh:
            continue
        out.append(
            {
                "row": r,
                "day": int(ctx.days[r]),
                "levels": tuple(fresh),
                "side": side,
                "t0": int(g.open_ns[r] + col(8, 30) * MIN_NS),
                "t1": int(g.open_ns[r] + col(8, 45) * MIN_NS),
                "sess_open": int(g.open_ns[r]),
            }
        )
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------------------------
# 1-second resolvers
# ---------------------------------------------------------------------------------------------


def resolve_brackets(tp: Tape, cands: pd.DataFrame, tick: float) -> pd.DataFrame:
    """Exit of every bracket request (one position at a time where flagged)."""
    rows: list[dict[str, Any]] = []
    last_exit: dict[int, int] = {}
    for rec in cands.sort_values("entry_ns", kind="stable").to_dict("records"):
        r = int(rec["row"])
        if bool(rec["one_position"]) and last_exit.get(r, -1) > int(rec["entry_ns"]):
            continue
        ex = bracket(
            tp,
            int(rec["pos"]),
            int(rec["entry_ns"]),
            int(rec["t_exit"]),
            float(rec["stop"]),
            float(rec["target"]),
            tick,
            int(rec["sess_open"]),
        )
        last_exit[r] = ex.ns
        rows.append(rec | {"exit_px": ex.px, "reason": ex.reason, "gap_px": ex.gap_px})
    return pd.DataFrame(rows)


def resolve_fvg(tp: Tape, cands: pd.DataFrame, tick: float) -> pd.DataFrame:
    """Limit fill 11:00-12:00 (or the S1 window), then the bracket to 14:55."""
    rows: list[dict[str, Any]] = []
    for rec in cands.to_dict("records"):
        pos = int(rec["pos"])
        i = limit_fill(tp, pos, float(rec["limit"]), int(rec["t_lim0"]), int(rec["t_lim1"]), tick)
        if i < 0:
            rows.append(rec | {"filled": False})
            continue
        ex = bracket(
            tp,
            pos,
            int(tp.ts[i]),
            int(rec["t_exit"]),
            float(rec["stop"]),
            float(rec["target"]),
            tick,
            int(rec["sess_open"]),
            target_from_second_bar=True,
        )
        rows.append(
            rec
            | {
                "filled": True,
                "entry_px": float(rec["limit"]),
                "exit_px": ex.px,
                "reason": ex.reason,
                "gap_px": ex.gap_px,
            }
        )
    return pd.DataFrame(rows)


def resolve_relbrk(tp: Tape, cands: pd.DataFrame) -> pd.DataFrame:
    """Trigger second, entry P(s + 60 s) and exits after 15 and 60 minutes."""
    rows: list[dict[str, Any]] = []
    for rec in cands.to_dict("records"):
        hits = [
            first_break(tp, int(rec["side"]), lv, int(rec["t0"]), int(rec["t1"]))
            for lv in rec["levels"]
        ]
        hits = [x for x in hits if x >= 0]
        if not hits:
            continue
        s = min(hits)
        te = s + 60 * SEC_NS
        so = int(rec["sess_open"])
        rows.append(
            rec
            | {
                "trigger_ns": s,
                "entry_px": price_before(tp, te, so),
                "exit60_px": price_before(tp, te + 60 * MIN_NS, so),
                "exit15_px": price_before(tp, te + 15 * MIN_NS, so),
            }
        )
    return pd.DataFrame(rows)


@dataclass(slots=True)
class Job:
    """A set of 1-second requests on one root."""

    name: str
    root: str
    kind: str  # bracket, fvg, relbrk
    cands: pd.DataFrame


def run_jobs(jobs: Sequence[Job]) -> dict[str, pd.DataFrame]:
    """Resolve every job, one pass over each root's 1-second partitions."""
    out: dict[str, list[pd.DataFrame]] = {j.name: [] for j in jobs}
    max_day = 0
    for root in SEC_ROOTS:
        mine = [j for j in jobs if j.root == root and len(j.cands)]
        if not mine:
            continue
        for year in range(FIRST_YEAR, LAST_YEAR + 1):
            lo, hi = eday(date(year, 1, 1)), eday(date(year, 12, 31))
            subs = [(j, j.cands.loc[(j.cands["day"] >= lo) & (j.cands["day"] <= hi)]) for j in mine]
            if not any(len(s) for _, s in subs):
                continue
            tp = load_tape(root, year)
            if tp.ts.size:
                max_day = max(max_day, int(tp.ts.max() // (86400 * SEC_NS)))
            for j, s in subs:
                if not len(s):
                    continue
                if j.kind == "bracket":
                    res = resolve_brackets(tp, s, TICK[root])
                elif j.kind == "fvg":
                    res = resolve_fvg(tp, s, TICK[root])
                else:
                    res = resolve_relbrk(tp, s)
                out[j.name].append(res)
            print(f"resolved 1s {root} {year}", file=sys.stderr)
    check_sealed([max_day])
    return {
        k: (
            pd.concat([x for x in v if len(x)], ignore_index=True)
            if any(len(x) for x in v)
            else pd.DataFrame()
        )
        for k, v in out.items()
    }


def bracket_trades(root: str, res: pd.DataFrame, costs: Mapping[str, float]) -> Trades:
    """Trades from resolved bracket requests (with the gap-stop sensitivity as a tag)."""
    if not len(res):
        return empty_trades()
    if "filled" in res.columns:
        res = res.loc[res["filled"].astype(bool)]
    res = res.sort_values("day", kind="stable")
    pos = res["pos"].to_numpy(dtype=float)
    e = res["entry_px"].to_numpy(dtype=float)
    tags: dict[str, Any] = {
        "reason": res["reason"].to_numpy(),
        "gap_gross": pos * bp(e, res["gap_px"].to_numpy(dtype=float), DURATION[root]),
    }
    if "release" in res.columns:
        tags["release"] = res["release"].to_numpy(dtype=bool)
    return outright(
        root, res["day"].to_numpy(), pos, e, res["exit_px"].to_numpy(dtype=float), costs, tags
    )


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    x = np.asarray(x, dtype=float)
    n = x.size
    xc = x - x.mean()
    s = float(xc @ xc) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(xc[k:] @ xc[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> tuple[float, float]:
    """T of the mean with SE = max(iid, NW10, NW21); returns (t, se)."""
    x = np.asarray(x, dtype=float)
    if x.size < 3 or not np.any(x):
        return math.nan, math.nan
    se = max(float(np.std(x, ddof=1)) / math.sqrt(x.size), *(nw_se(x, k) for k in NW_LAGS))
    return (float(x.mean() / se) if se > 0 else math.nan), se


def iid_t(x: FloatArray) -> float:
    """Per-event iid t."""
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return math.nan
    sd = float(np.std(x, ddof=1))
    return float(x.mean() / (sd / math.sqrt(x.size))) if sd > 0 else math.nan


def finite(x: Any) -> float | None:
    """Rounded float or None when not finite."""
    try:
        v = float(x)
    except TypeError, ValueError:
        return None
    return round(v, 6) if math.isfinite(v) else None


def daily_series(tr: Trades, cal: IntArray, vals: FloatArray) -> FloatArray:
    """Values summed per calendar session, zero on sessions without an event."""
    out = np.zeros(cal.size)
    if tr.day.size:
        idx = np.searchsorted(cal, tr.day)
        ok = (idx < cal.size) & (cal[np.minimum(idx, cal.size - 1)] == tr.day)
        if not ok.all():
            msg = "event day not on the calendar"
            raise ValueError(msg)
        np.add.at(out, idx, vals)
    return out


def window_stats(tr: Trades, cal: IntArray) -> dict[str, Any]:
    """Every per-window aggregate of one arm (ruling 20)."""
    n = int(tr.day.size)
    net = tr.net
    t_d, _ = floored_t(daily_series(tr, cal, net))
    t_s, _ = floored_t(daily_series(tr, cal, tr.stress_net))
    t_g, _ = floored_t(daily_series(tr, cal, tr.gross))
    years = np.array([from_eday(k).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {
        "events": n,
        "sessions": int(cal.size),
        "gross_bp_per_event": finite(tr.gross.mean()) if n else None,
        "net_bp_per_event": finite(net.mean()) if n else None,
        "event_net_iid_t": finite(iid_t(net)),
        "daily_net_floored_t": finite(t_d),
        "daily_gross_floored_t": finite(t_g),
        "gross_over_round_trip": finite(tr.gross.mean() / tr.rt.mean()) if n else None,
        "stress_net_bp_per_event": finite(tr.stress_net.mean()) if n else None,
        "stress_daily_floored_t": finite(t_s),
        "net_sum_bp": finite(net.sum()) if n else 0.0,
        "net_sd_bp": finite(np.std(net, ddof=1)) if n > 1 else None,
        "hit_rate": finite(np.mean(net > 0)) if n else None,
        "long_events": int(np.sum(tr.pos > 0)),
        "short_events": int(np.sum(tr.pos < 0)),
        "long_net_bp": finite(net[tr.pos > 0].mean()) if np.any(tr.pos > 0) else None,
        "short_net_bp": finite(net[tr.pos < 0].mean()) if np.any(tr.pos < 0) else None,
    }
    total = float(net.sum()) if n else 0.0
    top5 = float(np.sort(net)[::-1][:BEST_N].sum()) if n else 0.0
    out["top5_share_of_net"] = finite(top5 / total) if n and total != 0 else None
    out["by_year"] = {
        str(y): {
            "events": int((years == y).sum()),
            "net_bp_per_event": finite(net[years == y].mean()),
            "net_sum_bp": finite(net[years == y].sum()),
        }
        for y in sorted(set(years.tolist()))
    }
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    out["max_year_share_of_net"] = finite(max(shares)) if shares else None
    if n:
        dsum = pd.Series(net).groupby(tr.day).sum()
        best = set(dsum.sort_values(ascending=False).index[:BEST_N].tolist())
        rest = np.array([d not in best for d in tr.day])
        out["net_ex_best5_sessions_sum_bp"] = finite(net[rest].sum()) if rest.any() else 0.0
    else:
        out["net_ex_best5_sessions_sum_bp"] = None
    if "gap_gross" in tr.tags and n:
        out["gap_stop_net_bp_per_event"] = finite((tr.tags["gap_gross"] - tr.rt).mean())
    if "reason" in tr.tags and n:
        rs, cnt = np.unique(tr.tags["reason"], return_counts=True)
        out["exit_reasons"] = {str(a): int(b) for a, b in zip(rs, cnt, strict=True)}
    v2 = os.environ.get("UST_DESK_V2_BP")
    if v2 and n:
        net2 = tr.gross - tr.orders * float(v2)
        out["desk_v2_net_bp_per_event"] = finite(net2.mean())
        out["desk_v2_daily_floored_t"] = finite(floored_t(daily_series(tr, cal, net2))[0])
    return out


def split_windows(tr: Trades, cal_all: IntArray) -> dict[str, tuple[Trades, IntArray]]:
    """Events and the session calendar of each window."""
    out: dict[str, tuple[Trades, IntArray]] = {}
    for name, (lo, hi) in WINDOWS.items():
        cm = (cal_all >= eday(lo)) & (cal_all <= eday(hi))
        tm = (tr.day >= eday(lo)) & (tr.day <= eday(hi))
        out[name] = (tr.subset(tm), cal_all[cm])
    return out


def subperiods(tr: Trades) -> dict[str, Any]:
    """Development sub-period means."""
    years = np.array([from_eday(k).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        m = (years >= a) & (years <= b) & (tr.day <= eday(WINDOWS["development"][1]))
        out[name] = {
            "events": int(m.sum()),
            "net_bp_per_event": finite(tr.net[m].mean()) if m.any() else None,
        }
    return out


def l0_gate(dev: Mapping[str, Any], subs: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gate on development (ruling 21)."""
    n = int(dev["events"])
    net, sd, ratio, t = (
        dev["net_bp_per_event"],
        dev["net_sd_bp"],
        dev["gross_over_round_trip"],
        dev["daily_net_floored_t"],
    )
    n_val = n / DEV_YEARS * 4.0
    mde = 2.0 * sd / math.sqrt(n_val) if (sd is not None and n_val > 0) else None
    pos_sub = sum(
        1 for v in subs.values() if v["net_bp_per_event"] is not None and v["net_bp_per_event"] > 0
    )
    rules = {
        "dev_events_ge_100": n >= MIN_DEV_TRADES,
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos_sub >= 2,
        "gross_ge_3x_round_trip": ratio is not None and ratio >= GROSS_MULTIPLE,
        "val_mde_le_dev_net": mde is not None and net is not None and mde <= net,
    }
    return {
        "rules": rules,
        "validation_mde_bp": finite(mde) if mde is not None else None,
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(st: Mapping[str, Mapping[str, Any]], corr_eom: float) -> dict[str, Any]:
    """Book admission (ruling 21)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    def le(x: Any, lim: float) -> bool:
        return x is not None and x <= lim

    rules = {
        "dev_net_gt_0": pos(dev["net_bp_per_event"]),
        "val_net_gt_0": pos(val["net_bp_per_event"]),
        "dev_t_ge_1": dev["daily_net_floored_t"] is not None
        and dev["daily_net_floored_t"] >= ADMIT_T,
        "dev_ex_best5_gt_0": pos(dev["net_ex_best5_sessions_sum_bp"]),
        "val_ex_best5_gt_0": pos(val["net_ex_best5_sessions_sum_bp"]),
        "dev_max_year_share_le_40pct": le(dev["max_year_share_of_net"], ADMIT_DEV_SHARE),
        "val_max_year_share_le_60pct": le(val["max_year_share_of_net"], ADMIT_VAL_SHARE),
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_eom) and abs(corr_eom) < ADMIT_CORR,
        "recent_net_gt_0": pos(rec["net_bp_per_event"]),
    }
    return {
        "rules": rules,
        "corr_eom1_dev_val": finite(corr_eom),
        "book_candidate": all(rules.values()),
    }


def relbrk_pass(st: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """RELBRK-1's own rule: validation net > 0 with floored t >= 2, and recent net > 0."""
    val, rec = st["validation"], st["recent"]
    rules = {
        "val_net_gt_0": val["net_bp_per_event"] is not None and val["net_bp_per_event"] > 0,
        "val_floored_t_ge_2": val["daily_net_floored_t"] is not None
        and val["daily_net_floored_t"] >= T_GATE,
        "recent_net_gt_0": rec["net_bp_per_event"] is not None and rec["net_bp_per_event"] > 0,
    }
    return {"rules": rules, "pass": all(rules.values())}


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p if math.isfinite(p) else 1.0, k) for k, p in ps.items())
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either is constant)."""
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def eom_proxy(ctx: Ctx, settles: Settles) -> FloatArray:
    """EOM-1 proxy on the RTH calendar: ZN settlement returns on E-2, E-1, E (ruling 20)."""
    rows = np.flatnonzero(ctx.rth)
    cal = ctx.days[rows]
    d = pd.to_datetime(cal.astype("datetime64[D]"))
    key = pd.Series(d.year * 100 + d.month)
    from_end = key.groupby(key).cumcount(ascending=False).to_numpy()
    today, prev = same_day_settle(settles, cal, ctx.grids["ZN"].iid[rows])
    r = np.asarray(bp(prev, today, DURATION["ZN"]), dtype=float)
    return np.where((from_end <= 2) & np.isfinite(r), r, 0.0)


# ---------------------------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------------------------

CARD_IDS: Final[dict[str, dict[str, str]]] = {
    "TAILREV-1": {"H1": "zn-open", "S1": "zn-close", "S2": "strip"},
    "SMT-1": {"H1": "zn-vs-zb", "S1": "zn-vs-zf", "S2": "curve"},
    "ONINV-1": {"H1": "zn-0820", "S1": "zn-0835", "S2": "zf-zb"},
    "SETLVL-1": {"H1": "zb-fade", "S1": "zb-break", "S2fade": "zn", "S2break": "zn"},
    "OPENVOL-1": {"H1": "zn-all", "S1": "zn-overnight", "S2": "zf-zb"},
    "FVG-1": {"H1": "zn-1011", "S1": "zn-0304", "S2": "zn-5m"},
    "RELBRK-1": {"H1": "zn-low", "S1": "zn-low-15", "S2": "zn-high", "S3": "zb-low"},
}


def build_ctx() -> tuple[Ctx, dict[str, Any], Settles]:
    """Load grids, exclusions, settlements and costs."""
    days = zn_session_days()
    grids = {r: load_grid(r, days) for r in ROOTS}
    zn = grids["ZN"]
    excl, reasons = common_excluded(zn)
    rth = rth_rows(zn)
    settles = {r: load_settles(r) for r in ROOTS}
    check_sealed([s.max_day for s in settles.values()])
    prev, nxt = neighbour_rows(rth)
    ctx = Ctx(
        grids=grids,
        days=days,
        rth=rth,
        excl=excl,
        events=load_events(),
        costs=load_order_costs(),
        settle_prev={r: prior_settle(settles[r], days, grids[r].iid) for r in ROOTS},
        prev_rth_row=prev,
        next_rth_row=nxt,
    )
    for r in ("ZN", "ZB", "ZF"):
        ctx.bars5[r] = aggregate(grids[r], 5)
    ctx.bars3["ZN"] = aggregate(zn, 3)
    info = {
        "sessions_loaded": int(days.size),
        "rth_sessions": int(rth.sum()),
        "first_session": from_eday(int(days[0])).isoformat(),
        "latest_session_loaded": from_eday(int(days[-1])).isoformat(),
        "latest_settlement_date": from_eday(max(s.max_day for s in settles.values())).isoformat(),
        "common_exclusion_counts": reasons,
        "common_excluded_sessions": int(excl.sum()),
        "bars_outside_session_frame": {r: g.dropped_outside_frame for r, g in grids.items()},
        "prior_settlement_available_share": {
            r: finite(np.mean(np.isfinite(ctx.settle_prev[r][~excl]))) for r in ROOTS
        },
        "bls0830_release_sessions": int(np.isin(days, list(ctx.events.bls0830)).sum()),
        "rel1000_sessions": int(np.isin(days, list(ctx.events.rel1000)).sum()),
    }
    return ctx, info, settles["ZN"]


def run() -> dict[str, Any]:
    """Screen every arm and return the results dictionary."""
    ctx, info, zn_settles = build_ctx()
    res: dict[str, Any] = {"run_id": RUN_ID, "cost_id": COST_ID, "data": info, "cards": {}}
    res["desk_v2"] = "reported" if os.environ.get("UST_DESK_V2_BP") else "not set; not reported"
    arms: dict[str, dict[str, Trades]] = {}
    extra: dict[str, Any] = {}

    arms["TAILREV-1"] = card_tailrev(ctx)

    # SMT-1 triggers and 1-second jobs
    trg_zb = smt_triggers(ctx, "ZB")
    trg_zf = smt_triggers(ctx, "ZF")
    extra["SMT-1"] = {
        "triggers_zn_vs_zb": int(trg_zb.j.size),
        "triggers_zn_vs_zf": int(trg_zf.j.size),
    }
    jobs = [
        Job("smt_h1", "ZN", "bracket", smt_candidates(ctx, trg_zb)),
        Job("smt_s1", "ZN", "bracket", smt_candidates(ctx, trg_zf)),
    ]
    jobs.extend(
        Job(f"oninv_0820_{r}", r, "bracket", oninv_candidates(ctx, r, "0820"))
        for r in ("ZN", "ZF", "ZB")
    )
    jobs.append(Job("oninv_0835_ZN", "ZN", "bracket", oninv_candidates(ctx, "ZN", "0835")))
    for root in ("ZB", "ZN"):
        f, b = setlvl_candidates(ctx, root)
        jobs.extend(
            [
                Job(f"set_fade_{root}", root, "bracket", f),
                Job(f"set_break_{root}", root, "bracket", b),
            ]
        )
    fvg_specs = {
        "H1": (ctx.bars3["ZN"], (col(10, 0), col(11, 0)), (col(11, 0), col(12, 0)), True),
        "S1": (ctx.bars3["ZN"], (col(3, 0), col(4, 0)), (col(4, 0), col(5, 0)), False),
        "S2": (ctx.bars5["ZN"], (col(10, 0), col(11, 0)), (col(11, 0), col(12, 0)), True),
    }
    fvg_counts: dict[str, int] = {}
    for arm, (bars, win, lw, skip) in fvg_specs.items():
        c = fvg_candidates(ctx, bars, win, lw, skip)
        fvg_counts[arm] = len(c)
        jobs.append(Job(f"fvg_{arm}", "ZN", "fvg", c))
    for root, side, name in (
        ("ZN", -1, "rel_low_ZN"),
        ("ZN", 1, "rel_high_ZN"),
        ("ZB", -1, "rel_low_ZB"),
    ):
        jobs.append(Job(name, root, "relbrk", relbrk_candidates(ctx, root, side)))
    extra["job_requests"] = {j.name: len(j.cands) for j in jobs}
    done = run_jobs(jobs)

    arms["SMT-1"] = {
        "H1": bracket_trades("ZN", done["smt_h1"], ctx.costs),
        "S1": bracket_trades("ZN", done["smt_s1"], ctx.costs),
        "S2": smt_curve(ctx, trg_zb),
    }
    on = {r: bracket_trades(r, done[f"oninv_0820_{r}"], ctx.costs) for r in ("ZN", "ZF", "ZB")}
    on_h1 = on["ZN"]
    rel_mask = on_h1.tags.get("release", np.zeros(on_h1.day.size, dtype=bool)).astype(bool)
    arms["ONINV-1"] = {
        "H1": on_h1,
        "S1": bracket_trades("ZN", done["oninv_0835_ZN"], ctx.costs),
        "S2": concat([on["ZF"], on["ZB"]]),
        "R_h1_release_days": on_h1.subset(rel_mask),
        "R_h1_other_days": on_h1.subset(~rel_mask),
        "R_zf_alone": on["ZF"],
        "R_zb_alone": on["ZB"],
    }
    arms["SETLVL-1"] = {
        "H1": bracket_trades("ZB", done["set_fade_ZB"], ctx.costs),
        "S1": bracket_trades("ZB", done["set_break_ZB"], ctx.costs),
        "S2fade": bracket_trades("ZN", done["set_fade_ZN"], ctx.costs),
        "S2break": bracket_trades("ZN", done["set_break_ZN"], ctx.costs),
    }
    extra["SETLVL-1"] = {"bounce_diagnostic": {r: bounce_diagnostic(ctx, r) for r in ("ZB", "ZN")}}
    ov = {r: openvol_trades(ctx, r) for r in ("ZN", "ZF", "ZB")}
    ov_true = openvol_trades(ctx, "ZN", tokyo_true=True)
    arms["OPENVOL-1"] = {
        "H1": concat(list(ov["ZN"].values())),
        "S1": concat([ov["ZN"][w] for w in ("1800", "tokyo", "0300")]),
        "S2": concat(list(ov["ZF"].values()) + list(ov["ZB"].values())),
        "R_tokyo_true_clock_h1": concat(list(ov_true.values())),
        **{f"R_window_{w}": t for w, t in ov["ZN"].items()},
        "R_tokyo_true_clock_window": ov_true["tokyo"],
    }
    fv: dict[str, Trades] = {}
    fill_info: dict[str, Any] = {}
    for arm in fvg_specs:
        d = done[f"fvg_{arm}"]
        fill_info[arm] = {
            "setups": fvg_counts[arm],
            "filled": int(d["filled"].astype(bool).sum()) if len(d) else 0,
        }
        fv[arm] = bracket_trades("ZN", d, ctx.costs)
    arms["FVG-1"] = fv
    extra["FVG-1"] = fill_info

    def rel_tr(root: str, d: pd.DataFrame, side: int, col_: str) -> Trades:
        if not len(d):
            return empty_trades()
        return outright(
            root,
            d["day"].to_numpy(),
            np.full(len(d), float(side)),
            d["entry_px"].to_numpy(dtype=float),
            d[col_].to_numpy(dtype=float),
            ctx.costs,
        )

    arms["RELBRK-1"] = {
        "H1": rel_tr("ZN", done["rel_low_ZN"], -1, "exit60_px"),
        "S1": rel_tr("ZN", done["rel_low_ZN"], -1, "exit15_px"),
        "S2": rel_tr("ZN", done["rel_high_ZN"], 1, "exit60_px"),
        "S3": rel_tr("ZB", done["rel_low_ZB"], -1, "exit60_px"),
    }

    # statistics
    rows = np.flatnonzero(ctx.rth)
    cal = ctx.days[rows]
    eom = eom_proxy(ctx, zn_settles)
    dv = (cal >= eday(WINDOWS["development"][0])) & (cal <= eday(WINDOWS["validation"][1]))
    h1_daily: dict[str, FloatArray] = {}
    for card, card_arms in arms.items():
        cres: dict[str, Any] = {"arms": {}, "extra": extra.get(card, {})}
        ps: dict[str, float] = {}
        for arm, tr in card_arms.items():
            wins = split_windows(tr, cal)
            st = {w: window_stats(t, c) for w, (t, c) in wins.items()}
            daily = daily_series(tr, cal, tr.net)
            entry: dict[str, Any] = {
                "registered": not arm.startswith("R_"),
                "windows": st,
                "subperiods": subperiods(wins["development"][0]),
                "corr_eom1_proxy": {
                    w: finite(
                        corr(
                            daily[(cal >= eday(a)) & (cal <= eday(b))],
                            eom[(cal >= eday(a)) & (cal <= eday(b))],
                        )
                    )
                    for w, (a, b) in WINDOWS.items()
                },
            }
            entry["l0"] = l0_gate(st["development"], entry["subperiods"])
            entry["admission"] = admission(st, corr(daily[dv], eom[dv]))
            if card == "RELBRK-1":
                entry["relbrk_rule"] = relbrk_pass(st)
            if not arm.startswith("R_"):
                t_dev = st["development"]["daily_net_floored_t"]
                ps[arm] = 1.0 - NormalDist().cdf(t_dev) if t_dev is not None else 1.0
            if arm == "H1":
                h1_daily[card] = daily
            cres["arms"][arm] = entry
        cres["holm_dev_one_sided"] = {k: finite(v) for k, v in holm(ps).items()}
        cres["raw_p_dev_one_sided"] = {k: finite(v) for k, v in ps.items()}
        res["cards"][card] = cres
    res["extra"] = {k: v for k, v in extra.items() if k not in res["cards"]}
    pairs: dict[str, Any] = {}
    names = list(h1_daily)
    for w, (a, b) in WINDOWS.items():
        m = (cal >= eday(a)) & (cal <= eday(b))
        pairs[w] = {
            f"{x}~{y}": finite(corr(h1_daily[x][m], h1_daily[y][m]))
            for i, x in enumerate(names)
            for y in names[i + 1 :]
        }
    res["h1_daily_net_correlations"] = pairs
    res["eom1_proxy_mean_daily_gross_bp"] = {
        w: finite(eom[(cal >= eday(a)) & (cal <= eday(b))].mean()) for w, (a, b) in WINDOWS.items()
    }
    return res


METRICS: Final = (
    ("events", "events", "count"),
    ("gross_bp_per_event", "gross_bp_per_event", "bp"),
    ("net_bp_per_event", "net_bp_per_event", "bp"),
    ("event_net_iid_t", "event_net_iid_t", "t"),
    ("daily_net_floored_t", "daily_net_floored_t", "t"),
    ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
    ("stress_net_bp_per_event", "stress_net_bp_per_event", "bp"),
    ("top5_share_of_net", "top5_share", "ratio"),
)


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """Rows of trials.jsonl (finite values only, no nulls)."""
    out: list[dict[str, Any]] = []

    def add(cid: str, sample: str, metric: str, value: float, unit: str, n: int, note: str) -> None:
        out.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": note,
            }
        )

    for card, cres in res["cards"].items():
        ids = CARD_IDS[card]
        for arm, entry in cres["arms"].items():
            if arm.startswith("R_"):
                parent = "OPENVOL-1" if card == "OPENVOL-1" else card
                hyp, suffix = "H1", ids["H1"]
                if card in {"TAILREV-1", "ONINV-1"} and arm.endswith("_alone"):
                    hyp, suffix = "S2", ids["S2"]
                cid = f"{parent}/{hyp}/{suffix}"
                prefix = arm.removeprefix("R_").lower() + "_"
                note = f"L0 batch 36 screen B, {card} report-only {arm}"
            else:
                hyp = "S2" if arm.startswith("S2") else arm
                cid = f"{card}/{hyp}/{ids[arm]}"
                prefix = {"S2fade": "fade_", "S2break": "break_"}.get(arm, "")
                note = f"L0 batch 36 screen B, {card} {arm}"
            for w, st in entry["windows"].items():
                n = int(st["events"])
                for key, metric, unit in METRICS:
                    v = st.get(key)
                    if v is not None:
                        add(cid, w, prefix + metric, v, unit, n, note)
                c = entry["corr_eom1_proxy"].get(w)
                if c is not None:
                    add(cid, w, prefix + "corr_eom1_proxy", c, "corr", st["sessions"], note)
            if arm.startswith("R_"):
                continue
            dev_n = int(entry["windows"]["development"]["events"])
            add(
                cid,
                "development",
                prefix + "l0_pass",
                float(entry["l0"]["pass"]),
                "pass",
                dev_n,
                json.dumps(entry["l0"]["rules"]),
            )
            hp = cres["holm_dev_one_sided"].get(arm)
            if hp is not None:
                add(cid, "development", prefix + "holm_p_one_sided", hp, "p", dev_n, note)
            add(
                cid,
                "validation",
                prefix + "book_candidate",
                float(entry["admission"]["book_candidate"]),
                "pass",
                int(entry["windows"]["validation"]["events"]),
                json.dumps(entry["admission"]["rules"]),
            )
            add(
                cid,
                "recent",
                prefix + "recent_net_gt_0",
                float(entry["admission"]["rules"]["recent_net_gt_0"]),
                "pass",
                int(entry["windows"]["recent"]["events"]),
                note,
            )
            if "relbrk_rule" in entry:
                add(
                    cid,
                    "validation",
                    prefix + "relbrk_rule_pass",
                    float(entry["relbrk_rule"]["pass"]),
                    "pass",
                    int(entry["windows"]["validation"]["events"]),
                    json.dumps(entry["relbrk_rule"]["rules"]),
                )
    return out


def main() -> None:
    """Run the screen and write results.json and trials.jsonl."""
    script = Path(__file__).resolve()
    code = hashlib.sha256(script.read_bytes()).hexdigest()
    res = run()
    res["code_sha256"] = code
    (OUT / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    rows = trial_rows(res, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} trial rows", file=sys.stderr)


if __name__ == "__main__":
    main()
