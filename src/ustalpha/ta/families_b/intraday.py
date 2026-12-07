"""Family M: published intraday momentum M01-M03 (catalogue section 5), 5-minute bars.

Each rule takes the sign of a return known at 14:25 New York, holds it from the 14:25 bar close
and is flat from the 14:55 bar close (targets +/-1 on the bars closing 14:25-14:50). Prices:

- the 08:20 price is the open of the first RTH bar (its first one-minute bar starting at 08:20);
- the 08:50 and 14:25 prices are the closes of the bars ending then;
- the prior 15:00 price is the prior session's settle-time close (last RTH one-minute close at or
  before 15:00), same contract (the engine passes one roll segment).

Sources: Gao, Han, Li and Zhou (2018, JFE) for M01; Baltussen, Da, Lammers and Martens (2021,
JFE) for M02; M03 is M02 restricted to RTH.
"""

from collections.abc import Callable

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta.families_b._core import Ctx, check_bars, rth_mask, to_series
from ustalpha.ta.families_b.levels import session_table

BAR = 5
ENTRY_MIN = 14 * 60 + 25
EXIT_MIN = 14 * 60 + 55
OR_END_MIN = 8 * 60 + 50


def momentum_targets(
    bars: pd.DataFrame, start_price: pd.Series, end_min: int
) -> npt.NDArray[np.int8]:
    """Target = sign(close at ``end_min`` / start price - 1) held 14:25-14:50, per session.

    ``start_price`` is indexed by session date; ``end_min`` is the New York minute of the bar close
    whose price ends the return (08:50 for M01, 14:25 for M02 and M03).
    """
    check_bars(bars)
    tod = bars["tod_ny"].to_numpy(np.int64)
    rth = rth_mask(bars, BAR)
    sd = bars["session_date"].to_numpy()
    close = bars["close"].to_numpy(float)
    out = np.zeros(len(bars), dtype=np.int8)
    end_pos = np.flatnonzero(rth & (tod == end_min))
    end_price = dict(zip(sd[end_pos], close[end_pos], strict=True))
    hold = np.flatnonzero(rth & (tod >= ENTRY_MIN) & (tod < EXIT_MIN))
    for d in dict.fromkeys(sd[hold]):
        p0 = start_price.get(d, np.nan)
        p1 = end_price.get(d, np.nan)
        if np.isnan(p0) or np.isnan(p1) or p1 == p0:
            continue
        sign = 1 if p1 > p0 else -1
        # the 14:25 bar must exist: the decision is taken at its close
        days = hold[sd[hold] == d]
        if tod[days[0]] != ENTRY_MIN:
            continue
        out[days] = sign
    return out


def _m(
    start: Callable[[pd.DataFrame], pd.Series], end_min: int
) -> Callable[[pd.DataFrame, Ctx], pd.Series]:
    def fn(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
        if ctx.bar_minutes != BAR:
            raise ValueError("M rules decide on 5-minute closes")
        table = session_table(ctx.bars_by_size[1], None)
        return to_series(momentum_targets(bars, start(table), end_min), bars.index)

    return fn


def _rth_open(t: pd.DataFrame) -> pd.Series:
    return t["rth_open"]


def _prior_close(t: pd.DataFrame) -> pd.Series:
    return t["p_rth_close"]


m01 = _m(_rth_open, OR_END_MIN)
m02 = _m(_prior_close, ENTRY_MIN)
m03 = _m(_rth_open, ENTRY_MIN)

RULE_FNS: dict[str, Callable[[pd.DataFrame, Ctx], pd.Series]] = {
    "M01": m01,
    "M02": m02,
    "M03": m03,
}
