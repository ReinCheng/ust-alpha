# ruff: noqa: PLR0915, PD010, PD013
"""L0 batch 39 screen A (Claude): ISSLOCK-1, corporate bond supply days and rate-lock selling.

Binding: ``research/signals/L0/batch_2026-12-09_b39_isslock.md``, the common rules of
``batch_2026-12-08_b31_clocks.md`` and book admission of ``batch_2026-12-07_b16_sleeves.md``. The
numbered rulings are in ``REPORT.md`` (written before any return was computed). Run from the
worktree root::

    uv run --locked python research/signals/L0/claude/b39a/run_b39a.py

Reads ``data/supply/edgar_prospectus_filings.csv`` (rows dated before 2025-01-01 only),
``data/norm/v1/ohlcv-1m`` (ZN, ZF) for partition years up to 2024 filtered on
``session_date < 2025-01-01`` before loading, and ZN ``ohlcv-1s`` for two years (a clock check).
Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level,
no company, no trade ledger, no cost parameter.
"""

import hashlib
import json
import math
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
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
from dateutil.easter import easter
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.windows import index_dates

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 39 screen A (Claude); rulings in L0/claude/b39a/REPORT.md; ISSLOCK-1"
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
ZN_START: Final = date(2010, 6, 7)
FILINGS: Final = DATA_DIR / "supply" / "edgar_prospectus_filings.csv"
FILING_START: Final = date(2009, 1, 1)
KEPT_FORMS: Final = frozenset({"424B2", "424B3", "424B5", "FWP"})
SHELF_DAYS: Final = 91
SHELF_MAX: Final = 50
HIST_N: Final = 250
HEAVY_Q: Final = 0.8
DECISION_K: Final = 3.0
DURATION: Final[dict[str, float]] = {"ZF": 4.5, "ZN": 6.3}
TICK: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
STALE_S: Final = 300
NS: Final = 1_000_000_000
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
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
DQ_DAYS: Final = frozenset(
    {date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30)}
)
CHECK_1S_YEARS: Final = (2012, 2021)
SEALED_MAX: list[date] = []  # latest date loaded from any source (seal evidence)


def hms(text: str) -> int:
    """Seconds after New York midnight of ``"HH:MM"``."""
    t = time.fromisoformat(text)
    return t.hour * 3600 + t.minute * 60 + t.second


