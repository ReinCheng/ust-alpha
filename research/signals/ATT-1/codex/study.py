"""Run ATT-1 on the development and validation extract and write results.json."""

import hashlib
import json
import math
import os
import tomllib
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from functools import partial
from pathlib import Path
from runpy import run_path
from typing import Literal, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import att1
from ustalpha.units import FloatArray, spec

OUTPUT = Path(__file__).resolve().parent
SKILLS = REPO_ROOT / ".claude" / "skills"
NY = ZoneInfo("America/New_York")
MINUTE_NS = 60_000_000_000
MORNING_START = time(6)
MORNING_END = time(8, 25)
REACTION_START = time(8, 30)
REACTION_END = time(8, 35)
EARLY_ENTRY = time(8, 45)
AFTERNOON = time(15)
BASELINE_SESSIONS = 20
MIN_EARLIER_EVENTS = 24
MAIN_RELEASES = frozenset({"empsit", "cpi", "ppi"})
MORE_RELEASES = MAIN_RELEASES | {"ximpim", "eci"}
DURATION = {"ZF": 4.1, "ZN": 6.3, "ZB": 13.5}  # Registered ZN; GK-112 conventions for ZF and ZB.
DELIVERY_MONTHS = {"H": 3, "M": 6, "U": 9, "Z": 12}
OBSERVED_WINDOWS = ("development", "validation")
REGIMES = (
    ("2010-2015 zero lower bound", date(2010, 1, 1), date(2015, 12, 31)),
    ("2016-2021", date(2016, 1, 1), date(2021, 12, 31)),
    ("2022 Jan-Feb transition", date(2022, 1, 1), date(2022, 2, 28)),
    ("2022 Mar-2024 Sep hiking and plateau", date(2022, 3, 1), date(2024, 9, 30)),
    ("After 2024 Sep", date(2024, 10, 1), date.max),
)

type Root = Literal["ZN", "ZF", "ZB"]
type Band = tuple[date, date]
type Calendar = dict[date, tuple[str, ...]]
type Contract = tuple[int, str, int]
type Window = Literal["development", "validation", "holdout"]


class QuantStats(TypedDict):
    """Call signatures of the checked-in quant alpha research estimators."""

    nw_lags: Callable[[int, int], int]
    nw_t_mean: Callable[[FloatArray, int], float]
    adjust_pvalues: Callable[[Sequence[float], str], list[float]]
    dsr: Callable[[FloatArray, int, float], dict[str, float]]


class DeliveryDates(Protocol):
    """First-notice field from the checked-in delivery calendar."""

    @property
    def first_notice(self) -> str:
        """First notice as an ISO date."""
        ...


type DeliveryCalendar = Callable[[str, int, int], DeliveryDates]


@dataclass(frozen=True, slots=True, kw_only=True)
class Windows:
    """Inclusive research dates from the ATT-1 holdout declaration."""

    development: Band
    validation: Band
    holdout: Band

    def window(self, day: date) -> Window:
        """Return the research window containing a session or event date."""
        if day <= self.development[1]:
            return "development"
        if day <= self.validation[1]:
            return "validation"
        return "holdout"


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One registered strategy cell with New York clock times and session offsets."""

    key: str
    hypothesis: Literal["H1", "H2"]
    entry_sessions: int
    entry_clock: time
    exit_sessions: int = 5
    root: Root = "ZN"
    activity: Literal["volume", "variance"] = "volume"
    tail: float = 0.30
    expanded_calendar: bool = False


H1 = Rule(key="H1", hypothesis="H1", entry_sessions=1, entry_clock=AFTERNOON)
H2 = Rule(key="H2", hypothesis="H2", entry_sessions=0, entry_clock=EARLY_ENTRY)
SECONDARY = (
    replace(H1, key="S01_variance_H1", activity="variance"),
    replace(H2, key="S02_variance_H2", activity="variance"),
    replace(H1, key="S03_tail20_H1", tail=0.20),
    replace(H2, key="S04_tail20_H2", tail=0.20),
    replace(H1, key="S05_exit_T3_H1", exit_sessions=3),
    replace(H1, key="S06_entry_T0_H1", entry_sessions=0),
    replace(H1, key="S07_expanded_BLS_H1", expanded_calendar=True),
    replace(H2, key="S08_expanded_BLS_H2", expanded_calendar=True),
    replace(H1, key="S09_ZF_H1", root="ZF"),
    replace(H2, key="S10_ZF_H2", root="ZF"),
    replace(H1, key="S11_ZB_H1", root="ZB"),
    replace(H2, key="S12_ZB_H2", root="ZB"),
)
RULES = (H1, H2, *SECONDARY)


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """A contract price in points and the age of its source in minutes."""

    price: float
    exact_open: bool
    age_min: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    """Market observations for the chosen contract on one CME trade date."""

    contract: Contract
    volume_contracts: float
    variance: float
    before_release: Mark | None
    reaction_end: Mark | None
    early_entry: Mark | None
    afternoon: Mark | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PathDates:
    """Entry and actual exit sessions, with the planned exit for comparison."""

    entry: date
    planned_exit: date | None
    exit: date

    @property
    def shortened(self) -> bool:
        """Whether a roll truncated the holding period."""
        return self.exit != self.planned_exit


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """Event eligibility, decision and derived returns in yield bp, without prices."""

    day: date
    releases: tuple[str, ...]
    window: Window
    status: str
    attention: float
    reaction_bp: float
    position_yield: int | None
    path: PathDates | None = None
    gross_bp: float | None = None
    net_bp: float | None = None
    stress_bp: float | None = None
    same_mark: bool = False
    entry_close_age_min: int | None = None
    exit_close_age_min: int | None = None


class Pnl(TypedDict):
    """Trade statistics in yield bp and USD at the approved DV01."""

    mean_bp: float | None
    mean_usd: float | None
    mean_per_eligible_event_bp: float | None
    median_bp: float | None
    sd_bp: float | None
    nw_lag: int | None
    nw_t: float | None
    hit_rate: float | None
    sharpe_per_trade: float | None


class Summary(TypedDict):
    """Event coverage, trade results and desk-net sensitivity to any single trade."""

    events: int
    eligible_events: int
    signals: int
    trades: int
    shortened_trades: int
    same_mark_round_trips: int
    status_counts: dict[str, int]
    gross: Pnl
    desk_net: Pnl
    stress: Pnl
    concentration: dict[str, object]


def at(day: date, clock: time) -> pd.Timestamp:
    """Express a New York clock time on a calendar date as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, clock, NY).astimezone(UTC))


