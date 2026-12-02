"""Independent audit of SEAS-2 round-1 studies (Grok and Claude).

Verifies:
1. Unchanged re-run of Grok's ``study.py`` against committed ``results.json``.
2. Lookahead, causality, calendar, and data-hygiene audit of Grok's code.
3. Convention audit against ``research/signals/SEAS-2/README.md``.
4. Exact decomposition of Grok vs Claude H1 (and H2) differences.
5. Independent from-scratch re-derivation of every variant reported positive in
   both development and validation by Grok or Claude (plus Claude's 18:00 lead).

Usage:
    uv run --locked python research/signals/SEAS-2/audit_gemini/audit.py
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import seas2

HERE = Path(__file__).resolve().parent
SEAS2_DIR = HERE.parent
REPO = SEAS2_DIR.parents[2]
GROK_DIR = SEAS2_DIR / "grok"
CLAUDE_DIR = SEAS2_DIR / "claude"

NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
POINT_VALUE = {
    "ZT": 2_000.0,
    "ZF": 1_000.0,
    "ZN": 1_000.0,
    "TN": 1_000.0,
    "ZB": 1_000.0,
    "UB": 1_000.0,
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}
DEV_START, DEV_END = dt.date(2010, 6, 7), dt.date(2018, 12, 31)
VAL_START, VAL_END = dt.date(2019, 1, 1), dt.date(2022, 12, 31)
TN_START = dt.date(2016, 1, 12)
SIZE_K = 3.0
FEE_USD = 2.50
N_MIN = 1380


def _load_module(name: str, path: Path) -> Any:
    """Load a study script unchanged from disk without modifying its folder."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load module {path}"
        raise RuntimeError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _diff_dict(a: dict[str, Any], b: dict[str, Any], prefix: str) -> list[str]:
    """Diff two dictionaries recursively."""
    diffs: list[str] = []
    for k in sorted(set(a) | set(b)):
        if k not in a:
            diffs.append(f"{prefix}.{k}: missing in committed")
        elif k not in b:
            diffs.append(f"{prefix}.{k}: missing in rerun")
        else:
            diffs.extend(_diff_json(a[k], b[k], f"{prefix}.{k}"))
    return diffs


def _diff_json(a: Any, b: Any, prefix: str = "root") -> list[str]:
    """Recursively diff two JSON-decoded structures."""
    if type(a) is not type(b):
        return [f"{prefix}: type {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        return _diff_dict(a, b, prefix)
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{prefix}: len {len(a)} != {len(b)}"]
        return [
            d
            for i, (x, y) in enumerate(zip(a, b, strict=True))
            for d in _diff_json(x, y, f"{prefix}[{i}]")
        ]
    if isinstance(a, float):
        return [] if math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) else [f"{prefix}: {a} != {b}"]
    return [] if a == b else [f"{prefix}: {a!r} != {b!r}"]


def step1_rerun_grok() -> tuple[dict[str, Any], dict[str, Any]]:
    """Re-run Grok's study.py unchanged into a temp dir and diff against results.json."""
    committed_text = (GROK_DIR / "results.json").read_text()
    committed = json.loads(committed_text)
    grok_mod = _load_module("grok_study_unchanged", GROK_DIR / "study.py")
    with tempfile.TemporaryDirectory() as tmp:
        grok_mod.OUT_DIR = Path(tmp)
        grok_mod.RET_CACHE.clear()
        grok_mod.main()
        rerun_text = (Path(tmp) / "results.json").read_text()
    rerun = json.loads(rerun_text)
    diffs = _diff_json(committed, rerun)
    print("=== STEP 1: RE-RUN GROK UNCHANGED ===")
    print(f"byte_identical={committed_text == rerun_text} total_field_diffs={len(diffs)}")
    for d in diffs:
        print(f"  DIFF: {d}")
    for w in ("development", "validation"):
        c_h1 = committed["h1"][w]
        r_h1 = rerun["h1"][w]
        print(
            f"  H1 {w}: committed net={c_h1['mean_net_bp']:+.6f} t={c_h1['nw_t']:+.6f} "
            f"tr/day={c_h1['trades_per_session']:.6f} | "
            f"rerun net={r_h1['mean_net_bp']:+.6f} t={r_h1['nw_t']:+.6f} "
            f"tr/day={r_h1['trades_per_session']:.6f}"
        )
    return committed, rerun


