"""Run the registered B18 checks and, if they pass, the development cards."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Any, Final

import duckdb
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from ustalpha.cashrv import cards, diagnostics, pnl
from ustalpha.cashrv.curve import HEDGE_ROOTS, SurveyFits, fit_surveys, survey_universe
from ustalpha.cashrv.windows import read_auction_state, read_cash_prices, window
from ustalpha.screen.verdict import code_hash, dumps_rows

OUT: Final = Path(__file__).resolve().parent
REPO: Final = OUT.parents[4]
SAMPLE: Final = "development"
_REPORT_START: Final = "\n## Run results\n"
_COST_PAIRS: Final = (
    (2, "ZT"), (3, "ZT"), (3, "ZF"), (5, "ZF"), (7, "ZF"), (7, "ZN"),
    (7, "TN"), (10, "TN"), (10, "ZB"), (20, "ZB"), (20, "UB"), (30, "UB"),
)  # fmt: skip
_CONTROL_LABELS: Final = (
    "First off-the-run 10y versus ZN",
    "Seeded 10-session placebo",
    "Unhedged month-end 5y versus ZF",
)
_CAVEATS: Final = (
    "The FedInvest audit infers the cash EOD clock from futures co-movement. "
    "It finds a weaker 15:30 match in the 2020 front end. "
    "The reference curve and funding files are historical snapshots with possible revisions. "
    "The hedge uses the synthetic CTD DV01 and the harness roll clock. "
    "Short cash earns general collateral financing. Treat short-leg results as an upper bound."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Output:
    """Aggregate artifacts for this development-only run."""

    state: dict[str, Any]
    trials: list[cards.TrialRow]
    code: str

    def save(self) -> None:
        """Persist only summaries and finite trial records."""
        (OUT / "results.json").write_text(
            json.dumps(self.state, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        (OUT / "trials.jsonl").write_text(dumps_rows(self.trials), encoding="utf-8")


def _append(markdown: str) -> None:
    with (OUT / "REPORT.md").open("a", encoding="utf-8") as report:
        report.write(markdown + "\n\n")


def _begin() -> Output:
    report = OUT / "REPORT.md"
    rulings, marker, _ = report.read_text(encoding="utf-8").partition(_REPORT_START)
    if not marker or "Rulings frozen before returns" not in rulings:
        msg = "record the B18 rulings in REPORT.md before the run"
        raise ValueError(msg)
    report.write_text(rulings + marker + "\n", encoding="utf-8")
    sources = sorted((REPO / "src" / "ustalpha" / "cashrv").glob("*.py"))
    digest = code_hash([*sources, Path(__file__)])
    bounds = window(SAMPLE)
    return Output(
        state={
            "run_id": cards.RUN_ID,
            "sample": SAMPLE,
            "start": bounds.start.isoformat(),
            "end": bounds.end.isoformat(),
            "cost_id": cards.COST_ID,
            "code": digest,
            "controls": {},
            "cards": {"CRES-1": {"status": "pending_C0"}, "CCARRY-1": {"status": "pending_C0"}},
        },
        trials=[],
        code=digest,
    )


def _costs(costs: pnl.OrderCosts, pairs: Sequence[tuple[int, str | None]]) -> list[dict[str, Any]]:
    rows = []
    for bucket, root in pairs:
        bp = costs.round_trip_bp(bucket, root)
        rows.append(
            {
                "cash_bucket": bucket,
                "hedge_root": root or "Unhedged",
                "bp": bp,
                "usd": bp * pnl.DV01_USD,
            }
        )
    _append(
        "Base desk-v1 round trip at USD 3,000 DV01 per order. "
        "The table excludes interior rolls.\n\n"
        "| Cash bucket (years) | Hedge | Round trip (bp) | Round trip (USD) |\n"
        "| ---: | --- | ---: | ---: |\n"
        + "\n".join(
            f"| {r['cash_bucket']} | {r['hedge_root']} | {r['bp']:.5f} | {r['usd']:.2f} |"
            for r in rows
        )
    )
    return rows


def _numbers(metrics: Sequence[cards.Metric]) -> dict[str, float]:
    return {m.name: float(m.value) for m in metrics if isfinite(m.value)}


def _fmt(value: float | int, digits: int = 4) -> str:
    return f"{value:.{digits}f}" if isfinite(value) else "—"


def _record_control(output: Output, result: cards.Control, index: int) -> bool:
    gate = result.gate
    numbers = _numbers(result.metrics)
    n_obs = int(numbers.get("paired_days", numbers.get("trades", 0)))
    status = "pass" if gate.passed else "fail"
    record = {
        "status": status,
        "gate": gate.name,
        "threshold": gate.threshold,
        "metrics": numbers,
        "unpriced_or_outside_window": dict(result.skipped),
    }
    output.state["controls"][result.candidate_id] = record
    output.trials.extend(
        cards.trial_rows(
            result.candidate_id,
            (
                *result.metrics,
                cards.Metric(name="rule_pass", value=float(gate.passed), unit="pass", n_obs=n_obs),
            ),
            code=output.code,
            failed=not gate.passed,
            note=_CONTROL_LABELS[index],
        )
    )
    label = _CONTROL_LABELS[index]
    comparator = "at most" if index == 1 else "at least"
    _append(
        f"**{label}**. {status.capitalize()}. Measured {_fmt(gate.value)}. "
        f"The check requires {comparator} {gate.threshold:.2f}.\n\n"
        "| Metric | Value |\n| --- | ---: |\n"
        + "\n".join(
            f"| {key.replace('_', ' ')} | {_fmt(value)} |" for key, value in numbers.items()
        )
    )
    if result.skipped:
        _append(
            "Coverage. "
            + ". ".join(f"{reason}: {count}" for reason, count in result.skipped.items())
            + "."
        )
    output.save()
    return gate.passed


def _stop(output: Output, index: int, reason: str) -> None:
    for candidate_id in cards.CONTROL_IDS[index + 1 :]:
        output.state["controls"][candidate_id] = {"status": "blocked_by_C0"}
    output.state["cards"] = {name: {"status": "blocked_by_C0"} for name in ("CRES-1", "CCARRY-1")}
    output.state["status"] = "stopped_at_C0"
    output.state["stop_reason"] = reason
    _append(
        f"### C0 stopped the batch\n\n{reason} CRES-1 and CCARRY-1 were blocked. "
        f"\n\n### Doubts\n\n{_CAVEATS}"
    )
    output.save()


def _path_figure(paths: Mapping[str, list[diagnostics.Numbers]], card: str, hold: int) -> str:
    fig = Figure(figsize=(8.2, 4.1), layout="constrained")
    ax = fig.subplots()
    for label, rows in paths.items():
        if not rows:
            continue
        x = np.asarray([row["session"] for row in rows])
        gross = np.asarray([row["mean_gross_bp"] for row in rows])
        band = 1.96 * np.array([row.get("se_bp", np.nan) for row in rows])
        line = ax.plot(x, gross, label=label)[0]
        ax.fill_between(x, gross - band, gross + band, alpha=0.12, color=line.get_color())
    ax.axhline(0, color="#64748b", linewidth=0.8)
    for at in (0, hold):
        ax.axvline(at, color="#64748b", linestyle="--", linewidth=0.8)
    ax.set(
        xlabel="Survey sessions from entry",
        ylabel="Mean cumulative gross P&L (yield bp)",
        title=f"{card} H1 gross P&L around the hold",
    )
    ax.legend(frameon=False)
    filename = f"{card.lower()}_path.png"
    fig.savefig(OUT / filename, dpi=150)
    return filename


def _report_rule(result: Mapping[str, Any], candidate_id: str) -> None:
    stats, gates = result["metrics"], result["gates"]
    _append(
        f"### {candidate_id}\n\n"
        f"{int(stats['trades'])} priced trades. "
        f"Gross {_fmt(stats.get('gross_bp_per_trade', np.nan))} bp, "
        f"net {_fmt(stats.get('net_bp_per_trade', np.nan))} bp and "
        f"mean round trip {_fmt(stats.get('round_trip_bp', np.nan))} bp per trade. "
        f"Mean net {_fmt(stats.get('mean_daily_net', np.nan))} bp per survey day. "
        f"Mean net USD {_fmt(stats.get('usd_per_day', np.nan), 2)} per survey day."
    )
    if gates:
        labels = {
            "daily_net_t": ("Daily net t ≥ 2", "daily_net_nw_t"),
            "validation_power": ("Projected validation t ≥ 2", "validation_projected_t"),
            "year_sign_and_share": (
                "At least two positive years and max share ≤ 60%",
                "max_positive_year_share",
            ),
            "gross_over_cost": ("Gross / actual round trip ≥ 3", "gross_over_round_trip"),
            "delay": ("One-session delayed daily net > 0", "delay_mean_daily_net"),
        }
        _append(
            "| Gate | Measured value | Result |\n| --- | ---: | --- |\n"
            + "\n".join(
                f"| {label} | {_fmt(stats.get(key, np.nan))} | "
                f"{'Pass' if gates[name] else 'Fail'} |"
                for name, (label, key) in labels.items()
            )
            + f"\n\nPositive years {int(stats.get('positive_years', 0))}. "
            f"One-sided Holm p {_fmt(result.get('p_holm', np.nan))}."
        )
    _append(
        "| P&L year | Daily net total (yield bp) |\n| --- | ---: |\n"
        + "\n".join(
            f"| {year} | {_fmt(value)} |" for year, value in result["net_by_pnl_year_bp"].items()
        )
    )
    groups = result["breakdowns"]
    _append(
        "| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |\n"
        "| --- | ---: | ---: | ---: | ---: | ---: |\n"
        + "\n".join(
            f"| {label} {group} | {row['trades']} | {_fmt(row['cash_bp_per_trade'])} | "
            f"{_fmt(row['hedge_bp_per_trade'])} | {_fmt(row['gross_bp_per_trade'])} | "
            f"{_fmt(row['net_bp_per_trade'])} |"
            for key, label in (
                ("cash_bucket", "Cash"),
                ("hedge_root", "Hedge"),
                ("cash_side", "Side"),
            )
            for group, row in groups[key].items()
        )
    )
    if coverage := result["unpriced"]:
        _append(
            "Unpriced orders. "
            + ". ".join(f"{reason}: {count}" for reason, count in coverage.items())
            + "."
        )


def _run_card(
    output: Output,
    market: pnl.Market,
    survey: SurveyFits,
    rates: pd.DataFrame,
    *,
    variants: Sequence[cards.Variant],
    factors: pd.DataFrame,
) -> pd.Series:
    card_id = variants[0].candidate_id.split("/")[0]
    _append(f"## {card_id}\n\nShort cash P&L is an upper bound under general collateral financing.")
    costs = _costs(market.costs, _COST_PAIRS)
    carry = cards.carry_scores(survey, rates, market.sessions) if card_id == "CCARRY-1" else None
    runs = []
    for variant in variants:
        picks = (
            cards.residual_picks(survey.panel, variant)
            if carry is None
            else cards.carry_picks(carry, variant)
        )
        sim = cards.simulate(market, cards.plan_variant(picks, market, variant))
        delay = (
            None
            if variant.diagnostic
            else cards.simulate(market, cards.plan_variant(picks, market, variant, delay=1))
        )
        runs.append((cards.score(variant, sim, delay), sim))
    p_holm = cards.holm([verdict for verdict, _ in runs])
    results: dict[str, dict[str, Any]] = {}
    for verdict, sim in runs:
        candidate_id = verdict.variant.candidate_id
        values = verdict.metrics
        if candidate_id in p_holm:
            values = (
                *values,
                cards.Metric(
                    name="p_holm",
                    value=p_holm[candidate_id],
                    unit="probability",
                    n_obs=len(sim.daily),
                ),
            )
        record: dict[str, Any] = {
            "metrics": _numbers(values),
            "gates": dict(verdict.gates),
            "net_by_pnl_year_bp": dict(verdict.years),
            "breakdowns": diagnostics.breakdowns(sim),
            "regimes": diagnostics.regime_table(sim),
            "concentration": diagnostics.concentration(sim),
            "unpriced": dict(sim.unpriced),
        }
        if candidate_id in p_holm:
            record["p_holm"] = p_holm[candidate_id]
            record["p_unadjusted"] = verdict.p_value
        results[candidate_id] = record
        output.trials.extend(cards.trial_rows(candidate_id, values, code=output.code))
        _report_rule(record, candidate_id)
    primary, sim = runs[0]
    path = diagnostics.impulse_path(sim, market, primary.variant.hold)
    residuals = diagnostics.residual_path(sim, survey.panel, market.sessions)
    exposure = diagnostics.level_slope(sim, factors)
    _append(
        "### H1 residual path\n\n"
        "| Session since entry | Mean residual (bp) | Observations |\n| ---: | ---: | ---: |\n"
        + "\n".join(
            f"| {r['session']} | {_fmt(r.get('mean_r_bp', np.nan))} | {r['observations']} |"
            for r in residuals
        )
    )
    if any(path.values()):
        name = _path_figure(path, card_id, primary.variant.hold)
        _append(f"![Mean gross path around entry and exit]({name})")
    _append(
        "H1 daily curve exposure. "
        + ". ".join(f"{k.replace('_', ' ')} {_fmt(v)}" for k, v in exposure.items())
        + ". The aggregate file also records regime and concentration measures."
    )
    status = "passes_development" if primary.passed else "fails_development"
    _append(f"**{card_id} H1** {'passes' if primary.passed else 'fails'} development.")
    output.state["cards"][card_id] = {
        "status": status,
        "round_trips": costs,
        "variants": results,
        "h1_impulse_path": path,
        "h1_residual_path": residuals,
        "h1_level_and_slope": exposure,
    }
    output.save()
    return sim.daily["net_bp"]


def main() -> int:
    """Run C0 in order, then read and score C1/C2 only after three passes."""
    output = _begin()
    _append("## C0 ENG-1")
    index = 0
    try:
        costs = pnl.read_order_costs(sample=SAMPLE)
        output.state["C0_round_trips"] = _costs(costs, (*_COST_PAIRS, (10, "ZN"), (5, None)))
        prices = read_cash_prices(sample=SAMPLE)
        rates = pnl.read_rates(sample=SAMPLE)
        auctions = read_auction_state(sample=SAMPLE)
        zn = pnl.read_futures_marks(["ZN"], sample=SAMPLE)
        market = pnl.prepare_market(prices, rates, zn, costs, sample=SAMPLE)
        output.state["survey_sessions"] = len(market.sessions)
        if not _record_control(output, cards.reconcile_control(market, auctions), index):
            _stop(output, index, "The 10y reconciliation correlation failed its gate.")
            return 0
        index = 1
        universe = survey_universe(prices, auctions, sample=SAMPLE)
        others = pnl.read_futures_marks(
            [root for root in HEDGE_ROOTS if root != "ZN"], sample=SAMPLE
        )
        market = replace(market, futures_marks={**zn, **others})
        if not _record_control(output, cards.placebo_control(market, universe), index):
            _stop(
                output,
                index,
                "The placebo's gross mean fell outside its registered band or was undefined.",
            )
            return 0
        index = 2
        if not _record_control(output, cards.month_end_control(market, universe), index):
            _stop(output, index, "The month-end 5y correlation failed its gate.")
            return 0
    except (OSError, ValueError, KeyError, duckdb.Error) as exc:
        candidate_id = cards.CONTROL_IDS[index]
        reason = f"{_CONTROL_LABELS[index]} could not be evaluated ({type(exc).__name__})."
        output.state["controls"][candidate_id] = {
            "status": "input_error",
            "error": type(exc).__name__,
        }
        output.trials.extend(
            cards.trial_rows(
                candidate_id,
                (cards.Metric(name="input_error", value=1, unit="flag", n_obs=0),),
                code=output.code,
                failed=True,
                note=reason,
            )
        )
        _stop(output, index, reason)
        return 1

    fits = fit_surveys(universe, market.sessions, sample=SAMPLE)
    factors = diagnostics.curve_factors(market)
    cres = _run_card(output, market, fits, rates, variants=cards.C1, factors=factors)
    carry = _run_card(output, market, fits, rates, variants=cards.C2, factors=factors)
    corr = float(cres.corr(carry))
    if isfinite(corr):
        output.state["h1_daily_net_correlation_c1_c2"] = corr
        _append(f"The C1 and C2 H1 daily net correlation is {_fmt(corr)}.")
    _append(f"## Doubts\n\n{_CAVEATS}")
    output.state["status"] = "development_complete"
    output.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
