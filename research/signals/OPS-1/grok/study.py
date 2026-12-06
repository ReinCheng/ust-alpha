"""OPS-1 round 1: Fed coupon operations as a DV01-neutral futures pair.

Implements ``research/signals/OPS-1/README.md`` including amendments 1-3.
Prices and the desk-cost parameters are never written. Point value uses the CME
face in ``ustalpha.units`` because the extract's ``contract_multiplier`` is the
Databento int32 sentinel, not a contract size.

Yield-bp P&L of one unit long a future is ``+(exit - entry) / entry * 1e4 / D``
(amendment 1). A pair is ``direction * (r_F - r_G)`` with CRV-1 durations.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.eval.desk_cost import DeskCost, load
from ustalpha.studies import ops1

HERE = Path(__file__).resolve().parent
RUN_ID = "grok-r1-20261206"
DECISION_K = 3.0
USD_PER_BP = 1000.0 * DECISION_K
FEE_USD = 2.50
MIN_PAR = 100_000_000.0
TN_LAUNCH = dt.date(2016, 1, 11)
NY = ZoneInfo("America/New_York")
DEV = (dt.date(2010, 8, 1), dt.date(2018, 12, 31))
VAL = (dt.date(2019, 1, 1), dt.date(2022, 12, 31))
S5_DEV = (dt.date(2013, 12, 1), dt.date(2018, 12, 31))
COVID = (dt.date(2020, 3, 12), dt.date(2020, 4, 30))
ENTRY_MINUTE = 14 * 60 + 59
ENTRY_FALLBACK = (14 * 60, 14 * 60 + 59)
OPEN_MINUTE = 8 * 60 + 44
SPLIT_MINUTE = 8 * 60 + 59
SPLIT_FALLBACK = (8 * 60 + 45, 8 * 60 + 58)
MARK_1500 = 14 * 60 + 59
CLOCK_1500 = 15 * 60
MATCH_OFFSETS = (-14, -7, 7, 14)
EULER = 0.5772156649015329
COUPON_TYPES = frozenset({"Outright Coupon Purchase", "Outright Coupon Sale"})
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
TERM_MONTHS = {"ZT": 21, "ZF": 50, "ZN": 78, "TN": 113, "ZB": 180, "UB": 300}

type Books = dict[tuple[str, dt.date], BarBook]
type FloatArray = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class BarBook:
    """One symbol-session's minute starts and closes, sorted by minute."""

    minute: NDArray[np.int16]
    close: FloatArray


@dataclass(frozen=True, slots=True, kw_only=True)
class ContractRow:
    """One futures instrument, tick looked up with id, symbol and session date."""

    instrument_id: int
    symbol: str
    root: str
    tick: float
    first_seen: dt.date
    last_seen: dt.date
    delivery_first: dt.date


@dataclass(frozen=True, slots=True, kw_only=True)
class Front:
    """Front contract of one root on one session."""

    session: dt.date
    symbol: str
    instrument_id: int
    rolled: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Operation:
    """One eligible coupon operation. Par is used only by secondary 4."""

    operation_id: str
    day: dt.date
    direction: int
    start: dt.date
    end: dt.date
    close_minute: int
    close_hhmm: str
    par: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Purchase:
    """One purchased future on one operation day, before marks are applied."""

    day: dt.date
    window: str
    root: str
    direction: int
    close_minute: int
    close_hhmm: str
    op_ids: tuple[str, ...]
    par: float
    symbol: str
    instrument_id: int
    hedge: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """Marked leg. Entry and exit are the same contract."""

    root: str
    symbol: str
    instrument_id: int
    entry_session: dt.date
    entry_px: float
    exit_px: float
    tick: float
    front_symbol_at_entry: str
    lookback: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One priced variant observation. No prices are stored."""

    day: dt.date
    window: str
    root_f: str
    root_g: str | None
    direction: int
    close_hhmm: str
    gross_bp: float
    desk_bp: float
    net_bp: float
    stress_bp: float
    overnight_bp: float | None
    intraday_bp: float | None
    front_switch: bool
    weight: float
    op_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Exclusion:
    """One Treasury operation row that does not enter a traded H1 pair."""

    operation_id: str
    day: str
    operation_type: str
    reason: str


def as_date(value: object) -> dt.date:
    """Calendar date of a session label or a timestamp, without shifting the label."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    stamp = pd.Timestamp(value)
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("UTC").tz_localize(None)
    return stamp.date()


