#!/usr/bin/env python3
"""OFI-1b audit, step 2: trade-by-trade comparison of audit.py with Claude's round2.py (v01).

Usage:
    .venv/bin/python research/signals/OFI-1/audit/compare.py

Imports ``claude/round2.py`` (read-only; its ``main`` is not run, so it writes nothing), rebuilds
v01 on the development + validation panel, and lists every trade that differs from the blind
rebuild in ``audit.py``: decisions present in one list only, and common trades with a different
gross. Writes ``compare.json`` (dates, clocks, sides and yield-bp differences only; no prices).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit as a  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "ofi1_claude_r2", HERE.parent / "claude" / "round2.py"
)
if _spec is None or _spec.loader is None:
    raise ImportError("round2.py")
r2: Any = importlib.util.module_from_spec(_spec)
sys.modules["ofi1_claude_r2"] = r2
_spec.loader.exec_module(r2)

V01 = ("v01", "ZF", 10, 3.0, 10, "strip", "none", 3.0)


def hm(k: int) -> str:
    """Clock index (minutes after 07:00) as HH:MM New York."""
    t = k + a.FIRST_MIN
    return f"{t // 60:02d}:{t % 60:02d}"


def claude_trades() -> tuple[pd.DataFrame, Any]:
    """v01 trades of round2.py on the development + validation panel (gross yield bp)."""
    days = r2.st.trading_days()
    hist = [d for d in days if r2.st.window_of(d) in ("development", "validation")]
    fc = pd.read_csv(a.CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc = set(pd.to_datetime(fc.loc[fc["scheduled"] == 1, "date"]).dt.date)
    p = r2.Panel(hist, "tick")
    taken = r2.positions(p, V01, fomc)
    f = p.fwd("ZF", 10)
    f1 = p.fwd("ZF", 10, delay=1)
    sc = p.score(10, "strip", "ZF")
    rows, cols = np.nonzero(taken)
    out = pd.DataFrame(
        {
            "date": pd.to_datetime([p.days[i] for i in rows]),
            "clock": cols,
            "side": taken[rows, cols],
            "gross_c": taken[rows, cols] * f[rows, cols],
            "gross1_c": taken[rows, cols] * f1[rows, cols],
            "score_c": sc[rows, cols],
        }
    )
    return out, (p, sc, hist)


def main() -> dict[str, Any]:
    """Diff the two trade lists and attribute every difference."""
    days = a.trading_days()
    seg = days["seg"].to_numpy()
    fomc = a.fomc_days(days)
    flows = {r: a.flow_grid(r, days, "tick") for r in a.STRIP}
    pr = a.price_grid(a.TRADED, days)
    score, _ = a.strip_score(flows, seg)
    tr = a.simulate(score, pr, fomc)
    tr1 = a.simulate(score, pr, fomc, delay=1)
    tr["date"] = days["date"].to_numpy()[tr["day"]]
    tr1["date"] = days["date"].to_numpy()[tr1["day"]]
    hist_mask = tr["date"] <= pd.Timestamp("2022-12-31")
    ren = {"score": "score_a", "side": "side_a", "gross_bp": "gross_a"}
    mine = tr[hist_mask].rename(columns=ren)
    mine1 = tr1[tr1["date"] <= pd.Timestamp("2022-12-31")][["date", "clock", "gross_bp"]]
    mine1 = mine1.rename(columns={"gross_bp": "gross1_a"})
    cl, (p, sc_c, hist) = claude_trades()
    di = pd.Index(days["date"]).get_indexer(pd.to_datetime(hist))
    per_root: dict[str, Any] = {}
    for r in a.STRIP:
        x = a.window_flow(flows[r])
        za = (x / a.trailing_rms(x, seg))[di]
        zc = p.zscore(r, 10)[:, a.CLOCKS]
        xc = p.signed(r, 10)[:, a.CLOCKS]
        fin = np.isfinite(za) & np.isfinite(zc)
        dz = np.abs(za - zc)
        bad = fin & (dz > 1e-6)
        ii, cc = np.nonzero(bad)
        top = np.argsort(-dz[ii, cc])[:3]
        per_root[r] = {
            "cells_z_differs": int(bad.sum()),
            "days_z_differs": int(np.unique(ii).size),
            "windows_without_bars_audit_nan_claude_zero": int(
                (~np.isfinite(x[di]) & np.isfinite(xc)).sum()
            ),
            "largest": [
                {
                    "date": str(pd.Timestamp(hist[ii[j]]).date()),
                    "clock": hm(int(a.CLOCKS[cc[j]])),
                    "z_audit": round(float(za[ii[j], cc[j]]), 4),
                    "z_claude": round(float(zc[ii[j], cc[j]]), 4),
                }
                for j in top
            ],
        }

    m = mine.merge(cl, on=["date", "clock"], how="outer", indicator=True)
    m = m.merge(mine1, on=["date", "clock"], how="left")
    only_a = m[m["_merge"] == "left_only"]
    only_c = m[m["_merge"] == "right_only"]
    both = m[m["_merge"] == "both"].copy()
    both["d_gross"] = both["gross_a"] - both["gross_c"]
    both["d_gross1"] = both["gross1_a"] - both["gross1_c"]
    diff = both[(both["d_gross"].abs() > 1e-9) | both["gross_c"].isna()]
    diff1 = both[(both["d_gross1"].abs() > 1e-9) & both["gross1_c"].notna()]

    # score agreement on the common panel days
    mine_sc = score[di]
    their_sc = sc_c[:, a.CLOCKS]
    both_fin = np.isfinite(mine_sc) & np.isfinite(their_sc)
    max_abs = float(np.nanmax(np.abs(mine_sc - their_sc)[both_fin]))
    only_mine_fin = int((np.isfinite(mine_sc) & ~np.isfinite(their_sc)).sum())
    only_their_fin = int((~np.isfinite(mine_sc) & np.isfinite(their_sc)).sum())
    days_audit = set(days.loc[days["date"] <= "2022-12-31", "date"])
    days_claude = set(pd.to_datetime(hist))

    def rows(f: pd.DataFrame, cols: list[str]) -> list[dict[str, Any]]:
        g = f.assign(date=f["date"].dt.date.astype(str), clock=f["clock"].map(hm))
        return [
            {k: (round(float(v), 4) if isinstance(v, float) else v) for k, v in r.items()}
            for r in g[["date", "clock", *cols]].to_dict("records")
        ]

    def ent(f: pd.DataFrame) -> pd.Series:
        return pd.Series(pr.has[f["day"].astype(int), f["clock"].astype(int)]) if len(f) else f

    out: dict[str, Any] = {
        "trading_days_only_in_audit": sorted(str(d.date()) for d in days_audit - days_claude),
        "trading_days_only_in_claude": sorted(str(d.date()) for d in days_claude - days_audit),
        "score": {
            "cells_both_finite": int(both_fin.sum()),
            "max_abs_diff": max_abs,
            "cells_finite_only_in_audit": only_mine_fin,
            "cells_finite_only_in_claude": only_their_fin,
        },
        "per_root_z": per_root,
        "trades_audit": len(mine),
        "trades_claude_incl_nan_forward": len(cl),
        "trades_claude_nan_forward": rows(cl[cl["gross_c"].isna()], ["side", "score_c"]),
        "only_in_audit": rows(only_a, ["side_a", "score_a", "gross_a"]),
        "only_in_claude": rows(only_c, ["side", "score_c", "gross_c"]),
        "common_trades": len(both),
        "common_with_different_gross": rows(diff, ["gross_a", "gross_c", "d_gross"]),
        "common_with_different_one_minute_later_gross": rows(
            diff1, ["gross1_a", "gross1_c", "d_gross1"]
        ),
        "sum_d_gross_bp": round(float(diff["d_gross"].fillna(0).sum()), 4),
        "audit_entry_bar_present_for_only_in_audit": ent(only_a).tolist() if len(only_a) else [],
    }
    (HERE / "compare.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    return out


if __name__ == "__main__":
    res = main()
    short = {k: v for k, v in res.items() if not isinstance(v, list) or len(v) < 30}
    sys.stdout.write(json.dumps(short, indent=1, default=str)[:12000] + "\n")
