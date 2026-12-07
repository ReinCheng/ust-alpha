#!/usr/bin/env python3
"""OPS-1 holdout (Claude, run once): H1 and R1 on Treasury buybacks of nominal coupons.

Usage (from the repository root, once, after this file is committed)::

    uv run --locked python research/signals/OPS-1/holdout_ops1.py --run-holdout-once

Implements ``HOLDOUT.md`` (binding) with README definitions 2-8, Amendments 1-4 and section 7.4.
Reads only the holdout extract ``data/studies/ops1_holdout/``
(``scripts/study_extract_ops1_holdout.py``). The pair code is the round-1 and round-2 code
(``claude/study.py`` through ``claude_r2/round2.py``, imported unchanged): sector map, coverage,
purchased futures, hedge, entry and exit marks, leg and pair returns, ``desk-v1`` and ``tick-v1``
costs, statistics and benchmark (b). This file adds only the buyback adapter:

- ``maturity_bucket`` "a to b" (units Mo or Y, decimals allowed, years = 12 calendar months, so
  7.5Y = 90 months) -> ``maturityRangeStart`` = operation date + a, ``maturityRangeEnd`` =
  operation date + b (calendar months; a day past the month's end is clamped to its last day);
- exit clock = ``operation_close_time_est`` (New York) on the operation date, so the exit price is
  the close of the bar starting one minute before it (round-1 ``bar_close_before``);
- direction +1 (the Treasury buys); all buybacks of a day are combined (round-1 ``day_pairs``).

Decision (section 7.4, for H1 and R1 separately): mean ``desk-v1`` net per pair <= 0 -> reject;
otherwise validated if the NW t of the daily net series of all eligible days (every buyback date,
flat days zero; Amendment 2) is >= 1.0, else watch. Everything else is reported beside it.

Refuses to run without ``--run-holdout-once``, when ``holdout/results.json`` exists, or when the
code or plan files differ from the committed HEAD. Writes ``holdout/results.json`` (aggregates and
per-pair returns, no price and no cost parameter) and ``holdout/REPORT.md``.
"""

import argparse
import calendar
import contextlib
import datetime as dt
import hashlib
import importlib.util
import json
import math
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type Json = dict[str, Any]

HERE: Final = Path(__file__).resolve().parent
ROUND2: Final = HERE / "claude_r2" / "round2.py"
EXTRACT: Final = DATA_DIR / "studies" / "ops1_holdout"
OUT: Path = HERE / "holdout"  # module-level so the tests can point the guard elsewhere
RUN_FLAG: Final = "--run-holdout-once"
WINDOW: Final = (dt.date(2024, 5, 1), dt.date(2026, 11, 20))
SPAN: Final = ("2024-04-01", "2026-11-20")
SECURITY_TYPE: Final = "Nominal Coupons"
OPERATION_TYPES: Final = ("Liquidity Support", "Cash Management")
T_VALIDATED: Final = 1.0
GROUP_MIN_TICK: Final = 5  # as round 2: tick-v1 per pair not written for smaller groups
BUCKET_RE: Final = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(Mo|Y)\s+to\s+(\d+(?:\.\d+)?)\s*(Mo|Y)\s*$")
COMMITTED: Final = (
    "research/signals/OPS-1/holdout_ops1.py",
    "research/signals/OPS-1/test_holdout_ops1.py",
    "research/signals/OPS-1/HOLDOUT.md",
    "research/signals/OPS-1/README.md",
    "research/signals/OPS-1/claude/study.py",
    "research/signals/OPS-1/claude_r2/round2.py",
    "scripts/study_extract_ops1_holdout.py",
)


def _load_round2() -> ModuleType:
    """Import the round-2 script unchanged (it imports the round-1 study as ``.B``)."""
    spec = importlib.util.spec_from_file_location("ops1_claude_r2_for_holdout", ROUND2)
    if spec is None or spec.loader is None:
        msg = f"cannot import {ROUND2}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R: Final = _load_round2()
B: Final = R.B


# ----------------------------------------------------------------------------------------------
# Buyback adapter
# ----------------------------------------------------------------------------------------------


