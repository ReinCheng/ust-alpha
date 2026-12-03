#!/usr/bin/env python3
"""ATT-1 round 2 (Claude): the ten fade variants of ``round2_declared.json``, scored on development.

Usage: uv run --locked python research/signals/ATT-1/claude/round2.py

Reuses the round-1 code (``study.py``) for events, attention, reaction, prices, costs and
statistics. Each variant fades a large reaction (|S| at or above the expanding median of earlier
events) from 15:00 on T+e to 15:00 on T+x, with an optional filter known at entry. EFFR (FRED,
public) defines the policy-rate regime with a one-session lag. Writes ``round2.json``. The holdout
is not in the extract.
"""

from __future__ import annotations

import importlib.util
import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.config import REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import att1

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("att1_study", HERE / "study.py")
assert _spec is not None
assert _spec.loader is not None
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)
MIN_DEV_TRADES = 20


def effr_moving(dates: list[object]) -> dict[object, bool]:
    """Policy rate moving: |20-session mean EFFR at T-1 minus 126 sessions earlier| >= 0.20 pp."""
    e = pd.read_csv(REPO_ROOT / "data" / "macro" / "effr.csv", comment="#", parse_dates=["date"])
    s = e.set_index("date")["effr"].dropna()
    m20 = s.rolling(20).mean()
    diff = (m20 - m20.shift(126)).abs()
    out = {}
    for d in dates:
        prior = diff[diff.index < pd.Timestamp(str(d))]
        out[d] = (
            bool(prior.iloc[-1] >= 0.20) if len(prior) and math.isfinite(prior.iloc[-1]) else False
        )
    return out


def fade(ev: pd.DataFrame, tab: pd.DataFrame, root: str, entry_k: int, exit_k: int, *,
         keep: Callable[[pd.Series], bool]) -> pd.DataFrame:  # fmt: skip
    """Fade large reactions from 15:00 on T+entry_k to 15:00 on T+exit_k (events passing keep)."""
    front = tab[tab["is_front"]].set_index("session_date")
    sessions = sorted(front.index)
    idx = {(r.session_date, r.instrument_id): pd.Series(r._asdict())
           for r in tab.itertuples(index=False)}  # fmt: skip
    order_bp = desk_cost.load(att1.study_dir() / "desk_cost.toml")[root].order_cost_bp(3.0)
    ins = pd.read_parquet(att1.study_dir() / "instruments.parquet")
    inc = ins[(ins["root"] == root) & ins["min_price_increment"].notna()]
    tick = float(inc["min_price_increment"].median())
    rows = []
    for e in ev.itertuples(index=False):
        row = pd.Series(e._asdict())
        if e.n_before < st.MIN_HISTORY or not math.isfinite(e.med_abs_s):
            continue
        if not (abs(e.reaction_bp) >= e.med_abs_s and e.reaction_bp != 0 and keep(row)):
            continue
        i0, i1 = e.i + entry_k, e.i + exit_k
        if i1 >= len(sessions):
            continue
        d0 = sessions[i0]
        iid = int(front.loc[d0, "instrument_id"])
        p0 = st.price(idx, d0, iid, "o1500")
        p1, d1 = math.nan, None
        for k in range(i1, i0, -1):
            p = st.price(idx, sessions[k], iid, "o1500")
            if math.isfinite(p):
                p1, d1 = p, sessions[k]
                break
        if not (math.isfinite(p0) and math.isfinite(p1)):
            continue
        side = -np.sign(e.reaction_bp)
        gross = side * 1e4 * (p1 / p0 - 1.0) / st.DURATION[root]
        stress_rt = (1e4 * tick / p0 + 1e4 * st.FEE_USD / (p0 / 100 * st.FACE)) / st.DURATION[root]
        rows.append({"date": e.date, "entry": d0, "exit": d1, "gross_bp": gross,
                     "net_bp": gross - 2 * order_bp, "stress_bp": gross - stress_rt,
                     "shortened": d1 != sessions[i1]})  # fmt: skip
    t = pd.DataFrame(rows)
    if not t.empty:
        t["window"] = [st.window_of(a, b) for a, b in zip(t["date"], t["exit"], strict=True)]
    return t


def main() -> int:
    """Score the ten declared variants; pick on development; write round2.json."""
    decl = json.loads((HERE / "round2_declared.json").read_text())
    tabs = {r: st.daily_table(r) for r in ("ZN", "ZF", "ZB")}
    ev = {r: st.build_events(tabs[r], r, st.MAIN, "volume") for r in tabs}
    kinds = att1.events().groupby("date")["event"].apply(set).to_dict()
    moving = effr_moving(list(ev["ZN"]["date"]))
    q70 = ev["ZN"]["attention"].expanding().quantile(0.7).shift(1)
    below70 = dict(zip(ev["ZN"]["date"], ev["ZN"]["attention"] < q70, strict=True))
    filters: dict[str, Callable[[pd.Series], bool]] = {
        "none": lambda r: True,
        "attention below the expanding 70th percentile": lambda r: bool(below70.get(r["date"])),
        "policy rate not moving": lambda r: not moving.get(r["date"], False),
        "policy rate moving": lambda r: moving.get(r["date"], False),
        "CPI days only": lambda r: "cpi" in kinds.get(r["date"], set()),
        "Employment Situation days only": lambda r: "empsit" in kinds.get(r["date"], set()),
    }
    rows: dict[str, dict[str, object]] = {}
    for v in decl["variants"]:
        e_k = int(v["entry"].split()[0].replace("T+", ""))
        x_k = int(v["exit"].split()[0].replace("T+", ""))
        root = v["instrument"]
        t = fade(ev[root], tabs[root], root, e_k, x_k, keep=filters[v["filter"]])
        rows[v["id"]] = st.by_window(t)
    dev_t = {k: float(r["development"].get("nw_t", math.nan)) for k, r in rows.items()}  # type: ignore[union-attr]
    hp = st.holm({k: (0.5 * math.erfc(x / math.sqrt(2)) if math.isfinite(x) else 1.0)
                  for k, x in dev_t.items()})  # fmt: skip
    for k, r in rows.items():
        r["holm_p"] = hp[k]
    ok = {k: x for k, x in dev_t.items() if math.isfinite(x)
          and int(rows[k]["development"].get("n_trades", 0)) >= MIN_DEV_TRADES}  # type: ignore[union-attr]  # fmt: skip
    pick = max(ok, key=ok.__getitem__)
    d, val = rows[pick]["development"], rows[pick]["validation"]
    gate = {"dev_mean_positive": float(d["mean_net_bp"]) > 0,  # type: ignore[index]
            "dev_t_at_least_1_5": float(d["nw_t"]) >= 1.5,  # type: ignore[index]
            "val_mean_positive": float(val.get("mean_net_bp", -1)) > 0}  # type: ignore[union-attr]  # fmt: skip
    gate["passes"] = all(gate.values())
    res = {"declared": decl["variants"], "variants": rows, "pick": pick, "gate": gate}
    (HERE / "round2.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    for k, r in rows.items():
        dd, vv = r["development"], r["validation"]
        print(k, dd.get("n_trades"), dd.get("mean_net_bp"), dd.get("nw_t"), "| val",  # type: ignore[union-attr]
              vv.get("n_trades"), vv.get("mean_net_bp"), vv.get("nw_t"))  # type: ignore[union-attr]  # fmt: skip
    print("pick", pick, gate)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
