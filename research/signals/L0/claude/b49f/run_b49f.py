# ruff: noqa: PLR0915
"""L0 batch 49 screen F (Claude): REBALTH-1 and FOMCSIGN-1 on 1-minute bars.

Binding cards: ``research/signals/L0/batch_2026-12-10_b49_advisers.md`` (REBALTH-1, FOMCSIGN-1 and
their common rules) and the common rules of ``batch_2026-12-08_b31_clocks.md``. The numbered
rulings are in ``REPORT.md`` (written before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b49f/run_b49f.py

The default run reads nothing dated 2025-01-01 or later (partitions after 2024 are never opened;
every reader filters on the session or trade date and ``guard`` raises on a later row). The card's
single post-pass read (``--post-pass-read``) is refused unless asked for. Writes ``results.json``
and ``trials.jsonl`` next to this file: aggregates only, no price level, no cost parameter.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import STIR_SWITCH, pack_legs
from ustalpha.units import spec as futures_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Tape = Mapping[tuple[date, int], tuple[IntArray, FloatArray]]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
TAG: Final = "b49f"
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
DATA_START: Final = date(2010, 6, 7)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END)
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DECISION_K: Final = 3.0
FEE_USD_SIDE: Final = 1.25
NS: Final = 1_000_000_000
MIN_NS: Final = 60 * NS
STALE_NS: Final = 15 * MIN_NS
MARK_HOUR: Final = 14
W_STAR: Final = 0.60
DELTAS: Final = (0.015, 0.020, 0.025)
LAST_N_BLOCKED: Final = 3
PRE_MIN: Final = 10
POST_MIN: Final = 20
ENTRY_MIN: Final = 21
RELEASE_MINUTES: Final = (8 * 60 + 30, 10 * 60, 13 * 60, 14 * 60)
RELEASE_BEFORE: Final = 10
RELEASE_AFTER: Final = 25
CHAIR_FROM: Final = 8 * 60
CHAIR_TO: Final = 15 * 60
SIZE_HISTORY: Final = 20
PACK: Final = (1, 4)
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CW_YEARS: Final = tuple(range(2019, 2025))
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
LOADED: dict[str, str] = {}  # input -> latest date loaded (seal record)


# ------------------------------------------------------------------ configuration and seal


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Last readable date, reported windows and output file of one run."""

    data_end: date
    windows: Mapping[str, tuple[date, date]]
    post_pass: bool
    out_name: str


def make_config(*, post_pass: bool = False) -> RunConfig:
    """The default (sealed) run, or the card's single post-pass read when asked for."""
    if post_pass:
        return RunConfig(
            data_end=POSTPASS_END,
            windows=POSTPASS_WINDOWS,
            post_pass=True,
            out_name="results_postpass.json",
        )
    return RunConfig(data_end=SEAL_END, windows=WINDOWS, post_pass=False, out_name="results.json")


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


def bar_files(root: str, end: date) -> list[str]:
    """1-minute partition files of a root for years up to ``end.year`` (later never opened)."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    out = [
        str(p)
        for y in range(DATA_START.year, end.year + 1)
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    if not out:
        msg = f"no 1-minute bars for {root}"
        raise FileNotFoundError(msg)
    return out


# ------------------------------------------------------------------ time helpers


def ny_ns(day: date, minute: int) -> int:
    """UTC ns of New York wall-clock ``minute`` after midnight on ``day``."""
    t = datetime.combine(day, time(minute // 60, minute % 60), tzinfo=NY)
    return int(pd.Timestamp(t).tz_convert("UTC").value)


def ny_minute(ts_ns: int) -> tuple[date, int]:
    """New York date and minute of day of a UTC ns timestamp."""
    t = datetime.fromtimestamp(ts_ns / NS, tz=UTC).astimezone(NY)
    return t.date(), t.hour * 60 + t.minute


# ------------------------------------------------------------------ readers

_MARK_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = $hour
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_FIRST_SQL: Final = """
SELECT session_date, instrument_id, arg_min(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = 15
    AND minute(timezone('America/New_York', ts_event)) < 15
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_DAY_SQL: Final = """
SELECT b.session_date, b.instrument_id, b.ts_event, b.close
FROM read_parquet($files) b JOIN want w ON b.session_date = w.d
WHERE b.session_date <= $d1
    AND hour(timezone('America/New_York', b.ts_event)) BETWEEN 7 AND 15
"""


def _dates(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.date


def read_marks(root: str, end: date) -> dict[tuple[date, int], float]:
    """15:00 marks of every contract of a root: (session, instrument) -> close (ruling 3)."""
    with connect_utc() as con:
        df = con.execute(
            _MARK_SQL,
            {"files": bar_files(root, end), "d0": DATA_START, "d1": end, "hour": MARK_HOUR},
        ).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(df["session_date"], df["instrument_id"], df["px"], strict=True)
    }


def read_first_after_mark(root: str, end: date) -> dict[tuple[date, int], float]:
    """Close of each contract's first bar starting 15:00-15:14 New York (ruling 15)."""
    with connect_utc() as con:
        df = con.execute(
            _FIRST_SQL, {"files": bar_files(root, end), "d0": DATA_START, "d1": end}
        ).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(df["session_date"], df["instrument_id"], df["px"], strict=True)
    }


def read_day_bars(root: str, days: Sequence[date], end: date) -> dict[tuple[date, int], Any]:
    """Bars of the given session dates, 07:00-15:59 New York: (session, iid) -> (ts, close)."""
    want = pd.DataFrame({"d": pd.Series(sorted(set(days)), dtype="object")})
    with connect_utc() as con:
        con.register("want", want)
        df = con.execute(_DAY_SQL, {"files": bar_files(root, end), "d1": end}).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    ts = pd.to_datetime(df["ts_event"], utc=True).dt.as_unit("ns").astype("int64").to_numpy()
    df = df.assign(ts=ts).sort_values(["session_date", "instrument_id", "ts"])
    out: dict[tuple[date, int], Any] = {}
    for (d, i), g in df.groupby(["session_date", "instrument_id"], sort=False):
        out[(d, int(i))] = (
            g["ts"].to_numpy(dtype=np.int64),
            g["close"].to_numpy(dtype=float),
        )
    return out


