import pandas as pd
import pytest

from ustalpha.studies import auc1, fomc1


def test_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        auc1.bars_1s(
            "ES", pd.Timestamp("2020-01-02", tz="UTC"), pd.Timestamp("2020-01-03", tz="UTC")
        )


def test_naive_bounds_are_refused() -> None:
    with pytest.raises(ValueError, match="tz-aware"):
        auc1.bars_1s("ZN", "2020-01-02", "2020-01-03")


def test_naive_windows_are_refused() -> None:
    w = pd.DataFrame(
        {"key": [1], "start": [pd.Timestamp("2020-01-02")], "end": [pd.Timestamp("2020-01-03")]}
    )
    with pytest.raises(ValueError, match="tz-aware"):
        auc1.bars_1s_windows("ZN", w)


def test_fomc1_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        fomc1.bars_1m("SR3")
