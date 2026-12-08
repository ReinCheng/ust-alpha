"""Cash RV sizing, order costs, fills and daily settlement P&L."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Final, cast

import numpy as np
import pandas as pd

from ustalpha.cashrv.curve import (
    HEDGE_ROOTS,
    NOMINAL_TYPES,
    FloatArray,
    cash_bucket,
    cash_risk,
    remaining_years,
    survey_calendar,
)
from ustalpha.cashrv.financing import Financing, financing_fractions
from ustalpha.cashrv.marks import CTD_YEARS
from ustalpha.cashrv.windows import check_dates, ny_clock, settle_days
from ustalpha.data import cash
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import quote_relative_duration

DV01_USD: Final = desk_cost.DECISION_K * 1_000
SPRING_2020: Final = (date(2020, 3, 1), date(2020, 4, 30))
PNL_COLUMNS: Final = (
    "cash_bp",
    "hedge_bp",
    "gross_bp",
    "order_bp",
    "roll_bp",
    "cost_bp",
    "net_bp",
    "stress_net_bp",
    "soma_bp",
    "net_usd",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """A hedge identifier and its positive fraction of the main USD DV01."""

    name: str
    share: float
    cost_name: str = ""
    dv01_bp: float | None = None


class SizeOutsideFitError(ValueError):
    """A desk order size is outside the fitted range."""


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderCosts:
    """Calculate size-dependent costs without disclosing the model."""

    models: Mapping[str, desk_cost.DeskCost] = field(repr=False)

    def per_order_bp(self, name: str, share: float = 1.0) -> float:
        """Return the leg's per-order desk cost in its own yield bp."""
        model = self.models[name]
        size = share * desk_cost.DECISION_K
        if not model.dv01_min_k <= size <= model.dv01_max_k:
            msg = f"{name} hedge order outside the desk-v1 fitted size range"
            raise SizeOutsideFitError(msg)
        return model.order_cost_bp(size)


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Historical execution marks and financing on the bounded survey calendar."""

    sample: str
    sessions: tuple[date, ...]
    full_sessions: tuple[date, ...]
    settlement: pd.Series
    cash_marks: Mapping[str, pd.DataFrame]
    futures_marks: Mapping[str, pd.DataFrame]
    financing: Financing
    costs: OrderCosts


def _cash_marks(prices: pd.DataFrame, settles: pd.Series) -> dict[str, pd.DataFrame]:
    nominal = prices.loc[
        prices["type_raw"].isin(NOMINAL_TYPES) & np.isfinite(prices["coupon_pct"])
    ].assign(date=lambda f: pd.DatetimeIndex(f["date"]).date)
    settle = pd.Series(settles.reindex(nominal["date"]).to_numpy(), index=nominal.index)
    tradeable = settle.lt(nominal["maturity"]).to_numpy()
    data, settle = nominal.loc[tradeable], settle.loc[tradeable]
    maturity, coupon, px = data["maturity"], data["coupon_pct"], data["eod_px"]
    eod = cash_risk(px, coupon, maturity, settle)
    buy = cash.yield_from_price(data["buy_px"], coupon, maturity, settle)
    sell = cash.yield_from_price(data["sell_px"], coupon, maturity, settle)
    use = pd.DatetimeIndex(data["buy_sell_available_at"]) <= ny_clock(
        pd.DatetimeIndex(data["date"]).date, 15, 30
    )
    half_spread_bp = np.where(use, np.maximum(0.0, 100 * (sell - buy)), np.nan)
    gap_bp = 100 * (eod["yield_pct"].to_numpy(dtype=float) - buy)
    good = eod["dirty_px"].notna() & use & (np.abs(gap_bp) <= 10 + 1e-9)
    term = remaining_years(maturity, data["date"])
    marked = (
        data[["date", "cusip", "maturity", "coupon_pct", "eod_px"]]
        .join(eod)
        .assign(
            maturity_years=term,
            cash_bucket=cash_bucket(term),
            checked=good,
            gap_bp=gap_bp,
            half_spread_bp=half_spread_bp,
        )
    )
    if marked.duplicated(["date", "cusip"]).any():
        msg = "Cash marks must have unique date and CUSIP keys"
        raise ValueError(msg)
    return {
        str(cusip): block.drop(columns="cusip").set_index("date").sort_index()
        for cusip, block in marked.groupby("cusip", sort=False)
    }


def prepare_market(
    prices: pd.DataFrame,
    futures: Mapping[str, pd.DataFrame],
    rates: pd.DataFrame,
    costs: OrderCosts,
    holidays: Collection[date],
    *,
    early: Collection[date],
    sample: str,
) -> Market:
    """Prepare clean and dirty cash marks per 100, yield risk, and T+1 funding intervals."""
    sessions = survey_calendar(prices, sample=sample)
    for source in futures.values():
        check_dates(pd.DatetimeIndex(source.index).date, sample)
    settles = settle_days(sessions, holidays)
    settlement = pd.Series(settles, index=pd.Index(sessions))
    return Market(
        sample=sample,
        sessions=sessions,
        full_sessions=tuple(day for day in sessions if day not in early),
        settlement=settlement,
        cash_marks=_cash_marks(prices, settlement),
        futures_marks=futures,
        financing=financing_fractions(rates, sessions, list(settles.date)),
        costs=costs,
    )


def bracket_weights(target: float, low: float, high: float) -> tuple[float, float] | None:
    """Find positive DV01 shares that match total DV01 and DV01-weighted modified duration."""
    if not low < target < high:
        return None
    upper = (target - low) / (high - low)
    return 1 - upper, upper


@dataclass(frozen=True, slots=True, kw_only=True)
class FairHedge:
    """Cash hedge candidates frozen on the 13:00 survey."""

    nearest: str
    shorter: str = ""
    longer: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class FutureEndpoint:
    """A hedge root and its quote-relative duration in years, frozen at decision time."""

    name: str
    duration: float


@dataclass(frozen=True, slots=True, kw_only=True)
class BasisHedge:
    """Decision-time dated future, conversion factor and CTD DV01 in price bp per yield bp."""

    symbol: str
    conversion_factor: float
    dv01_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """A decision-time instruction with an unpriced main bond and scheduled exit."""

    cusip: str
    entry_day: date
    due: date
    root: str
    style: str
    side: int = 1
    fair: FairHedge | None = None
    futures_bracket: tuple[FutureEndpoint, FutureEndpoint] | None = None
    basis_hedge: BasisHedge | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """A priced main position and fixed hedge weights through its actual exit."""

    entry: Entry
    exit: date
    cash_legs: tuple[Leg, ...] = ()
    futures: tuple[Leg, ...] = ()
    fallback: str = ""
    forced: bool = False


class UnpricedTradeError(ValueError):
    """An order has no valid mark at entry, or no in-window exit."""


class UnresolvedExitError(UnpricedTradeError):
    """A filled position has no registered exit inside the authorized sample."""


def _futures_on(market: Market, root: str, day: date) -> pd.Series:
    marks = market.futures_marks.get(root)
    if marks is None or day not in marks.index:
        msg = f"Missing futures entry mark for {root}"
        raise UnpricedTradeError(msg)
    return cast("pd.Series", marks.loc[day])


def _future_duration(mark: pd.Series) -> float:
    px = mark["next_px"] if mark["roll_out"] else mark["mark_px"]
    return float(quote_relative_duration(px, mark["dv01_bp"]))


def _futures_hedge(
    market: Market,
    entry: Entry,
    mark: pd.Series,
) -> tuple[tuple[Leg, ...], str]:
    root = entry.root
    single = (Leg(name=root, share=1.0),)
    current = _futures_on(market, root, entry.entry_day)
    if entry.style == "future_single":
        return single, ""
    step = 1 if mark["maturity_years"] >= CTD_YEARS[root] else -1
    index = HEDGE_ROOTS.index(root) + step
    if not 0 <= index < len(HEDGE_ROOTS):
        return single, "futures curve end"
    near = HEDGE_ROOTS[index]
    try:
        neighbor = _futures_on(market, near, entry.entry_day)
    except UnpricedTradeError:
        return single, "missing neighbour futures mark"
    endpoints = [(root, _future_duration(current)), (near, _future_duration(neighbor))]
    return _try_bracket(
        float(mark["mod_duration"]),
        endpoints,
        [name for name, _ in endpoints],
        market.costs,
        single,
    )


def _ctd_hedge(market: Market, entry: Entry, mark: pd.Series) -> tuple[tuple[Leg, ...], str]:
    single = (Leg(name=entry.root, share=1.0),)
    _futures_on(market, entry.root, entry.entry_day)
    if entry.futures_bracket is None:
        return single, "no survey bracket"
    names = [point.name for point in entry.futures_bracket]
    try:
        for name in names:
            _futures_on(market, name, entry.entry_day)
    except UnpricedTradeError:
        return single, "missing neighbour futures mark"
    return _try_bracket(
        float(mark["mod_duration"]),
        [(point.name, point.duration) for point in entry.futures_bracket],
        names,
        market.costs,
        single,
    )


def _cf_hedge(market: Market, entry: Entry, mark: pd.Series) -> tuple[Leg, ...]:
    ctd = entry.basis_hedge
    if ctd is None:
        msg = "Missing decision-time conversion factor hedge"
        raise UnpricedTradeError(msg)
    if entry.root not in market.costs.models:
        msg = "No desk-v1 cost for the dated future"
        raise UnpricedTradeError(msg)
    # Convert CF times cash face to a futures DV01 share. The lead-leg
    # normalization gets reset at a delayed fill, while CF stays fixed.
    share = ctd.conversion_factor * ctd.dv01_bp / (100 * float(mark["dv01_usd_per_100"]))
    try:
        market.costs.per_order_bp(entry.root, share)
    except SizeOutsideFitError as exc:
        raise UnpricedTradeError(str(exc)) from exc
    return (Leg(name=ctd.symbol, share=share, cost_name=entry.root, dv01_bp=ctd.dv01_bp),)


def _try_bracket(
    target: float,
    endpoints: Sequence[tuple[str, float]],
    cost_names: Sequence[str],
    costs: OrderCosts,
    single: tuple[Leg, ...],
) -> tuple[tuple[Leg, ...], str]:
    order = sorted(zip(endpoints, cost_names, strict=True), key=lambda pair: pair[0][1])
    weights = bracket_weights(target, order[0][0][1], order[1][0][1])
    if weights is None:
        return single, "duration outside bracket"
    try:
        for (_, name), share in zip(order, weights, strict=True):
            costs.per_order_bp(name, share)
    except SizeOutsideFitError:
        return single, "hedge order outside fitted range"
    legs = tuple(
        Leg(name=endpoint[0], share=share)
        for (endpoint, _), share in zip(order, weights, strict=True)
    )
    return legs, ""


def _cash_on(market: Market, cusip: str, day: date) -> pd.Series:
    marks = market.cash_marks.get(cusip)
    if marks is None or day not in marks.index:
        msg = "Missing cash entry mark"
        raise UnpricedTradeError(msg)
    row = marks.loc[day]
    if not row["checked"]:
        msg = "Cash entry spike, missing EOD or BUY comparator"
        raise UnpricedTradeError(msg)
    return cast("pd.Series", row)


def _cash_hedge(
    market: Market,
    entry: Entry,
    mark: pd.Series,
) -> tuple[tuple[Leg, ...], str]:
    fair = entry.fair
    if fair is None:
        msg = "Missing eligible fair cash hedge"
        raise UnpricedTradeError(msg)
    single = (Leg(name=fair.nearest, share=1.0),)
    if entry.style == "cash_single":
        return single, ""
    if not fair.shorter or not fair.longer:
        return _cash_fallback(entry, single, "no fair bracket within three years")
    names = (fair.shorter, fair.longer)
    rows = tuple(_cash_on(market, name, entry.entry_day) for name in names)
    legs, fallback = _try_bracket(
        float(mark["mod_duration"]),
        [(name, float(row["mod_duration"])) for name, row in zip(names, rows, strict=True)],
        [f"UST{row['cash_bucket']}YR" for row in rows],
        market.costs,
        single,
    )
    return _cash_fallback(entry, legs, fallback)


def _cash_fallback(entry: Entry, legs: tuple[Leg, ...], reason: str) -> tuple[tuple[Leg, ...], str]:
    if reason and entry.style == "cash_bracket_strict":
        raise UnpricedTradeError(reason)
    return legs, reason


def _exit_marks(
    market: Market,
    start: date,
    names: Sequence[str],
    future_roots: Sequence[str],
) -> tuple[date, bool]:
    index = pd.Index(market.full_sessions)
    for root in future_roots:
        index = index.intersection(market.futures_marks[root].index, sort=False)
    first = int(index.searchsorted(start))
    days = index[first:]
    if days.empty:
        msg = "No full session for cash exit inside the window"
        raise UnresolvedExitError(msg)
    complete = np.ones(len(days), dtype=bool)
    sound = np.ones(len(days), dtype=bool)
    for name in names:
        marks = market.cash_marks[name]
        clean = marks["eod_px"].reindex(days)
        complete &= (clean.gt(0) & np.isfinite(clean)).to_numpy(dtype=bool)
        sound &= marks["checked"].reindex(days, fill_value=False).to_numpy(dtype=bool)
    found = np.flatnonzero(complete)
    if len(found):
        i = int(found[0])
        for j in range(i, min(i + 4, len(days))):
            if sound[j]:
                return days[j], False
        forced = found[found >= i + 3]
        if len(forced):
            return days[forced[0]], True
    msg = "No registered cash exit inside the window"
    raise UnresolvedExitError(msg)


def prepare_trade(market: Market, entry: Entry, *, shifted_from: Trade | None = None) -> Trade:
    """Price an already selected order and resolve its in-window joint cash exit."""
    check_dates((entry.entry_day, entry.due), market.sample)
    if (
        entry.entry_day >= entry.due
        or entry.entry_day not in market.full_sessions
        or entry.side not in (-1, 1)
    ):
        msg = "Entry must be a full session before its due date with a signed cash side"
        raise UnpricedTradeError(msg)
    main = _cash_on(market, entry.cusip, entry.entry_day)
    futures: tuple[Leg, ...] = ()
    cash_legs: tuple[Leg, ...] = ()
    fallback = ""
    if entry.style == "future_cf":
        futures = _cf_hedge(market, entry, main)
    elif shifted_from is not None:
        futures, cash_legs = shifted_from.futures, shifted_from.cash_legs
    elif entry.style == "future_ctd":
        futures, fallback = _ctd_hedge(market, entry, main)
    elif entry.style in ("future_bracket", "future_single"):
        futures, fallback = _futures_hedge(market, entry, main)
    elif entry.style in ("cash_bracket", "cash_single", "cash_bracket_strict"):
        cash_legs, fallback = _cash_hedge(market, entry, main)
    elif entry.style != "unhedged":
        msg = f"Unknown cash RV hedge style {entry.style}"
        raise ValueError(msg)
    for leg in cash_legs:
        _cash_on(market, leg.name, entry.entry_day)
    for leg in futures:
        _futures_on(market, leg.name, entry.entry_day)
    exit_day, forced = _exit_marks(
        market,
        entry.due,
        [entry.cusip, *(leg.name for leg in cash_legs)],
        [leg.name for leg in futures],
    )
    return Trade(
        entry=entry,
        exit=exit_day,
        cash_legs=cash_legs,
        futures=futures,
        fallback=fallback,
        forced=forced,
    )


def trade_sessions(market: Market, trade: Trade) -> pd.Index:
    """Return survey sessions from entry to the actual exit, inclusive."""
    return market.settlement.loc[trade.entry.entry_day : trade.exit].index


def _futures_during(marks: pd.DataFrame, days: pd.Index) -> pd.DataFrame:
    during = marks.loc[days[0] : days[-1]]
    if during.empty or during.index[0] != days[0] or during.index[-1] != days[-1]:
        msg = "Missing futures endpoint at a full cash session"
        raise UnpricedTradeError(msg)
    if not np.isfinite(during[["mark_px", "prev_px"]].to_numpy(dtype=float)[1:]).all():
        msg = "A required same-contract futures mark is missing"
        raise UnpricedTradeError(msg)
    return during


def futures_path(
    marks: pd.DataFrame, days: pd.Index, *, dv01_bp: float | None = None
) -> FloatArray:
    """Return long yield-bp P&L at fixed entry DV01 from same-contract futures moves."""
    during = _futures_during(marks, days)
    dv01 = _entry_dv01(during, dv01_bp)
    move = 100 * (during["mark_px"] - during["prev_px"]).to_numpy(dtype=float)[1:] / dv01
    daily = np.zeros(len(days))
    np.add.at(daily, days.searchsorted(during.index[1:]), move)
    return daily


def _entry_dv01(during: pd.DataFrame, dv01_bp: float | None) -> float:
    dv01 = float(during["dv01_bp"].iloc[0]) if dv01_bp is None else dv01_bp
    if not np.isfinite(dv01) or dv01 <= 0:
        msg = "Missing futures entry DV01"
        raise UnpricedTradeError(msg)
    return dv01


@dataclass(frozen=True, slots=True, kw_only=True)
class Charges:
    """Order, roll and stressed costs in bp per unit of the main USD DV01."""

    order: FloatArray
    roll: FloatArray
    stressed: FloatArray
    survey: FloatArray | None = None


def _multiplier(day: date) -> int:
    return 2 if SPRING_2020[0] <= day <= SPRING_2020[1] else 1


def trade_costs(market: Market, trade: Trade, days: pd.Index) -> Charges:
    """Cost each cash, futures and roll order before calculating any returns."""
    orders, roll, stress, survey = (np.zeros(len(days)) for _ in range(4))
    for leg in (Leg(name=trade.entry.cusip, share=1.0), *trade.cash_legs):
        a, b = (market.cash_marks[leg.name].loc[day] for day in (days[0], days[-1]))
        for i, row in ((0, a), (-1, b)):
            cost = market.costs.per_order_bp(f"UST{row['cash_bucket']}YR", leg.share)
            half_spread = float(row["half_spread_bp"])
            orders[i] += leg.share * cost
            survey[i] += leg.share * half_spread
            stress[i] += leg.share * float(np.maximum(_multiplier(days[i]) * cost, half_spread))
    for leg in trade.futures:
        source = market.futures_marks[leg.name]
        during = _futures_during(source, days)
        _entry_dv01(during, leg.dv01_bp)
        cost = leg.share * market.costs.per_order_bp(leg.cost_name or leg.name, leg.share)
        orders[[0, -1]] += cost
        stress[[0, -1]] += [cost * _multiplier(day) for day in (days[0], days[-1])]
        switches = during.iloc[1:-1].loc[during["roll_out"].iloc[1:-1]].index
        np.add.at(roll, days.searchsorted(switches), 2 * cost)
        np.add.at(
            stress, days.searchsorted(switches), [2 * cost * _multiplier(day) for day in switches]
        )
    return Charges(
        order=orders, roll=roll, stressed=stress, survey=None if trade.futures else survey
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Carry:
    """GC funding stress in bp annualized and published SOMA ACT/360 fractions."""

    add_sofr_bp: float = 0.0
    soma: pd.DataFrame | None = None


GC: Final = Carry()


def _cash_path(
    market: Market,
    name: str,
    days: pd.Index,
    side: int,
    carry: Carry,
) -> tuple[FloatArray, FloatArray]:
    marks = market.cash_marks[name].reindex(days)
    settle = market.settlement.reindex(days).to_numpy(dtype="datetime64[D]")
    first = marks.iloc[0]
    maturity = np.full(len(days), first["maturity"], dtype="datetime64[D]")
    prev, following, remaining = cash.coupon_period(settle, maturity)
    coupon = float(first["coupon_pct"]) / 2
    accrued = coupon * ((settle - prev) / (following - prev))
    accepted = marks["checked"].eq(True).to_numpy(dtype=bool, copy=True)
    accepted[-1] = True  # Includes the registered forced exit.
    clean = marks["eod_px"].where(accepted).ffill().to_numpy(dtype=float)
    total = clean + accrued + coupon * (remaining[0] - remaining)
    funding = market.financing.fractions.reindex(days).fillna({"sofr_per_bp_fraction": 0.0})
    gc = funding["gc_fraction"].to_numpy(dtype=float, copy=True)
    if side > 0 and carry.add_sofr_bp:
        gc += carry.add_sofr_bp * funding["sofr_per_bp_fraction"].to_numpy(dtype=float)
    gc[0] = 0
    dv01, dirty = float(first["dv01_usd_per_100"]), float(first["dirty_px"])
    if not np.isfinite(gc).all() or not np.isfinite(dv01) or dv01 <= 0:
        msg = "Missing funding or valid cash entry DV01"
        raise UnpricedTradeError(msg)
    fees = np.zeros(len(days))
    if side < 0 and carry.soma is not None and name in carry.soma:
        fee = carry.soma[name].reindex(days).fillna(0).to_numpy(dtype=float, copy=True)
        fee[0] = 0
        fees = dirty * fee / dv01
    pnl = side * (np.r_[0.0, np.diff(total)] - dirty * gc) / dv01
    return pnl - fees, fees


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """Daily main and hedge yield-bp P&L, paid costs, and short fee coverage."""

    trade: Trade
    daily: pd.DataFrame
    cash_bucket: int
    charged_shorts: int


def execute(
    market: Market,
    trade: Trade,
    charges: Charges,
    carry: Carry = GC,
) -> Fill:
    """Book daily long/short cash carry and futures variation after the cost prepass."""
    days = trade_sessions(market, trade)
    main = trade.entry
    cash_bp, soma_bp = _cash_path(market, main.cusip, days, main.side, carry)
    charged = int((soma_bp > 0).any())
    hedge_bp = np.zeros(len(days))
    for leg in trade.cash_legs:
        bp, fee = _cash_path(market, leg.name, days, -main.side, carry)
        hedge_bp += leg.share * bp
        soma_bp += leg.share * fee
        charged += int((fee > 0).any())
    for leg in trade.futures:
        hedge_bp -= (
            main.side
            * leg.share
            * futures_path(market.futures_marks[leg.name], days, dv01_bp=leg.dv01_bp)
        )
    gross = cash_bp + hedge_bp
    costs = charges.order + charges.roll
    net = gross - costs
    daily = pd.DataFrame(
        {
            "cash_bp": cash_bp,
            "hedge_bp": hedge_bp,
            "gross_bp": gross,
            "order_bp": charges.order,
            "roll_bp": charges.roll,
            "cost_bp": costs,
            "net_bp": net,
            "stress_net_bp": gross - charges.stressed,
            "soma_bp": soma_bp,
            "net_usd": net * DV01_USD,
        },
        index=days,
    )
    buckets = market.cash_marks[main.cusip]["cash_bucket"]
    return Fill(
        trade=trade,
        daily=daily,
        cash_bucket=int(buckets.reindex([main.entry_day]).iloc[0]),
        charged_shorts=charged,
    )
