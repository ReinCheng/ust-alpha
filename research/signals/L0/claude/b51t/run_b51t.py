"""L0 batch 51, screen T: OPXCLK-1 (options-expiry clock) and the CASHDAY-1 report row.

Binding text: card OPXCLK-1 of ``research/signals/L0/batch_2026-12-10_b51_ruleflows.md`` and cards
A and C of ``research/ideas/round51_2026-12-10/SCOUT_CLOCKS.md``; rulings T0-T11 and C1-C3 in
``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (sha256 checked);
only its clock list is extended (22 clocks). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b51t/run_b51t.py

Test years 2013-2024; every input is cut at 2024-12-31 (the frozen readers' seal). Writes
``results.json`` and ``trials.jsonl`` here. Aggregates only: no price level, no ledger, no cost
parameter.
"""

import argparse
import bisect
import calendar
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import statsmodels.api as sm

type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA_PREFIX: Final = "8a0b623d"
CANDIDATE_OPX: Final = "OPXCLK-1/H1/b51t"
CANDIDATE_CASH: Final = "CASHDAY-1/R1/b51t"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
REPRO: Final[dict[str, float]] = {"2013-2018": 0.5792, "2019-2024": 1.0405}
SAMPLES: Final = {"2013-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
OPX: Final = "opx"
OPX_WINDOWS: Final = ("W1", "W2")
ME_GAP: Final = 3  # an OPX window may not end after the mark of month-end minus 3 sessions
MIN_AFTER: Final = 2  # sessions after the expiry Friday up to the last session of the month
FRIDAY: Final = 4
SHIFTS: Final = (7, 14)  # shifted-Friday placebo: calendar days earlier
PASS_SHARPE: Final = REPRO[DECISION]  # CLOCKWF-1's 2019-2024 Sharpe ("1.04")
PASS_PLACEBO_Q: Final = 90.0
PASS_EX_ME: Final = 0.80
SCOUT_POSITIONS: Final = {2: 27, 3: 24, 4: 37, 5: 65, 6: 22}  # SCOUT_CLOCKS card A, 2010-06..2024
PATH_SEGMENTS: Final = (-3, -2, -1, 0, 1)  # mark ME+o to mark ME+o+1


def load_frozen(path: Path = FROZEN_PATH) -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its sha256.

    Raises:
        ValueError: the file's hash does not start with the registered prefix.
        ImportError: the file cannot be loaded.
    """
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if not digest.startswith(FROZEN_SHA_PREFIX):
        msg = f"frozen machine hash {digest[:8]} != registered {FROZEN_SHA_PREFIX}"
        raise ValueError(msg)
    name = "clockwf1_frozen_b51t"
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


F: Final = load_frozen()
CLOCKS21: Final[tuple[str, ...]] = tuple(F.CLOCKS)
CLOCKS22: Final[tuple[str, ...]] = (*CLOCKS21, OPX)


# ------------------------------------------------------------------ the OPX clock (pure)


def expiry_friday(year: int, month: int, sessions: Sequence[date]) -> date:
    """The expiry Friday of a month (ruling T2): the latest Friday with >= 2 sessions after it.

    ``sessions`` are the master sessions, ascending. The sessions counted are those after the
    Friday and on or before the month's last session.

    Raises:
        ValueError: the month has no session, or no Friday of the month qualifies.
    """
    first = date(year, month, 1)
    last_day = date(year, month, calendar.monthrange(year, month)[1])
    lo, hi = bisect.bisect_left(sessions, first), bisect.bisect_right(sessions, last_day)
    if hi <= lo:
        msg = f"no session in {year}-{month:02d}"
        raise ValueError(msg)
    fri = last_day - timedelta(days=(last_day.weekday() - FRIDAY) % 7)
    while fri.month == month:
        after = hi - bisect.bisect_right(sessions, fri)  # sessions in (fri, lbd]
        if after >= MIN_AFTER:
            return fri
        fri -= timedelta(days=7)
    msg = f"no qualifying Friday in {year}-{month:02d}"
    raise ValueError(msg)


def session_on_or_before(day: date, sessions: Sequence[date]) -> date | None:
    """``day`` if it is a session, else the latest session before it (None if there is none)."""
    k = bisect.bisect_right(sessions, day)
    return sessions[k - 1] if k else None


def opx_dates(sessions: Sequence[date], shift_days: int = 0) -> list[date]:
    """Expiry sessions of every month of the calendar (T2); ``shift_days`` earlier for T8.

    The first month is skipped when the calendar starts after its first Friday-rule candidate
    could be counted (no session on or before the date).
    """
    if not sessions:
        return []
    out: list[date] = []
    y, m = sessions[0].year, sessions[0].month
    end = (sessions[-1].year, sessions[-1].month)
    while (y, m) <= end:
        fri = expiry_friday(y, m, sessions)
        d = session_on_or_before(fri - timedelta(days=shift_days), sessions)
        if d is not None and (not out or d > out[-1]):
            out.append(d)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def month_end_index(cal: Any) -> IntArray:
    """For each session, the index of the last session of its calendar month."""
    me = F.month_end_sessions(cal)
    code_to_me = {int(cal.month[i]): int(i) for i in me}
    return np.array([code_to_me[int(c)] for c in cal.month], dtype=np.int64)


def clock_of(name: str, cal: Any, days: Sequence[date]) -> Any:
    """Untimed frozen ``Clock`` of session dates (every date must be a master session)."""
    idx = np.array(sorted({cal.pos[d] for d in days}), dtype=np.int64)
    return F.Clock(name=name, d=idx, slot=np.full(len(idx), -1, dtype=np.int64))


def opx_valid(sp: Any, me_idx: IntArray) -> BoolArray:
    """T3: a window counts only if its exit session is at or before ME - 3 of the event's month."""
    n = len(me_idx)
    d = np.clip(sp.d, 0, n - 1)
    return np.asarray(sp.b <= me_idx[d] - ME_GAP, dtype=bool)


def opx_cells(clock: Any, bases: Mapping[str, Any], cal: Any, slots: Any) -> list[Any]:
    """The 24 OPX cells: frozen cells of W1 and W2 only, with the month-end drop (T3)."""
    me_idx = month_end_index(cal)
    return [
        replace(c, valid=c.valid & opx_valid(c.sp, me_idx))
        for c in F.build_cells({clock.name: clock}, bases, cal.n, slots)
        if c.window in OPX_WINDOWS
    ]


@contextmanager
def clock_list(names: tuple[str, ...]) -> Iterator[None]:
    """Extend the frozen module's clock list for the duration of a run (T4), then restore it."""
    old = F.CLOCKS
    F.CLOCKS = names
    try:
        yield
    finally:
        F.CLOCKS = old


# ------------------------------------------------------------------ the 22-clock machine

BOOKS22: Final[dict[str, frozenset[str]]] = {
    **F.BOOKS,
    "opx_only": frozenset(CLOCKS21),
}
PLACEBO_BOOKS: Final[dict[str, frozenset[str]]] = {
    "full": frozenset(),
    "opx_only": frozenset(CLOCKS21),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine22:
    """One run of the 22-clock machine: cells held per year and daily net per book."""

    held: dict[int, list[Any]]
    net: dict[str, FloatArray]


def run22(
    clocks21: Mapping[str, Any],
    opx: Any,
    inp: Any,
    years: Sequence[int],
    books: Mapping[str, frozenset[str]] = BOOKS22,
) -> Machine22:
    """Frozen machine on 21 clocks + the OPX clock (T3-T4)."""
    cal, slots = inp.cal, inp.slots
    cells = F.build_cells(clocks21, inp.bases, cal.n, slots) + opx_cells(opx, inp.bases, cal, slots)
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


# ------------------------------------------------------------------ CASHDAY-1 (C1-C2)


def hac_diff(y: FloatArray, split: BoolArray, lag: int | None = None) -> dict[str, float]:
    """Mean of each group, the difference (split - normal) and its Newey-West t (C1).

    OLS of ``y`` on a constant and the split dummy, observations in time order, Bartlett HAC
    with ``lag`` (default the automatic floor(4 (n/100)^(2/9))), no small-sample correction.
    Values are NaN when a group is empty.
    """
    n = len(y)
    ns, nn = int(split.sum()), int((~split).sum())
    out = {
        "n_split": float(ns),
        "n_normal": float(nn),
        "mean_split": float(y[split].mean()) if ns else math.nan,
        "mean_normal": float(y[~split].mean()) if nn else math.nan,
        "diff": math.nan,
        "nw_t": math.nan,
    }
    if ns < 2 or nn < 2:
        return out
    k = math.floor(4 * (n / 100) ** (2 / 9)) if lag is None else lag
    x = sm.add_constant(split.astype(float), has_constant="add")
    fit = sm.OLS(y, x).fit(cov_type="HAC", cov_kwds={"maxlags": k, "use_correction": False})
    out["diff"] = float(fit.params[1])
    out["nw_t"] = float(fit.tvalues[1])
    return out


def split_month_flags(cal: Any, d: IntArray) -> BoolArray:
    """True where the month of session ``d`` ends on a calendar day that is not a session."""
    flags = []
    for i in d:
        day = cal.days[int(i)]
        last = date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])
        flags.append(last not in cal.pos)
    return np.array(flags, dtype=bool)


