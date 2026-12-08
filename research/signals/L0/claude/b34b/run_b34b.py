# ruff: noqa: PLR0915, PLR0917
"""L0 batch 34 screen B (Claude, second implementation): SETMOM-1, DEMIN-1, DLVSTAT-1.

Binding text: ``research/signals/L0/batch_2026-12-08_b34_setmom.md``, CARDS.md Rank 1 (the
SETREV-1 signal), CARDS_round2.md Ranks 7 and 8 and section 2, and batch 31's common rules. The
numbered rulings are in ``REPORT.md`` (written before any return was computed). Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b34b/run_b34b.py

Reads 1-second ZN and UB bars (partitions ``year <= 2024``, sessions before 2025-01-01) and the
cash lane through ``ustalpha.cashrv`` readers (each window refuses dates outside it and every date
from 2025-01-01). Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only
(no price level, no trade ledger, no desk-cost parameter).
"""

import hashlib
import json
import math
import sys
import tempfile
from bisect import bisect_left
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from itertools import combinations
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

from ustalpha.cashrv import cards, curve, dated, events, financing, marks, pnl, windows
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import basis, cash
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import long_run_sd
from ustalpha.studies.roll2 import first_notice_day

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 34 screen B (Claude); rulings in L0/claude/b34b/REPORT.md"
K_DV01: Final = 3.0
SEAL: Final = date(2025, 1, 1)
EPOCH: Final = date(1970, 1, 1)
SEC_NS: Final = 1_000_000_000
FUT_FIRST_YEAR: Final = 2010
FUT_LAST_YEAR: Final = 2024
FUT_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
CASH_SAMPLES: Final = ("development", "validation", "recent")
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DEV_YEARS: Final = (date(2018, 12, 31) - date(2010, 6, 7)).days / 365.25
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "UB": 22.0}
TICK: Final[dict[str, float]] = {"ZN": 1 / 64, "UB": 1 / 32}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
Z_N: Final = 60
Z_MIN: Final = 2.0
EARLY_CLOSE_SEC: Final = 16 * 3600 + 30 * 60
DQ_DAYS: Final = ("2014-10-03", "2020-02-27", "2020-02-28", "2020-06-30")
NW_LAGS: Final = (10, 21)
BEST_N: Final = 5
# DEMIN-1
DEMIN_LOOKBACK: Final = 10
DEMIN_HOLD: Final = 10
TWIN_HOLD: Final = 20
MIN_FULL_YEARS: Final = 2
HEDGE_GAP_PTS: Final = 0.5
DEMINIMIS_PTS_PER_YEAR: Final = 0.25
# DLVSTAT-1: CBOT minimum remaining term (months from the first day of the delivery month) and
# the original-term cap of note roots, as in ``ustalpha.data.basis`` (CBOT chapters 21, 20, 19,
# 26, 18, 40; verified there 2026-12-08). Z3N is out by ruling 21.
DLV_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
MIN_MONTHS: Final[dict[str, int]] = {"ZT": 21, "ZF": 50, "ZN": 78, "TN": 113, "ZB": 180, "UB": 300}
NOTE_CAP_MONTHS: Final[dict[str, int]] = {"ZT": 63, "ZF": 63, "ZN": 120, "TN": 120}
BOND_ROOTS: Final = ("ZB", "UB")
DLV_ENTRY_OFFSET: Final = 12
# gates
T_GATE: Final = 2.0
POWER_T: Final = 2.45
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_FIRST_SHARE: Final = 0.40
ADMIT_SECOND_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
YEAR_SHARE_CAP: Final = 0.60


def hms(h: int, m: int, s: int = 0) -> int:
    """Seconds after New York midnight."""
    return h * 3600 + m * 60 + s


CLOCKS: Final[dict[str, int]] = {
    "1455": hms(14, 55),
    "145959": hms(14, 59, 59),
    "1500": hms(15, 0),
    "150030": hms(15, 0, 30),
    "1501": hms(15, 1),
    "1515": hms(15, 15),
    "1530": hms(15, 30),
    "1600": hms(16, 0),
}


class SealError(AssertionError):
    """Raised when anything dated on or after 2025-01-01 would be read."""


# ---------------------------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------------------------


def eday(d: date) -> int:
    """Days since 1970-01-01."""
    return (d - EPOCH).days


def from_eday(k: int) -> date:
    """Inverse of ``eday``."""
    return EPOCH + timedelta(days=int(k))


def ny_ns(days: IntArray, sec_of_day: int) -> IntArray:
    """UTC nanoseconds of New York wall time ``sec_of_day`` on each epoch day."""
    base = pd.DatetimeIndex(np.asarray(days, dtype="int64").astype("datetime64[D]"))
    local = (base + pd.Timedelta(seconds=sec_of_day)).tz_localize(NY)
    return np.asarray(local.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def check_sealed(days: Iterable[date], what: str) -> date | None:
    """Return the latest date, raising ``SealError`` if any is on or after the seal."""
    vals = [pd.Timestamp(d).date() for d in days]
    if not vals:
        return None
    latest = max(vals)
    if latest >= SEAL:
        msg = f"{what}: a date on or after {SEAL} was read ({latest})"
        raise SealError(msg)
    return latest


# ---------------------------------------------------------------------------------------------
# Futures: 1-second front tape and P(T)
# ---------------------------------------------------------------------------------------------


def read_partition(root: str, year: int) -> pa.Table:
    """Rows of one root-year partition with sessions in that year and before the seal (ruling 1)."""
    if year >= SEAL.year:
        msg = f"partition year={year} is sealed"
        raise SealError(msg)
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}" / f"year={year}"
    if not path.is_dir():
        msg = f"missing partition ohlcv-1s {root} {year}"
        raise FileNotFoundError(msg)
    lo = date(year, 1, 1)
    hi = min(date(year, 12, 31), SEAL - timedelta(days=1))
    flt = (pc.field("session_date") >= pa.scalar(lo, pa.date32())) & (
        pc.field("session_date") <= pa.scalar(hi, pa.date32())
    )
    return ds.dataset(path, format="parquet").to_table(
        columns=["ts_event", "instrument_id", "close", "volume", "session_date"], filter=flt
    )


