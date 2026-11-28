"""Causality checks: prove a feature/factor does not peek into the future.

Every factor in ``ustalpha.factors`` must have a test calling :func:`assert_causal`.
The check corrupts every input row strictly after a cut time ``t0`` and asserts that
all outputs at or before ``t0`` are unchanged.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

FrameFn = Callable[[pd.DataFrame], pd.Series | pd.DataFrame]


class LookaheadError(AssertionError):
    """Raised when a function's past outputs change after corrupting future inputs."""


def assert_causal(
    fn: FrameFn,
    data: pd.DataFrame,
    cut_points: int = 5,
    seed: int = 0,
    atol: float = 1e-12,
) -> None:
    """Assert ``fn(data)`` at time t depends only on rows with index <= t.

    Args:
        fn: function of a time-indexed frame returning a Series/DataFrame on the same index.
        data: input frame with a monotonic DatetimeIndex (ties allowed).
        cut_points: number of interior cut times to test.
        seed: RNG seed for the corruption noise.
        atol: absolute tolerance for comparing outputs.

    Raises:
        LookaheadError: if any output at or before a cut time changes.
        ValueError: if the index is not monotonic increasing.
    """
    if not data.index.is_monotonic_increasing:
        msg = "data index must be monotonic increasing"
        raise ValueError(msg)
    rng = np.random.default_rng(seed)
    base = _as_frame(fn(data))
    times = data.index.unique()
    cuts = times[np.linspace(len(times) // 5, len(times) - 2, cut_points, dtype=int)]
    numeric = data.select_dtypes("number").columns
    for t0 in cuts:
        corrupted = data.copy()
        corrupted[numeric] = corrupted[numeric].astype(np.float64)
        future = corrupted.index > t0
        noise = rng.normal(0.0, 1.0, size=(int(future.sum()), len(numeric)))
        corrupted.loc[future, numeric] = corrupted.loc[future, numeric].to_numpy() * 3.7 + noise
        out = _as_frame(fn(corrupted))
        past_base = base.loc[base.index <= t0]
        past_out = out.loc[out.index <= t0].reindex_like(past_base)
        a = past_base.to_numpy(dtype=np.float64)
        b = past_out.to_numpy(dtype=np.float64)
        same = np.isclose(a, b, atol=atol, equal_nan=True)
        if not same.all():
            bad = past_base.index[~same.all(axis=1)][0]
            msg = f"output at {bad} changed after corrupting data after {t0}: lookahead"
            raise LookaheadError(msg)


def _as_frame(obj: pd.Series | pd.DataFrame) -> pd.DataFrame:
    return obj.to_frame() if isinstance(obj, pd.Series) else obj
