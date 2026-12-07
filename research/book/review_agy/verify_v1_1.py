"""Re-audit verification script for BOOK sleeve ledger v1.1.

Recomputes every sleeve statistic, correlation matrix, admission decision, book metric,
sensitivity book, and counterfactual cited in ``RESPONSE.md``, ``BOOK_2026-12-07.md`` section 7b,
and ``research/book/ledger.{json,md}`` directly from the rebuilt local parquet streams.
Prints aggregates, counts, dates, and max discrepancies only — never daily P&L series or costs.
"""

import json
import math
import os
import tomllib
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.book.build import (
    build_book,
    calendar_windows,
    ledoit_wolf,
    shrunk_correlation,
)
from ustalpha.book.ledger import (
    ADMISSION_WINDOWS,
    DEVELOPMENT,
    HOLDOUT_SPENT,
    RUN_HOLDOUTS,
    VALIDATION,
    Candidate,
    HoldoutEvidence,
    SleeveStats,
    admit,
    correlations,
    sleeve_stats,
    window_set,
    year_share,
)
from ustalpha.combo.panel import cme_sessions

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = Path(os.environ.get("USTALPHA_DATA_DIR", str(REPO_ROOT / "data")))
BOOK_DIR = DATA_ROOT / "book" / "v1"
LEDGER_JSON = REPO_ROOT / "research" / "book" / "ledger.json"
HOLDOUTS_TOML = REPO_ROOT / "configs" / "holdouts.toml"
SIGNALS_DIR = REPO_ROOT / "research" / "signals"

BOOK_FIRST = date(2010, 6, 7)
BOOK_SPLIT = date(2019, 1, 1)
BOOK_LAST = date(2022, 12, 31)
USD_PER_BP = 3000.0


def _to_date(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series).dt.date


def _check_close(a: float | None, b: float | None, tol: float = 1e-4) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return (a is None and math.isnan(b)) or (b is None and math.isnan(a))  # type: ignore[arg-type]
    if math.isnan(a) and math.isnan(b):
        return True
    return abs(a - b) <= tol


