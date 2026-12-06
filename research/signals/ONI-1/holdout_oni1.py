#!/usr/bin/env python3
"""ONI-1 holdout run (Claude), exactly as fixed in ``HOLDOUT.md``; the holdout is read once.

Usage (from the repository root; in a worktree without ``data/`` set USTALPHA_DATA_DIR to the
main data tree, never to a study extract):
    uv run --locked python research/signals/ONI-1/holdout_oni1.py --dry-run-dev
        # development and validation only: the identity check and every code path; no holdout row
    uv run --locked python research/signals/ONI-1/holdout_oni1.py --stage1-only
        # stage 0 + stage 1: holdout signal counts from flow, no price; writes holdout_stage1.json
    uv run --locked python research/signals/ONI-1/holdout_oni1.py
        # the one run: stage 0, stage 1, the claim, stage 2

The rule is the frozen round-1 code path: ``claude/study.py`` (SHA-256 checked) is imported
unchanged and its own ``oni1`` reader is replaced by a store that holds the same tables, rebuilt
from the main data tree with the SQL of ``scripts/study_extract_carry1.py`` (ZN 1-minute bars, all
hours, front and second contract; sessions) and ``scripts/study_extract_ofi1.py`` (tick-rule flow,
07:00-16:00 New York, front and second contract), into a temporary directory deleted at exit.

Stages (``HOLDOUT.md`` section 3):
0. Identity: development and validation rebuilt from the main store (sessions before 2023) must
   reproduce ``claude/results.json`` (387 trades, +0.164211 bp; 173 trades, +0.209257 bp, ...).
1. Flow only (no price column is loaded): holdout signals, by year, imbalance dispersion, flow
   coverage, power; stop rules. Written to ``holdout_stage1.json`` before any price is read.
2. After ``HOLDOUT_CLAIM.json`` is created: prices, the decision line, the declared lines beside
   it, LIQ-1's post-rejection rows, the quote replay; ``HOLDOUT_RESULT.json`` and
   ``holdout_report.md`` (aggregates only, no prices).
"""

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats as sps

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost
from ustalpha.studies import _extract

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
NY = ZoneInfo("America/New_York")
NY_SQL = "America/New_York"

STUDY_PATH = HERE / "claude" / "study.py"
STUDY_SHA = "938f0686b842e3817f81de209d9f172025df6e5d167eda9e7682116926b137a5"
STUDY_RESULTS = HERE / "claude" / "results.json"
LIQ_PATH = REPO / "research" / "signals" / "LIQ-1" / "claude" / "study.py"
LIQ_SHA = "66034f88c7eda8ab2d6e2b13b27bf7aca5639e5995b9407829cd6ed5d7e2904e"
PLAN = HERE / "HOLDOUT.md"
RESULT = HERE / "HOLDOUT_RESULT.json"
REPORT = HERE / "holdout_report.md"
CLAIM = HERE / "HOLDOUT_CLAIM.json"
STAGE1 = HERE / "holdout_stage1.json"
DRYRUN = HERE / "holdout_dryrun_dev.json"

H1 = "ONI-1/H1/base"
SIZE_K = 3.0  # USD k DV01 per order: the decision size
FLOW_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
# Stress lines fixed before the run (cost_overnight/REPORT.md: median 18:30 half-spread
# 0.1116 bp per order at the one-tick spread; crossing on both orders = 0.2232 bp round trip).
HALF_SPREAD_BP = 0.1116
CROSS_RT_BP = 0.2232
MIN_SIGNALS = 60  # stage-1 stop rule: fewer signals -> close without reading prices
EXPECTED_SIGNALS = (80, 150)  # Fable review, finding 5
MAX_FLOW_GAP_SHARE = 0.01  # stage-1 data stop: a root missing on more than 1% of scored sessions
SLEEVE_SLOPE_T = -2.0  # use rule: White t of the overnight return on z at or below this
LATE_ENTRIES = {"plus30_1900": (-300, -285), "plus60_1930": (-270, -255)}
# Quote replay (bbo-1s, UTC-date partitions from 2025-11-30): resting window and lookback.
REST_MIN = 15
QUOTE_LOOKBACK_S = 60
BAD_QUOTE_FLAGS = (1 << 3) | (1 << 2)  # Databento: bad ts_recv, possibly bad book
ZN_TICK = 1 / 64
FEES_USD = 2.50
FACE = 100_000.0
D_ZN = 6.3


# ---------------------------------------------------------------- frozen code, windows, data


def sha256(path: Path) -> str:
    """SHA-256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_frozen(name: str, path: Path, expected_sha: str) -> ModuleType:
    """Import a published study file unchanged, after checking its SHA-256."""
    got = sha256(path)
    if got != expected_sha:
        msg = f"{path.name} changed since it was frozen: {got} != {expected_sha}"
        raise SystemExit(msg)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import {path}"
        raise SystemExit(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def windows() -> dict[str, tuple[dt.date, dt.date]]:
    """``[oni1]`` windows from ``configs/holdouts.toml``."""
    cfg = tomllib.loads((REPO / "configs" / "holdouts.toml").read_text())["oni1"]
    out = {
        k: (dt.date.fromisoformat(cfg[k][0]), dt.date.fromisoformat(cfg[k][1]))
        for k in ("development", "validation", "holdout")
    }
    if out["holdout"] != (dt.date(2023, 1, 1), dt.date(2026, 11, 20)):
        msg = f"[oni1] holdout differs from the plan: {out['holdout']}"
        raise SystemExit(msg)
    return out


def data_root() -> Path:
    """The main data tree (``USTALPHA_DATA_DIR`` or ``data/``); never a study extract."""
    d = DATA_DIR
    if (d / "MANIFEST.json").is_file():
        msg = "USTALPHA_DATA_DIR points at a study extract; this run reads the main data tree"
        raise SystemExit(msg)
    need = [
        d / "norm" / "v1" / "ohlcv-1m" / "root=ZN",
        d / "features" / "v1" / "tickflow_1m",
        d / "ref" / "v1" / "rolls_volume.parquet",
        d / "ref" / "v1" / "instruments.parquet",
        d / "private" / "execution_cost_desk.toml",
    ]
    missing = [p.relative_to(d).as_posix() for p in need if not p.exists()]
    if missing:
        msg = f"main data tree incomplete (set USTALPHA_DATA_DIR): missing {missing}"
        raise SystemExit(msg)
    return d


class Store:
    """Stands in for ``ustalpha.studies.oni1`` inside the frozen study: same tables and readers."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def study_dir(self) -> Path:
        """Directory holding ``instruments.parquet`` and the tables."""
        return self.directory

    def sessions(self) -> pd.DataFrame:
        """CME sessions (ZN), as ``oni1.sessions``."""
        return _extract.sessions(self.directory)

    def bars_1m(self, root: str) -> pd.DataFrame:
        """ZN 1-minute bars (front and second), as ``oni1.bars_1m``."""
        _extract.check_root(root, ("ZN",))
        return _extract.root_table(self.directory, "bars_1m", root)

    def tickflow_1m(self, root: str) -> pd.DataFrame:
        """Tick-rule flow per minute and contract, as ``oni1.tickflow_1m``."""
        _extract.check_root(root, FLOW_ROOTS)
        return _extract.root_table(self.directory, "tickflow_1m", root)


