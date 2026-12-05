#!/usr/bin/env python3
"""ONI-1 study (Claude, round 1): US-afternoon strip order imbalance and the overnight ZN reversal.

Usage (from the worktree root):
    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/ONI-1/claude/study.py

Implements ``research/signals/ONI-1/README.md`` exactly; reads data only through
``ustalpha.studies.oni1``. Steps:

1. RSV_t: DV01-weighted tick-rule signed over unsigned volume, minutes 13:00-15:59 New York of
   session t, every contract of ZT, ZF, ZN, ZB, UB. No signal on early closes (last ZN bar of the
   session's own date before 15:59) or without flow. z_t = RSV_t / sd(RSV of earlier sessions),
   at least 250 earlier values.
2. H1: |z_t| >= 1.28 -> -sign(z_t) x USD 3k DV01 of the ZN front of session t + 1 from the open of
   the first bar starting 18:30-18:45 on the calendar day before session t + 1 (the evening that
   begins it; Sunday after a Friday) to the close of the last bar starting 02:44-02:59 on the
   session date. Same contract by construction (``is_front`` of session t + 1).
3. Costs: desk-v1 round trip at USD 3k DV01 per order (``desk_cost.toml`` of the extract; never
   printed); stress tick-v1 = one tick (looked up by instrument id + symbol + date) + USD 2.50 per
   contract per round trip.
4. Statistics on the daily series (zero without a trade) per window, benchmarks, diagnostics,
   the six secondary tests (development, Holm), the deflated Sharpe, kill criteria, causality
   self-check. Writes ``results.json`` and ``trials.jsonl`` beside this file.
"""

import datetime as dt
import hashlib
import json
import math
import sys
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.compute as pc
import pyarrow.dataset as pads
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.studies import oni1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
RUN_ID = "claude-r1-20261204"
COST_ID = "desk-v1"
FLOW_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
FLOW_DV01 = {"ZT": 40.0, "ZF": 48.0, "ZN": 70.0, "ZB": 150.0, "UB": 230.0}  # USD per contract
DURATION = {"ZN": 6.3, "ZF": 4.1}
FACE = 100_000.0
SIZE_K = 3.0  # USD k DV01 per order: the only public desk-cost size
Z_THR = 1.28
MIN_HIST = 250
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
# Minutes relative to midnight of the session date (New York wall clock): [first, last] bar starts.
ENTRY_1830 = (-330, -315)  # 18:30-18:45 of the evening before the session date
EXIT_0259 = (164, 179)  # 02:44-02:59, close of the last bar
ENTRY_0200 = (120, 135)  # 02:00-02:15, open of the first bar
EXIT_0759 = (464, 479)  # 07:44-07:59, close of the last bar
PM_OPEN = (780, 795)  # 13:00-13:15 open (benchmark b)
PM_CLOSE = (944, 959)  # 15:44-15:59 close (benchmark b)
MIN_ANNUAL = 252.0
SEED = 20261204
CANDIDATES = (
    "ONI-1/H1/base",
    "ONI-1/S1/long-only",
    "ONI-1/S2/0200-0300",
    "ONI-1/S3/exit0800",
    "ONI-1/S4/zn-flow",
    "ONI-1/S5/1400-1500",
    "ONI-1/S6/continuous",
    "ONI-1/B/price-fade",
    "ONI-1/B/always-long",
)


# ---------------------------------------------------------------- data


def minute_of_day(ts: pd.Series) -> pd.Series:
    """New York minute of day (0..1439) of UTC bar-start timestamps."""
    ny = ts.dt.tz_convert(NY)
    return ny.dt.hour * 60 + ny.dt.minute


def offset_minutes(ts: pd.Series, session: pd.Series) -> pd.Series:
    """Minutes from midnight (New York wall clock) of the session date to the bar start."""
    local = ts.dt.tz_convert(NY).dt.tz_localize(None)
    return ((local - pd.to_datetime(session)) / pd.Timedelta(minutes=1)).astype(int)


def load_flows(roots: Iterable[str] = FLOW_ROOTS) -> dict[str, pd.DataFrame]:
    """Tick-rule flow rows of every contract: ts, session, instrument, buy, sell, minute of day."""
    out = {}
    for r in roots:
        f = oni1.tickflow_1m(r)[
            ["ts", "session_date", "instrument_id", "buy_volume", "sell_volume"]
        ].copy()
        f["m"] = minute_of_day(f["ts"]).to_numpy()
        out[r] = f
    return out


def load_bars(root: str) -> pd.DataFrame:
    """1-minute bars of ``root`` with the New York offset from the session date (minutes)."""
    b = oni1.bars_1m(root)[
        ["ts", "session_date", "instrument_id", "symbol", "open", "close", "is_front"]
    ].copy()
    b["off"] = offset_minutes(b["ts"], b["session_date"]).to_numpy()
    return b


def session_dates() -> tuple[list[dt.date], list[dt.date]]:
    """CME sessions of the extract, ascending, and the weekend-dated ones dropped (listed).

    A weekend-dated "session" is a vendor artefact (2018-08-05: one ZN bar at 17:59 on a Sunday);
    keeping it would make it the "next session" of the Friday before and lose that Friday's trade.
    """
    s = sorted(oni1.sessions()["session_date"])
    return [d for d in s if d.weekday() < 5], [d for d in s if d.weekday() >= 5]


