"""Synthetic unit and causality tests for the OPS-1 blind replication script."""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.desk_cost import DeskCost

NY_TZ = ZoneInfo("America/New_York")


def _load_rep_module() -> Any:
    """Load sibling ``rep.py`` without requiring a valid Python package name for ``OPS-1``."""
    rep_path = Path(__file__).resolve().with_name("rep.py")
    spec = importlib.util.spec_from_file_location("ops1_agy_rep", rep_path)
    if spec is None or spec.loader is None:
        msg = f"Unable to load module spec from {rep_path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rep = _load_rep_module()


def _utc_ts(d: date, hour: int, minute: int) -> pd.Timestamp:
    """Create a tz-aware UTC timestamp from a New York wall-clock time."""
    return pd.Timestamp(
        year=d.year, month=d.month, day=d.day, hour=hour, minute=minute, tz=NY_TZ
    ).tz_convert("UTC")


def test_add_months_first_of_month() -> None:
    """Exact calendar month addition from delivery-month 1st."""
    assert rep.add_months_first_of_month(date(2020, 3, 1), 21) == date(2021, 12, 1)
    assert rep.add_months_first_of_month(date(2020, 12, 1), 300) == date(2045, 12, 1)
    assert rep.add_months_first_of_month(date(2020, 6, 1), 113) == date(2029, 11, 1)
    with pytest.raises(ValueError, match="first calendar day"):
        rep.add_months_first_of_month(date(2020, 3, 15), 12)


def test_select_hedge_root_distance_and_tie_break() -> None:
    """Nearest unpurchased future by |m_G - m_F|, breaking ties toward shorter m_G."""
    # From ZF (50m): ZN is 28m away, ZT is 29m away -> ZN wins
    assert rep.select_hedge_root("ZF", ["ZT", "ZN", "UB"]) == "ZN"
    # From UB (300m): ZB (180m) is closest when available; else TN (113m)
    assert rep.select_hedge_root("UB", ["ZT", "TN", "ZB"]) == "ZB"
    assert rep.select_hedge_root("UB", ["ZT", "ZN", "TN"]) == "TN"
    assert rep.select_hedge_root("UB", []) is None


def test_leg_return_bp_amendment1_sign() -> None:
    """Long future gains positive yield bp when price rises (Amendment 1)."""
    # +1% price move = +100 pbps; at D = 10.0 -> +10.0 yield bp
    assert rep.leg_return_bp(100.0, 101.0, 10.0) == pytest.approx(10.0)
    assert rep.leg_return_bp(100.0, 99.0, 10.0) == pytest.approx(-10.0)


def test_tick_v1_leg_cost_bp_known_answer() -> None:
    """Known-answer verification of tick-v1 round-trip cost in yield bp."""
    # UB: tick = 1/32 = 0.03125, notional = 100_000 -> point_value = 1000
    # rt_points = 0.03125 + 2.50 / 1000 = 0.03375
    # At P = 150.0, D = 18.5: cost_bp = 10_000 * 0.03375 / (150 * 18.5)
    ub_cost = rep.tick_v1_leg_cost_bp(0.03125, 100_000.0, 150.0, 18.5)
    assert ub_cost == pytest.approx(337.5 / 2775.0)

    # ZT post-2019: tick = 1/256 = 0.00390625, notional = 200_000 -> point_value = 2000
    # rt_points = 0.00390625 + 2.50 / 2000 = 0.00515625
    zt_cost = rep.tick_v1_leg_cost_bp(0.00390625, 200_000.0, 105.0, 1.9)
    assert zt_cost == pytest.approx(51.5625 / 199.5)


def test_newey_west_t_known_answer_and_floor() -> None:
    """NW t returns NaN under 10 observations and matches manual Bartlett calculation."""
    assert math.isnan(rep.newey_west_t([1.0] * 9))
    assert math.isnan(rep.newey_west_t([2.0] * 20))

    rng = np.random.default_rng(42)
    x = rng.normal(loc=0.5, scale=1.0, size=100)
    # At n=100, lag = max(floor(4 * 1^(2/9)), 2) = 4
    e = x - x.mean()
    s = float(e @ e) / 100.0
    for k in range(1, 5):
        s += 2.0 * (1.0 - k / 5.0) * float(e[k:] @ e[:-k]) / 100.0
    expected = float(x.mean() / math.sqrt(s / 100.0))
    assert rep.newey_west_t(x) == pytest.approx(expected)


