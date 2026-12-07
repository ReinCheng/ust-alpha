"""Causal covariance PCA of daily Treasury futures yield changes."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.data.gsw import load_gsw_curve
from ustalpha.risk.dv01 import FUTURES_ROOTS, futures_dv01_bp_series, futures_yield_change_bp

_NY = ZoneInfo("America/New_York")
_COMPONENTS = ("PC1", "PC2")
_MARK_COLUMNS = ("root", "contract", "is_front", "close_px")


def _utc_index(index: pd.Index) -> pd.DatetimeIndex:
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != "UTC" or index.hasnans:
        msg = "Use a valid UTC DatetimeIndex"
        raise ValueError(msg)
    return index


def _ordered_roots(roots: Sequence[str]) -> tuple[str, ...]:
    ordered = tuple(root for root in FUTURES_ROOTS if root in roots)
    if len(ordered) < 2 or len(ordered) != len(roots):
        msg = f"Specify at least two unique roots drawn from {FUTURES_ROOTS}"
        raise ValueError(msg)
    return ordered


def daily_yield_changes_bp(
    marks: pd.DataFrame, roots: Sequence[str], *, curve: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Build 15:00 New York to 15:00 New York yield changes in bp.

    Index marks by the UTC 15:00 deadline, including same-session fallback marks. Supply
    `root`, `contract` (unique dated-contract key), `is_front`, and `close_px` (points per
    100). Include incoming contract marks for roll stitching. The grid uses sessions with
    a front mark in every root. Each step uses the ending session's front and its mark on the
    previous grid session, with DV01 from that start session. Missing same-contract marks
    leave NaN. A skipped grid session is bridged only within the same dated contract.
    """
    ordered = _ordered_roots(roots)
    mark_at = _utc_index(marks.index).tz_convert(_NY).tz_localize(None)
    if not (mark_at == mark_at.normalize() + pd.Timedelta(hours=15)).all():
        msg = "Daily mark timestamps must be 15:00 America/New_York"
        raise ValueError(msg)
    tape = marks.loc[marks["root"].isin(ordered), list(_MARK_COLUMNS)].rename_axis("mark_at")
    if (
        tape.isna().any().any()
        or not (np.isfinite(tape["close_px"]) & tape["close_px"].gt(0)).all()
    ):
        msg = "Daily marks require dated contracts, front flags and finite positive prices"
        raise ValueError(msg)
    front = tape.loc[tape["is_front"]].reset_index()
    if front.duplicated(["mark_at", "root"]).any():
        msg = "Daily marks must have a unique front contract per root and deadline"
        raise ValueError(msg)
    observed = front.groupby("mark_at").size()
    grid = _utc_index(observed.index[observed.eq(len(ordered))])
    if len(grid) < 2:
        return pd.DataFrame(np.nan, index=grid, columns=list(ordered))

    prior = pd.Series(grid[:-1], index=grid[1:], name="start_at")
    starts = tape.reset_index().rename(columns={"mark_at": "start_at", "close_px": "start_px"})
    matched = front.join(prior, on="mark_at", how="inner").merge(
        starts[["start_at", "root", "contract", "start_px"]],
        on=["start_at", "root", "contract"],
        how="left",
        validate="one_to_one",
    )
    snapshot = load_gsw_curve() if curve is None else curve
    start_days = list(grid[:-1].tz_convert(_NY).date)
    changes = {}
    for root in ordered:
        rows = matched.loc[matched["root"].eq(root)].sort_values("mark_at")
        dv01 = futures_dv01_bp_series(root, start_days, curve=snapshot)
        changes[root] = futures_yield_change_bp(rows["start_px"], rows["close_px"], dv01)
    return pd.DataFrame(changes, index=grid[1:]).reindex(grid)


@dataclass(frozen=True, slots=True, kw_only=True)
class CurvePCA:
    """UTC-aligned loadings and trailing-sample variance shares from `rolling_pca`."""

    loadings: pd.DataFrame
    variance_share: pd.DataFrame

    def loadings_at(self, at: pd.Timestamp) -> pd.DataFrame:
        """Return the latest known loading matrix (roots by PCs) at a UTC decision time."""
        at_index = _utc_index(pd.DatetimeIndex([at]))
        row = self.loadings.reindex(at_index, method="ffill").iloc[0]
        roots = row.index.get_level_values("root").unique()
        return pd.DataFrame(row.to_numpy().reshape(-1, 2), index=roots, columns=list(_COMPONENTS))


