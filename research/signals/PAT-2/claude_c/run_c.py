"""PAT-2 screener C (multi-day book: 2 h, 4 h, daily bars), run ``claude-r0-20261208``.

Phases, run in this order (each writes its part of ``results.json``)::

    uv run --locked python research/signals/PAT-2/claude_c/run_c.py counts   # before any return
    uv run --locked python research/signals/PAT-2/claude_c/run_c.py stage1   # development
    uv run --locked python research/signals/PAT-2/claude_c/run_c.py stage2   # 2019-2024, once
    uv run --locked python research/signals/PAT-2/claude_c/run_c.py diag     # LMW, vol, volume
    uv run --locked python research/signals/PAT-2/claude_c/run_c.py trials   # trials.jsonl

Data: ``USTALPHA_DATA_DIR`` (read-only); desk-v1 per order from ``ustalpha.eval.desk_cost`` (never
printed); desk-v2 per order from the private environment variable ``PAT2_DESK_V2_BP`` (never
written). Optional cache of detections: ``PAT2C_CACHE_DIR``. Rules: ``README.md`` of PAT-2 and the
pattern catalogue sections 1-3; rulings in ``REPORT.md``.
"""

import hashlib
import json
import logging
import math
import os
import pickle
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

HERE: Final = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from pat2c_bars import (  # noqa: E402  (sibling modules of this study folder)
    ROOTS,
    SIZES,
    Bars,
    Marks,
    Minutes,
    build_bars,
    day_int,
    int_day,
    load_minutes,
    marks_of,
    session_levels,
)
from pat2c_detect import CPS, Counts, Detector, Signal  # noqa: E402
from pat2c_sim import (  # noqa: E402
    Calendar,
    Window,
    book,
    bpp_on_marks,
    entry_ok,
    load_calendar,
    risk_ok,
    roll_block,
    simulate,
)

from ustalpha.config import DATA_DIR, REPO_ROOT  # noqa: E402
from ustalpha.eval import desk_cost  # noqa: E402
from ustalpha.screen import marks as screen_marks  # noqa: E402
from ustalpha.ta.stats import family_test, nw_se  # noqa: E402

log = logging.getLogger("pat2c")
RUN_ID: Final = "claude-r0-20261208"
HYPS: Final = ("H1", "H2")
DEV: Final = Window(start=day_int(date(2010, 6, 7)), end=day_int(date(2018, 12, 31)))
VAL: Final = Window(start=day_int(date(2019, 1, 1)), end=day_int(date(2022, 12, 31)))
REC: Final = Window(start=day_int(date(2023, 1, 1)), end=day_int(date(2024, 12, 31)))
S2: Final = Window(start=VAL.start, end=REC.end)
DEV_END: Final = date(2018, 12, 31)
S2_END: Final = date(2024, 12, 31)
NW_LAG: Final = 10
BLOCK: Final = 10.0
DRAWS: Final = 2000
SEED: Final = 20261208
TOP_N: Final = 5
SUBPERIODS: Final = (("2010-12", 2010, 2012), ("2013-15", 2013, 2015), ("2016-18", 2016, 2018))
RESULTS: Final = HERE / "results.json"
PLOTS: Final = HERE / "plots"
CODE_FILES: Final = ("run_c.py", "pat2c_bars.py", "pat2c_detect.py", "pat2c_sim.py")


def code_hash() -> str:
    """sha256 of the study's code files, in a fixed order."""
    h = hashlib.sha256()
    for name in CODE_FILES:
        h.update((HERE / name).read_bytes())
    return h.hexdigest()


def desk_v2_bp() -> float:
    """desk-v2 per-order cost (private; supplied at run time, never written)."""
    raw = os.environ.get("PAT2_DESK_V2_BP")
    if raw is None:
        msg = "set PAT2_DESK_V2_BP (private desk-v2 per-order cost, bp of yield)"
        raise RuntimeError(msg)
    return float(raw)


def desk_v1_bp(root: str) -> float:
    """desk-v1 per-order cost at USD 3k DV01 (private; never printed)."""
    return desk_cost.load()[root].order_cost_bp(desk_cost.DECISION_K)


# --------------------------------------------------------------------------- detection


@dataclass(frozen=True, slots=True, kw_only=True)
class RootData:
    """One root's minutes, marks, bars, signals, counts and entry flags per bar size."""

    root: str
    mins: Minutes
    marks: Marks
    bars: dict[str, Bars]
    signals: dict[str, list[Signal]]
    counts: dict[str, dict[str, Counts]]
    ok: dict[str, np.ndarray]


