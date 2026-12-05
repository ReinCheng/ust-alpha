"""Quadratic early-exercise approximation for options on futures."""

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

from ustalpha.factors.option_iv import black76_price


def _exercise_boundary(
    signed_side: NDArray[np.float64],
    total_vol: NDArray[np.float64],
    rate_times_tenor: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    # Barone-Adesi and Whaley (1987), eqs. 20-25, with futures cost of carry b = 0.
    # Bisect min(F*, K) / max(F*, K) so both exercise boundaries are in (0, 1).
    loss = -np.expm1(-rate_times_tenor)
    disc = np.exp(-rate_times_tenor)
    q_term = 2 * (rate_times_tenor / loss) / total_vol**2
    q_call = 0.5 + np.sqrt(0.25 + q_term)
    exponent = np.where(signed_side > 0, q_call, q_term / q_call)
    low, high = np.zeros_like(total_vol), np.ones_like(total_vol)
    for _ in range(52):
        ratio = 0.5 * (low + high)
        log_distance = -np.log(ratio)
        standardized = log_distance / total_vol
        opposite_otm = ratio * ndtr(0.5 * total_vol - standardized) - ndtr(
            -0.5 * total_vol - standardized
        )
        missing_delta = ndtr(-standardized - signed_side * 0.5 * total_vol)
        boundary_future = np.where(signed_side > 0, 1.0, ratio)
        coefficient = boundary_future * (loss + disc * missing_delta) / exponent
        can_exercise = loss * (1.0 - ratio) > disc * opposite_otm + coefficient
        low = np.where(can_exercise, ratio, low)
        high = np.where(can_exercise, high, ratio)
    return signed_side * log_distance, coefficient, exponent


def american_futures_early_exercise_premium(
    future_px: ArrayLike,
    strike_px: ArrayLike,
    time_years: ArrayLike,
    vol_ann: ArrayLike,
    is_call: ArrayLike,
    *,
    rate: ArrayLike,
) -> NDArray[np.float64]:
    """Return the Barone-Adesi and Whaley premium over Black-76 at the same fitted IV.

    Inputs broadcast. F and K are in native price points, T in years, volatility
    in decimal per square-root year, and rate in continuous annual decimal units.
    Uses a zero-drift futures price under the pricing measure and a flat rate.
    Expiry and nonpositive rates have zero premium. Zero volatility at a positive
    rate gives the difference between immediate and discounted intrinsic value.
    """
    future, strike, years, vol, calls, rates = np.broadcast_arrays(
        np.asarray(future_px, dtype=np.float64),
        np.asarray(strike_px, dtype=np.float64),
        np.asarray(time_years, dtype=np.float64),
        np.asarray(vol_ann, dtype=np.float64),
        np.asarray(is_call),
        np.asarray(rate, dtype=np.float64),
    )
    european = black76_price(future, strike, years, vol, calls, rate=rates)
    intrinsic = np.maximum(np.where(calls, future - strike, strike - future), 0.0)
    immediate = np.maximum(intrinsic - european, 0.0)
    rate_times_tenor = rates * years
    active = rate_times_tenor > 0
    premium = np.where(active & (vol == 0), immediate, 0.0)
    fit = active & (vol > 0)
    if not fit.any():
        return premium

    side = np.where(calls[fit], 1.0, -1.0)
    boundary, coefficient, exponent = _exercise_boundary(
        side, vol[fit] * np.sqrt(years[fit]), rate_times_tenor[fit]
    )
    distance = side * (np.log(future[fit]) - np.log(strike[fit]) - boundary)
    scale = strike[fit] * np.exp(np.maximum(boundary, 0.0))
    continuation = scale * coefficient * np.exp(np.minimum(distance, 0.0) * exponent)
    premium[fit] = np.where(distance >= 0, immediate[fit], continuation)
    return premium
