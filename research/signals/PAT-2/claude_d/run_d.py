"""PAT-2 screener D (Claude, run ``claude-r1-20261208``): chart patterns on 2h, 4h and daily bars.

Binding: ``research/signals/PAT-2/README.md`` and sections 1-3 of
``research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md`` (defaults only). Rulings
R1-R60 are numbered in ``REPORT.md`` (written before any return was computed). Stages, run from the
worktree root with ``USTALPHA_DATA_DIR`` pointing at the data tree::

    uv run --locked python research/signals/PAT-2/claude_d/run_d.py counts   # no return computed
    PAT2_DESK_V2_BP_PER_ORDER=... uv run --locked python .../run_d.py stage1  # 2010-06-07..2018
    PAT2_DESK_V2_BP_PER_ORDER=... uv run --locked python .../run_d.py stage2  # 2019-2024, once

``counts`` writes ``counts.csv`` and the geometry plots (patterns drawn to their confirmation bar).
``stage1`` reads sessions up to 2018-12-31 only. ``stage2`` reads 2019-2024 once, for the stage-2
settings chosen by ``stage1``, and refuses to run twice. Nothing dated 2025-01-01 or later is read.
The desk-v2 per-order cost comes from the environment and is never written; desk-v1 parameters are
read through ``ustalpha.eval.desk_cost`` and never written either. Outputs are aggregates only.
"""

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pat2d_data as pdata
import pat2d_detect as pdet
import pat2d_sim as psim
from scipy.stats import ks_2samp, norm

from ustalpha.config import REPO_ROOT
from ustalpha.ta.stats import family_test

type FloatArray = npt.NDArray[np.float64]
type Row = dict[str, Any]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
DEV: Final = (date(2010, 6, 7), date(2018, 12, 31))
VAL: Final = (date(2019, 1, 1), date(2022, 12, 31))
REC: Final = (date(2023, 1, 1), date(2024, 12, 31))
STAGE2_LOAD: Final = date(2018, 1, 1)  # lookback for patterns running into 2019 (R50)
HYPS: Final = ("H1", "H2")
SUBPERIODS: Final = {"2010-12": (2010, 2012), "2013-15": (2013, 2015), "2016-18": (2016, 2018)}
TOP_N: Final = 5
SEED: Final = 20261208
DRAWS: Final = 2000
BLOCK: Final = 10.0
ENV_V2: Final = "PAT2_DESK_V2_BP_PER_ORDER"
NOTE: Final = "PAT-2 screener D (claude_d); rulings in research/signals/PAT-2/claude_d/REPORT.md"
RESULTS: Final = OUT / "results.json"


def code_hash() -> str:
    """SHA-256 of the screener's code files (sorted by name)."""
    h = hashlib.sha256()
    for p in sorted(OUT.glob("*.py")):
        if p.name.startswith("test_"):
            continue
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def setting_id(pattern: str, size: str) -> str:
    """Setting name, e.g. ``CP01-2h``."""
    return f"{pattern}-{size}"


# ------------------------------------------------------------------------------- preparation


@dataclass(frozen=True, slots=True, kw_only=True)
class Prepared:
    """One root in one sample: minutes, bars, detections, entry clock and the book."""

    root: str
    m: pdata.Minutes
    info: pdata.SessionInfo
    bars: dict[str, pdata.Bars]
    det: dict[str, pdet.Detection]
    eligible: dict[str, npt.NDArray[np.bool_]]
    book: psim.Book


def prepare(root: str, load_first: date, first: date, last: date) -> Prepared:
    """Load ``load_first..last`` and detect; the book trades only ``first..last``."""
    m = pdata.load_minutes(root, load_first, last)
    info = pdata.session_info(m)
    cal = pdata.calendar()
    bars: dict[str, pdata.Bars] = {}
    det: dict[str, pdet.Detection] = {}
    elig: dict[str, npt.NDArray[np.bool_]] = {}
    for size in pdata.BAR_SIZES:
        b = pdata.make_bars(m, size)
        bars[size] = b
        det[size] = pdet.detect(b, info, m.sessions, m.sess_inst)
        elig[size] = pdata.entry_allowed(b, info, m.sessions, cal)
    bpp = pdata.bp_per_point(root, m.sessions)
    book = psim.make_book(m, info, bpp, first, last)
    return Prepared(root=root, m=m, info=info, bars=bars, det=det, eligible=elig, book=book)


