#!/usr/bin/env python3
"""INTRA-1 holdouts A and B (Claude, each run once): the frozen walk-forward ZN forecast.

Holdout A forecasts 2019-2022 (``HOLDOUT.md``); holdout B forecasts 2023-2026-11-20 under
Amendment A1 (``HOLDOUT_B.md``). Usage (from the repository root, once each, after this file, the
plan and the extract script are committed and the extract is built)::

    uv run --locked python scripts/study_extract_intra1_holdout.py
    uv run --locked python research/signals/INTRA-1/holdout_intra1.py --run-holdout-once

    uv run --locked python scripts/study_extract_intra1_holdout.py --holdout-b
    uv run --locked python research/signals/INTRA-1/holdout_intra1.py --run-holdout-b-once

    # development only (reads nothing dated 2019 or later; writes nothing):
    uv run --locked python research/signals/INTRA-1/holdout_intra1.py --dev-check
    # the round-6 reproduction on the holdout B extract (sessions to 2018-12-31 only):
    uv run --locked python research/signals/INTRA-1/holdout_intra1.py --reproduce-on-b-extract

Implements ``HOLDOUT.md`` (binding) with README sections 1, 3 and 5. The model code is the
round-1 Claude engine ``claude/intra1.py`` (commit 6e46071, imported unchanged): sessions, inputs
(blocks A-E, block F secondary), targets, standardisation, M2 gradient boosting, walk-forward,
trade rule, bootstrap and money statistics. The engine's loaders stop at 2018-12-31 by design, so
this file carries thin copies of them (``load_panel``, ``load_calendars``, ``load_options``) that do
exactly what the engine's do up to a given end (2022-12-31 for holdout A), and adds only:

- hygiene 1: weekend rows are removed from ``rolls.parquet`` before any front map is built;
- hygiene 2: a session on the fixed half-day list (the day after Thanksgiving, 24 December,
  31 December, 3 July when a weekday, Good Friday) is dropped as ``half_day`` when the engine's own
  rule kept it (the engine's ``session_reasons`` is wrapped while the engine builds its inputs);
  the count dropped by each rule is reported;
- hygiene 3: ``days_to_me`` counts the ZN weekday sessions of the reference roll table
  ``data/ref/v1/rolls_volume.parquet`` (the engine's ``days_to_month_end`` on that session list);
  every session where it differs from the extract's count is reported;
- before any holdout row is read, the round-6 development result is reproduced with hygiene off
  (pooled tuning IC of all eight specs, the choice M2 300 at both horizons, the chosen spec's IC,
  se and t by year and pooled, its primary money statistics, the ZN session counts and the six
  matrix hashes of ``claude/results.json``); the run refuses if any differs;
- the walk-forward 2019-2022 with M2 300 frozen (no tuning), gates 1-4 at h = 30, Holm over the
  two horizons for h = 15 (as in INTRA-2), and the outcome rules with Amendment A1;
- the items reported beside the decision (``HOLDOUT.md``), the correlation of daily net P&L with
  the book streams EOM-1 ZF, OPS-1 H1 and FOMC-1 H1, and the Codex build (``codex/intra1.py``,
  commit bacd1e0, imported unchanged; its end date and predicted years set for the run only) as an
  IC check that never decides.

Money is written only as multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT; ZF
and ZB in their own round trips); the cost itself, its USD value, prices and daily P&L series are
never written or printed. Refuses to run without ``--run-holdout-once``, when
``holdout_a/results.json`` or ``holdout_a/REPORT.md`` exists, when the plan or code differ from
HEAD, or when the engine or the Codex build changed since their frozen commits. Records the commit
hash and the SHA-256 of the engine, the wrapper, the plan and the other inputs. Outputs are created
exclusively (never overwritten).

Holdout B (``--run-holdout-b-once``, ``HOLDOUT_B.md``) runs the same code on the extract
``intra1_hb`` (sessions to 2026-11-20): the same round-6 reproduction first, then the walk-forward
for 2023, 2024, 2025 and 2026 (to 2026-11-20) with M2 300 frozen, models fitted on every kept
session from 2010-06-07 to 31 December of the year before. Only gates 1 and 4 decide (Amendment
A1): h = 30 on its unadjusted gate 1 (t >= 2.0) and gate 4 (IC > 0 in at least 3 of the 4 years);
h = 15 under the Holm order of ``HOLDOUT.md`` (``holm_ic``). Confirmed on a horizon: verdict watch,
use combination candidate (a book input for netting and timing); not confirmed on either: closed.
Gates 2 and 3, the deciles, ZF and ZB, block F, the Codex check and the book correlations are
reported and never decide. It refuses without the flag, when ``holdout_b/results.json`` or
``holdout_b/REPORT.md`` exists, when holdout A has not run with Amendment A1's outcome, or unless
``HOLDOUT_B.md``, ``HOLDOUT.md``, the README, the engine, this file and holdout A's result equal
HEAD; it writes ``holdout_b/REPORT.md`` and ``holdout_b/results.json``.
"""

import argparse
import datetime as dt
import hashlib
import importlib
import importlib.util
import json
import math
import re
import subprocess
import sys
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars

type Json = dict[str, Any]
type FloatArray = npt.NDArray[np.float64]

HERE: Final = Path(__file__).resolve().parent
ENGINE_PATH: Final = HERE / "claude" / "intra1.py"
CODEX_PATH: Final = HERE / "codex" / "intra1.py"
ROUND6: Final = HERE / "claude" / "results.json"
ROUND6_GRID: Final = HERE / "claude" / "grid_counts.csv"
PLAN: Final = HERE / "HOLDOUT.md"
PLAN_B: Final = HERE / "HOLDOUT_B.md"
README: Final = HERE / "README.md"
EXTRACT_SCRIPT: Final = REPO_ROOT / "scripts" / "study_extract_intra1_holdout.py"
EXTRACT: Path = DATA_DIR / "studies" / "intra1_ha"  # module-level so the tests can move it
DEV_EXTRACT: Path = DATA_DIR / "studies" / "intra1"
REF_ROLLS: Path = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
BOOK_STREAMS: Path = DATA_DIR / "book" / "v1" / "daily_streams.parquet"
OUT: Path = HERE / "holdout_a"  # module-level so the tests can point the guard elsewhere
EXTRACT_B: Path = DATA_DIR / "studies" / "intra1_hb"
OUT_B: Path = HERE / "holdout_b"
RUN_FLAG: Final = "--run-holdout-once"
RUN_B_FLAG: Final = "--run-holdout-b-once"
DEV_FLAG: Final = "--dev-check"
REPRO_B_FLAG: Final = "--reproduce-on-b-extract"
ENGINE_COMMIT: Final = "6e46071"
CODEX_COMMIT: Final = "bacd1e0"

START: Final = dt.date(2010, 6, 7)
DEV_END: Final = dt.date(2018, 12, 31)
TUNE_YEARS: Final = (2016, 2017, 2018)
HOLDOUT_START: Final = dt.date(2019, 1, 1)
HOLDOUT_END: Final = dt.date(2022, 12, 31)
HOLDOUT_YEARS: Final = (2019, 2020, 2021, 2022)
SPAN: Final = ["2010-06-07", "2023-01-01"]  # the extract's sessions (end exclusive)
HOLDOUT_DATES: Final = ["2019-01-01", "2022-12-31"]  # configs/holdouts.toml [intra1] holdout
HOLDOUT_B_START: Final = dt.date(2023, 1, 1)
HOLDOUT_B_END: Final = dt.date(2026, 11, 20)
HOLDOUT_B_YEARS: Final = (2023, 2024, 2025, 2026)  # 2026 runs to 2026-11-20
SPAN_B: Final = ["2010-06-07", "2026-11-21"]  # the B extract's sessions (end exclusive)
HOLDOUT_B_DATES: Final = ["2023-01-01", "2026-11-20"]  # configs/holdouts.toml [intra1] holdout_b
A_USE: Final = "forecast-layer candidate"  # holdout A's outcome that leads to holdout B
CHOSEN_LABEL: Final = "M2_iter=300"  # frozen at both horizons (HOLDOUT.md)
PRIMARY_H: Final = 30
OWN_ROOTS: Final = ("ZN", "ZF", "ZB")  # ZN decides; ZF and ZB are the replication
FIT_THREADS: Final = 3  # OpenMP threads per fit, as the round-6 run
T_IC: Final = 2.0  # gate 1, unadjusted
T_NW: Final = 1.65  # gate 2, unadjusted
T_IC_HOLM: Final = 2.24  # gate 1 at half the level (Holm's first step)
T_NW_HOLM: Final = 1.96  # gate 2 at half the level
MIN_NET_RT: Final = 0.5  # gate 3: net per trade >= 0.5 round trip
MIN_POSITIVE_YEARS: Final = 3  # gate 4: IC > 0 in at least 3 of the 4 years
REPRO_TOL: Final = 6e-7  # round-6 results.json holds numbers rounded to 6 decimals
SLEEVES: Final = ("EOM-1 ZF", "OPS-1 H1", "FOMC-1 H1")  # BOOK daily-stream labels
CODEX_ADAPTED_AUCTIONS: Final = "coupon_auctions_to_2018.csv"  # the file name Codex's loader reads
COST_KEY: Final = re.compile(r"cost|usd", re.IGNORECASE)
COMMITTED: Final = (
    "research/signals/INTRA-1/HOLDOUT.md",
    "research/signals/INTRA-1/README.md",
    "research/signals/INTRA-1/holdout_intra1.py",
    "research/signals/INTRA-1/test_holdout_intra1.py",
    "research/signals/INTRA-1/claude/intra1.py",
    "research/signals/INTRA-1/claude/results.json",
    "research/signals/INTRA-1/claude/grid_counts.csv",
    "research/signals/INTRA-1/codex/intra1.py",
    "scripts/study_extract_intra1_holdout.py",
    "scripts/l0_extract.py",
    "src/ustalpha/eval/desk_cost.py",
    "src/ustalpha/ta/bars.py",
    "src/ustalpha/ta/stats.py",
    "configs/holdouts.toml",
)
COMMITTED_B: Final = (
    *COMMITTED,
    "research/signals/INTRA-1/HOLDOUT_B.md",
    "research/signals/INTRA-1/holdout_a/results.json",
)
FROZEN: Final = {
    "research/signals/INTRA-1/claude/intra1.py": ENGINE_COMMIT,
    "research/signals/INTRA-1/codex/intra1.py": CODEX_COMMIT,
}


