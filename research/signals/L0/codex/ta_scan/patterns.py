"""Causal 38-bar LMW extrema and the catalogue's flag continuation rule."""

from functools import cache

import numpy as np
import pandas as pd
from engine import Signal
from market import FloatArray, IntArray
from numpy.lib.stride_tricks import sliding_window_view
from technical import true_range, wilder

WINDOW = 38


@cache
def _kernels() -> tuple[tuple[FloatArray, FloatArray], ...]:
    distance = np.arange(WINDOW)[:, None] - np.arange(WINDOW)
    grid = np.r_[np.geomspace(0.1, WINDOW - 1, 40), np.inf]
    return tuple((_leave_one_out(distance, h), _derivative_kernel(distance, 0.3 * h)) for h in grid)


def _leave_one_out(distance: IntArray, bandwidth: float) -> FloatArray:
    weights = np.exp(-0.5 * (distance / bandwidth) ** 2)
    np.fill_diagonal(weights, 0.0)
    return weights / weights.sum(axis=1, keepdims=True)


def _derivative_kernel(distance: IntArray, bandwidth: float) -> FloatArray:
    weights = np.exp(-0.5 * (distance / bandwidth) ** 2)
    slope = -weights * distance / bandwidth**2
    weights /= weights.sum(axis=1, keepdims=True)
    # Differentiate the numerator and denominator of the normalized Gaussian estimator.
    numerator = slope - weights * slope.sum(axis=1, keepdims=True)
    normalization = np.exp(-0.5 * (distance / bandwidth) ** 2).sum(axis=1, keepdims=True)
    return numerator / normalization


def _slopes(windows: FloatArray) -> FloatArray:
    relative = np.ascontiguousarray(windows - windows[:, -1, None])
    best_error = np.full(len(windows), np.inf)
    chosen = np.zeros(len(windows), dtype=np.int64)
    kernels = _kernels()
    for option, (loo, _) in enumerate(kernels):
        residual = relative - relative @ loo.T
        error = np.einsum("ij,ij->i", residual, residual)
        better = error < best_error
        chosen[better] = option
        best_error[better] = error[better]
    slopes = np.empty_like(relative)
    for option in np.unique(chosen):
        matching = chosen == option
        slopes[matching] = relative[matching] @ kernels[option][1].T
    return slopes


def _similar(values: FloatArray, fraction: float) -> np.ndarray:
    center = values.mean(axis=1, keepdims=True)
    return (np.abs(values - center) <= fraction * np.abs(center)).all(axis=1)