def _first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def _eligible_sessions() -> list[dt.date]:
    """Pre-registered full sessions within development and validation."""
    s = seas2.sessions()
    ok = (s["n_bars"] >= 1200) & s["has_first_hour"] & s["has_last_hour"]
    days = sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)
    return [d for d in days if DEV_START <= d <= VAL_END]


def _resolve_contracts(
    root: str, days: list[dt.date]
) -> tuple[np.ndarray, list[str | None], np.ndarray]:
    """Resolve daily traded contract id, symbol, and tick size from rolls and instruments."""
    rolls = pd.read_parquet(seas2.study_dir() / "rolls.parquet")
    rolls = rolls[rolls["root"] == root].copy()
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    rolls = rolls.set_index("session_date")

    n = len(days)
    iid = np.full(n, -1, dtype=np.int64)
    syms: list[str | None] = [None] * n
    for i, d in enumerate(days):
        if root == "TN" and d < TN_START:
            continue
        if d not in rolls.index or pd.isna(rolls.loc[d, "front_id"]):
            continue
        sym = str(rolls.loc[d, "front_symbol"])
        cid = rolls.loc[d, "front_id"]
        if sym[len(root)] in MONTH_CODE and _first_notice(sym, root, d) <= d:
            cid = rolls.loc[d, "second_id"]
            sym = str(rolls.loc[d, "second_symbol"])
        if pd.notna(cid):
            iid[i] = int(cid)
            syms[i] = sym

    ins = pd.read_parquet(seas2.study_dir() / "instruments.parquet")
    ins = ins[(ins["instrument_class"] == "F") & (ins["root"] == root)].copy()
    ins["fs"] = pd.to_datetime(ins["first_seen"], utc=True).dt.date
    ins["ls"] = pd.to_datetime(ins["last_seen"], utc=True).dt.date
    tick_map: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in ins.itertuples(index=False):
        tick_map.setdefault((int(row.instrument_id), str(row.raw_symbol)), []).append(
            (row.fs, row.ls, float(row.min_price_increment))
        )
    tick = np.full(n, np.nan)
    for i, d in enumerate(days):
        if iid[i] < 0 or syms[i] is None:
            continue
        lives = tick_map.get((int(iid[i]), str(syms[i])), [])
        matches = [t for fs, ls, t in lives if fs <= d <= ls]
        if matches:
            tick[i] = matches[0]
    return iid, syms, tick


def _build_independent_grid(
    root: str,
    days: list[dt.date],
    *,
    include_1700: bool = False,
) -> dict[str, Any]:
    """Build an independent 1,380-minute dense grid (18:00..16:59 NY) from seas2.bars_1m."""
    iid, syms, tick = _resolve_contracts(root, days)
    n = len(days)
    bars = seas2.bars_1m(root)
    b_days = pd.to_datetime(bars["session_date"]).dt.date.to_numpy()
    master = np.array(days, dtype="datetime64[D]")
    b_days_d64 = np.array(b_days, dtype="datetime64[D]")
    pos = np.searchsorted(master, b_days_d64)
    clipped = np.clip(pos, 0, n - 1)
    in_days = (pos < n) & (master[clipped] == b_days_d64)
    rows = np.where(in_days, pos, -1)
    keep_day = rows >= 0
    sub_idx = np.flatnonzero(keep_day)
    sub_rows = rows[keep_day]
    b_iid = bars["instrument_id"].to_numpy(dtype=np.int64)[sub_idx]
    b_sym = bars["symbol"].astype(str).to_numpy()[sub_idx]
    held_sym_arr = np.array([syms[r] for r in sub_rows], dtype=object)
    same = (b_iid == iid[sub_rows]) & (b_sym == held_sym_arr)
    picked = sub_idx[same]
    p_rows = sub_rows[same]

    ny = pd.to_datetime(bars["ts"].iloc[picked], utc=True).dt.tz_convert(NY)
    hm = (ny.dt.hour * 60 + ny.dt.minute).to_numpy(dtype=np.int32)
    k = np.where(hm >= 18 * 60, hm - 18 * 60, hm + 6 * 60)
    ts_ord = np.argsort(bars["ts"].iloc[picked].to_numpy(), kind="mergesort")
    p_rows = p_rows[ts_ord]
    k = k[ts_ord]
    b_open = bars["open"].to_numpy(dtype=np.float64)[picked][ts_ord]
    b_close = bars["close"].to_numpy(dtype=np.float64)[picked][ts_ord]

    n_cols = N_MIN + 1 if include_1700 else N_MIN
    valid = (k >= 0) & (k < n_cols)
    open_px = np.full((n, n_cols), np.nan)
    close_px = np.full((n, n_cols), np.nan)
    open_px[p_rows[valid], k[valid]] = b_open[valid]
    close_px[p_rows[valid], k[valid]] = b_close[valid]
    ff_close = pd.DataFrame(close_px[:, :N_MIN]).ffill(axis=1).to_numpy()
    return {
        "root": root,
        "days": days,
        "iid": iid,
        "syms": syms,
        "open_px": open_px,
        "close_px": close_px,
        "ff_close": ff_close,
        "tick": tick,
    }


