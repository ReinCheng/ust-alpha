"""Replay STIR-1 from its development and validation extract.

Run ``uv run --locked python research/signals/STIR-1/codex/study.py`` with
``USTALPHA_DATA_DIR`` pointing at the STIR-1 extract. The script writes only derived
spread marks, returns, audit records and figures. Dates are session or fixing labels.
"""

import importlib.util
import json
import math
import sys
import tomllib
from bisect import bisect_left, bisect_right
from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from itertools import chain, groupby
from pathlib import Path
from typing import Any, Literal, Protocol, TypedDict, cast

import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import NDArray
from scipy.stats import norm, skew

from ustalpha.eval.lookahead import assert_causal as assert_frame_causal
from ustalpha.studies import stir1

type Json = dict[str, Any]
type Hypothesis = Literal["h1", "h2", "h3"]
type WindowName = Literal["development", "validation", "holdout"]
type MonthGroup = Literal["all", "quarter_end", "other"]
type Values = NDArray[np.float64]

# STIR-1 pre-registration, including Amendments 1 and 2, 2026-12-03.
LAUNCH = date(2018, 5, 7)
DATA_END = date(2024, 11, 29)
BOUNDARY_DAYS = (date(2024, 12, 2), date(2024, 12, 3))
QUARTER_ENDS = (3, 6, 9, 12)
TAX_MONTHS = (3, 4, 6, 9, 12)
DV01_USD_PER_LEG = 3000
CONTRACTS_PER_LEG = 72
FEE_BP_PER_LEG = 0.06
STRESS_TICKS = 1.5
RRP_THRESHOLD_USD_BN = 100.0
FINAL_TOLERANCE_BP = 0.5
SEPTEMBER_2019 = date(2019, 9, 1)
MISSING_MONTH_END = date(2020, 6, 30)
PRIMARY_RULES: Mapping[Hypothesis, str] = {
    "h1": "h1_1m_all",
    "h2": "h2_k1_all",
    "h3": "h3_exit1_all",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive calendar dates from the registered split."""

    name: WindowName
    start: date
    end: date

    @property
    def years(self) -> float:
        """Return the calendar span in years, in units of 12 months."""
        return ((self.end.year - self.start.year) * 12 + self.end.month - self.start.month + 1) / 12


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Settlement frames keyed by session and month and fixing series keyed by effective date."""

    sr1: pd.DataFrame
    zq: pd.DataFrame
    sofr_pct: pd.Series[float]
    effr_pct: pd.Series[float]
    rrp_usd_bn: pd.Series[float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One fixed signed strategy cell."""

    name: str
    hypothesis: Hypothesis
    lead_months: int = 1
    month_group: MonthGroup = "all"
    minimum_inherited_days: int = 1
    exit_lag_business_days: int = 1
    rrp_gate: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """A calendar-scheduled position before checking entry or exit data."""

    hypothesis: Hypothesis
    window: WindowName
    contract_month: date
    entry_date: date
    exit_date: date
    inherited_days: int = 0
    anchor_date: date | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SpreadMark:
    """Contemporaneous spread in rate bp and the two legs' ticks added in rate bp."""

    spread_bp: float
    paired_tick_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """Spread entry with the signed, equal-DV01 positions and registered per-spread costs."""

    mark: SpreadMark
    sr1_contracts: int
    zq_contracts: int

    def cost_bp(self, ticks: float) -> float:
        """Return the round-trip cost in rate bp for the two legs."""
        return ticks * self.mark.paired_tick_bp + 2 * FEE_BP_PER_LEG


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """Realized spread return from entry to the scheduled exit or rebuilt final, in rate bp."""

    event: Event
    entry: Entry
    exit_spread_bp: float

    @property
    def gross_bp(self) -> float:
        """Return the gross P&L in rate bp per matched spread."""
        signed_change_bp = (
            self.exit_spread_bp - self.entry.mark.spread_bp
        ) * self.entry.sr1_contracts
        return signed_change_bp / CONTRACTS_PER_LEG

    def net_bp(self, ticks: float = 1.0) -> float:
        """Return P&L net of both legs' research costs, in rate bp."""
        return self.gross_bp - self.entry.cost_bp(ticks)


@dataclass(frozen=True, slots=True, kw_only=True)
class Final:
    """FRED mean fixing rates in bp and the business day the last input is published."""

    sofr_bp: float
    effr_bp: float
    available_date: date

    @property
    def spread_bp(self) -> float:
        """Return the final value of the long futures spread, in rate bp."""
        return self.effr_bp - self.sofr_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisteredReplay:
    """Measured cells and the attempted decisions needed for their audit."""

    primary: dict[Hypothesis, list[Trade]]
    development: dict[str, list[Trade]]
    cases: list[tuple[Event, bool]]
    exclusions: list[Json]


class Metrics(TypedDict):
    """Descriptive and mean-inference statistics for a chronological trade sample."""

    n_trades: int
    mean_gross_bp: float | None
    mean_cost_bp: float | None
    mean_net_bp: float | None
    median_net_bp: float | None
    net_sd_bp: float | None
    nw_t: float | None
    nw_lag: int
    nw_se_bp: float | None
    nw_ci_95_bp: list[float] | None
    hit_rate: float | None
    skew: float | None
    per_trade_sharpe: float | None
    usd_per_trade: float | None


class Toolkit(Protocol):
    """Numerical functions from the repository's tested quant-alpha-research toolkit."""

    def long_run_var(self, x: Values, lags: int) -> float:
        """Return the Bartlett long-run variance of a demeaned series."""

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Return adjusted p-values in the input order."""

    def dsr(self, r: Values, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Return deflated Sharpe statistics with a supplied cross-trial Sharpe dispersion."""


def load_toolkit(repository: Path) -> Toolkit:
    """Import the local research statistics module from its skill directory."""
    path = repository / ".claude/skills/quant-alpha-research/scripts/qar.py"
    spec = importlib.util.spec_from_file_location("stir1_qar", path)
    if spec is None or spec.loader is None:
        msg = f"Cannot import the study statistics toolkit at {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast(Toolkit, module)


def month_of(day: date) -> date:
    """Return the first calendar day of a date's month."""
    return day.replace(day=1)


def shift_month(month: date, count: int) -> date:
    """Return the first of the month shifted by a signed number of months."""
    year, zero_based_month = divmod(month.year * 12 + month.month - 1 + count, 12)
    return date(year, zero_based_month + 1, 1)


def months_in(window: Window) -> list[date]:
    """Return each contract or entry month in an inclusive study window."""
    return [shift_month(window.start, i) for i in range(round(window.years * 12))]


def read_windows(repository: Path, manifest: Json) -> tuple[Window, Window, Window]:
    """Require the extract's dates to match the registered development, validation and holdout."""
    config = tomllib.loads((repository / "configs/holdouts.toml").read_text(encoding="utf-8"))
    split = config["stir1"]
    if (
        manifest["study"] != "STIR-1"
        or manifest["windows"] != split
        or manifest["last_trade_date"] != DATA_END.isoformat()
    ):
        msg = "The extract manifest does not match the registered STIR-1 split"
        raise ValueError(msg)
    return (
        Window(
            name="development",
            start=date.fromisoformat(split["development"][0]),
            end=date.fromisoformat(split["development"][1]),
        ),
        Window(
            name="validation",
            start=date.fromisoformat(split["validation"][0]),
            end=date.fromisoformat(split["validation"][1]),
        ),
        Window(
            name="holdout",
            start=date.fromisoformat(split["holdout"][0]),
            end=date.fromisoformat(split["holdout"][1]),
        ),
    )


def prepare_tape(
    raw: pd.DataFrame, root: str, counts: Mapping[str, int], end: date
) -> pd.DataFrame:
    """Validate an extract leg, preserving session labels and contract identity by expiration."""
    required = {
        "trade_date",
        "expiration",
        "settle_px",
        "tick",
        "is_final",
        "cleared_volume",
        "open_interest",
    }
    if raw.empty or not required.issubset(raw.columns):
        msg = f"Empty or incomplete {root} settlement extract"
        raise ValueError(msg)
    is_final = raw["is_final"]
    late = (raw["trade_date"] > DATA_END) & ~is_final
    future_final = (raw["expiration"] > end) & is_final
    numbers = raw[["settle_px", "tick"]].to_numpy(dtype=np.float64)
    if (
        len(raw) != counts[f"settle/{root}"]
        or int(is_final.sum()) != counts[f"final/{root}"]
        or late.any()
        or future_final.any()
        or not is_final.eq(raw["trade_date"] > raw["expiration"]).all()
        or not np.isfinite(numbers).all()
        or (raw["tick"] <= 0).any()
    ):
        msg = f"Bad {root} coverage, dates, ticks, or settlement values"
        raise ValueError(msg)
    tape = raw.assign(contract_month=raw["expiration"].map(month_of)).set_index(
        ["trade_date", "contract_month"]
    )
    if not tape.index.is_unique:
        msg = f"Duplicate {root} settlements on the same session and contract month"
        raise ValueError(msg)
    return tape.sort_index()


def prepare_macro(raw: pd.DataFrame, series: str, expected_count: int) -> pd.Series[float]:
    """Validate a FRED series indexed by its date label at UTC midnight."""
    if raw.empty or not {"date", "value"}.issubset(raw.columns):
        msg = f"Empty or incomplete {series} fixing extract"
        raise ValueError(msg)
    index = pd.DatetimeIndex(pd.to_datetime(raw["date"], utc=True), name="effective_date")
    values = raw["value"].to_numpy(dtype=np.float64)
    if (
        len(raw) != expected_count
        or index.has_duplicates
        or index.hasnans
        or index.max() > pd.Timestamp(DATA_END, tz="UTC")
        or not np.isfinite(values).all()
    ):
        msg = f"Bad {series} fixing coverage, dates, or values"
        raise ValueError(msg)
    return pd.Series(values, index=index, name=series).sort_index()


def load_inputs(manifest: Json, validation_end: date) -> Inputs:
    """Read exclusively through the STIR-1 extract loader."""
    counts = manifest["counts"]
    return Inputs(
        sr1=prepare_tape(stir1.settle("SR1"), "SR1", counts, validation_end),
        zq=prepare_tape(stir1.settle("ZQ"), "ZQ", counts, validation_end),
        sofr_pct=prepare_macro(stir1.macro("sofr"), "sofr", counts["macro/sofr"]),
        effr_pct=prepare_macro(stir1.macro("effr"), "effr", counts["macro/effr"]),
        rrp_usd_bn=prepare_macro(stir1.macro("rrp"), "rrp", counts["macro/rrp"]),
    )


def by_effective_date(series: pd.Series[float]) -> dict[date, float]:
    """Return rates or balances keyed by their calendar day, with their source units."""
    return dict(zip(pd.DatetimeIndex(series.index).date, map(float, series), strict=True))


def expirations(tape: pd.DataFrame) -> dict[date, date]:
    """Return the listed last-trading session for each dated contract month."""
    pairs = tape.reset_index()[["contract_month", "expiration"]].drop_duplicates()
    if pairs["contract_month"].duplicated().any():
        msg = "Ambiguous last-trading date for at least one contract month"
        raise ValueError(msg)
    return dict(pairs.itertuples(index=False, name=None))


def rebuild_month(
    month: date, calendar: Sequence[date], sofr: Mapping[date, float], effr: Mapping[date, float]
) -> Final:
    """Average calendar-day fixings on the shared SOFR business calendar, in rate bp."""
    day_count = monthrange(month.year, month.month)[1]
    sources = [
        bisect_right(calendar, month.replace(day=day)) - 1 for day in range(1, day_count + 1)
    ]
    if sources[0] < 0 or sources[-1] + 1 >= len(calendar):
        msg = f"Insufficient calendar to rebuild and timestamp the final for {month:%Y-%m}"
        raise ValueError(msg)
    fixing_days = [calendar[index] for index in sources]
    return Final(
        sofr_bp=math.fsum(sofr[day] for day in fixing_days) * 100 / day_count,
        effr_bp=math.fsum(effr[day] for day in fixing_days) * 100 / day_count,
        available_date=calendar[sources[-1] + 1],
    )


def audit_finals(inputs: Inputs, finals: Mapping[date, Final]) -> Json:
    """Compare each in-scope exchange leg final before computing any return."""
    by_leg: dict[str, dict[date, float]] = {}
    differences: list[Json] = []
    inventory: dict[str, int] = {}
    for root, tape in (("SR1", inputs.sr1), ("ZQ", inputs.zq)):
        observed = tape.loc[tape["is_final"], ["settle_px"]].reset_index()
        inventory[root] = len(observed)
        eligible = observed.loc[observed["contract_month"].isin(finals)]
        if eligible["contract_month"].duplicated().any():
            msg = f"Multiple {root} final marks for the same in-scope month"
            raise ValueError(msg)
        by_leg[root] = {}
        for exchange_date, month, px in eligible.itertuples(index=False, name=None):
            final = finals[month]
            rebuilt_bp = final.sofr_bp if root == "SR1" else final.effr_bp
            difference_bp = round(rebuilt_bp - (100 - px) * 100, 10)
            by_leg[root][month] = difference_bp
            differences.append(
                {
                    "root": root,
                    "contract_month": f"{month:%Y-%m}",
                    "exchange_final_date": exchange_date.isoformat(),
                    "rebuilt_minus_exchange_rate_bp": difference_bp,
                }
            )
    large = [
        row
        for row in differences
        if abs(row["rebuilt_minus_exchange_rate_bp"]) > FINAL_TOLERANCE_BP
    ]
    paired = sorted(by_leg["SR1"].keys() & by_leg["ZQ"].keys())
    spread_diffs = [round(by_leg["ZQ"][month] - by_leg["SR1"][month], 10) for month in paired]
    return {
        "rebuilt_months": len(finals),
        "exchange_final_inventory": inventory,
        "checked_contracts_by_root": {root: len(rows) for root, rows in by_leg.items()},
        "both_legs_checked_months": len(paired),
        "threshold_bp": FINAL_TOLERANCE_BP,
        "stop_if_more_than": 2,
        "status": "review_required" if len(large) > 2 else "pass",
        "differences_gt_0_5_bp": large,
        "max_abs_leg_difference_bp": max(
            abs(row["rebuilt_minus_exchange_rate_bp"]) for row in differences
        ),
        "max_abs_spread_difference_bp": max(map(abs, spread_diffs)),
        "spread_differences_gt_0_5_bp": [
            {"contract_month": f"{month:%Y-%m}", "rebuilt_minus_exchange_spread_bp": diff_bp}
            for month, diff_bp in zip(paired, spread_diffs, strict=True)
            if abs(diff_bp) > FINAL_TOLERANCE_BP
        ],
        "leg_checks": differences,
    }


def registered_rules() -> list[Rule]:
    """Declare the distinct 9 + 4 + 4 development cells from section 5."""
    groups: tuple[MonthGroup, ...] = ("all", "quarter_end", "other")
    return (
        [
            Rule(name=f"h1_{lead}m_{group}", hypothesis="h1", lead_months=lead, month_group=group)
            for lead in (1, 2, 3)
            for group in groups
        ]
        + [
            Rule(
                name=f"h2_k{minimum}_{'rrp' if gate else 'all'}",
                hypothesis="h2",
                minimum_inherited_days=minimum,
                rrp_gate=gate,
            )
            for minimum in (1, 2)
            for gate in (False, True)
        ]
        + [
            Rule(
                name=f"h3_exit{lag}_{'rrp' if gate else 'all'}",
                hypothesis="h3",
                exit_lag_business_days=lag,
                rrp_gate=gate,
            )
            for lag in (1, 3)
            for gate in (False, True)
        ]
    )


def event_window(entry: date, exit_: date, windows: Sequence[Window]) -> WindowName:
    """Assign an event by entry month and roll it into the next window if the exit crosses."""
    index = next(i for i, window in enumerate(windows) if window.start <= entry <= window.end)
    return windows[index + int(exit_ > windows[index].end)].name


def carry_event(month: date, calendar: Sequence[date], windows: Sequence[Window]) -> Event:
    """Schedule the next-month short and count inherited calendar days at the turn."""
    contract = shift_month(month, 1)
    first_next = bisect_left(calendar, contract)
    entry, anchor, exit_ = (
        calendar[first_next - 6],
        calendar[first_next - 1],
        calendar[first_next + 1],
    )
    return Event(
        hypothesis="h2",
        window=event_window(entry, exit_, windows),
        contract_month=contract,
        entry_date=entry,
        exit_date=exit_,
        inherited_days=(calendar[first_next] - contract).days,
        anchor_date=anchor,
    )


def tax_event(
    month: date, calendar: Sequence[date], windows: Sequence[Window], exit_lag: int
) -> Event:
    """Schedule the tax-date short from T-5 to T+1 or T+3 on the SOFR calendar."""
    index = bisect_left(calendar, month.replace(day=15))
    entry, anchor, exit_ = calendar[index - 5], calendar[index], calendar[index + exit_lag]
    return Event(
        hypothesis="h3",
        window=event_window(entry, exit_, windows),
        contract_month=month,
        entry_date=entry,
        exit_date=exit_,
        anchor_date=anchor,
    )


def plan(
    rule: Rule,
    windows: Sequence[Window],
    calendar: Sequence[date],
    expiries: Mapping[date, date],
) -> list[Event]:
    """Build calendar-only events for the two available windows and the known H2 boundary."""
    sample_months = [(win.name, month) for win in windows[:2] for month in months_in(win)]
    match rule.hypothesis:
        case "h1":
            return [
                Event(
                    hypothesis="h1",
                    window=window,
                    contract_month=month,
                    entry_date=expiries[shift_month(month, -rule.lead_months)],
                    exit_date=calendar[bisect_left(calendar, shift_month(month, 1))],
                    anchor_date=expiries[month],
                )
                for window, month in sample_months
                if rule.month_group == "all"
                or (month.month in QUARTER_ENDS) == (rule.month_group == "quarter_end")
            ]
        case "h2":
            return [
                event
                for _, month in sample_months
                if (event := carry_event(month, calendar, windows)).inherited_days
                >= rule.minimum_inherited_days
            ]
        case "h3":
            return [
                tax_event(month, calendar, windows, rule.exit_lag_business_days)
                for _, month in sample_months
                if month.month in TAX_MONTHS
            ]


def lag_rrp(frame: pd.DataFrame) -> pd.Series[float]:
    """Return the preceding SOFR-business-day balance in USD billion, preserving missing days."""
    return frame["rrp"].shift(1)


def rrp_calendar(inputs: Inputs, calendar: Sequence[date]) -> pd.DataFrame:
    """Reindex to SOFR business date labels so holidays and missing RRP observations differ."""
    return inputs.rrp_usd_bn.reindex(pd.to_datetime(calendar, utc=True)).to_frame()


def leg_mark(tape: pd.DataFrame, session: date, month: date) -> pd.Series[Any] | None:
    """Find the exact dated daily mark, excluding the exchange's final-settlement rows."""
    key = (session, month)
    if key not in tape.index:
        return None
    row = tape.loc[key, :]
    return None if row["is_final"] else row


def spread_mark(inputs: Inputs, session: date, month: date) -> SpreadMark | str:
    """Return one exact daily spread in rate bp or a missing-leg reason."""
    sr1 = leg_mark(inputs.sr1, session, month)
    zq = leg_mark(inputs.zq, session, month)
    if sr1 is None and zq is None:
        return "missing_SR1_and_ZQ_settlement"
    if sr1 is None:
        return "missing_SR1_settlement"
    if zq is None:
        return "missing_ZQ_settlement"
    if float(sr1["settle_px"]) <= 0:
        return "nonpositive_SR1_settlement"
    if float(zq["settle_px"]) <= 0:
        return "nonpositive_ZQ_settlement"
    return SpreadMark(
        spread_bp=round((float(sr1["settle_px"]) - float(zq["settle_px"])) * 100, 10),
        paired_tick_bp=(float(sr1["tick"]) + float(zq["tick"])) * 100,
    )


def decide(
    event: Event,
    inputs: Inputs,
    rrp_lagged: pd.Series[float],
    *,
    rrp_gate: bool,
    allow_placeholder: bool = False,
) -> Entry | str:
    """Select the dated spread using information usable at settlement on the entry date."""
    if event.entry_date < LAUNCH and not allow_placeholder:
        return "SR1_before_trading_launch"
    if rrp_gate:
        balance = rrp_lagged.loc[pd.Timestamp(event.entry_date, tz="UTC")]
        if pd.isna(balance):
            return "missing_RRP_for_previous_business_day"
        if balance >= RRP_THRESHOLD_USD_BN:
            return "previous_business_day_RRP_at_or_above_100bn"
    mark = spread_mark(inputs, event.entry_date, event.contract_month)
    if isinstance(mark, str):
        return f"entry_{mark}"
    direction = CONTRACTS_PER_LEG if event.hypothesis == "h1" else -CONTRACTS_PER_LEG
    return Entry(mark=mark, sr1_contracts=direction, zq_contracts=-direction)


def settle_trade(
    event: Event, entry: Entry, inputs: Inputs, finals: Mapping[date, Final]
) -> Trade | str:
    """Attach the realized return only after fixing the position, spread and cost at entry."""
    if event.hypothesis == "h1":
        final = finals[event.contract_month]
        if event.exit_date != final.available_date:
            msg = f"The final-value publication date disagrees for {event.contract_month:%Y-%m}"
            raise ValueError(msg)
        exit_spread_bp = final.spread_bp
    else:
        mark = spread_mark(inputs, event.exit_date, event.contract_month)
        if isinstance(mark, str):
            return f"exit_{mark}"
        exit_spread_bp = mark.spread_bp
    return Trade(event=event, entry=entry, exit_spread_bp=exit_spread_bp)


def event_record(event: Event) -> Json:
    """Serialize dates and month labels without outright marks."""
    return {
        "hypothesis": event.hypothesis,
        "window": event.window,
        "contract_month": f"{event.contract_month:%Y-%m}",
        "entry_date": event.entry_date.isoformat(),
        "exit_date": event.exit_date.isoformat(),
        "anchor_date": event.anchor_date.isoformat() if event.anchor_date else None,
        "inherited_days": event.inherited_days,
    }


def measure(
    name: str,
    events: Sequence[Event],
    inputs: Inputs,
    rrp_lagged: pd.Series[float],
    finals: Mapping[date, Final],
    *,
    rrp_gate: bool,
    allow_placeholder: bool = False,
) -> tuple[list[Trade], list[Json]]:
    """Evaluate eligible events in entry order and record the reason for every omitted trade."""
    trades: list[Trade] = []
    exclusions: list[Json] = []
    for event in sorted(events, key=lambda row: row.entry_date):
        if event.window == "holdout":
            result: Trade | str = "exit_in_holdout_window"
        else:
            entry = decide(
                event, inputs, rrp_lagged, rrp_gate=rrp_gate, allow_placeholder=allow_placeholder
            )
            result = entry if isinstance(entry, str) else settle_trade(event, entry, inputs, finals)
        if isinstance(result, str):
            exclusions.append({"rule": name, **event_record(event), "reason": result})
        else:
            trades.append(result)
    return trades, exclusions


def replay_registered(
    windows: Sequence[Window],
    calendar: Sequence[date],
    expiries: Mapping[date, date],
    *,
    inputs: Inputs,
    finals: Mapping[date, Final],
    rrp_lagged: pd.Series[float],
) -> RegisteredReplay:
    """Score the main rules once per available window and the other cells in development."""
    primary: dict[Hypothesis, list[Trade]] = {}
    samples: dict[str, list[Trade]] = {}
    cases: list[tuple[Event, bool]] = []
    exclusions: list[Json] = []
    for rule in registered_rules():
        events = plan(rule, windows, calendar, expiries)
        main = rule.name == PRIMARY_RULES[rule.hypothesis]
        selected = events if main else [event for event in events if event.window == "development"]
        cases.extend((event, rule.rrp_gate) for event in selected if event.window != "holdout")
        trades, rejected = measure(
            rule.name,
            selected,
            inputs,
            rrp_lagged,
            finals,
            rrp_gate=rule.rrp_gate,
        )
        exclusions.extend(rejected)
        samples[rule.name] = [trade for trade in trades if trade.event.window == "development"]
        if main:
            primary[rule.hypothesis] = trades
    return RegisteredReplay(
        primary=primary, development=samples, cases=cases, exclusions=exclusions
    )


def net_values(trades: Sequence[Trade], ticks: float = 1.0) -> Values:
    """Return chronological P&L net of both legs' costs, in rate bp per trade."""
    return np.array([trade.net_bp(ticks) for trade in trades], dtype=np.float64)


def hac(net_bp: Values, toolkit: Toolkit) -> tuple[float | None, float | None, int]:
    """Return Bartlett Newey-West t, SE in rate bp, and the registered lag in trade steps."""
    n = len(net_bp)
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 1)
    if n < 3 or float(np.ptp(net_bp)) <= 1e-12:
        return None, None, lag
    variance_bp2 = toolkit.long_run_var(net_bp, lag)
    if variance_bp2 <= 0:
        return None, None, lag
    se_bp = math.sqrt(variance_bp2 / n)
    return float(net_bp.mean()) / se_bp, se_bp, lag


def average(values: Sequence[float]) -> float | None:
    """Return a finite arithmetic mean or None on an empty sample."""
    return math.fsum(values) / len(values) if len(values) else None


def summarize(trades: Sequence[Trade], toolkit: Toolkit, ticks: float = 1.0) -> Metrics:
    """Compute per-trade moments, hit rate and the registered mean inference."""
    net_bp = net_values(trades, ticks)
    n = len(net_bp)
    mean_bp = float(net_bp.mean()) if n else None
    sd_bp = float(net_bp.std(ddof=1)) if n >= 2 else None
    t, se_bp, lag = hac(net_bp, toolkit)
    width_bp = float(norm.ppf(0.975)) * se_bp if se_bp is not None else None
    return {
        "n_trades": n,
        "mean_gross_bp": average([trade.gross_bp for trade in trades]),
        "mean_cost_bp": average([trade.entry.cost_bp(ticks) for trade in trades]),
        "mean_net_bp": mean_bp,
        "median_net_bp": float(np.median(net_bp)) if n else None,
        "net_sd_bp": sd_bp,
        "nw_t": t,
        "nw_lag": lag,
        "nw_se_bp": se_bp,
        "nw_ci_95_bp": (
            [mean_bp - width_bp, mean_bp + width_bp]
            if mean_bp is not None and width_bp is not None
            else None
        ),
        "hit_rate": float((net_bp > 0).mean()) if n else None,
        "skew": float(skew(net_bp)) if n >= 3 and float(np.ptp(net_bp)) > 1e-12 else None,
        "per_trade_sharpe": mean_bp / sd_bp if mean_bp is not None and sd_bp else None,
        "usd_per_trade": DV01_USD_PER_LEG * mean_bp if mean_bp is not None else None,
    }


def concentration(trades: Sequence[Trade], toolkit: Toolkit, ticks: float) -> Json:
    """Report individual tails and ranges of the re-estimated leave-one-out t statistic."""
    net_bp = net_values(trades, ticks)
    if len(net_bp) == 0:
        return {
            "worst_trade": None,
            "best_trade": None,
            "mean_without_worst_bp": None,
            "mean_without_best_bp": None,
            "leave_one_out_nw_t_range": None,
        }
    worst, best = int(net_bp.argmin()), int(net_bp.argmax())
    reduced = [np.delete(net_bp, i) for i in range(len(net_bp))]
    finite_t = [t for row in reduced if (t := hac(row, toolkit)[0]) is not None]
    return {
        "worst_trade": {**event_record(trades[worst].event), "net_bp": float(net_bp[worst])},
        "best_trade": {**event_record(trades[best].event), "net_bp": float(net_bp[best])},
        "mean_without_worst_bp": float(reduced[worst].mean()) if len(net_bp) > 1 else None,
        "mean_without_best_bp": float(reduced[best].mean()) if len(net_bp) > 1 else None,
        "leave_one_out_nw_t_range": [min(finite_t), max(finite_t)] if finite_t else None,
    }


def trade_record(trade: Trade) -> Json:
    """Write the dated spread and returns while keeping both outright marks private."""
    return {
        **event_record(trade.event),
        "entry_spread_bp": trade.entry.mark.spread_bp,
        "exit_spread_bp": trade.exit_spread_bp,
        "gross_bp": trade.gross_bp,
        "cost_bp": trade.entry.cost_bp(1.0),
        "net_bp": trade.net_bp(),
        "stress_net_bp": trade.net_bp(STRESS_TICKS),
    }


def analysis_year(trade: Trade) -> int:
    """Use contract years for H1 and entry years for the two calendar strategies."""
    event = trade.event
    return (event.contract_month if event.hypothesis == "h1" else event.entry_date).year


def headline(trades: Sequence[Trade], toolkit: Toolkit, window: Window) -> Json:
    """Return the main window row with the symmetric stress and concentration views."""
    base = summarize(trades, toolkit)
    stress = summarize(trades, toolkit, STRESS_TICKS)
    return {
        **base,
        **concentration(trades, toolkit, 1.0),
        "annualized_mean_net_bp": math.fsum(net_values(trades)) / window.years,
        "trades_per_year": len(trades) / window.years,
        "stress": {
            **stress,
            **concentration(trades, toolkit, STRESS_TICKS),
            "ticks_per_leg": STRESS_TICKS,
            "annualized_mean_net_bp": math.fsum(net_values(trades, STRESS_TICKS)) / window.years,
        },
    }


def summarize_hypothesis(
    hypothesis: Hypothesis,
    trades: Sequence[Trade],
    toolkit: Toolkit,
    development: Window,
    validation: Window,
) -> Json:
    """Build the two-window primary summary and the pre-registered gate decisions."""
    dev = [trade for trade in trades if trade.event.window == "development"]
    val = [trade for trade in trades if trade.event.window == "validation"]
    if not dev or not val:
        msg = f"No eligible {hypothesis.upper()} trades in at least one primary window"
        raise ValueError(msg)
    dev_stats = headline(dev, toolkit, development)
    val_stats = headline(val, toolkit, validation)
    regimes = development_checks(dev, toolkit)
    groups = {"development": dev, "validation": val}
    result = {
        "development": dev_stats,
        "validation": val_stats,
        "by_year": {
            window: {
                str(year): summarize(list(rows), toolkit)
                for year, rows in groupby(group, analysis_year)
            }
            for window, group in groups.items()
        },
        "development_regimes": regimes,
        "kill_criteria": gates(dev_stats, val_stats, regimes, h1=hypothesis == "h1"),
        "trades": [trade_record(trade) for trade in trades],
    }
    if hypothesis == "h1":
        result["quarter_end_vs_other"] = {
            window: {
                name: summarize(
                    [
                        trade
                        for trade in group
                        if (trade.event.contract_month.month in QUARTER_ENDS) == quarter_end
                    ],
                    toolkit,
                )
                for name, quarter_end in (("quarter_end", True), ("other", False))
            }
            for window, group in groups.items()
        }
    return result


def development_checks(trades: Sequence[Trade], toolkit: Toolkit) -> Json:
    """Describe the registered regime split and, for H1, the named September omission."""
    pre_2020 = [trade for trade in trades if analysis_year(trade) < 2020]
    later = [trade for trade in trades if analysis_year(trade) >= 2020]
    results: Json = {
        "2018_2019": summarize(pre_2020, toolkit),
        "2020_2022": summarize(later, toolkit),
    }
    if trades[0].event.hypothesis == "h1":
        september = [trade for trade in trades if trade.event.contract_month == SEPTEMBER_2019]
        if len(september) != 1:
            msg = "Expected exactly one eligible September 2019 H1 trade"
            raise ValueError(msg)
        other = [trade for trade in trades if trade.event.contract_month != SEPTEMBER_2019]
        results |= {
            "september_2019_trade": trade_record(september[0]),
            "without_september_2019": {
                **summarize(other, toolkit),
                **concentration(other, toolkit, 1.0),
            },
        }
    return results


def gates(dev: Json, validation: Json, regimes: Json, *, h1: bool) -> Json:
    """Apply the registered kill criteria independently to each hypothesis."""

    def strictly_positive(value: float | None) -> bool:
        return value is not None and value > 0

    dev_t = dev["nw_t"]
    dev_pass = strictly_positive(dev["mean_net_bp"]) and dev_t is not None and dev_t >= 1.0
    val_pass = strictly_positive(validation["mean_net_bp"])
    stress_net_bp = dev["stress"]["mean_net_bp"]
    stress_pass = strictly_positive(stress_net_bp)
    eligible = dev_pass and val_pass and stress_pass
    result = {
        "1_development": {
            "status": "pass" if dev_pass else "fail",
            "mean_net_bp": dev["mean_net_bp"],
            "nw_t": dev_t,
        },
        "2_validation": {
            "status": "pass" if val_pass else "fail",
            "mean_net_bp": validation["mean_net_bp"],
        },
        "3_development_stress": {
            "status": "pass" if stress_pass else "fail",
            "mean_net_bp": stress_net_bp,
        },
        "4_holdout": {"status": "awaiting_owner" if eligible else "ineligible", "run": False},
    }
    if h1:
        ex_sep = regimes["without_september_2019"]["mean_net_bp"]
        post_2019 = regimes["2020_2022"]["mean_net_bp"]
        before_2020_only = strictly_positive(dev["mean_net_bp"]) and not strictly_positive(
            post_2019
        )
        only_ex_sep = not strictly_positive(dev["mean_net_bp"]) and strictly_positive(ex_sep)
        result["h1_concentration_restriction"] = {
            "status": "blocks_validated" if before_2020_only or only_ex_sep else "clear",
            "positive_only_because_of_pre_2020": before_2020_only,
            "positive_only_without_september_2019": only_ex_sep,
            "post_2019_mean_net_bp": post_2019,
            "ex_september_2019_mean_net_bp": ex_sep,
        }
    return {**result, "verdict": "holdout_eligible" if eligible else "reject"}


def family_tests(
    samples: Mapping[str, Sequence[Trade]], toolkit: Toolkit
) -> tuple[list[Json], Json]:
    """Use one-sided net-return tests and empirical per-trade Sharpe dispersion across cells."""
    metrics = {name: summarize(trades, toolkit) for name, trades in samples.items()}
    raw = [
        float(norm.sf(t)) if (t := row["nw_t"]) is not None else None for row in metrics.values()
    ]
    adjusted = toolkit.adjust_pvalues([p if p is not None else 1.0 for p in raw], "holm")
    ratios = {
        name: sr for name, row in metrics.items() if (sr := row["per_trade_sharpe"]) is not None
    }
    if len(ratios) < 2:
        msg = "Deflated Sharpe requires at least two finite development trial Sharpes"
        raise ValueError(msg)
    sr_std = float(np.std(list(ratios.values()), ddof=1))
    best = max(ratios, key=ratios.__getitem__)
    rows: list[Json] = []
    for (name, row), p, holm_p in zip(metrics.items(), raw, adjusted, strict=True):
        deflated = (
            toolkit.dsr(net_values(samples[name]), len(samples), sr_std) if name in ratios else {}
        )
        probability = deflated.get("dsr")
        rows.append(
            {
                "id": name,
                **row,
                "p": p,
                "alternative": "mean_net_positive",
                "holm_p": holm_p,
                "deflated_sharpe_probability": (
                    probability if probability is not None and math.isfinite(probability) else None
                ),
            }
        )
    return rows, {
        "n_tests": len(samples),
        "n_finite_trial_sharpes": len(ratios),
        "trial_per_trade_sharpe_variance": sr_std**2,
        "best_per_trade_sharpe_cell": best,
        "best_cell_dsr": toolkit.dsr(net_values(samples[best]), len(samples), sr_std),
    }


def power_audit() -> Json:
    """Translate the registered power assumptions to t-equivalent net mean effects in rate bp."""
    assumed_sd_bp = 1.5
    return {
        "assumed_event_sd_bp": assumed_sd_bp,
        "registered_development_counts": {"h1": 55, "h2": 18, "h3": 22},
        "required_net_mean_bp_under_independence": {
            hypothesis: {
                "t_1": assumed_sd_bp / math.sqrt(n),
                "t_2": 2 * assumed_sd_bp / math.sqrt(n),
            }
            for hypothesis, n in (("h1", 55), ("h2", 18), ("h3", 22))
        },
    }


def corrupt_tape(tape: pd.DataFrame, after: date, multiplier: float) -> pd.DataFrame:
    """Alter all prices and ticks of one leg for sessions strictly after the decision date."""
    future = tape.index.get_level_values("trade_date") > after
    shifted = tape.copy()
    shifted.loc[future, "settle_px"] = multiplier * tape.loc[future, "settle_px"] + 1.0
    shifted.loc[future, "tick"] = multiplier * tape.loc[future, "tick"]
    return shifted


def corrupt_fixings(series: pd.Series[float], entry: date, shift: float) -> pd.Series[float]:
    """Alter same-date and later rates, which are embargoed at that settlement."""
    future = series.index >= pd.Timestamp(entry, tz="UTC")
    return series.mask(future, series + shift)


def verify_causality(
    inputs: Inputs,
    calendar: Sequence[date],
    cases: Sequence[tuple[Event, bool]],
) -> Json:
    """At every attempted entry date, corrupt all future data values and replay decisions."""
    aligned = rrp_calendar(inputs, calendar)
    assert_frame_causal(lag_rrp, aligned)
    rrp_lagged = lag_rrp(aligned)
    unique = sorted(set(cases), key=lambda case: case[0].entry_date)
    expected = {
        (event, gate): decide(event, inputs, rrp_lagged, rrp_gate=gate) for event, gate in unique
    }
    cuts = sorted({event.entry_date for event, _ in unique})
    prior_decisions = 0
    for cutoff in cuts:
        future_rrp = inputs.rrp_usd_bn.index >= pd.Timestamp(cutoff, tz="UTC")
        changed_rrp = inputs.rrp_usd_bn.mask(
            future_rrp, inputs.rrp_usd_bn.ge(RRP_THRESHOLD_USD_BN).map({True: 0.0, False: 10_000.0})
        )
        changed = replace(
            inputs,
            sr1=corrupt_tape(inputs.sr1, cutoff, 1.137),
            zq=corrupt_tape(inputs.zq, cutoff, 0.839),
            sofr_pct=corrupt_fixings(inputs.sofr_pct, cutoff, 3.25),
            effr_pct=corrupt_fixings(inputs.effr_pct, cutoff, -6.50),
            rrp_usd_bn=changed_rrp,
        )
        changed_lagged = lag_rrp(rrp_calendar(changed, calendar))
        past = {
            (event, gate): entry
            for (event, gate), entry in expected.items()
            if event.entry_date <= cutoff
        }
        result = {
            (event, gate): decide(event, changed, changed_lagged, rrp_gate=gate)
            for event, gate in past
        }
        if result != past:
            failures = [event_record(case[0]) for case in past if result[case] != past[case]]
            msg = f"Changed entry or position after perturbing future data at {cutoff}: {failures}"
            raise AssertionError(msg)
        prior_decisions += len(past)
    return {
        "status": "pass",
        "distinct_entry_dates": len(cuts),
        "distinct_decisions": len(unique),
        "past_decision_comparisons": prior_decisions,
        "rrp_repository_causality_check": "pass",
    }


def synthetic_checks(windows: Sequence[Window]) -> None:
    """Check a hand-weighted month, exact timing, P&L signs and the validation cut."""
    previous, first, last, publication = (
        date(2021, 12, 31),
        date(2022, 1, 3),
        date(2022, 1, 31),
        date(2022, 2, 1),
    )
    rates = {previous: 1.0, first: 2.0, last: 3.0}
    rebuilt = rebuild_month(
        date(2022, 1, 1),
        (previous, first, last, publication),
        rates,
        {day: rate + 0.10 for day, rate in rates.items()},
    )
    assert math.isclose(rebuilt.sofr_bp, (2 * 100 + 28 * 200 + 300) / 31)
    assert math.isclose(rebuilt.spread_bp, 10.0)
    assert rebuilt.available_date == publication

    august = (date(2024, 8, 23), *[date(2024, 8, d) for d in range(26, 31)])
    september = tuple(date(2024, 9, d) for d in (3, 4, 5, 6, 9, 10, 11, 12, 13, 16, 17, 18, 19))
    turn = carry_event(date(2024, 8, 1), august + september, windows)
    assert (turn.entry_date, turn.exit_date, turn.inherited_days) == (august[0], september[1], 2)
    tax = tax_event(date(2024, 9, 1), september, windows, 1)
    assert (tax.entry_date, tax.anchor_date, tax.exit_date) == (
        september[4],
        september[9],
        september[10],
    )
    assert event_window(DATA_END, windows[1].end, windows) == "validation"
    assert event_window(DATA_END, BOUNDARY_DAYS[1], windows) == "holdout"
    assert event_window(windows[0].end, windows[1].start, windows) == "validation"

    rates_at_business_dates = pd.DataFrame(
        {"rrp": [99.0, 100.0, np.nan, 42.0]},
        index=pd.to_datetime((previous, first, last, publication), utc=True),
    )
    np.testing.assert_equal(lag_rrp(rates_at_business_dates).to_numpy(), [np.nan, 99, 100, np.nan])

    entry = Entry(
        mark=SpreadMark(spread_bp=-1.0, paired_tick_bp=0.75),
        sr1_contracts=-CONTRACTS_PER_LEG,
        zq_contracts=CONTRACTS_PER_LEG,
    )
    trade = Trade(event=turn, entry=entry, exit_spread_bp=-2.5)
    assert math.isclose(trade.gross_bp, 1.50)
    assert math.isclose(trade.net_bp(), 0.63)
    assert math.isclose(trade.net_bp(STRESS_TICKS), 0.255)
    reverse = replace(entry, sr1_contracts=-entry.sr1_contracts, zq_contracts=-entry.zq_contracts)
    assert math.isclose(replace(trade, entry=reverse).gross_bp, -1.50)


def data_audit(inputs: Inputs, calendar: Sequence[date], trades: Sequence[Trade]) -> Json:
    """Show missing sessions, pre-launch quote counts and liquidity-field coverage."""
    business = set(calendar) - set(BOUNDARY_DAYS)
    daily = {
        root: tape.loc[~tape["is_final"]].groupby(level="trade_date").size()
        for root, tape in (("SR1", inputs.sr1), ("ZQ", inputs.zq))
    }
    first_sr1 = inputs.sr1.loc[inputs.sr1.index.get_level_values("trade_date") < LAUNCH]
    before = [
        {
            "date": cast(date, day).isoformat(),
            "rows": len(group),
            "rows_without_positive_open_interest": int(
                (group["open_interest"].fillna(0) <= 0).sum()
            ),
            "rows_without_positive_cleared_volume": int(
                (group["cleared_volume"].fillna(0) <= 0).sum()
            ),
        }
        for day, group in first_sr1.groupby(level="trade_date")
    ]
    volume: dict[str, Json] = {}
    for root, tape in (("SR1", inputs.sr1), ("ZQ", inputs.zq)):
        keys = pd.MultiIndex.from_tuples(
            [(trade.event.entry_date, trade.event.contract_month) for trade in trades]
        )
        values = tape["cleared_volume"].reindex(keys)
        zero_volume = values.eq(0).fillna(False)
        volume[root] = {
            "entry_leg_observations": len(values),
            "missing_cleared_volume": int(values.isna().sum()),
            "zero_cleared_volume": int(zero_volume.sum()),
            "zero_volume_entries": [
                event_record(trade.event)
                for trade, is_zero in zip(trades, zero_volume, strict=True)
                if is_zero
            ],
        }
    return {
        "pre_launch_sr1_rows": before,
        "zq_missing_sessions_with_sr1_and_sofr": [
            {"date": day.isoformat(), "sr1_rows": int(daily["SR1"].loc[day]), "zq_rows": 0}
            for day in sorted((set(daily["SR1"].index) & business) - set(daily["ZQ"].index))
            if day >= LAUNCH
        ],
        "june_2020_zq_daily_coverage": {
            day.isoformat(): int(daily["ZQ"].get(day, 0))
            for day in (date(2020, 6, 29), MISSING_MONTH_END, date(2020, 7, 1))
        },
        "nonpositive_settlement_rows": {
            root: int((tape["settle_px"] <= 0).sum())
            for root, tape in (("SR1", inputs.sr1), ("ZQ", inputs.zq))
        },
        "sofr_business_days_missing_rrp": [
            day.isoformat()
            for day in sorted(business - by_effective_date(inputs.rrp_usd_bn).keys())
        ],
        "effr_effective_dates_outside_sofr_calendar": [
            day.isoformat()
            for day in sorted(by_effective_date(inputs.effr_pct).keys() - business)
            if day >= min(calendar)
        ],
        "primary_entry_volume_coverage": volume,
    }


def label_years(ax: Axes, first: date, last: date) -> None:
    """Place date-axis year labels at January 1 within the chart's date span."""
    years = range(first.year + 1, last.year + 1)
    ticks = np.array([date(year, 1, 1) for year in years], dtype="datetime64[D]")
    ax.set_xticks(ticks, [str(year) for year in years])


def draw_figures(folder: Path, primary: Mapping[Hypothesis, Sequence[Trade]]) -> None:
    """Plot contract-month H1 returns and separate development and validation P&L paths."""
    colors = {"development": "#175e7c", "validation": "#a74e26"}
    figure = Figure(figsize=(10.2, 4.6), layout="constrained")
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    for window, color in colors.items():
        trades = [trade for trade in primary["h1"] if trade.event.window == window]
        dates = np.array([trade.event.contract_month for trade in trades], dtype="datetime64[D]")
        ax.bar(
            dates,
            net_values(trades),
            width=20,
            color=color,
            label=window.title(),
        )
    september = next(t for t in primary["h1"] if t.event.contract_month == SEPTEMBER_2019)
    ax.annotate(
        f"Sep 2019  {september.net_bp():+.1f} bp",
        xy=(SEPTEMBER_2019, september.net_bp()),
        xytext=(20, 5),
        textcoords="offset points",
        ha="left",
        va="bottom",
        fontsize=9,
        arrowprops={"arrowstyle": "-", "color": "#44525b"},
    )
    ax.set(
        title="H1 · Funding insurance by contract month",
        ylabel="Net P&L (rate bp per trade)",
        xlabel="Contract month",
    )
    ax.axhline(0, linewidth=0.8, color="#44525b")
    ax.grid(axis="y", alpha=0.22)
    ax.set_axisbelow(True)
    label_years(ax, primary["h1"][0].event.contract_month, primary["h1"][-1].event.contract_month)
    ax.legend(frameon=False, loc="lower right")
    figure.savefig(folder / "h1_trade_returns.png", dpi=160)

    figure = Figure(figsize=(11, 4.5), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, 2, sharey=True)
    line_colors = {"h1": "#175e7c", "h2": "#a74e26", "h3": "#56734b"}
    for ax, window in zip(axes, colors, strict=True):
        groups = {
            h: [t for t in trades if t.event.window == window] for h, trades in primary.items()
        }
        start = min(trade.event.entry_date for trade in chain.from_iterable(groups.values()))
        end = max(trade.event.exit_date for trade in chain.from_iterable(groups.values()))
        for h, trades in groups.items():
            exit_dates = [start, *(trade.event.exit_date for trade in trades), end]
            net_bp = net_values(trades)
            values = [0.0, *net_bp.cumsum(), math.fsum(net_bp)]
            ax.step(
                exit_dates,
                values,
                where="post",
                label=h.upper(),
                color=line_colors[h],
                linewidth=1.7,
            )
        ax.axhline(0, linewidth=0.8, color="#44525b")
        ax.grid(axis="y", alpha=0.22)
        ax.set(title=window.title(), xlabel="Exit or final-value publication date")
        label_years(ax, start, end)
    axes[0].set_ylabel("Cumulative net P&L (rate bp)")
    axes[1].legend(frameon=False, loc="lower left")
    figure.suptitle("STIR-1 · Cumulative net P&L by window")
    figure.savefig(folder / "cumulative_net.png", dpi=160)


def write_results(folder: Path, results: Json) -> None:
    """Write deterministic JSON containing dates, derived quantities, and audit decisions."""
    (folder / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def run(folder: Path) -> None:
    """Recompute the registered study, its amendments, and its one dated sensitivity."""
    repository = folder.parents[3]
    toolkit = load_toolkit(repository)
    manifest = stir1.manifest()
    windows = read_windows(repository, manifest)
    development, validation, _ = windows
    synthetic_checks(windows)
    inputs = load_inputs(manifest, validation.end)
    sofr, effr = by_effective_date(inputs.sofr_pct), by_effective_date(inputs.effr_pct)
    calendar = (*sorted(sofr), *BOUNDARY_DAYS)
    if max(sofr) != DATA_END or (sofr.keys() - effr.keys()):
        msg = "The common SOFR calendar or EFFR coverage is incomplete"
        raise ValueError(msg)
    expiries = expirations(inputs.zq)
    sr1_expiries = expirations(inputs.sr1)
    all_months = months_in(development) + months_in(validation)
    if any(expiries[m] != sr1_expiries[m] for m in all_months):
        msg = "SR1 and ZQ last-trading dates disagree in the sample"
        raise ValueError(msg)
    finals = {month: rebuild_month(month, calendar, sofr, effr) for month in all_months}
    final_check = audit_finals(inputs, finals)
    if final_check["status"] != "pass":
        write_results(folder, {"final_value_check": final_check, "status": "review_required"})
        msg = "More than two exchange leg finals differ by over 0.5 bp. Review results.json."
        raise ValueError(msg)

    rrp_lagged = lag_rrp(rrp_calendar(inputs, calendar))
    replay = replay_registered(
        windows, calendar, expiries, inputs=inputs, finals=finals, rrp_lagged=rrp_lagged
    )
    h1_development = replay.development[PRIMARY_RULES["h1"]]
    h1_plans = plan(registered_rules()[0], windows, calendar, expiries)
    missing = next(event for event in h1_plans if event.entry_date == MISSING_MONTH_END)
    early = replace(missing, entry_date=MISSING_MONTH_END - timedelta(days=1))
    extra_id = "h1_1m_all_june_2020_previous_session"
    extra_trades, extra_exclusions = measure(
        extra_id, [early], inputs, rrp_lagged, finals, rrp_gate=False
    )
    alternative = sorted(
        [trade for trade in h1_development if trade.event.contract_month != early.contract_month]
        + extra_trades,
        key=lambda trade: trade.event.entry_date,
    )

    may = next(event for event in h1_plans if event.contract_month == development.start)
    placeholder = replace(may, entry_date=date(2018, 4, 27))
    placeholder_trades, placeholder_exclusions = measure(
        "amendment_2_placeholder",
        [placeholder],
        inputs,
        rrp_lagged,
        finals,
        rrp_gate=False,
        allow_placeholder=True,
    )
    causality = verify_causality(inputs, calendar, [*replay.cases, (early, False)])
    secondary, dsr = family_tests(replay.development, toolkit)
    full_rows, full_dsr = family_tests(replay.development | {extra_id: alternative}, toolkit)
    results: Json = {
        "study": "STIR-1",
        "researcher": "Codex",
        "windows": manifest["windows"],
        "final_value_check": final_check,
        "causality_self_check": causality,
        "power": power_audit(),
        "n_variants_evaluated": len(full_rows),
        "n_registered_distinct_variants": len(secondary),
        "n_exploratory_variants": 1,
        "secondary": secondary,
        "secondary_deflated_sharpe": dsr,
        "all_trials_deflated_sharpe": full_dsr,
        "all_trials_holm": [{"id": row["id"], "holm_p": row["holm_p"]} for row in full_rows],
        "exploratory": [
            {
                "id": extra_id,
                "headline": headline(alternative, toolkit, development),
                "substituted_trade": [trade_record(trade) for trade in extra_trades],
                "all_trials_test": full_rows[-1],
            }
        ],
        "amendment_2_counterfactual": {
            "excluded_placeholder_trades": [trade_record(trade) for trade in placeholder_trades],
            "development_with_placeholder": headline(
                placeholder_trades + h1_development, toolkit, development
            ),
        },
        "excluded_trades": replay.exclusions + extra_exclusions + placeholder_exclusions,
        "data_audit": data_audit(
            inputs, calendar, list(chain.from_iterable(replay.primary.values()))
        ),
        "synthetic_checks": "pass",
    }

    results.update(
        {
            h: summarize_hypothesis(h, trades, toolkit, development, validation)
            for h, trades in replay.primary.items()
        }
    )
    write_results(folder, results)
    draw_figures(folder, replay.primary)


if __name__ == "__main__":
    run(Path(__file__).resolve().parent)
