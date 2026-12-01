#!/usr/bin/env python3
"""FOMC-1 study (Claude): Treasury futures returns around FOMC meetings, per the pre-registration.

Usage: uv run --locked python research/signals/FOMC-1/claude/study.py

Reads only the study extract (``ustalpha.studies.fomc1``; nothing from 2023-01-01 on exists there)
and the public calendars in ``configs/``. Steps:
1. Trading calendar (regular CME sessions to at least 13:00 New York) and scheduled meetings T.
2. H1: long from 15:00 on T-2 to 15:00 on T+1 (contract chosen at entry), costs, statistics;
   placebo, decomposition, month-end overlap, secondary family, conditioners, robustness.
3. H2: at the press-conference start P, follow or fade the statement move (S-10 to P) by the sign
   of the trailing correlation over the previous 8 press conferences; exit at P+60.
4. Kill criteria. Writes results.json, events_h1.csv and events_h2.csv (derived columns only).
Round 2 (``../review_r1.md``): conventions C1-C6 and a refinement search over 12 declared variants.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.studies import fomc1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET = ("ZF", "ZN", "ZB", "UB")
H2_ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
TICK_FALLBACK = {
    "ZT": 1 / 128,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
FEES_USD = 2.50
TN_FROM = dt.date(2016, 1, 12)
CLOCK = "15:00"
# H1 windows as (entry offset, exit offset) in trading days from T; returns earned on (in, out]
H1_WINDOWS = {"T": (-1, 0), "T-1..T": (-2, 0), "T..T+1": (-1, 1), "T-1..T+1": (-2, 1),
              "T-2..T+2": (-3, 2)}  # fmt: skip
PRIMARY_WINDOW = "T-1..T+1"
H2_EXITS = (30, 60, 90)
H2_LOOKBACK, H2_MIN_HISTORY = 8, 6
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
MONTH_CODE = {"F": 1, "G": 2, "H": 3, "J": 4, "K": 5, "M": 6, "N": 7, "Q": 8, "U": 9, "V": 10,
              "X": 11, "Z": 12}  # fmt: skip


def nw_t(x: np.ndarray | pd.Series | list[float]) -> float:
    """Newey-West t of the mean, Bartlett weights, lag floor(4 (T/100)^(2/9)); NaN under 10 obs."""
    v = np.asarray(x, float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    e = v - v.mean()
    s = e @ e / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def p_two_sided(t: float) -> float:
    """Normal two-sided p-value of a t statistic (NaN -> 1)."""
    return float(2 * stats.norm.sf(abs(t))) if math.isfinite(t) else 1.0


def p_one_sided(t: float) -> float:
    """Normal one-sided p-value for a positive mean (strategy cells, C4); NaN -> 1."""
    return float(stats.norm.sf(t)) if math.isfinite(t) else 1.0


def concentration(x: pd.Series) -> dict[str, object]:
    """C5 concentration lines of a per-event net series.

    Median, 5% winsorised mean (cut points from this sample), the largest event and the mean
    without it, and the leave-one-out range of the NW t.
    """
    v = x.dropna()
    if len(v) < 3:
        return {}
    lo, hi = v.quantile(0.05), v.quantile(0.95)
    w = v.clip(lo, hi)
    top = v.idxmax()
    rest = v.drop(top)
    loo = [t for t in (nw_t(v.drop(k)) for k in v.index) if math.isfinite(t)] or [math.nan]
    return {
        "median_net_pbps": float(v.median()),
        "winsorised_5pct_mean_net_pbps": float(w.mean()),
        "winsorised_5pct_nw_t": nw_t(w),
        "largest_event_net_pbps": float(v.max()),
        "largest_event_key": str(top),
        "mean_without_largest_net_pbps": float(rest.mean()),
        "nw_t_without_largest": nw_t(rest),
        "leave_one_out_nw_t_min": min(loo),
        "leave_one_out_nw_t_max": max(loo),
    }


def window_of(d: dt.date) -> str | None:
    """Development or validation by the event date, else None."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


# ---------------------------------------------------------------- calendar and prices


def trading_days() -> list[dt.date]:
    """Regular CME sessions that trade to at least 13:00 New York on their own date, sorted."""
    s = fomc1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "13:00")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def fomc_events() -> pd.DataFrame:
    """Every FOMC statement in the extract span with times (scheduled or not)."""
    e = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv", dtype=str)
    e["date"] = pd.to_datetime(e["date"]).dt.date
    e["scheduled"] = e["scheduled"] == "1"
    e["sep"] = e["sep"] == "1"
    e["press_conference_et"] = e["press_conference_et"].fillna("")
    lo, hi = WINDOWS["development"][0], WINDOWS["validation"][1]
    return e[(e["date"] >= lo) & (e["date"] <= hi)].reset_index(drop=True)


def clock_utc(d: dt.date, hm: str) -> pd.Timestamp:
    """``hm`` New York on ``d`` in UTC."""
    h, m = (int(x) for x in hm.split(":"))
    return pd.Timestamp(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY)).tz_convert("UTC")


def shift_hm(hm: str, minutes: int) -> str:
    """``hm`` plus ``minutes`` (same day)."""
    h, m = (int(x) for x in hm.split(":"))
    t = h * 60 + m + minutes
    return f"{t // 60:02d}:{t % 60:02d}"


