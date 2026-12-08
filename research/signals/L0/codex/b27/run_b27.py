"""Run the frozen batch 27 TURN-1 screen against the local read-only research data."""

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final, Literal, TypedDict, cast

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ustalpha.book.ledger import year_share
from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.windows import NY, window
from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.funding import RATES_DIR, reference_rates
from ustalpha.data.stir_strip import INDEX_POINTS_PER_BP, read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen.engine import LegMarks
from ustalpha.screen.marks import treasury_marks
from ustalpha.screen.reference import eom1_on_marks
from ustalpha.screen.verdict import BOOK_STREAMS, EOM1_SLEEVE, booked_on_exit, code_hash
from ustalpha.screen.windows import HOLDOUT_START, Sample, check_day
from ustalpha.studies import turn1 as study

matplotlib.use("Agg")

OUT = Path(__file__).resolve().parent
REPORT = OUT / "REPORT.md"
ROUND_TRIPS = "<!-- Order-date cost schedule -->"
SCREEN = "<!-- Screen results -->"
RUN_ID = "codex-r0-20261208"
COST_ID = "tick-v1"
DEVELOPMENT_END = window("development").end
INITIAL_END = window("validation").end
RECENT_END = window("recent").end
BODY_DV01_USD = 3000.0

type Rule = Literal["H1", "S1", "S2"]
type Metric = float | int | None

