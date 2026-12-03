"""Run the locked REB-1 round-two declaration on the restricted extract."""

import json
import math
import runpy
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Literal, cast

import numpy as np
import pandas as pd
import study
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data.events import load_events
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import reb1

DECLARATION = study.OUT / "round2_declared.json"
DECLARATION_SHA256 = "9c93380586be2ea7bf8d5621146f75bcda979a098dfc5c7a0ae569aa79ffe447"
ARCHIVE = study.OUT / "results.json"
CALIBRATION_SESSIONS = 252
CAUSALITY_CUTS = 12
MIN_TRADES = 20
MIN_DAYS = 250

type Weight = Literal["blend", "threshold"]
type Cut = Literal["none", "dev_median"]
type EventFilter = Literal["none", "scheduled_fomc_or_bls_0830"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """A dated futures target rule, evaluated at the common NY decision clock."""

    id: str
    root: str
    weight: Weight
    cut: Cut
    hold_sessions: Literal[1, 2]
    event_filter: EventFilter


H1 = Variant(id="H1", root="ZN", weight="blend", cut="none", hold_sessions=1, event_filter="none")


def read_declaration() -> tuple[Variant, ...]:
    """Fail before loading the extract if the declared trial family has changed."""
    raw = DECLARATION.read_bytes()
    if sha256(raw).hexdigest() != DECLARATION_SHA256:
        msg = "The pre-scoring REB-1 round-two declaration has changed"
        raise ValueError(msg)
    declared = json.loads(raw)
    variants = tuple(Variant(**row) for row in declared["variants"])
    if not 1 <= len(variants) <= 10 or len({cell.id for cell in variants}) != len(variants):
        msg = "Expected at most ten uniquely named REB-1 round-two variants"
        raise ValueError(msg)
    return variants


def read_markets(
    calendar: study.Calendar, counts: study.Json, directory: Path, roots: list[str]
) -> dict[str, study.Market]:
    """Reuse the round-one extract checks and reduce only ES and the required rates roots."""
    rolls = pd.read_parquet(directory / "rolls.parquet", filters=[("root", "in", roots)])
    rolls = rolls.assign(session_date=pd.to_datetime(rolls["session_date"]).dt.date)
    definitions = pd.read_parquet(
        directory / "instruments.parquet",
        columns=["root", "instrument_id", "raw_symbol", "expiration", "min_price_increment"],
        filters=[
            ("root", "in", roots),
            ("instrument_class", "==", "F"),
            ("first_seen", "<", pd.Timestamp(calendar.dates[-1]) + pd.Timedelta(days=1)),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    es = study.check_bars(reb1.xbars_1m("ES"), calendar, counts["xbars_1m/ES"], "ES")
    markets = {
        "ES": study.Market(
            root="ES", active=study.choose_es(es), marks=study.make_marks(es), terms={}
        )
    }
    for root in roots:
        bars = study.check_bars(reb1.bars_1m(root), calendar, counts[f"bars_1m/{root}"], root)
        roles = study.role_rows(rolls, root, calendar.dates)
        terms = study.term_map(definitions, root)
        study.verify_rates_roles(bars, roles)
        markets[root] = study.Market(
            root=root,
            active=study.choose_rates(roles, terms),
            marks=study.make_marks(bars),
            terms=terms,
        )
    return markets


def scheduled_events(start: date, end: date) -> pd.DatetimeIndex:
    """Read the archived release schedule as UTC timestamps within the scored span."""
    bls = load_events(path=CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")["time_utc"]
    local = bls.dt.tz_convert(study.NY)
    bls = bls.loc[local.dt.strftime("%H:%M").eq("08:30") & local.dt.date.between(start, end)]
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    in_span = fomc["date"].between(str(start), str(end))
    fomc = fomc.loc[fomc["scheduled"].eq(1) & in_span]
    statements = pd.to_datetime(fomc["date"] + " " + fomc["statement_et"], format="%Y-%m-%d %H:%M")
    statements = statements.dt.tz_localize(study.NY).dt.tz_convert("UTC")
    return pd.DatetimeIndex(bls).union(pd.DatetimeIndex(statements)).unique().sort_values()


def event_intervals(days: list[date], events: pd.DatetimeIndex) -> pd.Series:
    """Flag intervals containing at least one scheduled event in (entry, exit]."""
    local = pd.DatetimeIndex(days) + pd.Timedelta(minutes=study.AT_15)
    marks = local.tz_localize(study.NY).tz_convert("UTC")
    slots = marks.searchsorted(events, side="left") - 1
    slots = slots[(slots >= 0) & (slots < len(marks) - 1)]
    return pd.Series(np.isin(np.arange(len(marks) - 1), slots), index=days[:-1])


def weight_columns(features: pd.DataFrame) -> pd.DataFrame:
    """Select the two prespecified signed, dimensionless weight definitions."""
    return features[["weight", "threshold_piece"]].set_axis(["blend", "threshold"], axis="columns")


def magnitude_filter(
    weights: pd.DataFrame, calibration_end: pd.Timestamp
) -> tuple[pd.DataFrame, study.Json]:
    """Apply the frozen development magnitude cut only after its last fitting decision."""
    ready = weights.index > calibration_end
    if not ready.any():
        return pd.DataFrame(0.0, index=weights.index, columns=weights.columns), {}
    calibration = weights.loc[~ready].replace([np.inf, -np.inf], np.nan).abs()
    cut = calibration.median()
    if not np.isfinite(cut).all():
        msg = "No finite development weights for a declared cutoff"
        raise ValueError(msg)
    filtered = weights.where(weights.abs().gt(cut, axis="columns"), 0.0)
    after_calibration = pd.Series(ready, index=weights.index)
    return filtered.where(after_calibration, 0.0, axis="index"), {
        name: {
            "minimum_abs_weight": float(cut[name]),
            "n_finite_calibration_weights": int(calibration[name].count()),
        }
        for name in weights.columns
    }


def targets(
    variant: Variant,
    weights: pd.DataFrame,
    filtered: pd.DataFrame,
    days: list[date],
    blocked: pd.Series,
) -> pd.Series:
    """Return -1/0/+1 at decisions and NA at a two-session hold midpoint."""
    frame = filtered if variant.cut == "dev_median" else weights
    weight = frame[variant.weight].reindex(days[:-1])
    side = pd.Series(-np.sign(weight.fillna(0.0)), dtype="Int8", index=weight.index)
    if variant.event_filter == "scheduled_fomc_or_bls_0830":
        side = side.mask(blocked, 0)
    if variant.hold_sessions == 2:
        side.iloc[1::2] = pd.NA
        if len(side) % 2:
            side.iloc[-1] = 0
    return side


def exit_contract_return_bp(market: study.Market, prior: date, day: date, side: int) -> float:
    """Mark signed yield-equivalent bp with the exit day's contract at both endpoints."""
    if side == 0:
        opening = market.mark(prior, market.active.get(prior)).at_15
        return 0.0 if math.isfinite(opening) else math.nan
    active = market.active.get(day)
    start = market.mark(prior, active).at_15
    end = market.mark(day, active).at_15
    return side * (study.price_growth(start, end) - 1) * 10_000 / study.DURATION[market.root]


def c1_ledger(
    market: study.Market, days: list[date], desired: pd.Series, order_bp: float
) -> pd.DataFrame:
    """Replay fills and C1-marked returns, with rows indexed by UTC 15:00 NY exit times."""
    n = len(days) - 1
    if n < 1 or not desired.index.equals(pd.Index(days[:-1])):
        msg = "C1 targets must cover the scheduled decisions before the terminal mark"
        raise ValueError(msg)
    gross_bp = np.full(n, np.nan)
    stress_bp = np.zeros(n)
    attributed_orders = np.zeros(n, dtype=int)
    side = np.zeros(n, dtype=int)
    changes = np.zeros(n, dtype=int)
    rolled = np.zeros(n, dtype=bool)
    proxy_exit = np.zeros(n, dtype=bool)
    carried = np.zeros(n, dtype=bool)
    held_switch = np.zeros(n, dtype=bool)
    old = study.FLAT
    for i, (day, request) in enumerate(zip(days, [*desired, 0], strict=True)):
        wanted = old.side if pd.isna(request) else int(request)
        active = market.active.get(day)
        new, proxy = study.planned_inventory(market, day, old, wanted)
        if i > 0:
            prior = days[i - 1]
            side[i - 1] = old.side
            gross_bp[i - 1] = exit_contract_return_bp(market, prior, day, old.side)
            previous_active = market.active.get(prior)
            held_switch[i - 1] = (
                old.side != 0 and active is not None and previous_active not in (None, active)
            )
            carried[i - 1] = new == old and (
                wanted != old.side or (old.side != 0 and old.contract != active)
            )
        if new != old:
            changes[max(i - 1, 0)] += 1
            if old.contract is not None:
                closing = market.mark(day, active if proxy else old.contract).at_15
                stress_bp[i - 1] += study.stress_order_bp(market, old.contract, closing)
                attributed_orders[i - 1] += 1
                proxy_exit[i - 1] = proxy
            if new.contract is not None:
                is_roll = old.contract is not None and old.contract != new.contract
                slot = i - 1 if is_roll else i
                price = market.mark(day, new.contract).at_15
                stress_bp[slot] += study.stress_order_bp(market, new.contract, price)
                attributed_orders[slot] += 1
                rolled[slot] = is_roll
        old = new
    if old != study.FLAT or not np.isfinite(stress_bp).all():
        msg = f"C1 terminal inventory or stress charges did not reconcile for {market.root}"
        raise ValueError(msg)
    if not changes.sum() <= attributed_orders.sum() <= 2 * changes.sum():
        msg = f"C1 order and trade counts did not reconcile for {market.root}"
        raise ValueError(msg)
    mark_times = pd.DatetimeIndex(days[1:]) + pd.Timedelta(minutes=study.AT_15)
    return pd.DataFrame(
        {
            "desk_net_bp": gross_bp - attributed_orders * order_bp,
            "stress_net_bp": gross_bp - stress_bp,
            "side": side,
            "changes": changes,
            "attributed_orders": attributed_orders,
            "rolled": rolled,
            "proxy_exit": proxy_exit,
            "carried_at_exit_mark": carried,
            "held_switch_interval": held_switch,
        },
        index=mark_times.tz_localize(study.NY).tz_convert("UTC"),
    )


def summarize(ledger: pd.DataFrame, blocked: pd.Series | None = None) -> study.Json:
    """Return desk and stress performance and pricing/fill counts, with no raw marks."""
    priced = ledger["desk_net_bp"].notna()
    position = ledger["side"].ne(0)
    if not priced.any():
        msg = "The ledger has no priced daily observations"
        raise ValueError(msg)
    if not priced.equals(ledger["stress_net_bp"].notna()):
        msg = "Desk and stress streams must have the same priced intervals"
        raise ValueError(msg)
    result = {
        "desk_net": study.daily_stats(ledger["desk_net_bp"], "bp", extremes=False),
        "stress": study.daily_stats(ledger["stress_net_bp"], "bp", extremes=False),
        "scheduled_intervals": len(ledger),
        "priced_exposed_intervals": int((priced & position).sum()),
        "priced_flat_intervals": int((priced & ~position).sum()),
        "unpriced_intervals": int((~priced).sum()),
        "trades": int(ledger["changes"].sum()),
        "orders": int(ledger["attributed_orders"].sum()),
        "orders_booked_to_unpriced_intervals": int(ledger.loc[~priced, "attributed_orders"].sum()),
        "rolled_days": int(ledger["rolled"].sum()),
        "modeled_old_contract_exit_days": int(ledger["proxy_exit"].sum()),
        "carried_or_unfilled_exit_mark_days": int(ledger["carried_at_exit_mark"].sum()),
        "held_switch_return_days": int(ledger["held_switch_interval"].sum()),
        "unpriced_held_switch_return_days": int((ledger["held_switch_interval"] & ~priced).sum()),
    }
    if blocked is not None:
        result["event_intervals_blocked"] = int(blocked.sum())
        result["event_intervals_with_carried_exposure"] = int(
            (position & blocked.set_axis(ledger.index)).sum()
        )
    return result


def h1_comparison(
    market: study.Market,
    days: list[date],
    weights: pd.DataFrame,
    order_bp: float,
    original: study.Json,
) -> study.Json:
    """Verify the archived H1 headline, then restate it under C1 with the same targets."""
    side = targets(H1, weights, weights, days, pd.Series(False, index=days[:-1]))
    old = study.overnight_ledger(market, days, side.reindex(days, fill_value=0), order_bp)
    for key, column in (("desk_net", "desk_net_bp"), ("stress", "stress_net_bp")):
        observed = study.daily_stats(old[column], "bp", extremes=False)
        expected = original[key]
        if not all(
            math.isclose(observed[stat], expected[stat]) for stat in ("n", "mean_bp", "nw_t")
        ):
            msg = f"Archived round-one H1 does not reproduce for {days[0]} through {days[-1]}"
            raise ValueError(msg)
    return {
        "original": {
            "desk_net": {k: v for k, v in original["desk_net"].items() if k != "concentration"},
            "stress": {k: v for k, v in original["stress"].items() if k != "concentration"},
            "scheduled_intervals": original["scheduled_intervals"],
            "trades": original["position_changes"],
            "orders": original["orders"],
            "unpriced_intervals": len(original["unpriced_intervals"]),
            "orders_booked_to_unpriced_intervals": original[
                "orders_attributed_to_unpriced_intervals"
            ],
            "modeled_old_contract_exit_days": len(original["unobserved_roll_exit_intervals"]),
        },
        "c1": summarize(c1_ledger(market, days, side, order_bp)),
        "archived_headline_reproduced": True,
    }


def evaluate_window(
    variants: Sequence[Variant],
    markets: Mapping[str, study.Market],
    orders_bp: Mapping[str, float],
    *,
    weights: pd.DataFrame,
    filtered: pd.DataFrame,
    days: list[date],
    events: pd.DatetimeIndex,
) -> dict[str, tuple[pd.DataFrame, study.Json]]:
    """Replay exactly the declared cells and summarize the chosen split."""
    blocked = event_intervals(days, events)
    ledgers = {
        cell.id: c1_ledger(
            markets[cell.root],
            days,
            targets(cell, weights, filtered, days, blocked),
            orders_bp[cell.root],
        )
        for cell in variants
    }
    return {
        cell.id: (
            ledgers[cell.id],
            summarize(ledgers[cell.id], blocked if cell.event_filter != "none" else None),
        )
        for cell in variants
    }


def multiple_testing(
    development: Mapping[str, tuple[pd.DataFrame, study.Json]], archived: study.Json
) -> tuple[study.Json, int]:
    """One-sided development Holm and DSR over the declared and cumulative trial families."""
    qa = runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))
    adjust = cast("Callable[[Sequence[float], str], list[float]]", qa["adjust_pvalues"])
    deflate = cast("Callable[[study.Floats, int, float], study.Json]", qa["dsr"])
    r1_sharpes = [
        archived["h1"]["development"]["desk_net"]["daily_sharpe"],
        *(
            cell["desk_net"]["daily_sharpe"]
            for cell in archived["secondary_development_holm_family"].values()
        ),
    ]
    r2_sharpes = [summary["desk_net"]["daily_sharpe"] for _, summary in development.values()]
    n_r1 = len(r1_sharpes)
    if n_r1 != archived["n_variants_evaluated"] or not np.isfinite(r1_sharpes).all():
        msg = "The round-one archive is missing a decision-family trial Sharpe"
        raise ValueError(msg)
    n_r2 = len(r2_sharpes)
    finite_sharpes = [value for value in r2_sharpes if math.isfinite(value)]
    sd_r2 = float(np.std(finite_sharpes, ddof=1)) if len(finite_sharpes) > 1 else 0.0
    sd_all = float(np.std([*r1_sharpes, *finite_sharpes], ddof=1))
    raw = [
        float(norm.sf(summary["desk_net"]["nw_t"]))
        if math.isfinite(summary["desk_net"]["nw_t"])
        else 1.0
        for _, summary in development.values()
    ]
    return {
        name: {
            "p_one_sided": p,
            "p_holm_one_sided": holm,
            "dsr_round2": deflate(
                ledger["desk_net_bp"].dropna().to_numpy(dtype=float), n_r2, sd_r2
            ),
            "dsr_both_rounds": deflate(
                ledger["desk_net_bp"].dropna().to_numpy(dtype=float), n_r1 + n_r2, sd_all
            ),
        }
        for (name, (ledger, _)), p, holm in zip(
            development.items(), raw, adjust(raw, "holm"), strict=True
        )
    }, n_r1


def eligible(summary: study.Json) -> bool:
    """Use the declared OR rule on filled changes and priced daily observations."""
    enough = summary["trades"] >= MIN_TRADES or summary["desk_net"]["n"] >= MIN_DAYS
    return enough and math.isfinite(summary["desk_net"]["nw_t"])


def assemble(
    variants: tuple[Variant, ...],
    markets: Mapping[str, study.Market],
    orders_bp: Mapping[str, float],
    *,
    weights: pd.DataFrame,
    filtered: pd.DataFrame,
    days: Mapping[str, list[date]],
    events: pd.DatetimeIndex,
    archive: study.Json,
) -> study.Json:
    """Freeze selection on development before computing any validation performance."""
    dev_days, val_days = days["development"], days["validation"]
    dev = evaluate_window(
        variants,
        markets,
        orders_bp,
        weights=weights,
        filtered=filtered,
        days=dev_days,
        events=events,
    )
    rank = sorted(
        (name for name, (_, stats) in dev.items() if eligible(stats)),
        key=lambda name: dev[name][1]["desk_net"]["nw_t"],
        reverse=True,
    )
    if not rank:
        msg = "No declared variant has enough data and a finite development Newey-West t"
        raise ValueError(msg)
    pick = rank[0]
    testing, n_r1 = multiple_testing(dev, archive)
    val = evaluate_window(
        variants,
        markets,
        orders_bp,
        weights=weights,
        filtered=filtered,
        days=val_days,
        events=events,
    )
    d, v = dev[pick][1]["desk_net"], val[pick][1]["desk_net"]
    gates = {
        "development_net_positive": d["mean_bp"] > 0,
        "development_nw_t_at_least_2": d["nw_t"] >= 2.0,
        "validation_net_positive": v["mean_bp"] > 0,
    }
    return {
        "h1_round1_comparison": {
            name: h1_comparison(markets["ZN"], dates, weights, orders_bp["ZN"], archive["h1"][name])
            for name, dates in days.items()
        },
        "selection": {
            "pick": pick,
            "eligible_development_ranking": rank,
            "gates": gates,
            "passes_round2_gate": all(gates.values()),
        },
        "trial_counts": {
            "round1_desk_net": n_r1,
            "round2": len(variants),
            "both": n_r1 + len(variants),
        },
        "variants": {
            cell.id: {
                "eligible_for_selection": cell.id in rank,
                "development": dev[cell.id][1],
                "validation": val[cell.id][1],
                "development_multiple_testing": testing[cell.id],
            }
            for cell in variants
        },
    }


def verify_roll_fixture() -> None:
    """Check same-contract C1 marks, missing bridges, flip orders and terminal liquidation."""
    days = [date(2022, 6, n) for n in (1, 2, 3, 6, 7)]
    a, b = (1, "ZNU2"), (2, "ZNZ2")
    pairs = [(0, a, 101), (1, a, 103), (1, b, 137), (2, b, 141), (3, b, 143), (4, b, 142)]
    marks = {
        (days[i], contract): study.Mark(at_15=price, minute_15=study.AT_15)
        for i, contract, price in pairs
    }
    active = dict(zip(days, (a, a, b, b, b), strict=True))
    terms = {
        contract: study.Terms(notice=date(2022, 8, 31), tick_points=1 / 64) for contract in (a, b)
    }
    market = study.Market(root="ZN", active=active, marks=marks, terms=terms)
    wanted = pd.Series([1, -1, -1, -1], index=days[:-1])
    ledger = c1_ledger(market, days, wanted, 1.0)
    expected = np.array([2 / 101, -4 / 137, -2 / 141, 1 / 143]) * 10_000 / study.DURATION["ZN"]
    np.testing.assert_allclose(ledger["desk_net_bp"], expected - [2, 3, 0, 1], atol=1e-12)
    assert ledger["attributed_orders"].tolist() == [2, 3, 0, 1]
    assert int(ledger["changes"].sum()) == 4
    assert ledger["rolled"].tolist() == ledger["proxy_exit"].tolist() == [False, True, False, False]
    assert np.isfinite(ledger["stress_net_bp"]).all()
    missing = study.Market(
        root="ZN",
        active=active,
        terms=terms,
        marks={k: v for k, v in marks.items() if k != (days[1], b)},
    )
    gaps = c1_ledger(missing, days, wanted, 1.0)
    assert gaps["desk_net_bp"].isna().tolist() == [False, True, False, False]
    assert gaps["attributed_orders"].tolist() == ledger["attributed_orders"].tolist()


def verify_schedule_fixture() -> None:
    """Check interval endpoint equality and the two-session midpoint and terminal rules."""
    days = [date(2022, 6, n) for n in (1, 2, 3, 6, 7, 8)]
    events = pd.to_datetime(["2022-06-01 19:00", "2022-06-02 19:00", "2022-06-06 12:30"], utc=True)
    blocked = event_intervals(days, events)
    assert blocked.tolist() == [True, False, True, False, False]
    weights = pd.DataFrame({"threshold": [-1.0, 1.0, 1.0, -1.0, -1.0]}, index=days[:-1])
    cell = Variant(
        id="fixture",
        root="ZN",
        weight="threshold",
        cut="none",
        hold_sessions=2,
        event_filter="none",
    )
    result = targets(cell, weights, weights, days, blocked)
    expected = pd.Series([1, None, -1, None, 0], index=days[:-1], dtype="Int8")
    pd.testing.assert_series_equal(result, expected, check_names=False)


def run() -> study.Json:
    """Verify clocks and causality, then evaluate the restricted data and return aggregates."""
    variants = read_declaration()
    study.test_clock_fixture()
    study.test_signal_fixture()
    verify_roll_fixture()
    verify_schedule_fixture()
    manifest = reb1.manifest()
    dev, val = study.windows(manifest)
    sessions = reb1.sessions()
    # The manifest records an exclusive bound. The observed calendar ends at validation.
    expected_span = [str(dev.start), manifest["windows"]["holdout"][0]]
    if manifest["span"] != expected_span or len(sessions) != manifest["counts"]["sessions"]:
        msg = "Unexpected REB-1 restricted extract bounds or session count"
        raise ValueError(msg)
    calendar = study.make_calendar(sessions, dev, val)
    if calendar.dates[-1] != val.end:
        msg = "The scored calendar must end at the final registered validation mark"
        raise ValueError(msg)
    days = {window.name: window.dates(calendar) for window in (dev, val)}
    directory = reb1.study_dir()
    roots = sorted({H1.root, *(cell.root for cell in variants)})
    markets = read_markets(calendar, manifest["counts"], directory, roots)
    inputs = study.feature_inputs(calendar, markets["ES"], markets["ZN"])
    assert_causal(study.build_signal, inputs, cut_points=CAUSALITY_CUTS)
    weights = weight_columns(study.build_signal(inputs))
    calibration_end = pd.Timestamp(weights.index[CALIBRATION_SESSIONS - 1])
    assert_causal(
        lambda frame: magnitude_filter(frame, calibration_end)[0],
        weights.iloc[: 2 * CALIBRATION_SESSIONS],
        cut_points=CAUSALITY_CUTS,
    )
    filtered, cuts = magnitude_filter(weights, calibration_end)
    archive_raw = ARCHIVE.read_bytes()
    return {
        "study": "REB-1",
        "round": 2,
        "declaration_sha256": DECLARATION_SHA256,
        "round1_archive_sha256": sha256(archive_raw).hexdigest(),
        "order_dv01_usd": study.ORDER_DV01_USD,
        "windows_inclusive_mark_dates": {
            window.name: [str(window.start), str(window.end)] for window in (dev, val)
        },
        "calibration": {
            "scheduled_development_decisions": CALIBRATION_SESSIONS,
            "last_calibration_decision_utc": calibration_end.isoformat(),
            "weights": cuts,
        },
        "checks": {
            "clock_and_switch_fixtures_passed": True,
            "two_session_and_event_fixture_passed": True,
            "weight_causality_cut_points": CAUSALITY_CUTS,
            "magnitude_filter_causality_cut_points": CAUSALITY_CUTS,
        },
        **assemble(
            variants,
            markets,
            study.desk_orders(directory / "desk_cost.toml"),
            weights=weights.set_axis(calendar.flags.index),
            filtered=filtered.set_axis(calendar.flags.index),
            days=days,
            events=scheduled_events(dev.start, val.end),
            archive=json.loads(archive_raw),
        ),
    }


if __name__ == "__main__":
    output = study.OUT / "round2.json"
    pending = output.with_suffix(".json.tmp")
    pending.write_text(json.dumps(study.finite_json(run()), allow_nan=False, indent=2) + "\n")
    pending.replace(output)
