"""Synthetic known answers for the three fixed L0 screens."""

from collections.abc import Callable
from math import sqrt

import numpy as np
import pandas as pd
import pytest
from numpy.typing import NDArray
from screen import (
    DURATION,
    NY,
    Hold,
    _adjusted_close,
    _estimate,
    _score_hold,
    cta_1,
    cvx_1,
    daily_marks,
    rpv_1,
)

from ustalpha.eval.lookahead import assert_causal

DURATION_ZN = DURATION["ZN"]
ROUND_TRIP_BP = 0.05


def _marks(prices: NDArray[np.float64]) -> pd.DataFrame:
    sessions = pd.date_range("2014-01-02 15:00", periods=len(prices), freq="B", tz=NY)
    return pd.DataFrame(
        {"close": prices, "segment": 1}, index=sessions.tz_convert("UTC").rename("mark_ts")
    )


def _cta_prices() -> NDArray[np.float64]:
    prices = np.full(270, 100.0)
    prices[252] = 101
    prices[254:256] = [99, 98]
    prices[265] = 102
    return prices


def _cvx_prices() -> NDArray[np.float64]:
    prices = np.full(320, 100.0)
    prices[[262, 263, 265, 267]] = [104, 105, 102, 103]
    prices[[272, 273, 283, 284, 286]] = [99, 98, 97, 96, 96]
    return prices


def _rpv_prices() -> NDArray[np.float64]:
    prices = np.full(350, 100.0)
    prices[300:305] = 98
    prices[305:315] = 97
    prices[315:] = 96
    return prices


def test_mark_window_missing_session_and_roll_skip() -> None:
    """Use the completed bar in both DST regimes and skip only unobservable holds."""
    rows = [
        ("2018-03-09", "19:59", 1, "ZNH8", 100),
        ("2018-03-09", "20:00", 1, "ZNH8", 900),
        ("2018-03-12", "18:58", 1, "ZNH8", 101),
        ("2018-03-12", "18:59", 2, "ZNM8", 901),
        ("2018-03-13", "17:59", 1, "ZNH8", 902),
        ("2018-03-14", "18:59", 1, "ZNH8", 102),
        ("2018-03-15", "18:59", 1, "ZNM8", 120),
        ("2018-03-16", "18:59", 1, "ZNM8", 121),
    ]
    bars = pd.DataFrame(rows, columns=["session_date", "clock", "instrument_id", "symbol", "close"])
    bars = bars.assign(ts=pd.to_datetime(bars["session_date"] + " " + bars["clock"], utc=True))
    rolls = pd.DataFrame(
        {
            "session_date": sorted(bars["session_date"].unique()),
            "front_id": 1,
            "front_symbol": ["ZNH8", "ZNH8", "ZNH8", "ZNH8", "ZNM8", "ZNM8"],
        }
    )
    calendar = daily_marks(bars, rolls)
    assert pd.DatetimeIndex(calendar.index).hour.tolist() == [20, 19, 19, 19, 19, 19]
    assert pd.isna(calendar["close"].iloc[2])
    marks = calendar.dropna(subset=["close"])
    assert marks["close"].tolist() == [100, 101, 102, 120, 121]
    assert marks["bar_end_ts"].iloc[1] == pd.Timestamp("2018-03-12 18:59", tz="UTC")
    assert _adjusted_close(marks).tolist() == [100, 101, 102, 102, 103]

    positions = pd.Series(1.0, index=marks.index)
    ledger = _score_hold(marks, positions, Hold(end=1), DURATION_ZN, ROUND_TRIP_BP)
    assert ledger["status"].tolist() == ["scored", "scored", "roll", "scored", "right_edge"]
    assert ledger["exit_ts"].iloc[1] == marks.index[2]
    assert ledger["gross_bp"].iloc[1] == pytest.approx((1 / 101) * 10_000 / DURATION_ZN)
    assert pd.isna(ledger["net_bp"].iloc[2])
    delayed = _score_hold(marks, positions, Hold(start=1, end=2), DURATION_ZN, ROUND_TRIP_BP)
    assert delayed["gross_bp"].iloc[2] == pytest.approx((1 / 120) * 10_000 / DURATION_ZN)


def test_cta_flip_from_flat_and_later_reversal() -> None:
    """Confirm the zero state, short flip, and opposite-side +2 through +10 leg."""
    marks = _marks(_cta_prices())
    ledger = cta_1(marks, DURATION_ZN, ROUND_TRIP_BP)
    h1 = ledger.loc[ledger["variant"].eq("H1")]
    assert h1.index.tolist() == [marks.index[254], marks.index[265]]
    assert h1["position"].tolist() == [-1, 1]
    expected_bp = (1 / 99) * 10_000 / DURATION_ZN
    assert h1["gross_bp"].iloc[0] == pytest.approx(expected_bp)
    assert h1["net_bp"].iloc[0] == pytest.approx(expected_bp - ROUND_TRIP_BP)

    reversal = ledger.loc[ledger["variant"].eq("S1")].iloc[0]
    assert reversal["position"] == 1
    assert reversal["entry_ts"] == marks.index[255]
    assert reversal["exit_ts"] == marks.index[264]
    assert reversal["gross_bp"] == pytest.approx((2 / 98) * 10_000 / DURATION_ZN)