def term_months(value: str, unit: str) -> int:
    """Whole calendar months of a bucket end: ``Mo`` as is, ``Y`` times 12 (7.5Y = 90)."""
    match unit:
        case "Mo":
            x = float(value)
        case "Y":
            x = 12 * float(value)
        case _:
            msg = f"unknown term unit {unit!r}"
            raise ValueError(msg)
    n = round(x)
    if abs(x - n) > 1e-9:
        msg = f"{value}{unit} is not a whole number of months"
        raise ValueError(msg)
    return n


def parse_bucket(bucket: str) -> tuple[int, int]:
    """``maturity_bucket`` "a to b" as (a, b) in months from the operation date."""
    m = BUCKET_RE.match(bucket)
    if m is None:
        msg = f"unparseable maturity_bucket {bucket!r}"
        raise ValueError(msg)
    lo, hi = term_months(m[1], m[2]), term_months(m[3], m[4])
    if not 0 <= lo < hi:
        msg = f"maturity_bucket {bucket!r}: start must be below the end"
        raise ValueError(msg)
    return lo, hi


def add_calendar_months(day: dt.date, months: int) -> dt.date:
    """``day`` plus ``months`` calendar months (past a month's end: its last day)."""
    y, m = divmod(day.month - 1 + months, 12)
    year, month = day.year + y, m + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def bucket_range(day: dt.date, bucket: str) -> tuple[dt.date, dt.date]:
    """The range start and end (maturityRangeStart, maturityRangeEnd) of a buyback on ``day``."""
    lo, hi = parse_bucket(bucket)
    return add_calendar_months(day, lo), add_calendar_months(day, hi)


def parse_close_time(text: str) -> dt.time:
    """``operation_close_time_est`` ("02:00 PM", New York clock) as a time."""
    return dt.datetime.strptime(text.strip(), "%I:%M %p").time()


@dataclass(frozen=True, slots=True, kw_only=True)
class Meta:
    """What the reports split by: operation type and bucket of one buyback."""

    op_type: str
    bucket: str


def buyback_ops(
    rows: pd.DataFrame, window: tuple[dt.date, dt.date] = WINDOW
) -> tuple[dict[dt.date, list[Any]], dict[str, Meta]]:
    """Holdout buybacks as round-1 ``Op`` records grouped by day, and each one's type and bucket.

    Every row must pass the HOLDOUT.md filter (nominal coupons, Liquidity Support or Cash
    Management, date in the window, par accepted > 0); a row that does not is an error, not a skip.
    """
    by_day: dict[dt.date, list[Any]] = {}
    meta: dict[str, Meta] = {}
    for i, r in enumerate(rows.itertuples(index=False)):
        day = dt.date.fromisoformat(str(r.operation_date))
        accepted = float(pd.to_numeric(str(r.total_par_amt_accepted), errors="coerce"))
        ok = (
            str(r.security_type) == SECURITY_TYPE
            and str(r.operation_type) in OPERATION_TYPES
            and window[0] <= day <= window[1]
            and accepted > 0
        )
        if not ok:
            msg = f"buyback row {i} ({day}) fails the HOLDOUT.md filter"
            raise ValueError(msg)
        bucket = str(r.maturity_bucket)
        start, end = bucket_range(day, bucket)
        op_id = f"BB{day:%Y%m%d}-{i}"
        op = B.Op(
            op_id=op_id,
            date=day,
            close=parse_close_time(str(r.operation_close_time_est)),
            start=start,
            end=end,
            direction=1,
            accepted=accepted,
            kind=str(r.operation_type),
        )
        by_day.setdefault(day, []).append(op)
        meta[op_id] = Meta(op_type=str(r.operation_type), bucket=bucket)
    return dict(sorted(by_day.items())), meta


def is_coupon_auction(row: Mapping[str, str]) -> bool:
    """A nominal note or bond auction (TIPS and FRNs excluded)."""
    return (
        row["security_type"] in {"Note", "Bond"}
        and row["inflation_index_security"] == "No"
        and row["floating_rate"] == "No"
    )


