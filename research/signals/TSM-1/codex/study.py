"""Replay the registered TSM-1 rules on the holdout-free CARRY-1 extract."""

import hashlib
import json
import math
import runpy
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypedDict

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import t as student_t

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import tsm1
from ustalpha.units import spec

type Floats = npt.NDArray[np.float64]
type Rows = npt.NDArray[np.intp]
type Frequency = Literal["W-FRI", "M"]

HERE = Path(__file__).resolve().parent
RUN_ID = "codex-r1-20261204"
DV01_USD = 1_000 * desk_cost.DECISION_K
DURATION = {"ZT": 1.9, "ZF": 4.1}  # TSM-1 pre-registration, 2026-12-04
NY = "America/New_York"
OHLC = ["open", "high", "low", "close"]
CLOSE = OHLC.index("close")
ONE_MINUTE = pd.Timedelta(minutes=1)
ZT_FINE_TICK = pd.Timestamp("2019-01-14")  # First session on finer grid in the frozen extract.


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """Frozen candidate identity, decision frequency and target transform."""

    candidate_id: str
    root: str = "ZT"
    frequency: Frequency = "W-FRI"
    lookback: int = 21
    style: Literal["sign", "longonly", "scaled", "benchmark"] = "sign"

    @property
    def period(self) -> str:
        """Name of the observation interval for reporting."""
        return "month" if self.frequency == "M" else "week"

    @property
    def periods_per_year(self) -> int:
        """Nominal annualization factor."""
        return 12 if self.frequency == "M" else 52


