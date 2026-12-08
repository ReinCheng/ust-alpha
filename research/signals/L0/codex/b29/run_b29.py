"""Replay the pre-registered CRES-2 rule with a development-frozen NSS pair."""

import argparse
import hashlib
import json
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from math import fsum, isfinite
from pathlib import Path
from tempfile import gettempdir
from typing import Final, TypedDict, cast

import numpy as np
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
RUN_ID: Final = "codex-r0-20261208"
COST_ID: Final = "desk-v1"
CANDIDATE: Final = "CRES-2/H1/cashhedge10"
H1: Final = replace(cards.B18C[0], candidate_id=CANDIDATE, capped=True)
RESULTS_HEADING: Final = "\n## Run results\n"
CASH_PLACEBO: Final = "CRES-2/C0/random_cash"
FUTURES_PLACEBO: Final = "CRES-2/C0/random_futures"
PLACEBO_MAX_BP: Final = 0.05
CONSERVATION_ATOL_BP: Final = 1e-9
SOMA_FLOOR_BP: Final = 5
FUNDING_STRESS_BP: Final = 10
type ControlMetrics = dict[str, str | bool | int | float]


class TrialRow(TypedDict):
    """One aggregate measurement in the study ledger format."""

    candidate_id: str
    run_id: str
    cost_id: str
    sample: str
    code: str
    metric: str
    value: int | float
    unit: str
    n_obs: int
    status: str
    note: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Output:
    """Bound aggregate outputs to one window and one source hash."""

    sample: str
    code: str
    results: dict[str, object] = field(default_factory=dict)
    trials: list[TrialRow] = field(default_factory=list)

    def path(self, stem: str, ext: str) -> Path:
        """Use separate artifacts for each test window."""
        suffix = "" if self.sample == "development" else f"-{self.sample}"
        return OUT / f"{stem}{suffix}.{ext}"

    def record(
        self,
        candidate: str,
        metrics: Mapping[str, object],
        n_obs: int,
        *,
        passed: bool = True,
        note: str = "",
    ) -> None:
        """Record finite aggregate metrics, keeping failed controls explicitly."""
        for name, value in metrics.items():
            if isinstance(value, (int, float)) and isfinite(value):
                self.trials.append(
                    TrialRow(
                        candidate_id=candidate,
                        run_id=RUN_ID,
                        cost_id=COST_ID,
                        sample=self.sample,
                        code=self.code,
                        metric=name,
                        value=int(value) if isinstance(value, bool) else value,
                        unit=_unit(name),
                        n_obs=n_obs,
                        status="ok" if passed else "failed",
                        note=note,
                    )
                )

    def save(self, *, create: bool = False) -> None:
        """Persist finite JSON. A test run reserves its output before reading its window."""
        bounds = windows.window(self.sample)
        metadata = {
            "candidate_id": CANDIDATE,
            "run_id": RUN_ID,
            "cost_id": COST_ID,
            "sample": self.sample,
            "start": bounds.start.isoformat(),
            "end": bounds.end.isoformat(),
            "code": self.code,
        }
        with self.path("results", "json").open("x" if create else "w", encoding="utf-8") as out:
            json.dump(metadata | self.results, out, allow_nan=False, indent=2)
            out.write("\n")
        self.path("trials", "jsonl").write_text(
            "".join(json.dumps(row, allow_nan=False) + "\n" for row in self.trials),
            encoding="utf-8",
        )


def _unit(name: str) -> str:
    if name.endswith("_sse"):
        return "weighted price points squared"
    if name.endswith("_px"):
        return "price points per 100 par"
    if name.endswith(("_bp", "_bp_per_trade")):
        return "yield bp per USD 3k DV01"
    if name.endswith("_usd"):
        return "USD"
    if name == "r2" or name.endswith(
        ("_t", "slope", "correlation", "_share", "_ratio", "_round_trip")
    ):
        return "ratio"
    return "count"


def _code_hash() -> str:
    sources = [
        Path(__file__),
        *sorted(Path(curve.__file__).parent.glob("*.py")),
        *sorted((REPO_ROOT / "tests/cashrv").glob("test_*.py")),
    ]
    return hashlib.sha256(b"\0".join(path.read_bytes() for path in sources)).hexdigest()