# ----------------------------------------------------------------------------------------------
# Extract reader (the round-1 loaders, pointed at an extract directory)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExtractReader:
    """The ``ustalpha.studies.ops1`` reader interface over any OPS-1 extract directory."""

    directory: Path

    def bars_1m(self, root: str) -> pd.DataFrame:
        """1-minute bars (front and second contract, all hours) of ``root``."""
        if root not in B.ROOTS:
            msg = f"unknown root {root!r}"
            raise ValueError(msg)
        return pd.read_parquet(self.directory / "bars_1m" / f"root={root}" / "part.parquet")

    def rolls(self) -> pd.DataFrame:
        """Front and second contract per root and session."""
        return pd.read_parquet(self.directory / "rolls.parquet")

    def instruments(self) -> pd.DataFrame:
        """The instrument reference table."""
        return pd.read_parquet(self.directory / "instruments.parquet")

    def sessions(self) -> pd.DataFrame:
        """CME sessions (ZN)."""
        return pd.read_parquet(self.directory / "sessions.parquet")

    def fed_tsy_ops(self) -> pd.DataFrame:
        """The Fed operation table (development and validation extract only)."""
        return pd.read_csv(self.directory / "ops" / "fed_tsy_ops.csv", dtype=str)


@contextlib.contextmanager
def reading(directory: Path) -> Iterator[None]:
    """Point the round-1 module's data reader at ``directory`` for the duration."""
    saved = B.ops1
    B.ops1 = ExtractReader(directory)
    try:
        yield
    finally:
        B.ops1 = saved


def load_market(directory: Path) -> Any:
    """Round-1 ``Market`` (bars, contracts, fronts, sessions) from an extract directory."""
    with reading(directory):
        return B.load_market()


def load_tsy_ops(directory: Path) -> list[Any]:
    """Round-1 ``Op`` records of the Fed operation table of an extract directory."""
    with reading(directory):
        ops, _ = B.parse_tsy_ops()
    return list(ops)


# ----------------------------------------------------------------------------------------------
# Rules (round-1 pricing and round-2 scoring)
# ----------------------------------------------------------------------------------------------


def price_specs(
    specs: Sequence[Any], mkt: Any, cost: Mapping[str, Any], window: str
) -> tuple[pd.DataFrame, dict[tuple[dt.date, str], str], dict[tuple[dt.date, str], Any]]:
    """Round-1 ``price_all`` for one named window: pair table, untraded reasons, priced legs."""
    rows, untraded, priced = [], {}, {}
    for sp in specs:
        px = B.price_pair(mkt, sp.date, sp.f, sp.g, sp.exit_clock)
        if isinstance(px, str):
            untraded[(sp.date, sp.f)] = px
            continue
        rows.append(B.pair_row(sp, px, window, cost))
        priced[(sp.date, sp.f)] = px
    if not rows:
        msg = "no tradable pair: check the extract before the holdout run"
        raise ValueError(msg)
    return pd.DataFrame(rows), untraded, priced


def select_r1(frame: pd.DataFrame) -> pd.DataFrame:
    """R1 (Amendment 4): H1's pairs whose purchased future is UB (round-2 ``is_ub``)."""
    keep = np.array([bool(R.is_ub(r)) for r in frame.itertuples(index=False)], dtype=bool)
    return frame[keep].reset_index(drop=True) if len(frame) else frame


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluated:
    """Both rules on one set of operation days."""

    days: list[dt.date]
    pairs: pd.DataFrame  # round-1 pair table
    priced: Mapping[tuple[dt.date, str], Any]
    untraded: Mapping[tuple[dt.date, str], str]
    skipped: Mapping[tuple[dt.date, str], str]
    op_cover: Mapping[str, list[str]]
    frames: Mapping[str, pd.DataFrame]  # H1 and R1 scored by round 2
    rebuild_gap_bp: Mapping[str, float]


