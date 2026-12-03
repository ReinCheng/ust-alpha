"""VOL-1 round 1 (claude-b): option-implied yield skewness and the next month of ZN.

Implements ``research/signals/VOL-1/README.md`` (pre-registration with Amendment 1):

* ISK = -rr25 of the OZN expiry (quarterly or serial) nearest 30 calendar days among 14..60 days;
  a trade date whose selected row has a stale or zero-OI 25-delta wing (or no rr25) is dropped.
* Month-end signal = mean ISK over the last five trade dates whose rows are available
  (``available_at``) by 14:59 New York on the month's last trading day; z = expanding z-score
  against all earlier month-end signals (at least 24, sample SD).
* H1: z >= +0.84 short ZN, z <= -0.84 long ZN, else flat; 15:00 month-end to 15:00 next month-end.
* Costs: desk cost at USD 3k DV01 per order (two orders a trade, two per roll); stress one tick +
  USD 2.50 per contract per round trip.

Run from the worktree root::

    USTALPHA_DATA_DIR=<extract> uv run --locked python research/signals/VOL-1/claude-b/study.py

Writes ``results.json`` and ``trades.csv`` next to this file. Returns are bp of yield
(price bps / duration: ZN 6.3, ZF 4.1). No prices are written.
"""

import itertools
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import vol1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
CLOCK = time(15, 0)  # entry / exit clock, New York
DECISION = time(14, 59)  # option rows must be available by this time on the month-end day
STALE_MIN = 30  # a 15:00 price whose last trade is older than this (minutes) is not used
DURATION = {"ZN": 6.3, "ZF": 4.1}  # project convention (EOM-1, GK-112)
TICK_PTS = {"ZN": 1 / 64, "ZF": 1 / 128}  # checked against instruments.parquet below
FEE_PTS = 2.5 / 1000.0  # USD 2.50 per contract per round trip, USD 1,000 per point
DECISION_K = 3.0  # USD k DV01 per order: the only public desk-cost size
Z_ENTRY = 0.84
MIN_HISTORY = 24
SKEW_DAYS = 5
TTE_RANGE = (14.0, 60.0)
TTE_TARGET = 30.0
RV_DAYS = 21
MONTHS = {"H": 3, "M": 6, "U": 9, "Z": 12}
CODE = {v: k for k, v in MONTHS.items()}
WINDOWS = {
    "development": (pd.Period("2010-07", "M"), pd.Period("2018-12", "M")),
    "validation": (pd.Period("2019-01", "M"), pd.Period("2022-11", "M")),  # Amendment 1
}
SEED = 20261203


