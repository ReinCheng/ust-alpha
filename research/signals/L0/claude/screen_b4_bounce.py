"""Bid-ask bounce diagnostic for the L0 batch-4 screen (declared after the verdict).

It cannot change the verdict.

ZN only: MOM-1 H1/S2 and MOM-2 H1/S2 with every fill priced at the fill minute's (high + low) / 2
instead of its close. Triggers, exits and holding times are those of ``screen_b4.py`` (close-based)
and unchanged. Also: for the H1 legs, the share of entry fill minutes whose close equals the
minute's high (longs) or low (shorts), with and without one-price minutes (high == low).

Run: ``USTALPHA_DATA_DIR=<extract> .venv/bin/python <this file>``.
Writes ``results_b4_bounce.json`` (aggregates only).
"""

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b4.py")
    spec = importlib.util.spec_from_file_location("l0b4_claude_screen", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S: Final = _load()
OUT: Final = Path(__file__).resolve().parent
KEYS: Final = ("trades", "gross_per_trade_bp", "net_per_trade_bp", "hit_rate_net_share",
               "daily_net_mean_bp", "daily_net_t", "daily_gross_t")  # fmt: skip


def mid_gross(m: Any, tr: pd.DataFrame, duration: float) -> np.ndarray:
    """Gross yield bp of each trade with entry and exit priced at (high + low) / 2."""
    mid = (m.high + m.low) / 2.0
    f = tr["entry"].to_numpy(dtype=np.int64)
    e = tr["exit"].to_numpy(dtype=np.int64)
    side = tr["side"].to_numpy(dtype=float)
    return side * np.asarray(S.yield_bp(mid[e] / mid[f] - 1.0, duration))


def at_extreme(m: Any, tr: pd.DataFrame) -> dict[str, float]:
    """Share of entry fill minutes closing at the high (longs) or low (shorts)."""
    f = tr["entry"].to_numpy(dtype=np.int64)
    side = tr["side"].to_numpy()
    c, h, lo = m.close[f], m.high[f], m.low[f]
    hit = np.where(side > 0, c == h, c == lo)
    one = h == lo
    return {"entries": len(f), "close_at_extreme_share": float(hit.mean()),
            "one_price_minute_share": float(one.mean()),
            "close_at_extreme_share_excl_one_price": float(hit[~one].mean()),
            "entries_excl_one_price": int((~one).sum())}  # fmt: skip


def main() -> int:
    """Rerun the ZN legs with midrange fills and write results_b4_bounce.json."""
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = cost["ZN"].round_trip_bp(S.DECISION_K)
    auc = pd.read_csv(DATA_DIR / "calendars" / "coupon_auctions_to_2018.csv", dtype=str)
    m, q, days = S.screen_root("ZN", S.fomc_statement_days(S.DEV_START, S.DEV_END),
                               set(pd.to_datetime(auc["auction_date"]).dt.date))  # fmt: skip
    dur = S.DURATION["ZN"]
    legs: dict[str, pd.DataFrame] = {}
    for control in (False, True):
        lo, sh = S.mom1_triggers(m, q, control=control)
        legs["MOM-1/S2" if control else "MOM-1/H1"] = S.simulate(
            m, lo, sh, exit_rule=S.mom1_exit, max_hold=S.MAX_HOLD, duration=dur
        )
    lo, sh = S.mom2_triggers(m, q)
    legs["MOM-2/H1"] = S.simulate(m, lo, sh, exit_rule=S.mom2_exit, max_hold=S.MAX_HOLD,
                                  duration=dur)  # fmt: skip
    legs["MOM-2/S2"] = S.simulate(m, lo, sh, exit_rule=S.no_exit, max_hold=S.S2_HOLD,
                                  duration=dur)  # fmt: skip
    out: dict[str, Any] = {}
    for name, tr in legs.items():
        close_st = S.stats(tr, days, rt)
        mid_st = S.stats(tr.assign(gross_bp=mid_gross(m, tr, dur)), days, rt)
        row: dict[str, Any] = {
            "close_fill": {k: close_st[k] for k in KEYS},
            "midrange_fill": {k: mid_st[k] for k in KEYS},
            "midrange_fill_subperiods": mid_st["subperiods"],
            "midrange_rules": S.rules(mid_st),
        }
        if name.endswith("H1"):
            row["entry_close_at_extreme"] = at_extreme(m, tr)
        out[name] = row
    results = {
        "run_id": S.RUN_ID,
        "sample": S.SAMPLE,
        "cost_id": S.COST_ID,
        "diagnostic": "bid-ask bounce: fills at (high+low)/2 of the fill minute; declared after "
        "the verdict, cannot change it",
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "screen_b4_sha256": hashlib.sha256(
            Path(__file__).with_name("screen_b4.py").read_bytes()).hexdigest(),
        "legs": out,
    }  # fmt: skip
    (OUT / "results_b4_bounce.json").write_text(json.dumps(S._clean(results), indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
