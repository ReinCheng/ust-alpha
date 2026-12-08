"""L0 batch 24b screen (Claude agent M): LBASIS-1 H1 with the weekly-cohort statistic.

Binding: ``research/signals/L0/batch_2026-12-08_b24b_lbasis1.md``. The rule is batch 19 B1 H1
(``../b19main/screen_b19main.py``, rulings R1-R19) unchanged; the windows are built with the batch
19c and 24 code (``../b19c``, ``../b24m``, imported unchanged). The rulings added here
(``RULINGS_24B``) were written before any validation return of this rule was computed. Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b24b/screen_b24b.py

Development 2018-2020 and recent 2023-2024 are recomputed from the screened trade lists (reported
only); validation 2021-2022 is the test, read once for this rule (nothing dated 2023 or later in
that read). Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file:
no price level, no trade ledger, no desk-cost parameter, no null value.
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
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.cashrv import financing, pnl, windows
from ustalpha.data import basis as basis_data
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import long_run_sd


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


s24: Final = _load("screen_b24m", "b24m", "screen_b24m.py")
s19c: Final = s24.s19c
sb: Final = s24.sb

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r4-20261208"
COST_ID: Final = "desk-v1"
CANDIDATE: Final = "LBASIS-1/H1/uncond10"
NW_LAG: Final = 2
WINDOWS: Final = (
    ("development", date(2018, 1, 2), date(2020, 12, 31)),
    ("recent", date(2023, 1, 1), date(2024, 12, 31)),
    ("validation", date(2021, 1, 1), date(2022, 12, 31)),
)

RULINGS_24B: Final = (
    "R50 Rule: batch 19 B1 H1 with rulings R1-R19, unchanged (every full session, each of ZT, "
    "ZF, ZN, TN, ZB, UB, front CTD from the 11:30 survey row available by 13:00, long USD 3k "
    "DV01 of the CTD against CF-weighted futures, 15:30 fills with the 18b spike rule, 10 "
    "sessions, FND-2 rule, SOFR financing, desk-v1 four orders).",
    "R51 Calendars: development uses its screened calendar (cash-lane development holidays and "
    "early closes, as batch 19); recent uses batch 24's R42-R43; validation uses batch 19c's "
    "R33 holidays and SIFMA early closes plus R43: any FedInvest session on which no root has a "
    "15:30 front futures mark is an early close (expected: 2021-04-02, Good Friday). The added "
    "dates are reported.",
    "R52 Cohort statistic: each trade belongs to the ISO week (ISO year and week number) of its "
    "entry session; a cohort's value is the mean net bp per trade of its trades; weeks without "
    "trades are not cohorts. The statistic is the mean over cohorts in time order; its SE is "
    "the Newey-West (Bartlett) long-run SD with lag 2 divided by sqrt(number of cohorts); "
    "t = mean / SE. Pooled 2018-2024 concatenates the three windows' cohorts in time order. By "
    "root: the same statistic on that root's trades only.",
    "R53 Test (validation decides): cohort mean > 0 and cohort t >= 1.0; mean net per trade > 0 "
    "among trades entered in 2021 and among trades entered in 2022; mean gross per trade >= 3 x "
    "mean round trip per trade; mean cost-stress net per trade > 0 (desk-v1 doubled on all four "
    "orders and SOFR + 10 bp on every financed night, summed over the trade). Development and "
    "recent are reported with the same numbers (their years in place of 2021-2022).",
    "R54 Trial rows: candidate LBASIS-1/H1/uncond10, run claude-r4-20261208, sample "
    "'development', 'validation' or 'recent'; finite values only; results.json has no nulls.",
)


# ---------------------------------------------------------------------------------------------
# The cohort statistic
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Cohorts:
    """Mean over weekly entry cohorts with a Newey-West lag-2 standard error."""

    cohorts: int
    mean_bp: float
    se_bp: float
    t: float


def weekly_cohorts(entries: Sequence[date], net_bp: Sequence[float]) -> pd.Series:
    """R52: mean net bp per trade by ISO week of entry, in time order."""
    frame = pd.DataFrame({"entry": list(entries), "net": np.asarray(net_bp, dtype=float)})
    iso = [d.isocalendar() for d in frame["entry"]]
    frame = frame.assign(week=[(i.year, i.week) for i in iso])
    return frame.groupby("week", sort=True)["net"].mean()


def cohort_stat(values: Sequence[float] | pd.Series, lag: int = NW_LAG) -> Cohorts:
    """R52: mean of cohort values, NW (Bartlett, ``lag``) SE and t."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n < 3:
        return Cohorts(cohorts=n, mean_bp=math.nan, se_bp=math.nan, t=math.nan)
    se = long_run_sd(v, lag=lag) / math.sqrt(n)
    mean = float(v.mean())
    return Cohorts(cohorts=n, mean_bp=mean, se_bp=se, t=mean / se if se > 0 else math.nan)