def copy_query(con: Any, query: str, dst: Path) -> int:
    """COPY a query to ``dst`` (Parquet); returns the row count."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    con.execute(f"COPY ({query}) TO {lit(dst)} (FORMAT parquet, COMPRESSION zstd)")
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(dst)})").fetchone()
    return int(n[0]) if n else 0


def build_store(
    data: Path, out: Path, start: dt.date, *, flow_end: dt.date, bar_end: dt.date, prices: bool
) -> dict[str, int]:
    """Write the ONI-1 extract's tables for sessions in [start, end) from the main data tree.

    Same SQL as ``study_extract_carry1.py`` (sessions, ZN bars) and ``study_extract_ofi1.py``
    (flow). ``prices=False`` writes the ZN bar keys only (time, session, contract, front flag):
    stage 1 needs bar times for early closes and must not load a price.
    """
    norm, ref, feat = data / "norm" / "v1", data / "ref" / "v1", data / "features" / "v1"
    con = connect_utc()
    rolls = f"read_parquet({lit(ref / 'rolls_volume.parquet')})"
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ref / "instruments.parquet", out / "instruments.parquet")
    counts: dict[str, int] = {}
    bar_span = f"session_date >= DATE '{start}' AND session_date < DATE '{bar_end}'"
    zn = norm / "ohlcv-1m" / "root=ZN" / "**" / "*.parquet"
    counts["sessions"] = copy_query(
        con,
        f"""
        SELECT session_date, count(*) AS n_bars,
               min(timezone('{NY_SQL}', ts_event)) AS first_bar_ny,
               max(timezone('{NY_SQL}', ts_event)) AS last_bar_ny,
               bool_or(hour(timezone('{NY_SQL}', ts_event)) = 18) AS has_first_hour,
               bool_or(hour(timezone('{NY_SQL}', ts_event)) = 16) AS has_last_hour
        FROM read_parquet({lit(zn)}, hive_partitioning = true, union_by_name = true)
        WHERE {bar_span} GROUP BY 1 ORDER BY 1""",
        out / "sessions.parquet",
    )
    counts["bars_1m/ZN"] = write_bars(con, data, out, start, bar_end, prices=prices)
    hours = (
        f"dayofweek(timezone('{NY_SQL}', b.minute)) BETWEEN 1 AND 5 "
        f"AND strftime(timezone('{NY_SQL}', b.minute), '%H:%M') >= '07:00' "
        f"AND strftime(timezone('{NY_SQL}', b.minute), '%H:%M') < '16:00'"
    )
    for root in FLOW_ROOTS:
        src = feat / "tickflow_1m" / f"root={root}" / "**" / "*.parquet"
        counts[f"tickflow_1m/{root}"] = copy_query(
            con,
            f"""
            SELECT b.minute AS ts, b.session_date, b.instrument_id, b.symbol, b.buy_volume,
                   b.sell_volume, b.unsigned_volume, b.n_seconds,
                   b.instrument_id = f.front_id AS is_front
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
            JOIN (SELECT * FROM {rolls} WHERE root = {lit(root)}) f
              ON f.session_date = b.session_date
             AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
            WHERE b.session_date >= DATE '{start}' AND b.session_date < DATE '{flow_end}'
              AND {hours}
            ORDER BY b.minute""",
            out / "tickflow_1m" / f"root={root}" / "part.parquet",
        )
    return counts


def write_bars(
    con: Any, data: Path, out: Path, start: dt.date, bar_end: dt.date, *, prices: bool
) -> int:
    """ZN 1-minute bars of the session's front and second contract, all hours (carry1 SQL)."""
    rolls = f"read_parquet({lit(data / 'ref' / 'v1' / 'rolls_volume.parquet')})"
    zn = data / "norm" / "v1" / "ohlcv-1m" / "root=ZN" / "**" / "*.parquet"
    bar_span = f"b.session_date >= DATE '{start}' AND b.session_date < DATE '{bar_end}'"
    cols = (
        "b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol, b.open, b.high, b.low, "
        "b.close, b.volume"
        if prices
        else "b.ts_event AS ts, b.session_date, b.instrument_id"
    )
    return copy_query(
        con,
        f"""
        SELECT {cols}, b.instrument_id = f.front_id AS is_front
        FROM read_parquet({lit(zn)}, hive_partitioning = true, union_by_name = true) b
        JOIN (SELECT * FROM {rolls} WHERE root = 'ZN') f
          ON f.session_date = b.session_date
         AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
        WHERE {bar_span}
        ORDER BY b.ts_event""",
        out / "bars_1m" / "root=ZN" / "part.parquet",
    )


# ---------------------------------------------------------------- the frozen pipeline


@dataclass(frozen=True, slots=True, kw_only=True)
class Pipe:
    """Everything ``claude/study.py`` ``run()`` builds before its statistics."""

    sessions: list[dt.date]
    flows: dict[str, pd.DataFrame]
    zn: pd.DataFrame
    sig: pd.DataFrame
    night: pd.DataFrame
    r: pd.DataFrame
    idx: dict[str, pd.Index]
    books: dict[str, dict[str, pd.DataFrame]]
    describe: dict[str, dict[str, Any]]
    desk_rt_bp: float


def run_pipeline(st: ModuleType, desk_rt_bp: float) -> Pipe:
    """The round-1 study's construction, line for line as in its ``run()``."""
    sessions, weekend = st.session_dates()
    flows = st.load_flows()
    zn = st.load_bars("ZN")
    sig = st.build_signals(flows, zn, sessions)
    night = st.build_night(zn, sessions)
    ticks = st.tick_lookup(zn[zn["is_front"]])
    c = st.Costs(desk_rt_bp=desk_rt_bp)
    r = st.overnight_returns(st.Inputs(sig=sig, night=night), ticks)
    idx, excl = st.scored_index(sig, night, sessions, weekend)
    books = {w: st.all_books(sig, r, c, ix) for w, ix in idx.items()}
    describe = {w: excl[w] | st.describe_scored(sig, r, night, idx[w]) for w in idx}
    return Pipe(
        sessions=sessions,
        flows=flows,
        zn=zn,
        sig=sig,
        night=night,
        r=r,
        idx=idx,
        books=books,
        describe=describe,
        desk_rt_bp=desk_rt_bp,
    )


IDENTITY_FIELDS = (
    "sessions",
    "trades",
    "share_long",
    "mean_gross_per_trade_bp",
    "mean_net_per_trade_bp",
    "net_per_session_bp",
    "nw_t_daily",
    "sharpe_annual_daily",
    "hit_rate",
)
IDENTITY_ACCOUNTING = (
    "signals",
    "below_threshold",
    "entry_fallback_used",
    "exit_fallback_used",
    "signal_without_entry_or_exit_bar",
    "no_signal_early_close",
)


def identity(st: ModuleType, p: Pipe) -> dict[str, Any]:
    """Compare development and validation H1 with ``claude/results.json``, field by field."""
    ref = json.loads(STUDY_RESULTS.read_text())["H1"]
    out: dict[str, Any] = {"passed": True, "windows": {}}
    for w in ("development", "validation"):
        got = st.window_stats(p.books[w][H1])
        acc = p.describe[w]
        diffs = {k: [ref[w][k], got[k]] for k in IDENTITY_FIELDS if ref[w][k] != got[k]}
        diffs |= {
            f"stress.{k}": [ref[w]["stress"][k], got["stress"][k]]
            for k in ("mean_net_per_trade_bp", "nw_t_daily")
            if ref[w]["stress"][k] != got["stress"][k]
        }
        ref_acc = ref[w]["sessions_accounting"]
        diffs |= {
            f"accounting.{k}": [ref_acc[k], acc[k]]
            for k in IDENTITY_ACCOUNTING
            if ref_acc[k] != acc[k]
        }
        out["windows"][w] = {
            "trades": got["trades"],
            "mean_net_per_trade_bp": got["mean_net_per_trade_bp"],
            "mean_gross_per_trade_bp": got["mean_gross_per_trade_bp"],
            "nw_t_daily": got["nw_t_daily"],
            "stress_mean_net_per_trade_bp": got["stress"]["mean_net_per_trade_bp"],
            "fields_compared": len(IDENTITY_FIELDS) + 2 + len(IDENTITY_ACCOUNTING),
            "differences": diffs,
        }
        out["passed"] = out["passed"] and not diffs
    return out


