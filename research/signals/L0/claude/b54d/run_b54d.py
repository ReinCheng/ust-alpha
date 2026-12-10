"""L0 batch 54, build D: ECBCLK-1 (the ECB decision as a timed clock in the CLOCKWF-1 machine).

Binding text: card ECBCLK-1 of ``research/signals/L0/batch_2026-12-10_b54_etfecb.md`` and section 2
of ``research/ideas/round52_2026-12-10/SCOUT_FOREIGN.md``; numbered rulings in ``RULINGS`` below
(written before any ECBCLK-1 return was computed). The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (sha256 checked);
only its clock list is extended (22 clocks) and the ECB minutes join its release-minute slots. Run
from the repo root::

    uv run --locked python research/signals/L0/claude/b54d/run_b54d.py

Test years 2013-2024; every input is cut at 2024-12-31 (the frozen readers' seal). Writes
``results.json`` and ``trials.jsonl`` here. Aggregates only: no price level, no ledger, no cost
parameter, no local path.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA_PREFIX: Final = "8a0b623d"
CANDIDATE: Final = "ECBCLK-1/H1/b54d"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
REPRO: Final[dict[str, float]] = {"2013-2018": 0.5792, "2019-2024": 1.0405}
SAMPLES: Final = {"2013-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
ECB: Final = "ecb"
ECB_WINDOWS: Final = ("W2", "W3")
SHIFTS: Final = (7, 14)  # shifted-Thursday placebo: calendar days later (same weekday)
PASS_SHARPE: Final = REPRO[DECISION]
PASS_PLACEBO_Q: Final = 90.0
NY: Final = ZoneInfo("America/New_York")
BERLIN: Final = ZoneInfo("Europe/Berlin")
ECB_FILE: Final = "ecb_decisions.csv"

RULINGS: Final = (
    "1 Machine: the frozen clockwf1_frozen.py is imported unchanged (sha256 must start 8a0b623d). "
    "CLOCKWF-1 is first rerun on its 21 clocks (automatic training lag) from the same inputs and "
    "the run stops unless the full book gives Sharpe 0.5792 (2013-2018) and 1.0405 (2019-2024) "
    "to 4 decimals.",
    "2 Seal: test years 2013-2024 only, refused before anything is read otherwise; the frozen "
    "config with post_pass=False cuts every input at 2024-12-31 and its guard raises on a later "
    "row; the ECB file is read through the frozen _csv (cut at 2024-12-31, guarded) and every "
    "input's latest loaded date is re-asserted <= 2024-12-31.",
    "3 ECB events: rows of configs/calendars/ecb_decisions.csv with scheduled = 1 and date <= "
    "2024-12-31; the release instant is release_time_utc, converted to America/New_York with "
    "zoneinfo rules (07:45 or 08:15 ET normally, 08:45 or 09:15 in the US-EU DST-gap weeks). The "
    "run checks that release_time_utc equals release_time_local in Europe/Berlin on every used "
    "row and that the New York date is the decision date. Unscheduled rows (no time) are "
    "excluded. A date without a ZN 15:00 mark is dropped (frozen clock_from_dates); one event "
    "per session. Decision days are mostly Thursdays (one Wednesday, 2013-10-02, kept as dated).",
    "4 Slots: the ECB New York minutes join the frozen release-minute slots, so the frozen "
    "load_inputs runs with the ECB clock added to its raw calendars while the clock list is "
    "extended (frozen code path; only the slot list and clock list grow). Slot prices of the 21 "
    "old clocks are unchanged (the windows are minute-relative).",
    "5 Windows: frozen spans of a timed clock, W2 and W3 only: W2 = mark D-1 to the last close of "
    "bars starting T-60..T-2 (the price one minute before release, strictly before T); W3 = close "
    "of the first bar starting T..T+29 (the first price after the release minute) to mark D. "
    "12 frozen instruments: 24 ECB cells. W3 contains the press conference (08:30/08:45 ET) and "
    "Thursday's 08:30 US data: reported, not filtered.",
    "6 Clock-list extension only: CLOCKS becomes the 21 frozen clocks + 'ecb' (last) while the "
    "22-clock machine runs (frozen select_year reads it at call time), then is restored. "
    "Selection (one cell per clock, highest training t >= 2.5 automatic lag, n >= 30, net mean > "
    "0 in both halves), equal-risk sizing with one common scale over all held cells, netting, "
    "OPS-1 footprint, costs (desk-v1 Treasury legs, tick-v1 pack; never written) and statistics "
    "are the frozen ones.",
    "7 22-clock book: full book 2013-2018 and 2019-2024: Sharpe, NW t lag 10 (automatic t "
    "reported), years positive. Gate 1: 2019-2024 Sharpe >= 1.0405 (CLOCKWF-1 reproduced).",
    "8 ECB sub-book: the daily net of the held ECB cells only, at their 22-clock weights (frozen "
    "book_legs dropping the other 21 clocks; orders net inside the sub-book). Statistic = summed "
    "net 2019-2024 in bp per USD 3k DV01 unit; 0 when no ECB cell is held.",
    "9 Frozen placebo: frozen placebo_clocks on all 22 real clocks (seed 20261209 + k, 200 "
    "calendars; the fake ECB clock keeps each year's real ECB minutes, shuffled), the same "
    "22-clock machine; percentile of the real ECB sub-book net among the placebo sub-book nets "
    "(ties half, frozen _pct) and the placebo 90th percentile (numpy linear).",
    "10 Shifted-Thursday placebo: each scheduled ECB date moved 7 and 14 calendar days later "
    "(same weekday), at the same New York minute as the real event; a shifted date is dropped "
    "when it is not a master session or when its ISO week (Mon-Sun) contains any ECB decision "
    "row (scheduled or not); the other 21 clocks real; the same machine. Two values per period: "
    "'above the 90th percentile' = strictly above numpy.percentile(values, 90) (linear). The "
    "count of shifted events whose minute would differ if the Frankfurt wall-clock time were "
    "converted on the shifted date is reported, never used.",
    "11 Gate 2: ECB sub-book net 2019-2024 > 0, strictly above the frozen placebo p90 and "
    "strictly above the shifted-Thursday p90. Gate 3 (both builds agree) is judged at "
    "reconciliation, not here.",
    "12 Verdict: 'no change' if no ECB cell is eligible (hence held) in any test year 2013-2024; "
    "else 'pass' when gates 1 and 2 hold, 'fail' otherwise. No 2025-2026 read (spent family).",
    "13 Output: aggregates only (no price level, no ledger, no cost parameter, no local path); "
    "trials.jsonl as the b51o format, cost_id desk-v1+tick-v1, samples development = 2013-2018 "
    "and validation = 2019-2024 (the frozen machine's labels for these years).",
)


def load_frozen(path: Path = FROZEN_PATH) -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its sha256 (ruling 1).

    Raises:
        ValueError: the file's hash does not start with the registered prefix.
        ImportError: the file cannot be loaded.
    """
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if not digest.startswith(FROZEN_SHA_PREFIX):
        msg = f"frozen machine hash {digest[:8]} != registered {FROZEN_SHA_PREFIX}"
        raise ValueError(msg)
    name = "clockwf1_frozen_b54d"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final[Any] = load_frozen()
