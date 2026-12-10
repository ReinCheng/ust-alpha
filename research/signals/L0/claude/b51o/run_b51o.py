# ruff: noqa: N806, PLR0915
"""RULEWF-1 screen O: the frozen CLOCKWF-1 machine on price-rule events, not clocks (batch 51).

Binding text: card RULEWF-1 of ``research/signals/L0/batch_2026-12-10_b51_ruleflows.md`` and its
rule ``research/ideas/round51_2026-12-10/SCOUT_RULEFLOWS.md`` (section "RULEWF-1"); the rulings are
in ``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (its sha256 is
checked) for the calendar, the six Treasury roots and the red pack (marks, DV01 units, desk-v1 /
tick-v1 costs), the event validity rule (``leg_stats``), the OPS-1 footprint, equal-risk sizing
(``size_year``), the netted book ledger (``ledger``), the statistics and the seal guard. New here:
the 12 price-rule triggers, the three event windows, the averaged cell position and the cell's
daily training P&L. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b51o/run_b51o.py

Default: test years 2014-2024, nothing dated 2025-01-01 or later is read; writes ``results.json``
and ``trials.jsonl``. ``--post-pass-read`` is the card's single frozen read (Claude only): it is
refused unless ``results.json`` records a pass of this exact code; it loads data through
2026-11-30, tests 2025-2026 and writes ``results_postpass.json``. Outputs are aggregates only (no
price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
L0_CLAUDE: Final = HERE.parent
FROZEN_PATH: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
STATEWF_PATH: Final = L0_CLAUDE / "b48t" / "run_b48t.py"
STATEWF_SHA: Final = "5aee986e29877569376cdbfb9d1992b05dbc2cecf4fe7f97f53cdfad9d4c2c54"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = _load_module("clockwf1_frozen_b51o", FROZEN_PATH)

CARD: Final = "RULEWF-1"
CANDIDATE: Final = "RULEWF-1/H1/b51o"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TRAIN_START: Final = date(2011, 6, 1)
TEST_YEARS: Final = tuple(range(2014, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2014-2018": tuple(range(2014, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_OF: Final = {"2014-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"

# (entry mark offset, exit mark offset) from the trigger session D
WINDOWS: Final[dict[str, tuple[int, int]]] = {"W1": (0, 1), "W2": (1, 3), "W3": (3, 10)}
INSTRUMENT_NAMES: Final = tuple(F.INSTRUMENTS)
T_MIN: Final = 2.5
MIN_EVENTS: Final = 30
N_PLACEBO: Final = 200
SEED: Final = 20261251
PLACEBO_MIN_SHIFT: Final = 250
PASS_CORR: Final = 0.3

CTA_LOOKBACKS: Final = (21, 63, 252)
BLEND4_LOOKBACKS: Final = (20, 60, 120, 250)
RV_N: Final = 20
VOLSCALE_HOLD: Final = 5
VOLSCALE_UP: Final = 1.25
VOLSCALE_DOWN: Final = 0.8
PCT_WINDOW: Final = 250
PCT_HI: Final = 80.0
PCT_LO: Final = 20.0
PCT_MIN_KNOWN: Final = 225
DEBOUNCE_BREAKOUT: Final = 10
DEBOUNCE_VOLSCALE: Final = 10
DEBOUNCE_RV: Final = 20
BOND_ROOTS: Final = ("ZN", "ZB", "ZF")
TRIGGERS: Final = (
    "t01_zn_cta_flip",
    "t02_zb_cta_flip",
    "t03_zf_cta_flip",
    "t04_es_cta_flip",
    "t05_zn_blend4_flip",
    "t06_zn_donchian20",
    "t07_zn_donchian55",
    "t08_es_donchian20",
    "t09_es_donchian55",
    "t10_bond_volscale",
    "t11_zn_rv_cross",
    "t12_es_rv_cross",
)

RULINGS: Final = (
    "1 Marks: ZN, ZB, ZF = the harness 15:00 New York marks (the frozen machine's "
    "load_treasury_marks: close of the last 1-minute bar starting 14:00-14:59 of the panel front); "
    "the daily return is the same-contract log return log(mark / previous mark of the contract "
    "held into the session). ES = close of the last 1-minute bar starting 14:00-14:59 New York of "
    "the rolls_volume front (previous session's volume leader), same-contract log return over the "
    "previous master session. Every series lives on the master sessions (days with a ZN mark); a "
    "missing price gives a NaN return.",
    "2 Back-adjusted level: L = cumulative sum of the same-contract log returns (a NaN return adds "
    "0); r_k(D) = L(D) - L(D - k) over master sessions. RV20(D) = sd (ddof 1) of the last 20 known "
    "returns up to D (unknown returns skipped, as the scout's counts do).",
    "3 Flips (1-4): S = mean(sign r21, sign r63, sign r252); an event when sign(S(D)) differs from "
    "sign(S(D-1)), both known; d = sign(S(D)), or sign(S(D) - S(D-1)) when S(D) = 0. Trigger 5: "
    "S4 over 20/60/120/250; an event when sign(S4(D)) is non-zero and differs from sign(S4(D-1)); "
    "d = sign(S4(D)). No debounce.",
    "4 Donchian (6-9): L(D) >= max(L(D-N..D-1)) gives d = +1, L(D) <= min(...) gives d = -1 "
    "(N previous sessions, D excluded). 'First in 10 sessions': the same-side condition did not "
    "hold on any of the previous 9 sessions D-9..D-1 (per side; this reading reproduces the "
    "scout's binding count table, the either-side reading gives about 30-40% fewer events).",
    "5 Vol-scaling (10): for each of ZN, ZB, ZF: S(D-5) = ... = S(D) != 0 and RV20(D) / RV20(D-5) "
    ">= 1.25 (d = -sign S) or <= 0.8 (d = +sign S). Pooled: a date where roots fire with "
    "opposite d is skipped; otherwise one event with that d. 'First in 10 sessions across the "
    "three roots': no pooled condition (any root, any side, opposite-d dates included) on "
    "D-9..D-1.",
    "6 RV crossings (11-12): p80(D), p20(D) = percentiles (linear) of RV20 over the 250 sessions "
    "D-250..D-1 (D excluded; at least 225 known). Up: RV20(D) > p80(D) and RV20(D-1) <= "
    "p80(D-1), d = -1. "
    "Down: RV20(D) < p20(D) and RV20(D-1) >= p20(D-1), d = +1. 'First in 20 each': no crossing of "
    "the same side on D-19..D-1.",
    "7 Events: dated on or after 2011-06-01 only (the card's training start); computed from marks "
    "up to and including the 15:00 mark of D, and W1 enters at that same mark (zero latency, "
    "as the card's 'D to D+1').",
    "8 Windows: W1 mark D to mark D+1; W2 mark D+1 to mark D+3; W3 mark D+3 to mark D+10 (master "
    "sessions). An event is valid in an instrument when the frozen leg_stats rule holds for every "
    "leg (marks at both ends, no unknown return inside) and the exit lies inside the data.",
    "9 Cell position: after each mark the cell holds the average of d over its valid events open "
    "then (entry mark <= mark < exit mark), so |position| <= 1 unit and opposite events net toward "
    "0; x the training sign.",
    "10 Training (card: 'NW t on the cell's daily P&L'): the cell's daily mark-to-market P&L of "
    "that averaged position on every master session from 2011-06-01 to the last session before 1 "
    "January Y (flat sessions 0); cost = the cell's own netted orders (desk-v1 / tick-v1 via the "
    "frozen bases; a roll trades both contracts). Direction = sign of the training gross; net = "
    "direction x gross - cost. Eligible: >= 30 valid events with exit before 1 January Y, NW t of "
    "the net >= 2.5 (automatic lag floor(4 (n/100)^(2/9))), net mean > 0 in both halves (by "
    "session count). One cell per trigger: the highest training t (at most 12 cells a year).",
    "11 Size: the frozen size_year: weight = r_Y / sd, sd = sd of the directional daily net on the "
    "training sessions holding a position; r_Y = min over held cells of sd / c with c = 1 (the "
    "averaged position never exceeds one unit). Equal risk, one scale a year.",
    "12 Book: test year Y trades the valid events whose entry session is in Y (outside the OPS-1 "
    "footprint for Treasury legs, frozen ruling 9), averaged within the held cell; the position "
    "path is fed to the frozen ledger as one-session pieces, so orders of one contract at one "
    "minute net across cells before cost and rolls are charged. Daily net on every session, "
    "Sharpe x sqrt(252), NW t lag 10, a year is positive when its summed net > 0.",
    "13 Placebo: 200 runs (seed 20261251 + k); each trigger's (date, d) sequence on the master "
    "sessions 2011-06-01..2024-12-31 is shifted circularly by its own offset drawn uniformly from "
    "[250, span - 250] sessions; the same machine runs. Percentile = share of placebo Sharpes "
    "below the real one (ties half).",
    "14 Comparison books: CLOCKWF-1 = the frozen run_machine (primary lag, full book); STATEWF-1 = "
    "build T (b48t/run_b48t.py, sha checked) run_machine on the same inputs; both recomputed in "
    "this process. Equal-risk sum = each daily book divided by its own sd over the period.",
    "15 Seal: the default run reads through 2024-12-31 only (frozen guard on every input). "
    "--post-pass-read is refused unless results.json records a pass of this exact file (sha256); "
    "then it loads to 2026-11-30 and tests 2025-2026, writing results_postpass.json.",
)


# ------------------------------------------------------------------ seal


def guard(name: str, days: Any, end: date) -> None:
    """The frozen seal guard (raises ``F.SealError`` on any date after ``end``)."""
    F.guard(name, days, end)


def latest_loaded(*modules: ModuleType) -> str:
    """Latest date loaded over every input recorded by the given frozen-machine instances."""
    vals = [v for m in modules for v in m.LOADED.values()]
    return max(vals) if vals else ""


# ------------------------------------------------------------------ trigger arithmetic (pure)


def back_adjusted(r: FloatArray) -> FloatArray:
    """Cumulative sum of same-contract returns; an unknown return adds 0."""
    return np.cumsum(np.nan_to_num(r))


def lag_change(x: FloatArray, k: int) -> FloatArray:
    """x(D) - x(D - k); NaN for the first ``k`` sessions."""
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[k:] - x[:-k]
    return out


def blend(level: FloatArray, lookbacks: Sequence[int]) -> FloatArray:
    """Mean of sign(r_k) over the lookbacks (NaN until the longest is known)."""
    return np.mean([np.sign(lag_change(level, k)) for k in lookbacks], axis=0)


def rv(r: FloatArray, n: int = RV_N) -> FloatArray:
    """Return the sd (ddof 1) of the last ``n`` known returns up to D (unknown returns skipped)."""
    out = np.full(len(r), np.nan)
    ok = np.flatnonzero(np.isfinite(r))
    if len(ok) < n:
        return out
    sd = pd.Series(r[ok]).rolling(n, min_periods=n).std(ddof=1).to_numpy(dtype=float)
    pos = np.searchsorted(ok, np.arange(len(r)), side="right") - 1  # last known return <= D
    has = pos >= 0
    out[has] = sd[pos[has]]
    return out


def flips(s: FloatArray, *, to_nonzero_only: bool) -> IntArray:
    """Sign changes of a blend (rule 3): +1 / -1 on event sessions, 0 elsewhere."""
    out = np.zeros(len(s), dtype=np.int64)
    if len(s) < 2:
        return out
    prev, cur = s[:-1], s[1:]
    ok = np.isfinite(prev) & np.isfinite(cur)
    sp, sc = np.sign(np.nan_to_num(prev)), np.sign(np.nan_to_num(cur))
    ev = ok & (sc != sp)
    if to_nonzero_only:
        ev &= sc != 0
    d = np.where(sc != 0, sc, np.sign(np.nan_to_num(cur - prev)))
    out[1:] = np.where(ev, d, 0).astype(np.int64)
    return out


def first_in(
    raw: IntArray, k: int, *, per_side: bool, blockers: IntArray | None = None
) -> IntArray:
    """Keep raw[D] != 0 only if no blocking condition holds on D-k+1..D-1.

    Blockers default to ``raw`` itself; with ``per_side`` only conditions of the same sign block.
    """
    blk = raw if blockers is None else blockers
    out = np.zeros(len(raw), dtype=np.int64)
    sides = (1, -1) if per_side else (0,)
    for side in sides:
        cond = (blk == side) if per_side else (blk != 0)
        c = np.concatenate([[0], np.cumsum(cond.astype(np.int64))])
        idx = np.arange(len(raw))
        lo = np.maximum(idx - (k - 1), 0)
        prior = c[idx] - c[lo]  # conditions on D-k+1..D-1
        target = (raw == side) if per_side else (raw != 0)
        keep = target & (prior == 0)
        out = np.where(keep, raw, out)
    return out


def donchian(level: FloatArray, n: int, k: int = DEBOUNCE_BREAKOUT) -> IntArray:
    """Closing breakout of the ``n`` previous sessions, first in ``k`` sessions (rule 4)."""
    m = len(level)
    raw = np.zeros(m, dtype=np.int64)
    if m > n:
        win = np.lib.stride_tricks.sliding_window_view(level, n)[:-1]  # D-n..D-1 for D >= n
        hi = level[n:] >= win.max(axis=1)
        lo = level[n:] <= win.min(axis=1)
        raw[n:] = np.where(hi & ~lo, 1, np.where(lo & ~hi, -1, 0))
    return first_in(raw, k, per_side=True)


def volscale_root(s: FloatArray, vol: FloatArray, hold: int = VOLSCALE_HOLD) -> IntArray:
    """One root's vol-scaling condition (rule 5): +1 re-lever / -1 de-gross flow, 0 none."""
    m = len(s)
    out = np.zeros(m, dtype=np.int64)
    if m <= hold:
        return out
    win = np.lib.stride_tricks.sliding_window_view(s, hold + 1)  # D-hold..D for D >= hold
    known = np.isfinite(win).all(axis=1)
    const = known & (np.nan_to_num(win) == np.nan_to_num(win[:, -1:])).all(axis=1)
    sgn = np.sign(np.nan_to_num(s[hold:]))
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = vol[hold:] / vol[:-hold]
    ok = const & (sgn != 0) & np.isfinite(ratio)
    d = np.where(ok & (ratio >= VOLSCALE_UP), -sgn, np.where(ok & (ratio <= VOLSCALE_DOWN), sgn, 0))
    out[hold:] = d.astype(np.int64)
    return out


