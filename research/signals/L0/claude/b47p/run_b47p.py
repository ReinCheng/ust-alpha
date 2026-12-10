"""CLOCKVOL-1 and CLOCKENS-1 (L0 batch 47, screen P): two changes to the frozen CLOCKWF-1 book.

Binding text: ``research/signals/L0/batch_2026-12-10_b47_clockplus.md`` and the frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (sha256 ``8a0b623d...``, rulings in
its ``RECON.md``), imported unchanged by path after a hash check. The added rulings are
``RULINGS_B47P`` (also in ``REPORT.md``). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b47p/run_b47p.py

Test years 2013-2024 only; data are loaded through 2024-12-31 and any later test year is refused
before anything is read (no post-pass read). Writes ``results.json`` and ``trials.jsonl``:
aggregates only (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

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
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b47p", path)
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
BASE_CARD: Final = "CLOCKWF-1"
VOL_CARD: Final = "CLOCKVOL-1"
ENS_CARD: Final = "CLOCKENS-1"
TRIAL_IDS: Final = {VOL_CARD: "CLOCKVOL-1/H1/b47p", ENS_CARD: "CLOCKENS-1/H1/b47p"}
SAMPLES: Final = {"2013-2018": "development", "2019-2024": "validation"}
DEV, VAL = "2013-2018", "2019-2024"
DELTA_VAL: Final = 0.15
DELTA_DEV: Final = 0.10
PASS_T_VAL: Final = 2.5
VOL_WINDOW: Final = 63
VOL_MIN_OBS: Final = 42
VOL_CAP: Final = 2.0
ENS_LAGS: Final[tuple[int | str, ...]] = (0, 2, 4, "auto", 6, 8, 10)
ENS_T: Final = (2.0, 2.5, 3.0)
FULL: Final = {"full": frozenset[str]()}

RULINGS_B47P: Final = (
    "P1 Baseline: CLOCKWF-1 reproduced in the same run by the frozen machine; pass thresholds use "
    "the reproduced Sharpes: >= base + 0.15 on 2019-2024 and >= base + 0.10 on 2013-2018, NW t of "
    "the daily net (lag 10) >= 2.5 on 2019-2024; build agreement is judged at intake.",
    "P2 Statistics: frozen period_stats on the full book (flat sessions = 0, Sharpe x sqrt(252), "
    "NW t lag 10, a year is positive when its summed net > 0).",
    "V1 Instrument daily change: the mark-to-mark long P&L (bp per USD 3k DV01 unit) of the "
    "instrument, legs weighted as in the frozen INSTRUMENTS; defined when every leg has a mark "
    "and a finite change; gross of cost.",
    "V2 Known at entry: the last change counted ends at mark e = entry session for W1, W2, W4 and "
    "e = event session - 1 for W3; v_t = sd (ddof 1) over master sessions e-62..e, at least 42 "
    "defined values.",
    "V3 v_ref = median of v_t over the cell's training events for the test year (frozen training "
    "mask); multiplier = min(v_ref / v_t, 2), no floor; undefined v_t or v_ref -> 1.",
    "V4 Cells, signs, weights, test events and OPS-1 exclusion are CLOCKWF-1's; scaled legs go "
    "through the frozen netted ledger (costs at the scaled size); no one-unit cap is re-imposed.",
    "E1 21 members: training lag {0,2,4,auto,6,8,10} x training t threshold {2.0,2.5,3.0}; the "
    "frozen select_year with the threshold as a parameter; each member keeps its own r_Y scale.",
    "E2 Book: every member's legs at 1/21 size through one frozen ledger (orders netted across "
    "members per contract and minute before cost).",
    "E3 Member books (own ledgers) reported for information only.",
)


# ------------------------------------------------------------------ configuration and seal


def make_config(test_years: Sequence[int] | None = None) -> Any:
    """Frozen run configuration without the post-pass read (any year after 2024 is refused)."""
    return F.make_config(test_years, post_pass=False)


# ------------------------------------------------------------------ CLOCKVOL-1


def instrument_change(bases: Mapping[str, Any], instrument: str) -> FloatArray:
    """Mark-to-mark long change of one instrument per master session (NaN when undefined)."""
    legs = F.INSTRUMENTS[instrument]
    n = len(bases[legs[0][0]].r)
    out = np.zeros(n)
    ok = np.ones(n, dtype=bool)
    for b, f in legs:
        base = bases[b]
        ok &= base.has_mark & np.isfinite(base.r)
        out = out + f * np.nan_to_num(base.r)
    return np.where(ok, out, np.nan)


def trailing_vol(x: FloatArray, window: int = VOL_WINDOW, min_obs: int = VOL_MIN_OBS) -> FloatArray:
    """Sample sd (ddof 1) of the defined values in each trailing window; NaN under ``min_obs``."""
    s = pd.Series(x).rolling(window, min_periods=min_obs).std(ddof=1)
    return s.to_numpy(dtype=float)


def vol_anchor(sp: Any) -> IntArray:
    """Session whose mark ends the last daily change known at entry (W3: the session before)."""
    anchor: IntArray = sp.d - 1 if sp.kind == F.KIND_POST else sp.a.copy()
    return anchor


def event_vol(sp: Any, vol: FloatArray) -> FloatArray:
    """v_t of every event of a window (NaN outside the data or when undefined)."""
    e = vol_anchor(sp)
    inside = (e >= 0) & (e < len(vol))
    out = np.full(len(e), np.nan)
    out[inside] = vol[e[inside]]
    return out


def training_mask(cell: Any, cal: Any, year: int) -> BoolArray:
    """The frozen training mask: valid events whose exit session is before 1 January ``year``."""
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    mask: BoolArray = cell.valid & (exit_year < year)
    return mask


def vol_multiplier(v: FloatArray, train: BoolArray, cap: float = VOL_CAP) -> FloatArray:
    """min(v_ref / v_t, cap) per event, v_ref = median v_t over training events; else 1."""
    ref_pool = v[train & np.isfinite(v) & (v > 0)]
    if len(ref_pool) == 0:
        return np.ones(len(v))
    v_ref = float(np.median(ref_pool))
    ok = np.isfinite(v) & (v > 0)
    m = np.ones(len(v))
    m[ok] = np.minimum(v_ref / v[ok], cap)
    return m


@dataclass(frozen=True, slots=True, kw_only=True)
class VolStats:
    """Per-held-cell multipliers of the test events and their summary."""

    mult: dict[tuple[int, str], FloatArray]
    test_events: int
    mean_mult: float
    median_mult: float
    capped_share: float
    undefined: int


def vol_multipliers(
    held: Mapping[int, Sequence[Any]], bases: Mapping[str, Any], cal: Any
) -> VolStats:
    """Multiplier of every event of every held cell, keyed by (test year, cell key)."""
    vols = {inst: trailing_vol(instrument_change(bases, inst)) for inst in F.INSTRUMENTS}
    mult: dict[tuple[int, str], FloatArray] = {}
    used: list[FloatArray] = []
    undefined = 0
    for y, hs in held.items():
        for h in hs:
            v = event_vol(h.cell.sp, vols[h.cell.instrument])
            m = vol_multiplier(v, training_mask(h.cell, cal, y))
            mult[y, h.cell.key] = m
            used.append(m[h.test])
            undefined += int((h.test & ~(np.isfinite(v) & (v > 0))).sum())
    allm = np.concatenate(used) if used else np.zeros(0)
    return VolStats(
        mult=mult,
        test_events=len(allm),
        mean_mult=float(allm.mean()) if len(allm) else math.nan,
        median_mult=float(np.median(allm)) if len(allm) else math.nan,
        capped_share=float((allm >= VOL_CAP - 1e-12).mean()) if len(allm) else math.nan,
        undefined=undefined,
    )


def scaled_legs(
    held: Mapping[int, Sequence[Any]],
    mult: Mapping[tuple[int, str], FloatArray] | None = None,
    scale: float = 1.0,
) -> Any:
    """Frozen ``book_legs`` with an optional per-event multiplier and a common scale."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for y, hs in held.items():
        for h in hs:
            if not h.test.any():
                continue
            sp, m = h.cell.sp, h.test
            k = int(m.sum())
            ev = mult[y, h.cell.key][m] if mult is not None else np.ones(k)
            for b, f in F.INSTRUMENTS[h.cell.instrument]:
                parts["base"].append(np.full(k, F.BASE_INDEX[b], dtype=np.int64))
                parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
                parts["a"].append(sp.a[m])
                parts["b"].append(sp.b[m])
                parts["d"].append(sp.d[m])
                parts["slot"].append(sp.slot[m])
                parts["size"].append(h.sign * h.weight * f * scale * ev)
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return F.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return F.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def concat_legs(parts: Iterable[Any]) -> Any:
    """One ``LegEvents`` from several."""
    ps = list(parts)
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    return F.LegEvents(**{k: np.concatenate([getattr(p, k) for p in ps]) for k in names})


