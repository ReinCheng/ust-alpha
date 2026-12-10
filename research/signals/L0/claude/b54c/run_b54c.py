"""ECBCLK-1 (L0 batch 54, build C): the scheduled ECB decision as clock 22 of the clock machine.

Binding text: ``research/signals/L0/batch_2026-12-10_b54_etfecb.md`` (card ECBCLK-1) and
``research/ideas/round52_2026-12-10/SCOUT_FOREIGN.md`` section 2. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (sha256 ``8a0b623d...``) is imported
unchanged by path after a hash check; only its clock list is extended to 22 while the 22-clock
machine runs, and the ECB release minutes are added to the slots. Added rulings: ``RULINGS_B54C``.
Run from the repo root::

    uv run --locked python research/signals/L0/claude/b54c/run_b54c.py

Test years 2013-2024 only; data are loaded through 2024-12-31 and any later test year is refused
before anything is read (no post-pass read). Writes ``results.json`` and ``trials.jsonl``:
aggregates only (no price level, no trade ledger, no cost parameter).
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
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]


def load_frozen(path: Path = FROZEN_PATH, sha256: str = FROZEN_SHA256) -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash.

    Raises:
        ValueError: the file on disk is not the frozen one.
        ImportError: the module cannot be loaded.
    """
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha256:
        msg = f"{path.name}: sha256 {got[:8]}... is not the frozen {sha256[:8]}..."
        raise ValueError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b54c", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = load_frozen()

RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
ECB: Final = "ecb"
CLOCKS22: Final = (*F.CLOCKS, ECB)
ECB_WINDOWS: Final = ("W2", "W3")
NY: Final = ZoneInfo("America/New_York")
ECB_CSV: Final = Path("configs") / "calendars" / "ecb_decisions.csv"
SHIFTS_DAYS: Final = (7, 14)
DEV, VAL = "2013-2018", "2019-2024"
SAMPLES: Final = {DEV: "development", VAL: "validation"}
EXPECTED: Final = {DEV: (0.5792, 1.5949), VAL: (1.0405, 2.7499)}  # (Sharpe, NW t lag 10)
PLACEBO_PCT: Final = 90.0
TRIAL_ID: Final = "ECBCLK-1/H1/b54c"
FULL: Final = {"full": frozenset[str]()}

