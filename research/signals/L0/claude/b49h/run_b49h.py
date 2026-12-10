# ruff: noqa: PLR0912, PLR0915
"""L0 batch 49b screen H (Claude): REBALDR-1, the continuous 60/40 rebalancing position.

Binding card: ``research/signals/L0/batch_2026-12-10_b49b_rebaldr.md`` (REBALDR-1), which keeps the
weight tracker of REBALTH-1 (``batch_2026-12-10_b49_advisers.md``) and the batch 31 rules. Built
from the screen F code (``claude/b49f/run_b49f.py``: readers, marks, calendar, tracker returns,
statistics, CLOCKWF-1 book), copied here so the frozen post-pass read depends on this file alone.
The numbered rulings are in ``REPORT.md`` (written before any return was computed). Run from the
worktree root::

    uv run --locked python research/signals/L0/claude/b49h/run_b49h.py

The default run reads nothing dated 2025-01-01 or later (partitions after 2024 are never opened;
every reader filters on the session date and ``guard`` raises on a later row). The card's single
post-pass read (``--post-pass-read``) is refused unless the sealed results record a pass of H1 and
no post-pass file exists yet. Writes ``results.json`` and ``trials.jsonl`` next to this file:
aggregates only, no price level, no cost parameter.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.units import spec as futures_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type MarkMap = Mapping[tuple[date, int], float]

HERE: Final = Path(__file__).resolve().parent
CARD: Final = "REBALDR-1"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
TAG: Final = "b49h"
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
DATA_START: Final = date(2010, 6, 7)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END),
    "postpass_2025": (date(2025, 1, 1), date(2025, 12, 31)),
    "postpass_2026": (date(2026, 1, 1), POSTPASS_END),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
UNIT_K: Final = 3.0  # USD thousands of DV01 per unit of position
FEE_USD_SIDE: Final = 1.25
MARK_HOUR: Final = 14
W_STAR: Final = 0.60
BAND: Final = 0.02
LAST_N_BLOCKED: Final = 3
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
VAL_YEARS: Final = 4.0
CW_YEARS: Final = tuple(range(2019, 2025))
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
LOADED: dict[str, str] = {}  # input -> latest date loaded (seal record)


# ------------------------------------------------------------------ configuration and seal


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was asked for without a recorded pass (or a second time)."""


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


def check_post_pass_allowed(sealed: Path, out: Path) -> None:
    """Refuse the post-pass read unless the sealed run recorded an H1 pass and it was never run.

    A pass (card "Pass rule") = H1 L0 pass, batch 16 admission (CLOCKWF-1 correlation included) and
    recent net > 0 in this build. Agreement with the other build is checked by Claude by hand.
    """
    if out.exists():
        msg = f"{out.name} exists: the post-pass read is single"
        raise PostPassRefusedError(msg)
    if not sealed.exists():
        msg = f"{sealed.name} missing: run the sealed screen first"
        raise PostPassRefusedError(msg)
    res = json.loads(sealed.read_text())
    h1 = res.get(CARD, {}).get("arms", {}).get("H1", {})
    ok = bool(h1.get("l0", {}).get("pass")) and bool(h1.get("book", {}).get("book_candidate"))
    if not ok:
        msg = "the sealed screen records no H1 pass: the post-pass read is refused"
        raise PostPassRefusedError(msg)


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


# ------------------------------------------------------------------ readers (from b49f)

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


def _dates(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.date


def _read_prices(
    sql: str, root: str, end: date, params: Mapping[str, Any]
) -> dict[tuple[date, int], float]:
    with connect_utc() as con:
        df = con.execute(
            sql, {"files": bar_files(root, end), "d0": DATA_START, "d1": end, **params}
        ).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(df["session_date"], df["instrument_id"], df["px"], strict=True)
    }


def read_marks(root: str, end: date) -> dict[tuple[date, int], float]:
    """15:00 marks: close of the last bar starting 14:00-14:59 New York (ruling 3)."""
    return _read_prices(_MARK_SQL, root, end, {"hour": MARK_HOUR})


