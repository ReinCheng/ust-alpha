from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import cards, financing, marks, pnl
from ustalpha.cashrv.curve import (
    NSS,
    TAU_GRID,
    _cashflows,
    calibrate_survey_taus,
    cash_risk,
    fit_nss,
    fit_surveys,
    residual_surprise,
    stale_flags,
    survey_universe,
)
from ustalpha.cashrv.windows import development_holidays, market_closures, ny_clock, settle_days
from ustalpha.data import cash
from ustalpha.eval.lookahead import assert_causal


def _auctions(names, auction, issue):
    return pd.DataFrame(
        {
            "cusip": names,
            "auction_date": pd.DatetimeIndex(auction),
            "announcement_date": pd.DatetimeIndex(auction) - pd.Timedelta(days=4),
            "issue_date": pd.DatetimeIndex(issue),
            "term_years": 5.0,
            "reopening": False,
            "cash_management_bill": False,
            "security_type": "note",
        }
    )


def _prices(days, names, maturity):
    keys = pd.MultiIndex.from_product([days, names], names=["date", "cusip"])
    panel = keys.to_frame(index=False).assign(
        date=lambda x: pd.to_datetime(x["date"]),
        maturity=np.tile(pd.DatetimeIndex(maturity), len(days)),
        security_type="note",
        type_raw="MARKET BASED NOTE",
        coupon_pct=3.0,
        call_date=pd.NaT,
        buy_sell_available_at=ny_clock(keys.get_level_values("date"), 13),
        eod_available_at=ny_clock(keys.get_level_values("date"), 16),
    )
    settle = pd.Series(settle_days(pd.DatetimeIndex(panel["date"]).date, ()), index=panel.index)
    price = cash.price_from_yield(
        np.full(len(panel), 3.0), panel["coupon_pct"], panel["maturity"], settle
    )
    return panel.assign(buy_px=price, sell_px=price - 0.01, eod_px=price)


def _flat_moves(days):
    return (
        pd.MultiIndex.from_product(
            [days, ("ZT", "ZF", "ZN", "TN", "ZB", "UB")], names=["date", "root"]
        )
        .to_frame(index=False)
        .assign(future_move_bp=0.0)
    )


def _known_dirty_prices():
    maturities = pd.date_range("2020-09-28", "2048-12-28", periods=18).normalize()
    settle = pd.Series(pd.Timestamp("2019-04-17"), index=np.arange(len(maturities)))
    coupon = pd.Series(np.linspace(1.2, 5.4, len(maturities)))
    maturity = pd.Series(maturities)
    times, flows = _cashflows(maturity, settle, coupon)
    true = NSS(tau1=2, tau2=8, beta_pct=np.asarray([4.2, -1.2, 0.8, -1.3]))
    dirty = true.prices(times, flows)
    accrued = (
        cash_risk(pd.Series(100.0, index=coupon.index), coupon, maturity, settle)["dirty_px"] - 100
    )
    risk = cash_risk(pd.Series(dirty) - accrued, coupon, maturity, settle)
    observations = risk.assign(
        maturity=maturity,
        settle=settle,
        coupon_pct=coupon,
        maturity_years=(maturity - settle).dt.days / 365.25,
        root=np.repeat(["ZF", "TN", "UB"], 6),
    )
    return true, observations


@pytest.mark.parametrize("fixed_taus", [None, (2, 8)], ids=["free", "fixed"])
def test_dirty_price_nss_recovers_known_discount_curve(fixed_taus):
    true, observations = _known_dirty_prices()
    estimate, residual = fit_nss(observations, fixed_taus=fixed_taus)
    assert (estimate.tau1, estimate.tau2) == (2, 8)
    np.testing.assert_allclose(estimate.beta_pct, true.beta_pct, atol=1e-10)
    np.testing.assert_allclose(residual, 0, atol=1e-9)


def test_calibration_sums_equal_bucket_price_losses_only_in_development():
    _, observations = _known_dirty_prices()
    days = (date(2019, 4, 16), date(2019, 4, 17))
    second = observations.assign(dirty_px=observations["dirty_px"] + 0.001)
    survey = pd.concat(
        [observations.assign(date=days[0]), second.assign(date=days[1])], ignore_index=True
    ).assign(stale=False)
    calibrated = calibrate_survey_taus(survey, sample="development")
    assert calibrated.taus == (2, 8)
    assert calibrated.daily_sse.shape == (2, len(TAU_GRID))
    assert calibrated.daily_weight.tolist() == [3, 3]
    pair = (1.0, 8.0)
    fit, residual_bp = fit_nss(second, fixed_taus=pair)
    assert (fit.tau1, fit.tau2) == pair
    price_error = residual_bp * second["dv01_usd_per_100"]
    inverse = second["mod_duration"] ** -2
    weights = inverse / inverse.groupby(second["root"]).transform("sum")
    assert calibrated.daily_sse[1, TAU_GRID.index(pair)] == pytest.approx(
        (weights * price_error**2).sum()
    )
    with pytest.raises(ValueError, match="only be calibrated on development"):
        calibrate_survey_taus(survey, sample="validation")
    with pytest.raises(ValueError, match="Fixed NSS taus"):
        fit_nss(second, fixed_taus=(3.0, 5.0))


