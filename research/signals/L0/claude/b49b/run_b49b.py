"""L0 batch 49, screen B: CLOCKEB-1 (empirical-Bayes cell weights) on the frozen CLOCKWF-1 machine.

Binding text: card CLOCKEB-1 of ``research/signals/L0/batch_2026-12-10_b49_advisers.md``; rulings
E0-E9 in ``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (sha256 checked);
only the per-clock selection and sizing are new. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b49b/run_b49b.py

Test years 2013-2024; every input is cut at 2024-12-31 (the frozen readers' seal). Writes
``results.json`` and ``trials.jsonl`` here. Aggregates only: no price level, no ledger, no cost
parameter.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt

type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA_PREFIX: Final = "8a0b623d"
CARD: Final = "CLOCKEB-1"
CANDIDATE: Final = "CLOCKEB-1/H1/b49b"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
MIN_TRAIN: Final = 30
REPRO: Final[dict[str, float]] = {"2013-2018": 0.5792, "2019-2024": 1.0405}
PASS_DEV_SHARPE: Final = 0.68  # CLOCKWF-1 0.58 + 0.10
PASS_VAL_SHARPE: Final = 1.19  # CLOCKWF-1 1.04 + 0.15
PASS_VAL_T: Final = 2.5
SAMPLES: Final = {"2013-2018": "development", "2019-2024": "validation"}


def load_frozen(path: Path = FROZEN_PATH) -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its sha256 against the batch file.

    Raises:
        ValueError: the file's hash does not start with the registered prefix.
        ImportError: the file cannot be loaded.
    """
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if not digest.startswith(FROZEN_SHA_PREFIX):
        msg = f"frozen machine hash {digest[:8]} != registered {FROZEN_SHA_PREFIX}"
        raise ValueError(msg)
    name = "clockwf1_frozen_b49b"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = load_frozen()


# ------------------------------------------------------------------ pure statistics


def nw_se(x: FloatArray) -> float:
    """Newey-West (Bartlett) standard error of the mean, automatic lag floor(4 (n/100)^(2/9)).

    The same estimator as ``desk_cost.nw_t`` (mean / this = that t). NaN under 10 observations or
    zero long-run variance.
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
    """Positive-part James-Stein factor max(0, 1 - (K - 2) / sum t^2), capped at 1 (ruling E3)."""
    k = len(t)
    if k <= 2:
        return 1.0
    ss = float(np.sum(np.square(t)))
    if ss <= 0:
        return 0.0
    return min(1.0, max(0.0, 1.0 - (k - 2) / ss))


@dataclass(frozen=True, slots=True, kw_only=True)
class CellStat:
    """Training statistics of one cell (ruling E2): direction, mean net, NW se, t, halves rule."""

    sign: int
    m: float
    se: float
    t: float
    sd: float
    n: int
    halves_ok: bool
    net: FloatArray


def cell_stat(gross: FloatArray, cost: FloatArray) -> CellStat:
    """Statistics of one cell's training events (time order), net in its training direction."""
    sign = 1 if float(gross.mean()) >= 0 else -1
    net = sign * gross - cost
    h = len(net) // 2
    halves_ok = float(net[:h].mean()) > 0 and float(net[h:].mean()) > 0
    m = float(net.mean())
    se = nw_se(net)
    t = m / se if math.isfinite(se) and se > 0 else math.nan
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    return CellStat(sign=sign, m=m, se=se, t=t, sd=sd, n=len(net), halves_ok=halves_ok, net=net)


def eb_raw_weights(stats: Sequence[CellStat]) -> tuple[float, FloatArray]:
    """James-Stein factor of a clock and raw weights m~ / s^2 (0 where the cell is not kept).

    A cell is kept when m~ = B m > 0 and both training halves have a positive net mean (E4).
    """
    t = np.array([s.t for s in stats], dtype=float)
    b = js_factor(t)
    w = np.zeros(len(stats))
    for i, s in enumerate(stats):
        mt = b * s.m
        if mt > 0 and s.halves_ok:
            w[i] = mt / s.se**2
    return b, w


def clock_training_sd(
    nets: Sequence[FloatArray], masks: Sequence[BoolArray], w: FloatArray
) -> float:
    """Sd per event of the clock's training book sum_k w_k net_kj (ruling E5).

    ``masks[k]`` marks the clock's events in cell k's training set; ``nets[k]`` holds that cell's
    training nets in event order. Events outside every kept cell's training set are left out.
    """
    n_ev = len(masks[0])
    book = np.zeros(n_ev)
    any_train = np.zeros(n_ev, dtype=bool)
    for net, mask, wk in zip(nets, masks, w, strict=True):
        if wk == 0:
            continue
        book[mask] += wk * net
        any_train |= mask
    x = book[any_train]
    return float(x.std(ddof=1)) if len(x) > 1 else math.nan


