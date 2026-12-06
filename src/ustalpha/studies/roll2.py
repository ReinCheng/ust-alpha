"""Read the ROLL-2 study extract (``scripts/study_extract_roll2.py``); holdout rows are absent.

ROLL-2 (H1) tests whether the listed Treasury calendar spread (front minus next) falls while asset
managers roll their long futures: short the spread from the 15:00 mark of FND-10 to the 15:00 mark
of FND-2 in ZN, ZB and UB. RREV-1 (H2, judged separately) fades the spread's move over the five
sessions before that window (``research/signals/ROLL-2/README.md``). Quarterly rolls whose first
notice day (FND) falls 2010-06-07..2022-12-31; nothing dated 2023 or later.

Prices are in contract points (a calendar spread's price is front minus next, in points) and
volume is in contracts.

- ``bars_1m(root)``: 1-minute bars starting 14:00-15:14 New York of each roll pair's front and
  next outright and of the listed front-next calendar spread, for every session from the previous
  roll's FND to FND+2 of the pair's own roll. ``leg`` is ``front``, ``next`` or ``spread``;
  ``fnd`` names the pair's roll; ``ts`` = minute start, UTC; ``session_date`` = CME session.
- ``settlements(root)``: CME daily settlement and open interest of the same three instruments
  (``trade_date``, ``settle_px``, ``settle_final``, ``settle_at``, ``open_interest``,
  ``open_interest_at``), same sessions.
- ``rolls()``: the roll schedule (one row per root and roll, from the exchange rules and the
  definitions only): symbols and instrument ids of the three instruments, FND, the business-day
  offsets the rules use, the spread's and outrights' ticks.
- ``instruments()``: definitions of those outrights and spreads (match by id, symbol and date).
- ``manifest()``, ``study_dir()``; also ``quality.csv`` and ``desk_cost.toml`` (the desk's cost per
  order at USD 3k DV01 for each root only; ``ustalpha.eval.desk_cost.load`` reads it, valid at 3k
  only).

The calendar helpers encode the pre-registration's definitions 1-3 so every study resolves the same
first notice day, offsets and contracts. They use exchange rules only, never bar counts or volume.
"""

import datetime as dt
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.studies import _extract

NAME = "roll2"
PRIMARY_ROOTS = ("ZN", "ZB", "UB")
#: TN is a secondary (from its first roll in 2016); ZT and ZF are controls, reported only.
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
MONTH_CODES = {3: "H", 6: "M", 9: "U", 12: "Z"}
#: Fixed durations (years) used to turn price points into yield bp (CRV-1, AUC-1, AUC-2).
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
#: USD per point of one contract (CME contract specifications: USD 200,000 face for ZT).
USD_PER_POINT = {"ZT": 2000.0, "ZF": 1000.0, "ZN": 1000.0, "TN": 1000.0, "ZB": 1000.0, "UB": 1000.0}
FEE_USD_PER_CONTRACT_RT = 2.50  # tick-v1 fee per contract per round trip (PROCESS.md section 3)
LEGS = ("front", "next", "spread")

type NumLike = float | np.ndarray | pd.Series | list[float]


def study_dir() -> Path:
    """The extract directory."""
    return _extract.study_dir(NAME)


def manifest() -> dict[str, Any]:
    """Windows, roots and row counts of the extract."""
    return _extract.manifest(NAME)


def bars_1m(root: str) -> pd.DataFrame:
    """1-minute bars (front, next, spread; 14:00-15:14 New York) of ``root``, sorted by time."""
    return _extract.bars_1m(NAME, ROOTS, root)


def settlements(root: str) -> pd.DataFrame:
    """Daily settlements and open interest of the front, next and spread of ``root``."""
    _extract.check_root(root, ROOTS)
    s = pd.read_parquet(study_dir() / "settlements.parquet")
    return s[s["root"] == root].reset_index(drop=True)


def rolls() -> pd.DataFrame:
    """The roll schedule of the extract (``rolls.parquet``)."""
    return pd.read_parquet(study_dir() / "rolls.parquet")


def instruments() -> pd.DataFrame:
    """Definitions of the outrights and listed spreads in the extract (``instruments.parquet``)."""
    return pd.read_parquet(study_dir() / "instruments.parquet")


# --- exchange calendar (README definition 1) -------------------------------------------------


