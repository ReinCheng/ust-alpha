"""Run the registered REB-1 development and validation study on the restricted extract.

Run from the worktree with `uv run --locked python research/signals/REB-1/codex/study.py`.
The script writes aggregate results beside itself. It requires the REB-1 worker extract and
refuses sessions outside the registered development and validation span.
"""

import json
import math
import runpy
import tomllib
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import reb1
from ustalpha.units import spec

OUT = Path(__file__).resolve().parent
NY = "America/New_York"
LAST_DECISION_BAR = 14 * 60 + 58
AT_15 = 15 * 60
AT_0820 = 8 * 60 + 20
SESSIONS_PER_YEAR = 252
TARGET = 0.60
BANDS = np.arange(26, dtype=float) / 1000
THRESHOLD_SCALE = 0.015
ORDER_DV01_USD = 1000 * desk_cost.DECISION_K
STRESS_FEE_USD = 2.50
# Fixed-duration translation used by EOM-1 and SEAS-1. Positive strategy bp means profits.
DURATION = {"ZN": 6.3, "ZF": 4.1, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
TN_LAUNCH = date(
    2016, 1, 12
)  # Extract quality.csv identifies the preceding TN as a different root.
OUTAGE = date(2014, 10, 3)  # The scheduled session is absent from the extract (quality.csv).
FND_BUSINESS_DAY = pd.offsets.CustomBusinessDay(
    calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday]),
)
PRICE_COLUMNS = ["open", "high", "low", "close"]
CONTRACT_KEY = ["instrument_id", "symbol"]
BAR_KEY = ["session_date", *CONTRACT_KEY]
ROOTS = tuple(DURATION)

