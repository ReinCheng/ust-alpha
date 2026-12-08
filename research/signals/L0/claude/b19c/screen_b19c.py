"""L0 batch 19c screen (Claude): LBASIS-2 H1, long basis only when implied repo - SOFR >= 20 bp.

Binding: ``research/signals/L0/batch_2026-12-08_b19c_basis.md`` (rule frozen there) and, for the
B1 H1 machinery, ``batch_2026-12-08_b19_basis.md`` through the batch 19 main screen's code
(``../b19main/screen_b19main.py``, imported unchanged; its rulings R1-R19 stand). The rulings added
here (``RULINGS_19C``) were written before any validation return was computed. Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b19c/screen_b19c.py

Reads development 2018-01-02..2020-12-31 (in-sample, reported only) and validation
2021-01-01..2022-12-31 (the test, read once); nothing dated 2023 or later. Writes ``results.json``,
``trials.jsonl`` and two aggregate figures next to this file: no price level, no trade ledger, no
desk-cost parameter, no null value.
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

from ustalpha.cashrv import cards, financing, pnl, windows
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import basis as basis_data
from ustalpha.eval import desk_cost


def _load_main() -> ModuleType:
    path = Path(__file__).resolve().parent.parent / "b19main" / "screen_b19main.py"
    spec = importlib.util.spec_from_file_location("screen_b19main", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load the batch 19 engine from {path.name}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules["screen_b19main"] = module
    spec.loader.exec_module(module)
    return module


sb: Final = _load_main()
ENGINE_PATH: Final = Path(sb.__file__)

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r2-20261208"
COST_ID: Final = "desk-v1"
CANDIDATE: Final = "LBASIS-2/H1/irr20"
THRESHOLD_BP: Final = 20.0
DEV: Final = ("development", date(2018, 1, 2), date(2020, 12, 31))
VAL: Final = ("validation", date(2021, 1, 1), date(2022, 12, 31))
# SIFMA-recommended 2 p.m. closes in the validation window (cash lane convention of batch 18b).
VALIDATION_EARLY_CLOSES: Final = frozenset(
    date.fromisoformat(day)
    for day in (
        "2021-04-01",
        "2021-05-28",
        "2021-07-02",
        "2021-11-26",
        "2021-12-23",
        "2021-12-31",
        "2022-04-14",
        "2022-05-27",
        "2022-07-01",
        "2022-11-25",
        "2022-12-23",
        "2022-12-30",
    )
)

RULINGS_19C: Final = (
    "R30 Engine: batch 19 main screen code and rulings R1-R19 unchanged (CF hedge, 11:30 survey "
    "decision row available by 13:00, 15:30 fills with the 18b spike rule, 10-session hold, "
    "FND-2 rule, SOFR financing, desk-v1 four orders at USD 3k DV01).",
    "R31 Filter: an H1 intent is taken only if its decision row's ctd_irr_minus_sofr_bp >= 20. "
    "That column is the CTD implied repo minus the latest SOFR fixing whose publication time "
    "is at or before the row's available_at (13:00 New York for survey rows); the run asserts "
    "sofr_available_at <= 13:00 of the session. A missing spread means no trade.",
    "R32 Windows: each window is simulated flat to flat on its own sessions (FedInvest survey "
    "dates in the window); a trade whose scheduled exit falls after the window's last session "
    "is not entered. Development and validation never share a trade.",
    "R33 Validation calendar: holidays = the microstructure skill's bond_holidays for 2021-2023 "
    "plus Columbus and Veterans Days (the development construction), minus any weekday on which "
    "FedInvest published validation prices (an open bond market). Early closes = the SIFMA 2 "
    "p.m. list in VALIDATION_EARLY_CLOSES (no entries; exits move to the next full session, as "
    "in development). The run reports which of them lack a 15:30 futures mark and any other "
    "session where every root lacks one.",
    "R34 Marking fix (daily series only): the P&L booked on an early-close session is moved to "
    "the next full session of the same window; the daily series has one row per full session "
    "and its mean is over full sessions. An early close with no later full session in the "
    "window must carry zero P&L (asserted). Trade P&L is unchanged.",
    "R35 Tests (validation decides; development is reported the same way, deciding nothing): "
    "(1) mean daily net > 0 and floored t >= 1.0, SE = max(iid, NW lag 10, NW lag 21); (2) "
    "daily net sum > 0 in each calendar year of the window (2021 and 2022); (3) mean daily net "
    "with the five largest daily values removed > 0; (4) mean gross per trade >= 3 x mean round "
    "trip per trade; (5) mean daily net under the cost stress (desk-v1 doubled on all four "
    "orders, SOFR + 10 bp on every financed night) > 0.",
    "R36 Hiking effect: per trade, realized financing (the nightly SOFR path actually paid) minus "
    "financing at the decision row's SOFR held flat over the same nights, on the entry dirty "
    "price, in bp per unit of CTD DV01; reported by year and quarter with the mean SOFR change "
    "over the hold.",
    "R37 EOM-1 proxy: the combo1 daily replay of EOM-1 (desk_net_bp, rule EOM-1) read to "
    "2022-12-31, zero on days without a value, moved to full sessions like R34; Pearson with "
    "the validation daily net.",
    "R37a (added after a first validation run stopped in this diagnostic, after the tests were "
    "computed and saved; diagnostic only): the EOM-1 proxy value on a trailing early close "
    "(2022-12-30) has no later full session and is dropped.",
    "R38 Output: results.json drops non-finite numbers (listed in 'non_finite_fields'); "
    "trials.jsonl rows are finite only, with sample 'development' or 'validation'.",
)


# ---------------------------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------------------------


def read_table(start: date, end: date) -> pd.DataFrame:
    """Basis rows of one window (annual partitions of the window only), with civil columns."""
    columns = [*sb.BASIS_COLUMNS, "sofr_available_at"]
    frame = pd.concat(
        [
            pd.read_parquet(
                basis_data.BASIS_PATH / f"year={year}" / "part.parquet",
                columns=columns,
                filters=[("session_date", "<=", pd.Timestamp(end))],
            )
            for year in range(start.year, end.year + 1)
        ],
        ignore_index=True,
    )
    frame = frame.loc[frame["session_date"].between(pd.Timestamp(start), pd.Timestamp(end))]
    return frame.assign(
        day=frame["session_date"].dt.date,
        cm=frame["contract_month"].dt.date,
        delivery=pd.to_datetime(frame["last_delivery_date"]).dt.date,
        maturity_day=frame["maturity"].dt.date,
    ).reset_index(drop=True)


def validation_holidays(price_days: Sequence[date]) -> frozenset[date]:
    """R33: skill bond holidays plus Columbus/Veterans, minus days with FedInvest prices."""
    script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    bond_holidays = run_path(str(script))["bond_holidays"]
    base = {day for year in (2021, 2022, 2023) for day in bond_holidays(year)}
    observed = {
        day.date()
        for day in USFederalHolidayCalendar().holidays("2021-01-01", "2023-01-31")
        if day.month in (10, 11)
    }
    open_days = set(price_days)
    return frozenset(day for day in base | observed if day not in open_days)


def filter_intents(intents: Sequence[Any], threshold: float = THRESHOLD_BP) -> list[Any]:
    """R31: keep intents whose decision spread is at least the threshold."""
    return [i for i in intents if math.isfinite(i.spread_bp) and i.spread_bp >= threshold]


def assert_sofr_clock(rows: pd.DataFrame) -> None:
    """R31: the SOFR in each decision row was published by 13:00 New York of its session."""
    cutoff = pd.Series(windows.ny_clock(rows["day"], sb.DECISION_HOUR), index=rows.index)
    known = rows["sofr_available_at"].notna()
    if (rows.loc[known, "sofr_available_at"] > cutoff[known]).any():
        msg = "a decision row uses a SOFR fixing published after 13:00"
        raise AssertionError(msg)


# ---------------------------------------------------------------------------------------------
# Daily series with the marking fix, and the tests
# ---------------------------------------------------------------------------------------------


def to_full_sessions(
    daily: pd.DataFrame | pd.Series,
    sessions: Sequence[date],
    full: frozenset[date],
    *,
    strict: bool = True,
) -> pd.DataFrame | pd.Series:
    """R34: move early-close rows to the next full session; one row per full session.

    With ``strict`` a trailing early close (no later full session) must be flat; otherwise its
    value is dropped (R37a, the EOM-1 proxy only).
    """
    full_days = [d for d in sessions if d in full]
    target: dict[date, date] = {}
    pending: list[date] = []
    for day in sessions:
        if day in full:
            target[day] = day
            target.update(dict.fromkeys(pending, day))
            pending = []
        else:
            pending.append(day)
    if pending and strict:
        tail = daily.loc[pending]
        if np.abs(np.asarray(tail, dtype=float)).sum() > 1e-12:
            msg = "P&L on a trailing early close with no later full session"
            raise AssertionError(msg)
    kept = daily.loc[[d for d in sessions if d in target]]
    moved = kept.groupby([target[d] for d in kept.index]).sum()
    return moved.reindex(full_days, fill_value=0.0)


def score(
    run: Any, sessions: Sequence[date], full: frozenset[date], years: Sequence[int]
) -> dict[str, Any]:
    """R35: the five validation tests with their numbers (same computation for development)."""
    daily = to_full_sessions(
        run.daily[["gross_bp", "cost_bp", "net_bp", "stress_net_bp"]], sessions, full
    )
    net = daily["net_bp"].to_numpy(dtype=float)
    info = cards.se_floor(net)
    trades = run.trades
    n = len(trades)
    idx = pd.DatetimeIndex(pd.to_datetime(list(daily.index)))
    by_year = {str(y): float(net[idx.year == y].sum()) for y in years}
    best = np.argsort(net)[::-1][:5]
    trimmed = float(np.delete(net, best).mean())
    gross = float(trades["gross_bp"].mean()) if n else math.nan
    cost = float(trades["cost_bp"].mean()) if n else math.nan
    stress = float(daily["stress_net_bp"].mean())
    tests = {
        "net_positive_and_t_ge_1": bool(info.mean_bp > 0 and info.t >= 1.0),
        "every_year_positive": bool(all(v > 0 for v in by_year.values())),
        "net_without_best_5_days_positive": bool(trimmed > 0),
        "gross_ge_3x_round_trip": bool(n > 0 and gross >= 3 * cost),
        "cost_stress_positive": bool(stress > 0),
    }
    spring = (idx >= pd.Timestamp(sb.SPRING[0])) & (idx <= pd.Timestamp(sb.SPRING[1]))
    metrics: dict[str, Any] = {
        "trades": n,
        "full_sessions": len(daily),
        "net_daily_bp": info.mean_bp,
        "net_daily_t": info.t,
        "iid_se_bp": info.iid_se_bp,
        "nw10_se_bp": info.nw10_se_bp,
        "nw21_se_bp": info.nw21_se_bp,
        "floor_se_bp": info.se_bp,
        "daily_sd_bp": float(net.std(ddof=1)),
        "usd_per_day_net": info.mean_bp * sb.DV01_USD,
        "gross_daily_bp": float(daily["gross_bp"].mean()),
        "usd_per_day_gross": float(daily["gross_bp"].mean()) * sb.DV01_USD,
        "gross_bp_per_trade": gross,
        "net_bp_per_trade": float(trades["net_bp"].mean()) if n else math.nan,
        "round_trip_bp_per_trade": cost,
        "gross_over_round_trip": gross / cost if cost > 0 else math.nan,
        "net_without_best_5_days_bp_per_day": trimmed,
        "best_5_days_bp": {str(daily.index[i]): float(net[i]) for i in best},
        "stress_net_daily_bp": stress,
        "hit_rate_net": float((trades["net_bp"] > 0).mean()) if n else math.nan,
        **{f"net_{y}_bp": v for y, v in by_year.items()},
    }
    if spring.any():
        metrics["net_march_april_2020_bp"] = float(net[spring].sum())
        metrics["net_daily_t_ex_march_april_2020"] = cards.se_floor(net[~spring]).t
    return {"tests": tests, "passes_all": all(tests.values()), "metrics": metrics}


# ---------------------------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------------------------


def hiking_effect(book: Any, trades: Sequence[Any], run: Any) -> pd.DataFrame:
    """R36 inputs per trade: realized financing points, entry dirty, DV01 and financed nights."""
    rows = []
    for trade, path in zip(trades, run.paths, strict=True):
        first = book.cash_row(trade.intent.cusip, trade.entry)
        settle = book.market.settlement
        nights = (settle.loc[trade.exit] - settle.loc[trade.entry]).days
        dirty, dv01 = float(first["dirty_px"]), float(first["dv01_usd_per_100"])
        realized = float(path["fin_pts"].sum())
        realized_rate = 10_000 * 360 * realized / (dirty * nights) if nights else math.nan
        rows.append(
            {
                "entry": trade.entry,
                "root": trade.intent.root,
                "realized_pts": realized,
                "dirty": dirty,
                "dv01": dv01,
                "nights": nights,
                "realized_rate_bp": realized_rate,
            }
        )
    return pd.DataFrame(rows)


def hiking_summary(frame: pd.DataFrame, decision_sofr: Sequence[float]) -> dict[str, Any]:
    """R36 aggregation: drift = realized - decision-rate financing, by year and 2022 quarter."""
    if frame.empty:
        return {"trades": 0}
    sofr = np.asarray(decision_sofr, dtype=float)
    flat_pts = frame["dirty"] * sofr / 10_000 * frame["nights"] / 360
    drift_bp = (frame["realized_pts"] - flat_pts) / frame["dv01"]
    out = frame.assign(
        drift_bp=drift_bp,
        rate_change_bp=frame["realized_rate_bp"] - sofr,
        year=[d.year for d in frame["entry"]],
        quarter=[f"{d.year}Q{(d.month - 1) // 3 + 1}" for d in frame["entry"]],
    )

    def block(group: pd.DataFrame) -> dict[str, float]:
        return {
            "trades": len(group),
            "financing_drift_bp_per_trade": float(group["drift_bp"].mean()),
            "mean_realized_minus_decision_sofr_bp": float(group["rate_change_bp"].mean()),
        }

    return {
        "all": block(out),
        "by_year": {str(k): block(g) for k, g in out.groupby("year")},
        "by_quarter": {str(k): block(g) for k, g in out.groupby("quarter")},
        "by_root": {str(k): block(g) for k, g in out.groupby("root")},
    }


def read_eom(end: date) -> pd.Series:
    """R37: EOM-1 desk-net daily bp from the combo1 replay, read to ``end``."""
    frame = pd.read_parquet(
        DATA_DIR / "combo1" / "daily_pnl.parquet",
        columns=["session_date", "rule", "desk_net_bp"],
        filters=[("rule", "==", "EOM-1"), ("session_date", "<=", end)],
    )
    days = pd.to_datetime(frame["session_date"]).dt.date
    return pd.Series(frame["desk_net_bp"].to_numpy(dtype=float), index=days.to_numpy()).sort_index()


def missing_marks(
    futures_marks: pd.DataFrame, sessions: Sequence[date], early: frozenset[date]
) -> dict[str, Any]:
    """R33 report: early closes without a 15:30 front mark, and full sessions without any."""
    eod = futures_marks.loc[
        futures_marks["snapshot"].eq("eod") & futures_marks["contract_position"].eq("front")
    ]
    marked = (
        eod.loc[eod["futures_px"].notna()].groupby(eod["session_date"].dt.date)["root"].nunique()
    )
    return {
        "early_closes_without_any_mark": sorted(str(d) for d in early if marked.get(d, 0) == 0),
        "early_closes_with_marks": sorted(str(d) for d in early if marked.get(d, 0) > 0),
        "full_sessions_without_any_mark": sorted(
            str(d) for d in sessions if d not in early and marked.get(d, 0) == 0
        ),
    }


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------

_DROP: Final = object()


def _clean(value: Any, path: str, dropped: list[str]) -> Any:
    """JSON-safe copy without nulls: non-finite numbers and None are dropped and listed."""
    match value:
        case Mapping():
            out: Any = {}
            for k, v in value.items():
                item = _clean(v, f"{path}/{k}", dropped)
                if item is not _DROP:
                    out[str(k)] = item
        case list() | tuple():
            out = [x for x in (_clean(v, path, dropped) for v in value) if x is not _DROP]
        case bool() | str():
            out = value
        case int() | np.integer():
            out = int(value)
        case float() | np.floating():
            out = float(value) if math.isfinite(float(value)) else _DROP
        case date():
            out = value.isoformat()
        case None:
            out = _DROP
        case _:
            out = str(value)
    if out is _DROP:
        dropped.append(path)
    return out


@dataclass(slots=True, kw_only=True)
class Output:
    """Aggregate results and finite trial rows for both samples."""

    code: str
    results: dict[str, Any] = field(default_factory=dict)
    trials: list[dict[str, Any]] = field(default_factory=list)

    def trial(
        self, sample: str, metric: str, value: float, *, unit: str, n_obs: int, note: str = ""
    ) -> None:
        """Append a finite trial row of the candidate."""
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
                "note": note,
            }
        )

    def record(self, sample: str, verdict: Mapping[str, Any]) -> None:
        """Trial rows for one sample's tests and metrics."""
        m = verdict["metrics"]
        note = "in-sample, reports only" if sample == "development" else "validation, read once"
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
        } | {k: ("bp", days) for k in m if k.startswith("net_20") and k.endswith("_bp")}
        for name, (unit, count) in units.items():
            self.trial(sample, name, float(m[name]), unit=unit, n_obs=int(count), note=note)
        for test, state in verdict["tests"].items():
            self.trial(sample, f"test_{test}", int(state), unit="bool", n_obs=days, note=note)

    def save(self) -> None:
        """Write results.json (no nulls) and trials.jsonl."""
        dropped: list[str] = []
        clean = _clean(self.results, "", dropped)
        clean["non_finite_fields"] = dropped
        (OUT / "results.json").write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
        with (OUT / "trials.jsonl").open("w", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in self.trials)


