"""CLOCKWF-1 capacity: USD per day of the frozen clock book as the order size grows.

The frozen machine ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (sha256 checked; not
modified) picks the cells and the equal-risk weights at the decision size (USD 3k DV01 per unit).
This script keeps those cells and weights, scales the unit to K thousand USD DV01 and re-prices only
the execution cost. Cost conventions:

* ``nominal`` (the frozen machine's own): every netted order pays the desk-v1 cost per order at
  the unit size K, whatever its fraction of a unit (reproduces the frozen Sharpe at K = 3).
* ``actual``: every netted order pays the cost at its own size ``|q| K`` (a sensitivity).

The red pack keeps tick-v1 (cost per contract does not depend on size). Desk-v1 sizes above an
instrument's fitted range are extrapolated linearly and flagged. Two runs, as the frozen machine:
test years 2013-2024 with data sealed at 2024-12-31 (the 2019-2024 decision period), and the
post-pass read (test years 2025-2026, data through 2026-11-30). The 2025-2026 window was already
read once by the frozen post-pass run on 2026-12-09; it is re-read here for capacity only.

Outputs: ``clockwf1_capacity_results.json`` next to this file (desk-v1 only, aggregates) and
``data/private/clockwf1_capacity_private.json`` (desk-v2 view; private, never committed). Run from
the repo root::

    uv run --locked python research/book/clockwf1_capacity/capacity.py
"""

import hashlib
import importlib.util
import json
import math
import sys
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Curve = Callable[[FloatArray], FloatArray]

HERE: Final = Path(__file__).resolve().parent
FROZEN: Final = REPO_ROOT / "research/signals/L0/claude/b42_recon/clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
OUT_PUBLIC: Final = HERE / "clockwf1_capacity_results.json"
OUT_PRIVATE: Final = DATA_DIR / "private" / "clockwf1_capacity_private.json"
V2_FILE: Final = DATA_DIR / "private" / "desk_v2_curve.toml"
SIZES: Final = (3.0, 5.0, 10.0, 15.0, 20.0)
GRID: Final = np.round(np.arange(0.5, 100.0001, 0.1), 1)
SHARPE_FLOOR: Final = 0.7
ANNUAL: Final = 252.0
USD_PER_BP_PER_K: Final = 1000.0  # one unit of K thousand USD DV01 earns 1000 K USD per bp
# The frozen outputs this script must reproduce at K = 3 (nominal desk-v1), full book.
EXPECTED: Final = {"2019-2024": 1.0405, "2025-2026": 1.2527}
RUNS: Final = {"2019-2024": False, "2025-2026": True}  # period -> post-pass read
POSTPASS_NOTE: Final = (
    "2025-2026 loads data through 2026-11-30 with the frozen machine's --post-pass-read path. That "
    "window was already read once by the frozen post-pass run on 2026-12-09 "
    "(clockwf1_postpass.json); this capacity analysis re-reads it under the same rules, selects "
    "nothing on it and fits no parameter to it."
)


def load_frozen() -> ModuleType:
    """Import the frozen machine after checking its sha256."""
    sha = hashlib.sha256(FROZEN.read_bytes()).hexdigest()
    if sha != FROZEN_SHA:
        msg = f"frozen machine changed: sha256 {sha}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_capacity", FROZEN)
    if spec is None or spec.loader is None:
        msg = "cannot load the frozen machine"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ netted orders


@dataclass(frozen=True, slots=True, kw_only=True)
class Orders:
    """Netted orders of the book (one row per base, contract and minute) and the daily gross."""

    gross_bp: FloatArray  # daily gross P&L, bp per unit
    base: IntArray  # index into BASES
    sess: IntArray
    absq: FloatArray  # |netted quantity| in units
    side_3k: FloatArray  # the frozen machine's cost per unit order on that session (bp)


