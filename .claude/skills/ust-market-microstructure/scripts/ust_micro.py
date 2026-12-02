#!/usr/bin/env python3
"""US Treasury microstructure calculators: ticks, price/yield, DV01, delivery, clock.

Every figure is a function of its inputs. Contract metadata is the table in ``SPECS``,
checked against CME Group pages cited in ``references/sources.md``. A live specs page
wins if it disagrees. Prices are percent of par (points). Yields are annual decimals,
semi-annually compounded for notes and bonds. Money-market rates use actual/360.

Library functions and a CLI. Third-party imports: none (Python 3.11+ standard library).
"""

from __future__ import annotations

import argparse
import calendar
import json
import math
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# Outright minimum ticks only. Intermonth spread ticks are finer and have changed;
# read them from the current contract-specs page. See references/futures.md.
_QUARTER_DIGIT = {0: 0.0, 2: 0.25, 5: 0.5, 7: 0.75}

# Research partition of the CME session. Not an exchange definition.
# Intervals are [start, end) in America/New_York local time. 18:00-24:00 is handled
# in ``session_bucket`` because ``time`` has no 24:00 value.
_SESSION_CUTS: tuple[tuple[time, time, str], ...] = (
    (time(0, 0), time(2, 0), "asia"),
    (time(2, 0), time(7, 0), "london"),
    (time(7, 0), time(8, 20), "ny_pre"),
    (time(8, 20), time(10, 30), "ny_data"),
    (time(10, 30), time(13, 0), "ny_mid"),
    (time(13, 0), time(15, 0), "ny_afternoon"),
    (time(15, 0), time(17, 0), "ny_late"),
)

# Usual clock times. Auction closes are the usual competitive deadlines; the
# offering announcement can move them. See references/calendar-and-events.md.
CLOCKS: tuple[tuple[str, time], ...] = (
    ("bls_pfei", time(8, 30)),
    ("bls_other", time(10, 0)),
    ("bill_auction_usual", time(11, 30)),
    ("coupon_auction_usual", time(13, 0)),
    ("fomc_statement", time(14, 0)),
    ("fomc_presser", time(14, 30)),
    ("cme_treasury_settle", time(15, 0)),
)

LONG_DELIVERY = frozenset({"ZN", "TN", "TWE", "ZB", "UB"})
SHORT_DELIVERY = frozenset({"ZT", "Z3N", "ZF"})
_QUOTE = re.compile(r"^(\d+)-(\d{2})(\d)?$")


@dataclass(frozen=True)
class ContractSpec:
    """One physically delivered CBOT Treasury future.

    ``tick_32nds`` is the outright minimum fluctuation as a fraction of 1/32 of a point.
    ``point_value_usd`` is dollars per full point (face / 100).
    """

    root: str
    bloomberg: str
    name: str
    face_usd: int
    tick_32nds: float
    quote_scheme: str
    delivery_group: str
    cf_month_step: int
    basket: str

    @property
    def point_value_usd(self) -> float:
        """Dollars per one point of price. ZT and Z3N are 2,000; the others are 1,000."""
        return self.face_usd / 100.0

    @property
    def tick_points(self) -> float:
        """Outright tick in price points (percent of par)."""
        return self.tick_32nds / 32.0

    @property
    def tick_usd(self) -> float:
        """Dollars per outright tick. Not rounded to the cent."""
        return self.tick_points * self.point_value_usd


# Baskets follow CME's 2024 conversion-factor article, which is tighter than older
# "basics" tables (the classic 10-year basket is now 6.5 years to under 8 years).
SPECS: tuple[ContractSpec, ...] = (
    ContractSpec(
        root="ZT",
        bloomberg="TU",
        name="2-Year T-Note",
        face_usd=200_000,
        tick_32nds=0.125,
        quote_scheme="eighth",
        delivery_group="short",
        cf_month_step=1,
        basket=(
            "Original term at most 5y3m; remaining at least 1y9m from the first day of "
            "the delivery month and at most 2y from the last day of the delivery month."
        ),
    ),
    ContractSpec(
        root="Z3N",
        bloomberg="3Y",
        name="3-Year T-Note",
        face_usd=200_000,
        tick_32nds=0.125,
        quote_scheme="eighth",
        delivery_group="short",
        cf_month_step=1,
        basket=(
            "Original maturity at most 7y; remaining at least 2y9m from the first day of "
            "the delivery month and at most 3y from the last day of the delivery month."
        ),
    ),
    ContractSpec(
        root="ZF",
        bloomberg="FV",
        name="5-Year T-Note",
        face_usd=100_000,
        tick_32nds=0.25,
        quote_scheme="quarter",
        delivery_group="short",
        cf_month_step=1,
        basket=(
            "Original term at most 5y3m and remaining at least 4y2m on the first day "
            "of the delivery month."
        ),
    ),
    ContractSpec(
        root="ZN",
        bloomberg="TY",
        name="10-Year T-Note",
        face_usd=100_000,
        tick_32nds=0.5,
        quote_scheme="half",
        delivery_group="long",
        cf_month_step=3,
        basket=(
            "Remaining at least 6.5y and less than 8y from the first day of the delivery month."
        ),
    ),
    ContractSpec(
        root="TN",
        bloomberg="UXY",
        name="Ultra 10-Year T-Note",
        face_usd=100_000,
        tick_32nds=0.5,
        quote_scheme="half",
        delivery_group="long",
        cf_month_step=3,
        basket=(
            "Original-issue 10-year notes with remaining term at least 9y5m and at most "
            "10y from the first day of the delivery month."
        ),
    ),
    ContractSpec(
        root="TWE",
        bloomberg="TWE",
        name="20-Year T-Bond",
        face_usd=100_000,
        tick_32nds=1.0,
        quote_scheme="plain",
        delivery_group="long",
        cf_month_step=3,
        basket=(
            "Remaining at least 19y2m and at most 19y11m from the first day of the delivery month."
        ),
    ),
    ContractSpec(
        root="ZB",
        bloomberg="US",
        name="U.S. Treasury Bond",
        face_usd=100_000,
        tick_32nds=1.0,
        quote_scheme="plain",
        delivery_group="long",
        cf_month_step=3,
        basket=(
            "Remaining at least 15y and less than 25y from the first day of the delivery month."
        ),
    ),
    ContractSpec(
        root="UB",
        bloomberg="WN",
        name="Ultra T-Bond",
        face_usd=100_000,
        tick_32nds=1.0,
        quote_scheme="plain",
        delivery_group="long",
        cf_month_step=3,
        basket="Remaining at least 25y from the first day of the delivery month.",
    ),
)