# ---------------------------------------------------------------------------------------------
# One window
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Everything one window needs."""

    sample: str
    start: date
    end: date
    book: Any
    table: pd.DataFrame
    rows: pd.DataFrame
    early: frozenset[date]
    last_dates: dict[str, str]


def load_window(sample: str, start: date, end: date) -> tuple[Window, dict[str, Any]]:
    """Read one window's inputs (each source bounded at read time) and build the book."""
    table = read_table(start, end)
    prices = windows.read_cash_prices(sample=sample)
    marks = basis_data.read_futures_marks(start, end, panel_version="v2")
    rates = financing.read_rates(sample=sample)
    price_days = sorted(set(pd.to_datetime(prices["date"]).dt.date))
    if sample == "development":
        holidays, early = windows.development_holidays(), windows.EARLY_CLOSES
    else:
        holidays, early = validation_holidays(price_days), VALIDATION_EARLY_CLOSES
    market = pnl.prepare_market(
        prices,
        {},
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=early,
        sample=sample,
    )
    calendar = sb.Calendar(
        sessions=market.sessions, full=frozenset(market.full_sessions), holidays=frozenset(holidays)
    )
    book = sb.Book(market=market, calendar=calendar, futures=sb.futures_series(marks))
    rows = sb.decision_rows(table)
    assert_sofr_clock(rows)
    last = {
        "basis_table": max(table["day"]),
        "fedinvest": max(price_days),
        "futures_marks": max(marks["session_date"]).date(),
        "sofr": max(pd.to_datetime(rates["date"]).dt.date),
    }
    for name, day in last.items():
        if day > end:
            msg = f"{name} read {day}, after the {sample} window"
            raise AssertionError(msg)
    window = Window(
        sample=sample,
        start=start,
        end=end,
        book=book,
        table=table,
        rows=rows,
        early=frozenset(early),
        last_dates={k: v.isoformat() for k, v in last.items()},
    )
    return window, missing_marks(marks, market.sessions, frozenset(early))


