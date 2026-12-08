"""Causal FedInvest eligibility, dirty-price NSS curve and residual surprise."""

from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final, cast

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray
from scipy.optimize import least_squares

from ustalpha.cashrv.windows import check_dates, ny_clock, settle_days
from ustalpha.data import cash

DAYS_PER_YEAR: Final = 365.25
CASH_BUCKETS: Final = (2, 3, 5, 7, 10, 20, 30)
HEDGE_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
HEDGE_CUTS: Final = (3.5, 6.5, 8.5, 12.0, 22.0)
NOMINAL_TYPES: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
ISSUE_TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
TAU_GRID: Final = tuple(
    (a, b) for a in (0.5, 1.0, 2.0, 3.0, 5.0) for b in (5.0, 8.0, 12.0, 20.0) if b >= 2 * a
)
type FloatArray = NDArray[np.float64]
type TauPair = tuple[float, float]


def cash_bucket(maturity_years: ArrayLike) -> NDArray[np.int64]:
    """Map remaining years to desk cash buckets, with midpoint ties going shorter."""
    buckets = np.asarray(CASH_BUCKETS, dtype=np.int64)
    return buckets[np.searchsorted((buckets[1:] + buckets[:-1]) / 2, maturity_years, side="left")]


def remaining_years(maturity: ArrayLike, day: ArrayLike) -> FloatArray:
    """Return the difference between civil dates in actual days divided by 365.25."""
    return np.asarray(
        (
            np.asarray(maturity, dtype="datetime64[D]") - np.asarray(day, dtype="datetime64[D]")
        ).astype(float)
        / DAYS_PER_YEAR,
        dtype=np.float64,
    )


def survey_calendar(prices: pd.DataFrame, *, sample: str) -> tuple[date, ...]:
    """Return unique chronological FedInvest survey dates within the sample."""
    labels = pd.DatetimeIndex(prices["date"]).unique().sort_values()
    if labels.empty or labels.hasnans:
        msg = "FedInvest survey must contain dated sessions"
        raise ValueError(msg)
    days = tuple(labels.date)
    check_dates(days, sample)
    return days


def excluded_issues(auctions: pd.DataFrame, days: Sequence[date]) -> pd.MultiIndex:
    """Return (date, CUSIP) keys for current, first off-the-run and when-issued bonds."""
    new = (
        auctions.loc[
            auctions["security_type"].isin(("note", "bond"))
            & ~auctions["reopening"]
            & ~auctions["cash_management_bill"]
        ]
        .sort_values(["issue_date", "auction_date", "cusip"])
        .drop_duplicates("cusip")
    )
    keys: list[tuple[date, str]] = []
    for tenor in ISSUE_TENORS:
        issues = new.loc[new["term_years"].round().eq(tenor)]
        if tenor == 20:
            issues = issues.loc[issues["auction_date"].ge(pd.Timestamp("2020-05-01"))]
        auctioned = pd.DatetimeIndex(issues["auction_date"]).date
        issued = pd.DatetimeIndex(issues["issue_date"]).date
        announced = pd.DatetimeIndex(issues["announcement_date"]).date
        cusips = issues["cusip"].to_numpy(dtype=str)
        if not (pd.isna(auctioned) | pd.isna(issued) | pd.isna(announced)).any():
            for day in days:
                known = (announced <= day) & (auctioned <= day)
                names = [
                    *cusips[known & (issued <= day)][-2:],
                    *cusips[known & (issued > day)],
                ]
                keys.extend((day, str(cusip)) for cusip in names)
        else:
            msg = f"Missing auction, issue or announcement date for original {tenor}y issues"
            raise ValueError(msg)
    return pd.MultiIndex.from_tuples(keys, names=["date", "cusip"])


def stale_flags(
    eligible: pd.DataFrame, previous_quotes: pd.DataFrame, moves: pd.DataFrame
) -> pd.DataFrame:
    """Attach exact quote-equality and >=2 yield bp morning futures-move flags."""
    before = previous_quotes[["date", "cusip", "buy_px"]].rename(columns={"buy_px": "prior_buy_px"})
    out = eligible.merge(
        before,
        how="left",
        left_on=["previous_day", "cusip"],
        right_on=["date", "cusip"],
        suffixes=("", "_previous"),
        validate="many_to_one",
    )
    out = out.drop(columns="date_previous").merge(
        moves, how="left", on=["date", "root"], validate="many_to_one"
    )
    observed = out["prior_buy_px"].gt(0) & out["future_move_bp"].notna()
    same_px = out["buy_px"].eq(out["prior_buy_px"])
    material = observed & out["future_move_bp"].ge(2)
    return out.assign(observed=observed, material_move=material, stale=material & same_px)