def early_closes(zn: pd.DataFrame) -> set[dt.date]:
    """Sessions whose last ZN bar on their own date starts before 15:59 (closes before 16:00)."""
    own = zn[(zn["off"] >= 0) & (zn["off"] < 1440)]
    last = own.groupby("session_date")["off"].max()
    return set(last.index[last < 959])


def tick_lookup(zn_front: pd.DataFrame) -> pd.DataFrame:
    """ZN minimum tick (points) by instrument id, symbol and date (definitions table)."""
    ds = pads.dataset(oni1.study_dir() / "instruments.parquet")
    cols = ["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"]
    t = ds.to_table(columns=cols, filter=pc.field("root") == "ZN").to_pandas()
    keys = zn_front[["session_date", "instrument_id", "symbol"]].drop_duplicates()
    m = keys.merge(t, left_on=["instrument_id", "symbol"], right_on=["instrument_id", "raw_symbol"])
    d = pd.to_datetime(m["session_date"])
    m = m[
        (m["first_seen"].dt.tz_localize(None).dt.normalize() <= d)
        & (m["last_seen"].dt.tz_localize(None) >= d)
    ]
    m = m.groupby(["session_date", "instrument_id"], as_index=False)["min_price_increment"].first()
    missing = len(keys) - len(m)
    if missing:
        msg = f"{missing} ZN session-contract pairs have no tick in the definitions table"
        raise ValueError(msg)
    return m.rename(columns={"min_price_increment": "tick"})


# ---------------------------------------------------------------- signals


def rsv(flows: dict[str, pd.DataFrame], roots: Iterable[str], m0: int, m1: int) -> pd.Series:
    """DV01-weighted imbalance per session over minutes [m0, m1); NaN without flow.

    Value of session t uses flow rows of session t that end at or before minute m1 (New York).
    """
    num: pd.Series = pd.Series(dtype=float)
    den: pd.Series = pd.Series(dtype=float)
    for r in roots:
        f = flows[r]
        g = (
            f.loc[(f["m"] >= m0) & (f["m"] < m1)]
            .groupby("session_date")[["buy_volume", "sell_volume"]]
            .sum()
        )
        num = num.add(FLOW_DV01[r] * (g["buy_volume"] - g["sell_volume"]), fill_value=0.0)
        den = den.add(FLOW_DV01[r] * (g["buy_volume"] + g["sell_volume"]), fill_value=0.0)
    return (num / den.where(den > 0)).rename("rsv")


def expanding_z(x: pd.Series, min_hist: int = MIN_HIST) -> pd.Series:
    """x_t over the standard deviation of earlier finite x (at least ``min_hist`` of them)."""
    v = x.dropna()
    sd = v.expanding(min_periods=min_hist).std(ddof=1).shift(1)
    return (v / sd).reindex(x.index)


def fade(z: pd.Series, thr: float = Z_THR) -> pd.Series:
    """-sign(z) where |z| >= thr, else 0 (NaN z -> 0)."""
    return pd.Series(np.where(z.abs() >= thr, -np.sign(z), 0.0), index=z.index)


