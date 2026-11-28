from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.quick import conditional_returns, event_paths, mean_test


def _mid() -> pd.Series:
    idx = pd.date_range("2026-03-06 13:00", periods=120, freq="1min", tz="UTC")
    return pd.Series(100.0, index=idx)


def test_event_paths_reference_is_pre_event_bar() -> None:
    mid = _mid()
    ev = pd.Timestamp("2026-03-06 13:30", tz="UTC")
    mid[mid.index > ev] = 100.01  # jump after the event only
    p = event_paths(mid, pd.DatetimeIndex([ev]), [-5, 0, 1, 10])
    assert p.loc[ev, -5] == pytest.approx(0.0)
    assert p.loc[ev, 0] == pytest.approx(0.0)  # bar ending at the event is pre-event information
    assert p.loc[ev, 1] == pytest.approx(1.0)  # 1 bp of price


def test_event_paths_skips_events_without_data_and_rejects_naive() -> None:
    p = event_paths(_mid(), pd.DatetimeIndex([pd.Timestamp("2026-03-07 13:30", tz="UTC")]), [1])
    assert p.empty
    with pytest.raises(TypeError):
        event_paths(_mid().tz_localize(None), pd.DatetimeIndex([]), [1])


def test_mean_test_and_conditional_returns() -> None:
    m = mean_test(pd.Series([1.0, 2.0, 3.0]))
    assert m.mean == pytest.approx(2.0)
    assert m.n == 3
    rng = np.random.default_rng(0)
    idx = pd.date_range("2026-01-05 14:00", periods=2000, freq="1min", tz="UTC")
    s = pd.Series(rng.normal(size=len(idx)), index=idx)
    y = 0.5 * s + rng.normal(size=len(idx))
    out = conditional_returns(s, y, n_bins=5, by_day=False)
    assert list(out.index) == [1, 2, 3, 4, 5]
    assert out.loc[5, "mean"] > out.loc[1, "mean"]