def _fit_error(loss: curve.FloatArray, weights: curve.FloatArray) -> diagnostics.Numbers:
    daily_rmse = np.sqrt(loss / weights)
    return {
        "weighted_sse": float(loss.sum()),
        "pooled_rmse_px": float(np.sqrt(loss.sum() / weights.sum())),
        "daily_mean_rmse_px": float(daily_rmse.mean()),
        "daily_median_rmse_px": float(np.median(daily_rmse)),
        "daily_p95_rmse_px": float(np.quantile(daily_rmse, 0.95)),
    }


def _freeze_taus(output: Output, survey: pd.DataFrame, n_sessions: int) -> curve.TauPair:
    calibration = curve.calibrate_survey_taus(survey, sample=output.sample)
    losses, weights = calibration.daily_sse, calibration.daily_weight
    n = len(losses)
    if n != n_sessions:
        msg = "Each development session needs an eligible survey for tau calibration"
        raise ValueError(msg)
    index = curve.TAU_GRID.index(calibration.taus)
    daily_best = losses.argmin(axis=1)
    fixed = _fit_error(losses[:, index], weights)
    free = _fit_error(losses[np.arange(n), daily_best], weights)
    grid = []
    for j, pair in enumerate(curve.TAU_GRID):
        observed = np.isfinite(losses[:, j])
        row = diagnostics.finite(
            {
                "converged_sessions": int(observed.sum()),
                "weighted_sse": float(losses[:, j].sum()),
                "free_winner_sessions": int(np.count_nonzero(daily_best == j)),
                "selected": int(j == index),
            }
        )
        output.record(f"CRES-2/FIT/{pair[0]:g}_{pair[1]:g}", row, n, passed=bool(observed.all()))
        grid.append({"taus_years": list(pair), **row})
    penalty = {
        "pooled_rmse_increase_px": fixed["pooled_rmse_px"] - free["pooled_rmse_px"],
        "pooled_rmse_increase_ratio": fixed["pooled_rmse_px"] / free["pooled_rmse_px"] - 1,
        "free_tau_switches": int(np.count_nonzero(np.diff(daily_best))),
    }
    output.record("CRES-2/FIT/fixed", fixed | penalty, n)
    output.record("CRES-2/FIT/free", free, n)
    output.results.update(
        status="taus_frozen",
        fixed_tau_years=list(calibration.taus),
        tau_fit={"sessions": n, "grid": grid, "free": free, "fixed": fixed, **penalty},
    )
    output.save()
    _report(
        output,
        f"The fixed taus are **{calibration.taus[0]:g} and {calibration.taus[1]:g} years**. "
        f"The grid used {n} survey days. Pooled weighted RMSE was {fixed['pooled_rmse_px']:.5f} "
        f"versus {free['pooled_rmse_px']:.5f} price points per 100 par. "
        f"The fixed fit raised RMSE by {penalty['pooled_rmse_increase_ratio']:.1%}. "
        f"The free fit changed pairs on {penalty['free_tau_switches']} days. "
        f"Median daily RMSE was {fixed['daily_median_rmse_px']:.5f} versus "
        f"{free['daily_median_rmse_px']:.5f}.",
    )
    return calibration.taus


def _frozen_taus(output: Output) -> curve.TauPair:
    frozen = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    if frozen.get("status") != "complete" or frozen.get("code") != output.code:
        msg = "The test requires a completed engineering screen and its matching frozen code"
        raise ValueError(msg)
    pair = tuple(frozen["fixed_tau_years"])
    if pair not in curve.TAU_GRID:
        msg = "The development record has no valid frozen tau pair"
        raise ValueError(msg)
    return cast("curve.TauPair", pair)


def _report(output: Output, paragraph: str) -> None:
    with output.path("REPORT", "md").open("a", encoding="utf-8") as report:
        report.write(f"\n{paragraph}\n")