def leg(bars: pd.DataFrame, lo: int, hi: int, *, first: bool, field: str) -> pd.DataFrame:
    """Per session: the first (or last) front bar starting in [lo, hi] minutes from midnight."""
    b = bars.loc[(bars["off"] >= lo) & (bars["off"] <= hi)]
    b = b.sort_values(["session_date", "off"])
    g = b.groupby("session_date").head(1) if first else b.groupby("session_date").tail(1)
    return g.set_index("session_date")[["instrument_id", "symbol", "off", field]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Signals per signal session t and overnight prices per session t + 1 (index: t)."""

    sig: pd.DataFrame
    night: pd.DataFrame


def build_signals(
    flows: dict[str, pd.DataFrame], zn: pd.DataFrame, sessions: list[dt.date]
) -> pd.DataFrame:
    """All signals of session t, known at 16:00 New York of t (decision time)."""
    early = early_closes(zn)
    idx = pd.Index(sessions, name="session_date")
    out = pd.DataFrame(index=idx)
    out["early_close"] = [d in early for d in idx]
    for name, roots, (m0, m1) in (
        ("h1", FLOW_ROOTS, (780, 960)),
        ("zn", ("ZN",), (780, 960)),
        ("w14", FLOW_ROOTS, (840, 900)),
    ):
        x = rsv(flows, roots, m0, m1).reindex(idx)
        x[out["early_close"]] = np.nan
        out[f"rsv_{name}"] = x
        out[f"z_{name}"] = expanding_z(x)
    # Benchmark (b): ZN front 13:00-16:00 price move, in yield bp of a long (prices up > 0).
    front = zn[zn["is_front"]]
    a = leg(front, *PM_OPEN, first=True, field="open")
    b = leg(front, *PM_CLOSE, first=False, field="close")
    j = a.join(b, how="inner", suffixes=("_a", "_b"))
    j = j[j["instrument_id_a"] == j["instrument_id_b"]]
    pm = (1e4 * (j["close"] / j["open"] - 1) / DURATION["ZN"]).reindex(idx)
    pm[out["early_close"]] = np.nan
    out["pm_bp"] = pm
    out["z_pm"] = expanding_z(pm)
    return out


def build_night(zn: pd.DataFrame, sessions: list[dt.date]) -> pd.DataFrame:
    """Overnight legs of session t + 1, indexed by signal session t (front contract of t + 1)."""
    front = zn[zn["is_front"]]
    e = leg(front, *ENTRY_1830, first=True, field="open").add_suffix("_e")
    x = leg(front, *EXIT_0259, first=False, field="close").add_suffix("_x")
    o2 = leg(front, *ENTRY_0200, first=True, field="open").add_suffix("_2")
    x8 = leg(front, *EXIT_0759, first=False, field="close").add_suffix("_8")
    nxt = pd.Series([*sessions[1:], None], index=pd.Index(sessions, name="session_date"))
    n = pd.DataFrame({"next": nxt})
    for part in (e, x, o2, x8):
        n = n.join(part, on="next")
    for s in ("_x", "_2", "_8"):
        both = n[f"instrument_id{s}"].notna() & n["instrument_id_e"].notna()
        bad = both & (n[f"instrument_id{s}"] != n["instrument_id_e"])
        if bad.any():
            msg = f"leg {s} in another contract than the entry on {int(bad.sum())} sessions"
            raise AssertionError(msg)
    return n


# ---------------------------------------------------------------- books


@dataclass(frozen=True, slots=True, kw_only=True)
class Costs:
    """Per-unit round-trip costs in yield bp at USD 3k DV01 per order."""

    desk_rt_bp: float  # private: never written


def ret_bp(p1: pd.Series, p0: pd.Series, base: pd.Series) -> pd.Series:
    """Yield bp earned by a long ZN position: (p1 - p0) / (base x D x 1e-4)."""
    return 1e4 * (p1 - p0) / base / DURATION["ZN"]


def stress_bp(price: pd.Series, tick: pd.Series) -> pd.Series:
    """tick-v1 round trip per unit, yield bp: one tick + USD 2.50 per contract, at ``price``."""
    return (1e4 * tick / price + 1e4 * 2.5 / (price / 100 * FACE)) / DURATION["ZN"]


def book(
    w: pd.Series, gross_unit: pd.Series, stress_unit: pd.Series, c: Costs, index: pd.Index
) -> pd.DataFrame:
    """Daily series over ``index``: position w, gross, desk net and stress net (0 = no trade).

    A position needs a finite unit return; otherwise no trade (the session stays, at zero).
    """
    w = w.reindex(index).fillna(0.0)
    g = gross_unit.reindex(index)
    s = stress_unit.reindex(index)
    traded = (w != 0) & g.notna()
    wt = w.where(traded, 0.0)
    out = pd.DataFrame(index=index)
    out["w"] = wt
    out["traded"] = traded
    out["gross"] = (wt * g).where(traded, 0.0)
    out["net"] = out["gross"] - wt.abs() * c.desk_rt_bp
    out["stress"] = out["gross"] - (wt.abs() * s).where(traded, 0.0)
    out["unit_missing"] = (w != 0) & g.isna()
    return out


def overnight_returns(inp: Inputs, ticks: pd.DataFrame) -> pd.DataFrame:
    """Unit long returns and stresses of every overnight leg, indexed by signal session t."""
    n = inp.night
    tk = ticks.set_index(["session_date", "instrument_id"])["tick"]
    key = list(zip(n["next"], n["instrument_id_e"], strict=True))
    tick = pd.Series([tk.get(k, np.nan) for k in key], index=n.index)
    key2 = list(zip(n["next"], n["instrument_id_2"], strict=True))
    tick2 = pd.Series([tk.get(k, np.nan) for k in key2], index=n.index)
    r = pd.DataFrame(index=n.index)
    r["full"] = ret_bp(n["close_x"], n["open_e"], n["open_e"])
    r["to0200"] = ret_bp(n["open_2"], n["open_e"], n["open_e"])
    r["from0200"] = ret_bp(n["close_x"], n["open_2"], n["open_e"])
    r["s2"] = ret_bp(n["close_x"], n["open_2"], n["open_2"])
    r["s3"] = ret_bp(n["close_8"], n["open_e"], n["open_e"])
    r["stress"] = stress_bp(n["open_e"], tick)
    r["stress2"] = stress_bp(n["open_2"], tick2)
    return r


def positions(sig: pd.DataFrame) -> dict[str, pd.Series]:
    """Positions (units of USD 3k DV01 long ZN) of every candidate, indexed by signal session."""
    s6 = (-sig["z_h1"] / 2).clip(-1.0, 1.0).fillna(0.0)
    h1 = fade(sig["z_h1"])
    return {
        "ONI-1/H1/base": h1,
        "ONI-1/S1/long-only": h1.where(h1 > 0, 0.0),
        "ONI-1/S2/0200-0300": h1,
        "ONI-1/S3/exit0800": h1,
        "ONI-1/S4/zn-flow": fade(sig["z_zn"]),
        "ONI-1/S5/1400-1500": fade(sig["z_w14"]),
        "ONI-1/S6/continuous": s6,
        "ONI-1/B/price-fade": fade(sig["z_pm"]),
        "ONI-1/B/always-long": pd.Series(1.0, index=sig.index),
    }


def all_books(
    sig: pd.DataFrame, r: pd.DataFrame, c: Costs, index: pd.Index
) -> dict[str, pd.DataFrame]:
    """The daily books of all nine candidates."""
    pos = positions(sig)
    leg_of = {"ONI-1/S2/0200-0300": ("s2", "stress2"), "ONI-1/S3/exit0800": ("s3", "stress")}
    out = {}
    for cid, w in pos.items():
        g, s = leg_of.get(cid, ("full", "stress"))
        out[cid] = book(w, r[g], r[s], c, index)
    return out


# ---------------------------------------------------------------- statistics


def nw_lag(n: int) -> int:
    """max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: Iterable[float]) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 10 observations or zero variance."""
    v = np.asarray(list(x), dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    lag = nw_lag(n)
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def fnum(x: float) -> float | None:
    """JSON-safe float (None for NaN), rounded to 6 significant decimals."""
    return None if x is None or not math.isfinite(x) else round(float(x), 6)


def trade_block(net: pd.Series, gross: pd.Series, stress: pd.Series) -> dict[str, object]:
    """Per-trade statistics of a set of trades."""
    n = len(net)
    if n == 0:
        return {"trades": 0}
    return {
        "trades": n,
        "mean_gross_bp": fnum(gross.mean()),
        "mean_net_bp": fnum(net.mean()),
        "mean_stress_net_bp": fnum(stress.mean()),
        "nw_t_per_trade": fnum(nw_t(net)),
        "hit_rate": fnum(float((net > 0).mean())),
        "usd_per_trade_3k": fnum(net.mean() * 1000 * SIZE_K),
    }


def concentration(bk: pd.DataFrame) -> dict[str, object]:
    """Best and worst trade, mean net per trade without each, leave-one-year-out t range."""
    tr = bk.loc[bk["traded"], "net"]
    if len(tr) < 3:
        return {}
    best, worst = tr.idxmax(), tr.idxmin()
    yrs = pd.Index([d.year for d in bk.index])
    loyo = {int(y): nw_t(bk.loc[yrs != y, "net"]) for y in sorted(set(yrs))}
    vals = [v for v in loyo.values() if math.isfinite(v)]
    return {
        "best_trade": {"session": str(best), "net_bp": fnum(tr[best])},
        "worst_trade": {"session": str(worst), "net_bp": fnum(tr[worst])},
        "mean_net_without_best_bp": fnum(tr.drop(best).mean()),
        "mean_net_without_worst_bp": fnum(tr.drop(worst).mean()),
        "loyo_nw_t_min": fnum(min(vals)) if vals else None,
        "loyo_nw_t_max": fnum(max(vals)) if vals else None,
        "loyo_nw_t": {str(k): fnum(v) for k, v in loyo.items()},
    }


def by_year(bk: pd.DataFrame) -> dict[str, dict[str, object]]:
    """Sessions, trades, mean net per trade and per session, NW t, by calendar year of t."""
    yrs = np.array([d.year for d in bk.index])
    out = {}
    for y in sorted(set(yrs)):
        b = bk[yrs == y]
        tr = b.loc[b["traded"], "net"]
        out[str(y)] = {
            "sessions": len(b),
            "trades": len(tr),
            "mean_net_per_trade_bp": fnum(tr.mean()) if len(tr) else None,
            "net_per_session_bp": fnum(b["net"].mean()),
            "stress_per_session_bp": fnum(b["stress"].mean()),
            "nw_t": fnum(nw_t(b["net"])),
        }
    return out


def window_stats(bk: pd.DataFrame, *, detail: bool = True) -> dict[str, Any]:
    """Headline, concentration, by year and by side for one window's daily book."""
    tr = bk[bk["traded"]]
    sd = float(bk["net"].std(ddof=1))
    m = float(bk["net"].mean())
    out: dict[str, object] = {
        "sessions": len(bk),
        "trades": len(tr),
        "share_long": fnum(float((tr["w"] > 0).mean())) if len(tr) else None,
        "share_short": fnum(float((tr["w"] < 0).mean())) if len(tr) else None,
        "mean_gross_per_trade_bp": fnum(tr["gross"].mean()) if len(tr) else None,
        "mean_net_per_trade_bp": fnum(tr["net"].mean()) if len(tr) else None,
        "net_per_session_bp": fnum(m),
        "nw_t_daily": fnum(nw_t(bk["net"])),
        "nw_lag": nw_lag(len(bk)),
        "sharpe_annual_daily": fnum(m / sd * math.sqrt(MIN_ANNUAL)) if sd > 0 else None,
        "hit_rate": fnum(float((tr["net"] > 0).mean())) if len(tr) else None,
        "usd_per_trade_3k": fnum(tr["net"].mean() * 1000 * SIZE_K) if len(tr) else None,
        "usd_per_session_3k": fnum(m * 1000 * SIZE_K),
        "gross_per_session_bp": fnum(bk["gross"].mean()),
        "nw_t_daily_gross": fnum(nw_t(bk["gross"])),
        "stress": {
            "cost_id": "tick-v1",
            "mean_net_per_trade_bp": fnum(tr["stress"].mean()) if len(tr) else None,
            "net_per_session_bp": fnum(bk["stress"].mean()),
            "nw_t_daily": fnum(nw_t(bk["stress"])),
        },
        "unit_return_missing": int(bk["unit_missing"].sum()),
    }
    if detail:
        out["concentration"] = concentration(bk)
        out["by_year"] = by_year(bk)
        out["long"] = trade_block(*(tr.loc[tr["w"] > 0, k] for k in ("net", "gross", "stress")))
        out["short"] = trade_block(*(tr.loc[tr["w"] < 0, k] for k in ("net", "gross", "stress")))
    return out


