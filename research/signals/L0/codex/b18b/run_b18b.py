"""Run the fail-closed development screens for cash batches 18b and 18c."""

import hashlib
import json
import subprocess
from dataclasses import dataclass, field, replace
from math import isfinite
from pathlib import Path
from typing import Any, Final

import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.cashrv import (
    audit,
    cards,
    controls,
    curve,
    diagnostics,
    financing,
    marks,
    pnl,
    windows,
)
from ustalpha.config import REPO_ROOT
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
REPORT: Final = OUT / "REPORT.md"
START_RESULTS: Final = "\n## Run results\n"
RUN_ID: Final = "codex-r1-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"


@dataclass(frozen=True, slots=True, kw_only=True)
class Output:
    """Aggregate results and trial rows for the frozen development run."""

    code: str
    results: dict[str, Any] = field(default_factory=dict)
    trials: list[dict[str, str | int | float]] = field(default_factory=list)

    def record(
        self,
        candidate: str,
        metric: str,
        value: int | float,
        n_obs: int,
        *,
        unit: str = "count",
        passed: bool = True,
        note: str = "",
    ) -> None:
        """Append one finite result with a canonical trial identifier."""
        if isfinite(value):
            self.trials.append(
                {
                    "candidate_id": candidate,
                    "run_id": RUN_ID,
                    "sample": SAMPLE,
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "n_obs": n_obs,
                    "cost_id": COST_ID,
                    "code": self.code,
                    "status": "ok" if passed else "failed",
                    "note": note,
                }
            )

    def save(self) -> None:
        """Write aggregate JSON and reloadable non-null trial records."""
        summary = {"run_id": RUN_ID, "cost_id": COST_ID, "sample": SAMPLE, "code": self.code}
        (OUT / "results.json").write_text(
            json.dumps(summary | self.results, indent=2, allow_nan=False) + "\n"
        )
        (OUT / "trials.jsonl").write_text(
            "".join(json.dumps(row, allow_nan=False) + "\n" for row in self.trials)
        )


def append_report(markdown: str) -> None:
    """Append a generated section while preserving the pre-return rulings."""
    with REPORT.open("a", encoding="utf-8") as handle:
        handle.write("\n" + markdown.rstrip() + "\n")


def _start() -> Output:
    prefix = REPORT.read_text().split(START_RESULTS, maxsplit=1)[0]
    if "## Rulings frozen before returns" not in prefix:
        msg = "Record the rulings before running"
        raise ValueError(msg)
    REPORT.write_text(prefix + START_RESULTS)
    sources = [
        *sorted(Path(curve.__file__).parent.glob("*.py")),
        *sorted((REPO_ROOT / "tests/cashrv").glob("test_*.py")),
        Path(__file__),
    ]
    code = hashlib.sha256(b"".join(path.read_bytes() for path in sources)).hexdigest()
    return Output(code=code)


def _clock_table(timing: list[audit.Aggregate]) -> str:
    rows = [
        "| Selection | Bucket | Year | BUY best | SELL best | EOD best | EOD pairs | EOD R² |",
        "| --- | --- | ---: | --- | --- | --- | ---: | ---: |",
    ]
    for buy, sell, eod in zip(timing[::3], timing[1::3], timing[2::3], strict=True):
        rows.append(
            f"| {eod['selection']} | {eod['root']} | {eod['year']} | {buy['clock']} | "
            f"{sell['clock']} | {eod['clock']} | {eod['n_days']} | {eod.get('r2', 0):.4f} |"
        )
    return "\n".join(rows)


def _quality_table(quality: list[audit.Aggregate]) -> str:
    lines = [
        "| Bucket | Year | Eligible before filter | Paired morning marks | ≥2 bp pairs | "
        "Stale | BUY spikes | EOD spikes | Gap pairs | Gap p50 / p95 / p99 (bp) | >10 bp |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |",
    ]
    for row in quality:
        quantiles = " / ".join(f"{row[f'gap_p{p}_bp']:.2f}" for p in (50, 95, 99))
        lines.append(
            f"| {row['root']} | {row['year']} | {row['eligible_before_filter']} | "
            f"{row['observed_pairs']} | {row['material_move_pairs']} | "
            f"{row['stale']} ({row['stale_share']:.2%}) | {row['buy_spikes']} | "
            f"{row['eod_spikes']} | {row['gap_pairs']} | {quantiles} | {row['gap_above_10_bp']} |"
        )
    return "\n".join(lines)