def _d0(
    output: Output,
    survey: pd.DataFrame,
    prices: pd.DataFrame,
    auctions: pd.DataFrame,
    *,
    sessions: tuple[date, ...],
    holidays: frozenset[date],
) -> bool:
    quotes = audit.execution_quotes(survey, prices)
    timing = audit.timing(quotes, prices, auctions, sessions, holidays, sample=output.sample)
    covered = [row for row in timing if row["price"] == "eod_px" and row["covered"]]
    quality = audit.quality(quotes)
    passed = bool(covered) and all(row["inside"] for row in covered)
    output.results["D0"] = {"passed": passed, "clock": timing, "quality": quality}
    for row in covered:
        output.record(
            "CRES-2/D0/clock",
            {"eod_clock_inside_interval": row["inside"], "r2": row["r2"]},
            int(row["n_days"]),
            passed=bool(row["inside"]),
            note=f"{row['selection']} {row['root']} {row['year']} at {row['clock']} ET",
        )
    for row in quality:
        output.record(
            "CRES-2/D0/quotes",
            row,
            int(row["eligible_before_filter"]),
            note=f"{row['root']} {row['year']}",
        )
    output.record("CRES-2/D0/clock", {"passed": passed}, len(covered), passed=passed)
    stale = sum(int(row["stale"]) for row in quality)
    eligible = sum(int(row["eligible_before_filter"]) for row in quality)
    inside = sum(bool(row["inside"]) for row in covered)
    _report(
        output,
        f"**D0 {'passed' if passed else 'failed'}.** {inside} of {len(covered)} covered EOD "
        f"profiles peak from 15:00 through 16:00 New York. The stale filter removed {stale} of "
        f"{eligible:,} bond-days. `results.json` has the timing, quote coverage, and spike counts.",
    )
    output.save()
    return passed


def _pytest(*nodes: str) -> bool:
    return (
        subprocess.run(
            [
                "uv",
                "run",
                "--locked",
                "python",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                *nodes,
            ],
            cwd=REPO_ROOT,
            check=False,
        ).returncode
        == 0
    )


def _round_trips(plan: cards.Plan) -> dict[str, diagnostics.Numbers]:
    groups = {
        root: [row.charges for row in plan.orders if row.trade.entry.root == root]
        for root in curve.HEDGE_ROOTS
    }
    return {
        root: {
            "trades": len(group),
            "order_bp_per_trade": fsum(float(charges.order.sum()) for charges in group)
            / len(group),
            "roll_bp_per_trade": fsum(float(charges.roll.sum()) for charges in group) / len(group),
        }
        for root, group in groups.items()
        if group
    }


def _c0(output: Output, market: pnl.Market, fits: curve.SurveyFits, carry: pnl.Carry) -> bool:
    panel = fits.panel
    futures = cards.plan_entries(market, cards.placebo_entries(market, panel))
    cash = cards.plan_variant(market, panel, H1, rng=np.random.default_rng(cards.PLACEBO_SEED))
    output.results["control_round_trips_before_returns"] = {
        FUTURES_PLACEBO: _round_trips(futures),
        CASH_PLACEBO: _round_trips(cash),
    }
    output.save()

    known_answers = _pytest(
        "tests/cashrv/test_pnl.py::test_c0_coupon_and_holiday_known_answer",
        "tests/cashrv/test_pnl.py::test_c0_daily_trade_conservation_across_roll",
        "tests/cashrv/test_pnl.py::test_window_end_and_shortened_session_orders_conserve",
        "tests/cashrv/test_pnl.py::test_cash_bracket_uses_own_order_sizes_and_matches_eod_duration",
    )
    causal = _pytest(
        "tests/cashrv/test_curve.py::test_surprise_passes_generic_future_corruption_and_truncation",
        "tests/cashrv/test_curve.py::"
        "test_c0_every_post_decision_input_leaves_universe_curve_residual_s_and_entries_identical",
    )
    reconciled = controls.reconcile_control(market, panel)
    futures_stats = controls.placebo_control(market, futures)
    cash_stats = controls.placebo_control(
        market, cash, carry, max_gross_per_trade_bp=PLACEBO_MAX_BP
    )
    eom = controls.eom_control(market, panel)
    checks: dict[str, tuple[ControlMetrics, int]] = {
        f"CRES-2/C0/reconcile_{row['root']}": (row, int(row["pairs"])) for row in reconciled
    } | {
        "CRES-2/C0/known_answers": ({"passed": known_answers}, 4),
        "CRES-2/C0/causality": ({"passed": causal}, 3),
        FUTURES_PLACEBO: (futures_stats, int(futures_stats["days"])),
        CASH_PLACEBO: (cash_stats, int(cash_stats["days"])),
        "CRES-2/C0/eom": (eom, int(eom["pairs"])),
    }
    passed = all(bool(values["passed"]) for values, _ in checks.values())
    output.results["C0"] = {
        "passed": passed,
        **{name.split("/")[-1]: _defined(values) for name, (values, _) in checks.items()},
    }
    for name, (values, n) in checks.items():
        trade_metrics = {k: v for k, v in values.items() if k.endswith("_bp_per_trade")}
        other = {k: v for k, v in values.items() if k not in trade_metrics}
        output.record(name, other, n, passed=bool(values["passed"]))
        if trade_metrics:
            output.record(name, trade_metrics, int(values["trades"]), passed=bool(values["passed"]))
    _render_c0(output, passed, checks)
    output.save()
    return passed


