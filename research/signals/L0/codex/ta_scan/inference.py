"""Joint dependent-data inference for the entire registered family of settings."""

from dataclasses import dataclass

import numpy as np
from market import BoolArray, FloatArray, IntArray
from scipy.fft import irfft, next_fast_len, rfft
from scipy.special import ndtr

BOOTSTRAPS = 2_000
BOOTSTRAP_SEED = 20261207
BLOCK_MEAN = 5
RW_ALPHA = 0.05
BH_ALPHA = 0.10
NW_LAG = 5
VALIDATION_SESSIONS = 4 * 252


@dataclass(frozen=True, slots=True, kw_only=True)
class Tests:
    """One-sided sample t, adjusted testing results, and family SPA result."""

    t: FloatArray
    rw_p: FloatArray
    rw_reject: BoolArray
    q_bh: FloatArray
    mde_daily_bp: FloatArray
    spa_p: float
    spa_best: int


def newey_west_sd(daily: FloatArray) -> FloatArray:
    """Return Bartlett lag-5 long-run SD of each daily P&L column."""
    n = daily.shape[0]
    centered = daily - daily.mean(axis=0)
    variance = np.einsum("ij,ij->j", centered, centered) / n
    for lag in range(1, min(n - 1, NW_LAG) + 1):
        gamma = np.einsum("ij,ij->j", centered[lag:], centered[:-lag]) / n
        variance += 2 * (1 - lag / (NW_LAG + 1)) * gamma
    return np.asarray(np.sqrt(variance.clip(min=0)), dtype=np.float64)


def stationary_indices(n: int, draws: int, seed: int) -> IntArray:
    """Draw circular stationary-bootstrap session indices, shared across all settings."""
    rng = np.random.default_rng(seed)
    slot = np.arange(n)
    restart = rng.random((draws, n)) < 1 / BLOCK_MEAN
    restart[:, 0] = True
    latest = np.maximum.accumulate(np.where(restart, slot, 0), axis=1)
    fresh = rng.integers(0, n, size=(draws, n))
    return (np.take_along_axis(fresh, latest, axis=1) + slot - latest) % n


def _stationary_sd(centered: FloatArray) -> FloatArray:
    n = len(centered)
    size = next_fast_len(2 * n - 1, real=True)
    spectrum = rfft(centered, n=size, axis=0)
    autocov = irfft(spectrum * spectrum.conjugate(), n=size, axis=0)[:n] / n
    lag = np.arange(1, n)
    fraction = lag / n
    p_continue = 1 - 1 / BLOCK_MEAN
    weight = (1 - fraction) * p_continue**lag + fraction * p_continue ** (n - lag)
    variance = autocov[0] + 2 * (weight @ autocov[1:])
    return np.asarray(np.sqrt(variance.clip(min=0)), dtype=np.float64)


def bh(p_values: FloatArray) -> FloatArray:
    """Return monotone Benjamini-Hochberg q values in original setting order."""
    order = np.argsort(p_values, kind="stable")
    ranked = p_values[order] * len(order) / np.arange(1, len(order) + 1)
    adjusted = np.empty_like(p_values)
    adjusted[order] = np.minimum.accumulate(ranked[::-1])[::-1].clip(max=1)
    return adjusted


def stepdown(observed: FloatArray, boot: FloatArray, valid: BoolArray) -> FloatArray:
    """Return monotone Romano-Wolf adjusted p values from centered max-t draws."""
    valid_ids = np.flatnonzero(valid)
    order = valid_ids[np.argsort(-observed[valid_ids], kind="stable")]
    maxima = np.maximum.accumulate(boot[:, order[::-1]], axis=1)[:, ::-1]
    rank_p = (1 + np.count_nonzero(maxima >= observed[order], axis=0)) / (1 + len(boot))
    adjusted = np.ones_like(observed)
    adjusted[order] = np.maximum.accumulate(rank_p)
    return adjusted


def family_tests(daily: FloatArray) -> Tests:
    """Test the daily net mean of every setting against a flat benchmark."""
    n = len(daily)
    if n < 3 or not np.isfinite(daily).all():
        raise ValueError("inference needs at least three sessions and an aligned finite matrix")
    mean = daily.mean(axis=0)
    centered = daily - mean
    sd = newey_west_sd(daily)
    se = sd / np.sqrt(n)
    valid = se > 0
    t = np.divide(mean, se, out=np.full_like(mean, np.nan), where=valid)
    q = bh(np.where(valid, ndtr(-t), 1))
    bootstrap_indices = stationary_indices(n, BOOTSTRAPS, BOOTSTRAP_SEED)
    sample_weights = np.asarray(
        [np.bincount(path, minlength=n) for path in bootstrap_indices], dtype=np.float64
    )
    boot_mean = sample_weights @ centered / n
    boot_t = np.divide(boot_mean, se, out=np.zeros_like(boot_mean), where=valid)
    rw_p = stepdown(t, boot_t, valid)

    spa_se = _stationary_sd(centered) / np.sqrt(n)
    spa_valid = spa_se > 0
    spa_t = np.divide(mean, spa_se, out=np.full_like(mean, -np.inf), where=spa_valid)
    best = int(np.argmax(spa_t))
    spa_p = 1.0
    if spa_t[best] > 0:
        cutoff = -np.sqrt(2 * np.log(np.log(n)))
        # Keep truly inferior rules under their estimated alternative; recenter the rest.
        null_mean = np.where(spa_t < cutoff, mean, 0)
        spa_draw = (boot_mean[:, spa_valid] + null_mean[spa_valid]) / spa_se[spa_valid]
        spa_max = np.maximum(0, spa_draw.max(axis=1))
        spa_p = float((1 + np.count_nonzero(spa_max >= spa_t[best])) / (1 + BOOTSTRAPS))
    return Tests(
        t=t,
        rw_p=rw_p,
        rw_reject=rw_p <= RW_ALPHA,
        q_bh=q,
        mde_daily_bp=2 * sd / np.sqrt(VALIDATION_SESSIONS),
        spa_p=spa_p,
        spa_best=best,
    )