def test_otr_first_offrun_and_when_issued_through_auction_to_issue_gap():
    names = ("SEASONED", "OLD", "LIVE", "WI", "CALLABLE")
    days = tuple(pd.bdate_range("2019-06-10", "2019-06-17").date)
    panel = _prices(days, names, ["2024-01-31"] * len(names))
    panel.loc[panel["cusip"].eq("CALLABLE"), "call_date"] = pd.Timestamp("2023-03-20")
    auctions = _auctions(
        names[:4],
        ("2019-02-25", "2019-03-25", "2019-04-25", "2019-06-11"),
        ("2019-02-28", "2019-03-29", "2019-04-30", "2019-06-14"),
    )
    reopened = _auctions(["LIVE"], ["2019-06-12"], ["2019-06-13"]).assign(reopening=True)
    eligible = survey_universe(
        panel, pd.concat([auctions, reopened]), _flat_moves(days), (), sample="development"
    )
    assert set(eligible.loc[eligible["date"].eq(days[2]), "cusip"]) == {"SEASONED"}
    assert set(eligible.loc[eligible["date"].eq(days[-1]), "cusip"]) == {"OLD", "SEASONED"}


def test_stale_quote_threshold_uses_immediately_previous_survey_day():
    dates = (date(2019, 6, 5), date(2019, 6, 6), date(2019, 6, 7), date(2019, 6, 10))
    quote = pd.DataFrame({"date": dates, "cusip": "T", "buy_px": [101, 101, 101, 100]})
    moves = pd.DataFrame({"date": dates, "root": "ZF", "future_move_bp": [3, 1.99, 2, 3]})
    rows = quote.assign(root="ZF", previous_day=[None, *dates[:-1]])
    out = stale_flags(rows, quote, moves)
    assert out["observed"].tolist() == [False, True, True, True]
    assert out["stale"].tolist() == [False, False, True, False]


def test_surprise_requires_40_of_previous_60_survey_sessions():
    days = pd.bdate_range("2019-01-02", periods=75).date
    values = np.arange(len(days), dtype=float)
    values[8] = np.nan
    residual = pd.DataFrame({"date": days, "cusip": "TEST", "residual_bp": values})
    s = residual_surprise(residual, days)
    assert np.isnan(s.iloc[39])
    assert np.isnan(s.iloc[40])
    assert np.isfinite(s.iloc[41])
    window = values[5:65]
    assert s.iloc[65] == pytest.approx(
        (values[65] - np.nanmean(window)) / np.nanstd(window, ddof=1)
    )


def test_surprise_passes_generic_future_corruption_and_truncation():
    days = pd.bdate_range("2019-01-02", periods=100).date
    residual = pd.DataFrame({"residual_bp": np.sin(np.arange(len(days)))}, index=ny_clock(days, 13))

    def score(frame):
        labels = frame.index.tz_convert("America/New_York").date
        return residual_surprise(frame.assign(date=labels, cusip="TEST"), labels)

    assert_causal(score, residual)