def read_fronts(roots: Sequence[str], end: date) -> dict[tuple[str, date], int]:
    """(root, session) -> front instrument id from ``rolls_volume`` (ruling 4)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"].isin(list(roots)) & r["front_id"].notna()]
    r = r.assign(session_date=_dates(r["session_date"]))
    r = r.loc[r["session_date"] <= end]
    guard("rolls_volume", r["session_date"], end)
    return {
        (str(a), d): int(f)
        for a, d, f in zip(r["root"], r["session_date"], r["front_id"], strict=True)
    }


def dv01_table(roots: Sequence[str], days: Sequence[date], end: date) -> dict[str, FloatArray]:
    """GSW ``dv01_bp`` per root and session (curve rows cut at ``end``; ruling 5)."""
    curve = load_gsw_curve()
    curve = curve.loc[curve["date"].dt.date <= end].reset_index(drop=True)
    guard("gsw_curve", curve["date"].dt.date, end)
    out: dict[str, FloatArray] = {}
    for r in roots:
        s = futures_dv01_bp_series(r, list(days), curve=curve)
        out[r] = s.to_numpy(dtype=float)
    return out


# ------------------------------------------------------------------ calendar


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Sessions (dates with a ZN front 15:00 mark), positions and month flags (ruling 2)."""

    days: list[date]
    pos: dict[date, int]
    month_last: BoolArray
    blocked: BoolArray  # among the last three sessions of the month


def make_calendar(days: Sequence[date]) -> Calendar:
    """Calendar of sorted unique sessions with month-end flags."""
    ds = sorted(set(days))
    ym = np.array([d.year * 12 + d.month for d in ds], dtype=np.int64)
    n = len(ds)
    rank_from_end = np.zeros(n, dtype=np.int64)  # 0 = last session of its month
    for i in range(n - 2, -1, -1):
        rank_from_end[i] = rank_from_end[i + 1] + 1 if ym[i] == ym[i + 1] else 0
    return Calendar(
        days=ds,
        pos={d: i for i, d in enumerate(ds)},
        month_last=rank_from_end == 0,
        blocked=rank_from_end < LAST_N_BLOCKED,
    )


# ------------------------------------------------------------------ trades and ledger


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg: root, contract, side (+1 long), entry price and dv01 of the entry session."""

    root: str
    iid: int
    side: float
    entry_px: float
    dv01_bp: float


@dataclass(slots=True, kw_only=True)
class Book:
    """Trades and ledger entries of one arm (weights: share of the book per trade)."""

    trades: list[dict[str, Any]] = field(default_factory=list)
    entries: list[tuple[int, int, float, float, float]] = field(default_factory=list)
    dropped: dict[str, int] = field(default_factory=dict)

    def drop(self, why: str) -> None:
        """Count a trade not taken."""
        self.dropped[why] = self.dropped.get(why, 0) + 1


def leg_ledger(
    entry_px: float,
    mark_idx: IntArray,
    mark_px: FloatArray,
    first_idx: int,
    exit_idx: int,
) -> tuple[IntArray, FloatArray] | None:
    """Points gained by a long leg at each mark from ``first_idx`` to ``exit_idx`` (ruling 7).

    Returns None when the contract has no mark on the exit session.
    """
    sel = (mark_idx >= first_idx) & (mark_idx <= exit_idx)
    idx, px = mark_idx[sel], mark_px[sel]
    if len(idx) == 0 or int(idx[-1]) != exit_idx:
        return None
    prev = np.concatenate([[entry_px], px[:-1]])
    return idx, px - prev


def stress_side_bp(root: str, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, one side, bp of yield per 3k unit (ruling 6)."""
    s = futures_spec(root)
    dv01_usd = dv01_bp * 1e-4 * s.face_usd
    return s.tick * 100.0 / dv01_bp + FEE_USD_SIDE / dv01_usd


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Marks by root and contract (session index arrays), costs and dv01 per root."""

    marks: Mapping[str, Mapping[int, tuple[IntArray, FloatArray]]]
    rt_bp: Mapping[str, float]
    dv01: Mapping[str, FloatArray]


def marks_by_contract(
    marks: Mapping[tuple[date, int], float], cal: Calendar
) -> dict[int, tuple[IntArray, FloatArray]]:
    """Marks of each contract on calendar sessions, sorted by session index."""
    tmp: dict[int, list[tuple[int, float]]] = {}
    for (d, iid), px in marks.items():
        i = cal.pos.get(d)
        if i is not None:
            tmp.setdefault(iid, []).append((i, px))
    out: dict[int, tuple[IntArray, FloatArray]] = {}
    for iid, rows in tmp.items():
        rows.sort()
        out[iid] = (
            np.array([r[0] for r in rows], dtype=np.int64),
            np.array([r[1] for r in rows], dtype=float),
        )
    return out


def add_trade(
    book: Book,
    mkt: Market,
    legs: Sequence[Leg],
    *,
    first_idx: int,
    exit_idx: int,
    entry_idx: int,
    weight: float,
    info: Mapping[str, Any],
) -> bool:
    """Mark a trade to market and add it to the book; False (counted) when it cannot be priced."""
    parts: list[tuple[IntArray, FloatArray]] = []
    cost = 0.0
    stress = 0.0
    for leg in legs:
        got = mkt.marks[leg.root].get(leg.iid)
        led = None if got is None else leg_ledger(leg.entry_px, *got, first_idx, exit_idx)
        if led is None or not np.isfinite(leg.dv01_bp) or not np.isfinite(leg.entry_px):
            book.drop("no_exit_mark")
            return False
        idx, pts = led
        parts.append((idx, leg.side * pts * 100.0 / leg.dv01_bp))
        cost += mkt.rt_bp[leg.root]
        stress += 2.0 * stress_side_bp(leg.root, leg.dv01_bp)
    tid = len(book.trades)
    daily: dict[int, float] = {}
    for idx, g in parts:
        for i, v in zip(idx.tolist(), g.tolist(), strict=True):
            daily[i] = daily.get(i, 0.0) + v
    gross = float(sum(daily.values()))
    first, last = min(daily), max(daily)
    for i, g in daily.items():
        c = (0.5 if i == first else 0.0) + (0.5 if i == last else 0.0)
        book.entries.append((tid, i, weight * g, weight * c * cost, weight * c * stress))
    book.trades.append(
        {
            "tid": tid,
            "entry_idx": entry_idx,
            "gross": gross,
            "cost": cost,
            "stress": stress,
            "weight": weight,
            **info,
        }
    )
    return True


# ------------------------------------------------------------------ REBALTH-1


def track(
    r_es: FloatArray,
    r_zn: FloatArray,
    month_last: BoolArray,
    blocked: BoolArray,
    *,
    delta: float,
    w_star: float = W_STAR,
) -> tuple[FloatArray, FloatArray]:
    """The 60/40 weight tracker of one sub-book (rulings 13-14).

    Returns:
        The weight after each session's update (before any reset) and the trade side per session
        (+1 long bonds when equities outperformed, -1 short, 0 none).
    """
    n = len(r_es)
    w_out = np.full(n, np.nan)
    side = np.zeros(n)
    w = w_star
    for i in range(n):
        a, b = r_es[i], r_zn[i]
        if np.isfinite(a) and np.isfinite(b):
            num = w * (1.0 + a)
            w = num / (num + (1.0 - w) * (1.0 + b))
            if not blocked[i] and abs(w - w_star) > delta:
                side[i] = 1.0 if w > w_star else -1.0
                w_out[i] = w
                w = w_star
            else:
                w_out[i] = w
        else:
            w_out[i] = w
        if month_last[i]:
            w = w_star
    return w_out, side


def same_contract_returns(
    marks: Mapping[tuple[date, int], float],
    fronts: Mapping[tuple[str, date], int],
    root: str,
    cal: Calendar,
) -> FloatArray:
    """Front-of-session price return from the previous session's mark (ruling 13)."""
    out = np.full(len(cal.days), np.nan)
    for i in range(1, len(cal.days)):
        d, p = cal.days[i], cal.days[i - 1]
        f = fronts.get((root, d))
        if f is None:
            continue
        a, b = marks.get((p, f)), marks.get((d, f))
        if a is not None and b is not None and a > 0:
            out[i] = b / a - 1.0
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class RebArm:
    """One REBALTH-1 arm."""

    name: str
    root: str
    hold: int
    latency: bool


