"""Monthly gross and ex-SOMA Treasury duration supply in ten-year equivalents."""

import logging
from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay, MonthEnd, QuarterEnd

from ustalpha.data.gsw import zero_yield

_LOG = logging.getLogger(__name__)
_NY = ZoneInfo("America/New_York")
# Federal closures inside fourth-business-day windows, verified 2026-12-04.
# https://www.opm.gov/policy-data-oversight/snow-dismissal-procedures/status-archives/07/1/2/Closed-for-Mourning_165/
# https://www.opm.gov/chcoc/published-memos/?TransmittalID=1916
_BUSINESS_DAY = CustomBusinessDay(
    calendar=USFederalHolidayCalendar(), holidays=[date(2007, 1, 2), date(2018, 12, 5)]
)
_START = pd.Timestamp("2003-07-31", tz="UTC")
_USD_PER_MILLION = 1_000_000
_USD_PER_BILLION = 1_000_000_000
_CURVE_FIELDS = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2", "SVENPY10")
_MSPD_FIELDS = {
    "record_date": "e",
    "security_class1_desc": "security_class",
    "security_class2_desc": "cusip",
    "interest_rate_pct": "coupon_pct",
    "maturity_date": "maturity",
    "outstanding_amt": "par_millions",
}
_SOMA_FIELDS = {
    "asOfDate": "soma_asof",
    "cusip": "cusip",
    "securityType": "bucket",
    "parValue": "soma_par_usd",
}
_MSPD_BUCKETS = {"Notes": "NotesBonds", "Bonds": "NotesBonds", "Bills Maturity Value": "Bills"}


def _ny_instant(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, time(hour, minute), tzinfo=_NY)).tz_convert("UTC")


def mspd_publication(e: date, published_on: date | None = None) -> pd.Timestamp:
    """Return MSPD availability in UTC from an explicit release date or the federal calendar.

    A calendar month end uses 16:00 New York on the fourth following federal business day.
    A verified Fiscal Data release date takes precedence and keeps the 16:00 cutoff.
    """
    if e.day != monthrange(e.year, e.month)[1]:
        msg = "MSPD record date must be a calendar month end"
        raise ValueError(msg)
    next_month = e + timedelta(days=1)
    release = published_on or (pd.Timestamp(e) + 4 * _BUSINESS_DAY).date()
    if release.replace(day=1) != next_month:
        msg = f"MSPD release for {e} must be in the next month, got {release}"
        raise ValueError(msg)
    return _ny_instant(release, 16)


def soma_publication(asof: date) -> pd.Timestamp:
    """Return estimated SOMA availability in UTC at 16:30 New York next federal business day."""
    return _ny_instant((pd.Timestamp(asof) + _BUSINESS_DAY).date(), 16, 30)


def gdp_publication(quarter_end: date) -> pd.Timestamp:
    """Return UTC GDP eligibility after the second month following quarter end."""
    last_day = monthrange(quarter_end.year, quarter_end.month)[1]
    if quarter_end.month % 3 or quarter_end.day != last_day:
        msg = "GDP period must be a calendar quarter end"
        raise ValueError(msg)
    month_end = (pd.Timestamp(quarter_end) + MonthEnd(2)).date()
    return _ny_instant(month_end + timedelta(days=1), 0)


def _source_columns(frame: pd.DataFrame, columns: Sequence[str], source: str) -> pd.DataFrame:
    if frame.empty:
        msg = f"{source} has no rows"
        raise ValueError(msg)
    if missing := set(columns).difference(frame.columns):
        msg = f"{source} is missing {sorted(missing)}"
        raise ValueError(msg)
    return frame.loc[:, list(columns)]


def _utc(frame: pd.Series) -> pd.Series:
    return pd.to_datetime(frame, utc=True).astype("datetime64[ns, UTC]")