def detect_root(root: str, end: date, cal: Calendar) -> RootData:
    """Load minutes through ``end`` and run every pattern on every bar size (cached on request)."""
    cache_dir = os.environ.get("PAT2C_CACHE_DIR")
    cache = (
        Path(cache_dir) / f"{root}_{end.isoformat()}_{code_hash()[:12]}.pkl" if cache_dir else None
    )
    if cache is not None and cache.exists():
        with cache.open("rb") as fh:
            out: RootData = pickle.load(fh)
        return out
    mins = load_minutes(root, end, DATA_DIR)
    mk = marks_of(mins)
    lev = session_levels(mins)
    block = roll_block(mins)
    bars, sigs, counts, oks = {}, {}, {}, {}
    for size in SIZES:
        b = build_bars(mins, size)
        det = Detector(root, b, mins, lev)
        det.run()
        bars[size], sigs[size], counts[size] = b, det.signals, det.counts
        oks[size] = entry_ok(b, mk, cal, block)
        log.info("%s %s: %d bars, %d signals", root, size, len(b), len(det.signals))
    out = RootData(root=root, mins=mins, marks=mk, bars=bars, signals=sigs, counts=counts, ok=oks)
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open("wb") as fh:
            pickle.dump(out, fh)
    return out


def in_window(rd: RootData, size: str, s: Signal, w: Window) -> bool:
    """The confirmation bar's session lies in the window."""
    return w.start <= int(rd.bars[size].sess[s.t]) <= w.end


# --------------------------------------------------------------------------- counts and plots


def phase_counts(cal: Calendar) -> None:
    """Integrity counts per pattern x bar x contract in development, and ZN geometry plots."""
    rows = []
    zn: RootData | None = None
    for root in ROOTS:
        rd = detect_root(root, DEV_END, cal)
        if root == "ZN":
            zn = rd
        for size in SIZES:
            for cp in CPS:
                sig = [s for s in rd.signals[size] if s.cp == cp and in_window(rd, size, s, DEV)]
                elig = [s for s in sig if rd.ok[size][s.t]]
                rows.append(
                    {
                        "root": root,
                        "bar": size,
                        "cp": cp,
                        "detected": rd.counts[size][cp].detected,
                        "confirmed": len(sig),
                        "eligible": len(elig),
                        "risk_ok": sum(risk_ok(s) for s in elig),
                        "long": sum(s.d == 1 for s in sig),
                        "short": sum(s.d == -1 for s in sig),
                    }
                )
    pd.DataFrame(rows).to_csv(HERE / "counts.csv", index=False)
    if zn is None:
        msg = "ZN was not processed"
        raise RuntimeError(msg)
    plot_geometry(zn)
    write_results(
        "counts",
        {"note": "development 2010-06-07..2018-12-31; see counts.csv", "code": code_hash()},
    )


def plot_geometry(rd: RootData) -> None:
    """Ten sampled ZN confirmations per pattern (pooled over bar sizes), one PNG per pattern."""
    PLOTS.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)
    for cp in CPS:
        pool = [
            (size, s)
            for size in SIZES
            for s in rd.signals[size]
            if s.cp == cp and in_window(rd, size, s, DEV)
        ]
        fig, axes = plt.subplots(2, 5, figsize=(15, 5.6))
        pick = rng.choice(len(pool), size=min(10, len(pool)), replace=False) if pool else []
        for ax, j in zip(axes.flat, list(pick) + [None] * 10, strict=False):
            if j is None:
                ax.axis("off")
                continue
            size, s = pool[int(j)]
            _draw(ax, rd, size, s)
        fig.suptitle(
            f"{cp} on ZN, development: {len(pool)} confirmations, 10 sampled "
            "(bars: high-low; dots: pivots; triangle: confirmation)",
            fontsize=10,
        )
        fig.tight_layout()
        fig.savefig(PLOTS / f"geometry_{cp}.png", dpi=55)
        plt.close(fig)