def read_first_after_mark(root: str, end: date) -> dict[tuple[date, int], float]:
    """Close of each contract's first bar starting 15:00-15:14 New York (ruling 7)."""
    return _read_prices(_FIRST_SQL, root, end, {})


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
    return {
        r: futures_dv01_bp_series(r, list(days), curve=curve).to_numpy(dtype=float) for r in roots
    }


# ------------------------------------------------------------------ calendar (from b49f)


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


# ------------------------------------------------------------------ tracker and position


def same_contract_returns(
    marks: MarkMap, fronts: Mapping[tuple[str, date], int], root: str, cal: Calendar
) -> FloatArray:
    """Front-of-session price return from the previous session's mark (ruling 8).

    The value on session i uses the marks of sessions i - 1 and i only (data up to i's 15:00 mark).
    """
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


def track_continuous(
    r_es: FloatArray, r_zn: FloatArray, month_last: BoolArray, *, w_star: float = W_STAR
) -> FloatArray:
    """The REBALTH-1 weight tracker without trigger resets (card rule; ruling 8).

    w starts at ``w_star``; each session w <- w(1 + R_ES) / (w(1 + R_ES) + (1 - w)(1 + R_ZN));
    a missing return carries w; after the last session of each month w is reset to ``w_star``.

    Returns:
        The weight after each session's update (before the month-end reset).
    """
    n = len(r_es)
    out = np.full(n, np.nan)
    w = w_star
    for i in range(n):
        a, b = r_es[i], r_zn[i]
        if np.isfinite(a) and np.isfinite(b):
            num = w * (1.0 + a)
            w = num / (num + (1.0 - w) * (1.0 + b))
        out[i] = w
        if month_last[i]:
            w = w_star
    return out


def target_position(
    w: FloatArray, blocked: BoolArray, *, clip: bool, w_star: float = W_STAR, band: float = BAND
) -> FloatArray:
    """Position: clip((w - w*) / band, -1, 1) units (unclipped for S2); zero on blocked sessions."""
    x = (np.asarray(w, dtype=float) - w_star) / band
    if clip:
        x = np.clip(x, -1.0, 1.0)
    return np.where(blocked, 0.0, x)


# ------------------------------------------------------------------ ledger


