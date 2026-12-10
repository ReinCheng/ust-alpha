"""CLOCKEB-1 screen A: the frozen CLOCKWF-1 machine with empirical-Bayes cell weights (batch 49).

Binding text: card CLOCKEB-1 of ``research/signals/L0/batch_2026-12-10_b49_advisers.md``; the
rulings are in ``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (its sha256 is
checked) for calendars, clocks, cells, costs, the walk-forward split, the OPS-1 footprint, the
netted ledger, the statistics and the seal guard. Only the selection changes: per clock, a
positive-part James-Stein factor shrinks every cell's training mean, and all cells whose shrunk
mean is positive and whose training halves agree are weighted by shrunk mean / squared standard
error, scaled to one unit of training risk per clock. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b49a/run_b49a.py

Test years 2013-2024 only; nothing dated 2025-01-01 or later is read. Outputs (aggregates only, no
price level, no cost parameter): ``results.json`` and ``trials.jsonl``.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def _load_frozen() -> ModuleType:
    if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
        msg = f"{FROZEN_PATH.name} does not match the frozen sha256"
        raise ImportError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b49a", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = _load_frozen()

CARD: Final = "CLOCKEB-1"
CANDIDATE: Final = "CLOCKEB-1/H1/b49a"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_OF: Final = {"2013-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
INFO: Final = "2013-2018"
# CLOCKWF-1 as frozen (clockwf1_frozen_results.json); the run stops if it does not reproduce
WF_EXPECTED: Final = {"2013-2018": 0.5792, "2019-2024": 1.0405}
PASS_SHARPE: Final = {"2013-2018": 0.68, "2019-2024": 1.19}
PASS_T: Final = 2.5
MIN_K: Final = 3  # James-Stein needs at least three means
FULL: Final = {"full": frozenset[str]()}


# ------------------------------------------------------------------ shrinkage and weights


def nw_se(x: FloatArray) -> float:
    """Newey-West standard error of the mean, automatic lag floor(4 (n/100)^(2/9)).

    The same estimator as ``desk_cost.nw_t`` (so mean / se is the frozen training t); NaN under 10
    observations or when the long-run variance is not positive.
    """
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s / n) if s > 0 else math.nan


def js_factor(t: FloatArray) -> float:
    """Positive-part James-Stein factor max(0, 1 - (K - 2) / sum t^2); 0 when K < 3."""
    k = len(t)
    if k < MIN_K:
        return 0.0
    ss = float(np.sum(np.square(t)))
    return max(0.0, 1.0 - (k - 2) / ss) if ss > 0 else 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class CellStat:
    """Training statistics of one cell of one clock for one test year."""

    cell: Any  # frozen Cell
    sign: int
    m: float
    se: float
    t: float
    sd: float
    halves_agree: bool
    train: BoolArray
    n_train: int


def cell_stat(cell: Any, cal: Any, year: int) -> CellStat | None:
    """Training figures of ``cell`` for test ``year`` (None below 30 events or with no error)."""
    if len(cell.valid) == 0:
        return None
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    train = cell.valid & (exit_year < year)
    n = int(train.sum())
    if n < F.MIN_TRAIN:
        return None
    gross, cost = cell.gross[train], cell.cost[train]
    sign = 1 if float(gross.mean()) >= 0 else -1
    x = sign * gross - cost
    m = float(x.mean())
    se = nw_se(x)
    if not (math.isfinite(se) and se > 0):
        return None
    h = n // 2
    m1, m2 = float(x[:h].mean()), float(x[h:].mean())
    return CellStat(
        cell=cell,
        sign=sign,
        m=m,
        se=se,
        t=m / se,
        sd=float(x.std(ddof=1)),
        halves_agree=(m1 > 0 and m2 > 0) or (m1 < 0 and m2 < 0),
        train=train,
        n_train=n,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockFit:
    """One clock's shrinkage for one test year."""

    clock: str
    k: int
    b: float
    held: list[Any]  # frozen Held, weight = one unit of training risk for the clock


