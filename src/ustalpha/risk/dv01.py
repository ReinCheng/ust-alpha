"""Curve-based proxy for Treasury futures DV01, quoted per 100 of futures par.

The proxy uses the maturity bounds in the RISK-1 brief across the sample. See CME's
https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html
and the local grade summary in `research/data_reports/gsw_curve.md` (2026-12-03).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from ustalpha.data.gsw import load_gsw_curve

type SessionDate = date | str | pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class _DeliveryGrade:
    short_months: int
    long_months: int
    cf_rounding_months: int


_GRADES = {
    "ZT": _DeliveryGrade(short_months=21, long_months=24, cf_rounding_months=1),
    "ZF": _DeliveryGrade(short_months=50, long_months=63, cf_rounding_months=1),
    "ZN": _DeliveryGrade(short_months=78, long_months=96, cf_rounding_months=3),
    "TN": _DeliveryGrade(short_months=113, long_months=120, cf_rounding_months=3),
    "ZB": _DeliveryGrade(short_months=180, long_months=300, cf_rounding_months=3),
    "UB": _DeliveryGrade(short_months=300, long_months=360, cf_rounding_months=3),
}
FUTURES_ROOTS = tuple(_GRADES)
_NOTIONAL_COUPON = 0.06


def _par_columns(maturity_months: float) -> tuple[str, str, float]:
    years, fraction = divmod(maturity_months / 12, 1)
    lower = int(years)
    upper = lower + int(fraction > 0)
    return f"SVENPY{lower:02d}", f"SVENPY{upper:02d}", fraction


def _conversion_factor(
    coupon: NDArray[np.float64], maturity_months: NDArray[np.int64], rounding_months: int
) -> NDArray[np.float64]:
    years, months = np.divmod(maturity_months, 12)
    months = (months // rounding_months) * rounding_months
    stub_months = np.where(months < 7, months, months - 6)
    periods = 2 * years + (months >= 7)
    base = 1 + _NOTIONAL_COUPON / 2
    discount_to_coupon = base ** (-stub_months / 6)
    discount_at_maturity = base ** (-periods)
    accrued_coupon = (coupon / 2) * (1 - stub_months / 6)
    coupon_annuity = (coupon / _NOTIONAL_COUPON) * (1 - discount_at_maturity)
    return np.round(
        discount_to_coupon * (coupon / 2 + discount_at_maturity + coupon_annuity) - accrued_coupon,
        4,
    )


def _modified_duration(
    coupon: NDArray[np.float64], maturity_months: NDArray[np.int64], ytm: NDArray[np.float64]
) -> NDArray[np.float64]:
    # Cash flows per unit of par, backwards from maturity on a semiannual schedule.
    months_before_maturity = 6 * np.arange((int(maturity_months.max()) + 5) // 6)
    months_to_payment = maturity_months[:, None] - months_before_maturity
    periods = np.maximum(months_to_payment, 0) / 6
    cash = np.where(months_to_payment > 0, coupon[:, None] / 2, 0.0)
    cash[:, 0] += 1
    discount_base = 1 + ytm[:, None] / 2
    pv = cash * discount_base ** (-periods)
    duration = (pv * periods).sum(axis=1) / (2 * discount_base[:, 0] * pv.sum(axis=1))
    return np.asarray(duration, dtype=np.float64)


def futures_dv01_bp_series(
    root: str,
    session_dates: Sequence[SessionDate] | pd.DatetimeIndex,
    *,
    curve: pd.DataFrame | None = None,
) -> pd.Series:
    """Return price bp per yield bp (per 100 of par) for each CME session label.

    Session labels are dates or UTC-midnight timestamps. The last nonempty GSW curve date
    strictly before each label is used under the RISK-1 next-session availability assumption.
    Pass a parsed GSW curve to reuse it across roots, or read the configured local snapshot.
    An unavailable prior curve or a missing required tenor on the selected row raises.

    The par yield at the basket midpoint selects the short endpoint at or below 6% and
    the long endpoint above it. Interpolate linearly in the published par tenors at the
    selected endpoint. That yield, floored at zero, also supplies the synthetic coupon.
    Divide semiannual modified duration by the rounded CME conversion factor. Treat the CTD
    dirty price as par for this normalization and the delivery-month term as its valuation term.
    """
    if root not in _GRADES:
        msg = f"Unsupported Treasury futures root {root!r}. Use one of {FUTURES_ROOTS}."
        raise ValueError(msg)
    days = pd.DatetimeIndex(pd.to_datetime(pd.Index(session_dates), utc=True)).rename(
        "session_date"
    )
    if days.hasnans or not days.equals(days.normalize()):
        msg = "session_dates must be valid calendar dates or UTC-midnight labels"
        raise ValueError(msg)
    if days.empty:
        return pd.Series(index=days, name="dv01_bp", dtype=float)

    grade = _GRADES[root]
    midpoint_months = (grade.short_months + grade.long_months) / 2
    terms = (grade.short_months, midpoint_months, grade.long_months)
    tenors = [_par_columns(months) for months in terms]
    columns = sorted({column for lo, hi, _ in tenors for column in (lo, hi)})
    snapshot = load_gsw_curve() if curve is None else curve
    # The Fed CSV includes dated rows with an empty curve (e.g. holidays).
    source = snapshot.set_index("date").loc[:, columns].dropna(how="all").sort_index()
    if not isinstance(source.index, pd.DatetimeIndex) or str(source.index.tz) != "UTC":
        msg = "curve date must contain UTC-midnight observation labels"
        raise ValueError(msg)
    if source.index.has_duplicates or not source.index.equals(source.index.normalize()):
        msg = "curve dates must be unique UTC-midnight observation labels"
        raise ValueError(msg)
    ix = source.index.searchsorted(days, side="left") - 1
    if (ix < 0).any():
        msg = f"No prior GSW par curve for {root} session {days[ix < 0][0].date()}"
        raise ValueError(msg)
    known = source.iloc[ix]
    short, middle, long = [
        (known[lo].to_numpy(float) * (1 - frac) + known[hi].to_numpy(float) * frac) / 100
        for lo, hi, frac in tenors
    ]
    use_long = middle > _NOTIONAL_COUPON
    maturity_months = np.where(use_long, grade.long_months, grade.short_months).astype(np.int64)
    ytm = np.where(use_long, long, short)
    if not (np.isfinite(middle) & np.isfinite(ytm) & (ytm > -2)).all():
        msg = f"Invalid GSW midpoint or selected par yield for {root} on the prior curve"
        raise ValueError(msg)
    coupon = np.maximum(ytm, 0)
    cf = _conversion_factor(coupon, maturity_months, grade.cf_rounding_months)
    duration = _modified_duration(coupon, maturity_months, ytm)
    return pd.Series(duration / cf, index=days, name="dv01_bp")


def futures_dv01_bp(
    root: str, session_date: SessionDate, *, curve: pd.DataFrame | None = None
) -> float:
    """Return price bp of futures par per yield bp, using GSW dated before the session.

    See `futures_dv01_bp_series` for the synthetic CTD, conversion factor and timing.
    Multiply by `100 / futures_price` for sensitivity in bp of the starting quote.
    """
    return float(futures_dv01_bp_series(root, [session_date], curve=curve).iloc[0])


def quote_relative_duration(start_px: ArrayLike, dv01_bp: ArrayLike) -> NDArray[np.float64]:
    """Convert par-based DV01 to price-return bp per yield bp at the starting quote.

    Use the futures price in points per 100 and the DV01 known at that mark. This
    denominator is compatible with price returns computed as `10_000 * (end / start - 1)`.
    Missing starting marks propagate NaN.
    """
    price = np.asarray(start_px, dtype=np.float64)
    dv01 = np.asarray(dv01_bp, dtype=np.float64)
    return np.asarray(100 * dv01 / price, dtype=np.float64)


def futures_yield_change_bp(
    start_px: ArrayLike, end_px: ArrayLike, dv01_bp: ArrayLike
) -> NDArray[np.float64]:
    """Convert same-contract marks to yield changes in bp, positive for a yield rise.

    Quotes are points per 100 of par. Use the DV01 in price bp of par per yield bp
    known at entry. The first-order change is `-100 * (end_px - start_px) / dv01_bp`.
    Missing marks propagate NaN.
    """
    start = np.asarray(start_px, dtype=np.float64)
    end = np.asarray(end_px, dtype=np.float64)
    dv01 = np.asarray(dv01_bp, dtype=np.float64)
    return np.asarray(-100 * (end - start) / dv01, dtype=np.float64)
