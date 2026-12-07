import numpy as np
import pandas as pd

from ustalpha.eval.lookahead import assert_causal
from ustalpha.risk.exposure import rolling_exposure


def _holds(size: int = 45) -> pd.DataFrame:
    exits = pd.date_range("2020-01-03", periods=size, freq="W-FRI", tz="UTC")
    factors = np.resize(np.array([[2, 1], [2, -1], [-2, 1], [-2, -1]]), (size, 2))
    return pd.DataFrame(
        {
            "pc1_bp": factors[:, 0],
            "pc2_bp": factors[:, 1],
            "net_bp": 1.25 + 2 * factors[:, 0] - 0.5 * factors[:, 1],
        },
        index=exits,
    )


def _fit(frame: pd.DataFrame) -> pd.DataFrame:
    return rolling_exposure(
        frame.assign(entry_at=frame.index - pd.Timedelta(days=7)), window=16, min_observations=8
    )


def test_rolling_exposure_preserves_intercept_and_excludes_exit_at_entry() -> None:
    data = _holds()
    base = _fit(data)
    assert base.iloc[:9].isna().all().all()
    np.testing.assert_allclose(base["beta_pc1"].dropna(), 2.0)
    np.testing.assert_allclose(base["beta_pc2"].dropna(), -0.5)
    np.testing.assert_allclose(base["net_ex_pc12_bp"].dropna(), 1.25)
    altered = data.copy()
    altered.loc[data.index[12], "net_bp"] = 1e6
    pd.testing.assert_series_equal(base.iloc[13], _fit(altered).iloc[13])
    assert base.iloc[14]["beta_pc1"] != _fit(altered).iloc[14]["beta_pc1"]


def test_rolling_exposure_is_causal() -> None:
    assert_causal(_fit, _holds())