def load_inputs() -> tuple[Windows, tuple[date, ...], Calendar, dict[str, int]]:
    """Load the registered calendar and safe extract metadata before reading any prices."""
    if "USTALPHA_DATA_DIR" not in os.environ:
        msg = "USTALPHA_DATA_DIR must point to the ATT-1 development/validation extract"
        raise ValueError(msg)
    registered = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["att1"]
    raw = att1.manifest()
    if (
        raw["study"] != "ATT-1"
        or raw["windows"] != registered
        or raw["span"] != [registered["development"][0], registered["holdout"][0]]
    ):
        msg = "expected the registered ATT-1 extract ending before the holdout"
        raise ValueError(msg)

    def band(name: Window) -> Band:
        start, end = registered[name]
        return date.fromisoformat(start), date.fromisoformat(end)

    windows = Windows(
        development=band("development"), validation=band("validation"), holdout=band("holdout")
    )
    session_frame = att1.sessions()
    sessions = tuple(pd.to_datetime(session_frame["session_date"]).dt.date)
    events = att1.events()
    if (
        not sessions
        or tuple(sorted(set(sessions))) != sessions
        or sessions[0] < windows.development[0]
        or sessions[-1] > windows.validation[1]
        or events.empty
        or events["date"].max() > windows.validation[1]
    ):
        msg = "invalid session dates or calendar bounds in ATT-1 extract"
        raise ValueError(msg)
    bls_0830 = events.loc[events["time_et"].eq("08:30") & events["date"].ge(windows.development[0])]
    calendar = {
        cast(date, day): tuple(sorted(set(group["event"])))
        for day, group in bls_0830.groupby("date")
    }
    if not MORE_RELEASES.issubset({code for kinds in calendar.values() for code in kinds}):
        msg = "ATT-1 extract calendar is missing a registered release type"
        raise ValueError(msg)
    return windows, sessions, calendar, raw["counts"]


def delivery_month(root: Root, symbol: str, day: date) -> tuple[int, int]:
    """Infer the dated quarterly contract from the CME symbol around the session date."""
    code = symbol.removeprefix(root)
    month = DELIVERY_MONTHS.get(code[:1])
    suffix = code[1:]
    if month is None or len(suffix) not in (1, 2) or not suffix.isdecimal():
        msg = f"unrecognised quarterly outright {symbol} on {day}"
        raise ValueError(msg)
    cycle = 10 ** len(suffix)
    year = day.year + 2 - (day.year + 2 - int(suffix)) % cycle
    if abs(year - day.year) > 2:
        msg = f"invalid contract year for {symbol} on {day}"
        raise ValueError(msg)
    return year, month


def chosen_contract_mask(
    bars: pd.DataFrame, root: Root, delivery_calendar: DeliveryCalendar
) -> tuple[pd.Series, tuple[date, ...]]:
    """Use the prior-volume front until first notice, then the provided second contract."""
    roles = bars[["session_date", "is_front", "symbol", "instrument_id"]].drop_duplicates()
    if roles.duplicated(["session_date", "is_front"]).any():
        msg = f"{root} extract has multiple contracts with the same role in a session"
        raise ValueError(msg)
    front = roles.loc[roles["is_front"], ["session_date", "symbol"]]
    dated = [
        (day, delivery_month(root, symbol, day))
        for day, symbol in front.itertuples(index=False, name=None)
    ]
    notices = {
        expiry: date.fromisoformat(delivery_calendar(root, *expiry).first_notice)
        for expiry in sorted({expiry for _, expiry in dated})
    }
    switched = tuple(day for day, expiry in dated if day >= notices[expiry])
    # A second-contract print alone is insufficient unless the front is known to be at notice.
    selected = bars["session_date"].isin(front["session_date"])
    selected &= bars["is_front"].ne(bars["session_date"].isin(switched))
    return selected, switched


