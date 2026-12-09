# ruff: noqa: PLR0915
"""L0 batch 41 screen B2 (Claude, ``claude-r1-20261209``): SEMI-1 and ZQZT-1.

Binding text: ``research/signals/L0/batch_2026-12-09_b41_closure.md`` (common rules of batch 31)
and the cards Rank 11 (SEMI-1) and Rank 12 (ZQZT-1) of
``research/ideas/gap_scan_2026-12-07/GAP_SCAN.md``. Numbered rulings are in ``REPORT.md``, written
before any return was computed. Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b41b2/run_b41b2.py

Reads ZN and UB 1-second bars, the ZT front 1-minute panel and ZQ 1-minute bars, partitions
``year <= 2024`` only and rows with sessions before 2025-01-01. Writes ``results.json`` and
``trials.jsonl`` next to this file: aggregates only (no price level, no ledger, no cost parameter).
"""

import calendar as pycal
import hashlib
import json
import math
import sys
from collections import deque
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
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1"
K_DV01: Final = 3.0
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
EPOCH: Final = date(1970, 1, 1)
SEC_NS: Final = 1_000_000_000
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
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "UB": 22.0, "ZT": 1.9}
POINT_USD: Final[dict[str, float]] = {"ZN": 1000.0, "UB": 1000.0, "ZT": 2000.0}
TICK: Final[dict[str, float]] = {"ZN": 1 / 64, "UB": 1 / 32}
ZT_TICK_OLD: Final = 1 / 128
ZT_TICK_NEW: Final = 1 / 256
ZT_TICK_SWITCH: Final = date(2019, 1, 14)
FEE_USD_SIDE: Final = 1.25
DQ_DAYS: Final = frozenset(
    date.fromisoformat(x) for x in ("2014-10-03", "2020-02-27", "2020-02-28", "2020-06-30")
)
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5

# SEMI-1 (rulings 10-16)
LOOK_S: Final = 900
HOLD_S: Final = 900
PREAVG_K: Final = 5
H_MEAN_S: Final = 300.0
H_VAR_S: Final = 5.0 * H_MEAN_S
HAC_LAGS: Final = 10
T_DB_MIN: Final = 4.0
RS_MIN: Final = 0.5
VOL_MULT: Final = 2.5
VOL_HIST: Final = 20
PRE_S: Final = PREAVG_K + 1  # grid seconds before the first look-back second
FIRST_DEC_SEC: Final = 9 * 3600
LAST_DEC_SEC: Final = 14 * 3600 + 30 * 60
N_DEC: Final = (LAST_DEC_SEC - FIRST_DEC_SEC) // 60 + 1
GRID_START_SEC: Final = FIRST_DEC_SEC - LOOK_S - PRE_S
GRID_LEN: Final = (LAST_DEC_SEC + HOLD_S) - GRID_START_SEC
SPAN_BEFORE_S: Final = 300
SPAN_AFTER_S: Final = 900
DAILY_CLOCKS: Final = (8 * 3600 + 30 * 60, 10 * 3600)
MINUTES_SEC: Final = 14 * 3600
EARLY_TAPE_END_SEC: Final = 15 * 3600

# ZQZT-1 (rulings 17-22)
EVENT_NAMES: Final = ("Consumer Price Index", "Employment Situation (NFP)")
BETA_N: Final = 24
LATE_MEETING_DAYS: Final = 7
ZQ_USD_PER_POINT: Final = 4167.0
ZQ_DV01_USD: Final = ZQ_USD_PER_POINT * 0.01
ZQ_FEE_RT: Final = 2.50
ZQ_STRESS_TICKS: Final = 1.5
MONTH_CODES: Final = "FGHJKMNQUVXZ"


def hms(h: int, m: int, s: int = 0) -> int:
    """Seconds after New York midnight."""
    return h * 3600 + m * 60 + s


ZQZT_CLOCKS: Final[dict[str, int]] = {
    "0829": hms(8, 29),
    "0832": hms(8, 32),
    "0833": hms(8, 33),
    "0900": hms(9, 0),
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
    """UTC ns of New York wall time ``sec_of_day`` on each epoch day in ``days``."""
    base = pd.DatetimeIndex(np.asarray(days, dtype="int64").astype("datetime64[D]"))
    local = (base + pd.Timedelta(seconds=sec_of_day)).tz_localize(NY)
    return np.asarray(local.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def check_sealed(days: Iterable[int]) -> None:
    """Fail closed if any epoch day is on or after 2025-01-01."""
    arr = np.asarray(list(days), dtype=np.int64)
    if arr.size and int(arr.max()) >= eday(SEAL):
        msg = f"a session on or after {SEAL} was loaded"
        raise SealError(msg)


@dataclass(slots=True)
class SealLog:
    """Latest session epoch day loaded per source (ruling 1)."""

    max_day: dict[str, int] = field(default_factory=dict)

    def note(self, source: str, days: npt.ArrayLike) -> None:
        """Record the days of one read and fail closed on a sealed day."""
        arr = np.asarray(days, dtype=np.int64)
        if not arr.size:
            return
        check_sealed(arr)
        self.max_day[source] = max(self.max_day.get(source, -1), int(arr.max()))

    def overall(self) -> date:
        """Latest session date over every source."""
        return from_eday(max(self.max_day.values()))


SEAL_LOG: Final = SealLog()


# ---------------------------------------------------------------------------------------------
# Loading (sealed)
# ---------------------------------------------------------------------------------------------


def _session_filter(year: int, days: Iterable[date] | None = None) -> pc.Expression:
    """Session-date filter for one year, never reaching 2025."""
    if year >= SEAL.year:
        msg = f"partition year={year} is sealed"
        raise SealError(msg)
    lo = date(year, 1, 1)
    hi = min(date(year, 12, 31), SEAL - timedelta(days=1))
    flt = (pc.field("session_date") >= pa.scalar(lo, pa.date32())) & (
        pc.field("session_date") <= pa.scalar(hi, pa.date32())
    )
    if days is not None:
        keep = [d for d in days if lo <= d <= hi]
        flt &= pc.field("session_date").isin(pa.array(keep, pa.date32()))
    return flt


def read_bars(
    path: Path,
    year: int,
    source: str,
    *,
    ts_col: str = "ts_event",
    days: Iterable[date] | None = None,
    symbols: Sequence[str] | None = None,
) -> pd.DataFrame:
    """Bars of one partition with sessions in ``year`` before the seal and volume > 0.

    Returns columns ``ts`` (int64 UTC ns of the bar start), ``iid``, ``symbol``, ``close``,
    ``volume`` and ``day`` (session epoch day).
    """
    if not path.is_dir():
        msg = f"missing partition {path.name} for {source}"
        raise FileNotFoundError(msg)
    flt = _session_filter(year, days)
    if symbols is not None:
        flt &= pc.field("symbol").isin(pa.array(list(symbols), pa.string()))
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=[ts_col, "instrument_id", "symbol", "close", "volume", "session_date"], filter=flt
    )
    out = pd.DataFrame(
        {
            "ts": pc.cast(tbl[ts_col], pa.int64()).to_numpy(),
            "iid": pc.cast(tbl["instrument_id"], pa.int64()).to_numpy(),
            "symbol": tbl["symbol"].to_pandas(),
            "close": tbl["close"].to_numpy(),
            "volume": pc.cast(tbl["volume"], pa.int64()).to_numpy(),
            "day": pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()).to_numpy(),
        }
    )
    SEAL_LOG.note(source, out["day"].to_numpy())
    out = out.loc[out["volume"] > 0]
    return out.sort_values("ts", kind="stable").reset_index(drop=True)


