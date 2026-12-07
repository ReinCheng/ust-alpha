"""Quantify March-April 2020 OPS-1 sensitivity, Ledoit-Wolf kurtosis, and COMBO-1 checks.

Never prints or writes desk costs, raw prices, or daily P&L series (aggregates only).
"""

import json
import math
import os
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.book.build import book_pnl, book_stats, build_book, calendar_windows
from ustalpha.book.ledger import ADMISSION_WINDOWS, VALIDATION, sleeve_stats

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("USTALPHA_DATA_DIR", str(REPO_ROOT / "data")))
BOOK_DIR = DATA_DIR / "book" / "v1"


def check_combo1_reconciliation(streams: pd.DataFrame, combo: pd.DataFrame) -> None:
    """Verify all 7 COMBO-1 panel sleeves match combo1/daily_pnl.parquet."""
    print("=== 1. COMBO-1 PANEL SLEEVES RECONCILIATION ===")
    for rule in sorted(combo["rule"].unique()):
        c_sub = (
            combo.loc[combo["rule"].eq(rule) & combo["desk_net_bp"].notna()]
            .set_index("session_date")
            .sort_index()
        )
        s_sub = streams.loc[streams["sleeve"].eq(rule)].set_index("session_date").sort_index()
        c_sub = c_sub.loc[c_sub.index.isin(s_sub.index)]
        diff_net = float(
            np.max(np.abs(c_sub["desk_net_bp"].to_numpy() - s_sub["net_bp"].to_numpy()))
        )
        diff_tr = int(
            np.max(np.abs(c_sub["n_trades"].fillna(0).to_numpy() - s_sub["n_trades"].to_numpy()))
        )
        print(
            f"  {rule:12s}: rows={len(s_sub)} (combo={len(c_sub)}), "
            f"max_net_diff={diff_net:.2e}, max_tr_diff={diff_tr}"
        )


def check_ops_march_2020(
    streams: pd.DataFrame, net_w: pd.DataFrame, ledger: dict[str, Any]
) -> None:
    """Quantify OPS-1 H1 and Book v1 validation without 2020-03-12..2020-04-30."""
    print("\n=== 2. OPS-1 H1 WITHOUT 2020-03-12..2020-04-30 (SCHEDULE PRECEDES ENTRY) ===")
    ops = streams.loc[streams["sleeve"].eq("OPS-1 H1")].set_index("session_date").sort_index()
    ops_val = ops.loc[ops["window"].eq(VALIDATION)].copy()
    m20 = (ops_val.index >= date(2020, 3, 12)) & (ops_val.index <= date(2020, 4, 30))
    ops_nom20 = ops_val.copy()
    ops_nom20.loc[m20, "net_bp"] = 0.0
    ops_nom20.loc[m20, "n_trades"] = 0
    ops_nom20.loc[m20, "active"] = False
    st_full = sleeve_stats(ops_val)
    st_nom20 = sleeve_stats(ops_nom20)
    print(
        f"  OPS-1 H1 val full:   tr={st_full.trades}, mean={st_full.mean_bp:.6f}, "
        f"SR={st_full.sharpe:.4f}, nw_t={st_full.nw_t:.4f}, ex5={st_full.mean_ex_best5_bp:.6f}"
    )
    print(
        f"  OPS-1 H1 val ex-M20: tr={st_nom20.trades} (-{st_full.trades - st_nom20.trades} pairs), "
        f"mean={st_nom20.mean_bp:.6f}, SR={st_nom20.sharpe:.4f}, nw_t={st_nom20.nw_t:.4f}, "
        f"ex5={st_nom20.mean_ex_best5_bp:.6f}, PASS={st_nom20.mean_ex_best5_bp > 0}"
    )
    m20_sum = float(ops_val.loc[m20, "net_bp"].sum())
    print(
        f"  March-April 2020 P&L sum in OPS-1 H1 val: {m20_sum:+.4f} bp "
        f"({m20_sum / float(ops_val['net_bp'].sum()):.1%} of val net)"
    )

    w_v1 = pd.Series(ledger["book_v1"]["book"]["weights"])
    net_nom20 = net_w[["EOM-1 ZF", "OPS-1 H1"]].copy()
    m20_w = (net_nom20.index >= date(2020, 3, 12)) & (net_nom20.index <= date(2020, 4, 30))
    net_nom20.loc[m20_w, "OPS-1 H1"] = 0.0
    bp_nom20 = book_pnl(net_nom20, w_v1)
    st_b = book_stats(bp_nom20.loc[bp_nom20.index >= date(2019, 1, 1)])
    print(
        f"  Book v1 val ex-M20 OPS-1 (fixed v1 weights): mean={st_b.mean_bp:.6f}, "
        f"sd={st_b.sd_bp:.6f}, SR={st_b.sharpe:.4f}, nw_t={st_b.nw_t:.4f}"
    )