def mark(
    starts_ns: npt.NDArray[np.int64],
    opens: FloatArray,
    closes: FloatArray,
    deadline: pd.Timestamp,
    *,
    use_open: bool = True,
) -> Mark | None:
    """Use the named minute's open or the latest close completed by the cutoff."""
    target = deadline.value
    i = int(starts_ns.searchsorted(target))
    if use_open and i < len(starts_ns) and starts_ns[i] == target:
        return Mark(price=float(opens[i]), exact_open=True, age_min=0)
    if i == 0:
        return None
    prior_end = int(starts_ns[i - 1]) + MINUTE_NS
    if prior_end > target:
        msg = "selected close was unavailable at its cutoff"
        raise ValueError(msg)
    return Mark(
        price=float(closes[i - 1]), exact_open=False, age_min=(target - prior_end) // MINUTE_NS
    )


def observe_sessions(selected: pd.DataFrame, root: Root) -> dict[date, Session]:
    """Reduce selected 1-minute bars to session features and as-of marks in native points."""
    observed: dict[date, Session] = {}
    last_expiry: tuple[int, int] | None = None
    for label, bars in selected.groupby("session_date", sort=True):
        day = cast(date, label)
        starts_ns = pd.DatetimeIndex(bars["ts"]).as_unit("ns").asi8
        opens = bars["open"].to_numpy(dtype=np.float64)
        closes = bars["close"].to_numpy(dtype=np.float64)
        a, b = starts_ns.searchsorted([at(day, MORNING_START).value, at(day, MORNING_END).value])
        volume_contracts = float(bars["volume"].iloc[a:b].sum()) if a < b else math.nan
        # Close-to-close log returns wholly inside the morning window, within a single contract.
        moves = np.diff(np.log(closes[a:b]))
        variance = float(moves @ moves) if len(moves) else math.nan
        symbol = str(bars["symbol"].iloc[0])
        expiry = delivery_month(root, symbol, day)
        if last_expiry is not None and expiry < last_expiry:
            msg = f"{root} selected contract rolls back on {day}"
            raise ValueError(msg)
        last_expiry = expiry
        observed[day] = Session(
            contract=(int(bars["instrument_id"].iloc[0]), symbol, expiry[0]),
            volume_contracts=volume_contracts,
            variance=variance,
            before_release=mark(starts_ns, opens, closes, at(day, REACTION_START), use_open=False),
            reaction_end=mark(starts_ns, opens, closes, at(day, REACTION_END)),
            early_entry=mark(starts_ns, opens, closes, at(day, EARLY_ENTRY)),
            afternoon=mark(starts_ns, opens, closes, at(day, AFTERNOON)),
        )
    return observed


def yield_move_bp(before: Mark, after: Mark, duration: float) -> float:
    """Convert a signed move between like-contract marks to yield bp, positive for rising yields."""
    return -(after.price - before.price) / before.price * 1e4 / duration


def event_features(
    market: dict[date, Session],
    root: Root,
    sessions: Sequence[date],
    calendar: Calendar,
    *,
    expanded: bool,
) -> pd.DataFrame:
    """Calculate attention and reaction by UTC decision time, using only available bars."""
    daily = pd.DataFrame.from_dict(
        {
            day: (
                row.volume_contracts,
                row.variance,
                yield_move_bp(row.before_release, row.reaction_end, DURATION[root])
                if row.before_release is not None and row.reaction_end is not None
                else math.nan,
            )
            for day, row in market.items()
        },
        orient="index",
        columns=pd.Index(["volume", "variance", "reaction_bp"]),
    ).reindex(list(sessions))
    activity = ["volume", "variance"]
    nonrelease = daily.loc[~daily.index.isin(calendar), activity]
    prior_baseline = nonrelease.rolling(BASELINE_SESSIONS, min_periods=BASELINE_SESSIONS).median()
    universe = MORE_RELEASES if expanded else MAIN_RELEASES
    days = sorted(day for day, kinds in calendar.items() if universe.intersection(kinds))
    baseline = prior_baseline.reindex(days, method="ffill")
    event_activity = daily[activity].reindex(days)
    ratios = event_activity.div(baseline.where(baseline.gt(0)))
    features = ratios.assign(reaction_bp=daily["reaction_bp"].reindex(days))
    return features.set_axis(pd.DatetimeIndex([at(day, REACTION_END) for day in days]))


def decisions(features: pd.DataFrame, rule: Rule) -> pd.DataFrame:
    """Produce yield-direction positions using expanding, prior-event-only cutoffs."""
    attention = features[rule.activity]
    reaction_bp = features["reaction_bp"]
    previous_attention = attention.shift(1).expanding(min_periods=MIN_EARLIER_EVENTS)
    previous_reactions = reaction_bp.abs().shift(1).expanding(min_periods=MIN_EARLIER_EVENTS)
    fade = rule.hypothesis == "H1"
    attention_cutoff = previous_attention.quantile(1 - rule.tail if fade else rule.tail)
    reaction_cutoff_bp = previous_reactions.median()
    tail = attention.ge(attention_cutoff) if fade else attention.le(attention_cutoff)
    large = reaction_bp.abs().ge(reaction_cutoff_bp)
    known = (
        attention.notna()
        & reaction_bp.notna()
        & attention_cutoff.notna()
        & reaction_cutoff_bp.notna()
    )
    direction = np.sign(reaction_bp) * (-1 if fade else 1)
    return pd.DataFrame(
        {
            "attention": attention,
            "reaction_bp": reaction_bp,
            "attention_cutoff": attention_cutoff,
            "reaction_cutoff_bp": reaction_cutoff_bp,
            "position_yield": direction.where(tail & large, 0.0).where(known),
        }
    )


