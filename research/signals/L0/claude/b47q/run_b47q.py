"""CLOCKVOL-1 and CLOCKENS-1 (L0 batch 47, screen Q): two changes to the frozen CLOCKWF-1 book.

Binding text: ``research/signals/L0/batch_2026-12-10_b47_clockplus.md`` (cards CLOCKVOL-1 and
CLOCKENS-1) and the frozen machine ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py``
(sha256 ``8a0b623d...``, rulings in its ``RECON.md``), imported unchanged; its hash is checked
before use. The rulings of this screen are in ``REPORT.md`` (C1-C5, V1-V6, E1-E3). Run from the
repo root::

    uv run --locked python research/signals/L0/claude/b47q/run_b47q.py

Test years 2013-2024 only: any later year is refused by the frozen ``make_config`` before anything
is read, and data are loaded through 2024-12-31 (there is no post-pass read here). Writes
``results.json`` and ``trials.jsonl``: aggregates only (no price level, no trade ledger, no cost
parameter).
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Lag = int | str

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
IDS: Final = {"CLOCKVOL-1": "CLOCKVOL-1/H1/b47q", "CLOCKENS-1": "CLOCKENS-1/H1/b47q"}
SAMPLES: Final = {"2013-2018": "development", "2019-2024": "validation"}
DEV, VAL = "2013-2018", "2019-2024"
TEST_YEARS: Final = tuple(range(2013, 2025))

# CLOCKWF-1 frozen record (clockwf1_frozen_results.json, primary lag, full book)
WF_RECORD: Final = {VAL: 1.0405, DEV: 0.5792}
REPRO_TOL: Final = 5e-4

# CLOCKVOL-1 (card text; rulings V1-V6)
VOL_WINDOW: Final = 63
VOL_MIN_OBS: Final = 42
VOL_CAP: Final = 2.0

# CLOCKENS-1 (card text; rulings E1-E3)
ENS_LAGS: Final[tuple[Lag, ...]] = (0, 2, 4, "auto", 6, 8, 10)
ENS_T: Final = (2.0, 2.5, 3.0)

# batch pass rule (CLOCKVOL-1 and CLOCKENS-1)
PASS_DELTA: Final = {VAL: 0.15, DEV: 0.10}
PASS_T: Final = 2.5


class FrozenMismatchError(RuntimeError):
    """The frozen machine on disk is not the one the pre-registration names."""


def file_sha256(path: Path) -> str:
    """sha256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_frozen(path: Path = FROZEN_PATH, sha256: str = FROZEN_SHA256) -> ModuleType:
    """Import the frozen CLOCKWF-1 script after checking its hash.

    Raises:
        FrozenMismatchError: the file's sha256 differs from the pre-registered one.
        ImportError: the file cannot be loaded.
    """
    got = file_sha256(path)
    if got != sha256:
        msg = f"{path.name}: sha256 {got[:8]}... is not the frozen {sha256[:8]}..."
        raise FrozenMismatchError(msg)
    name = "clockwf1_frozen_b47q"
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


# ------------------------------------------------------------------ legs with per-event sizes


@dataclass(frozen=True, slots=True, kw_only=True)
class Sized:
    """A held cell and a per-event size multiplier (length = the cell's events)."""

    held: Any  # F.Held
    mult: FloatArray


def legs_of(items: Sequence[Sized], scale: float = 1.0, drop: frozenset[str] = frozenset()) -> Any:
    """Frozen ``book_legs`` with the size of each event multiplied by ``mult x scale``.

    With ``mult`` = 1 and ``scale`` = 1 this equals ``F.book_legs`` (tested).
    """
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for it in items:
        h = it.held
        if h.cell.clock in drop or not h.test.any():
            continue
        sp, m = h.cell.sp, h.test
        k = int(m.sum())
        for b, f in F.INSTRUMENTS[h.cell.instrument]:
            parts["base"].append(np.full(k, F.BASE_INDEX[b], dtype=np.int64))
            parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
            parts["a"].append(sp.a[m])
            parts["b"].append(sp.b[m])
            parts["d"].append(sp.d[m])
            parts["slot"].append(sp.slot[m])
            parts["size"].append(h.sign * h.weight * f * scale * it.mult[m])
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return F.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return F.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def unit(held: Any) -> Sized:
    """The frozen size (multiplier 1 on every event)."""
    return Sized(held=held, mult=np.ones(len(held.cell.sp.d)))


