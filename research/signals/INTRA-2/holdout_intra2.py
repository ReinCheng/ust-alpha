#!/usr/bin/env python3
"""INTRA-2 holdout A (Claude, run once): the frozen walk-forward ridge on 2019-2022 events.

Usage (from the repository root, once, after this file, the plan and the extract script are
committed and the extract is built)::

    uv run --locked python scripts/study_extract_intra2_holdout.py
    uv run --locked python research/signals/INTRA-2/holdout_intra2.py --run-holdout-once

Implements ``HOLDOUT.md`` (binding) with README sections 1, 3 and 5. The model code is the
round-1 Claude engine ``claude/intra2.py`` (commit 69b15f0, imported unchanged): its event list,
drop rules, inputs, targets, standardisation, ridge, walk-forward, trade rule, bootstrap and money
statistics. The engine's own loaders stop at 2018-12-31 by design, so this file reads the extract
``data/studies/intra2_ha/`` (``scripts/study_extract_intra2_holdout.py``) with loaders that do
exactly what the engine's do over the longer span, and adds only:

- hygiene 1: weekend rows are removed from ``rolls.parquet`` before any front map is built (so the
  engine never sees them; the bars of such a session are then not front bars and drop out too);
- hygiene 2: the fixed half-day list (the day after Thanksgiving, 24 December, 31 December,
  3 July when a weekday, Good Friday) joins the engine's observed-bar half days in the set handed
  to the engine's ``apply_drops``; the count dropped by each rule is reported;
- the walk-forward years 2019-2022 (fit on 2010-06-07 .. 31 December Y-1) with c = 0.01 at
  h = 30 and c = 0.001 at h = 15;
- the five gates at h = 30, Holm over the two horizons for h = 15, and the outcome rules;
- the items reported beside the decision (by type and year, M0, quintiles, stress, secondary
  rule, coefficients, ZF/ZB replication, the mean without the five best days, the correlation of
  event-day net P&L with the FOMC-1 and AUC-1 sleeve streams of 2019-2022);
- the Codex build (``codex/intra2.py``, commit 75efd5d, imported unchanged) run on the same extract
  as a check only: its IC per horizon, never deciding.

Money is written only as multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT), as
the engine does; the cost itself, its USD value, prices, per-event rows and daily P&L series are
never written. Refuses to run without ``--run-holdout-once``, when ``holdout_a/results.json`` or
``holdout_a/REPORT.md`` exists, when the plan or code differ from HEAD, or when the engine or the
Codex build changed since their frozen commits. Records the commit hash and the SHA-256 of the
engine, the Codex build, this wrapper, the plan, the extract script, the extract manifest and the
sleeve streams. Outputs are created exclusively (never overwritten).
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
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars

type Json = dict[str, Any]

HERE: Final = Path(__file__).resolve().parent
ENGINE_PATH: Final = HERE / "claude" / "intra2.py"
CODEX_PATH: Final = HERE / "codex" / "intra2.py"
PLAN: Final = HERE / "HOLDOUT.md"
EXTRACT_SCRIPT: Final = REPO_ROOT / "scripts" / "study_extract_intra2_holdout.py"
EXTRACT: Path = DATA_DIR / "studies" / "intra2_ha"  # module-level so the tests can move it
DEV_EXTRACT: Final = DATA_DIR / "studies" / "intra1"
BOOK_STREAMS: Path = DATA_DIR / "book" / "v1" / "daily_streams.parquet"
OUT: Path = HERE / "holdout_a"  # module-level so the tests can point the guard elsewhere
RUN_FLAG: Final = "--run-holdout-once"
ENGINE_COMMIT: Final = "69b15f0"
CODEX_COMMIT: Final = "75efd5d"

START: Final = dt.date(2010, 6, 7)
DEV_END: Final = dt.date(2018, 12, 31)
TUNE_YEARS: Final = (2016, 2017, 2018)
HOLDOUT_START: Final = dt.date(2019, 1, 1)
HOLDOUT_END: Final = dt.date(2022, 12, 31)
HOLDOUT_YEARS: Final = (2019, 2020, 2021, 2022)
SPAN: Final = ["2010-06-07", "2023-01-01"]  # the extract's sessions (end exclusive)
HOLDOUT_DATES: Final = ["2019-01-01", "2022-12-31"]  # configs/holdouts.toml [intra2] holdout
C_BY_H: Final[dict[int, float]] = {30: 0.01, 15: 0.001}  # frozen (HOLDOUT.md)
PRIMARY_H: Final = 30
T_IC: Final = 2.0  # gate 1, unadjusted
T_NW: Final = 1.65  # gate 2, unadjusted
T_IC_HOLM: Final = 2.24  # gate 1 at half the level (Holm's first step)
T_NW_HOLM: Final = 1.96  # gate 2 at half the level
MIN_NET_RT: Final = 0.5  # gate 3: net per trade >= 0.5 round trip
MIN_POSITIVE_YEARS: Final = 3  # gate 4: IC > 0 in at least 3 of the 4 years
SLEEVES: Final = {"FOMC-1": "FOMC-1 H1", "AUC-1": "AUC-1"}  # name -> stream label (BOOK ledger)
CODEX_ADAPTED_AUCTIONS: Final = "coupon_auctions_to_2018.csv"  # the file name Codex's loader reads
COST_KEY: Final = re.compile(r"cost|usd", re.IGNORECASE)
COMMITTED: Final = (
    "research/signals/INTRA-2/HOLDOUT.md",
    "research/signals/INTRA-2/README.md",
    "research/signals/INTRA-2/holdout_intra2.py",
    "research/signals/INTRA-2/test_holdout_intra2.py",
    "research/signals/INTRA-2/claude/intra2.py",
    "research/signals/INTRA-2/codex/intra2.py",
    "scripts/study_extract_intra2_holdout.py",
    "scripts/l0_extract.py",
    "src/ustalpha/eval/desk_cost.py",
    "src/ustalpha/ta/bars.py",
    "src/ustalpha/ta/stats.py",
    "configs/holdouts.toml",
)
FROZEN: Final = {
    "research/signals/INTRA-2/claude/intra2.py": ENGINE_COMMIT,
    "research/signals/INTRA-2/codex/intra2.py": CODEX_COMMIT,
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


E: Final = _load("intra2_claude_engine_for_holdout", ENGINE_PATH)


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


# ----------------------------------------------------------------------------------------------
# Extract readers (the engine's loaders over the extract's span; hygiene 1)
# ----------------------------------------------------------------------------------------------


def drop_weekends(rolls: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Rolls without Saturday and Sunday sessions, and the rows removed per root (hygiene 1)."""
    weekend = pd.to_datetime(rolls["session_date"]).dt.day_of_week.ge(5).to_numpy()
    removed = rolls.loc[weekend].groupby("root").size()
    return rolls.loc[~weekend].reset_index(drop=True), {str(k): int(v) for k, v in removed.items()}


