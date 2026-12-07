"""Reproduce the two B13 development screens from a bounded STIR settlement strip."""

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final, TypedDict

import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.data._duckdb import connect_utc
from ustalpha.ta.stats import nw_se, nw_t

type Ints = npt.NDArray[np.int64]
type Floats = npt.NDArray[np.float64]
type Bools = npt.NDArray[np.bool_]

DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
RUN_ID: Final = "codex-r1-20261207"
COST_ID: Final = "tick-v1"
DV01_USD: Final = 3_000
FEE_USD_PER_SIDE: Final = 1.25
NANO_PER_POINT: Final = 1_000_000_000
NANO_PER_BP: Final = NANO_PER_POINT // 100
NW_LAG: Final = 10
VALIDATION_YEARS: Final = 4.0
SUBPERIODS: Final = ((2010, 2012), (2013, 2015), (2016, 2018))
REGIMES: Final = ((2010, 2015), (2016, 2018))
SPANS: Final = ((16, 64), (32, 128))
SLOW_SPANS: Final = ((32, 128), (64, 256))
NAT: Final = np.iinfo(np.int64).min
# The batch's pre-result strip review fixes these dates for the white-pack expiry bridge.
EARLY_GE_EXPIRIES: Final = (
    date(2017, 9, 18),
    date(2017, 12, 18),
    date(2018, 3, 19),
    date(2018, 6, 18),
    date(2018, 9, 17),
)

STRIP_SQL: Final = """
    SELECT root, family, trade_date, contract_key, contract_month, last_trade_date,
           position, live_position, tick_px, settle_px, settle_at
    FROM read_parquet(?, hive_partitioning = true)
    WHERE year BETWEEN 2010 AND 2018 AND trade_date BETWEEN ? AND ?
      AND ((root = 'GE' AND family = 'quarterly') OR (root = 'ZQ' AND family = 'monthly'))
    ORDER BY root, trade_date, live_position
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class StripSpec:
    """Root, expiration frequency, maximum tested position and size per leg."""

    root: str
    months: int
    width: int
    contracts_per_leg: int


GE: Final = StripSpec(root="GE", months=3, width=12, contracts_per_leg=30)
ZQ: Final = StripSpec(root="ZQ", months=1, width=4, contracts_per_leg=72)


@dataclass(frozen=True, slots=True, kw_only=True)
class Strip:
    """Point-in-time quote matrices indexed by source date and dated contract."""

    spec: StripSpec
    dates: pd.DatetimeIndex
    contracts: tuple[str, ...]
    px_nano: Ints
    settle_ns: Ints
    tick_bp: Floats
    retained: Ints
    ranks: Ints
    white_advance: Bools
    coverage: dict[str, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Pack:
    """Dated legs held after each mark, quote clocks, and per-side cost in rate bp."""

    strip: Strip
    dates: pd.DatetimeIndex
    legs: Ints
    decision_ns: Ints
    first_fill_ns: Ints
    enter_tick_bp: Floats
    exit_tick_bp: Floats
    roll_tick_bp: Floats
    roll_leg_sides: Ints

    def changes_nano(self, px_nano: Ints | None = None) -> Ints:
        """Return summed leg changes as of each settle, in nano IMM points."""
        prices = self.strip.px_nano if px_nano is None else px_nano
        rows = self.strip.retained
        held = self.legs[:-1]
        previous_px = prices[rows[:-1, None], held]
        current_px = prices[rows[1:, None], held]
        return np.r_[np.int64(0), (current_px - previous_px).sum(axis=1)]

    def changes_bp(self) -> Floats:
        """Return the equal-DV01 average of same-contract changes in rate bp."""
        return self.changes_nano() / (self.legs.shape[1] * NANO_PER_BP)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One registered candidate and its decision rule."""

    candidate_id: str
    pack: str
    spans: tuple[tuple[int, int], ...] = ()
    long_only: bool = False

    @property
    def monthly(self) -> bool:
        """Whether the decision clock is month-end."""
        return not self.spans