def _defined(values: Mapping[str, object]) -> dict[str, object]:
    return {
        key: value
        for key, value in values.items()
        if not isinstance(value, float) or isfinite(value)
    }


def _render_c0(
    output: Output, passed: bool, checks: Mapping[str, tuple[ControlMetrics, int]]
) -> None:
    failed = [name.split("/")[-1] for name, (row, _) in checks.items() if not row["passed"]]
    cash, fut, eom = (checks[name][0] for name in (CASH_PLACEBO, FUTURES_PLACEBO, "CRES-2/C0/eom"))
    _report(
        output,
        f"**C0 {'passed' if passed else 'failed'}.** "
        + (f"Failed checks were {', '.join(failed)}. " if failed else "")
        + f"The month-end replica correlation was {float(eom['correlation']):.3f}. "
        f"The inherited futures placebo daily gross t was {float(fut['gross_daily_nw_t']):.3f}.",
    )
    _report(
        output,
        f"The cash placebo filled {cash['trades']} trades. Gross was "
        f"**{float(cash['gross_bp_per_trade']):+.4f} bp/trade** against the +0.05 bp limit. "
        f"Daily gross t was {float(cash['gross_daily_nw_t']):.3f}. The cost identity error was "
        f"{float(cash['mean_cost_identity_error_bp']):.2e} bp/day. Its four-year daily MDE was "
        f"{float(cash['holdout_mde_daily_bp']):.3f} bp per USD 3k DV01.",
    )
    _report(
        output,
        "| Bucket | Paired days | Cash-future correlation | Cash-on-future slope |\n"
        "| --- | ---: | ---: | ---: |\n"
        + "\n".join(
            f"| {root} | {row['pairs']} | {float(row['correlation']):.3f} | "
            f"{float(row['slope']):.3f} |"
            for root in curve.HEDGE_ROOTS
            for row, _ in (checks[f"CRES-2/C0/reconcile_{root}"],)
        ),
    )


def _cost_plan(
    plan: cards.Plan, stress_cost: Callable[[pnl.Charges], curve.FloatArray]
) -> cards.Plan:
    return replace(
        plan,
        orders=tuple(
            replace(row, charges=replace(row.charges, stressed=stress_cost(row.charges)))
            for row in plan.orders
        ),
    )


def _survey_charges(charges: pnl.Charges) -> curve.FloatArray:
    if charges.survey is None:
        msg = "Survey cost sensitivity requires cash-only orders"
        raise ValueError(msg)
    return charges.survey


def _scenario(sim: cards.Simulation, column: str) -> diagnostics.Numbers:
    daily, trades = sim.daily[column], sim.trades[column]
    return diagnostics.finite(
        {
            "days_priced": int(daily.count()),
            "trades_priced": int(trades.count()),
            "net_daily_bp": float(daily.mean(skipna=False)),
            "net_daily_t": cards.se_floor(daily).t,
            "net_bp_per_trade": float(trades.mean(skipna=False)),
            "covered_net_bp_per_trade": float(trades.mean()),
        }
    )


def _conserve(sim: cards.Simulation, *columns: str) -> float:
    errors = [
        abs(fsum(sim.daily[name]) - fsum(sim.trades[name]))
        for name in columns
        if sim.daily[name].notna().all()
    ]
    error = max(errors, default=0.0)
    if not error <= CONSERVATION_ATOL_BP:
        msg = "Daily and trade ledgers disagree above 1e-9 bp"
        raise AssertionError(msg)
    return error