def stress_side_bp(root: str, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, one side, bp of yield per 3k unit (ruling 9)."""
    s = futures_spec(root)
    dv01_usd = dv01_bp * 1e-4 * s.face_usd
    return s.tick * 100.0 / dv01_bp + FEE_USD_SIDE / dv01_usd


@dataclass(slots=True, kw_only=True)
class Ledger:
    """Daily ledger of one arm, indexed by calendar session (booking session; ruling 7)."""

    position: FloatArray  # units held from session i's fill to session i + 1's fill
    gross: FloatArray
    cost: FloatArray
    stress: FloatArray
    turnover: FloatArray  # units of position change booked on session i
    long_gross: FloatArray  # mark-to-mark gross of long-position days
    short_gross: FloatArray
    counts: dict[str, int] = field(default_factory=dict)

    def count(self, why: str) -> None:
        """Count an event of the ledger build."""
        self.counts[why] = self.counts.get(why, 0) + 1


def build_ledger(
    x: FloatArray,
    *,
    fronts: Sequence[int | None],
    marks: MarkMap,
    first: MarkMap | None,
    days: Sequence[date],
    dv01_bp: FloatArray,
    order_bp: float,
    stress_side: Sequence[float],
) -> Ledger:
    """Mark a target position path to market, contract by contract (rulings 4-9).

    ``x[i]`` is decided at session i's 15:00 mark and held to session i + 1. Each change of the
    position in a contract is filled at the first bar after session i's mark (``first``; at the
    mark itself when ``first`` is None, diagnostic D1). The P&L of session i + 1 = x_i (M_{i+1} -
    M_i) on the contract held minus each change times (fill - M_i), in bp per 3k unit at session
    i's dv01, with |change| desk-v1 orders and the one-tick stress booked on session i + 1 too.
    """
    n = len(x)
    led = Ledger(
        position=np.zeros(n),
        gross=np.zeros(n),
        cost=np.zeros(n),
        stress=np.zeros(n),
        turnover=np.zeros(n),
        long_gross=np.zeros(n),
        short_gross=np.zeros(n),
    )
    held_c: int | None = None
    held_x = 0.0
    for i in range(n):
        want = float(x[i]) if np.isfinite(x[i]) else 0.0
        c = fronts[i]
        if i >= n - 1 and want != 0.0:
            led.count("flat_last_session")
            want = 0.0
        if want != 0.0:
            ok = (
                c is not None
                and (days[i], c) in marks
                and (days[i + 1], c) in marks
                and np.isfinite(dv01_bp[i])
            )
            if not ok:
                led.count("flat_no_mark")
                want = 0.0
        if want == 0.0:
            c = held_c if held_c is not None else c
        changes: dict[int, float] = {}
        if held_c is not None and held_x != 0.0 and held_c != c:
            changes[held_c] = -held_x
            led.count("roll")
            held_x = 0.0
        if c is not None:
            d = want - (held_x if held_c == c else 0.0)
            if d != 0.0:
                changes[c] = changes.get(c, 0.0) + d
        if changes:
            if i >= n - 1:
                msg = "a position change on the last session cannot be booked"
                raise ValueError(msg)
            dv = float(dv01_bp[i])
            for cc, dlt in changes.items():
                m = marks.get((days[i], cc))
                if m is None:
                    msg = "a changed contract has no mark on its change session"
                    raise ValueError(msg)
                fill = m if first is None else first.get((days[i], cc))
                if fill is None:
                    led.count("fill_at_mark_no_first_bar")
                    fill = m
                led.gross[i + 1] -= dlt * (fill - m) * 100.0 / dv
                led.cost[i + 1] += abs(dlt) * order_bp
                led.stress[i + 1] += abs(dlt) * stress_side[i]
                led.turnover[i + 1] += abs(dlt)
        if want != 0.0 and c is not None:
            m0, m1 = marks[(days[i], c)], marks[(days[i + 1], c)]
            pnl = want * (m1 - m0) * 100.0 / float(dv01_bp[i])
            led.gross[i + 1] += pnl
            if want > 0:
                led.long_gross[i + 1] += pnl
            else:
                led.short_gross[i + 1] += pnl
            led.count("active_sessions")
        led.position[i] = want
        held_c, held_x = (c, want) if want != 0.0 else (None, 0.0)
    return led


# ------------------------------------------------------------------ arms


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One REBALDR-1 arm."""

    name: str
    root: str
    clip: bool
    latency: bool


