"""B18 selections, ordered engine controls and development gates."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from math import isfinite, sqrt
from statistics import NormalDist
from typing import Final, Literal, TypedDict, cast

import numpy as np
import pandas as pd

from ustalpha.cashrv.curve import DAYS_PER_YEAR, HEDGE_ROOTS, SurveyFits
from ustalpha.cashrv.pnl import (
    DV01_USD,
    Fill,
    Market,
    Order,
    UnpricedTradeError,
    accrued_and_remaining,
    bond_dv01,
    execute,
    hedge_path,
    known_funding_pct,
    settle_days,
)
from ustalpha.cashrv.windows import check_dates
from ustalpha.data import cash
from ustalpha.screen.verdict import Check, check_candidate_id, long_run_sd, newey_west_t

RUN_ID: Final = "codex-r0-20261208"
COST_ID: Final = "desk-v1"
NW_LAG: Final = 10
PLACEBO_SEED: Final = 20261208
CONTROL_IDS: Final = ("ENG-1/C0/reconcile", "ENG-1/C0/placebo", "ENG-1/C0/eom")
_TRADE_COLUMNS: Final = (
    "entry",
    "exit",
    "cash_bucket",
    "root",
    "side",
    "cash_bp",
    "hedge_bp",
    "gross_bp",
    "cost_bp",
    "net_bp",
    "hedge_rolls",
    "roll_gaps",
)
_PNL_COLUMNS: Final = ("cash_bp", "hedge_bp", "gross_bp", "cost_bp", "net_bp", "net_usd")


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Registered score, holding period in sessions and optional surprise cutoff."""

    candidate_id: str
    hold: int
    kind: Literal["residual", "carry", "carry_neutral"] = "residual"
    threshold: float = 2.0
    both_sides: bool = False
    diagnostic: bool = False