def window_of(d: dt.date) -> str | None:
    """The window of a signal session."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def one_sided_p(t: float) -> float:
    """P(N(0,1) >= t)."""
    return float(sps.norm.sf(t)) if math.isfinite(t) else 1.0


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    order = sorted(p, key=p.__getitem__)
    m, run, out = len(p), 0.0, {}
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * p[k]))
        out[k] = run
    return out


def deflated_sharpe(daily: dict[str, pd.Series], target: str) -> dict[str, object]:
    """Bailey and Lopez de Prado (2014) DSR of ``target`` against the trials' Sharpe dispersion."""
    srs = {k: float(v.mean() / v.std(ddof=1)) for k, v in daily.items() if v.std(ddof=1) > 0}
    x = daily[target].to_numpy()
    n, sr = len(x), srs[target]
    sk, ku = float(sps.skew(x)), float(sps.kurtosis(x, fisher=False))
    sd_trials = float(np.std(list(srs.values()), ddof=1))
    k = len(srs)
    g = 0.5772156649015329
    sr0 = sd_trials * ((1 - g) * sps.norm.ppf(1 - 1 / k) + g * sps.norm.ppf(1 - 1 / (k * math.e)))
    den = 1 - sk * sr + (ku - 1) / 4 * sr**2

    def psr(star: float) -> float:
        return float(sps.norm.cdf((sr - star) * math.sqrt(n - 1) / math.sqrt(den)))

    return {
        "candidate_id": target,
        "n_trials": k,
        "sharpe_daily": fnum(sr),
        "sr_trials_sd_daily": fnum(sd_trials),
        "sr0_daily": fnum(sr0),
        "psr_vs_0": fnum(psr(0.0)),
        "dsr": fnum(psr(sr0)),
        "n_obs": n,
    }


