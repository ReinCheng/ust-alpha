"""L0 batch 51 screen R (Claude): MPS-1, fade the predictable FOMC surprise in the statement window.

Binding text: card MPS-1 of ``research/signals/L0/batch_2026-12-10_b51_ruleflows.md``, its rule in
``research/ideas/round51_2026-12-10/SCOUT_LITERATURE.md`` section 3, and the batch 31 common rules.
The rulings are in ``REPORT.md`` (numbers in comments refer to them). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b51r/run_b51r.py

Default: loads session dates through 2024-12-31 only and writes ``results.json`` and
``trials.jsonl``. ``--post-pass-read`` is the card's single read after a pass: refused unless
``results.json`` records an H1 pass; it loads through 2026-11-30 and writes
``results_postpass.json`` (2025-01-01..2026-11-30 only). Outputs are aggregates only: no price
level, no trade ledger, no cost parameter.
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import STIR_SWITCH, pack_legs
from ustalpha.units import spec

type FloatArray = npt.NDArray[np.float64]

HERE: Final = Path(__file__).resolve().parent
CARD: Final = "MPS-1"
BUILD: Final = "b51r"
RUN_ID: Final = "claude-r1-20261210"
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
DATA_START: Final = date(2010, 6, 7)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOW: Final = ("post-pass", (date(2025, 1, 1), POSTPASS_END))
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per unit
N_SD: Final = 16  # trailing windows for each sd (ruling 8)
ENTRY_OFF: Final = -10  # minutes from the statement (ruling 3)
EXIT_OFF: Final = 20
LOOKBACK: Final = 15  # minutes: "the last trade before T" looks back this far
MARK_HOUR: Final = 14  # 15:00 mark = last bar starting 14:00-14:59 New York
NEWS_ROOTS: Final = ("ES", "CL", "HG", "GC")
COM_ROOTS: Final = ("CL", "HG", "GC")
PACK: Final = (5, 8)
STIR_FEE_BP_RT: Final = 2.50 / 25.0  # USD 2.50 per contract per round trip at USD 25 per bp
TSY_FEE_USD_SIDE: Final = 1.25
S2_SESSIONS: Final = 3
S3_FROM: Final = date(2016, 1, 1)
VAL_STATEMENTS: Final = 31  # scheduled statements 2019-2022 (calendar fact, ruling 18)
MIN_L0_EVENTS: Final = 100
ANNUAL: Final = 252.0
ARMS: Final = ("H1", "S1", "S2", "S3")
DIAG: Final = ("D1",)
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
NY: Final = "America/New_York"
FIRST_RUN_DISCLOSURE: Final = {
    "rule": "ruling 7 as first written (ZT calendar chain, every root marked every session)",
    "windows_missing": {"ES": 12, "CL": 2, "HG": 3, "GC": 4},
    "h1_events": {"development": 4, "validation": 10, "recent": 4},
    "h1_net_bp": {"development": -0.32, "validation": -0.98, "recent": 4.19},
    "h1_t_floored": {"development": -0.43, "validation": -0.66, "recent": 1.66},
}

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was asked for without a recorded H1 pass."""


# ------------------------------------------------------------------ seal and small helpers


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on a date after ``end``; record the latest date seen per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


def year_files(root: str, end: date) -> list[str]:
    """1-minute partition files of ``root`` up to ``end.year`` (later years never opened)."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    files: list[str] = []
    for d in sorted(base.glob("year=*")):
        if int(d.name.split("=")[1]) <= end.year:
            files.extend(str(f) for f in sorted(d.glob("*.parquet")))
    if not files:
        msg = f"no 1-minute partitions for {root}"
        raise FileNotFoundError(msg)
    return files


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


def hhmm(text: str) -> int:
    """Minute of day of ``'HH:MM'``."""
    h, m = text.strip().split(":")
    return int(h) * 60 + int(m)


# ------------------------------------------------------------------ pure rule pieces (tested)


def price_before(
    minutes: FloatArray, closes: FloatArray, x: int, lookback: int = LOOKBACK
) -> float:
    """Close of the last bar starting in ``[x - lookback, x)`` (minutes of the New York day)."""
    m = (minutes >= x - lookback) & (minutes < x)
    if not m.any():
        return math.nan
    idx = np.flatnonzero(m)
    return float(closes[idx[np.argmax(minutes[idx])]])


def mark_1500(minutes: FloatArray, closes: FloatArray) -> float:
    """15:00 mark: close of the last bar starting 14:00-14:59 New York (ruling 3)."""
    return price_before(minutes, closes, (MARK_HOUR + 1) * 60, lookback=60)


def window_bounds(
    statements: Sequence[date], sessions: Sequence[date]
) -> list[tuple[date, date] | None]:
    """News window per statement (ruling 6).

    From the first session after the previous statement's date to the last session before this
    statement's date; ``None`` for the first statement or when the window would be empty.
    """
    days = np.array(sessions, dtype="datetime64[D]")
    out: list[tuple[date, date] | None] = [None]
    for prev, cur in itertools.pairwise(statements):
        a = int(np.searchsorted(days, np.datetime64(prev, "D"), side="right"))
        b = int(np.searchsorted(days, np.datetime64(cur, "D"), side="left")) - 1
        if a >= len(days) or b < 0 or a > b:
            out.append(None)
            continue
        out.append((sessions[a], sessions[b]))
    return out


def own_sessions(marks: Mapping[tuple[date, int], float], fronts: Mapping[date, int]) -> list[date]:
    """A root's own calendar: sessions on which its front contract has a 15:00 mark."""
    return sorted(d for d, c in fronts.items() if (d, c) in marks)