def mark_spans(d: IntArray, a_off: int, b_off: int, n: int) -> Any:
    """Frozen mark-to-mark ``Spans`` from mark d+a_off to mark d+b_off."""
    a, b = d + a_off, d + b_off
    return F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=d.copy(),
        slot=np.full(len(d), -1, dtype=np.int64),
        ok=(a >= 0) & (b < n),
        entry_t=a * F.DAY + F.MARK_MIN,
        exit_t=b * F.DAY + F.MARK_MIN,
    )


def instrument_gross(
    bases: Mapping[str, Any], instrument: str, sp: Any
) -> tuple[FloatArray, BoolArray]:
    """Gross of one unit long of ``instrument`` over ``sp`` and its validity (frozen legs)."""
    gross = np.zeros(len(sp.d))
    valid = sp.ok.copy()
    for b, f in F.INSTRUMENTS[instrument]:
        g, _, v = F.leg_stats(bases[b], sp)
        gross = gross + f * np.nan_to_num(g)
        valid = valid & v
    return gross, valid


def cashday(held: Mapping[int, Sequence[Any]], inp: Any) -> dict[str, Any]:
    """C1-C2 on the frozen CLOCKWF-1 run: held month-end cells, split vs normal months."""
    cal = inp.cal
    recs: list[dict[str, Any]] = []
    for y in sorted(held):
        for h in held[y]:
            if h.cell.clock != "month_end":
                continue
            m = h.test
            d = h.cell.sp.d[m]
            net = h.sign * h.cell.gross[m] - h.cell.cost[m]
            seg: dict[str, FloatArray] = {}
            ok = np.ones(len(d), dtype=bool)
            for o in PATH_SEGMENTS:
                g, v = instrument_gross(
                    inp.bases, h.cell.instrument, mark_spans(d, o, o + 1, cal.n)
                )
                seg[f"me{o:+d}_to_me{o + 1:+d}"] = h.sign * g
                ok &= v
            recs.append(
                {
                    "year": y,
                    "cell": h.cell.key,
                    "d": d,
                    "net": net,
                    "seg": seg,
                    "ok": ok,
                    "split": split_month_flags(cal, d),
                }
            )
    periods = {"2013-2018": range(2013, 2019), "2019-2024": range(2019, 2025)}
    periods["2013-2024"] = range(2013, 2025)
    out: dict[str, Any] = {
        "cells_held": {str(r["year"]): r["cell"] for r in recs},
        "years_without_month_end_cell": [
            y for y in sorted(held) if y not in {r["year"] for r in recs}
        ],
    }
    for p, ys in periods.items():
        rs = [r for r in recs if r["year"] in ys]
        if not rs:
            out[p] = {"events": 0}
            continue
        order = np.argsort(np.concatenate([r["d"] for r in rs]), kind="stable")
        split = np.concatenate([r["split"] for r in rs])[order]
        net = np.concatenate([r["net"] for r in rs])[order]
        ok = np.concatenate([r["ok"] for r in rs])[order]
        seg = {k: np.concatenate([r["seg"][k] for r in rs])[order] for k in rs[0]["seg"]}
        w2 = seg["me-1_to_me+0"]
        cash = seg["me+0_to_me+1"]
        w4 = cash + seg["me+1_to_me+2"]
        path = {k: hac_diff(v[ok], split[ok]) for k, v in seg.items()}
        out[p] = {
            "events": len(net),
            "held_cell_net_per_event_bp": hac_diff(net, split),
            "path_events": int(ok.sum()),
            "path_signed_gross_bp": path,
            "w2_signed_gross_bp": hac_diff(w2[ok], split[ok]),
            "cash_day_signed_gross_bp": hac_diff(cash[ok], split[ok]),
            "w4_signed_gross_bp": hac_diff(w4[ok], split[ok]),
        }
    return out