REB_ARMS: Final = (
    RebArm(name="H1", root="ZN", hold=1, latency=True),
    RebArm(name="S1", root="ZN", hold=3, latency=True),
    RebArm(name="S2", root="ZB", hold=1, latency=True),
    RebArm(name="D1", root="ZN", hold=1, latency=False),
)


def run_rebalth(
    cal: Calendar,
    mkt: Market,
    fronts: Mapping[tuple[str, date], int],
    raw_marks: Mapping[str, Mapping[tuple[date, int], float]],
    first_bar: Mapping[str, Mapping[tuple[date, int], float]],
) -> tuple[dict[str, Book], dict[str, Any]]:
    """Every REBALTH-1 arm and the tracker diagnostics."""
    r_es = same_contract_returns(raw_marks["ES"], fronts, "ES", cal)
    r_zn = same_contract_returns(raw_marks["ZN"], fronts, "ZN", cal)
    sides = {dl: track(r_es, r_zn, cal.month_last, cal.blocked, delta=dl)[1] for dl in DELTAS}
    n = len(cal.days)
    books: dict[str, Book] = {}
    for arm in REB_ARMS:
        book = Book()
        for dl, side in sides.items():
            for i in np.flatnonzero(side != 0).tolist():
                d = cal.days[i]
                exit_idx = i + arm.hold
                if exit_idx >= n:
                    book.drop("exit_after_end")
                    continue
                f = fronts.get((arm.root, d))
                if f is None:
                    book.drop("no_front")
                    continue
                px = (
                    first_bar[arm.root].get((d, f))
                    if arm.latency
                    else raw_marks[arm.root].get((d, f))
                )
                if px is None:
                    book.drop("no_entry_price")
                    continue
                leg = Leg(
                    root=arm.root,
                    iid=f,
                    side=float(side[i]),
                    entry_px=px,
                    dv01_bp=float(mkt.dv01[arm.root][i]),
                )
                add_trade(
                    book,
                    mkt,
                    [leg],
                    first_idx=i + 1,
                    exit_idx=exit_idx,
                    entry_idx=i,
                    weight=1.0 / len(DELTAS),
                    info={"side": float(side[i]), "delta": dl, "kind": "rebal"},
                )
        books[arm.name] = book
    diag = {
        "sessions": n,
        "missing_return_sessions": int((~(np.isfinite(r_es) & np.isfinite(r_zn))).sum()) - 1,
        "triggers_per_delta": {
            f"{dl:.3f}": {
                "long": int((s > 0).sum()),
                "short": int((s < 0).sum()),
            }
            for dl, s in sides.items()
        },
    }
    return books, diag


# ------------------------------------------------------------------ FOMCSIGN-1


