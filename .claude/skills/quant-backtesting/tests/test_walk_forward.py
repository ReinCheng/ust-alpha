"""Known-answer tests for label availability and chronological refits."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal
from walk_forward import walk_forward


def _rows() -> pd.DataFrame:
    times = pd.date_range("2000-01-01", freq="min", periods=10, tz="UTC")
    return pd.DataFrame(
        {
            "decision_ts": times,
            "available_at": times,
            "label_ready_at": [times[i] for i in (2, 4, 5, 6, 7, 8, 9)] + [pd.NaT] * 3,
            "label": [2, 4, 6, 8, 10, 12, 14] + [None] * 3,
            "signal": range(10),
        }
    )


def _fit_mean(features: pd.DataFrame, labels: pd.Series) -> Callable[[pd.DataFrame], float]:
    assert features.columns.tolist() == ["signal"]
    assert labels.index.equals(features.index)
    mean = float(labels.mean())

    def predict(row: pd.DataFrame) -> float:
        assert row.columns.tolist() == ["signal"]
        assert len(row) == 1
        return mean

    return predict


def test_strict_label_ready_cutoff_and_rolling_refits() -> None:
    """Rows whose labels arrive exactly at the fit cutoff are purged."""
    rows = _rows()
    result = walk_forward(
        rows, ["signal"], "label", _fit_mean, train_size=3, test_size=2, gap=1, expanding=False
    )
    assert result["prediction"].tolist() == [2, 2, 6, 6, 10, 10]
    assert result["train_rows"].tolist() == [1] * 6
    assert result["purged_rows"].tolist() == [2] * 6
    assert result["fold"].tolist() == [0, 0, 1, 1, 2, 2]
    assert (result["last_label_ready_at"] < result["fit_cutoff_ts"]).all()
    assert result["decision_ts"].tolist() == rows["decision_ts"].iloc[4:].tolist()


def test_expanding_walk_forward_and_suffix_perturbation() -> None:
    """Future labels and features cannot change prior fits, including a short final block."""
    rows = _rows()
    full = walk_forward(rows, ["signal"], "label", _fit_mean, train_size=3, test_size=4, gap=1)
    assert full["prediction"].tolist() == [2, 2, 2, 2, 6, 6]
    assert full["fold"].tolist() == [0, 0, 0, 0, 1, 1]
    changed = rows.copy()
    changed.loc[4:, ["signal", "label"]] = 10000
    later = walk_forward(changed, ["signal"], "label", _fit_mean, train_size=3, test_size=4, gap=1)
    assert_frame_equal(full.iloc[:4], later.iloc[:4])
    assert full["prediction"].iloc[-1] != later["prediction"].iloc[-1]


def test_folds_without_a_mature_label_raise() -> None:
    """Missing label timestamps preclude a fit when no mature rows remain."""
    rows = _rows().assign(label_ready_at=pd.NaT)
    with pytest.raises(ValueError, match="no labels ready"):
        walk_forward(rows, ["signal"], "label", _fit_mean, train_size=3, test_size=1)