def evaluate(
    by_day: Mapping[dt.date, Sequence[Any]],
    mkt: Any,
    cost: Mapping[str, Any],
    *,
    window: str,
    span: tuple[dt.date, dt.date],
) -> Evaluated:
    """H1 and R1 on ``by_day``: round-1 specs and prices, round-2 scoring and reconciliation."""
    specs, skipped, op_cover = B.all_specs(by_day, mkt)
    pairs, untraded, priced = price_specs(specs, mkt, cost, window)
    inp = R.Inputs(
        mkt=mkt, by_day=by_day, pairs=pairs, priced=priced, cost=cost, win={window: span}, cal=[]
    )
    h1 = R.h1_like(inp, lambda r: True)
    gap = R.reconcile_h1(h1, pairs)
    return Evaluated(
        days=sorted(by_day),
        pairs=pairs,
        priced=priced,
        untraded=untraded,
        skipped=skipped,
        op_cover=op_cover,
        frames={"H1": h1, "R1": select_r1(h1)},
        rebuild_gap_bp=gap,
    )


def decide(mean_net_per_pair_bp: float, nw_t_daily: float) -> str:
    """Section 7.4: mean net per pair <= 0 (or undefined) -> reject; t >= 1.0 -> validated."""
    if not mean_net_per_pair_bp > 0:
        return "reject"
    return "validated" if nw_t_daily >= T_VALIDATED else "watch"


def decision(frame: pd.DataFrame, days: Sequence[dt.date], years: float) -> Json:
    """Round-2 decision statistics of one rule on the eligible days and its verdict."""
    stats: Json = R.window_stats(frame, days, years)
    mean, t = stats["net_bp_per_pair_desk"], stats["nw_t_daily_desk"]
    return {
        "verdict": decide(mean, t),
        "mean_net_bp_per_pair_desk": mean,
        "nw_t_daily_desk_all_eligible_days": t,
        "stats": stats,
    }


# ----------------------------------------------------------------------------------------------
# Reports beside the decision
# ----------------------------------------------------------------------------------------------


def span_years(a: dt.date, b: dt.date) -> float:
    """Length of [a, b] in years."""
    return ((b - a).days + 1) / 365.25


def group_stats(frame: pd.DataFrame, days: Sequence[dt.date], years: float) -> Json:
    """Round-2 window statistics of a subgroup on its own eligible days, USD at 3k DV01."""
    s: Json = dict(R.window_stats(frame, days, years))
    if s["pairs"] < GROUP_MIN_TICK:
        s = {k: v for k, v in s.items() if "tick" not in k}
    s["usd_per_pair_net_desk"] = s["net_bp_per_pair_desk"] * R.USD_PER_BP
    return s


def safe_diagnostics(frame: pd.DataFrame, days: Sequence[dt.date]) -> Json:
    """Round-2 diagnostics (five best days out, leave-one-year-out, overnight and intraday)."""
    try:
        out: Json = R.diagnostics(frame, days)
    except ValueError as e:
        return {"status": "not computable", "reason": str(e)}
    return out


def net_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """``frame`` with the desk net per pair."""
    return frame.assign(net=frame["gross_bp"] - frame["desk_cost_bp"])


def concentration(frame: pd.DataFrame, days: Sequence[dt.date]) -> Json:
    """Round-1 best and worst day over the eligible days (flat days zero)."""
    dnet = R.daily_on(net_frame(frame), "net", days)
    day = pd.DataFrame({"date": list(days), "year": [d.year for d in days], "net": dnet})
    out: Json = B.concentration(day, "net")
    traded = set(frame["date"])
    with_pair = dnet[np.array([d in traded for d in days], dtype=bool)]
    out["hit_rate_days_with_pair"] = float((with_pair > 0).mean()) if len(with_pair) else math.nan
    out["nw_t_days_with_pair_only"] = float(B.nw_t(with_pair))
    return out


def benchmark(frame: pd.DataFrame) -> Json:
    """Round-1 benchmark (b) report: matched non-buyback days, H1 minus (b) per pair."""
    if not len(frame):
        return {"status": "no pairs"}
    out: Json = B.bench_report(frame.assign(window="holdout"))
    return out.get("holdout", {"status": "no matched day"})