@pytest.mark.parametrize("fixed_taus", [None, (2, 8)], ids=["free", "fixed"])
def test_c0_every_post_decision_input_leaves_universe_curve_residual_s_and_entries_identical(
    fixed_taus,
):
    dates = tuple(pd.bdate_range("2019-01-02", periods=51).date)
    day = dates[45]
    cut = ny_clock([day], 13)[0]
    bonds = [f"B{i:02d}" for i in range(12)]
    panel = _prices(
        dates, bonds, pd.date_range("2020-10-31", "2048-11-30", periods=len(bonds)).normalize()
    )
    rng = np.random.default_rng(42)
    panel["buy_px"] += rng.normal(0, 0.015, size=len(panel))
    panel.loc[panel["date"].eq(pd.Timestamp(day)) & panel["cusip"].eq("B01"), "buy_px"] -= 0.5
    auctions = _auctions(["X", "Y"], ["2018-02-27", "2019-03-11"], ["2018-02-28", "2019-03-15"])
    morning = pd.DataFrame(
        {
            "mark_at": ny_clock(dates, 11, 30),
            "mark_px": 100.0,
            "prev_px": 100.0,
            "dv01_bp": 4.0,
        },
        index=pd.Index(dates),
    )
    afternoon = morning.assign(mark_at=ny_clock(dates, 15, 30))
    rates = pd.DataFrame(
        {
            "date": pd.DatetimeIndex(dates, tz="UTC"),
            "rate_type": "SOFR",
            "rate_pct": 2.0,
            "available_at": ny_clock(dates, 17),
        }
    )
    soma = pd.DataFrame(
        {
            "operation_date": pd.DatetimeIndex(dates),
            "cusip": "B01",
            "wavg_fee_bp": 6.0,
            "available_at": ny_clock(dates, 14),
        }
    )

    def snapshot(prices, issues, am, pm, *, gc, lending):
        market = pnl.prepare_market(
            prices, {"ZF": pm}, gc, pnl.OrderCosts(models={}), (), early=(), sample="development"
        )
        financing.soma_charges(lending, market.financing.nights, cutoff_hour=15, cutoff_minute=30)
        changes = marks.morning_moves({"ZF": am}, dates)
        universe = survey_universe(prices, issues, changes, (), sample="development")
        fits = fit_surveys(universe, dates, sample="development", fixed_taus=fixed_taus)
        rows = fits.panel.loc[fits.panel["date"].eq(day)]
        entries = tuple(
            cards.entry_instructions(rows, day, dates[-1], v)
            for v in (cards.B18B[0], replace(cards.B18C[0], capped=True))
        )
        return universe.loc[universe["date"].eq(day)], fits.fits[day], rows, entries

    base = snapshot(panel, auctions, morning, afternoon, gc=rates, lending=soma)
    assert any(entry.cusip == "B01" for entry in base[-1][0])
    changed = panel.copy()
    future_buy = changed["buy_sell_available_at"].gt(cut)
    changed.loc[future_buy, ["buy_px", "sell_px", "coupon_pct"]] *= 1.8
    changed.loc[future_buy, "maturity"] += pd.Timedelta(days=93)
    changed.loc[future_buy & changed["cusip"].eq("B03"), "call_date"] = pd.Timestamp("2023-05-31")
    changed.loc[future_buy, "buy_sell_available_at"] += pd.Timedelta(minutes=15)
    future_eod = changed["eod_available_at"].gt(cut)
    changed.loc[future_eod, "eod_px"] *= 0.5
    changed.loc[future_eod, "eod_available_at"] += pd.Timedelta(minutes=45)
    late = auctions["auction_date"].gt(pd.Timestamp(day))
    corrupted_auctions = auctions.assign(
        cusip=auctions["cusip"].where(~late, "B01"),
        term_years=auctions["term_years"].where(~late, 7.0),
    )

    def corrupt_marks(frame):
        late_mark = frame["mark_at"].gt(cut)
        return frame.assign(
            mark_px=frame["mark_px"].where(~late_mark, 105.0),
            prev_px=frame["prev_px"].where(~late_mark, 95.0),
        )

    shock = snapshot(
        changed,
        corrupted_auctions,
        corrupt_marks(morning),
        corrupt_marks(afternoon),
        gc=rates.assign(rate_pct=rates["rate_pct"].where(rates["available_at"].le(cut), 12.0)),
        lending=soma.assign(
            wavg_fee_bp=soma["wavg_fee_bp"].where(soma["available_at"].le(cut), 200.0)
        ),
    )
    pd.testing.assert_frame_equal(base[0], shock[0], check_exact=True)
    assert (base[1].tau1, base[1].tau2) == (shock[1].tau1, shock[1].tau2)
    assert base[1].beta_pct.tobytes() == shock[1].beta_pct.tobytes()
    pd.testing.assert_frame_equal(base[2], shock[2], check_exact=True)
    for column in ("residual_bp", "s"):
        assert base[2][column].to_numpy().tobytes() == shock[2][column].to_numpy().tobytes()
    assert base[3] == shock[3]


def test_market_closures_cover_thanksgiving_in_every_window():
    """A futures roll on Thanksgiving (no 15:30 mark) must find the closure in any sample."""
    assert market_closures("development") == development_holidays()
    assert date(2021, 11, 25) in market_closures("validation")
    assert date(2023, 11, 23) in market_closures("recent")
    assert date(2021, 11, 24) not in market_closures("validation")