def book_net(inp: Any, legs: Any) -> tuple[FloatArray, FloatArray]:
    """Daily net and daily cost of a leg set through the frozen netted ledger."""
    gross, cost = F.ledger([inp.bases[b] for b in F.BASES], legs, inp.cal.n, inp.slots)
    return gross - cost, cost


# ------------------------------------------------------------------ CLOCKVOL-1


def instrument_changes(bases: Any, instrument: str, n: int) -> FloatArray:
    """Daily 15:00-to-15:00 change of one unit long (pairs 0.5 / -0.5); NaN without a mark (V1)."""
    out = np.zeros(n)
    for b, f in F.INSTRUMENTS[instrument]:
        base = bases[b]
        x = np.where(base.has_mark & np.isfinite(base.r), base.r, np.nan)
        out = out + f * x
    return out


def trailing_sd(x: FloatArray, window: int = VOL_WINDOW, min_obs: int = VOL_MIN_OBS) -> FloatArray:
    """Trailing sd (ddof 1) of the valid values of the last ``window`` sessions (V3)."""
    s = pd.Series(x, dtype=float).rolling(window, min_periods=min_obs).std(ddof=1)
    return s.to_numpy(dtype=float)


def known_session(sp: Any) -> IntArray:
    """Last session whose 15:00 change is known at entry (V2): a for mark entries, D-1 for W3."""
    return (sp.d - 1 if sp.kind == F.KIND_POST else sp.a).astype(np.int64)


def event_vol(sp: Any, vol: FloatArray) -> FloatArray:
    """v_t of every event of a span (NaN when the known session is outside the data)."""
    k = known_session(sp)
    ok = (k >= 0) & (k < len(vol))
    out = np.full(len(k), np.nan)
    out[ok] = vol[k[ok]]
    return out


def vol_factor(
    vt: FloatArray, train: BoolArray, cap: float = VOL_CAP
) -> tuple[FloatArray, float, BoolArray]:
    """Per-event factor min(v_ref / v_t, cap), v_ref = median v_t of training events (V4, V5).

    Returns the factor (1 where undefined), v_ref (NaN when no training v_t) and the undefined mask.
    """
    tv = vt[train & np.isfinite(vt)]
    v_ref = float(np.median(tv)) if len(tv) else math.nan
    ok = np.isfinite(vt) & (vt > 0) & math.isfinite(v_ref)
    fac = np.ones(len(vt))
    fac[ok] = np.minimum(v_ref / vt[ok], cap)
    return fac, v_ref, ~ok


def training_mask(cell: Any, cal: Any, year: int) -> BoolArray:
    """The frozen selection's training set: valid events that exited before 1 January ``year``."""
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    return np.asarray(cell.valid & (exit_year < year), dtype=bool)