def chained_log_change(
    marks: Mapping[tuple[date, int], float],
    fronts: Mapping[date, int],
    own: Sequence[date],
    start: date,
    end: date,
) -> float:
    """Chained front-contract log change over the root's own sessions in ``[start, end]``.

    Ruling 7 (amended): the span is the root's own marked sessions inside the window (so the
    first mark is at or after ``start`` and the last at or before ``end``). Each link (d', d] is
    priced in the front of d on both sessions, or else in the front of d' (the contract held into
    d); a link neither prices is NaN, and so is a span of fewer than two sessions.
    """
    span = [d for d in own if start <= d <= end]
    if len(span) < 2:
        return math.nan
    total = 0.0
    for a, b in itertools.pairwise(span):
        link = math.nan
        for c in (fronts.get(b), fronts.get(a)):
            if c is None:
                continue
            p0, p1 = marks.get((a, c)), marks.get((b, c))
            if p0 is not None and p1 is not None and p0 > 0 and p1 > 0:
                link = math.log(p1 / p0)
                break
        if not math.isfinite(link):
            return math.nan
        total += link
    return total


def trailing_sd(x: FloatArray, n: int = N_SD) -> FloatArray:
    """Sample sd (ddof 1) of ``x[k-n:k]`` for each k; NaN unless all n earlier values are finite."""
    out = np.full(len(x), np.nan)
    for k in range(n, len(x)):
        w = x[k - n : k]
        if np.isfinite(w).all():
            out[k] = float(np.std(w, ddof=1))
    return out


def signal_c(z_es: FloatArray, z_com: FloatArray) -> FloatArray:
    """Signal c = (z_ES + z_COM) / 2 (ruling 9)."""
    return (z_es + z_com) / 2.0


def position(c: FloatArray) -> FloatArray:
    """Position s = -clip(c, -1, 1): the fade (s > 0 = long futures)."""
    return -np.clip(c, -1.0, 1.0)


def floored_t(x: FloatArray) -> float:
    """Floored t: mean / max(iid, NW lag 10, NW lag 21 SE) of a daily series (ruling 17)."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 10 or not np.isfinite(v).all():
        return math.nan
    e = v - v.mean()
    g0 = float(e @ e) / n
    if g0 <= 0:
        return 0.0
    ses = [math.sqrt(float(np.var(v, ddof=1)) / n)]
    for lag in (10, 21):
        s = g0
        for k in range(1, min(lag, n - 1) + 1):
            s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
        ses.append(math.sqrt(max(s, 0.0) / n))
    return float(v.mean() / max(ses))


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series."""
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    return float(np.mean(x)) / sd * math.sqrt(ANNUAL) if sd > 0 else 0.0


