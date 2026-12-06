"""Deep data hygiene inspection of the ONI-1 extract."""

from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")


def main() -> None:
    d = oni1.study_dir()
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sd").reset_index(drop=True)

    print("=== 1. UNUSUAL SESSIONS ===")
    unusual = sess[
        (sess["n_bars"] < 600)
        | (~sess["has_last_hour"])
        | (pd.to_datetime(sess["session_date"]).dt.day_of_week >= 5)
    ]
    print(f"Total sessions: {len(sess)}, unusual count: {len(unusual)}")
    print("Sunday/Saturday sessions:")
    print(sess[pd.to_datetime(sess["session_date"]).dt.day_of_week >= 5].to_string())
    print("\nLowest 25 sessions by n_bars:")
    print(sess.nsmallest(25, "n_bars").to_string())

    # Check last_bar_ny hour distribution for has_last_hour == False
    no_last = sess[~sess["has_last_hour"]].copy()
    print("\nhas_last_hour == False count:", len(no_last))
    print("last_bar_ny hour counts when has_last_hour == False:")
    print(no_last["last_bar_ny"].dt.hour.value_counts().sort_index().to_dict())
    print("Sample has_last_hour == False (first 15):")
    print(no_last.head(15).to_string())

    # Check last_bar_ny < 16:00 (i.e. max bar start < 15:59 or < 16:00)
    print("\nlast_bar_ny hour counts across ALL sessions:")
    print(sess["last_bar_ny"].dt.hour.value_counts().sort_index().to_dict())
    before_16 = sess[sess["last_bar_ny"].dt.hour < 16]
    print(f"Sessions with last_bar_ny hour < 16: {len(before_16)}")
    print("  of which last_bar_ny hour == 15:", (before_16["last_bar_ny"].dt.hour == 15).sum())
    print("  of which last_bar_ny hour < 15:", (before_16["last_bar_ny"].dt.hour < 15).sum())
    print("Sample where last_bar_ny hour == 15:")
    print(sess[sess["last_bar_ny"].dt.hour == 15].head(15).to_string())

    print("\n=== 2. ZN BARS_1M INSPECTION ===")
    zn = oni1.bars_1m("ZN")
    print("ZN columns:", list(zn.columns))
    print("ZN session_date min/max:", zn["session_date"].min(), zn["session_date"].max())
    zn_sd = pd.to_datetime(zn["session_date"]).dt.date
    sess_set = set(sess["sd"])
    zn_set = set(zn_sd.unique())
    print(
        "In sessions but not ZN bars:",
        sorted(sess_set - zn_set)[:10],
        "count:",
        len(sess_set - zn_set),
    )
    print(
        "In ZN bars but not sessions:",
        sorted(zn_set - sess_set)[:10],
        "count:",
        len(zn_set - sess_set),
    )

    # Check front bars per session
    zn_f = zn[zn["is_front"]].copy()
    zn_f["ts_ny"] = zn_f["ts"].dt.tz_convert(NY)
    zn_f["sd"] = pd.to_datetime(zn_f["session_date"]).dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute
    print("ZN front unique sessions:", zn_f["sd"].nunique())
    print("Sessions with ZN bars but NO front bars:", sorted(zn_set - set(zn_f["sd"].unique())))

    # Check if any session has multiple front symbols or instrument_ids
    sym_per_sd = zn_f.groupby("sd")["symbol"].nunique()
    id_per_sd = zn_f.groupby("sd")["instrument_id"].nunique()
    print("Sessions with >1 front symbol:", sym_per_sd[sym_per_sd > 1].to_dict())
    print("Sessions with >1 front instrument_id:", id_per_sd[id_per_sd > 1].to_dict())

    # Check price validity
    for col in ("open", "high", "low", "close"):
        bad = (~np.isfinite(zn_f[col])) | (zn_f[col] <= 0)
        if bad.any():
            print(f"Bad {col} count:", int(bad.sum()))
    print(
        "ZN front OHLC min/max:",
        zn_f[["open", "high", "low", "close"]].agg(["min", "max"]).to_dict(),
    )

    # Check evening bar timestamps vs session_date
    ev_bars = zn_f[zn_f["hhmm"] >= 1700].copy()
    ev_bars["ny_date"] = ev_bars["ts_ny"].dt.date
    ev_bars["gap_days"] = (
        pd.to_datetime(ev_bars["sd"]) - pd.to_datetime(ev_bars["ny_date"])
    ).dt.days
    print("\nEvening bars (hhmm >= 1700) gap_days (session_date - ny_date) distribution:")
    print(ev_bars["gap_days"].value_counts().sort_index().to_dict())
    print("Hour 17 bars in ZN front:", (zn_f["ts_ny"].dt.hour == 17).sum())
    if (zn_f["ts_ny"].dt.hour == 17).any():
        h17 = zn_f[zn_f["ts_ny"].dt.hour == 17]
        print("  Hour 17 minutes:", sorted(h17["ts_ny"].dt.minute.unique().tolist()))
        print("  Hour 17 sample dates:", h17["ts_ny"].head(10).tolist())

    # Check last session 2022-12-30 and any 2023-01-01/02 bars
    print("\nZN bars after 2022-12-29 18:00 ET:")
    tail_zn = zn_f[zn_f["ts_ny"] >= pd.Timestamp("2022-12-29 18:00", tz=NY)]
    print("  unique session_dates:", sorted(tail_zn["sd"].unique().tolist()))
    print("  max ts_ny:", tail_zn["ts_ny"].max())

    # Check instruments table for all ZN front (instrument_id, symbol) pairs
    inst = pd.read_parquet(d / "instruments.parquet")
    zn_inst = inst[inst["root"] == "ZN"][
        [
            "instrument_id",
            "raw_symbol",
            "instrument_class",
            "min_price_increment",
            "contract_multiplier",
            "unit_of_measure_qty",
            "activation",
            "expiration",
            "first_seen",
            "last_seen",
        ]
    ]
    pairs = zn_f[["instrument_id", "symbol"]].drop_duplicates()
    m = pairs.merge(
        zn_inst,
        left_on=["instrument_id", "symbol"],
        right_on=["instrument_id", "raw_symbol"],
        how="left",
    )
    print("\n=== 3. ZN FRONT CONTRACT SPECS ===")
    print("Unique (instrument_id, symbol) pairs in ZN front:", len(pairs))
    print(
        "Matched rows in instruments:", len(m), "unmatched:", m["min_price_increment"].isna().sum()
    )
    print(
        "min_price_increment values:", m["min_price_increment"].value_counts(dropna=False).to_dict()
    )
    print(
        "contract_multiplier values:", m["contract_multiplier"].value_counts(dropna=False).to_dict()
    )
    print(
        "unit_of_measure_qty values:", m["unit_of_measure_qty"].value_counts(dropna=False).to_dict()
    )
    print("instrument_class values:", m["instrument_class"].value_counts(dropna=False).to_dict())

    # Check tickflow_1m coverage per root for 13:00-15:59 ET
    print("\n=== 4. TICKFLOW_1M 13:00-15:59 COVERAGE ===")
    tf_cov = {}
    for root in oni1.FLOW_ROOTS:
        tf = oni1.tickflow_1m(root)
        tf_ny = tf["ts"].dt.tz_convert(NY)
        sd = pd.to_datetime(tf["session_date"]).dt.date
        aft = tf[(tf_ny.dt.hour >= 13) & (tf_ny.dt.hour <= 15)].copy()
        aft["sd"] = sd[aft.index]
        aft["tot"] = aft["buy_volume"] + aft["sell_volume"]
        g = aft.groupby("sd").agg(
            n_rows=("tot", "size"),
            buy=("buy_volume", "sum"),
            sell=("sell_volume", "sum"),
            uns=("unsigned_volume", "sum"),
            max_min=(
                "ts",
                lambda s: int(
                    s.dt.tz_convert(NY).dt.hour.max() * 100 + s.dt.tz_convert(NY).dt.minute.max()
                ),
            ),
        )
        # Check negative or NaN values
        neg = (
            (tf["buy_volume"] < 0).sum()
            + (tf["sell_volume"] < 0).sum()
            + (tf["unsigned_volume"] < 0).sum()
        )
        na = tf[["buy_volume", "sell_volume", "unsigned_volume"]].isna().sum().sum()
        tf_cov[root] = set(g[g["buy"] + g["sell"] > 0].index)
        print(
            f"{root}: total_sess={sd.nunique()}, aft_sess_pos={len(tf_cov[root])}, "
            f"zero_tot_aft={(g['buy'] + g['sell'] <= 0).sum()}, neg={neg}, na={na}, "
            f"sessions_with_max_min<1530={(g['max_min'] < 1530).sum()}"
        )

    all5 = set.intersection(*tf_cov.values())
    any5 = set.union(*tf_cov.values())
    print(f"All 5 roots positive afternoon flow: {len(all5)}, any root: {len(any5)}")
    missing_some = sorted(any5 - all5)
    print(f"Sessions with SOME but not ALL 5 roots ({len(missing_some)}):", missing_some[:20])
    # Check sessions in sess not in all5
    not_in_all5 = sorted(sess_set - all5)
    print(f"Sessions in sessions.parquet not in all5 ({len(not_in_all5)}):")
    for dt_s in not_in_all5[:30]:
        row = sess[sess["sd"] == dt_s].iloc[0]
        print(
            f"  {dt_s}: n_bars={row['n_bars']}, last_bar_ny={row['last_bar_ny']}, has_last={row['has_last_hour']}"
        )

    # Check afternoon bar max time for ZN on days in all5 vs half-days
    print("\n=== 5. HALF-DAY DETECTION ===")
    (
        zn_f[(zn_f["ts_ny"].dt.hour >= 13) & (zn_f["ts_ny"].dt.hour <= 16)]
        .groupby("sd")
        .agg(
            max_hhmm=("hhmm", "max"),
            min_hhmm=("hhmm", "min"),
            n_13_16=("hhmm", "size"),
        )
    )
    zn_f.groupby("sd")["hhmm"].max()
    # Wait: evening bars have hhmm >= 1800 belonging to session_date! So day max should look at bars with ny_date == sd!
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_same_day = zn_f[zn_f["ny_date"] == zn_f["sd"]]
    same_day_max = zn_same_day.groupby("sd")["hhmm"].max()
    print("Same-day max hhmm < 1600 count:", (same_day_max < 1600).sum())
    print("Same-day max hhmm < 1559 count:", (same_day_max < 1559).sum())
    print("Same-day max hhmm distribution when < 1600:")
    print(same_day_max[same_day_max < 1600].value_counts().sort_index().to_dict())
    print("Dates where same_day_max < 1559 (first 30):")
    for dt_s, mhh in same_day_max[same_day_max < 1559].head(30).items():
        r = sess[sess["sd"] == dt_s].iloc[0]
        print(
            f"  {dt_s} ({pd.Timestamp(dt_s).strftime('%a')}): max_hhmm={mhh}, sess.last_bar_ny={r['last_bar_ny']}, has_last={r['has_last_hour']}, in_all5={dt_s in all5}"
        )

    # Check dataset_condition
    dc = pd.read_parquet(d / "dataset_condition.parquet")
    print("\n=== 6. DATASET CONDITION NON-AVAILABLE ===")
    print(dc[dc["condition"] != "available"].head(30).to_string())


if __name__ == "__main__":
    main()
