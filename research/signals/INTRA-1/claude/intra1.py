"""INTRA-1 round 1 (Claude build): one walk-forward intraday forecast for ZN (15 and 30 minutes).

Pre-registration: ``research/signals/INTRA-1/README.md`` (binding); brief
``runs/briefs/intra1_r1.md``. Development sessions only (study extract ``data/studies/intra1``,
sessions 2010-06-07..2018-12-31). 2016-2018 is the tuning window: it is seen and is not evidence.

Clock. Every one-minute bar is placed at its close time. Within a session the clock is the
"offset": minutes since 18:00 New York of the calendar day before the session date (08:20 = 860,
08:30 = 870, 14:25 = 1225, 15:00 = 1260). The price at offset m is the close of the last bar of the
session's front contract that closed at or before m (forward-filled inside the session only).

A decision at grid offset g (08:30..14:25 every 5 minutes) uses bars closed at or before g. It
fills at the close of the minute ending g + 1; the target is the ZN return from that fill to the
close of the minute ending g + 1 + h, in yield bp (``(P_exit / P_entry - 1) x 1e4 / 6.3``).

Run (from the worktree):
``USTALPHA_DATA_DIR=<extract intra1> uv run --locked python
research/signals/INTRA-1/claude/intra1.py`` (``--report-only`` rewrites REPORT.md from
results.json). Writes next to this file: ``matrix_summary.csv``, ``grid_counts.csv``,
``results.json``, ``trials.jsonl`` and ``REPORT.md`` (aggregates only, no prices, no cost
parameters: costs appear only as multiples of the round trip).
"""

import argparse
import hashlib
import json
import math
import warnings
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final, Literal, Self

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import rankdata
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars
from ustalpha.ta import stats as tst

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-intra1-r1-20261207"
SEED: Final = 20261207
DRAWS: Final = 2000
BLOCK: Final = 5
DV01_K: Final = 3.0
USD_PER_BP: Final = 1000.0 * DV01_K
SECONDARY_K: Final = 3.0
TOP_QUANTILE: Final = 0.90
NW_LAG: Final = 5

DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
TUNE_YEARS: Final = (2016, 2017, 2018)
HORIZONS: Final = (15, 30)
LAMBDAS: Final = (1, 10, 100, 1000, 10000)
ITERS: Final = (100, 300, 1000)

OWN: Final = "ZN"
RATES: Final = ("ZN", "ZT", "ZF", "ZB")
CROSS: Final = ("ES", "NQ", "CL", "GC", "6E", "6J")
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.4, "ZN": 6.3, "ZB": 15.0}
WINDOWS_A: Final = ("1m", "5m", "15m", "60m", "s0820", "sprev15")
WINDOWS_B: Final = ("5m", "15m", "60m", "s0820")
LAG_MIN: Final[dict[str, int]] = {"1m": 1, "5m": 5, "15m": 15, "60m": 60}
RESID_ROOTS: Final = ("ZN", "ZF", "ZB")  # residual of ZN on ZF and ZB, in every build
EVENTS: Final = ("bls", "auction", "fomc", "fedop")
CAP: Final = 480

NCOL: Final = 1261  # offsets 0..1260 (18:00 previous day .. 15:00)
OFF_0820: Final = 860
OFF_1500: Final = 1260
OFF_1455: Final = 1255
GRID: Final = np.arange(870, 1226, 5, dtype=np.int64)  # 08:30 .. 14:25, 72 decisions
NGRID: Final = len(GRID)
COVERAGE: Final = 0.90
BETA_SESSIONS: Final = 60
REL_SESSIONS: Final = 20

SEEN_NOTE: Final = (
    "2016-2018 is the tuning window: it chose the model and is seen data, not evidence. "
    "Only holdout A (2019-2022) decides."
)


# ---------------------------------------------------------------------------------------------
# Inputs: names
# ---------------------------------------------------------------------------------------------


def resid_names() -> tuple[str, str]:
    """Names of the two curve-residual inputs (always the ZN residual, replication included)."""
    return "resid_zn_15m", "resid_zn_60m"


def input_names() -> list[str]:
    """Canonical input order (blocks A-E, as the brief lists them)."""
    a = [f"ret_{r}_{w}" for r in RATES for w in WINDOWS_A] + list(resid_names())
    b = [f"ret_{r}_{w}" for r in CROSS for w in WINDOWS_B]
    c = ["rv30_rel", "vol30_rel", "pos_on_range", "pos_day_range", "on_range_bp"]
    d = ["min_since_0820"]
    d += [f"{k}_{e}" for e in EVENTS for k in ("to", "since")]
    d += ["evt_in_h", "dow", "days_to_me", "refund_wk"]
    e = ["prev_target_h", "sum_ret5_session"]
    return a + b + c + d + e


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """One root's front-contract minutes as dense session x offset arrays."""

    root: str
    sessions: tuple[date, ...]
    contract: IntArray  # (S,)
    close: FloatArray  # (S, NCOL) forward-filled inside the session; NaN before the first bar
    high: FloatArray  # (S, NCOL) raw, NaN where no bar
    low: FloatArray  # (S, NCOL) raw, NaN where no bar
    volume: FloatArray  # (S, NCOL) 0 where no bar
    has_bar: BoolArray  # (S, NCOL)
    non_weekday: tuple[date, ...] = ()  # session rows dated Saturday or Sunday, dropped


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Scheduled events (offsets per session date) and the refunding weeks (ISO year, week)."""

    events: Mapping[str, Mapping[date, tuple[int, ...]]]
    refunding_weeks: frozenset[tuple[int, int]]


def ffill_rows(a: FloatArray) -> FloatArray:
    """Forward-fill NaN along axis 1 (inside each row only)."""
    m = a.shape[1]
    idx = np.where(np.isnan(a), 0, np.arange(m, dtype=np.int64)[None, :])
    idx = np.maximum.accumulate(idx, axis=1)
    return np.asarray(a[np.arange(a.shape[0])[:, None], idx], dtype=np.float64)


def panel_from_minutes(minutes: pd.DataFrame, root: str) -> Panel:
    """Dense panel from ``ustalpha.ta.bars.minute_bars`` output (one contract per session).

    Bars closing after 15:00 New York or before 18:00 of the previous evening are ignored. Session
    rows dated on a weekend are dropped (reconciliation R2): "the previous session" always means
    the previous weekday session.
    """
    sd = minutes["session_date"].to_numpy(dtype=object)
    weekday = np.array([d.weekday() < 5 for d in sd], dtype=bool)
    non_weekday = tuple(sorted({date.fromisoformat(str(d)) for d in sd[~weekday]}))
    minutes = minutes.loc[weekday]
    codes, uniques = pd.factorize(minutes["session_date"].to_numpy(dtype=object), sort=True)
    sessions = tuple(date.fromisoformat(str(d)) for d in uniques)
    n_s = len(sessions)
    ny = pd.DatetimeIndex(minutes.index).tz_convert(tabars.NY).tz_localize(None).as_unit("ns")
    sess_dt = pd.DatetimeIndex(pd.to_datetime(pd.Index([str(d) for d in sessions]))).as_unit("ns")
    base = sess_dt.asi8[codes] - 6 * 3600 * 1_000_000_000
    off = (ny.asi8 - base) // 60_000_000_000
    keep = (off >= 1) & (off <= OFF_1500)
    c, o = codes[keep], off[keep]
    close = np.full((n_s, NCOL), np.nan)
    high = np.full((n_s, NCOL), np.nan)
    low = np.full((n_s, NCOL), np.nan)
    vol = np.zeros((n_s, NCOL))
    has = np.zeros((n_s, NCOL), dtype=bool)
    close[c, o] = minutes["close"].to_numpy(dtype=float)[keep]
    high[c, o] = minutes["high"].to_numpy(dtype=float)[keep]
    low[c, o] = minutes["low"].to_numpy(dtype=float)[keep]
    vol[c, o] = minutes["volume"].to_numpy(dtype=float)[keep]
    has[c, o] = True
    contract = np.zeros(n_s, dtype=np.int64)
    contract[codes] = minutes["instrument_id"].to_numpy(dtype=np.int64)
    return Panel(
        root=root,
        sessions=sessions,
        contract=contract,
        close=ffill_rows(close),
        high=high,
        low=low,
        volume=vol,
        has_bar=has,
        non_weekday=non_weekday,
    )


def load_front(root: str, data_dir: Path) -> dict[date, int]:
    """Session -> front instrument_id from ``rolls.parquet`` (front by volume)."""
    r = pd.read_parquet(data_dir / "rolls.parquet")
    rr = r.loc[(r["root"] == root) & r["front_id"].notna()]
    return dict(
        zip(
            pd.to_datetime(rr["session_date"]).dt.date, rr["front_id"].astype(np.int64), strict=True
        )
    )


def load_panel(root: str, data_dir: Path = DATA_DIR) -> Panel:
    """One root's panel from the extract (development sessions only, enforced)."""
    raw = pd.read_parquet(
        data_dir / "bars_1m" / f"root={root}" / "part.parquet", columns=list(tabars.RAW_COLS)
    )
    sd = pd.to_datetime(raw["session_date"]).dt.date
    if sd.max() > DEV_END:
        msg = f"{root}: a session after {DEV_END} in the extract"
        raise ValueError(msg)
    raw = raw.assign(session_date=sd)
    mins = tabars.minute_bars(tabars.front_only(raw, load_front(root, data_dir)))
    return panel_from_minutes(mins, root)


def _offset(hhmm: str) -> int:
    hh, mm = hhmm.strip().split(":")
    return int(hh) * 60 + int(mm) + 360


def _ampm_offset(text: str) -> int:
    """Offset of a time written as ``01:00 PM`` (12-hour clock, New York)."""
    hhmm, ampm = text.strip().split()
    hh, mm = (int(v) for v in hhmm.split(":"))
    hh = hh % 12 + (12 if ampm.upper() == "PM" else 0)
    return _offset(f"{hh:02d}:{mm:02d}")


def calendars_from_frames(
    bls: pd.DataFrame, auctions: pd.DataFrame, fomc: pd.DataFrame, ops: pd.DataFrame
) -> Calendars:
    """Event offsets by session date from the four calendar files (rows after 2018 ignored)."""

    def collect(dates: Sequence[str], offs: Sequence[int]) -> dict[date, tuple[int, ...]]:
        out: dict[date, set[int]] = {}
        for d, o in zip(dates, offs, strict=True):
            dd = date.fromisoformat(str(d)[:10])
            if dd <= DEV_END:
                out.setdefault(dd, set()).add(int(o))
        return {k: tuple(sorted(v)) for k, v in out.items()}

    ev: dict[str, dict[date, tuple[int, ...]]] = {}
    ev["bls"] = collect(list(bls["date"]), [_offset(x) for x in bls["time_et"]])
    # Reconciliation R4 (lead's decision, step 2): each event's actual scheduled time from the
    # calendar; coupon auctions = Note/Bond rows that are not floating-rate notes (TIPS kept).
    cpn = auctions.loc[
        auctions["security_type"].isin(["Note", "Bond"]) & (auctions["floating_rate"] != "Yes")
    ]
    ev["auction"] = collect(
        list(cpn["auction_date"]), [_ampm_offset(x) for x in cpn["closing_time_comp"]]
    )
    sch = fomc.loc[fomc["scheduled"].astype(int) == 1]
    ev["fomc"] = collect(list(sch["date"]), [_offset(x) for x in sch["statement_et"]])
    tsy = ops.loc[~ops["operationType"].astype(str).str.contains("Agency")]
    ev["fedop"] = collect(list(tsy["operationDate"]), [_offset(x) for x in tsy["closeTime"]])
    ten = auctions.loc[
        (auctions["security_term"] == "10-Year")
        & (auctions["reopening"] == "No")
        & (auctions["inflation_index_security"] == "No")
    ]
    weeks: set[tuple[int, int]] = set()
    for d in ten["auction_date"]:
        dd = date.fromisoformat(str(d)[:10])
        if dd.month in {2, 5, 8, 11} and dd <= DEV_END:
            iso = dd.isocalendar()
            weeks.add((iso.year, iso.week))
    return Calendars(events=ev, refunding_weeks=frozenset(weeks))


def load_calendars(data_dir: Path = DATA_DIR) -> Calendars:
    """The four event calendars of the extract."""
    cal = data_dir / "calendars"
    return calendars_from_frames(
        pd.read_csv(cal / "us_bls_0830.csv", dtype=str),
        pd.read_csv(cal / "coupon_auctions_to_2018.csv", dtype=str),
        pd.read_csv(cal / "fomc_events.csv", dtype=str),
        pd.read_csv(cal / "fed_tsy_ops.csv", dtype=str, comment="#"),
    )


# ---------------------------------------------------------------------------------------------
# Inputs: computation
# ---------------------------------------------------------------------------------------------


def _ret(a: FloatArray, b: FloatArray, root: str) -> FloatArray:
    with np.errstate(divide="ignore", invalid="ignore"):
        if root in DURATION:
            return np.asarray((a / b - 1.0) * 1e4 / DURATION[root], dtype=np.float64)
        return np.asarray(np.log(a / b) * 1e4, dtype=np.float64)


def prev_close_1500(p: Panel) -> FloatArray:
    """Previous session's 15:00 price, NaN when the front contract differs (roll) or none."""
    prev = np.full(len(p.sessions), np.nan)
    if len(p.sessions) > 1:
        same = p.contract[1:] == p.contract[:-1]
        prev[1:] = np.where(same, p.close[:-1, OFF_1500], np.nan)
    return prev


def price_inputs(p: Panel, windows: Sequence[str]) -> dict[str, FloatArray]:
    """``ret_{root}_{w}`` on the grid, (S, 72), for one root's own sessions."""
    now = p.close[:, GRID]
    out: dict[str, FloatArray] = {}
    for w in windows:
        match w:
            case "s0820":
                ref = np.broadcast_to(p.close[:, [OFF_0820]], now.shape)
            case "sprev15":
                ref = np.broadcast_to(prev_close_1500(p)[:, None], now.shape)
            case _:
                ref = p.close[:, GRID - LAG_MIN[w]]
        out[f"ret_{p.root}_{w}"] = _ret(now, np.asarray(ref, dtype=np.float64), p.root)
    return out