def holm(p: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (monotone, capped at 1); NaN p stays NaN and is not counted."""
    items = sorted(((v, k) for k, v in p.items() if math.isfinite(v)))
    m = len(items)
    out = dict.fromkeys(p, math.nan)
    run = 0.0
    for i, (v, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * v))
        out[k] = run
    return out


def p_two_sided(t: float) -> float:
    """Two-sided normal p of a t statistic."""
    return math.erfc(abs(t) / math.sqrt(2.0)) if math.isfinite(t) else math.nan


def post_pass_allowed(results_path: Path) -> bool:
    """True only when ``results.json`` exists and records ``h1_pass`` true (ruling 22)."""
    if not results_path.is_file():
        return False
    try:
        res = json.loads(results_path.read_text())
    except json.JSONDecodeError:
        return False
    return res.get("verdict", {}).get("h1_pass") is True


# ------------------------------------------------------------------ loaders


def load_fronts(root: str, end: date) -> dict[date, int]:
    """``front_id`` of ``rolls_volume`` per session (ruling 4), sessions <= ``end``."""
    path = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
    df = (
        _connect()
        .execute(
            "SELECT CAST(session_date AS DATE) AS d, CAST(front_id AS BIGINT) AS f "
            "FROM read_parquet(?) WHERE root = ? AND front_id IS NOT NULL "
            "AND CAST(session_date AS DATE) <= ?",
            [str(path), root, end],
        )
        .df()
    )
    days = pd.to_datetime(df["d"]).dt.date
    guard(f"rolls_{root}", days, end)
    return dict(zip(days, df["f"].astype(int), strict=True))


def load_marks(root: str, ids: Iterable[int], end: date) -> dict[tuple[date, int], float]:
    """15:00 mark per (session, contract) for the given contracts (ruling 3)."""
    q = f"""
    SELECT session_date AS d, instrument_id AS i, arg_max(close, ts_event) AS px
    FROM read_parquet($files, hive_partitioning = true)
    WHERE session_date <= $end AND volume > 0
        AND hour(timezone('{NY}', ts_event)) = {MARK_HOUR}
        AND CAST(timezone('{NY}', ts_event) AS DATE) = session_date
        AND list_contains($ids, CAST(instrument_id AS BIGINT))
    GROUP BY ALL
    """
    con = _connect()
    df = con.execute(
        q, {"files": year_files(root, end), "end": end, "ids": sorted({int(i) for i in ids})}
    ).df()
    days = pd.to_datetime(df["d"]).dt.date
    guard(f"marks_{root}", days, end)
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(days, df["i"], df["px"], strict=True)
        if np.isfinite(p)
    }


def load_intraday(root: str, days: Iterable[date], end: date) -> pd.DataFrame:
    """Bars of ``root`` starting 11:00-15:59 New York on the given session dates."""
    want = sorted({d for d in days if d <= end})
    q = f"""
    SELECT session_date AS d, instrument_id AS i, close AS px,
        hour(timezone('{NY}', ts_event)) * 60 + minute(timezone('{NY}', ts_event)) AS m,
        CAST(timezone('{NY}', ts_event) AS DATE) AS nyd
    FROM read_parquet($files, hive_partitioning = true)
    WHERE session_date <= $end AND volume > 0
        AND list_contains($days, session_date)
        AND hour(timezone('{NY}', ts_event)) BETWEEN 11 AND 15
    """
    df = _connect().execute(q, {"files": year_files(root, end), "end": end, "days": want}).df()
    df["d"] = pd.to_datetime(df["d"]).dt.date
    df["nyd"] = pd.to_datetime(df["nyd"]).dt.date
    guard(f"intraday_{root}", df["d"], end)
    df = df.loc[df["d"] == df["nyd"]]
    return df.assign(i=df["i"].astype(int), m=df["m"].astype(float))


def intraday_price(bars: pd.DataFrame, day: date, inst: int, x: int) -> float:
    """Last trade before minute ``x`` of ``day`` in contract ``inst`` (ruling 3)."""
    g = bars.loc[(bars["d"] == day) & (bars["i"] == inst)]
    if g.empty:
        return math.nan
    return price_before(g["m"].to_numpy(float), g["px"].to_numpy(float), x)


def load_statements(end: date) -> pd.DataFrame:
    """Scheduled FOMC statements dated <= ``end`` (ruling 5)."""
    cal = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv", dtype=str)
    cal = cal.loc[cal["scheduled"].str.strip() == "1"].copy()
    cal["day"] = pd.to_datetime(cal["date"]).dt.date
    cal = cal.loc[cal["day"] <= end]
    guard("fomc_events", cal["day"], end)
    cal["minute"] = cal["statement_et"].map(hhmm)
    return cal[["day", "minute"]].sort_values("day").reset_index(drop=True)


def load_gsw(end: date) -> pd.DataFrame:
    """GSW curve rows dated <= ``end`` (later rows dropped on load, ruling 1)."""
    curve = load_gsw_curve()
    curve = curve.loc[pd.to_datetime(curve["date"]).dt.date <= end].reset_index(drop=True)
    guard("gsw", pd.to_datetime(curve["date"]).dt.date, end)
    return curve


def load_pack_legs(stmts: Sequence[date], end: date) -> dict[date, tuple[str, list[int], float]]:
    """Red pack legs per statement (ruling 11): root, instrument ids, mean tick in rate bp."""
    parts = []
    for root, lo, hi in (
        ("GE", date(2010, 1, 1), min(end, STIR_SWITCH)),
        ("SR3", date(2022, 1, 1), end),
    ):
        strip = read_stir_strip(root, lo, hi + timedelta(days=1))
        parts.append(strip.loc[strip["family"].eq("quarterly")])
    q = pd.concat(parts, ignore_index=True)
    q = q.assign(trade_date=pd.to_datetime(q["trade_date"]).dt.date)
    q = q.loc[q["trade_date"] <= end]
    guard("stir_strip", q["trade_date"], end)
    legs = pack_legs(q, *PACK)
    look = q.drop_duplicates(["root", "trade_date", "contract_key"]).set_index(
        ["root", "trade_date", "contract_key"]
    )
    by_root = {r: sorted(g["trade_date"].unique()) for r, g in q.groupby("root")}
    out: dict[date, tuple[str, list[int], float]] = {}
    for d in stmts:
        root = "GE" if d <= STIR_SWITCH else "SR3"
        tds = np.array(by_root.get(root, []), dtype="datetime64[D]")
        k = int(np.searchsorted(tds, np.datetime64(d, "D"), side="left")) - 1
        if k < 0:
            continue
        td = pd.Timestamp(tds[k]).date()
        keys = legs.get((root, td))
        if keys is None:
            continue
        rows = look.loc[[(root, td, key) for key in keys]]
        out[d] = (
            root,
            [int(x) for x in rows["instrument_id"]],
            float(rows["tick_px"].mean()) * 100.0,
        )
    return out


def load_clock_book() -> pd.Series:
    """CLOCKWF-1's 2019-2024 daily net (ruling 20), frozen module imported unchanged."""
    sha = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if sha != FROZEN_SHA:
        msg = f"clockwf1_frozen.py sha256 changed: {sha}"
        raise RuntimeError(msg)
    mod = _import(FROZEN_PATH, "clockwf1_frozen_b51r")
    cfg = mod.make_config(tuple(range(2019, 2025)), post_pass=False)
    inp = mod.load_inputs(cfg)
    mach = mod.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=cfg.test_years,
        lag=mod.PRIMARY_LAG,
        footprints=inp.footprints,
    )
    net = pd.Series(mach.net["full"], index=list(inp.cal.days))
    return net.loc[[d.year >= 2019 and d.year <= 2024 for d in net.index]]


