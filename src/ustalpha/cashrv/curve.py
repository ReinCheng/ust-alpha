"""Causal FedInvest survey cross-sections, NSS fits and residual surprise."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final, cast

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from ustalpha.cashrv.windows import check_dates, ny_clock
from ustalpha.data import cash

DAYS_PER_YEAR: Final = 365.25
CASH_BUCKETS: Final = (2, 3, 5, 7, 10, 20, 30)
HEDGE_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
HEDGE_CUTS: Final = (3.5, 6.5, 8.5, 12.0, 22.0)
NOMINAL_TYPES: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
TAU_GRID: Final = tuple(
    (a, b) for a in (0.5, 1.0, 2.0, 3.0, 5.0) for b in (5.0, 8.0, 12.0, 20.0) if b > a
)
type FloatArray = NDArray[np.float64]


def cash_bucket(maturity_years: ArrayLike) -> NDArray[np.int64]:
    """Map remaining years to desk cash buckets, with ties going to the shorter bucket."""
    buckets = np.asarray(CASH_BUCKETS, dtype=np.int64)
    boundaries = (buckets[1:] + buckets[:-1]) / 2
    return buckets[np.searchsorted(boundaries, maturity_years, side="left")]


def remaining_years(
    maturity: pd.Series | Sequence[date], day: pd.Series | Sequence[date]
) -> FloatArray:
    """Return remaining maturity in actual calendar days divided by 365.25."""
    maturity_days, trade_days = (
        pd.DatetimeIndex(x if isinstance(x, pd.Series) else list(x)).to_numpy(dtype="datetime64[D]")
        for x in (maturity, day)
    )
    days = maturity_days - trade_days
    return np.asarray(days.astype(float) / DAYS_PER_YEAR, dtype=np.float64)


def survey_calendar(prices: pd.DataFrame, *, sample: str) -> tuple[date, ...]:
    """Unique survey date labels in chronological order, checked against the sample."""
    labels = pd.DatetimeIndex(prices["date"]).unique().sort_values()
    if labels.empty or labels.hasnans:
        msg = "FedInvest survey must contain dated sessions"
        raise ValueError(msg)
    days = tuple(labels.date)
    check_dates(days, sample)
    return days


def survey_universe(prices: pd.DataFrame, auctions: pd.DataFrame, *, sample: str) -> pd.DataFrame:
    """Build the eligible 13:00 New York survey panel without reading execution columns.

    Returns:
        One row per date and CUSIP with survey clean price per 100, coupon and yield in
        percent, remaining years, cash bucket and hedge root. The T+1 yield and on-the-run
        exclusion follow the FedInvest weekday and Treasury auction conventions.
    """
    days = survey_calendar(prices, sample=sample)
    if prices.duplicated(["date", "cusip"]).any():
        msg = "FedInvest prices repeat a (date, CUSIP) key"
        raise ValueError(msg)
    terms = sorted(auctions.loc[~auctions["reopening"], "term_years"].dropna().round().unique())
    on_run_pairs = [
        cash.on_the_run_panel(pd.DatetimeIndex(days), float(term), auction_table=auctions)
        for term in terms
    ]
    if not on_run_pairs:
        msg = "missing on-the-run auction history"
        raise ValueError(msg)
    on_run = pd.MultiIndex.from_frame(pd.concat(on_run_pairs, ignore_index=True))

    cols = ["date", "cusip", "security_type", "coupon_pct", "maturity", "buy_px"]
    nominal = prices.loc[prices["type_raw"].isin(NOMINAL_TYPES), [*cols, "buy_sell_available_at"]]
    term = remaining_years(nominal["maturity"], nominal["date"])
    available = pd.DatetimeIndex(nominal["buy_sell_available_at"])
    if available.tz is None:
        msg = "survey release times must be timezone-aware"
        raise ValueError(msg)
    decision = ny_clock(pd.DatetimeIndex(nominal["date"]).date, 13)
    in_range = (term >= 1.5) & (term <= 30)
    quoted = np.isfinite(nominal["buy_px"]) & nominal["buy_px"].gt(0)
    fixed = np.isfinite(nominal["coupon_pct"]) & nominal["coupon_pct"].ge(0)
    off_run = ~pd.MultiIndex.from_frame(nominal[["date", "cusip"]]).isin(on_run)
    valid = in_range & quoted & fixed & off_run & (available <= decision)
    out: pd.DataFrame = nominal.loc[valid, cols]
    years = term[valid]
    settle = cash.settlement_date(out["date"], out["security_type"])
    yields_pct = cash.yield_from_price(out["buy_px"], out["coupon_pct"], out["maturity"], settle)
    if out.empty or not np.isfinite(yields_pct).all():
        msg = "missing or invalid nominal off-the-run survey yields"
        raise ValueError(msg)
    return out.assign(
        date=pd.DatetimeIndex(out["date"]).date,
        settle=pd.DatetimeIndex(settle).date,
        decision_at=decision[valid],
        maturity_years=years,
        cash_bucket=cash_bucket(years),
        root=np.asarray(HEDGE_ROOTS)[np.searchsorted(HEDGE_CUTS, years, side="right")],
        yield_pct=yields_pct,
    ).sort_values(["date", "cusip"], ignore_index=True)


def _loadings(years: FloatArray, tau1: float, tau2: float) -> FloatArray:
    a, b = years / tau1, years / tau2
    slope = -np.expm1(-a) / a
    return np.asarray(
        np.column_stack(
            [np.ones_like(a), slope, slope - np.exp(-a), -np.expm1(-b) / b - np.exp(-b)]
        ),
        dtype=np.float64,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class NSS:
    """Svensson coefficients in yield percent and decay constants in years."""

    tau1: float
    tau2: float
    beta_pct: FloatArray

    def yield_pct(self, maturity_years: ArrayLike) -> FloatArray:
        """Evaluate the same-day fit in percent at positive finite remaining maturities."""
        years = np.asarray(maturity_years, dtype=np.float64)
        if not (np.isfinite(years) & (years > 0)).all():
            msg = "NSS needs finite positive maturities"
            raise ValueError(msg)
        return np.asarray(_loadings(years, self.tau1, self.tau2) @ self.beta_pct, dtype=np.float64)


def fit_nss(maturity_years: ArrayLike, yields_pct: ArrayLike) -> tuple[NSS, FloatArray]:
    """Fit the registered tau grid by OLS and return observed minus fitted yield in bp."""
    years, y = (np.asarray(values, dtype=np.float64) for values in (maturity_years, yields_pct))
    if (
        years.shape != y.shape
        or y.ndim != 1
        or len(y) < 4
        or not (np.isfinite(years) & (years > 0) & np.isfinite(y)).all()
    ):
        msg = "NSS requires a finite cross-section of at least four positive maturities"
        raise ValueError(msg)
    best: tuple[NSS, FloatArray] | None = None
    best_sse = np.inf
    for tau1, tau2 in TAU_GRID:
        design = _loadings(years, tau1, tau2)
        beta, _, rank, _ = np.linalg.lstsq(design, y, rcond=None)
        error_pct = y - design @ beta
        sse = float(error_pct @ error_pct)
        if rank == 4 and sse < best_sse:
            best_sse = sse
            best = NSS(tau1=tau1, tau2=tau2, beta_pct=beta), 100 * error_pct
    if best is None:
        msg = "NSS has no full-rank grid fit"
        raise ValueError(msg)
    return best


def residual_surprise(residuals: pd.DataFrame, sessions: Sequence[date]) -> pd.Series:
    """Standardize each bp residual using only the previous 60 survey sessions.

    The result is dimensionless and in input row order. Fewer than 40 observations or
    a zero trailing sample standard deviation gives an undefined surprise.
    """
    keys = pd.MultiIndex.from_frame(residuals[["date", "cusip"]])
    calendar = pd.Index(sessions, name="date")
    if keys.has_duplicates or calendar.has_duplicates or not calendar.is_monotonic_increasing:
        msg = "surprise requires unique residual keys and strictly ascending sessions"
        raise ValueError(msg)
    wide = residuals.pivot_table(
        index="date", columns="cusip", values="residual_bp", aggfunc="first", dropna=False
    ).reindex(calendar)
    history = wide.shift(1).rolling(60, min_periods=40)
    sigma = history.std(ddof=1)
    surprise = (wide - history.mean()) / sigma.where(sigma.gt(0))
    long = surprise.reset_index().melt(id_vars="date", var_name="cusip", value_name="s")
    return pd.Series(
        long.set_index(["date", "cusip"])["s"].reindex(keys).to_numpy(),
        index=residuals.index,
        name="s",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SurveyFits:
    """CUSIP survey rows with yield bp residuals and a decision-time fit by date."""

    panel: pd.DataFrame
    fits: Mapping[date, NSS]


def fit_surveys(survey: pd.DataFrame, sessions: Sequence[date], *, sample: str) -> SurveyFits:
    """Fit NSS and compute surprise using survey data released by each decision."""
    check_dates(sessions, sample)
    check_dates(pd.DatetimeIndex(survey["date"]).date, sample)
    fits: dict[date, NSS] = {}
    residual = np.full(len(survey), np.nan)
    for key, positions in survey.groupby("date").indices.items():
        day = cast("date", key)
        cross = survey.iloc[positions]
        fit, error_bp = fit_nss(cross["maturity_years"], cross["yield_pct"])
        fits[day] = fit
        residual[positions] = error_bp
    panel = survey.assign(residual_bp=residual)
    return SurveyFits(panel=panel.assign(s=residual_surprise(panel, sessions)), fits=fits)