# ------------------------------------------------------------------ CLOCKENS-1


def select_year_t(
    cells: Sequence[Any],
    cal: Any,
    year: int,
    lag: int | str,
    t_min: float,
    *,
    footprints: Sequence[tuple[int, int]] = (),
) -> list[Any]:
    """The frozen ``select_year`` with the training t threshold as a parameter."""
    best: dict[str, Any] = {}
    excl: dict[int, BoolArray] = {}
    for c in cells:
        if len(c.valid) == 0:
            continue
        train = training_mask(c, cal, year)
        k = int(train.sum())
        if k < F.MIN_TRAIN:
            continue
        sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], lag)
        if not (math.isfinite(t) and t >= t_min and agree and sd > 0):
            continue
        prev = best.get(c.clock)
        if prev is not None and prev.t >= t:
            continue
        entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument != "PACK" and footprints:
            key = id(c.sp)
            if key not in excl:
                excl[key] = F.ops_excluded(c.sp, footprints)
            test = test & ~excl[key]
        conc = max(F.max_concurrency(c.sp.entry_t[test], c.sp.exit_t[test]), 1)
        best[c.clock] = F.Held(
            cell=c,
            year=year,
            sign=sign,
            t=t,
            n_train=k,
            sd=sd,
            conc=conc,
            weight=math.nan,
            test=test,
        )
    sized: list[Any] = F.size_year([best[k] for k in F.CLOCKS if k in best])
    return sized


