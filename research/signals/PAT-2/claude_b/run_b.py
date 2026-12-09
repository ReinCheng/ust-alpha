# ruff: noqa: PLR0912, PLR0915, PLR0917
# (a study runner: long explicit phases, prints progress)
"""PAT-2 screener B (intraday bars 5/15/30/60 minutes), run ``claude-r1-20261208``.

Phases (run in this order; each writes its outputs into this folder):

- ``counts``: detection only on development (2010-06-07..2018-12-31), every pattern x bar x
  contract; ``counts.csv`` and the ZN geometry plots in ``plots/``. No return is computed.
- ``stage1``: development returns for every setting; Romano-Wolf, SPA and BH over the ZN family
  (24 patterns x 4 bars x H1/H2 = 192 settings); stage-2 settings = RW rejections + five best ZN
  settings by development daily net t (desk-v1).
- ``stage2``: reads 2019-2024 once, only for the stage-2 settings (refuses to run twice).
- ``diag``: Lo-Mamaysky-Wang KS tests and post-confirmation volatility/volume on ZN development.

Usage: ``USTALPHA_DATA_DIR=<main repo>/data PAT2B_DESK_V2_BP=<private> uv run --locked python
research/signals/PAT-2/claude_b/run_b.py counts|stage1|stage2|diag``. The desk-v2 per-order cost
is private and is read from the environment only; it is never written to any file.
"""

import hashlib
import json
import math
import os
import pickle
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from pat2b_data import (
    BAR_SIZES,
    DEV_END,
    DURATION,
    ROOTS,
    RTH_LO,
    Sessions,
    load_calendars,
    load_minutes,
    make_bars,
)
from pat2b_detect import PATTERNS, Conf, detect_all
from pat2b_sim import (
    Trades,
    daily,
    entry_reason,
    midnight_ns,
    precedence_filter,
    simulate,
)
from scipy.stats import ks_2samp, norm, wilcoxon

from ustalpha.eval import desk_cost
from ustalpha.ta.stats import family_test, nw_se, nw_t, subperiods, validation_mde

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
CACHE: Final = REPO / "runs" / "pat2b_cache"
RUN_ID: Final = "claude-r1-20261208"
HYPS: Final = ("H1", "H2")
STAGE2_END: Final = date(2024, 12, 31)
SEED: Final = 20261208
DROP_REASONS: Final = (
    "precedence",
    "volume",
    "session",
    "window",
    "quiet",
    "no_stop",
    "stop_side",
    "risk_cap",
)


def data_dir() -> Path:
    """Local data tree (``USTALPHA_DATA_DIR``)."""
    d = os.environ.get("USTALPHA_DATA_DIR")
    if not d:
        msg = "set USTALPHA_DATA_DIR to the data tree"
        raise RuntimeError(msg)
    return Path(d)


def code_hash() -> str:
    """sha256 of this runner and its modules."""
    h = hashlib.sha256()
    for p in sorted(HERE.glob("*.py")):
        if p.name.startswith("test_"):
            continue
        h.update(p.read_bytes())
    return h.hexdigest()


def costs() -> tuple[dict[str, float], dict[str, float]]:
    """Per-order desk-v1 cost at USD 3k DV01 by root, and the private desk-v2 flat cost."""
    table = desk_cost.load(data_dir() / "private" / "execution_cost_desk.toml")
    v1 = {r: table[r].order_cost_bp(desk_cost.DECISION_K) for r in ROOTS}
    raw = os.environ.get("PAT2B_DESK_V2_BP")
    if not raw:
        msg = "set PAT2B_DESK_V2_BP (private desk-v2 per-order cost, bp of yield)"
        raise RuntimeError(msg)
    v2 = dict.fromkeys(ROOTS, float(raw))
    return v1, v2


def setting_id(pat: str, hyp: str, root: str, size: int) -> str:
    """Candidate id ``PAT-2/H1-CP01/zn-15m``."""
    return f"PAT-2/{hyp}-{pat}/{root.lower()}-{size}m"


# ---------------------------------------------------------------------------------------------
# Detection jobs
# ---------------------------------------------------------------------------------------------


def _cache_path(root: str, size: int, end: date) -> Path:
    return CACHE / f"{root}_{size}_{end.isoformat()}.pkl"


