"""Inspect session transitions, missing bars, fallbacks, rolls, and half-days for ONI-1."""

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")


def main() -> None:
    d = oni1.study_dir()
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sd").reset_index(drop=True)

    zn = oni1.bars_1m("ZN")
    zn_f = zn[zn["is_front"]].copy()
    zn_f["ts_ny"] = zn_f["ts"].dt.tz_convert(NY)
    zn_f["sd"] = pd.to_datetime(zn_f["session_date"]).dt.date
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute

    # Which session is in sessions.parquet but not in zn_f?
    missing_zn = sorted(set(sess["sd"]) - set(zn_f["sd"].unique()))
    print("In sessions.parquet but not in zn_f:", missing_zn)
    for m in missing_zn:
        print(sess[sess["sd"] == m].to_string())
        print(
            "  raw zn rows for that date:", len(zn[pd.to_datetime(zn["session_date"]).dt.date == m])
        )

    # Check 2014-10-01 .. 2014-10-07
    print("\n--- 2014-10-01 .. 2014-10-07 in sessions ---")
    print(
        sess[
            (sess["sd"] >= dt.date(2014, 10, 1)) & (sess["sd"] <= dt.date(2014, 10, 7))
        ].to_string()
    )
    # Check 2018-08-02 .. 2018-08-07
    print("\n--- 2018-08-02 .. 2018-08-07 in sessions ---")
    print(
        sess[(sess["sd"] >= dt.date(2018, 8, 2)) & (sess["sd"] <= dt.date(2018, 8, 7))].to_string()
    )
    # Check 2012-10-26 .. 2012-11-02
    print("\n--- 2012-10-26 .. 2012-11-02 in sessions ---")
    print(
        sess[
            (sess["sd"] >= dt.date(2012, 10, 26)) & (sess["sd"] <= dt.date(2012, 11, 2))
        ].to_string()
    )

    # Check has_last_hour vs last_bar_ny >= 16:00
    print("\n--- Check last_bar_ny vs 16:00 ---")
    lt_16 = sess[sess["last_bar_ny"].dt.hour < 16]
    ge_16 = sess[sess["last_bar_ny"].dt.hour >= 16]
    print(
        f"last_bar_ny hour < 16: {len(lt_16)}, has_last_hour values: {lt_16['has_last_hour'].value_counts().to_dict()}"
    )
    print(
        f"last_bar_ny hour >= 16: {len(ge_16)}, has_last_hour values: {ge_16['has_last_hour'].value_counts().to_dict()}"
    )
    print(
        "Any has_last_hour==True with last_bar_ny < 16:00?",
        ((sess["has_last_hour"]) & (sess["last_bar_ny"].dt.hour < 16)).sum(),
    )
    print(
        "Min last_bar_ny time when has_last_hour==True:",
        sess.loc[sess["has_last_hour"], "last_bar_ny"].dt.time.min(),
    )
    print("Sessions with has_last_hour==True and last_bar_ny time < 16:59:")
    early_full = sess[(sess["has_last_hour"]) & (sess["last_bar_ny"].dt.time < dt.time(16, 59))]
    print(early_full.to_string())

    # Check sessions with real bars (exclude 2018-08-05 where n_bars=1 and not in zn_f)
    valid_zn_sds = sorted(zn_f["sd"].unique())
    print(f"\nTotal sessions with ZN front bars: {len(valid_zn_sds)}")

    # Check evening bar presence for each valid_zn_sd
    # For each session s in valid_zn_sds, check bars in:
    # - evening 18:30 .. 18:45 (ny_date < sd)
    # - overnight 02:44 .. 02:59 (ny_date == sd)
    # - overnight 02:00 .. 02:15 (ny_date == sd)
    # - morning 07:44 .. 07:59 (ny_date == sd)
    # - afternoon 13:00 .. 13:15 and 15:44 .. 15:59 (ny_date == sd)
    by_sd = {}
    for sd_val, g in zn_f.groupby("sd"):
        ev = g[g["ny_date"] < sd_val]
        day = g[g["ny_date"] == sd_val]
        ev_hhmm = ev["hhmm"].to_numpy()
        day_hhmm = day["hhmm"].to_numpy()

        # Entry 18:30 (first bar >= 18:30 within 15 min: 1830..1845)
        e1830_exact = 1830 in ev_hhmm
        e1830_fb = ev_hhmm[(ev_hhmm >= 1830) & (ev_hhmm <= 1845)]
        e1830_any = ev_hhmm[ev_hhmm >= 1830]

        # Exit 02:59 (last bar <= 02:59 within 15 min: 0244..0259)
        x0259_exact = 259 in day_hhmm
        x0259_fb = day_hhmm[(day_hhmm >= 244) & (day_hhmm <= 259)]

        # Entry 02:00 (first bar >= 02:00 within 15 min: 0200..0215)
        e0200_exact = 200 in day_hhmm
        e0200_fb = day_hhmm[(day_hhmm >= 200) & (day_hhmm <= 215)]

        # Exit 07:59 (last bar <= 07:59 within 15 min: 0744..0759)
        x0759_exact = 759 in day_hhmm
        x0759_fb = day_hhmm[(day_hhmm >= 744) & (day_hhmm <= 759)]

        # Afternoon 13:00 and 15:59
        a1300_exact = 1300 in day_hhmm
        a1559_exact = 1559 in day_hhmm
        a1259_exact = 1259 in day_hhmm

        by_sd[sd_val] = {
            "has_ev": len(ev) > 0,
            "ev_min": int(ev_hhmm.min()) if len(ev_hhmm) else -1,
            "e1830_exact": e1830_exact,
            "e1830_ok": len(e1830_fb) > 0,
            "e1830_any_ok": len(e1830_any) > 0,
            "e1830_first": int(e1830_any[0]) if len(e1830_any) else -1,
            "x0259_exact": x0259_exact,
            "x0259_ok": len(x0259_fb) > 0,
            "e0200_exact": e0200_exact,
            "e0200_ok": len(e0200_fb) > 0,
            "x0759_exact": x0759_exact,
            "x0759_ok": len(x0759_fb) > 0,
            "a1300_exact": a1300_exact,
            "a1259_exact": a1259_exact,
            "a1559_exact": a1559_exact,
            "ev_ny_date": ev["ny_date"].iloc[0] if len(ev) else None,
        }
    df_cov = pd.DataFrame.from_dict(by_sd, orient="index")
    print("\n--- ZN BAR COVERAGE SUMMARY (all 3237 sessions) ---")
    for col in (
        "has_ev",
        "e1830_exact",
        "e1830_ok",
        "e1830_any_ok",
        "x0259_exact",
        "x0259_ok",
        "e0200_exact",
        "e0200_ok",
        "x0759_exact",
        "x0759_ok",
        "a1300_exact",
        "a1559_exact",
    ):
        print(f"  {col:14s}: True={int(df_cov[col].sum())}, False={int((~df_cov[col]).sum())}")

    print("\nSessions where e1830_ok is False (all):")
    bad_ev = df_cov[~df_cov["e1830_ok"]]
    for sd_val, row in bad_ev.iterrows():
        print(
            f"  {sd_val} ({pd.Timestamp(sd_val).strftime('%a')}): has_ev={row['has_ev']}, ev_min={row['ev_min']}, e1830_first={row['e1830_first']}"
        )

    print("\nSessions where e1830_exact is False but e1830_ok is True:")
    fb_ev = df_cov[(~df_cov["e1830_exact"]) & (df_cov["e1830_ok"])]
    print(f"  count: {len(fb_ev)}")
    print(fb_ev[["ev_min", "e1830_first"]].head(15))

    print("\nSessions where x0259_ok is False:")
    bad_x = df_cov[~df_cov["x0259_ok"]]
    print(bad_x[["has_ev", "e1830_ok", "x0259_exact", "x0259_ok"]])

    print(
        "\nSessions where x0259_exact is False but x0259_ok is True:",
        int(((~df_cov["x0259_exact"]) & (df_cov["x0259_ok"])).sum()),
    )
    print("Sessions where e0200_ok is False:", int((~df_cov["e0200_ok"]).sum()))
    print("Sessions where x0759_ok is False:", int((~df_cov["x0759_ok"]).sum()))

    # Check gap between signal session t and evening session t+1 (specifically ev_ny_date vs t)
    print("\n--- CONSECUTIVE SESSION TRANSITIONS (t -> t+1) ---")
    # For consecutive sessions in valid_zn_sds:
    anomalies = []
    for i in range(len(valid_zn_sds) - 1):
        t = valid_zn_sds[i]
        t1 = valid_zn_sds[i + 1]
        ev_d = df_cov.loc[t1, "ev_ny_date"]
        gap = (t1 - t).days
        # Expected: Mon-Thu -> next day (gap=1, ev_d == t); Fri -> Mon (gap=3, ev_d == Sun == t+2)
        # Or holiday in between!
        if ev_d is None:
            anomalies.append((t, t1, gap, ev_d, "no_evening"))
        elif t.weekday() < 4 and ev_d != t:
            anomalies.append((t, t1, gap, ev_d, "weekday_ev_not_same_day"))
        elif t.weekday() == 4 and ev_d != t + dt.timedelta(days=2):
            anomalies.append((t, t1, gap, ev_d, "fri_ev_not_sunday"))
    print(f"Total non-standard transitions t -> t+1: {len(anomalies)}")
    for a in anomalies[:40]:
        print(" ", a)

    # Check rolls: on roll days, what is front_symbol in rolls.parquet vs zn_f?
    rolls = pd.read_parquet(d / "rolls.parquet")
    r_zn = rolls[rolls["root"] == "ZN"].copy()
    r_zn["sd"] = pd.to_datetime(r_zn["session_date"]).dt.date
    zn_sym = zn_f.groupby("sd")["symbol"].first()
    r_zn = r_zn.set_index("sd")
    common = sorted(set(r_zn.index) & set(zn_sym.index))
    mismatches = [s for s in common if r_zn.loc[s, "front_symbol"] != zn_sym.loc[s]]
    print(f"\nRoll symbol mismatches between rolls.parquet and zn_f: {len(mismatches)}")
    print("Total ZN roll days (rolled==True):", int(r_zn["rolled"].sum()))

    # Check afternoon 13:00-15:59 on full sessions (has_last_hour==True)
    full_sds = set(sess.loc[sess["has_last_hour"], "sd"]) & set(df_cov.index)
    full_cov = df_cov.loc[sorted(full_sds)]
    print(f"\nFull sessions (has_last_hour==True, in zn_f): {len(full_cov)}")
    print(
        "  a1300_exact False on full sessions:",
        sorted(full_cov[~full_cov["a1300_exact"]].index.tolist()),
    )
    print(
        "  a1559_exact False on full sessions:",
        sorted(full_cov[~full_cov["a1559_exact"]].index.tolist()),
    )


if __name__ == "__main__":
    main()
