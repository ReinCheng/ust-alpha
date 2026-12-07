#!/usr/bin/env python3
"""EMR-1 holdout (Claude, run once): H1 on the month ends E of 2023-03..2026-10.

Usage (from the repository root, once, after this file and the plan are committed)::

    uv run --locked python research/signals/EMR-1/holdout_emr1.py --run-holdout-once

Implements ``HOLDOUT.md`` (binding) with README definitions 1-10, sections 3, 5 and 7 and
Amendment 1. Reads only the holdout extract ``data/studies/emr1_holdout/``
(``scripts/study_extract_emr1_holdout.py``). The trade code is the round-1 code of
``codex/study.py`` (imported unchanged, shared by both round-1 studies and the blind replication):
``emr1_trades`` for H1 (ZF, registered clock, ES five minutes before), S1 (15:00 clock throughout,
ES 14:55) and S2 (ZN), and its report helpers for costs, statistics, benchmark (b), the slope and
the descriptions. This file adds only:

- the window filter: month ends E with E's date in 2023-03..2026-10, every calendar month listed
  once (an excluded month stays listed with its reason);
- the holdout gates of README section 7 (1-3, decision at ``desk-v1``, USD 3k DV01 per order);
- the items HOLDOUT.md reports beside the decision that round 1 did not compute: the mean and NW t
  without the five best trades, and Holm's one-sided adjustment over S1-S3;
- the report. Gross, ``desk-v1`` net and ``tick-v1`` net only: no field holding a cost per trade,
  its USD value or a cost ratio is written (``scrub``), and the per-trade table holds month, E,
  E+1, side and gross only (no price).

Refuses to run without ``--run-holdout-once``, when ``holdout/results.json`` or
``holdout/REPORT.md`` exists, or when the code, plan or extract script differ from the committed
HEAD. Records the commit hash and the SHA-256 of the scripts, the plan and the extract manifest.
"""

import argparse
import datetime as dt
import hashlib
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
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type Json = dict[str, Any]
type Window = tuple[dt.date, dt.date]

HERE: Final = Path(__file__).resolve().parent
STUDY: Final = HERE / "codex" / "study.py"
EXTRACT_SCRIPT: Final = REPO_ROOT / "scripts" / "study_extract_emr1_holdout.py"
PLAN: Final = HERE / "HOLDOUT.md"
EXTRACT: Path = DATA_DIR / "studies" / "emr1_holdout"  # module-level so the tests can move it
OUT: Path = HERE / "holdout"  # module-level so the tests can point the guard elsewhere
RUN_FLAG: Final = "--run-holdout-once"
WINDOW: Final[Window] = (dt.date(2023, 3, 1), dt.date(2026, 10, 31))  # E's date, 2023-03..2026-10
SPAN: Final = ("2023-02-15", "2026-11-20")  # the extract's sessions (HOLDOUT.md)
HOLDOUT_DATES: Final = ["2023-03-20", "2026-11-20"]  # configs/holdouts.toml [emr1] holdout
DECISION_K: Final = 3.0  # USD k DV01 per order (desk-v1 at the decision size)
T_WATCH: Final = 1.0
MIN_LONG: Final = 5
BEST_N: Final = 5
COST_KEY: Final = re.compile(r"cost", re.IGNORECASE)
COMMITTED: Final = (
    "research/signals/EMR-1/holdout_emr1.py",
    "research/signals/EMR-1/test_holdout_emr1.py",
    "research/signals/EMR-1/HOLDOUT.md",
    "research/signals/EMR-1/README.md",
    "research/signals/EMR-1/codex/study.py",
    "scripts/study_extract_emr1_holdout.py",
    "scripts/study_extract_emr1.py",
    "src/ustalpha/eval/desk_cost.py",
    "configs/holdouts.toml",
)


def _load_study() -> ModuleType:
    """Import the round-1 Codex study unchanged."""
    spec = importlib.util.spec_from_file_location("emr1_codex_study_for_holdout", STUDY)
    if spec is None or spec.loader is None:
        msg = f"cannot import {STUDY}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S: Final = _load_study()


