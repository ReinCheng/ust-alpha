"""Causality checks: prove a feature/factor does not peek into the future.

Every factor in ``ustalpha.factors`` must have a test calling :func:`assert_causal`.
For several cut times ``t0`` it runs three checks:

1. corruption: numeric inputs after ``t0`` are scaled and noised, and non-numeric inputs
   (categories, flags, contract codes) after ``t0`` are shuffled; outputs at or before ``t0``
   must not change;
2. truncation: ``fn`` run on the rows up to ``t0`` only must give the same outputs (same keys,
   same values) for those rows, so length- or last-row-dependent code is caught too;
3. purity: ``fn`` must not modify its input.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

type FrameFn = Callable[[pd.DataFrame], pd.Series | pd.DataFrame]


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
    times = data.index.unique()
    if len(times) < 10:
        msg = f"need at least 10 distinct timestamps, got {len(times)}"
        raise ValueError(msg)
    rng = np.random.default_rng(seed)
    snapshot = data.copy(deep=True)
    base = _as_frame(fn(data))
    if not data.equals(snapshot):
        msg = "fn modified its input frame"
        raise LookaheadError(msg)
    cuts = times[np.linspace(len(times) // 5, len(times) - 2, cut_points, dtype=int)]
    numeric = data.select_dtypes("number").columns
    other = data.columns.difference(numeric)
    for t0 in cuts:
        past_base = base.loc[base.index <= t0]
        future = data.index > t0
        corrupted = data.copy()
        corrupted[numeric] = corrupted[numeric].astype(np.float64)
        noise = rng.normal(0.0, 1.0, size=(int(future.sum()), len(numeric)))
        corrupted.loc[future, numeric] = corrupted.loc[future, numeric].to_numpy() * 3.7 + noise
        for c in other:  # shuffle non-numeric future values (categories, flags, codes)
            vals = corrupted.loc[future, c].to_numpy(copy=True)
            corrupted.loc[future, c] = rng.permutation(vals)
        _compare(past_base, _as_frame(fn(corrupted)), t0, "corrupting", atol)
        _compare(past_base, _as_frame(fn(data.loc[data.index <= t0])), t0, "truncating", atol)


def _compare(past_base: pd.DataFrame, out: pd.DataFrame, t0: object, how: str, atol: float) -> None:
    past_out = out.loc[out.index <= t0]
    if len(past_out) != len(past_base) or list(past_out.columns) != list(past_base.columns):
        msg = f"output shape up to {t0} changed after {how} data after {t0}: lookahead"
        raise LookaheadError(msg)
    for c in past_base.columns:
        a, b = past_base[c], past_out[c].set_axis(past_base.index)
        if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
            same = np.isclose(
                a.to_numpy(np.float64), b.to_numpy(np.float64), atol=atol, equal_nan=True
            )
        else:
            same = ((a == b) | (a.isna() & b.isna())).to_numpy()
        if not same.all():
            bad = past_base.index[~same][0]
            msg = f"output {c!r} at {bad} changed after {how} data after {t0}: lookahead"
            raise LookaheadError(msg)


def _as_frame(obj: pd.Series | pd.DataFrame) -> pd.DataFrame:
    return obj.to_frame() if isinstance(obj, pd.Series) else obj
