"""Known-answer execution, accounting and metric tests using synthetic bars."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
import pytest
from accounting import performance_metrics, reconcile_ledger
from backtest import Costs, simulate
from pandas.testing import assert_frame_equal

SECOND = pd.Timedelta(seconds=1)


def _bars(open_px: Sequence[float], close_px: Sequence[float]) -> pd.DataFrame:
    start = pd.date_range("2000-01-01", freq="s", periods=len(open_px), tz="UTC")
    return pd.DataFrame(
        {
            "bar_start": start,
            "bar_end": start + SECOND,
            "segment": "s",
            "open_px": open_px,
            "close_px": close_px,
        }
    )


def _orders(bars: pd.DataFrame, bar_ids: list[int], targets: Sequence[float]) -> pd.DataFrame:
    selected = bars.iloc[bar_ids].reset_index(drop=True)
    return pd.DataFrame(
        {
            "decision_ts": selected["bar_start"],
            "available_at": selected["bar_start"],
            "segment": selected["segment"],
            "target_units": targets,
        }
    )


def test_next_open_paths_match_after_latency_and_before_deadline() -> None:
    """An exit fills strictly before deadline and late price changes leave the prefix intact."""
    bars = _bars([100, 110, 120, 105, 108, 105, 107], [105, 115, 121, 106, 110, 104, 108])
    decisions = _orders(bars, [1, 3, 5], [2, 0, 9])
    starts = bars["bar_start"]
    decisions["deadline_ts"] = [pd.NaT, starts.iloc[5], starts.iloc[6]]
    costs = Costs(fee_quote_per_unit=0.5)
    vector = simulate(
        bars, decisions, kind="equity", initial_cash_base=1000, costs=costs, latency="1s"
    )
    event = simulate(
        bars,
        decisions,
        kind="equity",
        initial_cash_base=1000,
        costs=costs,
        latency="1s",
        engine="event",
    )
    assert_frame_equal(vector.ledger, event.ledger)
    assert_frame_equal(vector.orders, event.orders)
    assert event.orders["status"].tolist() == ["filled", "filled", "expired"]
    assert event.orders["order_ts"].tolist() == [starts.iloc[i] for i in (2, 4, 6)]
    assert event.orders["fill_ts"].tolist() == [starts.iloc[2], starts.iloc[4], pd.NaT]
    assert event.ledger["equity_base"].tolist() == pytest.approx(
        [1000, 1000, 1001, 971, 974, 974, 974]
    )
    assert event.ledger["turnover_base"].sum() == 456
    assert max(reconcile_ledger(event.ledger, 1000).values()) == pytest.approx(0)

    changed = bars.copy()
    changed.loc[5:, ["open_px", "close_px"]] = 10_000
    rerun = simulate(
        changed,
        decisions,
        kind="equity",
        initial_cash_base=1000,
        costs=costs,
        latency="1s",
        engine="event",
    )
    assert_frame_equal(event.ledger.iloc[:5], rerun.ledger.iloc[:5])
    assert_frame_equal(event.orders, rerun.orders)


def test_targets_supersede_and_reversal_trades_full_difference() -> None:
    """Size orders from actual holdings after replacements and repeated targets."""
    bars = _bars([100] * 5, [100] * 5)
    orders = _orders(bars, [0, 0, 2, 3, 4], [1, 2, 2, -3, 0])
    orders.loc[0, "decision_ts"] += SECOND / 4
    orders.loc[1, "decision_ts"] += SECOND / 2
    vector = simulate(bars, orders, kind="equity", initial_cash_base=1000)
    event = simulate(bars, orders, kind="equity", initial_cash_base=1000, engine="event")
    assert_frame_equal(vector.orders, event.orders)
    assert vector.orders["status"].tolist() == [
        "superseded",
        "filled",
        "unchanged",
        "filled",
        "filled",
    ]
    assert vector.ledger["fill_units"].tolist() == [0, 2, 0, -5, 3]
    assert vector.ledger["turnover_base"].sum() == 1000
    assert vector.ledger["equity_base"].tolist() == [1000] * 5


def test_aggressive_spread_slippage_impact_and_fees_are_charged_once() -> None:
    """Twenty adverse price bp per side and direct fees bridge gross and net P&L."""
    bars = _bars([100, 100, 120], [100, 108, 120])
    decisions = _orders(bars, [1, 2], [2, 0]).assign(impact_liquidity_units=8)
    costs = Costs(
        fee_quote_per_unit=0.5, fee_pbps=100, half_spread_pbps=5, slippage_pbps=5, impact_pbps=20
    )
    result = simulate(bars, decisions, kind="equity", initial_cash_base=1000, costs=costs)
    assert result.orders["fill_px"].tolist() == pytest.approx([100.20, 119.76])
    assert result.orders["fee_quote"].tolist() == pytest.approx([3.004, 3.3952])
    assert result.ledger["execution_cost_base"].sum() == pytest.approx(0.88)
    assert result.ledger["market_and_carry_pnl_base"].sum() == pytest.approx(40)
    assert result.ledger["net_pnl_base"].sum() == pytest.approx(32.7208)
    assert result.ledger["turnover_base"].sum() == pytest.approx(439.92)


@pytest.mark.parametrize(
    ("miss_rate", "expected", "net"),
    [
        (0.0, ["no_trade_through", "filled", "filled", "filled"], 1.0),
        (1.0, ["no_trade_through", "limit_miss", "limit_miss", "unchanged"], 0.0),
    ],
)
def test_passive_trade_through_miss_and_live_inventory(
    miss_rate: float, expected: list[str], net: float
) -> None:
    """A touch fails, and misses change the next target's requested trade."""
    bars = _bars([100] * 5, [100] * 5).assign(
        low_px=[99, 99, 98, 99, 99], high_px=[101, 101, 101, 102, 101]
    )
    decisions = _orders(bars, [1, 2, 3, 4], [1, 1, -1, 0]).assign(
        fill_model=["limit", "limit", "limit", "next-bar"], limit_px=[99, 99, 101, None]
    )
    result = simulate(
        bars,
        decisions,
        kind="equity",
        initial_cash_base=1000,
        engine="event",
        limit_miss_rate=miss_rate,
        costs=Costs(fee_quote_per_unit=0.5),
    )
    assert result.orders["status"].tolist() == expected
    assert result.orders["requested_units"].iloc[2] == (-2 if miss_rate == 0 else -1)
    assert result.ledger["net_pnl_base"].sum() == pytest.approx(net)
    if miss_rate == 0:
        assert result.orders["fill_px"].iloc[1:3].tolist() == [99, 101]
        assert result.orders["fill_ts"].iloc[1] == bars["bar_end"].iloc[2]


