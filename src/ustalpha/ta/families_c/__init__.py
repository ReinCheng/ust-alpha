"""TA-SCAN wave 2 (L0 batch 8): the 45 practitioner setups W01-W45 as order rules.

Rules: ``research/lit/technical_analysis/grok/wave2.md``; pre-registration
``research/signals/L0/batch_2026-12-07_ta2.md``; engine ``ustalpha.ta.orders`` (on the batch-7
``engine.Market``); readings fixed before any return: ``research/signals/L0/claude/ta_scan2/
REPORT_b8.md``. Every rule decides on five-minute bars (W24 on 30-minute acceptance) and fills
orders on one-minute bars; W45 enters at 14:40 (its own clock, after the 14:30 entry cutoff).
"""

from collections.abc import Callable

from ustalpha.ta.families_c import crabel, profile, ranges, raschke, vwap, williams_taylor
from ustalpha.ta.orders import Intent, OrderContext, OrderSpec

ADAPTED = frozenset({"W02", "W12", "W21", "W22", "W25"})
ENTRY_UNTIL = {"W45": 14 * 60 + 40}
GROUPS: dict[str, str] = {
    **dict.fromkeys([f"W{i:02d}" for i in range(1, 12)], "Crabel W01-W11"),
    **dict.fromkeys([f"W{i:02d}" for i in range(12, 18)], "Raschke/Connors W12-W17"),
    **dict.fromkeys([f"W{i:02d}" for i in range(18, 21)], "Williams W18-W20"),
    **dict.fromkeys(["W21", "W22"], "Taylor W21-W22"),
    **dict.fromkeys([f"W{i:02d}" for i in range(23, 32)], "Market Profile W23-W31"),
    **dict.fromkeys([f"W{i:02d}" for i in range(32, 38)], "VWAP W32-W37"),
    **dict.fromkeys([f"W{i:02d}" for i in range(38, 44)], "London/OR/Camarilla W38-W43"),
    "W44": "ADX gapper W44",
    "W45": "Bond intraday momentum W45",
}


def _specs() -> dict[str, OrderSpec]:
    fns: dict[str, Callable[[OrderContext], list[Intent]]] = {}
    for mod in (crabel, raschke, williams_taylor, profile, vwap, ranges):
        fns |= mod.RULE_FNS
    out: dict[str, OrderSpec] = {}
    for rid in sorted(fns):
        kw = {"entry_until": ENTRY_UNTIL[rid]} if rid in ENTRY_UNTIL else {}
        out[rid] = OrderSpec(id=rid, fn=fns[rid], bar_minutes=30 if rid == "W24" else 5,
                             adapted=rid in ADAPTED, **kw)  # fmt: skip
    return out


RULES: dict[str, OrderSpec] = _specs()

__all__ = ["ADAPTED", "GROUPS", "RULES"]