def _covariance_pcs(
    changes_bp: NDArray[np.float64],
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    covariance_bp2 = np.cov(changes_bp, rowvar=False)
    eigenvalues, eigenvectors = np.linalg.eigh(covariance_bp2)
    values = eigenvalues[::-1]
    loadings = eigenvectors[:, ::-1][:, :2].copy()
    loadings[:, 0] *= np.sign(loadings[:, 0].sum())
    loadings[:, 1] *= np.sign(loadings[-1, 1])
    tol = np.finfo(float).eps * len(values) * values[0]
    second_gap = values[1] if len(values) == 2 else values[1] - values[2]
    if (
        values[0] - values[1] <= tol
        or second_gap <= tol
        or (loadings[:, 0] <= 0).any()
        or loadings[-1, 1] <= 0
    ):
        # A sign flip cannot turn a mixed-sign first eigenvector into a level factor.
        return np.full_like(loadings, np.nan), np.full(2, np.nan)
    return loadings, values[:2] / values.sum()


def rolling_pca(yield_changes_bp: pd.DataFrame, *, window: int = 250) -> CurvePCA:
    """Fit covariance PCs once per New York month from prior daily changes in yield bp.

    Rows are sorted, unique UTC daily mark timestamps and columns are supported roots.
    Refit at the first row of a month using the last `window` complete observations
    strictly before that row. Loadings have unit Euclidean norm. PC1 must be positive
    at every root and PC2 positive at the longest root. Months with insufficient data,
    mixed-sign PC1 or unidentified PCs have missing loadings and variance shares.
    """
    index = _utc_index(yield_changes_bp.index)
    roots = _ordered_roots(list(yield_changes_bp.columns))
    if not index.is_monotonic_increasing or index.has_duplicates or window <= len(roots):
        msg = "Use sorted unique marks and a PCA window larger than the root count"
        raise ValueError(msg)
    values = yield_changes_bp.loc[:, list(roots)].to_numpy(dtype=np.float64)
    if np.isinf(values).any():
        msg = "Yield changes must be finite or NaN"
        raise ValueError(msg)
    complete = np.flatnonzero(np.isfinite(values).all(axis=1))
    loadings = np.full((len(index), len(roots), len(_COMPONENTS)), np.nan)
    shares = np.full((len(index), len(_COMPONENTS)), np.nan)
    local = index.tz_convert(_NY)
    months = np.asarray(local.year * 12 + local.month)
    boundaries = [0, *(np.flatnonzero(months[:-1] != months[1:]) + 1), len(index)]
    for start, stop in pairwise(boundaries):
        last = int(complete.searchsorted(start))
        if last >= window:
            basis, fraction = _covariance_pcs(values[complete[last - window : last]])
            loadings[start:stop] = basis
            shares[start:stop] = fraction
    columns = pd.MultiIndex.from_product([roots, _COMPONENTS], names=["root", "component"])
    return CurvePCA(
        loadings=pd.DataFrame(
            loadings.reshape(len(index), len(columns)), index=index, columns=columns
        ),
        variance_share=pd.DataFrame(shares, index=index, columns=list(_COMPONENTS)),
    )


def _project(
    yield_values: pd.DataFrame, pca: CurvePCA, asof: pd.DatetimeIndex
) -> NDArray[np.float64]:
    roots = list(pca.loadings.columns.get_level_values("root").unique())
    values = yield_values.loc[:, roots].to_numpy(dtype=np.float64)
    basis = pca.loadings.reindex(asof, method="ffill").to_numpy(dtype=np.float64)
    return np.asarray(
        np.einsum("ij,ijk->ik", values, basis.reshape(len(asof), len(roots), 2)), dtype=np.float64
    )


def factor_returns(
    yield_changes_bp: pd.DataFrame, pca: CurvePCA, *, entered_at: pd.DatetimeIndex | None = None
) -> pd.DataFrame:
    """Project realized yield changes onto known loadings, in bp per unit-norm PC.

    Each UTC row is the end of the return interval. Default to the loadings at that
    daily mark, which are fitted from earlier returns. For longer or intraday holding
    windows pass each UTC entry time to freeze the latest available basis at entry.
    Changes are projected without subtracting a training mean.
    """
    exits = _utc_index(yield_changes_bp.index)
    asof = exits if entered_at is None else _utc_index(entered_at)
    if len(exits) != len(asof) or (asof > exits).any():
        msg = "Each holding window requires an entry time no later than its exit"
        raise ValueError(msg)
    factors = _project(yield_changes_bp, pca, asof)
    return pd.DataFrame(factors, index=exits, columns=["pc1_bp", "pc2_bp"])


def position_exposures(positions_dv01: pd.DataFrame, pca: CurvePCA) -> pd.DataFrame:
    """Project signed positions onto the decision-time PCs.

    Rows are UTC decision timestamps and columns are PCA roots. Use positive DV01
    for a long and zero for an unheld root. Returns give P&L per positive factor bp
    in the original DV01 currency or P&L units. An unavailable basis gives NaN.
    """
    decisions = _utc_index(positions_dv01.index)
    factors = -_project(positions_dv01, pca, decisions)
    return pd.DataFrame(factors, index=decisions, columns=["position_pc1", "position_pc2"])


def hedge_weights(
    loadings: pd.DataFrame,
    base_dv01: pd.Series,
    *,
    anchor: str,
    neutralize: Literal[1, 2] = 1,
) -> pd.Series:
    """Return signed DV01 weights neutral to PC1 or PC1 and PC2.

    Use a roots-by-PC matrix available at the decision (see `CurvePCA.loadings_at`).
    Hold the anchor DV01 fixed and choose the minimum Euclidean adjustment to the
    other legs' input weights, in the same DV01 units. A nonzero anchor on a
    two-leg pair generally supports PC1 neutrality only. Rank-deficient hedge
    systems and missing loadings raise ValueError.
    """
    if neutralize not in (1, 2) or not base_dv01.index.is_unique:
        msg = "Use unique hedge legs and request one or two components"
        raise ValueError(msg)
    if anchor not in base_dv01.index or base_dv01.loc[anchor] == 0:
        msg = "The anchor must be a leg with nonzero DV01"
        raise ValueError(msg)
    components = list(_COMPONENTS[:neutralize])
    local = loadings.reindex(index=base_dv01.index, columns=components).to_numpy(dtype=np.float64)
    original = base_dv01.to_numpy(dtype=np.float64, copy=True)
    hedge_legs = np.asarray(base_dv01.index != anchor)
    if not np.isfinite(local).all() or not np.isfinite(original).all():
        msg = "Hedge weights require finite current loadings and base DV01s"
        raise ValueError(msg)
    adjustment, _, rank, _ = np.linalg.lstsq(local[hedge_legs].T, -(original @ local), rcond=None)
    if rank < neutralize:
        msg = "Insufficient independent hedge legs for the requested PCA neutrality"
        raise ValueError(msg)
    original[hedge_legs] += adjustment
    return pd.Series(original, index=base_dv01.index, name="hedged_dv01")