# ---------------------------------------------------------------- OFI-1b (diagnostic rebuild)


def ofi1b_daily(flows: dict[str, pd.DataFrame], zf: pd.DataFrame, c_rt_zf: float) -> pd.Series:
    """Approximate OFI-1b daily desk net (yield bp, ZF) per session; see REPORT for differences.

    For each root: 10-minute signed volume of the front contract over its trailing 20-session
    same-clock RMS (earlier sessions, at least 10); strip score = mean over roots (at least four);
    |score| >= 3 at a clock 08:35-14:55 -> fade in ZF from the open of that minute for 10 minutes,
    one position at a time. No FOMC block (no calendar in the extract).
    """
    n_min, k0, k1, h = 540, 95, 475, 10
    days = sorted(set(zf["session_date"]))
    row = {d: i for i, d in enumerate(days)}
    zs = []
    for r, f in flows.items():
        fr = f[(f["m"] >= 420) & (f["m"] < 960)]
        front = zf_front_ids(r, fr)
        fr = fr[fr["instrument_id"] == fr["session_date"].map(front)]
        fr = fr[fr["session_date"].isin(row)]
        net = np.full((len(days), n_min), np.nan)
        present = np.zeros(len(days), dtype=bool)
        ri = fr["session_date"].map(row).to_numpy()
        present[ri] = True
        net[present] = 0.0
        net[ri, fr["m"].to_numpy() - 420] = (fr["buy_volume"] - fr["sell_volume"]).to_numpy()
        cn = np.cumsum(np.pad(np.nan_to_num(net), ((0, 0), (1, 0))), axis=1)
        k = np.arange(n_min)
        s = cn[:, k] - cn[:, np.clip(k - 10, 0, None)]
        s[:, :10] = np.nan
        s[~present] = np.nan
        sq = pd.DataFrame(s * s)
        rms = np.sqrt(sq.rolling(20, min_periods=10).mean().shift(1).to_numpy())
        with np.errstate(invalid="ignore", divide="ignore"):
            zs.append(np.where(rms > 0, s / rms, np.nan))
    z = np.stack(zs)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN clocks give NaN, as intended
        score = np.where(np.isfinite(z).sum(axis=0) >= 4, np.nanmean(z, axis=0), np.nan)
    fz = zf[zf["is_front"] & (zf["off"] >= 420) & (zf["off"] < 960)]
    op = np.full((len(days), n_min), np.nan)
    cl = np.full((len(days), n_min), np.nan)
    ri, ci = fz["session_date"].map(row).to_numpy(), fz["off"].to_numpy() - 420
    op[ri, ci], cl[ri, ci] = fz["open"].to_numpy(), fz["close"].to_numpy()
    ff = pd.DataFrame(cl).ffill(axis=1).to_numpy()
    ex = np.full(op.shape, np.nan)
    ex[:, : n_min - h] = np.where(np.isfinite(op[:, h:]), op[:, h:], ff[:, h - 1 : n_min - 1])
    fwd = 1e4 * (ex / op - 1) / DURATION["ZF"]
    daily = np.zeros(len(days))
    for i in range(len(days)):
        nxt = k0
        for kk in range(k0, k1 + 1):
            sc = score[i, kk]
            if kk < nxt or not (np.isfinite(sc) and abs(sc) >= 3):
                continue
            nxt = kk + h
            if np.isfinite(fwd[i, kk]):
                daily[i] += -np.sign(sc) * fwd[i, kk] - c_rt_zf
    return pd.Series(daily, index=pd.Index(days, name="session_date"))


def zf_front_ids(root: str, flow: pd.DataFrame) -> pd.Series:
    """Front instrument id per session of ``root`` (``rolls.parquet`` of the extract)."""
    r = pd.read_parquet(oni1.study_dir() / "rolls.parquet")
    r = r[r["root"] == root]
    s = pd.Series(r["front_id"].to_numpy(), index=pd.to_datetime(r["session_date"]).dt.date)
    return s.reindex(sorted(set(flow["session_date"])))


# ---------------------------------------------------------------- causality