def volscale_pooled(conds: Sequence[IntArray], k: int = DEBOUNCE_VOLSCALE) -> IntArray:
    """Pool the roots' conditions: opposite d on one date skips it; first in ``k`` (rule 5)."""
    c = np.vstack(conds)
    up, dn = (c > 0).any(axis=0), (c < 0).any(axis=0)
    any_cond = (up | dn).astype(np.int64)
    raw = np.where(up & ~dn, 1, np.where(dn & ~up, -1, 0)).astype(np.int64)
    return first_in(raw, k, per_side=False, blockers=any_cond)


def rv_cross(vol: FloatArray, window: int = PCT_WINDOW, k: int = DEBOUNCE_RV) -> IntArray:
    """RV20 crossing its trailing percentiles (rule 6): -1 up through p80, +1 down through p20."""
    m = len(vol)
    hi = np.full(m, np.nan)
    lo = np.full(m, np.nan)
    if m > window:
        win = np.lib.stride_tricks.sliding_window_view(vol, window)[:-1]  # D-window..D-1
        full = np.isfinite(win).sum(axis=1) >= PCT_MIN_KNOWN
        h = np.nanpercentile(np.where(full[:, None], win, 0.0), PCT_HI, axis=1)
        low = np.nanpercentile(np.where(full[:, None], win, 0.0), PCT_LO, axis=1)
        hi[window:] = np.where(full, h, np.nan)
        lo[window:] = np.where(full, low, np.nan)
    raw = np.zeros(m, dtype=np.int64)
    with np.errstate(invalid="ignore"):
        up = (vol[1:] > hi[1:]) & (vol[:-1] <= hi[:-1])
        down = (vol[1:] < lo[1:]) & (vol[:-1] >= lo[:-1])
    raw[1:] = np.where(up & ~down, -1, np.where(down & ~up, 1, 0))
    return first_in(raw, k, per_side=True)