class Prices:
    """Price at a clock for (session, contract) from one root's 1-minute bars."""

    def __init__(self, root: str) -> None:
        b = fomc1.bars_1m(root).sort_values("ts")
        b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
        self.root = root
        self.groups = {
            (k[0], int(k[1])): g
            for k, g in b.groupby(["session_date", "instrument_id"], sort=False)
        }
        r = pd.read_parquet(fomc1.study_dir() / "rolls.parquet")
        r = r[r["root"] == root].copy()
        r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
        self.front = dict(zip(r["session_date"], r["front_id"], strict=True))
        self.front_sym = dict(zip(r["session_date"], r["front_symbol"], strict=True))
        self.second = dict(zip(r["session_date"], r["second_id"], strict=True))

    def at(self, d: dt.date, iid: int, hm: str) -> tuple[float, str | None]:
        """Close of the last bar starting before the clock (the day's last trade if earlier)."""
        g = self.groups.get((d, iid))
        if g is None or g.empty:
            return math.nan, None
        w = g[g["ts"] < clock_utc(d, hm)]
        if w.empty:
            return math.nan, None
        return float(w["close"].iloc[-1]), str(w["symbol"].iloc[-1])


def tick_table() -> pd.DataFrame:
    """Tick by (instrument_id, raw_symbol) with validity dates (CME reuses ids)."""
    i = pd.read_parquet(fomc1.study_dir() / "instruments.parquet")
    i = i[i["root"].isin(ROOTS)][
        ["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"]
    ].copy()
    i["first_seen"] = pd.to_datetime(i["first_seen"]).dt.date
    i["last_seen"] = pd.to_datetime(i["last_seen"]).dt.date
    return i


def tick_on(ticks: pd.DataFrame, iid: int, sym: str, day: dt.date, root: str) -> float:
    """The contract's tick on ``day``."""
    m = ticks[(ticks["instrument_id"] == iid) & (ticks["raw_symbol"] == sym)]
    m = m[(m["first_seen"] <= day) & (m["last_seen"] >= day)]
    if len(m) and float(m["min_price_increment"].iloc[0]) > 0:
        return float(m["min_price_increment"].iloc[0])
    return TICK_FALLBACK[root]


def first_notice_day(sym: str, root: str, ref: dt.date, days: list[dt.date]) -> dt.date | None:
    """Last business day of the month before the contract's expiry month.

    Uses the trading calendar when it covers that month, else the last weekday.
    """
    code = sym[len(root) : len(root) + 1]
    digit = sym[len(root) + 1 :]
    if code not in MONTH_CODE or not digit.isdigit():
        return None
    year = ref.year + ((int(digit[-1]) - ref.year % 10) % 10)
    month = MONTH_CODE[code] - 1
    if month == 0:
        year, month = year - 1, 12
    in_month = [d for d in days if d.year == year and d.month == month]
    if in_month:
        return in_month[-1]
    end = pd.Timestamp(year, month, 1) + pd.offsets.BMonthEnd(0)
    return end.date()


def contract_for(px: Prices, d_in: dt.date, d_out: dt.date, days: list[dt.date]) -> int | None:
    """Front of the entry session, or its second if the front's first notice day is <= exit."""
    iid = px.front.get(d_in)
    if iid is None or (isinstance(iid, float) and math.isnan(iid)):
        return None
    fnd = first_notice_day(str(px.front_sym.get(d_in, "")), px.root, d_in, days)
    if fnd is not None and fnd <= d_out:
        nxt = px.second.get(d_in)
        if nxt is None or (isinstance(nxt, float) and math.isnan(nxt)):
            return None
        return int(nxt)
    return int(iid)


def cost_pbps(  # noqa: PLR0917  (a cost reads best positionally)
    px: Prices, ticks: pd.DataFrame, iid: int, sym: str, day: dt.date, p0: float,
              n_ticks: float = 1.0) -> float:  # fmt: skip
    """One round trip: n_ticks ticks + USD 2.50, in price bps of the entry price."""
    tick = tick_on(ticks, iid, sym, day, px.root)
    return 1e4 * n_ticks * tick / p0 + 1e4 * FEES_USD / (p0 / 100 * FACE[px.root])


def hold(  # noqa: PLR0917  (a trade reads best positionally)
    px: Prices, ticks: pd.DataFrame, days: list[dt.date], d_in: dt.date, d_out: dt.date,
    hm_in: str = CLOCK, hm_out: str = CLOCK, n_ticks: float = 1.0,
) -> dict[str, object] | None:  # fmt: skip
    """Long from (d_in, hm_in) to (d_out, hm_out) in the contract chosen at entry."""
    iid = contract_for(px, d_in, d_out, days)
    if iid is None:
        return None
    p0, sym = px.at(d_in, iid, hm_in)
    p1, _ = px.at(d_out, iid, hm_out)
    if not (p0 > 0 and p1 > 0) or sym is None:
        return None
    c = cost_pbps(px, ticks, iid, sym, d_in, p0, n_ticks)
    r = 1e4 * (p1 - p0) / p0
    return {"gross_pbps": r, "cost_pbps": c, "net_pbps": r - c, "contract": sym}


# ---------------------------------------------------------------- statistics


