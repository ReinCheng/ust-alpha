"""Prototype script to verify ONI-1 edge cases, OFI-1b rebuild, and preliminary results."""

import datetime as dt
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")
REPO_ROOT = Path(__file__).resolve().parents[4]
FLOW_DV01 = {"ZT": 40.0, "ZF": 48.0, "ZN": 70.0, "ZB": 150.0, "UB": 230.0}
ZN_DURATION = 6.3
ZN_FACE = 100_000.0
ZF_DURATION = 4.1
DECISION_K = 3.0
THRESHOLD = 1.28
MIN_BURN = 250
VENDOR_GAP_DATES = {dt.date(2014, 10, 3)}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}


def nw_t(x: np.ndarray) -> float:
    v = np.asarray(x, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        w = 1.0 - k / (lag + 1.0)
        s += 2.0 * w * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def first_notice_date(sym: str, root: str, ref: dt.date) -> dt.date:
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def check_first_notice_zn() -> None:
    d = oni1.study_dir()
    rolls = pd.read_parquet(d / "rolls.parquet")
    r = rolls[rolls["root"] == "ZN"].copy()
    r["sd"] = pd.to_datetime(r["session_date"]).dt.date
    after_fnd = []
    for row in r.itertuples(index=False):
        sym = str(row.front_symbol)
        if sym[2] in MONTH_CODE:
            fnd = first_notice_date(sym, "ZN", row.sd)
            if row.sd >= fnd:
                after_fnd.append((row.sd, sym, fnd, row.second_symbol))
    print(f"ZN front sessions on/after first notice day: {len(after_fnd)}")
    if after_fnd:
        print("  sample:", after_fnd[:10])


def build_ofi1b_daily(cost_zf_rt: float) -> pd.Series:
    """Rebuild OFI-1b (merged v01 from OFI-1 HOLDOUT.md) on the ONI-1 extract."""
    d = oni1.study_dir()
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    # OFI-1 trading days: regular sessions with bar >= 14:59 on own date
    # In ONI-1 sessions table, has_last_hour == True (and in zn/zf bars) gives 2142 dev + 1001 val!
    rolls = pd.read_parquet(d / "rolls.parquet")
    fc = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    fomc_dates = set(pd.to_datetime(fc.loc[fc["scheduled"] == 1, "date"]).dt.date)

    # Get ZF bars (front or second from first notice)
    zf_bars = oni1.bars_1m("ZF").copy()
    zf_bars["sd"] = pd.to_datetime(zf_bars["session_date"]).dt.date
    zf_bars["ts_ny"] = zf_bars["ts"].dt.tz_convert(NY)
    zf_bars["ny_date"] = zf_bars["ts_ny"].dt.date
    zf_bars = zf_bars[zf_bars["ny_date"] == zf_bars["sd"]]

    # Trading days matching OFI-1: has_last_hour and present in zf_bars
    valid_days = sorted(set(sess.loc[sess["has_last_hour"], "sd"]) & set(zf_bars["sd"].unique()))
    day_idx = {day: i for i, day in enumerate(valid_days)}
    n_days = len(valid_days)
    n_min = 540  # 07:00 .. 15:59

    # Traded contract for ZF
    r_zf = rolls[rolls["root"] == "ZF"].copy()
    r_zf["sd"] = pd.to_datetime(r_zf["session_date"]).dt.date
    r_zf = r_zf.set_index("sd")
    zf_iid: dict[dt.date, int] = {}
    for day in valid_days:
        if day in r_zf.index and pd.notna(r_zf.loc[day, "front_id"]):
            sym = str(r_zf.loc[day, "front_symbol"])
            iid = r_zf.loc[day, "front_id"]
            if sym[2] in MONTH_CODE and first_notice_date(sym, "ZF", day) <= day:
                iid = r_zf.loc[day, "second_id"]
            if pd.notna(iid):
                zf_iid[day] = int(iid)

    zf_b = zf_bars[zf_bars["sd"].map(zf_iid) == zf_bars["instrument_id"]].copy()
    zf_b["k"] = zf_b["ts_ny"].dt.hour * 60 + zf_b["ts_ny"].dt.minute - 420
    zf_b = zf_b[(zf_b["k"] >= 0) & (zf_b["k"] < n_min)]
    zf_open = np.full((n_days, n_min), np.nan)
    zf_close = np.full((n_days, n_min), np.nan)
    ri = zf_b["sd"].map(day_idx).to_numpy()
    ci = zf_b["k"].to_numpy()
    zf_open[ri, ci] = zf_b["open"].to_numpy()
    zf_close[ri, ci] = zf_b["close"].to_numpy()
    ffclose = pd.DataFrame(zf_close).ffill(axis=1).to_numpy()

    # Forward 10-min return on ZF (entry open[k], exit open[k+10] else ffclose[k+9])
    h = 10
    op_next = np.full((n_days, n_min), np.nan)
    op_next[:, : n_min - h] = zf_open[:, h:]
    ff_prev = np.full((n_days, n_min), np.nan)
    ff_prev[:, : n_min - h] = ffclose[:, h - 1 : n_min - 1]
    ex = np.where(np.isfinite(op_next), op_next, ff_prev)
    fwd_zf_bp = 1e4 * (ex / zf_open - 1.0) / ZF_DURATION

    # Build 10-min signed volume z-score per root (trailing 20-day same-clock RMS)
    # Wait: OFI-1b uses front (or second after FND) or all contracts? Let's check!
    # In OFI-1/claude/study.py, each root grid uses traded_contract (front or second from FND),
    # and in oni1 extract rolls.parquet has ZT, ZF, ZN, ZB (not UB!). For UB, tickflow_1m has is_front!
    z_sum = np.zeros((n_days, n_min), dtype=np.float64)
    z_cnt = np.zeros((n_days, n_min), dtype=np.int32)
    lb = 10
    for root in oni1.FLOW_ROOTS:
        tf = oni1.tickflow_1m(root)
        tf_sd = pd.to_datetime(tf["session_date"]).dt.date
        # Use is_front (matches traded_contract since volume rolls before FND - we'll verify!)
        tf_f = tf[tf["is_front"]].copy()
        tf_f["sd"] = tf_sd[tf_f.index]
        tf_f = tf_f[tf_f["sd"].isin(day_idx)]
        tf_ny = tf_f["ts"].dt.tz_convert(NY)
        k_arr = (tf_ny.dt.hour * 60 + tf_ny.dt.minute - 420).to_numpy()
        ok = (k_arr >= 0) & (k_arr < n_min) & (tf_ny.dt.date == tf_f["sd"]).to_numpy()
        tf_f = tf_f[ok]
        k_arr = k_arr[ok]
        r_arr = tf_f["sd"].map(day_idx).to_numpy()
        net = np.zeros((n_days, n_min), dtype=np.float64)
        net[r_arr, k_arr] = (tf_f["buy_volume"] - tf_f["sell_volume"]).to_numpy()
        cn = np.cumsum(np.pad(net, ((0, 0), (1, 0))), axis=1)
        ks = np.arange(n_min)
        lo = np.clip(ks - lb, 0, None)
        s10 = cn[:, ks] - cn[:, lo]
        s10[:, :lb] = np.nan
        # Trailing 20-day same-clock RMS (strictly earlier days, min 10 days)
        s2 = s10 * s10
        df_s2 = pd.DataFrame(s2)
        rms = np.sqrt(df_s2.shift(1).rolling(20, min_periods=10).mean().to_numpy())
        with np.errstate(divide="ignore", invalid="ignore"):
            zr = np.where((rms > 0) & np.isfinite(s10), s10 / rms, np.nan)
        ok_z = np.isfinite(zr)
        z_sum += np.where(ok_z, zr, 0.0)
        z_cnt += ok_z.astype(np.int32)

    with np.errstate(divide="ignore", invalid="ignore"):
        strip_score = np.where(z_cnt >= 4, z_sum / z_cnt, np.nan)

    # Trade: 08:35 (k=95) .. 14:55 (k=475); block 13:59 (k=419) .. 14:55 (k=475) on FOMC days
    daily_net = np.zeros(n_days, dtype=np.float64)
    n_trades_dev = 0
    n_trades_val = 0
    for i, day in enumerate(valid_days):
        is_fomc = day in fomc_dates
        k = 95
        while k <= 475:
            if is_fomc and k >= 419:
                break
            sc = strip_score[i, k]
            if np.isfinite(sc) and abs(sc) >= 3.0 and np.isfinite(fwd_zf_bp[i, k]):
                side = -1.0 if sc > 0 else 1.0
                daily_net[i] += side * fwd_zf_bp[i, k] - cost_zf_rt
                if day <= dt.date(2018, 12, 31):
                    n_trades_dev += 1
                else:
                    n_trades_val += 1
                k += h
            else:
                k += 1

    ser = pd.Series(daily_net, index=valid_days, name="ofi1b_net_bp")
    dev_s = ser.loc[[d_ for d_ in valid_days if d_ <= dt.date(2018, 12, 31)]]
    val_s = ser.loc[[d_ for d_ in valid_days if d_ >= dt.date(2019, 1, 1)]]
    print("\n=== OFI-1b REBUILD VERIFICATION ===")
    print(
        f"  Dev: days={len(dev_s)}, trades/day={n_trades_dev / len(dev_s):.3f}, "
        f"daily_net={dev_s.mean():+.4f} bp, NW t={nw_t(dev_s.to_numpy()):.2f} "
        f"(OFI-1 FINAL: days=2142, trades/day=0.67, daily_net=+0.056, NW t=4.01)"
    )
    print(
        f"  Val: days={len(val_s)}, trades/day={n_trades_val / len(val_s):.3f}, "
        f"daily_net={val_s.mean():+.4f} bp, NW t={nw_t(val_s.to_numpy()):.2f} "
        f"(OFI-1 FINAL: days=1001, trades/day=0.59, daily_net=+0.013, NW t=0.54)"
    )
    return ser


def main() -> None:
    check_first_notice_zn()
    costs = desk_cost.load(oni1.study_dir() / "desk_cost.toml")
    cost_zn_rt = costs["ZN"].round_trip_bp(DECISION_K)
    cost_zf_rt = costs["ZF"].round_trip_bp(DECISION_K)

    # 1. Sessions and ZN bars
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sd").reset_index(drop=True)

    zn = oni1.bars_1m("ZN")
    zn_f = zn[zn["is_front"]].copy()
    zn_f["ts_ny"] = zn_f["ts"].dt.tz_convert(NY)
    zn_f["sd"] = pd.to_datetime(zn_f["session_date"]).dt.date
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute

    # Exclude phantom Sunday 2018-08-05 (1 bar at 17:59 ET)
    real_zn_sds = sorted(s for s in zn_f["sd"].unique() if s != dt.date(2018, 8, 5))
    next_session: dict[dt.date, dt.date | None] = {}
    for i, s in enumerate(real_zn_sds):
        if s == dt.date(2014, 10, 2):
            # 2014-10-03 is a Databento vendor gap (payrolls Friday)
            next_session[s] = None
        elif i + 1 < len(real_zn_sds):
            next_session[s] = real_zn_sds[i + 1]
        else:
            next_session[s] = None  # 2022-12-30 -> holdout

    # Extract key ZN front bar prices per session (vectorized)
    ev = zn_f[zn_f["ny_date"] < zn_f["sd"]]
    day_b = zn_f[zn_f["ny_date"] == zn_f["sd"]]

    # Entry 18:30..18:45 open (first bar >= 18:30 within 15m)
    e1830 = ev[(ev["hhmm"] >= 1830) & (ev["hhmm"] <= 1845)].sort_values("ts").groupby("sd").first()
    # Exit 02:44..02:59 close (last bar <= 02:59 within 15m)
    x0259 = (
        day_b[(day_b["hhmm"] >= 244) & (day_b["hhmm"] <= 259)]
        .sort_values("ts")
        .groupby("sd")
        .last()
    )
    # Entry 02:00..02:15 open (S2)
    e0200 = (
        day_b[(day_b["hhmm"] >= 200) & (day_b["hhmm"] <= 215)]
        .sort_values("ts")
        .groupby("sd")
        .first()
    )
    # Exit 07:44..07:59 close (S3)
    x0759 = (
        day_b[(day_b["hhmm"] >= 744) & (day_b["hhmm"] <= 759)]
        .sort_values("ts")
        .groupby("sd")
        .last()
    )
    # Afternoon 13:00..13:15 open & 15:44..15:59 close (Benchmark b)
    a1300 = (
        day_b[(day_b["hhmm"] >= 1300) & (day_b["hhmm"] <= 1315)]
        .sort_values("ts")
        .groupby("sd")
        .first()
    )
    a1559 = (
        day_b[(day_b["hhmm"] >= 1544) & (day_b["hhmm"] <= 1559)]
        .sort_values("ts")
        .groupby("sd")
        .last()
    )

    # 2. Compute flow RSV (13:00-15:59 strip, 13:00-15:59 ZN-only, 14:00-14:59 strip)
    num_13_16: dict[dt.date, float] = {}
    den_13_16: dict[dt.date, float] = {}
    cnt_13_16: dict[dt.date, int] = {}
    num_14_15: dict[dt.date, float] = {}
    den_14_15: dict[dt.date, float] = {}
    cnt_14_15: dict[dt.date, int] = {}
    rsv_zn_only: dict[dt.date, float] = {}

    for root, dv01 in FLOW_DV01.items():
        tf = oni1.tickflow_1m(root)
        tf_ny = tf["ts"].dt.tz_convert(NY)
        sd = pd.to_datetime(tf["session_date"]).dt.date
        hr = tf_ny.dt.hour
        # Verify ts_ny.date == session_date
        assert (tf_ny.dt.date == sd).all(), f"date mismatch in {root}"

        # 13:00-15:59
        m1 = (hr >= 13) & (hr <= 15)
        g1 = tf.loc[m1].groupby(sd[m1])[["buy_volume", "sell_volume"]].sum()
        for d_val, row in g1.iterrows():
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0:
                net_v = float(row["buy_volume"] - row["sell_volume"])
                num_13_16[d_val] = num_13_16.get(d_val, 0.0) + dv01 * net_v
                den_13_16[d_val] = den_13_16.get(d_val, 0.0) + dv01 * tot
                cnt_13_16[d_val] = cnt_13_16.get(d_val, 0) + 1
                if root == "ZN":
                    rsv_zn_only[d_val] = net_v / tot

        # 14:00-14:59
        m2 = hr == 14
        g2 = tf.loc[m2].groupby(sd[m2])[["buy_volume", "sell_volume"]].sum()
        for d_val, row in g2.iterrows():
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0:
                net_v = float(row["buy_volume"] - row["sell_volume"])
                num_14_15[d_val] = num_14_15.get(d_val, 0.0) + dv01 * net_v
                den_14_15[d_val] = den_14_15.get(d_val, 0.0) + dv01 * tot
                cnt_14_15[d_val] = cnt_14_15.get(d_val, 0) + 1

    # Assemble session table
    full_sds = set(sess.loc[sess["has_last_hour"], "sd"]) & set(real_zn_sds)
    rows = []
    for s in real_zn_sds:
        is_full = s in full_sds
        rsv = num_13_16[s] / den_13_16[s] if (is_full and cnt_13_16.get(s, 0) == 5) else np.nan
        rsv14 = num_14_15[s] / den_14_15[s] if (is_full and cnt_14_15.get(s, 0) == 5) else np.nan
        rsvzn = rsv_zn_only[s] if (is_full and s in rsv_zn_only) else np.nan

        # Afternoon ZN yield change (bp): positive = yields rose (price fell)
        if is_full and s in a1300.index and s in a1559.index:
            p13 = float(a1300.loc[s, "open"])
            p16 = float(a1559.loc[s, "close"])
            aft_price_bp = 1e4 * (p16 - p13) / (p13 * ZN_DURATION)
        else:
            aft_price_bp = np.nan

        t1 = next_session[s]
        if t1 is not None and t1 in e1830.index and t1 in x0259.index:
            assert e1830.loc[t1, "instrument_id"] == x0259.loc[t1, "instrument_id"]
            pe = float(e1830.loc[t1, "open"])
            px = float(x0259.loc[t1, "close"])
            ret_h1 = 1e4 * (px - pe) / (pe * ZN_DURATION)
            stress_h1 = (1e4 * (1 / 64) / pe + 1e4 * 2.50 / (pe * 1000.0)) / ZN_DURATION
        else:
            ret_h1 = np.nan
            stress_h1 = np.nan

        if t1 is not None and t1 in e0200.index and t1 in x0259.index:
            pe2 = float(e0200.loc[t1, "open"])
            px2 = float(x0259.loc[t1, "close"])
            ret_s2 = 1e4 * (px2 - pe2) / (pe2 * ZN_DURATION)
            stress_s2 = (1e4 * (1 / 64) / pe2 + 1e4 * 2.50 / (pe2 * 1000.0)) / ZN_DURATION
        else:
            ret_s2 = np.nan
            stress_s2 = np.nan

        if t1 is not None and t1 in e1830.index and t1 in x0759.index:
            pe3 = float(e1830.loc[t1, "open"])
            px3 = float(x0759.loc[t1, "close"])
            ret_s3 = 1e4 * (px3 - pe3) / (pe3 * ZN_DURATION)
            stress_s3 = (1e4 * (1 / 64) / pe3 + 1e4 * 2.50 / (pe3 * 1000.0)) / ZN_DURATION
        else:
            ret_s3 = np.nan
            stress_s3 = np.nan

        rows.append(
            {
                "sd": s,
                "t1": t1,
                "is_full": is_full,
                "rsv": rsv,
                "rsv14": rsv14,
                "rsvzn": rsvzn,
                "aft_price_bp": aft_price_bp,
                "ret_h1": ret_h1,
                "stress_h1": stress_h1,
                "ret_s2": ret_s2,
                "stress_s2": stress_s2,
                "ret_s3": ret_s3,
                "stress_s3": stress_s3,
            }
        )

    df = pd.DataFrame(rows)

    # Expanding sd (strictly earlier valid observations, min 250)
    def expanding_z(series: pd.Series) -> pd.Series:
        vals = series.to_numpy(dtype=np.float64)
        out = np.full(len(vals), np.nan)
        hist: list[float] = []
        for i, v in enumerate(vals):
            if np.isfinite(v):
                if len(hist) >= MIN_BURN:
                    sd_val = float(np.std(hist, ddof=1))
                    if sd_val > 0:
                        out[i] = v / sd_val
                hist.append(v)
        return pd.Series(out, index=series.index)

    df["z"] = expanding_z(df["rsv"])
    df["z14"] = expanding_z(df["rsv14"])
    df["zzn"] = expanding_z(df["rsvzn"])
    df["z_price"] = expanding_z(df["aft_price_bp"])
    df["window"] = np.where(df["sd"] <= dt.date(2018, 12, 31), "development", "validation")

    # Check edge dates: 2014-10-02, 2018-08-03, 2022-12-30, and any full session where z is valid but ret_h1 is NaN
    print("\n=== EDGE DATES CHECK ===")
    for ed in [dt.date(2014, 10, 2), dt.date(2018, 8, 3), dt.date(2022, 12, 30)]:
        print(
            df[df["sd"] == ed][["sd", "t1", "is_full", "rsv", "z", "ret_h1"]].to_string(index=False)
        )

    miss_ret = df[df["z"].notna() & df["ret_h1"].isna()]
    print(f"\nFull post-burn sessions with valid z but missing H1 return ({len(miss_ret)}):")
    print(miss_ret[["sd", "t1", "window", "z"]].to_string(index=False))

    # Check RSV mean and sd in dev / val
    print("\n=== RSV DISTRIBUTION ===")
    for w in ("development", "validation"):
        sub = df[(df["window"] == w) & df["z"].notna()]
        print(
            f"  {w}: valid_z={len(sub)}, rsv_mean={sub['rsv'].mean():+.5f}, rsv_sd={sub['rsv'].std(ddof=1):.5f}, "
            f"|z|>=1.28: {(sub['z'].abs() >= THRESHOLD).sum()} ({100 * (sub['z'].abs() >= THRESHOLD).mean():.1f}%), "
            f"corr(rsv, aft_price_bp)={sub['rsv'].corr(sub['aft_price_bp']):+.4f}"
        )

    # Score H1, Benchmarks, and Secondaries
    print("\n=== PRELIMINARY RESULTS (ON SCORED FULL SESSIONS WITH VALID RETURN) ===")

    def eval_rule(
        name: str, w_col: np.ndarray, ret_col: np.ndarray, stress_col: np.ndarray, mask: np.ndarray
    ) -> None:
        for win in ("development", "validation"):
            m = mask & (df["window"].to_numpy() == win)
            w = w_col[m]
            r = ret_col[m]
            st = stress_col[m]
            gross = w * r
            net = gross - np.abs(w) * cost_zn_rt
            snet = gross - np.abs(w) * st
            tr = np.abs(w) > 0
            n_sess = int(m.sum())
            n_tr = int(tr.sum())
            long_sh = float((w[tr] > 0).mean()) if n_tr else math.nan
            mg_tr = float(gross[tr].mean()) if n_tr else math.nan
            mn_tr = float(net[tr].mean()) if n_tr else math.nan
            ms_tr = float(snet[tr].mean()) if n_tr else math.nan
            mn_d = float(net.mean()) if n_sess else math.nan
            t_d = nw_t(net)
            t_s = nw_t(snet)
            sd_d = float(net.std(ddof=1)) if n_sess > 1 else math.nan
            sr = mn_d / sd_d * math.sqrt(252.0) if sd_d > 0 else math.nan
            hr = float((net[tr] > 0).mean()) if n_tr else math.nan
            print(
                f"  {name:18s} | {win[:3]} | sess={n_sess:4d} tr={n_tr:4d} (L={100 * long_sh:4.1f}%) | "
                f"tr_gross={mg_tr:+.3f} tr_net={mn_tr:+.3f} tr_str={ms_tr:+.3f} | "
                f"day_net={mn_d:+.4f} nw_t={t_d:+.2f} (str_t={t_s:+.2f}) SR={sr:+.2f} HR={100 * hr:4.1f}%"
            )

    z = df["z"].to_numpy()
    ret1 = df["ret_h1"].to_numpy()
    str1 = df["stress_h1"].to_numpy()
    ok1 = np.isfinite(z) & np.isfinite(ret1)

    w_h1 = np.where(np.abs(z) >= THRESHOLD, -np.sign(z), 0.0)
    eval_rule("H1 base", w_h1, ret1, str1, ok1)

    # S1: long only (z <= -1.28)
    w_s1 = np.where(z <= -THRESHOLD, 1.0, 0.0)
    eval_rule("S1 long-only", w_s1, ret1, str1, ok1)

    # S2: 02:00-03:00
    ret2 = df["ret_s2"].to_numpy()
    str2 = df["stress_s2"].to_numpy()
    ok2 = np.isfinite(z) & np.isfinite(ret2)
    eval_rule("S2 0200-0300", w_h1, ret2, str2, ok2)

    # S3: exit 08:00
    ret3 = df["ret_s3"].to_numpy()
    str3 = df["stress_s3"].to_numpy()
    ok3 = np.isfinite(z) & np.isfinite(ret3)
    eval_rule("S3 exit0800", w_h1, ret3, str3, ok3)

    # S4: ZN flow
    zzn = df["zzn"].to_numpy()
    ok4 = np.isfinite(zzn) & np.isfinite(ret1)
    w_s4 = np.where(np.abs(zzn) >= THRESHOLD, -np.sign(zzn), 0.0)
    eval_rule("S4 zn-flow", w_s4, ret1, str1, ok4)

    # S5: 14:00-14:59
    z14 = df["z14"].to_numpy()
    ok5 = np.isfinite(z14) & np.isfinite(ret1)
    w_s5 = np.where(np.abs(z14) >= THRESHOLD, -np.sign(z14), 0.0)
    eval_rule("S5 1400-1500", w_s5, ret1, str1, ok5)

    # S6: continuous
    w_s6 = np.clip(-z / 2.0, -1.0, 1.0)
    eval_rule("S6 continuous", w_s6, ret1, str1, ok1)

    # Benchmark (b): price fade
    zp = df["z_price"].to_numpy()
    okb = np.isfinite(zp) & np.isfinite(ret1)
    w_b = np.where(np.abs(zp) >= THRESHOLD, -np.sign(zp), 0.0)
    eval_rule("B(b) price-fade", w_b, ret1, str1, okb)

    # Benchmark (c): always long
    w_c = np.ones_like(z)
    eval_rule("B(c) always-long", w_c, ret1, str1, ok1)

    # H1 minus B(b) on common sessions
    print("\n=== H1 MINUS B(b) ===")
    ok_common = ok1 & okb
    net_h1 = w_h1 * ret1 - np.abs(w_h1) * cost_zn_rt
    net_b = w_b * ret1 - np.abs(w_b) * cost_zn_rt
    for win in ("development", "validation"):
        m = ok_common & (df["window"].to_numpy() == win)
        diff = net_h1[m] - net_b[m]
        print(f"  {win}: n={m.sum()}, mean_diff={diff.mean():+.4f} bp/day, nw_t={nw_t(diff):+.2f}")

    # Long vs Short separately for H1
    print("\n=== H1 LONG VS SHORT ===")
    for win in ("development", "validation"):
        m = ok1 & (df["window"].to_numpy() == win)
        for side_name, side_val in [("long", 1.0), ("short", -1.0)]:
            ws = np.where(w_h1 == side_val, side_val, 0.0)
            tr = ws[m] != 0
            g = ws[m] * ret1[m]
            nt = g - np.abs(ws[m]) * cost_zn_rt
            print(
                f"  {win[:3]} {side_name:5s}: tr={tr.sum():3d}, tr_gross={g[tr].mean():+.3f}, "
                f"tr_net={nt[tr].mean():+.3f}, day_net={nt.mean():+.4f}, nw_t={nw_t(nt):+.2f}"
            )

    # Share of H1 P&L earned in 02:00-03:00
    print("\n=== DIAGNOSTIC: SHARE OF H1 P&L IN 02:00-03:00 ===")
    ok_both = ok1 & np.isfinite(ret2)
    for win in ("development", "validation"):
        m = ok_both & (df["window"].to_numpy() == win) & (w_h1 != 0)
        tot_gross = float((w_h1[m] * ret1[m]).sum())
        sub_gross = float((w_h1[m] * ret2[m]).sum())
        print(
            f"  {win}: trades={m.sum()}, total_gross_1830_0300={tot_gross:+.2f} bp "
            f"(mean {tot_gross / m.sum():+.3f}), gross_0200_0300={sub_gross:+.2f} bp "
            f"(mean {sub_gross / m.sum():+.3f}), share={100 * sub_gross / tot_gross:.1f}%"
        )

    # Check OFI-1b rebuild & correlation
    ofi_ser = build_ofi1b_daily(cost_zf_rt)
    df_h1 = pd.Series(net_h1, index=df["sd"])
    for win in ("development", "validation"):
        m = ok1 & (df["window"].to_numpy() == win)
        s_h1 = df_h1.iloc[m]
        common_idx = s_h1.index.intersection(ofi_ser.index)
        corr_val = s_h1.loc[common_idx].corr(ofi_ser.loc[common_idx])
        print(f"  Daily P&L corr(ONI-1 H1, OFI-1b) [{win}]: n={len(common_idx)}, r={corr_val:+.4f}")


if __name__ == "__main__":
    main()