def session_reasons(p: Panel) -> npt.NDArray[np.str_]:
    """Drop reason per session: ``roll``, ``half_day``, ``coverage`` or ``kept``.

    roll: the front contract differs from the previous session's. half_day: no bar closing at or
    after 14:55 (and at or before 15:00). coverage: fewer than 90% of the 400 minutes closing in
    (08:20, 15:00] have a bar.
    """
    n = len(p.sessions)
    rolled = np.zeros(n, dtype=bool)
    rolled[1:] = p.contract[1:] != p.contract[:-1]
    half = ~p.has_bar[:, OFF_1455 : OFF_1500 + 1].any(axis=1)
    cov = p.has_bar[:, OFF_0820 + 1 : OFF_1500 + 1].sum(axis=1) < COVERAGE * (OFF_1500 - OFF_0820)
    reason = np.full(n, "kept", dtype="<U8")
    reason[cov] = "coverage"
    reason[half] = "half_day"
    reason[rolled] = "roll"
    return reason


def _align(p: Panel, dates: Sequence[date]) -> IntArray:
    pos = {d: i for i, d in enumerate(p.sessions)}
    return np.array([pos.get(d, -1) for d in dates], dtype=np.int64)


def _take(a: FloatArray, pos: IntArray) -> FloatArray:
    out = np.full((len(pos), *a.shape[1:]), np.nan)
    ok = pos >= 0
    out[ok] = a[pos[ok]]
    return out


def _window_sum(x: FloatArray, width: int) -> FloatArray:
    """Sum of x over offsets (g - width, g] for every grid offset g."""
    cs = np.concatenate([np.zeros((x.shape[0], 1)), np.cumsum(x, axis=1)], axis=1)
    return np.asarray(cs[:, GRID + 1] - cs[:, GRID + 1 - width], dtype=np.float64)


