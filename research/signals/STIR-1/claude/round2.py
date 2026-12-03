#!/usr/bin/env python3
"""STIR-1 round 2 (Claude): the ten variants of ``round2_declared.json``, scored on development.

Usage: uv run --locked python research/signals/STIR-1/claude/round2.py

Reuses the round-1 code (``study.py``) for data, calendar, final values and statistics. A variant
changes only what the declaration names: the cost (one exchange spread order: one 0.25 bp spread
tick + USD 2.50 per contract per leg), a condition known at entry (RRP of the previous business
day below USD 100 billion), quarter-end months, and H3's entry and exit days. The pick is the
highest development NW t among variants with at least 12 development trades. Writes
``round2.json`` next to this file. The holdout is not in the extract.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("stir1_study", HERE / "study.py")
assert _spec is not None
assert _spec.loader is not None
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)

SPREAD_TICK_BP = 0.25
FEE_BP = st.FEE_USD / st.USD_PER_BP
RRP_GATE_BN = 100.0
MIN_DEV_TRADES = 12


def spread_cost(ticks: float = 1.0) -> float:
    """One exchange spread order round trip, bp: spread ticks + the fee on both legs."""
    return ticks * SPREAD_TICK_BP + 2 * FEE_BP


def h3_trades(mk: st.Market, entry_before: int, exit_after: int) -> list[dict[str, object]]:
    """H3 with a chosen entry (business days before the tax date) and exit (days after)."""
    out = []
    for y in range(2018, 2025):
        for mo in st.TAX_MONTHS:
            month = pd.Period(f"{y}-{mo:02d}", "M")
            if not st.WINDOWS["development"][0] <= month <= st.WINDOWS["validation"][1]:
                continue
            d = dt.date(y, mo, 15)
            i = st.bday_index(mk, d)
            if mk.bdays[i] != d:
                i += 1
            if i + exit_after >= len(mk.bdays) or i - entry_before < 0:
                continue
            ent = st.settle_on_or_before(mk, month, mk.bdays[i - entry_before])
            ext = st.settle_on_or_after(mk, month, mk.bdays[i + exit_after])
            if ent and ext:
                out.append(st.trade_row(mk, f"H3_e{entry_before}_x{exit_after}", month, month,
                                        side=-1, entry=ent, exit_=ext))  # fmt: skip
    return out


def trades_for(mk: st.Market, v: dict[str, object]) -> pd.DataFrame:
    """The trades of one declared variant, with the spread-order cost and window labels."""
    hyp = v["hyp"]
    if hyp == "H1":
        t = pd.DataFrame(st.h1_trades(mk, int(v["ahead"])))  # type: ignore[call-overload]
        by_contract = True
    elif hyp == "H2":
        t = pd.DataFrame(st.h2_trades(mk, int(v["k_min"])))  # type: ignore[call-overload]
        by_contract = False
    else:
        t = pd.DataFrame(h3_trades(mk, int(v["entry_bd_before"]), int(v["exit_bd_after"])))  # type: ignore[call-overload]
        by_contract = False
    t["window"] = st.assign_window(t, by_contract)
    t = t[t["window"] != "holdout"].copy()
    if v.get("months") == "quarter_end":
        t = t[t["quarter_end"]]
    if v.get("condition") == "rrp_below_100bn":
        t = t[t["rrp_prev_bn"] < RRP_GATE_BN]
    t["cost_bp"] = spread_cost()
    t["net_bp"] = t["gross_bp"] - t["cost_bp"]
    t["net_stress_bp"] = t["gross_bp"] - spread_cost(1.5)
    return t


def main() -> int:
    """Score every declared variant; pick on development; write round2.json."""
    decl = json.loads((HERE / "round2_declared.json").read_text())
    mk = st.load()
    res: dict[str, object] = {"declared": decl["variants"], "spread_cost_bp": spread_cost(),
                              "spread_stress_bp": spread_cost(1.5)}  # fmt: skip
    rows: dict[str, dict[str, object]] = {}
    for v in decl["variants"]:
        t = trades_for(mk, v)
        rows[v["id"]] = {w: st.stats(t[t["window"] == w]) for w in st.WINDOWS}
    dev_t = {k: float(r["development"].get("nw_t", math.nan)) for k, r in rows.items()}  # type: ignore[union-attr]
    p = {k: st.one_sided_p(x) for k, x in dev_t.items()}
    hp = st.holm(p)
    for k, r in rows.items():
        r["p_one_sided"], r["holm_p"] = p[k], hp[k]
    eligible = {k: x for k, x in dev_t.items()
                if int(rows[k]["development"].get("n_trades", 0)) >= MIN_DEV_TRADES  # type: ignore[union-attr]
                and math.isfinite(x)}  # fmt: skip
    pick = max(eligible, key=eligible.__getitem__)
    d, v = rows[pick]["development"], rows[pick]["validation"]
    gate = {
        "dev_mean_net_positive": float(d["mean_net_bp"]) > 0,  # type: ignore[index]
        "dev_t_at_least_1": float(d["nw_t"]) >= 1.0,  # type: ignore[index]
        "val_mean_net_positive": float(v.get("mean_net_bp", -1)) > 0,  # type: ignore[union-attr]
        "dev_stress_positive": float(d["stress_mean_net_bp"]) > 0,  # type: ignore[index]
    }
    gate["passes"] = all(gate.values())
    sr = np.array([float(r["development"].get("mean_net_bp", math.nan)) for r in rows.values()])  # type: ignore[union-attr]
    res |= {"variants": rows, "pick": pick, "gate": gate, "n_variants": len(rows),
            "dev_mean_net_range": [float(np.nanmin(sr)), float(np.nanmax(sr))]}  # fmt: skip
    (HERE / "round2.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    for k, r in rows.items():
        print(k, {w: {m: r[w].get(m) for m in ("n_trades", "mean_net_bp", "nw_t")}  # type: ignore[union-attr]
                  for w in st.WINDOWS}, "holm", r["holm_p"])  # fmt: skip
    print("pick", pick, gate)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
