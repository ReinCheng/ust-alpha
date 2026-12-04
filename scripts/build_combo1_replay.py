#!/usr/bin/env python3
"""Rebuild the historical COMBO-1 ledger from the read-only study bundle.

Set USTALPHA_DATA_DIR to the bundle and run:
    uv run --locked python scripts/build_combo1_replay.py
"""

import argparse
import hashlib
import json
import math
import os
import runpy
import tomllib
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, time
from itertools import chain, pairwise, product
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest.mock import patch
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from build_combo1_panel import (
    FIRST_EXTRACT_SESSION,
    SIGNALS,
    WINDOWS,
    ZN_DURATION,
    _project_instruments,
    _read_csv,
    _reconcile,
)
from matplotlib.figure import Figure
from matplotlib.ticker import StrMethodFormatter
from pandas.tseries.holiday import (
    GoodFriday,
    Holiday,
    USLaborDay,
    USMartinLutherKingJr,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
)

from ustalpha.combo.panel import cme_sessions, read_panel
from ustalpha.combo.replay import (
    CAP_DV01_USD,
    MIN_OFI_DV01_USD,
    RECONCILIATION_BP,
    CalendarHold,
    Fill,
    Order,
    Price,
    ReplayResult,
    SessionMark,
    calendar_reserve_usd,
    ofi_size_usd,
    order_cost_usd,
    planned_size_usd,
    reconcile_windows,
    replay,
)
from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import eom1, fomc1, ofi1

FOMC, EOM, OFI = "FOMC-1 H1", "EOM-1", "OFI-1b"
RULES = (FOMC, EOM, OFI)
ROOTS = {FOMC: "ZN", EOM: "ZN", OFI: "ZF"}
NY = ZoneInfo("America/New_York")
MARK_HOUR = 15
OFI_START_HOUR = 7
ZF_DURATION = 4.1  # OFI-1/claude/study.py, frozen ZF yield-equivalent conversion.
OFI_HOLD_MINUTES = 10
MONTH_CODES = {"H": 3, "M": 6, "U": 9, "Z": 12}
REPORT_DIR = SIGNALS / "COMBO-1" / "codex"
PRIVATE_DIR = REPO_ROOT / "data" / "combo1"
SAMPLE = {"development": "development", "validation": "validation", "holdout": "reused holdout"}
RUN_ID = "codex-r1-20261204"
SIZED_RUN_ID = "codex-r2-20261204"
COST_ID = "desk-v1"
PNL_FIELDS = ("gross_usd", "cost_usd", "net_usd")
SIZED_LIMITS = (3000, 6000, 12000, 24000, 52000)  # combo1_sized_codex.md, 2026-12-04
STRESS_MULT = 1.5
ON_TIME, OFI_LATE = "on_time", "ofi_one_minute_late"
ORDER_MODES = {"sleeve_orders": frozenset(), "netted_orders": frozenset({"ZN"})}
type Windows = Mapping[str, Sequence[str]]


@dataclass(frozen=True, slots=True, kw_only=True)
class RoundTrip:
    entry: Fill
    exit: Fill

    def gross_bp(self) -> float:
        return self.entry.gross_usd(self.exit.price.points) / abs(self.entry.signed_dv01_usd)

    def cost_bp(self, costs: Mapping[str, desk_cost.DeskCost]) -> float:
        size = abs(self.entry.signed_dv01_usd)
        return (
            math.fsum(
                order_cost_usd(costs[fill.root], fill.signed_dv01_usd)
                for fill in (self.entry, self.exit)
            )
            / size
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Roll:
    front_id: int | None
    front_symbol: str
    second_id: int | None
    second_symbol: str

    def symbol(self, iid: int) -> str:
        if iid == self.front_id:
            return self.front_symbol
        if iid == self.second_id:
            return self.second_symbol
        msg = "instrument ID is absent from both contracts in the session roll table"
        raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class CalendarPrices:
    days: list[date]
    rolls: dict[date, Roll]
    closes: dict[tuple[date, int], tuple[str, Price]]


@dataclass(frozen=True, slots=True, kw_only=True)
class CalendarSleeve:
    trades: list[RoundTrip]
    unpriced: dict[str, tuple[date, date]]


@dataclass(frozen=True, slots=True, kw_only=True)
class OfiGrid:
    days: tuple[date, ...]
    day_rows: Mapping[date, int]
    contracts: Mapping[date, str]
    opens: npt.NDArray[np.float64]
    closes: npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class OfiBlock:
    grid: OfiGrid
    trades: list[RoundTrip]


@dataclass(frozen=True, slots=True, kw_only=True)
class Coverage:
    days: tuple[date, ...]
    samples: Mapping[date, str]
    shared: Mapping[str, pd.Index[date]]


@dataclass(frozen=True, slots=True, kw_only=True)
class CapInputs:
    calendar: list[RoundTrip]
    on_time: list[RoundTrip]
    delayed: list[RoundTrip]
    diagnostics: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class Baseline:
    stats: dict[str, Any]
    free_ofi_days: frozenset[date]
    sizes: Mapping[tuple[str, date], float]


def clock(day: date, hour: int = MARK_HOUR, minute: int = 0) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, time(hour, minute), tzinfo=NY)).tz_convert("UTC")


def _date_window(day: date, windows: Windows) -> str | None:
    return next(
        (key for key in WINDOWS if windows[key][0] <= day.isoformat() <= windows[key][1]), None
    )