def giveback(frame: pd.DataFrame) -> Json:
    """The pair from the exit to day d's 15:00 mark (held on: negative = the move gives back)."""
    g = frame["giveback_gross_bp"].to_numpy(dtype=float)
    rev = frame["reversed_net_bp"].to_numpy(dtype=float)
    fin = np.isfinite(g)
    return {
        "pairs": int(fin.sum()),
        "held_on_gross_bp_per_pair": float(g[fin].mean()) if fin.any() else math.nan,
        "held_on_nw_t_pair": float(B.nw_t(g[fin])),
        "reversed_net_desk_bp_per_pair": float(np.nanmean(rev)) if fin.any() else math.nan,
        "note": "held on = same position exit -> 15:00 mark of d (gross); reversed = README "
        "secondary 3 convention (short the pair from the exit, four more orders)",
    }


def splits(
    frame: pd.DataFrame,
    days: Sequence[dt.date],
    day_labels: Mapping[dt.date, set[str]],
    col: str,
) -> Json:
    """Group statistics by a label of the day's buybacks (``col`` holds the pair's labels)."""
    labels = sorted({x for s in day_labels.values() for x in s})
    out: Json = {}
    for lab in labels:
        dd = [d for d in days if lab in day_labels[d]]
        sub = frame[[lab in str(v).split("+") for v in frame[col]]] if len(frame) else frame
        a, b = min(dd), max(dd)
        out[lab] = group_stats(sub, dd, span_years(a, b) if b > a else 1 / 365.25)
    return out


def auction_label(day: dt.date, auction_days: frozenset[dt.date]) -> str:
    """Whether a buyback day is a nominal coupon auction day."""
    return "coupon auction day" if day in auction_days else "no coupon auction"


def rule_report(
    frame: pd.DataFrame,
    days: Sequence[dt.date],
    years: float,
    *,
    types: Mapping[dt.date, set[str]],
    buckets: Mapping[dt.date, set[str]],
    auction_days: frozenset[dt.date],
    window: tuple[dt.date, dt.date] = WINDOW,
) -> Json:
    """Every 'reported beside' item of HOLDOUT.md for one rule."""
    out: Json = decision(frame, days, years)
    s = out["stats"]
    out["usd_at_3k"] = {
        "gross_per_pair": s["gross_bp_per_pair"] * R.USD_PER_BP,
        "net_desk_per_pair": s["net_bp_per_pair_desk"] * R.USD_PER_BP,
        "net_tick_per_pair": s["net_bp_per_pair_tick"] * R.USD_PER_BP,
        "net_desk_per_eligible_day": s["usd_per_day_desk"],
    }
    out["concentration"] = concentration(frame, days)
    out["diagnostics"] = safe_diagnostics(frame, days)
    out["by_future"] = R.by_future(frame, days) if len(frame) else {}
    by_year: Json = {}
    for y in sorted({d.year for d in days}):
        dd = [d for d in days if d.year == y]
        a, b = max(window[0], dt.date(y, 1, 1)), min(window[1], dt.date(y, 12, 31))
        by_year[str(y)] = group_stats(frame[frame["year"] == y], dd, span_years(a, b))
    out["by_year"] = by_year
    out["by_operation_type"] = splits(frame, days, types, "op_types")
    out["by_bucket"] = splits(frame, days, buckets, "buckets")
    auc = {d: {auction_label(d, auction_days)} for d in days}
    labelled = frame.assign(auc=[auction_label(d, auction_days) for d in frame["date"]])
    out["auction_days"] = splits(labelled, days, auc, "auc")
    out["benchmark_b"] = benchmark(frame)
    out["giveback"] = giveback(frame) if len(frame) else {"pairs": 0}
    return out


