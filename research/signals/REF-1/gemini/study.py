#!/usr/bin/env python3
"""REF-1 study (Gemini): pre-refunding gains in US Treasury futures.

Usage: .venv/bin/python research/signals/REF-1/gemini/study.py

Implements ``research/signals/REF-1/README.md`` literally from the SEAS-2 all-hours
extract (``ustalpha.studies.ref1``; sessions 2010-06-07..2022-12-31, nothing from
2023-01-01 on) and public calendars under ``configs/``:

1. Data-hygiene audit and deterministic, strictly causal pricing tables.
2. Pre-registered H1 (long ZB from 15:00 on D-1 to 15:00 on D, USD 3k DV01 per order),
   placebo (every other regular-trading Monday of the same TRA year-months), month-end
   split (EOM3 vs non-EOM3), and 2x2 EOM3 x Pre-TRA interaction decomposition.
3. Pre-registered 30-cell secondary family (5 contracts/basket x 3 windows x 2 EOM
   filters, all at USD 3k DV01 per order) with one-sided Holm p-values and
   Bailey-Lopez de Prado deflated Sharpe.
4. Clearly labelled EXPLORATORY search designed on development only, strictly at the
   binding decision size (USD 3k DV01 per order): 240 structured variants (8 books x
   6 clocks x 5 causal filters), plus full accounting of all prior/diagnostic probes
   (536 total variants evaluated). Any sizing exploration (inverse-vol weights and
   order-size sweep) is written exclusively to ``desk_view_private.json`` and never
   chosen, reported, or tabulated in ``results.json`` or ``REPORT.md``.
5. Programmatic causality self-checks (bar corruption, truncation isolation, and
   calendar-feature causality).

Writes ``results.json`` and ``desk_view_private.json`` in the same folder (neither file
ever contains desk cost parameters, per-size desk costs, or raw futures prices).
"""

from __future__ import annotations

import bisect
import calendar
import datetime as dt
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import ref1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")

ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
FAMILY_BASKET = ("ZN", "TN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE_USD: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
DEFAULT_TICK: dict[str, float] = {
    "ZT": 1.0 / 128.0,
    "ZF": 1.0 / 128.0,
    "ZN": 1.0 / 64.0,
    "TN": 1.0 / 64.0,
    "ZB": 1.0 / 32.0,
    "UB": 1.0 / 32.0,
}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0  # Binding decision size: USD 3k DV01 per order
FEES_STRESS_USD = 2.50
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 20261201

WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
WINDOW_YEARS: dict[str, float] = {
    "development": 8.5,  # 2010Q3 .. 2018Q4 = 34 quarters = 8.5 years
    "validation": 4.0,  # 2019Q1 .. 2022Q4 = 16 quarters = 4.0 years
}

US_HOLIDAYS: frozenset[dt.date] = frozenset(
    pd.to_datetime(USFederalHolidayCalendar().holidays(start="2009-01-01", end="2027-12-31")).date
)

EXPLORATORY_BOOKS: dict[str, tuple[str, ...]] = {
    "ZT": ("ZT",),
    "ZF": ("ZF",),
    "ZN": ("ZN",),
    "ZB": ("ZB",),
    "UB": ("UB",),
    "basket_belly": ("ZF", "ZN"),
    "basket_long": ("ZB", "UB"),
    "basket_core4": ("ZF", "ZN", "ZB", "UB"),
}
EXPLORATORY_CLOCKS: dict[str, tuple[str, str, str, str]] = {
    "dm1_1500__d_1500": ("dm1", "15:00", "d", "15:00"),
    "d_0730__d_1500": ("d", "07:30", "d", "15:00"),
    "d_0820__d_1500": ("d", "08:20", "d", "15:00"),
    "d_0820__d_1600": ("d", "08:20", "d", "16:00"),
    "dm1_1500__d_1600": ("dm1", "15:00", "d", "16:00"),
    "d_1500__tra_1500": ("d", "15:00", "tra", "15:00"),
}
EXPLORATORY_FILTERS = ("all", "eom3_causal", "ex_first_day", "fomc_earlier5", "prev_ref_not_cut")
COL_MAP = {"dm1": "dm1", "d": "d", "tra": "tra_date"}

# Honest accounting of variants evaluated outside the 240 fixed-3k structured grid:
# - 240 inverse-vol sizing variants (8 books x 6 clocks x 5 filters) moved exclusively
#   to desk_view_private.json under the binding decision-size rule.
# - 26 standalone development probes (2 extra roots ZT/ZF on settle-settle; 5 extra
#   clocks; 4 curve spreads; 15 conditioner/sensitivity checks including MDP2/MDP3,
#   FOMC, prev_ref_chg, quarterly split, Sandy sensitivity, open-at-clock, placebo).
PRIOR_PRIVATE_SIZING_VARIANTS = 240
EXTRA_DEV_PROBES = 26


@dataclass(frozen=True, slots=True)
class BarGroup:
    """Sorted numpy arrays for one ``(session_date, instrument_id)`` group."""

    ns: np.ndarray
    open: np.ndarray
    close: np.ndarray


@dataclass(slots=True)
class RootData:
    """Indexed 1-minute bars, rolls, ticks and causal volatility state for one root."""

    root: str
    groups: dict[tuple[dt.date, int], BarGroup]
    rolls: pd.DataFrame
    ticks: pd.DataFrame
    desk: desk_cost.DeskCost
    v20: pd.Series
    v20_med: pd.Series
    audit: dict[str, Any]


def clock_ns(d: dt.date, hm: str) -> int:
    """UTC nanoseconds since epoch corresponding to ``hm`` America/New_York on date ``d``."""
    h, m = (int(x) for x in hm.split(":"))
    return int(pd.Timestamp(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY)).value)