def _draw(ax: Any, rd: RootData, size: str, s: Signal) -> None:
    b = rd.bars[size]
    seg_start = int(np.flatnonzero(b.seg == b.seg[s.t])[0])
    seg_end = int(np.flatnonzero(b.seg == b.seg[s.t])[-1])
    pts = [p[0] for p in s.geom.pts] + [s.ip_first]
    a = max(seg_start, min(pts) - 5)
    z = min(seg_end, s.t + 12)
    x = np.arange(a, z + 1)
    ax.vlines(x, b.lo[a : z + 1], b.h[a : z + 1], color="0.55", lw=0.8)
    ax.plot(x, b.c[a : z + 1], color="0.2", lw=0.6)
    if s.geom.pts:
        ax.plot(
            [p[0] for p in s.geom.pts],
            [p[1] for p in s.geom.pts],
            "o-",
            color="tab:blue",
            ms=3,
            lw=0.8,
        )
    for i0, p0, i1, p1 in s.geom.lines:
        ax.plot([i0, i1], [p0, p1], color="tab:orange", lw=0.9)
    for lv in s.geom.levels:
        ax.axhline(lv, color="tab:orange", lw=0.7, ls="--")
    ax.plot([s.t], [s.close], "^" if s.d == 1 else "v", color="tab:red", ms=7)
    ax.hlines([s.stop], s.t, z, color="tab:red", lw=0.8, ls=":")
    if math.isfinite(s.target):
        ax.hlines([s.target], s.t, z, color="tab:green", lw=0.8, ls=":")
    day = int_day(int(b.sess[s.t]))
    ax.set_title(f"{size} {day} {'long' if s.d == 1 else 'short'} {s.sub}".strip(), fontsize=8)
    ax.tick_params(labelsize=6)
    ax.set_xlabel("bar index", fontsize=6)
    ax.set_ylabel("price, points", fontsize=6)


# --------------------------------------------------------------------------- statistics


def floored_t(x: np.ndarray, lag: int = NW_LAG) -> float:
    """Mean over max(Newey-West SE, iid SE): the floored daily t."""
    v = np.asarray(x, dtype=float)
    if len(v) < 10:
        return math.nan
    se = max(nw_se(v, lag), float(v.std(ddof=1)) / math.sqrt(len(v)))
    return float(v.mean() / se) if se > 0 else math.nan


def nw_t(x: np.ndarray, lag: int = NW_LAG) -> float:
    """Newey-West t of the mean (NaN without variance)."""
    v = np.asarray(x, dtype=float)
    se = nw_se(v, lag)
    return float(v.mean() / se) if math.isfinite(se) and se > 0 else math.nan


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingRun:
    """Daily series and trade list of one setting in one window."""

    days: np.ndarray  # day_int of sessions in the window
    gross: np.ndarray
    net1: np.ndarray
    net2: np.ndarray
    trade_gross: np.ndarray
    trade_d: np.ndarray
    trade_marks: np.ndarray
    trade_entry_day: np.ndarray
    reasons: list[str]


def run_setting(  # noqa: PLR0917  (one setting's inputs, all required)
    rd: RootData, size: str, cp: str, hyp: str, w: Window, bpp: np.ndarray, c1: float, c2: float
) -> SettingRun:
    """Simulate and book one setting in window ``w``."""
    sigs = [s for s in rd.signals[size] if s.cp == cp]
    trades = simulate(sigs, rd.bars[size], rd.mins, rd.marks, rd.ok[size], hyp, w)
    bk = book(trades, rd.marks, bpp)
    inside = (rd.marks.sess >= w.start) & (rd.marks.sess <= w.end)
    if (bk.orders[~inside] > 0).any():
        msg = f"{rd.root} {size} {cp} {hyp}: P&L booked outside the window"
        raise RuntimeError(msg)
    g, o = bk.gross_bp[inside], bk.orders[inside]
    return SettingRun(
        days=rd.marks.sess[inside],
        gross=g,
        net1=g - o * c1,
        net2=g - o * c2,
        trade_gross=bk.trade_gross_bp,
        trade_d=np.array([t.d for t in trades]),
        trade_marks=bk.trade_marks,
        trade_entry_day=rd.marks.sess[bk.trade_entry_mark],
        reasons=[t.reason for t in trades],
    )