def price_before(tape: Tape, sess: date, iid: int, t_ns: int) -> float:
    """Close of the last bar starting in [t - 15 min, t) of one contract (ruling 3)."""
    got = tape.get((sess, iid))
    if got is None:
        return math.nan
    ts, cl = got
    i = int(np.searchsorted(ts, t_ns, side="left")) - 1
    if i < 0 or ts[i] < t_ns - STALE_NS:
        return math.nan
    return float(cl[i])


def event_signal(
    stir: Tape, es: Tape, *, sess: date, legs: Sequence[int], es_iid: int, t0_ns: int
) -> tuple[float, float]:
    """Pack dR ( rate change, bp, + = rates up) and dE (ES return) from t0-10m to t0+20m."""
    a, b = t0_ns - PRE_MIN * MIN_NS, t0_ns + POST_MIN * MIN_NS
    ch = []
    for iid in legs:
        p0, p1 = price_before(stir, sess, iid, a), price_before(stir, sess, iid, b)
        ch.append(-(p1 - p0) * 100.0)
    e0, e1 = price_before(es, sess, es_iid, a), price_before(es, sess, es_iid, b)
    d_r = float(np.mean(ch)) if len(ch) == PACK[1] - PACK[0] + 1 else math.nan
    d_e = e1 / e0 - 1.0 if e0 > 0 else math.nan
    return d_r, float(d_e)


def shock_of(d_r: float, d_e: float) -> str:
    """Hawkish, dovish, information (same sign) or none (ruling 21)."""
    if not (np.isfinite(d_r) and np.isfinite(d_e)) or d_r == 0 or d_e == 0:
        return "none"
    if d_r > 0 > d_e:
        return "hawkish"
    if d_r < 0 < d_e:
        return "dovish"
    return "information"


def size_thresholds(t0: Sequence[int], d_r: FloatArray) -> FloatArray:
    """Median |dR| of the previous 20 valid events (strictly earlier); NaN in the burn-in."""
    order = np.argsort(np.asarray(t0), kind="stable")
    out = np.full(len(d_r), np.nan)
    hist: list[float] = []
    for k in order.tolist():
        if len(hist) >= SIZE_HISTORY:
            out[k] = float(np.median(hist[-SIZE_HISTORY:]))
        if np.isfinite(d_r[k]):
            hist.append(abs(float(d_r[k])))
    return out


def chair_release_clock(minute: int) -> bool:
    """True when a named release minute lies in [t0 - 10m, t0 + 25m] (ruling 19)."""
    return any(minute - RELEASE_BEFORE <= r <= minute + RELEASE_AFTER for r in RELEASE_MINUTES)