def by_pattern(sigs: Sequence[pdet.Signal]) -> dict[str, list[pdet.Signal]]:
    """Signals grouped by pattern, in time order."""
    out: dict[str, list[pdet.Signal]] = {p: [] for p in pdet.PATTERNS}
    for g in sigs:
        out[g.pattern].append(g)
    return out


# ------------------------------------------------------------------------------- counts stage


def count_rows(p: Prepared) -> list[Row]:
    """Integrity counts per pattern and bar size (development, before any return)."""
    rows: list[Row] = []
    for size in pdata.BAR_SIZES:
        det = p.det[size]
        groups = by_pattern(det.signals)
        for pat in pdet.PATTERNS:
            sigs = [g for g in groups[pat] if _in_sample(g, p, size)]
            reasons = Counter(
                psim.tradable(g, p.eligible[size], p.bars[size], p.book) for g in sigs
            )
            rows.append(
                {
                    "pattern": pat,
                    "bar": size,
                    "root": p.root,
                    "sample": "development",
                    "detected": det.detected.get(pat, 0),
                    "confirmed": len(sigs),
                    "superseded": det.superseded.get(pat, 0),
                    "confirmed_long": sum(g.direction == 1 for g in sigs),
                    "confirmed_short": sum(g.direction == -1 for g in sigs),
                    "out_of_window": reasons["window"],
                    "volume_filtered": reasons["volume"],
                    "no_stop_or_target": reasons["no_level"],
                    "risk_capped": reasons["risk_cap"],
                    "target_passed": reasons["target_side"],
                    "entry_candidates": reasons[""],
                }
            )
    return rows


def _in_sample(g: pdet.Signal, p: Prepared, size: str) -> bool:
    day = p.m.sessions[int(p.bars[size].sess[g.t])]
    return p.book.first <= day <= p.book.last


def plot_patterns(p: Prepared, rng: np.random.Generator) -> dict[str, int]:
    """Ten sampled ZN confirmations per pattern (pooled bar sizes), drawn to confirmation."""
    shown: dict[str, int] = {}
    pool: dict[str, list[tuple[str, pdet.Signal]]] = {pat: [] for pat in pdet.PATTERNS}
    for size in pdata.BAR_SIZES:
        for g in p.det[size].signals:
            if _in_sample(g, p, size):
                pool[g.pattern].append((size, g))
    for pat, items in pool.items():
        k = min(10, len(items))
        pick = sorted(rng.choice(len(items), size=k, replace=False).tolist()) if k else []
        fig, axes = plt.subplots(2, 5, figsize=(12, 4.4))
        for ax in axes.flat:
            ax.set_xticks([])
            ax.tick_params(labelsize=5)
        for ax, j in zip(axes.flat, pick, strict=False):
            size, g = items[j]
            _panel(ax, p.bars[size], g, size)
        if not pick:
            axes.flat[0].text(0.1, 0.5, "no confirmed pattern on ZN, 2010-2018", fontsize=8)
        fig.suptitle(
            f"{pat}: ten sampled ZN confirmations (development; bars to confirmation)", fontsize=9
        )
        fig.tight_layout()
        fig.savefig(OUT / "plots" / f"geometry_{pat}.png", dpi=55)
        plt.close(fig)
        shown[pat] = k
    return shown


def _panel(ax: Any, b: pdata.Bars, g: pdet.Signal, size: str) -> None:
    seg_start = int(np.flatnonzero(b.seg == b.seg[g.t])[0])
    a = max(seg_start, g.first_t - 6)
    x = np.arange(a, g.t + 1)
    ax.vlines(x, b.low[a : g.t + 1], b.high[a : g.t + 1], color="0.55", lw=0.7)
    ax.plot(x, b.close[a : g.t + 1], ".", ms=1.5, color="0.2")
    if g.pivots:
        pt, pp = zip(*g.pivots, strict=True)
        ax.plot(pt, pp, "-o", color="tab:blue", ms=2.5, lw=0.8)
    for ln in g.lines:
        xs = np.array([max(a, int(ln.t0) - 1), g.t])
        ax.plot(xs, [ln.at(v) for v in xs], color="tab:orange", lw=0.8)
    ax.axhline(g.breakout, color="tab:purple", lw=0.5, ls=":")
    ax.plot([g.t], [g.close], marker="^" if g.direction == 1 else "v", color="tab:red", ms=5)
    if math.isfinite(g.stop):
        ax.plot([g.t - 2, g.t], [g.stop, g.stop], color="tab:red", lw=0.8)
    if math.isfinite(g.target):
        ax.plot([g.t - 2, g.t], [g.target, g.target], color="tab:green", lw=0.8)
    ax.set_title(f"{size} {g.sub} {'long' if g.direction == 1 else 'short'}", fontsize=6)