def clock_weights(stats: Sequence[CellStat], n_events: int) -> tuple[float, list[float]]:
    """James-Stein factor and per-cell weights scaled to one unit of training risk per event.

    ``stats`` are the K cells of one clock (same events, index-aligned arrays of ``n_events``).
    Weight u_k = B m_k / s_k^2 for cells with B m_k > 0 and agreeing halves, else 0; then u is
    divided by the sample sd of the clock's training per-event net sum_k u_k x_k.
    """
    t = np.array([s.t for s in stats], dtype=float)
    b = js_factor(t)
    u = [b * s.m / s.se**2 if (b > 0 and b * s.m > 0 and s.halves_agree) else 0.0 for s in stats]
    if not any(u):
        return b, u
    book = np.zeros(n_events)
    used = np.zeros(n_events, dtype=bool)
    for s, w in zip(stats, u, strict=True):
        if w == 0.0:
            continue
        x = s.sign * s.cell.gross - s.cell.cost
        book[s.train] += w * x[s.train]
        used |= s.train
    sd = float(book[used].std(ddof=1)) if used.sum() > 1 else 0.0
    if not (math.isfinite(sd) and sd > 0):
        return b, [0.0] * len(u)
    return b, [w / sd for w in u]


def max_exposure(intervals: Sequence[tuple[IntArray, IntArray, float]]) -> float:
    """Most summed |weight| x open events at one time, over (entry_t, exit_t, weight) groups."""
    entry = np.concatenate([e for e, _, _ in intervals]) if intervals else np.zeros(0)
    if len(entry) == 0:
        return 0.0
    exit_ = np.concatenate([x for _, x, _ in intervals])
    w = np.concatenate([np.full(len(e), abs(v)) for e, _, v in intervals])
    at = entry[:, None]
    open_at = (entry[None, :] <= at) & (exit_[None, :] > at)
    return float((open_at * w[None, :]).sum(axis=1).max())


def select_year_eb(
    cells: Sequence[Any], cal: Any, year: int, footprints: Sequence[tuple[int, int]] = ()
) -> tuple[list[Any], list[ClockFit]]:
    """Weighted cells of test ``year`` (frozen ``Held``) and each clock's fit, one scale a year."""
    by_clock: dict[str, list[Any]] = {}
    for c in cells:
        by_clock.setdefault(c.clock, []).append(c)
    fits: list[ClockFit] = []
    excl: dict[int, BoolArray] = {}
    for clock in F.CLOCKS:
        stats = [s for c in by_clock.get(clock, []) if (s := cell_stat(c, cal, year)) is not None]
        if not stats:
            continue
        n_events = len(stats[0].cell.valid)
        b, w = clock_weights(stats, n_events)
        held: list[Any] = []
        for s, wk in zip(stats, w, strict=True):
            if wk == 0.0:
                continue
            c = s.cell
            entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
            test = c.valid & (entry_year == year)
            if c.instrument != "PACK" and footprints:
                key = id(c.sp)
                if key not in excl:
                    excl[key] = F.ops_excluded(c.sp, footprints)
                test = test & ~excl[key]
            conc = max(F.max_concurrency(c.sp.entry_t[test], c.sp.exit_t[test]), 1)
            held.append(
                F.Held(
                    cell=c,
                    year=year,
                    sign=s.sign,
                    t=s.t,
                    n_train=s.n_train,
                    sd=s.sd,
                    conc=conc,
                    weight=wk,
                    test=test,
                )
            )
        fits.append(ClockFit(clock=clock, k=len(stats), b=b, held=held))
    return scale_year(fits)


def scale_year(fits: Sequence[ClockFit]) -> tuple[list[Any], list[ClockFit]]:
    """One common scale: the most exposed clock holds exactly one unit of summed |DV01|."""
    exposure = {
        f.clock: max_exposure(
            [
                (h.cell.sp.entry_t[h.test], h.cell.sp.exit_t[h.test], h.weight)
                for h in f.held
                if h.test.any()
            ]
        )
        for f in fits
    }
    live = [e for e in exposure.values() if e > 0]
    r = 1.0 / max(live) if live else 0.0
    out_fits = [replace(f, held=[replace(h, weight=h.weight * r) for h in f.held]) for f in fits]
    held = [h for f in out_fits for h in f.held]
    return held, out_fits