# --------------------------------------------------------------------------------------------
# Calendar and prices
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Bond-market days (CME sessions that are not holiday half sessions) and month-ends."""

    days: pd.DatetimeIndex  # naive session dates, sorted
    degraded: frozenset[pd.Timestamp]  # vendor-degraded session dates
    month_end: pd.Series  # Period[M] -> last bond-market day of the month

    def prev(self, d: pd.Timestamp, k: int = 1) -> pd.Timestamp:
        """The k-th bond-market day before ``d``."""
        i = int(self.days.searchsorted(d))
        return self.days[i - k]

    def on_or_after(self, d: pd.Timestamp) -> pd.Timestamp:
        """The first bond-market day on or after ``d`` (``d`` itself beyond the extract)."""
        i = int(self.days.searchsorted(d))
        return self.days[i] if i < len(self.days) else d


def build_calendar(sessions: pd.DataFrame, condition: pd.DataFrame) -> Calendar:
    """Bond-market days: sessions trading past 13:00 NY on their own date, or vendor-degraded.

    Holiday half sessions (Globex halts 12:00 CT, last bar 12:59 NY) and Good Friday sessions are
    not bond-market days (EOM-1 amendment 1). A vendor-degraded day (``dataset_condition``) is kept
    as a day even when its bars stop early: the day traded, the data did not.
    """
    s = sessions.assign(sd=pd.to_datetime(sessions["session_date"]))
    last = s["last_bar_ny"]
    same_day = last.dt.normalize() == s["sd"]
    past_13 = same_day & (last.dt.time >= time(13, 0))
    deg = set(pd.to_datetime(condition.loc[condition["condition"] == "degraded", "date"]))
    keep = past_13 | s["sd"].isin(deg)
    days = pd.DatetimeIndex(sorted(s.loc[keep, "sd"]))
    me = pd.Series(days, index=days.to_period("M")).groupby(level=0).max()
    return Calendar(days=days, degraded=frozenset(deg & set(days)), month_end=me)


def clock_prices(bars: pd.DataFrame, cal: Calendar, *, substitute: bool = False) -> pd.DataFrame:
    """Price at the 15:00 NY clock per (session, contract): last 1-minute close before 15:00.

    Only bars stamped on the session's own NY date are used. ``age_min`` is minutes between the
    end of that bar and the clock (or the session's own last bar on a scheduled early close).
    ``ok`` is False when the session is vendor-degraded and stops before the clock, or the last
    trade is older than ``STALE_MIN`` minutes. Value at a day uses bars up to 15:00 that day.
    With ``substitute`` (sensitivity only), an invalid price on a vendor-degraded day is replaced
    by the open of the first bar within ``STALE_MIN`` minutes after the clock.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    sd = pd.to_datetime(bars["session_date"])
    m = (ny.dt.tz_localize(None).dt.normalize() == sd) & (ny.dt.time < CLOCK)
    b = bars.loc[m, ["symbol", "close"]].assign(sd=sd[m], ny=ny[m])
    last = b.groupby(["sd", "symbol"], sort=True).last().reset_index()
    sess_last = bars.assign(sd=sd, ny=ny).groupby("sd")["ny"].max()
    end = last["ny"] + pd.Timedelta(minutes=1)
    clock = last["sd"].dt.tz_localize(NY) + pd.Timedelta(hours=15)
    sess_end = last["sd"].map(sess_last) + pd.Timedelta(minutes=1)
    ref = clock.where(sess_end >= clock, sess_end)  # scheduled early close: its own last bar
    age = (ref - end).dt.total_seconds() / 60.0
    degraded_short = last["sd"].isin(cal.degraded) & (sess_end < clock)
    ok = (age <= STALE_MIN) & ~degraded_short & last["sd"].isin(cal.days)
    out = last.assign(age_min=age, ok=ok).set_index(["sd", "symbol"])[["close", "age_min", "ok"]]
    if not substitute:
        return out
    after = (ny.dt.tz_localize(None).dt.normalize() == sd) & (ny.dt.time >= CLOCK)
    a = bars.loc[after, ["symbol", "open"]].assign(sd=sd[after], ny=ny[after])
    first = a.groupby(["sd", "symbol"], sort=True).first()
    delay = (
        first["ny"] - (first.index.get_level_values("sd").tz_localize(NY) + pd.Timedelta(hours=15))
    ).dt.total_seconds() / 60.0
    first = first.loc[
        (delay.to_numpy() <= STALE_MIN) & first.index.get_level_values("sd").isin(cal.degraded)
    ]
    fill = first.index.difference(out.index[out["ok"].to_numpy()])
    sub = pd.DataFrame({"close": first.loc[fill, "open"], "age_min": 0.0, "ok": True})
    return pd.concat([out.drop(index=fill, errors="ignore"), sub]).sort_index()


def contract_month(symbol: str, near: pd.Timestamp) -> pd.Period:
    """Delivery month of a quarterly contract code such as ``ZNH5``, decade resolved near a date."""
    code, digit = symbol[-2], int(symbol[-1])
    year = near.year - 1
    while year % 10 != digit:
        year += 1
    return pd.Period(year=year, month=MONTHS[code], freq="M")


def symbol_of(root: str, month: pd.Period) -> str:
    """Contract code of a delivery month."""
    return f"{root}{CODE[month.month]}{month.year % 10}"


def first_notice(month: pd.Period, cal: Calendar) -> pd.Timestamp:
    """First notice day: last bond-market day of the month before the delivery month."""
    prev = month - 1
    if prev in cal.month_end.index:
        return cal.month_end[prev]
    return (prev.to_timestamp(how="end")).normalize()  # beyond the extract: only compared > exit


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One root's clock prices, roll table and calendar."""

    root: str
    px: pd.DataFrame
    rolls: pd.DataFrame  # index session date: front_symbol, second_symbol
    cal: Calendar

    def price(self, d: pd.Timestamp, symbol: str) -> float | None:
        """Valid 15:00 price of ``symbol`` on ``d`` or None."""
        key = (d, symbol)
        if key not in self.px.index:
            return None
        row = self.px.loc[key]
        return float(row["close"]) if bool(row["ok"]) else None

    def designated(self, d: pd.Timestamp) -> pd.Period:
        """Contract held on ``d``: the session's front, or the second from the front's FND."""
        r = self.rolls.loc[d]
        front = contract_month(str(r["front_symbol"]), d)
        if first_notice(front, self.cal) > d:
            return front
        return front + 3


@dataclass(slots=True, kw_only=True)
class Trade:
    """One position: legs (contract, in day, out day) with prices kept in memory only."""

    root: str
    side: int
    entry: pd.Timestamp
    exit: pd.Timestamp
    legs: list[tuple[str, pd.Timestamp, pd.Timestamp, float, float]] = field(default_factory=list)
    fallback_roll: bool = False
    error: str | None = None

    @property
    def orders(self) -> int:
        """Orders: two per leg (entry + exit, then each roll adds two)."""
        return 2 * len(self.legs)

    def gross_bp(self) -> float:
        """Signed return in bp of yield (price bps / duration), positive = profit."""
        pbps = sum(1e4 * (p1 - p0) / p0 for _, _, _, p0, p1 in self.legs)
        return self.side * pbps / DURATION[self.root]

    def stress_bp(self) -> float:
        """Stress cost: one tick + USD 2.50 per contract per round trip, bp of yield."""
        pts = TICK_PTS[self.root] + FEE_PTS
        return sum(1e4 * pts / p0 for _, _, _, p0, _ in self.legs) / DURATION[self.root]


def simulate(mkt: Market, entry: pd.Timestamp, exit_: pd.Timestamp, side: int) -> Trade:
    """Hold the designated contract from 15:00 ``entry`` to 15:00 ``exit_``; roll at its FND.

    A position whose contract reaches its first notice day before the exit is rolled into the next
    quarterly contract at 15:00 on that day (two orders). When the exit (or roll) day falls on the
    FND and the extract has no valid price for the held contract that day (it keeps only the
    volume front and second), the roll is made at 15:00 on the last earlier day with both prices
    (flagged ``fallback_roll``).
    """
    t = Trade(root=mkt.root, side=side, entry=entry, exit=exit_)
    c = mkt.designated(entry)
    t_in = entry
    p_in = mkt.price(entry, symbol_of(mkt.root, c))
    if p_in is None:
        t.error = f"no entry price {symbol_of(mkt.root, c)} {entry.date()}"
        return t
    while True:
        sym, nxt = symbol_of(mkt.root, c), symbol_of(mkt.root, c + 3)
        fnd = mkt.cal.on_or_after(first_notice(c, mkt.cal))
        if fnd > exit_:
            p_out = mkt.price(exit_, sym)
            if p_out is None:
                t.error = f"no exit price {sym} {exit_.date()}"
                return t
            t.legs.append((sym, t_in, exit_, p_in, p_out))
            return t
        roll_day = fnd
        p_out = mkt.price(roll_day, sym)
        if roll_day == exit_ and p_out is not None:
            t.legs.append((sym, t_in, exit_, p_in, p_out))
            return t
        if p_out is None or mkt.price(roll_day, nxt) is None:
            d = mkt.cal.prev(roll_day)
            while d > t_in and (mkt.price(d, sym) is None or mkt.price(d, nxt) is None):
                d = mkt.cal.prev(d)
            if d <= t_in:
                t.error = f"no roll price {sym}->{nxt} before {roll_day.date()}"
                return t
            roll_day, t.fallback_roll = d, True
        p_out = mkt.price(roll_day, sym)
        p_next = mkt.price(roll_day, nxt)
        if p_out is None or p_next is None:  # unreachable after the search above
            t.error = f"no roll price {sym}->{nxt} {roll_day.date()}"
            return t
        t.legs.append((sym, t_in, roll_day, p_in, p_out))
        c, t_in, p_in = c + 3, roll_day, p_next


def load_market(
    root: str, cal: Calendar, bars: pd.DataFrame | None = None, *, substitute: bool = False
) -> Market:
    """Clock prices and rolls of ``root`` (``bars`` overrides the extract, for the causal check)."""
    b = vol1.bars_1m(root) if bars is None else bars
    rolls = pd.read_parquet(vol1.study_dir() / "rolls.parquet")
    rolls = rolls.loc[rolls["root"] == root].assign(sd=lambda x: pd.to_datetime(x["session_date"]))
    return Market(
        root=root,
        px=clock_prices(b, cal, substitute=substitute),
        rolls=rolls.set_index("sd")[["front_symbol", "second_symbol"]],
        cal=cal,
    )


def daily_returns(mkt: Market) -> pd.Series:
    """Close-to-close 15:00 simple returns of the designated contract, by bond-market day.

    The return on day d uses the d-1 and d prices of the contract designated on d (never across a
    roll). Value at d uses prices up to 15:00 on d.
    """
    out: dict[pd.Timestamp, float] = {}
    days = [d for d in mkt.cal.days if d in mkt.rolls.index]
    for prev, d in itertools.pairwise(days):
        sym = symbol_of(mkt.root, mkt.designated(d))
        p0, p1 = mkt.price(prev, sym), mkt.price(d, sym)
        if p0 is not None and p1 is not None:
            out[d] = p1 / p0 - 1.0
    return pd.Series(out, dtype=float).sort_index()


# --------------------------------------------------------------------------------------------
# Option signals
# --------------------------------------------------------------------------------------------


def daily_skew(expiries: pd.DataFrame, *, filter_first: bool = False) -> pd.DataFrame:
    """Daily ISK = -rr25 of the OZN expiry nearest 30 days (14..60), flagged rows dropped.

    Primary (``filter_first=False``): select the nearest expiry, then drop the trade date when its
    selected row has a stale or zero-OI 25-delta wing or no rr25. Sensitivity: drop flagged rows
    first, then select the nearest of the rest. Each row keeps its ``available_at``.
    """
    e = expiries.loc[
        (expiries["option_root"] == "OZN")
        & expiries["family"].isin(["quarterly", "serial_monthly"])
        & expiries["time_to_expiry_days"].between(*TTE_RANGE)
    ]
    flags = ["call25_stale", "put25_stale", "call25_zero_oi", "put25_zero_oi"]
    bad = e[flags].fillna(True).astype(bool).any(axis=1) | e["rr25_iv_ann"].isna()
    if filter_first:
        e = e.loc[~bad]
        bad = bad.loc[e.index]
    e = e.assign(dist=(e["time_to_expiry_days"] - TTE_TARGET).abs(), bad=bad)
    best = (
        e.sort_values(["trade_date", "dist", "time_to_expiry_days"]).groupby("trade_date").head(1)
    )
    best = best.loc[~best["bad"]]
    out = pd.DataFrame(
        {
            "trade_date": pd.to_datetime(best["trade_date"]),
            "available_at": best["available_at"],
            "series": best["series"],
            "tte_days": best["time_to_expiry_days"],
            "isk": -best["rr25_iv_ann"],
            "theoretical": best["theoretical_marks"] > 0,
            "boundary": best["boundary_marks"] > 0,
        }
    )
    return out.sort_values("trade_date").reset_index(drop=True)


def daily_iv(cm: pd.DataFrame) -> pd.DataFrame:
    """30-day constant-maturity ATM implied volatility (annual, price terms) with availability."""
    c = cm.loc[(cm["target_days"] == 30.0) & cm["atm_iv_ann"].notna()]
    out = pd.DataFrame(
        {
            "trade_date": pd.to_datetime(c["trade_date"]),
            "available_at": c["available_at"],
            "iv": c["atm_iv_ann"],
        }
    )
    return out.sort_values("trade_date").reset_index(drop=True)


def decision_utc(day: pd.Timestamp) -> pd.Timestamp:
    """14:59 New York on ``day``, in UTC."""
    return pd.Timestamp.combine(day.date(), DECISION).tz_localize(NY).tz_convert("UTC")


def last_n_mean(
    daily: pd.DataFrame, col: str, at: pd.Timestamp, n: int
) -> tuple[float, pd.Timestamp | None, pd.Timestamp | None, int]:
    """Mean of the last ``n`` rows with ``available_at <= at``; (mean, first, last date, count)."""
    k = int(daily["available_at"].searchsorted(at, side="right"))
    w = daily.iloc[max(k - n, 0) : k]
    if len(w) < n:
        return math.nan, None, None, len(w)
    return float(w[col].mean()), w["trade_date"].iloc[0], w["trade_date"].iloc[-1], len(w)


def expanding_z(x: pd.Series, min_hist: int = MIN_HISTORY) -> pd.Series:
    """Z-score of each value against the mean and sample SD of all earlier non-null values."""
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        hist = v[:i][np.isfinite(v[:i])]
        if np.isfinite(v[i]) and len(hist) >= min_hist:
            sd = hist.std(ddof=1)
            out[i] = (v[i] - hist.mean()) / sd if sd > 0 else np.nan
    return pd.Series(out, index=x.index)


def residual_z(y: pd.Series, x: pd.Series, min_hist: int = MIN_HISTORY) -> pd.Series:
    """Expanding-OLS residual z: fit y on x over earlier months, residual / SD of fit residuals."""
    yv, xv = y.to_numpy(dtype=float), x.to_numpy(dtype=float)
    out = np.full(len(yv), np.nan)
    for i in range(len(yv)):
        ok = np.isfinite(yv[:i]) & np.isfinite(xv[:i])
        if not (np.isfinite(yv[i]) and np.isfinite(xv[i])) or ok.sum() < min_hist:
            continue
        a = np.column_stack([np.ones(ok.sum()), xv[:i][ok]])
        beta, *_ = np.linalg.lstsq(a, yv[:i][ok], rcond=None)
        res = yv[:i][ok] - a @ beta
        out[i] = (yv[i] - beta[0] - beta[1] * xv[i]) / res.std(ddof=2)
    return pd.Series(out, index=y.index)


def expanding_below_median(x: pd.Series, min_hist: int = MIN_HISTORY) -> pd.Series:
    """1.0 below the median of all earlier values, 0.0 otherwise, NaN without enough history."""
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        hist = v[:i][np.isfinite(v[:i])]
        if np.isfinite(v[i]) and len(hist) >= min_hist:
            out[i] = float(v[i] < np.median(hist))
    return pd.Series(out, index=x.index)


def expanding_quantile_rank(x: pd.Series, min_hist: int = MIN_HISTORY) -> pd.Series:
    """Share of earlier non-null values strictly below the current value (0..1)."""
    v = x.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        hist = v[:i][np.isfinite(v[:i])]
        if np.isfinite(v[i]) and len(hist) >= min_hist:
            out[i] = float((hist < v[i]).mean())
    return pd.Series(out, index=x.index)


def monthly_panel(
    skew: pd.DataFrame, iv: pd.DataFrame, rets: pd.Series, cal: Calendar
) -> pd.DataFrame:
    """Month-end signals (2010-07 onward). Every value at month-end M uses data known at 14:59 M.

    Columns: ``day``, ``isk5`` and its window, ``z`` (H1), ``iv5`` (5-day mean 30-day ATM IV),
    ``z_resid`` (test 4), ``low_vol`` (test 5), ``vrp`` and ``z_vrp`` (test 6).
    """
    me = cal.month_end.loc[cal.month_end.index >= pd.Period("2010-07", "M")]
    rows = []
    for per, day in me.items():
        at = decision_utc(day)
        isk5, first, last, n = last_n_mean(skew, "isk", at, SKEW_DAYS)
        iv5, *_ = last_n_mean(iv, "iv", at, SKEW_DAYS)
        k = int(iv["available_at"].searchsorted(at, side="right"))
        iv_last, iv_date = (
            (float(iv["iv"].iloc[k - 1]), iv["trade_date"].iloc[k - 1]) if k else (math.nan, None)
        )
        # realised variance: the RV_DAYS daily returns ending on the IV row's trade date
        r = rets.loc[:iv_date] if iv_date is not None else rets.iloc[:0]
        rv = float(r.iloc[-RV_DAYS:].var(ddof=0) * 252) if len(r) >= RV_DAYS else math.nan
        rows.append(
            {
                "month": per,
                "day": day,
                "isk5": isk5,
                "isk_first": first,
                "isk_last": last,
                "isk_n": n,
                "iv5": iv5,
                "iv_last": iv_last,
                "rv21": rv,
                "vrp": iv_last**2 - rv,
            }
        )
    p = pd.DataFrame(rows).set_index("month")
    p["z"] = expanding_z(p["isk5"])
    p["z_resid"] = residual_z(p["isk5"], p["iv5"])
    p["low_vol"] = expanding_below_median(p["iv5"])
    p["z_vrp"] = expanding_z(p["vrp"])
    return p


def h1_side(z: pd.Series) -> pd.Series:
    """H1 position: -1 (short ZN) at z >= 0.84, +1 (long) at z <= -0.84, else 0; NaN if no z."""
    side = pd.Series(0.0, index=z.index)
    side[z >= Z_ENTRY] = -1.0
    side[z <= -Z_ENTRY] = 1.0
    return side.where(z.notna())


# --------------------------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------------------------


def nw_t(x: Sequence[float] | np.ndarray) -> float:
    """Newey-West t of the mean, Bartlett, lag max(floor(4 (T/100)^(2/9)), 2); NaN under 5 obs."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 5:
        return math.nan
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def one_sided_p(t: float, n: int) -> float:
    """P(T >= t) under Student t with n - 1 degrees of freedom."""
    if not math.isfinite(t) or n < 3:
        return math.nan
    return float(stats.t.sf(t, df=n - 1))


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values (NaN treated as 1)."""
    pv = np.array([1.0 if not math.isfinite(x) else x for x in p])
    order = np.argsort(pv)
    adj = np.empty_like(pv)
    run = 0.0
    m = len(pv)
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * pv[i]))
        adj[i] = run
    return [float(a) for a in adj]


