"""Version-1 book of BOOK section 3: equal risk, shrunk correlation, 20% risk cap.

Inputs are the admitted sleeves' daily net streams (yield bp per USD 3k DV01 unit, NaN where a
sleeve has no coverage). Each sleeve's weight starts inversely proportional to its daily standard
deviation (the caller chooses the span: development only when the book is scored on validation);
the shrunk correlation turns weights into risk shares; weights of sleeves above the cap are cut
until no sleeve carries more than ``cap`` of book risk (feasible only with at least ``1 / cap``
sleeves). Weights are reported summing to one, so the book's P&L is in yield bp per USD 3k DV01
unit of total allocation; scaling to a target daily sd multiplies P&L and leaves Sharpe unchanged.
No expected-return input is used.

Ledger v1.1 (2026-12-07, ``research/book/review_agy/REVIEW.md`` F4): the correlation is shrunk with
the Schafer-Strimmer (2005) estimator, whose target (zero correlation) and intensity use the
off-diagonal terms only. Ledoit-Wolf on standardised columns let the diagonal's fourth-moment
noise (large for sparse event sleeves) set the intensity and wiped out real correlations.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.book.ledger import Span, nw_t

type FloatArray = npt.NDArray[np.float64]


def ledoit_wolf(x: npt.ArrayLike) -> tuple[FloatArray, float]:
    """Ledoit-Wolf (2004) shrinkage of the sample covariance towards a scaled identity.

    Kept for raw covariances; the book's correlation uses ``schafer_strimmer_correlation``.
    ``x`` is T x N; columns are demeaned here. Returns the shrunk covariance (divisor T, as in the
    paper) and the shrinkage intensity in [0, 1].
    """
    data = np.asarray(x, dtype=float)
    if data.ndim != 2 or data.shape[0] < 2 or not np.isfinite(data).all():
        msg = "ledoit_wolf needs a finite T x N array with T >= 2"
        raise ValueError(msg)
    t, n = data.shape
    centred = data - data.mean(axis=0)
    sample = centred.T @ centred / t
    mu = float(np.trace(sample)) / n
    target = mu * np.eye(n)
    delta = float(((sample - target) ** 2).sum()) / n
    if delta == 0:
        return sample, 0.0
    squares = centred**2
    beta_bar = float((squares.T @ squares).sum() / t - (sample**2).sum()) / (n * t)
    shrinkage = min(max(beta_bar, 0.0), delta) / delta
    return shrinkage * target + (1 - shrinkage) * sample, shrinkage


def schafer_strimmer_correlation(x: npt.ArrayLike) -> tuple[FloatArray, float]:
    """Correlation shrunk towards zero off the diagonal (Schafer and Strimmer 2005, target D).

    ``x`` is T x N. With columns standardised by their sample mean and sd (divisor T - 1),
    w_kij = x_ki x_kj, wbar_ij = mean_k w_kij and r_ij = T / (T - 1) wbar_ij (the sample
    correlation). The estimated variance of r_ij is
        Var(r_ij) = T / (T - 1)^3 * sum_k (w_kij - wbar_ij)^2,
    and the intensity is
        lambda = sum_{i != j} Var(r_ij) / sum_{i != j} r_ij^2, clipped to [0, 1]
    (1 when every r_ij is zero). The shrunk matrix keeps a unit diagonal and has off-diagonal
    (1 - lambda) r_ij. Only off-diagonal terms enter: the diagonal of a correlation matrix is
    exactly one and carries no estimation error. Returns (correlation, lambda).
    """
    data = np.asarray(x, dtype=float)
    if data.ndim != 2 or data.shape[0] < 3 or data.shape[1] < 2 or not np.isfinite(data).all():
        msg = "schafer_strimmer_correlation needs a finite T x N array with T >= 3 and N >= 2"
        raise ValueError(msg)
    t, n = data.shape
    sd = data.std(axis=0, ddof=1)
    if not (sd > 0).all():
        msg = "every column needs positive variance"
        raise ValueError(msg)
    z = (data - data.mean(axis=0)) / sd
    w = z[:, :, None] * z[:, None, :]  # T x N x N
    w_bar = w.mean(axis=0)
    r = t / (t - 1) * w_bar
    var_r = t / (t - 1) ** 3 * ((w - w_bar) ** 2).sum(axis=0)
    off = ~np.eye(n, dtype=bool)
    denominator = float((r[off] ** 2).sum())
    shrinkage = (
        1.0 if denominator == 0 else min(max(float(var_r[off].sum()) / denominator, 0.0), 1.0)
    )
    corr = np.where(off, (1.0 - shrinkage) * r, 1.0)
    return np.asarray(corr, dtype=np.float64), shrinkage


def shrunk_correlation(wide: pd.DataFrame) -> tuple[pd.DataFrame, float, int]:
    """Schafer-Strimmer shrunk correlation of the sleeves on dates where every sleeve is covered.

    Returns (correlation, shrinkage intensity, number of shared sessions).
    """
    rows = wide.dropna()
    if len(rows) < 2 * len(wide.columns) or len(rows) < 30:
        msg = f"too few sessions shared by every sleeve ({len(rows)}) for a covariance"
        raise ValueError(msg)
    if not (rows.std(ddof=1) > 0).all():
        msg = "every sleeve needs positive variance on the shared sessions"
        raise ValueError(msg)
    corr, shrinkage = schafer_strimmer_correlation(rows.to_numpy(dtype=np.float64))
    return pd.DataFrame(corr, index=wide.columns, columns=wide.columns), shrinkage, len(rows)


def risk_shares(weights: FloatArray, cov: FloatArray) -> FloatArray:
    """Euler risk contributions w_i (C w)_i / (w' C w); they sum to one."""
    marginal = cov @ weights
    total = float(weights @ marginal)
    if total <= 0:
        msg = "book variance must be positive"
        raise ValueError(msg)
    return np.asarray(weights * marginal / total, dtype=float)


@dataclass(frozen=True, slots=True, kw_only=True)
class Weights:
    """Unit-sum sleeve weights and their risk shares under the shrunk covariance."""

    weights: pd.Series[float]
    risk_share: pd.Series[float]
    cap: float
    cap_feasible: bool
    cap_binding: bool


def equal_risk_weights(
    sd: pd.Series[float], corr: pd.DataFrame, *, cap: float = 0.20, max_iter: int = 10_000
) -> Weights:
    """Weights inversely proportional to ``sd``, then capped at ``cap`` of book risk.

    The cap is applied by shrinking the weight of every sleeve above it by sqrt(cap / share) and
    renormalising, until no share exceeds the cap. With fewer than ``1 / cap`` sleeves the cap
    cannot hold for every sleeve; the uncapped weights are returned with ``cap_feasible`` False.
    """
    if sd.empty or not sd.index.equals(corr.index) or not corr.index.equals(corr.columns):
        msg = "sd and the correlation matrix must name the same sleeves in the same order"
        raise ValueError(msg)
    if not (np.isfinite(sd) & sd.gt(0)).all():
        msg = "every sleeve needs a positive finite sd"
        raise ValueError(msg)
    vol: FloatArray = np.asarray(sd.to_numpy(dtype=np.float64), dtype=np.float64)
    cov: FloatArray = corr.to_numpy(dtype=np.float64) * np.outer(vol, vol)
    w: FloatArray = np.asarray(1.0 / vol, dtype=np.float64)
    w /= w.sum()
    feasible = len(sd) * cap >= 1.0 - 1e-12
    binding = False
    if feasible:
        for _ in range(max_iter):
            shares = risk_shares(w, cov)
            over = shares > cap + 1e-9
            if not over.any():
                break
            binding = True
            w = np.where(over, w * np.sqrt(cap / shares), w).astype(np.float64)
            w /= w.sum()
        else:
            msg = "risk-cap iteration did not converge"
            raise RuntimeError(msg)
    shares = risk_shares(w, cov)
    return Weights(
        weights=pd.Series(w, index=sd.index, name="weight"),
        risk_share=pd.Series(shares, index=sd.index, name="risk_share"),
        cap=cap,
        cap_feasible=feasible,
        cap_binding=binding,
    )


def book_pnl(
    wide: pd.DataFrame, weights: pd.Series[float], *, all_covered: bool = False
) -> pd.Series[float]:
    """Weighted daily net of the book on sessions where at least one sleeve is covered.

    A sleeve without coverage on a date is flat (zero) in the book that day. With
    ``all_covered`` only sessions on which every sleeve is covered are kept.
    """
    columns = weights.index.to_list()
    sub = wide.loc[:, columns]
    covered = sub.notna().all(axis=1) if all_covered else sub.notna().any(axis=1)
    values = sub.loc[covered].fillna(0.0).to_numpy(dtype=np.float64) @ weights.to_numpy(
        dtype=np.float64
    )
    return pd.Series(values, index=sub.index[covered], name="book_net_bp", dtype=float)


@dataclass(frozen=True, slots=True, kw_only=True)
class BookStats:
    """Daily statistics of the book in one window (yield bp per USD 3k DV01 unit)."""

    sessions: int
    mean_bp: float
    sd_bp: float
    sharpe: float
    nw_t: float
    worst_day_bp: float


def book_stats(pnl: pd.Series[float]) -> BookStats:
    """Sessions, mean, sd, sqrt(252) Sharpe, NW t and worst day of a daily book series."""
    v = pnl.dropna().to_numpy(dtype=float)
    if len(v) < 2:
        return BookStats(
            sessions=len(v),
            mean_bp=math.nan,
            sd_bp=math.nan,
            sharpe=math.nan,
            nw_t=math.nan,
            worst_day_bp=math.nan,
        )
    sd = float(v.std(ddof=1))
    return BookStats(
        sessions=len(v),
        mean_bp=float(v.mean()),
        sd_bp=sd,
        sharpe=float(v.mean()) / sd * math.sqrt(252) if sd > 0 else math.nan,
        nw_t=nw_t(v),
        worst_day_bp=float(v.min()),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """One version-1 book: weights, shrinkage and window statistics.

    ``stats`` covers every session on which at least one sleeve is covered (union);
    ``stats_all_covered`` only the sessions on which every sleeve is covered.
    """

    sleeves: tuple[str, ...]
    weights: Weights
    shrinkage: float
    shared_sessions: int
    stats: dict[str, BookStats]
    stats_all_covered: dict[str, BookStats]
    pnl: pd.Series[float]


def _inside(index: pd.Index[date], span: Span) -> npt.NDArray[np.bool_]:
    days = pd.Index(index)
    return np.asarray((days >= span[0]) & (days <= span[1]), dtype=bool)


def _window(pnl: pd.Series[float], span: Span) -> pd.Series[float]:
    return pnl[_inside(pnl.index, span)]


def build_book(
    wide: pd.DataFrame,
    sd: pd.Series[float],
    windows: Mapping[str, Span],
    *,
    cap: float = 0.20,
    corr_span: Span | None = None,
) -> Book:
    """Weights, book P&L and per-window statistics for the sleeves in ``wide``'s columns.

    ``sd`` is each sleeve's daily sd on the span the caller fits weights on; ``corr_span``
    restricts the correlation estimate to that span (all rows when None); ``windows`` maps a book
    window name to its calendar span.
    """
    names = tuple(str(c) for c in wide.columns)
    if len(names) == 1:
        corr, shrinkage, shared = (
            pd.DataFrame([[1.0]], index=list(names), columns=list(names)),
            0.0,
            0,
        )
    else:
        fit = wide if corr_span is None else wide.loc[_inside(wide.index, corr_span)]
        corr, shrinkage, shared = shrunk_correlation(fit)
    weights = equal_risk_weights(sd.loc[list(names)], corr, cap=cap)
    pnl = book_pnl(wide, weights.weights)
    both = book_pnl(wide, weights.weights, all_covered=True)
    return Book(
        sleeves=names,
        weights=weights,
        shrinkage=shrinkage,
        shared_sessions=shared,
        stats={name: book_stats(_window(pnl, span)) for name, span in windows.items()},
        stats_all_covered={name: book_stats(_window(both, span)) for name, span in windows.items()},
        pnl=pnl,
    )


def leave_one_out(
    wide: pd.DataFrame,
    sd: pd.Series[float],
    windows: Mapping[str, Span],
    *,
    cap: float = 0.20,
    corr_span: Span | None = None,
) -> dict[str, Book]:
    """The book rebuilt without each sleeve in turn (weights refitted on the rest)."""
    out: dict[str, Book] = {}
    for name in wide.columns:
        rest = wide.drop(columns=name)
        if rest.shape[1] == 0:
            continue
        out[str(name)] = build_book(
            rest, sd.drop(index=name), windows, cap=cap, corr_span=corr_span
        )
    return out


def shared_contract_sessions(
    active: pd.DataFrame, contracts: Mapping[str, Sequence[str]]
) -> dict[tuple[str, str], int]:
    """Sessions on which two sleeves trading a common root are both active (netting candidates).

    ``active`` is a boolean sessions x sleeves frame; ``contracts`` lists each sleeve's roots.
    Minute positions are not used, so this counts session overlaps only.
    """
    names = [str(c) for c in active.columns]
    out: dict[tuple[str, str], int] = {}
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            if not set(contracts.get(a, ())) & set(contracts.get(b, ())):
                continue
            both = active[a].fillna(False).astype(bool) & active[b].fillna(False).astype(bool)
            out[a, b] = int(both.sum())
    return out


def calendar_windows(first: date, split: date, last: date) -> dict[str, Span]:
    """Book development (first..day before split) and validation (split..last) spans."""
    if not first < split <= last:
        msg = "book windows must be ordered"
        raise ValueError(msg)
    return {
        "development": (first, date.fromordinal(split.toordinal() - 1)),
        "validation": (split, last),
    }
