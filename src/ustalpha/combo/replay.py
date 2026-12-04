"""Timestamped fills, calendar sizing, and daily P&L for a gross-DV01 cap book."""

import math
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import pandas as pd

from ustalpha.eval.desk_cost import DECISION_K, DeskCost

CAP_DV01_USD = DECISION_K * 1000.0
MIN_OFI_DV01_USD = 1000.0
RECONCILIATION_BP = 1e-9
type FillAction = Literal["open", "close"]
type LegKind = Literal["open", "close", "mark"]


@dataclass(frozen=True, slots=True, kw_only=True)
class CalendarHold:
    """A published session interval, inclusive at both ends, with optional revision times."""

    trade_id: str
    entry_day: date
    exit_day: date
    announced_at: pd.Timestamp | None = None
    cancelled_at: pd.Timestamp | None = None

    def visible(self, as_of: pd.Timestamp) -> bool:
        """Whether the order was on the public calendar at the UTC decision time."""
        return (self.announced_at is None or self.announced_at <= as_of) and (
            self.cancelled_at is None or as_of < self.cancelled_at
        )


def planned_size_usd(
    hold: CalendarHold,
    schedule: Sequence[CalendarHold],
    as_of: pd.Timestamp,
    *,
    cap_dv01_usd: float = CAP_DV01_USD,
    target_dv01_usd: float = math.inf,
) -> float:
    """Cap the target at the USD DV01 share implied by peak concurrency at UTC entry."""
    if not hold.visible(as_of):
        msg = f"{hold.trade_id} was not on the calendar at entry"
        raise ValueError(msg)
    overlaps = [
        other
        for other in schedule
        if other.visible(as_of)
        and other.entry_day <= hold.exit_day
        and hold.entry_day <= other.exit_day
    ]
    if hold not in overlaps:
        msg = f"{hold.trade_id} is absent from the sizing schedule"
        raise ValueError(msg)
    starts = {hold.entry_day, *(other.entry_day for other in overlaps)}
    concurrent = max(
        sum(other.entry_day <= day <= other.exit_day for other in overlaps)
        for day in starts
        if hold.entry_day <= day <= hold.exit_day
    )
    return min(target_dv01_usd, cap_dv01_usd / concurrent)


def calendar_reserve_usd(
    day: date,
    schedule: Sequence[CalendarHold],
    as_of: pd.Timestamp,
    *,
    cap_dv01_usd: float,
    targets_dv01_usd: Mapping[str, float],
) -> float:
    """Reserve peak scheduled USD DV01 through each published hold covering this session.

    The UTC decision clock limits which holds and revisions are visible. Reserve the peak
    concurrent allocation over those holds' full intervals, including their entry and exit
    sessions, as the calendar sleeves commit their budget through the hold.
    """
    visible = [hold for hold in schedule if hold.visible(as_of)]
    current = [hold for hold in visible if hold.entry_day <= day <= hold.exit_day]
    if not current:
        return 0.0
    first = min(hold.entry_day for hold in current)
    last = max(hold.exit_day for hold in current)
    allocations = [
        (
            hold,
            planned_size_usd(
                hold,
                visible,
                as_of,
                cap_dv01_usd=cap_dv01_usd,
                target_dv01_usd=targets_dv01_usd[hold.trade_id],
            ),
        )
        for hold in visible
        if hold.entry_day <= last and hold.exit_day >= first
    ]
    starts = {first, *(hold.entry_day for hold, _ in allocations if hold.entry_day >= first)}
    return max(
        math.fsum(size for hold, size in allocations if hold.entry_day <= start <= hold.exit_day)
        for start in starts
    )


