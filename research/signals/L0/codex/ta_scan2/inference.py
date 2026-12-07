"""Daily Newey-West statistics, stationary bootstrap, Romano-Wolf, SPA and BH."""

from dataclasses import dataclass

import numpy as np
from market import Floats, Ints
from scipy.stats import false_discovery_control, norm

LAGS = 5
MEAN_BLOCK = 5
DRAWS = 2_000
SEED = 20261207
VALIDATION_SESSIONS = 4 * 252


@dataclass(frozen=True, slots=True, kw_only=True)
class Family:
    """One-sided daily statistics and adjusted probabilities in the input column order."""

    t: Floats
    rw: Floats
    q: Floats
    spa: float


def newey_west_se(values: Floats) -> Floats:
    """Return lag-5 Bartlett HAC standard errors of mean daily bp by column."""
    n = len(values)
    centered = values - values.mean(axis=0)
    variance = (centered**2).mean(axis=0)
    for lag in range(1, min(LAGS + 1, n)):
        covariance = np.sum(centered[lag:] * centered[:-lag], axis=0) / n
        variance += 2 * (1 - lag / (LAGS + 1)) * covariance
    return np.sqrt(np.maximum(0, variance) / n)


def nw_t(values: Floats) -> Floats:
    """Return signed lag-5 daily t statistics, with undefined columns as NaNs."""
    se = newey_west_se(values)
    return np.divide(values.mean(axis=0), se, where=se > 0, out=np.full_like(se, np.nan))


def stationary_indices(n: int, draws: int, seed: int) -> Ints:
    """Draw joint circular session paths with independent geometric restarts."""
    rng = np.random.default_rng(seed)
    indexes = rng.integers(0, n, size=(draws, n))
    restarts = rng.random((draws, n)) < 1 / MEAN_BLOCK
    for offset in range(1, n):
        indexes[:, offset] = np.where(
            restarts[:, offset], indexes[:, offset], (indexes[:, offset - 1] + 1) % n
        )
    return indexes


def rw_stepdown(observed: Floats, centered: Floats) -> Floats:
    """Return monotone one-sided max-t stepdown p-values for testable columns."""
    order = np.argsort(-observed, kind="stable")
    maxima = np.maximum.accumulate(centered[:, order[::-1]], axis=1)[:, ::-1]
    p = (1 + (maxima >= observed[order]).sum(axis=0)) / (1 + len(centered))
    results = np.empty_like(observed)
    results[order] = np.maximum.accumulate(p)
    return results


def family_test(daily_bp: Floats) -> Family:
    """Run the registered per-contract family tests on zero-filled daily net P&L."""
    t = nw_t(daily_bp)
    active = np.isfinite(t)
    rw = np.ones_like(t)
    q = np.ones_like(t)
    if not active.any():
        return Family(t=t, rw=rw, q=q, spa=1.0)
    p = np.ones_like(t)
    p[active] = norm.sf(t[active])
    q = np.asarray(false_discovery_control(p, method="bh"), dtype=np.float64)
    n = len(daily_bp)
    if n < 3:
        raise ValueError("family inference requires at least three development sessions")
    indexes = stationary_indices(n, DRAWS, SEED)
    counts = np.asarray([np.bincount(draw, minlength=n) for draw in indexes], dtype=np.float64)
    selected = daily_bp[:, active]
    centered = selected - selected.mean(axis=0)
    bootstrap_t = (counts @ centered) / (n * newey_west_se(selected))
    observed = t[active]
    rw[active] = rw_stepdown(observed, bootstrap_t)
    inferior = observed < -np.sqrt(2 * np.log(np.log(n)))
    consistent = bootstrap_t + np.where(inferior, observed, 0.0)
    spa_max = np.maximum(consistent.max(axis=1), 0)
    spa = (1 + np.count_nonzero(spa_max >= max(0.0, observed.max()))) / (DRAWS + 1)
    return Family(t=t, rw=rw, q=q, spa=spa)


def validation_mde(gross_bp: Floats, sessions: int) -> tuple[float | None, float | None]:
    """Project trade and daily MDE in bp over four years at the development trade rate."""
    if len(gross_bp) < 2:
        return None, None
    rate = len(gross_bp) / sessions
    per_trade = float(2 * gross_bp.std(ddof=1) / np.sqrt(rate * VALIDATION_SESSIONS))
    return per_trade, per_trade * rate
