"""Point-in-time futures-strip swap rates and Treasury spreads.

See `research/data_reports/swap_curve.md` for conventions, sources and coverage.
"""

from calendar import monthrange
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Literal, cast

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from ustalpha.config import DATA_DIR

SWAPS_PATH = DATA_DIR / "swaps" / "v1"
TENORS = (2, 3, 5, 7, 10)
# CME moved remaining quarterly GE exposure beyond June 2023 to SR3 on April 14-17.
# https://www.cmegroup.com/media-room/press-releases/2023/4/24/cme_group_completeskeymilestonesinconversionofeurodollarfutureso.html
SOFR_SWITCH = date(2023, 4, 17)
MIN_OPEN_INTEREST = 100
# An illustrative Ho-Lee normal short-rate volatility, in decimal rate per sqrt(year).
CONVEXITY_VOL = 0.01

type Benchmark = Literal["sofr", "libor"]
type Mark = Literal["15:00", "settlement"]
type TreasurySource = Literal["gsw", "cme_yield_future", "cme_delivery_proxy"]
type DateBound = str | date | pd.Timestamp
type _Date = date

_KEY = ["date", "benchmark", "mark", "tenor_years"]
_TREASURY_KEY = ["date", "mark", "tenor_years", "treasury_source"]


@dataclass(frozen=True, slots=True, kw_only=True)
class _SwapPoint:
    date: date
    benchmark: str
    mark: str
    tenor_years: int
    available_at: pd.Timestamp
    rate_bp: float
    convexity_bias_bp: float
    discount_factor: float
    annuity_years: float
    min_open_interest: int
    last_imm: _Date
    strip_symbols: tuple[str, ...]
    primary_benchmark: bool
    conversion_session: bool