def _test_gates(sim: cards.Simulation, stressed: cards.Simulation) -> dict[str, bool]:
    net = sim.daily["net_bp"]
    totals = net.groupby(pd.DatetimeIndex(net.index).year).sum()
    return {
        "net_positive_and_daily_t_ge_1": float(net.mean()) > 0 and cards.se_floor(net).t >= 1,
        "both_years_positive": len(totals) == 2 and bool(totals.gt(0).all()),
        "net_without_top_five_positive": float(net.sum() - net.nlargest(5).sum()) > 0,
        "gross_ge_3x_round_trip": float(sim.trades["gross_bp"].mean())
        >= 3 * float(sim.trades["cost_bp"].mean()),
        "stress_net_positive": float(stressed.daily["stress_net_bp"].mean(skipna=False)) > 0,
    }


def _save_test_net(output: Output, daily: pd.Series) -> None:
    # Keep only book-level P&L so pooling never rereads a test window's inputs.
    values = daily.to_numpy(dtype=float).tolist()
    output.results["daily_book_net_bp"] = values
    other = "recent" if output.sample == "validation" else "validation"
    path = OUT / f"results-{other}.json"
    if path.is_file():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("code") == output.code and saved.get("status") == "complete":
            peers = saved["daily_book_net_bp"]
            pooled = values + peers if output.sample == "validation" else peers + values
            metrics = diagnostics.finite(
                {"days": len(pooled), "net_daily_t": cards.se_floor(pooled).t}
            )
            output.results["pooled_test"] = metrics
            output.record(CANDIDATE, metrics, len(pooled), note="Pooled 2021-2024")


def _score(output: Output, market: pnl.Market, fits: curve.SurveyFits, carry: pnl.Carry) -> None:
    plan = cards.plan_variant(market, fits.panel, H1)
    round_trips = _round_trips(plan)
    output.results["round_trips_before_returns"] = round_trips
    output.save()
    base = cards.simulate(market, plan, carry)
    delayed = cards.simulate(market, cards.delayed_plan(market, plan), carry)
    double = _cost_plan(plan, lambda charges: 2 * (charges.order + charges.roll))
    stressed = cards.simulate(market, double, replace(carry, add_sofr_bp=FUNDING_STRESS_BP))
    survey = cards.simulate(market, _cost_plan(plan, _survey_charges), carry)
    verdict = cards.score(base, delayed, base)
    cases = {
        "desk_v1": _scenario(base, "net_bp"),
        "double_desk_plus_funding": _scenario(stressed, "stress_net_bp"),
        "survey_half_spread": _scenario(survey, "stress_net_bp"),
        "legacy_18b_stress": _scenario(base, "stress_net_bp"),
    }
    errors = {
        "base": _conserve(base, "gross_bp", "cost_bp", "net_bp", "soma_bp"),
        "delay": _conserve(delayed, "net_bp"),
        "stress": _conserve(stressed, "stress_net_bp"),
        "survey": _conserve(survey, "stress_net_bp"),
    }
    summary = diagnostics.summarize(base, market)
    residuals = diagnostics.residual_paths(base, fits, market, before=5)
    impulse = diagnostics.impulse_paths(base, market, carry)
    exposure = diagnostics.level_slope(base, market, diagnostics.daily_future_yield(market))
    metrics = diagnostics.finite(verdict.metrics)
    output.results.update(
        metrics=metrics,
        cost_scenarios=cases,
        conservation_max_errors_bp=errors,
        residual_paths=residuals,
        gross_impulse_paths=impulse,
        level_slope_exposure=exposure,
        delay_skips=dict(delayed.plan.skipped),
        **summary,
    )
    n_trades, n_days = len(base.trades), len(base.daily)
    trade_metrics = {key: value for key, value in metrics.items() if key.endswith("_bp_per_trade")}
    output.record(CANDIDATE, trade_metrics, n_trades)
    output.record(CANDIDATE, {k: v for k, v in metrics.items() if k not in trade_metrics}, n_days)
    output.record("CRES-2/C0/real_conservation", {"max_error_bp": max(errors.values())}, n_days)
    output.record("CRES-2/H1/exposure", exposure, int(exposure.get("matched_days", 0)))
    output.record("CRES-2/H1/execution", diagnostics.execution_summary(base, market), n_trades)
    for case, stats in cases.items():
        output.record(f"CRES-2/COST/{case}", stats, int(stats["days_priced"]))
    gates = verdict.gates if output.sample == "development" else _test_gates(base, stressed)
    output.results["gates"] = gates
    output.results["gates_decide"] = output.sample != "development"
    for key, passed in gates.items():
        output.record(CANDIDATE, {f"gate_{key}": passed}, n_days, passed=passed)
    if output.sample != "development":
        _save_test_net(output, base.daily["net_bp"])
    _render_score(output, base, market, cases, verdict, gates=gates)
    _impulse_plot(output, impulse, residuals)


