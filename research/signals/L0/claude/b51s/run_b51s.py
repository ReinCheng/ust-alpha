"""OPXCLK-1 (L0 batch 51, screen S): the Treasury options expiry clock added to the clock machine.

Binding text: ``research/signals/L0/batch_2026-12-10_b51_ruleflows.md`` (card OPXCLK-1 and the
CASHDAY-1 report row) and ``research/ideas/round51_2026-12-10/SCOUT_CLOCKS.md`` cards A and C. The
frozen machine ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (sha256 ``8a0b623d...``)
is imported unchanged by path after a hash check; only its clock list is extended to 22 while the
22-clock machine runs. Added rulings: ``RULINGS_B51S`` (also in ``REPORT.md``). Run from the repo
root::

    uv run --locked python research/signals/L0/claude/b51s/run_b51s.py

Test years 2013-2024 only; data are loaded through 2024-12-31 and any later test year is refused
before anything is read (no post-pass read). Writes ``results.json`` and ``trials.jsonl``:
aggregates only (no price level, no trade ledger, no cost parameter).
"""

import argparse
import calendar as pycal
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]


def load_frozen(path: Path = FROZEN_PATH, sha256: str = FROZEN_SHA256) -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash.

    Raises:
        ValueError: the file on disk is not the frozen one.
        ImportError: the module cannot be loaded.
    """
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha256:
        msg = f"{path.name}: sha256 {got[:8]}... is not the frozen {sha256[:8]}..."
        raise ValueError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b51s", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = load_frozen()

RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
OPX: Final = "opx"
CLOCKS22: Final = (*F.CLOCKS, OPX)
OPX_WINDOWS: Final = ("W1", "W2")
MIN_SESSIONS_AFTER: Final = 2  # expiry Friday precedes the last business day by >= 2 sessions
DROP_AFTER_ME_MINUS: Final = 3  # drop an OPX window ending after month-end minus 3
SHIFTS_DAYS: Final = (7, 14)
DEV, VAL = "2013-2018", "2019-2024"
SAMPLES: Final = {DEV: "development", VAL: "validation"}
EXPECTED: Final = {DEV: 0.5792, VAL: 1.0405}
PLACEBO_PCT: Final = 90.0
EX_ME_MIN: Final = 0.80
TRIAL_OPX: Final = "OPXCLK-1/H1/b51s"
TRIAL_CASH: Final = "CASHDAY-1/R1/b51s"
FULL: Final = {"full": frozenset[str]()}

RULINGS_B51S: Final = (
    "S1 Frozen machine imported at its hash; only the clock list is extended to 22 (opx last) "
    "while the 22-clock machine runs; selection, equal-risk sizing (r_Y over all held cells, OPX "
    "included), OPS-1 footprint, netted ledger and costs are the frozen functions.",
    "S2 The 21-clock frozen run is recomputed first and must give 0.5792 (2013-2018) and 1.0405 "
    "(2019-2024).",
    "S3 Expiry: business days = master sessions; per month, L = last session; the latest calendar "
    "Friday F of the month with >= 2 sessions in (F, L]; D = F if a session, else the last session "
    "before F. Untimed, one event a month.",
    "S4 Windows W1 (D-3..D-1) and W2 (D-1..D) only; an event window whose exit session is after "
    "ME-3 (ME = last session of D's month) is dropped (validity false): 24 cells.",
    "S5 Book statistics = frozen period_stats; gate 1: 2019-2024 Sharpe >= reproduced CLOCKWF-1.",
    "S6 OPX sub-book = held OPX cells' legs at 22-clock weights through the frozen ledger alone; "
    "statistic = summed 2019-2024 daily net (bp per USD 3k DV01 unit); gate 2: > 0 and above the "
    "90th percentile of both placebos.",
    "S7 Frozen placebo: frozen placebo_clocks on the 22 real clocks (200 seeds), 22-clock machine, "
    "S4 applied to fake OPX dates; statistic = fake-OPX sub-book net. Reported only: OPX-only fake "
    "with the 21 real clocks, and the full book's percentile.",
    "S8 Shifted-Friday placebo: S3 Friday minus 7 and minus 14 days (session before if not a "
    "session), same windows and drop rule; p90 of the two = low + 0.9 (high - low).",
    "S9 Ex-month-end-overlap book = 22-clock book without month_end cells (frozen ex_month_end); "
    "traded OPX windows overlapping month-end W1/W2/W4 intervals are counted (0 by S4); gate 3: "
    "2019-2024 Sharpe >= 0.80.",
    "S10 Pass in this build = gates 1-3; build agreement judged at intake; no 2025-2026 read.",
    "C1 Split month = last calendar day not a master session; cash day = ME+1 (split) or ME.",
    "C2 Per-event net of the held month_end cell's traded events = sign x gross - standalone "
    "cost, unweighted; split - normal by OLS on a split dummy with NW (Bartlett) se at the "
    "automatic lag, events in time order.",
    "C3 Path: signed gross mark-to-mark steps ending at ME-1, ME, ME+1, ME+2 of the held "
    "instrument; W2 = step ME, W4 = steps ME+1 + ME+2; split vs normal with the C2 t.",
)


# ------------------------------------------------------------------ configuration and seal


def make_config(test_years: Sequence[int] | None = None) -> Any:
    """Frozen run configuration without the post-pass read (any year after 2024 is refused)."""
    return F.make_config(test_years, post_pass=False)


@contextmanager
def clock_list(names: tuple[str, ...]) -> Iterator[None]:
    """Temporarily set the frozen module's clock list (used by its ``select_year``)."""
    old = F.CLOCKS
    F.CLOCKS = names
    try:
        yield
    finally:
        F.CLOCKS = old


