"""Reconcile the two CLOCKWF-1 builds (L0 batch 42 screens A = b42a and B = b42b).

Imports both modules unchanged, loads their inputs (sealed before 2025-01-01), and swaps one
component at a time by patching module functions in this process only. Writes
``recon_results.json`` (aggregates only: no price level, no cost parameter). Run from the repo
root::

    uv run --locked python research/signals/L0/claude/b42_recon/recon.py [--placebo 200]
"""

import argparse
import dataclasses
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _load import A, B, load_all

from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import newey_west_t as nw_fixed

OUT = Path(__file__).resolve().parent
CMAP = dict(zip(A.CLOCKS, B.CLOCKS, strict=True))
ORIG: dict[str, Any] = {
    "A.newey_west_t": A.newey_west_t,
    "A.units": A.units,
    "A.add_cell": A.add_cell,
    "A.price_before": A.price_before,
    "B.train_screen": B.train_screen,
}
type Lag = int | str
type Run = tuple[np.ndarray, dict[int, list[Any]]]
CORR_A: Final = "A corrected (auto lag, W2 to T-1, no skip; own sizing)"
CORR_B: Final = "B corrected (auto lag, A's sizing)"


def nw(x: np.ndarray, lag: Lag) -> float:
    """Newey-West t: ``'auto'`` = desk_cost.nw_t, else the harness function at a fixed lag."""
    return float(desk_cost.nw_t(x) if lag == "auto" else nw_fixed(x, int(lag)))


def book_stats(net: np.ndarray, years: np.ndarray, y0: int = 2019, y1: int = 2024) -> dict:
    """Sharpe, NW t (lag 10 and automatic), years positive and Sharpe by year of a daily net."""
    m = (years >= y0) & (years <= y1)
    x = net[m]
    by = {y: float(net[years == y].sum()) for y in range(y0, y1 + 1)}
    return {
        "sharpe": round(float(x.mean() / x.std(ddof=1) * math.sqrt(252)), 3),
        "nw_t_lag10": round(float(nw_fixed(x, 10)), 3),
        "nw_t_auto": round(float(desk_cost.nw_t(x)), 3),
        "years_positive": int(sum(v > 0 for v in by.values())),
        "year_sharpe": {
            y: round(
                float(net[years == y].mean() / net[years == y].std(ddof=1) * math.sqrt(252)), 2
            )
            for y in range(y0, y1 + 1)
        },
    }


# ------------------------------------------------------------------ build A, patchable
def a_units_pure(picks: list[Any]) -> dict[str, float]:
    """Equal risk with one common scale (A's own rule; identical Sharpe to plain 1/sd)."""
    return ORIG["A.units"](picks)


def a_units_bcap(picks: list[Any]) -> dict[str, float]:
    """B's rule moved into A: min(1/sd, 1/summed |leg weights|) per cell (conc = 1 in A)."""
    return {
        p.cell.name: p.sign
        * min(1 / p.sd_net, 1 / sum(abs(v) for v in A.INSTRUMENTS[p.cell.instrument].values()))
        for p in picks
    }


def a_add_cell_no_skip(
    led: Any, pick: Any, scale: float, wd: Any, *, year: int, n_cal: int
) -> None:
    """A.add_cell without the overlap skip (overlapping events traded; card scales, not skips)."""
    del n_cal
    cell = pick.cell
    idx = np.flatnonzero(cell.valid & (cell.event_year == year))
    if not len(idx):
        return
    start = wd.k_start * 1440 + wd.m_start
    end = wd.k_end * 1440 + wd.m_end
    led.events += len(idx)
    for leg, wt in A.INSTRUMENTS[cell.instrument].items():
        u = scale * wt
        for kk, val in wd.pieces[leg]:
            np.add.at(led.gross, kk[idx], u * val[idx])
        led.keys.setdefault(leg, []).extend([start[idx], end[idx]])
        led.deltas.setdefault(leg, []).extend([np.full(len(idx), u), np.full(len(idx), -u)])


def price_before_tm1(wide: Any, m: int) -> Any:
    """W2 end = price at minute T-1: last close of bars starting T-30..T-2 (B's convention)."""
    return A.last_close(wide, m - A.LOOKBACK_MIN, m - 2)


def run_a(
    market: Any,
    clocks: Mapping[str, Any],
    *,
    lag: Lag = 10,
    size: str = "A",
    skip: bool = True,
    drop: frozenset[str] = frozenset(),
) -> Run:
    """Build A with the training lag, sizing rule and overlap rule swapped as asked."""
    A.newey_west_t = lambda x, _l: nw(x, lag)
    A.units = a_units_pure if size == "A" else a_units_bcap
    A.add_cell = ORIG["A.add_cell"] if skip else a_add_cell_no_skip
    try:
        cells, wins = A.build_cells(market, clocks)
        held, _ = A.walk_forward(cells)
        net, _ = A.run_book(market, held, wins, drop)
    finally:
        A.newey_west_t = ORIG["A.newey_west_t"]
        A.units = ORIG["A.units"]
        A.add_cell = ORIG["A.add_cell"]
    return net, held