_BY_ROOT = {s.root: s for s in SPECS}
_BY_ALIAS = {s.bloomberg.upper(): s for s in SPECS}
_BY_ALIAS.update(_BY_ROOT)


def get_spec(symbol: str) -> ContractSpec:
    """Return the spec for a Globex root or a Bloomberg alias (TY, FV, US, WN, ...)."""
    key = symbol.strip().upper()
    spec = _BY_ALIAS.get(key)
    if spec is None:
        known = ", ".join(s.root for s in SPECS)
        raise ValueError(f"unknown Treasury future {symbol!r}; known roots: {known}")
    return spec


def parse_quote(text: str, scheme: str) -> float:
    """Parse a Treasury futures quote into price points.

    Accepts a decimal (``110.515625``) or ``110-165`` / ``110'165``. The first two
    digits after the separator are 32nds. The optional third digit depends on
    ``scheme``: ``half`` uses 0 or 5 (tenths of a 32nd), ``quarter`` uses 0, 2, 5, 7
    for 0, 1/4, 1/2, 3/4 of a 32nd, ``eighth`` uses 0-7 as eighths of a 32nd,
    ``plain`` rejects a third digit.

    Args:
        text: Quote text.
        scheme: One of half, quarter, eighth, plain.

    Returns:
        Price in points, par = 100.
    """
    raw = text.strip().replace("'", "-").replace(" ", "")
    if raw.count("-") == 0:
        return float(raw)
    match = _QUOTE.fullmatch(raw)
    if match is None:
        raise ValueError(f"cannot parse Treasury quote {text!r}")
    handle = int(match.group(1))
    thirty_seconds = int(match.group(2))
    if thirty_seconds > 31:
        raise ValueError(f"32nds digit {thirty_seconds} is out of range in {text!r}")
    extra = _fraction(match.group(3), scheme, text)
    return handle + (thirty_seconds + extra) / 32.0


def _fraction(digit: str | None, scheme: str, text: str) -> float:
    if digit is None:
        return 0.0
    value = int(digit)
    if scheme == "plain":
        raise ValueError(f"{text!r} has a fraction digit; this contract quotes whole 32nds")
    if scheme == "half":
        if value not in (0, 5):
            raise ValueError(f"half-tick quote {text!r} allows a third digit of 0 or 5")
        return value / 10.0
    if scheme == "quarter":
        if value not in _QUARTER_DIGIT:
            raise ValueError(f"quarter-tick quote {text!r} allows a third digit of 0, 2, 5 or 7")
        return _QUARTER_DIGIT[value]
    if scheme == "eighth":
        if value > 7:
            raise ValueError(f"eighth-tick quote {text!r} allows a third digit of 0 through 7")
        return value / 8.0
    raise ValueError(f"unknown quote scheme {scheme!r}")


def format_quote(points: float, scheme: str) -> str:
    """Format price points as ``handle-XX`` plus the scheme's fraction digit when needed."""
    handle = math.floor(points + 1e-10)
    thirty = (points - handle) * 32.0
    whole = math.floor(thirty + 1e-8)
    frac = thirty - whole
    digit = _format_digit(frac, scheme)
    if digit is None:
        return f"{handle}-{whole:02d}"
    return f"{handle}-{whole:02d}{digit}"


def _format_digit(frac: float, scheme: str) -> str | None:
    if frac < 1e-8:
        return None
    if scheme == "half":
        if abs(frac - 0.5) > 1e-6:
            raise ValueError(f"price is not on a half-32nd grid ({frac})")
        return "5"
    if scheme == "quarter":
        for digit, value in _QUARTER_DIGIT.items():
            if digit != 0 and abs(frac - value) < 1e-6:
                return str(digit)
        raise ValueError(f"price is not on a quarter-32nd grid ({frac})")
    if scheme == "eighth":
        eighths = round(frac * 8.0)
        if abs(frac * 8.0 - eighths) > 1e-6 or not 1 <= eighths <= 7:
            raise ValueError(f"price is not on an eighth-32nd grid ({frac})")
        return str(eighths)
    raise ValueError(f"price is not a whole 32nd ({frac})")


def points_to_usd(spec: ContractSpec, points: float) -> float:
    """Convert a price in points to contract dollars (points / 100 * face)."""
    return points / 100.0 * spec.face_usd


def ticks_to_usd(spec: ContractSpec, n_ticks: float) -> float:
    """Dollar value of ``n_ticks`` outright ticks. Keeps the half-cent (15.625, not 15.63)."""
    return n_ticks * spec.tick_usd


def usd_to_ticks(spec: ContractSpec, dollars: float) -> float:
    """Number of outright ticks in ``dollars``."""
    return dollars / spec.tick_usd


