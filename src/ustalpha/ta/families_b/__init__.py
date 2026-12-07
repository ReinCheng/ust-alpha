"""TA-SCAN families S, M, K, P, X, I (agent B) as engine rule specs.

Definitions: ``research/lit/technical_analysis/catalogue.md`` sections 4, 5, 7, 8, 9, 10; engine
interface: ``research/signals/L0/claude/ta_scan/INTERFACE.md``. Bar sizes: S rules 5 minutes;
M01-M03 5 minutes (decide at the 14:25 close); X01 and X03 5 minutes, X02 15 minutes; I01 15
minutes, I02 30 minutes; K and P rules 5, 15, 30 and 60 minutes.
"""

from collections.abc import Callable, Mapping

import pandas as pd

from ustalpha.ta.engine import Context, RuleSpec
from ustalpha.ta.families_b import candles, intermarket, intraday, multitf, patterns, session
from ustalpha.ta.families_b._core import Ctx

BAR_SIZES = (5, 15, 30, 60)


def _specs(
    fns: Mapping[str, Callable[[pd.DataFrame, Ctx], pd.Series]], sizes: tuple[int, ...]
) -> dict[str, RuleSpec]:
    out: dict[str, RuleSpec] = {}
    for rid, fn in fns.items():
        typed: Callable[[pd.DataFrame, Context], pd.Series] = fn
        out[rid] = RuleSpec(id=rid, bar_sizes=sizes, fn=typed)
    return out


RULES: dict[str, RuleSpec] = {
    **_specs(session.RULE_FNS, (5,)),
    **_specs(intraday.RULE_FNS, (5,)),
    **_specs(candles.RULE_FNS, BAR_SIZES),
    **_specs(patterns.RULE_FNS, BAR_SIZES),
    **{
        rid: RuleSpec(id=rid, bar_sizes=(size,), fn=fn) for rid, (fn, size) in multitf.RULES.items()
    },
    **{
        rid: RuleSpec(id=rid, bar_sizes=(size,), fn=fn)
        for rid, (fn, size) in intermarket.RULES.items()
    },
}

__all__ = ["RULES"]
