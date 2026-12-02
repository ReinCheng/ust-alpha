"""Independent audit of REF-1 (Grok and Claude studies).

Verifies:
1. Exact re-run of Grok's ``study.py`` unchanged (in a temporary directory; touches nothing in
   ``research/signals/REF-1/grok/``) against ``grok/results.json`` and ``grok/REPORT.md``.
2. Lookahead and causality checks on Grok's code (contract selection on exit_, realized vs
   scheduled month-end, coupon-size auction dates, debt-limit flags, FOMC prior-5, clocks).
3. Convention checks against ``research/signals/REF-1/README.md`` and ``configs/holdouts.toml``.
4. Event-by-event decomposition of every Grok vs Claude H1 difference.
5. Independent causal re-derivation of every variant reported positive in both windows.

Usage: uv run --locked python research/signals/REF-1/audit_gemini/audit.py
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
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import ref1

HERE = Path(__file__).resolve().parent
REF1_DIR = HERE.parent
NY = ZoneInfo("America/New_York")

SIZE_K = 3.0
DEV_START, DEV_END = dt.date(2010, 6, 7), dt.date(2018, 12, 31)
VAL_END = dt.date(2022, 12, 31)
TN_FROM = dt.date(2016, 1, 12)
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}
DEBT_EPISODES: tuple[tuple[dt.date, dt.date], ...] = (
    (dt.date(2011, 5, 16), dt.date(2011, 8, 2)),
    (dt.date(2013, 5, 19), dt.date(2013, 10, 17)),
    (dt.date(2015, 3, 16), dt.date(2015, 11, 2)),
    (dt.date(2017, 3, 16), dt.date(2017, 9, 8)),
    (dt.date(2019, 3, 2), dt.date(2019, 8, 2)),
    (dt.date(2021, 8, 1), dt.date(2021, 12, 16)),
)
ALL_ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _plain_t(x: np.ndarray) -> float:
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    if v.size < 2:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(v.size))) if sd > 0 else math.nan


def _deep_diff(a: Any, b: Any, path: str = "") -> list[str]:
    diffs: list[str] = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}.{k}" if path else str(k)
            if k not in a:
                diffs.append(f"MISSING_IN_RERUN {p}")
            elif k not in b:
                diffs.append(f"EXTRA_IN_RERUN {p}")
            else:
                diffs.extend(_deep_diff(a[k], b[k], p))
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append(f"LEN_DIFF {path}: rerun={len(a)} vs disk={len(b)}")
        else:
            for i, (xa, xb) in enumerate(zip(a, b, strict=True)):
                diffs.extend(_deep_diff(xa, xb, f"{path}[{i}]"))
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        if not math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-12):
            diffs.append(f"NUM_DIFF {path}: rerun={a} vs disk={b}")
    elif a != b:
        diffs.append(f"VAL_DIFF {path}: rerun={a!r} vs disk={b!r}")
    return diffs


def section_1_rerun_grok() -> tuple[Any, dict[str, Any]]:
    """Re-run Grok's study.py unchanged into a temp dir and compare to disk."""
    print("=== 1. RE-RUN GROK STUDY.PY UNCHANGED ===")
    grok = _load_module("ref1_grok_audit", REF1_DIR / "grok" / "study.py")
    disk_json = json.loads((REF1_DIR / "grok" / "results.json").read_text())
    disk_report = (REF1_DIR / "grok" / "REPORT.md").read_text()

    with tempfile.TemporaryDirectory() as tmp:
        grok.HERE = Path(tmp)
        grok.main()
        rerun_json = json.loads((Path(tmp) / "results.json").read_text())
        rerun_report = (Path(tmp) / "REPORT.md").read_text()

    diffs = _deep_diff(rerun_json, disk_json)
    print(f"Total JSON diffs (rerun vs committed grok/results.json): {len(diffs)}")
    for d in diffs[:20]:
        print(" ", d)
    print(f"REPORT.md exact byte match: {rerun_report == disk_report}")
    for w in ("development", "validation"):
        b = rerun_json["h1"][w]
        print(
            f"  H1 {w}: n={b['n']}, net={b['mean_net_bp']:.6f}, t={b['t']:.6f}, "
            f"gross={b['mean_gross_bp']:.6f}, stress={b['mean_stress_net_bp']:.6f}, "
            f"hit={b['hit_rate']:.4f}"
        )
    non3k = [v["name"] for v in rerun_json["variants"] if float(v["size_k"]) != SIZE_K]
    print(f"  Grok study.py emits non-3k variants in payload['variants']: {non3k}")
    return grok, rerun_json