RULINGS_B54C: Final = (
    "E1 Frozen machine imported at its hash (8a0b623d); only the clock list is extended to 22 "
    "(ecb last) while the 22-clock machine runs; selection, equal-risk sizing (r_Y over all held "
    "cells, ECB included), OPS-1 footprint, netted ledger, costs and statistics are the frozen "
    "functions.",
    "E2 Inputs come from the frozen loaders; the slot list is the frozen release minutes plus the "
    "ECB New York minutes (each slot's prices are computed independently). The 21-clock frozen "
    "run on these inputs must reproduce 0.5792 / 1.0405 (NW t 1.5949 / 2.7499) exactly or the "
    "build stops.",
    "E3 ECB clock: rows of ecb_decisions.csv with scheduled = 1 dated on or before 2024-12-31; "
    "minute = release_time_utc converted with zoneinfo America/New_York (07:45 or 08:15 ET; one "
    "hour later in US-EU DST-gap weeks); each row is cross-checked against release_time_local in "
    "Europe/Berlin (a mismatch stops the build). Event session = the decision date when it is a "
    "master session (ZN 15:00 mark), else dropped and counted; one event per session.",
    "E4 Windows W2 and W3 only, the frozen timed spans: W2 = mark D-1 to the last close of bars "
    "starting T-60..T-2 (a price strictly before the release minute T); W3 = the first close of "
    "bars starting T..T+29 to mark D. 12 instruments x 2 = 24 new cells (996 in all). The press "
    "conference and 08:30 US releases inside W3 (or inside W2 for 08:45/09:15 gap-week events) "
    "are not filtered; the counts are reported.",
    "E5 Book statistics = frozen period_stats of the 22-clock full book; gate 1: 2019-2024 Sharpe "
    ">= the reproduced CLOCKWF-1 Sharpe (1.0405).",
    "E6 ECB sub-book = the held ECB cells' legs at their 22-clock weights through the frozen "
    "ledger alone; statistic = summed 2019-2024 daily net (bp per USD 3k DV01 unit). Gate 2: > 0, "
    "> the 90th percentile of the frozen placebo and > the shifted-Thursday p90.",
    "E7 Frozen placebo: frozen placebo_clocks on all 22 real clocks (200 seeds 20261209 + k), the "
    "22-clock machine; statistic = the fake-ECB sub-book net. Reported only: an ECB-only fake (21 "
    "real clocks + fake ECB) and the full book's Sharpe percentile.",
    "E8 Shifted-Thursday placebo: every real ECB event date + 7 and + 14 calendar days (same "
    "weekday), at the real event's New York minute; a shifted date is dropped when it is not a "
    "master session or when its Monday-Sunday week holds any ECB decision (scheduled or "
    "unscheduled, rows <= 2024-12-31). p90 of the two = low + 0.9 (high - low) (numpy linear).",
    "E9 Verdict: 'no change' when no ECB cell is eligible in any test year 2013-2024; otherwise "
    "pass in this build = gates 1-2 (the both-builds rule is judged at intake). No 2025-2026 read.",
    "E10 Seal: frozen make_config without the post-pass flag; every input is cut at 2024-12-31 "
    "and guarded (the ECB file through the frozen _csv guard); no return is computed on or after "
    "2025-01-01.",
)


# ------------------------------------------------------------------ configuration and seal


def make_config(test_years: Sequence[int] | None = None) -> Any:
    """Frozen run configuration without the post-pass read (any year after 2024 is refused)."""
    return F.make_config(test_years, post_pass=False)


@contextmanager
def clock_list(names: tuple[str, ...]) -> Iterator[None]:
    """Temporarily set the frozen module's clock list (used by its ``select_year``)."""
    old = F.CLOCKS
    F.CLOCKS = names
    try:
        yield
    finally:
        F.CLOCKS = old


# ------------------------------------------------------------------ the ECB clock


def ny_minute(release_utc: str) -> int:
    """New York minute of day of an ISO 8601 UTC timestamp (tz rules from zoneinfo)."""
    t = datetime.fromisoformat(release_utc).astimezone(NY)
    return t.hour * 60 + t.minute


def berlin_to_utc(day: date, hhmm: str) -> datetime:
    """UTC instant of a Europe/Berlin wall-clock time on ``day``."""
    h, m = (int(x) for x in hhmm.split(":"))
    local = datetime(day.year, day.month, day.day, h, m, tzinfo=ZoneInfo("Europe/Berlin"))
    return local.astimezone(ZoneInfo("UTC"))


@dataclass(frozen=True, slots=True, kw_only=True)
class EcbCalendar:
    """Scheduled ECB decisions (date, New York minute) and every decision date (any kind)."""

    days: tuple[date, ...]
    minutes: tuple[int, ...]
    all_dates: frozenset[date]


def ecb_calendar(root: Path, end: date) -> EcbCalendar:
    """Ruling E3: scheduled decisions through ``end`` timed in New York; cross-checked.

    Raises:
        ValueError: a release time disagrees with its Berlin wall-clock time, or a date repeats.
    """
    df = F._csv(root / ECB_CSV, "date", end)
    sched = df.loc[df["scheduled"].eq("1")].sort_values("date")
    for d, local, utc in zip(
        sched["date"], sched["release_time_local"], sched["release_time_utc"], strict=True
    ):
        if berlin_to_utc(d, local) != datetime.fromisoformat(utc):
            msg = f"ECB {d}: {local} Europe/Berlin is not {utc}"
            raise ValueError(msg)
    days = tuple(sched["date"])
    if len(set(days)) != len(days):
        msg = "ECB calendar: a date repeats"
        raise ValueError(msg)
    return EcbCalendar(
        days=days,
        minutes=tuple(ny_minute(u) for u in sched["release_time_utc"]),
        all_dates=frozenset(df["date"]),
    )


