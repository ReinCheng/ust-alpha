"""Run XA-1 Amendment 1 via ``uv run --locked python research/signals/XA-1/codex/round2.py``."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import replace
from itertools import product

import numpy as np
import pandas as pd
import study
from study import Evaluation, Json, Rule

from ustalpha.eval import desk_cost
from ustalpha.studies import xa1

RESULTS = study.OUT / "results.json"
LEADERS = ("6J", "GC", "6E")
TARGETS = ("ZF", "UB")
LOOKBACK_MIN = 15
FOMC_BLACKOUT_END_MINUTE = 14 * 60 + 55
# Compare both holds at z=3. At the round-one hold, also test the more selective z=4.
CANDIDATES = tuple(
    Rule((leader,), target, LOOKBACK_MIN, hold_min, threshold_z)
    for leader, target, (hold_min, threshold_z) in product(
        LEADERS, TARGETS, ((15, 3.0), (15, 4.0), (30, 3.0))
    )
)
DIAGNOSTICS = {"one_minute_delay": "delay_1min", "exact_minute_exit": "exact_exit"}
MAX_VARIANTS = 20
DEVELOPMENT_GATE_NW_T = 2.5
DESK_SHARPE_GOAL = 2.0
CANDIDATE_VERSION = "round2_candidate"
DIAGNOSTIC_VERSION = "round2_diagnostic"


def declare() -> Json:
    """Persist the complete selection grid and the conditional checks before scoring."""
    if len(CANDIDATES) + len(DIAGNOSTICS) > MAX_VARIANTS or len(set(CANDIDATES)) != len(CANDIDATES):
        raise ValueError("Round-two declaration exceeds the budget or contains duplicate rules")
    result = json.loads(RESULTS.read_text())
    for key in ("weights", "trial_ledger"):
        result["methodology"][key] = study.methodology()[key]
    result["round2_followup"] = {
        "status": "declared",
        "variants_declared": [rule.describe() for rule in CANDIDATES],
        "n_variants": len(CANDIDATES),
        "diagnostics_declared": DIAGNOSTICS,
        "decision_size_dv01_usd_per_order": study.ORDER_DV01_USD,
        "expected_outcome": (
            "Rejection is most likely because the registered gross gain per trade would need to "
            "roughly double to pay the desk round trip, per the round-one review."
        ),
        "selection_rule": (
            "Highest finite development desk-net daily Newey-West t. Ties use declaration order. "
            "Validation runs the frozen pick and its two execution diagnostics."
        ),
        "conventions": {
            "source": "0c0a70c:research/signals/OFI-1/review_r1.md, C1-C5",
            "fomc_blackout": (
                "13:59 through 14:55 New York on scheduled statement dates. Exclude these "
                "decision clocks from training and apply the blackout at delayed fill clocks."
            ),
            "entry": "Minute-end decision at t, opening print of the minute starting at t.",
            "gross_split": (
                "On each filled trade, mark at the open at t+1 or the completed close of "
                "the entry minute if that open is absent. Both parts use the entry DV01 proxy."
            ),
        },
        "execution_audit": (
            "The provisional run used the round-one FOMC mask. The final run applied the "
            "OFI-1 C1 convention to the same predeclared candidates."
        ),
        "gate": {
            "development_nw_t_at_least": DEVELOPMENT_GATE_NW_T,
            "validation_daily_net_bp_strictly_above": 0.0,
        },
        "spec": None,
    }
    study.write_json(RESULTS, result)
    return result


def read_round1_trials() -> list[Json]:
    """Recover round-one inference inputs on both fresh and already-archived ledgers."""
    with (study.OUT / "trials.csv").open(newline="") as file:
        rows: list[Json] = [
            row
            for row in csv.DictReader(file)
            if row["version"] not in (CANDIDATE_VERSION, DIAGNOSTIC_VERSION)
        ]
    if any(row["decision"] == "private_round1" for row in rows):
        archived = json.loads(study.PRIVATE_VIEW.read_text())["round1_mixed_size_trials"]
        by_id = {row["params"]: row for row in archived}
        rows = [by_id.get(row["params"], row) for row in rows]
    return rows


def metrics(row: Json) -> Json:
    """Report eligible-session and filled-trade statistics at desk and stress costs."""
    desk, stress, gross = (row[basis] for basis in ("desk", "stress", "gross"))
    return {
        "n_days": row["days"],
        "n_trades": row["trades"],
        "trades_per_day": row["trades_per_day"],
        "daily_net_bp": desk["mean_bp_per_day"],
        "nw_t": desk["nw_t"],
        "sharpe_annual": desk["annual_sharpe"],
        "usd_per_day": desk["mean_usd_per_day"],
        "stress_daily_net_bp": stress["mean_bp_per_day"],
        "stress_nw_t": stress["nw_t"],
        "stress_sharpe_annual": stress["annual_sharpe"],
        "stress_usd_per_day": stress["mean_usd_per_day"],
        "net_bp_per_trade": desk["mean_bp_per_trade"],
        "stress_net_bp_per_trade": stress["mean_bp_per_trade"],
        "gross_bp_per_trade": gross["mean_bp_per_trade"],
        "gross_daily_bp": gross["mean_bp_per_day"],
        "hit_rate_per_trade": desk["hit_rate_per_trade"],
        "stress_hit_rate_per_trade": stress["hit_rate_per_trade"],
        "n_trade_days": row["trade_days"],
        "exit_fallback_trades": row["exit_fallback_trades"],
    }


def rank_development(grid: dict[Rule, Json]) -> list[Rule]:
    """Rank the entire declared grid using only finite development desk-net daily t."""
    scores = {rule: grid[rule]["desk"]["nw_t"] for rule in CANDIDATES}
    ranked = sorted(
        (rule for rule in CANDIDATES if math.isfinite(scores[rule])),
        key=scores.__getitem__,
        reverse=True,
    )
    if not ranked:
        raise ValueError("No declared candidate has a finite development Newey-West t")
    return ranked


def check_execution_boundaries() -> None:
    """Verify entry, fallback exits and settlement cutoffs for both declared horizons."""
    first = int(study.CLOCKS[0])
    flags = np.zeros(1, dtype=bool)
    for hold_min in (15, 30):
        opens = np.full((1, study.SETTLE + 1), 100.0)
        closes = opens.copy()
        opens[0, first + 1] = 101.0
        opens[0, first + hold_min] = 102.0
        opens[0, first + hold_min + 1] = np.nan
        closes[0, first + hold_min] = 103.0
        closes[0, first + hold_min + 1] = 500.0
        panel = study.Panel(opens, closes, np.array([1 / 128]))
        market = study.Market(
            pd.DatetimeIndex(["2018-01-02"]), {"ZF": panel}, ~flags, flags, flags, flags
        )
        lab = study.Lab(market, {}, fomc_blackout_end_minute=FOMC_BLACKOUT_END_MINUTE)
        regular = lab.fills("ZF", hold_min)
        delayed = lab.fills("ZF", hold_min, delay_min=1)
        scale_bp = 10_000 / study.DURATION["ZF"]
        np.testing.assert_allclose(regular.long_bp[0, 0], (102.0 / 100.0 - 1) * scale_bp)
        np.testing.assert_allclose(delayed.long_bp[0, 0], (103.0 / 101.0 - 1) * scale_bp)
        assert not regular.used_exit_fallback[0, 0]
        assert delayed.used_exit_fallback[0, 0]
        assert study.CLOCKS[regular.in_session][-1] == study.SETTLE - hold_min
        assert study.CLOCKS[delayed.in_session][-1] == study.SETTLE - hold_min - 1
        blackout = np.arange(13 * 60 + 59, FOMC_BLACKOUT_END_MINUTE + 1)
        np.testing.assert_array_equal(study.WALL_CLOCKS[~lab.allowed[0]], blackout)
        np.testing.assert_array_equal(
            study.WALL_CLOCKS[~lab.delayed_entry_allowed[0]] + 1, blackout
        )


def gross_split(
    lab: study.Lab, winner: Rule, picked: Evaluation, masks: dict[str, study.BoolArray]
) -> Json:
    """Split the original tickets' gross yield bp at one minute on a common entry-price basis."""
    panel = lab.market.panels[winner.target]
    row, start = picked.row, study.CLOCKS[picked.clock]
    entry = panel.opens[row, start]
    mark = panel.opens[row, start + 1]
    fallback = ~np.isfinite(mark)
    mark = np.where(fallback, panel.closes[row, start], mark)
    signal = lab.score_group([winner])[(winner.score, winner.scale)]
    signed_bp = np.sign(signal.z[row, picked.clock]) * 10_000 / study.DURATION[winner.target]
    first_bp = (mark / entry - 1) * signed_bp
    late_bp = picked.pnl_bp[:, 0] - first_bp
    if not np.isfinite(first_bp).all():
        raise ValueError("Missing intermediate and fallback marks for a gross P&L split")
    output = {}
    for window, mask in masks.items():
        filled = mask[row]
        eligible = mask & picked.eligible
        parts = {}
        for name, values_bp in (("zero_to_one_minute", first_bp), ("one_to_exit", late_bp)):
            daily_bp = np.bincount(row, weights=values_bp, minlength=len(mask))[eligible]
            parts[name] = study.pnl_metrics(daily_bp, values_bp[filled])
        output[window] = {**parts, "one_minute_mark_fallback_trades": int(fallback[filled].sum())}
    return output