def test_tn_launch_date_filter() -> None:
    """TN rows before 2016-01-11 are ignored by build_contract_lookup."""
    rolls_df = pd.DataFrame(
        {
            "root": ["TN", "TN"],
            "session_date": [pd.Timestamp("2011-05-02"), pd.Timestamp("2016-01-12")],
            "front_id": [101.0, 102.0],
            "front_symbol": ["TNM1", "TNH6"],
            "second_id": [np.nan, np.nan],
            "second_symbol": [None, None],
            "rolled": [False, True],
        }
    )
    inst_df = pd.DataFrame(
        {
            "root": ["TN", "TN"],
            "instrument_class": ["F", "F"],
            "instrument_id": [101, 102],
            "raw_symbol": ["TNM1", "TNH6"],
            "expiration": [pd.Timestamp("2011-06-21"), pd.Timestamp("2016-03-21")],
            "min_price_increment": [0.015625, 0.015625],
            "unit_of_measure_qty": [100_000.0, 100_000.0],
            "first_seen": [pd.Timestamp("2010-10-01"), pd.Timestamp("2016-01-01")],
            "last_seen": [pd.Timestamp("2011-06-25"), pd.Timestamp("2016-03-25")],
        }
    )
    lookup = rep.build_contract_lookup(rolls_df, inst_df)
    assert ("TN", date(2011, 5, 2)) not in lookup
    assert ("TN", date(2016, 1, 12)) in lookup
    assert lookup[("TN", date(2016, 1, 12))].sector_date == date(2025, 8, 1)


def _make_synthetic_bars(
    iid: int, sym: str, pts: list[tuple[date, int, int, float]]
) -> pd.DataFrame:
    """Build a synthetic 1-minute bar DataFrame."""
    return pd.DataFrame(
        [
            {
                "ts": _utc_ts(sd, hh, mm),
                "session_date": sd,
                "instrument_id": iid,
                "symbol": sym,
                "open": px,
                "high": px,
                "low": px,
                "close": px,
                "volume": 100,
                "is_front": True,
            }
            for sd, hh, mm, px in pts
        ]
    )


