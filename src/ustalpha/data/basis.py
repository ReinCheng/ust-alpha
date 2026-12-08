"""Daily cash Treasury versus dated CME futures basis. See research/data_reports/basis.md."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from math import floor, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final, cast

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

from ustalpha.config import DATA_DIR
from ustalpha.data import cash, store

FIRST_SESSION: Final = date(2018, 1, 2)
BASIS_PATH: Final = DATA_DIR / "derived" / "basis" / "v1"
MONTH_CODES: Final = {"H": 3, "M": 6, "U": 9, "Z": 12}
FUNDING_TYPES: Final = ("SOFR", "BGCR", "TGCR", "EFFR")
SOFR_AND_GC: Final = ("sofr", "bgcr", "tgcr")
_SHORT_NOTES: Final = frozenset({"ZT", "Z3N", "ZF"})


@dataclass(frozen=True, slots=True, kw_only=True)
class _Grade:
    minimum_months: int
    maximum_months: int | None = None  # exclusive, measured from the start of delivery month
    original_months: int | None = None  # inclusive
    cf_months: int = 3
    face_usd: int = 100_000


# CBOT chapters 21, 39, 20, 19, 26, 18 and 40, verified 2026-12-08 (links in the data report).
_GRADES: Final = {
    "ZT": _Grade(
        minimum_months=21, maximum_months=25, original_months=63, cf_months=1, face_usd=200_000
    ),
    "Z3N": _Grade(
        minimum_months=33, maximum_months=37, original_months=84, cf_months=1, face_usd=200_000
    ),
    "ZF": _Grade(minimum_months=50, original_months=63, cf_months=1),
    "ZN": _Grade(minimum_months=78, original_months=120),
    "TN": _Grade(minimum_months=113, original_months=120),
    "ZB": _Grade(minimum_months=180, maximum_months=300),
    "UB": _Grade(minimum_months=300),
}
ROOTS: Final = tuple(_GRADES)
CONTRACT_FACE_USD: Final = {root: grade.face_usd for root, grade in _GRADES.items()}
_CONTRACT_KEY: Final = ["root", "contract_month"]
_CTD_KEY: Final = [*_CONTRACT_KEY, "snapshot"]
_MARK_KEY: Final = [*_CTD_KEY, "session_date"]
_MASTER_COLUMNS: Final = [
    "cusip",
    "security_type",
    "term_years",
    "coupon_pct",
    "issue_date",
    "dated_date",
    "first_coupon_date",
    "maturity",
    "call_date",
]
_UTC_DTYPE: Final = "datetime64[ns, UTC]"


def _grade(root: str, contract_month: date) -> _Grade:
    if (
        root not in _GRADES
        or contract_month.day != 1
        or contract_month.month not in MONTH_CODES.values()
    ):
        msg = "Expected a supported CME Treasury root and the first day of a quarterly month"
        raise ValueError(msg)
    return _GRADES[root]


def conversion_factor(root: str, coupon_pct: float, contract_month: date, maturity: date) -> float:
    """CME 6% conversion factor, rounded to four decimals, for a coupon in percent.

    Args:
        root: CME Globex Treasury futures root.
        coupon_pct: Annual coupon in percent.
        contract_month: First calendar day of the named delivery month.
        maturity: Maturity date, or first call when specified by the contract grade.
    """
    grade = _grade(root, contract_month)
    if maturity < contract_month or not isfinite(coupon_pct) or coupon_pct < 0:
        msg = "Conversion factor needs a nonnegative coupon and maturity in or after delivery month"
        raise ValueError(msg)
    whole_months = (
        (maturity.year - contract_month.year) * 12 + maturity.month - contract_month.month
    )
    years, months = divmod(whole_months // grade.cf_months * grade.cf_months, 12)
    coupon = floor(coupon_pct * 8 + 0.5) / 800
    stub = months if months < 7 else months - 6
    discount = 1.03 ** (-(2 * years + (months >= 7)))
    dirty = (coupon / 2 + discount + coupon / 0.06 * (1 - discount)) * 1.03 ** (-stub / 6)
    accrued = coupon / 2 * (1 - stub / 6)
    return float(floor((dirty - accrued) * 10_000 + 0.5)) / 10_000


def _reopened_notes(auctions: pd.DataFrame, original_months: int) -> pd.Series:
    eligible = auctions["reopening"] & auctions["security_type"].eq("note")
    notes = auctions.loc[eligible, ["cusip", "security_term", "issue_date"]]
    term = notes["security_term"].map(cash.term_years)
    return notes.loc[term.le(original_months / 12)].groupby("cusip")["issue_date"].min()


def _note_issue(
    bonds: pd.DataFrame, auctions: pd.DataFrame, original_months: int, *, allow_reopening: bool
) -> pd.Series:
    new_note = bonds["security_type"].eq("note") & bonds["term_years"].le(original_months / 12)
    eligible = bonds["issue_date"].where(new_note)
    if allow_reopening:
        reopened = _reopened_notes(auctions, original_months).reindex(bonds["cusip"])
        eligible = eligible.fillna(reopened.set_axis(bonds.index))
    return eligible


def deliverable_basket(
    root: str, contract_month: date, securities: pd.DataFrame, auctions: pd.DataFrame
) -> pd.DataFrame:
    """CME grade from the master and reopenings, including CF and earliest eligible issue date.

    Args:
        root: CME Globex Treasury futures root.
        contract_month: First calendar day of the named delivery month.
        securities: Static security terms from ``cash.securities``.
        auctions: Auction terms and issue dates from ``cash.auctions``.

    Returns:
        Security terms and conversion factors, with an ``eligible_from`` calendar date to
        compare against each session label before attaching market observations.
    """
    grade = _grade(root, contract_month)
    bonds = securities.loc[:, _MASTER_COLUMNS].copy()
    term_end = bonds["maturity"]
    maximum = grade.maximum_months
    original = grade.original_months
    eligible_from = bonds["issue_date"].where(bonds["security_type"].eq("bond"))
    if original is not None:
        allow_reopening = root in _SHORT_NOTES or contract_month >= date(2026, 3, 1)
        eligible_from = _note_issue(bonds, auctions, original, allow_reopening=allow_reopening)
        if root == "Z3N" and contract_month <= date(2020, 9, 1):
            legacy = _note_issue(bonds, auctions, 63, allow_reopening=True)
            if contract_month == date(2020, 9, 1):
                change = pd.Timestamp("2020-07-13")
                expanded = eligible_from.mask(eligible_from.lt(change), change)
                eligible_from = pd.concat([legacy, expanded], axis="columns").min(axis="columns")
            else:
                eligible_from = legacy
        if root == "ZN" and contract_month >= date(2023, 9, 1):
            maximum = 96
    if root == "ZB":
        term_end = bonds["call_date"].fillna(term_end)
    month = pd.Timestamp(contract_month)
    eligible = eligible_from.notna() & term_end.ge(
        month + pd.DateOffset(months=grade.minimum_months)
    )
    if maximum is not None:
        eligible &= bonds["maturity"].lt(month + pd.DateOffset(months=maximum))
    out = bonds.assign(eligible_from=eligible_from, cf_term_end=term_end).loc[eligible]
    if out["coupon_pct"].isna().any():
        msg = f"Missing coupon in the eligible {root} {contract_month:%Y-%m} basket"
        raise ValueError(msg)
    factors = [
        conversion_factor(root, coupon, contract_month, end.date())
        for coupon, end in zip(out["coupon_pct"], out["cf_term_end"], strict=True)
    ]
    return out.assign(conversion_factor=factors)


@cache
def _fedwire(year: int) -> np.busdaycalendar:
    # Reserve Banks open on Friday before a Saturday holiday. Juneteenth starts in 2022.
    holidays = USFederalHolidayCalendar().holidays(
        f"{year - 1}-01-01", f"{year + 1}-12-31", return_name=True
    )
    saturday = {(1, 1), (6, 19), (7, 4), (11, 11), (12, 25)}
    closed = []
    for day, name in zip(pd.DatetimeIndex(holidays.index), holidays, strict=True):
        next_day = day + timedelta(days=1)
        if day.weekday() == 4 and (next_day.month, next_day.day) in saturday:
            continue
        if name == "Juneteenth National Independence Day" and day.year < 2022:
            continue
        closed.append(day.date())
    return np.busdaycalendar(holidays=np.asarray(closed, dtype="datetime64[D]"))


@cache
def last_delivery_date(root: str, contract_month: date) -> date:
    """CME last delivery date as a calendar label for a quarterly futures contract."""
    _grade(root, contract_month)
    next_month = pd.Timestamp(contract_month) + pd.offsets.MonthBegin()
    fedwire = _fedwire(contract_month.year)
    if root in _SHORT_NOTES:
        # Good Friday can be a valid Treasury delivery day in early April (CME SER-9590).
        result = np.busday_offset(
            np.datetime64(next_month.date()), 2, roll="forward", busdaycal=fedwire
        )
    else:
        month_end = next_month - pd.Timedelta(days=1)
        good_friday = GoodFriday.dates(pd.Timestamp(contract_month), month_end)
        holidays = np.concatenate((fedwire.holidays, good_friday.to_numpy(dtype="datetime64[D]")))
        result = np.busday_offset(
            np.datetime64(month_end.date()), 0, roll="backward", holidays=holidays
        )
    return cast("date", result.item())


_MARKS_SQL: Final = """
WITH minutes AS (
    SELECT s.root, s.session_date, s.symbol, p.instrument_id, p.ts,
           p.available_at AS futures_available_at, p.close AS futures_px
    FROM rates_1m p JOIN basis_schedule s ON p.root = s.root AND p.session_date = s.session_date
        AND p.symbol = s.symbol AND p.instrument_id = s.front_id AND s.contract_position = 'front'
    WHERE p.root = ANY($roots) AND p.year BETWEEN $y0 AND $y1
        AND p.session_date BETWEEN $lo AND $hi
    UNION ALL
    SELECT s.root, s.session_date, s.symbol, p.instrument_id, p.ts_event AS ts,
           p.ts_event + INTERVAL 1 MINUTE AS futures_available_at, p.close AS futures_px
    FROM norm_ohlcv_1m p JOIN basis_schedule s ON p.root = s.root
        AND p.session_date = s.session_date AND p.symbol = s.symbol AND s.contract_position = 'next'
    WHERE p.root = ANY($roots) AND p.year BETWEEN $y0 AND $y1
        AND p.session_date BETWEEN $lo AND $hi
), clocked AS (
    SELECT *, CAST(timezone('America/New_York', ts) AS TIME) AS ny_time
    FROM minutes WHERE CAST(timezone('America/New_York', ts) AS DATE) = session_date
        AND isfinite(futures_px) AND futures_px > 0
), picked AS (
    SELECT * EXCLUDE (ny_time), ts + INTERVAL 1 MINUTE AS futures_mark_at,
           CASE WHEN ny_time = TIME '11:29:00' THEN 'survey' ELSE 'eod' END AS snapshot
    FROM clocked
    WHERE ny_time = TIME '11:29:00' OR ny_time BETWEEN TIME '14:59:00' AND TIME '15:29:00'
    QUALIFY row_number() OVER (
        PARTITION BY root, session_date, symbol, snapshot ORDER BY ts DESC, instrument_id
    ) = 1
)
SELECT s.* EXCLUDE (front_id), t.snapshot,
       p.* EXCLUDE (root, session_date, symbol, snapshot, ts)