# ---------------------------------------------------------------- stage 1 (flow only)


def stage1(st: ModuleType, win: tuple[dt.date, dt.date]) -> tuple[dict[str, Any], pd.Series]:
    """Signals inside ``win`` from flow and bar times only (no price column exists in the store).

    Same arithmetic as ``build_signals`` for ``rsv_h1`` / ``z_h1``; scored sessions as
    ``scored_index`` (after burn-in, with a next session).
    """
    sessions, _ = st.session_dates()
    flows = st.load_flows()
    zts = st.oni1.bars_1m("ZN")
    if {"open", "high", "low", "close"} & set(zts.columns):
        msg = "stage 1 must not load a price: the store holds price columns"
        raise AssertionError(msg)
    keys = zts[["ts", "session_date"]].copy()
    keys["off"] = st.offset_minutes(keys["ts"], keys["session_date"]).to_numpy()
    early = st.early_closes(keys)
    idx = pd.Index(sessions, name="session_date")
    is_early = pd.Series([d in early for d in idx], index=idx)
    x = st.rsv(flows, FLOW_ROOTS, 780, 960).reindex(idx)
    x[is_early] = np.nan
    z = st.expanding_z(x)
    nxt = pd.Series([*sessions[1:], None], index=idx)
    first_z = z.index[z.notna()][0]
    a, b = win
    inw = (idx >= a) & (idx <= b)
    scored = inw & (idx >= first_z) & nxt.notna().to_numpy()
    zs = z[scored]
    fire = zs.abs() >= st.Z_THR
    yrs = np.array([d.year for d in zs.index])
    by_year = {}
    for y in sorted(set(yrs)):
        m = yrs == y
        by_year[str(y)] = {
            "scored_sessions": int(m.sum()),
            "signals": int(fire[m].sum()),
            "long_after_sell": int((zs[m] <= -st.Z_THR).sum()),
            "short_after_buy": int((zs[m] >= st.Z_THR).sum()),
            "share_signalled": rnd(float(fire[m].mean())),
            "rsv_sd": rnd(float(x[zs.index[m]].std(ddof=1))),
        }
    gaps = flow_gaps(flows, zs.index[zs.notna()])
    out = {
        "window": [str(a), str(b)],
        "sessions_in_window_weekday": int(inw.sum()),
        "early_close_no_signal": int((is_early & inw).sum()),
        "no_flow_no_signal": int((inw & ~is_early.to_numpy() & x.isna().to_numpy()).sum()),
        "scored_sessions": int(scored.sum()),
        "signals": int(fire.sum()),
        "long_after_sell": int((zs <= -st.Z_THR).sum()),
        "short_after_buy": int((zs >= st.Z_THR).sum()),
        "by_year": by_year,
        "rsv_sd_by_year_all": {
            str(y): rnd(float(g.std(ddof=1)))
            for y, g in x.dropna().groupby([d.year for d in x.dropna().index])
        },
        "flow_missing_sessions_by_root": gaps,
    }
    return out, z


def flow_gaps(flows: dict[str, pd.DataFrame], sess: pd.Index) -> dict[str, int]:
    """Scored sessions with a finite imbalance but no 13:00-15:59 flow row of a root."""
    out = {}
    for root, f in flows.items():
        have = set(f.loc[(f["m"] >= 780) & (f["m"] < 960), "session_date"])
        out[root] = sum(d not in have for d in sess)
    return out


def power(n: int, sd_trade: float, dev_gross: float, desk_rt: float) -> dict[str, Any]:
    """What ``n`` trades can show, with the development per-trade sd (normal approximation)."""
    if n == 0:
        return {"n": 0}
    se = sd_trade / math.sqrt(n)
    out: dict[str, Any] = {
        "n_signals": n,
        "per_trade_sd_development_bp": rnd(sd_trade),
        "se_mean_per_trade_bp": rnd(se),
        "expected_t_if_development_net_persists": rnd((dev_gross - desk_rt) / se),
    }
    for name, g in (
        ("development_gross_persists", dev_gross),
        ("gross_equals_desk_cost", desk_rt),
        ("no_effect_gross_0", 0.0),
    ):
        out[name] = {
            "true_gross_per_trade_bp": None if name == "gross_equals_desk_cost" else rnd(g),
            "p_mean_net_gt_0_desk": rnd(float(sps.norm.cdf((g - desk_rt) / se))),
            "p_mean_net_gt_0_cross_both": rnd(float(sps.norm.cdf((g - CROSS_RT_BP) / se))),
        }
    return out


# ---------------------------------------------------------------- stage 2 statistics


def rnd(x: float | None) -> float | None:
    """JSON-safe float rounded to 6 decimals (None for NaN)."""
    return None if x is None or not math.isfinite(x) else round(float(x), 6)


def ols_white(y: np.ndarray, xs: list[np.ndarray]) -> dict[str, Any]:
    """OLS of y on a constant and ``xs``; coefficients with White (HC0) t."""
    a = np.column_stack([np.ones(len(y)), *xs])
    beta, *_ = np.linalg.lstsq(a, y, rcond=None)
    e = y - a @ beta
    inv = np.linalg.inv(a.T @ a)
    cov = inv @ (a.T * e**2) @ a @ inv
    t = beta / np.sqrt(np.diag(cov))
    return {
        "n": len(y),
        "coef": [rnd(float(v)) for v in beta],
        "t_white": [rnd(float(v)) for v in t],
    }


def cost_lines(st: ModuleType, h1: pd.DataFrame, desk_rt: float) -> dict[str, Any]:
    """The decision line and the stress lines, per trade and on the daily series."""
    traded = h1["traded"].astype(float)
    lines = {
        "desk-v1 (decision)": desk_rt,
        "one side crossed": desk_rt / 2 + HALF_SPREAD_BP,
        "both sides crossed (0.2232 bp)": CROSS_RT_BP,
    }
    out: dict[str, Any] = {}
    for name, c in lines.items():
        daily = h1["gross"] - traded * c
        out[name] = line(st, daily, h1["traded"])
    if not np.allclose(h1["gross"] - traded * desk_rt, h1["net"]):
        msg = "desk line differs from the study's net"
        raise AssertionError(msg)
    out["tick-v1 (registered stress)"] = line(st, h1["stress"], h1["traded"])
    out["gross"] = line(st, h1["gross"], h1["traded"])
    return out


def line(st: ModuleType, daily: pd.Series, traded: pd.Series) -> dict[str, Any]:
    """Per trade mean, per session mean, daily NW t and USD at USD 3k DV01 per order."""
    tr = daily[traded]
    return {
        "trades": len(tr),
        "mean_per_trade_bp": rnd(float(tr.mean())) if len(tr) else None,
        "per_session_bp": rnd(float(daily.mean())),
        "nw_t_daily": rnd(st.nw_t(daily)),
        "usd_per_session_3k": rnd(float(daily.mean()) * 1000 * SIZE_K),
    }