def corrupt_late_prices(bars: pd.DataFrame, calendar: Calendar) -> tuple[pd.DataFrame, int, int]:
    """Corrupt all event-day post-08:35 OHLC, including HLC of the 08:35 bar."""
    local = bars["ts"].dt.tz_convert(NY)
    is_event_date = local.dt.date.isin(calendar)
    minute = local.dt.hour * 60 + local.dt.minute
    decision_minute = REACTION_END.hour * 60 + REACTION_END.minute
    later = is_event_date & minute.gt(decision_minute)
    at_boundary = is_event_date & minute.eq(decision_minute)
    ohlc = ["open", "high", "low", "close"]
    hlc = ohlc[1:]
    changed = bars.copy(deep=False)
    changed.loc[later, ohlc] = changed.loc[later, ohlc] * 2.5 + 3.0
    changed.loc[at_boundary, hlc] = changed.loc[at_boundary, hlc] * 2.5 + 3.0
    return changed, int(later.sum()), int(at_boundary.sum())


def prepare_root(
    root: Root,
    sessions: tuple[date, ...],
    calendar: Calendar,
    counts: dict[str, int],
    delivery_calendar: DeliveryCalendar,
    *,
    development_end: date,
    non_sessions: Sequence[date],
) -> tuple[dict[date, Session], dict[bool, pd.DataFrame], dict[str, object]]:
    """Read one permitted root, validate bars and verify timing before any score is computed."""
    bars = att1.bars_1m(root)
    price_values = bars[["open", "high", "low", "close"]].to_numpy(dtype=np.float64)
    ts = bars["ts"]
    if (
        len(bars) != counts[f"bars_1m/{root}"]
        or bars.empty
        or not np.isfinite(price_values).all()
        or (price_values <= 0).any()
        or not ts.is_monotonic_increasing
        or str(ts.dt.tz) != "UTC"
        or not ts.eq(ts.dt.floor("min")).all()
        or bars.duplicated(["ts", "instrument_id", "symbol"]).any()
        or not bars["session_date"].isin((*sessions, *non_sessions)).all()
    ):
        msg = f"failed ATT-1 extract integrity checks for {root}"
        raise ValueError(msg)
    input_bars = len(bars)
    excluded = bars["session_date"].isin(non_sessions)
    bars = bars.loc[~excluded]
    selected, switched = chosen_contract_mask(bars, root, delivery_calendar)
    market = observe_sessions(bars.loc[selected], root)
    corrupted, full_rows, boundary_rows = corrupt_late_prices(bars, calendar)
    corrupted_market = observe_sessions(corrupted.loc[selected], root)
    checked_rules = [rule for rule in RULES if rule.root == root]
    features: dict[bool, pd.DataFrame] = {}
    for expanded in sorted({rule.expanded_calendar for rule in checked_rules}):
        observed = event_features(market, root, sessions, calendar, expanded=expanded)
        perturbed = event_features(corrupted_market, root, sessions, calendar, expanded=expanded)
        pd.testing.assert_frame_equal(observed, perturbed, check_exact=True)
        for rule in checked_rules:
            if rule.expanded_calendar == expanded:
                end = at(development_end, REACTION_END) if rule in SECONDARY else None
                used, mutated = observed.loc[:end], perturbed.loc[:end]
                pd.testing.assert_frame_equal(
                    decisions(used, rule), decisions(mutated, rule), check_exact=True
                )
                assert_causal(partial(decisions, rule=rule), used)
        features[expanded] = observed
    coverage: dict[str, object] = {
        "input_bars": input_bars,
        "non_session_bars_excluded": int(excluded.sum()),
        "sessions_with_selected_contract": len(market),
        "sessions_without_selected_contract": [
            day.isoformat() for day in sessions if day not in market
        ],
        "first_notice_switch_sessions": len(switched),
        "reaction_start_used_older_close_on_events": [
            day.isoformat()
            for day, row in market.items()
            if day in calendar and row.before_release is not None and row.before_release.age_min > 0
        ],
        "reaction_end_used_prior_close_on_events": [
            day.isoformat()
            for day, row in market.items()
            if day in calendar and row.reaction_end is not None and not row.reaction_end.exact_open
        ],
        "causality": {
            "passed": True,
            "all_ohlc_rows_corrupted_after_0835_ny": full_rows,
            "hlc_rows_corrupted_at_0835_ny": boundary_rows,
            "strategy_cells_verified": len(checked_rules),
        },
    }
    return market, features, coverage


def trade_path(
    day: date, rule: Rule, sessions: Sequence[date], market: dict[date, Session]
) -> tuple[PathDates | None, str]:
    """Find the registered holding interval and flatten at the last mark before a roll."""
    t = bisect_left(sessions, day)
    if t == len(sessions) or sessions[t] != day:
        return None, "no_event_session"
    first = t + rule.entry_sessions
    last = t + rule.exit_sessions
    if first >= len(sessions):
        return None, "target_outside_extract"
    entry = sessions[first]
    planned_exit = sessions[last] if last < len(sessions) else None
    start = market.get(entry)
    if start is None:
        return None, "missing_entry_contract"
    for i in range(first + 1, min(last + 1, len(sessions))):
        observed = market.get(sessions[i])
        if observed is None:
            return None, "unknown_contract_during_hold"
        if observed.contract != start.contract:
            last = i - 1
            break
    if last >= len(sessions):
        return None, "target_outside_extract"
    return PathDates(entry=entry, planned_exit=planned_exit, exit=sessions[last]), "priced"