def load_rolls(directory: Path, end: dt.date) -> tuple[pd.DataFrame, dict[str, int]]:
    """The extract's rolls in ``[START, end]`` with weekend rows removed."""
    r = pd.read_parquet(directory / "rolls.parquet")
    days = pd.to_datetime(r["session_date"]).dt.date
    return drop_weekends(r.loc[((days >= START) & (days <= end)).to_numpy()])


def front_map(rolls: pd.DataFrame, root: str) -> dict[dt.date, int]:
    """Session -> front instrument id of ``root`` (the engine's ``load_front`` on given rows)."""
    rr = rolls.loc[(rolls["root"] == root) & rolls["front_id"].notna()]
    days = pd.to_datetime(rr["session_date"]).dt.date
    return dict(zip(days, rr["front_id"].astype(np.int64), strict=True))


def load_panel(
    directory: Path, root: str, front: Mapping[dt.date, int], end: dt.date, expected_rows: int
) -> Any:
    """One root's front-contract minute bars as an engine ``Panel`` (fails beyond ``end``)."""
    raw = pd.read_parquet(
        directory / "bars_1m" / f"root={root}" / "part.parquet", columns=list(tabars.RAW_COLS)
    )
    if len(raw) != expected_rows:
        msg = f"{root}: {len(raw)} rows, the manifest says {expected_rows}"
        raise ValueError(msg)
    sd = pd.to_datetime(raw["session_date"]).dt.date
    if sd.max() > end:
        msg = f"{root}: the extract holds sessions after {end}"
        raise ValueError(msg)
    raw = raw.assign(session_date=sd)
    return E.Panel.from_minutes(root, tabars.minute_bars(tabars.front_only(raw, front)))


def auction_file(directory: Path) -> Path:
    """The extract's single ``coupon_auctions_to_<year>.csv``."""
    found = sorted((directory / "calendars").glob("coupon_auctions_to_*.csv"))
    if len(found) != 1:
        msg = f"{directory}: expected one coupon auction calendar, found {found}"
        raise FileNotFoundError(msg)
    return found[0]


