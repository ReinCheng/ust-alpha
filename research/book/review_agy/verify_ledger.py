"""Independent audit and recomputation of the BOOK v1 sleeve ledger.

Reads only the committed ledger files and the local parquet outputs under USTALPHA_DATA_DIR
(book/v1/{daily_streams,correlation,book_daily}.parquet and combo1/daily_pnl.parquet).
Never prints or writes desk costs, raw prices, or daily P&L series (aggregates only).
"""

import json
import math
import os
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.covariance import ledoit_wolf as sk_ledoit_wolf

from ustalpha.book.build import (
    book_stats,
    build_book,
    calendar_windows,
    equal_risk_weights,
    leave_one_out,
    ledoit_wolf,
)
from ustalpha.book.ledger import (
    ADMISSION_WINDOWS,
    DEVELOPMENT,
    HOLDOUT_SPENT,
    RUN_HOLDOUTS,
    VALIDATION,
    Candidate,
    HoldoutEvidence,
    admit,
    correlations,
    nw_t,
    sleeve_stats,
    year_share,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("USTALPHA_DATA_DIR", str(REPO_ROOT / "data")))
BOOK_DIR = DATA_DIR / "book" / "v1"
LEDGER_JSON = REPO_ROOT / "research" / "book" / "ledger.json"
HOLDOUTS_TOML = REPO_ROOT / "configs" / "holdouts.toml"


def _to_date(s: pd.Series[Any]) -> pd.Series[Any]:
    return pd.to_datetime(s).dt.date


def _compare_window(
    name: str, w: str, sub: pd.DataFrame, pub: dict[str, Any], max_diffs: dict[str, float]
) -> list[str]:
    """Compare one sleeve-window's recomputed stats against ledger.json."""
    st = sleeve_stats(sub)
    bad = [
        f"{name} {w} {fld}: {getattr(st, fld)} != {pub[fld]}"
        for fld in ("sessions", "active", "trades", "top_year")
        if getattr(st, fld) != pub[fld]
    ]
    for fld in ("mean_bp", "sd_bp", "sharpe", "nw_t", "mean_ex_best5_bp", "year_share"):
        val, pval = getattr(st, fld), pub[fld]
        if pval is None:
            if math.isfinite(val):
                bad.append(f"{name} {w} {fld}: {val} vs None")
        else:
            diff = abs(val - pval)
            max_diffs[fld] = max(max_diffs.get(fld, 0.0), diff)
            if diff > 1e-5:
                bad.append(f"{name} {w} {fld}: {val} vs {pval}")
    return bad


def verify_all_51_sleeves(ledger: dict[str, Any], streams: pd.DataFrame) -> None:
    """Recompute all 51 sleeve stats from daily_streams and compare to ledger.json."""
    print("\n=== 2. RECOMPUTE ALL 51 SLEEVES VS LEDGER.JSON ===")
    by_name = {row["sleeve"]: row for row in ledger["sleeves"]}
    if set(by_name) != set(streams["sleeve"].unique()):
        msg = "Sleeve set mismatch between ledger.json and daily_streams.parquet"
        raise AssertionError(msg)

    max_diffs: dict[str, float] = {}
    mismatches: list[str] = []
    for name, grp in streams.groupby("sleeve", sort=False):
        d = grp.set_index("session_date").sort_index()
        rec = by_name[str(name)]
        for w in (DEVELOPMENT, VALIDATION, HOLDOUT_SPENT):
            sub = d.loc[d["window"].eq(w)]
            if sub.empty:
                if w in rec["stats"]:
                    mismatches.append(f"{name} {w}: in ledger but empty")
                continue
            mismatches.extend(_compare_window(str(name), w, sub, rec["stats"][w], max_diffs))

        pys, _ = year_share(d.loc[d["window"].isin(ADMISSION_WINDOWS), "net_bp"])
        pub_pys = rec["pooled_year_share"]
        if pub_pys is not None:
            diff = abs(pys - pub_pys)
            max_diffs["pooled_year_share"] = max(max_diffs.get("pooled_year_share", 0.0), diff)
            if diff > 1e-4:
                mismatches.append(f"{name} pooled_year_share: {pys} vs {pub_pys}")

    print(f"Max float diffs vs ledger.json: { {k: round(v, 8) for k, v in max_diffs.items()} }")
    print(f"Total mismatches: {len(mismatches)}")