def trade_returns(
    root: Root, position_yield: int, entry: Mark, exit_mark: Mark, desk_round_trip_bp: float
) -> tuple[float, float, float]:
    """Return gross, desk-net and stress P&L in yield bp for one fixed-DV01 round trip."""
    duration = DURATION[root]
    gross_bp = position_yield * yield_move_bp(entry, exit_mark, duration)
    contract = spec(root)
    dv01_per_contract_usd = entry.price * contract.point_usd * duration / 1e4
    stress_round_trip_bp = (contract.tick_usd + 2.50) / dv01_per_contract_usd
    return gross_bp, gross_bp - desk_round_trip_bp, gross_bp - stress_round_trip_bp


def finish_outcome(
    rule: Rule, outcome: Outcome, market: dict[date, Session], desk_round_trip_bp: float
) -> Outcome:
    """Resolve eligibility and price valid, triggered trades at the registered marks."""
    path = outcome.path
    if path is None:
        return outcome
    start, end = market[path.entry], market[path.exit]
    if start.contract != end.contract:
        msg = "ATT-1 return would splice two dated contracts"
        raise AssertionError(msg)
    entry = start.afternoon if rule.entry_clock == AFTERNOON else start.early_entry
    exit_mark = end.afternoon
    if entry is None or exit_mark is None:
        return replace(outcome, status="missing_mark")
    if outcome.position_yield is None:
        status = "warmup"
        if not math.isfinite(outcome.attention):
            status = "missing_attention"
        elif not math.isfinite(outcome.reaction_bp):
            status = "missing_reaction"
        return replace(outcome, status=status)
    if outcome.position_yield == 0:
        return replace(outcome, status="flat")

    gross_bp, net_bp, stress_bp = trade_returns(
        rule.root, outcome.position_yield, entry, exit_mark, desk_round_trip_bp
    )
    return replace(
        outcome,
        status="trade",
        gross_bp=gross_bp,
        net_bp=net_bp,
        stress_bp=stress_bp,
        same_mark=path.entry == path.exit and rule.entry_clock == AFTERNOON,
        entry_close_age_min=None if entry.exact_open else entry.age_min,
        exit_close_age_min=None if exit_mark.exact_open else exit_mark.age_min,
    )


def score(
    rule: Rule,
    signals: pd.DataFrame,
    market: dict[date, Session],
    sessions: tuple[date, ...],
    calendar: Calendar,
    *,
    windows: Windows,
    desk_round_trip_bp: float,
    development_only: bool = False,
) -> list[Outcome]:
    """Evaluate a fixed rule in event order and assign a crossing exit to the next window."""
    outcomes: list[Outcome] = []
    event_dates = pd.DatetimeIndex(signals.index).tz_convert(NY).date
    inputs = signals[["attention", "reaction_bp", "position_yield"]].to_numpy(dtype=np.float64)
    for day, (attention, reaction_bp, position) in zip(event_dates, inputs, strict=True):
        window = windows.window(day)
        if development_only and window != "development":
            break
        path, status = trade_path(day, rule, sessions, market)
        if path is not None:
            window = windows.window(max(day, path.exit))
        elif status == "target_outside_extract":
            window = "holdout"
        if development_only and window != "development":
            continue
        outcome = Outcome(
            day=day,
            releases=calendar[day],
            window=window,
            status=status,
            attention=float(attention),
            reaction_bp=float(reaction_bp),
            position_yield=int(position) if np.isfinite(position) else None,
            path=path,
        )
        outcomes.append(finish_outcome(rule, outcome, market, desk_round_trip_bp))
    return outcomes


def t_stat(values: FloatArray, stats: QuantStats) -> float | None:
    """Bartlett Newey-West t for the event-ordered trade series, with a four-lag floor."""
    if len(values) < 3 or np.ptp(values) == 0:
        return None
    t = stats["nw_t_mean"](values, stats["nw_lags"](len(values), 5))
    return t if math.isfinite(t) else None


def pnl(values: FloatArray, n_eligible: int, stats: QuantStats) -> Pnl:
    """Summarise a P&L series in bp, with an eligible-event denominator that includes flats."""
    n = len(values)
    mean = float(values.mean()) if n else None
    sd = float(values.std(ddof=1)) if n > 1 else None
    return {
        "mean_bp": mean,
        "mean_usd": None if mean is None else 1000 * desk_cost.DECISION_K * mean,
        "mean_per_eligible_event_bp": float(values.sum() / n_eligible) if n_eligible else None,
        "median_bp": float(np.median(values)) if n else None,
        "sd_bp": sd,
        "nw_lag": stats["nw_lags"](n, 5) if n >= 3 else None,
        "nw_t": t_stat(values, stats),
        "hit_rate": float((values > 0).mean()) if n else None,
        "sharpe_per_trade": mean / sd if mean is not None and sd else None,
    }