# ------------------------------------------------------------------ build B, patchable
def run_b(
    st: Mapping[str, Any],
    clocks: Mapping[str, Any] | None = None,
    *,
    lag: Lag = "auto",
    size: str = "B",
    drop: frozenset[str] = frozenset(),
    test_by_event: bool = False,
) -> Run:
    """Build B with the training lag, sizing rule and test-year rule swapped as asked."""

    def ts(g: np.ndarray, c: np.ndarray) -> tuple[int, float, float, bool]:
        sign = 1 if float(g.mean()) >= 0 else -1
        net = sign * g - c
        h = len(net) // 2
        agree = float(net[:h].mean()) > 0 and float(net[h:].mean()) > 0
        return sign, nw(net, lag), float(net.std(ddof=1)), agree

    cal = st["cal"]
    clocks = clocks or st["clocksB"]
    B.train_screen = ts
    entry = B.Spans.entry_session
    if test_by_event:  # test year = year of the event date D (A's rule), not the entry session
        B.Spans.entry_session = property(lambda s: s.d)
    try:
        cells = B.build_cells(clocks, st["bases"], cal.n)
        held = {y: B.select_year(cells, cal, y, st["fps"]) for y in B.TEST_YEARS}
    finally:
        B.train_screen = ORIG["B.train_screen"]
        B.Spans.entry_session = entry
    if size == "pure":  # 1/sd with one constant scale for all years, no per-cell cap
        held = {y: [dataclasses.replace(h, weight=1 / h.sd) for h in hs] for y, hs in held.items()}
    elif size == "A":  # A's rule: equal risk, one scale per test year set by the tightest clock
        held = {
            y: [dataclasses.replace(h, weight=min(g.sd / g.conc for g in hs) / h.sd) for h in hs]
            for y, hs in held.items()
        }
    every = [h for hs in held.values() for h in hs]
    g, c = B.ledger([st["bases"][b] for b in B.BASES], B.book_legs(every, drop), cal.n)
    return g - c, held


def a_key(p: Any) -> str:
    """A's cell label in B's naming."""
    return f"{CMAP[p.cell.clock]}/{p.cell.window}/{p.cell.instrument.replace('RED', 'PACK')}"


def agreement(ha: Mapping[int, list[Any]], hb: Mapping[int, list[Any]]) -> dict[str, int]:
    """Clock-years held by either build, by both, and with the same cell."""
    either = both = same = 0
    for y in B.TEST_YEARS:
        a = {CMAP[p.cell.clock]: a_key(p) for p in ha[y]}
        b = {h.cell.clock: h.cell.key for h in hb[y]}
        either += len(set(a) | set(b))
        both += len(set(a) & set(b))
        same += sum(a.get(k) == v for k, v in b.items())
    return {"clock_years_either": either, "held_by_both": both, "same_cell": same}


def clock_events(st: Mapping[str, Any]) -> dict[str, Any]:
    """Event counts per clock and year in both builds, and whether dates and minutes match."""
    cal, market = st["cal"], st["market"]
    ev = {}
    for ca, cb in CMAP.items():
        ya = np.array([market.sessions[k].year for k in st["clocksA"][ca].k])
        yb = cal.year[st["clocksB"][cb].d]
        slot = st["clocksB"][cb].slot
        minutes_b = np.where(slot >= 0, np.array(B.SLOTS)[np.clip(slot, 0, None)], -1)
        ev[cb] = {
            "A_total": len(ya),
            "B_total": len(yb),
            "same_dates": bool(np.array_equal(st["clocksA"][ca].k, st["clocksB"][cb].d)),
            "per_year_A_eq_B": all((ya == y).sum() == (yb == y).sum() for y in range(2010, 2025)),
            "per_year_2013_2024": [int((yb == y).sum()) for y in range(2013, 2025)],
            "minutes_equal": bool(np.array_equal(st["clocksA"][ca].minute, minutes_b)),
        }
    return ev