def test_cvx_strict_records_and_first_in_ten() -> None:
    """Confirm both directions, raw-record suppression, and each declared hold."""
    marks = _marks(_cvx_prices())
    ledger = cvx_1(marks, DURATION_ZN, ROUND_TRIP_BP)
    h1 = ledger.loc[ledger["variant"].eq("H1")]
    assert h1.index.tolist() == [marks.index[262], marks.index[283]]
    assert h1["position"].tolist() == [1, -1]
    assert h1["gross_bp"].tolist() == pytest.approx(
        np.array([-2 / 104, 1 / 97]) * 10_000 / DURATION_ZN
    )
    high = ledger.loc[marks.index[262]].set_index("variant")
    assert high.loc["S1", "exit_ts"] == marks.index[263]
    assert high.loc["S2", "exit_ts"] == marks.index[267]
    assert high.loc["S2", "net_bp"] == pytest.approx(
        (-1 / 104) * 10_000 / DURATION_ZN - ROUND_TRIP_BP
    )


def test_rpv_crossing_and_delayed_short() -> None:
    """A flat history followed by a price jump triggers one five-session short."""
    marks = _marks(_rpv_prices())
    ledger = rpv_1(marks, DURATION_ZN, ROUND_TRIP_BP)
    assert ledger.index.tolist() == [marks.index[300]] * 2
    assert ledger["position"].tolist() == [-1, -1]
    assert ledger["entry_ts"].tolist() == [marks.index[300], marks.index[305]]
    assert ledger["exit_ts"].tolist() == [marks.index[305], marks.index[315]]
    assert ledger["gross_bp"].tolist() == pytest.approx(
        np.array([1 / 98, 1 / 97]) * 10_000 / DURATION_ZN
    )


def test_roll_gap_does_not_create_an_event() -> None:
    """A new front at a different price can leave all same-contract prices flat."""
    marks = _marks(np.r_[np.full(300, 100.0), np.full(30, 120.0)])
    marks.loc[marks.index[300] :, "segment"] = 2
    for screen in (cta_1, cvx_1, rpv_1):
        assert screen(marks, DURATION_ZN, ROUND_TRIP_BP).empty


def test_screens_require_marked_input() -> None:
    """Reject an empty mark frame and unsorted marks before calculating features."""
    marks = _marks(_cta_prices())
    for screen in (cta_1, cvx_1, rpv_1):
        with pytest.raises(ValueError, match="available daily marks must contain rows"):
            screen(marks.iloc[:0], DURATION_ZN, ROUND_TRIP_BP)
        with pytest.raises(ValueError, match="unique and increasing UTC timestamps"):
            screen(marks.iloc[::-1], DURATION_ZN, ROUND_TRIP_BP)


def test_hac_lags_use_sessions_and_n_eff_uses_events() -> None:
    """The lag-one residual cross-product is 8 with a non-event session in the middle."""
    fit = _estimate(pd.Series([5.0, 5.0, np.nan, 1.0, 1.0]), lag=1)
    assert fit.n == 4
    assert fit.mean_bp == 3.0
    assert fit.se_bp == pytest.approx(sqrt(2.0))
    assert fit.t == pytest.approx(3 / sqrt(2.0))
    assert fit.n_eff == pytest.approx(8 / 3)


@pytest.mark.parametrize(
    ("screen", "prices"),
    [(cta_1, _cta_prices()), (cvx_1, _cvx_prices()), (rpv_1, _rpv_prices())],
    ids=["CTA-1", "CVX-1", "RPV-1"],
)
def test_causal_after_each_entry(
    screen: Callable[[pd.DataFrame, float, float], pd.DataFrame], prices: NDArray[np.float64]
) -> None:
    """Truncating or corrupting future prices leaves every already-known position intact."""
    marks = _marks(prices)
    closes = marks[["close"]]

    def positions(data: pd.DataFrame) -> pd.DataFrame:
        ledger = screen(
            marks.loc[data.index].assign(close=data["close"]), DURATION_ZN, ROUND_TRIP_BP
        )
        return ledger[["variant", "position"]].sort_index(kind="stable")

    baseline = positions(closes)
    assert not baseline.empty
    assert_causal(positions, closes)
    rng = np.random.default_rng(20261206)
    entries = screen(marks, DURATION_ZN, ROUND_TRIP_BP)["entry_ts"].dropna()
    cuts = baseline.index.unique().union(pd.DatetimeIndex(entries))
    for cutoff in cuts:
        future = closes.index > cutoff
        corrupted = closes.copy()
        corrupted.loc[future, "close"] = rng.uniform(60.0, 170.0, future.sum())
        before = baseline.loc[baseline.index <= cutoff]
        after = positions(corrupted)
        pd.testing.assert_frame_equal(before, after.loc[after.index <= cutoff])
        pd.testing.assert_frame_equal(before, positions(closes.loc[~future]))