def concentration(
    trades: Sequence[Outcome], values: FloatArray, stats: QuantStats
) -> dict[str, object]:
    """Compute best/worst day, mean without each and the range of all leave-one-out t's."""
    if not trades:
        return {"best": None, "worst": None, "leave_one_out_nw_t_range": None}
    i_best, i_worst = int(values.argmax()), int(values.argmin())
    t_values = [
        t for i in range(len(values)) if (t := t_stat(np.delete(values, i), stats)) is not None
    ]
    extremes = {
        label: {
            "date": trades[i].day.isoformat(),
            "net_bp": float(values[i]),
            "mean_without_bp": float(np.delete(values, i).mean()) if len(values) > 1 else None,
        }
        for label, i in (("best", i_best), ("worst", i_worst))
    }
    return {
        **extremes,
        "leave_one_out_nw_t_range": [min(t_values), max(t_values)] if t_values else None,
    }


def summarize(rows: Sequence[Outcome], stats: QuantStats) -> Summary:
    """Summarise events and completed trades, with basis points of yield as the return unit."""
    counts = Counter(row.status for row in rows)
    trades = [row for row in rows if row.status == "trade"]
    n_eligible = len(trades) + counts["flat"]
    net_bp = np.array([row.net_bp for row in trades], dtype=np.float64)
    return {
        "events": len(rows),
        "eligible_events": n_eligible,
        "signals": sum(row.position_yield not in (0, None) for row in rows),
        "trades": len(trades),
        "shortened_trades": sum(row.path is not None and row.path.shortened for row in trades),
        "same_mark_round_trips": sum(row.same_mark for row in trades),
        "status_counts": dict(sorted(counts.items())),
        "gross": pnl(
            np.array([row.gross_bp for row in trades], dtype=np.float64), n_eligible, stats
        ),
        "desk_net": pnl(net_bp, n_eligible, stats),
        "stress": pnl(
            np.array([row.stress_bp for row in trades], dtype=np.float64), n_eligible, stats
        ),
        "concentration": concentration(trades, net_bp, stats),
    }


def trade_ledger(rows: Sequence[Outcome]) -> list[dict[str, object]]:
    """Export only dated positions, features, mark timing and derived trade returns."""
    return [
        {
            "date": row.day.isoformat(),
            "release_types": row.releases,
            "entry_date": row.path.entry.isoformat(),
            "scheduled_exit_date": row.path.planned_exit.isoformat()
            if row.path.planned_exit
            else None,
            "exit_date": row.path.exit.isoformat(),
            "shortened": row.path.shortened,
            "attention": row.attention,
            "reaction_bp": row.reaction_bp,
            "position_yield": row.position_yield,
            "gross_bp": row.gross_bp,
            "net_bp": row.net_bp,
            "entry_prior_close_age_min": row.entry_close_age_min,
            "exit_prior_close_age_min": row.exit_close_age_min,
        }
        for row in rows
        if row.status == "trade" and row.path is not None
    ]


def primary_result(
    rows: Sequence[Outcome], summary: Summary, stats: QuantStats
) -> dict[str, object]:
    """Add the registered cohort and regime diagnostics to one primary window."""
    return {
        **summary,
        "by_year": {
            str(year): summarize([row for row in rows if row.day.year == year], stats)
            for year in sorted({row.day.year for row in rows})
        },
        "by_regime": {
            name: summarize([row for row in rows if start <= row.day <= end], stats)
            for name, start, end in REGIMES
        },
        "by_release": {
            name: summarize([row for row in rows if code in row.releases], stats)
            for name, code in (("CPI", "cpi"), ("payrolls", "empsit"))
        },
        "trade_ledger": trade_ledger(rows),
        "unavailable_events": {
            row.day.isoformat(): row.status for row in rows if row.status not in ("trade", "flat")
        },
    }


def kill_criteria(development: Summary, validation: Summary) -> dict[str, object]:
    """Apply the two pre-holdout gates independently and record the ordered verdict."""
    dev, val = development["desk_net"], validation["desk_net"]
    dev_mean, dev_t = dev["mean_bp"], dev["nw_t"]
    val_mean = val["mean_bp"]
    dev_pass = dev_mean is not None and dev_mean > 0 and dev_t is not None and dev_t >= 1.5
    val_pass = val_mean is not None and val_mean > 0
    return {
        "development": {
            "criterion": "mean net > 0 and Newey-West t >= 1.5",
            "verdict": "pass" if dev_pass else "reject",
        },
        "validation": {
            "criterion": "mean net > 0",
            "verdict": "pass" if val_pass else "reject",
        },
        "holdout": {
            "criterion": "reject if mean net <= 0, validated if positive and t >= 1, else watch",
            "verdict": "reserved_for_claude" if dev_pass and val_pass else "ineligible",
        },
        "overall": "eligible_for_holdout" if dev_pass and val_pass else "reject",
    }


def finite(value: float) -> float | None:
    """Represent an undefined statistic as JSON null."""
    return value if math.isfinite(value) else None


def p_value(summary: Summary) -> float | None:
    """One-sided asymptotic p for a positive desk-net mean."""
    t = summary["desk_net"]["nw_t"]
    return float(norm.sf(t)) if t is not None else None


def holm(summaries: Sequence[Summary], stats: QuantStats) -> list[float | None]:
    """Adjust all registered cells in one family, keeping undefined tests in its count."""
    raw = [p_value(summary) for summary in summaries]
    adjusted = stats["adjust_pvalues"]([p if p is not None else 1.0 for p in raw], "holm")
    return [adj if p is not None else None for p, adj in zip(raw, adjusted, strict=True)]