def gross_by_year(h1: pd.DataFrame) -> dict[str, Any]:
    """Mean gross per trade by calendar year of the signal session."""
    tr = h1[h1["traded"]]
    g = tr["gross"].groupby([d.year for d in tr.index])
    return {
        str(y): {"trades": len(v), "mean_gross_per_trade_bp": rnd(float(v.mean()))} for y, v in g
    }


def sides(st: ModuleType, p: Pipe, ix: pd.Index) -> dict[str, Any]:
    """Each side against the window's own unconditional overnight long return."""
    unit = p.r.loc[ix, "full"]
    z = p.sig.loc[ix, "z_h1"]
    base = float(unit.mean())
    out: dict[str, Any] = {"all_sessions_long_bp": rnd(base), "n_all": int(unit.notna().sum())}
    for name, mask, sign in (
        ("long_after_sell", z <= -st.Z_THR, 1.0),
        ("short_after_buy", z >= st.Z_THR, -1.0),
    ):
        u = unit[mask].dropna()
        ex = sign * (u - base)
        out[name] = {
            "n": len(u),
            "mean_side_return_bp": rnd(float(sign * u.mean())) if len(u) else None,
            "excess_over_unconditional_bp": rnd(float(ex.mean())) if len(u) else None,
            "t": rnd(float(ex.mean() / (ex.std(ddof=1) / math.sqrt(len(u)))))
            if len(u) > 2
            else None,
        }
    return out


def late_entries(st: ModuleType, p: Pipe, ix: pd.Index) -> dict[str, Any]:
    """H1 entered 30 and 60 minutes later (first bar in a 15-minute window), same exit."""
    front = p.zn[p.zn["is_front"]]
    w = st.fade(p.sig["z_h1"])
    out: dict[str, Any] = {}
    for name, (lo, hi) in LATE_ENTRIES.items():
        e = st.leg(front, lo, hi, first=True, field="open").add_suffix("_l")
        n = p.night[["next", "instrument_id_x", "close_x"]].join(e, on="next")
        same = n["instrument_id_l"] == n["instrument_id_x"]
        unit = st.ret_bp(n["close_x"], n["open_l"], n["open_l"]).where(same)
        bk = st.book(w, unit, p.r["stress"], st.Costs(desk_rt_bp=p.desk_rt_bp), ix)
        tr = bk[bk["traded"]]
        out[name] = {
            "trades": len(tr),
            "unit_missing": int(bk["unit_missing"].sum()),
            "mean_gross_per_trade_bp": rnd(float(tr["gross"].mean())) if len(tr) else None,
            "mean_net_per_trade_bp": rnd(float(tr["net"].mean())) if len(tr) else None,
            "nw_t_daily_net": rnd(st.nw_t(bk["net"])),
        }
    return out


def benchmarks(st: ModuleType, p: Pipe, w: str) -> dict[str, Any]:
    """Price fade (b), always long (c), H1 minus (b), the joint flow-and-price regression."""
    ix, bk = p.idx[w], p.books[w]
    h1, pf = bk[H1], bk["ONI-1/B/price-fade"]
    both = (p.sig.loc[ix, "z_h1"].notna() & p.sig.loc[ix, "z_pm"].notna()).to_numpy()
    diff = h1.loc[ix[both], "net"] - pf.loc[ix[both], "net"]
    y = p.r.loc[ix, "full"]
    ok = (y.notna() & p.sig.loc[ix, "z_h1"].notna() & p.sig.loc[ix, "z_pm"].notna()).to_numpy()
    yy = y[ok].to_numpy(float)
    return {
        "label": "reused read for the SEAS-2 reopen-reversal lead (one family, HOLDOUT.md 2)",
        "b_price_fade": st.window_stats(pf, detail=False),
        "c_always_long": st.window_stats(bk["ONI-1/B/always-long"], detail=False),
        "h1_minus_price_fade": {
            "common_sessions": int(both.sum()),
            "mean_bp_per_session": rnd(float(diff.mean())),
            "nw_t": rnd(st.nw_t(diff)),
        },
        "joint_regression_overnight_long_on_z_flow_and_z_price": ols_white(
            yy,
            [p.sig.loc[ix[ok], "z_h1"].to_numpy(float), p.sig.loc[ix[ok], "z_pm"].to_numpy(float)],
        ),
    }


def slope(p: Pipe, ix: pd.Index) -> dict[str, Any]:
    """Overnight long return (18:30 -> 03:00) on z over every scored session (White t)."""
    y, z = p.r.loc[ix, "full"], p.sig.loc[ix, "z_h1"]
    ok = (y.notna() & z.notna()).to_numpy()
    res = ols_white(y[ok].to_numpy(float), [z[ok].to_numpy(float)])
    return {"slope_bp_per_unit_z": res["coef"][1], "t_white": res["t_white"][1], "n": res["n"]}


def window_report(st: ModuleType, p: Pipe, w: str) -> dict[str, Any]:
    """Every statistic HOLDOUT.md section 4 declares, for one window."""
    ix = p.idx[w]
    h1 = p.books[w][H1]
    tr = h1[h1["traded"]]
    a = float((tr["w"] * p.r.loc[tr.index, "to0200"]).sum())
    b = float((tr["w"] * p.r.loc[tr.index, "from0200"]).sum())
    s = p.sig.loc[ix]
    okc = s["rsv_h1"].notna() & s["pm_bp"].notna()
    return {
        "H1": st.window_stats(h1) | {"sessions_accounting": p.describe[w]},
        "cost_lines": cost_lines(st, h1, p.desk_rt_bp),
        "gross_by_year": gross_by_year(h1),
        "slope": slope(p, ix),
        "sides_vs_unconditional": sides(st, p, ix),
        "late_entry": late_entries(st, p, ix),
        "benchmarks": benchmarks(st, p, w),
        "diagnostics": {
            "share_h1_gross_earned_0200_0300": rnd(b / (a + b)) if a + b else None,
            "corr_rsv_vs_afternoon_move": rnd(
                float(np.corrcoef(s.loc[okc, "rsv_h1"], s.loc[okc, "pm_bp"])[0, 1])
            ),
        },
    }


# ---------------------------------------------------------------- LIQ-1 (post-rejection rows)


def load_vix(liq: ModuleType, path: Path) -> Any:
    """FRED VIX closes (``date,vix``; ``#`` comments) as LIQ-1's ``Vix``."""
    x = pd.read_csv(path, comment="#", dtype={"date": str})
    if list(x.columns) != ["date", "vix"]:
        msg = f"{path.name}: expected columns date,vix, got {list(x.columns)}"
        raise ValueError(msg)
    x = x.dropna(subset=["vix"]).assign(vix=lambda v: pd.to_numeric(v["vix"]))
    x = x.sort_values("date")
    if x["date"].duplicated().any():
        msg = "duplicate VIX dates"
        raise ValueError(msg)
    return liq.Vix(
        dates=x["date"].to_numpy().astype("datetime64[D]"), close=x["vix"].to_numpy(float)
    )