def annotate(ev: Evaluated, meta: Mapping[str, Meta]) -> dict[str, pd.DataFrame]:
    """Attach exit clock, labels, give-back and benchmark (b) to both rules' frames."""
    p = ev.pairs
    ids = [str(x).split(",") for x in p["op_ids"]]
    extra = {
        "exit_clock": p["exit_clock"].to_numpy(),
        "op_types": ["+".join(sorted({meta[i].op_type for i in x})) for x in ids],
        "buckets": ["+".join(sorted({meta[i].bucket for i in x})) for x in ids],
        "giveback_gross_bp": (-(p["s3_net_bp"] + p["cost4_bp"])).to_numpy(dtype=float),
        "reversed_net_bp": p["s3_net_bp"].to_numpy(dtype=float),
        "b_gross_bp": p["b_gross_bp"].to_numpy(dtype=float),
        "b_found": p["b_found"].to_numpy(),
    }
    h1 = ev.frames["H1"].assign(**extra)
    return {"H1": h1, "R1": select_r1(h1)}


# ----------------------------------------------------------------------------------------------
# Guards and provenance
# ----------------------------------------------------------------------------------------------


def refusal(argv: Sequence[str], results: Path) -> str | None:
    """Why the run must not start (None when it may)."""
    if RUN_FLAG not in argv:
        return f"refusing: the holdout runs once, only with {RUN_FLAG}"
    if results.exists():
        return f"refusing: {results.name} exists; the OPS-1 holdout has already run"
    return None


def git(*args: str) -> str:
    """Output of a read-only git command at the repository root."""
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def _json_default(obj: object) -> str | int | float | bool:
    """Dates, times and numpy scalars for ``json``; anything else is an error."""
    match obj:
        case dt.date() | dt.time():
            return str(obj)
        case np.bool_():
            return bool(obj)
        case np.integer():
            return int(obj)
        case np.floating():
            return float(obj)
    msg = f"cannot serialise {type(obj).__name__}"
    raise TypeError(msg)


def to_json(res: Json) -> str:
    """The results file text (strict: unknown types raise before anything is written)."""
    return json.dumps(res, indent=1, default=_json_default) + "\n"


