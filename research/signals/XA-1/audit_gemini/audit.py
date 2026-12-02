#!/usr/bin/env python3
"""Independent verification audit of Grok's XA-1 study against pre-registration and Claude.

Run from the worktree root:
    uv run --locked python research/signals/XA-1/audit_gemini/audit.py

Performs all five checks without modifying any file outside ``research/signals/XA-1/audit_gemini/``:
1. Re-runs Grok's ``study.py`` unchanged in a temp dir and diffs against committed ``results.json``.
2. Audits Grok's code for lookahead (perturbation checks, ``open_`` pre-filter, rolls, sessions).
3. Audits conventions against ``research/signals/XA-1/README.md``.
4. Decomposes the Grok-vs-Claude H1 gap with an exact ablation waterfall and single-factor toggles.
5. Confirms zero variants positive in both windows and independently re-derives top candidates.
"""

from __future__ import annotations

import datetime as dt
import importlib
import json
import math
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.eval.desk_cost import load as load_desk_cost
from ustalpha.eval.desk_cost import nw_t
from ustalpha.studies import xa1

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
GROK_DIR = REPO / "research" / "signals" / "XA-1" / "grok"
CLAUDE_DIR = REPO / "research" / "signals" / "XA-1" / "claude"

NY = ZoneInfo("America/New_York")
DEV = (dt.date(2010, 6, 7), dt.date(2018, 12, 31))
VAL = (dt.date(2019, 1, 1), dt.date(2022, 12, 31))
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}
N_MIN, K0, K1 = 540, 95, 475
FOMC_LO, FOMC_HI = 419, 450
SIZE_K = 3.0


@dataclass(frozen=True, slots=True)
class EngineConfig:
    """Knobs spanning Claude's H1 implementation and Grok's H1 implementation."""

    exclude_fomc_in_beta: bool = True
    exclude_fomc_in_sd: bool = True
    fomc_hi_inclusive: bool = True
    filter_open_before_sim: bool = False
    sd_min_days_10: bool = True
    sd_ddof: int = 1


def _deep_diff(a: object, b: object, path: str = "") -> tuple[float, list[str]]:
    """Return ``(max_abs_numeric_diff, diffs)`` between two JSON trees."""
    if isinstance(a, dict) and isinstance(b, dict):
        diffs: list[str] = []
        max_d = 0.0
        if set(a.keys()) != set(b.keys()):
            diffs.append(f"{path}: keys differ {set(a) ^ set(b)}")
        for k in sorted(set(a.keys()) & set(b.keys())):
            md, ds = _deep_diff(a[k], b[k], f"{path}.{k}")
            max_d = max(max_d, md)
            diffs.extend(ds)
        return max_d, diffs
    if isinstance(a, list) and isinstance(b, list):
        diffs = [f"{path}: len {len(a)} != {len(b)}"] if len(a) != len(b) else []
        max_d = 0.0
        for idx, (x, y) in enumerate(zip(a, b, strict=False)):
            md, ds = _deep_diff(x, y, f"{path}[{idx}]")
            max_d = max(max_d, md)
            diffs.extend(ds)
        return max_d, diffs
    is_num = (
        isinstance(a, (int, float))
        and not isinstance(a, bool)
        and isinstance(b, (int, float))
        and not isinstance(b, bool)
    )
    if is_num:
        d = abs(float(a) - float(b))
        return d, ([f"{path}: {a} != {b} (diff={d:.3e})"] if d > 1e-12 else [])
    return 0.0, ([f"{path}: {a!r} != {b!r}"] if a != b else [])


def _independent_days() -> list[dt.date]:
    """Regular sessions with last bar at or after 14:59 ET on own date, inside dev/val."""
    s = xa1.sessions()
    ok = s["regular"].to_numpy() & (s["last_hm_own_date"].to_numpy() >= "14:59")
    ds = sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)
    return [d for d in ds if (DEV[0] <= d <= DEV[1]) or (VAL[0] <= d <= VAL[1])]