ARMS: Final = (
    Arm(name="H1", root="ZN", clip=True, latency=True),
    Arm(name="S1", root="ZB", clip=True, latency=True),
    Arm(name="S2", root="ZN", clip=False, latency=True),
    Arm(name="D1", root="ZN", clip=True, latency=False),
)
SECONDARIES: Final = ("H1", "S1", "S2")


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the arms need, loaded once."""

    cal: Calendar
    fronts: Mapping[tuple[str, date], int]
    marks: Mapping[str, MarkMap]
    first: Mapping[str, MarkMap]
    dv01: Mapping[str, FloatArray]
    order_bp: Mapping[str, float]


def load_inputs(cfg: RunConfig) -> Inputs:
    """Calendar, fronts, marks, first bars after the mark, dv01 and desk-v1 order cost."""
    end = cfg.data_end
    fronts = read_fronts(("ZN", "ZB", "ES"), end)
    marks = {r: read_marks(r, end) for r in ("ZN", "ZB", "ES")}
    cal = make_calendar([d for (d, i) in marks["ZN"] if fronts.get(("ZN", d)) == i])
    desk = desk_cost.load()
    return Inputs(
        cal=cal,
        fronts=fronts,
        marks=marks,
        first={r: read_first_after_mark(r, end) for r in ("ZN", "ZB")},
        dv01=dv01_table(("ZN", "ZB"), cal.days, end),
        order_bp={r: float(desk[r].order_cost_bp(UNIT_K)) for r in ("ZN", "ZB")},
    )


def run_arms(inp: Inputs) -> tuple[dict[str, Ledger], dict[str, Any]]:
    """Tracker, target paths and the ledger of every arm."""
    cal = inp.cal
    r_es = same_contract_returns(inp.marks["ES"], inp.fronts, "ES", cal)
    r_zn = same_contract_returns(inp.marks["ZN"], inp.fronts, "ZN", cal)
    w = track_continuous(r_es, r_zn, cal.month_last)
    out: dict[str, Ledger] = {}
    for arm in ARMS:
        x = target_position(w, cal.blocked, clip=arm.clip)
        dv = inp.dv01[arm.root]
        out[arm.name] = build_ledger(
            x,
            fronts=[inp.fronts.get((arm.root, d)) for d in cal.days],
            marks=inp.marks[arm.root],
            first=inp.first[arm.root] if arm.latency else None,
            days=cal.days,
            dv01_bp=dv,
            order_bp=inp.order_bp[arm.root],
            stress_side=[
                stress_side_bp(arm.root, float(v)) if np.isfinite(v) else math.nan for v in dv
            ],
        )
    dev = np.abs(w - W_STAR)
    open_ = ~cal.blocked
    diag = {
        "sessions": len(cal.days),
        "missing_return_sessions": int((~(np.isfinite(r_es) & np.isfinite(r_zn))).sum()) - 1,
        "open_sessions": int(open_.sum()),
        "share_open_beyond_band": r4(float((dev[open_] > BAND).mean())),
        "abs_w_dev_p50": r4(float(np.median(dev[open_]))),
        "abs_w_dev_p95": r4(float(np.quantile(dev[open_], 0.95))),
    }
    return out, diag


# ------------------------------------------------------------------ statistics (from b49f)


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_se(x: FloatArray) -> float:
    """max(iid SE, NW lag 10 SE, NW lag 21 SE) of the mean (ruling 11)."""
    v = np.asarray(x, dtype=float)
    return max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))


def floored_t(x: FloatArray) -> float:
    """Mean / floored SE."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = floored_se(v)
    return float(v.mean() / se) if se > 0 else math.nan


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series."""
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean()) / sd * math.sqrt(252.0) if sd > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def window_index(cal: Calendar, lo: date, hi: date) -> IntArray:
    """Calendar indices of the sessions in [lo, hi]."""
    return np.array([i for i, d in enumerate(cal.days) if lo <= d <= hi], dtype=np.int64)


def window_stats(led: Ledger, cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only; ruling 10)."""
    idx = window_index(cal, lo, hi)
    n = len(idx)
    if n == 0:
        return {"sessions": 0}
    g, c, s = led.gross[idx], led.cost[idx], led.stress[idx]
    net, net_s = g - c, g - s
    pos = led.position[idx]
    turn = float(led.turnover[idx].sum())
    gsum, nsum, csum = float(g.sum()), float(net.sum()), float(c.sum())
    yrs = np.array([cal.days[int(i)].year for i in idx])
    by_year = pd.Series(net).groupby(yrs).sum()
    months = {(cal.days[int(i)].year, cal.days[int(i)].month) for i in idx[pos != 0]}
    span_years = ((hi - lo).days + 1) / 365.25
    srt = np.sort(net)
    ex5 = srt[: max(n - BEST_N, 0)]
    se = floored_se(net) if n > 2 else math.nan
    return {
        "sessions": n,
        "active_days": int((pos != 0).sum()),
        "active_months": len(months),
        "mean_abs_position": r4(float(np.abs(pos).mean())),
        "mean_abs_position_active": r4(float(np.abs(pos[pos != 0]).mean()))
        if (pos != 0).any()
        else math.nan,
        "share_at_clip": r4(float((np.abs(pos) >= 1.0).mean())),
        "turnover": r4(turn),
        "turnover_per_year": r4(turn / span_years),
        "gross_per_day": r4(float(g.mean())),
        "net_per_day": r4(float(net.mean())),
        "net_stress_per_day": r4(float(net_s.mean())),
        "gross_per_turnover": r4(gsum / turn) if turn > 0 else math.nan,
        "net_per_turnover": r4(nsum / turn) if turn > 0 else math.nan,
        "gross_per_round_trip": r4(2.0 * gsum / turn) if turn > 0 else math.nan,
        "gross_over_rt": r4(gsum / csum) if csum > 0 else math.nan,
        "gross_total": r4(gsum),
        "net_total": r4(nsum),
        "t_floored": r4(floored_t(net)),
        "t_floored_gross": r4(floored_t(g)),
        "t_floored_stress": r4(floored_t(net_s)),
        "se_floored": r4(se),
        "sharpe_daily": r4(sharpe(net)),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "max_year_share": r4(float((by_year / nsum).max())) if nsum > 0 else math.nan,
        "long_gross_total": r4(float(led.long_gross[idx].sum())),
        "short_gross_total": r4(float(led.short_gross[idx].sum())),
        "long_days": int((pos > 0).sum()),
        "short_days": int((pos < 0).sum()),
        "by_year": {
            str(y): {"net_total": r4(float(v)), "share": r4(float(v) / nsum) if nsum else math.nan}
            for y, v in by_year.items()
        },
    }