# -------------------------------------------------------------------------------- holidays
def _observed(year: int, month: int, day: int) -> date:
    fixed = date(year, month, day)
    if fixed.weekday() == 5:
        return fixed - timedelta(days=1)
    if fixed.weekday() == 6:
        return fixed + timedelta(days=1)
    return fixed


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    shift = (weekday - first.weekday()) % 7
    return first + timedelta(days=shift + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    last = date(year, 12, 31) if month == 12 else date(year, month + 1, 1) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def easter_sunday(year: int) -> date:
    """Gregorian Easter Sunday (Anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month, day = divmod(h + ell - 7 * m + 114, 31)
    return date(year, month, day + 1)


def good_friday(year: int) -> date:
    """Friday before Easter Sunday."""
    return easter_sunday(year) - timedelta(days=2)


def bond_holidays(year: int, *, extra: Iterable[date] = ()) -> set[date]:
    """Weekday full closes used as the default research calendar.

    Stable full closes: New Year's, MLK, Presidents, Good Friday, Memorial, Juneteenth
    (from 2021), Independence Day, Labor, Thanksgiving, Christmas, with Saturday-back /
    Sunday-forward observation. Columbus Day and Veterans Day are omitted because the
    recommended close changes by year. Good Friday is sometimes only an early close.
    Pass those dates in ``extra``, or replace the set.

    Args:
        year: Calendar year.
        extra: Additional full-close dates.

    Returns:
        Holiday dates that are not valid business days.
    """
    days = {
        _observed(year, 1, 1),
        _nth_weekday(year, 1, 0, 3),
        _nth_weekday(year, 2, 0, 3),
        good_friday(year),
        _last_weekday(year, 5, 0),
        _observed(year, 7, 4),
        _nth_weekday(year, 9, 0, 1),
        _nth_weekday(year, 11, 3, 4),
        _observed(year, 12, 25),
    }
    if year >= 2021:
        days.add(_observed(year, 6, 19))
    # New Year's observed on the previous Friday when 1 January is a Saturday.
    new_year = date(year + 1, 1, 1)
    if new_year.weekday() == 5:
        days.add(new_year - timedelta(days=1))
    days.update(extra)
    return days


def is_business_day(day: date, holidays: set[date]) -> bool:
    """True on a Monday-Friday that is not in ``holidays``."""
    return day.weekday() < 5 and day not in holidays


def add_business_days(day: date, n: int, holidays: set[date]) -> date:
    """Move ``n`` business days. ``n`` may be negative. ``n == 0`` returns ``day``."""
    if n == 0:
        return day
    step = 1 if n > 0 else -1
    left = abs(n)
    cur = day
    while left:
        cur += timedelta(days=step)
        if is_business_day(cur, holidays):
            left -= 1
    return cur


def first_business_day(year: int, month: int, holidays: set[date]) -> date:
    """First Monday-Friday of the month that is not a holiday."""
    cur = date(year, month, 1)
    while not is_business_day(cur, holidays):
        cur += timedelta(days=1)
    return cur


def last_business_day(year: int, month: int, holidays: set[date]) -> date:
    """Last Monday-Friday of the month that is not a holiday."""
    cur = date(year, 12, 31) if month == 12 else date(year, month + 1, 1) - timedelta(days=1)
    while not is_business_day(cur, holidays):
        cur -= timedelta(days=1)
    return cur


@dataclass(frozen=True)
class DeliveryDates:
    """Critical dates for one futures expiry. Dates are exchange business days."""

    root: str
    contract_month: str
    first_intention: str
    first_notice: str
    first_delivery: str
    last_trade: str
    last_intention: str
    last_notice: str
    last_delivery: str
    roll_window_start: str
    last_trade_time_ct: str | None
    notes: str


def delivery_calendar(
    symbol: str,
    year: int,
    month: int,
    holidays: set[date] | None = None,
) -> DeliveryDates:
    """First intention, notice, delivery, last trade and the research roll window.

    The long group (ZN, TN, TWE, ZB, UB) stops trading on the 7th business day before
    the last business day of the delivery month, at 12:01 p.m. Chicago on the ZN specs
    page; the same last-trade *day* rule is what CME's delivery note applies to the
    whole long group. The short group (ZT, Z3N, ZF) trades through the last business
    day. First intention is two business days before the first business day of the
    delivery month for every contract. The roll window is a research convention: the
    five business days ending on first intention, because longs are assignable from
    18:00 Chicago that day. It is not an exchange roll date.

    Args:
        symbol: Globex root or Bloomberg alias.
        year: Delivery year.
        month: Delivery month (3, 6, 9 or 12).
        holidays: Business-day exclusions. Default is ``bond_holidays`` for the years touched.

    Returns:
        ISO dates and a note on what is a convention rather than a rule.
    """
    spec = get_spec(symbol)
    if month not in (3, 6, 9, 12):
        raise ValueError("Treasury futures delivery months are March, June, September, December")
    if holidays is None:
        holidays = bond_holidays(year) | bond_holidays(year - 1) | bond_holidays(year + 1)
    first_del = first_business_day(year, month, holidays)
    first_intent = add_business_days(first_del, -2, holidays)
    first_notice = add_business_days(first_del, -1, holidays)
    if spec.delivery_group == "long":
        last_del = last_business_day(year, month, holidays)
        last_trade = add_business_days(last_del, -7, holidays)
        last_intent = add_business_days(last_del, -2, holidays)
        last_notice = add_business_days(last_del, -1, holidays)
        trade_time: str | None = "12:01"
        group_note = (
            "Long group: last trade is the 7th business day before the last business day. "
            "12:01 p.m. CT is the ZN termination time; confirm it on each root's specs page."
        )
    elif spec.delivery_group == "short":
        last_trade = last_business_day(year, month, holidays)
        next_month = 1 if month == 12 else month + 1
        next_year = year + 1 if month == 12 else year
        last_intent = first_business_day(next_year, next_month, holidays)
        last_notice = add_business_days(last_intent, 1, holidays)
        last_del = add_business_days(last_intent, 2, holidays)
        trade_time = None
        group_note = (
            "Short group: last trade is the last business day of the delivery month. "
            "The session-end clock time was not on the pages used for this table. "
            "Last delivery is the third business day of the following month."
        )
    else:
        raise ValueError(f"bad delivery group on {spec.root}")
    roll_start = add_business_days(first_intent, -4, holidays)
    return DeliveryDates(
        root=spec.root,
        contract_month=f"{year:04d}-{month:02d}",
        first_intention=first_intent.isoformat(),
        first_notice=first_notice.isoformat(),
        first_delivery=first_del.isoformat(),
        last_trade=last_trade.isoformat(),
        last_intention=last_intent.isoformat(),
        last_notice=last_notice.isoformat(),
        last_delivery=last_del.isoformat(),
        roll_window_start=roll_start.isoformat(),
        last_trade_time_ct=trade_time,
        notes=(
            group_note
            + " roll_window_start is five business days through first intention, a research "
            "convention, not the exchange's volume-switch date. Holidays default to the "
            "stable bond full-close set; pass the year's SIFMA list when it differs."
        ),
    )


# -------------------------------------------------------------------------------- price / yield
def add_months(day: date, months: int) -> date:
    """Add calendar months. A month-end date lands on the target month's last day."""
    index = day.month - 1 + months
    year = day.year + index // 12
    month = index % 12 + 1
    source_last = calendar.monthrange(day.year, day.month)[1]
    target_last = calendar.monthrange(year, month)[1]
    picked = target_last if day.day == source_last else min(day.day, target_last)
    return date(year, month, picked)


def coupon_anchor(maturity: date, settle: date) -> tuple[date, date, int]:
    """Previous coupon, next coupon, and the count of coupons still to be paid.

    Coupon dates step back six months from maturity. On a coupon date the buyer does
    not receive that coupon: accrued days are zero and the next coupon is six months
    out. This is the regular cycle. It is not the odd first-coupon formula in 31 CFR
    356 Appendix B; pass ``dated`` to ``clean_price`` to reject a settlement inside
    an odd first period.

    Args:
        maturity: Maturity date.
        settle: Settlement date. Must be strictly before maturity.

    Returns:
        ``(previous, next, n_coupons)``.
    """
    if settle >= maturity:
        raise ValueError("settlement must be before maturity")
    remaining = 0
    cursor = maturity
    nxt = maturity
    while cursor > settle:
        nxt = cursor
        remaining += 1
        cursor = add_months(cursor, -6)
        if remaining > 240:
            raise ValueError("coupon walk did not reach settlement; check the maturity")
    return cursor, nxt, remaining


def _period_fraction(
    maturity: date,
    settle: date,
    dated: date | None,
) -> tuple[int, float, float, float]:
    prev, nxt, n_coupons = coupon_anchor(maturity, settle)
    if dated is not None and prev < dated:
        raise ValueError(
            "settlement is inside an odd first coupon period; 31 CFR 356 Appendix B "
            "uses a separate short- or long-first formula that this pricer does not apply"
        )
    period_days = (nxt - prev).days
    if period_days <= 0:
        raise ValueError("coupon period has no days")
    accrued_days = (settle - prev).days
    # On a coupon date w = 1: the first cashflow is one full period away.
    weight = (nxt - settle).days / period_days
    return n_coupons, weight, accrued_days / period_days, period_days


def dirty_from_yield(
    coupon_percent: float,
    yield_decimal: float,
    n_coupons: int,
    weight: float,
) -> float:
    """Invoice (dirty) price per 100 face from a street yield.

    Semi-annual compound discount. ``weight`` is the fraction of the current coupon
    period still to run (1 on a coupon date). ``coupon_percent`` is the annual coupon
    rate in percent, so 4.125 pays 2.0625 per 100 face each half-year.

    Args:
        coupon_percent: Annual coupon in percent.
        yield_decimal: Street yield, annual decimal, semi-annual compounding.
        n_coupons: Remaining coupon dates strictly after settlement.
        weight: Year-fraction exponent offset of the next coupon, in semi-annual periods.

    Returns:
        Dirty price per 100 face.
    """
    if n_coupons < 1:
        raise ValueError("no remaining coupons")
    if yield_decimal <= -2.0:
        raise ValueError("yield must stay above -200 percent")
    semi = coupon_percent / 2.0
    growth = 1.0 + yield_decimal / 2.0
    total = 0.0
    for k in range(1, n_coupons + 1):
        exponent = (k - 1) + weight
        total += semi / growth**exponent
    total += 100.0 / growth ** ((n_coupons - 1) + weight)
    return total


def clean_price(
    coupon_percent: float,
    yield_decimal: float,
    maturity: date,
    settle: date,
    dated: date | None = None,
) -> float:
    """Clean price per 100 face. Actual/actual accrued on the maturity cycle.

    Args:
        coupon_percent: Annual coupon in percent.
        yield_decimal: Street yield, annual decimal.
        maturity: Maturity date.
        settle: Settlement date.
        dated: Dated date. If the previous cycle date is before this, raise.

    Returns:
        Clean price per 100 face.
    """
    n_coupons, weight, accrued_frac, _period = _period_fraction(maturity, settle, dated)
    dirty = dirty_from_yield(coupon_percent, yield_decimal, n_coupons, weight)
    return dirty - (coupon_percent / 2.0) * accrued_frac


def accrued_per_100(
    coupon_percent: float,
    maturity: date,
    settle: date,
    dated: date | None = None,
) -> float:
    """Accrued interest per 100 face, actual/actual, from and including the previous coupon."""
    _n, _w, accrued_frac, _period = _period_fraction(maturity, settle, dated)
    return (coupon_percent / 2.0) * accrued_frac


def yield_from_clean(
    coupon_percent: float,
    clean: float,
    maturity: date,
    settle: date,
    dated: date | None = None,
) -> float:
    """Street yield (annual decimal) from a clean price. Newton on the price function.

    Args:
        coupon_percent: Annual coupon in percent.
        clean: Clean price per 100 face.
        maturity: Maturity date.
        settle: Settlement date.
        dated: Dated date passed through to ``clean_price``.

    Returns:
        Yield as an annual decimal (0.04125 is 4.125 percent).
    """
    guess = max(coupon_percent / 100.0, 0.01)
    for _ in range(60):
        price = clean_price(coupon_percent, guess, maturity, settle, dated)
        bump = 1e-6
        slope = (
            clean_price(coupon_percent, guess + bump, maturity, settle, dated)
            - clean_price(coupon_percent, guess - bump, maturity, settle, dated)
        ) / (2.0 * bump)
        if slope == 0.0:
            raise ValueError("yield solver hit a flat price")
        nxt = max(-1.9, guess - (price - clean) / slope)
        if abs(nxt - guess) < 1e-14:
            return nxt
        guess = nxt
    raise ValueError("yield solver did not converge")


def dv01_per_100(
    coupon_percent: float,
    yield_decimal: float,
    maturity: date,
    settle: date,
    dated: date | None = None,
) -> float:
    """Positive price points per 100 face for a one basis-point rise in yield.

    Central difference: price(y - 0.5 bp) minus price(y + 0.5 bp).
    """
    half_bp = 0.00005
    below = clean_price(coupon_percent, yield_decimal - half_bp, maturity, settle, dated)
    above = clean_price(coupon_percent, yield_decimal + half_bp, maturity, settle, dated)
    return below - above


def dollar_dv01(dv01_points_per_100: float, face_usd: float) -> float:
    """Dollar DV01 for a face amount. ``dv01_points_per_100`` is per 100 face."""
    return dv01_points_per_100 * face_usd / 100.0


def futures_dv01_usd(ctd_dv01_usd: float, conversion_factor: float) -> float:
    """Futures DV01 ≈ CTD DV01 / conversion factor, for the same face as one contract.

    This ignores delivery-option and CTD-switch convexity. Recompute when the CTD changes.
    """
    if conversion_factor <= 0.0:
        raise ValueError("conversion factor must be positive")
    return ctd_dv01_usd / conversion_factor


def bp_per_tick(spec: ContractSpec, dv01_points_per_100: float) -> float:
    """Yield basis points per outright futures tick, given DV01 in price points per bp."""
    if dv01_points_per_100 <= 0.0:
        raise ValueError("DV01 must be positive")
    return spec.tick_points / dv01_points_per_100


# -------------------------------------------------------------------------------- bills
def _year_basis(issue: date) -> int:
    """365, or 366 if the year starting on ``issue`` contains 29 February."""
    ahead = date(issue.year + 1, issue.month, issue.day)
    return (ahead - issue).days


def bill_price(discount_decimal: float, days: int) -> float:
    """Bill price per 100 from a discount rate. 31 CFR 356 App. B: P = 100 (1 - d r / 360).

    Rounded to six decimal places, as the regulation states for purchase prices per 100.
    """
    if days <= 0:
        raise ValueError("days remaining must be positive")
    raw = 100.0 * (1.0 - discount_decimal * days / 360.0)
    return round(raw, 6)


def bill_discount(price_per_100: float, days: int) -> float:
    """Discount rate (decimal) from a bill price. d = (100 - P) / 100 * 360 / r."""
    if days <= 0:
        raise ValueError("days remaining must be positive")
    return ((100.0 - price_per_100) / 100.0) * (360.0 / days)


def bill_investment_rate(price_per_100: float, days: int, year_days: int) -> float:
    """Coupon-equivalent (investment) rate, decimal, from 31 CFR 356 Appendix B.

    At most one half-year (``days <= year_days / 2``): i = ((100 - P) / P) * (y / r).
    Longer bills use the quadratic in the same appendix. ``year_days`` is 365 or 366
    under the regulation's "year following the issue date" rule; pass it, or use
    ``bill_investment_rate_from_issue``.
    """
    if days <= 0:
        raise ValueError("days remaining must be positive")
    if year_days not in (365, 366):
        raise ValueError("year_days must be 365 or 366")
    if price_per_100 <= 0.0:
        raise ValueError("bill price must be positive")
    if days <= year_days / 2.0:
        return ((100.0 - price_per_100) / price_per_100) * (year_days / days)
    b_coef = days / year_days
    a_coef = (days / (2.0 * year_days)) - 0.25
    c_coef = (price_per_100 - 100.0) / price_per_100
    disc = b_coef * b_coef - 4.0 * a_coef * c_coef
    if disc < 0.0 or a_coef == 0.0:
        raise ValueError("bill investment-rate quadratic has no root")
    return (-b_coef + math.sqrt(disc)) / (2.0 * a_coef)


def bill_investment_rate_from_issue(price_per_100: float, days: int, issue: date) -> float:
    """Investment rate using the regulatory year-length counted from ``issue``."""
    return bill_investment_rate(price_per_100, days, _year_basis(issue))


# -------------------------------------------------------------------------------- basis
def _round_coupon_eighth(coupon_decimal: float) -> float:
    """Nearest 1/8 of one percent, ties rounded up, as CME states for conversion factors."""
    eighths = coupon_decimal * 800.0
    # floor(x + 0.5) is half-up for positive coupons, including exact ties.
    rounded = math.floor(eighths + 0.5)
    return rounded / 800.0


def conversion_factor(coupon_decimal: float, whole_years: int, whole_months: int) -> float:
    """CME Treasury futures conversion factor, rounded to four decimal places.

    ``whole_years`` and ``whole_months`` are the remaining term after the contract's
    own rounding (quarters for ZN, TN, TWE, ZB, UB; months for ZT, Z3N, ZF), measured
    from the first day of the delivery month. Coupon is the annual decimal, rounded
    here to the nearest eighth of a percent with ties up. A 6 percent coupon on a
    coupon anniversary (``whole_months == 0``) returns 1.0000.

    Args:
        coupon_decimal: Annual coupon as a decimal (0.04125).
        whole_years: Whole years ``n`` in the CME formula.
        whole_months: Whole months ``z`` after that rounding.

    Returns:
        Conversion factor rounded to 4 decimal places.
    """
    if whole_years < 0 or not 0 <= whole_months <= 11:
        raise ValueError("remaining term must be non-negative years and 0-11 months")
    coupon = _round_coupon_eighth(coupon_decimal)
    if whole_months < 7:
        v_months = whole_months
        c_term = 1.0 / (1.03 ** (2 * whole_years))
    else:
        v_months = whole_months - 6
        c_term = 1.0 / (1.03 ** (2 * whole_years + 1))
    a_term = 1.0 / (1.03 ** (v_months / 6.0))
    b_term = (coupon / 2.0) * ((6 - v_months) / 6.0)
    d_term = (coupon / 0.06) * (1.0 - c_term)
    factor = a_term * (coupon / 2.0 + c_term + d_term) - b_term
    return round(factor + 1e-12, 4)


def invoice_principal_usd(futures_points: float, factor: float, face_usd: float) -> float:
    """Principal invoice in dollars, before accrued interest on the delivered note.

    futures price (points) / 100 * conversion factor * face.
    """
    return futures_points / 100.0 * factor * face_usd


def gross_basis_points(cash_clean: float, futures_points: float, factor: float) -> float:
    """Gross basis in price points per 100 par: cash clean minus futures times factor."""
    return cash_clean - futures_points * factor


def implied_repo(
    cash_dirty: float,
    invoice_dirty: float,
    days_to_delivery: int,
    coupons: Sequence[tuple[float, int]] = (),
) -> float:
    """Actual/360 simple implied repo from cash dirty to the delivery invoice.

    Solves ``cash * (1 + r D / 360) = invoice + sum coupon_i * (1 + r d_i / 360)``,
    where each coupon is ``(amount per 100 face, days from the coupon date to delivery)``.
    No compounding. The highest implied repo is cheapest to deliver only if every
    issue is financed at the same rate. If an issue is special, rank by implied repo
    minus that issue's own repo rate.

    Args:
        cash_dirty: Dirty cash price per 100 face on the financing start date.
        invoice_dirty: Futures invoice dirty per 100 face on the delivery date
            (futures points times conversion factor, plus accrued at delivery).
        days_to_delivery: Actual days from the financing start to delivery.
        coupons: Coupons paid strictly between the two dates.

    Returns:
        Implied repo as an annual decimal.
    """
    if days_to_delivery <= 0:
        raise ValueError("days to delivery must be positive")
    if cash_dirty <= 0.0:
        raise ValueError("cash dirty price must be positive")
    coupon_sum = 0.0
    coupon_days = 0.0
    for amount, days_after in coupons:
        if days_after < 0 or days_after > days_to_delivery:
            raise ValueError("coupon days must fall between settlement and delivery")
        coupon_sum += amount
        coupon_days += amount * days_after
    denominator = cash_dirty * days_to_delivery - coupon_days
    if denominator <= 0.0:
        raise ValueError("implied-repo denominator is not positive")
    return (invoice_dirty + coupon_sum - cash_dirty) * 360.0 / denominator


def rank_by_repo_advantage(
    rows: Sequence[tuple[str, float, float]],
) -> list[dict[str, float | str]]:
    """Rank deliverables. Each row is (name, implied repo, own repo). Highest advantage first.

    Advantage is implied repo minus the issue's own financing rate. General collateral
    for every row makes this the same order as implied repo itself.
    """
    ranked = [
        {"name": name, "implied_repo": implied, "own_repo": own, "advantage": implied - own}
        for name, implied, own in rows
    ]
    ranked.sort(key=lambda row: float(row["advantage"]), reverse=True)
    return ranked


# -------------------------------------------------------------------------------- clock
def _as_et(stamp: datetime) -> datetime:
    if stamp.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware; pass an offset or Z")
    return stamp.astimezone(ET)


def globex_state(stamp: datetime) -> str:
    """``open``, ``maintenance`` (Mon-Thu 17:00-18:00 ET) or ``weekend``.

    CME Globex Treasury hours are 17:00 CT Sunday to 16:00 CT Friday, which is
    18:00 ET Sunday to 17:00 ET Friday, with a halt 16:00-17:00 CT (17:00-18:00 ET)
    Monday to Thursday.
    """
    local = _as_et(stamp)
    weekday = local.weekday()
    clock = local.time()
    after_friday_close = weekday == 4 and clock >= time(17, 0)
    before_sunday_open = weekday == 6 and clock < time(18, 0)
    if weekday == 5 or after_friday_close or before_sunday_open:
        return "weekend"
    if weekday in (0, 1, 2, 3) and time(17, 0) <= clock < time(18, 0):
        return "maintenance"
    return "open"


def session_bucket(stamp: datetime) -> str:
    """Research session label in America/New_York, or ``maintenance`` / ``weekend``."""
    state = globex_state(stamp)
    if state != "open":
        return state
    clock = _as_et(stamp).time()
    if clock >= time(18, 0):
        return "asia"
    for start, end, name in _SESSION_CUTS:
        if start <= clock < end:
            return name
    raise ValueError(f"no session bucket for {stamp.isoformat()}")


def _minutes_between(now: time, target: time) -> float:
    now_s = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6
    tgt_s = target.hour * 3600 + target.minute * 60 + target.second
    return (tgt_s - now_s) / 60.0


def event_clock(stamp: datetime, near_minutes: float = 5.0) -> dict[str, object]:
    """Session, settlement-window flag, and signed minutes to each usual clock.

    Positive minutes means the clock is still ahead today. The function does not
    know whether today has a release or an auction; those are properties of a
    calendar the caller supplies. ``near_minutes`` only labels proximity.

    The CME Treasury lead-month daily settlement window is 13:59:30-14:00:00
    America/Chicago, which is 14:59:30-15:00:00 America/New_York.

    Args:
        stamp: Timezone-aware timestamp.
        near_minutes: Absolute-minute threshold for the ``near`` flag.

    Returns:
        JSON-ready dict with UTC and Eastern timestamps.
    """
    local = _as_et(stamp)
    clock = local.time()
    settle = time(14, 59, 30) <= clock <= time(15, 0)
    rows = []
    for name, target in CLOCKS:
        minutes = _minutes_between(clock, target)
        rows.append(
            {
                "name": name,
                "et": target.strftime("%H:%M"),
                "minutes": round(minutes, 4),
                "near": abs(minutes) <= near_minutes,
            }
        )
    nearest = min(rows, key=lambda row: abs(float(row["minutes"])))
    return {
        "utc": stamp.astimezone(UTC).isoformat(),
        "et": local.isoformat(),
        "globex": globex_state(stamp),
        "session": session_bucket(stamp),
        "cme_settle_window": settle,
        "nearest_clock": nearest,
        "clocks": rows,
    }


# -------------------------------------------------------------------------------- CLI
def _parse_date(text: str) -> date:
    return date.fromisoformat(text)


def _holidays_from_args(extra: str | None, year: int) -> set[date]:
    more: list[date] = []
    if extra:
        more = [_parse_date(part) for part in extra.split(",") if part]
    years = {year - 1, year, year + 1}
    years.update(day.year for day in more)
    found: set[date] = set()
    for item in years:
        found |= bond_holidays(item)
    found.update(more)
    return found


def _cmd_specs(args: argparse.Namespace) -> dict[str, object]:
    rows = []
    chosen = SPECS if args.root is None else (get_spec(args.root),)
    for spec in chosen:
        rows.append(
            {
                "root": spec.root,
                "bloomberg": spec.bloomberg,
                "name": spec.name,
                "face_usd": spec.face_usd,
                "tick_points": spec.tick_points,
                "tick_usd": spec.tick_usd,
                "point_value_usd": spec.point_value_usd,
                "quote_scheme": spec.quote_scheme,
                "delivery_group": spec.delivery_group,
                "cf_month_step": spec.cf_month_step,
                "basket": spec.basket,
            }
        )
    return {"contracts": rows}


def _cmd_quote(args: argparse.Namespace) -> dict[str, object]:
    spec = get_spec(args.root)
    points = parse_quote(args.price, spec.quote_scheme)
    return {
        "root": spec.root,
        "points": points,
        "quote": format_quote(points, spec.quote_scheme),
        "contract_usd": points_to_usd(spec, points),
        "tick_usd": spec.tick_usd,
        "ticks_from_par": (points - 100.0) / spec.tick_points,
    }


def _cmd_ticks(args: argparse.Namespace) -> dict[str, object]:
    spec = get_spec(args.root)
    return {"root": spec.root, "n_ticks": args.n, "usd": ticks_to_usd(spec, args.n)}


def _cmd_price(args: argparse.Namespace) -> dict[str, object]:
    maturity = _parse_date(args.maturity)
    settle = _parse_date(args.settle)
    dated = _parse_date(args.dated) if args.dated else None
    clean = clean_price(args.coupon, args.yield_decimal, maturity, settle, dated)
    accrued = accrued_per_100(args.coupon, maturity, settle, dated)
    dv01 = dv01_per_100(args.coupon, args.yield_decimal, maturity, settle, dated)
    return {
        "clean_per_100": clean,
        "dirty_per_100": clean + accrued,
        "accrued_per_100": accrued,
        "dv01_per_100": dv01,
        "dv01_usd": dollar_dv01(dv01, args.face),
    }


def _cmd_yield(args: argparse.Namespace) -> dict[str, object]:
    maturity = _parse_date(args.maturity)
    settle = _parse_date(args.settle)
    dated = _parse_date(args.dated) if args.dated else None
    yld = yield_from_clean(args.coupon, args.price, maturity, settle, dated)
    dv01 = dv01_per_100(args.coupon, yld, maturity, settle, dated)
    return {"yield_decimal": yld, "yield_percent": yld * 100.0, "dv01_per_100": dv01}


def _cmd_bill(args: argparse.Namespace) -> dict[str, object]:
    if args.discount is None and args.price is None:
        raise ValueError("pass --discount or --price")
    price = args.price if args.price is not None else bill_price(args.discount, args.days)
    discount = bill_discount(price, args.days)
    if args.issue:
        invest = bill_investment_rate_from_issue(price, args.days, _parse_date(args.issue))
        year_days = _year_basis(_parse_date(args.issue))
    else:
        year_days = args.year_days
        invest = bill_investment_rate(price, args.days, year_days)
    return {
        "price_per_100": price,
        "discount_decimal": discount,
        "investment_rate_decimal": invest,
        "year_days": year_days,
    }


def _cmd_factor(args: argparse.Namespace) -> dict[str, object]:
    factor = conversion_factor(args.coupon, args.years, args.months)
    return {"conversion_factor": factor, "coupon_rounded": _round_coupon_eighth(args.coupon)}


def _cmd_calendar(args: argparse.Namespace) -> dict[str, object]:
    holidays = _holidays_from_args(args.extra_holidays, args.year)
    if args.drop_good_friday:
        holidays.discard(good_friday(args.year))
    return asdict(delivery_calendar(args.root, args.year, args.month, holidays))


def _cmd_basis(args: argparse.Namespace) -> dict[str, object]:
    coupons: list[tuple[float, int]] = []
    if args.coupon_amount is not None:
        coupons.append((args.coupon_amount, args.coupon_days))
    repo = implied_repo(args.cash_dirty, args.invoice_dirty, args.days, coupons)
    return {
        "gross_basis_points": gross_basis_points(args.cash_clean, args.futures, args.factor),
        "invoice_principal_usd": invoice_principal_usd(args.futures, args.factor, args.face),
        "implied_repo": repo,
        "futures_dv01_usd": (
            None if args.ctd_dv01 is None else futures_dv01_usd(args.ctd_dv01, args.factor)
        ),
    }


def _cmd_clock(args: argparse.Namespace) -> dict[str, object]:
    stamp = datetime.fromisoformat(args.at)
    return event_clock(stamp, near_minutes=args.near)


def _add_cash_commands(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register price, yield, bill and conversion-factor subcommands."""
    price = sub.add_parser("price", help="clean price and DV01 from a street yield")
    price.add_argument("--coupon", type=float, required=True, help="annual coupon, percent")
    price.add_argument("--yield-decimal", type=float, required=True, dest="yield_decimal")
    price.add_argument("--maturity", required=True)
    price.add_argument("--settle", required=True)
    price.add_argument("--dated", default=None)
    price.add_argument("--face", type=float, default=100.0)
    price.set_defaults(func=_cmd_price)

    yld = sub.add_parser("yield", help="street yield from a clean price")
    yld.add_argument("--coupon", type=float, required=True)
    yld.add_argument("--price", type=float, required=True, help="clean price per 100")
    yld.add_argument("--maturity", required=True)
    yld.add_argument("--settle", required=True)
    yld.add_argument("--dated", default=None)
    yld.set_defaults(func=_cmd_yield)

    bill = sub.add_parser("bill", help="discount price and investment rate")
    bill.add_argument("--discount", type=float, default=None, help="annual decimal")
    bill.add_argument("--price", type=float, default=None, help="price per 100")
    bill.add_argument("--days", type=int, required=True)
    bill.add_argument("--issue", default=None, help="issue date, for the 365/366 rule")
    bill.add_argument("--year-days", type=int, default=365, dest="year_days")
    bill.set_defaults(func=_cmd_bill)

    factor = sub.add_parser("factor", help="CME conversion factor")
    factor.add_argument("--coupon", type=float, required=True, help="annual decimal")
    factor.add_argument("--years", type=int, required=True)
    factor.add_argument("--months", type=int, required=True)
    factor.set_defaults(func=_cmd_factor)


def _add_calendar_commands(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Register delivery-calendar, basis and event-clock subcommands."""
    cal = sub.add_parser("calendar", help="delivery dates and the research roll window")
    cal.add_argument("--root", required=True)
    cal.add_argument("--year", type=int, required=True)
    cal.add_argument("--month", type=int, required=True)
    cal.add_argument("--extra-holidays", default=None, help="comma-separated ISO dates")
    cal.add_argument(
        "--drop-good-friday",
        action="store_true",
        help="treat Good Friday as a business day (SIFMA sometimes recommends only an early close)",
    )
    cal.set_defaults(func=_cmd_calendar)

    basis = sub.add_parser("basis", help="gross basis, invoice principal, implied repo")
    basis.add_argument("--futures", type=float, required=True, help="futures price, points")
    basis.add_argument("--factor", type=float, required=True)
    basis.add_argument("--face", type=float, required=True)
    basis.add_argument("--cash-clean", type=float, required=True, dest="cash_clean")
    basis.add_argument("--cash-dirty", type=float, required=True, dest="cash_dirty")
    basis.add_argument("--invoice-dirty", type=float, required=True, dest="invoice_dirty")
    basis.add_argument("--days", type=int, required=True)
    basis.add_argument("--coupon-amount", type=float, default=None, dest="coupon_amount")
    basis.add_argument("--coupon-days", type=int, default=0, dest="coupon_days")
    basis.add_argument("--ctd-dv01", type=float, default=None, dest="ctd_dv01")
    basis.set_defaults(func=_cmd_basis)

    clock = sub.add_parser("clock", help="session bucket and minutes to the usual clocks")
    clock.add_argument("--at", required=True, help="timezone-aware ISO timestamp")
    clock.add_argument("--near", type=float, default=5.0)
    clock.set_defaults(func=_cmd_clock)


def _build() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="US Treasury futures and cash microstructure calculators."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    specs = sub.add_parser("specs", help="contract table (outright ticks)")
    specs.add_argument("--root", default=None)
    specs.set_defaults(func=_cmd_specs)

    quote = sub.add_parser("quote", help="parse a futures quote for one root")
    quote.add_argument("--root", required=True)
    quote.add_argument("--price", required=True)
    quote.set_defaults(func=_cmd_quote)

    ticks = sub.add_parser("ticks", help="dollar value of N outright ticks")
    ticks.add_argument("--root", required=True)
    ticks.add_argument("--n", type=float, required=True)
    ticks.set_defaults(func=_cmd_ticks)

    _add_cash_commands(sub)
    _add_calendar_commands(sub)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run a subcommand and print JSON."""
    parser = _build()
    args = parser.parse_args(argv)
    try:
        payload = args.func(args)
    except (ValueError, OverflowError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(payload, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