def _first_notice_bme(sym: str, root: str, ref: dt.date) -> dt.date | None:
    """Last weekday of the month before delivery month."""
    if len(sym) <= len(root) or sym[len(root)] not in MONTH_CODE:
        return None
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, MONTH_CODE[sym[len(root)]] - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def _load_calendars() -> tuple[set[dt.date], set[dt.date], pd.DataFrame]:
    """Scheduled FOMC statement dates, BLS 08:30 release dates, and full FOMC table."""
    fomc_df = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    fomc_df["d"] = pd.to_datetime(fomc_df["date"]).dt.date
    rel_df = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    return (
        set(fomc_df.loc[fomc_df["scheduled"] == 1, "d"]),
        set(pd.to_datetime(rel_df["date"]).dt.date),
        fomc_df,
    )


def _build_grid(raw: pd.DataFrame, days: list[dt.date]) -> tuple[np.ndarray, np.ndarray]:
    """Build ``(n_days, 540)`` open and forward-filled close grids for 07:00..15:59 ET."""
    ny = pd.to_datetime(raw["ts"], utc=True).dt.tz_convert(NY)
    k = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
    sess = pd.to_datetime(raw["session_date"]).dt.date
    keep = (ny.dt.date.to_numpy() == sess.to_numpy()) & (k >= 0) & (k < N_MIN)
    sub, k = raw.loc[keep], k[keep]
    row_map = {d: i for i, d in enumerate(days)}
    ri = sess.loc[keep].map(row_map)
    ok = ri.notna().to_numpy()
    sub, k, ri_arr = sub.loc[ok], k[ok], ri.to_numpy()[ok].astype(np.int64)
    op = np.full((len(days), N_MIN), np.nan)
    cl = np.full((len(days), N_MIN), np.nan)
    op[ri_arr, k] = sub["open"].to_numpy()
    cl[ri_arr, k] = sub["close"].to_numpy()
    op[~(op > 0)] = np.nan
    cl[~(cl > 0)] = np.nan
    return op, pd.DataFrame(cl).ffill(axis=1).to_numpy()


def _load_rate(root: str, days: list[dt.date]) -> tuple[np.ndarray, np.ndarray]:
    """Traded contract open and forward-filled close grids (front, or second from first notice)."""
    rolls = pd.read_parquet(xa1.study_dir() / "rolls.parquet")
    rolls = rolls[rolls["root"] == root].copy()
    rolls["d"] = pd.to_datetime(rolls["session_date"]).dt.date
    rolls = rolls.drop_duplicates("d").set_index("d")
    ids: dict[dt.date, int] = {}
    for d in days:
        if (root == "TN" and d < dt.date(2016, 1, 12)) or d not in rolls.index:
            continue
        front = rolls.loc[d, "front_id"]
        if pd.isna(front):
            continue
        notice = _first_notice_bme(str(rolls.loc[d, "front_symbol"]), root, d)
        sec = rolls.loc[d, "second_id"]
        iid = sec if (notice is not None and notice <= d and not pd.isna(sec)) else front
        if not pd.isna(iid):
            ids[d] = int(iid)
    raw = xa1.bars_1m(root)
    sess = pd.to_datetime(raw["session_date"]).dt.date
    return _build_grid(raw.loc[sess.map(ids).to_numpy() == raw["instrument_id"].to_numpy()], days)


def _load_leader(root: str, days: list[dt.date]) -> np.ndarray:
    """Cross-asset leader forward-filled close grid."""
    return _build_grid(xa1.xbars_1m(root), days)[1]