def l0_gates(dev: Mapping[str, Any], led: Ledger, cal: Calendar) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 12)."""
    lo, hi = WINDOWS["development"]
    idx = window_index(cal, lo, hi)
    net = led.gross[idx] - led.cost[idx]
    yrs = np.array([cal.days[int(i)].year for i in idx])
    sub = {k: r4(float(net[(yrs >= a) & (yrs <= b)].sum())) for k, (a, b) in SUBPERIODS.items()}
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    span_years = ((hi - lo).days + 1) / 365.25
    sd_eff = floored_se(net) * math.sqrt(len(net))
    mde = 2.0 * sd_eff / math.sqrt(VAL_YEARS * len(net) / span_years)
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(np.isfinite(mde) and mde <= dev["net_per_day"]),
    }
    under = dev["active_months"] < UNDERPOWERED_N
    ok = all(g.values())
    verdict = ("pass, underpowered: review" if under else "pass") if ok else "fail"
    return {
        "gates": g,
        "subperiod_net_total": sub,
        "val_mde_per_day": r4(mde),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": verdict,
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], corr: float) -> dict[str, Any]:
    """Batch 16 admission with the CLOCKWF-1 correlation, plus recent net > 0 (ruling 13)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(np.isfinite(x) and x > 0)

    c = {
        "dev_net_gt_0": pos(dev.get("net_per_day", math.nan)),
        "val_net_gt_0": pos(val.get("net_per_day", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "clockwf1_corr_lt_0p3": bool(np.isfinite(corr) and corr < ADMIT_CORR),
    }
    admitted = all(c.values())
    recent = pos(rec.get("net_per_day", math.nan))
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


# ------------------------------------------------------------------ CLOCKWF-1 (from b49f)


def load_frozen() -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash."""
    sha = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if sha != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b49h", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, dict[str, Any]]:
    """CLOCKWF-1's 2019-2024 daily net (frozen functions, test years 2019-2024; ruling 14)."""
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


def corr_with(led: Ledger, cal: Calendar, cw: pd.Series) -> float:
    """Daily correlation of an arm's 2019-2024 net with CLOCKWF-1 on CLOCKWF-1's sessions."""
    idx = window_index(cal, date(2019, 1, 1), date(2024, 12, 31))
    mine = pd.Series(led.gross[idx] - led.cost[idx], index=[cal.days[int(i)] for i in idx])
    x = mine.reindex(cw.index, fill_value=0.0).to_numpy(dtype=float)
    y = cw.to_numpy(dtype=float)
    if x.std() == 0 or y.std() == 0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


# ------------------------------------------------------------------ main


def arm_results(
    ledgers: Mapping[str, Ledger], cal: Calendar, cfg: RunConfig, cw: pd.Series | None
) -> dict[str, Any]:
    """Statistics, gates, admission, correlation and Holm of every arm."""
    out: dict[str, Any] = {"arms": {}}
    for a, led in ledgers.items():
        st = {w: window_stats(led, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        res: dict[str, Any] = {"stats": st, "counts": dict(led.counts)}
        if not cfg.post_pass and cw is not None:
            corr = corr_with(led, cal, cw)
            res["clockwf1_corr_2019_2024"] = r4(corr)
            res["l0"] = l0_gates(st["development"], led, cal)
            res["book"] = book_checks(st, corr)
        out["arms"][a] = res
    out["holm"] = {
        w: holm(
            {a: p_two(out["arms"][a]["stats"][w].get("t_floored", math.nan)) for a in SECONDARIES}
        )
        for w in cfg.windows
    }
    return out


def run(cfg: RunConfig) -> dict[str, Any]:
    """Every arm on one calendar; writes the results file (and trials on the default run)."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inp = load_inputs(cfg)
    ledgers, diag = run_arms(inp)
    cw, cw_info = (None, {}) if cfg.post_pass else clockwf1_book()
    results: dict[str, Any] = {
        "screen": "L0 batch 49b screen H",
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
            "sessions": len(inp.cal.days),
            "first": inp.cal.days[0].isoformat(),
            "last": inp.cal.days[-1].isoformat(),
        },
        "clockwf1": cw_info,
        CARD: arm_results(ledgers, inp.cal, cfg, cw) | {"tracker": diag},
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
    ("active_days", "count", "sessions with a non-zero position"),
    ("mean_abs_position", "units", "mean |position| over all sessions, units of 3k DV01"),
    ("turnover", "units", "sum of |position change|, units of 3k DV01"),
    ("gross_per_day", "bp", "mean gross bp per session per 3k unit"),
    ("net_per_day", "bp", "mean net bp per session, desk-v1 per unit of change"),
    ("gross_per_turnover", "bp", "gross bp per unit of turnover"),
    ("net_per_turnover", "bp", "net bp per unit of turnover"),
    ("gross_per_round_trip", "bp", "gross bp per round trip (2 units of turnover)"),
    ("gross_over_rt", "ratio", "total gross / total desk-v1 cost"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("net_stress_per_day", "bp", "mean net bp per session, one tick per side + fees"),
    ("t_floored_stress", "t", "stress net daily t"),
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
                "note": f"L0 batch 49b screen H (Claude): {note}; rulings in b49h/REPORT.md",
            }
        )

    def num(v: Any) -> float:
        return float(v) if v is not None else math.nan

    for arm, res in results[CARD]["arms"].items():
        cid = f"{CARD}/{arm}/{TAG}"
        st = res["stats"]
        for w, s in st.items():
            n = int(s["sessions"])
            for key, unit, note in METRICS:
                row(cid, w, key, value=num(s.get(key)), unit=unit, n=n, note=note)
        dev_n = int(st["development"]["sessions"])
        val_n = int(st["validation"]["sessions"])
        rec_n = int(st["recent"]["sessions"])
        extra = (
            ("development", "l0_pass", float(res["l0"]["pass"]), "pass", dev_n, "L0 verdict"),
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
                num(res["clockwf1_corr_2019_2024"]),
                "ratio",
                val_n,
                "daily correlation with CLOCKWF-1's 2019-2024 book",
            ),
        )
        for sample, metric, val, unit, n_obs, note in extra:
            row(cid, sample, metric, value=val, unit=unit, n=n_obs, note=note)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: the default sealed run, or ``--post-pass-read`` (refused without a pass)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single frozen read after a pass: load to 2026-11-30, report 2025-2026",
    )
    args = ap.parse_args(argv)
    cfg = make_config(post_pass=args.post_pass_read)
    if cfg.post_pass:
        check_post_pass_allowed(HERE / "results.json", HERE / cfg.out_name)
    res = run(cfg)
    keys = ("active_days", "turnover", "gross_per_day", "net_per_day", "t_floored")
    show: dict[str, Any] = {
        "out": cfg.out_name,
        "latest_date_loaded": max(LOADED.values()),
        CARD: {
            a: {w: {k: s.get(k) for k in keys} for w, s in r["stats"].items()}
            for a, r in res[CARD]["arms"].items()
        },
    }
    print(json.dumps(clean(show), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
