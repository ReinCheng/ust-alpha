"""PAT-2 part L (price levels), screener F: runner.

Steps (run in this order; each merges its section into ``results.json``):

    uv run --locked python run_f.py counts            # counts and geometry plots, no returns
    uv run --locked python run_f.py l12 development   # L1/L2 on development
    uv run --locked python run_f.py stage1            # L3 stage 1, freezes the stage-2 list
    uv run --locked python run_f.py l12 validation    # L1/L2 on 2019-2022
    uv run --locked python run_f.py l12 recent        # L1/L2 on 2023-2024
    uv run --locked python run_f.py stage2            # L3 stage 2, once, stage-2 settings only
    uv run --locked python run_f.py trials            # trials.jsonl from results.json

``USTALPHA_DATA_DIR`` points at the data tree; ``PAT2_DESK_V2_BP`` holds the desk-v2 cost per
order (bp of yield; private, never written here). desk-v1 comes from ``ustalpha.eval.desk_cost``.
No cost parameter is printed or written.
"""

import hashlib
import json
import math
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import data_f
import l3_f
import l12_f
import matplotlib as mpl
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta import stats

mpl.use("Agg")
import matplotlib.pyplot as plt

type F64 = npt.NDArray[np.float64]

HERE: Final = Path(__file__).resolve().parent
RESULTS: Final = HERE / "results.json"
TRIALS: Final = HERE / "trials.jsonl"
PLOTS: Final = HERE / "plots"
RUN_ID: Final = "claude-r1-20261208"
ROOTS: Final = ("ZN", "ZF", "ZB")
DECIDE: Final = "ZN"
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
LOOKBACK_START: Final = date(2018, 10, 1)
RULES: Final = ("CP21", "CP22")
HYPS: Final = ("H1", "H2")
BOOT_DRAWS: Final = 1000
BOOT_SEED: Final = 20261208
TOP_N: Final = 5


def code_hash() -> str:
    """SHA-256 of this screen's source files (sorted by name)."""
    h = hashlib.sha256()
    for name in ("data_f.py", "l12_f.py", "l3_f.py", "run_f.py"):
        h.update((HERE / name).read_bytes())
    return h.hexdigest()


def load_results() -> dict[str, Any]:
    """Current ``results.json`` (empty dict if absent)."""
    return json.loads(RESULTS.read_text()) if RESULTS.is_file() else {}


def save_results(res: dict[str, Any]) -> None:
    """Write ``results.json`` with the code hash."""
    res["code_sha256"] = code_hash()
    res["run_id"] = RUN_ID
    RESULTS.write_text(json.dumps(res, indent=1, sort_keys=True, allow_nan=False) + "\n")


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN and inf become None-free strings are avoided by rounding to floats."""
    match x:
        case dict():
            return {str(k): clean(v) for k, v in x.items()}
        case list() | tuple():
            return [clean(v) for v in x]
        case float() | np.floating():
            v = float(x)
            return round(v, 6) if math.isfinite(v) else "nan"
        case np.integer():
            return int(x)
        case np.bool_():
            return bool(x)
        case _:
            return x


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One root's minutes, session table and calendars for one load window."""

    m: data_f.Minutes
    table: pd.DataFrame
    fomc: dict[date, int]
    auctions: frozenset[date]


def market(root: str, start: date, end: date) -> Market:
    """Load ``root`` minutes for ``start..end`` with sessions and calendars."""
    m = data_f.load_minutes(DATA_DIR, root, start, end)
    fomc, auc = data_f.calendars(CONFIG_DIR)
    return Market(m=m, table=data_f.session_table(m), fomc=fomc, auctions=auc)


def sessions_in(mk: Market, sample: str) -> list[int]:
    """Session indices of ``mk`` inside a sample window."""
    a, b = WINDOWS[sample]
    return [i for i, d in enumerate(mk.m.dates) if a <= d <= b]


def costs(root: str) -> tuple[float, float]:
    """(desk-v1, desk-v2) round trip in bp of yield at USD 3k DV01 per order (never printed)."""
    v1 = desk_cost.load(DATA_DIR / "private" / "execution_cost_desk.toml")[root].round_trip_bp(
        desk_cost.DECISION_K
    )
    raw = os.environ.get("PAT2_DESK_V2_BP")
    if raw is None:
        msg = "set PAT2_DESK_V2_BP (desk-v2 cost per order, bp of yield)"
        raise RuntimeError(msg)
    return v1, 2.0 * float(raw)