VARIANTS: Final = (
    Variant(candidate_id="STRD-1/H1/reds", pack="reds", spans=SPANS),
    Variant(candidate_id="STRD-1/Sa/whites", pack="whites", spans=SPANS),
    Variant(candidate_id="STRD-1/Sb/greens", pack="greens", spans=SPANS),
    Variant(candidate_id="STRD-1/Sc/slow", pack="reds", spans=SLOW_SPANS),
    Variant(candidate_id="STRD-1/Sd/longonly", pack="reds", spans=SPANS, long_only=True),
    Variant(candidate_id="SIHV-1/H1/reds", pack="reds", long_only=True),
    Variant(candidate_id="SIHV-1/Sa/whites", pack="whites", long_only=True),
    Variant(candidate_id="SIHV-1/Sb/greens", pack="greens", long_only=True),
    Variant(candidate_id="SIHV-1/Sc/symmetric", pack="reds"),
    Variant(candidate_id="SIHV-1/Sd/zq4", pack="zq4", long_only=True),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Decisions:
    """Signals, signed targets and integer date indexes on the decision clock."""

    day: Ints
    forecast: Floats
    side: Ints


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """One sign spell or active month with two executable settlement indexes."""

    decision: int
    entry: int
    exit: int
    side: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """Per-settlement contributions for one research trade, in bp or leg sides."""

    order: Order
    gross_bp: Floats
    ticks_bp: Floats
    fees_bp: Floats
    roll_sides: Ints
    order_sides: Ints

    @property
    def days(self) -> slice:
        """Index the recorded dates including both boundary fills."""
        return slice(self.order.entry, self.order.exit + 1)

    @property
    def net_bp(self) -> Floats:
        """Return tick-v1 net daily contributions in rate bp."""
        return self.gross_bp - self.ticks_bp - self.fees_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Ledger:
    """Daily P&L and paid turnover with both halves of a reversal booked."""

    eligible: Bools
    gross_bp: Floats
    ticks_bp: Floats
    fees_bp: Floats
    roll_sides: Ints
    order_sides: Ints
    trades: tuple[Trade, ...]

    @property
    def net_bp(self) -> Floats:
        """Return tick-v1 net daily P&L in rate bp."""
        return self.gross_bp - self.ticks_bp - self.fees_bp

    @property
    def stress_bp(self) -> Floats:
        """Return daily P&L with twice the ticks and the same fees."""
        return self.net_bp - self.ticks_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class Screen:
    """Reusable scored inputs for one registered variant."""

    variant: Variant
    pack: Pack
    ledger: Ledger
    delayed: Ledger


def load_strip(path: Path) -> pd.DataFrame:
    """Load only 2010-06-07 through 2018-12-31 GE quarterly and ZQ monthly rows."""
    paths = [
        str(path / f"root={spec.root}" / f"year={year}" / "part.parquet")
        for spec in (GE, ZQ)
        for year in range(DEV_START.year, DEV_END.year + 1)
    ]
    with connect_utc() as connection:
        rows = connection.execute(STRIP_SQL, [paths, DEV_START, DEV_END]).df()
    rows = rows.assign(
        trade_date=pd.to_datetime(rows["trade_date"], utc=True),
        last_trade_date=pd.to_datetime(rows["last_trade_date"], utc=True),
        settle_at=pd.to_datetime(rows["settle_at"], utc=True),
    )
    allowed = (rows["root"].eq("GE") & rows["family"].eq("quarterly")) | (
        rows["root"].eq("ZQ") & rows["family"].eq("monthly")
    )
    assert not rows.empty
    assert allowed.all(), "out-of-scope root or family loaded"
    assert (
        rows["trade_date"]
        .between(pd.Timestamp(DEV_START, tz="UTC"), pd.Timestamp(DEV_END, tz="UTC"))
        .all()
    ), "out-of-scope trade date loaded"
    return rows


def settlement_arrays(
    rows: pd.DataFrame, spec: StripSpec, marked: Bools, delay_ns: Ints
) -> tuple[Ints, Floats]:
    """Validate receipt times and convert settlement prices and quote ticks to exact units."""
    quotes = rows["settle_px"].to_numpy(dtype=float)
    ticks = rows["tick_px"].to_numpy(dtype=float) * 100
    if not np.array_equal(marked, np.isfinite(quotes)) or np.any(quotes[marked] <= 0):
        msg = f"{spec.root}: invalid settlement price or receipt"
        raise ValueError(msg)
    if np.any(~np.isfinite(ticks[marked]) | (ticks[marked] <= 0)):
        msg = f"{spec.root}: a marked contract is missing its definition tick"
        raise ValueError(msg)
    if np.any((delay_ns < 0) | (delay_ns > pd.Timedelta(hours=41).value)):
        msg = f"{spec.root}: settlement receipt outside the frozen publication window"
        raise ValueError(msg)
    return np.rint(quotes[marked] * NANO_PER_POINT).astype(np.int64), ticks


def rank_calendar(
    rows: pd.DataFrame,
    dates: pd.DatetimeIndex,
    day: Ints,
    key: Ints,
    marked: Bools,
    *,
    spec: StripSpec,
) -> tuple[Ints, Bools, dict[str, int]]:
    """Read marked positions and schedule the white front's bridge from the expiry calendar."""
    rank = rows["position"].to_numpy(dtype=np.int64, na_value=-1)
    live = rows["live_position"].to_numpy(dtype=np.int64)
    front = np.flatnonzero(live == 1)
    front = front[np.argsort(day[front])]
    if not np.array_equal(day[front], np.arange(len(dates))):
        msg = f"{spec.root}: expected one live front per session"
        raise ValueError(msg)
    front_expiry = pd.DatetimeIndex(rows["last_trade_date"].iloc[front])
    expiry = dates == front_expiry
    early_dates = pd.DatetimeIndex(EARLY_GE_EXPIRIES if spec == GE else (), tz="UTC")
    early = expiry & dates.isin(early_dates)
    if np.any(early & marked[front]) or np.any(marked & (rank != live - early[day])):
        msg = f"{spec.root}: settlement ranks disagree with the audited expiry calendar"
        raise ValueError(msg)

    valid_rank = marked & (rank <= spec.width) & (rank >= 1)
    ranked_rows = day[valid_rank] * spec.width + rank[valid_rank] - 1
    if len(np.unique(ranked_rows)) != len(ranked_rows):
        msg = f"{spec.root}: duplicate settlement rank"
        raise ValueError(msg)
    ranks = np.full((len(dates), spec.width), -1, dtype=np.int64)
    ranks[day[valid_rank], rank[valid_rank] - 1] = key[valid_rank]
    white_advance = (expiry & marked[front]) | (
        front_expiry.isin(early_dates) & (dates == front_expiry - pd.offsets.BDay(1))
    )
    coverage = {
        "front_expiry_dates": int(expiry.sum()),
        "early_ge_reformations": int(early.sum()),
        "front_expiry_dates_with_mark": int((expiry & marked[front]).sum()),
    }
    return ranks, white_advance, coverage


def prepare_strip(rows: pd.DataFrame, spec: StripSpec) -> Strip:
    """Build dated quotes and retain complete marked sessions on the development clock."""
    rows = rows.loc[rows["root"].eq(spec.root)]
    if rows.empty or rows.duplicated(["trade_date", "contract_key"]).any():
        msg = f"{spec.root}: empty strip or duplicate dated contract"
        raise ValueError(msg)
    dates = pd.DatetimeIndex(rows["trade_date"].unique()).sort_values().as_unit("ns")
    contracts = tuple(sorted(rows["contract_key"].unique()))
    day = dates.get_indexer(rows["trade_date"])
    key = pd.Index(contracts).get_indexer(rows["contract_key"])
    settle_ns = pd.DatetimeIndex(rows["settle_at"]).as_unit("ns").asi8
    marked = settle_ns != NAT
    delay_ns = settle_ns[marked] - dates.asi8[day[marked]]
    prices, ticks = settlement_arrays(rows, spec, marked, delay_ns)
    ranks, white_advance, roll_coverage = rank_calendar(rows, dates, day, key, marked, spec=spec)

    shape = (len(dates), len(contracts))
    px_nano = np.zeros(shape, dtype=np.int64)
    px_nano[day[marked], key[marked]] = prices
    at_ns = np.full(shape, NAT, dtype=np.int64)
    at_ns[day, key] = settle_ns
    tick_bp = np.full(shape, np.nan)
    tick_bp[day, key] = ticks
    months = pd.DatetimeIndex(rows["contract_month"])
    listing_month = np.zeros(len(contracts), dtype=np.int64)
    listing_month[key] = np.asarray(months.year * 12 + months.month, dtype=np.int64)
    retained = np.flatnonzero(np.bincount(day[marked], minlength=len(dates)))
    if len(retained) < 3:
        msg = f"{spec.root}: fewer than three usable settlements"
        raise ValueError(msg)
    ranked = ranks[retained]
    if np.any(ranked < 0) or np.any(np.diff(listing_month[ranked], axis=1) != spec.months):
        msg = f"{spec.root}: a marked session lacks a complete consecutive strip"
        raise ValueError(msg)
    return Strip(
        spec=spec,
        dates=dates,
        contracts=contracts,
        px_nano=px_nano,
        settle_ns=at_ns,
        tick_bp=tick_bp,
        retained=retained,
        ranks=ranked,
        white_advance=white_advance[retained],
        coverage={
            "rows": len(rows),
            "marked_rows": int(marked.sum()),
            "next_utc_date_receipts": int((delay_ns >= pd.Timedelta(days=1).value).sum()),
            "source_dates": len(dates),
            "retained_dates": len(retained),
            "dates_with_no_marks": len(dates) - len(retained),
            **roll_coverage,
        },
    )


def make_pack(strip: Strip, first: int, count: int) -> Pack:
    """Hold the current marked ranks, bridging the expiring GE white front at its last mark."""
    columns = np.arange(first - 1, first - 1 + count)
    held = strip.ranks[:, columns]
    if strip.spec == GE and first == 1:
        held = np.take_along_axis(strip.ranks, columns + strip.white_advance[:, None], axis=1)
    rows = strip.retained[:, None]
    previous = np.vstack((held[:1], held[:-1]))
    before_at = strip.settle_ns[rows, previous]
    after_at = strip.settle_ns[rows, held]
    assert np.all(before_at != NAT), "missing same-contract exit or return endpoint"
    assert np.all(after_at != NAT), "missing same-contract entry or return endpoint"
    decision_ns = np.maximum.accumulate(np.maximum(before_at.max(axis=1), after_at.max(axis=1)))
    first_fill_ns = np.minimum(before_at.min(axis=1), after_at.min(axis=1))
    enter = strip.tick_bp[rows, held] / (2 * count)
    leave = strip.tick_bp[rows, previous] / (2 * count)
    entering = ~np.any(held[:, :, None] == previous[:, None, :], axis=2)
    leaving = ~np.any(previous[:, :, None] == held[:, None, :], axis=2)
    roll_leg_sides = entering.sum(axis=1) + leaving.sum(axis=1)
    assert (roll_leg_sides <= 2).all(), "multiple legs re-formed at the same mark"
    return Pack(
        strip=strip,
        dates=strip.dates[strip.retained],
        legs=held,
        decision_ns=decision_ns,
        first_fill_ns=first_fill_ns,
        enter_tick_bp=enter.sum(axis=1),
        exit_tick_bp=leave.sum(axis=1),
        roll_tick_bp=(enter * entering + leave * leaving).sum(axis=1),
        roll_leg_sides=roll_leg_sides,
    )


def trend_forecast(changes_bp: pd.Series, spans: tuple[tuple[int, int], ...]) -> pd.Series:
    """Return the causal EWMAC blend on the cumulative price path in volatility units."""
    cumulative_bp = changes_bp.fillna(0).cumsum()
    vol_bp = changes_bp.ewm(span=25, adjust=False).std().where(lambda sd: sd > 0)
    components = [
        cumulative_bp.ewm(span=fast, adjust=False).mean()
        - cumulative_bp.ewm(span=slow, adjust=False).mean()
        for fast, slow in spans
    ]
    numerator_bp = pd.concat(components, axis=1).mean(axis=1)
    return numerator_bp.div(vol_bp)


def month_edges(dates: pd.DatetimeIndex) -> tuple[Ints, Ints]:
    """Return first and last observed settlement indexes for each UTC trade month."""
    month = dates.year * 12 + dates.month
    starts = np.r_[0, np.flatnonzero(np.diff(month)) + 1]
    ends = np.r_[starts[1:] - 1, len(dates) - 1]
    assert np.all(np.diff(month[starts]) == 1), "missing full month in the settlement calendar"
    return starts, ends


def decide(variant: Variant, pack: Pack, changes_nano: Ints) -> Decisions:
    """Evaluate month-end momentum or EWMAC using only changes through the decision mark."""
    weight = pack.legs.shape[1] * NANO_PER_BP
    if variant.monthly:
        _, ends = month_edges(pack.dates)
        forecast_nano = np.diff(changes_nano.cumsum()[ends])
        day = ends[1:]
        forecast = forecast_nano / weight
        side = np.sign(forecast_nano)
    else:
        changes_bp = changes_nano / weight
        changes_bp[0] = np.nan
        forecast = trend_forecast(pd.Series(changes_bp), variant.spans).to_numpy(dtype=float)
        day = np.arange(len(pack.dates), dtype=np.int64)
        side = np.sign(np.nan_to_num(forecast, nan=0.0)).astype(np.int64)
    if variant.long_only:
        side = np.maximum(side, 0)
    return Decisions(day=day, forecast=forecast, side=side)


def plan_orders(
    variant: Variant, pack: Pack, decisions: Decisions
) -> tuple[tuple[Order, ...], Bools]:
    """Schedule orders at the subsequent marked settlement and exclude unfillable tails."""
    eligible = np.zeros(len(pack.dates), dtype=bool)
    if variant.monthly:
        starts, ends = month_edges(pack.dates)
        decision_day = decisions.day[:-1]
        entry = starts[2:]
        exit_ = ends[2:]
        sides = decisions.side[:-1]
        assert np.array_equal(entry, decision_day + 1), "entry is not the first next-month mark"
        for first, last in zip(entry, exit_, strict=True):
            eligible[first : last + 1] = True
        action_dates = entry[sides != 0]
    else:
        # Two changes are needed for an unbiased EWM standard deviation.
        eligible[3:] = True
        # No new position can earn a return after the final mark.
        filled = np.r_[0, decisions.side[:-2], 0]
        turns = np.flatnonzero(np.diff(filled, prepend=0))
        entry = turns[:-1]
        exit_ = turns[1:]
        sides = filled[entry]
        decision_day = entry - 1
        action_dates = turns[turns != len(pack.dates) - 1]

    orders = tuple(
        Order(decision=int(d), entry=int(e), exit=int(x), side=int(s))
        for d, e, x, s in zip(decision_day, entry, exit_, sides, strict=True)
        if s and e < x
    )
    if np.any(pack.decision_ns[action_dates - 1] >= pack.first_fill_ns[action_dates]):
        msg = f"{variant.candidate_id}: a settlement was published too late for next-date execution"
        raise ValueError(msg)
    return orders, eligible


def book_trades(pack: Pack, orders: tuple[Order, ...], eligible: Bools) -> Ledger:
    """Book settlement P&L with exact dated legs and half of the tick-v1 cost per side."""
    changes_bp = pack.changes_bp()
    leg_count = pack.legs.shape[1]
    fee_bp = FEE_USD_PER_SIDE * pack.strip.spec.contracts_per_leg / DV01_USD
    gross = np.zeros(len(pack.dates))
    ticks = np.zeros_like(gross)
    fees = np.zeros_like(gross)
    roll_sides = np.zeros(len(pack.dates), dtype=np.int64)
    order_sides = np.zeros_like(roll_sides)
    trades: list[Trade] = []
    for o in orders:
        days = slice(o.entry, o.exit + 1)
        assert eligible[days].all(), "trade falls outside the evaluation clock"
        middle = slice(o.entry + 1, o.exit)
        trade_gross = np.r_[0.0, o.side * changes_bp[o.entry + 1 : o.exit + 1]]
        trade_ticks = np.r_[
            pack.enter_tick_bp[o.entry], pack.roll_tick_bp[middle], pack.exit_tick_bp[o.exit]
        ]
        trade_rolls = np.r_[0, pack.roll_leg_sides[middle], 0]
        trade_sides = trade_rolls.copy()
        trade_sides[[0, -1]] = leg_count
        trade_fees = trade_sides * fee_bp
        trade = Trade(
            order=o,
            gross_bp=trade_gross,
            ticks_bp=trade_ticks,
            fees_bp=trade_fees,
            roll_sides=trade_rolls,
            order_sides=trade_sides,
        )
        gross[days] += trade.gross_bp
        ticks[days] += trade.ticks_bp
        fees[days] += trade.fees_bp
        roll_sides[days] += trade.roll_sides
        order_sides[days] += trade.order_sides
        trades.append(trade)
    return Ledger(
        eligible=eligible,
        gross_bp=gross,
        ticks_bp=ticks,
        fees_bp=fees,
        roll_sides=roll_sides,
        order_sides=order_sides,
        trades=tuple(trades),
    )


def assert_reconciled(pack: Pack, ledger: Ledger) -> None:
    """Reconcile the trade ledger to a separate signed inventory by dated contract."""
    rows = pack.strip.retained
    prices = pack.strip.px_nano[rows]
    ticks = np.nan_to_num(pack.strip.tick_bp[rows], nan=0.0)
    position = np.zeros_like(prices)
    for trade in ledger.trades:
        o = trade.order
        hold = np.arange(o.entry, o.exit)
        assert not position[hold].any(), "simultaneous full pack positions"
        position[hold[:, None], pack.legs[hold]] = o.side
    prior = np.vstack((np.zeros_like(position[:1]), position[:-1]))
    prior_price = np.vstack((prices[:1], prices[:-1]))
    assert not np.any((prior != 0) & ((prices == 0) | (prior_price == 0)))
    width = pack.legs.shape[1]
    gross_bp = (prior * (prices - prior_price)).sum(axis=1) / (NANO_PER_BP * width)
    order_sides = np.abs(position - prior)
    np.testing.assert_allclose(gross_bp, ledger.gross_bp, atol=1e-12, rtol=0)
    np.testing.assert_array_equal(order_sides.sum(axis=1), ledger.order_sides)
    np.testing.assert_allclose((ticks * order_sides).sum(axis=1) / (2 * width), ledger.ticks_bp)
    total_contract_sides = order_sides.sum(axis=1) * pack.strip.spec.contracts_per_leg
    np.testing.assert_allclose(total_contract_sides * FEE_USD_PER_SIDE / DV01_USD, ledger.fees_bp)


def assert_causal_settlements(packs: dict[str, Pack]) -> dict[str, dict[str, int]]:
    """Corrupt every later settlement at each decision cutoff and compare all past decisions."""
    checks: dict[str, dict[str, int]] = {}
    for spec in (GE, ZQ):
        if not any(pack.strip.spec == spec for pack in packs.values()):
            continue
        inputs = {name: pack for name, pack in packs.items() if pack.strip.spec == spec}
        strip = next(iter(inputs.values())).strip
        base = {
            v.candidate_id: decide(v, inputs[v.pack], inputs[v.pack].changes_nano())
            for v in VARIANTS
            if v.pack in inputs
        }
        cutoffs = np.unique(
            np.concatenate(
                [
                    inputs[v.pack].decision_ns[base[v.candidate_id].day]
                    for v in VARIANTS
                    if v.pack in inputs
                ]
            )
        )
        # Nonzero, different perturbations preserve eligibility but disrupt price changes.
        serial = np.arange(strip.px_nano.size, dtype=np.int64).reshape(strip.px_nano.shape)
        corrupt_px = strip.px_nano + 1 + (serial * 35_125_679) % (37 * NANO_PER_POINT)
        changes_checked = 0
        decisions_checked = 0
        for cutoff in cutoffs:
            future = strip.settle_ns > cutoff
            mutant = np.where(future, corrupt_px, strip.px_nano)
            changes_checked += int(future.sum())
            mutated = {name: pack.changes_nano(mutant) for name, pack in inputs.items()}
            for variant in VARIANTS:
                if variant.pack not in inputs:
                    continue
                pack = inputs[variant.pack]
                expected = base[variant.candidate_id]
                past = pack.decision_ns[expected.day] <= cutoff
                replay = decide(variant, pack, mutated[variant.pack])
                np.testing.assert_array_equal(replay.day, expected.day)
                np.testing.assert_array_equal(replay.forecast[past], expected.forecast[past])
                np.testing.assert_array_equal(replay.side[past], expected.side[past])
                decisions_checked += int(past.sum())
        checks[spec.root] = {
            "decision_cutoffs": len(cutoffs),
            "settlements_corrupted_across_cutoffs": changes_checked,
            "decision_prefix_values_compared": decisions_checked,
        }
    return checks


def finite(value: float) -> float | None:
    """Make undefined statistics explicit in standard JSON."""
    return value if math.isfinite(value) else None


def ratio(numerator: float, denominator: float) -> float | None:
    """Return a finite ratio when its denominator is nonzero."""
    return finite(numerator / denominator) if denominator else None


def average(values: Floats) -> float | None:
    """Return a finite mean, or None for an empty sample."""
    return finite(float(values.mean())) if len(values) else None


def t_mean(values: Floats) -> float | None:
    """Return the Bartlett Newey-West t statistic, lag 10 on the daily series."""
    return finite(nw_t(values, lag=NW_LAG))


def trade_values(ledger: Ledger, mask: Bools) -> tuple[Floats, Floats, Floats, Floats, int]:
    """Sum each touched trade within a window, preserving both signs and fees on a reversal."""
    selected = [(trade, mask[trade.days]) for trade in ledger.trades if mask[trade.days].any()]
    gross = np.array([trade.gross_bp[keep].sum() for trade, keep in selected], dtype=float)
    net = np.array([trade.net_bp[keep].sum() for trade, keep in selected], dtype=float)
    stress = np.array(
        [
            net_i - trade.ticks_bp[keep].sum()
            for net_i, (trade, keep) in zip(net, selected, strict=True)
        ],
        dtype=float,
    )
    round_trip = np.array(
        [trade.ticks_bp[[0, -1]].sum() + trade.fees_bp[[0, -1]].sum() for trade, _ in selected],
        dtype=float,
    )
    return gross, net, stress, round_trip, sum(not keep.all() for _, keep in selected)


def calendar_values(pack: Pack, series: Floats, mask: Bools, monthly: bool) -> Floats:
    """Include flats on the eligible daily or monthly P&L clock."""
    if not monthly:
        return series[mask]
    starts, ends = month_edges(pack.dates)
    return np.array(
        [
            series[first : last + 1][mask[first : last + 1]].sum()
            for first, last in zip(starts, ends, strict=True)
            if mask[first : last + 1].any()
        ],
        dtype=float,
    )


class Power(TypedDict):
    """Power calculations in the stated sampling unit of the P&L observations."""

    n: int
    sd_bp: float | None
    dev_n_eff: float | None
    validation_n_eff: float | None
    dev_mde_bp: float | None
    validation_mde_bp: float | None


def power_estimate(values: Floats, years: float, lag: int) -> Power:
    """Project four years of power from development variance, cadence and dependence."""
    n = len(values)
    sd = float(values.std(ddof=1)) if n > 1 else math.nan
    se = nw_se(values, lag=lag)
    fraction = min(1.0, (sd / (se * math.sqrt(n))) ** 2) if se > 0 else 1.0
    n_eff = n * fraction
    validation_n_eff = n_eff * VALIDATION_YEARS / years if years > 0 else 0.0
    return {
        "n": n,
        "sd_bp": finite(sd),
        "dev_n_eff": n_eff if n else None,
        "validation_n_eff": validation_n_eff if n else None,
        "dev_mde_bp": ratio(2 * sd, math.sqrt(n_eff)),
        "validation_mde_bp": ratio(2 * sd, math.sqrt(validation_n_eff)),
    }


def power_block(pack: Pack, ledger: Ledger, mask: Bools, monthly: bool) -> dict[str, Power]:
    """Measure target and strategy dispersion before estimating any mean P&L."""
    selected = mask & ledger.eligible
    dates = pack.dates[selected]
    years = ((dates[-1] - dates[0]).days + 1) / 365.25 if len(dates) else 0.0
    changes = pack.changes_bp()
    target_daily_bp = changes[selected]
    if monthly:
        # The outcome skips the previous month-end to first-mark interval.
        starts, _ = month_edges(pack.dates)
        changes[starts] = 0
    target = calendar_values(pack, changes, selected, monthly)
    strategy = calendar_values(pack, ledger.net_bp, selected, monthly)
    # Only complete trade observations estimate the independent trade dispersion.
    trade = np.array([t.net_bp.sum() for t in ledger.trades if selected[t.days].all()])
    lag = 1 if monthly else NW_LAG
    return {
        "target_per_day": power_estimate(target_daily_bp, years, NW_LAG),
        "net_per_day": power_estimate(ledger.net_bp[selected], years, NW_LAG),
        "target_per_period": power_estimate(target, years, lag),
        "net_per_period": power_estimate(strategy, years, lag),
        "net_per_trade": power_estimate(trade, years, 1),
    }


def year_window(dates: pd.DatetimeIndex, first: int, last: int) -> Bools:
    """Select dates in an inclusive UTC trade-date year window."""
    return np.asarray((dates.year >= first) & (dates.year <= last), dtype=bool)


class Performance(TypedDict):
    """Trade, clock, decision cost, and turnover aggregates for one window."""

    n_days: int
    n_periods: int
    n_trades: int
    n_partial_trades: int
    gross_total_bp: float
    net_total_bp: float
    stress_total_bp: float
    gross_bp_per_period: float | None
    net_bp_per_period: float | None
    stress_bp_per_period: float | None
    gross_bp_per_trade: float | None
    net_bp_per_trade: float | None
    stress_bp_per_trade: float | None
    gross_nw_t_daily: float | None
    net_nw_t_daily: float | None
    stress_nw_t_daily: float | None
    active_interval_days: int
    mean_pack_round_trip_bp: float | None
    mean_paid_cost_bp_per_trade: float | None
    gross_over_pack_round_trip: float | None
    gross_over_paid_cost: float | None
    contract_sides: int
    roll_contract_sides: int
    pack_turnover_one_way: float


def summarize(pack: Pack, ledger: Ledger, window: Bools, monthly: bool) -> Performance:
    """Compute rate-bp P&L and daily NW t on the eligible clock within the window."""
    mask = window & ledger.eligible
    gross, net, stress, round_trip, n_partial = trade_values(ledger, mask)
    daily_gross = ledger.gross_bp[mask]
    daily_net = ledger.net_bp[mask]
    daily_stress = ledger.stress_bp[mask]
    n_days = int(mask.sum())
    period_net = calendar_values(pack, ledger.net_bp, mask, monthly)
    n_periods = len(period_net)
    active = np.zeros(len(pack.dates), dtype=bool)
    for trade in ledger.trades:
        active[trade.order.entry + 1 : trade.order.exit + 1] = True
    leg_sides = int(ledger.order_sides[mask].sum())
    roll_sides = int(ledger.roll_sides[mask].sum())
    n_trades = len(net)
    gross_total = float(daily_gross.sum())
    paid = float((ledger.ticks_bp[mask] + ledger.fees_bp[mask]).sum())
    np.testing.assert_allclose(
        [gross_total, daily_net.sum(), daily_stress.sum()],
        [gross.sum(), net.sum(), stress.sum()],
        rtol=0,
        atol=1e-9,
    )
    return {
        "n_days": n_days,
        "n_periods": n_periods,
        "n_trades": n_trades,
        "n_partial_trades": n_partial,
        "gross_total_bp": gross_total,
        "net_total_bp": float(daily_net.sum()),
        "stress_total_bp": float(daily_stress.sum()),
        "gross_bp_per_period": ratio(gross_total, n_periods),
        "net_bp_per_period": average(period_net),
        "stress_bp_per_period": ratio(float(daily_stress.sum()), n_periods),
        "gross_bp_per_trade": average(gross),
        "net_bp_per_trade": average(net),
        "stress_bp_per_trade": average(stress),
        "gross_nw_t_daily": t_mean(daily_gross),
        "net_nw_t_daily": t_mean(daily_net),
        "stress_nw_t_daily": t_mean(daily_stress),
        "active_interval_days": int((active & mask).sum()),
        "mean_pack_round_trip_bp": average(round_trip),
        "mean_paid_cost_bp_per_trade": ratio(paid, n_trades),
        "gross_over_pack_round_trip": ratio(gross_total, float(round_trip.sum())),
        "gross_over_paid_cost": ratio(gross_total, paid),
        "contract_sides": leg_sides * pack.strip.spec.contracts_per_leg,
        "roll_contract_sides": roll_sides * pack.strip.spec.contracts_per_leg,
        "pack_turnover_one_way": leg_sides / pack.legs.shape[1],
    }


def concentration(pack: Pack, ledger: Ledger, mask: Bools) -> dict[str, object]:
    """Compute development or regime concentration and outlier-deleted daily statistics."""
    mask = mask & ledger.eligible
    daily = ledger.net_bp[mask]
    selected = [
        (t, float(t.net_bp[mask[t.days]].sum())) for t in ledger.trades if mask[t.days].any()
    ]
    ranked = sorted(selected, key=lambda item: item[1], reverse=True)
    total = float(daily.sum())
    best_day = float(daily.max()) if len(daily) else 0.0
    best_trade = ranked[0][1] if ranked else 0.0
    remove = math.ceil(0.01 * len(ranked))
    remaining = ledger.net_bp.copy()
    for trade, _ in ranked[:remove]:
        remaining[trade.days] -= trade.net_bp
    leave_year_out = {
        str(year): {"net_total_bp": float(kept.sum()), "net_nw_t_daily": t_mean(kept)}
        for year in np.unique(pack.dates.year[mask])
        if (kept := ledger.net_bp[mask & (pack.dates.year != year)]).size
    }
    return {
        "best_day_bp": best_day,
        "best_event_bp": best_trade,
        "best_day_share_of_net": ratio(best_day, total) if total > 0 else None,
        "best_event_share_of_net": ratio(best_trade, total) if total > 0 else None,
        "best_day_share_of_profitable_days": ratio(best_day, float(daily[daily > 0].sum())),
        "best_event_share_of_profitable_events": ratio(
            best_trade, sum(max(v, 0.0) for _, v in ranked)
        ),
        "without_best_1pct": {
            "trades_removed": remove,
            "net_total_bp": float(remaining[mask].sum()),
            "net_nw_t_daily": t_mean(remaining[mask]),
            "net_bp_per_remaining_trade": ratio(float(remaining[mask].sum()), len(ranked) - remove),
        },
        "leave_one_year_out": leave_year_out,
    }


def causal_components(packs: dict[str, Pack]) -> Floats:
    """Project today's GE changes onto PCA loadings fitted through yesterday's mark."""
    changes_bp = np.column_stack(
        [packs[name].changes_bp() for name in ("whites", "reds", "greens")]
    )
    factors = np.full((len(changes_bp), 2), np.nan)
    for i in range(61, len(changes_bp)):
        history = changes_bp[max(1, i - 252) : i]
        _, vectors = np.linalg.eigh(np.cov(history, rowvar=False))
        level = vectors[:, -1]
        slope = vectors[:, -2]
        factors[i] = (
            changes_bp[i] @ level * (1 if level.sum() >= 0 else -1),
            changes_bp[i] @ slope * (1 if slope[-1] >= slope[0] else -1),
        )
    return factors


def causal_residual(ledger: Ledger, factors: Floats) -> Floats:
    """Subtract level exposure estimated on the previous 60 to 252 eligible days."""
    net = ledger.net_bp
    level = factors[:, 0]
    valid = ledger.eligible & np.isfinite(level)
    residual = np.full(len(net), np.nan)
    for i in np.flatnonzero(valid):
        start = max(0, i - 252)
        history = valid[start:i]
        if history.sum() < 60:
            continue
        x = level[start:i][history]
        x -= x.mean()
        variance = x @ x
        if variance > 0:
            beta = (x @ net[start:i][history]) / variance
            residual[i] = net[i] - beta * level[i]
    return residual


def exposure(
    ledger: Ledger, mask: Bools, factors: Floats, residual: Floats
) -> dict[str, int | float | None]:
    """Report directional level/slope beta and the ex-ante level-residual P&L."""
    selected = mask & np.isfinite(residual)
    y = ledger.net_bp[selected]
    beta = np.full(3, np.nan)
    if len(y) > 2:
        regressors = np.column_stack((np.ones(len(y)), factors[selected]))
        beta = np.linalg.lstsq(regressors, y, rcond=None)[0]
    return {
        "matched_days": len(y),
        "level_beta": finite(float(beta[1])),
        "slope_beta": finite(float(beta[2])),
        "matched_net_bp_per_day": average(y),
        "matched_net_nw_t_daily": t_mean(y),
        "residual_net_bp_per_day": average(residual[selected]),
        "residual_net_nw_t_daily": t_mean(residual[selected]),
    }


def gate(
    summary: Performance, subperiods: list[Performance], validation_mde_bp: float | None
) -> dict[str, bool]:
    """Apply the four development pass conditions, with the last period required positive."""
    t = summary["net_nw_t_daily"]
    multiple = summary["gross_over_pack_round_trip"]
    net = summary["net_bp_per_trade"]
    return {
        "daily_net_nw_t_ge_2": t is not None and t >= 2.0,
        "positive_in_two_of_three": sum(s["net_total_bp"] > 0 for s in subperiods) >= 2,
        "positive_in_2016_18": subperiods[-1]["net_total_bp"] > 0,
        "gross_ge_three_pack_round_trips": multiple is not None and multiple >= 3.0,
        "validation_mde_le_development_net_per_trade": (
            validation_mde_bp is not None and net is not None and validation_mde_bp <= net
        ),
    }


def holm(t_values: dict[str, float | None]) -> dict[str, dict[str, float | None]]:
    """Adjust one-sided asymptotic NW p-values within one four-secondary family."""
    pvals = {
        name: math.erfc(t / math.sqrt(2)) / 2 if t is not None else 1.0
        for name, t in t_values.items()
    }
    result: dict[str, dict[str, float | None]] = {}
    running = 0.0
    for i, (name, p) in enumerate(sorted(pvals.items(), key=lambda pair: pair[1])):
        running = max(running, min(1.0, (len(pvals) - i) * p))
        result[name] = (
            {"p_one_sided": p, "p_holm": running}
            if t_values[name] is not None
            else {
                "p_one_sided": None,
                "p_holm": None,
            }
        )
    return result


def screen(variant: Variant, pack: Pack) -> Screen:
    """Run the fixed trade plan and the one-settlement-later entry diagnostic."""
    decisions = decide(variant, pack, pack.changes_nano())
    orders, eligible = plan_orders(variant, pack, decisions)
    ledger = book_trades(pack, orders, eligible)
    assert_reconciled(pack, ledger)
    delayed = tuple(
        Order(decision=o.decision, entry=o.entry + 1, exit=o.exit, side=o.side)
        for o in orders
        if o.entry + 1 < o.exit
    )
    return Screen(
        variant=variant, pack=pack, ledger=ledger, delayed=book_trades(pack, delayed, eligible)
    )


def impulse_paths(study: Screen) -> dict[str, dict[str, list[dict[str, int | float | None]]]]:
    """Return signed target paths around decisions and exits, with pointwise HAC bands."""
    pack = study.pack
    path_bp = pack.changes_bp().cumsum()
    year = pack.dates.year
    paths: dict[str, dict[str, list[dict[str, int | float | None]]]] = {}
    for label, relative in (("decision", np.arange(-20, 45)), ("exit", np.arange(-20, 23))):
        paths[label] = {}
        for first, last in REGIMES:
            trades = [
                t.order for t in study.ledger.trades if first <= year[t.order.decision] <= last
            ]
            events = np.array(
                [o.decision if label == "decision" else o.exit for o in trades], dtype=np.int64
            )
            sides = np.array([o.side for o in trades], dtype=np.int64)
            full = (events + relative[0] >= 0) & (events + relative[-1] < len(path_bp))
            events = events[full]
            moves = sides[full, None] * (
                path_bp[events[:, None] + relative] - path_bp[events, None]
            )
            rows: list[dict[str, int | float | None]] = []
            for step, x in zip(relative, moves.T, strict=True):
                mean = average(x)
                half = 0.0 if step == 0 and len(x) else 1.96 * nw_se(x, lag=3)
                rows.append(
                    {
                        "relative_session": int(step),
                        "n_events": len(x),
                        "mean_bp": mean,
                        "lower_bp": finite(mean - half) if mean is not None else None,
                        "upper_bp": finite(mean + half) if mean is not None else None,
                    }
                )
            paths[label][f"{first}-{last % 100:02d}"] = rows
    return paths


def write_figure(
    study: Screen, paths: dict[str, dict[str, list[dict[str, int | float | None]]]], path: Path
) -> None:
    """Write one publication-safe aggregate impulse figure for a primary variant."""
    figure = Figure(figsize=(9.4, 3.8), layout="constrained")
    FigureCanvasAgg(figure)
    title = study.variant.candidate_id.split("/")[0]
    figure.suptitle(f"{title} red pack · signed settlement path", fontweight="bold", fontsize=14)
    for i, (label, regimes) in enumerate(paths.items(), start=1):
        ax = figure.add_subplot(1, 2, i)
        ax.axhline(0, linewidth=0.8, color="#a6adb4")
        ax.axvline(0, linewidth=0.8, color="#a6adb4", linestyle="--")
        for (regime, rows), color in zip(regimes.items(), ("#265f8d", "#9f542c"), strict=True):
            x = [row["relative_session"] for row in rows]
            y = np.array([row["mean_bp"] for row in rows], dtype=float)
            low = np.array([row["lower_bp"] for row in rows], dtype=float)
            high = np.array([row["upper_bp"] for row in rows], dtype=float)
            ax.plot(x, y, color=color, label=f"{regime} ({rows[0]['n_events']})")
            ax.fill_between(x, low, high, color=color, alpha=0.14, linewidth=0)
        if label == "decision":
            ax.axvline(1, linewidth=0.8, color="#66788a", linestyle=":")
            ax.set_title("Decision and next-settlement entry")
            ax.set_ylabel("Mean signed move (rate bp)")
        else:
            ax.set_title("Trade exit")
        ax.set_xlabel(f"Marked sessions from {label}")
        ax.spines[["right", "top"]].set_visible(False)
        ax.legend(frameon=False, loc="best", fontsize=8)
    figure.savefig(path, dpi=160, metadata={"Software": "B13 STIR screen"})


class Window(TypedDict):
    """One variant's aggregates for one development time window."""

    performance: Performance
    long: Performance
    short: Performance
    later_entry: Performance
    power: dict[str, Power]
    concentration: dict[str, object]
    exposure: dict[str, int | float | None] | None


def windows(dates: pd.DatetimeIndex) -> dict[str, Bools]:
    """Enumerate the full development, year, sub-period, and regime cuts."""
    return {
        "full": np.ones(len(dates), dtype=bool),
        **{str(y): year_window(dates, y, y) for y in range(DEV_START.year, DEV_END.year + 1)},
        **{
            f"{first}-{last % 100:02d}": year_window(dates, first, last)
            for first, last in dict.fromkeys((*SUBPERIODS, *REGIMES))
        },
    }


def window_reports(study: Screen, components: Floats) -> dict[str, Window]:
    """Summarize every window and side, keeping the eligible settlement clock fixed."""
    v, p, ledger = study.variant, study.pack, study.ledger
    long = book_trades(
        p, tuple(t.order for t in ledger.trades if t.order.side == 1), ledger.eligible
    )
    short = book_trades(
        p, tuple(t.order for t in ledger.trades if t.order.side == -1), ledger.eligible
    )
    residual = causal_residual(ledger, components) if p.strip.spec == GE else None
    return {
        name: {
            "performance": summarize(p, ledger, mask, v.monthly),
            "long": summarize(p, long, mask, v.monthly),
            "short": summarize(p, short, mask, v.monthly),
            "later_entry": summarize(p, study.delayed, mask, v.monthly),
            "power": power_block(p, ledger, mask, v.monthly),
            "concentration": concentration(p, ledger, mask),
            "exposure": (
                exposure(ledger, mask, components, residual) if residual is not None else None
            ),
        }
        for name, mask in windows(p.dates).items()
    }


class Metric(TypedDict):
    """A named scalar in the aggregate gross-edge register."""

    metric: str
    value: float | None
    unit: str
    n_obs: int


class Trial(Metric):
    """One scalar in the L0 trials register."""

    candidate_id: str
    run_id: str
    sample: str
    cost_id: str
    code: str
    status: str
    note: str


def registered_metrics(report: Window, monthly: bool) -> list[Metric]:
    """Return P&L, turnover and power measures in their applicable sampling units."""
    s = report["performance"]
    days, periods, trades = s["n_days"], s["n_periods"], s["n_trades"]
    period = "month" if monthly else "day"
    trade_power = report["power"]["net_per_trade"]
    daily_power = report["power"]["net_per_day"]
    period_power = report["power"]["net_per_period"]
    scalars = (
        ("n", trades, "count", trades),
        ("gross_bp_per_trade", s["gross_bp_per_trade"], "bp", trades),
        ("net_bp_per_trade", s["net_bp_per_trade"], "bp", trades),
        ("stress_net_bp_per_trade", s["stress_bp_per_trade"], "bp", trades),
        (f"gross_bp_per_{period}", s["gross_bp_per_period"], "bp", periods),
        (f"net_bp_per_{period}", s["net_bp_per_period"], "bp", periods),
        (f"stress_net_bp_per_{period}", s["stress_bp_per_period"], "bp", periods),
        ("gross_nw_t", s["gross_nw_t_daily"], "t", days),
        ("nw_t", s["net_nw_t_daily"], "t", days),
        ("stress_nw_t", s["stress_nw_t_daily"], "t", days),
        ("gross_over_round_trip", s["gross_over_pack_round_trip"], "ratio", trades),
        ("mean_pack_round_trip_bp", s["mean_pack_round_trip_bp"], "bp", trades),
        ("mean_paid_cost_bp_per_trade", s["mean_paid_cost_bp_per_trade"], "bp", trades),
        ("turnover_contract_sides", s["contract_sides"], "count", days),
        ("roll_contract_sides", s["roll_contract_sides"], "count", days),
        ("sd_net_bp_per_day", daily_power["sd_bp"], "bp", days),
        (f"development_mde_bp_per_{period}", period_power["dev_mde_bp"], "bp", periods),
        (f"validation_mde_bp_per_{period}", period_power["validation_mde_bp"], "bp", periods),
        ("validation_mde_bp_per_trade", trade_power["validation_mde_bp"], "bp", trade_power["n"]),
    )
    return [
        {"metric": metric, "value": value, "unit": unit, "n_obs": n}
        for metric, value, unit, n in scalars
    ]


def trial_rows(
    reports: dict[str, dict[str, Window]],
    holm_families: dict[str, dict[str, dict[str, dict[str, float | None]]]],
    gates: dict[str, dict[str, bool]],
    code_hash: str,
) -> list[Trial]:
    """Write top-level scalar trial records with the canonical candidate and run IDs."""
    trials: list[Trial] = []
    for variant in VARIANTS:
        candidate = variant.candidate_id
        card = candidate.split("/")[0]
        for window, report in reports[candidate].items():
            days = report["performance"]["n_days"]
            scores = registered_metrics(report, variant.monthly)
            scores.extend(
                {"metric": name, "value": value, "unit": "probability", "n_obs": days}
                for name, value in holm_families[card][window].get(candidate, {}).items()
            )
            if window == "full" and "/H1/" in candidate:
                outcomes = {**gates[card], "all_pass": all(gates[card].values())}
                scores.extend(
                    {
                        "metric": f"rule_{name}",
                        "value": float(passed),
                        "unit": "pass",
                        "n_obs": days,
                    }
                    for name, passed in outcomes.items()
                )
            for score in scores:
                name = score["metric"]
                prefix = "sub" if "-" in window else "year"
                defined = score["value"] is not None
                note = f"{window} development cut. Daily Newey-West lag {NW_LAG}."
                trials.append(
                    {
                        **score,
                        "candidate_id": candidate,
                        "run_id": RUN_ID,
                        "sample": "development",
                        "metric": name if window == "full" else f"{prefix}_{window}_{name}",
                        "cost_id": COST_ID,
                        "code": code_hash,
                        "status": "ok" if defined else "failed",
                        "note": note if defined else f"{note} Undefined statistic for this cut.",
                    }
                )
    return trials


def red_shares(
    reports: dict[str, dict[str, Window]], card: str
) -> dict[str, dict[str, float | None]]:
    """Compare red contribution in an equal-DV01 sum of three same-rule tenor runs."""
    candidates = (f"{card}/H1/reds", f"{card}/Sa/whites", f"{card}/Sb/greens")
    out: dict[str, dict[str, float | None]] = {}
    for name in reports[candidates[0]]:
        stats = [reports[c][name]["performance"] for c in candidates]
        net = [s["net_total_bp"] for s in stats]
        gross = [s["gross_total_bp"] for s in stats]
        out[name] = {
            "red_signed_share_of_total_net": ratio(net[0], sum(net)),
            "red_share_of_absolute_net": ratio(abs(net[0]), sum(map(abs, net))),
            "red_signed_share_of_total_gross": ratio(gross[0], sum(gross)),
        }
    return out


def timing_summary(study: Screen) -> dict[str, int | float | None]:
    """Summarize date-based latency and the magnitudes checked by the P&L audit."""
    p = study.pack
    decision_ns = p.decision_ns
    elapsed_ns = p.first_fill_ns[1:] - decision_ns[:-1]
    return {
        "minimum_hours_from_required_receipt_to_next_mark_receipt": float(
            elapsed_ns.min() / pd.Timedelta(hours=1).value
        ),
        "decision_marks_available_next_utc_date": int(
            (decision_ns - p.dates.asi8 >= pd.Timedelta(days=1).value).sum()
        ),
        "maximum_absolute_pack_change_bp": float(np.abs(p.changes_bp()).max()),
        "maximum_hold_intervals": max(
            (t.order.exit - t.order.entry for t in study.ledger.trades), default=0
        ),
        "executed_rolls": int((study.ledger.roll_sides > 0).sum()),
    }


def main() -> None:
    """Run the development screen and write aggregate-only outputs beside this script."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strip", type=Path, help="STIR strip partition root")
    parser.add_argument("--power-only", action="store_true", help="print only coverage and power")
    args = parser.parse_args()
    rows = load_strip(args.strip)
    ge, zq = prepare_strip(rows, GE), prepare_strip(rows, ZQ)
    packs = {
        "whites": make_pack(ge, 1, 4),
        "reds": make_pack(ge, 5, 4),
        "greens": make_pack(ge, 9, 4),
        "zq4": make_pack(zq, 4, 1),
    }
    runs = {v.candidate_id: screen(v, packs[v.pack]) for v in VARIANTS}
    coverage = {s.spec.root: s.coverage for s in (ge, zq)}
    power = {
        key: {
            name: power_block(run.pack, run.ledger, mask, run.variant.monthly)
            for name, mask in windows(run.pack.dates).items()
            if name in {"full", "2016-18"}
        }
        for key, run in runs.items()
        if "/H1/" in key
    }
    power_preview = {"coverage": coverage, "power_before_means": power}
    print(json.dumps(power_preview, indent=2, allow_nan=False), flush=True)
    if args.power_only:
        return

    causal = assert_causal_settlements(packs)
    components = causal_components(packs)
    reports = {key: window_reports(run, components) for key, run in runs.items()}
    cards = ("STRD-1", "SIHV-1")
    decided = {
        card: gate(
            reports[f"{card}/H1/reds"]["full"]["performance"],
            [
                reports[f"{card}/H1/reds"][name]["performance"]
                for name in ("2010-12", "2013-15", "2016-18")
            ],
            power[f"{card}/H1/reds"]["full"]["net_per_trade"]["validation_mde_bp"],
        )
        for card in cards
    }
    holm_families = {
        card: {
            window: holm(
                {
                    key: entry[window]["performance"]["net_nw_t_daily"]
                    for key, entry in reports.items()
                    if key.startswith(f"{card}/S")
                }
            )
            for window in reports[f"{card}/H1/reds"]
        }
        for card in cards
    }
    out = Path(__file__).resolve().parent
    code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    impulses = {card: impulse_paths(runs[f"{card}/H1/reds"]) for card in cards}
    result = {
        "run_id": RUN_ID,
        "sample": "development",
        "trade_date_bounds": [DEV_START.isoformat(), DEV_END.isoformat()],
        "rate_bp_per_dv01_usd": DV01_USD,
        "cost_id": COST_ID,
        "code": code_hash,
        "daily_nw_lag": NW_LAG,
        "projected_validation_years": VALIDATION_YEARS,
        "coverage": coverage,
        "settlement_causality": causal,
        "clock_and_pack_checks": {key: timing_summary(run) for key, run in runs.items()},
        "power_before_means": power,
        "gates": decided,
        "pass_to_l1": {card: all(gates.values()) for card, gates in decided.items()},
        "variants": reports,
        "holm_secondaries_within_card_and_window": holm_families,
        "equal_dv01_three_tenor_red_shares": {card: red_shares(reports, card) for card in cards},
        "impulse_paths": impulses,
    }
    for card in cards:
        write_figure(
            runs[f"{card}/H1/reds"],
            impulses[card],
            out / f"impulse_{card.split('-')[0].lower()}.png",
        )
    (out / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    (out / "trials.jsonl").write_text(
        "".join(
            json.dumps(row, allow_nan=False) + "\n"
            for row in trial_rows(reports, holm_families, decided, code_hash)
        )
    )


if __name__ == "__main__":
    main()