def number_or_nan(value: float | str | None) -> float:
    """Parse a prior CSV metric, preserving zero and marking missing observations."""
    return float(value) if value not in (None, "") else math.nan


def trial_adjustments(
    previous: list[Json], grid: dict[Rule, Json], winner: Rule, development: Evaluation
) -> tuple[list[Json], Json]:
    """Count all attempted rules and apply one-sided Holm and cumulative Sharpe deflation."""
    versions = {
        rule: CANDIDATE_VERSION if rule in CANDIDATES else DIAGNOSTIC_VERSION for rule in grid
    }
    new = study.strategy_ledger(grid, versions)
    selection_p = study.holm([grid[rule]["desk"]["p_one_sided_positive"] for rule in CANDIDATES])
    all_rows = [*previous, *new]
    if len({row["params"] for row in all_rows}) != len(all_rows):
        raise ValueError("Trial ledger contains duplicate rule or contrast IDs")
    study_p = study.holm([number_or_nan(row.get("raw_p")) for row in all_rows])
    new = [
        {**row, "study_wide_holm_p": p}
        for row, p in zip(new, study_p[len(previous) :], strict=True)
    ]
    sharpes = [
        number_or_nan(row.get("sharpe"))
        for row in all_rows
        if row["version"] not in ("conditioner", "paired_contrast")
    ]
    winner_record = next(row for row in new if row["params"] == winner.key)
    return [*previous, *new], {
        "winner_round2_candidate_holm_p": float(selection_p[CANDIDATES.index(winner)]),
        "winner_study_wide_holm_p": float(winner_record["study_wide_holm_p"]),
        "study_wide_hypotheses": len(all_rows),
        "winner_study_wide_deflated_sharpe": study.deflated_sharpe(
            development.daily(1)[development.eligible], sharpes
        ),
    }