def _summary(day_net: np.ndarray, panel: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    """Headline daily and trade statistics on one window mask."""
    d = day_net[mask]
    tr = panel[mask]
    tr = tr[np.isfinite(tr)]
    n = int(mask.sum())
    m = float(d.mean())
    sd = float(d.std(ddof=1))
    return {
        "n_days": float(n),
        "n_trades": float(len(tr)),
        "trades_per_day": len(tr) / n,
        "mean_net_per_trade_bp": float(tr.mean()) if len(tr) else math.nan,
        "daily_net_bp": m,
        "nw_t": float(nw_t(d)),
        "sharpe_annual": m / sd * math.sqrt(252) if sd > 0 else math.nan,
        "usd_per_day_3k": m * 1000.0 * SIZE_K,
    }


def _compute_z(
    xff: np.ndarray,
    ff: np.ndarray,
    *,
    dur: float,
    fomc: np.ndarray,
    lag: int,
    cfg: EngineConfig,
) -> np.ndarray:
    """Compute causal z-score panel for one ``(leader, target, lag)`` under ``cfg``."""
    rx = np.full(xff.shape, np.nan)
    rx[:, lag + 1 :] = 1e4 * (xff[:, lag:-1] / xff[:, : -(lag + 1)] - 1.0)
    ry = np.full(ff.shape, np.nan)
    ry[:, lag + 1 :] = 1e4 * (ff[:, lag:-1] / ff[:, : -(lag + 1)] - 1.0) / dur
    fomc_end = FOMC_HI + 1 if cfg.fomc_hi_inclusive else FOMC_HI

    cols = np.arange(K0, K1 + 1, lag)
    xb, yb = rx[:, cols].copy(), ry[:, cols].copy()
    if cfg.exclude_fomc_in_beta:
        skip = (cols >= FOMC_LO) & (cols < fomc_end)
        xb[fomc[:, None] & skip[None, :]] = np.nan
        yb[fomc[:, None] & skip[None, :]] = np.nan
    ok = np.isfinite(xb) & np.isfinite(yb)
    xz, yz = np.where(ok, xb, 0.0), np.where(ok, yb, 0.0)
    sums = np.column_stack(
        [
            ok.sum(1),
            xz.sum(1),
            yz.sum(1),
            (xz * yz).sum(1),
            (xz * xz).sum(1),
            (ok.sum(1) > 0).astype(float),
        ]
    )
    c = pd.DataFrame(sums).rolling(20, min_periods=10).sum().shift(1).to_numpy()
    n, sx, sy, sxy, sxx, rdays = c.T
    den = n * sxx - sx * sx
    beta = np.full(len(fomc), np.nan)
    good = (rdays >= 10) & (n >= 10) & (den > 0)
    beta[good] = (n[good] * sxy[good] - sx[good] * sy[good]) / den[good]

    g_raw = beta[:, None] * rx - ry
    use_sd = np.zeros_like(g_raw, dtype=bool)
    use_sd[:, K0 : K1 + 1] = True
    if cfg.exclude_fomc_in_sd:
        use_sd[fomc, FOMC_LO:fomc_end] = False
    g_sd = np.where(use_sd & np.isfinite(g_raw), g_raw, np.nan)

    ok_g = np.isfinite(g_sd)
    gz = np.where(ok_g, g_sd, 0.0)
    ng = ok_g.sum(1).astype(float)
    sg = gz.sum(1)
    sqg = (gz * gz).sum(1)
    fl = (ng > 0).astype(float)
    cg = (
        pd.DataFrame(np.column_stack([ng, sg, sqg, fl]))
        .rolling(20, min_periods=1)
        .sum()
        .shift(1)
        .to_numpy()
    )
    rng, rsg, rsqg, rd = cg.T
    var = np.full(len(fomc), np.nan)
    if cfg.sd_min_days_10:
        gd = (rd >= 10) & (rng >= 2)
    else:
        gd = (np.arange(len(fomc)) >= 10) & (rng > 50)
    var[gd] = (rsqg[gd] - rsg[gd] ** 2 / rng[gd]) / (rng[gd] - float(cfg.sd_ddof))
    sd = np.sqrt(np.where(var > 0, var, np.nan))

    use_dec = np.zeros_like(g_raw, dtype=bool)
    use_dec[:, K0 : K1 + 1] = True
    use_dec[fomc, FOMC_LO:fomc_end] = False
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(use_dec, g_raw / sd[:, None], np.nan)


def _eval_from_z(
    z: np.ndarray,
    op: np.ndarray,
    ff: np.ndarray,
    *,
    dur: float,
    h: int,
    zcut: float,
    cost: float,
    dev: np.ndarray,
    val: np.ndarray,
    filter_open_before_sim: bool,
) -> dict[str, dict[str, float]]:
    """Simulate one-position catch-up strategy and return dev/val summaries."""
    desired = np.where(np.isfinite(z) & (np.abs(z) >= zcut), np.sign(z), 0.0)
    if filter_open_before_sim:
        desired = np.where(np.isfinite(op), desired, 0.0)
    taken = np.zeros_like(desired)
    for i in range(desired.shape[0]):
        nxt = K0
        for k in np.flatnonzero(desired[i, K0 : K1 + 1]) + K0:
            if k >= nxt:
                taken[i, k] = desired[i, k]
                nxt = int(k) + h
    nxt_op = np.full(op.shape, np.nan)
    prev_cl = np.full(op.shape, np.nan)
    nxt_op[:, : N_MIN - h] = op[:, h:]
    prev_cl[:, : N_MIN - h] = ff[:, h - 1 : N_MIN - 1]
    ex = np.where(np.isfinite(nxt_op), nxt_op, prev_cl)
    with np.errstate(invalid="ignore", divide="ignore"):
        fwd = 1e4 * (ex / op - 1.0) / dur
    net = taken * fwd - np.abs(taken) * cost
    ok_tr = (taken != 0) & np.isfinite(net)
    day_net = np.where(ok_tr, net, 0.0).sum(axis=1)
    panel = np.where(ok_tr, net, np.nan)
    return {
        "development": _summary(day_net, panel, dev),
        "validation": _summary(day_net, panel, val),
    }


def rerun_grok_unchanged() -> tuple[dict[str, Any], Any, Any]:
    """Run Grok's ``study.py`` unchanged in a temp dir and diff against committed results.json."""
    committed = json.loads((GROK_DIR / "results.json").read_text())
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="xa1_grok_audit_") as tmp:
        tmp_path = Path(tmp)
        os.environ["MPLCONFIGDIR"] = str(tmp_path / "_mplconfig")
        if str(GROK_DIR) not in sys.path:
            sys.path.insert(0, str(GROK_DIR))
        grok_core = importlib.import_module("core")
        grok_study = importlib.import_module("study")
        orig_here = grok_study.HERE
        grok_study.HERE = tmp_path
        try:
            grok_study.main()
        finally:
            grok_study.HERE = orig_here
        rerun = json.loads((tmp_path / "results.json").read_text())
        if str(REPO / "scripts") not in sys.path:
            sys.path.insert(0, str(REPO / "scripts"))
        privacy = importlib.import_module("check_desk_privacy")
        rerun_privacy = privacy.json_findings(rerun)
    max_diff, diffs = _deep_diff(committed, rerun)
    print("\n=== 1. RE-RUN GROK study.py UNCHANGED ===")
    print(f"Full results.json max_abs_diff={max_diff:.3e}, n_diffs={len(diffs)} ({diffs[:3]})")
    print(f"Rerun results.json check_desk_privacy findings: {rerun_privacy}")
    for win in ("development", "validation"):
        c_h1, r_h1 = committed["h1"]["desk"][win], rerun["h1"]["desk"][win]
        print(
            f"  H1 {win:11s}: committed bp={c_h1['daily_net_bp']:+.6f} t={c_h1['nw_t']:+.4f} "
            f"tpd={c_h1['trades_per_day']:.4f} | rerun bp={r_h1['daily_net_bp']:+.6f} "
            f"t={r_h1['nw_t']:+.4f} tpd={r_h1['trades_per_day']:.4f}"
        )
    return committed, grok_core, grok_study


