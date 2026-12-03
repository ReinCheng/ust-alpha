"""Replay the frozen STIR-1 round 2 declaration on the two available windows.

Run with ``uv run --locked .venv/bin/python research/signals/STIR-1/codex/round2.py``
and USTALPHA_DATA_DIR set to the STIR-1 extract. Only derived statistics and
settlement availability are written to round2.json. Calendar dates label settlements.
"""

import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256
from operator import itemgetter
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import study
from scipy.stats import norm

from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import stir1

type MarkSide = Literal["entry", "exit"]

DECLARATION_SHA256 = "2fcc478ae828f9c25235f4f33ac4e60abfb40cd3c35163057477585ad1b0547d"
C1_DAYS = 3
BASE_TICKS = 1.0
FLAT_REASONS = {"inherited_days_below_cut", "rrp_at_or_above_cut"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """A signed, same-month spread with calendar offsets and entry-only conditions."""

    id: str
    hypothesis: study.Hypothesis
    side: Literal["long", "short"]
    contract_months_ahead: int
    entry_lead: int
    exit_lag: int
    min_inherited_days: int = 1
    rrp_cut_usd_bn: float | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Session calendar, exact leg marks, and the lagged daily RRP balance in USD billion."""

    inputs: study.Inputs
    calendar: tuple[date, ...]
    lagged_rrp_usd_bn: pd.Series[float]


@dataclass(frozen=True, slots=True, kw_only=True)
class DatedMark:
    """A common settlement session and its spread and paired ticks in rate bp."""

    session: date
    mark: study.SpreadMark


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowRun:
    """Realized trades, missing or filtered opportunities, and C1 changes for one window."""

    trades: tuple[study.Trade, ...]
    exclusions: dict[str, int]
    substitutions: tuple[study.Json, ...]


def load_declaration(folder: Path) -> tuple[study.Json, list[Variant]]:
    """Read the pinned pre-score declaration and translate the ten strategy cells."""
    content = (folder / "round2_declared.json").read_bytes()
    if sha256(content).hexdigest() != DECLARATION_SHA256:
        msg = "The frozen Round 2 declaration has changed"
        raise ValueError(msg)
    declared: study.Json = json.loads(content)
    cost = declared["conventions"]["cost"]
    if (
        cost["base_ticks_per_leg"] != BASE_TICKS
        or cost["stress_ticks_per_leg"] != study.STRESS_TICKS
        or cost["dv01_usd_per_leg"] != study.DV01_USD_PER_LEG
        or cost["contracts_per_leg"] != study.CONTRACTS_PER_LEG
        or not math.isclose(
            cost["fee_usd_per_contract_per_leg"] * study.CONTRACTS_PER_LEG / study.DV01_USD_PER_LEG,
            study.FEE_BP_PER_LEG,
        )
    ):
        msg = "Declared costs disagree with the registered STIR-1 cost model"
        raise ValueError(msg)
    rules = [
        Variant(
            id=row["id"],
            hypothesis=row["hypothesis"],
            side=row["side"],
            contract_months_ahead=row["contract_months_ahead"],
            entry_lead=row["entry"]["business_days_before"],
            exit_lag=row["exit"]["business_days_after"],
            min_inherited_days=row["condition"].get("minimum_inherited_days", 1),
            rrp_cut_usd_bn=row["condition"].get("rrp_previous_business_day_lt_usd_bn"),
        )
        for row in declared["variants"]
    ]
    if not 1 <= len(rules) <= 10 or len({rule.id for rule in rules}) != len(rules):
        msg = "Round 2 requires at most ten distinct variant IDs"
        raise ValueError(msg)
    return declared, rules


def audit_instruments(expectations: study.Json) -> study.Json:
    """Verify the absence of spread definitions through validation using only extract metadata."""
    file = stir1.study_dir() / "instruments.parquet"
    definitions = pd.read_parquet(file, filters=[("first_seen_date", "<=", study.DATA_END)])
    outright = definitions["raw_symbol"].str.fullmatch(
        r"(?:SR1|ZQ)[FGHJKMNQUVXZ][0-9]{1,2}", na=False
    )
    roots = definitions.groupby("root").size()
    non_outrights = int((~outright).sum())
    if (
        roots.to_dict() != expectations["definition_rows_first_seen_through_2024_11_29"]
        or non_outrights != expectations["non_outright_definition_rows_in_scope"]
        or definitions["root"].isna().any()
        or expectations["sr1_zq_tick_history_established"]
    ):
        msg = "The definition inventory differs from the pre-score audit"
        raise ValueError(msg)
    return {
        **expectations,
        "first_seen_date_cutoff": study.DATA_END.isoformat(),
        "outright_min_price_increments_price_points": {
            str(root): sorted(map(float, group["min_price_increment"].unique()))
            for root, group in definitions.groupby("root")
        },
        "spread_order_cost_used": False,
    }


def schedule(
    rule: Variant,
    windows: Sequence[study.Window],
    calendar: Sequence[date],
    expiries: Mapping[date, date],
) -> list[study.Event]:
    """Schedule dated contracts using only business-day labels and the listed expiries."""
    months = [(window, month) for window in windows for month in study.months_in(window)]
    if rule.hypothesis == "h1":
        return [
            study.Event(
                hypothesis="h1",
                window=window.name,
                contract_month=month,
                entry_date=expiries[study.shift_month(month, -rule.contract_months_ahead)],
                exit_date=calendar[bisect_left(calendar, study.shift_month(month, 1))],
                anchor_date=expiries[month],
            )
            for window, month in months
        ]

    events: list[study.Event] = []
    for _, month in months:
        if rule.hypothesis == "h2":
            contract_month = study.shift_month(month, rule.contract_months_ahead)
            first = bisect_left(calendar, contract_month)
            anchor_index, exit_index = first - 1, first + rule.exit_lag
            inherited_days = (calendar[first] - contract_month).days
            if inherited_days < 1:
                continue
        else:
            if month.month not in study.TAX_MONTHS:
                continue
            contract_month = month
            anchor_index = bisect_left(calendar, month.replace(day=15))
            exit_index = anchor_index + rule.exit_lag
            inherited_days = 0
        if exit_index >= len(calendar) or (exit_date := calendar[exit_index]) > study.DATA_END:
            continue
        entry_date = calendar[anchor_index - rule.entry_lead]
        # The windows are contiguous, so the later (exit) session determines the split.
        assigned = next(
            window.name for window in windows if window.start <= exit_date <= window.end
        )
        events.append(
            study.Event(
                hypothesis=rule.hypothesis,
                window=assigned,
                contract_month=contract_month,
                entry_date=entry_date,
                exit_date=exit_date,
                inherited_days=inherited_days,
                anchor_date=calendar[anchor_index],
            )
        )
    return events


def dated_mark(
    market: Market,
    scheduled: date,
    month: date,
    side: MarkSide,
    *,
    days: int,
    cutoff: date,
) -> DatedMark | str:
    """Find the exact mark or a bounded C1 mark, with no future search at entry."""
    if not study.LAUNCH <= scheduled <= cutoff:
        return "outside_trading_sample"
    exact = study.spread_mark(market.inputs, scheduled, month)
    if isinstance(exact, study.SpreadMark):
        return DatedMark(session=scheduled, mark=exact)
    if not exact.startswith("missing_"):
        return exact
    if side == "entry":
        index = bisect_left(market.calendar, scheduled)
        candidates = reversed(market.calendar[max(0, index - days) : index])
    else:
        index = bisect_right(market.calendar, scheduled)
        candidates = iter(market.calendar[index : index + days])
    for day in candidates:
        if study.LAUNCH <= day <= cutoff:
            candidate = study.spread_mark(market.inputs, day, month)
            if isinstance(candidate, study.SpreadMark):
                return DatedMark(session=day, mark=candidate)
    return exact


def decide(rule: Variant, event: study.Event, market: Market, days: int) -> DatedMark | str:
    """Fix the entry mark and conditioner using data available by the scheduled entry session."""
    if rule.hypothesis == "h2" and event.inherited_days < rule.min_inherited_days:
        return "inherited_days_below_cut"
    mark = dated_mark(
        market, event.entry_date, event.contract_month, "entry", days=days, cutoff=event.entry_date
    )
    if isinstance(mark, str):
        return f"entry_{mark}"
    if rule.rrp_cut_usd_bn is not None:
        balance = market.lagged_rrp_usd_bn.get(pd.Timestamp(mark.session, tz="UTC"))
        if balance is None:
            # A listed last-trading session can fall outside the SOFR calendar.
            preceding = bisect_left(market.calendar, mark.session) - 1
            if preceding >= 0:
                preceding_session = pd.Timestamp(market.calendar[preceding], tz="UTC")
                balance = market.inputs.rrp_usd_bn.get(preceding_session)
        if balance is None or pd.isna(balance):
            return "missing_rrp_at_entry"
        if float(balance) >= rule.rrp_cut_usd_bn:
            return "rrp_at_or_above_cut"
    return mark


def complete(
    rule: Variant,
    event: study.Event,
    mark: DatedMark,
    market: Market,
    finals: Mapping[date, study.Final],
    *,
    days: int,
    cutoff: date,
) -> study.Trade | str:
    """Measure signed rate-bp P&L against the fixed entry and the realized exit."""
    direction = study.CONTRACTS_PER_LEG * (1 if rule.side == "long" else -1)
    entry = study.Entry(mark=mark.mark, sr1_contracts=direction, zq_contracts=-direction)
    actual = replace(event, entry_date=mark.session)
    if event.hypothesis == "h1":
        return study.settle_trade(actual, entry, market.inputs, finals)
    close = dated_mark(
        market, event.exit_date, event.contract_month, "exit", days=days, cutoff=cutoff
    )
    if isinstance(close, str):
        return f"exit_{close}"
    if close.session <= mark.session:
        msg = "The exit must follow its entry"
        raise ValueError(msg)
    return study.Trade(
        event=replace(actual, exit_date=close.session),
        entry=entry,
        exit_spread_bp=close.mark.spread_bp,
    )


def run_window(
    rule: Variant,
    events: Sequence[study.Event],
    market: Market,
    window: study.Window,
    finals: Mapping[date, study.Final],
    *,
    days: int = C1_DAYS,
) -> WindowRun:
    """Measure only the requested window and retain C1 substitutions without prices."""
    cutoff = min(study.DATA_END, window.end)
    first = bisect_left(market.calendar, window.start)
    earliest_deferred = market.calendar[max(0, first - days)]
    trades: list[study.Trade] = []
    exclusions: Counter[str] = Counter()
    substitutions: list[study.Json] = []
    for event in sorted(events, key=lambda event: (event.entry_date, event.contract_month)):
        scheduled_here = event.window == window.name
        deferred = event.hypothesis != "h1" and earliest_deferred <= event.exit_date < window.start
        if not (scheduled_here or deferred):
            continue
        marked = decide(rule, event, market, days)
        result = (
            marked
            if isinstance(marked, str)
            else complete(rule, event, marked, market, finals, days=days, cutoff=cutoff)
        )
        if isinstance(result, str):
            if scheduled_here:
                exclusions[result] += 1
            continue
        if deferred and result.event.exit_date < window.start:
            continue
        trades.append(replace(result, event=replace(result.event, window=window.name)))
        substitutions.extend(
            {
                "contract_month": f"{event.contract_month:%Y-%m}",
                "side": side,
                "scheduled_session": scheduled.isoformat(),
                "mark_session": actual.isoformat(),
            }
            for side, scheduled, actual in (
                ("entry", event.entry_date, result.event.entry_date),
                ("exit", event.exit_date, result.event.exit_date),
            )
            if scheduled != actual
        )
    return WindowRun(
        trades=tuple(
            sorted(trades, key=lambda trade: (trade.event.entry_date, trade.event.contract_month))
        ),
        exclusions=dict(sorted(exclusions.items())),
        substitutions=tuple(substitutions),
    )


def summarize(run: WindowRun, toolkit: study.Toolkit, window: study.Window) -> study.Json:
    """Report per-trade and per-opportunity net bp and the settlement coverage by window."""
    flats = sum(run.exclusions.get(reason, 0) for reason in FLAT_REASONS)
    eligible = len(run.trades) + flats
    result = study.headline(run.trades, toolkit, window)
    return {
        **result,
        "n_calendar_opportunities": len(run.trades) + sum(run.exclusions.values()),
        "n_evaluable_opportunities": eligible,
        "n_flat_opportunities": flats,
        "mean_net_bp_per_evaluable_opportunity": (
            math.fsum(study.net_values(run.trades)) / eligible if eligible else None
        ),
        "stress_mean_net_bp_per_evaluable_opportunity": (
            math.fsum(study.net_values(run.trades, study.STRESS_TICKS)) / eligible
            if eligible
            else None
        ),
        "exclusions": run.exclusions,
        "entry_substitutions": sum(row["side"] == "entry" for row in run.substitutions),
        "exit_substitutions": sum(row["side"] == "exit" for row in run.substitutions),
        "substitutions": run.substitutions,
    }


def prior_trial_sharpes(archive: study.Json) -> dict[str, float | None]:
    """Read only the archived round-1 strategy-cell Sharpe ratios for the joint penalty."""
    cells = [*archive["secondary"], *(row["all_trials_test"] for row in archive["exploratory"])]
    ratios: dict[str, float | None] = {row["id"]: row["per_trade_sharpe"] for row in cells}
    if len(ratios) != archive["n_variants_evaluated"] or len(ratios) != len(cells):
        msg = "Archived round-1 cells and trial count disagree"
        raise ValueError(msg)
    return ratios


def dsr_family(ratios: Mapping[str, float | None]) -> tuple[int, int, float]:
    """Return the number of trials, finite Sharpes and sample Sharpe dispersion."""
    finite = [sr for sr in ratios.values() if sr is not None and math.isfinite(sr)]
    if len(finite) < 2:
        msg = "Sharpe deflation needs at least two finite development trial Sharpes"
        raise ValueError(msg)
    return len(ratios), len(finite), float(np.std(finite, ddof=1))


def dsr_row(
    trades: Sequence[study.Trade],
    toolkit: study.Toolkit,
    family: tuple[int, int, float],
) -> study.Json:
    """Use the toolkit DSR on per-trade development returns and the declared trial family."""
    n_trials, n_finite, dispersion = family
    if len(trades) < 3:
        return {"n_trials": n_trials, "n_finite_trial_sharpes": n_finite, "probability": None}
    result = toolkit.dsr(study.net_values(trades), n_trials, dispersion)
    return {
        "n_trials": n_trials,
        "n_finite_trial_sharpes": n_finite,
        "trial_per_trade_sharpe_std": dispersion,
        "null_max_sharpe": result["sr0"],
        "probability": result["dsr"] if math.isfinite(result["dsr"]) else None,
    }


def gate(pick: str | None, rank: Mapping[str, study.Json], limits: study.Json) -> study.Json:
    """Apply the four pre-declared comparisons to the already-selected cell."""
    if pick is None:
        return {"status": "reject", "passed": False, "reason": "no_eligible_development_cell"}
    development = rank[pick]["development"]
    validation = rank[pick]["validation"]
    checks = {
        "development_mean_net": (
            development["mean_net_bp"],
            "development_mean_net_bp_strictly_above",
        ),
        "validation_mean_net": (validation["mean_net_bp"], "validation_mean_net_bp_strictly_above"),
        "development_stress_mean_net": (
            development["stress"]["mean_net_bp"],
            "development_stress_mean_net_bp_strictly_above",
        ),
    }
    flags = {
        name: value is not None and value > limits[threshold]
        for name, (value, threshold) in checks.items()
    }
    statistic = development["nw_t"]
    flags["development_nw_t"] = (
        statistic is not None and statistic >= limits["minimum_development_nw_t"]
    )
    passed = all(flags.values())
    return {"status": "pass" if passed else "reject", "passed": passed, "checks": flags}


def primary_c1(
    archive: study.Json,
    windows: Sequence[study.Window],
    market: Market,
    finals: Mapping[date, study.Final],
    expiries: Mapping[date, date],
    *,
    toolkit: study.Toolkit,
) -> study.Json:
    """Replay all primary rows with C1 and reconcile the original exact-date rows."""
    rules = (
        Variant(
            id="h1", hypothesis="h1", side="long", contract_months_ahead=1, entry_lead=0, exit_lag=0
        ),
        Variant(
            id="h2",
            hypothesis="h2",
            side="short",
            contract_months_ahead=1,
            entry_lead=5,
            exit_lag=1,
        ),
        Variant(
            id="h3",
            hypothesis="h3",
            side="short",
            contract_months_ahead=0,
            entry_lead=5,
            exit_lag=1,
        ),
    )
    rules_rows: study.Json = {}
    for rule in rules:
        planned = schedule(rule, windows, market.calendar, expiries)
        c1, drop = (
            {
                window.name: summarize(
                    run_window(rule, planned, market, window, finals, days=days), toolkit, window
                )
                for window in windows
            }
            for days in (C1_DAYS, 0)
        )
        for window in windows:
            old = archive[rule.id][window.name]
            repeated = drop[window.name]
            if any(
                not math.isclose(repeated[key], old[key], rel_tol=0, abs_tol=1e-10)
                for key in ("n_trades", "mean_gross_bp", "mean_net_bp", "nw_t")
            ):
                msg = (
                    f"Original {rule.id} {window.name} does not reconcile with the round-1 archive"
                )
                raise ValueError(msg)
        rules_rows[rule.id] = (
            {"c1": c1, "original_drop": drop} if rule.hypothesis == "h1" else {"c1": c1}
        )
    return rules_rows


def verify_entries(
    rules: Sequence[Variant],
    plans: Mapping[str, list[study.Event]],
    market: Market,
) -> int:
    """Recheck each attempted entry with all later prices, ticks and RRP values perturbed."""
    aligned = study.rrp_calendar(market.inputs, market.calendar)
    assert_causal(study.lag_rrp, aligned)
    by_date: dict[date, list[tuple[Variant, study.Event]]] = {}
    for rule in rules:
        for event in plans[rule.id]:
            by_date.setdefault(event.entry_date, []).append((rule, event))
    for cutoff, cases in sorted(by_date.items()):
        changed_inputs = replace(
            market.inputs,
            sr1=study.corrupt_tape(market.inputs.sr1, cutoff, 1.137),
            zq=study.corrupt_tape(market.inputs.zq, cutoff, 0.839),
            rrp_usd_bn=market.inputs.rrp_usd_bn.mask(
                market.inputs.rrp_usd_bn.index >= pd.Timestamp(cutoff, tz="UTC"),
                10_000.0 - market.inputs.rrp_usd_bn,
            ),
        )
        altered = replace(
            market,
            inputs=changed_inputs,
            lagged_rrp_usd_bn=study.lag_rrp(study.rrp_calendar(changed_inputs, market.calendar)),
        )
        if any(
            decide(rule, event, market, C1_DAYS) != decide(rule, event, altered, C1_DAYS)
            for rule, event in cases
        ):
            msg = f"Future data changed a decision at {cutoff}"
            raise AssertionError(msg)
    return sum(map(len, by_date.values()))


def synthetic_checks() -> None:
    """Check the C1 search direction and boundary, stale-mark RRP lag, and signed costs."""
    calendar = tuple(pd.date_range("2020-06-22", periods=11, freq="B", tz="UTC").date)
    month = date(2020, 7, 1)

    def tape(indices: Sequence[int], price: float) -> pd.DataFrame:
        return pd.DataFrame(
            {"settle_px": price, "tick": 0.0025, "is_final": False},
            index=pd.MultiIndex.from_tuples([(calendar[i], month) for i in indices]),
        )

    balances = pd.Series(
        [75.0, 80.0, 250.0, 95.0, 100.0, 300.0, 700.0, 0.0, 0.0, 0.0, 0.0],
        index=pd.to_datetime(calendar, utc=True),
    )
    inputs = study.Inputs(
        sr1=tape((0, 4, 5, 6, 9), 99.01),
        zq=tape((0, 4, 9), 99.00),
        rrp_usd_bn=balances,
        sofr_pct=balances,
        effr_pct=balances,
    )
    market = Market(inputs=inputs, calendar=calendar, lagged_rrp_usd_bn=balances.shift(1))
    rule = Variant(
        id="fixture",
        hypothesis="h2",
        side="short",
        contract_months_ahead=1,
        entry_lead=3,
        exit_lag=1,
        rrp_cut_usd_bn=100.0,
    )
    event = study.Event(
        hypothesis="h2",
        window="development",
        contract_month=month,
        entry_date=calendar[7],
        exit_date=calendar[8],
        inherited_days=1,
    )
    mark = decide(rule, event, market, C1_DAYS)
    assert isinstance(mark, DatedMark)
    assert mark.session == calendar[4]
    assert decide(rule, event, market, 2) == "entry_missing_SR1_and_ZQ_settlement"
    assert isinstance(decide(rule, replace(event, entry_date=calendar[4]), market, 0), DatedMark)
    assert (
        decide(replace(rule, rrp_cut_usd_bn=95.0), event, market, C1_DAYS) == "rrp_at_or_above_cut"
    )
    closed = complete(rule, event, mark, market, {}, days=C1_DAYS, cutoff=calendar[-1])
    assert isinstance(closed, study.Trade)
    assert closed.event.exit_date == calendar[9]
    assert math.isclose(closed.net_bp(), -0.62)
    assert math.isclose(closed.net_bp(study.STRESS_TICKS), -0.87)
    assert complete(rule, event, mark, market, {}, days=C1_DAYS, cutoff=calendar[8]) == (
        "exit_missing_SR1_and_ZQ_settlement"
    )
    assert isinstance(
        dated_mark(market, calendar[6], month, "exit", days=3, cutoff=calendar[-1]), DatedMark
    )
    assert (
        dated_mark(market, calendar[5], month, "exit", days=3, cutoff=calendar[-1])
        == "missing_ZQ_settlement"
    )
    dev = study.Window(name="development", start=calendar[0], end=calendar[8])
    val = study.Window(name="validation", start=calendar[9], end=calendar[-1])
    assert not run_window(rule, [event], market, dev, {}).trades
    deferred = run_window(rule, [event], market, val, {})
    assert [trade.event.window for trade in deferred.trades] == ["validation"]


def run(folder: Path) -> None:
    """Replay the declared family, then write aggregate results without settlement prices."""
    declared, rules = load_declaration(folder)
    instrument_audit = audit_instruments(declared["spread_order_evidence"])
    repository = folder.parents[3]
    toolkit = study.load_toolkit(repository)
    manifest = stir1.manifest()
    registered_windows = study.read_windows(repository, manifest)
    development, validation = registered_windows[:2]
    windows = (development, validation)
    synthetic_checks()
    study.synthetic_checks(registered_windows)
    inputs = study.load_inputs(manifest, validation.end)
    sofr, effr = study.by_effective_date(inputs.sofr_pct), study.by_effective_date(inputs.effr_pct)
    if max(sofr) != study.DATA_END or sofr.keys() - effr.keys():
        msg = "The common SOFR calendar or EFFR coverage is incomplete"
        raise ValueError(msg)
    calendar = (*sorted(sofr), *study.BOUNDARY_DAYS)
    market = Market(
        inputs=inputs,
        calendar=calendar,
        lagged_rrp_usd_bn=study.lag_rrp(study.rrp_calendar(inputs, calendar)),
    )
    expiries, sr1_expiries = study.expirations(inputs.zq), study.expirations(inputs.sr1)
    months = study.months_in(development) + study.months_in(validation)
    if any(expiries[month] != sr1_expiries[month] for month in months):
        msg = "SR1 and ZQ expirations disagree for an in-scope month"
        raise ValueError(msg)
    finals = {month: study.rebuild_month(month, calendar, sofr, effr) for month in months}
    final_check = study.audit_finals(inputs, finals)
    if final_check["status"] != "pass":
        msg = "More than two exchange leg finals differ from the rebuild by over 0.5 bp"
        raise ValueError(msg)

    plans = {rule.id: schedule(rule, windows, calendar, expiries) for rule in rules}
    dev_runs = {
        rule.id: run_window(rule, plans[rule.id], market, development, finals) for rule in rules
    }
    rows: dict[str, study.Json] = {
        name: {"development": summarize(sample, toolkit, development)}
        for name, sample in dev_runs.items()
    }
    minimum_trades = declared["selection"]["minimum_development_trades"]
    eligible = {
        name: score["nw_t"]
        for name, row in rows.items()
        if (score := row["development"])["n_trades"] >= minimum_trades
        and score["nw_t"] is not None
        and math.isfinite(score["nw_t"])
    }
    pick = max(eligible.items(), key=itemgetter(1))[0] if eligible else None

    archive: study.Json = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    round1_sharpes = prior_trial_sharpes(archive)
    observed = {name: row["development"]["per_trade_sharpe"] for name, row in rows.items()}
    if round1_sharpes.keys() & observed.keys():
        msg = "Round 2 repeats an archived round-1 strategy ID"
        raise ValueError(msg)
    this_round, both_rounds = dsr_family(observed), dsr_family(round1_sharpes | observed)
    raw_p = [
        float(norm.sf(t)) if (t := row["development"]["nw_t"]) is not None else None
        for row in rows.values()
    ]
    adjusted = toolkit.adjust_pvalues([p if p is not None else 1.0 for p in raw_p], "holm")
    for rule, p, holm in zip(rules, raw_p, adjusted, strict=True):
        row = rows[rule.id]
        val_run = run_window(rule, plans[rule.id], market, validation, finals)
        row.update(
            {
                "eligible_for_development_selection": rule.id in eligible,
                "validation_role": "selected" if rule.id == pick else "descriptive",
                "validation": summarize(val_run, toolkit, validation),
                "development_one_sided_p": p,
                "development_one_sided_holm_p_within_round2": holm,
                "development_dsr_within_round2": dsr_row(
                    dev_runs[rule.id].trades, toolkit, this_round
                ),
                "development_dsr_both_rounds": dsr_row(
                    dev_runs[rule.id].trades, toolkit, both_rounds
                ),
            }
        )
    c1 = primary_c1(archive, windows, market, finals, expiries, toolkit=toolkit)
    n_checked = verify_entries(rules, plans, market)
    output = {
        "study": "STIR-1",
        "researcher": "Codex",
        "round": 2,
        "declaration_sha256": DECLARATION_SHA256,
        "instrument_audit": instrument_audit,
        "fixing_audit": {
            key: final_check[key]
            for key in ("status", "checked_contracts_by_root", "max_abs_leg_difference_bp")
        },
        "n_trials_round2": len(rules),
        "n_trials_both_rounds": both_rounds[0],
        "round1_development_trial_sharpes": round1_sharpes,
        "primary_round1_c1": c1,
        "development_selection_order": sorted(eligible, key=lambda name: -eligible[name]),
        "selected_variant_id": pick,
        "gate": gate(pick, rows, declared["selection"]["gate"]),
        "causality_checks": {
            "synthetic": "pass",
            "lagged_rrp": "pass",
            "entries_perturbed": n_checked,
        },
        "variants": rows,
    }
    (folder / "round2.json").write_text(
        json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    run(Path(__file__).resolve().parent)