def _stale_fallback(close_px: np.ndarray, k: int, stale_cap: int) -> np.ndarray:
    """Last finite close in the ``stale_cap`` minutes strictly before ``k``."""
    lo = max(0, k - stale_cap)
    win = close_px[:, lo:k][:, ::-1]
    fin = np.isfinite(win)
    has = fin.any(axis=1)
    pos = fin.argmax(axis=1)
    fb = np.full(close_px.shape[0], np.nan)
    fb[has] = win[has, pos[has]]
    return fb


def _price_at(grid: dict[str, Any], k: int, *, stale_cap: int | None) -> np.ndarray:
    """Price at session minute k (0=18:00..1380=17:00), with optional stale lookback cap."""
    n = grid["open_px"].shape[0]
    if k >= N_MIN:
        out = (
            grid["open_px"][:, N_MIN].copy()
            if grid["open_px"].shape[1] > N_MIN
            else np.full(n, np.nan)
        )
        missing = ~np.isfinite(out)
        if not missing.any():
            return out
        fb = (
            grid["ff_close"][:, N_MIN - 1]
            if stale_cap is None
            else _stale_fallback(grid["close_px"], N_MIN, stale_cap)
        )
        out[missing] = fb[missing]
        return out
    out = grid["open_px"][:, k].copy()
    missing = ~np.isfinite(out)
    if k == 0 or not missing.any():
        return out
    fb = (
        grid["ff_close"][:, k - 1]
        if stale_cap is None
        else _stale_fallback(grid["close_px"], k, stale_cap)
    )
    out[missing] = fb[missing]
    return out


def _bucket_returns(
    grid: dict[str, Any], width: int, *, stale_cap: int | None
) -> tuple[np.ndarray, np.ndarray]:
    """Yield bp returns and entry prices for non-overlapping buckets across 18:00..17:00."""
    edges = list(range(0, N_MIN + 1, width))
    px = np.column_stack([_price_at(grid, k, stale_cap=stale_cap) for k in edges])
    entry = px[:, :-1]
    exit_ = px[:, 1:]
    ok = (entry > 0) & (exit_ > 0) & np.isfinite(entry) & np.isfinite(exit_)
    ret = np.full_like(entry, np.nan)
    ret[ok] = 1e4 * (exit_[ok] / entry[ok] - 1.0) / DURATION[grid["root"]]
    return ret, entry


def _stress_bp(entry: np.ndarray, tick: np.ndarray, root: str) -> np.ndarray:
    """One tick + USD 2.50 per round trip in yield bp."""
    tb = np.broadcast_to(tick[:, None], entry.shape)
    ok = (entry > 0) & (tb > 0) & np.isfinite(entry) & np.isfinite(tb)
    out = np.full_like(entry, np.nan)
    out[ok] = 1e4 * (tb[ok] + FEE_USD / POINT_VALUE[root]) / entry[ok] / DURATION[root]
    return out