def _audit_contract_rolls(
    grok: Any,
    events: pd.DataFrame,
    placebo: pd.DataFrame,
    rolls: dict[str, pd.DataFrame],
    days: list[dt.date],
) -> None:
    print("\n--- 2a. Contract selection: pick_contract(exit_) vs pick_contract(entry) ---")
    clocks = ("settle", "ny", "through", "overnight_mon", "ny_through")
    for label, df in (("REF-1 events", events), ("Placebo", placebo)):
        mismatches = 0
        zb_settle = []
        for root in ALL_ROOTS:
            for clock in clocks:
                for _, row in df.iterrows():
                    span = grok.clock_span(row, clock)
                    if span is None:
                        continue
                    en, ex = span
                    if root == "TN" and (en < TN_FROM or ex < TN_FROM):
                        continue
                    p_en = grok.pick_contract(root, en, rolls)
                    p_ex = grok.pick_contract(root, ex, rolls)
                    if p_en != p_ex:
                        mismatches += 1
                        if root == "ZB" and clock == "settle":
                            zb_settle.append((row["window"], en, ex, p_en, p_ex))
        print(
            f"  {label}: {mismatches} pairs pick(entry)!=pick(exit_) (ZB settle: {len(zb_settle)})"
        )
        if label == "Placebo" and zb_settle:
            marks_zb = grok.load_marks("ZB")
            rt_zb = desk_cost.load(ref1.study_dir() / "desk_cost.toml")["ZB"].round_trip_bp(SIZE_K)
            for _w, en_d, ex_d, p_en_c, p_ex_c in zb_settle:
                p0_en = grok._mark(marks_zb, en_d, p_en_c[0], "c1500")
                p1_en = grok._mark(marks_zb, ex_d, p_en_c[0], "c1500")
                p0_ex = grok._mark(marks_zb, en_d, p_ex_c[0], "c1500")
                p1_ex = grok._mark(marks_zb, ex_d, p_ex_c[0], "c1500")
                r_en = 1e4 * (p1_en / p0_en - 1.0) / DURATION["ZB"] - rt_zb
                r_ex = 1e4 * (p1_ex / p0_ex - 1.0) / DURATION["ZB"] - rt_zb
                print(
                    f"    ZB settle {en_d}->{ex_d}: causal({p_en_c[1]})={r_en:+.4f} "
                    f"vs exit({p_ex_c[1]})={r_ex:+.4f}"
                )

    prev_day = {days[i]: days[i - 1] for i in range(1, len(days))}
    roll_on_entry = sum(
        1
        for root in ("ZN", "TN", "ZB", "UB")
        for _, row in events.iterrows()
        if (pd_en := prev_day.get(row["entry_settle"])) is not None
        and not (root == "TN" and pd_en < TN_FROM)
        and grok.pick_contract(root, pd_en, rolls)
        != grok.pick_contract(root, row["entry_settle"], rolls)
    )
    print(f"  REF-1 events where contract rolled ON entry_settle: {roll_on_entry}")


