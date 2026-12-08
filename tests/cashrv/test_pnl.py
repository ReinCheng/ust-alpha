from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import cards, financing, marks, pnl
from ustalpha.cashrv.curve import CASH_BUCKETS, HEDGE_ROOTS
from ustalpha.cashrv.windows import ny_clock, read_cash_prices, resolve_range, settle_days
from ustalpha.eval.desk_cost import DeskCost
from ustalpha.screen.marks import held_contract_returns
from ustalpha.screen.windows import HoldoutSealedError


def _rates(dates, series="SOFR", pct=3.6):
    days = pd.DatetimeIndex(dates, tz="UTC")
    return pd.DataFrame({"date": days, "rate_type": series, "rate_pct": pct})


def _cash(days, *, maturity="2024-05-28", px=100.0, eod=None):
    return pd.DataFrame(
        {
            "date": pd.DatetimeIndex(days),
            "cusip": "T",
            "type_raw": "MARKET BASED NOTE",
            "security_type": "note",
            "coupon_pct": 4.0,
            "maturity": pd.Timestamp(maturity),
            "buy_sell_available_at": ny_clock(days, 13),
            "buy_px": px,
            "sell_px": 99.99,
            "eod_px": px if eod is None else eod,
        }
    )


def _costs():
    names = (*HEDGE_ROOTS, *(f"UST{n}YR" for n in CASH_BUCKETS))
    return pnl.OrderCosts(
        models={
            name: DeskCost(name=name, c1_bp=0.1, c2_bp_per_k=0.02, dv01_min_k=0.1, dv01_max_k=5.0)
            for name in names
        }
    )


def _entry(days, *, side=1, style="unhedged", due=-1):
    return pnl.Entry(cusip="T", entry_day=days[0], due=days[due], root="ZF", style=style, side=side)


def _market(prices, rates=None, futures=None, holidays=(), early=()):
    source = _rates(pd.bdate_range("2019-01-01", "2020-12-31")) if rates is None else rates
    return pnl.prepare_market(
        prices, futures or {}, source, _costs(), holidays, early=early, sample="development"
    )


def test_c0_coupon_and_holiday_known_answer():
    days = (date(2019, 5, 23), date(2019, 5, 24), date(2019, 5, 28), date(2019, 5, 29))
    holiday = date(2019, 5, 27)
    settles = settle_days(days, {holiday})
    assert list(settles.date) == [
        date(2019, 5, 24),
        date(2019, 5, 28),
        date(2019, 5, 29),
        date(2019, 5, 30),
    ]
    accrued = np.asarray([2 * 177 / 181, 0, 2 / 184, 4 / 184])
    # A par coupon bond held at a constant 4% street yield.
    expected_dirty = 100 * 1.02 ** np.asarray([177 / 181, 0, 1 / 184, 2 / 184])
    clean = expected_dirty - accrued
    market = _market(_cash(days, px=clean), holidays={holiday}, early={days[1]})
    trade = pnl.prepare_trade(market, _entry(days))
    charges = pnl.trade_costs(market, trade, pnl.trade_sessions(market, trade))
    gross = pnl.execute(market, trade, charges).daily["gross_bp"].to_numpy(dtype=float)
    dv01 = market.cash_marks["T"].loc[days[0], "dv01_usd_per_100"]
    accrued_amount = np.diff(accrued) + np.asarray([2, 0, 0])
    discount_accretion = np.diff(clean)
    gc = expected_dirty[0] * 0.036 / 360 * np.asarray([4, 1, 1])
    np.testing.assert_allclose(
        gross * dv01, np.r_[0, accrued_amount + discount_accretion - gc], atol=1e-12
    )
    assert abs(gross[1] * dv01) < 0.05  # No two-point coupon jump.
    np.testing.assert_allclose(
        market.cash_marks["T"]["yield_pct"].to_numpy(dtype=float),
        4.0,
        atol=1e-12,
    )


