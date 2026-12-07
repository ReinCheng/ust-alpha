from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.risk.dv01 import futures_dv01_bp
from ustalpha.risk.pca import (
    daily_yield_changes_bp,
    factor_returns,
    hedge_weights,
    position_exposures,
    rolling_pca,
)

_ROOTS = ["ZT", "ZF", "ZN"]
_NY = ZoneInfo("America/New_York")


def _marks(days: int) -> pd.DatetimeIndex:
    return pd.date_range("2020-02-17 15:00", periods=days, freq="B", tz=_NY).tz_convert("UTC")


def _curve() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": [pd.Timestamp("2020-02-14", tz="UTC")],
            **{f"SVENPY{year:02d}": [3.5] for year in range(1, 11)},
        }
    )


def _tape(prices: pd.DataFrame) -> pd.DataFrame:
    return pd.concat(
        [
            prices[[root]]
            .rename(columns={root: "close_px"})
            .assign(root=root, contract=f"{root}M0", is_front=True)
            for root in prices.columns
        ]
    ).sort_index()


def test_same_contract_step_through_roll_and_clock_change() -> None:
    times = pd.DatetimeIndex(["2020-03-06 20:00", "2020-03-09 19:00", "2020-03-10 19:00"], tz="UTC")
    base = _tape(
        pd.DataFrame({"ZT": [101.0, 110.1, 110.3], "ZF": [120.0, 120.2, 120.3]}, index=times)
    )
    base.loc[(base.index >= times[1]) & base["root"].eq("ZT"), "contract"] = "ZTU0"
    incoming = pd.DataFrame(
        {"root": ["ZT"], "contract": ["ZTU0"], "close_px": [110.0], "is_front": [False]},
        index=times[:1],
    )
    curve = _curve()
    roll = daily_yield_changes_bp(pd.concat([base, incoming]), ["ZF", "ZT"], curve=curve)
    skipped = daily_yield_changes_bp(base, ["ZF", "ZT"], curve=curve)
    assert roll.iloc[0].isna().all()
    assert roll.loc[times[1], "ZT"] == pytest.approx(
        -10 / futures_dv01_bp("ZT", "2020-03-06", curve=curve)
    )
    assert np.isnan(skipped.loc[times[1], "ZT"])
    assert skipped.loc[times[2], "ZT"] == pytest.approx(roll.loc[times[2], "ZT"])


def test_mark_returns_use_start_session_dv01_and_are_causal() -> None:
    times = _marks(24)
    curve_dates = pd.date_range("2020-02-14", periods=50, tz="UTC")
    curve = pd.DataFrame(
        {
            "date": curve_dates,
            **{
                f"SVENPY{year:02d}": np.linspace(1.0, 5.0, len(curve_dates))
                for year in range(1, 11)
            },
        }
    )
    prices = pd.DataFrame(100 + np.arange(72).reshape(-1, 3) / 50, index=times, columns=_ROOTS)

    def daily(frame: pd.DataFrame) -> pd.DataFrame:
        return daily_yield_changes_bp(_tape(frame), _ROOTS, curve=curve)

    assert_causal(daily, prices)
    start_dv01 = futures_dv01_bp("ZN", "2020-02-17", curve=curve)
    assert daily(prices).iloc[1]["ZN"] == pytest.approx(-6 / start_dv01)


def _known_daily() -> pd.DataFrame:
    level = np.ones(3) / np.sqrt(3)
    slope = np.array([-1, 0, 1]) / np.sqrt(2)
    signals = np.tile([[4, 1], [4, -1], [-4, 1], [-4, -1]], (25, 1))
    return pd.DataFrame(signals @ np.stack([level, slope]), index=_marks(100), columns=_ROOTS)