CLOCKS: Final[dict[str, int]] = {
    k: hms(v)
    for k, v in {
        "0820": "08:20",
        "0825": "08:25",
        "1030": "10:30",
        "1230": "12:30",
        "1400": "14:00",
        "1500": "15:00",
        "1700": "17:00",
    }.items()
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One registered arm: root, entry and exit clock, side (+1 long, -1 short)."""

    cid: str
    root: str
    t_in: str
    t_out: str
    side: float


ARMS: Final[tuple[Arm, ...]] = (
    Arm(cid="ISSLOCK-1/H1/zn-pre", root="ZN", t_in="1030", t_out="1230", side=-1.0),
    Arm(cid="ISSLOCK-1/S1/zn-post", root="ZN", t_in="1400", t_out="1500", side=1.0),
    Arm(cid="ISSLOCK-1/S2/zf-pre", root="ZF", t_in="1030", t_out="1230", side=-1.0),
    Arm(cid="ISSLOCK-1/S3/zn-day", root="ZN", t_in="0825", t_out="1500", side=-1.0),
)


def check_seal(last: date, what: str) -> None:
    """Fail if ``last`` (the latest date loaded) is on or after 2025-01-01."""
    if last >= SEAL:
        msg = f"sealed data loaded ({what}): {last}"
        raise AssertionError(msg)
    SEALED_MAX.append(last)


# ---------------------------------------------------------------------------------------------
# Filings (rulings 1, 3, 4)
# ---------------------------------------------------------------------------------------------


def read_filings(path: Path = FILINGS) -> pd.DataFrame:
    """Kept-form filings dated before 2025-01-01, duplicates dropped (ruling 1).

    Returns:
        Frame ``form`` (str), ``cik`` (int64), ``day`` (datetime64 at midnight, the filing date).
    """
    with path.open() as fh:
        first = fh.readline()
    if not first.startswith("#"):
        msg = "expected a '#' comment as the first line of the filing file"
        raise ValueError(msg)
    df = pd.read_csv(
        path, skiprows=1, usecols=["form", "cik", "date_filed", "file_name"], dtype=str
    )
    if df[["form", "cik", "date_filed", "file_name"]].isna().any().any():
        msg = "missing values in the filing file"
        raise ValueError(msg)
    df = df.assign(day=pd.to_datetime(df["date_filed"], format="%Y-%m-%d"))
    df = df.loc[df["day"] < pd.Timestamp(SEAL)]  # seal first
    df = df.loc[df["form"].isin(KEPT_FORMS)]
    df = df.sort_values(["day", "form", "file_name"], kind="stable")
    df = df.drop_duplicates(["form", "file_name"], keep="first")
    out = pd.DataFrame(
        {"form": df["form"], "cik": df["cik"].astype(np.int64), "day": df["day"]}
    ).reset_index(drop=True)
    if len(out):
        check_seal(out["day"].max().date(), "filings")
    return out


def shelf_counts(fil: pd.DataFrame, cal_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Rows per CIK dated D-91..D-1 for every calendar day D (ruling 3).

    Only CIKs with more than ``SHELF_MAX`` rows in total can ever be excluded, so only they are
    kept. NaN where fewer than 91 days of history exist.

    Returns:
        Frame indexed by ``cal_days``, one column per candidate CIK.
    """
    tot = fil.groupby("cik").size()
    big = tot.index[tot > SHELF_MAX]
    sub = fil.loc[fil["cik"].isin(big)]
    daily = (
        sub.groupby(["day", "cik"])
        .size()
        .unstack("cik", fill_value=0)
        .reindex(cal_days, fill_value=0)
    )
    return daily.rolling(SHELF_DAYS, min_periods=SHELF_DAYS).sum().shift(1)


def supply_count(
    fil: pd.DataFrame, bdays: pd.DatetimeIndex, counts: pd.DataFrame
) -> tuple[pd.Series, pd.DataFrame]:
    """C(D) on business days and the shelf diagnostics (rulings 4, 19).

    Returns:
        C as a float series on ``bdays`` (NaN before the shelf count exists) and a per-day frame
        ``n_excl`` (excluded CIKs), ``fwp_rows``, ``fwp_rows_excl``, ``all_rows``,
        ``all_rows_excl``.
    """
    excl = counts > SHELF_MAX
    valid = counts.notna().all(axis=1) if counts.shape[1] else pd.Series(True, index=counts.index)
    f = fil.loc[fil["day"].isin(bdays)].copy()
    ex_pairs = excl.stack()
    ex_idx = ex_pairs.index[ex_pairs.to_numpy()]
    f["excl"] = pd.MultiIndex.from_arrays([f["day"], f["cik"]]).isin(ex_idx)
    fwp = f.loc[f["form"] == "FWP"]
    c = fwp.loc[~fwp["excl"]].groupby("day")["cik"].nunique().reindex(bdays, fill_value=0)
    ok = valid.reindex(bdays, fill_value=False).to_numpy()
    c_out = pd.Series(np.where(ok, c.to_numpy(dtype=float), np.nan), index=bdays, name="C")
    diag = pd.DataFrame(
        {
            "n_excl": excl.sum(axis=1).reindex(bdays).to_numpy(dtype=float),
            "fwp_rows": fwp.groupby("day").size().reindex(bdays, fill_value=0).to_numpy(),
            "fwp_rows_excl": fwp.loc[fwp["excl"]]
            .groupby("day")
            .size()
            .reindex(bdays, fill_value=0)
            .to_numpy(),
            "all_rows": f.groupby("day").size().reindex(bdays, fill_value=0).to_numpy(),
            "all_rows_excl": f.loc[f["excl"]]
            .groupby("day")
            .size()
            .reindex(bdays, fill_value=0)
            .to_numpy(),
            "valid": ok,
        },
        index=bdays,
    )
    return c_out, diag


def excluded_ciks_ever(counts: pd.DataFrame, lo: date, hi: date) -> int:
    """Distinct CIKs excluded on at least one calendar day in ``lo..hi`` (ruling 19)."""
    win = counts.loc[pd.Timestamp(lo) : pd.Timestamp(hi)]
    return int((win > SHELF_MAX).any(axis=0).sum())


def heavy_flags(c: pd.Series, n: int = HIST_N, q: float = HEAVY_Q) -> pd.Series:
    """Heavy(D): C(D) >= the q-quantile of the ``n`` previous valid values (ruling 5).

    Returns:
        Float series (1.0 heavy, 0.0 not, NaN where C or its history is missing); the value at D
        uses C dated D and earlier only.
    """
    v = c.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    good = np.flatnonzero(np.isfinite(v))
    for j, i in enumerate(good.tolist()):
        if j < n:
            continue
        prev = v[good[j - n : j]]
        out[i] = 1.0 if v[i] >= float(np.quantile(prev, q)) else 0.0
    return pd.Series(out, index=c.index, name="heavy")


# ---------------------------------------------------------------------------------------------
# Business days (ruling 2)
# ---------------------------------------------------------------------------------------------


def proxy_business_days(lo: date, hi: date) -> list[date]:
    """Pre-2010-06-07 proxy business days (ruling 2).

    Weekdays less federal holidays (not Columbus or Veterans Day), Good Friday, the day after
    Thanksgiving and December 24.
    """
    cal = USFederalHolidayCalendar()
    hol = cal.holidays(start=lo, end=hi, return_name=True)
    drop = {
        pd.Timestamp(d).date()
        for d, name in hol.items()
        if "Columbus" not in name and "Veterans" not in name
    }
    for y in range(lo.year, hi.year + 1):
        drop.add(easter(y) - timedelta(days=2))
        nov1 = date(y, 11, 1)
        thanks = nov1 + timedelta(days=(3 - nov1.weekday()) % 7 + 21)
        drop.add(thanks + timedelta(days=1))
        drop.add(date(y, 12, 24))
    out: list[date] = []
    d = lo
    while d <= hi:
        if d.weekday() < 5 and d not in drop:
            out.append(d)
        d += timedelta(days=1)
    return out


# ---------------------------------------------------------------------------------------------
# Bars (rulings 9, 10)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Front-contract bars of one root sorted by start (``ts`` ns UTC, ``sess`` epoch days)."""

    ts: IntArray
    cl: FloatArray
    sess: IntArray


def day_num(d: date) -> int:
    """Epoch day number of a date."""
    return (d - date(1970, 1, 1)).days


def num_day(n: int) -> date:
    """Date of an epoch day number."""
    return date(1970, 1, 1) + timedelta(days=int(n))


def ny_ts(days: npt.ArrayLike, secs: int) -> IntArray:
    """UTC ns of New York wall-clock ``secs`` after midnight on epoch ``days``."""
    d = np.asarray(days, dtype=np.int64)
    naive = pd.DatetimeIndex((d * 86400 + secs) * NS)
    return np.asarray(naive.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def front_map(root: str) -> dict[int, int]:
    """Session (epoch day) -> front instrument id from ``rolls_volume.parquet``."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", root)]
    )
    r = r.loc[r["session_date"] < pd.Timestamp(SEAL)]
    return {
        day_num(pd.Timestamp(s).date()): int(f)
        for s, f in zip(r["session_date"], r["front_id"], strict=True)
        if pd.notna(f)
    }


def read_year(root: str, year: int, fronts: Mapping[int, int], schema: str = "ohlcv-1m") -> Tape:
    """Front-contract bars of one session year; partitions after 2024 are never opened."""
    if year > LAST_YEAR:
        msg = f"year {year} is sealed"
        raise AssertionError(msg)
    base = DATA_DIR / "norm" / "v1" / schema / f"root={root}"
    files = [
        str(p)
        for y in (year, year + 1)
        if y <= LAST_YEAR
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    if not files:
        return Tape(ts=np.empty(0, np.int64), cl=np.empty(0), sess=np.empty(0, np.int64))
    lo, hi = date(year, 1, 1), min(date(year, 12, 31), SEAL - timedelta(days=1))
    sd = ds.field("session_date")
    tab = ds.dataset(files, format="parquet").to_table(
        columns=["ts_event", "instrument_id", "close", "volume", "session_date"],
        filter=(sd >= pa.scalar(lo, pa.date32())) & (sd <= pa.scalar(hi, pa.date32())),
    )
    sess = np.asarray(pc.cast(tab["session_date"], pa.int32()).to_numpy(), dtype=np.int64)
    if len(sess):
        check_seal(num_day(int(sess.max())), f"{root} {schema}")
    ts = np.asarray(pc.cast(tab["ts_event"], pa.int64()).to_numpy(), dtype=np.int64)
    iid = np.asarray(tab["instrument_id"].to_numpy(), dtype=np.int64)
    cl = np.asarray(tab["close"].to_numpy(), dtype=float)
    vol = np.asarray(tab["volume"].to_numpy(), dtype=float)
    want = np.array([fronts.get(int(s), -1) for s in sess.tolist()], dtype=np.int64)
    keep = (iid == want) & (vol > 0)
    order = np.argsort(ts[keep], kind="stable")
    return Tape(ts=ts[keep][order], cl=cl[keep][order], sess=sess[keep][order])


def px_before(tape: Tape, q_sess: IntArray, q_ts: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the last bar starting before ``q_ts`` in session ``q_sess``.

    Returns NaN and -1 where the session has no such bar.
    """
    n = len(tape.ts)
    if n == 0:
        return np.full(len(q_ts), np.nan), np.full(len(q_ts), -1, np.int64)
    i = np.searchsorted(tape.ts, q_ts, side="left") - 1
    j = np.maximum(i, 0)
    ok = (i >= 0) & (tape.sess[j] == q_sess)
    return (
        np.asarray(np.where(ok, tape.cl[j], np.nan), dtype=float),
        np.asarray(np.where(ok, tape.ts[j], -1), dtype=np.int64),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Clocks:
    """Per-session clock prices of one root (NaN when stale or missing) and bar starts."""

    days: IntArray
    px: Mapping[str, FloatArray]
    tb: Mapping[str, IntArray]


def clock_table(root: str, years: Iterable[int], schema: str = "ohlcv-1m") -> Clocks:
    """px(T) of every clock for every session of ``root`` (ruling 9)."""
    fronts = front_map(root)
    days_l: list[IntArray] = []
    px_l: dict[str, list[FloatArray]] = {k: [] for k in CLOCKS}
    tb_l: dict[str, list[IntArray]] = {k: [] for k in CLOCKS}
    for y in years:
        tape = read_year(root, y, fronts, schema)
        if len(tape.ts) == 0:
            continue
        days = np.unique(tape.sess)
        days_l.append(days)
        for k, s in CLOCKS.items():
            p, tb = px_before(tape, days, ny_ts(days, s))
            px_l[k].append(p)
            tb_l[k].append(tb)
    days = np.concatenate(days_l) if days_l else np.empty(0, np.int64)
    px: dict[str, FloatArray] = {}
    tb_out: dict[str, IntArray] = {}
    for k, s in CLOCKS.items():
        tb = np.concatenate(tb_l[k]) if days_l else np.empty(0, np.int64)
        p = np.concatenate(px_l[k]) if days_l else np.empty(0)
        fresh = (tb >= 0) & (ny_ts(days, s) - tb <= STALE_S * NS)
        px[k] = np.where(fresh, p, np.nan)
        tb_out[k] = tb
    return Clocks(days=days, px=px, tb=tb_out)


def full_sessions(zn: Clocks) -> list[date]:
    """ZN full sessions (ruling 2): a front bar in [08:20, 15:00) and a last bar >= 15:00."""
    t0820 = ny_ts(zn.days, CLOCKS["0820"])
    t1500 = ny_ts(zn.days, CLOCKS["1500"])
    day_bar = (zn.tb["1500"] >= t0820) & (zn.tb["1500"] < t1500)
    late = zn.tb["1700"] >= t1500
    return [num_day(int(d)) for d in zn.days[day_bar & late]]


def ybp(p1: FloatArray, p0: FloatArray, root: str) -> FloatArray:
    """Yield-bp equivalent of a price change (positive = price up): 1e4 (p1/p0 - 1) / D."""
    return np.asarray((p1 / p0 - 1.0) * 1e4 / DURATION[root], dtype=float)


def stress_bp(px: FloatArray, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract, each side, round trip, bp of yield (ruling 11)."""
    tick = 2.0 * TICK[root] / px * 1e4 / DURATION[root]
    fee = 2.0 * FEE_USD_SIDE / (px * POINT_USD * DURATION[root] * 1e-4)
    return np.asarray(tick + fee, dtype=float)


def arm_moves(ck: Clocks, arm: Arm, days: Sequence[date]) -> pd.DataFrame:
    """Gross bp and stress bp of ``arm`` on ``days`` (NaN where a clock price is missing).

    Exit equals entry (gross zero) when no bar follows the entry bar (ruling 10).
    """
    idx = pd.Index([day_num(d) for d in days])
    pos = pd.Series(np.arange(len(ck.days)), index=ck.days).reindex(idx).to_numpy()
    ok = np.isfinite(pos)
    p = np.where(ok, pos, 0).astype(np.int64)
    p_in = np.where(ok, ck.px[arm.t_in][p], np.nan)
    p_out = np.where(ok, ck.px[arm.t_out][p], np.nan)
    b_in = np.where(ok, ck.tb[arm.t_in][p], -1)
    b_out = np.where(ok, ck.tb[arm.t_out][p], -1)
    p_out = np.where(b_out > b_in, p_out, np.where(np.isfinite(p_out), p_in, np.nan))
    gross = arm.side * ybp(p_out, p_in, arm.root)
    return pd.DataFrame(
        {"gross": gross, "stress": stress_bp(p_in, arm.root)}, index=pd.DatetimeIndex(days)
    )


def check_1m_vs_1s(zn1m: Clocks) -> dict[str, Any]:
    """Ruling 9: px(T) from 1-minute bars equals px(T) from 1-second bars (ZN, two years)."""
    out: dict[str, Any] = {}
    for y in CHECK_1S_YEARS:
        ck = clock_table("ZN", [y], "ohlcv-1s")
        common = np.intersect1d(ck.days, zn1m.days)
        a_pos = np.searchsorted(zn1m.days, common)
        b_pos = np.searchsorted(ck.days, common)
        n_cmp = 0
        n_diff = 0
        for k in ("0825", "1030", "1230", "1400", "1500"):
            a, b = zn1m.px[k][a_pos], ck.px[k][b_pos]
            both = np.isfinite(a) & np.isfinite(b)
            n_cmp += int(both.sum())
            n_diff += int((np.abs(a[both] - b[both]) > 1e-9).sum())
            n_diff += int((np.isfinite(a) != np.isfinite(b)).sum())
        out[str(y)] = {"sessions": len(common), "prices_compared": n_cmp, "mismatches": n_diff}
    return out


def off_grid_share(ck: Clocks, root: str) -> float:
    """Share of clock prices not on the root's tick grid (MDP 2 era check)."""
    v = np.concatenate([ck.px[k] for k in ("0825", "1030", "1230", "1400", "1500")])
    v = v[np.isfinite(v)]
    r = v / TICK[root]
    return float(np.mean(np.abs(r - np.round(r)) > 1e-6)) if len(v) else math.nan


# ---------------------------------------------------------------------------------------------
# Statistics (rulings 12-16)
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """Mean / (sd / sqrt(n))."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def r4(x: Any) -> float:
    """Round for JSON (NaN kept)."""
    v = float(x)
    return round(v, 4) if math.isfinite(v) else math.nan


def in_window(days: pd.DatetimeIndex, name: str) -> npt.NDArray[np.bool_]:
    """Mask of ``days`` inside a window."""
    lo, hi = WINDOWS[name]
    return np.asarray((days >= pd.Timestamp(lo)) & (days <= pd.Timestamp(hi)))


def daily_series(ev: pd.DataFrame, wdays: pd.DatetimeIndex, col: str = "net") -> pd.Series:
    """Per business day sum of ``col``; zero where no event (ruling 12)."""
    s = ev.groupby(level=0)[col].sum() if len(ev) else pd.Series(dtype=float)
    return s.reindex(wdays, fill_value=0.0).astype(float)


def window_stats(ev: pd.DataFrame, wdays: pd.DatetimeIndex, rt: float) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    ev = ev.loc[ev.index.isin(wdays)]
    n = len(ev)
    out: dict[str, Any] = {"events": n, "business_days": len(wdays)}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    daily = daily_series(ev, wdays)
    total = float(ev["net"].sum())
    srt = np.sort(daily.to_numpy())
    yrs = ev.index.year
    by_year = ev.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    return out | {
        "gross": r4(ev["gross"].mean()),
        "net": r4(ev["net"].mean()),
        "t_event": r4(iid_t(ev["net"].to_numpy())),
        "t_event_gross": r4(iid_t(ev["gross"].to_numpy())),
        "t_floored": r4(floored_t(daily.to_numpy())),
        "net_stress": r4(ev["net_stress"].mean()),
        "t_floored_stress": r4(floored_t(daily_series(ev, wdays, "net_stress").to_numpy())),
        "gross_over_rt": r4(ev["gross"].mean() / rt),
        "sd_net_event": r4(ev["net"].std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4((ev["net"] > 0).mean()),
        "net_sum": r4(total),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(srt[: max(len(srt) - BEST_N, 0)].mean()),
        "top5_share": r4(srt[::-1][:BEST_N].sum() / total) if total > 0 else math.nan,
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
        "max_year_share": r4((by_year["sum"] / total).max()) if total > 0 else math.nan,
        "events_per_year": r4(n / (len(wdays) / 252.0)),
    }


def l0_gates(dev: Mapping[str, Any], ev_dev: pd.DataFrame, rt: float) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 14)."""
    if dev["events"] == 0:
        return {"pass": False, "underpowered": True, "verdict": "no events"}
    yrs = ev_dev.index.year
    sub = {
        k: r4(ev_dev.loc[(yrs >= a) & (yrs <= b), "net"].mean())
        if ((yrs >= a) & (yrs <= b)).any()
        else math.nan
        for k, (a, b) in SUBPERIODS.items()
    }
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    sd = float(ev_dev["net"].std(ddof=1)) if len(ev_dev) > 1 else math.nan
    mde = 2.0 * sd / math.sqrt(4.0 * dev["events_per_year"])
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross"] >= GROSS_MULTIPLE * rt),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net"]),
    }
    under = dev["events"] < UNDERPOWERED_N
    ok = all(g.values())
    verdict = ("pass, underpowered: review" if under else "pass") if ok else "fail"
    return {
        "gates": g,
        "subperiod_net": sub,
        "val_mde": r4(mde),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": verdict,
    }


def corr_on(a: pd.Series, b: pd.Series) -> float:
    """Correlation on common dates (NaN if under 30 or constant)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < 30 or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def book_checks(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus recent net > 0 (ruling 15)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(math.isfinite(x) and x > 0)

    c = {
        "dev_net_gt_0": pos(dev.get("net", math.nan)),
        "val_net_gt_0": pos(val.get("net", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
        "recent_net_gt_0": pos(rec.get("net", math.nan)),
    }
    return {"checks": c, "candidate": all(c.values()), "eom_corr_devval": r4(eom_corr)}


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def desk_round_trips() -> dict[str, float]:
    """desk-v1 round trip at USD 3k DV01 per root (ruling 11); never written out."""
    tab = desk_cost.parse((DATA_DIR / "studies" / "l0b30" / "desk_cost.toml").read_text())
    return {r: float(tab[r].round_trip_bp(DECISION_K)) for r in ("ZN", "ZF")}


def eom1_series() -> pd.Series:
    """EOM-1 proxy daily net across the three windows (ruling 16), indexed by session date."""
    parts = []
    for w in WINDOWS:
        s = eom1_mtm(w).copy()
        s.index = pd.DatetimeIndex(pd.to_datetime(index_dates(s.index)))
        parts.append(s)
    out = pd.concat(parts).groupby(level=0).sum()
    check_seal(out.index.max().date(), "EOM-1 proxy")
    return out


# ---------------------------------------------------------------------------------------------
# Calendars (ruling 7)
# ---------------------------------------------------------------------------------------------


def exclusion_days() -> dict[str, frozenset[pd.Timestamp]]:
    """FOMC, coupon-auction result and data-hygiene days before 2025-01-01."""
    cal = REPO_ROOT / "configs" / "calendars"
    fomc = pd.to_datetime(pd.read_csv(cal / "fomc_events.csv")["date"])
    auc = pd.to_datetime(pd.read_csv(cal / "treasury_auctions_notes_bonds.csv")["auction_date"])
    lim = pd.Timestamp(SEAL)
    return {
        "fomc": frozenset(fomc[fomc < lim]),
        "coupon_auction": frozenset(auc[auc < lim]),
        "data_quality": frozenset(pd.Timestamp(d) for d in DQ_DAYS),
    }


def bls_days() -> frozenset[pd.Timestamp]:
    """08:30 BLS release days (ruling 8, report only)."""
    ev = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    d = pd.to_datetime(ev.loc[ev["time_et"] == "08:30", "date"])
    return frozenset(d[d < pd.Timestamp(SEAL)])


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def make_events(moves: pd.DataFrame, take: pd.DatetimeIndex, rt: float) -> tuple[pd.DataFrame, int]:
    """Events on ``take`` with a valid price; returns the frame and the count dropped."""
    m = moves.reindex(take)
    ok = m["gross"].notna().to_numpy()
    ev = m.loc[ok].assign(
        net=lambda x: x["gross"] - rt, net_stress=lambda x: x["gross"] - x["stress"]
    )
    return ev, int((~ok).sum())


def summary_moves(g: pd.Series) -> dict[str, Any]:
    """Mean, n and iid t of a gross series (diagnostics)."""
    v = g.dropna().to_numpy(dtype=float)
    return {"n": len(v), "gross": r4(v.mean()) if len(v) else math.nan, "t": r4(iid_t(v))}


def main() -> None:
    """Run every arm and diagnostic and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rt = desk_round_trips()
    years = range(FIRST_YEAR, LAST_YEAR + 1)
    ck = {r: clock_table(r, years) for r in ("ZN", "ZF")}
    zn_full = [d for d in full_sessions(ck["ZN"]) if d >= ZN_START]
    proxy = proxy_business_days(FILING_START, ZN_START - timedelta(days=1))
    bdays = pd.DatetimeIndex(pd.to_datetime(proxy + zn_full))
    if not bdays.is_monotonic_increasing or bdays.max() >= pd.Timestamp(SEAL):
        msg = "business-day list out of order or past the seal"
        raise AssertionError(msg)
    proxy_check = sorted(
        set(proxy_business_days(ZN_START, date(2013, 12, 31)))
        ^ {d for d in zn_full if d.year <= 2013}
    )

    fil = read_filings()
    cal_days = pd.date_range(pd.Timestamp(FILING_START), pd.Timestamp(SEAL) - pd.Timedelta(days=1))
    counts = shelf_counts(fil, cal_days)
    c, diag = supply_count(fil, bdays, counts)
    heavy = heavy_flags(c)
    nonbiz_rows = int((~fil["day"].isin(bdays)).sum())
    nonbiz_fwp = int(((~fil["day"].isin(bdays)) & (fil["form"] == "FWP")).sum())

    # D -> D+1
    nxt = pd.Series(bdays[1:], index=bdays[:-1])
    heavy_d = heavy.loc[heavy == 1.0].index
    heavy_d = heavy_d[heavy_d.isin(nxt.index)]
    d1 = pd.DatetimeIndex(nxt.reindex(heavy_d).to_numpy())
    excl = exclusion_days()
    excl_all = frozenset().union(*excl.values())
    before_dev = d1 < pd.Timestamp(ZN_START)  # no ZN bars before the development window
    excl_counts = {k: int(sum(1 for d in d1[~before_dev] if d in v)) for k, v in excl.items()}
    keep = np.array([d not in excl_all for d in d1]) & ~before_dev
    take = d1[keep]
    take_from = pd.Series(heavy_d[keep], index=take)  # D of each D+1

    arms: dict[str, pd.DataFrame] = {}
    dropped: dict[str, int] = {}
    for arm in ARMS:
        mv = arm_moves(ck[arm.root], arm, list(bdays.date))
        arms[arm.cid], dropped[arm.cid] = make_events(mv, take, rt[arm.root])

    wdays = {w: bdays[in_window(bdays, w)] for w in WINDOWS}
    stats = {
        a.cid: {w: window_stats(arms[a.cid], wdays[w], rt[a.root]) for w in WINDOWS} for a in ARMS
    }
    gates = {
        a.cid: l0_gates(
            stats[a.cid]["development"],
            arms[a.cid].loc[arms[a.cid].index.isin(wdays["development"])],
            rt[a.root],
        )
        for a in ARMS
    }
    eom = eom1_series()
    dv = wdays["development"].append(wdays["validation"])
    book: dict[str, Any] = {}
    eom_by_w: dict[str, dict[str, float]] = {}
    for a in ARMS:
        dser = daily_series(arms[a.cid], dv)
        book[a.cid] = book_checks(stats[a.cid], corr_on(dser, eom))
        eom_by_w[a.cid] = {
            w: r4(corr_on(daily_series(arms[a.cid], wdays[w]), eom)) for w in WINDOWS
        }
    holm_p = {
        w: holm({a.cid: p_two(stats[a.cid][w].get("t_floored", math.nan)) for a in ARMS})
        for w in WINDOWS
    }
    corr_arms: dict[str, Any] = {}
    for w in WINDOWS:
        df = pd.DataFrame({a.cid: daily_series(arms[a.cid], wdays[w]) for a in ARMS})
        cm = df.corr()
        corr_arms[w] = {x: {y: r4(cm.loc[x, y]) for y in cm.columns} for x in cm.index}

    # ---- diagnostic 1: persistence
    pers: dict[str, Any] = {}
    hd = heavy.reindex(nxt.index)
    hn = heavy.reindex(nxt.to_numpy())
    pair = pd.DataFrame({"h0": hd.to_numpy(), "h1": hn.to_numpy()}, index=nxt.index).dropna()
    for w in WINDOWS:
        p = pair.loc[in_window(pair.index, w)]
        hw = heavy.loc[in_window(heavy.index, w)].dropna()
        cond = p.loc[p["h0"] == 1.0, "h1"]
        pers[w] = {
            "days": len(hw),
            "heavy_days": int(hw.sum()),
            "heavy_share": r4(hw.mean()) if len(hw) else math.nan,
            "pairs_d_heavy": len(cond),
            "p_next_heavy_given_heavy": r4(cond.mean()) if len(cond) else math.nan,
            "p_next_heavy_given_not": r4(p.loc[p["h0"] == 0.0, "h1"].mean()),
            "c_mean": r4(c.loc[in_window(c.index, w)].mean()),
            "c_median": r4(c.loc[in_window(c.index, w)].median()),
        }

    # ---- diagnostic 2: same-day oracle (not tradable)
    oracle: dict[str, Any] = {}
    elig_d = pd.DatetimeIndex([d for d in heavy.dropna().index if d not in excl_all])
    hv = heavy.reindex(elig_d)
    pre = arm_moves(ck["ZN"], ARMS[0], list(elig_d.date))["gross"]
    post = arm_moves(ck["ZN"], ARMS[1], list(elig_d.date))["gross"]
    for w in WINDOWS:
        m = in_window(elig_d, w)
        h = (hv.to_numpy() == 1.0) & m
        nh = (hv.to_numpy() == 0.0) & m
        oracle[w] = {
            "short_1030_1230_heavy": summary_moves(pre[h]),
            "short_1030_1230_not_heavy": summary_moves(pre[nh]),
            "long_1400_1500_heavy": summary_moves(post[h]),
            "long_1400_1500_not_heavy": summary_moves(post[nh]),
        }

    # ---- diagnostic 3: shelves
    shelves: dict[str, Any] = {}
    for w, (lo, hi) in WINDOWS.items():
        dg = diag.loc[in_window(diag.index, w)]
        shelves[w] = {
            "mean_excluded_ciks_per_day": r4(dg["n_excl"].mean()),
            "distinct_excluded_ciks": excluded_ciks_ever(counts, lo, hi),
            "fwp_share_by_excluded": r4(dg["fwp_rows_excl"].sum() / dg["fwp_rows"].sum()),
            "all_forms_share_by_excluded": r4(dg["all_rows_excl"].sum() / dg["all_rows"].sum()),
            "fwp_rows": int(dg["fwp_rows"].sum()),
        }

    # ---- extra diagnostics (not tradable / information)
    split: dict[str, Any] = {}
    h1 = arms[ARMS[0].cid]
    h1_next = heavy.reindex(h1.index)
    bls = bls_days()
    s3 = arms[ARMS[3].cid]
    s3_bls = np.array([d in bls for d in s3.index])
    for w in WINDOWS:
        m = in_window(h1.index, w)
        m3 = in_window(s3.index, w)
        split[w] = {
            "h1_d1_heavy": summary_moves(h1.loc[m & (h1_next.to_numpy() == 1.0), "gross"]),
            "h1_d1_not_heavy": summary_moves(h1.loc[m & (h1_next.to_numpy() == 0.0), "gross"]),
            "s3_bls_0830_day": summary_moves(s3.loc[m3 & s3_bls, "gross"]),
            "s3_no_bls_0830": summary_moves(s3.loc[m3 & ~s3_bls, "gross"]),
        }
    gap_days = {w: int(in_window(take_from.index, w).sum()) for w in WINDOWS}

    v2 = os.environ.get("UST_DESK_V2_BP")
    if v2:  # ruling 11: console only, never written
        for a in ARMS:
            ev = arms[a.cid]
            for w in WINDOWS:
                e = ev.loc[ev.index.isin(wdays[w])]
                if len(e):
                    net2 = e["gross"] - 2.0 * float(v2)
                    print(f"desk-v2 {a.cid} {w}: net {net2.mean():+.3f} bp, n {len(e)}")

    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "max_date_loaded": max(SEALED_MAX).isoformat(),
        "data": {
            "filing_rows_kept": len(fil),
            "filing_rows_non_business_day": nonbiz_rows,
            "fwp_rows_non_business_day": nonbiz_fwp,
            "business_days": len(bdays),
            "business_days_proxy_pre_2010_06_07": len(proxy),
            "proxy_vs_zn_mismatch_2010_2013": [d.isoformat() for d in proxy_check],
            "c_first_valid": c.dropna().index.min().date().isoformat(),
            "heavy_first_valid": heavy.dropna().index.min().date().isoformat(),
            "clock_1m_vs_1s": check_1m_vs_1s(ck["ZN"]),
            "off_grid_share": {r: r4(off_grid_share(ck[r], r)) for r in ("ZN", "ZF")},
        },
        "events": {
            "heavy_d_with_next": len(heavy_d),
            "d1_excluded": excl_counts,
            "d1_excluded_total": int((~keep & ~before_dev).sum()),
            "d1_before_development": int(before_dev.sum()),
            "d1_kept_by_window": gap_days,
            "dropped_no_price": dropped,
        },
        "stats": stats,
        "l0": gates,
        "book": book,
        "eom_corr_by_window": eom_by_w,
        "holm": holm_p,
        "arm_correlations": corr_arms,
        "diag1_persistence": pers,
        "diag2_same_day_oracle_not_tradable": oracle,
        "diag3_shelves": shelves,
        "extra_not_tradable": split,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    write_trials(stats, gates, book, code)


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def write_trials(
    stats: Mapping[str, Mapping[str, Mapping[str, Any]]],
    gates: Mapping[str, Mapping[str, Any]],
    book: Mapping[str, Mapping[str, Any]],
    code: str,
) -> None:
    """One row per arm x sample x metric (no nulls)."""
    metrics: Sequence[tuple[str, str]] = (
        ("events", "count"),
        ("gross", "bp"),
        ("net", "bp"),
        ("t_event", "t"),
        ("t_floored", "t"),
        ("net_stress", "bp"),
        ("t_floored_stress", "t"),
        ("top5_share", "share"),
    )
    rows: list[dict[str, Any]] = []

    def row(cid: str, sample: str, metric: str, value: float, unit: str, *, n: int) -> None:
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": n,
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": NOTE,
            }
        )

    for cid, by_w in stats.items():
        for w, st in by_w.items():
            n = int(st["events"])
            for key, unit in metrics:
                v = st.get(key, math.nan)
                if v is not None and math.isfinite(float(v)):
                    row(cid, w, key, float(v), unit, n=n)
        row(cid, "development", "l0_pass", float(gates[cid]["pass"]), "bool",
            n=int(by_w["development"]["events"]))  # fmt: skip
        row(cid, "validation", "book_candidate", float(book[cid]["candidate"]), "bool",
            n=int(by_w["validation"]["events"]))  # fmt: skip
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
