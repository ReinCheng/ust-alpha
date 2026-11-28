import pandas as pd
import pytest

from ustalpha.eval.lookahead import LookaheadError, assert_causal


def test_causal_rolling_mean_passes(minute_frame: pd.DataFrame) -> None:
    assert_causal(lambda d: d["close"].rolling(10).mean(), minute_frame)


def test_centered_window_is_caught(minute_frame: pd.DataFrame) -> None:
    with pytest.raises(LookaheadError):
        assert_causal(lambda d: d["close"].rolling(11, center=True).mean(), minute_frame)


def test_full_sample_zscore_is_caught(minute_frame: pd.DataFrame) -> None:
    def leaky(d: pd.DataFrame) -> pd.Series:
        return (d["close"] - d["close"].mean()) / d["close"].std()

    with pytest.raises(LookaheadError):
        assert_causal(leaky, minute_frame)


def test_negative_shift_is_caught(minute_frame: pd.DataFrame) -> None:
    with pytest.raises(LookaheadError):
        assert_causal(lambda d: d["close"].shift(-1), minute_frame)


def test_requires_sorted_index(minute_frame: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="monotonic"):
        assert_causal(lambda d: d["close"], minute_frame.iloc[::-1])