# ------------------------------------------------------------------ book


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Held cells, clock fits and the daily net of one run."""

    held: dict[int, list[Any]]
    fits: dict[int, list[ClockFit]]
    net: FloatArray


def run_eb(inp: Any, years: Sequence[int]) -> Book:
    """CLOCKEB-1: cells, shrinkage selection, one scale a year, frozen netted ledger."""
    cal = inp.cal
    cells = F.build_cells(inp.clocks, inp.bases, cal.n, inp.slots)
    held: dict[int, list[Any]] = {}
    fits: dict[int, list[ClockFit]] = {}
    for y in years:
        held[y], fits[y] = select_year_eb(cells, cal, y, inp.footprints)
    every = [h for hs in held.values() for h in hs]
    gross, cost = F.ledger([inp.bases[b] for b in F.BASES], F.book_legs(every), cal.n, inp.slots)
    return Book(held=held, fits=fits, net=gross - cost)


def cells_per_clock(fits: Mapping[int, Sequence[ClockFit]], years: Sequence[int]) -> dict[str, Any]:
    """Average weighted cells per clock and shrinkage summaries over ``years``."""
    counts = [len(f.held) for y in years for f in fits[y]]
    holding = [n for n in counts if n > 0]
    all_clock_years = len(F.CLOCKS) * len(years)
    with_k = [f for y in years for f in fits[y]]
    return {
        "clock_years_holding": len(holding),
        "clock_years_total": all_clock_years,
        "avg_cells_per_holding_clock": round(float(np.mean(holding)), 3) if holding else 0.0,
        "avg_cells_per_clock_all": round(sum(holding) / all_clock_years, 3),
        "clock_years_with_k_ge_3": sum(f.k >= MIN_K for f in with_k),
        "clock_years_with_k_1_or_2": sum(0 < f.k < MIN_K for f in with_k),
        "avg_k": round(float(np.mean([f.k for f in with_k])), 2) if with_k else 0.0,
        "avg_b_c": round(float(np.mean([f.b for f in with_k if f.k >= MIN_K])), 4)
        if with_k
        else 0.0,
        "clock_years_b_zero": sum(f.b == 0.0 for f in with_k if f.k >= MIN_K),
    }


def wf_cells_per_clock(held: Mapping[int, Sequence[Any]], years: Sequence[int]) -> dict[str, Any]:
    """CLOCKWF-1 holds at most one cell per clock: counts in the same shape."""
    n = sum(len(held[y]) for y in years)
    all_clock_years = len(F.CLOCKS) * len(years)
    return {
        "clock_years_holding": n,
        "clock_years_total": all_clock_years,
        "avg_cells_per_holding_clock": 1.0 if n else 0.0,
        "avg_cells_per_clock_all": round(n / all_clock_years, 3),
    }


# ------------------------------------------------------------------ run


def make_config(test_years: Sequence[int] | None = None) -> Any:
    """Frozen default configuration; any test year after 2024 is refused before any read."""
    years = tuple(sorted(set(test_years))) if test_years else TEST_YEARS
    if years[-1] > F.LAST_SEALED_YEAR:
        msg = f"test year {years[-1]} is after {F.LAST_SEALED_YEAR}: sealed (clock family spent)"
        raise ValueError(msg)
    return F.make_config(years, post_pass=False)


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _round(x: float, nd: int = 4) -> float:
    return round(float(x), nd)


def run(test_years: Sequence[int] | None = None) -> dict[str, Any]:
    """Reproduce CLOCKWF-1, run CLOCKEB-1, write ``results.json`` and ``trials.jsonl``."""
    cfg = make_config(test_years)
    if cfg.data_end.isoformat() != "2024-12-31" or cfg.post_pass:
        msg = "screen A reads through 2024-12-31 only"
        raise F.SealError(msg)
    inp = F.load_inputs(cfg)
    cal = inp.cal
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books=FULL,
    )
    wf_net = wf.net["full"]
    for p, expected in WF_EXPECTED.items():
        got = _round(F.sharpe(wf_net[np.isin(cal.year, PERIODS[p])]))
        if got != expected:
            msg = f"CLOCKWF-1 {p} Sharpe {got} does not reproduce the frozen {expected}"
            raise RuntimeError(msg)
    eb = run_eb(inp, TEST_YEARS)
    periods: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        m = np.isin(cal.year, ys)
        periods[p] = {
            "CLOCKEB-1": F.period_stats(eb.net, cal, ys) | {"cells": cells_per_clock(eb.fits, ys)},
            "CLOCKWF-1": F.period_stats(wf_net, cal, ys)
            | {"cells": wf_cells_per_clock(wf.held, ys)},
            "daily_corr": _round(float(np.corrcoef(eb.net[m], wf_net[m])[0, 1])),
        }
    dec, inf = periods[DECISION]["CLOCKEB-1"], periods[INFO]["CLOCKEB-1"]
    gates = {
        "sharpe_2013_2018_ge_0.68": inf["sharpe"] >= PASS_SHARPE[INFO],
        "sharpe_2019_2024_ge_1.19": dec["sharpe"] >= PASS_SHARPE[DECISION],
        "nw_t_2019_2024_ge_2.5": dec["nw_t_lag10"] >= PASS_T,
    }
    years_out = {
        str(y): {
            "sharpe_eb": _round(F.sharpe(eb.net[cal.year == y]), 3),
            "sharpe_wf": _round(F.sharpe(wf_net[cal.year == y]), 3),
            "net_bp_eb": _round(float(eb.net[cal.year == y].sum()), 2),
            "net_bp_wf": _round(float(wf_net[cal.year == y].sum()), 2),
            "clocks_holding_eb": sum(bool(f.held) for f in eb.fits[y]),
            "cells_weighted_eb": len(eb.held[y]),
            "cells_held_wf": len(wf.held[y]),
            "clocks": {
                f.clock: {
                    "k": f.k,
                    "b_c": _round(f.b),
                    "cells_weighted": len(f.held),
                    "clock_weight_sum": _round(sum(h.weight for h in f.held)),
                }
                for f in eb.fits[y]
            },
        }
        for y in TEST_YEARS
    }
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA,
        "config": {
            "test_years": list(TEST_YEARS),
            "decision": DECISION,
            "data_end": cfg.data_end.isoformat(),
            "training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "min_train_events": F.MIN_TRAIN,
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": cfg.data_end.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_defined": len(F.build_cells(inp.clocks, inp.bases, cal.n, inp.slots)),
        },
        "clockwf1_reproduced": dict(WF_EXPECTED),
        "periods": periods,
        "years": years_out,
        "verdict": {
            "gates": gates,
            "pass_this_build": all(gates.values()),
            "both_builds_agree": "pending reconciliation with screen B",
        },
    }
    if max(F.LOADED.values()) > "2024-12-31":
        msg = "seal breached"
        raise F.SealError(msg)
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 49 screen A (Claude), CLOCKEB-1; rulings in L0/claude/b49a/REPORT.md"
    for p, sample in SAMPLE_OF.items():
        eb, wf = res["periods"][p]["CLOCKEB-1"], res["periods"][p]["CLOCKWF-1"]
        metrics: list[tuple[str, float, str]] = [
            ("sharpe", eb["sharpe"], "ratio"),
            ("nw_t_lag10", eb["nw_t_lag10"], "t"),
            ("mean_bp_per_session", eb["mean_daily_net_bp"], "bp"),
            ("years_positive", eb["years_positive"], "count"),
            ("avg_cells_per_holding_clock", eb["cells"]["avg_cells_per_holding_clock"], "count"),
            ("clockwf1_sharpe", wf["sharpe"], "ratio"),
            ("clockwf1_nw_t_lag10", wf["nw_t_lag10"], "t"),
            ("corr_clockwf1_daily", res["periods"][p]["daily_corr"], "ratio"),
        ]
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
                    "n_obs": int(eb["sessions"]),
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


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; later years are refused)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="only 2013-2024 (later years are sealed)")
    args = ap.parse_args(argv)
    years = F.parse_years(args.test_years) if args.test_years else None
    if years is not None and tuple(years) != TEST_YEARS:
        make_config(years)  # refuses sealed years before any read
        msg = "the screen runs the full 2013-2024 walk-forward only"
        raise ValueError(msg)
    res = run(years)
    show = {
        "periods": {
            p: {
                b: {
                    k: st[b][k]
                    for k in ("sharpe", "nw_t_lag10", "years_positive", "cells")
                    if k in st[b]
                }
                for b in ("CLOCKEB-1", "CLOCKWF-1")
            }
            | {"daily_corr": st["daily_corr"]}
            for p, st in res["periods"].items()
        },
        "verdict": res["verdict"],
        "latest_date_loaded": max(F.LOADED.values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