def all_triggers(rets: Mapping[str, FloatArray], keep_from: int) -> dict[str, IntArray]:
    """The 12 triggers on the master sessions from each root's same-contract log returns.

    Events before session ``keep_from`` (2011-06-01) are dropped (rule 7).
    """
    lvl = {k: back_adjusted(v) for k, v in rets.items()}
    vol = {k: rv(v) for k, v in rets.items()}
    cta = {k: blend(lvl[k], CTA_LOOKBACKS) for k in ("ZN", "ZB", "ZF", "ES")}
    out = {
        "t01_zn_cta_flip": flips(cta["ZN"], to_nonzero_only=False),
        "t02_zb_cta_flip": flips(cta["ZB"], to_nonzero_only=False),
        "t03_zf_cta_flip": flips(cta["ZF"], to_nonzero_only=False),
        "t04_es_cta_flip": flips(cta["ES"], to_nonzero_only=False),
        "t05_zn_blend4_flip": flips(blend(lvl["ZN"], BLEND4_LOOKBACKS), to_nonzero_only=True),
        "t06_zn_donchian20": donchian(lvl["ZN"], 20),
        "t07_zn_donchian55": donchian(lvl["ZN"], 55),
        "t08_es_donchian20": donchian(lvl["ES"], 20),
        "t09_es_donchian55": donchian(lvl["ES"], 55),
        "t10_bond_volscale": volscale_pooled([volscale_root(cta[r], vol[r]) for r in BOND_ROOTS]),
        "t11_zn_rv_cross": rv_cross(vol["ZN"]),
        "t12_es_rv_cross": rv_cross(vol["ES"]),
    }
    for v in out.values():
        v[:keep_from] = 0
    return {t: out[t] for t in TRIGGERS}


# ------------------------------------------------------------------ trigger data


def bond_log_returns(tm: pd.DataFrame, cal: Any, root: str) -> FloatArray:
    """Same-contract log return of one root's harness 15:00 mark on each master session."""
    rows = tm.loc[tm["root"].eq(root)]
    with np.errstate(invalid="ignore", divide="ignore"):
        lr = np.log(rows["mark_px"].astype(float) / rows["prev_px"].astype(float))
    out = np.full(cal.n, np.nan)
    pos = rows["session_date"].map(cal.pos)
    ok = pos.notna().to_numpy()
    out[pos.to_numpy()[ok].astype(np.int64)] = lr.to_numpy(dtype=float)[ok]
    return out