def liq1_rows(liq: ModuleType, p: Pipe, w: str, vx: Any) -> dict[str, Any]:
    """LIQ-1 H1 on this window's ONI-1 trades, with LIQ-1's own code; desk and crossed lines."""
    bk = p.books[w][H1]
    tr = bk[bk["traded"]]
    if tr.empty:
        return {"trades": 0}
    t = pd.DataFrame(
        {
            "date": list(tr.index),
            "n": tr["net"].to_numpy(float),
            "g": tr["gross"].to_numpy(float),
            "s": tr["stress"].to_numpy(float),
        }
    )
    state = liq.vix_state(vx, list(t["date"]))
    wt = pd.Series(state["w"].to_numpy(float), index=t.index)
    out: dict[str, Any] = {
        "label": "post-rejection report (ONI-1 Amendment 2, LIQ-1 review_r1): decides nothing",
        "trades_by_state": {k: int(v) for k, v in state["state"].value_counts().items()},
    }
    for name, frame in (
        ("desk-v1", t),
        ("both sides crossed (0.2232 bp)", t.assign(n=t["g"] - CROSS_RT_BP)),
    ):
        ev = liq.evaluate(frame, wt, p.idx[w])
        d = ev["delta"]
        out[name] = {
            "w_bar": d["w_bar"],
            "delta_mean_per_session_bp": d["mean_per_session_bp"],
            "delta_mean_per_trade_bp": d["mean_per_trade_bp"],
            "delta_nw_t_daily": d["nw_t_daily"],
            "sharpe": ev["sharpe"],
            "per_unit": ev["per_unit"],
        }
    return out


# ---------------------------------------------------------------- quote replay (2025-11-30 on)


def quote(q: pd.DataFrame, t: pd.Timestamp) -> tuple[float, float] | None:
    """(bid, ask) of the last clean quote with ts_recv in (t - lookback, t], else None."""
    m = q[(q["ts_recv"] <= t) & (q["ts_recv"] > t - pd.Timedelta(seconds=QUOTE_LOOKBACK_S))]
    if m.empty:
        return None
    last = m.iloc[-1]
    return float(last["bid"]), float(last["ask"])


def gross_bp(pos: float, p_in: float, p_out: float) -> float:
    """Yield bp of ``pos`` units entered at ``p_in`` and left at ``p_out`` (as ``ret_bp``)."""
    return pos * 1e4 * (p_out - p_in) / p_in / D_ZN


def fee_bp(price: float) -> float:
    """USD 2.50 per contract per round trip in yield bp at ``price`` (as ``stress_bp``)."""
    return 1e4 * FEES_USD / (price / 100 * FACE) / D_ZN


def rest(q: pd.DataFrame, t0: pd.Timestamp, t1: pd.Timestamp, *, buy: bool) -> tuple[float, bool]:
    """Rest at the near touch from t0 to t1; else cross at t1.

    Filled at the resting price P when the market reaches or passes it by t1 (buy at P:
    ask <= P or bid < P; sell at P: bid >= P or ask > P).

    Raises KeyError when a quote is missing at t0 or t1.
    """
    q0, q1 = quote(q, t0), quote(q, t1)
    if q0 is None or q1 is None:
        raise KeyError
    px = q0[0] if buy else q0[1]
    w = q[(q["ts_recv"] > t0) & (q["ts_recv"] <= t1)]
    hit = ((w["ask"] <= px) | (w["bid"] < px)) if buy else ((w["bid"] >= px) | (w["ask"] > px))
    if bool(hit.any()):
        return px, True
    return (q1[1] if buy else q1[0]), False


def replay_one(q: pd.DataFrame, pos: float, te: pd.Timestamp, tx: pd.Timestamp) -> dict[str, Any]:
    """Mid-to-mid, marketable and resting fills of one trade from 1-second quotes (no prices out).

    Entry clock ``te`` (the entry bar's start), exit clock ``tx`` (the exit bar's end). Resting:
    entry rests from ``te`` for 15 minutes, exit rests from ``tx`` - 15 minutes to ``tx``.
    Raises KeyError when a needed quote is missing.
    """
    e, x = quote(q, te), quote(q, tx)
    if e is None or x is None:
        raise KeyError
    buy = pos > 0
    mid_e, mid_x = sum(e) / 2, sum(x) / 2
    m_in, m_out = (e[1], x[0]) if buy else (e[0], x[1])
    r_in, f_in = rest(q, te, te + pd.Timedelta(minutes=REST_MIN), buy=buy)
    r_out, f_out = rest(q, tx - pd.Timedelta(minutes=REST_MIN), tx, buy=not buy)
    return {
        "mid_gross_bp": gross_bp(pos, mid_e, mid_x),
        "marketable_net_bp": gross_bp(pos, m_in, m_out) - fee_bp(m_in),
        "resting_net_bp": gross_bp(pos, r_in, r_out) - fee_bp(r_in),
        "rest_entry_filled": f_in,
        "rest_exit_filled": f_out,
        "spread_ticks_entry": (e[1] - e[0]) / ZN_TICK,
        "spread_ticks_exit": (x[1] - x[0]) / ZN_TICK,
    }


def clock(session: dt.date, off: float) -> pd.Timestamp:
    """UTC instant of New York wall-clock midnight of ``session`` plus ``off`` minutes."""
    local = pd.Timestamp(dt.datetime.combine(session, dt.time())) + pd.Timedelta(minutes=off)
    return local.tz_localize(NY).tz_convert("UTC")


def read_quotes(con: Any, base: Path, iid: int, a: pd.Timestamp, b: pd.Timestamp) -> pd.DataFrame:
    """Clean 1-second BBO of one contract with a < ts_recv <= b (UTC-date partitions)."""
    days = pd.date_range(a.normalize(), b.normalize(), freq="D")
    files = [
        str(base / f"date={d.date()}" / "*.parquet")
        for d in days
        if (base / f"date={d.date()}").is_dir()
    ]
    if not files:
        return pd.DataFrame(columns=["ts_recv", "bid", "ask"])
    q = con.execute(
        f"""SELECT ts_recv, bid_px_00 AS bid, ask_px_00 AS ask, flags
            FROM read_parquet([{", ".join(lit(f) for f in files)}], union_by_name = true)
            WHERE instrument_id = ? AND ts_recv > ? AND ts_recv <= ? ORDER BY ts_recv""",
        [iid, a, b],
    ).df()
    ok = ((q["flags"].astype(int) & BAD_QUOTE_FLAGS) == 0) & (q["ask"] > q["bid"]) & (q["bid"] > 0)
    out = q.loc[ok, ["ts_recv", "bid", "ask"]].reset_index(drop=True)
    # ts_recv comes back tz-naive (UTC); trade clocks are tz-aware: fix 2026-12-06
    out["ts_recv"] = pd.to_datetime(out["ts_recv"], utc=True)
    return out


def quote_replay(p: Pipe, w: str, data: Path) -> dict[str, Any]:
    """The window's H1 trades inside the quote span, filled from real quotes (aggregates)."""
    base = data / "norm" / "v1" / "bbo-1s" / "root=ZN"
    dates = sorted(d.name.removeprefix("date=") for d in base.glob("date=*"))
    if not dates:
        return {"trades_in_quote_span": 0, "note": "no bbo-1s partitions"}
    lo = pd.Timestamp(dates[0], tz="UTC")
    hi = pd.Timestamp(dates[-1], tz="UTC") + pd.Timedelta(days=1)
    bk = p.books[w][H1]
    tr = bk[bk["traded"]]
    con = connect_utc()
    rows, missing, in_span = [], 0, 0
    for t, pos in tr["w"].items():
        n = p.night.loc[t]
        te, tx = clock(n["next"], n["off_e"]), clock(n["next"], n["off_x"] + 1)
        if te - pd.Timedelta(seconds=QUOTE_LOOKBACK_S) < lo or tx > hi:
            continue
        in_span += 1
        q = read_quotes(
            con,
            base,
            int(n["instrument_id_e"]),
            te - pd.Timedelta(seconds=QUOTE_LOOKBACK_S),
            te + pd.Timedelta(minutes=REST_MIN),
        )
        q = pd.concat(
            [
                q,
                read_quotes(
                    con,
                    base,
                    int(n["instrument_id_e"]),
                    tx - pd.Timedelta(minutes=REST_MIN, seconds=QUOTE_LOOKBACK_S),
                    tx,
                ),
            ]
        )
        try:
            rows.append(
                replay_one(q, float(pos), te, tx)
                | {
                    "bar_gross_bp": float(bk.loc[t, "gross"]),
                    "desk_net_bp": float(bk.loc[t, "net"]),
                }
            )
        except KeyError:
            missing += 1
    return summarize_replay(pd.DataFrame(rows), in_span, missing)