def main() -> None:  # noqa: PLR0912, PLR0915
    """Run full v1.1 reconciliation and counterfactual checks."""
    ledger = json.loads(LEDGER_JSON.read_text())
    config = tomllib.loads(HOLDOUTS_TOML.read_text())

    daily = pd.read_parquet(BOOK_DIR / "daily_streams.parquet")
    adm_stream = pd.read_parquet(BOOK_DIR / "admission_streams.parquet")
    corr_pq = pd.read_parquet(BOOK_DIR / "correlation.parquet").set_index("sleeve")
    book_daily = pd.read_parquet(BOOK_DIR / "book_daily.parquet")
    panel = pd.read_parquet(DATA_ROOT / "combo1" / "daily_pnl.parquet")

    daily = daily.assign(session_date=_to_date(daily["session_date"]))
    adm_stream = adm_stream.assign(session_date=_to_date(adm_stream["session_date"]))
    panel = panel.assign(session_date=_to_date(panel["session_date"]))

    print("=== 1. INVENTORY & COUNTS ===")
    sleeves_meta = {s["sleeve"]: s for s in ledger["sleeves"]}
    print(
        f"ledger counts: built={ledger['counts']['built']}, "
        f"skipped={ledger['counts']['skipped']}, admitted={ledger['counts']['admitted']}"
    )
    print(
        f"daily_streams sleeves={daily['sleeve'].nunique()}, "
        f"admission_streams sleeves={adm_stream['sleeve'].nunique()}, "
        f"corr shape={corr_pq.shape}"
    )

    # 2. Forbidden-window leak check across both daily_streams and admission_streams
    print("\n=== 2. FORBIDDEN WINDOW & COVERAGE CHECKS ===")
    leaks_daily = 0
    leaks_adm = 0
    for name, meta in sleeves_meta.items():
        wkey = meta["window_key"]
        ws = window_set(wkey, config[wkey], holdout_run=wkey in RUN_HOLDOUTS)
        for label, frame in (("daily", daily), ("adm", adm_stream)):
            sub = frame.loc[frame["sleeve"].eq(name)]
            days = sub["session_date"]
            for a, b in ws.forbidden:
                bad = int(((days >= a) & (days <= b)).sum())
                if bad:
                    if label == "daily":
                        leaks_daily += bad
                    else:
                        leaks_adm += bad
                    print(f"LEAK {label} {name}: {bad} rows in {a}..{b}")
    print(f"Forbidden-window leaks: daily={leaks_daily}, admission={leaks_adm}")

    # Check coverage starts vs declared development[0]
    sessions = cme_sessions()
    late_starts: list[tuple[str, date, date, int]] = []
    for name, meta in sleeves_meta.items():
        wkey = meta["window_key"]
        ws = window_set(wkey, config[wkey], holdout_run=wkey in RUN_HOLDOUTS)
        dev_sessions = sessions[(sessions >= ws.development[0]) & (sessions <= ws.development[1])]
        sub_dev = daily.loc[daily["sleeve"].eq(name) & daily["window"].eq(DEVELOPMENT)]
        first_d = sub_dev["session_date"].min()
        missing = len(dev_sessions) - len(sub_dev)
        if first_d != dev_sessions[0] or missing != 0:
            late_starts.append((name, dev_sessions[0], first_d, missing))
    print(
        "Sleeves with dev coverage != full declared dev sessions "
        "(name, decl_start, actual_start, missing_count):"
    )
    for row in late_starts:
        print(f"  {row[0]:16s} decl={row[1]} actual={row[2]} missing={row[3]}")

    # Check EOM-1 vs EOM-1 ZF missing dates specifically
    eom_zn = daily.loc[daily["sleeve"].eq("EOM-1")]
    eom_zf = daily.loc[daily["sleeve"].eq("EOM-1 ZF")]
    for w in (DEVELOPMENT, VALIDATION, HOLDOUT_SPENT):
        s_zn = set(eom_zn.loc[eom_zn["window"].eq(w), "session_date"])
        s_zf = set(eom_zf.loc[eom_zf["window"].eq(w), "session_date"])
        diff_only_zf = sorted(s_zf - s_zn)
        diff_only_zn = sorted(s_zn - s_zf)
        print(f"EOM-1 vs EOM-1 ZF [{w}]: only_ZF={diff_only_zf}, only_ZN={diff_only_zn}")

    # 3. Recompute all 53 sleeve stats from admission_streams vs ledger.json
    print("\n=== 3. RECOMPUTE 53 SLEEVE STATS (ADMISSION VIEW) ===")
    max_stat_diff = 0.0
    stat_mismatches = 0
    recomp_stats: dict[str, dict[str, SleeveStats]] = {}
    recomp_pooled_ys: dict[str, float] = {}
    for name, meta in sleeves_meta.items():
        sub = adm_stream.loc[adm_stream["sleeve"].eq(name)].set_index("session_date")
        recomp_stats[name] = {}
        for w in (DEVELOPMENT, VALIDATION, HOLDOUT_SPENT):
            wsub = sub.loc[sub["window"].eq(w)]
            if wsub.empty:
                continue
            st = sleeve_stats(wsub)
            recomp_stats[name][w] = st
            ref = meta["stats"].get(w)
            if ref is None:
                stat_mismatches += 1
                print(f"MISSING stats window {name} {w}")
                continue
            for field_name in SleeveStats.__slots__:
                val = getattr(st, field_name)
                rval = ref[field_name]
                if isinstance(val, float):
                    if not _check_close(val, rval, tol=1.5e-6):
                        stat_mismatches += 1
                        print(f"MISMATCH {name} {w}.{field_name}: got={val} ref={rval}")
                    elif rval is not None and math.isfinite(val):
                        max_stat_diff = max(max_stat_diff, abs(val - rval))
                elif val != rval:
                    stat_mismatches += 1
                    print(f"MISMATCH {name} {w}.{field_name}: got={val} ref={rval}")
        pooled = sub.loc[sub["window"].isin(ADMISSION_WINDOWS), "net_bp"]
        pys = year_share(pooled)[0]
        recomp_pooled_ys[name] = pys
        if not _check_close(pys, meta["pooled_year_share"], tol=1e-4):
            stat_mismatches += 1
            print(f"MISMATCH {name} pooled_year_share: got={pys} ref={meta['pooled_year_share']}")
    print(f"53-sleeve stats mismatches={stat_mismatches}, max_float_diff={max_stat_diff:.2e}")

    # Check how many sleeves differ between daily_streams and admission_streams (F7)
    moved_sleeves: list[tuple[str, int, int, float, float]] = []
    for name in sleeves_meta:
        d_book = daily.loc[daily["sleeve"].eq(name)].set_index("session_date")
        d_adm = adm_stream.loc[adm_stream["sleeve"].eq(name)].set_index("session_date")
        b_dev = d_book.loc[d_book["window"].eq(DEVELOPMENT), "net_bp"].sum()
        a_dev = d_adm.loc[d_adm["window"].eq(DEVELOPMENT), "net_bp"].sum()
        b_val = d_book.loc[d_book["window"].eq(VALIDATION), "net_bp"].sum()
        a_val = d_adm.loc[d_adm["window"].eq(VALIDATION), "net_bp"].sum()
        n_b_dev = int(d_book.loc[d_book["window"].eq(DEVELOPMENT), "n_trades"].sum())
        n_a_dev = int(d_adm.loc[d_adm["window"].eq(DEVELOPMENT), "n_trades"].sum())
        if abs(b_dev - a_dev) > 1e-12 or abs(b_val - a_val) > 1e-12 or n_b_dev != n_a_dev:
            moved_sleeves.append(
                (name, n_a_dev - n_b_dev, len(d_adm) - len(d_book), a_dev - b_dev, a_val - b_val)
            )
    print(f"\nF7 moved sleeves (admission != book): count={len(moved_sleeves)}")
    for row in moved_sleeves:
        print(
            f"  {row[0]:14s} d_dev_trades={row[1]:+d} d_rows={row[2]:+d} "
            f"d_dev_sum={row[3]:+8.3f} d_val_sum={row[4]:+8.3f}"
        )

    # 4. Recompute 53x53 correlation matrix from daily_streams
    print("\n=== 4. CORRELATION MATRIX & ADMISSION RECOMPUTATION ===")
    net = daily.loc[daily["window"].isin(ADMISSION_WINDOWS)].pivot_table(
        index="session_date", columns="sleeve", values="net_bp", aggfunc="first", dropna=False
    )
    active = daily.loc[daily["window"].isin(ADMISSION_WINDOWS)].pivot_table(
        index="session_date", columns="sleeve", values="active", aggfunc="first", dropna=False
    )
    recomp_corr = correlations(net, min_obs=250)
    corr_aligned = corr_pq.loc[recomp_corr.index, recomp_corr.columns]
    corr_diff = float(np.nanmax(np.abs(recomp_corr.to_numpy() - corr_aligned.to_numpy())))
    print(f"53x53 correlation max abs diff vs correlation.parquet: {corr_diff:.2e}")

    # Recompute admit()
    cands = []
    for name, meta in sleeves_meta.items():
        h_raw = meta["holdout_run"]
        h = (
            HoldoutEvidence(
                status=h_raw["status"],
                nw_t=h_raw["nw_t"],
                verdict=h_raw["verdict"],
                source=h_raw["source"],
                note=h_raw["note"],
            )
            if h_raw is not None
            else None
        )
        cands.append(
            Candidate(
                name=name,
                development=recomp_stats[name][DEVELOPMENT],
                validation=recomp_stats[name][VALIDATION],
                pooled_year_share=recomp_pooled_ys[name],
                mechanism=meta["mechanism"] is not None,
                preregistered=bool(meta["preregistered"]),
                holdout=h,
                contains=tuple(meta["contains"]),
            )
        )
    admissions = admit(cands, recomp_corr)
    adm_mismatches = 0
    for a in admissions:
        ref = sleeves_meta[a.name]["admission"]
        if (
            a.order != ref["order"]
            or a.admitted != ref["admitted"]
            or list(a.failed) != ref["failed"]
            or a.corr_partner != ref["corr_partner"]
            or not _check_close(a.max_corr_with_admitted, ref["max_corr_with_admitted"], tol=1e-4)
        ):
            adm_mismatches += 1
            print(f"ADMIT MISMATCH {a.name}: got={a} ref={ref}")
    admitted = [a.name for a in admissions if a.admitted]
    print(f"Admitted={admitted}, admission mismatches across 53 sleeves={adm_mismatches}")

    # 5. Recompute Book v1.1 (EOM-1 alone) and check book_daily.parquet
    print("\n=== 5. BOOK v1.1 & BOOK_DAILY RECONCILIATION ===")
    book_windows = calendar_windows(BOOK_FIRST, BOOK_SPLIT, BOOK_LAST)
    dev_span = book_windows[DEVELOPMENT]
    sd_dev = pd.Series(
        {
            n: float(
                daily.loc[daily["sleeve"].eq(n) & daily["window"].eq(DEVELOPMENT), "net_bp"].std(
                    ddof=1
                )
            )
            for n in admitted
        }
    )
    sd_pooled = pd.Series({n: float(net[n].dropna().std(ddof=1)) for n in admitted})
    b_dev = build_book(net.loc[:, admitted], sd_dev, book_windows, corr_span=dev_span)
    b_fwd = build_book(net.loc[:, admitted], sd_pooled, book_windows)
    bd_idx = pd.Index(_to_date(pd.Series(book_daily.index)))
    bd_series = pd.Series(book_daily["book_net_bp"].to_numpy(dtype=float), index=bd_idx)
    pnl_diff = float(
        np.max(np.abs(b_dev.pnl.to_numpy() - bd_series.loc[b_dev.pnl.index].to_numpy()))
    )
    print(f"book_daily.parquet exact diff={pnl_diff:.2e}, sessions={len(b_dev.pnl)}")
    for w in (DEVELOPMENT, VALIDATION):
        st = b_dev.stats[w]
        st_all = b_dev.stats_all_covered[w]
        st_f = b_fwd.stats[w]
        print(
            f"  {w:11s}: sess={st.sessions} mean={st.mean_bp:+.6f} sd={st.sd_bp:.6f} "
            f"SR={st.sharpe:+.4f} NW_t={st.nw_t:+.4f} worst={st.worst_day_bp:.4f} "
            f"(all_cov_equal={st == st_all}, fwd_equal={st == st_f})"
        )
        per_unit = st.mean_bp * USD_PER_BP
        units = 5000.0 / per_unit
        alloc = units * USD_PER_BP
        print(
            f"    USD 5k: per_unit={per_unit:.2f}, units={units:.4f}, "
            f"alloc_dv01={alloc:.2f}, daily_sd={st.sd_bp * alloc:.2f}"
        )

    # 6. Counterfactuals from RESPONSE.md and BOOK section 7b
    print("\n=== 6. COUNTERFACTUALS & RESPONSE.MD CROSS-CHECK ===")

    def _run_pair(label: str, pair: list[str]) -> None:
        sd_d = pd.Series(
            {
                n: float(
                    daily.loc[
                        daily["sleeve"].eq(n) & daily["window"].eq(DEVELOPMENT), "net_bp"
                    ].std(ddof=1)
                )
                for n in pair
            }
        )
        sd_p = pd.Series({n: float(net[n].dropna().std(ddof=1)) for n in pair})
        bk_d = build_book(net.loc[:, pair], sd_d, book_windows, corr_span=dev_span)
        bk_p = build_book(net.loc[:, pair], sd_p, book_windows)
        print(f"Pair {label} ({pair}):")
        print(
            f"  dev-sd weights={bk_d.weights.weights.round(4).to_dict()}, "
            f"S-S shrink(dev)={bk_d.shrinkage:.4f} on {bk_d.shared_sessions} sess"
        )
        st_ud, st_uv = bk_d.stats[DEVELOPMENT], bk_d.stats[VALIDATION]
        st_ad, st_av = bk_d.stats_all_covered[DEVELOPMENT], bk_d.stats_all_covered[VALIDATION]
        print(
            f"    union:       dev SR={st_ud.sharpe:+.4f} (t {st_ud.nw_t:+.2f}), "
            f"val SR={st_uv.sharpe:+.4f} (t {st_uv.nw_t:+.2f}, n={st_uv.sessions})"
        )
        print(
            f"    all_covered: dev SR={st_ad.sharpe:+.4f} (n={st_ad.sessions}), "
            f"val SR={st_av.sharpe:+.4f} (n={st_av.sessions})"
        )
        print(
            f"  pooled-sd weights={bk_p.weights.weights.round(4).to_dict()}, "
            f"S-S shrink(all)={bk_p.shrinkage:.4f} on {bk_p.shared_sessions} sess"
        )
        print(
            f"    union:       dev SR={bk_p.stats[DEVELOPMENT].sharpe:+.4f}, "
            f"val SR={bk_p.stats[VALIDATION].sharpe:+.4f}"
        )

    _run_pair("old pair (EOM-1 ZF + OPS-1 H1)", ["EOM-1 ZF", "OPS-1 H1"])
    _run_pair("complement pair (EOM-1 ZF + OPS-1 H1 ex-R1)", ["EOM-1 ZF", "OPS-1 H1 ex-R1"])
    _run_pair("prereg pair (EOM-1 + OPS-1 H1)", ["EOM-1", "OPS-1 H1"])
    _run_pair("AUC-1 sensitivity (EOM-1 + AUC-1)", ["EOM-1", "AUC-1"])

    # Four-sleeve S-S vs LW test from RESPONSE.md F4
    four = ["EOM-1", "SUP-1 H1", "EOM-1 ZF", "FOMC-1 H1"]
    rows4 = net.loc[:, four].dropna()
    z4 = ((rows4 - rows4.mean()) / rows4.std(ddof=0)).to_numpy(dtype=float)
    cov_lw4, shrink_lw4 = ledoit_wolf(z4)
    sc4 = np.sqrt(np.diag(cov_lw4))
    corr_lw4 = pd.DataFrame(cov_lw4 / np.outer(sc4, sc4), index=four, columns=four)
    corr_ss4, shrink_ss4, n4 = shrunk_correlation(net.loc[:, four])
    raw4 = rows4.corr()
    print(
        f"\nF4 four-sleeve test (n={n4}): LW shrink={shrink_lw4:.4f}, S-S shrink={shrink_ss4:.4f}"
    )
    print(
        f"  EOM-1 vs SUP-1 H1: raw={raw4.loc['EOM-1', 'SUP-1 H1']:.4f}, "
        f"LW={corr_lw4.loc['EOM-1', 'SUP-1 H1']:.4f}, S-S={corr_ss4.loc['EOM-1', 'SUP-1 H1']:.4f}"
    )

    # Check both-active correlation for EOM-1 vs AUC-1 and EOM-1 ZF vs OPS-1 H1
    for a, b in (("EOM-1", "AUC-1"), ("EOM-1 ZF", "OPS-1 H1")):
        m = active[a].fillna(False).astype(bool) & active[b].fillna(False).astype(bool)
        sub_ab = net.loc[m, [a, b]]
        std_a = float(sub_ab[a].std(ddof=1))
        std_b = float(sub_ab[b].std(ddof=1))
        c_ba = float(sub_ab.corr().iloc[0, 1])
        print(
            f"Both-active {a} vs {b}: n={int(m.sum())}, corr={c_ba}, "
            f"sd_a={std_a:.6f}, sd_b={std_b:.6f}, all_shared_corr={recomp_corr.loc[a, b]:+.4f}"
        )

    # 7. Check combo1 panel vs daily_streams for all 7 panel sleeves
    print("\n=== 7. COMBO1 PANEL RECONCILIATION ===")
    panel_rules = ["FOMC-1 H1", "EOM-1", "OFI-1b", "AUC-1", "GK-112C", "SEAS-1b", "SEAS-2c"]
    for rule in panel_rules:
        p_sub = panel.loc[panel["rule"].eq(rule) & panel["desk_net_bp"].notna()].set_index(
            "session_date"
        )
        d_sub = daily.loc[daily["sleeve"].eq(rule)].set_index("session_date")
        common = p_sub.index.intersection(d_sub.index)
        diff = float(
            np.max(
                np.abs(
                    p_sub.loc[common, "desk_net_bp"].to_numpy()
                    - d_sub.loc[common, "net_bp"].to_numpy()
                )
            )
        )
        print(f"  {rule:12s}: daily_rows={len(d_sub)}, common={len(common)}, max_diff={diff:.2e}")

    # 8. Check sensitivity without_holdout_check and auc1_treated_as_unspent
    no_h = [
        a.name for a in admit([replace(c, holdout=None) for c in cands], recomp_corr) if a.admitted
    ]
    auc_open = [
        a.name
        for a in admit(
            [replace(c, holdout=None) if c.name == "AUC-1" else c for c in cands], recomp_corr
        )
        if a.admitted
    ]
    print(f"\nSensitivity recomputed: without_holdout={no_h}, auc1_open={auc_open}")
    sens = ledger["book_v1"]["admission_sensitivity"]
    print(
        f"Ledger JSON sensitivity: without_holdout={sens['without_holdout_check']}, "
        f"auc1_open={sens['auc1_treated_as_unspent']}"
    )


if __name__ == "__main__":
    main()