# ------------------------------------------------------------------ the OPX clock


def expiry_fridays(cal: Any) -> list[tuple[date, date]]:
    """(month's last session, expiry Friday) per calendar month with sessions (ruling S3)."""
    days = cal.days
    last: dict[tuple[int, int], date] = {}
    for d in days:
        last[(d.year, d.month)] = d
    arr = np.array([d.toordinal() for d in days], dtype=np.int64)
    out: list[tuple[date, date]] = []
    for (y, m), lst in last.items():
        n_days = pycal.monthrange(y, m)[1]
        fridays = [date(y, m, k) for k in range(n_days, 0, -1) if date(y, m, k).weekday() == 4]
        for fri in fridays:
            after = int(
                np.searchsorted(arr, lst.toordinal(), side="right")
                - np.searchsorted(arr, fri.toordinal(), side="right")
            )
            if after >= MIN_SESSIONS_AFTER:
                out.append((lst, fri))
                break
    return out


def session_on_or_before(cal: Any, d: date) -> int | None:
    """Index of ``d`` if it is a session, else of the last session before it (None if none)."""
    i = cal.pos.get(d)
    if i is not None:
        return int(i)
    arr = np.array([x.toordinal() for x in cal.days], dtype=np.int64)
    j = int(np.searchsorted(arr, d.toordinal(), side="right")) - 1
    return j if j >= 0 else None


def opx_sessions(cal: Any, shift_days: int = 0) -> IntArray:
    """Expiry sessions D (ruling S3); ``shift_days`` > 0 moves the Friday that many days earlier."""
    out: set[int] = set()
    for _, fri in expiry_fridays(cal):
        i = session_on_or_before(cal, fri - timedelta(days=shift_days))
        if i is not None:
            out.add(i)
    return np.array(sorted(out), dtype=np.int64)


def opx_clock(cal: Any, shift_days: int = 0) -> Any:
    """The untimed OPX clock on the master calendar."""
    d = opx_sessions(cal, shift_days)
    return F.Clock(name=OPX, d=d, slot=np.full(len(d), -1, dtype=np.int64))


def month_end_of(cal: Any) -> IntArray:
    """For every session, the index of the last session of its calendar month."""
    me = F.month_end_sessions(cal)
    by_month = dict(zip(cal.month[me].tolist(), me.tolist(), strict=True))
    return np.array([by_month[int(m)] for m in cal.month], dtype=np.int64)


def restrict_opx(cell: Any, me_of: IntArray) -> Any | None:
    """Ruling S4 on one OPX cell: None outside W1/W2; drop windows ending after ME - 3."""
    if cell.window not in OPX_WINDOWS:
        return None
    n = len(me_of)
    me = me_of[np.clip(cell.sp.d, 0, n - 1)]
    keep = cell.sp.b <= me - DROP_AFTER_ME_MINUS
    return replace(cell, valid=cell.valid & keep)