def member_name(lag: int | str, t_min: float) -> str:
    """Label of one ensemble member."""
    return f"lag={lag}/t={t_min:.1f}"


def ensemble_held(
    cells: Sequence[Any],
    cal: Any,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
) -> dict[str, dict[int, list[Any]]]:
    """Walk-forward holdings of every member (each year trained on earlier years only)."""
    return {
        member_name(lag, t): {
            y: select_year_t(cells, cal, y, lag, t, footprints=footprints) for y in years
        }
        for lag in ENS_LAGS
        for t in ENS_T
    }


# ------------------------------------------------------------------ books and statistics


def book(bases: Mapping[str, Any], legs: Any, n: int, slots: Any) -> tuple[FloatArray, FloatArray]:
    """Daily gross and net of netted leg events through the frozen ledger."""
    gross, cost = F.ledger([bases[b] for b in F.BASES], legs, n, slots)
    return gross, gross - cost


def stats(gross: FloatArray, net: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics per reported period, plus gross Sharpe and per-year net sign."""
    out: dict[str, Any] = {}
    for p, ys in F.periods_for(years).items():
        s = F.period_stats(net, cal, ys)
        m = np.isin(cal.year, ys)
        s["gross_sharpe"] = round(F.sharpe(gross[m]), 4)
        s["year_sharpe"] = {str(y): round(F.sharpe(net[cal.year == y]), 3) for y in ys}
        out[p] = s
    return out


def verdict(card: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """Batch pass rule against the reproduced CLOCKWF-1 Sharpes."""
    need_val = base[VAL]["sharpe"] + DELTA_VAL
    need_dev = base[DEV]["sharpe"] + DELTA_DEV
    gates = {
        "val_sharpe_ge_base_plus_0.15": card[VAL]["sharpe"] >= need_val,
        "dev_sharpe_ge_base_plus_0.10": card[DEV]["sharpe"] >= need_dev,
        "val_nw_t_ge_2.5": card[VAL]["nw_t_lag10"] >= PASS_T_VAL,
    }
    return {
        "threshold_val_sharpe": round(need_val, 4),
        "threshold_dev_sharpe": round(need_dev, 4),
        "delta_val": round(card[VAL]["sharpe"] - base[VAL]["sharpe"], 4),
        "delta_dev": round(card[DEV]["sharpe"] - base[DEV]["sharpe"], 4),
        "gates": gates,
        "pass_this_build": all(gates.values()),
    }


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows: both cards x development / validation, finite values only."""
    rows: list[dict[str, Any]] = []
    code = results["code_sha256"]
    for card, cid in TRIAL_IDS.items():
        res = results["cards"][card]
        for period, sample in SAMPLES.items():
            s = res["periods"][period]
            metrics = (
                ("sharpe_annual", s["sharpe"], "ratio"),
                ("daily_net_nw_t", s["nw_t_lag10"], "t"),
                ("gross_sharpe_annual", s["gross_sharpe"], "ratio"),
                ("years_positive", float(s["years_positive"]), "years"),
                ("mean_daily_net_bp", s["mean_daily_net_bp"], "bp"),
                ("delta_sharpe_vs_clockwf1", res["verdict"][f"delta_{sample[:3]}"], "ratio"),
            )
            for metric, value, unit in metrics:
                v = float(value)
                if not math.isfinite(v):
                    msg = f"{card} {period} {metric}: non-finite value"
                    raise ValueError(msg)
                rows.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": round(v, 4),
                        "unit": unit,
                        "n_obs": int(s["sessions"]),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": f"L0 batch 47 screen P (Claude); rulings in "
                        f"L0/claude/b47p/REPORT.md; {card}",
                    }
                )
    return rows


# ------------------------------------------------------------------ run