def cell_returns(st: Mapping[str, Any]) -> dict[str, Any]:
    """Per-event returns and costs of every cell in both builds, training events (to 2018)."""
    cal, market = st["cal"], st["market"]
    cells_a, _ = A.build_cells(market, st["clocksA"])
    cells_b = {c.key: c for c in B.build_cells(st["clocksB"], st["bases"], cal.n)}
    by_win: dict[str, dict[str, list[float]]] = {}
    for c in cells_a:
        cb = cells_b[f"{CMAP[c.clock]}/{c.window}/{c.instrument.replace('RED', 'PACK')}"]
        f = 2.0 if "/" in c.instrument else 1.0  # A pairs are +1/-1 unit, B pairs 0.5/0.5
        tr = c.event_year <= 2018
        va, vb = c.valid & tr, cb.valid & tr
        bo = va & vb
        w = by_win.setdefault(
            c.window,
            {"valid_diff": [], "corr": [], "max_abs_diff_bp": [], "cost_max_abs_diff_bp": []},
        )
        w["valid_diff"].append(int(va.sum() - vb.sum()))
        if bo.sum() > 2:
            ga, gb = c.gross[bo], f * cb.gross[bo]
            if ga.std() > 0 and gb.std() > 0:
                w["corr"].append(float(np.corrcoef(ga, gb)[0, 1]))
            w["max_abs_diff_bp"].append(float(np.abs(ga - gb).max()))
            w["cost_max_abs_diff_bp"].append(float(np.abs(c.cost[bo] - f * cb.cost[bo]).max()))
    return {
        w: {
            "cells": len(d["valid_diff"]),
            "cells_with_valid_count_diff": int(sum(x != 0 for x in d["valid_diff"])),
            "corr_min": round(min(d["corr"]), 4),
            "corr_median": round(float(np.median(d["corr"])), 5),
            "max_abs_diff_bp_median": round(float(np.median(d["max_abs_diff_bp"])), 4),
            "max_abs_diff_bp_max": round(max(d["max_abs_diff_bp"]), 3),
            "cost_max_abs_diff_bp": float(max(d["cost_max_abs_diff_bp"])) < 1e-9,
        }
        for w, d in by_win.items()
    }


def swaps(st: Mapping[str, Any], out: dict[str, Any]) -> None:
    """As built, one component swapped at a time, held-cell agreement and the lag sweep."""
    cal, market = st["cal"], st["market"]
    rows: dict[str, Run] = {}
    rows["A as built (lag 10, common-scale equal risk, skip overlaps, W2 to T)"] = run_a(
        market, st["clocksA"]
    )
    rows["B as built (auto lag, min(1/sd,1/conc), W2 to T-1)"] = run_b(st)
    rows["A, training lag auto"] = run_a(market, st["clocksA"], lag="auto")
    rows["A, B's per-cell cap sizing"] = run_a(market, st["clocksA"], size="B")
    rows["A, no overlap skip"] = run_a(market, st["clocksA"], skip=False)
    rows["B, training lag 10"] = run_b(st, lag=10)
    rows["B, pure equal risk (no per-cell cap)"] = run_b(st, size="pure")
    rows["B, A's sizing (per-year common scale)"] = run_b(st, size="A")
    rows["B, test year by event date"] = run_b(st, test_by_event=True)
    st0 = {**st, "fps": []}
    rows["B, no OPS-1 exclusion"] = run_b(st0)
    m0 = dataclasses.replace(market, buyback=np.zeros(len(market.sessions), dtype=bool))
    rows["A, no OPS-1 exclusion"] = run_a(m0, st["clocksA"])
    out["as_built_and_swaps"] = {k: book_stats(net, cal.year) for k, (net, _) in rows.items()}
    out["held_agreement"] = {
        "as_built": agreement(rows[next(iter(rows))][1], run_b(st)[1]),
        "both_lag_auto": agreement(
            run_a(market, st["clocksA"], lag="auto")[1], run_b(st, lag="auto")[1]
        ),
        "both_lag_10": agreement(run_a(market, st["clocksA"])[1], run_b(st, lag=10)[1]),
    }
    sweep: dict[str, dict[str, float]] = {}
    for lag in (0, 1, 2, 3, 4, 5, 6, 8, 10, 12, "auto"):  # A: own sizing; B: constant 1/sd
        sweep[str(lag)] = {
            "A": book_stats(run_a(market, st["clocksA"], lag=lag)[0], cal.year)["sharpe"],
            "B": book_stats(run_b(st, lag=lag, size="pure")[0], cal.year)["sharpe"],
        }
    out["lag_sweep"] = sweep