def stage_counts() -> None:
    """Write ``counts.csv`` and the geometry plots (no return is computed)."""
    rows: list[Row] = []
    shown: dict[str, int] = {}
    subs: dict[str, dict[str, int]] = {}
    for root in pdata.ROOTS:
        p = prepare(root, DEV[0], *DEV)
        rows += count_rows(p)
        for size in pdata.BAR_SIZES:
            subs[f"{root}-{size}"] = dict(sorted(p.det[size].sub_detected.items()))
        if root == "ZN":
            shown = plot_patterns(p, np.random.default_rng(SEED))
    with (OUT / "counts.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    res = _load_results()
    res["counts_stage"] = {
        "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "plots_per_pattern": shown,
        "sub_type_detections": subs,
        "code": code_hash(),
    }
    _save_results(res)


# ------------------------------------------------------------------------------- statistics


def desk_v2() -> float:
    """The desk-v2 flat per-order cost (yield bp), from the environment; never written."""
    raw = os.environ.get(ENV_V2)
    if raw is None:
        msg = f"set {ENV_V2} (desk-v2 per-order cost, yield bp) to run the return stages"
        raise SystemExit(msg)
    return float(raw)


def trade_net(trades: Sequence[psim.Trade], cost: float) -> FloatArray:
    """Net per trade (two orders)."""
    return np.array([tr.gross_bp - 2 * cost for tr in trades], dtype=float)


def setting_stats(
    trades: Sequence[psim.Trade],
    book: psim.Book,
    cost_v1: float,
    cost_v2: float,
    periods: Mapping[str, tuple[int, int]],
) -> tuple[Row, FloatArray, FloatArray]:
    """Statistics of one setting; returns (stats, daily net v1, daily net v2)."""
    n_days = len(book.cal_days)
    d1 = psim.daily_series(trades, n_days, cost_v1)
    d2 = psim.daily_series(trades, n_days, cost_v2)
    dg = psim.daily_series(trades, n_days, 0.0)
    gross = np.array([tr.gross_bp for tr in trades], dtype=float)
    n = len(trades)
    out: Row = {"n_trades": n}
    if n == 0:
        return out, d1, d2
    net1, net2 = trade_net(trades, cost_v1), trade_net(trades, cost_v2)
    t1, f1 = psim.t_stats(d1)
    t2, f2 = psim.t_stats(d2)
    tg, _ = psim.t_stats(dg)
    years = np.array([d.year for d in book.cal_days])
    sides = np.array([tr.side for tr in trades])
    out |= {
        "gross_bp_per_trade": float(gross.mean()),
        "gross_t_daily": tg,
        "gross_rt_ratio_v1": float(gross.mean() / (2 * cost_v1)),
        "net_bp_per_trade_v1": float(net1.mean()),
        "net_bp_per_day_v1": float(d1.mean()),
        "net_t_v1": t1,
        "net_t_floored_v1": f1,
        "net_bp_per_trade_v2": float(net2.mean()),
        "net_bp_per_day_v2": float(d2.mean()),
        "net_t_v2": t2,
        "net_t_floored_v2": f2,
        "hit_rate_v1": float((net1 > 0).mean()),
        "mean_hold_sessions": float(np.mean([tr.hold_days for tr in trades])),
        "n_long": int((sides == 1).sum()),
        "n_short": int((sides == -1).sum()),
        "net_long_bp_per_trade_v1": float(net1[sides == 1].mean()) if (sides == 1).any() else None,
        "net_short_bp_per_trade_v1": float(net1[sides == -1].mean())
        if (sides == -1).any()
        else None,
        "exits": dict(Counter(tr.reason for tr in trades)),
        "usd_per_day_v1": float(d1.mean() * 3000.0),
    }
    sub: Row = {}
    for name, (y0, y1) in periods.items():
        sel = (years >= y0) & (years <= y1)
        if sel.any():
            st, _ = psim.t_stats(d1[sel])
            sub[name] = {
                "net_bp_per_day_v1": float(d1[sel].mean()),
                "t": st,
                "n_trades": int(sum(y0 <= book.cal_days[tr.cal_in].year <= y1 for tr in trades)),
            }
    out["subperiods"] = sub
    tot = float(d1.sum())
    out["best_day_share_v1"] = float(d1.max() / tot) if tot > 0 else None
    k = max(1, math.ceil(0.01 * n))
    out["net_ex_best1pct_v1"] = float(np.sort(net1)[:-k].mean()) if n > k else None
    loyo = [float(d1[years != y].mean()) for y in sorted(set(years.tolist())) if (years != y).any()]
    out["leave_one_year_out_min_v1"] = min(loyo) if loyo else None
    return out, d1, d2


# ------------------------------------------------------------------------------- diagnostics


def forward_returns(p: Prepared, size: str, k: int) -> FloatArray:
    """Long return (yield bp) from a bar's fill minute to the same clock time ``k`` sessions on.

    NaN when the later session is another contract or missing.
    """
    b, m = p.bars[size], p.m
    i0 = np.searchsorted(m.ts_ns, b.close_ns, side="left")
    ok = i0 < len(m.ts_ns)
    i0c = np.minimum(i0, len(m.ts_ns) - 1)
    s = b.sess
    s2 = s + k
    valid = ok & (s2 < len(m.sessions))
    s2c = np.minimum(s2, len(m.sessions) - 1)
    valid &= m.sess_inst[s2c] == m.sess_inst[s]
    target = m.sess_start_ns[s2c] + (b.close_ns - m.sess_start_ns[s])
    i1 = np.searchsorted(m.ts_ns, target, side="left") - 1
    valid &= (i1 > i0c) & (m.sess[np.maximum(i1, 0)] == s2c)
    r = (m.close[np.maximum(i1, 0)] - m.close[i0c]) * p.book.bpp[s]
    return np.where(valid, r, np.nan)


def next_rvol(b: pdata.Bars, n: int = 3) -> FloatArray:
    """Mean relative volume of the next ``n`` bars of the same segment."""
    out = np.full(len(b), np.nan)
    for i in range(len(b) - n):
        if b.seg[i + n] == b.seg[i]:
            out[i] = float(np.nanmean(b.rvol[i + 1 : i + n + 1]))
    return out


def diagnostics(p: Prepared) -> Row:
    """LMW KS tests (1 and 5 sessions), post-confirmation volatility and volume (development)."""
    res: Row = {}
    for size in pdata.BAR_SIZES:
        b = p.bars[size]
        in_dev = np.array([DEV[0] <= p.m.sessions[int(s)] <= DEV[1] for s in b.sess])
        rets = {k: forward_returns(p, size, k) for k in (1, 5)}
        nv = next_rvol(b)
        slots = np.unique(b.slot)
        mu: dict[int, dict[int, float]] = {k: {} for k in rets}
        sd: dict[int, dict[int, float]] = {k: {} for k in rets}
        mabs: dict[int, float] = {}
        mvol: dict[int, float] = {}
        z_all: dict[int, list[float]] = {k: [] for k in rets}
        for sl in slots:
            sel = in_dev & (b.slot == sl)
            for k, r in rets.items():
                x = r[sel]
                x = x[np.isfinite(x)]
                if len(x) > 20:
                    mu[k][int(sl)], sd[k][int(sl)] = float(x.mean()), float(x.std(ddof=1))
                    z_all[k] += ((x - x.mean()) / x.std(ddof=1)).tolist()
            r1 = rets[1][sel]
            mabs[int(sl)] = float(np.nanmean(np.abs(r1))) if np.isfinite(r1).any() else math.nan
            v = nv[sel]
            mvol[int(sl)] = float(np.nanmean(v)) if np.isfinite(v).any() else math.nan
        for pat, all_sigs in by_pattern(p.det[size].signals).items():
            sigs = [g for g in all_sigs if in_dev[g.t]]
            row: Row = {"n": len(sigs)}
            for k, r in rets.items():
                for d, name in ((1, "up"), (-1, "down")):
                    z = [
                        (r[g.t] - mu[k][int(b.slot[g.t])]) / sd[k][int(b.slot[g.t])]
                        for g in sigs
                        if g.direction == d and math.isfinite(r[g.t]) and int(b.slot[g.t]) in mu[k]
                    ]
                    row[f"n_{name}_{k}d"] = len(z)
                    if len(z) >= 5:
                        ks = ks_2samp(np.array(z), np.array(z_all[k]))
                        row[f"ks_p_{name}_{k}d"] = float(ks.pvalue)
                        row[f"mean_z_{name}_{k}d"] = float(np.mean(z))
            vr = [
                abs(rets[1][g.t]) / mabs[int(b.slot[g.t])]
                for g in sigs
                if math.isfinite(rets[1][g.t]) and mabs.get(int(b.slot[g.t]), 0) > 0
            ]
            vv = [
                nv[g.t] / mvol[int(b.slot[g.t])]
                for g in sigs
                if math.isfinite(nv[g.t]) and mvol.get(int(b.slot[g.t]), 0) > 0
            ]
            row["vol_ratio_1d"] = float(np.mean(vr)) if vr else None
            row["volume_ratio_next3"] = float(np.mean(vv)) if vv else None
            res[setting_id(pat, size)] = row
    return res


# ------------------------------------------------------------------------------- trials


def trial_rows(
    stats: Mapping[str, Mapping[str, Row]],
    sample: str,
    code: str,
    extra: Mapping[str, Row] | None = None,
    note: str = NOTE,
) -> list[Row]:
    """Rows for ``trials.jsonl`` (finite values only)."""
    out: list[Row] = []
    spec = (
        ("n_trades", "count", "desk-v1"),
        ("gross_bp_per_trade", "bp", "desk-v1"),
        ("gross_t_daily", "t", "desk-v1"),
        ("net_bp_per_trade_v1", "bp", "desk-v1"),
        ("net_bp_per_day_v1", "bp", "desk-v1"),
        ("net_t_v1", "t", "desk-v1"),
        ("net_t_floored_v1", "t", "desk-v1"),
        ("net_bp_per_trade_v2", "bp", "desk-v2"),
        ("net_bp_per_day_v2", "bp", "desk-v2"),
        ("net_t_v2", "t", "desk-v2"),
    )
    for key, by_root in stats.items():
        pat, size, hyp = key.split("|")
        for root, st in by_root.items():
            cid = f"PAT-2/{hyp}/{pat}-{size}-{root}"
            n = int(st.get("n_trades", 0))
            for metric, unit, cost in spec:
                v = st.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                name = metric.removesuffix("_v1").removesuffix("_v2")
                out.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": name,
                        "value": round(float(v), 6),
                        "unit": unit,
                        "n_obs": n,
                        "cost_id": cost,
                        "code": code,
                        "status": "ok",
                        "note": note,
                    }
                )
            for metric, v in (extra or {}).get(f"{key}|{root}", {}).items():
                if v is None or not math.isfinite(float(v)):
                    continue
                out.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": round(float(v), 6),
                        "unit": "p",
                        "n_obs": n,
                        "cost_id": "desk-v1",
                        "code": code,
                        "status": "ok",
                        "note": note,
                    }
                )
    return out


