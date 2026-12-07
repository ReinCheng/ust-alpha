"""The order engine (``ustalpha.ta.orders``): fills, window, quiet variant and validation."""

import numpy as np
import pytest

from tests.ta_c._mk import CAL, TICK, gross, market, ns, scripted, weekdays
from ustalpha.ta import engine as eng
from ustalpha.ta import orders
from ustalpha.ta.orders import Fill, Intent

D = weekdays("2015-03-02", 1)[0]
DAYS = {D: [("e18:00", 125.0), ("09:00", 125.5), ("09:01", 125.25), ("11:00", 124.5),
            ("14:40", 125.0)]}  # fmt: skip


@pytest.fixture(scope="module")
def om() -> orders.OrderMarket:
    return market(scripted(DAYS), CAL, rt=0.1)


def minute(om: orders.OrderMarket, hhmm_close: str) -> int:
    i = int(np.searchsorted(om.m_close_ns, ns(D, hhmm_close)))
    assert om.m_close_ns[i] == ns(D, hhmm_close)
    return i


def sim(om, intents, variant=eng.Variant.ALL, **kw):
    ia = orders.to_arrays(intents)
    orders.check_intents(om, ia, "T")
    return orders.simulate_orders(om, ia, variant, **kw)


def test_stop_fills_at_the_worse_of_level_and_open_plus_a_tick(om):
    i = minute(om, "09:01")  # 125.0 -> 125.5
    x = Intent(side=1, entry_i=i, entry_kind=Fill.STOP, entry_level=125.2)
    tr = sim(om, [x]).trades.iloc[0]
    assert tr["gross_bp"] == pytest.approx(gross(1, 125.2 + TICK, 125.0))
    assert tr["net_bp"] == pytest.approx(tr["gross_bp"] - 0.1)
    gap = Intent(side=1, entry_i=minute(om, "09:02"), entry_kind=Fill.STOP, entry_level=125.3)
    # the 09:01 minute opens at 125.5 (above the 125.3 stop): fill at the open plus a tick
    assert sim(om, [gap]).trades["gross_bp"].iloc[0] == pytest.approx(gross(1, 125.5 + TICK, 125.0))


def test_market_order_fills_one_minute_later_and_stop_exit(om):
    i = minute(om, "10:00")
    j = minute(om, "11:01")  # 125.25 -> 124.5 reaches a 124.75 sell stop
    x = Intent(side=1, entry_i=i, entry_kind=Fill.MARKET, exit_i=j, exit_kind=Fill.STOP,
               exit_level=124.75)  # fmt: skip
    tr = sim(om, [x]).trades.iloc[0]
    assert tr["entry_ns"] == ns(D, "10:01")
    assert tr["exit_ns"] == ns(D, "11:01")
    assert tr["gross_bp"] == pytest.approx(gross(1, 125.25, 124.75 - TICK))


def test_entry_window_and_entry_until(om):
    late = Intent(side=-1, entry_i=minute(om, "14:40"), entry_kind=Fill.MARKET)
    assert len(sim(om, [late]).trades) == 0  # decided after 14:30
    tr = sim(om, [late], entry_until=14 * 60 + 40).trades.iloc[0]
    assert tr["entry_ns"] == ns(D, "14:41")
    assert tr["exit_ns"] == ns(D, "14:55")
    early = Intent(side=1, entry_i=minute(om, "08:19"), entry_kind=Fill.MARKET)
    assert len(sim(om, [early]).trades) == 0


def test_quiet_blocks_entries_and_forces_exits(om):
    blocked = Intent(side=1, entry_i=minute(om, "09:45"), entry_kind=Fill.MARKET)
    assert len(sim(om, [blocked], eng.Variant.QUIET).trades) == 0
    held = Intent(side=1, entry_i=minute(om, "09:10"), entry_kind=Fill.MARKET)
    tq = sim(om, [held], eng.Variant.QUIET).trades.iloc[0]
    assert tq["exit_ns"] == ns(D, "09:30")
    ta = sim(om, [held]).trades.iloc[0]
    assert ta["exit_ns"] == ns(D, "14:55")


def test_validation(om):
    i = minute(om, "10:00")
    with pytest.raises(ValueError, match="overlap"):
        sim(om, [Intent(side=1, entry_i=i, entry_kind=Fill.MARKET),
                 Intent(side=1, entry_i=i + 5, entry_kind=Fill.MARKET)])  # fmt: skip
    with pytest.raises(ValueError, match="at or before"):
        sim(om, [Intent(side=1, entry_i=i, entry_kind=Fill.MARKET, exit_i=i + 1,
                        exit_kind=Fill.STOP, exit_level=125.25)])  # fmt: skip
    with pytest.raises(ValueError, match="does not reach"):
        sim(om, [Intent(side=1, entry_i=i, entry_kind=Fill.STOP, entry_level=130.0)])


def test_rth_daily_table(om):
    d = om.daily.iloc[0]
    assert (d["o"], d["h"], d["l"], d["c"]) == (125.0, 125.5, 124.5, 125.0)
    assert (d["ib_h"], d["ib_l"]) == (125.5, 125.0)