def _load(name: str, path: Path) -> ModuleType:
    """Import a study module from its file, unchanged."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


E: Final = _load("intra1_claude_engine_for_holdout", ENGINE_PATH)
CHOSEN: Final = next(s for s in E.SPECS if s.label == CHOSEN_LABEL)


T0: Final = dt.datetime.now(dt.UTC)


def _log(msg: str) -> None:
    """A progress line on stderr (stage names and elapsed seconds only; no data)."""
    print(f"[{(dt.datetime.now(dt.UTC) - T0).seconds:>5d}s] {msg}", file=sys.stderr, flush=True)


class ReproductionError(RuntimeError):
    """The wrapper with hygiene off does not reproduce the round-6 development result."""


# ----------------------------------------------------------------------------------------------
# Hygiene 2: the fixed half-day list
# ----------------------------------------------------------------------------------------------


def easter(year: int) -> dt.date:
    """Gregorian Easter Sunday (anonymous Gregorian algorithm, Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month = (h + el - 7 * m + 114) // 31
    day = (h + el - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day)


def good_friday(year: int) -> dt.date:
    """Good Friday: two days before Easter Sunday."""
    return easter(year) - dt.timedelta(days=2)


def thanksgiving(year: int) -> dt.date:
    """US Thanksgiving: the fourth Thursday of November."""
    first = dt.date(year, 11, 1)
    return first + dt.timedelta(days=(3 - first.weekday()) % 7 + 21)


def fixed_half_days(first: dt.date, last: dt.date) -> dict[dt.date, str]:
    """The HOLDOUT.md half-day list in ``[first, last]``: date -> rule name.

    The day after Thanksgiving, 24 December, 31 December, 3 July when a weekday, Good Friday.
    """
    out: dict[dt.date, str] = {}
    for y in range(first.year, last.year + 1):
        rules = {
            thanksgiving(y) + dt.timedelta(days=1): "day_after_thanksgiving",
            dt.date(y, 12, 24): "dec_24",
            dt.date(y, 12, 31): "dec_31",
            good_friday(y): "good_friday",
        }
        if dt.date(y, 7, 3).weekday() < 5:
            rules[dt.date(y, 7, 3)] = "jul_3_weekday"
        out |= {d: r for d, r in rules.items() if first <= d <= last}
    return dict(sorted(out.items()))


def with_fixed_half_days(
    reasons: npt.NDArray[np.str_], sessions: Sequence[dt.date], fixed: Mapping[dt.date, str]
) -> npt.NDArray[np.str_]:
    """The engine's session reasons with a kept session on the fixed list marked ``half_day``.

    A session the engine already drops (roll, half_day, coverage) keeps the engine's reason.
    """
    out = reasons.copy()
    on_list = np.array([d in fixed for d in sessions], dtype=bool)
    out[on_list & (reasons == "kept")] = "half_day"
    return out


def half_day_counts(
    engine_reasons: Mapping[dt.date, str], fixed: Mapping[dt.date, str], years: Sequence[int]
) -> Json:
    """ZN sessions dropped as half days by rule, for all years and for the predicted years.

    ``engine_reasons`` are the engine's own reasons (no list) per weekday ZN session.
    """

    def one(keep_year: Callable[[int], bool]) -> Json:
        er = {d: r for d, r in engine_reasons.items() if keep_year(d.year)}
        fx = {d: r for d, r in fixed.items() if keep_year(d.year)}
        list_only = sorted(d for d, r in er.items() if r == "kept" and d in fx)
        both = sorted(d for d, r in er.items() if r == "half_day" and d in fx)
        engine_only = sorted(d for d, r in er.items() if r == "half_day" and d not in fx)
        by_reason: dict[str, int] = {}
        for d in fx:
            key = er.get(d, "no_session")
            by_reason[key] = by_reason.get(key, 0) + 1
        return {
            "dropped_half_day_total": len(list_only) + len(both) + len(engine_only),
            "fixed_list_only": len(list_only),
            "engine_rule_only": len(engine_only),
            "both_rules": len(both),
            "fixed_list_only_dates": [d.isoformat() for d in list_only],
            "fixed_list_only_by_rule": {
                r: sum(1 for d in list_only if fx[d] == r) for r in sorted(set(fx.values()))
            },
            "list_dates_by_engine_reason": dict(sorted(by_reason.items())),
        }

    return {"all_years": one(lambda y: True), "predicted_years": one(lambda y: y in years)}


# ----------------------------------------------------------------------------------------------
# Extract readers: thin copies of the engine's loaders with an end date (and hygiene 1)
# ----------------------------------------------------------------------------------------------


def drop_weekends(rolls: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Rolls without Saturday and Sunday sessions, and the rows removed per root (hygiene 1)."""
    weekend = pd.to_datetime(rolls["session_date"]).dt.day_of_week.ge(5).to_numpy()
    removed = rolls.loc[weekend].groupby("root").size()
    return rolls.loc[~weekend].reset_index(drop=True), {str(k): int(v) for k, v in removed.items()}


def load_rolls(
    directory: Path, end: dt.date, *, weekend_filter: bool
) -> tuple[pd.DataFrame, dict[str, int]]:
    """The extract's rolls with sessions up to ``end`` (weekend rows removed when asked)."""
    r = pd.read_parquet(
        directory / "rolls.parquet", filters=[("session_date", "<=", pd.Timestamp(end))]
    )
    if pd.to_datetime(r["session_date"]).dt.date.max() > end:
        msg = f"rolls: a session after {end} was read"
        raise ValueError(msg)
    return drop_weekends(r) if weekend_filter else (r.reset_index(drop=True), {})


def front_map(rolls: pd.DataFrame, root: str) -> dict[dt.date, int]:
    """Session -> front instrument id of ``root`` (the engine's ``load_front`` on given rows)."""
    rr = rolls.loc[(rolls["root"] == root) & rolls["front_id"].notna()]
    days = pd.to_datetime(rr["session_date"]).dt.date
    return dict(zip(days, rr["front_id"].astype(np.int64), strict=True))


def load_panel(directory: Path, root: str, front: Mapping[dt.date, int], end: dt.date) -> Any:
    """One root's engine ``Panel`` from the extract's sessions up to ``end`` (engine's loader)."""
    raw = pd.read_parquet(
        directory / "bars_1m" / f"root={root}" / "part.parquet",
        columns=list(tabars.RAW_COLS),
        filters=[("session_date", "<=", end)],
    )
    sd = pd.to_datetime(raw["session_date"]).dt.date
    if sd.max() > end:
        msg = f"{root}: a session after {end} was read"
        raise ValueError(msg)
    raw = raw.assign(session_date=sd)
    return E.panel_from_minutes(tabars.minute_bars(tabars.front_only(raw, front)), root)


def calendars_from_frames(
    bls: pd.DataFrame,
    auctions: pd.DataFrame,
    fomc: pd.DataFrame,
    ops: pd.DataFrame,
    end: dt.date,
) -> Any:
    """The engine's ``calendars_from_frames`` with its last date ``end`` (same logic)."""

    def collect(dates: Sequence[str], offs: Sequence[int]) -> dict[dt.date, tuple[int, ...]]:
        out: dict[dt.date, set[int]] = {}
        for d, o in zip(dates, offs, strict=True):
            dd = dt.date.fromisoformat(str(d)[:10])
            if dd <= end:
                out.setdefault(dd, set()).add(int(o))
        return {k: tuple(sorted(v)) for k, v in out.items()}

    ev: dict[str, dict[dt.date, tuple[int, ...]]] = {}
    ev["bls"] = collect(list(bls["date"]), [E._offset(x) for x in bls["time_et"]])
    cpn = auctions.loc[
        auctions["security_type"].isin(["Note", "Bond"]) & (auctions["floating_rate"] != "Yes")
    ]
    ev["auction"] = collect(
        list(cpn["auction_date"]), [E._ampm_offset(x) for x in cpn["closing_time_comp"]]
    )
    sch = fomc.loc[fomc["scheduled"].astype(int) == 1]
    ev["fomc"] = collect(list(sch["date"]), [E._offset(x) for x in sch["statement_et"]])
    tsy = ops.loc[~ops["operationType"].astype(str).str.contains("Agency")]
    ev["fedop"] = collect(list(tsy["operationDate"]), [E._offset(x) for x in tsy["closeTime"]])
    ten = auctions.loc[
        (auctions["security_term"] == "10-Year")
        & (auctions["reopening"] == "No")
        & (auctions["inflation_index_security"] == "No")
    ]
    weeks: set[tuple[int, int]] = set()
    for d in ten["auction_date"]:
        dd = dt.date.fromisoformat(str(d)[:10])
        if dd.month in {2, 5, 8, 11} and dd <= end:
            iso = dd.isocalendar()
            weeks.add((iso.year, iso.week))
    return E.Calendars(events=ev, refunding_weeks=frozenset(weeks))


def auction_file(directory: Path) -> Path:
    """The extract's single ``coupon_auctions_to_<year>.csv``."""
    found = sorted((directory / "calendars").glob("coupon_auctions_to_*.csv"))
    if len(found) != 1:
        msg = f"{directory}: expected one coupon auction calendar, found {found}"
        raise FileNotFoundError(msg)
    return found[0]


def load_calendars(directory: Path, end: dt.date, years: Sequence[int]) -> Any:
    """The four event calendars read as the engine reads them, to ``end``.

    The BLS, auction, FOMC and Fed operation calendars must each hold rows in every predicted
    year (they are causal schedules, not prices).
    """
    cal = directory / "calendars"
    bls = pd.read_csv(cal / "us_bls_0830.csv", dtype=str)
    auc = pd.read_csv(auction_file(directory), dtype=str)
    fomc = pd.read_csv(cal / "fomc_events.csv", dtype=str)
    ops = pd.read_csv(cal / "fed_tsy_ops.csv", dtype=str, comment="#")
    last = end.isoformat()
    for name, table, col in (
        ("us_bls_0830", bls, "date"),
        ("coupon_auctions", auc, "auction_date"),
        ("fomc_events", fomc, "date"),
        ("fed_tsy_ops", ops, "operationDate"),
    ):
        have = {int(d[:4]) for d in table[col] if d <= last}
        if missing := [y for y in years if y not in have]:
            msg = f"calendar {name} has no rows in {missing}"
            raise ValueError(msg)
    return calendars_from_frames(bls, auc, fomc, ops, end)


def load_options(directory: Path, end: dt.date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The engine's ``load_options`` up to ``end`` (only partitions of years <= end are read)."""
    base = directory / "options"

    def read(sub: str, cols: Sequence[str]) -> pd.DataFrame:
        parts = [
            p
            for p in sorted((base / sub).glob("year=*/part.parquet"))
            if int(p.parent.name.split("=")[1]) <= end.year
        ]
        if not parts:
            msg = f"no option files under {base / sub}"
            raise FileNotFoundError(msg)
        df = pd.concat([pd.read_parquet(p, columns=list(cols)) for p in parts], ignore_index=True)
        td = pd.to_datetime(df["trade_date"].astype(str)).dt.date
        if td.max() > end:
            msg = f"{sub}: a trade date after {end} was read"
            raise ValueError(msg)
        return df.assign(trade_date=td)

    oi = read("oi", E.OI_COLS)
    oi = oi.loc[oi["family"] == "ZN"].drop(columns="family")
    iv = read("iv_expiries", E.IV_COLS)
    return pd.DataFrame(oi.reset_index(drop=True)), iv


def ref_sessions(path: Path, through: dt.date) -> tuple[dt.date, ...]:
    """ZN weekday sessions of the reference roll table up to ``through`` (hygiene 3)."""
    r = pd.read_parquet(
        path,
        columns=["root", "session_date", "front_id"],
        filters=[("root", "==", "ZN"), ("session_date", "<=", pd.Timestamp(through))],
    )
    days = pd.to_datetime(r.loc[r["front_id"].notna(), "session_date"]).dt.date
    return tuple(sorted({d for d in days if d.weekday() < 5}))


def month_end(d: dt.date) -> dt.date:
    """The last calendar day of ``d``'s month."""
    first_next = dt.date(d.year + d.month // 12, d.month % 12 + 1, 1)
    return first_next - dt.timedelta(days=1)


def round_trip(directory: Path, root: str) -> float:
    """Desk-v1 round trip at USD 3k DV01 per order from the extract (never written out)."""
    cost = desk_cost.parse((directory / "desk_cost.toml").read_text())
    return float(cost[root].round_trip_bp(E.DV01_K))


# ----------------------------------------------------------------------------------------------
# Inputs (the engine's build_base with hygiene 2 and 3)
# ----------------------------------------------------------------------------------------------


@contextmanager
def engine_hygiene(
    fixed: Mapping[dt.date, str], sessions: Sequence[dt.date] | None
) -> Iterator[None]:
    """Wrap the engine's ``session_reasons`` (hygiene 2) and ``days_to_month_end`` (hygiene 3).

    The engine's ``build_base`` looks both up at call time; they are restored on exit. With an
    empty list and no session list nothing is wrapped.
    """
    saved = E.session_reasons, E.days_to_month_end
    reasons_fn, dtm_fn = saved

    def reasons(p: Any) -> npt.NDArray[np.str_]:
        return with_fixed_half_days(reasons_fn(p), p.sessions, fixed)

    def to_me(dates: Sequence[dt.date], all_sessions: Sequence[dt.date]) -> FloatArray:
        return np.asarray(dtm_fn(dates, sessions), dtype=np.float64)

    if fixed:
        E.session_reasons = reasons
    if sessions is not None:
        E.days_to_month_end = to_me
    try:
        yield
    finally:
        E.session_reasons, E.days_to_month_end = saved


@dataclass(frozen=True, slots=True, kw_only=True)
class Prepared:
    """The engine's inputs for ZN, ZF and ZB and what the hygiene did."""

    bases: Mapping[str, Any]
    engine_reasons_zn: Mapping[dt.date, str]
    weekend_rows_removed: Mapping[str, int]
    half_days_fixed: Mapping[dt.date, str]
    days_to_me_diff: list[Json]  # kept ZN sessions where the roll-table count differs


def days_to_me_differences(base: Any, sessions: Sequence[dt.date]) -> list[Json]:
    """Kept sessions where the extract's and the roll table's ``days_to_me`` differ."""
    a = E.days_to_month_end(base.dates, base.all_sessions)
    b = E.days_to_month_end(base.dates, sessions)
    return [
        {"date": d.isoformat(), "extract": float(x), "roll_table": float(y)}
        for d, x, y in zip(base.dates, a, b, strict=True)
        if x != y
    ]


def prepare(
    directory: Path,
    end: dt.date,
    years: Sequence[int],
    *,
    hygiene: bool,
    owns: Sequence[str] = OWN_ROOTS,
) -> Prepared:
    """Load an extract up to ``end`` and build the engine's inputs for each own root."""
    cal = load_calendars(directory, end, years)
    rolls, removed = load_rolls(directory, end, weekend_filter=hygiene)
    roots = (*E.RATES, *E.CROSS)
    panels = {r: load_panel(directory, r, front_map(rolls, r), end) for r in roots}
    fixed = fixed_half_days(START, end) if hygiene else {}
    sessions = ref_sessions(REF_ROLLS, month_end(end)) if hygiene else None
    zn = panels["ZN"]
    engine_reasons = dict(zip(zn.sessions, E.session_reasons(zn).tolist(), strict=True))
    with engine_hygiene(fixed, sessions):
        bases = {r: E.build_base(panels, cal, own=r) for r in owns}
    diff = days_to_me_differences(bases["ZN"], sessions) if sessions is not None else []
    return Prepared(
        bases=bases,
        engine_reasons_zn=engine_reasons,
        weekend_rows_removed=removed,
        half_days_fixed=fixed,
        days_to_me_diff=diff,
    )


# ----------------------------------------------------------------------------------------------
# Fits, money in round trips
# ----------------------------------------------------------------------------------------------


def walk_forward(m: Any, spec: Any, years: Sequence[int]) -> list[Any]:
    """The engine's annual expanding walk-forward, with the round-6 thread count."""
    with threadpool_limits(limits=FIT_THREADS):
        return list(E.walk_forward(m, spec, years))


def window_sessions(m: Any, years: Sequence[int]) -> npt.NDArray[np.int64]:
    """Indices of the matrix's kept sessions in ``years``."""
    return np.flatnonzero(np.isin(np.array([d.year for d in m.dates]), list(years)))


def daily_net_rt(
    trades: pd.DataFrame, m: Any, window: npt.NDArray[np.int64], rt: float, stress: float = 1.0
) -> pd.Series:
    """Net P&L per window session in round trips (no trade = 0); internal, never written."""
    net = (trades["gross_bp"].to_numpy(dtype=float) - stress * rt) / rt
    by = pd.Series(net, index=trades["sess"].to_numpy(dtype=np.int64)).groupby(level=0).sum()
    daily = pd.Series(0.0, index=window).add(by, fill_value=0.0)
    if len(daily) != len(window):
        msg = "a trade outside the window"
        raise ValueError(msg)
    return pd.Series(
        daily.to_numpy(dtype=float), index=pd.Index([m.dates[int(i)] for i in daily.index])
    )


def money_rt(
    trades: pd.DataFrame,
    m: Any,
    window: npt.NDArray[np.int64],
    rt: float,
    *,
    stress: float = 1.0,
    y_late: FloatArray | None = None,
) -> tuple[Json, pd.Series]:
    """The engine's money statistics with every amount in round trips of ``rt``.

    ``stress`` multiplies the cost deducted per trade (2 = two round trips). Returns the
    statistics and the daily net series in RT (internal).
    """
    c = stress
    mon = E.money(trades, m, window, rt * c, y_late)
    tpd = mon["trades_per_day"]
    out: Json = {
        "trades": mon["trades"],
        "days": mon["days"],
        "trades_per_day": tpd,
        "orders_per_day": 2.0 * tpd,
        "gross_per_trade_rt": mon["gross_per_trade_rt"] * c,
        "net_per_trade_rt": mon["net_per_trade_rt"] * c,
        "gross_trade_nw_t": mon["gross_trade_nw_t"],
        "hit_rate_gross": mon["hit_rate_gross"],
        "hit_rate_net": mon["hit_rate_net"],
        "long_share": mon["long_share"],
        "daily_net_mean_rt": mon["daily_net_mean_bp"] / rt,
        "daily_net_nw_t": mon["daily_net_nw_t"],
        "daily_net_sd_rt": mon["daily_net_sd_bp"] / rt,
        "corr_daily_pnl_own_daily_return": mon["corr_daily_pnl_own_daily_return"],
        "worst_day": {
            "date": mon["worst_day"]["date"],
            "net_rt": mon["worst_day"]["net_bp"] / rt,
        },
    }
    if "by_hour" in mon:
        out["by_hour"] = [
            {
                "hour_ny": b["hour_ny"],
                "trades": b["trades"],
                "gross_per_trade_rt": b["gross_per_trade_rt"] * c,
                "net_sum_rt": b["net_sum_bp"] / rt,
            }
            for b in mon["by_hour"]
        ]
        out["by_year"] = [
            {
                "year": b["year"],
                "trades": b["trades"],
                "net_per_trade_rt": b["net_per_trade_rt"] * c,
                "daily_net_mean_rt": b["daily_net_mean_bp"] / rt,
                "daily_net_nw_t": b["daily_net_nw_t"],
            }
            for b in mon["by_year"]
        ]
        out["concentration"] = {
            "best_day_share_of_total_net": mon["concentration"]["best_day_share_of_total_net"],
            "net_per_trade_rt_without_best_1pct": mon["concentration"][
                "net_per_trade_rt_without_best_1pct"
            ]
            * c,
        }
    if "one_bar_later" in mon:
        out["one_bar_later"] = {
            k: v * c for k, v in mon["one_bar_later"].items()
        }  # gross and net per trade, RT
    daily = daily_net_rt(trades, m, window, rt, c)
    best = daily.nlargest(5)
    out["best_day"] = {
        "date": best.index[0].isoformat() if len(best) else None,
        "net_rt": float(best.iloc[0]) if len(best) else math.nan,
    }
    out["daily_net_mean_without_best5_rt"] = (
        float(daily.drop(best.index).mean()) if len(daily) > 5 else math.nan
    )
    return out, daily


# ----------------------------------------------------------------------------------------------
# Gates, Holm, Amendment A1 and the outcome
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GateInputs:
    """The four gate statistics of one horizon (money in RT)."""

    ic: float
    ic_t: float
    daily_mean_rt: float
    daily_nw_t: float
    net_per_trade_rt: float
    ic_by_year: Mapping[str, float]


def _fin(x: float) -> bool:
    return isinstance(x, int | float) and math.isfinite(x)


def gates(g: GateInputs, *, t_ic: float = T_IC, t_nw: float = T_NW) -> Json:
    """The four gates of HOLDOUT.md at the given gate-1 and gate-2 thresholds.

    Also flags Amendment A1's case: gates 1 and 4 pass while gate 2 or 3 fails.
    """
    positive = sum(1 for v in g.ic_by_year.values() if _fin(v) and v > 0)
    res = {
        "1": _fin(g.ic) and g.ic > 0 and _fin(g.ic_t) and g.ic_t >= t_ic,
        "2": _fin(g.daily_mean_rt)
        and g.daily_mean_rt > 0
        and _fin(g.daily_nw_t)
        and g.daily_nw_t >= t_nw,
        "3": _fin(g.net_per_trade_rt) and g.net_per_trade_rt >= MIN_NET_RT,
        "4": positive >= MIN_POSITIVE_YEARS,
    }
    return {
        "thresholds": {"gate_1_ic_t": t_ic, "gate_2_nw_t": t_nw},
        "values": {
            "gate_1": {"ic": g.ic, "t": g.ic_t},
            "gate_2": {"daily_net_mean_rt": g.daily_mean_rt, "nw_t": g.daily_nw_t},
            "gate_3": {"net_per_trade_rt": g.net_per_trade_rt, "min": MIN_NET_RT},
            "gate_4": {"years_ic_positive": positive, "ic_by_year": dict(g.ic_by_year)},
        },
        "pass": {k: bool(v) for k, v in res.items()},
        "failed": [k for k, v in res.items() if not v],
        "all_pass": all(res.values()),
        "ic_without_money": res["1"] and res["4"] and not (res["2"] and res["3"]),
    }


def p_one_sided(t: float) -> float:
    """One-sided normal p of a t statistic (1.0 when undefined)."""
    return 0.5 * math.erfc(t / math.sqrt(2.0)) if _fin(t) else 1.0


def _holm_order(inputs: Mapping[int, GateInputs]) -> tuple[dict[int, float], int, int]:
    p = {h: p_one_sided(g.ic_t) for h, g in inputs.items()}
    first, second = sorted(inputs, key=lambda h: (p[h], h != PRIMARY_H))
    return p, first, second


def holm(inputs: Mapping[int, GateInputs]) -> Json:
    """Holm over the two horizons, as INTRA-2 implemented it (HOLDOUT.md).

    The horizon with the smaller gate-1 p is tested at half the level (gate 1 t >= 2.24, gate 2
    NW t >= 1.96); the other at the unadjusted thresholds only if the first passes all four gates.
    Ties go to the primary horizon first. The h = 30 decision itself uses the unadjusted gates.
    """
    p, first, second = _holm_order(inputs)
    r1 = gates(inputs[first], t_ic=T_IC_HOLM, t_nw=T_NW_HOLM)
    r2 = gates(inputs[second])
    tested2 = bool(r1["all_pass"])
    return {
        "p_gate_1_one_sided": {str(h): v for h, v in p.items()},
        "order": [first, second],
        "first": {"horizon": first, "tested": True, **r1},
        "second": {"horizon": second, "tested": tested2, **r2},
        "pass": {str(first): bool(r1["all_pass"]), str(second): tested2 and bool(r2["all_pass"])},
        "assigned": {str(first): r1, str(second): r2},
    }


def holm_ic(inputs: Mapping[int, GateInputs]) -> Json:
    """Holm over the two horizons for Amendment A1's IC claim (gates 1 and 4 only).

    The same order and gate-1 thresholds as ``holm``: the smaller-p horizon needs gate 1 t >= 2.24
    and gate 4; the other gate 1 t >= 2.0 and gate 4, tested only if the first passes both.
    """
    _, first, second = _holm_order(inputs)
    r1 = gates(inputs[first], t_ic=T_IC_HOLM, t_nw=T_NW_HOLM)
    r2 = gates(inputs[second])
    ok1 = r1["pass"]["1"] and r1["pass"]["4"]
    ok2 = ok1 and r2["pass"]["1"] and r2["pass"]["4"]
    return {"order": [first, second], "pass": {str(first): bool(ok1), str(second): bool(ok2)}}


def decide(primary: Json, holm_res: Json, ic_holm: Json) -> Json:
    """The outcome of HOLDOUT.md with Amendment A1.

    h = 30 is judged by its unadjusted gates; h = 15 by Holm. Pass on a horizon -> watch, holdout
    B with all four gates. Gate 1 failing on both horizons -> rejected and closed (efficiency
    finding). Gates 1 and 4 passing while gate 2 or 3 fails (h = 15: gates 1 and 4 under Holm) ->
    rejected as a stand-alone sleeve, the forecast is a forecast-layer candidate and holdout B
    tests gates 1 and 4 only. Anything else -> rejected and closed.
    """
    h15 = holm_res["assigned"]["15"]
    passed = [h for h, ok in ((30, primary["all_pass"]), (15, holm_res["pass"]["15"])) if ok]
    layer = [
        h
        for h, ok in (
            (30, primary["ic_without_money"]),
            (15, ic_holm["pass"]["15"] and not (h15["pass"]["2"] and h15["pass"]["3"])),
        )
        if ok and h not in passed
    ]
    if passed:
        return {
            "verdict": "watch",
            "stage": "L2",
            "use": "none",
            "passed_horizons": passed,
            "forecast_layer_horizons": layer,
            "reason": "gates 1-4 pass on holdout A",
            "next": "holdout B (2023-01-01..2026-11-20) once with the same code, all four gates",
        }
    if not primary["pass"]["1"] and not h15["pass"]["1"]:
        return {
            "verdict": "rejected",
            "stage": "L2",
            "use": "none",
            "passed_horizons": [],
            "forecast_layer_horizons": [],
            "reason": "gate 1 fails on both horizons: INTRA-1 is closed; the result goes to the "
            "website as the efficiency finding for intraday ZN",
            "next": "none (holdout B is not run)",
        }
    if layer:
        return {
            "verdict": "rejected",
            "stage": "L2",
            "use": "forecast-layer candidate",
            "passed_horizons": [],
            "forecast_layer_horizons": layer,
            "reason": "Amendment A1, IC without money: gates 1 and 4 pass while gate 2 or 3 "
            f"fails on h{', h'.join(str(h) for h in layer)}; rejected as a stand-alone sleeve",
            "next": "holdout B (2023-01-01..2026-11-20) once with the same code, gates 1 and 4 "
            "only; if B confirms, the frozen forecast may feed BOOK v2 netting and EXEC-1 "
            "timing (never a sleeve with its own risk); otherwise the forecast is closed",
        }
    return {
        "verdict": "rejected",
        "stage": "L2",
        "use": "none",
        "passed_horizons": [],
        "forecast_layer_horizons": [],
        "reason": f"gates failed: h30 {primary['failed']}, h15 {h15['failed']} "
        "(h15 thresholds assigned by Holm); INTRA-1 is closed",
        "next": "none (holdout B is not run)",
    }


def decide_b(primary: Json, ic_holm: Json) -> Json:
    """The outcome of holdout B (``HOLDOUT_B.md``, Amendment A1): gates 1 and 4 only.

    h = 30 confirms on its unadjusted gate 1 (IC > 0, t >= 2.0) and gate 4 (IC > 0 in at least 3
    of the 4 years 2023-2026, 2026 to 2026-11-20); h = 15 under the Holm order (``holm_ic``: the
    smaller-p horizon first at t >= 2.24, the other at 2.0 only if the first confirms). Gates 2
    and 3 are in ``primary`` and ``holm`` for the report and never decide. Confirmed on a horizon:
    verdict watch, use combination candidate (a book input for netting and timing, never a sleeve
    with its own risk). Not confirmed on either: rejected, closed.
    """
    h30 = bool(primary["pass"]["1"] and primary["pass"]["4"])
    h15 = bool(ic_holm["pass"]["15"])
    confirmed = [h for h, ok in ((30, h30), (15, h15)) if ok]
    per = {
        "30": {"confirmed": h30, "rule": "unadjusted gate 1 (t >= 2.0) and gate 4"},
        "15": {
            "confirmed": h15,
            "rule": f"Holm order {ic_holm['order']}: first at t >= {T_IC_HOLM}, second at "
            f"t >= {T_IC} only if the first confirms; gate 4",
        },
    }
    if confirmed:
        hs = ", ".join(f"h{h}" for h in confirmed)
        return {
            "verdict": "watch",
            "stage": "holdout",
            "use": "combination candidate",
            "confirmed_horizons": confirmed,
            "by_horizon": per,
            "reason": f"Amendment A1 on holdout B: gates 1 and 4 confirm on {hs}; the frozen "
            "forecast at that horizon becomes a book input",
            "next": "it may net and time the orders of admitted sleeves (BOOK v2, EXEC-1) at no "
            "added round trip, never as a sleeve with its own risk; its use is judged on the "
            "book's forward ledger",
        }
    return {
        "verdict": "rejected",
        "stage": "closed",
        "use": "none",
        "confirmed_horizons": [],
        "by_horizon": per,
        "reason": "Amendment A1 on holdout B: gates 1 and 4 do not confirm on either horizon; "
        "INTRA-1 is closed",
        "next": "publish the efficiency finding for intraday ZN with both holdouts",
    }


# ----------------------------------------------------------------------------------------------
# Reproduction of round 6 (hygiene off, development only)
# ----------------------------------------------------------------------------------------------


def _close(a: Any, b: Any, tol: float = REPRO_TOL) -> bool:
    return _fin(a) and _fin(b) and abs(float(a) - float(b)) <= tol


def reproduce_horizon(m: Any, r6: Json, h: int, rt: float) -> tuple[Json, list[str]]:
    """One horizon of the round-6 reproduction: the result and every difference found."""
    sel = np.isin(m.year, TUNE_YEARS)
    want = r6["ic"][str(h)]
    pooled: dict[str, float] = {}
    fits_by: dict[str, list[Any]] = {}
    for spec in E.SPECS:
        fits_by[spec.label] = walk_forward(m, spec, TUNE_YEARS)
        f, _ = E.assemble(m, fits_by[spec.label])
        pooled[spec.label] = E.spearman(f[sel], m.y[sel])
    bad = [
        f"h{h} {k} pooled IC {v:.7f} vs {want[k]['pooled']['ic']}"
        for k, v in pooled.items()
        if not _close(v, want[k]["pooled"]["ic"])
    ]
    choice = max(E.SPECS, key=lambda s: pooled[s.label]).label
    if choice != CHOSEN_LABEL or choice != r6["choice"][str(h)]["label"]:
        bad.append(f"h{h} chooses {choice}")
    fits = fits_by[CHOSEN_LABEL]
    f, thr = E.assemble(m, fits)
    ic: Json = {}
    for y in (*TUNE_YEARS, "pooled"):
        s = sel if y == "pooled" else m.year == y
        got, ref = E.ic_bootstrap(f[s], m.y[s], m.sess[s]), want[CHOSEN_LABEL][str(y)]
        ic[str(y)] = got
        bad += [f"h{h} {y} {k} {got[k]:.7f} vs {ref[k]}" for k in ("ic", "se", "t")
                if not _close(got[k], ref[k])]  # fmt: skip
        if (got["n"], got["sessions"]) != (ref["n"], ref["sessions"]):
            bad.append(f"h{h} {y} n or sessions differ")
    hashes = {
        str(ft.year): E.matrix_hash(
            ft.std.transform(m.x[ft.test_idx]), E.decision_utc_ns(m, ft.test_idx)
        )
        for ft in fits
    }
    if hashes != r6["matrix_hash"][str(h)]:
        bad.append(f"h{h} matrix hashes differ")
    trades = E.run_trades(f, m.y, m.sess, m.offset, thr, h=h)
    mon = E.money(trades, m, window_sessions(m, TUNE_YEARS), rt, m.y_late)
    ref_m = r6["chosen"][str(h)]["primary_rule"]
    if mon["trades"] != ref_m["trades"]:
        bad.append(f"h{h} primary trades {mon['trades']} vs {ref_m['trades']}")
    bad += [f"h{h} primary {k}" for k in ("net_per_trade_rt", "daily_net_nw_t", "long_share")
            if not _close(mon[k], ref_m[k])]  # fmt: skip
    out = {
        "pooled_ic_by_spec": pooled,
        "chosen": choice,
        "ic_chosen": ic,
        "matrix_hash_by_year": hashes,
        "primary_trades": mon["trades"],
        "primary_net_per_trade_rt": mon["net_per_trade_rt"],
        "primary_daily_net_nw_t": mon["daily_net_nw_t"],
        "primary_long_share": mon["long_share"],
    }
    return out, bad


def reproduce_round6(directory: Path) -> Json:
    """Rebuild round 6 with hygiene off and compare it with ``claude/results.json``.

    Reads sessions up to 2018-12-31 only. For each horizon: the pooled 2016-2018 IC of all eight
    specs, the choice (highest pooled IC; must be M2 300 at both), the chosen spec's IC, se and t
    by year and pooled, its primary-rule trades, net per trade, daily NW t and long share, and
    the matrix hashes of 2016-2018; also the ZN session counts per year
    (``claude/grid_counts.csv``). Raises ``ReproductionError`` listing every difference.
    """
    r6 = json.loads(ROUND6.read_text())
    prep = prepare(directory, DEV_END, TUNE_YEARS, hygiene=False, owns=("ZN",))
    base = prep.bases["ZN"]
    rt = round_trip(directory, "ZN")
    bad: list[str] = []
    grid = E.grid_counts(base)
    want = pd.read_csv(ROUND6_GRID)
    want = want.loc[want["root"] == "ZN"].reset_index(drop=True)
    cols = ["year", "sessions_total", "dropped_non_weekday", "dropped_roll", "dropped_half_day"]
    cols += ["dropped_coverage", "sessions_kept", "decisions"]
    if not grid.loc[:, cols].reset_index(drop=True).equals(want.loc[:, cols]):
        bad.append("ZN session counts per year differ from claude/grid_counts.csv")
    out: Json = {"zn_sessions_kept": len(base.dates), "horizons": {}}
    for h in E.HORIZONS:
        out["horizons"][f"h{h}"], b = reproduce_horizon(E.matrix_for(base, h), r6, h, rt)
        bad += b
        _log(f"reproduction h{h}: {len(b)} differences")
    if bad:
        err = ReproductionError("the round-6 development result is not reproduced")
        for b in bad:
            err.add_note(b)
        raise err
    out["reproduced"] = True
    out["tolerance"] = f"{REPRO_TOL:g} on numbers results.json rounds to 6 decimals; hashes exact"
    return out


# ----------------------------------------------------------------------------------------------
# Statistics of one horizon
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class HorizonResult:
    """One horizon: reported statistics, gate inputs and internal series (never written)."""

    stats: Json
    gate_inputs: GateInputs
    daily_net_rt: pd.Series  # date -> net in RT; internal
    forecast: FloatArray  # full-length forecast on the matrix rows; internal
    dates: tuple[dt.date, ...]  # the matrix's kept sessions


def evaluate_horizon(
    base: Any, h: int, years: Sequence[int], rt: float, *, tuning_too: bool
) -> HorizonResult:
    """M2 300 walk-forward forecasts of ``years`` and every statistic HOLDOUT.md names for h."""
    m = E.matrix_for(base, h)
    fits = walk_forward(m, CHOSEN, years)
    f, thr = E.assemble(m, fits)
    sel = np.isin(m.year, list(years))
    window = window_sessions(m, years)
    ic = E.ic_bootstrap(f[sel], m.y[sel], m.sess[sel])
    ic_year = {
        str(y): E.ic_bootstrap(f[m.year == y], m.y[m.year == y], m.sess[m.year == y]) for y in years
    }
    trades = E.run_trades(f, m.y, m.sess, m.offset, thr, h=h)
    primary, daily = money_rt(trades, m, window, rt, y_late=m.y_late)
    stress, _ = money_rt(trades, m, window, rt, stress=2.0, y_late=m.y_late)
    sec_thr = np.where(np.isfinite(thr), E.SECONDARY_K * rt, np.nan)
    secondary, _ = money_rt(
        E.run_trades(f, m.y, m.sess, m.offset, sec_thr, h=h), m, window, rt, y_late=m.y_late
    )
    stats: Json = {
        "label": CHOSEN_LABEL,
        "sessions": len(window),
        "decisions": int(sel.sum()),
        "ic": ic,
        "ic_by_year": ic_year,
        "ic_year_demeaned_diagnostic": E.year_demeaned_ic(f[sel], m.y[sel], m.year[sel]),
        "money_primary": primary,
        "money_stress_two_round_trips": stress,
        "money_secondary_3rt": secondary,
        "deciles": E.decile_table(f[sel], m.y[sel]),
        "forecast_sd_bp": float(np.nanstd(f[sel])),
        "thresholds_by_year_bp": {str(ft.year): ft.threshold for ft in fits},
        "train_sizes": {str(ft.year): ft.n_train for ft in fits},
        "train_last_session": {str(ft.year): ft.train_last.isoformat() for ft in fits},
        "matrix_hash_by_year": {
            str(ft.year): E.matrix_hash(
                ft.std.transform(m.x[ft.test_idx]), E.decision_utc_ns(m, ft.test_idx)
            )
            for ft in fits
        },
    }
    if tuning_too:
        tf = walk_forward(m, CHOSEN, TUNE_YEARS)
        ft_, _ = E.assemble(m, tf)
        ts = np.isin(m.year, TUNE_YEARS)
        stats["tuning_ic_with_hygiene"] = E.ic_bootstrap(ft_[ts], m.y[ts], m.sess[ts])
    gi = GateInputs(
        ic=float(ic["ic"]),
        ic_t=float(ic["t"]),
        daily_mean_rt=float(primary["daily_net_mean_rt"]),
        daily_nw_t=float(primary["daily_net_nw_t"]),
        net_per_trade_rt=float(primary["net_per_trade_rt"]),
        ic_by_year={k: float(v["ic"]) for k, v in ic_year.items()},
    )
    return HorizonResult(stats=stats, gate_inputs=gi, daily_net_rt=daily, forecast=f, dates=m.dates)


def block_f(directory: Path, end: dt.date, base: Any, years: Sequence[int], rt: float) -> Json:
    """Block F (secondary, never decides): M2 300 refitted with the two option inputs."""
    oi, iv = load_options(directory, end)
    inputs, info = E.block_f_inputs(base.dates, base.contract, base.all_sessions, oi, iv)
    del oi, iv
    out: Json = {"inputs_info": info}
    for h in E.HORIZONS:
        m = E.matrix_for(base, h)
        mf = E.add_inputs(m, inputs)
        f0, _ = E.assemble(m, walk_forward(m, CHOSEN, years))
        f1, thr1 = E.assemble(mf, walk_forward(mf, CHOSEN, years))
        sel = np.isin(m.year, list(years))
        window = window_sessions(m, years)
        mon, _ = money_rt(
            E.run_trades(f1, m.y, m.sess, m.offset, thr1, h=h), m, window, rt, y_late=m.y_late
        )
        out[f"h{h}"] = {
            "ic_with_f": E.ic_bootstrap(f1[sel], m.y[sel], m.sess[sel]),
            "ic_with_f_minus_without": E.ic_diff_bootstrap(f1[sel], f0[sel], m.y[sel], m.sess[sel]),
            "money_primary_with_f": {
                k: mon[k]
                for k in (
                    "trades",
                    "trades_per_day",
                    "gross_per_trade_rt",
                    "net_per_trade_rt",
                    "daily_net_mean_rt",
                    "daily_net_nw_t",
                )
            },
        }
    return out


def replication(base: Any, years: Sequence[int], rt: float) -> Json:
    """The frozen pipeline with ZF or ZB as the traded root (its own round trip)."""
    out: Json = {}
    for h in E.HORIZONS:
        m = E.matrix_for(base, h)
        f, thr = E.assemble(m, walk_forward(m, CHOSEN, years))
        sel = np.isin(m.year, list(years))
        window = window_sessions(m, years)
        mon, _ = money_rt(E.run_trades(f, m.y, m.sess, m.offset, thr, h=h), m, window, rt)
        out[f"h{h}"] = {
            "ic": E.ic_bootstrap(f[sel], m.y[sel], m.sess[sel]),
            "ic_by_year": {str(y): E.spearman(f[m.year == y], m.y[m.year == y]) for y in years},
            "money_primary_own_rt": {
                k: mon[k]
                for k in (
                    "trades",
                    "trades_per_day",
                    "gross_per_trade_rt",
                    "net_per_trade_rt",
                    "daily_net_mean_rt",
                    "daily_net_nw_t",
                    "hit_rate_net",
                )
            },
        }
    return out


# ----------------------------------------------------------------------------------------------
# Correlation with the book streams
# ----------------------------------------------------------------------------------------------


def _pearson(a: FloatArray, b: FloatArray) -> float:
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def stream_correlation(daily: pd.Series, streams: pd.DataFrame, sleeve: str) -> Json:
    """Correlation of INTRA-1's daily net P&L with one book stream's daily net P&L.

    ``daily`` holds every kept INTRA-1 session of the window (no trade = 0). Three readings over
    the sessions both have: all of them, the sleeve's active days, and INTRA-1's trading days.
    """
    s = streams.loc[streams["sleeve"] == sleeve]
    if s.empty:
        msg = f"stream {sleeve!r} not found"
        raise ValueError(msg)
    idx = pd.Index(pd.to_datetime(s["session_date"].astype(str)).dt.date)
    if not idx.is_unique:
        msg = f"stream {sleeve!r}: duplicate sessions"
        raise ValueError(msg)
    x_all = pd.Series(s["net_bp"].to_numpy(dtype=np.float64), index=idx)
    act_all = pd.Series(s["active"].to_numpy(dtype=bool), index=idx)
    common = daily.index.intersection(idx)
    x = x_all.loc[common].to_numpy(dtype=np.float64)
    active = act_all.loc[common].to_numpy(dtype=bool)
    y = daily.loc[common].to_numpy(dtype=np.float64)
    traded = y != 0
    return {
        "stream": sleeve,
        "intra1_sessions": len(daily),
        "common_sessions": len(common),
        "sleeve_active_days": int(active.sum()),
        "intra1_trading_days": int(traded.sum()),
        "days_both_traded": int((active & traded).sum()),
        "corr_common_sessions": _pearson(x, y),
        "corr_sleeve_active_days": _pearson(x[active], y[active]),
        "corr_intra1_trading_days": _pearson(x[traded], y[traded]),
    }


# ----------------------------------------------------------------------------------------------
# The Codex build as a check (imported unchanged; its window and file name adapted)
# ----------------------------------------------------------------------------------------------


def grid_rows(
    order: Sequence[dt.date], days: Sequence[dt.date], width: int
) -> npt.NDArray[np.int64]:
    """Row indices of ``days`` in a session-major matrix with ``width`` rows per session."""
    pos = {d: i for i, d in enumerate(order)}
    if not days:
        return np.array([], dtype=np.int64)
    return np.concatenate([np.arange(pos[d] * width, (pos[d] + 1) * width) for d in days])


@contextmanager
def codex_window(mod: Any, end: dt.date, years: Sequence[int]) -> Iterator[None]:
    """Set the Codex module's last session ``END`` and scored years ``YEARS`` for the run only."""
    saved = mod.END, mod.YEARS
    mod.END, mod.YEARS = end, tuple(years)
    try:
        yield
    finally:
        mod.END, mod.YEARS = saved


def codex_adapter(directory: Path, target: Path) -> Path:
    """A directory Codex's loaders can read (symbolic links only).

    It holds the extract's rolls, bars, BLS, FOMC and Fed operation calendars, and the auction
    calendar under the file name Codex's ``load_calendar`` expects.
    """
    (target / "rolls.parquet").symlink_to(directory / "rolls.parquet")
    (target / "bars_1m").symlink_to(directory / "bars_1m", target_is_directory=True)
    cal = target / "calendars"
    cal.mkdir()
    for name in ("us_bls_0830.csv", "fomc_events.csv", "fed_tsy_ops.csv"):
        (cal / name).symlink_to(directory / "calendars" / name)
    (cal / CODEX_ADAPTED_AUCTIONS).symlink_to(auction_file(directory))
    return target


def codex_check(
    directory: Path,
    end: dt.date,
    years: Sequence[int],
    half_days: Mapping[dt.date, str],
    claude: Mapping[int, HorizonResult],
) -> Json:
    """IC per horizon of the Codex build on the same extract and years (a check only).

    Codex's pipeline runs unchanged from its loaders to its walk-forward with M2 300; this adds
    hygiene 1 (weekend roll rows removed) and hygiene 2 (sessions on the fixed list removed from
    Codex's grid after its own screen). Codex counts ``days_to_me`` from its own sessions and
    excludes FRN Fed operations (Claude's engine keeps them); both are reported as they fall.
    """
    cx = _load("intra1_codex_build_for_holdout", CODEX_PATH)
    out: Json = {"source": "codex/intra1.py", "commit": CODEX_COMMIT}
    spec = cx.Spec(model="M2", value=300)
    with codex_window(cx, end, years), TemporaryDirectory(prefix="intra1-codex-") as tmp:
        adapter = codex_adapter(directory, Path(tmp))
        schedule = {
            r: s.loc[[d.weekday() < 5 for d in s.index]] for r, s in cx.load_rolls(adapter).items()
        }
        tapes = {
            r: cx.load_tape(adapter, r, schedule[r]) for r in (*cx.TREASURIES, *cx.CROSS_ASSETS)
        }
        calendar = cx.load_calendar(adapter)
        grid = cx.make_grid("ZN", tapes["ZN"], schedule["ZN"])
        keep = np.array([d not in half_days for d in grid.dates], dtype=bool)
        dates = tuple(d for d, k in zip(grid.dates, keep, strict=True) if k)
        out["sessions_removed_by_fixed_list_after_codex_screen"] = int((~keep).sum())
        grid = replace(
            grid, dates=dates, times=cx._local_times(dates, cx.DECISIONS), prices=grid.prices[keep]
        )
        out["sessions_kept"] = len(dates)
        panels = cx.build_panels(tapes, grid, calendar)
        del tapes
        with threadpool_limits(limits=FIT_THREADS):
            for h, panel in sorted(panels.items()):
                size = panel.target_bp.size
                folds = [cx.annual_fold(panel, y) for y in years]
                fc, _ = cx.chosen_forecast(folds, spec, size)
                scores = cx.score_ic(panel, fc.bp[:, None])[0]
                mine = claude[h]
                have = set(mine.dates)
                common = [d for d in dates if d in have and d.year in years]
                ci = grid_rows(mine.dates, common, E.NGRID)
                xi = grid_rows(dates, common, cx.N_SLOTS)
                a, b = mine.forecast[ci], fc.bp[xi]
                ok = np.isfinite(a) & np.isfinite(b)
                pred = {d for d in dates if d.year in years}
                own = {d for d in mine.dates if d.year in years}
                out[f"h{h}"] = {
                    "ic": scores["pooled"]["ic"],
                    "ic_t": scores["pooled"]["bootstrap_t"],
                    "n": scores["pooled"]["n"],
                    "ic_by_year": {str(y): scores[str(y)]["ic"] for y in years},
                    "sessions_common_with_claude": len(common),
                    "sessions_only_codex": len(pred - own),
                    "sessions_only_claude": len(own - pred),
                    "forecast_corr_common": _pearson(a[ok], b[ok]),
                    "forecast_max_abs_diff_bp_common": float(np.max(np.abs(a[ok] - b[ok])))
                    if ok.any()
                    else math.nan,
                    "rows_forecast_differs_1e9": int((np.abs(a[ok] - b[ok]) > 1e-9).sum()),
                }
    return out


# ----------------------------------------------------------------------------------------------
# The run
# ----------------------------------------------------------------------------------------------


def reported(name: str, fn: Callable[[], Json]) -> Json:
    """A reported-only item; its failure is recorded in the result instead of losing the run.

    The decision is computed before any of these items. An exception here is written as
    ``{"error": ...}`` (type and the first 300 characters of the message) and logged.
    """
    try:
        return fn()
    except Exception as exc:  # recorded in results.json, never silent
        _log(f"{name} failed: {type(exc).__name__}")
        return {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}


def check_manifest(directory: Path, *, holdout: bool, which: str = "A") -> Json:
    """The extract's manifest; a holdout extract must match its plan's span and window."""
    manifest: Json = json.loads((directory / "MANIFEST.json").read_text())
    study, span, key, dates, plan = {
        "A": ("INTRA-1 holdout A", SPAN, "holdout", HOLDOUT_DATES, "HOLDOUT.md"),
        "B": ("INTRA-1 holdout B", SPAN_B, "holdout_b", HOLDOUT_B_DATES, "HOLDOUT_B.md"),
    }[which]
    if holdout and (
        manifest.get("study") != study
        or manifest.get("span") != span
        or manifest.get("windows", {}).get(key) != dates
    ):
        msg = f"{directory} is not the INTRA-1 holdout {which} extract of {plan}"
        raise ValueError(msg)
    return manifest


def run(
    directory: Path,
    end: dt.date = HOLDOUT_END,
    years: Sequence[int] = HOLDOUT_YEARS,
    *,
    holdout_confirmed: bool = False,
    codex: bool = True,
    streams: Path | None = None,
    which: str = "A",
) -> Json:
    """Reproduce round 6, then the decision and every reported item for ``years`` (no file written).

    ``--dev-check`` calls this on the development extract for 2016-2018. Any year from 2019, an
    end from 2019-01-01 or the holdout extract is refused unless ``holdout_confirmed`` (set only
    by ``main`` after its guards). The round-6 reproduction runs first and reads sessions up to
    2018-12-31 only; nothing later is read unless it passes. ``streams`` (the BOOK daily streams)
    adds the stream correlations. ``which`` = "B" checks the extract against ``HOLDOUT_B.md`` and
    decides by ``decide_b`` (gates 1 and 4 only); "A" is holdout A as it ran.
    """
    if not holdout_confirmed and (
        end >= HOLDOUT_START
        or max(years) >= HOLDOUT_START.year
        or directory.resolve() in {EXTRACT.resolve(), EXTRACT_B.resolve()}
    ):
        msg = f"the holdout runs only through main() with {RUN_FLAG}"
        raise PermissionError(msg)
    if max(years) > end.year or min(years) <= START.year:
        msg = f"predicted years {years} do not fit the span {START}..{end}"
        raise ValueError(msg)
    if which == "B" and (end != HOLDOUT_B_END or tuple(years) != HOLDOUT_B_YEARS):
        msg = f"holdout B is {HOLDOUT_B_YEARS} to {HOLDOUT_B_END}, not {years} to {end}"
        raise ValueError(msg)
    manifest = check_manifest(directory, holdout=holdout_confirmed, which=which)
    _log("round-6 reproduction (hygiene off, sessions to 2018-12-31)")
    reproduction = reproduce_round6(directory)  # raises before any later row is read
    _log(f"reproduced; inputs with hygiene to {end}")
    prep = prepare(directory, end, years, hygiene=True)
    rts = {r: round_trip(directory, r) for r in OWN_ROOTS}
    tuning_too = tuple(years) != TUNE_YEARS
    zn = prep.bases["ZN"]
    horizons = {
        h: evaluate_horizon(zn, h, years, rts["ZN"], tuning_too=tuning_too) for h in E.HORIZONS
    }
    _log("ZN horizons done")
    gi = {h: r.gate_inputs for h, r in horizons.items()}
    primary = gates(gi[PRIMARY_H])
    holm_res = holm(gi)
    ic_holm = holm_ic(gi)
    out: Json = {
        "window": {"predicted_years": list(years), "fit_from": START.isoformat(), "end": str(end)},
        "model": CHOSEN_LABEL,
        "money_unit": "multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); "
        "ZF and ZB replication in their own round trips",
        "decision": decide_b(primary, ic_holm)
        if which == "B"
        else decide(primary, holm_res, ic_holm),
        "gates_h30_primary": primary,
        "holm": holm_res,
        "holm_ic_a1": ic_holm,
        "reproduction_round6": reproduction,
        "manifest_counts": {k: v for k, v in manifest.get("counts", {}).items() if k != "options"},
        "hygiene": {
            "weekend_roll_rows_removed": dict(prep.weekend_rows_removed),
            "half_days": half_day_counts(prep.engine_reasons_zn, prep.half_days_fixed, years),
            "days_to_me_differences": {
                "all_years": len(prep.days_to_me_diff),
                "predicted_years": [d for d in prep.days_to_me_diff if int(d["date"][:4]) in years],
            },
        },
        "zn_session_counts": E.grid_counts(zn).to_dict("records"),
        "horizons": {f"h{h}": r.stats for h, r in sorted(horizons.items())},
        "block_f": reported("block F", lambda: block_f(directory, end, zn, years, rts["ZN"])),
        "replication": {
            r: reported(f"replication {r}", lambda r=r: replication(prep.bases[r], years, rts[r]))
            for r in ("ZF", "ZB")
        },
    }
    _log("block F and replication done")
    if streams is not None:
        sdf = pd.read_parquet(streams)
        out["book_stream_correlation"] = {
            f"h{h}": {
                s: reported(
                    f"stream {s}", lambda s=s, r=r: stream_correlation(r.daily_net_rt, sdf, s)
                )
                for s in SLEEVES
            }
            for h, r in sorted(horizons.items())
        }
    if codex:
        out["codex_check"] = reported(
            "Codex check",
            lambda: codex_check(directory, end, years, prep.half_days_fixed, horizons),
        )
        _log("Codex check done")
    cleaned: Json = clean(out)
    return cleaned


# ----------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------


def clean(obj: Any) -> Any:
    """JSON-ready copy: dates as ISO text, numpy scalars as Python, NaN as None."""
    if isinstance(obj, Mapping):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    return _scalar(obj)


def _scalar(obj: Any) -> str | int | float | bool | None:
    out: str | int | float | bool | None
    match obj:
        case None | str() | bool():
            out = obj
        case np.bool_():
            out = bool(obj)
        case int() | np.integer():
            out = int(obj)
        case float() | np.floating():
            v = float(obj)
            out = v if math.isfinite(v) else None
        case dt.date():
            out = obj.isoformat()
        case _:
            msg = f"not JSON-ready: {type(obj).__name__}"
            raise TypeError(msg)
    return out


def cost_leaks(obj: Any, path: str = "") -> list[str]:
    """Paths of numeric leaves whose key names a cost or a USD amount (must be empty)."""
    if isinstance(obj, Mapping):
        return [p for k, v in obj.items() for p in cost_leaks(v, f"{path}/{k}")]
    if isinstance(obj, list):
        return [p for i, v in enumerate(obj) for p in cost_leaks(v, f"{path}[{i}]")]
    leaf = path.rsplit("/", 1)[-1]
    is_num = isinstance(obj, int | float) and not isinstance(obj, bool)
    return [path] if is_num and COST_KEY.search(leaf) else []


def _f(x: Any, nd: int = 3) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    if isinstance(x, bool):
        return "pass" if x else "fail"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def _gate_row(name: str, g: Json) -> str:
    v = g["values"]
    return (
        f"| {name} | {_f(v['gate_1']['ic'], 4)} (t {_f(v['gate_1']['t'], 2)}; needs "
        f"{g['thresholds']['gate_1_ic_t']:g}) {_f(g['pass']['1'])} | "
        f"{_f(v['gate_2']['daily_net_mean_rt'])} (NW t {_f(v['gate_2']['nw_t'], 2)}; needs "
        f"{g['thresholds']['gate_2_nw_t']:g}) {_f(g['pass']['2'])} | "
        f"{_f(v['gate_3']['net_per_trade_rt'], 2)} {_f(g['pass']['3'])} | "
        f"{v['gate_4']['years_ic_positive']} of 4 {_f(g['pass']['4'])} |"
    )


MONEY_HEAD: Final = [
    "| rule | trades | trades/day | hit (gross) | gross/trade | net/trade | daily net mean | NW t "
    "| best day | worst day | mean without 5 best days | one bar later net/trade |",
    "|---|---|---|---|---|---|---|---|---|---|---|---|",
]


def _money_row(name: str, m: Json) -> str:
    return (
        f"| {name} | {m['trades']} | {_f(m['trades_per_day'], 2)} | {_f(m['hit_rate_gross'])} | "
        f"{_f(m['gross_per_trade_rt'], 2)} | {_f(m['net_per_trade_rt'], 2)} | "
        f"{_f(m['daily_net_mean_rt'])} | {_f(m['daily_net_nw_t'], 2)} | "
        f"{_f(m['best_day']['net_rt'], 1)} | {_f(m['worst_day']['net_rt'], 1)} | "
        f"{_f(m['daily_net_mean_without_best5_rt'])} | "
        f"{_f(m.get('one_bar_later', {}).get('net_per_trade_rt'), 2)} |"
    )


def _decision_lines_a(res: Json) -> list[str]:
    """Title and decision of holdout A (as it ran)."""
    d = res["decision"]
    lines = [
        "# INTRA-1 holdout A (2019-2022), run once",
        "",
        f"Run {res.get('run_at_utc', '')} at commit `{res.get('git_head', '')}` by "
        "`holdout_intra1.py` (plan `HOLDOUT.md`, engine `claude/intra1.py` unchanged; model "
        f"{res['model']} at both horizons). Money in multiples of the desk-v1 ZN round trip at "
        "USD 3k DV01 per order (RT); the cost itself is not written. Signs: a forecast > 0 "
        "predicts a price rise (long ZN).",
        "",
        "## Decision",
        "",
        f"**{d['verdict']}** (stage {d['stage']}, use {d['use']}): {d['reason']}. "
        f"Next: {d['next']}.",
        "",
        "| horizon (thresholds) | gate 1 IC | gate 2 daily net (RT) | gate 3 net/trade (RT) "
        "| gate 4 years IC > 0 |",
        "|---|---|---|---|---|",
        _gate_row("h30 primary", res["gates_h30_primary"]),
    ]
    hol = res["holm"]
    for key in ("first", "second"):
        g = hol[key]
        tested = "" if g["tested"] else ", not tested (first failed)"
        lines.append(_gate_row(f"h{g['horizon']} Holm {key}{tested}", g))
    lines += [
        "",
        "Holm: one-sided gate-1 p "
        + ", ".join(f"h{h} {_f(p, 4)}" for h, p in hol["p_gate_1_one_sided"].items())
        + f"; order h{hol['order'][0]} then h{hol['order'][1]}; pass "
        + ", ".join(f"h{h} {_f(v)}" for h, v in hol["pass"].items())
        + ". Amendment A1 (gates 1 and 4 under the same Holm order): "
        + ", ".join(f"h{h} {_f(v)}" for h, v in res["holm_ic_a1"]["pass"].items())
        + ". The h30 decision uses the primary row (unadjusted thresholds); h15 uses Holm.",
        "",
    ]
    return lines


def _ic_gate_row(name: str, g: Json, confirmed: bool, *, tested: bool = True) -> str:
    """Gates 1 and 4 of one horizon (holdout B), with the IC of each year."""
    v = g["values"]
    years = v["gate_4"]["ic_by_year"]
    by_year = ", ".join(f"{y} {_f(x, 4)}" for y, x in years.items())
    gate1 = (
        f"{_f(v['gate_1']['ic'], 4)} (t {_f(v['gate_1']['t'], 2)}; needs "
        f"{g['thresholds']['gate_1_ic_t']:g}) {_f(g['pass']['1'])}"
    )
    gate4 = f"{v['gate_4']['years_ic_positive']} of {len(years)} ({by_year}) {_f(g['pass']['4'])}"
    verdict = "confirmed" if confirmed else ("not confirmed" if tested else "not tested")
    return f"| {name} | {gate1} | {gate4} | {verdict} |"


def _decision_lines_b(res: Json) -> list[str]:
    """Title and decision of holdout B: gates 1 and 4 decide; gates 2 and 3 are reported."""
    d = res["decision"]
    hol = res["holm"]
    a1 = res["holm_ic_a1"]
    first, second = a1["order"]
    lines = [
        "# INTRA-1 holdout B (2023-01-01..2026-11-20), run once",
        "",
        f"Run {res.get('run_at_utc', '')} at commit `{res.get('git_head', '')}` by "
        "`holdout_intra1.py` (plan `HOLDOUT_B.md` with `HOLDOUT.md`, engine `claude/intra1.py` "
        f"unchanged; model {res['model']} at both horizons, fitted each January on every kept "
        "session from 2010-06-07). 2026 runs to 2026-11-20. Money in multiples of the desk-v1 ZN "
        "round trip at USD 3k DV01 per order (RT); the cost itself is not written. Signs: a "
        "forecast > 0 predicts a price rise (long ZN).",
        "",
        "## Decision (Amendment A1: gates 1 and 4 only)",
        "",
        f"**{d['verdict']}** (stage {d['stage']}, use {d['use']}): {d['reason']}. "
        f"Next: {d['next']}.",
        "",
        "| horizon (thresholds) | gate 1 IC | gate 4 years IC > 0 (IC by year) | decision |",
        "|---|---|---|---|",
        _ic_gate_row(
            "h30 primary (unadjusted)", res["gates_h30_primary"], d["by_horizon"]["30"]["confirmed"]
        ),
    ]
    h15_first = first == 15
    tested15 = h15_first or bool(a1["pass"][str(first)])
    lines += [
        _ic_gate_row(
            f"h15 Holm {'first' if h15_first else 'second'}",
            hol["assigned"]["15"],
            d["by_horizon"]["15"]["confirmed"],
            tested=tested15,
        ),
        "",
        "Holm order (smaller one-sided gate-1 p first): "
        + ", ".join(f"h{h} p {_f(p, 4)}" for h, p in hol["p_gate_1_one_sided"].items())
        + f"; h{first} first at t >= {T_IC_HOLM:g}, h{second} at t >= {T_IC:g} only if the "
        "first confirms. Gates 1 and 4 under that order: "
        + ", ".join(f"h{h} {_f(v)}" for h, v in a1["pass"].items())
        + ". The h30 decision uses its own unadjusted gate 1 (t >= 2.0).",
        "",
        "### Gates 2 and 3 (reported only; they never decide on holdout B)",
        "",
        "| horizon (thresholds) | gate 1 IC | gate 2 daily net (RT) | gate 3 net/trade (RT) "
        "| gate 4 years IC > 0 |",
        "|---|---|---|---|---|",
        _gate_row("h30 primary", res["gates_h30_primary"]),
        _gate_row(f"h15 Holm {'first' if h15_first else 'second'}", hol["assigned"]["15"]),
        "",
    ]
    return lines


def report_md(res: Json, which: str = "A") -> str:
    """REPORT.md from the results (every number comes from ``results.json``)."""
    hz = res["horizons"]
    hy = res["hygiene"]
    hd = hy["half_days"]["predicted_years"]
    lines = _decision_lines_b(res) if which == "B" else _decision_lines_a(res)
    lines += [
        "## Reproduction of round 6 (hygiene off, development only, before any holdout row)",
        "",
        "| h | chosen | pooled IC 2016-18 (t) | matrix hashes 2016-18 |",
        "|---|---|---|---|",
    ]
    for h, r in res["reproduction_round6"]["horizons"].items():
        p = r["ic_chosen"]["pooled"]
        lines.append(
            f"| {h[1:]} | {r['chosen']} | {_f(p['ic'], 4)} ({_f(p['t'], 2)}) | equal to "
            "`claude/results.json` |"
        )
    lines += [
        "",
        "## Sessions and hygiene",
        "",
        "Weekend rows removed from rolls: "
        + (", ".join(f"{k} {v}" for k, v in hy["weekend_roll_rows_removed"].items()) or "none")
        + f". Half days in the predicted years: {hd['dropped_half_day_total']} ZN sessions "
        f"dropped (fixed list only {hd['fixed_list_only']}, engine rule only "
        f"{hd['engine_rule_only']}, both {hd['both_rules']}); list-only dates: "
        + (", ".join(hd["fixed_list_only_dates"]) or "none")
        + ". `days_to_me` (roll table against extract) differs on "
        f"{len(hy['days_to_me_differences']['predicted_years'])} kept sessions of the predicted "
        f"years ({hy['days_to_me_differences']['all_years']} in all years).",
        "",
        "| year | sessions | roll | half day | coverage | kept |",
        "|---|---|---|---|---|---|",
        *(
            f"| {r['year']} | {r['sessions_total']} | {r['dropped_roll']} | "
            f"{r['dropped_half_day']} | {r['dropped_coverage']} | {r['sessions_kept']} |"
            for r in res["zn_session_counts"]
            if r["year"] in res["window"]["predicted_years"]
        ),
        "",
    ]
    for h in ("h30", "h15"):
        o = hz[h]
        ic = o["ic"]
        lines += [
            f"## Horizon {h[1:]} minutes, reported beside the decision",
            "",
            f"IC {_f(ic['ic'], 4)} (se {_f(ic['se'], 4)}, t {_f(ic['t'], 2)}, n {ic['n']}, "
            f"sessions {ic['sessions']}); by year "
            + ", ".join(
                f"{y} {_f(v['ic'], 4)} (t {_f(v['t'], 2)})" for y, v in o["ic_by_year"].items()
            )
            + f"; year-demeaned (diagnostic) {_f(o['ic_year_demeaned_diagnostic'], 4)}."
            + (
                f" Tuning IC 2016-2018 with hygiene {_f(o['tuning_ic_with_hygiene']['ic'], 4)} "
                f"(t {_f(o['tuning_ic_with_hygiene']['t'], 2)})."
                if "tuning_ic_with_hygiene" in o
                else ""
            ),
            "",
            *MONEY_HEAD,
            _money_row("primary", o["money_primary"]),
            _money_row("stress (two round trips)", o["money_stress_two_round_trips"]),
            _money_row("secondary abs(f) >= 3 RT", o["money_secondary_3rt"]),
            "",
        ]
        mp = o["money_primary"]
        lines += [
            f"Primary rule: {_f(mp['orders_per_day'], 2)} orders a day at USD 3k DV01; long "
            f"share {_f(mp['long_share'], 2)}; correlation of daily P&L with ZN's own daily "
            f"return {_f(mp['corr_daily_pnl_own_daily_return'])}; hit rate net "
            f"{_f(mp['hit_rate_net'])}; worst day {mp['worst_day']['date']}, best day "
            f"{mp['best_day']['date']}.",
            "",
            "| year | trades | net/trade | daily net mean | NW t |",
            "|---|---|---|---|---|",
            *(
                f"| {b['year']} | {b['trades']} | {_f(b['net_per_trade_rt'], 2)} | "
                f"{_f(b['daily_net_mean_rt'])} | {_f(b['daily_net_nw_t'], 2)} |"
                for b in mp.get("by_year", [])
            ),
            "",
            "| hour NY | trades | gross/trade | net sum |",
            "|---|---|---|---|",
            *(
                f"| {b['hour_ny']} | {b['trades']} | {_f(b['gross_per_trade_rt'], 2)} | "
                f"{_f(b['net_sum_rt'], 1)} |"
                for b in mp.get("by_hour", [])
            ),
            "",
            "| decile | n | forecast mean bp | realised mean bp (t) |",
            "|---|---|---|---|",
            *(
                f"| {q['decile']} | {q['n']} | {_f(q['forecast_mean_bp'], 4)} | "
                f"{_f(q['realised_mean_bp'], 4)} ({_f(q['realised_t'], 2)}) |"
                for q in o["deciles"]
            ),
            "",
        ]
    bf = res["block_f"]
    lines += [
        "## Block F (options; secondary, never decides)",
        "",
        "| h | IC with F (t) | IC with F less without (t) | net/trade with F | daily NW t |",
        "|---|---|---|---|---|",
    ]
    for h in ("h30", "h15"):
        x = bf[h]
        lines.append(
            f"| {h[1:]} | {_f(x['ic_with_f']['ic'], 4)} ({_f(x['ic_with_f']['t'], 2)}) | "
            f"{_f(x['ic_with_f_minus_without']['diff'], 4)} "
            f"({_f(x['ic_with_f_minus_without']['t'], 2)}) | "
            f"{_f(x['money_primary_with_f']['net_per_trade_rt'], 2)} | "
            f"{_f(x['money_primary_with_f']['daily_net_nw_t'], 2)} |"
        )
    lines += [
        "",
        "## Replication on ZF and ZB (frozen pipeline; own round trips; never decides)",
        "",
        "| root | h | IC (t) | IC by year | trades | net/trade | daily net mean | NW t |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r, rr in res["replication"].items():
        for h, x in rr.items():
            m = x["money_primary_own_rt"]
            lines.append(
                f"| {r} | {h[1:]} | {_f(x['ic']['ic'], 4)} ({_f(x['ic']['t'], 2)}) | "
                + " / ".join(_f(v, 4) for v in x["ic_by_year"].values())
                + f" | {m['trades']} | {_f(m['net_per_trade_rt'], 2)} | "
                f"{_f(m['daily_net_mean_rt'])} | {_f(m['daily_net_nw_t'], 2)} |"
            )
    if "book_stream_correlation" in res:
        lines += [
            "",
            "## Correlation of daily net P&L with the book streams",
            "",
            "| h | stream | common sessions | both traded | all common | stream active days "
            "| INTRA-1 trading days |",
            "|---|---|---|---|---|---|---|",
        ]
        for h, per in res["book_stream_correlation"].items():
            for name, s in per.items():
                lines.append(
                    f"| {h[1:]} | {name} | {s['common_sessions']} | {s['days_both_traded']} | "
                    f"{_f(s['corr_common_sessions'])} | {_f(s['corr_sleeve_active_days'])} | "
                    f"{_f(s['corr_intra1_trading_days'])} |"
                )
    if "codex_check" in res:
        cx = res["codex_check"]
        lines += [
            "",
            "## Codex build on the same extract (a check only; never deciding)",
            "",
            f"Codex kept {cx['sessions_kept']} ZN sessions (the fixed half-day list removed "
            f"{cx['sessions_removed_by_fixed_list_after_codex_screen']} after its own screen).",
            "",
            "| h | IC (t) | Claude IC | common sessions | only Codex | only Claude | forecast "
            "correlation | max abs difference (bp) |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for h in ("h30", "h15"):
            x = cx[h]
            lines.append(
                f"| {h[1:]} | {_f(x['ic'], 4)} ({_f(x['ic_t'], 2)}) | "
                f"{_f(hz[h]['ic']['ic'], 4)} | {x['sessions_common_with_claude']} | "
                f"{x['sessions_only_codex']} | {x['sessions_only_claude']} | "
                f"{_f(x['forecast_corr_common'], 6)} | "
                f"{_f(x['forecast_max_abs_diff_bp_common'], 6)} |"
            )
    lines += [
        "",
        "## Provenance",
        "",
        *(f"- `{k}` SHA-256 `{v}`" for k, v in res.get("sha256", {}).items()),
        "",
    ]
    return "\n".join(lines)


# ----------------------------------------------------------------------------------------------
# Guards, provenance, main
# ----------------------------------------------------------------------------------------------


def refusal(argv: Sequence[str], out: Path) -> str | None:
    """Why the run must not start (None when it may)."""
    if RUN_FLAG not in argv:
        return f"refusing: the holdout runs once, only with {RUN_FLAG}"
    if DEV_FLAG in argv:
        return f"refusing: {DEV_FLAG} and {RUN_FLAG} do not go together"
    for name in ("results.json", "REPORT.md"):
        if (out / name).exists():
            return f"refusing: {name} exists; INTRA-1 holdout A has already run"
    return None


def refusal_b(argv: Sequence[str], out: Path, out_a: Path) -> str | None:
    """Why holdout B must not start (None when it may).

    Needs ``--run-holdout-b-once`` alone, no holdout B result yet, and holdout A's result with
    Amendment A1's outcome (``HOLDOUT_B.md`` is written for that case only).
    """
    if RUN_B_FLAG not in argv:
        return f"refusing: holdout B runs once, only with {RUN_B_FLAG}"
    if others := [f for f in (RUN_FLAG, DEV_FLAG, REPRO_B_FLAG) if f in argv]:
        return f"refusing: {RUN_B_FLAG} does not go together with {', '.join(others)}"
    for name in ("results.json", "REPORT.md"):
        if (out / name).exists():
            return f"refusing: {name} exists; INTRA-1 holdout B has already run"
    a = out_a / "results.json"
    if not a.is_file():
        return "refusing: holdout A has not run (holdout_a/results.json is missing)"
    use = json.loads(a.read_text()).get("decision", {}).get("use")
    if use != A_USE:
        return f"refusing: holdout A's outcome is use {use!r}, not {A_USE!r} (Amendment A1)"
    return None


def git(*args: str) -> str:
    """Output of a read-only git command at the repository root."""
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def uncommitted(paths: Sequence[str] = COMMITTED) -> str | None:
    """Why the plan and code are not exactly HEAD's, or the frozen builds changed (None if ok)."""
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", *paths)
    if dirty:
        return f"refusing: commit the plan and code first:\n{dirty}"
    tracked = set(git("ls-files", "--", *paths).splitlines())
    if missing := [p for p in paths if p not in tracked]:
        return f"refusing: not committed: {missing}"
    for path, commit in FROZEN.items():
        if git("diff", "--name-only", commit, "HEAD", "--", path):
            return f"refusing: {path} changed since its frozen commit {commit}"
    return None


def missing_inputs(extract: Path, streams: Path, ref: Path) -> str | None:
    """Why the inputs of the run are not all present (None when they are)."""
    need = [extract / "MANIFEST.json", extract / "desk_cost.toml", streams, ref]
    if missing := [str(p) for p in need if not p.is_file()]:
        return f"refusing: missing inputs {missing}"
    return None


def sha256(path: Path) -> str:
    """SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def versions() -> dict[str, str]:
    """Versions of the numerical packages the result depends on."""
    return {
        "python": sys.version.split()[0],
        **{
            m: str(getattr(importlib.import_module(m), "__version__", "?"))
            for m in ("numpy", "pandas", "scipy", "sklearn")
        },
    }


def dev_check(*, codex: bool) -> Json:
    """The development check: round-6 reproduction and the hygiene-on 2016-2018 walk-forward.

    Reads the development extract only (sessions to 2018-12-31) and writes nothing.
    """
    res = run(DEV_EXTRACT, DEV_END, TUNE_YEARS, codex=codex)
    if leaks := cost_leaks(res):
        msg = f"cost fields in the development check: {leaks}"
        raise ValueError(msg)
    return res


def reproduce_on_b_extract() -> Json:
    """The round-6 reproduction on the holdout B extract (sessions to 2018-12-31 only).

    Checks the B extract's manifest, then rebuilds round 6 from it with hygiene off; reads no
    session after 2018-12-31 and writes nothing. Raises ``ReproductionError`` on any difference.
    """
    manifest = check_manifest(EXTRACT_B, holdout=True, which="B")
    res = clean(reproduce_round6(EXTRACT_B))
    if leaks := cost_leaks(res):
        msg = f"cost fields in the reproduction: {leaks}"
        raise ValueError(msg)
    return {"extract": manifest["study"], "span": manifest["span"], "reproduction": res}


def header(which: str, extract: Path) -> Json:
    """Provenance of a holdout run: commit, frozen commits, SHA-256s and versions."""
    plan_b = {"HOLDOUT_B.md": PLAN_B, "holdout_a/results.json": OUT / "results.json"}
    if which != "B":
        plan_b = {}
    files = {
        "holdout_intra1.py": Path(__file__).resolve(),
        "claude/intra1.py": ENGINE_PATH,
        "HOLDOUT.md": PLAN,
        **plan_b,
        "README.md": README,
        "codex/intra1.py": CODEX_PATH,
        "claude/results.json": ROUND6,
        "scripts/study_extract_intra1_holdout.py": EXTRACT_SCRIPT,
        "extract MANIFEST.json": extract / "MANIFEST.json",
        "ref rolls_volume.parquet": REF_ROLLS,
        "book daily_streams.parquet": BOOK_STREAMS,
    }
    return {
        "study": "INTRA-1",
        "run": "holdout A, run once (HOLDOUT.md)"
        if which == "A"
        else "holdout B, run once (HOLDOUT_B.md, Amendment A1: gates 1 and 4 decide)",
        "run_at_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_head": git("rev-parse", "HEAD"),
        "frozen_commits": {"engine": ENGINE_COMMIT, "codex": CODEX_COMMIT},
        "sha256": {k: sha256(v) for k, v in files.items()},
        "versions": versions(),
        "cost_id": "desk-v1",
        "decision_size": "USD 3k DV01 per order, two orders a trade",
    }


def write_once(out: Path, res: Json, which: str) -> None:
    """Write results.json and REPORT.md, each created exclusively (never overwritten)."""
    text = json.dumps(res, indent=1, allow_nan=False) + "\n"
    report = report_md(res) if which == "A" else report_md(res, "B")
    out.mkdir(parents=True, exist_ok=True)
    with (out / "results.json").open("x", encoding="utf-8") as fh:
        fh.write(text)
    with (out / "REPORT.md").open("x", encoding="utf-8") as fh:
        fh.write(report)


def main_b(args: Sequence[str]) -> int:
    """Run holdout B once and write ``holdout_b/results.json`` and ``holdout_b/REPORT.md``."""
    why = refusal_b(args, OUT_B, OUT)
    if why:
        print(why, file=sys.stderr)
        return 2
    why = uncommitted(COMMITTED_B)
    if why:
        print(why, file=sys.stderr)
        return 3
    why = missing_inputs(EXTRACT_B, BOOK_STREAMS, REF_ROLLS)
    if why:
        print(why, file=sys.stderr)
        return 4
    res = header("B", EXTRACT_B)
    res |= run(
        EXTRACT_B,
        HOLDOUT_B_END,
        HOLDOUT_B_YEARS,
        holdout_confirmed=True,
        streams=BOOK_STREAMS,
        which="B",
    )
    if leaks := cost_leaks(res):
        print(f"refusing to write: cost fields {leaks}", file=sys.stderr)
        return 5
    write_once(OUT_B, res, "B")
    d = res["decision"]
    print(f"INTRA-1 holdout B: {d['verdict']} ({d['reason']})")
    return 0


def main_a(args: Sequence[str]) -> int:
    """Run holdout A once and write ``holdout_a/results.json`` and ``holdout_a/REPORT.md``."""
    why = refusal(args, OUT)
    if why:
        print(why, file=sys.stderr)
        return 2
    why = uncommitted()
    if why:
        print(why, file=sys.stderr)
        return 3
    why = missing_inputs(EXTRACT, BOOK_STREAMS, REF_ROLLS)
    if why:
        print(why, file=sys.stderr)
        return 4
    res = header("A", EXTRACT)
    res |= run(EXTRACT, holdout_confirmed=True, streams=BOOK_STREAMS)
    if leaks := cost_leaks(res):
        print(f"refusing to write: cost fields {leaks}", file=sys.stderr)
        return 5
    write_once(OUT, res, "A")
    d = res["decision"]
    print(f"INTRA-1 holdout A: {d['verdict']} ({d['reason']})")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run holdout A or B once and write its ``results.json`` and ``REPORT.md``."""
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(RUN_FLAG, action="store_true", help="run the one-time holdout A")
    parser.add_argument(RUN_B_FLAG, action="store_true", help="run the one-time holdout B")
    parser.add_argument(DEV_FLAG, action="store_true", help="development check only")
    parser.add_argument(
        REPRO_B_FLAG, action="store_true", help="round-6 reproduction on the B extract only"
    )
    parser.add_argument("--no-codex", action="store_true", help="development check without Codex")
    ns = parser.parse_args(args)
    if ns.run_holdout_b_once:
        return main_b(args)
    if ns.reproduce_on_b_extract and not (ns.run_holdout_once or ns.dev_check):
        print(json.dumps(reproduce_on_b_extract(), indent=1, allow_nan=False))
        return 0
    if ns.dev_check and not ns.run_holdout_once:
        print(json.dumps(dev_check(codex=not ns.no_codex), indent=1, allow_nan=False))
        return 0
    return main_a(args)


if __name__ == "__main__":
    sys.exit(main())