def dated_releases(end: date) -> dict[date, set[int]]:
    """Dated release minutes we hold at 08:30/10:00/13:00/14:00 (diagnostic X1, ruling 19)."""
    out: dict[date, set[int]] = {}

    def add(days: Iterable[Any], minute: int) -> None:
        for d in days:
            dd = pd.Timestamp(d).date()
            if dd <= end:
                out.setdefault(dd, set()).add(minute)

    ev = REPO_ROOT / "configs" / "events"
    cal = REPO_ROOT / "configs" / "calendars"
    bls = pd.read_csv(ev / "us_bls_0830_2009_2026.csv", comment="#", dtype=str)
    add(bls.loc[bls["time_et"].eq("08:30"), "date"], 8 * 60 + 30)
    ten = pd.read_csv(ev / "us_1000_rule_releases.csv", comment="#", dtype=str)
    add(ten.loc[ten["time_et"].eq("10:00"), "date"], 10 * 60)
    auc = pd.read_csv(cal / "treasury_auctions_notes_bonds.csv", dtype=str)
    nominal = auc.loc[
        auc["inflation_index_security"].eq("No")
        & auc["floating_rate"].eq("No")
        & auc["closing_time_comp"].str.strip().str.upper().isin(["01:00 PM", "1:00 PM", "13:00"])
    ]
    add(nominal["auction_date"], 13 * 60)
    fd = pd.read_csv(cal / "fomc_dates.csv", dtype=str)
    add(fd["date"], 14 * 60)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One candidate event (before the signal filters)."""

    kind: str  # fomc or chair
    sub: str  # statement, speech or testimony
    t0_ns: int
    day: date
    minute: int


def load_events(end: date) -> tuple[list[Event], list[Event], dict[str, Any]]:
    """FOMC statements and Chair events passing ruling 18; counts at each step by sub-kind."""
    fe = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv", dtype=str)
    fe = fe.assign(date=_dates(fe["date"]))
    fe = fe.loc[fe["date"].between(DATA_START, end)]
    guard("fomc_events", fe["date"], end)
    steps: dict[str, dict[str, int]] = {}

    def count(sub: str, step: str, n: int) -> None:
        steps.setdefault(sub, {})[step] = n

    sched = fe.loc[fe["scheduled"].eq("1")]
    count("statement", "listed", len(fe))
    count("statement", "scheduled", len(sched))
    fomc: list[Event] = []
    for d, t in zip(sched["date"], sched["statement_et"], strict=True):
        h, m = (int(x) for x in str(t).split(":"))
        fomc.append(
            Event(
                kind="fomc", sub="statement", t0_ns=ny_ns(d, h * 60 + m), day=d, minute=h * 60 + m
            )
        )
    sp = pd.read_csv(DATA_DIR / "speeches" / "fed_board_speeches.csv", comment="#")
    sp = sp.assign(date=_dates(sp["date"]))
    sp = sp.loc[sp["date"].between(DATA_START, end)]
    guard("speeches", sp["date"], end)
    chair: list[Event] = []
    for sub in ("speech", "testimony"):
        s = sp.loc[sp["role"].eq("Chair") & sp["kind"].eq(sub)]
        count(sub, "listed", len(s))
        s = s.loc[s["time_usable"].astype(bool)]
        count(sub, "time_usable", len(s))
        s = s.loc[~s["in_blackout"].astype(bool)]
        count(sub, "outside_blackout", len(s))
        s = s.loc[~s["prerecorded"].astype(bool)]
        count(sub, "not_prerecorded", len(s))
        evs = []
        for ts in s["ts_utc"]:
            t_ns = int(pd.Timestamp(ts).tz_convert("UTC").value)
            d, m = ny_minute(t_ns)
            evs.append(Event(kind="chair", sub=sub, t0_ns=t_ns, day=d, minute=m))
        evs = [e for e in evs if CHAIR_FROM <= e.minute <= CHAIR_TO]
        count(sub, "0800_1500", len(evs))
        chair.extend(evs)
    return fomc, chair, steps


@dataclass(frozen=True, slots=True, kw_only=True)
class FomcArm:
    """One FOMCSIGN-1 arm."""

    name: str
    hold: int
    kinds: frozenset[str]
    release: str  # clock (ruling 19) or dated (diagnostic X1)


FOMC_ARMS: Final = (
    FomcArm(name="H1", hold=5, kinds=frozenset({"fomc", "chair"}), release="clock"),
    FomcArm(name="S1", hold=10, kinds=frozenset({"fomc", "chair"}), release="clock"),
    FomcArm(name="S2", hold=5, kinds=frozenset({"fomc"}), release="clock"),
    FomcArm(name="S3", hold=5, kinds=frozenset({"chair"}), release="clock"),
    FomcArm(name="X1", hold=5, kinds=frozenset({"fomc", "chair"}), release="dated"),
)


def pack_leg_map(end: date) -> dict[date, tuple[str, list[int]]]:
    """Session -> (root, leg instrument ids): forward positions 1-4 of the previous trade date."""
    parts = []
    for root, lo, hi in (
        ("GE", date(2010, 1, 1), min(end, STIR_SWITCH)),
        ("SR3", date(2022, 1, 1), end),
    ):
        if hi < lo:
            continue
        s = read_stir_strip(root, lo, hi + timedelta(days=1))
        s = s.loc[s["family"].eq("quarterly")].assign(
            root=root, trade_date=lambda f: _dates(f["trade_date"])
        )
        s = s.assign(last_trade_date=_dates(s["last_trade_date"]))
        s = s.loc[s["trade_date"] <= end]
        guard(f"stir_strip:{root}", s["trade_date"], end)
        parts.append(s)
    q = pd.concat(parts, ignore_index=True)
    legs = pack_legs(q, *PACK)
    ids = {
        (str(r), d, str(k)): int(i)
        for r, d, k, i in zip(
            q["root"], q["trade_date"], q["contract_key"], q["instrument_id"], strict=True
        )
    }
    out: dict[date, tuple[str, list[int]]] = {}
    for root in ("GE", "SR3"):
        days = sorted(d for (r, d) in legs if r == root)
        for prev, cur in zip(days, [*days[1:], None], strict=True):
            nxt = cur if cur is not None else prev + timedelta(days=4)
            use = [ids.get((root, prev, k)) for k in legs[(root, prev)]]
            if any(u is None for u in use):
                continue
            d = prev + timedelta(days=1)
            while d <= nxt:  # every date up to and including the next strip date
                if (root == "GE" and d <= STIR_SWITCH) or (root == "SR3" and d > STIR_SWITCH):
                    out[d] = (root, [int(u) for u in use if u is not None])
                d += timedelta(days=1)
    return out


def run_fomcsign(
    cal: Calendar,
    mkt: Market,
    fronts: Mapping[tuple[str, date], int],
    end: date,
    windows: Mapping[str, tuple[date, date]],
) -> tuple[dict[str, Book], dict[str, Any]]:
    """Every FOMCSIGN-1 arm and the event counts by kind."""
    fomc, chair, steps = load_events(end)
    releases = dated_releases(end)
    legs_of = pack_leg_map(end)

    def keep_chair(e: Event, rule: str) -> bool:
        if rule == "clock":
            return not chair_release_clock(e.minute)
        return not any(
            e.minute - RELEASE_BEFORE <= r <= e.minute + RELEASE_AFTER
            for r in releases.get(e.day, set())
        )

    all_days = sorted({e.day for e in fomc + chair if e.day in cal.pos})
    stir_days: dict[str, list[date]] = {"GE": [], "SR3": []}
    for d in all_days:
        if d in legs_of:
            stir_days[legs_of[d][0]].append(d)
    stir: dict[tuple[date, int], Any] = {}
    for root, ds in stir_days.items():
        if ds:
            stir |= read_day_bars(root, ds, end)
    tapes = {r: read_day_bars(r, all_days, end) for r in ("ES", "ZT", "ZF", "ZN")}

    def signals(events: Sequence[Event]) -> list[dict[str, Any]]:
        rows = []
        for e in events:
            row: dict[str, Any] = {"event": e, "dR": math.nan, "dE": math.nan}
            leg = legs_of.get(e.day)
            es_iid = fronts.get(("ES", e.day))
            if e.day in cal.pos and leg is not None and es_iid is not None:
                row["dR"], row["dE"] = event_signal(
                    stir, tapes["ES"], sess=e.day, legs=leg[1], es_iid=es_iid, t0_ns=e.t0_ns
                )
            row["session"] = e.day in cal.pos
            rows.append(row)
        thr = size_thresholds([r["event"].t0_ns for r in rows], np.array([r["dR"] for r in rows]))
        for r, th in zip(rows, thr.tolist(), strict=True):
            r["thr"] = th
            r["shock"] = shock_of(r["dR"], r["dE"])
            r["size_ok"] = bool(np.isfinite(th) and abs(r["dR"]) >= th)
        return rows

    sig = {
        rule: {
            "fomc": signals(fomc),
            "chair": signals([e for e in chair if keep_chair(e, rule)]),
        }
        for rule in ("clock", "dated")
    }
    n = len(cal.days)
    books: dict[str, Book] = {}
    traded: dict[str, set[int]] = {}
    for arm in FOMC_ARMS:
        book = Book()
        ids: set[int] = set()
        for kind in sorted(arm.kinds):
            for r in sig[arm.release][kind]:
                e: Event = r["event"]
                if r["shock"] not in {"hawkish", "dovish"} or not r["size_ok"]:
                    continue
                i = cal.pos[e.day]
                exit_idx = i + arm.hold
                if exit_idx >= n:
                    book.drop("exit_after_end")
                    continue
                t_in = e.t0_ns + ENTRY_MIN * MIN_NS
                spec_legs = (
                    (("ZF", 1.0),) if r["shock"] == "dovish" else (("ZT", -1.0), ("ZN", 1.0))
                )
                legs: list[Leg] = []
                for root, side in spec_legs:
                    f = fronts.get((root, e.day))
                    px = math.nan if f is None else price_before(tapes[root], e.day, f, t_in)
                    legs.append(
                        Leg(
                            root=root,
                            iid=-1 if f is None else f,
                            side=side,
                            entry_px=px,
                            dv01_bp=float(mkt.dv01[root][i]),
                        )
                    )
                if any(not np.isfinite(lg.entry_px) for lg in legs):
                    book.drop("no_entry_price")
                    continue
                first = i if t_in <= ny_ns(e.day, CHAIR_TO) else i + 1
                ok = add_trade(
                    book,
                    mkt,
                    legs,
                    first_idx=first,
                    exit_idx=exit_idx,
                    entry_idx=i,
                    weight=1.0,
                    info={
                        "side": 1.0 if r["shock"] == "dovish" else -1.0,
                        "kind": kind,
                        "sub": e.sub,
                        "shock": r["shock"],
                    },
                )
                if ok:
                    ids.add(e.t0_ns)
        books[arm.name] = book
        traded[arm.name] = ids
    counts = event_counts(sig, steps, traded["H1"], traded["X1"], windows)
    return books, counts


def event_counts(
    sig: Mapping[str, Mapping[str, list[dict[str, Any]]]],
    steps: Mapping[str, Mapping[str, int]],
    traded_h1: set[int],
    traded_x1: set[int],
    windows: Mapping[str, tuple[date, date]],
) -> dict[str, Any]:
    """Event counts by kind and window at each filter step (H1 rule and diagnostic X1)."""
    out: dict[str, Any] = {"pre_filters_whole_run": dict(steps)}
    for rule, traded in (("clock", traded_h1), ("dated", traded_x1)):
        per: dict[str, Any] = {}
        for kind, rows in sig[rule].items():
            for sub in sorted({r["event"].sub for r in rows}):
                for w, (lo, hi) in windows.items():
                    rs = [r for r in rows if r["event"].sub == sub and lo <= r["event"].day <= hi]
                    valid = [r for r in rs if np.isfinite(r["dR"]) and np.isfinite(r["dE"])]
                    sized = [r for r in valid if np.isfinite(r["thr"])]
                    mono = [r for r in sized if r["shock"] in {"hawkish", "dovish"}]
                    big = [r for r in mono if r["size_ok"]]
                    per[f"{kind}:{sub}:{w}"] = {
                        "after_release_filter": len(rs),
                        "on_session": sum(bool(r["session"]) for r in rs),
                        "valid_dR_dE": len(valid),
                        "past_burn_in": len(sized),
                        "hawkish": sum(r["shock"] == "hawkish" for r in sized),
                        "dovish": sum(r["shock"] == "dovish" for r in sized),
                        "information": sum(r["shock"] == "information" for r in sized),
                        "zero_move": sum(r["shock"] == "none" for r in sized),
                        "monetary_size_ok": len(big),
                        "monetary_size_ok_hawkish": sum(r["shock"] == "hawkish" for r in big),
                        "traded_h5": sum(r["event"].t0_ns in traded for r in big),
                    }
        out[f"release_rule_{rule}"] = per
    return out


# ------------------------------------------------------------------ statistics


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling 8)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series."""
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean()) / sd * math.sqrt(252.0) if sd > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