def summarize(r: SettingRun, c1: float, c2: float) -> dict[str, Any]:
    """Per-setting statistics (yield bp per USD 3k DV01; t = Newey-West lag 10 on daily net)."""
    n = len(r.trade_gross)
    years = np.array([int_day(int(k)).year for k in r.days])
    out: dict[str, Any] = {
        "n_trades": n,
        "n_days": len(r.days),
        "gross_bp_per_trade": float(r.trade_gross.mean()) if n else math.nan,
        "net_v1_bp_per_trade": float(r.trade_gross.mean() - 2 * c1) if n else math.nan,
        "net_v2_bp_per_trade": float(r.trade_gross.mean() - 2 * c2) if n else math.nan,
        "gross_to_rt_v1": float(r.trade_gross.mean() / (2 * c1)) if n else math.nan,
        "hit_rate_v1": float((r.trade_gross > 2 * c1).mean()) if n else math.nan,
        "mean_sessions_held": float(r.trade_marks.mean()) if n else math.nan,
        "net_v1_bp_per_day": float(r.net1.mean()),
        "net_v2_bp_per_day": float(r.net2.mean()),
        "gross_bp_per_day": float(r.gross.mean()),
        "t_v1": nw_t(r.net1),
        "t_v2": nw_t(r.net2),
        "t_gross": nw_t(r.gross),
        "long_n": int((r.trade_d == 1).sum()),
        "short_n": int((r.trade_d == -1).sum()),
        "long_gross_bp": float(r.trade_gross[r.trade_d == 1].mean())
        if (r.trade_d == 1).any()
        else math.nan,
        "short_gross_bp": float(r.trade_gross[r.trade_d == -1].mean())
        if (r.trade_d == -1).any()
        else math.nan,
        "exit_share": {k: r.reasons.count(k) / n for k in ("stop", "target", "time")} if n else {},
    }
    sub = {}
    for name, y0, y1 in SUBPERIODS:
        sel = (years >= y0) & (years <= y1)
        if sel.any():
            sub[name] = {"net_v1_bp_per_day": float(r.net1[sel].mean()), "t_v1": nw_t(r.net1[sel])}
    out["subperiods"] = sub
    if n:
        best_day = float(np.abs(r.net1).max())
        out["best_day_share"] = best_day / float(np.abs(r.net1).sum())
    return out


def bpp_for(root: str, sample: str, mk: Marks) -> np.ndarray:
    """RISK-1 yield bp per price point on each mark (``ustalpha.screen.marks``)."""
    tm = screen_marks.treasury_marks([root], sample=sample)
    s = pd.Series(tm["bp_per_point"].to_numpy(dtype=float), index=pd.Index(tm["session_date"]))
    return bpp_on_marks(mk, s.dropna())


def setting_name(root: str, size: str, cp: str, hyp: str) -> str:
    """Canonical candidate id: ``PAT-2/<hyp>-<cp>/<root>-<bar>``."""
    return f"PAT-2/{hyp}-{cp}/{root.lower()}-{size}"


def phase_stage1(cal: Calendar) -> None:
    """Development: every setting on every contract; ZN family test; stage-2 settings."""
    c2 = desk_v2_bp()
    settings: dict[str, Any] = {}
    zn_cols: list[str] = []
    zn_mat1: list[np.ndarray] = []
    zn_mat2: list[np.ndarray] = []
    for root in ROOTS:
        rd = detect_root(root, DEV_END, cal)
        bpp = bpp_for(root, "development", rd.marks)
        c1 = desk_v1_bp(root)
        for size in SIZES:
            for cp in CPS:
                for hyp in HYPS:
                    r = run_setting(rd, size, cp, hyp, DEV, bpp, c1, c2)
                    name = setting_name(root, size, cp, hyp)
                    settings[name] = {
                        "root": root,
                        "bar": size,
                        "cp": cp,
                        "hyp": hyp,
                        **summarize(r, c1, c2),
                    }
                    if root == "ZN":
                        zn_cols.append(name)
                        zn_mat1.append(r.net1)
                        zn_mat2.append(r.net2)
        log.info("stage 1 %s done", root)
    fam = {}
    for cost, mat in (("desk-v1", zn_mat1), ("desk-v2", zn_mat2)):
        ft = family_test(np.column_stack(mat), draws=DRAWS, mean_block=BLOCK, seed=SEED, lag=NW_LAG)
        for j, name in enumerate(zn_cols):
            key = "v1" if cost == "desk-v1" else "v2"
            settings[name][f"rw_p_{key}"] = float(ft.rw_p[j])
            settings[name][f"bh_q_{key}"] = float(ft.q_bh[j])
            settings[name][f"rw_reject_{key}"] = bool(ft.rw_reject[j])
        fam[cost] = {
            "n_settings": len(zn_cols),
            "n_tested": ft.n_tested,
            "rw_rejected": [zn_cols[j] for j in np.flatnonzero(ft.rw_reject)],
            "spa_p": ft.spa_p,
            "spa_best": zn_cols[ft.spa_best] if ft.spa_best >= 0 else "",
            "bh_q_le_0.10": [zn_cols[j] for j in np.flatnonzero(ft.q_bh <= 0.10)],
        }
    t1 = {n: settings[n]["t_v1"] for n in zn_cols if math.isfinite(settings[n]["t_v1"])}
    top = sorted(t1, key=lambda n: -t1[n])[:TOP_N]
    chosen = sorted(set(fam["desk-v1"]["rw_rejected"]) | set(top))
    write_results(
        "stage1",
        {
            "settings": settings,
            "family": fam,
            "top5_by_t": top,
            "stage2_settings": chosen,
            "code": code_hash(),
        },
    )


