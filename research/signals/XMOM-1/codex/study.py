"""Run the registered XMOM-1 study with the holdout-free REB-1 extract."""

import csv
import importlib.util
import json
import math
import sys
import tomllib
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from itertools import islice, pairwise
from pathlib import Path
from types import ModuleType
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import xmom1
from ustalpha.units import spec

type FloatArray = npt.NDArray[np.float64]
type Rule = Literal["agreement", "equity", "long_only", "tsmom", "buy_hold"]
type Root = Literal["ZF", "ZN", "ES"]

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
BAR = pd.Timedelta(minutes=1)
PRICE_COLUMNS = ["open", "high", "low", "close"]
OPEN, CLOSE = 0, 3
SIGNAL_MINUTE, FILL_MINUTE = 14 * 60 + 55, 15 * 60
START = date(2010, 6, 7)
FIRST_DECISION_MONTH = date(2011, 6, 1)
DEVELOPMENT_END = date(2018, 12, 31)
EXTRACT_END = date(2023, 3, 17)
HOLDOUT = ("2023-03-20", "2026-11-20")
DURATION = {"ZF": 4.1, "ZN": 6.3}
DV01_USD = 1000 * desk_cost.DECISION_K
BP = 1e4
VOL_TARGET_BP = 20.0  # The monthly ZF yield volatility in pre-registration section 4.


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """A contract price in points and its UTC availability, addressed by bar row and field."""

    row: int
    field: int
    ts: pd.Timestamp
    contract: int