def vol_sized(held: dict[int, list[Any]], inp: Any) -> tuple[list[Sized], dict[str, Any]]:
    """CLOCKVOL-1 multipliers for every held cell-year, and diagnostics."""
    vols: dict[str, FloatArray] = {}
    items: list[Sized] = []
    facs: list[FloatArray] = []
    undefined = 0
    for year, hs in held.items():
        for h in hs:
            inst = h.cell.instrument
            if inst not in vols:
                vols[inst] = trailing_sd(instrument_changes(inp.bases, inst, inp.cal.n))
            vt = event_vol(h.cell.sp, vols[inst])
            fac, _, undef = vol_factor(vt, training_mask(h.cell, inp.cal, year))
            items.append(Sized(held=h, mult=fac))
            facs.append(fac[h.test])
            undefined += int((undef & h.test).sum())
    allf = np.concatenate(facs) if facs else np.zeros(0)
    diag = {
        "traded_events": len(allf),
        "factor_mean": round(float(allf.mean()), 4) if len(allf) else 0.0,
        "factor_median": round(float(np.median(allf)), 4) if len(allf) else 0.0,
        "factor_p10": round(float(np.percentile(allf, 10)), 4) if len(allf) else 0.0,
        "factor_p90": round(float(np.percentile(allf, 90)), 4) if len(allf) else 0.0,
        "share_at_cap": round(float((allf >= VOL_CAP - 1e-12).mean()), 4) if len(allf) else 0.0,
        "events_factor_undefined": undefined,
    }
    return items, diag


# ------------------------------------------------------------------ CLOCKENS-1


@contextmanager
def t_threshold(t: float) -> Iterator[None]:
    """Set the frozen training t threshold for the block, then restore it (E1)."""
    old = F.T_MIN
    F.T_MIN = float(t)
    try:
        yield
    finally:
        F.T_MIN = old


def select_all(
    cells: Sequence[Any], inp: Any, years: Sequence[int], lag: Lag, t: float
) -> dict[int, list[Any]]:
    """One machine's walk-forward selection, sized per year (frozen ``select_year``)."""
    with t_threshold(t):
        return {y: F.select_year(cells, inp.cal, y, lag, inp.footprints) for y in years}


def machine_label(lag: Lag, t: float) -> str:
    """Label of one ensemble machine."""
    return f"lag={lag},t={t:.1f}"


# ------------------------------------------------------------------ statistics and verdicts


def stats(net: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, dict[str, Any]]:
    """Frozen period statistics of the two periods, plus summed net by year."""
    out: dict[str, dict[str, Any]] = {}
    for p, ys in F.periods_for(years).items():
        st = dict(F.period_stats(net, cal, ys))
        st["net_bp_by_year"] = {str(y): round(float(net[cal.year == y].sum()), 2) for y in ys}
        out[p] = st
    return out


def verdict(card: dict[str, Any], wf: dict[str, Any]) -> dict[str, Any]:
    """Batch pass rule: +0.15 Sharpe on 2019-2024, +0.10 on 2013-2018, NW t >= 2.5 on 2019-2024."""
    need = {p: wf[p]["sharpe"] + PASS_DELTA[p] for p in (VAL, DEV)}
    gates = {
        "val_sharpe_ge_wf_plus_0.15": card[VAL]["sharpe"] >= need[VAL],
        "dev_sharpe_ge_wf_plus_0.10": card[DEV]["sharpe"] >= need[DEV],
        "val_nw_t_ge_2.5": card[VAL]["nw_t_lag10"] >= PASS_T,
    }
    return {
        "thresholds": {
            "val_sharpe": round(need[VAL], 4),
            "dev_sharpe": round(need[DEV], 4),
            "val_nw_t": PASS_T,
        },
        "delta_sharpe": {p: round(card[p]["sharpe"] - wf[p]["sharpe"], 4) for p in (VAL, DEV)},
        "gates": gates,
        "pass": all(gates.values()),
    }


def corr(a: FloatArray, b: FloatArray, mask: BoolArray) -> float:
    """Pearson correlation of two daily series on ``mask``."""
    x, y = a[mask], b[mask]
    if x.std() == 0 or y.std() == 0:
        return 0.0
    return round(float(np.corrcoef(x, y)[0, 1]), 4)