@dataclass(frozen=True, slots=True, kw_only=True)
class Frames:
    """Trades and ledger entries of one arm as frames."""

    trades: pd.DataFrame
    entries: pd.DataFrame


def frames(book: Book, cal: Calendar) -> Frames:
    """Trade and ledger frames with entry dates."""
    tr = pd.DataFrame(book.trades)
    if tr.empty:
        tr = pd.DataFrame(columns=["tid", "entry_idx", "gross", "cost", "stress", "weight"])
    tr = tr.assign(
        entry_date=[cal.days[int(i)] for i in tr["entry_idx"]],
        net=tr["gross"] - tr["cost"],
        net_stress=tr["gross"] - tr["stress"],
    )
    en = pd.DataFrame(book.entries, columns=["tid", "idx", "gross", "cost", "stress"])
    return Frames(trades=tr, entries=en)


def daily_series(
    fr: Frames, cal: Calendar, lo: date, hi: date, col: str = "net"
) -> tuple[IntArray, FloatArray]:
    """Daily ledger of the trades entered in [lo, hi] (ruling 7): session indices and values."""
    tids = fr.trades.loc[fr.trades["entry_date"].between(lo, hi), "tid"]
    en = fr.entries.loc[fr.entries["tid"].isin(tids)]
    i0 = int(np.searchsorted(np.array(cal.days, dtype=object), lo, side="left"))
    i1 = int(np.searchsorted(np.array(cal.days, dtype=object), hi, side="right")) - 1
    if len(en):
        i1 = max(i1, int(en["idx"].max()))
    vals = {
        "net": en["gross"] - en["cost"],
        "gross": en["gross"],
        "net_stress": en["gross"] - en["stress"],
    }[col]
    s = vals.groupby(en["idx"]).sum()
    idx = np.arange(i0, i1 + 1, dtype=np.int64)
    return idx, np.asarray(s.reindex(idx, fill_value=0.0).to_numpy(), dtype=float)