# ----------------------------------------------------------------------------------------------
# Extract reader
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExtractReader:
    """The part of the ``ustalpha.studies.emr1`` interface the round-1 helpers use."""

    directory: Path

    def study_dir(self) -> Path:
        """The extract directory."""
        return self.directory


@contextmanager
def reading(directory: Path) -> Iterator[None]:
    """Point the round-1 module's extract reader (ticks, quality rows) at ``directory``."""
    saved = S.emr1
    S.emr1 = ExtractReader(directory)
    try:
        yield
    finally:
        S.emr1 = saved


@dataclass(frozen=True, slots=True, kw_only=True)
class Extract:
    """The tables of an EMR-1 extract (round 1 or holdout)."""

    directory: Path
    manifest: Json
    zf: pd.DataFrame
    zn: pd.DataFrame
    es: pd.DataFrame
    rolls: pd.DataFrame
    calendar: tuple[dt.date, ...]


def load_extract(directory: Path) -> Extract:
    """Read an EMR-1 extract and check its row counts against its manifest."""
    manifest: Json = json.loads((directory / "MANIFEST.json").read_text())
    study = manifest.get("study")
    if study not in {"EMR-1", "EMR-1 holdout"}:
        msg = f"{directory} is not an EMR-1 extract (study {study!r})"
        raise ValueError(msg)
    if study == "EMR-1 holdout" and (
        manifest.get("span") != list(SPAN) or manifest["windows"]["holdout"] != HOLDOUT_DATES
    ):
        msg = f"{directory}: span or holdout differs from HOLDOUT.md"
        raise ValueError(msg)
    tables = {
        "bars_1m/ZF": directory / "bars_1m" / "root=ZF" / "part.parquet",
        "bars_1m/ZN": directory / "bars_1m" / "root=ZN" / "part.parquet",
        "xbars_1m/ES": directory / "xbars_1m" / "root=ES" / "part.parquet",
    }
    frames = {label: pd.read_parquet(path) for label, path in tables.items()}
    for label, frame in frames.items():
        if len(frame) != manifest["counts"][label]:
            msg = f"{label}: {len(frame)} rows, manifest says {manifest['counts'][label]}"
            raise ValueError(msg)
    sessions = pd.read_parquet(directory / "sessions.parquet")
    return Extract(
        directory=directory,
        manifest=manifest,
        zf=frames["bars_1m/ZF"],
        zn=frames["bars_1m/ZN"],
        es=frames["xbars_1m/ES"],
        rolls=pd.read_parquet(directory / "rolls.parquet"),
        calendar=tuple(sorted(pd.to_datetime(sessions["session_date"]).dt.date.unique())),
    )


# ----------------------------------------------------------------------------------------------
# Window filter, ledgers, gates
# ----------------------------------------------------------------------------------------------


def in_window(ledger: pd.DataFrame, window: Window, label: str) -> pd.DataFrame:
    """Rows whose month end E falls in ``window``; each calendar month of it listed exactly once.

    A month without a joint mark (no E) is kept by its month label, with its exclusion reason.
    """
    first, last = window
    months = pd.period_range(first, last, freq="M").astype(str).tolist()
    e_ok = [
        e is None or (not isinstance(e, dt.date) and pd.isna(e)) or first <= e <= last
        for e in ledger["e"]
    ]
    kept = ledger.loc[ledger["month"].isin(months) & np.array(e_ok, dtype=bool)]
    if kept["month"].tolist() != months:
        msg = f"ledger months differ from the window's {months[0]}..{months[-1]}"
        raise ValueError(msg)
    bad = [
        m
        for m, e in zip(kept["month"], kept["e"], strict=True)
        if isinstance(e, dt.date) and f"{e:%Y-%m}" != m
    ]
    if bad:
        msg = f"month end outside its own month: {bad}"
        raise ValueError(msg)
    return kept.reset_index(drop=True).assign(window=label)


