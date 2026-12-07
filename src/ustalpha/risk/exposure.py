"""Rolling exposure of a realized P&L series to level and slope returns."""

import numpy as np
import pandas as pd


def rolling_exposure(holds: pd.DataFrame, *, window: int, min_observations: int) -> pd.DataFrame:
    """Estimate rolling betas and calculate residual P&L, in the input P&L units.

    Index holds by sorted UTC exit timestamps (ties allowed). Required columns are UTC
    `entry_at`, `net_bp`, `pc1_bp` and `pc2_bp`. Fit one- and two-factor regressions
    with intercepts on up to `window` complete observations with exits strictly before
    the current entry. Betas are P&L bp per factor bp. Remove only fitted slope terms.
    Incomplete holds, insufficient history and unidentified fits produce NaN estimates.
    """
    exits = holds.index
    entries = pd.DatetimeIndex(holds["entry_at"])
    if (
        not isinstance(exits, pd.DatetimeIndex)
        or str(exits.tz) != "UTC"
        or str(entries.tz) != "UTC"
        or exits.hasnans
        or entries.hasnans
        or not exits.is_monotonic_increasing
        or (entries >= exits).any()
    ):
        msg = "Use sorted UTC exits and strictly earlier UTC entries"
        raise ValueError(msg)
    if not 4 <= min_observations <= window:
        msg = "Require at least four observations and a window no shorter than the minimum"
        raise ValueError(msg)

    values = holds[["net_bp", "pc1_bp", "pc2_bp"]].to_numpy(dtype=np.float64)
    matched = np.flatnonzero(np.isfinite(values).all(axis=1))
    history_ends = exits[matched].searchsorted(entries[matched], side="left")
    betas = np.full((len(exits), 3), np.nan)
    for row, stop in zip(matched, history_ends, strict=True):
        history = values[matched[max(0, stop - window) : stop]]
        if len(history) < min_observations:
            continue
        centered = history - history.mean(axis=0)
        design = centered[:, 1:]
        response = centered[:, 0]
        level = design[:, 0]
        level_sum_squares = level @ level
        if level_sum_squares > 0:
            betas[row, 0] = (level @ response) / level_sum_squares
        joint, _, rank, _ = np.linalg.lstsq(design, response, rcond=None)
        if rank == 2:
            betas[row, 1:] = joint

    net, level, slope = values.T
    beta_level_only, beta_level, beta_slope = betas.T
    return pd.DataFrame(
        {
            "beta_pc1_only": beta_level_only,
            "beta_pc1": beta_level,
            "beta_pc2": beta_slope,
            "net_ex_pc1_bp": net - beta_level_only * level,
            "net_ex_pc12_bp": net - beta_level * level - beta_slope * slope,
        },
        index=exits,
    )
