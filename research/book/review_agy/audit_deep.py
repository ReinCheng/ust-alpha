"""Deep-dive audit checks for the BOOK v1 sleeve ledger.

Checks EOM-1 ZF reconciliation, SUP-1 H1 correlation, OPS-1 H1 multi-pair concurrent DV01,
OPS-1 H1 ex-R1 (non-UB) decomposition, start-date truncation, correlation audit, top-5%
volatility-day correlation, and OPS-1 holdout aggregate stats.

Never prints or writes desk costs, raw prices, or daily P&L series (aggregates only).
"""

import json
import math
import os
import tomllib
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.book.build import book_stats, build_book, calendar_windows
from ustalpha.book.ledger import (
    ADMISSION_WINDOWS,
    DEVELOPMENT,
    VALIDATION,
    nw_lag,
    nw_t,
    sleeve_stats,
    year_share,
)
from ustalpha.combo.panel import cme_sessions

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("USTALPHA_DATA_DIR", str(REPO_ROOT / "data")))
BOOK_DIR = DATA_DIR / "book" / "v1"
SIGNALS = REPO_ROOT / "research" / "signals"
HOLDOUTS = tomllib.loads((REPO_ROOT / "configs" / "holdouts.toml").read_text())


def _dates(s: pd.Series[Any]) -> pd.Series[Any]:
    return pd.to_datetime(s).dt.date


def check_eom1_reconciliation(streams: pd.DataFrame) -> None:
    """Verify EOM-1 ZF Codex-vs-Grok reconciliation bug and daily-vs-monthly stats."""
    print("=== 1. EOM-1 ZF RECONCILIATION CHECK ===")
    codex_r2 = json.loads((SIGNALS / "EOM-1/codex/results.json").read_text())["round2_refinement"]
    grok_r2 = json.loads((SIGNALS / "EOM-1/grok/results.json").read_text())["round2_refinement"]
    eom_desk = json.loads((SIGNALS / "EOM-1/desk_cost_decision.json").read_text())["refinement_ZF"]
    print(f"Codex round2_refinement root: {codex_r2['spec']['root']}")
    print(
        f"  Codex dev={codex_r2['development']['mean_net_bp']:.6f}, "
        f"val={codex_r2['validation']['mean_net_bp']:.6f}"
    )
    print(
        f"Grok round2_refinement ({grok_r2['name']}): "
        f"dev={grok_r2['development']['mean_net_bp']:.6f}, "
        f"val={grok_r2['validation']['mean_net_bp']:.6f}"
    )
    eom_zf = streams.loc[streams["sleeve"].eq("EOM-1 ZF")].set_index("session_date").sort_index()
    for w, w_pub in (
        (DEVELOPMENT, "development"),
        (VALIDATION, "validation"),
        ("holdout_spent", "holdout"),
    ):
        sub = eom_zf.loc[eom_zf["window"].eq(w)]
        exits = sub.loc[sub["n_trades"] > 0, "net_bp"]
        pub_m = float(eom_desk[w_pub]["net"]["mean"])
        pub_t = float(eom_desk[w_pub]["net"]["nw_t"])
        mo_sr = float(exits.mean() / exits.std(ddof=1) * math.sqrt(12))
        dy_sr = float(sub["net_bp"].mean() / sub["net_bp"].std(ddof=1) * math.sqrt(252))
        print(
            f"  [{w:13s}] exits={len(exits)}, mean_exit={exits.mean():.6f} "
            f"(pub {pub_m:.6f}, diff={abs(exits.mean() - pub_m):.2e}), "
            f"mo_t={nw_t(exits):.4f} (pub {pub_t:.4f}), dy_t={nw_t(sub['net_bp']):.4f} "
            f"(lag {nw_lag(len(sub))}), mo_SR={mo_sr:.4f}, dy_SR={dy_sr:.4f}"
        )