def cohort_block(trades: pd.DataFrame) -> dict[str, Any]:
    """Cohort statistic of a trade table (entry, net_bp), with its trade count."""
    if trades.empty:
        return {"cohorts": 0, "trades": 0}
    series = weekly_cohorts(list(trades["entry"]), trades["net_bp"])
    stat = cohort_stat(series)
    return {
        "cohorts": stat.cohorts,
        "trades": len(trades),
        "mean_bp": stat.mean_bp,
        "se_bp": stat.se_bp,
        "t": stat.t,
        "share_positive_cohorts": float((series > 0).mean()),
    }


def gate_block(trades: pd.DataFrame, years: Sequence[int]) -> dict[str, Any]:
    """R53: the four tests and their numbers on one window's trades."""
    cohort = cohort_block(trades)
    year = trades["entry"].map(lambda d: d.year)
    by_year = {str(y): float(trades.loc[year == y, "net_bp"].mean()) for y in years}
    gross = float(trades["gross_bp"].mean())
    cost = float(trades["cost_bp"].mean())
    stress = float(trades["stress_net_bp"].mean())
    tests = {
        "cohort_mean_positive_and_t_ge_1": bool(cohort["mean_bp"] > 0 and cohort["t"] >= 1.0),
        "net_per_trade_positive_each_year": bool(
            all(math.isfinite(v) and v > 0 for v in by_year.values())
        ),
        "gross_ge_3x_round_trip": bool(gross >= 3 * cost),
        "cost_stress_net_per_trade_positive": bool(stress > 0),
    }
    return {
        "tests": tests,
        "passes_all": all(tests.values()),
        "cohort": cohort,
        "metrics": {
            "trades": len(trades),
            "gross_bp_per_trade": gross,
            "net_bp_per_trade": float(trades["net_bp"].mean()),
            "round_trip_bp_per_trade": cost,
            "gross_over_round_trip": gross / cost if cost > 0 else math.nan,
            "stress_net_bp_per_trade": stress,
            "usd_per_trade_net": float(trades["net_bp"].mean()) * sb.DV01_USD,
            "hit_rate_net": float((trades["net_bp"] > 0).mean()),
            **{f"net_bp_per_trade_{y}": v for y, v in by_year.items()},
        },
    }


# ---------------------------------------------------------------------------------------------
# Windows
# ---------------------------------------------------------------------------------------------


class _Sink:
    """Minimal results holder for the batch 24 loader (its save is a no-op here)."""

    def __init__(self) -> None:
        self.results: dict[str, Any] = {}

    def save(self) -> None:
        """Nothing to write: the caller copies the calendar and last dates."""