def load_front_ids(root: str) -> pd.Series:
    """Front instrument id by session epoch day (rolls_volume, sessions before the seal)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"] == root]
    day = r["session_date"].to_numpy().astype("datetime64[D]").astype(np.int64)
    out = pd.Series(r["front_id"].to_numpy(dtype=float), index=pd.Index(day, name="day"))
    return out.loc[out.index < eday(SEAL)]


def session_bounds(day: IntArray) -> tuple[IntArray, IntArray, IntArray]:
    """Unique session days and the start and stop index of each in a day-sorted array."""
    days, start = np.unique(day, return_index=True)
    stop = np.append(start[1:], day.size)
    return days.astype(np.int64), start.astype(np.int64), stop.astype(np.int64)


def price_before(
    ts: IntArray, close: FloatArray, start: IntArray, stop: IntArray, t_ns: IntArray
) -> FloatArray:
    """P(T) per session: close of the last bar of the session starting strictly before T (ruling 4).

    ``ts`` is sorted ascending and sessions are contiguous blocks ``[start, stop)``. NaN when the
    session has no bar before T.
    """
    idx = np.searchsorted(ts, t_ns, side="left") - 1
    idx = np.minimum(idx, stop - 1)
    ok = idx >= start
    out = np.full(start.size, np.nan)
    out[ok] = close[idx[ok]]
    return out


def ny_sec_and_day(ts_ns: IntArray) -> tuple[IntArray, IntArray]:
    """New York seconds of day and New York civil epoch day of UTC ns timestamps."""
    idx = pd.DatetimeIndex(np.asarray(ts_ns, dtype="int64").astype("datetime64[ns]"), tz="UTC")
    loc = idx.tz_convert(NY)
    sec = np.asarray(loc.hour * 3600 + loc.minute * 60 + loc.second, dtype=np.int64)
    civil = np.asarray(loc.normalize().tz_localize(None).as_unit("s").asi8 // 86400, dtype=np.int64)
    return sec, civil


def root_sessions(root: str) -> pd.DataFrame:
    """Per-session P(T) at every named clock of the front contract, 2010-2024 (rulings 4, 5)."""
    fronts = load_front_ids(root)
    parts: list[pd.DataFrame] = []
    for year in range(FUT_FIRST_YEAR, FUT_LAST_YEAR + 1):
        tbl = read_partition(root, year)
        day = pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()).to_numpy()
        iid = pc.cast(tbl["instrument_id"], pa.int64()).to_numpy()
        vol = pc.cast(tbl["volume"], pa.int64()).to_numpy()
        ts = pc.cast(tbl["ts_event"], pa.int64()).to_numpy()
        close = tbl["close"].to_numpy()
        front = fronts.reindex(day).to_numpy()
        keep = (iid == front) & (vol > 0)
        ts, close, day, iid = ts[keep], close[keep], day[keep], iid[keep]
        order = np.lexsort((ts, day))
        ts, close, day, iid = ts[order], close[order], day[order], iid[order]
        if ts.size and np.any(np.diff(ts) < 0):
            msg = f"{root} {year}: sessions overlap in time"
            raise ValueError(msg)
        days, start, stop = session_bounds(day)
        check_sealed((from_eday(int(k)) for k in days[-1:]), f"{root} 1-second bars")
        cols: dict[str, Any] = {"iid": iid[start]}
        for name, sec in CLOCKS.items():
            cols[name] = price_before(ts, close, start, stop, ny_ns(days, sec))
        last_sec, last_civil = ny_sec_and_day(ts[stop - 1])
        cols["last_sec"] = last_sec
        cols["last_same_day"] = last_civil == days
        t_lo, t_hi = ny_ns(days, hms(8, 20)), ny_ns(days, hms(15, 0))
        cols["rth_bars"] = np.searchsorted(ts, t_hi) - np.searchsorted(ts, t_lo)
        parts.append(pd.DataFrame(cols, index=pd.Index(days, name="day")))
        print(f"loaded {root} {year}: {days.size} sessions", file=sys.stderr)
    out = pd.concat(parts).sort_index()
    if not out.index.is_unique:
        msg = f"{root}: a session appears in two partitions"
        raise ValueError(msg)
    return out


# ---------------------------------------------------------------------------------------------
# Calendars and exclusions (ruling 7)
# ---------------------------------------------------------------------------------------------


def good_friday(year: int) -> date:
    """Good Friday (Gregorian Easter minus two days)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return date(year, month, day + 1) - timedelta(days=2)


def bond_holidays(lo: date, hi: date) -> frozenset[date]:
    """US federal holidays (observed) plus Good Friday between ``lo`` and ``hi``."""
    fed = {d.date() for d in USFederalHolidayCalendar().holidays(lo, hi)}
    gf = {good_friday(y) for y in range(lo.year, hi.year + 1)}
    return frozenset(d for d in fed | gf if lo <= d <= hi)


def _weekday_before(d: date, holidays: Collection[date]) -> date:
    cur = d - timedelta(days=1)
    while cur.weekday() >= 5 or cur in holidays:
        cur -= timedelta(days=1)
    return cur


def sifma_early_closes(year: int) -> frozenset[date]:
    """SIFMA 14:00 early-close rule list of one year."""
    hol = bond_holidays(date(year - 1, 12, 1), date(year + 1, 1, 31))
    out = {good_friday(year) - timedelta(days=1)}
    memorial = max(date(year, 5, d) for d in range(25, 32) if date(year, 5, d).weekday() == 0)
    out.add(memorial - timedelta(days=3))
    out.add(_weekday_before(date(year, 7, 4), hol))
    thanks = [date(year, 11, d) for d in range(1, 31) if date(year, 11, d).weekday() == 3][3]
    out.add(thanks + timedelta(days=1))
    out.add(_weekday_before(date(year, 12, 25), hol))
    dec31 = date(year, 12, 31)
    while dec31.weekday() >= 5:
        dec31 -= timedelta(days=1)
    out.add(dec31)
    return frozenset(out)


def fomc_scheduled() -> frozenset[int]:
    """Scheduled FOMC statement days before the seal (epoch days)."""
    f = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    days = [pd.Timestamp(x).date() for x in f["date"]]
    return frozenset(
        eday(d) for d, s in zip(days, f["scheduled"], strict=True) if int(s) == 1 and d < SEAL
    )


def month_end_rank(cal: IntArray) -> IntArray:
    """Rank of each session from its month's last session on the calendar (0 = E)."""
    d = pd.to_datetime(np.asarray(cal).astype("datetime64[D]"))
    key = pd.Series(d.year * 100 + d.month)
    return key.groupby(key).cumcount(ascending=False).to_numpy().astype(np.int64)


def excluded_sessions(zn: pd.DataFrame, fomc: Collection[int]) -> tuple[BoolArray, dict[str, int]]:
    """Common exclusions on the ZN session calendar, with counts per reason (ruling 7)."""
    days = zn.index.to_numpy()
    dlist = [from_eday(int(k)) for k in days]
    lo, hi = dlist[0], dlist[-1]
    hol = bond_holidays(lo - timedelta(days=7), hi + timedelta(days=7))
    with_rth = {from_eday(int(k)) for k, n in zip(days, zn["rth_bars"], strict=True) if n > 0}
    closure = set(hol)
    cur = lo
    while cur <= hi:
        if cur.weekday() < 5 and cur not in with_rth:
            closure.add(cur)
        cur += timedelta(days=1)
    sifma = set().union(*(sifma_early_closes(y) for y in range(lo.year, hi.year + 1)))
    short = {
        from_eday(int(k))
        for k, s, same in zip(days, zn["last_sec"], zn["last_same_day"], strict=True)
        if (not same) or s < EARLY_CLOSE_SEC
    }
    dq = {date.fromisoformat(x) for x in DQ_DAYS}

    def next_weekday(d: date) -> date:
        n = d + timedelta(days=1)
        while n.weekday() >= 5:
            n += timedelta(days=1)
        return n

    reasons = Counter[str]()
    out = np.zeros(days.size, dtype=bool)
    for i, d in enumerate(dlist):
        flags = {
            "fomc": eday(d) in fomc,
            "early_close": d in sifma or d in short,
            "closure_eve": next_weekday(d) in closure,
            "on_closure": d in hol,
            "data_quality": d in dq,
        }
        reasons.update(k for k, v in flags.items() if v)
        out[i] = any(flags.values())
    return out, dict(reasons)


# ---------------------------------------------------------------------------------------------
# SETMOM-1 arithmetic (pure)
# ---------------------------------------------------------------------------------------------


def to_bp(p_from: FloatArray, p_to: FloatArray, dur: float) -> FloatArray:
    """Yield-bp equivalent of a long price move from ``p_from`` to ``p_to`` (ruling 6)."""
    return (np.asarray(p_to, dtype=float) / np.asarray(p_from, dtype=float) - 1.0) * 1e4 / dur


def prior_sd(s: FloatArray, eligible: BoolArray, n: int = Z_N) -> FloatArray:
    """Sd (ddof 1) of the previous ``n`` eligible finite values of ``s``, today excluded.

    Ruling 8: exactly ``n`` earlier eligible values are required, else NaN.
    """
    s = np.asarray(s, dtype=float)
    valid = np.asarray(eligible, dtype=bool) & np.isfinite(s)
    hist = s[valid]
    roll = pd.Series(hist).rolling(n).std(ddof=1).to_numpy() if hist.size else np.zeros(0)
    before = np.cumsum(valid) - valid.astype(np.int64)
    out = np.full(s.size, np.nan)
    ok = before >= n
    out[ok] = roll[before[ok] - 1]
    return out