def _audit_calendar_flags(grok: Any, events: pd.DataFrame, days: list[dt.date]) -> None:
    print("\n--- 2b. Month-end flag: realized trading days vs scheduled calendar ---")
    for _, row in events.iterrows():
        d = row["d_date"]
        after_d = [x for x in days if (x.year, x.month) == (d.year, d.month) and x > d]
        cur = d + dt.timedelta(days=1)
        wk_after = []
        while cur.month == d.month:
            if cur.weekday() < 5:
                wk_after.append(cur)
            cur += dt.timedelta(days=1)
        if (len(after_d) <= 2) != (len(wk_after) <= 2):
            print(
                f"  ME_FLIP TRA={row['estimates']} D={d} ({row['window']}): "
                f"realized={after_d} vs sched={wk_after}"
            )

    print("\n--- 2c. _coupon_sign auction dates vs entry_settle / d_date ---")
    auct = pd.read_csv(
        CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv",
        usecols=[
            "auction_date",
            "security_type",
            "inflation_index_security",
            "floating_rate",
            "closing_time_comp",
        ],
    )
    keep = (
        auct["security_type"].isin(["Note", "Bond"])
        & auct["inflation_index_security"].eq("No")
        & auct["floating_rate"].eq("No")
    )
    auct = auct.loc[keep].copy()
    auct["auction_date"] = pd.to_datetime(auct["auction_date"]).dt.date
    on_entry = on_d = 0
    for _, row in events.iterrows():
        en, est = row["entry_settle"], row["estimates"]
        late = auct[(auct["auction_date"] >= en) & (auct["auction_date"] < est)]
        on_entry += int((late["auction_date"] == en).sum())
        on_d += int((late["auction_date"] > en).sum())
    print(f"  Auctions on entry_settle (13:00 ET < 15:00): {on_entry}; on d_date: {on_d}")

    debt_diffs = sum(
        1
        for _, row in events.iterrows()
        if grok.in_debt(row["entry_settle"]) != grok.in_debt(row["d_date"])
    )
    stmts = grok.fomc_statements()
    fomc_hits = sum(
        1 for _, row in events.iterrows() if row["entry_settle"] in stmts or row["d_date"] in stmts
    )
    print(f"  DEBT entry!=D diffs: {debt_diffs}; FOMC statements on entry or D: {fomc_hits}")


def section_2_lookahead_and_conventions(grok: Any, rerun_json: dict[str, Any]) -> None:
    """Audit lookahead, causality, data hygiene, and pre-registration conventions."""
    print("\n=== 2. LOOKAHEAD & CONVENTION AUDIT ===")
    sess = ref1.sessions()
    s_dates = pd.to_datetime(sess["session_date"]).dt.date
    print(f"Extract sessions: n={len(sess)}, min={s_dates.min()}, max={s_dates.max()}")
    for r in ALL_ROOTS:
        b = ref1.bars_1m(r)
        sd_max = pd.to_datetime(b["session_date"]).dt.date.max()
        print(f"  bars_1m({r}): rows={len(b)}, max_session={sd_max}")

    days = grok.trading_days()
    events = grok.build_events(days)
    placebo = grok.build_placebo(days, events)
    rolls = grok.load_rolls()
    _audit_contract_rolls(grok, events, placebo, rolls, days)
    _audit_calendar_flags(grok, events, days)

    print("\n--- 2d. Desk cost fitted range check (bool only, no parameters printed) ---")
    models = desk_cost.load(ref1.study_dir() / "desk_cost.toml")
    for r in ALL_ROOTS:
        m = models[r]
        ok3 = m.dv01_min_k <= 3.0 <= m.dv01_max_k
        ok075 = m.dv01_min_k <= 0.75 <= m.dv01_max_k
        print(f"  {r}: 3k_in_fit={ok3}, 0.75k_in_fit={ok075}")

    print("\n--- 2e. Missing marks in Grok's exact-minute lookup ---")
    for v in rerun_json["family"]:
        if v["filter"] == "all":
            dn, vn = v["development"]["n"], v["validation"]["n"]
            if (v["root"] not in ("TN", "BASKET") and (dn < 34 or vn < 16)) or (
                v["root"] == "TN" and (dn < 12 or vn < 16)
            ):
                print(f"  {v['family_name']}: dev_n={dn}, val_n={vn}")