def max_load(entry_t: IntArray, exit_t: IntArray, weight: FloatArray) -> float:
    """Most summed weight of intervals [entry, exit) open at one time (checked at each entry)."""
    if len(entry_t) == 0:
        return 0.0
    e = entry_t[:, None]
    open_at = (entry_t[None, :] <= e) & (exit_t[None, :] > e)
    return float((open_at * weight[None, :]).sum(axis=1).max())


# ------------------------------------------------------------------ walk-forward selection


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockYear:
    """One clock in one test year: K, the James-Stein factor and the held cells (unit risk)."""

    clock: str
    k: int
    b: float
    held: list[Any]  # frozen Held records, weight = unit-risk weight u_k before the year scale
    load: float  # A_c: most summed absolute DV01 at one time with weights |u_k|


def select_clock(
    cells: Sequence[Any],
    cal: Any,
    year: int,
    footprints: Sequence[tuple[int, int]],
    excl_cache: dict[int, BoolArray],
) -> ClockYear:
    """CLOCKEB-1 selection of one clock's cells for test ``year`` (training ended before it)."""
    clock = cells[0].clock
    exit_year: dict[int, IntArray] = {}
    stats: list[CellStat] = []
    kept_cells: list[Any] = []
    masks: list[BoolArray] = []
    for c in cells:
        if len(c.valid) == 0:
            continue
        key = id(c.sp)
        if key not in exit_year:
            exit_year[key] = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
        train = c.valid & (exit_year[key] < year)
        if int(train.sum()) < MIN_TRAIN:
            continue
        s = cell_stat(c.gross[train], c.cost[train])
        if not (math.isfinite(s.t) and s.se > 0):
            continue
        stats.append(s)
        kept_cells.append(c)
        masks.append(train)
    if not stats:
        return ClockYear(clock=clock, k=0, b=math.nan, held=[], load=0.0)
    b, w = eb_raw_weights(stats)
    if not (w > 0).any():
        return ClockYear(clock=clock, k=len(stats), b=b, held=[], load=0.0)
    sig = clock_training_sd([s.net for s in stats], masks, w)
    u = w / sig
    held: list[Any] = []
    ent: list[IntArray] = []
    ext: list[IntArray] = []
    wts: list[FloatArray] = []
    for c, s, uk in zip(kept_cells, stats, u, strict=True):
        if uk <= 0:
            continue
        entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument != "PACK" and footprints:
            key = id(c.sp)
            if key not in excl_cache:
                excl_cache[key] = F.ops_excluded(c.sp, footprints)
            test = test & ~excl_cache[key]
        ent.append(c.sp.entry_t[test])
        ext.append(c.sp.exit_t[test])
        wts.append(np.full(int(test.sum()), float(uk)))
        held.append(
            F.Held(
                cell=c,
                year=year,
                sign=s.sign,
                t=s.t,
                n_train=s.n,
                sd=s.sd,
                conc=0,
                weight=float(uk),
                test=test,
            )
        )
    load = max_load(np.concatenate(ent), np.concatenate(ext), np.concatenate(wts))
    load = max(load, float(u.max()))
    return ClockYear(clock=clock, k=len(stats), b=b, held=held, load=load)


def scale_year(clock_years: Sequence[ClockYear]) -> tuple[float, list[Any]]:
    """One scale r_Y = min over holding clocks of 1 / A_c; final weight = r_Y u_k (ruling E6)."""
    loads = [cy.load for cy in clock_years if cy.held]
    if not loads:
        return math.nan, []
    r = min(1.0 / a for a in loads)
    out = [replace(h, weight=r * h.weight) for cy in clock_years for h in cy.held]
    return r, out


def select_year_eb(
    cells: Sequence[Any], cal: Any, year: int, footprints: Sequence[tuple[int, int]]
) -> tuple[list[ClockYear], list[Any]]:
    """Every clock's CLOCKEB-1 selection for test ``year`` and the scaled held cells."""
    by_clock: dict[str, list[Any]] = {}
    for c in cells:
        by_clock.setdefault(c.clock, []).append(c)
    cache: dict[int, BoolArray] = {}
    cys = [
        select_clock(by_clock[name], cal, year, footprints, cache)
        for name in F.CLOCKS
        if name in by_clock
    ]
    _, held = scale_year(cys)
    return cys, held