def check_sup1_and_ops1_legs(streams: pd.DataFrame, net_w: pd.DataFrame) -> None:
    """Check SUP-1 vs EOM-1 correlation, OPS-1 multi-pair legs, and OPS-1 H1 ex-R1."""
    print("\n=== 2. SUP-1 H1 VS EOM-1 ZF CORRELATION CHECK ===")
    adm = streams.loc[streams["window"].isin(ADMISSION_WINDOWS)]
    tr_w = adm.pivot_table(
        index="session_date", columns="sleeve", values="n_trades", aggfunc="first"
    )
    for target in ("EOM-1 ZF", "EOM-1"):
        pair_df = net_w[["SUP-1 H1", target]].dropna()
        tr_df = tr_w[["SUP-1 H1", target]].reindex(pair_df.index).fillna(0)
        both = (tr_df["SUP-1 H1"] > 0) & (tr_df[target] > 0)
        r_all = float(pair_df.corr().iloc[0, 1])
        r_both = float(pair_df.loc[both].corr().iloc[0, 1])
        r_dev = float(pair_df.loc[pair_df.index <= date(2018, 12, 31)].corr().iloc[0, 1])
        r_val = float(pair_df.loc[pair_df.index >= date(2019, 1, 1)].corr().iloc[0, 1])
        print(
            f"  SUP-1 H1 vs {target}: all={r_all:+.4f} (dev={r_dev:+.4f}, val={r_val:+.4f}), "
            f"both-exit(n={int(both.sum())})={r_both:+.4f}"
        )

    print("\n=== 3. OPS-1 H1 MULTI-PAIR CONCURRENT LEG DV01 ===")
    ops_r1 = json.loads((SIGNALS / "OPS-1/claude/results.json").read_text())
    pairs_df = pd.DataFrame(ops_r1["pairs_table"])
    pairs_df = pairs_df.loc[pairs_df["gross_bp"].notna()]
    for w in ADMISSION_WINDOWS:
        sub = pairs_df.loc[pairs_df["window"].eq(w)]
        gross_l, net_l, max_r = [], [], []
        for _, grp in sub.groupby("date"):
            leg_sum: Counter[str] = Counter()
            g_cnt = 0
            for r in grp.itertuples(index=False):
                d = int(r.direction)
                leg_sum[str(r.f)] += d
                leg_sum[str(r.g)] -= d
                g_cnt += 2
            gross_l.append(g_cnt)
            net_l.append(sum(abs(v) for v in leg_sum.values()))
            max_r.append(max(abs(v) for v in leg_sum.values()))
        print(
            f"  [{w:11s}] days={len(gross_l)}, gross_legs mean={np.mean(gross_l):.2f} "
            f"max={max(gross_l)} (${max(gross_l) * 3000:,}); "
            f"net_legs mean={np.mean(net_l):.2f} max={max(net_l)}; max_single_root={max(max_r)}"
        )

    print("\n=== 3b. OPS-1 H1 WITHOUT REJECTED R1 (UB) PAIRS ===")
    h1 = streams.loc[streams["sleeve"].eq("OPS-1 H1")].set_index("session_date").sort_index()
    r1 = streams.loc[streams["sleeve"].eq("OPS-1 R1")].set_index("session_date").sort_index()
    ex_r1 = h1.assign(
        net_bp=h1["net_bp"] - r1["net_bp"].reindex(h1.index, fill_value=0.0),
        n_trades=h1["n_trades"] - r1["n_trades"].reindex(h1.index, fill_value=0),
    )
    for w in ADMISSION_WINDOWS:
        s_ex = sleeve_stats(ex_r1.loc[ex_r1["window"].eq(w)])
        r1_sum = float(r1.loc[r1["window"].eq(w), "net_bp"].sum())
        h1_sum = float(h1.loc[h1["window"].eq(w), "net_bp"].sum())
        print(
            f"  [{w:11s}] R1 share={r1_sum / h1_sum:.1%} | H1 ex-R1: tr={s_ex.trades}, "
            f"mean={s_ex.mean_bp:+.5f}, SR={s_ex.sharpe:+.3f}, nw_t={s_ex.nw_t:+.3f}, "
            f"ex5={s_ex.mean_ex_best5_bp:+.5f}"
        )
    pys, top_yr = year_share(ex_r1.loc[ex_r1["window"].isin(ADMISSION_WINDOWS), "net_bp"])
    print(f"  H1 ex-R1 pooled year_share: {pys:.4f} ({top_yr})")
    net_ex = net_w[["EOM-1 ZF", "OPS-1 H1"]].copy()
    net_ex["OPS-1 H1"] = ex_r1.loc[ex_r1["window"].isin(ADMISSION_WINDOWS), "net_bp"].reindex(
        net_ex.index
    )
    bw = calendar_windows(date(2010, 6, 7), date(2019, 1, 1), date(2022, 12, 31))
    sd_ex = pd.Series({n: float(net_ex[n].dropna().std(ddof=1)) for n in ("EOM-1 ZF", "OPS-1 H1")})
    b_ex = build_book(net_ex, sd_ex, bw)
    print(
        f"  Book with H1 ex-R1: dev SR={b_ex.stats['development'].sharpe:+.3f} "
        f"(t={b_ex.stats['development'].nw_t:+.2f}), "
        f"val SR={b_ex.stats['validation'].sharpe:+.3f} (t={b_ex.stats['validation'].nw_t:+.2f})"
    )