def run_window(output: Output, window: Window) -> tuple[Any, dict[str, Any]]:
    """Slate and round trips (saved first), then returns, tests and diagnostics."""
    book = window.book
    intents = filter_intents(sb.b1_intents(window.rows, book.calendar, sb.B1_VARIANTS[0]))
    trades, skipped = sb.fill_b1(book, intents, 10)
    block: dict[str, Any] = {
        "slate": {
            "intents_ge_20bp": len(intents),
            "trades": len(trades),
            "by_root": {r: sum(t.intent.root == r for t in trades) for r in sb.ROOTS},
            "skipped": dict(skipped),
            "round_trips_bp_by_root": sb.round_trips(book, trades),
        }
    }
    output.results[window.sample] = block
    output.save()
    run = sb.simulate_b1(book, trades)
    years = list(range(window.start.year, window.end.year + 1))
    verdict = score(run, book.calendar.sessions, book.calendar.full, years)
    block["result"] = verdict
    block["by_root"] = sb.group_table(run.trades, ["root"])
    block["by_year"] = sb.group_table(run.trades, ["year"])
    block["by_root_year"] = sb.group_table(run.trades, ["root", "year"])
    block["forced_exits"] = int(run.trades["forced"].sum()) if len(run.trades) else 0
    block["carry_basis_split"] = sb.carry_split(book, window.table, run)
    sofr = window.rows.set_index(["root", "day"])["sofr_bp"]
    decision_sofr = [float(sofr.loc[(t.intent.root, t.entry)]) for t in trades]
    block["hiking_effect"] = hiking_summary(hiking_effect(book, trades, run), decision_sofr)
    block["spread_buckets"] = spread_buckets(run)
    output.record(window.sample, verdict)
    output.save()
    return run, block