def load_rolls(root: str) -> pd.DataFrame:
    """Front and second instrument ids by session epoch day (sessions before the seal only)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"] == root]
    day = r["session_date"].to_numpy().astype("datetime64[D]").astype(np.int64)
    out = pd.DataFrame(
        {
            "front": r["front_id"].to_numpy(dtype=float),
            "second": r["second_id"].to_numpy(dtype=float),
        },
        index=pd.Index(day, name="day"),
    )
    return out.loc[out.index < eday(SEAL)]


def last_before(ts: IntArray, close: FloatArray, lo: int, hi: int, t_ns: int) -> float:
    """Close of the last bar in ``ts[lo:hi]`` that starts strictly before ``t_ns`` (NaN if none)."""
    k = int(np.searchsorted(ts[lo:hi], t_ns, side="left")) - 1
    return float(close[lo + k]) if k >= 0 else float("nan")


# ---------------------------------------------------------------------------------------------
# Calendars and exclusions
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


def federal_holidays(lo: date, hi: date) -> frozenset[date]:
    """US federal holidays (observed) between ``lo`` and ``hi``."""
    return frozenset(d.date() for d in USFederalHolidayCalendar().holidays(lo, hi))


def _bday_before(d: date, hol: frozenset[date]) -> date:
    cur = d - timedelta(days=1)
    while cur.weekday() >= 5 or cur in hol:
        cur -= timedelta(days=1)
    return cur


def sifma_early_closes(year: int) -> frozenset[date]:
    """SIFMA 14:00 early-close days of one year (ruling 15)."""
    hol = federal_holidays(date(year - 1, 12, 1), date(year + 1, 1, 31))
    out = {good_friday(year) - timedelta(days=1)}
    memorial = max(date(year, 5, d) for d in range(25, 32) if date(year, 5, d).weekday() == 0)
    out.add(memorial - timedelta(days=3))
    out.add(_bday_before(date(year, 7, 4), hol))
    thanks = [date(year, 11, d) for d in range(1, 31) if date(year, 11, d).weekday() == 3][3]
    out.add(thanks + timedelta(days=1))
    out.add(_bday_before(date(year, 12, 25), hol))
    dec31 = date(year, 12, 31)
    while dec31.weekday() >= 5 or dec31 in hol:
        dec31 -= timedelta(days=1)
    out.add(dec31)
    return frozenset(out)


def parse_clock(text: str) -> int:
    """New York seconds of day of ``HH:MM`` or ``HH:MM AM/PM``."""
    t = text.strip()
    if t.endswith(("AM", "PM")):
        h, m = (int(x) for x in t[:-2].strip().split(":"))
        return hms(h % 12 + (12 if t.endswith("PM") else 0), m)
    h, m = (int(x) for x in t.split(":"))
    return hms(h, m)


def _cut(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """Rows dated before the seal (calendar files reach into 2026)."""
    d = pd.to_datetime(df[col]).dt.date
    return df.loc[d < SEAL]


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars cut at the seal (epoch days; New York seconds of day)."""

    fomc_sched: frozenset[int]
    fomc_unsched: frozenset[int]
    minutes: frozenset[int]
    auctions: Mapping[int, tuple[int, ...]]
    fomc_statements: tuple[date, ...]  # scheduled statement dates, ascending
    release_days: tuple[date, ...]  # ZQZT-1 events (CPI and payrolls)


