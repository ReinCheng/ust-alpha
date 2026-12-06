"""Check holiday evening sessions, phantom sessions, vendor gaps, and session counts."""

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")


def main() -> None:
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sd").reset_index(drop=True)

    zn = oni1.bars_1m("ZN")
    zn_f = zn[zn["is_front"]].copy()
    zn_f["ts_ny"] = zn_f["ts"].dt.tz_convert(NY)
    zn_f["sd"] = pd.to_datetime(zn_f["session_date"]).dt.date
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute

    print("=== 1. PHANTOM SUNDAY 2018-08-05 ===")
    print(zn[pd.to_datetime(zn["session_date"]).dt.date == dt.date(2018, 8, 5)].to_string())

    print("\n=== 2. HOLIDAY MULTI-EVENING CHECK ===")
    # Does ANY session_date have evening bars (hhmm >= 1800) on MORE THAN ONE ny_date?
    ev = zn_f[zn_f["hhmm"] >= 1800]
    ev_ndates = ev.groupby("sd")["ny_date"].nunique()
    multi_ev = ev_ndates[ev_ndates > 1]
    print("Sessions with evening bars on >1 calendar date:", len(multi_ev))
    if len(multi_ev):
        print(multi_ev.head(20))

    # Check ny_dates per session_date overall
    all_ndates = zn_f.groupby("sd")["ny_date"].nunique()
    print("ny_date counts per session_date:", all_ndates.value_counts().sort_index().to_dict())
    gt2 = all_ndates[all_ndates > 2]
    print(f"Sessions spanning >2 calendar dates ({len(gt2)}):")
    for sd_val in gt2.index[:15]:
        g = zn_f[zn_f["sd"] == sd_val]
        print(
            f"  {sd_val}: ny_dates={sorted(g['ny_date'].unique().tolist())}, "
            f"first={g['ts_ny'].min()}, last={g['ts_ny'].max()}"
        )

    # Check 2013-01-18 .. 2013-01-23 specifically
    print("\n--- 2013-01-18 .. 2013-01-23 ---")
    sub = zn_f[(zn_f["sd"] >= dt.date(2013, 1, 18)) & (zn_f["sd"] <= dt.date(2013, 1, 23))]
    for sd_val, g in sub.groupby("sd"):
        print(
            f"  sd={sd_val}: n={len(g)}, min={g['ts_ny'].min()}, max={g['ts_ny'].max()}, ny_dates={sorted(g['ny_date'].unique().tolist())}"
        )

    # Check 2013-01-21 in ALL zn (front + second) and tickflow
    zn_raw_21 = zn[zn["ts"].dt.tz_convert(NY).dt.date == dt.date(2013, 1, 21)]
    print(
        "  raw zn bars on NY date 2013-01-21:",
        len(zn_raw_21),
        "min:",
        zn_raw_21["ts"].dt.tz_convert(NY).min() if len(zn_raw_21) else None,
        "max:",
        zn_raw_21["ts"].dt.tz_convert(NY).max() if len(zn_raw_21) else None,
        "session_dates:",
        zn_raw_21["session_date"].unique().tolist() if len(zn_raw_21) else [],
    )

    # Check ALL gaps > 1 business day (Mon-Fri) in sessions (excluding 2018-08-05)
    print("\n=== 3. MISSING WEEKDAYS IN SESSIONS ===")
    valid_sds = sorted(s for s in zn_f["sd"].unique() if s != dt.date(2018, 8, 5))
    valid_set = set(valid_sds)
    bdays = pd.bdate_range("2010-06-08", "2022-12-30").date
    missing_bdays = [d for d in bdays if d not in valid_set]
    print(f"Missing Mon-Fri dates in 2010-06-08..2022-12-30 ({len(missing_bdays)}):")
    # Group by year
    by_yr: dict[int, list[str]] = {}
    for d in missing_bdays:
        by_yr.setdefault(d.year, []).append(f"{d}({d.strftime('%a')})")
    for y, ds in sorted(by_yr.items()):
        print(f"  {y} ({len(ds)}): {', '.join(ds)}")

    # Check 2018-05-28
    print("\n=== 4. CHECK 2018-05-28 ===")
    print(sess[sess["sd"] == dt.date(2018, 5, 28)].to_string())

    # Check unsigned_volume fraction across 13:00-15:59
    print("\n=== 5. UNSIGNED VOLUME FRACTION (13:00-15:59) ===")
    for root in oni1.FLOW_ROOTS:
        tf = oni1.tickflow_1m(root)
        tf_ny = tf["ts"].dt.tz_convert(NY)
        aft = tf[(tf_ny.dt.hour >= 13) & (tf_ny.dt.hour <= 15)]
        b, s, u = aft["buy_volume"].sum(), aft["sell_volume"].sum(), aft["unsigned_volume"].sum()
        print(
            f"  {root}: buy={b:,.0f}, sell={s:,.0f}, unsigned={u:,.0f} ({100 * u / (b + s + u):.3f}% of total)"
        )

    # Check sessions count breakdown by window
    print("\n=== 6. SESSION COUNTS BY WINDOW ===")
    for name, (a, b) in [
        ("development", (dt.date(2010, 6, 7), dt.date(2018, 12, 31))),
        ("validation", (dt.date(2019, 1, 1), dt.date(2022, 12, 31))),
    ]:
        sub_s = sess[(sess["sd"] >= a) & (sess["sd"] <= b)]
        full = sub_s[sub_s["has_last_hour"]]
        half = sub_s[~sub_s["has_last_hour"]]
        in_zn = sub_s[sub_s["sd"].isin(valid_set)]
        full_in_zn = full[full["sd"].isin(valid_set)]
        print(
            f"  {name}: sess_table={len(sub_s)}, in_zn_excl_sun={len(in_zn)}, "
            f"has_last_hour={len(full)}, half_or_sun={len(half)}, full_in_zn={len(full_in_zn)}"
        )

    # Check missing 13:00 and 15:59 bars on full sessions for Benchmark (b)
    print("\n=== 7. BENCHMARK (B) 13:00 / 15:59 MISSING BARS ON FULL SESSIONS ===")
    full_sds = set(sess.loc[sess["has_last_hour"], "sd"]) & valid_set
    for sd_val in sorted(full_sds):
        g = zn_f[(zn_f["sd"] == sd_val) & (zn_f["ny_date"] == sd_val)]
        hh = g["hhmm"].to_numpy()
        if 1300 not in hh or 1559 not in hh:
            e13 = hh[(hh >= 1300) & (hh <= 1315)]
            x15 = hh[(hh >= 1544) & (hh <= 1559)]
            print(
                f"  {sd_val}: 1300_in={1300 in hh} (fb={e13[:1].tolist()}), 1559_in={1559 in hh} (fb={x15[-1:].tolist()})"
            )


if __name__ == "__main__":
    main()
