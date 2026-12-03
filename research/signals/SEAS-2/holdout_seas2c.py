#!/usr/bin/env python3
"""SEAS-2c holdout run (once, by Claude): long UB from the 18:00 reopen to 00:00.

Usage:
    uv run --locked python scripts/study_extract_seas2.py --holdout-run
    USTALPHA_DATA_DIR=data/studies/seas2_full uv run --locked python \
        research/signals/SEAS-2/holdout_seas2c.py

The rule and verdict are fixed in ``README.md`` Amendment 2. Reuses Claude's SEAS-2 grid
(``claude/study.py``: sessions, contract choice, minute prices, the stress) on the full extract.
Every session of 2023-01-01..2026-11-20: long UB at the 18:00 price, exit at the 00:00 price (the
open of the minute, else the last close before it); desk cost on two orders at USD 3k DV01. Reported
beside it: ZB 18:00-00:00, UB 18:30-00:30, by year, 2025-2026. Writes ``holdout_seas2c.json``.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

HERE = Path(__file__).resolve().parent
HOLD = (dt.date(2023, 1, 1), dt.date(2026, 11, 20))
_spec = importlib.util.spec_from_file_location("seas2_claude", HERE / "claude" / "study.py")
assert _spec is not None
assert _spec.loader is not None
st = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(st)


_READ = pd.read_parquet


def grid(root: str, days: list[dt.date]) -> object:
    """Claude's SEAS-2 grid for ``root``, with the instrument table cut to that root first.

    Speed only: the grid looks up each session's tick in the instrument table, which also holds
    every option; filtering to the root's rows first gives the same ticks.
    """

    def read(path: object, *args: object, **kwargs: object) -> pd.DataFrame:
        x = _READ(path, *args, **kwargs)  # type: ignore[arg-type]
        return x[x["root"] == root] if str(path).endswith("instruments.parquet") else x

    st.pd.read_parquet = read
    try:
        return st.Grid(root, days)
    finally:
        st.pd.read_parquet = _READ


def rule(g: object, k0: int, rt: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Daily gross, desk net and stress of a long held from minute k0 to k0 + 360; and validity."""
    p0, p1 = g.price_at(k0), g.price_at(k0 + 360)  # type: ignore[attr-defined]
    r = 1e4 * (p1 / p0 - 1) / g.dur  # type: ignore[attr-defined]
    ok = np.isfinite(r)
    gross = np.where(ok, r, 0.0)
    return gross, np.where(ok, r - rt, 0.0), np.where(ok, r - g.stress_bp(k0), 0.0), ok  # type: ignore[attr-defined]


def sessions_all() -> list[dt.date]:
    """Full sessions with the study's filters (``sessions_ok``) and no window cut."""
    s = seas2.sessions()
    ok = (s["n_bars"] >= 1200) & s["has_first_hour"] & s["has_last_hour"]
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def summary(x: np.ndarray) -> dict[str, float]:
    """Daily statistics."""
    sd = float(x.std(ddof=1)) if len(x) > 1 else math.nan
    return {"n_days": len(x), "mean_bp": float(x.mean()), "nw_t": st.nw_t(x),
            "sharpe": float(x.mean() / sd * math.sqrt(252)) if sd > 0 else math.nan,
            "usd_per_day_3k": float(x.mean() * 3000)}  # fmt: skip


def main() -> int:
    """The one holdout run."""
    man = seas2.manifest()
    assert man["span"][1] > HOLD[1].isoformat(), "run on the full extract (seas2_full)"
    costs = desk_cost.load(seas2.study_dir() / "desk_cost.toml")
    days = sessions_all()
    assert any(d >= HOLD[0] for d in days), "no holdout sessions"
    res: dict[str, object] = {
        "rule": "SEAS-2c: long UB 18:00 -> 00:00",
        "window": [str(h) for h in HOLD],
    }
    for name, root, k0 in (
        ("SEAS-2c", "UB", 0),
        ("ZB 18:00-00:00", "ZB", 0),
        ("UB 18:30-00:30", "UB", 30),
    ):
        g = grid(root, days)
        rt = costs[root].round_trip_bp(3.0)
        gross, net, stress, ok = rule(g, k0, rt)
        d = np.array(g.days)
        hold = np.array([HOLD[0] <= x <= HOLD[1] for x in d])
        e: dict[str, object] = {
            "n_traded": int(ok[hold].sum()),
            "net": summary(net[hold]),
            "gross": summary(gross[hold]),
            "stress": summary(stress[hold]),
            "by_year": {str(y): float(net[hold & np.array([x.year == y for x in d])].mean())
                        for y in range(2023, 2027)},
            "2025_2026": summary(net[hold & np.array([x >= dt.date(2025, 1, 1) for x in d])]),
        }  # fmt: skip
        res[name] = e
    h = res["SEAS-2c"]
    m, t = h["net"]["mean_bp"], h["net"]["nw_t"]  # type: ignore[index]
    s = h["stress"]["mean_bp"]  # type: ignore[index]
    res["verdict"] = "reject" if m <= 0 else ("validated" if (t >= 1.5 and s > 0) else "watch")
    (HERE / "holdout_seas2c.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(
        json.dumps({k: res[k] for k in ("verdict",)}), json.dumps(res["SEAS-2c"], default=str)[:600]
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