def _load_results() -> Row:
    return json.loads(RESULTS.read_text()) if RESULTS.is_file() else {}


def _save_results(res: Row) -> None:
    RESULTS.write_text(json.dumps(_clean(res), indent=1, sort_keys=False) + "\n")


def _clean(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_clean(v) for v in o]
    if isinstance(o, float | np.floating):
        f = float(o)
        return round(f, 6) if math.isfinite(f) else None
    if isinstance(o, np.integer):
        return int(o)
    return o


def _write_trials(rows: Sequence[Row], mode: str) -> None:
    with (OUT / "trials.jsonl").open(mode) as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)


# ------------------------------------------------------------------------------- stage 1


def run_book(
    p: Prepared,
    cost_v1: float,
    cost_v2: float,
    periods: Mapping[str, tuple[int, int]],
    keep: set[str] | None = None,
) -> tuple[dict[str, Row], dict[str, FloatArray], dict[str, FloatArray]]:
    """All settings of one root (or the ``keep`` subset ``pattern|size|hyp``)."""
    stats: dict[str, Row] = {}
    m1: dict[str, FloatArray] = {}
    m2: dict[str, FloatArray] = {}
    for size in pdata.BAR_SIZES:
        groups = by_pattern(p.det[size].signals)
        for pat in pdet.PATTERNS:
            for hyp in HYPS:
                key = f"{pat}|{size}|{hyp}"
                if keep is not None and key not in keep:
                    continue
                trades = psim.run_setting(groups[pat], p.eligible[size], p.bars[size], p.book, hyp)
                st, d1, d2 = setting_stats(trades, p.book, cost_v1, cost_v2, periods)
                stats[key], m1[key], m2[key] = st, d1, d2
    return stats, m1, m2