def sharpe_diagnostics(
    rows: Sequence[Outcome], trial_std: float, stats: QuantStats
) -> dict[str, object]:
    """Deflate the desk-net per-trade Sharpe using all registered development trials."""
    returns_bp = np.array([row.net_bp for row in rows if row.status == "trade"], dtype=np.float64)
    if len(returns_bp) < 3 or np.ptp(returns_bp) == 0:
        return {"dsr": None, "psr0": None, "sr0": None}
    values = stats["dsr"](returns_bp, len(RULES), trial_std)
    return {name: finite(values[name]) for name in ("dsr", "psr0", "sr0")}


def rule_metadata(rule: Rule) -> dict[str, object]:
    """Serialize a registered strategy cell for the local trial ledger."""
    return {**asdict(rule), "entry_clock": rule.entry_clock.isoformat(), "exit_clock": "15:00:00"}


def check_morning_and_baseline() -> None:
    """Check the right-open morning boundary and the exclusion of all BLS mornings."""
    start = date(2023, 3, 13)
    frame = pd.DataFrame(
        {
            "ts": [
                at(start, clock) for clock in (time(5, 59), MORNING_START, time(8, 24), MORNING_END)
            ],
            "session_date": start,
            "symbol": "ZNH3",
            "instrument_id": 1,
            "open": [100.0, 100.0, 101.0, 121.0],
            "close": [100.0, 100.0, 101.0, 121.0],
            "volume": [1000, 3, 8, 1000],
        }
    )
    session = observe_sessions(frame, "ZN")[start]
    assert session.volume_contracts == 11
    assert math.isclose(session.variance, math.log(1.01) ** 2)
    sessions = tuple(start + timedelta(days=i) for i in range(23))
    market = {
        day: replace(session, volume_contracts=float(i + 1)) for i, day in enumerate(sessions)
    }
    release = sessions[21]
    market[release] = replace(session, volume_contracts=23.0)
    calendar: Calendar = {sessions[1]: ("eci",), release: ("cpi",)}
    observed = event_features(market, "ZN", sessions, calendar, expanded=False)
    assert observed["volume"].iloc[0] == 2.0  # median of 1, 3, ..., 21 is 11.5


def self_check(stats: QuantStats) -> None:
    """Check known marks, prior-only thresholds, roll flattening and bp arithmetic."""
    day = date(2023, 3, 13)
    clock = [time(8, 29), time(8, 30), time(8, 34), time(8, 35), time(8, 36)]
    timestamps = np.array([at(day, minute).value for minute in clock], dtype=np.int64)
    opens = np.array([100.0, 99.0, 98.0, 97.0, 99.0])
    closes = opens - 0.5
    assert at(day, REACTION_START).hour == 12
    assert at(date(2023, 3, 10), REACTION_START).hour == 13
    assert mark(timestamps, opens, closes, at(day, REACTION_START), use_open=False) == Mark(
        price=99.5, exact_open=False, age_min=0
    )
    assert mark(timestamps, opens, closes, at(day, REACTION_END)) == Mark(
        price=97.0, exact_open=True, age_min=0
    )
    assert mark(timestamps, opens, closes, at(day, time(8, 38))) == Mark(
        price=98.5, exact_open=False, age_min=1
    )
    sample = pd.DataFrame(
        {
            "volume": np.r_[np.arange(1.0, 25.0), 100.0, 0.5],
            "reaction_bp": np.r_[np.arange(1.0, 25.0), 100.0, -100.0],
        }
    )
    signals = decisions(sample, H1)
    assert signals["position_yield"].iloc[:24].isna().all()
    assert math.isclose(float(signals["attention_cutoff"].iloc[24]), 17.1)
    assert signals["reaction_cutoff_bp"].iloc[24] == 12.5
    assert signals["position_yield"].iloc[24] == -1
    assert decisions(sample, H2)["position_yield"].iloc[25] == -1

    entry = Mark(price=100.0, exact_open=True, age_min=0)
    exit_mark = Mark(price=99.0, exact_open=True, age_min=0)
    gross_bp, net_bp, stress_bp = trade_returns("ZN", 1, entry, exit_mark, 0.25)
    assert math.isclose(gross_bp, 100 / 6.3)
    assert math.isclose(net_bp, gross_bp - 0.25)
    assert math.isclose(stress_bp, gross_bp - 18.125 / 63)
    assert stats["nw_lags"](40, 5) == 4

    sessions = (*(date(2018, 12, d) for d in (24, 26, 27, 28, 31)), date(2019, 1, 2))
    old = Session(
        contract=(1, "ZNH9", 2019),
        volume_contracts=0,
        variance=0,
        before_release=None,
        reaction_end=None,
        early_entry=entry,
        afternoon=entry,
    )
    new = replace(old, contract=(2, "ZNM9", 2019), afternoon=exit_mark)
    market = dict.fromkeys(sessions, old)
    market.update(dict.fromkeys(sessions[2:], new))
    path, _ = trade_path(sessions[0], H1, sessions, market)
    assert path == PathDates(entry=sessions[1], planned_exit=sessions[5], exit=sessions[1])
    clean_path, _ = trade_path(sessions[0], H1, sessions, dict.fromkeys(sessions, old))
    assert clean_path is not None
    assert clean_path.exit.year == 2019
    check_morning_and_baseline()


