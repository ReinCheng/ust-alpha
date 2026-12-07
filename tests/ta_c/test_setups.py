"""Known-answer tests of the wave-2 setup definitions (pure functions on hand-made values)."""

import math
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from tests.ta_c._mk import ns
from ustalpha.ta.families_c import _base, crabel, profile, ranges, raschke, vwap, williams_taylor


def test_nr4_and_nr7_are_strict():
    assert crabel.is_nr(np.array([5.0, 4.0, 3.0, 2.0]), 4)
    assert not crabel.is_nr(np.array([5.0, 4.0, 2.0, 2.0]), 4)  # a tie disqualifies
    assert not crabel.is_nr(np.array([1.0, 4.0, 3.0, 2.0]), 4)
    seven = np.array([7.0, 6.0, 5.0, 4.0, 3.0, 2.5, 2.0])
    assert crabel.is_nr(seven, 7)
    assert crabel.is_nr(seven, 4)  # an NR7 is also an NR4
    seven[0] = 1.0
    assert not crabel.is_nr(seven, 7)
    assert crabel.is_nr(seven, 4)
    assert not crabel.is_nr(np.array([3.0, 2.0]), 4)  # not enough history


def test_inside_day():
    assert crabel.is_inside(10.0, 5.0, 9.0, 6.0)
    assert not crabel.is_inside(10.0, 5.0, 10.0, 6.0)  # equal high is not inside
    assert not crabel.is_inside(10.0, 5.0, 9.0, 5.0)


def test_two_bar_narrow_range():
    two = np.linspace(30.0, 11.0, 20)
    assert crabel.is_two_bar_nr(two)
    tie = two.copy()
    tie[-1] = tie[-2]
    assert not crabel.is_two_bar_nr(tie)
    with_roll = np.concatenate([two[:10], [np.nan], two[10:]])  # NaN pairs are skipped
    assert crabel.is_two_bar_nr(with_roll)
    assert not crabel.is_two_bar_nr(two[1:])  # 19 valid ranges only
    assert not crabel.is_two_bar_nr(np.concatenate([two, [np.nan]]))  # last pair spans a roll


def test_hooks():
    prev = pd.Series({"o": 6.0, "h": 10.0, "l": 5.0, "c": 8.0})
    bear = pd.Series({"o": 4.5, "h": 9.0, "l": 4.4, "c": 8.5})
    assert crabel.is_bear_hook(prev, bear)
    assert not crabel.is_bull_hook(prev, bear)
    wide = pd.Series({"o": 4.5, "h": 9.6, "l": 4.4, "c": 8.5})  # range 5.2 > 5
    assert not crabel.is_bear_hook(prev, wide)
    bull = pd.Series({"o": 10.5, "h": 10.6, "l": 7.0, "c": 7.5})
    assert crabel.is_bull_hook(prev, bull)


def test_stretch_and_ten_day_range_use_previous_sessions_only():
    o = np.array([10.0, 10.0])
    assert crabel.stretch(o, np.array([11.0, 10.5]), np.array([9.5, 8.0])) == pytest.approx(0.5)
    n = 21
    days = pd.Index([date(2015, 1, 1) + pd.Timedelta(days=i) for i in range(n)])
    rng = np.arange(1.0, n + 1)
    daily = pd.DataFrame({"o": 100.0, "h": 100.0 + rng / 4, "l": 100.0 - 3 * rng / 4,
                          "c": 100.0, "contract": 1, "n": 1, "ib_h": 100.0 + rng / 8,
                          "ib_l": 100.0 - rng / 8}, index=days)  # fmt: skip
    t = _base._root_table(daily)
    assert math.isnan(t["dar10"].iloc[9])
    assert t["dar10"].iloc[10] == pytest.approx(np.mean(rng[:10]))  # rows 0..9, not row 10
    assert t["stretch10"].iloc[10] == pytest.approx(np.mean(rng[:10] / 4))
    assert math.isnan(t["ibw20"].iloc[19])
    assert t["ibw20"].iloc[20] == pytest.approx(np.mean(rng[:20] / 4))