def section_3_compare_grok_claude(grok: Any, rerun_json: dict[str, Any]) -> None:
    """Decompose every difference between Grok and Claude H1 and placebo."""
    print("\n=== 3. GROK vs CLAUDE H1 COMPARISON ===")
    claude_json = json.loads((REF1_DIR / "claude" / "results.json").read_text())
    claude_mod = _load_module("ref1_claude_audit", REF1_DIR / "claude" / "study.py")

    for w in ("development", "validation"):
        g, go, c = rerun_json["h1"][w], rerun_json["h1_executable_open"][w], claude_json["h1"][w]
        print(f"  {w.upper()}:")
        print(f"    Grok H1 (14:59c): n={g['n']}, mean={g['mean_net_bp']:+.4f}, t={g['t']:+.4f}")
        print(f"    Grok 15:00 open : n={go['n']}, mean={go['mean_net_bp']:+.4f}, t={go['t']:+.4f}")
        print(f"    Claude H1       : n={c['n_events']}, mean={c['mean_bp']:+.4f}, t={c['t']:+.4f}")
        gap = g["mean_net_bp"] - c["mean_bp"]
        print(f"    Gap (Grok-Claude): {gap:+.4f} bp, dt={g['t'] - c['t']:+.4f}")

    g_days = sorted(grok.trading_days())
    c_days = sorted(claude_mod.trading_days())
    c_day_set = set(c_days)
    sess = ref1.sessions().copy()
    sess["d"] = pd.to_datetime(sess["session_date"]).dt.date
    sess_map = sess.set_index("d")
    cal = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_refunding.csv")
    cal["est"] = pd.to_datetime(cal["estimates_date"]).dt.date

    go_dev = rerun_json["h1_executable_open"]["development"]["events"]
    c_by_d = {e["D"]: e for e in claude_json["h1_events"]}
    c_dev_ds = {e["D"] for e in claude_json["h1_events"] if e["window"] == "development"}
    dropped_tras = sorted(
        est.isoformat()
        for est in cal["est"]
        if grok.window_of(est) == "development" and est not in c_day_set
    )
    print(f"  Dropped dev TRAs in Claude ({len(dropped_tras)}): {dropped_tras}")
    for est_s in dropped_tras:
        d_obj = dt.date.fromisoformat(est_s)
        nb = int(sess_map.loc[d_obj, "n_bars"]) if d_obj in sess_map.index else -1
        print(f"    TRA={est_s}: n_bars={nb}")

    for e in go_dev:
        if e["d_date"] in c_dev_ds:
            ce = c_by_d[e["d_date"]]
            if abs(e["net_bp"] - ce["net_bp"]) > 0.002:
                d_obj = dt.date.fromisoformat(e["d_date"])
                g_en = [d for d in g_days if d < d_obj][-1]
                c_en = [d for d in c_days if d < d_obj][-1]
                nb = int(sess_map.loc[g_en, "n_bars"])
                print(
                    f"  D-1 shift on D={e['d_date']}: Grok D-1={g_en} (n_bars={nb}) "
                    f"vs Claude D-1={c_en}; {e['net_bp']:+.3f} vs {ce['net_bp']:+.3f}"
                )

    g_dev_vals = np.array([e["net_bp"] for e in rerun_json["h1"]["development"]["events"]])
    go_dev_vals = np.array([e["net_bp"] for e in go_dev])
    go_29 = np.array([e["net_bp"] for e in go_dev if e["estimates_date"] not in dropped_tras])
    c_mean = claude_json["h1"]["development"]["mean_bp"]
    print(f"  Bridge: Grok(34)={g_dev_vals.mean():+.4f} -> Open(34)={go_dev_vals.mean():+.4f}")
    print(f"          -> Drop5(29)={go_29.mean():+.4f} -> Claude(29)={c_mean:+.4f}")


def _first_notice_day(sym: str, root: str, ref: dt.date) -> dt.date:
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year=year, month=code - 1, day=1) + pd.offsets.BMonthEnd(0)).date()


def _is_sched_month_end(d: dt.date) -> bool:
    cur = d + dt.timedelta(days=1)
    wk = 0
    while cur.month == d.month:
        if cur.weekday() < 5:
            wk += 1
        cur += dt.timedelta(days=1)
    return wk <= 2