def block_stats(
    gross: np.ndarray, net: np.ndarray, stress: np.ndarray, dates: Sequence[pd.Timestamp]
) -> dict[str, Any]:
    """Per-trade statistics of one window: means, NW t, hit, extremes, leave-one-out, by year."""
    n = len(net)
    if n == 0:
        return {"trades": 0}
    t_net = nw_t(net)
    loo = [nw_t(np.delete(net, i)) for i in range(n)] if n > 5 else []
    i_best, i_worst = int(np.argmax(net)), int(np.argmin(net))
    years = pd.Series(net, index=[d.year for d in dates])
    by_year = {
        str(y): {"trades": len(g), "net_mean_bp": float(g.mean()), "net_sum_bp": float(g.sum())}
        for y, g in years.groupby(level=0)
    }
    return {
        "trades": n,
        "gross_mean_bp": float(gross.mean()),
        "gross_nw_t": nw_t(gross),
        "net_mean_bp": float(net.mean()),
        "net_nw_t": t_net,
        "net_median_bp": float(np.median(net)),
        "net_sd_bp": float(net.std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": float((net > 0).mean()),
        "net_sharpe_per_trade": float(net.mean() / net.std(ddof=1)) if n > 1 else math.nan,
        "p_one_sided": one_sided_p(t_net, n),
        "stress_net_mean_bp": float(stress.mean()),
        "stress_net_nw_t": nw_t(stress),
        "best_trade_bp": float(net[i_best]),
        "best_trade_date": str(dates[i_best].date()),
        "mean_without_best_bp": float(np.delete(net, i_best).mean()) if n > 1 else math.nan,
        "worst_trade_bp": float(net[i_worst]),
        "worst_trade_date": str(dates[i_worst].date()),
        "mean_without_worst_bp": float(np.delete(net, i_worst).mean()) if n > 1 else math.nan,
        "loo_nw_t_range": [float(np.nanmin(loo)), float(np.nanmax(loo))] if loo else None,
        "usd_per_trade_at_3k": float(net.mean() * 1000 * DECISION_K),
        "by_year": by_year,
    }


def deflated_sharpe(
    sr: float, n_obs: int, skew: float, kurt: float, trial_srs: list[float]
) -> float:
    """Bailey and Lopez de Prado deflated Sharpe ratio (per-trade SR; ``kurt`` is not excess)."""
    srs = np.array([s for s in trial_srs if math.isfinite(s)])  # caller passes trials >= 10 trades
    n_trials = len(srs)
    if n_trials < 2 or n_obs < 3 or not math.isfinite(sr):
        return math.nan
    g = 0.5772156649
    sr0 = math.sqrt(srs.var(ddof=1)) * (
        (1 - g) * stats.norm.ppf(1 - 1 / n_trials) + g * stats.norm.ppf(1 - 1 / (n_trials * math.e))
    )
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n_obs - 1) / den))