def stage1(dump: Path | None) -> None:
    """Development: every setting on every root; ZN family test; stage-2 selection; diagnostics."""
    v2 = desk_v2()
    res = _load_results()
    if "counts_stage" not in res:
        msg = "run the counts stage first (integrity counts before any return)"
        raise SystemExit(msg)
    code = code_hash()
    all_stats: dict[str, dict[str, Row]] = {}
    families: Row = {}
    extra: dict[str, Row] = {}
    diag: Row = {}
    zn_matrix: dict[str, FloatArray] = {}
    for root in pdata.ROOTS:
        p = prepare(root, DEV[0], *DEV)
        stats, m1, m2 = run_book(p, pdata.desk_v1_order_bp(root), v2, SUBPERIODS)
        keys = list(stats)
        x1 = np.column_stack([m1[k] for k in keys])
        x2 = np.column_stack([m2[k] for k in keys])
        fam1 = family_test(x1, draws=DRAWS, mean_block=BLOCK, seed=SEED, lag=10)
        fam2 = family_test(x2, draws=DRAWS, mean_block=BLOCK, seed=SEED, lag=10)
        for j, k in enumerate(keys):
            stats[k] |= {"rw_p_v1": fam1.rw_p[j], "bh_q_v1": fam1.q_bh[j], "rw_p_v2": fam2.rw_p[j]}
            extra[f"{k}|{root}"] = {"rw_p": float(fam1.rw_p[j]), "bh_q": float(fam1.q_bh[j])}
            all_stats.setdefault(k, {})[root] = stats[k]
        families[root] = {
            "n_settings": len(keys),
            "n_tested_v1": fam1.n_tested,
            "rw_rejected_v1": [keys[j] for j in np.flatnonzero(fam1.rw_reject)],
            "spa_p_v1": fam1.spa_p,
            "spa_best_v1": keys[fam1.spa_best] if fam1.spa_best >= 0 else None,
            "rw_rejected_v2": [keys[j] for j in np.flatnonzero(fam2.rw_reject)],
            "spa_p_v2": fam2.spa_p,
            "n_bh_q10_v1": int(np.nansum(fam1.q_bh <= 0.10)),
            "n_positive_net_v1": int(
                sum((stats[k].get("net_bp_per_day_v1") or 0) > 0 for k in keys)
            ),
            "n_positive_gross": int(
                sum((stats[k].get("gross_bp_per_trade") or 0) > 0 for k in keys)
            ),
        }
        if root == "ZN":
            diag = diagnostics(p)
            zn_matrix = m1
            zn_days = p.book.cal_days
    zn = {k: v["ZN"] for k, v in all_stats.items()}
    ranked = sorted(
        (k for k in zn if zn[k].get("net_t_v1") is not None and math.isfinite(zn[k]["net_t_v1"])),
        key=lambda k: -zn[k]["net_t_v1"],
    )
    selected = list(dict.fromkeys(families["ZN"]["rw_rejected_v1"] + ranked[:TOP_N]))
    res["stage1"] = {
        "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "code": code,
        "window": [DEV[0].isoformat(), DEV[1].isoformat()],
        "families": families,
        "selection": {
            "stage2_settings": selected,
            "rule": "Romano-Wolf rejected (ZN, desk-v1, 5%) "
            "plus the five best ZN settings by development net NW t",
        },
        "settings": all_stats,
        "diagnostics_ZN": diag,
    }
    _save_results(res)
    _write_trials(trial_rows(all_stats, "development", code, extra), "w")
    if dump is not None:
        _dump(dump, zn_matrix, zn_days)


