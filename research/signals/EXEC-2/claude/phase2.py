"""EXEC-2 phase 2: the five near misses at the clock-adjusted desk-v2 cost (README "Decision").

The desk-v2 figure is read from ``UST_DESK_V2_BP`` and desk-v1 from the private table; neither is
printed or written to the repository. Full numbers go to ``data/private/exec2_phase2.json``; stdout
and ``phase2_public.json`` carry only gate results and net t to one decimal.

Run: ``UST_DESK_V2_BP=<private> uv run --locked python research/signals/EXEC-2/claude/phase2.py``
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
PRIVATE = REPO / "data" / "private" / "exec2_phase2.json"


@dataclass(frozen=True, slots=True)
class Window:
    """A recorded window: per-trade gross, its standard error, trades a day (1 if per trade)."""

    name: str
    gross: float
    se: float
    per_day: float = 1.0


def ratios(policy: str) -> dict[tuple[str, str, str], float]:
    """Clock ratio to the grid by (set, root, clock) for one policy."""
    res = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    return {
        (r["set"], r["root"], r["clock"]): float(r["ratio_vs_grid"])
        for r in res["ratios"]
        if r["policy"] == policy
    }


def auc_mix() -> dict[str, float]:
    """AUC-3R root weights from the tape window's auction orders (P0)."""
    res = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    n = {
        c["root"]: float(c["orders"])
        for c in res["cells"]
        if c["set"] == "AUC-3R" and c["policy"] == "P0" and c["clock"] == "13:06:00"
    }
    total = sum(n.values())
    return {k: v / total for k, v in n.items()}


def main() -> None:
    """Score each near miss and write the private and public results."""
    c2 = float(os.environ["UST_DESK_V2_BP"])
    table = desk_cost.load()
    v1 = {r: table[r].order_cost_bp(desk_cost.DECISION_K) for r in ("ZT", "ZF", "ZN", "UB")}

    # Recorded results (README table). Daily records at desk-v1 are turned into gross per trade.
    def from_daily_net(net: float, t: float, per_day: float, root: str, name: str) -> Window:
        gross_day = net + per_day * 2 * v1[root]
        return Window(name, gross_day / per_day, (net / t) / per_day, per_day)

    seas2_f_dev = (0.038 - 0.016) / (2 * v1["ZN"])
    seas2_f_val = (0.104 - 0.078) / (2 * v1["ZN"])
    cards = {
        "SEAS-1 H1": (
            [("SEAS-1", "ZN", "14:30:00", "15:00:00", 1.0)],
            [from_daily_net(0.009, 0.42, 1.0, "ZN", "development"),
             from_daily_net(0.015, 0.43, 1.0, "ZN", "validation")],
        ),
        "SEAS-2 V07": (
            [("SEAS-2", "ZN", "18:00:05", "19:00:00", 1.0)],
            [Window("development", 0.038 / seas2_f_dev, (0.038 / 3.42) / seas2_f_dev, seas2_f_dev),
             Window("validation", 0.104 / seas2_f_val, (0.104 / 5.03) / seas2_f_val, seas2_f_val)],
        ),
        "EVCRV-1 H1a": (
            [("EVCRV-1", "ZN", "08:37:00", "10:01:00", 1.0),
             ("EVCRV-1", "ZT", "08:37:00", "10:01:00", 1.0)],
            [Window("development", 0.209, 0.209 / 2.28)],
        ),
        "AUC-3 reversed S2": (
            [("AUC-3R", root, "13:06:00", "14:56:00", w) for root, w in auc_mix().items()],
            [Window("development", 0.173, 0.173 / 1.98)],
        ),
        "AUC-3 reversed H1 (reported)": (
            [("AUC-3R", root, "13:06:00", "14:56:00", w) for root, w in auc_mix().items()],
            [Window("development", 0.112, 0.112 / 1.68)],
        ),
        "OFI-1b": (
            [("OFI-1b", "ZF", "stress+1m", "stress+11m", 1.0)],
            [from_daily_net(0.056, 4.01, 0.67, "ZF", "development"),
             from_daily_net(0.013, 0.54, 0.59, "ZF", "validation"),
             from_daily_net(0.031, 0.84, 0.54, "ZF", "holdout")],
        ),
    }  # fmt: skip

    private: dict[str, object] = {}
    public: dict[str, object] = {}
    for policy in ("P0", "P2"):
        r = ratios(policy)
        priv_p: dict[str, object] = {}
        pub_p: dict[str, object] = {}
        for name, (legs, windows) in cards.items():
            rt2 = c2 * sum(w * (r[(s, root, e)] + r[(s, root, x)]) for s, root, e, x, w in legs)
            rt2_flat = c2 * 2 * sum(w for *_, w in legs)
            dev = windows[0]
            net_t = {wd.name: (wd.gross - rt2) / wd.se for wd in windows}
            gates = {
                "gross_3x": dev.gross >= 3 * rt2,
                "dev_net_t_2": net_t["development"] >= 2.0,
                "other_windows_positive": all(wd.gross - rt2 > 0 for wd in windows[1:]),
            }
            passed = all(gates.values())
            priv_p[name] = {
                "round_trip_adjusted_bp": rt2,
                "round_trip_flat_bp": rt2_flat,
                "gross_per_trade_bp": {wd.name: wd.gross for wd in windows},
                "net_t": net_t,
                "gates": gates,
                "pass": passed,
            }
            pub_p[name] = {
                "clock_factor": round(rt2 / rt2_flat, 2),
                "net_t": {k: round(v, 1) for k, v in net_t.items()},
                "gates": gates,
                "pass": passed,
            }
        private[policy] = priv_p
        public[policy] = pub_p
    PRIVATE.write_text(json.dumps(private, indent=1) + "\n", encoding="utf-8")
    (HERE / "phase2_public.json").write_text(json.dumps(public, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(public, indent=1))


if __name__ == "__main__":
    main()