def phase_stage2(cal: Calendar) -> None:
    """2019-2024, once, for the stage-2 settings only (all five contracts)."""
    res = json.loads(RESULTS.read_text())
    chosen = res["stage1"]["stage2_settings"]
    keys = [
        (
            n.split("/")[1].split("-", 1)[1],
            n.split("/")[2].split("-")[1],
            n.split("/")[1].split("-")[0],
        )
        for n in chosen
    ]  # (cp, size, hyp)
    c2 = desk_v2_bp()
    out: dict[str, Any] = {}
    daily: dict[str, np.ndarray] = {}
    for root in ROOTS:
        rd = detect_root(root, S2_END, cal)
        bpp = bpp_for(root, "recent", rd.marks)
        c1 = desk_v1_bp(root)
        dev_check = _dev_identity(root, rd, keys, cal)
        for cp, size, hyp in keys:
            r = run_setting(rd, size, cp, hyp, S2, bpp, c1, c2)
            name = setting_name(root, size, cp, hyp)
            years = np.array([int_day(int(k)).year for k in r.days])
            parts = {}
            for lab, y0, y1 in (("2019-22", 2019, 2022), ("2023-24", 2023, 2024)):
                sel = (years >= y0) & (years <= y1)
                tsel = np.array(
                    [y0 <= int_day(int(k)).year <= y1 for k in r.trade_entry_day], dtype=bool
                )
                parts[lab] = {
                    "net_v1_bp_per_day": float(r.net1[sel].mean()),
                    "net_v2_bp_per_day": float(r.net2[sel].mean()),
                    "t_v1": nw_t(r.net1[sel]),
                    "n_trades": int(tsel.sum()),
                    "n_days": int(sel.sum()),
                }
            out[name] = {
                "root": root,
                "bar": size,
                "cp": cp,
                "hyp": hyp,
                **summarize(r, c1, c2),
                "floored_t_v1": floored_t(r.net1),
                "floored_t_v2": floored_t(r.net2),
                "parts": parts,
                "dev_signals_identical": dev_check,
            }
            daily[name] = r.net1
        log.info("stage 2 %s done", root)
    verdicts = _stage2_verdicts(chosen, out)
    write_results("stage2", {"settings": out, "verdicts": verdicts, "code": code_hash()})


def _dev_identity(root: str, rd: RootData, keys: list[tuple[str, str, str]], cal: Calendar) -> bool:
    """Development signals of the stage-2 patterns are identical when later data is read."""
    dev = detect_root(root, DEV_END, cal)
    for cp, size, _ in keys:
        a = [
            (s.t, s.d, s.stop, s.target)
            for s in dev.signals[size]
            if s.cp == cp and in_window(dev, size, s, DEV)
        ]
        b = [
            (s.t, s.d, s.stop, s.target)
            for s in rd.signals[size]
            if s.cp == cp and in_window(rd, size, s, DEV)
        ]
        if a != b:
            return False
    return True