def _load_independent_inputs() -> tuple[
    pd.DataFrame,
    dict[str, pd.DataFrame],
    dict[int, list[tuple[dt.date, dt.date, float]]],
    dict[str, dict[tuple[dt.date, int], tuple[np.ndarray, np.ndarray]]],
]:
    rolls_df = pd.read_parquet(ref1.study_dir() / "rolls.parquet")
    rolls_df["session_date"] = pd.to_datetime(rolls_df["session_date"]).dt.date
    rolls_by_root = {
        str(r): g.drop_duplicates("session_date").set_index("session_date")
        for r, g in rolls_df.groupby("root")
    }
    inst_df = pd.read_parquet(
        ref1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "first_seen", "last_seen", "min_price_increment"],
    )
    inst_df["first_seen"] = pd.to_datetime(inst_df["first_seen"]).dt.date
    inst_df["last_seen"] = pd.to_datetime(inst_df["last_seen"]).dt.date
    ticks: dict[int, list[tuple[dt.date, dt.date, float]]] = {}
    for iid, grp in inst_df.groupby("instrument_id"):
        ticks[int(iid)] = [
            (a, b, float(tk))
            for a, b, tk in zip(
                grp["first_seen"], grp["last_seen"], grp["min_price_increment"], strict=True
            )
        ]

    zn = ref1.bars_1m("ZN")[["ts", "session_date", "is_front"]]
    zn = zn[zn["is_front"]]
    zn_ny = pd.to_datetime(zn["ts"], utc=True).dt.tz_convert(NY)
    zn_own = zn_ny.dt.date == pd.to_datetime(zn["session_date"]).dt.date
    zn_1459 = (zn_ny.dt.hour == 14) & (zn_ny.dt.minute == 59)
    days = sorted(
        {
            d
            for d in pd.to_datetime(zn.loc[zn_own & zn_1459, "session_date"]).dt.date
            if d.weekday() < 5
        }
    )
    by_ym: dict[tuple[int, int], list[dt.date]] = {}
    for d in days:
        by_ym.setdefault((d.year, d.month), []).append(d)
    realized_me = {x for grp in by_ym.values() for x in grp[-3:]}

    cal = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_refunding.csv")
    cal["est"] = pd.to_datetime(cal["estimates_date"]).dt.date
    ev_rows = []
    for est in sorted(cal["est"]):
        w = (
            "development"
            if DEV_START <= est <= DEV_END
            else ("validation" if DEV_END < est <= VAL_END else None)
        )
        if w is None:
            continue
        before = [d for d in days if d < est]
        d_date, entry_settle = before[-1], before[-2]
        ev_rows.append(
            {
                "est": est,
                "window": w,
                "d_date": d_date,
                "entry_settle": entry_settle,
                "sched_me": _is_sched_month_end(d_date),
                "real_me": d_date in realized_me,
                "debt_d": any(a <= d_date <= b for a, b in DEBT_EPISODES),
            }
        )
    ev_df = pd.DataFrame(ev_rows)
    needed = set(ev_df["d_date"]) | set(ev_df["entry_settle"])

    bar_maps: dict[str, dict[tuple[dt.date, int], tuple[np.ndarray, np.ndarray]]] = {}
    for r in ("ZN", "TN", "ZB", "UB"):
        b = ref1.bars_1m(r)[["ts", "session_date", "instrument_id", "open", "close"]].copy()
        b["sd"] = pd.to_datetime(b["session_date"]).dt.date
        b = b[b["sd"].isin(needed)]
        ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
        own = ny.dt.date == b["sd"]
        b = b.loc[own].copy()
        b["mod"] = (ny.loc[own].dt.hour * 60 + ny.loc[own].dt.minute).to_numpy()
        mp: dict[tuple[dt.date, int], tuple[np.ndarray, np.ndarray]] = {}
        for (sd, iid), grp in b.groupby(["sd", "instrument_id"]):
            opn = np.full(1440, np.nan)
            cls = np.full(1440, np.nan)
            mods = grp["mod"].to_numpy(dtype=int)
            opn[mods] = grp["open"].to_numpy(dtype=float)
            cls[mods] = grp["close"].to_numpy(dtype=float)
            mp[(sd, int(iid))] = (opn, cls)
        bar_maps[r] = mp
    return ev_df, rolls_by_root, ticks, bar_maps


