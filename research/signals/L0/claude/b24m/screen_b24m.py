"""L0 batch 24 screen (Claude agent M): LBASIS-2 H1 and LBASIS-1 H1 on the recent window 2023-2024.

Binding: ``research/signals/L0/batch_2026-12-08_b24_recent.md``. The rules are frozen copies:
R1 ``LBASIS-2/H1/irr20`` is batch 19c (``../b19c/screen_b19c.py``) and R2 ``LBASIS-1/H1/uncond10``
is batch 19 B1 H1 (``../b19main/screen_b19main.py``); both modules are imported unchanged. The
calendar rulings below (``RULINGS_24``) were written before any 2023-2024 return was computed.
Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b24m/screen_b24m.py

Reads only 2023-01-01..2024-12-31 (each rule once); nothing dated 2025 or later. Writes
``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price level, no
trade ledger, no desk-cost parameter, no null value.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from runpy import run_path
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.cashrv import financing, pnl, windows
from ustalpha.config import REPO_ROOT
from ustalpha.data import basis as basis_data
from ustalpha.eval import desk_cost


def _load(name: str, folder: str, filename: str) -> ModuleType:
    path = Path(__file__).resolve().parent.parent / folder / filename
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {filename}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


s19c: Final = _load("screen_b19c", "b19c", "screen_b19c.py")
sb: Final = s19c.sb

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r3-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "recent"
TRIAL_SAMPLE: Final = "validation"  # ustalpha.decisions does not accept "recent" (coordinator)
TRIAL_NOTE: Final = "recent 2023-2024"
START: Final = date(2023, 1, 1)
END: Final = date(2024, 12, 31)
YEARS: Final = (2023, 2024)


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """A frozen rule: candidate id, the 20 bp filter and the daily marking fix."""

    candidate_id: str
    irr_filter: bool
    marking_fix: bool


RULES: Final = (
    Rule(candidate_id="LBASIS-2/H1/irr20", irr_filter=True, marking_fix=True),
    Rule(candidate_id="LBASIS-1/H1/uncond10", irr_filter=False, marking_fix=False),
)

RULINGS_24: Final = (
    "R40 Rules unchanged: R1 = batch 19c LBASIS-2 H1 with its rulings R30-R38 (20 bp filter on "
    "the 13:00 decision row, early-close marking fix on the daily series); R2 = batch 19 B1 H1 "
    "with rulings R1-R19 (no filter; daily series over all sessions, as batch 19 registered it, "
    "with the marking-fix series reported beside it as a diagnostic). Both: CF hedge, 10 "
    "sessions, FND-2 rule, SOFR financing, desk-v1 four orders at USD 3k DV01, 18b spike rule.",
    "R41 Window: sessions are FedInvest survey dates 2023-01-03..2024-12-31; flat to flat; a "
    "trade whose scheduled exit is after the last session is not entered. Each rule is "
    "simulated once.",
    "R42 Holidays: the microstructure skill's bond_holidays for 2023-2025 plus Columbus and "
    "Veterans Days, minus any weekday on which FedInvest published 2023-2024 prices (the 19c "
    "construction).",
    "R43 Early closes: the 2023-2024 dates in cashrv.windows.EARLY_CLOSES, plus any FedInvest "
    "session on which no root has a 15:30 front futures mark (the futures market closed early; "
    "checked from data availability before any return: 2023-04-07 and 2024-03-29, both Good "
    "Fridays). Early closes take no entries, exits move to the next full session, and (R1 "
    "only) their daily P&L moves to the next full session.",
    "R44 Tests (each rule): mean daily net > 0 with floored t >= 1.0 (SE = max(iid, NW10, "
    "NW21)); daily net sum > 0 in 2023 and in 2024; mean daily net without the five best days "
    "> 0; mean gross per trade >= 3 x mean round trip; mean daily net under the cost stress "
    "(desk-v1 doubled, SOFR + 10 bp) > 0.",
    "R45 Diagnostics: by root and year; carry vs net-basis split (R19); financing effect = "
    "realized nightly SOFR minus the decision SOFR held flat (R36), by quarter; EOM-1 proxy = "
    "combo1 EOM-1 desk-net daily read to 2024-12-31 (R37, a trailing early-close value dropped "
    "as R37a). Trial rows use sample 'validation' with the note 'recent 2023-2024' because "
    "the trial validator does not accept 'recent'.",
)


# ---------------------------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------------------------


def recent_holidays(price_days: Sequence[date]) -> frozenset[date]:
    """R42: skill bond holidays plus Columbus/Veterans, minus days with FedInvest prices."""
    script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    bond_holidays = run_path(str(script))["bond_holidays"]
    base = {day for year in (2023, 2024, 2025) for day in bond_holidays(year)}
    observed = {
        day.date()
        for day in USFederalHolidayCalendar().holidays("2023-01-01", "2025-01-31")
        if day.month in (10, 11)
    }
    open_days = set(price_days)
    return frozenset(day for day in base | observed if day not in open_days)


def recent_early_closes(
    price_days: Sequence[date], marked_roots: Mapping[date, int]
) -> tuple[frozenset[date], list[date]]:
    """R43: listed early closes in the window plus sessions with no 15:30 futures mark."""
    listed = {d for d in windows.EARLY_CLOSES if START <= d <= END}
    added = sorted(d for d in price_days if marked_roots.get(d, 0) == 0 and d not in listed)
    return frozenset(listed | set(added)), added


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Output:
    """Aggregate results and finite trial rows for the two rules."""

    code: str
    results: dict[str, Any] = field(default_factory=dict)
    trials: list[dict[str, Any]] = field(default_factory=list)

    def trial(self, candidate: str, metric: str, value: float, *, unit: str, n_obs: int) -> None:
        """Append a finite trial row."""
        if not math.isfinite(float(value)):
            return
        self.trials.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": TRIAL_SAMPLE,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok",
                "note": TRIAL_NOTE,
            }
        )

    def record(self, candidate: str, verdict: Mapping[str, Any]) -> None:
        """Trial rows of one rule's tests and metrics."""
        m = verdict["metrics"]
        days, n = m["full_sessions"], m["trades"]
        units = {
            "trades": ("count", n),
            "net_daily_bp": ("bp", days),
            "net_daily_t": ("t", days),
            "usd_per_day_net": ("usd", days),
            "gross_daily_bp": ("bp", days),
            "gross_bp_per_trade": ("bp", n),
            "net_bp_per_trade": ("bp", n),
            "round_trip_bp_per_trade": ("bp", n),
            "gross_over_round_trip": ("ratio", n),
            "net_without_best_5_days_bp_per_day": ("bp", days - 5),
            "stress_net_daily_bp": ("bp", days),
            "net_2023_bp": ("bp", days),
            "net_2024_bp": ("bp", days),
        }
        for name, (unit, count) in units.items():
            self.trial(candidate, name, float(m[name]), unit=unit, n_obs=int(count))
        for test, state in verdict["tests"].items():
            self.trial(candidate, f"test_{test}", int(state), unit="bool", n_obs=days)

    def save(self) -> None:
        """Write results.json (no nulls) and trials.jsonl."""
        dropped: list[str] = []
        clean = s19c._clean(self.results, "", dropped)
        clean["non_finite_fields"] = dropped
        (OUT / "results.json").write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
        with (OUT / "trials.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in self.trials)


# ---------------------------------------------------------------------------------------------
# Window and rules
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Recent:
    """The recent window's book, basis rows and decision rows."""

    book: Any
    table: pd.DataFrame
    rows: pd.DataFrame


def load_recent(output: Output) -> Recent:
    """Read 2023-2024 inputs (bounded at read time), fix the calendar, build the book."""
    table = s19c.read_table(START, END)
    prices = windows.read_cash_prices(sample=SAMPLE)
    marks = basis_data.read_futures_marks(START, END, panel_version="v2")
    rates = financing.read_rates(sample=SAMPLE)
    price_days = sorted(set(pd.to_datetime(prices["date"]).dt.date))
    eod = marks.loc[
        marks["snapshot"].eq("eod")
        & marks["contract_position"].eq("front")
        & marks["futures_px"].notna()
    ]
    marked = eod.groupby(eod["session_date"].dt.date)["root"].nunique().to_dict()
    holidays = recent_holidays(price_days)
    early, added = recent_early_closes(price_days, marked)
    market = pnl.prepare_market(
        prices,
        {},
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=early,
        sample=SAMPLE,
    )
    calendar = sb.Calendar(
        sessions=market.sessions, full=frozenset(market.full_sessions), holidays=holidays
    )
    book = sb.Book(market=market, calendar=calendar, futures=sb.futures_series(marks))
    rows = sb.decision_rows(table)
    s19c.assert_sofr_clock(rows)
    last = {
        "basis_table": max(table["day"]),
        "fedinvest": max(price_days),
        "futures_marks": max(marks["session_date"]).date(),
        "sofr_effr": max(pd.to_datetime(rates["date"]).dt.date),
    }
    if any(day > END for day in last.values()):
        msg = f"a source read past {END}: {last}"
        raise AssertionError(msg)
    output.results["last_dates_read"] = {k: v.isoformat() for k, v in last.items()}
    output.results["calendar"] = {
        "sessions": len(market.sessions),
        "full_sessions": len(market.full_sessions),
        "early_closes": sorted(str(d) for d in early),
        "early_closes_added_from_data": [str(d) for d in added],
        "listed_early_closes_without_futures_mark": sorted(
            str(d) for d in early if marked.get(d, 0) == 0 and d not in added
        ),
        "holidays_in_window": sorted(str(d) for d in holidays if START <= d <= END),
    }
    output.save()
    return Recent(book=book, table=table, rows=rows)


def run_rule(output: Output, recent: Recent, rule: Rule) -> tuple[Any, pd.Series]:
    """Slate and round trips first (saved), then the single simulation, tests and diagnostics."""
    book, cal = recent.book, recent.book.calendar
    intents = sb.b1_intents(recent.rows, cal, sb.B1_VARIANTS[0])
    if rule.irr_filter:
        intents = s19c.filter_intents(intents)
    trades, skipped = sb.fill_b1(book, intents, 10)
    block: dict[str, Any] = {
        "slate": {
            "intents": len(intents),
            "trades": len(trades),
            "by_root": {r: sum(t.intent.root == r for t in trades) for r in sb.ROOTS},
            "skipped": dict(skipped),
            "round_trips_bp_by_root": sb.round_trips(book, trades),
        }
    }
    output.results[rule.candidate_id] = block
    output.save()
    run = sb.simulate_b1(book, trades)
    sessions = cal.sessions
    full = cal.full if rule.marking_fix else frozenset(sessions)
    verdict = s19c.score(run, sessions, full, list(YEARS))
    block["result"] = verdict
    if not rule.marking_fix:
        block["diag_with_marking_fix"] = s19c.score(run, sessions, cal.full, list(YEARS))
    if len(run.trades):
        block["by_root"] = sb.group_table(run.trades, ["root"])
        block["by_year"] = sb.group_table(run.trades, ["year"])
        block["by_root_year"] = sb.group_table(run.trades, ["root", "year"])
        block["forced_exits"] = int(run.trades["forced"].sum())
        block["carry_basis_split"] = sb.carry_split(book, recent.table, run)
        sofr = recent.rows.set_index(["root", "day"])["sofr_bp"]
        decision_sofr = [float(sofr.loc[(t.intent.root, t.entry)]) for t in trades]
        block["financing_effect"] = s19c.hiking_summary(
            s19c.hiking_effect(book, trades, run), decision_sofr
        )
        block["spread_buckets"] = spread_table(run)
    output.record(rule.candidate_id, verdict)
    daily = s19c.to_full_sessions(run.daily["net_bp"], sessions, full)
    output.save()
    return run, daily


def spread_table(run: Any) -> dict[str, Any]:
    """Net per trade by decision spread (IRR - SOFR) bucket, diagnostic."""
    bins = pd.cut(
        run.trades["spread_bp"].astype(float), [-np.inf, -20, 0, 20, 50, np.inf], right=False
    )
    return {
        str(k): {
            "trades": len(g),
            "gross_bp_per_trade": float(g["gross_bp"].mean()),
            "net_bp_per_trade": float(g["net_bp"].mean()),
        }
        for k, g in run.trades.groupby(bins, observed=True)
    }


def eom_correlation(
    daily: pd.Series, sessions: Sequence[date], full: frozenset[date]
) -> dict[str, Any]:
    """R45: Pearson of a rule's daily net with the EOM-1 proxy on the same daily grid."""
    eom = s19c.read_eom(END)
    proxy = s19c.to_full_sessions(
        eom.reindex(list(sessions)).fillna(0.0), sessions, full, strict=False
    )
    return {
        "corr": float(daily.corr(proxy.reindex(daily.index))),
        "eom1_nonzero_days": int(proxy.ne(0).sum()),
        "eom1_last_date_read": max(eom.index).isoformat(),
    }


def figures(daily: Mapping[str, pd.Series], blocks: Mapping[str, Any]) -> None:
    """Figure 1: cumulative daily net per rule; figure 2: net sum by root and year per rule."""
    fig = Figure(figsize=(8, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    for label, series in daily.items():
        axis.plot(
            pd.to_datetime(list(series.index)), series.cumsum().to_numpy(), lw=1.2, label=label
        )
    axis.axhline(0, color="grey", lw=0.6)
    axis.set(
        title="Recent window 2023-2024: cumulative daily net",
        xlabel="Session",
        ylabel="Cumulative net, bp per USD 3k DV01 unit",
    )
    axis.legend(frameon=False, fontsize=8, loc="upper left")
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=150, bbox_inches="tight")
    fig = Figure(figsize=(9, 4))
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2, sharey=True)
    width = 0.35
    for axis, (label, block) in zip(axes, blocks.items(), strict=True):
        table = block.get("by_root_year", {})
        for k, year in enumerate(YEARS):
            values = [table.get(f"{r}/{year}", {}).get("net_sum_bp", 0.0) for r in sb.ROOTS]
            axis.bar(np.arange(len(sb.ROOTS)) + (k - 0.5) * width, values, width, label=str(year))
        axis.axhline(0, color="grey", lw=0.6)
        axis.set_xticks(np.arange(len(sb.ROOTS)), sb.ROOTS)
        axis.set(title=label, xlabel="Root")
        axis.legend(frameon=False, fontsize=8)
    axes[0].set_ylabel("Net sum, bp per USD 3k DV01 unit")
    fig.savefig(OUT / "fig2_net_by_root_year.png", dpi=150, bbox_inches="tight")


def main() -> int:
    """Both rules on the recent window, each simulated once."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output = Output(code=code)
    output.results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [START.isoformat(), END.isoformat()],
        "cost_id": COST_ID,
        "code_sha256": code,
        "b19c_sha256": hashlib.sha256(Path(s19c.__file__).read_bytes()).hexdigest(),
        "b19main_sha256": hashlib.sha256(Path(sb.__file__).read_bytes()).hexdigest(),
        "rulings_batch19": list(sb.RULINGS),
        "rulings_batch19c": list(s19c.RULINGS_19C),
        "rulings_batch24": list(RULINGS_24),
    }
    recent = load_recent(output)
    cal = recent.book.calendar
    daily: dict[str, pd.Series] = {}
    for rule in RULES:
        _, series = run_rule(output, recent, rule)
        daily[rule.candidate_id] = series
        full = cal.full if rule.marking_fix else frozenset(cal.sessions)
        output.results[rule.candidate_id]["eom1_proxy"] = eom_correlation(
            series, cal.sessions, full
        )
        output.save()
    output.results["corr_r1_r2_daily_net"] = float(
        daily[RULES[0].candidate_id].corr(
            daily[RULES[1].candidate_id].reindex(daily[RULES[0].candidate_id].index)
        )
    )
    figures(daily, {r.candidate_id: output.results[r.candidate_id] for r in RULES})
    output.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