def zscore(s: FloatArray, eligible: BoolArray, n: int = Z_N) -> FloatArray:
    """``s`` over the sd of its previous ``n`` eligible values (NaN where undefined)."""
    sd = prior_sd(s, eligible, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.asarray(s, dtype=float) / sd
    z[~np.isfinite(z)] = np.nan
    return z


def follow_trades(
    z: FloatArray, take: BoolArray, entry: FloatArray, exit_: FloatArray, dur: float
) -> tuple[BoolArray, FloatArray, FloatArray]:
    """Trades where |z| >= 2 on ``take`` days, position +sign(z) (ruling 9).

    Returns:
        ``(mask, position, gross_bp)`` over the rows; position and gross are NaN off-trade.
    """
    z = np.asarray(z, dtype=float)
    ok = (
        np.asarray(take, dtype=bool)
        & np.isfinite(z)
        & (np.abs(z) >= Z_MIN)
        & np.isfinite(entry)
        & np.isfinite(exit_)
    )
    pos = np.where(ok, np.sign(z), np.nan)
    gross = np.where(ok, pos * to_bp(entry, exit_, dur), np.nan)
    return ok, pos, gross


def tick_stress_bp(root: str, entry_px: FloatArray) -> FloatArray:
    """One tick per side plus USD 1.25 per contract per side, round trip, in bp (ruling 3)."""
    px = np.asarray(entry_px, dtype=float)
    dur = DURATION[root]
    tick_bp = TICK[root] / px * 1e4 / dur
    fee_bp = FEE_USD_SIDE / (px * POINT_USD * dur * 1e-4)
    return 2.0 * (tick_bp + fee_bp)


def futures_order_costs() -> dict[str, float]:
    """desk-v1 order cost in bp at USD 3k DV01 per root (ruling 3; never printed)."""
    extract = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    full = desk_cost.load()
    for r in DURATION:
        if r in extract and not math.isclose(
            extract[r].order_cost_bp(K_DV01), full[r].order_cost_bp(K_DV01)
        ):
            msg = f"desk-v1 copies disagree for {r}"
            raise ValueError(msg)
    return {r: (extract[r] if r in extract else full[r]).order_cost_bp(K_DV01) for r in DURATION}


def eom_proxy(cal: IntArray, zn: pd.DataFrame) -> FloatArray:
    """EOM-1 proxy daily gross bp on the ZN calendar (ruling 13)."""
    rank = month_end_rank(cal)
    p = zn["1500"].reindex(cal).to_numpy(dtype=float)
    iid = zn["iid"].reindex(cal).to_numpy(dtype=float)
    out = np.zeros(cal.size)
    for i in range(1, cal.size):
        same = iid[i] == iid[i - 1]
        if rank[i] <= 2 and same and np.isfinite(p[i]) and np.isfinite(p[i - 1]):
            out[i] = to_bp(np.array([p[i - 1]]), np.array([p[i]]), DURATION["ZN"])[0]
    return out


# ---------------------------------------------------------------------------------------------
# Statistics shared by both lanes
# ---------------------------------------------------------------------------------------------


def floored_t(daily: FloatArray) -> float:
    """Mean over max(iid SE, NW lag 10, NW lag 21) of a daily series (rulings 10, 27)."""
    x = np.asarray(daily, dtype=float)
    if x.size < 3 or not np.any(x):
        return float("nan")
    ses = [float(np.std(x, ddof=1)) / math.sqrt(x.size)]
    ses.extend(long_run_sd(x, lag=k) / math.sqrt(x.size) for k in NW_LAGS)
    se = max(v for v in ses if math.isfinite(v))
    return float(x.mean() / se) if se > 0 else float("nan")


def iid_t(x: FloatArray) -> float:
    """Iid t of a mean."""
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return float("nan")
    sd = float(np.std(x, ddof=1))
    return float(x.mean() / (sd / math.sqrt(x.size))) if sd > 0 else float("nan")


def p_two(t: float) -> float:
    """Two-sided normal p-value (1 when undefined)."""
    if not math.isfinite(t):
        return 1.0
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    out: dict[str, float] = {}
    run = 0.0
    items = sorted(ps.items(), key=lambda kv: kv[1])
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (len(items) - i) * p))
        out[k] = run
    return out


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN when either side is constant)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def fin(x: Any) -> float | None:
    """Rounded finite float or None."""
    try:
        v = float(x)
    except TypeError, ValueError:
        return None
    return round(v, 6) if math.isfinite(v) else None


def year_shares(daily: pd.Series) -> float | None:
    """Largest calendar-year share of a positive window total (None when the total is <= 0)."""
    total = float(daily.sum())
    if total <= 0:
        return None
    years = pd.DatetimeIndex(daily.index).year
    return float(daily.groupby(years).sum().max() / total)


def ex_best_days(daily: pd.Series, n: int = BEST_N) -> float:
    """Window net sum without its ``n`` best sessions."""
    vals = np.sort(daily.to_numpy(dtype=float))[::-1]
    return float(vals[n:].sum())


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """Per-trade and per-session outcomes of one arm in one window (bp per USD 3k DV01)."""

    entry: pd.Series  # entry date of each trade (datetime64)
    side: FloatArray
    gross: FloatArray
    cost: FloatArray
    net: FloatArray
    daily: pd.Series  # daily net over every session of the window
    daily_gross: pd.Series
    daily_cost: pd.Series
    extra: dict[str, Any] = field(default_factory=dict)


def arm_stats(arm: Arm, eom: pd.Series) -> dict[str, Any]:
    """Every aggregate of one arm in one window (rulings 10, 27)."""
    n = int(arm.net.size)
    days = pd.DatetimeIndex(arm.entry)
    per_date = pd.Series(arm.net, index=days).groupby(level=0).mean() if n else pd.Series([])
    total = float(arm.net.sum())
    top5 = float(np.sort(arm.net)[::-1][:BEST_N].sum()) if n else 0.0
    daily2x = arm.daily_gross - 2.0 * arm.daily_cost
    by_year: dict[str, Any] = {}
    years = days.year if n else pd.Index([])
    for y in sorted(set(years.tolist())):
        m = np.asarray(years == y)
        by_year[str(y)] = {
            "trades": int(m.sum()),
            "gross_bp_per_trade": fin(arm.gross[m].mean()),
            "net_bp_per_trade": fin(arm.net[m].mean()),
            "net_sum_bp": fin(arm.net[m].sum()),
        }
    dyear = arm.daily.groupby(pd.DatetimeIndex(arm.daily.index).year).sum()
    out: dict[str, Any] = {
        "trades": n,
        "event_dates": len(per_date),
        "sessions": len(arm.daily),
        "gross_bp_per_trade": fin(arm.gross.mean()) if n else None,
        "net_bp_per_trade": fin(arm.net.mean()) if n else None,
        "gross_over_round_trip": (
            fin(arm.gross.mean() / arm.cost.mean()) if n and arm.cost.mean() > 0 else None
        ),
        "net_sum_bp": fin(total),
        "event_t": fin(iid_t(per_date.to_numpy(dtype=float))) if n else None,
        "trade_net_iid_t": fin(iid_t(arm.net)) if n else None,
        "trade_gross_iid_t": fin(iid_t(arm.gross)) if n else None,
        "daily_net_floored_t": fin(floored_t(arm.daily.to_numpy(dtype=float))),
        "daily_gross_floored_t": fin(floored_t(arm.daily_gross.to_numpy(dtype=float))),
        "net_2x_cost_bp_per_trade": fin((arm.gross - 2.0 * arm.cost).mean()) if n else None,
        "daily_net_2x_cost_floored_t": fin(floored_t(daily2x.to_numpy(dtype=float))),
        "hit_rate": fin(np.mean(arm.net > 0)) if n else None,
        "long_trades": int(np.sum(arm.side > 0)),
        "short_trades": int(np.sum(arm.side < 0)),
        "long_net_bp_per_trade": fin(arm.net[arm.side > 0].mean())
        if np.any(arm.side > 0)
        else None,
        "short_net_bp_per_trade": (
            fin(arm.net[arm.side < 0].mean()) if np.any(arm.side < 0) else None
        ),
        "top5_trade_share_of_net": fin(top5 / total) if n and total != 0 else None,
        "max_year_share_of_net": fin(year_shares(arm.daily)),
        "net_ex_best5_sessions_sum_bp": fin(ex_best_days(arm.daily)),
        "by_year": by_year,
        "daily_net_sum_by_year": {str(k): fin(v) for k, v in dyear.items()},
        "corr_eom1_proxy": fin(corr(arm.daily.to_numpy(), eom.reindex(arm.daily.index).to_numpy())),
    }
    out.update({k: (fin(v) if isinstance(v, float) else v) for k, v in arm.extra.items()})
    return out


