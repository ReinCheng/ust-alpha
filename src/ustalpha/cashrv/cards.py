"""Registered 18b and 18c selection, accountancy and decision gates."""

from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import fsum, isclose, isfinite, sqrt
from statistics import NormalDist
from typing import Final, cast

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike

from ustalpha.cashrv.curve import HEDGE_ROOTS
from ustalpha.cashrv.pnl import (
    GC,
    PNL_COLUMNS,
    SPRING_2020,
    Carry,
    Charges,
    Entry,
    FairHedge,
    Fill,
    Market,
    SizeOutsideFitError,
    Trade,
    UnpricedTradeError,
    UnresolvedExitError,
    execute,
    prepare_trade,
    trade_costs,
    trade_sessions,
)
from ustalpha.screen.verdict import long_run_sd

PLACEBO_SEED: Final = 20261208


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Registered rule or a named sensitivity, with a survey-session hold."""

    candidate_id: str
    style: str = "future_bracket"
    hold: int = 10
    threshold: float = 2.0
    mirror: bool = False
    second_rank: bool = False
    exclude_spring: bool = False
    capped: bool = False


B18B: Final = (
    Variant(candidate_id="CRES-1/H1b/long10"),
    Variant(candidate_id="CRES-1/S2b/long5", hold=5),
    Variant(candidate_id="CRES-1/S3b/no2020spring", exclude_spring=True),
)
B18C: Final = (
    Variant(candidate_id="CRES-1/H1c/cashhedge10", style="cash_bracket"),
    Variant(candidate_id="CRES-1/S1c/single10", style="cash_single"),
    Variant(candidate_id="CRES-1/S2c/cashhedge5", style="cash_bracket", hold=5),
)


def _fair_hedge(rows: pd.DataFrame, main: pd.Series, held_long: set[str]) -> FairHedge | None:
    fair = rows.loc[rows["s"].abs().lt(1) & ~rows["cusip"].isin(held_long | {str(main["cusip"])})]
    if fair.empty:
        return None
    delta = fair["maturity_years"] - float(main["maturity_years"])
    closest = fair.assign(delta=delta, distance=delta.abs()).sort_values(["distance", "cusip"])
    pair = closest.loc[closest["distance"].le(3)]
    low = pair.loc[pair["delta"].lt(0), "cusip"]
    high = pair.loc[pair["delta"].gt(0), "cusip"]
    return FairHedge(
        nearest=str(closest["cusip"].iloc[0]),
        shorter="" if low.empty else str(low.iloc[0]),
        longer="" if high.empty else str(high.iloc[0]),
    )


def entry_instructions(
    rows: pd.DataFrame,
    day: date,
    due: date,
    variant: Variant,
    open_trades: Sequence[Trade] = (),
    *,
    rng: np.random.Generator | None = None,
) -> tuple[Entry, ...]:
    """Rank eligible names at 13:00, or draw eligible longs for a seeded placebo."""
    held = {trade.entry.cusip for trade in open_trades}
    held.update(leg.name for trade in open_trades for leg in trade.cash_legs)
    long_inventory = {trade.entry.cusip for trade in open_trades if trade.entry.side == 1}
    open_counts = Counter(trade.entry.root for trade in open_trades)
    available = rows.loc[~rows["cusip"].isin(held)]
    intent: list[tuple[str, int, pd.Series]] = []
    for root in HEDGE_ROOTS:
        if variant.capped and open_counts[root] >= 6:
            continue
        bucket = available.loc[available["root"].eq(root)]
        if rng is not None:
            if not bucket.empty:
                random_long = bucket.sort_values("cusip").iloc[int(rng.integers(len(bucket)))]
                intent.append((root, 1, random_long))
            continue
        for side in (1, -1) if variant.mirror else (1,):
            tail = bucket.loc[(side * bucket["s"]).ge(variant.threshold)].sort_values(
                ["s", "cusip"], ascending=[side < 0, True]
            )
            rank = int(variant.second_rank)
            if len(tail) > rank:
                intent.append((root, side, tail.iloc[rank]))
    long_inventory.update(str(row["cusip"]) for _, side, row in intent if side == 1)
    return tuple(
        Entry(
            cusip=str(row["cusip"]),
            entry_day=day,
            due=due,
            root=root,
            style=variant.style,
            side=side,
            fair=_fair_hedge(rows, row, long_inventory)
            if variant.style.startswith("cash_")
            else None,
        )
        for root, side, row in intent
    )


def _due_date(market: Market, session_pos: int, hold: int) -> date | None:
    if session_pos + hold >= len(market.sessions):
        return None
    due = market.sessions[session_pos + hold]
    i = bisect_left(market.full_sessions, due)
    return market.full_sessions[i] if i < len(market.full_sessions) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class PricedTrade:
    """Filled order slate and precomputed order charges, before returns."""

    trade: Trade
    charges: Charges


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """Priced orders and auditable failed or skipped entry counts."""

    orders: tuple[PricedTrade, ...]
    skipped: Mapping[str, int]


def _price_one(market: Market, trade: Trade) -> PricedTrade:
    return PricedTrade(
        trade=trade, charges=trade_costs(market, trade, trade_sessions(market, trade))
    )


def plan_entries(market: Market, entries: Iterable[Entry]) -> Plan:
    """Price an explicit order stream such as C0 controls, keeping their overlap."""
    orders: list[PricedTrade] = []
    skipped: Counter[str] = Counter()
    for entry in entries:
        try:
            orders.append(_price_one(market, prepare_trade(market, entry)))
        except UnresolvedExitError:
            raise
        except UnpricedTradeError as exc:
            skipped[str(exc)] += 1
    return Plan(orders=tuple(orders), skipped=dict(skipped))


def plan_variant(
    market: Market,
    panel: pd.DataFrame,
    variant: Variant,
    *,
    rng: np.random.Generator | None = None,
) -> Plan:
    """Process 13:00 instructions and mark fills at the close in survey-date order."""
    grouped = panel.groupby("date", sort=False)
    by_day = dict(iter(grouped))
    full = frozenset(market.full_sessions)
    orders: list[PricedTrade] = []
    live: list[Trade] = []
    skipped: Counter[str] = Counter()
    for position, day in enumerate(market.sessions):
        live = [trade for trade in live if trade.exit >= day]
        rows = by_day.get(day)
        if rows is None or day not in full:
            continue
        if variant.exclude_spring and SPRING_2020[0] <= day <= SPRING_2020[1]:
            continue
        due = _due_date(market, position, variant.hold)
        if due is None:
            skipped["no in-window scheduled exit"] += len(
                entry_instructions(rows, day, day, variant, live, rng=rng)
            )
            continue
        entries = entry_instructions(rows, day, due, variant, live, rng=rng)
        plan = plan_entries(market, entries)
        orders.extend(plan.orders)
        live.extend(priced.trade for priced in plan.orders)
        skipped.update(plan.skipped)
    return Plan(orders=tuple(orders), skipped=dict(skipped))


def placebo_entries(market: Market, panel: pd.DataFrame) -> tuple[Entry, ...]:
    """Draw one independent eligible bond per root and date at the registered RNG seed."""
    index = {day: i for i, day in enumerate(market.sessions)}
    full = frozenset(market.full_sessions)
    rng = np.random.default_rng(PLACEBO_SEED)
    orders: list[Entry] = []
    for label, rows in panel.sort_values(["date", "cusip"]).groupby("date", sort=False):
        day = cast("date", label)
        due = _due_date(market, index[day], 10)
        for root in HEDGE_ROOTS:
            linked = rows.loc[rows["root"].eq(root), "cusip"]
            if not linked.empty:
                name = str(linked.iloc[int(rng.integers(len(linked)))])
                if day in full and due is not None:
                    orders.append(
                        Entry(cusip=name, entry_day=day, due=due, root=root, style="future_bracket")
                    )
    return tuple(orders)


def delayed_plan(market: Market, base: Plan) -> Plan:
    """Shift every filled entry and actual exit one survey day without re-ranking."""
    dates = market.sessions
    position = {day: i for i, day in enumerate(dates)}
    orders: list[PricedTrade] = []
    skipped: Counter[str] = Counter()
    for order in base.orders:
        trade = order.trade
        i, j = position[trade.entry.entry_day] + 1, position[trade.exit] + 1
        if j >= len(dates):
            skipped["shifted exit outside the window"] += 1
            continue
        entry = replace(trade.entry, entry_day=dates[i], due=dates[j])
        try:
            shifted = prepare_trade(market, entry, shifted_from=trade)
            orders.append(_price_one(market, shifted))
        except (UnpricedTradeError, SizeOutsideFitError) as exc:
            skipped[str(exc)] += 1
    return Plan(orders=tuple(orders), skipped=dict(skipped))


@dataclass(frozen=True, slots=True, kw_only=True)
class Simulation:
    """Per-trade and daily aggregate marks in bp per USD 3k DV01 of main risk."""

    plan: Plan
    fills: tuple[Fill, ...]
    daily: pd.DataFrame
    trades: pd.DataFrame


def simulate(market: Market, plan: Plan, carry: Carry = GC) -> Simulation:
    """Aggregate true daily P&L and independently reconcile it against trade sums."""
    fills = tuple(execute(market, row.trade, row.charges, carry) for row in plan.orders)
    metadata = ("entry", "exit", "root", "cash_bucket", "side", "forced", "fallback")
    if not fills:
        return Simulation(
            plan=plan,
            fills=fills,
            daily=pd.DataFrame(0.0, index=pd.Index(market.sessions), columns=list(PNL_COLUMNS)),
            trades=pd.DataFrame(columns=[*metadata, *PNL_COLUMNS]),
        )
    flows = pd.concat([fill.daily for fill in fills])
    daily = flows.groupby(level=0).sum().reindex(market.sessions, fill_value=0.0)
    missing = flows.loc[flows["stress_net_bp"].isna()].index.unique()
    daily.loc[missing, "stress_net_bp"] = np.nan
    trades = pd.DataFrame(
        [
            {
                **fill.daily[list(PNL_COLUMNS)].sum(skipna=False).to_dict(),
                "entry": fill.trade.entry.entry_day,
                "exit": fill.trade.exit,
                "root": fill.trade.entry.root,
                "cash_bucket": fill.cash_bucket,
                "side": fill.trade.entry.side,
                "forced": fill.trade.forced,
                "fallback": fill.trade.fallback,
            }
            for fill in fills
        ]
    )
    for column in ("cash_bp", "hedge_bp", "gross_bp", "order_bp", "roll_bp", "cost_bp", "net_bp"):
        if not isclose(fsum(daily[column]), fsum(trades[column]), rel_tol=0, abs_tol=1e-9):
            msg = f"Daily and trade P&L do not conserve in {column}"
            raise AssertionError(msg)
    return Simulation(plan=plan, fills=fills, daily=daily, trades=trades)


@dataclass(frozen=True, slots=True, kw_only=True)
class Inference:
    """Daily mean bp, iid and Bartlett NW standard errors, and the floored t statistic."""

    mean_bp: float
    iid_se_bp: float
    nw10_se_bp: float
    nw21_se_bp: float
    se_bp: float
    t: float


def se_floor(daily_bp: ArrayLike) -> Inference:
    """Compute the registered SE floor on daily returns including flat sessions."""
    values = np.asarray(daily_bp, dtype=float)
    n = len(values)
    if n < 2 or not np.isfinite(values).all():
        return Inference(
            mean_bp=np.nan,
            iid_se_bp=np.nan,
            nw10_se_bp=np.nan,
            nw21_se_bp=np.nan,
            se_bp=np.nan,
            t=np.nan,
        )
    iid = float(values.std(ddof=1)) / sqrt(n)
    nw10, nw21 = (long_run_sd(values, lag=lag) / sqrt(n) for lag in (10, 21))
    se = max([iid, *(value for value in (nw10, nw21) if isfinite(value))])
    mean = float(values.mean())
    return Inference(
        mean_bp=mean,
        iid_se_bp=iid,
        nw10_se_bp=nw10,
        nw21_se_bp=nw21,
        se_bp=se,
        t=mean / se if se > 0 else np.nan,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """The five registered development gates and their supporting aggregate metrics."""

    metrics: dict[str, float | int]
    gates: dict[str, bool]


def score(base: Simulation, delayed: Simulation, capped: Simulation) -> Verdict:
    """Apply five development gates using the actual trade costs and daily ledger."""
    daily, trades = base.daily, base.trades
    n = len(trades)
    info = se_floor(daily["net_bp"])
    cap = se_floor(capped.daily["net_bp"])
    net = daily["net_bp"].to_numpy(dtype=float)
    idx = pd.DatetimeIndex(daily.index)
    spring = (idx >= pd.Timestamp(SPRING_2020[0])) & (idx <= pd.Timestamp(SPRING_2020[1]))
    first = float(net[idx.year < 2020].sum())
    last = float(net[idx.year == 2020].sum())
    ex_spring = float(net[~spring].sum())
    gross = float(trades["gross_bp"].mean())
    cost = float(trades["cost_bp"].mean())
    delay = float(delayed.daily["gross_bp"].sum()) / n if n else np.nan
    first_day = (
        fsum(float(fill.daily["gross_bp"].iloc[1]) for fill in base.fills) / n if n else np.nan
    )
    share = first_day / gross if gross > 0 else np.nan
    stressed = float(daily["stress_net_bp"].mean(skipna=False))
    pressure = int(daily["stress_net_bp"].isna().sum())
    gates = {
        "net_and_t": info.mean_bp > 0 and info.t >= 2.0,
        "regime": min(first, last, ex_spring) > 0,
        "gross_cost": n > 0 and gross >= 3 * cost,
        "delay_and_session_one": delay > 0 and isfinite(share) and share <= 0.50,
        "stressed_cost": stressed > 0,
    }
    metrics = {
        "trades": n,
        "sessions": len(daily),
        "net_daily_bp": info.mean_bp,
        "net_daily_t": info.t,
        "net_iid_se_bp": info.iid_se_bp,
        "net_nw10_se_bp": info.nw10_se_bp,
        "net_nw21_se_bp": info.nw21_se_bp,
        "net_floor_se_bp": info.se_bp,
        "capped_daily_net_bp": cap.mean_bp,
        "capped_daily_net_t": cap.t,
        "capped_trades": len(capped.trades),
        "net_2018_2019_bp": first,
        "net_2020_bp": last,
        "net_ex_march_april_2020_bp": ex_spring,
        "gross_bp_per_trade": gross,
        "gross_daily_t": se_floor(daily["gross_bp"]).t,
        "round_trip_bp_per_trade": cost,
        "gross_over_round_trip": gross / cost if cost > 0 else np.nan,
        "net_bp_per_trade": float(trades["net_bp"].mean()),
        "shifted_gross_bp_per_trade": delay,
        "shifted_trades": len(delayed.trades),
        "session_1_gross_bp_per_trade": first_day,
        "session_1_gross_share": share,
        "stress_net_daily_bp": stressed,
        "stress_unpriced_days": pressure,
        "p_one_sided": NormalDist().cdf(-info.t) if isfinite(info.t) else 1.0,
    }
    return Verdict(metrics=metrics, gates=gates)


def holm_secondaries(p_values: Mapping[str, float]) -> dict[str, float]:
    """Adjust reported secondary p-values within one registered batch."""
    adjusted = 0.0
    out: dict[str, float] = {}
    for i, (name, p_value) in enumerate(sorted(p_values.items(), key=lambda kv: kv[1])):
        adjusted = max(adjusted, min(1.0, p_value * (len(p_values) - i)))
        out[name] = adjusted
    return out