def test_two_session_range_not_across_a_roll():
    days = pd.Index([date(2015, 1, d) for d in (5, 6, 7)])
    daily = pd.DataFrame({"o": 1.0, "h": [3.0, 4.0, 5.0], "l": [1.0, 2.0, 0.0], "c": 1.0,
                          "contract": [1, 1, 2], "n": 1, "ib_h": 1.0, "ib_l": 1.0},
                         index=days)  # fmt: skip
    t = _base._root_table(daily)
    assert math.isnan(t["two"].iloc[0])
    assert t["two"].iloc[1] == pytest.approx(3.0)
    assert math.isnan(t["two"].iloc[2])


def test_turtle_soup_levels_and_age():
    lows = np.array([5.0, 4.0, 3.0, 4.0, 5.0, 6.0, 7.0])
    highs = np.array([9.0, 8.0, 7.0, 8.0, 9.0, 10.0, 9.5])
    lo, age_lo, hi, age_hi = raschke.soup_levels(lows, highs)
    assert (lo, age_lo, hi, age_hi) == (3.0, 5, 10.0, 2)
    # a later equal low makes the extreme recent
    lo2, age2, _, _ = raschke.soup_levels(np.array([3.0, 4.0, 3.0]), np.array([5.0, 5.0, 5.0]))
    assert (lo2, age2) == (3.0, 1)


def test_eighty_twenty_as_written():
    assert raschke.eighty_twenty(1.0, 2.0, 1.0, 1.9) == 1
    assert raschke.eighty_twenty(1.2, 2.0, 1.0, 1.8) == 1  # boundaries count
    assert raschke.eighty_twenty(1.9, 2.0, 1.0, 1.1) == -1
    assert raschke.eighty_twenty(1.5, 2.0, 1.0, 1.9) == 0
    assert raschke.eighty_twenty(1.0, 1.0, 1.0, 1.0) == 0


def test_momentum_pinball_lbr_rsi():
    closes = np.array([125.0, 124.9, 124.7, 124.4, 124.0])  # accelerating fall
    v = raschke.lbr_rsi(closes)
    assert np.isnan(v[:4]).all()
    assert v[4] == pytest.approx(0.0)
    up = raschke.lbr_rsi(np.array([1.0, 1.1, 1.3, 1.6, 2.0]))
    assert up[4] == pytest.approx(100.0)


def test_anti_hook():
    k = np.array([50.0, 40.0, 30.0, 35.0])
    d = np.array([40.0, 41.0, 42.0, 43.0])
    lo, sh = raschke.anti_signals(k, d)
    assert lo.tolist() == [False, False, False, True]
    assert not sh.any()
    lo2, sh2 = raschke.anti_signals(100 - k, 100 - d)
    assert sh2.tolist() == [False, False, False, True]
    assert not lo2.any()


def test_overlap_zone():
    assert raschke.overlap_zone(np.array([10.0, 9.0, 11.0]), np.array([5.0, 6.0, 7.0])) == (
        7.0,
        9.0,
    )
    assert raschke.overlap_zone(np.array([10.0, 6.0]), np.array([8.0, 5.0])) is None


def test_oops_and_smash():
    assert williams_taylor.oops_side(4.0, 10.0, 5.0) == 1
    assert williams_taylor.oops_side(11.0, 10.0, 5.0) == -1
    assert williams_taylor.oops_side(7.0, 10.0, 5.0) == 0
    assert williams_taylor.smash_side(10.0, 5.0, 4.0) == 1
    assert williams_taylor.smash_side(10.0, 5.0, 11.0) == -1
    assert williams_taylor.smash_side(10.0, 5.0, 5.0) == 0


def test_taylor_buy_day_needs_one_to_three_down_sessions():
    assert williams_taylor.down_run(np.array([1.0, 1.0, 1.0]), np.array([2.0, 0.0, 0.0])) == 2
    o = np.ones(6)

    def seg(c: list[float]) -> SimpleNamespace:
        return SimpleNamespace(root=pd.DataFrame({"o": o[: len(c)], "c": c}))

    # p = 5 looks at sessions 1..4 (the four before it)
    assert williams_taylor.is_buy_day(seg([2, 2, 2, 2, 0, 2]), 5)  # run 1
    assert williams_taylor.is_buy_day(seg([2, 2, 0, 0, 0, 2]), 5)  # run 3
    assert not williams_taylor.is_buy_day(seg([2, 0, 0, 0, 0, 2]), 5)  # run 4
    assert not williams_taylor.is_buy_day(seg([0, 0, 0, 0, 2, 2]), 5)  # run 0