H1 = Rule(candidate_id="TSM-1/H1/base")
BENCHMARK = Rule(candidate_id="TSM-1/B/always-long", style="benchmark")
SECONDARY = (
    Rule(candidate_id="TSM-1/S1/zf", root="ZF"),
    Rule(candidate_id="TSM-1/S2/monthly", frequency="M"),
    Rule(candidate_id="TSM-1/S3/longonly", style="longonly"),
    Rule(candidate_id="TSM-1/S4/lookback63", lookback=63),
    Rule(candidate_id="TSM-1/S5/scaled", style="scaled"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Sample:
    """Inclusive New York session dates, applied to the decision date."""

    name: str
    first: pd.Timestamp
    last: pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkClock:
    """Metadata-only selection of the close rows available by each UTC mark."""

    sessions: pd.DatetimeIndex
    marks_utc: pd.DatetimeIndex
    front_rows: Rows
    prior_same_contract_rows: Rows
    roll_to_rows: Rows
    rolls_after_mark: npt.NDArray[np.bool_]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Private OHLC in contract points, start-stamped bars made available at bar end."""

    root: str
    prices_points: Floats
    bar_ends_utc: pd.DatetimeIndex
    clock: MarkClock
    audit: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Inference:
    """Tested HAC, Holm and DSR functions from the quant alpha research skill."""

    nw_t: Callable[[Floats, int], float]
    holm: Callable[[list[float]], list[float]]
    dsr: Callable[[Floats, int, float], dict[str, object]]


class Period(TypedDict):
    """One scheduled decision, with unavailable P&L explicitly recorded."""

    decision: pd.Timestamp
    exit: pd.Timestamp | None
    sessions_held: int
    weight: float
    signal_available: bool
    changed: bool
    paid_rolls: int
    fomc: bool
    zt_yield_change_bp: float
    gross_bp: float
    net_bp: float
    stress_bp: float
    exclusions: list[str]


class Metrics(TypedDict):
    """Distribution of a yield-bp P&L series at its registered frequency."""

    n: int
    mean_bp: float | None
    nw_lag: int
    nw_t: float | None
    annual_sharpe: float | None
    hit_rate: float | None


def iso_dates(dates: pd.DatetimeIndex) -> list[str]:
    """Use session date labels without publishing quote values or vendor identifiers."""
    return dates.strftime("%Y-%m-%d").tolist()


def windows() -> tuple[Sample, Sample, pd.Timestamp]:
    """Read the registered decision-date windows and the forbidden first holdout session."""
    raw = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["tsm1"]
    development, validation = (
        Sample(name=name, first=pd.Timestamp(raw[name][0]), last=pd.Timestamp(raw[name][1]))
        for name in ("development", "validation")
    )
    return development, validation, pd.Timestamp(raw["holdout"][0])


def session_marks_utc(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Convert 15:00 New York on each session date to a UTC instant, including DST."""
    return (sessions + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")


def mark_clock(
    bars: pd.DataFrame, sessions: pd.DatetimeIndex
) -> tuple[MarkClock, pd.DatetimeIndex, Rows, pd.DataFrame]:
    """Find both endpoints of each return in the session's dated front contract."""
    starts_utc = pd.DatetimeIndex(bars["ts"])
    bar_ends_utc = starts_utc + ONE_MINUTE
    session_rows = sessions.get_indexer(pd.DatetimeIndex(pd.to_datetime(bars["session_date"])))
    if str(starts_utc.tz) != "UTC" or not starts_utc.is_monotonic_increasing:
        msg = "Expected ordered UTC minute starts"
        raise ValueError(msg)
    if np.any(session_rows < 0) or bars.duplicated(["ts", "instrument_id", "symbol"]).any():
        msg = "Bars outside the extract calendar or duplicate dated-contract minute keys"
        raise ValueError(msg)
    contract = ["instrument_id", "symbol"]
    metadata = bars[contract].assign(session_row=session_rows)
    front = metadata.loc[bars["is_front"]].drop_duplicates().set_index("session_row")
    if not front.index.is_unique:
        msg = "Expected at most one dated front contract per session"
        raise ValueError(msg)

    marks_utc = session_marks_utc(sessions)
    cutoff = marks_utc.take(session_rows)
    in_window = (starts_utc >= cutoff - pd.Timedelta(hours=1)) & (bar_ends_utc <= cutoff)
    keys = ["session_row", *contract]
    candidates = metadata.loc[in_window].drop_duplicates(keys, keep="last")
    mark_keys = pd.MultiIndex.from_frame(candidates[keys])
    marked_rows = pd.Series(candidates.index.to_numpy(dtype=np.intp), index=mark_keys)
    front = front.reindex(range(len(sessions)))

    def locate(days: Rows) -> Rows:
        target = pd.MultiIndex.from_arrays([days, front["instrument_id"], front["symbol"]])
        return np.asarray(marked_rows.reindex(target, fill_value=-1), dtype=np.intp)

    day_rows = np.arange(len(sessions), dtype=np.intp)
    front_rows = locate(day_rows)
    prior_same_contract_rows = locate(day_rows - 1)
    old, new = front["symbol"], front["symbol"].shift(-1)
    roll = (old.notna() & new.notna() & old.ne(new)).to_numpy(dtype=bool)
    roll_to_rows = np.r_[prior_same_contract_rows[1:], -1]
    clock = MarkClock(
        sessions=sessions,
        marks_utc=marks_utc,
        front_rows=front_rows,
        prior_same_contract_rows=prior_same_contract_rows,
        roll_to_rows=roll_to_rows,
        rolls_after_mark=roll,
    )
    return clock, bar_ends_utc, session_rows, front


def roll_clock_audit(
    bars: pd.DataFrame,
    clock: MarkClock,
    bar_ends_utc: pd.DatetimeIndex,
    session_rows: Rows,
    front: pd.DataFrame,
) -> dict[str, object]:
    """Compare the extract's mapped rolls with the volume leader observable at 15:00."""
    through_mark = bar_ends_utc <= clock.marks_utc.take(session_rows)
    partial = bars.loc[through_mark, ["symbol", "volume"]].assign(
        session_row=session_rows[through_mark]
    )
    totals = partial.groupby(["session_row", "symbol"], as_index=False).agg(
        volume=("volume", "sum")
    )
    leaders = (
        totals.sort_values("volume", ascending=False, kind="stable")
        .drop_duplicates("session_row")
        .set_index("session_row")["symbol"]
        .reindex(front.index)
    )
    old, new = front["symbol"], front["symbol"].shift(-1)
    comparable = (clock.front_rows >= 0) & old.notna() & new.notna()
    return {
        "observable_front_switch_absent_from_mapping": iso_dates(
            clock.sessions[comparable & old.eq(new) & leaders.notna() & old.ne(leaders)]
        ),
        "mapped_roll_not_led_by_incoming_at_1500": iso_dates(
            clock.sessions[comparable & clock.rolls_after_mark & new.ne(leaders)]
        ),
    }


def load_market(
    root: str, sessions: pd.DatetimeIndex, expected_rows: int, forbidden: pd.Timestamp
) -> Market:
    """Load one frozen root and audit eligible marks, stale marks and mapped rolls."""
    bars = tsm1.bars_1m(root).reset_index(drop=True)
    clock, ends, rows, front = mark_clock(bars, sessions)
    forbidden_utc = forbidden.tz_localize(NY).tz_convert("UTC")
    if len(bars) != expected_rows or ends[-1] >= forbidden_utc:
        msg = f"{root} bars disagree with the frozen extract manifest or the holdout cutoff"
        raise ValueError(msg)
    prices_points = bars[OHLC].to_numpy(dtype=np.float64, copy=True)
    if not np.isfinite(prices_points).all() or np.any(prices_points <= 0):
        msg = f"{root} has nonpositive or nonfinite OHLC"
        raise ValueError(msg)
    marked = clock.front_rows >= 0
    age = clock.marks_utc[marked] - ends.take(clock.front_rows[marked])
    roll_to_marked = clock.rolls_after_mark & (clock.roll_to_rows >= 0)
    roll_to_age = clock.marks_utc[roll_to_marked] - ends.take(clock.roll_to_rows[roll_to_marked])
    audit = {
        "bars": len(bars),
        "missing_front_session_dates": iso_dates(sessions[front["symbol"].isna()]),
        "missing_front_mark_session_dates": iso_dates(sessions[~marked]),
        "fallback_front_marks": int((age > pd.Timedelta(0)).sum()),
        "max_front_fallback_minutes": float(age.max() / ONE_MINUTE),
        "mapped_rolls": int(clock.rolls_after_mark.sum()),
        "missing_roll_pair_session_dates": iso_dates(
            sessions[clock.rolls_after_mark & (~marked | ~roll_to_marked)]
        ),
        "fallback_incoming_roll_marks": int((roll_to_age > pd.Timedelta(0)).sum()),
        **roll_clock_audit(bars, clock, ends, rows, front),
    }
    if root == "ZT":
        grid = prices_points[:, CLOSE] * 128  # Old grid, inferred from the frozen bars.
        off_old_grid = grid != np.rint(grid)
        first_fine = sessions[rows[np.flatnonzero(off_old_grid)[0]]]
        if first_fine != ZT_FINE_TICK:
            msg = "The observed ZT price-grid change disagrees with the tick-v1 schedule"
            raise ValueError(msg)
        audit["first_session_on_finer_tick_grid"] = str(ZT_FINE_TICK.date())
    return Market(
        root=root, prices_points=prices_points, bar_ends_utc=ends, clock=clock, audit=audit
    )


def mark_points(prices_points: Floats, rows: Rows) -> Floats:
    """Return the selected close in contract points or NaN for an absent afternoon mark."""
    return np.where(rows >= 0, prices_points[rows, CLOSE], np.nan)


def daily_returns(market: Market, prices_points: Floats) -> pd.Series[float]:
    """Yield-bp gains for a long position, available at the current day's 15:00 mark."""
    clock = market.clock
    current = mark_points(prices_points, clock.front_rows)
    previous = mark_points(prices_points, clock.prior_same_contract_rows)
    return pd.Series(
        (current / previous - 1) * 10_000 / DURATION[market.root], index=clock.marks_utc
    )


def decision_clock(clock: MarkClock, frequency: Frequency) -> pd.DatetimeIndex:
    """Choose each scheduled period's last session independently of mark availability."""
    periods = clock.sessions.to_period(frequency)
    scheduled = periods[~periods.duplicated(keep="last")]
    if not scheduled.equals(pd.period_range(periods[0], periods[-1], freq=frequency)):
        msg = f"The extract calendar omits an entire {frequency} decision period"
        raise ValueError(msg)
    return clock.marks_utc[~periods.duplicated(keep="last")]


def targets(returns_bp: pd.Series[float], scheduled: pd.DatetimeIndex, rule: Rule) -> pd.DataFrame:
    """Return signal in yield bp and signed weight at t using only returns through t."""
    decisions = scheduled.intersection(pd.DatetimeIndex(returns_bp.index))
    signal_bp = (
        returns_bp.rolling(rule.lookback, min_periods=rule.lookback).sum().reindex(decisions)
    )
    match rule.style:
        case "scaled":
            prior_sd_bp = signal_bp.expanding(min_periods=2).std(ddof=1).shift(1)
            weight = signal_bp.div(prior_sd_bp.where(prior_sd_bp > 0)).clip(-1, 1).fillna(0)
        case "longonly":
            weight = signal_bp.gt(0).astype(float)
        case "benchmark":
            weight = pd.Series(1.0, index=decisions)
        case "sign":
            weight = np.sign(signal_bp.fillna(0))
    return pd.DataFrame({"signal_bp": signal_bp, "weight": weight})


def held_weights(
    candidate: pd.Series[float], clock: MarkClock, *, always_long: bool
) -> pd.Series[float]:
    """Carry the signed exposure through unmarked decisions, including flats of exactly zero."""
    if always_long:
        return pd.Series(1.0, index=clock.marks_utc)
    midday_target = candidate.reindex(clock.marks_utc).where(clock.front_rows >= 0)
    return midday_target.ffill().fillna(0.0)


def verify_future_prices(
    market: Market, schedules: list[tuple[Rule, pd.DatetimeIndex]]
) -> dict[str, object]:
    """Corrupt all future raw OHLC for every registered decision and compare prior targets."""
    rng = np.random.default_rng(711)
    raw = market.prices_points
    changed = raw.copy()
    original = daily_returns(market, raw)
    expected = [targets(original, dates, rule) for rule, dates in schedules]
    cuts = pd.DatetimeIndex(sorted({cut for _, dates in schedules for cut in dates}))
    right = len(raw)
    bar_cut_pairs = 0
    for cut in reversed(cuts):
        left = int(market.bar_ends_utc.searchsorted(cut, side="right"))
        # Iterate backward so an already-corrupted suffix stays corrupted at all earlier cuts.
        changed[left:right] *= rng.uniform(1.25, 4.75, size=(right - left, 1))
        right = left
        bar_cut_pairs += len(raw) - left
        perturbed = daily_returns(market, changed).loc[:cut]
        for (rule, dates), baseline in zip(schedules, expected, strict=True):
            observed = targets(perturbed, dates, rule)
            pd.testing.assert_frame_equal(
                observed, baseline.loc[:cut], check_exact=True, check_freq=False
            )
            base_held = held_weights(baseline["weight"], market.clock, always_long=False)
            new_held = held_weights(observed["weight"], market.clock, always_long=False)
            pd.testing.assert_series_equal(
                new_held.loc[:cut], base_held.loc[:cut], check_exact=True
            )
    return {
        "status": "passed",
        "cutoffs_checked": len(cuts),
        "future_bar_cutoff_pairs": bar_cut_pairs,
        "future_ohlc_value_cutoff_pairs": bar_cut_pairs * len(OHLC),
        "candidate_ids": [rule.candidate_id for rule, _ in schedules],
    }


def stress_per_order_bp(root: str, sessions: pd.DatetimeIndex, prices_points: Floats) -> Floats:
    """Half of tick-v1 in yield bp at each leg's mark and trade-date tick size."""
    contract = spec(root)
    use_old_tick = (root == "ZT") & (sessions < ZT_FINE_TICK)
    tick_usd = np.where(use_old_tick, 2 * contract.tick_usd, contract.tick_usd)
    contract_dv01_usd = prices_points * contract.point_usd * DURATION[root] / 10_000
    return (tick_usd + 2.50) / (2 * contract_dv01_usd)


def order_ledger(
    market: Market, weights: pd.Series[float], *, initial_weight: float = 0.0
) -> pd.DataFrame:
    """Charge each old/new roll leg or the absolute same-contract target change once."""
    clock = market.clock
    before = weights.shift(1, fill_value=initial_weight).to_numpy(dtype=float)
    after = weights.to_numpy(dtype=float)
    rolls = clock.rolls_after_mark
    keep = np.where(rolls | (before * after <= 0), 0.0, np.minimum(np.abs(before), np.abs(after)))
    close_units = np.abs(before) - keep
    open_units = np.abs(after) - keep
    front_px = mark_points(market.prices_points, clock.front_rows)
    incoming_px = mark_points(market.prices_points, clock.roll_to_rows)
    front_order_bp = stress_per_order_bp(market.root, clock.sessions, front_px)
    enter_order_bp = stress_per_order_bp(
        market.root, clock.sessions, np.where(rolls, incoming_px, front_px)
    )
    return pd.DataFrame(
        {
            "target_changed": before != after,
            "close_units": close_units,
            "open_units": open_units,
            "paid_roll": rolls & (close_units + open_units > 0),
            "close_stress_bp": np.where(close_units > 0, close_units * front_order_bp, 0.0),
            "open_stress_bp": np.where(open_units > 0, open_units * enter_order_bp, 0.0),
            "missing_roll_leg": rolls & (~np.isfinite(front_px) | ~np.isfinite(incoming_px)),
        },
        index=clock.marks_utc,
    )


def fomc_dates(last_session: pd.Timestamp) -> pd.DatetimeIndex:
    """Return scheduled and unscheduled statement dates inside the available history."""
    calendar = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv", parse_dates=["date"])
    is_statement = calendar["kind"].isin(["statement", "unscheduled_statement"])
    dates = pd.DatetimeIndex(calendar.loc[is_statement & calendar["date"].le(last_session), "date"])
    return dates.unique().sort_values()


def make_period(
    market: Market,
    weights: pd.Series[float],
    orders: pd.DataFrame,
    returns_bp: pd.Series[float],
    *,
    statement_days: pd.DatetimeIndex,
    desk_order_bp: float,
    start_row: int,
    end_row: int,
    has_signal: bool,
    always_long: bool,
) -> Period:
    """Book opening orders on [entry, exit) and closing orders and returns on (entry, exit]."""
    clock = market.clock
    decision = clock.sessions[start_row]
    end = clock.sessions[end_row] if end_row >= 0 else None
    weight = float(weights.iloc[start_row])
    row = Period(
        decision=decision,
        exit=end,
        sessions_held=0,
        weight=weight,
        signal_available=has_signal,
        changed=bool(orders["target_changed"].iloc[start_row]) and not always_long,
        paid_rolls=0,
        fomc=False,
        zt_yield_change_bp=math.nan,
        gross_bp=math.nan,
        net_bp=math.nan,
        stress_bp=math.nan,
        exclusions=[],
    )
    if end is None:
        row["exclusions"] = ["no_next_decision_in_extract"]
        return row

    path = returns_bp.iloc[start_row + 1 : end_row + 1]
    opening_orders = orders.iloc[start_row:end_row]
    closing_orders = orders.iloc[start_row + 1 : end_row + 1]
    exclusions = {
        "decision_mark_missing": clock.front_rows[start_row] < 0,
        "exit_mark_missing": clock.front_rows[end_row] < 0,
        "same_contract_return_missing": path.isna().any(),
        "roll_mark_pair_missing": opening_orders["missing_roll_leg"].any(),
    }
    row["exclusions"] = [reason for reason, present in exclusions.items() if present]
    if row["exclusions"]:
        return row

    leg_return_bp = float(path.sum())
    desk_units = float(opening_orders["open_units"].sum() + closing_orders["close_units"].sum())
    stress_cost_bp = float(
        opening_orders["open_stress_bp"].sum() + closing_orders["close_stress_bp"].sum()
    )
    gross_bp = weight * leg_return_bp
    row["sessions_held"] = end_row - start_row
    row["paid_rolls"] = int(opening_orders["paid_roll"].sum())
    row["fomc"] = bool(((statement_days > decision) & (statement_days <= end)).any())
    row["zt_yield_change_bp"] = -leg_return_bp if market.root == "ZT" else math.nan
    row["gross_bp"] = gross_bp
    row["net_bp"] = gross_bp - desk_units * desk_order_bp
    row["stress_bp"] = gross_bp - stress_cost_bp
    return row


def replay(
    market: Market,
    returns_bp: pd.Series[float],
    rule: Rule,
    source: pd.DatetimeIndex,
    last_evaluation: pd.Timestamp,
    *,
    statement_days: pd.DatetimeIndex,
    desk_order_bp: float,
) -> pd.DataFrame:
    """Replay through the last scored decision's exit, without using outcomes for sizing."""
    clock = market.clock
    starts = source[source <= last_evaluation]
    start_rows = clock.marks_utc.get_indexer(starts)
    next_rows = clock.marks_utc.get_indexer(source[1:])
    next_rows = np.r_[next_rows, -1][: len(starts)]
    always_long = rule.style == "benchmark"
    plan = targets(returns_bp, source[: len(starts) + 1], rule)
    order_targets = plan["weight"]
    if not always_long and plan.index[-1] == source[-1]:
        # Liquidate the incumbent at the final mark, with no subsequent full hold to score.
        order_targets = order_targets.mask(order_targets.index == source[-1], 0.0)
    held = held_weights(order_targets, clock, always_long=always_long)
    orders = order_ledger(market, held, initial_weight=float(always_long))
    rows = [
        make_period(
            market,
            held,
            orders,
            returns_bp,
            statement_days=statement_days,
            desk_order_bp=desk_order_bp,
            start_row=int(start),
            end_row=int(end),
            has_signal=bool(available),
            always_long=always_long,
        )
        for start, end, available in zip(
            start_rows, next_rows, plan["signal_bp"].reindex(starts).notna(), strict=True
        )
    ]
    return pd.DataFrame(rows).set_index("decision")


def subset(frame: pd.DataFrame, sample: Sample) -> pd.DataFrame:
    """Select a window by the NY decision date regardless of label completion time."""
    return frame.loc[sample.first : sample.last]


def valid_periods(frame: pd.DataFrame) -> pd.DataFrame:
    """Require every scheduled decision to be measured or have a listed exclusion."""
    eligible = frame["exclusions"].map(len).eq(0)
    pnl = frame[["net_bp", "gross_bp", "stress_bp"]].to_numpy(dtype=np.float64)
    np.testing.assert_array_equal(eligible, np.isfinite(pnl).all(axis=1))
    used = frame.loc[eligible]
    weights = used["weight"]
    active_and_flat = int((weights > 0).sum() + (weights < 0).sum() + (weights == 0).sum())
    assert len(frame) == active_and_flat + int((~eligible).sum())
    assert used.loc[weights.eq(0), ["gross_bp", "net_bp", "stress_bp"]].eq(0).all().all()
    return used


def optional_number(value: float) -> float | None:
    """Convert undefined statistics to JSON null."""
    return float(value) if math.isfinite(value) else None


def metrics(series: pd.Series[float], rate: int, inference: Inference) -> Metrics:
    """Compute ordered-period P&L statistics using the registered Bartlett lag floor."""
    x = np.asarray(series, dtype=np.float64)
    n = len(x)
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    mean_bp = float(x.mean()) if n else math.nan
    sd_bp = float(x.std(ddof=1)) if n > 1 else math.nan
    sharpe = mean_bp / sd_bp * math.sqrt(rate) if sd_bp > 0 else math.nan
    return {
        "n": n,
        "mean_bp": optional_number(mean_bp),
        "nw_lag": lag,
        "nw_t": optional_number(inference.nw_t(x, lag)),
        "annual_sharpe": optional_number(sharpe),
        "hit_rate": float((x > 0).mean()) if n else None,
    }


def breakdown(
    series: pd.Series[float], sessions_held: pd.Series[int], rate: int, inference: Inference
) -> dict[str, object]:
    """Report concentration, year statistics and the fixed-DV01 USD equivalents."""
    dates = pd.DatetimeIndex(series.index)
    year = dates.year
    years = sorted(set(year.tolist()))
    stat = metrics(series, rate, inference)
    loo = {str(y): metrics(series.loc[year != y], rate, inference)["nw_t"] for y in years}
    loo_values = [t for t in loo.values() if t is not None]
    extremes: dict[str, dict[str, str | float | None] | None] = {"best": None, "worst": None}
    if stat["n"]:
        xs = series.to_numpy(dtype=np.float64)
        extremes = {
            label: {
                "decision_date": str(dates[i].date()),
                "pnl_bp": float(xs[i]),
                "mean_without_bp": optional_number(float(series.drop(index=dates[i]).mean())),
            }
            for label, i in (("best", int(np.argmax(xs))), ("worst", int(np.argmin(xs))))
        }
    mean_bp = stat["mean_bp"]
    session_count = float(sessions_held.sum())
    return {
        **stat,
        "mean_usd_per_period": mean_bp * DV01_USD if mean_bp is not None else None,
        "mean_usd_per_session_held": float(series.sum()) * DV01_USD / session_count
        if session_count
        else None,
        **extremes,
        "leave_one_year_out_nw_t": loo,
        "leave_one_year_out_nw_t_range": [min(loo_values), max(loo_values)] if loo_values else None,
        "by_year": {str(y): metrics(series.loc[year == y], rate, inference) for y in years},
    }


def summarize(frame: pd.DataFrame, rule: Rule, inference: Inference) -> dict[str, object]:
    """Report sample coverage, position mix, and gross, desk-v1 and tick-v1 P&L."""
    used = valid_periods(frame)
    position = used["weight"]
    side_masks = {"long": position > 0, "short": position < 0, "flat": position == 0}
    rate = rule.periods_per_year
    excluded = frame.loc[frame.index.difference(used.index)]
    return {
        "period": rule.period,
        "scheduled_periods": len(frame),
        f"{rule.period}s": len(used),
        "first_decision_date": str(used.index[0].date()),
        "last_decision_date": str(used.index[-1].date()),
        "last_exit_date": str(used["exit"].iloc[-1].date()),
        "sessions_held": int(used["sessions_held"].sum()),
        "position_changes": int(used["changed"].sum()),
        "paid_rolls": int(used["paid_rolls"].sum()),
        "counts": {side: int(mask.sum()) for side, mask in side_masks.items()},
        "shares": {side: float(mask.mean()) for side, mask in side_masks.items()},
        "flat_without_valid_signal": int(((position == 0) & ~used["signal_available"]).sum()),
        "exclusions": [
            {
                "decision_date": str(date.date()),
                "exit_date": str(end.date()) if pd.notna(end) else None,
                "reasons": reasons,
            }
            for date, end, reasons in zip(
                excluded.index, excluded["exit"], excluded["exclusions"], strict=True
            )
        ],
        "gross": breakdown(used["gross_bp"], used["sessions_held"], rate, inference),
        "desk_net": breakdown(used["net_bp"], used["sessions_held"], rate, inference),
        "stress_net": breakdown(used["stress_bp"], used["sessions_held"], rate, inference),
        "desk_net_by_side": {
            side: metrics(used.loc[mask, "net_bp"], rate, inference)
            for side, mask in side_masks.items()
        },
    }


def registered_gates(development: Metrics, validation: Metrics) -> dict[str, object]:
    """Apply the two L1 gates and report whether the L2 gate was reached."""
    dev_mean, dev_t = development["mean_bp"], development["nw_t"]
    val_mean = validation["mean_bp"]
    dev_pass = dev_mean is not None and dev_mean > 0 and dev_t is not None and dev_t >= 1.5
    val_pass = val_mean is not None and val_mean > 0
    return {
        "1_development": {
            "condition_to_pass": "mean weekly desk net > 0 bp and NW t >= 1.5",
            "mean_weekly_net_bp": dev_mean,
            "nw_t": dev_t,
            "status": "pass" if dev_pass else "reject",
        },
        "2_validation": {
            "condition_to_pass": "mean weekly desk net > 0 bp",
            "mean_weekly_net_bp": val_mean,
            "status": "pass" if val_pass else "reject",
        },
        "3_l2": {
            "status": "eligible_for_blind_replication" if dev_pass and val_pass else "not_reached",
            "holdout": "unrun",
        },
        "verdict": "research-pass" if dev_pass and val_pass else "reject",
    }


def trial_record(rule: Rule, sample: Sample, stat: Metrics, code_sha256: str) -> dict[str, object]:
    """Write one canonical candidate/window record with the primary net mean and HAC t."""
    note = f"NW t = {stat['nw_t']}. Fixed USD 3k DV01 unit. Observations are {rule.period}ly."
    return {
        "candidate_id": rule.candidate_id,
        "run_id": RUN_ID,
        "sample": sample.name,
        "metric": f"net_bp_per_{rule.period}",
        "value": stat["mean_bp"],
        "unit": f"yield bp/{rule.period}",
        "n_obs": stat["n"],
        "cost_id": "desk-v1",
        "code": code_sha256,
        "status": "ok" if stat["nw_t"] is not None else "failed",
        "note": note,
    }


def headline_comparisons(
    strategy: pd.DataFrame, benchmark: pd.DataFrame, inference: Inference
) -> tuple[dict[str, object], dict[str, object]]:
    """Compare paired benchmark P&L and run both registered H1 diagnostics."""
    h1, passive = valid_periods(strategy), valid_periods(benchmark)
    pd.testing.assert_index_equal(h1.index, passive.index)
    pd.testing.assert_series_equal(h1["exit"], passive["exit"])
    difference = h1["net_bp"] - passive["net_bp"]
    other = h1.loc[~h1["fomc"]]
    paired = breakdown(difference, h1["sessions_held"], 52, inference)
    diagnostics = {
        "fomc_statement_weeks_removed": len(h1) - len(other),
        "desk_net_without_fomc": breakdown(other["net_bp"], other["sessions_held"], 52, inference),
        "pearson_net_with_zt_yield_change": optional_number(
            float(h1["net_bp"].corr(h1["zt_yield_change_bp"]))
        ),
    }
    return paired, diagnostics


def multiplicity(
    ledgers: Mapping[Rule, pd.DataFrame], sample: Sample, inference: Inference
) -> tuple[dict[str, dict[str, float]], float]:
    """Compute the five one-sided Holm p-values and six-rule annual Sharpe dispersion."""
    rules = (H1, *SECONDARY)
    trials = {
        rule: metrics(
            valid_periods(subset(ledgers[rule], sample))["net_bp"], rule.periods_per_year, inference
        )
        for rule in rules
    }
    raw_p = [
        float(student_t.sf(t, trials[rule]["n"] - 1))
        if (t := trials[rule]["nw_t"]) is not None
        else 1.0
        for rule in SECONDARY
    ]
    adjustments = {
        rule.candidate_id: {"one_sided_p": raw, "holm_p": adjusted}
        for rule, raw, adjusted in zip(SECONDARY, raw_p, inference.holm(raw_p), strict=True)
    }
    sh = np.asarray([trials[rule]["annual_sharpe"] for rule in rules], dtype=float)
    if not np.isfinite(sh).all():
        msg = "Annual Sharpe dispersion needs all six pre-registered strategies"
        raise ValueError(msg)
    return adjustments, float(sh.std(ddof=1))


def strategy_dsr(
    frame: pd.DataFrame, rule: Rule, annual_sd: float, inference: Inference
) -> dict[str, object]:
    """Apply the development trial dispersion in this rule's native period Sharpe units."""
    values = np.asarray(valid_periods(frame)["net_bp"], dtype=np.float64)
    result = inference.dsr(values, 1 + len(SECONDARY), annual_sd / math.sqrt(rule.periods_per_year))
    return {key: optional_number(v) if isinstance(v, float) else v for key, v in result.items()}


def simulate_root(
    market: Market, development: Sample, validation: Sample, desk_order_bp: float
) -> tuple[dict[Rule, pd.DataFrame], dict[str, object]]:
    """Run the registered rules on one root and audit all scored decision clocks."""
    rules = tuple(rule for rule in (H1, BENCHMARK, *SECONDARY) if rule.root == market.root)
    frequencies: tuple[Frequency, ...] = ("W-FRI", "M")
    dates = {frequency: decision_clock(market.clock, frequency) for frequency in frequencies}
    dev_end, val_end = session_marks_utc(pd.DatetimeIndex([development.last, validation.last]))
    limits = {rule: val_end if rule in (H1, BENCHMARK) else dev_end for rule in rules}
    schedules = [
        (rule, dates[rule.frequency][dates[rule.frequency] <= limits[rule]])
        for rule in rules
        if rule != BENCHMARK
    ]
    audit = verify_future_prices(market, schedules)
    returns_bp = daily_returns(market, market.prices_points)
    statements = fomc_dates(market.clock.sessions[-1])
    ledgers = {
        rule: replay(
            market,
            returns_bp,
            rule,
            dates[rule.frequency],
            limits[rule],
            statement_days=statements,
            desk_order_bp=desk_order_bp,
        )
        for rule in rules
    }
    return ledgers, {**market.audit, "price_perturbation": audit}


def validate_fixtures() -> None:
    """Test the minute boundary, same-contract roll returns, netted orders and causal scaling."""
    sessions = pd.bdate_range("2022-03-10", periods=4)
    marks = session_marks_utc(sessions)
    assert [t.hour for t in marks] == [20, 20, 19, 19]
    fixtures = [
        (0, "old", 1, True, 1, 100.0),
        (1, "old", 1, True, 2, 101.0),
        (1, "new", 2, False, 1, 150.0),
        (1, "old", 1, True, 0, 777.0),
        (2, "new", 2, True, 1, 151.0),
        (3, "new", 2, True, 61, 155.0),
    ]
    rows = [
        (marks[d] - minute * ONE_MINUTE, sessions[d].date(), symbol, contract, front, price)
        for d, symbol, contract, front, minute, price in fixtures
    ]
    bars = pd.DataFrame(
        sorted(rows), columns=["ts", "session_date", "symbol", "instrument_id", "is_front", "close"]
    )
    clock, ends, _, _ = mark_clock(bars, sessions)
    points = np.repeat(bars[["close"]].to_numpy(dtype=float), len(OHLC), axis=1)
    market = Market(root="ZT", prices_points=points, bar_ends_utc=ends, clock=clock, audit={})
    np.testing.assert_allclose(
        daily_returns(market, points),
        [np.nan, (101 / 100 - 1) * 10_000 / 1.9, (151 / 150 - 1) * 10_000 / 1.9, np.nan],
    )
    orders = order_ledger(market, pd.Series([1.0, -1.0, 0.25, 0.25], index=marks))
    np.testing.assert_array_equal(orders["open_units"], [1.0, 1.0, 0.25, 0.0])
    np.testing.assert_array_equal(orders["close_units"], [0.0, 1.0, 1.0, 0.0])
    assert orders["paid_roll"].tolist() == [False, True, False, False]

    dates = pd.date_range("2022-01-01", periods=105, tz="UTC")
    bp = pd.DataFrame({"daily_bp": np.sin(np.arange(len(dates), dtype=float))}, index=dates)
    decision_dates = dates[::5]

    def scaled(frame: pd.DataFrame) -> pd.DataFrame:
        return targets(frame["daily_bp"], decision_dates, SECONDARY[-1])

    assert_causal(scaled, bp)
    out = scaled(bp)
    weights = out["weight"].to_numpy(dtype=float)
    assert not weights[:6].any()
    earlier = out["signal_bp"].dropna().iloc[:2]
    expected = float(np.clip(out["signal_bp"].iloc[6] / earlier.std(ddof=1), -1.0, 1.0))
    np.testing.assert_allclose(weights[6], expected)


def main() -> None:
    """Read the frozen extract and write deterministic, public results and trial records."""
    validate_fixtures()
    toolkit = runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))
    inference = Inference(
        nw_t=toolkit["nw_t_mean"], holm=toolkit["adjust_pvalues"], dsr=toolkit["dsr"]
    )
    development, validation, forbidden = windows()
    manifest = tsm1.manifest()
    if manifest["study"] != "CARRY-1" or manifest["span"] != [
        str(development.first.date()),
        str(forbidden.date()),
    ]:
        msg = "Expected the holdout-free CARRY-1 extract registered for TSM-1"
        raise ValueError(msg)
    sessions = pd.DatetimeIndex(pd.to_datetime(tsm1.sessions()["session_date"])).sort_values()
    if (
        sessions.empty
        or sessions.has_duplicates
        or sessions[0] != development.first
        or sessions[-1] >= forbidden
    ):
        msg = "Unexpected date bounds or duplicate sessions in the CARRY-1 extract"
        raise ValueError(msg)
    cost_models = desk_cost.load(tsm1.study_dir() / "desk_cost.toml")
    ledgers: dict[Rule, pd.DataFrame] = {}
    audit: dict[str, object] = {}
    for root in DURATION:
        market = load_market(root, sessions, int(manifest["counts"][f"bars_1m/{root}"]), forbidden)
        root_ledgers, root_audit = simulate_root(
            market, development, validation, cost_models[root].order_cost_bp(desk_cost.DECISION_K)
        )
        ledgers.update(root_ledgers)
        audit[root] = root_audit
        del market

    pvalues, annual_sd = multiplicity(ledgers, development, inference)
    output: dict[str, object] = {
        "study": "TSM-1",
        "run_id": RUN_ID,
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "decision_dv01_usd": DV01_USD,
        "n_variants_evaluated": 1 + len(SECONDARY),
        "development_cross_trial_annual_sharpe_sd": annual_sd,
        "extract": {
            "id": tsm1.EXTRACT,
            "start_inclusive": str(development.first.date()),
            "end_exclusive": str(forbidden.date()),
            "sessions": len(sessions),
            "last_session": str(sessions[-1].date()),
            "weekend_session_labels": iso_dates(sessions[sessions.day_of_week >= 5]),
            "roots": audit,
        },
    }
    h1_summary, benchmark_summary, diagnostics, secondary = {}, {}, {}, {}
    h1_stats: dict[str, Metrics] = {}
    code_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output["code_sha256"] = code_sha256
    records: list[dict[str, object]] = []
    for sample in (development, validation):
        strategy, benchmark = (subset(ledgers[rule], sample) for rule in (H1, BENCHMARK))
        h1_summary[sample.name] = {
            **summarize(strategy, H1, inference),
            "deflated_sharpe": strategy_dsr(strategy, H1, annual_sd, inference),
        }
        paired, diagnostics[sample.name] = headline_comparisons(strategy, benchmark, inference)
        benchmark_summary[sample.name] = {
            "always_long": summarize(benchmark, BENCHMARK, inference),
            "h1_minus_always_long": paired,
        }
        for rule, frame in zip((H1, BENCHMARK), (strategy, benchmark), strict=True):
            stat = metrics(valid_periods(frame)["net_bp"], rule.periods_per_year, inference)
            records.append(trial_record(rule, sample, stat, code_sha256))
            if rule == H1:
                h1_stats[sample.name] = stat
    for rule in SECONDARY:
        frame = subset(ledgers[rule], development)
        used = valid_periods(frame)
        stat = metrics(used["net_bp"], rule.periods_per_year, inference)
        secondary[rule.candidate_id] = {
            **summarize(frame, rule, inference),
            **pvalues[rule.candidate_id],
            "deflated_sharpe": strategy_dsr(frame, rule, annual_sd, inference),
        }
        records.append(trial_record(rule, development, stat, code_sha256))
    output.update(
        h1=h1_summary,
        benchmark=benchmark_summary,
        diagnostics=diagnostics,
        secondary=secondary,
        kill_criteria=registered_gates(h1_stats[development.name], h1_stats[validation.name]),
    )
    (HERE / "results.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(record, allow_nan=False) + "\n" for record in records)
    )


if __name__ == "__main__":
    main()
