from datetime import date
from math import sqrt

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import cards
from ustalpha.cashrv.pnl import Leg, Trade, bracket_weights


def test_bracket_weights_match_total_dv01_and_local_slope():
    weights = bracket_weights(6.5, 4, 9)
    assert weights is not None
    sizes = np.asarray(weights) * 3000
    assert sizes.sum() == pytest.approx(3000)
    assert sizes @ np.asarray([4, 9]) == pytest.approx(3000 * 6.5)
    assert bracket_weights(3.99, 4, 9) is None
    assert bracket_weights(9.00, 4, 9) is None


def test_cash_selects_next_rank_and_keeps_fair_hedges_out_of_long_inventory():
    rows = pd.DataFrame(
        {
            "cusip": ["LOCKED", "B", "L", "H", "H2", "RICH"],
            "root": ["ZF", "ZF", "ZT", "ZN", "ZN", "ZN"],
            "maturity_years": [5, 4, 3.2, 6.55, 6.7, 6.75],
            "s": [9.0, 2.1, -0.4, 0.2, 0.9, -1.0],
        }
    )
    day, due = date(2019, 6, 3), date(2019, 6, 17)
    prior = cards.Entry(
        cusip="LOCKED", entry_day=date(2019, 5, 30), due=due, root="ZF", style="cash_bracket"
    )
    live = Trade(entry=prior, exit=day, cash_legs=(Leg(name="RICH", share=1.0),))
    orders = cards.entry_instructions(rows, day, due, cards.B18C[0], [live])
    assert len(orders) == 1
    assert orders[0].cusip == "B"
    assert orders[0].fair is not None
    assert (orders[0].fair.shorter, orders[0].fair.longer, orders[0].fair.nearest) == (
        "L",
        "H",
        "L",
    )


def test_se_floor_uses_iid_for_negatively_serial_correlated_pnl():
    alternating = np.tile([-1.0, 3.0], 100)
    result = cards.se_floor(alternating)
    iid = alternating.std(ddof=1) / sqrt(len(alternating))
    assert result.nw10_se_bp < iid
    assert result.nw21_se_bp < iid
    assert result.se_bp == pytest.approx(iid)
    assert result.t == pytest.approx(1 / iid)
    persistent = cards.se_floor(np.repeat(alternating, 20))
    assert persistent.se_bp > persistent.iid_se_bp


def test_holm_uses_only_supplied_secondaries():
    assert cards.holm_secondaries({"S2": 0.04, "S3": 0.01}) == {"S3": 0.02, "S2": 0.04}