def _dump(path: Path, mat: Mapping[str, FloatArray], days: Sequence[date]) -> None:
    """ZN daily net matrix (desk-v1) for the family-wide merge; written outside the repository."""
    path = path.resolve()
    if path.is_relative_to(REPO_ROOT.resolve()):
        msg = "write the daily matrix outside the repository"
        raise SystemExit(msg)
    np.savez_compressed(
        path,
        days=np.array([d.isoformat() for d in days]),
        keys=np.array(list(mat)),
        x=np.column_stack(list(mat.values())),
    )


# ------------------------------------------------------------------------------- stage 2


def stage2() -> None:
    """Validation 2019-2022 and recent 2023-2024, read once, for the stage-2 settings only."""
    v2 = desk_v2()
    res = _load_results()
    if "stage1" not in res:
        msg = "stage 1 has not run"
        raise SystemExit(msg)
    if "stage2" in res:
        msg = "stage 2 has already run once; it is never re-run"
        raise SystemExit(msg)
    code = code_hash()
    if code != res["stage1"]["code"]:
        msg = "the code changed after stage 1; stage 2 must run the frozen code"
        raise SystemExit(msg)
    sel = list(res["stage1"]["selection"]["stage2_settings"])
    res["stage2"] = {"started_at": datetime.now(UTC).isoformat(timespec="seconds"), "settings": sel}
    _save_results(res)  # the read is recorded before any 2019+ row is opened
    periods = {"2019-22": (2019, 2022), "2023-24": (2023, 2024)}
    out: dict[str, dict[str, Row]] = {}
    for root in pdata.ROOTS:
        p = prepare(root, STAGE2_LOAD, VAL[0], REC[1])
        stats, _, _ = run_book(p, pdata.desk_v1_order_bp(root), v2, periods, keep=set(sel))
        for k, v in stats.items():
            out.setdefault(k, {})[root] = v
    gates: Row = {}
    pvals = []
    for k in sel:
        z = out[k]["ZN"]
        ft = z.get("net_t_floored_v1")
        pvals.append(norm.sf(ft) if ft is not None and math.isfinite(ft) else 1.0)
    holm = _holm(pvals)
    for j, k in enumerate(sel):
        z = out[k]["ZN"]
        sub = z.get("subperiods", {})
        rep = {r: (out[k][r].get("net_bp_per_day_v1") or 0.0) for r in pdata.ROOTS if r != "ZN"}
        mean = z.get("net_bp_per_day_v1") or 0.0
        ft = z.get("net_t_floored_v1")
        g = {
            "net_positive": mean > 0,
            "floored_t_ge_2": ft is not None and math.isfinite(ft) and ft >= 2.0,
            "holm_p": holm[j],
            "holm_pass": holm[j] <= 0.05,
            "positive_2019_22": (sub.get("2019-22", {}).get("net_bp_per_day_v1") or 0) > 0,
            "positive_2023_24": (sub.get("2023-24", {}).get("net_bp_per_day_v1") or 0) > 0,
            "gross_ge_3x_rt": (z.get("gross_rt_ratio_v1") or 0) >= 3.0,
            "replication_same_sign": [r for r, v in rep.items() if mean > 0 and v > 0],
        }
        g["pass"] = bool(
            g["net_positive"]
            and g["floored_t_ge_2"]
            and g["holm_pass"]
            and g["positive_2019_22"]
            and g["positive_2023_24"]
            and g["gross_ge_3x_rt"]
            and g["replication_same_sign"]
        )
        gates[k] = g
    res["stage2"] |= {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "code": code,
        "window": [VAL[0].isoformat(), REC[1].isoformat()],
        "results": out,
        "gates": gates,
    }
    _save_results(res)
    pooled = (
        NOTE + "; sample = pooled 2019-2024 (validation 2019-2022 + recent 2023-2024), read once"
    )
    _write_trials(trial_rows(out, "validation", code, note=pooled), "a")


def _holm(p: Sequence[float]) -> list[float]:
    """Holm-adjusted p-values."""
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for i, j in enumerate(order):
        run = max(run, min(1.0, (m - i) * p[j]))
        adj[j] = run
    return adj.tolist()


def main(argv: Sequence[str] | None = None) -> None:
    """Command line: ``counts``, ``stage1`` or ``stage2``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=("counts", "stage1", "stage2"))
    ap.add_argument("--dump-daily", type=Path, default=None)
    args = ap.parse_args(argv)
    match args.stage:
        case "counts":
            stage_counts()
        case "stage1":
            stage1(args.dump_daily)
        case "stage2":
            stage2()


if __name__ == "__main__":
    main()