def test_passive_random_draw_is_reproducible() -> None:
    """A fixed seed produces the same passive fills when inputs are repeated."""
    bars = _bars([100] * 4, [100] * 4).assign(low_px=98, high_px=102)
    orders = _orders(bars, [1, 2, 3], [1, 2, 0]).assign(
        fill_model=["limit", "limit", "next-bar"], limit_px=[99, 99, None]
    )
    first = simulate(
        bars,
        orders,
        kind="equity",
        initial_cash_base=1000,
        engine="event",
        limit_miss_rate=0.5,
        seed=0,
    )
    second = simulate(
        bars,
        orders,
        kind="equity",
        initial_cash_base=1000,
        engine="event",
        limit_miss_rate=0.5,
        seed=0,
    )
    assert_frame_equal(first.orders, second.orders)
    assert first.orders["status"].tolist() == ["filled", "limit_miss", "filled"]


def test_vwap_requires_full_window_and_sufficient_volume() -> None:
    """A bar may end at the deadline but cannot include trades after it."""
    bars = _bars([100, 100, 102, 103, 103, 104], [100, 101, 102, 103, 103, 104]).assign(
        vwap_px=[100, 101, 102, 103, None, 104], volume_units=[100, 100, 100, 100, 0, 100]
    )
    starts = bars["bar_start"]
    orders = _orders(bars, [1, 2, 3, 4, 5], [5, 30, 1, 7, 0]).assign(
        fill_model=["vwap", "vwap", "vwap", "vwap", "next-bar"],
        deadline_ts=[starts.iloc[2], pd.NaT, starts.iloc[3] + SECOND / 2, pd.NaT, pd.NaT],
    )
    result = simulate(
        bars,
        orders,
        kind="equity",
        initial_cash_base=1000,
        engine="event",
        max_vwap_participation=0.1,
    )
    assert result.orders["status"].tolist() == [
        "filled",
        "insufficient_volume",
        "expired",
        "insufficient_volume",
        "filled",
    ]
    assert result.orders["fill_ts"].iloc[0] == starts.iloc[2]
    assert result.orders["fill_px"].iloc[0] == 101
    assert result.ledger["position_units"].tolist() == [0, 5, 5, 5, 5, 0]
    assert result.ledger["net_pnl_base"].sum() == pytest.approx(15)
    with pytest.raises(ValueError, match="require the event engine"):
        simulate(bars, orders, kind="equity", initial_cash_base=1000)


