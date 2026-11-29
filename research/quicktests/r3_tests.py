"""Round-3 quick tests: one function per idea, each returns a small result table.

Exploratory only: the 2025-08..2026-11 panel was seen by earlier research and its holdout is
consumed. A "pass" means "worth a pre-registered test on new data", nothing more. Returns are mid
returns in bps of price (pbps); the round-trip aggressive cost on ZN is ~1.4 pbps (one tick).
Every signal below uses only bars ending at or before t; targets are the panel's forward mid
returns that start at t.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ustalpha.data.events import load_events
from ustalpha.eval.quick import mean_test

NY = "America/New_York"


def _mt(x: pd.Series) -> dict[str, float]:
    m = mean_test(x)
    return {"mean": round(m.mean, 3), "t": round(m.t, 2), "n": m.n, "hit": round(m.hit_rate, 3)}


def _day_mean(df: pd.DataFrame, col: str) -> pd.Series:
    return df.groupby("day")[col].mean()


def _slot_trailing(d: pd.DataFrame, col: str, q: float | None) -> pd.DataFrame:
    """Per (day, half-hour slot): trailing 20-day stat of the daily slot median, previous days only.

    q=None gives the trailing median; otherwise the trailing q-quantile. Long format (day, slot, v).
    """
    wide = d.pivot_table(index="day", columns="slot", values=col, aggfunc="median")
    roll = wide.rolling(20, min_periods=10)
    stat = (roll.median() if q is None else roll.quantile(q)).shift(1)
    return stat.reset_index().melt(id_vars="day", var_name="slot", value_name="v").dropna()


# --------------------------------------------------------------------------------------------
def gk115_ofi_after_big_move(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """GK-115: after a large 5-minute move, does the 1-minute OFI signal predict more strongly?

    Signal: sign(ofi_norm_1m) at t; condition: |5m mid move| above its trailing 20-day 90th pct.
    Target: fwd 5m mid return signed by the OFI sign.
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc").copy()
    d["mv5"] = d.groupby("day")["mid_px"].transform(lambda s: 1e4 * np.log(s / s.shift(5))).abs()
    # trailing threshold from previous days only (daily 90th pct, shifted one day)
    q = d.groupby("day")["mv5"].quantile(0.9).rolling(20, min_periods=10).median().shift(1)
    d["thr"] = d["day"].map(q)
    d["sig"] = np.sign(d["ofi_norm_1m"])
    d["y"] = d["sig"] * d["fwd_mid_5m_bps"]
    d = d.dropna(subset=["thr", "y"])
    d = d[d.sig != 0]
    big = d[d.mv5 > d.thr]
    small = d[d.mv5 <= d.thr]
    return pd.DataFrame(
        {"after big move": _mt(_day_mean(big, "y")), "normal": _mt(_day_mean(small, "y"))}
    ).T


