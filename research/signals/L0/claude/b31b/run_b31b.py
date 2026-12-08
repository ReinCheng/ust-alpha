# ruff: noqa: PLR0912, PLR0915, PLR0917
"""L0 batch 31 screen B (Claude, second implementation): SETREV-1, CLOSE16-1, LDNFIX-1, SWEEP-1.

Binding text: ``research/signals/L0/batch_2026-12-08_b31_clocks.md`` and CARDS.md ranks 1, 2, 4
and 6 of ``research/ideas/gap_scan_2026-12-08``. The numbered rulings are in ``REPORT.md`` (written
before any return was computed). Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b31b/run_b31b.py

Reads 1-second bars of ZN, ZF, UB, ZB and TN and 1-minute bars of ES, partitions ``year <= 2024``
only, rows filtered to sessions before 2025-01-01. Writes ``results.json`` and ``trials.jsonl``
next to this file: aggregates only (no price level, no trade ledger, no desk-cost parameter).
"""

import hashlib
import json
import math
import sys
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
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
LONDON: Final = ZoneInfo("Europe/London")
RUN_ID: Final = "claude-r1-20261208"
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
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "ZF": 4.5, "ZB": 15.0, "UB": 22.0, "TN": 8.0}
TICK: Final[dict[str, float]] = {
    "ZN": 1 / 64,
    "ZF": 1 / 128,
    "ZB": 1 / 32,
    "UB": 1 / 32,
    "TN": 1 / 64,
}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
TN_START: Final = date(2016, 1, 12)
Z_N: Final = 60
Z_MIN: Final = 2.0
RESID_N: Final = 250
SWEEP_HIST: Final = 20
SWEEP_Q: Final = 99.9
SWEEP_MIN_POOL: Final = 1000
SWEEP_GAP_S: Final = 1800
NEWS_S: Final = 300
EARLY_CLOSE_SEC: Final = 16 * 3600 + 30 * 60
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
DQ_DAYS: Final = ("2014-10-03", "2020-02-27", "2020-02-28", "2020-06-30")


def hms(h: int, m: int, s: int = 0) -> int:
    """Seconds after New York midnight."""
    return h * 3600 + m * 60 + s


