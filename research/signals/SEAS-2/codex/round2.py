"""Run Amendment 1 on the holdout-stripped SEAS-2 extract.

Record the immutable design before opening any price files:
    uv run --locked python research/signals/SEAS-2/codex/round2.py --declare
    uv run --locked python research/signals/SEAS-2/codex/round2.py
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import numpy as np
import pandas as pd
from study import (
    AT_15,
    DURATION,
    DV01_USD,
    END_MIN,
    NY,
    OUT,
    POINT_USD,
    SEED,
    STRESS_FEE_USD,
    STRIDE,
    Array,
    BoolArray,
    Grid,
    IntArray,
    Json,
    Marks,
    Outcome,
    Tape,
    Terms,
    by_year,
    clean_json,
    definition_map,
    label,
    load_tape,
    long_bp,
    matching_roles,
    move_gate,
    previous_role,
    read_calendar,
    require,
    roll_choices,
    score,
    settle,
    trial_fields,
)

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import seas2

RESULTS = OUT / "results.json"
TRIALS = OUT / "trials.csv"
KEY = "round2_followup"
DEV_T_GATE = 2.5
SHARPE_TARGET = 2.0


@dataclass(frozen=True, slots=True)
class ReopenSpec:
    """Fixed long position in one contract during the New York reopen hour."""

    root: str
    entry_min: int
    hold_min: int
    condition: str = "all"

    @property
    def exit_min(self) -> int:
        """Return the exit minute relative to the 18:00 ET reopen."""
        return self.entry_min + self.hold_min

    def describe(self) -> Json:
        """Return the executable clocks and participation rule for the trial ledger."""
        entry, exit_ = label(self.entry_min), label(self.exit_min)
        return {
            "id": f"reopen/{self.root}/{entry}-{exit_}/{self.condition}",
            "root": self.root,
            "side": "long",
            "entry_et": entry,
            "exit_et": exit_,
            "hold_min": self.hold_min,
            "condition": self.condition,
        }


VARIANTS = (
    ReopenSpec("ZN", 0, 60),
    ReopenSpec("ZN", 0, 30),
    ReopenSpec("ZN", 0, 45),
    ReopenSpec("ZN", 5, 30),
    ReopenSpec("ZN", 5, 45),
    ReopenSpec("ZF", 0, 60),
    ReopenSpec("UB", 0, 60),
    ReopenSpec("ZN", 0, 60, "prior_down"),
    ReopenSpec("ZN", 0, 60, "prior_up"),
    ReopenSpec("ZN", 0, 60, "prior_large"),
)
MARK_MINUTES = np.array(
    sorted({m for s in VARIANTS for m in (s.entry_min, s.entry_min + 1, s.exit_min)})
)
MARK_COLUMN = {minute: i for i, minute in enumerate(MARK_MINUTES)}
CONDITIONS = tuple(dict.fromkeys(s.condition for s in VARIANTS if s.condition != "all"))


def declaration() -> Json:
    """Lock the candidates, timing conventions and gate before any scoring."""
    variants = [spec.describe() for spec in VARIANTS]
    require(
        0 < len(variants) <= 10 and len({v["id"] for v in variants}) == len(variants),
        "Amendment 1 permits at most 10 distinct variants",
    )
    require(
        all(
            s.root in {"ZN", "ZF", "UB"}
            and s.entry_min in {0, 5}
            and s.hold_min in {30, 45, 60}
            and s.exit_min <= 60
            and s.condition in {"all", "prior_up", "prior_down", "prior_large"}
            for s in VARIANTS
        ),
        "A variant falls outside Amendment 1",
    )
    return {
        "variants_declared": variants,
        "n_variants": len(variants),
        "expected_outcome": "reject",
        "dv01_usd_per_order": DV01_USD,
        "selection_rule": "Highest finite development daily desk-net NW t, ties in declared order.",
        "gate": {"development_nw_t_min": DEV_T_GATE, "validation_daily_net_bp_gt": 0},
        "methods": {
            "daily_population": "Registered full ZN sessions for every root, with zeros on flats "
            "and days without a fill.",
            "clock_marks": "Open at each target minute or last completed close within the same "
            "session and dated contract. An unavailable mark prevents a fill.",
            "condition_input": "Same dated contract on the preceding weekday ZN session label "
            "including partial sessions. Require the 15:00 open and the 16:59 close. Missing "
            "endpoints, earlier dates before the extract, or unmatched contracts yield a flat.",
            "prior_down": "Prior price move strictly negative.",
            "prior_up": "Prior price move strictly positive.",
            "prior_large": "Absolute prior move at least its two-thirds quantile over the "
            "preceding 60 full ZN sessions, requiring at least 20 known moves.",
            "entry_delay": "Keep the original decision and exit and move entry one minute later.",
        },
    }


def replace_text(path: Path, content: str) -> None:
    """Replace a complete artifact without exposing a partial write."""
    with tempfile.TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)


def write_results(results: Json) -> None:
    """Preserve Round 1 and write strict JSON for the follow-up."""
    replace_text(RESULTS, json.dumps(clean_json(results), indent=2, allow_nan=False) + "\n")


def predecessor_days(days: pd.DatetimeIndex, sample: IntArray) -> IntArray:
    """Map each scored day to the preceding weekday label, even for a partial session."""
    weekday = np.flatnonzero(days.day_of_week < 5)
    indices = np.searchsorted(weekday, sample, side="left") - 1
    return np.where(indices >= 0, weekday[np.maximum(indices, 0)], -1)


def prior_move_bp(tape: Tape, preceding_role: IntArray, root: str) -> Array:
    """Measure the prior 15:00 open to 16:59 close in long-side yield bp."""
    start = tape.mark(preceding_role, np.array([AT_15]), prefer_open=True)
    end = tape.mark(preceding_role, np.array([END_MIN]), prefer_open=False)
    observed = start.exact[:, 0] & end.exact[:, 0]
    return np.where(observed, long_bp(end.price[:, 0], start.price[:, 0], root), np.nan)


def participation(condition: str, prior_bp: Array) -> BoolArray:
    """Use only the completed previous-session move and earlier history."""
    if condition == "all":
        return np.ones(len(prior_bp), dtype=bool)
    return move_gate(condition, prior_bp)


def check_feature_causality(
    tape: Tape,
    sample: IntArray,
    today: IntArray,
    prior: IntArray,
    *,
    days: pd.DatetimeIndex,
    root: str,
) -> Json:
    """Test the actual raw-bar join and the gate transforms on UTC decision timestamps."""
    values = prior_move_bp(tape, prior, root)
    times = (days - pd.Timedelta(hours=6)).tz_localize(NY).tz_convert("UTC")
    inputs = pd.DataFrame({"prior_bp": values}, index=times)

    def gates(frame: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame(
            {g: participation(g, frame["prior_bp"].to_numpy()) for g in CONDITIONS},
            index=frame.index,
        )

    assert_causal(gates, inputs, seed=SEED)
    reopen = tape.mark(today, np.array([0]), prefer_open=True).price[:, 0]
    observed = np.flatnonzero(np.isfinite(values) & np.isfinite(reopen))
    require(len(observed) >= 3, f"{root}: insufficient observed opens for raw-bar perturbation")
    counts = []
    for i in observed[np.linspace(0, len(observed) - 1, 3, dtype=int)]:
        changed, count = tape.corrupt(int(sample[i]), 0)
        one = np.array([i])
        np.testing.assert_array_equal(prior_move_bp(changed, prior[one], root), values[one])
        changed_fill = changed.mark(today[one], np.array([0]), prefer_open=True).price[0, 0]
        require(count > 0 and changed_fill != reopen[i], "Perturbation must reach the reopen fill")
        counts.append(count)
    return {"assert_causal": True, "reopen_cutoffs": len(counts), "bar_perturbations": sum(counts)}


def boundary_fixture() -> None:
    """Exercise the 15:00 open, strict 17:00 boundary, missing marks and a role switch."""
    keys = np.array([AT_15 - 1, AT_15, END_MIN - 1, END_MIN, STRIDE + AT_15, 2 * STRIDE + AT_15])
    tape = Tape(
        keys,
        np.array([77.0, 100.0, 96.0, 500.0, 120.0, 250.0]),
        np.array([78.0, 99.0, 98.0, 600.0, 119.0, 252.0]),
        np.array([4, 1, 1]),
        0,
    )
    actual = prior_move_bp(tape, np.array([0, 1, -1]), "ZN")
    expected = long_bp(np.array([98.0, np.nan, np.nan]), np.array([100.0, 1.0, 1.0]), "ZN")
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(participation("prior_down", actual), [True, False, False])
    days = pd.DatetimeIndex(["2018-12-28", "2018-12-29", "2018-12-31", "2019-01-02"])
    preceding = predecessor_days(days, np.array([0, 2, 3]))
    np.testing.assert_array_equal(preceding, [-1, 0, 2])
    roles = np.array([[[1, "ZNH9"], [2, "ZNM9"]], [[2, "ZNM9"], [3, "ZNU9"]]], dtype=object)
    np.testing.assert_array_equal(previous_role(np.array([2, 3]), np.array([0, 0]), roles), [1, -1])


@dataclass(frozen=True, slots=True)
class ReopenMarket:
    """Observed marks and causal history for one root through the stage cutoff."""

    days: pd.DatetimeIndex
    rows: BoolArray
    marks: Marks
    prior_bp: Array
    ticks: Array
    desk_roundtrip_bp: float


def read_through(path: Path, last: pd.Timestamp) -> pd.DataFrame:
    """Request only rows through the permitted CME session from the extract."""
    frame = pd.read_parquet(path, filters=[("session_date", "<=", last.date())])
    require(bool(pd.to_datetime(frame["session_date"]).le(last).all()), "Unexpected future rows")
    return frame


def load_window(
    window: list[str], roots: tuple[str, ...], terms: Terms, costs_bp: dict[str, float]
) -> tuple[dict[str, ReopenMarket], Json]:
    """Load root histories through this window and retain only the registered scoring dates."""
    first, last = map(pd.Timestamp, window)
    base = seas2.study_dir()
    calendar = read_calendar(read_through(base / "sessions.parquet", last))
    sample = np.flatnonzero(calendar.full)
    days = calendar.days[sample]
    rows = days >= first
    require(bool(rows.any()), "No full ZN sessions in the scoring window")
    previous = predecessor_days(calendar.days, sample)
    rolls = read_through(base / "rolls.parquet", last)
    rolls = rolls.set_index(["root", "session_date"]).sort_index()
    require(rolls.index.is_unique, "Duplicate roll dates")
    markets, checks = {}, {}
    for root in roots:
        roll = cast(pd.DataFrame, rolls.xs(root, level="root"))
        choices, ticks, _ = roll_choices(root, roll, calendar.days, terms)
        bars = read_through(base / "bars_1m" / f"root={root}" / "part.parquet", last)
        tape = load_tape(root, calendar, roll, last, bars=bars)
        del bars
        today = choices[sample]
        prior = previous_role(today, previous, matching_roles(roll, calendar.days))
        if any(s.root == root and s.condition != "all" for s in VARIANTS):
            checks[root] = check_feature_causality(tape, sample, today, prior, days=days, root=root)
        markets[root] = ReopenMarket(
            days,
            rows,
            tape.mark(today, MARK_MINUTES, prefer_open=True),
            prior_move_bp(tape, prior, root),
            ticks[sample],
            costs_bp[root],
        )
    return markets, checks


def evaluate(
    market: ReopenMarket, spec: ReopenSpec, *, delay_min: int = 0, exact_only: bool = False
) -> Outcome:
    """Score the declared position with optional entry delay and a fixed exit, in yield bp."""
    rows = market.rows
    start = MARK_COLUMN[spec.entry_min + delay_min]
    end = MARK_COLUMN[spec.exit_min]
    entry = market.marks.price[rows, start]
    exit_ = market.marks.price[rows, end]
    gross_bp = long_bp(exit_, entry, spec.root)
    points = market.ticks[rows] + STRESS_FEE_USD / POINT_USD[spec.root]
    stress_bp = (10_000 / DURATION[spec.root]) * points / entry
    exact = market.marks.exact[rows, start] & market.marks.exact[rows, end]
    grid = Grid(
        gross_bp[:, None],
        stress_bp[:, None],
        market.desk_roundtrip_bp,
        exact[:, None],
        np.ones(len(entry), dtype=bool),
    )
    directions = participation(spec.condition, market.prior_bp)[rows].astype(float)
    return settle(market.days[rows], grid, directions[:, None], exact_only=exact_only)


def delay_fixture() -> None:
    """Verify the delayed fill uses its minute open and the original exit."""
    tape = Tape(
        np.array([0, 1, 59, 60, STRIDE + 60]),
        np.array([100.0, 102.0, 104.0, 106.0, 190.0]),
        np.array([101.0, 103.0, 105.0, 107.0, 192.0]),
        np.array([4, 1]),
        0,
    )
    market = ReopenMarket(
        pd.DatetimeIndex(["2018-12-31"]),
        np.array([True]),
        tape.mark(np.array([0]), MARK_MINUTES, prefer_open=True),
        np.array([np.nan]),
        np.array([1.0]),
        0.0,
    )
    spec = ReopenSpec("ZN", 0, 60)
    for delay, entry in ((0, 100.0), (1, 102.0)):
        outcome = evaluate(market, spec, delay_min=delay, exact_only=True)
        np.testing.assert_array_equal(outcome.trade, [[True]])
        np.testing.assert_array_equal(
            outcome.gross_bp[:, 0], long_bp(np.array([106.0]), np.array([entry]), "ZN")
        )


def metrics(row: Json) -> Json:
    """Expose net economics in the requested schema at the fixed order size."""
    desk, stress = row["desk"], row["stress"]
    return {
        "n_days": row["eligible_days"],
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
        "gross_daily_bp": row["gross"]["mean_bp_per_day"],
        "net_bp_per_trade": desk["mean_bp_per_trade"],
        "stress_net_bp_per_trade": stress["mean_bp_per_trade"],
        "n_unfilled_signals": row["unfilled_signals"],
        "desk_ci95_daily_net_bp": desk.get("ci95_mean_bp_per_day"),
        "stress_ci95_daily_net_bp": stress.get("ci95_mean_bp_per_day"),
    }


def selected_details(market: ReopenMarket, spec: ReopenSpec, outcome: Outcome) -> Json:
    """Score the frozen pick's yearly, concentration and execution diagnostics."""
    row = score(outcome, detail=True)
    delayed = evaluate(market, spec, delay_min=1)
    both = outcome.trade[:, 0] & delayed.trade[:, 0]
    return {
        "metrics": metrics(row),
        "concentration": {cost: row[cost]["concentration"] for cost in ("desk", "stress")},
        "by_year": {year: metrics(values) for year, values in by_year(outcome).items()},
        "delay": metrics(score(delayed)),
        "common_fills": {
            "base": metrics(score(outcome.subset(both))),
            "delayed": metrics(score(delayed.subset(both))),
        },
        "exact_minutes_only": metrics(score(evaluate(market, spec, exact_only=True))),
        "n_prior_moves_missing": int((~np.isfinite(market.prior_bp[market.rows])).sum()),
    }