# --------------------------------------------------------------------------------------------
# Strategy runner
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Result:
    """Trades of one strategy over all eligible months (one row per trade)."""

    name: str
    trades: pd.DataFrame  # entry month index; side, z, gross, net, stress, orders, ...
    excluded: list[dict[str, str]]
    eligible: pd.Index  # months with a defined position (flat included)
    nonflat: pd.Index  # months with a non-zero position


def run_strategy(
    name: str,
    mkt: Market,
    cost_per_order: float,
    side: pd.Series,
    z: pd.Series,
    *,
    panel: pd.DataFrame,
    hold_months: int = 1,
) -> Result:
    """Simulate a monthly rule; each non-zero month opens one trade of ``hold_months`` months."""
    rows, excluded = [], []
    me = panel["day"]
    months = list(me.index)
    for i, per in enumerate(months):
        s = side.get(per, math.nan)
        if not math.isfinite(s) or s == 0 or i + hold_months >= len(months):
            continue
        exit_per = months[i + hold_months]
        if exit_per != per + hold_months:  # a calendar month missing from the extract
            excluded.append({"month": str(per), "reason": "exit month missing"})
            continue
        t = simulate(mkt, me[per], me[exit_per], int(s))
        if t.error:
            excluded.append({"month": str(per), "reason": t.error})
            continue
        g = t.gross_bp()
        rows.append(
            {
                "month": per,
                "entry_date": me[per],
                "exit_date": me[exit_per],
                "z": float(z.get(per, math.nan)),
                "side": int(s),
                "contracts": "+".join(leg[0] for leg in t.legs),
                "orders": t.orders,
                "fallback_roll": t.fallback_roll,
                "gross_bp": g,
                "net_bp": g - t.orders * cost_per_order,
                "stress_net_bp": g - t.stress_bp(),
            }
        )
    trades = pd.DataFrame(rows).set_index("month") if rows else pd.DataFrame()
    side_ok = side.dropna()
    return Result(
        name=name,
        trades=trades,
        excluded=excluded,
        eligible=side_ok.index,
        nonflat=side_ok.index[side_ok.to_numpy() != 0],
    )


