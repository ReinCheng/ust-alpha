"""Replay the registered MMOM-1 development and validation holds on the frozen extract.

Run with USTALPHA_DATA_DIR pointing to the pre-2023 extract and `uv run --locked python`
from the repo root. Output files are written beside this script.
"""

import csv
import importlib.util
import json
import math
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from typing import Protocol, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import statsmodels.api as sm
from numpy.typing import NDArray
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.data import gsw as curve_math
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import mmom1

type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]
type Bools = NDArray[np.bool_]
type JsonValue = str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
type Json = dict[str, JsonValue]
type Contract = tuple[int, str]

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[3]
NY = ZoneInfo("America/New_York")
ROOTS = mmom1.ROOTS
DURATION = np.array([1.9, 4.1, 6.3, 13.5, 18.5])
MATURITY_YEARS = (1.9, 4.2, 7.0, 17.0, 25.0)
POINT_USD = (2_000.0, 1_000.0, 1_000.0, 1_000.0, 1_000.0)
UNIT_DV01_USD = 3_000
CUT = pd.Timestamp("2023-01-01", tz="UTC")
DEV_END = pd.Timestamp("2018-12-31", tz="UTC")
WINDOWS = ("development", "validation")
EXPECTED_HOLDS = (90, 48)
RUN_ID = "codex-r1-20261205"
MARK_KEY = ["session_date", "instrument_id", "symbol"]
GSW_PARAMETERS = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
VARIANTS = (
    "H1/base",
    "S1/lookback1",
    "S2/lookback6-1",
    "S3/no-ub",
    "S4/duration-adjusted-rank",
    "S5/ex-fomc",
    "S6/top-bottom",
)
BENCHMARKS = (
    "B/static-basket",
    "B/equal-weight-level",
    "B/carry-basket",
    "B/hlw1",
    "B/carry1",
    "B/tsm1",
    "B/static-flattener",
    "B/static-fly",
)
FLATTENER = np.array([-1.0, 0.0, 1.0, 0.0, 0.0])
FLY = np.array([-0.5, 1.0, -0.5, 0.0, 0.0])


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """One root's C1 marks in points by UTC session label and chronological contract."""

    contracts: tuple[Contract, ...]
    prices: Floats
    rolls: Ints
    switches: pd.DatetimeIndex
    first: int
    front_marks: int
    front_fallbacks: int


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyClock:
    """UTC session labels and decisions, including the last pre-cut unscored start."""

    days: pd.DatetimeIndex
    decisions: Ints
    eligible: Bools
    fomc: Bools

    @property
    def starts(self) -> Ints:
        """Grid indices that start scored holds."""
        return self.decisions[:-1]

    @property
    def exits(self) -> Ints:
        """Grid indices that exit scored holds."""
        return self.decisions[1:]


@dataclass(frozen=True, slots=True, kw_only=True)
class Chain:
    """Daily returns, inclusive cumulative returns, and the ex-statement index, in yield bp."""

    step_bp: Floats
    index_bp: Floats
    ex_fomc_bp: Floats


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """Cross-section at each decision, with ineligible scores masked to NaN."""

    scores: Floats
    weights: Floats


@dataclass(frozen=True, slots=True, kw_only=True)
class Carry:
    """One-month yield-equivalent carry and the information times of its inputs."""

    bp: Floats
    curve_rows: Ints
    rate_rows: Ints