def _mspd_rows(raw: pd.DataFrame) -> tuple[pd.DatetimeIndex, pd.DataFrame]:
    mspd = _source_columns(raw, tuple(_MSPD_FIELDS), "MSPD").rename(columns=_MSPD_FIELDS)
    dates = _utc(mspd["e"])
    if dates.isna().any() or not dates.dt.is_month_end.all():
        msg = "MSPD dates must be calendar month ends"
        raise ValueError(msg)
    months = pd.DatetimeIndex(dates[dates >= _START].unique()).sort_values()
    if months.empty:
        msg = "MSPD has no month ends from July 2003 onward"
        raise ValueError(msg)

    bucket = mspd["security_class"].map(_MSPD_BUCKETS)
    cusip = mspd["cusip"].astype("str").str.strip().str.upper()
    par = mspd["par_millions"].astype("str").str.strip()
    detail = dates.isin(months) & bucket.notna() & ~cusip.str.startswith("TOTAL", na=False)
    rows = mspd.assign(e=dates, bucket=bucket, cusip=cusip).loc[detail & par.notna() & par.ne("")]
    maturity = _utc(rows["maturity"])
    par_usd = pd.to_numeric(rows["par_millions"]) * _USD_PER_MILLION
    coupons = pd.to_numeric(rows["coupon_pct"].where(rows["bucket"].eq("NotesBonds"), 0))
    if (
        not rows["cusip"].str.fullmatch(r"[A-Z0-9]{9}", na=False).all()
        or maturity.isna().any()
        or not np.isfinite(par_usd).all()
        or not np.isfinite(coupons).all()
        or (par_usd < 0).any()
        or (coupons < 0).any()
    ):
        msg = "MSPD funded details require a CUSIP, maturity, nonnegative par and coupon"
        raise ValueError(msg)
    live = rows.assign(maturity=maturity, gross_par_usd=par_usd, coupon_pct=coupons).loc[
        (par_usd > 0) & (maturity > rows["e"])
    ]
    # Reopenings can be reported as separate funded tranches with the same CUSIP.
    keys = ["e", "cusip"]
    terms = live.loc[:, [*keys, "bucket", "maturity", "coupon_pct"]].drop_duplicates()
    if terms.duplicated(keys).any():
        msg = "MSPD tranches disagree on security type, maturity or coupon for a CUSIP"
        raise ValueError(msg)
    par_totals = live.groupby(keys, as_index=False)["gross_par_usd"].sum()
    return months, terms.merge(par_totals, on=keys, validate="one_to_one")


def _soma_rows(raw: pd.DataFrame) -> pd.DataFrame:
    soma = _source_columns(raw, tuple(_SOMA_FIELDS), "SOMA").rename(columns=_SOMA_FIELDS)
    soma = soma.assign(
        soma_asof=_utc(soma["soma_asof"]),
        cusip=soma["cusip"].astype("str").str.strip().str.upper(),
        soma_par_usd=pd.to_numeric(soma["soma_par_usd"]),
    )
    if (
        soma["soma_asof"].isna().any()
        or not soma["cusip"].str.fullmatch(r"[A-Z0-9]{9}", na=False).all()
        or soma.duplicated(["soma_asof", "cusip"]).any()
        or not soma["bucket"].isin(["NotesBonds", "Bills", "TIPS", "FRNs"]).all()
        or not np.isfinite(soma["soma_par_usd"]).all()
        or (soma["soma_par_usd"] < 0).any()
    ):
        msg = "SOMA requires unique as-of/CUSIP rows with known security types and valid par"
        raise ValueError(msg)
    return soma