def window_mask(idx: pd.Index | pd.Series, window: str) -> np.ndarray:
    """Months of ``idx`` inside a window (by entry month)."""
    a, b = WINDOWS[window]
    return np.array([a <= p <= b for p in idx], dtype=bool)


def summarize(res: Result, window: str) -> dict[str, Any]:
    """Window statistics of a strategy, with flat months counted as zero (per month)."""
    tr = res.trades
    if tr.empty:
        return {"trades": 0}
    w = tr.loc[window_mask(tr.index, window)]
    out = block_stats(
        w["gross_bp"].to_numpy(),
        w["net_bp"].to_numpy(),
        w["stress_net_bp"].to_numpy(),
        list(w["entry_date"]),
    )
    elig = res.eligible[window_mask(res.eligible, window)]
    monthly = pd.Series(0.0, index=elig)
    monthly.loc[w.index.intersection(elig)] = w["net_bp"]
    out["eligible_months"] = len(elig)
    out["net_mean_per_month_incl_flat_bp"] = float(monthly.mean()) if len(elig) else math.nan
    out["net_nw_t_per_month_incl_flat"] = nw_t(monthly.to_numpy())
    out["usd_per_month_at_3k"] = out["net_mean_per_month_incl_flat_bp"] * 1000 * DECISION_K
    out["longs"] = int((w["side"] > 0).sum())
    out["shorts"] = int((w["side"] < 0).sum())
    out["rolls_inside_trades"] = int((w["orders"] > 2).sum())
    out["fallback_rolls"] = int(w["fallback_roll"].sum())
    out["excluded"] = [
        x for x in res.excluded if window_mask(pd.Index([pd.Period(x["month"], "M")]), window)[0]
    ]
    nonflat = int(window_mask(res.nonflat, window).sum())
    out["nonflat_months"] = nonflat
    if nonflat != len(w) + len(out["excluded"]):  # no month may drop silently
        msg = f"{res.name} {window}: {nonflat} signals != {len(w)} trades + excluded"
        raise AssertionError(msg)
    return out


def eom1_monthly(mkt: Market) -> pd.Series:
    """EOM-1 (reconstructed): long ZN 15:00 E-3 to 15:00 E, bp of yield gross, by month E."""
    out: dict[pd.Period, float] = {}
    for per, e in mkt.cal.month_end.items():
        start = mkt.cal.prev(e, 3)
        c = contract_month(str(mkt.rolls.loc[start, "front_symbol"]), start)
        if first_notice(c, mkt.cal) <= e:
            c += 3
        sym = symbol_of(mkt.root, c)
        p0, p1 = mkt.price(start, sym), mkt.price(e, sym)
        if p0 is not None and p1 is not None:
            out[per] = 1e4 * (p1 - p0) / p0 / DURATION[mkt.root]
    return pd.Series(out, dtype=float)


def correlation_with_eom1(res: Result, eom: pd.Series, window: str) -> dict[str, Any]:
    """Correlation of H1 monthly net P&L (flat = 0) with EOM-1 in the same exit month."""
    elig = res.eligible[window_mask(res.eligible, window)]
    pnl = pd.Series(0.0, index=elig)
    tr = res.trades
    w = tr.loc[window_mask(tr.index, window)]
    pnl.loc[w.index.intersection(elig)] = w["net_bp"]
    exit_month = pd.Index([p + 1 for p in pnl.index])
    a = pd.Series(pnl.to_numpy(), index=exit_month)
    j = a.index.intersection(eom.index)
    traded = pd.Series(w["net_bp"].to_numpy(), index=pd.Index([p + 1 for p in w.index]))
    jt = traded.index.intersection(eom.index)
    return {
        "months": len(j),
        "corr_incl_flat": float(np.corrcoef(a[j], eom[j])[0, 1]) if len(j) > 2 else math.nan,
        "traded_months": len(jt),
        "corr_traded_only": float(np.corrcoef(traded[jt], eom[jt])[0, 1])
        if len(jt) > 2
        else math.nan,
    }