def _audit_sessions_and_calendars(days: list[dt.date], fomc_df: pd.DataFrame) -> None:
    """Check session drops, leader day-1 span, and FOMC schedule split."""
    sess = xa1.sessions()
    keep = sess["regular"].to_numpy() & (sess["last_hm_own_date"].to_numpy() >= "14:59")
    dropped = sess.loc[~keep].copy()
    odd = dropped[
        (dropped["last_hm_own_date"] != "12:59")
        & (dropped["last_hm_own_date"] != "13:59")
        & dropped["regular"]
    ]
    print(f"Sessions: kept={int(keep.sum())}/{len(sess)}, regular_unusual_close={len(odd)}")
    if len(odd):
        print(odd[["session_date", "n_bars", "last_hm_own_date"]].to_string(index=False))

    es_raw = xa1.xbars_1m("ES")
    es_dates = sorted(pd.to_datetime(es_raw["session_date"]).dt.date.unique())
    print(f"xbars_1m/ES span: {es_dates[0]}..{es_dates[-1]} (days[0]={days[0]})")
    in_dev = fomc_df[(fomc_df["d"] >= DEV[0]) & (fomc_df["d"] <= DEV[1])]
    in_val = fomc_df[(fomc_df["d"] >= VAL[0]) & (fomc_df["d"] <= VAL[1])]
    print(
        f"FOMC sched/unsched: dev={int((in_dev['scheduled'] == 1).sum())}/"
        f"{int((in_dev['scheduled'] == 0).sum())}, val={int((in_val['scheduled'] == 1).sum())}/"
        f"{int((in_val['scheduled'] == 0).sum())}"
    )


