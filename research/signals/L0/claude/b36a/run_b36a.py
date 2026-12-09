# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""L0 batch 36 screen A (Claude): seven intraday cards from public practitioner sources.

Binding: ``research/signals/L0/batch_2026-12-08_b36_unconv_intraday.md`` and the source sections it
names. The numbered rulings are in ``REPORT.md`` (written before any return was computed). Run from
the worktree root::

    uv run --locked python research/signals/L0/claude/b36a/run_b36a.py

Reads 1-minute bars (ZN, ZF, ZB, UB), 1-second bars (ZN, ZF, ZB) and the settlement reference table
for partition years up to 2024 only, filtered on ``session_date < 2025-01-01`` before use. Writes
``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level, no trade
ledger, no cost parameter.
"""

import hashlib
import json
import math
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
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

from ustalpha.cashrv.windows import EARLY_CLOSES
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.screen.reference import eom1_mtm

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
TOKYO: Final = ZoneInfo("Asia/Tokyo")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 36 screen A (Claude); rulings in L0/claude/b36a/REPORT.md"
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
DECISION_K: Final = 3.0
DURATION: Final[dict[str, float]] = {"ZF": 4.5, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}
TICK: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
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
NS: Final = 1_000_000_000
MIN_NS: Final = 60 * NS
DAY_NS: Final = 86_400 * NS
STALE_S: Final = 300
OPEN_WAIT_S: Final = 60
SMT_WAIT_S: Final = 300
K_ZZ: Final = 2.0
ATR_N: Final = 14
FVG_K: Final = 0.15
OV_Q: Final = 0.90
OV_N: Final = 60
ON_MIN_BARS: Final = 60
N_RANDOM: Final = 20
SEED: Final = 36
H_BOUNCE: Final = (15, 30)
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
SPECIAL_EARLY: Final = frozenset({date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5)})
DQ_DAYS: Final = frozenset(
    {date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30)}
)
SEALED_MAX: list[date] = []  # latest session date loaded (seal evidence; checked by a test)


def hms(text: str) -> int:
    """Seconds after New York midnight of ``"HH:MM"`` or ``"HH:MM:SS"``."""
    t = time.fromisoformat(text)
    return t.hour * 3600 + t.minute * 60 + t.second


def day_num(d: date) -> int:
    """Epoch day number of a date."""
    return (d - date(1970, 1, 1)).days


def num_day(n: int) -> date:
    """Date of an epoch day number."""
    return date(1970, 1, 1) + timedelta(days=int(n))


def ny_ts(days: npt.ArrayLike, secs: npt.ArrayLike) -> IntArray:
    """UTC ns of New York wall-clock ``secs`` after midnight on epoch ``days`` (vectorised)."""
    d = np.atleast_1d(np.asarray(days, dtype=np.int64))
    s = np.broadcast_to(np.asarray(secs, dtype=np.int64), d.shape)
    naive = pd.DatetimeIndex((d * 86400 + s) * NS)
    return np.asarray(naive.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def check_seal(sess_days: npt.ArrayLike) -> None:
    """Fail if any session date loaded is on or after 2025-01-01 (the batch seal)."""
    v = np.asarray(sess_days, dtype=np.int64)
    if len(v) == 0:
        return
    last = num_day(int(v.max()))
    if last >= SEAL:
        msg = f"sealed data loaded: session {last}"
        raise AssertionError(msg)
    SEALED_MAX.append(last)


# ---------------------------------------------------------------------------------------------
# Calendars (ruling 5)
# ---------------------------------------------------------------------------------------------


def _observed(h: date) -> date:
    """Federal observance of a fixed-date holiday (Saturday -> Friday, Sunday -> Monday)."""
    if h.weekday() == 5:
        return h - timedelta(days=1)
    if h.weekday() == 6:
        return h + timedelta(days=1)
    return h


def _last_weekday_before(h: date, skip: date) -> date:
    """The last weekday strictly before ``h`` that is not ``skip``."""
    d = h - timedelta(days=1)
    while d.weekday() >= 5 or d == skip:
        d -= timedelta(days=1)
    return d


def sifma_early_closes(year: int) -> set[date]:
    """SIFMA's recurring 14:00 early closes of one year (batch 31 screen A ruling 8b)."""
    out = {easter(year) - timedelta(days=3)}
    m = date(year, 5, 31)
    while m.weekday() != 0:
        m -= timedelta(days=1)
    out.add(m - timedelta(days=3))
    t = date(year, 11, 1)
    while t.weekday() != 3:
        t += timedelta(days=1)
    out.add(t + timedelta(days=22))
    for h in (date(year, 7, 4), date(year, 12, 25)):
        out.add(_last_weekday_before(h, _observed(h)))
    ny = date(year + 1, 1, 1)
    obs = ny + timedelta(days=1) if ny.weekday() == 6 else ny
    out.add(_last_weekday_before(ny, obs))
    return out


def early_close_list() -> frozenset[date]:
    """SIFMA early closes 2010-2024: the rule for 2010-2017, the repository list for 2018-2024."""
    rule = set().union(*(sifma_early_closes(y) for y in range(FIRST_YEAR, 2018)))
    rule = {d for d in rule if d.year < 2018}
    listed = {d for d in EARLY_CLOSES if d.year <= LAST_YEAR}
    return frozenset(rule | listed | SPECIAL_EARLY)


def hm_text(text: str) -> int:
    """Seconds after midnight of ``"HH:MM"`` or ``"HH:MM AM/PM"``."""
    s = str(text).strip()
    if s.endswith(("AM", "PM")):
        return hms(datetime.strptime(s, "%I:%M %p").strftime("%H:%M"))
    return hms(s)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars keyed by epoch day."""

    fomc: Mapping[int, tuple[int, ...]]  # day -> statement and press-conference seconds
    early: frozenset[int]
    rel0830: frozenset[int]
    bls: frozenset[int]
    rel1000: frozenset[int]
    auctions: Mapping[int, tuple[int, ...]]  # day -> closing seconds
    dq: frozenset[int]


def thursdays(lo: date, hi: date) -> set[int]:
    """Epoch days of every Thursday in ``lo..hi``."""
    d = lo + timedelta(days=(3 - lo.weekday()) % 7)
    out: set[int] = set()
    while d <= hi:
        out.add(day_num(d))
        d += timedelta(days=7)
    return out


def load_calendars() -> Calendars:
    """Read the calendars of ruling 5 (rows after 2024 are ignored)."""
    cfg = REPO_ROOT / "configs"
    fe = pd.read_csv(cfg / "calendars" / "fomc_events.csv", dtype=str)
    fomc: dict[int, list[int]] = {}
    for d, st, pcf in zip(fe["date"], fe["statement_et"], fe["press_conference_et"], strict=True):
        dd = date.fromisoformat(d)
        if dd >= SEAL:
            continue
        times = [hm_text(x) for x in (st, pcf) if isinstance(x, str) and x.strip()]
        fomc.setdefault(day_num(dd), []).extend(times)
    bls_f = pd.read_csv(cfg / "events" / "us_bls_0830_2009_2026.csv", dtype=str)
    bls = {day_num(date.fromisoformat(x)) for x in bls_f["date"] if date.fromisoformat(x) < SEAL}
    r10 = pd.read_csv(cfg / "events" / "us_1000_rule_releases.csv", dtype=str)
    rel1000 = {
        day_num(date.fromisoformat(x))
        for x, t in zip(r10["date"], r10["time_et"], strict=True)
        if date.fromisoformat(x) < SEAL and t.strip() == "10:00"
    }
    auc = pd.read_csv(cfg / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auctions: dict[int, list[int]] = {}
    for d, t in zip(auc["auction_date"], auc["closing_time_comp"], strict=True):
        dd = date.fromisoformat(d)
        if dd >= SEAL or not isinstance(t, str) or not t.strip():
            continue
        auctions.setdefault(day_num(dd), []).append(hm_text(t))
    thu = thursdays(date(FIRST_YEAR, 1, 1), date(LAST_YEAR, 12, 31))
    return Calendars(
        fomc={k: tuple(v) for k, v in fomc.items()},
        early=frozenset(day_num(d) for d in early_close_list()),
        rel0830=frozenset(bls | thu),
        bls=frozenset(bls),
        rel1000=frozenset(rel1000),
        auctions={k: tuple(v) for k, v in auctions.items()},
        dq=frozenset(day_num(d) for d in DQ_DAYS),
    )


# ---------------------------------------------------------------------------------------------
# Data (rulings 1-4, 6)
# ---------------------------------------------------------------------------------------------


def front_map(root: str) -> dict[int, int]:
    """Session (epoch day) -> front instrument id from ``rolls_volume.parquet``."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", root)]
    )
    r = r[r["session_date"] < pd.Timestamp(SEAL)]
    return {
        day_num(pd.Timestamp(s).date()): int(f)
        for s, f in zip(r["session_date"], r["front_id"], strict=True)
        if pd.notna(f)
    }