def record_d0(
    output: Output, timing: list[audit.Aggregate], quality: list[audit.Aggregate]
) -> bool:
    """Persist the D0 timing gate and both non-P&L data diagnostics."""
    assessed = [row for row in timing if row["price"] == "eod_px" and row["covered"]]
    failures = [row for row in assessed if not row["inside"]]
    passed = bool(assessed) and not failures
    output.results["D0"] = {"passed": passed, "clock": timing, "quality": quality}
    for row in assessed:
        output.record(
            "ENG-1/D0/clock",
            "eod_clock_inside_interval",
            int(row["inside"]),
            int(row["n_days"]),
            passed=bool(row["inside"]),
            note=f"{row['selection']} {row['root']} {row['year']} at {row['clock']} ET",
        )
    for row in quality:
        for key, denom in (
            ("stale", "eligible_before_filter"),
            ("buy_spikes", "eligible_after_filter"),
            ("eod_spikes", "eligible_after_filter"),
            ("gap_above_10_bp", "gap_pairs"),
        ):
            output.record(
                "ENG-1/D0/quality",
                key,
                int(row[key]),
                int(row[denom]),
                note=f"{row['root']} {row['year']}",
            )
    outliers = ", ".join(f"{r['root']} {r['year']} at {r['clock']}" for r in failures)
    status = f"Pass. All {len(assessed)} covered EOD profiles peak within 15:00-16:00 New York."
    if not passed:
        status = (
            f"Fail. EOD peaks outside 15:00-16:00 New York. {outliers or 'No covered profiles.'}"
        )
    detail = f"\n\n{_quality_table(quality)}" if quality else ""
    append_report(f"## D0\n\n{status}\n\n{_clock_table(timing)}{detail}")
    output.save()
    return passed


def _finite(values: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in values.items()
        if value is not None and (not isinstance(value, float) or isfinite(value))
    }


def _cost_table(rows: list[dict[str, Any]]) -> str:
    lines = [
        "| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | "
        "Round trip (bp/trade) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    lines.extend(
        f"| {row['bucket']} | {row['trades']} | {row['orders_bp']:.5f} | "
        f"{row['rolls_bp']:.5f} | {row['round_trip_bp']:.5f} |"
        for row in rows
    )
    return "\n".join(lines)


def _record_costs(output: Output, candidate_id: str, plan: cards.Plan) -> None:
    rows = []
    for root in curve.HEDGE_ROOTS:
        group = [o for o in plan.orders if o.trade.entry.root == root]
        n = len(group)
        orders = sum(float(o.charges.order.sum()) for o in group) / max(1, n)
        rolls = sum(float(o.charges.roll.sum()) for o in group) / max(1, n)
        row = {
            "bucket": root,
            "trades": n,
            "orders_bp": orders,
            "rolls_bp": rolls,
            "round_trip_bp": orders + rolls,
        }
        rows.append(row)
    output.results.setdefault("round_trips_before_returns", {})[candidate_id] = rows
    append_report(f"### {candidate_id} round trips before returns\n\n{_cost_table(rows)}")
    output.save()