def traded(ledger: pd.DataFrame) -> pd.DataFrame:
    """Rows with a trade (no exclusion reason)."""
    out: pd.DataFrame = S._traded(ledger)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Ledgers:
    """H1, S1 and S2 on one window with costs, and the marks they were built from."""

    h1: pd.DataFrame
    s1: pd.DataFrame
    s2: pd.DataFrame
    h1_marks: Mapping[str, Any]
    s1_marks: Mapping[str, Any]


def build_ledgers(ex: Extract, window: Window, label: str) -> Ledgers:
    """The round-1 trade function on ``ex`` for H1, S1 and S2, filtered to ``window``, costed."""
    start, end = window

    def ledger(rates: pd.DataFrame, root: str, clock: str, es_mark: str) -> pd.DataFrame:
        rows = S.emr1_trades(
            rates, ex.es, root=root, clock=clock, es_mark=es_mark, start=start, end=end
        )
        return in_window(rows, window, label)

    h1 = ledger(ex.zf, "ZF", "registered", "clock-5")
    s1 = ledger(ex.zf, "ZF", "15:00", "14:55")
    s2 = ledger(ex.zn, "ZN", "registered", "clock-5")
    h1_marks = S._market_marks(ex.zf, ex.es, "registered", "clock-5")
    s1_marks = S._market_marks(ex.zf, ex.es, "15:00", "14:55")
    s2_marks = S._market_marks(ex.zn, ex.es, "registered", "clock-5")
    with reading(ex.directory):
        ticks = S._tick_definitions()
    models = desk_cost.load(ex.directory / "desk_cost.toml")
    zf_round_trip = 2 * models["ZF"].order_cost_bp(DECISION_K)
    zn_round_trip = 2 * models["ZN"].order_cost_bp(DECISION_K)
    return Ledgers(
        h1=S._costs(h1, h1_marks, ticks, "ZF", zf_round_trip),
        s1=S._costs(s1, s1_marks, ticks, "ZF", zf_round_trip),
        s2=S._costs(s2, s2_marks, ticks, "ZN", zn_round_trip),
        h1_marks=h1_marks,
        s1_marks=s1_marks,
    )


def _finite(x: float | None) -> float | None:
    return x if x is not None and math.isfinite(x) else None


def gates(trades: pd.DataFrame) -> Json:
    """README section 7, holdout gates 1-3 on H1's ``desk-v1`` net trades in date order.

    1. mean net <= 0 -> rejected; 2. NW t of the net series < 1.0 -> rejected; 3. mean net of the
    long trades (ES fell, side +1) <= 0 -> rejected, applied only with at least five long trades;
    otherwise watch (use: forward watch). An undefined mean or t rejects.
    """
    net = trades["net_bp"].to_numpy(dtype=np.float64)
    longs = trades.loc[trades["side"].eq(1).to_numpy(dtype=bool), "net_bp"]
    long_net = longs.to_numpy(dtype=np.float64)
    mean = _finite(float(net.mean())) if len(net) else None
    t = _finite(S._nw_t(net))
    long_mean = _finite(float(long_net.mean())) if len(long_net) else None
    failed: list[str] = []
    if mean is None or mean <= 0:
        failed.append("1: mean net <= 0")
    if t is None or t < T_WATCH:
        failed.append(f"2: NW t of the net series < {T_WATCH}")
    if len(long_net) >= MIN_LONG:
        gate3 = "pass" if long_mean is not None and long_mean > 0 else "fail"
        if gate3 == "fail":
            failed.append("3: mean net of the long trades <= 0")
        note = None
    else:
        gate3 = "not applied"
        note = (
            f"only {len(long_net)} long trades (fewer than {MIN_LONG}): the conditional leg "
            "could not be checked"
        )
    verdict = "rejected" if failed else "watch"
    return {
        "verdict": verdict,
        "use": "forward watch" if verdict == "watch" else "none",
        "trades": len(net),
        "gate_1_mean_net_bp": mean,
        "gate_2_nw_t": t,
        "gate_2_nw_lag": S._lag(len(net)) if len(net) > 1 else None,
        "gate_3_long_trades": len(long_net),
        "gate_3_long_mean_net_bp": long_mean,
        "gate_3": gate3,
        "gate_3_note": note,
        "failed_gates": failed,
        "rule": gates.__doc__,
    }