def test_switch_to_sofr_on_effective_april_2():
    calendar = (date(2018, 3, 28), date(2018, 3, 29), date(2018, 4, 2))
    settles = (date(2018, 3, 29), date(2018, 4, 2), date(2018, 4, 3))
    rates = _rates(
        ["2018-03-29", "2018-04-02", "2018-04-02"], ["EFFR", "EFFR", "SOFR"], [1.8, 3.6, 9.0]
    )
    values = financing.financing_fractions(rates, calendar, settles).fractions
    np.testing.assert_allclose(values["gc_fraction"], [0, 4 * 0.018 / 360, 0.09 / 360])


def _roll(days):
    panel = pd.DataFrame(
        {
            "session_date": days,
            "instrument_id": [1, 1, 2, 2],
            "symbol": ["A", "A", "B", "B"],
            "mark_px": [100.0, 101.0, 109.0, 110.0],
            "dv01_bp": [5.0, 9.0, 9.0, 9.0],
        }
    )
    other = pd.Series([110.0], index=pd.MultiIndex.from_tuples([(days[1], 2)]))
    return held_contract_returns(panel, other).set_index("session_date")


def test_c0_daily_trade_conservation_across_roll():
    days = tuple(pd.bdate_range("2019-06-13", periods=4).date)
    source = _roll(days)
    market = _market(_cash(days, eod=[100, 100.03, 100.07, 100.01]), futures={"ZF": source})
    long = _entry(days, style="future_single")
    short = _entry(days, style="future_single", side=-1)
    book = cards.simulate(market, cards.plan_entries(market, [long, short]))
    np.testing.assert_allclose(pnl.futures_path(source, pd.Index(days)), [0, 20, -20, 20])
    np.testing.assert_allclose(book.daily["gross_bp"], 0)
    assert book.daily["roll_bp"].iloc[1] == pytest.approx(4 * 0.16)
    assert book.daily["net_bp"].sum() == pytest.approx(book.trades["net_bp"].sum(), abs=1e-9)
    assert book.daily["net_usd"].sum() == pytest.approx(3000 * book.daily["net_bp"].sum())
    assert pnl.futures_path(source, pd.Index(days[1:])).tolist()[1] == pytest.approx(-100 / 9)


def test_marked_roll_defers_on_outage_without_a_cross_contract_return():
    days = pd.bdate_range("2020-02-26", periods=4)
    marks_a = pd.DataFrame(
        {
            "session_date": days[[0, 2, 3]],
            "instrument_id": [1, 2, 2],
            "symbol": ["A", "B", "B"],
            "ts": ny_clock(days[[0, 2, 3]].date, 15, 29),
            "mark_px": [100.0, 111.0, 112.0],
            "dv01_bp": 5.0,
        }
    )
    both = pd.DataFrame(
        {
            "session_date": [days[2], days[2]],
            "instrument_id": [1, 2],
            "symbol": ["A", "B"],
            "ts": ny_clock([days[2].date()] * 2, 15, 29),
            "mark_px": [101.0, 111.0],
        }
    )
    event = pd.DataFrame(
        {
            "session_date": [days[1]],
            "next_day": [days[2]],
            "instrument_id": [1],
            "symbol": ["A"],
            "next_id": [2],
            "next_symbol": ["B"],
        }
    )
    front, incoming = marks._roll_marks(marks_a, event, both, morning=False, root="ZF")
    path = held_contract_returns(front, incoming).set_index("session_date")
    assert path["roll_out"].tolist() == [False, True, False]
    np.testing.assert_allclose(pnl.futures_path(path, pd.Index(days.date)), [0, 0, 20, 20])


