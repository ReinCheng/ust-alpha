"""Development-only L0 screens for CTDRICH-1 and OLDOTR-1."""

import json
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import date
from math import isfinite, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib
import numpy as np
import pandas as pd
from matplotlib import pyplot as plt

from ustalpha.book.ledger import year_share
from ustalpha.cashrv import cards, curve, dated, diagnostics, events, financing, marks, pnl, windows
from ustalpha.config import REPO_ROOT
from ustalpha.data import basis
from ustalpha.eval import desk_cost
from ustalpha.screen.reference import eom1_on_marks
from ustalpha.screen.verdict import (
    ADMIT_DEV_T,
    ADMIT_DEV_YEAR_SHARE,
    ADMIT_MAX_CORR,
    code_hash,
    dumps_rows,
)

matplotlib.use("Agg")

HERE = Path(__file__).resolve().parent
REPORT = HERE / "REPORT.md"
SAMPLE = "development"
RUN_ID = "codex-r0-20261208"
COST_ID = "desk-v1"
ROUND_TRIPS = "\n## Round trips before returns\n"
CANDIDATES = (
    "CTDRICH-1/H1/fnd10",
    "CTDRICH-1/S1/fut",
    "OLDOTR-1/H1/plus5",
    "OLDOTR-1/S1/plus0",
)
YEARS = (2018, 2019, 2020)
type Numbers = dict[str, float | int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Bounded data and immutable decision slates."""

    market: pnl.Market
    closes: pd.DataFrame
    fronts: pd.DataFrame
    carry: pnl.Carry
    slates: Mapping[str, events.Decisions]
    coverage: dict[str, object]


def load_inputs() -> Inputs:
    """Load development inputs and freeze the four order slates before EOD pricing."""
    lo, hi = windows.resolve_range(SAMPLE)
    prices = windows.read_cash_prices(sample=SAMPLE)
    cash_days = curve.survey_calendar(prices, sample=SAMPLE)
    calendar = events.event_calendar(lo, hi)
    scheduled = tuple(day for day in calendar if lo <= day <= hi)
    if cash_days != scheduled:
        msg = "FedInvest survey dates differ from the registered bond-market calendar"
        raise ValueError(msg)
    holidays = windows.development_holidays()
    morning = marks.read_futures_marks(sample=SAMPLE, morning=True)
    moves = marks.morning_moves(morning, cash_days)
    securities, auctions = dated.read_delivery_state(sample=SAMPLE)
    baskets = dated.read_survey_basis(sample=SAMPLE)
    survey = curve.survey_universe(
        prices, auctions, moves, holidays, sample=SAMPLE, exclude_on_the_run=False
    )
    risk = events.front_ctd_risk(baskets, survey)
    deliveries = [
        events.delivery_window(date(year, month, 1), calendar)
        for year in YEARS
        for month in basis.MONTH_CODES.values()
    ]
    dc = [
        events.ctd_entries(deliveries, baskets, survey, securities, auctions, futures_hedge=hedge)
        for hedge in (False, True)
    ]
    otr = [
        events.old_otr_entries(auctions, survey, risk, calendar, start=lo, end=hi, offset=offset)
        for offset in (5, 0)
    ]
    full = tuple(day for day in cash_days if day not in windows.EARLY_CLOSES)
    closes, fronts = dated.read_outright_closes(sample=SAMPLE)
    rolled = dated.rolled_front_paths(closes, fronts, risk, full, curve.HEDGE_ROOTS)
    if any(frame["mark_px"].isna().any() for frame in rolled.values()):
        msg = "The development front schedule has a switch without a same-session outgoing mark"
        raise ValueError(msg)
    market = pnl.prepare_market(
        prices,
        rolled | dated.dated_paths(closes),
        financing.read_rates(sample=SAMPLE),
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=SAMPLE,
    )
    with TemporaryDirectory(prefix="b21-") as temp:
        lending = financing.read_seclending(sample=SAMPLE, scratch=Path(temp))
    fees = financing.soma_charges(lending, market.financing.nights, cutoff_hour=13)
    return Inputs(
        market=market,
        closes=closes,
        fronts=fronts,
        carry=pnl.Carry(soma=fees[5]),
        slates=dict(zip(CANDIDATES, dc + otr, strict=True)),
        coverage={
            "cash_sessions": len(cash_days),
            "full_cash_sessions": len(full),
            "quarterly_notice_dates": len(deliveries),
            "basis_roots": basis.ROOTS,
            "desk_v1_futures_roots": [root for root in basis.ROOTS if root in market.costs.models],
            "survey_ctd_days_by_root": risk.groupby(level="root").size().to_dict(),
            "jointly_marked_front_switches": {
                root: int(rows["roll_out"].sum()) for root, rows in rolled.items()
            },
        },
    )


def _table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    lines = [headers, ("---",) * len(headers), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines)


def _number(value: float | None, digits: int = 3) -> str:
    return f"{value:+.{digits}f}" if value is not None and isfinite(value) else "—"


def _round_trips(slate: events.Decisions, plan: cards.Plan) -> dict[str, Numbers]:
    groups = {item.entry: item.cohort for item in slate.entries}
    counts = Counter(groups.values())
    fees: dict[str, list[float]] = defaultdict(list)
    for order in plan.orders:
        charges = order.charges
        fees[groups[order.trade.entry]].append(float((charges.order + charges.roll).sum()))
    return {
        cohort: {
            "orders_planned_at_13": counts[cohort],
            "filled": len(fees[cohort]),
            **({"round_trip_bp": float(np.mean(fees[cohort]))} if fees[cohort] else {}),
        }
        for cohort in sorted(counts)
    }


def report_costs(round_trips: dict[str, dict[str, Numbers]]) -> str:
    """Write observed aggregate round trips before calling the return engine."""
    prefix = REPORT.read_text(encoding="utf-8").partition(ROUND_TRIPS)[0].rstrip()
    rows = [
        (
            name,
            group,
            str(row["orders_planned_at_13"]),
            str(row["filled"]),
            f"{row['round_trip_bp']:.3f}" if row["filled"] else "—",
        )
        for name, groups in round_trips.items()
        for group, row in groups.items()
    ]
    result = (
        prefix
        + "\n"
        + ROUND_TRIPS
        + "\n"
        + _table(
            ("Rule", "Root or issue tenor", "Orders at 13:00", "Fills", "Mean desk-v1 bp/trade"),
            rows,
        )
    )
    REPORT.write_text(result + "\n", encoding="utf-8")
    return result


def _cap(plan: cards.Plan) -> cards.Plan:
    live: dict[str, list[date]] = {}
    selected = []
    for order in sorted(plan.orders, key=lambda item: item.trade.entry.entry_day):
        trade = order.trade
        day, root = trade.entry.entry_day, trade.entry.root
        active = [exit_day for exit_day in live.get(root, []) if exit_day >= day]
        if len(active) < 6:
            selected.append(order)
            active.append(trade.exit)
        live[root] = active
    return cards.Plan(
        orders=tuple(selected), skipped={"six-position cap": len(plan.orders) - len(selected)}
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Benchmark:
    """EOM-1 development marks and same-session Treasury yield risk for diagnostics."""

    eom: pd.DataFrame
    yields: pd.DataFrame
    roll_gaps: int


def _reference(inputs: Inputs) -> Benchmark:
    market = inputs.market
    lm = dated.reference_marks(
        inputs.closes, inputs.fronts, market.costs.per_order_bp("ZN"), sample=SAMPLE
    )
    # Both harness calls are pure on the supplied cash-development observations. The
    # harness's 2019-2022 label clips the part of those marks dated 2019-2020.
    sims = tuple(eom1_on_marks(lm, sample=name) for name in ("development", "validation"))
    front_market = replace(
        market, futures_marks={root: market.futures_marks[root] for root in curve.HEDGE_ROOTS}
    )
    return Benchmark(
        eom=pd.concat([sim.daily for sim in sims]),
        yields=diagnostics.daily_future_yield(front_market),
        roll_gaps=sum(sim.roll_gaps for sim in sims),
    )


def _correlation(rows: pd.DataFrame) -> float:
    if len(rows) < 3 or rows["net_bp"].std() == 0 or rows["eom_bp"].std() == 0:
        return float("nan")
    return float(rows["net_bp"].corr(rows["eom_bp"]))


def _book(
    sim: cards.Simulation, ref: Benchmark, active: pd.Series
) -> tuple[Numbers, dict[str, bool]]:
    net = sim.daily["net_bp"]
    peak, _ = year_share(net)
    ex5 = float(net.nsmallest(len(net) - 5).mean())
    joined = sim.daily[["net_bp"]].join(
        ref.eom[["net_bp", "active"]].rename(columns={"net_bp": "eom_bp", "active": "eom_active"}),
        how="inner",
    )
    joint = joined.loc[active.reindex(joined.index) & joined["eom_active"]]
    vol = ref.yields["ZN"].abs().reindex(joined.index).dropna()
    stress = joined.loc[vol.nlargest(int(np.ceil(len(vol) * 0.05))).index]
    corr = _correlation(joined)
    info = cards.se_floor(net)
    values = {
        "net_daily_bp": info.mean_bp,
        "net_daily_t": info.t,
        "net_without_best5_daily_bp": ex5,
        "largest_year_share": peak,
        "eom_correlation": corr,
        "eom_days": len(joined),
        "eom_both_active_correlation": _correlation(joint),
        "eom_both_active_days": len(joint),
        "eom_high_vol_correlation": _correlation(stress),
        "eom_high_vol_days": len(stress),
    }
    checks = {
        "positive_dev_net": info.mean_bp > 0,
        "dev_t_at_least_one": info.t >= ADMIT_DEV_T,
        "positive_dev_without_best_five": ex5 > 0,
        "dev_year_share_at_most_40pct": peak <= ADMIT_DEV_YEAR_SHARE,
        "abs_eom_corr_below_0_30": len(joined) >= 250 and abs(corr) < ADMIT_MAX_CORR,
    }
    return values, {name: bool(value) for name, value in checks.items()}


def _group_trades(frame: pd.DataFrame, field: str) -> dict[str, Numbers]:
    return {
        str(label): {
            "trades": len(group),
            "gross_bp_per_trade": float(group["gross_bp"].mean()),
            "net_bp_per_trade": float(group["net_bp"].mean()),
            "net_total_bp": float(group["net_bp"].sum()),
        }
        for label, group in frame.groupby(field)
    }


def _execution(
    sim: cards.Simulation, market: pnl.Market, slate: Mapping[pnl.Entry, events.EventEntry]
) -> tuple[Numbers, pd.Series]:
    prepared = diagnostics.execution_summary(sim, market)
    inventory = pd.Series(0.0, index=sim.daily.index)
    fnd_exits = late_marks = 0
    group_holds = []
    for fill in sim.fills:
        trade = fill.trade
        entry, exit_day = trade.entry.entry_day, trade.exit
        all_legs = (*trade.cash_legs, *trade.futures)
        inventory.loc[entry:exit_day] += 1 + sum(leg.share for leg in all_legs)
        group_holds.append(len(fill.daily) - 1)
        if slate[trade.entry].repo_gap:
            fnd_exits += int(exit_day >= slate[trade.entry].event_day)
        for leg in trade.futures:
            future = market.futures_marks[leg.name]
            first = future.loc[
                entry, "next_mark_at" if future.loc[entry, "roll_out"] else "mark_at"
            ]
            last = future.loc[exit_day, "mark_at"]
            times = pd.DatetimeIndex([first, last]).tz_convert(windows.NY)
            late_marks += int(((times.hour != 15) | (times.minute < 30)).sum())
    return prepared | {
        "futures_endpoint_marks_before_15_30": late_marks,
        "exits_on_or_after_fnd": fnd_exits,
        "mean_hold_sessions": float(np.mean(group_holds)) if group_holds else 0.0,
        "active_days": int(inventory.gt(0).sum()),
        "max_gross_dv01_usd": float(inventory.max()) * pnl.DV01_USD,
    }, inventory.gt(0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Outcome:
    """Aggregate card evidence, with decision and diagnostic fields."""

    metrics: Numbers
    gates: dict[str, bool]
    by_year: dict[str, Numbers]
    groups: dict[str, Numbers]
    repo_gap: dict[str, Numbers]
    concentration: Numbers
    book_metrics: Numbers
    book_checks: dict[str, bool]
    execution: Numbers
    exposure: Numbers
    impulse: dict[str, list[Numbers]]
    skipped: dict[str, int]
    fallback: dict[str, int]
    status: str
    underpowered: bool


def _score(inputs: Inputs, ref: Benchmark, candidate: str, plan: cards.Plan) -> Outcome:
    market = inputs.market
    slate = {item.entry: item for item in inputs.slates[candidate].entries}
    carry = inputs.carry if candidate == CANDIDATES[0] else pnl.GC
    shifted = cards.delayed_plan(market, plan)
    sim = cards.simulate(market, plan, carry)
    delay = cards.simulate(market, shifted, carry)
    capped = cards.simulate(market, _cap(plan), carry)
    stress = cards.simulate(market, plan, replace(carry, add_sofr_bp=10))
    daily_stress = stress.daily["gross_bp"] - 2 * sim.daily["cost_bp"]
    baseline = cards.score(sim, delay, capped)
    year = pd.DatetimeIndex(sim.daily.index).year
    by_year = diagnostics.regime_table(sim)
    grouped = sim.trades.assign(
        cohort=[slate[fill.trade.entry].cohort for fill in sim.fills],
        repo_gap=[slate[fill.trade.entry].repo_gap for fill in sim.fills],
    )
    n, n_dev = len(grouped), len(sim.daily)
    for label in map(str, YEARS):
        rows = grouped.loc[pd.to_datetime(grouped["entry"]).dt.year.eq(int(label))]
        by_year[label].update(
            diagnostics.finite(
                {
                    "trades": len(rows),
                    "gross_bp_per_trade": float(rows["gross_bp"].mean()),
                    "net_bp_per_trade": float(rows["net_bp"].mean()),
                    "stress_net_total_bp": float(daily_stress.loc[year == int(label)].sum()),
                }
            )
        )
    metrics = baseline.metrics | {
        "eligible_decisions": len(slate),
        "net_bp_per_eligible": float(sim.daily["net_bp"].sum()) / len(slate) if slate else np.nan,
        "gross_bp_per_eligible": float(sim.daily["gross_bp"].sum()) / len(slate)
        if slate
        else np.nan,
        "event_dates": len({slate[fill.trade.entry].event_day for fill in sim.fills}),
        "positive_years": sum(by_year[str(y)]["net_total_bp"] > 0 for y in YEARS),
        "stress_net_daily_bp": float(daily_stress.mean()),
        "stress_net_bp_per_trade": float(daily_stress.sum()) / n if n else np.nan,
        "survey_spread_stress_daily_bp": baseline.metrics["stress_net_daily_bp"],
        "survey_spread_stress_unpriced_days": baseline.metrics["stress_unpriced_days"],
        "sharpe_annual": (
            float(sim.daily["net_bp"].mean() / sim.daily["net_bp"].std() * sqrt(252))
            if n
            else np.nan
        ),
        "projected_validation_mde_daily_bp": (
            2 * baseline.metrics["net_floor_se_bp"] * sqrt(n_dev / (2 * 252))
        ),
    }
    del metrics["stress_unpriced_days"]
    if "/S1/" in candidate:
        metrics["holm_secondary_p"] = metrics["p_one_sided"]
    gates = baseline.gates | {
        "regime": metrics["positive_years"] >= 2 and metrics["net_ex_march_april_2020_bp"] > 0,
        "stressed_cost": metrics["stress_net_daily_bp"] > 0,
        "at_least_100_trades": n >= 100,
    }
    execution, active = _execution(sim, market, slate)
    book_metrics, book_checks = _book(sim, ref, active)
    failures = {key for key, passed in gates.items() if not passed}
    if "/S1/" in candidate:
        status = "Secondary"
    elif not failures:
        status = "Development pass, pending Claude review"
    elif failures == {"net_and_t"} and all(book_checks.values()):
        status = "Sleeve candidate for Claude review"
    else:
        status = "Rejected at L0"
    cohorts = _group_trades(grouped, "cohort")
    if candidate.startswith("CTDRICH-1/"):
        cohorts = {root: cohorts.get(root, {"trades": 0}) for root in basis.ROOTS}
    return Outcome(
        metrics=diagnostics.finite(metrics),
        gates={key: bool(passed) for key, passed in gates.items()},
        by_year=by_year,
        groups=cohorts,
        repo_gap=_group_trades(grouped.loc[grouped["repo_gap"].ne("")], "repo_gap"),
        concentration=diagnostics.concentration(sim),
        book_metrics=diagnostics.finite(book_metrics),
        book_checks=book_checks,
        execution=execution,
        exposure=diagnostics.level_slope(sim, market, ref.yields),
        impulse=diagnostics.impulse_paths(sim, market, carry),
        skipped=dict(Counter(inputs.slates[candidate].skips) + Counter(plan.skipped)),
        fallback=dict(Counter(fill.trade.fallback for fill in sim.fills if fill.trade.fallback)),
        status=status,
        underpowered=n < 100,
    )


def _results_markdown(candidate: str, out: Outcome) -> str:
    m, b, e = out.metrics, out.book_metrics, out.execution

    def check(key: str) -> str:
        return "Pass" if out.gates[key] else "Fail"

    checks = _table(
        ("Gate", "Development result", "Check"),
        [
            (
                "Positive net and t ≥ 2",
                f"{_number(m.get('net_daily_bp'))} bp/day, t {_number(m.get('net_daily_t'))}",
                check("net_and_t"),
            ),
            (
                "Two positive years and positive outside March and April 2020",
                f"Positive years {m['positive_years']}/3, "
                f"{_number(m['net_ex_march_april_2020_bp'])} bp outside",
                check("regime"),
            ),
            (
                "Gross at least three times round trip",
                f"{_number(m.get('gross_bp_per_trade'))} bp/trade gross, "
                f"{_number(m.get('gross_over_round_trip'))} times cost",
                check("gross_cost"),
            ),
            (
                "Positive delay and first session ≤ 50%",
                f"{_number(m.get('shifted_gross_bp_per_trade'))}"
                f" bp/trade delayed ({m['shifted_trades']} fills), "
                f"share {_number(m.get('session_1_gross_share'))}",
                check("delay_and_session_one"),
            ),
            (
                "Positive stressed net",
                f"{_number(m.get('stress_net_bp_per_trade'))} bp/trade",
                check("stressed_cost"),
            ),
            ("At least 100 trades", str(m["trades"]), check("at_least_100_trades")),
        ],
    )
    years = _table(
        ("Year", "Entries", "Gross bp/trade", "Net bp/trade", "Net bp by mark date", "Daily t"),
        [
            (
                str(year),
                str(v["trades"]),
                _number(v.get("gross_bp_per_trade")),
                _number(v.get("net_bp_per_trade")),
                _number(v.get("net_total_bp")),
                _number(v.get("net_daily_t")),
            )
            for year in YEARS
            if (v := out.by_year[str(year)])
        ],
    )
    cohorts = _table(
        ("Root, tenor or repo gap", "Fills", "Gross bp/trade", "Net bp/trade"),
        [
            (
                label,
                str(v["trades"]),
                _number(v.get("gross_bp_per_trade")),
                _number(v.get("net_bp_per_trade")),
            )
            for label, v in (out.groups | out.repo_gap).items()
        ],
    )
    book = _table(
        ("Book development check", "Result", "Check"),
        [
            (label, _number(b.get(metric)), "Pass" if out.book_checks[key] else "Fail")
            for label, metric, key in (
                ("Positive daily net", "net_daily_bp", "positive_dev_net"),
                ("Floored t ≥ 1", "net_daily_t", "dev_t_at_least_one"),
                (
                    "Positive daily net without best five days",
                    "net_without_best5_daily_bp",
                    "positive_dev_without_best_five",
                ),
                ("Largest year share ≤ 0.40", "largest_year_share", "dev_year_share_at_most_40pct"),
                ("Absolute EOM-1 correlation < 0.30", "eom_correlation", "abs_eom_corr_below_0_30"),
            )
        ],
    )
    skips = ", ".join(f"{reason} ({count})" for reason, count in sorted(out.skipped.items()))
    power = " Underpowered." if out.underpowered else ""
    first_share = m.get("session_1_gross_share")
    reversal = (
        " Gross gave back part of the first session's gain over the rest of the hold."
        if first_share is not None and first_share > 1
        else ""
    )
    return (
        f"### {candidate}\n\n"
        f"**{out.status}.**{power} Gross {_number(m.get('gross_bp_per_eligible'))} and net "
        f"**{_number(m.get('net_bp_per_eligible'))} bp per eligible decision**, including "
        f"unfilled orders. Net was {_number(m.get('net_bp_per_trade'))} bp per fill. "
        f"{m['trades']} of {m['eligible_decisions']} instructions filled across {m['event_dates']} "
        f"notice or issue dates. Gross daily t was {_number(m.get('gross_daily_t'))}. "
        f"Annualised daily Sharpe was {_number(m.get('sharpe_annual'))}.{reversal}\n\n{checks}"
        f"\n\n{years}"
        f"\n\n{cohorts}\n\n{book}\n\n"
        f"EOM-1 correlation uses {b['eom_days']} dates. It was "
        f"{_number(b.get('eom_both_active_correlation'))} on "
        f"{b['eom_both_active_days']} joint active days and "
        f"{_number(b.get('eom_high_vol_correlation'))} on {b['eom_high_vol_days']} large "
        f"ZN move days. Validation checks were deferred. "
        f"The projected validation MDE is {_number(m.get('projected_validation_mde_daily_bp'))} "
        f"bp/day. The capped ledger had {m['capped_trades']} fills and t "
        f"{_number(m.get('capped_daily_net_t'))}. "
        f"Level and slope betas were {_number(out.exposure.get('mean_beta_level'))} and "
        f"{_number(out.exposure.get('mean_beta_slope'))}. Level-residual daily t was "
        f"{_number(out.exposure.get('net_ex_level_daily_t'))}. "
        f"Net without the best 1% of trades was "
        f"{_number(out.concentration.get('net_bp_per_trade_without_top_1pct'))} bp/trade.\n\n"
        f"There were {e['fallbacks']} hedge fallbacks, {e['deferred_exits']} deferred exits and "
        f"{e['forced_exits']} forced exits. {e['exits_on_or_after_fnd']} delivery exits fell on or "
        f"after FND. {e['futures_endpoint_marks_before_15_30']} futures endpoints used a close "
        f"before 15:30. SOMA fees applied to {e['soma_charged_short_legs']} of "
        f"{e['short_legs']} cash shorts.\n\n"
        f"Skips included {skips}.\n"
    )


def _plot(outcomes: Mapping[str, Outcome]) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout="constrained", sharex=True)
    for ax, candidate in zip(axes, CANDIDATES[::2], strict=True):
        groups = outcomes[candidate].impulse
        for group, color in (
            ("2016-18", "#92502b"),
            ("2019-21", "#00847e"),
            ("development", "#2b385c"),
        ):
            values = pd.DataFrame(groups[group])
            if values.empty:
                continue
            rows = values.loc[values["trades"].ge(2)]
            label = {"2016-18": "2018", "2019-21": "2019 and 2020"}.get(group, "All")
            ax.plot(rows["session"], rows["mean_gross_bp"], label=label, color=color)
            if group == "development":
                ax.fill_between(
                    rows["session"],
                    rows["lower_95_bp"],
                    rows["upper_95_bp"],
                    color=color,
                    alpha=0.15,
                )
        ax.axhline(0, color="0.7", lw=0.7)
        ax.axvline(0, color="0.7", lw=0.7)
        ax.set(
            title=candidate.split("/")[0],
            xlabel="Cash sessions from entry",
            ylabel="Cumulative gross (yield bp per trade)",
        )
    axes[1].legend(frameon=False)
    figure.savefig(HERE / "impulse.png", dpi=160)
    plt.close(figure)


def _trials(outcomes: Mapping[str, Outcome], code: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for candidate, outcome in outcomes.items():
        m = outcome.metrics
        base: dict[str, object] = {
            "candidate_id": candidate,
            "run_id": RUN_ID,
            "sample": SAMPLE,
            "cost_id": COST_ID,
            "code": code,
            "note": outcome.status,
        }
        for key, value, n_obs in _trial_metrics(outcome):
            rows.append(
                base
                | {
                    "metric": key,
                    "value": value,
                    "unit": _unit(key, value),
                    "n_obs": n_obs,
                    "status": "ok",
                }
            )
        gates = outcome.gates | {"all_pass": all(outcome.gates.values())}
        for group, checks in (("gate", gates), ("book", outcome.book_checks)):
            rows.extend(
                base
                | {
                    "metric": f"{group}_{name}",
                    "value": int(ok),
                    "unit": "pass",
                    "n_obs": m["sessions"],
                    "status": "ok" if ok else "failed",
                }
                for name, ok in checks.items()
            )
    return rows


def _trial_metrics(outcome: Outcome) -> list[tuple[str, float | int, int]]:
    m = outcome.metrics
    days, fills = int(m["sessions"]), int(m["trades"])
    return (
        [
            (
                key,
                value,
                int(m["eligible_decisions"])
                if "eligible" in key
                else days
                if "_daily" in key or "sharpe" in key
                else fills,
            )
            for key, value in m.items()
        ]
        + [
            (
                f"book_{key}",
                value,
                int(outcome.book_metrics.get(key.replace("_correlation", "_days"), days))
                if key.endswith("_correlation")
                else days,
            )
            for key, value in outcome.book_metrics.items()
        ]
        + [
            (
                f"year_{year}_{key}",
                value,
                int(row["trades"] if "_per_trade" in key else row["days"]),
            )
            for year in map(str, YEARS)
            for row in (outcome.by_year[year],)
            for key, value in row.items()
        ]
    )


def _unit(name: str, value: float | int) -> str:
    if "_bp" in name:
        return "bp"
    if name.endswith("_t"):
        return "t"
    if name.endswith("_correlation"):
        return "corr"
    if name.endswith("_share"):
        return "share"
    return "count" if isinstance(value, int) else "ratio"


def main() -> None:
    """Freeze orders, publish their aggregate costs, and score the development ledger."""
    inputs = load_inputs()
    plans = {
        candidate: cards.plan_entries(inputs.market, (item.entry for item in slate.entries))
        for candidate, slate in inputs.slates.items()
    }
    costs = {name: _round_trips(inputs.slates[name], plan) for name, plan in plans.items()}
    report = report_costs(costs)
    ref = _reference(inputs)
    outcomes = {name: _score(inputs, ref, name, plan) for name, plan in plans.items()}
    sources = (
        Path(__file__),
        *(
            Path(m.__file__)
            for m in (cards, curve, dated, diagnostics, events, financing, marks, pnl)
        ),
        REPO_ROOT / "src/ustalpha/screen/reference.py",
    )
    code = code_hash(sources)
    result = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [day.isoformat() for day in windows.resolve_range(SAMPLE)],
        "cost_id": COST_ID,
        "code": code,
        "coverage": inputs.coverage | {"eom_proxy_roll_gaps": ref.roll_gaps},
        "round_trips_before_returns": costs,
        "validation": "unread",
        "cards": {name: asdict(value) for name, value in outcomes.items()},
    }
    (HERE / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (HERE / "trials.jsonl").write_text(dumps_rows(_trials(outcomes, code)), encoding="utf-8")
    _plot(outcomes)
    sections = "\n".join(_results_markdown(name, out) for name, out in outcomes.items())
    REPORT.write_text(
        report
        + "\n\n## Results\n\n"
        + sections
        + "\n## Impulse paths\n\nBands show 95% Newey-West intervals by entry date. "
        "The pre- and post-trade paths use the same legs where they have usable marks. "
        "The number of trades can change at each offset. The JSON gives those counts.\n\n"
        "![Aggregate H1 gross impulse paths](impulse.png)\n\n"
        "## Doubts\n\n"
        "FedInvest EOD is a valuation proxy. The snapshot clock and executable prices may differ. "
        "SOMA fees cover disclosed lending and can miss private repo specials. "
        "[FedInvest audit](../../../../data_reports/fedinvest.md)\n\n"
        "The basis survey cannot confirm the CUSIP ultimately delivered. "
        "TWE is outside basis v1 coverage. Z3N had no usable front delivery survey at entry "
        "and has no desk-v1 futures fit. "
        "Shared roll dates reduce independent observations for CTDRICH-1. "
        "[Basis audit](../../../../data_reports/basis.md)\n\n"
        "The old-issue hedge can become a single future when a duration bracket is unavailable. "
        "OLDOTR's issue-date secondary survived cost stress, with weak daily t and returns "
        "concentrated in its best days. This run used the development window only.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