def admission(
    first: Mapping[str, Any], second: Mapping[str, Any], rec: Mapping[str, Any], corr_pool: float
) -> dict[str, Any]:
    """Book admission checks (rulings 12, 29).

    ``first`` plays development's role and ``second`` validation's role.
    """

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    def share_ok(x: Any, cap: float) -> bool:
        return x is not None and x <= cap

    rules = {
        "first_net_gt_0": pos(first["net_bp_per_trade"]),
        "second_net_gt_0": pos(second["net_bp_per_trade"]),
        "first_floored_t_ge_1": (first["daily_net_floored_t"] or -99.0) >= ADMIT_T,
        "first_ex_best5_gt_0": pos(first["net_ex_best5_sessions_sum_bp"]),
        "second_ex_best5_gt_0": pos(second["net_ex_best5_sessions_sum_bp"]),
        "first_max_year_share_le_40pct": share_ok(
            first["max_year_share_of_net"], ADMIT_FIRST_SHARE
        ),
        "second_max_year_share_le_60pct": share_ok(
            second["max_year_share_of_net"], ADMIT_SECOND_SHARE
        ),
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_pool) and abs(corr_pool) < ADMIT_CORR,
        "recent_net_gt_0": pos(rec["net_bp_per_trade"]),
    }
    return {
        "rules": rules,
        "corr_eom1_pooled": fin(corr_pool),
        "book_candidate": all(rules.values()),
    }


# ---------------------------------------------------------------------------------------------
# SETMOM-1 driver
# ---------------------------------------------------------------------------------------------


def setmom(results: dict[str, Any]) -> tuple[dict[str, Any], pd.Series, dict[str, date | None]]:
    """Screen SETMOM-1 (H1, S1, S2 and two diagnostics); return its results and the EOM proxy."""
    order_bp = futures_order_costs()
    zn_all = root_sessions("ZN")
    ub_all = root_sessions("UB")
    last = {
        "ZN_1s": from_eday(int(zn_all.index.max())),
        "UB_1s": from_eday(int(ub_all.index.max())),
    }
    for k, v in last.items():
        check_sealed([v], k)
    zn = zn_all.loc[zn_all["rth_bars"] > 0]
    cal = zn.index.to_numpy().astype(np.int64)
    lo, hi = eday(FUT_WINDOWS["development"][0]), eday(FUT_WINDOWS["recent"][1])
    cal = cal[(cal >= lo) & (cal <= hi)]
    zn = zn.loc[cal]
    common, reasons = excluded_sessions(zn, fomc_scheduled())
    month_end = month_end_rank(cal) <= 3
    elig = ~common & ~month_end

    def px(tab: pd.DataFrame, col: str) -> FloatArray:
        return np.asarray(tab[col].reindex(cal).to_numpy(dtype=float), dtype=float)

    z_by_root: dict[str, FloatArray] = {}
    for root, tab in (("ZN", zn_all), ("UB", ub_all)):
        s = to_bp(px(tab, "1455"), px(tab, "145959"), DURATION[root])
        z_by_root[root] = zscore(s, elig)

    def arm(root: str, entry_col: str, exit_col: str) -> pd.DataFrame:
        tab = zn_all if root == "ZN" else ub_all
        e, x = px(tab, entry_col), px(tab, exit_col)
        ok, pos, gross = follow_trades(z_by_root[root], elig, e, x, DURATION[root])
        rt = 2.0 * order_bp[root]
        return pd.DataFrame(
            {
                "day": cal[ok],
                "side": pos[ok],
                "gross": gross[ok],
                "cost": np.full(int(ok.sum()), rt),
                "tick_cost": tick_stress_bp(root, e[ok]),
            }
        )

    specs = {
        "H1": ("ZN", "150030", "1600", "SETMOM-1/H1/zn1600"),
        "S1": ("ZN", "150030", "1530", "SETMOM-1/S1/zn1530"),
        "S2": ("UB", "150030", "1600", "SETMOM-1/S2/ub1600"),
        "D1": ("ZN", "1501", "1600", "SETMOM-1/D1/zn1600lat60"),
        "D2": ("ZN", "150030", "1515", "SETMOM-1/D2/zn1515"),
    }
    eom = eom_proxy(cal, zn)
    sess_idx = pd.DatetimeIndex(cal.astype("datetime64[D]"))
    eom_s = pd.Series(eom, index=sess_idx)
    card: dict[str, Any] = {"arms": {}}
    for name, (root, ec, xc, cid) in specs.items():
        tr = arm(root, ec, xc)
        tr_idx = pd.DatetimeIndex(tr["day"].to_numpy().astype("datetime64[D]"))
        wins: dict[str, Any] = {}
        for w, (wlo, whi) in FUT_WINDOWS.items():
            cm = (cal >= eday(wlo)) & (cal <= eday(whi))
            tm = (tr["day"] >= eday(wlo)) & (tr["day"] <= eday(whi))
            t = tr.loc[tm]
            idx = sess_idx[cm]
            daily = pd.Series(0.0, index=idx)
            dgross = pd.Series(0.0, index=idx)
            dcost = pd.Series(0.0, index=idx)
            dtick = pd.Series(0.0, index=idx)
            ti = tr_idx[tm.to_numpy()]
            daily.loc[ti] = (t["gross"] - t["cost"]).to_numpy()
            dgross.loc[ti] = t["gross"].to_numpy()
            dcost.loc[ti] = t["cost"].to_numpy()
            dtick.loc[ti] = (t["gross"] - t["tick_cost"]).to_numpy()
            a = Arm(
                entry=pd.Series(ti),
                side=t["side"].to_numpy(dtype=float),
                gross=t["gross"].to_numpy(dtype=float),
                cost=t["cost"].to_numpy(dtype=float),
                net=(t["gross"] - t["cost"]).to_numpy(dtype=float),
                daily=daily,
                daily_gross=dgross,
                daily_cost=dcost,
                extra={
                    "tick_stress_net_bp_per_trade": (
                        float((t["gross"] - t["tick_cost"]).mean()) if len(t) else float("nan")
                    ),
                    "tick_stress_daily_floored_t": floored_t(dtick.to_numpy()),
                },
            )
            wins[w] = arm_stats(a, eom_s)
        dev = wins["development"]
        subs: dict[str, Any] = {}
        years = pd.DatetimeIndex(tr_idx).year
        dev_m = tr["day"].to_numpy() <= eday(FUT_WINDOWS["development"][1])
        for sname, (ya, yb) in SUBPERIODS.items():
            m = dev_m & np.asarray((years >= ya) & (years <= yb))
            subs[sname] = {
                "trades": int(m.sum()),
                "net_bp_per_trade": fin((tr["gross"] - tr["cost"]).to_numpy()[m].mean())
                if m.any()
                else None,
            }
        entry: dict[str, Any] = {"candidate_id": cid, "windows": wins, "subperiods_dev": subs}
        if name in {"H1", "S1", "S2"}:
            val, rec = wins["validation"], wins["recent"]
            entry["pass_rule"] = {
                "val_net_gt_0": (val["net_bp_per_trade"] or -1) > 0,
                "val_floored_t_ge_2": (val["daily_net_floored_t"] or -99) >= T_GATE,
                "val_gross_ge_3x_round_trip": (val["gross_over_round_trip"] or -99)
                >= GROSS_MULTIPLE,
                "recent_net_gt_0": (rec["net_bp_per_trade"] or -1) > 0,
            }
            entry["pass"] = all(entry["pass_rule"].values())
            n_dev = int(dev["trades"])
            sd = (
                float(np.std((tr["gross"] - tr["cost"]).to_numpy()[dev_m], ddof=1))
                if n_dev > 1
                else math.nan
            )
            mde = 2.0 * sd / math.sqrt(n_dev / DEV_YEARS * 4.0) if n_dev > 1 else math.nan
            pos_sub = sum(1 for v in subs.values() if (v["net_bp_per_trade"] or -1) > 0)
            l0_rules = {
                "dev_trades_ge_100": n_dev >= MIN_DEV_TRADES,
                "floored_t_ge_2": (dev["daily_net_floored_t"] or -99) >= T_GATE,
                "subperiods_2_of_3": pos_sub >= 2,
                "gross_ge_3x_round_trip": (dev["gross_over_round_trip"] or -99) >= GROSS_MULTIPLE,
                "val_mde_le_dev_net": math.isfinite(mde)
                and dev["net_bp_per_trade"] is not None
                and mde <= dev["net_bp_per_trade"],
            }
            entry["l0_dev"] = {
                "rules": l0_rules,
                "pass": all(l0_rules.values()),
                "validation_mde_bp": fin(mde),
                "note": "development is contaminated: reported only",
            }
            vr = (cal >= eday(FUT_WINDOWS["validation"][0])) & (
                cal <= eday(FUT_WINDOWS["recent"][1])
            )
            d_all = pd.Series(0.0, index=sess_idx)
            d_all.loc[tr_idx] = (tr["gross"] - tr["cost"]).to_numpy()
            entry["admission"] = admission(val, rec, rec, corr(d_all.to_numpy()[vr], eom[vr]))
        card["arms"][name] = entry
    ps = {
        k: p_two(card["arms"][k]["windows"]["validation"]["daily_net_floored_t"] or math.nan)
        for k in ("S1", "S2")
    }
    card["holm_secondaries_validation"] = {k: fin(v) for k, v in holm(ps).items()}
    results["setmom_calendar"] = {
        "zn_sessions": int(cal.size),
        "common_excluded": int(common.sum()),
        "common_exclusion_counts": reasons,
        "month_end_excluded_not_common": int((month_end & ~common).sum()),
        "eligible_sessions": int(elig.sum()),
    }
    results["eom1_proxy_mean_daily_gross_bp"] = {
        w: fin(eom[(cal >= eday(a)) & (cal <= eday(b))].mean()) for w, (a, b) in FUT_WINDOWS.items()
    }
    return card, eom_s, last