# Named clock times (New York seconds of day) at which P(T) is read for every root.
CLOCKS: Final[dict[str, int]] = {
    "1455": hms(14, 55),
    "145959": hms(14, 59, 59),
    "1500": hms(15, 0),
    "150005": hms(15, 0, 5),
    "150030": hms(15, 0, 30),
    "1501": hms(15, 1),
    "1505": hms(15, 5),
    "1515": hms(15, 15),
    "1530": hms(15, 30),
    "1555": hms(15, 55),
    "155959": hms(15, 59, 59),
    "1600": hms(16, 0),
    "160030": hms(16, 0, 30),
    "1615": hms(16, 15),
    "1645": hms(16, 45),
    "1659": hms(16, 59),
    "1055": hms(10, 55),
    "1100": hms(11, 0),
    "110030": hms(11, 0, 30),
    "1130": hms(11, 30),
    "1155": hms(11, 55),
    "1200": hms(12, 0),
    "120030": hms(12, 0, 30),
    "1230": hms(12, 30),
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


def london_clock_sec(days: IntArray) -> IntArray:
    """New York seconds of day of 16:00 London on each epoch day (ruling 8)."""
    base = pd.DatetimeIndex(np.asarray(days, dtype="int64").astype("datetime64[D]"))
    ldn = (base + pd.Timedelta(hours=16)).tz_localize(LONDON).tz_convert(NY)
    return np.asarray(ldn.hour * 3600 + ldn.minute * 60, dtype=np.int64)


def ny_sec_of_day(ts_ns: IntArray) -> IntArray:
    """New York seconds after midnight of UTC ns timestamps."""
    idx = pd.DatetimeIndex(np.asarray(ts_ns, dtype="int64").astype("datetime64[ns]"), tz="UTC")
    loc = idx.tz_convert(NY)
    return np.asarray(loc.hour * 3600 + loc.minute * 60 + loc.second, dtype=np.int64)


def check_sealed(days: Iterable[int]) -> None:
    """Fail closed if any epoch day is on or after 2025-01-01."""
    arr = np.asarray(list(days), dtype=np.int64)
    if arr.size and int(arr.max()) >= eday(SEAL):
        msg = f"a session on or after {SEAL} was loaded"
        raise SealError(msg)


def window_of(d: date) -> str | None:
    """Window name of a session date, or None."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= d <= hi:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Loading (sealed)
# ---------------------------------------------------------------------------------------------


def read_partition(root: str, year: int, schema: str = "ohlcv-1s") -> pa.Table:
    """Rows of one root-year partition with sessions in that year and before the seal.

    Returns columns ``ts`` (int64 UTC ns of the bar start), ``iid``, ``close``, ``volume`` and
    ``day`` (epoch day of the session date). Refuses partitions of 2025 or later.
    """
    if year >= SEAL.year:
        msg = f"partition year={year} is sealed"
        raise SealError(msg)
    path = DATA_DIR / "norm" / "v1" / schema / f"root={root}" / f"year={year}"
    if not path.is_dir():
        msg = f"missing partition {schema} {root} {year}"
        raise FileNotFoundError(msg)
    lo = date(year, 1, 1)
    hi = min(date(year, 12, 31), SEAL - timedelta(days=1))
    flt = (pc.field("session_date") >= pa.scalar(lo, pa.date32())) & (
        pc.field("session_date") <= pa.scalar(hi, pa.date32())
    )
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=["ts_event", "instrument_id", "close", "volume", "session_date"], filter=flt
    )
    out = pa.table(
        {
            "ts": pc.cast(tbl["ts_event"], pa.int64()),
            "iid": pc.cast(tbl["instrument_id"], pa.int64()),
            "close": tbl["close"],
            "volume": pc.cast(tbl["volume"], pa.int64()),
            "day": pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()),
        }
    )
    check_sealed(out["day"].to_numpy())
    return out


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Front-contract 1-second bars with volume of one root-year, sorted by time."""

    root: str
    ts: IntArray
    close: FloatArray
    volume: IntArray
    days: IntArray  # session epoch days, ascending
    iid: IntArray  # front instrument per session
    start: IntArray  # first bar index of each session
    stop: IntArray  # one past the last bar index of each session


def build_tape(
    root: str, ts: IntArray, iid: IntArray, close: FloatArray, vol: IntArray, day: IntArray
) -> Tape:
    """Tape from front-only bars with volume (any order; sorted here)."""
    order = np.argsort(ts, kind="stable")
    ts, iid, close, vol, day = ts[order], iid[order], close[order], vol[order], day[order]
    if ts.size and np.any(np.diff(day) < 0):
        msg = f"{root}: session dates are not monotone in time"
        raise ValueError(msg)
    days, start = np.unique(day, return_index=True)
    stop = np.append(start[1:], ts.size).astype(np.int64)
    sess_iid = iid[start] if ts.size else np.zeros(0, np.int64)
    if ts.size and np.any(np.repeat(sess_iid, stop - start) != iid):
        msg = f"{root}: a session holds more than one front contract"
        raise ValueError(msg)
    return Tape(
        root=root,
        ts=ts,
        close=close,
        volume=vol,
        days=days.astype(np.int64),
        iid=sess_iid.astype(np.int64),
        start=start.astype(np.int64),
        stop=stop,
    )


def px_before(tape: Tape, pos: IntArray, t_ns: IntArray) -> FloatArray:
    """P(T): close of the last bar of session ``pos`` starting strictly before ``t_ns``.

    NaN when the session has no bar before T (ruling 1).
    """
    idx = np.searchsorted(tape.ts, t_ns, side="left") - 1
    idx = np.minimum(idx, tape.stop[pos] - 1)
    ok = idx >= tape.start[pos]
    out = np.full(len(pos), np.nan)
    out[ok] = tape.close[idx[ok]]
    return out


def year_pass(root: str, year: int, rolls: pd.DataFrame) -> tuple[Tape, pd.DataFrame]:
    """Front tape of one year and the 15:00 marks of front and second contracts.

    Returns:
        ``(tape, marks)``; marks indexed by (day, iid) with column ``p1500`` = P(15:00) of that
        contract in that session (bars of the contract only).
    """
    tbl = read_partition(root, year)
    day = tbl["day"].to_numpy()
    iid = tbl["iid"].to_numpy()
    vol = tbl["volume"].to_numpy()
    front = rolls["front"].reindex(day).to_numpy()
    second = rolls["second"].reindex(day).to_numpy()
    keep_any = ((iid == front) | (iid == second)) & (vol > 0)
    ts = tbl["ts"].to_numpy()
    close = tbl["close"].to_numpy()
    # 15:00 marks per (session, contract) for the EOM-1 proxy and SETREV-1 S2
    k_day, k_iid, k_ts, k_close = day[keep_any], iid[keep_any], ts[keep_any], close[keep_any]
    if k_day.size:
        u_days = np.unique(k_day)
        t15 = pd.Series(ny_ns(u_days, CLOCKS["1500"]), index=u_days).reindex(k_day).to_numpy()
        pre = k_ts < t15
        mk = pd.DataFrame(
            {"day": k_day[pre], "iid": k_iid[pre], "ts": k_ts[pre], "p1500": k_close[pre]}
        )
        marks = (
            mk.sort_values("ts", kind="stable").groupby(["day", "iid"])["p1500"].last().to_frame()
        )
    else:
        marks = pd.DataFrame({"p1500": []})
    fr = (iid == front) & (vol > 0)
    tape = build_tape(root, ts[fr], iid[fr], close[fr], vol[fr], day[fr])
    return tape, marks


def session_table(tape: Tape) -> pd.DataFrame:
    """P(T) at every named clock, the last bar time and the 08:20-15:00 bar count, per session."""
    pos = np.arange(len(tape.days), dtype=np.int64)
    cols: dict[str, Any] = {"iid": tape.iid}
    for name, sec in CLOCKS.items():
        cols[name] = px_before(tape, pos, ny_ns(tape.days, sec))
    last_ts = tape.ts[tape.stop - 1] if pos.size else np.zeros(0, np.int64)
    cols["last_sec"] = ny_sec_of_day(last_ts)
    t_lo = ny_ns(tape.days, hms(8, 20))
    t_hi = ny_ns(tape.days, hms(15, 0))
    cols["rth_bars"] = np.searchsorted(tape.ts, t_hi) - np.searchsorted(tape.ts, t_lo)
    # last bar's NY calendar date must be the session date for "last_sec" to mean an early close
    last_day = (
        pd.DatetimeIndex(last_ts.astype("datetime64[ns]"), tz="UTC")
        .tz_convert(NY)
        .normalize()
        .tz_localize(None)
        .as_unit("s")
        .asi8
        // 86400
    )
    cols["last_same_day"] = np.asarray(last_day, dtype=np.int64) == tape.days
    return pd.DataFrame(cols, index=pd.Index(tape.days, name="day"))


# ---------------------------------------------------------------------------------------------
# SWEEP-1 raw events (per year, with a carried 20-session volume history)
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class SweepState:
    """Volumes per New York clock hour of the last 20 sessions (carried across years)."""

    hist: deque[dict[int, IntArray]]


def sweep_thresholds(hist: Sequence[Mapping[int, IntArray]]) -> FloatArray:
    """99.9th percentile of pooled volumes per clock hour (inf where not defined; ruling 13)."""
    thr = np.full(24, np.inf)
    if len(hist) < SWEEP_HIST:
        return thr
    for h in range(24):
        parts = [s[h] for s in hist if h in s]
        if not parts:
            continue
        pool = np.concatenate(parts)
        if pool.size >= SWEEP_MIN_POOL:
            thr[h] = float(np.percentile(pool, SWEEP_Q))
    return thr


def sweep_session_events(
    ts: IntArray, close: FloatArray, vol: IntArray, hour: IntArray, thr: FloatArray, tick: float
) -> IntArray:
    """Indices of event bars in one session: volume >= threshold and |change| >= 2 ticks."""
    d = np.diff(close, prepend=np.nan)
    big = np.abs(d) >= 2 * tick - 1e-9
    heavy = vol.astype(float) >= thr[hour]
    return np.flatnonzero(big & heavy & np.isfinite(d))


def sweep_year(tape: Tape, state: SweepState) -> pd.DataFrame:
    """Raw SWEEP-1 events of one root-year with entry and exit prices (before exclusions)."""
    if not tape.ts.size:
        return pd.DataFrame()
    sec = ny_sec_of_day(tape.ts)
    hour = sec // 3600
    rows: list[dict[str, Any]] = []
    tick = TICK[tape.root]
    for p in range(len(tape.days)):
        a, b = int(tape.start[p]), int(tape.stop[p])
        thr = sweep_thresholds(list(state.hist))
        h = hour[a:b]
        ev = sweep_session_events(tape.ts[a:b], tape.close[a:b], tape.volume[a:b], h, thr, tick)
        if ev.size:
            t = tape.ts[a:b][ev]
            ev_sec = sec[a:b][ev]
            sign = np.sign(np.diff(tape.close[a:b], prepend=np.nan)[ev])
            pos = np.full(ev.size, p, dtype=np.int64)
            e5 = px_before(tape, pos, t + 6 * SEC_NS)
            e60 = px_before(tape, pos, t + 61 * SEC_NS)
            ex = px_before(tape, pos, t + 600 * SEC_NS)
            rows.extend(
                {
                    "day": int(tape.days[p]),
                    "t": int(t[i]),
                    "sec": int(ev_sec[i]),
                    "sign": float(sign[i]),
                    "entry5": float(e5[i]),
                    "entry60": float(e60[i]),
                    "exit": float(ex[i]),
                }
                for i in range(ev.size)
            )
        vols = tape.volume[a:b]
        state.hist.append({int(k): vols[h == k] for k in np.unique(h)})
    return pd.DataFrame(rows)


def greedy_gap(t_ns: IntArray, gap_s: int = SWEEP_GAP_S) -> BoolArray:
    """Keep an event only if no kept event started in the previous ``gap_s`` seconds."""
    keep = np.zeros(t_ns.size, dtype=bool)
    last = None
    for i in np.argsort(t_ns, kind="stable"):
        if last is None or t_ns[i] - last >= gap_s * SEC_NS:
            keep[i] = True
            last = int(t_ns[i])
    return keep


# ---------------------------------------------------------------------------------------------
# ES 1-minute
# ---------------------------------------------------------------------------------------------


def es_table() -> pd.DataFrame:
    """ES front P(15:50) and P(16:00) per session from 1-minute bars (ruling 12)."""
    rolls = load_rolls("ES")
    out: list[pd.DataFrame] = []
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        tbl = read_partition("ES", year, schema="ohlcv-1m")
        day = tbl["day"].to_numpy()
        iid = tbl["iid"].to_numpy()
        vol = tbl["volume"].to_numpy()
        front = rolls["front"].reindex(day).to_numpy()
        fr = (iid == front) & (vol > 0)
        tape = build_tape(
            "ES", tbl["ts"].to_numpy()[fr], iid[fr], tbl["close"].to_numpy()[fr], vol[fr], day[fr]
        )
        pos = np.arange(len(tape.days), dtype=np.int64)
        out.append(
            pd.DataFrame(
                {
                    "es1550": px_before(tape, pos, ny_ns(tape.days, hms(15, 50))),
                    "es1600": px_before(tape, pos, ny_ns(tape.days, hms(16, 0))),
                },
                index=pd.Index(tape.days, name="day"),
            )
        )
    return pd.concat(out)


# ---------------------------------------------------------------------------------------------
# Calendars and exclusions
# ---------------------------------------------------------------------------------------------


def read_csv_comment(path: Path) -> pd.DataFrame:
    """CSV with leading ``#`` comment lines."""
    return pd.read_csv(path, comment="#")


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
    """US federal holidays (observed) plus Good Friday between ``lo`` and ``hi``."""
    fed = {d.date() for d in USFederalHolidayCalendar().holidays(lo, hi)}
    gf = {good_friday(y) for y in range(lo.year, hi.year + 1)}
    return frozenset(d for d in fed | gf if lo <= d <= hi)


def _last_weekday_before(d: date, holidays: frozenset[date]) -> date:
    cur = d - timedelta(days=1)
    while cur.weekday() >= 5 or cur in holidays:
        cur -= timedelta(days=1)
    return cur


def sifma_early_closes(year: int) -> frozenset[date]:
    """SIFMA 14:00 early-close rule list of one year (ruling 5b)."""
    hol = federal_holidays(date(year - 1, 12, 1), date(year + 1, 1, 31))
    gf = good_friday(year)
    out = {gf - timedelta(days=1)}
    memorial = max(date(year, 5, d) for d in range(25, 32) if date(year, 5, d).weekday() == 0)
    out.add(memorial - timedelta(days=3))
    out.add(_last_weekday_before(date(year, 7, 4), hol))
    thanks = [date(year, 11, d) for d in range(1, 31) if date(year, 11, d).weekday() == 3][3]
    out.add(thanks + timedelta(days=1))
    out.add(_last_weekday_before(date(year, 12, 25), hol))
    dec31 = date(year, 12, 31)
    while dec31.weekday() >= 5:
        dec31 -= timedelta(days=1)
    out.add(dec31)
    return frozenset(out)


def option_expiry_fridays(cal: Sequence[int]) -> frozenset[int]:
    """Monthly Treasury option expiries on a session calendar (ruling 11)."""
    days = [from_eday(k) for k in cal]
    by_month: dict[tuple[int, int], list[date]] = {}
    for d in days:
        by_month.setdefault((d.year, d.month), []).append(d)
    out: set[int] = set()
    for ds_ in by_month.values():
        ds_.sort()
        n = len(ds_)
        fr = [i for i, d in enumerate(ds_) if d.weekday() == 4 and (n - 1) - i >= 2]
        if fr:
            out.add(eday(ds_[fr[-1]]))
    return frozenset(out)


def month_ranks(cal: IntArray) -> tuple[IntArray, IntArray]:
    """For each session: rank from the month's last session (0 = E) and from its first (0)."""
    d = pd.to_datetime(np.asarray(cal).astype("datetime64[D]"))
    key = pd.Series(d.year * 100 + d.month)
    from_end = key.groupby(key).cumcount(ascending=False).to_numpy()
    from_start = key.groupby(key).cumcount().to_numpy()
    return from_end.astype(np.int64), from_start.astype(np.int64)


def _timed(dates: Iterable[Any], times: Iterable[Any]) -> tuple[tuple[int, int], ...]:
    """(epoch day, New York seconds) pairs; rows without a parseable time are skipped."""
    out: list[tuple[int, int]] = []
    for x, t in zip(dates, times, strict=True):
        if isinstance(t, str) and ":" in t:
            out.append((eday(pd.Timestamp(x).date()), parse_hhmm(t)))
    return tuple(out)


def parse_hhmm(text: str) -> int:
    """New York seconds of day of ``HH:MM`` or ``HH:MM AM/PM``."""
    t = text.strip()
    if t.endswith(("AM", "PM")):
        hm, ap = t[:-2].strip(), t[-2:]
        h, m = (int(x) for x in hm.split(":"))
        h = h % 12 + (12 if ap == "PM" else 0)
        return hms(h, m)
    h, m = (int(x) for x in t.split(":"))
    return hms(h, m)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars cut at the seal (epoch days; New York seconds of day)."""

    fomc_sched: frozenset[int]
    fomc_unsched: tuple[tuple[int, int], ...]
    tsy_ops: tuple[tuple[int, int], ...]  # Fed Treasury operations (no agency debt)
    all_ops: tuple[tuple[int, int], ...]  # every close in data/ops
    buybacks: tuple[tuple[int, int], ...]
    auctions: tuple[tuple[int, int], ...]  # notes/bonds comp close
    coupon_announce: frozenset[int]


def load_calendars() -> Calendars:
    """Read the calendars named by the cards (rows before 2025-01-01 only)."""
    cut = SEAL

    def _d(s: Any) -> date:
        return pd.Timestamp(s).date()

    fomc = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    fomc = fomc.loc[[_d(x) < cut for x in fomc["date"]]]
    sched = frozenset(
        eday(_d(x)) for x, s in zip(fomc["date"], fomc["scheduled"], strict=True) if int(s) == 1
    )
    unsched = tuple(
        (eday(_d(x)), parse_hhmm(str(t)))
        for x, s, t in zip(fomc["date"], fomc["scheduled"], fomc["statement_et"], strict=True)
        if int(s) != 1
    )
    ops_dir = DATA_DIR / "ops"
    tsy = read_csv_comment(ops_dir / "fed_tsy_ops.csv")
    tsy = tsy.loc[[_d(x) < cut for x in tsy["operationDate"]]]
    tsy_ops = tuple(
        (eday(_d(x)), parse_hhmm(str(t)))
        for x, t, k in zip(
            tsy["operationDate"], tsy["closeTime"], tsy["operationType"], strict=True
        )
        if "Agency" not in str(k)
    )
    ambs = read_csv_comment(ops_dir / "fed_ambs_ops.csv")
    ambs = ambs.loc[[_d(x) < cut for x in ambs["operationDate"]]]
    bb = read_csv_comment(ops_dir / "tsy_buybacks.csv")
    bb = bb.loc[[_d(x) < cut for x in bb["operation_date"]]]
    buybacks = tuple(
        (eday(_d(x)), parse_hhmm(str(t)))
        for x, t in zip(bb["operation_date"], bb["operation_close_time_est"], strict=True)
    )
    all_ops = (
        _timed(tsy["operationDate"], tsy["closeTime"])
        + _timed(ambs["operationDate"], ambs["closeTime"])
        + buybacks
    )
    auc = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv")
    auc = auc.loc[[_d(x) < cut for x in auc["auction_date"]]]
    auctions = tuple(
        (eday(_d(x)), parse_hhmm(str(t)))
        for x, t in zip(auc["auction_date"], auc["closing_time_comp"], strict=True)
        if isinstance(t, str) and ":" in t
    )
    sec = pd.read_parquet(
        DATA_DIR / "cash" / "securities" / "auctions.parquet",
        columns=["security_type", "announcement_date"],
    )
    sec = sec.loc[(sec["security_type"] != "bill") & sec["announcement_date"].notna()]
    ann = frozenset(eday(_d(x)) for x in sec["announcement_date"] if _d(x) < cut)
    return Calendars(
        fomc_sched=sched,
        fomc_unsched=unsched,
        tsy_ops=tsy_ops,
        all_ops=all_ops,
        buybacks=buybacks,
        auctions=auctions,
        coupon_announce=ann,
    )


def common_excluded(zn: pd.DataFrame, cal: Calendars) -> tuple[BoolArray, dict[str, int]]:
    """Common session exclusions on the ZN session calendar (ruling 5)."""
    days = zn.index.to_numpy()
    dlist = [from_eday(k) for k in days]
    lo, hi = dlist[0], dlist[-1]
    hol = federal_holidays(lo - timedelta(days=7), hi + timedelta(days=7))
    sessions_rth = {from_eday(k) for k, n in zip(days, zn["rth_bars"], strict=True) if n > 0}
    closure: set[date] = set(hol)
    cur = lo
    while cur <= hi:
        if cur.weekday() < 5 and cur not in sessions_rth:
            closure.add(cur)
        cur += timedelta(days=1)
    sifma = set().union(*(sifma_early_closes(y) for y in range(lo.year, hi.year + 1)))
    early_bars = {
        from_eday(k)
        for k, s, same in zip(days, zn["last_sec"], zn["last_same_day"], strict=True)
        if (not same) or s < EARLY_CLOSE_SEC
    }
    dq = {date.fromisoformat(x) for x in DQ_DAYS}

    def next_weekday(d: date) -> date:
        n = d + timedelta(days=1)
        while n.weekday() >= 5:
            n += timedelta(days=1)
        return n

    reasons = {"fomc": 0, "early_close": 0, "closure_eve": 0, "on_closure": 0, "data_quality": 0}
    out = np.zeros(len(days), dtype=bool)
    for i, d in enumerate(dlist):
        flags = {
            "fomc": eday(d) in cal.fomc_sched,
            "early_close": d in sifma or d in early_bars,
            "closure_eve": next_weekday(d) in closure,
            "on_closure": d in hol,
            "data_quality": d in dq,
        }
        for k, v in flags.items():
            reasons[k] += int(v)
        out[i] = any(flags.values())
    return out, reasons


# ---------------------------------------------------------------------------------------------
# Signal arithmetic (pure)
# ---------------------------------------------------------------------------------------------


def bp(p_from: FloatArray, p_to: FloatArray, dur: float) -> FloatArray:
    """Yield-bp equivalent of a long price move from ``p_from`` to ``p_to`` (ruling 3)."""
    return (np.asarray(p_to) / np.asarray(p_from) - 1.0) * 1e4 / dur


def prev_sd(s: FloatArray, hist_ok: BoolArray, n: int = Z_N) -> FloatArray:
    """Sd (ddof 1) of the previous ``n`` values with ``hist_ok`` and finite s, today excluded."""
    s = np.asarray(s, dtype=float)
    valid = np.asarray(hist_ok, dtype=bool) & np.isfinite(s)
    vals = s[valid]
    roll = pd.Series(vals).rolling(n).std(ddof=1).to_numpy() if vals.size else np.zeros(0)
    count_before = np.cumsum(valid) - valid.astype(np.int64)
    out = np.full(s.size, np.nan)
    ok = count_before >= n
    out[ok] = roll[count_before[ok] - 1]
    return out


def zscore(s: FloatArray, hist_ok: BoolArray, n: int = Z_N) -> FloatArray:
    """S divided by the sd of the previous ``n`` eligible values (ruling 4)."""
    sd = prev_sd(s, hist_ok, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.asarray(s, dtype=float) / sd
    z[~np.isfinite(z)] = np.nan
    return z


def resid_z(s: FloatArray, m: FloatArray, hist_ok: BoolArray) -> tuple[FloatArray, FloatArray]:
    """SETREV-1 S2: residual of s on m from the previous 250 sessions and its z (ruling 9)."""
    s = np.asarray(s, dtype=float)
    m = np.asarray(m, dtype=float)
    valid = np.asarray(hist_ok, dtype=bool) & np.isfinite(s) & np.isfinite(m)
    idx = np.flatnonzero(valid)
    e_out = np.full(s.size, np.nan)
    z_out = np.full(s.size, np.nan)
    for i in range(s.size):
        if not (np.isfinite(s[i]) and np.isfinite(m[i])):
            continue
        prev = idx[idx < i]
        if prev.size < RESID_N:
            continue
        win = prev[-RESID_N:]
        x, y = m[win], s[win]
        xm, ym = x.mean(), y.mean()
        vx = float(((x - xm) ** 2).sum())
        b = float(((x - xm) * (y - ym)).sum() / vx) if vx > 0 else 0.0
        a = ym - b * xm
        last60 = prev[-Z_N:]
        r60 = s[last60] - a - b * m[last60]
        sd = float(np.std(r60, ddof=1))
        e = s[i] - a - b * m[i]
        e_out[i] = e
        if sd > 0:
            z_out[i] = e / sd
    return e_out, z_out


def fade_trades(
    z: FloatArray, take: BoolArray, entry: FloatArray, exit_: FloatArray, dur: float
) -> tuple[BoolArray, FloatArray, FloatArray]:
    """Trades where |z| >= 2 on ``take`` days: position -sign(z), gross bp (rulings 3, 4).

    Returns:
        ``(mask, position, gross_bp)`` over the input rows; position and gross are NaN off-trade.
    """
    z = np.asarray(z, dtype=float)
    ok = (
        np.asarray(take, dtype=bool)
        & np.isfinite(z)
        & (np.abs(z) >= Z_MIN)
        & np.isfinite(entry)
        & np.isfinite(exit_)
    )
    pos = np.where(ok, -np.sign(z), np.nan)
    gross = np.where(ok, pos * bp(entry, exit_, dur), np.nan)
    return ok, pos, gross


# ---------------------------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Costs:
    """desk-v1 order cost at USD 3k DV01 per root (never printed)."""

    order_bp: Mapping[str, float]

    def round_trip(self, legs: Sequence[str]) -> float:
        """desk-v1 round trip of a trade with one 3k leg per root in ``legs`` (bp)."""
        return sum(2.0 * self.order_bp[r] for r in legs)


def load_costs() -> Costs:
    """desk-v1 at 3k via ``ustalpha.eval.desk_cost`` (ruling 14)."""
    extract = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    full = desk_cost.load()  # the private desk-v1 table: the only source for UB and TN
    for r in DURATION:
        if r in extract and not math.isclose(
            extract[r].order_cost_bp(K_DV01), full[r].order_cost_bp(K_DV01)
        ):
            msg = f"desk-v1 copies disagree for {r}"
            raise ValueError(msg)
    return Costs(order_bp={r: full[r].order_cost_bp(K_DV01) for r in DURATION})


def tick_stress_bp(root: str, entry_px: FloatArray) -> FloatArray:
    """One tick per side plus USD 1.25 per contract per side, round trip, bp (ruling 14)."""
    px = np.asarray(entry_px, dtype=float)
    dur = DURATION[root]
    tick_bp = TICK[root] / px * 1e4 / dur
    fee_bp = FEE_USD_SIDE / (px * POINT_USD * dur * 1e-4)
    return 2.0 * (tick_bp + fee_bp)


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


def floored_t(x: FloatArray) -> tuple[float, float]:
    """T of the mean with SE = max(iid, NW10, NW21) (ruling 15); returns (t, se)."""
    x = np.asarray(x, dtype=float)
    if x.size < 3 or not np.any(x):
        return float("nan"), float("nan")
    se = max(float(np.std(x, ddof=1)) / math.sqrt(x.size), *(nw_se(x, k) for k in NW_LAGS))
    return (float(x.mean() / se) if se > 0 else float("nan")), se


def iid_t(x: FloatArray) -> float:
    """Per-trade iid t."""
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return float("nan")
    sd = float(np.std(x, ddof=1))
    return float(x.mean() / (sd / math.sqrt(x.size))) if sd > 0 else float("nan")


def p_two(t: float) -> float:
    """Two-sided normal p-value."""
    if not math.isfinite(t):
        return float("nan")
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(((p if math.isfinite(p) else 1.0, k) for k, p in ps.items()))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Per-trade outcomes of one arm."""

    day: IntArray
    pos: FloatArray
    gross: FloatArray
    net: FloatArray
    stress_net: FloatArray
    round_trip: float


def daily_series(tr: Trades, cal: IntArray, col: str = "net") -> FloatArray:
    """Net (or gross) P&L summed per calendar session, zero on no-trade sessions."""
    vals = getattr(tr, col)
    out = np.zeros(cal.size)
    if tr.day.size:
        idx = np.searchsorted(cal, tr.day)
        if np.any(idx >= cal.size) or np.any(cal[np.minimum(idx, cal.size - 1)] != tr.day):
            msg = "trade day not on the calendar"
            raise ValueError(msg)
        np.add.at(out, idx, vals)
    return out


def subset(tr: Trades, mask: BoolArray) -> Trades:
    """Trades restricted to ``mask``."""
    return Trades(
        day=tr.day[mask],
        pos=tr.pos[mask],
        gross=tr.gross[mask],
        net=tr.net[mask],
        stress_net=tr.stress_net[mask],
        round_trip=tr.round_trip,
    )


def finite(x: float) -> float | None:
    """Rounded float or None when not finite (kept out of trials)."""
    return round(float(x), 6) if math.isfinite(float(x)) else None


def window_stats(tr: Trades, cal: IntArray) -> dict[str, Any]:
    """Every per-window aggregate of one arm (ruling 15)."""
    n = int(tr.day.size)
    daily = daily_series(tr, cal)
    t_nw, _ = floored_t(daily)
    years = np.array([from_eday(k).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {
        "trades": n,
        "sessions": int(cal.size),
        "gross_bp_per_trade": finite(tr.gross.mean()) if n else None,
        "net_bp_per_trade": finite(tr.net.mean()) if n else None,
        "stress_net_bp_per_trade": finite(tr.stress_net.mean()) if n else None,
        "round_trip_bp_desk": None,  # filled by caller in relative form only
        "gross_over_round_trip": finite(tr.gross.mean() / tr.round_trip) if n else None,
        "net_sum_bp": finite(tr.net.sum()),
        "daily_net_nw_t": finite(t_nw),
        "trade_net_iid_t": finite(iid_t(tr.net)),
        "trade_gross_iid_t": finite(iid_t(tr.gross)),
        "stress_daily_nw_t": finite(floored_t(daily_series(tr, cal, "stress_net"))[0]),
        "hit_rate": finite(float(np.mean(tr.net > 0))) if n else None,
        "net_sd_bp": finite(float(np.std(tr.net, ddof=1))) if n > 1 else None,
        "long_trades": int(np.sum(tr.pos > 0)),
        "short_trades": int(np.sum(tr.pos < 0)),
        "long_net_bp_per_trade": finite(tr.net[tr.pos > 0].mean()) if np.any(tr.pos > 0) else None,
        "short_net_bp_per_trade": (
            finite(tr.net[tr.pos < 0].mean()) if np.any(tr.pos < 0) else None
        ),
    }
    out.pop("round_trip_bp_desk")
    total = float(tr.net.sum())
    top5 = float(np.sort(tr.net)[::-1][:BEST_N].sum()) if n else 0.0
    out["top5_trade_share_of_net"] = finite(top5 / total) if n and total != 0 else None
    by_year: dict[str, Any] = {}
    for y in sorted(set(years.tolist())):
        m = years == y
        by_year[str(y)] = {
            "trades": int(m.sum()),
            "net_bp_per_trade": finite(tr.net[m].mean()),
            "net_sum_bp": finite(tr.net[m].sum()),
        }
    out["by_year"] = by_year
    shares = (
        [float(tr.net[years == y].sum()) / total for y in set(years.tolist())]
        if (n and total > 0)
        else []
    )
    out["max_year_share_of_net"] = finite(max(shares)) if shares else None
    # without the five best sessions
    if n:
        dsum = pd.Series(tr.net).groupby(tr.day).sum()
        best = set(dsum.sort_values(ascending=False).index[:BEST_N].tolist())
        rest = np.array([d not in best for d in tr.day])
        out["net_ex_best5_sessions_bp_per_trade"] = (
            finite(tr.net[rest].mean()) if rest.any() else None
        )
        out["net_ex_best5_sessions_sum_bp"] = finite(tr.net[rest].sum())
    return out


def split_windows(tr: Trades, cal_all: IntArray) -> dict[str, tuple[Trades, IntArray]]:
    """Trades and the session calendar of each window."""
    out: dict[str, tuple[Trades, IntArray]] = {}
    for name, (lo, hi) in WINDOWS.items():
        cm = (cal_all >= eday(lo)) & (cal_all <= eday(hi))
        tm = (tr.day >= eday(lo)) & (tr.day <= eday(hi))
        out[name] = (subset(tr, tm), cal_all[cm])
    return out


def subperiods(tr: Trades) -> dict[str, Any]:
    """Development sub-period means."""
    years = np.array([from_eday(k).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        m = (years >= a) & (years <= b) & (tr.day <= eday(WINDOWS["development"][1]))
        out[name] = {
            "trades": int(m.sum()),
            "net_bp_per_trade": finite(tr.net[m].mean()) if m.any() else None,
        }
    return out


def l0_gate(dev: Mapping[str, Any], subs: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gate on development (ruling 16)."""
    n = int(dev["trades"])
    net = dev["net_bp_per_trade"]
    sd = dev["net_sd_bp"]
    gross_ratio = dev["gross_over_round_trip"]
    t = dev["daily_net_nw_t"]
    n_val = n / DEV_YEARS * 4.0
    mde = 2.0 * sd / math.sqrt(n_val) if (sd is not None and n_val > 0) else None
    pos_sub = sum(
        1 for v in subs.values() if v["net_bp_per_trade"] is not None and v["net_bp_per_trade"] > 0
    )
    rules = {
        "dev_trades_ge_100": n >= MIN_DEV_TRADES,
        "nw_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos_sub >= 2,
        "gross_ge_3x_round_trip": gross_ratio is not None and gross_ratio >= GROSS_MULTIPLE,
        "val_mde_le_dev_net": mde is not None and net is not None and mde <= net,
    }
    return {
        "rules": rules,
        "validation_mde_bp_per_trade": finite(mde) if mde else None,
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(stats: Mapping[str, Mapping[str, Any]], corr_eom: float) -> dict[str, Any]:
    """Book admission checks (ruling 17)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    rules = {
        "dev_net_gt_0": pos(dev["net_bp_per_trade"]),
        "val_net_gt_0": pos(val["net_bp_per_trade"]),
        "dev_nw_t_ge_1": dev["daily_net_nw_t"] is not None and dev["daily_net_nw_t"] >= ADMIT_T,
        "dev_ex_best5_gt_0": pos(dev.get("net_ex_best5_sessions_sum_bp")),
        "val_ex_best5_gt_0": pos(val.get("net_ex_best5_sessions_sum_bp")),
        "dev_max_year_share_le_40pct": (
            dev["max_year_share_of_net"] is not None
            and dev["max_year_share_of_net"] <= ADMIT_DEV_SHARE
        ),
        "val_max_year_share_le_60pct": (
            val["max_year_share_of_net"] is not None
            and val["max_year_share_of_net"] <= ADMIT_VAL_SHARE
        ),
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_eom) and abs(corr_eom) < ADMIT_CORR,
        "recent_net_gt_0": pos(rec["net_bp_per_trade"]),
    }
    return {
        "rules": rules,
        "corr_eom1_dev_val": finite(corr_eom),
        "book_candidate": all(rules.values()),
    }


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either is constant)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


# ---------------------------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Loaded:
    """Per-root session tables, 15:00 marks and raw SWEEP-1 events."""

    tables: dict[str, pd.DataFrame]
    marks: dict[str, pd.DataFrame]
    sweeps: dict[str, pd.DataFrame]
    max_day: int


def load_all(roots: Sequence[str], sweep_roots: Sequence[str]) -> Loaded:
    """One pass per root and year (rulings 1, 2, 13, 19)."""
    tables: dict[str, pd.DataFrame] = {}
    marks: dict[str, pd.DataFrame] = {}
    sweeps: dict[str, pd.DataFrame] = {}
    max_day = 0
    for root in roots:
        rolls = load_rolls(root)
        t_parts: list[pd.DataFrame] = []
        m_parts: list[pd.DataFrame] = []
        s_parts: list[pd.DataFrame] = []
        state = SweepState(hist=deque(maxlen=SWEEP_HIST))
        first = TN_START.year if root == "TN" else FIRST_YEAR  # older TN is another contract
        for year in range(first, LAST_YEAR + 1):
            tape, mk = year_pass(root, year, rolls)
            if tape.days.size:
                max_day = max(max_day, int(tape.days.max()))
            t_parts.append(session_table(tape))
            m_parts.append(mk)
            if root in sweep_roots:
                s_parts.append(sweep_year(tape, state))
            print(f"loaded {root} {year}: {len(tape.days)} sessions", file=sys.stderr)
        tables[root] = pd.concat(t_parts).sort_index()
        marks[root] = pd.concat(m_parts).sort_index()
        if root in sweep_roots:
            sweeps[root] = pd.concat([p for p in s_parts if len(p)], ignore_index=True)
    check_sealed([max_day])
    return Loaded(tables=tables, marks=marks, sweeps=sweeps, max_day=max_day)


def aligned(tab: pd.DataFrame, cal: IntArray, col: str) -> FloatArray:
    """Column of a root's session table on the ZN calendar (NaN where missing)."""
    return np.asarray(tab[col].reindex(cal).to_numpy(dtype=float), dtype=float)


def make_trades(
    cal: IntArray,
    ok: BoolArray,
    pos: FloatArray,
    gross: FloatArray,
    stress_rt: FloatArray,
    rt: float,
) -> Trades:
    """Trades from row masks over the calendar."""
    return Trades(
        day=cal[ok],
        pos=pos[ok],
        gross=gross[ok],
        net=gross[ok] - rt,
        stress_net=gross[ok] - stress_rt[ok],
        round_trip=rt,
    )


def eom_proxy(cal: IntArray, zn: pd.DataFrame, marks: pd.DataFrame) -> FloatArray:
    """EOM-1 proxy daily gross bp (ruling 18)."""
    from_end, _ = month_ranks(cal)
    p_today = aligned(zn, cal, "1500")
    iid = zn["iid"].reindex(cal).to_numpy()
    out = np.zeros(cal.size)
    mk = marks["p1500"]
    for i in range(1, cal.size):
        if from_end[i] > 2 or not np.isfinite(p_today[i]) or not np.isfinite(iid[i]):
            continue
        key = (int(cal[i - 1]), int(iid[i]))
        if key in mk.index:
            out[i] = bp(np.array([float(mk.loc[key])]), np.array([p_today[i]]), DURATION["ZN"])[0]
    return out


def run() -> dict[str, Any]:
    """Screen every arm and return the results dictionary."""
    costs = load_costs()
    cal_ev = load_calendars()
    roots = ("ZN", "ZF", "UB", "ZB", "TN")
    data = load_all(roots, sweep_roots=("ZN", "ZF"))
    es = es_table()
    check_sealed(es.index.to_numpy())
    zn = data.tables["ZN"]
    zn = zn.loc[zn["rth_bars"] > 0]
    cal = zn.index.to_numpy().astype(np.int64)
    cal = cal[(cal >= eday(WINDOWS["development"][0])) & (cal <= eday(WINDOWS["recent"][1]))]
    common, reasons = common_excluded(zn.loc[cal], cal_ev)
    from_end, from_start = month_ranks(cal)
    eom4 = from_end <= 3
    month_edge = (from_end <= 1) | (from_start == 0)
    tabs = data.tables
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "latest_session_loaded": from_eday(data.max_day).isoformat(),
        "sessions_on_calendar": int(cal.size),
        "common_exclusion_counts": reasons,
        "common_excluded_sessions": int(common.sum()),
        "cards": {},
    }
    arms: dict[str, dict[str, Trades]] = {}

    def px(root: str, col: str) -> FloatArray:
        return aligned(tabs[root], cal, col)

    def outright(
        root: str, take: BoolArray, z: FloatArray, entry_col: str, exit_col: str
    ) -> Trades:
        e, x = px(root, entry_col), px(root, exit_col)
        ok, pos, gross = fade_trades(z, take, e, x, DURATION[root])
        stress = np.where(ok, tick_stress_bp(root, e), np.nan)
        return make_trades(cal, ok, pos, gross, stress, costs.round_trip([root]))

    # ---------------- SETREV-1 ----------------
    set_elig = ~common & ~eom4
    s_zn = bp(px("ZN", "1455"), px("ZN", "145959"), DURATION["ZN"])
    z_zn = zscore(s_zn, set_elig)
    sr: dict[str, Trades] = {}
    sr["H1"] = outright("ZN", set_elig, z_zn, "150030", "1515")
    s_ub = bp(px("UB", "1455"), px("UB", "145959"), DURATION["UB"])
    sr["S1_UB"] = outright("UB", set_elig, zscore(s_ub, set_elig), "150030", "1515")
    # S2: residual on the day's move
    iid_zn = zn["iid"].reindex(cal).to_numpy()
    mk = data.marks["ZN"]["p1500"]
    prev_px = np.full(cal.size, np.nan)
    for i in range(1, cal.size):
        key = (int(cal[i - 1]), int(iid_zn[i]))
        if key in mk.index:
            prev_px[i] = float(mk.loc[key])
    m_day = bp(prev_px, px("ZN", "1455"), DURATION["ZN"])
    e_res, z_res = resid_z(s_zn, m_day, set_elig)
    del e_res
    sr["S2_resid"] = outright("ZN", set_elig, z_res, "150030", "1515")
    for col, name in (("1505", "R_exit1505"), ("1530", "R_exit1530"), ("1600", "R_exit1600")):
        sr[name] = outright("ZN", set_elig, z_zn, "150030", col)
    sr["R_lat5"] = outright("ZN", set_elig, z_zn, "150005", "1515")
    sr["R_lat60"] = outright("ZN", set_elig, z_zn, "1501", "1515")
    sr["R_monthend"] = outright("ZN", ~common & eom4, z_zn, "150030", "1515")
    expiries = option_expiry_fridays(cal.tolist())
    on_exp = np.isin(sr["H1"].day, np.array(sorted(expiries), dtype=np.int64))
    sr["R_optexp"] = subset(sr["H1"], on_exp)
    # spreads
    for long_r, short_r, name in (("UB", "ZB", "R_spread_UB_ZB"), ("TN", "ZN", "R_spread_TN_ZN")):
        sl = bp(px(long_r, "1455"), px(long_r, "145959"), DURATION[long_r])
        ss = bp(px(short_r, "1455"), px(short_r, "145959"), DURATION[short_r])
        spread_ok = set_elig.copy()
        if "TN" in (long_r, short_r):
            spread_ok &= cal >= eday(TN_START)
        s_sp = sl - ss
        z_sp = zscore(s_sp, spread_ok)
        el, xl = px(long_r, "150030"), px(long_r, "1515")
        es_, xs = px(short_r, "150030"), px(short_r, "1515")
        ok = (
            spread_ok
            & np.isfinite(z_sp)
            & (np.abs(z_sp) >= Z_MIN)
            & np.isfinite(el)
            & np.isfinite(xl)
            & np.isfinite(es_)
            & np.isfinite(xs)
        )
        pos = np.where(ok, -np.sign(z_sp), np.nan)
        gross = np.where(
            ok, pos * (bp(el, xl, DURATION[long_r]) - bp(es_, xs, DURATION[short_r])), np.nan
        )
        stress = np.where(ok, tick_stress_bp(long_r, el) + tick_stress_bp(short_r, es_), np.nan)
        sr[name] = make_trades(cal, ok, pos, gross, stress, costs.round_trip([long_r, short_r]))
    arms["SETREV-1"] = sr

    # ---------------- CLOSE16-1 ----------------
    late_ops = {d for d, t in cal_ev.tsy_ops + cal_ev.buybacks if t > hms(15, 30)}
    ops_late = np.isin(cal, np.array(sorted(late_ops), dtype=np.int64))
    c16_elig = ~common & ~month_edge & ~ops_late
    s16 = bp(px("ZN", "1555"), px("ZN", "155959"), DURATION["ZN"])
    z16 = zscore(s16, c16_elig)
    cr: dict[str, Trades] = {}
    cr["H1"] = outright("ZN", c16_elig, z16, "160030", "1645")
    es_s = np.log(
        es["es1600"].reindex(cal).to_numpy(dtype=float)
        / es["es1550"].reindex(cal).to_numpy(dtype=float)
    )
    z_es = zscore(es_s, c16_elig)
    es_ok = np.isfinite(z_es) & (np.abs(z_es) >= Z_MIN)
    cr["S1_ES"] = outright("ZN", c16_elig & es_ok, z16, "160030", "1645")
    s16_ub = bp(px("UB", "1555"), px("UB", "155959"), DURATION["UB"])
    cr["S2_UB"] = outright("UB", c16_elig, zscore(s16_ub, c16_elig), "160030", "1645")
    cr["R_monthend"] = outright("ZN", ~common & month_edge & ~ops_late, z16, "160030", "1645")
    cr["R_exit1615"] = outright("ZN", c16_elig, z16, "160030", "1615")
    cr["R_exit1659"] = outright("ZN", c16_elig, z16, "160030", "1659")
    arms["CLOSE16-1"] = cr
    results["close16_ops_after_1530_sessions"] = int(ops_late.sum())

    # ---------------- LDNFIX-1 ----------------
    lsec = london_clock_sec(cal)
    mismatch = lsec == hms(12, 0)
    if not np.all((lsec == hms(11, 0)) | mismatch):
        msg = "London 16:00 is neither 11:00 nor 12:00 New York"
        raise ValueError(msg)
    ops_near = np.zeros(cal.size, dtype=bool)
    ops_by_day: dict[int, list[int]] = {}
    for d, t in cal_ev.tsy_ops:
        ops_by_day.setdefault(d, []).append(t)
    for i, d in enumerate(cal):
        ops_near[i] = any(abs(t - int(lsec[i])) <= 600 for t in ops_by_day.get(int(d), []))
    announce = np.isin(cal, np.array(sorted(cal_ev.coupon_announce), dtype=np.int64))
    bb_2024 = np.isin(
        cal,
        np.array(
            sorted({d for d, _ in cal_ev.buybacks if d >= eday(date(2024, 5, 1))}), dtype=np.int64
        ),
    )
    ldn_elig = ~common & ~month_edge & ~ops_near & ~announce & ~bb_2024
    results["ldnfix_exclusions"] = {
        "ops_within_10min": int(ops_near.sum()),
        "coupon_announcement": int(announce.sum()),
        "buyback_2024": int(bb_2024.sum()),
        "mismatch_sessions": int(mismatch.sum()),
    }
    lr: dict[str, Trades] = {}

    def ldn_cols(
        root: str, clock11: BoolArray
    ) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
        def pick(c11: str, c12: str) -> FloatArray:
            return np.where(clock11, px(root, c11), px(root, c12))

        return (
            pick("1055", "1155"),
            pick("1100", "1200"),
            pick("110030", "120030"),
            pick("1130", "1230"),
        )

    for root, name in (("ZN", "H1"), ("ZF", "S1_ZF")):
        p0, p1, pe, px_ = ldn_cols(root, ~mismatch)
        s_l = bp(p0, p1, DURATION[root])
        z_l = zscore(s_l, ldn_elig)
        ok, pos, gross = fade_trades(z_l, ldn_elig, pe, px_, DURATION[root])
        stress = np.where(ok, tick_stress_bp(root, pe), np.nan)
        lr[name] = make_trades(cal, ok, pos, gross, stress, costs.round_trip([root]))
    lr["S2_true12_mismatch"] = subset(lr["H1"], np.isin(lr["H1"].day, cal[mismatch]))
    all11 = np.ones(cal.size, dtype=bool)
    p0, p1, pe, px_ = ldn_cols("ZN", all11)
    z11 = zscore(bp(p0, p1, DURATION["ZN"]), ldn_elig)
    ok, pos, gross = fade_trades(z11, ldn_elig & mismatch, pe, px_, DURATION["ZN"])
    stress = np.where(ok, tick_stress_bp("ZN", pe), np.nan)
    lr["S2_fixed11_mismatch"] = make_trades(cal, ok, pos, gross, stress, costs.round_trip(["ZN"]))
    arms["LDNFIX-1"] = lr

    # ---------------- SWEEP-1 ----------------
    sw: dict[str, Trades] = {}
    win_by_day: dict[int, list[int]] = {}
    for d, t in cal_ev.auctions + cal_ev.all_ops + cal_ev.fomc_unsched:
        win_by_day.setdefault(d, []).append(t)
    elig_days = set(cal[~common].tolist())
    sweep_counts: dict[str, Any] = {}
    for root, name in (("ZN", "H1"), ("ZF", "S1_ZF")):
        ev = data.sweeps[root]
        n_raw = len(ev)
        ev = ev.loc[ev["day"].isin(elig_days)]
        n_sess = len(ev)
        sec = ev["sec"].to_numpy()
        blanket = (
            (np.abs(sec - hms(8, 30)) <= NEWS_S)
            | (np.abs(sec - hms(10, 0)) <= NEWS_S)
            | ((sec >= hms(14, 55)) & (sec <= hms(15, 5)))
            | ((sec >= hms(18, 0)) & (sec <= hms(18, 5)))
        )
        dated = np.array(
            [
                any(abs(s - t) <= NEWS_S for t in win_by_day.get(int(d), []))
                for d, s in zip(ev["day"], sec, strict=True)
            ],
            dtype=bool,
        )
        ev = ev.loc[~blanket & ~dated]
        n_news = len(ev)
        ev = ev.loc[greedy_gap(ev["t"].to_numpy())].reset_index(drop=True)
        sweep_counts[root] = {
            "raw_events": n_raw,
            "after_session_exclusions": n_sess,
            "after_news_windows": n_news,
            "after_30min_rule": len(ev),
        }
        days = ev["day"].to_numpy().astype(np.int64)
        pos_all = -ev["sign"].to_numpy()
        variants = [("entry5", name)] + ([("entry60", "S2_lat60")] if root == "ZN" else [])
        for entry_col, arm in variants:
            e = ev[entry_col].to_numpy()
            x = ev["exit"].to_numpy()
            ok = np.isfinite(e) & np.isfinite(x)
            gross = pos_all[ok] * bp(e[ok], x[ok], DURATION[root])
            rt = costs.round_trip([root])
            sw[arm] = Trades(
                day=days[ok],
                pos=pos_all[ok],
                gross=gross,
                net=gross - rt,
                stress_net=gross - tick_stress_bp(root, e[ok]),
                round_trip=rt,
            )
    results["sweep_event_counts"] = sweep_counts
    arms["SWEEP-1"] = sw

    # ---------------- statistics ----------------
    eom = eom_proxy(cal, zn.loc[cal], data.marks["ZN"])
    dv = (cal >= eday(WINDOWS["development"][0])) & (cal <= eday(WINDOWS["validation"][1]))
    h1_daily: dict[str, FloatArray] = {}
    for card, card_arms in arms.items():
        cres: dict[str, Any] = {"arms": {}}
        for arm, tr in card_arms.items():
            wins = split_windows(tr, cal)
            st = {w: window_stats(t, c) for w, (t, c) in wins.items()}
            entry: dict[str, Any] = {
                "windows": st,
                "subperiods": subperiods(wins["development"][0]),
            }
            daily_all = daily_series(tr, cal)
            entry["corr_eom1_proxy"] = {
                w: finite(
                    corr(
                        daily_all[(cal >= eday(lo)) & (cal <= eday(hi))],
                        eom[(cal >= eday(lo)) & (cal <= eday(hi))],
                    )
                )
                for w, (lo, hi) in WINDOWS.items()
            }
            if arm == "H1":
                h1_daily[card] = daily_all
                entry["l0"] = l0_gate(st["development"], entry["subperiods"])
                entry["admission"] = admission(st, corr(daily_all[dv], eom[dv]))
            cres["arms"][arm] = entry
        sec_ps: dict[str, float] = {}
        for a, v in cres["arms"].items():
            if a.startswith("S"):
                t_dev = v["windows"]["development"]["daily_net_nw_t"]
                sec_ps[a] = p_two(float("nan") if t_dev is None else float(t_dev))
        cres["holm_secondaries_dev"] = {k: finite(v) for k, v in holm(sec_ps).items()}
        results["cards"][card] = cres

    corr_out: dict[str, Any] = {}
    clock_cards = ("SETREV-1", "CLOSE16-1", "LDNFIX-1")
    for w, (lo, hi) in WINDOWS.items():
        m = (cal >= eday(lo)) & (cal <= eday(hi))
        pairs: dict[str, Any] = {}
        for i, a in enumerate(clock_cards):
            for b in clock_cards[i + 1 :]:
                pairs[f"{a}~{b}"] = finite(corr(h1_daily[a][m], h1_daily[b][m]))
        for a in (*clock_cards, "SWEEP-1"):
            pairs[f"{a}~EOM-1proxy"] = finite(corr(h1_daily[a][m], eom[m]))
        corr_out[w] = pairs
    results["correlations_daily_net_h1"] = corr_out
    results["eom1_proxy"] = {
        w: {"mean_daily_gross_bp": finite(eom[(cal >= eday(lo)) & (cal <= eday(hi))].mean())}
        for w, (lo, hi) in WINDOWS.items()
    }
    results["option_expiry_fridays"] = len(expiries)
    return results


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only; no nulls)."""
    rows: list[dict[str, Any]] = []
    metrics = (
        ("trades", "trades", "count"),
        ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
        ("net_bp_per_trade", "net_bp_per_trade", "bp"),
        ("daily_net_nw_t", "daily_net_nw_t", "t"),
        ("trade_net_iid_t", "trade_net_iid_t", "t"),
        ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
        ("stress_net_bp_per_trade", "stress_net_bp_per_trade", "bp"),
        ("long_net_bp_per_trade", "long_net_bp_per_trade", "bp"),
        ("short_net_bp_per_trade", "short_net_bp_per_trade", "bp"),
        ("top5_trade_share_of_net", "top5_share", "ratio"),
    )
    for card, cres in res["cards"].items():
        for arm, entry in cres["arms"].items():
            hyp = arm.split("_")[0]
            cid = f"{card}/{hyp}/{'base' if arm == 'H1' else arm.removeprefix(hyp + '_')}"
            for w, st in entry["windows"].items():
                n = int(st["trades"])
                for key, metric, unit in metrics:
                    v = st.get(key)
                    if v is None:
                        continue
                    rows.append(
                        {
                            "candidate_id": cid,
                            "run_id": RUN_ID,
                            "sample": w,
                            "metric": metric,
                            "value": float(v),
                            "unit": unit,
                            "n_obs": n,
                            "cost_id": COST_ID,
                            "code": code,
                            "status": "ok",
                            "note": f"L0 batch 31 screen B, {card} {arm}",
                        }
                    )
                c = entry["corr_eom1_proxy"].get(w)
                if c is not None:
                    rows.append(
                        {
                            "candidate_id": cid,
                            "run_id": RUN_ID,
                            "sample": w,
                            "metric": "corr_eom1_proxy",
                            "value": float(c),
                            "unit": "corr",
                            "n_obs": int(st["sessions"]),
                            "cost_id": COST_ID,
                            "code": code,
                            "status": "ok",
                            "note": "daily net vs EOM-1 proxy",
                        }
                    )
            if "l0" in entry:
                n_dev = int(entry["windows"]["development"]["trades"])
                rows.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": "development",
                        "metric": "l0_pass",
                        "value": float(entry["l0"]["pass"]),
                        "unit": "pass",
                        "n_obs": n_dev,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": json.dumps(entry["l0"]["rules"]),
                    }
                )
                n_val = int(entry["windows"]["validation"]["trades"])
                rows.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": "validation",
                        "metric": "book_candidate",
                        "value": float(entry["admission"]["book_candidate"]),
                        "unit": "pass",
                        "n_obs": n_val,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": json.dumps(entry["admission"]["rules"]),
                    }
                )
                n_rec = int(entry["windows"]["recent"]["trades"])
                rows.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": "recent",
                        "metric": "recent_net_gt_0",
                        "value": float(entry["admission"]["rules"]["recent_net_gt_0"]),
                        "unit": "pass",
                        "n_obs": n_rec,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": "batch 31 recent rule",
                    }
                )
    return rows


def main() -> None:
    """Run the screen and write results.json and trials.jsonl."""
    script = Path(__file__).resolve()
    code = hashlib.sha256(script.read_bytes()).hexdigest()
    res = run()
    res["code_sha256"] = code
    (OUT / "results.json").write_text(json.dumps(res, indent=1, sort_keys=False) + "\n")
    rows = trial_rows(res, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} trial rows", file=sys.stderr)


if __name__ == "__main__":
    main()