# ---------------------------------------------------------------------------------------------
# Step 0: counts and geometry plots (no returns)
# ---------------------------------------------------------------------------------------------


def signals(
    mk: Market, size: str
) -> tuple[l3_f.Bars, dict[str, list[l3_f.Signal]], dict[str, l3_f.Counts]]:
    """Bars, H1 signals and counts of CP21 and CP22 on one bar size."""
    b = l3_f.build_bars(mk.m, size)
    pv = l3_f.zigzag(b)
    grid = data_f.L3_GRID_TICKS[mk.m.root]
    s21, c21 = l3_f.cp21(b, mk.table, grid)
    s22, c22 = l3_f.cp22(b, mk.table, grid, pv)
    return b, {"CP21": s21, "CP22": s22}, {"CP21": c21, "CP22": c22}


def env(mk: Market, *, quiet: bool, first: int = 0) -> l3_f.Env:
    """Simulation environment for a variant."""
    return l3_f.Env(
        m=mk.m,
        table=mk.table,
        fomc=mk.fomc,
        auctions=mk.auctions,
        quiet=quiet,
        first_entry_sess=first,
    )


def count_l3(mk: Market, sess: Sequence[int]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Per bar size and rule: detected, confirmed, signals, eligible (quiet and all) in ``sess``."""
    keep = set(sess)
    out: dict[str, Any] = {}
    samples: dict[str, Any] = {}
    for size in l3_f.SIZES:
        b, sg, cn = signals(mk, size)
        for rule in RULES:
            in_s = [x for x in sg[rule] if int(b.sess[x.bar]) in keep]
            eq = [x for x in in_s if l3_f._allowed(b, x.bar, env(mk, quiet=True))]
            ea = [x for x in in_s if l3_f._allowed(b, x.bar, env(mk, quiet=False))]
            out[f"{rule}/{size}"] = {
                "detected": cn[rule].detected,
                "confirmed": cn[rule].confirmed,
                "signals": len(in_s),
                "eligible_quiet": len(eq),
                "eligible_all": len(ea),
                "by_kind": cn[rule].by_kind,
            }
            samples[f"{rule}/{size}"] = (b, eq)
    return out, samples


def count_l12(mk: Market, sess: Sequence[int]) -> dict[str, Any]:
    """Touch and crossing counts per level type (all and quiet) in ``sess``."""
    t, c = l12_f.find_events(mk.m, mk.table, sess, mk.fomc, mk.auctions)
    out: dict[str, Any] = {}
    for g, bits in {**l12_f.GROUPS, "RANDOM": l12_f.RANDOM_BIT}.items():
        rt = (t.mask & bits) != 0
        rc = (c.mask & bits) != 0
        out[g] = {
            "touches": int(rt.sum()),
            "touches_quiet": int((rt & t.quiet).sum()),
            "crossings": int(rc.sum()),
            "crossings_quiet": int((rc & c.quiet).sum()),
        }
    return out


def plot_samples(samples: dict[str, Any], rule: str, n: int = 10, seed: int = 7) -> list[str]:
    """Ten geometry plots of ``rule`` on ZN, sampled across bar sizes; bars up to confirmation."""
    PLOTS.mkdir(exist_ok=True)
    pool = [(k, b, s) for k, (b, lst) in samples.items() if k.startswith(rule) for s in lst]
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(pool), size=min(n, len(pool)), replace=False)
    names = []
    for j, p in enumerate(sorted(pick)):
        key, b, s = pool[p]
        lo = max(0, s.bar - 40)
        x = np.arange(lo, s.bar + 1) - s.bar
        fig, ax = plt.subplots(figsize=(6, 3.2), dpi=80)
        ax.vlines(x, b.lo[lo : s.bar + 1], b.h[lo : s.bar + 1], color="0.4", lw=1)
        ax.plot(x, b.c[lo : s.bar + 1], ".", color="0.1", ms=3)
        ax.axhline(s.level, color="tab:blue", lw=1, label=f"level ({s.kind})")
        ax.axhline(s.stop, color="tab:red", lw=1, ls="--", label="stop")
        if s.target is not None:
            ax.axhline(s.target, color="tab:green", lw=1, ls="--", label="target")
        ax.set_title(f"ZN {key} {'long' if s.side > 0 else 'short'} (H1), sample {j + 1}")
        ax.set_xlabel("bars before confirmation")
        ax.set_ylabel("price, ticks (relative)")
        ax.set_yticklabels([])
        ax.legend(fontsize=7, loc="best")
        fig.tight_layout()
        name = f"{rule}_{j + 1:02d}.png"
        fig.savefig(PLOTS / name)
        plt.close(fig)
        names.append(name)
    return names


def step_counts() -> None:
    """Counts per root (development) and ZN geometry plots; writes ``counts``."""
    res = load_results()
    a, b = WINDOWS["development"]
    out: dict[str, Any] = {}
    for root in ROOTS:
        mk = market(root, a, b)
        sess = sessions_in(mk, "development")
        l3c, samples = count_l3(mk, sess)
        out[root] = {"sessions": len(sess), "L3": l3c, "L12": count_l12(mk, sess)}
        if root == DECIDE:
            out["plots"] = plot_samples(samples, "CP21") + plot_samples(samples, "CP22")
        print(root, "counted", flush=True)
    res["counts"] = clean(out)
    save_results(res)


# ---------------------------------------------------------------------------------------------
# L1 / L2
# ---------------------------------------------------------------------------------------------


def step_l12(sample: str) -> None:
    """L1 bounce and L2 crossing statistics for one sample; writes ``L1``/``L2`` sections."""
    res = load_results()
    if sample != "development" and "stage2_settings" not in res:
        msg = "run stage1 (which freezes the stage-2 list) before reading 2019-2024"
        raise RuntimeError(msg)
    a, b = WINDOWS[sample]
    start = date(2010, 6, 7) if sample == "development" else date(a.year - 1, 12, 1)
    l1: dict[str, Any] = {}
    l2: dict[str, Any] = {}
    for root in ROOTS:
        mk = market(root, start, b)
        sess = sessions_in(mk, sample)
        t, c = l12_f.find_events(mk.m, mk.table, sess, mk.fomc, mk.auctions)
        idx = stats.stationary_bootstrap(len(sess), BOOT_DRAWS, 5.0, BOOT_SEED)
        l1[root], l2[root] = {}, {}
        for g, bits in l12_f.GROUPS.items():
            l1[root][g] = {
                v: dict(
                    zip(
                        [f"h{h}" for h in l12_f.H_BOUNCE],
                        l12_f.compare(t, bits, sess, mk.m.dates, idx, quiet_only=v == "quiet"),
                        strict=True,
                    )
                )
                for v in ("all", "quiet")
            }
            l2[root][g] = {
                f"{v}/{w}": dict(
                    zip(
                        [f"h{h}" for h in l12_f.H_CROSS],
                        l12_f.compare(
                            c, bits, sess, mk.m.dates, idx, quiet_only=v == "quiet", which=w
                        ),
                        strict=True,
                    )
                )
                for v in ("all", "quiet")
                for w in ("out", "out_ticks", "absmove")
            }
        print(root, sample, "L1/L2 done", flush=True)
    res.setdefault("L1", {})[sample] = clean(l1)
    res.setdefault("L2", {})[sample] = clean(l2)
    save_results(res)


# ---------------------------------------------------------------------------------------------
# L3 statistics
# ---------------------------------------------------------------------------------------------


def floored_t(x: F64) -> float:
    """Mean over max(iid SE, Newey-West lag 10 SE, lag 21 SE)."""
    v = x[np.isfinite(x)]
    if len(v) < 30:
        return math.nan
    iid = float(v.std(ddof=1)) / math.sqrt(len(v))
    se = max(iid, stats.nw_se(v, 10), stats.nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def daily(trades: Sequence[l3_f.Trade], sess: Sequence[int], cost: float) -> F64:
    """Daily net (bp) over ``sess`` booked on the exit session (clipped to the sample's last)."""
    pos = {s: i for i, s in enumerate(sess)}
    out = np.zeros(len(sess))
    last = sess[-1]
    for tr in trades:
        if tr.entry_sess not in pos:
            continue
        out[pos[min(tr.exit_sess, last)]] += tr.gross_bp - cost
    return out


def summary(
    trades: Sequence[l3_f.Trade],
    sess: Sequence[int],
    rt: tuple[float, float],
    dates: Sequence[date],
) -> dict[str, Any]:
    """Per-trade and daily statistics of one setting in one sample (desk-v1 and desk-v2)."""
    keep = set(sess)
    tr = [x for x in trades if x.entry_sess in keep]
    g = np.array([x.gross_bp for x in tr])
    d1, d2, d0 = daily(tr, sess, rt[0]), daily(tr, sess, rt[1]), daily(tr, sess, 0.0)
    out: dict[str, Any] = {"trades": len(tr), "trades_per_day": len(tr) / len(sess)}
    if not tr:
        return out
    reasons = pd.Series([x.reason for x in tr]).value_counts(normalize=True).to_dict()
    out |= {
        "gross_bp": float(g.mean()),
        "net_v1_bp": float(g.mean() - rt[0]),
        "net_v2_bp": float(g.mean() - rt[1]),
        "gross_over_rt_v1": float(g.mean() / rt[0]),
        "hit_rate_v1": float((g > rt[0]).mean()),
        "minutes_mean": float(np.mean([x.minutes for x in tr])),
        "long_share": float(np.mean([x.side > 0 for x in tr])),
        "daily_mean_v1": float(d1.mean()),
        "daily_t_v1": stats.nw_t(d1),
        "floored_t_v1": floored_t(d1),
        "daily_mean_v2": float(d2.mean()),
        "daily_t_v2": stats.nw_t(d2),
        "floored_t_v2": floored_t(d2),
        "daily_t_gross": stats.nw_t(d0),
        "exit_reasons": reasons,
    }
    if dates[sess[0]].year < 2019:
        out["subperiods_v1"] = stats.subperiods([dates[s] for s in sess], d1)
    return out


def setting_id(rule: str, hyp: str, size: str, variant: str) -> str:
    """Setting label, e.g. ``CP21/H1/15m/quiet``."""
    return f"{rule}/{hyp}/{size}/{variant}"


def run_all(mk: Market, wanted: set[str] | None, first: int = 0) -> dict[str, list[l3_f.Trade]]:
    """Trades of every setting (or of ``wanted``) on one root."""
    out: dict[str, list[l3_f.Trade]] = {}
    for size in l3_f.SIZES:
        need = [
            (r, h, v)
            for r in RULES
            for h in HYPS
            for v in ("quiet", "all")
            if wanted is None or setting_id(r, h, size, v) in wanted
        ]
        if not need:
            continue
        b, sg, _ = signals(mk, size)
        for r, h, v in need:
            e = env(mk, quiet=v == "quiet", first=first)
            out[setting_id(r, h, size, v)] = l3_f.run_setting(b, sg[r], e, fade=h == "H2")
    return out


def step_stage1() -> None:
    """L3 stage 1 on development (data read to 2018-12-31); freezes the stage-2 list."""
    res = load_results()
    a, b = WINDOWS["development"]
    table: dict[str, Any] = {}
    zn_daily: dict[str, F64] = {}
    for root in ROOTS:
        mk = market(root, a, b)
        sess = sessions_in(mk, "development")
        rt = costs(root)
        trades = run_all(mk, None)
        table[root] = {k: summary(v, sess, rt, mk.m.dates) for k, v in trades.items()}
        if root == DECIDE:
            zn_daily = {k: daily(v, sess, rt[0]) for k, v in trades.items() if k.endswith("quiet")}
        print(root, "stage 1 done", flush=True)
    keys = sorted(zn_daily)
    ft = stats.family_test(np.stack([zn_daily[k] for k in keys], axis=1))
    fam = {
        k: {
            "t": ft.t[i],
            "rw_p": ft.rw_p[i],
            "rw_reject": bool(ft.rw_reject[i]),
            "q_bh": ft.q_bh[i],
        }
        for i, k in enumerate(keys)
    }
    order = sorted(keys, key=lambda k: -np.nan_to_num(ft.t[keys.index(k)], nan=-99))
    stage2 = sorted({*(k for k in keys if fam[k]["rw_reject"]), *order[:TOP_N]})
    res["stage1"] = clean(
        {
            "settings": table,
            "family_ZN_quiet": fam,
            "spa_p": ft.spa_p,
            "spa_best": keys[ft.spa_best],
            "n_tested": ft.n_tested,
            "rw_rejections": [k for k in keys if fam[k]["rw_reject"]],
            "top5_by_t": order[:TOP_N],
        }
    )
    res["stage2_settings"] = stage2
    save_results(res)


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values."""
    pv = np.asarray(p, dtype=float)
    order = np.argsort(pv)
    m = len(pv)
    adj = np.empty(m)
    run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (m - r) * pv[i]))
        adj[i] = run
    return [float(x) for x in adj]


def step_stage2() -> None:
    """L3 stage 2: 2019-2024 read once for the frozen stage-2 settings on ZN, ZF and ZB."""
    res = load_results()
    if "stage2" in res:
        msg = "stage 2 has already been run (read once)"
        raise RuntimeError(msg)
    wanted = set(res["stage2_settings"])
    out: dict[str, Any] = {}
    for root in ROOTS:
        mk = market(root, LOOKBACK_START, WINDOWS["recent"][1])
        rt = costs(root)
        val, rec = sessions_in(mk, "validation"), sessions_in(mk, "recent")
        trades = run_all(mk, wanted, first=val[0])
        out[root] = {
            k: {
                "pooled": summary(v, val + rec, rt, mk.m.dates),
                "validation": summary(v, val, rt, mk.m.dates),
                "recent": summary(v, rec, rt, mk.m.dates),
            }
            for k, v in trades.items()
        }
        print(root, "stage 2 done", flush=True)
    res["stage2"] = clean(out | {"gates": gates(out)})
    save_results(res)


def gates(out: dict[str, Any]) -> dict[str, Any]:
    """Stage-2 pass gates per setting (desk-v1 decides; ruling 23)."""
    zn = out[DECIDE]
    keys = sorted(zn)
    ts = [zn[k]["pooled"].get("floored_t_v1", math.nan) for k in keys]
    p = [float(norm.sf(t)) if math.isfinite(t) else 1.0 for t in ts]
    padj = holm(p)
    g: dict[str, Any] = {}
    for k, t, pa in zip(keys, ts, padj, strict=True):
        s = zn[k]
        rep = [r for r in ROOTS if r != DECIDE and out[r][k]["pooled"].get("daily_mean_v1", -1) > 0]
        checks = {
            "mean_pos_t2": s["pooled"].get("daily_mean_v1", -1) > 0 and t >= 2.0,
            "holm_p_le_05": pa <= 0.05,
            "both_periods_pos": all(
                s[w].get("daily_mean_v1", -1) > 0 for w in ("validation", "recent")
            ),
            "gross_3x_rt": s["pooled"].get("gross_over_rt_v1", 0) >= 3.0,
            "replication": bool(rep),
        }
        g[k] = {
            "floored_t_v1": t,
            "holm_p": pa,
            "replicating_roots": rep,
            **checks,
            "pass": all(checks.values()),
        }
    return g


# ---------------------------------------------------------------------------------------------
# trials.jsonl
# ---------------------------------------------------------------------------------------------


def _row(  # noqa: PLR0917 (one argument per trials.jsonl field, in file order)
    cid: str,
    sample: str,
    metric: str,
    value: Any,
    unit: str,
    n: int,
    cost: str,
    code: str,
    note: str = "",
) -> dict[str, Any] | None:
    if not isinstance(value, int | float) or not math.isfinite(float(value)):
        return None
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": float(value),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": cost,
        "code": code,
        "status": "ok",
        "note": note,
    }


def _l3_rows(cid: str, sample: str, s: dict[str, Any], code: str, note: str) -> list[Any]:
    n = int(s.get("trades", 0))
    return [
        _row(cid, sample, "n_trades", n, "count", n, "desk-v1", code, note),
        _row(cid, sample, "gross_bp_per_trade", s.get("gross_bp"), "bp", n, "desk-v1", code, note),
        _row(cid, sample, "net_bp_per_trade", s.get("net_v1_bp"), "bp", n, "desk-v1", code, note),
        _row(cid, sample, "net_bp_per_trade", s.get("net_v2_bp"), "bp", n, "desk-v2", code, note),
        _row(cid, sample, "daily_net_nw_t", s.get("daily_t_v1"), "t", n, "desk-v1", code, note),
        _row(
            cid, sample, "daily_net_floored_t", s.get("floored_t_v1"), "t", n, "desk-v1", code, note
        ),
        _row(
            cid, sample, "daily_net_floored_t", s.get("floored_t_v2"), "t", n, "desk-v2", code, note
        ),
    ]


def step_trials() -> None:
    """Write ``trials.jsonl`` from ``results.json``."""
    res = load_results()
    code = res["code_sha256"]
    rows: list[Any] = []
    s1 = res["stage1"]
    for root, settings in s1["settings"].items():
        for k, s in settings.items():
            rule, hyp, size, var = k.split("/")
            cid = f"PAT-2/{hyp}/{rule}-{size}-{var}-{root}"
            note = "stage 1" + ("" if var == "quiet" else "; sensitivity, not in the family")
            rows += _l3_rows(cid, "development", s, code, note)
            if root == DECIDE and k in s1["family_ZN_quiet"]:
                f = s1["family_ZN_quiet"][k]
                rows.append(
                    _row(
                        cid,
                        "development",
                        "romano_wolf_p",
                        f["rw_p"],
                        "p",
                        s.get("trades", 0),
                        "desk-v1",
                        code,
                        "28 ZN quiet settings",
                    )
                )
    for root, settings in res.get("stage2", {}).items():
        if root == "gates":
            continue
        for k, per in settings.items():
            rule, hyp, size, var = k.split("/")
            cid = f"PAT-2/{hyp}/{rule}-{size}-{var}-{root}"
            rows += _l3_rows(cid, "validation", per["validation"], code, "stage 2, 2019-2022")
            rows += _l3_rows(cid, "recent", per["recent"], code, "stage 2, 2023-2024")
            rows += _l3_rows(
                cid,
                "validation",
                per["pooled"],
                code,
                "stage 2 pooled 2019-2024 (validation + recent)",
            )
    rows += _l12_rows(res, code)
    TRIALS.write_text("".join(json.dumps(r) + "\n" for r in rows if r is not None))


def _l12_rows(res: dict[str, Any], code: str) -> list[Any]:
    rows: list[Any] = []
    for part, metric, unit in (("L1", "bounce_excess", "share"), ("L2", "cross_move_excess", "bp")):
        for sample, roots in res.get(part, {}).items():
            for root, groups in roots.items():
                for g, variants in groups.items():
                    for v, hs in variants.items():
                        if part == "L2" and not v.endswith("/out"):
                            continue
                        vv = v.split("/")[0]
                        for h, st in hs.items():
                            cid = f"PAT-2/{part}/{g}-{root}-{h}-{vv}"
                            n = int(st.get("n", 0))
                            note = "level minus random levels; no cost applied"
                            rows.append(
                                _row(
                                    cid,
                                    sample,
                                    metric,
                                    st.get("excess"),
                                    unit,
                                    n,
                                    "desk-v1",
                                    code,
                                    note,
                                )
                            )
                            rows.append(
                                _row(
                                    cid,
                                    sample,
                                    metric + "_z",
                                    st.get("z"),
                                    "z",
                                    n,
                                    "desk-v1",
                                    code,
                                    note,
                                )
                            )
    return rows


def main(argv: Sequence[str]) -> None:
    """Dispatch a step."""
    match list(argv):
        case ["counts"]:
            step_counts()
        case ["l12", sample] if sample in WINDOWS:
            step_l12(sample)
        case ["stage1"]:
            step_stage1()
        case ["stage2"]:
            step_stage2()
        case ["trials"]:
            step_trials()
        case _:
            msg = f"unknown step {argv}; see the module docstring"
            raise SystemExit(msg)


if __name__ == "__main__":
    main(sys.argv[1:])