def _add_months(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


@cache
def imm_date(year: int, month: int) -> date:
    """Return the third Wednesday of the contract's calendar month."""
    first = date(year, month, 1)
    return first + timedelta(days=(2 - first.weekday()) % 7 + 14)


def _next_imm(imm: date) -> date:
    next_month = _add_months(imm, 3)
    return imm_date(next_month.year, next_month.month)


def _first_imm(day: date) -> date:
    imm = imm_date(day.year, 3 * ((day.month - 1) // 3 + 1))
    return imm if imm >= day else _next_imm(imm)


def _quarter_ends(day: date, starts: Sequence[date]) -> list[date]:
    expected = _first_imm(day)
    ends = []
    for start in starts:
        if start != expected:
            break
        expected = _next_imm(start)
        ends.append(expected)
    return ends


def _discounts(
    offsets: NDArray[np.float64], prices: NDArray[np.float64]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    start, end = offsets[:-1], offsets[1:]
    accrual = (end - start) / 360
    forward = (100 - prices) / 100
    # With Ho-Lee rates, the futures-forward difference for [T1,T2] is
    # approximately sigma² T1 T2 / 2. The valuation-to-IMM stub has T1 = 0.
    convexity = 0.5 * CONVEXITY_VOL**2 * (start / 365) * (end / 365)
    return (
        np.r_[0, -np.log1p(forward * accrual).cumsum()],
        np.r_[0, -np.log1p((forward - convexity) * accrual).cumsum()],
    )


def _annuity(
    offsets: NDArray[np.float64],
    log_discounts: NDArray[np.float64],
    payments: NDArray[np.float64],
    accruals: NDArray[np.float64],
) -> tuple[float, float]:
    factors = np.exp(np.interp(payments, offsets, log_discounts))
    return float(factors[-1]), float(factors @ accruals)


def _curve_points(day: date, benchmark: str, mark: str, strip: pd.DataFrame) -> list[_SwapPoint]:
    # A missing/illiquid quarter cuts off every longer tenor. A dated definition
    # identifies each quarter, even when CME reuses a symbol or shortens GE expiry.
    starts = [stamp.date() for stamp in strip["imm_start"]]
    ends = _quarter_ends(day, starts)
    if not ends:
        return []
    offsets = np.array([(d - day).days for d in (day, starts[0], *ends)], dtype=float)
    prices = strip["price_px"].to_numpy(dtype=float)[: len(ends)]
    log_discounts, adjusted = _discounts(offsets, np.r_[prices[0], prices])
    step = 6 if benchmark == "libor" else 12
    rows = []
    for tenor in TENORS:
        schedule = [_add_months(day, months) for months in range(step, 12 * tenor + 1, step)]
        if schedule[-1] > ends[-1]:
            break
        payments = np.array([(d - day).days for d in schedule], dtype=float)
        accruals = (
            np.full(len(schedule), 0.5)
            if benchmark == "libor"
            else np.diff(np.r_[0, payments]) / 360
        )
        discount, annuity = _annuity(offsets, log_discounts, payments, accruals)
        adj_discount, adj_annuity = _annuity(offsets, adjusted, payments, accruals)
        rate = 10_000 * (1 - discount) / annuity
        last = int(np.searchsorted(offsets[2:], payments[-1]))
        used = strip.iloc[: last + 1]
        rows.append(
            _SwapPoint(
                date=day,
                benchmark=benchmark,
                mark=mark,
                tenor_years=tenor,
                available_at=used["available_at"].max(),
                rate_bp=rate,
                convexity_bias_bp=rate - 10_000 * (1 - adj_discount) / adj_annuity,
                discount_factor=discount,
                annuity_years=annuity,
                min_open_interest=int(used["open_interest"].min()),
                last_imm=ends[last],
                strip_symbols=tuple(used["symbol"]),
                primary_benchmark=(benchmark == "sofr") == (day >= SOFR_SWITCH),
                conversion_session=day == SOFR_SWITCH,
            )
        )
    return rows


def strip_par_rates(quotes: pd.DataFrame) -> pd.DataFrame:
    """Bootstrap spot-start par rates in bp from available quarterly IMM quotes.

    Args:
        quotes: Dated GE/SR3 rows with `date`, `root`, `mark`, `imm_start`,
            `symbol`, `price_px`, `available_at`, and point-in-time `open_interest`.
            Dates are UTC labels and availability timestamps are UTC instants.

    Returns:
        One row per supported date, benchmark, mark and tenor. Each rate uses a
        contiguous strip with at least 100 OI per leg. `available_at` is the latest
        availability among the legs used by that tenor. `convexity_bias_bp` is
        the base rate minus the rate under the illustrative convexity adjustment.

    Raises:
        ValueError: Required fields, valid timestamps or unique quarter keys are missing.
    """
    required = {
        "date",
        "root",
        "mark",
        "imm_start",
        "symbol",
        "price_px",
        "available_at",
        "open_interest",
    }
    if missing := required.difference(quotes.columns):
        msg = f"Strip quotes are missing columns {sorted(missing)}"
        raise ValueError(msg)
    quotes = quotes.assign(
        date=pd.to_datetime(quotes["date"], utc=True),
        imm_start=pd.to_datetime(quotes["imm_start"], utc=True),
    )
    _validate_utc(quotes, "available_at")
    if quotes[["date", "imm_start"]].isna().any().any():
        msg = "Strip quotes require a date and IMM start"
        raise ValueError(msg)
    keys = ["date", "root", "mark", "imm_start"]
    if quotes.duplicated(keys).any():
        msg = "Strip quotes must identify one contract per root, date, mark and IMM start"
        raise ValueError(msg)
    eligible = quotes.loc[
        (quotes["imm_start"] >= quotes["date"])
        & quotes["price_px"].between(50, 110)
        & (quotes["open_interest"] >= MIN_OPEN_INTEREST)
    ].sort_values(keys)
    rows = [
        point
        for (day, root, mark), group in eligible.groupby(keys[:3], sort=False)
        if root == "SR3" or (root == "GE" and cast("pd.Timestamp", day).date() < SOFR_SWITCH)
        for point in _curve_points(
            cast("pd.Timestamp", day).date(), "sofr" if root == "SR3" else "libor", str(mark), group
        )
    ]
    result = pd.DataFrame(rows, columns=list(_SwapPoint.__dataclass_fields__))
    return result.assign(
        date=pd.to_datetime(result["date"], utc=True),
        last_imm=pd.to_datetime(result["last_imm"], utc=True),
        available_at=pd.to_datetime(result["available_at"], utc=True),
    )


def _validate_utc(frame: pd.DataFrame, column: str) -> None:
    values = frame[column]
    if (
        not isinstance(values.dtype, pd.DatetimeTZDtype)
        or str(values.dtype.tz) != "UTC"
        or values.isna().any()
    ):
        msg = f"{column} must contain nonmissing UTC timestamps"
        raise ValueError(msg)


def treasury_delivery_proxy_bp(price_px: ArrayLike, term_months: int) -> NDArray[np.float64]:
    """Invert futures points to a synthetic 6% semiannual note yield in bp.

    Args:
        price_px: Same-contract futures points per 100 par, usable at their own marks.
        term_months: Fixed synthetic delivery term in months.

    Returns:
        Coupon-equivalent yield at delivery, in bp. Bad prices produce NaN. The
        conversion factor is normalized to the synthetic note's value at 6%.
    """
    if term_months < 1:
        msg = "The synthetic note's term must be positive"
        raise ValueError(msg)
    periods = np.arange(term_months, 0, -6) / 6
    flows = np.full(periods.shape, 3.0)
    flows[0] += 100
    accrued_px = 3 * (1 - periods[-1])
    cf = (float(np.sum(flows * 1.03**-periods)) - accrued_px) / 100
    futures_price = np.asarray(price_px, dtype=float)
    low = np.full_like(futures_price, -0.5)
    high = np.full_like(futures_price, 1.0)
    dirty_px = futures_price * cf + accrued_px
    for _ in range(40):
        ytm = (low + high) / 2
        pv = ((1 + ytm[..., None] / 2) ** -periods * flows).sum(axis=-1)
        low, high = np.where(pv > dirty_px, ytm, low), np.where(pv > dirty_px, high, ytm)
    return np.where((futures_price > 0) & np.isfinite(futures_price), 5_000 * (low + high), np.nan)


def spread_panel(curve: pd.DataFrame, gsw: pd.DataFrame, treasury: pd.DataFrame) -> pd.DataFrame:
    """Join swap and Treasury levels by observation date and tenor.

    Args:
        curve: Output from `strip_par_rates`, with par rates in bp.
        gsw: Output from `gsw.load_gsw_curve`, including its publication estimate.
        treasury: Futures yields in `treasury_yield_bp`, with `date`, `mark`,
            `tenor_years`, `treasury_source`, contract flags and `treasury_available_at`.

    Returns:
        Swap less Treasury yield in bp, first usable at the later leg's UTC
        availability. GSW joins by observation date and uses the lagged release.

    Raises:
        ValueError: A futures source has more than one quote per date, mark and tenor.
    """
    if treasury.duplicated(_TREASURY_KEY).any():
        msg = "Treasury futures yields must be unique per date, mark, tenor and source"
        raise ValueError(msg)
    cash = (
        gsw.melt(
            id_vars=["date", "available_at"],
            value_vars=[f"SVENPY{tenor:02d}" for tenor in TENORS],
            var_name="tenor",
            value_name="treasury_yield_pct",
        )
        .dropna(subset=["treasury_yield_pct"])
        .rename(columns={"available_at": "treasury_available_at"})
    )
    cash = cash.assign(
        tenor_years=cash["tenor"].str[-2:].astype(int),
        treasury_yield_bp=cash["treasury_yield_pct"] * 100,
        treasury_source="gsw",
    ).drop(columns=["tenor", "treasury_yield_pct"])
    with_cash = curve.merge(cash, on=["date", "tenor_years"], validate="many_to_one")
    with_futures = curve.merge(
        treasury, on=["date", "mark", "tenor_years"], validate="many_to_many"
    )
    joined = pd.concat([with_cash, with_futures], ignore_index=True)
    return joined.rename(columns={"available_at": "swap_available_at"}).assign(
        spread_bp=joined["rate_bp"] - joined["treasury_yield_bp"],
        available_at=joined[["available_at", "treasury_available_at"]].max(axis=1),
    )


def eris_par_rate_bp(
    price_px: ArrayLike,
    *,
    coupon_bp: ArrayLike,
    past_payments_px: ArrayLike,
    alignment_interest_px: ArrayLike,
    unpaid_accrual_px: ArrayLike,
    pv01_usd: ArrayLike,
) -> NDArray[np.float64]:
    """Convert Eris price points to clean par bp using the same-date analytics.

    The inputs are available at the later of the price and analytics timestamps.
    One Eris point is $1,000. Missing or nonpositive PV01 yields NaN.
    """
    pv01 = np.asarray(pv01_usd, dtype=float)
    clean_npv = 1_000 * (
        np.asarray(price_px)
        - 100
        - np.asarray(past_payments_px)
        + np.asarray(alignment_interest_px)
        - np.asarray(unpaid_accrual_px)
    )
    return np.asarray(
        np.asarray(coupon_bp) - clean_npv / np.where(pv01 > 0, pv01, np.nan), dtype=float
    )


def _day_bound(value: DateBound) -> pd.Timestamp:
    day = pd.Timestamp(value)
    if (
        pd.isna(day)
        or day != day.normalize()
        or (day.tzinfo is not None and str(day.tzinfo) != "UTC")
    ):
        msg = "start and end must be calendar dates or UTC-midnight labels"
        raise ValueError(msg)
    return day.tz_localize("UTC") if day.tzinfo is None else day


def _read_panel(
    name: str,
    tenors: Sequence[int],
    start: DateBound,
    end: DateBound,
    *,
    path: Path,
    benchmark: Benchmark | None,
    mark: Mark | None,
    asof: pd.Timestamp | None,
    treasury: TreasurySource | None = None,
) -> pd.DataFrame:
    lo, hi = _day_bound(start), _day_bound(end)
    if lo >= hi or not tenors or set(tenors).difference(TENORS):
        msg = f"Provide start < end and at least one tenor from {TENORS}"
        raise ValueError(msg)
    if asof is not None and (pd.isna(asof) or asof.tzinfo is None):
        msg = "asof must be a timezone-aware timestamp"
        raise ValueError(msg)
    table = path / name
    if not table.is_dir():
        msg = f"Missing swap panel {table}. Run scripts/build_swap_curve.py first."
        raise FileNotFoundError(msg)
    filters: list[tuple[str, str, object]] = [
        ("date", ">=", lo),
        ("date", "<", hi),
        ("tenor_years", "in", list(tenors)),
    ]
    filters += [
        (key, "=", value)
        for key, value in (("benchmark", benchmark), ("mark", mark), ("treasury_source", treasury))
        if value is not None
    ]
    if asof is not None:
        filters.append(("available_at", "<=", asof.tz_convert("UTC")))
    frame = pd.read_parquet(table, filters=filters).drop(columns="year", errors="ignore")
    order = [*_KEY, "treasury_source"] if name == "swap_spread" else _KEY
    return frame.sort_values(order, ignore_index=True)


def par_swap(
    tenors: Sequence[int],
    start: DateBound,
    end: DateBound,
    *,
    benchmark: Benchmark | None = None,
    mark: Mark | None = None,
    asof: pd.Timestamp | None = None,
    path: Path = SWAPS_PATH,
) -> pd.DataFrame:
    """Read par swap rates in bp for observation labels in [start, end).

    Args:
        tenors: Requested integer maturities in years.
        start: First observation date, inclusive.
        end: Exclusive observation date.
        benchmark: Optional SOFR or LIBOR filter.
        mark: Optional New York 15:00 or exchange settlement filter.
        asof: With a decision instant, only include rows available by that time.
        path: Versioned output directory produced by the builder.

    Returns:
        Long-form rates with UTC `date` labels and UTC `available_at` instants.
        A date can have two benchmarks and two marks. Unsupported cells are absent.
    """
    return _read_panel(
        "par_swap", tenors, start, end, path=path, benchmark=benchmark, mark=mark, asof=asof
    )


def swap_spread(
    tenors: Sequence[int],
    start: DateBound,
    end: DateBound,
    *,
    benchmark: Benchmark | None = None,
    mark: Mark | None = None,
    treasury: TreasurySource | None = "gsw",
    asof: pd.Timestamp | None = None,
    path: Path = SWAPS_PATH,
) -> pd.DataFrame:
    """Read swap minus Treasury yield in bp for observation labels in [start, end).

    Args:
        tenors: Requested integer maturities in years.
        start: First observation date, inclusive.
        end: Exclusive observation date.
        benchmark: Optional SOFR or LIBOR filter.
        mark: Optional New York 15:00 or exchange settlement filter.
        treasury: GSW by default, a futures source, or None for all sources.
        asof: With a decision instant, only include rows available by that time.
        path: Versioned output directory produced by the builder.

    Returns:
        Long-form spreads with UTC `date` labels and UTC `available_at` instants,
        which include the Treasury leg's publication lag.
    """
    return _read_panel(
        "swap_spread",
        tenors,
        start,
        end,
        path=path,
        benchmark=benchmark,
        mark=mark,
        asof=asof,
        treasury=treasury,
    )