def check_coverage_and_leaks(
    ledger: dict[str, Any], streams: pd.DataFrame, net_w: pd.DataFrame
) -> None:
    """Check dev coverage mismatch, truncation, forbidden-window leaks, and stress corr."""
    print("\n=== 4. BOOK DEV COVERAGE MISMATCH (2010-06-25..2010-08-15) ===")
    bw = calendar_windows(date(2010, 6, 7), date(2019, 1, 1), date(2022, 12, 31))
    admitted = ["EOM-1 ZF", "OPS-1 H1"]
    wide_adm = net_w[admitted]
    sd_pooled = pd.Series({n: float(net_w[n].dropna().std(ddof=1)) for n in admitted})
    book = build_book(wide_adm, sd_pooled, bw)
    dev_pnl = book.pnl.loc[book.pnl.index <= date(2018, 12, 31)]
    early = dev_pnl.loc[dev_pnl.index < date(2010, 8, 16)]
    st_both = book_stats(dev_pnl.loc[dev_pnl.index >= date(2010, 8, 16)])
    print(
        f"  Early 2010 (EOM-1 ZF only): n={len(early)}, "
        f"sum={early.sum():+.4f} ({early.sum() / dev_pnl.sum():.1%} of dev net)"
    )
    print(
        f"  Dev full (n={len(dev_pnl)}): mean={dev_pnl.mean():.6f}, "
        f"SR={book.stats['development'].sharpe:.4f}, t={book.stats['development'].nw_t:.4f}"
    )
    print(
        f"  Dev both-covered (n={st_both.sessions}): mean={st_both.mean_bp:.6f}, "
        f"SR={st_both.sharpe:.4f}, t={st_both.nw_t:.4f}"
    )

    print("\n=== 5. START-DATE TRUNCATION & FORBIDDEN-WINDOW AUDIT ===")
    sessions = cme_sessions()
    trunc_n = 0
    leaks = 0
    for row in ledger["sleeves"]:
        name, wk = row["sleeve"], row["window_key"]
        sec = HOLDOUTS[wk]
        dev_a, dev_b = (date.fromisoformat(x) for x in sec["development"])
        val_a, val_b = (date.fromisoformat(x) for x in sec["validation"])
        d = streams.loc[streams["sleeve"].eq(name)].set_index("session_date").sort_index()
        exp_dev = int(((sessions >= dev_a) & (sessions <= dev_b)).sum())
        exp_val = int(((sessions >= val_a) & (sessions <= val_b)).sum())
        if len(d.loc[d["window"].eq(DEVELOPMENT)]) != exp_dev or (
            len(d.loc[d["window"].eq(VALIDATION)]) != exp_val
        ):
            trunc_n += 1
        adm_dates = d.loc[d["window"].isin(ADMISSION_WINDOWS)].index
        for k, v in sec.items():
            if k in ADMISSION_WINDOWS or not isinstance(v, list):
                continue
            a, b = date.fromisoformat(v[0]), date.fromisoformat(v[1])
            leaks += int(((adm_dates >= a) & (adm_dates <= b)).sum())
    print(f"  Sleeves differing from full CME window calendar: {trunc_n}/51")
    print(f"  Total forbidden-window leaks in admission streams: {leaks}")