def run() -> dict[str, object]:
    """Read only the permitted extract, verify features and score the two registered windows."""
    windows, session_rows, calendar, counts = load_inputs()
    # A Sunday print before 18:00 NY cannot add a CME session to the holding clock.
    sessions = tuple(day for day in session_rows if day.weekday() < 5)
    non_sessions = tuple(day for day in session_rows if day.weekday() >= 5)
    stats = cast(QuantStats, run_path(str(SKILLS / "quant-alpha-research" / "scripts" / "qar.py")))
    micro = run_path(str(SKILLS / "ust-market-microstructure" / "scripts" / "ust_micro.py"))
    delivery_calendar = cast(DeliveryCalendar, micro["delivery_calendar"])
    self_check(stats)
    desk = desk_cost.load(att1.study_dir() / "desk_cost.toml")
    outcomes: dict[str, list[Outcome]] = {}
    coverage: dict[str, object] = {}
    for root in ("ZN", "ZF", "ZB"):
        try:
            round_trip_bp = desk[root].round_trip_bp(desk_cost.DECISION_K)
        except KeyError, ValueError:
            msg = f"requested decision cost is unavailable for {root}"
            raise ValueError(msg) from None
        market, features, coverage[root] = prepare_root(
            root,
            sessions,
            calendar,
            counts,
            delivery_calendar,
            development_end=windows.development[1],
            non_sessions=non_sessions,
        )
        for rule in RULES:
            if rule.root == root:
                end = at(windows.development[1], REACTION_END) if rule in SECONDARY else None
                outcomes[rule.key] = score(
                    rule,
                    decisions(features[rule.expanded_calendar].loc[:end], rule),
                    market,
                    sessions,
                    calendar,
                    windows=windows,
                    desk_round_trip_bp=round_trip_bp,
                    development_only=rule in SECONDARY,
                )
    dev = {
        key: [row for row in rows if row.window == "development"] for key, rows in outcomes.items()
    }
    validation = {
        rule.key: [row for row in outcomes[rule.key] if row.window == "validation"]
        for rule in (H1, H2)
    }
    dev_stats = {key: summarize(rows, stats) for key, rows in dev.items()}
    val_stats = {key: summarize(rows, stats) for key, rows in validation.items()}
    srs = [summary["desk_net"]["sharpe_per_trade"] for summary in dev_stats.values()]
    if any(sr is None for sr in srs):
        msg = "undefined development Sharpe in the registered trial family"
        raise ValueError(msg)
    trial_std = float(np.std(np.asarray(srs, dtype=np.float64), ddof=1))
    primary_holm = {
        name: dict(zip(("H1", "H2"), holm([group["H1"], group["H2"]], stats), strict=True))
        for name, group in (("development", dev_stats), ("validation", val_stats))
    }
    secondary_holm = holm([dev_stats[rule.key] for rule in SECONDARY], stats)
    primary: dict[str, object] = {}
    for rule in (H1, H2):
        key = rule.key
        split = (
            ("development", dev[key], dev_stats[key]),
            ("validation", validation[key], val_stats[key]),
        )
        primary[key] = {
            "rule": rule_metadata(rule),
            **{
                name: {
                    **primary_result(rows, summary, stats),
                    "p_one_sided": p_value(summary),
                    "p_holm_one_sided": primary_holm[name][key],
                    "deflated_sharpe": sharpe_diagnostics(rows, trial_std, stats),
                }
                for name, rows, summary in split
            },
            "holdout": {
                "status": "reserved",
                "events_reassigned_beyond_extract": [
                    row.day.isoformat() for row in outcomes[key] if row.window == "holdout"
                ],
            },
        }
    secondary = [
        {
            "rule": rule_metadata(rule),
            "window": "development",
            **dev_stats[rule.key],
            "p_one_sided": p_value(dev_stats[rule.key]),
            "p_holm_one_sided": adjusted,
            "deflated_sharpe": sharpe_diagnostics(dev[rule.key], trial_std, stats),
        }
        for rule, adjusted in zip(SECONDARY, secondary_holm, strict=True)
    ]
    return {
        "study": "ATT-1",
        "researcher": "Codex",
        "preregistration_sha256": hashlib.sha256(
            (OUTPUT.parent / "README.md").read_bytes()
        ).hexdigest(),
        "windows": {
            name: [day.isoformat() for day in getattr(windows, name)]
            for name in (*OBSERVED_WINDOWS, "holdout")
        },
        "decision_dv01_usd": 1000 * desk_cost.DECISION_K,
        "data_quality": {
            "session_count": len(sessions),
            "non_session_dates_excluded": [day.isoformat() for day in non_sessions],
            "all_bls_0830_event_dates": len(calendar),
            "main_release_dates_without_session": [
                day.isoformat()
                for day, releases in calendar.items()
                if day not in sessions and MAIN_RELEASES.intersection(releases)
            ],
            "roots": coverage,
        },
        "primary": primary,
        "secondary_tests": secondary,
        "kill_criteria": {
            key: kill_criteria(dev_stats[key], val_stats[key]) for key in ("H1", "H2")
        },
        "n_variants_evaluated": len(RULES),
        "n_exploratory_variants": 0,
        "development_cross_trial_sharpe_sd": trial_std,
    }


def main() -> None:
    """Write the deterministic, price-free ATT-1 result beside the study script."""
    result = run()
    (OUTPUT / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