def spread_buckets(run: Any) -> dict[str, Any]:
    """Net per trade by decision spread bucket (20-30, 30-50, >= 50 bp)."""
    if not len(run.trades):
        return {}
    bins = pd.cut(run.trades["spread_bp"].astype(float), [20, 30, 50, np.inf], right=False)
    return {
        str(k): {"trades": len(g), "net_bp_per_trade": float(g["net_bp"].mean())}
        for k, g in run.trades.groupby(bins, observed=True)
    }


def figures(daily: Mapping[str, pd.Series], by_root_year: Mapping[str, Any]) -> None:
    """Figure 1: cumulative daily net per window; figure 2: validation net by root and year."""
    fig = Figure(figsize=(9, 4))
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 2)
    for axis, (label, series) in zip(axes, daily.items(), strict=True):
        axis.plot(pd.to_datetime(list(series.index)), series.cumsum().to_numpy(), lw=1.2)
        axis.axhline(0, color="grey", lw=0.6)
        axis.set(
            title=f"LBASIS-2 H1, {label}", xlabel="Session", ylabel="Cumulative net, bp per 3k DV01"
        )
        axis.tick_params(axis="x", labelrotation=30)
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=150, bbox_inches="tight")
    fig = Figure(figsize=(8, 4))
    FigureCanvasAgg(fig)
    axis = fig.add_subplot()
    width = 0.35
    for k, year in enumerate((2021, 2022)):
        values = [by_root_year.get(f"{r}/{year}", {}).get("net_sum_bp", 0.0) for r in sb.ROOTS]
        axis.bar(np.arange(len(sb.ROOTS)) + (k - 0.5) * width, values, width, label=str(year))
    axis.axhline(0, color="grey", lw=0.6)
    axis.set_xticks(np.arange(len(sb.ROOTS)), sb.ROOTS)
    axis.set(
        title="LBASIS-2 H1, validation: net sum by root and year",
        xlabel="Root",
        ylabel="Net, bp per USD 3k DV01 unit",
    )
    axis.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "fig2_validation_by_root_year.png", dpi=150, bbox_inches="tight")