FROM basis_schedule s CROSS JOIN (VALUES ('survey'), ('eod')) t(snapshot)
LEFT JOIN picked p USING (root, session_date, symbol, snapshot)
"""


def _dated_schedule(front: pd.DataFrame) -> pd.DataFrame:
    day = pd.to_datetime(front["session_date"]).astype("datetime64[ns]")
    delivery_code = front["symbol"].str.slice(-2, -1)
    month = delivery_code.map(MONTH_CODES)
    digit = pd.to_numeric(front["symbol"].str.slice(-1))
    year = day.dt.year + (digit - day.dt.year) % 10
    delivery = pd.to_datetime({"year": year, "month": month, "day": 1})
    invalid = delivery.isna() | delivery.lt(day.dt.to_period("M").dt.start_time)
    invalid |= delivery.gt(day + pd.DateOffset(years=1)) | front["symbol"].str.slice(stop=-2).ne(
        front["root"]
    )
    if invalid.any():
        msg = "Treasury roll table contains an invalid dated outright symbol"
        raise ValueError(msg)
    upcoming = delivery + pd.offsets.MonthBegin(3)
    next_code = upcoming.dt.month.map({month: code for code, month in MONTH_CODES.items()})
    return pd.concat(
        [
            front.assign(contract_month=delivery, contract_position="front"),
            front.assign(
                contract_month=upcoming,
                contract_position="next",
                symbol=front["root"] + next_code + (upcoming.dt.year % 10).astype(str),
            ),
        ],
        ignore_index=True,
    )


def read_futures_marks(
    start: date = FIRST_SESSION,
    end: date | None = None,
    *,
    data: Path = DATA_DIR,
    panel_version: str | None = None,
) -> pd.DataFrame:
    """Front and next-quarter contract marks in points per 100, or null where a mark is absent.

    Select the front from the prior-volume roll table and the immediately following quarterly
    expiry from the normalized outright panel. Use completed 11:30 and 15:00-15:30 New York
    minute closes, with UTC mark and availability times. Bounds are inclusive session labels.
    """
    if end is not None and end < start:
        msg = "Futures mark end must be on or after start"
        raise ValueError(msg)
    with store.connect(data, panel_version) as con:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        needed = {"rolls", "rates_1m", "norm_ohlcv_1m"}
        if missing := needed - tables:
            msg = f"Missing local basis source tables: {', '.join(sorted(missing))}"
            raise FileNotFoundError(msg)
        front = con.execute(
            """
            SELECT root, CAST(session_date AS DATE) AS session_date, front_symbol AS symbol,
                   CAST(front_id AS UINTEGER) AS front_id
            FROM rolls WHERE root = ANY($roots) AND session_date BETWEEN $lo AND $hi
                      AND front_id IS NOT NULL AND front_symbol IS NOT NULL
            """,
            {"roots": list(ROOTS), "lo": start, "hi": end or date.max},
        ).df()
        if front.empty or front.duplicated(["root", "session_date"]).any():
            msg = "Expected one roll-table outright per root and session, with nonempty coverage"
            raise ValueError(msg)
        con.register("basis_schedule", _dated_schedule(front))
        last = pd.Timestamp(front["session_date"].max()).date()
        marks = con.execute(
            _MARKS_SQL,
            {"roots": list(ROOTS), "lo": start, "hi": last, "y0": start.year, "y1": last.year},
        ).df()
    marks = marks.assign(
        session_date=marks["session_date"].astype("datetime64[ns]"),
        contract_month=marks["contract_month"].astype("datetime64[ns]"),
        futures_mark_at=pd.to_datetime(marks["futures_mark_at"], utc=True).astype(_UTC_DTYPE),
        futures_available_at=pd.to_datetime(marks["futures_available_at"], utc=True).astype(
            _UTC_DTYPE
        ),
    )
    if marks["futures_available_at"].lt(marks["futures_mark_at"]).any():
        msg = "A futures mark is dated before its minute closes"
        raise ValueError(msg)
    return marks.sort_values(_MARK_KEY, ignore_index=True)


def available_at(cash_at: pd.Series, futures_at: pd.Series) -> pd.Series:
    """Latest UTC release of two required legs. Missing release in either leg yields NaT."""
    return cash_at.where(cash_at.ge(futures_at), futures_at).where(
        cash_at.notna() & futures_at.notna()
    )


def _cash_marks(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    keys = ["session_date", "snapshot"]
    columns = {"survey": ("buy_px", "buy_sell_available_at"), "eod": ("eod_px", "eod_available_at")}
    long = pd.concat(
        [
            prices[["date", "cusip", px, clock]]
            .set_axis(["session_date", "cusip", "cash_px", "cash_available_at"], axis="columns")
            .assign(snapshot=snapshot)
            for snapshot, (px, clock) in columns.items()
        ],
        ignore_index=True,
    ).astype({"cash_available_at": _UTC_DTYPE})
    clock = long[[*keys, "cash_available_at"]].drop_duplicates()
    if (
        clock.duplicated(keys).any()
        or (long["cash_px"].notna() & long["cash_available_at"].isna()).any()
    ):
        msg = "Expected a shared FedInvest release clock per price date and snapshot"
        raise ValueError(msg)
    return long.drop(columns="cash_available_at"), clock


def _with_funding(marks: pd.DataFrame, rates: pd.DataFrame) -> pd.DataFrame:
    out = marks.copy()
    for kind in FUNDING_TYPES:
        name = kind.lower()
        source = rates.loc[rates["rate_type"].eq(kind), ["date", "available_at", "rate_pct"]]
        source = (
            source.dropna()
            .sort_values("date", ignore_index=True)
            .astype({"date": _UTC_DTYPE, "available_at": _UTC_DTYPE})
        )
        observed = source["date"]
        published = source["available_at"]
        if observed.duplicated().any() or not published.is_monotonic_increasing:
            msg = f"Expected unique, publication-ordered observations for {kind}"
            raise ValueError(msg)
        asof = marks["available_at"]
        session = marks["session_date"].dt.tz_localize("UTC")
        index = (
            np.minimum(
                observed.searchsorted(session, side="right"),
                published.searchsorted(asof, side="right"),
            )
            - 1
        )
        matched = source.reindex(np.where(asof.notna(), index, -1)).set_axis(marks.index)
        out[f"{name}_bp"] = matched["rate_pct"] * 100
        out[f"{name}_date"] = matched["date"].dt.tz_localize(None)
        out[f"{name}_available_at"] = matched["available_at"]
    return out


def _date_array(series: pd.Series) -> NDArray[np.datetime64]:
    return np.asarray(series, dtype="datetime64[D]")


def _coupon_clock(
    days: NDArray[np.datetime64], maturity: NDArray[np.datetime64]
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.datetime64]]:
    prev, nxt, n = cash.coupon_period(days, maturity)
    fraction = (days - prev).astype(float) / (nxt - prev).astype(float)
    return fraction, fraction - n, nxt


@dataclass(frozen=True, slots=True, kw_only=True)
class _CouponSchedule:
    maturity: NDArray[np.datetime64]
    first: NDArray[np.datetime64]
    half_coupon: NDArray[np.float64]
    first_amount: NDArray[np.float64]
    dated_periods: NDArray[np.float64]


def _coupons(frame: pd.DataFrame) -> _CouponSchedule:
    maturity = _date_array(frame["maturity"])
    dated = _date_array(frame["dated_date"])
    first = _date_array(frame["first_coupon_date"])
    _, dated_periods, nominal_first = _coupon_clock(dated, maturity)
    first = np.where(np.isnat(first), nominal_first, first)
    _, first_periods, _ = _coupon_clock(first, maturity)
    half_coupon = frame["coupon_pct"].to_numpy(float) / 2
    return _CouponSchedule(
        maturity=maturity,
        first=first,
        half_coupon=half_coupon,
        first_amount=half_coupon * (first_periods - dated_periods),
        dated_periods=dated_periods,
    )


def _accrued(days: NDArray[np.datetime64], coupons: _CouponSchedule) -> NDArray[np.float64]:
    fraction, periods, _ = _coupon_clock(days, coupons.maturity)
    return coupons.half_coupon * np.where(
        days < coupons.first, periods - coupons.dated_periods, fraction
    )


def _financing_terms(frame: pd.DataFrame) -> pd.DataFrame:
    """ACT/360 term and cash income, using ACT/ACT accrued and cash payment dates."""
    settle = _date_array(frame["cash_settle_date"])
    delivery = _date_array(frame["last_delivery_date"])
    coupons = _coupons(frame)
    _, _, nominal = _coupon_clock(settle, coupons.maturity)
    nominal = np.maximum(nominal, coupons.first)
    calendar = _fedwire(pd.Timestamp(frame["session_date"].iloc[0]).year)
    payments = np.zeros(len(frame))
    payment_days = np.zeros(len(frame))
    due = nominal <= delivery
    while due.any():
        paid = np.busday_offset(nominal[due], 0, roll="forward", busdaycal=calendar)
        amount = np.where(
            nominal[due] == coupons.first[due], coupons.first_amount[due], coupons.half_coupon[due]
        )
        remaining = (delivery[due] - paid).astype(float)
        payments[due] += amount
        payment_days[due] += amount * remaining
        _, _, nominal[due] = _coupon_clock(nominal[due], coupons.maturity[due])
        due = nominal <= delivery
    accrued_cash = _accrued(settle, coupons)
    income = _accrued(delivery, coupons) - accrued_cash + payments
    days = (delivery - settle).astype(float)
    financed = ((frame["cash_px"].to_numpy(float) + accrued_cash) * days - payment_days) / 360
    return pd.DataFrame(
        {"income_pts": income, "financed": np.where(financed > 0, financed, np.nan)},
        index=frame.index,
    )


def _price_deliverables(frame: pd.DataFrame) -> pd.DataFrame:
    priced = frame["cash_px"].gt(0) & np.isfinite(frame["cash_px"]) & frame["available_at"].notna()
    gross = (frame["cash_px"] - frame["futures_px"] * frame["conversion_factor"]).where(priced)
    financed = (
        gross.notna()
        & frame["cash_settle_date"].lt(frame["last_delivery_date"])
        & frame["dated_date"].le(frame["cash_settle_date"])
    )
    terms = [
        _financing_terms(group)
        for _, group in frame.loc[financed].groupby(frame["session_date"].dt.year)
    ]
    inputs = (
        pd.concat(terms).reindex(frame.index)
        if terms
        else pd.DataFrame(np.nan, index=frame.index, columns=["income_pts", "financed"])
    )
    income, exposure = inputs["income_pts"], inputs["financed"]
    fields = {"gross_basis_pts": gross, "implied_repo_bp": 10_000 * (income - gross) / exposure}
    for rate in SOFR_AND_GC:
        carry = income - exposure * frame[f"{rate}_bp"] / 10_000
        fields[f"carry_{rate}_pts"] = carry
        fields[f"net_basis_{rate}_pts"] = gross - carry
    return frame.assign(**fields)


def _odd_first_dv01(frame: pd.DataFrame, schedule: _CouponSchedule) -> NDArray[np.float64]:
    settle = _date_array(frame["cash_settle_date"])
    _, settle_periods, _ = _coupon_clock(settle, schedule.maturity)
    _, first_periods, _ = _coupon_clock(schedule.first, schedule.maturity)
    whole, fraction = np.divmod(first_periods - settle_periods, 1)
    dirty = frame["cash_px"].to_numpy(float) + _accrued(settle, schedule)

    def present_value(yield_pct: NDArray[np.float64]) -> NDArray[np.float64]:
        rest = cash.price_from_yield(
            yield_pct, frame["coupon_pct"], schedule.maturity, schedule.first
        )
        rate = yield_pct / 200
        return (rest + schedule.first_amount) / ((1 + rate) ** whole * (1 + fraction * rate))

    low, high = np.full(len(frame), -50.0), np.full(len(frame), 200.0)
    for _ in range(50):
        mid = (low + high) / 2
        yield_too_low = present_value(mid) > dirty
        low, high = np.where(yield_too_low, mid, low), np.where(yield_too_low, high, mid)
    ytm = (low + high) / 2
    return present_value(ytm - 0.005) - present_value(ytm + 0.005)


def _ctd_dv01(frame: pd.DataFrame) -> pd.Series:
    settle = _date_array(frame["cash_settle_date"])
    maturity = _date_array(frame["maturity"])
    coupon = frame["coupon_pct"]
    ytm = cash.yield_from_price(frame["cash_px"], coupon, maturity, settle)
    dv01 = cash.price_from_yield(ytm - 0.005, coupon, maturity, settle) - cash.price_from_yield(
        ytm + 0.005, coupon, maturity, settle
    )
    schedule = _coupons(frame)
    odd = (settle < schedule.first) & ~np.isclose(schedule.first_amount, schedule.half_coupon)
    if odd.any():
        subset = frame.loc[odd]
        dv01[odd] = _odd_first_dv01(subset, _coupons(subset))
    return pd.Series(
        dv01 * frame["root"].map(CONTRACT_FACE_USD).to_numpy(float) / 100, index=frame.index
    )


def _with_ctd(frame: pd.DataFrame, marks: pd.DataFrame) -> pd.DataFrame:
    counts = frame.groupby(_MARK_KEY).agg(
        n_deliverables=("cusip", "size"),
        n_priced=("gross_basis_pts", "count"),
        n_implied_repo=("implied_repo_bp", "count"),
    )
    winners = (
        frame.loc[frame["implied_repo_bp"].notna()]
        .sort_values(["implied_repo_bp", "cusip"], ascending=[False, True])
        .drop_duplicates(_MARK_KEY)
    )
    dv01 = _ctd_dv01(winners) if not winners.empty else pd.Series(dtype=float)
    winners = winners.assign(
        ctd_irr_bp=winners["implied_repo_bp"],
        ctd_irr_minus_sofr_bp=winners["implied_repo_bp"] - winners["sofr_bp"],
        ctd_dv01_usd=dv01,
        futures_dv01_usd=dv01 / winners["conversion_factor"],
    ).rename(columns={"cusip": "ctd_cusip"})
    ctd_columns = [
        "ctd_cusip",
        "ctd_irr_bp",
        "ctd_irr_minus_sofr_bp",
        "ctd_dv01_usd",
        "futures_dv01_usd",
    ]
    states = (
        marks[[*_MARK_KEY, "available_at"]]
        .merge(winners[[*_MARK_KEY, *ctd_columns]], on=_MARK_KEY, how="left", validate="one_to_one")
        .sort_values(_MARK_KEY)
    )
    previous = states.groupby(_CTD_KEY)[["ctd_cusip", "available_at"]].shift()
    current = states["ctd_cusip"]
    comparable = current.notna() & previous["ctd_cusip"].notna()
    comparable &= previous["available_at"].le(states["available_at"])
    switches = current.ne(previous["ctd_cusip"]).astype("boolean").where(comparable)
    summary = states.drop(columns="available_at").assign(ctd_switch=switches).set_index(_MARK_KEY)
    summary = summary.join(counts)
    return frame.join(summary, on=_MARK_KEY, validate="many_to_one")


def build_panel(
    marks: pd.DataFrame,
    prices: pd.DataFrame,
    securities: pd.DataFrame,
    auctions: pd.DataFrame,
    rates: pd.DataFrame,
) -> pd.DataFrame:
    """Build eligible CUSIP rows per dated contract, session and price snapshot.

    Args:
        marks: Dated front and next marks from ``read_futures_marks``.
        prices: Same-day FedInvest BUY and EOD cash prices with release times.
        securities: Static security terms from ``cash.securities``.
        auctions: Auction terms and issue dates from ``cash.auctions``.
        rates: NY Fed reference rates in percent with publication times.

    Returns:
        Unique deliverable rows with basis and carry in points per $100 par, annual ACT/360
        rates in bp, and USD DV01 for one contract's par. ``available_at`` is UTC.
    """
    if securities["cusip"].duplicated().any():
        msg = "Expected a unique security master CUSIP"
        raise ValueError(msg)
    quotes, release = _cash_marks(prices)
    marks = marks.merge(
        release, on=["session_date", "snapshot"], how="left", validate="many_to_one"
    )
    marks = _with_funding(
        marks.assign(
            available_at=available_at(marks["cash_available_at"], marks["futures_available_at"])
        ),
        rates,
    )
    baskets = pd.concat(
        [
            deliverable_basket(root, month.date(), securities, auctions).assign(
                root=root,
                contract_month=month,
                last_delivery_date=pd.Timestamp(last_delivery_date(root, month.date())),
            )
            for root, month in marks[_CONTRACT_KEY]
            .drop_duplicates()
            .itertuples(index=False, name=None)
        ],
        ignore_index=True,
    )
    frame = marks.merge(baskets, on=_CONTRACT_KEY, validate="many_to_many")
    frame = frame.loc[frame["eligible_from"].le(frame["session_date"])].merge(
        quotes, on=["session_date", "snapshot", "cusip"], how="left", validate="many_to_one"
    )
    if frame.empty:
        msg = "No eligible Treasury deliverables in the scheduled contract months"
        raise ValueError(msg)
    calendar_days = frame["session_date"].drop_duplicates()
    settlements = pd.concat(
        [
            pd.Series(
                pd.to_datetime(
                    np.busday_offset(
                        _date_array(group), 1, roll="backward", busdaycal=_fedwire(int(year))
                    )
                ),
                index=pd.DatetimeIndex(group),
            )
            for year, group in calendar_days.groupby(calendar_days.dt.year)
        ]
    ).astype("datetime64[ns]")
    frame = frame.assign(cash_settle_date=frame["session_date"].map(settlements))
    frame = _with_ctd(_price_deliverables(frame), marks)
    return frame.drop(columns=["cash_px", "futures_px"]).sort_values(
        [*_MARK_KEY, "cusip"], ignore_index=True
    )


def write_basis(frame: pd.DataFrame, output: Path = BASIS_PATH) -> Sequence[Path]:
    """Write zstd annual Parquet partitions as a new version, published after all writes succeed."""
    if frame.empty:
        msg = "Cannot write an empty basis dataset"
        raise ValueError(msg)
    if output.exists():
        msg = f"Basis output already exists: {output}"
        raise FileExistsError(msg)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".basis-") as staging:
        temporary = Path(staging)
        parts = []
        for year, group in frame.groupby(frame["session_date"].dt.year, sort=True):
            part = Path(f"year={year}") / "part.parquet"
            (temporary / part).parent.mkdir()
            group.to_parquet(temporary / part, index=False, compression="zstd")
            parts.append(output / part)
        temporary.rename(output)
    return parts
