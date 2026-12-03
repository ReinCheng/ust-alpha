"""Daily nominal Treasury curves from Federal Reserve staff.

Timing and coverage conventions are in ``research/data_reports/gsw_curve.md``.
"""

import csv
from math import isfinite
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.config import DATA_DIR

GSW_PATH: Final = DATA_DIR / "curves" / "feds200628.csv"
# The Fed usually posts a weekly update on Tuesday through the prior Friday.
# https://www.federalreserve.gov/data/nominal-yield-curve.htm, checked 2026-12-03.
PUBLICATION_LAG_WEEKDAYS: Final = 10
_ZERO_COLUMNS = tuple(f"SVENY{year:02d}" for year in range(1, 31))
_PAR_COLUMNS = tuple(f"SVENPY{year:02d}" for year in range(1, 31))
_PARAMETER_COLUMNS = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
_NUMERIC_COLUMNS = (*_ZERO_COLUMNS, *_PAR_COLUMNS, *_PARAMETER_COLUMNS)
_CSV_COLUMNS = ("DATE", *_NUMERIC_COLUMNS)


def load_gsw_curve(path: Path = GSW_PATH) -> pd.DataFrame:
    """Load the Fed CSV as one row per observation date, ascending.

    Args:
        path: Local Federal Reserve nominal yield-curve CSV.

    Returns:
        A frame with UTC midnight ``date``, continuously compounded zero yields and
        coupon-equivalent par yields in percent, betas in percent, taus in years,
        and ``available_at`` at UTC midnight ten weekdays later. The weekday count
        includes weekday holidays. Missing values stay NaN.

    Raises:
        ValueError: Required headers or observations are absent, or dates are invalid.

    Use rows with ``available_at <= decision_at`` at a decision time. The lag
    approximates publication timing. The latest file can revise historical values.
    """
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        header = next((row for row in rows if row and row[0].strip().upper() == "DATE"), None)
        if header is None:
            msg = f"GSW CSV is missing a Date header: {path}"
            raise ValueError(msg)
        columns = [column.strip().upper() for column in header]
        if missing := set(_CSV_COLUMNS).difference(columns):
            msg = f"GSW CSV is missing columns {sorted(missing)}: {path}"
            raise ValueError(msg)
        frame = pd.read_csv(
            source,
            header=None,
            names=columns,
            usecols=_CSV_COLUMNS,
            dtype={**dict.fromkeys(_NUMERIC_COLUMNS, "float64"), "DATE": "str"},
        )
    if frame.empty:
        msg = f"GSW CSV has no observations: {path}"
        raise ValueError(msg)

    dates = pd.to_datetime(frame["DATE"], format="%Y-%m-%d", utc=True)
    if dates.isna().any() or dates.duplicated().any():
        msg = f"GSW CSV observation dates must be present and unique: {path}"
        raise ValueError(msg)
    return (
        frame.rename(columns={"DATE": "date"})
        .loc[:, ["date", *_NUMERIC_COLUMNS]]
        .assign(date=dates, available_at=dates + pd.offsets.BDay(PUBLICATION_LAG_WEEKDAYS))
        .sort_values("date", ignore_index=True)
    )


def _loadings(
    maturity_years: float, tau_years: NDArray[np.float64]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    tau = np.where((tau_years > 0) & np.isfinite(tau_years), tau_years, np.nan)
    with np.errstate(over="ignore"):
        scaled_maturity = maturity_years / tau
    decay = np.exp(-scaled_maturity)
    slope = np.divide(
        -np.expm1(-scaled_maturity),
        scaled_maturity,
        out=np.ones_like(tau),
        where=scaled_maturity != 0,
    )
    return slope, slope - decay


def zero_yield(frame: pd.DataFrame, maturity_years: float) -> pd.Series:
    """Evaluate the Svensson zero yield in continuously compounded percent.

    Args:
        frame: Rows containing BETA0 through BETA3 and TAU1 and TAU2.
        maturity_years: Finite nonnegative maturity in years. Zero uses the short-rate limit.

    Returns:
        An index-aligned Series using each row's fit, usable from that row's
        ``available_at``. Missing or invalid active decay parameters produce NaN.
        Maturities beyond the fitted range are extrapolations.

    Raises:
        ValueError: Maturity is negative or nonfinite.

    See Gürkaynak, Sack and Wright (2007), equation (22) in FEDS 2006-28.
    """
    if not isfinite(maturity_years) or maturity_years < 0:
        msg = "maturity_years must be finite and nonnegative"
        raise ValueError(msg)
    parameters = frame.loc[:, list(_PARAMETER_COLUMNS)].to_numpy(dtype=np.float64, na_value=np.nan)
    beta0, beta1, beta2, beta3, tau1, tau2 = parameters.T
    slope, first_hump = _loadings(maturity_years, tau1)
    # Nelson-Siegel fits set BETA3 to zero and can use a placeholder for TAU2.
    _, second_hump = _loadings(maturity_years, np.where(beta3 == 0, 1.0, tau2))
    return pd.Series(
        beta0 + beta1 * slope + beta2 * first_hump + beta3 * second_hump,
        index=frame.index,
        name="zero_yield_pct",
    )


def carry_rolldown_bp(
    frame: pd.DataFrame, maturity_years: float, horizon_months: float
) -> pd.Series:
    """Compute net carry plus roll-down for a long zero in yield-equivalent bp.

    Args:
        frame: Rows containing the Svensson parameters used by ``zero_yield``.
        maturity_years: Initial maturity T in years.
        horizon_months: Positive holding period in months, up to the initial maturity.

    Returns:
        An index-aligned Series, usable from each row's ``available_at``. With
        h = horizon_months / 12 and percent zero yield y, the value is
        100 * [h * (y(T) - y(h)) + (T - h) * (y(T) - y(T - h))] / T.
        All three yields come from the same row. The unchanged-curve scenario
        uses y(h) as the financing rate and scales log carry by initial duration T.

    Raises:
        ValueError: Maturity or horizon falls outside the supported range.

    See Koijen et al. (2018), sections 2.5 and 2.6, https://doi.org/10.1016/j.jfineco.2017.11.002.
    """
    horizon_years = horizon_months / 12
    if not isfinite(maturity_years) or not 0 < horizon_years <= maturity_years:
        msg = "horizon_months must be positive and within a finite maturity_years"
        raise ValueError(msg)
    remaining_years = maturity_years - horizon_years
    initial_pct = zero_yield(frame, maturity_years)
    funding_pct = zero_yield(frame, horizon_years)
    rolled_pct = zero_yield(frame, remaining_years)
    carry_bp = 100 * (horizon_years / maturity_years) * (initial_pct - funding_pct)
    rolldown_bp = 100 * (remaining_years / maturity_years) * (initial_pct - rolled_pct)
    return (carry_bp + rolldown_bp).rename("carry_rolldown_bp")