def build_cells22(
    clocks: Mapping[str, Any], bases: Mapping[str, Any], cal: Any, slots: Any
) -> list[Any]:
    """Frozen cells of every clock; the OPX clock's cells restricted by ruling S4."""
    me_of = month_end_of(cal)
    out: list[Any] = []
    for c in F.build_cells(clocks, bases, cal.n, slots):
        if c.clock != OPX:
            out.append(c)
            continue
        r = restrict_opx(c, me_of)
        if r is not None:
            out.append(r)
    return out


# ------------------------------------------------------------------ the 22-clock machine


@dataclass(frozen=True, slots=True, kw_only=True)
class Run22:
    """One 22-clock run: held cells per year, daily nets per book and the OPX sub-book."""

    held: dict[int, list[Any]]
    net: dict[str, FloatArray]
    opx_net: FloatArray


def ledger_net(bases: Mapping[str, Any], held: Sequence[Any], n: int, slots: Any) -> FloatArray:
    """Daily net of the given held cells through the frozen netted ledger."""
    gross, cost = F.ledger([bases[b] for b in F.BASES], F.book_legs(held), n, slots)
    out: FloatArray = gross - cost
    return out


def run22(
    clocks: Mapping[str, Any],
    bases: Mapping[str, Any],
    cal: Any,
    *,
    slots: Any,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
    books: Mapping[str, frozenset[str]] = F.BOOKS,
) -> Run22:
    """The frozen walk-forward on 22 clocks (S1, S4); books as the frozen ``run_machine``."""
    if set(clocks) != set(CLOCKS22):
        msg = f"22-clock run needs {CLOCKS22}; got {sorted(clocks)}"
        raise ValueError(msg)
    cells = build_cells22(clocks, bases, cal, slots)
    with clock_list(CLOCKS22):
        held = {y: F.select_year(cells, cal, y, F.PRIMARY_LAG, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = [bases[b] for b in F.BASES]
    net: dict[str, FloatArray] = {}
    for book, drop in books.items():
        gross, cost = F.ledger(base_list, F.book_legs(every, drop), cal.n, slots)
        net[book] = gross - cost
    opx_net = ledger_net(bases, [h for h in every if h.cell.clock == OPX], cal.n, slots)
    return Run22(held=held, net=net, opx_net=opx_net)


def period_sum(x: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Summed daily net over the sessions of ``years``."""
    return float(x[np.isin(cal.year, list(years))].sum())


def p90(values: Sequence[float]) -> float:
    """90th percentile, numpy linear interpolation."""
    return float(np.percentile(np.asarray(values, dtype=float), PLACEBO_PCT))


def pct_rank(values: Sequence[float], x: float) -> float:
    """Share of values below ``x`` (ties half), in percent (the frozen convention)."""
    v = np.asarray(values, dtype=float)
    return round(float(100.0 * ((v < x).mean() + 0.5 * (v == x).mean())), 2)


def opx_training(cells: Sequence[Any], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per test year, the OPX cell with the highest training t (frozen statistic), held or not."""
    out: dict[str, Any] = {}
    for y in years:
        best: dict[str, Any] | None = None
        for c in cells:
            if c.clock != OPX:
                continue
            exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
            train = c.valid & (exit_year < y)
            k = int(train.sum())
            if k < F.MIN_TRAIN:
                continue
            _, t, _, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
            if math.isfinite(t) and (best is None or t > best["train_t"]):
                best = {"cell": c.key, "train_t": round(t, 3), "train_n": k, "halves": agree}
        out[str(y)] = best
    return out


def overlap_count(run: Run22, clocks: Mapping[str, Any], cal: Any, slots: Any) -> int:
    """Traded OPX windows whose holding interval overlaps a month-end W1, W2 or W4 interval."""
    me = clocks["month_end"]
    iv = [F.spans(me, w, cal.n, slots) for w in ("W1", "W2", "W4")]
    starts = np.concatenate([s.entry_t[s.ok] for s in iv if s is not None])
    ends = np.concatenate([s.exit_t[s.ok] for s in iv if s is not None])
    count = 0
    for hs in run.held.values():
        for h in hs:
            if h.cell.clock != OPX:
                continue
            sp = h.cell.sp
            for a, b in zip(sp.entry_t[h.test], sp.exit_t[h.test], strict=True):
                count += int(((starts < b) & (ends > a)).any())
    return count


# ------------------------------------------------------------------ CASHDAY-1


def nw_diff(y: FloatArray, split: BoolArray) -> dict[str, Any]:
    """Split - normal mean difference by OLS on a dummy, Newey-West (Bartlett) automatic-lag t."""
    n = len(y)
    out: dict[str, Any] = {
        "n_split": int(split.sum()),
        "n_normal": int((~split).sum()),
        "mean_split_bp": round(float(y[split].mean()), 4) if split.any() else math.nan,
        "mean_normal_bp": round(float(y[~split].mean()), 4) if (~split).any() else math.nan,
    }
    if n < 10 or not split.any() or split.all():
        out |= {"diff_bp": math.nan, "diff_nw_t": math.nan}
        return out
    x = np.column_stack([np.ones(n), split.astype(float)])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    u = y - x @ beta
    z = x * u[:, None]
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    s = z.T @ z / n
    for k in range(1, lag + 1):
        g = z[k:].T @ z[:-k] / n
        s += (1 - k / (lag + 1)) * (g + g.T)
    q = np.linalg.inv(x.T @ x / n)
    v = q @ s @ q / n
    se = math.sqrt(float(v[1, 1])) if v[1, 1] > 0 else math.nan
    out |= {
        "diff_bp": round(float(beta[1]), 4),
        "diff_nw_t": round(float(beta[1]) / se, 4) if se > 0 else math.nan,
        "nw_lag": lag,
    }
    return out


def split_months(cal: Any) -> set[int]:
    """Month codes (year * 12 + month - 1) whose last calendar day is not a master session."""
    out: set[int] = set()
    for code in np.unique(cal.month).tolist():
        y, m = divmod(int(code), 12)
        last = date(y, m + 1, pycal.monthrange(y, m + 1)[1])
        if last not in cal.pos:
            out.add(int(code))
    return out


def instrument_step(bases: Mapping[str, Any], instrument: str) -> FloatArray:
    """Mark-to-mark long change of one instrument per session (NaN when any leg is unknown)."""
    legs = F.INSTRUMENTS[instrument]
    n = len(bases[legs[0][0]].r)
    out = np.zeros(n)
    ok = np.ones(n, dtype=bool)
    for b, f in legs:
        base = bases[b]
        ok &= base.has_mark & np.isfinite(base.r)
        out = out + f * np.nan_to_num(base.r)
    return np.where(ok, out, np.nan)


def cashday(
    held: Mapping[int, Sequence[Any]], bases: Mapping[str, Any], cal: Any, years: Sequence[int]
) -> dict[str, Any]:
    """CASHDAY-1 report row on the frozen 21-clock run (rulings C1-C3)."""
    split_codes = split_months(cal)
    rows: list[dict[str, Any]] = []
    for y in years:
        hs = [h for h in held[y] if h.cell.clock == "month_end"]
        if not hs:
            continue
        h = hs[0]
        c, m = h.cell, h.test
        step = instrument_step(bases, c.instrument)
        net = h.sign * c.gross - c.cost
        for i in np.flatnonzero(m):
            d = int(c.sp.d[i])
            path = {}
            for k in (-1, 0, 1, 2):
                j = d + k
                path[k] = h.sign * step[j] if 0 <= j < cal.n else math.nan
            rows.append(
                {
                    "year": int(y),
                    "split": int(cal.month[d]) in split_codes,
                    "net": float(net[i]),
                    "window": c.window,
                    **{f"step{k}": float(v) for k, v in path.items()},
                }
            )
    out: dict[str, Any] = {
        "cells_by_year": {
            str(y): next((h.cell.key for h in held[y] if h.cell.clock == "month_end"), None)
            for y in years
        },
        "split_months_in_data": len(split_codes),
    }
    periods = {"2013-2024": list(years), **F.periods_for(years)}
    for p, ys in periods.items():
        sel = [r for r in rows if r["year"] in ys]
        if not sel:
            continue
        sp = np.array([r["split"] for r in sel], dtype=bool)
        res: dict[str, Any] = {"per_event_net": nw_diff(np.array([r["net"] for r in sel]), sp)}
        for name, ks in (
            ("step_me_minus_1", (-1,)),
            ("w2_step_me", (0,)),
            ("step_me_plus_1_cash_day", (1,)),
            ("step_me_plus_2", (2,)),
            ("w4_me_to_me_plus_2", (1, 2)),
        ):
            v = np.array([sum(r[f"step{k}"] for k in ks) for r in sel])
            ok = np.isfinite(v)
            res[name] = nw_diff(v[ok], sp[ok])
        out[p] = res
    return out


# ------------------------------------------------------------------ outputs


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _finite(x: Any) -> Any:
    """Recursively replace non-finite floats by None (JSON-safe)."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_finite(v) for v in x]
    return x


def _row(
    cid: str, sample: str, metric: str, value: float, unit: str, *, n: int, code: str
) -> dict[str, Any]:
    v = float(value)
    if not math.isfinite(v):
        msg = f"{cid} {sample} {metric}: non-finite value"
        raise ValueError(msg)
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(v, 4),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": "L0 batch 51 screen S (Claude); rulings in L0/claude/b51s/REPORT.md",
    }


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows: OPXCLK-1 and CASHDAY-1 x development / validation; finite values only."""
    code = results["code_sha256"]
    rows: list[dict[str, Any]] = []
    o = results["opxclk1"]
    for period, sample in SAMPLES.items():
        s = o["book22"]["full"][period]
        n = s["sessions"]
        sub = o["opx_subbook"][period]
        metrics = (
            ("sharpe_annual", s["sharpe"], "ratio"),
            ("daily_net_nw_t", s["nw_t_lag10"], "t"),
            ("years_positive", float(s["years_positive"]), "years"),
            ("mean_daily_net_bp", s["mean_daily_net_bp"], "bp"),
            ("ex_month_end_sharpe", o["book22"]["ex_month_end"][period]["sharpe"], "ratio"),
            ("opx_subbook_net_bp", sub["net_bp"], "bp"),
            ("opx_subbook_pct_frozen_placebo", sub["pct_frozen_placebo"], "pct"),
            ("opx_subbook_minus_shifted_p90_bp", sub["net_bp"] - sub["shifted_p90_bp"], "bp"),
        )
        rows += [_row(TRIAL_OPX, sample, m, v, u, n=n, code=code) for m, v, u in metrics]
    c = results["cashday1"]
    for period, sample in SAMPLES.items():
        pe = c[period]["per_event_net"]
        w4 = c[period]["w4_me_to_me_plus_2"]
        n = pe["n_split"] + pe["n_normal"]
        metrics = (
            ("split_mean_net_bp", pe["mean_split_bp"], "bp"),
            ("normal_mean_net_bp", pe["mean_normal_bp"], "bp"),
            ("split_minus_normal_net_bp", pe["diff_bp"], "bp"),
            ("split_minus_normal_nw_t", pe["diff_nw_t"], "t"),
            ("w4_split_minus_normal_bp", w4["diff_bp"], "bp"),
            ("w4_split_minus_normal_nw_t", w4["diff_nw_t"], "t"),
        )
        rows += [_row(TRIAL_CASH, sample, m, v, u, n=n, code=code) for m, v, u in metrics]
    return rows


# ------------------------------------------------------------------ run


def run(cfg: Any, n_placebo: int = F.N_PLACEBO) -> dict[str, Any]:
    """Reproduction, the 22-clock book, both placebos, the gates and CASHDAY-1; write outputs."""
    inp = F.load_inputs(cfg)
    cal, years, slots = inp.cal, cfg.test_years, inp.slots
    per = F.periods_for(years)
    common = {"slots": slots, "years": years, "footprints": inp.footprints}

    # S2: reproduce CLOCKWF-1 with the frozen machine (21 clocks, untouched).
    base = F.run_machine(inp.clocks, inp.bases, cal, lag=F.PRIMARY_LAG, **common)
    base_stats = {p: F.period_stats(base.net["full"], cal, ys) for p, ys in per.items()}
    for p, want in EXPECTED.items():
        if p in base_stats and base_stats[p]["sharpe"] != want:
            msg = f"CLOCKWF-1 not reproduced: {p} {base_stats[p]['sharpe']} != {want}"
            raise RuntimeError(msg)

    # The 22-clock machine.
    opx = opx_clock(cal)
    real22 = {**inp.clocks, OPX: opx}
    main22 = run22(real22, inp.bases, cal, **common)
    book22 = {
        b: {p: F.period_stats(main22.net[b], cal, ys) for p, ys in per.items()} for b in main22.net
    }
    opx_sub = {p: period_sum(main22.opx_net, cal, ys) for p, ys in per.items()}

    # S8: shifted-Friday placebo.
    shifted: dict[str, dict[str, float]] = {}
    for k in SHIFTS_DAYS:
        r = run22({**inp.clocks, OPX: opx_clock(cal, k)}, inp.bases, cal, books=FULL, **common)
        shifted[f"minus_{k}d"] = {p: period_sum(r.opx_net, cal, ys) for p, ys in per.items()}

    # S7: frozen placebo (all 22 fake) and the reported OPX-only fake.
    pl_sub: dict[str, list[float]] = {p: [] for p in per}
    pl_only: dict[str, list[float]] = {p: [] for p in per}
    pl_full: dict[str, list[float]] = {p: [] for p in per}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = F.placebo_clocks(real22, cal, np.random.default_rng(F.SEED + k))
        shortfall += sf
        r = run22(fake, inp.bases, cal, books=FULL, **common)
        r_only = run22({**inp.clocks, OPX: fake[OPX]}, inp.bases, cal, books={}, **common)
        for p, ys in per.items():
            pl_sub[p].append(period_sum(r.opx_net, cal, ys))
            pl_only[p].append(period_sum(r_only.opx_net, cal, ys))
            pl_full[p].append(F.sharpe(r.net["full"][np.isin(cal.year, ys)]))
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)

    sub_out: dict[str, Any] = {}
    for p, ys in per.items():
        m = np.isin(cal.year, ys)
        sh = [shifted[f"minus_{k}d"][p] for k in SHIFTS_DAYS]
        sub_out[p] = {
            "net_bp": round(opx_sub[p], 4),
            "sharpe": round(F.sharpe(main22.opx_net[m]), 4),
            "active_sessions": int((np.abs(main22.opx_net[m]) > 1e-12).sum()),
            "pct_frozen_placebo": pct_rank(pl_sub[p], opx_sub[p]) if n_placebo else math.nan,
            "frozen_placebo_p90_bp": round(p90(pl_sub[p]), 4) if n_placebo else math.nan,
            "frozen_placebo_share_zero": round(float(np.mean(np.array(pl_sub[p]) == 0.0)), 4)
            if n_placebo
            else math.nan,
            "pct_opx_only_placebo": pct_rank(pl_only[p], opx_sub[p]) if n_placebo else math.nan,
            "opx_only_placebo_p90_bp": round(p90(pl_only[p]), 4) if n_placebo else math.nan,
            "shifted_bp": {
                f"minus_{k}d": round(v, 4) for k, v in zip(SHIFTS_DAYS, sh, strict=True)
            },
            "shifted_p90_bp": round(p90(sh), 4),
            "above_both_shifted": bool(opx_sub[p] > max(sh)),
        }
    full_pl = {
        p: {
            "percentile": pct_rank(pl_full[p], book22["full"][p]["sharpe"]),
            "p95": round(float(np.percentile(pl_full[p], 95)), 4),
        }
        for p in per
        if n_placebo
    }

    verdict: dict[str, Any] = {}
    if VAL in per:
        sv = sub_out[VAL]
        gates = {
            "g1_sharpe_ge_clockwf1": book22["full"][VAL]["sharpe"] >= base_stats[VAL]["sharpe"],
            "g2_opx_net_positive": sv["net_bp"] > 0,
            "g2_above_frozen_placebo_p90": bool(n_placebo)
            and opx_sub[VAL] > sv["frozen_placebo_p90_bp"],
            "g2_above_shifted_p90": opx_sub[VAL] > sv["shifted_p90_bp"],
            "g3_ex_month_end_ge_0.80": book22["ex_month_end"][VAL]["sharpe"] >= EX_ME_MIN,
        }
        verdict = {
            "gates": gates,
            "pass_this_build": all(gates.values()),
            "both_builds_agree": "judged at intake against screen T",
        }

    held_opx = {
        str(y): [
            {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_n": h.n_train,
                "relative_weight": round(h.weight, 4),
                "test_events": int(h.test.sum()),
            }
            for h in main22.held[y]
            if h.cell.clock == OPX
        ]
        for y in years
    }
    me_of = month_end_of(cal)
    used = np.zeros(cal.n, dtype=bool)
    for c in inp.clocks.values():
        used[c.d] = True
    results: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-10_b51_ruleflows.md",
        "screen": "S",
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine": {"file": "b42_recon/clockwf1_frozen.py", "sha256": FROZEN_SHA256},
        "rulings_frozen": list(F.RULINGS),
        "rulings_b51s": list(RULINGS_B51S),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "n_placebo": n_placebo,
            "shift_days": list(SHIFTS_DAYS),
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": cfg.data_end.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_defined_21": len(F.build_cells(inp.clocks, inp.bases, cal.n, slots)),
            "cells_defined_22": len(build_cells22(real22, inp.bases, cal, slots)),
        },
        "baseline_clockwf1": {
            "expected_sharpe": EXPECTED,
            "periods": base_stats,
        },
        "opx_clock": {
            "events_all": len(opx.d),
            "events_2013_2024": int(np.isin(cal.year[opx.d], list(range(2013, 2025))).sum()),
            "per_year": {str(y): int((cal.year[opx.d] == y).sum()) for y in years},
            "on_a_clockwf1_clock_day": int(used[opx.d].sum()),
            "sessions_before_month_end": {
                str(k): v for k, v in sorted(Counter((me_of[opx.d] - opx.d).tolist()).items())
            },
            "weekday": {str(k): v for k, v in sorted(Counter(cal.weekday[opx.d].tolist()).items())},
        },
        "opxclk1": {
            "book22": book22,
            "years": {
                str(y): {
                    "net_bp_full": round(float(main22.net["full"][cal.year == y].sum()), 2),
                    "sharpe_full": round(F.sharpe(main22.net["full"][cal.year == y]), 3),
                    "net_bp_opx_subbook": round(float(main22.opx_net[cal.year == y].sum()), 2),
                    "n_cells": len(main22.held[y]),
                }
                for y in years
            },
            "opx_cells_held": held_opx,
            "opx_subbook": sub_out,
            "full_book_frozen_placebo": full_pl,
            "placebo_fake_dates_off_weekday": shortfall,
            "opx_windows_overlapping_month_end": overlap_count(main22, inp.clocks, cal, slots),
            "opx_best_training_cell": opx_training(
                build_cells22(real22, inp.bases, cal, slots), cal, years
            ),
            "verdict": verdict,
        },
        "cashday1": cashday(base.held, inp.bases, cal, years),
    }
    results = _finite(results)
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    rows = trial_rows(results)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; later years refused), ``--placebo``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="e.g. 2013-2024 (default)")
    ap.add_argument("--placebo", type=int, default=F.N_PLACEBO)
    args = ap.parse_args(argv)
    years = F.parse_years(args.test_years) if args.test_years else None
    cfg = make_config(years)
    res = run(cfg, args.placebo)
    o = res["opxclk1"]
    show = {
        "clockwf1": {p: res["baseline_clockwf1"]["periods"][p]["sharpe"] for p in (DEV, VAL)},
        "book22": {
            p: {
                k: o["book22"]["full"][p][k]
                for k in ("sharpe", "nw_t_lag10", "years_positive", "mean_daily_net_bp")
            }
            for p in (DEV, VAL)
        },
        "ex_month_end": {p: o["book22"]["ex_month_end"][p]["sharpe"] for p in (DEV, VAL)},
        "opx_subbook": o["opx_subbook"],
        "opx_cells_held": {y: [c["cell"] for c in v] for y, v in o["opx_cells_held"].items()},
        "verdict": o["verdict"],
        "latest_date_loaded": max(F.LOADED.values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
