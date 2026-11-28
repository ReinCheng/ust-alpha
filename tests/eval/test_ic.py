import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.ic import daily_ic, summarize_ic


def test_perfect_signal_has_ic_one(minute_frame: pd.DataFrame) -> None:
    y = minute_frame["close"].pct_change().shift(-5)
    res = summarize_ic(y, y)
    assert res.ic_mean == pytest.approx(1.0)
    assert res.n_days == 3
    assert res.hit_rate == 1.0


def test_noise_signal_has_small_ic(minute_frame: pd.DataFrame) -> None:
    rng = np.random.default_rng(1)
    y = minute_frame["close"].pct_change().shift(-5)
    s = pd.Series(rng.normal(size=len(y)), index=y.index)
    assert abs(summarize_ic(s, y).ic_mean) < 0.15


def test_rejects_naive_index() -> None:
    s = pd.Series([1.0, 2.0], index=pd.date_range("2026-01-01", periods=2, freq="1min"))
    with pytest.raises(TypeError, match="UTC"):
        daily_ic(s, s)