@dataclass(frozen=True, slots=True, kw_only=True)
class EBMachine:
    """CLOCKEB-1 run: per-year clock selections, held cells and the netted daily books."""

    clock_years: dict[int, list[ClockYear]]
    held: dict[int, list[Any]]
    net: dict[str, FloatArray]


def run_eb(inp: Any, years: Sequence[int]) -> EBMachine:
    """CLOCKEB-1 on the frozen inputs: walk-forward selection, sizing and frozen netted ledger."""
    cal = inp.cal
    cells = F.build_cells(inp.clocks, inp.bases, cal.n, inp.slots)
    cys: dict[int, list[ClockYear]] = {}
    held: dict[int, list[Any]] = {}
    for y in years:
        cys[y], held[y] = select_year_eb(cells, cal, y, inp.footprints)
    every = [h for hs in held.values() for h in hs]
    base_list = [inp.bases[b] for b in F.BASES]
    net: dict[str, FloatArray] = {}
    for book, drop in F.BOOKS.items():
        gross, cost = F.ledger(base_list, F.book_legs(every, drop), cal.n, inp.slots)
        net[book] = gross - cost
    return EBMachine(clock_years=cys, held=held, net=net)


# ------------------------------------------------------------------ outputs


def check_years(years: Sequence[int]) -> tuple[int, ...]:
    """Refuse any test year outside 2013-2024 before anything is read (seal, ruling E1).

    Raises:
        ValueError: a year after 2024 or before 2013, or no year.
    """
    ys = tuple(sorted(set(years)))
    if not ys:
        msg = "no test year"
        raise ValueError(msg)
    if ys[-1] > SEAL_END.year:
        msg = f"test year {ys[-1]} is sealed (data from 2025-01-01 is never read here)"
        raise ValueError(msg)
    if ys[0] < TEST_YEARS[0]:
        msg = f"test years start in {TEST_YEARS[0]}; got {ys[0]}"
        raise ValueError(msg)
    return ys


def assert_sealed(loaded: Mapping[str, str]) -> None:
    """Raise ``ValueError`` when any input's latest loaded date is after 2024-12-31."""
    late = {k: v for k, v in loaded.items() if v > SEAL_END.isoformat()}
    if late or not loaded:
        msg = f"seal breached or nothing recorded: {late}"
        raise ValueError(msg)


def cells_summary(eb: EBMachine, years: Sequence[int]) -> dict[str, Any]:
    """Average cells with weight per clock-year, K and B_c by clock and year."""
    n_clocks = len(F.CLOCKS)
    counts = [len(cy.held) for y in years for cy in eb.clock_years[y]]
    counts += [0] * (n_clocks * len(years) - len(counts))
    holding = [c for c in counts if c > 0]
    per_year = {
        str(y): {
            "cells_held": sum(len(cy.held) for cy in eb.clock_years[y]),
            "clocks_holding": sum(bool(cy.held) for cy in eb.clock_years[y]),
            "clocks_b_zero": sum(cy.k > 0 and cy.b == 0 for cy in eb.clock_years[y]),
        }
        for y in years
    }
    by_clock = {
        cy.clock: {
            str(y): {
                "K": cy2.k,
                "B": round(cy2.b, 4) if math.isfinite(cy2.b) else None,
                "cells": len(cy2.held),
            }
            for y in years
            for cy2 in eb.clock_years[y]
            if cy2.clock == cy.clock
        }
        for cy in eb.clock_years[years[-1]]
    }
    return {
        "avg_cells_per_clock_year_all21": round(float(np.mean(counts)), 3),
        "avg_cells_per_holding_clock_year": round(float(np.mean(holding)), 3) if holding else 0.0,
        "clock_years": len(counts),
        "holding_clock_years": len(holding),
        "per_year": per_year,
        "by_clock": by_clock,
    }