def load_calendars() -> Calendars:
    """Read the calendars named by the cards (rows before 2025-01-01 only)."""
    cal_dir = REPO_ROOT / "configs" / "calendars"
    fomc = _cut(pd.read_csv(cal_dir / "fomc_events.csv"), "date")
    fd = pd.to_datetime(fomc["date"]).dt.date
    sched_mask = fomc["scheduled"].astype(int) == 1
    sched = tuple(sorted(fd[sched_mask]))
    unsched = frozenset(eday(d) for d in fd[~sched_mask])
    dates = _cut(pd.read_csv(cal_dir / "fomc_dates.csv"), "date")
    minutes = frozenset(
        eday(d)
        for d in pd.to_datetime(dates.loc[dates["kind"] == "minutes", "date"]).dt.date.tolist()
    )
    unsched |= frozenset(
        eday(d)
        for d in pd.to_datetime(
            dates.loc[dates["kind"] == "unscheduled_statement", "date"]
        ).dt.date.tolist()
    )
    auc = _cut(pd.read_csv(cal_dir / "treasury_auctions_notes_bonds.csv"), "auction_date")
    by_day: dict[int, list[int]] = {}
    for d, t in zip(
        pd.to_datetime(auc["auction_date"]).dt.date, auc["closing_time_comp"], strict=True
    ):
        if isinstance(t, str) and ":" in t:
            by_day.setdefault(eday(d), []).append(parse_clock(t))
    ev = _cut(pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv"), "date")
    ev = ev.loc[ev["name"].isin(EVENT_NAMES) & (ev["time_et"] == "08:30")]
    rel = tuple(sorted(set(pd.to_datetime(ev["date"]).dt.date.tolist())))
    return Calendars(
        fomc_sched=frozenset(eday(d) for d in sched),
        fomc_unsched=unsched,
        minutes=minutes,
        auctions={k: tuple(sorted(v)) for k, v in by_day.items()},
        fomc_statements=sched,
        release_days=rel,
    )


def session_excluded(day: int, cal: Calendars, tape_end_sec: int, hol: frozenset[date]) -> str:
    """Reason a whole session is excluded from SEMI-1 trading, or '' (rulings 4, 15)."""
    d = from_eday(day)
    if d in DQ_DAYS:
        return "data_quality"
    if day in cal.fomc_sched or day in cal.fomc_unsched:
        return "fomc"
    if d in hol:
        return "federal_holiday"
    if d in sifma_early_closes(d.year) or tape_end_sec < EARLY_TAPE_END_SEC:
        return "early_close"
    return ""


def decision_eligible(day: int, cal: Calendars) -> BoolArray:
    """Decisions of one session whose look-back and hold avoid every event span (ruling 15)."""
    t = FIRST_DEC_SEC + 60 * np.arange(N_DEC, dtype=np.int64)
    clocks = list(DAILY_CLOCKS) + list(cal.auctions.get(day, ()))
    if day in cal.minutes:
        clocks.append(MINUTES_SEC)
    ok = np.ones(N_DEC, dtype=bool)
    for e in clocks:
        a, b = e - SPAN_BEFORE_S, e + SPAN_AFTER_S
        ok &= ~((t - LOOK_S < b) & (t + HOLD_S > a))
    return ok


# ---------------------------------------------------------------------------------------------
# SEMI-1 features (pure)
# ---------------------------------------------------------------------------------------------


def parzen(x: FloatArray) -> FloatArray:
    """Parzen kernel on [0, 1]."""
    x = np.abs(np.asarray(x, dtype=float))
    return np.where(
        x <= 0.5, 1.0 - 6.0 * x**2 + 6.0 * x**3, np.where(x <= 1.0, 2.0 * (1.0 - x) ** 3, 0.0)
    )


_K = np.arange(LOOK_S, dtype=float)
W_MEAN: Final = np.exp(-(LOOK_S - 1 - _K) / H_MEAN_S)
W_VAR: Final = np.exp(-(LOOK_S - 1 - _K) / H_VAR_S)
PARZEN_W: Final = parzen(np.arange(1, HAC_LAGS + 1) / HAC_LAGS)


def drift_burst_t(rb: FloatArray) -> FloatArray:
    """Drift-burst t of each row of pre-averaged returns over one look-back (ruling 11).

    ``rb`` has shape (n, 900), oldest second first; returns NaN where the variance is not positive.
    """
    rb = np.atleast_2d(np.asarray(rb, dtype=float))
    mu = rb @ W_MEAN
    s = (rb**2) @ W_VAR
    for lag, pw in zip(range(1, HAC_LAGS + 1), PARZEN_W, strict=True):
        s += 2.0 * pw * ((rb[:, lag:] * rb[:, :-lag]) @ W_VAR[lag:])
    sigma2 = s / W_VAR.sum()
    with np.errstate(divide="ignore", invalid="ignore"):
        t = mu / np.sqrt(sigma2 * float(W_MEAN @ W_MEAN))
    return np.where(sigma2 > 0, t, np.nan)


def rs_asym(r: FloatArray) -> FloatArray:
    """Realized-semivariance asymmetry of each row of raw returns (ruling 12)."""
    r = np.atleast_2d(np.asarray(r, dtype=float))
    up = np.where(r > 0, r**2, 0.0).sum(axis=1)
    dn = np.where(r < 0, r**2, 0.0).sum(axis=1)
    tot = up + dn
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (up - dn) / tot
    return np.where(tot > 0, out, np.nan)


def grid_prices(ts: IntArray, close: FloatArray, g0_ns: int, n: int) -> FloatArray:
    """Price at the end of each grid second: close of the last bar starting at or before it."""
    t = g0_ns + SEC_NS * np.arange(n, dtype=np.int64)
    k = np.searchsorted(ts, t, side="right") - 1
    out = np.full(n, np.nan)
    ok = k >= 0
    out[ok] = close[k[ok]]
    return out


def grid_volume(ts: IntArray, vol: IntArray, g0_ns: int, n: int) -> FloatArray:
    """Volume per grid second (bars starting inside the second)."""
    rel = (ts - g0_ns) // SEC_NS
    m = (ts >= g0_ns) & (rel < n)
    out = np.zeros(n)
    np.add.at(out, rel[m].astype(np.int64), vol[m].astype(float))
    return out


def window_starts() -> IntArray:
    """Grid index of the first look-back second of each decision."""
    return PRE_S + 60 * np.arange(N_DEC, dtype=np.int64)


def semi_features(price: FloatArray, vol: FloatArray) -> dict[str, FloatArray]:
    """T_db, RS_asym and look-back volume per decision from one session grid (rulings 10-13).

    ``price`` and ``vol`` cover ``GRID_LEN`` seconds from ``GRID_START_SEC``. Only grid seconds
    before each decision enter its features; entry and exit prices are read separately.
    """
    y = np.log(price)
    r = np.full_like(y, np.nan)
    r[1:] = y[1:] - y[:-1]
    rb = np.full_like(y, np.nan)
    rb[PREAVG_K:] = (y[PREAVG_K:] - y[:-PREAVG_K]) / PREAVG_K
    st = window_starts()
    idx = st[:, None] + np.arange(LOOK_S)[None, :]
    rbw = rb[idx]
    rw = r[idx]
    bad = ~np.isfinite(rbw).all(axis=1) | ~np.isfinite(rw).all(axis=1)
    t_db = drift_burst_t(np.nan_to_num(rbw))
    rs = rs_asym(np.nan_to_num(rw))
    t_db[bad] = np.nan
    rs[bad] = np.nan
    cv = np.concatenate([[0.0], np.cumsum(vol)])
    v15 = cv[st + LOOK_S] - cv[st]
    return {"t_db": t_db, "rs": rs, "vol15": v15}


def select_triggers(
    t_db: FloatArray, rs: FloatArray, vol_ratio: FloatArray, eligible: BoolArray
) -> IntArray:
    """Decision indices that open a trade: thresholds, one position at a time (ruling 14)."""
    hit = (
        eligible
        & np.isfinite(t_db)
        & (np.abs(t_db) > T_DB_MIN)
        & np.isfinite(rs)
        & (np.abs(rs) > RS_MIN)
        & np.isfinite(vol_ratio)
        & (vol_ratio > VOL_MULT)
    )
    out: list[int] = []
    free_from = 0
    for j in np.flatnonzero(hit):
        if j >= free_from:
            out.append(int(j))
            free_from = int(j) + HOLD_S // 60
    return np.asarray(out, dtype=np.int64)


# ---------------------------------------------------------------------------------------------
# ZQZT-1 helpers (pure)
# ---------------------------------------------------------------------------------------------


def next_meeting(d: date, statements: Sequence[date]) -> date | None:
    """First scheduled statement date on or after ``d`` (ruling 19)."""
    k = int(np.searchsorted(np.asarray([eday(x) for x in statements]), eday(d), side="left"))
    return statements[k] if k < len(statements) else None


def zq_contract(meeting: date) -> tuple[int, int, float]:
    """(year, month, weight) of the ZQ contract that prices a meeting (ruling 19)."""
    n = pycal.monthrange(meeting.year, meeting.month)[1]
    rest = n - meeting.day
    if rest < LATE_MEETING_DAYS:
        y, m = (meeting.year + 1, 1) if meeting.month == 12 else (meeting.year, meeting.month + 1)
        return y, m, 1.0
    return meeting.year, meeting.month, n / rest


def zq_symbol(year: int, month: int) -> str:
    """Outright ZQ symbol with the one-digit year, e.g. ZQF2."""
    return f"ZQ{MONTH_CODES[month - 1]}{year % 10}"


def zq_tick(contract_year: int, contract_month: int, trade: date) -> float:
    """ZQ tick: 0.0025 in the contract's own (spot) month, 0.005 otherwise (ruling 22)."""
    return 0.0025 if (contract_year, contract_month) == (trade.year, trade.month) else 0.005


def zt_tick(d: date) -> float:
    """ZT minimum tick on a trade date (ruling 6)."""
    return ZT_TICK_NEW if d >= ZT_TICK_SWITCH else ZT_TICK_OLD


def yield_change_bp(p_from: float | FloatArray, p_to: float | FloatArray, dur: float) -> Any:
    """Yield change (bp) implied by a futures price move at fixed duration (ruling 5)."""
    return -(np.asarray(p_to) / np.asarray(p_from) - 1.0) * 1e4 / dur


def trailing_beta_resid(
    dzt: FloatArray, dzq: FloatArray, n: int = BETA_N
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Beta, residual and trailing median |e| per event from prior events only (ruling 20).

    Returns ``(beta, e, threshold)``; NaN where undefined.
    """
    dzt = np.asarray(dzt, dtype=float)
    dzq = np.asarray(dzq, dtype=float)
    m = dzt.size
    beta = np.full(m, np.nan)
    e = np.full(m, np.nan)
    thr = np.full(m, np.nan)
    both = np.isfinite(dzt) & np.isfinite(dzq)
    for i in range(m):
        prev = np.flatnonzero(both[:i])
        if prev.size < n:
            continue
        w = prev[-n:]
        sxx = float(dzq[w] @ dzq[w])
        if sxx <= 0:
            continue
        beta[i] = float(dzq[w] @ dzt[w]) / sxx
        if both[i]:
            e[i] = dzt[i] - beta[i] * dzq[i]
    for i in range(m):
        prev_e = np.flatnonzero(np.isfinite(e[:i]))
        if prev_e.size >= n:
            thr[i] = float(np.median(np.abs(e[prev_e[-n:]])))
    return beta, e, thr


# ---------------------------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------------------------


def load_order_costs() -> dict[str, float]:
    """desk-v1 per order at USD 3k DV01 for ZN, UB and ZT (ruling 6; never printed)."""
    table = desk_cost.load()
    return {r: table[r].order_cost_bp(K_DV01) for r in ("ZN", "UB", "ZT")}


def tick_stress_bp(root: str, px: FloatArray, tick: FloatArray | float) -> FloatArray:
    """One tick per side plus USD 1.25 per contract per side, round trip, bp (ruling 6)."""
    px = np.asarray(px, dtype=float)
    dur = DURATION[root]
    tick_bp = np.asarray(tick) / px * 1e4 / dur
    fee_bp = FEE_USD_SIDE / (px * POINT_USD[root] * dur * 1e-4)
    return 2.0 * (tick_bp + fee_bp)


def zq_leg_cost_bp(hedge_units: FloatArray, tick: FloatArray, ticks: float = 1.0) -> FloatArray:
    """ZQ round-trip cost (bp per USD 3k unit of the trade) of a hedge of ``hedge_units`` x 3k."""
    contracts = np.abs(np.asarray(hedge_units, dtype=float)) * K_DV01 * 1000.0 / ZQ_DV01_USD
    usd = contracts * (ticks * np.asarray(tick) * ZQ_USD_PER_POINT + ZQ_FEE_RT)
    return usd / (K_DV01 * 1000.0)


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    x = np.asarray(x, dtype=float)
    t = x.size
    xc = x - x.mean()
    s = float(xc @ xc) / t
    for k in range(1, min(lag, t - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(xc[k:] @ xc[:-k]) / t
    return math.sqrt(max(s, 0.0) / t)


def floored_t(x: FloatArray) -> float:
    """Mean over max(iid, NW10, NW21) standard error (ruling 7)."""
    x = np.asarray(x, dtype=float)
    if x.size < 3 or not np.any(x):
        return float("nan")
    se = max(float(np.std(x, ddof=1)) / math.sqrt(x.size), *(nw_se(x, k) for k in NW_LAGS))
    return float(x.mean() / se) if se > 0 else float("nan")


def p_two(t: float) -> float:
    """Two-sided normal p-value."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else float("nan")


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


def finite(x: float | None) -> float | None:
    """Rounded float, or None when missing or not finite."""
    if x is None:
        return None
    return round(float(x), 6) if math.isfinite(float(x)) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Per-trade outcomes of one arm (bp per USD 3k DV01)."""

    day: IntArray
    pos: FloatArray
    gross: FloatArray
    cost: FloatArray
    stress_cost: FloatArray

    @property
    def net(self) -> FloatArray:
        """Gross minus the desk cost."""
        return self.gross - self.cost

    @property
    def stress_net(self) -> FloatArray:
        """Gross minus the one-tick stress cost."""
        return self.gross - self.stress_cost

    def subset(self, mask: BoolArray) -> Trades:
        """Trades restricted to ``mask``."""
        return Trades(
            day=self.day[mask],
            pos=self.pos[mask],
            gross=self.gross[mask],
            cost=self.cost[mask],
            stress_cost=self.stress_cost[mask],
        )


def daily_series(day: IntArray, vals: FloatArray, cal: IntArray) -> FloatArray:
    """Values summed per calendar session, zero on sessions without a trade."""
    out = np.zeros(cal.size)
    if day.size:
        idx = np.searchsorted(cal, day)
        if np.any(idx >= cal.size) or np.any(cal[np.minimum(idx, cal.size - 1)] != day):
            msg = "trade day not on the calendar"
            raise ValueError(msg)
        np.add.at(out, idx, vals)
    return out


def window_stats(tr: Trades, cal: IntArray) -> dict[str, Any]:
    """Every per-window aggregate of one arm (rulings 7, 8)."""
    n = int(tr.day.size)
    net = tr.net
    years = np.array([from_eday(k).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {
        "trades": n,
        "sessions": int(cal.size),
        "gross_bp_per_trade": finite(tr.gross.mean()) if n else None,
        "net_bp_per_trade": finite(net.mean()) if n else None,
        "stress_net_bp_per_trade": finite(tr.stress_net.mean()) if n else None,
        "gross_over_round_trip": finite(tr.gross.mean() / tr.cost.mean()) if n else None,
        "net_sum_bp": finite(net.sum()),
        "daily_net_floored_t": finite(floored_t(daily_series(tr.day, net, cal))),
        "daily_gross_floored_t": finite(floored_t(daily_series(tr.day, tr.gross, cal))),
        "stress_daily_floored_t": finite(floored_t(daily_series(tr.day, tr.stress_net, cal))),
        "hit_rate": finite(float(np.mean(net > 0))) if n else None,
        "net_sd_bp": finite(float(np.std(net, ddof=1))) if n > 1 else None,
        "long_trades": int(np.sum(tr.pos > 0)),
        "short_trades": int(np.sum(tr.pos < 0)),
        "long_net_bp_per_trade": finite(net[tr.pos > 0].mean()) if np.any(tr.pos > 0) else None,
        "short_net_bp_per_trade": finite(net[tr.pos < 0].mean()) if np.any(tr.pos < 0) else None,
    }
    total = float(net.sum())
    top5 = float(np.sort(net)[::-1][:BEST_N].sum()) if n else 0.0
    out["top5_trade_share_of_net"] = finite(top5 / total) if n and total != 0 else None
    out["by_year"] = {
        str(y): {
            "trades": int((years == y).sum()),
            "net_bp_per_trade": finite(net[years == y].mean()),
        }
        for y in sorted(set(years.tolist()))
    }
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())]
        if (n and total > 0)
        else []
    )
    out["max_year_share_of_net"] = finite(max(shares)) if shares else None
    if n:
        dsum = pd.Series(net).groupby(tr.day).sum()
        best = set(dsum.sort_values(ascending=False).index[:BEST_N].tolist())
        rest = np.array([d not in best for d in tr.day])
        out["net_ex_best5_sessions_sum_bp"] = finite(net[rest].sum()) if rest.any() else 0.0
    else:
        out["net_ex_best5_sessions_sum_bp"] = None
    return out


def split_windows(tr: Trades, cal_all: IntArray) -> dict[str, tuple[Trades, IntArray]]:
    """Trades and session calendar of each window."""
    out: dict[str, tuple[Trades, IntArray]] = {}
    for name, (lo, hi) in WINDOWS.items():
        cm = (cal_all >= eday(lo)) & (cal_all <= eday(hi))
        tm = (tr.day >= eday(lo)) & (tr.day <= eday(hi))
        out[name] = (tr.subset(tm), cal_all[cm])
    return out


def subperiods(tr: Trades) -> dict[str, Any]:
    """Development sub-period net means."""
    years = np.array([from_eday(k).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        m = (years >= a) & (years <= b) & (tr.day <= eday(WINDOWS["development"][1]))
        out[name] = {
            "trades": int(m.sum()),
            "net_bp_per_trade": finite(tr.net[m].mean()) if m.any() else None,
            "gross_bp_per_trade": finite(tr.gross[m].mean()) if m.any() else None,
        }
    return out


def l0_gate(dev: Mapping[str, Any], subs: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gate on development (ruling 8)."""
    n = int(dev["trades"])
    net = dev["net_bp_per_trade"]
    sd = dev["net_sd_bp"]
    ratio = dev["gross_over_round_trip"]
    t = dev["daily_net_floored_t"]
    n_val = n / DEV_YEARS * 4.0
    mde = 2.0 * sd / math.sqrt(n_val) if (sd is not None and n_val > 0) else None
    pos_sub = sum(
        1 for v in subs.values() if v["net_bp_per_trade"] is not None and v["net_bp_per_trade"] > 0
    )
    rules = {
        "dev_trades_ge_100": n >= MIN_DEV_TRADES,
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos_sub >= 2,
        "gross_ge_3x_round_trip": ratio is not None and ratio >= GROSS_MULTIPLE,
        "val_mde_le_dev_net": mde is not None and net is not None and mde <= net,
    }
    return {
        "rules": rules,
        "validation_mde_bp_per_trade": finite(mde),
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(stats: Mapping[str, Mapping[str, Any]], corr_eom: float) -> dict[str, Any]:
    """Book admission (batch 16) plus recent net > 0 (batch 31) (ruling 8)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    def share_ok(x: Any, cap: float) -> bool:
        return x is not None and x <= cap

    rules = {
        "dev_net_gt_0": pos(dev["net_bp_per_trade"]),
        "val_net_gt_0": pos(val["net_bp_per_trade"]),
        "dev_floored_t_ge_1": (
            dev["daily_net_floored_t"] is not None and dev["daily_net_floored_t"] >= ADMIT_T
        ),
        "dev_ex_best5_gt_0": pos(dev["net_ex_best5_sessions_sum_bp"]),
        "val_ex_best5_gt_0": pos(val["net_ex_best5_sessions_sum_bp"]),
        "dev_max_year_share_le_40pct": share_ok(dev["max_year_share_of_net"], ADMIT_DEV_SHARE),
        "val_max_year_share_le_60pct": share_ok(val["max_year_share_of_net"], ADMIT_VAL_SHARE),
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_eom) and abs(corr_eom) < ADMIT_CORR,
    }
    recent_ok = pos(rec["net_bp_per_trade"])
    return {
        "rules": rules,
        "corr_eom1_dev_val": finite(corr_eom),
        "admitted_dev_val": all(rules.values()),
        "recent_net_gt_0": recent_ok,
        "book_candidate": all(rules.values()) and recent_ok,
    }


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either side is constant)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


# ---------------------------------------------------------------------------------------------
# SEMI-1 driver
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class SemiOut:
    """Per-root SEMI-1 outputs."""

    trades: pd.DataFrame
    sessions: IntArray
    counts: dict[str, int]
    marks: dict[tuple[int, int], float]  # (day, iid) -> P(15:00), ZN only


def semi_root(root: str, cal: Calendars, *, with_marks: bool) -> SemiOut:
    """One chronological pass over a root's 1-second bars (rulings 10-16)."""
    rolls = load_rolls(root)
    hist: deque[FloatArray] = deque(maxlen=VOL_HIST)
    rows: list[dict[str, Any]] = []
    sessions: list[int] = []
    marks: dict[tuple[int, int], float] = {}
    counts = {
        "sessions": 0,
        "sessions_excluded": 0,
        "decisions_eligible": 0,
        "hit_t_db": 0,
        "hit_t_db_rs": 0,
        "hit_all": 0,
        "rs_sign_disagrees": 0,
    }
    excl_reasons: dict[str, int] = {}
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        path = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}" / f"year={year}"
        bars = read_bars(path, year, f"ohlcv-1s/{root}")
        front = rolls["front"].reindex(bars["day"].to_numpy()).to_numpy()
        second = rolls["second"].reindex(bars["day"].to_numpy()).to_numpy()
        iid = bars["iid"].to_numpy()
        if with_marks:
            both = bars.loc[(iid == front) | (iid == second)]
            u = np.unique(both["day"].to_numpy())
            t15 = pd.Series(ny_ns(u, hms(15, 0)), index=u).reindex(both["day"].to_numpy())
            pre = both.loc[both["ts"].to_numpy() < t15.to_numpy()]
            last = pre.groupby(["day", "iid"])["close"].last()
            marks.update({(int(k[0]), int(k[1])): float(v) for k, v in last.items()})
        fb = bars.loc[iid == front]
        ts_all = fb["ts"].to_numpy()
        close_all = fb["close"].to_numpy()
        vol_all = fb["volume"].to_numpy()
        days = fb["day"].to_numpy()
        u_days, start = np.unique(days, return_index=True)
        stop = np.append(start[1:], days.size)
        g0s = ny_ns(u_days, GRID_START_SEC)
        tape_end = ny_ns(u_days, 0)  # NY midnight of the session date
        hol = federal_holidays(date(year, 1, 1), date(year, 12, 31))
        for k, d in enumerate(u_days):
            lo, hi = int(start[k]), int(stop[k])
            ts, close, vol = ts_all[lo:hi], close_all[lo:hi], vol_all[lo:hi]
            day = int(d)
            last_same_day = ts[-1] < tape_end[k] + 86400 * SEC_NS
            end_sec = int((ts[-1] - tape_end[k]) // SEC_NS) if last_same_day else 86400
            price = grid_prices(ts, close, int(g0s[k]), GRID_LEN)
            v = grid_volume(ts, vol, int(g0s[k]), GRID_LEN)
            f = semi_features(price, v)
            med = np.median(np.vstack(hist), axis=0) if len(hist) == VOL_HIST else None
            hist.append(f["vol15"])
            sessions.append(day)
            counts["sessions"] += 1
            reason = session_excluded(day, cal, end_sec, hol)
            if reason:
                counts["sessions_excluded"] += 1
                excl_reasons[reason] = excl_reasons.get(reason, 0) + 1
                continue
            if med is None:
                continue
            with np.errstate(divide="ignore", invalid="ignore"):
                ratio = np.where(med > 0, f["vol15"] / med, np.nan)
            elig = decision_eligible(day, cal)
            counts["decisions_eligible"] += int(elig.sum())
            h_t = elig & (np.abs(np.nan_to_num(f["t_db"])) > T_DB_MIN)
            h_tr = h_t & (np.abs(np.nan_to_num(f["rs"])) > RS_MIN)
            counts["hit_t_db"] += int(h_t.sum())
            counts["hit_t_db_rs"] += int(h_tr.sum())
            counts["hit_all"] += int((h_tr & (np.nan_to_num(ratio) > VOL_MULT)).sum())
            for j in select_triggers(f["t_db"], f["rs"], ratio, elig):
                i0 = PRE_S + LOOK_S + 60 * int(j)
                p_in, p_out = price[i0], price[i0 + HOLD_S - 1]
                if not (np.isfinite(p_in) and np.isfinite(p_out)):
                    continue
                pos = -float(np.sign(f["t_db"][j]))
                counts["rs_sign_disagrees"] += int(np.sign(f["rs"][j]) != np.sign(f["t_db"][j]))
                rows.append(
                    {
                        "day": day,
                        "minute": int(j),
                        "pos": pos,
                        "gross": pos * (p_out / p_in - 1.0) * 1e4 / DURATION[root],
                        "p_in": p_in,
                    }
                )
        print(f"SEMI-1 {root} {year}: {len(rows)} trades so far", file=sys.stderr)
    counts |= {f"excluded_{k}": v for k, v in excl_reasons.items()}
    return SemiOut(
        trades=pd.DataFrame(rows, columns=["day", "minute", "pos", "gross", "p_in"]),
        sessions=np.asarray(sorted(set(sessions)), dtype=np.int64),
        counts=counts,
        marks=marks,
    )


def eom_proxy(cal: IntArray, rolls: pd.DataFrame, marks: Mapping[tuple[int, int], float]) -> Any:
    """EOM-1 proxy daily gross bp on ``cal`` (ruling 8)."""
    d = pd.to_datetime(np.asarray(cal).astype("datetime64[D]"))
    key = pd.Series(d.year * 100 + d.month)
    from_end = key.groupby(key).cumcount(ascending=False).to_numpy()
    front = rolls["front"].reindex(cal).to_numpy()
    out = np.zeros(cal.size)
    for i in range(1, cal.size):
        if from_end[i] > 2 or not np.isfinite(front[i]):
            continue
        a = marks.get((int(cal[i - 1]), int(front[i])))
        b = marks.get((int(cal[i]), int(front[i])))
        if a is not None and b is not None:
            out[i] = (b / a - 1.0) * 1e4 / DURATION["ZN"]
    return pd.Series(out, index=cal)


# ---------------------------------------------------------------------------------------------
# ZQZT-1 driver
# ---------------------------------------------------------------------------------------------


def zt_sessions(cal: Calendars) -> tuple[pd.DataFrame, IntArray]:
    """ZT front prices at the ZQZT-1 clocks on release days, and the ZT session calendar."""
    rolls = load_rolls("ZT")
    cal_rows: list[IntArray] = []
    rows: list[dict[str, Any]] = []
    rel = {eday(d) for d in cal.release_days}
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        path = DATA_DIR / "panels" / "rates_1m" / "v1" / "root=ZT" / f"year={year}"
        bars = read_bars(path, year, "panels/rates_1m/ZT", ts_col="ts")
        days = bars["day"].to_numpy()
        front = rolls["front"].reindex(days).to_numpy()
        if np.any(np.isfinite(front) & (front != bars["iid"].to_numpy())):
            msg = f"ZT panel front differs from the roll file in {year}"
            raise ValueError(msg)
        bars = bars.loc[np.isfinite(front)]
        days = bars["day"].to_numpy()
        u, start = np.unique(days, return_index=True)
        stop = np.append(start[1:], days.size)
        cal_rows.append(u)
        ts = bars["ts"].to_numpy()
        close = bars["close"].to_numpy()
        for k, d in enumerate(u):
            if int(d) not in rel:
                continue
            row: dict[str, Any] = {"day": int(d)}
            for name, sec in ZQZT_CLOCKS.items():
                t = int(ny_ns(np.array([d]), sec)[0])
                row[f"zt{name}"] = last_before(ts, close, int(start[k]), int(stop[k]), t)
            rows.append(row)
    return pd.DataFrame(rows), np.concatenate(cal_rows).astype(np.int64)


def zq_prices(events: pd.DataFrame) -> pd.DataFrame:
    """ZQ prices of each event's chosen contract at the ZQZT-1 clocks (ruling 19)."""
    out: list[dict[str, Any]] = []
    for year, grp in events.groupby(events["date"].map(lambda x: x.year)):
        path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ZQ" / f"year={year}"
        bars = read_bars(
            path,
            int(year),
            "ohlcv-1m/ZQ",
            days=grp["date"].tolist(),
            symbols=sorted(set(grp["zq_symbol"])),
        )
        for _, ev in grp.iterrows():
            b = bars.loc[(bars["day"] == eday(ev["date"])) & (bars["symbol"] == ev["zq_symbol"])]
            ts = b["ts"].to_numpy()
            close = b["close"].to_numpy()
            row: dict[str, Any] = {"day": eday(ev["date"])}
            for name, sec in ZQZT_CLOCKS.items():
                t = int(ny_ns(np.array([eday(ev["date"])]), sec)[0])
                row[f"zq{name}"] = last_before(ts, close, 0, ts.size, t)
            out.append(row)
    return pd.DataFrame(out)


def zqzt_events(cal: Calendars) -> pd.DataFrame:
    """Events with the ZQ contract, weight and tick (rulings 17, 19)."""
    rows: list[dict[str, Any]] = []
    for d in cal.release_days:
        if d < date(FIRST_YEAR, 1, 1):
            continue
        mt = next_meeting(d, cal.fomc_statements)
        if mt is None:
            continue
        y, m, w = zq_contract(mt)
        rows.append(
            {
                "date": d,
                "meeting": mt,
                "zq_symbol": zq_symbol(y, m),
                "zq_year": y,
                "zq_month": m,
                "w": w,
                "zq_tick": zq_tick(y, m, d),
            }
        )
    return pd.DataFrame(rows)


@dataclass(slots=True)
class ZqztOut:
    """ZQZT-1 trades of both arms and diagnostics."""

    h1: Trades
    s1: Trades
    cal: IntArray
    diag: dict[str, Any]


def zqzt_run(cal: Calendars, costs: Mapping[str, float]) -> ZqztOut:
    """The ZQZT-1 screen (rulings 17-22)."""
    ev = zqzt_events(cal)
    zt, zt_cal = zt_sessions(cal)
    zq = zq_prices(ev)
    ev = ev.assign(day=[eday(d) for d in ev["date"]])
    df = ev.merge(zt, on="day", how="left").merge(zq, on="day", how="left")
    df = df.sort_values("day").reset_index(drop=True)
    dzt = yield_change_bp(df["zt0829"].to_numpy(), df["zt0832"].to_numpy(), DURATION["ZT"])
    dzq_raw = -(df["zq0832"].to_numpy() - df["zq0829"].to_numpy()) * 100.0
    dzq = df["w"].to_numpy() * dzq_raw
    beta, e, thr = trailing_beta_resid(dzt, dzq)
    dzt_hold = yield_change_bp(df["zt0833"].to_numpy(), df["zt0900"].to_numpy(), DURATION["ZT"])
    dzq_hold = -(df["zq0900"].to_numpy() - df["zq0833"].to_numpy()) * 100.0
    in_sample = df["day"].to_numpy() >= eday(WINDOWS["development"][0])
    dq = np.array([d in DQ_DAYS for d in df["date"]])
    trade = (
        in_sample
        & ~dq
        & np.isfinite(e)
        & np.isfinite(thr)
        & (np.abs(e) > thr)
        & np.isfinite(dzq_raw)
        & (np.abs(dzq_raw) > 1e-9)
        & np.isfinite(dzt_hold)
    )
    sgn = np.sign(e)
    days = df["day"].to_numpy().astype(np.int64)
    tick = np.array([zt_tick(d) for d in df["date"]])
    zt_rt = 2.0 * costs["ZT"]
    zt_stress = tick_stress_bp("ZT", df["zt0833"].to_numpy(), tick)
    h1 = Trades(
        day=days[trade],
        pos=-sgn[trade],  # futures position: short when the residual says yields rise
        gross=(sgn * dzt_hold)[trade],
        cost=np.full(int(trade.sum()), zt_rt),
        stress_cost=zt_stress[trade],
    )
    hedge = beta * df["w"].to_numpy()
    zq_hold = np.nan_to_num(dzq_hold)  # no ZQ print in the hold: no rate change booked
    s1_ok = trade & np.isfinite(df["zq0833"].to_numpy())
    zq_tick_arr = df["zq_tick"].to_numpy(dtype=float)
    s1 = Trades(
        day=days[s1_ok],
        pos=-sgn[s1_ok],
        gross=(sgn * (dzt_hold - hedge * zq_hold))[s1_ok],
        cost=(zt_rt + zq_leg_cost_bp(hedge, zq_tick_arr))[s1_ok],
        stress_cost=(zt_stress + zq_leg_cost_bp(hedge, zq_tick_arr, ZQ_STRESS_TICKS))[s1_ok],
    )
    defined = np.isfinite(dzt) & np.isfinite(dzq_raw)
    in_dev = in_sample & (days <= eday(WINDOWS["development"][1]))
    diag = {
        "events_in_calendar": len(df),
        "events_with_zt_and_zq": int(defined.sum()),
        "events_dzq_nonzero": int((defined & (np.abs(np.nan_to_num(dzq_raw)) > 1e-9)).sum()),
        "events_dzq_nonzero_dev": int(
            (defined & in_dev & (np.abs(np.nan_to_num(dzq_raw)) > 1e-9)).sum()
        ),
        "events_with_beta": int(np.isfinite(beta).sum()),
        "first_trade_day": from_eday(int(h1.day.min())).isoformat() if h1.day.size else None,
        "next_month_contract_share": finite(float((df["w"] == 1.0).mean())),
        "beta_median_traded": finite(float(np.median(beta[trade]))) if trade.any() else None,
        "abs_hedge_units_median_traded": (
            finite(float(np.median(np.abs(hedge[trade])))) if trade.any() else None
        ),
        "s1_dropped_no_zq_0833": int((trade & ~s1_ok).sum()),
        "hold_without_zq_print_share": (
            finite(float(np.mean(~np.isfinite(dzq_hold[trade]) | (dzq_hold[trade] == 0))))
            if trade.any()
            else None
        ),
    }
    return ZqztOut(h1=h1, s1=s1, cal=np.unique(zt_cal), diag=diag)


# ---------------------------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------------------------


def arm_result(tr: Trades, cal: IntArray, eom: pd.Series) -> dict[str, Any]:
    """Window stats, sub-periods, L0, admission and the EOM-1 correlation of one arm."""
    win = split_windows(tr, cal)
    stats = {w: window_stats(t, c) for w, (t, c) in win.items()}
    subs = subperiods(win["development"][0])
    dv = (cal >= eday(WINDOWS["development"][0])) & (cal <= eday(WINDOWS["validation"][1]))
    cal_dv = cal[dv]
    daily = daily_series(*_dv_trades(tr, cal_dv), cal_dv)
    c = corr(daily, eom.reindex(cal_dv).fillna(0.0).to_numpy())
    l0 = l0_gate(stats["development"], subs)
    adm = admission(stats, c)
    return {"windows": stats, "subperiods": subs, "l0": l0, "admission": adm}


def _dv_trades(tr: Trades, cal_dv: IntArray) -> tuple[IntArray, FloatArray]:
    m = np.isin(tr.day, cal_dv)
    return tr.day[m], tr.net[m]


def semi_trades(out: SemiOut, root: str, costs: Mapping[str, float]) -> Trades:
    """SEMI-1 trades with desk-v1 and stress costs."""
    t = out.trades
    n = len(t)
    return Trades(
        day=t["day"].to_numpy(dtype=np.int64),
        pos=t["pos"].to_numpy(dtype=float),
        gross=t["gross"].to_numpy(dtype=float),
        cost=np.full(n, 2.0 * costs[root]),
        stress_cost=tick_stress_bp(root, t["p_in"].to_numpy(dtype=float), TICK[root]),
    )


def add_holm(arms: dict[str, dict[str, Any]]) -> None:
    """Holm over the arms of one card from the development floored t (ruling 9)."""
    ps = {
        k: p_two(v["windows"]["development"]["daily_net_floored_t"] or float("nan"))
        for k, v in arms.items()
    }
    adj = holm(ps)
    for k, v in arms.items():
        v["holm"] = {"p_raw": finite(ps[k]), "p_holm": finite(adj[k])}


def run() -> dict[str, Any]:
    """Both cards, every window, one run."""
    cal = load_calendars()
    costs = load_order_costs()
    zn = semi_root("ZN", cal, with_marks=True)
    ub = semi_root("UB", cal, with_marks=False)
    eom = eom_proxy(zn.sessions, load_rolls("ZN"), zn.marks)
    semi = {
        "H1": arm_result(semi_trades(zn, "ZN", costs), zn.sessions, eom),
        "S1": arm_result(semi_trades(ub, "UB", costs), ub.sessions, eom),
    }
    semi["H1"]["counts"] = zn.counts
    semi["S1"]["counts"] = ub.counts
    add_holm(semi)
    zz = zqzt_run(cal, costs)
    zqzt = {"H1": arm_result(zz.h1, zz.cal, eom), "S1": arm_result(zz.s1, zz.cal, eom)}
    add_holm(zqzt)
    check_sealed([eday(SEAL_LOG.overall())])
    return {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "dv01_usd_k": K_DV01,
        "seal": {
            "max_session_loaded": SEAL_LOG.overall().isoformat(),
            "by_source": {k: from_eday(v).isoformat() for k, v in SEAL_LOG.max_day.items()},
        },
        "cards": {
            "SEMI-1": {"arms": semi, "roots": {"H1": "ZN", "S1": "UB"}},
            "ZQZT-1": {
                "arms": zqzt,
                "roots": {"H1": "ZT", "S1": "ZT hedged with next-meeting ZQ"},
                "diagnostics": zz.diag,
            },
        },
    }


TRIAL_METRICS: Final = (
    ("trades", "trades", "count"),
    ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
    ("net_bp_per_trade", "net_bp_per_trade", "bp"),
    ("daily_net_floored_t", "daily_net_floored_t", "t"),
    ("daily_gross_floored_t", "gross_daily_floored_t", "t"),
    ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
    ("stress_net_bp_per_trade", "tick_stress_net_bp_per_trade", "bp"),
    ("top5_trade_share_of_net", "top5_share", "ratio"),
)


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    rows: list[dict[str, Any]] = []

    def row(cid: str, sample: str, metric: str, value: float, unit: str, *, n: int) -> None:
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": "desk-v1+tick-v1" if cid.startswith("ZQZT-1/S1") else COST_ID,
                "code": code,
                "status": "ok",
                "note": f"L0 batch 41 screen B2 (Claude); rulings in L0/claude/b41b2/REPORT.md; "
                f"{cid.split('/', maxsplit=1)[0]}",
            }
        )

    for card, cres in res["cards"].items():
        for arm, entry in cres["arms"].items():
            cid = f"{card}/{arm}/b41b2"
            for w, st in entry["windows"].items():
                n = int(st["trades"])
                for key, metric, unit in TRIAL_METRICS:
                    v = st.get(key)
                    if v is not None:
                        row(cid, w, metric, v, unit, n=n)
            n_dev = int(entry["windows"]["development"]["trades"])
            n_val = int(entry["windows"]["validation"]["trades"])
            n_rec = int(entry["windows"]["recent"]["trades"])
            c = entry["admission"]["corr_eom1_dev_val"]
            if c is not None:
                row(cid, "validation", "corr_eom1_proxy", c, "corr", n=n_val)
            row(cid, "development", "l0_pass", float(entry["l0"]["pass"]), "bool", n=n_dev)
            if entry["holm"]["p_holm"] is not None:
                row(cid, "development", "holm_p", entry["holm"]["p_holm"], "p", n=n_dev)
            bc = float(entry["admission"]["admitted_dev_val"])
            row(cid, "validation", "book_candidate", bc, "bool", n=n_val)
            rec = float(entry["admission"]["recent_net_gt_0"])
            row(cid, "recent", "recent_net_gt_0", rec, "bool", n=n_rec)
    return rows


def main() -> None:
    """Run the screen and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).resolve().read_bytes()).hexdigest()
    res = run()
    res["code_sha256"] = code
    (OUT / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    rows = trial_rows(res, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} trial rows", file=sys.stderr)


if __name__ == "__main__":
    main()