# ---------------------------------------------------------------------------------------------
# Cash lane: loading
# ---------------------------------------------------------------------------------------------


def full_years(settle: npt.ArrayLike, maturity: npt.ArrayLike) -> IntArray:
    """Whole years from ``settle`` to ``maturity`` by anniversary count (ruling 15)."""
    s = pd.DatetimeIndex(np.asarray(settle, dtype="datetime64[D]"))
    m = pd.DatetimeIndex(np.asarray(maturity, dtype="datetime64[D]"))
    years = np.asarray(m.year - s.year, dtype=np.int64)
    before = (np.asarray(m.month) < np.asarray(s.month)) | (
        (np.asarray(m.month) == np.asarray(s.month)) & (np.asarray(m.day) < np.asarray(s.day))
    )
    return np.maximum(years - before.astype(np.int64), 0)


def threshold(n_years: IntArray) -> FloatArray:
    """De minimis threshold price 100 - 0.25 x full years (ruling 15)."""
    return 100.0 - DEMINIMIS_PTS_PER_YEAR * np.asarray(n_years, dtype=float)


def oid_dates(auctions: pd.DataFrame, day: date) -> tuple[dict[str, pd.Timestamp], int]:
    """First auction date (on or before ``day``) priced below the de minimis OID, by CUSIP.

    A CUSIP is excluded from that auction date on (ruling 16). Also returns the number of
    auctions without a high yield.
    """
    a = auctions.loc[auctions["auction_date"].le(pd.Timestamp(day))]
    has = np.isfinite(a["high_yield_pct"]) & np.isfinite(a["coupon_pct"]) & a["issue_date"].notna()
    b = a.loc[has]
    px = cash.price_from_yield(
        b["high_yield_pct"].to_numpy(dtype=float),
        b["coupon_pct"].to_numpy(dtype=float),
        b["maturity"].to_numpy(dtype="datetime64[D]"),
        b["issue_date"].to_numpy(dtype="datetime64[D]"),
    )
    n = full_years(
        b["issue_date"].to_numpy(dtype="datetime64[D]"),
        b["maturity"].to_numpy(dtype="datetime64[D]"),
    )
    bad = np.isfinite(px) & (px < threshold(n) - 1e-9)
    first = b.loc[bad].groupby(b.loc[bad, "cusip"].astype(str))["auction_date"].min()
    return {str(k): pd.Timestamp(v) for k, v in first.items()}, int((~has).sum())


@dataclass(frozen=True, slots=True, kw_only=True)
class CashCtx:
    """One cash window: market, eligible survey rows and fee schedule (no returns)."""

    sample: str
    market: pnl.Market
    rows: pd.DataFrame  # eligible 13:00 rows (ruling 14, no two-year rule), one per (date, cusip)
    by_day: Mapping[date, pd.DataFrame]
    auctions: pd.DataFrame  # nominal note and bond auctions up to the window end
    securities: pd.DataFrame
    delivery_auctions: pd.DataFrame
    ctds: Mapping[date, frozenset[str]]
    fees: pd.DataFrame
    last_read: dict[str, str]


def load_cash(sample: str, models: Mapping[str, desk_cost.DeskCost]) -> CashCtx:
    """Read one cash window and build its market and survey rows (rulings 1, 2, 14)."""
    _, hi = windows.resolve_range(sample)
    prices = windows.read_cash_prices(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    rates = financing.read_rates(sample=sample)
    market = pnl.prepare_market(
        prices,
        {},
        rates,
        pnl.OrderCosts(models=models),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=sample,
    )
    state = windows.read_auction_state(sample=sample)
    morning = marks.read_futures_marks(sample=sample, morning=True)
    moves = marks.morning_moves(morning, sessions)
    universe = curve.survey_universe(
        prices, state, moves, holidays, sample=sample, exclude_on_the_run=False
    )
    excluded = curve.excluded_issues(state, list(sessions))
    keys = pd.MultiIndex.from_arrays([universe["date"], universe["cusip"]])
    rows = universe.loc[~universe["stale"].astype(bool) & ~keys.isin(excluded)].copy()
    rows["date"] = pd.DatetimeIndex(rows["date"]).date
    n = full_years(
        rows["settle"].to_numpy(dtype="datetime64[D]"),
        rows["maturity"].to_numpy(dtype="datetime64[D]"),
    )
    rows = rows.assign(n_full=n, threshold=threshold(n)).reset_index(drop=True)
    auctions = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip",
            "auction_date",
            "issue_date",
            "maturity",
            "coupon_pct",
            "high_yield_pct",
            "security_type",
            "cash_management_bill",
        ],
        filters=[("auction_date", "<=", pd.Timestamp(hi))],
    )
    auctions = auctions.loc[
        auctions["security_type"].isin(("note", "bond")) & ~auctions["cash_management_bill"]
    ]
    securities, dauc = dated.read_delivery_state(sample=sample)
    basis_rows = events.known_survey(dated.read_survey_basis(sample=sample))
    ctds = {
        pd.Timestamp(d).date(): frozenset(g["ctd_cusip"].dropna().astype(str))
        for d, g in basis_rows.groupby("session_date")
    }
    with tempfile.TemporaryDirectory() as temp:
        lending = financing.read_seclending(sample=sample, scratch=Path(temp))
    fees = financing.soma_charges(lending, market.financing.nights, cutoff_hour=13)[5]
    last = {
        "fedinvest": check_sealed(pd.DatetimeIndex(prices["date"]).date, "fedinvest"),
        "rates": check_sealed(pd.DatetimeIndex(rates["date"]).date, "rates"),
        "auctions": check_sealed(pd.DatetimeIndex(auctions["auction_date"]).date, "auctions"),
        "basis_survey": check_sealed(pd.DatetimeIndex(basis_rows["session_date"]).date, "basis"),
        "soma_lending": check_sealed(pd.DatetimeIndex(lending["operation_date"]).date, "soma"),
        "futures_1130": check_sealed([d for f in morning.values() for d in f.index], "futures"),
        "securities_issue": check_sealed(pd.DatetimeIndex(securities["issue_date"]).date, "master"),
    }
    return CashCtx(
        sample=sample,
        market=market,
        rows=rows,
        by_day=dict(iter(rows.groupby("date", sort=False))),
        auctions=auctions,
        securities=securities,
        delivery_auctions=dauc,
        ctds=ctds,
        fees=fees,
        last_read={k: str(v) for k, v in last.items()},
    )