def conclusion(followup: Json) -> str:
    """State the observed economics, the holdout decision, and the desk recommendation."""
    dev, val = (followup[name] for name in ("development", "validation"))
    best_sharpe = followup["best_development_desk_sharpe_annual"]
    gate = "passes" if followup["passes_gate"] else "fails"
    recommendation = (
        "Advance the frozen rule to the owner for the one-time holdout."
        if followup["passes_gate"]
        else "Reject XA-1 for the desk at the decision size."
    )
    return (
        f"The development-selected rule earned {dev['daily_net_bp']:+.4f} bp/day at desk cost "
        f"(NW t {dev['nw_t']:+.2f}, annual Sharpe {dev['sharpe_annual']:+.2f}) and "
        f"{val['daily_net_bp']:+.4f} bp/day in validation (NW t {val['nw_t']:+.2f}, annual "
        f"Sharpe {val['sharpe_annual']:+.2f}). The highest development desk Sharpe among the "
        f"{len(CANDIDATES)} declared candidates was {best_sharpe:+.2f}, against a desk goal of "
        f"{DESK_SHARPE_GOAL:g} to 3. The rule {gate} the holdout gate. {recommendation}"
    )


def run(result: Json, previous: list[Json]) -> None:
    """Score development, freeze the winner, then evaluate its validation and execution checks."""
    followup = result["round2_followup"]
    market, windows, _ = study.load_market()
    cost_bp = study.fixed_costs(desk_cost.load(xa1.study_dir() / "desk_cost.toml"), TARGETS)
    masks = study.window_masks(market.days, windows)
    dev_mask = masks["development"]
    lab_dev = study.Lab(
        market.take(slice(0, int(dev_mask.sum()))),
        cost_bp,
        fomc_blackout_end_minute=FOMC_BLACKOUT_END_MINUTE,
    )
    early = dict(lab_dev.run(CANDIDATES))
    grid = {rule: study.summary(early[rule]) for rule in CANDIDATES}
    winner, *others = rank_development(grid)
    ranks = {rule: index for index, rule in enumerate((winner, *others), start=1)}
    followup.update(
        status="development_locked",
        spec=winner.describe(),
        development=metrics(grid[winner]),
        development_trials=[
            {"id": rule.key, "development_rank": ranks.get(rule), **metrics(grid[rule])}
            for rule in CANDIDATES
        ],
        best_development_desk_sharpe_annual=max(
            row["desk"]["annual_sharpe"]
            for row in grid.values()
            if math.isfinite(row["desk"]["annual_sharpe"])
        ),
    )
    study.write_json(RESULTS, result)
    print(f"Round-two development selection locked: {winner.key}", flush=True)

    checks = {name: replace(winner, execution=execution) for name, execution in DIAGNOSTICS.items()}
    early_checks = dict(lab_dev.run(tuple(checks.values())))
    grid.update({rule: study.summary(value) for rule, value in early_checks.items()})
    lab_full = study.Lab(market, cost_bp, fomc_blackout_end_minute=FOMC_BLACKOUT_END_MINUTE)
    full = dict(lab_full.run([winner, *checks.values()]))
    study.prefix_check({winner: early[winner], **early_checks}, full, dev_mask)
    picked = full[winner]
    windows_summary = study.window_summaries(picked, masks, detail=True)
    ledger, inference = trial_adjustments(previous, grid, winner, early[winner])
    followup.update(
        status="complete",
        development=metrics(windows_summary["development"]),
        validation=metrics(windows_summary["validation"]),
        concentration={
            window: {basis: row[basis]["concentration"] for basis in ("desk", "stress")}
            for window, row in windows_summary.items()
        },
        daily_net_bp_ci95={
            window: {basis: row[basis]["ci95_mean_bp_per_day"] for basis in ("desk", "stress")}
            for window, row in windows_summary.items()
        },
        by_year={
            window: {year: metrics(row) for year, row in years.items()}
            for window, years in study.by_year(picked, masks).items()
        },
        diagnostics={
            name: {
                window: metrics(row)
                for window, row in study.window_summaries(full[rule], masks).items()
            }
            for name, rule in checks.items()
        },
        gross_split=gross_split(lab_full, winner, picked, masks),
        multiple_testing=inference,
        holdout_trade_bars=0,
        self_checks={
            "assert_causal_single_leader_15_minute_score": "passed",
            "synthetic_boundaries_for_both_holds_and_delay": "passed",
            "development_fills_identical_after_appending_validation": "passed",
        },
    )
    followup["passes_gate"] = (
        followup["development"]["nw_t"] >= DEVELOPMENT_GATE_NW_T
        and followup["validation"]["daily_net_bp"] > 0.0
    )
    followup["conclusion"] = conclusion(followup)
    study.write_trial_ledger(ledger)
    study.write_json(RESULTS, result)
    print(followup["conclusion"], flush=True)


def main() -> None:
    """Declare, check causality and boundaries, and run the offline follow-up."""
    result = declare()
    previous = read_round1_trials()
    study.fixture_checks()
    study.library_causality_check(lookback_min=LOOKBACK_MIN, n_leaders=1)
    check_execution_boundaries()
    run(result, previous)


if __name__ == "__main__":
    main()