def _stage2_verdicts(chosen: list[str], out: dict[str, Any]) -> dict[str, Any]:
    """Stage-2 gates on ZN (README section "Windows and decision").

    Pooled mean > 0, floored t >= 2 with Holm, both windows > 0, gross >= 3x the round trip, and a
    replication contract with the same sign.
    """
    zn = [n for n in chosen if n.endswith(("zn-2h", "zn-4h", "zn-1d"))]
    ts = np.array([out[n]["floored_t_v1"] for n in zn], dtype=float)
    p = stats.norm.sf(np.nan_to_num(ts, nan=-np.inf))
    order = np.argsort(p)
    m = len(p)
    holm = np.empty(m)
    run = 0.0
    for rank, j in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[j]))
        holm[j] = run
    verdicts = {}
    for j, name in enumerate(zn):
        o = out[name]
        _, rest = name.split("/", 1)
        tag, bar = rest.split("/")
        reps = [
            setting_name(r, bar.split("-")[1], tag.split("-", 1)[1], tag.split("-")[0])
            for r in ROOTS
            if r != "ZN"
        ]
        sign = np.sign(o["net_v1_bp_per_day"])
        rep_same = [r for r in reps if r in out and np.sign(out[r]["net_v1_bp_per_day"]) == sign]
        gates = {
            "pooled_mean_gt_0": o["net_v1_bp_per_day"] > 0,
            "floored_t_ge_2": bool(o["floored_t_v1"] >= 2.0),
            "holm_p_le_0.05": bool(holm[j] <= 0.05),
            "both_windows_gt_0": all(v["net_v1_bp_per_day"] > 0 for v in o["parts"].values()),
            "gross_ge_3x_rt": bool(o["gross_to_rt_v1"] >= 3.0),
            "replication_same_sign": bool(sign > 0 and rep_same),
        }
        verdicts[name] = {
            "gates": gates,
            "holm_p": float(holm[j]),
            "pass": all(gates.values()),
            "replications_same_sign": rep_same,
        }
    return verdicts


# --------------------------------------------------------------------------- diagnostics


def forward_returns(b: Bars, h_sessions: int) -> np.ndarray:
    """Change to the close of the same bar-of-day ``h`` sessions later, in ATR units.

    Same contract only; ATR of bar t-1; NaN where the later bar does not exist.
    """
    key = pd.MultiIndex.from_arrays([b.seg, b.sess, b.bin])
    pos = pd.Series(np.arange(len(b.c)), index=key)
    sess_order = {}
    for seg in np.unique(b.seg):
        s = np.unique(b.sess[b.seg == seg])
        sess_order.update({(int(seg), int(x)): i for i, x in enumerate(s)})
    seg_sessions = {int(seg): np.unique(b.sess[b.seg == seg]) for seg in np.unique(b.seg)}
    out = np.full(len(b.c), np.nan)
    for i in range(len(b.c)):
        seg, ss = int(b.seg[i]), int(b.sess[i])
        k = sess_order[(seg, ss)] + h_sessions
        arr = seg_sessions[seg]
        if k >= len(arr):
            continue
        j = pos.get((seg, int(arr[k]), int(b.bin[i])))
        if j is not None:
            out[i] = (b.c[int(j)] - b.c[i]) / b.atr_prev[i]
    return out