def detect_job(args: tuple[str, int, date]) -> dict[str, Any]:
    """Detect every pattern on one contract and bar size; cache confirmations; return counts."""
    root, size, end = args
    cal = load_calendars(REPO)
    minutes, sessions = load_minutes(data_dir(), root, cal, end=end)
    bars = make_bars(minutes, sessions, size)
    res = detect_all(bars, sessions, minutes, root)
    CACHE.mkdir(parents=True, exist_ok=True)
    with _cache_path(root, size, end).open("wb") as fh:
        pickle.dump({"confs": res.confs, "detected": res.detected}, fh)
    dev = [c for c in res.confs if sessions.dates[int(bars.sess[c.t])] <= DEV_END]
    conf_n = Counter(c.pattern for c in dev)
    vol_n = Counter(c.pattern for c in dev if c.vol_ok)
    kept = precedence_filter(dev)
    kept_ids = {id(c) for c in kept}
    reasons = Counter(
        (c.pattern, entry_reason(c, bars, sessions) if id(c) in kept_ids else "precedence")
        for c in dev
    )
    rows = [
        {
            "root": root,
            "bar_min": size,
            "pattern": p,
            "detected": res.detected[p],
            "confirmed": conf_n.get(p, 0),
            "confirmed_volume_ok": vol_n.get(p, 0),
            "entry_eligible": reasons.get((p, "ok"), 0),
            **{f"drop_{r}": reasons.get((p, r), 0) for r in DROP_REASONS},
            "bars": len(bars.cl),
            "sessions": len(sessions.dates),
        }
        for p in PATTERNS
    ]
    return {"rows": rows}


def run_counts() -> None:
    """Phase 1: counts and geometry plots (no returns)."""
    jobs = [(r, s, DEV_END) for r in ROOTS for s in BAR_SIZES]
    with ProcessPoolExecutor(max_workers=10) as ex:
        out = list(ex.map(detect_job, jobs))
    rows = [r for o in out for r in o["rows"]]
    df = pd.DataFrame(rows)
    df.to_csv(HERE / "counts.csv", index=False)
    make_plots()
    print(
        df.pivot_table(index="pattern", columns=["root", "bar_min"], values="confirmed").to_string()
    )


def make_plots() -> None:
    """Ten sampled ZN confirmations per pattern (bars up to the confirmation bar only)."""
    import matplotlib as mpl  # noqa: PLC0415 (plots only)

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    cal = load_calendars(REPO)
    minutes, sessions = load_minutes(data_dir(), "ZN", cal, end=DEV_END)
    bars = {s: make_bars(minutes, sessions, s) for s in BAR_SIZES}
    confs: dict[str, list[tuple[int, Conf]]] = {p: [] for p in PATTERNS}
    for s in BAR_SIZES:
        with _cache_path("ZN", s, DEV_END).open("rb") as fh:
            for c in pickle.load(fh)["confs"]:
                confs[c.pattern].append((s, c))
    rng = np.random.default_rng(SEED)
    pdir = HERE / "plots"
    pdir.mkdir(exist_ok=True)
    for p in PATTERNS:
        lst = confs[p]
        if not lst:
            continue
        pick = rng.choice(len(lst), size=min(10, len(lst)), replace=False)
        fig, axes = plt.subplots(2, 5, figsize=(12, 4.4))
        for ax in axes.flat:
            ax.set_axis_off()
        for ax, i in zip(axes.flat, sorted(pick), strict=False):
            s, c = lst[int(i)]
            b = bars[s]
            seg_first = int(np.flatnonzero(b.seg == b.seg[c.t])[0])
            a = max(c.first - 5, c.t - 150, seg_first)
            x = np.arange(a, c.t + 1)
            ax.set_axis_on()
            ax.vlines(x - c.t, b.lo[x], b.hi[x], color="0.55", lw=0.6)
            ax.plot(x - c.t, b.cl[x], ".", ms=1.5, color="0.2")
            for t0, p0, sl, fr, to in c.lines:
                xx = np.arange(max(fr, a), to + 1)
                ax.plot(xx - c.t, p0 + sl * (xx - t0), lw=0.8, color="tab:blue")
            if c.piv:
                pt = [q[0] for q in c.piv if q[0] >= a]
                pv = [q[1] for q in c.piv if q[0] >= a]
                ax.plot(np.array(pt) - c.t, pv, "o", ms=3, color="tab:red", mfc="none")
            ax.axhline(c.stop, color="tab:orange", lw=0.6, ls="--")
            ax.plot(0, c.level, ">" if c.d > 0 else "<", color="tab:green", ms=5)
            day = sessions.dates[int(b.sess[c.t])]
            ax.set_title(f"{s}m {day} {'long' if c.d > 0 else 'short'}", fontsize=7)
            ax.tick_params(labelsize=5)
        fig.suptitle(
            f"{p} ZN: bars before confirmation (x = bars to confirmation, y = price)", fontsize=9
        )
        fig.tight_layout()
        fig.savefig(pdir / f"{p}_zn.png", dpi=55)
        plt.close(fig)