def test_monthly_covariance_pca_and_hold_projection() -> None:
    data = _known_daily()
    pca = rolling_pca(data, window=20)
    first = pca.variance_share.dropna().index[0]
    assert first.tz_convert(_NY).day <= 3
    assert pca.variance_share.loc[data.index < first].isna().all().all()
    assert pca.loadings_at(first - pd.Timedelta(seconds=1)).isna().all().all()
    loadings = pca.loadings_at(first)
    np.testing.assert_allclose(loadings["PC1"], 1 / np.sqrt(3))
    np.testing.assert_allclose(loadings["PC2"], [-1 / np.sqrt(2), 0, 1 / np.sqrt(2)], atol=1e-14)
    np.testing.assert_allclose(pca.variance_share.loc[first], [16 / 17, 1 / 17])
    changed = data.copy()
    changed.loc[first:, "ZN"] *= 2
    updated = rolling_pca(changed, window=20)
    pd.testing.assert_frame_equal(pca.loadings_at(first), updated.loadings_at(first))
    end = data.index[-1:]
    hold = pd.DataFrame([[1.0, 2.0, 3.0]], columns=_ROOTS, index=end)
    score = factor_returns(hold, updated, entered_at=pd.DatetimeIndex([first]))
    np.testing.assert_allclose(score.iloc[0], [6 / np.sqrt(3), 2 / np.sqrt(2)])
    with pytest.raises(ValueError, match="no later"):
        factor_returns(hold, updated, entered_at=end + pd.Timedelta(days=1))


def test_pca_refuses_mixed_sign_first_component() -> None:
    data = _known_daily().assign(ZT=lambda x: -x["ZT"])
    assert rolling_pca(data, window=20).loadings.isna().all().all()


def test_pca_loadings_and_returns_are_causal() -> None:
    data = _known_daily()
    assert_causal(lambda frame: rolling_pca(frame, window=20).loadings, data)
    assert_causal(lambda frame: rolling_pca(frame, window=20).variance_share, data)
    assert_causal(lambda frame: factor_returns(frame, rolling_pca(frame, window=20)), data)


def test_signed_position_exposures_are_causal() -> None:
    data = _known_daily()

    def betas(frame: pd.DataFrame) -> pd.DataFrame:
        positions = pd.DataFrame({"ZT": -1, "ZF": 0, "ZN": 2}, index=frame.index)
        return position_exposures(positions, rolling_pca(frame, window=20))

    assert_causal(betas, data)
    np.testing.assert_allclose(betas(data).iloc[-1], [-1 / np.sqrt(3), -3 / np.sqrt(2)])


def test_pair_and_fly_hedge_known_answers() -> None:
    loadings = pd.DataFrame({"PC1": [0.2, 0.4, 0.8], "PC2": [-0.8, -0.3, 0.5]}, index=_ROOTS)
    pair = pd.Series({"ZT": 1.0, "ZN": -1.0})
    two_leg = hedge_weights(loadings, pair, anchor="ZT")
    np.testing.assert_allclose(two_leg, [1.0, -0.25])
    fly = pd.Series({"ZT": -0.5, "ZF": 1.0, "ZN": -0.5})
    for n in (1, 2):
        neutral = hedge_weights(loadings, fly, anchor="ZF", neutralize=n)
        exposures = neutral @ loadings
        np.testing.assert_allclose(exposures.iloc[:n], 0.0, atol=1e-13)
        assert neutral.loc["ZF"] == 1.0
    with pytest.raises(ValueError, match="Insufficient independent hedge legs"):
        hedge_weights(loadings, pair, anchor="ZT", neutralize=2)


def test_asof_hedge_weights_are_causal() -> None:
    data = _known_daily()
    fly = pd.Series({"ZT": -0.5, "ZF": 1.0, "ZN": -0.5})

    def weights(frame: pd.DataFrame) -> pd.DataFrame:
        pca = rolling_pca(frame, window=20)
        rows = {
            when: hedge_weights(pca.loadings_at(when), fly, anchor="ZF", neutralize=2)
            for when in pca.loadings.dropna().index
        }
        return pd.DataFrame.from_dict(rows, orient="index", columns=_ROOTS).reindex(frame.index)

    assert_causal(weights, data)