def verify_admission(
    ledger: dict[str, Any],
    streams: pd.DataFrame,
    net_wide: pd.DataFrame,
    corr_pq: pd.DataFrame,
) -> pd.DataFrame:
    """Recompute pairwise correlations, admission outcomes, and EOM-1 counterfactual."""
    print("\n=== 3. ADMISSION RECOMPUTATION & EDGE CASES ===")
    by_name = {row["sleeve"]: row for row in ledger["sleeves"]}
    corr = correlations(net_wide, min_obs=250)
    corr_pq_idx = corr_pq.set_index("sleeve")
    cols = sorted(corr.columns)
    corr_diff = float(
        np.nanmax(np.abs(corr.loc[cols, cols].to_numpy() - corr_pq_idx.loc[cols, cols].to_numpy()))
    )
    print(f"Max abs diff correlation.parquet vs recomputed: {corr_diff:.2e}")

    shared_counts = net_wide.notna().astype(int).T @ net_wide.notna().astype(int)
    under_250 = [
        (a, b, int(shared_counts.loc[a, b]))
        for i, a in enumerate(cols)
        for b in cols[i + 1 :]
        if int(shared_counts.loc[a, b]) < 250
    ]
    print(f"Pairs with < 250 shared sessions: {under_250}")

    candidates: list[Candidate] = []
    for row in ledger["sleeves"]:
        name = row["sleeve"]
        d = streams.loc[streams["sleeve"].eq(name)].set_index("session_date").sort_index()
        hr = row["holdout_run"]
        he = HoldoutEvidence(**hr) if hr else None
        candidates.append(
            Candidate(
                name=name,
                development=sleeve_stats(d.loc[d["window"].eq(DEVELOPMENT)]),
                validation=sleeve_stats(d.loc[d["window"].eq(VALIDATION)]),
                pooled_year_share=year_share(d.loc[d["window"].isin(ADMISSION_WINDOWS), "net_bp"])[
                    0
                ],
                mechanism=row["mechanism"] is not None,
                preregistered=bool(row["preregistered"]),
                holdout=he,
            )
        )

    adm = admit(candidates, corr)
    mismatches = [
        a.name
        for a in adm
        if (
            a.order != by_name[a.name]["admission"]["order"]
            or a.admitted != by_name[a.name]["admission"]["admitted"]
            or list(a.failed) != by_name[a.name]["admission"]["failed"]
            or a.corr_partner != by_name[a.name]["admission"]["corr_partner"]
        )
    ]
    print(f"Admission mismatches vs ledger.json: {len(mismatches)}")
    print(f"VVR-1 H1 exact dev nw_t: {by_name['VVR-1 H1']['stats']['development']['nw_t']:.6f}")

    cf_cands = [
        Candidate(
            name=c.name,
            development=c.development,
            validation=c.validation,
            pooled_year_share=c.pooled_year_share,
            mechanism=c.mechanism,
            preregistered=False if c.name == "EOM-1 ZF" else c.preregistered,
            holdout=c.holdout,
        )
        for c in candidates
    ]
    cf_admitted = [a.name for a in admit(cf_cands, corr) if a.admitted]
    bw = calendar_windows(date(2010, 6, 7), date(2019, 1, 1), date(2022, 12, 31))
    cf_sd = pd.Series({n: float(net_wide[n].dropna().std(ddof=1)) for n in cf_admitted})
    cf_book = build_book(net_wide.loc[:, cf_admitted], cf_sd, bw)
    print(
        f"Counterfactual (EOM-1 ZF prereg=False) admitted={cf_admitted}: "
        f"dev SR={cf_book.stats['development'].sharpe:.4f}, "
        f"val SR={cf_book.stats['validation'].sharpe:.4f}"
    )
    return corr