RULES: Final[dict[Rule, str]] = {
    "H1": "TURN-1/H1/qe",
    "S1": "TURN-1/S1/all",
    "S2": "TURN-1/S2/ye",
}
PNL_COLUMNS = ("gross_bp", "cost_bp", "net_bp", "stress_net_bp")
_GATE_LABELS: Final = {
    "pooled_premium_t_ge_2": "Pooled premium t at least 2.0",
    "development_premium_positive": "Positive development premium",
    "validation_premium_positive": "Positive validation premium",
    "development_net_positive": "Positive development net",
    "validation_net_positive": "Positive validation net",
    "regime_two_years": "Positive net in at least two development years",
    "regime_ex_march_april_2020": "Positive development net outside March-April 2020",
    "gross_ge_3x_round_trip": "Gross per trade at least three round trips",
    "delay_keeps_positive_gross": "Positive gross with a one-session entry delay",
    "first_session_share_le_half": "First session contributes at most half of gross",
    "stress_positive": "Positive net at tick-1.5",
    "daily_net_t_ge_2": "Floored daily net t at least 2.0",
    "recent_premium_positive": "Positive recent premium",
    "recent_net_positive": "Positive recent net",
    "development_ex_best_five_positive": "Development net positive outside the five best days",
    "validation_ex_best_five_positive": "Validation net positive outside the five best days",
    "development_year_share_within_cap": "Top year at most 40% of development net",
    "validation_year_share_within_cap": "Top year at most 60% of validation net",
    "both_eom_absolute_correlations_lt_0_3": "Both absolute EOM-1 correlations below 0.30",
    "development_floored_daily_t_ge_1": "Floored development daily net t at least 1.0",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class _Turn:
    month: date
    entry: date | None
    state: str
    base: study.TradePlan | None = None
    delayed: study.TradePlan | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Plan:
    rule: Rule
    sample: Sample
    sessions: tuple[date, ...]
    turns: tuple[_Turn, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Outcomes:
    plan: _Plan
    events: pd.DataFrame
    daily: pd.DataFrame
    impulse: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class _Reference:
    daily: pd.DataFrame
    booked: pd.Series


class _EventRow(TypedDict):
    month: date
    entry: date | None
    exit: date | None
    state: str
    fomc: bool | None
    implied_fly_bp: Metric
    realised_fly_bp: Metric
    premium_bp: Metric
    gross_bp: float
    cost_bp: float
    net_bp: float
    stress_net_bp: float
    session_one_gross_bp: float
    delay_gross_bp: float
    delay_filled: bool


class _Concentration(TypedDict):
    daily_net_t_floored: Metric
    daily_net_mean_bp: Metric
    daily_net_ex_best_five_mean_bp: Metric
    net_best_day_share: Metric
    net_best_event_share: Metric
    net_ex_best_1pct_events_sum_bp: Metric
    peak_simultaneous_trades: int
    top_year_share: Metric
    leave_one_year_out_net_bp: dict[str, float]


class _SampleRecord(TypedDict):
    candidate_id: str
    sample: Sample
    n_sessions: int
    summary: dict[str, Metric]
    by_year: dict[str, dict[str, Metric]]
    by_fomc: dict[str, dict[str, Metric]]
    concentration: _Concentration
    book_and_exposures: dict[str, Metric]
    development_gates: dict[str, bool]
    events: list[_EventRow]


class _BookChecks(TypedDict):
    development_eom_mtm_abs_lt_0_3: bool
    cash_lane_owner_review_flag: bool
    pooled_eom: dict[str, Metric]
    book_v1_checks: dict[str, bool]


class _Results(TypedDict):
    run_id: str
    cost_id: str
    code_sha256: str
    body_dv01_usd: float
    market_sealed_from: str
    recent_read: bool
    verdict: str
    pooled_h1_premium: dict[str, Metric]
    initial_h1_gates: dict[str, bool]
    recent_h1_gates: dict[str, bool]
    book: _BookChecks
    samples: list[_SampleRecord]


class _TrialRow(TypedDict):
    candidate_id: str
    run_id: str
    sample: Sample
    metric: str
    value: float
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def _read_fixings(start: date, end: date) -> pd.DataFrame:
    """Read bounded effective dates. Replay applies the separate NY Fed publication cut."""
    check_day(end, "NY Fed effective date")
    parts = [
        reference_rates(("SOFR",), start, end, root=RATES_DIR / f"year={year}")
        for year in range(start.year, end.year + 1)
    ]
    return pd.concat(parts, ignore_index=True)


def _publication_cut(through: date) -> pd.Timestamp:
    return pd.Timestamp(through + timedelta(days=1), tz=NY).tz_convert("UTC")


def _read_statements(through: date) -> set[date]:
    frame = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv", usecols=["date", "kind"])
    include = frame["kind"].isin(("statement", "unscheduled_statement"))
    return {d for d in map(date.fromisoformat, frame.loc[include, "date"]) if d <= through}


def _plan_turn(
    strip: pd.DataFrame, month: date, sessions: tuple[date, ...], through: date
) -> _Turn:
    entry = study.scheduled_entry(month, sessions)
    if entry is None:
        return _Turn(month=month, entry=None, state="outside sample or insufficient listed lead")
    legs = study.known_legs(strip, month, entry, study.decision_time(entry))
    if not legs:
        return _Turn(month=month, entry=entry, state="entry definitions unavailable")
    if legs[1].last_trade_date > through:
        return _Turn(month=month, entry=None, state="expiry outside sample")
    base = study.price_plan(strip, legs, entry)
    if base is None:
        return _Turn(month=month, entry=entry, state="entry settlement missing")
    delayed_entry = sessions[sessions.index(entry) + 1]
    delayed = study.price_plan(strip, legs, delayed_entry)
    return _Turn(month=month, entry=entry, state="filled", base=base, delayed=delayed)


def _plan_sample(strip: pd.DataFrame, rule: Rule, sample: Sample) -> _Plan:
    bounds = window(sample)
    start = max(study.LISTING, bounds.start)
    sessions = study.settlement_sessions(start, bounds.end)
    months = pd.date_range(start.replace(day=1), bounds.end, freq="MS").date
    turns = tuple(
        _plan_turn(strip, month, sessions, bounds.end)
        for month in months
        if rule == "S1" or (rule == "H1" and month.month % 3 == 0) or month.month == 12
    )
    return _Plan(rule=rule, sample=sample, sessions=sessions, turns=turns)


def _needed_months(plans: Sequence[_Plan], through: date) -> list[date]:
    return sorted(
        {
            leg
            for plan in plans
            for turn in plan.turns
            if turn.entry is not None
            for leg in study.delivery_months(turn.month)
            if study.delivery_months(leg)[2] - timedelta(days=1) <= through
        }
    )


def _cost_table(plans: Sequence[_Plan]) -> str:
    lines = [
        "| Rule | Sample | Orders | Flies | Min bp | Mean bp | Max bp | Mean USD | Stress bp |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for plan in plans:
        filled = [turn.base for turn in plan.turns if turn.base is not None]
        rt = [trade.round_trip_bp for trade in filled]
        stress = [trade.stress_round_trip_bp for trade in filled]
        mean_rt = _average(rt)
        usd = mean_rt * BODY_DV01_USD if mean_rt is not None else None
        lines.append(
            f"| {plan.rule} | {plan.sample} | {6 * len(filled)} | {len(filled)} | "
            f"{_fmt(min(rt, default=None), 4)} | {_fmt(mean_rt, 4)} | "
            f"{_fmt(max(rt, default=None), 4)} | {_fmt(usd, 2)} | {_fmt(_average(stress), 4)} |"
        )
    return "\n".join(lines)


def _write_report(rulings: str, plans: Sequence[_Plan], findings: str = "") -> None:
    REPORT.write_text(
        f"{rulings}{ROUND_TRIPS}\n\n{_cost_table(plans)}\n\n{SCREEN}\n{findings}",
        encoding="utf-8",
    )


def _impulse_path(
    strip: pd.DataFrame, plan: study.TradePlan, sessions: tuple[date, ...], pnl: pd.DataFrame
) -> pd.Series:
    """Gross cumulative bp from five sessions before entry, with P&L flat after expiry."""
    start = sessions.index(plan.entry)
    before = sessions[max(start - 5, 0) : start]
    changes = []
    for order in plan.orders:
        marks = strip.xs(order.leg.key, level="contract_key")["settle_px"]
        changes.append(
            (marks.reindex(before) - marks.loc[plan.entry])
            * (order.leg.weight / INDEX_POINTS_PER_BP)
        )
    old = pd.concat(changes, axis=1).sum(axis=1, min_count=len(changes))
    offsets = pd.RangeIndex(-len(before), len(pnl), name="session_from_entry")
    path = cast("pd.Series[float]", pd.concat([old, pnl["gross_bp"].cumsum()]))
    return path.set_axis(offsets)


def _replay(
    plan: _Plan,
    strip: pd.DataFrame,
    realised: Mapping[date, float],
    statements: set[date],
    through: date,
) -> _Outcomes:
    daily = pd.DataFrame(
        0.0, index=pd.Index(plan.sessions, name="session_date"), columns=list(PNL_COLUMNS)
    )
    daily["n_active"] = 0
    trades: list[dict[str, object]] = []
    impulses: dict[date, pd.Series] = {}
    for turn in plan.turns:
        legs = study.delivery_months(turn.month)
        real = (
            study.fly_bp([realised[leg] for leg in legs])
            if all(leg in realised for leg in legs)
            else None
        )
        row: dict[str, object] = {
            "month": turn.month,
            "entry": turn.entry,
            "state": turn.state,
            "exit": None,
            "fomc": study.fomc_flag(turn.month, statements, through),
            "implied_fly_bp": None,
            "realised_fly_bp": real,
            "premium_bp": None,
            **dict.fromkeys(PNL_COLUMNS, 0.0),
            "session_one_gross_bp": 0.0,
            "delay_gross_bp": 0.0,
            "delay_filled": turn.delayed is not None,
        }
        if (trade := turn.base) is not None:
            pnl = study.settlement_pnl(strip, trade, plan.sessions)
            daily.loc[pnl.index, list(PNL_COLUMNS)] += pnl
            daily.loc[pnl.index, "n_active"] += 1
            implied = study.implied_fly_bp(strip, trade)
            row.update(
                cast("dict[str, float]", pnl.sum().to_dict()),
                exit=trade.exit,
                implied_fly_bp=implied,
                premium_bp=None if real is None else implied - real,
                session_one_gross_bp=float(pnl["gross_bp"].iloc[1]),
            )
            if turn.delayed is not None:
                delayed = study.settlement_pnl(strip, turn.delayed, plan.sessions)
                row["delay_gross_bp"] = float(delayed["gross_bp"].sum())
            if plan.rule == "H1":
                impulses[turn.month] = _impulse_path(strip, trade, plan.sessions, pnl)
        trades.append(row)
    events = pd.DataFrame(trades).set_index("month")
    if not np.allclose(
        daily[list(PNL_COLUMNS)].sum(), events[list(PNL_COLUMNS)].sum(), atol=1e-9, rtol=0
    ):
        msg = f"{RULES[plan.rule]} daily and event P&L failed reconciliation in {plan.sample}"
        raise ValueError(msg)
    return _Outcomes(plan=plan, events=events, daily=daily, impulse=pd.DataFrame(impulses))


def _average(values: Sequence[float] | pd.Series) -> float | None:
    return float(np.mean(values)) if len(values) else None


def _divide(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def _finite(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _mean_test(values: pd.Series) -> dict[str, Metric]:
    x = values.dropna().astype(float)
    n = len(x)
    mean = _average(x)
    sd = _finite(float(x.std(ddof=1)))
    se = sd / math.sqrt(n) if sd is not None else None
    return {
        "n": n,
        "mean_bp": mean,
        "sd_bp": sd,
        "t": _divide(mean, se) if mean is not None and se is not None else None,
        "mde_bp": 2 * se if se is not None else None,
    }


def _event_summary(events: pd.DataFrame) -> dict[str, Metric]:
    eligible = events.loc[events["entry"].notna()]
    traded = eligible.loc[eligible["exit"].notna()]
    premium = eligible["premium_bp"].dropna()
    paired = eligible.loc[premium.index]
    gross = float(eligible["gross_bp"].sum())
    net = float(eligible["net_bp"].sum())
    costs = float(eligible["cost_bp"].sum())
    first = float(eligible["session_one_gross_bp"].sum())
    return {
        "n_scheduled": len(events),
        "n_eligible": len(eligible),
        "n_filled": len(traded),
        "n_delayed_filled": int(eligible["delay_filled"].sum()),
        "n_premium": len(premium),
        "implied_paired_bp": _average(paired["implied_fly_bp"]),
        "realised_paired_bp": _average(paired["realised_fly_bp"]),
        "premium_mean_bp": _average(premium),
        "premium_t": _mean_test(premium)["t"],
        "gross_bp_per_event": _divide(gross, len(eligible)),
        "net_bp_per_event": _divide(net, len(eligible)),
        "net_bp_per_trade": _divide(net, len(traded)),
        "net_sum_bp": net,
        "gross_t_per_event": _mean_test(eligible["gross_bp"])["t"],
        "gross_bp_per_trade": _divide(gross, len(traded)),
        "round_trip_bp": _divide(costs, len(traded)),
        "gross_over_round_trip": _divide(gross, costs),
        "delay_gross_bp_per_event": _divide(float(eligible["delay_gross_bp"].sum()), len(eligible)),
        "session_one_gross_share": _divide(first, gross) if gross > 0 else None,
        "stressed_net_bp_per_event": _average(eligible["stress_net_bp"]),
    }


def _by_fomc(events: pd.DataFrame) -> dict[str, dict[str, Metric]]:
    total = float(events["net_bp"].sum())
    groups = {
        "Flagged": events["fomc"].eq(True),
        "Unflagged": events["fomc"].eq(False),
        "Undetermined": events["fomc"].isna(),
    }
    return {
        label: {
            **_event_summary(events.loc[keep]),
            "share_of_net": _divide(float(events.loc[keep, "net_bp"].sum()), total),
        }
        for label, keep in groups.items()
    }


def _by_year(events: pd.DataFrame) -> dict[str, dict[str, Metric]]:
    return {
        str(year): _event_summary(rows)
        for year, rows in events.groupby(pd.DatetimeIndex(events.index).year)
    }


def _concentration(outcome: _Outcomes) -> _Concentration:
    events = outcome.events.loc[outcome.events["exit"].notna(), "net_bp"]
    daily = outcome.daily["net_bp"]
    total = float(daily.sum())
    threshold = total if total > 0 else 0.0
    top_year, _ = year_share(daily)
    day_year = pd.DatetimeIndex(daily.index).year
    trim_events = math.ceil(0.01 * len(events))
    return {
        "daily_net_t_floored": _finite(se_floor(daily).t),
        "daily_net_mean_bp": _average(daily),
        "daily_net_ex_best_five_mean_bp": _average(daily.sort_values().iloc[:-5]),
        "net_best_day_share": _divide(float(daily.max()), threshold),
        "net_best_event_share": _divide(float(events.max()), threshold) if len(events) else None,
        "net_ex_best_1pct_events_sum_bp": float(events.sort_values().iloc[:-trim_events].sum()),
        "peak_simultaneous_trades": int(outcome.daily["n_active"].max()),
        "top_year_share": _finite(top_year),
        "leave_one_year_out_net_bp": {
            str(year): float(daily.loc[day_year != year].sum()) for year in sorted(set(day_year))
        },
    }


def _positive(value: Metric) -> bool:
    return value is not None and value > 0


def _development_gates(outcome: _Outcomes, summary: Mapping[str, Metric]) -> dict[str, bool]:
    net = outcome.daily["net_bp"]
    dates = pd.DatetimeIndex(net.index)
    spring = (dates.year == 2020) & dates.month.isin((3, 4))
    by_year_net = net.groupby(dates.year).sum()
    multiple = summary["gross_over_round_trip"]
    share = summary["session_one_gross_share"]
    return {
        "regime_two_years": int((by_year_net > 0).sum()) >= 2,
        "regime_ex_march_april_2020": float(net.loc[~spring].sum()) > 0,
        "gross_ge_3x_round_trip": multiple is not None and multiple >= 3.0,
        "delay_keeps_positive_gross": _positive(summary["delay_gross_bp_per_event"]),
        "first_session_share_le_half": share is not None and share <= 0.50,
        "stress_positive": _positive(summary["stressed_net_bp_per_event"]),
    }


def _read_reference() -> _Reference:
    ref = treasury_marks(("ZN", "ZT"), start=study.LISTING, end=INITIAL_END, sample="validation")
    zn = ref.loc[ref["root"].eq("ZN")]
    own_cost = desk_cost.load()["ZN"].order_cost_bp(desk_cost.DECISION_K)
    marks = LegMarks(
        session_date=tuple(zn["session_date"]),
        mark_ns=np.asarray(pd.DatetimeIndex(zn["available_at"]).as_unit("ns").asi8, dtype=np.int64),
        long_ret_bp=zn["long_ret_bp"].to_numpy(dtype=float),
        roll_fraction=zn["roll_out"].to_numpy(dtype=float),
        order_cost_bp=np.full(len(zn), own_cost),
    )
    eom = pd.concat(
        [
            eom1_on_marks(marks, sample=sample).daily[["net_bp", "active"]]
            for sample in ("development", "validation")
        ]
    ).rename(columns={"net_bp": "eom_bp", "active": "eom_active"})
    if ref.duplicated(["session_date", "root"]).any():
        msg = "duplicate Treasury reference marks"
        raise ValueError(msg)
    rates = ref.pivot_table(index="session_date", columns="root", values="dy_bp")
    signals = rates.assign(level_bp=rates["ZN"], slope_bp=rates["ZN"] - rates["ZT"])
    book = (
        pd.read_parquet(
            BOOK_STREAMS,
            columns=["session_date", "net_bp"],
            filters=[
                ("sleeve", "=", EOM1_SLEEVE),
                ("session_date", ">=", study.LISTING),
                ("session_date", "<=", INITIAL_END),
            ],
        )
        if BOOK_STREAMS.is_file()
        else pd.DataFrame(columns=["session_date", "net_bp"])
    )
    return _Reference(
        daily=eom.join(signals[["level_bp", "slope_bp"]], how="outer"),
        booked=book.set_index("session_date")["net_bp"].rename("eom_book_bp"),
    )


def _corr(pairs: pd.DataFrame, other: str, min_obs: int) -> tuple[float | None, int]:
    clean = pairs[["net_bp", other]].dropna()
    if len(clean) < min_obs or clean.std().eq(0).any():
        return None, len(clean)
    return _finite(float(clean["net_bp"].corr(clean[other]))), len(clean)


def _book_comparison(outcomes: Sequence[_Outcomes], ref: _Reference) -> dict[str, Metric]:
    daily = pd.concat([outcome.daily for outcome in outcomes]).join(ref.daily, how="inner")
    booked = pd.concat(
        [
            booked_on_exit(outcome.events.loc[outcome.events["exit"].notna()], outcome.daily.index)
            for outcome in outcomes
        ]
    ).rename("net_bp")
    r, n = _corr(daily, "eom_bp", 250)
    rb, nb = _corr(pd.concat([booked, ref.booked], axis=1, join="inner"), "eom_book_bp", 250)
    joint = daily.loc[daily["n_active"].gt(0) & daily["eom_active"].eq(True)]
    r_joint, n_joint = _corr(joint, "eom_bp", 3)
    level = daily["level_bp"].dropna().abs()
    extreme = daily.loc[daily["level_bp"].abs().ge(level.quantile(0.95))]
    r_high, n_high = _corr(extreme, "eom_bp", 3)
    return {
        "corr_eom_mtm": r,
        "n_eom_mtm": n,
        "corr_eom_exit_booked": rb,
        "n_eom_exit_booked": nb,
        "corr_eom_joint_active": r_joint,
        "n_eom_joint_active": n_joint,
        "corr_eom_high_vol": r_high,
        "n_eom_high_vol": n_high,
    }


def _exposures(outcome: _Outcomes, ref: _Reference) -> dict[str, Metric]:
    frame = outcome.daily.join(ref.daily[["level_bp", "slope_bp"]], how="inner").dropna()
    y = frame["net_bp"].to_numpy(dtype=float)
    factors = frame[["level_bp", "slope_bp"]].to_numpy(dtype=float)
    x = np.column_stack((np.ones(len(y)), factors))
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank < x.shape[1]:
        return {}
    residual = y - factors[:, 0] * beta[1]
    return {
        "n_exposure": len(y),
        "beta_zn_yield_level": float(beta[1]),
        "beta_zn_minus_zt_yield_slope": float(beta[2]),
        "level_residual_daily_net_bp": float(residual.mean()),
        "level_residual_daily_t": _finite(se_floor(residual).t),
    }


def _first_stage(dev: _Outcomes, val: _Outcomes) -> tuple[dict[str, Metric], dict[str, bool]]:
    dev_stats = _event_summary(dev.events)
    val_stats = _event_summary(val.events)
    pooled = _mean_test(pd.concat([dev.events["premium_bp"], val.events["premium_bp"]]))
    pooled_t = pooled["t"]
    return pooled, {
        "pooled_premium_t_ge_2": pooled_t is not None and pooled_t >= 2.0,
        "development_premium_positive": _positive(dev_stats["premium_mean_bp"]),
        "validation_premium_positive": _positive(val_stats["premium_mean_bp"]),
        "development_net_positive": _positive(dev_stats["net_bp_per_event"]),
        "validation_net_positive": _positive(val_stats["net_bp_per_event"]),
        **_development_gates(dev, dev_stats),
    }


def _book_checks(
    initial: Sequence[_Outcomes], ref: _Reference, gates: Mapping[str, bool]
) -> _BookChecks:
    dev, val = initial
    comparisons = _book_comparison(initial, ref)
    dev_r = _book_comparison((dev,), ref)["corr_eom_mtm"]
    dev_t = se_floor(dev.daily["net_bp"]).t
    other_gates = all(passed for key, passed in gates.items() if key != "pooled_premium_t_ge_2")
    recent_eligible = all(gates.values())
    checks = {}
    for outcome, cap in ((dev, 0.40), (val, 0.60)):
        stats = _concentration(outcome)
        best_year = stats["top_year_share"]
        label = outcome.plan.sample
        checks[f"{label}_net_positive"] = _positive(stats["daily_net_mean_bp"])
        checks[f"{label}_ex_best_five_positive"] = _positive(
            stats["daily_net_ex_best_five_mean_bp"]
        )
        checks[f"{label}_year_share_within_cap"] = best_year is not None and best_year <= cap
    book_r = [comparisons["corr_eom_mtm"], comparisons["corr_eom_exit_booked"]]
    checks["both_eom_absolute_correlations_lt_0_3"] = all(
        value is not None and abs(value) < 0.30 for value in book_r
    )
    checks["development_floored_daily_t_ge_1"] = dev_t >= 1.0
    return {
        "development_eom_mtm_abs_lt_0_3": dev_r is not None and abs(dev_r) < 0.30,
        "cash_lane_owner_review_flag": (
            not recent_eligible
            and other_gates
            and dev_t >= 1.0
            and dev_r is not None
            and abs(dev_r) < 0.30
        ),
        "pooled_eom": comparisons,
        "book_v1_checks": checks,
    }


def _optional_metrics(outcomes: _Outcomes, ref: _Reference) -> dict[str, Metric]:
    return (
        {**_book_comparison((outcomes,), ref), **_exposures(outcomes, ref)}
        if outcomes.plan.sample != "recent"
        else {}
    )


def _event_rows(events: pd.DataFrame) -> list[_EventRow]:
    return [
        cast("_EventRow", {key: None if pd.isna(value) else value for key, value in row.items()})
        for row in events.reset_index().to_dict(orient="records")
    ]


def _outcome_record(outcome: _Outcomes, ref: _Reference) -> _SampleRecord:
    events = outcome.events
    stats = _event_summary(events)
    return {
        "candidate_id": RULES[outcome.plan.rule],
        "sample": outcome.plan.sample,
        "summary": stats,
        "by_year": _by_year(events),
        "by_fomc": _by_fomc(events),
        "concentration": _concentration(outcome),
        "book_and_exposures": _optional_metrics(outcome, ref),
        "development_gates": _development_gates(outcome, stats)
        if outcome.plan.sample == "development"
        else {},
        "events": _event_rows(events),
        "n_sessions": len(outcome.daily),
    }


def _fmt(value: Metric, decimals: int = 3) -> str:
    return "—" if value is None else f"{value:+.{decimals}f}"


def _percent(value: Metric) -> str:
    return "—" if value is None else f"{value:.1%}"


def _gate_table(gates: Mapping[str, bool]) -> str:
    return "\n".join(
        ["| Gate | Result |", "|---|---|"]
        + [
            f"| {_GATE_LABELS[key]} | {'Pass' if outcome else 'Fail'} |"
            for key, outcome in gates.items()
        ]
    )


def _table_row(prefix: str, stats: Mapping[str, Metric]) -> str:
    return (
        f"| {prefix} | {stats['n_filled']}/{stats['n_eligible']} | {stats['n_premium']} | "
        f"{_fmt(stats['implied_paired_bp'])} | {_fmt(stats['realised_paired_bp'])} | "
        f"{_fmt(stats['premium_mean_bp'])} | {_fmt(stats['premium_t'], 2)} | "
        f"{_fmt(stats['gross_bp_per_event'])} | {_fmt(stats['net_bp_per_event'])} | "
        f"{_fmt(stats['net_bp_per_trade'])} | {_fmt(stats['stressed_net_bp_per_event'])} |"
    )


_STATS_HEADER = (
    "| Rule | Sample or year | Trades / eligible | Premium n | Implied | Realised | Premium "
    "| Premium t | Gross/event | Net/event | Net/trade | Stress/event |\n"
    "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
)


def _event_table(records: Sequence[_SampleRecord]) -> str:
    rows = [
        "| Rule | Sample | Month | Implied | Realised | Premium | Gross | Net | FOMC | Status |",
        "|---|---|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for record in records:
        rule = record["candidate_id"].split("/")[1]
        for e in record["events"]:
            flag = "—" if e["fomc"] is None else ("Yes" if e["fomc"] else "No")
            gross, net = (_fmt(e["gross_bp"]), _fmt(e["net_bp"])) if e["entry"] else ("—", "—")
            rows.append(
                f"| {rule} | {record['sample']} | {e['month']:%Y-%m} | "
                f"{_fmt(e['implied_fly_bp'])} | {_fmt(e['realised_fly_bp'])} | "
                f"{_fmt(e['premium_bp'])} | {gross} | {net} | "
                f"{flag} | {e['state']} |"
            )
    return "\n".join(rows)


def _fomc_table(records: Sequence[_SampleRecord]) -> str:
    prefix = [
        "| Rule | Sample | FOMC flag | Trades | Premium n | Premium | Net total | Share of net |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    rows = [
        f"| {r['candidate_id'].split('/')[1]} | {r['sample']} | {group} | {s['n_filled']} | "
        f"{s['n_premium']} | {_fmt(s['premium_mean_bp'])} | {_fmt(s['net_sum_bp'])} | "
        f"{_percent(s['share_of_net'])} |"
        for r in records
        for group, s in r["by_fomc"].items()
        if s["n_eligible"]
    ]
    return "\n".join([*prefix, *rows])


def _diagnostics_table(records: Sequence[_SampleRecord]) -> str:
    lines = [
        "| Rule | Sample | Floored daily t | Gross/RT | Delayed gross/event | First-session share "
        "| Ex-top-five-day mean | Top-year share | Best event share | Ex-best-1% net total |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in records:
        s, c = r["summary"], r["concentration"]
        rule, sample = r["candidate_id"].split("/")[1], r["sample"]
        lines.append(
            f"| {rule} | {sample} | {_fmt(c['daily_net_t_floored'], 2)} "
            f"| {_fmt(s['gross_over_round_trip'], 2)} | {_fmt(s['delay_gross_bp_per_event'])} | "
            f"{_percent(s['session_one_gross_share'])} | "
            f"{_fmt(c['daily_net_ex_best_five_mean_bp'], 4)} "
            f"| {_percent(c['top_year_share'])} | {_percent(c['net_best_event_share'])} "
            f"| {_fmt(c['net_ex_best_1pct_events_sum_bp'])} |"
        )
    return "\n".join(lines)


def _correlation_table(records: Sequence[_SampleRecord], pooled: Mapping[str, Metric]) -> str:
    heading = [
        "| Rule | Sample | MTM r (n) | Exit-booked r (n) | Joint-active r (n) | High-vol r (n) "
        "| ZN beta | ZN-ZT beta | Level-residual daily t |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    groups = [
        (rec["candidate_id"].split("/")[1], rec["sample"], rec["book_and_exposures"])
        for rec in records
        if rec["book_and_exposures"]
    ]
    for rule, sample, s in [*groups, ("H1", "Pooled", pooled)]:
        rs = [
            f"{_fmt(s[f'corr_eom_{tag}'])} ({s[f'n_eom_{tag}']})"
            for tag in ("mtm", "exit_booked", "joint_active", "high_vol")
        ]
        heading.append(
            f"| {rule} | {sample} | {' | '.join(rs)} | {_fmt(s.get('beta_zn_yield_level'))} "
            f"| {_fmt(s.get('beta_zn_minus_zt_yield_slope'))} "
            f"| {_fmt(s.get('level_residual_daily_t'), 2)} |"
        )
    return "\n".join(heading)


def _secondary_gates(record: _SampleRecord) -> dict[str, bool]:
    daily_t = record["concentration"]["daily_net_t_floored"]
    return {
        "development_net_positive": _positive(record["summary"]["net_bp_per_event"]),
        "daily_net_t_ge_2": daily_t is not None and daily_t >= 2.0,
        **record["development_gates"],
    }


def _findings_text(results: _Results) -> str:
    records = results["samples"]
    pooled = results["pooled_h1_premium"]
    book = results["book"]
    recent = results["recent_read"]
    findings = [
        f"## Verdict\n\n**{results['verdict']}.** The H1 pooled premium is "
        f"**{_fmt(pooled['mean_bp'])} bp per event** over {pooled['n']} paired events. "
        f"The event t is **{_fmt(pooled['t'], 2)}**. "
        f"The measured event standard deviation is {_fmt(pooled['sd_bp'])} bp. "
        f"The two-standard-error detectable effect is {_fmt(pooled['mde_bp'])} bp.",
        "The recent test was read after the initial gates passed."
        if recent
        else "The initial gates kept the 2023-2024 test unopened. S1 and S2 used development only.",
        "## H1 gates\n\n" + _gate_table(results["initial_h1_gates"]),
    ]
    if recent:
        findings.append("### Recent test\n\n" + _gate_table(results["recent_h1_gates"]))
    summaries = [
        _table_row(f"{r['candidate_id'].split('/')[1]} | {r['sample']}", r["summary"])
        for r in records
    ]
    annual = [
        _table_row(f"{r['candidate_id'].split('/')[1]} | {year}", s)
        for r in records
        for year, s in r["by_year"].items()
    ]
    filled = [event for r in records for event in r["events"] if event["exit"] is not None]
    fomc_coverage = (
        "Every fill in the screen was flagged. "
        if filled and all(e["fomc"] for e in filled)
        else ""
    )
    findings.extend(
        [
            "## Sample results\n\nAll fly and P&L figures are rate bp. Multiply P&L by "
            "USD 3,000 for one fly. The implied and realised means use the paired premium sample. "
            "The P&L columns include all eligible events. S1 overlaps adjacent holds and realised "
            "months. Its t is descriptive. S2 is a small year-end sample.",
            "\n".join([_STATS_HEADER, *summaries]),
            "## By year\n\n" + "\n".join([_STATS_HEADER, *annual]),
            f"## FOMC attribution\n\n{fomc_coverage}Share uses signed net P&L. "
            "For a losing sample, the share measures contribution to the net loss.",
            _fomc_table(records),
            "## Execution and concentration\n\n" + _diagnostics_table(records),
            "Session one may contribute up to 50% of total gross. "
            "A blank share accompanies nonpositive total gross. "
            "The pooled t is the H1 inference gate. Daily t uses the largest of the IID "
            "and Newey-West 10- and 21-session standard errors.",
            "### Secondary gates on development\n\n"
            + "\n\n".join(
                f"**{r['candidate_id'].split('/')[1]}**\n\n" + _gate_table(_secondary_gates(r))
                for r in records
                if r["sample"] == "development" and "/H1/" not in r["candidate_id"]
            ),
            "## Book checks\n\n" + _correlation_table(records, book["pooled_eom"]),
            "The high-volatility rows use the top 5% of absolute ZN yield moves. Exposure "
            "betas use ZN daily yield changes and the ZN-minus-ZT change as a slope proxy. "
            "The batch 20 owner-review flag is "
            f"**{'on' if book['cash_lane_owner_review_flag'] else 'off'}**.",
            _gate_table(book["book_v1_checks"]),
            "## Event results\n\nEach row combines the three dated legs. A blank premium "
            "means one or more components are unavailable under that sample's read cut.",
            _event_table(records),
            "## Doubts\n\n"
            "- The test has few independent quarter-ends and three delivery months per premium. "
            "FOMC statements can affect all three months. A calendar flag alone cannot separate "
            "the funding effect from changes in expected policy.\n"
            "- The earlier wing expires a month before the body. The surviving position then "
            "has outright rate exposure. The later wing closes before its reference month fixes. "
            "Premium and marked P&L measure different outcomes.\n"
            "- The 15:00 and shortened-session settlements are fill proxies. Historical "
            "three-leg executable quotes, market impact and available size were unmeasured. "
            "Daily expiry marks may differ from the later official cash settlement.",
            "## Reproduction\n\nUse the shared read-only data tree as `USTALPHA_DATA_DIR`. "
            "Run `uv run --locked python research/signals/L0/codex/b27/run_b27.py`.",
            "![H1 cumulative gross from entry in scheduled sessions](turn1_impulse.png)\n\n"
            "Bands span one event standard error on either side of the mean. "
            "Each path stays flat after its last liquidation.",
        ]
    )
    return "\n\n".join(findings) + "\n"


def _draw_impulse(outcomes: Sequence[_Outcomes]) -> None:
    frames = [o for o in outcomes if o.plan.rule == "H1" and not o.impulse.empty]
    if not frames:
        return
    last = max(int(o.impulse.index.max()) for o in frames)
    offsets = pd.RangeIndex(-5, last + 6)
    figure, ax = plt.subplots(figsize=(8.1, 4.5), layout="constrained")
    for item in frames:
        path = item.impulse.reindex(offsets)
        path.loc[0:] = path.loc[0:].ffill()
        center = path.mean(axis=1)
        se = path.sem(axis=1)
        (line,) = ax.plot(
            offsets, center, label=f"{item.plan.sample.title()} ({path.shape[1]} flies)"
        )
        ax.fill_between(offsets, center - se, center + se, color=line.get_color(), alpha=0.16)
    ax.axhline(0.0, color="#b8bcc3", linewidth=0.8)
    ax.axvline(0, color="#b8bcc3", linewidth=0.8, linestyle="--")
    ax.set(
        title="Quarter-end SR1 fly P&L around entry",
        xlabel="Scheduled sessions from entry",
        ylabel="Mean cumulative gross P&L (rate bp)",
    )
    ax.legend(loc="best", frameon=False)
    figure.savefig(OUT / "turn1_impulse.png", dpi=150)
    plt.close(figure)


def _metric_unit(metric: str) -> str:
    if metric.startswith("n_") or metric == "peak_simultaneous_trades":
        return "count"
    if metric.endswith("_t") or metric == "daily_net_t_floored":
        return "t"
    if metric.startswith("corr_"):
        return "corr"
    if metric.endswith("_share") or "over_round_trip" in metric or metric.startswith("beta_"):
        return "ratio"
    return "bp"


def _summary_obs(metric: str, summary: Mapping[str, Metric]) -> int:
    if metric.startswith("n_"):
        return int(summary["n_scheduled"] or 0)
    if "premium" in metric or metric.endswith("_paired_bp"):
        return int(summary["n_premium"] or 0)
    if metric.endswith("_per_trade") or "round_trip" in metric:
        return int(summary["n_filled"] or 0)
    return int(summary["n_eligible"] or 0)


def _diagnostic_obs(metric: str, record: _SampleRecord) -> int:
    if metric.startswith(("corr_eom_", "n_eom_")):
        name = metric.removeprefix("corr_").removeprefix("n_")
        return int(record["book_and_exposures"][f"n_{name}"] or 0)
    if metric.startswith(("beta_", "level_residual_")) or metric == "n_exposure":
        return int(record["book_and_exposures"]["n_exposure"] or 0)
    if metric in {"net_best_event_share", "net_ex_best_1pct_events_sum_bp"}:
        return int(record["summary"]["n_filled"] or 0)
    if metric == "daily_net_ex_best_five_mean_bp":
        return max(0, record["n_sessions"] - 5)
    return record["n_sessions"]


def _trial_rows(results: _Results) -> list[_TrialRow]:
    def row(
        candidate: str,
        sample: Sample,
        metric: str,
        value: float | bool,
        n_obs: int,
        *,
        note: str,
    ) -> _TrialRow:
        return {
            "candidate_id": candidate,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": float(value),
            "unit": "bool" if isinstance(value, bool) else _metric_unit(metric),
            "n_obs": n_obs,
            "cost_id": COST_ID,
            "code": results["code_sha256"],
            "status": "failed" if value is False else "ok",
            "note": note,
        }

    rows: list[_TrialRow] = []
    for record in results["samples"]:
        candidate = record["candidate_id"]
        sample = record["sample"]
        summary = record["summary"]
        rows.extend(
            row(
                candidate,
                sample,
                k,
                v,
                _summary_obs(k, summary),
                note="Three-leg calendar screen, paired premium and marked daily P&L.",
            )
            for k, v in summary.items()
            if v is not None
        )
        diagnostics = {**record["concentration"], **record["book_and_exposures"]}
        rows.extend(
            row(
                candidate, sample, k, v, _diagnostic_obs(k, record), note="Daily ledger diagnostic."
            )
            for k, v in diagnostics.items()
            if isinstance(v, (float, int))
        )
        if candidate != RULES["H1"] and sample == "development":
            rows.extend(
                row(
                    candidate,
                    sample,
                    f"gate_{k}",
                    v,
                    record["n_sessions"]
                    if k == "daily_net_t_ge_2"
                    else int(summary["n_eligible"] or 0),
                    note="Secondary diagnostic only.",
                )
                for k, v in _secondary_gates(record).items()
            )
    pooled = results["pooled_h1_premium"]
    rows.extend(
        row(
            RULES["H1"],
            "validation",
            f"pooled_development_validation_premium_{k}",
            v,
            int(pooled["n"] or 0),
            note="One combined development plus validation read.",
        )
        for k, v in pooled.items()
        if k != "n" and v is not None
    )
    for k, v in results["initial_h1_gates"].items():
        on_development = k in results["samples"][0]["development_gates"] or k.startswith(
            "development_"
        )
        sample = "development" if on_development else "validation"
        n_obs = int(
            (
                pooled["n"]
                if k.startswith("pooled_")
                else next(
                    r["summary"]["n_premium" if "premium" in k else "n_eligible"]
                    for r in results["samples"]
                    if r["candidate_id"] == RULES["H1"] and r["sample"] == sample
                )
            )
            or 0
        )
        rows.append(
            row(RULES["H1"], sample, f"gate_{k}", v, n_obs, note="H1 opens recent only on a pass.")
        )
    if results["recent_read"]:
        recent_stats = next(
            r["summary"]
            for r in results["samples"]
            if r["candidate_id"] == RULES["H1"] and r["sample"] == "recent"
        )
        rows.extend(
            row(
                RULES["H1"],
                "recent",
                f"gate_{k}",
                v,
                int(recent_stats["n_premium" if "premium" in k else "n_eligible"] or 0),
                note="Frozen recent test.",
            )
            for k, v in results["recent_h1_gates"].items()
        )
    return rows


def _read_strip(start: date, through: date) -> pd.DataFrame:
    check_day(through, "SR1 trade date")
    return study.prepare_strip(read_stir_strip(study.ROOT, start, through + timedelta(days=1)))


def _replay_plans(
    plans: Sequence[_Plan], strip: pd.DataFrame, fixings: pd.DataFrame, through: date
) -> list[_Outcomes]:
    realised = study.realised_months_bp(
        fixings, _needed_months(plans, through), known_before=_publication_cut(through)
    )
    statements = _read_statements(through)
    return [_replay(plan, strip, realised, statements, through) for plan in plans]


def _test_recent(
    rulings: str,
    plans: list[_Plan],
    outcomes: list[_Outcomes],
    initial_strip: pd.DataFrame,
    initial_fixings: pd.DataFrame,
) -> dict[str, bool]:
    start = window("recent").start
    strip = _read_strip(start, RECENT_END)
    fixings = pd.concat([initial_fixings, _read_fixings(start, RECENT_END)], ignore_index=True)
    recent = _plan_sample(strip, "H1", "recent")
    plans.append(recent)
    _write_report(rulings, plans)
    outcome = _replay_plans((recent,), strip, fixings, RECENT_END)[0]
    outcomes.append(outcome)
    stats = _event_summary(outcome.events)
    gates = {
        "recent_premium_positive": _positive(stats["premium_mean_bp"]),
        "recent_net_positive": _positive(stats["net_bp_per_event"]),
    }
    if all(gates.values()):
        later = [_plan_sample(strip, rule, "recent") for rule in ("S1", "S2")]
        earlier = [_plan_sample(initial_strip, rule, "validation") for rule in ("S1", "S2")]
        plans.extend([*earlier, *later])
        _write_report(rulings, plans)
        # The recent window was already opened by H1. Use its January fixings for Dec. 2022.
        outcomes.extend(_replay_plans(earlier, initial_strip, fixings, RECENT_END))
        outcomes.extend(_replay_plans(later, strip, fixings, RECENT_END))
    return gates


def _source_hash() -> str:
    return code_hash(
        [
            Path(__file__),
            REPO_ROOT / "src/ustalpha/studies/turn1.py",
            REPO_ROOT / "src/ustalpha/screen/marks.py",
        ]
    )


def _write_results(results: _Results) -> None:
    trials = "".join(json.dumps(row, allow_nan=False) + "\n" for row in _trial_rows(results))
    (OUT / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False, default=date.isoformat) + "\n",
        encoding="utf-8",
    )
    (OUT / "trials.jsonl").write_text(trials, encoding="utf-8")


def main() -> None:
    """Freeze order costs, score the authorised stages and write aggregate artifacts."""
    rulings = REPORT.read_text(encoding="utf-8").split(ROUND_TRIPS, 1)[0]
    if "Rulings fixed before returns" not in rulings:
        msg = "REPORT.md must contain the written rulings before scoring"
        raise ValueError(msg)
    strip = _read_strip(study.LISTING, INITIAL_END)
    fixings = _read_fixings(study.LISTING - timedelta(days=7), INITIAL_END)
    primary_plans = [_plan_sample(strip, "H1", sample) for sample in ("development", "validation")]
    secondary_plans = [_plan_sample(strip, rule, "development") for rule in ("S1", "S2")]
    plans = [*primary_plans, *secondary_plans]
    _write_report(rulings, plans)
    ref = _read_reference()
    primary = _replay_plans(primary_plans, strip, fixings, INITIAL_END)
    pooled, initial_gates = _first_stage(*primary)
    book = _book_checks(primary, ref, initial_gates)
    secondary = _replay_plans(secondary_plans, strip, fixings, DEVELOPMENT_END)
    outcomes = [*primary, *secondary]
    recent_gates = (
        _test_recent(rulings, plans, outcomes, strip, fixings)
        if all(initial_gates.values())
        else {}
    )
    passed = bool(recent_gates) and all(recent_gates.values())
    records = [_outcome_record(outcome, ref) for outcome in outcomes]
    results: _Results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": _source_hash(),
        "body_dv01_usd": BODY_DV01_USD,
        "market_sealed_from": HOLDOUT_START.isoformat(),
        "recent_read": bool(recent_gates),
        "verdict": "Passes L0" if passed else "Rejected at L0",
        "pooled_h1_premium": pooled,
        "initial_h1_gates": initial_gates,
        "recent_h1_gates": recent_gates,
        "book": book,
        "samples": records,
    }
    _write_results(results)
    _draw_impulse(outcomes)
    _write_report(rulings, plans, _findings_text(results))


if __name__ == "__main__":
    main()