# --------------------------------------------------------------------------------------------
# Causality self-check
# --------------------------------------------------------------------------------------------


def corrupt_after(
    df: pd.DataFrame,
    time_col: str,
    cut: pd.Timestamp,
    cols: Sequence[str],
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Copy of ``df`` with numeric ``cols`` scaled and noised on rows with ``time_col > cut``."""
    out = df.copy()
    m = (out[time_col] > cut).to_numpy()
    for c in cols:
        v = out[c].to_numpy(dtype=float, copy=True)
        v[m] = v[m] * rng.uniform(0.5, 1.5, m.sum()) + rng.normal(0, 0.01, m.sum())
        out[c] = v
    return out


def causal_check(
    expiries: pd.DataFrame,
    cm: pd.DataFrame,
    bars: pd.DataFrame,
    cal: Calendar,
    panel: pd.DataFrame,
    *,
    n_bar_cuts: int = 8,
) -> dict[str, Any]:
    """Corrupt future option rows and ZN bars; verify month-end signals and positions are unchanged.

    For each month-end, every option row available after the 14:59 decision is corrupted; for a
    sample of month-ends, every ZN close from the 15:00 clock on is corrupted as well.
    """
    rng = np.random.default_rng(SEED)
    cols = ["isk5", "z", "z_resid", "low_vol", "vrp", "z_vrp", "iv5"]
    elig = panel.index[panel["z"].notna()]
    base_mkt = load_market("ZN", cal, bars)
    base_rets = daily_returns(base_mkt)
    opt_cols = ["rr25_iv_ann", "time_to_expiry_days"]
    bar_cuts = set(rng.choice(np.arange(len(elig)), size=n_bar_cuts, replace=False).tolist())
    checked, bar_checked, max_diff = 0, 0, 0.0
    for j, per in enumerate(elig):
        at = decision_utc(panel.loc[per, "day"])
        e2 = corrupt_after(expiries, "available_at", at, opt_cols, rng)
        c2 = corrupt_after(cm, "available_at", at, ["atm_iv_ann"], rng)
        rets = base_rets
        if j in bar_cuts:
            clock = (panel.loc[per, "day"].tz_localize(NY) + pd.Timedelta(hours=15)).tz_convert(
                "UTC"
            )
            b2 = corrupt_after(bars, "ts", clock - pd.Timedelta(minutes=1), ["close"], rng)
            rets = daily_returns(load_market("ZN", cal, b2))
            bar_checked += 1
        p2 = monthly_panel(daily_skew(e2), daily_iv(c2), rets, cal)
        a = panel.loc[:per, cols].to_numpy(dtype=float)
        b = p2.loc[:per, cols].to_numpy(dtype=float)
        same_nan = np.array_equal(np.isnan(a), np.isnan(b))
        diff = float(np.nanmax(np.abs(a - b))) if np.isfinite(a - b).any() else 0.0
        if not same_nan or diff > 1e-12:
            msg = f"causality violated at {per}: max diff {diff}"
            raise AssertionError(msg)
        if not h1_side(panel.loc[:per, "z"]).equals(h1_side(p2.loc[:per, "z"])):
            msg = f"H1 positions changed at {per}"
            raise AssertionError(msg)
        max_diff = max(max_diff, diff)
        checked += 1
    return {
        "option_cuts": checked,
        "bar_cuts": bar_checked,
        "max_abs_diff": max_diff,
        "passed": True,
        "note": "options: rr25, tte and ATM IV of every row with available_at after the 14:59 "
        "decision corrupted for each month-end; bars: every ZN close from the 15:00 clock on "
        "corrupted for a random sample of month-ends; signals, z-scores and positions identical",
    }


# --------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------


def check_ticks() -> None:
    """Assert the stress tick sizes match the extract's instrument definitions."""
    ins = pd.read_parquet(vol1.study_dir() / "instruments.parquet")
    for root, tick in TICK_PTS.items():
        f = ins.loc[(ins["root"] == root) & (ins["instrument_class"] == "F")]
        got = f["min_price_increment"].round(5).unique()
        if not np.allclose(got, round(tick, 5)):
            msg = f"{root} tick {got} != {tick}"
            raise ValueError(msg)


def skew_diagnostics(
    skew: pd.DataFrame, panel: pd.DataFrame, expiries: pd.DataFrame
) -> dict[str, Any]:
    """Coverage and quality of the daily skew series and the month-end windows."""
    ozn = expiries.loc[expiries["option_root"] == "OZN"]
    span = (panel["isk_last"] - panel["isk_first"]).dt.days
    lag = [
        int(np.busday_count(last.date(), day.date())) if last is not None else -1
        for last, day in zip(panel["isk_last"], panel["day"], strict=True)
    ]
    return {
        "ozn_trade_dates": int(ozn["trade_date"].nunique()),
        "daily_skew_rows": len(skew),
        "selected_series_quarterly_share": float(skew["series"].str[3].isin(list(MONTHS)).mean()),
        "tte_days_mean": float(skew["tte_days"].mean()),
        "tte_days_range": [float(skew["tte_days"].min()), float(skew["tte_days"].max())],
        "rows_with_theoretical_marks": int(skew["theoretical"].sum()),
        "rows_with_boundary_marks": int(skew["boundary"].sum()),
        "largest_abs_isk_dates": [
            str(d.date()) for d in skew.loc[skew["isk"].abs().nlargest(5).index, "trade_date"]
        ],
        "isk_trend_first_vs_last_third_in_daily_sd": float(
            (skew["isk"].iloc[-len(skew) // 3 :].mean() - skew["isk"].iloc[: len(skew) // 3].mean())
            / skew["isk"].std()
        ),
        "month_end_window_calendar_days_max": int(span.max()),
        "month_end_window_calendar_days_median": float(span.median()),
        "latest_row_business_days_before_month_end": {
            str(k): int(v) for k, v in pd.Series(lag).value_counts().sort_index().items()
        },
    }


def secondary(
    zn: Market, zf: Market, costs: dict[str, float], panel: pd.DataFrame
) -> tuple[dict[str, Result], list[dict[str, Any]]]:
    """The six pre-registered secondary tests (development only), Holm-adjusted."""
    z = panel["z"]
    s1 = h1_side(z)
    always = (-np.sign(z)).where(z.notna())
    low = panel["low_vol"]
    regime = s1.where(low.notna() & s1.notna()) * low
    vrp = panel["z_vrp"]
    vrp_side = pd.Series(np.where(vrp >= Z_ENTRY, 1.0, 0.0), index=vrp.index).where(vrp.notna())
    runs = {
        "S1_zf": run_strategy("S1_zf", zf, costs["ZF"], s1, z, panel=panel),
        "S2_always_in": run_strategy("S2_always_in", zn, costs["ZN"], always, z, panel=panel),
        "S3_three_month_tranches": run_strategy(
            "S3_three_month_tranches", zn, costs["ZN"], s1, z, panel=panel, hold_months=3
        ),
        "S4_resid_on_iv": run_strategy(
            "S4_resid_on_iv",
            zn,
            costs["ZN"],
            h1_side(panel["z_resid"]),
            panel["z_resid"],
            panel=panel,
        ),
        "S5_low_vol_regime": run_strategy(
            "S5_low_vol_regime", zn, costs["ZN"], regime, z, panel=panel
        ),
        "S6_variance_premium": run_strategy(
            "S6_variance_premium", zn, costs["ZN"], vrp_side, vrp, panel=panel
        ),
    }
    table = []
    for name, r in runs.items():
        st = summarize(r, "development")
        table.append({"test": name, **st})
    adj = holm([float(x.get("p_one_sided", math.nan)) for x in table])
    for row, a in zip(table, adj, strict=True):
        row["holm_p"] = a
    return runs, table


def sensitivity_skew_filter_first(
    expiries: pd.DataFrame,
    iv: pd.DataFrame,
    rets: pd.Series,
    cal: Calendar,
    zn: Market,
    *,
    cost: float,
) -> dict[str, Any]:
    """H1 with the flag filter applied before choosing the nearest expiry (reported only)."""
    p = monthly_panel(daily_skew(expiries, filter_first=True), iv, rets, cal)
    r = run_strategy("H1_filter_first", zn, cost, h1_side(p["z"]), p["z"], panel=p)
    return {w: summarize(r, w) for w in WINDOWS}


def ic_diagnostic(panel: pd.DataFrame, zn: Market) -> dict[str, Any]:
    """Spearman rank correlation of z with the next month's long-ZN gross return, by window."""
    me = panel["day"]
    months = list(me.index)
    ret = {}
    for i, per in enumerate(months[:-1]):
        if np.isfinite(panel.loc[per, "z"]) and months[i + 1] == per + 1:
            t = simulate(zn, me[per], me[months[i + 1]], 1)
            if not t.error:
                ret[per] = t.gross_bp()
    r = pd.Series(ret)
    out = {}
    for w in WINDOWS:
        m = r.index[window_mask(r.index, w)]
        rho = stats.spearmanr(panel.loc[m, "z"], r[m])
        out[w] = {
            "months": len(m),
            "spearman_z_vs_next_long_return": float(rho.statistic),
            "benchmark_long_every_month_gross_mean_bp": float(r[m].mean()),
            "benchmark_long_every_month_gross_nw_t": nw_t(r[m].to_numpy()),
        }
    return out


def to_jsonable(x: object) -> object:
    """Recursively convert numpy, pandas and NaN values for JSON."""
    out: object = x
    match x:
        case dict():
            out = {str(k): to_jsonable(v) for k, v in x.items()}
        case list() | tuple():
            out = [to_jsonable(v) for v in x]
        case np.integer():
            out = int(x)
        case np.floating() | float():
            out = round(float(x), 6) if math.isfinite(float(x)) else None
        case pd.Timestamp():
            out = str(x.date())
        case pd.Period():
            out = str(x)
    return out


def trades_frame(runs: dict[str, Result]) -> pd.DataFrame:
    """All trades (no prices, no desk net per trade): dates, z, side, contracts, gross, stress."""
    frames = []
    for name, r in runs.items():
        if r.trades.empty:
            continue
        t = r.trades.reset_index()
        t["window"] = np.where(
            window_mask(t["month"], "development"),
            "development",
            np.where(window_mask(t["month"], "validation"), "validation", "outside"),
        )
        if name != "H1":
            t = t.loc[t["window"] == "development"]
        frames.append(
            t.assign(strategy=name)[
                [
                    "strategy",
                    "window",
                    "month",
                    "entry_date",
                    "exit_date",
                    "z",
                    "side",
                    "contracts",
                    "orders",
                    "fallback_roll",
                    "gross_bp",
                    "stress_net_bp",
                ]
            ]
        )
    out = pd.concat(frames, ignore_index=True)
    out["month"] = out["month"].astype(str)
    for c in ("entry_date", "exit_date"):
        out[c] = pd.to_datetime(out[c]).dt.strftime("%Y-%m-%d")
    for c in ("z", "gross_bp", "stress_net_bp"):
        out[c] = out[c].round(4)
    return out


def main() -> None:
    """Run the study and write ``results.json`` and ``trades.csv``."""
    check_ticks()
    cal = build_calendar(
        vol1.sessions(), pd.read_parquet(vol1.study_dir() / "dataset_condition.parquet")
    )
    table = desk_cost.load(vol1.study_dir() / "desk_cost.toml")
    costs = {r: table[r].order_cost_bp(DECISION_K) for r in ("ZN", "ZF")}
    bars_zn = vol1.bars_1m("ZN")
    zn = load_market("ZN", cal, bars_zn)
    zf = load_market("ZF", cal)
    expiries, cm = vol1.expiries(), vol1.constant_maturity()
    skew, iv = daily_skew(expiries), daily_iv(cm)
    rets = daily_returns(zn)
    panel = monthly_panel(skew, iv, rets, cal)

    h1 = run_strategy("H1", zn, costs["ZN"], h1_side(panel["z"]), panel["z"], panel=panel)
    h1_stats = {w: summarize(h1, w) for w in WINDOWS}
    eom = eom1_monthly(zn)
    h1_corr = {w: correlation_with_eom1(h1, eom, w) for w in WINDOWS}

    runs, sec_table = secondary(zn, zf, costs, panel=panel)
    sens_filter = sensitivity_skew_filter_first(expiries, iv, rets, cal, zn, cost=costs["ZN"])
    ic = ic_diagnostic(panel, zn)
    zn_sub = load_market("ZN", cal, bars_zn, substitute=True)
    h1_sub = run_strategy(
        "H1_degraded_sub", zn_sub, costs["ZN"], h1_side(panel["z"]), panel["z"], panel=panel
    )
    sens_sub = {w: summarize(h1_sub, w) for w in WINDOWS}
    vq = expanding_quantile_rank(panel["vrp"])
    s6q_side = pd.Series(np.where(vq >= 0.8, 1.0, 0.0), index=vq.index).where(vq.notna())
    s6q = run_strategy("S6_top_quintile", zn, costs["ZN"], s6q_side, vq, panel=panel)
    sens_s6q = summarize(s6q, "development")

    dev, val = h1_stats["development"], h1_stats["validation"]
    k1 = dev.get("net_mean_bp", 0) > 0 and dev.get("net_nw_t", 0) >= 1.5
    k2 = val.get("net_mean_bp", 0) > 0
    verdict = {
        "development": "pass" if k1 else "reject (mean net <= 0 or NW t < 1.5)",
        "validation": "pass" if k2 else "reject (mean net <= 0)",
        "status": "proceed to holdout" if (k1 and k2) else "reject",
        "note": "criterion 2 is evaluated for information even though criterion 1 decides",
    }

    # deflated Sharpe of H1 development across every variant evaluated in development
    dev_trials: dict[str, float] = {"H1": float(dev.get("net_sharpe_per_trade", math.nan))}
    for row in sec_table:
        dev_trials[str(row["test"])] = float(row.get("net_sharpe_per_trade", math.nan))
    dev_trials["S6_top_quintile"] = float(sens_s6q.get("net_sharpe_per_trade", math.nan))
    dev_trials["H1_filter_first"] = float(
        sens_filter["development"].get("net_sharpe_per_trade", math.nan)
    )
    dev_trial_n = {
        "H1": int(dev["trades"]),
        "H1_filter_first": int(sens_filter["development"]["trades"]),
    }
    dev_trial_n |= {str(r["test"]): int(r["trades"]) for r in sec_table}
    dev_trial_n["S6_top_quintile"] = int(sens_s6q["trades"])
    hd = h1.trades.loc[window_mask(h1.trades.index, "development"), "net_bp"].to_numpy()
    dsr = deflated_sharpe(
        float(dev.get("net_sharpe_per_trade", math.nan)),
        len(hd),
        float(stats.skew(hd)),
        float(stats.kurtosis(hd, fisher=False)),
        [v for k, v in dev_trials.items() if dev_trial_n.get(k, 0) >= 10],
    )

    causal = causal_check(expiries, cm, bars_zn, cal, panel=panel)

    roll_months = {
        w: [
            {"month": str(p), "contracts": c, "fallback_roll": bool(f)}
            for p, c, f in zip(
                h1.trades.index[window_mask(h1.trades.index, w)],
                h1.trades.loc[window_mask(h1.trades.index, w), "contracts"],
                h1.trades.loc[window_mask(h1.trades.index, w), "fallback_roll"],
                strict=True,
            )
            if "+" in c
        ]
        for w in WINDOWS
    }
    signal_months = {
        w: {
            "month_ends": int(window_mask(panel.index, w).sum()),
            "with_z": int(panel.loc[window_mask(panel.index, w), "z"].notna().sum()),
            "first_z_overall": str(panel.index[panel["z"].notna()][0]),
        }
        for w in WINDOWS
    }
    results = {
        "study": "VOL-1 round 1, claude-b",
        "units": "bp of yield per trade (price bps / 6.3 for ZN, / 4.1 for ZF); USD at USD 3k "
        "DV01 per order; desk cost at USD 3k DV01 per order only; stress = one tick + USD 2.50 "
        "per contract per round trip",
        "h1": h1_stats,
        "h1_correlation_with_eom1": h1_corr,
        "kill_criteria": verdict,
        "secondary_family_development": sec_table,
        "sensitivity_not_counted": {
            "h1_skew_flag_filter_before_nearest_selection": sens_filter,
            "h1_degraded_day_first_print_after_clock": sens_sub,
            "s6_variance_premium_top_expanding_quintile_development": sens_s6q,
            "z_vrp_development_max": float(
                panel.loc[window_mask(panel.index, "development"), "z_vrp"].max()
            ),
        },
        "diagnostic_ic": ic,
        "deflated_sharpe_h1_development": {
            "dsr": dsr,
            "n_trials": len(dev_trials),
            "trials_in_sharpe_variance": "trials with at least 10 development trades",
            "trial_sharpe_per_trade": dev_trials,
        },
        "n_variants_evaluated": len(dev_trials) + 1,  # + the IC diagnostic
        "signal_months": signal_months,
        "h1_trades_with_roll": roll_months,
        "skew_diagnostics": skew_diagnostics(skew, panel, expiries),
        "causality_check": causal,
        "month_end_days_not_last_weekday": [
            str(d.date()) for d in cal.month_end if d != (d + pd.offsets.BMonthEnd(0)).normalize()
        ],
    }
    (HERE / "results.json").write_text(json.dumps(to_jsonable(results), indent=1) + "\n")
    trades_frame({"H1": h1, **runs}).to_csv(HERE / "trades.csv", index=False)
    print(json.dumps(to_jsonable({"h1": h1_stats, "kill": verdict}), indent=1)[:6000])
    for row in sec_table:
        print(
            row["test"],
            row.get("trades"),
            round(float(row.get("net_mean_bp", math.nan)), 3),
            round(float(row.get("net_nw_t", math.nan)), 3),
            round(float(row["holm_p"]), 4),
        )


if __name__ == "__main__":
    main()