# ----------------------------------------------------------------------------------------------
# Reports beside the decision
# ----------------------------------------------------------------------------------------------


def scrub(obj: Any) -> Any:
    """Drop every key naming a cost (per-trade cost, its USD value, cost ratios), recursively."""
    if isinstance(obj, Mapping):
        return {k: scrub(v) for k, v in obj.items() if not COST_KEY.search(str(k))}
    if isinstance(obj, list | tuple):
        return [scrub(v) for v in obj]
    return obj


def without_best(trades: pd.DataFrame, key: str, k: int = BEST_N) -> Json:
    """Statistics of ``key`` with the ``k`` best trades removed (rest in date order)."""
    values = trades[key].to_numpy(dtype=np.float64)
    drop = np.argsort(-values, kind="stable")[:k]
    keep = np.setdiff1d(np.arange(len(values)), drop)
    out: Json = dict(S._stats(pd.Series(values[keep], dtype=float)))
    out["removed_months"] = sorted(trades["month"].iloc[drop].tolist())
    return out


def p_one_sided(t: float | None, *, positive: bool) -> float | None:
    """Normal one-sided p of a t statistic (upper tail if ``positive``, else lower)."""
    if t is None or not math.isfinite(t):
        return None
    z = t if positive else -t
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(pvalues: Mapping[str, float | None]) -> dict[str, float]:
    """Holm step-down adjusted p values; an undefined p counts as 1."""
    m = len(pvalues)
    ordered = sorted(pvalues.items(), key=lambda kv: 1.0 if kv[1] is None else kv[1])
    out: dict[str, float] = {}
    running = 0.0
    for i, (name, p) in enumerate(ordered):
        running = max(running, min(1.0, (m - i) * (1.0 if p is None else p)))
        out[name] = running
    return out


def secondary_family(s1: Json, s2: Json, s3: Json) -> Json:
    """S1-S3 one-sided tests with Holm's adjustment (README section 5; never decide)."""
    tests = {
        "s1_clock_15h": (s1["desk_v1_net"]["nw_t"], True, "mean desk-v1 net > 0"),
        "s2_zn": (s2["desk_v1_net"]["nw_t"], True, "mean desk-v1 net > 0"),
        "s3_slope": (s3["nw_t"], False, "slope of ZF on the ES month < 0"),
    }
    raw = {k: p_one_sided(t, positive=pos) for k, (t, pos, _) in tests.items()}
    adjusted = holm(raw)
    return {
        k: {
            "alternative": alt,
            "nw_t": t,
            "p_one_sided_normal": raw[k],
            "p_holm": adjusted[k],
            "holm_reject_at_5pct": adjusted[k] <= 0.05,
        }
        for k, (t, _, alt) in tests.items()
    }


def trade_table(ledger: pd.DataFrame) -> list[Json]:
    """Every trade: month, E, E+1, side and gross yield bp (no price, no cost, no net)."""
    rows = traded(ledger)
    return [
        {
            "month": str(month),
            "e": str(e),
            "e_plus_1": str(e1),
            "side": int(side),
            "gross_bp": float(gross),
        }
        for month, e, e1, side, gross in rows[
            ["month", "e", "e_plus_1", "side", "gross_bp"]
        ].itertuples(index=False, name=None)
    ]