CLOCKS21: Final[tuple[str, ...]] = tuple(F.CLOCKS)
CLOCKS22: Final[tuple[str, ...]] = (*CLOCKS21, ECB)


# ------------------------------------------------------------------ the ECB clock (pure)


def ny_minute(utc_iso: str) -> tuple[date, int]:
    """New York date and minute of day of a tz-aware ISO 8601 instant (ruling 3).

    Raises:
        ValueError: the text has no UTC offset.
    """
    t = datetime.fromisoformat(utc_iso)
    if t.tzinfo is None:
        msg = f"instant {utc_iso!r} is not tz-aware"
        raise ValueError(msg)
    local = t.astimezone(NY)
    return local.date(), local.hour * 60 + local.minute


def berlin_to_utc(day: date, hhmm: str) -> datetime:
    """UTC instant of a Europe/Berlin wall-clock time on ``day``."""
    h, m = (int(x) for x in hhmm.split(":"))
    return datetime(day.year, day.month, day.day, h, m, tzinfo=BERLIN).astimezone(UTC)


def dst_gap(day: date) -> bool:
    """True when New York and Frankfurt disagree on daylight saving time at noon UTC of ``day``."""
    t = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    ny, de = t.astimezone(NY).dst(), t.astimezone(BERLIN).dst()
    return bool(ny) != bool(de)