# ---------------------------------------------------------------------------------------------
# Returns
# ---------------------------------------------------------------------------------------------


def sim_job(args: tuple[str, int, date, tuple[str, ...] | None, bool]) -> dict[str, Any]:
    """Simulate H1 and H2 for every (or the listed) pattern on one contract and bar size."""
    root, size, end, only, cap = args
    cal = load_calendars(REPO)
    minutes, sessions = load_minutes(data_dir(), root, cal, end=end)
    bars = make_bars(minutes, sessions, size)
    with _cache_path(root, size, end).open("rb") as fh:
        confs: list[Conf] = pickle.load(fh)["confs"]
    kept = precedence_filter(confs)
    mid = midnight_ns(sessions)
    out: dict[str, Any] = {"dates": sessions.dates, "trades": {}}
    for p in PATTERNS:
        if only is not None and p not in only:
            continue
        cp = [c for c in kept if c.pattern == p]
        for h in HYPS:
            out["trades"][(p, h)] = simulate(cp, bars, minutes, sessions, root, h, mid, cap=cap)
    return out


def _stats(
    tr: Trades,
    dates: tuple[date, ...],
    sel: np.ndarray,
    c1: float,
    c2: float,
) -> dict[str, Any]:
    n_s = int(sel.sum())
    keep = sel[tr.sess]
    g = tr.gross_bp[keep]
    d1 = daily(tr, len(dates), c1)[sel]
    d2 = daily(tr, len(dates), c2)[sel]
    dg = daily(tr, len(dates), 0.0)[sel]
    days = [d for d, s in zip(dates, sel, strict=True) if s]
    kinds = Counter(k for k, s in zip(tr.exit_kind, keep, strict=True) if s)
    n = len(g)
    out: dict[str, Any] = {
        "trades": n,
        "sessions": n_s,
        "trades_per_day": n / n_s if n_s else 0.0,
        "gross_bp_per_trade": float(g.mean()) if n else math.nan,
        "net_bp_per_trade": float(g.mean() - 2 * c1) if n else math.nan,
        "net_v2_bp_per_trade": float(g.mean() - 2 * c2) if n else math.nan,
        "gross_over_round_trip": float(g.mean() / (2 * c1)) if n else math.nan,
        "hit_rate": float((g - 2 * c1 > 0).mean()) if n else math.nan,
        "hold_min": float(tr.hold_min[keep].mean()) if n else math.nan,
        "daily_net_mean_bp": float(d1.mean()),
        "daily_net_t": nw_t(d1),
        "daily_gross_t": nw_t(dg),
        "daily_net_v2_mean_bp": float(d2.mean()),
        "daily_net_v2_t": nw_t(d2),
        "floored_t": floored_t(d1),
        "floored_t_v2": floored_t(d2),
        "usd_per_day": float(d1.mean()) * 1000 * desk_cost.DECISION_K,
        "exit_share": {k: v / n for k, v in kinds.items()} if n else {},
    }
    if n_s and min(days).year <= 2012:
        out["subperiods"] = subperiods(days, d1)
        out["validation_mde_bp"] = validation_mde(days, d1)
    return out


