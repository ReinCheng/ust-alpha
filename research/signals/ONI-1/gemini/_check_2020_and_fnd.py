"""Inspect 2020-02-27/28 degraded dates, FND trades, 2022 trade count, and B(b) by year."""

import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")
FLOW_DV01 = {"ZT": 40.0, "ZF": 48.0, "ZN": 70.0, "ZB": 150.0, "UB": 230.0}
ZN_DURATION = 6.3


def main() -> None:
    oni1.study_dir()
    zn = oni1.bars_1m("ZN").copy()
    zn["sd"] = pd.to_datetime(zn["session_date"]).dt.date
    zn["ts_ny"] = zn["ts"].dt.tz_convert(NY)

    print("=== 1. 2020-02-27 & 2020-02-28 ZN FRONT BARS ===")
    for target in (dt.date(2020, 2, 27), dt.date(2020, 2, 28)):
        g = zn[(zn["sd"] == target) & zn["is_front"]].sort_values("ts")
        print(f"  {target}: n_bars={len(g)}, min={g['ts_ny'].min()}, max={g['ts_ny'].max()}")
        # Find gaps > 10 minutes
        diffs = g["ts"].diff()
        gaps = g[diffs > pd.Timedelta(minutes=10)]
        for idx in gaps.index:
            pos = g.index.get_loc(idx)
            prev_ts = g.iloc[pos - 1]["ts_ny"]
            cur_ts = g.iloc[pos]["ts_ny"]
            print(f"    gap: {prev_ts} -> {cur_ts} ({diffs.loc[idx]})")

    print("\n=== 2. 2020-02-27 & 2020-02-28 TICKFLOW HOURS ===")
    for root in oni1.FLOW_ROOTS:
        tf = oni1.tickflow_1m(root)
        sd = pd.to_datetime(tf["session_date"]).dt.date
        for target in (dt.date(2020, 2, 27), dt.date(2020, 2, 28)):
            g = tf[sd == target]
            hrs = sorted(g["ts"].dt.tz_convert(NY).dt.hour.unique().tolist())
            aft = g[g["ts"].dt.tz_convert(NY).dt.hour >= 13]
            aft_min = aft["ts"].dt.tz_convert(NY).min() if len(aft) else None
            aft_max = aft["ts"].dt.tz_convert(NY).max() if len(aft) else None
            if root in ("ZN", "UB"):
                print(
                    f"  {root} {target}: hrs={hrs}, aft_rows={len(aft)}, aft_span={aft_min}..{aft_max}"
                )

    print("\n=== 3. THREE FND H1 TRADES: FRONT VS SECOND ===")
    for t1 in (dt.date(2012, 2, 29), dt.date(2014, 2, 28), dt.date(2018, 2, 28)):
        g = zn[zn["sd"] == t1].copy()
        g["ny_date"] = g["ts_ny"].dt.date
        g["hhmm"] = g["ts_ny"].dt.hour * 100 + g["ts_ny"].dt.minute
        for is_f, sub in g.groupby("is_front"):
            ev = sub[
                (sub["ny_date"] < t1) & (sub["hhmm"] >= 1830) & (sub["hhmm"] <= 1845)
            ].sort_values("ts")
            ex = sub[
                (sub["ny_date"] == t1) & (sub["hhmm"] >= 244) & (sub["hhmm"] <= 259)
            ].sort_values("ts")
            tot_vol = int(sub["volume"].sum())
            sym = sub["symbol"].iloc[0]
            ret = (
                1e4
                * (float(ex.iloc[-1]["close"]) - float(ev.iloc[0]["open"]))
                / (float(ev.iloc[0]["open"]) * ZN_DURATION)
                if len(ev) and len(ex)
                else float("nan")
            )
            print(
                f"  {t1} is_front={is_f!s:5s} sym={sym}: total_vol={tot_vol:>9,d}, "
                f"ev_bars={len(ev)}, ex_bars={len(ex)}, long_ret_bp={ret:+.4f}"
            )

    print("\n=== 4. ANNUAL RSV VOLATILITY & EXPANDING SD ===")
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    full_sds = set(sess.loc[sess["has_last_hour"], "sd"])
    num: dict[dt.date, float] = {}
    den: dict[dt.date, float] = {}
    cnt: dict[dt.date, int] = {}
    for root, dv01 in FLOW_DV01.items():
        tf = oni1.tickflow_1m(root)
        tf_ny = tf["ts"].dt.tz_convert(NY)
        sd = pd.to_datetime(tf["session_date"]).dt.date
        m = (tf_ny.dt.hour >= 13) & (tf_ny.dt.hour <= 15)
        for d_val, row in tf.loc[m].groupby(sd[m])[["buy_volume", "sell_volume"]].sum().iterrows():
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0:
                num[d_val] = num.get(d_val, 0.0) + dv01 * float(
                    row["buy_volume"] - row["sell_volume"]
                )
                den[d_val] = den.get(d_val, 0.0) + dv01 * tot
                cnt[d_val] = cnt.get(d_val, 0) + 1
    sds = sorted(s for s in full_sds if cnt.get(s, 0) == 5)
    rsvs = np.array([num[s] / den[s] for s in sds])
    exp_sds = np.array([np.std(rsvs[:i], ddof=1) if i >= 250 else np.nan for i in range(len(rsvs))])
    df_r = pd.DataFrame({"sd": sds, "year": [s.year for s in sds], "rsv": rsvs, "exp_sd": exp_sds})
    df_r["z"] = df_r["rsv"] / df_r["exp_sd"]
    for yr, g in df_r.groupby("year"):
        tr_cnt = int((g["z"].abs() >= 1.28).sum())
        print(
            f"  {yr}: n={len(g):3d}, rsv_sd={g['rsv'].std(ddof=1):.4f}, "
            f"exp_sd_mean={g['exp_sd'].mean():.4f}, |z|>=1.28={tr_cnt:2d} ({100 * tr_cnt / len(g):4.1f}%)"
        )

    print("\n=== 5. CHECK B(b) IN VALIDATION BY YEAR ===")
    zn_f = zn[zn["is_front"]].copy()
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute
    day_b = zn_f[zn_f["ny_date"] == zn_f["sd"]]
    ev_b = zn_f[zn_f["ny_date"] < zn_f["sd"]]
    a13 = (
        day_b[(day_b["hhmm"] >= 1300) & (day_b["hhmm"] <= 1315)]
        .sort_values("ts")
        .groupby("sd")
        .first()
    )
    a15 = (
        day_b[(day_b["hhmm"] >= 1544) & (day_b["hhmm"] <= 1559)]
        .sort_values("ts")
        .groupby("sd")
        .last()
    )
    e18 = (
        ev_b[(ev_b["hhmm"] >= 1830) & (ev_b["hhmm"] <= 1845)]
        .sort_values("ts")
        .groupby("sd")
        .first()
    )
    x02 = (
        day_b[(day_b["hhmm"] >= 244) & (day_b["hhmm"] <= 259)]
        .sort_values("ts")
        .groupby("sd")
        .last()
    )
    real_sds = sorted(s for s in zn_f["sd"].unique() if s != dt.date(2018, 8, 5))
    nxt = {
        s: (
            None
            if s == dt.date(2014, 10, 2)
            else (real_sds[i + 1] if i + 1 < len(real_sds) else None)
        )
        for i, s in enumerate(real_sds)
    }
    b_rows = []
    hist: list[float] = []
    for s in real_sds:
        if s not in full_sds or s not in a13.index or s not in a15.index:
            continue
        ap = (
            1e4
            * (float(a15.loc[s, "close"]) - float(a13.loc[s, "open"]))
            / (float(a13.loc[s, "open"]) * ZN_DURATION)
        )
        zp = ap / float(np.std(hist, ddof=1)) if len(hist) >= 250 else np.nan
        hist.append(ap)
        t1 = nxt[s]
        ret = (
            1e4
            * (float(x02.loc[t1, "close"]) - float(e18.loc[t1, "open"]))
            / (float(e18.loc[t1, "open"]) * ZN_DURATION)
            if (t1 is not None and t1 in e18.index and t1 in x02.index)
            else np.nan
        )
        if np.isfinite(zp) and np.isfinite(ret):
            w = -np.sign(zp) if abs(zp) >= 1.28 else 0.0
            b_rows.append({"sd": s, "year": s.year, "w": w, "gross": w * ret})
    dfb = pd.DataFrame(b_rows)
    for yr, g in dfb.groupby("year"):
        tr = g[g["w"] != 0]
        print(
            f"  {yr}: sess={len(g):3d}, tr={len(tr):2d}, tr_gross={tr['gross'].mean() if len(tr) else float('nan'):+.3f}, sum_gross={tr['gross'].sum():+.2f}"
        )


if __name__ == "__main__":
    main()