def _test_gate(*tests: str) -> bool:
    result = subprocess.run(
        ["uv", "run", "--locked", "pytest", "-q", "-p", "no:cacheprovider", *tests],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        print(result.stdout)
        print(result.stderr)
    return result.returncode == 0


def _c0_record(
    output: Output,
    name: str,
    values: dict[str, Any],
    *,
    n_obs: int,
) -> bool:
    passed = bool(values["passed"])
    output.results.setdefault("C0", {})[name] = _finite(values)
    for metric, value in _finite(values).items():
        if isinstance(value, (bool, int, float)):
            unit = (
                "bp" if metric.endswith("_bp") else "count" if isinstance(value, int) else "ratio"
            )
            output.record(f"ENG-1/C0/{name}", metric, float(value), n_obs, unit=unit, passed=passed)
    output.save()
    return passed


def _run_c0(output: Output, market: pnl.Market, universe: pd.DataFrame) -> bool:
    append_report("## C0 ENG-1")
    prototypes = [
        (root, int(curve.cash_bucket(marks.CTD_YEARS[root]))) for root in curve.HEDGE_ROOTS
    ]
    full_size = {
        root: 2 * (market.costs.per_order_bp(f"UST{bucket}YR") + market.costs.per_order_bp(root))
        for root, bucket in prototypes
    }
    full_size["5y cash only"] = 2 * market.costs.per_order_bp("UST5YR")
    benchmark = ", ".join(f"{name} {bp:.5f}" for name, bp in full_size.items())
    append_report(f"Model round trips for the C0 comparison at 3k DV01 in bp. {benchmark}.")
    output.results["c0_full_size_round_trip_bp"] = full_size
    placebo_id = "ENG-1/C0/placebo"
    placebo = cards.plan_entries(market, cards.placebo_entries(market, universe))
    _record_costs(output, placebo_id, placebo)
    rows = controls.reconcile_control(market, universe)
    table = [
        "| Bucket | Attempts | Paired days | Correlation | Cash-on-futures slope | Pass |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    table.extend(
        f"| {row['root']} | {row['attempts']} | {row['pairs']} | {row['correlation']:.4f} "
        f"| {row['slope']:.4f} | {'yes' if row['passed'] else 'no'} |"
        for row in rows
    )
    append_report("### 1. Hedge correlation and slope\n\n" + "\n".join(table))
    checks = [
        _c0_record(output, f"reconcile_{row['root']}", row, n_obs=int(row["pairs"])) for row in rows
    ]
    known = _test_gate(
        "tests/cashrv/test_pnl.py::test_c0_coupon_and_holiday_known_answer",
        "tests/cashrv/test_pnl.py::test_c0_daily_trade_conservation_across_roll",
    )
    checks.append(_c0_record(output, "known_answers", {"passed": known, "tests": 2}, n_obs=2))
    append_report(
        f"### 2. Known answers and conservation\n\n**{'Pass' if known else 'Fail'}.** "
        "The tests cover the constant-yield coupon boundary, holiday funding "
        "and a paired-contract roll."
    )
    causal = _test_gate(
        "tests/cashrv/test_curve.py::"
        "test_c0_every_post_decision_input_leaves_universe_curve_residual_s_and_entries_identical",
    )
    checks.append(_c0_record(output, "causal", {"passed": causal, "tests": 1}, n_obs=1))
    append_report(
        f"### 3. 13:00 causality\n\n**{'Pass' if causal else 'Fail'}.** "
        "The test changes after-cutoff inputs, including day-t EOD, and compares the survey "
        "universe, curve coefficients, residuals, scores and entry instructions bit for bit."
    )
    random = controls.placebo_control(market, placebo)
    checks.append(_c0_record(output, "placebo", random, n_obs=int(random["days"])))
    append_report(
        f"### 4. Seeded placebo\n\n**{'Pass' if random['passed'] else 'Fail'}.** "
        f"{random['trades']} trades across {random['days']} survey days. "
        f"Daily gross NW t was {random['gross_daily_nw_t']:.4f}. The limit is |t| < 2. "
        f"Mean daily gross was {random['gross_daily_bp']:.5f} bp. "
        f"Mean daily net was {random['net_daily_bp']:.5f} bp. "
        f"Mean daily paid costs were {random['mean_order_and_roll_cost_bp']:.5f} bp. "
        f"The cost identity error was {random['mean_cost_identity_error_bp']:.2e} bp. "
        f"The four-year holdout MDE was {random['holdout_mde_daily_bp']:.5f} daily book bp."
    )
    eom = controls.eom_control(market, universe)
    checks.append(_c0_record(output, "eom", eom, n_obs=int(eom["pairs"])))
    append_report(
        f"### 5. Month-end 5y replica\n\n**{'Pass' if eom['passed'] else 'Fail'}.** "
        f"Correlation was {eom['correlation']:.4f} across {eom['pairs']} paired days. "
        "The threshold is 0.80."
    )
    output.results["C0"]["passed"] = all(checks)
    output.save()
    return all(checks)


@dataclass(frozen=True, slots=True, kw_only=True)
class Screen:
    """A priced and evaluated card with the registered gate results."""

    variant: cards.Variant
    sim: cards.Simulation
    verdict: cards.Verdict


def _value(values: dict[str, Any], key: str, digits: int = 4) -> str:
    value = values.get(key)
    return (
        f"{value:.{digits}f}"
        if isinstance(value, (int, float)) and isfinite(value)
        else "undefined"
    )


def _record_metrics(
    output: Output,
    candidate_id: str,
    metrics: dict[str, float | int],
    *,
    passed: bool = True,
) -> None:
    n = int(metrics.get("trades", 0))
    days = int(metrics.get("sessions", n))
    for name, value in metrics.items():
        unit = "bp" if "_bp" in name else "count" if isinstance(value, int) else "ratio"
        output.record(
            candidate_id, name, value, days if "daily" in name else n, unit=unit, passed=passed
        )


def _render_groups(sim: cards.Simulation) -> str:
    details = diagnostics.breakdowns(sim)
    tables = []
    for key, label in (
        ("entry_year", "Entry year"),
        ("hedge_bucket", "Bucket"),
        ("cash_bucket", "Cash bucket"),
    ):
        rows = [
            f"| {label} | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | "
            "Net bp/trade |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for group, block in details.get(key, {}).items():
            cash, hedge, gross, net = (
                _value(block, f"{column}_bp_per_trade")
                for column in ("cash", "hedge", "gross", "net")
            )
            rows.append(f"| {group} | {block['trades']} | {cash} | {hedge} | {gross} | {net} |")
        tables.append("\n".join(rows))
    return "\n\n".join(tables)


def _render_gates(screen: Screen, market: pnl.Market, *, deciding: bool) -> None:
    m = screen.verdict.metrics
    g = screen.verdict.gates
    s = screen.sim
    v = screen.variant
    concise = "Development pass pending owner review." if all(g.values()) else "Rejected at L0."
    if not deciding:
        concise = "Registered secondary. The gates below describe this hold."
    rows = [
        "| Gate | Observed | Pass |",
        "| --- | --- | --- |",
        f"| 1. Positive net and t ≥ 2 | {_value(m, 'net_daily_bp')} bp/day, "
        f"t {_value(m, 'net_daily_t')}, SE {_value(m, 'net_floor_se_bp')} bp/day "
        f"| {g['net_and_t']} |",
        f"| 2. Positive regimes | 2018-19 {_value(m, 'net_2018_2019_bp')} bp, "
        f"2020 {_value(m, 'net_2020_bp')} bp, ex March-April 2020 "
        f"{_value(m, 'net_ex_march_april_2020_bp')} bp | {g['regime']} |",
        f"| 3. Gross ≥ 3x round trip | {_value(m, 'gross_bp_per_trade')} bp/trade gross, "
        f"{_value(m, 'round_trip_bp_per_trade')} bp/trade cost, "
        f"{_value(m, 'gross_over_round_trip')}x | {g['gross_cost']} |",
        "| 4. Delay and session-one share | "
        f"Shifted gross {_value(m, 'shifted_gross_bp_per_trade')} bp/trade "
        f"({m['shifted_trades']}/{m['trades']} fills). Session-one gross share "
        f"{_value(m, 'session_1_gross_share')} | {g['delay_and_session_one']} |",
        f"| 5. Positive cost stress | {_value(m, 'stress_net_daily_bp')} bp/day net "
        f"with {m['stress_unpriced_days']} unpriced stress days | {g['stressed_cost']} |",
    ]
    execution = diagnostics.execution_summary(s, market)
    grouping = _render_groups(s)
    append_report(
        f"### {v.candidate_id}\n\n**{concise}** {m['trades']} trades. "
        f"Net was {_value(m, 'net_bp_per_trade')} bp/trade. "
        f"The capped book had {m['capped_trades']} trades "
        f"and t {_value(m, 'capped_daily_net_t')}.\n\n"
        + "\n".join(rows)
        + f"\n\nHedge fallbacks numbered {execution['fallbacks']}. Deferred exits numbered "
        f"{execution['deferred_exits']} and forced exits numbered {execution['forced_exits']}.\n\n"
        + grouping
    )


def _screen_card(
    output: Output,
    market: pnl.Market,
    survey: curve.SurveyFits,
    variant: cards.Variant,
    carry: pnl.Carry,
    *,
    deciding: bool,
) -> Screen:
    plan = cards.plan_variant(market, survey.panel, variant)
    _record_costs(output, variant.candidate_id, plan)
    base = cards.simulate(market, plan, carry)
    delayed = cards.simulate(market, cards.delayed_plan(market, plan), carry)
    capped_plan = cards.plan_variant(market, survey.panel, replace(variant, capped=True))
    capped = cards.simulate(market, capped_plan, carry)
    verdict = cards.score(base, delayed, capped)
    passed = all(verdict.gates.values())
    candidate = variant.candidate_id
    output.results.setdefault("cards", {})[candidate] = {
        "metrics": diagnostics.finite(verdict.metrics),
        "gates": verdict.gates,
        "verdict": ("development pass pending review" if passed else "rejected at L0")
        if deciding
        else "registered secondary",
        **diagnostics.summarize(base, market),
        "delay_skips": dict(delayed.plan.skipped),
    }
    _record_metrics(output, candidate, verdict.metrics, passed=passed)
    for gate, state in verdict.gates.items():
        output.record(candidate, f"gate_{gate}", int(state), len(base.daily), passed=state)
    _record_metrics(
        output,
        candidate + "_capped",
        {
            "trades": len(capped.trades),
            "sessions": len(capped.daily),
            "net_daily_bp": verdict.metrics["capped_daily_net_bp"],
            "net_daily_t": verdict.metrics["capped_daily_net_t"],
        },
    )
    _record_metrics(
        output,
        candidate + "_delayed",
        {
            "trades": len(delayed.trades),
            "sessions": len(delayed.daily),
            "gross_bp_per_trade": verdict.metrics["shifted_gross_bp_per_trade"],
        },
    )
    result = Screen(variant=variant, sim=base, verdict=verdict)
    _render_gates(result, market, deciding=deciding)
    output.save()
    return result


def _secondary_p_values(output: Output, screens: list[Screen]) -> None:
    p = {item.variant.candidate_id: float(item.verdict.metrics["p_one_sided"]) for item in screens}
    adjusted = cards.holm_secondaries(p)
    lines = []
    for candidate, value in adjusted.items():
        output.results["cards"][candidate]["holm_p"] = value
        output.record(candidate, "holm_secondary_p", value, len(screens), unit="probability")
        lines.append(f"- {candidate} had one-sided p {p[candidate]:.4f} and Holm p {value:.4f}.")
    append_report("### Secondary p-values\n\n" + "\n".join(lines))


def _sensitivity(
    output: Output,
    market: pnl.Market,
    panel: pd.DataFrame,
    variant: cards.Variant,
    carry: pnl.Carry,
    *,
    fixed: cards.Plan | None = None,
) -> dict[str, float | int]:
    plan = fixed if fixed is not None else cards.plan_variant(market, panel, variant)
    if fixed is None:
        _record_costs(output, variant.candidate_id, plan)
    sim = cards.simulate(market, plan, carry)
    result = diagnostics.finite(
        {
            "trades": len(sim.fills),
            "sessions": len(sim.daily),
            "net_daily_bp": float(sim.daily["net_bp"].mean()),
            "net_daily_t": cards.se_floor(sim.daily["net_bp"]).t,
            "gross_bp_per_trade": float(sim.trades["gross_bp"].mean()),
            "net_bp_per_trade": float(sim.trades["net_bp"].mean()),
            **diagnostics.execution_summary(sim, market),
        }
    )
    candidate = variant.candidate_id
    output.results.setdefault("diagnostic_trials", {})[candidate] = result | {
        "unpriced": dict(plan.skipped),
        "by_side": diagnostics.breakdowns(sim).get("side", {}),
    }
    _record_metrics(output, candidate, result)
    return result


def _exposure_and_paths(
    output: Output,
    screen: Screen,
    market: pnl.Market,
    survey: curve.SurveyFits,
    future_yield: pd.DataFrame,
    *,
    carry: pnl.Carry,
) -> None:
    sim = screen.sim
    candidate = screen.variant.candidate_id
    paths = diagnostics.residual_paths(sim, survey, market)
    levels = diagnostics.level_slope(sim, market, future_yield)
    pulse = diagnostics.impulse_paths(sim, market, carry)
    output.results["cards"][candidate].update(
        paths | {"level_and_slope": levels, "gross_impulse_bp": pulse}
    )
    change = paths.get("entry_clock_and_tau", {})
    pooled_path = paths.get("main_residual_decay", [])
    report_path = (
        [
            f"- {point['session']:.0f} sessions after entry. Main residual "
            f"{_value(point, 'mean_r_bp')} bp across {point['observations']} observations."
            for point in pooled_path
            if point["session"] in (0, 1, 5, 10, 20)
        ]
        if isinstance(pooled_path, list)
        else []
    )
    hedge_path = paths.get("cash_hedges_residual_decay", [])
    if isinstance(hedge_path, list):
        report_path.extend(
            f"- {point['session']:.0f} sessions after entry. Cash hedge residual "
            f"{_value(point, 'mean_r_bp')} bp across {point['observations']} observations."
            for point in hedge_path
            if point["session"] in (0, 1, 5, 10, 20)
        )
    for name, value in levels.items():
        output.record(
            candidate,
            name,
            value,
            int(levels["matched_days"]),
            unit="bp" if "_bp" in name else "ratio",
        )
    for name, values in paths.items():
        if isinstance(values, dict):
            _record_metrics(output, candidate, values)
        else:
            for row in values:
                if "mean_r_bp" in row:
                    output.record(
                        candidate,
                        name,
                        row["mean_r_bp"],
                        int(row["observations"]),
                        unit="bp",
                        note=f"Session {row['session']}",
                    )
    clock = change if isinstance(change, dict) else {}
    append_report(
        f"### {candidate} paths and exposure\n\n"
        "EOD minus survey residual averaged "
        f"{_value(clock, 'mean_eod_minus_survey_residual_bp')} bp. "
        "A tau-pair change coincided with "
        f"{_value(clock, 'entry_tau_change_share')} of entries.\n\n"
        + "\n".join(report_path)
        + f"\n\nLevel beta was {_value(levels, 'mean_beta_level')}. "
        f"Slope beta was {_value(levels, 'mean_beta_slope')}. "
        f"Net without level was {_value(levels, 'net_ex_level_daily_bp')} bp/day. "
        "Net after removing level and slope was "
        f"{_value(levels, 'net_ex_level_and_slope_daily_bp')} bp/day. "
        "The JSON includes each residual horizon and gross impulse bands by regime."
    )


def _run_batch(
    output: Output,
    market: pnl.Market,
    survey: curve.SurveyFits,
    cohort: tuple[cards.Variant, ...],
    carry: pnl.Carry,
    *,
    future_yield: pd.DataFrame,
) -> Screen:
    primary, *secondaries = [
        _screen_card(output, market, survey, v, carry, deciding=i == 0)
        for i, v in enumerate(cohort)
    ]
    _secondary_p_values(output, secondaries)
    _exposure_and_paths(output, primary, market, survey, future_yield, carry=carry)
    output.save()
    return primary


def _batch_diagnostics(
    output: Output,
    market: pnl.Market,
    survey: curve.SurveyFits,
    screen: Screen,
    jobs: tuple[tuple[cards.Variant, pnl.Carry, bool], ...],
) -> None:
    lines = [
        "| Sensitivity | Trades | Net bp/trade | Daily net t | SOMA-charged short share |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for variant, carry, reuse in jobs:
        metrics = _sensitivity(
            output, market, survey.panel, variant, carry, fixed=screen.sim.plan if reuse else None
        )
        lines.append(
            f"| {variant.candidate_id.split('/')[-1]} | {metrics['trades']} | "
            f"{_value(metrics, 'net_bp_per_trade')} | {_value(metrics, 'net_daily_t')} | "
            f"{_value(metrics, 'soma_charged_short_share')} |"
        )
    append_report("### Sensitivities\n\n" + "\n".join(lines))
    sides = output.results["diagnostic_trials"]
    if screen.variant == cards.B18B[0]:
        gc_short = sides["CRES-1/D18b/short_gc"]["by_side"].get("short", {})
        soma_short = sides["CRES-1/D18b/short_soma"]["by_side"].get("short", {})
        append_report(
            f"The mirror sleeve took {gc_short.get('trades', 0)} shorts. "
            f"Net was {_value(gc_short, 'net_bp_per_trade', 5)} bp per short at GC "
            f"and {_value(soma_short, 'net_bp_per_trade', 5)} after the SOMA charge."
        )
    output.save()


def _plot_impulses(output: Output, b: Screen, c: Screen) -> None:
    fig = Figure(figsize=(10.5, 4), layout="constrained")
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2, sharey=True)
    colors = {"development": "#26364e", "2016-18": "#24867c", "2019-21": "#ac5f2e"}
    for axis, screen, label in zip(
        axes, (b, c), ("18b futures hedge", "18c cash hedge"), strict=True
    ):
        paths = output.results["cards"][screen.variant.candidate_id]["gross_impulse_bp"]
        axis.axhline(0, color="#a0a8b1", linewidth=0.8)
        axis.axvline(0, color="#a0a8b1", linewidth=0.8, linestyle="--")
        axis.axvline(screen.variant.hold, color="#a0a8b1", linewidth=0.8, linestyle=":")
        for regime, rows in paths.items():
            if not rows:
                continue
            data = pd.DataFrame(rows).reindex(
                columns=["session", "mean_gross_bp", "lower_95_bp", "upper_95_bp"]
            )
            data = data.loc[data["session"].le(screen.variant.hold + 5)]
            x = data["session"].to_numpy(dtype=float)
            color = colors[regime]
            axis.plot(x, data["mean_gross_bp"].to_numpy(dtype=float), color=color, label=regime)
            axis.fill_between(
                x,
                data["lower_95_bp"].to_numpy(dtype=float),
                data["upper_95_bp"].to_numpy(dtype=float),
                color=color,
                alpha=0.12,
            )
        axis.set(title=label, xlabel="Survey sessions from entry", ylabel="Mean gross bp per trade")
        axis.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "impulse_paths.png", dpi=160, bbox_inches="tight")


def _studies(output: Output, market: pnl.Market, universe: pd.DataFrame) -> None:
    survey = curve.fit_surveys(universe, market.sessions, sample=SAMPLE)
    future_yield = diagnostics.daily_future_yield(market)
    lending = financing.read_seclending(sample=SAMPLE, scratch=OUT)
    fees_b = financing.soma_charges(lending, market.financing.nights, cutoff_hour=13)
    fees_c = financing.soma_charges(
        lending, market.financing.nights, cutoff_hour=15, cutoff_minute=30
    )

    def sensitivity(base: Screen, batch: str, name: str, **changes: Any) -> cards.Variant:
        return replace(base.variant, candidate_id=f"CRES-1/D18{batch}/{name}", **changes)

    append_report("## Batch 18b")
    b = _run_batch(output, market, survey, cards.B18B, pnl.Carry(), future_yield=future_yield)
    _batch_diagnostics(
        output,
        market,
        survey,
        b,
        (
            (sensitivity(b, "b", "single_future", style="future_single"), pnl.Carry(), False),
            (sensitivity(b, "b", "short_gc", mirror=True), pnl.Carry(), False),
            (sensitivity(b, "b", "short_soma", mirror=True), pnl.Carry(soma=fees_b[5]), False),
            (sensitivity(b, "b", "sofr_plus_10"), pnl.Carry(add_sofr_bp=10), True),
            (sensitivity(b, "b", "s1_5", threshold=1.5), pnl.Carry(), False),
            (sensitivity(b, "b", "s2_5", threshold=2.5), pnl.Carry(), False),
            (sensitivity(b, "b", "second_rank", second_rank=True), pnl.Carry(), False),
        ),
    )
    append_report("## Batch 18c")
    c_carry = pnl.Carry(soma=fees_c[5])
    c = _run_batch(output, market, survey, cards.B18C, c_carry, future_yield=future_yield)
    _batch_diagnostics(
        output,
        market,
        survey,
        c,
        (
            (sensitivity(c, "c", "s1_5", threshold=1.5), c_carry, False),
            (sensitivity(c, "c", "s2_5", threshold=2.5), c_carry, False),
            (sensitivity(c, "c", "soma_floor_0"), pnl.Carry(soma=fees_c[0]), True),
            (sensitivity(c, "c", "soma_no_charge"), pnl.Carry(), True),
        ),
    )
    c_net = c.sim.daily["net_bp"]
    proxy = diagnostics.basis_proxy(market, survey.panel, future_yield)
    correlations = diagnostics.finite(
        {
            "cash_futures_hedge_pnl_correlation": float(c_net.corr(b.sim.daily["net_bp"])),
            "cash_basis_proxy_correlation": float(c_net.corr(proxy)),
            "basis_proxy_days": int(proxy.count()),
            **diagnostics.concentration(c.sim),
        }
    )
    output.results["cards"][c.variant.candidate_id]["basis_and_spring"] = correlations
    _record_metrics(output, c.variant.candidate_id, correlations | {"sessions": len(c_net)})
    specials = diagnostics.execution_summary(c.sim, market)
    hedge_corr = _value(correlations, "cash_futures_hedge_pnl_correlation")
    basis_corr = _value(correlations, "cash_basis_proxy_correlation")
    append_report(
        f"### Cash hedge, basis and funding\n\n"
        f"18c H1 daily net correlated {hedge_corr} with 18b H1. "
        f"Its basis correlation was {basis_corr} "
        f"on {correlations.get('basis_proxy_days', 0)} days. "
        f"March-April 2020 net was {_value(correlations, 'march_april_2020_net_bp')} bp, "
        f"a share of {_value(correlations, 'march_april_2020_share')} of development net. "
        f"{specials['soma_charged_short_legs']} of {specials['short_legs']} "
        "hedge shorts had a SOMA fee above 5 bp."
    )
    _plot_impulses(output, b, c)
    append_report(
        "## Gross impulse paths\n\n"
        "The dashed line marks entry and the dotted line marks the scheduled exit. "
        "Shading shows 95% Newey-West bands. The 2016-18 and 2019-21 regimes contribute "
        "only their development dates. The plot ends five sessions after the scheduled exit. "
        "The JSON includes the smaller cohorts at later horizons from deferred exits.\n\n"
        "![Aggregate gross impulse paths for 18b and 18c](impulse_paths.png)"
    )
    append_report(
        "## Doubts\n\nFedInvest EOD is a survey-linked valuation. "
        "The clock fit provides limited evidence about executable fills. "
        "The futures hedge uses a synthetic CTD. The cash hedge prices only published SOMA fees "
        "and uses fractional DV01 quantities. The development sample includes the March 2020 "
        "dislocation. Batch 18c is results-informed. "
        "The run ended in development. "
        "[FedInvest audit](../../../../data_reports/fedinvest.md), "
        "[NY Fed securities lending]"
        "(https://www.newyorkfed.org/markets/desk-operations/securities-lending)."
    )
    output.save()


def main() -> int:
    """Read only development inputs and enforce all pre-card checks."""
    output = _start()
    prices = windows.read_cash_prices(sample=SAMPLE)
    auctions = windows.read_auction_state(sample=SAMPLE)
    holidays = windows.development_holidays()
    sessions = curve.survey_calendar(prices, sample=SAMPLE)
    morning = marks.read_futures_marks(sample=SAMPLE, morning=True)
    moves = marks.morning_moves(morning, sessions)
    survey = curve.survey_universe(prices, auctions, moves, holidays, sample=SAMPLE)
    quotes = audit.execution_quotes(survey, prices)
    timing = audit.timing(quotes, prices, auctions, sessions, holidays, sample=SAMPLE)
    assess = [row for row in timing if row["price"] == "eod_px" and row["covered"]]
    quality = audit.quality(quotes) if assess and all(row["inside"] for row in assess) else []
    if not record_d0(output, timing, quality):
        append_report(
            "## C0 and cards\n\nD0.1 stopped the run before C0. No card returns were evaluated."
        )
        return 1
    futures = marks.read_futures_marks(sample=SAMPLE)
    costs = pnl.OrderCosts(models=desk_cost.load())
    market = pnl.prepare_market(
        prices,
        futures,
        financing.read_rates(sample=SAMPLE),
        costs,
        holidays,
        early=windows.EARLY_CLOSES,
        sample=SAMPLE,
    )
    if not _run_c0(output, market, survey.loc[~survey["stale"]]):
        append_report("## Cards\n\nC0 stopped both screens before any card returns were evaluated.")
        return 1
    _studies(output, market, survey)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