def trial_rows(results: dict[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows: per card and sample, the book statistics and the batch verdict."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 47 screen Q (Claude); rulings in L0/claude/b47q/REPORT.md"
    for card, cid in IDS.items():
        res = results["cards"][card]
        for p, sample in SAMPLES.items():
            st = res["full"][p]
            n = int(st["sessions"])
            metrics: list[tuple[str, float, str]] = [
                ("sharpe", st["sharpe"], "ratio"),
                ("nw_t_lag10", st["nw_t_lag10"], "t"),
                ("nw_t_auto", st["nw_t_auto"], "t"),
                ("mean_bp_per_session", st["mean_daily_net_bp"], "bp"),
                ("years_positive", float(st["years_positive"]), "count"),
                ("delta_sharpe_vs_clockwf1", res["verdict"]["delta_sharpe"][p], "ratio"),
            ]
            if sample == "validation":
                metrics.append(("batch_pass", float(res["verdict"]["pass"]), "bool"))
            for metric, value, unit_ in metrics:
                v = float(value)
                if not math.isfinite(v):
                    msg = f"{cid} {sample} {metric}: non-finite value"
                    raise ValueError(msg)
                rows.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": v,
                        "unit": unit_,
                        "n_obs": n,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": f"{note}; {p}",
                    }
                )
    return rows


# ------------------------------------------------------------------ run


def ensemble(
    cells: Sequence[Any],
    inp: Any,
    ys: Sequence[int],
    wf_held: dict[int, list[Any]],
    books: dict[str, frozenset[str]],
) -> tuple[dict[str, FloatArray], dict[str, Any], dict[str, Any]]:
    """CLOCKENS-1: 21 machines, legs at 1/21 of each frozen size, one netted ledger (E1-E3)."""
    machines: dict[str, dict[int, list[Any]]] = {}
    for lag, t in itertools.product(ENS_LAGS, ENS_T):
        key = machine_label(lag, t)
        same = lag == F.PRIMARY_LAG and t == F.T_MIN
        machines[key] = wf_held if same else select_all(cells, inp, ys, lag, t)
    scale = 1.0 / len(machines)
    per_machine: dict[str, Any] = {}
    alone_cost: list[float] = []
    for key, held in machines.items():
        net_m, cost_m = book_net(inp, legs_of([unit(h) for hs in held.values() for h in hs]))
        alone_cost.append(float(cost_m.sum()))
        st = stats(net_m, inp.cal, ys)
        per_machine[key] = {
            p: {k: st[p][k] for k in ("sharpe", "nw_t_lag10", "years_positive")} for p in st
        } | {"cells_per_year_mean": round(float(np.mean([len(v) for v in held.values()])), 2)}
    ens_items = [unit(h) for held in machines.values() for hs in held.values() for h in hs]
    ens_net: dict[str, FloatArray] = {}
    ens_cost = 0.0
    for b, d in books.items():
        net_b, cost_b = book_net(inp, legs_of(ens_items, scale=scale, drop=d))
        ens_net[b] = net_b
        if b == "full":
            ens_cost = float(cost_b.sum())
    mean_alone = float(np.mean(alone_cost))
    ens_diag = {
        "machines": len(machines),
        "identical_to_clockwf1": machine_label(F.PRIMARY_LAG, F.T_MIN),
        "netted_cost_over_mean_standalone_cost": round(ens_cost / mean_alone, 4)
        if mean_alone > 0
        else 0.0,
        "distinct_cells_held_per_year_mean": round(
            float(
                np.mean(
                    [len({h.cell.key for held in machines.values() for h in held[y]}) for y in ys]
                )
            ),
            2,
        ),
    }
    return ens_net, per_machine, ens_diag