def causality_check(
    flows: dict[str, pd.DataFrame],
    zn: pd.DataFrame,
    sessions: list[dt.date],
    base: pd.DataFrame,
    n_checks: int = 12,
) -> dict[str, object]:
    """Corrupt flow after 16:00 and prices after 15:00 of decision t; signals of <= t unchanged.

    Prices are corrupted from 15:00 (H1 reads no price) and, separately for benchmark (b), from
    16:00 (it reads the 13:00-16:00 move by construction).
    """
    rng = np.random.default_rng(SEED)
    elig = [d for d in base.index[base["z_h1"].notna()] if d < sessions[-2]]
    picks = sorted(rng.choice(len(elig), size=n_checks, replace=False))
    res = []
    for p in picks:
        t = elig[p]
        cut16 = pd.Timestamp(dt.datetime.combine(t, dt.time(16, 0)), tz=NY).tz_convert("UTC")
        cut15 = cut16 - pd.Timedelta(hours=1)
        fl = {}
        for r, f in flows.items():
            late = (f["ts"] >= cut16).to_numpy()
            g = f.copy()
            g.loc[late, "buy_volume"] = rng.permutation(g.loc[late, "buy_volume"].to_numpy())
            g.loc[late, "sell_volume"] = g.loc[late, "sell_volume"] * 3.0
            fl[r] = g
        z15 = zn.copy()
        late = (z15["ts"] >= cut15).to_numpy()
        z15.loc[late, ["open", "close"]] = z15.loc[late, ["open", "close"]] * rng.uniform(
            0.9, 1.1, size=(int(late.sum()), 1)
        )
        z16 = zn.copy()
        late16 = (z16["ts"] >= cut16).to_numpy()
        z16.loc[late16, ["open", "close"]] = z16.loc[late16, ["open", "close"]] * 1.05
        s15 = build_signals(fl, z15, sessions)
        s16 = build_signals(fl, z16, sessions)
        upto = base.index <= t
        p_base, p15, p16 = positions(base), positions(s15), positions(s16)
        same_h1 = all(p_base[k][upto].equals(p15[k][upto]) for k in p_base if "/B/" not in k)
        same_pm = p_base["ONI-1/B/price-fade"][upto].equals(p16["ONI-1/B/price-fade"][upto])
        same_z = bool(np.allclose(base.loc[upto, "z_h1"], s15.loc[upto, "z_h1"], equal_nan=True))
        later = (base.index > t) & base["z_h1"].notna()
        changed = int((~np.isclose(base.loc[later, "z_h1"], s15.loc[later, "z_h1"])).sum())
        res.append(
            {
                "decision": str(t),
                "h1_and_secondary_positions_unchanged": bool(same_h1),
                "z_unchanged": same_z,
                "price_fade_positions_unchanged": bool(same_pm),
                "later_z_changed": changed,
            }
        )
    ok = all(
        r["h1_and_secondary_positions_unchanged"]
        and r["z_unchanged"]
        and r["price_fade_positions_unchanged"]
        for r in res
    )
    return {"passed": ok, "checks": res}


# ---------------------------------------------------------------- main


def scored_index(
    sig: pd.DataFrame, night: pd.DataFrame, sessions: list[dt.date], weekend: list[dt.date]
) -> tuple[dict[str, pd.Index], dict[str, object]]:
    """Sessions scored per window and the listed exclusions; asserts nothing drops silently."""
    first_z = sig.index[sig["z_h1"].notna()][0]
    idx: dict[str, pd.Index] = {}
    excl: dict[str, object] = {}
    for w, (a, b) in WINDOWS.items():
        inw = [d for d in sessions if a <= d <= b]
        burn = [d for d in inw if d < first_z]
        no_next = [d for d in inw if pd.isna(night.loc[d, "next"]) or night.loc[d, "next"] is None]
        keep = [d for d in inw if d >= first_z and d not in no_next]
        wk = [d for d in weekend if a <= d <= b]
        n_all = sum(a <= d <= b for d in oni1.sessions()["session_date"])
        assert len(keep) + len(burn) + len(no_next) + len(wk) == n_all, "a session dropped silently"
        idx[w] = pd.Index(keep, name="session_date")
        excl[w] = {
            "sessions_in_window": n_all,
            "weekend_dated_artefact_dropped": [str(d) for d in wk],
            "scored": len(keep),
            "burn_in": {
                "n": len(burn),
                "first": str(burn[0]) if burn else None,
                "last": str(burn[-1]) if burn else None,
            },
            "next_session_outside_extract": [str(d) for d in no_next],
        }
    return idx, excl


def describe_scored(
    sig: pd.DataFrame, r: pd.DataFrame, night: pd.DataFrame, idx: pd.Index
) -> dict[str, object]:
    """Within scored sessions: no signal, below threshold, signal without bars (listed)."""
    s = sig.loc[idx]
    no_sig = s["z_h1"].isna()
    fire = s["z_h1"].abs() >= Z_THR
    nobar = fire & r.loc[idx, "full"].isna()
    entry_fallback = fire & ~nobar & (night.loc[idx, "off_e"] != ENTRY_1830[0])
    exit_fallback = fire & ~nobar & (night.loc[idx, "off_x"] != EXIT_0259[1])
    gap = pd.Series(
        [
            (n - t).days if n is not None and not pd.isna(n) else -1
            for t, n in zip(idx, night.loc[idx, "next"], strict=True)
        ],
        index=idx,
    )
    return {
        "no_signal_early_close": [str(d) for d in s.index[no_sig & s["early_close"]]],
        "no_signal_no_flow": [str(d) for d in s.index[no_sig & ~s["early_close"]]],
        "below_threshold": int((~no_sig & ~fire).sum()),
        "signals": int(fire.sum()),
        "signal_without_entry_or_exit_bar": [str(d) for d in s.index[nobar]],
        "entry_fallback_used": int(entry_fallback.sum()),
        "exit_fallback_used": int(exit_fallback.sum()),
        "calendar_days_t_to_next_session": {
            str(k): int(v) for k, v in gap.value_counts().sort_index().items()
        },
    }