def week_key(d: date) -> tuple[int, int]:
    """ISO (year, week): Monday-Sunday weeks."""
    iso = d.isocalendar()
    return iso.year, iso.week


def shifted_events(
    cal: Any, ecb: EcbCalendar, shift_days: int
) -> tuple[list[date], list[int], int]:
    """Ruling E8: ECB dates + ``shift_days``, same minute, off ECB weeks; and the dropped count."""
    busy = {week_key(d) for d in ecb.all_dates}
    days: list[date] = []
    mins: list[int] = []
    dropped = 0
    for d, m in zip(ecb.days, ecb.minutes, strict=True):
        s = d + timedelta(days=shift_days)
        if s not in cal.pos or week_key(s) in busy:
            dropped += int(cal.days[0] <= s <= cal.days[-1])
            continue
        days.append(s)
        mins.append(m)
    return days, mins, dropped


def ecb_clock(cal: Any, days: Sequence[date], minutes: Sequence[int], slots: Any) -> Any:
    """The timed ECB clock on the master calendar (frozen ``clock_from_dates``)."""
    clock, _ = F.clock_from_dates(ECB, cal, days, minutes, slots)
    return clock


def build_cells22(
    clocks: Mapping[str, Any], bases: Mapping[str, Any], cal: Any, slots: Any
) -> list[Any]:
    """Frozen cells of every clock; the ECB clock keeps W2 and W3 only (ruling E4)."""
    return [
        c
        for c in F.build_cells(clocks, bases, cal.n, slots)
        if c.clock != ECB or c.window in ECB_WINDOWS
    ]


# ------------------------------------------------------------------ inputs


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs22:
    """The frozen inputs on the extended slots, the 21 clocks, the ECB calendar and clock."""

    cal: Any
    slots: Any
    frozen_minutes: tuple[int, ...]
    bases: dict[str, Any]
    clocks: dict[str, Any]
    dropped: dict[str, int]
    footprints: list[tuple[int, int]]
    n_ops: int
    ecb: EcbCalendar
    ecb_clock: Any
    ecb_dropped: int