type ReadPrice = Callable[[Mark], float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    """Two marks on either side of a contract change, with a UTC splice time."""

    ts: pd.Timestamp
    day: date
    switch_day: date
    old: Mark | None
    new: Mark | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Bars for one root and the price-independent addresses of its required marks."""

    root: Root
    starts: pd.DatetimeIndex
    prices: FloatArray
    signals: dict[date, Mark]
    fills: dict[date, Mark]
    rolls: tuple[Roll, ...]
    roll_times: tuple[pd.Timestamp, ...]
    roll_by_day: dict[date, Roll]
    front_days: frozenset[date]

    def price(self, mark: Mark) -> float:
        """Read the price in contract points at the mark's availability time."""
        return float(self.prices[mark.row, mark.field])


@dataclass(frozen=True, slots=True, kw_only=True)
class ReturnPath:
    """Same-contract price pairs for one return and any interior dated-contract rolls."""

    legs: tuple[tuple[Mark, Mark], ...]
    rolls: tuple[Roll, ...]

    def evaluate(self, price: ReadPrice) -> float:
        """Compound same-contract price ratios over the path, as a decimal return."""
        return math.prod(price(b) / price(a) for a, b in self.legs) - 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Feature:
    """Trailing price return or trailing yield-bp volatility known at the UTC decision cut."""

    cut: pd.Timestamp
    paths: tuple[ReturnPath, ...] = ()
    issues: tuple[str, ...] = ()
    vol: bool = False

    def evaluate(self, price: ReadPrice) -> float | None:
        """Return the decimal trend or ZF volatility in yield bp, or None for missing data."""
        if self.issues:
            return None
        returns = [path.evaluate(price) for path in self.paths]
        return float(np.std(returns, ddof=1)) * BP / DURATION["ZF"] if self.vol else returns[0]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One fully specified registered trading rule."""

    name: str
    lookback: int = 12
    root: Literal["ZF", "ZN"] = "ZF"
    rule: Rule = "agreement"
    skip: int = 0
    weekly: bool = False
    scaled: bool = False


PRIMARY = (
    Variant(name="H1"),
    Variant(name="H1b", rule="equity"),
    Variant(name="H1c", rule="long_only"),
)
BENCHMARKS = (Variant(name="TSMOM", rule="tsmom"), Variant(name="Buy and hold", rule="buy_hold"))
SECONDARY = (
    *(Variant(name=f"{n}m agreement", lookback=n) for n in (1, 3, 6, 9, 24)),
    Variant(name="ZN agreement", root="ZN"),
    Variant(name="12-1m agreement", skip=1),
    Variant(name="Weekly agreement", weekly=True),
    Variant(name="Inverse-volatility agreement", scaled=True),
    Variant(name="3m equity only", lookback=3, rule="equity"),
)
N_TRIALS = 1 + len(SECONDARY)


@dataclass(frozen=True, slots=True, kw_only=True)
class Hold:
    """A causal position target with separate forward-path availability and exclusion reasons."""

    start: date
    end: date
    weight: float | None
    bond_sign: int | None
    es_sign: int | None
    path: ReturnPath | None
    issues: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Settlement:
    """Gross and net P&L in yield bp of the USD 3k DV01 unit and order accounting for a hold."""

    underlying: float
    gross_bp: float
    desk_net_bp: float
    stress_net_bp: float
    changes: int
    active_rolls: int
    order_equivalents: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Month:
    """One calendar decision month, with summed weekly P&L when applicable."""

    key: str
    holds: tuple[Hold, ...]
    settlements: tuple[Settlement, ...]
    issues: tuple[str, ...]

    @property
    def active(self) -> bool:
        """Whether the covered month has any nonzero holding risk."""
        return bool(self.settlements) and any(h.weight for h in self.holds)


class Metrics(TypedDict):
    """Performance of a monthly yield-bp P&L series."""

    mean_bp: float | None
    mean_bp_per_active_month: float | None
    nw_t: float | None
    nw_lag_months: int
    sharpe_annual: float | None
    hit_rate: float | None
    hit_rate_active: float | None
    usd_per_month: float | None
    usd_per_day: float | None


class WindowSummary(TypedDict):
    """Eligibility, execution and performance fields for one tested window."""

    scheduled_months: int
    months: int
    active_months: int
    long_months: int
    short_months: int
    flat_months: int
    exclusions: dict[str, tuple[str, ...]]
    scheduled_holds: int
    holds_with_complete_marks_and_signal: int
    position_changes: int
    open_position_rolls: int
    full_size_order_equivalents: float
    gross: Metrics
    desk_net: Metrics
    stress_net: Metrics
    concentration: dict[str, object]
    by_year: dict[str, object]


def clock(day: date, minute: int) -> pd.Timestamp:
    """Return the UTC timestamp for the requested minute since midnight in New York."""
    return pd.Timestamp(datetime.combine(day, time(*divmod(minute, 60)), tzinfo=NY)).tz_convert(UTC)


def schedules() -> tuple[tuple[date, ...], tuple[date, ...], tuple[date, ...], dict[str, object]]:
    """Build complete grids of weekday Treasury sessions and their calendar month/week ends."""
    s = xmom1.sessions()
    observed = pd.DatetimeIndex(s["session_date"], tz=UTC)
    if (
        observed.has_duplicates
        or observed.min().date() < START
        or observed.max().date() != EXTRACT_END
    ):
        msg = "Session calendar is duplicated or outside the registered extract bounds."
        raise ValueError(msg)
    sessions = observed[observed.day_of_week < 5].sort_values()
    # Calendar grouping uses local session DATE labels, not a conversion of UTC midnight to NY.
    labels = sessions.tz_localize(None)
    monthly_dates = pd.Series(sessions).groupby(labels.to_period("M")).last()
    weekly_dates = pd.Series(sessions).groupby(labels.to_period("W-FRI")).last()
    if not monthly_dates.index.equals(pd.period_range(START, EXTRACT_END, freq="M")):
        msg = "Missing calendar month in the Treasury schedule."
        raise ValueError(msg)
    return (
        tuple(sessions.date),
        tuple(monthly_dates.dt.date.iloc[:-1]),
        tuple(weekly_dates.dt.date),
        {
            "first_treasury_session": sessions.min().date().isoformat(),
            "last_treasury_session": EXTRACT_END.isoformat(),
            "weekend_session_stubs": [
                d.isoformat() for d in observed[observed.day_of_week >= 5].date
            ],
            "first_decision_month": FIRST_DECISION_MONTH.strftime("%Y-%m"),
        },
    )


def read_tape(root: Root, sessions: tuple[date, ...]) -> Tape:
    """Read exact-matched bar marks and identify every observed contract switch."""
    bars = xmom1.xbars_1m(root) if root == "ES" else xmom1.bars_1m(root)
    starts = pd.DatetimeIndex(bars["ts"])
    if str(starts.tz) != "UTC" or not starts.is_monotonic_increasing:
        msg = f"{root}: bars must be sorted on a UTC clock."
        raise ValueError(msg)
    dates = bars["session_date"].to_numpy()
    local = starts.tz_convert(NY)
    minute = local.hour * 60 + local.minute
    prices = bars[PRICE_COLUMNS].to_numpy(dtype=np.float64, copy=True)
    if (
        not len(starts)
        or min(dates) < START
        or max(dates) > EXTRACT_END
        or not np.array_equal(dates, local.date)
        or bars.duplicated(["ts", "instrument_id"]).any()
        or not (np.isfinite(prices) & (prices > 0)).all()
    ):
        msg = f"{root}: bars have invalid timestamps, prices or contract keys."
        raise ValueError(msg)
    contracts = bars["instrument_id"].to_numpy()
    front = np.ones(len(bars), dtype=bool) if root == "ES" else bars["is_front"].to_numpy(bool)

    def mark(row: int, field: int) -> Mark:
        ts = starts[row] + (BAR if field == CLOSE else pd.Timedelta(0))
        return Mark(row=row, field=field, ts=ts, contract=int(contracts[row]))

    daily = bars.loc[front, ["session_date", "instrument_id"]].assign(row=np.flatnonzero(front))
    first = daily.drop_duplicates("session_date", keep="first")
    last = daily.drop_duplicates("session_date", keep="last")
    if len(daily[["session_date", "instrument_id"]].drop_duplicates()) != len(first):
        msg = f"{root}: multiple selected contracts on one session."
        raise ValueError(msg)
    first_rows = {d: int(i) for d, i in zip(first["session_date"], first["row"], strict=True)}
    last_rows = {d: int(i) for d, i in zip(last["session_date"], last["row"], strict=True)}
    if root != "ES" and tuple(first_rows) != sessions:
        msg = f"{root}: missing weekday front contract; preceding-session rolls are unidentified."
        raise ValueError(msg)
    signals = {
        dates[i]: mark(int(i), CLOSE) for i in np.flatnonzero(front & (minute == SIGNAL_MINUTE - 1))
    }
    fills = {dates[i]: mark(int(i), OPEN) for i in np.flatnonzero(front & (minute == FILL_MINUTE))}
    all_fills = {
        (dates[i], int(contracts[i])): mark(int(i), OPEN)
        for i in np.flatnonzero(minute == FILL_MINUTE)
    }
    rolls = tuple(
        Roll(
            ts=starts[following_row] if root == "ES" else clock(day, FILL_MINUTE),
            day=day,
            switch_day=following,
            old=mark(last_rows[day], CLOSE) if root == "ES" else all_fills.get((day, old_id)),
            new=mark(following_row, OPEN) if root == "ES" else all_fills.get((day, new_id)),
        )
        for (day, old_row), (following, following_row) in pairwise(first_rows.items())
        if (old_id := int(contracts[old_row])) != (new_id := int(contracts[following_row]))
    )
    return Tape(
        root=root,
        starts=starts,
        prices=prices,
        signals=signals,
        fills=fills,
        rolls=rolls,
        roll_times=tuple(r.ts for r in rolls),
        roll_by_day={} if root == "ES" else {r.day: r for r in rolls},
        front_days=frozenset(first_rows),
    )


def return_path(
    tape: Tape, start: date, end: date, *, signal: bool
) -> tuple[ReturnPath | None, tuple[str, ...]]:
    """Plan a decimal return with exact clock endpoints and observable same-contract legs."""
    if signal:
        start_mark, end_mark = tape.signals.get(start), tape.signals.get(end)
        first, last = clock(start, SIGNAL_MINUTE), clock(end, SIGNAL_MINUTE)
        kind = "14:55 signal"
    else:
        # At a boundary roll, the ending hold uses the old contract and the new hold the new one.
        start_roll, end_roll = tape.roll_by_day.get(start), tape.roll_by_day.get(end)
        start_mark = start_roll.new if start_roll else tape.fills.get(start)
        end_mark = end_roll.old if end_roll else tape.fills.get(end)
        first, last = clock(start, FILL_MINUTE), clock(end, FILL_MINUTE)
        kind = "15:00 fill"
    lo = bisect_right(tape.roll_times, first)
    hi = bisect_right(tape.roll_times, last) if signal else bisect_left(tape.roll_times, last)
    rolls = tape.rolls[lo:hi]
    issues = [
        f"{tape.root} missing {kind} on {d}"
        for d, m in ((start, start_mark), (end, end_mark))
        if m is None
    ]
    issues.extend(
        f"{tape.root} missing paired 15:00 roll on {roll.day}"
        for roll in rolls
        if roll.old is None or roll.new is None
    )
    if issues:
        return None, tuple(issues)
    assert start_mark is not None
    assert end_mark is not None
    sources = (start_mark, *(r.new for r in rolls))
    targets = (*(r.old for r in rolls), end_mark)
    legs = tuple((a, b) for a, b in zip(sources, targets, strict=True) if a and b)
    assert len(legs) == len(rolls) + 1
    assert all(a.contract == b.contract and first <= a.ts <= b.ts <= last for a, b in legs)
    return ReturnPath(legs=legs, rolls=rolls), ()


def signal_feature(
    tape: Tape, grid: tuple[date, ...], i: int, variant: Variant, *, vol: bool = False
) -> Feature:
    """Plan a trailing calendar signal or 12-return volatility, using only 14:55 and roll marks."""
    cut = clock(grid[i], SIGNAL_MINUTE)
    if variant.weekly:
        anniversary = (pd.Timestamp(grid[i]) - pd.DateOffset(months=12)).date()
        begin = bisect_right(grid, anniversary) - 1
    else:
        begin = i - variant.lookback
    end = i - variant.skip
    if begin < 0:
        return Feature(cut=cut, issues=(f"{tape.root} insufficient lookback history",), vol=vol)
    pairs = pairwise(grid[begin : end + 1]) if vol else ((grid[begin], grid[end]),)
    segments = [return_path(tape, a, b, signal=True) for a, b in pairs]
    issues = tuple(dict.fromkeys(reason for _, reasons in segments for reason in reasons))
    paths = tuple(p for p, _ in segments if p is not None)
    return Feature(cut=cut, paths=paths, issues=issues, vol=vol)


def choose_weight(rule: Rule, bond: int | None, equity: int | None) -> int:
    """Map observed trailing signs to a signed position in decision-size units."""
    match rule:
        case "agreement":
            assert bond is not None
            assert equity is not None
            return bond if bond == -equity else 0
        case "equity":
            assert equity is not None
            return -equity
        case "long_only":
            assert equity is not None
            return int(equity < 0)
        case "tsmom":
            assert bond is not None
            return 1 if bond > 0 else -1
        case "buy_hold":
            return 1


def prepare_holds(
    variant: Variant,
    grid: tuple[date, ...],
    tape: Tape,
    equity: Tape,
    feature_checks: dict[Root, dict[tuple[date, int, int, bool, bool], Feature]],
    *,
    development_only: bool,
) -> tuple[Hold, ...]:
    """Form decisions and attach price paths, retaining all unavailable holds and reasons."""
    holds: list[Hold] = []
    for i, day in enumerate(grid):
        if day < FIRST_DECISION_MONTH or (development_only and day > DEVELOPMENT_END):
            continue
        end = grid[i + 1] if i + 1 < len(grid) else EXTRACT_END
        if day >= end:
            msg = "Decision grid has no strictly later registered exit."
            raise ValueError(msg)
        key = (day, variant.lookback, variant.skip, variant.weekly, False)
        needed = (
            *((tape,) if variant.rule in {"agreement", "tsmom"} else ()),
            *((equity,) if variant.rule in {"agreement", "equity", "long_only"} else ()),
        )
        for market in needed:
            if key not in feature_checks[market.root]:
                feature_checks[market.root][key] = signal_feature(market, grid, i, variant)
        features = {m.root: feature_checks[m.root][key] for m in needed}
        signs = {
            m.root: int(np.sign(value))
            if (value := features[m.root].evaluate(m.price)) is not None
            else None
            for m in needed
        }
        weight = 1.0
        extra: tuple[str, ...] = ()
        if variant.scaled:
            vol_key = (*key[:-1], True)
            vol = signal_feature(tape, grid, i, variant, vol=True)
            feature_checks[tape.root][vol_key] = vol
            realized_bp = vol.evaluate(tape.price)
            weight = (
                VOL_TARGET_BP / realized_bp if realized_bp and realized_bp > VOL_TARGET_BP else 1.0
            )
            extra = tuple(f"volatility: {reason}" for reason in vol.issues)
        bond_sign, es_sign = signs.get(tape.root), signs.get("ES")
        signal_issues = (*(e for f in features.values() for e in f.issues), *extra)
        target = None if signal_issues else weight * choose_weight(variant.rule, bond_sign, es_sign)
        path, path_issues = return_path(tape, day, end, signal=False)
        holds.append(
            Hold(
                start=day,
                end=end,
                weight=target,
                bond_sign=bond_sign,
                es_sign=es_sign,
                path=None if signal_issues else path,
                issues=tuple(dict.fromkeys((*path_issues, *signal_issues))),
            )
        )
    return tuple(holds)


def order_sides(before: float, after: float, roll: bool) -> tuple[float, float]:
    """Return closing and opening size in 3k DV01 units at one execution mark."""
    if roll or before * after <= 0:
        return abs(before), abs(after)
    return max(abs(before) - abs(after), 0.0), max(abs(after) - abs(before), 0.0)


def stress_order_bp(root: str, price_points: float) -> float:
    """Convert half the tick-plus-fee round trip to yield bp at this contract mark."""
    contract = spec(root)
    contract_dv01_usd = price_points * contract.point_usd * DURATION[root] / BP
    return (contract.tick_usd + 2.50) / (2 * contract_dv01_usd)


def settle(
    tape: Tape, holds: tuple[Hold, ...], desk_order_bp: float
) -> tuple[Settlement | None, ...]:
    """Book connected covered holds, rolling inventory and charging each physical order once."""
    measured = [h.weight if h.path is not None and h.weight is not None else 0.0 for h in holds]
    weights = [0.0, *measured, 0.0]
    out: list[Settlement | None] = []
    for i, h in enumerate(holds):
        if h.path is None:
            out.append(None)
            continue
        previous, weight, following = weights[i : i + 3]
        assert h.weight == weight
        start_roll = h.start in tape.roll_by_day
        end_roll = h.end in tape.roll_by_day
        opened = order_sides(previous, weight, start_roll)[1]
        closed = order_sides(weight, following, end_roll)[0]
        inside_rolls = h.path.rolls if weight != 0 else ()
        entries = [(h.path.legs[0][0], opened), (h.path.legs[-1][1], closed)]
        for roll in inside_rolls:
            assert roll.old is not None
            assert roll.new is not None
            entries.extend(((roll.old, abs(weight)), (roll.new, abs(weight))))
        order_equivalents = sum(qty for _, qty in entries)
        stress_bp = sum(qty * stress_order_bp(tape.root, tape.price(mark)) for mark, qty in entries)
        realized = h.path.evaluate(tape.price)
        gross_bp = weight * realized * BP / DURATION[tape.root]
        next_covered = i + 1 < len(holds) and holds[i + 1].path is not None
        out.append(
            Settlement(
                underlying=realized,
                gross_bp=gross_bp,
                desk_net_bp=gross_bp - order_equivalents * desk_order_bp,
                stress_net_bp=gross_bp - stress_bp,
                changes=int(previous != weight) + int(not next_covered and weight != 0),
                active_rolls=len(inside_rolls) + int(start_roll and previous != 0 and weight != 0),
                order_equivalents=order_equivalents,
            )
        )
    # Reconcile both order legs independently, including orders on the sample and gap boundaries.
    expected = sum(
        sum(order_sides(a, b, d in tape.roll_by_day))
        for (a, b), d in zip(
            pairwise(weights), [*(h.start for h in holds), holds[-1].end], strict=True
        )
    ) + 2 * sum(
        abs(weight) * len(h.path.rolls)
        for h, weight in zip(holds, measured, strict=True)
        if h.path is not None
    )
    assert math.isclose(sum(x.order_equivalents for x in out if x), expected, abs_tol=1e-12)
    assert all(a.end == b.start for a, b in pairwise(holds))
    return tuple(out)


def group_months(
    holds: tuple[Hold, ...], pnl: tuple[Settlement | None, ...], *, weekly: bool
) -> tuple[Month, ...]:
    """Sum disjoint weekly holds by decision month and account for every scheduled month."""
    grouped: dict[str, list[tuple[Hold, Settlement | None]]] = {}
    for hold, outcome in zip(holds, pnl, strict=True):
        grouped.setdefault(hold.start.strftime("%Y-%m"), []).append((hold, outcome))
    months: list[Month] = []
    for key, rows in grouped.items():
        issues = tuple(
            f"{h.start}: {reason}" if weekly else reason for h, _ in rows for reason in h.issues
        )
        covered = tuple(p for _, p in rows if p is not None)
        assert len(covered) == len(rows) or issues
        months.append(
            Month(
                key=key,
                holds=tuple(h for h, _ in rows),
                settlements=() if issues else covered,
                issues=issues,
            )
        )
    expected = pd.period_range(FIRST_DECISION_MONTH, holds[-1].start, freq="M").astype(str)
    assert tuple(grouped) == tuple(expected)
    return tuple(months)


def check_features(tape: Tape, features: Sequence[Feature]) -> dict[str, int]:
    """Perturb all future raw OHLC values at each feature cut, and test truncation on real marks."""
    by_cut: dict[pd.Timestamp, list[Feature]] = {}
    for feature in features:
        by_cut.setdefault(feature.cut, []).append(feature)
    corrupted = tape.prices.copy()
    rng = np.random.default_rng(109)
    open_limit = end_limit = len(corrupted)
    perturbations = 0
    for cut in sorted(by_cut, reverse=True):
        next_open = int(tape.starts.searchsorted(cut, side="right"))
        next_end = int(tape.starts.searchsorted(cut - BAR, side="right"))
        live = corrupted[next_open:open_limit, OPEN]
        live *= rng.uniform(1.25, 2.25, size=live.shape)
        completed = corrupted[next_end:end_limit, 1:]
        completed *= rng.uniform(1.25, 2.25, size=completed.shape)
        open_limit, end_limit = next_open, next_end
        perturbations += len(corrupted) - next_open + 3 * (len(corrupted) - next_end)
        assert [f.evaluate(tape.price) for f in by_cut[cut]] == [
            f.evaluate(lambda m: float(corrupted[m.row, m.field])) for f in by_cut[cut]
        ], f"{tape.root} signal changed at {cut}"

    refs = {m for f in features if not f.issues for p in f.paths for leg in p.legs for m in leg}
    ordered = sorted(refs, key=lambda m: (m.ts, m.row, m.field))
    positions = {m: i for i, m in enumerate(ordered)}
    compact = pd.DataFrame(
        {"price_points": [tape.price(m) for m in ordered]},
        index=pd.DatetimeIndex([m.ts for m in ordered]),
    )
    queries = sorted(features, key=lambda f: f.cut)

    def factors(observed: pd.DataFrame) -> pd.Series:
        values = observed["price_points"].to_numpy(np.float64)
        available = [f for f in queries if f.cut <= observed.index[-1]]
        return pd.Series(
            [f.evaluate(lambda m: float(values[positions[m]])) for f in available],
            index=pd.DatetimeIndex([f.cut for f in available]),
            dtype=float,
        )

    assert_causal(factors, compact)
    return {
        "cutoffs": len(by_cut),
        "feature_evaluations": len(features),
        "future_ohlc_values_corrupted_over_cutoffs": int(perturbations),
        "compact_tape_corruption_and_truncation_cuts": 5,
    }


def load_toolkit() -> ModuleType:
    """Load the repo's tested Bartlett, Sharpe and multiple-testing implementation."""
    path = REPO / ".claude/skills/quant-alpha-research/scripts/qar.py"
    module_spec = importlib.util.spec_from_file_location("xmom1_qar", path)
    if module_spec is None or module_spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    return module


def finite(value: float) -> float | None:
    """Map undefined statistics to a JSON null."""
    return float(value) if math.isfinite(value) else None


def monthly_nw(series: FloatArray, qar: ModuleType) -> tuple[float | None, int]:
    """Estimate the NW t of monthly P&L, preserving excluded calendar lag slots."""
    observed = np.isfinite(series)
    n = int(observed.sum())
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    if n < 3:
        return None, lag
    mean_bp = float(series[observed].mean())
    scores = np.where(observed, series - mean_bp, 0.0)
    # The toolkit divides the Bartlett score sum by grid length. Rescale by the observed n.
    lrv = float(qar.long_run_var(scores, lag)) * len(series) / n
    return (finite(mean_bp / math.sqrt(lrv / n)) if lrv > 0 else None), lag


def vector(
    months: Sequence[Month], outcome: Literal["gross_bp", "desk_net_bp", "stress_net_bp"]
) -> FloatArray:
    """Collect monthly yield-bp P&L, using NaN for explicitly excluded months."""
    return np.asarray(
        [
            sum(getattr(p, outcome) for p in m.settlements) if m.settlements else np.nan
            for m in months
        ],
        dtype=np.float64,
    )


def performance(series: FloatArray, active: npt.NDArray[np.bool_], qar: ModuleType) -> Metrics:
    """Estimate returns, monthly t, annualised Sharpe and hit rates on covered months."""
    valid = series[np.isfinite(series)]
    active_returns = series[active]
    mean_bp = float(valid.mean()) if len(valid) else None
    nw_t, lag = monthly_nw(series, qar)
    return {
        "mean_bp": mean_bp,
        "mean_bp_per_active_month": float(active_returns.mean()) if len(active_returns) else None,
        "nw_t": nw_t,
        "nw_lag_months": lag,
        "sharpe_annual": finite(qar.sharpe(valid, 12)["sr_annual"]),
        "hit_rate": float((valid > 0).mean()) if len(valid) else None,
        "hit_rate_active": float((active_returns > 0).mean()) if len(active_returns) else None,
        "usd_per_month": mean_bp * DV01_USD if mean_bp is not None else None,
        "usd_per_day": mean_bp * DV01_USD / 21 if mean_bp is not None else None,
    }


def concentration(
    months: Sequence[Month], series: FloatArray, qar: ModuleType
) -> dict[str, object]:
    """Compute best/worst calendar months and leave-one-out desk-net diagnostics."""
    included = np.flatnonzero(np.isfinite(series))
    if not len(included):
        return {"best": None, "worst": None, "leave_one_out_t_range": None}
    best, worst = int(np.nanargmax(series)), int(np.nanargmin(series))
    exclusions = np.broadcast_to(series, (len(included), len(series))).copy()
    exclusions[np.arange(len(included)), included] = np.nan
    t_values = [t for v in exclusions if (t := monthly_nw(v, qar)[0]) is not None]

    def impact(i: int) -> dict[str, object]:
        other = series[included[included != i]]
        return {
            "month": months[i].key,
            "net_bp": float(series[i]),
            "mean_without_bp": float(other.mean()) if len(other) else None,
        }

    return {
        "best": impact(best),
        "worst": impact(worst),
        "leave_one_out_t_range": [min(t_values), max(t_values)] if t_values else None,
    }


def yearly(
    months: Sequence[Month], gross: FloatArray, net: FloatArray, stress: FloatArray
) -> dict[str, object]:
    """Report coverage and mean monthly yield bp by decision year."""
    years = np.asarray([m.key[:4] for m in months])
    active = np.asarray([m.active for m in months])
    return {
        year: {
            "scheduled": int(yr.sum()),
            "months": int(covered.sum()),
            "active_months": int((covered & active).sum()),
            **{
                field: float(values[covered].mean()) if covered.any() else None
                for field, values in (("gross_bp", gross), ("net_bp", net), ("stress_bp", stress))
            },
        }
        for year in dict.fromkeys(years.tolist())
        if (yr := years == year).any()
        for covered in (yr & np.isfinite(net),)
    }


def summary(months: tuple[Month, ...], qar: ModuleType) -> WindowSummary:
    """Summarise one strategy within one decision window, with complete eligibility accounting."""
    gross, net, stress = (vector(months, k) for k in ("gross_bp", "desk_net_bp", "stress_net_bp"))
    active = np.asarray([m.active for m in months], dtype=bool)
    outcomes = [p for m in months for p in m.settlements]
    eligible = int(np.isfinite(net).sum())
    long_months = sum(
        any(h.weight is not None and h.weight > 0 for h in m.holds) for m in months if m.settlements
    )
    short_months = sum(
        any(h.weight is not None and h.weight < 0 for h in m.holds) for m in months if m.settlements
    )
    active_months = int(active.sum())
    flat = eligible - active_months
    exclusions = {m.key: m.issues for m in months if m.issues}
    assert len(months) == active_months + flat + len(exclusions)
    assert all(p.desk_net_bp <= p.gross_bp and p.stress_net_bp <= p.gross_bp for p in outcomes)
    return {
        "scheduled_months": len(months),
        "months": eligible,
        "active_months": active_months,
        "long_months": long_months,
        "short_months": short_months,
        "flat_months": flat,
        "exclusions": exclusions,
        "scheduled_holds": sum(len(m.holds) for m in months),
        "holds_with_complete_marks_and_signal": sum(
            h.path is not None for m in months for h in m.holds
        ),
        "position_changes": sum(p.changes for p in outcomes),
        "open_position_rolls": sum(p.active_rolls for p in outcomes),
        "full_size_order_equivalents": sum(p.order_equivalents for p in outcomes),
        "gross": performance(gross, active, qar),
        "desk_net": performance(net, active, qar),
        "stress_net": performance(stress, active, qar),
        "concentration": concentration(months, net, qar),
        "by_year": yearly(months, gross, net, stress),
    }


def regimes(months: Sequence[Month]) -> dict[str, object]:
    """Report forward ZF price returns from H1's eligible calendar holds by trailing signs."""
    observed = [(m.holds[0], m.settlements[0].underlying) for m in months if m.settlements]
    cells = {
        f"ZF {b:+d}, ES {e:+d}": [r for h, r in observed if h.bond_sign == b and h.es_sign == e]
        for b, e in ((1, -1), (-1, 1), (1, 1), (-1, -1))
    }
    zero = sum(h.bond_sign == 0 or h.es_sign == 0 for h, _ in observed)
    assert sum(map(len, cells.values())) + zero == len(observed)
    return {
        **{
            cell: {
                "months": len(values),
                "mean_zf_forward_return_pct": 100 * float(np.mean(values)) if values else None,
                "mean_zf_forward_price_pnl_bp": BP / DURATION["ZF"] * float(np.mean(values))
                if values
                else None,
            }
            for cell, values in cells.items()
        },
        "zero_sign_months": zero,
    }


def window(months: tuple[Month, ...], *, development: bool) -> tuple[Month, ...]:
    """Assign holds wholly by their decision date, even when settlement crosses a boundary."""
    return tuple(m for m in months if (m.holds[0].start <= DEVELOPMENT_END) == development)


def comparison(
    h1: tuple[Month, ...], tsmom: tuple[Month, ...], qar: ModuleType
) -> dict[str, object]:
    """Compare monthly strategy P&L on the common covered months at the identical clock."""
    assert [m.key for m in h1] == [m.key for m in tsmom]
    gross, net, stress = (
        vector(h1, k) - vector(tsmom, k) for k in ("gross_bp", "desk_net_bp", "stress_net_bp")
    )
    paired = np.isfinite(net)
    return {
        "paired_months": int(paired.sum()),
        "gross": performance(gross, paired, qar),
        "desk_net": performance(net, paired, qar),
        "stress_net": performance(stress, paired, qar),
        "concentration": concentration(h1, net, qar),
        "by_year": yearly(h1, gross, net, stress),
    }


def eom1_trades() -> dict[str, float]:
    """Read published EOM-1 ZN net returns only through February 2023, keyed by exit month."""
    base = REPO / "research/signals/EOM-1"
    with (base / "claude/events_zn.csv").open(newline="") as file:
        eom_bp = {r["month"]: float(r["net_bp"]) for r in csv.DictReader(file) if r["net_bp"]}
    # The next study window starts July 2022. XMOM-1's March stub predates EOM-1's March exit.
    with (base / "holdout_eom1_months_ZN.csv").open(newline="") as file:
        early = {
            r["month"]: float(r["net_pbps"]) / DURATION["ZN"]
            for r in islice(csv.DictReader(file), 8)
        }
    assert tuple(early) == tuple(pd.period_range("2022-07", "2023-02", freq="M").astype(str))
    return eom_bp | early


def correlate(net: FloatArray, other: FloatArray) -> dict[str, float | int | None]:
    """Pearson correlation and pair count on the common finite monthly observations."""
    keep = np.isfinite(net) & np.isfinite(other)
    x, y = net[keep], other[keep]
    r = float(np.corrcoef(x, y)[0, 1]) if len(x) >= 3 and np.std(x) > 0 and np.std(y) > 0 else None
    return {"paired_months": int(keep.sum()), "r": r}


def correlations(
    months: tuple[Month, ...], tsmom: tuple[Month, ...], eom_bp: dict[str, float]
) -> dict[str, object]:
    """Relate registered monthly P&L to TSMOM, cash-yield proxy and realized EOM-1 net."""
    net = vector(months, "desk_net_bp")
    yield_proxy_bp = np.asarray(
        [
            -m.settlements[0].underlying * BP / DURATION["ZF"] if m.settlements else np.nan
            for m in months
        ]
    )
    eom = np.asarray([eom_bp.get(m.holds[0].end.strftime("%Y-%m"), np.nan) for m in months])
    return {
        "tsmom_net": correlate(net, vector(tsmom, "desk_net_bp")),
        "cash_5y_yield_change": {"r": None, "paired_months": 0, "reason": "Cash yields absent."},
        "zf_implied_yield_change_proxy": correlate(net, yield_proxy_bp),
        "eom1_zn_net_by_exit_month": correlate(net, eom),
    }


def gates(development: Metrics, validation: Metrics) -> dict[str, object]:
    """Apply the registered H1/H1b/H1c kill criteria, leaving holdout execution to the owner."""
    dev, t, val = development["mean_bp"], development["nw_t"], validation["mean_bp"]
    if (dev is not None and dev <= 0) or (t is not None and t < 1.5):
        first = "fail"
    else:
        first = "unavailable" if dev is None or t is None else "pass"
    second = "unavailable" if val is None else "pass" if val > 0 else "fail"
    if "fail" in (first, second):
        verdict = "reject"
    elif "unavailable" in (first, second):
        verdict = "insufficient_data"
    else:
        verdict = "eligible_for_owner_holdout"
    return {
        "development": {
            "criterion": "net > 0 and NW t >= 1.5",
            "net_bp": dev,
            "nw_t": t,
            "status": first,
        },
        "validation": {"criterion": "net > 0", "net_bp": val, "status": second},
        "holdout": {
            "criterion": "net > 0, with NW t >= 1.0 for validated and lower t for watch",
            "status": "awaiting_owner"
            if verdict == "eligible_for_owner_holdout"
            else "not_reached",
        },
        "verdict": verdict,
    }


def monthly_audit(all_months: dict[str, tuple[Month, ...]]) -> list[dict[str, object]]:
    """Export only dates, positions, signal signs and derived returns for the monthly rules."""
    rows: list[dict[str, object]] = []
    for cohort in zip(*(all_months[v.name] for v in (*PRIMARY, *BENCHMARKS)), strict=True):
        h1 = cohort[0].holds[0]
        rows.append(
            {
                "decision_date": h1.start.isoformat(),
                "exit_date": h1.end.isoformat(),
                "zf_signal_sign": h1.bond_sign,
                "es_signal_sign": h1.es_sign,
                "forecast_positions": {
                    v.name: m.holds[0].weight
                    for v, m in zip((*PRIMARY, *BENCHMARKS), cohort, strict=True)
                },
                **{
                    v.name: {
                        "position": m.holds[0].weight,
                        "gross_bp": m.settlements[0].gross_bp,
                        "desk_net_bp": m.settlements[0].desk_net_bp,
                        "stress_net_bp": m.settlements[0].stress_net_bp,
                    }
                    if m.settlements
                    else None
                    for v, m in zip((*PRIMARY, *BENCHMARKS), cohort, strict=True)
                },
            }
        )
    return rows


def data_audit(tape: Tape, monthly: Sequence[date], sessions: Sequence[date]) -> dict[str, object]:
    """Export clock coverage and roll exceptions without any market price levels."""
    return {
        "bars": len(tape.starts),
        "front_sessions": len(tape.front_days),
        "treasury_sessions_without_front": sorted(
            d.isoformat() for d in set(sessions).difference(tape.front_days)
        ),
        "front_sessions_outside_treasury_calendar": sorted(
            d.isoformat() for d in tape.front_days.difference(sessions)
        ),
        "monthly_missing_signal_dates": [d.isoformat() for d in monthly if d not in tape.signals],
        "monthly_missing_fill_dates": [d.isoformat() for d in monthly if d not in tape.fills],
        "switches": len(tape.rolls),
        "missing_rolls": [
            {
                "prior_session": r.day.isoformat(),
                "switch_session": r.switch_day.isoformat(),
                "old_available": r.old is not None,
                "new_available": r.new is not None,
            }
            for r in tape.rolls
            if r.old is None or r.new is None
        ],
        "es_largest_switch_gap_hours": max(
            (
                (r.new.ts - r.old.ts).total_seconds() / 3600
                for r in tape.rolls
                if r.new is not None and r.old is not None
            ),
            default=None,
        )
        if tape.root == "ES"
        else None,
    }


def known_answers(qar: ModuleType) -> None:
    """Check roll clock equality, gap-free compounding, orders and calendar HAC on toy inputs."""
    a, b, c = date(2017, 1, 30), date(2017, 1, 31), date(2017, 2, 28)
    marks = tuple(
        Mark(row=i, field=OPEN, ts=clock(day, minute), contract=contract)
        for i, (day, minute, contract) in enumerate(
            (
                (a, SIGNAL_MINUTE, 1),
                (a, FILL_MINUTE, 1),
                (b, SIGNAL_MINUTE, 1),
                (b, FILL_MINUTE, 1),
                (b, FILL_MINUTE, 2),
                (c, SIGNAL_MINUTE, 2),
                (c, FILL_MINUTE, 2),
            )
        )
    )
    r = Roll(ts=marks[3].ts, day=b, switch_day=date(2017, 2, 1), old=marks[3], new=marks[4])
    tape = Tape(
        root="ZF",
        starts=pd.DatetimeIndex([m.ts for m in marks]),
        prices=np.asarray([[x] for x in (100, 100, 101, 102, 200, 198, 198)], dtype=float),
        signals={a: marks[0], b: marks[2], c: marks[5]},
        fills={a: marks[1], b: marks[3], c: marks[6]},
        rolls=(r,),
        roll_times=(r.ts,),
        roll_by_day={b: r},
        front_days=frozenset((a, b, c)),
    )
    pre, _ = return_path(tape, a, b, signal=True)
    chained, _ = return_path(tape, a, c, signal=False)
    assert pre is not None
    assert chained is not None
    assert pre.legs[-1][1].ts == clock(b, SIGNAL_MINUTE)
    assert math.isclose(pre.evaluate(tape.price), 0.01)
    assert math.isclose(chained.evaluate(tape.price), 1.02 * 0.99 - 1)
    holds = tuple(
        Hold(
            start=s,
            end=e,
            weight=w,
            bond_sign=w,
            es_sign=-w,
            path=return_path(tape, s, e, signal=False)[0],
            issues=(),
        )
        for s, e, w in ((a, b, 1), (b, c, -1))
    )
    first, second = settle(tape, holds, 0.25)
    assert first is not None
    assert second is not None
    assert first.order_equivalents == second.order_equivalents == 2
    assert second.active_rolls == 1
    assert math.isclose(first.desk_net_bp, first.gross_bp - 0.5)
    assert math.isclose(second.gross_bp, 0.01 * BP / DURATION["ZF"])
    assert order_sides(1, 1, False) == (0, 0)
    assert order_sides(1, 1, True) == (1, 1)
    assert order_sides(1, 0, False) == (1, 0)
    assert order_sides(0, -1, False) == (0, 1)
    assert order_sides(-1, -0.25, False) == (0.75, 0)
    v = np.asarray([1.0, 2.0, 3.0, -1.0, 5.0])
    t, lag = monthly_nw(v, qar)
    assert t is not None
    assert math.isclose(t, qar.nw_t_mean(v, lags=lag))
    # The first and last score are three calendar slots apart, outside lag two.
    t_gap, _ = monthly_nw(np.asarray([1.0, np.nan, 2.0, 3.0]), qar)
    assert t_gap is not None
    assert math.isclose(t_gap, 2 / math.sqrt(2 / 9))


def main() -> None:
    """Verify the exact study extract, replay registered rules and write public artifacts."""
    qar = load_toolkit()
    known_answers(qar)
    windows = tomllib.loads((REPO / "configs/holdouts.toml").read_text())["xmom1"]
    manifest = xmom1.manifest()
    for key, expected in (
        ("development", (START.isoformat(), DEVELOPMENT_END.isoformat())),
        ("validation", ("2019-01-01", EXTRACT_END.isoformat())),
        ("holdout", HOLDOUT),
    ):
        assert tuple(windows[key]) == tuple(manifest["windows"][key]) == expected
    assert manifest["study"] == "REB-1"
    sessions, monthly, weekly, calendar = schedules()
    rates = {r: read_tape(r, sessions) for r in ("ZF", "ZN")}
    equity = read_tape("ES", sessions)
    tapes = {**rates, "ES": equity}
    for root, tape in tapes.items():
        table = "xbars_1m" if root == "ES" else "bars_1m"
        assert len(tape.starts) == manifest["counts"][f"{table}/{root}"]
    assert EXTRACT_END in rates["ZF"].fills
    models = desk_cost.load(xmom1.study_dir() / "desk_cost.toml")
    if any(models[r].dv01_max_k < desk_cost.DECISION_K for r in rates):
        msg = "Decision size is outside a required fitted desk cost range."
        raise ValueError(msg)
    checks: dict[Root, dict[tuple[date, int, int, bool, bool], Feature]] = {
        "ZF": {},
        "ZN": {},
        "ES": {},
    }
    all_months = {
        v.name: group_months(
            holds := prepare_holds(
                v,
                weekly if v.weekly else monthly,
                rates[v.root],
                equity,
                checks,
                development_only=v in SECONDARY,
            ),
            settle(rates[v.root], holds, models[v.root].order_cost_bp(desk_cost.DECISION_K)),
            weekly=v.weekly,
        )
        for v in (*PRIMARY, *BENCHMARKS, *SECONDARY)
    }
    causality = {
        root: check_features(tapes[root], tuple(fs.values())) for root, fs in checks.items()
    }
    dev = {name: window(months, development=True) for name, months in all_months.items()}
    val = {v.name: window(all_months[v.name], development=False) for v in (*PRIMARY, *BENCHMARKS)}
    trials = (PRIMARY[0], *SECONDARY)
    trial_sharpes = [float(qar.sharpe(vector(dev[v.name], "desk_net_bp"), 1)["sr"]) for v in trials]
    observed_trial_sharpes = [s for s in trial_sharpes if math.isfinite(s)]
    trial_std = (
        float(np.std(observed_trial_sharpes, ddof=1)) if len(observed_trial_sharpes) >= 2 else None
    )

    def dsr(months: tuple[Month, ...]) -> dict[str, float | None]:
        out = qar.dsr(vector(months, "desk_net_bp"), N_TRIALS, trial_std)
        return {key: finite(out[key]) for key in ("dsr", "psr0", "sr0", "sr_trials_std")}

    eom_bp = eom1_trades()
    primary_summary = {
        v.name: {
            tag: summary(sample[v.name], qar)
            for tag, sample in (("development", dev), ("validation", val))
        }
        for v in PRIMARY
    }
    primary = {
        v.name: {
            tag: {
                **primary_summary[v.name][tag],
                "correlations": correlations(sample[v.name], sample["TSMOM"], eom_bp),
                "deflated_sharpe": dsr(sample[v.name]),
            }
            for tag, sample in (("development", dev), ("validation", val))
        }
        for v in PRIMARY
    }
    secondaries = [summary(dev[v.name], qar) for v in SECONDARY]
    raw_p = [
        float(norm.sf(t))
        if (t := monthly_nw(vector(dev[v.name], "desk_net_bp"), qar)[0]) is not None
        else None
        for v in SECONDARY
    ]
    holm_p = qar.adjust_pvalues([p if p is not None else 1.0 for p in raw_p], method="holm")
    verdicts = {
        v.name: gates(
            primary_summary[v.name]["development"]["desk_net"],
            primary_summary[v.name]["validation"]["desk_net"],
        )
        for v in PRIMARY
    }
    result = {
        "signal": "XMOM-1",
        "decision_hypothesis": "H1",
        "verdict": verdicts["H1"]["verdict"],
        "windows": {k: windows[k] for k in ("development", "validation", "holdout")},
        "short_final_hold": {
            "decision_date": monthly[-1].isoformat(),
            "exit_date": EXTRACT_END.isoformat(),
        },
        "dv01_usd": DV01_USD,
        "n_variants_evaluated": N_TRIALS,
        "n_secondary_tests": len(SECONDARY),
        "deflated_sharpe_trial_basis": {
            "trials": [v.name for v in trials],
            "development_monthly_sharpe_sd": trial_std,
            "defined_development_sharpes": len(observed_trial_sharpes),
        },
        "calendar": calendar,
        "data": {r: data_audit(tape, monthly, sessions) for r, tape in tapes.items()},
        "causality": causality,
        "known_answer_checks": "pass",
        **primary,
        "benchmarks": {
            v.name: {
                tag: summary(sample[v.name], qar)
                for tag, sample in (("development", dev), ("validation", val))
            }
            for v in BENCHMARKS
        },
        "h1_minus_tsmom": {
            tag: comparison(sample["H1"], sample["TSMOM"], qar)
            for tag, sample in (("development", dev), ("validation", val))
        },
        "regime_table": {"development": regimes(dev["H1"]), "validation": regimes(val["H1"])},
        "secondary_tests": [
            {
                "id": i,
                "name": v.name,
                "root": v.root,
                "lookback_months": v.lookback,
                "p_one_sided": p,
                "p_holm_one_sided": float(adjusted),
                "deflated_sharpe": dsr(dev[v.name]),
                **s,
            }
            for i, (v, s, p, adjusted) in enumerate(
                zip(SECONDARY, secondaries, raw_p, holm_p, strict=True), 1
            )
        ],
        "kill_criteria": verdicts,
        "monthly": monthly_audit(all_months),
    }
    (HERE / "results.json").write_text(json.dumps(result, allow_nan=False, indent=2) + "\n")
    write_trials(trials, dev, verdicts, qar)


def write_trials(
    trials: tuple[Variant, ...],
    dev: dict[str, tuple[Month, ...]],
    verdicts: dict[str, dict[str, object]],
    qar: ModuleType,
) -> None:
    """Write the scoped trial ledger in the repository's central ledger schema for review."""
    with (HERE / "trials.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(
            (
                "date",
                "signal",
                "version",
                "params",
                "target",
                "h",
                "ic",
                "ic_t",
                "net_bp_per_trade",
                "sharpe",
                "n_obs",
                "gate_reached",
                "decision",
                "notes",
            )
        )
        for v in trials:
            v_months = dev[v.name]
            net = vector(v_months, "desk_net_bp")
            stats = performance(net, np.asarray([m.active for m in v_months], dtype=bool), qar)
            writer.writerow(
                (
                    "2026-12-03",
                    "XMOM-1",
                    "v1",
                    v.name,
                    f"{v.root} position P&L in yield bp",
                    "1 week" if v.weekly else "1 month",
                    "",
                    "",
                    stats["mean_bp_per_active_month"],
                    stats["sharpe_annual"],
                    int(np.isfinite(net).sum()),
                    "validation" if v.name == "H1" else "development",
                    verdicts["H1"]["verdict"] if v.name == "H1" else "secondary",
                    f"Per-active-month net. Per-eligible-month net {stats['mean_bp']}. "
                    f"NW t {stats['nw_t']}.",
                )
            )


if __name__ == "__main__":
    main()