def _value(stats: Mapping[str, float | int], key: str, spec: str = "+.3f") -> str:
    return format(stats[key], spec) if key in stats and isfinite(stats[key]) else "unavailable"


def _render_score(
    output: Output,
    base: cards.Simulation,
    market: pnl.Market,
    cases: Mapping[str, diagnostics.Numbers],
    verdict: cards.Verdict,
    *,
    gates: Mapping[str, bool],
) -> None:
    m = verdict.metrics
    counts = diagnostics.execution_summary(base, market)
    _report(
        output,
        f"**CRES-2 filled {m['trades']:,} trades.** Gross was {m['gross_bp_per_trade']:+.3f} "
        f"bp/trade and {m['gross_over_round_trip']:.2f} times the round trip. Desk-v1 net was "
        f"{m['net_bp_per_trade']:+.3f} bp/trade and {m['net_daily_bp']:+.3f} bp/day. The floored "
        f"daily t was {m['net_daily_t']:+.2f}. The one-session delay earned "
        f"{m['shifted_gross_bp_per_trade']:+.3f} gross bp per original fill.",
    )
    _report(
        output,
        "| Cost case | Net bp/trade | Net bp/day | Priced trades |\n"
        "| --- | ---: | ---: | ---: |\n"
        + "\n".join(
            f"| {label} | {_value(cases[key], 'net_bp_per_trade')} | "
            f"{_value(cases[key], 'net_daily_bp')} | {cases[key]['trades_priced']:,} |"
            for key, label in (
                ("desk_v1", "Desk-v1"),
                ("double_desk_plus_funding", "Double desk-v1 plus funding stress"),
                ("survey_half_spread", "Survey half-spread"),
                ("legacy_18b_stress", "18b cost gate"),
            )
        ),
    )
    for field_name, label in (("entry_year", "Entry year"), ("hedge_bucket", "Hedge bucket")):
        groups = diagnostics.breakdowns(base).get(field_name, {})
        _report(
            output,
            f"| {label} | Trades | Gross bp/trade | Round trip bp | Net bp/trade |\n"
            "| --- | ---: | ---: | ---: | ---: |\n"
            + "\n".join(
                f"| {key} | {row['trades']:,} | {row['gross_bp_per_trade']:+.3f} | "
                f"{row['round_trip_bp']:.3f} | {row['net_bp_per_trade']:+.3f} |"
                for key, row in groups.items()
            ),
        )
    failed = ", ".join(key.replace("_", " ") for key, passed in gates.items() if not passed)
    _report(
        output,
        f"Fallbacks were {counts.get('fallbacks', 0)} of {m['trades']} fills "
        f"({_value(counts, 'fallback_share', '.1%')}). SOMA fees hit "
        f"{counts.get('soma_charged_short_legs', 0)} of {counts.get('short_legs', 0)} short legs "
        f"({_value(counts, 'soma_charged_short_share', '.1%')}). "
        f"{'Failed gates were ' + failed + '.' if failed else 'All listed gates passed.'}",
    )
    _report(
        output,
        "The EOD marks proxy execution. The survey spread comes from the morning dealer poll. "
        "The SOMA charge measures published lending fees. The cost and funding sensitivities "
        "keep the same order list. `results.json` has date-marked regimes, concentration, "
        "exposure, fallback reasons, and residual path coverage.",
    )