def summary(x: pd.DataFrame, root: str | None = None) -> dict[str, float]:
    """Headline statistics of a per-event frame with gross_pbps, cost_pbps, net_pbps."""
    x = x.dropna(subset=["net_pbps"])
    n = len(x)
    if n == 0:
        return {"n_events": 0}
    d = DURATION.get(root or "", 1.0)
    net_bp = x["net_bp"] if "net_bp" in x else x["net_pbps"] / d
    sd = x["net_pbps"].std(ddof=1) if n > 1 else math.nan
    return {
        "n_events": n,
        "mean_net_pbps": float(x["net_pbps"].mean()),
        "mean_net_bp": float(net_bp.mean()),
        "median_net_bp": float(net_bp.median()),
        "nw_t": nw_t(x["net_pbps"]),
        "hit_rate": float((x["net_pbps"] > 0).mean()),
        "sharpe_event": float(x["net_pbps"].mean() / sd) if sd and sd > 0 else math.nan,
        "sd_net_pbps": float(sd),
        "mean_gross_pbps": float(x["gross_pbps"].mean()),
        "gross_nw_t": nw_t(x["gross_pbps"]),
        "mean_cost_pbps": float(x["cost_pbps"].mean()),
    }


def holm(p: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def deflated_sharpe(
    sr: float, n: int, n_trials: int, skew: float, kurt: float, *, var_trials: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe ratio (per-observation Sharpe)."""
    emc = 0.5772156649
    z1 = stats.norm.ppf(1 - 1 / n_trials)
    z2 = stats.norm.ppf(1 - 1 / (n_trials * math.e))
    sr0 = math.sqrt(var_trials) * ((1 - emc) * z1 + emc * z2)
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


def split(x: pd.DataFrame, mask: pd.Series, col: str = "net_pbps") -> dict[str, float]:
    """Means for mask True/False and the Welch t of the difference."""
    a, b = x.loc[mask, col].dropna(), x.loc[~mask, col].dropna()
    t = stats.ttest_ind(a, b, equal_var=False).statistic if len(a) > 2 and len(b) > 2 else math.nan
    return {"n_true": len(a), "mean_true": float(a.mean()), "t_true": nw_t(a),
            "n_false": len(b), "mean_false": float(b.mean()), "t_false": nw_t(b),
            "diff_welch_t": float(t)}  # fmt: skip


# ---------------------------------------------------------------- H1


def scheduled_index(ev: pd.DataFrame, idx: dict[dt.date, int]) -> pd.DataFrame:
    """Scheduled meetings with the trading-day index of T (missing T listed by the caller)."""
    s = ev[ev["scheduled"]].copy()
    s["i"] = s["date"].map(idx)
    s["window"] = s["date"].map(window_of)
    return s


def month_end_days(days: list[dt.date]) -> set[int]:
    """Indices of the trading days earned by the EOM-1 trade (E-2, E-1, E of every month)."""
    per = pd.Series([pd.Period(d, "M") for d in days])
    last = per.groupby(per).apply(lambda s: int(s.index.max()))
    return {int(i) - k for i in last.to_numpy() for k in range(3) if int(i) - k >= 0}


def h1_rows(
    sched: pd.DataFrame, days: list[dt.date], px: Prices, ticks: pd.DataFrame,
    window: tuple[int, int], *, hm: str = CLOCK, n_ticks: float = 1.0,
    me_days: set[int] | None = None,
) -> pd.DataFrame:  # fmt: skip
    """Per scheduled meeting: long over the window (entry offset, exit offset) from T."""
    a, b = window
    rows = []
    for _, e in sched.iterrows():
        if pd.isna(e["i"]) or e["window"] is None:
            continue
        i = int(e["i"])
        if i + a < 0 or i + b >= len(days):
            continue
        d_in, d_out = days[i + a], days[i + b]
        if window_of(d_in) != e["window"] or window_of(d_out) != e["window"]:
            continue  # never cross a window boundary
        h = hold(px, ticks, days, d_in, d_out, hm, hm, n_ticks)
        row: dict[str, object] = {"date": e["date"], "window": e["window"], "sep": e["sep"],
                                  "press_conference": e["press_conference_et"] != "",
                                  "entry_day": d_in, "exit_day": d_out}  # fmt: skip
        if me_days is not None:
            row["month_end_overlap"] = bool(set(range(i + a + 1, i + b + 1)) & me_days)
        rows.append(row | (h or {"gross_pbps": math.nan, "cost_pbps": math.nan,
                                  "net_pbps": math.nan, "contract": None}))  # fmt: skip
    return pd.DataFrame(rows)


def basket(rows: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Equal-DV01 basket of ZF ZN ZB UB: mean of the legs' yield-equivalent gross, cost and net."""
    parts = []
    for r in BASKET:
        x = rows[r].set_index("date")[["gross_pbps", "cost_pbps", "net_pbps"]] / DURATION[r]
        parts.append(x.add_suffix(f"_{r}"))
    j = pd.concat(parts, axis=1).dropna()
    out = rows["ZN"].set_index("date")[["window"]].join(j, how="inner")
    for c in ("gross", "cost", "net"):
        out[f"{c}_pbps"] = out[[f"{c}_pbps_{r}" for r in BASKET]].mean(axis=1)
    out["net_bp"] = out["net_pbps"]  # already yield-equivalent
    return out.reset_index()


def placebo_rows(
    days: list[dt.date], px: Prices, ticks: pd.DataFrame, statement_idx: set[int],
    me_days: set[int], *, hold_days: int = 3,
) -> pd.DataFrame:  # fmt: skip
    """3-day holds (15:00 to 15:00) whose days are all >2 trading days from any statement."""
    rows = []
    for j in range(len(days) - hold_days):
        span = range(j, j + hold_days + 1)
        if any(abs(k - s) <= 2 for k in span for s in statement_idx if abs(k - s) <= 2):
            continue
        w = window_of(days[j + hold_days])
        if w is None or window_of(days[j]) != w:
            continue
        h = hold(px, ticks, days, days[j], days[j + hold_days])
        if h is None:
            continue
        me = bool(set(range(j + 1, j + hold_days + 1)) & me_days)
        rows.append({"window": w, "month_end_overlap": me, "gross_pbps": h["gross_pbps"]})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- H2


def h2_moves(  # noqa: PLR0917
    pcs: pd.DataFrame, days: list[dt.date], px: Prices, ticks: pd.DataFrame, exit_min: int,
    n_ticks: float = 1.0,
) -> pd.DataFrame:  # fmt: skip
    """Per press conference: statement move m_S (S-10 to P) and press-conference return r_P."""
    rows = []
    for _, e in pcs.iterrows():
        d = e["date"]
        s_hm, p_hm = e["statement_et"], e["press_conference_et"]
        iid = contract_for(px, d, d, days)
        base = {"date": d, "window": window_of(d)}
        if iid is None:
            rows.append(base)
            continue
        p_s, _ = px.at(d, iid, shift_hm(s_hm, -10))
        p_p, sym = px.at(d, iid, p_hm)
        p_x, _ = px.at(d, iid, shift_hm(p_hm, exit_min))
        if not (p_s > 0 and p_p > 0 and p_x > 0) or sym is None:
            rows.append(base)
            continue
        rows.append(base | {
            "contract": sym,
            "m_s_pbps": 1e4 * (p_p - p_s) / p_s,
            "r_p_pbps": 1e4 * (p_x - p_p) / p_p,
            "cost_pbps": cost_pbps(px, ticks, iid, sym, d, p_p, n_ticks),
        })  # fmt: skip
    return pd.DataFrame(rows)


def h2_trades(
    mv: pd.DataFrame, rule: str, lookback: int = H2_LOOKBACK, regime_src: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Positions by rule ('regime', 'follow', 'fade'); the regime uses only earlier events.

    ``regime_src`` (C3): the P+60 moves whose trailing correlation sets the regime for every exit.
    """
    mv = mv.sort_values("date").reset_index(drop=True)
    src = (mv if regime_src is None else regime_src).sort_values("date").reset_index(drop=True)
    out = []
    for _, e in mv.iterrows():
        if not math.isfinite(e.get("m_s_pbps", math.nan)):
            continue
        sgn = float(np.sign(e["m_s_pbps"]))
        if rule == "follow":
            pos, regime = sgn, math.nan
        elif rule == "fade":
            pos, regime = -sgn, math.nan
        else:
            hist = src[src["date"] < e["date"]].dropna(subset=["m_s_pbps", "r_p_pbps"])
            hist = hist.tail(lookback)
            if len(hist) < min(H2_MIN_HISTORY, lookback):
                continue
            regime = float(np.corrcoef(hist["m_s_pbps"], hist["r_p_pbps"])[0, 1])
            if not math.isfinite(regime) or regime == 0:
                continue
            pos = sgn * float(np.sign(regime))
        if pos == 0:
            continue
        g = pos * e["r_p_pbps"]
        out.append({"date": e["date"], "window": e["window"], "contract": e["contract"],
                    "position": pos, "regime_corr": regime, "m_s_pbps": e["m_s_pbps"],
                    "gross_pbps": g, "cost_pbps": e["cost_pbps"],
                    "net_pbps": g - e["cost_pbps"]})  # fmt: skip
    return pd.DataFrame(out)


# ---------------------------------------------------------------- round 2


def zt_trend(px_zt: Prices, ticks: pd.DataFrame, days: list[dt.date], i_entry: int) -> float:
    """C2 trend: the sum of the 20 one-day ZT returns ending at the entry clock.

    Each link is 15:00 to 15:00 in that day's contract; NaN unless all 20 links are priced.
    """
    if i_entry < 20:
        return math.nan
    total = 0.0
    for k in range(i_entry - 20, i_entry):
        h = hold(px_zt, ticks, days, days[k], days[k + 1])
        if h is None:
            return math.nan
        total += float(h["gross_pbps"])  # type: ignore[arg-type]
    return total


R2_CONTRACTS = ("ZN", "ZF", "basket")
R2_WINDOWS = ("T-1..T+1", "T-1..T")
R2_FILTERS = ("none", "zt_trend_up")
R2_N = len(R2_CONTRACTS) * len(R2_WINDOWS) * len(R2_FILTERS)
R2_MIN_DEV_EVENTS = 25


def round2(  # noqa: PLR0917
    sched: pd.DataFrame, days: list[dt.date], px: dict[str, Prices], ticks: pd.DataFrame,
    zn: pd.DataFrame, cache: dict[tuple[str, str], pd.DataFrame],
) -> dict[str, object]:  # fmt: skip
    """Part B: 12 variants declared before the run (contract x window x filter).

    The pick is the highest development net NW t among variants with at least 25 development
    meetings.
    """
    del sched, days, px, ticks
    trend = zn.set_index("date")["zt_trend_up"]
    rows: list[dict[str, object]] = []
    frames: dict[str, pd.DataFrame] = {}
    for c in R2_CONTRACTS:
        for w in R2_WINDOWS:
            if c == "basket":
                x = basket({b: cache[(b, w)] for b in BASKET})
            else:
                x = cache[(c, w)].copy()
                x["net_bp"] = x["net_pbps"] / DURATION[c]
            x = x.join(trend, on="date")
            for f in R2_FILTERS:
                y = x if f == "none" else x[x["zt_trend_up"] == True]  # noqa: E712
                name = f"{c} {w} {f}"
                frames[name] = y
                root = None if c == "basket" else c
                dev = summary(y[y["window"] == "development"], root)
                rows.append({"variant": name, "contract": c, "window": w, "filter": f,
                             "unit": "yield bp" if c == "basket" else "price bps",
                             "development": dev})  # fmt: skip
    devs = {str(r["variant"]): dict(r["development"]) for r in rows}  # type: ignore[call-overload]
    ok = [r for r in rows if devs[str(r["variant"])].get("n_events", 0) >= R2_MIN_DEV_EVENTS]
    pick = max(ok, key=lambda r: float(devs[str(r["variant"])].get("nw_t", -math.inf)))
    y = frames[str(pick["variant"])]
    root = None if pick["contract"] == "basket" else str(pick["contract"])
    keys = ("n_events", "mean_net_pbps", "mean_net_bp", "nw_t", "hit_rate", "mean_cost_pbps")
    out = {}
    for w in WINDOWS:
        st = summary(y[y["window"] == w], root)
        out[w] = {k: st.get(k, math.nan) for k in keys}
    return {
        "spec": f"{pick['variant']}: long at 15:00, scheduled meetings; filter zt_trend_up = the "
        "sum of the 20 one-day ZT returns ending at the entry clock is positive (C2)",
        "variants_searched": rows,
        "n_variants_searched": len(rows),
        "selection_rule": "highest development net NW t, at least 25 development meetings",
        "development": out["development"],
        "validation_seen": out["validation"],
        "concentration": {
            w: concentration(y[y["window"] == w].set_index("date")["net_pbps"]) for w in WINDOWS
        },
        "why_a_desk_would_trade_it": (
            "One decision per scheduled meeting, known two days ahead. The equal-DV01 basket "
            "spreads the bet across the curve instead of one point; the filter keeps it to "
            "meetings that "
            "the 2-year market has already been pricing as dovish, which is when the papers' "
            "mechanism (cuts and a lower path) operates. Cost about 0.2 bp of yield."
        ),
    }


# ---------------------------------------------------------------- the study


def causal_selfchecks(
    days: list[dt.date], sched: pd.DataFrame, pcs: pd.DataFrame, px: Prices, ticks: pd.DataFrame
) -> dict[str, bool]:
    """Corrupt every bar from the entry minute on; entry prices and H2 directions must not move."""
    ok_h1 = True
    for _, e in sched.dropna(subset=["i"]).iloc[::7].iterrows():
        i = int(e["i"])
        if i < 2 or i + 1 >= len(days):
            continue
        d_in, d_out = days[i - 2], days[i + 1]
        iid = contract_for(px, d_in, d_out, days)
        if iid is None or (d_in, iid) not in px.groups:
            continue
        p0 = px.at(d_in, iid, CLOCK)[0]
        saved = px.groups[(d_in, iid)]
        g = saved.copy()
        g.loc[g["ts"] >= clock_utc(d_in, CLOCK), ["open", "high", "low", "close"]] *= 1.5
        px.groups[(d_in, iid)] = g
        ok_h1 &= px.at(d_in, iid, CLOCK)[0] == p0
        px.groups[(d_in, iid)] = saved
    mv = h2_moves(pcs, days, px, ticks, 60)
    base = h2_trades(mv, "regime").set_index("date")["position"]
    ok_h2 = True
    for d in list(base.index)[::5]:
        iid = contract_for(px, d, d, days)
        if iid is None:
            continue
        p_hm = pcs.loc[pcs["date"] == d, "press_conference_et"].iloc[0]
        saved = px.groups[(d, iid)]
        g = saved.copy()
        g.loc[g["ts"] >= clock_utc(d, p_hm), ["open", "high", "low", "close"]] *= 1.5
        px.groups[(d, iid)] = g
        # the corrupted event's own move must not change; its direction uses only its m_S and
        # earlier events, so recompute that one event's direction
        mv2 = h2_moves(pcs[pcs["date"] <= d], days, px, ticks, 60)
        pos2 = h2_trades(mv2, "regime").set_index("date")["position"]
        ok_h2 &= bool(pos2.get(d) == base.get(d))
        px.groups[(d, iid)] = saved
    return {"h1_entry_price_unchanged": bool(ok_h1), "h2_direction_unchanged": bool(ok_h2)}


def main() -> int:  # noqa: PLR0912, PLR0915  (one study script; steps follow the docstring)
    """Run the whole study and write the outputs."""
    days = trading_days()
    idx = {d: i for i, d in enumerate(days)}
    ev = fomc_events()
    sched = scheduled_index(ev, idx)
    ticks = tick_table()
    px = {r: Prices(r) for r in ROOTS}
    me_days = month_end_days(days)
    # C1: a statement on a non-trading day is anchored to the next trading day
    statement_idx = {next((i for i, x in enumerate(days) if x >= d), len(days) - 1)
                     for d in ev["date"]}  # fmt: skip
    res: dict[str, object] = {"study": "FOMC-1", "researcher": "claude"}
    excluded: list[dict[str, str]] = []
    for _, e in ev[~ev["scheduled"]].iterrows():
        excluded.append({"date": str(e["date"]), "reason": "unscheduled (not known in advance)"})
    for _, e in sched[sched["i"].isna()].iterrows():
        excluded.append({"date": str(e["date"]), "reason": "T is not a trading day"})

    pcs = sched[(sched["press_conference_et"] != "") & sched["window"].notna()]
    res["causal_selfcheck"] = causal_selfchecks(days, sched, pcs, px["ZN"], ticks)

    # ---------------- H1 primary
    h1: dict[str, object] = {}
    zn = h1_rows(sched, days, px["ZN"], ticks, H1_WINDOWS[PRIMARY_WINDOW], me_days=me_days)
    zn["net_bp"] = zn["net_pbps"] / DURATION["ZN"]
    h1["primary"] = {w: summary(zn[zn["window"] == w], "ZN") for w in WINDOWS}
    h1["concentration"] = {
        w: concentration(zn[zn["window"] == w].set_index("date")["net_pbps"]) for w in WINDOWS
    }
    zn["zt_trend_pbps"] = [
        zt_trend(px["ZT"], ticks, days, idx[d]) if isinstance(d, dt.date) else math.nan
        for d in zn["entry_day"]
    ]
    zn["zt_trend_up"] = zn["zt_trend_pbps"].map(lambda v: v > 0 if math.isfinite(v) else np.nan)
    for _, e in zn[zn["net_pbps"].isna()].iterrows():
        excluded.append({"date": str(e["date"]), "reason": "H1: no entry or exit price"})
    h1["by_year"] = {str(y): summary(x, "ZN")
                     for y, x in zn.groupby(pd.to_datetime(zn["date"]).dt.year)}  # fmt: skip
    h1["month_end_overlap"] = {
        w: {k: summary(zn[(zn["window"] == w) & (zn["month_end_overlap"] == v)], "ZN")
            for k, v in (("overlapping", True), ("non_overlapping", False))}
        for w in WINDOWS
    }  # fmt: skip

    # decomposition: single days T-2..T+2 and the statement-day split (gross)
    dec: dict[str, dict[str, float]] = {}
    for k in range(-2, 3):
        x = h1_rows(sched, days, px["ZN"], ticks, (k - 1, k))
        dec[f"T{k:+d}" if k else "T"] = {
            f"{w}_mean_gross_pbps": float(x.loc[x["window"] == w, "gross_pbps"].mean())
            for w in WINDOWS
        } | {f"{w}_gross_nw_t": nw_t(x.loc[x["window"] == w, "gross_pbps"]) for w in WINDOWS}
    pre, post = [], []
    for _, e in sched.dropna(subset=["i"]).iterrows():
        i, w = int(e["i"]), e["window"]
        if w is None or i < 1:
            continue
        s10 = shift_hm(e["statement_et"], -10)
        a = hold(px["ZN"], ticks, days, days[i - 1], days[i], CLOCK, s10)
        b = hold(px["ZN"], ticks, days, days[i], days[i], s10, CLOCK)
        if a and b:
            pre.append({"window": w, "gross_pbps": a["gross_pbps"]})
            post.append({"window": w, "gross_pbps": b["gross_pbps"]})
    pre_df, post_df = pd.DataFrame(pre), pd.DataFrame(post)
    dec["T_pre_statement"] = {
        f"{w}_mean_gross_pbps": float(pre_df.loc[pre_df["window"] == w, "gross_pbps"].mean())
        for w in WINDOWS
    } | {f"{w}_gross_nw_t": nw_t(pre_df.loc[pre_df["window"] == w, "gross_pbps"]) for w in WINDOWS}
    dec["T_statement_to_close"] = {
        f"{w}_mean_gross_pbps": float(post_df.loc[post_df["window"] == w, "gross_pbps"].mean())
        for w in WINDOWS
    } | {f"{w}_gross_nw_t": nw_t(post_df.loc[post_df["window"] == w, "gross_pbps"])
         for w in WINDOWS}  # fmt: skip
    h1["decomposition"] = dec

    # event-time profile T-5..T+5 (cumulative from 15:00 on T-6), for the figure
    prof = {}
    for k in range(-5, 6):
        x = h1_rows(sched, days, px["ZN"], ticks, (k - 1, k))
        prof[k] = {f"{w}_mean_pbps": float(x.loc[x["window"] == w, "gross_pbps"].mean())
                   for w in WINDOWS} | {f"{w}_nw_t": nw_t(x.loc[x["window"] == w, "gross_pbps"])
                                        for w in WINDOWS}  # fmt: skip
    h1["daily_profile_gross_pbps"] = {str(k): v for k, v in prof.items()}

    # placebo
    plc = placebo_rows(days, px["ZN"], ticks, statement_idx, me_days)
    h1["placebo"] = {
        w: {
            "other_days_3d_n": int((plc["window"] == w).sum()),
            "other_days_3d_mean_gross_pbps": float(
                plc.loc[plc["window"] == w, "gross_pbps"].mean()),
            "other_days_3d_nw_t": nw_t(plc.loc[plc["window"] == w, "gross_pbps"]),
            "other_days_ex_month_end_mean_gross_pbps": float(
                plc.loc[(plc["window"] == w) & ~plc["month_end_overlap"], "gross_pbps"].mean()),
            "other_days_ex_month_end_nw_t": nw_t(
                plc.loc[(plc["window"] == w) & ~plc["month_end_overlap"], "gross_pbps"]),
            "fomc_window_mean_gross_pbps": float(zn.loc[zn["window"] == w, "gross_pbps"].mean()),
        }
        for w in WINDOWS
    }  # fmt: skip

    # secondary family (development): 7 contracts x 5 windows
    cache: dict[tuple[str, str], pd.DataFrame] = {}
    for r in ROOTS:
        for name, win in H1_WINDOWS.items():
            x = h1_rows(sched, days, px[r], ticks, win)
            if r == "TN":
                x = x[pd.to_datetime(x["date"]).dt.date >= TN_FROM]
            cache[(r, name)] = x
    fam: list[dict[str, object]] = []
    for name in H1_WINDOWS:
        for r in (*ROOTS, "basket"):
            if r == "basket":
                x = basket({b: cache[(b, name)] for b in BASKET})
                st = summary(x[x["window"] == "development"])
                st_v = summary(x[x["window"] == "validation"])
            else:
                x = cache[(r, name)]
                st = summary(x[x["window"] == "development"], r)
                st_v = summary(x[x["window"] == "validation"], r)
            fam.append(st | {"contract": r, "window": name,
                             "validation_mean_net_bp": st_v.get("mean_net_bp", math.nan),
                             "validation_nw_t": st_v.get("nw_t", math.nan)})  # fmt: skip

    # conditioners (development, primary)
    dev = zn[zn["window"] == "development"].dropna(subset=["net_pbps"]).copy()
    for _, e in dev[dev["zt_trend_up"].isna()].iterrows():
        excluded.append({"date": str(e["date"]), "reason": "H-F3: fewer than 20 ZT links"})
    pc_era = dev[pd.to_datetime(dev["date"]).dt.year >= 2011]
    cond = {
        "H-F1_sep": split(dev, dev["sep"].astype(bool)),
        "H-F2_press_conference_2011_2018": split(pc_era, pc_era["press_conference"].astype(bool)),
        "H-F3_rates_falling_into_meeting": split(
            dev.dropna(subset=["zt_trend_up"]), dev["zt_trend_up"].dropna().astype(bool)),
        "H-F4_month_end_overlap": split(dev, dev["month_end_overlap"].astype(bool)),
    }  # fmt: skip
    pv = [p_one_sided(float(c["nw_t"])) for c in fam] + [
        p_two_sided(c["diff_welch_t"]) for c in cond.values()
    ]
    adj = holm(pv)
    for c, a in zip(fam, adj[: len(fam)], strict=True):
        c["holm_p"] = a
    for (k, c), a in zip(cond.items(), adj[len(fam) :], strict=True):
        c["holm_p"] = a
        cond[k] = c
    h1["secondary"] = fam
    h1["conditioners"] = cond
    srs = np.array([float(c.get("sharpe_event", math.nan)) for c in fam])
    best = max(fam, key=lambda c: float(c.get("nw_t", -math.inf)) if math.isfinite(
        float(c.get("nw_t", math.nan))) else -math.inf)  # fmt: skip
    if best["contract"] == "basket":
        bx = basket({b: cache[(b, str(best["window"]))] for b in BASKET})
    else:
        bx = cache[(str(best["contract"]), str(best["window"]))]
    bx = bx[bx["window"] == "development"].dropna(subset=["net_pbps"])
    nb = bx["net_pbps"].to_numpy()
    h1["best_cell"] = {"contract": best["contract"], "window": best["window"],
                       "nw_t": best["nw_t"], "mean_net_bp": best["mean_net_bp"]}  # fmt: skip
    h1["deflated_sharpe_best"] = deflated_sharpe(
        float(nb.mean() / nb.std(ddof=1)), len(nb), len(pv), float(stats.skew(nb)),
        float(stats.kurtosis(nb, fisher=False)), var_trials=float(np.nanvar(srs, ddof=1)),
    )  # fmt: skip
    h1["n_tests_holm"] = len(pv)

    # robustness (development and validation)
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv", dtype=str)
    bls = bls[bls["event"].isin(["empsit", "cpi"])]
    bls_idx = {idx[d] for d in pd.to_datetime(bls["date"]).dt.date if d in idx}
    zn["has_nfp_cpi"] = [
        bool(set(range(idx[a] + 1, idx[b] + 1)) & bls_idx) if isinstance(a, dt.date) else False
        for a, b in zip(zn["entry_day"], zn["exit_day"], strict=True)
    ]
    stress = h1_rows(sched, days, px["ZN"], ticks, H1_WINDOWS[PRIMARY_WINDOW], n_ticks=1.5)
    c16 = h1_rows(sched, days, px["ZN"], ticks, H1_WINDOWS[PRIMARY_WINDOW], hm="16:00")
    years = pd.to_datetime(zn["date"]).dt.year
    h1["robustness"] = {
        "cost_1_5_ticks": {w: summary(stress[stress["window"] == w], "ZN") for w in WINDOWS},
        "clock_16_00": {w: summary(c16[c16["window"] == w], "ZN") for w in WINDOWS},
        "drop_nfp_cpi_in_window": {
            w: summary(zn[(zn["window"] == w) & ~zn["has_nfp_cpi"]], "ZN") for w in WINDOWS
        },
        "zlb_2010_2015": summary(zn[years <= 2015], "ZN"),
        "post_zlb_2016_2018": summary(zn[(years >= 2016) & (years <= 2018)], "ZN"),
    }
    pd_ = h1["primary"]
    p_dev, p_val = pd_["development"], pd_["validation"]  # type: ignore[index]
    me_dev = h1["month_end_overlap"]["development"]["non_overlapping"]  # type: ignore[index]
    pl_dev = h1["placebo"]["development"]  # type: ignore[index]
    h1["kill_criteria"] = {
        "1_development": {"fires": bool(p_dev["mean_net_pbps"] <= 0 or not p_dev["nw_t"] >= 1.0),
                          "evidence": f"mean {p_dev['mean_net_pbps']:+.2f}, t {p_dev['nw_t']:.2f}"},
        "2_validation": {"fires": bool(p_val["mean_net_pbps"] <= 0),
                         "evidence": f"mean {p_val['mean_net_pbps']:+.2f}"},
        "3_placebo": {"fires": bool(pl_dev["other_days_3d_mean_gross_pbps"]
                                    >= 0.5 * pl_dev["fomc_window_mean_gross_pbps"]
                                    and pl_dev["other_days_3d_nw_t"] >= 2),
                      "evidence": f"other days {pl_dev['other_days_3d_mean_gross_pbps']:+.2f} "
                                  f"(t {pl_dev['other_days_3d_nw_t']:.2f}) vs FOMC "
                                  f"{pl_dev['fomc_window_mean_gross_pbps']:+.2f}"},
        "4_month_end": {"fires": bool(me_dev["mean_net_pbps"] <= 0),
                        "evidence": f"non-overlapping n {me_dev['n_events']}, mean "
                                    f"{me_dev['mean_net_pbps']:+.2f}"},
    }  # fmt: skip
    kills1 = h1["kill_criteria"]
    h1["eligible_for_holdout"] = not any(k["fires"] for k in kills1.values())  # type: ignore[attr-defined]
    res["h1"] = h1

    # ---------------- H2
    h2: dict[str, object] = {}
    moves = {(r, m): h2_moves(pcs, days, px[r], ticks, m) for r in H2_ROOTS for m in H2_EXITS}
    prim = h2_trades(moves[("ZN", 60)], "regime")
    for _, e in moves[("ZN", 60)].iterrows():
        if not math.isfinite(e.get("m_s_pbps", math.nan)):
            excluded.append({"date": str(e["date"]), "reason": "H2: no price at S-10, P or P+60"})

    def h2_summary(t: pd.DataFrame, w: str) -> dict[str, float]:
        x = t[t["window"] == w]
        s = summary(x, "ZN")
        s["n_events"] = int((pcs["window"] == w).sum())
        s["n_traded"] = len(x)
        s["n_follow"] = int((x["position"] * np.sign(x["m_s_pbps"]) > 0).sum()) if len(x) else 0
        s["n_fade"] = s["n_traded"] - s["n_follow"]
        s["mean_net_pbps_per_eligible_event"] = (
            float(x["net_pbps"].sum() / s["n_events"]) if s["n_events"] else math.nan
        )
        return s

    h2["primary"] = {w: h2_summary(prim, w) for w in WINDOWS}
    mv = moves[("ZN", 60)].dropna(subset=["m_s_pbps"])
    h2["corr_statement_vs_press_conference_by_year"] = {
        str(y): {"n": len(x), "corr": float(np.corrcoef(x["m_s_pbps"], x["r_p_pbps"])[0, 1])}
        for y, x in mv.groupby(pd.to_datetime(mv["date"]).dt.year) if len(x) >= 3
    }  # fmt: skip
    h2["abs_move_pbps"] = {
        w: {"statement_mean_abs": float(mv.loc[mv["window"] == w, "m_s_pbps"].abs().mean()),
            "press_conference_mean_abs": float(mv.loc[mv["window"] == w, "r_p_pbps"].abs().mean())}
        for w in WINDOWS
    }  # fmt: skip
    fam2: list[dict[str, object]] = []
    for r in H2_ROOTS:
        for rule in ("regime", "follow", "fade"):
            for m in H2_EXITS:
                t = h2_trades(moves[(r, m)], rule, regime_src=moves[(r, 60)])
                cell = {"contract": r, "rule": rule, "exit_min": m, "lookback": H2_LOOKBACK}
                fam2.append(summary(t[t["window"] == "development"], r) | cell)
    for lb in (4, 12):
        t = h2_trades(moves[("ZN", 60)], "regime", lookback=lb)
        cell = {"contract": "ZN", "rule": "regime", "exit_min": 60, "lookback": lb}
        fam2.append(summary(t[t["window"] == "development"], "ZN") | cell)
    adj2 = holm([p_one_sided(float(c.get("nw_t", math.nan))) for c in fam2])
    for c, a in zip(fam2, adj2, strict=True):
        c["holm_p"] = a
    h2["secondary"] = fam2
    p2d, p2v = h2["primary"]["development"], h2["primary"]["validation"]  # type: ignore[index]
    h2["kill_criteria"] = {
        "1_development": {"fires": bool(not p2d.get("mean_net_pbps", -1) > 0),
                          "evidence": f"n {p2d['n_traded']}, mean {p2d['mean_net_pbps']:+.2f}"},
        "2_validation": {"fires": bool(not p2v.get("mean_net_pbps", -1) > 0),
                         "evidence": f"n {p2v['n_traded']}, mean {p2v['mean_net_pbps']:+.2f}"},
    }  # fmt: skip
    kills2 = h2["kill_criteria"]
    h2["eligible_for_holdout"] = not any(k["fires"] for k in kills2.values())  # type: ignore[attr-defined]
    res["h2"] = h2
    res["round2_refinement"] = round2(sched, days, px, ticks, zn, cache)
    res["excluded_events"] = excluded
    res["n_variants_evaluated"] = len(pv) + len(fam2) + 1 + R2_N  # +1: round-1 momentum check

    out_h1 = zn.drop(columns=["entry_day", "exit_day"]).assign(date=lambda x: x["date"].astype(str))
    out_h1.to_csv(HERE / "events_h1.csv", index=False, float_format="%.4f")
    prim.assign(date=lambda x: x["date"].astype(str)).to_csv(
        HERE / "events_h2.csv", index=False, float_format="%.4f")  # fmt: skip
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps({"h1_primary": h1["primary"], "h1_kill": h1["kill_criteria"],
                      "concentration": h1["concentration"],
                      "round2": res["round2_refinement"],
                      "h2_primary": h2["primary"], "h2_kill": h2["kill_criteria"],
                      "selfcheck": res["causal_selfcheck"]}, indent=1, default=str))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