def load_validation() -> tuple[Any, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """R51: validation inputs bounded to 2022-12-31; 19c calendar plus the R43 additions."""
    start, end = date(2021, 1, 1), date(2022, 12, 31)
    table = s19c.read_table(start, end)
    prices = windows.read_cash_prices(sample="validation")
    marks = basis_data.read_futures_marks(start, end, panel_version="v2")
    rates = financing.read_rates(sample="validation")
    price_days = sorted(set(pd.to_datetime(prices["date"]).dt.date))
    eod = marks.loc[
        marks["snapshot"].eq("eod")
        & marks["contract_position"].eq("front")
        & marks["futures_px"].notna()
    ]
    marked = eod.groupby(eod["session_date"].dt.date)["root"].nunique().to_dict()
    added = sorted(
        d for d in price_days if marked.get(d, 0) == 0 and d not in s19c.VALIDATION_EARLY_CLOSES
    )
    early = frozenset(s19c.VALIDATION_EARLY_CLOSES | set(added))
    holidays = s19c.validation_holidays(price_days)
    market = pnl.prepare_market(
        prices,
        {},
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=early,
        sample="validation",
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
        "sofr": max(pd.to_datetime(rates["date"]).dt.date),
    }
    if any(day > end for day in last.values()):
        msg = f"a validation source read past {end}: {last}"
        raise AssertionError(msg)
    info = {
        "last_dates_read": {k: v.isoformat() for k, v in last.items()},
        "early_closes_added_r43": [str(d) for d in added],
        "sessions": len(market.sessions),
        "full_sessions": len(market.full_sessions),
    }
    return book, table, rows, info


def load(sample: str) -> tuple[Any, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """The book, basis rows and decision rows of one window, with read and calendar info."""
    if sample == "development":
        window, report = s19c.load_window("development", date(2018, 1, 2), date(2020, 12, 31))
        info = {
            "last_dates_read": window.last_dates,
            "sessions": len(window.book.calendar.sessions),
            "full_sessions": len(window.book.calendar.full),
            "sessions_without_any_15_30_mark": report["full_sessions_without_any_mark"],
        }
        return window.book, window.table, window.rows, info
    if sample == "recent":
        sink = _Sink()
        recent = s24.load_recent(sink)
        info = {
            "last_dates_read": sink.results["last_dates_read"],
            "early_closes_added_r43": sink.results["calendar"]["early_closes_added_from_data"],
            "sessions": sink.results["calendar"]["sessions"],
            "full_sessions": sink.results["calendar"]["full_sessions"],
        }
        return recent.book, recent.table, recent.rows, info
    return load_validation()


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Output:
    """Aggregate results and finite trial rows for the three samples."""

    code: str
    results: dict[str, Any] = field(default_factory=dict)
    trials: list[dict[str, Any]] = field(default_factory=list)

    def trial(self, sample: str, metric: str, value: float, *, unit: str, n_obs: int) -> None:
        """Append a finite trial row."""
        if not math.isfinite(float(value)):
            return
        self.trials.append(
            {
                "candidate_id": CANDIDATE,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok",
                "note": "test" if sample == "validation" else "reported only",
            }
        )

    def record(self, sample: str, block: Mapping[str, Any]) -> None:
        """Trial rows of one window's cohort statistic, metrics and tests."""
        c, m = block["cohort"], block["metrics"]
        self.trial(sample, "cohort_mean_bp", c["mean_bp"], unit="bp", n_obs=c["cohorts"])
        self.trial(sample, "cohort_t_nw2", c["t"], unit="t", n_obs=c["cohorts"])
        for name, value in m.items():
            unit = (
                "count"
                if name == "trades"
                else "usd"
                if name.startswith("usd")
                else "ratio"
                if name in {"gross_over_round_trip", "hit_rate_net"}
                else "bp"
            )
            self.trial(sample, name, float(value), unit=unit, n_obs=m["trades"])
        for test, state in block["tests"].items():
            self.trial(sample, f"test_{test}", int(state), unit="bool", n_obs=m["trades"])

    def save(self) -> None:
        """Write results.json (no nulls) and trials.jsonl."""
        dropped: list[str] = []
        clean = s19c._clean(self.results, "", dropped)
        clean["non_finite_fields"] = dropped
        (OUT / "results.json").write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
        with (OUT / "trials.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in self.trials)


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def run_window(output: Output, sample: str, start: date, end: date) -> pd.DataFrame:
    """Slate and round trips (saved), then one simulation, the tests and the breakdowns."""
    book, table, rows, info = load(sample)
    trades, skipped = sb.fill_b1(book, sb.b1_intents(rows, book.calendar, sb.B1_VARIANTS[0]), 10)
    block: dict[str, Any] = {
        "calendar_and_reads": info,
        "slate": {
            "trades": len(trades),
            "by_root": {r: sum(t.intent.root == r for t in trades) for r in sb.ROOTS},
            "skipped": dict(skipped),
            "round_trips_bp_by_root": sb.round_trips(book, trades),
        },
    }
    output.results[sample] = block
    output.save()
    run = sb.simulate_b1(book, trades)
    frame = run.trades
    years = list(range(start.year, end.year + 1))
    result = gate_block(frame, years)
    block |= result
    block["by_root"] = {
        root: gate_block(group, years) | {"cohort": cohort_block(group)}
        for root, group in frame.groupby("root")
    }
    block["by_year"] = sb.group_table(frame, ["year"])
    block["carry_basis_split"] = sb.carry_split(book, table, run)
    daily = s19c.score(run, book.calendar.sessions, book.calendar.full, years)["metrics"]
    block["daily_view_with_marking_fix"] = {
        k: daily[k] for k in ("net_daily_bp", "net_daily_t", "daily_sd_bp", "usd_per_day_net")
    }
    output.record(sample, result)
    output.save()
    return frame.assign(sample=sample)


def figures(trades: pd.DataFrame) -> None:
    """Figure 1: weekly cohort means over 2018-2024; figure 2: net per trade by root and year."""
    fig = Figure(figsize=(9, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    ordered = trades.sort_values("entry")
    series = weekly_cohorts(list(ordered["entry"]), ordered["net_bp"])
    weeks = [date.fromisocalendar(y, w, 1) for y, w in series.index]
    axis.bar(pd.to_datetime(weeks), series.to_numpy(), width=5, color="tab:blue")
    axis.plot(
        pd.to_datetime(weeks), series.rolling(13, min_periods=4).mean().to_numpy(), color="black"
    )
    axis.axhline(0, color="grey", lw=0.6)
    axis.axvspan(pd.Timestamp("2021-01-01"), pd.Timestamp("2022-12-31"), color="orange", alpha=0.1)
    axis.set(
        title="LBASIS-1 H1: weekly entry cohorts (shaded: validation 2021-2022)",
        xlabel="ISO week of entry",
        ylabel="Mean net bp per trade (line: 13-week mean)",
    )
    fig.savefig(OUT / "fig1_weekly_cohorts.png", dpi=150, bbox_inches="tight")
    fig = Figure(figsize=(9, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    table = trades.assign(year=trades["entry"].map(lambda d: d.year))
    pivot = table.pivot_table(index="root", columns="year", values="net_bp", aggfunc="mean")
    pivot = pivot.reindex(list(sb.ROOTS))
    width = 0.8 / len(pivot.columns)
    for k, year in enumerate(pivot.columns):
        offset = (k - (len(pivot.columns) - 1) / 2) * width
        axis.bar(np.arange(len(pivot)) + offset, pivot[year].to_numpy(), width, label=str(year))
    axis.axhline(0, color="grey", lw=0.6)
    axis.set_xticks(np.arange(len(pivot)), list(pivot.index))
    axis.set(
        title="LBASIS-1 H1: net bp per trade by root and entry year",
        xlabel="Root",
        ylabel="Net bp per trade",
    )
    axis.legend(frameon=False, fontsize=7, ncols=7)
    fig.savefig(OUT / "fig2_net_by_root_year.png", dpi=150, bbox_inches="tight")


def main() -> int:
    """Development and recent (reported), then validation (the test, read once)."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output = Output(code=code)
    output.results = {
        "run_id": RUN_ID,
        "candidate_id": CANDIDATE,
        "cost_id": COST_ID,
        "code_sha256": code,
        "b19main_sha256": hashlib.sha256(Path(sb.__file__).read_bytes()).hexdigest(),
        "b19c_sha256": hashlib.sha256(Path(s19c.__file__).read_bytes()).hexdigest(),
        "b24m_sha256": hashlib.sha256(Path(s24.__file__).read_bytes()).hexdigest(),
        "rulings_batch19": list(sb.RULINGS),
        "rulings_batch24b": list(RULINGS_24B),
    }
    frames = [run_window(output, sample, start, end) for sample, start, end in WINDOWS]
    pooled = pd.concat(frames, ignore_index=True).sort_values("entry", ignore_index=True)
    output.results["pooled_2018_2024"] = {
        "cohort": cohort_block(pooled),
        "net_bp_per_trade": float(pooled["net_bp"].mean()),
        "by_root": {root: cohort_block(group) for root, group in pooled.groupby("root")},
        "by_entry_year": {
            str(y): float(g["net_bp"].mean())
            for y, g in pooled.groupby(pooled["entry"].map(lambda d: d.year))
        },
    }
    figures(pooled)
    output.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
