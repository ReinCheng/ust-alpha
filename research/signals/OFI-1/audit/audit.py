#!/usr/bin/env python3
"""OFI-1b independent audit: the strip-flow fade v01, rebuilt from its written description.

Usage:
    .venv/bin/python research/signals/OFI-1/audit/audit.py [--blind]

Rule (``research/signals/OFI-1/claude/REPORT.md``, Round 2, v01): for each of ZT, ZF, ZN, ZB, UB
the tick-rule signed volume of the last 10 one-minute bars of the traded contract (front, or the
second contract from the front's first notice day), divided by its trailing 20-trading-day
root-mean-square at the same clock (previous days only, at least 10 values); the strip score is
the mean over the five (at least four present); when |score| >= 3, fade in ZF at the open of the
next minute, hold 10 minutes, one position at a time; decisions 08:35-14:55 New York; no new entry
13:59-14:55 on scheduled FOMC days. Desk cost at USD 3k DV01 per order, two orders a round trip;
stress one tick + USD 2.50 per contract round trip.

Clock convention: clock ``k`` is the start of the 1-minute bar ``k``; the decision at clock ``k``
is taken at the end of minute ``k - 1`` and uses the bars starting at ``k - 10 .. k - 1``; entry
is the open of bar ``k`` and exit the open of bar ``k + 10`` (else the close of the last bar
before it).

Writes ``results.json`` (``results_blind.json`` with ``--blind``). Never writes desk-cost
parameters, P&L at any order size other than USD 3k DV01, or prices.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import ofi1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
STRIP = ("ZT", "ZF", "ZN", "ZB", "UB")
TRADED = "ZF"
DURATION = 4.1  # ZF yield duration (README section 1.7)
POINT_USD = 1000.0  # ZF: USD 100k face, USD 1,000 per price point
L_MIN = 10
H_MIN = 10
Z_THR = 3.0
TRAIL_DAYS = 20
MIN_HIST = 10
MIN_PRESENT = 4
SIZE_K = 3.0
STRESS_FEE_USD = 2.50
FIRST_MIN = 7 * 60  # grid starts at 07:00 New York
N_MIN = 540  # 07:00 .. 15:59
CLOCK_LO = 8 * 60 + 35 - FIRST_MIN  # 08:35
CLOCK_HI = 14 * 60 + 55 - FIRST_MIN  # 14:55
FOMC_LO = 13 * 60 + 59 - FIRST_MIN  # 13:59
CLOCKS = np.arange(CLOCK_LO, CLOCK_HI + 1)
WINDOWS = {
    "development": ("2010-06-07", "2018-12-31"),
    "validation": ("2019-01-01", "2022-12-31"),
    "calibration": ("2025-12-01", "2026-11-27"),
}
SEG_BREAK = pd.Timestamp("2023-01-01")  # extract gap; trailing windows restart after it

FloatArr = npt.NDArray[np.float64]
IntArr = npt.NDArray[np.int64]
BoolArr = npt.NDArray[np.bool_]


# ----------------------------------------------------------------------------- calendar, contracts
def trading_days() -> pd.DataFrame:
    """Regular sessions with a bar at or after 14:59 on their own date; segment id per gap."""
    s = ofi1.sessions()
    s = s.assign(date=pd.to_datetime(s["session_date"]))
    keep = s["regular"] & (s["n_bars"] > 300) & (s["last_hm_own_date"] >= "14:59")
    d = s.loc[keep, ["date"]].sort_values("date").reset_index(drop=True)
    d["seg"] = (d["date"] >= SEG_BREAK).astype(int)
    return d


def first_notice_day(expiration: pd.Timestamp) -> pd.Timestamp:
    """Last business day of the month before the delivery (expiration) month."""
    month_start = pd.Timestamp(expiration.year, expiration.month, 1)
    hol = USFederalHolidayCalendar().holidays(month_start - pd.Timedelta(days=40), month_start)
    d = month_start - pd.Timedelta(days=1)
    while d.weekday() >= 5 or d in hol:
        d -= pd.Timedelta(days=1)
    return d


def _contract_info(root: str, ids: pd.Series, symbols: pd.Series, dates: pd.Series) -> pd.DataFrame:
    """Expiration and tick of each (instrument id, symbol) live on ``date``.

    Databento reuses instrument ids across years and products, so an id alone is ambiguous: the
    match is on (id, raw symbol) and, among those, the earliest expiration on or after the date.
    """
    inst = pd.read_parquet(ofi1.study_dir() / "instruments.parquet")
    inst = inst.loc[
        inst["root"] == root, ["instrument_id", "raw_symbol", "expiration", "min_price_increment"]
    ]
    q = pd.DataFrame(
        {"row": np.arange(len(ids)), "iid": ids.to_numpy(), "sym": symbols.to_numpy(),
         "date": dates.to_numpy()}
    )  # fmt: skip
    q["iid"] = q["iid"].astype(np.int64)
    inst = inst.assign(iid=inst["instrument_id"].astype(np.int64))
    m = q.merge(inst, left_on=["iid", "sym"], right_on=["iid", "raw_symbol"], how="left")
    m = m[m["expiration"].isna() | (m["expiration"] >= m["date"])]
    m = m.sort_values(["row", "expiration"]).drop_duplicates("row")
    out = q[["row"]].merge(m[["row", "expiration", "min_price_increment"]], on="row", how="left")
    return out.sort_values("row").reset_index(drop=True)


def traded_contracts(root: str, days: pd.DataFrame) -> pd.DataFrame:
    """Per trading day: traded id (-1 if none), second-contract flag, front FND and tick.

    Traded = the session's front, or its second if the front's first notice day is on or before
    the session.
    """
    r = pd.read_parquet(ofi1.study_dir() / "rolls.parquet")
    r = r[r["root"] == root].copy()
    r["date"] = pd.to_datetime(r["session_date"])
    r = r.sort_values("date").reset_index(drop=True)
    fi = _contract_info(root, r["front_id"], r["front_symbol"], r["date"])
    r["front_exp"] = fi["expiration"].to_numpy()
    fnd_of = {
        pd.Timestamp(e): first_notice_day(pd.Timestamp(e)) for e in r["front_exp"].dropna().unique()
    }
    r["fnd"] = [fnd_of[pd.Timestamp(e)] if pd.notna(e) else pd.NaT for e in r["front_exp"]]
    use_second = (r["date"] >= r["fnd"]).to_numpy()
    second = r["second_id"].fillna(-1).astype(np.int64).to_numpy()
    r["tid"] = np.where(use_second, second, r["front_id"].astype(np.int64).to_numpy())
    r["tsym"] = np.where(use_second, r["second_symbol"], r["front_symbol"])
    r["second"] = use_second
    ok = r["tid"] >= 0
    r["tick"] = np.nan
    ti = _contract_info(root, r.loc[ok, "tid"], r.loc[ok, "tsym"], r.loc[ok, "date"])
    r.loc[ok, "tick"] = ti["min_price_increment"].to_numpy()
    m = days[["date"]].merge(
        r[["date", "tid", "tsym", "second", "fnd", "front_exp", "tick"]], on="date", how="left"
    )
    m["tid"] = m["tid"].fillna(-1).astype(np.int64)
    m["second"] = m["second"].fillna(False).astype(bool)
    return m


def traded_ids(root: str, days: pd.DataFrame) -> tuple[IntArr, BoolArr]:
    """Traded instrument id per trading day (-1 if none) and the second-contract flag."""
    m = traded_contracts(root, days)
    return m["tid"].to_numpy(dtype=np.int64), m["second"].to_numpy(dtype=bool)


# ----------------------------------------------------------------------------- grids
def _locate(
    frame: pd.DataFrame, days: pd.DataFrame, tid: IntArr
) -> tuple[pd.DataFrame, IntArr, IntArr]:
    """Rows of the traded contract on trading days, 07:00-15:59 NY, with day and minute index."""
    ny = frame["ts"].dt.tz_convert(NY)
    date = ny.dt.tz_localize(None).dt.normalize()
    minute = (ny.dt.hour * 60 + ny.dt.minute - FIRST_MIN).to_numpy()
    di = pd.Index(days["date"]).get_indexer(date)
    sess = pd.to_datetime(frame["session_date"]).to_numpy()
    ok = (di >= 0) & (minute >= 0) & (minute < N_MIN) & (sess == date.to_numpy())
    ok &= frame["instrument_id"].to_numpy().astype(np.int64) == np.where(di >= 0, tid[di], -2)
    return frame.loc[ok], di[ok], minute[ok]


@dataclass
class Flow:
    """Signed volume grid of one root (days x minutes); ``has`` marks minutes with a row."""

    sv: FloatArr
    has: BoolArr


@dataclass
class Prices:
    """Traded-contract price grids (days x minutes) and the tick size per day."""

    open_: FloatArr
    last_close: FloatArr  # close of the last bar at or before the minute (same day)
    tick: FloatArr
    has: BoolArr


def flow_grid(root: str, days: pd.DataFrame, source: str = "tick") -> Flow:
    """Signed volume (buy - sell) per minute of the traded contract; ``tick`` or ``true`` flow."""
    tid, _ = traded_ids(root, days)
    raw = ofi1.tickflow_1m(root) if source == "tick" else ofi1.flow_1m(root)
    f, di, mi = _locate(raw, days, tid)
    sv = np.zeros((len(days), N_MIN))
    has = np.zeros((len(days), N_MIN), dtype=bool)
    # flow_1m leaves a side NaN when that side had no trade in the minute (tickflow_1m has no
    # NaN); a NaN side is read as zero volume
    buy = f["buy_volume"].fillna(0.0)
    sell = f["sell_volume"].fillna(0.0)
    sv[di, mi] = (buy - sell).to_numpy(dtype=float)
    has[di, mi] = True
    return Flow(sv=sv, has=has)


def price_grid(root: str, days: pd.DataFrame) -> Prices:
    """Open and last-close grids of the traded contract of ``root``."""
    tc = traded_contracts(root, days)
    tid = tc["tid"].to_numpy(dtype=np.int64)
    b, di, mi = _locate(ofi1.bars_1m(root), days, tid)
    o = np.full((len(days), N_MIN), np.nan)
    c = np.full((len(days), N_MIN), np.nan)
    o[di, mi] = b["open"].to_numpy(dtype=float)
    c[di, mi] = b["close"].to_numpy(dtype=float)
    lc = pd.DataFrame(c).ffill(axis=1).to_numpy()
    tick = tc["tick"].to_numpy(dtype=float)
    return Prices(open_=o, last_close=lc, tick=tick, has=np.isfinite(o))


# ----------------------------------------------------------------------------- signal
def window_flow(fl: Flow, lag: int = L_MIN, *, empty_zero: bool = False) -> FloatArr:
    """Signed volume of bars ``k - lag .. k - 1`` at each decision clock.

    A window without any bar is NaN (missing data); with ``empty_zero`` it is 0 (round2.py's
    convention, used only for the reconciliation in step 2).
    """
    p = np.concatenate([np.zeros((fl.sv.shape[0], 1)), np.cumsum(fl.sv, axis=1)], axis=1)
    n = np.concatenate([np.zeros((fl.has.shape[0], 1)), np.cumsum(fl.has, axis=1)], axis=1)
    x = p[:, CLOCKS] - p[:, CLOCKS - lag]
    cnt = n[:, CLOCKS] - n[:, CLOCKS - lag]
    if empty_zero:
        return x
    return np.where(cnt > 0, x, np.nan)


def trailing_rms(x: FloatArr, seg: IntArr) -> FloatArr:
    """RMS of ``x`` at the same clock over the previous 20 trading days of the same segment.

    Day ``i`` uses days ``max(segment start, i - 20) .. i - 1`` only; NaN under 10 values.
    """
    q = np.where(np.isfinite(x), x * x, 0.0)
    c = np.isfinite(x).astype(float)
    pq = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(q, axis=0)])
    pc = np.vstack([np.zeros((1, x.shape[1])), np.cumsum(c, axis=0)])
    idx = np.arange(len(seg))
    seg_start = pd.Series(idx).groupby(seg).transform("min").to_numpy()
    lo = np.maximum(seg_start, idx - TRAIL_DAYS)
    s = pq[idx] - pq[lo]
    n = pc[idx] - pc[lo]
    with np.errstate(invalid="ignore", divide="ignore"):
        rms = np.sqrt(s / n)
    return np.where((n >= MIN_HIST) & (rms > 0), rms, np.nan)


def strip_score(
    flows: dict[str, Flow], seg: IntArr, *, empty_zero: bool = False
) -> tuple[FloatArr, dict[str, FloatArr]]:
    """Mean over the strip of flow / trailing RMS (at least four present) and the RMS grids."""
    zs, rmss = [], {}
    for r in STRIP:
        x = window_flow(flows[r], empty_zero=empty_zero)
        rms = trailing_rms(x, seg)
        rmss[r] = rms
        zs.append(x / rms)
    z = np.stack(zs)
    n = np.isfinite(z).sum(axis=0)
    with np.errstate(invalid="ignore"):
        sc = np.nanmean(np.where(np.isfinite(z), z, np.nan), axis=0)
    return np.where(n >= MIN_PRESENT, sc, np.nan), rmss


# ----------------------------------------------------------------------------- trades
def fomc_days(days: pd.DataFrame) -> BoolArr:
    """Scheduled FOMC statement days (``configs/calendars/fomc_events.csv``, scheduled == 1)."""
    f = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    dates = set(pd.to_datetime(f.loc[f["scheduled"] == 1, "date"]))
    return days["date"].isin(dates).to_numpy()


def _px(pr: Prices, d: int, j: int) -> float:
    """Open of bar ``j`` or, if missing, the close of the last bar before it."""
    o = pr.open_[d, j]
    return float(o) if np.isfinite(o) else float(pr.last_close[d, j - 1])


def simulate(
    score: FloatArr,
    pr: Prices,
    fomc: BoolArr,
    *,
    delay: int = 0,
    hold: int = H_MIN,
    block_missing: bool = False,
) -> pd.DataFrame:
    """Fade |score| >= 3: one position at a time; entry open of ``k + delay``, hold ``hold``.

    A decision at clock ``k`` blocks new decisions until clock ``k + hold``. A decision whose
    entry bar is missing is dropped and blocks nothing (with ``block_missing`` it still blocks the
    next ``hold`` minutes: round2.py's convention, used only for the reconciliation).
    """
    blocked = np.zeros(score.shape, dtype=bool)
    blocked[np.ix_(fomc, CLOCKS >= FOMC_LO)] = True
    with np.errstate(invalid="ignore"):
        cand = (np.abs(score) >= Z_THR) & ~blocked
    rows = []
    dropped = 0
    fallback = 0
    for d in np.flatnonzero(cand.any(axis=1)):
        nxt = -1
        for ci in np.flatnonzero(cand[d]):
            k = int(CLOCKS[ci])
            if k < nxt:
                continue
            e = k + delay
            pe = pr.open_[d, e]
            if not np.isfinite(pe):
                dropped += 1
                if block_missing:
                    nxt = k + hold
                continue
            x = e + hold
            fallback += int(not np.isfinite(pr.open_[d, x]))
            px = _px(pr, d, x)
            p1 = _px(pr, d, e + 1)
            sgn = -float(np.sign(score[d, ci]))
            scale = 1e4 / DURATION / pe
            rows.append(
                {
                    "day": int(d),
                    "clock": k,
                    "score": float(score[d, ci]),
                    "side": sgn,
                    "gross_bp": sgn * (px - pe) * scale,
                    "first_min_bp": sgn * (p1 - pe) * scale,
                    "rest_bp": sgn * (px - p1) * scale,
                    "stress_cost_bp": pr.tick[d] * scale
                    + STRESS_FEE_USD / (pe * POINT_USD * DURATION * 1e-4),
                }
            )
            nxt = k + hold
    out = pd.DataFrame(rows)
    out.attrs["dropped_missing_entry"] = dropped
    out.attrs["exit_fallback"] = fallback
    return out


# ----------------------------------------------------------------------------- statistics
def daily(trades: pd.DataFrame, col: str, days: pd.DataFrame, lo: str, hi: str) -> pd.Series:
    """Daily sum of ``col`` over the trading days of ``[lo, hi]`` (zero without a trade)."""
    mask = (days["date"] >= lo) & (days["date"] <= hi)
    idx = np.flatnonzero(mask.to_numpy())
    s = trades.groupby("day")[col].sum() if len(trades) else pd.Series(dtype=float)
    out = s.reindex(idx, fill_value=0.0)
    out.index = days["date"].to_numpy()[idx]
    return out


def summarize(
    tr: pd.DataFrame, rt_bp: float, days: pd.DataFrame, lo: str, hi: str
) -> dict[str, Any]:
    """Headline statistics of a trade list on window ``[lo, hi]`` (yield bp, USD at 3k)."""
    mask = ((days["date"] >= lo) & (days["date"] <= hi)).to_numpy()
    t = tr[mask[tr["day"].to_numpy()]].copy() if len(tr) else tr
    t["net_bp"] = t["gross_bp"] - rt_bp
    t["stress_bp"] = t["gross_bp"] - t["stress_cost_bp"]
    dn = daily(t, "net_bp", days, lo, hi)
    ds = daily(t, "stress_bp", days, lo, hi)
    sd = float(dn.std(ddof=1))
    big = dn.abs().idxmax()
    years = {str(y): round(float(v), 4) for y, v in dn.groupby(dn.index.year).mean().items()}
    return {
        "days": len(dn),
        "trades": len(t),
        "trades_per_day": round(len(t) / len(dn), 3),
        "gross_per_trade_bp": round(float(t["gross_bp"].mean()), 4),
        "net_per_trade_bp": round(float(t["net_bp"].mean()), 4),
        "hit_rate": round(float((t["net_bp"] > 0).mean()), 3),
        "first_minute_gross_per_trade_bp": round(float(t["first_min_bp"].mean()), 4),
        "minutes_1_to_10_gross_per_trade_bp": round(float(t["rest_bp"].mean()), 4),
        "daily_net_bp": round(float(dn.mean()), 4),
        "nw_t": round(desk_cost.nw_t(dn.to_numpy()), 2),
        "sharpe_annual": round(float(dn.mean()) / sd * math.sqrt(252), 2),
        "usd_per_day_3k": round(float(dn.mean()) * 1000 * SIZE_K, 1),
        "stress_daily_net_bp": round(float(ds.mean()), 4),
        "stress_nw_t": round(desk_cost.nw_t(ds.to_numpy()), 2),
        "median_day_bp": round(float(dn.median()), 4),
        "largest_abs_day": str(pd.Timestamp(big).date()),
        "largest_abs_day_bp": round(float(dn.loc[big]), 4),
        "daily_net_without_largest_day_bp": round(float(dn.drop(big).mean()), 4),
        "daily_net_by_year_bp": years,
    }


def window_stats(
    tr: pd.DataFrame, rt_bp: float, days: pd.DataFrame, names: tuple[str, ...]
) -> dict[str, Any]:
    """``summarize`` for each named window."""
    return {w: summarize(tr, rt_bp, days, *WINDOWS[w]) for w in names}


def rest_only(tr: pd.DataFrame) -> pd.DataFrame:
    """Entry at the open of k + 1, exit unchanged at k + 10 (the 1->10 leg of the same trades)."""
    t = tr.copy()
    t["gross_bp"] = t["rest_bp"]
    return t


# ----------------------------------------------------------------------------- audits
def _same(a: FloatArr, b: FloatArr) -> bool:
    return bool(np.array_equal(a, b, equal_nan=True))


def causality(
    flows: dict[str, Flow], pr: Prices, days: pd.DataFrame, fomc: BoolArr, score: FloatArr
) -> list[dict[str, Any]]:
    """Corrupt all flow and prices at and after a cut minute; the signal before it must not move."""
    seg = days["seg"].to_numpy()
    rng = np.random.default_rng(7)
    base = simulate(score, pr, fomc)
    out = []
    picks = [
        ("2012-03-14", "10:17"),
        ("2016-11-09", "09:42"),
        ("2018-06-13", "13:05"),
        ("2020-03-16", "11:31"),
        ("2026-05-06", "14:22"),
    ]
    for ds, hm in picks:
        d0 = int(pd.Index(days["date"]).get_indexer([pd.Timestamp(ds)])[0])
        m0 = int(hm[:2]) * 60 + int(hm[3:]) - FIRST_MIN
        after = np.zeros((len(days), N_MIN), dtype=bool)
        after[d0 + 1 :] = True
        after[d0, m0:] = True
        cf = {}
        for r, fl in flows.items():
            sv = fl.sv.copy()
            has = fl.has.copy()
            sv[after] = rng.normal(0, 1e5, after.sum())
            has[after] = rng.random(after.sum()) < 0.5
            sv[~has & after] = 0.0
            cf[r] = Flow(sv=sv, has=has)
        sc2, _ = strip_score(cf, seg)
        cp = Prices(
            open_=np.where(after, pr.open_ * 1.05, pr.open_),
            last_close=np.where(after, pr.last_close * 0.95, pr.last_close),
            tick=pr.tick,
            has=pr.has,
        )
        before = np.zeros(score.shape, dtype=bool)
        before[:d0] = True
        before[d0, m0 >= CLOCKS] = True
        later = ~before
        tr2 = simulate(sc2, cp, fomc)

        def dec(t: pd.DataFrame, d0: int = d0, m0: int = m0) -> list[tuple[int, int, float]]:
            keep = (t["day"] < d0) | ((t["day"] == d0) & (t["clock"] <= m0))
            k = t.loc[keep]
            return list(zip(k["day"], k["clock"], k["side"], strict=True))

        out.append(
            {
                "cut_ny": f"{ds} {hm}",
                "score_before_cut_unchanged": _same(score[before], sc2[before]),
                "score_after_cut_changed_cells": int(
                    (~np.isclose(score[later], sc2[later], equal_nan=True)).sum()
                ),
                "decisions_before_cut_unchanged": dec(base) == dec(tr2),
                "decisions_before_cut": len(dec(base)),
            }
        )
    return out


def rms_checks(
    flows: dict[str, Flow], days: pd.DataFrame, rmss: dict[str, FloatArr]
) -> dict[str, Any]:
    """Trailing RMS uses earlier days only: corrupt day d0 entirely; brute-force recompute."""
    seg = days["seg"].to_numpy()
    d0 = int(pd.Index(days["date"]).get_indexer([pd.Timestamp("2017-05-10")])[0])
    fl = flows["ZN"]
    sv = fl.sv.copy()
    sv[d0] *= 1000.0
    rms2 = trailing_rms(window_flow(Flow(sv=sv, has=fl.has)), seg)
    rms0 = rmss["ZN"]
    rng = np.random.default_rng(11)
    x = {r: window_flow(flows[r]) for r in STRIP}
    worst = 0.0
    n_ok = 0
    for _ in range(300):
        r = STRIP[rng.integers(len(STRIP))]
        i = int(rng.integers(len(days)))
        c = int(rng.integers(len(CLOCKS)))
        start = int(np.flatnonzero(seg == seg[i])[0])
        prev = x[r][max(start, i - TRAIL_DAYS) : i, c]
        prev = prev[np.isfinite(prev)]
        ref = math.sqrt(float(np.mean(prev**2))) if len(prev) >= MIN_HIST else math.nan
        got = float(rmss[r][i, c])
        both_nan = math.isnan(ref) and math.isnan(got)
        if both_nan or (ref > 0 and abs(got / ref - 1) < 1e-9):
            n_ok += 1
        else:
            worst = max(worst, abs(got - ref))
    return {
        "corrupt_day": "2017-05-10 (ZN flow x1000)",
        "rms_same_day_unchanged": _same(rms0[d0], rms2[d0]),
        "rms_next_day_changed": not _same(rms0[d0 + 1], rms2[d0 + 1]),
        "rms_21_days_later_unchanged": _same(rms0[d0 + 21], rms2[d0 + 21]),
        "brute_force_matches": f"{n_ok}/300",
        "brute_force_worst_abs_diff": worst,
    }


def timing_and_data_checks(
    tr: pd.DataFrame,
    score: FloatArr,
    days: pd.DataFrame,
    fomc: BoolArr,
    second_used: BoolArr,
    pr: Prices,
) -> dict[str, Any]:
    """FOMC skip, roll, first-20-days, missing bars and clock-range checks on the trade list."""
    seg = days["seg"].to_numpy()
    fom_tr = tr[fomc[tr["day"].to_numpy()] & (tr["clock"] >= FOMC_LO)]
    first_valid = {}
    for s in (0, 1):
        idx = np.flatnonzero(seg == s)
        ok = np.isfinite(score[idx]).any(axis=1)
        first_valid[str(s)] = {
            "segment_first_day": str(days["date"].iloc[idx[0]].date()),
            "first_day_with_score": str(days["date"].iloc[idx[np.argmax(ok)]].date()),
            "trading_days_before_first_score": int(np.argmax(ok)),
        }
    gaps = tr.sort_values(["day", "clock"]).groupby("day")["clock"].diff().dropna()

    def hm(m: int) -> str:
        t = m + FIRST_MIN
        return f"{t // 60:02d}:{t % 60:02d}"

    ex = tr.iloc[0]
    k = int(ex["clock"])
    return {
        "example_trade": {
            "date": str(days["date"].iloc[int(ex["day"])].date()),
            "decision_after_bar_ny": hm(k - 1),
            "flow_bars_ny": f"{hm(k - L_MIN)}..{hm(k - 1)}",
            "entry_bar_open_ny": hm(k),
            "exit_bar_open_ny": hm(k + H_MIN),
        },
        "clock_range_ny": [hm(int(tr["clock"].min())), hm(int(tr["clock"].max()))],
        "min_gap_between_entries_min": int(gaps.min()) if len(gaps) else None,
        "trades_on_fomc_days_13_59_to_14_55": len(fom_tr),
        "trades_on_fomc_days_total": int(fomc[tr["day"].to_numpy()].sum()),
        "trades_on_second_contract_days": int(second_used[tr["day"].to_numpy()].sum()),
        "days_second_contract_traded_zf": int(second_used.sum()),
        "first_score_per_segment": first_valid,
        "dropped_missing_entry_bar": int(tr.attrs.get("dropped_missing_entry", 0)),
        "exit_used_last_close_fallback": int(tr.attrs.get("exit_fallback", 0)),
        "zf_entry_minutes_missing_share": round(float(1 - pr.has[:, CLOCKS].mean()), 5),
    }


def placebo(
    score: FloatArr, pr: Prices, days: pd.DataFrame, fomc: BoolArr, rt_bp: float, n: int = 20
) -> dict[str, Any]:
    """Score of a random earlier day (previous 20, same segment) at the same clock; n seeds."""
    seg = days["seg"].to_numpy()
    idx = np.arange(len(days))
    start = pd.Series(idx).groupby(seg).transform("min").to_numpy()
    avail = np.minimum(TRAIL_DAYS, idx - start)
    res: dict[str, list[dict[str, float]]] = {w: [] for w in WINDOWS}
    for s in range(n):
        rng = np.random.default_rng(1000 + s)
        back = np.where(avail > 0, rng.integers(1, np.maximum(avail, 1) + 1), 0)
        sp = np.where((avail > 0)[:, None], score[idx - back], np.nan)
        tr = simulate(sp, pr, fomc)
        for w in WINDOWS:
            st = summarize(tr, rt_bp, days, *WINDOWS[w])
            res[w].append(
                {
                    "gross_per_trade_bp": st["gross_per_trade_bp"],
                    "daily_net_bp": st["daily_net_bp"],
                    "nw_t": st["nw_t"],
                    "trades_per_day": st["trades_per_day"],
                }
            )
    out: dict[str, Any] = {}
    for w, v in res.items():
        f = pd.DataFrame(v)
        out[w] = {
            "seeds": n,
            "mean_gross_per_trade_bp": round(float(f["gross_per_trade_bp"].mean()), 4),
            "mean_daily_net_bp": round(float(f["daily_net_bp"].mean()), 4),
            "nw_t_range": [float(f["nw_t"].min()), float(f["nw_t"].max())],
            "seeds_with_nw_t_ge_2": int((f["nw_t"] >= 2).sum()),
            "mean_trades_per_day": round(float(f["trades_per_day"].mean()), 3),
        }
    return out


# ----------------------------------------------------------------------------- main
def main(blind: bool) -> dict[str, Any]:
    """Run the blind replication and the audit checks; write the results file."""
    days = trading_days()
    seg = days["seg"].to_numpy()
    rt_bp = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")[TRADED].round_trip_bp(SIZE_K)
    fomc = fomc_days(days)
    flows = {r: flow_grid(r, days, "tick") for r in STRIP}
    pr = price_grid(TRADED, days)
    _, second_used = traded_ids(TRADED, days)
    score, rmss = strip_score(flows, seg)

    tr = simulate(score, pr, fomc)
    tr1 = simulate(score, pr, fomc, delay=1)
    hist = ("development", "validation")
    out: dict[str, Any] = {
        "rule": "OFI-1b v01 rebuilt from the REPORT.md description (blind)",
        "size": "USD 3k DV01 per order, two orders a round trip (desk cost)",
        "trading_days": {
            w: int(((days["date"] >= a) & (days["date"] <= b)).sum())
            for w, (a, b) in WINDOWS.items()
        },
        "headline": window_stats(tr, rt_bp, days, hist),
        "one_minute_later_entry_k1_exit_k11": window_stats(tr1, rt_bp, days, hist),
        "one_minute_later_entry_k1_exit_k10": window_stats(rest_only(tr), rt_bp, days, hist),
        "calibration_tick_flow": window_stats(tr, rt_bp, days, ("calibration",)),
    }
    dev, val = out["headline"]["development"], out["headline"]["validation"]
    out["gate_amendment_1"] = {
        "development_nw_t_ge_2_5": dev["nw_t"] >= 2.5,
        "validation_daily_net_positive": val["daily_net_bp"] > 0,
    }
    # (e) calibration year on true aggressor flow
    tflows = {r: flow_grid(r, days, "true") for r in STRIP}
    tscore, _ = strip_score(tflows, seg)
    ttr = simulate(tscore, pr, fomc)
    out["calibration_true_flow"] = window_stats(ttr, rt_bp, days, ("calibration",))
    out["calibration_true_flow_one_minute_later"] = window_stats(
        simulate(tscore, pr, fomc, delay=1), rt_bp, days, ("calibration",)
    )
    if not blind:
        out["audit"] = {
            "causality": causality(flows, pr, days, fomc, score),
            "trailing_rms": rms_checks(flows, days, rmss),
            "timing_and_data": timing_and_data_checks(tr, score, days, fomc, second_used, pr),
            "placebo": placebo(score, pr, days, fomc, rt_bp),
        }
    name = "results_blind.json" if blind else "results.json"
    (HERE / name).write_text(json.dumps(out, indent=2, default=str) + "\n")
    return out


if __name__ == "__main__":
    res = main(blind="--blind" in sys.argv)
    sys.stdout.write(json.dumps(res["headline"], indent=1, default=str)[:4000] + "\n")