def test_synthetic_end_to_end_audit_and_causality() -> None:
    """Synthetic end-to-end test: mapping, returns, costs, splits, audit, and causality."""
    d_prev = date(2020, 6, 9)
    d_op1 = date(2020, 6, 10)  # UB purchase (+1), hedged by ZB; exact 08:20/08:59/exit marks
    d_op2 = date(2020, 6, 11)  # Mixed direction ZB + small op + TIPS + no-coverage op
    d_op3 = date(2020, 6, 12)  # UB purchase (+1) but missing exit bar -> missing_exit_bar

    rolls_df = pd.DataFrame(
        [
            {
                "root": root,
                "session_date": pd.Timestamp(d),
                "front_id": fid,
                "front_symbol": sym,
                "second_id": np.nan,
                "second_symbol": None,
                "rolled": root == "UB" and d == d_op1,
            }
            for d in (d_prev, d_op1, d_op2, d_op3)
            for root, fid, sym in (("UB", 1001.0, "UBU0"), ("ZB", 2001.0, "ZBU0"))
        ]
    )
    inst_df = pd.DataFrame(
        {
            "root": ["UB", "ZB"],
            "instrument_class": ["F", "F"],
            "instrument_id": [1001, 2001],
            "raw_symbol": ["UBU0", "ZBU0"],
            "expiration": [pd.Timestamp("2020-09-21"), pd.Timestamp("2020-09-21")],
            "min_price_increment": [0.03125, 0.03125],
            "unit_of_measure_qty": [100_000.0, 100_000.0],
            "first_seen": [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-01-01")],
            "last_seen": [pd.Timestamp("2020-09-30"), pd.Timestamp("2020-09-30")],
        }
    )
    ops_df = pd.DataFrame(
        [
            {
                "operationId": "OP1",
                "operationDate": "2020-06-10",
                "operationType": "Outright Coupon Purchase",
                "totalParAmtAccepted": "500000000",
                "closeTime": "11:00",
                "maturityRangeStart": "2040-01-01",
                "maturityRangeEnd": "2050-01-01",
            },
            {
                "operationId": "OP2_BUY",
                "operationDate": "2020-06-11",
                "operationType": "Outright Coupon Purchase",
                "totalParAmtAccepted": "200000000",
                "closeTime": "11:00",
                "maturityRangeStart": "2034-01-01",
                "maturityRangeEnd": "2037-01-01",
            },
            {
                "operationId": "OP2_SELL",
                "operationDate": "2020-06-11",
                "operationType": "Outright Coupon Sale",
                "totalParAmtAccepted": "200000000",
                "closeTime": "14:00",
                "maturityRangeStart": "2034-01-01",
                "maturityRangeEnd": "2037-01-01",
            },
            {
                "operationId": "OP2_SMALL",
                "operationDate": "2020-06-11",
                "operationType": "Outright Coupon Purchase",
                "totalParAmtAccepted": "50000000",
                "closeTime": "11:00",
                "maturityRangeStart": "2040-01-01",
                "maturityRangeEnd": "2050-01-01",
            },
            {
                "operationId": "OP2_TIPS",
                "operationDate": "2020-06-11",
                "operationType": "Outright TIPS Purchase",
                "totalParAmtAccepted": "500000000",
                "closeTime": "11:00",
                "maturityRangeStart": "2040-01-01",
                "maturityRangeEnd": "2050-01-01",
            },
            {
                "operationId": "OP2_NO_COV",
                "operationDate": "2020-06-11",
                "operationType": "Outright Coupon Purchase",
                "totalParAmtAccepted": "500000000",
                "closeTime": "11:00",
                "maturityRangeStart": "2021-01-01",
                "maturityRangeEnd": "2022-01-01",
            },
            {
                "operationId": "OP3_MISS",
                "operationDate": "2020-06-12",
                "operationType": "Outright Coupon Purchase",
                "totalParAmtAccepted": "500000000",
                "closeTime": "11:00",
                "maturityRangeStart": "2040-01-01",
                "maturityRangeEnd": "2050-01-01",
            },
        ]
    )

    contracts = rep.build_contract_lookup(rolls_df, inst_df)
    init_audits, planned, elig_days = rep.plan_operations_and_pairs(ops_df, contracts)
    assert len(planned) == 2
    assert elig_days["validation"] == [d_op1, d_op2, d_op3]

    # UB moves +0.37 to 08:19, +0.555 to 08:59, +0.74 to 10:59; 11:00 is post-exit
    bars_by_root = {
        "UB": _make_synthetic_bars(
            1001,
            "UBU0",
            [
                (d_prev, 14, 59, 200.0),
                (d_op1, 8, 19, 200.37),
                (d_op1, 8, 59, 200.555),
                (d_op1, 10, 59, 200.74),
                (d_op1, 11, 0, 250.0),
                (d_op1, 14, 59, 201.0),
            ],
        ),
        "ZB": _make_synthetic_bars(
            2001,
            "ZBU0",
            [
                (d_prev, 14, 59, 150.0),
                (d_op1, 8, 19, 150.0),
                (d_op1, 8, 59, 150.0),
                (d_op1, 10, 59, 150.0),
                (d_op1, 11, 0, 100.0),
                (d_op1, 14, 59, 150.0),
            ],
        ),
    }

    synth_dc = {
        "UB": DeskCost(
            name="UB", c1_bp=0.01, c2_bp_per_k=0.0, dv01_min_k=1.0, dv01_max_k=10.0, root="UB"
        ),
        "ZB": DeskCost(
            name="ZB", c1_bp=0.02, c2_bp_per_k=0.0, dv01_min_k=1.0, dv01_max_k=10.0, root="ZB"
        ),
    }

    bars_idx = rep.index_bars(bars_by_root, {d_op1, d_op3})
    traded, final_audits, dropped = rep.price_pairs(planned, bars_idx, synth_dc, init_audits)

    assert len(traded) == 1
    assert len(dropped) == 1
    assert dropped[0]["reason"] == "missing_exit_bar"

    tp = traded[0]
    assert tp.gross_bp == pytest.approx(2.0)
    assert tp.desk_net_bp == pytest.approx(1.94)
    assert tp.on_0820_bp == pytest.approx(1.0)
    assert tp.id_0820_bp == pytest.approx(1.0)
    assert tp.on_0859_bp == pytest.approx(1.5)
    assert tp.id_0859_bp == pytest.approx(0.5)
    assert tp.planned.is_front_switch is True

    assert len(final_audits) == 7
    assert final_audits["OP1"].status == "mapped"
    assert final_audits["OP2_BUY"].reason == "mixed_direction"
    assert final_audits["OP2_SELL"].reason == "mixed_direction"
    assert final_audits["OP2_SMALL"].reason == "par_below_100m_test_op"
    assert final_audits["OP2_TIPS"].reason == "non_coupon_type:Outright TIPS Purchase"
    assert final_audits["OP2_NO_COV"].reason == "covers_no_future"
    assert final_audits["OP3_MISS"].reason == "missing_exit_bar"

    caus = rep.run_causality_self_check(planned, traded, bars_by_root, synth_dc, init_audits)
    assert caus["passed"] is True
    assert caus["n_pairs_individually_corrupted_after_exit"] == 1
    assert caus["max_abs_diff_gross_bp"] == 0.0
    assert caus["max_abs_diff_desk_net_bp"] == 0.0
    assert caus["max_abs_diff_tick_net_bp"] == 0.0