def _dated_contract(symbol: str, day: date) -> str:
    root_month, suffix = symbol[:3], symbol[3:]
    if (
        root_month[:2] not in {"ZN", "ZF"}
        or root_month[-1:] not in MONTH_CODES
        or not suffix.isdigit()
    ):
        msg = f"unsupported outright futures symbol {symbol!r}"
        raise ValueError(msg)
    modulo = 10 ** len(suffix)
    year = day.year + (int(suffix) - day.year + modulo // 2) % modulo - modulo // 2
    return f"{root_month}{year}"


def _rolls(path: Path, root: str) -> dict[date, Roll]:
    fields = ["session_date", "front_id", "front_symbol", "second_id", "second_symbol"]
    rows = pd.read_parquet(path / "rolls.parquet", columns=fields, filters=[("root", "=", root)])
    if rows["session_date"].duplicated().any():
        msg = f"duplicate session rolls for {root}"
        raise ValueError(msg)
    return {
        pd.Timestamp(day).date(): Roll(
            front_id=int(front) if pd.notna(front) else None,
            front_symbol=str(front_sym),
            second_id=int(second) if pd.notna(second) else None,
            second_symbol=str(second_sym),
        )
        for day, front, front_sym, second, second_sym in rows[fields].itertuples(
            index=False, name=None
        )
    }


def _calendar_prices(path: Path, *, lo: date, hi: date) -> CalendarPrices:
    sessions = pd.read_parquet(path / "sessions.parquet")
    good = sessions["regular"] & sessions["last_hm_own_date"].ge("13:00")
    days = sorted(pd.to_datetime(sessions.loc[good, "session_date"]).dt.date)
    fields = ["ts", "session_date", "instrument_id", "symbol", "close"]
    bars = pd.read_parquet(path / "bars_1m/root=ZN/part.parquet", columns=fields)
    ts = pd.to_datetime(bars["ts"], utc=True)
    local = ts.dt.tz_convert(NY)
    day = pd.to_datetime(bars["session_date"]).dt.date
    take = day.between(lo, hi) & day.eq(local.dt.date) & local.dt.hour.between(11, MARK_HOUR - 1)
    rows = bars.loc[take].assign(ts=ts.loc[take], session_date=day.loc[take]).sort_values("ts")
    closes = {
        (day, int(iid)): (
            symbol,
            Price(points=float(price), available_at=ts + pd.Timedelta(minutes=1)),
        )
        for ts, day, iid, symbol, price in rows.drop_duplicates(
            ["session_date", "instrument_id"], keep="last"
        )[fields].itertuples(index=False, name=None)
        if math.isfinite(price) and price > 0
    }
    return CalendarPrices(days=days, rolls=_rolls(path, "ZN"), closes=closes)


def _first_notice_is_in_hold(symbol: str, exit_day: date, days: Sequence[date]) -> bool:
    year, month = int(symbol[3:]), MONTH_CODES[symbol[2]] - 1
    in_month = [day for day in days if day.year == year and day.month == month]
    notice = (
        in_month[-1] if in_month else (pd.Timestamp(year, month, 1) + pd.offsets.BMonthEnd()).date()
    )
    return notice <= exit_day


def _round_trip(
    *,
    rule: str,
    trade_id: str,
    contract: str,
    size_usd: float,
    duration: float,
    entry_day: date,
    exit_day: date,
    entry_ts: pd.Timestamp,
    exit_ts: pd.Timestamp,
    entry_price: Price,
    exit_price: Price,
) -> RoundTrip:
    return RoundTrip(
        entry=Fill(
            trade_id=trade_id,
            rule_id=rule,
            root=contract[:2],
            contract=contract,
            day=entry_day,
            decision_ts=entry_ts,
            fill_ts=entry_ts,
            action="open",
            signed_dv01_usd=size_usd,
            price=entry_price,
            duration_years=duration,
        ),
        exit=Fill(
            trade_id=trade_id,
            rule_id=rule,
            root=contract[:2],
            contract=contract,
            day=exit_day,
            decision_ts=entry_ts,
            fill_ts=exit_ts,
            action="close",
            signed_dv01_usd=-size_usd,
            price=exit_price,
            duration_years=duration,
        ),
    )


def _calendar_trip(
    rule: str, trade_id: str, entry_day: date, exit_day: date, source: CalendarPrices
) -> RoundTrip | None:
    roll = source.rolls.get(entry_day)
    if roll is None or roll.front_id is None:
        return None
    front = _dated_contract(roll.front_symbol, entry_day)
    # The frozen EOM code tests the month; H1 checks the complete first-notice date.
    second = (
        exit_day.month == MONTH_CODES[front[2]] - 1
        if rule == EOM
        else _first_notice_is_in_hold(front, exit_day, source.days)
    )
    iid = roll.second_id if second else roll.front_id
    if iid is None:
        return None
    start, end = (source.closes.get((day, iid)) for day in (entry_day, exit_day))
    if start is None or end is None:
        return None
    contract = _dated_contract(roll.symbol(iid), entry_day)
    if any(
        _dated_contract(quote[0], day) != contract
        for quote, day in ((start, entry_day), (end, exit_day))
    ):
        msg = f"{trade_id}: calendar fills do not refer to the same dated contract"
        raise ValueError(msg)
    return _round_trip(
        rule=rule,
        trade_id=trade_id,
        contract=contract,
        size_usd=CAP_DV01_USD,
        duration=ZN_DURATION,
        entry_day=entry_day,
        exit_day=exit_day,
        entry_ts=start[1].available_at,
        exit_ts=end[1].available_at,
        entry_price=start[1],
        exit_price=end[1],
    )


def _calendar_sleeve(rule: str, history: CalendarPrices, holdout: CalendarPrices) -> CalendarSleeve:
    is_fomc = rule == FOMC
    key = "FOMC-1" if is_fomc else EOM
    anchor = "date" if is_fomc else "month_end"
    historical_file = "claude/events_h1.csv" if is_fomc else "claude/events_zn.csv"
    holdout_file = "holdout_fomc1_events.csv" if is_fomc else "holdout_eom1_months_ZN.csv"
    exit_col = "exit_day" if is_fomc else anchor
    historical = _read_csv(f"{key}/{historical_file}", (anchor,), "contract", "gross_pbps")
    later = _read_csv(
        f"{key}/{holdout_file}",
        (anchor, "entry_day", *([exit_col] if is_fomc else [])),
        "contract",
        "gross_pbps",
    )
    trades = []
    unpriced = {}
    for rows, source in ((historical, history), (later, holdout)):
        indices = {day: i for i, day in enumerate(source.days)}
        for row in rows.to_dict("records"):
            event = row[anchor]
            i = indices[event]
            entry_day, exit_day = (
                source.days[i - 2 if is_fomc else i - 3],
                source.days[i + int(is_fomc)],
            )
            _reconcile(f"{rule} {event} entry date", entry_day, row.get("entry_day", entry_day))
            _reconcile(f"{rule} {event} exit date", exit_day, row.get(exit_col, exit_day))
            trade_id = f"{key}/{event if is_fomc else event.isoformat()[:7]}"
            trip = _calendar_trip(rule, trade_id, entry_day, exit_day, source)
            if math.isnan(row["gross_pbps"]) and trip is None:
                unpriced[trade_id] = (entry_day, exit_day)
                continue
            if trip is None:
                msg = f"{trade_id}: published trade cannot be priced from the read-only extract"
                raise ValueError(msg)
            _reconcile(
                f"{trade_id} contract",
                trip.entry.contract,
                _dated_contract(row["contract"], entry_day),
            )
            _reconcile(
                f"{trade_id} published gross bp",
                _published_gross_bp(trip),
                row["gross_pbps"] / ZN_DURATION,
            )
            trades.append(trip)
    return CalendarSleeve(trades=trades, unpriced=unpriced)


def _published_gross_bp(trip: RoundTrip) -> float:
    # FOMC-1's desk view consumes events_h1.csv and holdout_fomc1_events.csv, both %.4f pbps.
    gross_bp = trip.gross_bp()
    return (
        round(gross_bp * ZN_DURATION, 4) / ZN_DURATION if trip.entry.rule_id == FOMC else gross_bp
    )


def _verify_calendar(
    rule: str, sleeve: CalendarSleeve, windows: Windows, costs: Mapping[str, desk_cost.DeskCost]
) -> dict[str, Any]:
    is_fomc = rule == FOMC
    key = "FOMC-1" if is_fomc else EOM
    reference = json.loads((SIGNALS / key / "desk_cost_decision.json").read_text())
    expected = reference["primary" if is_fomc else "primary_ZN"]
    reports = {}
    for window in WINDOWS:
        trades = [
            trade for trade in sleeve.trades if _date_window(trade.entry.day, windows) == window
        ]
        report = desk_cost.decision_view(
            [_published_gross_bp(trade) for trade in trades],
            [trade.cost_bp(costs) for trade in trades],
            8.0 if is_fomc else 12.0,
        )
        _reconcile(f"{rule} {window} USD 3k", report, expected[window])
        report["fill_precision"] = {
            "gross_mean_bp": math.fsum(trade.gross_bp() for trade in trades) / len(trades),
            "max_event_receipt_delta_bp": max(
                abs(trade.gross_bp() - _published_gross_bp(trade)) for trade in trades
            ),
        }
        reports[window] = report
    return reports


def _ofi_trip(grid: OfiGrid, day: date, col: int, side: float, trade_id: str) -> RoundTrip | None:
    row = grid.day_rows.get(day)
    if row is None:
        return None
    last = col + OFI_HOLD_MINUTES
    entry, exit_price = grid.opens[row, col], grid.opens[row, last]
    if not np.isfinite(entry):
        return None
    origin = clock(day, OFI_START_HOUR)
    exit_ts = origin + pd.Timedelta(minutes=last)
    available = exit_ts
    source = "bar_open"
    if not np.isfinite(exit_price):
        previous = np.flatnonzero(np.isfinite(grid.closes[row, col:last]))
        if not len(previous):
            return None
        prior_col = col + int(previous[-1])
        exit_price = grid.closes[row, prior_col]
        available = origin + pd.Timedelta(minutes=prior_col + 1)
        source = "bar_close"
    entry_ts = origin + pd.Timedelta(minutes=col)
    return _round_trip(
        rule=OFI,
        trade_id=trade_id,
        contract=grid.contracts[day],
        size_usd=side * CAP_DV01_USD,
        duration=ZF_DURATION,
        entry_day=day,
        exit_day=day,
        entry_ts=entry_ts,
        exit_ts=exit_ts,
        entry_price=Price(points=float(entry), available_at=entry_ts, source="bar_open"),
        exit_price=Price(points=float(exit_price), available_at=available, source=source),
    )


def _ofi_block(r2: Any, days: list[date], variant: tuple[Any, ...], fomc: set[date]) -> OfiBlock:
    panel = r2.Panel(days, "tick")
    zf = panel.g["ZF"]
    ids = r2.st.traded_contract("ZF", days)
    rolls = _rolls(ofi1.study_dir(), "ZF")
    grid = OfiGrid(
        days=tuple(panel.days),
        day_rows={day: i for i, day in enumerate(zf.days)},
        contracts={day: _dated_contract(rolls[day].symbol(iid), day) for day, iid in ids.items()},
        opens=zf.open,
        closes=zf.close,
    )
    taken = r2.positions(panel, variant, fomc)
    trades = [
        trade
        for row, col in zip(*np.nonzero(taken), strict=True)
        if (
            trade := _ofi_trip(
                grid,
                panel.days[row],
                int(col),
                float(taken[row, col]),
                f"{OFI}/{panel.days[row]}/{col}",
            )
        )
        is not None
    ]
    return OfiBlock(grid=grid, trades=trades)


def _verify_ofi(
    r2: Any,
    block: OfiBlock,
    windows: Windows,
    costs: Mapping[str, desk_cost.DeskCost],
    expected: Mapping[str, Any],
    *,
    samples: Sequence[str],
) -> dict[str, Any]:
    reports = {}
    for window in samples:
        days = [day for day in block.grid.days if _date_window(day, windows) == window]
        trades = [
            trade for trade in block.trades if _date_window(trade.entry.day, windows) == window
        ]
        gross = np.array([trade.gross_bp() for trade in trades])
        net = gross - np.array([trade.cost_bp(costs) for trade in trades])
        daily = pd.Series(net, index=[trade.entry.day for trade in trades]).groupby(level=0).sum()
        report = r2.st.summary(daily.reindex(days, fill_value=0).to_numpy(), net, len(days))
        report["usd_per_day"] = report.pop("usd_per_day_3k")
        report["gross_per_trade_bp"] = float(gross.mean())
        _reconcile(f"{OFI} {window} USD 3k", report, {key: expected[window][key] for key in report})
        reports[window] = report
    return reports


def _ofi_sleeve(
    windows: Windows, costs: Mapping[str, desk_cost.DeskCost], fomc: set[date]
) -> tuple[tuple[OfiBlock, OfiBlock], dict[str, Any]]:
    holdout_path = SIGNALS / "OFI-1/holdout_ofi1.json"
    holdout = json.loads(holdout_path.read_text())
    history = json.loads((SIGNALS / "OFI-1/claude/round2.json").read_text())["round2_followup"]
    r2 = runpy.run_path(str(holdout_path.with_suffix(".py")))["r2"]
    variant = next(v for v in r2.VARIANTS if v[0] == "v01" and v[-1] == desk_cost.DECISION_K)
    _reconcile(f"{OFI} historical rule", variant, history["spec"])
    _reconcile(f"{OFI} holdout rule", variant, holdout["spec"])
    with patch.object(ofi1, "NAME", "ofi1_full"), _project_instruments(ofi1.study_dir(), r2.STRIP):
        days = r2.st.trading_days()
        historical = _ofi_block(
            r2, [day for day in days if _date_window(day, windows) in WINDOWS[:2]], variant, fomc
        )
        reports = _verify_ofi(r2, historical, windows, costs, history, samples=WINDOWS[:2])
        holdout_days = [day for day in days if _date_window(day, windows) == "holdout"]
        _reconcile(
            f"{OFI} holdout dates", [str(holdout_days[0]), str(holdout_days[-1])], holdout["window"]
        )
        later = _ofi_block(r2, holdout_days, variant, fomc)
        reports.update(_verify_ofi(r2, later, windows, costs, holdout, samples=WINDOWS[2:]))
    return (historical, later), reports


def _planning_days() -> list[date]:
    # Trading days scheduled to print a 13:00 bar. See REPLAY.md for the CME calendar sources.
    holidays = (
        GoodFriday,
        USMartinLutherKingJr,
        USPresidentsDay,
        USMemorialDay,
        USLaborDay,
        USThanksgivingDay,
        Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
    )
    closed_early = {
        day.date() for holiday in holidays for day in holiday.dates("2010-01-01", "2026-12-31")
    }
    return [day for day in cme_sessions() if day not in closed_early]


def _schedule(windows: Mapping[str, Windows], meeting_days: set[date]) -> dict[str, CalendarHold]:
    days = _planning_days()
    idx = {day: i for i, day in enumerate(days)}
    month_ends = {day.strftime("%Y-%m"): day for day in days}
    schedule = [
        CalendarHold(trade_id=f"{EOM}/{month}", entry_day=days[idx[day] - 3], exit_day=day)
        for month, day in month_ends.items()
        if _date_window(day, windows["eom1"]) is not None
    ]
    # Previously published statement dates superseded before either planned entry. Timestamp the
    # September change by the publication of the August minutes, which precedes both entries.
    september_change = clock(date(2011, 8, 30), 14)
    cancelled = {
        date(2011, 9, 20): (clock(date(2010, 5, 28), 0), september_change),
        date(2020, 3, 18): (clock(date(2019, 5, 17), 10), clock(date(2020, 3, 15), 17)),
    }
    schedule.extend(
        CalendarHold(
            trade_id=f"FOMC-1/{day}",
            entry_day=days[idx[day] - 2],
            exit_day=days[idx[day] + 1],
            announced_at=cancelled[day][0]
            if day in cancelled
            else (september_change if day == date(2011, 9, 21) else None),
            cancelled_at=cancelled[day][1] if day in cancelled else None,
        )
        for day in sorted(meeting_days | set(cancelled))
        if _date_window(day, windows["fomc1"]) is not None
    )
    return {hold.trade_id: hold for hold in schedule}


def _actual_hold(trade: RoundTrip) -> CalendarHold:
    return CalendarHold(
        trade_id=trade.entry.trade_id, entry_day=trade.entry.day, exit_day=trade.exit.day
    )


def _resized(trip: RoundTrip, size_dv01_usd: float) -> RoundTrip:
    return RoundTrip(
        entry=replace(
            trip.entry, signed_dv01_usd=math.copysign(size_dv01_usd, trip.entry.signed_dv01_usd)
        ),
        exit=replace(
            trip.exit, signed_dv01_usd=math.copysign(size_dv01_usd, trip.exit.signed_dv01_usd)
        ),
    )


def _coverage(
    windows: Mapping[str, Windows], ofi: Sequence[OfiBlock], eom: CalendarSleeve
) -> Coverage:
    end = max(date.fromisoformat(windows[key]["holdout"][1]) for key in ("fomc1", "eom1"))
    calendar = tuple(day for day in cme_sessions() if day >= FIRST_EXTRACT_SESSION)
    last_cutoff = next(day for day in calendar if day > end)
    days = tuple(day for day in calendar if day <= last_cutoff)
    labels = {
        day: SAMPLE[fomc]
        for day in days
        if (fomc := _date_window(day, windows["fomc1"])) is not None
        and fomc == _date_window(day, windows["eom1"]) == _date_window(day, windows["ofi1"])
    }
    ofi_days = {day for block in ofi for day in block.grid.days}
    missing = {
        day for entry, exit_day in eom.unpriced.values() for day in days if entry <= day <= exit_day
    }
    covered = ofi_days - missing
    shared = {
        sample: pd.Index(
            [day for day in days if labels.get(day) == sample and day in covered],
            name="session_date",
        )
        for sample in SAMPLE.values()
    }
    return Coverage(days=days, samples=labels, shared=shared)


def _stats(net: pd.Series[float]) -> dict[str, Any]:
    average = float(net.mean())
    sd = float(net.std(ddof=1))
    path = net.cumsum()
    return {
        "sessions": len(net),
        "net_usd_per_session": average,
        "daily_sd_usd": sd,
        "annual_sharpe": average / sd * math.sqrt(252) if sd > 0 else None,
        "max_drawdown_usd": float((path.cummax().clip(lower=0) - path).max()),
    }


def _daily_stats(sleeve_net: pd.DataFrame) -> dict[str, Any]:
    return {
        "book": _stats(sleeve_net.sum(axis=1)),
        "sleeves": {rule: _stats(sleeve_net[rule]) for rule in RULES},
        "daily_correlations": {
            f"{left} / {right}": float(sleeve_net[left].corr(sleeve_net[right]))
            for i, left in enumerate(RULES)
            for right in RULES[i + 1 :]
        },
    }


def _historical_baseline(coverage: Coverage, costs: Mapping[str, desk_cost.DeskCost]) -> Baseline:
    directory = SIGNALS / "COMBO-1/claude"
    old = runpy.run_path(str(directory / "book.py"))
    reference = json.loads((directory / "book.json").read_text())
    panel = read_panel(DATA_DIR / "combo1/daily_pnl.parquet")
    baseline = {}
    free = set()
    sizes = {}
    for window, sample in SAMPLE.items():
        frame = old["frame"](panel, window)
        _reconcile(f"{sample} shared dates", list(coverage.shared[sample]), list(frame.index))
        units = old["calendar_units"](frame)
        free_days = ~frame["active"][[FOMC, EOM]].any(axis=1)
        free.update(frame.index[free_days])
        sizes.update(
            {
                (rule, day): float(unit) * CAP_DV01_USD
                for rule in (FOMC, EOM)
                for day, unit in units[rule].items()
                if unit > 0
            }
        )
        ofi_units = free_days.astype(float).where(frame["trades"][OFI] > 0, 0.0)
        baseline[sample] = {}
        for case in ("on_time", "ofi_one_minute_late"):
            gross_ofi = frame["gross"][OFI] + (
                old["DELAY_SHIFT"][window] * frame["trades"][OFI]
                if case == "ofi_one_minute_late"
                else 0.0
            )
            net = pd.DataFrame(
                {
                    FOMC: old["sleeve_pnl"](
                        frame["gross"][FOMC], frame["trades"][FOMC], units[FOMC], costs["ZN"]
                    ),
                    EOM: old["sleeve_pnl"](
                        frame["gross"][EOM], frame["trades"][EOM], units[EOM], costs["ZN"]
                    ),
                    OFI: old["sleeve_pnl"](gross_ofi, frame["trades"][OFI], ofi_units, costs["ZF"]),
                }
            )
            _reconcile(
                f"{sample} {case} historical cap aggregate",
                old["stats"](net.sum(axis=1)),
                reference[window][case]["cap"],
            )
            baseline[sample][case] = {
                **_daily_stats(net * CAP_DV01_USD),
                "published_cap": reference[window][case]["cap"],
                "n_ofi_kept": reference[window][case]["ofi_trades_kept_in_cap"],
                "n_calendar_trades": reference[window][case]["calendar_trades"],
                "n_calendar_half_size": reference[window][case]["calendar_trades_at_half"],
            }
    return Baseline(stats=baseline, free_ofi_days=frozenset(free), sizes=sizes)


def _conflicts(
    trade: RoundTrip, schedule: Sequence[CalendarHold], history: Sequence[RoundTrip]
) -> bool:
    day = trade.entry.day
    return any(
        hold.entry_day == day and hold.visible(trade.entry.decision_ts) for hold in schedule
    ) or any(
        other.entry.fill_ts <= trade.exit.fill_ts and trade.entry.fill_ts <= other.exit.fill_ts
        for other in history
    )


def _late_ofi_trade(block: OfiBlock, trade: RoundTrip) -> RoundTrip | None:
    entry = trade.entry
    minute = int((entry.fill_ts - clock(entry.day, OFI_START_HOUR)) / pd.Timedelta(minutes=1))
    return _ofi_trip(
        block.grid,
        entry.day,
        minute + 1,
        math.copysign(1.0, entry.signed_dv01_usd),
        entry.trade_id,
    )


def _size_calendar(
    calendar: Sequence[RoundTrip], schedule: Mapping[str, CalendarHold], baseline: Baseline
) -> tuple[list[RoundTrip], dict[str, Any]]:
    actual = {trade.entry.trade_id: _actual_hold(trade) for trade in calendar}
    scheduled, realized = list(schedule.values()), list(actual.values())
    sized = []
    diffs, date_diffs, legacy_diffs = [], [], []
    for trade in calendar:
        entry = trade.entry
        hold, outcome = schedule[entry.trade_id], actual[entry.trade_id]
        size = planned_size_usd(hold, scheduled, entry.decision_ts)
        hindsight = planned_size_usd(outcome, realized, entry.decision_ts)
        legacy = baseline.sizes.get((entry.rule_id, trade.exit.day))
        if hold.entry_day != outcome.entry_day or hold.exit_day != outcome.exit_day:
            date_diffs.append(
                (entry.trade_id, hold.entry_day, hold.exit_day, outcome.entry_day, outcome.exit_day)
            )
        if size != hindsight:
            diffs.append((entry.trade_id, size, hindsight))
        if legacy is not None and size != legacy:
            legacy_diffs.append((entry.trade_id, size, legacy))
        sized.append(_resized(trade, size))
    return sized, {
        "different_size_vs_realized": diffs,
        "different_size_vs_panel": legacy_diffs,
        "different_holding_dates": date_diffs,
    }


def _cap_inputs(
    calendar: Sequence[RoundTrip],
    ofi: Sequence[OfiBlock],
    schedule: Mapping[str, CalendarHold],
    coverage: Coverage,
    baseline: Baseline,
) -> CapInputs:
    sized, diagnostics = _size_calendar(calendar, schedule, baseline)
    scheduled = list(schedule.values())
    shared = {day for days in coverage.shared.values() for day in days}
    calendar_days = {
        day for hold in sized for day in coverage.days if hold.entry.day <= day <= hold.exit.day
    }
    ofi_days = shared - calendar_days
    _reconcile("cap OFI sessions reconstructed from fills", ofi_days, baseline.free_ofi_days)
    on_time, delayed = [], []
    audit: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for block in ofi:
        for trade in block.trades:
            entry = trade.entry
            if entry.day not in ofi_days:
                continue
            sample = coverage.samples[entry.day]
            counts = audit[sample]
            counts["historical_kept"] += 1
            if _conflicts(trade, scheduled, sized):
                counts["on_time_calendar_conflicts"] += 1
            else:
                on_time.append(trade)
                counts["on_time_retained"] += 1
                counts["on_time_exit_close_fallback"] += trade.exit.price.source == "bar_close"
            late = _late_ofi_trade(block, trade)
            if late is None:
                counts["delay_unpriced"] += 1
            elif _conflicts(late, scheduled, sized):
                counts["delay_calendar_conflicts"] += 1
            else:
                delayed.append(late)
                counts["delay_retained"] += 1
                counts["delay_exit_close_fallback"] += late.exit.price.source == "bar_close"
                counts["delay_changed_gross"] += late.gross_bp() != trade.gross_bp()
    for sample in SAMPLE.values():
        _reconcile(
            f"{sample} historical OFI subset",
            audit[sample]["historical_kept"],
            baseline.stats[sample]["on_time"]["n_ofi_kept"],
        )
    fields = (
        "historical_kept",
        "on_time_retained",
        "on_time_calendar_conflicts",
        "on_time_exit_close_fallback",
        "delay_retained",
        "delay_unpriced",
        "delay_calendar_conflicts",
        "delay_exit_close_fallback",
        "delay_changed_gross",
    )
    return CapInputs(
        calendar=sized,
        on_time=on_time,
        delayed=delayed,
        diagnostics={
            **diagnostics,
            "ofi": {sample: {field: c[field] for field in fields} for sample, c in audit.items()},
        },
    )


def _development_sizes(costs: Mapping[str, desk_cost.DeskCost]) -> dict[str, float]:
    book = runpy.run_path(str(SIGNALS / "COMBO-1/claude/book.py"))
    dev = book["frame"](read_panel(DATA_DIR / "combo1/daily_pnl.parquet"), "development")
    sizes = {}
    for rule, root in ROOTS.items():
        mean_gross_bp = float(dev["gross"][rule].sum() / dev["trades"][rule].sum())
        size_k, _ = costs[root].max_pnl_size(mean_gross_bp)
        if not math.isfinite(size_k) or size_k <= 0:
            msg = f"{rule}: development has no positive desk P&L-maximising size"
            raise ValueError(msg)
        sizes[rule] = 1000.0 * size_k
    return sizes


def _sized_fills(
    calendar: Sequence[RoundTrip],
    ofi: Sequence[OfiBlock],
    schedule: Mapping[str, CalendarHold],
    coverage: Coverage,
    targets: Mapping[str, float],
    *,
    limit_dv01_usd: float,
) -> dict[str, list[Fill]]:
    published = tuple(schedule.values())
    calendar_rules = {FOMC.split(maxsplit=1)[0]: FOMC, EOM: EOM}
    calendar_targets = {
        trade_id: targets[calendar_rules[trade_id.split("/", 1)[0]]] for trade_id in schedule
    }
    calendar_trips = [
        _resized(
            trade,
            planned_size_usd(
                schedule[trade.entry.trade_id],
                published,
                trade.entry.decision_ts,
                cap_dv01_usd=limit_dv01_usd,
                target_dv01_usd=targets[trade.entry.rule_id],
            ),
        )
        for trade in calendar
    ]
    calendar_fills = [fill for trade in calendar_trips for fill in (trade.entry, trade.exit)]
    fills = {timing: calendar_fills.copy() for timing in (ON_TIME, OFI_LATE)}
    shared = {day for days in coverage.shared.values() for day in days}
    for block in ofi:
        for trade in block.trades:
            if trade.entry.day not in shared:
                continue
            for timing, candidate in ((ON_TIME, trade), (OFI_LATE, _late_ofi_trade(block, trade))):
                if candidate is None:
                    continue
                entry = candidate.entry
                reserve = calendar_reserve_usd(
                    entry.day,
                    published,
                    entry.decision_ts,
                    cap_dv01_usd=limit_dv01_usd,
                    targets_dv01_usd=calendar_targets,
                )
                size = ofi_size_usd(
                    cap_dv01_usd=limit_dv01_usd,
                    reserved_dv01_usd=reserve,
                    target_dv01_usd=targets[OFI],
                )
                if size:
                    sized = _resized(candidate, size)
                    fills[timing].extend((sized.entry, sized.exit))
    return fills


def _session_marks(
    coverage: Coverage, sources: Sequence[CalendarPrices], ofi: Sequence[OfiBlock]
) -> list[SessionMark]:
    prices: dict[date, dict[str, Price]] = defaultdict(dict)
    for source in sources:
        for (day, _), (symbol, price) in source.closes.items():
            if price.available_at == clock(day):
                contract = _dated_contract(symbol, day)
                prior = prices[day].setdefault(contract, price)
                if prior != price:
                    msg = f"conflicting ZN mark receipts on {day}"
                    raise ValueError(msg)
    col = (MARK_HOUR - OFI_START_HOUR) * 60 - 1
    for block in ofi:
        for day, row in block.grid.day_rows.items():
            close = float(block.grid.closes[row, col])
            if math.isfinite(close):
                prices[day][block.grid.contracts[day]] = Price(
                    points=close, available_at=clock(day)
                )
    return [
        SessionMark(day=day, ts=clock(day), prices=prices.get(day, {})) for day in coverage.days
    ]


def _daily_pnl(rows: Sequence[tuple[date, str, float, float]], coverage: Coverage) -> pd.DataFrame:
    index = pd.MultiIndex.from_product([coverage.days, RULES], names=["session_date", "rule_id"])
    data = pd.DataFrame.from_records(
        rows, columns=["session_date", "rule_id", "gross_usd", "cost_usd"]
    )
    daily = (
        data.groupby(["session_date", "rule_id"])[["gross_usd", "cost_usd"]]
        .sum()
        .reindex(index, fill_value=0.0)
    )
    return daily.assign(net_usd=daily["gross_usd"] - daily["cost_usd"])


def _score_days(daily: pd.DataFrame, coverage: Coverage, sample: str) -> pd.DataFrame:
    days = [day for day, label in coverage.samples.items() if label == sample]
    wide = daily["net_usd"].unstack("rule_id")  # noqa: PD010  (unique date/sleeve keys)
    totals = wide.loc[days].cumsum().loc[coverage.shared[sample]]
    # A session outside the shared grid contributes at the next shared cutoff in its date window.
    changes = totals.diff()
    changes.iloc[0] = totals.iloc[0]
    return changes


def _pnl_totals(daily: pd.DataFrame, days: Sequence[date]) -> dict[str, float]:
    section = daily.loc[list(days)]
    return {field: math.fsum(section[field]) for field in PNL_FIELDS}


def _daily_ledgers(result: ReplayResult, coverage: Coverage) -> tuple[pd.DataFrame, pd.DataFrame]:
    marked = _daily_pnl(
        [(leg.day, leg.rule_id, leg.gross_usd, leg.cost_usd) for leg in result.legs], coverage
    )
    exited = _daily_pnl(
        [
            (trade.exit_day, trade.rule_id, trade.gross_usd, trade.cost_usd)
            for trade in result.trades
        ],
        coverage,
    )
    return marked, exited


def _private_daily_marks(
    result: ReplayResult, marked: pd.DataFrame, exited: pd.DataFrame, coverage: Coverage
) -> pd.DataFrame:
    carries = pd.Series(
        [(leg.day, leg.rule_id) for leg in result.legs if leg.carried], dtype=object
    ).value_counts()
    daily = (
        marked.add_prefix("marked_")
        .join(exited.add_prefix("exit_booked_"))
        .assign(carried_marks=[int(carries.get(key, 0)) for key in marked.index])
    )
    book = (
        daily.groupby(level="session_date")
        .sum()
        .assign(rule_id="book")
        .set_index("rule_id", append=True)
    )
    daily = pd.concat([daily, book]).sort_index().reset_index()
    shared = {day for days in coverage.shared.values() for day in days}
    return daily.assign(
        sample=daily["session_date"].map(coverage.samples),
        in_shared_grid=daily["session_date"].isin(shared),
    )


def _summarize_replay(
    result: ReplayResult, coverage: Coverage
) -> tuple[dict[str, Any], pd.DataFrame]:
    marked, exited = _daily_ledgers(result, coverage)
    totals = reconcile_windows(result, coverage.samples)
    entry_samples = {
        trade.trade_id: coverage.samples.get(trade.entry_day) for trade in result.trades
    }
    by_sample = {}
    for sample, cohort in totals.items():
        marked_days, exit_days = (
            _score_days(daily, coverage, sample) for daily in (marked, exited)
        )
        days = [day for day, label in coverage.samples.items() if label == sample]
        cohort_trades = [
            trade for trade in result.trades if entry_samples[trade.trade_id] == sample
        ]
        marked_cutoffs = _pnl_totals(marked, days)
        exit_sessions = _pnl_totals(exited, days)
        entry_crossings = sum(
            coverage.samples.get(trade.exit_day) != sample for trade in cohort_trades
        )
        dated_crossings = {
            leg.trade_id
            for leg in result.legs
            if (entry_samples[leg.trade_id] == sample) != (coverage.samples.get(leg.day) == sample)
        }
        window_difference = max(abs(marked_cutoffs[f] - exit_sessions[f]) for f in PNL_FIELDS)
        if (
            not (entry_crossings or dated_crossings)
            and window_difference > RECONCILIATION_BP * CAP_DV01_USD
        ):
            msg = (
                f"{sample}: P&L by mark date differs from exit-date P&L without a boundary crossing"
            )
            raise AssertionError(msg)
        by_sample[sample] = {
            "marked": _daily_stats(marked_days),
            "exit_booked": _daily_stats(exit_days),
            "reconciliation": {
                "n_trades": cohort.n_trades,
                "n_calendar_trades": sum(trade.rule_id != OFI for trade in cohort_trades),
                "n_ofi_trades": sum(trade.rule_id == OFI for trade in cohort_trades),
                "calendar_trades_exiting_off_shared_grid": sum(
                    trade.rule_id != OFI and trade.exit_day not in coverage.shared[sample]
                    for trade in cohort_trades
                ),
                "entry_window_marked": asdict(cohort.marked) | {"net_usd": cohort.marked.net_usd},
                "entry_window_exit_booked": asdict(cohort.exit_booked)
                | {"net_usd": cohort.exit_booked.net_usd},
                "mark_date_totals": marked_cutoffs,
                "exit_date_totals": exit_sessions,
                "marked_cutoff_tail_usd": marked_cutoffs["net_usd"]
                - float(marked_days.sum().sum()),
                "exit_cutoff_tail_usd": exit_sessions["net_usd"] - float(exit_days.sum().sum()),
                "trades_with_later_window_exit": entry_crossings,
                "trades_with_marks_across_window_boundary": len(dated_crossings),
                "max_abs_date_window_difference_usd": window_difference,
                "max_abs_trade_difference_bp": max(trade.error_bp for trade in cohort_trades),
                "carried_mark_legs": sum(
                    leg.carried and entry_samples[leg.trade_id] == sample for leg in result.legs
                ),
            },
        }
    summary = {
        "samples": by_sample,
        "risk": {
            "physical_orders": len(result.orders),
            "peak_sleeve_gross_dv01_usd": result.peak_sleeve_gross_dv01_usd,
            "peak_contract_gross_dv01_usd": max(order.gross_dv01_usd for order in result.orders),
        },
        "all_dates": {
            "trades": len(result.trades),
            "max_abs_trade_difference_bp": max(t.error_bp for t in result.trades),
            "carried_mark_legs": sum(leg.carried for leg in result.legs),
        },
    }
    return summary, _private_daily_marks(result, marked, exited, coverage)


def _order_stats(
    orders: Sequence[Order], roots: Mapping[str, str], costs: Mapping[str, desk_cost.DeskCost]
) -> dict[str, Any]:
    sizes: dict[str, list[float]] = {root: [] for root in sorted(set(ROOTS.values()))}
    for order in orders:
        sizes[roots[order.contract]].append(abs(order.signed_dv01_usd))
    above = sum(
        size / 1000.0 > costs[root].dv01_max_k
        for root, orders_dv01_usd in sizes.items()
        for size in orders_dv01_usd
    )
    return {
        "orders": len(orders),
        "orders_by_root": {root: len(values) for root, values in sizes.items()},
        "largest_order_dv01_usd_by_root": {
            root: max(values, default=0.0) for root, values in sizes.items()
        },
        "any_order_above_fitted_range": above > 0,
        "orders_above_fitted_range": above,
    }


def _summarize_sized(
    result: ReplayResult,
    fills: Sequence[Fill],
    coverage: Coverage,
    costs: Mapping[str, desk_cost.DeskCost],
) -> tuple[dict[str, Any], pd.DataFrame]:
    marked, exited = _daily_ledgers(result, coverage)
    cohorts = reconcile_windows(result, coverage.samples)
    roots = {fill.contract: fill.root for fill in fills}
    cutoffs = {leg.ts: leg.day for leg in result.legs}
    scored = {
        day: sample
        for day, sample in coverage.samples.items()
        if day <= coverage.shared[sample][-1]
    }
    orders: dict[str, list[Order]] = defaultdict(list)
    for order in result.orders:
        if (sample := scored.get(cutoffs[order.ts])) is not None:
            orders[sample].append(order)
    samples = {}
    for sample in SAMPLE.values():
        net = _score_days(marked, coverage, sample).sum(axis=1)
        days = [day for day, label in scored.items() if label == sample]
        pnl = _pnl_totals(marked, days)
        _reconcile(f"{sample} marked net", float(net.sum()), pnl["net_usd"])
        _reconcile(
            f"{sample} marked cost", math.fsum(o.cost_usd for o in orders[sample]), pnl["cost_usd"]
        )
        samples[sample] = {
            **_stats(net),
            **pnl,
            "worst_day_usd": float(net.min()),
            "worst_day": net.idxmin().isoformat(),
            "cost_share_of_gross": pnl["cost_usd"] / pnl["gross_usd"] if pnl["gross_usd"] else None,
            **_order_stats(orders[sample], roots, costs),
            "n_trades_by_entry": cohorts[sample].n_trades,
            "carried_mark_legs": sum(
                leg.carried and leg.day in scored and scored[leg.day] == sample
                for leg in result.legs
            ),
        }
    summary = {
        "samples": samples,
        "all_dates": {
            **_order_stats(result.orders, roots, costs),
            "peak_sleeve_gross_dv01_usd": result.peak_sleeve_gross_dv01_usd,
            "peak_contract_gross_dv01_usd": max(o.gross_dv01_usd for o in result.orders),
            "max_abs_trade_reconciliation_bp": max(t.error_bp for t in result.trades),
        },
    }
    return summary, _private_daily_marks(result, marked, exited, coverage)


def _fill_record(
    fill: Fill,
    costs: Mapping[str, desk_cost.DeskCost],
    *,
    cost_mult: float = 1.0,
    extrapolate: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    row = asdict(fill)
    del row["price"]
    day = row.pop("day")
    return row | {
        "session_date": day,
        "fill_price_points": fill.price.points,
        "price_available_at": fill.price.available_at,
        "price_source": fill.price.source,
        "calendar_target_ts": clock(day) if fill.rule_id in (FOMC, EOM) else None,
        "side": "buy" if fill.signed_dv01_usd > 0 else "sell",
        "size_dv01_usd": abs(fill.signed_dv01_usd),
        "desk_cost_usd": order_cost_usd(
            costs[fill.root], fill.signed_dv01_usd, cost_mult=cost_mult, extrapolate=extrapolate
        ),
        **extra,
    }


def _private_outputs(
    standalone: Sequence[RoundTrip],
    cases: Mapping[str, Sequence[Fill]],
    reports: Mapping[str, ReplayResult],
    daily: Sequence[pd.DataFrame],
    *,
    windows: Mapping[str, Windows],
    costs: Mapping[str, desk_cost.DeskCost],
    coverage: Coverage,
    cost_multipliers: Mapping[str, float] | None = None,
) -> dict[str, pd.DataFrame]:
    attributed = {
        (variant, leg.trade_id, leg.ts, leg.kind): leg.cost_usd
        for variant, result in reports.items()
        for leg in result.legs
        if leg.kind != "mark"
    }
    standalone_entries = {trip.entry.trade_id: trip.entry for trip in standalone}
    multipliers = cost_multipliers or {}
    frames = {
        "book_fills.parquet": pd.DataFrame(
            [
                _fill_record(
                    fill,
                    costs,
                    cost_mult=multipliers.get(variant, 1.0),
                    extrapolate=cost_multipliers is not None,
                    variant=variant,
                    attributed_order_cost_usd=attributed[
                        variant, fill.trade_id, fill.fill_ts, fill.action
                    ],
                    session_sample=coverage.samples.get(fill.day),
                    entry_sample=coverage.samples.get(standalone_entries[fill.trade_id].day),
                    original_decision_ts=standalone_entries[fill.trade_id].decision_ts,
                )
                for variant, fills in cases.items()
                for fill in fills
            ]
        ).sort_values(["variant", "fill_ts", "action", "rule_id", "trade_id"]),
        "book_orders.parquet": pd.DataFrame(
            [
                asdict(order) | {"variant": variant}
                for variant, result in reports.items()
                for order in result.orders
            ]
        ),
        "mark_legs.parquet": pd.DataFrame(
            [
                asdict(leg) | {"variant": variant}
                for variant, result in reports.items()
                for leg in result.legs
            ]
        ),
        "daily_marks.parquet": pd.concat(daily, ignore_index=True),
    }
    if cost_multipliers is not None:
        return {f"sized_{name}": frame for name, frame in frames.items()}
    keys = {FOMC: "fomc1", EOM: "eom1", OFI: "ofi1"}
    frames["standalone_fills.parquet"] = pd.DataFrame(
        [
            _fill_record(
                fill,
                costs,
                sample=SAMPLE[_date_window(trip.entry.day, windows[keys[fill.rule_id]])],
            )
            for trip in standalone
            for fill in (trip.entry, trip.exit)
        ]
    ).sort_values(["fill_ts", "action", "rule_id", "trade_id"])
    return frames


def _code_hash() -> str:
    paths = (Path(__file__), REPO_ROOT / "src/ustalpha/combo/replay.py")
    return hashlib.sha256(b"\0".join(path.read_bytes() for path in paths)).hexdigest()


def _trials(
    standalone: Mapping[str, Any], variants: Mapping[str, Any], baseline: Baseline
) -> list[dict[str, Any]]:
    code = _code_hash()
    rows = []
    for rule, results in standalone.items():
        for window, stats in results.items():
            if rule == OFI:
                n_obs, mean, unit = stats["n_days"], stats["usd_per_day"], "USD/session"
            else:
                n_obs, mean, unit = stats["net"]["n"], stats["net"]["usd_per_trade"], "USD/trade"
            rows.append(
                (
                    f"standalone/{rule.replace(' ', '-')}",
                    SAMPLE[window],
                    "mean_net",
                    mean,
                    unit,
                    n_obs,
                    "Verified against the frozen USD 3k standalone desk aggregates.",
                )
            )
    for name, variant in variants.items():
        for sample, stats in variant["samples"].items():
            book = stats["marked"]["book"]
            rows.append(
                (
                    f"capbook/{name}",
                    sample,
                    "mean_net",
                    book["net_usd_per_session"],
                    "USD/session",
                    book["sessions"],
                    "Historical replay, 15:00 New York marks.",
                )
            )
    for sample, cases in baseline.stats.items():
        for case, stats in cases.items():
            book = stats["book"]
            name = "historical-exit" if case == "on_time" else "historical-avg-delay"
            rows.append(
                (
                    f"capbook/{name}",
                    sample,
                    "mean_net",
                    book["net_usd_per_session"],
                    "USD/session",
                    book["sessions"],
                    "Reconstructed published exit-booked reference.",
                )
            )
    return [
        {
            "candidate_id": f"COMBO-1/{name}",
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": value,
            "unit": unit,
            "n_obs": n_obs,
            "cost_id": COST_ID,
            "code": code,
            "status": "ok",
            "note": note,
        }
        for name, sample, metric, value, unit, n_obs, note in rows
    ]


def _check_3k_fills(fills: Mapping[str, Sequence[Fill]], cap: CapInputs) -> None:
    for timing, ofi in ((ON_TIME, cap.on_time), (OFI_LATE, cap.delayed)):
        reference = Counter(
            fill for trade in chain(cap.calendar, ofi) for fill in (trade.entry, trade.exit)
        )
        if Counter(fills[timing]) != reference:
            msg = f"USD 3k {timing}: sized fills differ from round one"
            raise AssertionError(msg)


def _check_3k_cash(sized: Mapping[str, Any], reference: Mapping[str, Any]) -> None:
    for timing, name in ((ON_TIME, "planned"), (OFI_LATE, "ofi-delay")):
        for mode in ORDER_MODES:
            case = name + ("-netted" if mode == "netted_orders" else "")
            for sample, stats in sized[timing][mode]["samples"].items():
                old = reference[case]["samples"][sample]
                old_book = old["marked"]["book"]
                old_dollars = old_book | old["reconciliation"]["mark_date_totals"]
                label = f"USD 3k {sample} {case}"
                _reconcile(f"{label} sessions", stats["sessions"], old_book["sessions"])
                _reconcile(f"{label} Sharpe", stats["annual_sharpe"], old_book["annual_sharpe"])
                for metric in (
                    *PNL_FIELDS,
                    "net_usd_per_session",
                    "daily_sd_usd",
                    "max_drawdown_usd",
                ):
                    _reconcile(
                        f"{label} {metric}", round(stats[metric], 2), round(old_dollars[metric], 2)
                    )


def _sized_trials(variants: Mapping[str, Any]) -> list[dict[str, Any]]:
    code = _code_hash()
    session_metrics = {
        "net_usd_per_session": "USD/session",
        "daily_sd_usd": "USD",
        "annual_sharpe": "ratio",
        "max_drawdown_usd": "USD",
        "worst_day_usd": "USD",
        "gross_usd": "USD",
        "net_usd": "USD",
        "cost_share_of_gross": "fraction",
    }
    order_metrics = {"cost_usd": "USD", "orders": "orders", "orders_above_fitted_range": "orders"}
    rows = []
    for name, variant in variants.items():
        for timing, modes in variant["timings"].items():
            for mode, case in modes.items():
                for sample, stats in case["samples"].items():
                    metrics = (
                        {
                            field: (stats[field], unit, stats["sessions"])
                            for field, unit in session_metrics.items()
                        }
                        | {
                            field: (stats[field], unit, stats["orders"])
                            for field, unit in order_metrics.items()
                        }
                        | {
                            f"largest_order_dv01_usd_{root}": (
                                size,
                                "USD DV01",
                                stats["orders_by_root"][root],
                            )
                            for root, size in stats["largest_order_dv01_usd_by_root"].items()
                        }
                    )
                    rows.extend(
                        {
                            "candidate_id": f"COMBO-1/sized/{name}",
                            "run_id": SIZED_RUN_ID,
                            "sample": sample,
                            "metric": f"{timing}.{mode}.{metric}",
                            "value": value,
                            "unit": unit,
                            "n_obs": n_obs,
                            "cost_id": COST_ID,
                            "code": code,
                            "status": "ok",
                            "note": "Historical combination baseline, 15:00 New York marks.",
                        }
                        for metric, (value, unit, n_obs) in metrics.items()
                    )
    return rows


def _trial_text(target: Path, trials: Sequence[dict[str, Any]]) -> str:
    keys = ("candidate_id", "run_id", "sample", "metric")
    pending = {tuple(row[key] for key in keys): json.dumps(row, allow_nan=False) for row in trials}
    lines = target.read_text().splitlines(keepends=True) if target.exists() else []
    for i, line in enumerate(lines):
        if line.strip():
            record = json.loads(line)
            if (replacement := pending.pop(tuple(record[key] for key in keys), None)) is not None:
                lines[i] = replacement + "\n"
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    return "".join(chain(lines, (line + "\n" for line in pending.values())))


def _write_frontier(variants: Mapping[str, Any], target: Path) -> None:
    figure = Figure(figsize=(8.8, 6), layout="constrained")
    net_ax, sharpe_ax = figure.subplots(2, 1, sharex=True)
    figure.suptitle("COMBO-1 validation by gross DV01 limit", fontsize=17, fontweight="bold")
    for stressed, label, color, marker, style in (
        (False, "Desk cost", "#156A86", "o", "-"),
        (True, "1.5x desk cost", "#B54F2A", "s", "--"),
    ):
        rows = [v for name, v in variants.items() if name.endswith("-stress") == stressed]
        limits_k = [v["limit_dv01_usd"] / 1000 for v in rows]
        validation = [v["timings"][ON_TIME]["sleeve_orders"]["samples"]["validation"] for v in rows]
        for axis, metric in ((net_ax, "net_usd_per_session"), (sharpe_ax, "annual_sharpe")):
            axis.plot(
                limits_k,
                [row[metric] for row in validation],
                color=color,
                marker=marker,
                linestyle=style,
                linewidth=2,
                label=label,
            )
    net_ax.axhline(3000, color="#747D84", linewidth=1, linestyle=":", label="USD 3k/session target")
    net_ax.set_title("On-time OFI-1b · sleeve orders", loc="left", fontsize=11)
    net_ax.set_ylabel("Net USD per session")
    net_ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    net_ax.legend(loc="best", frameon=False)
    sharpe_ax.set_ylabel("Annualized Sharpe")
    sharpe_ax.set_xlabel("Gross DV01 limit (USD thousands)")
    sharpe_ax.set_xticks(limits_k)
    for axis in (net_ax, sharpe_ax):
        axis.grid(axis="y", alpha=0.2)
        axis.spines[["top", "right"]].set_visible(False)
    figure.savefig(target, dpi=170, metadata={"Title": "COMBO-1 validation sizing frontier"})


def _write_outputs(
    summary: Mapping[str, Any],
    frames: Mapping[str, pd.DataFrame],
    trials: Sequence[dict[str, Any]],
    *,
    stem: str = "replay",
) -> None:
    target = REPORT_DIR.parent / "trials.jsonl"
    PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(dir=PRIVATE_DIR) as private_stage,
        TemporaryDirectory(dir=REPORT_DIR) as public_stage,
    ):
        for filename, frame in frames.items():
            frame.to_parquet(Path(private_stage) / filename, index=False)
        public_json = Path(public_stage) / f"{stem}.json"
        trial_jsonl = Path(public_stage) / "trials.jsonl"
        public_files = [public_json]
        public_json.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
        if stem == "sized":
            figure = Path(public_stage) / "sized_frontier.png"
            _write_frontier(summary["variants"], figure)
            public_files.append(figure)
        trial_jsonl.write_text(_trial_text(target, trials))

        for filename in frames:
            (Path(private_stage) / filename).replace(PRIVATE_DIR / filename)
        for path in public_files:
            path.replace(REPORT_DIR / path.name)
        trial_jsonl.replace(target)


def _sized_run(
    calendar: Sequence[RoundTrip],
    ofi: Sequence[OfiBlock],
    schedule: Mapping[str, CalendarHold],
    coverage: Coverage,
    *,
    marks: Sequence[SessionMark],
    costs: Mapping[str, desk_cost.DeskCost],
    windows: Mapping[str, Windows],
    limits: Sequence[int],
    cost_mult: float,
    reference_cap: CapInputs | None,
) -> None:
    targets = _development_sizes(costs)
    cases, results, variants, multipliers = {}, {}, {}, {}
    daily = []
    for limit in sorted(limits):
        fills_by_timing = _sized_fills(
            calendar, ofi, schedule, coverage, targets, limit_dv01_usd=limit
        )
        if limit == CAP_DV01_USD and reference_cap is not None:
            _check_3k_fills(fills_by_timing, reference_cap)
        if limit == SIZED_LIMITS[-1] and (
            math.fsum(targets.values()) > limit
            or any(
                abs(fill.signed_dv01_usd) != targets[fill.rule_id]
                for fills in fills_by_timing.values()
                for fill in fills
            )
        ):
            msg = "the largest declared limit clipped a sleeve's target DV01"
            raise AssertionError(msg)
        name = f"L{limit // 1000}k"
        cost_levels = {name: 1.0, f"{name}-stress": cost_mult}
        for variant, mult in cost_levels.items():
            variants[variant] = {
                "limit_dv01_usd": limit,
                "cost_mult": mult,
                "timings": {timing: {} for timing in fills_by_timing},
            }
        for (timing, fills), (mode, net_roots) in product(
            fills_by_timing.items(), ORDER_MODES.items()
        ):
            for variant, mult in cost_levels.items():
                case = f"{variant}/{timing}/{mode}"
                result = replay(
                    fills,
                    marks,
                    costs,
                    cap_dv01_usd=limit,
                    net_roots=net_roots,
                    cost_mult=mult,
                    extrapolate=True,
                )
                cases[case], results[case], multipliers[case] = fills, result, mult
                aggregate, daily_frame = _summarize_sized(result, fills, coverage, costs)
                variants[variant]["timings"][timing][mode] = aggregate
                daily.append(daily_frame.assign(variant=case))
            base = results[f"{name}/{timing}/{mode}"].orders
            stress = results[f"{name}-stress/{timing}/{mode}"].orders
            if any(
                replace(order, cost_usd=order.cost_usd * cost_mult) != shocked
                for order, shocked in zip(base, stress, strict=True)
            ):
                msg = f"{name} {timing} {mode}: stress changed more than the per-order cost"
                raise AssertionError(msg)
        if limit == CAP_DV01_USD:
            reference = json.loads((REPORT_DIR / "replay.json").read_text())["replay"]
            _check_3k_cash(variants[name]["timings"], reference)
        print(f"USD {limit:,} gross DV01 replayed and reconciled at both cost levels", flush=True)

    summary = {
        "kind": "historical combination baseline",
        "run_id": SIZED_RUN_ID,
        "cost_id": COST_ID,
        "cutoff_et": "15:00 America/New_York (14:59 bar close)",
        "development_target_dv01_usd_by_sleeve": targets,
        "min_ofi_order_dv01_usd": MIN_OFI_DV01_USD,
        "calendar_reservation": "Peak published allocation through each covered calendar hold.",
        "usd_3k_round_one_check": reference_cap is not None,
        "coverage": {
            sample: {
                "first": days[0].isoformat(),
                "last": days[-1].isoformat(),
                "sessions": len(days),
            }
            for sample, days in coverage.shared.items()
        },
        "variants": variants,
    }
    frames = _private_outputs(
        [*calendar, *(trade for block in ofi for trade in block.trades)],
        cases,
        results,
        daily,
        windows=windows,
        costs=costs,
        coverage=coverage,
        cost_multipliers=multipliers,
    )
    _write_outputs(summary, frames, _sized_trials(variants), stem="sized")


def _cli_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-only", action="store_true", help="stop after the USD 3k sleeve checks"
    )
    parser.add_argument(
        "--limits",
        type=int,
        nargs="+",
        choices=SIZED_LIMITS,
        help="run sized-book replay at the given declared limits in USD gross DV01",
    )
    parser.add_argument(
        "--cost-mult",
        type=float,
        choices=(STRESS_MULT,),
        help="sized-book per-order stress multiplier (default 1.5, alongside base cost)",
    )
    args = parser.parse_args()
    if args.cost_mult is not None and args.limits is None:
        parser.error("--cost-mult requires --limits")
    if args.limits is not None and (args.verify_only or len(set(args.limits)) != len(args.limits)):
        parser.error("--limits needs distinct limits and cannot be combined with --verify-only")
    return args