def write_trials(development: list[Json], pick: ReopenSpec, validation: Json) -> None:
    """Record all 10 development trials and the frozen validation pick in the local ledger."""
    with TRIALS.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames
        if fieldnames is None:
            raise ValueError("The Round 1 trial ledger is missing its header")
        original = [row for row in reader if row["group"] != "round2"]
    ledger = io.StringIO()
    writer = csv.DictWriter(ledger, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    writer.writerows(original)
    evaluations = [(s, "development", row) for s, row in zip(VARIANTS, development, strict=True)]
    evaluations.append((pick, "validation", validation))
    for spec, window, row in evaluations:
        writer.writerow(
            {
                "id": spec.describe()["id"],
                "group": "round2",
                "window": window,
                "selected_buckets": 1,
                **trial_fields(row),
            }
        )
    replace_text(TRIALS, ledger.getvalue())


def recommendation(development: Json, validation: Json, delayed: Json, passes: bool) -> str:
    """Describe what the fixed-size amendment shows and whether to advance the pick."""
    verdict = (
        "The pick passes Amendment 1. Advance the frozen rule to Claude's holdout evaluation."
        if passes
        else "The pick fails Amendment 1. Close SEAS-2 as rejected and preserve the holdout."
    )
    sharpes = [development["sharpe_annual"], validation["sharpe_annual"]]
    target = (
        "The desk-net Sharpe falls short of the desk's target of 2 to 3."
        if not all(sharpe >= SHARPE_TARGET for sharpe in sharpes)
        else "The desk-net Sharpe reaches the lower end of the desk's target in both windows."
    )
    return (
        f"The best of {len(VARIANTS)} declared reopen variants by development desk-net NW t "
        f"earned {development['usd_per_day']:+,.0f} USD/day in development "
        f"(t {development['nw_t']:+.2f}, annual Sharpe {sharpes[0]:+.2f}) and "
        f"{validation['usd_per_day']:+,.0f} USD/day in validation "
        f"(t {validation['nw_t']:+.2f}, Sharpe {sharpes[1]:+.2f}). "
        f"One-tick stress averaged {development['stress_usd_per_day']:+,.0f} and "
        f"{validation['stress_usd_per_day']:+,.0f} USD/day, respectively. "
        f"A one-minute-later entry gives validation desk Sharpe {delayed['sharpe_annual']:+.2f}. "
        f"{target} {verdict}"
    )


def study_inputs() -> tuple[Json, Terms, dict[str, float]]:
    """Validate the extract and price two orders per trade at the decision DV01 only."""
    require(
        bool(os.environ.get("USTALPHA_DATA_DIR")), "Set USTALPHA_DATA_DIR to the SEAS-2 extract"
    )
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["seas2"]
    extract = seas2.manifest()
    require(
        extract["study"] == "SEAS-2"
        and extract["span"] == [windows["development"][0], windows["holdout"][0]]
        and extract["windows"] == windows,
        "Expected the holdout-stripped SEAS-2 extract",
    )
    terms = definition_map(pd.read_parquet(seas2.study_dir() / "instruments.parquet"))
    models = desk_cost.load(seas2.study_dir() / "desk_cost.toml")
    dv01_k = DV01_USD / 1_000
    costs_bp = {}
    for root in sorted({s.root for s in VARIANTS}):
        model = models[root]
        require(model.dv01_min_k <= dv01_k <= model.dv01_max_k, f"{root}: unsupported order size")
        costs_bp[root] = model.round_trip_bp(dv01_k)
    return windows, terms, costs_bp


def run(results: Json, declared: Json) -> None:
    """Rank development trials, freeze the winner, then open validation for that root."""
    boundary_fixture()
    delay_fixture()
    windows, terms, costs_bp = study_inputs()
    development, dev_checks = load_window(windows["development"], tuple(costs_bp), terms, costs_bp)
    outcomes = [evaluate(development[s.root], s) for s in VARIANTS]
    dev_scores = [score(outcome) for outcome in outcomes]
    finite = [i for i, row in enumerate(dev_scores) if math.isfinite(row["desk"]["nw_t"])]
    require(bool(finite), "No declared variant has a finite development desk-net NW t")
    winner = max(finite, key=lambda i: dev_scores[i]["desk"]["nw_t"])
    pick = VARIANTS[winner]
    dev = selected_details(development[pick.root], pick, outcomes[winner])

    validation, val_checks = load_window(windows["validation"], (pick.root,), terms, costs_bp)
    val_outcome = evaluate(validation[pick.root], pick)
    val = selected_details(validation[pick.root], pick, val_outcome)
    phases = {"development": dev, "validation": val}
    passes = dev["metrics"]["nw_t"] >= DEV_T_GATE and val["metrics"]["daily_net_bp"] > 0
    results[KEY] = {
        "spec": pick.describe(),
        **declared,
        **{stage: data["metrics"] for stage, data in phases.items()},
        "concentration": {stage: data["concentration"] for stage, data in phases.items()},
        "passes_gate": passes,
        "conclusion": recommendation(dev["metrics"], val["metrics"], val["delay"], passes),
        "development_trials": [
            {"id": s.describe()["id"], **metrics(row)}
            for s, row in zip(VARIANTS, dev_scores, strict=True)
        ],
        "by_year": {stage: data["by_year"] for stage, data in phases.items()},
        "one_minute_later_entry": {
            "entry_et": label(pick.entry_min + 1),
            "exit_et": label(pick.exit_min),
            **{stage: data["delay"] for stage, data in phases.items()},
            "common_fills": {stage: data["common_fills"] for stage, data in phases.items()},
        },
        "exact_minutes_only": {stage: data["exact_minutes_only"] for stage, data in phases.items()},
        "n_prior_moves_missing": {
            stage: data["n_prior_moves_missing"] for stage, data in phases.items()
        },
        "causality": {
            "boundary_fixture": True,
            "delay_fixture": True,
            "development": dev_checks,
            "validation": val_checks,
        },
        "holdout_bars_read": 0,
    }
    write_trials(dev_scores, pick, score(val_outcome))
    write_results(results)


def main() -> None:
    """Declare on disk before any study input is opened, or reproduce the locked run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--declare", action="store_true", help="record candidates without scoring")
    args = parser.parse_args()
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    declared = declaration()
    existing = results.get(KEY)
    if existing is None and args.declare:
        results[KEY] = {"spec": None, **declared}
        write_results(results)
        return
    require(
        existing is not None and all(existing.get(k) == v for k, v in declared.items()),
        "Run --declare before scoring. The saved Round 2 declaration must match the code.",
    )
    if not args.declare:
        run(results, declared)


if __name__ == "__main__":
    main()