def run(
    directory: Path,
    window: Window = WINDOW,
    *,
    label: str = "holdout",
    holdout_confirmed: bool = False,
) -> Json:
    """Decision and every reported item of one window of an EMR-1 extract (no file written).

    The tests call this on the round-1 extract for the development and validation windows. The
    holdout window or the holdout extract is refused unless ``holdout_confirmed`` (set only by
    ``main`` after its guards).
    """
    if not holdout_confirmed and (window == WINDOW or directory.resolve() == EXTRACT.resolve()):
        msg = f"the holdout runs only through main() with {RUN_FLAG}"
        raise PermissionError(msg)
    ex = load_extract(directory)
    led = build_ledgers(ex, window, label)
    h1 = traded(led.h1)
    s1_summary = S._trade_summary(traded(led.s1))
    s2_summary = S._trade_summary(traded(led.s2))
    s3 = S._slope(h1)
    rows = S._descriptive_rows(h1, led.h1_marks, ex.zf)
    descriptions: Json = dict(S._descriptions(rows))
    descriptions["es_mark_sign_disagreements_14h55_vs_15h55"] = S._sign_differences(
        led.h1, led.s1_marks["15:00"]
    )
    with reading(ex.directory):
        quality = S._quality_audit(led.h1)
    h1_report: Json = {
        **S._trade_summary(h1),
        "benchmark_b": S._benchmark(h1),
        "without_best_five": {
            "desk_v1_net": without_best(h1, "net_bp"),
            "gross": without_best(h1, "gross_bp"),
        },
    }
    out: Json = {
        "manifest_counts": ex.manifest["counts"],
        "window_e": [str(window[0]), str(window[1])],
        "decision": gates(h1),
        "h1": h1_report,
        "secondaries": {
            "s1_clock_15h": s1_summary,
            "s2_zn": s2_summary,
            "s3_slope": s3,
            "holm_one_sided": secondary_family(s1_summary, s2_summary, s3),
        },
        "descriptions": descriptions,
        "audits": {
            "h1_calendar_and_exclusions": S._coverage_audit(
                led.h1, led.h1_marks, ex.calendar, ex.zf
            ),
            "h1_quality_rows_touching_e_or_exit": quality,
            "h1_rolls": S._roll_audit(h1, led.h1_marks, ex.rolls, "ZF"),
        },
        "trades": trade_table(led.h1),
    }
    cleaned: Json = clean(scrub(out))
    return cleaned


# ----------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------


def clean(obj: Any) -> Any:
    """JSON-ready copy: dates as ISO text, numpy scalars as Python, NaN and NA as None."""
    if isinstance(obj, Mapping):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    return _clean_scalar(obj)


def _clean_scalar(obj: Any) -> str | int | float | bool | None:
    out: str | int | float | bool | None
    if obj is None or obj is pd.NA or obj is pd.NaT:
        out = None
    elif isinstance(obj, bool | np.bool_):
        out = bool(obj)
    elif isinstance(obj, int | np.integer):
        out = int(obj)
    elif isinstance(obj, float | np.floating):
        out = float(obj) if math.isfinite(float(obj)) else None
    elif isinstance(obj, dt.date | dt.time):
        out = obj.isoformat()
    elif isinstance(obj, str):
        out = obj
    else:
        msg = f"cannot serialise {type(obj).__name__}"
        raise TypeError(msg)
    return out


def to_json(res: Json) -> str:
    """The results file text (strict: NaN or unknown types raise before anything is written)."""
    return json.dumps(res, indent=1, allow_nan=False) + "\n"


def _f(x: Any, nd: int = 3) -> str:
    return "n/a" if x is None else f"{x:+.{nd}f}"


def _stats_row(name: str, s: Mapping[str, Any]) -> str:
    return (
        f"| {name} | {s['n']} | {_f(s['mean_bp'])} | {_f(s['median_bp'])} | {_f(s['sd_bp'])} "
        f"| {_f(s['hit_rate'], 2)} | {_f(s['nw_t'], 2)} | {_f(s['annualized_sharpe'], 2)} "
        f"| {_f(s['mean_usd_per_trade'], 0)} |"
    )


STATS_HEAD: Final = [
    "| series | trades | mean bp | median bp | s.d. bp | hit | NW t | Sharpe (sqrt 12) "
    "| USD/trade at 3k |",
    "|---|---|---|---|---|---|---|---|---|",
]