def test_spike_rule_blocks_entry_defers_exit_and_forces_third_session():
    days = tuple(pd.bdate_range("2019-06-03", periods=8).date)
    all_spike = _market(_cash(days, eod=[100, 103, 103, 103, 103, 100, 100, 100]))
    trade = pnl.prepare_trade(all_spike, _entry(days, due=1))
    assert trade.forced
    assert trade.exit == days[4]
    fill = pnl.execute(
        all_spike, trade, pnl.trade_costs(all_spike, trade, pnl.trade_sessions(all_spike, trade))
    )
    # Internal spikes carry the last clean mark and keep daily funding and accrual.
    assert fill.daily["gross_bp"].iloc[1:4].abs().max() < 1
    with pytest.raises(pnl.UnpricedTradeError, match="spike"):
        pnl.prepare_trade(all_spike, _entry(days[1:]))
    alternate = _market(
        _cash(days, eod=[100, np.nan, 103, 100, 100, 100, 100, 100]), early={days[3]}
    )
    trade = pnl.prepare_trade(alternate, _entry(days, due=1))
    assert trade.exit == days[4]
    assert not trade.forced


def test_soma_fee_only_at_publication_and_effective_overnight():
    days = tuple(pd.DatetimeIndex(["2019-06-13", "2019-06-14", "2019-06-17"]).date)
    rates = _rates(["2019-06-14", "2019-06-17"])
    market = _market(_cash(days), rates=rates)
    operations = pd.DataFrame(
        {
            "operation_date": pd.DatetimeIndex([days[1], days[1], days[2]], tz="UTC"),
            "cusip": "T",
            "wavg_fee_bp": [25.0, 90.0, 150.0],
            "available_at": [
                ny_clock([days[1]], 12, 20)[0],
                ny_clock([days[1]], 13, 15)[0],
                ny_clock([days[2]], 17)[0],
            ],
        }
    )
    b = financing.soma_charges(operations, market.financing.nights, cutoff_hour=13)[5]
    c = financing.soma_charges(
        operations, market.financing.nights, cutoff_hour=15, cutoff_minute=30
    )[5]
    assert b.loc[days[1], "T"] == pytest.approx(20 * 3 / 3_600_000)
    assert c.loc[days[1], "T"] == pytest.approx(85 * 3 / 3_600_000)
    assert days[2] not in c.index
    plan = cards.plan_entries(market, [_entry(days, side=-1)])
    gc = cards.simulate(market, plan)
    fees = cards.simulate(market, plan, pnl.Carry(soma=b))
    state = market.cash_marks["T"].loc[days[0]]
    expected = 20 * 3 / 3_600_000 * state["dirty_px"] / state["dv01_usd_per_100"]
    assert (gc.daily["net_bp"] - fees.daily["net_bp"]).tolist() == pytest.approx([0, expected, 0])
    assert fees.fills[0].charged_shorts == 1


def test_sample_boundaries_guard_before_data_read():
    with pytest.raises(HoldoutSealedError):
        marks.read_futures_marks(sample="holdout")
    with pytest.raises(HoldoutSealedError):
        read_cash_prices(sample="holdout")
    with pytest.raises(ValueError, match="outside development"):
        read_cash_prices(end="2021-01-01", sample="development")
    with pytest.raises(ValueError, match="outside validation"):
        resolve_range("validation", start="2020-12-31")