def main(samples: Sequence[str] = ("development", "validation")) -> int:
    """Development (in-sample) first, then validation, read once."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    output = Output(code=code)
    output.results = {
        "run_id": RUN_ID,
        "candidate_id": CANDIDATE,
        "cost_id": COST_ID,
        "code_sha256": code,
        "engine_sha256": hashlib.sha256(ENGINE_PATH.read_bytes()).hexdigest(),
        "rulings_batch19": list(sb.RULINGS),
        "rulings_batch19c": list(RULINGS_19C),
        "last_dates_read": {},
    }
    daily: dict[str, pd.Series] = {}
    for sample, start, end in (DEV, VAL):
        if sample not in samples:
            continue
        window, marks_report = load_window(sample, start, end)
        output.results["last_dates_read"][sample] = window.last_dates
        output.results[f"{sample}_calendar"] = marks_report | {
            "holidays_in_window": sorted(
                str(d) for d in window.book.calendar.holidays if start <= d <= end
            )
        }
        run, block = run_window(output, window)
        cal = window.book.calendar
        daily[sample] = to_full_sessions(run.daily["net_bp"], cal.sessions, cal.full)
        if sample == "validation":
            eom = read_eom(end)
            output.results["last_dates_read"]["eom1_daily"] = max(eom.index).isoformat()
            proxy = to_full_sessions(
                eom.reindex(list(cal.sessions)).fillna(0.0), cal.sessions, cal.full, strict=False
            )
            block["eom1_proxy"] = {
                "corr_with_validation_daily_net": float(daily[sample].corr(proxy)),
                "eom1_nonzero_days": int(proxy.ne(0).sum()),
            }
        output.save()
    if len(daily) == 2:
        figures(daily, output.results["validation"]["by_root_year"])
    output.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(tuple(sys.argv[1:]) or ("development", "validation")))