def step2_and_3_hygiene_and_conventions(
    days: list[dt.date],
    grids: dict[str, dict[str, Any]],
    models: dict[str, desk_cost.DeskCost],
) -> None:
    """Check lookahead, calendars, desk cost range, ZT tick, and trial counts."""
    print("\n=== STEP 2 & 3: LOOKAHEAD, CALENDARS & CONVENTIONS ===")
    grok_mod = _load_module("grok_study_conv", GROK_DIR / "study.py")
    flags = grok_mod.load_flags(days)
    all_biz = grok_mod.synthetic_business_days(days[0], days[-1])
    by_m_biz: dict[tuple[int, int], list[dt.date]] = {}
    for d in all_biz:
        by_m_biz.setdefault((d.year, d.month), []).append(d)
    sched_me3 = {d for grp in by_m_biz.values() for d in grp[-3:]}
    expost_me3 = {d for d, f in zip(days, flags["month_end3"], strict=True) if f}
    only_expost = sorted(expost_me3 - sched_me3)
    only_sched_in_days = sorted((sched_me3 & set(days)) - expost_me3)
    print(
        f"month_end3 diffs (ex-post eligible vs scheduled biz days): "
        f"extra_in_expost={len(only_expost)} missing_from_expost={len(only_sched_in_days)}"
    )
    print("  sample extra_in_expost:", [d.isoformat() for d in only_expost[:10]])

    for root in ROOTS:
        m = models[root]
        print(f"  desk_cost 3k_in_range {root}: {m.dv01_min_k <= SIZE_K <= m.dv01_max_k}")

    zt_grid = grids["ZT"]
    zt_2018_idx = [
        i
        for i, d in enumerate(days)
        if dt.date(2018, 11, 1) <= d <= dt.date(2019, 2, 1)
        and math.isclose(zt_grid["tick"][i], 1 / 256, rel_tol=1e-6)
    ]
    if zt_2018_idx:
        first_256 = days[zt_2018_idx[0]]
        n_before_jan14 = sum(days[i] < dt.date(2019, 1, 14) for i in zt_2018_idx)
        print(
            f"  ZT instruments.parquet 1/256 starts {first_256} "
            f"({n_before_jan14} days < 2019-01-14)"
        )

    grok_res = json.loads((GROK_DIR / "results.json").read_text())
    n_fam = len(grok_res["family"])
    n_exp = len(grok_res["exploratory"]["variants"])
    sigs: dict[tuple[Any, ...], list[str]] = {}
    for v in grok_res["family"] + grok_res["exploratory"]["variants"]:
        d_m = v["development"]["mean_net_bp"]
        v_m = v["validation"]["mean_net_bp"]
        key = (
            v["kind"],
            tuple(v["selected"]),
            round(d_m, 10) if d_m is not None else None,
            round(v_m, 10) if v_m is not None else None,
        )
        sigs.setdefault(key, []).append(v["name"])
    dup_groups = [names for key, names in sigs.items() if len(names) > 1 and key[2] is not None]
    print(f"  trial_counts: family={n_fam} exploratory={n_exp} total={n_fam + n_exp}")
    print(f"  identical_realized_books (e.g. t>=2 == t>=3): {len(dup_groups)} groups")