@dataclass(frozen=True, slots=True, kw_only=True)
class EcbCalendar:
    """Scheduled ECB decisions (date, New York minute) and every decision date (any kind)."""

    days: tuple[date, ...]
    minutes: tuple[int, ...]
    all_days: tuple[date, ...]


def ecb_calendar(frame: pd.DataFrame) -> EcbCalendar:
    """Scheduled events of the ECB file (already cut at the seal) with their NY minutes.

    Raises:
        ValueError: a scheduled row has no time, its UTC time disagrees with the Berlin wall
            clock, or its New York date is not the decision date.
    """
    sched = frame.loc[frame["scheduled"].astype(str).str.strip().eq("1")].sort_values("date")
    days: list[date] = []
    minutes: list[int] = []
    for d, local, utc in zip(
        sched["date"], sched["release_time_local"], sched["release_time_utc"], strict=True
    ):
        if not isinstance(utc, str) or not isinstance(local, str):
            msg = f"scheduled ECB row {d} has no release time"
            raise ValueError(msg)
        if berlin_to_utc(d, local) != datetime.fromisoformat(utc).astimezone(UTC):
            msg = f"ECB row {d}: release_time_utc {utc} != {local} Europe/Berlin"
            raise ValueError(msg)
        ny_day, minute = ny_minute(utc)
        if ny_day != d:
            msg = f"ECB row {d}: New York date {ny_day} differs"
            raise ValueError(msg)
        days.append(d)
        minutes.append(minute)
    return EcbCalendar(
        days=tuple(days), minutes=tuple(minutes), all_days=tuple(sorted(set(frame["date"])))
    )


def read_ecb(end: date) -> EcbCalendar:
    """The ECB calendar through ``end`` via the frozen guarded reader (rulings 2-3)."""
    return ecb_calendar(F._csv(F.REPO_ROOT / "configs" / "calendars" / ECB_FILE, "date", end))


def shifted_events(
    ecb: EcbCalendar, sessions: Mapping[date, int], shift_days: int
) -> tuple[list[date], list[int], dict[str, int]]:
    """Shifted-Thursday placebo dates and minutes (ruling 10) and the drop counts."""
    weeks = {d.isocalendar()[:2] for d in ecb.all_days}
    days: list[date] = []
    mins: list[int] = []
    drops = {"not_a_session": 0, "in_an_ecb_week": 0}
    for d, m in zip(ecb.days, ecb.minutes, strict=True):
        s = d + timedelta(days=shift_days)
        if s.isocalendar()[:2] in weeks:
            drops["in_an_ecb_week"] += 1
            continue
        if s not in sessions:
            drops["not_a_session"] += 1
            continue
        days.append(s)
        mins.append(m)
    return days, mins, drops


def frankfurt_minute_differs(ecb: EcbCalendar, shifted: Sequence[date], src: Sequence[date]) -> int:
    """Shifted events whose minute would differ under the Frankfurt wall clock (report only)."""
    by_src = dict(zip(ecb.days, ecb.minutes, strict=True))
    n = 0
    for s, d in zip(shifted, src, strict=True):
        local = "14:15" if d >= date(2022, 7, 21) else "13:45"
        n += ny_minute(berlin_to_utc(s, local).isoformat())[1] != by_src[d]
    return n


@contextmanager
def clock_list(names: tuple[str, ...]) -> Iterator[None]:
    """Extend the frozen module's clock list for one run (ruling 6), then restore it."""
    old = F.CLOCKS
    F.CLOCKS = names
    try:
        yield
    finally:
        F.CLOCKS = old