def ofi_size_usd(*, cap_dv01_usd: float, reserved_dv01_usd: float, target_dv01_usd: float) -> float:
    """Return OFI order USD DV01 from room available at entry, or zero below the minimum."""
    size = min(target_dv01_usd, cap_dv01_usd - reserved_dv01_usd)
    return size if size >= MIN_OFI_DV01_USD else 0.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Price:
    """Price in contract points and its UTC availability time."""

    points: float
    available_at: pd.Timestamp
    source: Literal["bar_open", "bar_close"] = "bar_close"


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """One opening or closing fill, in USD DV01 and dated-contract price points."""

    trade_id: str
    rule_id: str
    root: str
    contract: str
    day: date
    decision_ts: pd.Timestamp
    fill_ts: pd.Timestamp
    action: FillAction
    signed_dv01_usd: float
    price: Price
    duration_years: float

    def gross_usd(self, exit_points: float) -> float:
        """Price change from this leg's entry, using the sleeve's frozen duration proxy."""
        return (
            1e4
            * (exit_points - self.price.points)
            / self.price.points
            / self.duration_years
            * self.signed_dv01_usd
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionMark:
    """Same-contract observations for this UTC cutoff, with absent prices left missing."""

    day: date
    ts: pd.Timestamp
    prices: Mapping[str, Price]


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkLeg:
    """One daily P&L increment in USD, earned by a trade attributable to its entry day."""

    day: date
    ts: pd.Timestamp
    trade_id: str
    rule_id: str
    contract: str
    kind: LegKind
    price: Price
    gross_usd: float
    cost_usd: float
    carried: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class TradePnl:
    """Completed trade, including any rolls, with whole-trade USD P&L earned by its entry cohort."""

    trade_id: str
    rule_id: str
    entry_day: date
    exit_day: date
    gross_usd: float
    cost_usd: float
    error_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """An executed contract position change and gross USD DV01 immediately afterwards."""

    ts: pd.Timestamp
    contract: str
    signed_dv01_usd: float
    cost_usd: float
    gross_dv01_usd: float


@dataclass(frozen=True, slots=True, kw_only=True)
class ReplayResult:
    """Marked increments, exit-booked trades, and post-order risk in USD."""

    legs: tuple[MarkLeg, ...]
    trades: tuple[TradePnl, ...]
    orders: tuple[Order, ...]
    peak_sleeve_gross_dv01_usd: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Gross strategy P&L and positive desk cost in USD."""

    gross_usd: float
    cost_usd: float

    @property
    def net_usd(self) -> float:
        """Gross less cost, in USD."""
        return self.gross_usd - self.cost_usd


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowPnl:
    """Marked and exit-booked totals in USD for trades attributed to one entry window."""

    n_trades: int
    marked: Pnl
    exit_booked: Pnl


def reconcile_windows(
    result: ReplayResult, entry_windows: Mapping[date, str]
) -> dict[str, WindowPnl]:
    """Sum all P&L legs into the trade's entry window, keeping the original daily mark dates."""
    trades: dict[str, list[TradePnl]] = defaultdict(list)
    legs: dict[str, list[MarkLeg]] = defaultdict(list)
    entries = {trade.trade_id: entry_windows.get(trade.entry_day) for trade in result.trades}
    for trade in result.trades:
        if (sample := entries[trade.trade_id]) is not None:
            trades[sample].append(trade)
    for leg in result.legs:
        if (sample := entries[leg.trade_id]) is not None:
            legs[sample].append(leg)
    totals = {}
    for sample, exits in trades.items():
        marked = Pnl(
            gross_usd=math.fsum(leg.gross_usd for leg in legs[sample]),
            cost_usd=math.fsum(leg.cost_usd for leg in legs[sample]),
        )
        exit_booked = Pnl(
            gross_usd=math.fsum(trade.gross_usd for trade in exits),
            cost_usd=math.fsum(trade.cost_usd for trade in exits),
        )
        error = max(
            abs(marked.gross_usd - exit_booked.gross_usd),
            abs(marked.cost_usd - exit_booked.cost_usd),
            abs(marked.net_usd - exit_booked.net_usd),
        )
        if error > RECONCILIATION_BP * CAP_DV01_USD:
            msg = f"{sample}: marked and exit-booked totals differ by {error:g} USD"
            raise AssertionError(msg)
        totals[sample] = WindowPnl(n_trades=len(exits), marked=marked, exit_booked=exit_booked)
    return totals


def order_cost_usd(
    cost: DeskCost,
    signed_dv01_usd: float,
    *,
    cost_mult: float = 1.0,
    extrapolate: bool = False,
) -> float:
    """Charge desk cost in USD at execution size, with an optional stress multiplier."""
    size = abs(signed_dv01_usd)
    if not extrapolate and size / 1000.0 > cost.dv01_max_k:
        msg = "order exceeds the fitted desk cost range"
        raise ValueError(msg)
    return size * cost.order_cost_bp(size / 1000.0, extrapolate=True) * cost_mult if size else 0.0


def _check_fill(fill: Fill) -> None:
    for ts in (fill.decision_ts, fill.fill_ts, fill.price.available_at):
        if pd.isna(ts) or ts.utcoffset() != timedelta(0):
            msg = f"{fill.trade_id}: fill, decision and price clocks must be UTC"
            raise ValueError(msg)
    if max(fill.decision_ts, fill.price.available_at) > fill.fill_ts:
        msg = f"{fill.trade_id}: decision or price was unavailable at the fill"
        raise ValueError(msg)
    values = (fill.price.points, fill.duration_years, abs(fill.signed_dv01_usd))
    if any(not math.isfinite(value) or value <= 0 for value in values):
        msg = f"{fill.trade_id}: invalid price, duration or fill size"
        raise ValueError(msg)


def _assert_cap(gross: float, cap: float, ts: pd.Timestamp, layer: str) -> None:
    if gross > cap:
        msg = f"{layer} gross DV01 {gross:g} USD exceeds {cap:g} USD at {ts.isoformat()}"
        raise AssertionError(msg)


def _price_orders(
    fills: Sequence[Fill],
    costs: Mapping[str, DeskCost],
    net_roots: frozenset[str],
    *,
    cost_mult: float,
    extrapolate: bool,
) -> tuple[list[float], list[tuple[Fill, float, float]]]:
    """Return attributed fill costs and one physical order per simultaneous netted contract."""
    allocated = [0.0] * len(fills)
    orders = []
    net_groups: dict[str, list[int]] = defaultdict(list)
    for i, fill in enumerate(fills):
        if fill.root in net_roots:
            net_groups[fill.contract].append(i)
        else:
            cost = order_cost_usd(
                costs[fill.root], fill.signed_dv01_usd, cost_mult=cost_mult, extrapolate=extrapolate
            )
            allocated[i] = cost
            orders.append((fill, fill.signed_dv01_usd, cost))
    for indices in net_groups.values():
        first = fills[indices[0]]
        if any(fills[i].price.points != first.price.points for i in indices):
            msg = f"{first.contract}: simultaneous netted fills use different prices"
            raise ValueError(msg)
        change = math.fsum(fills[i].signed_dv01_usd for i in indices)
        if not change:
            continue
        cost = order_cost_usd(
            costs[first.root], change, cost_mult=cost_mult, extrapolate=extrapolate
        )
        same_side = [i for i in indices if fills[i].signed_dv01_usd * change > 0]
        total = math.fsum(abs(fills[i].signed_dv01_usd) for i in same_side)
        for i in same_side:
            allocated[i] = cost * abs(fills[i].signed_dv01_usd) / total
        orders.append((first, change, cost))
    return allocated, orders


class _Ledger:
    def __init__(self, cap_dv01_usd: float) -> None:
        self.cap = cap_dv01_usd
        self.inventory: dict[str, float] = {}
        self.open: dict[str, Fill] = {}
        self.first_entry: dict[str, Fill] = {}
        self.last_price: dict[str, Price] = {}
        self.exits: dict[str, list[tuple[Fill, float]]] = defaultdict(list)
        self.legs: list[MarkLeg] = []
        self.orders: list[Order] = []
        self.peak_sleeve = 0.0

    def change_position(self, fill: Fill, cost: float, day: date) -> None:
        trade_id = fill.trade_id
        gross = 0.0
        if fill.action == "open":
            first = self.first_entry.setdefault(trade_id, fill)
            if trade_id in self.open or (fill.rule_id, fill.signed_dv01_usd) != (
                first.rule_id,
                first.signed_dv01_usd,
            ):
                msg = f"{trade_id}: overlapping leg or changed size or sleeve on a roll"
                raise ValueError(msg)
            self.open[trade_id] = fill
            self.last_price[trade_id] = fill.price
        else:
            entry = self.open.pop(trade_id, None)
            if entry is None or (fill.rule_id, fill.contract, fill.signed_dv01_usd) != (
                entry.rule_id,
                entry.contract,
                -entry.signed_dv01_usd,
            ):
                msg = f"{trade_id}: close does not match its open contract and size"
                raise ValueError(msg)
            gross = entry.gross_usd(fill.price.points) - entry.gross_usd(
                self.last_price.pop(trade_id).points
            )
            self.exits[trade_id].append((fill, entry.gross_usd(fill.price.points)))
        exposure = math.fsum(abs(entry.signed_dv01_usd) for entry in self.open.values())
        _assert_cap(exposure, self.cap, fill.fill_ts, "Sleeve")
        self.peak_sleeve = max(self.peak_sleeve, exposure)
        self.legs.append(
            MarkLeg(
                day=day,
                ts=fill.fill_ts,
                trade_id=trade_id,
                rule_id=fill.rule_id,
                contract=fill.contract,
                kind=fill.action,
                price=fill.price,
                gross_usd=gross,
                cost_usd=cost,
            )
        )

    def execute(self, order: tuple[Fill, float, float]) -> None:
        fill, change, cost = order
        position = self.inventory.get(fill.contract, 0.0) + change
        if position:
            self.inventory[fill.contract] = position
        else:
            self.inventory.pop(fill.contract, None)
        gross = math.fsum(abs(value) for value in self.inventory.values())
        _assert_cap(gross, self.cap, fill.fill_ts, "Contract")
        self.orders.append(
            Order(
                ts=fill.fill_ts,
                contract=fill.contract,
                signed_dv01_usd=change,
                cost_usd=cost,
                gross_dv01_usd=gross,
            )
        )

    def mark(self, mark: SessionMark) -> None:
        for trade_id, entry in self.open.items():
            prior = self.last_price[trade_id]
            observed = mark.prices.get(entry.contract)
            if observed is not None and (
                observed.available_at != mark.ts
                or not math.isfinite(observed.points)
                or observed.points <= 0
            ):
                msg = f"{entry.contract}: invalid or off-clock mark at {mark.ts.isoformat()}"
                raise ValueError(msg)
            price = observed if observed is not None else prior
            self.last_price[trade_id] = price
            self.legs.append(
                MarkLeg(
                    day=mark.day,
                    ts=mark.ts,
                    trade_id=trade_id,
                    rule_id=entry.rule_id,
                    contract=entry.contract,
                    kind="mark",
                    price=price,
                    gross_usd=entry.gross_usd(price.points) - entry.gross_usd(prior.points),
                    cost_usd=0.0,
                    carried=observed is None,
                )
            )

    def finish(self) -> ReplayResult:
        if self.open or any(self.inventory.values()):
            msg = "replay ended with open positions"
            raise ValueError(msg)
        incurred = math.fsum(order.cost_usd for order in self.orders)
        allocated = math.fsum(leg.cost_usd for leg in self.legs)
        if abs(incurred - allocated) > RECONCILIATION_BP * CAP_DV01_USD:
            msg = "attributed fill costs do not match physical order costs"
            raise AssertionError(msg)
        marked: dict[str, list[MarkLeg]] = defaultdict(list)
        for leg in self.legs:
            marked[leg.trade_id].append(leg)
        trades = []
        for trade_id, entry in self.first_entry.items():
            exits = self.exits[trade_id]
            gross = math.fsum(pnl for _, pnl in exits)
            increments = marked[trade_id]
            error = abs(gross - math.fsum(leg.gross_usd for leg in increments))
            error_bp = error / abs(entry.signed_dv01_usd)
            if error_bp > RECONCILIATION_BP:
                msg = f"{trade_id}: marked P&L differs from its exit by {error_bp:g} bp"
                raise AssertionError(msg)
            trades.append(
                TradePnl(
                    trade_id=trade_id,
                    rule_id=entry.rule_id,
                    entry_day=entry.day,
                    exit_day=exits[-1][0].day,
                    gross_usd=gross,
                    cost_usd=math.fsum(leg.cost_usd for leg in increments),
                    error_bp=error_bp,
                )
            )
        return ReplayResult(
            legs=tuple(self.legs),
            trades=tuple(trades),
            orders=tuple(self.orders),
            peak_sleeve_gross_dv01_usd=self.peak_sleeve,
        )


def replay(
    fills: Sequence[Fill],
    marks: Sequence[SessionMark],
    costs: Mapping[str, DeskCost],
    *,
    cap_dv01_usd: float = CAP_DV01_USD,
    net_roots: frozenset[str] = frozenset(),
    cost_mult: float = 1.0,
    extrapolate: bool = False,
) -> ReplayResult:
    """Replay UTC fills and cutoffs, checking sleeve and physical contract gross USD DV01.

    Same-time closes precede opens and fills at the cutoff precede that mark. After-cutoff
    increments fall on the next cutoff. Selected roots net orders only at identical UTC times
    in the same dated contract. Rolls are an explicit close/open pair with the same trade ID.
    Stress scales the USD cost of each executed order. Extrapolation must be enabled explicitly.
    """
    if any(not math.isfinite(value) or value <= 0 for value in (cap_dv01_usd, cost_mult)):
        msg = "the gross DV01 cap and cost multiplier must be finite and positive"
        raise ValueError(msg)
    cutoffs = [mark.ts for mark in marks]
    if (
        not cutoffs
        or cutoffs != sorted(set(cutoffs))
        or any(pd.isna(ts) or ts.utcoffset() != timedelta(0) for ts in cutoffs)
    ):
        msg = "session marks need unique, increasing UTC cutoffs"
        raise ValueError(msg)
    ledger = _Ledger(cap_dv01_usd)
    by_ts: dict[pd.Timestamp, list[Fill]] = defaultdict(list)
    for fill in fills:
        _check_fill(fill)
        by_ts[fill.fill_ts].append(fill)
    if by_ts and max(by_ts) > cutoffs[-1]:
        msg = "a fill occurred after the last session mark"
        raise ValueError(msg)
    for ts in sorted(by_ts.keys() | set(cutoffs)):
        mark = marks[bisect_left(cutoffs, ts)]
        batch = sorted(by_ts.get(ts, ()), key=lambda f: (f.action == "open", f.rule_id, f.trade_id))
        allocated, orders = _price_orders(
            batch, costs, net_roots, cost_mult=cost_mult, extrapolate=extrapolate
        )
        for fill, cost in zip(batch, allocated, strict=True):
            ledger.change_position(fill, cost, mark.day)

        # Reduce exposure before adding it when several netted orders share one timestamp.
        def adds_risk(order: tuple[Fill, float, float]) -> bool:
            fill, change, _ = order
            prior = ledger.inventory.get(fill.contract, 0.0)
            return abs(prior + change) > abs(prior)

        ordered = sorted(orders, key=adds_risk) if net_roots else orders
        for order in ordered:
            ledger.execute(order)
        if ts == mark.ts:
            ledger.mark(mark)
    return ledger.finish()