def window_stats(fr: Frames, cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    tr = fr.trades.loc[fr.trades["entry_date"].between(lo, hi)]
    n = len(tr)
    out: dict[str, Any] = {"trades": n}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    _, daily = daily_series(fr, cal, lo, hi)
    _, d_gross = daily_series(fr, cal, lo, hi, "gross")
    _, d_stress = daily_series(fr, cal, lo, hi, "net_stress")
    yrs = np.array([d.year for d in tr["entry_date"]])
    total = float(tr["net"].sum())
    by_year = tr.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    srt = np.sort(daily)
    ex5 = srt[: max(len(srt) - BEST_N, 0)]
    span_years = ((hi - lo).days + 1) / 365.25
    out |= {
        "gross": r4(tr["gross"].mean()),
        "net": r4(tr["net"].mean()),
        "net_stress": r4(tr["net_stress"].mean()),
        "gross_over_rt": r4(tr["gross"].mean() / tr["cost"].mean()),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(d_gross)),
        "t_floored_stress": r4(floored_t(d_stress)),
        "sharpe_daily": r4(sharpe(daily)),
        "sd_net_trade": r4(tr["net"].std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4(float((tr["net"] > 0).mean())),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
        "trades_per_year": r4(n / span_years),
        "long": {
            "n": int((tr["side"] > 0).sum()),
            "net": r4(tr.loc[tr["side"] > 0, "net"].mean()) if (tr["side"] > 0).any() else math.nan,
        },
        "short": {
            "n": int((tr["side"] < 0).sum()),
            "net": r4(tr.loc[tr["side"] < 0, "net"].mean()) if (tr["side"] < 0).any() else math.nan,
        },
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
    }
    return out


def l0_gates(dev: Mapping[str, Any], fr: Frames) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 9)."""
    lo, hi = WINDOWS["development"]
    tr = fr.trades.loc[fr.trades["entry_date"].between(lo, hi)]
    if len(tr) == 0:
        return {"pass": False, "underpowered": True, "verdict": "no trades"}
    yrs = np.array([d.year for d in tr["entry_date"]])
    sub = {
        k: r4(float(tr.loc[(yrs >= a) & (yrs <= b), "net"].mean()))
        if ((yrs >= a) & (yrs <= b)).any()
        else math.nan
        for k, (a, b) in SUBPERIODS.items()
    }
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    sd = float(tr["net"].std(ddof=1)) if len(tr) > 1 else math.nan
    mde = 2.0 * sd / math.sqrt(4.0 * dev["trades_per_year"])
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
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


def book_checks(st: Mapping[str, Mapping[str, Any]], corr: float) -> dict[str, Any]:
    """Batch 16 admission with the CLOCKWF-1 correlation, plus recent net > 0 (ruling 10)."""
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
        "clockwf1_corr_lt_0p3": bool(np.isfinite(corr) and corr < ADMIT_CORR),
    }
    admitted = all(c.values())
    recent = pos(rec.get("net", math.nan))
    return {
        "checks": c,
        "batch16_admitted": admitted,
        "recent_net_gt_0": recent,
        "book_candidate": admitted and recent,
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


# ------------------------------------------------------------------ CLOCKWF-1


def load_frozen() -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash."""
    sha = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if sha != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b49f", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, dict[str, Any]]:
    """CLOCKWF-1's 2019-2024 daily net (frozen functions, test years 2019-2024; ruling 11)."""
    f = load_frozen()
    cfg = f.make_config(CW_YEARS, post_pass=False)
    inp = f.load_inputs(cfg)
    m = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=CW_YEARS,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    sel = np.isin(inp.cal.year, list(CW_YEARS))
    days = [d for d, s in zip(inp.cal.days, sel, strict=True) if s]
    net = pd.Series(m.net["full"][sel], index=days)
    info = {
        "sessions": len(days),
        "sharpe_2019_2024": r4(f.sharpe(net.to_numpy())),
        "latest_date_loaded": max(f.LOADED.values()),
    }
    return net, info


def corr_with(fr: Frames, cal: Calendar, cw: pd.Series) -> float:
    """Daily correlation of an arm (trades entered 2019-2024) with CLOCKWF-1 on its sessions."""
    idx, vals = daily_series(fr, cal, date(2019, 1, 1), date(2024, 12, 31))
    mine = pd.Series(vals, index=[cal.days[int(i)] for i in idx])
    x = mine.reindex(cw.index, fill_value=0.0).to_numpy(dtype=float)
    y = cw.to_numpy(dtype=float)
    if x.std() == 0 or y.std() == 0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


# ------------------------------------------------------------------ main


def load_market(cfg: RunConfig) -> tuple[Calendar, Market, dict[str, Any], dict[str, Any]]:
    """Calendar, marks, fronts, entry bars, costs and dv01 (the run's only bulk reads)."""
    end = cfg.data_end
    roots = ("ZT", "ZF", "ZN", "ZB")
    fronts = read_fronts((*roots, "ES"), end)
    raw = {r: read_marks(r, end) for r in (*roots, "ES")}
    zn_days = [d for (d, i) in raw["ZN"] if fronts.get(("ZN", d)) == i]
    cal = make_calendar(zn_days)
    desk = desk_cost.load()
    mkt = Market(
        marks={r: marks_by_contract(raw[r], cal) for r in roots},
        rt_bp={r: float(desk[r].round_trip_bp(DECISION_K)) for r in roots},
        dv01=dv01_table(roots, cal.days, end),
    )
    first = {r: read_first_after_mark(r, end) for r in ("ZN", "ZB")}
    return cal, mkt, {"fronts": fronts, "raw": raw}, first