@contextmanager
def with_ecb_raw(ecb: EcbCalendar) -> Iterator[None]:
    """Frozen raw calendars plus the ECB clock (ruling 4), for one ``load_inputs`` call."""
    old = F.raw_calendars

    def patched(root: Path, end: date) -> Any:
        raw = old(root, end)
        raw[ECB] = (list(ecb.days), list(ecb.minutes))
        return raw

    F.raw_calendars = patched
    try:
        with clock_list(CLOCKS22):
            yield
    finally:
        F.raw_calendars = old


# ------------------------------------------------------------------ the 22-clock machine

BOOKS22: Final[dict[str, frozenset[str]]] = {
    **F.BOOKS,
    "ecb_only": frozenset(CLOCKS21),
    "ex_ecb": frozenset({ECB}),
}
PLACEBO_BOOKS: Final[dict[str, frozenset[str]]] = {
    "full": frozenset(),
    "ecb_only": frozenset(CLOCKS21),
}


def ecb_cells(clock: Any, bases: Mapping[str, Any], n: int, slots: Any) -> list[Any]:
    """The 24 ECB cells: frozen cells of W2 and W3 only (ruling 5)."""
    return [
        c for c in F.build_cells({clock.name: clock}, bases, n, slots) if c.window in ECB_WINDOWS
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine22:
    """One run of the 22-clock machine: cells held per year and daily net per book."""

    held: dict[int, list[Any]]
    net: dict[str, FloatArray]


def run22(
    clocks21: Mapping[str, Any],
    ecb: Any,
    inp: Any,
    years: Sequence[int],
    books: Mapping[str, frozenset[str]] = BOOKS22,
) -> Machine22:
    """Frozen machine on 21 clocks + the ECB clock (rulings 5-6)."""
    cal, slots = inp.cal, inp.slots
    cells = F.build_cells(clocks21, inp.bases, cal.n, slots) + ecb_cells(
        ecb, inp.bases, cal.n, slots
    )
    with clock_list(CLOCKS22):
        held = {y: F.select_year(cells, cal, y, F.PRIMARY_LAG, inp.footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = [inp.bases[b] for b in F.BASES]
    net: dict[str, FloatArray] = {}
    for book, drop in books.items():
        gross, cost = F.ledger(base_list, F.book_legs(every, drop), cal.n, slots)
        net[book] = gross - cost
    return Machine22(held=held, net=net)


def period_net(net: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Summed daily net over the sessions of ``years`` (bp per USD 3k DV01 unit)."""
    return float(net[np.isin(cal.year, list(years))].sum())


# ------------------------------------------------------------------ checks and reports


def check_years(years: Sequence[int]) -> tuple[int, ...]:
    """Refuse any test year outside 2013-2024 before anything is read (ruling 2).

    Raises:
        ValueError: a year after 2024 or before 2013, or no year.
    """
    ys = tuple(sorted(set(years)))
    if not ys:
        msg = "no test year"
        raise ValueError(msg)
    if ys[-1] > SEAL_END.year:
        msg = f"test year {ys[-1]} is sealed (data from 2025-01-01 is never read here)"
        raise ValueError(msg)
    if ys[0] < TEST_YEARS[0]:
        msg = f"test years start in {TEST_YEARS[0]}; got {ys[0]}"
        raise ValueError(msg)
    return ys


def assert_sealed(loaded: Mapping[str, str]) -> None:
    """Raise ``ValueError`` when any input's latest loaded date is after 2024-12-31."""
    late = {k: v for k, v in loaded.items() if v > SEAL_END.isoformat()}
    if late or not loaded:
        msg = f"seal breached or nothing recorded: {late}"
        raise ValueError(msg)


def book_stats(net: Mapping[str, FloatArray], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics of every book."""
    per = F.periods_for(years)
    return {b: {p: F.period_stats(x, cal, ys) for p, ys in per.items()} for b, x in net.items()}


def by_year(net: Mapping[str, FloatArray], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Sharpe and summed net per test year of every book."""
    return {
        str(y): {
            b: {
                "sharpe": round(F.sharpe(x[cal.year == y]), 3),
                "net_bp": round(float(x[cal.year == y].sum()), 3),
            }
            for b, x in net.items()
        }
        for y in years
    }


def ecb_training(
    cells: Sequence[Any], m: Machine22, cal: Any, years: Sequence[int]
) -> dict[str, Any]:
    """Per test year: ECB cells eligible, the best training t and the held ECB cell (if any)."""
    out: dict[str, Any] = {}
    for y in years:
        best: dict[str, Any] | None = None
        n_eligible = 0
        n_screened = 0
        for c in cells:
            exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
            train = c.valid & (exit_year < y)
            k = int(train.sum())
            if k < F.MIN_TRAIN:
                continue
            n_screened += 1
            sign, t, _, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
            if not math.isfinite(t):
                continue
            n_eligible += int(t >= F.T_MIN and agree)
            if best is None or t > best["train_t"]:
                best = {"cell": c.key, "sign": sign, "train_t": t, "halves_agree": agree, "n": k}
        h = next((h for h in m.held[y] if h.cell.clock == ECB), None)
        held = (
            None
            if h is None
            else {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": h.t,
                "train_n": h.n_train,
                "relative_weight": h.weight,
                "test_events": int(h.test.sum()),
            }
        )
        out[str(y)] = {
            "cells_with_n_ge_30": n_screened,
            "cells_eligible": n_eligible,
            "best": best,
            "held": held,
        }
    return out


def ecb_event_report(
    cal: Any, clock: Any, ecb: EcbCalendar, clocks21: Mapping[str, Any], dropped: int
) -> dict[str, Any]:
    """Counts of the ECB clock (dates and minutes only; no return)."""
    yrs = cal.year[clock.d]
    other = np.zeros(cal.n, dtype=bool)
    for c in clocks21.values():
        other[c.d] = True
    minute = np.asarray(ecb_minutes(clock, cal, ecb), dtype=np.int64)
    gap = [d.isoformat() for d in ecb.days if dst_gap(d)]
    return {
        "scheduled_rows_to_2024": len(ecb.days),
        "events_on_sessions": len(clock.d),
        "dropped_no_mark": dropped,
        "events_2013_2024": int((yrs >= 2013).sum()),
        "per_year": {str(int(y)): int((yrs == y).sum()) for y in np.unique(yrs)},
        "ny_minute_counts": {
            f"{m // 60:02d}:{m % 60:02d}": int(k) for m, k in sorted(Counter(minute).items())
        },
        "dst_gap_dates": gap,
        "weekday_counts": {
            str(k): v for k, v in sorted(Counter(int(w) for w in cal.weekday[clock.d]).items())
        },
        "on_a_clockwf1_clock_day": int(other[clock.d].sum()),
        "not_thursday": [cal.days[int(i)].isoformat() for i in clock.d if cal.weekday[i] != 3],
        "dropped_dates": [
            d.isoformat() for d in ecb.days if cal.days[0] <= d <= cal.days[-1] and d not in cal.pos
        ],
    }


def ecb_minutes(clock: Any, cal: Any, ecb: EcbCalendar) -> list[int]:
    """New York minute of each clock event (from the calendar, by session date)."""
    by_day = dict(zip(ecb.days, ecb.minutes, strict=True))
    return [by_day[cal.days[int(i)]] for i in clock.d]


def cell_validity(cells: Sequence[Any], cal: Any) -> dict[str, Any]:
    """Valid events per ECB cell, 2010-2024 and 2013-2024 (prices present)."""
    out: dict[str, Any] = {}
    for c in cells:
        y = cal.year[np.clip(c.sp.d, 0, cal.n - 1)]
        out[c.key] = {
            "valid": int(c.valid.sum()),
            "valid_2013_2024": int((c.valid & (y >= 2013)).sum()),
        }
    return out


def pct(values: Sequence[float], x: float) -> float:
    """Percentile of ``x`` among ``values`` (share below, ties half; the frozen rule)."""
    return float(F._pct(np.asarray(values, dtype=float), x))


def clean(obj: Any) -> Any:
    """Recursively round floats and replace NaN with None for JSON."""
    match obj:
        case dict():
            return {str(k): clean(v) for k, v in obj.items()}
        case list() | tuple():
            return [clean(v) for v in obj]
        case bool() | np.bool_():
            return bool(obj)
        case float() | np.floating():
            v = float(obj)
            return round(v, 4) if math.isfinite(v) else None
        case np.integer():
            return int(obj)
        case _:
            return obj


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """``trials.jsonl`` rows in the b51o format (finite values only; ruling 13)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 54 build D (Claude), ECBCLK-1; rulings in L0/claude/b54d/run_b54d.py"

    def add(
        sample: str, metric: str, value: float | None, unit: str, n: int, *, extra: str = ""
    ) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        rows.append(
            {
                "candidate_id": CANDIDATE,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": note + extra,
            }
        )

    e = results["ecbclk1"]
    for p, sample in SAMPLES.items():
        full = e["books"]["full"][p]
        n = full["sessions"]
        add(sample, "sharpe", full["sharpe"], "ratio", n, extra="; 22-clock book")
        add(sample, "nw_t_lag10", full["nw_t_lag10"], "t", n, extra="; 22-clock book")
        add(sample, "nw_t_auto", full["nw_t_auto"], "t", n, extra="; 22-clock book")
        add(
            sample,
            "mean_bp_per_session",
            full["mean_daily_net_bp"],
            "bp",
            n,
            extra="; 22-clock book",
        )
        add(sample, "years_positive", full["years_positive"], "count", n, extra="; 22-clock book")
        wf = results["clockwf1_reproduction"]["books"]["full"][p]
        add(sample, "clockwf1_sharpe", wf["sharpe"], "ratio", n, extra="; 21 clocks, reproduced")
        s = e["ecb_subbook"][p]
        add(sample, "ecb_subbook_net_bp", s["net_bp"], "bp", n, extra="; ECB-held-cells sub-book")
        add(
            sample, "ecb_years_held", s["years_held"], "count", n, extra="; ECB-held-cells sub-book"
        )
        pl_n = e["frozen_placebo"]["n"]
        add(
            sample,
            "ecb_subbook_placebo_pct",
            s["frozen_placebo_pct"],
            "pct",
            pl_n,
            extra="; frozen",
        )
        add(sample, "ecb_subbook_placebo_p90_bp", s["frozen_placebo_p90_bp"], "bp", pl_n, extra="")
        add(sample, "ecb_subbook_shifted_p90_bp", s["shifted_p90_bp"], "bp", len(SHIFTS), extra="")
        add(sample, "ecb_subbook_shifted_pct", s["shifted_pct"], "pct", len(SHIFTS), extra="")
    v = e["verdict"]
    if v:
        n = e["books"]["full"][DECISION]["sessions"]
        add(
            "validation",
            "l0_pass",
            float(v["verdict"] == "pass"),
            "bool",
            n,
            extra=f"; {v['verdict']}",
        )
    return rows


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


# ------------------------------------------------------------------ the run


def frozen_placebo(
    inp: Any, clocks21: Mapping[str, Any], ecb: Any, years: Sequence[int], n_placebo: int
) -> tuple[dict[str, list[float]], dict[str, list[float]], dict[str, int], int]:
    """Ruling 9: ECB sub-book net and full Sharpe of each frozen placebo calendar, per period."""
    cal = inp.cal
    per = F.periods_for(years)
    real22 = {**clocks21, ECB: ecb}
    pl_sub: dict[str, list[float]] = {p: [] for p in per}
    pl_full: dict[str, list[float]] = {p: [] for p in per}
    held_any: dict[str, int] = dict.fromkeys(per, 0)
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = F.placebo_clocks(real22, cal, np.random.default_rng(F.SEED + k))
        shortfall += sf
        mp = run22({c: fake[c] for c in CLOCKS21}, fake[ECB], inp, years, PLACEBO_BOOKS)
        for p, pys in per.items():
            pl_sub[p].append(period_net(mp.net["ecb_only"], cal, pys))
            pl_full[p].append(F.sharpe(mp.net["full"][np.isin(cal.year, pys)]))
            held_any[p] += any(h.cell.clock == ECB for y in pys for h in mp.held[y])
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    return pl_sub, pl_full, held_any, shortfall


def shifted_placebo(
    inp: Any, clocks21: Mapping[str, Any], ecb_cal: EcbCalendar, ys: Sequence[int]
) -> tuple[dict[int, Machine22], dict[str, Any]]:
    """Ruling 10: the 22-clock machine with the ECB clock moved 7 and 14 days later."""
    cal = inp.cal
    shifted: dict[int, Machine22] = {}
    shift_info: dict[str, Any] = {}
    for s in SHIFTS:
        sd, sm, drops = shifted_events(ecb_cal, cal.pos, s)
        src = [d - timedelta(days=s) for d in sd]
        sclock, sdrop = F.clock_from_dates(ECB, cal, sd, sm, inp.slots)
        shifted[s] = run22(clocks21, sclock, inp, ys, PLACEBO_BOOKS)
        shift_info[f"plus_{s}d"] = {
            "events": len(sclock.d),
            "events_2013_2024": int((cal.year[sclock.d] >= 2013).sum()),
            "drops": {**drops, "clock_from_dates": sdrop},
            "frankfurt_minute_would_differ": frankfurt_minute_differs(ecb_cal, sd, src),
            "held": {
                str(y): next(
                    (
                        {"cell": h.cell.key, "sign": h.sign, "train_t": h.t}
                        for h in shifted[s].held[y]
                        if h.cell.clock == ECB
                    ),
                    None,
                )
                for y in ys
            },
        }
    return shifted, shift_info


def run(years: Sequence[int] = TEST_YEARS, n_placebo: int = F.N_PLACEBO) -> dict[str, Any]:
    """Reproduce CLOCKWF-1, run ECBCLK-1 and its placebos; write the outputs."""
    ys = check_years(years)
    cfg = F.make_config(ys, post_pass=False)
    if cfg.data_end != SEAL_END or cfg.post_pass:
        msg = "the frozen config must stop at 2024-12-31"
        raise ValueError(msg)
    ecb_cal = read_ecb(cfg.data_end)
    with with_ecb_raw(ecb_cal):
        inp = F.load_inputs(cfg)
    assert_sealed(F.LOADED)
    cal = inp.cal
    clocks21 = {c: inp.clocks[c] for c in CLOCKS21}
    ecb = inp.clocks[ECB]
    per = F.periods_for(ys)

    # ruling 1: CLOCKWF-1 from the same inputs, ECB clock removed
    common = {"slots": inp.slots, "years": ys, "footprints": inp.footprints}
    wf = F.run_machine(clocks21, inp.bases, cal, lag=F.PRIMARY_LAG, **common)
    wf_stats = book_stats(wf.net, cal, ys)
    if ys == TEST_YEARS:
        got = {p: wf_stats["full"][p]["sharpe"] for p in REPRO}
        if any(abs(got[p] - REPRO[p]) > 5e-5 for p in REPRO):
            msg = f"CLOCKWF-1 not reproduced: {got} != {REPRO}"
            raise ValueError(msg)
    print("CLOCKWF-1 reproduced", file=sys.stderr)

    m22 = run22(clocks21, ecb, inp, ys)
    b22 = book_stats(m22.net, cal, ys)
    cells = ecb_cells(ecb, inp.bases, cal.n, inp.slots)

    pl_sub, pl_full, pl_held, shortfall = frozen_placebo(inp, clocks21, ecb, ys, n_placebo)

    shifted, shift_info = shifted_placebo(inp, clocks21, ecb_cal, ys)

    sub: dict[str, Any] = {}
    for p, pys in per.items():
        real = period_net(m22.net["ecb_only"], cal, pys)
        sh = [period_net(shifted[s].net["ecb_only"], cal, pys) for s in SHIFTS]
        sub[p] = {
            "net_bp": real,
            "sharpe": F.sharpe(m22.net["ecb_only"][np.isin(cal.year, pys)]),
            "years_held": sum(any(h.cell.clock == ECB for h in m22.held[y]) for y in pys),
            "frozen_placebo_pct": pct(pl_sub[p], real) if n_placebo else math.nan,
            "frozen_placebo_p50_bp": float(np.percentile(pl_sub[p], 50)) if n_placebo else math.nan,
            "frozen_placebo_p90_bp": float(np.percentile(pl_sub[p], PASS_PLACEBO_Q))
            if n_placebo
            else math.nan,
            "frozen_placebo_share_holding_ecb": pl_held[p] / n_placebo if n_placebo else math.nan,
            "shifted_net_bp": {f"plus_{s}d": v for s, v in zip(SHIFTS, sh, strict=True)},
            "shifted_p90_bp": float(np.percentile(sh, PASS_PLACEBO_Q)),
            "shifted_pct": pct(sh, real),
            "shifted_full_sharpe": {
                f"plus_{s}d": F.sharpe(shifted[s].net["full"][np.isin(cal.year, pys)])
                for s in SHIFTS
            },
        }
    full_pl = {
        p: {
            "percentile": pct(pl_full[p], b22["full"][p]["sharpe"]),
            "p50": float(np.percentile(pl_full[p], 50)),
            "p95": float(np.percentile(pl_full[p], 95)),
        }
        for p in per
        if n_placebo
    }

    ever = any(h.cell.clock == ECB for y in ys for h in m22.held[y])
    verdict: dict[str, Any] = {}
    if DECISION in per and per[DECISION] == list(range(2019, 2025)):
        dec, s = b22["full"][DECISION], sub[DECISION]
        gates = {
            "g1_sharpe_ge_clockwf1_1.0405": dec["sharpe"] >= PASS_SHARPE,
            "g2a_ecb_subbook_net_positive": s["net_bp"] > 0,
            "g2b_above_frozen_placebo_p90": bool(n_placebo)
            and s["net_bp"] > s["frozen_placebo_p90_bp"],
            "g2c_above_shifted_thursday_p90": s["net_bp"] > s["shifted_p90_bp"],
        }
        word = "no change" if not ever else ("pass" if all(gates.values()) else "fail")
        verdict = {
            "gates": gates,
            "g3_builds_agree": "judged at reconciliation",
            "ecb_cell_ever_held_2013_2024": ever,
            "verdict": word,
            "g1_vs_rounded_1.04": dec["sharpe"] >= 1.04,
        }

    code = code_hash()
    results: dict[str, Any] = {
        "card": "ECBCLK-1",
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code,
        "frozen_machine_sha256": F.code_hash(),
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(ys),
            "data_end": cfg.data_end.isoformat(),
            "training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "placebo_n": n_placebo,
            "placebo_seed": F.SEED,
            "shifted_thursday_days": list(SHIFTS),
            "release_minutes": list(inp.slots.minutes),
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": SEAL_END.isoformat()},
        "clockwf1_reproduction": {"books": wf_stats, "by_year": by_year(wf.net, cal, ys)},
        "ecb_clock": ecb_event_report(cal, ecb, ecb_cal, clocks21, inp.dropped[ECB]),
        "ecbclk1": {
            "cells_defined": len(F.build_cells(clocks21, inp.bases, cal.n, inp.slots)) + len(cells),
            "ecb_cell_validity": cell_validity(cells, cal),
            "books": b22,
            "by_year": by_year(m22.net, cal, ys),
            "ecb_training_by_year": ecb_training(cells, m22, cal, ys),
            "cells_held_per_year": {str(y): len(m22.held[y]) for y in ys},
            "ecb_subbook": sub,
            "frozen_placebo": {
                "n": n_placebo,
                "fake_dates_off_weekday": shortfall,
                "full_book_sharpe": full_pl,
            },
            "shifted_thursday": shift_info,
            "verdict": verdict,
        },
    }
    results = clean(results)
    if ys == TEST_YEARS:
        rows = trial_rows(results, code)
        (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; later years refused), ``--placebo``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default="2013-2024")
    ap.add_argument("--placebo", type=int, default=F.N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(F.parse_years(args.test_years), args.placebo)
    e = res["ecbclk1"]
    show = {
        "book22": {p: e["books"]["full"].get(p) for p in SAMPLES},
        "ecb_subbook": e["ecb_subbook"],
        "ecb_training": e["ecb_training_by_year"],
        "verdict": e["verdict"],
        "latest_date_loaded": max(res["seal"]["latest_date_loaded"].values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