def es_log_returns(cal: Any, end: date) -> FloatArray:
    """ES front 15:00 price (rule 1) and its same-contract log return over the previous session."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ES" / "**" / "*.parquet"
    sql = """
        SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
        FROM read_parquet($path, hive_partitioning = true)
        WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
            AND hour(timezone('America/New_York', ts_event)) = 14
            AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
        GROUP BY session_date, instrument_id
    """
    rsql = """
        SELECT CAST(session_date AS DATE) AS session_date, CAST(front_id AS BIGINT) AS front_id
        FROM read_parquet($rolls) WHERE root = 'ES' AND front_id IS NOT NULL
            AND CAST(session_date AS DATE) <= $end
    """
    rolls = str(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    with F._connect() as con:
        px = con.execute(sql, {"path": str(path), "y1": end.year, "end": end}).df()
        fr = con.execute(rsql, {"rolls": rolls, "end": end}).df()
    px["session_date"] = pd.to_datetime(px["session_date"]).dt.date
    fr["session_date"] = pd.to_datetime(fr["session_date"]).dt.date
    guard("ohlcv15:ES", px["session_date"], end)
    guard("rolls:ES", fr["session_date"], end)
    look = px.set_index(["session_date", "instrument_id"])["px"].astype(float)
    look = look[~look.index.duplicated()]
    front = dict(zip(fr["session_date"], fr["front_id"].astype(np.int64), strict=True))
    days = list(cal.days)
    f = [front.get(d, -1) for d in days]
    now = look.reindex(pd.MultiIndex.from_arrays([days, f])).to_numpy(dtype=float)
    prev_days = [days[0], *days[:-1]]
    prev = look.reindex(pd.MultiIndex.from_arrays([prev_days, f])).to_numpy(dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(now / prev)
    r[0] = np.nan
    return r


def trigger_returns(cfg: Any, cal: Any) -> dict[str, FloatArray]:
    """Same-contract log returns of ZN, ZB, ZF (harness marks) and ES on the master sessions."""
    tm = F.load_treasury_marks(cfg)
    out = {r: bond_log_returns(tm, cal, r) for r in BOND_ROOTS}
    out["ES"] = es_log_returns(cal, cfg.data_end)
    return out


# ------------------------------------------------------------------ instruments and cells


@dataclass(frozen=True, slots=True, kw_only=True)
class Prepared:
    """Per-instrument daily arrays (12 x n) shared by every cell."""

    R: FloatArray  # long P&L per unit from the previous mark to mark j (unknown -> 0)
    A: FloatArray  # cost per unit traded at mark j through a roll (each side)
    B: FloatArray  # cost per unit of position change at mark j (no roll)


def prepare(bases: Mapping[str, Any], n: int) -> Prepared:
    """Daily return and cost matrices of the 12 frozen instruments."""
    k = len(INSTRUMENT_NAMES)
    R, A, B = np.zeros((k, n)), np.zeros((k, n)), np.zeros((k, n))
    for i, inst in enumerate(INSTRUMENT_NAMES):
        for leg, f in F.INSTRUMENTS[inst]:
            base = bases[leg]
            R[i] += f * np.nan_to_num(base.r)
            side = np.nan_to_num(base.side)
            with np.errstate(invalid="ignore", divide="ignore"):
                rho = np.where(side > 0, np.nan_to_num(base.roll_unit) / (2.0 * side), 0.0)
            A[i] += abs(f) * side * rho
            B[i] += abs(f) * side * (1.0 - rho)
    return Prepared(R=R, A=A, B=B)


@dataclass(frozen=True, slots=True, kw_only=True)
class EventCell:
    """Events of one (trigger, window) and their validity per instrument."""

    trigger: str
    window: str
    sp: Any  # frozen Spans (mark to mark)
    direction: IntArray  # d per event
    valid: BoolArray  # (12, events)


def event_spans(events: IntArray, window: str, n: int) -> tuple[Any, IntArray]:
    """Frozen mark-to-mark spans of a trigger's events in one window, and each event's d."""
    idx = np.flatnonzero(events).astype(np.int64)
    off_a, off_b = WINDOWS[window]
    a, b = idx + off_a, idx + off_b
    sp = F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=idx,
        slot=np.full(len(idx), -1, dtype=np.int64),
        ok=(a >= 0) & (b < n),
        entry_t=a * F.DAY + F.MARK_MIN,
        exit_t=b * F.DAY + F.MARK_MIN,
    )
    return sp, events[idx].astype(np.int64)


def build_event_cells(
    triggers: Mapping[str, IntArray], bases: Mapping[str, Any], n: int
) -> list[EventCell]:
    """Every (trigger, window) with per-instrument validity (the frozen ``leg_stats`` rule)."""
    out: list[EventCell] = []
    for t, ev in triggers.items():
        for w in WINDOWS:
            sp, dirs = event_spans(ev, w, n)
            per_base = {b: F.leg_stats(bases[b], sp)[2] for b in F.BASES}
            valid = np.zeros((len(INSTRUMENT_NAMES), len(dirs)), dtype=bool)
            for i, inst in enumerate(INSTRUMENT_NAMES):
                v = sp.ok.copy()
                for leg, _ in F.INSTRUMENTS[inst]:
                    v &= per_base[leg]
                valid[i] = v
            out.append(EventCell(trigger=t, window=w, sp=sp, direction=dirs, valid=valid))
    return out


def averaged_positions(
    a: IntArray, b: IntArray, d: IntArray, keep: BoolArray, n: int
) -> FloatArray:
    """Position after each mark j: mean of d over kept events with a <= j < b (rows of ``keep``).

    ``keep`` is (rows, events); the result is (rows, n). Flat (0) where no event is open.
    """
    rows = keep.shape[0]
    num = np.zeros((rows, n + 1))
    cnt = np.zeros((rows, n + 1))
    for r in range(rows):
        m = keep[r]
        if not m.any():
            continue
        num[r] += np.bincount(a[m], weights=d[m], minlength=n + 1)
        num[r] -= np.bincount(b[m], weights=d[m], minlength=n + 1)
        cnt[r] += np.bincount(a[m], minlength=n + 1)
        cnt[r] -= np.bincount(b[m], minlength=n + 1)
    s, c = np.cumsum(num, axis=1)[:, :n], np.cumsum(cnt, axis=1)[:, :n]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0.5, s / np.maximum(c, 1.0), 0.0)


def cell_daily(prep: Prepared, p: FloatArray) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Daily gross, the cell's own netted cost, and the holding flag for positions ``p`` (12 x n).

    P&L on session j = R[j] x position held into mark j (= p[j-1]); cost at mark j = |change| x
    side, or both sides of the roll when the contract rolls at j.
    """
    held = np.zeros_like(p)
    held[:, 1:] = p[:, :-1]
    gross = prep.R * held
    cost = prep.A * (np.abs(held) + np.abs(p)) + prep.B * np.abs(p - held)
    return gross, cost, held != 0