def test_futures_variation_roll_and_dv01() -> None:
    """Close and reopen dated contracts, reconciling multipliers and both roll legs."""
    bars = _bars([100, 101, 102, 140, 141, 139], [100, 103, 103, 140, 140, 140]).assign(
        segment=["old"] * 3 + ["new"] * 3,
        contract=["A"] * 3 + ["B"] * 3,
        dv01_quote_per_unit=[40, 40, 45, 60, 60, 60],
    )
    orders = _orders(bars, [1, 2, 4, 5], [2, 0, -1, 0])
    result = simulate(
        bars,
        orders,
        kind="futures",
        initial_cash_base=100_000,
        multiplier=1000,
        costs=Costs(fee_quote_per_unit=2),
    )
    ledger = result.ledger
    assert ledger["variation_quote"].tolist() == [0, 4000, -2000, 0, 1000, 1000]
    assert ledger["position_dv01_base"].tolist() == [0, 80, 0, 0, -60, 0]
    assert ledger["principal_quote"].sum() == 0
    assert ledger["fee_quote"].sum() == 12
    assert ledger["equity_base"].iloc[-1] == 103_988
    assert max(reconcile_ledger(ledger, 100_000).values()) == 0
    with pytest.raises(ValueError, match="segment old ends with an open position"):
        simulate(
            bars,
            orders.drop(index=1),
            kind="futures",
            initial_cash_base=100_000,
            multiplier=1000,
            allow_open_end=True,
        )
    with pytest.raises(ValueError, match="contract change requires a new segment"):
        simulate(
            bars.assign(segment="s"),
            orders.assign(segment="s"),
            kind="futures",
            initial_cash_base=100_000,
            multiplier=1000,
        )


def test_bond_dirty_accrual_coupon_and_fx_translation() -> None:
    """An accrued reset, prior-inventory coupon and FX on unswept cash reconcile."""
    bars = _bars([100] * 4, [100] * 4).assign(
        accrued_open_px=[0.6, 0.7, 0.0, 0.1],
        accrued_close_px=[0.7, 0.8, 0.1, 0.2],
        cash_flow_quote_per_unit=[0, 0, 1, 0],
        fx_to_base=[1.1, 1.2, 1.25, 1.3],
    )
    result = simulate(bars, _orders(bars, [1, 3], [10, 0]), kind="bond", initial_cash_base=1000)
    ledger = result.ledger
    assert ledger["principal_quote"].tolist() == pytest.approx([0, -1007, 0, 1001])
    assert ledger["carry_quote"].tolist() == [0, 0, 10, 0]
    assert ledger["fx_pnl_base"].tolist() == pytest.approx([0, 0, 0.05, 0.20])
    assert ledger["equity_base"].tolist() == pytest.approx([1000, 1001.2, 1005, 1005.2])
    assert max(reconcile_ledger(ledger, 1000).values()) == pytest.approx(0, abs=1e-10)
    corrupt = ledger.copy()
    corrupt.loc[2, "carry_quote"] = 20
    with pytest.raises(ValueError, match="cash_quote"):
        reconcile_ledger(corrupt, 1000)