def _import(path: Path, name: str) -> ModuleType:
    sp = importlib.util.spec_from_file_location(name, path)
    if sp is None or sp.loader is None:
        msg = f"cannot import {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(sp)
    sys.modules[name] = mod
    sp.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ the screen


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One statement's trades (bp of yield per USD 3k DV01 unit; daily bookings by session)."""

    day: date
    c: float
    zt_move_bp: float  # ZT yield change over the H1 times (IC target)
    s: float
    legs: dict[str, dict[date, float]]  # arm -> session -> net
    gross: dict[str, float]
    cost: dict[str, float]
    stress: dict[str, float]


def news_signal(
    days: Sequence[date], sessions: Sequence[date], end: date
) -> tuple[FloatArray, dict[str, Any]]:
    """C per scheduled statement (rulings 6-9) and the window counts."""
    bounds = window_bounds(days, sessions)
    news: dict[str, FloatArray] = {}
    missing: dict[str, int] = {}
    for root in NEWS_ROOTS:
        fr = load_fronts(root, end)
        mk = load_marks(root, set(fr.values()), end)
        own = own_sessions(mk, fr)
        vals = np.array(
            [chained_log_change(mk, fr, own, *b) if b is not None else math.nan for b in bounds]
        )
        news[root] = vals
        missing[root] = int(sum(b is not None for b in bounds) - np.isfinite(vals).sum())
    com = np.mean(np.vstack([news[r] for r in COM_ROOTS]), axis=0)
    es = news["ES"]
    c = signal_c(es / trailing_sd(es), com / trailing_sd(com))
    counts = {"window_missing_by_root": missing, "windows_valid": int(np.isfinite(es + com).sum())}
    return c, counts


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """Gross, round-trip cost, stress cost (bp per 3k unit) and daily net bookings of one arm."""

    gross: float
    cost: float
    stress: float
    book: dict[date, float]


def s2_trade(
    *,
    d: date,
    s: float,
    p0: float,
    path: Sequence[float | None],
    days: Sequence[date],
    bp_per_pt: float,
    rt: float,
    rt_stress: float,
) -> Trade | None:
    """S2 (ruling 12): entry price ``p0``, then the 15:00 marks ``path`` on ``days`` (d first)."""
    if any(p is None for p in path):
        return None
    px = [p0, *[float(p) for p in path if p is not None]]
    book = {days[j]: s * (px[j + 1] - px[j]) * bp_per_pt for j in range(len(days))}
    book[d] -= rt / 2.0
    book[days[-1]] -= rt / 2.0
    return Trade(gross=s * (px[-1] - p0) * bp_per_pt, cost=rt, stress=rt_stress, book=book)