def load_calendars(
    directory: Path, end: dt.date, years: Sequence[int]
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """BLS, coupon auction and FOMC calendars read as the engine reads them, to ``end``.

    Each calendar must hold rows in every predicted year.
    """
    cal = directory / "calendars"
    bls = pd.read_csv(cal / "us_bls_0830.csv", dtype=str)
    auc = pd.read_csv(auction_file(directory), dtype=str)
    fomc = pd.read_csv(cal / "fomc_events.csv", dtype=str)
    last = end.isoformat()
    out = (bls.loc[bls["date"] <= last], auc.loc[auc["auction_date"] <= last])
    out_f = fomc.loc[fomc["date"] <= last]
    for name, table, col in (
        ("us_bls_0830", out[0], "date"),
        ("coupon_auctions", out[1], "auction_date"),
        ("fomc_events", out_f, "date"),
    ):
        have = {int(d[:4]) for d in table[col]}
        if missing := [y for y in years if y not in have]:
            msg = f"calendar {name} has no rows in {missing}"
            raise ValueError(msg)
    return out[0], out[1], out_f


def round_trip(directory: Path, root: str) -> float:
    """Desk-v1 round trip at USD 3k DV01 per order from the extract (never written out)."""
    cost = desk_cost.parse((directory / "desk_cost.toml").read_text())
    return float(cost[root].round_trip_bp(E.DV01_K))


# ----------------------------------------------------------------------------------------------
# Events, inputs and targets (the engine's prepare with hygiene 1 and 2)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Prepared:
    """Every candidate event (with drop reasons) and the kept events' inputs and targets."""

    events: pd.DataFrame
    data: pd.DataFrame
    weekend_rows_removed: Mapping[str, int]
    half_days_fixed: Mapping[dt.date, str]
    half_days_observed: frozenset[int]  # session ordinals (the engine's observed-bar rule)


def prepare(directory: Path, end: dt.date, years: Sequence[int]) -> Prepared:
    """Load an extract up to ``end`` and build the engine's events, inputs and targets."""
    manifest: Json = json.loads((directory / "MANIFEST.json").read_text())
    bls, auc, fomc = load_calendars(directory, end, years)
    rolls, removed = load_rolls(directory, end)
    roots = (*E.YIELD_ROOTS, *E.XA_ROOTS)
    fronts = {r: front_map(rolls, r) for r in roots}
    panels = {
        r: load_panel(directory, r, fronts[r], end, int(manifest["counts"][r])) for r in roots
    }
    zn = panels["ZN"]
    half_obs, zn_sessions = E.zn_day_flags(zn)
    fixed = fixed_half_days(START, end)
    fixed_ord = {d.toordinal() for d in fixed}
    candidates = E.candidate_events(bls, auc, fomc, START, end)
    ev = E.apply_drops(candidates, zn, E.roll_days(fronts["ZN"]), set(half_obs) | fixed_ord)
    sess = ev["sess"].to_numpy(dtype=np.int64)
    ev = ev.assign(
        half_fixed_rule=[fixed.get(d, "") for d in ev["date"]],
        half_observed=np.isin(sess, sorted(half_obs)),
    )
    kept = ev.loc[ev["kept"]].copy()
    x = E.build_inputs(kept, panels, zn_sessions, history=ev)
    y = E.build_targets(kept, zn, E.DURATION["ZN"])
    meta = kept.drop(columns=[c for c in E.INPUTS if c in kept.columns])
    parts = [meta, x, y]
    for r in E.REPLICA_ROOTS:
        yr = E.build_targets(kept, panels[r], E.DURATION[r]).add_prefix(f"{r}_")
        on_roll = kept["sess"].isin(sorted(E.roll_days(fronts[r])))
        parts.append(yr.mask(on_roll, axis=0))
    return Prepared(
        events=ev,
        data=pd.concat(parts, axis=1),
        weekend_rows_removed=removed,
        half_days_fixed=fixed,
        half_days_observed=frozenset(int(s) for s in half_obs),
    )


def half_day_counts(ev: pd.DataFrame, years: Sequence[int]) -> Json:
    """Candidates dropped as half days, by rule (fixed list, observed bars, both).

    Also the candidates on list dates by their final drop reason; for all years and for the
    predicted years.
    """

    def one(e: pd.DataFrame) -> Json:
        half = e.loc[e["drop_reason"] == "half_day"]
        fixed = half["half_fixed_rule"] != ""
        obs = half["half_observed"].to_numpy(dtype=bool)
        on_list = e.loc[e["half_fixed_rule"] != ""]
        return {
            "dropped_half_day": len(half),
            "fixed_list_only": int((fixed & ~obs).sum()),
            "observed_bars_only": int((~fixed & obs).sum()),
            "both_rules": int((fixed & obs).sum()),
            "by_fixed_rule": {
                str(k): int(v) for k, v in half.loc[fixed, "half_fixed_rule"].value_counts().items()
            },
            "candidates_on_list_dates_by_final_reason": {
                (str(k) or "kept"): int(v) for k, v in on_list["drop_reason"].value_counts().items()
            },
            "half_day_event_ids": sorted(half["event_id"]),
        }

    ev_year = np.asarray([d.year for d in ev["date"]])
    return {
        "all_years": one(ev),
        "predicted_years": one(ev.loc[np.isin(ev_year, list(years))]),
    }


# ----------------------------------------------------------------------------------------------
# Gates, Holm and the outcome
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GateInputs:
    """The five gate statistics of one horizon (money in RT)."""

    ic: float
    ic_t: float
    eventday_mean_rt: float
    eventday_nw_t: float
    net_per_trade_rt: float
    ic_by_year: Mapping[str, float]
    ic_m0: float


def _fin(x: float) -> bool:
    return isinstance(x, int | float) and math.isfinite(x)


def gates(g: GateInputs, *, t_ic: float = T_IC, t_nw: float = T_NW) -> Json:
    """The five gates of HOLDOUT.md at the given gate-1 and gate-2 thresholds."""
    positive = sum(1 for v in g.ic_by_year.values() if _fin(v) and v > 0)
    res = {
        "1": _fin(g.ic) and g.ic > 0 and _fin(g.ic_t) and g.ic_t >= t_ic,
        "2": _fin(g.eventday_mean_rt)
        and g.eventday_mean_rt > 0
        and _fin(g.eventday_nw_t)
        and g.eventday_nw_t >= t_nw,
        "3": _fin(g.net_per_trade_rt) and g.net_per_trade_rt >= MIN_NET_RT,
        "4": positive >= MIN_POSITIVE_YEARS,
        "5": _fin(g.ic) and _fin(g.ic_m0) and g.ic > g.ic_m0,
    }
    return {
        "thresholds": {"gate_1_ic_t": t_ic, "gate_2_nw_t": t_nw},
        "values": {
            "gate_1": {"ic": g.ic, "t": g.ic_t},
            "gate_2": {"eventday_net_mean_rt": g.eventday_mean_rt, "nw_t": g.eventday_nw_t},
            "gate_3": {"net_per_trade_rt": g.net_per_trade_rt, "min": MIN_NET_RT},
            "gate_4": {"years_ic_positive": positive, "ic_by_year": dict(g.ic_by_year)},
            "gate_5": {"ic": g.ic, "ic_m0": g.ic_m0},
        },
        "pass": {k: bool(v) for k, v in res.items()},
        "failed": [k for k, v in res.items() if not v],
        "all_pass": all(res.values()),
        "gates_1_to_4_pass_5_fails": all(res[k] for k in "1234") and not res["5"],
    }


def p_one_sided(t: float) -> float:
    """One-sided normal p of a t statistic (1.0 when undefined)."""
    return 0.5 * math.erfc(t / math.sqrt(2.0)) if _fin(t) else 1.0


def holm(inputs: Mapping[int, GateInputs]) -> Json:
    """Holm over the two horizons (HOLDOUT.md).

    The horizon with the smaller gate-1 p is tested at half the level (gate 1 t >= 2.24, gate 2
    NW t >= 1.96); the other at the unadjusted thresholds only if the first passes all five
    gates. Ties go to the primary horizon first.
    """
    p = {h: p_one_sided(g.ic_t) for h, g in inputs.items()}
    first, second = sorted(inputs, key=lambda h: (p[h], h != PRIMARY_H))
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


def decide(primary: Json, holm_res: Json) -> Json:
    """The outcome of HOLDOUT.md from the h = 30 gates (unadjusted) and Holm (for h = 15)."""
    h15 = holm_res["assigned"]["15"]
    passed = [h for h, ok in ((30, primary["all_pass"]), (15, holm_res["pass"]["15"])) if ok]
    if passed:
        return {
            "verdict": "watch",
            "stage": "L2",
            "passed_horizons": passed,
            "reason": "all five gates pass on holdout A",
            "next": "holdout B (2023-01-01..2026-11-20) once with the same code",
        }
    if not primary["pass"]["1"] and not h15["pass"]["1"]:
        reason = (
            "gate 1 fails on both horizons: the result goes to the website as the efficiency "
            "finding for event minutes"
        )
    elif primary["gates_1_to_4_pass_5_fails"] or h15["gates_1_to_4_pass_5_fails"]:
        reason = "first-minute ride (gates 1-4 pass, gate 5 fails); GK-112C's record is updated"
    else:
        reason = (
            f"gates failed: h30 {primary['failed']}, h15 {h15['failed']} "
            f"(h15 thresholds assigned by Holm)"
        )
    return {"verdict": "rejected", "stage": "L2", "passed_horizons": [], "reason": reason}


# ----------------------------------------------------------------------------------------------
# Statistics of one horizon (decision inputs and the items reported beside)
# ----------------------------------------------------------------------------------------------


def _years(df: pd.DataFrame) -> np.ndarray[Any, np.dtype[np.int64]]:
    return np.asarray([d.year for d in df["date"]], dtype=np.int64)


def _pick[T](items: Sequence[T], mask: np.ndarray[Any, Any]) -> list[T]:
    return [x for x, k in zip(items, mask.tolist(), strict=True) if k]


def quintiles(f: np.ndarray[Any, Any], y: np.ndarray[Any, Any]) -> list[Json]:
    """Mean realised target (bp) by forecast quintile (pooled)."""
    q = pd.qcut(pd.Series(f), 5, labels=False).to_numpy()
    return [
        {
            "q": k + 1,
            "n": int((q == k).sum()),
            "forecast_mean_bp": float(f[q == k].mean()),
            "realised_mean_bp": float(y[q == k].mean()),
            "realised_se_bp": float(y[q == k].std(ddof=1) / math.sqrt(max((q == k).sum(), 1))),
        }
        for k in range(5)
    ]


def fit_table(fits: Sequence[Any], inputs: Sequence[str]) -> list[Json]:
    """Coefficients of each annual fit (z-scored inputs, target scaled by its type sd)."""
    return [
        {
            "year": fr.year,
            "n_train": fr.n_train,
            "train_last": fr.train_last.isoformat(),
            "intercept": fr.intercept,
            "threshold_bp": fr.threshold_bp,
            "type_sd_bp": dict(fr.type_sd),
            "coef_z": dict(zip(inputs, fr.coef.tolist(), strict=True)),
        }
        for fr in fits
    ]


@dataclass(frozen=True, slots=True, kw_only=True)
class HorizonResult:
    """One horizon: the reported statistics, the gate inputs and the event-day net (internal)."""

    stats: Json
    gate_inputs: GateInputs
    eventday_net_rt: pd.Series  # date -> net in RT; internal, never written
    forecast_bp: pd.Series  # event id -> forecast; internal (the Codex comparison), never written


def evaluate_horizon(
    data: pd.DataFrame, h: int, c: float, years: Sequence[int], rt: float
) -> HorizonResult:
    """Walk-forward forecasts of ``years`` and every statistic HOLDOUT.md names for horizon h."""
    ycol = f"y_{h}"
    p, fits = E.walk_forward(data, E.INPUTS, ycol, c, years)
    p0, fits0 = E.walk_forward(data, E.M0_INPUTS, ycol, c, years)
    if not p.index.equals(p0.index):
        msg = "M0 and the full model were scored on different events"
        raise ValueError(msg)
    sub = data.loc[p.index]
    f = p["forecast_bp"].to_numpy(dtype=np.float64)
    f0 = p0["forecast_bp"].to_numpy(dtype=np.float64)
    y = sub[ycol].to_numpy(dtype=np.float64)
    days = list(sub["date"])
    yrs = _years(sub)
    typ = sub["type"].to_numpy(dtype=object)
    n_years = float(len(years))
    tf = E.trades_frame(p, y, rt)
    ic = E.ic_boot(f, y, days)
    ic0 = E.ic_boot(f0, y, days)
    ic_year = {
        str(yr): E.ic_boot(f[yrs == yr], y[yrs == yr], _pick(days, yrs == yr)) for yr in years
    }
    mp = E.money(tf, days, rt, n_years)
    stats: Json = {
        "c": c,
        "n_events": len(sub),
        "ic": ic,
        "ic_M0": ic0,
        "ic_minus_M0": ic["ic"] - ic0["ic"],
        "ic_by_year": ic_year,
        "money_primary": mp,
        "money_stress_cost_x2": E.money(
            E.trades_frame(p, y, rt, cost_mult=E.STRESS_MULT), days, rt, n_years
        ),
        "money_secondary_3rt": E.money(
            E.trades_frame(p, y, rt, rule="secondary"), days, rt, n_years
        ),
        "money_M0_primary": E.money(E.trades_frame(p0, y, rt), days, rt, n_years),
        "quintiles": quintiles(f, y),
        "by_type": {
            t: {
                "ic": E.ic_boot(f[typ == t], y[typ == t], _pick(days, typ == t)),
                "money": E.money(tf.loc[typ == t], _pick(days, typ == t), rt, n_years),
            }
            for t in E.TYPES
        },
        "by_year": {
            str(yr): {
                "ic": ic_year[str(yr)],
                "money": E.money(tf.loc[yrs == yr], _pick(days, yrs == yr), rt, 1.0),
            }
            for yr in years
        },
        "fits": fit_table(fits, E.INPUTS),
        "fits_M0": fit_table(fits0, E.M0_INPUTS),
        "matrix_hash_standardised_by_year": {
            str(fr.year): E.matrix_hash(
                fr.z_test, list(sub.loc[p["fit_year"] == fr.year, "event_id"]), E.INPUTS
            )
            for fr in fits
        },
    }
    gi = GateInputs(
        ic=float(ic["ic"]),
        ic_t=float(ic["t"]),
        eventday_mean_rt=float(mp["eventday_net_mean_rt"]),
        eventday_nw_t=float(mp["eventday_net_nw_t"]),
        net_per_trade_rt=float(mp["net_per_trade_rt"]),
        ic_by_year={k: float(v["ic"]) for k, v in ic_year.items()},
        ic_m0=float(ic0["ic"]),
    )
    daily = tf.groupby(pd.Index(days, name="date"))["net"].sum().sort_index() / rt
    fc = pd.Series(f, index=sub["event_id"].to_numpy(), name="forecast_bp")
    return HorizonResult(stats=stats, gate_inputs=gi, eventday_net_rt=daily, forecast_bp=fc)


def replication(data: pd.DataFrame, years: Sequence[int], rts: Mapping[str, float]) -> Json:
    """The frozen pipeline (same inputs, same c per horizon) with ZF or ZB as the target."""
    out: Json = {}
    for r in E.REPLICA_ROOTS:
        rr: Json = {}
        for h, c in sorted(C_BY_H.items()):
            col = f"{r}_y_{h}"
            p, _ = E.walk_forward(data, E.INPUTS, col, c, years)
            p0, _ = E.walk_forward(data, E.M0_INPUTS, col, c, years)
            sub = data.loc[p.index]
            y = sub[col].to_numpy(dtype=np.float64)
            f = p["forecast_bp"].to_numpy(dtype=np.float64)
            days = list(sub["date"])
            yrs = _years(sub)
            rr[f"h{h}"] = {
                "c": c,
                "ic": E.ic_boot(f, y, days),
                "ic_M0": E.ic_boot(
                    p0["forecast_bp"].to_numpy(dtype=np.float64),
                    data.loc[p0.index, col].to_numpy(dtype=np.float64),
                    list(data.loc[p0.index, "date"]),
                ),
                "ic_by_year": {str(yr): E.spearman(f[yrs == yr], y[yrs == yr]) for yr in years},
                "money_primary_own_rt": E.money(
                    E.trades_frame(p, y, rts[r]), days, rts[r], float(len(years))
                ),
                "events_dropped_for_root": int(
                    data.loc[np.isin(_years(data), list(years)), col].isna().sum()
                ),
            }
        out[r] = rr
    return out


# ----------------------------------------------------------------------------------------------
# Correlation with the FOMC-1 and AUC-1 sleeves (BOOK daily streams)
# ----------------------------------------------------------------------------------------------


def _pearson(a: np.ndarray[Any, Any], b: np.ndarray[Any, Any]) -> float:
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def sleeve_correlation(
    eventday_net: pd.Series, streams: pd.DataFrame, sleeve: str, first: dt.date, last: dt.date
) -> Json:
    """Correlation of INTRA-2's event-day net P&L with one sleeve's daily net P&L.

    ``eventday_net`` is indexed by the dates with an eligible INTRA-2 event (no trade = 0). Three
    readings: over every session of the sleeve's stream in ``[first, last]`` (INTRA-2 = 0 on days
    without an event), over the sleeve's active days, and over INTRA-2's event days.
    """
    s = streams.loc[streams["sleeve"] == sleeve]
    days = pd.to_datetime(s["session_date"]).dt.date
    s = s.loc[((days >= first) & (days <= last)).to_numpy()]
    if s.empty:
        msg = f"sleeve {sleeve!r} has no stream rows in {first}..{last}"
        raise ValueError(msg)
    idx = pd.Index(pd.to_datetime(s["session_date"]).dt.date, name="date")
    if not idx.is_unique:
        msg = f"sleeve {sleeve!r}: duplicate sessions"
        raise ValueError(msg)
    x = s["net_bp"].to_numpy(dtype=np.float64)
    active = s["active"].to_numpy(dtype=bool)
    ev = eventday_net.loc[(eventday_net.index >= first) & (eventday_net.index <= last)]
    on_event = idx.isin(ev.index)
    y = ev.reindex(idx, fill_value=0.0).to_numpy(dtype=np.float64)
    return {
        "stream": sleeve,
        "sessions": len(idx),
        "intra2_event_days": len(ev),
        "intra2_event_days_not_in_stream": int((~ev.index.isin(idx)).sum()),
        "sleeve_active_days": int(active.sum()),
        "days_both_traded": int((active & (y != 0)).sum()),
        "corr_all_sessions": _pearson(x, y),
        "corr_sleeve_active_days": _pearson(x[active], y[active]),
        "corr_intra2_event_days": _pearson(x[on_event], y[on_event]),
    }


# ----------------------------------------------------------------------------------------------
# The Codex build as a check (imported unchanged; its date window and file name adapted)
# ----------------------------------------------------------------------------------------------


@contextmanager
def codex_window(mod: Any, end: dt.date) -> Iterator[None]:
    """Set the Codex module's last session (its loaders filter on the module constant ``END``)."""
    saved = mod.END
    mod.END = end
    try:
        yield
    finally:
        mod.END = saved


def codex_adapter(directory: Path, target: Path) -> Path:
    """A directory Codex's loaders can read (symbolic links only).

    It holds the extract's bars, BLS and FOMC calendars, and the auction calendar under the file
    name Codex's ``load_events`` expects.
    """
    (target / "bars_1m").symlink_to(directory / "bars_1m", target_is_directory=True)
    cal = target / "calendars"
    cal.mkdir()
    for name in ("us_bls_0830.csv", "fomc_events.csv"):
        (cal / name).symlink_to(directory / "calendars" / name)
    (cal / CODEX_ADAPTED_AUCTIONS).symlink_to(auction_file(directory))
    return target


def codex_check(
    directory: Path,
    end: dt.date,
    years: Sequence[int],
    half_days: Sequence[dt.date],
    claude: Mapping[int, pd.Series],
) -> Json:
    """IC per horizon of the Codex build on the same extract and years (a check only).

    Codex's pipeline runs unchanged from its loaders to its walk-forward; this adds hygiene 1
    (weekend roll rows removed) and hygiene 2 (events on the fixed half-day list dropped after
    Codex's own observed-bar rule). ``claude`` maps a horizon to Claude's forecasts by event id.
    """
    cx = _load("intra2_codex_build_for_holdout", CODEX_PATH)
    out: Json = {"source": "codex/intra2.py", "commit": CODEX_COMMIT}
    with codex_window(cx, end), TemporaryDirectory(prefix="intra2-codex-") as tmp:
        adapter = codex_adapter(directory, Path(tmp))
        calendar = cx.load_events(adapter)
        rolls = pd.read_parquet(
            directory / "rolls.parquet",
            columns=["root", "session_date", "front_id", "rolled"],
            filters=[
                ("session_date", ">=", pd.Timestamp(cx.START)),
                ("session_date", "<=", pd.Timestamp(end)),
            ],
        )
        rolls, _ = drop_weekends(rolls)
        carried: list[pd.DataFrame] = []
        labels: pd.DataFrame | None = None
        audit: pd.DataFrame | None = None
        for root in ("ZN", "ZT", *cx.REPLICAS, *cx.CROSS):
            market = cx.load_market(adapter, rolls, root)
            _, filled = cx.feature_block(calendar, market, root)
            carried.append(filled)
            if root == "ZN":
                labels = cx.outcomes(calendar, market, root)
                audit = cx.select_events(calendar, market, labels.loc[calendar.index])
            del market
        if labels is None or audit is None:
            msg = "Codex check: ZN was not loaded"
            raise RuntimeError(msg)
        on_list = calendar["day"].isin(list(half_days)).to_numpy()
        kept = audit["kept"].to_numpy(dtype=bool) & ~on_list
        eligible = calendar.loc[kept]
        inputs = cx.assemble_features(calendar, carried)
        rows = eligible[["event_id", "e", "day", "year", "type"]].join(inputs).join(labels)
        out["events_kept"] = int(kept.sum())
        out["dropped_by_fixed_half_day_list_after_codex_rules"] = int(
            (audit["kept"].to_numpy(dtype=bool) & on_list).sum()
        )
        for h, c in sorted(C_BY_H.items()):
            wf = cx.walk_forward(rows, h, c, cx.FEATURES, tuple(years))
            r = wf.rows
            boot = cx._boot_ic(r, cx.week_resamples(r["day"].tolist()))
            mine = claude[h]
            theirs = pd.Series(r["forecast_bp"].to_numpy(dtype=float), index=r["event_id"])
            common = mine.index.intersection(theirs.index)
            diff = (mine.loc[common] - theirs.loc[common]).abs()
            out[f"h{h}"] = {
                "c": c,
                "n_events": boot.n,
                "ic": boot.ic,
                "ic_t_weekboot": boot.bootstrap_t,
                "events_common_with_claude": len(common),
                "events_only_codex": len(theirs.index.difference(mine.index)),
                "events_only_claude": len(mine.index.difference(theirs.index)),
                "forecast_max_abs_diff_bp_common": float(diff.max()) if len(diff) else math.nan,
            }
    return out


# ----------------------------------------------------------------------------------------------
# The run
# ----------------------------------------------------------------------------------------------


def check_manifest(directory: Path, *, holdout: bool) -> Json:
    """The extract's manifest; the holdout extract must match HOLDOUT.md's span and window."""
    manifest: Json = json.loads((directory / "MANIFEST.json").read_text())
    if holdout and (
        manifest.get("study") != "INTRA-2 holdout A"
        or manifest.get("span") != SPAN
        or manifest["windows"]["holdout"] != HOLDOUT_DATES
    ):
        msg = f"{directory} is not the INTRA-2 holdout A extract of HOLDOUT.md"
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
) -> Json:
    """Decision and every reported item for ``years`` of an extract (no file written).

    The tests call this on the development extract for 2016-2018. Any year from 2019, an end from
    2019-01-01 or the holdout extract is refused unless ``holdout_confirmed`` (set only by
    ``main`` after its guards). ``streams`` (the BOOK daily streams) adds the sleeve correlations.
    """
    if not holdout_confirmed and (
        end >= HOLDOUT_START
        or max(years) >= HOLDOUT_START.year
        or directory.resolve() == EXTRACT.resolve()
    ):
        msg = f"the holdout runs only through main() with {RUN_FLAG}"
        raise PermissionError(msg)
    if max(years) > end.year or min(years) <= START.year:
        msg = f"predicted years {years} do not fit the span {START}..{end}"
        raise ValueError(msg)
    manifest = check_manifest(directory, holdout=holdout_confirmed)
    prep = prepare(directory, end, years)
    rts = {r: round_trip(directory, r) for r in ("ZN", *E.REPLICA_ROOTS)}
    horizons = {h: evaluate_horizon(prep.data, h, c, years, rts["ZN"]) for h, c in C_BY_H.items()}
    primary = gates(horizons[PRIMARY_H].gate_inputs)
    holm_res = holm({h: r.gate_inputs for h, r in horizons.items()})
    out: Json = {
        "window": {"predicted_years": list(years), "fit_from": START.isoformat(), "end": str(end)},
        "money_unit": "multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); "
        "ZF and ZB replication in their own round trips",
        "c_by_horizon": {f"h{h}": c for h, c in C_BY_H.items()},
        "decision": decide(primary, holm_res),
        "gates_h30_primary": primary,
        "holm": holm_res,
        "manifest_counts": manifest.get("counts", {}),
        "hygiene": {
            "weekend_roll_rows_removed": dict(prep.weekend_rows_removed),
            "half_days": half_day_counts(prep.events, years),
            "fixed_half_day_list_in_predicted_years": {
                d.isoformat(): r for d, r in prep.half_days_fixed.items() if d.year in years
            },
        },
        "events": E._event_counts(prep.events),
        "horizons": {f"h{h}": r.stats for h, r in sorted(horizons.items())},
        "replication": replication(prep.data, years, rts),
    }
    if streams is not None:
        sdf = pd.read_parquet(streams)
        first, last = dt.date(min(years), 1, 1), dt.date(max(years), 12, 31)
        out["sleeve_correlation"] = {
            f"h{h}": {
                name: sleeve_correlation(r.eventday_net_rt, sdf, label, first, last)
                for name, label in SLEEVES.items()
            }
            for h, r in sorted(horizons.items())
        }
    if codex:
        claude = {h: r.forecast_bp for h, r in horizons.items()}
        out["codex_check"] = codex_check(
            directory, end, years, sorted(prep.half_days_fixed), claude
        )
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