def netted_orders(fz: ModuleType, bases: Sequence[Any], legs: Any, n: int, slots: Any) -> Orders:  # noqa: PLR0915
    """The frozen ``ledger`` (copied), returning the netted orders instead of their cost."""
    gross = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    smin = slots.array
    day, mark = fz.DAY, fz.MARK_MIN

    def add(bi: int, contracts: IntArray, time: IntArray, qty: FloatArray) -> None:
        width = contracts.shape[1]
        for j in range(width):
            tb.append(np.full(len(time), bi, dtype=np.int64))
            tc.append(contracts[:, j])
            tt.append(time)
            tq.append(qty / width)

    for bi, base in enumerate(bases):
        m = legs.base == bi
        if not m.any():
            continue
        r0 = np.nan_to_num(base.r)
        mm = m & (legs.kind == fz.KIND_MM)
        if mm.any():
            a, b, s = legs.a[mm], legs.b[mm], legs.size[mm]
            for off in range(1, int((b - a).max()) + 1):
                keep = a + off <= b
                np.add.at(gross, (a + off)[keep], s[keep] * r0[(a + off)[keep]])
                inner = keep & (a + off < b)
                inner &= base.has_mark[np.minimum(a + off, n - 1)]
                if inner.any():
                    j = (a + off)[inner]
                    add(bi, base.into[j], j * day + mark, -s[inner])
                    add(bi, base.after[j], j * day + mark, s[inner])
            add(bi, base.after[a], a * day + mark, s)
            add(bi, base.into[b], b * day + mark, -s)
        pre = m & (legs.kind == fz.KIND_PRE)
        if pre.any():
            a, d, sl, s = legs.a[pre], legs.d[pre], legs.slot[pre], legs.size[pre]
            np.add.at(gross, d, s * base.pre[sl, d])
            add(bi, base.after[a], a * day + mark, s)
            add(bi, base.into[d], d * day + smin[sl] - 1, -s)
        post = m & (legs.kind == fz.KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * day + smin[sl] + 1, s)
            add(bi, base.into[d], d * day + mark, -s)
    trades = pd.DataFrame(
        {
            "base": np.concatenate(tb),
            "contract": np.concatenate(tc),
            "time": np.concatenate(tt),
            "qty": np.concatenate(tq),
        }
    )
    net = trades.groupby(["base", "contract", "time"], sort=False)["qty"].sum().reset_index()
    q = net["qty"].abs().to_numpy()
    keep = q > 1e-12
    sess = (net["time"].to_numpy() // day).astype(np.int64)[keep]
    bidx = net["base"].to_numpy().astype(np.int64)[keep]
    side = np.empty(len(sess))
    for bi, base in enumerate(bases):
        sel = bidx == bi
        side[sel] = base.side[sess[sel]]
    return Orders(gross_bp=gross, base=bidx, sess=sess, absq=q[keep], side_3k=side)


# ------------------------------------------------------------------ cost curves


def v1_curves(
    desk: Mapping[str, desk_cost.DeskCost], roots: Sequence[str], *, hold_edge: bool = False
) -> dict[str, Curve]:
    """Desk-v1 cost per order (bp) by order size (k), extrapolated linearly.

    With ``hold_edge`` the cost above the fitted range never falls below its value at the top of
    the range (a conservative extrapolation for roots whose fitted cost falls with size).
    """
    out: dict[str, Curve] = {}
    for r in roots:
        m = desk[r]
        edge = max(m.c1_bp + m.c2_bp_per_k * m.dv01_max_k, 0.0)

        def curve(k: FloatArray, m: desk_cost.DeskCost = m, edge: float = edge) -> FloatArray:
            c = np.maximum(m.c1_bp + m.c2_bp_per_k * k, 0.0)
            return np.where(k > m.dv01_max_k, np.maximum(c, edge), c) if hold_edge else c

        out[r] = curve
    return out


def v2_curve() -> Curve:
    """Owner's desk-v2 ZN/TY curve: linear through the two given points, extrapolated."""
    v = tomllib.loads(V2_FILE.read_text())
    k0, c0, k1, c1 = (float(v[x]) for x in ("k_small", "cost_small_bp", "k_big", "cost_big_bp"))
    slope = (c1 - c0) / (k1 - k0)
    return lambda k: np.maximum(c0 + slope * (k - k0), 0.0)


def daily_cost_bp(
    o: Orders, names: Sequence[str], curves: Mapping[str, Curve], k: float, *, actual: bool, n: int
) -> FloatArray:
    """Daily cost in bp per unit at unit size ``k`` (pack keeps the frozen tick-v1 cost)."""
    per = o.side_3k.copy()
    for bi, name in enumerate(names):
        if name not in curves:
            continue
        sel = o.base == bi
        size = o.absq[sel] * k if actual else np.full(int(sel.sum()), k)
        per[sel] = curves[name](size)
    return np.bincount(o.sess, weights=o.absq * per, minlength=n)


# ------------------------------------------------------------------ statistics


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series (0 when flat)."""
    sd = float(x.std(ddof=1))
    return float(x.mean()) / sd * math.sqrt(ANNUAL) if sd > 0 else 0.0


def usd_stats(gross: FloatArray, net: FloatArray, year: IntArray) -> dict[str, Any]:
    """USD per day statistics of one period (every session, flat days = 0)."""
    t10 = newey_west_t(net, 10) if net.std() > 0 else 0.0
    return {
        "gross_mean_usd_day": round(float(gross.mean()), 1),
        "net_mean_usd_day": round(float(net.mean()), 1),
        "net_sd_usd_day": round(float(net.std(ddof=1)), 1),
        "sharpe_net": round(sharpe(net), 3),
        "sharpe_gross": round(sharpe(gross), 3),
        "nw_t_lag10_net": round(float(t10), 3),
        "worst_day_net_usd": round(float(net.min()), 1),
        "best_day_net_usd": round(float(net.max()), 1),
        "net_usd_per_year": round(float(net.mean()) * ANNUAL, 0),
        "years_positive": int(sum(net[year == y].sum() > 0 for y in np.unique(year))),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Period:
    """Everything one period needs to price the book at any size."""

    name: str
    mask: npt.NDArray[np.bool_]
    year: IntArray
    orders: Orders
    names: tuple[str, ...]
    n: int


def price(
    p: Period, curves: Mapping[str, Curve], k: float, *, actual: bool
) -> tuple[FloatArray, FloatArray]:
    """Daily gross and net USD of the period at unit size ``k``."""
    cost = daily_cost_bp(p.orders, p.names, curves, k, actual=actual, n=p.n)
    scale = USD_PER_BP_PER_K * k
    return scale * p.orders.gross_bp[p.mask], scale * (p.orders.gross_bp - cost)[p.mask]


def size_table(
    p: Period, curves: Mapping[str, Curve], ranges: Mapping[str, float], *, actual: bool
) -> dict[str, Any]:
    """Statistics at each reported size, with the extrapolation flag."""
    traded = traded_roots(p)
    out: dict[str, Any] = {}
    for k in SIZES:
        g, x = price(p, curves, k, actual=actual)
        top = k * float(p.orders.absq.max()) if actual else k
        out[f"{k:g}k"] = {
            **usd_stats(g, x, p.year),
            "extrapolated_roots": [r for r in traded if r in ranges and top > ranges[r]],
        }
    return out


def grid_view(p: Period, curves: Mapping[str, Curve], *, actual: bool) -> dict[str, Any]:
    """Size of the highest expected net USD per day and the size where Sharpe falls below 0.7."""
    rows = []
    for k in GRID:
        g, x = price(p, curves, float(k), actual=actual)
        rows.append((float(k), float(x.mean()), sharpe(x), float(g.mean())))
    arr = np.array(rows)
    best = int(np.argmax(arr[:, 1]))
    below = np.flatnonzero(arr[:, 2] < SHARPE_FLOOR)
    first_below = int(below[0]) if len(below) else None
    out: dict[str, Any] = {
        "grid_k": [float(GRID[0]), float(GRID[-1]), 0.1],
        "max_net_usd_day": {
            "k": arr[best, 0],
            "net_mean_usd_day": round(arr[best, 1], 1),
            "sharpe_net": round(arr[best, 2], 3),
            "at_grid_edge": best == len(arr) - 1,
        },
        "sharpe_below_0.7": None,
    }
    if first_below is not None:
        last_ok = max(first_below - 1, 0)
        out["sharpe_below_0.7"] = {
            "first_k_below": arr[first_below, 0],
            "last_k_at_or_above": arr[last_ok, 0] if first_below > 0 else None,
            "net_mean_usd_day_at_last_ok": round(arr[last_ok, 1], 1) if first_below > 0 else None,
            "sharpe_at_last_ok": round(arr[last_ok, 2], 3) if first_below > 0 else None,
        }
    return out


def traded_roots(p: Period) -> list[str]:
    """Bases with netted orders in the period."""
    used = np.unique(p.orders.base[p.mask[p.orders.sess]])
    return [p.names[int(i)] for i in used]


def turnover(p: Period) -> dict[str, Any]:
    """Netted order units per day by base, and the gross bp per order unit (break-even cost)."""
    in_p = p.mask[p.orders.sess]
    days = int(p.mask.sum())
    units = {
        p.names[int(i)]: round(float(p.orders.absq[in_p & (p.orders.base == i)].sum()) / days, 4)
        for i in np.unique(p.orders.base[in_p])
    }
    total = float(p.orders.absq[in_p].sum())
    return {
        "order_units_per_day_by_base": units,
        "order_units_per_day": round(total / days, 4),
        "gross_bp_per_order_unit_breakeven": round(
            float(p.orders.gross_bp[p.mask].sum()) / total, 5
        ),
    }


# ------------------------------------------------------------------ per-event edge


def rebase(fz: ModuleType, base: Any, side_bp: float) -> Any:
    """A Treasury base with every order costing ``side_bp`` (rolls two orders)."""
    return fz.make_base(
        base.name,
        r=base.r,
        has_mark=base.has_mark,
        side=np.full(len(base.r), side_bp),
        roll_unit=np.where(base.roll_unit > 0, 2.0 * side_bp, 0.0),
        into=base.into,
        after=base.after,
        pre=base.pre,
        post=base.post,
    )


def event_edge(
    fz: ModuleType, held: Sequence[Any], bases_by_k: Mapping[float, Mapping[str, Any]]
) -> dict[str, Any]:
    """Gross bp per event of held cells (one unit, direction applied) and standalone net by size."""
    g_parts, w_parts, inst = [], [], []
    net_parts: dict[float, list[FloatArray]] = {k: [] for k in bases_by_k}
    for h in held:
        m = h.test
        if not m.any():
            continue
        g_parts.append(h.sign * h.cell.gross[m])
        w_parts.append(np.full(int(m.sum()), h.weight))
        inst.extend([h.cell.instrument] * int(m.sum()))
        for k, bases in bases_by_k.items():
            cost = np.zeros(int(m.sum()))
            for b, f in fz.INSTRUMENTS[h.cell.instrument]:
                _, c, _ = fz.leg_stats(bases[b], h.cell.sp)
                cost = cost + abs(f) * np.nan_to_num(c[m])
            net_parts[k].append(h.sign * h.cell.gross[m] - cost)
    g = np.concatenate(g_parts)
    w = np.concatenate(w_parts)
    q = np.percentile(g, [5, 10, 25, 50, 75, 90, 95])
    out: dict[str, Any] = {
        "events": len(g),
        "gross_bp_mean": round(float(g.mean()), 4),
        "gross_bp_weighted_mean": round(float((w * g).sum() / w.sum()), 4),
        "gross_bp_sd": round(float(g.std(ddof=1)), 4),
        "gross_bp_mean_abs": round(float(np.abs(g).mean()), 4),
        "hit_rate_gross": round(float((g > 0).mean()), 4),
        "gross_bp_percentiles_5_10_25_50_75_90_95": [round(float(v), 4) for v in q],
        "events_by_instrument": dict(sorted(pd.Series(inst).value_counts().to_dict().items())),
        "standalone_net_bp_mean_by_size": {
            f"{k:g}k": round(float(np.concatenate(v).mean()), 4) for k, v in net_parts.items()
        },
        "standalone_hit_rate_net_by_size": {
            f"{k:g}k": round(float((np.concatenate(v) > 0).mean()), 4) for k, v in net_parts.items()
        },
    }
    return out


# ------------------------------------------------------------------ driver


def run_period(
    fz: ModuleType, name: str, *, post_pass: bool, v2: Curve
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Public (desk-v1) and private (desk-v2) results of one period."""
    cfg = fz.make_config(None, post_pass=post_pass)
    inp = fz.load_inputs(cfg)
    cal = inp.cal
    mach = fz.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=cfg.test_years,
        lag=fz.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    lo, hi = fz.PERIODS[name]
    years = [y for y in cfg.test_years if lo <= y <= hi]
    frozen = fz.period_stats(mach.net["full"], cal, years)
    if abs(frozen["sharpe"] - EXPECTED[name]) > 1e-9:
        msg = f"{name}: frozen Sharpe {frozen['sharpe']} != {EXPECTED[name]}"
        raise RuntimeError(msg)
    every = [h for y in cfg.test_years for h in mach.held[y]]
    base_list = [inp.bases[b] for b in fz.BASES]
    orders = netted_orders(fz, base_list, fz.book_legs(every), cal.n, inp.slots)
    mask = np.isin(cal.year, years)
    p = Period(name=name, mask=mask, year=cal.year[mask], orders=orders, names=fz.BASES, n=cal.n)
    desk = desk_cost.load()
    v1 = v1_curves(desk, fz.TREASURY)
    v1_held = v1_curves(desk, fz.TREASURY, hold_edge=True)
    ranges = {r: desk[r].dv01_max_k for r in fz.TREASURY}

    # Reproduction: the copied ledger and the desk-v1 curve at K = 3 give the frozen daily net.
    ref = orders.gross_bp - daily_cost_bp(orders, fz.BASES, {}, 3.0, actual=False, n=cal.n)
    via_curve = orders.gross_bp - daily_cost_bp(orders, fz.BASES, v1, 3.0, actual=False, n=cal.n)
    err = max(
        float(np.abs(ref - mach.net["full"]).max()),
        float(np.abs(via_curve - mach.net["full"]).max()),
    )
    if err > 1e-10:
        msg = f"{name}: copied ledger differs from the frozen ledger by {err}"
        raise RuntimeError(msg)
    repro = {
        "frozen_sharpe": frozen["sharpe"],
        "reproduced_sharpe": round(sharpe(via_curve[mask]), 4),
        "max_abs_daily_diff_bp": err,
        "frozen_mean_daily_net_bp": frozen["mean_daily_net_bp"],
    }
    held = [h for y in years for h in mach.held[y]]
    bases_by_k = {
        k: {
            **{b: rebase(fz, inp.bases[b], float(v1[b](np.array([k]))[0])) for b in fz.TREASURY},
            "PACK": inp.bases["PACK"],
        }
        for k in SIZES
    }
    cells = {
        str(y): [
            {"cell": h.cell.key, "sign": h.sign, "relative_weight": round(h.weight, 4)}
            for h in mach.held[y]
        ]
        for y in years
    }
    public = {
        "years": years,
        "sessions": int(mask.sum()),
        "data_end": cfg.data_end.isoformat(),
        "post_pass_read": post_pass,
        "reproduction_at_3k": repro,
        "cells_held": cells,
        "turnover": turnover(p),
        "desk_v1_nominal": {
            "by_size": size_table(p, v1, ranges, actual=False),
            "grid": grid_view(p, v1, actual=False),
        },
        "desk_v1_actual_order_size": {
            "by_size": size_table(p, v1, ranges, actual=True),
            "grid": grid_view(p, v1, actual=True),
        },
        "desk_v1_nominal_cost_held_at_range_edge": {
            "by_size": size_table(p, v1_held, ranges, actual=False),
            "grid": grid_view(p, v1_held, actual=False),
        },
        "event_edge": event_edge(fz, held, bases_by_k),
    }
    v2_zn = {**v1, "ZN": v2}
    v2_all = dict.fromkeys(fz.TREASURY, v2)
    private = {"years": years}
    for label, curves in (("desk_v2_zn_v1_rest", v2_zn), ("desk_v2_all_treasury", v2_all)):
        for conv, actual in (("nominal", False), ("actual_order_size", True)):
            private[f"{label}_{conv}"] = {
                "by_size": size_table(p, curves, {}, actual=actual),
                "grid": grid_view(p, curves, actual=actual),
            }
    return public, private


def main() -> int:
    """Run both periods and write the public and private outputs."""
    fz = load_frozen()
    v2 = v2_curve()
    public: dict[str, Any] = {
        "card": "CLOCKWF-1",
        "analysis": "capacity by order size",
        "frozen_machine": "research/signals/L0/claude/b42_recon/clockwf1_frozen.py",
        "frozen_sha256": FROZEN_SHA,
        "sizes_k_usd_dv01_per_unit": list(SIZES),
        "conventions": {
            "unit": "one unit = K thousand USD DV01; the frozen cells and weights (r / sd per "
            "cell, at most one unit of summed absolute DV01 per clock) are kept, only scaled",
            "desk_v1_nominal": "the frozen machine's rule: each netted order pays the desk-v1 "
            "cost per order at size K, times its quantity in units",
            "desk_v1_actual_order_size": "each netted order pays the desk-v1 cost at its own "
            "size |q| K (sensitivity)",
            "pack": "tick-v1, independent of size",
            "extrapolation": "sizes above an instrument's fitted desk-v1 range are extrapolated "
            "linearly; flagged per size in extrapolated_roots. Variant "
            "desk_v1_nominal_cost_held_at_range_edge: above the range the cost never falls below "
            "its value at the top of the range",
            "post_pass": POSTPASS_NOTE,
        },
        "periods": {},
    }
    private: dict[str, Any] = {
        "PRIVATE": "desk-v2 view; never commit or print",
        "desk_v2_rule": "ZN: per-order cost linear through the owner's two points, extrapolated "
        "linearly beyond them; other Treasury roots desk-v1 (desk_v2_zn_v1_rest) or the ZN curve "
        "applied to every root as an optimistic bound (desk_v2_all_treasury); pack tick-v1",
        "post_pass": POSTPASS_NOTE,
        "periods": {},
    }
    for name, post_pass in RUNS.items():
        pub, prv = run_period(fz, name, post_pass=post_pass, v2=v2)
        public["periods"][name] = pub
        private["periods"][name] = prv
        print(f"{name}: done", file=sys.stderr)
    OUT_PUBLIC.write_text(json.dumps(public, indent=1, default=str) + "\n")
    OUT_PRIVATE.write_text(json.dumps(private, indent=1, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