def check_lw_and_sd_mismatch(net_w: pd.DataFrame, ledger: dict[str, Any]) -> None:
    """Decompose Ledoit-Wolf beta_bar kurtosis, ledger.md omissions, and SD scope."""
    print("\n=== 3. LEDOIT-WOLF KURTOSIS & SPARSITY ANALYSIS ===")
    shared = net_w[["EOM-1 ZF", "OPS-1 H1"]].dropna()
    z_np = ((shared - shared.mean()) / shared.std(ddof=0)).to_numpy(dtype=float)
    t_obs, n_dim = z_np.shape
    kurt = (z_np**4).mean(axis=0)
    cross_4 = float(((z_np[:, 0] ** 2) * (z_np[:, 1] ** 2)).mean())
    sample = z_np.T @ z_np / t_obs
    squares = z_np**2
    beta_bar = float((squares.T @ squares).sum() / t_obs - (sample**2).sum()) / (n_dim * t_obs)
    beta_gauss = 3.0 / t_obs
    diag_contrib = float((kurt[0] - 1.0) + (kurt[1] - 1.0)) / (n_dim * t_obs)
    offdiag_contrib = float(2.0 * (cross_4 - sample[0, 1] ** 2)) / (n_dim * t_obs)
    print(f"  T={t_obs}, N={n_dim}")
    print(
        f"  4th moments E[z^4] (Gaussian=3): EOM-1 ZF={kurt[0]:.2f}, "
        f"OPS-1 H1={kurt[1]:.2f}, E[z1^2 z2^2]={cross_4:.4f}"
    )
    print(
        f"  Actual beta_bar = {beta_bar:.6e} "
        f"(vs Gaussian 3/T = {beta_gauss:.6e}, ratio = {beta_bar / beta_gauss:.1f}x)"
    )
    print(
        f"  Shrinkage = 1.000 whenever |r| <= {math.sqrt(beta_bar):.4f} "
        f"(Gaussian: {math.sqrt(beta_gauss):.4f})"
    )
    print(
        f"  Decomposition: diag={diag_contrib:.6e} ({diag_contrib / beta_bar:.1%}), "
        f"offdiag={offdiag_contrib:.6e} ({offdiag_contrib / beta_bar:.1%})"
    )
    print(f"  Off-diagonal-only threshold |r| <= {math.sqrt(offdiag_contrib):.4f}")

    print("\n=== 4. LEDGER.JSON FIELDS OMITTED IN LEDGER.MD ===")
    print(
        "  book_v1.admitted_correlation_both_active:",
        ledger["book_v1"].get("admitted_correlation_both_active"),
    )
    md_text = (REPO_ROOT / "research/book/ledger.md").read_text()
    corr_sec = md_text[md_text.find("Correlation of admitted") : md_text.find("### Desk-v1")]
    rendered = ("both_active" in md_text) or ("0.050" in corr_sec) or ("0.0497" in corr_sec)
    print(f"  Is both-active correlation rendered in ledger.md corr section? {rendered}")

    print("\n=== 5. FULL-COVERAGE SD VS SHARED-SESSION SD ===")
    bw = calendar_windows(date(2010, 6, 7), date(2019, 1, 1), date(2022, 12, 31))
    sd_full = pd.Series({n: float(net_w[n].dropna().std(ddof=1)) for n in ("EOM-1 ZF", "OPS-1 H1")})
    sd_sh = shared.std(ddof=1)
    w_full = (1.0 / sd_full) / (1.0 / sd_full).sum()
    w_sh = (1.0 / sd_sh) / (1.0 / sd_sh).sum()
    print(f"  Full-coverage sd:  {sd_full.round(6).to_dict()} -> {w_full.round(4).to_dict()}")
    print(f"  Shared-session sd: {sd_sh.round(6).to_dict()} -> {w_sh.round(4).to_dict()}")
    b_sh = build_book(net_w[["EOM-1 ZF", "OPS-1 H1"]], sd_sh, bw)
    print(
        f"  Book with shared-session sd: dev SR={b_sh.stats['development'].sharpe:.4f}, "
        f"val SR={b_sh.stats['validation'].sharpe:.4f}"
    )


def main() -> None:
    """Run targeted quantitative checks."""
    ledger = json.loads((REPO_ROOT / "research/book/ledger.json").read_text())
    streams = pd.read_parquet(BOOK_DIR / "daily_streams.parquet")
    streams = streams.assign(session_date=pd.to_datetime(streams["session_date"]).dt.date)
    combo = pd.read_parquet(DATA_DIR / "combo1" / "daily_pnl.parquet")
    combo = combo.assign(session_date=pd.to_datetime(combo["session_date"]).dt.date)
    adm = streams.loc[streams["window"].isin(ADMISSION_WINDOWS)]
    net_w = adm.pivot_table(
        index="session_date", columns="sleeve", values="net_bp", aggfunc="first"
    )

    check_combo1_reconciliation(streams, combo)
    check_ops_march_2020(streams, net_w, ledger)
    check_lw_and_sd_mismatch(net_w, ledger)


if __name__ == "__main__":
    main()
