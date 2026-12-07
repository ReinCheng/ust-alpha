from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.risk.dv01 import (
    futures_dv01_bp,
    futures_dv01_bp_series,
    futures_yield_change_bp,
    quote_relative_duration,
)


def _flat_curve(yields_pct: pd.Series) -> pd.DataFrame:
    return (
        pd.DataFrame(
            {f"SVENPY{year:02d}": yields_pct for year in range(1, 31)}, index=yields_pct.index
        )
        .rename_axis("date")
        .reset_index()
    )


@pytest.mark.parametrize(
    ("root", "par_pct", "expected"),
    [
        ("ZT", 3.5, 1.7411585235442073),
        ("ZF", 3.5, 4.1833298462145905),
        ("ZN", 3.5, 6.653004827255278),
        ("TN", 3.5, 9.63261557725813),
        ("ZB", 3.5, 15.354867114617905),
        ("UB", 3.5, 24.42600933293233),
        ("ZT", 7.0, 1.8030037348381234),
        ("ZF", 7.0, 4.07854986539672),
        ("ZN", 7.0, 5.689742570638387),
        ("TN", 7.0, 6.614111737691872),
        ("ZB", 7.0, 10.391466361253455),
        ("UB", 7.0, 10.956049770840012),
        ("UB", 6.0, 12.864882003504098),
    ],
)
def test_portfolio_hedging_reference(root: str, par_pct: float, expected: float) -> None:
    # bond_risk(...).modified_duration_yrs / futures_ctd.cme_conversion_factor(...),
    # with one-month CF rounding for ZT/ZF and three-month rounding for the others.
    curve = _flat_curve(pd.Series(par_pct, index=pd.date_range("2020-01-03", periods=1, tz="UTC")))
    actual = futures_dv01_bp(root, date(2020, 1, 6), curve=curve)
    assert actual == pytest.approx(expected, rel=1e-13)


def test_strict_lag_holiday_and_scalar_vector_agreement() -> None:
    dates = pd.date_range("2022-02-04", periods=5, tz="UTC")
    curve = _flat_curve(pd.Series([3.5, np.nan, np.nan, 7.0, 4.0], index=dates))
    sessions = [dates[4], dates[3], dates[4]]
    actual = futures_dv01_bp_series("UB", sessions, curve=curve)
    np.testing.assert_allclose(actual, [10.956049770840012, 24.42600933293233, 10.956049770840012])
    assert actual.iloc[0] == futures_dv01_bp("UB", "2022-02-08", curve=curve)
    assert actual.index.tolist() == sessions
    with pytest.raises(ValueError, match="No prior GSW"):
        futures_dv01_bp("ZN", dates[0], curve=curve)
    with pytest.raises(ValueError, match="Unsupported Treasury futures root"):
        futures_dv01_bp("TY", dates[3], curve=curve)


def test_interpolates_lagged_par_yield_at_fractional_maturity() -> None:
    day = pd.Timestamp("2022-03-01", tz="UTC")
    curve = pd.DataFrame({"date": [day], "SVENPY01": [2.0], "SVENPY02": [4.0]})
    # Short ZT term = 1.75y, so 0.25 * 2% + 0.75 * 4% = 3.50%.
    assert futures_dv01_bp("ZT", "2022-03-02", curve=curve) == pytest.approx(1.7411585235442073)


def test_scalar_and_vector_dv01_are_causal() -> None:
    dates = pd.date_range("2020-01-01", periods=22, freq="B", tz="UTC", name="date")
    raw = _flat_curve(pd.Series(np.linspace(0.25, 5.5, len(dates)), index=dates)).set_index("date")
    presample = raw.iloc[:1].rename(index={dates[0]: dates[0] - pd.Timedelta(days=1)})

    def vectorized(frame: pd.DataFrame) -> pd.Series:
        curve = pd.concat([presample, frame]).reset_index()
        return futures_dv01_bp_series("UB", pd.DatetimeIndex(frame.index), curve=curve)

    def scalar(frame: pd.DataFrame) -> pd.Series:
        curve = pd.concat([presample, frame]).reset_index()
        return pd.Series(
            [futures_dv01_bp("UB", day, curve=curve) for day in frame.index], index=frame.index
        )

    assert_causal(vectorized, raw)
    assert_causal(scalar, raw, cut_points=3)


def test_yield_change_units_and_sign() -> None:
    np.testing.assert_allclose(
        futures_yield_change_bp([125, 98, np.nan], [125.5, 97.9, 100], 10), [-5, 1, np.nan]
    )
    duration = quote_relative_duration([125, 98, np.nan], 10)
    np.testing.assert_allclose(duration, [8.0, 1000 / 98, np.nan])
    assert -(125.5 / 125 - 1) * 10_000 / duration[0] == pytest.approx(-5)