def read_rows(root: str, schema: str, years: Iterable[int], lo: date, hi: date) -> pa.Table:
    """Rows of ``schema`` for ``root`` from year partitions <= 2024, session dates ``lo..hi``."""
    base = DATA_DIR / "norm" / "v1" / schema / f"root={root}"
    files: list[str] = []
    for y in years:
        if y > LAST_YEAR:
            msg = f"year {y} is sealed"
            raise AssertionError(msg)
        files.extend(str(p) for p in sorted((base / f"year={y}").glob("*.parquet")))
    hi = min(hi, SEAL - timedelta(days=1))
    sd = ds.field("session_date")
    cols = ["ts_event", "instrument_id", "open", "high", "low", "close", "volume", "session_date"]
    if not files:
        return pa.table({c: pa.array([], pa.float64()) for c in cols})
    return ds.dataset(files, format="parquet").to_table(
        columns=cols,
        filter=(sd >= pa.scalar(lo, pa.date32())) & (sd <= pa.scalar(hi, pa.date32())),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Front-contract bars of one root sorted by start (``ts`` ns UTC, ``sess`` epoch day)."""

    root: str
    ts: IntArray
    sess: IntArray
    iid: IntArray
    o: FloatArray
    h: FloatArray
    lo: FloatArray
    c: FloatArray
    v: FloatArray
    tod: IntArray  # New York seconds after midnight of the bar start
    nyday: IntArray  # New York calendar epoch day of the bar start

    def bounds(self, d: int) -> tuple[int, int]:
        """Index range of session ``d``."""
        return int(np.searchsorted(self.sess, d, "left")), int(
            np.searchsorted(self.sess, d, "right")
        )


def make_tape(root: str, tab: pa.Table, fronts: Mapping[int, int] | None) -> Tape:
    """Sorted tape from a table; front rows only when ``fronts`` is given."""
    sess = np.asarray(pc.cast(tab["session_date"], pa.int32()).to_numpy(), dtype=np.int64)
    check_seal(sess)
    ts = np.asarray(pc.cast(tab["ts_event"], pa.int64()).to_numpy(), dtype=np.int64)
    iid = np.asarray(tab["instrument_id"].to_numpy(), dtype=np.int64)
    if fronts is not None:
        us = np.unique(sess)
        want = np.array([fronts.get(int(s), -1) for s in us], dtype=np.int64)
        keep = iid == want[np.searchsorted(us, sess)]
    else:
        keep = np.ones(len(ts), dtype=bool)
    idx = np.flatnonzero(keep)
    order = idx[np.lexsort((iid[idx], ts[idx]))]
    ts, sess, iid = ts[order], sess[order], iid[order]
    wall = (
        pd.DatetimeIndex(ts, tz="UTC").tz_convert(NY).tz_localize(None).as_unit("ns").asi8
        if len(ts)
        else np.empty(0, np.int64)
    )
    wall = np.asarray(wall, dtype=np.int64)

    def col(name: str) -> FloatArray:
        return np.asarray(tab[name].to_numpy(), dtype=float)[order]

    tape = Tape(
        root=root,
        ts=ts,
        sess=sess,
        iid=iid,
        o=col("open"),
        h=col("high"),
        lo=col("low"),
        c=col("close"),
        v=col("volume"),
        tod=(wall % DAY_NS) // NS,
        nyday=wall // DAY_NS,
    )
    if fronts is not None and len(ts) > 1 and (np.diff(sess) < 0).any():
        msg = f"{root}: front sessions not monotonic in time"
        raise AssertionError(msg)
    return tape


def load_minutes(root: str, fronts: Mapping[int, int]) -> tuple[Tape, dict[tuple[int, int], Any]]:
    """Front 1-minute tape and per (session, instrument) levels of every front instrument.

    Levels: RTH (08:20-15:00 on the session date) high and low, whole-session high and low, and
    px(15:00) (last close of a bar starting 14:55-14:59 on the session date).
    """
    tab = read_rows(
        root, "ohlcv-1m", range(FIRST_YEAR, LAST_YEAR + 1), date(FIRST_YEAR, 1, 1), SEAL
    )
    allt = make_tape(root, tab, None)
    fids = set(fronts.values())
    keep = np.isin(allt.iid, np.array(sorted(fids), dtype=np.int64))
    on = allt.nyday == allt.sess
    rth = keep & on & (allt.tod >= hms("08:20")) & (allt.tod < hms("15:00"))
    p15 = keep & on & (allt.tod >= hms("14:55")) & (allt.tod < hms("15:00"))
    df = pd.DataFrame({"s": allt.sess, "i": allt.iid, "h": allt.h, "l": allt.lo, "c": allt.c})
    g = df[keep].groupby(["s", "i"], sort=False).agg(gh=("h", "max"), gl=("l", "min"))
    r = df[rth].groupby(["s", "i"], sort=False).agg(rh=("h", "max"), rl=("l", "min"))
    p = df[p15].groupby(["s", "i"], sort=False)["c"].last().rename("p15")
    st = g.join(r, how="left").join(p, how="left")
    levels = {
        (int(s), int(i)): (rh, rl, gh, gl, pp)
        for (s, i), rh, rl, gh, gl, pp in zip(
            st.index, st["rh"], st["rl"], st["gh"], st["gl"], st["p15"], strict=True
        )
    }
    us = np.unique(allt.sess)
    want = np.array([fronts.get(int(s), -1) for s in us], dtype=np.int64)
    fk = allt.iid == want[np.searchsorted(us, allt.sess)]

    def sub(a: npt.NDArray[Any]) -> Any:
        return a[fk]

    front = Tape(
        root=root,
        ts=sub(allt.ts),
        sess=sub(allt.sess),
        iid=sub(allt.iid),
        o=sub(allt.o),
        h=sub(allt.h),
        lo=sub(allt.lo),
        c=sub(allt.c),
        v=sub(allt.v),
        tod=sub(allt.tod),
        nyday=sub(allt.nyday),
    )
    if (np.diff(front.sess) < 0).any():
        msg = f"{root}: front sessions not monotonic"
        raise AssertionError(msg)
    return front, levels


def load_seconds(root: str, year: int, fronts: Mapping[int, int]) -> Tape:
    """Front 1-second tape of one session year (partitions year and year + 1, at most 2024)."""
    years = [y for y in (year, year + 1) if y <= LAST_YEAR]
    tab = read_rows(root, "ohlcv-1s", years, date(year, 1, 1), date(year, 12, 31))
    return make_tape(root, tab, fronts)


@dataclass(frozen=True, slots=True, kw_only=True)
class Settlements:
    """Settlements per instrument: trade days and (preliminary, final) values with times."""

    by_iid: Mapping[int, tuple[IntArray, FloatArray, IntArray, FloatArray, IntArray]]

    def level(self, iid: int, d: int, cutoff_ns: int) -> float:
        """Ruling 6: the latest settlement before day ``d`` published by ``cutoff_ns``."""
        rec = self.by_iid.get(iid)
        if rec is None:
            return math.nan
        days, ppx, pat, fpx, fat = rec
        k = int(np.searchsorted(days, d, "left")) - 1
        if k < 0:
            return math.nan
        if np.isfinite(ppx[k]) and pat[k] <= cutoff_ns:
            return float(ppx[k])
        if np.isfinite(fpx[k]) and fat[k] <= cutoff_ns:
            return float(fpx[k])
        return math.nan


def load_settlements(root: str) -> Settlements:
    """Read ``daily_stats`` for ``root`` (trade dates before 2025-01-01 only)."""
    path = DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}"
    cols = ["instrument_id", "trade_date", "settle_px", "settle_at", "prelim_settle_px"]
    cols += ["prelim_settle_at"]
    df = pd.read_parquet(path, columns=cols, filters=[("trade_date", "<", SEAL)])
    td = pd.to_datetime(df["trade_date"])
    df = df.assign(day=((td - pd.Timestamp("1970-01-01")).dt.days).astype(np.int64))
    if len(df) and df["day"].max() >= day_num(SEAL):
        msg = "sealed settlement loaded"
        raise AssertionError(msg)
    big = np.iinfo(np.int64).max

    def ns(s: pd.Series) -> IntArray:
        t = pd.to_datetime(s, utc=True)
        na = t.isna().to_numpy()
        v = t.dt.tz_localize(None).to_numpy("datetime64[ns]").view(np.int64)
        return np.where(na, big, v).astype(np.int64)

    out: dict[int, tuple[IntArray, FloatArray, IntArray, FloatArray, IntArray]] = {}
    for iid, g in df.sort_values("day").groupby("instrument_id"):
        out[int(iid)] = (
            g["day"].to_numpy(dtype=np.int64),
            g["prelim_settle_px"].to_numpy(dtype=float),
            ns(g["prelim_settle_at"]),
            g["settle_px"].to_numpy(dtype=float),
            ns(g["settle_at"]),
        )
    return Settlements(by_iid=out)


def idx_before(tape: Tape, q_sess: npt.ArrayLike, q_t: npt.ArrayLike) -> IntArray:
    """Index of the last bar starting before ``q_t`` in session ``q_sess`` (-1 if none)."""
    qs = np.atleast_1d(np.asarray(q_sess, dtype=np.int64))
    qt = np.atleast_1d(np.asarray(q_t, dtype=np.int64))
    if len(tape.ts) == 0:
        return np.full(len(qt), -1, np.int64)
    i = np.searchsorted(tape.ts, qt, side="left") - 1
    j = np.clip(i, 0, None)
    ok = (i >= 0) & (tape.sess[j] == qs)
    return np.where(ok, i, -1).astype(np.int64)


def idx_after(tape: Tape, q_sess: npt.ArrayLike, q_t: npt.ArrayLike, wait_s: int) -> IntArray:
    """Index of the first bar starting at or after ``q_t`` within ``wait_s`` in the session."""
    qs = np.atleast_1d(np.asarray(q_sess, dtype=np.int64))
    qt = np.atleast_1d(np.asarray(q_t, dtype=np.int64))
    n = len(tape.ts)
    if n == 0:
        return np.full(len(qt), -1, np.int64)
    i = np.searchsorted(tape.ts, qt, side="left")
    j = np.clip(i, 0, n - 1)
    ok = (i < n) & (tape.sess[j] == qs) & (tape.ts[j] - qt < wait_s * NS)
    return np.where(ok, i, -1).astype(np.int64)


def clock_px(tape: Tape, q_sess: npt.ArrayLike, q_t: npt.ArrayLike) -> tuple[FloatArray, IntArray]:
    """px(T) of ruling 2 (close of the last bar starting before T, within 300 s) and its index."""
    i = idx_before(tape, q_sess, q_t)
    qt = np.atleast_1d(np.asarray(q_t, dtype=np.int64))
    j = np.clip(i, 0, None)
    ok = (i >= 0) & (qt - tape.ts[j] <= STALE_S * NS) if len(tape.ts) else i >= 0
    px = np.where(ok, tape.c[j] if len(tape.ts) else np.nan, np.nan)
    return np.asarray(px, dtype=float), np.where(ok, i, -1).astype(np.int64)


def ybp(p1: npt.ArrayLike, p0: npt.ArrayLike, root: str) -> FloatArray:
    """Yield-bp equivalent of a price change (positive = price up): 1e4 (p1/p0 - 1) / D."""
    a, b = np.asarray(p1, dtype=float), np.asarray(p0, dtype=float)
    return np.asarray((a / b - 1.0) * 1e4 / DURATION[root], dtype=float)


def stress_bp(px: npt.ArrayLike, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract, each side, round trip, bp of yield (ruling 9)."""
    p = np.asarray(px, dtype=float)
    tick = 2.0 * TICK[root] / p * 1e4 / DURATION[root]
    fee = 2.0 * FEE_USD_SIDE / (p * POINT_USD * DURATION[root] * 1e-4)
    return np.asarray(tick + fee, dtype=float)


# ---------------------------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------------------------

TRADE_COLS: Final = ["sess", "side", "gross", "cost", "stress", "legs", "meta", "reason"]


def empty_trades() -> pd.DataFrame:
    """An empty trade table."""
    return pd.DataFrame(
        {c: pd.Series(dtype=object if c in {"meta", "reason"} else float) for c in TRADE_COLS}
    )


@dataclass(slots=True, kw_only=True)
class Order:
    """One order resolved on 1-second bars (ruling 7)."""

    arm: str
    root: str
    sess: int
    side: int
    mode: str  # "last" (market at px(t0)), "open" (first trade >= t0), "limit" (rest t0..t1)
    t0: int
    t1: int = 0
    limit: float = math.nan
    stop: float = math.nan
    target: float = math.nan
    target_off: float = math.nan  # target = entry + side x offset
    hold_ns: int = 0
    t_hard: int = 0
    leg2: str = ""
    meta: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """A resolved order: prices, the entry bar, the exit clock and the exit reason."""

    entry: float
    e_idx: int
    e_ts: int
    exit: float
    x_clock: int  # px of the other leg = last trade starting before this time
    reason: str


def resolve(tp: Tape, od: Order, tick: float) -> Fill | None:
    """Entry and exit of an order on a front 1-second tape (rulings 2 and 7)."""
    n = len(tp.ts)
    if n == 0:
        return None
    side = od.side
    if od.mode == "last":
        i = int(idx_before(tp, od.sess, od.t0)[0])
        if i < 0 or od.t0 - int(tp.ts[i]) > STALE_S * NS:
            return None
        e_px, e_idx, e_ts = float(tp.c[i]), i, od.t0
        k_stop = k_tgt = i + 1
    elif od.mode == "open":
        i = int(idx_after(tp, od.sess, od.t0, (od.t1 - od.t0) // NS)[0])
        if i < 0:
            return None
        e_px, e_idx, e_ts = float(tp.o[i]), i, int(tp.ts[i])
        k_stop, k_tgt = i, i + 1
    elif od.mode == "limit":
        a = int(np.searchsorted(tp.ts, od.t0, "left"))
        b = int(np.searchsorted(tp.ts, od.t1, "left"))
        if b <= a:
            return None
        same = tp.sess[a:b] == od.sess
        hit = (tp.lo[a:b] <= od.limit - tick) if side > 0 else (tp.h[a:b] >= od.limit + tick)
        js = np.flatnonzero(hit & same)
        if len(js) == 0:
            return None
        i = a + int(js[0])
        e_px, e_idx, e_ts = od.limit, i, int(tp.ts[i])
        k_stop, k_tgt = i, i + 1
    else:
        msg = f"unknown mode {od.mode}"
        raise ValueError(msg)
    stop = od.stop
    target = od.target if np.isfinite(od.target) else e_px + side * od.target_off
    if np.isfinite(stop) and side * (e_px - stop) <= 0:
        return None
    if np.isfinite(target) and side * (target - e_px) <= 0:
        return None
    ends = [x for x in (e_ts + od.hold_ns if od.hold_ns else 0, od.t_hard) if x]
    t_end = min(ends)
    _, s_hi = tp.bounds(od.sess)
    kend = min(int(np.searchsorted(tp.ts, t_end, "left")), s_hi)
    j_stop = j_tgt = n + 1
    if np.isfinite(stop) and kend > k_stop:
        hs = (tp.lo[k_stop:kend] <= stop) if side > 0 else (tp.h[k_stop:kend] >= stop)
        f = np.flatnonzero(hs)
        if len(f):
            j_stop = k_stop + int(f[0])
    if np.isfinite(target) and kend > k_tgt:
        ht = (
            (tp.h[k_tgt:kend] >= target + tick)
            if side > 0
            else (tp.lo[k_tgt:kend] <= target - tick)
        )
        f = np.flatnonzero(ht)
        if len(f):
            j_tgt = k_tgt + int(f[0])
    if j_stop <= n and j_stop <= j_tgt:
        return Fill(
            entry=e_px,
            e_idx=e_idx,
            e_ts=e_ts,
            exit=stop - side * tick,
            x_clock=int(tp.ts[j_stop]) + NS,
            reason="stop",
        )
    if j_tgt <= n:
        return Fill(
            entry=e_px,
            e_idx=e_idx,
            e_ts=e_ts,
            exit=target,
            x_clock=int(tp.ts[j_tgt]) + NS,
            reason="target",
        )
    k = kend - 1
    x_px = float(tp.c[k]) if k > e_idx else e_px
    return Fill(entry=e_px, e_idx=e_idx, e_ts=e_ts, exit=x_px, x_clock=t_end, reason="time")


def leg2_prices(tp: Tape, sess: int, t0: int, x_clock: int) -> tuple[float, float]:
    """Second leg: open of the first trade at or after ``t0`` (300 s) and px before ``x_clock``."""
    i = int(idx_after(tp, sess, t0, SMT_WAIT_S)[0])
    if i < 0:
        return math.nan, math.nan
    k = int(idx_before(tp, sess, x_clock)[0])
    return float(tp.o[i]), float(tp.c[k]) if k > i else float(tp.o[i])


def trades_frame(rows: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Trade table from row dicts (finite gross, non-zero side)."""
    if not rows:
        return empty_trades()
    df = pd.DataFrame(list(rows))
    for c in TRADE_COLS:
        if c not in df:
            df[c] = "" if c in {"meta", "reason"} else np.nan
    df = df[TRADE_COLS]
    return df[np.isfinite(df["gross"].astype(float)) & (df["side"] != 0)].reset_index(drop=True)


# ---------------------------------------------------------------------------------------------
# Sessions (ruling 4)
# ---------------------------------------------------------------------------------------------


def session_list(zn: Tape) -> IntArray:
    """Regular ZN sessions: front bars in 08:20-15:00 and in 15:00-17:00 on the session date."""
    on = zn.nyday == zn.sess
    a = set(zn.sess[on & (zn.tod >= hms("08:20")) & (zn.tod < hms("15:00"))].tolist())
    b = set(zn.sess[on & (zn.tod >= hms("15:00")) & (zn.tod < hms("17:00"))].tolist())
    lo = day_num(WINDOWS["development"][0])
    return np.array(sorted(d for d in a & b if d >= lo), dtype=np.int64)


# ---------------------------------------------------------------------------------------------
# TAILREV-1 (rulings 14-16)
# ---------------------------------------------------------------------------------------------

TR_WIN: Final = (("08:20", "13:45"), ("13:45", "14:10"), ("14:10", "14:35"), ("14:35", "15:00"))


def tailrev_pattern(fr: Tape, days: IntArray) -> IntArray:
    """+1 bullish (B < A and D > C), -1 bearish (mirror), 0 otherwise, per session of ``days``."""
    on = fr.nyday == fr.sess
    w = np.full(len(fr.ts), -1, np.int64)
    for k, (a, b) in enumerate(TR_WIN):
        w[on & (fr.tod >= hms(a)) & (fr.tod < hms(b))] = k
    m = w >= 0
    df = pd.DataFrame({"s": fr.sess[m], "w": w[m], "c": fr.c[m]})
    means = df.pivot_table(index="s", columns="w", values="c", aggfunc="mean")
    means = means.reindex(index=days, columns=range(4))
    a_, b_, c_, d_ = (means[k].to_numpy(dtype=float) for k in range(4))
    with np.errstate(invalid="ignore"):
        bull = (b_ < a_) & (d_ > c_)
        bear = (b_ > a_) & (d_ < c_)
    return np.where(bull, 1, np.where(bear, -1, 0)).astype(np.int64)


def tailrev_signal(pat: IntArray) -> IntArray:
    """Day d signal: the pattern of d when at least 2 of d-1..d-3 share it (else 0)."""
    out = np.zeros(len(pat), np.int64)
    for i in range(3, len(pat)):
        p = int(pat[i])
        if p != 0 and int((pat[i - 3 : i] == p).sum()) >= 2:
            out[i] = p
    return out


def tailrev_trades(
    root: str,
    fr: Tape,
    levels: Mapping[tuple[int, int], Any],
    fronts: Mapping[int, int],
    days: IntArray,
    cal: Calendars,
    rt: float,
    variant: str,
) -> pd.DataFrame:
    """TAILREV-1 trades for one root: ``variant`` "open" (H1) or "close" (S1)."""
    sig = tailrev_signal(tailrev_pattern(fr, days))
    rows: list[dict[str, Any]] = []
    fomc = set(cal.fomc)
    for i in range(len(days) - 1):
        if sig[i] == 0:
            continue
        d, d1 = int(days[i]), int(days[i + 1])
        if d in fomc or d in cal.early or d in cal.dq or d1 in cal.early or d1 in cal.dq:
            continue
        side = int(sig[i])
        if variant == "open":
            pe, ie = clock_px(fr, d1, ny_ts(d1, hms("08:25")))
            ix = int(idx_before(fr, d1, ny_ts(d1, hms("15:00")))[0])
            if not np.isfinite(pe[0]) or ix <= int(ie[0]):
                continue
            p_in, p_out = float(pe[0]), float(fr.c[ix])
        else:
            f0 = fronts.get(d)
            if f0 is None or fronts.get(d1) != f0:
                continue
            a, b = levels.get((d, f0)), levels.get((d1, f0))
            if a is None or b is None:
                continue
            p_in, p_out = float(a[4]), float(b[4])
            if not (np.isfinite(p_in) and np.isfinite(p_out)):
                continue
        rows.append(
            {
                "sess": d1,
                "side": side,
                "gross": side * float(ybp(p_out, p_in, root)),
                "cost": rt,
                "stress": float(stress_bp(p_in, root)),
                "legs": 1,
                "meta": root,
                "reason": "time",
            }
        )
    return trades_frame(rows)


# ---------------------------------------------------------------------------------------------
# OPENVOL-1 (rulings 28-30)
# ---------------------------------------------------------------------------------------------

OV_WINDOWS: Final = ("1800", "tokyo", "0300", "0820")


def is_dst(day: int) -> bool:
    """True if New York is on daylight time at 19:00 of epoch day ``day``."""
    dt = datetime.combine(num_day(day), time(19, 0), tzinfo=NY)
    off = dt.dst()
    return off is not None and off != timedelta(0)


def tokyo_start(days: IntArray, *, literal: bool) -> IntArray:
    """Tokyo window start of sessions ``days`` (ruling 28)."""
    out = np.empty(len(days), np.int64)
    for k, d in enumerate(days.tolist()):
        if literal:
            secs = hms("19:00") if is_dst(d - 1) else hms("20:00")
            out[k] = ny_ts(d - 1, secs)[0]
        else:
            t = datetime.combine(num_day(d), time(9, 0), tzinfo=TOKYO)
            out[k] = int(pd.Timestamp(t).tz_convert("UTC").as_unit("ns").value)
    return out


def ov_start(days: IntArray, name: str) -> IntArray:
    """Window start (UTC ns) per session."""
    if name == "1800":
        return ny_ts(days - 1, hms("18:00"))
    if name == "tokyo":
        return tokyo_start(days, literal=True)
    if name == "tokyo0900":
        return tokyo_start(days, literal=False)
    if name == "0300":
        return ny_ts(days, hms("03:00"))
    if name == "0820":
        return ny_ts(days, hms("08:20"))
    msg = f"unknown window {name}"
    raise ValueError(msg)


def openvol_trades(
    root: str, fr: Tape, days: IntArray, cal: Calendars, rt: float, names: Sequence[str]
) -> pd.DataFrame:
    """OPENVOL-1 trades for one root and the given windows."""
    rows: list[dict[str, Any]] = []
    cumv = np.concatenate([[0.0], np.cumsum(fr.v)])
    for name in names:
        s0 = ov_start(days, name)
        s1 = s0 + 15 * MIN_NS
        a = np.searchsorted(fr.ts, s0, "left")
        b = np.searchsorted(fr.ts, s1, "left")
        n = len(fr.ts)
        aa, bb = np.clip(a, 0, n - 1), np.clip(b - 1, 0, n - 1)
        valid = (b > a) & (fr.sess[aa] == days) & (fr.sess[bb] == days)
        vol = cumv[b] - cumv[a]
        chg = fr.c[bb] - fr.o[aa]
        elig = np.array([d not in cal.dq for d in days.tolist()], dtype=bool)
        if name == "0820":
            elig &= np.array([d not in cal.rel0830 for d in days.tolist()], dtype=bool)
        hist_i = np.flatnonzero(valid & elig)
        hv = vol[hist_i]
        for j, i in enumerate(hist_i.tolist()):
            if j < OV_N or chg[i] == 0:
                continue
            thr = float(np.quantile(hv[j - OV_N : j], OV_Q))
            if vol[i] < thr:
                continue
            d = int(days[i])
            side = 1 if chg[i] > 0 else -1
            p_in = float(fr.c[bb[i]])
            k = int(idx_before(fr, d, s1[i] + 60 * MIN_NS)[0])
            p_out = float(fr.c[k]) if k > bb[i] else p_in
            rows.append(
                {
                    "sess": d,
                    "side": side,
                    "gross": side * float(ybp(p_out, p_in, root)),
                    "cost": rt,
                    "stress": float(stress_bp(p_in, root)),
                    "legs": 1,
                    "meta": f"{root}:{name}",
                    "reason": "time",
                }
            )
    return trades_frame(rows)


# ---------------------------------------------------------------------------------------------
# ONINV-1 and SETLVL-1 (rulings 22-27)
# ---------------------------------------------------------------------------------------------


def overnight_range(fr: Tape, d: int) -> tuple[int, int]:
    """Index range of session ``d``'s front bars starting 18:00 (d-1) to before 08:20 (d)."""
    a = int(np.searchsorted(fr.ts, ny_ts(d - 1, hms("18:00"))[0], "left"))
    b = int(np.searchsorted(fr.ts, ny_ts(d, hms("08:20"))[0], "left"))
    lo, hi = fr.bounds(d)
    return max(a, lo), min(b, hi)


def oninv_side(c: FloatArray, v: FloatArray, s: float) -> int:
    """Ruling 22: -1 (short) one-sided above, +1 (long) one-sided below, else 0."""
    if len(c) < ON_MIN_BARS or not np.isfinite(s):
        return 0
    above, below = c > s, c < s
    tv = float(v.sum())
    va = float(v[above].sum()) / tv if tv > 0 else math.nan
    vb = float(v[below].sum()) / tv if tv > 0 else math.nan
    if bool(above.all()) or (np.isfinite(va) and va >= 0.9):
        return -1
    if bool(below.all()) or (np.isfinite(vb) and vb >= 0.9):
        return 1
    return 0


def oninv_orders(
    root: str,
    fr: Tape,
    sett: Settlements,
    fronts: Mapping[int, int],
    days: IntArray,
    cal: Calendars,
    arm: str,
    mode: str,
) -> list[Order]:
    """ONINV-1 orders: ``mode`` "0820" (open at 08:20) or "0835" (px(08:35))."""
    out: list[Order] = []
    for d in days.tolist():
        if d in cal.dq or d not in fronts:
            continue
        s = sett.level(fronts[d], d, int(ny_ts(d, hms("08:19"))[0]))
        a, b = overnight_range(fr, d)
        side = oninv_side(fr.c[a:b], fr.v[a:b], s)
        if side == 0:
            continue
        t0 = int(ny_ts(d, hms("08:20") if mode == "0820" else hms("08:35"))[0])
        out.append(
            Order(
                arm=arm,
                root=root,
                sess=d,
                side=side,
                mode="open" if mode == "0820" else "last",
                t0=t0,
                t1=t0 + OPEN_WAIT_S * NS,
                target=s,
                t_hard=int(ny_ts(d, hms("11:00"))[0]),
                meta=f"{root}:{'rel' if d in cal.rel0830 else 'quiet'}",
            )
        )
    return out


def touch_side(
    o: FloatArray, h: FloatArray, lo: FloatArray, c: FloatArray, s: float, tick: float
) -> tuple[int, int]:
    """Ruling 24: (index of the first contact, side) with side +1 from above, -1 from below.

    Returns (-1, 0) if there is no contact, and (k, 0) if the approach side is undefined.
    """
    contact = (lo <= s + tick) & (h >= s - tick)
    ks = np.flatnonzero(contact)
    if len(ks) == 0:
        return -1, 0
    k = int(ks[0])
    ref = float(c[k - 1]) if k > 0 else float(o[k])
    if ref > s + tick:
        return k, 1
    if ref < s - tick:
        return k, -1
    return k, 0


def setlvl_orders(
    root: str,
    fr: Tape,
    sett: Settlements,
    fronts: Mapping[int, int],
    days: IntArray,
    cal: Calendars,
    arm_fade: str,
    arm_break: str,
) -> list[Order]:
    """SETLVL-1 fade and break orders for one root (rulings 24-25)."""
    tick = TICK[root]
    out: list[Order] = []
    for d in days.tolist():
        if d in cal.dq or d not in fronts:
            continue
        s = sett.level(fronts[d], d, int(ny_ts(d - 1, hms("18:00"))[0]))
        if not np.isfinite(s):
            continue
        a, b = overnight_range(fr, d)
        if b <= a:
            continue
        k, frm = touch_side(fr.o[a:b], fr.h[a:b], fr.lo[a:b], fr.c[a:b], s, tick)
        if k < 0 or frm == 0:
            continue
        t_close = int(fr.ts[a + k]) + MIN_NS
        # fade: against the approach; from below (frm = -1) sell
        fside = frm
        out.append(
            Order(
                arm=arm_fade,
                root=root,
                sess=d,
                side=fside,
                mode="last",
                t0=t_close,
                stop=s - fside * 3 * tick,
                target_off=6 * tick,
                hold_ns=60 * MIN_NS,
                meta="fade",
            )
        )
        cl = fr.c[a + k : b]
        thr = s - frm * 3 * tick  # from below: close >= S + 3 ticks
        brk = np.flatnonzero(cl >= thr) if frm < 0 else np.flatnonzero(cl <= thr)
        if len(brk):
            j = a + k + int(brk[0])
            out.append(
                Order(
                    arm=arm_break,
                    root=root,
                    sess=d,
                    side=-frm,
                    mode="last",
                    t0=int(fr.ts[j]) + MIN_NS,
                    stop=s,
                    target_off=6 * tick,
                    hold_ns=60 * MIN_NS,
                    meta="break",
                )
            )
    return out


def bounce_diag(
    root: str,
    fr: Tape,
    sett: Settlements,
    fronts: Mapping[int, int],
    days: IntArray,
    cal: Calendars,
) -> pd.DataFrame:
    """Ruling 27: per night, bounce of S and of 20 random levels (aggregated later)."""
    tick = TICK[root]
    rng = np.random.default_rng(SEED)
    rows: list[dict[str, Any]] = []
    for d in days.tolist():
        if d in cal.dq or d not in fronts:
            continue
        s = sett.level(fronts[d], d, int(ny_ts(d - 1, hms("18:00"))[0]))
        a, b = overnight_range(fr, d)
        if not np.isfinite(s) or b - a < 2:
            continue
        lo_w, hi_w = float(fr.lo[a:b].min()), float(fr.h[a:b].max())
        grid = np.arange(math.ceil(lo_w / tick), math.floor(hi_w / tick) + 1) * tick
        grid = grid[np.abs(grid - s) > tick + 1e-12]
        if len(grid) == 0:
            continue
        rand = rng.choice(grid, size=N_RANDOM, replace=True)
        _, s_hi = fr.bounds(d)
        rec: dict[str, Any] = {"sess": d}
        for li, lev in enumerate([s, *rand.tolist()]):
            k, side = touch_side(fr.o[a:b], fr.h[a:b], fr.lo[a:b], fr.c[a:b], lev, tick)
            key = "s" if li == 0 else f"r{li - 1}"
            for h in H_BOUNCE:
                val = math.nan
                if k >= 0 and side != 0:
                    t_end = int(fr.ts[a + k]) + (h + 1) * MIN_NS
                    q = min(int(np.searchsorted(fr.ts, t_end, "left")), s_hi) - 1
                    px = float(fr.c[q])
                    val = float(px >= lev) if side > 0 else float(px <= lev)
                rec[f"{key}_b{h}"] = val
        rows.append(rec)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------
# Bars, ATR and the G1 zigzag (rulings 17, 31)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Bars of one root (index = position); a bar is known at ``close``."""

    start: IntArray
    close: IntArray
    o: FloatArray
    h: FloatArray
    lo: FloatArray
    c: FloatArray
    sess: IntArray
    seg: IntArray
    atr_prev: FloatArray
    tod: IntArray  # New York seconds after midnight of the bar start


def wilder_atr(h: FloatArray, lo: FloatArray, c: FloatArray, seg: IntArray) -> FloatArray:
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
            pcl = cl[i - 1]
            tr = max(hl[i] - ll[i], abs(hl[i] - pcl), abs(ll[i] - pcl))
        if math.isnan(atr):
            trs.append(tr)
            if len(trs) == ATR_N:
                atr = sum(trs) / ATR_N
        else:
            atr = (atr * (ATR_N - 1) + tr) / ATR_N
        out[i] = atr
    return out


def build_bars(fr: Tape, size_min: int, *, rth_only: bool) -> Bars:
    """Bars of ``size_min`` minutes: RTH-only anchored at 08:20, or all hours anchored at 18:00."""
    if rth_only:
        mask = (fr.nyday == fr.sess) & (fr.tod >= hms("08:20")) & (fr.tod < hms("15:00"))
        rel = (fr.tod - hms("08:20")) // 60
    else:
        mask = np.ones(len(fr.ts), dtype=bool)
        open18 = ny_ts(np.unique(fr.sess) - 1, hms("18:00"))
        us = np.unique(fr.sess)
        base = open18[np.searchsorted(us, fr.sess)]
        rel = (fr.ts - base) // MIN_NS
        mask &= rel >= 0
    idx = np.flatnonzero(mask)
    bucket = rel[idx] // size_min
    sess, iid = fr.sess[idx], fr.iid[idx]
    change = np.ones(len(idx), dtype=bool)
    change[1:] = (sess[1:] != sess[:-1]) | (bucket[1:] != bucket[:-1]) | (iid[1:] != iid[:-1])
    first = np.flatnonzero(change)
    last = np.concatenate([first[1:] - 1, [len(idx) - 1]])
    g0, g1 = idx[first], idx[last]
    off = (rel[g0] - bucket[first] * size_min) * MIN_NS
    start = fr.ts[g0] - off
    h = np.maximum.reduceat(fr.h[idx], first)
    lo = np.minimum.reduceat(fr.lo[idx], first)
    c = fr.c[g1]
    contract = iid[first]
    seg = np.concatenate([[0], np.cumsum(contract[1:] != contract[:-1])]).astype(np.int64)
    atr = wilder_atr(h, lo, c, seg)
    atr_prev = np.full(len(c), np.nan)
    atr_prev[1:] = atr[:-1]
    atr_prev[np.r_[True, seg[1:] != seg[:-1]]] = np.nan
    tod = fr.tod[g0] - (rel[g0] - bucket[first] * size_min) * 60
    return Bars(
        start=start,
        close=start + size_min * MIN_NS,
        o=fr.o[g0],
        h=h,
        lo=lo,
        c=c,
        sess=sess[first],
        seg=seg,
        atr_prev=atr_prev,
        tod=tod,
    )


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
    """G1 ATR zigzag on bars ``i0..i1-1`` (one segment), causal (PAT-2 screen A implementation).

    A swing high at the running extreme is confirmed on the first later bar whose low is at least
    ``k x A`` below it (A = ATR of the previous bar). Mirror for lows. The new leg's running extreme
    starts from the bars after the confirmed pivot. Before the first pivot both directions are
    tracked; if both confirm on one bar, the older extreme wins.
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


def all_pivots(b: Bars) -> Pivots:
    """Zigzag of every contract segment, concatenated in time order."""
    out = Pivots()
    cuts = np.flatnonzero(np.r_[True, b.seg[1:] != b.seg[:-1]])
    ends = np.r_[cuts[1:], len(b.seg)]
    for i0, i1 in zip(cuts.tolist(), ends.tolist(), strict=True):
        pv = zigzag(b.h, b.lo, b.atr_prev, i0, i1)
        out.kind += pv.kind
        out.price += pv.price
        out.tp += pv.tp
        out.tk += pv.tk
    return out


def last_pivots(b: Bars, pv: Pivots) -> tuple[IntArray, IntArray]:
    """Per bar, the index (into ``pv``) of the last confirmed high and low as of it (-1: none)."""
    n = len(b.c)
    hi_o, lo_o = np.full(n, -1, np.int64), np.full(n, -1, np.int64)
    p, hi, lw = 0, -1, -1
    for t in range(n):
        if t == 0 or b.seg[t] != b.seg[t - 1]:
            hi = lw = -1
        while p < len(pv.tk) and pv.tk[p] <= t:
            if b.seg[pv.tk[p]] == b.seg[t]:
                if pv.kind[p] > 0:
                    hi = p
                else:
                    lw = p
            p += 1
        hi_o[t], lo_o[t] = hi, lw
    return hi_o, lo_o


# ---------------------------------------------------------------------------------------------
# SMT-1 (rulings 17-21)
# ---------------------------------------------------------------------------------------------


def event_secs(d: int, cal: Calendars) -> list[int]:
    """Event times of a session date for the SMT-1 trigger exclusion (ruling 19)."""
    ev: list[int] = []
    if d in cal.rel0830:
        ev.append(hms("08:30"))
    if d in cal.rel1000:
        ev.append(hms("10:00"))
    ev.extend(cal.fomc.get(d, ()))
    ev.extend(cal.auctions.get(d, ()))
    return ev


@dataclass(frozen=True, slots=True, kw_only=True)
class SmtTrigger:
    """One SMT-1 trigger on ZN bar ``t``."""

    t: int
    side: int
    stop: float
    target: float


def smt_triggers(
    zn: Bars, pz: Pivots, x: Bars, px_: Pivots, ok_days: frozenset[int], cal: Calendars
) -> list[SmtTrigger]:
    """SMT-1 triggers of ZN against correlate ``x`` (rulings 18-19)."""
    tick = TICK["ZN"]
    zh, zl = last_pivots(zn, pz)
    xh, xl = last_pivots(x, px_)
    used: set[int] = set()
    out: list[SmtTrigger] = []
    last_ok = hms("14:45")
    for t in range(len(zn.c)):
        for kind in (1, -1):
            pi = int(zh[t] if kind > 0 else zl[t])
            if pi < 0 or pi in used:
                continue
            lev = pz.price[pi]
            if not (zn.c[t] > lev if kind > 0 else zn.c[t] < lev):
                continue
            used.add(pi)
            d = int(zn.sess[t])
            s0 = int(zn.tod[t])
            if d not in ok_days or s0 > last_ok:
                continue
            if any(s0 <= e < s0 + 300 for e in event_secs(d, cal)):
                continue
            jx = int(np.searchsorted(x.close, zn.close[t], "right")) - 1
            if jx < 0:
                continue
            xp = int(xh[jx] if kind > 0 else xl[jx])
            if xp < 0:
                continue
            ja = int(np.searchsorted(x.start, zn.start[pz.tp[pi]], "left"))
            if ja > jx or x.seg[ja] != x.seg[jx]:
                continue
            if kind > 0:
                diverge = float(x.h[ja : jx + 1].max()) < px_.price[xp]
            else:
                diverge = float(x.lo[ja : jx + 1].min()) > px_.price[xp]
            if not diverge:
                continue
            opp = int(zl[t] if kind > 0 else zh[t])
            target = pz.price[opp] if opp >= 0 else math.nan
            tp_ = pz.tp[pi]
            if kind > 0:
                stop = float(zn.h[tp_ : t + 1].max()) + tick
            else:
                stop = float(zn.lo[tp_ : t + 1].min()) - tick
            out.append(SmtTrigger(t=t, side=-kind, stop=stop, target=target))
    return out


def smt_orders(zn: Bars, trig: Sequence[SmtTrigger], arm: str, *, curve: bool) -> list[Order]:
    """Orders of SMT-1 triggers (ruling 20; ``curve``: ruling 21, ZB second leg, no stop)."""
    out: list[Order] = []
    for tr in trig:
        if not np.isfinite(tr.target):
            continue
        d = int(zn.sess[tr.t])
        t0 = int(zn.close[tr.t])
        out.append(
            Order(
                arm=arm,
                root="ZN",
                sess=d,
                side=tr.side,
                mode="open",
                t0=t0,
                t1=t0 + SMT_WAIT_S * NS,
                stop=math.nan if curve else tr.stop,
                target=tr.target,
                hold_ns=60 * MIN_NS,
                t_hard=int(ny_ts(d, hms("14:55"))[0]),
                leg2="ZB" if curve else "",
            )
        )
    return out


# ---------------------------------------------------------------------------------------------
# FVG-1 (rulings 31-33)
# ---------------------------------------------------------------------------------------------


def fvg_orders(
    root: str,
    b: Bars,
    fr: Tape,
    levels: Mapping[tuple[int, int], Any],
    fronts: Mapping[int, int],
    days: IntArray,
    ok_days: frozenset[int],
    w0: str,
    w1: str,
    arm: str,
) -> list[Order]:
    """FVG-1 limit orders for the window ``w0..w1`` (entry window one hour after ``w1``)."""
    tick = TICK[root]
    out: list[Order] = []
    us = np.unique(b.sess)
    lo_i = np.searchsorted(b.sess, us, "left")
    hi_i = np.searchsorted(b.sess, us, "right")
    rng = {int(s): (int(a), int(c)) for s, a, c in zip(us, lo_i, hi_i, strict=True)}
    pos = {int(d): k for k, d in enumerate(days.tolist())}
    for d in days.tolist():
        if d not in ok_days or d not in rng or pos[d] == 0:
            continue
        a, c = rng[d]
        t_w0, t_w1 = int(ny_ts(d, hms(w0))[0]), int(ny_ts(d, hms(w1))[0])
        cand = [t for t in range(a + 2, c) if t_w0 <= b.start[t] < t_w1]
        if not cand:
            continue
        last_in = max(t for t in range(a, c) if b.start[t] < t_w1)
        pe, _ = clock_px(fr, d, t_w1)
        close_end = float(pe[0])
        if not np.isfinite(close_end):
            continue
        best: tuple[int, int, float, float] | None = None
        for t in cand:
            atr = b.atr_prev[t]
            if not atr > 0:
                continue
            if b.lo[t] > b.h[t - 2] and b.lo[t] - b.h[t - 2] >= FVG_K * atr:
                side, bot, top = 1, float(b.h[t - 2]), float(b.lo[t])
            elif b.h[t] < b.lo[t - 2] and b.lo[t - 2] - b.h[t] >= FVG_K * atr:
                side, bot, top = -1, float(b.h[t]), float(b.lo[t - 2])
            else:
                continue
            later = b.c[t + 1 : last_in + 1]
            if side > 0:
                ok = not bool((later < bot).any()) and close_end > top
            else:
                ok = not bool((later > top).any()) and close_end < bot
            if ok:
                best = (t, side, bot, top)
        if best is None:
            continue
        _, side, bot, top = best
        prev = levels.get((int(days[pos[d] - 1]), fronts[d]))
        if prev is None:
            continue
        if side > 0:
            limit, stop, target = top, bot - tick, float(prev[0])
            if not target >= limit + tick:
                continue
        else:
            limit, stop, target = bot, top + tick, float(prev[1])
            if not target <= limit - tick:
                continue
        out.append(
            Order(
                arm=arm,
                root=root,
                sess=d,
                side=side,
                mode="limit",
                t0=t_w1,
                t1=t_w1 + 60 * MIN_NS,
                limit=limit,
                stop=stop,
                target=target,
                t_hard=int(ny_ts(d, hms("14:55"))[0]),
            )
        )
    return out


# ---------------------------------------------------------------------------------------------
# RELBRK-1 (ruling 34)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BreakCand:
    """Fresh prior-session levels of one release day (lows for side -1, highs for side +1)."""

    arm: str
    root: str
    sess: int
    side: int
    levels: tuple[float, ...]
    hold_s: int
    meta: str


def relbrk_cands(
    root: str,
    fr: Tape,
    levels: Mapping[tuple[int, int], Any],
    fronts: Mapping[int, int],
    days: IntArray,
    cal: Calendars,
    arm: str,
    side: int,
    hold_s: int,
) -> list[BreakCand]:
    """Release days with at least one fresh level (ruling 34)."""
    out: list[BreakCand] = []
    for k in range(1, len(days)):
        d = int(days[k])
        if d not in cal.rel0830 or d in cal.dq or d not in fronts:
            continue
        prev = levels.get((int(days[k - 1]), fronts[d]))
        if prev is None:
            continue
        rh, rl, gh, gl, _ = prev
        cand = (rl, gl) if side < 0 else (rh, gh)
        a, _ = fr.bounds(d)
        b = int(np.searchsorted(fr.ts, ny_ts(d, hms("08:30"))[0], "left"))
        fresh: list[float] = []
        for lev in cand:
            if not np.isfinite(lev):
                continue
            if b > a:
                seen = fr.lo[a:b].min() < lev if side < 0 else fr.h[a:b].max() > lev
                if seen:
                    continue
            fresh.append(float(lev))
        if fresh:
            meta = "bls" if d in cal.bls else "thu"
            out.append(
                BreakCand(
                    arm=arm,
                    root=root,
                    sess=d,
                    side=side,
                    levels=tuple(fresh),
                    hold_s=hold_s,
                    meta=meta,
                )
            )
    return out


def relbrk_trade(tp: Tape, bc: BreakCand, rt: float) -> dict[str, Any] | None:
    """Trigger, entry at px(s + 61 s) and exit at px(entry + hold) on 1-second bars."""
    d = bc.sess
    a = int(np.searchsorted(tp.ts, ny_ts(d, hms("08:30"))[0], "left"))
    b = int(np.searchsorted(tp.ts, ny_ts(d, hms("08:45"))[0], "left"))
    lo_s, hi_s = tp.bounds(d)
    a, b = max(a, lo_s), min(b, hi_s)
    if b <= a:
        return None
    first = b
    for lev in bc.levels:
        hit = tp.lo[a:b] < lev if bc.side < 0 else tp.h[a:b] > lev
        f = np.flatnonzero(hit)
        if len(f):
            first = min(first, a + int(f[0]))
    if first >= b:
        return None
    t_entry = int(tp.ts[first]) + 61 * NS
    ie = int(idx_before(tp, d, t_entry)[0])
    ix = int(idx_before(tp, d, t_entry + bc.hold_s * NS)[0])
    if ie < 0:
        return None
    p_in = float(tp.c[ie])
    p_out = float(tp.c[ix]) if ix > ie else p_in
    return {
        "sess": d,
        "side": bc.side,
        "gross": bc.side * float(ybp(p_out, p_in, bc.root)),
        "cost": rt,
        "stress": float(stress_bp(p_in, bc.root)),
        "legs": 1,
        "meta": f"{bc.root}:{bc.meta}",
        "reason": "time",
    }


# ---------------------------------------------------------------------------------------------
# Statistics (rulings 10-12)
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
    """Mean / (sd / sqrt(n)) of per-event values."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def window_days(all_days: IntArray, name: str) -> IntArray:
    """Sessions of a window."""
    lo, hi = WINDOWS[name]
    return all_days[(all_days >= day_num(lo)) & (all_days <= day_num(hi))]


def daily_series(tr: pd.DataFrame, days: IntArray, col: str = "net") -> FloatArray:
    """Per-session sum of ``col`` on ``days``, zero where no trade."""
    s = tr.groupby("sess")[col].sum() if len(tr) else pd.Series(dtype=float)
    return np.asarray(s.reindex(days, fill_value=0.0).to_numpy(), dtype=float)


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def window_stats(tr: pd.DataFrame, days: IntArray, v2_bp: float | None) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    tr = tr[np.isin(tr["sess"].to_numpy(dtype=np.int64), days)].copy()
    tr["net"] = tr["gross"] - tr["cost"]
    tr["net_stress"] = tr["gross"] - tr["stress"]
    n = len(tr)
    daily = daily_series(tr, days)
    out: dict[str, Any] = {"trades": n, "sessions": len(days)}
    if n == 0:
        out |= {"gross": math.nan, "net": math.nan, "t_floored": math.nan, "t_iid_trade": math.nan}
        return out
    yrs = pd.to_datetime(tr["sess"].astype(np.int64) * DAY_NS).dt.year.to_numpy()
    by_year = tr.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    total = float(tr["net"].sum())
    best = np.sort(daily)[::-1]
    ex5 = np.sort(daily)[: max(len(daily) - BEST_N, 0)]
    side = tr["side"].to_numpy()
    out |= {
        "gross": r4(tr["gross"].mean()),
        "net": r4(tr["net"].mean()),
        "gross_over_rt": r4(tr["gross"].mean() / tr["cost"].mean()),
        "net_stress": r4(tr["net_stress"].mean()),
        "t_floored": r4(floored_t(daily)),
        "t_floored_stress": r4(floored_t(daily_series(tr, days, "net_stress"))),
        "t_iid_trade": r4(iid_t(tr["net"].to_numpy(dtype=float))),
        "t_gross_floored": r4(floored_t(daily_series(tr, days, "gross"))),
        "sd_net_trade": r4(tr["net"].std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4((tr["net"] > 0).mean()),
        "net_sum": r4(total),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(ex5.mean()) if len(ex5) else math.nan,
        "top5_share": r4(best[:BEST_N].sum() / total) if total > 0 else math.nan,
        "long": {
            "n": int((side > 0).sum()),
            "net": r4(tr.loc[side > 0, "net"].mean()) if (side > 0).any() else math.nan,
        },
        "short": {
            "n": int((side < 0).sum()),
            "net": r4(tr.loc[side < 0, "net"].mean()) if (side < 0).any() else math.nan,
        },
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
        "trades_per_year": r4(n / (len(days) / 252.0)),
        "exit_reasons": {str(k): int(v) for k, v in tr["reason"].value_counts().items()},
    }
    if v2_bp is not None:
        nv2 = tr["gross"] - 2.0 * tr["legs"] * v2_bp
        out["desk_v2"] = {
            "net": r4(nv2.mean()),
            "t_floored": r4(floored_t(daily_series(tr.assign(v2=nv2), days, "v2"))),
        }
    return out


def l0_gates(dev: Mapping[str, Any], tr_dev: pd.DataFrame) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 11)."""
    if dev["trades"] == 0:
        return {"pass": False, "underpowered": True, "verdict": "no trades"}
    net = tr_dev["gross"] - tr_dev["cost"]
    yrs = pd.to_datetime(tr_dev["sess"].astype(np.int64) * DAY_NS).dt.year.to_numpy()
    sub = {
        k: r4(float(net[(yrs >= a) & (yrs <= b)].mean()))
        if ((yrs >= a) & (yrs <= b)).any()
        else math.nan
        for k, (a, b) in SUBPERIODS.items()
    }
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    mde = 2.0 * sd / math.sqrt(4.0 * dev["trades_per_year"]) if dev["trades_per_year"] else math.nan
    rt = float(tr_dev["cost"].mean())
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross"] >= GROSS_MULTIPLE * rt),
        "val_mde_le_dev_mean": bool(np.isfinite(mde) and mde <= dev["net"]),
    }
    under = dev["trades"] < UNDERPOWERED_N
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


def book_checks(
    st: Mapping[str, Mapping[str, Any]], eom_corr: float, eligible: bool
) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling 11); only H1 is eligible."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(np.isfinite(x) and x > 0)

    c = {
        "dev_net_gt_0": pos(dev.get("net", math.nan)),
        "val_net_gt_0": pos(val.get("net", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(np.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
        "recent_net_gt_0": pos(rec.get("net", math.nan)),
    }
    return {
        "checks": c,
        "eligible_arm": eligible,
        "candidate": eligible and all(c.values()),
        "eom_corr_devval": r4(eom_corr),
    }


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items() if np.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if np.isfinite(t) else math.nan


def bounce_summary(diag: pd.DataFrame, days: IntArray) -> dict[str, Any]:
    """Ruling 27 aggregates of one root and window."""
    df = diag[diag["sess"].isin(days.tolist())] if len(diag) else diag
    out: dict[str, Any] = {"nights": len(df)}
    for h in H_BOUNCE:
        if len(df) == 0:
            continue
        real = df[f"s_b{h}"].to_numpy(dtype=float)
        rnd = df[[f"r{j}_b{h}" for j in range(N_RANDOM)]].to_numpy(dtype=float)
        ctrl_night = np.nanmean(np.where(np.isfinite(rnd), rnd, np.nan), axis=1)
        ok = np.isfinite(real) & np.isfinite(ctrl_night)
        diff = real[ok] - ctrl_night[ok]
        rate_real = float(np.nanmean(real)) if np.isfinite(real).any() else math.nan
        set_rates = np.array(
            [float(np.nanmean(rnd[:, j])) for j in range(N_RANDOM) if np.isfinite(rnd[:, j]).any()]
        )
        out[f"h{h}"] = {
            "touches": int(np.isfinite(real).sum()),
            "rate_real": r4(rate_real),
            "rate_control": r4(float(np.nanmean(rnd))) if np.isfinite(rnd).any() else math.nan,
            "excess_pp": r4(100.0 * float(diff.mean())) if len(diff) else math.nan,
            "t_floored": r4(floored_t(diff)),
            "random_set_p": r4(float((set_rates >= rate_real).mean()))
            if len(set_rates)
            else math.nan,
        }
    return out


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------

ARMS: Final[dict[str, tuple[str, ...]]] = {
    "TAILREV-1": ("TAILREV-1/H1/zn-open", "TAILREV-1/S1/zn-close", "TAILREV-1/S2/strip"),
    "SMT-1": ("SMT-1/H1/zn-vs-zb", "SMT-1/S1/zn-vs-zf", "SMT-1/S2/curve"),
    "ONINV-1": ("ONINV-1/H1/zn-0820", "ONINV-1/S1/zn-0835", "ONINV-1/S2/zf-zb"),
    "SETLVL-1": ("SETLVL-1/H1/zb-fade", "SETLVL-1/S1/zb-break", "SETLVL-1/S2/zn"),
    "OPENVOL-1": ("OPENVOL-1/H1/zn-all", "OPENVOL-1/S1/zn-overnight", "OPENVOL-1/S2/zf-zb"),
    "FVG-1": ("FVG-1/H1/zn-1011", "FVG-1/S1/zn-0304", "FVG-1/S2/zn-5m"),
    "RELBRK-1": (
        "RELBRK-1/H1/zn-low",
        "RELBRK-1/S1/zn-low-15",
        "RELBRK-1/S2/zn-high",
        "RELBRK-1/S3/zb-low",
    ),
}


def desk_round_trips() -> dict[str, float]:
    """desk-v1 round trip at USD 3k DV01 per root (ruling 9); never written out."""
    a = desk_cost.parse((DATA_DIR / "studies" / "l0b30" / "desk_cost.toml").read_text())
    b = desk_cost.parse((DATA_DIR / "studies" / "l0b11" / "desk_cost.toml").read_text())
    for r in ("ZF", "ZN", "ZB"):
        if a[r] != b[r]:
            msg = f"desk tables differ for {r}"
            raise AssertionError(msg)
    src = {"ZF": a, "ZN": a, "ZB": a, "UB": b}
    return {r: float(t[r].round_trip_bp(DECISION_K)) for r, t in src.items()}


def eom_series() -> pd.Series:
    """EOM-1 proxy daily net (ruling 12), development and validation, keyed by epoch day."""
    s = pd.concat([eom1_mtm("development"), eom1_mtm("validation")])
    return pd.Series(s.to_numpy(dtype=float), index=[day_num(d) for d in s.index])


def resolve_all(
    orders: Sequence[Order],
    cands: Sequence[BreakCand],
    fronts: Mapping[str, Mapping[int, int]],
    rt: Mapping[str, float],
) -> dict[str, list[dict[str, Any]]]:
    """Resolve every order and break candidate year by year on 1-second bars."""
    rows: dict[str, list[dict[str, Any]]] = {}
    years = sorted({num_day(o.sess).year for o in orders} | {num_day(c.sess).year for c in cands})
    for y in years:
        oy = [o for o in orders if num_day(o.sess).year == y]
        cy = [c for c in cands if num_day(c.sess).year == y]
        roots = sorted({o.root for o in oy} | {o.leg2 for o in oy if o.leg2} | {c.root for c in cy})
        tapes = {r: load_seconds(r, y, fronts[r]) for r in roots}
        for od in oy:
            f = resolve(tapes[od.root], od, TICK[od.root])
            if f is None:
                continue
            gross = od.side * float(ybp(f.exit, f.entry, od.root))
            cost, stress, legs = rt[od.root], float(stress_bp(f.entry, od.root)), 1
            if od.leg2:
                p2_in, p2_out = leg2_prices(tapes[od.leg2], od.sess, od.t0, f.x_clock)
                if not np.isfinite(p2_in):
                    continue
                gross -= od.side * float(ybp(p2_out, p2_in, od.leg2))
                cost += rt[od.leg2]
                stress += float(stress_bp(p2_in, od.leg2))
                legs = 2
            rows.setdefault(od.arm, []).append(
                {
                    "sess": od.sess,
                    "side": od.side,
                    "gross": gross,
                    "cost": cost,
                    "stress": stress,
                    "legs": legs,
                    "meta": od.meta or od.root,
                    "reason": f.reason,
                }
            )
        for bc in cy:
            r = relbrk_trade(tapes[bc.root], bc, rt[bc.root])
            if r is not None:
                rows.setdefault(bc.arm, []).append(r)
        print(f"year {y}: {len(oy)} orders, {len(cy)} break candidates", flush=True)
    return rows


def main() -> None:
    """Run every arm and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    v2_env = os.environ.get("UST_DESK_V2_BP")
    v2_bp = float(v2_env) if v2_env else None
    cal = load_calendars()
    rt = desk_round_trips()
    roots = ("ZN", "ZF", "ZB", "UB")
    fronts = {r: front_map(r) for r in roots}
    mins: dict[str, Tape] = {}
    lev: dict[str, dict[tuple[int, int], Any]] = {}
    for r in roots:
        mins[r], lev[r] = load_minutes(r, fronts[r])
    days = session_list(mins["ZN"])
    ok_days = frozenset(d for d in days.tolist() if d not in cal.dq)
    sett = {r: load_settlements(r) for r in ("ZN", "ZF", "ZB")}
    arms: dict[str, pd.DataFrame] = {}
    diag: dict[str, Any] = {}

    # ---- TAILREV-1
    trs = {
        r: tailrev_trades(r, mins[r], lev[r], fronts[r], days, cal, rt[r], "open") for r in roots
    }
    arms["TAILREV-1/H1/zn-open"] = trs["ZN"]
    arms["TAILREV-1/S1/zn-close"] = tailrev_trades(
        "ZN", mins["ZN"], lev["ZN"], fronts["ZN"], days, cal, rt["ZN"], "close"
    )
    arms["TAILREV-1/S2/strip"] = pd.concat([trs[r] for r in roots], ignore_index=True)

    # ---- OPENVOL-1
    ov = {r: openvol_trades(r, mins[r], days, cal, rt[r], OV_WINDOWS) for r in ("ZN", "ZF", "ZB")}
    arms["OPENVOL-1/H1/zn-all"] = ov["ZN"]
    arms["OPENVOL-1/S1/zn-overnight"] = ov["ZN"][
        ov["ZN"]["meta"].isin(["ZN:1800", "ZN:tokyo", "ZN:0300"])
    ].reset_index(drop=True)
    arms["OPENVOL-1/S2/zf-zb"] = pd.concat([ov["ZF"], ov["ZB"]], ignore_index=True)
    ov_tokyo = openvol_trades("ZN", mins["ZN"], days, cal, rt["ZN"], ("tokyo0900",))

    # ---- orders for 1-second resolution
    orders: list[Order] = []
    orders += oninv_orders(
        "ZN", mins["ZN"], sett["ZN"], fronts["ZN"], days, cal, "ONINV-1/H1/zn-0820", "0820"
    )
    orders += oninv_orders(
        "ZN", mins["ZN"], sett["ZN"], fronts["ZN"], days, cal, "ONINV-1/S1/zn-0835", "0835"
    )
    for r in ("ZF", "ZB"):
        orders += oninv_orders(
            r, mins[r], sett[r], fronts[r], days, cal, "ONINV-1/S2/zf-zb", "0820"
        )
    orders += setlvl_orders(
        "ZB",
        mins["ZB"],
        sett["ZB"],
        fronts["ZB"],
        days,
        cal,
        "SETLVL-1/H1/zb-fade",
        "SETLVL-1/S1/zb-break",
    )
    orders += setlvl_orders(
        "ZN", mins["ZN"], sett["ZN"], fronts["ZN"], days, cal, "SETLVL-1/S2/zn", "SETLVL-1/S2/zn"
    )
    bars5 = {r: build_bars(mins[r], 5, rth_only=True) for r in ("ZN", "ZB", "ZF")}
    piv5 = {r: all_pivots(b) for r, b in bars5.items()}
    trig_zb = smt_triggers(bars5["ZN"], piv5["ZN"], bars5["ZB"], piv5["ZB"], ok_days, cal)
    trig_zf = smt_triggers(bars5["ZN"], piv5["ZN"], bars5["ZF"], piv5["ZF"], ok_days, cal)
    orders += smt_orders(bars5["ZN"], trig_zb, "SMT-1/H1/zn-vs-zb", curve=False)
    orders += smt_orders(bars5["ZN"], trig_zf, "SMT-1/S1/zn-vs-zf", curve=False)
    orders += smt_orders(bars5["ZN"], trig_zb, "SMT-1/S2/curve", curve=True)
    diag["smt_triggers"] = {"zb": len(trig_zb), "zf": len(trig_zf)}
    b3 = build_bars(mins["ZN"], 3, rth_only=False)
    b5a = build_bars(mins["ZN"], 5, rth_only=False)
    no1000 = frozenset(d for d in ok_days if d not in cal.rel1000)
    orders += fvg_orders(
        "ZN",
        b3,
        mins["ZN"],
        lev["ZN"],
        fronts["ZN"],
        days,
        no1000,
        "10:00",
        "11:00",
        "FVG-1/H1/zn-1011",
    )
    orders += fvg_orders(
        "ZN",
        b3,
        mins["ZN"],
        lev["ZN"],
        fronts["ZN"],
        days,
        ok_days,
        "03:00",
        "04:00",
        "FVG-1/S1/zn-0304",
    )
    orders += fvg_orders(
        "ZN",
        b5a,
        mins["ZN"],
        lev["ZN"],
        fronts["ZN"],
        days,
        no1000,
        "10:00",
        "11:00",
        "FVG-1/S2/zn-5m",
    )
    cands: list[BreakCand] = []
    cands += relbrk_cands(
        "ZN", mins["ZN"], lev["ZN"], fronts["ZN"], days, cal, "RELBRK-1/H1/zn-low", -1, 3600
    )
    cands += relbrk_cands(
        "ZN", mins["ZN"], lev["ZN"], fronts["ZN"], days, cal, "RELBRK-1/S1/zn-low-15", -1, 900
    )
    cands += relbrk_cands(
        "ZN", mins["ZN"], lev["ZN"], fronts["ZN"], days, cal, "RELBRK-1/S2/zn-high", 1, 3600
    )
    cands += relbrk_cands(
        "ZB", mins["ZB"], lev["ZB"], fronts["ZB"], days, cal, "RELBRK-1/S3/zb-low", -1, 3600
    )
    diag["orders"] = {
        a: sum(1 for o in orders if o.arm == a) for a in sorted({o.arm for o in orders})
    }
    diag["break_candidates"] = {
        a: sum(1 for c in cands if c.arm == a) for a in sorted({c.arm for c in cands})
    }
    bounce = {r: bounce_diag(r, mins[r], sett[r], fronts[r], days, cal) for r in ("ZB", "ZN")}
    rows = resolve_all(orders, cands, fronts, rt)
    for card_arms in ARMS.values():
        for a in card_arms:
            if a not in arms:
                arms[a] = trades_frame(rows.get(a, []))

    # ---- statistics
    eom = eom_series()
    dv = np.concatenate([window_days(days, "development"), window_days(days, "validation")])
    eom_dv = eom.reindex(dv).to_numpy(dtype=float)
    stats: dict[str, dict[str, Any]] = {}
    gates: dict[str, Any] = {}
    book: dict[str, Any] = {}
    for a, tr in arms.items():
        stats[a] = {w: window_stats(tr, window_days(days, w), v2_bp) for w in WINDOWS}
        tr_dev = tr[np.isin(tr["sess"].to_numpy(dtype=np.int64), window_days(days, "development"))]
        gates[a] = l0_gates(stats[a]["development"], tr_dev)
        dser = daily_series(tr.assign(net=tr["gross"] - tr["cost"]), dv)
        ok = np.isfinite(eom_dv)
        c = (
            float(np.corrcoef(dser[ok], eom_dv[ok])[0, 1])
            if dser[ok].std() > 0 and eom_dv[ok].std() > 0
            else math.nan
        )
        book[a] = book_checks(stats[a], c, a.split("/")[1] == "H1")
    holm_p = {
        card: holm({a: p_two(stats[a]["development"].get("t_floored", math.nan)) for a in names})
        for card, names in ARMS.items()
    }
    rb = stats["RELBRK-1/H1/zn-low"]
    relbrk_rule = {
        "val_net_gt_0": bool(
            np.isfinite(rb["validation"].get("net", math.nan)) and rb["validation"]["net"] > 0
        ),
        "val_t_ge_2": bool(rb["validation"].get("t_floored", math.nan) >= T_GATE),
        "recent_net_gt_0": bool(
            np.isfinite(rb["recent"].get("net", math.nan)) and rb["recent"]["net"] > 0
        ),
    }
    relbrk_rule["pass"] = all(relbrk_rule.values())

    def split(a: str, metas: Sequence[str], frame: pd.DataFrame | None = None) -> dict[str, Any]:
        tr = arms[a] if frame is None else frame
        return {
            m: {w: window_stats(tr[tr["meta"] == m], window_days(days, w), v2_bp) for w in WINDOWS}
            for m in metas
        }

    diag["oninv_release_split"] = {
        a: split(a, ["ZN:rel", "ZN:quiet"]) for a in ("ONINV-1/H1/zn-0820", "ONINV-1/S1/zn-0835")
    }
    diag["oninv_s2_roots"] = split("ONINV-1/S2/zf-zb", ["ZF:rel", "ZF:quiet", "ZB:rel", "ZB:quiet"])
    diag["setlvl_s2_parts"] = split("SETLVL-1/S2/zn", ["fade", "break"])
    diag["tailrev_s2_roots"] = split("TAILREV-1/S2/strip", list(roots))
    diag["openvol_h1_windows"] = split("OPENVOL-1/H1/zn-all", [f"ZN:{w}" for w in OV_WINDOWS])
    diag["openvol_s2_roots"] = split(
        "OPENVOL-1/S2/zf-zb", [f"{r}:{w}" for r in ("ZF", "ZB") for w in OV_WINDOWS]
    )
    diag["openvol_tokyo0900_zn"] = {
        w: window_stats(ov_tokyo, window_days(days, w), v2_bp) for w in WINDOWS
    }
    diag["relbrk_split"] = {
        a: split(a, [f"{a.split('/')[2][:2].upper()}:bls", f"{a.split('/')[2][:2].upper()}:thu"])
        for a in ARMS["RELBRK-1"]
    }
    diag["setlvl_bounce"] = {
        r: {w: bounce_summary(bounce[r], window_days(days, w)) for w in WINDOWS} for r in bounce
    }
    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "max_session_loaded": max(SEALED_MAX).isoformat(),
        "sessions": {w: len(window_days(days, w)) for w in WINDOWS},
        "desk_v2_computed": v2_bp is not None,
        "stats": stats,
        "l0": gates,
        "book": book,
        "holm_dev": holm_p,
        "relbrk_pass_rule": relbrk_rule,
        "diagnostics": diag,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    write_trials(stats, gates, book, holm_p, relbrk_rule, code)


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
    holm_p: Mapping[str, Mapping[str, float]],
    relbrk_rule: Mapping[str, bool],
    code: str,
) -> None:
    """One row per arm x sample x metric (no nulls)."""
    rows: list[dict[str, Any]] = []
    metrics: Sequence[tuple[str, str, str]] = (
        ("trades", "count", "events"),
        ("gross", "bp", "mean gross bp/event"),
        ("net", "bp", "mean net bp/event desk-v1 3k"),
        ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
        ("t_iid_trade", "t", "net per-event iid t"),
        ("net_stress", "bp", "mean net bp/event, one tick per side + fees"),
        ("gross_over_rt", "ratio", "mean gross over mean desk-v1 round trip"),
        ("top5_share", "share", "five best days' share of window net"),
    )

    def row(cid: str, sample: str, metric: str, value: float, unit: str, n: int, note: str) -> None:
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
                "note": f"{NOTE}: {note}",
            }
        )

    for name, by_w in stats.items():
        for w, st in by_w.items():
            n = int(st["trades"])
            for key, unit, note in metrics:
                v = st.get(key, math.nan)
                if isinstance(v, int | float) and np.isfinite(v):
                    row(name, w, key, float(v), unit, n, note)
        dev_n = int(by_w["development"]["trades"])
        row(
            name,
            "development",
            "l0_pass",
            float(gates[name]["pass"]),
            "pass",
            dev_n,
            f"L0 verdict {gates[name]['verdict']}",
        )
        card = name.split("/")[0]
        hp = holm_p[card].get(name, math.nan)
        if np.isfinite(hp):
            row(
                name,
                "development",
                "holm_p",
                hp,
                "p",
                dev_n,
                "Holm-adjusted p over the card's arms",
            )
        row(
            name,
            "validation",
            "book_candidate",
            float(book[name]["candidate"]),
            "pass",
            int(by_w["validation"]["trades"]),
            "book admission incl. recent net > 0 (H1 only)",
        )
    rb = "RELBRK-1/H1/zn-low"
    row(
        rb,
        "validation",
        "relbrk_pass",
        float(relbrk_rule["pass"]),
        "pass",
        int(stats[rb]["validation"]["trades"]),
        "batch rule: validation net > 0, floored t >= 2.0, recent net > 0",
    )
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