def test_ib_width_classes():
    assert profile.ib_width_class(5.0, 4.0) == 1
    assert profile.ib_width_class(3.0, 4.0) == -1
    assert profile.ib_width_class(4.0, 4.0) == 0
    assert profile.ib_width_class(4.0, math.nan) == 0


def test_point_of_control():
    p = _base.poc(np.array([1.0, 1.0]), np.array([1.0, 1.5]), np.array([100.0, 10.0]), 0.25)
    assert p == pytest.approx(1.0)
    tie = _base.poc(np.array([2.0, 1.0]), np.array([2.0, 1.0]), np.array([5.0, 5.0]), 0.25)
    assert tie == pytest.approx(1.0)  # lowest tick on a tie
    assert math.isnan(_base.poc(np.array([1.0]), np.array([1.0]), np.array([0.0]), 0.25))


def test_anchored_vwap():
    h = np.array([10.0, 11.0, 12.0, 13.0])
    lo = np.array([9.0, 10.0, 11.0, 12.0])
    c = np.array([9.5, 10.5, 11.5, 12.5])
    v = np.array([1.0, 2.0, 3.0, 0.0])
    fake = SimpleNamespace(mh=h, ml=lo, mc=c, mv=v, mt=np.arange(4))
    out = _base.anchored_vwap(fake, 1, 4)  # type: ignore[arg-type]
    tp = (h + lo + c) / 3
    assert np.isnan(out[0])
    assert out[1] == pytest.approx(tp[1])
    assert out[2] == pytest.approx((2 * tp[1] + 3 * tp[2]) / 5)
    assert out[3] == pytest.approx(out[2])  # zero volume keeps the average


def test_london_open_in_new_york_time():
    assert ranges.london_start_ns(date(2015, 1, 15)) == ns("2015-01-15", "03:00")
    # US daylight saving starts 2015-03-08, UK only on 2015-03-29: London 08:00 = 04:00 New York
    assert ranges.london_start_ns(date(2015, 3, 10)) == ns("2015-03-10", "04:00")
    assert ranges.london_start_ns(date(2015, 7, 1)) == ns("2015-07-01", "03:00")


def test_camarilla_levels():
    lv = ranges.camarilla(110.0, 100.0, 105.0)
    assert lv["H3"] == pytest.approx(107.75)
    assert lv["H4"] == pytest.approx(110.5)
    assert lv["L3"] == pytest.approx(102.25)
    assert lv["L4"] == pytest.approx(99.5)
    assert lv["H5"] == pytest.approx(115.5)
    assert lv["L5"] == pytest.approx(94.5)


def test_adx_gapper_setup():
    assert ranges.gapper_setup(31.0, 25.0, 20.0, o=99.0, prev_h=105.0, prev_l=100.0) == 1
    assert ranges.gapper_setup(30.0, 25.0, 20.0, o=99.0, prev_h=105.0, prev_l=100.0) == 0
    assert ranges.gapper_setup(31.0, 20.0, 25.0, o=106.0, prev_h=105.0, prev_l=100.0) == -1
    assert ranges.gapper_setup(31.0, 25.0, 20.0, o=106.0, prev_h=105.0, prev_l=100.0) == 0
    assert ranges.gapper_setup(math.nan, 25.0, 20.0, o=99.0, prev_h=105.0, prev_l=100.0) == 0


def test_w45_sign_rule():
    assert ranges.w45_side(125.0, 125.1) == 1
    assert ranges.w45_side(125.0, 124.9) == -1
    assert ranges.w45_side(125.0, 125.0) == 0


def test_vwap_crosses_and_clv():
    close = np.array([1.0, -1.0, 0.0, -1.0, 1.0])
    assert vwap.vwap_crosses(close, np.zeros(5)).tolist() == [0, 1, 1, 1, 2]
    assert vwap.clv(np.array([2.0, 1.0]), np.array([0.0, 1.0]), np.array([2.0, 1.0])).tolist() == [
        1.0,
        0.0,
    ]