def test_cash_bracket_uses_own_order_sizes_and_matches_eod_duration():
    days = tuple(pd.bdate_range("2019-06-13", periods=4).date)
    quotes = pd.concat(
        [
            _cash(days),
            _cash(days, maturity="2022-05-28").assign(cusip="LOW"),
            _cash(days, maturity="2026-05-28").assign(cusip="HIGH"),
        ],
        ignore_index=True,
    )
    market = _market(quotes)
    entry = pnl.Entry(
        cusip="T",
        entry_day=days[0],
        due=days[-1],
        root="ZF",
        style="cash_bracket",
        fair=pnl.FairHedge(nearest="LOW", shorter="LOW", longer="HIGH"),
    )
    trade = pnl.prepare_trade(market, entry)
    assert [leg.name for leg in trade.cash_legs] == ["LOW", "HIGH"]
    durations = {
        name: table.loc[days[0], "mod_duration"] for name, table in market.cash_marks.items()
    }
    assert sum(leg.share for leg in trade.cash_legs) == pytest.approx(1)
    assert sum(leg.share * durations[leg.name] for leg in trade.cash_legs) == pytest.approx(
        durations["T"]
    )
    charges = pnl.trade_costs(market, trade, pnl.trade_sessions(market, trade))
    expected = 0.16 + sum(leg.share * (0.1 + 0.06 * leg.share) for leg in trade.cash_legs)
    assert charges.order.tolist() == pytest.approx([expected, 0, 0, expected])
    assert charges.survey is not None
    expected_survey = [
        market.cash_marks["T"].loc[day, "half_spread_bp"]
        + sum(
            leg.share * market.cash_marks[leg.name].loc[day, "half_spread_bp"]
            for leg in trade.cash_legs
        )
        for day in (days[0], days[-1])
    ]
    assert charges.survey.tolist() == pytest.approx([expected_survey[0], 0, 0, expected_survey[1]])


def test_window_end_and_shortened_session_orders_conserve():
    early = (date(2020, 12, 24), date(2020, 12, 31))
    christmas = date(2020, 12, 25)
    dates = pd.bdate_range("2020-12-21", "2020-12-31").difference(pd.DatetimeIndex([christmas]))
    days = tuple(dates.date)
    prices = pd.concat([_cash(days), _cash(days).assign(cusip="U")], ignore_index=True)
    market = _market(prices, holidays={christmas}, early=early)
    panel = pd.concat(
        [
            pd.DataFrame({"date": days, "cusip": "T", "root": "ZF", "s": 3.0}),
            pd.DataFrame({"date": days[-3:], "cusip": "U", "root": "ZF", "s": 2.5}),
        ],
        ignore_index=True,
    )
    variant = cards.Variant(candidate_id="synthetic", hold=2, style="unhedged")
    sim = cards.simulate(market, cards.plan_variant(market, panel, variant))
    assert sim.trades["entry"].tolist() == [date(2020, 12, 21), date(2020, 12, 28)]
    assert sim.trades["exit"].tolist() == [date(2020, 12, 23), date(2020, 12, 30)]
    assert sim.daily.loc[early[-1], "net_bp"] == 0
    assert sim.daily["net_bp"].sum() == pytest.approx(sim.trades["net_bp"].sum(), abs=1e-9)
    assert sim.plan.skipped["no in-window scheduled exit"] > 0


def test_cf_hedge_pnl_and_delayed_fill_use_the_same_cash_face_ratio():
    days = tuple(pd.bdate_range("2019-06-13", periods=4).date)
    px = pd.Series([100.0, 99.0, 101.0, 100.0], index=pd.Index(days))
    dated = pd.DataFrame({"mark_px": px, "prev_px": px.shift(), "roll_out": False})
    market = _market(_cash(days, eod=[100, 100.03, 100.07, 100.01]), futures={"ZFM9": dated})
    entry = replace(
        _entry(days, due=2),
        style="future_cf",
        basis_hedge=pnl.BasisHedge(symbol="ZFM9", conversion_factor=0.8, dv01_bp=4.5),
    )
    orders = cards.plan_entries(market, [entry])
    for plan in (orders, cards.delayed_plan(market, orders)):
        sim = cards.simulate(market, plan)
        fill = sim.fills[0]
        day0, day1 = fill.trade.entry.entry_day, fill.trade.exit
        dv01 = market.cash_marks["T"].loc[day0, "dv01_usd_per_100"]
        assert fill.daily["hedge_bp"].sum() == pytest.approx(-0.8 * (px[day1] - px[day0]) / dv01)
        assert fill.daily["roll_bp"].sum() == 0
        share = 0.8 * 4.5 / (100 * dv01)
        assert fill.daily["order_bp"].iloc[0] == pytest.approx(0.16 + (0.1 + 0.06 * share) * share)