def s1_trade(*, d: date, s: float, q0: FloatArray, q1: FloatArray, tick_bp: float) -> Trade | None:
    """S1 (ruling 11): red pack legs' prices at entry and exit (index points)."""
    if not (np.isfinite(q0).all() and np.isfinite(q1).all()):
        return None
    g = s * float(np.mean(q1 - q0)) * 100.0
    a = abs(s)
    rt = (tick_bp + STIR_FEE_BP_RT) * a
    return Trade(gross=g, cost=rt, stress=(2.0 * tick_bp + STIR_FEE_BP_RT) * a, book={d: g - rt})


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the per-event trades need."""

    sessions: list[date]
    zt_front: dict[date, int]
    zt_marks: dict[tuple[date, int], float]
    zt_bars: pd.DataFrame
    dv01: dict[date, float]
    pack: dict[date, tuple[str, list[int], float]]
    stir_bars: dict[str, pd.DataFrame]
    desk: desk_cost.DeskCost


def event_trades(inp: Inputs, d: date, t0: int, c: float, drop: dict[str, int]) -> Event | None:
    """All arms of one statement (rulings 10-15); ``None`` when H1 has no price."""
    s = float(position(np.array([c]))[0])
    inst = inp.zt_front[d]
    p0 = intraday_price(inp.zt_bars, d, inst, t0 + ENTRY_OFF)
    p1 = intraday_price(inp.zt_bars, d, inst, t0 + EXIT_OFF)
    if not (np.isfinite(p0) and np.isfinite(p1)):
        drop["H1_no_price"] += 1
        return None
    dv = inp.dv01[d]
    bp_per_pt = 100.0 / dv
    a = abs(s)
    zt = spec("ZT")
    rt_desk = 2.0 * inp.desk.order_cost_bp(K_DV01) * a
    rt_stress = 2.0 * (zt.tick_usd + TSY_FEE_USD_SIDE) / (dv / 100.0 * zt.point_usd) * a
    g = s * (p1 - p0) * bp_per_pt
    trades: dict[str, Trade] = {
        "H1": Trade(gross=g, cost=rt_desk, stress=rt_stress, book={d: g - rt_desk})
    }
    if d >= S3_FROM:
        trades["S3"] = trades["H1"]
    rt_d1 = 2.0 * inp.desk.order_cost_bp(K_DV01 * a, extrapolate=True) * a
    trades["D1"] = Trade(gross=g, cost=rt_d1, stress=rt_stress, book={d: g - rt_d1})
    k = inp.sessions.index(d)
    if k + S2_SESSIONS >= len(inp.sessions):
        drop["S2_after_end"] += 1
    else:
        span = inp.sessions[k : k + S2_SESSIONS + 1]
        s2 = s2_trade(
            d=d,
            s=s,
            p0=p0,
            path=[inp.zt_marks.get((x, inst)) for x in span],
            days=span,
            bp_per_pt=bp_per_pt,
            rt=rt_desk,
            rt_stress=rt_stress,
        )
        if s2 is None:
            drop["S2_no_mark"] += 1
        else:
            trades["S2"] = s2
    if d not in inp.pack:
        drop["S1_no_pack"] += 1
    else:
        root, ids, tick_bp = inp.pack[d]
        bars = inp.stir_bars[root]
        q0 = np.array([intraday_price(bars, d, j, t0 + ENTRY_OFF) for j in ids])
        q1 = np.array([intraday_price(bars, d, j, t0 + EXIT_OFF) for j in ids])
        s1 = s1_trade(d=d, s=s, q0=q0, q1=q1, tick_bp=tick_bp)
        if s1 is None:
            drop["S1_no_price"] += 1
        else:
            trades["S1"] = s1
    return Event(
        day=d,
        c=c,
        zt_move_bp=-(p1 - p0) * bp_per_pt,
        s=s,
        legs={k: v.book for k, v in trades.items()},
        gross={k: v.gross for k, v in trades.items()},
        cost={k: v.cost for k, v in trades.items()},
        stress={k: v.stress for k, v in trades.items()},
    )


def build(end: date) -> tuple[list[date], list[Event], dict[str, Any]]:
    """Load inputs to ``end`` and return the calendar, the traded events and the counts."""
    stm = load_statements(end)
    zt_front = load_fronts("ZT", end)
    zt_marks = load_marks("ZT", set(zt_front.values()), end)
    sessions = sorted(d for d, c in zt_front.items() if (d, c) in zt_marks and d >= DATA_START)
    stm = stm.loc[stm["day"].isin(set(sessions)) | (stm["day"] < DATA_START)]
    stm = stm.reset_index(drop=True)
    days = list(stm["day"])
    c_all, counts = news_signal(days, sessions, end)
    counts["scheduled_statements"] = len(days)
    idx = [i for i, d in enumerate(days) if d >= DATA_START and np.isfinite(c_all[i])]
    counts["burn_in_or_invalid"] = int(sum(d >= DATA_START for d in days) - len(idx))
    ev_days = [days[i] for i in idx]
    dv01 = futures_dv01_bp_series("ZT", ev_days, curve=load_gsw(end))
    pack = load_pack_legs(ev_days, end)
    inp = Inputs(
        sessions=sessions,
        zt_front=zt_front,
        zt_marks=zt_marks,
        zt_bars=load_intraday("ZT", ev_days, end),
        dv01=dict(zip(ev_days, dv01.to_numpy(float), strict=True)),
        pack=pack,
        stir_bars={
            r: load_intraday(r, [d for d, v in pack.items() if v[0] == r], end)
            for r in {v[0] for v in pack.values()}
        },
        desk=desk_cost.load()["ZT"],
    )
    drop = dict.fromkeys(
        ("H1_no_price", "S1_no_pack", "S1_no_price", "S2_no_mark", "S2_after_end"), 0
    )
    events = [
        e
        for i in idx
        if c_all[i] != 0.0
        and (e := event_trades(inp, days[i], int(stm.loc[i, "minute"]), float(c_all[i]), drop))
        is not None
    ]
    counts["dropped"] = drop
    counts["traded_h1"] = len(events)
    return sessions, events, counts


def daily_series(arm: str, events: Sequence[Event], sessions: Sequence[date]) -> pd.Series:
    """Daily net of an arm over the calendar; flat sessions 0 (ruling 16)."""
    x = pd.Series(0.0, index=list(sessions))
    for e in events:
        for d, v in e.legs.get(arm, {}).items():
            x[d] += v
    return x


def stress_series(arm: str, events: Sequence[Event], sessions: Sequence[date]) -> pd.Series:
    """Daily stress net: the desk or tick cost replaced by the one-tick stress on the same days."""
    x = daily_series(arm, events, sessions)
    for e in events:
        book = e.legs.get(arm)
        if book is None:
            continue
        extra = e.stress[arm] - e.cost[arm]
        ds = sorted(book)
        x[ds[0]] -= extra / 2.0
        x[ds[-1]] -= extra / 2.0
    return x


def window_stats(
    arm: str,
    events: Sequence[Event],
    sessions: Sequence[date],
    lo: date,
    hi: date,
) -> dict[str, Any]:
    """Per-window statistics of one arm."""
    ev = [e for e in events if arm in e.legs and lo <= e.day <= hi]
    sel = [d for d in sessions if lo <= d <= hi]
    net_d = daily_series(arm, events, sessions).loc[sel]
    # only events of this window book into it (no trade crosses a window end: checked)
    own = daily_series(arm, ev, sessions).loc[sel]
    if not np.allclose(net_d.to_numpy(), own.to_numpy()):
        msg = f"{arm}: a trade crosses the window boundary {lo}..{hi}"
        raise RuntimeError(msg)
    st_d = stress_series(arm, ev, sessions).loc[sel]
    g = np.array([e.gross[arm] for e in ev])
    c = np.array([e.cost[arm] for e in ev])
    n = len(ev)
    out: dict[str, Any] = {"events": n, "sessions": len(sel)}
    if n == 0:
        return out
    netv = g - c
    by_year: dict[str, float] = {}
    for e, v in zip(ev, netv, strict=True):
        by_year[str(e.day.year)] = by_year.get(str(e.day.year), 0.0) + float(v)
    x = net_d.to_numpy(float)
    top5 = np.sort(x)[::-1][5:] if len(x) > 5 else np.array([0.0])
    out |= {
        "gross_bp": float(g.mean()),
        "net_bp": float(netv.mean()),
        "net_sd_bp": float(netv.std(ddof=1)) if n > 1 else math.nan,
        "rt_bp": float(c.mean()),
        "gross_over_rt": float(g.mean() / c.mean()) if c.mean() > 0 else math.nan,
        "t_floored": floored_t(x),
        "sharpe": sharpe(x),
        "stress_net_bp": float(netv.mean() - np.mean([e.stress[arm] - e.cost[arm] for e in ev])),
        "stress_t_floored": floored_t(st_d.to_numpy(float)),
        "hit_rate": float((netv > 0).mean()),
        "mean_abs_s": float(np.mean([abs(e.s) for e in ev])),
        "long_events": int(sum(e.s > 0 for e in ev)),
        "long_net_bp": _mean([v for e, v in zip(ev, netv, strict=True) if e.s > 0]),
        "short_net_bp": _mean([v for e, v in zip(ev, netv, strict=True) if e.s < 0]),
        "net_by_year_bp_sum": by_year,
        "daily_mean_ex_top5": float(top5.mean()),
        "max_year_share": (max(by_year.values()) / float(netv.sum()))
        if netv.sum() > 0
        else math.nan,
    }
    sub: dict[str, Any] = {}
    for name, (ya, yb) in SUBPERIODS.items():
        vs = [v for e, v in zip(ev, netv, strict=True) if ya <= e.day.year <= yb]
        sub[name] = {"events": len(vs), "net_bp": _mean(vs)}
    out["subperiods"] = sub
    return out


def _mean(v: Sequence[float]) -> float:
    return float(np.mean(v)) if len(v) else math.nan


def ic_stats(events: Sequence[Event], lo: date, hi: date) -> dict[str, Any]:
    """IC of c with the ZT window yield change (ruling 17)."""
    ev = [e for e in events if lo <= e.day <= hi and np.isfinite(e.zt_move_bp)]
    if len(ev) < 3:
        return {"n": len(ev)}
    c = pd.Series([e.c for e in ev])
    y = pd.Series([e.zt_move_bp for e in ev])
    return {
        "n": len(ev),
        "spearman": float(c.corr(y, method="spearman")),
        "pearson": float(c.corr(y)),
        "mean_abs_zt_move_bp": float(y.abs().mean()),
    }


def verdicts(per: Mapping[str, Mapping[str, Any]], corr: float) -> dict[str, Any]:
    """L0, batch 16 admission and recent gates of one arm (rulings 18, 19)."""
    dev, val, rec = per["development"], per["validation"], per["recent"]
    if not dev.get("events"):
        return {"l0_pass": False, "admission_pass": False, "recent_net_pos": False}
    pos = sum(1 for s in dev["subperiods"].values() if s["events"] and s["net_bp"] > 0)
    mde = 2.0 * dev["net_sd_bp"] / math.sqrt(VAL_STATEMENTS)
    l0 = {
        "t_ge_2": dev["t_floored"] >= 2.0,
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": dev["gross_over_rt"] >= 3.0,
        "mde_le_dev_net": mde <= dev["net_bp"],
        "events_ge_100": dev["events"] >= MIN_L0_EVENTS,
    }
    val_ok = bool(val.get("events"))
    adm = {
        "net_pos_dev": dev["net_bp"] > 0,
        "net_pos_val": val_ok and val["net_bp"] > 0,
        "dev_t_ge_1": dev["t_floored"] >= 1.0,
        "ex_top5_pos_dev": dev["daily_mean_ex_top5"] > 0,
        "ex_top5_pos_val": val_ok and val["daily_mean_ex_top5"] > 0,
        "year_share_dev_le_40": dev["net_bp"] > 0 and dev["max_year_share"] <= 0.40,
        "year_share_val_le_60": val_ok and val["net_bp"] > 0 and val["max_year_share"] <= 0.60,
        "clockwf1_corr_lt_0.3": math.isfinite(corr) and corr < 0.3,
    }
    recent = bool(rec.get("events")) and rec["net_bp"] > 0
    return {
        "l0_gates": l0,
        "subperiods_positive": pos,
        "validation_mde_bp": mde,
        "underpowered": dev["events"] < MIN_L0_EVENTS,
        "l0_pass": all(l0.values()),
        "admission_gates": adm,
        "admission_pass": all(adm.values()),
        "recent_net_pos": recent,
        "clockwf1_corr": corr,
    }


def run(post_pass: bool = False) -> dict[str, Any]:
    """The screen; writes results (and trials for the default run)."""
    end = POSTPASS_END if post_pass else SEAL_END
    LOADED.clear()
    sessions, events, counts = build(end)
    windows = dict([POSTPASS_WINDOW]) if post_pass else dict(WINDOWS)
    arms: dict[str, Any] = {}
    clock = None if post_pass else load_clock_book()
    for arm in (*ARMS, *DIAG):
        per = {w: window_stats(arm, events, sessions, lo, hi) for w, (lo, hi) in windows.items()}
        entry: dict[str, Any] = {"windows": per}
        if clock is not None:
            x = daily_series(arm, [e for e in events if 2019 <= e.day.year <= 2024], sessions)
            x = x.reindex(clock.index).fillna(0.0)
            corr = float(np.corrcoef(x.to_numpy(float), clock.to_numpy(float))[0, 1])
            entry["clockwf1_corr_2019_2024"] = corr
            entry["verdict"] = verdicts(per, corr)
        arms[arm] = entry
    holm_out: dict[str, dict[str, float]] = {}
    for w in windows:
        ps = {a: p_two_sided(arms[a]["windows"][w].get("t_floored", math.nan)) for a in ARMS}
        holm_out[w] = holm(ps)
    ic = {w: ic_stats(events, lo, hi) for w, (lo, hi) in windows.items()}
    res: dict[str, Any] = {
        "card": CARD,
        "build": BUILD,
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "post_pass_read": post_pass,
        "seal": {"latest_date_loaded": dict(LOADED), "last_readable": end.isoformat()},
        "calendar": {
            "sessions": len(sessions),
            "first": sessions[0].isoformat(),
            "last": sessions[-1].isoformat(),
        },
        "counts": counts,
        "first_run_disclosure": FIRST_RUN_DISCLOSURE,
        "arms": arms,
        "holm": holm_out,
        "ic_c_vs_zt_move": ic,
    }
    if clock is not None:
        res["clockwf1"] = {
            "sessions": len(clock),
            "sharpe_2019_2024": sharpe(clock.to_numpy(float)),
        }
        h1 = arms["H1"]["verdict"]
        res["verdict"] = {
            "h1_pass": bool(
                h1["l0_pass"]
                and h1["admission_pass"]
                and h1["recent_net_pos"]
                and h1["clockwf1_corr"] < 0.3
            ),
            **{
                a: {
                    k: arms[a]["verdict"][k]
                    for k in ("l0_pass", "admission_pass", "recent_net_pos")
                }
                for a in ARMS
            },
        }
    name = "results_postpass.json" if post_pass else "results.json"
    (HERE / name).write_text(json.dumps(_clean(res), indent=1, default=str) + "\n")
    if not post_pass:
        write_trials(res)
    return res


def _clean(x: Any) -> Any:
    """JSON-safe: non-finite floats become None, numpy scalars become Python."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    if isinstance(x, np.bool_ | bool):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, float | np.floating):
        v = float(x)
        return round(v, 6) if math.isfinite(v) else None
    return x