# ---------------------------------------------------------------------------------------------
# Cash lane: brackets, events
# ---------------------------------------------------------------------------------------------


def nearest_bracket(pool: pd.DataFrame, target_years: float) -> tuple[str, str] | None:
    """Nearest strictly shorter and strictly longer remaining maturity in ``pool`` (ties: CUSIP)."""
    lower = pool.loc[pool["maturity_years"].lt(target_years)].sort_values(
        ["maturity_years", "cusip"], ascending=[False, True]
    )
    higher = pool.loc[pool["maturity_years"].gt(target_years)].sort_values(
        ["maturity_years", "cusip"]
    )
    if lower.empty or higher.empty:
        return None
    return str(lower["cusip"].iloc[0]), str(higher["cusip"].iloc[0])


def side_of(px: FloatArray, thr: FloatArray) -> FloatArray:
    """+1 above the threshold (de minimis), -1 at or below it (ruling 15)."""
    return np.where(np.asarray(px) > np.asarray(thr), 1.0, -1.0)


def crossing_events(side: pd.DataFrame, lookback: int = DEMIN_LOOKBACK) -> pd.DataFrame:
    """Events from a sessions x CUSIP side panel (NaN = no eligible row; ruling 17).

    A cell is an event when it is finite and each of the previous ``lookback`` cells of the same
    column is finite and of the opposite sign. Returns rows (pos, cusip, side).
    """
    prev = side.shift(1).rolling(lookback, min_periods=lookback).sum()
    hit = side.notna() & prev.eq(-lookback * side)
    stacked = hit.to_numpy().nonzero()
    pos, col = stacked
    cols = side.columns.to_numpy()
    return pd.DataFrame(
        {
            "pos": pos.astype(np.int64),
            "cusip": cols[col].astype(str),
            "side": side.to_numpy()[pos, col],
        }
    )


def straddle_events(
    side_a: FloatArray, side_b: FloatArray, lookback: int = DEMIN_LOOKBACK
) -> IntArray:
    """Positions where a twin pair starts to straddle (ruling 20).

    Both sides must be finite at the position and on each of the previous ``lookback`` positions,
    with equal sides on all of those and unequal sides at the position.
    """
    a = np.asarray(side_a, dtype=float)
    b = np.asarray(side_b, dtype=float)
    both = np.isfinite(a) & np.isfinite(b)
    strad = both & (a != b)
    calm = both & (a == b)
    out = [i for i in range(lookback, a.size) if strad[i] and calm[i - lookback : i].all()]
    return np.asarray(out, dtype=np.int64)


def due_of(sessions: Sequence[date], pos: int, hold: int) -> date | None:
    """Session ``hold`` survey sessions after ``pos``, or None past the window."""
    return sessions[pos + hold] if pos + hold < len(sessions) else None


@dataclass(slots=True)
class Slate:
    """Entries of one arm and the reasons events were dropped."""

    entries: list[pnl.Entry] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    flags: Counter[str] = field(default_factory=Counter)


def demin_slates(ctx: CashCtx) -> dict[str, Slate]:
    """DEMIN-1 H1, S1 and S2 entries of one window (rulings 14-20)."""
    sessions = ctx.market.sessions
    full = frozenset(ctx.market.full_sessions)
    oid_from, oid_missing = oid_dates(ctx.auctions, sessions[-1])
    bad_from = ctx.rows["cusip"].map(oid_from)
    oid_row = bad_from.notna() & (pd.DatetimeIndex(ctx.rows["date"]) >= pd.DatetimeIndex(bad_from))
    rows = ctx.rows.loc[ctx.rows["n_full"].ge(MIN_FULL_YEARS) & ~oid_row].assign(
        side=lambda f: side_of(f["buy_px"].to_numpy(), f["threshold"].to_numpy())
    )
    side = rows.pivot_table(index="date", columns="cusip", values="side", aggfunc="first")
    side = side.reindex(list(sessions))
    nfull = rows.pivot_table(index="date", columns="cusip", values="n_full", aggfunc="first")
    nfull = nfull.reindex(index=list(sessions), columns=side.columns)
    by_day = dict(iter(rows.groupby("date", sort=False)))
    out = {"H1": Slate(), "S1": Slate(), "S2": Slate()}
    out["H1"].flags["oid_excluded_cusips"] = len(oid_from)
    out["H1"].flags["auctions_without_high_yield"] = oid_missing
    ev = crossing_events(side)
    for r in ev.itertuples(index=False):
        p, c, s = int(r.pos), str(r.cusip), float(r.side)
        day = sessions[p]
        step = nfull.iloc[p][c] != nfull.iloc[p - 1][c]
        out["H1"].flags["events"] += 1
        out["H1"].flags["events_at_anniversary_step"] += int(bool(step))
        out["H1"].flags["up" if s > 0 else "down"] += 1
        if day not in full:
            out["H1"].skipped["entry on an early close"] += 1
            continue
        due = due_of(sessions, p, DEMIN_HOLD)
        if due is None:
            out["H1"].skipped["exit after the window"] += 1
            continue
        g = by_day[day]
        main = g.loc[g["cusip"].eq(c)].iloc[0]
        gap = g["buy_px"] - g["threshold"]
        pool = g.loc[
            ~g["cusip"].eq(c) & (gap.ge(HEDGE_GAP_PTS) if s < 0 else gap.le(-HEDGE_GAP_PTS))
        ]
        br = nearest_bracket(pool, float(main["maturity_years"]))
        if br is None:
            out["H1"].skipped["no bracket"] += 1
            continue
        e = pnl.Entry(
            cusip=c,
            entry_day=day,
            due=due,
            root=str(main["root"]),
            style="cash_bracket_strict",
            side=int(s),
            fair=pnl.FairHedge(nearest=br[0], shorter=br[0], longer=br[1]),
        )
        out["H1"].entries.append(e)
        if s > 0:
            out["S1"].entries.append(e)
    # S2: same-maturity twins
    mat = rows.groupby("cusip")["maturity"].first()
    for _, group in mat.groupby(mat):
        names = sorted(group.index.astype(str))
        for a, b in combinations(names, 2):
            sa = side[a].to_numpy(dtype=float)
            sb = side[b].to_numpy(dtype=float)
            for p in straddle_events(sa, sb):
                day = sessions[int(p)]
                out["S2"].flags["events"] += 1
                if day not in full:
                    out["S2"].skipped["entry on an early close"] += 1
                    continue
                due = due_of(sessions, int(p), TWIN_HOLD)
                if due is None:
                    out["S2"].skipped["exit after the window"] += 1
                    continue
                below, above = (a, b) if sa[p] < 0 else (b, a)
                g = by_day[day]
                root = str(g.loc[g["cusip"].eq(below), "root"].iloc[0])
                out["S2"].entries.append(
                    pnl.Entry(
                        cusip=below,
                        entry_day=day,
                        due=due,
                        root=root,
                        style="cash_single",
                        side=1,
                        fair=pnl.FairHedge(nearest=above),
                    )
                )
    return out


def admitted_roots(security_type: str, term_years: float) -> tuple[str, ...]:
    """Roots whose type and original-term rule admits an issue (ruling 24)."""
    if security_type == "bond":
        return BOND_ROOTS
    if security_type != "note" or not math.isfinite(term_years):
        return ()
    months = term_years * 12
    return tuple(r for r, cap in NOTE_CAP_MONTHS.items() if months <= cap + 1e-6)


def never_deliverable(
    security_type: str, term_years: float, maturity: date, next_month: date
) -> bool:
    """True when the issue matures before next month + minimum term of every admitting root."""
    for r in admitted_roots(security_type, term_years):
        floor_day = (pd.Timestamp(next_month) + pd.DateOffset(months=MIN_MONTHS[r])).date()
        if maturity >= floor_day:
            return False
    return True