def _usable_curves(gsw: pd.DataFrame) -> pd.DataFrame:
    curves = _source_columns(gsw, ("date", "available_at", *_CURVE_FIELDS), "GSW")
    times = ("date", "available_at")
    if any(not isinstance(curves[key].dtype, pd.DatetimeTZDtype) for key in times):
        msg = "GSW date and available_at must be timezone-aware"
        raise ValueError(msg)
    curves = curves.assign(
        gsw_curve_date=_utc(curves["date"]), gsw_available_at=_utc(curves["available_at"])
    ).sort_values("gsw_curve_date")
    observed = curves["gsw_curve_date"]
    available = curves["gsw_available_at"]
    if (
        observed.isna().any()
        or observed.duplicated().any()
        or available.isna().any()
        or (available < observed).any()
        or not available.is_monotonic_increasing
    ):
        msg = "GSW dates must be unique with availability in observation order"
        raise ValueError(msg)
    valid: pd.Series[bool] = (
        np.isfinite(curves.loc[:, ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "SVENPY10"]]).all(
            axis=1
        )
        & (curves["TAU1"] > 0)
        & (curves["BETA3"].eq(0) | (np.isfinite(curves["TAU2"]) & (curves["TAU2"] > 0)))
        & (curves["SVENPY10"] > -200)
    )
    fields = ["gsw_curve_date", "gsw_available_at", *_CURVE_FIELDS]
    selected: pd.DataFrame = curves.loc[valid, fields]
    return selected


def _gdp_rows(raw: pd.DataFrame) -> pd.DataFrame:
    gdp = _source_columns(raw, ("date", "gdp"), "GDP")
    starts = _utc(gdp["date"])
    usd = pd.to_numeric(gdp["gdp"]) * _USD_PER_BILLION
    if (
        starts.isna().any()
        or starts.duplicated().any()
        or not starts.dt.is_quarter_start.all()
        or not np.isfinite(usd).all()
        or (usd <= 0).any()
    ):
        msg = "GDP needs unique quarter-start dates and positive USD-bn SAAR values"
        raise ValueError(msg)
    ends = starts + QuarterEnd(startingMonth=3)
    return pd.DataFrame(
        {
            "gdp_quarter": ends,
            "gdp_usd": usd,
            "gdp_available_at": pd.DatetimeIndex(
                [gdp_publication(day) for day in ends.dt.date]
            ).as_unit("ns"),
        }
    ).sort_values("gdp_available_at")


def _monthly_inputs(
    months: pd.DatetimeIndex,
    soma: pd.DataFrame,
    gsw: pd.DataFrame,
    gdp: pd.DataFrame,
    publication_dates: Mapping[date, date],
) -> pd.DataFrame:
    calendar = pd.DataFrame(
        {
            "e": months,
            "mspd_published": pd.DatetimeIndex(
                [mspd_publication(e, publication_dates.get(e)) for e in months.date]
            ).as_unit("ns"),
            # GDP eligibility is constant from NY midnight on the first through the last
            # session of the month, so no futures bars are needed to apply the GDP lag.
            "decision_month_at": pd.DatetimeIndex(
                [_ny_instant(e + timedelta(days=1), 0) for e in months.date]
            ).as_unit("ns"),
        }
    )
    snapshots = soma[["soma_asof"]].drop_duplicates().sort_values("soma_asof")
    snapshots = snapshots.assign(
        soma_available_at=pd.DatetimeIndex(
            [soma_publication(day) for day in snapshots["soma_asof"].dt.date]
        ).as_unit("ns")
    )
    calendar = pd.merge_asof(calendar, snapshots, left_on="e", right_on="soma_asof")
    calendar = pd.merge_asof(
        calendar, _usable_curves(gsw), left_on="mspd_published", right_on="gsw_available_at"
    )
    calendar = pd.merge_asof(
        calendar, _gdp_rows(gdp), left_on="decision_month_at", right_on="gdp_available_at"
    )
    for column in ("soma_asof", "gsw_curve_date", "gdp_quarter"):
        missing = calendar.loc[calendar[column].isna(), "e"]
        if not missing.empty:
            msg = f"no usable {column} for MSPD month end {missing.iloc[0].date()}"
            raise ValueError(msg)
    if (calendar["soma_available_at"] > calendar["mspd_published"]).any():
        msg = "selected SOMA snapshot was not available at MSPD publication"
        raise ValueError(msg)
    return calendar.set_index("e")