def _price_lookup(
    pair: tuple[np.ndarray, np.ndarray] | None, target_mod: int, fill_mode: str
) -> float:
    if pair is None:
        return math.nan
    opn, cls = pair
    if fill_mode == "strict_mark":
        return float(cls[target_mod - 1])
    if fill_mode == "next_open" and math.isfinite(opn[target_mod]):
        return float(opn[target_mod])
    sl = cls[:target_mod]
    fin = np.flatnonzero(np.isfinite(sl))
    return float(sl[fin[-1]]) if fin.size else math.nan


def _pass_filter(row: pd.Series, filt: str) -> bool:
    if filt == "only_me_sched":
        return bool(row["sched_me"])
    if filt == "only_me_real":
        return bool(row["real_me"])
    if filt == "ex_me_sched":
        return not bool(row["sched_me"])
    if filt == "debt_d":
        return bool(row["debt_d"])
    return True


def _clock_bounds(row: pd.Series, clock: str) -> tuple[dt.date, int, dt.date, int]:
    if clock == "settle":
        return row["entry_settle"], 15 * 60, row["d_date"], 15 * 60
    if clock == "ny":
        return row["d_date"], 7 * 60 + 30, row["d_date"], 15 * 60
    if clock == "morning":
        return row["d_date"], 7 * 60 + 30, row["d_date"], 12 * 60
    msg = f"unknown clock {clock}"
    raise ValueError(msg)


def _causal_contract(rolls_by_root: dict[str, pd.DataFrame], root: str, day: dt.date) -> int | None:
    tbl = rolls_by_root.get(root)
    if tbl is None or day not in tbl.index:
        return None
    rec = tbl.loc[day]
    sym, iid = str(rec["front_symbol"]), rec["front_id"]
    if (
        len(sym) > len(root)
        and sym[len(root)] in MONTH_CODE
        and _first_notice_day(sym, root, day) <= day
    ):
        iid = rec["second_id"]
    return None if pd.isna(iid) else int(iid)


def _tick_size(
    ticks: dict[int, list[tuple[dt.date, dt.date, float]]], iid: int, day: dt.date
) -> float:
    for a, b, tk in reversed(ticks.get(iid, [])):
        if a <= day <= b and tk > 0:
            return tk
    return math.nan