def nw_t_rows(x: FloatArray) -> FloatArray:
    """Newey-West t of each row's mean, automatic lag floor(4 (L/100)^(2/9)) (= desk_cost.nw_t)."""
    n = x.shape[1]
    if n < 10:
        return np.full(x.shape[0], np.nan)
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    m = x.mean(axis=1)
    e = x - m[:, None]
    s = (e * e).sum(axis=1) / n
    for k in range(1, lag + 1):
        s = s + 2 * (1 - k / (lag + 1)) * (e[:, k:] * e[:, :-k]).sum(axis=1) / n
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(s > 0, m / np.sqrt(s / n), np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class TrainStats:
    """Training statistics of the 12 instrument rows of one cell for one test year."""

    sign: FloatArray
    t: FloatArray
    sd: FloatArray
    eligible: BoolArray
    n_events: IntArray


def train_year(
    gross: FloatArray,
    cost: FloatArray,
    holding: BoolArray,
    n_events: IntArray,
    *,
    s0: int,
    y0: int,
) -> TrainStats:
    """Rule 10 on sessions [s0, y0) for every instrument row."""
    k = gross.shape[0]
    if y0 - s0 < 10:
        nan = np.full(k, np.nan)
        return TrainStats(
            sign=nan, t=nan, sd=nan, eligible=np.zeros(k, dtype=bool), n_events=n_events
        )
    g, c, act = gross[:, s0:y0], cost[:, s0:y0], holding[:, s0:y0]
    sign = np.where(g.sum(axis=1) >= 0, 1.0, -1.0)
    net = sign[:, None] * g - c
    half = net.shape[1] // 2
    agree = (net[:, :half].mean(axis=1) > 0) & (net[:, half:].mean(axis=1) > 0)
    t = nw_t_rows(net)
    cnt = act.sum(axis=1)
    s1 = (net * act).sum(axis=1)
    s2 = (net * net * act).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        var = (s2 - s1 * s1 / cnt) / (cnt - 1)
    sd = np.sqrt(np.where(var > 0, var, 0.0))
    elig = (n_events >= MIN_EVENTS) & agree & np.isfinite(t) & (t >= T_MIN) & (sd > 0)
    return TrainStats(sign=sign, t=t, sd=sd, eligible=elig, n_events=n_events)


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """Best eligible cell of one trigger in one test year."""

    cell: int  # index into the event-cell list
    inst: int
    t: float
    sign: int
    sd: float
    n_events: int


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldCell:
    """A frozen ``Held`` plus the per-event direction and the averaged test position path."""

    held: Any
    window: str
    path: FloatArray  # (n,) averaged d over the test events (before sign and weight)


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """Held cells per test year and the netted daily book."""

    held: dict[int, list[HeldCell]]
    net: FloatArray
    gross: FloatArray
    cost: FloatArray


def select(
    cells: Sequence[EventCell], prep: Prepared, cal: Any, years: Sequence[int], s0: int
) -> dict[int, dict[str, Candidate]]:
    """Per test year and trigger, the eligible cell with the highest training t (earlier years)."""
    n = cal.n
    y_start = {y: int(np.searchsorted(cal.year, y)) for y in years}
    best: dict[int, dict[str, Candidate]] = {y: {} for y in years}
    for ci, c in enumerate(cells):
        if len(c.direction) == 0:
            continue
        p = averaged_positions(c.sp.a, c.sp.b, c.direction, c.valid, n)
        gross, cost, holding = cell_daily(prep, p)
        for y in years:
            y0 = y_start[y]
            n_ev = (c.valid & (c.sp.b < y0)[None, :] & (c.sp.d >= s0)[None, :]).sum(axis=1)
            st = train_year(gross, cost, holding, n_ev.astype(np.int64), s0=s0, y0=y0)
            for i in np.flatnonzero(st.eligible):
                prev = best[y].get(c.trigger)
                if prev is not None and prev.t >= st.t[i]:
                    continue
                best[y][c.trigger] = Candidate(
                    cell=ci,
                    inst=int(i),
                    t=float(st.t[i]),
                    sign=int(st.sign[i]),
                    sd=float(st.sd[i]),
                    n_events=int(st.n_events[i]),
                )
    return best


def held_year(
    chosen: Mapping[str, Candidate],
    cells: Sequence[EventCell],
    cal: Any,
    year: int,
    footprints: Sequence[tuple[int, int]],
) -> list[HeldCell]:
    """Held cells of one test year with their test paths, sized by the frozen equal-risk rule."""
    raw: list[tuple[Any, str, FloatArray]] = []
    for trig in TRIGGERS:
        c = chosen.get(trig)
        if c is None:
            continue
        ec = cells[c.cell]
        inst = INSTRUMENT_NAMES[c.inst]
        entry_year = cal.year[np.clip(ec.sp.a, 0, cal.n - 1)]
        test = ec.valid[c.inst] & (entry_year == year)
        if inst != "PACK" and footprints:
            test &= ~F.ops_excluded(ec.sp, footprints)
        path = averaged_positions(ec.sp.a, ec.sp.b, ec.direction, test[None, :], cal.n)[0]
        cell = F.Cell(
            clock=trig,
            window=ec.window,
            instrument=inst,
            sp=ec.sp,
            gross=np.zeros(len(test)),
            cost=np.zeros(len(test)),
            valid=ec.valid[c.inst],
        )
        h = F.Held(
            cell=cell,
            year=year,
            sign=c.sign,
            t=c.t,
            n_train=c.n_events,
            sd=c.sd,
            conc=1,
            weight=math.nan,
            test=test,
        )
        raw.append((h, ec.window, path))
    sized = F.size_year([h for h, _, _ in raw])
    return [HeldCell(held=h, window=w, path=p) for h, (_, w, p) in zip(sized, raw, strict=True)]


def book_legs(held: Sequence[HeldCell]) -> Any:
    """One-session frozen ``LegEvents`` of every held cell's signed, weighted position path."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for hc in held:
        h = hc.held
        nz = np.flatnonzero(hc.path).astype(np.int64)
        if len(nz) == 0:
            continue
        for leg, f in F.INSTRUMENTS[h.cell.instrument]:
            parts["base"].append(np.full(len(nz), F.BASE_INDEX[leg], dtype=np.int64))
            parts["kind"].append(np.full(len(nz), F.KIND_MM, dtype=np.int64))
            parts["a"].append(nz)
            parts["b"].append(nz + 1)
            parts["d"].append(nz)
            parts["slot"].append(np.full(len(nz), -1, dtype=np.int64))
            parts["size"].append(h.sign * h.weight * f * hc.path[nz])
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return F.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return F.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def run_machine(
    triggers: Mapping[str, IntArray],
    *,
    bases: Mapping[str, Any],
    prep: Prepared,
    cal: Any,
    slots: Any,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
    s0: int,
) -> Machine:
    """Walk-forward selection, sizing and the netted daily book (frozen ledger)."""
    cells = build_event_cells(triggers, bases, cal.n)
    best = select(cells, prep, cal, years, s0)
    held = {y: held_year(best[y], cells, cal, y, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    gross, cost = F.ledger([bases[b] for b in F.BASES], book_legs(every), cal.n, slots)
    return Machine(held=held, net=gross - cost, gross=gross, cost=cost)


def circular_shift(
    ev: IntArray, s0: int, s1: int, rng: np.random.Generator
) -> tuple[IntArray, int]:
    """Shift ev[s0:s1] circularly by an offset drawn from [250, span - 250]; outside unchanged."""
    span = s1 - s0
    if span < 2 * PLACEBO_MIN_SHIFT + 1:
        msg = f"span {span} too short for a shift of at least {PLACEBO_MIN_SHIFT}"
        raise ValueError(msg)
    k = int(rng.integers(PLACEBO_MIN_SHIFT, span - PLACEBO_MIN_SHIFT + 1))
    out = ev.copy()
    out[s0:s1] = np.roll(ev[s0:s1], k)
    return out, k


# ------------------------------------------------------------------ declared report rows


def fixed_cell(
    events: Sequence[IntArray],
    window: tuple[int, int],
    *,
    inst: str,
    direction: int,
    bases: Mapping[str, Any],
    prep: Prepared,
    n: int,
) -> FloatArray:
    """Daily net of a fixed cell: pooled events, position = direction x averaged d, 1 unit."""
    idx = np.concatenate([np.flatnonzero(e) for e in events]).astype(np.int64)
    dirs = np.concatenate([e[np.flatnonzero(e)] for e in events]).astype(np.int64)
    a, b = idx + window[0], idx + window[1]
    sp = F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=idx,
        slot=np.full(len(idx), -1, dtype=np.int64),
        ok=b < n,
        entry_t=a * F.DAY + F.MARK_MIN,
        exit_t=b * F.DAY + F.MARK_MIN,
    )
    valid = sp.ok.copy()
    for leg, _ in F.INSTRUMENTS[inst]:
        valid &= F.leg_stats(bases[leg], sp)[2]
    i = INSTRUMENT_NAMES.index(inst)
    p = averaged_positions(a, b, direction * dirs, valid[None, :], n)
    one = Prepared(R=prep.R[i : i + 1], A=prep.A[i : i + 1], B=prep.B[i : i + 1])
    gross, cost, _ = cell_daily(one, p)
    return (gross - cost)[0]


# ------------------------------------------------------------------ outputs


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k) if math.isfinite(x) else 0.0


def combined(a: FloatArray, b: FloatArray) -> FloatArray:
    """Equal-risk sum of two daily books (each divided by its own sd over the same sessions)."""
    return a / float(a.std(ddof=1)) + b / float(b.std(ddof=1))


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def event_counts(triggers: Mapping[str, IntArray], cal: Any) -> dict[str, Any]:
    """Events per trigger and calendar year (2011 = from 2011-06-01), with the d split."""
    years = range(2011, int(cal.year.max()) + 1)
    out: dict[str, Any] = {}
    for t, ev in triggers.items():
        out[t] = {
            "per_year": {str(y): int((ev[cal.year == y] != 0).sum()) for y in years},
            "up": int((ev > 0).sum()),
            "down": int((ev < 0).sum()),
            "total": int((ev != 0).sum()),
        }
    return out


def years_table(mach: Machine, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per-year Sharpe, summed net and the cells held."""
    out: dict[str, Any] = {}
    for yr in years:
        hs = mach.held[yr]
        out[str(yr)] = {
            "sharpe": _round(F.sharpe(mach.net[cal.year == yr]), 3),
            "net_bp": _round(float(mach.net[cal.year == yr].sum()), 2),
            "n_cells": len(hs),
            "n_w3_fade": sum(h.window == "W3" and h.held.sign < 0 for h in hs),
            "cells_held": [
                {
                    "cell": f"{h.held.cell.clock}/{h.window}/{h.held.cell.instrument}",
                    "sign": h.held.sign,
                    "train_t": _round(h.held.t, 3),
                    "train_events": h.held.n_train,
                    "relative_weight": _round(h.held.weight),
                    "test_events": int(h.held.test.sum()),
                }
                for h in hs
            ],
        }
    return out


def held_counts(held: Mapping[int, Sequence[HeldCell]], years: Sequence[int]) -> dict[str, Any]:
    """Cells, triggers, windows and instruments held most often over ``years``."""
    hs = [h for y in years for h in held[y]]
    n = len(hs)
    fade = sum(h.window == "W3" and h.held.sign < 0 for h in hs)
    return {
        "trigger_years": n,
        "cells": dict(
            Counter(
                f"{h.held.cell.clock}/{h.window}/{h.held.cell.instrument}/"
                f"{'follow' if h.held.sign > 0 else 'fade'}"
                for h in hs
            ).most_common(15)
        ),
        "triggers": dict(Counter(h.held.cell.clock for h in hs).most_common()),
        "windows": dict(Counter(h.window for h in hs).most_common()),
        "instruments": dict(Counter(h.held.cell.instrument for h in hs).most_common()),
        "follow_d": sum(h.held.sign > 0 for h in hs),
        "w3_fade": fade,
        "w3_fade_share": _round(fade / n, 3) if n else 0.0,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs and the triggers, all cut at the run's last readable date."""

    inp: Any
    triggers: dict[str, IntArray]
    s0: int
    prep: Prepared


def load_all(cfg: Any) -> Loaded:
    """Frozen machine inputs, trigger returns and the 12 triggers."""
    inp = F.load_inputs(cfg)
    cal = inp.cal
    s0 = int(np.searchsorted(np.array(cal.days, dtype=object), TRAIN_START))
    rets = trigger_returns(cfg, cal)
    trig = all_triggers(rets, s0)
    if latest_loaded(F) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return Loaded(inp=inp, triggers=trig, s0=s0, prep=prepare(inp.bases, cal.n))


def statewf_book(inp: Any, end: date, years: Sequence[int]) -> tuple[FloatArray, str]:
    """STATEWF-1 build T's daily book on these inputs (its committed script, sha checked)."""
    if hashlib.sha256(STATEWF_PATH.read_bytes()).hexdigest() != STATEWF_SHA:
        msg = "STATEWF-1 build T script changed"
        raise RuntimeError(msg)
    S = _load_module("run_b48t_b51o", STATEWF_PATH)
    sd = S.build_states(inp.cal, inp.bases, end)
    masks, start = S.masks_of(sd.series, sd.n_pre)
    prep = S.prepare(inp.bases, inp.cal.n, inp.footprints)
    m = S.run_machine(
        masks, start, prep, bases=inp.bases, cal=inp.cal, slots=inp.slots, years=years
    )
    return m.net, latest_loaded(S.F)


def run(n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """The screen: real book, comparison books, report rows and the placebo (sealed run)."""
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = F.make_config(TEST_YEARS, post_pass=False)
    ld = load_all(cfg)
    inp, cal, s0 = ld.inp, ld.inp.cal, ld.s0
    common = {
        "bases": inp.bases,
        "prep": ld.prep,
        "cal": cal,
        "slots": inp.slots,
        "years": TEST_YEARS,
        "footprints": inp.footprints,
        "s0": s0,
    }
    real = run_machine(ld.triggers, **common)

    clock = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    ).net["full"]
    state, state_latest = statewf_book(inp, cfg.data_end, TEST_YEARS)
    seal_latest = max(latest_loaded(F), state_latest)
    if seal_latest > SEAL_END.isoformat():
        msg = f"seal breached: {seal_latest}"
        raise F.SealError(msg)

    pl: dict[str, list[float]] = {p: [] for p in PERIODS}
    shifts: list[int] = []
    s1 = cal.n
    for k in range(n_placebo):
        rng = np.random.default_rng(SEED + k)
        fake: dict[str, IntArray] = {}
        for t in TRIGGERS:
            fake[t], off = circular_shift(ld.triggers[t], s0, s1, rng)
            shifts.append(off)
        m = run_machine(fake, **common)
        for p, ys in PERIODS.items():
            pl[p].append(F.sharpe(m.net[np.isin(cal.year, ys)]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)

    periods: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        st = F.period_stats(real.net, cal, ys)
        sel = np.isin(cal.year, ys)
        g = float(real.gross[sel].sum())
        st["gross_mean_daily_bp"] = _round(float(real.gross[sel].mean()), 5)
        st["cost_share_of_gross"] = _round(float(real.cost[sel].sum()) / abs(g) if g else 0.0)
        st["sessions_with_position"] = int((real.gross[sel] != 0).sum())
        if n_placebo:
            v = np.array(pl[p])
            st["placebo"] = {
                "n": n_placebo,
                "percentile": _round(_pct(v, F.sharpe(real.net[sel])), 2),
                "p50": _round(float(np.percentile(v, 50))),
                "p95": _round(float(np.percentile(v, 95))),
                "p99": _round(float(np.percentile(v, 99))),
            }
        periods[p] = st

    comparison: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        sel = np.isin(cal.year, ys)
        x, c, s = real.net[sel], clock[sel], state[sel]
        key = p.replace("-", "_")
        both = combined(x, c) if x.std() > 0 else c / float(c.std(ddof=1))
        comparison[key] = {
            "clockwf1_sharpe": _round(F.sharpe(c)),
            "clockwf1_nw_t_lag10": _round(F.newey_west_t(c, F.BOOK_NW_LAG)),
            "statewf1_sharpe": _round(F.sharpe(s)),
            "daily_corr_clockwf1": _round(float(np.corrcoef(x, c)[0, 1])) if x.std() > 0 else 0.0,
            "daily_corr_statewf1": _round(float(np.corrcoef(x, s)[0, 1])) if x.std() > 0 else 0.0,
            "equal_risk_sum_clockwf1_sharpe": _round(F.sharpe(both)),
            "equal_risk_sum_clockwf1_nw_t_lag10": _round(F.newey_west_t(both, F.BOOK_NW_LAG)),
        }

    n = cal.n
    rows: dict[str, Any] = {}
    flips3 = [ld.triggers[t] for t in TRIGGERS[:3]]
    w23 = (WINDOWS["W2"][0], WINDOWS["W3"][1])
    for inst in ("ZN", "ZB"):
        net = fixed_cell(flips3, w23, inst=inst, direction=-1, bases=inp.bases, prep=ld.prep, n=n)
        rows[f"ctarev_{inst}"] = {p: F.period_stats(net, cal, ys) for p, ys in PERIODS.items()}
    net10 = fixed_cell(
        [ld.triggers["t10_bond_volscale"]],
        WINDOWS["W3"],
        inst="ZN",
        direction=1,
        bases=inp.bases,
        prep=ld.prep,
        n=n,
    )
    rows["t10_w3_zn_follow_d"] = {p: F.period_stats(net10, cal, ys) for p, ys in PERIODS.items()}

    d = periods[DECISION]
    dk = DECISION.replace("-", "_")
    cmp_d = comparison[dk]
    gates = {
        "sharpe_ge_0.7": d["sharpe"] >= F.PASS_SHARPE,
        "nw_t_ge_2": d["nw_t_lag10"] >= F.PASS_T,
        "years_positive_ge_4": d["years_positive"] >= F.PASS_YEARS,
        "above_placebo_p95": bool(n_placebo) and d["placebo"]["percentile"] > F.PASS_PLACEBO_PCT,
        "corr_with_clockwf1_lt_0.3": cmp_d["daily_corr_clockwf1"] < PASS_CORR,
        "corr_with_statewf1_lt_0.3": cmp_d["daily_corr_statewf1"] < PASS_CORR,
        "equal_risk_sum_above_clockwf1": cmp_d["equal_risk_sum_clockwf1_sharpe"]
        > cmp_d["clockwf1_sharpe"],
    }
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA,
        "statewf1_script_sha256": STATEWF_SHA,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(TEST_YEARS),
            "decision": DECISION,
            "training_start": TRAIN_START.isoformat(),
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "windows": {w: list(v) for w, v in WINDOWS.items()},
            "training_t_min": T_MIN,
            "training_nw_lag": "auto floor(4 (n/100)^(2/9))",
            "min_training_events": MIN_EVENTS,
            "book_nw_lag": F.BOOK_NW_LAG,
            "n_placebo": n_placebo,
            "placebo_seed": SEED,
            "placebo_min_shift": PLACEBO_MIN_SHIFT,
            "placebo_shift_min_drawn": min(shifts) if shifts else 0,
        },
        "seal": {
            "latest_date_loaded": seal_latest,
            "per_input": dict(F.LOADED),
            "last_readable": SEAL_END.isoformat(),
        },
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "first_training_session": cal.days[s0].isoformat(),
            "triggers": len(TRIGGERS),
            "cells_defined": len(TRIGGERS) * len(WINDOWS) * len(INSTRUMENT_NAMES),
            "ops1_operations": inp.n_ops,
        },
        "event_counts": event_counts(ld.triggers, cal),
        "periods": periods,
        "years": years_table(real, cal, TEST_YEARS),
        "held_2014_2024": held_counts(real.held, TEST_YEARS),
        "held_2019_2024": held_counts(real.held, PERIODS[DECISION]),
        "comparison": comparison,
        "report_rows": rows,
        "verdict": {
            "gates": gates,
            "pass_this_build": all(gates.values()),
            "both_builds_agree": "pending reconciliation with screen P",
        },
    }
    (HERE / OUT_DEFAULT).write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