def add_months(d: date, k: int) -> date:
    """First-of-month date ``k`` months after ``d``."""
    y, m = divmod(d.year * 12 + d.month - 1 + k, 12)
    return date(y, m + 1, 1)


def baskets(ctx: CashCtx, entry: date, month: date) -> tuple[set[str], set[str]]:
    """Front (``month``) and next (``month`` + 3) CME baskets of the six roots (ruling 23)."""
    known = ctx.securities.loc[ctx.securities["issue_date"].le(pd.Timestamp(entry))]
    ka = ctx.delivery_auctions.loc[
        ctx.delivery_auctions["announcement_date"].lt(pd.Timestamp(entry))
    ]
    nxt = add_months(month, 3)
    front: set[str] = set()
    nextb: set[str] = set()
    for r in DLV_ROOTS:
        f = basis.deliverable_basket(r, month, known, ka)
        f = f.loc[f["eligible_from"].le(pd.Timestamp(basis.last_delivery_date(r, month)))]
        front |= set(f["cusip"].astype(str))
        nextb |= set(basis.deliverable_basket(r, nxt, known, ka)["cusip"].astype(str))
    return front, nextb


def dlv_slates(ctx: CashCtx) -> tuple[dict[str, Slate], list[dict[str, Any]]]:
    """DLVSTAT-1 H1, S1 and S2 entries of one window (rulings 21-25)."""
    sessions = ctx.market.sessions
    full = frozenset(ctx.market.full_sessions)
    lo, hi = windows.resolve_range(ctx.sample)
    master = ctx.securities.drop_duplicates("cusip").set_index("cusip")
    out = {"H1": Slate(), "S1": Slate(), "S2": Slate()}
    dates_info: list[dict[str, Any]] = []
    months = [date(y, m, 1) for y in range(lo.year, hi.year + 2) for m in (3, 6, 9, 12)]
    for month in months:
        fnd = first_notice_day(month.year, month.month)
        if not lo <= fnd <= hi:
            continue
        i = bisect_left(sessions, fnd)
        if i >= len(sessions) or sessions[i] != fnd or i - DLV_ENTRY_OFFSET < 0:
            for s in out.values():
                s.skipped["FND not a survey session or entry before window"] += 1
            continue
        entry, due = sessions[i - DLV_ENTRY_OFFSET], sessions[i - 1]
        if entry not in full:
            for s in out.values():
                s.skipped["entry on an early close"] += 1
            continue
        front, nextb = baskets(ctx, entry, month)
        notes = set(master.index[master["security_type"].eq("note")].astype(str))
        ctd = ctx.ctds.get(entry, frozenset())
        entrants = ((nextb - front) & notes) - ctd
        leavers = ((front - nextb) & notes) - ctd
        g = ctx.by_day.get(entry)
        if g is None:
            continue
        nxt = add_months(month, 3)
        terms = master.reindex(g["cusip"].astype(str))
        nd = np.array(
            [
                isinstance(kind, str)
                and never_deliverable(kind, float(years), pd.Timestamp(mat).date(), nxt)
                for kind, years, mat in zip(
                    terms["security_type"], terms["term_years"], terms["maturity"], strict=True
                )
            ],
            dtype=bool,
        )
        pool = g.loc[nd & ~g["cusip"].isin(ctd | entrants | leavers)]
        quoted = set(g["cusip"].astype(str))
        info = {
            "month": month.isoformat(),
            "entrants_master": len((nextb - front) & notes),
            "entrants_after_ctd": len(entrants),
            "entrants_quoted": len(entrants & quoted),
            "leavers_after_ctd": len(leavers),
            "leavers_quoted": len(leavers & quoted),
            "never_deliverable_pool": len(pool),
        }
        dates_info.append(info)
        for arm, names, side in (("H1", entrants, 1), ("S2", leavers, -1)):
            for c in sorted(names & quoted):
                main = g.loc[g["cusip"].eq(c)].iloc[0]
                br = nearest_bracket(pool.loc[~pool["cusip"].eq(c)], float(main["maturity_years"]))
                if br is None:
                    out[arm].skipped["no never-deliverable bracket"] += 1
                    continue
                out[arm].entries.append(
                    pnl.Entry(
                        cusip=c,
                        entry_day=entry,
                        due=due,
                        root=str(main["root"]),
                        style="cash_bracket_strict",
                        side=side,
                        fair=pnl.FairHedge(nearest=br[0], shorter=br[0], longer=br[1]),
                    )
                )
        for c in sorted(entrants & quoted):
            main = g.loc[g["cusip"].eq(c)].iloc[0]
            twins = pool.loc[pool["maturity"].eq(main["maturity"]) & ~pool["cusip"].eq(c)]
            if twins.empty:
                out["S1"].skipped["no never-deliverable twin"] += 1
                continue
            pick = twins.assign(
                dd=(twins["mod_duration"] - float(main["mod_duration"])).abs()
            ).sort_values(["dd", "cusip"])
            out["S1"].entries.append(
                pnl.Entry(
                    cusip=c,
                    entry_day=entry,
                    due=due,
                    root=str(main["root"]),
                    style="cash_single",
                    side=1,
                    fair=pnl.FairHedge(nearest=str(pick["cusip"].iloc[0])),
                )
            )
    return out, dates_info


# ---------------------------------------------------------------------------------------------
# Cash lane: pricing and statistics
# ---------------------------------------------------------------------------------------------


def price_plan(market: pnl.Market, entries: Sequence[pnl.Entry]) -> cards.Plan:
    """Price each entry with the library engine, counting every refusal by reason."""
    orders: list[cards.PricedTrade] = []
    skipped: Counter[str] = Counter()
    for e in entries:
        try:
            trade = pnl.prepare_trade(market, e)
            charges = pnl.trade_costs(market, trade, pnl.trade_sessions(market, trade))
        except (pnl.UnpricedTradeError, pnl.SizeOutsideFitError) as exc:
            skipped[str(exc)] += 1
            continue
        orders.append(cards.PricedTrade(trade=trade, charges=charges))
    return cards.Plan(orders=tuple(orders), skipped=dict(skipped))


def sim_arm(market: pnl.Market, sim: cards.Simulation) -> Arm:
    """Arm view of a library simulation (daily over every survey session of the window)."""
    t = sim.trades
    idx = pd.DatetimeIndex(list(market.sessions))
    d = sim.daily.copy()
    d.index = idx
    return Arm(
        entry=pd.Series(pd.DatetimeIndex(t["entry"]) if len(t) else pd.DatetimeIndex([])),
        side=t["side"].to_numpy(dtype=float) if len(t) else np.zeros(0),
        gross=t["gross_bp"].to_numpy(dtype=float) if len(t) else np.zeros(0),
        cost=t["cost_bp"].to_numpy(dtype=float) if len(t) else np.zeros(0),
        net=t["net_bp"].to_numpy(dtype=float) if len(t) else np.zeros(0),
        daily=d["net_bp"].astype(float),
        daily_gross=d["gross_bp"].astype(float),
        daily_cost=d["cost_bp"].astype(float),
    )


def cash_arm(ctx: CashCtx, slate: Slate, eom: pd.Series) -> tuple[dict[str, Any], pd.Series]:
    """Every aggregate of one cash arm in one window, and its daily net series (GC headline)."""
    market = ctx.market
    plan = price_plan(market, slate.entries)
    sim = cards.simulate(market, plan, pnl.GC)
    arm = sim_arm(market, sim)
    soma = cards.simulate(market, plan, pnl.Carry(soma=ctx.fees))
    delayed = cards.simulate(market, cards.delayed_plan(market, plan), pnl.GC)
    t = sim.trades
    extra: dict[str, Any] = {
        "engine_stress_net_bp_per_trade": (
            float(t["stress_net_bp"].mean()) if len(t) else float("nan")
        ),
        "soma_net_bp_per_trade": (
            float(soma.trades["net_bp"].mean()) if len(soma.trades) else float("nan")
        ),
        "soma_daily_net_floored_t": floored_t(soma.daily["net_bp"].to_numpy(dtype=float)),
        "delay_trades": len(delayed.trades),
        "delay_net_bp_per_trade": (
            float(delayed.trades["net_bp"].mean()) if len(delayed.trades) else float("nan")
        ),
        "forced_exits": int(t["forced"].sum()) if len(t) else 0,
    }
    arm = Arm(
        entry=arm.entry,
        side=arm.side,
        gross=arm.gross,
        cost=arm.cost,
        net=arm.net,
        daily=arm.daily,
        daily_gross=arm.daily_gross,
        daily_cost=arm.daily_cost,
        extra=extra,
    )
    st = arm_stats(arm, eom)
    st["entries_planned"] = len(slate.entries)
    st["skipped_before_pricing"] = dict(slate.skipped)
    st["skipped_by_engine"] = dict(plan.skipped)
    st["flags"] = dict(slate.flags)
    return st, arm.daily