def run(cfg: Any) -> dict[str, Any]:
    """CLOCKWF-1 reproduction, CLOCKVOL-1 and CLOCKENS-1; write results.json and trials.jsonl."""
    inp = F.load_inputs(cfg)
    cal, years, slots = inp.cal, cfg.test_years, inp.slots
    cells = F.build_cells(inp.clocks, inp.bases, cal.n, slots)
    base_held = {y: F.select_year(cells, cal, y, F.PRIMARY_LAG, inp.footprints) for y in years}

    g0, n0 = book(inp.bases, scaled_legs(base_held), cal.n, slots)
    base_stats = stats(g0, n0, cal, years)

    vs = vol_multipliers(base_held, inp.bases, cal)
    g1, n1 = book(inp.bases, scaled_legs(base_held, vs.mult), cal.n, slots)
    vol_stats = stats(g1, n1, cal, years)

    members = ensemble_held(cells, cal, years, inp.footprints)
    k = len(members)
    g2, n2 = book(
        inp.bases,
        concat_legs(scaled_legs(h, scale=1.0 / k) for h in members.values()),
        cal.n,
        slots,
    )
    ens_stats = stats(g2, n2, cal, years)
    member_out: dict[str, Any] = {}
    member_nets: list[FloatArray] = []
    for name, h in members.items():
        gm, nm = book(inp.bases, scaled_legs(h), cal.n, slots)
        member_nets.append(nm)
        st = stats(gm, nm, cal, years)
        member_out[name] = {
            p: {"sharpe": st[p]["sharpe"], "nw_t_lag10": st[p]["nw_t_lag10"]} for p in st
        }
        member_out[name]["cells_per_year"] = {str(y): len(h[y]) for y in years}
    avg_unnetted = np.mean(member_nets, axis=0)
    unnetted = {p: F.period_stats(avg_unnetted, cal, ys) for p, ys in F.periods_for(years).items()}

    corr = {
        p: {
            "vol_vs_base": round(float(np.corrcoef(n1[m], n0[m])[0, 1]), 4),
            "ens_vs_base": round(float(np.corrcoef(n2[m], n0[m])[0, 1]), 4),
        }
        for p, ys in F.periods_for(years).items()
        if (m := np.isin(cal.year, ys)).any()
    }
    reproduced = {
        DEV: base_stats[DEV]["sharpe"],
        VAL: base_stats[VAL]["sharpe"],
    }
    results: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-10_b47_clockplus.md",
        "screen": "P",
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine": {"file": "b42_recon/clockwf1_frozen.py", "sha256": FROZEN_SHA256},
        "rulings_frozen": list(F.RULINGS),
        "rulings_b47p": list(RULINGS_B47P),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "vol_window": VOL_WINDOW,
            "vol_min_obs": VOL_MIN_OBS,
            "vol_cap": VOL_CAP,
            "ensemble_lags": [str(x) for x in ENS_LAGS],
            "ensemble_t": list(ENS_T),
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": cfg.data_end.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_defined": len(cells),
        },
        "baseline": {
            "card": BASE_CARD,
            "reproduced_sharpe": reproduced,
            "expected_sharpe": {DEV: 0.5792, VAL: 1.0405},
            "periods": base_stats,
            "cells_per_year": {str(y): len(base_held[y]) for y in years},
        },
        "cards": {
            VOL_CARD: {
                "periods": vol_stats,
                "verdict": verdict(vol_stats, base_stats),
                "multiplier": {
                    "test_events": vs.test_events,
                    "mean": round(vs.mean_mult, 4),
                    "median": round(vs.median_mult, 4),
                    "share_at_cap": round(vs.capped_share, 4),
                    "undefined_vol_events": vs.undefined,
                },
            },
            ENS_CARD: {
                "periods": ens_stats,
                "verdict": verdict(ens_stats, base_stats),
                "members": member_out,
                "average_of_member_books_unnetted": unnetted,
            },
        },
        "daily_net_correlation": corr,
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    rows = trial_rows(results)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; later years are refused)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="e.g. 2013-2024 (default)")
    args = ap.parse_args(argv)
    years = F.parse_years(args.test_years) if args.test_years else None
    cfg = make_config(years)
    res = run(cfg)
    show: dict[str, Any] = {
        BASE_CARD: {p: res["baseline"]["periods"][p]["sharpe"] for p in (DEV, VAL)},
    }
    for card in (VOL_CARD, ENS_CARD):
        c = res["cards"][card]
        show[card] = {
            **{
                p: {
                    "sharpe": c["periods"][p]["sharpe"],
                    "nw_t": c["periods"][p]["nw_t_lag10"],
                    "years_pos": c["periods"][p]["years_positive"],
                }
                for p in (DEV, VAL)
            },
            "pass": c["verdict"]["pass_this_build"],
        }
    show["latest_date_loaded"] = max(F.LOADED.values())
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