def load_inputs22(cfg: Any) -> Inputs22:
    """Frozen ``load_inputs`` with the ECB minutes added to the slots (ruling E2)."""
    tm = F.load_treasury_marks(cfg)
    cal = F.make_calendar(sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"])))
    raw = F.raw_calendars(F.REPO_ROOT, cfg.data_end)
    frozen_slots = F.slots_of(raw)
    ecb = ecb_calendar(F.REPO_ROOT, cfg.data_end)
    slots = F.Slots(tuple(sorted({*frozen_slots.minutes, *ecb.minutes})))
    desk = F.desk_cost.load()
    version = F.marks.store.latest_version("rates_1m", F.DATA_DIR)
    bases: dict[str, Any] = {}
    for root in F.TREASURY:
        panel = F.DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        intr = F.slot_prices(panel, "ts", slots, cfg.data_end)
        side = desk[root].order_cost_bp(F.K_DV01)
        bases[root] = F.treasury_base(root, tm, intr, cal, cost_side=side, slots=slots)
    bases["PACK"] = F.load_pack(cal, cfg, slots)
    footprints, n_ops = F.load_footprints(cal, cfg)
    clocks, dropped = F.build_clocks(cal, raw, slots)
    eclock, edrop = F.clock_from_dates(ECB, cal, ecb.days, ecb.minutes, slots)
    if max(F.LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return Inputs22(
        cal=cal,
        slots=slots,
        frozen_minutes=tuple(frozen_slots.minutes),
        bases=bases,
        clocks=clocks,
        dropped=dropped,
        footprints=footprints,
        n_ops=n_ops,
        ecb=ecb,
        ecb_clock=eclock,
        ecb_dropped=edrop,
    )


# ------------------------------------------------------------------ the 22-clock machine


@dataclass(frozen=True, slots=True, kw_only=True)
class Run22:
    """One 22-clock run: held cells per year, daily nets per book and the ECB sub-book."""

    held: dict[int, list[Any]]
    net: dict[str, FloatArray]
    ecb_net: FloatArray


def ledger_net(bases: Mapping[str, Any], held: Sequence[Any], n: int, slots: Any) -> FloatArray:
    """Daily net of the given held cells through the frozen netted ledger."""
    gross, cost = F.ledger([bases[b] for b in F.BASES], F.book_legs(held), n, slots)
    out: FloatArray = gross - cost
    return out


def run22(
    clocks: Mapping[str, Any],
    bases: Mapping[str, Any],
    cal: Any,
    *,
    slots: Any,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
    books: Mapping[str, frozenset[str]] = F.BOOKS,
) -> Run22:
    """The frozen walk-forward on 22 clocks (E1, E4); books as the frozen ``run_machine``."""
    if set(clocks) != set(CLOCKS22):
        msg = f"22-clock run needs {CLOCKS22}; got {sorted(clocks)}"
        raise ValueError(msg)
    cells = build_cells22(clocks, bases, cal, slots)
    with clock_list(CLOCKS22):
        held = {y: F.select_year(cells, cal, y, F.PRIMARY_LAG, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    base_list = [bases[b] for b in F.BASES]
    net: dict[str, FloatArray] = {}
    for book, drop in books.items():
        gross, cost = F.ledger(base_list, F.book_legs(every, drop), cal.n, slots)
        net[book] = gross - cost
    ecb_net = ledger_net(bases, [h for h in every if h.cell.clock == ECB], cal.n, slots)
    return Run22(held=held, net=net, ecb_net=ecb_net)


def period_sum(x: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Summed daily net over the sessions of ``years``."""
    return float(x[np.isin(cal.year, list(years))].sum())


def p90(values: Sequence[float]) -> float:
    """90th percentile, numpy linear interpolation."""
    return float(np.percentile(np.asarray(values, dtype=float), PLACEBO_PCT))


def pct_rank(values: Sequence[float], x: float) -> float:
    """Share of values below ``x`` (ties half), in percent (the frozen convention)."""
    v = np.asarray(values, dtype=float)
    return round(float(100.0 * ((v < x).mean() + 0.5 * (v == x).mean())), 2)


def ecb_training(cells: Sequence[Any], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per test year: ECB cells trainable / eligible (frozen rule) and the best training t."""
    out: dict[str, Any] = {}
    for y in years:
        trainable = 0
        eligible: list[dict[str, Any]] = []
        best: dict[str, Any] | None = None
        for c in cells:
            if c.clock != ECB:
                continue
            exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
            train = c.valid & (exit_year < y)
            k = int(train.sum())
            if k < F.MIN_TRAIN:
                continue
            trainable += 1
            sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
            if not math.isfinite(t):
                continue
            row = {"cell": c.key, "sign": sign, "train_t": round(t, 3), "train_n": k}
            if t >= F.T_MIN and agree and sd > 0:
                eligible.append(row)
            if best is None or t > best["train_t"]:
                best = {**row, "halves": agree}
        out[str(y)] = {
            "cells_trainable": trainable,
            "cells_eligible": len(eligible),
            "eligible": sorted(eligible, key=lambda r: -r["train_t"]),
            "best": best,
        }
    return out


def ecb_cell_profile(cells: Sequence[Any], cal: Any) -> dict[str, Any]:
    """Descriptive per-event gross of every ECB cell by period (not used by any gate)."""
    periods = {"2010-2012": (2010, 2012), DEV: (2013, 2018), VAL: (2019, 2024)}
    out: dict[str, Any] = {}
    for c in cells:
        if c.clock != ECB:
            continue
        yr = cal.year[np.clip(c.sp.d, 0, cal.n - 1)]
        row: dict[str, Any] = {}
        for p, (a, b) in periods.items():
            m = c.valid & (yr >= a) & (yr <= b)
            g = c.gross[m]
            row[p] = {
                "n": int(m.sum()),
                "mean_gross_bp": round(float(g.mean()), 4) if len(g) else None,
                "sd_gross_bp": round(float(g.std(ddof=1)), 4) if len(g) > 1 else None,
                "nw_t_gross": round(F.nw_t(g, "auto"), 3) if len(g) > 2 and g.std() > 0 else None,
            }
        out[c.key] = row
    return out


def gap_week(d: date) -> bool:
    """True in US-EU DST-gap weeks: Frankfurt is 5 hours ahead of New York instead of 6."""
    noon = datetime(d.year, d.month, d.day, 12, tzinfo=ZoneInfo("UTC"))
    berlin = noon.astimezone(ZoneInfo("Europe/Berlin")).utcoffset()
    ny = noon.astimezone(NY).utcoffset()
    if berlin is None or ny is None:
        msg = f"no UTC offset on {d}"
        raise ValueError(msg)
    return berlin - ny != timedelta(hours=6)


def ecb_clock_summary(inp: Inputs22, years: Sequence[int]) -> dict[str, Any]:
    """Counts of the real ECB clock (events, minutes, gap weeks, overlap with the 21 clocks)."""
    cal, ec = inp.cal, inp.ecb_clock
    used = np.zeros(cal.n, dtype=bool)
    for c in inp.clocks.values():
        used[c.d] = True
    ecb_min = inp.slots.array[ec.slot]
    return {
        "scheduled_rows_to_seal": len(inp.ecb.days),
        "events": len(ec.d),
        "dropped_no_mark": inp.ecb_dropped,
        "events_2013_2024": int(np.isin(cal.year[ec.d], list(range(2013, 2025))).sum()),
        "events_before_2013": int((cal.year[ec.d] < 2013).sum()),
        "per_year": {str(y): int((cal.year[ec.d] == y).sum()) for y in years},
        "ny_minute": {
            f"{m // 60:02d}:{m % 60:02d}": v for m, v in sorted(Counter(ecb_min.tolist()).items())
        },
        "gap_week_events": [cal.days[i].isoformat() for i in ec.d if gap_week(cal.days[i])],
        "on_a_clockwf1_clock_day": int(used[ec.d].sum()),
        "weekday": {str(k): v for k, v in sorted(Counter(cal.weekday[ec.d].tolist()).items())},
        "w3_contains_0830": int((ecb_min < 510).sum()),
        "w2_contains_0830": int((ecb_min > 510).sum()),
    }


# ------------------------------------------------------------------ outputs


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _finite(x: Any) -> Any:
    """Recursively replace non-finite floats by None (JSON-safe)."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_finite(v) for v in x]
    return x


def _row(sample: str, metric: str, value: float, unit: str, *, n: int, code: str) -> dict[str, Any]:
    v = float(value)
    if not math.isfinite(v):
        msg = f"{TRIAL_ID} {sample} {metric}: non-finite value"
        raise ValueError(msg)
    return {
        "candidate_id": TRIAL_ID,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(v, 5),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": "L0 batch 54 build C (Claude), ECBCLK-1; rulings in L0/claude/b54c/results.json",
    }


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (development = 2013-2018, validation = 2019-2024); finite values only."""
    code = results["code_sha256"]
    e = results["ecbclk1"]
    rows: list[dict[str, Any]] = []
    for period, sample in SAMPLES.items():
        s = e["book22"]["full"][period]
        n = s["sessions"]
        sub = e["ecb_subbook"][period]
        ys = F.PERIODS[period]
        held_years = sum(
            bool(v) for y, v in e["ecb_cells_held"].items() if ys[0] <= int(y) <= ys[1]
        )
        metrics: list[tuple[str, float, str]] = [
            ("sharpe", s["sharpe"], "ratio"),
            ("nw_t_lag10", s["nw_t_lag10"], "t"),
            ("mean_bp_per_session", s["mean_daily_net_bp"], "bp"),
            ("years_positive", float(s["years_positive"]), "years"),
            ("clockwf1_sharpe", results["baseline_clockwf1"]["periods"][period]["sharpe"], "ratio"),
            ("ecb_subbook_net_bp", sub["net_bp"], "bp"),
            ("ecb_cells_held_years", float(held_years), "years"),
            ("ecb_subbook_pct_frozen_placebo", sub["pct_frozen_placebo"], "pct"),
            ("ecb_subbook_minus_shifted_p90_bp", sub["net_bp"] - sub["shifted_p90_bp"], "bp"),
        ]
        if period == VAL:
            metrics.append(("l0_pass", float(e["verdict"]["pass_this_build"]), "bool"))
        rows += [_row(sample, m, v, u, n=n, code=code) for m, v, u in metrics]
    return rows


# ------------------------------------------------------------------ run


def _held_rows(held: Mapping[int, Sequence[Any]], years: Sequence[int]) -> dict[str, Any]:
    return {
        str(y): [
            {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_n": h.n_train,
                "relative_weight": round(h.weight, 4),
                "test_events": int(h.test.sum()),
            }
            for h in held[y]
            if h.cell.clock == ECB
        ]
        for y in years
    }


def reproduce_clockwf1(inp: Inputs22, years: Sequence[int]) -> dict[str, Any]:
    """Ruling E2: the frozen 21-clock run on the extended slots must give the frozen figures.

    Raises:
        RuntimeError: the Sharpe or NW t of a reported period differs from CLOCKWF-1.
    """
    per = F.periods_for(years)
    base = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        lag=F.PRIMARY_LAG,
        slots=inp.slots,
        years=years,
        footprints=inp.footprints,
    )
    stats = {p: F.period_stats(base.net["full"], inp.cal, ys) for p, ys in per.items()}
    for p, want in EXPECTED.items():
        got = (stats[p]["sharpe"], stats[p]["nw_t_lag10"]) if p in stats else want
        if got != want:
            msg = f"CLOCKWF-1 not reproduced: {p} {got} != {want}"
            raise RuntimeError(msg)
    return stats


def shifted_placebo(
    inp: Inputs22, years: Sequence[int]
) -> tuple[dict[str, dict[str, float]], dict[str, Any]]:
    """Ruling E8: ECB sub-book net per period with the ECB dates moved 7 and 14 days later."""
    cal, per = inp.cal, F.periods_for(years)
    nets: dict[str, dict[str, float]] = {}
    info: dict[str, Any] = {}
    for k in SHIFTS_DAYS:
        days, mins, dropped = shifted_events(cal, inp.ecb, k)
        clock = ecb_clock(cal, days, mins, inp.slots)
        r = run22(
            {**inp.clocks, ECB: clock},
            inp.bases,
            cal,
            books=FULL,
            slots=inp.slots,
            years=years,
            footprints=inp.footprints,
        )
        nets[f"plus_{k}d"] = {p: period_sum(r.ecb_net, cal, ys) for p, ys in per.items()}
        info[f"plus_{k}d"] = {
            "events": len(clock.d),
            "dropped_in_data": dropped,
            "on_a_real_ecb_session": int(np.isin(clock.d, inp.ecb_clock.d).sum()),
            "weekday": {
                str(w): v for w, v in sorted(Counter(cal.weekday[clock.d].tolist()).items())
            },
            "ecb_cells_held": {
                y: [c["cell"] for c in v] for y, v in _held_rows(r.held, years).items()
            },
            "net_bp_by_year": {
                str(y): round(float(r.ecb_net[cal.year == y].sum()), 2) for y in years
            },
        }
    return nets, info


def run(cfg: Any, n_placebo: int = F.N_PLACEBO) -> dict[str, Any]:
    """Reproduction, the 22-clock book, both placebos and the gates; write the outputs."""
    inp = load_inputs22(cfg)
    cal, years, slots = inp.cal, cfg.test_years, inp.slots
    per = F.periods_for(years)
    common = {"slots": slots, "years": years, "footprints": inp.footprints}

    base_stats = reproduce_clockwf1(inp, years)

    # The 22-clock machine.
    real22 = {**inp.clocks, ECB: inp.ecb_clock}
    main22 = run22(real22, inp.bases, cal, **common)
    book22 = {
        b: {p: F.period_stats(main22.net[b], cal, ys) for p, ys in per.items()} for b in main22.net
    }
    ecb_sub = {p: period_sum(main22.ecb_net, cal, ys) for p, ys in per.items()}

    # E8: shifted-Thursday placebo.
    shifted, shifted_info = shifted_placebo(inp, years)

    # E7: frozen placebo (all 22 fake) and the reported ECB-only fake.
    pl_sub: dict[str, list[float]] = {p: [] for p in per}
    pl_only: dict[str, list[float]] = {p: [] for p in per}
    pl_full: dict[str, list[float]] = {p: [] for p in per}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = F.placebo_clocks(real22, cal, np.random.default_rng(F.SEED + k))
        shortfall += sf
        r = run22(fake, inp.bases, cal, books=FULL, **common)
        r_only = run22({**inp.clocks, ECB: fake[ECB]}, inp.bases, cal, books={}, **common)
        for p, ys in per.items():
            pl_sub[p].append(period_sum(r.ecb_net, cal, ys))
            pl_only[p].append(period_sum(r_only.ecb_net, cal, ys))
            pl_full[p].append(F.sharpe(r.net["full"][np.isin(cal.year, ys)]))
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)

    sub_out: dict[str, Any] = {}
    for p, ys in per.items():
        m = np.isin(cal.year, ys)
        sh = [shifted[f"plus_{k}d"][p] for k in SHIFTS_DAYS]
        sub_out[p] = {
            "net_bp": round(ecb_sub[p], 4),
            "sharpe": round(F.sharpe(main22.ecb_net[m]), 4),
            "active_sessions": int((np.abs(main22.ecb_net[m]) > 1e-12).sum()),
            "pct_frozen_placebo": pct_rank(pl_sub[p], ecb_sub[p]) if n_placebo else math.nan,
            "frozen_placebo_p90_bp": round(p90(pl_sub[p]), 4) if n_placebo else math.nan,
            "frozen_placebo_share_zero": round(float(np.mean(np.array(pl_sub[p]) == 0.0)), 4)
            if n_placebo
            else math.nan,
            "pct_ecb_only_placebo": pct_rank(pl_only[p], ecb_sub[p]) if n_placebo else math.nan,
            "ecb_only_placebo_p90_bp": round(p90(pl_only[p]), 4) if n_placebo else math.nan,
            "shifted_bp": {f"plus_{k}d": round(v, 4) for k, v in zip(SHIFTS_DAYS, sh, strict=True)},
            "shifted_p90_bp": round(p90(sh), 4),
            "pct_shifted": pct_rank(sh, ecb_sub[p]),
        }
    full_pl = {
        p: {
            "percentile": pct_rank(pl_full[p], book22["full"][p]["sharpe"]),
            "p95": round(float(np.percentile(pl_full[p], 95)), 4),
        }
        for p in per
        if n_placebo
    }

    cells22 = build_cells22(real22, inp.bases, cal, slots)
    training = ecb_training(cells22, cal, years)
    held_ecb = _held_rows(main22.held, years)
    ever_eligible = any(v["cells_eligible"] for v in training.values())
    verdict: dict[str, Any] = {}
    if VAL in per:
        sv = sub_out[VAL]
        gates = {
            "g1_sharpe_ge_clockwf1": book22["full"][VAL]["sharpe"] >= base_stats[VAL]["sharpe"],
            "g2_ecb_net_positive": sv["net_bp"] > 0,
            "g2_above_frozen_placebo_p90": bool(n_placebo)
            and ecb_sub[VAL] > sv["frozen_placebo_p90_bp"],
            "g2_above_shifted_p90": ecb_sub[VAL] > sv["shifted_p90_bp"],
        }
        verdict = {
            "gates": gates,
            "ecb_cell_ever_eligible": ever_eligible,
            "pass_this_build": ever_eligible and all(gates.values()),
            "label": "no change"
            if not ever_eligible
            else ("pass (this build)" if all(gates.values()) else "fail"),
            "both_builds_agree": "judged at intake against build D",
        }

    results: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-10_b54_etfecb.md",
        "build": "C",
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine": {"file": "b42_recon/clockwf1_frozen.py", "sha256": FROZEN_SHA256},
        "rulings_frozen": list(F.RULINGS),
        "rulings_b54c": list(RULINGS_B54C),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "n_placebo": n_placebo,
            "shift_days": list(SHIFTS_DAYS),
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": cfg.data_end.isoformat()},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "frozen_release_minutes": list(inp.frozen_minutes),
            "release_minutes_22": list(inp.slots.minutes),
            "cells_defined_21": len(F.build_cells(inp.clocks, inp.bases, cal.n, slots)),
            "cells_defined_22": len(cells22),
        },
        "baseline_clockwf1": {
            "expected": {p: {"sharpe": s, "nw_t_lag10": t} for p, (s, t) in EXPECTED.items()},
            "periods": base_stats,
        },
        "ecb_clock": ecb_clock_summary(inp, years),
        "ecbclk1": {
            "book22": book22,
            "years": {
                str(y): {
                    "net_bp_full": round(float(main22.net["full"][cal.year == y].sum()), 2),
                    "sharpe_full": round(F.sharpe(main22.net["full"][cal.year == y]), 3),
                    "net_bp_ecb_subbook": round(float(main22.ecb_net[cal.year == y].sum()), 2),
                    "n_cells": len(main22.held[y]),
                }
                for y in years
            },
            "ecb_training_by_year": training,
            "ecb_cells_held": held_ecb,
            "ecb_subbook": sub_out,
            "shifted_placebo": shifted_info,
            "full_book_frozen_placebo": full_pl,
            "placebo_fake_dates_off_weekday": shortfall,
            "ecb_cell_profile": ecb_cell_profile(cells22, cal),
            "verdict": verdict,
        },
    }
    results = _finite(results)
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    rows = trial_rows(results)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--test-years`` (default 2013-2024; later years refused), ``--placebo``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--test-years", default=None, help="e.g. 2013-2024 (default)")
    ap.add_argument("--placebo", type=int, default=F.N_PLACEBO)
    args = ap.parse_args(argv)
    years = F.parse_years(args.test_years) if args.test_years else None
    cfg = make_config(years)
    res = run(cfg, args.placebo)
    e = res["ecbclk1"]
    show = {
        "clockwf1": {p: res["baseline_clockwf1"]["periods"][p]["sharpe"] for p in (DEV, VAL)},
        "book22": {
            p: {
                k: e["book22"]["full"][p][k]
                for k in ("sharpe", "nw_t_lag10", "years_positive", "mean_daily_net_bp")
            }
            for p in (DEV, VAL)
        },
        "ecb_clock": res["ecb_clock"],
        "ecb_training": {
            y: (v["cells_trainable"], v["cells_eligible"], v["best"])
            for y, v in e["ecb_training_by_year"].items()
        },
        "ecb_cells_held": e["ecb_cells_held"],
        "ecb_subbook": e["ecb_subbook"],
        "verdict": e["verdict"],
        "latest_date_loaded": max(F.LOADED.values()),
    }
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