def verify_optimizer_and_book(
    ledger: dict[str, Any],
    streams: pd.DataFrame,
    net_wide: pd.DataFrame,
    active_wide: pd.DataFrame,
    book_pq: pd.DataFrame,
) -> None:
    """Recompute Ledoit-Wolf, weights, book P&L, leave-one-out, and USD 5k arithmetic."""
    print("\n=== 4. OPTIMIZER, LEDOIT-WOLF, WEIGHTS, BOOK P&L, LOO, USD 5K ===")
    admitted = ["EOM-1 ZF", "OPS-1 H1"]
    bw = calendar_windows(date(2010, 6, 7), date(2019, 1, 1), date(2022, 12, 31))
    wide_adm = net_wide.loc[:, admitted]
    sd_pooled = pd.Series({n: float(net_wide[n].dropna().std(ddof=1)) for n in admitted})
    book = build_book(wide_adm, sd_pooled, bw)

    b_vals = book_pq["book_net_bp"].to_numpy(dtype=float)
    max_book_diff = float(np.max(np.abs(b_vals - book.pnl.to_numpy(dtype=float))))
    print(f"Max abs diff book_daily.parquet vs recomputed: {max_book_diff:.2e}")

    rows_shared = wide_adm.dropna()
    z_mat = (rows_shared / rows_shared.std(ddof=0)).to_numpy(dtype=float)
    _, lw_shrink = ledoit_wolf(z_mat)
    _, sk_shrink = sk_ledoit_wolf(z_mat)
    print(f"Ledoit-Wolf T={len(rows_shared)}: ustalpha={lw_shrink:.6f}, sklearn={sk_shrink:.6f}")

    act_adm = active_wide.loc[:, admitted].reindex(rows_shared.index)
    both_act = act_adm["EOM-1 ZF"].fillna(False).astype(bool) & act_adm["OPS-1 H1"].fillna(
        False
    ).astype(bool)
    print(
        f"Both-active sessions={int(both_act.sum())}, "
        f"corr={float(rows_shared.loc[both_act].corr().iloc[0, 1]):+.6f}"
    )

    sd_dev = pd.Series(
        {
            n: float(
                streams.loc[
                    streams["sleeve"].eq(n) & streams["window"].eq(DEVELOPMENT), "net_bp"
                ].std(ddof=1)
            )
            for n in admitted
        }
    )
    book_dev_w = build_book(wide_adm, sd_dev, bw)
    w_unshrunk = equal_risk_weights(sd_pooled, rows_shared.corr(), cap=0.20)
    print(
        f"Weights pooled={book.weights.weights.round(4).to_dict()}, "
        f"unshrunk={w_unshrunk.weights.round(4).to_dict()}, "
        f"dev-only={book_dev_w.weights.weights.round(4).to_dict()}"
    )
    print(
        f"Dev-only weights book: dev SR={book_dev_w.stats['development'].sharpe:.4f}, "
        f"val SR={book_dev_w.stats['validation'].sharpe:.4f}"
    )

    val_pnl = book.pnl.loc[book.pnl.index >= date(2019, 1, 1)]
    st_cov = book_stats(val_pnl.loc[val_pnl.index <= date(2022, 6, 30)])
    print(
        f"Val full (n={book.stats['validation'].sessions}): "
        f"SR={book.stats['validation'].sharpe:.4f} | "
        f"both-covered to 2022-06 (n={st_cov.sessions}): SR={st_cov.sharpe:.4f}"
    )

    loo = leave_one_out(wide_adm, sd_pooled, bw)
    for left_out, lb in loo.items():
        for wn in ADMISSION_WINDOWS:
            st = lb.stats[wn]
            pub = ledger["book_v1"]["leave_one_out"][left_out]["stats"][wn]
            print(
                f"  LOO {left_out:10s} [{wn:11s}]: "
                f"SR={st.sharpe:.4f} (pub {pub['sharpe']:.4f}), "
                f"mean={st.mean_bp:.5f} (pub {pub['mean_bp']:.4f})"
            )

    w_eom = float(book.weights.weights["EOM-1 ZF"])
    w_ops = float(book.weights.weights["OPS-1 H1"])
    for wn in ADMISSION_WINDOWS:
        st = book.stats[wn]
        units = 5000.0 / (st.mean_bp * 3000.0)
        print(
            f"  USD 5k [{wn:11s}]: units={units:.4f}, alloc_dv01=${units * 3000:,.0f}, "
            f"daily_sd=${st.sd_bp * 3000 * units:,.0f} | "
            f"EOM order=${units * w_eom * 3000:,.0f}, "
            f"OPS/leg=${units * w_ops * 3000:,.0f}, "
            f"OPS 5-pair gross=${units * w_ops * 3000 * 10:,.0f}"
        )