def audit_lookahead(grok_core: Any, grok_study: Any) -> None:
    """Audit Grok's code for lookahead across features, execution, vol filter, rolls, sessions."""
    print("\n=== 2. LOOKAHEAD AUDIT ===")
    days = grok_core.trading_days()
    dev, val = grok_study.masks(days)
    fomc_set, _rel_set, fomc_df = _load_calendars()
    fomc = np.array([d in fomc_set for d in days])
    zn = grok_core.build_rate("ZN", days)
    es = grok_core.build_leader("ES", days)
    costs = grok_study.desk_costs()

    beta0, z0, sd0, _x0, _y0 = grok_core.features(es.ffclose, zn.ffclose, DURATION["ZN"], fomc, 5)
    high0, known0 = grok_study.leader_vol(es.ffclose, fomc)
    fomc_idxs = [int(i) for i in np.flatnonzero(fomc) if i >= 30]
    probe_days = [25, fomc_idxs[5], int(np.flatnonzero(val)[0]), len(days) - 5]
    feat_ok, vol_ok = True, True
    for d_idx in probe_days:
        es_f, zn_f = es.ffclose.copy(), zn.ffclose.copy()
        es_f[d_idx:, :], zn_f[d_idx:, :] = 9999.0, 50.0
        bf, _zf, sf, _xf, _yf = grok_core.features(es_f, zn_f, DURATION["ZN"], fomc, 5)
        hf, kf = grok_study.leader_vol(es_f, fomc)
        feat_ok &= bool(
            np.isclose(beta0[d_idx], bf[d_idx], equal_nan=True)
            and np.isclose(sd0[d_idx], sf[d_idx], equal_nan=True)
        )
        vol_ok &= bool(hf[d_idx] == high0[d_idx] and kf[d_idx] == known0[d_idx])
        for k_idx in (K0, 250, K1):
            es_k, zn_k = es.ffclose.copy(), zn.ffclose.copy()
            es_k[d_idx, k_idx:], zn_k[d_idx, k_idx:] = 9999.0, 50.0
            es_k[d_idx + 1 :, :], zn_k[d_idx + 1 :, :] = 9999.0, 50.0
            _bk, zk, _sk, _xk, _yk = grok_core.features(es_k, zn_k, DURATION["ZN"], fomc, 5)
            feat_ok &= bool(np.isclose(z0[d_idx, k_idx], zk[d_idx, k_idx], equal_nan=True))
    print(f"Multi-point causal check: features={feat_ok}, leader_vol={vol_ok}")

    # Check study.py:84-85 open_ pre-filtering before simulate on H1 and sparser roots
    for r, h_r in (("ZN", 5), ("ZF", 5), ("UB", 5), ("ZT", 15)):
        rp = zn if r == "ZN" else grok_core.build_rate(r, days)
        zr = (
            z0 if r == "ZN" else grok_core.features(es.ffclose, rp.ffclose, DURATION[r], fomc, 5)[1]
        )
        des_r = grok_study.catchup(zr, 2.0)
        mf_r = int(((des_r != 0) & ~np.isfinite(rp.open)).sum())
        fwd_r = grok_study.fwd_of(rp, h_r)
        pg = grok_core.simulate(
            np.where(np.isfinite(rp.open) & np.isfinite(des_r), des_r, 0.0), h_r
        )
        pc = grok_core.simulate(np.where(np.isfinite(des_r), des_r, 0.0), h_r)
        dg, pang = grok_core.day_pnl(pg, fwd_r, costs[r])
        dc, panc = grok_core.day_pnl(pc, fwd_r, costs[r])
        nd = int((((pg != 0) & np.isfinite(fwd_r)) != ((pc != 0) & np.isfinite(fwd_r))).sum())
        print(
            f"  open_ pre-filter ES->{r} (L5,h{h_r},z2): missing_fires={mf_r}, diff_trades={nd}, "
            f"dev_bp grok={_summary(dg, pang, dev)['daily_net_bp']:+.6f} vs "
            f"causal={_summary(dc, panc, dev)['daily_net_bp']:+.6f}"
        )

    _audit_sessions_and_calendars(days, fomc_df)