def step4_compare_grok_claude(
    days: list[dt.date],
    zn_no17: dict[str, Any],
    zn_with17: dict[str, Any],
    models: dict[str, desk_cost.DeskCost],
) -> None:
    """Decompose every difference between Grok and Claude on H1 (and H2)."""
    print("\n=== STEP 4: GROK VS CLAUDE DECOMPOSITION ===")
    grok_res = json.loads((GROK_DIR / "results.json").read_text())
    claude_res = json.loads((CLAUDE_DIR / "results.json").read_text())
    dev = np.array([DEV_START <= d <= DEV_END for d in days])
    val = np.array([VAL_START <= d <= VAL_END for d in days])
    zn_cost = models["ZN"].round_trip_bp(SIZE_K)

    c_r, c_e = _bucket_returns(zn_no17, 60, stale_cap=None)
    g_r, g_e = _bucket_returns(zn_with17, 60, stale_cap=5)
    sel_cols = [0, 3, 4, 8, 17]
    sgn = np.array([1.0, 1.0, 1.0, -1.0, 1.0])

    print("Reported H1 headlines:")
    for w in ("development", "validation"):
        ch = claude_res["h1"]["stats"]["desk"][w]
        cg = claude_res["h1"]["stats"]["gross"][w]
        cs = claude_res["h1"]["stats"]["stress"][w]
        gh = grok_res["h1"][w]
        print(
            f"  {w:11s} CLAUDE: n={ch['n_days']:4d} tr/d={ch['trades_per_day']:.3f} "
            f"gross={cg['daily_net_bp']:+.4f} net={ch['daily_net_bp']:+.5f} "
            f"t={ch['nw_t']:+.4f} stress={cs['daily_net_bp']:+.4f}"
        )
        print(
            f"  {w:11s} GROK  : n={gh['n_days']:4d} tr/d={gh['trades_per_session']:.3f} "
            f"gross={gh['mean_gross_bp']:+.4f} net={gh['mean_net_bp']:+.5f} "
            f"t={gh['nw_t']:+.4f} stress={gh['stress_mean_net_bp']:+.4f}"
        )
        print(
            f"  {w:11s} DIFF(G-C): gross={gh['mean_gross_bp'] - cg['daily_net_bp']:+.5f} "
            f"net={gh['mean_net_bp'] - ch['daily_net_bp']:+.5f} "
            f"t={gh['nw_t'] - ch['nw_t']:+.4f} "
            f"stress={gh['stress_mean_net_bp'] - cs['daily_net_bp']:+.5f}"
        )

    print("2x2 bridge (stale_cap x daily_aggregation):")
    for label, r_mat, e_mat in (
        ("unbounded_ffill (Claude mark)", c_r, c_e),
        ("5m_cap          (Grok mark)  ", g_r, g_e),
    ):
        gross = r_mat[:, sel_cols] * sgn
        net = gross - zn_cost
        stress = gross - _stress_bp(e_mat[:, sel_cols], zn_no17["tick"], "ZN")
        for agg in ("all5_only", "partial_sum"):
            if agg == "all5_only":
                ok = np.isfinite(gross).all(axis=1)
                dn = np.where(ok, np.sum(net, axis=1), np.nan)
                dg = np.where(ok, np.sum(gross, axis=1), np.nan)
                ds = np.where(ok, np.sum(stress, axis=1), np.nan)
                nt = np.where(ok, 5, 0)
            else:
                has = np.isfinite(gross).any(axis=1)
                dn = np.where(has, np.nansum(net, axis=1), np.nan)
                dg = np.where(has, np.nansum(gross, axis=1), np.nan)
                ds = np.where(has, np.nansum(stress, axis=1), np.nan)
                nt = np.isfinite(gross).sum(axis=1)
            for wname, wmask in (("dev", dev), ("val", val)):
                vn = dn[wmask][np.isfinite(dn[wmask])]
                vg = dg[wmask][np.isfinite(dg[wmask])]
                vs = ds[wmask][np.isfinite(ds[wmask])]
                tr = int(nt[wmask].sum())
                print(
                    f"  {label} | {agg:11s} | {wname}: n={len(vn):4d} tr/d={tr / len(vn):.3f} "
                    f"gross={vg.mean():+.4f} net={vn.mean():+.5f} t={desk_cost.nw_t(vn):+.4f} "
                    f"stress={vs.mean():+.4f}"
                )

    print("\nH2 Claude vs Grok:")
    for w in ("development", "validation"):
        ch = claude_res["h2"]["stats"]["desk"][w]
        gh = grok_res["h2"][w]
        diff_bp = gh["mean_net_bp"] - ch["daily_net_bp"]
        diff_t = gh["nw_t"] - ch["nw_t"]
        print(
            f"  H2 {w:11s}: Claude n={ch['n_days']} net={ch['daily_net_bp']:+.5f} "
            f"t={ch['nw_t']:+.4f} | Grok n={gh['n_days']} net={gh['mean_net_bp']:+.5f} "
            f"t={gh['nw_t']:+.4f} (diff={diff_bp:+.5f}, dt={diff_t:+.4f})"
        )
    roll_changes = sum(
        (zn_no17["iid"][i] != zn_no17["iid"][i - 1])
        and (days[i] - days[i - 1]).days <= 4
        and (DEV_START <= days[i] <= DEV_END)
        for i in range(1, len(days))
    )
    print(f"  ZN roll transitions inside dev (spliced in Claude H2): {roll_changes}")