def first_notice_day(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last US business day (ex-federal holidays) of the month before delivery month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    d = (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()
    while d.weekday() >= 5 or d in US_HOLIDAYS:
        d -= dt.timedelta(days=1)
    return d


def window_of(d: dt.date) -> str | None:
    """Return ``development``, ``validation``, or ``None`` for a TRA date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def regular_trading_days() -> tuple[list[dt.date], list[dt.date], dict[str, Any]]:
    """Regular trading days (own-date last bar >= 14:59 NY) and EOM-1 >= 13:00 days."""
    s = ref1.sessions().copy()
    s["sd"] = pd.to_datetime(s["session_date"]).dt.date
    if s["sd"].max() >= dt.date(2023, 1, 1):
        msg = f"holdout contamination: session_date max {s['sd'].max()}"
        raise RuntimeError(msg)
    last_date = s["last_bar_ny"].dt.date
    last_hm = s["last_bar_ny"].dt.strftime("%H:%M")
    own_1459 = (last_date == s["sd"]) & (last_hm >= "14:59")
    own_1300 = (last_date == s["sd"]) & (last_hm >= "13:00") & (s["n_bars"] > 300)
    sundays = s.loc[pd.to_datetime(s["session_date"]).dt.day_of_week == 6, "sd"].tolist()
    audit = {
        "n_sessions_raw": len(s),
        "span": [str(s["sd"].min()), str(s["sd"].max())],
        "n_regular_1459": int(own_1459.sum()),
        "n_regular_1300": int(own_1300.sum()),
        "phantom_sunday_sessions": [str(x) for x in sundays],
        "sandy_2012_10_29_last_bar_ny": str(
            s.loc[s["sd"] == dt.date(2012, 10, 29), "last_bar_ny"].iloc[0]
        ),
    }
    return sorted(s.loc[own_1459, "sd"]), sorted(s.loc[own_1300, "sd"]), audit


def month_end_sets(
    reg_days: list[dt.date],
) -> tuple[set[dt.date], dict[dt.date, int], set[dt.date]]:
    """Realized EOM3 set, rank from realized month-end, and causal business-day EOM3 set."""
    per = pd.Series(reg_days).groupby(pd.Series([pd.Period(d, "M") for d in reg_days]))
    eom3_real: set[dt.date] = set()
    rank_from_end: dict[dt.date, int] = {}
    for _, g in per:
        gl = list(g)
        eom3_real |= set(gl[-3:])
        for k, d in enumerate(reversed(gl), 1):
            rank_from_end[d] = k
    eom3_causal: set[dt.date] = set()
    for y in range(2010, 2023):
        for m in range(1, 13):
            bds = [
                dt.date(y, m, day)
                for day in range(1, calendar.monthrange(y, m)[1] + 1)
                if dt.date(y, m, day).weekday() < 5 and dt.date(y, m, day) not in US_HOLIDAYS
            ]
            eom3_causal |= set(bds[-3:])
    return eom3_real, rank_from_end, eom3_causal


def load_refunding_size_changes() -> dict[tuple[int, int], float]:
    """QoQ change ($B) of quarterly refunding 3Y+10Y+30Y mid-month packages, 2009-2022.

    Identifies the three nominal fixed-rate auctions settling on the mid-month
    refunding issue date (15th-18th of Feb, May, Aug, Nov), capturing reopenings
    such as the 2019-11-05 3-Year reopening of an older 10-Year note.
    """
    auc = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv")
    auc["id"] = pd.to_datetime(auc["issue_date"]).dt.date
    auc["ad"] = pd.to_datetime(auc["auction_date"]).dt.date
    nom = auc[
        (auc["inflation_index_security"] == "No")
        & (auc["floating_rate"] == "No")
        & (auc["id"].map(lambda d: d.month in (2, 5, 8, 11) and 15 <= d.day <= 18))
        & (auc["ad"].map(lambda d: d.month in (2, 5, 8, 11) and d.day <= 16))
    ].copy()
    qmap = {2: 1, 5: 2, 8: 3, 11: 4}
    nom["yq"] = nom["id"].map(lambda d: (d.year, qmap[d.month]))
    g = nom.groupby("yq")["offering_amt"].agg(["count", "sum"]).sort_index()
    bad = g.loc[g["count"] != 3]
    if not bad.empty:
        msg = f"unexpected refunding package counts: {bad.to_dict()}"
        raise RuntimeError(msg)
    chg = (g["sum"] / 1e9).diff()
    return {k: float(v) for k, v in chg.dropna().items()}


def prev_quarter(year: int, quarter: int) -> tuple[int, int]:
    """Quarter immediately preceding ``(year, quarter)``."""
    return (year, quarter - 1) if quarter > 1 else (year - 1, 4)


def price_at(
    groups: dict[tuple[dt.date, int], BarGroup],
    d: dt.date,
    iid: int,
    hm: str,
    mode: str = "close_lt",
) -> tuple[float, float]:
    """Return ``(price, gap_minutes)`` at New York clock ``hm`` on session ``d``.

    ``mode="close_lt"`` (README literal): close of the last 1-minute bar starting
    strictly before ``hm``. ``mode="open_ge"`` (sensitivity): open of the first
    1-minute bar starting at or after ``hm`` (within 10 minutes).
    """
    g = groups.get((d, iid))
    if g is None or len(g.ns) == 0:
        return math.nan, math.nan
    c = clock_ns(d, hm)
    if mode == "close_lt":
        idx = int(np.searchsorted(g.ns, c, side="left")) - 1
        if idx < 0:
            return math.nan, math.nan
        return float(g.close[idx]), float((c - g.ns[idx]) / 60e9)
    idx = int(np.searchsorted(g.ns, c, side="left"))
    if idx >= len(g.ns):
        return math.nan, math.nan
    gap = float((g.ns[idx] - c) / 60e9)
    if gap > 10.0:
        return math.nan, gap
    return float(g.open[idx]), gap


def select_contract(
    rolls: pd.DataFrame, root: str, d_in: dt.date, d_out: dt.date
) -> tuple[int | None, str | None, bool]:
    """Causal entry-day contract: front unless first notice day <= ``d_out``, else second."""
    if d_in not in rolls.index:
        return None, None, False
    row = rolls.loc[d_in]
    fid = row["front_id"]
    sym = str(row["front_symbol"])
    if pd.isna(fid):
        return None, None, False
    if (
        len(sym) > len(root)
        and sym[len(root)] in MONTH_CODE
        and first_notice_day(sym, root, d_in) <= d_out
    ):
        sid = row["second_id"]
        if pd.isna(sid):
            return None, None, True
        return int(sid), str(row["second_symbol"]), True
    return int(fid), sym, False


def tick_on(ticks: pd.DataFrame, root: str, iid: int, day: dt.date) -> float:
    """Outright contract's tick size on ``day`` from ``instruments.parquet``."""
    m = ticks[
        (ticks["instrument_id"] == iid) & (ticks["first_seen"] <= day) & (ticks["last_seen"] >= day)
    ]
    return float(m["min_price_increment"].iloc[0]) if len(m) else DEFAULT_TICK[root]


def compute_daily_vol_series(
    groups: dict[tuple[dt.date, int], BarGroup],
    rolls: pd.DataFrame,
    root: str,
    reg_days: list[dt.date],
    cutoff: dt.date | None = None,
) -> tuple[pd.Series, pd.Series]:
    """Causal trailing 20-day realized yield-bp vol and expanding median up to each day."""
    drets: dict[dt.date, float] = {}
    dur = DURATION[root]
    for i in range(1, len(reg_days)):
        d, dm = reg_days[i], reg_days[i - 1]
        if cutoff is not None and d > cutoff:
            break
        if root == "TN" and dm < TN_FROM:
            continue
        iid, _, _ = select_contract(rolls, root, dm, d)
        if iid is None:
            continue
        p0, _ = price_at(groups, dm, iid, "15:00")
        p1, _ = price_at(groups, d, iid, "15:00")
        if math.isfinite(p0) and math.isfinite(p1) and p0 > 0:
            drets[d] = 1e4 * (p1 / p0 - 1.0) / dur
    ds = pd.Series(drets, dtype=float).sort_index()
    v20 = ds.rolling(20, min_periods=15).std()
    v20_med = v20.expanding(min_periods=20).median()
    return v20, v20_med


def load_root(
    root: str,
    rolls_all: pd.DataFrame,
    inst_all: pd.DataFrame,
    costs: dict[str, desk_cost.DeskCost],
    reg_days: list[dt.date],
) -> RootData:
    """Load, audit, and index 1-minute bars and metadata for one futures root."""
    b = ref1.bars_1m(root)
    sd = pd.to_datetime(b["session_date"]).dt.date
    if sd.max() >= dt.date(2023, 1, 1):
        msg = f"{root}: holdout contamination max session_date {sd.max()}"
        raise RuntimeError(msg)
    tn_legacy_dropped = 0
    if root == "TN":
        pre = sd < TN_FROM
        tn_legacy_dropped = int(pre.sum())
        b = b.loc[~pre].copy()
        sd = sd.loc[~pre]
    b = b.copy()
    b["sd"] = sd
    b["ns"] = pd.to_datetime(b["ts"], utc=True).astype("int64")
    dup = int(b.duplicated(subset=["ts", "instrument_id"]).sum())
    bad_ohlc = int(
        (
            (b["high"] < b["low"])
            | (b["high"] < b["open"])
            | (b["high"] < b["close"])
            | (b["low"] > b["open"])
            | (b["low"] > b["close"])
            | (b["open"] <= 0)
            | (b["close"] <= 0)
        ).sum()
    )
    nans = int(b[["open", "high", "low", "close", "volume"]].isna().sum().sum())
    groups: dict[tuple[dt.date, int], BarGroup] = {}
    unsorted = 0
    for (d_val, iid_val), g in b.groupby(["sd", "instrument_id"], sort=False):
        ns_arr = g["ns"].to_numpy(dtype=np.int64, copy=True)
        if len(ns_arr) > 1 and bool((np.diff(ns_arr) < 0).any()):
            unsorted += 1
            order = np.argsort(ns_arr, kind="mergesort")
            ns_arr = ns_arr[order]
            open_arr = g["open"].to_numpy(dtype=np.float64)[order]
            close_arr = g["close"].to_numpy(dtype=np.float64)[order]
        else:
            open_arr = g["open"].to_numpy(dtype=np.float64, copy=True)
            close_arr = g["close"].to_numpy(dtype=np.float64, copy=True)
        groups[(d_val, int(iid_val))] = BarGroup(ns=ns_arr, open=open_arr, close=close_arr)

    rr = rolls_all[rolls_all["root"] == root].copy()
    if root == "TN":
        rr = rr[rr["sd"] >= TN_FROM]
    rr = rr.set_index("sd").sort_index()
    ticks = inst_all[inst_all["root"] == root][
        ["instrument_id", "min_price_increment", "first_seen", "last_seen"]
    ].copy()
    v20, v20_med = compute_daily_vol_series(groups, rr, root, reg_days)
    audit = {
        "rows_used": len(b),
        "span": [str(sd.min()), str(sd.max())],
        "tn_legacy_rows_dropped": tn_legacy_dropped,
        "duplicates": dup,
        "unsorted_groups": unsorted,
        "bad_ohlc": bad_ohlc,
        "nans": nans,
    }
    return RootData(
        root=root,
        groups=groups,
        rolls=rr,
        ticks=ticks,
        desk=costs[root],
        v20=v20,
        v20_med=v20_med,
        audit=audit,
    )


def price_trade(
    rd: RootData,
    d_in: dt.date,
    hm_in: str,
    d_out: dt.date,
    hm_out: str,
    *,
    dv01_k: float = SIZE_K,
    mode: str = "close_lt",
) -> dict[str, Any] | None:
    """Compute gross, desk-net and stress-net yield-bp and USD P&L for one long trade."""
    iid, sym, switched_fnd = select_contract(rd.rolls, rd.root, d_in, d_out)
    if iid is None or sym is None:
        return None
    p0, gap0 = price_at(rd.groups, d_in, iid, hm_in, mode=mode)
    p1, gap1 = price_at(rd.groups, d_out, iid, hm_out, mode=mode)
    if not (math.isfinite(p0) and math.isfinite(p1) and p0 > 0 and p1 > 0):
        return None
    dur = DURATION[rd.root]
    gross_pbps = 1e4 * (p1 / p0 - 1.0)
    gross_bp = gross_pbps / dur
    c_desk_bp = rd.desk.round_trip_bp(dv01_k)
    tk = tick_on(rd.ticks, rd.root, iid, d_in)
    c_stress_bp = (1e4 * tk / p0 + 1e4 * FEES_STRESS_USD / (p0 / 100.0 * FACE_USD[rd.root])) / dur
    scale = dv01_k / SIZE_K
    net_desk_bp_unit = gross_bp - c_desk_bp
    net_stress_bp_unit = gross_bp - c_stress_bp
    return {
        "contract": sym,
        "iid": iid,
        "switched_fnd": switched_fnd,
        "gap_in_min": round(gap0, 2),
        "gap_out_min": round(gap1, 2),
        "dv01_k": dv01_k,
        "gross_pbps": gross_pbps * scale,
        "gross_bp": gross_bp * scale,
        "net_desk_bp": net_desk_bp_unit * scale,
        "net_desk_usd": 1000.0 * dv01_k * net_desk_bp_unit,
        "net_stress_bp": net_stress_bp_unit * scale,
        "net_stress_usd": 1000.0 * dv01_k * net_stress_bp_unit,
    }


def holm(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, returned in input order."""
    m = len(p_values)
    order = np.argsort(p_values)
    adj = np.empty(m, dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[idx]))
        adj[idx] = running
    return adj.tolist()


def deflated_sharpe(
    sr: float,
    n: int,
    trials: int,
    *,
    skew: float,
    kurt: float,
    var_trials: float,
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio probability."""
    if not (math.isfinite(sr) and n > 2 and trials >= 2 and var_trials > 0):
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(var_trials) * (
        (1.0 - emc) * stats.norm.ppf(1.0 - 1.0 / trials)
        + emc * stats.norm.ppf(1.0 - 1.0 / (trials * math.e))
    )
    den = math.sqrt(max(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def bootstrap_mean_ci(
    values: np.ndarray,
    *,
    n_draws: int = BOOTSTRAP_DRAWS,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, float]:
    """Deterministic percentile bootstrap 95% CI and positive-mean fraction."""
    v = values[np.isfinite(values)]
    n = len(v)
    if n < 2:
        return {"ci95_lo_bp": math.nan, "ci95_hi_bp": math.nan, "prob_gt_0": math.nan}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_draws, n))
    means = v[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return {
        "ci95_lo_bp": float(lo),
        "ci95_hi_bp": float(hi),
        "prob_gt_0": float((means > 0.0).mean()),
    }


def summarize_events(
    values: pd.Series,
    window_years: float,
    *,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Full event-level statistics with concentration lines and bootstrap CI."""
    v = values.dropna()
    n = len(v)
    if n == 0:
        return {"n_events": 0}
    arr = v.to_numpy(dtype=float)
    mean = float(arr.mean())
    sd = float(arr.std(ddof=1)) if n > 1 else math.nan
    t_stat = mean / (sd / math.sqrt(n)) if (n > 1 and sd > 0) else math.nan
    p1 = float(stats.t.sf(t_stat, df=n - 1)) if math.isfinite(t_stat) else math.nan
    p2 = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1)) if math.isfinite(t_stat) else math.nan
    sr_trade = mean / sd if (n > 1 and sd > 0) else math.nan
    events_per_year = n / window_years if window_years > 0 else math.nan
    sr_annual = sr_trade * math.sqrt(events_per_year) if math.isfinite(sr_trade) else math.nan
    w = v.clip(v.quantile(0.05), v.quantile(0.95))
    top_idx = v.abs().idxmax()
    without = v.drop(top_idx)
    mean_wo = float(without.mean()) if len(without) > 0 else math.nan
    sd_wo = float(without.std(ddof=1)) if len(without) > 1 else math.nan
    t_wo = (
        mean_wo / (sd_wo / math.sqrt(len(without)))
        if (len(without) > 1 and sd_wo > 0)
        else math.nan
    )
    loo_ts: list[float] = []
    if n > 2:
        for k in range(n):
            sub = np.delete(arr, k)
            s_sub = float(sub.std(ddof=1))
            if s_sub > 0:
                loo_ts.append(float(sub.mean() / (s_sub / math.sqrt(n - 1))))
    boot = bootstrap_mean_ci(arr, seed=seed)
    return {
        "n_events": n,
        "mean_bp": mean,
        "mean_usd_3k": mean * 1000.0 * SIZE_K,
        "sd_bp": sd,
        "t_stat": t_stat,
        "p_one_sided": p1,
        "p_two_sided": p2,
        "hit_rate": float((arr > 0.0).mean()),
        "median_bp": float(np.median(arr)),
        "winsorised_5pct_mean_bp": float(w.mean()),
        "largest_abs_event_date": str(top_idx),
        "largest_abs_event_bp": float(v.loc[top_idx]),
        "mean_without_largest_bp": mean_wo,
        "t_without_largest": t_wo,
        "loo_t_min": min(loo_ts) if loo_ts else math.nan,
        "loo_t_max": max(loo_ts) if loo_ts else math.nan,
        "sharpe_per_trade": sr_trade,
        "events_per_year": events_per_year,
        "sharpe_annual": sr_annual,
        "bootstrap_95ci": boot,
    }


def welch_contrast(a: pd.Series, b: pd.Series, *, seed: int = BOOTSTRAP_SEED) -> dict[str, Any]:
    """Two-sided Welch contrast ``a - b`` with deterministic bootstrap 95% CI."""
    va = a.dropna().to_numpy(dtype=float)
    vb = b.dropna().to_numpy(dtype=float)
    if len(va) < 2 or len(vb) < 2:
        return {"n_a": len(va), "n_b": len(vb), "diff_bp": math.nan, "welch_t": math.nan}
    res = stats.ttest_ind(va, vb, equal_var=False)
    rng = np.random.default_rng(seed)
    ia = rng.integers(0, len(va), size=(BOOTSTRAP_DRAWS, len(va)))
    ib = rng.integers(0, len(vb), size=(BOOTSTRAP_DRAWS, len(vb)))
    diffs = va[ia].mean(axis=1) - vb[ib].mean(axis=1)
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {
        "n_a": len(va),
        "mean_a_bp": float(va.mean()),
        "n_b": len(vb),
        "mean_b_bp": float(vb.mean()),
        "diff_bp": float(va.mean() - vb.mean()),
        "welch_t": float(res.statistic),
        "p_two_sided": float(res.pvalue),
        "bootstrap_diff_ci95_bp": [float(lo), float(hi)],
    }


def build_event_calendar(
    reg_days: list[dt.date],
    eom3_real: set[dt.date],
    rank_from_end: dict[dt.date, int],
    eom3_causal: set[dt.date],
    ref_chg: dict[tuple[int, int], float],
) -> pd.DataFrame:
    """Build the 50-event TRA calendar (34 development, 16 validation) with causal tags."""
    tra = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_refunding.csv")
    tra["ed"] = pd.to_datetime(tra["estimates_date"]).dt.date
    tra = tra[
        (tra["ed"] >= WINDOWS["development"][0]) & (tra["ed"] <= WINDOWS["validation"][1])
    ].copy()

    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc["d"] = pd.to_datetime(fomc["date"]).dt.date
    fomc_sched = sorted(fomc.loc[fomc["scheduled"] == 1, "d"])

    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls["d"] = pd.to_datetime(bls["date"]).dt.date
    nfp_days = set(bls.loc[bls["event"] == "empsit", "d"])
    cpi_days = set(bls.loc[bls["event"] == "cpi", "d"])

    rows: list[dict[str, Any]] = []
    for _, r in tra.iterrows():
        ed = r["ed"]
        w = window_of(ed)
        if w is None:
            continue
        i = bisect.bisect_left(reg_days, ed) - 1
        d = reg_days[i]
        dm1 = reg_days[i - 1]
        pos_f = bisect.bisect_left(fomc_sched, ed)
        i_ed = bisect.bisect_left(reg_days, ed)
        f_prev = fomc_sched[pos_f - 1] if pos_f > 0 else None
        f_next = fomc_sched[pos_f] if pos_f < len(fomc_sched) else None
        bd_prev = (i_ed - bisect.bisect_left(reg_days, f_prev)) if f_prev is not None else 999
        bd_next = (bisect.bisect_left(reg_days, f_next) - i_ed) if f_next is not None else 999
        fomc_cat = "earlier" if bd_prev <= 5 else ("later" if bd_next <= 5 else "far")
        pq = prev_quarter(int(r["year"]), int(r["quarter"]))
        p_chg = ref_chg.get(pq, 0.0)
        rows.append(
            {
                "year": int(r["year"]),
                "quarter": int(r["quarter"]),
                "tra_date": ed,
                "d": d,
                "dm1": dm1,
                "window": w,
                "eom3": d in eom3_real,
                "eom3_causal": d in eom3_causal,
                "rank_from_eom": rank_from_end[d],
                "is_first_day_of_month": d.month in (2, 5, 8, 11) and d.day <= 3,
                "fomc_cat": fomc_cat,
                "fomc_earlier5": bd_prev <= 5,
                "fomc_prev_lt_dm1": f_prev is None or f_prev < dm1,
                "prev_ref_chg_bn": p_chg,
                "prev_ref_not_cut": p_chg >= 0.0,
                "nfp_on_d": d in nfp_days,
                "cpi_on_d": d in cpi_days,
            }
        )
    return pd.DataFrame(rows).sort_values("tra_date").reset_index(drop=True)


def run_causality_selfchecks(
    roots: dict[str, RootData],
    events: pd.DataFrame,
    reg_days: list[dt.date],
) -> dict[str, Any]:
    """Prove causality by bar corruption (ts >= entry), truncation, and calendar timing."""
    zb = roots["ZB"]
    zn = roots["ZN"]
    dev_ev = events[events["window"] == "development"]

    rng = np.random.default_rng(12345)
    h1_entry_ok = True
    ny_entry_ok = True
    for _, ev in dev_ev.iterrows():
        dm1, d, ed = ev["dm1"], ev["d"], ev["tra_date"]
        iid_zb, _, _ = select_contract(zb.rolls, "ZB", dm1, ed)
        assert iid_zb is not None
        p_orig, _ = price_at(zb.groups, dm1, iid_zb, "15:00")
        g = zb.groups[(dm1, iid_zb)]
        cut = clock_ns(dm1, "15:00")
        mask = g.ns >= cut
        corrupted = BarGroup(
            ns=g.ns.copy(),
            open=np.where(mask, g.open * 1.37 + rng.normal(0, 1, len(g.open)), g.open),
            close=np.where(mask, g.close * 1.37 + rng.normal(0, 1, len(g.close)), g.close),
        )
        p_corr, _ = price_at({(dm1, iid_zb): corrupted}, dm1, iid_zb, "15:00")
        h1_entry_ok &= math.isclose(p_orig, p_corr, rel_tol=0.0, abs_tol=1e-12)

        iid_zn, _, _ = select_contract(zn.rolls, "ZN", d, d)
        assert iid_zn is not None
        p2_orig, _ = price_at(zn.groups, d, iid_zn, "08:20")
        g2 = zn.groups[(d, iid_zn)]
        cut2 = clock_ns(d, "08:20")
        mask2 = g2.ns >= cut2
        corrupted2 = BarGroup(
            ns=g2.ns.copy(),
            open=np.where(mask2, g2.open * 1.37 + rng.normal(0, 1, len(g2.open)), g2.open),
            close=np.where(mask2, g2.close * 1.37 + rng.normal(0, 1, len(g2.close)), g2.close),
        )
        p2_corr, _ = price_at({(d, iid_zn): corrupted2}, d, iid_zn, "08:20")
        ny_entry_ok &= math.isclose(p2_orig, p2_corr, rel_tol=0.0, abs_tol=1e-12)

    v20_trunc, med_trunc = compute_daily_vol_series(
        zn.groups, zn.rolls, "ZN", reg_days, cutoff=WINDOWS["development"][1]
    )
    trunc_ok = True
    for _, ev in dev_ev.iterrows():
        dm1 = ev["dm1"]
        if dm1 in zn.v20.index:
            trunc_ok &= math.isclose(
                float(zn.v20.loc[dm1]), float(v20_trunc.loc[dm1]), rel_tol=0.0, abs_tol=1e-12
            )
            trunc_ok &= math.isclose(
                float(zn.v20_med.loc[dm1]), float(med_trunc.loc[dm1]), rel_tol=0.0, abs_tol=1e-12
            )

    fomc_prior_ok = bool(events["fomc_prev_lt_dm1"].all())
    all_ok = bool(h1_entry_ok and ny_entry_ok and trunc_ok and fomc_prior_ok)
    if not all_ok:
        msg = (
            f"causality self-check failed: h1={h1_entry_ok}, ny={ny_entry_ok}, "
            f"trunc={trunc_ok}, fomc={fomc_prior_ok}"
        )
        raise RuntimeError(msg)
    return {
        "h1_entry_bar_corruption_unchanged": bool(h1_entry_ok),
        "ny_0820_entry_bar_corruption_unchanged": bool(ny_entry_ok),
        "dev_vol_truncation_isolation_unchanged": bool(trunc_ok),
        "fomc_earlier_strictly_before_dm1": fomc_prior_ok,
        "passed": all_ok,
    }


def compute_h1(
    zb: RootData,
    events: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Compute pre-registered H1, year/conditioner splits, and month-end splits."""
    h1_rows: list[dict[str, Any]] = []
    h1_open_rows: list[dict[str, Any]] = []
    for _, ev in events.iterrows():
        tr = price_trade(zb, ev["dm1"], "15:00", ev["d"], "15:00")
        assert tr is not None
        h1_rows.append(
            {
                "year": int(ev["year"]),
                "quarter": int(ev["quarter"]),
                "tra_date": ev["tra_date"],
                "d": ev["d"],
                "dm1": ev["dm1"],
                "window": ev["window"],
                "eom3": bool(ev["eom3"]),
                "eom3_causal": bool(ev["eom3_causal"]),
                "rank_from_eom": int(ev["rank_from_eom"]),
                "is_first_day_of_month": bool(ev["is_first_day_of_month"]),
                "fomc_cat": str(ev["fomc_cat"]),
                "prev_ref_chg_bn": float(ev["prev_ref_chg_bn"]),
                "mdp_era": "MDP2" if ev["tra_date"] <= dt.date(2015, 11, 19) else "MDP3",
                "contract": tr["contract"],
                "gap_in_min": tr["gap_in_min"],
                "gap_out_min": tr["gap_out_min"],
                "gross_pbps": tr["gross_pbps"],
                "gross_bp": tr["gross_bp"],
                "net_desk_bp": tr["net_desk_bp"],
                "net_desk_usd": tr["net_desk_usd"],
                "net_stress_bp": tr["net_stress_bp"],
                "net_stress_usd": tr["net_stress_usd"],
            }
        )
        tr_o = price_trade(zb, ev["dm1"], "15:00", ev["d"], "15:00", mode="open_ge")
        assert tr_o is not None
        h1_open_rows.append(
            {
                "tra_date": ev["tra_date"],
                "window": ev["window"],
                "net_desk_bp": tr_o["net_desk_bp"],
            }
        )
    h1_df = pd.DataFrame(h1_rows).set_index("tra_date")
    h1_open_df = pd.DataFrame(h1_open_rows).set_index("tra_date")

    h1_out: dict[str, Any] = {}
    me_split_out: dict[str, Any] = {}
    cond_out: dict[str, Any] = {}
    for wname in ("development", "validation"):
        sub = h1_df[h1_df["window"] == wname]
        sub_o = h1_open_df[h1_open_df["window"] == wname]
        yr_map = {
            str(y): {
                "n_events": len(g),
                "mean_net_desk_bp": float(g["net_desk_bp"].mean()),
                "mean_net_desk_usd_3k": float(g["net_desk_usd"].mean()),
                "mean_net_stress_bp": float(g["net_stress_bp"].mean()),
                "hit_rate": float((g["net_desk_bp"] > 0).mean()),
            }
            for y, g in sub.groupby("year")
        }
        h1_out[wname] = {
            "desk": summarize_events(sub["net_desk_bp"], WINDOW_YEARS[wname]),
            "stress": summarize_events(sub["net_stress_bp"], WINDOW_YEARS[wname]),
            "gross_pbps": {
                "mean_pbps": round(float(sub["gross_pbps"].mean()), 1),
                "sd_pbps": round(float(sub["gross_pbps"].std(ddof=1)), 1),
                "median_pbps": round(float(sub["gross_pbps"].median()), 1),
            },
            "gross_bp_rounded": {
                "mean_bp": round(float(sub["gross_bp"].mean()), 2),
                "t_stat": round(
                    float(
                        sub["gross_bp"].mean() / (sub["gross_bp"].std(ddof=1) / math.sqrt(len(sub)))
                    ),
                    2,
                ),
            },
            "open_at_clock_sensitivity_desk": summarize_events(
                sub_o["net_desk_bp"], WINDOW_YEARS[wname]
            ),
            "by_year": yr_map,
            "events": [
                {
                    "tra_date": str(idx),
                    "d": str(row["d"]),
                    "dm1": str(row["dm1"]),
                    "contract": row["contract"],
                    "eom3": bool(row["eom3"]),
                    "eom3_causal": bool(row["eom3_causal"]),
                    "rank_from_eom": int(row["rank_from_eom"]),
                    "fomc_cat": row["fomc_cat"],
                    "prev_ref_chg_bn": round(float(row["prev_ref_chg_bn"]), 1),
                    "net_desk_bp": round(float(row["net_desk_bp"]), 4),
                    "net_desk_usd": round(float(row["net_desk_usd"]), 2),
                    "net_stress_bp": round(float(row["net_stress_bp"]), 4),
                }
                for idx, row in sub.iterrows()
            ],
        }
        eom_t = sub.loc[sub["eom3"], "net_desk_bp"]
        eom_f = sub.loc[~sub["eom3"], "net_desk_bp"]
        eom_ct = sub.loc[sub["eom3_causal"], "net_desk_bp"]
        eom_cf = sub.loc[~sub["eom3_causal"], "net_desk_bp"]
        me_split_out[wname] = {
            "eom3_desk": summarize_events(eom_t, WINDOW_YEARS[wname]),
            "non_eom3_desk": summarize_events(eom_f, WINDOW_YEARS[wname]),
            "eom3_stress": summarize_events(
                sub.loc[sub["eom3"], "net_stress_bp"], WINDOW_YEARS[wname]
            ),
            "non_eom3_stress": summarize_events(
                sub.loc[~sub["eom3"], "net_stress_bp"], WINDOW_YEARS[wname]
            ),
            "eom3_gross_pbps_mean": round(float(sub.loc[sub["eom3"], "gross_pbps"].mean()), 1),
            "non_eom3_gross_pbps_mean": round(float(sub.loc[~sub["eom3"], "gross_pbps"].mean()), 1),
            "contrast_eom3_minus_non_eom3": welch_contrast(eom_t, eom_f),
            "causal_eom3_sensitivity": {
                "eom3_causal_desk": summarize_events(eom_ct, WINDOW_YEARS[wname]),
                "non_eom3_causal_desk": summarize_events(eom_cf, WINDOW_YEARS[wname]),
            },
        }
        chg_cat = sub["prev_ref_chg_bn"].map(
            lambda x: "cut" if x < 0 else ("hike" if x > 0 else "unchanged")
        )
        cond_out[wname] = {
            "mdp_era": {
                str(k): summarize_events(g["net_desk_bp"], WINDOW_YEARS[wname])
                for k, g in sub.groupby("mdp_era")
            },
            "fomc_cat": {
                str(k): summarize_events(g["net_desk_bp"], WINDOW_YEARS[wname])
                for k, g in sub.groupby("fomc_cat")
            },
            "prev_ref_chg": {
                str(k): summarize_events(g["net_desk_bp"], WINDOW_YEARS[wname])
                for k, g in sub.groupby(chg_cat)
            },
            "by_quarter": {
                f"Q{int(k)}": summarize_events(g["net_desk_bp"], WINDOW_YEARS[wname])
                for k, g in sub.groupby("quarter")
            },
        }
    return h1_df, h1_out, me_split_out, cond_out


def compute_placebo(
    zb: RootData,
    events: pd.DataFrame,
    reg_days: list[dt.date],
    eom3_real: set[dt.date],
    *,
    only_regular_mondays: bool,
) -> dict[str, Any]:
    """Same H1 trade on the trading day before every other Monday of the TRA year-months."""
    reg_set = set(reg_days)
    tra_set = set(events["tra_date"])
    out: dict[str, Any] = {}
    for wname in ("development", "validation"):
        sub = events[events["window"] == wname]
        yms = sorted({(d.year, d.month) for d in sub["tra_date"]})
        recs: list[dict[str, Any]] = []
        for y, m in yms:
            for day in range(1, calendar.monthrange(y, m)[1] + 1):
                mon = dt.date(y, m, day)
                if mon.weekday() != 0 or mon in tra_set or mon < dt.date(2010, 6, 14):
                    continue
                if only_regular_mondays and mon not in reg_set:
                    continue
                i = bisect.bisect_left(reg_days, mon) - 1
                if i < 1:
                    continue
                d, dm1 = reg_days[i], reg_days[i - 1]
                tr = price_trade(zb, dm1, "15:00", d, "15:00")
                if tr is not None:
                    recs.append({"monday": mon, "d": d, "eom3": d in eom3_real, **tr})
        df = pd.DataFrame(recs).set_index("monday")
        out[wname] = {
            "desk": summarize_events(df["net_desk_bp"], WINDOW_YEARS[wname]),
            "stress": summarize_events(df["net_stress_bp"], WINDOW_YEARS[wname]),
            "gross_mean_bp_rounded": round(float(df["gross_bp"].mean()), 2),
            "eom3_desk": summarize_events(df.loc[df["eom3"], "net_desk_bp"], WINDOW_YEARS[wname]),
            "non_eom3_desk": summarize_events(
                df.loc[~df["eom3"], "net_desk_bp"], WINDOW_YEARS[wname]
            ),
            "_series_desk": df["net_desk_bp"],
        }
    return out


def compute_eom_interaction(
    roots: dict[str, RootData],
    events: pd.DataFrame,
    reg_days: list[dt.date],
    eom3_real: set[dt.date],
) -> dict[str, Any]:
    """2x2 decomposition of all trading days: Pre-TRA vs non-TRA x EOM3 vs non-EOM3."""
    out: dict[str, Any] = {}
    for wname, (w_lo, w_hi) in WINDOWS.items():
        pre_days = set(events.loc[events["window"] == wname, "d"])
        w_out: dict[str, Any] = {}
        for rname in ("ZT", "ZF", "ZN", "ZB", "UB"):
            rd = roots[rname]
            recs: list[dict[str, Any]] = []
            for i in range(1, len(reg_days)):
                d, dm1 = reg_days[i], reg_days[i - 1]
                if not (w_lo <= d <= w_hi):
                    continue
                tr = price_trade(rd, dm1, "15:00", d, "15:00")
                if tr is None:
                    continue
                recs.append(
                    {
                        "d": d,
                        "dow": d.weekday(),
                        "month": d.month,
                        "pre_tra": d in pre_days,
                        "eom3": d in eom3_real,
                        "net_desk_bp": tr["net_desk_bp"],
                        "gross_bp": tr["gross_bp"],
                    }
                )
            df = pd.DataFrame(recs).set_index("d")
            pt_eom = df.loc[df["pre_tra"] & df["eom3"], "net_desk_bp"]
            nt_eom = df.loc[(~df["pre_tra"]) & df["eom3"], "net_desk_bp"]
            nt_eom_fri = df.loc[(~df["pre_tra"]) & df["eom3"] & (df["dow"] == 4), "net_desk_bp"]
            nt_eom_jajo = df.loc[
                (~df["pre_tra"]) & df["eom3"] & df["month"].isin([1, 4, 7, 10]), "net_desk_bp"
            ]
            nt_eom_other8 = df.loc[
                (~df["pre_tra"]) & df["eom3"] & (~df["month"].isin([1, 4, 7, 10])),
                "net_desk_bp",
            ]
            pt_non = df.loc[df["pre_tra"] & (~df["eom3"]), "net_desk_bp"]
            nt_non = df.loc[(~df["pre_tra"]) & (~df["eom3"]), "net_desk_bp"]
            w_out[rname] = {
                "pre_tra_eom3": summarize_events(pt_eom, WINDOW_YEARS[wname]),
                "non_tra_eom3": summarize_events(nt_eom, WINDOW_YEARS[wname]),
                "non_tra_eom3_fridays": summarize_events(nt_eom_fri, WINDOW_YEARS[wname]),
                "non_tra_eom3_jan_apr_jul_oct": summarize_events(nt_eom_jajo, WINDOW_YEARS[wname]),
                "non_tra_eom3_other_8m": summarize_events(nt_eom_other8, WINDOW_YEARS[wname]),
                "pre_tra_non_eom3": summarize_events(pt_non, WINDOW_YEARS[wname]),
                "non_tra_non_eom3": summarize_events(nt_non, WINDOW_YEARS[wname]),
                "contrast_pre_tra_eom3_vs_non_tra_eom3": welch_contrast(pt_eom, nt_eom),
                "contrast_pre_tra_eom3_vs_non_tra_eom3_fridays": welch_contrast(pt_eom, nt_eom_fri),
                "contrast_pre_tra_eom3_vs_jajo_non_tra_eom3": welch_contrast(pt_eom, nt_eom_jajo),
            }
        out[wname] = w_out
    return out


def compute_intraday_eom_interaction(
    zn: RootData,
    events: pd.DataFrame,
    reg_days: list[dt.date],
    eom3_causal: set[dt.date],
) -> dict[str, Any]:
    """2x2 EOM3_causal x Pre-TRA check for ZN 08:20->16:00 (exploratory best clock)."""
    out: dict[str, Any] = {}
    for wname, (w_lo, w_hi) in WINDOWS.items():
        pre_days = set(events.loc[events["window"] == wname, "d"])
        recs: list[dict[str, Any]] = []
        for d in reg_days:
            if not (w_lo <= d <= w_hi):
                continue
            tr = price_trade(zn, d, "08:20", d, "16:00")
            if tr is None:
                continue
            recs.append(
                {
                    "d": d,
                    "pre_tra": d in pre_days,
                    "eom3_causal": d in eom3_causal,
                    "net_desk_bp": tr["net_desk_bp"],
                }
            )
        df = pd.DataFrame(recs).set_index("d")
        pt_e = df.loc[df["pre_tra"] & df["eom3_causal"], "net_desk_bp"]
        nt_e = df.loc[(~df["pre_tra"]) & df["eom3_causal"], "net_desk_bp"]
        pt_n = df.loc[df["pre_tra"] & (~df["eom3_causal"]), "net_desk_bp"]
        nt_n = df.loc[(~df["pre_tra"]) & (~df["eom3_causal"]), "net_desk_bp"]
        out[wname] = {
            "pre_tra_eom3_causal": summarize_events(pt_e, WINDOW_YEARS[wname]),
            "non_tra_eom3_causal": summarize_events(nt_e, WINDOW_YEARS[wname]),
            "pre_tra_non_eom3_causal": summarize_events(pt_n, WINDOW_YEARS[wname]),
            "non_tra_non_eom3_causal": summarize_events(nt_n, WINDOW_YEARS[wname]),
            "contrast_pre_tra_eom3_vs_non_tra_eom3": welch_contrast(pt_e, nt_e),
        }
    return out


def compute_family_30(
    roots: dict[str, RootData],
    events: pd.DataFrame,
) -> tuple[list[dict[str, Any]], dict[str, Any], np.ndarray]:
    """Compute the pre-registered 30-cell secondary family with Holm and DSR."""
    clock_specs = {
        "settle_settle": ("dm1", "15:00", "d", "15:00"),
        "ny_0730_1500": ("d", "07:30", "d", "15:00"),
        "to_tra_1500": ("dm1", "15:00", "tra_date", "15:00"),
    }
    root_tbl: dict[str, dict[str, pd.DataFrame]] = {r: {} for r in FAMILY_BASKET}
    for rname in FAMILY_BASKET:
        rd = roots[rname]
        for cname, (k0, h0, k1, h1) in clock_specs.items():
            recs: list[dict[str, Any]] = []
            for _, ev in events.iterrows():
                if rname == "TN" and ev["tra_date"] < TN_FROM:
                    continue
                tr = price_trade(rd, ev[k0], h0, ev[k1], h1)
                if tr is not None:
                    recs.append(
                        {
                            "tra_date": ev["tra_date"],
                            "window": ev["window"],
                            "eom3": ev["eom3"],
                            "net_desk_bp": tr["net_desk_bp"],
                            "net_stress_bp": tr["net_stress_bp"],
                            "gross_bp": tr["gross_bp"],
                        }
                    )
            root_tbl[rname][cname] = pd.DataFrame(recs).set_index("tra_date")

    cells: list[dict[str, Any]] = []
    dev_series_map: dict[str, pd.Series] = {}
    for target in (*FAMILY_BASKET, "basket4_avail"):
        for cname in ("settle_settle", "ny_0730_1500", "to_tra_1500"):
            if target == "basket4_avail":
                df_desk = pd.concat(
                    [root_tbl[r][cname]["net_desk_bp"].rename(r) for r in FAMILY_BASKET], axis=1
                ).mean(axis=1, skipna=True)
                df_stress = pd.concat(
                    [root_tbl[r][cname]["net_stress_bp"].rename(r) for r in FAMILY_BASKET], axis=1
                ).mean(axis=1, skipna=True)
                meta = events.set_index("tra_date")[["window", "eom3"]].reindex(df_desk.index)
                frame = pd.DataFrame(
                    {
                        "window": meta["window"],
                        "eom3": meta["eom3"],
                        "net_desk_bp": df_desk,
                        "net_stress_bp": df_stress,
                    }
                )
            else:
                frame = root_tbl[target][cname]
            for efilter in ("all", "ex_eom3"):
                sub = frame if efilter == "all" else frame[~frame["eom3"]]
                dev_s = sub.loc[sub["window"] == "development", "net_desk_bp"]
                val_s = sub.loc[sub["window"] == "validation", "net_desk_bp"]
                dev_st = sub.loc[sub["window"] == "development", "net_stress_bp"]
                val_st = sub.loc[sub["window"] == "validation", "net_stress_bp"]
                key = f"{target}|{cname}|{efilter}"
                dev_series_map[key] = dev_s
                dev_yr = WINDOW_YEARS["development"] if target != "TN" else 3.0
                cells.append(
                    {
                        "cell": key,
                        "contract": target,
                        "window_clock": cname,
                        "eom_filter": efilter,
                        "development": summarize_events(dev_s, dev_yr),
                        "validation": summarize_events(val_s, WINDOW_YEARS["validation"]),
                        "development_stress": summarize_events(dev_st, dev_yr),
                        "validation_stress": summarize_events(val_st, WINDOW_YEARS["validation"]),
                    }
                )

    p_one = [
        c["development"]["p_one_sided"]
        if math.isfinite(c["development"].get("p_one_sided", math.nan))
        else 1.0
        for c in cells
    ]
    for c, hp in zip(cells, holm(p_one), strict=True):
        c["holm_p_one_sided_dev"] = hp

    dev_srs = np.array(
        [c["development"].get("sharpe_per_trade", math.nan) for c in cells], dtype=float
    )
    best_by_t = max(
        cells,
        key=lambda c: (
            c["development"].get("t_stat", -1e9)
            if math.isfinite(c["development"].get("t_stat", math.nan))
            else -1e9
        ),
    )
    b_arr = dev_series_map[best_by_t["cell"]].dropna().to_numpy(dtype=float)
    b_sr = float(b_arr.mean() / b_arr.std(ddof=1))
    dsr_30 = deflated_sharpe(
        b_sr,
        len(b_arr),
        len(cells),
        skew=float(stats.skew(b_arr)),
        kurt=float(stats.kurtosis(b_arr, fisher=False)),
        var_trials=float(np.nanvar(dev_srs, ddof=1)),
    )
    best_summary = {
        "cell": best_by_t["cell"],
        "selection_metric": "development t_stat",
        "development": best_by_t["development"],
        "validation": best_by_t["validation"],
        "development_stress": best_by_t["development_stress"],
        "validation_stress": best_by_t["validation_stress"],
        "holm_p_one_sided_dev": best_by_t["holm_p_one_sided_dev"],
        "deflated_sharpe_n30": dsr_30,
        "n_cells_holm_lt_0_05": sum(c["holm_p_one_sided_dev"] < 0.05 for c in cells),
    }
    return cells, best_summary, dev_srs


def compute_sandy_and_intraday(
    roots: dict[str, RootData],
    events: pd.DataFrame,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute Hurricane Sandy to_tra_1500 sensitivity and ZN/ZB intraday gross paths."""
    sandy_sens: dict[str, Any] = {}
    dev_ev = events[events["window"] == "development"]
    for rname in ("ZN", "ZB", "UB"):
        rd = roots[rname]
        all_vals: list[float] = []
        all_dates: list[dt.date] = []
        ex_vals: list[float] = []
        ex_dates: list[dt.date] = []
        for _, ev in dev_ev.iterrows():
            tr = price_trade(rd, ev["dm1"], "15:00", ev["tra_date"], "15:00")
            if tr is not None:
                all_vals.append(tr["net_desk_bp"])
                all_dates.append(ev["tra_date"])
                if ev["tra_date"] != dt.date(2012, 10, 29):
                    ex_vals.append(tr["net_desk_bp"])
                    ex_dates.append(ev["tra_date"])
        sandy_sens[rname] = {
            "to_tra_1500_all_dev": summarize_events(
                pd.Series(all_vals, index=all_dates), WINDOW_YEARS["development"]
            ),
            "to_tra_1500_ex_2012_10_29_dev": summarize_events(
                pd.Series(ex_vals, index=ex_dates), WINDOW_YEARS["development"]
            ),
        }

    path_clocks = [
        ("d", "00:00"),
        ("d", "02:00"),
        ("d", "07:30"),
        ("d", "08:20"),
        ("d", "08:30"),
        ("d", "09:00"),
        ("d", "10:00"),
        ("d", "12:00"),
        ("d", "15:00"),
        ("d", "16:00"),
        ("d", "16:59"),
        ("tra_date", "07:30"),
        ("tra_date", "15:00"),
    ]
    intraday_path: dict[str, Any] = {}
    for rname in ("ZN", "ZB"):
        rd = roots[rname]
        r_path: dict[str, Any] = {}
        for wname in ("development", "validation"):
            sub_ev = events[events["window"] == wname]
            step_stats: dict[str, Any] = {}
            for tag_k, hm in path_clocks:
                vals: list[float] = []
                for _, ev in sub_ev.iterrows():
                    tr = price_trade(rd, ev["dm1"], "15:00", ev[tag_k], hm)
                    if tr is not None:
                        vals.append(tr["gross_bp"])
                s_vals = pd.Series(vals)
                sd = float(s_vals.std(ddof=1))
                step_stats[f"{tag_k}_{hm}"] = {
                    "n": len(s_vals),
                    "mean_gross_bp": round(float(s_vals.mean()), 2),
                    "sd_bp": round(sd, 2),
                    "t_stat": round(float(s_vals.mean() / (sd / math.sqrt(len(s_vals)))), 2),
                    "hit_rate": round(float((s_vals > 0).mean()), 3),
                }
            r_path[wname] = step_stats
        intraday_path[rname] = r_path
    return sandy_sens, intraday_path


def _build_exploratory_root_series(
    roots: dict[str, RootData],
    events: pd.DataFrame,
    *,
    inv_vol: bool,
) -> dict[tuple[str, str], pd.DataFrame]:
    """Precompute per-root, per-clock event tables at USD 3k DV01 (or private inv-vol)."""
    out: dict[tuple[str, str], pd.DataFrame] = {}
    for rname in ("ZT", "ZF", "ZN", "ZB", "UB"):
        rd = roots[rname]
        for clk_name, (k0, h0, k1, h1) in EXPLORATORY_CLOCKS.items():
            recs: list[dict[str, Any]] = []
            for _, ev in events.iterrows():
                if not inv_vol:
                    k_ord = SIZE_K
                else:
                    dm1 = ev["dm1"]
                    v_now = float(rd.v20.loc[dm1]) if dm1 in rd.v20.index else math.nan
                    v_med = float(rd.v20_med.loc[dm1]) if dm1 in rd.v20_med.index else math.nan
                    w = (
                        min(max(v_med / v_now, 0.5), 2.0)
                        if (math.isfinite(v_now) and v_now > 0 and math.isfinite(v_med))
                        else 1.0
                    )
                    k_ord = SIZE_K * w
                tr = price_trade(rd, ev[COL_MAP[k0]], h0, ev[COL_MAP[k1]], h1, dv01_k=k_ord)
                if tr is not None:
                    recs.append(
                        {
                            "tra_date": ev["tra_date"],
                            "d": ev["d"],
                            "window": ev["window"],
                            "eom3": ev["eom3"],
                            "eom3_causal": ev["eom3_causal"],
                            "dv01_k": tr["dv01_k"],
                            "gross_pbps": tr["gross_pbps"],
                            "gross_bp": tr["gross_bp"],
                            "net_desk_bp": tr["net_desk_bp"],
                            "net_desk_usd": tr["net_desk_usd"],
                            "net_stress_bp": tr["net_stress_bp"],
                        }
                    )
            out[(rname, clk_name)] = pd.DataFrame(recs).set_index("tra_date")
    return out


def _pack_exploratory_pick(
    v_rec: dict[str, Any],
    df: pd.DataFrame,
    ev_idx: pd.DataFrame,
    roots: dict[str, RootData],
    *,
    n_grid_trials: int,
    n_all_trials: int,
    var_3k_srs: float,
) -> dict[str, Any]:
    """Package development, validation, open-at-clock, DSR, and event list for one pick."""
    dev_df = df[df["window"] == "development"]
    val_df = df[df["window"] == "validation"]
    arr_dev = dev_df["net_desk_bp"].dropna().to_numpy(dtype=float)
    sr_dev = float(arr_dev.mean() / arr_dev.std(ddof=1))
    sk = float(stats.skew(arr_dev))
    ku = float(stats.kurtosis(arr_dev, fisher=False))
    dsr_grid = deflated_sharpe(
        sr_dev, len(arr_dev), n_grid_trials, skew=sk, kurt=ku, var_trials=var_3k_srs
    )
    dsr_all = deflated_sharpe(
        sr_dev, len(arr_dev), n_all_trials, skew=sk, kurt=ku, var_trials=var_3k_srs
    )
    clk = EXPLORATORY_CLOCKS[v_rec["clock"]]
    open_sens: dict[str, Any] = {}
    for wname in ("development", "validation"):
        wsub = df[df["window"] == wname]
        vals: list[float] = []
        val_dates: list[Any] = []
        for tra_d, _ in wsub.iterrows():
            ev = ev_idx.loc[tra_d]
            leg_vals = []
            for rname in v_rec["legs"]:
                tr_o = price_trade(
                    roots[rname],
                    ev[COL_MAP[clk[0]]],
                    clk[1],
                    ev[COL_MAP[clk[2]]],
                    clk[3],
                    dv01_k=SIZE_K,
                    mode="open_ge",
                )
                if tr_o is not None:
                    leg_vals.append(tr_o["net_desk_bp"])
            if len(leg_vals) == len(v_rec["legs"]):
                vals.append(float(np.mean(leg_vals)))
                val_dates.append(tra_d)
        open_sens[wname] = summarize_events(pd.Series(vals, index=val_dates), WINDOW_YEARS[wname])
    ev_rows: dict[str, list[dict[str, Any]]] = {}
    for wname, sub_df in (("development", dev_df), ("validation", val_df)):
        ev_rows[wname] = [
            {
                "tra_date": str(idx),
                "d": str(row["d"]),
                "eom3_causal": bool(row["eom3_causal"]),
                "net_desk_bp": round(float(row["net_desk_bp"]), 4),
                "net_desk_usd": round(float(row["net_desk_usd"]), 2),
                "net_stress_bp": round(float(row["net_stress_bp"]), 4),
            }
            for idx, row in sub_df.iterrows()
        ]
    return {
        "variant": v_rec["variant"],
        "specification": {
            "book": v_rec["book"],
            "legs": v_rec["legs"],
            "clock": v_rec["clock"],
            "clock_detail": list(clk),
            "filter": v_rec["filter"],
            "order_size_dv01_k": SIZE_K,
            "selection_rule": "max development t_stat among fixed-3k variants with dev_n >= 20",
        },
        "deflated_sharpe_3k_grid_n270": dsr_grid,
        "deflated_sharpe_all_trials": dsr_all,
        "development": {
            "desk": summarize_events(dev_df["net_desk_bp"], WINDOW_YEARS["development"]),
            "stress": summarize_events(dev_df["net_stress_bp"], WINDOW_YEARS["development"]),
            "open_at_clock_desk": open_sens["development"],
        },
        "validation": {
            "desk": summarize_events(val_df["net_desk_bp"], WINDOW_YEARS["validation"]),
            "stress": summarize_events(val_df["net_stress_bp"], WINDOW_YEARS["validation"]),
            "open_at_clock_desk": open_sens["validation"],
        },
        "events": ev_rows,
    }


def compute_exploratory(
    roots: dict[str, RootData],
    events: pd.DataFrame,
    family_dev_srs: np.ndarray,
) -> dict[str, Any]:
    """Run the 240-cell EXPLORATORY grid strictly at USD 3k DV01 per order; dev selection only."""
    ev_idx = events.set_index("tra_date")
    root_series = _build_exploratory_root_series(roots, events, inv_vol=False)
    filter_masks: dict[str, pd.Series] = {
        "all": pd.Series(True, index=ev_idx.index),
        "eom3_causal": ev_idx["eom3_causal"].astype(bool),
        "ex_first_day": (~ev_idx["is_first_day_of_month"]).astype(bool),
        "fomc_earlier5": ev_idx["fomc_earlier5"].astype(bool),
        "prev_ref_not_cut": ev_idx["prev_ref_not_cut"].astype(bool),
    }

    variants: list[dict[str, Any]] = []
    series_store: dict[str, pd.DataFrame] = {}
    for bname, legs in EXPLORATORY_BOOKS.items():
        for clk_name in EXPLORATORY_CLOCKS:
            base_df = pd.DataFrame(
                {
                    "d": ev_idx["d"],
                    "window": ev_idx["window"],
                    "eom3": ev_idx["eom3"],
                    "eom3_causal": ev_idx["eom3_causal"],
                    "gross_bp": pd.concat(
                        [root_series[(r, clk_name)]["gross_bp"] for r in legs], axis=1
                    ).mean(axis=1),
                    "net_desk_bp": pd.concat(
                        [root_series[(r, clk_name)]["net_desk_bp"] for r in legs], axis=1
                    ).mean(axis=1),
                    "net_desk_usd": pd.concat(
                        [root_series[(r, clk_name)]["net_desk_usd"] for r in legs], axis=1
                    ).mean(axis=1),
                    "net_stress_bp": pd.concat(
                        [root_series[(r, clk_name)]["net_stress_bp"] for r in legs], axis=1
                    ).mean(axis=1),
                }
            )
            for fname in EXPLORATORY_FILTERS:
                sub = base_df.loc[filter_masks[fname]].copy()
                vname = f"{bname}|{clk_name}|{fname}|fixed_3k"
                series_store[vname] = sub
                dev_sum = summarize_events(
                    sub.loc[sub["window"] == "development", "net_desk_bp"],
                    WINDOW_YEARS["development"],
                )
                val_sum = summarize_events(
                    sub.loc[sub["window"] == "validation", "net_desk_bp"],
                    WINDOW_YEARS["validation"],
                )
                dev_st = summarize_events(
                    sub.loc[sub["window"] == "development", "net_stress_bp"],
                    WINDOW_YEARS["development"],
                )
                val_st = summarize_events(
                    sub.loc[sub["window"] == "validation", "net_stress_bp"],
                    WINDOW_YEARS["validation"],
                )
                variants.append(
                    {
                        "variant": vname,
                        "book": bname,
                        "legs": list(legs),
                        "clock": clk_name,
                        "filter": fname,
                        "order_size_dv01_k": SIZE_K,
                        "dev_n": dev_sum["n_events"],
                        "dev_mean_bp": dev_sum.get("mean_bp", math.nan),
                        "dev_t": dev_sum.get("t_stat", math.nan),
                        "dev_sharpe_trade": dev_sum.get("sharpe_per_trade", math.nan),
                        "dev_sharpe_annual": dev_sum.get("sharpe_annual", math.nan),
                        "dev_hit_rate": dev_sum.get("hit_rate", math.nan),
                        "dev_stress_mean_bp": dev_st.get("mean_bp", math.nan),
                        "val_n": val_sum["n_events"],
                        "val_mean_bp": val_sum.get("mean_bp", math.nan),
                        "val_t": val_sum.get("t_stat", math.nan),
                        "val_sharpe_annual": val_sum.get("sharpe_annual", math.nan),
                        "val_hit_rate": val_sum.get("hit_rate", math.nan),
                        "val_stress_mean_bp": val_st.get("mean_bp", math.nan),
                    }
                )

    eligible = [v for v in variants if v["dev_n"] >= 20 and math.isfinite(v["dev_t"])]
    best_overall = max(eligible, key=lambda v: v["dev_t"])
    best_unfiltered = max([v for v in eligible if v["filter"] == "all"], key=lambda v: v["dev_t"])
    best_non_eom_filter = max(
        [v for v in eligible if v["filter"] not in ("eom3_causal", "all")],
        key=lambda v: v["dev_t"],
    )

    srs_3k = np.concatenate(
        [family_dev_srs, np.array([v["dev_sharpe_trade"] for v in variants], dtype=float)]
    )
    var_3k_srs = float(np.nanvar(srs_3k, ddof=1))
    n_grid_3k = len(variants) + len(family_dev_srs)
    n_all_trials = n_grid_3k + PRIOR_PRIVATE_SIZING_VARIANTS + EXTRA_DEV_PROBES

    return {
        "n_grid_variants_3k": len(variants),
        "n_prior_private_sizing_variants": PRIOR_PRIVATE_SIZING_VARIANTS,
        "n_extra_dev_probes": EXTRA_DEV_PROBES,
        "n_total_variants_for_dsr": n_all_trials,
        "cross_sectional_sharpe_var_dev_3k": var_3k_srs,
        "best_overall": _pack_exploratory_pick(
            best_overall,
            series_store[best_overall["variant"]],
            ev_idx,
            roots,
            n_grid_trials=n_grid_3k,
            n_all_trials=n_all_trials,
            var_3k_srs=var_3k_srs,
        ),
        "best_unfiltered_all_events": _pack_exploratory_pick(
            best_unfiltered,
            series_store[best_unfiltered["variant"]],
            ev_idx,
            roots,
            n_grid_trials=n_grid_3k,
            n_all_trials=n_all_trials,
            var_3k_srs=var_3k_srs,
        ),
        "best_other_causal_filter": _pack_exploratory_pick(
            best_non_eom_filter,
            series_store[best_non_eom_filter["variant"]],
            ev_idx,
            roots,
            n_grid_trials=n_grid_3k,
            n_all_trials=n_all_trials,
            var_3k_srs=var_3k_srs,
        ),
        "top_15_by_dev_t": sorted(eligible, key=lambda v: -v["dev_t"])[:15],
    }


def write_desk_view_private(
    roots: dict[str, RootData],
    events: pd.DataFrame,
    h1_df: pd.DataFrame,
) -> None:
    """Write sizing explorations exclusively to ``desk_view_private.json`` (no cost params)."""
    ev_idx = events.set_index("tra_date")
    inv_series = _build_exploratory_root_series(roots, events, inv_vol=True)
    zn_eom = inv_series[("ZN", "d_0820__d_1600")].loc[ev_idx["eom3_causal"].astype(bool)]
    inv_summary: dict[str, Any] = {}
    for wname in ("development", "validation"):
        sub = zn_eom[zn_eom["window"] == wname]
        s_usd = sub["net_desk_usd"]
        sd_u = float(s_usd.std(ddof=1))
        inv_summary[wname] = {
            "n_events": len(sub),
            "mean_usd_per_event": float(s_usd.mean()),
            "t_usd": float(s_usd.mean() / (sd_u / math.sqrt(len(sub)))) if sd_u > 0 else math.nan,
            "mean_dv01_k": float(sub["dv01_k"].mean()),
        }

    # Max-PnL order size check on H1 (ZB) and ZN 08:20-16:00 eom3_causal inside fitted range
    size_sweep: dict[str, Any] = {}
    for label, rname, dev_gross_bp, val_gross_bp in [
        (
            "H1_ZB_settle_settle",
            "ZB",
            float(h1_df.loc[h1_df["window"] == "development", "gross_bp"].mean()),
            float(h1_df.loc[h1_df["window"] == "validation", "gross_bp"].mean()),
        ),
        (
            "Exploratory_ZN_0820_1600_eom3_causal",
            "ZN",
            float(
                inv_series[("ZN", "d_0820__d_1600")]
                .loc[ev_idx["eom3_causal"].astype(bool) & (ev_idx["window"] == "development")]
                .assign(g=lambda x: x["gross_bp"] * (SIZE_K / x["dv01_k"]))["g"]
                .mean()
            ),
            float(
                inv_series[("ZN", "d_0820__d_1600")]
                .loc[ev_idx["eom3_causal"].astype(bool) & (ev_idx["window"] == "validation")]
                .assign(g=lambda x: x["gross_bp"] * (SIZE_K / x["dv01_k"]))["g"]
                .mean()
            ),
        ),
    ]:
        dc = roots[rname].desk
        k_star_dev, pnl_star_dev = dc.max_pnl_size(dev_gross_bp)
        k_star_val, pnl_star_val = dc.max_pnl_size(val_gross_bp)
        size_sweep[label] = {
            "dev_max_pnl_dv01_k": round(k_star_dev, 2),
            "dev_max_pnl_usd_per_event": round(pnl_star_dev, 2),
            "val_max_pnl_dv01_k": round(k_star_val, 2),
            "val_max_pnl_usd_per_event": round(pnl_star_val, 2),
        }

    payload = {
        "note": (
            "Private sizing diagnostics only (binding decision-size rule: results.json and "
            "REPORT.md report exclusively USD 3k DV01 per order). No desk cost parameters."
        ),
        "inv_vol_zn_0820_1600_eom3_causal": inv_summary,
        "max_pnl_size_inside_fitted_range": size_sweep,
    }
    (HERE / "desk_view_private.json").write_text(json.dumps(payload, indent=1) + "\n")


def evaluate_kills(h1_out: dict[str, Any], me_split_out: dict[str, Any]) -> dict[str, Any]:
    """Evaluate README section 6 kill criteria at the desk cost (USD 3k DV01 per order)."""
    h1_dev = h1_out["development"]["desk"]
    h1_val = h1_out["validation"]["desk"]
    kill_1_fires = bool(h1_dev["mean_bp"] <= 0.0 or h1_dev["t_stat"] < 1.5)
    kill_2_fires = bool(h1_val["mean_bp"] <= 0.0)
    non_eom_dev = me_split_out["development"]["non_eom3_desk"]
    non_eom_val = me_split_out["validation"]["non_eom3_desk"]
    whole_effect_in_eom = bool(non_eom_dev["mean_bp"] <= 0.0 and non_eom_val["mean_bp"] <= 0.0)
    if kill_1_fires or kill_2_fires:
        verdict = "reject"
    elif whole_effect_in_eom:
        verdict = "passes_kills_1_2_but_attribute_to_eom1"
    else:
        verdict = "passes_kills_1_2_eligible_for_holdout"
    return {
        "1_development_mean_gt_0_and_t_ge_1_5": {
            "fires": kill_1_fires,
            "evidence": (
                f"mean {h1_dev['mean_bp']:+.4f} bp "
                f"({h1_dev['mean_usd_3k']:+.0f} USD), t {h1_dev['t_stat']:+.3f}"
            ),
        },
        "2_validation_mean_gt_0": {
            "fires": kill_2_fires,
            "evidence": (
                f"mean {h1_val['mean_bp']:+.4f} bp "
                f"({h1_val['mean_usd_3k']:+.0f} USD), t {h1_val['t_stat']:+.3f}"
            ),
        },
        "month_end_attribution_note": {
            "dev_non_eom3_mean_bp": non_eom_dev["mean_bp"],
            "val_non_eom3_mean_bp": non_eom_val["mean_bp"],
            "whole_effect_sits_in_eom3": whole_effect_in_eom,
        },
        "verdict": verdict,
    }


def main() -> int:
    """Run the full REF-1 study and write ``results.json`` and ``desk_view_private.json``."""
    ddir = ref1.study_dir()
    reg_days, reg_1300, sess_audit = regular_trading_days()
    eom3_real, rank_from_end, eom3_causal = month_end_sets(reg_days)
    ref_chg = load_refunding_size_changes()
    events = build_event_calendar(reg_days, eom3_real, rank_from_end, eom3_causal, ref_chg)

    diffs_1300 = sum(
        reg_1300[bisect.bisect_left(reg_1300, ev["tra_date"]) - 1] != ev["d"]
        or reg_1300[bisect.bisect_left(reg_1300, ev["tra_date"]) - 2] != ev["dm1"]
        for _, ev in events.iterrows()
    )

    costs = desk_cost.load(ddir / "desk_cost.toml")
    rolls_all = pd.read_parquet(ddir / "rolls.parquet")
    rolls_all["sd"] = pd.to_datetime(rolls_all["session_date"]).dt.date
    inst_all = pd.read_parquet(ddir / "instruments.parquet")
    inst_all["first_seen"] = pd.to_datetime(inst_all["first_seen"]).dt.date
    inst_all["last_seen"] = pd.to_datetime(inst_all["last_seen"]).dt.date
    dc = pd.read_parquet(ddir / "dataset_condition.parquet")
    deg_dates = set(pd.to_datetime(dc.loc[dc["condition"] != "available", "date"]).dt.date)
    deg_tra_overlap = [
        str(ev["tra_date"])
        for _, ev in events.iterrows()
        if ev["dm1"] in deg_dates or ev["d"] in deg_dates or ev["tra_date"] in deg_dates
    ]

    roots = {r: load_root(r, rolls_all, inst_all, costs, reg_days) for r in ROOTS}
    causal_checks = run_causality_selfchecks(roots, events, reg_days)

    h1_df, h1_out, me_split_out, cond_out = compute_h1(roots["ZB"], events)
    placebo_reg = compute_placebo(
        roots["ZB"], events, reg_days, eom3_real, only_regular_mondays=True
    )
    placebo_cal = compute_placebo(
        roots["ZB"], events, reg_days, eom3_real, only_regular_mondays=False
    )
    placebo_out: dict[str, Any] = {}
    for wname in ("development", "validation"):
        sub = h1_df[h1_df["window"] == wname]
        placebo_out[wname] = {
            "regular_mondays_same_tra_months": {
                k: v for k, v in placebo_reg[wname].items() if not k.startswith("_")
            },
            "contrast_h1_minus_placebo_desk": welch_contrast(
                sub["net_desk_bp"], placebo_reg[wname]["_series_desk"]
            ),
            "calendar_mondays_sensitivity": {
                k: v for k, v in placebo_cal[wname].items() if not k.startswith("_")
            },
            "contrast_h1_minus_cal_placebo_desk": welch_contrast(
                sub["net_desk_bp"], placebo_cal[wname]["_series_desk"]
            ),
        }

    eom_interaction = compute_eom_interaction(roots, events, reg_days, eom3_real)
    intraday_eom_zn = compute_intraday_eom_interaction(roots["ZN"], events, reg_days, eom3_causal)
    fam_cells, fam_best, fam_dev_srs = compute_family_30(roots, events)
    sandy_sens, intraday_path = compute_sandy_and_intraday(roots, events)
    exploratory = compute_exploratory(roots, events, fam_dev_srs)
    kills = evaluate_kills(h1_out, me_split_out)
    write_desk_view_private(roots, events, h1_df)

    results: dict[str, Any] = {
        "study": "REF-1",
        "researcher": "gemini",
        "size_k_dv01": SIZE_K,
        "windows": {k: [str(a), str(b)] for k, (a, b) in WINDOWS.items()},
        "data_audit": {
            "sessions": sess_audit,
            "roots": {r: roots[r].audit for r in ROOTS},
            "tra_event_trading_day_diffs_1459_vs_1300": diffs_1300,
            "degraded_dates_overlapping_tra_windows": deg_tra_overlap,
            "sandy_2012_10_26_causal_eom3_diff": True,
            "nov_2019_3y_reopening_of_10y_handled": True,
            "debt_ceiling_calendar_in_repo": False,
            "debt_limit_tagged_events_in_tra_csv": ["2011-08-01"],
            "sandy_to_tra_1500_sensitivity_dev": sandy_sens,
        },
        "causal_selfchecks": causal_checks,
        "h1": h1_out,
        "h1_conditioner_diagnostics": cond_out,
        "kill_criteria": kills,
        "placebo": placebo_out,
        "month_end_split": me_split_out,
        "eom_interaction_2x2": eom_interaction,
        "eom_interaction_intraday_zn_0820_1600": intraday_eom_zn,
        "family_30": {
            "n_cells": len(fam_cells),
            "best_cell": fam_best,
            "cells": fam_cells,
        },
        "intraday_path_gross_bp": intraday_path,
        "exploratory": exploratory,
        "n_variants_evaluated": exploratory["n_total_variants_for_dsr"],
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")

    best_exp = exploratory["best_overall"]
    compact = {
        "causal_selfchecks": causal_checks,
        "h1_dev_desk": {
            k: h1_out["development"]["desk"][k]
            for k in ("n_events", "mean_bp", "mean_usd_3k", "t_stat", "hit_rate", "median_bp")
        },
        "h1_val_desk": {
            k: h1_out["validation"]["desk"][k]
            for k in ("n_events", "mean_bp", "mean_usd_3k", "t_stat", "hit_rate", "median_bp")
        },
        "kill_criteria": kills,
        "family_best": {
            "cell": fam_best["cell"],
            "dev_mean_bp": round(fam_best["development"]["mean_bp"], 4),
            "dev_t": round(fam_best["development"]["t_stat"], 3),
            "holm_p": round(fam_best["holm_p_one_sided_dev"], 4),
            "dsr_30": round(fam_best["deflated_sharpe_n30"], 4),
            "val_mean_bp": round(fam_best["validation"]["mean_bp"], 4),
            "val_t": round(fam_best["validation"]["t_stat"], 3),
        },
        "exploratory_best_3k": {
            "variant": best_exp["variant"],
            "dev_mean_bp": round(best_exp["development"]["desk"]["mean_bp"], 4),
            "dev_t": round(best_exp["development"]["desk"]["t_stat"], 3),
            "dev_sr_ann": round(best_exp["development"]["desk"]["sharpe_annual"], 3),
            "dsr_n270": round(best_exp["deflated_sharpe_3k_grid_n270"], 4),
            "dsr_all": round(best_exp["deflated_sharpe_all_trials"], 4),
            "val_mean_bp": round(best_exp["validation"]["desk"]["mean_bp"], 4),
            "val_t": round(best_exp["validation"]["desk"]["t_stat"], 3),
            "val_sr_ann": round(best_exp["validation"]["desk"]["sharpe_annual"], 3),
        },
        "n_variants_evaluated": results["n_variants_evaluated"],
    }
    print(json.dumps(compact, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