def diagnostics(
    sig: pd.DataFrame,
    r: pd.DataFrame,
    books: dict[str, pd.DataFrame],
    *,
    idx: dict[str, pd.Index],
    ofi: pd.Series,
    night: pd.DataFrame,
) -> dict[str, object]:
    """RSV vs the afternoon move, OFI-1b P&L correlation, 02:00-03:00 share, H1 minus (b)."""
    out: dict[str, object] = {}
    h1, pf = books["ONI-1/H1/base"], books["ONI-1/B/price-fade"]
    for w, ix in idx.items():
        s = sig.loc[ix]
        ok = s["rsv_h1"].notna() & s["pm_bp"].notna()
        tr = h1.loc[ix][h1.loc[ix, "traded"]]
        a = (tr["w"] * r.loc[tr.index, "to0200"]).sum()
        b = (tr["w"] * r.loc[tr.index, "from0200"]).sum()
        both = sig.loc[ix, "z_h1"].notna() & sig.loc[ix, "z_pm"].notna()
        cix = ix[both.to_numpy()]
        diff = h1.loc[cix, "net"] - pf.loc[cix, "net"]
        booked = pd.Series(h1.loc[ix, "net"].to_numpy(), index=night.loc[ix, "next"].to_numpy())
        common = booked.index.intersection(ofi.index)
        common_t = ix.intersection(ofi.index)
        pw = s.loc[ok]
        fade_pf = fade(sig.loc[ix, "z_pm"])
        h1w = h1.loc[ix, "w"]
        agree = ((h1w != 0) & (fade_pf == h1w)).sum() / max(int((h1w != 0).sum()), 1)
        unit = r.loc[ix, "full"]
        z = sig.loc[ix, "z_h1"]
        out[w] = {
            "overnight_long_return_bp": {
                "all_sessions": fnum(float(unit.mean())),
                "after_sell_imbalance_z_le_-1.28": fnum(float(unit[z <= -Z_THR].mean())),
                "after_buy_imbalance_z_ge_1.28": fnum(float(unit[z >= Z_THR].mean())),
                "no_signal_abs_z_lt_1.28": fnum(float(unit[z.abs() < Z_THR].mean())),
                "h1_trades_missing_0200_bar": int(r.loc[tr.index, "to0200"].isna().sum()),
            },
            "corr_rsv_vs_pm_move": fnum(float(np.corrcoef(pw["rsv_h1"], pw["pm_bp"])[0, 1])),
            "corr_z_vs_z_pm": fnum(float(s[["z_h1", "z_pm"]].dropna().corr().iloc[0, 1])),
            "share_h1_trades_with_same_price_fade_side": fnum(float(agree)),
            "share_h1_gross_earned_0200_0300": fnum(float(b / (a + b))) if a + b else None,
            "h1_gross_bp_sum_entry_to_0200": fnum(float(a)),
            "h1_gross_bp_sum_0200_to_0300": fnum(float(b)),
            "h1_minus_price_fade": {
                "common_sessions": len(cix),
                "mean_bp_per_session": fnum(float(diff.mean())),
                "nw_t": fnum(nw_t(diff)),
            },
            "corr_daily_net_with_ofi1b_booked_session": fnum(
                float(np.corrcoef(booked[common], ofi[common])[0, 1])
            ),
            "corr_daily_net_with_ofi1b_signal_session": fnum(
                float(np.corrcoef(h1.loc[common_t, "net"], ofi[common_t])[0, 1])
            ),
            "ofi1b_rebuild_daily_net_bp": fnum(float(ofi[common].mean())),
            "ofi1b_rebuild_nw_t": fnum(nw_t(ofi[common])),
        }
    return out


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trials(books_by_w: dict[str, dict[str, pd.DataFrame]]) -> list[dict[str, object]]:
    """One record per candidate, window and metric."""
    h = code_hash()
    recs = []
    for w, books in books_by_w.items():
        for cid, bk in books.items():
            if w == "validation" and cid.split("/")[1].startswith("S"):
                continue
            st = window_stats(bk, detail=False)
            for metric, key, unit, n in (
                ("net_bp_per_trade", "mean_net_per_trade_bp", "bp", st["trades"]),
                ("net_bp_per_session", "net_per_session_bp", "bp", st["sessions"]),
                ("nw_t", "nw_t_daily", "t", st["sessions"]),
            ):
                v = st[key]
                recs.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": v,
                        "unit": unit,
                        "n_obs": n,
                        "cost_id": COST_ID,
                        "code": h,
                        "status": "ok" if v is not None else "failed",
                        "note": "daily series by signal session; USD 3k DV01 per order",
                    }
                )
    return recs