def audit_conventions(committed_grok: dict[str, Any], grok_core: Any, grok_study: Any) -> None:
    """Audit conventions against README.md without printing any private cost parameters."""
    print("\n=== 3. CONVENTION AUDIT ===")
    days = grok_core.trading_days()
    dev, val = grok_study.masks(days)
    print(
        f"Windows: dev={int(dev.sum())} ({days[0]}..{days[int(dev.sum()) - 1]}), "
        f"val={int(val.sum())} ({days[int(dev.sum())]}..{days[-1]}), "
        f"NW lags dev={math.floor(4 * (int(dev.sum()) / 100) ** (2 / 9))}, "
        f"val={math.floor(4 * (int(val.sum()) / 100) ** (2 / 9))}"
    )
    table = load_desk_cost(xa1.study_dir() / "desk_cost.toml")
    out_3k = [r for r in DURATION if not (table[r].dv01_min_k <= SIZE_K <= table[r].dv01_max_k)]
    out_bsk = [r for r in ("ZF", "ZN", "ZB", "UB") if table[r].dv01_min_k > (SIZE_K / 4.0)]
    print(f"Desk cost fitted-range violations: 3k={out_3k}, basket_quarter={out_bsk}")

    fomc_set, _rel_set, _ = _load_calendars()
    fomc = np.array([d in fomc_set for d in days])
    zn, es = grok_core.build_rate("ZN", days), grok_core.build_leader("ES", days)
    _b, z, _sd, _x, y = grok_core.features(es.ffclose, zn.ffclose, DURATION["ZN"], fomc, 5)
    fires = np.isfinite(z) & (np.abs(z) >= 2.0)
    fires_nz = fires & np.isfinite(y) & (y != 0)
    fade = fires_nz & (np.sign(z) == -np.sign(y))
    n_y0 = int((fires & (y == 0)).sum())
    print(
        f"fade_share_of_fires: code={fade.sum() / fires.sum():.6f} (n_y0={n_y0}), "
        f"report_def={fade.sum() / fires_nz.sum():.6f}"
    )
    _high, known = grok_study.leader_vol(es.ffclose, fomc)
    fwd = grok_study.fwd_of(zn, 5)
    pos = grok_core.simulate(
        np.where(np.isfinite(zn.open) & np.isfinite(z) & (np.abs(z) >= 2.0), np.sign(z), 0.0), 5
    )
    rows, _cols = np.nonzero((pos != 0) & np.isfinite(fwd) & dev[:, None])
    print(f"leader_vol conditioner ~known trades lumped into out: {int((~known[rows]).sum())}")
    print(
        f"Trial counts: n_tests={committed_grok['n_tests']}, "
        f"n_variants_evaluated={committed_grok['exploratory']['n_variants_evaluated']}"
    )