def _gate_rows(name: str, g: Json) -> list[str]:
    v = g["values"]
    return [
        f"| {name} | {_f(v['gate_1']['ic'])} (t {_f(v['gate_1']['t'], 2)}; needs "
        f"{g['thresholds']['gate_1_ic_t']:g}) {_f(g['pass']['1'])} | "
        f"{_f(v['gate_2']['eventday_net_mean_rt'])} (NW t {_f(v['gate_2']['nw_t'], 2)}; needs "
        f"{g['thresholds']['gate_2_nw_t']:g}) {_f(g['pass']['2'])} | "
        f"{_f(v['gate_3']['net_per_trade_rt'], 2)} {_f(g['pass']['3'])} | "
        f"{v['gate_4']['years_ic_positive']} of 4 {_f(g['pass']['4'])} | "
        f"{_f(v['gate_5']['ic'])} vs M0 {_f(v['gate_5']['ic_m0'])} {_f(g['pass']['5'])} |"
    ]


def _money_row(name: str, m: Json) -> str:
    return (
        f"| {name} | {m['trades']} | {_f(m['trades_per_year'], 1)} | {_f(m['hit_rate_gross'])} | "
        f"{_f(m['gross_per_trade_rt'], 2)} | {_f(m['net_per_trade_rt'], 2)} | "
        f"{_f(m['eventday_net_mean_rt'])} | {_f(m['eventday_net_nw_t'], 2)} | "
        f"{_f(m['best_day_rt'], 1)} | {_f(m['worst_day_rt'], 1)} | "
        f"{_f(m['eventday_net_mean_ex_best5_rt'])} |"
    )