def corrected(st: Mapping[str, Any], out: dict[str, Any], n_placebo: int) -> None:
    """Both builds corrected to the rulings (and with lag 10), their agreement and placebo."""
    cal = st["cal"]
    A.price_before = price_before_tm1
    try:
        minutes = sorted({int(m) for e in st["clocksA"].values() for m in e.minute if m >= 0})
        market_w2 = A.load_market(minutes)
    finally:
        A.price_before = ORIG["A.price_before"]
    rows2 = {
        "A, W2 to T-1 only": run_a(market_w2, st["clocksA"]),
        CORR_A: run_a(market_w2, st["clocksA"], lag="auto", skip=False),
        CORR_B: run_b(st, lag="auto", size="A"),
        "A corrected but lag 10": run_a(market_w2, st["clocksA"], lag=10, skip=False),
        "B corrected but lag 10": run_b(st, lag=10, size="A"),
        "B, auto lag, constant 1/sd (no cap)": run_b(st, lag="auto", size="pure"),
    }
    out["corrected"] = {k: book_stats(n, cal.year) for k, (n, _) in rows2.items()}
    out["corrected_2013_2018"] = {
        k: book_stats(n, cal.year, 2013, 2018)["sharpe"] for k, (n, _) in rows2.items()
    }
    me = frozenset({"month_end"})
    ex_a = run_a(market_w2, st["clocksA"], lag="auto", skip=False, drop=me)[0]
    ex_b = run_b(st, lag="auto", size="A", drop=me)[0]
    out["corrected_ex_month_end_2019_2024"] = {
        "A": book_stats(ex_a, cal.year),
        "B": book_stats(ex_b, cal.year),
    }
    out["held_agreement"]["corrected"] = agreement(rows2[CORR_A][1], rows2[CORR_B][1])
    na, nb = rows2[CORR_A][0], rows2[CORR_B][0]
    m = (cal.year >= 2019) & (cal.year <= 2024)
    out["corrected_daily_corr_2019_2024"] = round(float(np.corrcoef(na[m], nb[m])[0, 1]), 4)

    if n_placebo:
        placebo(st, market_w2, out, n_placebo)


def w3_start_diff(st: Mapping[str, Any]) -> dict[str, dict[str, int]]:
    """Events where A's price one minute after the event differs from B's by more than 0.25 bp.

    A falls back to an earlier bar when the release-minute bar is missing; B takes the next bar.
    """
    market = st["market"]
    w3 = {}
    for root in B.TREASURY:
        tot = dif = 0
        for c in B.CLOCKS:
            ck = st["clocksB"][c]
            if not ck.timed:
                continue
            for k, s in zip(ck.d, ck.slot, strict=True):
                a = market.legs[root].after[B.SLOTS[s]][k]
                b = st["bases"][root].post[s, k]
                if np.isfinite(a) and np.isfinite(b):
                    tot += 1
                    dif += int(abs(a - b) > 0.25)
        w3[root] = {"events": int(tot), "abs_diff_gt_0.25bp": int(dif)}
    return w3


def placebo(st: Mapping[str, Any], market_w2: Any, out: dict[str, Any], n_placebo: int) -> None:
    """Placebo of the corrected machines (each build's own fake-calendar rule)."""
    cal = st["cal"]
    sh_b, sh_a = [], []
    rng = np.random.default_rng(A.SEED)
    pool = A.nonclock_pool(market_w2.sessions, st["clocksA"])
    for k in range(n_placebo):
        fake, _ = B.placebo_clocks(st["clocksB"], cal, np.random.default_rng(B.SEED + k))
        sh_b.append(book_stats(run_b(st, fake, lag="auto", size="A")[0], cal.year)["sharpe"])
        fa, _ = A.fake_clocks(market_w2.sessions, st["clocksA"], pool, rng)
        sh_a.append(book_stats(run_a(market_w2, fa, lag="auto", skip=False)[0], cal.year)["sharpe"])
    for name, sh, key in (("B", sh_b, CORR_B), ("A", sh_a, CORR_A)):
        v = np.nan_to_num(np.array(sh))
        real = out["corrected"][key]["sharpe"]
        out[f"placebo_corrected_{name}"] = {
            "n": n_placebo,
            "p50": round(float(np.median(v)), 3),
            "p95": round(float(np.percentile(v, 95)), 3),
            "real_percentile": float(100 * ((v < real).mean() + 0.5 * (v == real).mean())),
        }


def main(n_placebo: int) -> None:
    """Run every comparison and write ``recon_results.json``."""
    st = load_all()
    if list(st["market"].sessions) != list(st["cal"].days):
        msg = "the two builds use different session calendars"
        raise ValueError(msg)
    out: dict[str, Any] = {"note": "CLOCKWF-1 reconciliation of b42a and b42b; aggregates only"}
    out["clock_events"] = clock_events(st)
    out["cell_returns_2010_2018"] = cell_returns(st)
    swaps(st, out)
    corrected(st, out, n_placebo)
    out["w3_start_diff"] = w3_start_diff(st)
    if max(A.LOADED_MAX).isoformat() >= "2025-01-01" or max(B.LOADED.values()) >= "2025-01-01":
        msg = "seal breached"
        raise ValueError(msg)
    (OUT / "recon_results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    show = {k: out[k] for k in ("as_built_and_swaps", "corrected")}
    print(json.dumps(show, indent=1, default=str)[:6000])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--placebo", type=int, default=200)
    main(ap.parse_args().placebo)