def test_spot_fx_short_cash_and_inventory() -> None:
    """A short spot FX trade receives quote principal and carries a base-unit liability."""
    bars = _bars([1.20, 1.20, 1.10], [1.20, 1.15, 1.10])
    orders = _orders(bars, [1, 2], [-10, 0])
    result = simulate(
        bars, orders, kind="fx", initial_cash_base=100, costs=Costs(fee_quote_per_unit=0.01)
    )
    assert result.ledger["principal_quote"].tolist() == pytest.approx([0, 12, -11])
    assert result.ledger["inventory_quote"].tolist() == pytest.approx([0, -11.5, 0])
    assert result.ledger["equity_base"].tolist() == pytest.approx([100, 100.40, 100.80])


def test_open_end_policy_and_no_order_carry_across_segments() -> None:
    """Late orders expire at boundaries and open terminal inventory requires an explicit policy."""
    bars = _bars([100, 101, 150, 151], [100, 101, 150, 152]).assign(segment=["a", "a", "b", "b"])
    orders = _orders(bars, [1, 2], [1, 1])
    orders.loc[0, "decision_ts"] += SECOND / 2
    orders.loc[1, "decision_ts"] += SECOND / 2
    with pytest.raises(ValueError, match="segment b ends with an open position"):
        simulate(bars, orders, kind="equity", initial_cash_base=1000)
    result = simulate(bars, orders, kind="equity", initial_cash_base=1000, allow_open_end=True)
    assert result.orders["status"].tolist() == ["no_bar", "filled"]
    assert result.ledger["position_units"].tolist() == [0, 0, 0, 1]
    assert result.ledger["equity_base"].iloc[-1] == 1001
    flat = simulate(bars, orders.iloc[:0], kind="equity", initial_cash_base=1000)
    assert flat.orders.empty
    assert flat.ledger["equity_base"].tolist() == [1000] * 4


def test_naive_timestamps_and_late_inputs_fail() -> None:
    """Reject bars without a timezone and decisions before availability."""
    bars = _bars([100] * 3, [100] * 3)
    orders = _orders(bars, [1, 2], [1, 0])
    with pytest.raises(ValueError, match="bar_start must have an explicit time zone"):
        simulate(
            bars.assign(bar_start=bars["bar_start"].dt.tz_localize(None)),
            orders,
            kind="equity",
            initial_cash_base=1000,
        )
    late = orders.assign(available_at=orders["available_at"] + SECOND)
    with pytest.raises(ValueError, match="look-ahead"):
        simulate(bars, late, kind="equity", initial_cash_base=1000)


def test_metrics_include_initial_equity_and_turnover_denominator() -> None:
    """Returns of -10% and +20% compound to +8% after a 10% drawdown."""
    ledger = pd.DataFrame({"equity_base": [90, 108], "turnover_base": [20, 45]})
    result = performance_metrics(ledger, 100, periods_per_year=2, risk_free_per_period=0.02)
    assert result == pytest.approx(
        {
            "periods": 2,
            "net_pnl_base": 8,
            "total_return": 0.08,
            "max_drawdown": 0.1,
            "turnover_base": 65,
            "turnover_over_prior_nav": 0.7,
            "cagr": 0.08,
            "annualized_volatility": 0.3,
            "annualized_sharpe": 0.2,
        }
    )
    assert performance_metrics(ledger, 100)["annualized_volatility"] is None
    flat = performance_metrics(ledger.assign(equity_base=100), 100, periods_per_year=2)
    assert flat["annualized_sharpe"] is None