def _trailing_rel(raw: FloatArray, n_prev: int) -> FloatArray:
    """Raw / median of the same grid column over the previous ``n_prev`` rows (sessions)."""
    out = np.full(raw.shape, np.nan)
    for i in range(n_prev, raw.shape[0]):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(raw[i - n_prev : i], axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[i] = np.where(med > 0, raw[i] / med, np.nan)
    return out


def _rolling_betas(y: FloatArray, x1: FloatArray, x2: FloatArray, n_prev: int) -> FloatArray:
    """OLS (with intercept) of y on x1, x2 over the grid rows of the previous ``n_prev`` sessions.

    Returns (K, 2) slopes; NaN for the first ``n_prev`` sessions or a singular design.
    """
    k = y.shape[0]
    ok = np.isfinite(y) & np.isfinite(x1) & np.isfinite(x2)
    one = ok.astype(float)
    a = np.where(ok, x1, 0.0)
    b = np.where(ok, x2, 0.0)
    v = np.where(ok, y, 0.0)
    cols = [one, a, b]
    xtx = np.zeros((k, 3, 3))
    xty = np.zeros((k, 3))
    for i, ci in enumerate(cols):
        xty[:, i] = (ci * v).sum(axis=1)
        for j, cj in enumerate(cols):
            xtx[:, i, j] = (ci * cj).sum(axis=1)
    cx = np.concatenate([np.zeros((1, 3, 3)), np.cumsum(xtx, axis=0)])
    cy = np.concatenate([np.zeros((1, 3)), np.cumsum(xty, axis=0)])
    out = np.full((k, 2), np.nan)
    for i in range(n_prev, k):
        m = cx[i] - cx[i - n_prev]
        r = cy[i] - cy[i - n_prev]
        if m[0, 0] < 10 or abs(np.linalg.det(m)) < 1e-12:
            continue
        out[i] = np.linalg.solve(m, r)[1:]
    return out


def _clip01(x: FloatArray) -> FloatArray:
    return np.asarray(np.clip(x, 0.0, 1.0), dtype=np.float64)


def _range_pos(price: FloatArray, lo: FloatArray, hi: FloatArray) -> FloatArray:
    # Reconciliation R7: a zero-width range has no position (missing, then the in-session fill).
    with np.errstate(divide="ignore", invalid="ignore"):
        pos = np.where(hi > lo, (price - lo) / (hi - lo), np.nan)
    return _clip01(np.where(np.isfinite(price) & np.isfinite(lo) & np.isfinite(hi), pos, np.nan))


def _event_inputs(
    dates: Sequence[date], cal: Calendars, horizons: Sequence[int]
) -> tuple[dict[str, FloatArray], dict[int, FloatArray]]:
    """to_E / since_E (capped at 480) and evt_in_h per horizon, (K, 72) each."""
    k = len(dates)
    out = {f"{p}_{e}": np.full((k, NGRID), float(CAP)) for e in EVENTS for p in ("to", "since")}
    flag = {h: np.zeros((k, NGRID)) for h in horizons}
    g = GRID.astype(float)
    for i, d in enumerate(dates):
        all_ev: list[int] = []
        for e in EVENTS:
            offs = cal.events[e].get(d, ())
            if not offs:
                continue
            all_ev.extend(offs)
            ev = np.asarray(offs, dtype=float)[:, None]
            # Reconciliation R3: an event at t itself is 0 minutes away both ways.
            to = np.where(ev >= g, ev - g, np.inf).min(axis=0)
            since = np.where(ev <= g, g - ev, np.inf).min(axis=0)
            out[f"to_{e}"][i] = np.minimum(to, CAP)
            out[f"since_{e}"][i] = np.minimum(since, CAP)
        if all_ev:
            ev = np.asarray(all_ev, dtype=float)[:, None]
            for h in horizons:
                # Reconciliation R5: README "inside the next h minutes" = (t, t + h].
                flag[h][i] = ((ev > g) & (ev <= g + h)).any(axis=0).astype(float)
    return out, flag


def days_to_month_end(dates: Sequence[date], all_sessions: Sequence[date]) -> FloatArray:
    """Number of the root's sessions after each date in the same calendar month."""
    ym = np.array([d.year * 12 + d.month for d in all_sessions])
    order = np.array([d.toordinal() for d in all_sessions])
    return np.array(
        [float(((ym == d.year * 12 + d.month) & (order > d.toordinal())).sum()) for d in dates]
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Base:
    """Every input before forward-fill and standardisation, on kept sessions x grid."""

    own: str
    dates: tuple[date, ...]  # kept sessions
    reasons: dict[date, str]  # every own-root session -> drop reason or "kept"
    inputs: dict[str, FloatArray]  # horizon-free inputs, (K, 72)
    target: dict[int, FloatArray]  # (K, 72) yield bp, fill g+1, exit g+1+h
    target_late: dict[int, FloatArray]  # (K, 72) one bar later: fill g+2, exit g+2+h
    prev_target: dict[int, FloatArray]
    evt_in_h: dict[int, FloatArray]
    daily_ret: FloatArray  # (K,) own 15:00-to-15:00 return, yield bp
    contract: IntArray  # (K,) own front instrument_id of each kept session
    all_sessions: tuple[date, ...]  # every own-root session (kept or not)


def build_base(  # noqa: PLR0915
    panels: Mapping[str, Panel],
    cal: Calendars,
    *,
    own: str = OWN,
    beta_sessions: int = BETA_SESSIONS,
    rel_sessions: int = REL_SESSIONS,
    horizons: Sequence[int] = HORIZONS,
) -> Base:
    """Compute every registered input for the kept sessions of ``own`` (causal by construction)."""
    p = panels[own]
    reason = session_reasons(p)
    kidx = np.flatnonzero(reason == "kept")
    dates = tuple(p.sessions[i] for i in kidx)
    k = len(dates)
    inputs: dict[str, FloatArray] = {}
    # Block A and B: returns of every root on its own front contract.
    for r in (*RATES, *CROSS):
        windows = WINDOWS_A if r in RATES else WINDOWS_B
        names = [f"ret_{r}_{w}" for w in windows]
        if r not in panels:
            inputs |= {n: np.full((k, NGRID), np.nan) for n in names}
            continue
        q = panels[r]
        pos = kidx if r == own else _align(q, dates)
        inputs |= {n: _take(v, pos) for n, v in price_inputs(q, windows).items()}
    # Curve residual of ZN on ZF and ZB, betas over the previous kept sessions' grid. The ZF/ZB
    # replication keeps this ZN residual (reconciliation step 2: the pipeline is frozen).
    r0, n1, n2 = RESID_ROOTS
    beta = _rolling_betas(
        inputs[f"ret_{r0}_5m"], inputs[f"ret_{n1}_5m"], inputs[f"ret_{n2}_5m"], beta_sessions
    )
    for w, name in zip(("15m", "60m"), resid_names(), strict=True):
        inputs[name] = (
            inputs[f"ret_{r0}_{w}"]
            - beta[:, [0]] * inputs[f"ret_{n1}_{w}"]
            - beta[:, [1]] * inputs[f"ret_{n2}_{w}"]
        )
    # Block C: own state.
    close = p.close[kidx]
    dur = DURATION[own]
    with np.errstate(divide="ignore", invalid="ignore"):
        r1 = np.zeros_like(close)
        r1[:, 1:] = (close[:, 1:] / close[:, :-1] - 1.0) * 1e4 / dur
    r1 = np.where(np.isfinite(r1), r1, 0.0)
    rv_raw = np.sqrt(_window_sum(r1 * r1, 30))
    vol_raw = _window_sum(p.volume[kidx], 30)
    inputs["rv30_rel"] = _trailing_rel(rv_raw, rel_sessions)
    inputs["vol30_rel"] = _trailing_rel(vol_raw, rel_sessions)
    hi_raw, lo_raw = p.high[kidx], p.low[kidx]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        on_hi = np.nanmax(hi_raw[:, 1 : OFF_0820 + 1], axis=1)
        on_lo = np.nanmin(lo_raw[:, 1 : OFF_0820 + 1], axis=1)
    day_hi = np.fmax.accumulate(hi_raw[:, OFF_0820 + 1 : GRID[-1] + 1], axis=1)
    day_lo = np.fmin.accumulate(lo_raw[:, OFF_0820 + 1 : GRID[-1] + 1], axis=1)
    now = close[:, GRID]
    inputs["pos_on_range"] = _range_pos(now, on_lo[:, None], on_hi[:, None])
    inputs["pos_day_range"] = _range_pos(
        now, day_lo[:, GRID - OFF_0820 - 1], day_hi[:, GRID - OFF_0820 - 1]
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        on_bp = (on_hi / on_lo - 1.0) * 1e4 / dur
    inputs["on_range_bp"] = np.broadcast_to(on_bp[:, None], (k, NGRID)).copy()
    # Block D: clock and events.
    inputs["min_since_0820"] = np.broadcast_to((GRID - OFF_0820).astype(float), (k, NGRID)).copy()
    ev, flag = _event_inputs(dates, cal, horizons)
    inputs |= ev
    per_session = {
        "dow": np.array([float(d.weekday()) for d in dates]),
        "days_to_me": days_to_month_end(dates, p.sessions),
        "refund_wk": np.array(
            [
                float((d.isocalendar().year, d.isocalendar().week) in cal.refunding_weeks)
                for d in dates
            ]
        ),
    }
    for n, v in per_session.items():
        inputs[n] = np.broadcast_to(v[:, None], (k, NGRID)).copy()
    # Block E and targets.
    # Reconciliation R1: the sum of the session's 5-minute returns (yield bp) over the intervals
    # ending 08:25, 08:30, ..., t (it starts at 08:20).
    ends = np.arange(OFF_0820 + 5, GRID[-1] + 1, 5, dtype=np.int64)
    r5 = _ret(close[:, ends], close[:, ends - 5], own)
    cum = np.where(np.isfinite(r5).cumsum(axis=1) > 0, np.nancumsum(r5, axis=1), np.nan)
    inputs["sum_ret5_session"] = cum[:, 1:]
    target: dict[int, FloatArray] = {}
    late: dict[int, FloatArray] = {}
    prev: dict[int, FloatArray] = {}
    for h in horizons:
        target[h] = _ret(close[:, GRID + 1 + h], close[:, GRID + 1], own)
        late[h] = _ret(close[:, np.minimum(GRID + 2 + h, OFF_1500)], close[:, GRID + 2], own)
        lag = math.ceil((h + 1) / 5)  # previous decision whose exit (t' + 1 + h) is <= t
        pv = np.full((k, NGRID), np.nan)
        pv[:, lag:] = target[h][:, :-lag]
        prev[h] = pv
    daily = _ret(p.close[kidx, OFF_1500], prev_close_1500(p)[kidx], own)
    return Base(
        own=own,
        dates=dates,
        reasons=dict(zip(p.sessions, reason.tolist(), strict=True))
        | dict.fromkeys(p.non_weekday, "non_weekday"),
        inputs=inputs,
        target=target,
        target_late=late,
        prev_target=prev,
        evt_in_h=flag,
        daily_ret=daily,
        contract=p.contract[kidx],
        all_sessions=p.sessions,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Matrix:
    """Row-major decision matrix for one horizon (rows sorted by session, then time)."""

    names: tuple[str, ...]
    raw: FloatArray  # (n, p) before forward-fill
    x: FloatArray  # (n, p) after forward-fill inside the session (before standardisation)
    y: FloatArray  # (n,)
    y_late: FloatArray  # (n,) entry one bar later
    sess: IntArray  # (n,) index into dates
    dates: tuple[date, ...]
    year: IntArray  # (n,)
    offset: IntArray  # (n,)
    daily_ret: FloatArray  # (K,)


def matrix_for(base: Base, h: int) -> Matrix:
    """Assemble the canonical input matrix for horizon h."""
    names = input_names()
    cols: list[FloatArray] = []
    filled: list[FloatArray] = []
    for n in names:
        match n:
            case "prev_target_h":
                a = base.prev_target[h]
            case "evt_in_h":
                a = base.evt_in_h[h]
            case _:
                a = base.inputs[n]
        cols.append(a.reshape(-1))
        filled.append(ffill_rows(a).reshape(-1))
    k = len(base.dates)
    years = np.array([d.year for d in base.dates], dtype=np.int64)
    return Matrix(
        names=tuple(names),
        raw=np.column_stack(cols),
        x=np.column_stack(filled),
        y=base.target[h].reshape(-1),
        y_late=base.target_late[h].reshape(-1),
        sess=np.repeat(np.arange(k, dtype=np.int64), NGRID),
        dates=base.dates,
        year=np.repeat(years, NGRID),
        offset=np.tile(GRID, k),
        daily_ret=base.daily_ret,
    )


# ---------------------------------------------------------------------------------------------
# Block F (secondary): ZN option positioning from the previous session
# ---------------------------------------------------------------------------------------------

F_NAMES: Final = ("f_oi_cp_atm1", "f_gamma_oi")
F_BAND_PTS: Final = 1.0
OI_COLS: Final = ("trade_date", "family", "series", "expiry_at", "underlying_id", "strike_px",
                  "side", "open_interest", "available_at", "future_settle_px")  # fmt: skip
IV_COLS: Final = ("trade_date", "series", "atm_iv_ann", "available_at")


def load_options(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """ZN-family option open interest and per-expiry ATM IV from the extract (to 2018-12-31).

    ``oi_expiries.parquet`` (the contract calendar) is not read: nothing here needs it.
    """
    base = data_dir / "options"

    def read(sub: str, cols: Sequence[str]) -> pd.DataFrame:
        parts = sorted((base / sub).glob("year=*/part.parquet"))
        if not parts:
            msg = f"no option files under {base / sub}"
            raise FileNotFoundError(msg)
        df = pd.concat([pd.read_parquet(p, columns=list(cols)) for p in parts], ignore_index=True)
        td = pd.to_datetime(df["trade_date"].astype(str)).dt.date
        if td.max() > DEV_END:
            msg = f"{sub}: a trade date after {DEV_END} in the extract"
            raise ValueError(msg)
        return df.assign(trade_date=td)

    oi = read("oi", OI_COLS)
    oi = oi.loc[oi["family"] == "ZN"].drop(columns="family")
    iv = read("iv_expiries", IV_COLS)
    return pd.DataFrame(oi.reset_index(drop=True)), iv


def decision_cutoff(d: date) -> pd.Timestamp:
    """08:20 New York on the session date, in UTC: Block F uses only what is published by then."""
    return (
        (pd.Timestamp(d) + pd.Timedelta(hours=8, minutes=20))
        .tz_localize(tabars.NY)
        .tz_convert("UTC")
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Pub:
    """Publication time of each trade date (the last row's ``available_at``)."""

    dates: tuple[date, ...]
    ordinal: IntArray
    ns: IntArray

    @classmethod
    def of(cls, table: pd.DataFrame) -> Self:
        pub = table.groupby("trade_date")["available_at"].max().sort_index()
        ds = tuple(pub.index)
        utc = pd.DatetimeIndex(pd.to_datetime(pub, utc=True)).tz_localize(None).as_unit("ns")
        return cls(
            dates=ds,
            ordinal=np.array([d.toordinal() for d in ds], dtype=np.int64),
            ns=np.asarray(utc.asi8, dtype=np.int64),
        )

    def latest(self, d: date, cut: pd.Timestamp) -> date | None:
        """Latest trade date before ``d`` whose rows were all published by ``cut``."""
        cut_ns = cut.tz_convert("UTC").tz_localize(None).as_unit("ns").value
        ok = np.flatnonzero((self.ordinal < d.toordinal()) & (self.ns <= cut_ns))
        return None if not len(ok) else self.dates[int(ok[-1])]


def black76_gamma(f: FloatArray, k: FloatArray, sigma: FloatArray, tau: FloatArray) -> FloatArray:
    """Black-76 gamma (per point of the futures price; zero rate)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        sd = sigma * np.sqrt(tau)
        d1 = (np.log(f / k) + 0.5 * sd * sd) / sd
        g = np.exp(-0.5 * d1 * d1) / math.sqrt(2.0 * math.pi) / (f * sd)
    return np.asarray(np.where(np.isfinite(g), g, 0.0), dtype=np.float64)


def block_f_inputs(  # noqa: PLR0915
    dates: Sequence[date],
    front_ids: IntArray,
    all_sessions: Sequence[date],
    oi: pd.DataFrame,
    iv: pd.DataFrame,
) -> tuple[dict[str, FloatArray], dict[str, Any]]:
    """Block F per kept session (constant over its grid), from previously published data only.

    For session S with cutoff c = 08:20 New York on S:
    - OI date T = the latest trade date before S whose open-interest rows were all published
      (``available_at``) by c. Options: ZN family, underlying = S's ZN front contract, not expired
      at c, open interest > 0; when no such option is live (between the front's last option
      expiry and the futures roll) the underlying with the most live OI (the next contract) is
      used. F_T = the underlying's settlement on T (``future_settle_px``).
    - ``f_oi_cp_atm1`` = call OI less put OI over strikes with |K - F_T| <= 1 point (contracts).
    - IV date = the latest trade date before S whose per-expiry IV rows were published by c (the IV
      file is stamped about noon of the next day, so this is usually the session before T).
      Each series takes its own ATM IV (``atm_iv_ann``); a series without one takes the median of
      that date's ATM IVs.
    - ``f_gamma_oi`` = sum over options of OI x Black-76 gamma(F_T, K, IV, time from c to
      expiry), unsigned (reconciliation F1; contracts of futures delta per point).
    Returns the two (K,) arrays and how stale the dates were.
    """
    sess_ord = np.array(sorted(d.toordinal() for d in all_sessions), dtype=np.int64)

    def between(a: date, b: date) -> float:
        """Sessions strictly between trade date a and session b (0 = a is the previous one)."""
        return float(((sess_ord > a.toordinal()) & (sess_ord < b.toordinal())).sum())

    iv = iv.loc[np.isfinite(iv["atm_iv_ann"].to_numpy(dtype=float))]
    oi_pub, iv_pub = _Pub.of(oi), _Pub.of(iv)
    fallback = 0
    oi_by: dict[date, pd.DataFrame] = dict(tuple(oi.groupby("trade_date")))  # type: ignore[arg-type]
    iv_by: dict[date, pd.DataFrame] = dict(tuple(iv.groupby("trade_date")))  # type: ignore[arg-type]
    cp = np.full(len(dates), np.nan)
    gx = np.full(len(dates), np.nan)
    oi_lag: list[float] = []
    iv_lag: list[float] = []
    for i, d in enumerate(dates):
        c = decision_cutoff(d)
        t_oi = oi_pub.latest(d, c)
        t_iv = iv_pub.latest(d, c)
        if t_oi is None:
            continue
        oi_lag.append(between(t_oi, d))
        if t_iv is not None:
            iv_lag.append(between(t_iv, d))
        live = oi_by[t_oi]
        live = live.loc[
            (live["expiry_at"] > c) & (live["open_interest"] > 0) & live["future_settle_px"].notna()
        ]
        if live.empty:
            continue
        und = live["underlying_id"].to_numpy(dtype=np.int64)
        on_front = und == int(front_ids[i])
        if on_front.any():
            r = live.loc[on_front]
        else:  # no live option on the front (between its last expiry and the roll)
            biggest = live.groupby("underlying_id")["open_interest"].sum().idxmax()
            r = live.loc[live["underlying_id"] == biggest]
            fallback += 1
        fut = float(r["future_settle_px"].median())
        k = r["strike_px"].to_numpy(dtype=float)
        q = r["open_interest"].to_numpy(dtype=float)
        sign = np.where(r["side"].to_numpy() == "C", 1.0, -1.0)
        near = np.abs(k - fut) <= F_BAND_PTS + 1e-9
        cp[i] = float((sign * q)[near].sum())
        if t_iv is None:
            continue
        ivd = iv_by[t_iv]
        sig_map = dict(zip(ivd["series"], ivd["atm_iv_ann"].astype(float), strict=True))
        sig = r["series"].map(sig_map).to_numpy(dtype=float)
        sig = np.where(np.isfinite(sig), sig, float(ivd["atm_iv_ann"].median()))
        tau = (r["expiry_at"] - c).dt.total_seconds().to_numpy(dtype=float) / (365.25 * 86400)
        g = black76_gamma(np.full(len(k), fut), k, sig, tau)
        gx[i] = float((q * g).sum())
    lag_oi = np.asarray(oi_lag)
    lag_iv = np.asarray(iv_lag)
    info: dict[str, Any] = {
        "sessions": len(dates),
        "sessions_using_next_contract_options": fallback,
        "share_missing_oi_cp": float(np.isnan(cp).mean()),
        "share_missing_gamma": float(np.isnan(gx).mean()),
        "oi_date_is_previous_session_share": float((lag_oi == 0).mean()) if len(lag_oi) else None,
        "oi_date_sessions_skipped_max": float(lag_oi.max()) if len(lag_oi) else None,
        "iv_date_is_previous_session_share": float((lag_iv == 0).mean()) if len(lag_iv) else None,
        "iv_date_two_sessions_back_share": float((lag_iv == 1).mean()) if len(lag_iv) else None,
        "iv_date_sessions_skipped_max": float(lag_iv.max()) if len(lag_iv) else None,
    }
    return {F_NAMES[0]: cp, F_NAMES[1]: gx}, info


def add_inputs(m: Matrix, extra: Mapping[str, FloatArray]) -> Matrix:
    """The matrix with per-session inputs (K,) appended as columns (constant over the grid)."""
    cols = [np.asarray(v, dtype=np.float64)[m.sess] for v in extra.values()]
    return replace(
        m,
        names=(*m.names, *extra),
        raw=np.column_stack([m.raw, *cols]),
        x=np.column_stack([m.x, *cols]),
    )


# ---------------------------------------------------------------------------------------------
# Standardisation, models, walk-forward
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Standardiser:
    """Winsorise at the training 1st/99th percentile, z-score with the training mean and sd."""

    lo: FloatArray
    hi: FloatArray
    mean: FloatArray
    sd: FloatArray

    @classmethod
    def fit(cls, x: FloatArray) -> Self:
        """Fit on training rows only (NaN ignored)."""
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            lo = np.nanpercentile(x, 1.0, axis=0)
            hi = np.nanpercentile(x, 99.0, axis=0)
            xc = np.clip(x, lo, hi)
            mean = np.nanmean(xc, axis=0)
            sd = np.nanstd(xc, axis=0)
        return cls(lo=lo, hi=hi, mean=mean, sd=sd)

    def transform(self, x: FloatArray) -> npt.NDArray[np.float32]:
        """Standardised float32 matrix; missing (and zero-variance inputs) become 0."""
        ok = np.isfinite(self.sd) & (self.sd > 0)
        sd = np.where(ok, self.sd, 1.0)
        with np.errstate(invalid="ignore"):
            z = (np.clip(x, self.lo, self.hi) - self.mean) / sd
        z = np.where(ok[None, :] & np.isfinite(z), z, 0.0)
        return z.astype(np.float32)


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """One model and one hyperparameter value."""

    kind: Literal["M1", "M2"]
    value: int

    @property
    def label(self) -> str:
        """``M1_lambda=100`` or ``M2_iter=300``."""
        return f"M1_lambda={self.value}" if self.kind == "M1" else f"M2_iter={self.value}"


SPECS: Final = tuple(Spec(kind="M1", value=v) for v in LAMBDAS) + tuple(
    Spec(kind="M2", value=v) for v in ITERS
)


def make_model(spec: Spec, n_train: int, min_leaf: int = 2000) -> Any:
    """M1 ridge (penalty lambda x n) or M2 histogram gradient boosting (registered settings)."""
    if spec.kind == "M1":
        return Ridge(alpha=float(spec.value) * n_train, fit_intercept=True)
    return HistGradientBoostingRegressor(
        max_depth=3,
        learning_rate=0.05,
        l2_regularization=1.0,
        early_stopping=False,
        max_iter=spec.value,
        min_samples_leaf=min_leaf,
        random_state=SEED,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Fit:
    """One walk-forward fit: the predicted year's forecasts and the fitted objects."""

    year: int
    spec: Spec
    test_idx: IntArray
    pred: FloatArray
    threshold: float  # 90th percentile of |in-sample fitted forecast|
    n_train: int
    train_last: date
    std: Standardiser
    model: Any


type FitHook = Callable[[int, IntArray], None]


def fit_year(
    m: Matrix, spec: Spec, year: int, *, on_fit: FitHook | None = None, min_leaf: int = 2000
) -> Fit:
    """Fit on every session from 2010-06-07 to 31 December of ``year - 1``; predict ``year``."""
    sess_year = np.array([d.year for d in m.dates], dtype=np.int64)
    sess_ok = np.array([d >= DEV_START for d in m.dates])
    train = np.flatnonzero((m.year < year) & sess_ok[m.sess] & np.isfinite(m.y))
    test = np.flatnonzero(m.year == year)
    last = max(m.dates[i] for i in np.unique(m.sess[train]))
    if last >= date(year, 1, 1) or (sess_year[m.sess[train]] >= year).any():
        msg = f"training for {year} reaches {last}"
        raise AssertionError(msg)
    if on_fit is not None:
        on_fit(year, train)
    std = Standardiser.fit(m.x[train])
    xtr = std.transform(m.x[train]).astype(np.float64)
    model = make_model(spec, len(train), min_leaf)
    model.fit(xtr, m.y[train])
    fitted = np.asarray(model.predict(xtr), dtype=np.float64)
    pred = np.asarray(model.predict(std.transform(m.x[test]).astype(np.float64)), dtype=np.float64)
    thr = float(np.quantile(np.abs(fitted), TOP_QUANTILE))
    return Fit(
        year=year,
        spec=spec,
        test_idx=test,
        pred=pred,
        threshold=thr,
        n_train=len(train),
        train_last=last,
        std=std,
        model=model,
    )


def walk_forward(
    m: Matrix,
    spec: Spec,
    years: Sequence[int] = TUNE_YEARS,
    *,
    on_fit: FitHook | None = None,
    min_leaf: int = 2000,
) -> list[Fit]:
    """Annual expanding walk-forward (serial)."""
    return [fit_year(m, spec, y, on_fit=on_fit, min_leaf=min_leaf) for y in years]


def assemble(m: Matrix, fits: Sequence[Fit]) -> tuple[FloatArray, FloatArray]:
    """Full-length forecast and per-row threshold arrays (NaN outside the predicted years)."""
    f = np.full(len(m.y), np.nan)
    thr = np.full(len(m.y), np.nan)
    for ft in fits:
        f[ft.test_idx] = ft.pred
        thr[ft.test_idx] = ft.threshold
    return f, thr


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def spearman(f: FloatArray, y: FloatArray) -> float:
    """Spearman correlation over rows where both are finite (average ranks for ties)."""
    ok = np.isfinite(f) & np.isfinite(y)
    if ok.sum() < 3:
        return math.nan
    a = rankdata(f[ok])
    b = rankdata(y[ok])
    a = a - a.mean()
    b = b - b.mean()
    den = math.sqrt(float(a @ a) * float(b @ b))
    return float(a @ b) / den if den > 0 else math.nan


def block_picks(n_s: int, draws: int = DRAWS, block: int = BLOCK, seed: int = SEED) -> IntArray:
    """Session indices of every draw: non-circular overlapping moving blocks.

    Each draw takes ceil(S / w) block starts uniformly from 0..S-w (w = min(S, block)), the w
    consecutive sessions from each start, and keeps the first S (reconciliation step 2: the
    Codex scheme; all starts are drawn in one call, as in the Codex build).
    """
    w = min(n_s, block)
    rng = np.random.default_rng(seed)
    st = rng.integers(0, n_s - w + 1, size=(draws, math.ceil(n_s / w)))
    picks = (st[:, :, None] + np.arange(w)).reshape(draws, -1)[:, :n_s]
    return np.asarray(picks, dtype=np.int64)


def ic_bootstrap(
    f: FloatArray,
    y: FloatArray,
    sess: IntArray,
    *,
    draws: int = DRAWS,
    block: int = BLOCK,
    seed: int = SEED,
) -> dict[str, float]:
    """Spearman IC with a non-circular moving-block bootstrap of sessions (``block_picks``).

    Rows must be sorted by session. Each draw repeats the rows of the picked sessions and
    recomputes the Spearman IC (ranks recomputed in the draw, average ranks for ties).
    """
    ok = np.isfinite(f) & np.isfinite(y)
    f, y, sess = f[ok], y[ok], sess[ok]
    ic = spearman(f, y)
    uniq, start, count = np.unique(sess, return_index=True, return_counts=True)
    n_s = len(uniq)
    picks = block_picks(n_s, draws, block, seed)
    vals = np.empty(draws)
    for b in range(draws):
        pick = picks[b]
        cnt = count[pick]
        first = start[pick]
        tot = int(cnt.sum())
        shift = np.repeat(first - np.concatenate([[0], np.cumsum(cnt)[:-1]]), cnt)
        rows = np.arange(tot) + shift
        vals[b] = spearman(f[rows], y[rows])
    se = float(np.std(vals, ddof=1))
    return {
        "ic": ic,
        "se": se,
        "t": ic / se if se > 0 else math.nan,
        "n": int(ok.sum()),
        "sessions": n_s,
    }


def ic_diff_bootstrap(
    f1: FloatArray, f0: FloatArray, y: FloatArray, sess: IntArray, *, draws: int = DRAWS,
    block: int = BLOCK, seed: int = SEED,
) -> dict[str, float]:  # fmt: skip
    """IC(f1) - IC(f0) on the same rows, with the same session-block draws as ``ic_bootstrap``."""
    ok = np.isfinite(f1) & np.isfinite(f0) & np.isfinite(y)
    f1, f0, y, sess = f1[ok], f0[ok], y[ok], sess[ok]
    diff = spearman(f1, y) - spearman(f0, y)
    uniq, start, count = np.unique(sess, return_index=True, return_counts=True)
    n_s = len(uniq)
    picks = block_picks(n_s, draws, block, seed)
    vals = np.empty(draws)
    for b in range(draws):
        pick = picks[b]
        cnt = count[pick]
        shift = np.repeat(start[pick] - np.concatenate([[0], np.cumsum(cnt)[:-1]]), cnt)
        rows = np.arange(int(cnt.sum())) + shift
        vals[b] = spearman(f1[rows], y[rows]) - spearman(f0[rows], y[rows])
    se = float(np.std(vals, ddof=1))
    return {"diff": diff, "se": se, "t": diff / se if se > 0 else math.nan}


def run_trades(
    f: FloatArray, y: FloatArray, sess: IntArray, offset: IntArray, thr: FloatArray, *, h: int
) -> pd.DataFrame:
    """Trade sign(f) for h minutes where |f| >= thr, at most one open position.

    A decision at offset g fills at g + 1 and exits at g + 1 + h; a decision while a position is
    open (g < exit offset of the open trade) is skipped, and so is a decision whose exit falls
    after the 14:55 flat time (the 14:25 decision at h = 30). Rows sorted by session and time.
    """
    rows: list[tuple[int, int, int, float]] = []
    cur = -1
    busy_until = -1
    for i in range(len(f)):
        s = int(sess[i])
        if s != cur:
            cur, busy_until = s, -1
        g = int(offset[i])
        if g < busy_until or g + 1 + h > OFF_1455:
            continue
        fi, ti = f[i], thr[i]
        if not (np.isfinite(fi) and np.isfinite(ti) and np.isfinite(y[i])) or fi == 0:
            continue
        if abs(fi) >= ti:
            side = 1 if fi > 0 else -1
            rows.append((i, s, side, side * float(y[i])))
            busy_until = g + 1 + h
    return pd.DataFrame(rows, columns=["row", "sess", "side", "gross_bp"])


def _corr(a: FloatArray, b: FloatArray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3 or a[ok].std() == 0 or b[ok].std() == 0:
        return math.nan
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def year_demeaned_ic(f: FloatArray, y: FloatArray, year: IntArray) -> float:
    """Diagnostic (never decides): pooled Spearman IC after removing each year's mean forecast."""
    fd = f.copy()
    for yy in np.unique(year):
        sel = year == yy
        fd[sel] = f[sel] - np.nanmean(f[sel])
    return spearman(fd, y)


def money(
    trades: pd.DataFrame,
    m: Matrix,
    window_sess: IntArray,
    rt: float,
    y_late: FloatArray | None = None,
) -> dict[str, Any]:
    """Money statistics of a trade list over the sessions of a window (no-trade days count 0).

    Per-trade results are reported only as multiples of the round trip ``rt``.
    """
    n_days = len(window_sess)
    gross = trades["gross_bp"].to_numpy(dtype=float)
    net = gross - rt
    daily = pd.Series(0.0, index=window_sess)
    if len(trades):
        daily = daily.add(
            pd.Series(net, index=trades["sess"].to_numpy()).groupby(level=0).sum(), fill_value=0.0
        )
    dn = np.asarray(daily.to_numpy(dtype=float), dtype=np.float64)
    nt = len(gross)
    worst = int(np.argmin(dn)) if n_days else -1
    out: dict[str, Any] = {
        "trades": nt,
        "days": n_days,
        "trades_per_day": nt / n_days if n_days else math.nan,
        "gross_per_trade_rt": float(gross.mean() / rt) if nt else math.nan,
        "net_per_trade_rt": float(net.mean() / rt) if nt else math.nan,
        "gross_trade_nw_t": tst.nw_t(gross, NW_LAG) if nt > 2 else math.nan,
        "hit_rate_net": float((net > 0).mean()) if nt else math.nan,
        "hit_rate_gross": float((gross > 0).mean()) if nt else math.nan,
        "long_share": float((trades["side"] > 0).mean()) if nt else math.nan,
        "daily_net_mean_bp": float(dn.mean()),
        "daily_net_usd_at_3k": float(dn.mean()) * USD_PER_BP,
        "daily_net_nw_t": tst.nw_t(dn, NW_LAG),
        "daily_net_sd_bp": float(dn.std(ddof=1)) if n_days > 1 else math.nan,
        "turnover_dv01_usd_per_day": 2.0 * USD_PER_BP * nt / n_days if n_days else math.nan,
        "worst_day": {
            "date": m.dates[int(window_sess[worst])].isoformat() if worst >= 0 else None,
            "net_bp": float(daily.min()) if n_days else math.nan,
        },
        "corr_daily_pnl_own_daily_return": _corr(dn, m.daily_ret[window_sess]),
    }
    if nt:
        hour = (m.offset[trades["row"].to_numpy()] - 360) // 60
        by_h = pd.DataFrame({"hour": hour, "gross": gross, "net": net}).groupby("hour")
        out["by_hour"] = [
            {
                "hour_ny": int(str(hh)),
                "trades": len(g),
                "gross_per_trade_rt": float(g["gross"].mean() / rt),
                "net_sum_bp": float(g["net"].sum()),
            }
            for hh, g in by_h
        ]
        yr = m.year[trades["row"].to_numpy()]
        out["by_year"] = []
        for y in sorted(set(yr.tolist())):
            ds = np.array([m.dates[s].year == y for s in window_sess])
            sel = yr == y
            out["by_year"].append(
                {
                    "year": int(y),
                    "trades": int(sel.sum()),
                    "net_per_trade_rt": float(net[sel].mean() / rt),
                    "daily_net_mean_bp": float(dn[ds].mean()),
                    "daily_net_nw_t": tst.nw_t(dn[ds], NW_LAG),
                }
            )
        best = float(dn.max())
        tot = float(dn.sum())
        q99 = np.quantile(net, 0.99)
        out["concentration"] = {
            "best_day_share_of_total_net": best / tot if tot != 0 else math.nan,
            "net_per_trade_rt_without_best_1pct": float(net[net < q99].mean() / rt),
        }
        if y_late is not None:
            gl = trades["side"].to_numpy() * y_late[trades["row"].to_numpy()]
            out["one_bar_later"] = {
                "gross_per_trade_rt": float(np.nanmean(gl) / rt),
                "net_per_trade_rt": float((np.nanmean(gl) - rt) / rt),
            }
    return out


def decile_table(f: FloatArray, y: FloatArray) -> list[dict[str, float]]:
    """Realised mean target (yield bp) by forecast decile (pooled)."""
    ok = np.isfinite(f) & np.isfinite(y)
    q = pd.qcut(rankdata(f[ok]), 10, labels=False)
    df = pd.DataFrame({"d": q, "y": y[ok], "f": f[ok]}).groupby("d")
    return [
        {
            "decile": int(str(d)) + 1,
            "n": len(g),
            "forecast_mean_bp": float(g["f"].mean()),
            "realised_mean_bp": float(g["y"].mean()),
            "realised_t": float(g["y"].mean() / (g["y"].std(ddof=1) / math.sqrt(len(g)))),
        }
        for d, g in df
    ]


def decision_utc_ns(m: Matrix, idx: IntArray) -> npt.NDArray[np.int64]:
    """UTC nanoseconds of the decision time t of each row (offset minutes from 18:00 NY)."""
    d = pd.to_datetime([m.dates[s] for s in m.sess[idx]])
    local = d - pd.Timedelta(hours=6) + pd.to_timedelta(m.offset[idx], unit="min")
    utc = pd.DatetimeIndex(local).tz_localize(tabars.NY).tz_convert("UTC").as_unit("ns")
    return np.asarray(utc.asi8, dtype="<i8")


def matrix_hash(z: npt.NDArray[np.float32], utc_ns: npt.NDArray[np.int64]) -> dict[str, str]:
    """SHA-256 of a predicted year's standardised matrix, in the Codex build's format.

    ``float32_sha256``: little-endian float32, row-major, negative zero made positive;
    ``round6_sha256``: the same values as little-endian float64 rounded to 6 decimals;
    ``utc_ns_sha256``: little-endian int64 UTC nanoseconds of the rows' decision times. Columns
    in ``input_names`` order, rows by session then time (UTC order).
    """
    x = np.array(z, dtype="<f4", order="C", copy=True)
    x[x == 0.0] = 0.0
    r = np.round(x.astype("<f8"), decimals=6)
    r[r == 0.0] = 0.0
    return {
        "float32_sha256": hashlib.sha256(x.tobytes()).hexdigest(),
        "round6_sha256": hashlib.sha256(r.tobytes()).hexdigest(),
        "utc_ns_sha256": hashlib.sha256(np.ascontiguousarray(utc_ns, dtype="<i8")).hexdigest(),
    }


# ---------------------------------------------------------------------------------------------
# Parallel jobs
# ---------------------------------------------------------------------------------------------

_W: dict[str, Any] = {}


def _init_worker(mats: dict[str, Matrix], threads: int) -> None:
    _W["mats"] = mats
    _W["limits"] = threadpool_limits(limits=threads)


def _job_fit(key: str, spec: Spec, year: int) -> tuple[str, Spec, Fit]:
    return key, spec, fit_year(_W["mats"][key], spec, year)


def _job_boot(
    tag: str, f: FloatArray, y: FloatArray, sess: IntArray
) -> tuple[str, dict[str, float]]:
    with threadpool_limits(limits=1):
        return tag, ic_bootstrap(f, y, sess)


def _job_panel(root: str) -> Panel:
    return load_panel(root)


def _job_boot_diff(
    tag: str, f1: FloatArray, f0: FloatArray, y: FloatArray, sess: IntArray
) -> tuple[str, dict[str, float]]:
    with threadpool_limits(limits=1):
        return tag, ic_diff_bootstrap(f1, f0, y, sess)


def run_block_f(
    mats_f: dict[str, Matrix],
    *,
    base_forecast: Mapping[int, FloatArray],
    chosen: Mapping[int, Spec],
    rt: float,
    workers: int,
    threads: int = 3,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Block F secondary: the chosen spec refitted with F appended, beside the A-E result."""
    fits: dict[str, list[Fit]] = {}
    with ProcessPoolExecutor(
        max_workers=max(1, workers // threads),
        initializer=_init_worker,
        initargs=(mats_f, threads),
    ) as ex:
        futs = [ex.submit(_job_fit, f"ZNF_{h}", chosen[h], y) for h in HORIZONS for y in TUNE_YEARS]
        for fu in futs:
            key, _, ft = fu.result()
            fits.setdefault(key, []).append(ft)
    jobs: list[tuple[str, FloatArray, FloatArray, IntArray]] = []
    diffs: list[tuple[str, FloatArray, FloatArray, FloatArray, IntArray]] = []
    fcs: dict[int, tuple[FloatArray, FloatArray]] = {}
    for h in HORIZONS:
        m = mats_f[f"ZNF_{h}"]
        f, thr = assemble(m, sorted(fits[f"ZNF_{h}"], key=lambda ft: ft.year))
        fcs[h] = (f, thr)
        for y in (*TUNE_YEARS, 0):
            sel = np.isin(m.year, TUNE_YEARS) if y == 0 else m.year == y
            tag = f"{h}|{y or 'pooled'}"
            jobs.append((tag, f[sel], m.y[sel], m.sess[sel]))
            diffs.append((tag, f[sel], base_forecast[h][sel], m.y[sel], m.sess[sel]))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        boots = dict(ex.map(_job_boot, *zip(*jobs, strict=True)))
        dboots = dict(ex.map(_job_boot_diff, *zip(*diffs, strict=True)))
    out: dict[str, Any] = {}
    trials: list[dict[str, Any]] = []
    for h in HORIZONS:
        m = mats_f[f"ZNF_{h}"]
        f, thr = fcs[h]
        fl = sorted(fits[f"ZNF_{h}"], key=lambda ft: ft.year)
        window = np.flatnonzero(np.isin(np.array([d.year for d in m.dates]), TUNE_YEARS))
        sec_thr = np.where(np.isfinite(thr), SECONDARY_K * rt, np.nan)
        prim = money(run_trades(f, m.y, m.sess, m.offset, thr, h=h), m, window, rt, m.y_late)
        sec = money(run_trades(f, m.y, m.sess, m.offset, sec_thr, h=h), m, window, rt, m.y_late)
        ic = {str(y): boots[f"{h}|{y}"] for y in (*TUNE_YEARS, "pooled")}
        imp = permutation_importance(m, fl, f)
        out[str(h)] = {
            "label": chosen[h].label + "+F",
            "ic": ic,
            "ic_minus_a_to_e": {str(y): dboots[f"{h}|{y}"] for y in (*TUNE_YEARS, "pooled")},
            "primary_rule": prim,
            "secondary_rule_k3": sec,
            "permutation_importance_f": [d for d in imp if d["input"] in F_NAMES],
            "permutation_importance_top15": imp[:15],
            "f_rank_in_importance": {
                str(d["input"]): i + 1 for i, d in enumerate(imp) if d["input"] in F_NAMES
            },
            "inputs": len(m.names),
        }
        trials.append({
            "study": "INTRA-1", "agent": "claude", "run_id": RUN_ID, "role": "block_f_secondary",
            "root": "ZN", "horizon_min": h, "model": chosen[h].kind, "hyper": chosen[h].value,
            "label": chosen[h].label + "+F", "window": "tuning 2016-2018 walk-forward OOS (seen)",
            "metric": "oos_ic_spearman", "ic_pooled": ic["pooled"]["ic"],
            "ic_t": ic["pooled"]["t"], "ic_by_year": {str(y): ic[str(y)]["ic"] for y in TUNE_YEARS},
            "gross_per_trade_rt": prim["gross_per_trade_rt"],
            "net_per_trade_rt": prim["net_per_trade_rt"], "trades_per_day": prim["trades_per_day"],
            "daily_net_nw_t": prim["daily_net_nw_t"], "chosen": None,
        })  # fmt: skip
    return out, trials


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def summarise_matrix(m: Matrix, h: int, root: str) -> pd.DataFrame:
    """n, mean, sd and missing shares of every raw input per year."""
    rows: list[dict[str, Any]] = []
    for y in sorted(set(m.year.tolist())):
        sel = m.year == y
        raw = m.raw[sel]
        filled = m.x[sel]
        for j, n in enumerate(m.names):
            v = raw[:, j]
            ok = np.isfinite(v)
            rows.append(
                {
                    "root": root,
                    "horizon": h,
                    "input": n,
                    "year": int(y),
                    "n": int(ok.sum()),
                    "mean": float(v[ok].mean()) if ok.any() else math.nan,
                    "sd": float(v[ok].std(ddof=1)) if ok.sum() > 1 else math.nan,
                    "share_missing": float(1.0 - ok.mean()),
                    "share_missing_after_ffill": float(1.0 - np.isfinite(filled[:, j]).mean()),
                }
            )
    return pd.DataFrame(rows)


def grid_counts(base: Base) -> pd.DataFrame:
    """Sessions kept and dropped by reason, and decisions, per year."""
    df = pd.DataFrame({"date": list(base.reasons), "reason": list(base.reasons.values())})
    df = df.assign(year=[d.year for d in df["date"]])
    t = df.pivot_table(index="year", columns="reason", values="date", aggfunc="count", fill_value=0)
    reasons = ("non_weekday", "roll", "half_day", "coverage")
    for c in (*reasons, "kept"):
        if c not in t.columns:
            t[c] = 0
    t = t.loc[:, [*reasons, "kept"]]
    t.insert(0, "sessions_total", t.sum(axis=1))
    t = t.rename(columns={c: f"dropped_{c}" for c in reasons})
    t = t.rename(columns={"kept": "sessions_kept"})
    t["decisions"] = t["sessions_kept"] * NGRID
    t.insert(0, "root", base.own)
    return t.reset_index()


CODEX_DIR: Final = OUT.parent / "codex"


def compare_with_codex(codex_dir: Path = CODEX_DIR) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """Per-input and per-year comparison with the Codex build's summaries (if present).

    Per input (both horizons, every year): max over years of |sd diff| / Codex sd, max |mean
    diff| / Codex sd, and the range of the difference in non-missing counts. Grid: sessions kept
    per root and year. Writes ``codex_comparison.csv``; returns (inputs, grid) or None.
    """
    p_ms, p_gc = codex_dir / "matrix_summary.csv", codex_dir / "grid_counts.csv"
    if not (p_ms.exists() and p_gc.exists()):
        return None
    key = ["horizon", "input", "year"]
    mine = pd.read_csv(OUT / "matrix_summary.csv")
    cx = pd.read_csv(p_ms).replace(
        {"input": {"zn_call_minus_put_oi_near": "f_oi_cp_atm1", "zn_oi_gamma_near": "f_gamma_oi"}}
    )
    m = mine.merge(cx, on=key, suffixes=("_claude", "_codex"), how="inner")
    sd_c = m["sd_codex"].abs()
    m = m.assign(
        sd_rel=(m["sd_claude"] - m["sd_codex"]).abs() / sd_c,
        mean_rel=(m["mean_claude"] - m["mean_codex"]).abs() / sd_c,
        n_diff=m["n_claude"] - m["n_codex"],
    )
    out = (
        m.groupby("input", sort=False)
        .agg(
            sd_rel_max=("sd_rel", "max"),
            mean_rel_max=("mean_rel", "max"),
            n_diff_min=("n_diff", "min"),
            n_diff_max=("n_diff", "max"),
        )
        .reset_index()
    )
    only = sorted(set(mine["input"]) ^ set(cx["input"]))
    out = pd.concat(
        [out, pd.DataFrame({"input": only, "note": "in one build only"})], ignore_index=True
    )
    out.to_csv(OUT / "codex_comparison.csv", index=False, float_format="%.6g")
    gm = pd.read_csv(OUT / "grid_counts.csv")[["root", "year", "sessions_kept"]]
    gx = pd.read_csv(p_gc)
    gx = gx.loc[gx["horizon"] == gx["horizon"].min(), ["root", "year", "sessions_kept"]]
    grid = gm.merge(gx, on=["root", "year"], suffixes=("_claude", "_codex"), how="outer")
    return out, grid


def codex_report(cmp: tuple[pd.DataFrame, pd.DataFrame] | None) -> list[str]:
    """REPORT.md section: agreed readings and the per-input comparison after the change."""
    lines = ["", "## Reconciliation with Codex", "", RECONCILIATION]
    if cmp is None:
        return [*lines, "Codex summaries not found; no comparison.", ""]
    inp, grid = cmp
    both = inp.loc[inp["sd_rel_max"].notna()]
    big = both.loc[(both["sd_rel_max"] > 0.01) | (both["mean_rel_max"] > 0.01)]
    big = big.sort_values("sd_rel_max", ascending=False)
    gd = grid.loc[grid["sessions_kept_claude"] != grid["sessions_kept_codex"]]
    lines += [
        "### Comparison after the change (raw inputs, `codex_comparison.csv`)",
        "",
        "Against the Codex summaries present when this report was written (Codex's step-1 build "
        "until Codex reruns with step 2): inputs still listed are those where Codex has not yet "
        "adopted a reading (R6, R8, F2, F4, F5, and the R4 actual clocks).",
        "",
        f"Sessions kept per root and year: {len(grid) - len(gd)} of {len(grid)} root-years "
        "identical" + ("." if gd.empty else f"; differ: {gd.to_dict('records')}."),
        "",
        f"Of {len(both)} common inputs, {len(big)} differ by more than 1% of Codex's sd in sd or "
        "mean in some year (both horizons, 2010-2018); "
        f"{int(((both['n_diff_min'] == 0) & (both['n_diff_max'] == 0)).sum())} have identical "
        "non-missing counts in every year.",
        "",
        "| input | max sd diff / sd | max mean diff / sd | n diff (min, max) |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| `{r['input']}` | {_fmt(float(r['sd_rel_max']), 4)} | "
        f"{_fmt(float(r['mean_rel_max']), 4)} | {int(r['n_diff_min'])}, {int(r['n_diff_max'])} |"
        for r in big.to_dict("records")
    ]
    only = inp.loc[inp["sd_rel_max"].isna(), "input"].tolist()
    if only:
        lines += ["", "In one build only: " + ", ".join(f"`{x}`" for x in only) + "."]
    return [*lines, ""]


def _clean(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    if isinstance(x, float | np.floating):
        v = float(x)
        return None if not math.isfinite(v) else round(v, 6)
    if isinstance(x, np.integer):
        return int(x)
    return x


def permutation_importance(
    m: Matrix, fits: Sequence[Fit], f_base: FloatArray, repeats: int = 3
) -> list[dict[str, float | str]]:
    """Drop of the pooled tuning-window IC when one input is permuted inside each predicted year."""
    base_ic = spearman(f_base, m.y)
    zs = {ft.year: ft.std.transform(m.x[ft.test_idx]).astype(np.float64) for ft in fits}
    out: list[dict[str, float | str]] = []
    for j, n in enumerate(m.names):
        drops = []
        for r in range(repeats):
            rng = np.random.default_rng(SEED + 1000 * r + j)
            f = np.full(len(m.y), np.nan)
            for ft in fits:
                z = zs[ft.year].copy()
                z[:, j] = rng.permutation(z[:, j])
                f[ft.test_idx] = ft.model.predict(z)
            drops.append(base_ic - spearman(f, m.y))
        out.append({"input": n, "ic_drop": float(np.mean(drops))})
    out.sort(key=lambda d: -float(d["ic_drop"]))
    return out


def main(workers: int, codex_dir: Path = CODEX_DIR) -> None:  # noqa: PLR0915
    """Build the matrices, run every walk-forward fit, choose, and write the outputs."""
    t0 = datetime.now(UTC)
    costs = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = {r: costs[r].round_trip_bp(DV01_K) for r in ("ZN", "ZF", "ZB")}
    with ProcessPoolExecutor(max_workers=min(workers, 5)) as ex:
        panels = dict(zip((*RATES, *CROSS), ex.map(_job_panel, (*RATES, *CROSS)), strict=True))
    cal = load_calendars()
    bases = {r: build_base(panels, cal, own=r) for r in ("ZN", "ZF", "ZB")}
    del panels
    mats = {f"{r}_{h}": matrix_for(bases[r], h) for r in bases for h in HORIZONS}
    pd.concat([grid_counts(bases[r]) for r in bases]).to_csv(OUT / "grid_counts.csv", index=False)
    oi, iv = load_options()
    zn = bases["ZN"]
    f_inputs, f_info = block_f_inputs(zn.dates, zn.contract, zn.all_sessions, oi, iv)
    del oi, iv
    mats_f = {f"ZNF_{h}": add_inputs(mats[f"ZN_{h}"], f_inputs) for h in HORIZONS}
    summary = [summarise_matrix(mats[f"ZN_{h}"], h, "ZN") for h in HORIZONS]
    for h in HORIZONS:
        fsum = summarise_matrix(mats_f[f"ZNF_{h}"], h, "ZN")
        summary.append(fsum.loc[fsum["input"].isin(F_NAMES)])
    pd.concat(summary).to_csv(OUT / "matrix_summary.csv", index=False, float_format="%.6g")
    print(f"matrices built ({(datetime.now(UTC) - t0).seconds}s)", flush=True)

    # Walk-forward fits for every spec and horizon (ZN).
    fits: dict[tuple[str, str], list[Fit]] = {}
    threads = 3
    with ProcessPoolExecutor(
        max_workers=max(1, workers // threads),
        initializer=_init_worker,
        initargs=({k: v for k, v in mats.items() if k.startswith("ZN")}, threads),
    ) as ex:
        futs = [
            ex.submit(_job_fit, f"ZN_{h}", s, y)
            for h in HORIZONS
            for s in SPECS
            for y in TUNE_YEARS
        ]
        for fu in futs:
            key, spec, ft = fu.result()
            fits.setdefault((key, spec.label), []).append(ft)
    print(f"fits done ({(datetime.now(UTC) - t0).seconds}s)", flush=True)

    # IC with block bootstrap for every spec, horizon, year and pooled.
    boot_jobs: list[tuple[str, FloatArray, FloatArray, IntArray]] = []
    fc: dict[tuple[str, str], tuple[FloatArray, FloatArray]] = {}
    for (key, lab), fl in fits.items():
        m = mats[key]
        f, thr = assemble(m, fl)
        fc[key, lab] = (f, thr)
        for y in (*TUNE_YEARS, 0):
            sel = np.isin(m.year, TUNE_YEARS) if y == 0 else m.year == y
            boot_jobs.append((f"{key}|{lab}|{y or 'pooled'}", f[sel], m.y[sel], m.sess[sel]))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        boots = dict(ex.map(_job_boot, *zip(*boot_jobs, strict=True)))
    print(f"bootstraps done ({(datetime.now(UTC) - t0).seconds}s)", flush=True)

    results: dict[str, Any] = {
        "study": "INTRA-1",
        "agent": "claude",
        "run_id": RUN_ID,
        "run_utc": t0.isoformat(timespec="seconds"),
        "sample": "development extract data/studies/intra1, sessions 2010-06-07..2018-12-31",
        "seen_note": SEEN_NOTE,
        "cost": "desk-v1 at USD 3k DV01 per order; shown only as multiples of the round trip (rt)",
        "ic": {},
        "money_all_specs": {},
        "choice": {},
        "chosen": {},
        "ic_diag_year_demeaned": {},
        "feature_order": input_names(),
        "matrix_hash": {},
        "replication": {},
    }
    trials: list[dict[str, Any]] = []
    for h in HORIZONS:
        key = f"ZN_{h}"
        m = mats[key]
        window = np.flatnonzero(np.isin(np.array([d.year for d in m.dates]), TUNE_YEARS))
        tab: dict[str, Any] = {}
        for s in SPECS:
            tab[s.label] = {str(y): boots[f"{key}|{s.label}|{y}"] for y in (*TUNE_YEARS, "pooled")}
            f, thr = fc[key, s.label]
            sel_t = np.isin(m.year, TUNE_YEARS)
            results["ic_diag_year_demeaned"].setdefault(str(h), {})[s.label] = year_demeaned_ic(
                f[sel_t], m.y[sel_t], m.year[sel_t]
            )
            mon = money(run_trades(f, m.y, m.sess, m.offset, thr, h=h), m, window, rt["ZN"])
            results["money_all_specs"].setdefault(str(h), {})[s.label] = {
                k: mon[k]
                for k in (
                    "trades_per_day",
                    "gross_per_trade_rt",
                    "net_per_trade_rt",
                    "daily_net_mean_bp",
                    "daily_net_nw_t",
                )
            }
            trials.append(
                {
                    "study": "INTRA-1",
                    "agent": "claude",
                    "run_id": RUN_ID,
                    "role": "primary",
                    "root": "ZN",
                    "horizon_min": h,
                    "model": s.kind,
                    "hyper": s.value,
                    "label": s.label,
                    "window": "tuning 2016-2018 walk-forward OOS (seen)",
                    "metric": "oos_ic_spearman",
                    "ic_pooled": tab[s.label]["pooled"]["ic"],
                    "ic_t": tab[s.label]["pooled"]["t"],
                    "ic_by_year": {str(y): tab[s.label][str(y)]["ic"] for y in TUNE_YEARS},
                    "gross_per_trade_rt": mon["gross_per_trade_rt"],
                    "net_per_trade_rt": mon["net_per_trade_rt"],
                    "trades_per_day": mon["trades_per_day"],
                    "daily_net_nw_t": mon["daily_net_nw_t"],
                    "chosen": False,
                }
            )
        results["ic"][str(h)] = tab
        best = max(SPECS, key=lambda s: tab[s.label]["pooled"]["ic"])
        results["choice"][str(h)] = {
            "label": best.label,
            "rule": "highest pooled 2016-2018 walk-forward OOS Spearman IC among M1 x 5 "
            "penalties and M2 x 3 iteration counts, per horizon (README section 2)",
        }
        for tr in trials:
            if tr["horizon_min"] == h and tr["label"] == best.label:
                tr["chosen"] = True
        # Matrix hashes (standardised, per predicted year; the standardiser is model-free).
        results["matrix_hash"][str(h)] = {
            str(ft.year): matrix_hash(
                ft.std.transform(m.x[ft.test_idx]), decision_utc_ns(m, ft.test_idx)
            )
            for ft in fits[key, best.label]
        }
        f, thr = fc[key, best.label]
        sel = np.isin(m.year, TUNE_YEARS)
        trades = run_trades(f, m.y, m.sess, m.offset, thr, h=h)
        sec_thr = np.where(np.isfinite(thr), SECONDARY_K * rt["ZN"], np.nan)
        trades2 = run_trades(f, m.y, m.sess, m.offset, sec_thr, h=h)
        results["chosen"][str(h)] = {
            "label": best.label,
            "ic": tab[best.label],
            "thresholds_by_year_bp": {str(ft.year): ft.threshold for ft in fits[key, best.label]},
            "forecast_sd_oos_bp": float(np.nanstd(f[sel])),
            "primary_rule": money(trades, m, window, rt["ZN"], m.y_late),
            "secondary_rule_k3": money(trades2, m, window, rt["ZN"], m.y_late),
            "deciles": decile_table(f[sel], m.y[sel]),
            "permutation_importance_top15": permutation_importance(m, fits[key, best.label], f)[
                :15
            ],
            "train_sizes": {str(ft.year): ft.n_train for ft in fits[key, best.label]},
            "train_last_session": {
                str(ft.year): ft.train_last.isoformat() for ft in fits[key, best.label]
            },
        }
        print(f"h={h} chosen {best.label} ({(datetime.now(UTC) - t0).seconds}s)", flush=True)

    # Replication on ZF and ZB: same frozen pipeline (own root replaced), chosen spec per horizon.
    rep_keys = [(r, h) for r in ("ZF", "ZB") for h in HORIZONS]
    rep_fits: dict[str, list[Fit]] = {}
    with ProcessPoolExecutor(
        max_workers=max(1, workers // threads),
        initializer=_init_worker,
        initargs=({f"{r}_{h}": mats[f"{r}_{h}"] for r, h in rep_keys}, threads),
    ) as ex:
        label_to_spec = {s.label: s for s in SPECS}
        futs = [
            ex.submit(_job_fit, f"{r}_{h}", label_to_spec[results["choice"][str(h)]["label"]], y)
            for r, h in rep_keys
            for y in TUNE_YEARS
        ]
        for fu in futs:
            key, _, ft = fu.result()
            rep_fits.setdefault(key, []).append(ft)
    rep_boot: list[tuple[str, FloatArray, FloatArray, IntArray]] = []
    for key, fl in rep_fits.items():
        m = mats[key]
        f, _ = assemble(m, fl)
        for y in (*TUNE_YEARS, 0):
            sel = np.isin(m.year, TUNE_YEARS) if y == 0 else m.year == y
            rep_boot.append((f"{key}|{y or 'pooled'}", f[sel], m.y[sel], m.sess[sel]))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        rboots = dict(ex.map(_job_boot, *zip(*rep_boot, strict=True)))
    for r, h in rep_keys:
        key = f"{r}_{h}"
        m = mats[key]
        fl = sorted(rep_fits[key], key=lambda ft: ft.year)
        f, thr = assemble(m, fl)
        window = np.flatnonzero(np.isin(np.array([d.year for d in m.dates]), TUNE_YEARS))
        mon = money(run_trades(f, m.y, m.sess, m.offset, thr, h=h), m, window, rt[r])
        ic = {str(y): rboots[f"{key}|{y}"] for y in (*TUNE_YEARS, "pooled")}
        results["replication"].setdefault(r, {})[str(h)] = {
            "label": results["choice"][str(h)]["label"],
            "ic": ic,
            "primary_rule": {
                k: mon[k]
                for k in (
                    "trades_per_day",
                    "gross_per_trade_rt",
                    "net_per_trade_rt",
                    "daily_net_mean_bp",
                    "daily_net_nw_t",
                    "hit_rate_net",
                )
            },
        }
        trials.append(
            {
                "study": "INTRA-1",
                "agent": "claude",
                "run_id": RUN_ID,
                "role": "replication",
                "root": r,
                "horizon_min": h,
                "model": fl[0].spec.kind,
                "hyper": fl[0].spec.value,
                "label": fl[0].spec.label,
                "window": "tuning 2016-2018 walk-forward OOS (seen)",
                "metric": "oos_ic_spearman",
                "ic_pooled": ic["pooled"]["ic"],
                "ic_t": ic["pooled"]["t"],
                "ic_by_year": {str(y): ic[str(y)]["ic"] for y in TUNE_YEARS},
                "gross_per_trade_rt": mon["gross_per_trade_rt"],
                "net_per_trade_rt": mon["net_per_trade_rt"],
                "trades_per_day": mon["trades_per_day"],
                "daily_net_nw_t": mon["daily_net_nw_t"],
                "chosen": None,
            }
        )
    # Block F (secondary, never decides): the chosen spec per horizon refitted with F appended.
    spec_of = {s.label: s for s in SPECS}
    chosen = {h: spec_of[results["choice"][str(h)]["label"]] for h in HORIZONS}
    base_f = {h: fc[f"ZN_{h}", chosen[h].label][0] for h in HORIZONS}
    results["block_f"], f_trials = run_block_f(
        mats_f, base_forecast=base_f, chosen=chosen, rt=rt["ZN"], workers=workers
    )
    results["block_f"]["inputs_info"] = f_info
    trials += f_trials
    print(f"block F done ({(datetime.now(UTC) - t0).seconds}s)", flush=True)
    results["elapsed_s"] = (datetime.now(UTC) - t0).seconds
    (OUT / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(_clean(t)) + "\n" for t in trials))
    write_report(codex_dir)
    print(f"done ({results['elapsed_s']}s)", flush=True)


# ---------------------------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------------------------

READINGS: Final = """\
Choices the README and brief leave open, fixed before the tuning result was read:

1. **Clock.** Bars are placed at their close; offsets count minutes from 18:00 New York of the
   previous calendar day. Prices are forward-filled inside a session and contract only.
2. **Fill and exit.** Fill at the close of the minute ending t+1, exit at the close of the minute
   ending t+1+h (README section 1). The 14:25 decision at h = 30 would exit at 14:56, after the
   registered 14:55 flat time: it stays on the forecast grid (IC, hashes) but is never traded
   (reconciliation step 2).
3. **Dropped sessions** (in this order): `non_weekday` = a session row dated Saturday or Sunday
   (one in the extract; removed before anything else, so it is never a "previous session");
   `roll` = ZN front differs from the previous session's;
   `half_day` = no ZN bar closing in [14:55, 15:00]; `coverage` = fewer than 360 of the 400
   minutes closing in (08:20, 15:00] have a bar. Counts in `grid_counts.csv`.
4. **Other roots** are read on their own front contract (by volume) for the same session date; a
   session the root lacks gives missing inputs. `sprev15` is missing when the root's front changed
   since the previous session (a return never spans two contracts).
5. **Curve residual betas:** OLS with an intercept of `ret_ZN_5m` on `ret_ZF_5m` and `ret_ZB_5m`
   over every grid row of the previous 60 kept sessions; missing for the first 60 kept sessions.
   The residual is `ret_ZN_w - bF ret_ZF_w - bB ret_ZB_w` (each in its own yield bp).
6. **rv30 / vol30:** rv30 = sqrt of the sum of squared one-minute ZN yield-bp returns over the 30
   minutes ending t; vol30 = ZN volume over the same minutes; each divided by its median at the
   same grid time over the previous 20 kept sessions (missing for the first 20).
7. **Ranges:** overnight = bar highs and lows closing in (18:00, 08:20]; the day's range = bars
   closing in (08:20, t]. Both positions are clipped to [0, 1] ("0-1" in the README); a
   zero-width range gives a missing position;
   `on_range_bp` = (high / low - 1) x 1e4 / 6.3.
8. **Events** (each event's actual scheduled time from the calendar files; the README's
   08:30 / 13:00 / 14:00 are read as labels, reconciliation step 2): BLS releases at `time_et`
   (08:30, every row of `us_bls_0830.csv`); coupon auctions = `security_type` Note or Bond, not
   floating-rate (TIPS kept), at `closing_time_comp` (13:00, some 11:30); FOMC statements with
   `scheduled = 1` at `statement_et` (14:00 from 2013, 14:15 and 12:30 before); Fed Treasury
   operations at their `closeTime`, agency-debt operations excluded. An event at t is 0 minutes
   away in both `since_E` and `to_E`;
   `evt_in_h` = any event in (t, t+h] ("next h minutes"; the brief's t+1+h gives the same flags
   because every event time is on the 5-minute grid).
9. **days_to_me** = ZN sessions after today in the same calendar month; **refund_wk** = the
   ISO week (Mon-Fri) of a February, May, August or November original 10-year note auction.
10. **prev_target_h** = the target of the latest grid decision t' with t'+1+h <= t (t' = t-20 at
    h = 15, t-35 at h = 30), same session. **sum_ret5_session** = the running sum of the
    5-minute ZN yield-bp returns over consecutive intervals from 08:20 to t (08:20-08:25 is the
    first), each with its sign ("signed" returns); missing until one interval has a price.
11. **Standardisation:** 1st/99th percentiles by numpy's linear interpolation on training rows,
    then mean and population sd of the clipped training values; an input with zero training sd
    is set to 0. Missing after the in-session forward fill becomes 0.
12. **Models:** sklearn `Ridge(alpha = lambda x n_train)` with an intercept, on the raw target
    (yield bp, not winsorised); `HistGradientBoostingRegressor` exactly as registered (squared
    error, other settings at sklearn defaults, random_state 20261207).
13. **Choice:** per horizon, the spec with the highest pooled 2016-2018 IC (README: "one model
    per horizon").
14. **IC bootstrap:** non-circular overlapping moving blocks of 5 consecutive scored sessions:
    ceil(S/5) starts per draw, uniform on 0..S-5, all 2000 x ceil(S/5) starts drawn in one call
    with seed 20261207 (the Codex scheme, reconciliation step 2), truncated to S sessions; the
    same draws for every spec; ranks recomputed in each draw (average ranks for ties); t = IC /
    bootstrap sd (ddof 1).
15. **Trade rule:** a decision at t is skipped while a position is open (t < its exit minute
    t'+1+h) and when its exit t+1+h is after 14:55; the threshold is the 90th percentile of
    |fitted| on the training rows of the fit that made the forecast. Net = gross - one round trip
    (two orders at USD 3k DV01).
16. **Matrix hash** (the Codex format): for each predicted year, the standardised A-E matrix of
    every grid row of the year (columns in `input_names` order, identical to Codex's
    `feature_order`; rows by session then time) as little-endian float32 row-major with
    negative zero made positive (`float32_sha256`), the same values as float64 rounded to 6
    decimals (`round6_sha256`), and the rows' decision times as int64 UTC nanoseconds
    (`utc_ns_sha256`).
17. **Replication (ZF, ZB):** the frozen pipeline with the traded root replaced: target, cost,
    dropped sessions, block C and block E use the replicated root; blocks A, B and D and the ZN
    curve residual (`resid_zn_*`, reconciliation step 2) are unchanged; model and hyperparameter
    frozen from ZN.

Block F (secondary; added 2026-12-07 when option data arrived in the extract, after the A-E
result had been read; it changes no choice):

18. **What is published when.** Session S may use only what was published by 08:20 New York on
    S. Open interest: the latest trade date T before S whose ZN-family rows all carry
    `available_at` <= that time (OI for T is stamped about 02:00 New York the next morning, so T
    is the previous session on almost every day). Per-expiry IV: the latest trade date before S
    whose `iv_expiries` rows with a finite `atm_iv_ann` all carry `available_at` <= that time
    (stamped about noon of the next day, so usually two sessions back). Both values are constant
    over the session's grid. `oi_expiries.parquet` and `iv_constant_maturity` are not read.
19. **Which options.** ZN family (OZN quarterly and serial; the weekly roots ZN1, ZN2, ZN4 and,
    from 2017, WY1-WY4), not expired at 08:20 on S, OI > 0, underlying = S's traded ZN front
    (matched by instrument id). Between the front's last option expiry and the futures roll no
    such option is live; then the underlying with the most live OI (the next contract) is used
    (count in the Block F section). The futures price F_T is that underlying's settlement on T
    (`future_settle_px` of the OI rows).
20. **`f_oi_cp_atm1`** = call OI less put OI over strikes with |K - F_T| <= 1 point (contracts,
    every expiry together, not scaled by total OI).
21. **`f_gamma_oi`** = sum over the same options of OI x Black-76 gamma per point of the
    futures (unsigned; reconciliation F1), with F_T, the strike, that series' ATM IV
    (`atm_iv_ann`; the date's median ATM IV when the series has none) and the time from 08:20 on
    S to `expiry_at` (zero rate).
"""

RECONCILIATION: Final = """\
Codex's independent build (`../codex/`) was read after both round-1 builds were finished, to
explain each raw input whose per-year sd differed by more than 1%. The rule applied: the reading
that follows README section 1 and the brief literally; where both are silent, the simpler and
more causal one (marked "silent"). Step 1 below lists each cause; step 2 records the lead's
decisions (2026-12-07), which override step 1 where they differ. Readings 2, 3, 7, 8, 10, 14,
15, 16, 17 and 21 below are the agreed ones; the tuning above was rerun with them (A-E, then F).

### Step 2: the lead's decisions (applied; Codex gets the same list)

- **R4 event clocks: actual scheduled times** (overrides step 1). Each event at its time in the
  calendar files: FOMC `statement_et` (12:30 and 14:15 included), auctions at
  `closing_time_comp`; coupon auctions = `security_type` Note or Bond, floating-rate notes
  excluded, TIPS kept. The README's 13:00 / 14:00 are labels; the calendar is causal. Both
  sides change (Claude back to its first reading, now with the security-type filter).
- **F3:** two Block F inputs, as registered; Codex drops its third. **F1** unsigned stays; it was
  changed after the first F result was seen (Doubts); F is secondary and cannot decide.
- **R6, R8, F2, F4, F5:** Claude's readings; Codex adopts them.
- **IC bootstrap:** non-circular overlapping moving blocks of 5 sessions, drawn as in the Codex
  build (reading 14). Claude changes.
- **14:25 decision at h = 30:** never traded, because its exit (14:56) is after the registered
  14:55 flat time; it stays on the forecast grid for the IC and the hashes, as in the Codex build
  (reading 15). Claude changes.
- **ZF/ZB replication:** the frozen pipeline keeps the ZN curve residual (`resid_zn_*`); the
  target and the cost change. Claude changes. Block C (own state), block E and the session
  screen still use the replicated root in both builds (reading 17); "only the target and cost
  change" read literally would also keep C and E on ZN, which neither build does: flagged.
- **Hashes:** per predicted year in the Codex format (reading 16, section "Matrix hashes"), so
  the builds can be compared bitwise once Codex has adopted R6, R8 and the R4 clocks.

### Step 1: causes and first readings

- **R1** (`sum_ret5_session`). Cause: Claude summed the signs of the 5-minute returns from
  08:25; Codex summed the returns from 08:20. Agreed: the running sum of 5-minute ZN yield-bp
  returns, first interval 08:20-08:25 (README: "sum of signed 5m returns"; "signed" = the
  returns carry their sign). Changes: Claude.
- **R2** (`days_to_me`, every `sprev15`, `prev` session lookups). Cause: the extract carries one
  Sunday session row (2018); Claude kept it as a session and dropped it as a half day, so the
  previous session of the next Monday was the Sunday. Agreed: weekday sessions only; weekend
  rows are dropped before anything else (`non_weekday` in `grid_counts.csv`) (silent; simpler).
  Changes: Claude.
- **R3** (`to_bls`, `to_fedop`, `to_auction`, `to_fomc`). Cause: an event exactly at t: Claude's
  `to_E` counted only events after t (so `to_bls` was 480 at every 08:30 decision); Codex gives
  0. Agreed: an event at t is 0 minutes away in both `since_E` and `to_E` (silent; symmetric and
  causal: the event time is scheduled). Changes: Claude.
- **R4** (`since_fomc`, `to_fomc`, `since_auction`, `to_auction`, `evt_in_h`). Cause: Claude
  used each row's actual time (FOMC `statement_et`; auction `closing_time_comp`, FRNs excluded);
  Codex used the README's registered clocks. Step 1 reading: README literally (13:00 on every
  auction row, 14:00 FOMC). Superseded by step 2: actual times; both sides change.
- **R5** (`evt_in_h`). Cause: brief: event in (t, t+1+h]; README: "next h minutes". Agreed: (t,
  t+h] (the README wins over the brief); no event in the extract is off the 5-minute grid, so
  both give the same flags here. Changes: Claude.
- **R6** (`ret_ZT_*`, other `ret_*` by 1-2%, `resid_*`, `sprev15`, targets). Cause: Codex takes
  exact endpoint closes (a missing bar at t or t-k gives a missing return, then the input is
  forward-filled on the grid); Claude takes the last close at or before each endpoint within the
  session. Agreed: last close at or before the endpoint, inside the session and contract (the
  brief's "forward-fill within the session" applied to prices, the TA-SCAN convention the README
  cites); a ZT minute with no trade means no price change, not an unknown one. Changes: Codex.
- **R7** (`on_range_pos`, `day_range_pos`). Cause: zero-width range: Claude 0.5, Codex missing.
  Agreed: missing (silent; a position in an empty range is undefined). Changes: Claude.
- **R8** (`rv30_rel`, `vol30_rel`). Cause: Codex requires all 30 one-minute bars; Claude treats
  a minute with no bar as zero volume and zero return. Agreed: no bar = zero volume and
  unchanged price (silent; the simpler reading, and the one that matches R6). Changes: Codex.
- **R9** (sessions kept). Cause: different half-day tests (Claude: no ZN bar closing in [14:55,
  15:00]; Codex: last daytime close before 15:00 and no day bars). Agreed: either; kept sessions
  are identical in every root and year once R2 is applied. Changes: neither.
- **F1** (`f_gamma_oi`). Cause: Claude signed (calls +, puts -); Codex unsigned. Agreed:
  unsigned sum of OI x gamma (README: "OI-weighted gamma proxy"; a sign convention would have
  been stated). Changes: Claude.
- **F2** (`f_gamma_oi`). Cause: Codex uses only the prior session's IV published by 08:20, which
  is mostly not yet published (the IV file is stamped about noon of the next day), so gamma is
  often missing; Claude uses the latest IV published by 08:20. Agreed: the latest IV published
  by 08:20 on S (the coordinator's "previous session's values", respecting `available_at`;
  missing on most days is not the registered input). Changes: Codex.
- **F3** (Block F input count). Cause: Codex adds total OI within +/-1 point as a third input.
  Agreed: two inputs (OI calls less puts; gamma proxy), as registered and as the coordinator
  specified. Changes: Codex (flagged for the coordinator).
- **F4** (both F inputs, about 8% of sessions). Cause: Codex reads only options on the previous
  session's ZN front, so between that contract's last option expiry and the futures roll no
  option is live and the inputs are missing; Claude then uses the next contract's options
  (reading 19). Agreed: the traded front's options where any are live, else the next
  contract's (the coordinator: "the traded ZN front where possible"). Changes: Codex.
- **F5** (`f_gamma_oi` level; Codex's mean is about half of Claude's). Cause: the Black-76
  formula is the same, but Codex sums only the options whose own expiry has a timely IV row
  (the others drop out of the sum) and takes the time to expiry from the IV file as of T;
  Claude sums every option counted in `f_oi_cp_atm1`, with the date's median ATM IV for a
  series that has none, and the time from 08:20 on S. Agreed (silent): Claude's, so both F
  inputs cover the same options and a missing IV row does not shrink the proxy. Changes: Codex.
- Not inputs, settled in step 2: the bootstrap blocks, the 14:25 decision at h = 30 and the
  replication residual.
"""

DOUBTS: Final = """\
- **The choice is close to a coin flip.** Across the reconciliation the h = 15 choice went
  M2_iter=300 (round 1) -> M2_iter=1000 (step 1) -> M2_iter=300 (step 2). At h = 15
  M2_iter=300 (0.0200) leads M1_lambda=100 (0.0194), M1_lambda=10 (0.0191) and M2_iter=1000
  (0.0190) by a fraction of
  one bootstrap standard error (about 0.006); at h = 30 M2_iter=300 (0.0233) leads M2_iter=1000
  (0.0223) by under a fifth of one. Small reading changes move the choice; the holdout, not
  this ranking, is the test.
- **Pooled IC mixes year-level shifts.** The registered statistic ranks all 2016-2018 decisions
  together. With a heavy ridge penalty the forecast's spread inside a year is tiny next to the
  change of the fitted intercept from one yearly fit to the next, so the pooled IC of
  M1_lambda=1000 and 10000 falls below each of their single-year ICs. Ranked inside years (the
  year-demeaned column) M1_lambda=1000 (0.0206) would be chosen at h = 15 instead of
  M2_iter=300 (0.0200); at h = 30 M2_iter=300 stays first. The README rule is followed.
- **Money fails as the README expected.** IC is positive (t 3.3 at 15 minutes, 2.6 at 30) but
  the primary rule nets +0.07 rt per trade at 15 minutes (daily NW t 0.25) and +0.09 rt at 30
  (t 0.19); gross per trade is about 1.1 rt, so the edge is the size of the cost, not three
  times it. Entry one bar later turns both negative (-0.33 and -0.22 rt), and without the best 1%
  of trades both are negative. The secondary rule (|forecast| >= 3 rt) nets +1.68 rt at 15
  minutes (t 1.24) on only 0.35 trades a day and +0.33 rt (t 0.61) at 30.
- **What drives the forecast.** Permutation importance is spread thin (no input above 0.004 IC);
  the auction clock (`to_auction`, `since_auction`) ranks high at both horizons, which may be a
  time-of-day effect on auction days rather than information. The model is long 67-68% of the
  time and its daily P&L correlates 0.12-0.14 with ZN's own daily return: part of the P&L is a
  long-duration exposure, not timing.
- **Replication is mixed:** ZF reproduces (pooled IC 0.025 and 0.033, t near 4); ZB does not
  (0.007 and 0.008, t about 1, 2017 negative at both horizons).
- **Event clocks** follow the calendar's actual times (step 2); before 2013 FOMC statements
  were at 14:15 or 12:30, so `to_fomc` and `since_fomc` mean slightly different things across
  years. `to_bls` and `since_bls` are 0 at 08:30 on release days and the cap otherwise;
  `since_fomc` and `to_fomc` are at the cap on all but about 8 sessions a year.
- **Target outliers.** The target is not winsorised (the README does not say to); squared-error
  fits are pulled by release minutes. The worst days are 2016-02-05 (15 minutes) and 2016-09-02
  (30 minutes), both payroll days.
- Session selection uses the whole session's bar coverage (to 15:00), as registered: it is a
  sample filter that peeks at whether bars exist later that day, not at their values;
  `days_to_me` counts the month's remaining sessions from the extract's session list (a holiday
  calendar known in advance).
- Correlation with the live sleeves is not computed: no sleeve P&L in the extract.
- **Block F adds nothing to the forecast.** With F the pooled IC moves by +0.0007 (t 0.26) at 15
  minutes and -0.0014 (t -0.36) at 30; `f_gamma_oi` ranks 71st-72nd of 72 and `f_oi_cp_atm1`
  22nd-61st. At 30 minutes the primary rule with F nets +0.99 rt (daily NW t 1.99) against +0.09
  without; with an unchanged IC that is a different draw of which trades cross the threshold,
  not a better forecast (the same refit at 15 minutes does worse than A-E). Noise unless the
  holdout says otherwise; F never decides.
- **Block F was fixed late.** It was added after the A-E result was read (the option data
  arrived later), so readings 18-21 were fixed with the A-E numbers known, though before any F
  number was seen; F1 (unsigned gamma) was changed after the first F result was seen, to agree
  with the Codex build (the lead kept it, step 2). The raw OI levels drift with the market's
  size over 2010-2018. The extract's `oi_expiries.parquet` holds contract rows dated after 2018;
  nothing here uses it.
- **Bitwise comparison is pending.** The UTC-time hashes equal Codex's for every year (same
  sessions and grid rows); the matrix hashes cannot match until Codex adopts R6, R8 and the R4
  actual clocks. Even then the float32 hash can differ in the last bit from a different
  summation order in the standardiser; the round6 hash is the one to compare.
"""


def block_f_report(res: Mapping[str, Any]) -> list[str]:
    """REPORT.md section for Block F (secondary), beside the A-E result."""
    bf = res["block_f"]
    info = bf["inputs_info"]
    lines = [
        "",
        "## Block F (secondary; never decides)",
        "",
        "The chosen spec per horizon refitted with the two option inputs appended (blocks A-F, "
        "72 inputs), same walk-forward, standardisation, seed and trade rules. "
        f"{SEEN_NOTE} Readings 18-21 define the inputs.",
        "",
        f"Inputs: {info['sessions']} kept sessions; OI date = the previous session in "
        f"{_fmt(info['oi_date_is_previous_session_share'], 3)} of them (at most "
        f"{_fmt(info['oi_date_sessions_skipped_max'], 0)} sessions skipped); IV date = the "
        f"previous session in {_fmt(info['iv_date_is_previous_session_share'], 3)}, two sessions "
        f"back in {_fmt(info['iv_date_two_sessions_back_share'], 3)} (the IV file is stamped "
        "about noon of the next day); next-contract options used on "
        f"{info['sessions_using_next_contract_options']} sessions; missing (set to 0): "
        f"`f_oi_cp_atm1` {_fmt(info['share_missing_oi_cp'], 4)}, `f_gamma_oi` "
        f"{_fmt(info['share_missing_gamma'], 4)}.",
        "",
        "| h | model | IC 2016 | IC 2017 | IC 2018 | IC pooled (t) | IC pooled A-E (t) | "
        "IC with F less A-E (t) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for h, v in bf.items():
        if h == "inputs_info":
            continue
        ic, d, ae = v["ic"], v["ic_minus_a_to_e"], res["chosen"][h]["ic"]["pooled"]
        lines.append(
            f"| {h} | {v['label']} | {_fmt(ic['2016']['ic'], 4)} | {_fmt(ic['2017']['ic'], 4)} | "
            f"{_fmt(ic['2018']['ic'], 4)} | {_fmt(ic['pooled']['ic'], 4)} "
            f"({_fmt(ic['pooled']['t'], 2)}) | {_fmt(ae['ic'], 4)} ({_fmt(ae['t'], 2)}) | "
            f"{_fmt(d['pooled']['diff'], 4)} ({_fmt(d['pooled']['t'], 2)}) |"
        )
    lines += [
        "",
        "| h | model | rule | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | "
        "daily net bp | daily net NW t | one bar later net/trade (rt) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for h, v in bf.items():
        if h == "inputs_info":
            continue
        for lab, rule, q in (
            (v["label"], "primary", v["primary_rule"]),
            (v["label"], "secondary k=3", v["secondary_rule_k3"]),
            (res["chosen"][h]["label"], "primary", res["chosen"][h]["primary_rule"]),
            (res["chosen"][h]["label"], "secondary k=3", res["chosen"][h]["secondary_rule_k3"]),
        ):
            lines.append(
                f"| {h} | {lab} | {rule} | {_fmt(q['trades_per_day'], 2)} | "
                f"{_fmt(q['gross_per_trade_rt'], 2)} | {_fmt(q['net_per_trade_rt'], 2)} | "
                f"{_fmt(q['hit_rate_net'], 3)} | {_fmt(q['daily_net_mean_bp'], 4)} | "
                f"{_fmt(q['daily_net_nw_t'], 2)} | "
                f"{_fmt(q.get('one_bar_later', {}).get('net_per_trade_rt'), 2)} |"
            )
    lines += ["", "Permutation importance of the F inputs (drop in pooled IC; rank of 72):", ""]
    for h, v in bf.items():
        if h == "inputs_info":
            continue
        lines += [
            f"- h = {h}: "
            + "; ".join(
                f"`{d['input']}` {_fmt(d['ic_drop'], 4)} "
                f"(rank {v['f_rank_in_importance'][d['input']]})"
                for d in v["permutation_importance_f"]
            )
            + ". Top 5 with F: "
            + ", ".join(
                f"`{d['input']}` {_fmt(d['ic_drop'], 4)}"
                for d in v["permutation_importance_top15"][:5]
            )
            + "."
        ]
    return lines


def hash_report(res: Mapping[str, Any], codex_dir: Path) -> list[str]:
    """Matrix hashes in the Codex format, with a match column when Codex's results exist."""
    p = codex_dir / "results.json"
    cx = json.loads(p.read_text()).get("horizons", {}) if p.exists() else {}
    keys = ("float32_sha256", "round6_sha256", "utc_ns_sha256")
    lines = [
        "",
        "## Matrix hashes (blocks A-E standardised, per predicted year; Codex format)",
        "",
        "Columns in `input_names` order (identical to Codex's `feature_order`), every grid row of "
        "the predicted year in UTC order. Match = the same hash in Codex's `results.json` "
        "(f = float32, r = round6, u = UTC times).",
        "",
        "| h | year | float32_sha256 | round6_sha256 | utc_ns_sha256 | match with Codex |",
        "|---|---|---|---|---|---|",
    ]
    for h, d in res["matrix_hash"].items():
        for y, v in d.items():
            other = cx.get(h, {}).get("hashes", {}).get(y)
            if other is None:
                match = "n/a"
            else:
                match = " ".join(f"{k[0]}:{'yes' if other.get(k) == v[k] else 'no'}" for k in keys)
            lines.append(
                f"| {h} | {y} | `{v[keys[0]]}` | `{v[keys[1]]}` | `{v[keys[2]]}` | {match} |"
            )
    return lines


def _fmt(x: Any, nd: int = 3) -> str:
    if x is None:
        return "n/a"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def write_report(codex_dir: Path = CODEX_DIR) -> None:
    """REPORT.md from results.json (numbers are read, never retyped)."""
    res = json.loads((OUT / "results.json").read_text())
    gc = pd.read_csv(OUT / "grid_counts.csv")
    zn = gc.loc[gc["root"] == "ZN"]
    lines = [
        "# INTRA-1 round 1: Claude build (development only)",
        "",
        f"Run `{res['run_id']}` ({res['run_utc']}). Pre-registration `../README.md`; brief "
        "`runs/briefs/intra1_r1.md`. Code `intra1.py`, tests `test_intra1.py`.",
        "",
        f"**{res['seen_note']}**",
        "",
        "Costs: desk-v1 at USD 3k DV01 per order, shown only as multiples of the round trip (rt).",
        "",
        "## Grid",
        "",
        "| year | sessions | dropped non-weekday | dropped roll | dropped half day | "
        "dropped coverage | kept | decisions |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.year} | {r.sessions_total} | {r.dropped_non_weekday} | {r.dropped_roll} | "
        f"{r.dropped_half_day} | {r.dropped_coverage} | {r.sessions_kept} | {r.decisions} |"
        for r in zn.itertuples()
    ]
    lines += [
        f"| all | {zn.sessions_total.sum()} | {zn.dropped_non_weekday.sum()} | "
        f"{zn.dropped_roll.sum()} | "
        f"{zn.dropped_half_day.sum()} | {zn.dropped_coverage.sum()} | {zn.sessions_kept.sum()} | "
        f"{zn.decisions.sum()} |",
        "",
        "## Walk-forward out-of-sample IC (Spearman; t = IC / session-block bootstrap sd)",
        "",
    ]
    for h, tab in res["ic"].items():
        lines += [
            f"### h = {h} minutes",
            "",
            "| model | 2016 | 2017 | 2018 | pooled 2016-18 | t pooled | pooled, forecast "
            "demeaned by year (diagnostic) |",
            "|---|---|---|---|---|---|---|",
        ]
        for lab, v in tab.items():
            mark = " **(chosen)**" if lab == res["choice"][h]["label"] else ""
            lines.append(
                f"| {lab}{mark} | {_fmt(v['2016']['ic'], 4)} (t {_fmt(v['2016']['t'], 2)}) | "
                f"{_fmt(v['2017']['ic'], 4)} (t {_fmt(v['2017']['t'], 2)}) | "
                f"{_fmt(v['2018']['ic'], 4)} (t {_fmt(v['2018']['t'], 2)}) | "
                f"{_fmt(v['pooled']['ic'], 4)} | {_fmt(v['pooled']['t'], 2)} | "
                f"{_fmt(res['ic_diag_year_demeaned'][h][lab], 4)} |"
            )
        lines.append("")
    lines += ["## Choice", ""]
    lines += [f"- h = {h}: **{c['label']}** ({c['rule']})." for h, c in res["choice"].items()]
    lines += [
        "",
        "Money of every spec (primary rule; reported, never used to choose):",
        "",
        "| h | model | trades/day | gross/trade (rt) | net/trade (rt) | daily net bp | NW t |",
        "|---|---|---|---|---|---|---|",
    ]
    for h, tab in res["money_all_specs"].items():
        lines += [
            f"| {h} | {lab} | {_fmt(v['trades_per_day'], 2)} | {_fmt(v['gross_per_trade_rt'], 2)}"
            f" | {_fmt(v['net_per_trade_rt'], 2)} | {_fmt(v['daily_net_mean_bp'], 4)} | "
            f"{_fmt(v['daily_net_nw_t'], 2)} |"
            for lab, v in tab.items()
        ]
    lines += ["", "## Chosen model: tuning-window money statistics (seen, not evidence)", ""]
    for h, c in res["chosen"].items():
        p, s = c["primary_rule"], c["secondary_rule_k3"]
        lines += [
            f"### h = {h}: {c['label']}",
            "",
            "| rule | trades | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | "
            "daily net bp | USD/day at 3k | daily net NW t | worst day |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, q in (
            ("primary (top decile of in-sample abs forecast)", p),
            ("secondary (abs forecast >= 3 rt)", s),
        ):
            wd = q["worst_day"]
            lines.append(
                f"| {name} | {q['trades']} | {_fmt(q['trades_per_day'], 2)} | "
                f"{_fmt(q['gross_per_trade_rt'], 2)} | {_fmt(q['net_per_trade_rt'], 2)} | "
                f"{_fmt(q['hit_rate_net'], 3)} | {_fmt(q['daily_net_mean_bp'], 4)} | "
                f"{_fmt(q['daily_net_usd_at_3k'], 0)} | {_fmt(q['daily_net_nw_t'], 2)} | "
                f"{wd['date']} ({_fmt(wd['net_bp'], 2)} bp) |"
            )
        lines += [
            "",
            f"Primary rule: turnover {_fmt(p['turnover_dv01_usd_per_day'], 0)} USD DV01 a day; "
            f"long share {_fmt(p['long_share'], 2)}; correlation of daily P&L with ZN's daily "
            f"(15:00-15:00) return {_fmt(p['corr_daily_pnl_own_daily_return'], 3)}; entry one bar "
            f"later: net/trade {_fmt(p.get('one_bar_later', {}).get('net_per_trade_rt'), 2)} rt; "
            "best day share of total net "
            f"{_fmt(p.get('concentration', {}).get('best_day_share_of_total_net'), 3)}; net/trade "
            "without the best 1% of trades "
            f"{_fmt(p.get('concentration', {}).get('net_per_trade_rt_without_best_1pct'), 2)} rt. "
            "Correlation with the live sleeves: not computed (no sleeve P&L in the extract).",
            "",
            "IC by year: "
            + ", ".join(
                f"{y} {_fmt(c['ic'][y]['ic'], 4)} (t {_fmt(c['ic'][y]['t'], 2)})"
                for y in ("2016", "2017", "2018")
            )
            + "; in-sample thresholds (bp): "
            + ", ".join(f"{y} {_fmt(v, 4)}" for y, v in c["thresholds_by_year_bp"].items())
            + f"; OOS forecast sd {_fmt(c['forecast_sd_oos_bp'], 4)} bp.",
            "",
            "By year (primary rule):",
            "",
            "| year | trades | net/trade (rt) | daily net bp | NW t |",
            "|---|---|---|---|---|",
        ]
        lines += [
            f"| {b['year']} | {b['trades']} | {_fmt(b['net_per_trade_rt'], 2)} | "
            f"{_fmt(b['daily_net_mean_bp'], 4)} | {_fmt(b['daily_net_nw_t'], 2)} |"
            for b in p.get("by_year", [])
        ]
        lines += [
            "",
            "P&L by hour of decision (New York, primary rule):",
            "",
            "| hour | trades | gross/trade (rt) | net sum bp |",
            "|---|---|---|---|",
        ]
        lines += [
            f"| {b['hour_ny']} | {b['trades']} | {_fmt(b['gross_per_trade_rt'], 2)} | "
            f"{_fmt(b['net_sum_bp'], 2)} |"
            for b in p.get("by_hour", [])
        ]
        lines += [
            "",
            "Realised target by forecast decile (pooled 2016-2018, yield bp):",
            "",
            "| decile | n | forecast mean | realised mean | t |",
            "|---|---|---|---|---|",
        ]
        lines += [
            f"| {d['decile']} | {d['n']} | {_fmt(d['forecast_mean_bp'], 4)} | "
            f"{_fmt(d['realised_mean_bp'], 4)} | {_fmt(d['realised_t'], 2)} |"
            for d in c["deciles"]
        ]
        lines += [
            "",
            "Permutation importance (drop in pooled IC, top 15):",
            "",
            "| input | IC drop |",
            "|---|---|",
        ]
        lines += [
            f"| `{d['input']}` | {_fmt(d['ic_drop'], 4)} |"
            for d in c["permutation_importance_top15"]
        ]
        lines += [""]
    lines += [
        "## Replication on ZF and ZB (same frozen pipeline; never decides)",
        "",
        "| root | h | model | IC 2016 | IC 2017 | IC 2018 | IC pooled (t) | "
        "net/trade (rt) | daily net NW t |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r, d in res["replication"].items():
        for h, v in d.items():
            ic = v["ic"]
            lines.append(
                f"| {r} | {h} | {v['label']} | {_fmt(ic['2016']['ic'], 4)} | "
                f"{_fmt(ic['2017']['ic'], 4)} | {_fmt(ic['2018']['ic'], 4)} | "
                f"{_fmt(ic['pooled']['ic'], 4)} ({_fmt(ic['pooled']['t'], 2)}) | "
                f"{_fmt(v['primary_rule']['net_per_trade_rt'], 2)} | "
                f"{_fmt(v['primary_rule']['daily_net_nw_t'], 2)} |"
            )
    if "block_f" in res:
        lines += block_f_report(res)
    lines += hash_report(res, codex_dir)
    lines += codex_report(compare_with_codex(codex_dir))
    lines += ["## Readings", "", READINGS, "## Doubts", "", DOUBTS]
    (OUT / "REPORT.md").write_text("\n".join(lines).rstrip() + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument(
        "--codex-dir", type=Path, default=CODEX_DIR, help="Codex build folder (comparison only)"
    )
    a = ap.parse_args()
    if a.report_only:
        write_report(a.codex_dir)
    else:
        main(a.workers, a.codex_dir)