def floored_t(x: np.ndarray) -> float:
    """Mean over the floored SE: max(iid, NW lag 5, 10, 21)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 30 or not np.any(v != 0):
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 5), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def _clean(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    if isinstance(x, float | np.floating):
        f = float(x)
        return None if math.isnan(f) or math.isinf(f) else round(f, 6)
    if isinstance(x, np.integer):
        return int(x)
    return x


def _trial_rows(
    cid: str, sample: str, st: dict[str, Any], cost_id: str, code: str, note: str = ""
) -> list[dict[str, Any]]:
    v2 = cost_id == "desk-v2"
    metrics = (
        [
            ("net_bp_per_trade", "net_v2_bp_per_trade", "bp"),
            ("daily_net_mean_bp", "daily_net_v2_mean_bp", "bp"),
            ("daily_net_t", "daily_net_v2_t", "t"),
            ("floored_t", "floored_t_v2", "t"),
        ]
        if v2
        else [
            ("n", "trades", "count"),
            ("trades_per_day", "trades_per_day", "count"),
            ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
            ("net_bp_per_trade", "net_bp_per_trade", "bp"),
            ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
            ("hit_rate", "hit_rate", "share"),
            ("hold_min", "hold_min", "minutes"),
            ("daily_net_mean_bp", "daily_net_mean_bp", "bp"),
            ("daily_net_t", "daily_net_t", "t"),
            ("daily_gross_t", "daily_gross_t", "t"),
            ("floored_t", "floored_t", "t"),
        ]
    )
    rows = []
    for name, key, unit in metrics:
        val = st.get(key)
        if val is None or (isinstance(val, float) and not math.isfinite(val)):
            continue
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": name,
                "value": round(float(val), 6),
                "unit": unit,
                "n_obs": int(st["trades"]),
                "cost_id": cost_id,
                "code": code,
                "status": "ok",
                "note": note,
            }
        )
    return rows


def run_stage1() -> None:
    """Phase 2: development returns, ZN family test, stage-2 selection."""
    if not (HERE / "counts.csv").is_file():
        msg = "run the counts phase (and write them to REPORT.md) first"
        raise RuntimeError(msg)
    c1, c2 = costs()
    code = code_hash()
    jobs = [(r, s, DEV_END, None, True) for r in ROOTS for s in BAR_SIZES]
    with ProcessPoolExecutor(max_workers=10) as ex:
        outs = list(ex.map(sim_job, jobs))
        outs_nocap = list(ex.map(sim_job, [(*j[:4], False) for j in jobs]))
    settings: dict[str, Any] = {}
    daily_by_root: dict[str, dict[str, np.ndarray]] = {r: {} for r in ROOTS}
    trials: list[dict[str, Any]] = []
    sens: dict[str, Any] = {}
    for (root, size, *_), o in zip(jobs, outs_nocap, strict=True):
        dates = o["dates"]
        sel = np.array([d <= DEV_END for d in dates])
        for (p, h), tr in o["trades"].items():
            cid = setting_id(p, h, root, size).replace(f"-{p}/", f"-{p}-capoff/")
            st = _stats(tr, dates, sel, c1[root], c2[root])
            if root == "ZN":
                sens[cid] = st
    for (root, size, *_), o in zip(jobs, outs, strict=True):
        dates = o["dates"]
        sel = np.array([d <= DEV_END for d in dates])
        for (p, h), tr in o["trades"].items():
            cid = setting_id(p, h, root, size)
            st = _stats(tr, dates, sel, c1[root], c2[root])
            settings[cid] = st
            daily_by_root[root][cid] = daily(tr, len(dates), c1[root])[sel]
            trials += _trial_rows(cid, "development", st, "desk-v1", code)
            trials += _trial_rows(cid, "development", st, "desk-v2", code)
    fam: dict[str, Any] = {}
    for root in ROOTS:
        ids = sorted(daily_by_root[root])
        x = np.column_stack([daily_by_root[root][i] for i in ids])
        ft = family_test(x, draws=2000, mean_block=5.0, seed=20261207)
        for j, i in enumerate(ids):
            settings[i]["rw_p"] = float(ft.rw_p[j])
            settings[i]["q_bh"] = float(ft.q_bh[j])
        fam[root] = {
            "settings": len(ids),
            "tested": ft.n_tested,
            "rw_rejections": [ids[j] for j in np.flatnonzero(ft.rw_reject)],
            "bh_q10": [ids[j] for j in np.flatnonzero(ft.q_bh <= 0.10)],
            "spa_p": ft.spa_p,
            "spa_best": ids[ft.spa_best] if ft.spa_best >= 0 else None,
            "t_ge_2": int(np.sum(ft.t >= 2)),
            "t_le_m2": int(np.sum(ft.t <= -2)),
        }
    zn = [i for i in settings if "/zn-" in i]
    ranked = sorted(
        (i for i in zn if math.isfinite(settings[i]["daily_net_t"])),
        key=lambda i: -settings[i]["daily_net_t"],
    )
    stage2 = sorted(set(fam["ZN"]["rw_rejections"]) | set(ranked[:5]))
    for i, sti in settings.items():
        if "/zn-" in i:
            rt = sti.get("rw_p")
            if rt is None or not math.isfinite(rt):
                continue
            trials.append(
                {
                    "candidate_id": i,
                    "run_id": RUN_ID,
                    "sample": "development",
                    "metric": "rw_p",
                    "value": round(float(rt), 6),
                    "unit": "p",
                    "n_obs": int(sti["trades"]),
                    "cost_id": "desk-v1",
                    "code": code,
                    "status": "ok",
                    "note": "Romano-Wolf over the 192-setting ZN intraday family",
                }
            )
    results = {
        "run_id": RUN_ID,
        "code_sha256": code,
        "stage1": {
            "family": fam,
            "zn_top10_by_net_t": ranked[:10],
            "stage2_settings": stage2,
            "settings": settings,
        },
        "sensitivity_risk_cap_off_development": sens,
    }
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (HERE / "trials.jsonl").open("w") as fh:
        for r in trials:
            fh.write(json.dumps(r) + "\n")
    for root in ROOTS:
        print(root, json.dumps(_clean({k: v for k, v in fam[root].items() if k != "bh_q10"})))
    for i in ranked[:10]:
        s = settings[i]
        print(
            i,
            s["trades"],
            round(s["gross_bp_per_trade"], 4),
            round(s["daily_net_t"], 2),
            round(s["rw_p"], 3),
        )
    print("stage2:", stage2)


# ---------------------------------------------------------------------------------------------
# Stage 2
# ---------------------------------------------------------------------------------------------


def holm_pass(ts: list[float], t_min: float = 2.0) -> list[bool]:
    """Holm step-down on one-sided normal p of the floored t, threshold p(t_min)."""
    alpha = float(norm.sf(t_min))
    p = np.array([norm.sf(t) if math.isfinite(t) else 1.0 for t in ts])
    order = np.argsort(p, kind="stable")
    m = len(p)
    adj = np.maximum.accumulate(np.minimum(1.0, p[order] * (m - np.arange(m))))
    out = np.zeros(m, dtype=bool)
    out[order] = adj <= alpha
    return out.tolist()


def _row(
    cid: str,
    sample: str,
    metric: str,
    val: Any,
    unit: str,
    n: int,
    cost_id: str,
    code: str,
    note: str = "",
) -> list[dict[str, Any]]:
    if val is None or not math.isfinite(float(val)):
        return []
    return [
        {
            "candidate_id": cid,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": round(float(val), 6),
            "unit": unit,
            "n_obs": int(n),
            "cost_id": cost_id,
            "code": code,
            "status": "ok",
            "note": note,
        }
    ]


def run_trials() -> None:
    """Write the compact trial ledger (under 2 MB) from results.json; every setting is logged."""
    res = json.loads((HERE / "results.json").read_text())
    code = code_hash()
    rows: list[dict[str, Any]] = []
    full_zn = [
        ("trades", "n", "count"),
        ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
        ("net_bp_per_trade", "net_bp_per_trade", "bp"),
        ("daily_net_mean_bp", "daily_net_mean_bp", "bp"),
        ("daily_net_t", "daily_net_t", "t"),
        ("daily_gross_t", "daily_gross_t", "t"),
        ("rw_p", "rw_p", "p"),
    ]
    short = [
        ("trades", "n", "count"),
        ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
        ("net_bp_per_trade", "net_bp_per_trade", "bp"),
        ("daily_net_t", "daily_net_t", "t"),
    ]
    for cid, st in res["stage1"]["settings"].items():
        n = st["trades"]
        if n == 0:
            rows += _row(cid, "development", "n", 0, "count", 0, "desk-v1", code, "no trade")
            continue
        for key, name, unit in full_zn if "/zn-" in cid else short:
            rows += _row(cid, "development", name, st.get(key), unit, n, "desk-v1", code)
        rows += _row(
            cid,
            "development",
            "net_bp_per_trade",
            st["net_v2_bp_per_trade"],
            "bp",
            n,
            "desk-v2",
            code,
        )
        rows += _row(
            cid, "development", "daily_net_t", st["daily_net_v2_t"], "t", n, "desk-v2", code
        )
    sens_note = "sensitivity: risk cap off (catalogue alternative); never decides"
    for cid, st in res["sensitivity_risk_cap_off_development"].items():
        if "/zn-" not in cid or st["trades"] == 0:
            continue
        for key, name, unit in short:
            rows += _row(
                cid,
                "development",
                name,
                st.get(key),
                unit,
                st["trades"],
                "desk-v1",
                code,
                sens_note,
            )
    for cid, s2 in res.get("stage2", {}).items():
        for root, wins in s2["by_root"].items():
            rid = cid.replace("/zn-", f"/{root.lower()}-")
            for w, sample, pre in (
                ("validation", "validation", ""),
                ("recent", "recent", ""),
                ("pooled_2019_2024", "validation", "pooled_2019_2024_"),
            ):
                st = wins[w]
                n = st["trades"]
                note = f"stage 2 ({w})"
                for key, name, unit in (
                    *short,
                    ("daily_net_mean_bp", "daily_net_mean_bp", "bp"),
                    ("floored_t", "floored_t", "t"),
                ):
                    rows += _row(
                        rid, sample, pre + name, st.get(key), unit, n, "desk-v1", code, note
                    )
                rows += _row(
                    rid,
                    sample,
                    pre + "net_bp_per_trade",
                    st.get("net_v2_bp_per_trade"),
                    "bp",
                    n,
                    "desk-v2",
                    code,
                    note,
                )
                rows += _row(
                    rid,
                    sample,
                    pre + "floored_t",
                    st.get("floored_t_v2"),
                    "t",
                    n,
                    "desk-v2",
                    code,
                    note,
                )
    with (HERE / "trials.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    print(len(rows), "rows")


def run_stage2(*, dry: bool = False) -> None:
    """Phase 3: 2019-2024 for the stage-2 settings only, read once.

    ``dry`` runs the same code on development data only (end 2018-12-31) and writes nothing, to
    check the code path before the one read.
    """
    res = json.loads((HERE / "results.json").read_text())
    if "stage2" in res and not dry:
        msg = "stage 2 already read; it is read once"
        raise RuntimeError(msg)
    chosen: list[str] = res["stage1"]["stage2_settings"]
    marker = CACHE / "stage2_started.json"
    end = DEV_END if dry else STAGE2_END
    if not dry:
        if marker.exists():
            msg = "stage 2 was started before; refusing a second read"
            raise RuntimeError(msg)
        CACHE.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"settings": chosen}))
    c1, c2 = costs()
    code = code_hash()
    need: dict[tuple[str, int], set[str]] = {}
    for cid in chosen:
        _, hp, rb = cid.split("/")
        pat = hp.split("-")[1]
        size = int(rb.split("-")[1][:-1])
        for root in ROOTS:
            need.setdefault((root, size), set()).add(pat)
    det_jobs = [(r, s, end) for (r, s) in need]
    with ProcessPoolExecutor(max_workers=10) as ex:
        list(ex.map(detect_job, det_jobs))
        sims = list(
            ex.map(sim_job, [(r, s, end, tuple(sorted(need[(r, s)])), True) for (r, s) in need])
        )
    by_rs = dict(zip(need, sims, strict=True))
    windows = {
        "development": (date(2010, 6, 7), DEV_END),
        "validation": (date(2019, 1, 1), date(2022, 12, 31)),
        "recent": (date(2023, 1, 1), STAGE2_END),
        "pooled_2019_2024": (date(2019, 1, 1), STAGE2_END),
    }
    out: dict[str, Any] = {}
    trials: list[dict[str, Any]] = []
    for cid in chosen:
        _, hp, rb = cid.split("/")
        hyp, pat = hp.split("-")
        size = int(rb.split("-")[1][:-1])
        per_root: dict[str, Any] = {}
        for root in ROOTS:
            o = by_rs[(root, size)]
            dates = o["dates"]
            tr = o["trades"][(pat, hyp)]
            per_root[root] = {}
            for w, (a, b) in windows.items():
                sel = np.array([a <= d <= b for d in dates])
                st = _stats(tr, dates, sel, c1[root], c2[root])
                per_root[root][w] = st
                rid = setting_id(pat, hyp, root, size)
                if w in {"validation", "recent"}:
                    trials += _trial_rows(rid, w, st, "desk-v1", code, "stage 2")
                    trials += _trial_rows(rid, w, st, "desk-v2", code, "stage 2")
                elif w == "pooled_2019_2024":
                    trials += _trial_rows(
                        rid, "validation", st, "desk-v1", code, "stage 2 pooled 2019-2024"
                    )
        zn = per_root["ZN"]
        out[cid] = {
            "by_root": per_root,
            "dev_check_trades": zn["development"]["trades"],
            "stage1_dev_trades": res["stage1"]["settings"][cid]["trades"],
        }
    holm = holm_pass([out[c]["by_root"]["ZN"]["pooled_2019_2024"]["floored_t"] for c in chosen])
    for cid, hp_ok in zip(chosen, holm, strict=True):
        zn = out[cid]["by_root"]["ZN"]
        pooled = zn["pooled_2019_2024"]
        rep = [
            r
            for r in ROOTS
            if r != "ZN" and out[cid]["by_root"][r]["pooled_2019_2024"]["daily_net_mean_bp"] > 0
        ]
        gates = {
            "pooled_mean_gt0": pooled["daily_net_mean_bp"] > 0,
            "floored_t_ge2_holm": bool(hp_ok) and pooled["floored_t"] >= 2.0,
            "validation_gt0": zn["validation"]["daily_net_mean_bp"] > 0,
            "recent_gt0": zn["recent"]["daily_net_mean_bp"] > 0,
            "gross_ge_3x": (pooled["gross_over_round_trip"] or 0) >= 3.0
            if pooled["trades"]
            else False,
            "replication_same_sign": bool(rep),
        }
        out[cid]["gates"] = gates
        out[cid]["replicating_roots"] = rep
        out[cid]["verdict"] = "pass" if all(gates.values()) else "fail"
    if not dry:
        res["stage2"] = out
        (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1) + "\n")
        with (HERE / "trials.jsonl").open("a") as fh:
            for r in trials:
                fh.write(json.dumps(r) + "\n")
    for cid in chosen:
        z = out[cid]["by_root"]["ZN"]
        print(
            cid,
            out[cid]["verdict"],
            out[cid]["gates"],
            {
                w: (z[w]["trades"], _r(z[w]["daily_net_mean_bp"]), _r(z[w]["floored_t"]))
                for w in windows
            },
        )


def _r(x: float) -> float:
    return round(x, 4) if isinstance(x, float) and math.isfinite(x) else x


# ---------------------------------------------------------------------------------------------
# Diagnostics (ZN development)
# ---------------------------------------------------------------------------------------------


def _minute_grid(minutes: Any, sessions: Sessions, width: int = 500) -> tuple[np.ndarray, ...]:
    mid = midnight_ns(sessions)
    ns = len(sessions.dates)
    j = np.arange(width)
    target = mid[:, None] + (RTH_LO + j[None, :] + 1) * 60_000_000_000
    idx = np.searchsorted(minutes.ts, target.ravel(), side="left") - 1
    ok = (idx >= 0) & (minutes.sess[np.maximum(idx, 0)] == np.repeat(np.arange(ns), width))
    price = np.where(ok, minutes.cl[np.maximum(idx, 0)], np.nan).reshape(ns, width)
    # volume of the minute starting at RTH_LO + j (0 if no trade)
    vol = np.zeros((ns, width))
    sel = (minutes.mod >= RTH_LO) & (minutes.mod < RTH_LO + width)
    np.add.at(vol, (minutes.sess[sel], minutes.mod[sel] - RTH_LO), minutes.vol[sel])
    lr = np.diff(np.log(price), axis=1, prepend=np.nan)
    return price, vol, np.nan_to_num(lr**2)


def _diag_event(c: Conf, bars: Any, sessions: Sessions) -> bool:
    """Diagnostic events: regular, non-roll sessions, decision inside 08:20-14:30 (R22)."""
    s = int(bars.sess[c.t])
    mod = int(bars.close_mod[c.t])
    return bool(sessions.regular[s] and not sessions.roll_skip[s] and RTH_LO <= mod <= 870)


def run_diag() -> None:
    """Phase 4: LMW KS tests, post-confirmation volatility and volume (ZN development)."""
    cal = load_calendars(REPO)
    minutes, sessions = load_minutes(data_dir(), "ZN", cal, end=DEV_END)
    price, vol, r2 = _minute_grid(minutes, sessions)
    ns = price.shape[0]
    seg = sessions.seg
    dur = DURATION["ZN"]
    rng = np.random.default_rng(SEED)
    cr2 = np.cumsum(r2, axis=1)
    cvol = np.cumsum(vol, axis=1)
    out: dict[str, Any] = {}
    for size in BAR_SIZES:
        bars = make_bars(minutes, sessions, size)
        with _cache_path("ZN", size, DEV_END).open("rb") as fh:
            confs: list[Conf] = pickle.load(fh)["confs"]
        kept = [c for c in confs if _diag_event(c, bars, sessions)]
        for p in PATTERNS:
            ev = [
                (int(bars.sess[c.t]), int(bars.close_mod[c.t]) - RTH_LO, c.d)
                for c in kept
                if c.pattern == p
            ]
            rec: dict[str, Any] = {"events": len(ev)}
            if len(ev) >= 10:
                for h_name, h in (("15m", 15), ("1h", 60), ("1d", 0)):
                    cond, unc = [], []
                    for s, j0, d in ev:
                        s1 = s + 1 if h == 0 else s
                        j1 = j0 if h == 0 else j0 + h
                        if h == 0 and (s1 >= ns or seg[s1] != seg[s]):
                            continue
                        r = d * (price[s1, j1] / price[s, j0] - 1) * 1e4 / dur
                        if math.isfinite(r):
                            cond.append(r)
                        draw = rng.integers(0, ns - 1, 50)
                        s1d = draw + 1 if h == 0 else draw
                        okd = seg[s1d] == seg[draw]
                        ru = d * (price[s1d, j1] / price[draw, j0] - 1) * 1e4 / dur
                        unc.extend(ru[okd & np.isfinite(ru)].tolist())
                    if len(cond) >= 10:
                        ks = ks_2samp(cond, unc)
                        rec[h_name] = {
                            "n": len(cond),
                            "mean_bp": float(np.mean(cond)),
                            "uncond_mean_bp": float(np.mean(unc)),
                            "sd_ratio": float(np.std(cond) / np.std(unc)),
                            "ks_d": float(ks.statistic),
                            "ks_p": float(ks.pvalue),
                        }
                vr, wr = [], []
                for s, j0, _ in ev:
                    if s < 20:
                        continue
                    post_v = np.sqrt(cr2[s, j0 + 60] - cr2[s, j0])
                    base_v = np.median(np.sqrt(cr2[s - 20 : s, j0 + 60] - cr2[s - 20 : s, j0]))
                    post_w = cvol[s, j0 + 60] - cvol[s, j0]
                    base_w = np.median(cvol[s - 20 : s, j0 + 60] - cvol[s - 20 : s, j0])
                    if base_v > 0 and post_v > 0:
                        vr.append(post_v / base_v)
                    if base_w > 0 and post_w > 0:
                        wr.append(post_w / base_w)
                for name, arr in (("vol_ratio_1h", vr), ("volume_ratio_1h", wr)):
                    if len(arr) >= 10:
                        la = np.log(arr)
                        rec[name] = {
                            "n": len(arr),
                            "median": float(np.median(arr)),
                            "share_gt1": float(np.mean(np.array(arr) > 1)),
                            "wilcoxon_p": float(wilcoxon(la).pvalue),
                        }
            out[f"{p}/{size}m"] = rec
    res = json.loads((HERE / "results.json").read_text())
    res["diagnostics_zn_development"] = out
    (HERE / "results.json").write_text(json.dumps(_clean(res), indent=1) + "\n")
    print(json.dumps(_clean(out))[:3000])


def main(argv: list[str]) -> None:
    """Dispatch a phase."""
    match argv:
        case ["counts"]:
            run_counts()
        case ["plots"]:
            make_plots()
        case ["stage1"]:
            run_stage1()
        case ["stage2"]:
            run_stage2()
        case ["stage2-dry"]:
            run_stage2(dry=True)
        case ["diag"]:
            run_diag()
        case ["trials"]:
            run_trials()
        case _:
            print(__doc__)
            raise SystemExit(2)


if __name__ == "__main__":
    main(sys.argv[1:])
