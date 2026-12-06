"""Inspect ONI-1 extract tables for data hygiene and schema verification."""

from zoneinfo import ZoneInfo

import pandas as pd

from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")


def main() -> None:
    d = oni1.study_dir()
    print("study_dir:", d)
    print("manifest keys:", list(oni1.manifest().keys()))

    sess = oni1.sessions()
    print("\n--- SESSIONS ---")
    print("shape:", sess.shape)
    print("dtypes:\n", sess.dtypes)
    print("head:\n", sess.head(5))
    print("tail:\n", sess.tail(5))
    print("session_date min/max:", sess["session_date"].min(), sess["session_date"].max())
    print("unique session_date:", sess["session_date"].nunique())
    # Check weekdays of session_date
    sd = pd.to_datetime(sess["session_date"])
    print("weekdays (0=Mon..6=Sun):\n", sd.dt.dayofweek.value_counts().sort_index())
    if "n_bars" in sess.columns:
        print("n_bars quantiles:\n", sess["n_bars"].quantile([0, 0.01, 0.05, 0.5, 0.99, 1.0]))
    for col in sess.columns:
        if sess[col].dtype == bool or col.startswith("has_"):
            print(f"  {col} value_counts:", sess[col].value_counts(dropna=False).to_dict())

    rolls = pd.read_parquet(d / "rolls.parquet")
    print("\n--- ROLLS ---")
    print("shape:", rolls.shape)
    print("dtypes:\n", rolls.dtypes)
    print("roots:", rolls["root"].unique().tolist() if "root" in rolls.columns else "no root col")
    print("head (ZN):\n", rolls[rolls["root"] == "ZN"].head(5))
    print("tail (ZN):\n", rolls[rolls["root"] == "ZN"].tail(5))

    inst = pd.read_parquet(d / "instruments.parquet")
    print("\n--- INSTRUMENTS ---")
    print("shape:", inst.shape)
    print("dtypes:\n", inst.dtypes)
    zn_inst = inst[inst["root"] == "ZN"] if "root" in inst.columns else inst.head(5)
    print("ZN instruments count:", len(zn_inst))
    print("ZN head:\n", zn_inst.head(5))
    if "min_price_increment" in inst.columns:
        print(
            "ZN min_price_increment unique:",
            zn_inst["min_price_increment"].unique().tolist(),
        )

    dc = pd.read_parquet(d / "dataset_condition.parquet")
    print("\n--- DATASET CONDITION ---")
    print("shape:", dc.shape)
    print("dtypes:\n", dc.dtypes)
    if "condition" in dc.columns:
        print("conditions:", dc["condition"].value_counts(dropna=False).to_dict())
    print("head:\n", dc.head(5))

    zn = oni1.bars_1m("ZN")
    print("\n--- BARS_1M ZN ---")
    print("shape:", zn.shape)
    print("dtypes:\n", zn.dtypes)
    print("head:\n", zn.head(5))
    print("tail:\n", zn.tail(5))
    print("is_front counts:", zn["is_front"].value_counts(dropna=False).to_dict())
    print("sorted by ts?", zn["ts"].is_monotonic_increasing)
    print(
        "duplicates on (ts, contract/instrument_id)?",
        zn.duplicated(subset=["ts", "symbol"]).sum()
        if "symbol" in zn.columns
        else zn.duplicated(subset=["ts"]).sum(),
    )
    ts_ny = zn["ts"].dt.tz_convert(NY)
    print("NY hours value_counts:\n", ts_ny.dt.hour.value_counts().sort_index().to_dict())
    # Check relationship between ts_ny and session_date
    ev = zn[ts_ny.dt.hour == 18].head(10)
    ev_ny = ev["ts"].dt.tz_convert(NY)
    print("\nSample 18:xx ET bars in ZN:")
    for idx in ev.index:
        row = zn.loc[idx]
        tny = ev_ny.loc[idx]
        print(
            f"  ts_ny={tny} ({tny.strftime('%a')}) | session_date={row['session_date']} | "
            f"symbol={row.get('symbol', row.get('contract'))} | is_front={row['is_front']}"
        )

    # Check Friday -> Sunday evening bars
    sun_ev = zn[(ts_ny.dt.dayofweek == 6) & (ts_ny.dt.hour == 18)].head(6)
    sun_ny = sun_ev["ts"].dt.tz_convert(NY)
    print("\nSample Sunday 18:xx ET bars in ZN:")
    for idx in sun_ev.index:
        row = zn.loc[idx]
        tny = sun_ny.loc[idx]
        print(
            f"  ts_ny={tny} ({tny.strftime('%a')}) | session_date={row['session_date']} | "
            f"symbol={row.get('symbol', row.get('contract'))} | is_front={row['is_front']}"
        )

    # Inspect tickflow_1m
    print("\n--- TICKFLOW_1M ---")
    for root in oni1.FLOW_ROOTS:
        tf = oni1.tickflow_1m(root)
        tf_ny = tf["ts"].dt.tz_convert(NY)
        sd_min, sd_max = tf["session_date"].min(), tf["session_date"].max()
        n_sess = tf["session_date"].nunique()
        tf["symbol"].nunique() if "symbol" in tf.columns else -1
        is_f = (
            tf["is_front"].value_counts(dropna=False).to_dict() if "is_front" in tf.columns else {}
        )
        print(
            f"{root}: shape={tf.shape}, sess={n_sess} ({sd_min}..{sd_max}), "
            f"hours={sorted(tf_ny.dt.hour.unique().tolist())}, "
            f"is_front={is_f}, cols={list(tf.columns)}"
        )
        if root == "ZN":
            print("  ZN tickflow head:\n", tf.head(5))
            print("  ZN tickflow dtypes:\n", tf.dtypes)
            print(
                "  ZN tickflow max minute in hour 15 & 16:",
                tf_ny[tf_ny.dt.hour == 15].dt.minute.max(),
                tf_ny[tf_ny.dt.hour == 16].dt.minute.unique().tolist(),
            )


if __name__ == "__main__":
    main()
