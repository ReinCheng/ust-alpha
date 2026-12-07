"""Run all 450 development settings and write aggregate Codex wave-2 deliverables."""

import json
import logging
import os
from collections import defaultdict
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import TypedDict

import numpy as np
from day import Day, DayTrades, prepare
from execution import Broker, Exit
from inference import DRAWS, LAGS, MEAN_BLOCK, SEED, Family, family_test, nw_t, validation_mde
from market import CLOSE, DURATION, HIGH, IB, LOW, ROOTS, Floats, Ints, read_calendar, read_sessions
from patterns import camarilla, with_history
from price_rules import price_rules
from profile_rules import failed_break, first_break, profile_rules
from vwap_rules import vwap_rules

from ustalpha.eval.desk_cost import DECISION_K, load

OUTPUT = Path(__file__).resolve().parent
RUN = "codex-r0-20261207"
EXTRACT = "l0b7"
COMBINED_COUNT = 2_650
COST_ID = "desk-v1"
VARIANTS = ("all", "quiet")
SETTINGS = tuple((rule, variant) for rule in range(1, 46) for variant in VARIANTS)
ADAPTED = frozenset({2, 12, 15, 21, 22, 25})
PERIODS = ((2010, 2012), (2013, 2015), (2016, 2018))
GROUPS = (
    ("Crabel", 1, 11),
    ("Raschke / Connors", 12, 17),
    ("Williams", 18, 20),
    ("Taylor", 21, 22),
    ("Market Profile", 23, 31),
    ("VWAP / delta", 32, 37),
    ("London / OR / Camarilla / gapper", 38, 44),
    ("Bond momentum", 45, 45),
)
LOG = logging.getLogger(__name__)

type Observation = tuple[int, float, int, bool]
type Diagnostics = dict[str, float | int | None]


class Period(TypedDict):
    """Per-setting data from one of the three development sub-periods."""

    sessions: int
    trades: int
    daily_gross_bp: float | None
    daily_net_bp: float | None


class SettingResult(TypedDict):
    """Published aggregates for one rule, variant and contract."""

    rule: str
    variant: str
    adapted: bool
    registered_combined_count: int
    trades: int
    trades_per_day: float
    gross_bp: float | None
    net_bp: float | None
    hit_rate: float | None
    mean_hold_minutes: float | None
    daily_gross_bp: float
    daily_gross_t: float | None
    daily_net_bp: float
    daily_net_t: float | None
    daily_net_usd: float
    subperiods: dict[str, Period]
    rw_p: float
    rw_reject: bool
    q_bh: float
    validation_mde_bp: float | None
    validation_daily_mde_bp: float | None
    pass_sign: bool
    pass_gross: bool
    pass_mde: bool
    pass_l1: bool
    marked_exits: int


class RootResult(TypedDict):
    """Family inference and all settings for one contract root."""

    sessions: int
    rw_rejections: int
    bh_discoveries: int
    spa_p: float
    settings: list[SettingResult]
    diagnostics: dict[str, Diagnostics]


class Decision(TypedDict):
    """The registered ZN gate and non-ZN leads."""

    advance_to_l1: list[str]
    leads: dict[str, list[str]]


def run_rules(day: Day, broker: Broker) -> DayTrades:
    """Evaluate the full rule set in one session and calendar variant."""
    return {**price_rules(day, broker), **profile_rules(day, broker), **vwap_rules(day, broker)}