def cash_risk(
    clean: pd.Series, coupon: pd.Series, maturity: pd.Series, settle: pd.Series
) -> pd.DataFrame:
    """Street yield in percent, dirty price per 100, USD DV01 per 100 and modified duration."""
    yld = cash.yield_from_price(clean, coupon, maturity, settle)
    stl, mat = (np.asarray(days, dtype="datetime64[D]") for days in (settle, maturity))
    previous, following, left = cash.coupon_period(stl, mat)
    accrued = coupon / 2 * ((stl - previous) / (following - previous))
    dirty = clean + accrued
    dv01 = (
        cash.price_from_yield(yld - 0.01, coupon, maturity, settle)
        - cash.price_from_yield(yld + 0.01, coupon, maturity, settle)
    ) / 2
    return pd.DataFrame(
        {
            "yield_pct": yld,
            "dirty_px": dirty,
            "dv01_usd_per_100": dv01,
            "mod_duration": 10_000 * dv01 / dirty,
            "coupons_left": left,
        },
        index=clean.index,
    )


def survey_universe(
    prices: pd.DataFrame,
    auctions: pd.DataFrame,
    moves: pd.DataFrame,
    holidays: Collection[date],
    *,
    sample: str,
    exclude_on_the_run: bool = True,
) -> pd.DataFrame:
    """Return 13:00 nominal survey risk, with optional on-the-run exclusion and stale flags."""
    days = survey_calendar(prices, sample=sample)
    if prices.duplicated(["date", "cusip"]).any():
        msg = "FedInvest prices repeat a (date, CUSIP) key"
        raise ValueError(msg)
    cols = ["date", "cusip", "security_type", "coupon_pct", "maturity", "buy_px"]
    nominal = prices.loc[
        prices["type_raw"].isin(NOMINAL_TYPES) & prices["call_date"].isna(),
        [*cols, "buy_sell_available_at"],
    ]
    term = remaining_years(nominal["maturity"], nominal["date"])
    available = pd.DatetimeIndex(nominal["buy_sell_available_at"])
    if available.tz is None:
        msg = "Survey release timestamps must be timezone-aware"
        raise ValueError(msg)
    dates = pd.DatetimeIndex(nominal["date"]).date
    decision = ny_clock(dates, 13)
    quoted = np.isfinite(nominal["buy_px"]) & nominal["buy_px"].gt(0) & (available <= decision)
    valid = (
        (term >= 1.5)
        & (term <= 30)
        & quoted
        & np.isfinite(nominal["coupon_pct"])
        & nominal["coupon_pct"].ge(0)
    )
    if exclude_on_the_run:
        pairs = pd.MultiIndex.from_arrays([dates, nominal["cusip"]])
        valid &= ~pairs.isin(excluded_issues(auctions, days))
    years = term[valid]
    calendar = pd.Index(days, name="date")
    previous = calendar.to_series().shift(1)
    out = nominal.loc[valid, cols].assign(
        date=dates[valid],
        settle=settle_days(dates[valid], holidays),
        decision_at=decision[valid],
        maturity_years=years,
        cash_bucket=cash_bucket(years),
        root=np.asarray(HEDGE_ROOTS)[np.searchsorted(HEDGE_CUTS, years, side="right")],
        previous_day=previous.reindex(dates[valid]).to_numpy(),
    )
    flags = stale_flags(out, nominal.loc[quoted].assign(date=dates[quoted]), moves)
    risk = cash_risk(flags["buy_px"], flags["coupon_pct"], flags["maturity"], flags["settle"])
    if flags.empty or not np.isfinite(risk["mod_duration"]).all():
        msg = "Missing or invalid nominal off-the-run survey yields"
        raise ValueError(msg)
    return flags.join(risk).sort_values(["date", "cusip"], ignore_index=True)


def _loadings(years: FloatArray, tau1: float, tau2: float) -> FloatArray:
    a, b = years / tau1, years / tau2
    slope = -np.expm1(-a) / a
    return np.asarray(
        np.stack(
            [np.ones_like(a), slope, slope - np.exp(-a), -np.expm1(-b) / b - np.exp(-b)], axis=-1
        ),
        dtype=np.float64,
    )