def compare_grok_claude(committed_grok: dict[str, Any]) -> None:
    """Compare Grok and Claude H1 numbers and decompose every gap to zero residual."""
    print("\n=== 4. GROK VS CLAUDE H1 ABLATION ===")
    claude = json.loads((CLAUDE_DIR / "results.json").read_text())
    for win in ("development", "validation"):
        g, c = committed_grok["h1"]["desk"][win], claude["h1"]["desk"][win]
        print(
            f"H1 {win:11s}: Grok={g['daily_net_bp']:+.6f} (t={g['nw_t']:+.4f}, n={g['n_trades']}) "
            f"vs Claude={c['daily_net_bp']:+.6f} (t={c['nw_t']:+.4f}, n={c['n_trades']}) | "
            f"gap={g['daily_net_bp'] - c['daily_net_bp']:+.6f} bp/d, "
            f"dt={g['nw_t'] - c['nw_t']:+.4f}, dn={g['n_trades'] - c['n_trades']:+d}"
        )

    days = _independent_days()
    dev = np.array([DEV[0] <= d <= DEV[1] for d in days])
    val = np.array([VAL[0] <= d <= VAL[1] for d in days])
    fomc_set, _rel_set, _ = _load_calendars()
    fomc = np.array([d in fomc_set for d in days])
    zn_op, zn_ff = _load_rate("ZN", days)
    es_ff = _load_leader("ES", days)
    cost_zn = load_desk_cost(xa1.study_dir() / "desk_cost.toml")["ZN"].round_trip_bp(SIZE_K)

    def run_cfg(cfg: EngineConfig) -> dict[str, dict[str, float]]:
        z = _compute_z(es_ff, zn_ff, dur=DURATION["ZN"], fomc=fomc, lag=5, cfg=cfg)
        return _eval_from_z(
            z,
            zn_op,
            zn_ff,
            dur=DURATION["ZN"],
            h=5,
            zcut=2.0,
            cost=cost_zn,
            dev=dev,
            val=val,
            filter_open_before_sim=cfg.filter_open_before_sim,
        )

    waterfall = [
        ("0_claude", EngineConfig(False, False, False, False, False, 0)),
        ("1_+excl_fomc_sd", EngineConfig(False, True, False, False, False, 0)),
        ("2_+excl_fomc_beta", EngineConfig(True, True, False, False, False, 0)),
        ("3_+fomc_incl_1430", EngineConfig(True, True, True, False, False, 0)),
        ("4_+open_pre_sim", EngineConfig(True, True, True, True, False, 0)),
        ("5_+sd_min_days_10", EngineConfig(True, True, True, True, True, 0)),
        ("6_+sd_ddof_1_grok", EngineConfig(True, True, True, True, True, 1)),
    ]
    prev_d: dict[str, float] | None = None
    first_res: dict[str, dict[str, float]] | None = None
    last_res: dict[str, dict[str, float]] | None = None
    for name, cfg in waterfall:
        res = run_cfg(cfg)
        if first_res is None:
            first_res = res
        last_res = res
        d, v = res["development"], res["validation"]
        dn = int(d["n_trades"] - prev_d["n_trades"]) if prev_d is not None else 0
        delta = (
            "baseline"
            if prev_d is None
            else (
                f"dbp={d['daily_net_bp'] - prev_d['daily_net_bp']:+.6f} "
                f"dt={d['nw_t'] - prev_d['nw_t']:+.4f} dn={dn:+d}"
            )
        )
        print(
            f"  {name:20s} | DEV bp={d['daily_net_bp']:+.6f} t={d['nw_t']:+.4f} "
            f"n={int(d['n_trades']):5d} ({delta}) | VAL bp={v['daily_net_bp']:+.6f}"
        )
        prev_d = d
    if first_res is None or last_res is None:
        msg = "waterfall produced no results"
        raise RuntimeError(msg)
    c_dev = claude["h1"]["desk"]["development"]["daily_net_bp"]
    g_dev = committed_grok["h1"]["desk"]["development"]["daily_net_bp"]
    print(
        f"Residuals: step0-Claude={abs(first_res['development']['daily_net_bp'] - c_dev):.2e}, "
        f"step6-Grok={abs(last_res['development']['daily_net_bp'] - g_dev):.2e}"
    )