def add_months(day: dt.date, months: int) -> dt.date:
    """Add calendar months. ``day.day`` must be valid in the destination month."""
    index = day.month - 1 + months
    return dt.date(day.year + index // 12, index % 12 + 1, day.day)


def window_of(day: dt.date) -> str | None:
    """Development or validation label, or None outside both windows."""
    if DEV[0] <= day <= DEV[1]:
        return "development"
    if VAL[0] <= day <= VAL[1]:
        return "validation"
    return None


def in_covid(day: dt.date) -> bool:
    """True on the day-by-day schedule window named in the diagnostic."""
    return COVID[0] <= day <= COVID[1]


def clock_minute(text: str) -> int | None:
    """Minute of day from ``HH:MM``, or None when the clock is not usable."""
    parts = text.split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if hour > 23 or minute > 59 or hour < 0 or minute < 0:
        return None
    return hour * 60 + minute


def hhmm(minute: int) -> str:
    """``HH:MM`` of a minute of day."""
    return f"{minute // 60:02d}:{minute % 60:02d}"


def finite(value: float) -> float | None:
    """JSON null for a non-finite float."""
    if not math.isfinite(value):
        return None
    return float(value)


def point_usd(root: str) -> float:
    """USD per price point. Face is the CME spec in ``ustalpha.units``."""
    return FACE[root] / 100.0


def yield_bp(entry: float, exit_px: float, root: str) -> float:
    """P&L in yield bp of one unit long, positive when the price rises."""
    return (exit_px - entry) / entry * 1e4 / DURATION[root]


def contracts_for_decision(root: str, price: float) -> float:
    """Contracts that put USD 3k DV01 on one leg at this contract's own price."""
    dv01 = DURATION[root] * price * point_usd(root) * 1e-4
    return DECISION_K * 1000.0 / dv01


def stress_leg_bp(root: str, price: float, tick: float) -> float:
    """One tick plus USD 2.50 per contract, one round trip, in yield bp of the 3k leg."""
    dollars = contracts_for_decision(root, price) * (tick * point_usd(root) + FEE_USD)
    return dollars / USD_PER_BP


def desk_orders_bp(costs: Mapping[str, DeskCost], root: str, n_orders: float) -> float:
    """Desk cost of ``n_orders`` orders of USD 3k DV01, in yield bp. Parameters stay local."""
    return n_orders * costs[root].order_cost_bp(DECISION_K)


def nw_lag(n_obs: int) -> int:
    """Newey-West lag ``max(floor(4 (T/100)^(2/9)), 2)``, capped below ``n_obs``."""
    lag = max(math.floor(4.0 * (n_obs / 100.0) ** (2.0 / 9.0)), 2)
    return min(lag, n_obs - 1)


def nw_t(values: FloatArray) -> float:
    """Newey-West t of the mean, Bartlett weights, lag from the pre-registration."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n_obs = int(v.size)
    if n_obs < 3:
        return math.nan
    lag = nw_lag(n_obs)
    centered = v - v.mean()
    variance = float(centered @ centered) / n_obs
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1)
        variance += 2.0 * weight * float(centered[k:] @ centered[:-k]) / n_obs
    if variance <= 0.0:
        return math.nan
    return float(v.mean() / math.sqrt(variance / n_obs))


def one_sided_p(t_stat: float) -> float:
    """One-sided normal p for mean > 0. A missing t does not reject."""
    if not math.isfinite(t_stat):
        return 1.0
    return 1.0 - statistics.NormalDist().cdf(t_stat)


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    p = np.asarray(p_values, dtype=np.float64)
    m = int(p.size)
    order = np.argsort(p)
    ranked = p[order]
    raw = (m - np.arange(m)) * ranked
    adjusted = np.maximum.accumulate(np.minimum(1.0, raw))
    out = np.empty(m, dtype=np.float64)
    out[order] = adjusted
    return [float(v) for v in out]


def sharpe_moments(values: FloatArray) -> tuple[float, float, float]:
    """Per-observation Sharpe, skew and Pearson kurtosis (normal kurtosis is 3)."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    if v.size < 3:
        return math.nan, math.nan, math.nan
    sd = float(v.std(ddof=1))
    sr = float(v.mean() / sd) if sd > 0.0 else math.nan
    centered = v - v.mean()
    m2 = float(np.mean(centered**2))
    if m2 <= 0.0:
        return sr, math.nan, math.nan
    skew = float(np.mean(centered**3) / m2**1.5)
    kurt = float(np.mean(centered**4) / m2**2)
    return sr, skew, kurt


def deflated_sharpe(
    values: FloatArray, n_trials: int, sr_std: float | None = None
) -> dict[str, float | int | bool | None]:
    """Bailey and Lopez de Prado (2014) deflated Sharpe on one per-period series."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n_obs = int(v.size)
    sr, skew, kurt = sharpe_moments(v)
    assumed = sr_std is None
    sigma = (1.0 / math.sqrt(n_obs - 1)) if assumed or sr_std is None else float(sr_std)
    if n_trials <= 1 or n_obs < 10 or not math.isfinite(sr):
        return {
            "n": n_obs,
            "sr": finite(sr),
            "n_trials": n_trials,
            "sr0": None,
            "dsr": None,
            "sr_trials_std_assumed": assumed,
        }
    z1 = statistics.NormalDist().inv_cdf(1.0 - 1.0 / n_trials)
    z2 = statistics.NormalDist().inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    sr0 = sigma * ((1.0 - EULER) * z1 + EULER * z2)
    den = 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr**2
    if den <= 0.0 or not math.isfinite(den):
        dsr: float | None = None
    else:
        z = (sr - sr0) * math.sqrt(n_obs - 1) / math.sqrt(den)
        dsr = statistics.NormalDist().cdf(z)
    return {
        "n": n_obs,
        "sr": finite(sr),
        "skew": finite(skew),
        "kurtosis_pearson": finite(kurt),
        "n_trials": n_trials,
        "sr0": finite(sr0),
        "dsr": finite(dsr) if dsr is not None else None,
        "sr_trials_std": finite(sigma),
        "sr_trials_std_assumed": assumed,
    }


def close_at(book: BarBook, minute: int) -> float | None:
    """Close of the bar starting at ``minute``, if that bar exists and is positive."""
    i = int(np.searchsorted(book.minute, np.int16(minute)))
    if i < book.minute.size and int(book.minute[i]) == minute:
        px = float(book.close[i])
        if math.isfinite(px) and px > 0.0:
            return px
    return None


def close_last(book: BarBook, start: int, end: int) -> float | None:
    """Close of the last positive bar whose start minute lies in ``[start, end]``."""
    hi = int(np.searchsorted(book.minute, np.int16(end), side="right"))
    lo = int(np.searchsorted(book.minute, np.int16(start), side="left"))
    for i in range(hi - 1, lo - 1, -1):
        px = float(book.close[i])
        if math.isfinite(px) and px > 0.0:
            return px
    return None


def book_of(books: Books, symbol: str, session: dt.date) -> BarBook | None:
    """Bar book for one contract-session, if the extract has it."""
    return books.get((symbol, session))


def prior_index(sessions: Sequence[dt.date], day: dt.date) -> int:
    """How many sessions are strictly before ``day``."""
    lo = 0
    hi_i = len(sessions)
    while lo < hi_i:
        mid = (lo + hi_i) // 2
        if sessions[mid] < day:
            lo = mid + 1
        else:
            hi_i = mid
    return lo


def next_session(sessions: Sequence[dt.date], day: dt.date) -> dt.date | None:
    """The first session strictly after ``day``."""
    lo = 0
    hi_i = len(sessions)
    while lo < hi_i:
        mid = (lo + hi_i) // 2
        if sessions[mid] <= day:
            lo = mid + 1
        else:
            hi_i = mid
    if lo >= len(sessions):
        return None
    return sessions[lo]


def entry_mark(
    books: Books, symbol: str, sessions: Sequence[dt.date], day: dt.date
) -> tuple[dt.date, float, int] | None:
    """15:00 mark of the last prior session that has one.

    C1 puts no cap on how far back that session may be. The third value is the
    number of sessions walked, including those with no mark.
    """
    step = 0
    for index in range(prior_index(sessions, day) - 1, -1, -1):
        step += 1
        session = sessions[index]
        book = book_of(books, symbol, session)
        if book is None:
            continue
        px = close_at(book, ENTRY_MINUTE)
        if px is None:
            px = close_last(book, ENTRY_FALLBACK[0], ENTRY_FALLBACK[1])
        if px is not None:
            return session, px, step
    return None


def exit_mark(books: Books, symbol: str, session: dt.date, close_minute: int) -> float | None:
    """Close of the bar starting one minute before the window, else the prior 15 minutes."""
    book = book_of(books, symbol, session)
    if book is None or close_minute < 1:
        return None
    px = close_at(book, close_minute - 1)
    if px is None:
        px = close_last(book, close_minute - 15, close_minute - 1)
    return px


def minute_mark(
    books: Books,
    symbol: str,
    session: dt.date,
    minute: int,
    fallback: tuple[int, int] | None = None,
) -> float | None:
    """Close of one bar, with an optional last-bar fallback range."""
    book = book_of(books, symbol, session)
    if book is None:
        return None
    px = close_at(book, minute)
    if px is None and fallback is not None:
        px = close_last(book, fallback[0], fallback[1])
    return px


def hedge_root(root: str, covered: set[str], alive: Sequence[str]) -> str | None:
    """Nearest uncovered future by absolute minimum-term gap. Ties take the shorter term."""
    own = TERM_MONTHS[root]
    candidates = [g for g in alive if g != root and g not in covered]
    if not candidates:
        return None
    return min(candidates, key=lambda g: (abs(TERM_MONTHS[g] - own), TERM_MONTHS[g]))


def load_contracts() -> dict[int, ContractRow]:
    """Instrument id to tick, symbol and delivery-month start. Ids are unique in this extract."""
    inst = ops1.instruments()
    fut = inst[inst["instrument_class"].eq("F") & inst["root"].isin(list(ROOTS))]
    out: dict[int, ContractRow] = {}
    for row in fut.itertuples(index=False):
        exp = pd.Timestamp(row.expiration)
        if exp.tzinfo is None:
            exp = exp.tz_localize("UTC")
        delivery = exp.tz_convert(NY).date()
        first = as_date(row.first_seen)
        last = as_date(row.last_seen)
        iid = int(row.instrument_id)
        out[iid] = ContractRow(
            instrument_id=iid,
            symbol=str(row.raw_symbol),
            root=str(row.root),
            tick=float(row.min_price_increment),
            first_seen=first,
            last_seen=last,
            delivery_first=dt.date(delivery.year, delivery.month, 1),
        )
    return out


def tick_on(row: ContractRow, session: dt.date) -> float | None:
    """Tick of this id and symbol on ``session``. Date window is inclusive, UTC calendar dates."""
    if session < row.first_seen or session > row.last_seen:
        return None
    if not math.isfinite(row.tick) or row.tick <= 0.0:
        return None
    return row.tick


def load_fronts() -> dict[str, dict[dt.date, Front]]:
    """Front contract by root and session, from the extract rolls."""
    rolls = ops1.rolls()
    out: dict[str, dict[dt.date, Front]] = {root: {} for root in ROOTS}
    for row in rolls.itertuples(index=False):
        root = str(row.root)
        if root not in out:
            continue
        session = as_date(row.session_date)
        out[root][session] = Front(
            session=session,
            symbol=str(row.front_symbol),
            instrument_id=int(row.front_id),
            rolled=bool(row.rolled),
        )
    return out


def session_list(fronts: Mapping[dt.date, Front]) -> list[dt.date]:
    """Sorted session dates for one root."""
    return sorted(fronts)


def assert_roll_identity(
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> None:
    """Every front id must be that root and symbol on the instrument row."""
    bad = 0
    for root, by_day in fronts.items():
        for front in by_day.values():
            row = contracts.get(front.instrument_id)
            if row is None or row.symbol != front.symbol or row.root != root:
                bad += 1
    if bad:
        msg = f"{bad} front rows do not match instrument id, symbol and root"
        raise RuntimeError(msg)


def load_operations() -> tuple[list[Operation], list[Exclusion]]:
    """Eligible coupon operations, and an exclusion for every other Treasury row."""
    raw = ops1.fed_tsy_ops()
    kept: list[Operation] = []
    excluded: list[Exclusion] = []
    seen: set[str] = set()
    for row in raw.itertuples(index=False):
        oid = str(row.operationId)
        otype = str(row.operationType)
        day_text = str(row.operationDate)
        if oid in seen:
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="duplicate_id"
                )
            )
            continue
        seen.add(oid)
        if otype not in COUPON_TYPES:
            excluded.append(
                Exclusion(operation_id=oid, day=day_text, operation_type=otype, reason="not_coupon")
            )
            continue
        try:
            day = dt.date.fromisoformat(day_text)
            start = dt.date.fromisoformat(str(row.maturityRangeStart))
            end = dt.date.fromisoformat(str(row.maturityRangeEnd))
            par = float(row.totalParAmtAccepted)
        except ValueError:
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="unparseable"
                )
            )
            continue
        if not math.isfinite(par):
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="par_missing"
                )
            )
            continue
        if par < MIN_PAR:
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="par_below_100m"
                )
            )
            continue
        if start > end:
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="inverted_range"
                )
            )
            continue
        minute = clock_minute(str(row.closeTime))
        if minute is None:
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="bad_close_time"
                )
            )
            continue
        sample = window_of(day)
        if sample is None:
            excluded.append(
                Exclusion(
                    operation_id=oid, day=day_text, operation_type=otype, reason="outside_window"
                )
            )
            continue
        direction = 1 if otype == "Outright Coupon Purchase" else -1
        kept.append(
            Operation(
                operation_id=oid,
                day=day,
                direction=direction,
                start=start,
                end=end,
                close_minute=minute,
                close_hhmm=str(row.closeTime),
                par=par,
            )
        )
    return kept, excluded


def alive_roots(day: dt.date, fronts: Mapping[str, Mapping[dt.date, Front]]) -> list[str]:
    """Roots with a front contract that day. TN only from its launch."""
    out: list[str] = []
    for root in ROOTS:
        if root == "TN" and day < TN_LAUNCH:
            continue
        if day in fronts[root]:
            out.append(root)
    return out


def sector_on(
    day: dt.date,
    root: str,
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> dt.date | None:
    """Shortest deliverable maturity: first day of the delivery month plus the CME minimum term."""
    front = fronts[root].get(day)
    if front is None:
        return None
    row = contracts.get(front.instrument_id)
    if row is None or row.symbol != front.symbol:
        return None
    return add_months(row.delivery_first, TERM_MONTHS[root])


def _sector_dates(
    day: dt.date,
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> dict[str, dt.date]:
    """Shortest deliverable date of each future alive that day, when it is after the day."""
    out: dict[str, dt.date] = {}
    for root in alive_roots(day, fronts):
        sector = sector_on(day, root, fronts, contracts)
        if sector is not None and sector > day:
            out[root] = sector
    return out


def _ops_by_future(
    ops: Sequence[Operation], sector: Mapping[str, dt.date]
) -> dict[str, list[Operation]]:
    """Operations whose maturity range contains each future's shortest deliverable date."""
    covered: dict[str, list[Operation]] = {root: [] for root in sector}
    for op in ops:
        for root, maturity in sector.items():
            if op.start <= maturity <= op.end:
                covered[root].append(op)
    return covered


def _one_cover(
    day: dt.date,
    sample: str,
    root: str,
    rows: Sequence[Operation],
    covered: set[str],
    *,
    sector: Mapping[str, dt.date],
    fronts: Mapping[str, Mapping[dt.date, Front]],
) -> tuple[Purchase | None, str | None]:
    """One future's purchase row. Mixed directions are not a purchase."""
    directions = {op.direction for op in rows}
    if len(directions) != 1:
        return None, "mixed_direction"
    front = fronts[root][day]
    latest = max(rows, key=lambda op: op.close_minute)
    hedge = hedge_root(root, covered, list(sector))
    cover = Purchase(
        day=day,
        window=sample,
        root=root,
        direction=next(iter(directions)),
        close_minute=latest.close_minute,
        close_hhmm=latest.close_hhmm,
        op_ids=tuple(sorted(op.operation_id for op in rows)),
        par=float(sum(op.par for op in rows)),
        symbol=front.symbol,
        instrument_id=front.instrument_id,
        hedge=hedge,
    )
    if hedge is None:
        return cover, "no_hedge"
    return cover, None


def _unused_on_day(
    ops: Sequence[Operation],
    purchases: Sequence[Purchase],
    touched: set[str],
    notes: Mapping[str, Sequence[str]],
) -> dict[str, str]:
    """Reason for each operation that no hedged purchase kept."""
    used = {oid for purchase in purchases for oid in purchase.op_ids}
    reasons: dict[str, str] = {}
    for op in ops:
        if op.operation_id in used:
            continue
        if op.operation_id not in touched:
            reasons[op.operation_id] = "range_covers_no_future"
        else:
            reasons[op.operation_id] = ";".join(sorted(set(notes[op.operation_id])))
    return reasons


def _purchases_one_day(
    day: dt.date,
    ops: Sequence[Operation],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> tuple[list[Purchase], list[Purchase], dict[str, str], list[dict[str, str]]]:
    """Purchases, covers, unused-operation reasons and future-level skips for one day."""
    sample = window_of(day)
    if sample is None:
        return [], [], {}, []
    sector = _sector_dates(day, fronts, contracts)
    covered_ops = _ops_by_future(ops, sector)
    covered = {root for root, rows in covered_ops.items() if rows}
    purchases: list[Purchase] = []
    covers: list[Purchase] = []
    skips: list[dict[str, str]] = []
    notes: dict[str, list[str]] = defaultdict(list)
    touched: set[str] = set()
    for root, rows in covered_ops.items():
        if not rows:
            continue
        for op in rows:
            touched.add(op.operation_id)
        cover, reason = _one_cover(day, sample, root, rows, covered, sector=sector, fronts=fronts)
        if reason == "mixed_direction":
            for op in rows:
                notes[op.operation_id].append(f"{root}:mixed_direction")
            skips.append({"day": day.isoformat(), "root": root, "reason": "mixed_direction"})
            continue
        if cover is None:
            continue
        covers.append(cover)
        if reason == "no_hedge":
            for op in rows:
                notes[op.operation_id].append(f"{root}:no_hedge")
            skips.append({"day": day.isoformat(), "root": root, "reason": "no_hedge"})
            continue
        purchases.append(cover)
    return purchases, covers, _unused_on_day(ops, purchases, touched, notes), skips


def build_purchases(
    operations: Sequence[Operation],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> tuple[list[Purchase], list[Purchase], dict[str, str], list[dict[str, str]]]:
    """Map operations to purchased futures. Par is stored and not used to choose the future.

    The second list is every same-direction covered future, including those with no hedge.
    """
    by_day: dict[dt.date, list[Operation]] = defaultdict(list)
    for op in operations:
        by_day[op.day].append(op)
    purchases: list[Purchase] = []
    covers: list[Purchase] = []
    unused_reason: dict[str, str] = {}
    skips: list[dict[str, str]] = []
    for day in sorted(by_day):
        day_purchases, day_covers, day_unused, day_skips = _purchases_one_day(
            day, by_day[day], fronts, contracts
        )
        purchases.extend(day_purchases)
        covers.extend(day_covers)
        unused_reason.update(day_unused)
        skips.extend(day_skips)
    return purchases, covers, unused_reason, skips


def quote_leg(
    *,
    root: str,
    day: dt.date,
    symbol: str,
    instrument_id: int,
    close_minute: int,
    books: Books,
    sessions: Sequence[dt.date],
    fronts: Mapping[dt.date, Front],
    contracts: Mapping[int, ContractRow],
    entry_mode: str,
) -> Leg | None:
    """Mark one leg. ``entry_mode`` is ``prior15`` or ``open0844``."""
    row = contracts.get(instrument_id)
    if row is None or row.symbol != symbol or row.root != root:
        return None
    tick = tick_on(row, day)
    if tick is None:
        return None
    exit_px = exit_mark(books, symbol, day, close_minute)
    if exit_px is None:
        return None
    if entry_mode == "prior15":
        found = entry_mark(books, symbol, sessions, day)
        if found is None:
            return None
        entry_session, entry_px, lookback = found
    elif entry_mode == "open0844":
        entry_px = minute_mark(books, symbol, day, OPEN_MINUTE)
        if entry_px is None:
            return None
        entry_session, lookback = day, 0
    else:
        msg = f"unknown entry mode {entry_mode}"
        raise ValueError(msg)
    front_then = fronts.get(entry_session)
    front_symbol = front_then.symbol if front_then is not None else ""
    return Leg(
        root=root,
        symbol=symbol,
        instrument_id=instrument_id,
        entry_session=entry_session,
        entry_px=entry_px,
        exit_px=exit_px,
        tick=tick,
        front_symbol_at_entry=front_symbol,
        lookback=lookback,
    )


def pair_from_legs(
    *,
    day: dt.date,
    window: str,
    direction: int,
    close_hhmm: str,
    leg_f: Leg,
    leg_g: Leg,
    costs: Mapping[str, DeskCost],
    weight: float,
    op_ids: tuple[str, ...],
    books: Mapping[str, Books],
    split: bool,
) -> Trade:
    """DV01-neutral pair P&L. Desk cost is ``4 |w|`` orders of USD 3k, two per leg."""
    r_f = yield_bp(leg_f.entry_px, leg_f.exit_px, leg_f.root)
    r_g = yield_bp(leg_g.entry_px, leg_g.exit_px, leg_g.root)
    gross = direction * (r_f - r_g) * weight
    unit_cost = desk_orders_bp(costs, leg_f.root, 2.0) + desk_orders_bp(costs, leg_g.root, 2.0)
    desk = unit_cost * abs(weight)
    stress = (
        stress_leg_bp(leg_f.root, leg_f.entry_px, leg_f.tick)
        + stress_leg_bp(leg_g.root, leg_g.entry_px, leg_g.tick)
    ) * abs(weight)
    overnight: float | None = None
    intraday: float | None = None
    if split:
        mark_f = minute_mark(books[leg_f.root], leg_f.symbol, day, SPLIT_MINUTE, SPLIT_FALLBACK)
        mark_g = minute_mark(books[leg_g.root], leg_g.symbol, day, SPLIT_MINUTE, SPLIT_FALLBACK)
        exit_bar = clock_minute(close_hhmm)
        if (
            mark_f is not None
            and mark_g is not None
            and exit_bar is not None
            and exit_bar - 1 > SPLIT_MINUTE
        ):
            on_f = (mark_f - leg_f.entry_px) / leg_f.entry_px * 1e4 / DURATION[leg_f.root]
            on_g = (mark_g - leg_g.entry_px) / leg_g.entry_px * 1e4 / DURATION[leg_g.root]
            id_f = (leg_f.exit_px - mark_f) / leg_f.entry_px * 1e4 / DURATION[leg_f.root]
            id_g = (leg_g.exit_px - mark_g) / leg_g.entry_px * 1e4 / DURATION[leg_g.root]
            overnight = direction * (on_f - on_g) * weight
            intraday = direction * (id_f - id_g) * weight
    front_switch = (
        leg_f.front_symbol_at_entry != leg_f.symbol or leg_g.front_symbol_at_entry != leg_g.symbol
    )
    return Trade(
        day=day,
        window=window,
        root_f=leg_f.root,
        root_g=leg_g.root,
        direction=direction,
        close_hhmm=close_hhmm,
        gross_bp=gross,
        desk_bp=desk,
        net_bp=gross - desk,
        stress_bp=stress,
        overnight_bp=overnight,
        intraday_bp=intraday,
        front_switch=front_switch,
        weight=weight,
        op_ids=op_ids,
    )


def outright_from_leg(
    *,
    day: dt.date,
    window: str,
    direction: int,
    close_hhmm: str,
    leg: Leg,
    costs: Mapping[str, DeskCost],
    op_ids: tuple[str, ...],
) -> Trade:
    """Secondary 1: the purchased future alone, two orders."""
    gross = direction * yield_bp(leg.entry_px, leg.exit_px, leg.root)
    desk = desk_orders_bp(costs, leg.root, 2.0)
    stress = stress_leg_bp(leg.root, leg.entry_px, leg.tick)
    return Trade(
        day=day,
        window=window,
        root_f=leg.root,
        root_g=None,
        direction=direction,
        close_hhmm=close_hhmm,
        gross_bp=gross,
        desk_bp=desk,
        net_bp=gross - desk,
        stress_bp=stress,
        overnight_bp=None,
        intraday_bp=None,
        front_switch=leg.front_symbol_at_entry != leg.symbol,
        weight=1.0,
        op_ids=op_ids,
    )


def build_books(root: str) -> Books:
    """Minute closes for every symbol-session of one root. Volume is not kept."""
    raw = ops1.bars_1m(root)
    minute = raw["ts"].dt.tz_convert(NY)
    frame = pd.DataFrame(
        {
            "symbol": raw["symbol"].astype(str).to_numpy(),
            "session": [as_date(v) for v in raw["session_date"].to_numpy()],
            "minute": (
                minute.dt.hour.to_numpy(dtype=np.int16) * np.int16(60)
                + minute.dt.minute.to_numpy(dtype=np.int16)
            ),
            "close": raw["close"].to_numpy(dtype=np.float64),
        }
    )
    del raw
    ordered = frame.sort_values(["symbol", "session", "minute"], kind="mergesort")
    slim = ordered.drop_duplicates(["symbol", "session", "minute"], keep="last")
    books: Books = {}
    for (symbol, session), grp in slim.groupby(["symbol", "session"], sort=False):
        books[(str(symbol), as_date(session))] = BarBook(
            minute=grp["minute"].to_numpy(dtype=np.int16),
            close=grp["close"].to_numpy(dtype=np.float64),
        )
    return books


def price_purchase(
    purchase: Purchase,
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
    entry_mode: str,
    weight: float = 1.0,
    split: bool = False,
) -> Trade | None:
    """Price one purchased future against its hedge. None when either mark is missing."""
    if purchase.hedge is None:
        return None
    hedge_front = fronts[purchase.hedge].get(purchase.day)
    if hedge_front is None:
        return None
    leg_f = quote_leg(
        root=purchase.root,
        day=purchase.day,
        symbol=purchase.symbol,
        instrument_id=purchase.instrument_id,
        close_minute=purchase.close_minute,
        books=books[purchase.root],
        sessions=sessions[purchase.root],
        fronts=fronts[purchase.root],
        contracts=contracts,
        entry_mode=entry_mode,
    )
    leg_g = quote_leg(
        root=purchase.hedge,
        day=purchase.day,
        symbol=hedge_front.symbol,
        instrument_id=hedge_front.instrument_id,
        close_minute=purchase.close_minute,
        books=books[purchase.hedge],
        sessions=sessions[purchase.hedge],
        fronts=fronts[purchase.hedge],
        contracts=contracts,
        entry_mode=entry_mode,
    )
    if leg_f is None or leg_g is None:
        return None
    if leg_f.symbol != purchase.symbol:
        return None
    if entry_mode == "prior15" and (
        leg_f.entry_session >= purchase.day or leg_g.entry_session >= purchase.day
    ):
        return None
    return pair_from_legs(
        day=purchase.day,
        window=purchase.window,
        direction=purchase.direction,
        close_hhmm=purchase.close_hhmm,
        leg_f=leg_f,
        leg_g=leg_g,
        costs=costs,
        weight=weight,
        op_ids=purchase.op_ids,
        books=books,
        split=split,
    )


def fail_reason(
    purchase: Purchase,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> str:
    """Why a mapped purchase did not become a trade. Checked in mark order."""
    if purchase.hedge is None:
        return "no_hedge"
    hedge_front = fronts[purchase.hedge].get(purchase.day)
    if hedge_front is None:
        return "no_hedge_front"
    reason = "unpriced"
    legs = (
        (purchase.root, purchase.symbol, purchase.instrument_id),
        (purchase.hedge, hedge_front.symbol, hedge_front.instrument_id),
    )
    for root, symbol, iid in legs:
        row = contracts.get(iid)
        if row is None or row.symbol != symbol:
            reason = f"{root}:instrument_mismatch"
        elif tick_on(row, purchase.day) is None:
            reason = f"{root}:tick_unavailable"
        elif exit_mark(books[root], symbol, purchase.day, purchase.close_minute) is None:
            reason = f"{root}:no_exit_bar"
        elif entry_mark(books[root], symbol, sessions[root], purchase.day) is None:
            reason = f"{root}:no_entry_mark"
        else:
            continue
        break
    return reason


def eligible_days(operations: Sequence[Operation], sample: str) -> list[dt.date]:
    """Every operation day in the window, including days that do not trade."""
    return sorted({op.day for op in operations if window_of(op.day) == sample})


def daily_values(trades: Sequence[Trade], days: Sequence[dt.date], field: str) -> FloatArray:
    """Sum of a trade field by day. A day with no trade is zero."""
    totals = dict.fromkeys(days, 0.0)
    for trade in trades:
        if trade.day in totals:
            totals[trade.day] += float(getattr(trade, field))
    return np.array([totals[day] for day in days], dtype=np.float64)


def annualised_sharpe(daily: FloatArray, first: dt.date, last: dt.date) -> tuple[float, float]:
    """Daily Sharpe times sqrt(operation days per year) over the first-to-last operation span."""
    v = daily[np.isfinite(daily)]
    if v.size < 2:
        return math.nan, math.nan
    sd = float(v.std(ddof=1))
    if sd <= 0.0:
        return math.nan, math.nan
    span = max((last - first).days / 365.25, 1.0 / 365.25)
    per_year = v.size / span
    return float(v.mean() / sd * math.sqrt(per_year)), per_year


def concentration(daily: FloatArray, days: Sequence[dt.date]) -> dict[str, object]:
    """Best and worst day, the mean without each, and the leave-one-year-out t range."""
    if daily.size == 0:
        return {}
    i_best = int(np.argmax(daily))
    i_worst = int(np.argmin(daily))
    years = sorted({day.year for day in days})
    loyo: list[dict[str, object]] = []
    for year in years:
        mask = np.array([day.year != year for day in days])
        kept = daily[mask]
        loyo.append(
            {
                "year_left_out": year,
                "n_days": int(kept.size),
                "mean_net_bp_per_day": finite(float(kept.mean())) if kept.size else None,
                "nw_t": finite(nw_t(kept)),
            }
        )
    t_values = [row["nw_t"] for row in loyo if isinstance(row["nw_t"], float)]
    return {
        "best_day": days[i_best].isoformat(),
        "best_day_net_bp": finite(float(daily[i_best])),
        "worst_day": days[i_worst].isoformat(),
        "worst_day_net_bp": finite(float(daily[i_worst])),
        "mean_without_best_day": finite(float(np.mean(np.delete(daily, i_best)))),
        "mean_without_worst_day": finite(float(np.mean(np.delete(daily, i_worst)))),
        "leave_one_year_out": loyo,
        "leave_one_year_out_t_min": finite(min(t_values)) if t_values else None,
        "leave_one_year_out_t_max": finite(max(t_values)) if t_values else None,
    }


def field_mean(trades: Sequence[Trade], name: str) -> float:
    """Mean of one trade field. Empty is NaN."""
    if not trades:
        return math.nan
    return float(np.mean([float(getattr(trade, name)) for trade in trades]))


def summarise(
    trades: Sequence[Trade], days: Sequence[dt.date], *, with_parts: bool
) -> dict[str, object]:
    """Headline statistics on the pair sample and on the daily series of operation days."""
    daily_net = daily_values(trades, days, "net_bp")
    daily_gross = daily_values(trades, days, "gross_bp")
    daily_stress_net = daily_values(trades, days, "gross_bp") - _daily_stress(trades, days)
    sr, per_year = (math.nan, math.nan)
    if days:
        sr, per_year = annualised_sharpe(daily_net, days[0], days[-1])
    sales = [trade for trade in trades if trade.direction < 0]
    purchases = [trade for trade in trades if trade.direction > 0]
    out: dict[str, object] = {
        "n_operation_days": len(days),
        "n_days_with_a_pair": len({trade.day for trade in trades}),
        "n_pairs": len(trades),
        "share_of_sales": (len(sales) / len(trades)) if trades else None,
        "mean_gross_bp_per_pair": finite(field_mean(trades, "gross_bp")),
        "mean_net_bp_per_pair": finite(field_mean(trades, "net_bp")),
        "mean_stress_bp_per_pair": finite(field_mean(trades, "stress_bp")),
        "mean_stress_net_bp_per_pair": finite(
            float(np.mean([trade.gross_bp - trade.stress_bp for trade in trades]))
            if trades
            else math.nan
        ),
        "mean_gross_bp_per_day": finite(float(daily_gross.mean())) if daily_gross.size else None,
        "mean_net_bp_per_day": finite(float(daily_net.mean())) if daily_net.size else None,
        "nw_t_daily_net": finite(nw_t(daily_net)),
        "nw_lag": nw_lag(len(days)) if len(days) >= 3 else None,
        "nw_t_daily_stress_net": finite(nw_t(daily_stress_net)),
        "hit_rate_pairs": finite(float(np.mean([trade.net_bp > 0.0 for trade in trades])))
        if trades
        else None,
        "hit_rate_days": finite(float(np.mean(daily_net > 0.0))) if daily_net.size else None,
        "sharpe_annual": finite(sr),
        "operation_days_per_year": finite(per_year),
        "usd_per_pair": finite(field_mean(trades, "net_bp") * USD_PER_BP),
        "usd_per_day": finite(float(daily_net.mean()) * USD_PER_BP) if daily_net.size else None,
        "concentration": concentration(daily_net, days),
        "by_year": _by_year(trades, days),
        "purchases": _side(purchases, days),
        "sales": _side(sales, days),
    }
    if with_parts:
        out["by_future"] = _by_root(trades, days)
        out["overnight_intraday"] = _parts(trades)
    return out


def _daily_stress(trades: Sequence[Trade], days: Sequence[dt.date]) -> FloatArray:
    """Daily sum of the stress cost in yield bp."""
    return daily_values(trades, days, "stress_bp")


def _side(trades: Sequence[Trade], days: Sequence[dt.date]) -> dict[str, object]:
    """One direction, scored on every eligible operation day."""
    daily = daily_values(trades, days, "net_bp")
    return {
        "n_pairs": len(trades),
        "mean_net_bp_per_pair": finite(field_mean(trades, "net_bp")),
        "mean_gross_bp_per_pair": finite(field_mean(trades, "gross_bp")),
        "mean_net_bp_per_day": finite(float(daily.mean())) if daily.size else None,
        "nw_t_daily_net": finite(nw_t(daily)),
    }


def _by_year(trades: Sequence[Trade], days: Sequence[dt.date]) -> list[dict[str, object]]:
    """Per calendar year, on that year's operation days."""
    rows: list[dict[str, object]] = []
    for year in sorted({day.year for day in days}):
        year_days = [day for day in days if day.year == year]
        year_trades = [trade for trade in trades if trade.day.year == year]
        daily = daily_values(year_trades, year_days, "net_bp")
        rows.append(
            {
                "year": year,
                "n_operation_days": len(year_days),
                "n_pairs": len(year_trades),
                "share_of_sales": (
                    sum(trade.direction < 0 for trade in year_trades) / len(year_trades)
                    if year_trades
                    else None
                ),
                "mean_gross_bp_per_pair": finite(field_mean(year_trades, "gross_bp")),
                "mean_net_bp_per_pair": finite(field_mean(year_trades, "net_bp")),
                "mean_net_bp_per_day": finite(float(daily.mean())) if daily.size else None,
                "nw_t_daily_net": finite(nw_t(daily)) if len(year_days) >= 10 else None,
            }
        )
    return rows


def _by_root(trades: Sequence[Trade], _days: Sequence[dt.date]) -> list[dict[str, object]]:
    """H1 split by the purchased future, scored on the days that future was purchased."""
    rows: list[dict[str, object]] = []
    for root in ROOTS:
        chosen = [trade for trade in trades if trade.root_f == root]
        if not chosen and root not in {trade.root_f for trade in trades}:
            continue
        root_days = sorted({trade.day for trade in chosen})
        # Score the root on the days it traded. The window's other days belong to other futures.
        daily = daily_values(chosen, root_days, "net_bp")
        rows.append(
            {
                "future": root,
                "n_pairs": len(chosen),
                "n_days": len(root_days),
                "mean_gross_bp_per_pair": finite(field_mean(chosen, "gross_bp")),
                "mean_net_bp_per_pair": finite(field_mean(chosen, "net_bp")),
                "mean_stress_net_bp_per_pair": finite(
                    float(np.mean([t.gross_bp - t.stress_bp for t in chosen]))
                    if chosen
                    else math.nan
                ),
                "mean_net_bp_per_day": finite(float(daily.mean())) if daily.size else None,
                "nw_t_daily_net": finite(nw_t(daily)),
                "share_of_sales": (sum(t.direction < 0 for t in chosen) / len(chosen))
                if chosen
                else None,
            }
        )
    return rows


def _parts(trades: Sequence[Trade]) -> dict[str, object]:
    """Gross overnight and intraday parts. Pairs missing the 08:59 mark stay out of this split."""
    held = [
        trade
        for trade in trades
        if trade.overnight_bp is not None and trade.intraday_bp is not None
    ]
    if not held:
        return {"n_pairs": 0}
    overnight = np.array([trade.overnight_bp for trade in held], dtype=np.float64)
    intraday = np.array([trade.intraday_bp for trade in held], dtype=np.float64)
    gross = np.array([trade.gross_bp for trade in held], dtype=np.float64)
    return {
        "n_pairs": len(held),
        "n_left_out": len(trades) - len(held),
        "mean_overnight_gross_bp": finite(float(overnight.mean())),
        "mean_intraday_gross_bp": finite(float(intraday.mean())),
        "mean_sum_gross_bp": finite(float((overnight + intraday).mean())),
        "mean_full_gross_bp": finite(float(gross.mean())),
        "max_abs_sum_gap_bp": finite(float(np.max(np.abs(overnight + intraday - gross)))),
    }


def filter_window(trades: Sequence[Trade], sample: str) -> list[Trade]:
    """Trades whose operation day is in one window."""
    return [trade for trade in trades if trade.window == sample]


def s4_weight(purchase: Purchase, history: Sequence[tuple[dt.date, str, float]]) -> float | None:
    """Par covering F over the median par of at least 10 earlier covering operations. Clipped."""
    earlier = [par for day, root, par in history if root == purchase.root and day < purchase.day]
    if len(earlier) < 10:
        return None
    median = float(np.median(np.array(earlier, dtype=np.float64)))
    if not math.isfinite(median) or median <= 0.0:
        return None
    return float(np.clip(purchase.par / median, 0.25, 2.0))


def build_coverage(
    operations: Sequence[Operation],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> list[tuple[dt.date, str, float]]:
    """One row per (operation, future) the range covers. Used only by secondary 4."""
    by_day: dict[dt.date, list[Operation]] = defaultdict(list)
    for op in operations:
        by_day[op.day].append(op)
    rows: list[tuple[dt.date, str, float]] = []
    for day, ops in by_day.items():
        alive = alive_roots(day, fronts)
        for root in alive:
            sector = sector_on(day, root, fronts, contracts)
            if sector is None or sector <= day:
                continue
            rows.extend((day, root, op.par) for op in ops if op.start <= sector <= op.end)
    return rows


def load_mbs_days() -> list[tuple[dt.date, int, str]]:
    """Agency MBS outright TBA purchases in the secondary-5 development window.

    One row per day: the latest close among operations with par at least USD 100 million.
    """
    raw = ops1.fed_ambs_ops()
    chosen = raw[raw["operationType"].eq("Outright TBA Purchase")]
    by_day: dict[dt.date, list[tuple[int, str]]] = defaultdict(list)
    for row in chosen.itertuples(index=False):
        try:
            day = dt.date.fromisoformat(str(row.operationDate))
            par = float(row.totalAmtAcceptedPar)
        except ValueError:
            continue
        if not S5_DEV[0] <= day <= S5_DEV[1] or not math.isfinite(par) or par < MIN_PAR:
            continue
        minute = clock_minute(str(row.closeTime))
        if minute is None:
            continue
        by_day[day].append((minute, str(row.closeTime)))
    out: list[tuple[dt.date, int, str]] = []
    for day in sorted(by_day):
        minute, text = max(by_day[day])
        out.append((day, minute, text))
    return out


def price_fixed_pair(
    *,
    day: dt.date,
    window: str,
    root_f: str,
    root_g: str,
    direction: int,
    close_minute: int,
    close_hhmm: str,
    entry_mode: str,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
    weight: float = 1.0,
) -> Trade | None:
    """Price a named pair on one session using that session's front contracts."""
    front_f = fronts[root_f].get(day)
    front_g = fronts[root_g].get(day)
    if front_f is None or front_g is None:
        return None
    leg_f = quote_leg(
        root=root_f,
        day=day,
        symbol=front_f.symbol,
        instrument_id=front_f.instrument_id,
        close_minute=close_minute,
        books=books[root_f],
        sessions=sessions[root_f],
        fronts=fronts[root_f],
        contracts=contracts,
        entry_mode=entry_mode,
    )
    leg_g = quote_leg(
        root=root_g,
        day=day,
        symbol=front_g.symbol,
        instrument_id=front_g.instrument_id,
        close_minute=close_minute,
        books=books[root_g],
        sessions=sessions[root_g],
        fronts=fronts[root_g],
        contracts=contracts,
        entry_mode=entry_mode,
    )
    if leg_f is None or leg_g is None:
        return None
    return pair_from_legs(
        day=day,
        window=window,
        direction=direction,
        close_hhmm=close_hhmm,
        leg_f=leg_f,
        leg_g=leg_g,
        costs=costs,
        weight=weight,
        op_ids=(),
        books=books,
        split=False,
    )


def coupon_days_any_size() -> set[dt.date]:
    """Sessions with any coupon purchase or sale, including the small-value tests."""
    raw = ops1.fed_tsy_ops()
    days: set[dt.date] = set()
    for row in raw.itertuples(index=False):
        if str(row.operationType) not in COUPON_TYPES:
            continue
        try:
            days.add(dt.date.fromisoformat(str(row.operationDate)))
        except ValueError:
            continue
    return days


def matched_mean(
    trade_day: dt.date,
    root_f: str,
    root_g: str,
    direction: int,
    close_minute: int,
    *,
    close_hhmm: str,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
    blocked: set[dt.date],
) -> tuple[float, float, int] | None:
    """Mean gross and net of the same pair on d-14, d-7, d+7, d+14 when those dates are clean."""
    found: list[Trade] = []
    session_set = set(sessions[root_f]) & set(sessions[root_g])
    for offset in MATCH_OFFSETS:
        day = trade_day + dt.timedelta(days=offset)
        if day not in session_set or day in blocked:
            continue
        sample = window_of(day) or "outside"
        priced = price_fixed_pair(
            day=day,
            window=sample,
            root_f=root_f,
            root_g=root_g,
            direction=direction,
            close_minute=close_minute,
            close_hhmm=close_hhmm,
            entry_mode="prior15",
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
        )
        if priced is not None:
            found.append(priced)
    if not found:
        return None
    return (
        float(np.mean([item.gross_bp for item in found])),
        float(np.mean([item.net_bp for item in found])),
        len(found),
    )


def _reversal_leg(
    root: str,
    symbol: str,
    instrument_id: int,
    day: dt.date,
    close_minute: int,
    *,
    books: Books,
    contracts: Mapping[int, ContractRow],
) -> Leg | None:
    """Leg of the post-operation reversal: entry is the operation close, exit is the 15:00 mark."""
    row = contracts.get(instrument_id)
    if row is None or row.symbol != symbol or row.root != root:
        return None
    tick = tick_on(row, day)
    entry_px = exit_mark(books, symbol, day, close_minute)
    exit_px = minute_mark(books, symbol, day, MARK_1500, ENTRY_FALLBACK)
    if tick is None or entry_px is None or exit_px is None:
        return None
    return Leg(
        root=root,
        symbol=symbol,
        instrument_id=instrument_id,
        entry_session=day,
        entry_px=entry_px,
        exit_px=exit_px,
        tick=tick,
        front_symbol_at_entry=symbol,
        lookback=0,
    )


def post_operation(
    purchase: Purchase,
    *,
    books: Mapping[str, Books],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> Trade | None:
    """Secondary 3: the pair reversed from the operation close to the 15:00 mark of the same day."""
    if purchase.hedge is None or purchase.close_minute >= CLOCK_1500:
        return None
    hedge = fronts[purchase.hedge].get(purchase.day)
    if hedge is None:
        return None
    leg_f = _reversal_leg(
        purchase.root,
        purchase.symbol,
        purchase.instrument_id,
        purchase.day,
        purchase.close_minute,
        books=books[purchase.root],
        contracts=contracts,
    )
    leg_g = _reversal_leg(
        purchase.hedge,
        hedge.symbol,
        hedge.instrument_id,
        purchase.day,
        purchase.close_minute,
        books=books[purchase.hedge],
        contracts=contracts,
    )
    if leg_f is None or leg_g is None:
        return None
    return pair_from_legs(
        day=purchase.day,
        window=purchase.window,
        direction=-purchase.direction,
        close_hhmm="15:00",
        leg_f=leg_f,
        leg_g=leg_g,
        costs=costs,
        weight=1.0,
        op_ids=purchase.op_ids,
        books=books,
        split=False,
    )


def self_check_algebra() -> None:
    """Known answers for the calendar, the hedge tie and the sign of P&L."""
    assert add_months(dt.date(2014, 3, 1), 78) == dt.date(2020, 9, 1)
    assert add_months(dt.date(2014, 3, 1), 21) == dt.date(2015, 12, 1)
    assert hedge_root("ZF", set(), list(ROOTS)) == "ZN"
    assert hedge_root("ZB", {"TN", "UB", "ZN"}, list(ROOTS)) == "ZF"
    assert hedge_root("ZB", set(), [r for r in ROOTS if r != "TN"]) == "ZN"
    assert hedge_root("ZT", {"ZF"}, list(ROOTS)) == "ZN"
    assert hedge_root("UB", set(), list(ROOTS)) == "ZB"
    assert nw_lag(764) == max(math.floor(4.0 * (7.64) ** (2.0 / 9.0)), 2)
    assert nw_lag(10) == 2
    adjusted = holm([0.01, 0.04, 0.03])
    assert adjusted[0] <= adjusted[2] <= adjusted[1] or math.isclose(adjusted[0], 0.03)
    long_up = yield_bp(100.0, 101.0, "ZN")
    assert long_up > 0.0
    pair = 1 * (yield_bp(100.0, 100.5, "ZN") - yield_bp(100.0, 100.0, "ZF"))
    assert pair > 0.0
    sale = -1 * (yield_bp(100.0, 100.5, "ZN") - 0.0)
    assert sale < 0.0
    # A 1-point move on ZN at 100 is 100 price bp / 6.3 duration.
    assert math.isclose(yield_bp(100.0, 101.0, "ZN"), 100.0 / 6.3)
    # DV01 at price 100: 6.3 * 100 * (100_000/100) * 1e-4 = 63 USD. 3k DV01 is 3000/63 contracts.
    assert math.isclose(contracts_for_decision("ZN", 100.0), 3000.0 / 63.0)
    zn_tick = 1.0 / 64.0
    dollars = (3000.0 / 63.0) * (zn_tick * 1000.0 + FEE_USD)
    assert math.isclose(stress_leg_bp("ZN", 100.0, zn_tick), dollars / USD_PER_BP)


def _corrupt_after(books: Books, symbol: str, session: dt.date, minute: int) -> Books:
    """Copy of ``books`` with this symbol's closes after ``(session, minute)`` replaced."""
    out = dict(books)
    for key, book in books.items():
        if key[0] != symbol:
            continue
        if key[1] < session:
            continue
        if key[1] > session:
            out[key] = BarBook(minute=book.minute, close=np.full_like(book.close, 1.0e9))
            continue
        close = book.close.copy()
        close[book.minute > minute] = 1.0e9
        out[key] = BarBook(minute=book.minute, close=close)
    return out


def corrupt_prices_check_with_symbols(
    rows: Sequence[tuple[Purchase, str, str]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
) -> dict[str, object]:
    """Same check, with the hedge symbol supplied so no price is re-derived from a search."""
    checked = 0
    for purchase, symbol_f, symbol_g in rows:
        hedge = purchase.hedge
        if hedge is None:
            msg = f"priced pair has no hedge {purchase.day} {purchase.root}"
            raise RuntimeError(msg)
        for root, symbol in ((purchase.root, symbol_f), (hedge, symbol_g)):
            entry = entry_mark(books[root], symbol, sessions[root], purchase.day)
            exit_px = exit_mark(books[root], symbol, purchase.day, purchase.close_minute)
            if entry is None or exit_px is None:
                msg = f"missing mark on a traded leg {purchase.day} {root}"
                raise RuntimeError(msg)
            corrupted = _corrupt_after(books[root], symbol, purchase.day, purchase.close_minute - 1)
            entry2 = entry_mark(corrupted, symbol, sessions[root], purchase.day)
            exit2 = exit_mark(corrupted, symbol, purchase.day, purchase.close_minute)
            if entry2 != entry or exit2 != exit_px:
                msg = f"post-exit prices changed a mark for {purchase.day} {root}"
                raise RuntimeError(msg)
            checked += 1
    return {"legs_checked": checked, "passed": True}


def identity_key(purchase: Purchase) -> tuple[str, str, str | None, int, int]:
    """H1 identity. Par and the weight are not part of it."""
    return (
        purchase.day.isoformat(),
        purchase.root,
        purchase.hedge,
        purchase.direction,
        purchase.close_minute,
    )


def _cum_from_entry(
    purchase: Purchase,
    symbol_f: str,
    symbol_g: str,
    *,
    entry_f: float,
    entry_g: float,
    books: Mapping[str, Books],
    minute: int,
) -> float | None:
    """Cumulative pair gross from the stored entry to one minute of the operation session."""
    if purchase.hedge is None or minute < 0 or minute >= 24 * 60:
        return None
    px_f = minute_mark(books[purchase.root], symbol_f, purchase.day, minute)
    px_g = minute_mark(books[purchase.hedge], symbol_g, purchase.day, minute)
    if px_f is None or px_g is None:
        return None
    r_f = yield_bp(entry_f, px_f, purchase.root)
    r_g = yield_bp(entry_g, px_g, purchase.hedge)
    return purchase.direction * (r_f - r_g)


def path_grid(
    rows: Sequence[tuple[Trade, Purchase, str, str, float, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
) -> dict[str, object]:
    """Cumulative pair gross from entry to the next session 15:00, aligned on the operation close.

    ``rows`` carry the entry prices already used by H1 so the path cannot pick a different entry.
    The balanced grid keeps only pairs that have every 5-minute mark, so the average is one path.
    """
    offsets = list(range(-90, 91, 5))
    by_window: dict[str, dict[str, object]] = {}
    for sample in ("development", "validation"):
        chosen = [row for row in rows if row[0].window == sample]
        curves: list[list[float]] = []
        gaps: list[float] = []
        for trade, purchase, symbol_f, symbol_g, entry_f, entry_g in chosen:
            values: list[float] = []
            missing = False
            for offset in offsets:
                minute = purchase.close_minute - 1 + offset
                value = _cum_from_entry(
                    purchase,
                    symbol_f,
                    symbol_g,
                    entry_f=entry_f,
                    entry_g=entry_g,
                    books=books,
                    minute=minute,
                )
                if value is None:
                    missing = True
                    break
                values.append(value)
            if missing:
                continue
            exit_value = values[offsets.index(0)]
            gaps.append(abs(exit_value - trade.gross_bp / trade.weight))
            curves.append(values)
        matrix = np.array(curves, dtype=np.float64) if curves else np.empty((0, len(offsets)))
        balanced = [
            {
                "minute_offset": offset,
                "n": int(matrix.shape[0]),
                "mean_gross_bp": finite(float(matrix[:, i].mean())) if matrix.size else None,
            }
            for i, offset in enumerate(offsets)
        ]
        gap = float(np.max(gaps)) if gaps else None
        if gap is not None and gap > 1e-6:
            msg = f"{sample} path at the close does not match H1 gross ({gap})"
            raise RuntimeError(msg)
        landmarks = _landmarks(chosen, books, sessions)
        by_window[sample] = {
            "around_close_balanced": {
                "n_pairs": len(curves),
                "n_left_out": len(chosen) - len(curves),
                "max_abs_gap_vs_h1_exit_bp": finite(gap) if gap is not None else None,
                "grid": balanced,
            },
            "landmarks": landmarks,
        }
    return by_window


def _landmarks(
    rows: Sequence[tuple[Trade, Purchase, str, str, float, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
) -> list[dict[str, object]]:
    """Named points on the cumulative path. The next 15:00 uses the same contract or is left out."""
    names = (
        "entry",
        "ny_0859",
        "exit_minus_30",
        "exit",
        "exit_plus_30",
        "ny_1500",
        "next_session_1500",
    )
    buckets: dict[str, list[float]] = {name: [] for name in names}
    for trade, purchase, symbol_f, symbol_g, entry_f, entry_g in rows:
        buckets["entry"].append(0.0)
        _add_pair(
            buckets,
            "ny_0859",
            purchase,
            symbol_f,
            symbol_g,
            entry_f=entry_f,
            entry_g=entry_g,
            books=books,
            session=purchase.day,
            minute=SPLIT_MINUTE,
            fallback=SPLIT_FALLBACK,
        )
        _add_pair(
            buckets,
            "exit_minus_30",
            purchase,
            symbol_f,
            symbol_g,
            entry_f=entry_f,
            entry_g=entry_g,
            books=books,
            session=purchase.day,
            minute=purchase.close_minute - 31,
            fallback=None,
        )
        buckets["exit"].append(trade.gross_bp / trade.weight if trade.weight else trade.gross_bp)
        _add_pair(
            buckets,
            "exit_plus_30",
            purchase,
            symbol_f,
            symbol_g,
            entry_f=entry_f,
            entry_g=entry_g,
            books=books,
            session=purchase.day,
            minute=purchase.close_minute + 29,
            fallback=None,
        )
        _add_pair(
            buckets,
            "ny_1500",
            purchase,
            symbol_f,
            symbol_g,
            entry_f=entry_f,
            entry_g=entry_g,
            books=books,
            session=purchase.day,
            minute=MARK_1500,
            fallback=ENTRY_FALLBACK,
        )
        if purchase.hedge is None:
            continue
        nxt_f = next_session(sessions[purchase.root], purchase.day)
        nxt_g = next_session(sessions[purchase.hedge], purchase.day)
        if nxt_f is not None and nxt_f == nxt_g:
            _add_pair(
                buckets,
                "next_session_1500",
                purchase,
                symbol_f,
                symbol_g,
                entry_f=entry_f,
                entry_g=entry_g,
                books=books,
                session=nxt_f,
                minute=MARK_1500,
                fallback=ENTRY_FALLBACK,
            )
    return [
        {
            "point": name,
            "n": len(values),
            "mean_gross_bp": finite(float(np.mean(values))) if values else None,
        }
        for name, values in buckets.items()
    ]


def _add_pair(
    buckets: dict[str, list[float]],
    name: str,
    purchase: Purchase,
    symbol_f: str,
    symbol_g: str,
    *,
    entry_f: float,
    entry_g: float,
    books: Mapping[str, Books],
    session: dt.date,
    minute: int,
    fallback: tuple[int, int] | None,
) -> None:
    """Append one cumulative pair value when both legs have the mark."""
    if purchase.hedge is None or minute < 0:
        return
    px_f = minute_mark(books[purchase.root], symbol_f, session, minute, fallback)
    px_g = minute_mark(books[purchase.hedge], symbol_g, session, minute, fallback)
    if px_f is None or px_g is None:
        return
    r_f = yield_bp(entry_f, px_f, purchase.root)
    r_g = yield_bp(entry_g, px_g, purchase.hedge)
    buckets[name].append(purchase.direction * (r_f - r_g))


def different_sector(
    templates: Sequence[tuple[str, str]],
    purchase_days: Sequence[Purchase],
    covered_on: Mapping[dt.date, set[str]],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
    sample: str,
) -> dict[str, object]:
    """The same (F, G) purchase pair on days the Fed bought some other future and not F."""
    day_close: dict[dt.date, tuple[int, str]] = {}
    bought: dict[dt.date, set[str]] = defaultdict(set)
    for purchase in purchase_days:
        if purchase.window != sample or purchase.direction != 1:
            continue
        bought[purchase.day].add(purchase.root)
        prev = day_close.get(purchase.day)
        if prev is None or purchase.close_minute > prev[0]:
            day_close[purchase.day] = (purchase.close_minute, purchase.close_hhmm)
    trades: list[Trade] = []
    for day, (minute, text) in day_close.items():
        for root_f, root_g in templates:
            covered = covered_on.get(day, set())
            # Neither leg is in a sector the Fed touched. Shorting a purchased
            # hedge would be the reverse of H1, not a different-sector control.
            if root_f in covered or root_g in covered:
                continue
            if not bought[day]:
                continue
            priced = price_fixed_pair(
                day=day,
                window=sample,
                root_f=root_f,
                root_g=root_g,
                direction=1,
                close_minute=minute,
                close_hhmm=text,
                entry_mode="prior15",
                books=books,
                sessions=sessions,
                fronts=fronts,
                contracts=contracts,
                costs=costs,
            )
            if priced is not None:
                trades.append(priced)
    days = sorted({trade.day for trade in trades})
    daily = daily_values(trades, days, "net_bp")
    return {
        "n_templates": len(templates),
        "n_pairs": len(trades),
        "n_days": len(days),
        "mean_gross_bp_per_pair": finite(field_mean(trades, "gross_bp")),
        "mean_net_bp_per_pair": finite(field_mean(trades, "net_bp")),
        "nw_t_daily_net": finite(nw_t(daily)),
        "note": (
            "Each H1 purchase template (F, G) is repriced long F short G on other days in the "
            "window when the Fed bought some future and no operation covered F or G. "
            "Exit is that day's latest purchase close. Diagnostic, not a gate."
        ),
    }


def trade_record(trade: Trade) -> dict[str, object]:
    """Public pair row: dates, futures, direction and derived returns. No prices."""
    return {
        "day": trade.day.isoformat(),
        "window": trade.window,
        "future": trade.root_f,
        "hedge": trade.root_g,
        "direction": trade.direction,
        "close": trade.close_hhmm,
        "weight": trade.weight,
        "gross_bp": finite(trade.gross_bp),
        "net_bp": finite(trade.net_bp),
        "overnight_gross_bp": finite(trade.overnight_bp)
        if trade.overnight_bp is not None
        else None,
        "intraday_gross_bp": finite(trade.intraday_bp) if trade.intraday_bp is not None else None,
        "front_switch": trade.front_switch,
    }


def trial_rows(
    candidate_id: str,
    sample: str,
    trades: Sequence[Trade],
    days: Sequence[dt.date],
    code: str,
    *,
    note: str,
) -> list[dict[str, object]]:
    """Three trial records: net per pair, net per day, and the daily Newey-West t."""
    daily = daily_values(trades, days, "net_bp")
    metrics = (
        ("net_bp_per_pair", field_mean(trades, "net_bp"), "bp", len(trades)),
        ("net_bp_per_day", float(daily.mean()) if daily.size else math.nan, "bp", len(days)),
        ("nw_t", nw_t(daily), "t", len(days)),
    )
    rows: list[dict[str, object]] = []
    for metric, value, unit, n_obs in metrics:
        ok = math.isfinite(value) and n_obs > 0
        rows.append(
            {
                "candidate_id": candidate_id,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": finite(value),
                "unit": unit,
                "n_obs": n_obs,
                "cost_id": "desk-v1",
                "code": code,
                "status": "ok" if ok else "failed",
                "note": note,
            }
        )
    return rows


def write_path_figure(path_report: Mapping[str, object]) -> str | None:
    """Save the average path around the close when both windows have a grid."""
    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    for sample, color in (("development", "#1f4e79"), ("validation", "#b85c38")):
        block = path_report.get(sample)
        if not isinstance(block, dict):
            continue
        held = block.get("around_close_balanced")
        grid = held.get("grid") if isinstance(held, dict) else None
        if not isinstance(grid, list):
            continue
        xs = [
            int(row["minute_offset"])
            for row in grid
            if isinstance(row, dict) and row.get("mean_gross_bp") is not None
        ]
        ys = [
            float(row["mean_gross_bp"])
            for row in grid
            if isinstance(row, dict) and row.get("mean_gross_bp") is not None
        ]
        ax.plot(xs, ys, color=color, lw=1.6, label=sample)
    ax.axvline(0.0, color="#444444", lw=0.8, ls="--")
    ax.axhline(0.0, color="#888888", lw=0.6)
    ax.set_xlabel("Minutes relative to the operation close (New York)")
    ax.set_ylabel("Cumulative gross yield bp since the 15:00 entry")
    ax.set_title("OPS-1 pair path around the operation close")
    ax.legend(frameon=False)
    fig.tight_layout()
    dest = HERE / "path_around_close.png"
    fig.savefig(dest, dpi=120)
    plt.close(fig)
    return dest.name


def median_price_ok(books: Books) -> bool:
    """True when stored closes sit on the futures price scale (points, not a raw integer)."""
    sample: list[float] = []
    for book in books.values():
        if book.close.size:
            sample.append(float(book.close[book.close.size // 2]))
        if len(sample) >= 400:
            break
    if not sample:
        return False
    med = float(np.median(np.array(sample)))
    return 50.0 < med < 200.0


def assert_accounts(
    operations: Sequence[Operation], exclusions: Sequence[Exclusion], raw_n: int
) -> None:
    """Every Treasury row is either an eligible operation or a listed exclusion, once."""
    ids = [op.operation_id for op in operations] + [row.operation_id for row in exclusions]
    if len(ids) != raw_n or len(ids) != len(set(ids)):
        msg = f"operation account failed: rows {raw_n}, ids {len(ids)}, unique {len(set(ids))}"
        raise RuntimeError(msg)


def _attach_unused(
    operations: Sequence[Operation],
    exclusions: list[Exclusion],
    unused_reason: Mapping[str, str],
) -> None:
    """Record eligible operations that no hedged purchase kept."""
    exclusions.extend(
        Exclusion(
            operation_id=op.operation_id,
            day=op.day.isoformat(),
            operation_type="coupon",
            reason=unused_reason[op.operation_id],
        )
        for op in operations
        if op.operation_id in unused_reason
    )


def load_market() -> tuple[
    dict[int, ContractRow],
    dict[str, dict[dt.date, Front]],
    dict[str, list[dt.date]],
    list[Operation],
    list[Exclusion],
    int,
    list[Purchase],
    list[Purchase],
    list[dict[str, str]],
]:
    """Contracts, fronts, eligible operations and the purchase map."""
    self_check_algebra()
    contracts = load_contracts()
    fronts = load_fronts()
    assert_roll_identity(fronts, contracts)
    sessions = {root: session_list(fronts[root]) for root in ROOTS}
    operations, exclusions = load_operations()
    raw_n = len(ops1.fed_tsy_ops())
    purchases, covers, unused_reason, skips = build_purchases(operations, fronts, contracts)
    _attach_unused(operations, exclusions, unused_reason)
    return contracts, fronts, sessions, operations, exclusions, raw_n, purchases, covers, skips


def load_all_books() -> dict[str, Books]:
    """Minute books for every root. Reject a book that is not quoted in points."""
    books: dict[str, Books] = {}
    for root in ROOTS:
        root_books = build_books(root)
        if not median_price_ok(root_books):
            msg = f"{root} closes are not on the points scale"
            raise RuntimeError(msg)
        print(f"books {root} {len(root_books)}", flush=True)
        books[root] = root_books
    return books


def price_h1(
    purchases: Sequence[Purchase],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> tuple[list[Trade], list[tuple[Purchase, str, str, float, float]], list[dict[str, str]]]:
    """H1 trades, path entry prices, and a skip row for each unpriced operation id."""
    h1: list[Trade] = []
    priced: list[tuple[Purchase, str, str, float, float]] = []
    skips: list[dict[str, str]] = []
    for purchase in purchases:
        trade = price_purchase(
            purchase,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            entry_mode="prior15",
            split=True,
        )
        if trade is None:
            reason = fail_reason(purchase, books, sessions, fronts, contracts)
            skips.extend(
                {
                    "day": purchase.day.isoformat(),
                    "root": purchase.root,
                    "reason": reason,
                    "operation_id": oid,
                }
                for oid in purchase.op_ids
            )
            continue
        hedge = purchase.hedge
        if hedge is None:
            msg = "priced trade has no hedge"
            raise RuntimeError(msg)
        hedge_front = fronts[hedge][purchase.day]
        leg_f = entry_mark(
            books[purchase.root], purchase.symbol, sessions[purchase.root], purchase.day
        )
        leg_g = entry_mark(books[hedge], hedge_front.symbol, sessions[hedge], purchase.day)
        if leg_f is None or leg_g is None:
            msg = "priced trade lost its entry on a second read"
            raise RuntimeError(msg)
        h1.append(trade)
        priced.append((purchase, purchase.symbol, hedge_front.symbol, leg_f[1], leg_g[1]))
    return h1, priced, skips


def _mark_failures(
    purchases: Sequence[Purchase],
    used_ids: set[str],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> list[Exclusion]:
    """One exclusion per operation whose every purchased future failed to mark."""
    rows: list[Exclusion] = []
    seen: set[str] = set()
    for purchase in purchases:
        if any(oid in used_ids for oid in purchase.op_ids):
            continue
        reason = fail_reason(purchase, books, sessions, fronts, contracts)
        label = f"{purchase.root}:{reason}"
        for oid in purchase.op_ids:
            if oid in used_ids or oid in seen:
                continue
            rows.append(
                Exclusion(
                    operation_id=oid,
                    day=purchase.day.isoformat(),
                    operation_type="coupon",
                    reason=label,
                )
            )
            seen.add(oid)
    return rows


def account_operations(
    operations: Sequence[Operation],
    exclusions: Sequence[Exclusion],
    h1: Sequence[Trade],
    purchases: Sequence[Purchase],
    raw_n: int,
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> tuple[list[Exclusion], set[str]]:
    """Every Treasury row is a mapped operation or one exclusion."""
    used_ids = {oid for trade in h1 for oid in trade.op_ids}
    final = [row for row in exclusions if row.operation_id not in used_ids]
    final.extend(
        _mark_failures(
            purchases,
            used_ids,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
        )
    )
    mapped = [op for op in operations if op.operation_id in used_ids]
    assert_accounts(mapped, final, raw_n)
    if {op.operation_id for op in mapped} != used_ids:
        msg = "mapped id set drifted"
        raise RuntimeError(msg)
    return final, used_ids


def require_day_counts(operations: Sequence[Operation]) -> tuple[list[dt.date], list[dt.date]]:
    """Eligible operation days. The counts are fixed by the operation file."""
    dev_days = eligible_days(operations, "development")
    val_days = eligible_days(operations, "validation")
    if len(dev_days) != 764 or len(val_days) != 405:
        msg = f"unexpected operation-day counts {len(dev_days)} {len(val_days)}"
        raise RuntimeError(msg)
    return dev_days, val_days


def require_gross_scale(h1: Sequence[Trade]) -> float:
    """Development gross dispersion must sit on a yield-bp scale."""
    dev = [trade.gross_bp for trade in h1 if trade.window == "development"]
    gross_sd = float(np.std(dev, ddof=1))
    print(f"h1 pairs {len(h1)} dev_sd {gross_sd:.3f}", flush=True)
    if not 0.05 < gross_sd < 25.0:
        msg = f"development gross sd {gross_sd} is off the yield-bp scale"
        raise RuntimeError(msg)
    return gross_sd


def entry_audit(
    priced_rows: Sequence[tuple[Purchase, str, str, float, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
) -> tuple[int, int | None]:
    """Pairs whose legs enter on different sessions, and the longest lookback."""
    differ = 0
    steps: list[int] = []
    for purchase, symbol_f, symbol_g, _, _ in priced_rows:
        hedge = purchase.hedge
        if hedge is None:
            msg = "priced pair has no hedge"
            raise RuntimeError(msg)
        em_f = entry_mark(books[purchase.root], symbol_f, sessions[purchase.root], purchase.day)
        em_g = entry_mark(books[hedge], symbol_g, sessions[hedge], purchase.day)
        if em_f is None or em_g is None:
            msg = "priced trade lost its entry on a second read"
            raise RuntimeError(msg)
        if em_f[0] >= purchase.day or em_g[0] >= purchase.day:
            msg = "entry is not before the operation day"
            raise RuntimeError(msg)
        steps.append(em_f[2])
        steps.append(em_g[2])
        if em_f[0] != em_g[0]:
            differ += 1
    lookback = max(steps) if steps else None
    return differ, lookback


def _with_par(op: Operation, par: float) -> Operation:
    """Copy of an operation with a different accepted par."""
    return Operation(
        operation_id=op.operation_id,
        day=op.day,
        direction=op.direction,
        start=op.start,
        end=op.end,
        close_minute=op.close_minute,
        close_hhmm=op.close_hhmm,
        par=par,
    )


def _s4_dev_weights(
    operations: Sequence[Operation],
    purchases: Sequence[Purchase],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> list[float | None]:
    """Development secondary-4 weights. None where the history is shorter than 10."""
    history = build_coverage(operations, fronts, contracts)
    return [s4_weight(p, history) for p in purchases if p.window == "development"]


def _same_identity(left: Sequence[Purchase], right: Sequence[Purchase]) -> bool:
    """True when the purchase map, ignoring par, is unchanged."""
    return [identity_key(p) for p in left] == [identity_key(p) for p in right]


def check_par_corruption(
    operations: Sequence[Operation],
    purchases: Sequence[Purchase],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> None:
    """H1 ignores par. Secondary 4 must move when every accepted par is corrupted."""
    base = _s4_dev_weights(operations, purchases, fronts, contracts)
    flat = [_with_par(op, op.par + 1_000_000.0) for op in operations]
    flat_purchases, _, _, _ = build_purchases(flat, fronts, contracts)
    if not _same_identity(purchases, flat_purchases):
        msg = "changing par accepted changed H1"
        raise RuntimeError(msg)
    if _s4_dev_weights(flat, flat_purchases, fronts, contracts) != base:
        return
    tilted = [_with_par(op, op.par * 1.5 + 5_000_000.0) for op in operations]
    tilted_purchases, _, _, _ = build_purchases(tilted, fronts, contracts)
    if not _same_identity(purchases, tilted_purchases):
        msg = "scaling par accepted changed H1"
        raise RuntimeError(msg)
    if _s4_dev_weights(tilted, tilted_purchases, fronts, contracts) == base:
        msg = "changing par accepted left secondary 4 unchanged"
        raise RuntimeError(msg)


def run_price_causality(
    priced_rows: Sequence[tuple[Purchase, str, str, float, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    operations: Sequence[Operation],
    purchases: Sequence[Purchase],
    *,
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> dict[str, object]:
    """Corrupt prices after each exit, then corrupt par, and require the stated invariance."""
    rows = [(purchase, symbol_f, symbol_g) for purchase, symbol_f, symbol_g, _, _ in priced_rows]
    causality = corrupt_prices_check_with_symbols(rows, books, sessions)
    check_par_corruption(operations, purchases, fronts, contracts)
    causality["par_corruption_h1_unchanged"] = True
    causality["par_corruption_s4_changed"] = True
    print("causality", causality, flush=True)
    return causality


def h1_windows(
    h1: Sequence[Trade],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
) -> tuple[dict[str, object], dict[str, object], list[Trade], list[Trade]]:
    """H1 summaries and the two additional reports that are not gates."""
    dev_trades = filter_window(h1, "development")
    val_trades = filter_window(h1, "validation")
    summary: dict[str, object] = {
        "development": summarise(dev_trades, dev_days, with_parts=True),
        "validation": summarise(val_trades, val_days, with_parts=True),
    }
    no_switch_dev = [trade for trade in dev_trades if not trade.front_switch]
    no_switch_val = [trade for trade in val_trades if not trade.front_switch]
    no_covid_val = [trade for trade in val_trades if not in_covid(trade.day)]
    no_covid_days = [day for day in val_days if not in_covid(day)]
    reports: dict[str, object] = {
        "without_front_switch_pairs": {
            "n_front_switch_pairs": sum(trade.front_switch for trade in h1),
            "development": summarise(no_switch_dev, dev_days, with_parts=False),
            "validation": summarise(no_switch_val, val_days, with_parts=False),
            "definition": (
                "Either leg's traded contract was not the front contract "
                "on that leg's entry session."
            ),
        },
        "without_2020_03_12_to_04_30": {
            "development": summary["development"],
            "validation": summarise(no_covid_val, no_covid_days, with_parts=False),
            "n_validation_days_removed": len(val_days) - len(no_covid_days),
            "n_validation_pairs_removed": len(val_trades) - len(no_covid_val),
        },
    }
    return summary, reports, dev_trades, val_trades


def match_benchmark(
    h1: Sequence[Trade],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> tuple[dict[str, object], list[tuple[Trade, float, float]]]:
    """H1 minus the same pair on calendar dates two weeks and one week away."""
    blocked = coupon_days_any_size()
    excess_rows: list[tuple[Trade, float, float]] = []
    match_counts: list[int] = []
    for trade in h1:
        minute = clock_minute(trade.close_hhmm)
        if minute is None or trade.root_g is None:
            continue
        found = matched_mean(
            trade.day,
            trade.root_f,
            trade.root_g,
            trade.direction,
            minute,
            close_hhmm=trade.close_hhmm,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            blocked=blocked,
        )
        if found is None:
            continue
        gross_b, net_b, n_found = found
        excess_rows.append((trade, trade.gross_bp - gross_b, trade.net_bp - net_b))
        match_counts.append(n_found)
    return _benchmark_block(excess_rows, dev_days, val_days, match_counts), excess_rows


def run_secondaries(
    covers: Sequence[Purchase],
    purchases: Sequence[Purchase],
    h1: Sequence[Trade],
    dev_trades: Sequence[Trade],
    dev_days: Sequence[dt.date],
    *,
    history: Sequence[tuple[dt.date, str, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> tuple[dict[str, object], dict[str, tuple[list[Trade], Sequence[dt.date]]], dict[str, str]]:
    """The six development tests and their Holm-adjusted one-sided p-values."""
    s1 = _secondary_outright(covers, books, sessions, fronts, contracts, costs=costs)
    s2 = _secondary_entry(purchases, books, sessions, fronts, contracts, costs=costs)
    s3 = _secondary_post(h1, purchases, books, fronts, contracts, costs=costs)
    s4 = _secondary_size(
        purchases, history, books, sessions, fronts, contracts=contracts, costs=costs
    )
    s5 = _secondary_mbs(books, sessions, fronts, contracts, costs)
    s6 = [trade for trade in dev_trades if trade.direction > 0]
    s5_days = [day for day, _, _ in load_mbs_days()]
    names = {
        "S1": "outright",
        "S2": "entry at the 08:44 bar",
        "S3": "reversed from the close to 15:00",
        "S4": "sized by par versus the earlier median; not tradable at entry",
        "S5": "agency MBS, long ZN short ZF, 2013-12 through 2018",
        "S6": "purchases only, sale pairs dropped, sale-only days kept as zero",
    }
    inputs: dict[str, tuple[list[Trade], Sequence[dt.date]]] = {
        "S1": (s1, dev_days),
        "S2": (s2, dev_days),
        "S3": (s3, dev_days),
        "S4": (s4, dev_days),
        "S5": (s5, s5_days),
        "S6": (s6, dev_days),
    }
    p_values = [
        one_sided_p(nw_t(daily_values(trades, days, "net_bp"))) for trades, days in inputs.values()
    ]
    adjusted = holm(p_values)
    secondary: dict[str, object] = {}
    paired = zip(inputs.items(), p_values, adjusted, strict=True)
    for (key, (trades, days)), p_raw, p_adj in paired:
        block = summarise(trades, days, with_parts=False)
        block["holm_p_one_sided"] = p_adj
        block["raw_p_one_sided"] = p_raw
        block["description"] = names[key]
        secondary[key] = block
    return secondary, inputs, names


def run_placebo(
    h1: Sequence[Trade],
    purchases: Sequence[Purchase],
    operations: Sequence[Operation],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> dict[str, object]:
    """Same purchase templates on days the Fed bought a different future."""
    templates = sorted(
        {(t.root_f, t.root_g) for t in h1 if t.direction > 0 and t.root_g is not None}
    )
    covered_on = _covered_sets(operations, fronts, contracts)
    return {
        sample: different_sector(
            [(a, b) for a, b in templates if window_has_template(h1, sample, a, b)],
            purchases,
            covered_on,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            sample=sample,
        )
        for sample in ("development", "validation")
    }


def decide_kill(
    h1_summary: Mapping[str, object], benchmark: Mapping[str, object]
) -> dict[str, object]:
    """Pre-registered kill criteria. ``l1_pass`` is not a holdout claim."""
    dev = h1_summary["development"]
    val = h1_summary["validation"]
    dev_b = benchmark["development"]
    dev_mean = dev["mean_net_bp_per_pair"] if isinstance(dev, dict) else None
    dev_t = dev["nw_t_daily_net"] if isinstance(dev, dict) else None
    val_mean = val["mean_net_bp_per_pair"] if isinstance(val, dict) else None
    excess = dev_b["mean_excess_net_bp_per_pair"] if isinstance(dev_b, dict) else None
    k1 = (
        isinstance(dev_mean, float) and isinstance(dev_t, float) and dev_mean > 0.0 and dev_t >= 1.5
    )
    k2 = isinstance(val_mean, float) and val_mean > 0.0
    beats = isinstance(excess, float) and excess > 0.0
    if not k1 or not k2:
        verdict = "reject"
    elif not beats:
        verdict = "watch"
    else:
        verdict = "l1_pass"
    return {
        "development_mean_net_positive_and_t_at_least_1_5": {
            "pass": k1,
            "mean_net_bp_per_pair": dev_mean,
            "nw_t": dev_t,
        },
        "validation_mean_net_positive": {"pass": k2, "mean_net_bp_per_pair": val_mean},
        "development_exceeds_matched_days": {
            "pass": beats,
            "mean_excess_net_bp_per_pair": excess,
            "binds_only_if_1_and_2_pass": True,
        },
        "verdict": verdict,
        "verdict_note": (
            "l1_pass means kill criteria 1-3 pass. The holdout is not in this extract "
            "and is not run. validated is not claimed."
        ),
    }


def trial_dispersion(values: Sequence[float]) -> float | None:
    """Sample standard deviation of the finite trial Sharpes."""
    finite_srs = [sr for sr in values if math.isfinite(sr)]
    if len(finite_srs) > 2:
        return float(np.std(finite_srs, ddof=1))
    return None


def sharpe_reports(
    dev_trades: Sequence[Trade],
    dev_days: Sequence[dt.date],
    secondary_inputs: Mapping[str, tuple[list[Trade], Sequence[dt.date]]],
) -> tuple[dict[str, float | int | bool | None], dict[str, float | int | bool | None]]:
    """Deflated Sharpe of development H1, with assumed and observed trial dispersion."""
    pieces = {
        key: daily_values(trades, days, "net_bp")
        for key, (trades, days) in secondary_inputs.items()
    }
    dsr_values = {"H1": daily_values(dev_trades, dev_days, "net_bp"), **pieces}
    trial_srs = [sharpe_moments(series)[0] for series in dsr_values.values()]
    assumed = deflated_sharpe(dsr_values["H1"], n_trials=7, sr_std=None)
    observed = deflated_sharpe(dsr_values["H1"], n_trials=7, sr_std=trial_dispersion(trial_srs))
    return assumed, observed


def _field(block: object, name: str) -> object:
    """One field of a summary block, or None when the block is not a dict."""
    if isinstance(block, dict):
        return block.get(name)
    return None


def assemble_results(
    *,
    h1_summary: Mapping[str, object],
    benchmark: Mapping[str, object],
    reports: Mapping[str, object],
    placebo: Mapping[str, object],
    paths: Mapping[str, object],
    secondary: Mapping[str, object],
    kill: Mapping[str, object],
    dsr: Mapping[str, float | int | bool | None],
    dsr_observed: Mapping[str, float | int | bool | None],
    causality: Mapping[str, object],
    final_exclusions: Sequence[Exclusion],
    skips: Sequence[dict[str, str]],
    h1: Sequence[Trade],
    raw_n: int,
    operations: Sequence[Operation],
    used_ids: set[str],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    gross_sd: float,
    entry_gap: int,
    lookback_max: int | None,
) -> dict[str, object]:
    """The public results document. The path figure is filled in after this is written."""
    dev_block = h1_summary["development"]
    val_block = h1_summary["validation"]
    return {
        "signal": "OPS-1",
        "run_id": RUN_ID,
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_dv01_usd": 3000,
        "n_variants_evaluated": 7,
        "variants_counted": ["H1", "S1", "S2", "S3", "S4", "S5", "S6"],
        "benchmark_logged_not_counted": True,
        "h1": h1_summary,
        "benchmark_b": benchmark,
        "diagnostics": {
            "validation_without_2020_03_12_to_04_30": _field(
                reports["without_2020_03_12_to_04_30"], "validation"
            ),
            "sup1_monthly_correlation": {
                "status": "unavailable",
                "reason": (
                    "SUP-1's monthly signal is the clipped 12-month change in privately held "
                    "ten-year equivalents over GDP. That table is not in the OPS-1 extract, and "
                    "no proxy was substituted."
                ),
            },
        },
        "additional_reports": reports,
        "h1_by_purchased_future": {
            "development": _field(dev_block, "by_future"),
            "validation": _field(val_block, "by_future"),
        },
        "different_sector_placebo": placebo,
        "path": paths,
        "path_figure": None,
        "secondary": secondary,
        "kill_criteria": kill,
        "deflated_sharpe_h1_development": dsr,
        "deflated_sharpe_h1_development_observed_trial_dispersion": dsr_observed,
        "causality": causality,
        "exclusions": [asdict(row) for row in final_exclusions],
        "future_skips": list(skips),
        "pairs": [trade_record(trade) for trade in h1],
        "checks": {
            "n_treasury_rows": raw_n,
            "n_eligible_operations": len(operations),
            "n_mapped_operations": len(used_ids),
            "n_exclusions": len(final_exclusions),
            "account_balances": len(used_ids) + len(final_exclusions) == raw_n,
            "development_days": len(dev_days),
            "validation_days": len(val_days),
            "development_gross_sd_bp": gross_sd,
            "entry_sessions_differ": entry_gap,
            "lookback_max": lookback_max,
            "front_switch_pairs": sum(trade.front_switch for trade in h1),
            "exclusion_reasons": dict(
                sorted(Counter(row.reason for row in final_exclusions).items())
            ),
        },
    }


def write_trials(
    results: Mapping[str, object],
    *,
    dev_trades: Sequence[Trade],
    val_trades: Sequence[Trade],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    excess_rows: Sequence[tuple[Trade, float, float]],
    secondary_inputs: Mapping[str, tuple[list[Trade], Sequence[dt.date]]],
    names: Mapping[str, str],
) -> None:
    """Write results.json and trials.jsonl. The code hash is the bytes of this file."""
    (HERE / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False), encoding="utf-8"
    )
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    note_h1 = "H1 desk net, zero on operation days with no pair"
    note_b = (
        "H1 net minus the mean of matched non-operation days; days with no matched pair are zero"
    )
    trials: list[dict[str, object]] = []
    trials += trial_rows("OPS-1/H1/base", "development", dev_trades, dev_days, code, note=note_h1)
    trials += trial_rows("OPS-1/H1/base", "validation", val_trades, val_days, code, note=note_h1)
    ids = (
        ("S1", "OPS-1/S1/outright"),
        ("S2", "OPS-1/S2/entry0845"),
        ("S3", "OPS-1/S3/post-op"),
        ("S4", "OPS-1/S4/size"),
        ("S5", "OPS-1/S5/mbs"),
        ("S6", "OPS-1/S6/purchases-only"),
    )
    for key, cid in ids:
        trades, days = secondary_inputs[key]
        trials += trial_rows(cid, "development", trades, days, code, note=names[key])
    for sample, days in (("development", dev_days), ("validation", val_days)):
        excess_trades = [
            _excess_trade(trade, net) for trade, _, net in excess_rows if trade.window == sample
        ]
        trials += trial_rows("OPS-1/B/matched-days", sample, excess_trades, days, code, note=note_b)
    lines = [json.dumps(row, separators=(",", ":"), allow_nan=False) for row in trials]
    (HERE / "trials.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def assert_positive_decision_cost(costs: Mapping[str, DeskCost]) -> None:
    """Each root has a positive finite desk cost at the decision size. The value is not stored."""
    for root in ROOTS:
        cost_bp = costs[root].order_cost_bp(DECISION_K)
        if not math.isfinite(cost_bp) or cost_bp <= 0.0:
            msg = f"{root} has no positive desk cost at the decision size"
            raise RuntimeError(msg)


def assert_split(summary: Mapping[str, object]) -> None:
    """Overnight plus intraday rebuilds the pair gross for every pair that has the split."""
    for sample in ("development", "validation"):
        block = summary[sample]
        if not isinstance(block, dict):
            continue
        parts = block.get("overnight_intraday")
        if not isinstance(parts, dict) or not parts.get("n_pairs"):
            continue
        gap = parts.get("max_abs_sum_gap_bp")
        if not isinstance(gap, float) or gap > 1e-6:
            msg = f"{sample} overnight plus intraday does not rebuild the pair return"
            raise RuntimeError(msg)


def main() -> None:
    """Run H1, the benchmark, the diagnostics and the six secondary tests."""
    loaded = load_market()
    contracts, fronts, sessions, operations, exclusions, raw_n, purchases, covers, skips = loaded
    dev_days, val_days = require_day_counts(operations)
    print(
        f"map ops {len(operations)} purchases {len(purchases)} "
        f"days {len(dev_days)} {len(val_days)}",
        flush=True,
    )
    books = load_all_books()
    costs = load(ops1.study_dir() / "desk_cost.toml")
    assert_positive_decision_cost(costs)
    h1, priced_rows, extra_skips = price_h1(
        purchases,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    skips.extend(extra_skips)
    final_exclusions, used_ids = account_operations(
        operations,
        exclusions,
        h1,
        purchases,
        raw_n,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
    )
    gross_sd = require_gross_scale(h1)
    entry_gap, lookback_max = entry_audit(priced_rows, books, sessions)
    causality = run_price_causality(
        priced_rows,
        books,
        sessions,
        operations,
        purchases,
        fronts=fronts,
        contracts=contracts,
    )
    h1_summary, reports, dev_trades, val_trades = h1_windows(h1, dev_days, val_days)
    assert_split(h1_summary)
    history = build_coverage(operations, fronts, contracts)
    benchmark, excess_rows = match_benchmark(
        h1,
        dev_days,
        val_days,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    secondary, secondary_inputs, names = run_secondaries(
        covers,
        purchases,
        h1,
        dev_trades,
        dev_days,
        history=history,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    placebo = run_placebo(
        h1,
        purchases,
        operations,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    path_rows = [
        (trade, purchase, symbol_f, symbol_g, entry_f, entry_g)
        for trade, (purchase, symbol_f, symbol_g, entry_f, entry_g) in zip(
            h1, priced_rows, strict=True
        )
    ]
    paths = path_grid(path_rows, books, sessions)
    dsr, dsr_observed = sharpe_reports(dev_trades, dev_days, secondary_inputs)
    kill = decide_kill(h1_summary, benchmark)
    results = assemble_results(
        h1_summary=h1_summary,
        benchmark=benchmark,
        reports=reports,
        placebo=placebo,
        paths=paths,
        secondary=secondary,
        kill=kill,
        dsr=dsr,
        dsr_observed=dsr_observed,
        causality=causality,
        final_exclusions=final_exclusions,
        skips=skips,
        h1=h1,
        raw_n=raw_n,
        operations=operations,
        used_ids=used_ids,
        dev_days=dev_days,
        val_days=val_days,
        gross_sd=gross_sd,
        entry_gap=entry_gap,
        lookback_max=lookback_max,
    )
    write_trials(
        results,
        dev_trades=dev_trades,
        val_trades=val_trades,
        dev_days=dev_days,
        val_days=val_days,
        excess_rows=excess_rows,
        secondary_inputs=secondary_inputs,
        names=names,
    )
    figure = write_path_figure(paths)
    if figure is not None:
        results["path_figure"] = figure
        (HERE / "results.json").write_text(
            json.dumps(results, indent=2, allow_nan=False), encoding="utf-8"
        )
    dev_block = h1_summary["development"]
    val_block = h1_summary["validation"]
    print(
        "DONE",
        "verdict",
        kill["verdict"],
        "dev_net",
        _field(dev_block, "mean_net_bp_per_pair"),
        "dev_t",
        _field(dev_block, "nw_t_daily_net"),
        "val_net",
        _field(val_block, "mean_net_bp_per_pair"),
        flush=True,
    )


def window_has_template(trades: Sequence[Trade], sample: str, root_f: str, root_g: str) -> bool:
    """True when H1 traded this purchase pair at least once in the window."""
    return any(
        t.window == sample and t.root_f == root_f and t.root_g == root_g and t.direction > 0
        for t in trades
    )


def _covered_sets(
    operations: Sequence[Operation],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> dict[dt.date, set[str]]:
    """Futures covered by any eligible operation that day, either direction."""
    by_day: dict[dt.date, list[Operation]] = defaultdict(list)
    for op in operations:
        by_day[op.day].append(op)
    out: dict[dt.date, set[str]] = {}
    for day, ops in by_day.items():
        covered: set[str] = set()
        for root in alive_roots(day, fronts):
            sector = sector_on(day, root, fronts, contracts)
            if sector is None:
                continue
            if any(op.start <= sector <= op.end for op in ops):
                covered.add(root)
        out[day] = covered
    return out


def _excess_trade(trade: Trade, excess_net: float) -> Trade:
    """A trade whose net is the excess over matched days, for the daily excess series."""
    return Trade(
        day=trade.day,
        window=trade.window,
        root_f=trade.root_f,
        root_g=trade.root_g,
        direction=trade.direction,
        close_hhmm=trade.close_hhmm,
        gross_bp=excess_net,
        desk_bp=0.0,
        net_bp=excess_net,
        stress_bp=0.0,
        overnight_bp=None,
        intraday_bp=None,
        front_switch=trade.front_switch,
        weight=1.0,
        op_ids=trade.op_ids,
    )


def _benchmark_block(
    rows: Sequence[tuple[Trade, float, float]],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    match_counts: Sequence[int],
) -> dict[str, object]:
    """H1 minus benchmark (b), per window."""
    out: dict[str, object] = {
        "mean_matches_per_pair": finite(float(np.mean(match_counts))) if match_counts else None
    }
    for sample, days in (("development", dev_days), ("validation", val_days)):
        chosen = [(trade, gross, net) for trade, gross, net in rows if trade.window == sample]
        nets = np.array([net for _, _, net in chosen], dtype=np.float64)
        grosses = np.array([gross for _, gross, _ in chosen], dtype=np.float64)
        excess_trades = [_excess_trade(trade, net) for trade, _, net in chosen]
        daily = daily_values(excess_trades, days, "net_bp")
        matched_days = sorted({trade.day for trade, _, _ in chosen})
        daily_matched = daily_values(excess_trades, matched_days, "net_bp")
        cost_gap = float(np.max(np.abs(nets - grosses))) if nets.size else 0.0
        out[sample] = {
            "n_pairs_with_a_match": len(chosen),
            "n_days_with_a_match": len(matched_days),
            "mean_excess_gross_bp_per_pair": finite(float(grosses.mean()))
            if grosses.size
            else None,
            "mean_excess_net_bp_per_pair": finite(float(nets.mean())) if nets.size else None,
            "mean_excess_net_bp_per_day": finite(float(daily.mean())) if daily.size else None,
            "nw_t_daily_excess": finite(nw_t(daily)),
            "nw_t_on_days_with_a_match": finite(nw_t(daily_matched)),
            "desk_cost_cancels": cost_gap < 1e-9,
            "daily_series": (
                "nw_t_daily_excess zeros an eligible operation day that has no matched pair. "
                "nw_t_on_days_with_a_match drops those days. The gate uses the per-pair mean."
            ),
        }
    return out


def _secondary_outright(
    covers: Sequence[Purchase],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    *,
    costs: Mapping[str, DeskCost],
) -> list[Trade]:
    """Secondary 1: every same-direction covered future, including those with no hedge."""
    trades: list[Trade] = []
    for purchase in covers:
        if purchase.window != "development":
            continue
        leg = quote_leg(
            root=purchase.root,
            day=purchase.day,
            symbol=purchase.symbol,
            instrument_id=purchase.instrument_id,
            close_minute=purchase.close_minute,
            books=books[purchase.root],
            sessions=sessions[purchase.root],
            fronts=fronts[purchase.root],
            contracts=contracts,
            entry_mode="prior15",
        )
        if leg is None:
            continue
        trades.append(
            outright_from_leg(
                day=purchase.day,
                window=purchase.window,
                direction=purchase.direction,
                close_hhmm=purchase.close_hhmm,
                leg=leg,
                costs=costs,
                op_ids=purchase.op_ids,
            )
        )
    return trades


def _secondary_entry(
    purchases: Sequence[Purchase],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    *,
    costs: Mapping[str, DeskCost],
) -> list[Trade]:
    """Secondary 2: development H1 pairs entered at the 08:44 bar."""
    trades: list[Trade] = []
    for purchase in purchases:
        if purchase.window != "development":
            continue
        trade = price_purchase(
            purchase,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            entry_mode="open0844",
            split=False,
        )
        if trade is not None:
            trades.append(trade)
    return trades


def _secondary_post(
    h1: Sequence[Trade],
    purchases: Sequence[Purchase],
    books: Mapping[str, Books],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    *,
    costs: Mapping[str, DeskCost],
) -> list[Trade]:
    """Secondary 3 on development pairs whose window closes before 15:00."""
    have = {(trade.day, trade.root_f) for trade in h1}
    trades: list[Trade] = []
    for purchase in purchases:
        if purchase.window != "development" or (purchase.day, purchase.root) not in have:
            continue
        trade = post_operation(
            purchase, books=books, fronts=fronts, contracts=contracts, costs=costs
        )
        if trade is not None:
            trades.append(trade)
    return trades


def _secondary_size(
    purchases: Sequence[Purchase],
    history: Sequence[tuple[dt.date, str, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    *,
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> list[Trade]:
    """Secondary 4. A size ``w`` pays ``4|w|`` orders of USD 3k DV01."""
    trades: list[Trade] = []
    for purchase in purchases:
        if purchase.window != "development":
            continue
        weight = s4_weight(purchase, history)
        if weight is None:
            continue
        trade = price_purchase(
            purchase,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            entry_mode="prior15",
            weight=weight,
            split=False,
        )
        if trade is not None:
            trades.append(trade)
    return trades


def _secondary_mbs(
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> list[Trade]:
    """Secondary 5: long ZN short ZF into the MBS window close."""
    trades: list[Trade] = []
    for day, minute, text in load_mbs_days():
        trade = price_fixed_pair(
            day=day,
            window="development",
            root_f="ZN",
            root_g="ZF",
            direction=1,
            close_minute=minute,
            close_hhmm=text,
            entry_mode="prior15",
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
        )
        if trade is not None:
            trades.append(trade)
    return trades


if __name__ == "__main__":
    main()
