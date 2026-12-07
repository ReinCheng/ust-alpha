"""Pure helpers of the L0 batch 6 extract and power scripts (synthetic data, known answers)."""

import datetime as dt
import tomllib

import numpy as np
import pandas as pd
import pytest

from scripts import l0_extract_spreads as ex
from scripts import l0_power_b6 as pw
from ustalpha.eval import desk_cost


def test_next_quarterly_wraps_the_year() -> None:
    assert ex.next_quarterly(dt.date(2018, 12, 1)) == dt.date(2019, 3, 1)
    assert ex.next_quarterly(dt.date(2018, 3, 1)) == dt.date(2018, 6, 1)


def test_session_range_starts_after_previous_fnd_and_is_clipped() -> None:
    # previous FND Friday 2018-11-30 -> first session Monday 2018-12-03
    span = ex.session_range(
        dt.date(2018, 11, 30), dt.date(2019, 2, 28), dt.date(2010, 6, 7), dt.date(2018, 12, 31)
    )
    assert span == (dt.date(2018, 12, 3), dt.date(2018, 12, 31))
    assert (
        ex.session_range(
            dt.date(2019, 2, 28), dt.date(2019, 5, 31), dt.date(2010, 6, 7), dt.date(2018, 12, 31)
        )
        is None
    )
    # TN starts mid-pair
    span = ex.session_range(
        dt.date(2015, 11, 30), dt.date(2016, 2, 29), dt.date(2016, 1, 12), dt.date(2018, 12, 31)
    )
    assert span == (dt.date(2016, 1, 12), dt.date(2016, 2, 29))


def _defs() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "instrument_id": [1, 2, 3],
            "raw_symbol": ["ZNH9", "ZNH9", "ZNZ8-ZNH9"],
            "instrument_class": ["F", "F", "S"],
            "expiration": ["2019-03-20", "2029-03-21", "2018-12-19"],
            "first_seen": ["2018-06-06", "2028-06-06", "2018-06-06"],
            "last_seen": ["2019-03-22", "2029-03-22", "2018-12-21"],
        }
    )


def test_match_definition_uses_expiry_month_and_listing_date() -> None:
    d = _defs()
    on = dt.date(2018, 12, 5)
    got = ex.match_definition(d, "ZNH9", "F", dt.date(2019, 3, 1), on)
    assert got["instrument_id"].tolist() == [1]  # the 2029 reuse of the symbol is not matched
    got = ex.match_definition(d, "ZNZ8-ZNH9", "S", dt.date(2018, 12, 1), on)
    assert got["instrument_id"].tolist() == [3]
    assert ex.match_definition(d, "ZNZ8-ZNH9", "S", dt.date(2018, 12, 1), dt.date(2018, 1, 2)).empty


def test_keys_has_one_row_per_leg() -> None:
    sched = pd.DataFrame(
        {
            "root": ["ZN"],
            "fnd": [dt.date(2019, 2, 28)],
            "start_session": [dt.date(2018, 12, 3)],
            "end_session": [dt.date(2018, 12, 31)],
            "front_id": [1],
            "front_symbol": ["ZNH9"],
            "next_id": [2],
            "next_symbol": ["ZNM9"],
            "spread_id": [3],
            "spread_symbol": ["ZNH9-ZNM9"],
        }
    )
    k = ex.keys(sched)
    assert sorted(k["leg"]) == ["front", "next", "spread"]
    assert dict(zip(k["leg"], k["instrument_id"], strict=True)) == {
        "front": 1,
        "next": 2,
        "spread": 3,
    }


def test_desk_at_decision_size_writes_only_the_3k_cost() -> None:
    table = """
[instruments.TY]
root = "ZN"
cost1 = -0.1
cost2 = -0.01
dv01_min_k = 1.0
dv01_max_k = 10.0
"""
    text, found = ex.desk_at_decision_size(table)
    assert found == ["ZN"]
    raw = tomllib.loads(text)["instruments"]["ZN"]
    assert raw["cost2"] == 0.0
    assert raw["dv01_min_k"] == raw["dv01_max_k"] == desk_cost.DECISION_K
    assert desk_cost.parse(text)["ZN"].order_cost_bp(3.0) == pytest.approx(0.1 + 0.03)


def test_to_bp_and_spread_cost() -> None:
    # one point on a 100 price with duration 5 is 1e4 / 500 = 20 bp
    assert pw.to_bp(1.0, 100.0, 5.0) == pytest.approx(20.0)
    assert pw.spread_v1_points(1 / 128) == pytest.approx(1 / 128 + 0.005)


def test_mde() -> None:
    assert pw.mde(1.0, 25.0) == pytest.approx(2.0 / 10.0)
    assert np.isnan(pw.mde(1.0, 0.0))


def test_roll_window_sessions_are_the_ten_business_days_before_fnd() -> None:
    days = pw.roll_window_sessions([dt.date(2018, 11, 30)])
    assert len(days) == 10
    assert max(days) == dt.date(2018, 11, 29)
    assert dt.date(2018, 11, 22) not in days  # Thanksgiving
    assert min(days) == dt.date(2018, 11, 15)


def _bars() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "session_date": ["d1", "d1", "d1", "d2"],
            "hm": ["08:20", "08:28", "08:40", "09:00"],
            "close": [1.0, 2.0, 3.0, 4.0],
        }
    )


def test_asof_marks_use_bars_starting_before_the_clock() -> None:
    m = pw.asof_marks(_bars(), "08:29")
    assert m.to_dict() == {"d1": 2.0}
    m = pw.asof_marks(_bars(), "08:28")
    assert m.to_dict() == {"d1": 1.0}


def test_traded_between() -> None:
    t = pw.traded_between(_bars(), "08:29", "08:45")
    assert t.to_dict() == {"d1": True}


def test_trailing_residuals_exact_fit_and_causal() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(size=(80, 2))
    y = 0.5 + x @ np.array([2.0, -1.0])
    e = pw.trailing_residuals(y, x, window=20, min_obs=15)
    assert np.all(np.isnan(e[:20]))
    assert np.allclose(e[20:], 0.0, atol=1e-9)
    y2 = y + rng.normal(size=80)
    base = pw.trailing_residuals(y2, x)
    bumped = y2.copy()
    bumped[60:] += 100.0
    after = pw.trailing_residuals(bumped, x)
    np.testing.assert_allclose(after[:60], base[:60])


def test_trailing_z_is_causal() -> None:
    e = np.random.default_rng(1).normal(size=200)
    z = pw.trailing_z(e)
    e2 = e.copy()
    e2[150:] *= 50.0
    np.testing.assert_allclose(pw.trailing_z(e2)[:150], z[:150])
    sd = np.std(e[40:100], ddof=1)
    assert z[100] == pytest.approx(e[100] / sd)


def test_change_within_pair_never_crosses_a_roll() -> None:
    v = pd.Series([1.0, 2.0, 4.0, 10.0, 11.0])
    pair = pd.Series(["a", "a", "a", "b", "b"])
    got = pw.change_within_pair(v, pair, 1)
    assert got.isna().tolist() == [True, False, False, True, False]
    got3 = pw.change_within_pair(v, pair, 2)
    assert got3.tolist()[2] == 3.0
    assert np.isnan(got3.tolist()[3])


def test_robust_sd_and_top_share() -> None:
    assert pw.robust_sd([0.0, 0.0, 0.0, 5.0]) == 0.0
    x = np.r_[np.ones(99), 10.0]
    assert pw.top_share(x) == pytest.approx(100.0 / 199.0)