def kill_verdicts(res: dict[str, Any]) -> dict[str, object]:
    """Kill criteria of README section 7, judged at desk-v1 and USD 3k DV01 per order."""
    d, v = res["development"], res["validation"]
    dm, dt_ = d["mean_net_per_trade_bp"], d["nw_t_daily"]
    vm = v["mean_net_per_trade_bp"]
    ds = d["stress"]["mean_net_per_trade_bp"]
    k1 = bool(dm is not None and dm > 0 and dt_ is not None and dt_ >= 1.5)
    k2 = bool(vm is not None and vm > 0)
    k3 = bool(ds is not None and ds > 0)
    verdict = (
        "rejected"
        if not (k1 and k2)
        else ("at most watch: L1 passes, stress fails" if not k3 else "L1 passes")
    )
    return {
        "1_development": {
            "pass": k1,
            "mean_net_per_trade_bp": dm,
            "nw_t_daily": dt_,
            "rule": "mean net per trade <= 0 or NW t < 1.5 -> reject",
        },
        "2_validation": {
            "pass": k2,
            "mean_net_per_trade_bp": vm,
            "rule": "mean net per trade <= 0 -> reject",
        },
        "3_stress": {
            "pass": k3,
            "development_stress_mean_net_per_trade_bp": ds,
            "rule": "if 1-2 pass and development tick-v1 mean net <= 0 -> at most watch",
            "binding": bool(k1 and k2),
        },
        "4_L1_to_L2": "not reached"
        if not (k1 and k2)
        else "Grok and Antigravity blind, then holdout",
        "verdict": verdict,
    }


def run() -> dict[str, Any]:
    """The whole study; returns the results dictionary."""
    sessions, weekend = session_dates()
    flows = load_flows()
    zn = load_bars("ZN")
    sig = build_signals(flows, zn, sessions)
    night = build_night(zn, sessions)
    ticks = tick_lookup(zn[zn["is_front"]])
    cost = desk_cost.load(oni1.study_dir() / "desk_cost.toml")
    c = Costs(desk_rt_bp=cost["ZN"].round_trip_bp(SIZE_K))
    r = overnight_returns(Inputs(sig=sig, night=night), ticks)
    idx, excl = scored_index(sig, night, sessions, weekend)
    books_w = {w: all_books(sig, r, c, ix) for w, ix in idx.items()}
    out: dict[str, Any] = {
        "study": "ONI-1",
        "researcher": "claude",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "decision_size_dv01_usd": 3000,
        "code_sha256": code_hash(),
    }
    h1: dict[str, Any] = {w: window_stats(books_w[w]["ONI-1/H1/base"]) for w in idx}
    for w in idx:
        h1[w]["sessions_accounting"] = excl[w] | describe_scored(sig, r, night, idx[w])
    out["H1"] = h1
    out["benchmarks"] = {
        "a_zero": "H1 NW t above is the test against zero",
        "b_price_fade": {w: window_stats(books_w[w]["ONI-1/B/price-fade"]) for w in idx},
        "c_always_long": {w: window_stats(books_w[w]["ONI-1/B/always-long"]) for w in idx},
    }
    zf = load_bars("ZF")
    ofi = ofi1b_daily(flows, zf, cost["ZF"].round_trip_bp(SIZE_K))
    out["diagnostics"] = diagnostics(
        sig,
        r,
        {k: pd.concat([books_w[w][k] for w in idx]) for k in CANDIDATES},
        idx=idx,
        ofi=ofi,
        night=night,
    )
    dev = books_w["development"]
    sec = {k: window_stats(dev[k]) for k in CANDIDATES if "/S" in k}
    p = {k: one_sided_p(v["nw_t_daily"] or math.nan) for k, v in sec.items()}
    hp = holm(p)
    out["secondary"] = {
        k: {"development": sec[k], "p_one_sided": fnum(p[k]), "p_holm": fnum(hp[k])} for k in sec
    }
    daily = {k: dev[k]["net"] for k in CANDIDATES}
    best = max(daily, key=lambda k: float(daily[k].mean() / daily[k].std(ddof=1)))
    out["deflated_sharpe"] = {
        "H1": deflated_sharpe(daily, "ONI-1/H1/base"),
        "best_trial": deflated_sharpe(daily, best),
    }
    out["kill_criteria"] = kill_verdicts(h1)
    out["n_variants_evaluated"] = len(CANDIDATES)
    out["causality"] = causality_check(flows, zn, sessions, sig)
    out["data_checks"] = data_checks(flows, sig, r, idx)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(x) + "\n" for x in trials(books_w)))
    return out


def data_checks(
    flows: dict[str, pd.DataFrame], sig: pd.DataFrame, r: pd.DataFrame, idx: dict[str, pd.Index]
) -> dict[str, object]:
    """Flow coverage per root in 13:00-15:59 and overnight return outliers (no raw values)."""
    out: dict[str, object] = {}
    sess = sig.index[sig["rsv_h1"].notna()]
    for root, f in flows.items():
        have = set(f.loc[(f["m"] >= 780) & (f["m"] < 960), "session_date"])
        out[f"sessions_with_signal_missing_{root}_flow"] = int(sum(d not in have for d in sess))
    allix = idx["development"].append(idx["validation"])
    full = r.loc[allix, "full"].dropna()
    out["overnight_unit_return_sd_bp"] = fnum(float(full.std()))
    out["overnight_abs_return_over_15bp"] = [str(d) for d in full.index[full.abs() > 15]]
    out["unsigned_volume_note"] = "tickflow unsigned_volume is zero in every row; buy + sell used"
    return out


def main() -> int:
    """Run and write results.json."""
    out = run()
    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    h = out["H1"]
    for w in WINDOWS:
        s = h[w]
        print(
            f"{w}: trades {s['trades']}, net/trade {s['mean_net_per_trade_bp']}, "
            f"NW t {s['nw_t_daily']}, stress/trade {s['stress']['mean_net_per_trade_bp']}"
        )
    print("verdict:", out["kill_criteria"]["verdict"])
    print("causality passed:", out["causality"]["passed"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