def _private_par(market: pd.DataFrame, soma: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    holdings = calendar[["soma_asof"]].reset_index().merge(soma, on="soma_asof")
    holdings = holdings.loc[holdings["bucket"].isin(["NotesBonds", "Bills"])]
    net = market.merge(
        holdings.loc[:, ["e", "cusip", "bucket", "soma_par_usd"]],
        on=["e", "cusip", "bucket"],
        how="outer",
        validate="one_to_one",
        indicator=True,
    )
    absent = net["_merge"].eq("right_only")
    excess = net["soma_par_usd"] > net["gross_par_usd"]
    for flag, reason in ((absent, "absent from the live MSPD detail"), (excess, "above MSPD par")):
        for e, rows in net.loc[flag].groupby("e"):
            _LOG.warning(
                "MSPD %s: SOMA CUSIPs %s (%d): %s", e, reason, len(rows), ", ".join(rows["cusip"])
            )
    return net.loc[~absent].assign(
        private_par_usd=(net["gross_par_usd"] - net["soma_par_usd"].fillna(0)).clip(lower=0)
    )


def _coupon_date(maturity: date, periods_back: int) -> date:
    year, month0 = divmod(12 * maturity.year + maturity.month - 1 - 6 * periods_back, 12)
    month = month0 + 1
    last_day = monthrange(year, month)[1]
    is_eom = maturity.day == monthrange(maturity.year, maturity.month)[1]
    return date(year, month, last_day if is_eom else min(maturity.day, last_day))


def _coupon_timing(settle: date, maturity: date) -> tuple[float, int]:
    months = 12 * (maturity.year - settle.year) + maturity.month - settle.month
    periods_back = months // 6
    next_coupon = _coupon_date(maturity, periods_back)
    if next_coupon <= settle:
        periods_back -= 1
        next_coupon = _coupon_date(maturity, periods_back)
    previous_coupon = _coupon_date(maturity, periods_back + 1)
    fraction = 0.5 * (next_coupon - settle).days / (next_coupon - previous_coupon).days
    return fraction, periods_back + 1


def _durations(e: date, bonds: pd.DataFrame, curve: pd.DataFrame) -> NDArray[np.float64]:
    # Actual/actual coupon periods, regular semiannual payments, and par of one.
    timing = [_coupon_timing(e, maturity) for maturity in bonds["maturity"].dt.date]
    first, counts = zip(*timing, strict=True)
    periods = np.arange(max(counts))
    times = np.asarray(first)[:, None] + periods / 2
    last = np.asarray(counts)[:, None] - 1
    paid = periods <= last
    cash = (bonds["coupon_pct"].to_numpy(dtype=np.float64)[:, None] / 200) * paid
    cash += periods == last

    # Reuse the GSW evaluator at the distinct fractional maturities in this month.
    maturities, indices = np.unique(times[paid], return_inverse=True)
    zero_rates = np.fromiter(
        (
            zero_yield(curve, float(years)).to_numpy(dtype=np.float64)[0] / 100
            for years in maturities
        ),
        dtype=np.float64,
        count=len(maturities),
    )
    rates = np.zeros_like(times)
    rates[paid] = zero_rates[indices]
    price = (cash * np.exp(-rates * times)).sum(axis=1)

    # The bond's curve price lies between flat prices at the lowest and highest
    # zero rates. Bisect in continuous yield, then convert to semiannual modified duration.
    low = np.min(np.where(paid, rates, np.inf), axis=1)
    high = np.max(np.where(paid, rates, -np.inf), axis=1)
    for _ in range(40):
        mid = (low + high) / 2
        price_at_mid = (cash * np.exp(-mid[:, None] * times)).sum(axis=1)
        low = np.where(price_at_mid > price, mid, low)
        high = np.where(price_at_mid > price, high, mid)
    flat_cc = (low + high) / 2
    pv = cash * np.exp(-flat_cc[:, None] * times)
    modified = (pv * times).sum(axis=1) / pv.sum(axis=1) / np.exp(flat_cc / 2)
    short = bonds["maturity"] <= pd.Timestamp(e, tz="UTC") + MonthEnd(1)
    return np.where(short.to_numpy(), times[:, 0], modified)


def _ten_year_duration(par_yield_pct: float) -> float:
    rate = par_yield_pct / 100
    return float(-np.expm1(-20 * np.log1p(rate / 2)) / rate) if rate else 10.0


def _tye_weights(bonds: pd.DataFrame, curve: pd.DataFrame) -> pd.Series[float]:
    e = bonds["e"].dt.date.iloc[0]
    yield_pct = float(curve["SVENPY10"].to_numpy(dtype=np.float64)[0])
    return pd.Series(_durations(e, bonds, curve) / _ten_year_duration(yield_pct), index=bonds.index)


def _monthly_totals(net: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    coupons = net.loc[net["bucket"].eq("NotesBonds")]
    if not calendar.index.isin(coupons["e"]).all():
        msg = "each MSPD month must have funded nominal coupons"
        raise ValueError(msg)
    weights = pd.concat(
        [_tye_weights(bonds, calendar.loc[[e]]) for e, bonds in coupons.groupby("e")]
    )
    coupon_totals = (
        coupons.assign(
            tye_gross=coupons["gross_par_usd"] * weights,
            tye_private=coupons["private_par_usd"] * weights,
        )
        .groupby("e")
        .agg(
            n_securities=("cusip", "size"),
            coupons_gross_par=("gross_par_usd", "sum"),
            coupons_private_par=("private_par_usd", "sum"),
            tye_gross=("tye_gross", "sum"),
            tye_private=("tye_private", "sum"),
        )
    )
    bills = (
        net.loc[net["bucket"].eq("Bills")]
        .groupby("e")
        .agg(bills_gross=("gross_par_usd", "sum"), bills_private=("private_par_usd", "sum"))
        .reindex(calendar.index, fill_value=0.0)
    )
    return coupon_totals.join(bills)


def build_monthly_supply(
    mspd: pd.DataFrame,
    soma: pd.DataFrame,
    gsw: pd.DataFrame,
    gdp: pd.DataFrame,
    *,
    publication_dates: Mapping[date, date] | None = None,
) -> pd.DataFrame:
    """Build one row per MSPD month end from July 2003 onward.

    Args:
        mspd: MSPD table 3 details, with outstanding in USD millions.
        soma: NY Fed Treasury holdings by CUSIP and weekly as-of date, in USD par.
        gsw: Nominal curve from ``load_gsw_curve``. Use rows available by MSPD publication.
        gdp: FRED GDP in USD billions SAAR, labeled by quarter start. Use the latest
            eligible quarter for the following month's 15:00 New York decision.
        publication_dates: Verified Fiscal Data release dates keyed by MSPD month end.

    Returns:
        Month-end rows in ascending order. Dates and timestamps use UTC, dollar
        amounts are in USD, TYE are USD of ten-year equivalents, and ratios are unitless.
    """
    months, market = _mspd_rows(mspd)
    holdings = _soma_rows(soma)
    calendar = _monthly_inputs(months, holdings, gsw, gdp, publication_dates or {})
    totals = _monthly_totals(_private_par(market, holdings, calendar), calendar)
    monthly = (
        calendar.loc[:, ["mspd_published", "soma_asof", "gsw_curve_date"]]
        .join(totals)
        .join(calendar.loc[:, ["gdp_quarter", "gdp_usd"]])
        .reset_index()
    )
    return monthly.assign(
        ratio_gross=monthly["tye_gross"] / monthly["gdp_usd"],
        ratio_private=monthly["tye_private"] / monthly["gdp_usd"],
    )