@dataclass(frozen=True, slots=True, kw_only=True)
class Stress:
    """One-sided tick stress in bp per unit, at possible orders only."""

    rates_bp: Floats
    carried_marks: dict[int, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Ledger:
    """Monthly return and fractional order-unit reconciliation across the five roots."""

    gross_bp: Floats
    cost_bp: Floats
    stress_cost_bp: Floats
    turnover: Floats
    decision_orders: Floats
    roll_orders: Floats
    orders: Floats

    @property
    def net_bp(self) -> Floats:
        """Desk net yield-equivalent bp at USD 3k DV01."""
        return self.gross_bp - self.cost_bp

    @property
    def stress_net_bp(self) -> Floats:
        """Tick-v1 net yield-equivalent bp at the registered unit."""
        return self.gross_bp - self.stress_cost_bp


class ResearchStats(Protocol):
    """Statistics supplied by the repository's quantitative research skill."""

    long_run_var: Callable[[Floats, int], float]
    dsr: Callable[[Floats, int, float | None], dict[str, float]]
    adjust_pvalues: Callable[[Sequence[float], str], list[float]]


def _load_qar() -> ResearchStats:
    path = REPO / ".claude/skills/quant-alpha-research/scripts/qar.py"
    spec = importlib.util.spec_from_file_location("mmom1_qar", path)
    if spec is None or spec.loader is None:
        msg = "Could not load the repository's quant-alpha-research statistics"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast("ResearchStats", module)


QAR = _load_qar()


def _d15(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    local = days.tz_localize(None) + pd.Timedelta(hours=15)
    return local.tz_localize(NY).tz_convert("UTC")


def _c1(bars: pd.DataFrame) -> pd.DataFrame:
    ny = bars["ts"].dt.tz_convert(NY)
    candidates: pd.DataFrame = bars.loc[ny.dt.hour.eq(14), [*MARK_KEY, "ts", "close", "is_front"]]
    days = pd.to_datetime(candidates["session_date"], utc=True)
    if not (days.dt.date == ny.loc[candidates.index].dt.date).all():
        msg = "C1 bar is outside its labeled New York session date"
        raise ValueError(msg)
    if candidates.duplicated([*MARK_KEY, "ts"]).any():
        msg = "Duplicate C1 bar timestamp within a dated contract"
        raise ValueError(msg)
    selected = candidates.sort_values("ts").drop_duplicates(MARK_KEY, keep="last")
    prices = selected["close"].to_numpy(dtype=float)
    if not (np.isfinite(prices) & (prices > 0)).all():
        msg = "A selected C1 price is nonfinite or nonpositive"
        raise ValueError(msg)
    return selected.assign(
        session_date=days.loc[selected.index], fallback=selected["ts"].dt.minute.ne(59)
    )


def _read_c1(root: str, count: int) -> pd.DataFrame:
    bars = mmom1.bars_1m(root)
    ts = bars["ts"]
    if len(bars) != count or ts.dt.tz is None or not ts.is_monotonic_increasing:
        msg = f"{root}: bars do not match the extract count or UTC order"
        raise ValueError(msg)
    if ts.max() >= CUT or pd.Timestamp(bars["session_date"].max(), tz="UTC") >= CUT:
        msg = f"{root}: bars reach the extract boundary"
        raise ValueError(msg)
    return _c1(bars)


def _joint_rolls(prices: Floats, days: pd.DatetimeIndex, switches: pd.DatetimeIndex) -> Ints:
    roll_indices = np.empty(len(switches), dtype=np.int64)
    earliest = 0
    for col, switch_index in enumerate(days.searchsorted(switches)):
        joint = np.flatnonzero(np.isfinite(prices[earliest:switch_index, col : col + 2]).all(1))
        if not len(joint):
            msg = f"No joint C1 roll mark before the front switch on {switches[col].date()}"
            raise ValueError(msg)
        roll_indices[col] = earliest + int(joint[-1])
        earliest = int(roll_indices[col]) + 1
    return roll_indices


def _tape(marks: pd.DataFrame, front: pd.DataFrame, days: pd.DatetimeIndex) -> Tape:
    labels = ["front_id", "front_symbol"]
    checked = marks.merge(front.reset_index()[["session_date", *labels]], on="session_date")
    expected_front = checked["instrument_id"].eq(checked["front_id"]) & checked["symbol"].eq(
        checked["front_symbol"]
    )
    if len(checked) != len(marks) or not expected_front.eq(checked["is_front"]).all():
        msg = "C1 front flags disagree with the dated roll table"
        raise ValueError(msg)
    changes = front.loc[front[labels].ne(front[labels].shift()).any(axis=1), labels]
    contracts = tuple((int(i), str(symbol)) for i, symbol in changes.itertuples(index=False))
    if len(contracts) != len(set(contracts)):
        msg = "Dated front identity recurs after the contract has rolled out"
        raise ValueError(msg)
    grid_marks = marks.loc[marks["session_date"].isin(days)]
    prices = np.full((len(days), len(contracts)), np.nan)
    for column, (instrument_id, symbol) in enumerate(contracts):
        part = grid_marks.loc[
            grid_marks["instrument_id"].eq(instrument_id) & grid_marks["symbol"].eq(symbol)
        ]
        dates = pd.DatetimeIndex(part["session_date"])
        prices[days.get_indexer(dates), column] = part["close"].to_numpy(float)
    switches = pd.DatetimeIndex(changes.index[1:])
    rolls = _joint_rolls(prices, days, switches)
    first_marks = np.flatnonzero(np.isfinite(prices[:, 0]))
    if not len(first_marks) or (len(rolls) and first_marks[0] > rolls[0]):
        msg = "Initial front contract has no usable C1 mark"
        raise ValueError(msg)
    front_marks = grid_marks.loc[grid_marks["is_front"]]
    return Tape(
        contracts=contracts,
        prices=prices,
        rolls=rolls,
        switches=switches,
        first=int(first_marks[0]),
        front_marks=len(front_marks),
        front_fallbacks=int(front_marks["fallback"].sum()),
    )


def _root_steps(prices: Floats, rolls: Ints, duration: float) -> Floats:
    # Both segments include the roll session. Only the old segment has a return ending there.
    edges = [0, *rolls.tolist(), len(prices) - 1]
    steps = np.zeros(len(prices))
    for col, (start, last) in enumerate(pairwise(edges)):
        marked = np.flatnonzero(np.isfinite(prices[start : last + 1, col])) + start
        first, second = prices[marked[:-1], col], prices[marked[1:], col]
        steps[marked[1:]] = (second - first) / first * (10_000 / duration)
    return steps


def _chain(tapes: Sequence[Tape], fomc: Bools, prices: Sequence[Floats] | None = None) -> Chain:
    observations = prices if prices is not None else [tape.prices for tape in tapes]
    steps = np.column_stack(
        [
            _root_steps(close, tape.rolls, duration)
            for tape, close, duration in zip(tapes, observations, DURATION, strict=True)
        ]
    )
    return Chain(
        step_bp=steps,
        index_bp=np.cumsum(steps, axis=0),
        ex_fomc_bp=np.cumsum(np.where(fomc[:, None], 0.0, steps), axis=0),
    )


def _decision_indices(days: pd.DatetimeIndex) -> Ints:
    same_month = pd.Series(days.strftime("%Y-%m"))
    tenth = same_month.groupby(same_month).cumcount().to_numpy() == 9
    return np.flatnonzero(tenth & (np.arange(len(days)) >= 252))


def _check_span(days: pd.DatetimeIndex, source: str) -> None:
    if days.empty or days.hasnans or days.max() >= CUT:
        msg = f"{source}: empty, invalid, or beyond the MMOM-1 extract boundary"
        raise ValueError(msg)


def _read_market(counts: Mapping[str, int]) -> tuple[StudyClock, tuple[Tape, ...], Json]:
    zn = _read_c1("ZN", counts["bars_1m/ZN"])
    days = pd.DatetimeIndex(zn.loc[zn["is_front"], "session_date"]).sort_values()
    sessions = mmom1.sessions()
    session_days = pd.DatetimeIndex(pd.to_datetime(sessions["session_date"], utc=True))
    _check_span(session_days, "Sessions")
    if not days.is_unique or not days.isin(session_days).all():
        msg = (
            "ZN front C1 grid has duplicate sessions or a session absent from the extract calendar"
        )
        raise ValueError(msg)
    rolls = mmom1.rolls()
    rolls = rolls.assign(session_date=pd.to_datetime(rolls["session_date"], utc=True))
    _check_span(pd.DatetimeIndex(rolls["session_date"]), "Rolls")
    if len(rolls) != counts["rolls"] or rolls.duplicated(["root", "session_date"]).any():
        msg = "Roll table has duplicate sessions or differs from the manifest"
        raise ValueError(msg)
    tapes = tuple(
        _tape(
            zn if root == "ZN" else _read_c1(root, counts[f"bars_1m/{root}"]),
            rolls.loc[rolls["root"].eq(root)].set_index("session_date").sort_index(),
            days,
        )
        for root in ROOTS
    )
    calendar = mmom1.fomc_dates()
    fomc_days = pd.DatetimeIndex(pd.to_datetime(calendar["date"], utc=True))
    _check_span(fomc_days, "FOMC calendar")
    if len(calendar) != counts["calendars/fomc_dates"]:
        msg = "FOMC calendar row count differs from the manifest"
        raise ValueError(msg)
    statements = fomc_days[calendar["kind"].isin(["statement", "unscheduled_statement"])]
    decisions = _decision_indices(days)
    clock = StudyClock(
        days=days,
        decisions=decisions,
        eligible=(decisions[:, None] - 252) >= [tape.first for tape in tapes],
        fomc=days.isin(statements),
    )
    quality = pd.read_csv(REPO / "configs/data_quality.csv", dtype=str)
    flags = {
        str(r.date_from): str(r.reason)
        for r in quality.itertuples()
        if r.action == "flag" and r.schema == "ohlcv-1m" and str(r.date_from) < "2023-01-01"
    }
    gap = pd.Timestamp("2014-10-03", tz="UTC")
    if gap in days:
        msg = "Vendor gap on 2014-10-03 unexpectedly has a ZN C1 mark"
        raise ValueError(msg)
    off_grid = ~session_days.isin(days)
    later_bar = sessions["last_bar_ny"].dt.hour.ge(14).to_numpy(dtype=bool)
    return (
        clock,
        tapes,
        {
            "extract_sessions": len(session_days),
            "grid_sessions": len(days),
            "listed_sessions_without_zn_front_c1": int(off_grid.sum()),
            "listed_sessions_without_c1_last_bar_before_14_ny": int((off_grid & ~later_bar).sum()),
            "listed_sessions_without_c1_last_bar_after_14_ny": int((off_grid & later_bar).sum()),
            "scheduled_or_unscheduled_statement_grid_sessions": int(clock.fomc.sum()),
            "mdp2_quality_flags_by_start_date": cast("JsonValue", flags),
            "payrolls_gap_outside_grid": gap not in days,
            "roll_marks_before_previous_listed_session": {
                root: int(
                    np.count_nonzero(
                        days[tape.rolls]
                        != session_days[session_days.searchsorted(tape.switches) - 1]
                    )
                )
                for root, tape in zip(ROOTS, tapes, strict=True)
            },
        },
    )


def _center(values: Floats, eligible: Bools) -> Signal:
    n = eligible.sum(axis=1, keepdims=True)
    total = np.where(eligible, values, 0.0).sum(axis=1, keepdims=True)
    mean = np.divide(total, n, out=np.zeros_like(total), where=n > 0)
    varied = np.max(np.where(eligible, values, -np.inf), axis=1, keepdims=True) > np.min(
        np.where(eligible, values, np.inf), axis=1, keepdims=True
    )
    centered = np.where(eligible & varied, values - mean, 0.0)
    scale = np.abs(centered).sum(axis=1, keepdims=True)
    weights = np.divide(
        2 * centered, scale, out=np.zeros_like(centered), where=(scale > 0) & (n >= 3)
    )
    return Signal(scores=np.where(eligible, centered, np.nan), weights=weights)


def _ordinal(signal: Signal) -> Signal:
    scores = signal.scores
    active = np.any(signal.weights != 0, axis=1)
    low = np.argmin(np.where(np.isnan(scores), np.inf, scores), axis=1)
    # At ties the bottom gets the first root in the frozen order and the top the last.
    high = len(ROOTS) - 1 - np.argmax(np.where(np.isnan(scores), -np.inf, scores)[:, ::-1], axis=1)
    weights = np.zeros_like(scores)
    rows = np.flatnonzero(active)
    weights[rows, low[rows]], weights[rows, high[rows]] = -1.0, 1.0
    return Signal(scores=scores, weights=weights)


def _signals(index_bp: Floats, ex_fomc_bp: Floats, i: Ints, eligible: Bools) -> dict[str, Signal]:
    adjusted = index_bp[i - 21] - index_bp[i - 252]
    raw_pbps = adjusted * DURATION
    base = _center(raw_pbps, eligible)
    return dict(
        zip(
            VARIANTS,
            (
                base,
                _center((index_bp[i] - index_bp[i - 21]) * DURATION, eligible),
                _center((index_bp[i - 21] - index_bp[i - 126]) * DURATION, eligible),
                _center(raw_pbps, eligible & (np.array(ROOTS) != "UB")),
                _center(adjusted, eligible),
                _center((ex_fomc_bp[i - 21] - ex_fomc_bp[i - 252]) * DURATION, eligible),
                _ordinal(base),
            ),
            strict=True,
        )
    )


def _front_end_signals(index_bp: Floats, i: Ints) -> tuple[Floats, Floats]:
    zt_bp = index_bp[:, 0]
    hlw = np.where(zt_bp[i - 126] - zt_bp[i] > 0, 1.0, -1.0)[:, None] * FLATTENER
    tsm = np.zeros((len(i), len(ROOTS)))
    tsm[:, 0] = np.sign(zt_bp[i] - zt_bp[i - 21])
    return hlw, tsm


def _assert_price_causal(clock: StudyClock, tapes: Sequence[Tape], chain: Chain) -> Json:
    rng = np.random.default_rng(20261205)
    factors = [rng.uniform(0.5, 1.5, size=tape.prices.shape) for tape in tapes]
    all_weights = _signals(chain.index_bp, chain.ex_fomc_bp, clock.decisions, clock.eligible)
    front_end = _front_end_signals(chain.index_bp, clock.decisions)
    future_marks = 0
    skipped_marks = 0
    grid = np.arange(len(clock.days))[:, None]
    for row, decision in enumerate(clock.decisions):
        future = grid > decision
        skipped = (grid > decision - 21) & (grid <= decision)
        for mask, variants in ((future, VARIANTS), (skipped, (VARIANTS[0],))):
            # C1 chooses by identity and timestamp. Positive price-only shocks commute with
            # that projection, so shocking selected closes also represents shocking all OHLC.
            prices = [
                np.where(mask, tape.prices * factor, tape.prices)
                for tape, factor in zip(tapes, factors, strict=True)
            ]
            counts = sum(int((mask & np.isfinite(price)).sum()) for price in prices)
            changed = _chain(tapes, clock.fomc, prices)
            i = clock.decisions[row : row + 1]
            replay = _signals(
                changed.index_bp, changed.ex_fomc_bp, i, clock.eligible[row : row + 1]
            )
            for variant in variants:
                np.testing.assert_allclose(
                    replay[variant].weights[0],
                    all_weights[variant].weights[row],
                    rtol=0,
                    atol=1e-12,
                )
            if mask is future:
                for expected, actual in zip(
                    front_end, _front_end_signals(changed.index_bp, i), strict=True
                ):
                    np.testing.assert_array_equal(actual[0], expected[row])
                future_marks += counts
            else:
                skipped_marks += counts

        # A future switch must not revise any index value used at this decision. Check with
        # future prices and future switch dates both removed. At a roll mark, the old position
        # still supplies the step ending on the mark, so a later switch cannot change it.
        stop = int(decision) + 1
        for col, tape in enumerate(tapes):
            confirmed = tape.rolls[tape.switches <= clock.days[decision]]
            prefix = _root_steps(tape.prices[:stop], confirmed, DURATION[col])
            np.testing.assert_array_equal(prefix, chain.step_bp[:stop, col])

    def weights(frame: pd.DataFrame) -> pd.DataFrame:
        i = _decision_indices(pd.DatetimeIndex(frame.index))
        eligible = (i[:, None] - 252) >= [tape.first for tape in tapes]
        values = frame.to_numpy(float)
        signals = _signals(values[:, : len(ROOTS)], values[:, len(ROOTS) :], i, eligible)
        return pd.DataFrame(
            np.column_stack([signal.weights for signal in signals.values()]), index=frame.index[i]
        )

    assert_causal(
        weights,
        pd.DataFrame(np.column_stack([chain.index_bp, chain.ex_fomc_bp]), index=_d15(clock.days)),
        cut_points=9,
    )
    return {
        "decisions_with_future_price_corruption": len(clock.decisions),
        "momentum_variants_and_front_end_controls_in_future_check": len(VARIANTS) + 2,
        "future_projected_close_perturbations": future_marks,
        "h1_decisions_with_skipped_return_session_corruption": len(clock.decisions),
        "skipped_period_projected_close_perturbations": skipped_marks,
        "skipped_period_grid_indices_inclusive": "i-20 through i, with i-21 retained",
        "decisions_with_future_prices_and_switch_dates_removed": len(clock.decisions),
        "library_assert_causal_cuts": 9,
    }


def _published_inputs(
    gsw: pd.DataFrame, effr: pd.DataFrame, delay_days: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    delay = pd.Timedelta(days=delay_days)
    curve = gsw.assign(available_at=gsw["available_at"] + delay).sort_values(
        ["available_at", "date"]
    )
    dates = pd.DatetimeIndex(effr["date"]) + delay
    holidays = USFederalHolidayCalendar().holidays(dates.min(), dates.max() + pd.Timedelta(days=10))
    next_day = np.busday_offset(
        dates.to_numpy(dtype="datetime64[D]"),
        offsets=1,
        roll="backward",
        holidays=holidays.to_numpy(dtype="datetime64[D]"),
    )
    published = (
        (pd.DatetimeIndex(next_day) + pd.Timedelta(hours=9)).tz_localize(NY).tz_convert("UTC")
    )
    rates = effr.assign(date=dates, available_at=published).sort_values(["available_at", "date"])
    return curve, rates


def _fitted_curves(at: pd.DatetimeIndex, curve: pd.DataFrame) -> tuple[pd.DataFrame, Json]:
    maturities = (1 / 12, *MATURITY_YEARS, *(m - 1 / 12 for m in MATURITY_YEARS))
    fitted = np.isfinite(np.column_stack([curve_math.zero_yield(curve, m) for m in maturities]))
    usable = curve.loc[fitted.all(axis=1)]
    if usable.empty:
        msg = "GSW contains no finite fits for the registered maturities"
        raise ValueError(msg)
    available = pd.DatetimeIndex(curve["available_at"]).searchsorted(at, side="right") - 1
    selected = pd.DatetimeIndex(usable["available_at"]).searchsorted(at, side="right") - 1
    if (selected < 0).any():
        msg = "A carry decision predates the first usable GSW fit"
        raise ValueError(msg)
    nominal_dates = pd.DatetimeIndex(curve.iloc[available]["date"])
    used_dates = pd.DatetimeIndex(usable.iloc[selected]["date"])
    return usable, {
        "rows_without_finite_fit": len(curve) - len(usable),
        "decisions_passing_over_empty_fit": [
            {
                "decision_session": _day(t),
                "empty_curve_date": _day(blank),
                "usable_curve_date": _day(used),
            }
            for t, blank, used in zip(at, nominal_dates, used_dates, strict=True)
            if blank != used
        ],
    }


def _carry_inputs(at: pd.DatetimeIndex, curve: pd.DataFrame, rates: pd.DataFrame) -> Carry:
    curve_rows = pd.DatetimeIndex(curve["available_at"]).searchsorted(at, side="right") - 1
    rate_rows = pd.DatetimeIndex(rates["available_at"]).searchsorted(at, side="right") - 1
    if (curve_rows < 0).any() or (rate_rows < 0).any():
        msg = "A carry decision has no usable curve or funding observation"
        raise ValueError(msg)
    parameters = curve.iloc[curve_rows].reset_index(drop=True)
    effr_pct = rates.iloc[rate_rows]["effr"].to_numpy(float)
    curve_funding_pct = curve_math.zero_yield(parameters, 1 / 12).to_numpy(float)
    funding_delta_pbps = (curve_funding_pct - effr_pct) * (100 / 12)
    bp = np.column_stack(
        [
            curve_math.carry_rolldown_bp(parameters, maturity, 1).to_numpy(float)
            + funding_delta_pbps / maturity
            for maturity in MATURITY_YEARS
        ]
    )
    if not np.isfinite(bp).all():
        msg = "Nonfinite input in the latest published carry observation"
        raise ValueError(msg)
    return Carry(bp=bp, curve_rows=curve_rows, rate_rows=rate_rows)


def _audit_asof(
    at: pd.DatetimeIndex, carry: Carry, curve: pd.DataFrame, rates: pd.DataFrame
) -> None:
    # Reconcile the production join with a Boolean as-of search and the direct carry formula.
    for source, chosen in ((curve, carry.curve_rows), (rates, carry.rate_rows)):
        available = pd.DatetimeIndex(source["available_at"])
        latest = [int(np.flatnonzero(available <= t)[-1]) for t in at]
        np.testing.assert_array_equal(chosen, latest)
    parameters = curve.iloc[carry.curve_rows].reset_index(drop=True)
    funding_pct = rates.iloc[carry.rate_rows]["effr"].to_numpy(float)
    h = 1 / 12
    for col, maturity in enumerate(MATURITY_YEARS):
        initial = curve_math.zero_yield(parameters, maturity).to_numpy(float)
        rolled = curve_math.zero_yield(parameters, maturity - h).to_numpy(float)
        direct = (
            100 * (h * (initial - funding_pct) + (maturity - h) * (initial - rolled)) / maturity
        )
        np.testing.assert_allclose(carry.bp[:, col], direct, atol=1e-12, rtol=0)


def _carry_data(clock: StudyClock, counts: Mapping[str, int]) -> tuple[Floats, Json]:
    at = _d15(clock.days[clock.starts])
    gsw, effr = mmom1.gsw(), mmom1.effr()
    _check_span(pd.DatetimeIndex(gsw["available_at"]), "GSW availability")
    _check_span(pd.DatetimeIndex(pd.to_datetime(effr["date"], utc=True)), "EFFR observations")
    if len(gsw) != counts["curves/gsw"] or len(effr) != counts["macro/effr"]:
        msg = "Macro input counts differ from the manifest"
        raise ValueError(msg)
    if gsw["date"].duplicated().any() or effr["date"].duplicated().any():
        msg = "Duplicate GSW or EFFR observation date"
        raise ValueError(msg)
    curve, rates = _published_inputs(gsw, effr)
    curve, blank_fits = _fitted_curves(at, curve)
    carry = _carry_inputs(at, curve, rates)
    _audit_asof(at, carry, curve, rates)
    delayed_curve, delayed_rates = _published_inputs(gsw, effr, 1)
    delayed_curve, delayed_blank_fits = _fitted_curves(at, delayed_curve)
    delayed = _carry_inputs(at, delayed_curve, delayed_rates)
    _audit_asof(at, delayed, delayed_curve, delayed_rates)
    for row, decision_at in enumerate(at):
        # If either join touches an unreleased row, this also changes the rebalance weights.
        shocked_curve = delayed_curve.copy()
        shocked_curve.loc[shocked_curve["available_at"].gt(decision_at), GSW_PARAMETERS] *= 2.0
        shocked_rates = delayed_rates.copy()
        shocked_rates.loc[shocked_rates["available_at"].gt(decision_at), "effr"] += 13.0
        replay = _carry_inputs(at[row : row + 1], shocked_curve, shocked_rates)
        np.testing.assert_array_equal(replay.bp[0], delayed.bp[row])
    return carry.bp, {
        "carry_decisions_checked_at_original_and_shifted_availability": len(at),
        "gsw_selected_row_changed_under_delay": int((carry.curve_rows != delayed.curve_rows).sum()),
        "effr_selected_row_changed_under_delay": int((carry.rate_rows != delayed.rate_rows).sum()),
        "shifted_carry_decisions_with_unreleased_inputs_corrupted": len(at),
        "unavailable_inputs_used": 0,
        "blank_gsw_audit": blank_fits,
        "delayed_blank_gsw_audit": delayed_blank_fits,
    }


def _weights_by_variant(
    clock: StudyClock, chain: Chain, carry_bp: Floats, dev: Bools
) -> tuple[dict[str, Floats], Signal]:
    i = clock.starts
    eligible = clock.eligible[:-1]
    signals = _signals(chain.index_bp, chain.ex_fomc_bp, i, eligible)
    base = signals[VARIANTS[0]]
    for signal in signals.values():
        weights = signal.weights
        np.testing.assert_allclose(weights.sum(axis=1), 0, rtol=0, atol=2e-14)
        np.testing.assert_allclose(
            np.abs(weights).sum(axis=1), 2 * np.any(weights != 0, axis=1), rtol=0, atol=2e-14
        )
        if (np.abs(weights) > 1 + 2e-14).any():
            msg = "A momentum leg exceeds the registered DV01 unit"
            raise ValueError(msg)
    static = np.broadcast_to(base.weights[dev].mean(axis=0), base.weights.shape)
    n = eligible.sum(axis=1, keepdims=True)
    level = np.divide(2.0, n, out=np.zeros_like(n, dtype=float), where=n > 0) * eligible
    carry = _center(carry_bp, eligible)
    hlw, tsm = _front_end_signals(chain.index_bp, i)
    carry1 = np.where(carry_bp[:, 2] > carry_bp[:, 0], 1.0, -1.0)[:, None] * FLATTENER
    benchmarks = (
        static,
        level,
        carry.weights,
        hlw,
        carry1,
        tsm,
        np.broadcast_to(FLATTENER, base.weights.shape),
        np.broadcast_to(FLY, base.weights.shape),
    )
    return (
        {
            **{k: s.weights for k, s in signals.items()},
            **dict(zip(BENCHMARKS, benchmarks, strict=True)),
        },
        base,
    )


def _definitions(tapes: Sequence[Tape]) -> pd.DataFrame:
    ids = {instrument_id for tape in tapes for instrument_id, _ in tape.contracts}
    source = mmom1.instruments()
    defs: pd.DataFrame = source.loc[
        source["instrument_id"].isin(ids) & source["instrument_class"].eq("F"),
        [
            "instrument_id",
            "raw_symbol",
            "root",
            "min_price_increment",
            "first_seen",
            "last_seen",
            "expiration",
        ],
    ]
    return defs.assign(
        first_seen=pd.to_datetime(defs["first_seen"], utc=True),
        last_seen=pd.to_datetime(defs["last_seen"], utc=True),
        expiration=pd.to_datetime(defs["expiration"], utc=True),
    )


def _tick(defs: pd.DataFrame, root: str, contract: Contract, session: pd.Timestamp) -> float:
    instrument_id, symbol = contract
    # As in ustalpha.data.reference.expiry_asof: allow short gaps in definition reception.
    rows = defs.loc[
        defs["instrument_id"].eq(instrument_id)
        & defs["raw_symbol"].eq(symbol)
        & defs["root"].eq(root)
        & defs["first_seen"].le(session + pd.Timedelta(days=1))
        & defs["last_seen"].ge(session - pd.Timedelta(days=3))
        & defs["expiration"].gt(session)
    ]
    if len(rows) != 1:
        msg = f"Expected one {root} {symbol} tick definition on {session.date()}, got {len(rows)}"
        raise ValueError(msg)
    tick = float(rows["min_price_increment"].iloc[0])
    if not math.isfinite(tick) or tick <= 0:
        msg = f"Invalid tick definition for {root} {symbol} on {session.date()}"
        raise ValueError(msg)
    return tick


def _stress(clock: StudyClock, tape: Tape, col: int, defs: pd.DataFrame) -> Stress:
    starts = clock.starts
    entering = np.searchsorted(tape.rolls, starts, side="right")
    leaving = np.searchsorted(tape.rolls, starts, side="left")
    roll_ids = np.flatnonzero((tape.rolls >= starts[0]) & (tape.rolls < clock.exits[-1]))
    rolls = tape.rolls[roll_ids]
    pairs = set(
        zip(
            np.concatenate([starts, starts, rolls, rolls]).tolist(),
            np.concatenate([entering, leaving, roll_ids, roll_ids + 1]).tolist(),
            strict=True,
        )
    )
    rates_bp = np.full_like(tape.prices, np.nan)
    carried: dict[int, int] = {}
    for session, contract_col in sorted(pairs):
        eligible_marks = np.flatnonzero(np.isfinite(tape.prices[: session + 1, contract_col]))
        if len(eligible_marks):
            marked = int(eligible_marks[-1])
            price = tape.prices[marked, contract_col]
            tick = _tick(defs, ROOTS[col], tape.contracts[contract_col], clock.days[session])
            rates_bp[session, contract_col] = (
                (tick + 2.50 / POINT_USD[col]) * (5_000 / DURATION[col]) / price
            )
            if marked != session:
                carried[session] = max(carried.get(session, 0), session - marked)
    return Stress(rates_bp=rates_bp, carried_marks=carried)


def _charge_stress(units: Floats, rates_bp: Floats) -> Floats:
    if ((units != 0) & ~np.isfinite(rates_bp)).any():
        msg = "A positive order has no usable price for tick-v1"
        raise ValueError(msg)
    return np.multiply(units, rates_bp, where=units != 0, out=np.zeros_like(units))


def _roll_orders(
    clock: StudyClock, tape: Tape, weights: Floats, rate_bp: Floats
) -> tuple[Floats, Floats, Floats, Floats]:
    starts, exits = clock.starts, clock.exits
    old = np.concatenate([[0.0], weights[:-1]])
    turnover = np.abs(weights - old)
    pre = np.searchsorted(tape.rolls, starts, side="left")
    post = np.searchsorted(tape.rolls, starts, side="right")
    on_decision = pre != post
    decision = np.where(on_decision, np.abs(old) + np.abs(weights), turnover)
    close_units = np.where(on_decision, np.abs(old), 0.0)
    costs_bp = _charge_stress(decision - close_units, rate_bp[starts, post]) + _charge_stress(
        close_units, rate_bp[starts, pre]
    )
    roll_units = np.where(on_decision, decision, 0.0)
    interior = np.flatnonzero(
        (tape.rolls > starts[0]) & (tape.rolls < exits[-1]) & ~np.isin(tape.rolls, starts)
    )
    r = tape.rolls[interior]
    holds = starts.searchsorted(r, side="right") - 1
    weight_units = np.abs(weights[holds])
    np.add.at(roll_units, holds, 2 * weight_units)
    np.add.at(
        costs_bp,
        holds,
        _charge_stress(weight_units, rate_bp[r, interior] + rate_bp[r, interior + 1]),
    )
    return turnover, np.where(on_decision, 0.0, decision), roll_units, costs_bp


def _ledger(
    clock: StudyClock,
    tapes: Sequence[Tape],
    stress: Sequence[Stress],
    weights: Floats,
    *,
    hold_bp: Floats,
    desk_bp: Floats,
) -> Ledger:
    by_root = [
        _roll_orders(clock, tape, w, rate.rates_bp)
        for tape, w, rate in zip(tapes, weights.T, stress, strict=True)
    ]
    turnover, entries, rolls, stressed = (
        np.column_stack(channel) for channel in zip(*by_root, strict=True)
    )
    orders = entries + rolls
    return Ledger(
        gross_bp=(weights * hold_bp).sum(axis=1),
        cost_bp=orders @ desk_bp,
        stress_cost_bp=stressed.sum(axis=1),
        turnover=turnover.sum(axis=1),
        decision_orders=entries,
        roll_orders=rolls,
        orders=orders,
    )


def _known_answers() -> None:
    bars = pd.DataFrame(
        {
            "ts": pd.to_datetime(
                [
                    "2022-01-03 18:59",
                    "2022-01-03 19:00",
                    "2022-01-03 19:59",
                    "2022-01-03 20:00",
                    "2022-07-05 18:00",
                    "2022-07-05 19:00",
                    "2022-07-06 17:59",
                    "2022-07-06 19:00",
                ],
                utc=True,
            ),
            "session_date": ["2022-01-03"] * 4 + ["2022-07-05"] * 2 + ["2022-07-06"] * 2,
            "instrument_id": 1,
            "symbol": "ZNX",
            "close": [80.0, 97.0, 100.0, 777.0, 101.0, 888.0, 96.0, 999.0],
            "is_front": True,
        }
    )
    marks = _c1(bars)
    np.testing.assert_array_equal(marks["close"], [100.0, 101.0])
    np.testing.assert_array_equal(marks["fallback"], [False, True])
    after = bars["ts"].ge(_d15(pd.DatetimeIndex(pd.to_datetime(bars["session_date"], utc=True))))
    changed = bars.assign(close=bars["close"].where(~after, bars["close"] * 4))
    pd.testing.assert_frame_equal(_c1(changed), marks)

    _known_roll()
    _known_skip_and_signs()


def _known_roll() -> None:
    days = pd.date_range("2022-01-03", periods=8, tz="UTC")
    prices = np.array(
        [
            [100.0, np.nan, np.nan],
            [101.0, np.nan, np.nan],
            [np.nan, np.nan, np.nan],
            [104.0, 200.0, np.nan],
            [np.nan, np.nan, np.nan],
            [np.nan, 198.0, 300.0],
            [np.nan, np.nan, 300.0],
            [np.nan, np.nan, 303.0],
        ]
    )
    switches = days[[4, 7]]  # R at 3 and 5, the latter two grid sessions before the switch.
    rolls = _joint_rolls(prices, days, switches)
    np.testing.assert_array_equal(rolls, [3, 5])
    steps = _root_steps(prices, rolls, 1.0)
    np.testing.assert_allclose(steps, [0, 100, 0, 30_000 / 101, 0, -100, 0, 100])
    tape = Tape(
        contracts=((1, "A"), (2, "B"), (3, "C")),
        prices=prices,
        rolls=rolls,
        switches=switches,
        first=0,
        front_marks=0,
        front_fallbacks=0,
    )
    clock = StudyClock(
        days=days,
        decisions=np.array([1, 3, 7]),
        eligible=np.ones((3, 1), bool),
        fomc=np.zeros(len(days), bool),
    )
    # First hold opens one half. At R=3 reverse across contracts, then roll the short inside hold 2.
    rates_bp = np.broadcast_to([0.02, 0.04, 0.08], prices.shape)
    actual = _roll_orders(clock, tape, np.array([0.5, -0.25]), rates_bp)
    np.testing.assert_allclose(actual, [[0.5, 0.75], [0.5, 0], [0, 1.25], [0.01, 0.05]])
    # Same-sign resize on the roll day also closes the entire old leg and opens the new one.
    resize = _roll_orders(clock, tape, np.array([0.5, 0.25]), rates_bp)
    np.testing.assert_allclose(resize, [[0.5, 0.25], [0.5, 0], [0, 1.25], [0.01, 0.05]])
    no_coincidence = StudyClock(
        days=days, decisions=np.array([1, 4, 7]), eligible=clock.eligible, fomc=clock.fomc
    )
    flip = _roll_orders(no_coincidence, tape, np.array([0.5, -0.25]), rates_bp)
    np.testing.assert_allclose(flip, [[0.5, 0.75], [0.5, 0.75], [1, 0.5], [0.04, 0.06]])


def _known_skip_and_signs() -> None:
    index = np.zeros((260, len(ROOTS)))
    eligible = np.ones((1, len(ROOTS)), dtype=bool)
    i = np.array([255])
    index[234:] = 4.0  # Equal yield-equivalent moves only separate roots when scaled by duration.
    base = _signals(index, index, i, eligible)
    assert base[VARIANTS[0]].weights[0, -1] > 0 > base[VARIANTS[0]].weights[0, 0]
    np.testing.assert_array_equal(base[VARIANTS[4]].weights, 0)
    index[235:, 4] = 1000.0
    np.testing.assert_array_equal(
        _signals(index, index, i, eligible)[VARIANTS[0]].weights, base[VARIANTS[0]].weights
    )
    index[234, 4] = 1000.0
    assert not np.array_equal(
        _signals(index, index, i, eligible)[VARIANTS[0]].weights, base[VARIANTS[0]].weights
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Inference:
    """Monthly return mean and Bartlett HAC inference in the input's units."""

    n_obs: int
    mean: float
    lag: int
    se: float | None
    t: float | None
    p_momentum: float | None
    p_reversal: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Fit:
    """OLS coefficients for an intercept and the explicitly supplied monthly controls."""

    intercept: float
    nw_t: float
    beta: Floats
    r_squared: float
    lag: int


def _day(timestamp: pd.Timestamp) -> str:
    return timestamp.date().isoformat()


def _lag(n: int) -> int:
    return max(int(4 * (n / 100) ** (2 / 9)), 2)


def _infer(values: Floats) -> Inference:
    if not len(values) or not np.isfinite(values).all():
        msg = "Monthly statistics require a nonempty finite series"
        raise ValueError(msg)
    n, mean = len(values), float(values.mean())
    lag = _lag(n)
    variance = QAR.long_run_var(values, lag)
    se = math.sqrt(variance / n) if variance > 0 and n >= 3 else None
    t = mean / se if se is not None else None
    return Inference(
        n_obs=n,
        mean=mean,
        lag=lag,
        se=se,
        t=t,
        p_momentum=float(stats.t.sf(t, n - 1)) if t is not None else None,
        p_reversal=float(stats.t.cdf(t, n - 1)) if t is not None else None,
    )


def _fit(y: Floats, x: Floats) -> Fit:
    design = np.column_stack([np.ones(len(y)), x])
    if np.linalg.matrix_rank(design) != design.shape[1]:
        msg = "A registered regression has a rank-deficient monthly design"
        raise ValueError(msg)
    lag = _lag(len(y))
    model = sm.OLS(y, design).fit(
        cov_type="HAC", cov_kwds={"maxlags": lag, "use_correction": False}
    )
    params = cast("Floats", model.params)
    return Fit(
        intercept=float(params[0]),
        nw_t=float(model.tvalues[0]),
        beta=params[1:],
        r_squared=float(model.rsquared),
        lag=lag,
    )


def _fit_json(y: Floats, x: Floats, names: Sequence[str]) -> Json:
    fit = _fit(y, x)
    return {
        "n_obs": len(y),
        "intercept_bp_per_month": fit.intercept,
        "intercept_nw_t": fit.nw_t,
        "nw_lag": fit.lag,
        "beta": {key: float(value) for key, value in zip(names, fit.beta, strict=True)},
        "r_squared": fit.r_squared,
    }


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _one_month(dates: pd.DatetimeIndex, values: Floats, i: int) -> Json:
    return {"exit_session": _day(dates[i]), "bp": float(values[i])}


def _year_out(values: Floats, years: Ints) -> Json:
    by_year = (
        {str(year): _infer(values[years != year]).t for year in np.unique(years)}
        if np.unique(years).size > 1
        else {}
    )
    valid = [t for t in by_year.values() if t is not None]
    return {
        "min": min(valid) if valid else None,
        "max": max(valid) if valid else None,
        "by_excluded_exit_year": cast("JsonValue", by_year),
    }


def _series(values: Floats, dates: pd.DatetimeIndex) -> Json:
    inference = _infer(values)
    n, mean = inference.n_obs, inference.mean
    sd = float(values.std(ddof=1)) if n > 1 else 0.0
    best, worst = int(values.argmax()), int(values.argmin())
    ci = float(stats.t.ppf(0.975, n - 1)) * inference.se if inference.se is not None else None
    years: Ints = dates.year.to_numpy(np.int64)
    return {
        "n_obs": n,
        "mean_bp_per_month": mean,
        "mean_usd_per_month": UNIT_DV01_USD * mean,
        "mean_usd_per_day": UNIT_DV01_USD * mean / 21,
        "median_bp": float(np.median(values)),
        "sd_bp": sd if n > 1 else None,
        "hit_rate": float(np.mean(values > 0)),
        "skewness": float(stats.skew(values, bias=False)) if n >= 3 and sd > 0 else None,
        "annualized_sharpe": math.sqrt(12) * mean / sd if sd > 0 else None,
        "nw_lag": inference.lag,
        "nw_t": inference.t,
        "nw_se_bp": inference.se,
        "nw_ci_95_bp": [mean - ci, mean + ci] if ci is not None else None,
        "p_momentum": inference.p_momentum,
        "p_reversal": inference.p_reversal,
        "best_month": _one_month(dates, values, best),
        "worst_month": _one_month(dates, values, worst),
        "mean_without_best_bp": float((values.sum() - values[best]) / (n - 1)) if n > 1 else None,
        "mean_without_worst_bp": float((values.sum() - values[worst]) / (n - 1)) if n > 1 else None,
        "leave_one_year_out_nw_t": _year_out(values, years),
        "by_exit_year": {
            str(year): {"n_obs": len(subset), "mean_bp_per_month": float(subset.mean())}
            for year in np.unique(years)
            if (subset := values[years == year]).size
        },
    }


def _accounting_by_year(ledger: Ledger, select: Bools, dates: pd.DatetimeIndex) -> Json:
    years = dates.year.to_numpy(np.int64)
    output: Json = {}
    for year in np.unique(years[select]):
        in_year = select & (years == year)
        inference = _infer(ledger.net_bp[in_year])
        output[str(year)] = {
            "n_obs": inference.n_obs,
            "gross_bp_per_month": float(ledger.gross_bp[in_year].mean()),
            "cost_bp_per_month": float(ledger.cost_bp[in_year].mean()),
            "net_bp_per_month": inference.mean,
            "stress_net_bp_per_month": float(ledger.stress_net_bp[in_year].mean()),
            "nw_t": inference.t,
            "positive_months": int((ledger.net_bp[in_year] > 0).sum()),
        }
    return output


def _summary(ledger: Ledger, select: Bools, dates: pd.DatetimeIndex) -> Json:
    d = dates[select]
    cost_bp = float(ledger.cost_bp[select].mean())
    stress_cost_bp = float(ledger.stress_cost_bp[select].mean())
    return {
        "n_obs": len(d),
        "gross": _series(ledger.gross_bp[select], d),
        "desk_cost_bp_per_month": cost_bp,
        "desk_cost_usd_per_month": cost_bp * UNIT_DV01_USD,
        "net": _series(ledger.net_bp[select], d),
        "stress_cost_bp_per_month": stress_cost_bp,
        "stress_cost_usd_per_month": stress_cost_bp * UNIT_DV01_USD,
        "stress_net": _series(ledger.stress_net_bp[select], d),
        "mean_turnover": float(ledger.turnover[select].mean()),
        "mean_decision_only_orders": float(ledger.decision_orders[select].sum(axis=1).mean()),
        "mean_roll_orders": float(ledger.roll_orders[select].sum(axis=1).mean()),
        "mean_order_units": float(ledger.orders[select].sum(axis=1).mean()),
        "by_exit_year": _accounting_by_year(ledger, select, dates),
    }


def _pearson(x: Floats, y: Floats) -> float | None:
    return _finite(float(np.corrcoef(x, y)[0, 1]))


def _benchmark_summary(
    ledgers: Mapping[str, Ledger], select: Bools, dates: pd.DatetimeIndex, hold_bp: Floats
) -> Json:
    h1, level, carry = (ledgers[key] for key in (VARIANTS[0], BENCHMARKS[1], BENCHMARKS[2]))
    y = h1.net_bp[select]
    static_bp = ledgers[BENCHMARKS[0]].net_bp[select]
    carry_bp = carry.net_bp[select]
    flattener_bp = ledgers[BENCHMARKS[6]].net_bp[select]
    prior = (VARIANTS[0], *BENCHMARKS[3:])
    returns = np.column_stack([ledgers[key].net_bp[select] for key in prior])
    correlation = np.asarray(np.corrcoef(returns, rowvar=False))
    return {
        "zero_bp_per_month": 0.0,
        "monthly_books": {key: _summary(ledgers[key], select, dates) for key in BENCHMARKS},
        "h1_minus_static_basket": _series(y - static_bp, dates[select]),
        "h1_net_on_level_gross": _fit_json(y, level.gross_bp[select], ("level_basket_gross",)),
        "h1_net_on_zn_return": _fit_json(y, hold_bp[select, 2], ("zn_return",)),
        "h1_net_on_carry_basket_net": _fit_json(y, carry_bp, ("carry_basket_net",)),
        "h1_carry_basket_pearson": _pearson(y, carry_bp),
        "h1_net_on_static_flattener_net": _fit_json(y, flattener_bp, ("static_flattener_net",)),
        "prior_curve_net_correlations": {
            left: {right: _finite(float(correlation[i, j])) for j, right in enumerate(prior)}
            for i, left in enumerate(prior)
        },
    }


def _persistence(base: Signal, select: Bools, dates: pd.DatetimeIndex) -> Json:
    adjacent = np.flatnonzero(select[1:] & select[:-1]) + 1
    coefficients: Json = {}
    values: list[float] = []
    for i in adjacent:
        left, right = base.scores[i - 1 : i + 1]
        common = np.isfinite(left) & np.isfinite(right)
        if common.sum() >= 3 and np.ptp(left[common]) > 0 and np.ptp(right[common]) > 0:
            rho = float(stats.spearmanr(left[common], right[common]).statistic)
            values.append(rho)
            coefficients[_day(dates[int(i)])] = rho
    return {
        "n_adjacent_pairs": len(adjacent),
        "n_defined_correlations": len(values),
        "mean_spearman": float(np.mean(values)) if values else None,
        "median_spearman": float(np.median(values)) if values else None,
        "spearman_by_second_exit_session": coefficients,
    }


def _diagnostics(
    base: Signal,
    ledger: Ledger,
    select: Bools,
    dates: pd.DatetimeIndex,
    *,
    hold_bp: Floats,
    lookback_zn_bp: Floats,
) -> Json:
    w = base.weights[select]
    gross_bp, net_bp = ledger.gross_bp[select], ledger.net_bp[select]
    ordered = np.argsort(net_bp, kind="stable")
    window_dates = dates[select]
    slopes_bp = np.column_stack([hold_bp[:, 2] - hold_bp[:, 0], hold_bp[:, 4] - hold_bp[:, 2]])
    return {
        "mean_weight_by_root": {root: float(w[:, i].mean()) for i, root in enumerate(ROOTS)},
        "long_share_by_root": {root: float((w[:, i] > 0).mean()) for i, root in enumerate(ROOTS)},
        "months_ub_largest_abs_weight": int(
            ((np.abs(w[:, -1]) == np.abs(w).max(axis=1)) & np.any(w != 0, axis=1)).sum()
        ),
        "mean_turnover": float(ledger.turnover[select].mean()),
        "mean_roll_orders": float(ledger.roll_orders[select].sum(axis=1).mean()),
        "h1_gross_on_curve_returns": _fit_json(gross_bp, slopes_bp[select], ("2s10s", "10s30s")),
        "weight_pearson_with_lookback_zn_return": {
            root: _pearson(w[:, i], lookback_zn_bp[select])
            for i, root in enumerate(ROOTS)
            if root in {"ZB", "UB"}
        },
        "five_worst_months_net": [_one_month(window_dates, net_bp, int(i)) for i in ordered[:5]],
        "five_best_months_net": [
            _one_month(window_dates, net_bp, int(i)) for i in ordered[-5:][::-1]
        ],
        "signal_persistence": _persistence(base, select, dates),
    }


def _mark_quality(clock: StudyClock, tapes: Sequence[Tape], stress: Sequence[Stress]) -> Json:
    return {
        root: {
            "first_c1_session": _day(clock.days[tape.first]),
            "front_c1_marks_on_grid": tape.front_marks,
            "front_c1_fallback_marks": tape.front_fallbacks,
            "front_c1_fallback_share": tape.front_fallbacks / tape.front_marks,
            "grid_sessions_without_front_c1": len(clock.days) - tape.front_marks,
            "joint_roll_marks": len(tape.rolls),
            "roll_marks_before_previous_grid_session": int(
                np.count_nonzero(tape.rolls != clock.days.searchsorted(tape.switches) - 1)
            ),
            "stress_candidate_marks_carried_grid_sessions": {
                _day(clock.days[i]): age for i, age in rate.carried_marks.items()
            },
        }
        for root, tape, rate in zip(ROOTS, tapes, stress, strict=True)
    }


def _kill_criteria(ledgers: Mapping[str, Ledger], dev: Bools, val: Bools) -> tuple[str, Json]:
    h1 = ledgers[VARIANTS[0]]
    h1_dev = _infer(h1.net_bp[dev])
    s4_dev = _infer(ledgers[VARIANTS[4]].net_bp[dev])
    if h1_dev.t is None or s4_dev.t is None:
        msg = "Development NW t is undefined for a registered gate"
        raise ValueError(msg)
    paired_bp = float((h1.net_bp[dev] - ledgers[BENCHMARKS[0]].net_bp[dev]).mean())
    level_alpha_bp = _fit(h1.net_bp[dev], ledgers[BENCHMARKS[1]].gross_bp[dev]).intercept
    val_bp = float(h1.net_bp[val].mean())
    stress_bp = float(h1.stress_net_bp[dev].mean())
    first_four = (
        h1_dev.mean > 0 and h1_dev.t >= 1.5,
        paired_bp > 0,
        level_alpha_bp > 0,
        val_bp > 0,
    )
    all_pass = all(first_four)
    return ("watch" if all_pass else "rejected"), {
        "1": {
            "verdict": _pass(first_four[0]),
            "dev_net_bp_per_month": h1_dev.mean,
            "dev_nw_t": h1_dev.t,
        },
        "2": {"verdict": _pass(first_four[1]), "dev_h1_minus_static_bp_per_month": paired_bp},
        "3": {"verdict": _pass(first_four[2]), "dev_level_alpha_bp_per_month": level_alpha_bp},
        "4": {"verdict": _pass(first_four[3]), "val_net_bp_per_month": val_bp},
        "5": {
            "verdict": _pass(stress_bp > 0) if all_pass else "inapplicable",
            "dev_stress_net_bp_per_month": stress_bp,
        },
        "7": {
            "verdict": "reversal_supported" if h1_dev.t <= -1.5 else "reversal_unsupported",
            "h1_dev_nw_t": h1_dev.t,
            "s4_verdict": "reversal_supported" if s4_dev.t <= -1.5 else "reversal_unsupported",
            "s4_dev_nw_t": s4_dev.t,
        },
    }


def _pass(condition: bool) -> str:
    return "pass" if condition else "fail"


def _sharpe_deflation(
    ledgers: Mapping[str, Ledger], select: Bools, candidates: Sequence[str]
) -> Json:
    monthly = np.column_stack([ledgers[key].net_bp[select] for key in candidates])
    stdev = monthly.std(axis=0, ddof=1)
    if (stdev <= 0).any():
        msg = "A flat monthly strategy prevents estimation of cross-trial Sharpe dispersion"
        raise ValueError(msg)
    dispersion = float((monthly.mean(axis=0) / stdev).std(ddof=1))
    return dict(QAR.dsr(monthly[:, 0], len(candidates), dispersion))


def _audit_steps(tapes: Sequence[Tape], chain: Chain) -> Json:
    totals: Json = {}
    for col, tape in enumerate(tapes):
        previous = None
        active = 0
        replay = np.zeros(len(tape.prices))
        roll_indices = set(tape.rolls.tolist())
        for i, marks in enumerate(tape.prices):
            price = float(marks[active])
            if math.isfinite(price):
                if previous is not None:
                    replay[i] = (price / previous - 1) * 10_000 / DURATION[col]
                previous = price
            if i in roll_indices:
                active += 1
                previous = float(marks[active])
                assert math.isfinite(price)
                assert math.isfinite(previous)
        np.testing.assert_allclose(chain.step_bp[:, col], replay, rtol=0, atol=1.5e-12)
        totals[ROOTS[col]] = len(tape.prices) - 1
    return totals


def _account_months(clock: StudyClock) -> tuple[dict[str, Bools], Json]:
    dates = clock.days[clock.decisions]
    ordinal_month = 12 * dates.year.to_numpy() + dates.month.to_numpy()
    if not (np.diff(ordinal_month) == 1).all() or _day(dates[-1])[:7] != "2022-12":
        msg = "A monthly decision is absent or the extract does not end in December 2022"
        raise ValueError(msg)
    development = dates[1:] <= DEV_END
    masks = dict(zip(WINDOWS, (development, ~development), strict=True))
    accounts: Json = {}
    for (name, mask), expected in zip(masks.items(), EXPECTED_HOLDS, strict=True):
        starts, exits = dates[:-1][mask], dates[1:][mask]
        if len(exits) != expected:
            msg = f"{name}: expected {expected} complete holds, found {len(exits)}"
            raise ValueError(msg)
        accounts[name] = {
            "decisions": expected,
            "scored": len(exits),
            "listed": 0,
            "first_decision_session": _day(starts[0]),
            "last_decision_session": _day(starts[-1]),
            "first_exit_session": _day(exits[0]),
            "last_exit_session": _day(exits[-1]),
        }
    accounts["holdout"] = {
        "decisions": 1,
        "scored": 0,
        "listed": 1,
        "listed_holds": [
            {
                "decision_session": _day(dates[-1]),
                "exit_session": None,
                "reason": "January 2023 exit outside the L1 extract",
            }
        ],
    }
    assert len(dates) == sum(int(mask.sum()) for mask in masks.values()) + 1
    return masks, accounts


def _secondary_summary(
    ledgers: Mapping[str, Ledger], masks: Mapping[str, Bools], dates: pd.DatetimeIndex
) -> Json:
    keys = VARIANTS[1:]
    raw_p = [_infer(ledgers[key].net_bp[masks["development"]]).p_momentum for key in keys]
    if any(p is None for p in raw_p):
        msg = "A registered secondary has an undefined development momentum p-value"
        raise ValueError(msg)
    adjusted = QAR.adjust_pvalues([p for p in raw_p if p is not None], "holm")
    return {
        key: {
            **{name: _summary(ledgers[key], mask, dates) for name, mask in masks.items()},
            "development_holm_p_momentum": p_holm,
        }
        for key, p_holm in zip(keys, adjusted, strict=True)
    }


def _trial_rows(
    ledgers: Mapping[str, Ledger], masks: Mapping[str, Bools], digest: str
) -> list[Json]:
    rows: list[Json] = []
    for key, ledger in ledgers.items():
        level = key == BENCHMARKS[1]
        values = ledger.gross_bp if level else ledger.net_bp
        for sample, mask in masks.items():
            rows.append(
                {
                    "candidate_id": f"MMOM-1/{key}",
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": "gross_bp_per_month" if level else "net_bp_per_month",
                    "value": float(values[mask].mean()),
                    "unit": "bp",
                    "n_obs": int(mask.sum()),
                    "cost_id": "desk-v1",
                    "code": digest,
                    "status": "ok",
                    "note": "Gross level control used in regression"
                    if level
                    else "USD 3k DV01 unit",
                }
            )
    return rows


def _contract_fields(clock: StudyClock, tapes: Sequence[Tape], start: int, exit_: int) -> Json:
    fields: Json = {}
    for root, tape in zip(ROOTS, tapes, strict=True):
        lo, hi = tape.rolls.searchsorted([start, exit_], side="left")
        start_col = int(tape.rolls.searchsorted(start, side="right"))
        fields[f"{root}_contract_start"] = tape.contracts[start_col][1]
        fields[f"{root}_contract_exit"] = tape.contracts[hi][1]
        fields[f"{root}_roll_sessions"] = "|".join(
            f"{_day(clock.days[tape.rolls[j]])} {tape.contracts[j][1]}>{tape.contracts[j + 1][1]}"
            for j in range(lo, hi)
        )
    return fields


def _month_rows(
    clock: StudyClock,
    tapes: Sequence[Tape],
    base: Signal,
    ledgers: Mapping[str, Ledger],
    hold_bp: Floats,
    *,
    dev: Bools,
) -> list[Json]:
    ledger = ledgers[VARIANTS[0]]
    net_bp, stress_net_bp = ledger.net_bp, ledger.stress_net_bp
    extra = {
        key.rsplit("/", 1)[-1].replace("-", "_"): book.net_bp
        for key, book in ledgers.items()
        if key not in {VARIANTS[0], BENCHMARKS[1]}
    }
    rows: list[Json] = []
    for i, (start, exit_) in enumerate(zip(clock.starts, clock.exits, strict=True)):
        roots = [root for j, root in enumerate(ROOTS) if clock.eligible[i, j]]
        scores: Json = {
            f"{root}_score_pbps": _finite(float(base.scores[i, j])) for j, root in enumerate(ROOTS)
        }
        weights: Json = {
            f"{root}_weight": float(base.weights[i, j]) for j, root in enumerate(ROOTS)
        }
        rows.append(
            {
                "decision_session": _day(clock.days[start]),
                "exit_session": _day(clock.days[exit_]),
                "window": "development" if dev[i] else "validation",
                "status": "scored",
                "reason": "",
                "eligible_roots": "|".join(roots),
                **scores,
                **weights,
                **_contract_fields(clock, tapes, int(start), int(exit_)),
                "turnover": float(ledger.turnover[i]),
                "decision_only_order_units": float(ledger.decision_orders[i].sum()),
                "roll_order_units": float(ledger.roll_orders[i].sum()),
                "order_units": float(ledger.orders[i].sum()),
                "gross_bp": float(ledger.gross_bp[i]),
                "desk_cost_bp": float(ledger.cost_bp[i]),
                "net_bp": float(net_bp[i]),
                "tick_stress_net_bp": float(stress_net_bp[i]),
                "level_basket_gross_bp": float(ledgers[BENCHMARKS[1]].gross_bp[i]),
                "zn_return_bp": float(hold_bp[i, 2]),
                "h1_minus_static_basket_bp": float(net_bp[i] - extra["static_basket"][i]),
                **{f"{key}_net_bp": float(values[i]) for key, values in extra.items()},
            }
        )
    rows.append(
        {
            "decision_session": _day(clock.days[clock.decisions[-1]]),
            "window": "holdout",
            "status": "listed",
            "reason": "January 2023 exit outside the L1 extract",
            "eligible_roots": "|".join(
                root for j, root in enumerate(ROOTS) if clock.eligible[-1, j]
            ),
        }
    )
    return rows


def _hold_returns(clock: StudyClock, chain: Chain) -> Floats:
    hold_bp = chain.index_bp[clock.exits] - chain.index_bp[clock.starts]
    direct = np.array(
        [
            chain.step_bp[start + 1 : exit_ + 1].sum(axis=0)
            for start, exit_ in zip(clock.starts, clock.exits, strict=True)
        ]
    )
    np.testing.assert_allclose(hold_bp, direct, rtol=0, atol=1e-12)
    return hold_bp


def _market_meta() -> dict[str, int]:
    manifest = mmom1.manifest()
    if (
        manifest["study"] != "MMOM-1"
        or manifest["span"] != ["2010-06-07", "2023-01-01"]
        or tuple(manifest["roots"]) != ROOTS
        or manifest["windows"]["development"] != ["2010-06-07", "2018-12-31"]
        or manifest["windows"]["validation"] != ["2019-01-01", "2022-12-31"]
        or tuple(manifest["desk_cost_roots"]) != ROOTS
    ):
        msg = "This replay requires the registered MMOM-1 extract and decision-cost universe"
        raise ValueError(msg)
    return cast("dict[str, int]", manifest["counts"])


def _analyze(
    clock: StudyClock,
    chain: Chain,
    base: Signal,
    ledgers: Mapping[str, Ledger],
    *,
    masks: Mapping[str, Bools],
    hold_bp: Floats,
) -> Json:
    dates = clock.days[clock.exits]
    dev, val = masks["development"], masks["validation"]
    h1 = ledgers[VARIANTS[0]]
    verdict, gates = _kill_criteria(ledgers, dev, val)
    years = dates.year.to_numpy()
    half_1, half_2 = dev & (years <= 2014), dev & (years >= 2015)
    assert (int(half_1.sum()), int(half_2.sum())) == (42, 48)
    lookback_zn_bp = chain.index_bp[clock.starts - 21, 2] - chain.index_bp[clock.starts - 252, 2]
    return {
        "verdict": verdict,
        "kill_criteria": gates,
        "h1": {name: _summary(h1, select, dates) for name, select in masks.items()},
        "development_subperiods": {
            "2011-2014": _summary(h1, half_1, dates),
            "2015-2018": _summary(h1, half_2, dates),
        },
        "benchmarks": {
            name: _benchmark_summary(ledgers, select, dates, hold_bp)
            for name, select in masks.items()
        },
        "diagnostics": {
            name: _diagnostics(
                base, h1, select, dates, hold_bp=hold_bp, lookback_zn_bp=lookback_zn_bp
            )
            for name, select in masks.items()
        },
        "secondary_tests": _secondary_summary(ledgers, masks, dates),
        "deflated_sharpe_h1": {
            name: {
                "registered_trials": _sharpe_deflation(ledgers, select, VARIANTS),
                "all_logged_rules_including_controls": _sharpe_deflation(
                    ledgers, select, (*VARIANTS, *BENCHMARKS)
                ),
            }
            for name, select in masks.items()
        },
        "policy_phases_by_exit_year": {
            **dict.fromkeys((str(year) for year in range(2011, 2016)), "zero lower bound"),
            **dict.fromkeys((str(year) for year in range(2016, 2019)), "hikes"),
            "2019": "cuts",
            "2020": "cuts, then zero lower bound",
            "2021": "zero lower bound",
            "2022": "hikes",
        },
        "power": {
            "registered_sd_bp_per_month": 8.0,
            "registered_dev_mean_for_t_1p5_bp": 1.27,
            "registered_annualized_sharpe_for_t_1p5": 0.55,
            "observed_dev_mean_for_t_1p5_at_hac_se_bp": (
                1.5
                * math.sqrt(
                    QAR.long_run_var(h1.net_bp[dev], _lag(EXPECTED_HOLDS[0])) / EXPECTED_HOLDS[0]
                )
            ),
        },
    }


def _write_outputs(results: Json, months: list[Json], trials: Sequence[Json]) -> None:
    payload = json.dumps(results, indent=2, allow_nan=False) + "\n"
    records = "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    with (OUT / "months.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(months[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(months)
    (OUT / "results.json").write_text(payload, encoding="utf-8")
    (OUT / "trials.jsonl").write_text(records, encoding="utf-8")


def main() -> None:
    """Reproduce the development and validation records using only pre-cut study inputs."""
    _known_answers()
    counts = _market_meta()
    clock, tapes, quality = _read_market(counts)
    masks, accounting = _account_months(clock)
    chain = _chain(tapes, clock.fomc)
    steps_checked = _audit_steps(tapes, chain)
    causal = _assert_price_causal(clock, tapes, chain)
    carry_bp, carry_audit = _carry_data(clock, counts)
    dev = masks["development"]
    weights, base = _weights_by_variant(clock, chain, carry_bp, dev)
    definitions = _definitions(tapes)
    stress = tuple(_stress(clock, tape, col, definitions) for col, tape in enumerate(tapes))
    costs = desk_cost.load(mmom1.study_dir() / "desk_cost.toml")
    desk_bp = np.array([costs[root].order_cost_bp(3.0) for root in ROOTS])
    hold_bp = _hold_returns(clock, chain)
    ledgers = {
        key: _ledger(clock, tapes, stress, w, hold_bp=hold_bp, desk_bp=desk_bp)
        for key, w in weights.items()
    }
    analysis = _analyze(clock, chain, base, ledgers, masks=masks, hold_bp=hold_bp)
    digest = sha256(Path(__file__).read_bytes()).hexdigest()
    results: Json = {
        "study": "MMOM-1",
        "level": "L1",
        "run_id": RUN_ID,
        "code_sha256": digest,
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "order_unit_dv01_usd": UNIT_DV01_USD,
        "n_variants_evaluated": len(VARIANTS),
        "n_secondary_tests": len(VARIANTS) - 1,
        "n_reported_benchmark_books": len(BENCHMARKS),
        "n_trial_records": len(ledgers) * len(masks),
        "month_accounting": accounting,
        "data_quality": {**quality, "mark_quality_by_root": _mark_quality(clock, tapes, stress)},
        "causality": {
            **causal,
            "per_root_grid_steps_replayed": steps_checked,
            "carry_benchmark_as_of": carry_audit,
        },
        **analysis,
    }
    months = _month_rows(clock, tapes, base, ledgers, hold_bp, dev=dev)
    _write_outputs(results, months, _trial_rows(ledgers, masks, digest))


if __name__ == "__main__":
    main()