def _cashflows(
    maturity: pd.Series, settle: pd.Series, coupon: pd.Series
) -> tuple[FloatArray, FloatArray]:
    mat, stl = (np.asarray(values, dtype="datetime64[D]") for values in (maturity, settle))
    _, _, left = cash.coupon_period(stl, mat)
    months = mat.astype("datetime64[M]")
    month = np.timedelta64(1, "M")
    next_month = (months + month).astype("datetime64[D]")
    end_of_month = mat == next_month - np.timedelta64(1, "D")
    offsets = np.arange(left.max())
    grid = months[:, None] - (6 * offsets)[None, :] * month
    first = grid.astype("datetime64[D]")
    last = (grid + month).astype("datetime64[D]") - np.timedelta64(1, "D")
    coupon_day = np.minimum(first + (mat - months)[:, None], last)
    dates = np.where(end_of_month[:, None], last, coupon_day)
    times = np.asarray((dates - stl[:, None]).astype(float) / DAYS_PER_YEAR, dtype=np.float64)
    flows = np.where(offsets < left[:, None], np.asarray(coupon)[:, None] / 2, 0.0)
    flows[:, 0] += 100
    return np.maximum(times, 0.001), flows


@dataclass(frozen=True, slots=True, kw_only=True)
class NSS:
    """Continuously compounded NSS zero-yield coefficients in percent and taus in years."""

    tau1: float
    tau2: float
    beta_pct: FloatArray

    def prices(self, times: FloatArray, flows: FloatArray) -> FloatArray:
        """Return fitted dirty prices per 100 using provided dated cash flows."""
        slopes = _loadings(times, self.tau1, self.tau2) * (times / 100)[..., None]
        return np.asarray((flows * np.exp(-(slopes @ self.beta_pct))).sum(axis=1))


def _price_fit(
    cross: pd.DataFrame,
    times: FloatArray,
    flows: FloatArray,
    weights: FloatArray,
    taus: TauPair,
) -> tuple[float, NSS, FloatArray]:
    tau1, tau2 = taus
    design = _loadings(cross["maturity_years"].to_numpy(dtype=float), tau1, tau2) * weights[:, None]
    initial, _, rank, _ = np.linalg.lstsq(
        design, cross["yield_pct"].to_numpy(dtype=float) * weights, rcond=None
    )
    if rank < 4:
        msg = "NSS price fit requires a full-rank survey cross-section"
        raise ValueError(msg)
    slopes = _loadings(times, tau1, tau2) * (times / 100)[..., None]
    prices = cross["dirty_px"].to_numpy(dtype=float)

    def errors(beta: FloatArray) -> FloatArray:
        discounted = flows * np.exp(-(slopes @ beta))
        return np.asarray((discounted.sum(axis=1) - prices) * weights)

    def jacobian(beta: FloatArray) -> FloatArray:
        discounted = flows * np.exp(-(slopes @ beta))
        return np.asarray(-(discounted[..., None] * slopes).sum(axis=1) * weights[:, None])

    estimate = least_squares(errors, initial, jac=jacobian, method="lm")
    fit = NSS(tau1=tau1, tau2=tau2, beta_pct=np.asarray(estimate.x, dtype=np.float64))
    weighted = errors(fit.beta_pct)
    loss = float(weighted @ weighted) if estimate.success else np.inf
    return loss, fit, weighted / weights / cross["dv01_usd_per_100"].to_numpy(dtype=float)


def _price_fits(
    cross: pd.DataFrame, grid: Sequence[TauPair]
) -> Iterator[tuple[float, NSS, FloatArray]]:
    inverse = 1 / cross["mod_duration"] ** 2
    normalized = inverse / inverse.groupby(cross["root"]).transform("sum")
    weights = np.sqrt(normalized.to_numpy(dtype=float))
    times, flows = _cashflows(cross["maturity"], cross["settle"], cross["coupon_pct"])
    return (_price_fit(cross, times, flows, weights, taus) for taus in grid)