def _diagnose(
    day: Day, broker: Broker, trades: DayTrades, duration: float
) -> dict[str, list[float]]:
    result: dict[str, list[float]] = {}
    pinball = trades.get(15, ())
    if pinball:
        kind = (
            "W15 08:30 release"
            if day.session.day in day.calendar.release_0830
            else "W15 other days"
        )
        result[kind] = [trade.gross_bp(duration) for trade in pinball]
    if trades.get(26):
        original = first_break(day.five, day.ib_low, day.ib_high, IB // 5)
        failure = failed_break(day.five, day.ib_low, day.ib_high, IB // 5, 6)
        if original is not None and failure is not None:
            result["W26 first IB break"] = [float(original.index == failure.began)]
    if divergence := trades.get(37):
        fill = divergence[0].entry
        _, high, low, close, _ = day.five[fill.minute // 5 - 1]
        if high > low:
            location = (close - low) / (high - low)
            same_side = location < 0.2 if fill.side > 0 else location > 0.8
            result["W37 same-side R08"] = [float(same_side)]
    if fade := trades.get(42):
        levels = camarilla(*day.prior.bars[-1, [HIGH, LOW, CLOSE]])
        fill = fade[0].entry
        stop = levels.l4 if fill.side > 0 else levels.h4
        alternate = broker.exit(fill, Exit(stop=stop, strict_stop=True))
        result["W42 timed alternative"] = [alternate.gross_bp(duration)]
        result["W42 open to H3 ticks"] = [(levels.h3 - day.opening) / broker.tick]
    return result


def _finite(value: float) -> float | None:
    return float(value) if isfinite(value) else None


def _subperiods(years: Ints, gross: Floats, net: Floats, count: Ints) -> dict[str, Period]:
    subperiods: dict[str, Period] = {}
    for first, last in PERIODS:
        match = (years >= first) & (years <= last)
        n = int(match.sum())
        subperiods[f"{first}-{last}"] = Period(
            sessions=n,
            trades=int(count[match].sum()),
            daily_gross_bp=float(gross[match].mean()) if n else None,
            daily_net_bp=float(net[match].mean()) if n else None,
        )
    return subperiods


def _summarize(
    observations: list[list[Observation]], years: Ints, round_trip_bp: float
) -> tuple[list[SettingResult], Family]:
    sessions = len(years)
    daily_gross = np.zeros((sessions, len(SETTINGS)))
    count = np.zeros((sessions, len(SETTINGS)), dtype=np.int64)
    for column, entries in enumerate(observations):
        if entries:
            days, gross, _, _ = zip(*entries, strict=True)
            np.add.at(daily_gross[:, column], np.asarray(days), gross)
            np.add.at(count[:, column], np.asarray(days), 1)
    daily_net = daily_gross - round_trip_bp * count
    family = family_test(daily_net)
    gross_t = nw_t(daily_gross)
    settings: list[SettingResult] = []
    for column, ((rule, variant), entries) in enumerate(zip(SETTINGS, observations, strict=True)):
        n = len(entries)
        trade_gross = np.asarray([entry[1] for entry in entries], dtype=np.float64)
        trade_net = trade_gross - round_trip_bp
        mde, daily_mde = validation_mde(trade_gross, sessions)
        gross_mean = float(trade_gross.mean()) if n else None
        net_mean = float(daily_net[:, column].mean())
        subperiods = _subperiods(
            years, daily_gross[:, column], daily_net[:, column], count[:, column]
        )
        positive = sum(
            period["daily_net_bp"] is not None and period["daily_net_bp"] > 0
            for period in subperiods.values()
        )
        pass_sign = positive >= 2
        pass_gross = gross_mean is not None and gross_mean >= 3 * round_trip_bp
        pass_mde = daily_mde is not None and daily_mde <= net_mean
        rw_reject = bool(family.rw[column] <= 0.05)
        settings.append(
            SettingResult(
                rule=f"W{rule:02d}",
                variant=variant,
                adapted=rule in ADAPTED,
                registered_combined_count=COMBINED_COUNT,
                trades=n,
                trades_per_day=n / sessions,
                gross_bp=gross_mean,
                net_bp=float(trade_net.mean()) if n else None,
                hit_rate=float((trade_net > 0).mean()) if n else None,
                mean_hold_minutes=float(np.mean([entry[2] for entry in entries])) if n else None,
                daily_gross_bp=float(daily_gross[:, column].mean()),
                daily_gross_t=_finite(gross_t[column]),
                daily_net_bp=net_mean,
                daily_net_t=_finite(family.t[column]),
                daily_net_usd=1_000 * DECISION_K * net_mean,
                subperiods=subperiods,
                rw_p=float(family.rw[column]),
                rw_reject=rw_reject,
                q_bh=float(family.q[column]),
                validation_mde_bp=mde,
                validation_daily_mde_bp=daily_mde,
                pass_sign=pass_sign,
                pass_gross=pass_gross,
                pass_mde=pass_mde,
                pass_l1=rw_reject and pass_sign and pass_gross and pass_mde,
                marked_exits=sum(entry[3] for entry in entries),
            )
        )
    return settings, family


def _root(path: Path, root: str, round_trip_bp: float) -> RootResult:
    calendar = read_calendar(path / "calendars")
    sessions = read_sessions(path, root)
    duration = DURATION[root]
    years = np.asarray([session.day.year for session in sessions], dtype=np.int64)
    observations: list[list[Observation]] = [[] for _ in SETTINGS]
    diagnostics: dict[str, list[float]] = defaultdict(list)
    for row, (session, prior) in enumerate(with_history(sessions)):
        day = prepare(session, prior, calendar)
        for variant_index, variant in enumerate(VARIANTS):
            windows = calendar.quiet_windows(session.day) if variant == "quiet" else ()
            broker = Broker(session, windows)
            trades = run_rules(day, broker)
            for rule, triggered in trades.items():
                column = (rule - 1) * len(VARIANTS) + variant_index
                observations[column].extend(
                    (
                        row,
                        trade.gross_bp(duration),
                        trade.end - trade.entry.minute - 1,
                        trade.marked,
                    )
                    for trade in triggered
                )
            for name, values in _diagnose(day, broker, trades, duration).items():
                diagnostics[f"{variant} {name}"].extend(values)
    settings, family = _summarize(observations, years, round_trip_bp)
    diagnostic_results: dict[str, Diagnostics] = {}
    for key, values in sorted(diagnostics.items()):
        mean = float(np.mean(values))
        if "ticks" in key:
            diagnostic_results[key] = {"n": len(values), "mean_ticks": mean}
        elif "first IB break" in key or "R08" in key:
            diagnostic_results[key] = {"n": len(values), "fraction": mean}
        else:
            diagnostic_results[key] = {
                "trades": len(values),
                "gross_bp": mean,
                "net_bp": mean - round_trip_bp,
            }
    LOG.info("%s completed, %d sessions and %d settings", root, len(sessions), len(settings))
    return RootResult(
        sessions=len(sessions),
        rw_rejections=sum(row["rw_reject"] for row in settings),
        bh_discoveries=sum(row["q_bh"] <= 0.10 for row in settings),
        spa_p=family.spa,
        settings=settings,
        diagnostics=diagnostic_results,
    )


def _tag(row: SettingResult) -> str:
    return f"{row['rule']}/{row['variant']}"


def _decision(families: dict[str, RootResult]) -> Decision:
    zn = families["ZN"]["settings"]
    leads = {
        _tag(row): [
            root for root in ROOTS if root != "ZN" and families[root]["settings"][i]["rw_reject"]
        ]
        for i, row in enumerate(zn)
        if not row["rw_reject"]
    }
    return Decision(
        advance_to_l1=[_tag(row) for row in zn if row["pass_l1"]],
        leads={tag: roots for tag, roots in leads.items() if len(roots) >= 2},
    )


def _trial_lines(families: dict[str, RootResult], code: str) -> str:
    return "".join(
        json.dumps(
            {
                "run_id": RUN,
                "candidate_id": f"TA2/{_tag(row)}/{root}/{EXTRACT}",
                "sample": "development",
                "metric": metric,
                "value": value,
                "unit": unit,
                "n_obs": n,
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": "no qualifying fills" if not row["trades"] else "",
                "registered_combined_count": COMBINED_COUNT,
            },
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
        for root, family in families.items()
        for row in family["settings"]
        for metric, value, unit, n in (
            ("trades", row["trades"], "trades", family["sessions"]),
            ("gross_bp", row["gross_bp"], "yield bp/trade", row["trades"]),
            ("net_bp", row["net_bp"], "yield bp/trade", row["trades"]),
            ("daily_net_t", row["daily_net_t"], "t", family["sessions"]),
            ("rw_reject", row["rw_reject"], "boolean", family["sessions"]),
            ("q_bh", row["q_bh"], "probability", family["sessions"]),
        )
    )


def _format(value: float | None, digits: int = 3) -> str:
    return f"{value:.{digits}f}" if value is not None else "—"


def _probability(value: float) -> str:
    return f"{value:.2g}" if value < 0.0001 else _format(value, 4)


def _pooled(settings: list[SettingResult], first: int, last: int) -> float | None:
    known = [(row["gross_bp"], row["trades"]) for row in settings[2 * (first - 1) : 2 * last]]
    n = sum(trades for _, trades in known)
    return sum(gross * trades for gross, trades in known if gross is not None) / n if n else None


def _rank(row: SettingResult) -> float:
    value = row["daily_net_t"]
    return float("-inf") if value is None else value


def _report(families: dict[str, RootResult], decision: Decision, code: str) -> str:
    title = "# TA-SCAN wave 2 · Codex independent screen"
    heading = "## Readings fixed before scoring"
    _, found, fixed = (OUTPUT / "REPORT.md").read_text(encoding="utf-8").partition(heading)
    if not found:
        raise ValueError("REPORT.md must contain the readings fixed before scoring")
    promoted = decision["advance_to_l1"]
    outcome = (
        f"**Advance to L1** · {', '.join(promoted)}."
        if promoted
        else "**TA-SCAN wave 2 stops at L0.** No ZN setting passes the registered gate."
    )
    leads = ", ".join(f"{tag} ({', '.join(roots)})" for tag, roots in decision["leads"].items())
    lines = [
        title,
        "",
        "## Results",
        "",
        outcome,
        f"Cross-contract leads at the RW threshold · {leads or 'none'}.",
        "",
        f"Run `{RUN}` · code `{code}` · 90 settings per contract · 450 trials · "
        f"registered combined count **{COMBINED_COUNT:,}**.",
        "",
        "| Root | Sessions | RW rejections | BH q ≤ 0.10 | SPA p | Highest daily net t | Net t |",
        "|---|---:|---:|---:|---:|---|---:|",
    ]
    for root, family in families.items():
        best = max(family["settings"], key=_rank)
        lines.append(
            f"| {root} | {family['sessions']:,} | {family['rw_rejections']} | "
            f"{family['bh_discoveries']} | "
            f"{_probability(family['spa_p'])} | {_tag(best)} | {_format(best['daily_net_t'], 2)} |"
        )
    lines.extend(
        [
            "",
            "### ZN settings",
            "",
            "Gross, net and validation MDE are in yield bp per trade. Daily MDE is in yield bp "
            "per eligible session. A dagger marks a same-day adaptation.",
            "",
            "| Rule / variant | Trades | Gross | Net | Daily net t | RW p | BH q | Val. MDE | "
            "Daily MDE |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in sorted(families["ZN"]["settings"], key=_rank, reverse=True):
        label = _tag(row) + (" †" if row["adapted"] else "")
        lines.append(
            f"| {label} | {row['trades']:,} | {_format(row['gross_bp'])} | "
            f"{_format(row['net_bp'])} | "
            f"{_format(row['daily_net_t'], 2)} | {_probability(row['rw_p'])} | "
            f"{_probability(row['q_bh'])} | "
            f"{_format(row['validation_mde_bp'])} | {_format(row['validation_daily_mde_bp'], 4)} |"
        )
    lines.extend(
        [
            "",
            "### Gross by rule group",
            "",
            "Trade-weighted gross yield bp per trade, pooling both calendar variants.",
            "",
            "| Rule group | ZF | ZN | TN | ZB | UB |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for label, start, end in GROUPS:
        values = [_format(_pooled(families[root]["settings"], start, end)) for root in ROOTS]
        lines.append(f"| {label} (W{start:02d}-W{end:02d}) | {' | '.join(values)} |")
    diagnostic = families["ZN"]["diagnostics"]
    lines.extend(
        [
            "",
            "### ZN rule diagnostics",
            "",
            "| Diagnostic | Observations | Gross bp, ticks or fraction | Net bp |",
            "|---|---:|---:|---:|",
        ]
    )
    for label, values_by_metric in diagnostic.items():
        value = values_by_metric.get(
            "gross_bp", values_by_metric.get("fraction", values_by_metric.get("mean_ticks"))
        )
        n = values_by_metric.get("trades", values_by_metric.get("n"))
        lines.append(
            f"| {label} | {n} | {_format(value)} | {_format(values_by_metric.get('net_bp'))} |"
        )
    lines.extend(
        [
            "",
            "The W42 alternative keeps the same entries and protection and uses the scheduled "
            "flat in place of the target. The W26 and W37 fractions compare filled signals "
            "with the first IB break and the R08 close-location threshold respectively.",
            "",
            "Development only. The validation MDE is a projection. Minute OHLC leaves "
            "within-minute sequencing and executable volume uncertain. The JSON includes "
            "the count of scheduled flats valued from an earlier print.",
            "",
            heading + fixed.rstrip(),
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    """Run the frozen extract and write the report, aggregate results and trial records."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    path = Path(os.environ["USTALPHA_DATA_DIR"])
    models = load(path / "desk_cost.toml")
    families = {root: _root(path, root, models[root].round_trip_bp(DECISION_K)) for root in ROOTS}
    code = sha256(b"".join(file.read_bytes() for file in sorted(OUTPUT.glob("*.py")))).hexdigest()[
        :16
    ]
    decision = _decision(families)
    results = {
        "run_id": RUN,
        "code": code,
        "extract": EXTRACT,
        "sample": "development",
        "settings_per_contract": len(SETTINGS),
        "wave2_trial_count": len(SETTINGS) * len(ROOTS),
        "registered_combined_count": COMBINED_COUNT,
        "bootstrap": {
            "lags": LAGS,
            "mean_block_sessions": MEAN_BLOCK,
            "draws": DRAWS,
            "seed": SEED,
        },
        "families": families,
        "decision": decision,
    }
    report = _report(families, decision, code)
    trials = _trial_lines(families, code)
    (OUTPUT / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (OUTPUT / "trials.jsonl").write_text(trials, encoding="utf-8")
    (OUTPUT / "REPORT.md").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