def sha256(path: Path) -> str:
    """SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------------------------


def load_events(
    extract: Path,
    window: tuple[dt.date, dt.date] = WINDOW,
    span: tuple[str, str] = SPAN,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Json]:
    """Buyback events, every buyback row of the span, the auction calendar, the manifest."""
    manifest: Json = json.loads((extract / "MANIFEST.json").read_text())
    if manifest.get("study") != "OPS-1 holdout" or manifest.get("span") != list(span):
        msg = f"{extract} is not the OPS-1 holdout extract of HOLDOUT.md"
        raise ValueError(msg)
    if manifest["windows"]["holdout"] != [str(window[0]), str(window[1])]:
        msg = "holdout window in the extract differs from HOLDOUT.md"
        raise ValueError(msg)
    kw: Json = {"dtype": str, "keep_default_na": False}
    events = pd.read_csv(extract / "ops" / "buybacks_events.csv", **kw)
    all_span = pd.read_csv(extract / "ops" / "buybacks_all_span.csv", **kw)
    auctions = pd.read_csv(extract / "calendars" / "coupon_auctions.csv", **kw)
    return events, all_span, auctions, manifest


def pairs_table(frame: pd.DataFrame) -> list[Json]:
    """Per-pair returns (bp per unit; no price, no cost parameter)."""
    cols = [
        "date",
        "f",
        "g",
        "exit_clock",
        "entry_session",
        "op_types",
        "buckets",
        "gross_bp",
        "overnight_bp",
        "intraday_bp",
        "giveback_gross_bp",
        "b_gross_bp",
    ]
    t = frame[cols].assign(
        date=frame["date"].astype(str), entry_session=frame["entry_session"].astype(str)
    )
    out: list[Json] = json.loads(t.round(4).to_json(orient="records"))
    return out


def report_md(res: Json) -> str:
    """The short REPORT.md."""
    lines = [
        "# OPS-1 · Buyback holdout result (run once)",
        "",
        f"Run {res['run_at_utc']} by `holdout_ops1.py` at commit `{res['git_head']}`; plan",
        "`HOLDOUT.md`; decision README section 7.4 at `desk-v1`, USD 3k DV01 per order.",
        f"Eligible buyback days: {res['events']['eligible_days']} "
        f"({res['window'][0]}..{res['window'][1]}).",
        "",
        "| rule | pairs | days with pair | gross bp/pair | net bp/pair | tick-v1 net bp/pair "
        "| NW t (daily, all eligible days) | USD/pair net | verdict |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for k in ("H1", "R1"):
        d = res["rules"][k]
        s = d["stats"]
        lines.append(
            f"| {k} | {s['pairs']} | {s['operation_days_with_pair']} "
            f"| {s['gross_bp_per_pair']:.3f} | {s['net_bp_per_pair_desk']:.3f} "
            f"| {s['net_bp_per_pair_tick']:.3f} | {s['nw_t_daily_desk']:.2f} "
            f"| {d['usd_at_3k']['net_desk_per_pair']:.0f} | **{d['verdict']}** |"
        )
    lines += ["", "Beside the decision (never deciding):", ""]
    for k in ("H1", "R1"):
        d = res["rules"][k]
        diag = d["diagnostics"]
        b = d["benchmark_b"]
        g = d["giveback"]
        parts = [f"- **{k}**: hit rate {d['stats']['hit_rate_pair_desk']:.2f}"]
        if "without_best5_days" in diag:
            w5 = diag["without_best5_days"]
            sl = diag["slices"]
            parts.append(
                f"without the five best days net {w5['net_bp_per_pair_desk']:.3f} bp/pair "
                f"(t {w5['nw_t_daily_desk']:.2f}); overnight "
                f"{sl['overnight_gross_bp_per_pair']:.3f} and intraday "
                f"{sl['intraday_gross_bp_per_pair']:.3f} bp/pair gross"
            )
        if "mean_per_pair_bp" in b:
            parts.append(
                f"minus benchmark (b) {b['mean_per_pair_bp']:.3f} bp/pair (t {b['nw_t_day']:.2f})"
            )
        if g.get("pairs"):
            parts.append(f"held-on exit to 15:00 {g['held_on_gross_bp_per_pair']:.3f} bp/pair")
        lines.append("; ".join(parts) + ".")
    lines += [
        "",
        "By year, operation type, bucket, coupon-auction days, by future, the best and worst",
        "days and the per-pair returns: `results.json`. The BOOK ledger uses R1's verdict.",
        "",
    ]
    return "\n".join(lines)


def run(
    extract: Path,
    window: tuple[dt.date, dt.date] = WINDOW,
    span: tuple[str, str] = SPAN,
    *,
    holdout_confirmed: bool = False,
) -> Json:
    """Compute both rules and every reported item (no file written).

    ``window`` and ``span`` default to HOLDOUT.md's; the tests pass others to exercise the
    pipeline on pre-2023 data with synthetic buyback rows. The holdout window itself is refused
    unless ``holdout_confirmed`` (set only by ``main`` after its guards).
    """
    if window == WINDOW and not holdout_confirmed:
        msg = f"the holdout window runs only through main() with {RUN_FLAG}"
        raise PermissionError(msg)
    events, all_span, auctions, manifest = load_events(extract, window, span)
    by_day, meta = buyback_ops(events, window)
    cost = desk_cost.load(extract / "desk_cost.toml")
    mkt = load_market(extract)
    ev = evaluate(by_day, mkt, cost, window="holdout", span=window)
    any_buyback = frozenset(dt.date.fromisoformat(x) for x in all_span["operation_date"])
    b_mean, b_found = B.benchmark_b(ev.pairs, mkt, any_buyback)
    ev_pairs = ev.pairs.assign(b_gross_bp=b_mean, b_found=b_found)
    ev = replace(ev, pairs=ev_pairs)
    frames = annotate(ev, meta)
    auction_days = frozenset(
        dt.date.fromisoformat(r["auction_date"])
        for r in auctions.to_dict("records")
        if is_coupon_auction(r)
    )
    types = {d: {meta[o.op_id].op_type for o in ops} for d, ops in by_day.items()}
    buckets = {d: {meta[o.op_id].bucket for o in ops} for d, ops in by_day.items()}
    years = span_years(*window)
    rules = {
        k: rule_report(
            frames[k],
            ev.days,
            years,
            types=types,
            buckets=buckets,
            auction_days=auction_days,
            window=window,
        )
        for k in ("H1", "R1")
    }
    traded = set(zip(ev.pairs["date"], ev.pairs["f"], strict=True))
    ops_all = [o for ops in by_day.values() for o in ops]
    summary, listed = B.exclusion_table(
        ops_all,
        first_stage={},
        op_cover=ev.op_cover,
        traded=traded,
        skipped=ev.skipped,
        untraded=ev.untraded,
    )
    coverage: dict[str, Counter[str]] = {}
    for o in ops_all:
        key = "+".join(ev.op_cover[o.op_id]) or "none"
        coverage.setdefault(meta[o.op_id].bucket, Counter())[key] += 1
    return {
        "manifest_counts": manifest["counts"],
        "events": {
            "buyback_rows": len(events),
            "eligible_days": len(ev.days),
            "days_ub_covered": sum(
                any("UB" in ev.op_cover[o.op_id] for o in ops) for ops in by_day.values()
            ),
            "coupon_auction_days_among_eligible": sum(d in auction_days for d in ev.days),
            "by_operation_type": dict(Counter(m.op_type for m in meta.values())),
            "by_bucket": dict(Counter(m.bucket for m in meta.values())),
            "covered_futures_by_bucket": {k: dict(v) for k, v in sorted(coverage.items())},
            "close_times": dict(Counter(str(o.close) for o in ops_all)),
        },
        "rules": rules,
        "decision": {k: rules[k]["verdict"] for k in ("H1", "R1")},
        "exclusions": {
            "buybacks": summary,
            "buybacks_not_mapped": listed,
            "purchased_future_days_not_traded": dict(
                Counter([*ev.skipped.values(), *ev.untraded.values()])
            ),
        },
        "h1_round2_rebuild_max_abs_diff_bp": dict(ev.rebuild_gap_bp),
        "causality_check": B.causality_prices(ev.pairs, mkt, ev.priced),
        "pairs_table": pairs_table(frames["H1"]),
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run the holdout once and write ``holdout/results.json`` and ``holdout/REPORT.md``."""
    args = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(RUN_FLAG, action="store_true", help="run the one-time holdout")
    parser.parse_args(args)
    results_path = OUT / "results.json"
    why = refusal(args, results_path)
    if why:
        print(why, file=sys.stderr)
        return 2
    dirty = git("status", "--porcelain", "--", *COMMITTED)
    if dirty:
        print(f"refusing: commit the plan and code first:\n{dirty}", file=sys.stderr)
        return 3
    head = git("rev-parse", "HEAD")
    res: Json = {
        "study": "OPS-1",
        "run": "buyback holdout, run once (HOLDOUT.md)",
        "run_at_utc": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_head": head,
        "code_sha256": {
            "holdout_ops1.py": sha256(Path(__file__)),
            "claude_r2/round2.py": sha256(ROUND2),
            "claude/study.py": sha256(R.R1_STUDY),
        },
        "window": [str(WINDOW[0]), str(WINDOW[1])],
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_size": "USD 3k DV01 per order; one unit = USD 3k DV01 per leg",
        "units": "yield bp per unit; per day = sum over the day's pairs on every eligible buyback "
        "day (flat days zero); USD = bp x 3000",
        "decision_rule": decide.__doc__,
        "book_ledger_uses": "R1",
    }
    res |= run(EXTRACT, holdout_confirmed=True)
    text = to_json(res)
    OUT.mkdir(parents=True, exist_ok=True)
    with results_path.open("x") as fh:
        fh.write(text)
    (OUT / "REPORT.md").write_text(report_md(res))
    for k in ("H1", "R1"):
        d = res["rules"][k]
        print(
            k,
            d["stats"]["pairs"],
            "pairs",
            f"net/pair {d['mean_net_bp_per_pair_desk']:.3f} bp",
            f"t {d['nw_t_daily_desk_all_eligible_days']:.2f}",
            d["verdict"],
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
