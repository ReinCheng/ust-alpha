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


def test_future_category_read_is_caught(minute_frame: pd.DataFrame) -> None:
    d = minute_frame.assign(regime=["calm", "busy"] * (len(minute_frame) // 2))

    def leaky(x: pd.DataFrame) -> pd.Series:  # uses the last row's regime for every row
        return x["close"] * (2.0 if x["regime"].iloc[-1] == "busy" else 1.0)

    with pytest.raises(LookaheadError):
        assert_causal(leaky, d)


def test_length_dependent_output_is_caught(minute_frame: pd.DataFrame) -> None:
    with pytest.raises(LookaheadError):
        assert_causal(lambda d: d["close"] * len(d), minute_frame)


def test_input_mutation_is_caught(minute_frame: pd.DataFrame) -> None:
    def mutates(d: pd.DataFrame) -> pd.Series:
        d["close"] = d["close"] * 2
        return d["close"]

    with pytest.raises(LookaheadError, match="modified its input"):
        assert_causal(mutates, minute_frame.copy())


def test_non_numeric_output_compared(minute_frame: pd.DataFrame) -> None:
    def label(d: pd.DataFrame) -> pd.Series:
        return (d["close"].diff() > 0).map({True: "up", False: "down"})

    assert_causal(label, minute_frame)
