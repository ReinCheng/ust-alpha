#!/usr/bin/env python3
"""REB-1 round 2 (Claude): the ten variants of ``round2_declared.json``, scored on development.

Usage: uv run --locked python research/signals/REB-1/claude/round2.py

Reuses the round-1 code (``study.py``): marks, signals, weight, P&L with the desk cost per order at
USD 3k DV01 and the stress. Filters use only information known at the decision: the |w| cut point
from development only, the scheduled FOMC and BLS 08:30 calendars. Writes ``round2.json``.
"""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import reb1

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("reb1_study", HERE / "study.py")
assert _spec is not None
assert _spec.loader is not None
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)


def event_days() -> set[object]:
    """Scheduled FOMC statement days and BLS 08:30 release days."""
    f = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc = set(pd.to_datetime(f.loc[f["scheduled"] == 1, "date"]).dt.date)
    b = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    return fomc | set(pd.to_datetime(b["date"]).dt.date)


def main() -> int:
    """Score the ten declared variants; pick on development; write round2.json."""
    decl = json.loads((HERE / "round2_declared.json").read_text())
    costs = desk_cost.load(reb1.study_dir() / "desk_cost.toml")
    ins = pd.read_parquet(reb1.study_dir() / "instruments.parquet")
    inc = ins[ins["min_price_increment"].notna()]
    ticks = {r: float(inc.loc[inc["root"] == r, "min_price_increment"].median())
             for r in st.DURATION}  # fmt: skip
    rates = {r: st.front_returns(r) for r in ("ZN", "ZB", "UB")}
    es = st.es_returns()
    days = sorted(set(rates["ZN"].index) & set(es.index))
    zn, e = rates["ZN"].reindex(days), es.reindex(days)
    last_day, last5, first = st.month_end_flags(days)
    args = (e["r"].to_numpy(float), zn["r"].to_numpy(float), e["r_dec"].to_numpy(float))
    thr, cal = st.signals(*args, zn["r_dec"].to_numpy(float), last_day)
    idx = pd.Index(days)
    w = {"combined": pd.Series(st.weight(thr, cal, last5, first), index=idx),
         "threshold_only": pd.Series(-thr / 0.015, index=idx)}  # fmt: skip
    dev_mask = pd.Series([st.WINDOWS["development"][0] <= d <= st.WINDOWS["development"][1]
                          for d in days], index=idx)  # fmt: skip
    cut = float(w["combined"].abs()[dev_mask].quantile(0.75))
    nxt_event = pd.Series([d in event_days() for d in days], index=idx).shift(-1, fill_value=False)
    alt = pd.Series(np.arange(len(days)) % 2 == 0, index=idx)
    rows: dict[str, dict[str, object]] = {}
    for v in decl["variants"]:
        pos = -np.sign(w[v["weight"]])
        f = v.get("filter", "")
        if f.startswith("|w|"):
            pos = pos.where(w["combined"].abs() >= cut, 0.0)
        elif f.startswith("flat when"):
            pos = pos.where(~nxt_event, 0.0)
        if v.get("hold", "").startswith("two"):
            pos = pos.where(alt).ffill().fillna(0.0)
        d = st.pnl(pos, v["instrument"], rates[v["instrument"]], costs, ticks)
        rows[v["id"]] = {n: st.summary(st.window(d, n)) for n in st.WINDOWS}
    dev_t = {k: float(r["development"]["nw_t"]) for k, r in rows.items()}  # type: ignore[index]
    hp = st.holm({k: st.one_sided_p(x) for k, x in dev_t.items()})
    for k, r in rows.items():
        r["holm_p"] = hp[k]
    pick = max(dev_t, key=dev_t.__getitem__)
    dd, vv = rows[pick]["development"], rows[pick]["validation"]
    gate = {"dev_mean_positive": float(dd["mean_net_bp"]) > 0,  # type: ignore[index]
            "dev_t_at_least_2": float(dd["nw_t"]) >= 2.0,  # type: ignore[index]
            "val_mean_positive": float(vv["mean_net_bp"]) > 0}  # type: ignore[index]  # fmt: skip
    gate["passes"] = all(gate.values())
    res = {"declared": decl["variants"], "abs_w_cut_dev_75pct": cut, "variants": rows,
           "pick": pick, "gate": gate}  # fmt: skip
    (HERE / "round2.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    for k, r in rows.items():
        a, b = r["development"], r["validation"]
        print(k, round(a["mean_net_bp"], 4), round(a["nw_t"], 2), "| val",  # type: ignore[index]
              round(b["mean_net_bp"], 4), round(b["nw_t"], 2),  # type: ignore[index]
              "| holm", round(float(r["holm_p"]), 3))  # type: ignore[arg-type]  # fmt: skip
    print(
        "pick",
        pick,
        gate,
        "cut",
        round(cut, 4),
        "dev_t finite",
        all(math.isfinite(x) for x in dev_t.values()),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