def _impulse_plot(
    output: Output,
    impulse: Mapping[str, list[diagnostics.Numbers]],
    residuals: Mapping[str, list[diagnostics.Numbers] | diagnostics.Numbers],
) -> None:
    figure = Figure(figsize=(9, 6), layout="constrained")
    FigureCanvasAgg(figure)
    gross, residual = figure.subplots(2, 1, sharex=True)
    for label, rows in impulse.items():
        shown = [row for row in rows if "lower_95_bp" in row]
        if shown:
            x = [row["session"] for row in shown]
            (line,) = gross.plot(x, [row["mean_gross_bp"] for row in shown], label=label)
            gross.fill_between(
                x,
                [row["lower_95_bp"] for row in shown],
                [row["upper_95_bp"] for row in shown],
                color=line.get_color(),
                alpha=0.13,
            )
    for key, label in (
        ("main_residual_decay", "Bought bonds"),
        ("cash_hedges_residual_decay", "Hedges"),
    ):
        rows = residuals.get(key, [])
        if isinstance(rows, list):
            shown = [row for row in rows if "mean_r_bp" in row]
            residual.plot(
                [row["session"] for row in shown], [row["mean_r_bp"] for row in shown], label=label
            )
    for axis in (gross, residual):
        axis.axvline(0, color="0.65", linewidth=0.8)
        axis.axvline(H1.hold, color="0.65", linewidth=0.8, linestyle="dashed")
        if axis.get_legend_handles_labels()[0]:
            axis.legend(frameon=False)
    gross.set(title="CRES-2 gross mark-to-market impulse", ylabel="Gross P&L (bp / trade)")
    residual.set(
        title="Survey curve residuals of filled legs",
        ylabel="Cheapness (yield bp)",
        xlabel="Survey sessions from entry",
    )
    figure.savefig(output.path("impulse", "png"), dpi=150)


def _screen(output: Output, fixed_taus: curve.TauPair | None) -> bool:
    sample = output.sample
    prices = windows.read_cash_prices(sample=sample)
    auctions = windows.read_auction_state(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    morning = marks.read_futures_marks(sample=sample, morning=True)
    survey = curve.survey_universe(
        prices, auctions, marks.morning_moves(morning, sessions), holidays, sample=sample
    )
    if fixed_taus is None:
        fixed_taus = _freeze_taus(output, survey, len(sessions))
        if not _d0(output, survey, prices, auctions, sessions=sessions, holidays=holidays):
            return False
    fits = curve.fit_surveys(survey, sessions, sample=sample, fixed_taus=fixed_taus)
    market = pnl.prepare_market(
        prices,
        marks.read_futures_marks(sample=sample),
        financing.read_rates(sample=sample),
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=sample,
    )
    lending = financing.read_seclending(sample=sample, scratch=Path(gettempdir()))
    fees = financing.soma_charges(
        lending, market.financing.nights, cutoff_hour=15, cutoff_minute=30
    )
    carry = pnl.Carry(soma=fees[SOMA_FLOOR_BP])
    if sample == "development" and not _c0(output, market, fits, carry):
        return False
    _score(output, market, fits, carry)
    return True


def main() -> int:
    """Load only the requested window and run its registered steps."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", choices=tuple(windows.WINDOWS), required=True)
    sample = parser.parse_args().sample
    output = Output(sample=sample, code=_code_hash())
    report = output.path("REPORT", "md")
    fixed = None
    if sample == "development":
        rulings = report.read_text(encoding="utf-8").split(RESULTS_HEADING, 1)[0].rstrip()
        if "## Rulings frozen before returns" not in rulings:
            msg = "Record the interpretation of the registration before running development"
            raise ValueError(msg)
        report.write_text(rulings + "\n" + RESULTS_HEADING, encoding="utf-8")
    else:
        fixed = _frozen_taus(output)
        output.results.update(status="started", fixed_tau_years=list(fixed))
        output.save(create=True)
        report.write_text(f"# CRES-2 {sample} window\n", encoding="utf-8")
    passed = _screen(output, fixed)
    if not passed:
        _report(output, "The run stopped at the engineering controls before evaluating CRES-2.")
    output.results["status"] = "complete" if passed else "stopped_at_controls"
    output.save()
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