def verify_book_tables_and_holdouts(streams: pd.DataFrame, holdouts_cfg: dict[str, Any]) -> None:
    """Verify BOOK section 1 arithmetic, EOM-1 holdout_spent, and RUN_HOLDOUTS."""
    print("\n=== 5. BOOK SECTION 1 TABLES, HOLDOUT_SPENT & RUN_HOLDOUTS ===")
    for sr in (2.0, 2.5, 3.0):
        ann_sd = 1_260_000 / sr
        day_sd = ann_sd / math.sqrt(252)
        worst = -2.65 * day_sd
        print(f"  SR={sr}: ann_sd=${ann_sd:,.0f}, day_sd=${day_sd:,.0f}, -2.65sd=${worst:,.0f}")
    eom_ho = streams.loc[
        streams["sleeve"].eq("EOM-1 ZF") & streams["window"].eq(HOLDOUT_SPENT), "net_bp"
    ]
    print(
        f"EOM-1 ZF holdout_spent: n={len(eom_ho)}, mean={eom_ho.mean():.6f}, "
        f"SR={eom_ho.mean() / eom_ho.std(ddof=1) * math.sqrt(252):.4f}, nw_t={nw_t(eom_ho):.4f}"
    )
    print(f"ledger.RUN_HOLDOUTS = {sorted(RUN_HOLDOUTS)}")
    for k in ("ops1", "emr1", "intra2"):
        print(
            f"  {k} in RUN_HOLDOUTS? {k in RUN_HOLDOUTS} (holdout={holdouts_cfg[k].get('holdout')})"
        )


def main() -> None:
    """Run all numerical checks and print aggregate diagnostics."""
    ledger = json.loads(LEDGER_JSON.read_text())
    streams = pd.read_parquet(BOOK_DIR / "daily_streams.parquet")
    corr_pq = pd.read_parquet(BOOK_DIR / "correlation.parquet")
    book_pq = pd.read_parquet(BOOK_DIR / "book_daily.parquet")
    holdouts_cfg = tomllib.loads(HOLDOUTS_TOML.read_text())
    streams = streams.assign(session_date=_to_date(streams["session_date"]))

    print("=== 1. PARQUET INVENTORY ===")
    print(f"daily_streams rows: {len(streams)}, sleeves: {streams['sleeve'].nunique()}")
    print(f"windows: {streams['window'].value_counts().to_dict()}")

    adm_rows = streams.loc[streams["window"].isin(ADMISSION_WINDOWS)]
    net_wide = adm_rows.pivot_table(
        index="session_date", columns="sleeve", values="net_bp", aggfunc="first", dropna=False
    )
    active_wide = adm_rows.pivot_table(
        index="session_date", columns="sleeve", values="active", aggfunc="first", dropna=False
    )

    verify_all_51_sleeves(ledger, streams)
    verify_admission(ledger, streams, net_wide, corr_pq)
    verify_optimizer_and_book(ledger, streams, net_wide, active_wide, book_pq)
    verify_book_tables_and_holdouts(streams, holdouts_cfg)


if __name__ == "__main__":
    main()
