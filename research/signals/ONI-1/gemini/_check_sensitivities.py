"""Check sensitivities, outliers, concentration, by-year, and Benchmark (b) distribution."""

import datetime as dt
import math
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import oni1

NY = ZoneInfo("America/New_York")
FLOW_DV01 = {"ZT": 40.0, "ZF": 48.0, "ZN": 70.0, "ZB": 150.0, "UB": 230.0}
ZN_DURATION = 6.3
DECISION_K = 3.0
THRESHOLD = 1.28
MIN_BURN = 250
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
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def first_notice_date(sym: str, root: str, ref: dt.date) -> dt.date:
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def main() -> None:
    d = oni1.study_dir()
    costs = desk_cost.load(d / "desk_cost.toml")
    cost_zn_rt = costs["ZN"].round_trip_bp(DECISION_K)
    sess = oni1.sessions().copy()
    sess["sd"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sd").reset_index(drop=True)

    zn = oni1.bars_1m("ZN")
    zn_f = zn[zn["is_front"]].copy()
    zn_f["ts_ny"] = zn_f["ts"].dt.tz_convert(NY)
    zn_f["sd"] = pd.to_datetime(zn_f["session_date"]).dt.date
    zn_f["ny_date"] = zn_f["ts_ny"].dt.date
    zn_f["hhmm"] = zn_f["ts_ny"].dt.hour * 100 + zn_f["ts_ny"].dt.minute

    real_zn_sds = sorted(s for s in zn_f["sd"].unique() if s != dt.date(2018, 8, 5))
    next_session: dict[dt.date, dt.date | None] = {}
    for i, s in enumerate(real_zn_sds):
        if s == dt.date(2014, 10, 2):
            next_session[s] = None
        elif i + 1 < len(real_zn_sds):
            next_session[s] = real_zn_sds[i + 1]
        else:
            next_session[s] = None

    ev = zn_f[zn_f["ny_date"] < zn_f["sd"]]
    day_b = zn_f[zn_f["ny_date"] == zn_f["sd"]]
    e1830 = ev[(ev["hhmm"] >= 1830) & (ev["hhmm"] <= 1845)].sort_values("ts").groupby("sd").first()
    x0259 = (
        day_b[(day_b["hhmm"] >= 244) & (day_b["hhmm"] <= 259)]
        .sort_values("ts")
        .groupby("sd")
        .last()
    )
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

    # Check tickflow
    num_13_16: dict[dt.date, float] = {}
    den_13_16: dict[dt.date, float] = {}
    cnt_13_16: dict[dt.date, int] = {}
    num_14_15: dict[dt.date, float] = {}
    den_14_15: dict[dt.date, float] = {}
    cnt_14_15: dict[dt.date, int] = {}
    for root, dv01 in FLOW_DV01.items():
        tf = oni1.tickflow_1m(root)
        tf_ny = tf["ts"].dt.tz_convert(NY)
        sd = pd.to_datetime(tf["session_date"]).dt.date
        hr = tf_ny.dt.hour
        m1 = (hr >= 13) & (hr <= 15)
        for d_val, row in (
            tf.loc[m1].groupby(sd[m1])[["buy_volume", "sell_volume"]].sum().iterrows()
        ):
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0:
                num_13_16[d_val] = num_13_16.get(d_val, 0.0) + dv01 * float(
                    row["buy_volume"] - row["sell_volume"]
                )
                den_13_16[d_val] = den_13_16.get(d_val, 0.0) + dv01 * tot
                cnt_13_16[d_val] = cnt_13_16.get(d_val, 0) + 1
        m2 = hr == 14
        for d_val, row in (
            tf.loc[m2].groupby(sd[m2])[["buy_volume", "sell_volume"]].sum().iterrows()
        ):
            tot = float(row["buy_volume"] + row["sell_volume"])
            if tot > 0:
                num_14_15[d_val] = num_14_15.get(d_val, 0.0) + dv01 * float(
                    row["buy_volume"] - row["sell_volume"]
                )
                den_14_15[d_val] = den_14_15.get(d_val, 0.0) + dv01 * tot
                cnt_14_15[d_val] = cnt_14_15.get(d_val, 0) + 1

    full_sds = set(sess.loc[sess["has_last_hour"], "sd"]) & set(real_zn_sds)
    rows = []
    for s in real_zn_sds:
        is_full = s in full_sds
        rsv = num_13_16[s] / den_13_16[s] if (is_full and cnt_13_16.get(s, 0) == 5) else np.nan
        rsv14 = num_14_15[s] / den_14_15[s] if (is_full and cnt_14_15.get(s, 0) == 5) else np.nan
        if is_full and s in a1300.index and s in a1559.index:
            p13 = float(a1300.loc[s, "open"])
            p16 = float(a1559.loc[s, "close"])
            aft_bp = 1e4 * (p16 - p13) / (p13 * ZN_DURATION)
        else:
            aft_bp = np.nan
        t1 = next_session[s]
        if t1 is not None and t1 in e1830.index and t1 in x0259.index:
            pe = float(e1830.loc[t1, "open"])
            px = float(x0259.loc[t1, "close"])
            ret_h1 = 1e4 * (px - pe) / (pe * ZN_DURATION)
            stress_h1 = (1e4 * (1 / 64) / pe + 1e4 * 2.50 / (pe * 1000.0)) / ZN_DURATION
            sym_t1 = str(e1830.loc[t1, "symbol"])
        else:
            ret_h1 = np.nan
            stress_h1 = np.nan
            sym_t1 = ""
        rows.append(
            {
                "sd": s,
                "t1": t1,
                "is_full": is_full,
                "rsv": rsv,
                "rsv14": rsv14,
                "aft_bp": aft_bp,
                "ret_h1": ret_h1,
                "stress_h1": stress_h1,
                "sym_t1": sym_t1,
                "year": s.year,
            }
        )
    df = pd.DataFrame(rows)

    # Check missing rsv14 / aft_bp on full sessions
    print("=== FULL SESSIONS MISSING rsv / rsv14 / aft_bp ===")
    f = df[df["is_full"]]
    print("Missing rsv:", f[f["rsv"].isna()]["sd"].tolist())
    print("Missing rsv14:", f[f["rsv14"].isna()]["sd"].tolist())
    print("Missing aft_bp:", f[f["aft_bp"].isna()]["sd"].tolist())

    # Check Benchmark (b) aft_bp distribution & extreme values!
    print("\n=== BENCHMARK (b) aft_bp DISTRIBUTION ===")
    ap = f["aft_bp"].dropna()
    print(ap.describe(percentiles=[0.001, 0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99, 0.999]))
    print("Top 10 |aft_bp| dates:")
    top_ap = f.loc[f["aft_bp"].abs().nlargest(10).index, ["sd", "aft_bp", "rsv", "ret_h1"]]
    print(top_ap.to_string(index=False))

    # Expanding z
    def exp_z(ser: pd.Series, ddof: int = 1, demean: bool = False) -> pd.Series:
        vals = ser.to_numpy(dtype=np.float64)
        out = np.full(len(vals), np.nan)
        hist: list[float] = []
        for i, v in enumerate(vals):
            if np.isfinite(v):
                if len(hist) >= MIN_BURN:
                    arr = np.asarray(hist)
                    sd_val = float(arr.std(ddof=ddof))
                    mu = float(arr.mean()) if demean else 0.0
                    if sd_val > 0:
                        out[i] = (v - mu) / sd_val
                hist.append(v)
        return pd.Series(out, index=ser.index)

    df["z"] = exp_z(df["rsv"], ddof=1, demean=False)
    df["z_ddof0"] = exp_z(df["rsv"], ddof=0, demean=False)
    df["z_demean"] = exp_z(df["rsv"], ddof=1, demean=True)
    df["window"] = np.where(df["sd"] <= dt.date(2018, 12, 31), "development", "validation")

    # Check H1 trades on first notice days
    rolls = pd.read_parquet(d / "rolls.parquet")
    r_zn = rolls[rolls["root"] == "ZN"].copy()
    r_zn["sd"] = pd.to_datetime(r_zn["session_date"]).dt.date
    fnd_set = {
        row.sd
        for row in r_zn.itertuples(index=False)
        if str(row.front_symbol)[2] in MONTH_CODE
        and first_notice_date(str(row.front_symbol), "ZN", row.sd) <= row.sd
    }
    h1_tr = df[df["z"].abs().ge(THRESHOLD) & df["ret_h1"].notna()].copy()
    h1_tr["w"] = -np.sign(h1_tr["z"])
    h1_tr["gross"] = h1_tr["w"] * h1_tr["ret_h1"]
    h1_tr["net"] = h1_tr["gross"] - cost_zn_rt
    h1_tr["stress"] = h1_tr["gross"] - h1_tr["stress_h1"]
    h1_tr["on_fnd"] = h1_tr["t1"].isin(fnd_set)
    print(f"\n=== H1 TRADES ON FIRST NOTICE DAY (t+1 in fnd_set): {int(h1_tr['on_fnd'].sum())} ===")
    if h1_tr["on_fnd"].any():
        print(
            h1_tr[h1_tr["on_fnd"]][["sd", "t1", "sym_t1", "w", "gross", "net"]].to_string(
                index=False
            )
        )

    # Check H1 by year & concentration
    print("\n=== H1 BY YEAR ===")
    scored = df[df["z"].notna() & df["ret_h1"].notna()].copy()
    scored["w"] = np.where(scored["z"].abs() >= THRESHOLD, -np.sign(scored["z"]), 0.0)
    scored["gross"] = scored["w"] * scored["ret_h1"]
    scored["net"] = scored["gross"] - np.abs(scored["w"]) * cost_zn_rt
    scored["stress"] = scored["gross"] - np.abs(scored["w"]) * scored["stress_h1"]

    for yr, g in scored.groupby("year"):
        tr = g[g["w"] != 0]
        print(
            f"  {yr}: sess={len(g):3d} tr={len(tr):2d} (L={int((tr['w'] > 0).sum()):2d} S={int((tr['w'] < 0).sum()):2d}) | "
            f"tr_gross={tr['gross'].mean():+.3f} tr_net={tr['net'].mean():+.3f} tr_str={tr['stress'].mean():+.3f} | "
            f"day_net={g['net'].mean():+.4f} nw_t={nw_t(g['net'].to_numpy()):+.2f} HR={100 * (tr['net'] > 0).mean():4.1f}%"
        )

    print("\n=== CONCENTRATION & LOYO ===")
    for win in ("development", "validation"):
        g = scored[scored["window"] == win]
        tr = g[g["w"] != 0]
        best = tr.loc[tr["net"].idxmax()]
        worst = tr.loc[tr["net"].idxmin()]
        m_no_best = tr.drop(best.name)["net"].mean()
        m_no_worst = tr.drop(worst.name)["net"].mean()
        loyo = []
        for yr in sorted(g["year"].unique()):
            sub = g[g["year"] != yr]
            loyo.append((int(yr), nw_t(sub["net"].to_numpy())))
        print(f"  {win}:")
        print(
            f"    best trade : {best['sd']} (t1={best['t1']}, w={best['w']:+.0f}, net={best['net']:+.3f} bp) -> tr_mean_wo_best={m_no_best:+.3f}"
        )
        print(
            f"    worst trade: {worst['sd']} (t1={worst['t1']}, w={worst['w']:+.0f}, net={worst['net']:+.3f} bp) -> tr_mean_wo_worst={m_no_worst:+.3f}"
        )
        print(
            f"    LOYO NW t  : min={min(t for _, t in loyo):+.2f} (drop {min(loyo, key=lambda x: x[1])[0]}), max={max(t for _, t in loyo):+.2f} (drop {max(loyo, key=lambda x: x[1])[0]})"
        )

    # Check sensitivities: ddof0, demean, include-half-days-as-zero
    print("\n=== SENSITIVITIES (DEV / VAL) ===")
    for label, zcol in [
        ("ddof=1 raw (literal)", "z"),
        ("ddof=0 raw", "z_ddof0"),
        ("ddof=1 demeaned", "z_demean"),
    ]:
        for win in ("development", "validation"):
            g = df[(df["window"] == win) & df[zcol].notna() & df["ret_h1"].notna()]
            w = np.where(g[zcol].abs() >= THRESHOLD, -np.sign(g[zcol]), 0.0)
            net = w * g["ret_h1"].to_numpy() - np.abs(w) * cost_zn_rt
            snet = w * g["ret_h1"].to_numpy() - np.abs(w) * g["stress_h1"].to_numpy()
            tr = w != 0
            print(
                f"  {label:22s} | {win[:3]} | tr={tr.sum():3d} tr_net={net[tr].mean():+.4f} tr_str={snet[tr].mean():+.4f} nw_t={nw_t(net):+.2f}"
            )

    # Sensitivity: what if daily series includes ALL post-burn sessions (including half-days & missing-bar days as 0)?
    first_scored_date = scored["sd"].min()
    print(f"\nFirst scored session date: {first_scored_date}")
    for win in ("development", "validation"):
        g_all = df[(df["window"] == win) & (df["sd"] >= first_scored_date)]
        w = np.where(
            (g_all["z"].abs() >= THRESHOLD) & g_all["ret_h1"].notna(),
            -np.sign(g_all["z"].fillna(0)),
            0.0,
        )
        r = g_all["ret_h1"].fillna(0.0).to_numpy()
        net = w * r - np.abs(w) * cost_zn_rt
        print(
            f"  All sessions post-burn (0 on half/miss) | {win[:3]} | sess={len(g_all)} tr={(w != 0).sum()} day_net={net.mean():+.4f} nw_t={nw_t(net):+.2f}"
        )

    # Check extreme overnight moves (any single-bar spike or degraded date in trades?)
    dc = pd.read_parquet(d / "dataset_condition.parquet")
    deg_dates = set(pd.to_datetime(dc.loc[dc["condition"] != "available", "date"]).dt.date)
    tr_deg = h1_tr[h1_tr["sd"].isin(deg_dates) | h1_tr["t1"].isin(deg_dates)]
    print(f"\n=== H1 TRADES ON DEGRADED DATES (sd or t1): {len(tr_deg)} ===")
    if len(tr_deg):
        print(tr_deg[["sd", "t1", "window", "w", "gross", "net"]].to_string(index=False))

    # Check top 10 largest |ret_h1| among H1 trades
    print("\n=== TOP 10 LARGEST |net| H1 TRADES ===")
    top_tr = h1_tr.loc[
        h1_tr["net"].abs().nlargest(10).index, ["sd", "t1", "window", "z", "w", "gross", "net"]
    ]
    print(top_tr.to_string(index=False))

    # Check fallback bars used in H1 trades
    fb_entry = e1830["hhmm"] > 1830
    fb_exit = x0259["hhmm"] < 259
    h1_tr["fb_entry"] = h1_tr["t1"].map(fb_entry)
    h1_tr["fb_exit"] = h1_tr["t1"].map(fb_exit)
    print("\n=== FALLBACK BAR USAGE IN H1 TRADES ===")
    for win in ("development", "validation"):
        sub = h1_tr[h1_tr["window"] == win]
        print(
            f"  {win}: trades={len(sub)}, fb_entry={int(sub['fb_entry'].sum())}, fb_exit={int(sub['fb_exit'].sum())}"
        )


if __name__ == "__main__":
    main()