def gk112_release_jump_volume(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """GK-112/113/114: 08:30 releases. First-minute move vs the next 5/15/30 minutes.

    Split by first-minute volume relative to that symbol's median release-minute volume
    (median over PREVIOUS releases only). Continuation = sign(first-minute move) * later move.
    """
    ev = load_events(["empsit", "cpi", "ppi"]).time_utc
    d = p[p.symbol == sym].set_index("bar_end_utc").sort_index()
    rows = []
    for t in ev:
        t1 = t + pd.Timedelta(minutes=1)
        if t not in d.index or t1 not in d.index:
            continue
        m0, m1 = d.loc[t, "mid_px"], d.loc[t1, "mid_px"]
        r1 = 1e4 * np.log(m1 / m0)
        rows.append(
            {
                "t": t,
                "r1": r1,
                "vol1": d.loc[t1, "volume"],
                "f5": d.loc[t1, "fwd_mid_5m_bps"],
                "f15": d.loc[t1, "fwd_mid_15m_bps"],
                "f30": d.loc[t1, "fwd_mid_30m_bps"],
            }
        )
    e = pd.DataFrame(rows).set_index("t")
    e["vol_med_prior"] = e["vol1"].expanding().median().shift(1)
    e = e.dropna()
    out = {}
    for h in ["f5", "f15", "f30"]:
        c = np.sign(e["r1"]) * e[h]
        out[f"all {h}"] = _mt(c)
        out[f"low-vol jump {h}"] = _mt(c[e.vol1 < e.vol_med_prior])
        out[f"high-vol jump {h}"] = _mt(c[e.vol1 >= e.vol_med_prior])
    return pd.DataFrame(out).T


def gk116_lunch_impact(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """GK-116: price impact by ET hour.

    Slope of the 1-minute mid return on normalized OFI, estimated day by day (mean, t across days).
    """
    d = p[p.symbol == sym].dropna(subset=["mid_ret_1m", "ofi_norm_1m"]).copy()
    d["hour"] = d["et"].dt.hour
    res = {}
    for h, g in d.groupby("hour"):
        slopes = g.groupby("day").apply(
            lambda x: (
                np.polyfit(x["ofi_norm_1m"], 1e4 * x["mid_ret_1m"], 1)[0]
                if len(x) > 20 and x["ofi_norm_1m"].std() > 0
                else np.nan
            ),
            include_groups=False,
        )
        res[int(h)] = _mt(slopes)
    return pd.DataFrame(res).T.rename_axis("hour_et")


def cx103_curve_flow_divergence(p: pd.DataFrame) -> pd.DataFrame:
    """CX-103: ZT and ZN 5-minute OFI with opposite signs = curve flow.

    Target: next 15m ZT return minus beta * ZN return (beta = trailing 20-day ratio of daily
    std, previous days only) -> steepener P&L if ZT flow is buying and ZN flow is selling.
    """
    a = p[p.symbol.isin(["ZT", "ZN"])].pivot_table(
        index=["day", "bar_end_utc"],
        columns="symbol",
        values=["ofi_norm_1m", "fwd_mid_15m_bps", "mid_ret_1m"],
    )
    a.columns = [f"{v}_{s}" for v, s in a.columns]
    a = a.reset_index().sort_values("bar_end_utc")
    for s in ["ZT", "ZN"]:
        a[f"of5_{s}"] = a.groupby("day")[f"ofi_norm_1m_{s}"].transform(lambda x: x.rolling(5).sum())
    sd = a.groupby("day")[["mid_ret_1m_ZT", "mid_ret_1m_ZN"]].std()
    beta = (sd["mid_ret_1m_ZT"] / sd["mid_ret_1m_ZN"]).rolling(20, min_periods=10).mean().shift(1)
    a["beta"] = a["day"].map(beta)
    a["curve_fwd"] = a["fwd_mid_15m_bps_ZT"] - a["beta"] * a["fwd_mid_15m_bps_ZN"]
    a = a.dropna(subset=["of5_ZT", "of5_ZN", "curve_fwd"])
    qt = a["of5_ZT"].abs().quantile(0.8)
    qn = a["of5_ZN"].abs().quantile(0.8)
    strong = (a["of5_ZT"].abs() > qt) & (a["of5_ZN"].abs() > qn)
    opp = strong & (np.sign(a["of5_ZT"]) != np.sign(a["of5_ZN"]))
    same = strong & (np.sign(a["of5_ZT"]) == np.sign(a["of5_ZN"]))
    a["pl"] = np.sign(a["of5_ZT"]) * a["curve_fwd"]  # buy ZT/sell beta*ZN when ZT flow buys
    return pd.DataFrame(
        {
            "opposite (curve flow)": _mt(_day_mean(a[opp], "pl")),
            "same sign": _mt(_day_mean(a[same], "pl")),
        }
    ).T


def cx056_semivariance(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """CX-056: (RS+ - RS-)/(RS+ + RS-) of 1-minute returns over the last 30 minutes, -> fwd 15m.

    Reported by quintile (pooled cut; descriptive).
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc").copy()
    r = 1e4 * d["mid_ret_1m"]
    d["pos"] = r.clip(lower=0) ** 2
    d["neg"] = r.clip(upper=0) ** 2
    g = d.groupby("day")
    rp = g["pos"].transform(lambda x: x.rolling(30).sum())
    rn = g["neg"].transform(lambda x: x.rolling(30).sum())
    d["sig"] = (rp - rn) / (rp + rn)
    d = d.dropna(subset=["sig", "fwd_mid_15m_bps"])
    d["q"] = pd.qcut(d["sig"], 5, labels=False) + 1
    return pd.DataFrame({int(k): _mt(_day_mean(v, "fwd_mid_15m_bps")) for k, v in d.groupby("q")}).T


def gk158_sweep_reclaim(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """GK-156/157/158: liquidity sweep of the prior session high (low).

    After a trade through the level, fade at the first 1-minute close back inside for 30 minutes;
    compared with fading the first break itself.
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc")
    days = sorted(d["day"].unique())
    hi = d.groupby("day")["high"].max().shift(1)
    lo = d.groupby("day")["low"].min().shift(1)
    rows = []
    for day in days[1:]:
        g = d[d.day == day]
        hi_lvl, lo_lvl = hi.get(day), lo.get(day)
        if pd.isna(hi_lvl):
            continue
        for side, lvl in (("high", hi_lvl), ("low", lo_lvl)):
            brk = g[g["high"] > lvl] if side == "high" else g[g["low"] < lvl]
            if brk.empty:
                continue
            t0 = brk.index[0]
            after = g.loc[t0:]
            back = after[after["close"] < lvl] if side == "high" else after[after["close"] > lvl]
            sgn = -1 if side == "high" else 1
            rows.append({"kind": "fade first break", "pl": sgn * g.loc[t0, "fwd_mid_30m_bps"]})
            if not back.empty:
                rows.append(
                    {"kind": "fade on reclaim", "pl": sgn * g.loc[back.index[0], "fwd_mid_30m_bps"]}
                )
    r = pd.DataFrame(rows).dropna()
    return pd.DataFrame({k: _mt(v["pl"]) for k, v in r.groupby("kind")}).T


def gk127_zb_opening_range(p: pd.DataFrame, sym: str = "ZB") -> pd.DataFrame:
    """GK-127/128: ZB 08:00-09:00 ET opening range.

    First break after 09:00, faded for 30 minutes, split by break-minute volume vs the
    08:00-09:00 average minute volume.
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc")
    rows = []
    for _day, g in d.groupby("day"):
        rng = g[(g.hhmm > 800) & (g.hhmm <= 900)]
        if len(rng) < 50:
            continue
        hi_lvl, lo_lvl, v = rng["high"].max(), rng["low"].min(), rng["volume"].mean()
        later = g[g.hhmm > 900]
        b = later[(later["high"] > hi_lvl) | (later["low"] < lo_lvl)]
        if b.empty:
            continue
        t0 = b.index[0]
        up = later.loc[t0, "high"] > hi_lvl
        pl = (-1 if up else 1) * later.loc[t0, "fwd_mid_30m_bps"]
        rows.append({"low_volume": later.loc[t0, "volume"] < v, "pl": pl})
    r = pd.DataFrame(rows).dropna()
    return pd.DataFrame(
        {
            "fade, break on low volume": _mt(r[r.low_volume]["pl"]),
            "fade, break on high volume": _mt(r[~r.low_volume]["pl"]),
        }
    ).T


def cx057_late_impulse_next_open(p: pd.DataFrame) -> pd.DataFrame:
    """CX-057: 15:45-15:55 ET return of day d-1 vs the 07:00-07:30 ET return of day d (sign test).

    (Our data starts at 07:00 ET, so the overnight move is invisible; this tests the first
    observed half hour.)
    """
    out = {}
    for sym in ["ZT", "ZF", "ZN", "ZB", "UB"]:
        d = p[p.symbol == sym]
        late = d[d.hhmm.between(1545, 1555)].groupby("day")["mid_px"].agg(["first", "last"])
        lr = 1e4 * np.log(late["last"] / late["first"])
        op = d[d.hhmm.between(701, 730)].groupby("day")["mid_px"].agg(["first", "last"])
        orr = 1e4 * np.log(op["last"] / op["first"])
        x = pd.concat([lr.shift(1).rename("late_prev"), orr.rename("open")], axis=1).dropna()
        out[sym] = _mt(np.sign(x["late_prev"]) * x["open"])
    return pd.DataFrame(out).T


def gk151_zf_imbalance_leads_zn(p: pd.DataFrame) -> pd.DataFrame:
    """GK-151 at 1-minute resolution: ZF book imbalance leads ZN.

    Extreme end-of-minute ZF imbalance while ZN's is neutral -> ZN fwd 5m, signed by ZF.
    """
    a = p[p.symbol.isin(["ZF", "ZN"])].pivot_table(
        index=["day", "bar_end_utc"], columns="symbol", values=["obi_end_1m", "fwd_mid_5m_bps"]
    )
    a.columns = [f"{v}_{s}" for v, s in a.columns]
    a = a.reset_index().dropna()
    ext = a["obi_end_1m_ZF"].abs() > a["obi_end_1m_ZF"].abs().quantile(0.9)
    neutral = a["obi_end_1m_ZN"].abs() < a["obi_end_1m_ZN"].abs().quantile(0.5)
    a["pl"] = np.sign(a["obi_end_1m_ZF"]) * a["fwd_mid_5m_bps_ZN"]
    return pd.DataFrame(
        {
            "ZF extreme, ZN neutral": _mt(_day_mean(a[ext & neutral], "pl")),
            "ZF extreme, ZN not neutral": _mt(_day_mean(a[ext & ~neutral], "pl")),
        }
    ).T


def cx089_quote_retreat(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """CX-089/074: thin top of book while volume is quiet.

    Flag: bid+ask size below the trailing same-slot 10th percentile and volume below the trailing
    same-slot median. Question: is the next 15 minutes more volatile?
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc").copy()
    d["depth"] = d["bid_sz"] + d["ask_sz"]
    d["slot"] = d["hhmm"] // 30
    q10 = _slot_trailing(d, "depth", 0.1).rename(columns={"v": "q10"})
    vmed = _slot_trailing(d, "volume", None).rename(columns={"v": "vmed"})
    d = d.merge(q10, on=["day", "slot"], how="left").merge(vmed, on=["day", "slot"], how="left")
    d = d.dropna(subset=["q10", "vmed", "fwd_mid_15m_bps"])
    flag = (d["depth"] < d["q10"]) & (d["volume"] < d["vmed"])
    d["absf"] = d["fwd_mid_15m_bps"].abs()
    return pd.DataFrame(
        {
            "thin & quiet: |fwd15|": _mt(_day_mean(d[flag], "absf")),
            "other: |fwd15|": _mt(_day_mean(d[~flag], "absf")),
            "thin & quiet: share of minutes": {"mean": round(flag.mean(), 4)},
        }
    ).T


def cx056_vs_plain_reversal(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """Control for CX-056: semivariance quintiles next to plain past-30m-return quintiles.

    If semivariance were only short-term reversal, the two columns would match.
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc").copy()
    r = 1e4 * d["mid_ret_1m"]
    rp = (r.clip(lower=0) ** 2).groupby(d["day"]).transform(lambda x: x.rolling(30).sum())
    rn = (r.clip(upper=0) ** 2).groupby(d["day"]).transform(lambda x: x.rolling(30).sum())
    d["semi"] = (rp - rn) / (rp + rn)
    d["ret30"] = r.groupby(d["day"]).transform(lambda x: x.rolling(30).sum())
    x = d.dropna(subset=["semi", "ret30", "fwd_mid_15m_bps"])
    out = pd.DataFrame(
        {
            "semivariance quintile": x.groupby(pd.qcut(x["semi"], 5, labels=False) + 1)[
                "fwd_mid_15m_bps"
            ].mean(),
            "past-30m-return quintile": x.groupby(pd.qcut(x["ret30"], 5, labels=False) + 1)[
                "fwd_mid_15m_bps"
            ].mean(),
        }
    ).round(3)
    out.attrs["corr"] = round(float(x["semi"].corr(x["ret30"])), 3)
    return out


def cx089_controlled(p: pd.DataFrame, sym: str = "ZN") -> pd.DataFrame:
    """Control for CX-089: thin-book flag after controlling for recent volatility.

    |fwd 15m| relative to the same half-hour slot, by quartile of the trailing 30-minute mean
    |1m return| (known at t), flagged vs not flagged.
    """
    d = p[p.symbol == sym].sort_values("bar_end_utc").copy()
    d["depth"] = d["bid_sz"] + d["ask_sz"]
    d["slot"] = d["hhmm"] // 30
    q10 = _slot_trailing(d, "depth", 0.1).rename(columns={"v": "q10"})
    vmed = _slot_trailing(d, "volume", None).rename(columns={"v": "vmed"})
    d = d.merge(q10, on=["day", "slot"]).merge(vmed, on=["day", "slot"])
    d = d.dropna(subset=["fwd_mid_15m_bps"])
    d["flag"] = (d["depth"] < d["q10"]) & (d["volume"] < d["vmed"])
    d["absf"] = d["fwd_mid_15m_bps"].abs()
    d["rel"] = d["absf"] / d.groupby("slot")["absf"].transform("mean")
    d["rv30"] = (
        (1e4 * d["mid_ret_1m"]).abs().groupby(d["day"]).transform(lambda x: x.rolling(30).mean())
    )
    d = d.dropna(subset=["rv30"])
    d["recent vol quartile"] = pd.qcut(d["rv30"], 4, labels=False) + 1
    return d.pivot_table(
        index="recent vol quartile", columns="flag", values="rel", aggfunc="mean"
    ).round(3)