def geometry(
    values: FloatArray,
    positions: IntArray,
    first_kind: IntArray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Classify the latest five LMW raw extrema for each confirmed turning point."""
    magnitudes = values * first_kind[:, None]
    e1, e2, e3, e4, e5 = magnitudes.T
    hs = (e3 > e1) & (e3 > e5) & _similar(values[:, (0, 4)], 0.015)
    hs &= _similar(values[:, (1, 3)], 0.015)
    broadening = (e1 < e3) & (e3 < e5) & (e2 > e4)
    triangle = (e1 > e3) & (e3 > e5) & (e2 < e4)
    rectangle = _similar(values[:, ::2], 0.0075) & _similar(values[:, 1::2], 0.0075)
    rectangle &= magnitudes[:, ::2].min(axis=1) > magnitudes[:, 1::2].max(axis=1)
    double = (positions[:, -1] - positions[:, 0] > 22) & (e5 >= e3)
    double &= _similar(values[:, (0, 4)], 0.015)
    return hs, broadening, triangle, rectangle, double


def _confirmed(windows: FloatArray) -> tuple[IntArray, FloatArray, IntArray, IntArray]:
    slopes = _slopes(windows)
    sign = np.sign(slopes).astype(np.int64)
    indexes = np.arange(WINDOW)
    last_nonzero = np.maximum.accumulate(np.where(sign != 0, indexes, 0), axis=1)
    prior_sign = np.take_along_axis(sign, last_nonzero[:, :-1], axis=1)
    turns = np.where(sign[:, 1:] * prior_sign < 0, prior_sign, 0)
    eligible = (turns[:, -1] != 0) & (np.count_nonzero(turns[:, 1:], axis=1) >= 5)
    rows = np.flatnonzero(eligible)
    taken = turns[rows]
    positions = np.sort(np.where(taken != 0, indexes[:-1], -1), axis=1)[:, -5:]
    kinds = np.take_along_axis(taken, positions, axis=1)
    raw_neighborhood = windows[rows[:, None, None], positions[:, :, None] + np.arange(-1, 2)]
    local = np.argmax(raw_neighborhood * kinds[:, :, None], axis=2)
    raw_positions = positions + local - 1
    valid = (raw_positions[:, -1] < WINDOW - 1) & (np.diff(raw_positions, axis=1) > 0).all(axis=1)
    actual = np.take_along_axis(raw_neighborhood, local[:, :, None], axis=2)[:, :, 0]
    return rows[valid], actual[valid], raw_positions[valid], kinds[valid, 0]


def flag(bars: pd.DataFrame, atr: pd.Series) -> Signal:
    """Build the first qualifying pole/channel breakout and frozen invalidation level."""
    c, h, lo = (bars[column].to_numpy(dtype=np.float64) for column in ("close", "high", "low"))
    a = atr.to_numpy(dtype=np.float64)
    side = np.zeros(len(bars), dtype=np.int8)
    lower, upper = np.full(len(bars), -np.inf), np.full(len(bars), np.inf)
    span = h - lo
    for width in range(5, 16):
        if len(c) <= width + 10:
            break
        row = np.arange(width + 11, len(bars))
        pole_end = row - width - 1
        move = c[pole_end] - c[pole_end - 10]
        channels = row - width
        falling = (
            sliding_window_view(span, width)[channels] @ (np.arange(width) - (width - 1) / 2)
        ) < 0
        cap = sliding_window_view(h, width)[channels].max(axis=1)
        floor = sliding_window_view(lo, width)[channels].min(axis=1)
        ready = falling & (np.abs(move) >= 2 * a[pole_end]) & (side[row] == 0)
        retrace = c[row - 1] - c[pole_end]
        long = (
            ready
            & (move > 0)
            & (retrace < 0)
            & (floor >= c[pole_end] - 0.5 * move)
            & (c[row] > cap)
        )
        short = (
            ready
            & (move < 0)
            & (retrace > 0)
            & (cap <= c[pole_end] - 0.5 * move)
            & (c[row] < floor)
        )
        side[row[long]], lower[row[long]] = 1, floor[long]
        side[row[short]], upper[row[short]] = -1, cap[short]
    return Signal(
        entry=pd.Series(side, index=bars.index),
        lower=pd.Series(lower, index=bars.index),
        upper=pd.Series(upper, index=bars.index),
        hold_bars=6,
    )


def _break_patterns(
    closes: FloatArray,
    active: np.ndarray,
    thresholds: FloatArray,
    *,
    side: np.ndarray,
    lower: FloatArray,
    upper: FloatArray,
) -> None:
    for rule in (2, 3):
        cap, floor = np.inf, -np.inf
        for row, close in enumerate(closes):
            if active[rule, row]:
                floor, cap = thresholds[rule - 2, row]
            if close > cap:
                side[rule, row], lower[rule, row] = 1, cap
                cap, floor = np.inf, -np.inf
            elif close < floor:
                side[rule, row], upper[rule, row] = -1, floor
                cap, floor = np.inf, -np.inf


def chart_rules(bars: pd.DataFrame) -> dict[str, Signal]:
    """Classify each rolling window within a single roll spell using closed bars only."""
    c = bars["close"].to_numpy(dtype=np.float64)
    n = len(c)
    side = np.zeros((5, n), dtype=np.int8)
    lower, upper = np.full((5, n), -np.inf), np.full((5, n), np.inf)
    active = np.zeros((5, n), dtype=bool)
    thresholds = np.full((2, n, 2), np.nan)
    if n >= WINDOW:
        history = sliding_window_view(c, WINDOW)
        for start in range(0, len(history), 4096):
            rows, values, pos, kind = _confirmed(history[start : start + 4096])
            row = rows + start + WINDOW - 1
            hs, broadening, triangle, rectangle, double = geometry(values, pos, kind)
            for rule, hits, invalidation in (
                (0, hs, values[:, 2]),
                (1, broadening, values[:, 4]),
                (
                    4,
                    double,
                    np.where(kind > 0, values[:, ::2].max(axis=1), values[:, ::2].min(axis=1)),
                ),
            ):
                side[rule, row[hits]] = -kind[hits]
                long, short = hits & (kind == -1), hits & (kind == 1)
                lower[rule, row[long]] = invalidation[long]
                upper[rule, row[short]] = invalidation[short]
            active[2, row[triangle]] = True
            thresholds[0, row[triangle], 0] = values[triangle, -2:].min(axis=1)
            thresholds[0, row[triangle], 1] = values[triangle, -2:].max(axis=1)
            active[3, row[rectangle]] = True
            thresholds[1, row[rectangle], 0] = values[rectangle].min(axis=1)
            thresholds[1, row[rectangle], 1] = values[rectangle].max(axis=1)
        _break_patterns(c, active, thresholds, side=side, lower=lower, upper=upper)
    rules = {
        f"P{rule + 1:02}": Signal(
            entry=pd.Series(side[rule], index=bars.index),
            lower=pd.Series(lower[rule], index=bars.index),
            upper=pd.Series(upper[rule], index=bars.index),
            hold_bars=6,
        )
        for rule in range(5)
    }
    return rules | {"P06": flag(bars, wilder(true_range(bars), 14))}