def cash_l0(dev: Mapping[str, Any]) -> dict[str, Any]:
    """Batch 18 section 5 development gates (ruling 28)."""
    t = dev["daily_net_floored_t"]
    yr = dev["daily_net_sum_by_year"]
    pos_years = sum(1 for y in ("2018", "2019", "2020") if (yr.get(y) or -1) > 0)
    share = dev["max_year_share_of_net"]
    rules = {
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "power_t_ge_2_45": t is not None and t >= POWER_T,
        "sign_2_of_3_years_and_share_le_60pct": pos_years >= 2
        and share is not None
        and share <= YEAR_SHARE_CAP,
        "gross_ge_3x_round_trip": (dev["gross_over_round_trip"] or -99) >= GROSS_MULTIPLE,
        "delay_net_gt_0": (dev.get("delay_net_bp_per_trade") or -1) > 0,
    }
    return {"rules": rules, "positive_years": pos_years, "pass": all(rules.values())}


def run_cash(eom_zn: pd.Series) -> tuple[dict[str, Any], dict[str, Any]]:
    """Screen DEMIN-1 and DLVSTAT-1 on the three cash windows."""
    models = desk_cost.load()
    eom = eom_zn.copy()
    names = {
        "DEMIN-1": {"H1": "DEMIN-1/H1/cross10", "S1": "DEMIN-1/S1/up10", "S2": "DEMIN-1/S2/twin20"},
        "DLVSTAT-1": {
            "H1": "DLVSTAT-1/H1/entrants",
            "S1": "DLVSTAT-1/S1/twin",
            "S2": "DLVSTAT-1/S2/leavers",
        },
    }
    res: dict[str, Any] = {
        c: {"arms": {a: {"candidate_id": cid, "windows": {}} for a, cid in m.items()}}
        for c, m in names.items()
    }
    dailies: dict[tuple[str, str], list[pd.Series]] = {}
    meta: dict[str, Any] = {"last_read": {}, "dlvstat_dates": {}}
    for sample in CASH_SAMPLES:
        ctx = load_cash(sample, models)
        meta["last_read"][sample] = ctx.last_read
        idx = pd.DatetimeIndex(list(ctx.market.sessions))
        eom_w = eom.reindex(idx).fillna(0.0)
        dem = demin_slates(ctx)
        dlv, info = dlv_slates(ctx)
        meta["dlvstat_dates"][sample] = info
        for card, slates in (("DEMIN-1", dem), ("DLVSTAT-1", dlv)):
            for arm, slate in slates.items():
                st, daily = cash_arm(ctx, slate, eom_w)
                res[card]["arms"][arm]["windows"][sample] = st
                dailies.setdefault((card, arm), []).append(daily)
                print(f"{card} {arm} {sample}: {st['trades']} trades", file=sys.stderr)
    for card, m in names.items():
        ps: dict[str, float] = {}
        for arm in m:
            entry = res[card]["arms"][arm]
            w = entry["windows"]
            entry["l0_dev"] = cash_l0(w["development"])
            dv = pd.concat(dailies[(card, arm)][:2])
            entry["admission"] = admission(
                w["development"],
                w["validation"],
                w["recent"],
                corr(dv.to_numpy(), eom.reindex(dv.index).fillna(0.0).to_numpy()),
            )
            if arm != "H1":
                ps[arm] = p_two(w["development"]["daily_net_floored_t"] or math.nan)
        res[card]["holm_secondaries_development"] = {k: fin(v) for k, v in holm(ps).items()}
    return res, meta


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


TRIAL_METRICS: Final = (
    ("trades", "trades", "count"),
    ("event_dates", "event_dates", "count"),
    ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
    ("net_bp_per_trade", "net_bp_per_trade", "bp"),
    ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
    ("event_t", "event_t", "t"),
    ("daily_net_floored_t", "daily_net_floored_t", "t"),
    ("daily_gross_floored_t", "gross_daily_floored_t", "t"),
    ("net_2x_cost_bp_per_trade", "net_2x_cost_bp_per_trade", "bp"),
    ("tick_stress_net_bp_per_trade", "tick_stress_net_bp_per_trade", "bp"),
    ("soma_net_bp_per_trade", "soma_net_bp_per_trade", "bp"),
    ("delay_net_bp_per_trade", "delay_net_bp_per_trade", "bp"),
    ("top5_trade_share_of_net", "top5_share", "ratio"),
    ("corr_eom1_proxy", "corr_eom1_proxy", "corr"),
)


def _row(
    cid: str, sample: str, metric: str, value: float, unit: str, n: int, code: str, note: str
) -> dict[str, Any]:
    return {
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


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only; no nulls)."""
    rows: list[dict[str, Any]] = []
    for card, cres in res["cards"].items():
        for arm, entry in cres["arms"].items():
            cid = entry["candidate_id"]
            if len(cid.split("/")) != 3:
                msg = f"bad candidate id {cid}"
                raise ValueError(msg)
            note = f"{NOTE}; {card} {arm}"
            for w, st in entry["windows"].items():
                n = int(st["trades"])
                for key, metric, unit in TRIAL_METRICS:
                    v = st.get(key)
                    if v is None or not math.isfinite(float(v)):
                        continue
                    nn = int(st["sessions"]) if metric == "corr_eom1_proxy" else n
                    rows.append(_row(cid, w, metric, v, unit, nn, code, note))
            w = entry["windows"]
            if "pass" in entry:
                rows.append(
                    _row(
                        cid,
                        "validation",
                        "batch34_pass",
                        float(entry["pass"]),
                        "pass",
                        int(w["validation"]["trades"]),
                        code,
                        json.dumps(entry["pass_rule"]),
                    )
                )
            if "l0_dev" in entry:
                rows.append(
                    _row(
                        cid,
                        "development",
                        "l0_pass",
                        float(entry["l0_dev"]["pass"]),
                        "pass",
                        int(w["development"]["trades"]),
                        code,
                        json.dumps(entry["l0_dev"]["rules"]),
                    )
                )
            if "admission" in entry:
                rows.append(
                    _row(
                        cid,
                        "validation",
                        "book_candidate",
                        float(entry["admission"]["book_candidate"]),
                        "pass",
                        int(w["validation"]["trades"]),
                        code,
                        json.dumps(entry["admission"]["rules"]),
                    )
                )
                rows.append(
                    _row(
                        cid,
                        "recent",
                        "recent_net_gt_0",
                        float(entry["admission"]["rules"]["recent_net_gt_0"]),
                        "pass",
                        int(w["recent"]["trades"]),
                        code,
                        "batch 31 recent rule",
                    )
                )
    return rows


def main() -> None:
    """Run the screen and write results.json and trials.jsonl."""
    script = Path(__file__).resolve()
    code = hashlib.sha256(script.read_bytes()).hexdigest()
    results: dict[str, Any] = {"run_id": RUN_ID, "cost_id": COST_ID, "cards": {}}
    card, eom, last = setmom(results)
    results["cards"]["SETMOM-1"] = card
    cash_res, meta = run_cash(eom)
    results["cards"].update(cash_res)
    results["latest_date_read"] = {
        **{k: str(v) for k, v in last.items()},
        **{f"cash_{s}": v for s, v in meta["last_read"].items()},
    }
    results["dlvstat_dates"] = meta["dlvstat_dates"]
    results["code_sha256"] = code
    (OUT / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    rows = trial_rows(results, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} trial rows", file=sys.stderr)


if __name__ == "__main__":
    main()