def phase_diag(cal: Calendar) -> None:
    """LMW Kolmogorov-Smirnov tests, post-confirmation volatility and volume (ZN, development)."""
    rd = detect_root("ZN", DEV_END, cal)
    rows: dict[str, Any] = {}
    pvals: list[tuple[str, float]] = []
    per_session = {"2h": 12, "4h": 6, "1d": 1}
    for size in SIZES:
        b = rd.bars[size]
        dev = (b.sess >= DEV.start) & (b.sess <= DEV.end) & np.isfinite(b.atr_prev)
        fwd = {h: forward_returns(b, h) for h in (1, 5)}
        nb = per_session[size]
        rv = np.nan_to_num(b.rvol, nan=np.nan)
        post_rv = np.array(
            [
                np.nanmean(rv[i + 1 : i + 1 + nb]) if i + nb < len(rv) else np.nan
                for i in range(len(rv))
            ]
        )
        for cp in CPS:
            sig = [s for s in rd.signals[size] if s.cp == cp and dev[s.t]]
            entry: dict[str, Any] = {"n": len(sig)}
            for h in (1, 5):
                for side, lab in ((1, "long"), (-1, "short")):
                    idx = np.array([s.t for s in sig if s.d == side], dtype=np.int64)
                    x = fwd[h][idx] if len(idx) else np.array([])
                    x = x[np.isfinite(x)]
                    if len(x) < 10:
                        continue
                    bins = b.bin[idx]
                    uni, cnt = np.unique(bins, return_counts=True)
                    pools = {int(k): fwd[h][dev & (b.bin == k) & np.isfinite(fwd[h])] for k in uni}
                    w = cnt / cnt.sum()

                    def cdf(
                        z: np.ndarray,
                        pools: dict[int, np.ndarray] = pools,
                        w: np.ndarray = w,
                        uni: np.ndarray = uni,
                    ) -> np.ndarray:
                        tot = np.zeros_like(np.asarray(z, dtype=float))
                        for wk, k in zip(w, uni, strict=True):
                            p = np.sort(pools[int(k)])
                            tot += wk * np.searchsorted(p, z, side="right") / len(p)
                        return tot

                    ks = stats.kstest(x, cdf)
                    unc_abs = sum(
                        wk * float(np.abs(pools[int(k)]).mean())
                        for wk, k in zip(w, uni, strict=True)
                    )
                    unc_mean = sum(
                        wk * float(pools[int(k)].mean()) for wk, k in zip(w, uni, strict=True)
                    )
                    tag = f"{h}d_{lab}"
                    entry[tag] = {
                        "n": len(x),
                        "ks_d": float(ks.statistic),
                        "ks_p": float(ks.pvalue),
                        "mean_atr": float(x.mean()),
                        "uncond_mean_atr": unc_mean,
                        "vol_ratio": float(np.abs(x).mean() / unc_abs),
                    }
                    pvals.append((f"{cp}/{size}/{tag}", float(ks.pvalue)))
            idx_all = np.array([s.t for s in sig], dtype=np.int64)
            if len(idx_all):
                v = post_rv[idx_all]
                v = v[np.isfinite(v)]
                base = post_rv[dev & np.isfinite(post_rv)]
                entry["post_rvol_median"] = float(np.median(v)) if len(v) else math.nan
                entry["uncond_post_rvol_median"] = float(np.median(base))
                entry["confirm_rvol_median"] = float(np.nanmedian(b.rvol[idx_all]))
            rows[f"{cp}/{size}"] = entry
    names = [n for n, _ in pvals]
    q = _bh(np.array([p for _, p in pvals]))
    write_results(
        "diag",
        {
            "by_pattern": rows,
            "bh_q": dict(zip(names, q.tolist(), strict=True)),
            "n_tests": len(names),
            "code": code_hash(),
        },
    )


def _bh(p: np.ndarray) -> np.ndarray:
    m = len(p)
    if not m:
        return p
    order = np.argsort(p)
    ranked = p[order] * m / np.arange(1, m + 1)
    ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    q = np.empty(m)
    q[order] = np.minimum(ranked, 1.0)
    return q


# --------------------------------------------------------------------------- outputs


def write_results(key: str, payload: dict[str, Any]) -> None:
    """Merge one phase's payload into ``results.json`` (NaN written as null-free strings)."""
    res = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    res[key] = payload
    res["run_id"] = RUN_ID
    RESULTS.write_text(json.dumps(_clean(res), indent=1, sort_keys=True) + "\n")


def _clean(o: Any) -> Any:
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_clean(v) for v in o]
    if isinstance(o, float | np.floating):
        f = float(o)
        return round(f, 6) if math.isfinite(f) else "nan"
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def _row(  # noqa: PLR0917  (the trials.jsonl fields, in their order)
    cid: str,
    sample: str,
    metric: str,
    value: Any,
    unit: str,
    n_obs: int,
    cost: str,
    code: str,
    note: str,
) -> dict[str, Any] | None:
    if isinstance(value, str) or value is None:
        return None
    v = float(value)
    if not math.isfinite(v):
        return None
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(v, 6),
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": cost,
        "code": code,
        "status": "ok",
        "note": note,
    }