def main() -> None:
    args = _cli_args()
    if not os.environ.get("USTALPHA_DATA_DIR"):
        msg = "set USTALPHA_DATA_DIR to the authorized study bundle"
        raise SystemExit(msg)
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    costs = desk_cost.load(DATA_DIR / "desk_cost.toml")
    dates = pd.read_csv(CONFIG_DIR / "calendars/fomc_events.csv", usecols=["date", "scheduled"])
    meeting_days = set(pd.to_datetime(dates.loc[dates["scheduled"].eq(1), "date"]).dt.date)
    full = _calendar_prices(
        DATA_DIR / "studies/seas1_full", lo=date(2022, 6, 1), hi=date(2026, 10, 31)
    )
    sleeves: dict[str, CalendarSleeve] = {}
    standalone = {}
    sources = [full]
    for rule, name, window in ((FOMC, fomc1, "fomc1"), (EOM, eom1, "eom1")):
        historical = _calendar_prices(
            name.study_dir(),
            lo=FIRST_EXTRACT_SESSION,
            hi=date.fromisoformat(windows[window]["validation"][1]),
        )
        sleeve = _calendar_sleeve(rule, historical, full)
        sleeves[rule] = sleeve
        standalone[rule] = _verify_calendar(rule, sleeve, windows[window], costs)
        sources.append(historical)
        print(
            f"{rule}: {len(sleeve.trades):,} trades reproduce at USD 3k in all three windows",
            flush=True,
        )
    ofi, standalone[OFI] = _ofi_sleeve(windows["ofi1"], costs, meeting_days)
    print(
        f"{OFI}: {sum(len(block.trades) for block in ofi):,} trades reproduce at USD 3k in all three windows",
        flush=True,
    )
    if args.verify_only:
        return
    coverage = _coverage(windows, ofi, sleeves[EOM])
    baseline = _historical_baseline(coverage, costs)
    calendar = [*sleeves[FOMC].trades, *sleeves[EOM].trades]
    schedule = _schedule(windows, meeting_days)
    marks = _session_marks(coverage, sources, ofi)
    if args.limits is not None:
        _sized_run(
            calendar,
            ofi,
            schedule,
            coverage,
            marks=marks,
            costs=costs,
            windows=windows,
            limits=args.limits,
            cost_mult=args.cost_mult or STRESS_MULT,
            reference_cap=_cap_inputs(calendar, ofi, schedule, coverage, baseline)
            if int(CAP_DV01_USD) in args.limits
            else None,
        )
        return
    cap = _cap_inputs(calendar, ofi, schedule, coverage, baseline)
    cases = {}
    variants = {}
    results = {}
    daily = []
    for name, ofi_trades in (("planned", cap.on_time), ("ofi-delay", cap.delayed)):
        fills = [
            fill for trade in chain(cap.calendar, ofi_trades) for fill in (trade.entry, trade.exit)
        ]
        for suffix, roots in (("", frozenset()), ("-netted", frozenset({"ZN"}))):
            variant = name + suffix
            cases[variant] = fills
            result = replay(fills, marks, costs, net_roots=roots)
            results[variant] = result
            variants[variant], daily_variant = _summarize_replay(result, coverage)
            daily.append(daily_variant.assign(variant=variant))
    diagnostics = cap.diagnostics
    reference_rolls = {day: row.front_id for source in sources for day, row in source.rolls.items()}
    summary = {
        "kind": "historical combination baseline",
        "cost_id": COST_ID,
        "cap_dv01_usd": CAP_DV01_USD,
        "cutoff_et": "15:00 America/New_York (14:59 bar close)",
        "standalone_usd_3k": {
            rule: {SAMPLE[key]: value for key, value in samples.items()}
            for rule, samples in standalone.items()
        },
        "planning": {
            "calendar_trades_filled": len(calendar),
            "calendar_trades_at_half": sum(
                t.entry.signed_dv01_usd == CAP_DV01_USD / 2 for t in cap.calendar
            ),
            "calendar_fills_before_1500": sum(
                fill.fill_ts < clock(fill.day) for t in calendar for fill in (t.entry, t.exit)
            ),
            "calendar_trades_with_reference_roll_inside_hold": sum(
                any(
                    a != b
                    for a, b in pairwise(
                        [
                            reference_rolls[day]
                            for day in coverage.days
                            if t.entry.day <= day <= t.exit.day and day in reference_rolls
                        ]
                    )
                )
                for t in calendar
            ),
            "unpriced_calendar_holds": sum(len(sleeve.unpriced) for sleeve in sleeves.values()),
            "superseded_or_cancelled_calendar_holds": sum(
                hold.cancelled_at is not None for hold in schedule.values()
            ),
            **{key: len(value) for key, value in diagnostics.items() if key != "ofi"},
        },
        "ofi_delay_audit": diagnostics["ofi"],
        "historical_book_json": baseline.stats,
        "replay": variants,
    }
    frames = _private_outputs(
        [*calendar, *(t for block in ofi for t in block.trades)],
        cases,
        results,
        daily,
        windows=windows,
        costs=costs,
        coverage=coverage,
    )
    _write_outputs(summary, frames, _trials(standalone, variants, baseline))
    for key, value in diagnostics.items():
        if key != "ofi":
            print(key, value)
    print("Reconciled all cap variants and wrote the historical replay and trial records.")


if __name__ == "__main__":
    main()