def report_md(res: Json) -> str:
    """The REPORT.md text."""
    d, h1, sec, desc = res["decision"], res["h1"], res["secondaries"], res["descriptions"]
    lines = [
        "# EMR-1 · Holdout result (run once)",
        "",
        f"Run {res['run_at_utc']} by `holdout_emr1.py` at commit `{res['git_head']}`; plan",
        "`HOLDOUT.md`; decision README section 7 (holdout gates 1-3) on H1 at `desk-v1`, USD 3k "
        "DV01 per order, two orders a trade.",
        f"Month ends E in {res['window_e'][0]}..{res['window_e'][1]}: {d['trades']} trades.",
        "",
        f"**Verdict: {d['verdict']}** (use: {d['use']}).",
        "",
        f"- gate 1, mean net per trade: {_f(d['gate_1_mean_net_bp'])} bp",
        f"- gate 2, NW t of the net series (lag {d['gate_2_nw_lag']}): {_f(d['gate_2_nw_t'], 2)}",
        f"- gate 3, long trades (ES fell): {d['gate_3_long_trades']}, mean net "
        f"{_f(d['gate_3_long_mean_net_bp'])} bp: {d['gate_3']}"
        + (f" ({d['gate_3_note']})" if d["gate_3_note"] else ""),
        f"- failed gates: {', '.join(d['failed_gates']) or 'none'}",
        "",
        "## H1 (ZF, 16:00 clock; yield bp per trade at USD 3k DV01)",
        "",
        *STATS_HEAD,
        _stats_row("gross", h1["gross"]),
        _stats_row("desk-v1 net", h1["desk_v1_net"]),
        _stats_row("tick-v1 net (stress)", h1["tick_v1_net"]),
        _stats_row("long (ES fell), net", h1["long"]["desk_v1_net"]),
        _stats_row("short (ES rose), net", h1["short"]["desk_v1_net"]),
        _stats_row(
            "benchmark (b) constant short, net", h1["benchmark_b"]["constant_short"]["desk_v1_net"]
        ),
        _stats_row("H1 minus (b)", h1["benchmark_b"]["h1_minus_constant_short"]),
        _stats_row("net without the five best", h1["without_best_five"]["desk_v1_net"]),
        "",
    ]
    net = h1["desk_v1_net"]
    best, worst = net["best_trade"] or {}, net["worst_trade"] or {}
    loyo = net["leave_one_year_out_nw_t_range"]
    lines += [
        f"Best trade {best.get('month')} ({_f(best.get('pnl_bp'))} bp net; mean without it "
        f"{_f(best.get('mean_without_bp'))}); worst {worst.get('month')} "
        f"({_f(worst.get('pnl_bp'))}; mean without it {_f(worst.get('mean_without_bp'))}). "
        f"Leave-one-year-out NW t of the net: "
        + (f"{_f(loyo[0], 2)} to {_f(loyo[1], 2)}." if loyo else "n/a."),
        "Five best trades removed: "
        + ", ".join(h1["without_best_five"]["desk_v1_net"]["removed_months"])
        + ".",
        "",
        "By year (desk-v1 net):",
        "",
        *STATS_HEAD,
        *(_stats_row(y, v["desk_v1_net"]) for y, v in h1["by_year"].items()),
        "",
        "## Secondaries (README section 5; never decide; Holm one-sided over three)",
        "",
        "| test | alternative | statistic | NW t | p one-sided | p Holm |",
        "|---|---|---|---|---|---|",
    ]
    hf = sec["holm_one_sided"]
    stat = {
        "s1_clock_15h": f"net {_f(sec['s1_clock_15h']['desk_v1_net']['mean_bp'])} bp "
        f"({sec['s1_clock_15h']['desk_v1_net']['n']} trades)",
        "s2_zn": f"net {_f(sec['s2_zn']['desk_v1_net']['mean_bp'])} bp "
        f"({sec['s2_zn']['desk_v1_net']['n']} trades)",
        "s3_slope": f"{_f(sec['s3_slope']['slope_bp_per_10pct'])} bp per 10% ES "
        f"({sec['s3_slope']['n']} trades)",
    }
    names = {"s1_clock_15h": "S1 15:00 clock", "s2_zn": "S2 ZN", "s3_slope": "S3 slope"}
    lines += [
        f"| {names[k]} | {v['alternative']} | {stat[k]} | {_f(v['nw_t'], 2)} "
        f"| {_f(v['p_one_sided_normal'], 3)} | {_f(v['p_holm'], 3)} |"
        for k, v in hf.items()
    ]
    split, rho = desc["10h_split"], desc["stock_bond_correlation"]
    signs = desc["es_mark_sign_disagreements_14h55_vs_15h55"]
    lines += [
        "",
        "## Descriptions (not tests)",
        "",
        *STATS_HEAD,
        _stats_row("gross, E mark to 10:00 on E+1", split["entry_to_10h"]),
        _stats_row("gross, 10:00 to the E+1 mark", split["10h_to_exit"]),
        _stats_row("net, stock-bond correlation > 0", rho["positive"]["desk_v1_net"]),
        _stats_row("net, stock-bond correlation < 0", rho["negative"]["desk_v1_net"]),
        _stats_row("net, quarter-end months", desc["quarter_end"]["desk_v1_net"]),
        _stats_row("net, other months", desc["other_months"]["desk_v1_net"]),
        "",
        f"ES marks 14:55 and 15:55 give different signs in {signs['different_count']} of "
        f"{signs['n_compared']} months ({', '.join(signs['different_months']) or 'none'}).",
        "",
        "## Every trade (gross yield bp; side +1 long ZF, -1 short)",
        "",
        "| month | E | E+1 | side | gross bp |",
        "|---|---|---|---|---|",
        *(
            f"| {t['month']} | {t['e']} | {t['e_plus_1']} | {t['side']:+d} | {_f(t['gross_bp'])} |"
            for t in res["trades"]
        ),
        "",
        "Exclusions, calendar moves, quality rows touching E or E+1, rolls, S1 and S2 in full, "
        "long and short by cost view, by year: `results.json`. Only gross, `desk-v1` net and "
        "`tick-v1` net are written; no cost per trade.",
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
            return f"refusing: {name} exists; the EMR-1 holdout has already run"
    return None


def git(*args: str) -> str:
    """Output of a read-only git command at the repository root."""
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def uncommitted() -> str | None:
    """Why the committed files are not exactly HEAD's (None when they are)."""
    dirty = git("status", "--porcelain", "--untracked-files=all", "--", *COMMITTED)
    if dirty:
        return f"refusing: commit the plan and code first:\n{dirty}"
    tracked = set(git("ls-files", "--", *COMMITTED).splitlines())
    if missing := [p for p in COMMITTED if p not in tracked]:
        return f"refusing: not committed: {missing}"
    return None


def sha256(path: Path) -> str:
    """SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the holdout once and write ``holdout/results.json`` and ``holdout/REPORT.md``."""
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
    res: Json = {
        "study": "EMR-1",
        "run": "holdout, run once (HOLDOUT.md)",
        "run_at_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_head": git("rev-parse", "HEAD"),
        "sha256": {
            "holdout_emr1.py": sha256(Path(__file__).resolve()),
            "codex/study.py": sha256(STUDY),
            "scripts/study_extract_emr1_holdout.py": sha256(EXTRACT_SCRIPT),
            "HOLDOUT.md": sha256(PLAN),
            "extract MANIFEST.json": sha256(EXTRACT / "MANIFEST.json"),
        },
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_size": "USD 3k DV01 per order, two orders a trade",
        "units": "yield bp per trade per USD 3k DV01 of ZF (ZN in S2); USD = bp x 3000",
    }
    res |= run(EXTRACT, holdout_confirmed=True)
    text = to_json(res)
    report = report_md(res)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "results.json").open("x", encoding="utf-8") as fh:
        fh.write(text)
    with (OUT / "REPORT.md").open("x", encoding="utf-8") as fh:
        fh.write(report)
    d = res["decision"]
    print(
        f"EMR-1 holdout: {d['trades']} trades, mean net {_f(d['gate_1_mean_net_bp'])} bp, "
        f"NW t {_f(d['gate_2_nw_t'], 2)}, long {d['gate_3_long_trades']}: {d['verdict']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