def phase_trials() -> None:
    """trials.jsonl from results.json (development every setting; 2019-2024 stage-2 settings)."""
    res = json.loads(RESULTS.read_text())
    code = code_hash()
    rows: list[dict[str, Any] | None] = []
    note1 = (
        "PAT-2 screener C stage 1 (development 2010-06-07..2018-12-31); "
        "rulings in claude_c/REPORT.md"
    )
    for cid, s in res["stage1"]["settings"].items():
        n, nd = s["n_trades"], s["n_days"]
        gnote = note1 + "; gross is before costs (recorded under desk-v1)"
        rows += [
            _row(cid, "development", "n_trades", n, "count", n, "desk-v1", code, note1),
            _row(
                cid,
                "development",
                "gross_bp_per_trade",
                s["gross_bp_per_trade"],
                "bp",
                n,
                "desk-v1",
                code,
                gnote,
            ),
            _row(cid, "development", "gross_nw_t", s["t_gross"], "t", nd, "desk-v1", code, gnote),
            _row(
                cid,
                "development",
                "gross_to_round_trip",
                s["gross_to_rt_v1"],
                "ratio",
                n,
                "desk-v1",
                code,
                note1,
            ),
        ]
        for key, cost in (("v1", "desk-v1"), ("v2", "desk-v2")):
            rows += [
                _row(
                    cid,
                    "development",
                    "net_bp_per_trade",
                    s[f"net_{key}_bp_per_trade"],
                    "bp",
                    n,
                    cost,
                    code,
                    note1,
                ),
                _row(
                    cid,
                    "development",
                    "net_bp_per_day",
                    s[f"net_{key}_bp_per_day"],
                    "bp",
                    nd,
                    cost,
                    code,
                    note1,
                ),
                _row(
                    cid,
                    "development",
                    "nw_t",
                    s[f"t_{key}"],
                    "t",
                    nd,
                    cost,
                    code,
                    note1 + "; NW lag 10",
                ),
            ]
            if f"rw_p_{key}" in s:
                fam = (
                    note1 + "; ZN family of 144 settings, stationary bootstrap block 10, 2000 draws"
                )
                rows += [
                    _row(
                        cid,
                        "development",
                        "romano_wolf_p",
                        s[f"rw_p_{key}"],
                        "p",
                        nd,
                        cost,
                        code,
                        fam,
                    ),
                    _row(cid, "development", "bh_q", s[f"bh_q_{key}"], "q", nd, cost, code, fam),
                ]
    if "stage2" in res:
        note2 = (
            "PAT-2 screener C stage 2 (read once, stage-2 settings only); "
            "rulings in claude_c/REPORT.md"
        )
        for cid, s in res["stage2"]["settings"].items():
            n, nd = s["n_trades"], s["n_days"]
            rows += [
                _row(
                    cid, "validation", "n_trades_2019_2024", n, "count", n, "desk-v1", code, note2
                ),
                _row(
                    cid,
                    "validation",
                    "gross_bp_per_trade_2019_2024",
                    s["gross_bp_per_trade"],
                    "bp",
                    n,
                    "desk-v1",
                    code,
                    note2 + "; gross before costs",
                ),
            ]
            for key, cost in (("v1", "desk-v1"), ("v2", "desk-v2")):
                rows += [
                    _row(
                        cid,
                        "validation",
                        "net_bp_per_day_2019_2024",
                        s[f"net_{key}_bp_per_day"],
                        "bp",
                        nd,
                        cost,
                        code,
                        note2,
                    ),
                    _row(
                        cid,
                        "validation",
                        "floored_t_2019_2024",
                        s[f"floored_t_{key}"],
                        "t",
                        nd,
                        cost,
                        code,
                        note2,
                    ),
                ]
                for lab, sample in (("2019-22", "validation"), ("2023-24", "recent")):
                    p = s["parts"][lab]
                    rows.append(
                        _row(
                            cid,
                            sample,
                            "net_bp_per_day",
                            p[f"net_{key}_bp_per_day"],
                            "bp",
                            p["n_days"],
                            cost,
                            code,
                            note2 + f"; {lab}",
                        )
                    )
            if cid in res["stage2"]["verdicts"]:
                v = res["stage2"]["verdicts"][cid]
                rows.append(
                    _row(
                        cid,
                        "validation",
                        "stage2_pass",
                        float(v["pass"]),
                        "pass",
                        nd,
                        "desk-v1",
                        code,
                        note2 + "; all README stage-2 gates",
                    )
                )
    clean = [r for r in rows if r is not None]
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in clean))


def main(argv: list[str]) -> None:
    """Dispatch one phase."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    phase = argv[1] if len(argv) > 1 else ""
    cal = load_calendar(REPO_ROOT)
    match phase:
        case "counts":
            phase_counts(cal)
        case "stage1":
            phase_stage1(cal)
        case "stage2":
            phase_stage2(cal)
        case "diag":
            phase_diag(cal)
        case "trials":
            phase_trials()
        case _:
            msg = "phase must be counts, stage1, stage2, diag or trials"
            raise SystemExit(msg)


if __name__ == "__main__":
    main(sys.argv)