MONEY_HEAD: Final = [
    "| rule | trades | trades/yr | hit (gross) | gross/trade | net/trade | event-day net mean "
    "| NW t | best day | worst day | mean without 5 best days |",
    "|---|---|---|---|---|---|---|---|---|---|---|",
]


def report_md(res: Json) -> str:
    """REPORT.md from the results (every number comes from ``results.json``)."""
    d = res["decision"]
    hz = res["horizons"]
    hy = res["hygiene"]["half_days"]["predicted_years"]
    lines = [
        "# INTRA-2 holdout A (2019-2022), run once",
        "",
        f"Run {res.get('run_at_utc', '')} at commit `{res.get('git_head', '')}` by "
        "`holdout_intra2.py` (plan `HOLDOUT.md`, engine `claude/intra2.py` unchanged). Money in "
        "multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); the cost itself is "
        "not written. Signs: a forecast > 0 predicts a yield rise (short ZN).",
        "",
        "## Decision",
        "",
        f"**{d['verdict']}** (stage {d['stage']}): {d['reason']}."
        + (f" Next: {d['next']}." if "next" in d else ""),
        "",
        "| horizon (thresholds) | gate 1 IC | gate 2 event-day net (RT) | gate 3 net/trade (RT) "
        "| gate 4 years IC > 0 | gate 5 IC vs M0 |",
        "|---|---|---|---|---|---|",
        *_gate_rows("h30 primary", res["gates_h30_primary"]),
    ]
    hol = res["holm"]
    for key in ("first", "second"):
        g = hol[key]
        tested = "" if g["tested"] else ", not tested (first failed)"
        lines += _gate_rows(f"h{g['horizon']} Holm {key}{tested}", g)
    lines += [
        "",
        "Holm: one-sided gate-1 p "
        + ", ".join(f"h{h} {_f(p, 4)}" for h, p in hol["p_gate_1_one_sided"].items())
        + f"; order h{hol['order'][0]} then h{hol['order'][1]}; pass "
        + ", ".join(f"h{h} {_f(v)}" for h, v in hol["pass"].items())
        + ". The h30 decision uses the primary row (unadjusted thresholds); h15 uses Holm.",
        "",
        "## Events and hygiene",
        "",
        "| year | BLS kept / cand. | auction kept / cand. | FOMC kept / cand. | drops |",
        "|---|---|---|---|---|",
    ]
    for yr, c in res["events"]["event_counts"].items():
        drops = ", ".join(f"{k} {v}" for k, v in c["drops"].items()) or "-"
        lines.append(
            f"| {yr} | {c['kept']['bls']} / {c['candidates']['bls']} | "
            f"{c['kept']['auction']} / {c['candidates']['auction']} | "
            f"{c['kept']['fomc']} / {c['candidates']['fomc']} | {drops} |"
        )
    lines += [
        "",
        "Weekend rows removed from rolls: "
        + (
            ", ".join(f"{k} {v}" for k, v in res["hygiene"]["weekend_roll_rows_removed"].items())
            or "none"
        )
        + f". Half days in 2019-2022: {hy['dropped_half_day']} events dropped "
        f"(fixed list only {hy['fixed_list_only']}, observed bars only "
        f"{hy['observed_bars_only']}, both {hy['both_rules']}); by list rule "
        + (", ".join(f"{k} {v}" for k, v in hy["by_fixed_rule"].items()) or "none")
        + ".",
        "",
    ]
    for h in ("h30", "h15"):
        o = hz[h]
        lines += [
            f"## Horizon {h[1:]} minutes (c = {o['c']:g}), reported beside the decision",
            "",
            f"IC {_f(o['ic']['ic'])} (t {_f(o['ic']['t'], 2)}, n {o['ic']['n']}, weeks "
            f"{o['ic']['weeks']}); M0 {_f(o['ic_M0']['ic'])} (t {_f(o['ic_M0']['t'], 2)}); "
            f"full minus M0 {_f(o['ic_minus_M0'])}.",
            "",
            *MONEY_HEAD,
            _money_row("primary", o["money_primary"]),
            _money_row("stress cost x2", o["money_stress_cost_x2"]),
            _money_row("secondary abs(f) >= 3 RT", o["money_secondary_3rt"]),
            _money_row("M0 primary", o["money_M0_primary"]),
            "",
            "| slice | IC (t) | n | trades | gross/trade | net/trade | event-day net mean | NW t |",
            "|---|---|---|---|---|---|---|---|",
        ]
        slices = list(o["by_type"].items()) + list(o["by_year"].items())
        for name, s in slices:
            m = s["money"]
            lines.append(
                f"| {name} | {_f(s['ic']['ic'])} ({_f(s['ic']['t'], 2)}) | {s['ic']['n']} | "
                f"{m['trades']} | {_f(m['gross_per_trade_rt'], 2)} | "
                f"{_f(m['net_per_trade_rt'], 2)} | {_f(m['eventday_net_mean_rt'])} | "
                f"{_f(m['eventday_net_nw_t'], 2)} |"
            )
        lines += [
            "",
            "| quintile | n | forecast mean bp | realised mean bp (se) |",
            "|---|---|---|---|",
            *(
                f"| Q{q['q']} | {q['n']} | {_f(q['forecast_mean_bp'])} | "
                f"{_f(q['realised_mean_bp'])} ({_f(q['realised_se_bp'])}) |"
                for q in o["quintiles"]
            ),
            "",
        ]
        fits = o["fits"]
        top = sorted(fits[-1]["coef_z"], key=lambda k: -abs(fits[-1]["coef_z"][k]))[:8]
        lines += [
            "Coefficients (z-scored inputs; top 8 by abs value in the last fit; all in "
            "`results.json`):",
            "",
            "| input | " + " | ".join(f"fit {f['year']} (n {f['n_train']})" for f in fits) + " |",
            "|---|" + "---|" * len(fits),
            *(f"| {k} | " + " | ".join(_f(f["coef_z"][k], 4) for f in fits) + " |" for k in top),
            "| intercept | " + " | ".join(_f(f["intercept"], 4) for f in fits) + " |",
            "",
        ]
    lines += [
        "## Replication on ZF and ZB (frozen pipeline; own round trips)",
        "",
        "| root | h | IC (t) | M0 IC (t) | IC by year | trades | net/trade | event-day net "
        "| NW t |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r, rr in res["replication"].items():
        for h, x in rr.items():
            m = x["money_primary_own_rt"]
            lines.append(
                f"| {r} | {h[1:]} | {_f(x['ic']['ic'])} ({_f(x['ic']['t'], 2)}) | "
                f"{_f(x['ic_M0']['ic'])} ({_f(x['ic_M0']['t'], 2)}) | "
                + " / ".join(_f(v) for v in x["ic_by_year"].values())
                + f" | {m['trades']} | {_f(m['net_per_trade_rt'], 2)} | "
                f"{_f(m['eventday_net_mean_rt'])} | {_f(m['eventday_net_nw_t'], 2)} |"
            )
    if "sleeve_correlation" in res:
        lines += [
            "",
            "## Correlation of event-day net P&L with the FOMC-1 and AUC-1 sleeves (2019-2022)",
            "",
            "| h | sleeve | sessions | INTRA-2 event days | both traded | all sessions | "
            "sleeve active days | INTRA-2 event days |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for h, per in res["sleeve_correlation"].items():
            for name, s in per.items():
                lines.append(
                    f"| {h[1:]} | {name} | {s['sessions']} | {s['intra2_event_days']} | "
                    f"{s['days_both_traded']} | {_f(s['corr_all_sessions'])} | "
                    f"{_f(s['corr_sleeve_active_days'])} | {_f(s['corr_intra2_event_days'])} |"
                )
    if "codex_check" in res:
        cx = res["codex_check"]
        lines += [
            "",
            "## Codex build on the same extract (a check only; never deciding)",
            "",
            f"Codex kept {cx['events_kept']} events (fixed half-day list removed "
            f"{cx['dropped_by_fixed_half_day_list_after_codex_rules']} after its own rules).",
            "",
            "| h | c | n | IC (t) | common with Claude | only Codex | only Claude | max abs "
            "forecast difference (bp) |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for h in ("h30", "h15"):
            x = cx[h]
            lines.append(
                f"| {h[1:]} | {x['c']:g} | {x['n_events']} | {_f(x['ic'])} "
                f"({_f(x['ic_t_weekboot'], 2)}) | {x['events_common_with_claude']} | "
                f"{x['events_only_codex']} | {x['events_only_claude']} | "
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
    for name in ("results.json", "REPORT.md"):
        if (out / name).exists():
            return f"refusing: {name} exists; INTRA-2 holdout A has already run"
    return None


def git(*args: str) -> str:
    """Output of a read-only git command at the repository root."""
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def uncommitted() -> str | None:
    """Why the plan and code are not exactly HEAD's, or the frozen builds changed (None if ok)."""
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", *COMMITTED)
    if dirty:
        return f"refusing: commit the plan and code first:\n{dirty}"
    tracked = set(git("ls-files", "--", *COMMITTED).splitlines())
    if missing := [p for p in COMMITTED if p not in tracked]:
        return f"refusing: not committed: {missing}"
    for path, commit in FROZEN.items():
        if git("diff", "--name-only", commit, "HEAD", "--", path):
            return f"refusing: {path} changed since its frozen commit {commit}"
    return None


def missing_inputs(extract: Path, streams: Path) -> str | None:
    """Why the inputs of the run are not all present (None when they are)."""
    need = [extract / "MANIFEST.json", extract / "desk_cost.toml", streams]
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


def main(argv: Sequence[str] | None = None) -> int:
    """Run holdout A once and write ``holdout_a/results.json`` and ``holdout_a/REPORT.md``."""
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(RUN_FLAG, action="store_true", help="run the one-time holdout")
    parser.parse_args(args)
    why = refusal(args, OUT)
    if why:
        print(why, file=sys.stderr)
        return 2
    why = uncommitted()
    if why:
        print(why, file=sys.stderr)
        return 3
    why = missing_inputs(EXTRACT, BOOK_STREAMS)
    if why:
        print(why, file=sys.stderr)
        return 4
    res: Json = {
        "study": "INTRA-2",
        "run": "holdout A, run once (HOLDOUT.md)",
        "run_at_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_head": git("rev-parse", "HEAD"),
        "frozen_commits": {"engine": ENGINE_COMMIT, "codex": CODEX_COMMIT},
        "sha256": {
            "holdout_intra2.py": sha256(Path(__file__).resolve()),
            "claude/intra2.py": sha256(ENGINE_PATH),
            "codex/intra2.py": sha256(CODEX_PATH),
            "HOLDOUT.md": sha256(PLAN),
            "scripts/study_extract_intra2_holdout.py": sha256(EXTRACT_SCRIPT),
            "extract MANIFEST.json": sha256(EXTRACT / "MANIFEST.json"),
            "book daily_streams.parquet": sha256(BOOK_STREAMS),
        },
        "versions": versions(),
        "cost_id": "desk-v1",
        "decision_size": "USD 3k DV01 per order, two orders a trade",
    }
    res |= run(EXTRACT, holdout_confirmed=True, streams=BOOK_STREAMS)
    if leaks := cost_leaks(res):
        print(f"refusing to write: cost fields {leaks}", file=sys.stderr)
        return 5
    text = json.dumps(res, indent=1, allow_nan=False) + "\n"
    report = report_md(res)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "results.json").open("x", encoding="utf-8") as fh:
        fh.write(text)
    with (OUT / "REPORT.md").open("x", encoding="utf-8") as fh:
        fh.write(report)
    d = res["decision"]
    print(f"INTRA-2 holdout A: {d['verdict']} ({d['reason']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