def summarize_replay(x: pd.DataFrame, in_span: int, missing: int) -> dict[str, Any]:
    """Means over the replayed trades; no per-trade row or price is returned."""
    out: dict[str, Any] = {
        "trades_in_quote_span": in_span,
        "replayed": len(x),
        "missing_quotes": missing,
    }
    if x.empty:
        return out
    for c in (
        "bar_gross_bp",
        "desk_net_bp",
        "mid_gross_bp",
        "marketable_net_bp",
        "resting_net_bp",
        "spread_ticks_entry",
        "spread_ticks_exit",
    ):
        out[f"mean_{c}"] = rnd(float(x[c].mean()))
    for c in ("marketable_net_bp", "resting_net_bp"):
        sd = float(x[c].std(ddof=1)) if len(x) > 2 else math.nan
        out[f"t_{c}"] = rnd(float(x[c].mean()) / (sd / math.sqrt(len(x)))) if sd > 0 else None
    out["rest_entry_fill_share"] = rnd(float(x["rest_entry_filled"].mean()))
    out["rest_exit_fill_share"] = rnd(float(x["rest_exit_filled"].mean()))
    out["implied_round_trip_cost_bp"] = {
        "marketable": rnd(float((x["mid_gross_bp"] - x["marketable_net_bp"]).mean())),
        "resting": rnd(float((x["mid_gross_bp"] - x["resting_net_bp"]).mean())),
    }
    return out


def replay_self_test() -> dict[str, Any]:
    """Synthetic quotes with known answers for ``replay_one`` (development check; no data)."""
    t0 = pd.Timestamp("2030-01-07 23:30", tz="UTC")
    tx = t0 + pd.Timedelta(hours=8, minutes=30)
    secs = [
        *pd.date_range(t0 - pd.Timedelta(seconds=5), t0 + pd.Timedelta(minutes=16), freq="s"),
        *pd.date_range(tx - pd.Timedelta(minutes=16), tx, freq="s"),
    ]
    q = pd.DataFrame({"ts_recv": secs, "bid": 110.0, "ask": 110.0 + ZN_TICK})
    flat = replay_one(q, 1.0, t0, tx)
    up = q.assign(
        bid=np.where(q["ts_recv"] >= tx - pd.Timedelta(minutes=10), 110.0 + ZN_TICK, 110.0),
        ask=np.where(
            q["ts_recv"] >= tx - pd.Timedelta(minutes=10), 110.0 + 2 * ZN_TICK, 110.0 + ZN_TICK
        ),
    )
    rise = replay_one(up, 1.0, t0, tx)
    tick_bp = 1e4 * ZN_TICK / 110.0 / D_ZN
    checks = {
        "flat_mid_gross_zero": abs(flat["mid_gross_bp"]) < 1e-12,
        "flat_marketable_pays_one_tick_plus_fee": math.isclose(
            flat["marketable_net_bp"],
            -tick_bp * 110.0 / (110.0 + ZN_TICK) - fee_bp(110.0 + ZN_TICK),
            rel_tol=1e-9,
        ),
        "flat_resting_unfilled_crosses": not flat["rest_entry_filled"]
        and not flat["rest_exit_filled"],
        "rise_exit_rest_filled": bool(rise["rest_exit_filled"]),
        "rise_mid_gross_one_tick": math.isclose(
            rise["mid_gross_bp"], 1e4 * ZN_TICK / (110.0 + ZN_TICK / 2) / D_ZN
        ),
    }
    return {"passed": all(checks.values()), "checks": checks}


# ---------------------------------------------------------------- decision, receipt, report


def decide(rep: dict[str, Any]) -> dict[str, Any]:
    """HOLDOUT.md section 5 (verdict) and section 6 (use), applied mechanically."""
    h = rep["H1"]
    m, t = h["mean_net_per_trade_bp"], h["nw_t_daily"]
    cross = rep["cost_lines"]["both sides crossed (0.2232 bp)"]
    sl = rep["slope"]["t_white"]
    if not h["trades"]:
        return {
            "stage": "closed",
            "verdict": "watch",
            "use": "none",
            "reason": "no holdout trade: the run is uninformative",
        }
    if m <= 0:
        return {
            "stage": "closed",
            "verdict": "rejected",
            "use": "none",
            "reason": f"holdout mean net {m} bp per trade <= 0 at desk-v1",
        }
    sleeve = (cross["mean_per_trade_bp"] or 0.0) > 0 and sl is not None and sl <= SLEEVE_SLOPE_T
    out = {
        "stage": "closed",
        "verdict": "watch",
        "would_be_validated_without_kill3_cap": bool(t is not None and t >= 1.0),
        "use": "combination candidate" if sleeve else "forward watch",
        "reason": (
            f"holdout mean net {m} bp per trade > 0 at desk-v1 (NW t {t}); kill 3 caps the "
            f"verdict at watch; crossed-both line {cross['mean_per_trade_bp']} bp, "
            f"slope t {sl}"
        ),
    }
    if sleeve:
        out["sleeve"] = {
            "size_dv01_usd_per_order": 3000,
            "booked_line": "both sides crossed",
            "usd_per_session_3k": cross["usd_per_session_3k"],
        }
    else:
        out["sleeve"] = None
    return out


def git(*args: str) -> str:
    """Run git in the repository; stdout stripped ('' on failure)."""
    r = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def git_state() -> dict[str, Any]:
    """Whether the plan, this script and the frozen studies are committed, clean and pushed."""
    files = [PLAN, Path(__file__).resolve(), STUDY_PATH, LIQ_PATH]
    rel = [f.relative_to(REPO).as_posix() for f in files]
    tracked = all(git("ls-files", "--error-unmatch", r) for r in rel)
    dirty = git("status", "--porcelain", "--", *rel)
    head = git("rev-parse", "HEAD")
    pushed = bool(git("branch", "-r", "--contains", "HEAD"))
    return {
        "head": head,
        "tracked": tracked,
        "clean": not dirty,
        "pushed": pushed,
        "sha256": {r: sha256(f) for r, f in zip(rel, files, strict=True) if f.is_file()},
    }


def require_committed() -> dict[str, Any]:
    """Refuse the run unless the plan and the code are committed, unchanged and pushed."""
    g = git_state()
    if not (g["tracked"] and g["clean"] and g["pushed"]):
        msg = (
            f"commit and push HOLDOUT.md and holdout_oni1.py first (tracked {g['tracked']}, "
            f"clean {g['clean']}, pushed {g['pushed']})"
        )
        raise SystemExit(msg)
    return g


def now() -> str:
    """UTC time, ISO."""
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def dump(path: Path, obj: Any, *, exclusive: bool = False) -> None:
    """Write JSON (``exclusive``: fail if the file exists)."""
    with path.open("x" if exclusive else "w") as f:
        f.write(json.dumps(obj, indent=1, default=str) + "\n")