def fit_nss(cross: pd.DataFrame, *, fixed_taus: TauPair | None = None) -> tuple[NSS, FloatArray]:
    """Fit one day's dirty prices and return equal-bucket cheapness residuals in yield bp.

    Omit fixed_taus to select that day's best pair on the standard grid. Supply a pair
    in years to refit only the four yield coefficients to that day's survey.
    """
    grid = TAU_GRID
    if fixed_taus is not None:
        tau1, tau2 = fixed_taus
        if not 0 < 2 * tau1 <= tau2 < np.inf:
            msg = "Fixed NSS taus must be finite and positive, with tau2 at least twice tau1"
            raise ValueError(msg)
        grid = (fixed_taus,)
    loss, fit, error = min(
        _price_fits(cross, grid),
        key=lambda result: result[0],
    )
    if not np.isfinite(loss):
        msg = "No converged NSS dirty-price fit"
        raise ValueError(msg)
    return fit, error


def residual_surprise(residuals: pd.DataFrame, sessions: Sequence[date]) -> pd.Series:
    """Return residual z-scores using 40+ eligible observations in the prior 60 survey dates."""
    keys = pd.MultiIndex.from_frame(residuals[["date", "cusip"]])
    calendar = pd.Index(sessions, name="date")
    if keys.has_duplicates or calendar.has_duplicates or not calendar.is_monotonic_increasing:
        msg = "Surprise requires unique residual keys and strictly ascending sessions"
        raise ValueError(msg)
    wide = residuals.pivot_table(
        index="date", columns="cusip", values="residual_bp", aggfunc="first", dropna=False
    ).reindex(calendar)
    history = wide.shift(1).rolling(60, min_periods=40)
    sigma = history.std(ddof=1)
    surprise = (wide - history.mean()) / sigma.where(sigma.gt(0))
    long = surprise.reset_index().melt(id_vars="date", var_name="cusip", value_name="s")
    values = long.set_index(["date", "cusip"])["s"].reindex(keys).to_numpy()
    return pd.Series(values, index=residuals.index, name="s")


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyFits:
    """Eligible residuals in yield bp and timestamped survey fits by civil date."""

    panel: pd.DataFrame
    fits: Mapping[date, NSS]


@dataclass(frozen=True, slots=True, kw_only=True)
class TauCalibration:
    """Development-only curve losses in squared dirty price points, in TAU_GRID order."""

    taus: TauPair
    daily_sse: FloatArray
    daily_weight: FloatArray


def calibrate_survey_taus(survey: pd.DataFrame, *, sample: str) -> TauCalibration:
    """Choose a fixed pair by summed daily weighted squared price error on development."""
    if sample != "development":
        msg = "A fixed NSS tau pair can only be calibrated on development"
        raise ValueError(msg)
    check_dates(pd.DatetimeIndex(survey["date"]).date, sample)
    grouped = survey.loc[~survey["stale"]].groupby("date", sort=True)
    if not grouped.ngroups:
        msg = "NSS tau calibration requires eligible development surveys"
        raise ValueError(msg)
    losses = np.asarray(
        [[loss for loss, _, _ in _price_fits(cross, TAU_GRID)] for _, cross in grouped],
        dtype=np.float64,
    )
    total = losses.sum(axis=0)
    best = int(total.argmin())
    if not np.isfinite(total[best]):
        msg = "No fixed NSS tau pair converged on every development survey"
        raise ValueError(msg)
    return TauCalibration(
        taus=TAU_GRID[best],
        daily_sse=losses,
        daily_weight=np.asarray(grouped["root"].nunique(), dtype=np.float64),
    )


def fit_surveys(
    survey: pd.DataFrame,
    sessions: Sequence[date],
    *,
    sample: str,
    fixed_taus: TauPair | None = None,
) -> SurveyFits:
    """Fit 13:00 surveys with free or frozen taus, and attach causal surprise in SD units."""
    check_dates(sessions, sample)
    check_dates(pd.DatetimeIndex(survey["date"]).date, sample)
    universe = survey.loc[~survey["stale"]].reset_index(drop=True)
    fits: dict[date, NSS] = {}
    residual = np.full(len(universe), np.nan)
    for key, positions in universe.groupby("date").indices.items():
        fit, error_bp = fit_nss(universe.iloc[positions], fixed_taus=fixed_taus)
        fits[cast("date", key)] = fit
        residual[positions] = error_bp
    panel = universe.assign(residual_bp=residual)
    return SurveyFits(panel=panel.assign(s=residual_surprise(panel, sessions)), fits=fits)