def arm_results(
    books: Mapping[str, Book],
    cal: Calendar,
    cfg: RunConfig,
    cw: pd.Series | None,
    secondaries: Sequence[str],
) -> dict[str, Any]:
    """Statistics, gates, admission, correlation and Holm of one card's arms."""
    out: dict[str, Any] = {"arms": {}}
    fr_of = {a: frames(b, cal) for a, b in books.items()}
    for a, fr in fr_of.items():
        st = {w: window_stats(fr, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        res: dict[str, Any] = {"stats": st, "not_taken": dict(books[a].dropped)}
        if not cfg.post_pass and cw is not None:
            corr = corr_with(fr, cal, cw)
            res["clockwf1_corr_2019_2024"] = r4(corr)
            res["l0"] = l0_gates(st["development"], fr)
            res["book"] = book_checks(st, corr)
        out["arms"][a] = res
    out["holm"] = {
        w: holm(
            {a: p_two(out["arms"][a]["stats"][w].get("t_floored", math.nan)) for a in secondaries}
        )
        for w in cfg.windows
    }
    return out


def run(cfg: RunConfig) -> dict[str, Any]:
    """Both cards on one calendar; writes the results file (and trials on the default run)."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cal, mkt, aux, first = load_market(cfg)
    fronts, raw = aux["fronts"], aux["raw"]
    reb_books, reb_diag = run_rebalth(cal, mkt, fronts, raw, first)
    fom_books, fom_counts = run_fomcsign(cal, mkt, fronts, cfg.data_end, cfg.windows)
    cw, cw_info = (None, {}) if cfg.post_pass else clockwf1_book()
    results: dict[str, Any] = {
        "screen": "L0 batch 49 screen F",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "config": {
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": cfg.post_pass,
            "windows": {w: [a.isoformat(), b.isoformat()] for w, (a, b) in cfg.windows.items()},
        },
        "seal": {"latest_date_loaded": dict(LOADED)},
        "calendar": {
            "sessions": len(cal.days),
            "first": cal.days[0].isoformat(),
            "last": cal.days[-1].isoformat(),
        },
        "clockwf1": cw_info,
        "REBALTH-1": arm_results(reb_books, cal, cfg, cw, ("H1", "S1", "S2"))
        | {"tracker": reb_diag},
        "FOMCSIGN-1": arm_results(fom_books, cal, cfg, cw, ("H1", "S1", "S2", "S3"))
        | {"event_counts": fom_counts},
    }
    if max(LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    (HERE / cfg.out_name).write_text(json.dumps(clean(results), indent=1) + "\n")
    if not cfg.post_pass:
        write_trials(results, code)
    return results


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


METRICS: Final[tuple[tuple[str, str, str], ...]] = (
    ("trades", "count", "trades"),
    ("gross", "bp", "mean gross bp/trade"),
    ("net", "bp", "mean net bp/trade, desk-v1 3k per leg"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("net_stress", "bp", "mean net bp/trade, one tick per side + fees"),
    ("gross_over_rt", "ratio", "mean gross / mean desk-v1 round trip"),
    ("sharpe_daily", "ratio", "annualised Sharpe of the daily net ledger"),
)


def write_trials(results: Mapping[str, Any], code: str) -> None:
    """One row per arm x sample x metric (finite values only)."""
    rows: list[dict[str, Any]] = []

    def row(
        cid: str, sample: str, metric: str, *, value: float, unit: str, n: int, note: str
    ) -> None:
        if not math.isfinite(value):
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
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": f"L0 batch 49 screen F (Claude): {note}; rulings in b49f/REPORT.md",
            }
        )

    for card in ("REBALTH-1", "FOMCSIGN-1"):
        for arm, res in results[card]["arms"].items():
            cid = f"{card}/{arm}/{TAG}"
            st = res["stats"]
            for w, s in st.items():
                n = int(s["trades"])
                for key, unit, note in METRICS:
                    v = s.get(key, math.nan)
                    val = float(v) if v is not None else math.nan
                    row(cid, w, key, value=val, unit=unit, n=n, note=note)
            dev_n = int(st["development"]["trades"])
            val_n = int(st["validation"]["trades"])
            rec_n = int(st["recent"]["trades"])
            corr = res["clockwf1_corr_2019_2024"]
            extra = (
                (
                    "development",
                    "l0_pass",
                    float(res["l0"]["pass"]),
                    "pass",
                    dev_n,
                    f"L0 verdict {res['l0']['verdict']}",
                ),
                (
                    "validation",
                    "batch16_admitted",
                    float(res["book"]["batch16_admitted"]),
                    "pass",
                    val_n,
                    "batch 16 admission with the CLOCKWF-1 correlation",
                ),
                (
                    "recent",
                    "recent_net_gt_0",
                    float(res["book"]["recent_net_gt_0"]),
                    "pass",
                    rec_n,
                    "recent net > 0",
                ),
                (
                    "validation",
                    "corr_clockwf1_2019_2024",
                    float(corr) if corr is not None else math.nan,
                    "ratio",
                    val_n,
                    "daily correlation with CLOCKWF-1's 2019-2024 book (trades entered 2019-2024)",
                ),
            )
            for sample, metric, val, unit, n_obs, note in extra:
                row(cid, sample, metric, value=val, unit=unit, n=n_obs, note=note)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: the default sealed run, or ``--post-pass-read`` (the card's single read)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single frozen read after a pass: load to 2026-11-30, report 2025-2026",
    )
    args = ap.parse_args(argv)
    cfg = make_config(post_pass=args.post_pass_read)
    res = run(cfg)
    show: dict[str, Any] = {"out": cfg.out_name, "latest_date_loaded": max(LOADED.values())}
    for card in ("REBALTH-1", "FOMCSIGN-1"):
        show[card] = {
            a: {
                w: {k: s.get(k) for k in ("trades", "gross", "net", "t_floored")}
                for w, s in r["stats"].items()
            }
            for a, r in res[card]["arms"].items()
        }
    print(json.dumps(clean(show), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