TRIAL_METRICS: Final[tuple[tuple[str, str, str], ...]] = (
    ("events", "count", "events traded"),
    ("gross_bp", "bp", "mean gross bp/event per USD 3k DV01"),
    ("net_bp", "bp", "mean net bp/event"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("gross_over_rt", "ratio", "mean gross / mean round trip"),
    ("stress_net_bp", "bp", "mean net bp/event under the one-tick stress"),
    ("sharpe", "sharpe", "annualised daily Sharpe"),
)


def write_trials(res: Mapping[str, Any]) -> None:
    """``trials.jsonl``: one record per arm, window and metric (finite values only)."""
    rows: list[dict[str, Any]] = []

    def add(
        arm: str, sample: str, metric: str, value: float, *, unit: str, n: int, note: str
    ) -> None:
        if not math.isfinite(value):
            return
        rows.append(
            {
                "candidate_id": f"{CARD}/{arm}/{BUILD}",
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(value, 6),
                "unit": unit,
                "n_obs": n,
                "cost_id": "tick-v1" if arm == "S1" else "desk-v1",
                "code": res["code_sha256"],
                "status": "ok",
                "note": f"L0 batch 51 screen R (Claude): {note}; rulings in b51r/REPORT.md",
            }
        )

    for arm in (*ARMS, *DIAG):
        for w, st in res["arms"][arm]["windows"].items():
            n = int(st.get("events", 0))
            for key, unit, note in TRIAL_METRICS:
                v = st.get(key)
                if v is not None:
                    add(arm, w, key, float(v), unit=unit, n=n, note=note)
        corr = res["arms"][arm].get("clockwf1_corr_2019_2024")
        if corr is not None:
            n = int(res["arms"][arm]["windows"]["validation"].get("events", 0))
            note = "daily correlation with CLOCKWF-1's book on its 2019-2024 sessions"
            add(arm, "validation", "clockwf1_corr", float(corr), unit="corr", n=n, note=note)
    for w, ic in res["ic_c_vs_zt_move"].items():
        v = ic.get("spearman")
        if v is not None:
            note = "Spearman IC of c with the ZT window yield change"
            add("H1", w, "ic_spearman", float(v), unit="corr", n=int(ic["n"]), note=note)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: default run, or ``--post-pass-read`` (refused without an H1 pass)."""
    ap = argparse.ArgumentParser(description="MPS-1 L0 screen R")
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single read of 2025-01-01..2026-11-30; refused without an H1 pass",
    )
    args = ap.parse_args(argv)
    if args.post_pass_read and not post_pass_allowed(HERE / "results.json"):
        msg = "post-pass read refused: results.json does not record an H1 pass"
        raise PostPassRefusedError(msg)
    res = run(post_pass=args.post_pass_read)
    print(json.dumps(_clean(res.get("verdict", {})), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