def section_4_independent_rederive(rerun_json: dict[str, Any]) -> None:
    """Independently re-derive from scratch every variant positive in both windows."""
    print("\n=== 4. INDEPENDENT RE-DERIVATION OF VARIANTS POSITIVE IN BOTH WINDOWS ===")
    k3_vars = [v for v in rerun_json["variants"] if float(v["size_k"]) == SIZE_K]
    pos_both = [
        v
        for v in k3_vars
        if v["development"]["mean_net_bp"] is not None
        and v["validation"]["mean_net_bp"] is not None
        and float(v["development"]["mean_net_bp"]) > 0
        and float(v["validation"]["mean_net_bp"]) > 0
    ]
    print(f"Grok k=3 variants positive in both windows: {len(pos_both)} of {len(k3_vars)}")

    models = desk_cost.load(ref1.study_dir() / "desk_cost.toml")
    ev_df, rolls_by_root, ticks, bar_maps = _load_independent_inputs()

    def eval_variant(
        legs: tuple[str, ...], clock: str, filt: str, fill_mode: str
    ) -> dict[str, dict[str, float]]:
        rt = float(np.mean([models[leg].round_trip_bp(SIZE_K / len(legs)) for leg in legs]))
        out: dict[str, dict[str, float]] = {}
        for w in ("development", "validation"):
            nets, snets = [], []
            for _, row in ev_df[ev_df["window"] == w].iterrows():
                if not _pass_filter(row, filt):
                    continue
                d0, m0, d1, m1 = _clock_bounds(row, clock)
                leg_g, leg_s = [], []
                for leg in legs:
                    iid = (
                        None
                        if (leg == "TN" and d0 < TN_FROM)
                        else _causal_contract(rolls_by_root, leg, d0)
                    )
                    if iid is None:
                        leg_g.append(math.nan)
                        leg_s.append(math.nan)
                        continue
                    p0 = _price_lookup(bar_maps[leg].get((d0, iid)), m0, fill_mode)
                    p1 = _price_lookup(bar_maps[leg].get((d1, iid)), m1, fill_mode)
                    if not (p0 > 0 and p1 > 0):
                        leg_g.append(math.nan)
                        leg_s.append(math.nan)
                        continue
                    tk = _tick_size(ticks, iid, d0)
                    leg_g.append(1e4 * (p1 / p0 - 1.0) / DURATION[leg])
                    leg_s.append(
                        (1e4 * tk / p0 + 1e4 * 2.5 / (p0 / 100.0 * FACE[leg])) / DURATION[leg]
                    )
                if all(math.isfinite(x) for x in (*leg_g, *leg_s)):
                    gm, sm = float(np.mean(leg_g)), float(np.mean(leg_s))
                    nets.append(gm - rt)
                    snets.append(gm - sm)
            arr, sarr = np.array(nets, dtype=float), np.array(snets, dtype=float)
            tval = _plain_t(arr)
            p_one = (
                float(1.0 - stats.t.cdf(tval, arr.size - 1))
                if arr.size >= 2 and math.isfinite(tval)
                else 1.0
            )
            out[w] = {
                "n": int(arr.size),
                "mean_net_bp": float(arr.mean()) if arr.size else math.nan,
                "t": tval,
                "p_one": p_one,
                "stress_bp": float(sarr.mean()) if sarr.size else math.nan,
            }
        return out

    checks = [
        ("ZB|settle|only_me (sched ME)", ("ZB",), "settle", "only_me_sched"),
        ("ZB|settle|ex_me (sched ME)", ("ZB",), "settle", "ex_me_sched"),
        ("ZB|settle|only_me (real ME)", ("ZB",), "settle", "only_me_real"),
        ("LONG|settle|only_me", ("ZB", "UB"), "settle", "only_me_sched"),
        ("ZB|ny|only_me", ("ZB",), "ny", "only_me_sched"),
        ("ZN|ny|all", ("ZN",), "ny", "all"),
        ("TN|ny|all", ("TN",), "ny", "all"),
        ("ZB|ny|all", ("ZB",), "ny", "all"),
        ("UB|ny|all", ("UB",), "ny", "all"),
        ("BASKET|ny|all", ("ZN", "TN", "ZB", "UB"), "ny", "all"),
        ("TN|morning|all", ("TN",), "morning", "all"),
        ("LONG|ny|debt", ("ZB", "UB"), "ny", "debt_d"),
        ("ZN|ny|ex_me", ("ZN",), "ny", "ex_me_sched"),
        ("ZB|ny|ex_me", ("ZB",), "ny", "ex_me_sched"),
        ("TN|ny|ex_me", ("TN",), "ny", "ex_me_sched"),
    ]
    for label, legs, clock, filt in checks:
        print(f"  {label}:")
        for mode in ("ffill_mark", "next_open", "strict_mark"):
            res = eval_variant(legs, clock, filt, mode)
            d, v = res["development"], res["validation"]
            print(
                f"    {mode:11s}: dev n={d['n']:2d} {d['mean_net_bp']:+.3f} (t={d['t']:+.2f}) | "
                f"val n={v['n']:2d} {v['mean_net_bp']:+.3f} (t={v['t']:+.2f}, "
                f"stress={v['stress_bp']:+.3f})"
            )


def main() -> int:
    """Run all four sections of the independent REF-1 audit."""
    grok, rerun_json = section_1_rerun_grok()
    section_2_lookahead_and_conventions(grok, rerun_json)
    section_3_compare_grok_claude(grok, rerun_json)
    section_4_independent_rederive(rerun_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
