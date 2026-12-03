"""Reconcile ATT-1 under C1, then evaluate the frozen Round 2 declaration."""

import hashlib
import json
import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, time, timedelta
from functools import partial
from runpy import run_path
from typing import Any, Literal, cast

import numpy as np
import pandas as pd
import study

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import att1

DECLARATION_SHA256 = "74c9fe58a789a3344025adc8b9719848b89c58c39764888f000aa73f66a41558"
MIN_TRADES = 20
type Window = Literal["development", "validation"]
type Market = dict[date, study.Session]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Declared reversal with session offsets from the BLS release date."""

    id: str
    root: study.Root
    releases: Literal["all", "cpi", "empsit"]
    attention: Literal["any", "low"]
    regime: Literal["any", "changed", "unchanged"]
    entry_sessions: int
    exit_sessions: int

    def trade_rule(self) -> study.Rule:
        """Return the shared mark and roll conventions for this variant's holding interval."""
        return replace(
            study.H1,
            key=self.id,
            root=self.root,
            entry_sessions=self.entry_sessions,
            exit_sessions=self.exit_sessions,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Shared event and session clocks and the announcement times for target-range moves."""

    windows: study.Windows
    sessions: tuple[date, ...]
    calendar: study.Calendar
    changes: tuple[pd.Timestamp, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """One root's as-of observations and event inputs, plus registered desk round-trip cost."""

    market: Market
    features: pd.DataFrame
    desk_round_trip_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """Derived event returns and their trade- and event-level statistics."""

    rows: tuple[study.Outcome, ...]
    summary: study.Summary


@dataclass(frozen=True, slots=True, kw_only=True)
class SharpeFamily:
    """Trial count and development dispersion for the expected maximum Sharpe benchmark."""

    n_trials: int
    development_sharpe_sd: float


def load_declaration() -> tuple[tuple[Variant, ...], tuple[pd.Timestamp, ...]]:
    """Load the frozen strategy variants and local FOMC statement clocks before scoring."""
    raw = (study.OUTPUT / "round2_declared.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != DECLARATION_SHA256:
        msg = "Round 2 declaration differs from the frozen pre-scoring file"
        raise ValueError(msg)
    declaration = json.loads(raw)
    variants = tuple(Variant(**row) for row in declaration["variants"])
    if not 1 <= len(variants) <= 10 or len({variant.id for variant in variants}) != len(variants):
        msg = "Round 2 declaration must have one to ten distinct variants"
        raise ValueError(msg)
    common = declaration["common"]
    dates = common["policy_change_announcement_dates"]
    statements = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    selected = statements.loc[statements["date"].isin(dates)].sort_values("date")
    if selected["date"].to_list() != dates:
        msg = "A declared target-range move has a missing or non-unique FOMC statement time"
        raise ValueError(msg)
    changes = tuple(
        study.at(date.fromisoformat(day), time.fromisoformat(clock))
        for day, clock in selected[["date", "statement_et"]].itertuples(index=False, name=None)
    )
    return variants, changes


def c1_features(market: Market, root: study.Root, inputs: Inputs) -> pd.DataFrame:
    """Compute the prior-20 positive-volume non-BLS-session activity baseline under C1."""
    usable_sessions = tuple(
        day
        for day in inputs.sessions
        if day in inputs.calendar
        or (
            (session := market.get(day)) is not None
            and math.isfinite(session.volume_contracts)
            and session.volume_contracts > 0
        )
    )
    return study.event_features(market, root, usable_sessions, inputs.calendar, expanded=False)


def reversal_signals(features: pd.DataFrame, *, use_low_attention: bool) -> pd.DataFrame:
    """Set the yield direction from prior-only event cutoffs, before cohort or regime filters."""
    if use_low_attention:
        low = study.decisions(features, study.H2)
        return low.assign(position_yield=-low["position_yield"])
    reaction_bp = features["reaction_bp"]
    absolute_bp = reaction_bp.abs()
    cutoff_bp = absolute_bp.shift(1).expanding(min_periods=study.MIN_EARLIER_EVENTS).median()
    direction = -np.sign(reaction_bp)
    return pd.DataFrame(
        {
            # The shared scorer uses this field for missing-input diagnostics only.
            "attention": 1.0,
            "reaction_bp": reaction_bp,
            "reaction_cutoff_bp": cutoff_bp,
            "position_yield": direction.where(absolute_bp.ge(cutoff_bp), 0.0).where(
                reaction_bp.notna() & cutoff_bp.notna()
            ),
        }
    )


def changed_by_entry(entry: pd.Timestamp, changes: tuple[pd.Timestamp, ...]) -> bool:
    """Check for an announced target-range move in the six calendar months through entry."""
    lower = entry.tz_convert(study.NY) - pd.DateOffset(months=6)
    return bisect_right(changes, entry) > bisect_right(changes, lower)


def filter_signals(
    signals: pd.DataFrame, variant: Variant, sessions: tuple[date, ...], inputs: Inputs
) -> pd.DataFrame:
    """Restrict release dates and apply the regime as an entry-time veto, retaining flats."""
    days = pd.DatetimeIndex(signals.index).tz_convert(study.NY).date
    if variant.releases != "all":
        signals = signals.loc[[variant.releases in inputs.calendar[day] for day in days]]
        days = pd.DatetimeIndex(signals.index).tz_convert(study.NY).date
    if variant.regime == "any":
        return signals
    offset = variant.entry_sessions
    entry_days = dict(zip(sessions[:-offset], sessions[offset:], strict=True))
    require_change = variant.regime == "changed"
    allow = pd.Series(
        [
            day not in entry_days
            or changed_by_entry(study.at(entry_days[day], study.AFTERNOON), inputs.changes)
            == require_change
            for day in days
        ],
        index=signals.index,
        dtype=bool,
    )
    position = signals["position_yield"]
    return signals.assign(position_yield=position.where(position.isna() | allow, 0.0))


def evaluate_window(
    variant: Variant,
    panel: Panel,
    inputs: Inputs,
    stats: study.QuantStats,
    *,
    window: Window,
    development: Evaluation | None = None,
) -> Evaluation:
    """Score a single permitted window with the declared decision and split conventions."""
    dev_end = inputs.windows.development[1]
    split = bisect_right(inputs.sessions, dev_end)
    if window == "development":
        sessions = inputs.sessions[:split]
        features = panel.features.loc[: study.at(dev_end, study.REACTION_END)]
    else:
        sessions = inputs.sessions
        features = panel.features
    signals = reversal_signals(features, use_low_attention=variant.attention == "low")
    if window == "validation":
        # Keep any late development release whose exit can fall in validation.
        boundary = sessions[split - variant.exit_sessions]
        signals = signals.loc[study.at(boundary, study.REACTION_END) :]
    scored = study.score(
        variant.trade_rule(),
        filter_signals(signals, variant, sessions, inputs),
        panel.market,
        sessions,
        inputs.calendar,
        windows=inputs.windows,
        desk_round_trip_bp=panel.desk_round_trip_bp,
        development_only=window == "development",
    )
    if development is not None:
        earlier = {
            row.day: (row.path.entry, row.path.exit)
            for row in development.rows
            if row.path is not None
        }
        if any(
            row.window == "development"
            and row.path is not None
            and earlier.get(row.day) != (row.path.entry, row.path.exit)
            for row in scored
        ):
            msg = "A development exit changes when validation sessions become available"
            raise ValueError(msg)
    rows = tuple(row for row in scored if row.window == window)
    return Evaluation(rows=rows, summary=study.summarize(rows, stats))


def pick_variant(development: dict[str, Evaluation]) -> str | None:
    """Rank eligible variants by the full-precision development desk-net Newey-West t."""
    eligible = {
        key: t
        for key, evaluation in development.items()
        if evaluation.summary["trades"] >= MIN_TRADES
        and (t := evaluation.summary["desk_net"]["nw_t"]) is not None
    }
    return max(eligible, key=eligible.__getitem__, default=None)


def public_summary(summary: study.Summary) -> dict[str, object]:
    """Keep desk-net and stress results at the approved order DV01, with their denominators."""
    return {key: value for key, value in summary.items() if key != "gross"}


def sharpe_family(sharpes: Sequence[float | None]) -> SharpeFamily:
    """Use defined development Sharpes for dispersion and count every declared trial."""
    defined = [sr for sr in sharpes if sr is not None and math.isfinite(sr)]
    if len(defined) < 2:
        msg = "Cross-trial Sharpe dispersion requires two defined development Sharpes"
        raise ValueError(msg)
    return SharpeFamily(n_trials=len(sharpes), development_sharpe_sd=float(np.std(defined, ddof=1)))


def window_result(
    evaluation: Evaluation,
    p_holm: float | None,
    families: dict[str, SharpeFamily],
    stats: study.QuantStats,
) -> dict[str, object]:
    """Export sample counts, net and stressed returns, and selection-aware diagnostics."""
    trades = [row for row in evaluation.rows if row.status == "trade"]
    values_bp = np.asarray([row.net_bp for row in trades], dtype=np.float64)
    deflated = (
        {
            key: {
                metric: study.finite(value)
                for metric, value in stats["dsr"](
                    values_bp, family.n_trials, family.development_sharpe_sd
                ).items()
                if metric in {"dsr", "psr0", "sr0"}
            }
            for key, family in families.items()
        }
        if len(trades) >= 3 and np.ptp(values_bp) > 0
        else dict.fromkeys(families)
    )
    return {
        **public_summary(evaluation.summary),
        "entry_fallback_marks": sum(row.entry_close_age_min is not None for row in trades),
        "exit_fallback_marks": sum(row.exit_close_age_min is not None for row in trades),
        "p_one_sided": study.p_value(evaluation.summary),
        "p_holm_one_sided": p_holm,
        "deflated_sharpe": deflated,
    }


def reconcile(
    panel: Panel, inputs: Inputs, original: dict[str, Any], stats: study.QuantStats
) -> dict[str, object]:
    """Recompute H1 and H2 under C1 and check unchanged-trade returns against Round 1."""
    comparison: dict[str, object] = {}
    for rule in (study.H1, study.H2):
        decision_fn = partial(study.decisions, rule=rule)
        assert_causal(decision_fn, panel.features)
        scored = study.score(
            rule,
            decision_fn(panel.features),
            panel.market,
            inputs.sessions,
            inputs.calendar,
            windows=inputs.windows,
            desk_round_trip_bp=panel.desk_round_trip_bp,
        )
        windows: dict[str, object] = {}
        for name in study.OBSERVED_WINDOWS:
            rows = [row for row in scored if row.window == name]
            old = original["primary"][rule.key][name]
            old_trades = {row["date"]: row["net_bp"] for row in old["trade_ledger"]}
            new_trades = {row.day.isoformat(): row.net_bp for row in rows if row.status == "trade"}
            common = old_trades.keys() & new_trades.keys()
            if any(old_trades[day] != new_trades[day] for day in common):
                msg = "C1 changed the P&L of a trade common to both attention conventions"
                raise ValueError(msg)
            windows[name] = {
                "original": {
                    key: old[key]
                    for key in ("events", "eligible_events", "trades", "desk_net", "stress")
                },
                "c1": public_summary(study.summarize(rows, stats)),
                "trade_dates_added": sorted(new_trades.keys() - old_trades.keys()),
                "trade_dates_removed": sorted(old_trades.keys() - new_trades.keys()),
            }
        comparison[rule.key] = windows
    return comparison


def self_check() -> None:
    """Check C1 control membership and the exact release and age boundaries of the policy filter."""
    sessions = tuple(date(2023, 1, 2) + timedelta(days=i) for i in range(24))
    session = study.Session(
        contract=(1, "ZNH3", 2023),
        volume_contracts=0.0,
        variance=0.0,
        before_release=None,
        reaction_end=None,
        early_entry=None,
        afternoon=None,
    )
    volume = [*range(1, 21), 1000, 1000, 0, 21]
    market = {
        day: replace(session, volume_contracts=float(value))
        for day, value in zip(sessions, volume, strict=True)
    }
    inputs = Inputs(
        sessions=sessions,
        calendar={sessions[20]: ("ximpim",), sessions[21]: ("eci",), sessions[-1]: ("cpi",)},
        changes=(),
        windows=study.Windows(
            development=(sessions[0], sessions[-1]),
            validation=(date.max, date.max),
            holdout=(date.max, date.max),
        ),
    )
    assert c1_features(market, "ZN", inputs)["volume"].iloc[0] == 2.0
    incomplete = {day: row for day, row in market.items() if day != sessions[0]}
    assert math.isnan(float(c1_features(incomplete, "ZN", inputs)["volume"].iloc[0]))

    change = study.at(date(2022, 11, 2), time(14))
    future = study.at(date(2023, 6, 14), time(14))
    announcements = (change, future)
    assert not changed_by_entry(change - pd.Timedelta(minutes=1), announcements)
    assert changed_by_entry(change, announcements)
    assert changed_by_entry(study.at(date(2023, 5, 2), time(13, 59)), announcements)
    assert not changed_by_entry(study.at(date(2023, 5, 2), time(14)), announcements)

    event_day = date(2022, 11, 1)
    entry_day = date(2022, 11, 2)
    regime_sessions = (event_day, entry_day)
    test_signals = pd.DataFrame(
        {"position_yield": [-1.0]},
        index=pd.DatetimeIndex([study.at(event_day, study.REACTION_END)]),
    )
    variant = Variant(
        id="test",
        root="ZN",
        releases="all",
        attention="any",
        regime="changed",
        entry_sessions=1,
        exit_sessions=5,
    )
    known = replace(inputs, changes=announcements)
    assert (
        filter_signals(test_signals, variant, regime_sessions, known)["position_yield"].iloc[0]
        == -1
    )
    steady = replace(variant, regime="unchanged")
    assert (
        filter_signals(test_signals, steady, regime_sessions, known)["position_yield"].iloc[0] == 0
    )


def load_panels(
    variants: Sequence[Variant],
    inputs: Inputs,
    counts: dict[str, int],
    non_sessions: tuple[date, ...],
    delivery_calendar: study.DeliveryCalendar,
) -> dict[study.Root, Panel]:
    """Validate the bounded extract and use its registered front and first-notice conventions."""
    desk = desk_cost.load(att1.study_dir() / "desk_cost.toml")
    roots = dict.fromkeys(variant.root for variant in variants)
    panels: dict[study.Root, Panel] = {}
    for root in roots:
        market, _, _ = study.prepare_root(
            root,
            inputs.sessions,
            inputs.calendar,
            counts,
            delivery_calendar,
            development_end=inputs.windows.development[1],
            non_sessions=non_sessions,
        )
        features = c1_features(market, root, inputs)
        for attention in {variant.attention for variant in variants if variant.root == root}:
            assert_causal(partial(reversal_signals, use_low_attention=attention == "low"), features)
        panels[root] = Panel(
            market=market,
            features=features,
            desk_round_trip_bp=desk[root].round_trip_bp(desk_cost.DECISION_K),
        )
    return panels


def run() -> dict[str, object]:
    """Score development, freeze the winner, then score validation and write no input data."""
    variants, changes = load_declaration()
    windows, session_rows, calendar, counts = study.load_inputs()
    inputs = Inputs(
        windows=windows,
        sessions=tuple(day for day in session_rows if day.weekday() < 5),
        calendar=calendar,
        changes=changes,
    )
    non_sessions = tuple(day for day in session_rows if day.weekday() >= 5)
    stats = cast(
        study.QuantStats,
        run_path(str(study.SKILLS / "quant-alpha-research" / "scripts" / "qar.py")),
    )
    micro = run_path(str(study.SKILLS / "ust-market-microstructure" / "scripts" / "ust_micro.py"))
    delivery_calendar = cast(study.DeliveryCalendar, micro["delivery_calendar"])
    study.self_check(stats)
    self_check()
    panels = load_panels(variants, inputs, counts, non_sessions, delivery_calendar)
    development = {
        variant.id: evaluate_window(
            variant, panels[variant.root], inputs, stats, window="development"
        )
        for variant in variants
    }
    pick = pick_variant(development)
    validation = {
        variant.id: evaluate_window(
            variant,
            panels[variant.root],
            inputs,
            stats,
            window="validation",
            development=development[variant.id],
        )
        for variant in variants
    }

    original_bytes = (study.OUTPUT / "results.json").read_bytes()
    original = json.loads(original_bytes)
    round1_summaries = [
        *(original["primary"][rule.key]["development"] for rule in (study.H1, study.H2)),
        *original["secondary_tests"],
    ]
    if len(round1_summaries) != len(study.RULES) or original["decision_dv01_usd"] != 3000:
        msg = "Round 1 development trial family or decision DV01 does not match the declaration"
        raise ValueError(msg)
    sr_round1 = [summary["desk_net"]["sharpe_per_trade"] for summary in round1_summaries]
    sr_round2 = [
        evaluation.summary["desk_net"]["sharpe_per_trade"] for evaluation in development.values()
    ]
    families = {
        "round2": sharpe_family(sr_round2),
        "both_rounds": sharpe_family([*sr_round1, *sr_round2]),
    }
    results = {
        name: {
            key: window_result(evaluation, p_holm, families, stats)
            for (key, evaluation), p_holm in zip(
                evaluations.items(),
                study.holm([item.summary for item in evaluations.values()], stats),
                strict=True,
            )
        }
        for name, evaluations in (("development", development), ("validation", validation))
    }
    gate = (
        study.kill_criteria(development[pick].summary, validation[pick].summary) if pick else None
    )
    return {
        "study": "ATT-1",
        "researcher": "Codex",
        "round": 2,
        "declaration_sha256": DECLARATION_SHA256,
        "original_results_sha256": hashlib.sha256(original_bytes).hexdigest(),
        "decision_dv01_usd": 1000 * desk_cost.DECISION_K,
        "round1_c1_comparison": reconcile(panels["ZN"], inputs, original, stats),
        "sharpe_families": {key: asdict(family) for key, family in families.items()},
        "selection": {"pick": pick, "minimum_development_trades": MIN_TRADES, "gate": gate},
        "variants": [
            {
                **asdict(variant),
                "eligible_for_selection": development[variant.id].summary["trades"] >= MIN_TRADES
                and development[variant.id].summary["desk_net"]["nw_t"] is not None,
                **{name: values[variant.id] for name, values in results.items()},
            }
            for variant in variants
        ],
    }


def main() -> None:
    """Write the deterministic, price-free results beside the declaration."""
    result = run()
    (study.OUTPUT / "round2.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