def check_corr_and_holdout(
    ledger: dict[str, Any], corr_pq: pd.DataFrame, net_w: pd.DataFrame
) -> None:
    """Audit high-correlation pairs, top-5% vol days, and OPS-1 holdout aggregates."""
    print("\n=== 6. CORRELATION & TOP-5% VOL-DAY AUDIT ===")
    for row in ledger["sleeves"]:
        a = row["admission"]
        if (
            a["max_corr_with_admitted"] is not None
            and a["max_corr_with_admitted"] >= 0.30
            and not any("corr" in f for f in a["failed"])
        ):
            print(f"  Suppressed corr failure: {row['sleeve']} ({a['max_corr_with_admitted']})")

    cols = sorted(corr_pq.columns)
    high = [
        (a, b, round(float(corr_pq.loc[a, b]), 4))
        for i, a in enumerate(cols)
        for b in cols[i + 1 :]
        if math.isfinite(float(corr_pq.loc[a, b])) and abs(float(corr_pq.loc[a, b])) >= 0.30
    ]
    print(f"  Pairs with |corr| >= 0.30 across all 51 sleeves: {len(high)}")
    shared = net_w[["EOM-1 ZF", "OPS-1 H1"]].dropna()
    avail = [s for s in ("SEAS-1 H1", "SEAS-1b", "SEAS-2c", "OFI-1b") if s in net_w.columns]
    stress = net_w[avail].reindex(shared.index).abs().mean(axis=1)
    top5 = stress >= float(stress.quantile(0.95))
    print(
        f"  Top-5% intraday-move days (n={int(top5.sum())}): "
        f"corr(EOM-1 ZF, OPS-1 H1) = {float(shared.loc[top5].corr().iloc[0, 1]):+.4f}"
    )

    print("\n=== 7. OPS-1 HOLDOUT AGGREGATE CHECK ===")
    ops_ho = json.loads((SIGNALS / "OPS-1/holdout/results.json").read_text())
    h1_ho = ops_ho["rules"]["H1"]
    print(
        f"  OPS-1 H1 holdout: verdict={h1_ho['verdict']}, "
        f"net_bp_per_pair={h1_ho['mean_net_bp_per_pair_desk']:.4f}, "
        f"nw_t={h1_ho['nw_t_daily_desk_all_eligible_days']:.4f}"
    )


def main() -> None:
    """Run all deep-dive audit checks."""
    ledger = json.loads((REPO_ROOT / "research/book/ledger.json").read_text())
    streams = pd.read_parquet(BOOK_DIR / "daily_streams.parquet")
    streams = streams.assign(session_date=_dates(streams["session_date"]))
    corr_pq = pd.read_parquet(BOOK_DIR / "correlation.parquet").set_index("sleeve")
    adm = streams.loc[streams["window"].isin(ADMISSION_WINDOWS)]
    net_w = adm.pivot_table(
        index="session_date", columns="sleeve", values="net_bp", aggfunc="first"
    )

    check_eom1_reconciliation(streams)
    check_sup1_and_ops1_legs(streams, net_w)
    check_coverage_and_leaks(ledger, streams, net_w)
    check_corr_and_holdout(ledger, corr_pq, net_w)


if __name__ == "__main__":
    main()