# ------------------------------------------------------------------ outputs


def check_years(years: Sequence[int]) -> tuple[int, ...]:
    """Refuse any test year outside 2013-2024 before anything is read (T1).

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


def periods_of(years: Sequence[int]) -> dict[str, list[int]]:
    """The reported periods that are covered by ``years``."""
    return F.periods_for(years)


def book_stats(net: Mapping[str, FloatArray], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics of every book."""
    per = periods_of(years)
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


def opx_held(m: Machine22) -> dict[str, Any]:
    """The OPX cell held in each test year (if any)."""
    out: dict[str, Any] = {}
    for y, hs in m.held.items():
        h = next((h for h in hs if h.cell.clock == OPX), None)
        out[str(y)] = (
            None
            if h is None
            else {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_n": h.n_train,
                "relative_weight": round(h.weight, 4),
                "test_events": int(h.test.sum()),
            }
        )
    return out


def opx_training(cells: Sequence[Any], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Report only: per test year, the OPX cell with the highest training t (frozen statistic)."""
    out: dict[str, Any] = {}
    for y in years:
        best: dict[str, Any] | None = None
        n_eligible = 0
        for c in cells:
            exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
            train = c.valid & (exit_year < y)
            k = int(train.sum())
            if k < F.MIN_TRAIN:
                continue
            sign, t, _, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
            if not math.isfinite(t):
                continue
            n_eligible += int(t >= F.T_MIN and agree)
            if best is None or t > best["train_t"]:
                best = {"cell": c.key, "sign": sign, "train_t": t, "halves_agree": agree, "n": k}
        out[str(y)] = {"best": best, "cells_eligible": n_eligible}
    return out


def pct(values: Sequence[float], x: float) -> float:
    """Percentile of ``x`` among ``values`` (share below, ties half; the frozen rule)."""
    return float(F._pct(np.asarray(values, dtype=float), x))


def opx_event_report(cal: Any, opx: Any, clocks21: Mapping[str, Any]) -> dict[str, Any]:
    """Counts of the OPX clock: per year, position before month-end, drops, overlaps (no return)."""
    me_idx = month_end_index(cal)
    pos = me_idx[opx.d] - opx.d
    yrs = cal.year[opx.d]
    other = np.zeros(cal.n, dtype=bool)
    for c in clocks21.values():
        other[c.d] = True
    # T2 sensitivity: the Friday chosen when every weekday counts as a business day
    wk = [
        cal.days[0] + timedelta(days=k)
        for k in range((cal.days[-1] - cal.days[0]).days + 1)
        if (cal.days[0] + timedelta(days=k)).weekday() < 5
    ]
    differ = 0
    for i in opx.d:
        day = cal.days[int(i)]
        differ += expiry_friday(day.year, day.month, cal.days) != expiry_friday(
            day.year, day.month, wk
        )
    friday_not_session = sum(
        cal.days[int(i)].weekday() != FRIDAY for i in opx.d
    )  # Friday holiday: session before
    in13 = yrs >= 2013
    return {
        "events_all": len(opx.d),
        "events_2013_2024": int(in13.sum()),
        "per_year": {str(int(y)): int((yrs == y).sum()) for y in np.unique(yrs)},
        "sessions_before_month_end_all": {
            str(k): v for k, v in sorted(Counter(pos.tolist()).items())
        },
        "sessions_before_month_end_scout": {str(k): v for k, v in SCOUT_POSITIONS.items()},
        "w2_dropped": int((pos < ME_GAP).sum()),  # exit D after ME - 3
        "w1_dropped": int((pos + 1 < ME_GAP).sum()),  # exit D - 1 after ME - 3
        "on_a_clockwf1_clock_day": int(other[opx.d].sum()),
        "expiry_not_on_friday": int(friday_not_session),
        "months_friday_differs_if_all_weekdays_count": differ,
    }


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """``trials.jsonl`` rows (finite values only)."""
    rows: list[dict[str, Any]] = []

    def add(  # noqa: PLR0917 (one trials row: seven fields)
        cand: str, sample: str, metric: str, value: float | None, unit: str, n: int, note: str
    ) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        v = float(value)
        rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(v, 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": note,
            }
        )

    note = "L0 batch 51 screen T (Claude); rulings in L0/claude/b51t/REPORT.md; "
    b22 = results["opxclk1"]["books"]
    sub = results["opxclk1"]["opx_subbook"]
    for p, sample in SAMPLES.items():
        full = b22["full"][p]
        n = full["sessions"]
        nt = note + "22-clock book"
        add(CANDIDATE_OPX, sample, "sharpe_annual", full["sharpe"], "ratio", n, nt)
        add(CANDIDATE_OPX, sample, "nw_t_lag10", full["nw_t_lag10"], "t", n, nt)
        add(CANDIDATE_OPX, sample, "nw_t_auto", full["nw_t_auto"], "t", n, nt)
        add(CANDIDATE_OPX, sample, "mean_daily_net_bp", full["mean_daily_net_bp"], "bp", n, nt)
        add(CANDIDATE_OPX, sample, "years_positive", full["years_positive"], "count", n, nt)
        ex = b22["ex_month_end"][p]
        add(CANDIDATE_OPX, sample, "ex_month_end_sharpe", ex["sharpe"], "ratio", n, nt)
        s = sub[p]
        ns = note + "OPX-held-cells sub-book"
        add(CANDIDATE_OPX, sample, "opx_subbook_net_bp", s["net_bp"], "bp", n, ns)
        add(CANDIDATE_OPX, sample, "opx_subbook_sharpe", s["sharpe"], "ratio", n, ns)
        add(CANDIDATE_OPX, sample, "opx_years_held", s["years_held"], "count", n, ns)
        add(
            CANDIDATE_OPX,
            sample,
            "opx_subbook_placebo_pct",
            s["frozen_placebo_pct"],
            "pct",
            results["opxclk1"]["frozen_placebo"]["n"],
            ns + " vs frozen placebo",
        )
        add(
            CANDIDATE_OPX,
            sample,
            "opx_subbook_shifted_p90_bp",
            s["shifted_p90_bp"],
            "bp",
            len(SHIFTS),
            ns + "; shifted-Friday placebo 90th pct",
        )
        cd = results["cashday1"][p]
        nc = note + "CASHDAY-1 held month-end cells, split minus normal months"
        net = cd["held_cell_net_per_event_bp"]
        add(CANDIDATE_CASH, sample, "split_events", net["n_split"], "count", cd["events"], nc)
        add(CANDIDATE_CASH, sample, "normal_events", net["n_normal"], "count", cd["events"], nc)
        add(CANDIDATE_CASH, sample, "net_split_bp", net["mean_split"], "bp", cd["events"], nc)
        add(CANDIDATE_CASH, sample, "net_normal_bp", net["mean_normal"], "bp", cd["events"], nc)
        add(CANDIDATE_CASH, sample, "net_diff_bp", net["diff"], "bp", cd["events"], nc)
        add(CANDIDATE_CASH, sample, "net_diff_nw_t", net["nw_t"], "t", cd["events"], nc)
        for key in ("w2", "cash_day", "w4"):
            r = cd[f"{key}_signed_gross_bp"]
            add(CANDIDATE_CASH, sample, f"{key}_diff_bp", r["diff"], "bp", cd["path_events"], nc)
            add(CANDIDATE_CASH, sample, f"{key}_diff_nw_t", r["nw_t"], "t", cd["path_events"], nc)
    return rows


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def clean(obj: Any) -> Any:
    """Recursively round floats and replace NaN with None for JSON."""
    match obj:
        case dict():
            return {str(k): clean(v) for k, v in obj.items()}
        case list() | tuple():
            return [clean(v) for v in obj]
        case float() | np.floating():
            v = float(obj)
            return round(v, 4) if math.isfinite(v) else None
        case np.integer():
            return int(obj)
        case _:
            return obj


def frozen_placebo(
    inp: Any, opx: Any, years: Sequence[int], n_placebo: int
) -> tuple[dict[str, list[float]], dict[str, list[float]], int]:
    """T7: OPX sub-book net and full-book Sharpe of each frozen placebo calendar, per period."""
    cal = inp.cal
    per = periods_of(years)
    real22 = {**inp.clocks, OPX: opx}
    pl_sub: dict[str, list[float]] = {p: [] for p in per}
    pl_full: dict[str, list[float]] = {p: [] for p in per}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = F.placebo_clocks(real22, cal, np.random.default_rng(F.SEED + k))
        shortfall += sf
        fake21 = {c: fake[c] for c in CLOCKS21}
        mp = run22(fake21, fake[OPX], inp, years, PLACEBO_BOOKS)
        for p, pys in per.items():
            pl_sub[p].append(period_net(mp.net["opx_only"], cal, pys))
            pl_full[p].append(F.sharpe(mp.net["full"][np.isin(cal.year, pys)]))
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    return pl_sub, pl_full, shortfall


def run(years: Sequence[int] = TEST_YEARS, n_placebo: int = F.N_PLACEBO) -> dict[str, Any]:
    """Reproduce CLOCKWF-1, run OPXCLK-1 and its placebos, CASHDAY-1; write the outputs."""
    ys = check_years(years)
    cfg = F.make_config(ys, post_pass=False)
    if cfg.data_end != SEAL_END or cfg.post_pass:
        msg = "the frozen config must stop at 2024-12-31"
        raise ValueError(msg)
    inp = F.load_inputs(cfg)
    assert_sealed(F.LOADED)
    cal = inp.cal
    per = periods_of(ys)
    common = {"slots": inp.slots, "years": ys, "footprints": inp.footprints}
    wf = F.run_machine(inp.clocks, inp.bases, cal, lag=F.PRIMARY_LAG, **common)
    wf_stats = book_stats(wf.net, cal, ys)
    if ys == TEST_YEARS:
        got = {p: wf_stats["full"][p]["sharpe"] for p in REPRO}
        if any(abs(got[p] - REPRO[p]) > 5e-5 for p in REPRO):
            msg = f"CLOCKWF-1 not reproduced: {got} != {REPRO}"
            raise ValueError(msg)
    print("CLOCKWF-1 reproduced", file=sys.stderr)

    opx = clock_of(OPX, cal, opx_dates(cal.days))
    m22 = run22(inp.clocks, opx, inp, ys)
    b22 = book_stats(m22.net, cal, ys)

    # frozen placebo (T7)
    pl_sub, pl_full, shortfall = frozen_placebo(inp, opx, ys, n_placebo)

    # shifted-Friday placebo (T8)
    shifted: dict[int, Machine22] = {}
    for s in SHIFTS:
        sclock = clock_of(OPX, cal, opx_dates(cal.days, shift_days=s))
        shifted[s] = run22(inp.clocks, sclock, inp, ys, PLACEBO_BOOKS)

    sub: dict[str, Any] = {}
    for p, pys in per.items():
        real = period_net(m22.net["opx_only"], cal, pys)
        sh = [period_net(shifted[s].net["opx_only"], cal, pys) for s in SHIFTS]
        held_years = sum(
            any(h.cell.clock == OPX for h in m22.held[y]) for y in pys
        )  # clock-years with an OPX cell
        sub[p] = {
            "net_bp": real,
            "sharpe": F.sharpe(m22.net["opx_only"][np.isin(cal.year, pys)]),
            "years_held": held_years,
            "frozen_placebo_pct": pct(pl_sub[p], real) if n_placebo else math.nan,
            "frozen_placebo_p50_bp": float(np.percentile(pl_sub[p], 50)) if n_placebo else math.nan,
            "frozen_placebo_p90_bp": float(np.percentile(pl_sub[p], 90)) if n_placebo else math.nan,
            "frozen_placebo_share_nonzero": float(np.mean(np.abs(pl_sub[p]) > 1e-12))
            if n_placebo
            else math.nan,
            "shifted_net_bp": {f"minus_{s}d": v for s, v in zip(SHIFTS, sh, strict=True)},
            "shifted_p90_bp": float(np.percentile(sh, PASS_PLACEBO_Q)),
            "shifted_years_held": {
                f"minus_{s}d": sum(
                    any(h.cell.clock == OPX for h in shifted[s].held[y]) for y in pys
                )
                for s in SHIFTS
            },
            "shifted_full_sharpe": {
                f"minus_{s}d": F.sharpe(shifted[s].net["full"][np.isin(cal.year, pys)])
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

    verdict: dict[str, Any] = {}
    if DECISION in per and per[DECISION] == list(range(2019, 2025)):
        dec, s = b22["full"][DECISION], sub[DECISION]
        gates = {
            "g1_sharpe_ge_clockwf1_1.0405": dec["sharpe"] >= PASS_SHARPE,
            "g2a_opx_subbook_net_positive": s["net_bp"] > 0,
            "g2b_above_frozen_placebo_p90": bool(n_placebo)
            and s["net_bp"] > s["frozen_placebo_p90_bp"],
            "g2c_above_shifted_friday_p90": s["net_bp"] > s["shifted_p90_bp"],
            "g3_ex_month_end_sharpe_ge_0.80": b22["ex_month_end"][DECISION]["sharpe"] >= PASS_EX_ME,
        }
        verdict = {
            "gates": gates,
            "pass": all(gates.values()),
            "g1_vs_rounded_1.04": dec["sharpe"] >= 1.04,
        }

    code = code_hash()
    results: dict[str, Any] = {
        "cards": ["OPXCLK-1", "CASHDAY-1"],
        "candidate_ids": [CANDIDATE_OPX, CANDIDATE_CASH],
        "run_id": RUN_ID,
        "code_sha256": code,
        "frozen_machine_sha256": F.code_hash(),
        "config": {
            "test_years": list(ys),
            "data_end": cfg.data_end.isoformat(),
            "training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "placebo_n": n_placebo,
            "placebo_seed": F.SEED,
            "shifted_friday_days": list(SHIFTS),
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": SEAL_END.isoformat()},
        "clockwf1_reproduction": {"books": wf_stats, "by_year": by_year(wf.net, cal, ys)},
        "opx_clock": opx_event_report(cal, opx, inp.clocks),
        "opxclk1": {
            "cells_defined": len(F.build_cells(inp.clocks, inp.bases, cal.n, inp.slots))
            + len(opx_cells(opx, inp.bases, cal, inp.slots)),
            "books": b22,
            "by_year": by_year(m22.net, cal, ys),
            "opx_cells_held": opx_held(m22),
            "opx_training_best": opx_training(opx_cells(opx, inp.bases, cal, inp.slots), cal, ys),
            "cells_held_per_year": {str(y): len(m22.held[y]) for y in ys},
            "opx_subbook": sub,
            "frozen_placebo": {
                "n": n_placebo,
                "fake_dates_off_weekday": shortfall,
                "full_book_sharpe": full_pl,
            },
            "verdict": verdict,
        },
        "cashday1": cashday(wf.held, inp),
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
    o = res["opxclk1"]
    show = {
        "book22": {p: o["books"]["full"].get(p) for p in SAMPLES},
        "ex_month_end": {p: o["books"]["ex_month_end"].get(p, {}).get("sharpe") for p in SAMPLES},
        "opx_subbook": o["opx_subbook"],
        "opx_held": o["opx_cells_held"],
        "verdict": o["verdict"],
        "latest_date_loaded": max(res["seal"]["latest_date_loaded"].values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