type Json = dict[str, Any]
type Floats = npt.NDArray[np.float64]
type Contract = tuple[int, str]
type MarkKey = tuple[date, Contract]
type Signal = Literal["weight", "threshold_piece", "calendar_piece"]
type DayFilter = Literal["all", "strong", "last_five", "non_month_end"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One registered position rule and its fill clock in New York."""

    name: str
    root: str = "ZN"
    signal: Signal = "weight"
    day_filter: DayFilter = "all"
    delayed: bool = False


H1 = Variant(name="H1")
SECONDARY = (
    Variant(name="threshold_only", signal="threshold_piece"),
    Variant(name="calendar_only", signal="calendar_piece"),
    Variant(name="entry_0820", delayed=True),
    *(Variant(name=f"trade_{root}", root=root) for root in ROOTS if root != "ZN"),
    Variant(name="abs_weight_above_expanding_median", day_filter="strong"),
    Variant(name="last_five_only", day_filter="last_five"),
    Variant(name="outside_last_five_only", day_filter="non_month_end"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive limits for marks, expressed as CME session dates."""

    name: str
    start: date
    end: date

    def dates(self, calendar: Calendar) -> list[date]:
        """Return all study session dates in this window, including its final mark date."""
        return [day for day in calendar.dates if self.start <= day <= self.end]


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Scheduled session dates and known business-day flags, with an EOM-1 schedule."""

    dates: tuple[date, ...]
    flags: pd.DataFrame
    eom: tuple[tuple[date, date], ...]
    excluded_weekends: tuple[date, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Terms:
    """An outright's first notice date and one tick in contract points."""

    notice: date
    tick_points: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """Observed prices in contract points and bar-start minutes on the session's NY date."""

    decision: float = math.nan
    before_15: float = math.nan
    at_15: float = math.nan
    at_0820: float = math.nan
    minute_15: int = -1
    minute_0820: int = -1

    @property
    def can_fill_15(self) -> bool:
        """An exact 15:00 open or 14:59 bar close can price a post-decision fill."""
        return self.minute_15 >= AT_15 - 1

    @property
    def can_fill_0820(self) -> bool:
        """An exact 08:20 open or 08:19 bar close can price the delayed fill."""
        return self.minute_0820 >= AT_0820 - 1


NO_MARK = Mark()


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Session-indexed contract choices and marks, keyed by ID and dated symbol."""

    root: str
    active: Mapping[date, Contract]
    marks: Mapping[MarkKey, Mark]
    terms: Mapping[Contract, Terms]

    def mark(self, day: date, contract: Contract | None) -> Mark:
        """Return the own-date mark for the named contract, with missing fields left empty."""
        return NO_MARK if contract is None else self.marks.get((day, contract), NO_MARK)


@dataclass(frozen=True, slots=True, kw_only=True)
class Inventory:
    """One dated position of signed USD 3k DV01, or flat."""

    side: int = 0
    contract: Contract | None = None


FLAT = Inventory()


def windows(manifest: Json) -> tuple[Window, Window]:
    """Require the registered development/validation recipe before reading bars."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["reb1"]
    if manifest["study"] != "REB-1" or manifest["windows"] != cfg:
        msg = "This runner requires the registered REB-1 extract"
        raise ValueError(msg)
    dev, val = (
        Window(
            name=name, start=date.fromisoformat(cfg[name][0]), end=date.fromisoformat(cfg[name][1])
        )
        for name in ("development", "validation")
    )
    if manifest["span"][0] != str(dev.start) or manifest["span"][1] > cfg["holdout"][0]:
        msg = "Unexpected REB-1 extract bounds"
        raise ValueError(msg)
    return dev, val


def make_calendar(sessions: pd.DataFrame, dev: Window, val: Window) -> Calendar:
    """Use the CME session-date inventory as the schedule, including abbreviated sessions."""
    session_dates = pd.to_datetime(sessions["session_date"]).dt.date
    if session_dates.duplicated().any() or not session_dates.between(dev.start, val.end).all():
        msg = "Duplicate or out-of-window CME session dates"
        raise ValueError(msg)
    weekday = session_dates.map(date.weekday).lt(5)
    observed = set(session_dates[weekday])
    dates = tuple(sorted(observed | {dev.start, OUTAGE}))
    # Validation ends mid-month. Complete its schedule using weekday dates only. There are no
    # scheduled weekday closures in the remainder of March 2023. No price data are used here.
    month_end = pd.Timestamp(val.end) + pd.offsets.MonthEnd(0)
    remaining = pd.bdate_range(pd.Timestamp(val.end) + pd.Timedelta(days=1), month_end).date
    scheduled = pd.Index([*dates, *remaining], name="session_date")
    month = pd.Series(pd.DatetimeIndex(scheduled).to_period("M"), index=scheduled)
    group = month.groupby(month, sort=False)
    from_end = group.cumcount(ascending=False)
    flags = pd.DataFrame(
        {"first": group.cumcount().eq(0), "last": from_end.eq(0), "last_five": from_end.lt(5)},
    ).loc[list(dates)]
    bond_days = weekday & sessions["regular"] & sessions["last_hm_own_date"].ge("13:00")
    eom_dates = pd.Series(sorted(set(session_dates[bond_days]) | {OUTAGE, *remaining}))
    eom_month = pd.to_datetime(eom_dates).dt.to_period("M")
    eom = tuple(
        (g.iloc[-4], g.iloc[-1])
        for _, g in eom_dates.groupby(eom_month, sort=False)
        if len(g) >= 4 and g.iloc[-1] <= val.end
    )
    return Calendar(
        dates=dates,
        flags=flags,
        eom=eom,
        excluded_weekends=tuple(session_dates[~weekday]),
    )


def check_bars(
    bars: pd.DataFrame,
    cal: Calendar,
    expected: int,
    root: str,
) -> pd.DataFrame:
    """Validate UTC minute bars, prices, coverage against the manifest, and contract keys."""
    ts = bars["ts"]
    if len(bars) != expected or not len(bars):
        msg = f"Missing or inconsistent manifest rows for {root}"
        raise ValueError(msg)
    if str(ts.dt.tz) != "UTC" or not ts.is_monotonic_increasing or ts.isna().any():
        msg = f"{root} requires ordered UTC timestamps"
        raise ValueError(msg)
    local = ts.dt.tz_convert(NY)
    days = pd.to_datetime(bars["session_date"]).dt.date
    minute = local.dt.hour * 60 + local.dt.minute
    in_span = days.between(cal.dates[0], cal.dates[-1]) if root == "ES" else days.isin(cal.dates)
    if not (
        in_span.all()
        and days.eq(local.dt.date).all()
        and ts.eq(ts.dt.floor("min")).all()
        and minute.between(420, 959).all()
        and not bars[[*CONTRACT_KEY, "ts"]].isna().any(axis=None)
        and not bars.duplicated([*BAR_KEY, "ts"]).any()
    ):
        msg = f"Out-of-scope or duplicate {root} bar or inconsistent bar keys"
        raise ValueError(msg)
    prices = bars[PRICE_COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices <= 0).any():
        msg = f"Nonpositive or nonfinite outright prices in {root}"
        raise ValueError(msg)
    return bars.assign(session_date=days, minute=minute)


def term_map(definitions: pd.DataFrame, root: str) -> dict[Contract, Terms]:
    """Map dated outright definitions to first notice and the observed tick in points."""
    columns = [*CONTRACT_KEY, "expiration", "min_price_increment"]
    terms = definitions.loc[definitions["root"].eq(root), columns].drop_duplicates()
    terms = terms.dropna(subset=["expiration", "min_price_increment"])
    if terms.duplicated(CONTRACT_KEY).any() or not terms["min_price_increment"].gt(0).all():
        msg = f"Ambiguous dated outright terms for {root}"
        raise ValueError(msg)
    return {
        (int(ident), symbol): Terms(
            notice=(expiry.normalize().replace(day=1) - FND_BUSINESS_DAY).date(),
            tick_points=float(tick),
        )
        for ident, symbol, expiry, tick in terms.itertuples(index=False, name=None)
    }


def role_rows(
    rolls: pd.DataFrame,
    root: str,
    dates: Sequence[date],
) -> pd.DataFrame:
    """Select the extract's causal front/second roles, excluding the original pre-launch TN."""
    keep = rolls["root"].eq(root) & rolls["session_date"].isin(dates)
    if root == "TN":
        keep = keep & rolls["session_date"].ge(TN_LAUNCH)
    rows = rolls.loc[
        keep, ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    ]
    if rows.empty or rows["session_date"].duplicated().any():
        msg = f"Missing or duplicate dated roll rows for {root}"
        raise ValueError(msg)
    return rows


def choose_rates(roles: pd.DataFrame, terms: Mapping[Contract, Terms]) -> dict[date, Contract]:
    """Use the prior-volume front, switching to the second from first notice day."""
    chosen: dict[date, Contract] = {}
    for day, front_id, front_symbol, second_id, second_symbol in roles.itertuples(
        index=False,
        name=None,
    ):
        front = (int(front_id), front_symbol)
        if day < terms[front].notice:
            chosen[day] = front
        elif pd.notna(second_id) and pd.notna(second_symbol):
            second = (int(second_id), second_symbol)
            if day < terms[second].notice:
                chosen[day] = second
    return chosen


def verify_rates_roles(bars: pd.DataFrame, roles: pd.DataFrame) -> None:
    """Check the selected input contracts against the front and second receipts."""
    cols = [*BAR_KEY, "is_front"]
    listed = bars.loc[bars["session_date"].isin(roles["session_date"]), cols].drop_duplicates()
    match = listed.merge(roles, on="session_date", how="left", validate="many_to_one")
    front_ok = match["instrument_id"].eq(match["front_id"]) & match["symbol"].eq(
        match["front_symbol"]
    )
    second_ok = match["instrument_id"].eq(match["second_id"]) & match["symbol"].eq(
        match["second_symbol"]
    )
    if not (front_ok & match["is_front"] | second_ok & ~match["is_front"]).all():
        msg = "Rates bars do not agree with the extract's stated roll roles"
        raise ValueError(msg)


def choose_es(bars: pd.DataFrame) -> dict[date, Contract]:
    """Use the one daily ES contract supplied under Amendment 1."""
    rows = bars[BAR_KEY].drop_duplicates()
    if rows["session_date"].duplicated().any():
        msg = "Extract must contain only the selected ES contract on each date"
        raise ValueError(msg)
    return {
        day: (int(ident), symbol) for day, ident, symbol in rows.itertuples(index=False, name=None)
    }


def last_bar(bars: pd.DataFrame, clock: int, *, use_open: bool) -> pd.DataFrame:
    """Take the specified bar open or the preceding available close for each dated contract."""
    limit = bars["minute"].le(clock)
    bar = bars.loc[limit, [*BAR_KEY, "minute", "open", "close"]]
    bar = bar.drop_duplicates(BAR_KEY, keep="last").set_index(BAR_KEY)
    points = bar["close"].where(bar["minute"].ne(clock), bar["open"]) if use_open else bar["close"]
    return pd.DataFrame({"points": points, "minute": bar["minute"]})


def make_marks(bars: pd.DataFrame) -> dict[MarkKey, Mark]:
    """Reduce UTC bars to fixed NY clocks while keeping both contracts' marks where present."""
    decision = last_bar(bars, LAST_DECISION_BAR, use_open=False)
    before_15 = last_bar(bars, AT_15 - 1, use_open=False)
    marks_15 = last_bar(bars, AT_15, use_open=True)
    marks_am = last_bar(bars, AT_0820, use_open=True)
    joined = marks_15.assign(
        decision=decision["points"],
        before_15=before_15["points"],
        am_points=marks_am["points"],
        am_minute=marks_am["minute"].reindex(marks_15.index, fill_value=-1),
    ).reset_index()
    rows = joined.itertuples(index=False, name=None)
    return {
        (day, (int(ident), symbol)): Mark(
            decision=snapshot,
            before_15=prior,
            at_15=points,
            at_0820=am_points,
            minute_15=int(minute),
            minute_0820=int(am_minute),
        )
        for day, ident, symbol, points, minute, snapshot, prior, am_points, am_minute in rows
    }


def price_growth(start: float, end: float) -> float:
    """Return an unlevered price growth factor, preserving unavailable endpoints."""
    return end / start if math.isfinite(start) and math.isfinite(end) else math.nan


def relative_growth(
    es: Market,
    zn: Market,
    prior: date,
    day: date,
    *,
    snapshot: bool,
) -> float:
    """Return ES gross growth divided by ZN gross growth in each day's same contract."""
    es_contract, zn_contract = es.active.get(day), zn.active.get(day)
    es_now, zn_now = es.mark(day, es_contract), zn.mark(day, zn_contract)
    es_initial, zn_initial = es.mark(prior, es_contract), zn.mark(prior, zn_contract)
    equity = price_growth(es_initial.at_15, es_now.decision if snapshot else es_now.at_15)
    bond = price_growth(zn_initial.at_15, zn_now.decision if snapshot else zn_now.at_15)
    return equity / bond


def feature_inputs(cal: Calendar, es: Market, zn: Market) -> pd.DataFrame:
    """Build UTC 14:59 inputs with today's snapshot and only historical finalized returns."""
    pairs = list(pairwise(cal.dates))
    snapshots = [relative_growth(es, zn, prev, day, snapshot=True) for prev, day in pairs]
    finalized = [relative_growth(es, zn, prev, day, snapshot=False) for prev, day in pairs]
    flags = cal.flags.assign(
        snapshot_growth=[math.nan, *snapshots],
        prev_final_growth=[math.nan, math.nan, *finalized[:-1]],
        reset_calendar=cal.flags["last"].shift(fill_value=False),
    )
    local_times = pd.DatetimeIndex(cal.dates) + pd.Timedelta(minutes=LAST_DECISION_BAR + 1)
    return flags.set_axis(local_times.tz_localize(NY).tz_convert("UTC"))


def drift(equity: Floats, relative: float) -> Floats:
    """Update the equity fraction by the two futures' relative gross growth factor."""
    moved = equity * relative
    return moved / (moved + (1.0 - equity))


def build_signal(inputs: pd.DataFrame) -> pd.DataFrame:
    """Replay 26 threshold books and a calendar book using inputs known by the decision."""
    books = np.full(len(BANDS) + 1, TARGET)
    threshold = np.full(len(inputs), np.nan)
    calendar_gap = np.full(len(inputs), np.nan)
    cols = ["prev_final_growth", "reset_calendar", "snapshot_growth"]
    for row, (prev, reset, current) in enumerate(inputs[cols].itertuples(index=False, name=None)):
        if math.isfinite(prev) and prev > 0:
            books = drift(books, prev)
            books[:-1] = np.where(np.abs(books[:-1] - TARGET) > BANDS, TARGET, books[:-1])
        if reset:
            books[-1] = TARGET
        if math.isfinite(current) and current > 0:
            preview = drift(books, current) - TARGET
            threshold[row] = preview[:-1].mean()
            calendar_gap[row] = preview[-1]
    calendar = pd.Series(calendar_gap, index=inputs.index)
    calendar_piece = pd.Series(0.0, index=inputs.index)
    calendar_sign = pd.Series(np.sign(calendar_gap), index=inputs.index)
    calendar_piece = calendar_piece.mask(inputs["last_five"], -calendar_sign)
    calendar_piece = calendar_piece.mask(inputs["first"], calendar_sign.shift(4))
    threshold_piece = pd.Series(-threshold / THRESHOLD_SCALE, index=inputs.index)
    weight = (threshold_piece + calendar_piece) / 2
    prior_median = weight.abs().expanding(min_periods=1).median().shift()
    return pd.DataFrame(
        {
            "threshold": threshold,
            "calendar": calendar,
            "threshold_piece": threshold_piece,
            "calendar_piece": calendar_piece,
            "weight": weight,
            "prior_abs_weight_median": prior_median,
        },
        index=inputs.index,
    )


def requested(signal: pd.DataFrame, flags: pd.DataFrame, variant: Variant) -> pd.Series:
    """Map the selected weight to a signed target, flat on a missing signal or failed filter."""
    value = signal[variant.signal]
    match variant.day_filter:
        case "strong":
            value = value.where(value.abs().gt(signal["prior_abs_weight_median"]), 0.0)
        case "last_five":
            value = value.where(flags["last_five"], 0.0)
        case "non_month_end":
            value = value.where(~flags["last_five"], 0.0)
    position = -np.sign(value.fillna(0.0).to_numpy(dtype=float)).astype(int)
    return pd.Series(position, index=value.index)


def stress_order_bp(market: Market, contract: Contract, price: float) -> float:
    """One side of the registered stress in yield-equivalent bp at the order's price."""
    tick = market.terms[contract].tick_points
    fee_points = STRESS_FEE_USD / spec(market.root).point_usd
    return (tick + fee_points) * 5_000 / (price * DURATION[market.root])


def planned_inventory(
    market: Market,
    day: date,
    old: Inventory,
    desired: int,
) -> tuple[Inventory, bool]:
    """Execute a target using today's marks and flag roll exits absent from the extract."""
    active = market.active.get(day)
    new_ready = market.mark(day, active).can_fill_15
    old_mark = market.mark(day, old.contract)
    missing_roll_exit = (
        old.contract is not None and old.contract != active and new_ready and old_mark is NO_MARK
    )
    if old.contract is not None and not (old_mark.can_fill_15 or missing_roll_exit):
        return old, False
    if desired == 0:
        return FLAT, missing_roll_exit
    if active is None or not new_ready:
        return old, False
    return Inventory(side=desired, contract=active), missing_roll_exit


def overnight_ledger(
    market: Market,
    days: list[date],
    targets: pd.Series,
    order_bp: float,
) -> pd.DataFrame:
    """Book same-contract overnight returns with one book flat at each window boundary.

    A close belongs to the preceding held interval. A modeled roll close without an old mark is
    unpriced, and that interval is missing. Abbreviated sessions use valuation marks and carry
    inventory when no post-decision fill is observed. Gross and net are yield-equivalent bp.
    """
    n = len(days) - 1
    gross = np.full(n, np.nan)
    desk = np.zeros(n)
    stress = np.zeros(n)
    position = np.zeros(n, dtype=int)
    changes = np.zeros(n, dtype=int)
    orders = np.zeros(n, dtype=int)
    attributed_orders = np.zeros(n, dtype=int)
    carry = np.zeros(n, dtype=bool)
    unpriced_exit = np.zeros(n, dtype=bool)
    held_to_notice = np.zeros(n, dtype=bool)
    wants = targets.reindex(days).to_numpy(dtype=int)
    old = FLAT
    for i, day in enumerate(days):
        desired = 0 if i == n else int(wants[i])
        new, absent_exit = planned_inventory(market, day, old, desired)
        slot = min(i, n - 1)
        if i > 0 and old.contract is not None:
            first, last = market.mark(days[i - 1], old.contract), market.mark(day, old.contract)
            gross[i - 1] = old.side * (price_growth(first.at_15, last.at_15) - 1)
            gross[i - 1] *= 10_000 / DURATION[market.root]
            held_to_notice[i - 1] = day >= market.terms[old.contract].notice
        if new != old:
            changes[slot] += 1
            if old.contract is not None:
                orders[slot] += 1
                attributed_orders[i - 1] += 1
                desk[i - 1] += order_bp
                closing = market.mark(day, old.contract).at_15
                stress[i - 1] += stress_order_bp(market, old.contract, closing)
                unpriced_exit[i - 1] = absent_exit
            if new.contract is not None:
                orders[slot] += 1
                attributed_orders[i] += 1
                desk[i] += order_bp
                stress[i] += stress_order_bp(
                    market, new.contract, market.mark(day, new.contract).at_15
                )
        if i < n:
            position[i] = new.side
            carry[i] = old == new and (
                new.side != desired or (new.side != 0 and new.contract != market.active.get(day))
            )
            if new.side == 0 and math.isfinite(market.mark(day, market.active.get(day)).at_15):
                gross[i] = 0.0
        old = new
    if old != FLAT:
        msg = f"No executable terminal liquidation for {market.root} on {days[-1]}"
        raise ValueError(msg)
    if orders.sum() != attributed_orders.sum() or not np.isfinite(stress[np.isfinite(gross)]).all():
        msg = f"Orders and P&L do not reconcile for {market.root}"
        raise ValueError(msg)
    return pd.DataFrame(
        {
            "target": targets.reindex(days[:-1]),
            "position": position,
            "gross_bp": gross,
            "desk_net_bp": gross - desk,
            "stress_net_bp": gross - stress,
            "changes": changes,
            "orders": orders,
            "attributed_orders": attributed_orders,
            "unfilled_target": carry,
            "unobserved_roll_exit": unpriced_exit,
            "held_to_first_notice": held_to_notice,
        },
        index=days[:-1],
    )


def delayed_trade(
    market: Market,
    day: date,
    side: int,
    order_bp: float,
) -> tuple[int, float, float, float, int, int]:
    """Enter on the following session's 08:20 mark and close at that session's 15:00 mark."""
    contract = market.active.get(day)
    mark = market.mark(day, contract)
    if not side or contract is None or not mark.can_fill_0820:
        zero_or_missing = 0.0 if math.isfinite(mark.at_15) else math.nan
        return 0, zero_or_missing, zero_or_missing, zero_or_missing, 0, 0
    gross = side * (price_growth(mark.at_0820, mark.at_15) - 1) * 10_000 / DURATION[market.root]
    stress = stress_order_bp(market, contract, mark.at_0820)
    stress += stress_order_bp(market, contract, mark.at_15)
    return side, gross, gross - 2 * order_bp, gross - stress, 2, 2


def replay(
    variant: Variant,
    market: Market,
    days: list[date],
    targets: pd.Series,
    order_bp: float,
) -> pd.DataFrame:
    """Adjust the sample for listings and dispatch the registered fill clock."""
    if variant.root == "TN":
        days = [day for day in days if day >= TN_LAUNCH]
    if variant.delayed:
        sides = targets.reindex(days[:-1]).to_numpy(dtype=int)
        rows = [
            delayed_trade(market, day, int(side), order_bp)
            for day, side in zip(days[1:], sides, strict=True)
        ]
        ledger = pd.DataFrame(
            rows,
            index=days[:-1],
            columns=["position", "gross_bp", "desk_net_bp", "stress_net_bp", "changes", "orders"],
        )
        return ledger.assign(
            target=targets.reindex(ledger.index),
            attributed_orders=ledger["orders"],
            unfilled_target=ledger["position"].ne(targets.reindex(ledger.index)),
            unobserved_roll_exit=False,
            held_to_first_notice=False,
        )
    return overnight_ledger(market, days, targets, order_bp)


def nw_lag(n: int) -> int:
    """Return the registered Bartlett lag for n observations."""
    return math.floor(4 * math.pow(n / 100, 2 / 9))


def concentration(values: pd.Series, unit: str) -> Json:
    """Report the most influential date extremes and the exact delete-one HAC t range."""
    sample = values.to_numpy(dtype=float)
    if len(sample) < 2:
        return {}
    best, worst = int(sample.argmax()), int(sample.argmin())
    omissions = np.array([desk_cost.nw_t(np.delete(sample, i)) for i in range(len(sample))])
    finite = omissions[np.isfinite(omissions)]
    return {
        **{
            label: {
                "date": str(values.index[i]),
                f"day_{unit}": float(sample[i]),
                f"mean_without_{unit}": float(np.delete(sample, i).mean()),
            }
            for label, i in (("best", best), ("worst", worst))
        },
        "leave_one_out_nw_t_min": float(finite.min()) if len(finite) else None,
        "leave_one_out_nw_t_max": float(finite.max()) if len(finite) else None,
    }


def daily_stats(series: pd.Series, unit: str, *, extremes: bool) -> Json:
    """Summarize eligible daily P&L in the named units, including observed flat zeros."""
    values = series.dropna()
    sample = values.to_numpy(dtype=float)
    n = len(sample)
    if not n:
        return {"n": 0}
    mean = float(sample.mean())
    sd = float(sample.std(ddof=1)) if n > 1 else math.nan
    daily_sharpe = mean / sd if sd > 0 else math.nan
    result: Json = {
        "n": n,
        f"mean_{unit}": mean,
        f"sd_{unit}": sd,
        "nw_lag": nw_lag(n),
        "nw_t": desk_cost.nw_t(sample),
        "daily_sharpe": daily_sharpe,
        "sharpe_annual": daily_sharpe * math.sqrt(SESSIONS_PER_YEAR),
        "hit_rate": float((sample > 0).mean()),
    }
    if unit == "bp":
        result["mean_usd"] = mean * ORDER_DV01_USD
    if unit == "pbps":
        result["annualized_mean_pct"] = mean * SESSIONS_PER_YEAR / 100
        result["annualized_vol_pct"] = sd * math.sqrt(SESSIONS_PER_YEAR) / 100
    if extremes:
        result["concentration"] = concentration(values, unit)
    return result


def date_list(dates: pd.Index) -> list[str]:
    """Serialize calendar-date keys without emitting prices."""
    return [str(day) for day in dates]


def yearly(frame: pd.DataFrame) -> Iterator[tuple[str, pd.DataFrame]]:
    """Split a daily frame by decision/interval-start year without flattening at year-end."""
    years = pd.DatetimeIndex(frame.index).year
    return ((str(year), sample) for year, sample in frame.groupby(years, sort=True))


def ledger_stats(ledger: pd.DataFrame, *, extremes: bool = True) -> Json:
    """Summarize the three P&L streams and activity on one common priced daily sample."""
    cols = {"gross": "gross_bp", "desk_net": "desk_net_bp", "stress": "stress_net_bp"}
    valid = ledger["gross_bp"].notna()
    n = int(valid.sum())
    return {
        **{name: daily_stats(ledger[col], "bp", extremes=extremes) for name, col in cols.items()},
        "scheduled_intervals": len(ledger),
        "position_days_priced": int((ledger["position"].ne(0) & valid).sum()),
        "flat_days_priced": int((ledger["position"].eq(0) & valid).sum()),
        "position_changes": int(ledger["changes"].sum()),
        "orders": int(ledger["orders"].sum()),
        "trades_per_year": float(ledger["changes"].sum()) * SESSIONS_PER_YEAR / len(ledger),
        "priced_intervals": n,
        "unpriced_intervals": date_list(ledger.index[~valid]),
        "orders_attributed_to_unpriced_intervals": int(
            ledger.loc[~valid, "attributed_orders"].sum()
        ),
        "target_unfilled_or_carried_dates": date_list(ledger.index[ledger["unfilled_target"]]),
        "unobserved_roll_exit_intervals": date_list(ledger.index[ledger["unobserved_roll_exit"]]),
        "held_to_first_notice_intervals": date_list(ledger.index[ledger["held_to_first_notice"]]),
    }


def strategy_summary(ledger: pd.DataFrame) -> Json:
    """Report full-window concentration and year-by-year gross, desk net, and stress."""
    return {
        **ledger_stats(ledger),
        "by_year": {year: ledger_stats(sample, extremes=False) for year, sample in yearly(ledger)},
    }


def forward_price_return(market: Market, day: date, next_day: date) -> float:
    """Return decimal price change in the dated contract selected at the first mark."""
    contract = market.active.get(day)
    return price_growth(market.mark(day, contract).at_15, market.mark(next_day, contract).at_15) - 1


def replication(es: Market, zn: Market, days: list[date], weights: pd.Series) -> Json:
    """Score H2 gross in price bps, with the equity and Treasury contributions identified."""
    rows = []
    ordered = weights.reindex(days[:-1]).to_numpy(dtype=float)
    for (day, next_day), weight in zip(pairwise(days), ordered, strict=True):
        equity = forward_price_return(es, day, next_day)
        bond = forward_price_return(zn, day, next_day)
        if pd.isna(weight) or weight == 0:
            rows.append((0.0, 0.0))
        else:
            paired = math.isfinite(equity) and math.isfinite(bond)
            rows.append(
                (10_000 * weight * equity, -10_000 * weight * bond)
                if paired
                else (math.nan, math.nan)
            )
    legs = pd.DataFrame(rows, index=days[:-1], columns=["equity_leg", "bond_leg"])
    gross = legs["equity_leg"] + legs["bond_leg"]
    return {
        "gross": daily_stats(gross, "pbps", extremes=True),
        "legs_on_same_sample": {
            name: daily_stats(legs[name], "pbps", extremes=True) for name in legs.columns
        },
        "unpriced_active_pairs": date_list(gross.index[gross.isna()]),
        "by_year": {
            year: daily_stats(gross.loc[chunk.index], "pbps", extremes=False)
            for year, chunk in yearly(legs)
        },
    }


def eom_contract(roles: pd.DataFrame, zn: Market, entry: date, end: date) -> Contract | None:
    """Apply the amended EOM-1 rule, picking second if the front reaches first notice by exit."""
    row = cast("pd.Series", roles.loc[entry])
    front = (int(cast("float", row["front_id"])), str(row["front_symbol"]))
    if end < zn.terms[front].notice:
        return front
    if pd.isna(row["second_id"]):
        return None
    second = (int(cast("float", row["second_id"])), str(row["second_symbol"]))
    return second if end < zn.terms[second].notice else None


def eom_overlap(
    cal: Calendar,
    zn: Market,
    roles: pd.DataFrame,
    days: list[date],
    h1: pd.DataFrame,
) -> Json:
    """Reconstruct amended EOM-1 daily marked P&L on the REB-1 dates and compute overlap."""
    roles = roles.set_index("session_date")
    eom = pd.DataFrame(0.0, index=h1.index, columns=["gross_bp", "net_bp"])
    overlap = pd.Series(False, index=h1.index)
    missing, month_net_pbps = [], []
    for entry, end in cal.eom:
        if not days[0] <= entry < end <= days[-1]:
            continue
        span = [day for day in days if entry <= day <= end]
        overlap.loc[span[:-1]] = True
        contract = eom_contract(roles, zn, entry, end) if entry in roles.index else None
        marks = np.array([zn.mark(day, contract).before_15 for day in span])
        if contract is None or not np.isfinite(marks).all():
            eom.loc[span[:-1], :] = np.nan
            missing.append(str(end))
            continue
        gross = np.diff(marks) * 10_000 / (marks[0] * DURATION[zn.root])
        net = gross.copy()
        half_stress = stress_order_bp(zn, contract, marks[0])
        net[0] -= half_stress
        net[-1] -= half_stress
        month_net_pbps.append(float(net.sum() * DURATION[zn.root]))
        eom.loc[span[:-1], :] = np.column_stack((gross, net))
    return {
        "h1_without_eom_1_intervals": strategy_summary(h1.loc[~overlap]),
        "eom_1_reconstructed_months": len(month_net_pbps),
        "eom_1_reconstructed_mean_net_pbps_per_month": float(np.mean(month_net_pbps)),
        "eom_1_months_missing_daily_marks": missing,
        "scheduled_eom_1_overlap_intervals": int(overlap.sum()),
        "h1_long_overlap_days": int(h1.loc[overlap, "position"].eq(1).sum()),
        "h1_short_overlap_days": int(h1.loc[overlap, "position"].eq(-1).sum()),
        "h1_flat_overlap_days": int(h1.loc[overlap, "position"].eq(0).sum()),
        "h1_mean_gross_bp_on_overlap": float(h1.loc[overlap, "gross_bp"].mean()),
        "h1_mean_desk_net_bp_on_overlap": float(h1.loc[overlap, "desk_net_bp"].mean()),
        "pearson_gross": float(h1["gross_bp"].corr(eom["gross_bp"])),
        "pearson_h1_desk_net_eom_1_registered_net": float(h1["desk_net_bp"].corr(eom["net_bp"])),
        "pearson_n_paired_days": int((h1["gross_bp"].notna() & eom["gross_bp"].notna()).sum()),
    }


def data_audit(market: Market, days: tuple[date, ...]) -> Json:
    """Count price coverage, clock fallbacks, and unavailable matched-contract endpoints."""
    selected = [market.mark(day, market.active.get(day)) for day in days]
    switches = [
        (prev, day)
        for prev, day in pairwise(days)
        if market.active.get(prev)
        and market.active.get(day)
        and market.active[prev] != market.active[day]
    ]
    return {
        "daily_selections": len(market.active),
        "15h_exact_opens": sum(m.minute_15 == AT_15 for m in selected),
        "15h_fallback_1459_close": sum(m.minute_15 == AT_15 - 1 for m in selected),
        "15h_stale_valuation_only": sum(0 <= m.minute_15 < AT_15 - 1 for m in selected),
        "missing_selected_15h_mark_dates": [
            str(day)
            for day, m in zip(days, selected, strict=True)
            if m.minute_15 < 0 and (market.root != "TN" or day >= TN_LAUNCH)
        ],
        "switches_with_adjacent_selections": len(switches),
        "switches_missing_new_contract_prior_mark": [
            str(day)
            for prev, day in switches
            if not math.isfinite(market.mark(prev, market.active[day]).at_15)
        ],
        "switches_missing_old_contract_exit_mark": [
            str(day)
            for prev, day in switches
            if not math.isfinite(market.mark(day, market.active[prev]).at_15)
        ],
    }


def corrupt_after(bars: pd.DataFrame, cutoff: pd.Timestamp, multiplier: float) -> pd.DataFrame:
    """Change every post-cut OHLC price while preserving timestamps and contract receipts."""
    corrupt = bars.copy(deep=False)
    tail = bars["ts"].gt(cutoff)
    corrupt.loc[tail, PRICE_COLUMNS] = bars.loc[tail, PRICE_COLUMNS] * multiplier
    return corrupt


def check_causality(
    cal: Calendar,
    es_bars: pd.DataFrame,
    zn_bars: pd.DataFrame,
    es: Market,
    zn: Market,
) -> Json:
    """Perturb all later OHLC prices at several cuts and check past signals and positions."""
    inputs = feature_inputs(cal, es, zn)
    assert_causal(build_signal, inputs, cut_points=12)
    reference = build_signal(inputs)
    utc_flags = cal.flags.set_axis(inputs.index)
    ref_targets = requested(reference, utc_flags, H1).set_axis(cal.flags.index)
    # Price perturbations must leave filled directions unchanged as well as signal targets.
    # A zero dummy cost suffices because the fill path does not depend on costs.
    ref_positions = overnight_ledger(zn, list(cal.dates), ref_targets, 0.0)["position"]
    checks = {}
    for day in (
        date(2010, 6, 9),
        date(2014, 10, 2),
        date(2018, 12, 31),
        date(2020, 3, 25),
        date(2023, 3, 17),
    ):
        decision = inputs.index[cal.dates.index(day)]
        cutoff = decision - pd.Timedelta(minutes=1)
        es_perturbed = Market(
            root="ES",
            active=es.active,
            marks=make_marks(corrupt_after(es_bars, cutoff, 2.3)),
            terms=es.terms,
        )
        zn_perturbed = Market(
            root="ZN",
            active=zn.active,
            marks=make_marks(corrupt_after(zn_bars, cutoff, 0.41)),
            terms=zn.terms,
        )
        price_fields = len(PRICE_COLUMNS) * (
            int(es_bars["ts"].gt(cutoff).sum()) + int(zn_bars["ts"].gt(cutoff).sum())
        )
        check = build_signal(feature_inputs(cal, es_perturbed, zn_perturbed))
        pd.testing.assert_frame_equal(
            reference.loc[:decision], check.loc[:decision], check_exact=True
        )
        for variant in (H1, *SECONDARY):
            base = requested(reference, utc_flags, variant).loc[:decision]
            actual = requested(check, utc_flags, variant).loc[:decision]
            pd.testing.assert_series_equal(base, actual, check_exact=True)
        targets = requested(check, utc_flags, H1).set_axis(cal.flags.index)
        actual_positions = overnight_ledger(zn_perturbed, list(cal.dates), targets, 0.0)["position"]
        pd.testing.assert_series_equal(
            ref_positions.loc[:day],
            actual_positions.loc[:day],
            check_exact=True,
        )
        checks[str(day)] = {
            "last_allowed_bar_start_utc": cutoff.isoformat(),
            "ohlc_fields_changed": price_fields,
        }
    return {"daily_cut_count": 12, "raw_minute_cutpoints": checks, "passed": True}


def desk_orders(path: Path) -> dict[str, float]:
    """Evaluate one order at the approved DV01 and keep the model out of all outputs."""
    try:
        models = desk_cost.load(path)
        return {root: models[root].order_cost_bp(desk_cost.DECISION_K) for root in ROOTS}
    except KeyError, ValueError:
        msg = "The extract's desk table cannot price the decision order for all registered roots"
        raise ValueError(msg) from None


def test_clock_fixture() -> None:
    """Check exact open/close boundaries, stale price fallback and absence of a roll splice."""
    day, next_day = date(2022, 7, 1), date(2022, 7, 5)
    frame = pd.DataFrame(
        {
            "session_date": [day, day, day, day, next_day],
            "instrument_id": [1, 1, 1, 1, 2],
            "symbol": ["ZNU2"] * 4 + ["ZNZ2"],
            "minute": [898, 899, 900, 901, 778],
            "open": [99.0, 101.0, 106.0, 199.0, 111.0],
            "close": [100.0, 102.0, 107.0, 201.0, 112.0],
        },
    )
    market = Market(
        root="ZN",
        active={day: (1, "ZNU2"), next_day: (2, "ZNZ2")},
        marks=make_marks(frame),
        terms={},
    )
    mark = market.mark(day, (1, "ZNU2"))
    assert (mark.decision, mark.before_15, mark.at_15) == (100, 102, 106)
    assert mark.can_fill_15
    stale = market.mark(next_day, (2, "ZNZ2"))
    assert stale.at_15 == 112
    assert not stale.can_fill_15
    assert math.isnan(forward_price_return(market, day, next_day))


def test_ledger_fixture() -> None:
    """Check opens, a flip, a same-sign roll, and the flat endpoint against a hand ledger."""
    days = [date(2022, 6, n) for n in (1, 2, 3, 6, 7)]
    a, b = (1, "ZNU2"), (2, "ZNZ2")
    pairs = [
        (days[0], a, 100),
        (days[1], a, 102),
        (days[2], a, 101),
        (days[2], b, 120),
        (days[3], b, 118),
        (days[4], b, 117),
    ]
    market = Market(
        root="ZN",
        active=dict(zip(days, [a, a, b, b, b], strict=True)),
        marks={(day, contract): Mark(at_15=px, minute_15=AT_15) for day, contract, px in pairs},
        terms={
            contract: Terms(notice=date(2022, 8, 31), tick_points=1 / 64) for contract in (a, b)
        },
    )
    ledger = overnight_ledger(market, days, pd.Series([1, -1, -1, -1, 0], index=days), 0.2)
    expected = np.array([2 / 100, 1 / 102, 2 / 120, 1 / 118]) * 10_000 / 6.3
    np.testing.assert_allclose(ledger["gross_bp"], expected, atol=1e-12)
    np.testing.assert_allclose(ledger["desk_net_bp"], expected - [0.4, 0.4, 0.2, 0.2], atol=1e-12)
    assert ledger["orders"].tolist() == [1, 2, 2, 1]
    assert ledger["changes"].tolist() == [1, 1, 1, 1]
    assert int(ledger["attributed_orders"].sum()) == 6


def test_signal_fixture() -> None:
    """Check the pre-rebalance drift, band resets, and first-day reversal sign."""
    inputs = pd.DataFrame(
        {
            "snapshot_growth": [1.1, 1.0, 1.0, 1.0, 1.0],
            "prev_final_growth": [math.nan, 1.01, 1.0, 1.0, 1.0],
            "reset_calendar": [False, False, False, False, True],
            "first": [False, False, False, False, True],
            "last_five": [True, True, True, True, False],
        },
        index=pd.bdate_range("2023-02-23 19:59", periods=5, tz="UTC"),
    )
    feature = build_signal(inputs)
    gap = 0.606 / 1.006 - 0.60
    np.testing.assert_allclose(feature["threshold"].iloc[1], gap * 23 / 26, atol=1e-14)
    np.testing.assert_allclose(feature["calendar"].iloc[[1, 4]], [gap, 0.0], atol=1e-14)
    assert requested(feature, inputs, H1).to_numpy(dtype=int)[0] == 1
    assert feature["calendar_piece"].to_numpy(dtype=float)[-1] == 1


def load_input_bars(
    cal: Calendar,
    counts: Json,
    directory: Path,
) -> tuple[dict[str, Market], pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load only the registered roots and the extract's published roll and instrument receipts."""
    rolls = pd.read_parquet(directory / "rolls.parquet")
    rolls = rolls.assign(session_date=pd.to_datetime(rolls["session_date"]).dt.date)
    definitions = pd.read_parquet(
        directory / "instruments.parquet",
        columns=["root", "instrument_id", "raw_symbol", "expiration", "min_price_increment"],
        filters=[
            ("root", "in", list(ROOTS)),
            ("instrument_class", "==", "F"),
            ("first_seen", "<", pd.Timestamp(cal.dates[-1]) + pd.Timedelta(days=1)),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    es_bars = check_bars(reb1.xbars_1m("ES"), cal, counts["xbars_1m/ES"], "ES")
    zn_bars = check_bars(reb1.bars_1m("ZN"), cal, counts["bars_1m/ZN"], "ZN")
    markets = {
        "ES": Market(root="ES", active=choose_es(es_bars), marks=make_marks(es_bars), terms={})
    }
    for root in ROOTS:
        bars = (
            zn_bars
            if root == "ZN"
            else check_bars(reb1.bars_1m(root), cal, counts[f"bars_1m/{root}"], root)
        )
        roles = role_rows(rolls, root, cal.dates)
        terms = term_map(definitions, root)
        verify_rates_roles(bars, roles)
        markets[root] = Market(
            root=root, active=choose_rates(roles, terms), marks=make_marks(bars), terms=terms
        )
    return markets, es_bars, zn_bars, role_rows(rolls, "ZN", cal.dates)


def development_family(
    markets: Mapping[str, Market],
    orders: Mapping[str, float],
    cal: Calendar,
    dev: Window,
    *,
    features: pd.DataFrame,
    primary_dev: pd.DataFrame,
) -> tuple[Json, Json]:
    """Evaluate the ten secondary cells, then Holm and DSR on the declared families."""
    qa = runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))
    adjust = cast("Callable[[Sequence[float], str], list[float]]", qa["adjust_pvalues"])
    deflate = cast("Callable[[Floats, int, float], Json]", qa["dsr"])
    tests = {
        variant.name: replay(
            variant,
            markets[variant.root],
            dev.dates(cal),
            requested(features, cal.flags, variant),
            orders[variant.root],
        )
        for variant in SECONDARY
    }
    cells = {name: strategy_summary(ledger) for name, ledger in tests.items()}
    raw = [float(norm.sf(cell["desk_net"]["nw_t"])) for cell in cells.values()]
    adjusted = adjust([p if math.isfinite(p) else 1.0 for p in raw], "holm")
    for variant, p, holm in zip(SECONDARY, raw, adjusted, strict=True):
        cells[variant.name].update(
            root=variant.root,
            signal=variant.signal,
            day_filter=variant.day_filter,
            entry_ny="08:20 next session" if variant.delayed else "15:00 decision session",
            p_one_sided=p,
            p_holm_one_sided=holm,
        )
    primary = primary_dev["desk_net_bp"].dropna().to_numpy(dtype=float)
    streams = {
        "H1": primary,
        **{
            name: ledger["desk_net_bp"].dropna().to_numpy(dtype=float)
            for name, ledger in tests.items()
        },
    }
    sharpes = {name: float(series.mean() / series.std(ddof=1)) for name, series in streams.items()}
    dispersion = float(np.std(list(sharpes.values()), ddof=1))
    best = max(sharpes, key=lambda name: sharpes[name])
    dsr = {
        "n_trials": len(streams),
        "top_development_desk_net_sharpe_trial": best,
        "H1": deflate(primary, len(streams), dispersion),
        "top": deflate(streams[best], len(streams), dispersion),
    }
    return cells, dsr


def kill_criteria(h1: Json) -> tuple[str, Json]:
    """Apply REB-1 section 7 to H1 at the decision order size."""
    dev, val = h1["development"], h1["validation"]
    dev_pass = dev["desk_net"]["mean_bp"] > 0 and dev["desk_net"]["nw_t"] >= 2.0
    val_pass = val["desk_net"]["mean_bp"] > 0
    gates = {
        "1_development": {
            "status": "pass" if dev_pass else "triggered",
            "mean_bp": dev["desk_net"]["mean_bp"],
            "nw_t": dev["desk_net"]["nw_t"],
        },
        "2_validation": {
            "status": "pass" if val_pass else "triggered",
            "mean_bp": val["desk_net"]["mean_bp"],
        },
        "3_stress": {
            "status": "reported_nonpositive"
            if dev["stress"]["mean_bp"] <= 0
            else "reported_positive",
            "mean_bp": dev["stress"]["mean_bp"],
            "decides": False,
        },
        "4_holdout": {"status": "not_run", "eligible": bool(dev_pass and val_pass)},
    }
    return ("eligible_for_owner_holdout" if dev_pass and val_pass else "reject"), gates


def run_study() -> Json:
    """Check the fixtures and evaluate only the authorized REB-1 windows and rules."""
    test_clock_fixture()
    test_ledger_fixture()
    test_signal_fixture()
    manifest = reb1.manifest()
    dev, val = windows(manifest)
    sessions = reb1.sessions()
    if len(sessions) != manifest["counts"]["sessions"]:
        msg = "Session count does not agree with the manifest"
        raise ValueError(msg)
    cal = make_calendar(sessions, dev, val)
    directory = reb1.study_dir()
    orders = desk_orders(directory / "desk_cost.toml")
    markets, es_bars, zn_bars, zn_roles = load_input_bars(cal, manifest["counts"], directory)
    es, zn = markets["ES"], markets["ZN"]
    causal = check_causality(cal, es_bars, zn_bars, es, zn)
    features = build_signal(feature_inputs(cal, es, zn)).set_axis(cal.flags.index)
    targets = requested(features, cal.flags, H1)
    splits = (dev, val)
    ledgers = {w.name: replay(H1, zn, w.dates(cal), targets, orders["ZN"]) for w in splits}
    h1 = {name: strategy_summary(ledger) for name, ledger in ledgers.items()}
    secondaries, dsr = development_family(
        markets,
        orders,
        cal,
        dev,
        features=features,
        primary_dev=ledgers[dev.name],
    )
    verdict, gates = kill_criteria(h1)
    return {
        "signal": "REB-1",
        "verdict": verdict,
        "dv01_k": desk_cost.DECISION_K,
        "windows": {w.name: [str(w.start), str(w.end)] for w in splits},
        "h1": h1,
        "secondary_development_holm_family": secondaries,
        "deflated_sharpe_development": dsr,
        "reported_not_counted": {
            "stress": {name: result["stress"] for name, result in h1.items()},
            "eom_1_overlap": {
                w.name: eom_overlap(cal, zn, zn_roles, w.dates(cal), ledgers[w.name])
                for w in splits
            },
        },
        "h2_gross_replication": {
            w.name: replication(es, zn, w.dates(cal), features["weight"]) for w in splits
        },
        "kill_criteria": gates,
        "n_variants_evaluated": 1 + len(SECONDARY),
        "n_secondary_evaluated": len(SECONDARY),
        "n_exploratory_variants_evaluated": 0,
        "n_specifications_scored_including_h2": 2 + len(SECONDARY),
        "causality": causal,
        "data_audit": {
            "bar_counts": manifest["counts"],
            "calendar_weekend_rows_excluded": [str(day) for day in cal.excluded_weekends],
            "dates_with_es_but_not_in_rates_schedule": sorted(
                map(str, es.active.keys() - set(cal.dates))
            ),
            "scheduled_session_data_gap": str(OUTAGE),
            "markets": {name: data_audit(market, cal.dates) for name, market in markets.items()},
            "h1_missing_weight_dates": date_list(features.index[features["weight"].isna()]),
        },
    }


def finite_json(value: object) -> object:
    """Replace undefined numerical statistics with JSON null before writing."""
    match value:
        case dict():
            return {k: finite_json(v) for k, v in value.items()}
        case list():
            return [finite_json(v) for v in value]
        case float() if not math.isfinite(value):
            return None
        case _:
            return value


if __name__ == "__main__":
    output = finite_json(run_study())
    (OUT / "results.json").write_text(json.dumps(output, allow_nan=False, indent=2) + "\n")