def run(years: Sequence[int] | None = None) -> dict[str, Any]:
    """Reproduce CLOCKWF-1, then CLOCKVOL-1 and CLOCKENS-1; write results.json and trials.jsonl."""
    cfg = F.make_config(years, post_pass=False)  # refuses any year after 2024 before reading
    full_run = tuple(cfg.test_years) == TEST_YEARS
    inp = F.load_inputs(cfg)
    if max(F.LOADED.values()) > F.SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    cal, ys = inp.cal, cfg.test_years
    cells = F.build_cells(inp.clocks, inp.bases, cal.n, inp.slots)
    books = {"full": frozenset(), "ex_month_end": frozenset({"month_end"})}

    # CLOCKWF-1 reproduction (gate C2)
    wf_held = select_all(cells, inp, ys, F.PRIMARY_LAG, F.T_MIN)
    wf_items = [unit(h) for hs in wf_held.values() for h in hs]
    wf_net = {b: book_net(inp, legs_of(wf_items, drop=d))[0] for b, d in books.items()}
    wf = {b: stats(wf_net[b], cal, ys) for b in books}
    if full_run:
        for p, ref in WF_RECORD.items():
            if abs(wf["full"][p]["sharpe"] - ref) > REPRO_TOL:
                msg = f"CLOCKWF-1 {p} Sharpe {wf['full'][p]['sharpe']} is not the frozen {ref}"
                raise RuntimeError(msg)

    # CLOCKVOL-1
    vol_items, vol_diag = vol_sized(wf_held, inp)
    vol_net = {b: book_net(inp, legs_of(vol_items, drop=d))[0] for b, d in books.items()}
    vol = {b: stats(vol_net[b], cal, ys) for b in books}

    # CLOCKENS-1
    ens_net, per_machine, ens_diag = ensemble(cells, inp, ys, wf_held, books)
    ens = {b: stats(ens_net[b], cal, ys) for b in books}

    val_mask = np.isin(cal.year, list(range(2019, 2025)))
    cards: dict[str, Any] = {
        "CLOCKWF-1": {"full": wf["full"], "ex_month_end": wf["ex_month_end"]},
        "CLOCKVOL-1": {
            "full": vol["full"],
            "ex_month_end": vol["ex_month_end"],
            "diagnostics": vol_diag,
            "corr_daily_with_clockwf1_2019_2024": corr(vol_net["full"], wf_net["full"], val_mask),
        },
        "CLOCKENS-1": {
            "full": ens["full"],
            "ex_month_end": ens["ex_month_end"],
            "diagnostics": ens_diag,
            "machines": per_machine,
            "corr_daily_with_clockwf1_2019_2024": corr(ens_net["full"], wf_net["full"], val_mask),
        },
    }
    if full_run:
        for c in IDS:
            cards[c]["verdict"] = verdict(cards[c]["full"], wf["full"])
    code = file_sha256(Path(__file__))
    results: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-10_b47_clockplus.md",
        "screen": "Q",
        "run_id": RUN_ID,
        "code_sha256": code,
        "frozen_machine": {
            "file": "research/signals/L0/claude/b42_recon/clockwf1_frozen.py",
            "sha256": FROZEN_SHA256,
        },
        "config": {
            "test_years": list(ys),
            "data_end": cfg.data_end.isoformat(),
            "cost_id": COST_ID,
            "vol_window_sessions": VOL_WINDOW,
            "vol_min_obs": VOL_MIN_OBS,
            "vol_cap": VOL_CAP,
            "ens_lags": [str(x) for x in ENS_LAGS],
            "ens_t": list(ENS_T),
            "book_nw_lag": F.BOOK_NW_LAG,
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": F.SEAL_END.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_defined": len(cells),
        },
        "cards": cards,
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    if full_run:
        rows = trial_rows(results, code)
        (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def table(results: dict[str, Any]) -> str:
    """Plain-text summary table (aggregates only)."""
    lines = ["card        period     Sharpe  NW t  yrs+  pass"]
    for card, res in results["cards"].items():
        for p in (DEV, VAL):
            st = res["full"].get(p)
            if st is None:
                continue
            ok = res.get("verdict", {}).get("pass", "")
            lines.append(
                f"{card:11} {p}  {st['sharpe']:+.3f} {st['nw_t_lag10']:+.2f}  "
                f"{st['years_positive']}/{len(st['years'])}  {ok if p == VAL else ''}"
            )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; a year after 2024 is refused)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="e.g. 2013-2024 (default)")
    args = ap.parse_args(argv)
    years = F.parse_years(args.test_years) if args.test_years else None
    print(table(run(years)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