def check_post_pass_allowed(path: Path = HERE / OUT_DEFAULT) -> None:
    """Refuse the post-pass read unless ``results.json`` records a pass of this exact file."""
    if not path.exists():
        msg = "post-pass read refused: no results.json"
        raise PermissionError(msg)
    res = json.loads(path.read_text())
    if not res.get("verdict", {}).get("pass_this_build", False):
        msg = "post-pass read refused: results.json does not record a pass"
        raise PermissionError(msg)
    if res.get("code_sha256") != code_hash():
        msg = "post-pass read refused: this file differs from the code that passed"
        raise PermissionError(msg)


def run_postpass() -> dict[str, Any]:
    """The card's single frozen read: data to 2026-11-30, test years 2025-2026 (not run here)."""
    check_post_pass_allowed()
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = F.make_config(None, post_pass=True)
    ld = load_all(cfg)
    inp, cal = ld.inp, ld.inp.cal
    years = cfg.test_years
    real = run_machine(
        ld.triggers,
        bases=inp.bases,
        prep=ld.prep,
        cal=cal,
        slots=inp.slots,
        years=years,
        footprints=inp.footprints,
        s0=ld.s0,
    )
    st = F.period_stats(real.net, cal, years)
    results = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "code_sha256": code_hash(),
        "config": {"test_years": list(years), "data_end": cfg.data_end.isoformat()},
        "seal": {"latest_date_loaded": latest_loaded(F), "last_readable": cfg.data_end.isoformat()},
        "event_counts": event_counts(ld.triggers, cal),
        "period": st,
        "years": years_table(real, cal, years),
    }
    (HERE / OUT_POSTPASS).write_text(json.dumps(results, indent=1) + "\n")
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 51 screen O (Claude), RULEWF-1; rulings in L0/claude/b51o/REPORT.md"
    for p, sample in SAMPLE_OF.items():
        st = res["periods"][p]
        cmp = res["comparison"][p.replace("-", "_")]
        metrics: list[tuple[str, float, str]] = [
            ("sharpe", st["sharpe"], "ratio"),
            ("nw_t_lag10", st["nw_t_lag10"], "t"),
            ("mean_bp_per_session", st["mean_daily_net_bp"], "bp"),
            ("years_positive", st["years_positive"], "count"),
            ("corr_clockwf1_daily", cmp["daily_corr_clockwf1"], "ratio"),
            ("corr_statewf1_daily", cmp["daily_corr_statewf1"], "ratio"),
            ("equal_risk_sum_clockwf1_sharpe", cmp["equal_risk_sum_clockwf1_sharpe"], "ratio"),
            ("clockwf1_sharpe", cmp["clockwf1_sharpe"], "ratio"),
        ]
        if "placebo" in st:
            metrics.append(("placebo_percentile", st["placebo"]["percentile"], "pct"))
        if p == DECISION:
            metrics.append(("l0_pass", float(res["verdict"]["pass_this_build"]), "bool"))
        for metric, value, unit in metrics:
            v = float(value)
            if not math.isfinite(v):
                msg = f"non-finite trial value {metric}"
                raise ValueError(msg)
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": v,
                    "unit": unit,
                    "n_obs": int(st["sessions"]),
                    "cost_id": COST_ID,
                    "code": res["code_sha256"],
                    "status": "ok",
                    "note": note,
                }
            )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--placebo`` (default 200), ``--counts-only`` and ``--post-pass-read``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument(
        "--counts-only",
        action="store_true",
        help="print the per-trigger event counts (no return is computed) and stop",
    )
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single frozen read (Claude, after a recorded pass): data to 2026-11-30, "
        "test years 2025-2026",
    )
    return ap.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the default screen, the event counts, or the post-pass read."""
    args = parse_args(argv)
    if args.post_pass_read:
        res = run_postpass()
        print(json.dumps({"period": res["period"]}, indent=1))
        return 0
    if args.counts_only:
        ld = load_all(F.make_config(TEST_YEARS, post_pass=False))
        print(json.dumps(event_counts(ld.triggers, ld.inp.cal), indent=1))
        return 0
    res = run(args.placebo)
    show = {
        "periods": res["periods"],
        "comparison": res["comparison"],
        "verdict": res["verdict"],
        "latest_date_loaded": res["seal"]["latest_date_loaded"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