def _easter(year: int) -> dt.date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    """The n-th ``weekday`` (Monday 0) of a month; n = -1 is the last one."""
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    nxt = dt.date(year + month // 12, month % 12 + 1, 1)
    last = nxt - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def _observed(day: dt.date) -> dt.date:
    """Saturday holidays are observed on Friday, Sunday holidays on Monday."""
    match day.weekday():
        case 5:
            return day - dt.timedelta(days=1)
        case 6:
            return day + dt.timedelta(days=1)
        case _:
            return day


@cache
def cbot_holidays(year: int) -> frozenset[dt.date]:
    """Full-day closures of CBOT Treasury futures (no settlement) in ``year``, by rule.

    New Year's Day (Sunday observed Monday; a Saturday New Year is not observed on the Friday
    before), Martin Luther King Jr. Day, Presidents' Day, Good Friday, Memorial Day, Juneteenth
    (from 2022), Independence Day, Labor Day, Thanksgiving and Christmas. On these days CME interest
    rate futures either do not trade or trade a halted holiday session booked to the next trade
    date. Columbus Day and Veterans Day are regular sessions. Unscheduled closures are not listed:
    a session without a 15:00 mark is handled by the C1 convention (PROCESS.md section 2b).
    """
    new_year = dt.date(year, 1, 1)
    days = {
        new_year + dt.timedelta(days=1) if new_year.weekday() == 6 else new_year,
        _nth_weekday(year, 1, 0, 3),
        _nth_weekday(year, 2, 0, 3),
        _easter(year) - dt.timedelta(days=2),
        _nth_weekday(year, 5, 0, -1),
        _observed(dt.date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),
        _nth_weekday(year, 11, 3, 4),
        _observed(dt.date(year, 12, 25)),
    }
    if year >= 2022:
        days.add(_observed(dt.date(year, 6, 19)))
    return frozenset(d for d in days if d.weekday() < 5)


def is_business_day(day: dt.date) -> bool:
    """A weekday that is not a CBOT Treasury futures holiday."""
    return day.weekday() < 5 and day not in cbot_holidays(day.year)


def add_business_days(day: dt.date, k: int) -> dt.date:
    """The business day ``k`` business days after ``day`` (before it when ``k`` < 0).

    ``day`` itself must be a business day; ``k`` = 0 returns it.
    """
    if not is_business_day(day):
        msg = f"{day} is not a business day"
        raise ValueError(msg)
    step = 1 if k >= 0 else -1
    out, left = day, abs(k)
    while left:
        out += dt.timedelta(days=step)
        if is_business_day(out):
            left -= 1
    return out


def last_business_day(year: int, month: int) -> dt.date:
    """The last business day of a calendar month."""
    day = dt.date(year + month // 12, month % 12 + 1, 1) - dt.timedelta(days=1)
    while not is_business_day(day):
        day -= dt.timedelta(days=1)
    return day


def first_notice_day(year: int, month: int) -> dt.date:
    """FND of the contract delivering in ``year``-``month`` (last business day before it)."""
    if month not in MONTH_CODES:
        msg = f"Treasury futures deliver in March, June, September, December; got month {month}"
        raise ValueError(msg)
    y, m0 = divmod(year * 12 + month - 2, 12)
    return last_business_day(y, m0 + 1)


def contract_symbol(root: str, year: int, month: int) -> str:
    """The CME symbol of a quarterly contract, one-digit year (``ZNH2``); reused a decade apart."""
    _extract.check_root(root, ROOTS)
    if month not in MONTH_CODES:
        msg = f"no quarterly contract in month {month}"
        raise ValueError(msg)
    return f"{root}{MONTH_CODES[month]}{year % 10}"


#: Business-day offsets from FND that the rules and benchmarks use (README definitions 2-3).
OFFSETS = {"fnd_m15": -15, "fnd_m10": -10, "fnd_m5": -5, "fnd_m3": -3, "fnd_m2": -2, "fpd": -1}


def roll_schedule(root: str, first_fnd: dt.date, last_fnd: dt.date) -> pd.DataFrame:
    """Every quarterly roll of ``root`` with ``first_fnd <= FND <= last_fnd`` (exchange rules only).

    Returns:
        One row per roll: ``root``, ``delivery`` (first day of the delivery month), the front,
        next and spread symbols (front minus next), ``fnd``, the previous roll's FND
        (``prev_fnd``: from the session after it the pair is front and next), and the offsets in
        ``OFFSETS`` as dates.
    """
    _extract.check_root(root, ROOTS)
    rows = []
    for year in range(first_fnd.year, last_fnd.year + 2):
        for month in MONTH_CODES:
            fnd = first_notice_day(year, month)
            if not first_fnd <= fnd <= last_fnd:
                continue
            ny, nm0 = divmod(year * 12 + month - 1 + 3, 12)
            py, pm0 = divmod(year * 12 + month - 1 - 3, 12)
            front = contract_symbol(root, year, month)
            nxt = contract_symbol(root, ny, nm0 + 1)
            row: dict[str, Any] = {
                "root": root,
                "delivery": dt.date(year, month, 1),
                "front_symbol": front,
                "next_symbol": nxt,
                "spread_symbol": f"{front}-{nxt}",
                "fnd": fnd,
                "prev_fnd": first_notice_day(py, pm0 + 1),
            }
            row |= {name: add_business_days(fnd, k) for name, k in OFFSETS.items()}
            rows.append(row)
    return pd.DataFrame(rows).sort_values("fnd", ignore_index=True)


# --- marks, units and costs (README definitions 4-8) ------------------------------------------


def c1_marks(
    bars: pd.DataFrame, *, clock: str = "14:59", fallback_from: str = "14:00"
) -> pd.DataFrame:
    """C1 marks: the close of each instrument's bar starting at ``clock`` New York per session.

    Fallback: the close of the instrument's last bar starting in [``fallback_from``, ``clock``)
    of the same session; otherwise no mark (no row). A mark uses only that session's bars up to
    the end of the ``clock`` bar (complete at ``clock`` + 1 minute).

    Args:
        bars: columns ``ts`` (UTC bar start), ``session_date``, ``instrument_id``, ``symbol``,
            ``close``.
        clock: bar start of the primary mark, ``HH:MM`` New York.
        fallback_from: earliest bar start of the fallback, ``HH:MM`` New York.

    Returns:
        ``instrument_id``, ``symbol``, ``session_date``, ``mark`` (points), ``mark_minute``
        (``HH:MM`` of the bar used) and ``fallback`` (bool).
    """
    need = {"ts", "session_date", "instrument_id", "symbol", "close"}
    if missing := need - set(bars.columns):
        msg = f"bars missing columns {sorted(missing)}"
        raise ValueError(msg)
    if getattr(bars["ts"].dt, "tz", None) is None:
        msg = "bars['ts'] must be tz-aware (UTC)"
        raise ValueError(msg)
    hm = bars["ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M")
    b = bars.assign(mark_minute=hm)
    b = b[(b["mark_minute"] >= fallback_from) & (b["mark_minute"] <= clock)]
    keys = ["instrument_id", "symbol", "session_date"]
    last = b.sort_values("ts").groupby(keys, as_index=False).tail(1)
    out = last[[*keys, "close", "mark_minute"]].rename(columns={"close": "mark"})
    out = out.assign(fallback=out["mark_minute"] != clock)
    return out.sort_values(keys, ignore_index=True)


def points_to_bp(points: NumLike, front_price: NumLike, root: str) -> np.ndarray:
    """Convert a spread (or leg) price change in points to bp of yield of the front leg.

    ``bp = 10^4 * points / (front_price * D_root)`` with the fixed durations in ``DURATION``: the
    P&L per unit (USD 3k DV01 of the front leg, the same number of contracts in the next leg) of
    being long the spread. Being short is its negative.
    """
    return np.asarray(
        1e4
        * np.asarray(points, dtype=float)
        / (np.asarray(front_price, dtype=float) * DURATION[root])
    )


def spread_v1_bp(spread_tick: NumLike, front_price: NumLike, root: str) -> np.ndarray:
    """``spread-v1`` round-trip cost in bp per unit: one spread tick plus USD 2.50 per leg."""
    fees = 2 * FEE_USD_PER_CONTRACT_RT / USD_PER_POINT[root]
    return points_to_bp(np.asarray(spread_tick, dtype=float) + fees, front_price, root)


def tick_v1_legs_bp(
    front_tick: NumLike, next_tick: NumLike, front_price: NumLike, root: str
) -> np.ndarray:
    """``tick-v1`` on two outright legs (the stress): one tick per leg plus USD 2.50 per leg."""
    fees = 2 * FEE_USD_PER_CONTRACT_RT / USD_PER_POINT[root]
    ticks = np.asarray(front_tick, dtype=float) + np.asarray(next_tick, dtype=float)
    return points_to_bp(ticks + fees, front_price, root)