def report_md(res: dict[str, Any]) -> str:
    """The short holdout report (aggregates only)."""
    d, s1 = res["decision"], res["stage1"]
    lines = [
        "# ONI-1 · Holdout result (single run)",
        "",
        f"Run {res['receipt']['started_utc']} .. {res['receipt'].get('finished_utc')}, commit "
        f"`{res['receipt']['git']['head'][:12]}`, plan `HOLDOUT.md`, window "
        f"{s1['window'][0]} .. {s1['window'][1]} (`configs/holdouts.toml` `[oni1]`).",
        "",
        f"**Stage 1 (flow only):** {s1['signals']} signals ({s1['long_after_sell']} long, "
        f"{s1['short_after_buy']} short) in {s1['scored_sessions']} scored sessions; expected "
        f"{EXPECTED_SIGNALS[0]}-{EXPECTED_SIGNALS[1]}.",
        "",
        f"**Decision:** verdict `{d['verdict']}`, use `{d['use']}`, stage `{d['stage']}`. "
        f"{d['reason']}.",
    ]
    rep = res.get("holdout")
    if rep:
        h = rep["H1"]
        lines += [
            "",
            "| line (per trade, bp; USD 3k DV01 per order) | trades | mean | per session "
            "| daily NW t | USD per session |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for name, c in rep["cost_lines"].items():
            lines.append(
                f"| {name} | {c['trades']} | {c['mean_per_trade_bp']} | "
                f"{c['per_session_bp']} | {c['nw_t_daily']} | {c['usd_per_session_3k']} |"
            )
        sl, sd = rep["slope"], rep["sides_vs_unconditional"]
        le = rep["late_entry"]
        lines += [
            "",
            f"- Slope of the overnight return on z: {sl['slope_bp_per_unit_z']} bp per unit "
            f"(White t {sl['t_white']}, {sl['n']} sessions).",
            f"- Sides against the window's unconditional overnight return "
            f"({sd['all_sessions_long_bp']} bp): long after selling "
            f"{sd['long_after_sell']['excess_over_unconditional_bp']}, short after buying "
            f"{sd['short_after_buy']['excess_over_unconditional_bp']}.",
            f"- Entry 30 / 60 minutes later, gross per trade: "
            f"{le['plus30_1900']['mean_gross_per_trade_bp']} / "
            f"{le['plus60_1930']['mean_gross_per_trade_bp']}.",
            f"- Long / short trades, net: {h['long'].get('mean_net_bp')} "
            f"({h['long']['trades']}) / {h['short'].get('mean_net_bp')} "
            f"({h['short']['trades']}); hit rate {h['hit_rate']}.",
            f"- Price fade (b), net per trade: "
            f"{rep['benchmarks']['b_price_fade']['mean_net_per_trade_bp']}; H1 minus (b) t "
            f"{rep['benchmarks']['h1_minus_price_fade']['nw_t']} (reused read, SEAS-2 lead).",
            f"- Quote replay from 2025-11-30: {json.dumps(res['quote_replay'])}.",
            f"- LIQ-1 (post-rejection, decides nothing): Delta per session "
            f"{res['liq1'].get('desk-v1', {}).get('delta_mean_per_session_bp')}.",
            "",
            "By year (net per trade, trades): "
            + ", ".join(
                f"{y} {v['mean_net_per_trade_bp']} ({v['trades']})" for y, v in h["by_year"].items()
            ),
        ]
    lines += ["", "Full numbers: `HOLDOUT_RESULT.json`. Prices are not published.", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- the runs


@dataclass(frozen=True, slots=True, kw_only=True)
class Ctx:
    """Loaded code, windows, data root and the decision cost."""

    st: ModuleType
    liq: ModuleType
    win: dict[str, tuple[dt.date, dt.date]]
    data: Path
    desk_rt_bp: float


def context() -> Ctx:
    """Load the frozen code, the windows, the main data tree and desk-v1 (never printed)."""
    data = data_root()
    st = load_frozen("oni1_claude_study", STUDY_PATH, STUDY_SHA)
    liq = load_frozen("liq1_claude_study", LIQ_PATH, LIQ_SHA)
    cost = desk_cost.load(data / "private" / "execution_cost_desk.toml")
    return Ctx(
        st=st, liq=liq, win=windows(), data=data, desk_rt_bp=cost["ZN"].round_trip_bp(SIZE_K)
    )


def stage0(cx: Ctx, tmp: Path) -> tuple[Pipe, dict[str, Any]]:
    """Development and validation from the main store, through stage 1 and the pipeline."""
    st = cx.st
    start, end = cx.win["development"][0], cx.win["holdout"][0]
    counts = build_store(cx.data, tmp, start, flow_end=end, bar_end=end, prices=False)
    st.oni1 = Store(tmp)
    st.WINDOWS = {k: cx.win[k] for k in ("development", "validation")}
    s1 = {w: stage1(st, cx.win[w])[0] for w in st.WINDOWS}
    write_bars(connect_utc(), cx.data, tmp, start, end, prices=True)
    p = run_pipeline(st, cx.desk_rt_bp)
    ident = identity(st, p)
    for w in st.WINDOWS:
        same = (
            s1[w]["signals"] == p.describe[w]["signals"]
            and s1[w]["scored_sessions"] == p.describe[w]["scored"]
        )
        ident["windows"][w]["stage1_counts_match_pipeline"] = same
        ident["passed"] = ident["passed"] and same
    ident["store_rows"] = counts
    return p, ident | {"stage1_code_path": s1}


def dev_power_inputs(p: Pipe) -> tuple[float, float]:
    """Development per-trade sd of H1 net and mean gross per trade."""
    h = p.books["development"][H1]
    tr = h[h["traded"]]
    return float(tr["net"].std(ddof=1)), float(tr["gross"].mean())


def dry_run(cx: Ctx) -> int:
    """Development and validation only: identity, every stage-2 statistic, LIQ-1, replay test."""
    with tempfile.TemporaryDirectory(prefix="oni1_dev_") as d:
        p, ident = stage0(cx, Path(d))
        out: dict[str, Any] = {
            "mode": "dry-run-dev (no holdout row read)",
            "run_utc": now(),
            "identity": ident,
            "study_sha256": STUDY_SHA,
            "liq1_study_sha256": LIQ_SHA,
        }
        vx = load_vix(cx.liq, cx.data / "macro" / "vix.csv")
        for w in ("development", "validation"):
            out[w] = window_report(cx.st, p, w)
            out[w]["liq1_post_rejection_code_path"] = liq1_rows(cx.liq, p, w, vx)
        sd, g = dev_power_inputs(p)
        out["power_code_path_100_signals"] = power(100, sd, g, cx.desk_rt_bp)
        out["quote_replay_self_test"] = replay_self_test()
        out["quote_replay_code_path_development"] = quote_replay(p, "development", cx.data)
    dump(DRYRUN, out)
    for w in ("development", "validation"):
        i = ident["windows"][w]
        print(
            f"{w}: trades {i['trades']}, net/trade {i['mean_net_per_trade_bp']}, gross "
            f"{i['mean_gross_per_trade_bp']}, NW t {i['nw_t_daily']}, stress "
            f"{i['stress_mean_net_per_trade_bp']}, differences {i['differences']}"
        )
        r = out[w]
        print(
            f"  slope {r['slope']}, late entry gross "
            f"{[v['mean_gross_per_trade_bp'] for v in r['late_entry'].values()]}, LIQ-1 Delta "
            f"{r['liq1_post_rejection_code_path']['desk-v1']['delta_mean_per_session_bp']} "
            f"(t {r['liq1_post_rejection_code_path']['desk-v1']['delta_nw_t_daily']})"
        )
    print(
        "identity passed:",
        ident["passed"],
        "| replay self-test:",
        out["quote_replay_self_test"]["passed"],
        "| wrote",
        DRYRUN.name,
    )
    return 0 if ident["passed"] and out["quote_replay_self_test"]["passed"] else 1


def holdout_stage1(cx: Ctx, tmp: Path, p0: Pipe) -> tuple[dict[str, Any], pd.Series, list[str]]:
    """Stage 1 on the holdout (no price in the store); returns the record, z and stop reasons."""
    st = cx.st
    hold = cx.win["holdout"]
    start = cx.win["development"][0]
    counts = build_store(
        cx.data,
        tmp,
        start,
        flow_end=hold[1] + dt.timedelta(days=1),
        bar_end=hold[1] + dt.timedelta(days=10),
        prices=False,
    )
    st.oni1 = Store(tmp)
    st.WINDOWS = {"holdout": hold}
    s1, z = stage1(st, hold)
    sd, g = dev_power_inputs(p0)
    s1["power"] = power(s1["signals"], sd, g, cx.desk_rt_bp)
    s1["expected_signals"] = list(EXPECTED_SIGNALS)
    s1["inside_expected_range"] = EXPECTED_SIGNALS[0] <= s1["signals"] <= EXPECTED_SIGNALS[1]
    s1["store_rows"] = counts
    stops = []
    if s1["signals"] < MIN_SIGNALS:
        stops.append(f"{s1['signals']} signals < {MIN_SIGNALS}: close without reading prices")
    gap = {
        r: n
        for r, n in s1["flow_missing_sessions_by_root"].items()
        if n > MAX_FLOW_GAP_SHARE * s1["scored_sessions"]
    }
    if gap:
        stops.append(f"flow missing for {gap}: fix the data before any price is read")
    s1["stop"] = stops
    return s1, z, stops


def refuse_if_spent() -> None:
    """The holdout is read once."""
    for f in (RESULT, CLAIM):
        if f.exists():
            msg = (
                f"{f.name} exists: the ONI-1 holdout has been run (or started). It is not run "
                "again; a crashed run is recorded in HOLDOUT.md by the owner first."
            )
            raise SystemExit(msg)


def check_stage1_record(s1: dict[str, Any]) -> None:
    """Write ``holdout_stage1.json`` or, if a committed one exists, require the same counts."""
    keys = ("signals", "scored_sessions", "long_after_sell", "short_after_buy", "by_year")
    if STAGE1.exists():
        old = json.loads(STAGE1.read_text())
        if any(old.get(k) != json.loads(json.dumps(s1[k])) for k in keys):
            msg = "stage 1 differs from holdout_stage1.json: stop (no price has been read)"
            raise SystemExit(msg)
    else:
        dump(STAGE1, s1, exclusive=True)


def holdout_run(cx: Ctx, *, stage1_only: bool) -> int:
    """Stage 0, stage 1, then (unless ``stage1_only`` or a stop) the claim and stage 2."""
    refuse_if_spent()
    g = require_committed()
    receipt: dict[str, Any] = {"started_utc": now(), "git": g, "python": sys.version.split()[0]}
    with tempfile.TemporaryDirectory(prefix="oni1_dev_") as d0:
        p0, ident = stage0(cx, Path(d0))
    if not ident["passed"]:
        dump(HERE / "holdout_stage0_failed.json", ident)
        print("stage 0 identity FAILED; no holdout row was read", file=sys.stderr)
        return 1
    print("stage 0: development 387 / +0.164211 and validation 173 / +0.209257 reproduced")
    with tempfile.TemporaryDirectory(prefix="oni1_hold_") as d1:
        tmp = Path(d1)
        s1, z1, stops = holdout_stage1(cx, tmp, p0)
        s1["stage0_identity"] = {
            w: {k: v for k, v in i.items() if k != "differences"}
            for w, i in ident["windows"].items()
        }
        check_stage1_record(s1)
        print(
            json.dumps(
                {
                    k: s1[k]
                    for k in (
                        "signals",
                        "long_after_sell",
                        "short_after_buy",
                        "scored_sessions",
                        "by_year",
                        "power",
                        "stop",
                    )
                },
                indent=1,
                default=str,
            )
        )
        print(
            f"expected signals {EXPECTED_SIGNALS[0]}-{EXPECTED_SIGNALS[1]} (Fable); "
            f"inside: {s1['inside_expected_range']}"
        )
        if stage1_only:
            return 0
        res: dict[str, Any] = {
            "study": "ONI-1",
            "candidate_id": H1,
            "cost_id": "desk-v1",
            "stress_cost_ids": ["tick-v1", "cross-both 0.2232 bp", "one side crossed"],
            "decision_size_dv01_usd": 3000,
            "stage1": s1,
        }
        if stops:
            res["decision"] = {
                "stage": "closed",
                "verdict": "watch",
                "use": "none",
                "reason": "stage-1 stop: " + "; ".join(stops) + " (no price read)",
            }
            return finish(res, receipt)
        dump(CLAIM, {"claimed_utc": now(), "git_head": g["head"]}, exclusive=True)
        res |= stage2(cx, tmp, z1)
    return finish(res, receipt)


def stage2(cx: Ctx, tmp: Path, z1: pd.Series) -> dict[str, Any]:
    """Prices: the decision line and every declared line (HOLDOUT.md section 4)."""
    st, hold = cx.st, cx.win["holdout"]
    write_bars(
        connect_utc(),
        cx.data,
        tmp,
        cx.win["development"][0],
        hold[1] + dt.timedelta(days=10),
        prices=True,
    )
    p = run_pipeline(st, cx.desk_rt_bp)
    ix = p.idx["holdout"]
    if not np.allclose(p.sig.loc[ix, "z_h1"], z1.loc[ix], equal_nan=True):
        msg = "stage-2 z differs from stage 1"
        raise AssertionError(msg)
    rep = window_report(st, p, "holdout")
    vx = load_vix(cx.liq, cx.data / "macro" / "vix.csv")
    return {
        "holdout": rep,
        "decision": decide(rep),
        "liq1": liq1_rows(cx.liq, p, "holdout", vx),
        "quote_replay": quote_replay(p, "holdout", cx.data),
    }


def finish(res: dict[str, Any], receipt: dict[str, Any]) -> int:
    """Write HOLDOUT_RESULT.json (once) and holdout_report.md."""
    receipt["finished_utc"] = now()
    res["receipt"] = receipt
    res.setdefault("liq1", {})
    res.setdefault("quote_replay", {})
    dump(RESULT, res, exclusive=True)
    REPORT.write_text(report_md(res))
    d = res["decision"]
    print(f"verdict {d['verdict']}, use {d['use']}: {d['reason']}")
    return 0


def main() -> int:
    """Parse the mode and run."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run-dev",
        action="store_true",
        help="development and validation only (no holdout row is read)",
    )
    mode.add_argument(
        "--stage1-only",
        action="store_true",
        help="stage 0 and stage 1 (holdout flow counts, no price)",
    )
    a = ap.parse_args()
    cx = context()
    if a.dry_run_dev:
        return dry_run(cx)
    return holdout_run(cx, stage1_only=a.stage1_only)


if __name__ == "__main__":
    sys.exit(main())