def _select_signs(
    sel_mat: np.ndarray, dev: np.ndarray, tmin: float, fixed_bucket: int | None
) -> np.ndarray:
    """Select bucket signs strictly on development."""
    signs = np.zeros(sel_mat.shape[1])
    if fixed_bucket is not None:
        signs[fixed_bucket] = 1.0
        return signs
    for j in range(sel_mat.shape[1]):
        col = sel_mat[dev, j]
        col = col[np.isfinite(col)]
        if col.size < 10:
            continue
        t_val = desk_cost.nw_t(col)
        if math.isfinite(t_val) and abs(t_val) >= tmin:
            signs[j] = 1.0 if col.mean() > 0 else -1.0
    return signs


def _leg_daily_pnl(
    grid: dict[str, Any],
    rm: np.ndarray,
    em: np.ndarray,
    signs: np.ndarray,
    *,
    width: int,
    cost_bp: float,
    merge: bool,
    stale_cap: int | None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute one leg's daily gross, desk-net, and stress-net yield bp series."""
    root = grid["root"]
    if merge:
        runs: list[tuple[float, int, int]] = []
        j = 0
        while j < len(signs):
            if signs[j] == 0.0:
                j += 1
                continue
            k = j
            while k + 1 < len(signs) and signs[k + 1] == signs[j]:
                k += 1
            runs.append((signs[j], j * width, (k + 1) * width))
            j = k + 1
        g_cols, n_cols, s_cols = [], [], []
        for sgn, st_k, en_k in runs:
            p0 = _price_at(grid, st_k, stale_cap=stale_cap)
            p1 = _price_at(grid, en_k, stale_cap=stale_cap)
            ok = (p0 > 0) & (p1 > 0) & np.isfinite(p0) & np.isfinite(p1)
            mv = np.where(ok, sgn * 1e4 * (p1 / p0 - 1.0) / DURATION[root], np.nan)
            st = _stress_bp(p0[:, None], grid["tick"], root)[:, 0]
            g_cols.append(mv)
            n_cols.append(mv - cost_bp)
            s_cols.append(mv - st)
        gm, nm, sm = np.column_stack(g_cols), np.column_stack(n_cols), np.column_stack(s_cols)
    else:
        cols = [j for j, s in enumerate(signs) if s != 0.0]
        gm = rm[:, cols] * signs[cols]
        nm = gm - cost_bp
        sm = gm - _stress_bp(em[:, cols], grid["tick"], root)
    has = np.isfinite(nm).any(axis=1)
    return (
        np.where(has, np.nansum(gm, axis=1), np.nan),
        np.where(has, np.nansum(nm, axis=1), np.nan),
        np.where(has, np.nansum(sm, axis=1), np.nan),
    )


def _format_window_line(
    day_g: np.ndarray, day_n: np.ndarray, day_s: np.ndarray, mask: np.ndarray
) -> str:
    """Format daily mean gross, desk net, NW t, annual Sharpe, ex-max t, and stress."""
    vn = day_n[mask][np.isfinite(day_n[mask])]
    vs = day_s[mask][np.isfinite(day_s[mask])]
    vg = day_g[mask][np.isfinite(day_g[mask])]
    t_n = desk_cost.nw_t(vn)
    sr = float(vn.mean() / vn.std(ddof=1) * math.sqrt(252.0)) if vn.size > 1 else math.nan
    t_ex = desk_cost.nw_t(np.delete(vn, int(np.argmax(vn))))
    return (
        f"n={vn.size} gross={vg.mean():+.4f} net={vn.mean():+.4f} "
        f"(t={t_n:+.2f}, SR={sr:+.2f}, exMax_t={t_ex:+.2f}) "
        f"stress={vs.mean():+.4f}"
    )


def _eval_hour_variant(
    name: str,
    roots: tuple[str, ...],
    width: int,
    tmin: float,
    *,
    grids: dict[str, dict[str, Any]],
    models: dict[str, desk_cost.DeskCost],
    dev: np.ndarray,
    val: np.ndarray,
    merge: bool = False,
    stale_cap: int | None = None,
    fixed_bucket: int | None = None,
) -> None:
    """Independently re-derive one hour-bucket book and print dev/val statistics."""
    built = [_bucket_returns(grids[r], width, stale_cap=stale_cap) for r in roots]
    rets = [b[0] for b in built]
    entries = [b[1] for b in built]
    if len(roots) == 1:
        sel_mat = rets[0]
    else:
        stacked = np.stack(rets)
        cnt = np.isfinite(stacked).sum(axis=0)
        sel_mat = np.where(cnt > 0, np.nansum(stacked, axis=0) / np.maximum(cnt, 1), np.nan)
    signs = _select_signs(sel_mat, dev, tmin, fixed_bucket)
    sel_labels = [
        f"{(18 + j * width // 60) % 24:02d}:{j * width % 60:02d}({'+' if s > 0 else '-'})"
        for j, s in enumerate(signs)
        if s != 0.0
    ]
    legs = [
        _leg_daily_pnl(
            grids[r],
            rm,
            em,
            signs,
            width=width,
            cost_bp=models[r].round_trip_bp(SIZE_K),
            merge=merge,
            stale_cap=stale_cap,
        )
        for r, rm, em in zip(roots, rets, entries, strict=True)
    ]

    def _avg(idx: int) -> np.ndarray:
        st = np.stack([leg[idx] for leg in legs])
        c = np.isfinite(st).sum(axis=0)
        return np.where(c > 0, np.nansum(st, axis=0) / np.maximum(c, 1), np.nan)

    day_g, day_n, day_s = _avg(0), _avg(1), _avg(2)
    cap_lbl = "ffill" if stale_cap is None else f"cap{stale_cap}m"
    print(f"  {name} [{cap_lbl}] sel={sel_labels}:")
    print(f"    DEV: {_format_window_line(day_g, day_n, day_s, dev)}")
    print(f"    VAL: {_format_window_line(day_g, day_n, day_s, val)}")


def step5_rederive_positive_variants(
    days: list[dt.date],
    grids: dict[str, dict[str, Any]],
    models: dict[str, desk_cost.DeskCost],
) -> None:
    """Independently re-derive every variant reported positive in both dev and val."""
    print("\n=== STEP 5: INDEPENDENT RE-DERIVATION OF DUAL-WINDOW POSITIVE VARIANTS ===")
    dev = np.array([DEV_START <= d <= DEV_END for d in days])
    val = np.array([VAL_START <= d <= VAL_END for d in days])
    variants: list[tuple[str, tuple[str, ...], int, float, bool, int | None]] = [
        ("UB_180m_t2/3 (Grok top val)", ("UB",), 180, 2.0, False, None),
        ("ZB_180m_t3", ("ZB",), 180, 3.0, False, None),
        ("UB_120m_t3", ("UB",), 120, 3.0, False, None),
        ("TN_120m_t2", ("TN",), 120, 2.0, False, None),
        ("ZF_30m_t3 (family: Grok+Claude)", ("ZF",), 30, 3.0, False, None),
        ("ZB_120m_t3", ("ZB",), 120, 3.0, False, None),
        ("ZB_60m_t2_merge", ("ZB",), 60, 2.0, True, None),
        ("ZF+ZN+TN_30m_t3", ("ZF", "ZN", "TN"), 30, 3.0, False, None),
        ("ZT_180m_t2", ("ZT",), 180, 2.0, False, None),
        ("ZN_18:00_long (Claude lead)", ("ZN",), 60, 2.0, False, 0),
    ]
    for name, roots, width, tmin, merge, fixed_b in variants:
        for cap in (None, 5):
            _eval_hour_variant(
                name,
                roots,
                width,
                tmin,
                grids=grids,
                models=models,
                dev=dev,
                val=val,
                merge=merge,
                stale_cap=cap,
                fixed_bucket=fixed_b,
            )


def main() -> None:
    """Run all five SEAS-2 audit checks."""
    step1_rerun_grok()
    days = _eligible_sessions()
    models = desk_cost.load(seas2.study_dir() / "desk_cost.toml")
    grids = {r: _build_independent_grid(r, days, include_1700=False) for r in ROOTS}
    zn_with17 = _build_independent_grid("ZN", days, include_1700=True)
    step2_and_3_hygiene_and_conventions(days, grids, models)
    step4_compare_grok_claude(days, grids["ZN"], zn_with17, models)
    step5_rederive_positive_variants(days, grids, models)


if __name__ == "__main__":
    main()