def periods(net: Mapping[str, FloatArray], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics of every book."""
    per = F.periods_for(years)
    return {b: {p: F.period_stats(x, cal, ys) for p, ys in per.items()} for b, x in net.items()}


def by_year(net: Mapping[str, FloatArray], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Full-book Sharpe and summed net (bp per USD 3k DV01 unit) per test year."""
    x = net["full"]
    return {
        str(y): {
            "sharpe": round(F.sharpe(x[cal.year == y]), 3),
            "net_bp": round(float(x[cal.year == y].sum()), 2),
        }
        for y in years
    }


def verdict(full: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Batch-49 pass rule for CLOCKEB-1 (ruling E8)."""
    dev, val = full["2013-2018"], full["2019-2024"]
    gates = {
        "dev_sharpe_ge_0.68": dev["sharpe"] >= PASS_DEV_SHARPE,
        "val_sharpe_ge_1.19": val["sharpe"] >= PASS_VAL_SHARPE,
        "val_nw_t_ge_2.5": val["nw_t_lag10"] >= PASS_VAL_T,
    }
    return {"gates": gates, "pass": all(gates.values())}


def trial_rows(
    full: Mapping[str, Mapping[str, Any]], cells: Mapping[str, Any], code: str
) -> list[dict[str, Any]]:
    """``trials.jsonl`` rows of the CLOCKEB-1 full book (finite values only)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 49 screen B (Claude); rulings in L0/claude/b49b/REPORT.md; CLOCKEB-1"
    for period, sample in SAMPLES.items():
        st = full[period]
        ys = range(int(period[:4]), int(period[5:]) + 1)
        cnt = [cells["per_year"][str(y)]["cells_held"] for y in ys]
        metrics = (
            ("sharpe_annual", st["sharpe"], "ratio"),
            ("nw_t_lag10", st["nw_t_lag10"], "t"),
            ("nw_t_auto", st["nw_t_auto"], "t"),
            ("mean_daily_net_bp", st["mean_daily_net_bp"], "bp"),
            ("years_positive", float(st["years_positive"]), "count"),
            ("avg_cells_per_clock", float(np.mean(cnt)) / len(F.CLOCKS), "count"),
        )
        for metric, value, unit in metrics:
            v = float(value)
            if not math.isfinite(v):
                msg = f"non-finite {metric}"
                raise ValueError(msg)
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": round(v, 6),
                    "unit": unit,
                    "n_obs": int(st["sessions"]),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": note,
                }
            )
    return rows


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run(years: Sequence[int] = TEST_YEARS) -> dict[str, Any]:
    """Reproduce CLOCKWF-1, run CLOCKEB-1, write ``results.json`` and ``trials.jsonl``."""
    ys = check_years(years)
    cfg = F.make_config(ys, post_pass=False)
    if cfg.data_end != SEAL_END or cfg.post_pass:
        msg = "the frozen config must stop at 2024-12-31"
        raise ValueError(msg)
    inp = F.load_inputs(cfg)
    assert_sealed(F.LOADED)
    cal = inp.cal
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=ys,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
    )
    wf_per = periods(wf.net, cal, ys)
    if ys == TEST_YEARS:
        got = {p: wf_per["full"][p]["sharpe"] for p in REPRO}
        if any(abs(got[p] - REPRO[p]) > 5e-5 for p in REPRO):
            msg = f"CLOCKWF-1 not reproduced: {got} != {REPRO}"
            raise ValueError(msg)
    eb = run_eb(inp, ys)
    eb_per = periods(eb.net, cal, ys)
    cells = cells_summary(eb, ys)
    code = code_hash()
    wf_cells = [len(wf.held[y]) for y in ys]
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code,
        "frozen_machine_sha256": F.code_hash(),
        "config": {
            "test_years": list(ys),
            "data_end": cfg.data_end.isoformat(),
            "training_lag": "auto",
            "book_nw_lag": F.BOOK_NW_LAG,
            "min_train": MIN_TRAIN,
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": SEAL_END.isoformat()},
        "clockwf1_reproduction": {
            "periods": wf_per,
            "by_year": by_year(wf.net, cal, ys),
            "avg_cells_per_clock_year_all21": round(sum(wf_cells) / (21 * len(ys)), 3),
        },
        "clockeb1": {
            "periods": eb_per,
            "by_year": by_year(eb.net, cal, ys),
            "cells": cells,
        },
    }
    if ys == TEST_YEARS:
        results["verdict"] = verdict(eb_per["full"])
        rows = trial_rows(eb_per["full"], cells, code)
        (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; later years are refused)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default="2013-2024")
    args = ap.parse_args(argv)
    res = run(F.parse_years(args.test_years))
    show = {
        "clockwf1": {
            p: res["clockwf1_reproduction"]["periods"]["full"][p]
            for p in ("2013-2018", "2019-2024")
        },
        "clockeb1": {p: res["clockeb1"]["periods"]["full"][p] for p in ("2013-2018", "2019-2024")},
        "avg_cells": {k: v for k, v in res["clockeb1"]["cells"].items() if k.startswith("avg")},
        "verdict": res.get("verdict"),
        "latest_date_loaded": max(res["seal"]["latest_date_loaded"].values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
