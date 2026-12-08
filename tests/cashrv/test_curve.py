from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv.curve import fit_nss, residual_surprise, survey_universe
from ustalpha.cashrv.windows import ny_clock
from ustalpha.eval.lookahead import assert_causal


def test_nss_recovers_zero_mean_residual_pairs():
    maturity = np.repeat([1.6, 2.25, 3, 4, 5, 7, 10, 15, 20, 29.5], 2)
    a, b = maturity / 2, maturity / 8
    slope, slow = (1 - np.exp(-a)) / a, (1 - np.exp(-b)) / b
    true_pct = 4.2 - 1.2 * slope + 0.8 * (slope - np.exp(-a)) - 1.3 * (slow - np.exp(-b))
    error_bp = np.tile([1.7, -1.7], len(maturity) // 2)
    nss, residual = fit_nss(maturity, true_pct + error_bp / 100)
    assert (nss.tau1, nss.tau2) == (2, 8)
    np.testing.assert_allclose(nss.yield_pct(maturity), true_pct, atol=1e-12)
    np.testing.assert_allclose(residual, error_bp, atol=1e-10)


def _surveys(days):
    return pd.DataFrame(
        {
            "date": pd.DatetimeIndex(days),
            "cusip": "OFF",
            "security_type": "note",
            "type_raw": "MARKET BASED NOTE",
            "coupon_pct": 3.0,
            "maturity": pd.Timestamp("2025-01-31"),
            "buy_px": 99.0,
            "buy_sell_available_at": ny_clock(days, 13),
            "eod_px": 100.0,
            "eod_available_at": ny_clock(days, 16),
        }
    )


def _auctions():
    return pd.DataFrame(
        {
            "cusip": ["ON"],
            "auction_date": [pd.Timestamp("2017-12-29")],
            "results_at_utc": [pd.Timestamp("2017-12-29 18:02", tz="UTC")],
            "term_years": [5.0],
            "reopening": [False],
            "cash_management_bill": [False],
            "security_type": ["note"],
        }
    )


def test_1300_signal_has_no_same_day_eod_price_dependency():
    day = date(2019, 6, 13)
    prices = _surveys([day])
    base = survey_universe(prices, _auctions(), sample="development")
    revised = prices.assign(eod_px=np.nan, eod_available_at=pd.NaT)
    pd.testing.assert_frame_equal(base, survey_universe(revised, _auctions(), sample="development"))
    assert base["decision_at"].iloc[0] == pd.Timestamp("2019-06-13 17:00", tz="UTC")
    assert "eod_px" not in base


def test_survey_yield_is_causal():
    days = pd.bdate_range("2019-06-03", periods=15).date
    prices = _surveys(days).set_index("buy_sell_available_at", drop=False)

    def score(frame):
        universe = survey_universe(frame, _auctions(), sample="development")
        return universe.set_index("decision_at")["yield_pct"]

    assert_causal(score, prices)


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
    perturbed = residual.assign(residual_bp=values + 10_000 * (np.arange(len(values)) == 65))
    assert residual_surprise(perturbed, days).iloc[65] - s.iloc[65] == pytest.approx(
        10_000 / np.nanstd(window, ddof=1)
    )


def test_surprise_passes_truncation_and_future_corruption():
    days = pd.bdate_range("2019-01-02", periods=100).date
    residual = pd.DataFrame({"residual_bp": np.sin(np.arange(len(days)))}, index=ny_clock(days, 13))

    def score(frame):
        labels = frame.index.tz_convert("America/New_York").date
        return residual_surprise(frame.assign(date=labels, cusip="TEST"), labels)

    assert_causal(score, residual)