def audit_exploratory_and_positives(committed_grok: dict[str, Any]) -> None:
    """Confirm zero both-window-positive variants and independently re-derive top cells."""
    print("\n=== 5. EXPLORATORY & BOTH-WINDOWS-POSITIVE AUDIT ===")
    claude = json.loads((CLAUDE_DIR / "results.json").read_text())
    g_fam = sum(
        1
        for c in committed_grok["family"]["cells"]
        if c["development"]["daily_net_bp"] > 0 and c["validation"]["daily_net_bp"] > 0
    )
    g_exp = sum(
        1
        for c in committed_grok["exploratory"]["searched"]
        if c["development"]["daily_net_bp"] > 0 and c["validation"]["daily_net_bp"] > 0
    )
    c_fam = sum(
        1
        for c in claude["family"]["cells"]
        if c["development"]["daily_net_bp"] > 0 and c["validation"]["daily_net_bp"] > 0
    )
    print(
        f"Reported both-window-positive: Grok fam={g_fam}/324, exp={g_exp}/596; Claude={c_fam}/324"
    )

    days = _independent_days()
    dev = np.array([DEV[0] <= d <= DEV[1] for d in days])
    val = np.array([VAL[0] <= d <= VAL[1] for d in days])
    fomc_set, _rel_set, _ = _load_calendars()
    fomc = np.array([d in fomc_set for d in days])
    costs_tbl = load_desk_cost(xa1.study_dir() / "desk_cost.toml")
    rate_cache = {r: _load_rate(r, days) for r in ("ZF", "ZN", "UB", "ZT")}
    lead_cache = {x: _load_leader(x, days) for x in ("ES", "NQ", "CL", "GC", "6E", "6J")}
    causal_cfg = EngineConfig(filter_open_before_sim=False)

    causal_fam_both = 0
    for leader in ("ES", "NQ", "CL", "GC", "6E", "6J"):
        for target in ("ZF", "ZN", "UB"):
            op, ff = rate_cache[target]
            cost = costs_tbl[target].round_trip_bp(SIZE_K)
            for lag in (1, 5, 15):
                z = _compute_z(
                    lead_cache[leader],
                    ff,
                    dur=DURATION[target],
                    fomc=fomc,
                    lag=lag,
                    cfg=causal_cfg,
                )
                for h in (1, 5, 15):
                    for zcut in (1.5, 2.5):
                        res = _eval_from_z(
                            z,
                            op,
                            ff,
                            dur=DURATION[target],
                            h=h,
                            zcut=zcut,
                            cost=cost,
                            dev=dev,
                            val=val,
                            filter_open_before_sim=False,
                        )
                        if (
                            res["development"]["daily_net_bp"] > 0
                            and res["validation"]["daily_net_bp"] > 0
                        ):
                            causal_fam_both += 1
    print(f"Independent causal-sim 324-cell family both-window-positive: {causal_fam_both}/324")

    for label, leader, target, lag, h, zcut in (
        ("H1 ES->ZN L5 h5 z2.0", "ES", "ZN", 5, 5, 2.0),
        ("Best family 6J->ZF L15 h15 z2.5", "6J", "ZF", 15, 15, 2.5),
        ("Top exploratory ES->ZT L5 h15 z2.0", "ES", "ZT", 5, 15, 2.0),
    ):
        op, ff = rate_cache[target]
        cost = costs_tbl[target].round_trip_bp(SIZE_K)
        z = _compute_z(
            lead_cache[leader], ff, dur=DURATION[target], fomc=fomc, lag=lag, cfg=causal_cfg
        )
        res = _eval_from_z(
            z,
            op,
            ff,
            dur=DURATION[target],
            h=h,
            zcut=zcut,
            cost=cost,
            dev=dev,
            val=val,
            filter_open_before_sim=False,
        )
        d, v = res["development"], res["validation"]
        print(
            f"  {label:35s} [causal] | DEV bp={d['daily_net_bp']:+.6f} t={d['nw_t']:+.4f} "
            f"tpd={d['trades_per_day']:.3f} | VAL bp={v['daily_net_bp']:+.6f} t={v['nw_t']:+.4f}"
        )


def main() -> int:
    """Run all five XA-1 verification stages."""
    committed_grok, grok_core, grok_study = rerun_grok_unchanged()
    audit_lookahead(grok_core, grok_study)
    audit_conventions(committed_grok, grok_core, grok_study)
    compare_grok_claude(committed_grok)
    audit_exploratory_and_positives(committed_grok)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