C1: Final = (
    Variant(candidate_id="CRES-1/H1/long10", hold=10),
    Variant(candidate_id="CRES-1/S1/ls10", hold=10, both_sides=True),
    Variant(candidate_id="CRES-1/S2/long5", hold=5),
    Variant(candidate_id="CRES-1/D/cut1p5", hold=10, threshold=1.5, diagnostic=True),
    Variant(candidate_id="CRES-1/D/cut2p5", hold=10, threshold=2.5, diagnostic=True),
)
C2: Final = (
    Variant(candidate_id="CCARRY-1/H1/m21", hold=21, kind="carry"),
    Variant(candidate_id="CCARRY-1/S1/resid_neutral", hold=21, kind="carry_neutral"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """Sample-local orders and counts of signals barred by a hold or the window."""

    orders: tuple[Order, ...]
    locked: int = 0
    outside: int = 0


def _schedule(
    picks: pd.DataFrame,
    sessions: Sequence[date],
    hold: int,
    *,
    delay: int = 0,
    lock: bool = False,
) -> Plan:
    index = {day: i for i, day in enumerate(sessions)}
    busy_until: dict[str, int] = {}
    orders: list[Order] = []
    locked = outside = 0
    ordered = picks.sort_values(
        ["date", "side", "root", "cusip"], ascending=[True, False, True, True]
    )
    for day, cusip, root, side in ordered[["date", "cusip", "root", "side"]].itertuples(
        index=False, name=None
    ):
        entry = index[day] + delay
        exit_pos = entry + hold
        if exit_pos >= len(sessions):
            outside += 1
        elif lock and entry <= busy_until.get(cusip, -1):
            locked += 1
        else:
            orders.append(
                Order(
                    cusip=cusip,
                    entry=sessions[entry],
                    exit=sessions[exit_pos],
                    root=root,
                    side=side,
                )
            )
            if lock:
                busy_until[cusip] = exit_pos
    return Plan(orders=tuple(orders), locked=locked, outside=outside)


def _extreme(rows: pd.DataFrame, column: str, *, side: int = 1) -> pd.DataFrame:
    return (
        rows.dropna(subset=[column])
        .sort_values(["date", "root", column, "cusip"], ascending=[True, True, side == -1, True])
        .drop_duplicates(["date", "root"])
        .assign(side=side)
    )


def residual_picks(panel: pd.DataFrame, variant: Variant) -> pd.DataFrame:
    """Pick at most one surprise extreme per root and side from 13:00 survey inputs."""
    long = _extreme(panel.loc[panel["s"].ge(variant.threshold)], "s")
    if not variant.both_sides:
        return long
    short = _extreme(panel.loc[panel["s"].le(-variant.threshold)], "s", side=-1)
    return pd.concat([long, short], ignore_index=True)


def carry_scores(survey: SurveyFits, rates: pd.DataFrame, sessions: Sequence[date]) -> pd.DataFrame:
    """Rank 21-session forecast carry and roll-down from decision-time inputs, in yield bp."""
    first = pd.Series(sessions).groupby(pd.DatetimeIndex(list(sessions)).to_period("M")).first()
    rows = survey.panel.loc[survey.panel["date"].isin(first)]
    entry = rows["settle"]
    expected_exit = (pd.DatetimeIndex(settle_days(list(rows["date"]))) + pd.offsets.BDay(21)).date
    days = (
        np.asarray(expected_exit, dtype="datetime64[D]") - np.asarray(entry, dtype="datetime64[D]")
    ).astype(float)
    coupon, maturity = rows["coupon_pct"], rows["maturity"]
    accrued_in, coupons_in = accrued_and_remaining(coupon, maturity, entry)
    accrued_out, coupons_out = accrued_and_remaining(coupon, maturity, expected_exit)
    accrued_forecast_px = accrued_out - accrued_in + (coupons_in - coupons_out) * coupon / 2
    funding_pct = known_funding_pct(rates, pd.DatetimeIndex(rows["decision_at"]))
    financing_forecast_px = (rows["buy_px"] + accrued_in) * funding_pct * days / 36_000
    dv01 = bond_dv01(rows["yield_pct"].to_numpy(dtype=float), coupon, maturity, entry)
    roll_bp = np.full(len(rows), np.nan)
    for key, offsets in rows.groupby("date").indices.items():
        fit = survey.fits[cast("date", key)]
        term = rows["maturity_years"].iloc[offsets].to_numpy(dtype=float)
        roll_bp[offsets] = 100 * (
            fit.yield_pct(term) - fit.yield_pct(term - days[offsets] / DAYS_PER_YEAR)
        )
    return rows.assign(carry_bp=(accrued_forecast_px - financing_forecast_px) / dv01 + roll_bp)


def _remove_residual(group: pd.Series, residual: pd.Series) -> np.ndarray:
    r = residual.loc[group.index].to_numpy(dtype=float)
    values = group.to_numpy(dtype=float)
    eligible = np.isfinite(values) & np.isfinite(r)
    adjusted = np.full(len(r), np.nan)
    centered = r[eligible] - r[eligible].mean() if eligible.any() else np.array([])
    if len(centered) >= 3 and centered @ centered > 0:
        outcome = values[eligible] - values[eligible].mean()
        adjusted[eligible] = outcome - (centered @ outcome) / (centered @ centered) * centered
    return adjusted


def carry_picks(scores: pd.DataFrame, variant: Variant) -> pd.DataFrame:
    """Buy one maximum carry score per month and hedge bucket, optionally neutralized."""
    if variant.kind == "carry_neutral":
        neutral = scores.groupby(["date", "root"])["carry_bp"].transform(
            _remove_residual, residual=scores["residual_bp"]
        )
        return _extreme(scores.assign(neutral_bp=neutral), "neutral_bp")
    return _extreme(scores, "carry_bp")


def plan_variant(picks: pd.DataFrame, market: Market, variant: Variant, *, delay: int = 0) -> Plan:
    """Create planned B18 entries without checking any execution or future price."""
    check_dates(pd.DatetimeIndex(picks["date"]).date, market.sample)
    return _schedule(
        picks, market.sessions, variant.hold, delay=delay, lock=variant.kind == "residual"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Simulation:
    """Aggregate daily and trade P&L in bp, plus internal fills and coverage counts."""

    daily: pd.DataFrame
    trades: pd.DataFrame
    fills: tuple[Fill, ...]
    unpriced: Mapping[str, int]
    plan: Plan


def simulate(market: Market, plan: Plan) -> Simulation:
    """Book each order separately and include every survey session in the daily series."""
    fills = []
    unpriced: Counter[str] = Counter()
    for order in plan.orders:
        try:
            fills.append(execute(market, order))
        except UnpricedTradeError as exc:
            unpriced[str(exc)] += 1
    by_day = (
        pd.concat([fill.daily.loc[:, list(_PNL_COLUMNS)] for fill in fills]).groupby(level=0).sum()
        if fills
        else pd.DataFrame(columns=list(_PNL_COLUMNS), dtype=float)
    )
    trades = pd.DataFrame(
        [
            (
                fill.order.entry,
                fill.order.exit,
                fill.cash_bucket,
                fill.order.root,
                fill.order.side,
                *(float(fill.daily[column].sum()) for column in _PNL_COLUMNS[:-1]),
                fill.hedge_rolls,
                fill.roll_gaps,
            )
            for fill in fills
        ],
        columns=list(_TRADE_COLUMNS),
    )
    return Simulation(
        daily=by_day.reindex(market.sessions, fill_value=0.0),
        trades=trades,
        fills=tuple(fills),
        unpriced=dict(unpriced),
        plan=plan,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Metric:
    """One finite statistic or gate flag with units and its observation count."""

    name: str
    value: float
    unit: str
    n_obs: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Control:
    """One C0 check and its development-only aggregate evidence."""

    candidate_id: str
    gate: Check
    metrics: tuple[Metric, ...]
    skipped: Mapping[str, int]


def _correlation_control(
    candidate_id: str,
    pairs: Sequence[pd.DataFrame],
    threshold: float,
    skipped: Mapping[str, int],
) -> Control:
    data = (
        pd.concat(pairs) if pairs else pd.DataFrame(columns=["cash_bp", "future_bp"], dtype=float)
    )
    corr = float(data["cash_bp"].corr(data["future_bp"]))
    metrics = [
        Metric(name="cash_futures_correlation", value=corr, unit="corr", n_obs=len(data)),
        Metric(name="paired_days", value=len(data), unit="count", n_obs=len(data)),
    ]
    for year, group in data.groupby(pd.DatetimeIndex(data.index).year):
        metrics.append(
            Metric(
                name=f"correlation_{year}",
                value=float(group["cash_bp"].corr(group["future_bp"])),
                unit="corr",
                n_obs=len(group),
            )
        )
    return Control(
        candidate_id=candidate_id,
        gate=Check(name="correlation", value=corr, threshold=threshold, passed=corr >= threshold),
        metrics=tuple(metrics),
        skipped=skipped,
    )


def reconcile_control(market: Market, auctions: pd.DataFrame) -> Control:
    """C0(1), daily gross first-off-the-run 10y P&L versus the positive ZN leg."""
    lags = cash.on_the_run_history(10, auction_table=auctions)
    timeline = lags.assign(predecessor=lags["cusip"].shift(1))
    dates = pd.DataFrame({"day": pd.DatetimeIndex(market.sessions).as_unit("ns")})
    held = pd.merge_asof(dates, timeline, left_on="day", right_on="auction_date")
    future = market.futures_marks["ZN"]
    starts: list[tuple[str, date]] = []
    skipped: Counter[str] = Counter()
    for cusip, group in held.groupby("predecessor", sort=False):
        symbol = str(cusip)
        live = market.cash_marks.get(symbol)
        if live is None:
            skipped["no EOD marks for predecessor"] += 1
            continue
        joint = live.index.intersection(future.index)
        if starts:
            joint = joint.intersection(market.cash_marks[starts[-1][0]].index)
        carried = future.loc[joint]
        entry_ok = ~carried["roll_out"] | carried["next_px"].notna()
        valid = group.loc[group["day"].dt.date.isin(carried.index[entry_ok]), "day"]
        if valid.empty:
            skipped["no exact common predecessor switch mark"] += 1
            continue
        starts.append((symbol, pd.Timestamp(valid.iloc[0]).date()))
    orders = [
        Order(cusip=cusip, entry=entry, exit=next_entry, root="ZN")
        for (cusip, entry), (_, next_entry) in pairwise(starts)
    ]
    if starts:
        cusip, entry = starts[-1]
        close = (
            market.cash_marks[cusip]
            .index.intersection(future.index)
            .intersection(list(market.sessions))
        )
        if not close.empty and close.max() > entry:
            orders.append(Order(cusip=cusip, entry=entry, exit=close.max(), root="ZN"))
    sim = simulate(market, Plan(orders=tuple(orders)))
    skipped.update(sim.unpriced)
    pairs = [
        active.assign(future_bp=-active["hedge_bp"])[["cash_bp", "future_bp"]]
        for fill in sim.fills
        if not (active := fill.daily.loc[fill.daily["paired"]]).empty
    ]
    return _correlation_control(CONTROL_IDS[0], pairs, 0.90, skipped)


def placebo_control(market: Market, universe: pd.DataFrame) -> Control:
    """C0(2), one seeded 10-session hedged long per survey date and hedge bucket."""
    rng = np.random.default_rng(PLACEBO_SEED)
    roots = universe.assign(
        root=pd.Categorical(universe["root"], categories=HEDGE_ROOTS, ordered=True)
    )
    groups = roots.sort_values(["date", "root", "cusip"]).groupby(["date", "root"], observed=True)
    draws = [rows.iloc[int(rng.integers(len(rows)))] for _, rows in groups]
    picks = pd.DataFrame(draws).assign(side=1)
    plan = _schedule(picks, market.sessions, 10)
    sim = simulate(market, plan)
    trades = sim.trades
    n = len(trades)
    gross, net, cost = (
        float(trades[column].mean()) for column in ("gross_bp", "net_bp", "cost_bp")
    )
    cohorts = (
        trades.groupby("entry")["gross_bp"]
        .agg(["sum", "size"])
        .reindex(market.sessions, fill_value=0)
    )
    score = (cohorts["sum"] - gross * cohorts["size"]).to_numpy(dtype=float)
    se = long_run_sd(score, NW_LAG) * sqrt(len(cohorts)) / n if n else np.nan
    t = max(abs(gross), abs(net + cost)) / se if isfinite(se) and se > 0 else np.nan
    return Control(
        candidate_id=CONTROL_IDS[1],
        gate=Check(name="absolute_gross_se", value=t, threshold=2.0, passed=t <= 2.0),
        metrics=(
            Metric(name="trades", value=n, unit="count", n_obs=n),
            Metric(name="gross_bp_per_trade", value=gross, unit="bp", n_obs=n),
            Metric(name="net_bp_per_trade", value=net, unit="bp", n_obs=n),
            Metric(name="round_trip_bp", value=cost, unit="bp", n_obs=n),
            Metric(name="gross_se_bp", value=se, unit="bp", n_obs=len(cohorts)),
            Metric(name="absolute_gross_se", value=t, unit="ratio", n_obs=len(cohorts)),
        ),
        skipped={**sim.unpriced, "outside development": plan.outside},
    )


def month_end_control(market: Market, universe: pd.DataFrame) -> Control:
    """C0(3), three end-of-month sessions unhedged in cash, paired with long ZF."""
    calendar = pd.Series(market.sessions)
    months = calendar.groupby(pd.DatetimeIndex(market.sessions).to_period("M"))
    five = universe.loc[universe["cash_bucket"].eq(5)]
    nearest = (
        five.assign(distance=(five["maturity_years"] - 5).abs())
        .sort_values(["date", "distance", "cusip"])
        .drop_duplicates("date")
        .set_index("date")["cusip"]
    )
    pairs = []
    skipped: Counter[str] = Counter()
    for _, days in months:
        if len(days) < 4 or days.iloc[-4] not in nearest.index:
            skipped["no eligible 5y month-end entry"] += 1
            continue
        entry, close = days.iloc[-4], days.iloc[-1]
        order = Order(cusip=nearest.loc[entry], entry=entry, exit=close, root=None)
        try:
            fill = execute(market, order)
            hedge = hedge_path(market.futures_marks["ZF"], list(fill.daily.index))
        except UnpricedTradeError as exc:
            skipped[str(exc)] += 1
            continue
        active = fill.daily.assign(future_bp=hedge.long_bp)
        pairs.append(active.loc[active["paired"] & hedge.paired, ["cash_bp", "future_bp"]])
    return _correlation_control(CONTROL_IDS[2], pairs, 0.80, skipped)


@dataclass(frozen=True, slots=True, kw_only=True)
class Verdict:
    """Aggregate B18 results for a single registered rule or diagnostic."""

    variant: Variant
    metrics: tuple[Metric, ...]
    gates: Mapping[str, bool]
    years: Mapping[str, float]
    p_value: float

    @property
    def passed(self) -> bool:
        """Whether every registered gate passed. Diagnostics have no verdict."""
        return bool(self.gates) and all(self.gates.values())


def score(variant: Variant, simulation: Simulation, delayed: Simulation | None) -> Verdict:
    """Apply the five registered gates to an entire daily net series."""
    daily, trades = simulation.daily, simulation.trades
    n, t = len(daily), len(trades)
    years = daily["net_bp"].groupby(pd.DatetimeIndex(daily.index).year).sum()
    net_total = float(years.sum())
    share = float(years.max() / net_total) if net_total > 0 else np.nan
    n_up = int(years.gt(0).sum())
    net_t = newey_west_t(daily["net_bp"], lag=NW_LAG)
    power_t = net_t * sqrt(2 / 3)
    gross, cost, net = (
        float(trades[column].mean()) for column in ("gross_bp", "cost_bp", "net_bp")
    )
    delay_mean = float(delayed.daily["net_bp"].mean()) if delayed is not None else np.nan
    delay_trades = len(delayed.trades) if delayed is not None else 0
    mean_daily_net = float(daily["net_bp"].mean())
    gates = {
        "daily_net_t": net_t >= 2.0,
        "validation_power": power_t >= 2.0,
        "year_sign_and_share": n_up >= 2 and share <= 0.60,
        "gross_over_cost": isfinite(cost) and gross >= 3 * cost,
        "delay": delay_trades > 0 and delay_mean > 0,
    }
    values: list[tuple[str, float, str, int]] = [
        ("trades", t, "count", t),
        ("survey_sessions", n, "count", n),
        ("locked", simulation.plan.locked, "count", len(simulation.plan.orders)),
        ("outside_window", simulation.plan.outside, "count", len(simulation.plan.orders)),
        ("unpriced", sum(simulation.unpriced.values()), "count", len(simulation.plan.orders)),
        ("hedge_rolls", float(trades["hedge_rolls"].sum()), "count", t),
        ("hedge_roll_gaps", float(trades["roll_gaps"].sum()), "count", t),
        ("gross_bp_per_trade", gross, "bp", t),
        ("net_bp_per_trade", net, "bp", t),
        ("round_trip_bp", cost, "bp", t),
        ("gross_over_round_trip", gross / cost if cost > 0 else np.nan, "ratio", t),
        ("gross_mean_daily", float(daily["gross_bp"].mean()), "bp", n),
        ("gross_daily_nw_t", newey_west_t(daily["gross_bp"], lag=NW_LAG), "t", n),
        ("mean_daily_net", mean_daily_net, "bp", n),
        ("daily_net_nw_t", net_t, "t", n),
        ("usd_per_day", DV01_USD * mean_daily_net, "USD", n),
        ("validation_projected_t", power_t, "t", n),
        ("positive_years", n_up, "count", len(years)),
        ("max_positive_year_share", share, "share", len(years)),
        ("delay_mean_daily_net", delay_mean, "bp", n),
        ("delay_trades", delay_trades if delayed is not None else np.nan, "count", n),
    ]
    decision_gates = {} if variant.diagnostic else gates
    values.extend(
        (f"rule_{name}", float(passed), "pass", n) for name, passed in decision_gates.items()
    )
    if decision_gates:
        values.append(("rule_all_pass", float(all(decision_gates.values())), "pass", n))
    return Verdict(
        variant=variant,
        metrics=tuple(Metric(name=k, value=v, unit=u, n_obs=count) for k, v, u, count in values),
        gates=decision_gates,
        years={str(year): float(bp) for year, bp in years.items()},
        p_value=NormalDist().cdf(-net_t) if isfinite(net_t) else np.nan,
    )


def holm(verdicts: Sequence[Verdict]) -> dict[str, float]:
    """One-sided within-card Holm adjusted p-values, including undefined tests in m."""
    registered = [v for v in verdicts if not v.variant.diagnostic]
    ordered = sorted(registered, key=lambda v: v.p_value if isfinite(v.p_value) else 1.0)
    running_max = 0.0
    adjusted = {}
    for i, verdict in enumerate(ordered):
        if isfinite(verdict.p_value):
            running_max = min(1.0, max(running_max, (len(ordered) - i) * verdict.p_value))
            adjusted[verdict.variant.candidate_id] = running_max
    return adjusted


class TrialRow(TypedDict):
    """Aggregate trial record matching PROCESS section 5."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def trial_rows(
    candidate_id: str, metrics: Sequence[Metric], *, code: str, failed: bool = False, note: str = ""
) -> list[TrialRow]:
    """Build development trial rows, omitting undefined metrics."""
    check_candidate_id(candidate_id)
    return [
        TrialRow(
            candidate_id=candidate_id,
            run_id=RUN_ID,
            sample="development",
            metric=m.name,
            value=float(m.value),
            unit=m.unit,
            n_obs=m.n_obs,
            cost_id=COST_ID,
            code=code,
            status="failed" if failed else "ok",
            note=note,
        )
        for m in metrics
        if isfinite(m.value)
    ]
