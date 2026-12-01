"""ZQ-1 risk premium in Fed funds futures. Recomputes the pre-registration from the extract.

Units are bp of rate (``_bp``) unless a name says percent. Entry dates are exchange session
dates in America/New_York; the extract has no intraday clock. A value at an entry uses only
settlements and macro releases dated on or before that session.
"""

from __future__ import annotations

import calendar
import json
import math
import os
import shutil
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.studies import zq1

EULER = 0.5772156649015329

HERE = Path(__file__).resolve().parent
FEE_USD = 2.50
FEE_BP_ZQ = 0.06  # 2.50 / (5e6 * 1bp * 30/360); the 30-day contract is USD 41.67 per bp
FEE_BP_SR3 = 0.10  # 2.50 / 25; CME three-month SOFR is USD 25 per bp
ZLB_PCT = 0.25
H2_MIN_SETTLED = 36
PRIMARY_N = 6
DEV_START = date(2010, 12, 1)
DEV_END = date(2018, 12, 31)
VAL_START = date(2019, 1, 1)
VAL_END = date(2022, 12, 31)
HOLD_START = date(2023, 1, 1)
HOLD_END = date(2026, 10, 1)


def as_date(value: object) -> date:
    """Coerce a parquet date to ``datetime.date``."""
    if isinstance(value, date) and not isinstance(value, pd.Timestamp):
        return value
    return pd.Timestamp(value).date()


def add_months(year: int, month: int, n: int) -> tuple[int, int]:
    """Calendar month ``n`` steps from ``(year, month)``."""
    idx = year * 12 + (month - 1) + n
    return idx // 12, idx % 12 + 1


def month_first(year: int, month: int) -> date:
    """First calendar day of a month, used as the contract-month key."""
    return date(year, month, 1)


def iter_months(start: date, end: date) -> list[date]:
    """Inclusive month starts from ``start`` through the month of ``end``."""
    year, month = start.year, start.month
    stop = (end.year, end.month)
    out: list[date] = []
    while (year, month) <= stop:
        out.append(month_first(year, month))
        year, month = add_months(year, month, 1)
    return out


def window_name(contract_month: date) -> str:
    """Pre-registered window of a contract month. Holdout rows are not in the extract."""
    if DEV_START <= contract_month <= DEV_END:
        return "development"
    if VAL_START <= contract_month <= VAL_END:
        return "validation"
    if contract_month >= HOLD_START:
        return "holdout"
    return "before_sample"


def load_settle(root: str) -> pd.DataFrame:
    """Daily settlements for one root. Dates are New York session dates. Does not mutate input."""
    frame = zq1.settle(root).copy()
    frame["trade_date"] = frame["trade_date"].map(as_date)
    frame["expiration"] = frame["expiration"].map(as_date)
    return frame


def load_macro(series: str) -> pd.Series:
    """Macro series indexed by session or reference-month date. Values are percent or thousands."""
    frame = zq1.macro(series).copy()
    frame["date"] = frame["date"].map(as_date)
    return frame.set_index("date")["value"].astype(float).sort_index()


def keep_longest_instrument(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[int]]:
    """One instrument per expiration: the id with the most rows. Returns dropped ids."""
    counts = (
        frame.groupby(["expiration", "instrument_id"], sort=False)
        .size()
        .reset_index(name="n_rows")
        .sort_values(["expiration", "n_rows", "instrument_id"], ascending=[True, False, True])
    )
    chosen = counts.drop_duplicates("expiration", keep="first")
    chosen_ids = set(zip(chosen["expiration"], chosen["instrument_id"].astype(int), strict=True))
    dropped_ids = [
        int(inst)
        for exp, inst in zip(counts["expiration"], counts["instrument_id"], strict=True)
        if (exp, int(inst)) not in chosen_ids
    ]
    kept = frame.merge(chosen[["expiration", "instrument_id"]], on=["expiration", "instrument_id"])
    kept = kept.sort_values(["expiration", "trade_date"]).reset_index(drop=True)
    return kept, dropped_ids


def carried_rate(series: pd.Series) -> tuple[dict[date, float], date]:
    """Forward-fill a business-day rate onto every calendar day through the last print."""
    values = {as_date(k): float(v) for k, v in series.items()}
    first, last = min(values), max(values)
    out: dict[date, float] = {}
    rate: float | None = None
    day = first
    while day <= last:
        if day in values:
            rate = values[day]
        if rate is not None:
            out[day] = rate
        day += timedelta(days=1)
    return out, last


def realized_effr_pct(carry: dict[date, float], last: date, year: int, month: int) -> float | None:
    """Calendar-day average EFFR in percent. Weekends and holidays take the prior session.

    A weekday after the last print is missing data. A weekend after the last print takes
    that print, which is the contract rule for a month that ends on Saturday or Sunday.
    """
    n_days = calendar.monthrange(year, month)[1]
    total = 0.0
    for day_n in range(1, n_days + 1):
        current = date(year, month, day_n)
        if current in carry:
            total += carry[current]
        elif current > last and current.weekday() >= 5:
            total += carry[last]
        else:
            return None
    return total / n_days


def third_wednesday(year: int, month: int) -> date:
    """Third Wednesday, the SOFR IMM date that ends an SR3 reference quarter."""
    first = date(year, month, 1)
    return first + timedelta(days=(2 - first.weekday()) % 7 + 14)


def compounded_sofr_pct(sofr: pd.Series, start: date, end: date) -> float | None:
    """Compounded SOFR in percent on ``[start, end)``, Actual/360, CME product convention.

    Returns None when a weekday in the quarter is after the last SOFR print. The rate is
    ``(360/D) * (prod(1 + r * d/360) - 1)`` with ``r`` in decimal and ``D`` calendar days.
    """
    last = as_date(sofr.index.max())
    if end > last + timedelta(days=3):
        return None
    level = 1.0
    cursor = start
    while cursor < end:
        if cursor.weekday() < 5 and cursor > last:
            return None
        known = sofr.loc[:cursor]
        if known.empty:
            return None
        nxt = sofr.index[sofr.index > cursor]
        stop = end if len(nxt) == 0 or nxt[0] > end else nxt[0]
        level *= 1.0 + (float(known.iloc[-1]) / 100.0) * ((stop - cursor).days / 360.0)
        cursor = stop
    span = (end - start).days
    if span <= 0:
        return None
    return (level - 1.0) * (360.0 / span) * 100.0


@dataclass(frozen=True)
class Trade:
    """One held-to-settlement trade. ``futures_rate_pct`` stays in memory and out of JSON."""

    entry_date: date
    contract_month: date
    horizon_n: int
    gross_bp: float
    tick_bp: float
    futures_rate_pct: float
    f1_pct: float | None
    payroll_bp: float | None
    window: str

    def net_bp(self, tick_mult: float = 1.0, fee_bp: float = FEE_BP_ZQ) -> float:
        """Long excess return after ``tick_mult`` ticks and the fee, in bp of rate."""
        return self.gross_bp - (tick_mult * self.tick_bp + fee_bp)


@dataclass(frozen=True)
class Exclusion:
    """A pre-registered contract month that was not traded."""

    hypothesis: str
    horizon_n: int
    contract_month: str
    reason: str


def session_anchors(dates: list[date], rule: str) -> dict[tuple[int, int], date]:
    """Month-end session, or the last session on or before the 15th."""
    anchors: dict[tuple[int, int], date] = {}
    for day in dates:
        if rule == "day_15" and day.day > 15:
            continue
        key = (day.year, day.month)
        if key not in anchors or day > anchors[key]:
            anchors[key] = day
    return anchors


def payroll_growth_bp(
    table: dict[tuple[int, int], float], year: int, month: int, lag_months: int
) -> float | None:
    """12-month log payroll growth in bp, ending at reference month ``t - lag_months``."""
    ref_y, ref_m = add_months(year, month, -lag_months)
    prev_y, prev_m = add_months(ref_y, ref_m, -12)
    latest = table.get((ref_y, ref_m))
    prior = table.get((prev_y, prev_m))
    if latest is None or prior is None or latest <= 0.0 or prior <= 0.0:
        return None
    return 10000.0 * math.log(latest / prior)


def _quotes(frame: pd.DataFrame) -> dict[tuple[date, date], tuple[float, float]]:
    """Map (expiration, session) to (settlement price, tick). Final prints are not entries."""
    out: dict[tuple[date, date], tuple[float, float]] = {}
    for row in frame.itertuples(index=False):
        if bool(row.is_final):
            continue
        out[(row.expiration, row.trade_date)] = (float(row.settle_px), float(row.tick))
    return out


def _expiration_months(frame: pd.DataFrame) -> dict[tuple[int, int], date]:
    """Map a contract month to the expiration date with the most sessions."""
    counts = frame.groupby("expiration").size()
    chosen: dict[tuple[int, int], date] = {}
    for expiration, n_rows in counts.items():
        key = (expiration.year, expiration.month)
        current = chosen.get(key)
        if current is None or int(n_rows) > int(counts[current]):
            chosen[key] = expiration
    return chosen


def _front_rate(
    quotes: dict[tuple[date, date], tuple[float, float]],
    expirations: dict[tuple[int, int], date],
    entry: date,
) -> float | None:
    """One-month-ahead futures rate in percent on ``entry``. None if that contract is unlisted."""
    key = add_months(entry.year, entry.month, 1)
    expiration = expirations.get(key)
    if expiration is None:
        return None
    quote = quotes.get((expiration, entry))
    if quote is None:
        return None
    return 100.0 - quote[0]


def build_zq_trades(
    frame: pd.DataFrame,
    realized: dict[tuple[int, int], float],
    payroll: dict[tuple[int, int], float],
    *,
    horizon: int,
    entry_rule: str,
    payroll_lag: int,
    book: str = "H1",
) -> tuple[list[Trade], list[Exclusion]]:
    """Long ZQ ``horizon`` months ahead. Contract months run from 2010-12 through 2026-10.

    The futures rate and the tick are the settlement of that contract on the entry session.
    Gross bp of rate is 100 times (futures rate minus the calendar-day EFFR average).
    """
    anchors = session_anchors(list(frame["trade_date"]), entry_rule)
    quotes = _quotes(frame)
    expirations = _expiration_months(frame)
    trades: list[Trade] = []
    excluded: list[Exclusion] = []
    for contract in iter_months(DEV_START, HOLD_END):
        label = contract.strftime("%Y-%m")
        if contract >= HOLD_START:
            excluded.append(Exclusion(book, horizon, label, "holdout_not_in_extract"))
            continue
        entry_y, entry_m = add_months(contract.year, contract.month, -horizon)
        entry = anchors.get((entry_y, entry_m))
        expiration = expirations.get((contract.year, contract.month))
        quote = None if entry is None or expiration is None else quotes.get((expiration, entry))
        if entry is None or quote is None:
            excluded.append(Exclusion(book, horizon, label, "no_entry_settlement"))
            continue
        rate = realized.get((contract.year, contract.month))
        if rate is None:
            excluded.append(Exclusion(book, horizon, label, "realized_rate_unavailable"))
            continue
        price, tick = quote
        futures = 100.0 - price
        trades.append(
            Trade(
                entry_date=entry,
                contract_month=contract,
                horizon_n=horizon,
                gross_bp=(futures - rate) * 100.0,
                tick_bp=round(tick * 100.0, 6),
                futures_rate_pct=futures,
                f1_pct=_front_rate(quotes, expirations, entry),
                payroll_bp=payroll_growth_bp(payroll, entry.year, entry.month, payroll_lag),
                window=window_name(contract),
            )
        )
    return trades, excluded


def _mean(values: list[float]) -> float:
    """Arithmetic mean. The caller passes a non-empty list."""
    return sum(values) / len(values)


def nw_lag(n_obs: int, overlap_n: int) -> int:
    """Lag max(floor(4 (T/100)^(2/9)), overlap_n - 1), capped at T - 1."""
    if n_obs < 2:
        return 0
    automatic = math.floor(4.0 * (n_obs / 100.0) ** (2.0 / 9.0))
    return min(n_obs - 1, max(automatic, overlap_n - 1))


def nw_mean_t(values: np.ndarray, overlap_n: int) -> tuple[float, int]:
    """HAC t-stat of the mean and the lag used. Lag is the pre-registered one when it fits."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    n_obs = int(clean.size)
    lag = nw_lag(n_obs, overlap_n)
    if n_obs < 3 or float(np.std(clean, ddof=1)) == 0.0:
        return math.nan, lag
    used = min(lag, n_obs - 2)
    fitted = sm.OLS(clean, np.ones(n_obs)).fit(cov_type="HAC", cov_kwds={"maxlags": used})
    return float(fitted.tvalues[0]), used


def one_sided_positive_p(t_stat: float) -> float:
    """Normal one-sided p for a strategy whose rule fixes a positive mean."""
    if not math.isfinite(t_stat):
        return 1.0
    return float(stats.norm.sf(t_stat))


def two_sided_p(t_stat: float) -> float:
    """Normal two-sided p. Non-finite t-stats do not reject."""
    if not math.isfinite(t_stat):
        return 1.0
    return float(min(1.0, 2.0 * stats.norm.sf(abs(t_stat))))


def nw_contrast_t(values: np.ndarray, flag: np.ndarray, overlap_n: int) -> tuple[float, float, int]:
    """HAC t on the in-flag minus out-of-flag mean. Returns difference, t, lag."""
    y = np.asarray(values, dtype=np.float64)
    group = np.asarray(flag, dtype=np.float64)
    n_obs = int(y.size)
    lag = nw_lag(n_obs, overlap_n)
    if n_obs < 5 or float(np.std(group)) == 0.0 or float(np.std(y, ddof=1)) == 0.0:
        return math.nan, math.nan, lag
    used = min(lag, n_obs - 2)
    design = sm.add_constant(group)
    fitted = sm.OLS(y, design).fit(cov_type="HAC", cov_kwds={"maxlags": used})
    return float(fitted.params[1]), float(fitted.tvalues[1]), used


def holm_adjust(p_values: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in the input order."""
    n_tests = len(p_values)
    order = sorted(range(n_tests), key=lambda i: p_values[i] if math.isfinite(p_values[i]) else 1.0)
    adjusted = [1.0] * n_tests
    running = 0.0
    for rank, idx in enumerate(order):
        raw = p_values[idx]
        raw = 1.0 if not math.isfinite(raw) else raw
        running = max(running, min(1.0, (n_tests - rank) * raw))
        adjusted[idx] = running
    return adjusted


def per_trade_sharpe(values: np.ndarray) -> float:
    """Mean divided by sample standard deviation. Not annualized."""
    clean = np.asarray(values, dtype=np.float64)
    clean = clean[np.isfinite(clean)]
    if clean.size < 3:
        return math.nan
    scale = float(np.std(clean, ddof=1))
    if scale == 0.0 or not math.isfinite(scale):
        return math.nan
    return float(np.mean(clean) / scale)


def _loo_t_range(values: np.ndarray, overlap_n: int) -> tuple[float, float]:
    """Minimum and maximum Newey-West t across leave-one-out samples."""
    stats_t: list[float] = []
    for idx in range(int(values.size)):
        held = np.concatenate([values[:idx], values[idx + 1 :]])
        t_stat, _lag = nw_mean_t(held, overlap_n)
        if math.isfinite(t_stat):
            stats_t.append(t_stat)
    if not stats_t:
        return math.nan, math.nan
    return min(stats_t), max(stats_t)


def concentration(values: np.ndarray, overlap_n: int) -> dict[str, float]:
    """Median, 5% winsorised mean, extreme trades, and the leave-one-out t range.

    Winsor cut points are the 5th and 95th percentiles of this window only. They describe
    the window; they are not a trading threshold.
    """
    clean = np.asarray(values, dtype=np.float64)
    lo, hi = np.quantile(clean, [0.05, 0.95])
    largest = float(np.max(clean))
    smallest = float(np.min(clean))
    extreme_idx = int(np.argmax(np.abs(clean)))
    loo_min, loo_max = _loo_t_range(clean, overlap_n)
    return {
        "winsor_05_mean_net_bp": float(np.clip(clean, lo, hi).mean()),
        "largest_trade_net_bp": largest,
        "mean_without_largest_bp": float(np.mean(np.delete(clean, int(np.argmax(clean))))),
        "smallest_trade_net_bp": smallest,
        "mean_without_smallest_bp": float(np.mean(np.delete(clean, int(np.argmin(clean))))),
        "most_extreme_trade_net_bp": float(clean[extreme_idx]),
        "mean_without_most_extreme_bp": float(np.mean(np.delete(clean, extreme_idx))),
        "loo_t_min": loo_min,
        "loo_t_max": loo_max,
    }


def headline(
    gross: np.ndarray,
    net: np.ndarray,
    overlap_n: int,
    annualization_months: int | None = None,
) -> dict[str, float | int | dict[str, float]]:
    """Per-trade headline. ``overlap_n`` is the NW overlap; annualization defaults to it."""
    t_stat, lag = nw_mean_t(net, overlap_n)
    mean_net = float(np.mean(net))
    months = overlap_n if annualization_months is None else annualization_months
    return {
        "n_trades": int(net.size),
        "mean_net_bp": mean_net,
        "median_net_bp": float(np.median(net)),
        "nw_t": t_stat,
        "nw_lag": lag,
        "hit_rate": float(np.mean(net > 0.0)),
        "mean_gross_bp": float(np.mean(gross)),
        "mean_cost_bp": float(np.mean(gross - net)),
        "annualized_net_bp": mean_net * 12.0 / months,
        "sharpe_per_trade": per_trade_sharpe(net),
        "concentration": concentration(net, overlap_n),
    }


@dataclass(frozen=True)
class Positioned:
    """H2 trade. Coefficients are the real-time fit that set ``position``."""

    trade: Trade
    position: int
    n_settled: int
    intercept_bp: float
    slope_futures: float
    slope_payroll: float

    def signed_gross_bp(self) -> float:
        """Position times the long excess return, in bp of rate."""
        return self.position * self.trade.gross_bp

    def signed_net_bp(self, tick_mult: float = 1.0) -> float:
        """Signed excess return after the entry tick and the fee. One cost either way."""
        return self.signed_gross_bp() - (tick_mult * self.trade.tick_bp + FEE_BP_ZQ)


def _ols_rx(
    history: list[Trade], futures_pct: float, payroll_bp: float
) -> tuple[np.ndarray, float] | None:
    """OLS of settled gross excess returns on the futures rate and payroll growth."""
    y = np.array([row.gross_bp for row in history], dtype=np.float64)
    futures = np.array([row.futures_rate_pct for row in history], dtype=np.float64)
    growth = np.array([float(row.payroll_bp) for row in history], dtype=np.float64)
    design = np.column_stack([np.ones(y.size), futures, growth])
    coef, _resid, rank, _singular = np.linalg.lstsq(design, y, rcond=None)
    if int(rank) < 3:
        return None
    fitted = float(coef[0] + coef[1] * futures_pct + coef[2] * payroll_bp)
    return coef, fitted


def _settled(past: Trade, boundary: date, strict_before: bool) -> bool:
    """A past trade is usable only once its contract month has settled by the entry month."""
    if past.payroll_bp is None:
        return False
    if strict_before:
        return past.contract_month < boundary
    return past.contract_month <= boundary


def position_book(
    trades: list[Trade], strict_before: bool, *, book: str = "H2"
) -> tuple[list[Positioned], list[Exclusion]]:
    """H2 positions. No trade until 36 settled n=6 excess returns are in the regression."""
    ordered = sorted(trades, key=lambda row: row.contract_month)
    positioned: list[Positioned] = []
    excluded: list[Exclusion] = []
    for trade in ordered:
        label = trade.contract_month.strftime("%Y-%m")
        boundary = month_first(trade.entry_date.year, trade.entry_date.month)
        history = [past for past in ordered if _settled(past, boundary, strict_before)]
        if trade.payroll_bp is None:
            excluded.append(Exclusion(book, trade.horizon_n, label, "payroll_unavailable"))
            continue
        if len(history) < H2_MIN_SETTLED:
            excluded.append(Exclusion(book, trade.horizon_n, label, "fewer_than_36_settled_trades"))
            continue
        fitted = _ols_rx(history, trade.futures_rate_pct, float(trade.payroll_bp))
        if fitted is None:
            excluded.append(Exclusion(book, trade.horizon_n, label, "singular_design"))
            continue
        coef, yhat = fitted
        if yhat == 0.0:
            excluded.append(Exclusion(book, trade.horizon_n, label, "forecast_exactly_zero"))
            continue
        positioned.append(
            Positioned(
                trade=trade,
                position=1 if yhat > 0.0 else -1,
                n_settled=len(history),
                intercept_bp=float(coef[0]),
                slope_futures=float(coef[1]),
                slope_payroll=float(coef[2]),
            )
        )
    return positioned, excluded


def fit_through(trades: list[Trade], through: date) -> dict[str, float | int | str] | None:
    """OLS on every n=6 trade with contract month on or before ``through`` and a payroll print."""
    history = [
        row for row in trades if row.contract_month <= through and row.payroll_bp is not None
    ]
    if len(history) < H2_MIN_SETTLED:
        return None
    fitted = _ols_rx(
        history, float(history[-1].futures_rate_pct), float(history[-1].payroll_bp or 0.0)
    )
    if fitted is None:
        return None
    coef, _yhat = fitted
    return {
        "through_contract_month": through.strftime("%Y-%m"),
        "n_settled": len(history),
        "intercept_bp": float(coef[0]),
        "slope_futures_bp_per_pct": float(coef[1]),
        "slope_payroll_bp_per_bp": float(coef[2]),
    }


def expanding_side(values: list[float | None], *, below: bool) -> list[bool | None]:
    """Strictly below or above the median of earlier finite values. The point itself is excluded."""
    history: list[float] = []
    flags: list[bool | None] = []
    for value in values:
        if value is None or not history:
            flags.append(None)
        else:
            median = float(np.median(np.array(history, dtype=np.float64)))
            flags.append(value < median if below else value > median)
        if value is not None:
            history.append(value)
    return flags


def sr3_reference_quarter(expiration: date) -> tuple[date, date]:
    """Backward reference quarter ``[third Wednesday of M-3, third Wednesday of M)``."""
    end = third_wednesday(expiration.year, expiration.month)
    start_y, start_m = add_months(expiration.year, expiration.month, -3)
    return third_wednesday(start_y, start_m), end


def build_sr3_trades(
    frame: pd.DataFrame,
    sofr: pd.Series,
    quarters_ahead: int,
) -> tuple[list[Trade], list[Exclusion]]:
    """Validation SR3, entered at the month-end ``3k`` months before a quarterly expiration.

    The realized rate is compounded SOFR over the quarter that ends on the contract's third
    Wednesday. That identity matches the exchange's next-session mark within 0.005 bp.
    """
    anchors = session_anchors(list(frame["trade_date"]), "month_end")
    quotes = _quotes(frame)
    expirations = _expiration_months(frame)
    trades: list[Trade] = []
    excluded: list[Exclusion] = []
    months = [m for m in iter_months(VAL_START, VAL_END) if m.month in (3, 6, 9, 12)]
    for contract in months:
        label = contract.strftime("%Y-%m")
        expiration = expirations.get((contract.year, contract.month))
        entry_y, entry_m = add_months(contract.year, contract.month, -3 * quarters_ahead)
        entry = anchors.get((entry_y, entry_m))
        quote = None if entry is None or expiration is None else quotes.get((expiration, entry))
        if expiration is None or entry is None or quote is None:
            excluded.append(Exclusion("SR3", quarters_ahead, label, "no_entry_settlement"))
            continue
        start, end = sr3_reference_quarter(expiration)
        realized = compounded_sofr_pct(sofr, start, end)
        if realized is None:
            excluded.append(
                Exclusion("SR3", quarters_ahead, label, "reference_quarter_outside_extract")
            )
            continue
        price, tick = quote
        futures = 100.0 - price
        trades.append(
            Trade(
                entry_date=entry,
                contract_month=contract,
                horizon_n=quarters_ahead,
                gross_bp=(futures - realized) * 100.0,
                tick_bp=round(tick * 100.0, 6),
                futures_rate_pct=futures,
                f1_pct=None,
                payroll_bp=None,
                window="validation",
            )
        )
    return trades, excluded


def _net_array(
    trades: list[Trade], tick_mult: float = 1.0, fee_bp: float = FEE_BP_ZQ
) -> np.ndarray:
    """Net bp of rate for each trade, in the list order."""
    return np.array([row.net_bp(tick_mult, fee_bp) for row in trades], dtype=np.float64)


def _gross_array(trades: list[Trade]) -> np.ndarray:
    """Gross long excess return in bp of rate."""
    return np.array([row.gross_bp for row in trades], dtype=np.float64)


def by_year(trades: list[Trade], nets: np.ndarray, overlap_n: int) -> list[dict[str, float | int]]:
    """Headline by calendar year of the contract month."""
    rows: list[dict[str, float | int]] = []
    for year in sorted({row.contract_month.year for row in trades}):
        mask = np.array([row.contract_month.year == year for row in trades])
        part = nets[mask]
        t_stat, lag = nw_mean_t(part, overlap_n)
        rows.append(
            {
                "year": year,
                "n_trades": int(part.size),
                "mean_net_bp": float(np.mean(part)),
                "nw_t": t_stat,
                "nw_lag": lag,
                "hit_rate": float(np.mean(part > 0.0)),
            }
        )
    return rows


def zlb_split(
    trades: list[Trade], nets: np.ndarray, overlap_n: int
) -> dict[str, dict[str, float | int]]:
    """Front-month futures rate below 0.25 percent at entry, versus not."""
    out: dict[str, dict[str, float | int]] = {}
    f1 = np.array([math.nan if row.f1_pct is None else row.f1_pct for row in trades])
    groups = {"zlb": f1 < ZLB_PCT, "not_zlb": f1 >= ZLB_PCT}
    for name, mask in groups.items():
        part = nets[mask]
        t_stat, lag = (math.nan, 0) if part.size == 0 else nw_mean_t(part, overlap_n)
        out[name] = {
            "n_trades": int(part.size),
            "mean_net_bp": math.nan if part.size == 0 else float(np.mean(part)),
            "nw_t": t_stat,
            "nw_lag": lag,
        }
    out["f1_missing"] = {"n_trades": int(np.isnan(f1).sum())}
    return out


def _dev(trades: list[Trade]) -> list[Trade]:
    """Development-window trades, contract-month order."""
    return [row for row in trades if row.window == "development"]


def horizon_family(
    frame: pd.DataFrame,
    realized: dict[tuple[int, int], float],
    payroll: dict[tuple[int, int], float],
) -> tuple[
    list[dict[str, float | int | str]],
    list[dict[str, float | int | str | bool | None]],
    list[tuple[str, float, np.ndarray]],
    list[Exclusion],
]:
    """H1 at n = 1..12 on development. One-sided p-values enter the Holm family."""
    rows: list[dict[str, float | int | str]] = []
    variants: list[dict[str, float | int | str | bool | None]] = []
    trials: list[tuple[str, float, np.ndarray]] = []
    excluded_all: list[Exclusion] = []
    for horizon in range(1, 13):
        built, excluded = build_zq_trades(
            frame, realized, payroll, horizon=horizon, entry_rule="month_end", payroll_lag=1
        )
        book = _dev(built)
        excluded_all.extend(excluded)
        nets = _net_array(book)
        stats_row = headline(_gross_array(book), nets, horizon)
        p_value = one_sided_positive_p(float(stats_row["nw_t"]))
        rows.append(
            {
                "horizon_n": horizon,
                "cell": "strategy",
                "p_side": "one_sided_positive",
                "p_value": p_value,
                **stats_row,
            }
        )
        variants.append(
            {
                "name": f"H1_n{horizon}",
                "family": "pre_registered",
                "window": "development",
                "n_trades": int(nets.size),
                "mean_net_bp": float(np.mean(nets)),
                "sharpe_per_trade": per_trade_sharpe(nets),
                "in_deflated_sharpe": True,
            }
        )
        trials.append((f"H1_n{horizon}", per_trade_sharpe(nets), nets))
    return rows, variants, trials, excluded_all


def _ordered_flags(trades: list[Trade]) -> dict[str, dict[date, bool | None]]:
    """Conditioner flags keyed by contract month. Medians use strictly earlier entries."""
    sequence = sorted(trades, key=lambda row: row.entry_date)
    payroll = expanding_side([row.payroll_bp for row in sequence], below=True)
    high_rate = expanding_side([row.futures_rate_pct for row in sequence], below=False)
    f1_by_month = {(row.entry_date.year, row.entry_date.month): row.f1_pct for row in sequence}
    named: dict[str, list[bool | None]] = {
        "H-Z1": payroll,
        "H-Z2": high_rate,
        "H-Z3": [],
        "H-Z4": [],
        "H-Z5": [],
    }
    for row in sequence:
        front = row.f1_pct
        if front is None:
            named["H-Z3"].append(None)
            named["H-Z4"].append(None)
            named["H-Z5"].append(None)
            continue
        named["H-Z3"].append((row.futures_rate_pct - front) > 0.0)
        named["H-Z5"].append(front < ZLB_PCT)
        earlier = f1_by_month.get(add_months(row.entry_date.year, row.entry_date.month, -6))
        named["H-Z4"].append(None if earlier is None else front < earlier)
    return {
        name: {sequence[i].contract_month: flags[i] for i in range(len(sequence))}
        for name, flags in named.items()
    }


_CONDITIONERS = {
    "H-Z1": "payroll growth below the expanding median of earlier entries",
    "H-Z2": "f(6) above the expanding median of earlier entries",
    "H-Z3": "curve prices hikes: f(6) - f(1) > 0",
    "H-Z4": "easing: f(1) below its level six month-ends earlier",
    "H-Z5": "zero lower bound: f(1) < 0.25 percent",
}


def conditioner_tests(trades: list[Trade]) -> list[dict[str, float | int | str]]:
    """Development contrasts. Two-sided p-values. Undefined rows do not reject."""
    flags = _ordered_flags(trades)
    nets = {row.contract_month: row.net_bp() for row in trades}
    tests: list[dict[str, float | int | str]] = []
    dev = [row for row in trades if row.window == "development"]
    for name, definition in _CONDITIONERS.items():
        paired = [(row, flags[name][row.contract_month]) for row in dev]
        known = [(row, flag) for row, flag in paired if flag is not None]
        y = np.array([nets[row.contract_month] for row, _flag in known], dtype=np.float64)
        group = np.array([1.0 if flag else 0.0 for _row, flag in known], dtype=np.float64)
        diff, t_stat, lag = nw_contrast_t(y, group, PRIMARY_N)
        n_in = int(group.sum()) if group.size else 0
        tests.append(
            {
                "name": name,
                "definition": definition,
                "cell": "contrast",
                "p_side": "two_sided",
                "p_value": two_sided_p(t_stat),
                "n_in": n_in,
                "n_out": int(group.size - n_in),
                "n_undefined": len(dev) - len(known),
                "mean_in_bp": float(np.mean(y[group == 1.0])) if n_in else math.nan,
                "mean_out_bp": float(np.mean(y[group == 0.0])) if group.size - n_in else math.nan,
                "difference_bp": diff,
                "nw_t": t_stat,
                "nw_lag": lag,
            }
        )
    return tests


def _dsr_prob(sr: float, hurdle: float, n_obs: int, skew: float, kurt: float) -> float:
    """Bailey-Lopez de Prado probability that the Sharpe exceeds the selection hurdle."""
    inside = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * sr**2
    if inside <= 0.0 or n_obs < 4 or not math.isfinite(sr):
        return math.nan
    z_stat = (sr - hurdle) * math.sqrt(n_obs - 1) / math.sqrt(inside)
    return float(stats.norm.cdf(z_stat))


def deflated_sharpe_block(
    trials: list[tuple[str, float, np.ndarray]],
) -> dict[str, float | int | str | None]:
    """DSR of the best development Sharpe, using the cross-section of trial Sharpes.

    ``trials`` are (name, per-trade Sharpe, net bp). Overlapping trades make T too large
    relative to independent months, so this probability is optimistic on that axis.
    """
    usable = [(name, sr, nets) for name, sr, nets in trials if math.isfinite(sr) and nets.size >= 4]
    sharpes = np.array([sr for _name, sr, _nets in usable], dtype=np.float64)
    n_trials = int(sharpes.size)
    best_i = int(np.argmax(sharpes))
    best_name, best_sr, best_nets = usable[best_i]
    variance = float(np.var(sharpes, ddof=1))
    z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
    z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    weight = (1.0 - EULER) * z1 + EULER * z2
    sr0 = math.sqrt(max(variance, 0.0)) * weight
    n_obs = int(best_nets.size)
    sr0_null = math.sqrt(1.0 / (n_obs - 1)) * weight
    skew = float(stats.skew(best_nets, bias=False))
    kurt = float(stats.kurtosis(best_nets, fisher=False, bias=False))
    h1 = next((item for item in usable if item[0] == "H1_n6"), None)
    h1_dsr = math.nan
    if h1 is not None:
        h1_dsr = _dsr_prob(
            h1[1],
            sr0,
            int(h1[2].size),
            float(stats.skew(h1[2], bias=False)),
            float(stats.kurtosis(h1[2], fisher=False, bias=False)),
        )
    return {
        "best_variant": best_name,
        "best_sr_per_trade": best_sr,
        "sr0_cross_section": sr0,
        "dsr": _dsr_prob(best_sr, sr0, n_obs, skew, kurt),
        "variance_of_trial_sharpes": variance,
        "n_trials": n_trials,
        "n_obs_best": n_obs,
        "skew_best": skew,
        "kurtosis_pearson_best": kurt,
        "primary_h1_dsr": h1_dsr,
        "sr0_null_variance_on_best_T": sr0_null,
        "dsr_best_using_null_variance": _dsr_prob(best_sr, sr0_null, n_obs, skew, kurt),
    }


def _decisions(
    frame: pd.DataFrame,
    realized: dict[tuple[int, int], float],
    payroll: dict[tuple[int, int], float],
) -> dict[date, tuple[float, int | None]]:
    """Entry futures rate and H2 position keyed by the n=6 entry session."""
    trades, _excluded = build_zq_trades(
        frame, realized, payroll, horizon=PRIMARY_N, entry_rule="month_end", payroll_lag=1
    )
    positioned, _h2_excluded = position_book(trades, strict_before=False)
    positions = {row.trade.entry_date: row.position for row in positioned}
    return {
        row.entry_date: (row.futures_rate_pct, positions.get(row.entry_date))
        for row in trades
        if row.window in ("development", "validation")
    }


def causality_self_check(
    frame: pd.DataFrame,
    realized: dict[tuple[int, int], float],
    payroll: dict[tuple[int, int], float],
) -> dict[str, int | bool]:
    """Corrupt every settlement after each entry and require the decision to be unchanged."""
    baseline = _decisions(frame, realized, payroll)
    for entry, (rate, position) in baseline.items():
        corrupt = frame.copy()
        corrupt.loc[corrupt["trade_date"] > entry, "settle_px"] = -50.0
        rate_c, position_c = _decisions(corrupt, realized, payroll)[entry]
        if rate_c != rate or position_c != position:
            msg = f"lookahead at {entry.isoformat()}"
            raise RuntimeError(msg)
    return {"passed": True, "n_entries_tested": len(baseline)}


def _window_block(trades: list[Trade], overlap_n: int, tick_mult: float = 1.0) -> dict[str, object]:
    """Headline plus the year and zero-lower-bound splits for one window."""
    nets = _net_array(trades, tick_mult)
    block = headline(_gross_array(trades), nets, overlap_n)
    block["by_year"] = by_year(trades, nets, overlap_n)
    block["zlb"] = zlb_split(trades, nets, overlap_n)
    return block


def _h1_kill(dev_mean: float, dev_t: float, val_mean: float, hike_mean: float) -> dict[str, object]:
    """Pre-registered H1 rules. Holdout is absent from the extract."""
    dev_pass = dev_mean > 0.0 and math.isfinite(dev_t) and dev_t >= 1.0
    val_pass = val_mean > 0.0
    hike_pass = hike_mean > 0.0
    verdict = "pending_holdout" if dev_pass and val_pass and hike_pass else "reject"
    return {
        "development": {
            "pass": dev_pass,
            "mean_net_bp": dev_mean,
            "nw_t": dev_t,
            "rule": "reject if mean net <= 0 or NW t < 1",
        },
        "validation": {
            "pass": val_pass,
            "mean_net_bp": val_mean,
            "rule": "reject if mean net <= 0",
        },
        "outside_zlb_2016_2018": {
            "pass": hike_pass,
            "mean_net_bp": hike_mean,
            "rule": "reject if 2016-2018 contract-month mean net <= 0",
        },
        "holdout": {
            "status": "not_run",
            "reason": "settlements after 2022-12-30 are not in the extract; Claude runs it",
        },
        "verdict": verdict,
    }


def _public_ex(row: Exclusion) -> dict[str, object]:
    """One excluded contract month and the reason it was not traded."""
    return {
        "hypothesis": row.hypothesis,
        "horizon_n": row.horizon_n,
        "contract_month": row.contract_month,
        "reason": row.reason,
    }


def _public_h1(row: Trade) -> dict[str, object]:
    """Per-trade fields that are not settlement prices."""
    net = row.net_bp()
    return {
        "entry_date": row.entry_date.isoformat(),
        "contract_month": row.contract_month.strftime("%Y-%m"),
        "gross_bp": row.gross_bp,
        "cost_bp": row.gross_bp - net,
        "net_bp": net,
        "window": row.window,
    }


def _public_h2(row: Positioned) -> dict[str, object]:
    """Signed H2 returns, the position, and the settled-sample size. No prices."""
    net = row.signed_net_bp()
    gross = row.signed_gross_bp()
    return {
        "entry_date": row.trade.entry_date.isoformat(),
        "contract_month": row.trade.contract_month.strftime("%Y-%m"),
        "position": row.position,
        "gross_bp": gross,
        "cost_bp": gross - net,
        "net_bp": net,
        "window": row.trade.window,
        "n_settled": row.n_settled,
    }


def build_h1(
    frame: pd.DataFrame,
    realized: dict[tuple[int, int], float],
    payroll: dict[tuple[int, int], float],
    trades: list[Trade],
    excluded: list[Exclusion],
) -> tuple[
    dict[str, object], list[dict[str, object]], list[tuple[str, float, np.ndarray]], list[Exclusion]
]:
    """Primary H1 windows, the 17-test family, and the reported robustness slices."""
    dev = _dev(trades)
    val = [row for row in trades if row.window == "validation"]
    dev_block = _window_block(dev, PRIMARY_N)
    val_block = _window_block(val, PRIMARY_N)
    early = [row for row in dev if row.contract_month.year <= 2015]
    late = [row for row in dev if row.contract_month.year >= 2016]
    early_h = headline(_gross_array(early), _net_array(early), PRIMARY_N)
    late_h = headline(_gross_array(late), _net_array(late), PRIMARY_N)
    horizons, variants, trials, horizon_ex = horizon_family(frame, realized, payroll)
    tests = conditioner_tests(trades)
    combined: list[dict[str, object]] = [*horizons, *tests]
    for row, adj in zip(
        combined, holm_adjust([float(r["p_value"]) for r in combined]), strict=True
    ):
        row["holm_p"] = adj
    for test in tests:
        variants.append(
            {
                "name": str(test["name"]),
                "family": "pre_registered",
                "window": "development",
                "n_trades": int(test["n_in"]) + int(test["n_out"]),
                "mean_net_bp": float(test["difference_bp"]),
                "sharpe_per_trade": None,
                "in_deflated_sharpe": False,
            }
        )
    costly_dev = headline(_gross_array(dev), _net_array(dev, 1.5), PRIMARY_N)
    costly_val = headline(_gross_array(val), _net_array(val, 1.5), PRIMARY_N)
    day_trades, day_ex = build_zq_trades(
        frame,
        realized,
        payroll,
        horizon=PRIMARY_N,
        entry_rule="day_15",
        payroll_lag=1,
        book="H1_day15",
    )
    day_dev = _dev(day_trades)
    day_val = [row for row in day_trades if row.window == "validation"]
    day_nets = _net_array(day_dev)
    variants.extend(
        [
            {
                "name": "H1_cost_1_5_ticks",
                "family": "robustness",
                "window": "development",
                "n_trades": len(dev),
                "mean_net_bp": costly_dev["mean_net_bp"],
                "sharpe_per_trade": costly_dev["sharpe_per_trade"],
                "in_deflated_sharpe": False,
            },
            {
                "name": "H1_2010_2015",
                "family": "robustness",
                "window": "development",
                "n_trades": len(early),
                "mean_net_bp": early_h["mean_net_bp"],
                "sharpe_per_trade": early_h["sharpe_per_trade"],
                "in_deflated_sharpe": False,
            },
            {
                "name": "H1_2016_2018",
                "family": "robustness",
                "window": "development",
                "n_trades": len(late),
                "mean_net_bp": late_h["mean_net_bp"],
                "sharpe_per_trade": late_h["sharpe_per_trade"],
                "in_deflated_sharpe": False,
            },
            {
                "name": "H1_entry_day_15",
                "family": "robustness",
                "window": "development",
                "n_trades": len(day_dev),
                "mean_net_bp": float(np.mean(day_nets)) if day_nets.size else math.nan,
                "sharpe_per_trade": per_trade_sharpe(day_nets),
                "in_deflated_sharpe": True,
            },
        ]
    )
    trials.append(("H1_entry_day_15", per_trade_sharpe(day_nets), day_nets))
    h1: dict[str, object] = {
        "development": dev_block,
        "validation": val_block,
        "secondary": horizons,
        "conditioners": tests,
        "robustness": {
            "cost_1_5_ticks": {"development": costly_dev, "validation": costly_val},
            "contract_months_2010_2015": early_h,
            "contract_months_2016_2018": late_h,
            "entry_on_or_before_15th": {
                "development": headline(_gross_array(day_dev), day_nets, PRIMARY_N),
                "validation": headline(_gross_array(day_val), _net_array(day_val), PRIMARY_N),
            },
        },
        "kill_criteria": _h1_kill(
            float(dev_block["mean_net_bp"]),
            float(dev_block["nw_t"]),
            float(val_block["mean_net_bp"]),
            float(late_h["mean_net_bp"]),
        ),
        "trades": [
            _public_h1(row) for row in trades if row.window in ("development", "validation")
        ],
    }
    return h1, variants, trials, [*excluded, *horizon_ex, *day_ex]


def _h2_block(book: list[Positioned]) -> dict[str, object]:
    """Signed-return headline for one H2 window."""
    nets = np.array([row.signed_net_bp() for row in book], dtype=np.float64)
    gross = np.array([row.signed_gross_bp() for row in book], dtype=np.float64)
    block = headline(gross, nets, PRIMARY_N)
    block["n_long"] = sum(row.position > 0 for row in book)
    block["n_short"] = sum(row.position < 0 for row in book)
    block["by_year"] = by_year([row.trade for row in book], nets, PRIMARY_N)
    return block


def _h2_kill(dev_mean: float, val_mean: float, dev_t: float, val_t: float) -> dict[str, object]:
    """H2 rejects on a non-positive mean. A t-stat of 1 is only the holdout's validated bar."""
    dev_pass = dev_mean > 0.0
    val_pass = val_mean > 0.0
    return {
        "development": {
            "pass": dev_pass,
            "mean_net_bp": dev_mean,
            "nw_t": dev_t,
            "rule": "reject if mean net <= 0",
        },
        "validation": {
            "pass": val_pass,
            "mean_net_bp": val_mean,
            "nw_t": val_t,
            "rule": "reject if mean net <= 0",
        },
        "holdout": {
            "status": "not_run",
            "reason": "settlements after 2022-12-30 are not in the extract; Claude runs it",
        },
        "verdict": "pending_holdout" if dev_pass and val_pass else "reject",
    }


def _coef_view(row: Positioned) -> dict[str, object]:
    """Coefficients that set one trade's position."""
    return {
        "contract_month": row.trade.contract_month.strftime("%Y-%m"),
        "n_settled": row.n_settled,
        "intercept_bp": row.intercept_bp,
        "slope_futures_bp_per_pct": row.slope_futures,
        "slope_payroll_bp_per_bp": row.slope_payroll,
        "position": row.position,
    }


def build_h2(
    trades: list[Trade],
    frame: pd.DataFrame,
    realized: dict[tuple[int, int], float],
    payroll: dict[tuple[int, int], float],
) -> tuple[
    dict[str, object], list[dict[str, object]], list[tuple[str, float, np.ndarray]], list[Exclusion]
]:
    """Pre-registered H2, the two-month payroll lag, and the strict-settlement exploratory."""
    positioned, excluded = position_book(trades, False)
    dev = [row for row in positioned if row.trade.window == "development"]
    val = [row for row in positioned if row.trade.window == "validation"]
    dev_block = _h2_block(dev)
    val_block = _h2_block(val)
    dev_nets = np.array([row.signed_net_bp() for row in dev], dtype=np.float64)
    lag_trades, _lag_ex = build_zq_trades(
        frame,
        realized,
        payroll,
        horizon=PRIMARY_N,
        entry_rule="month_end",
        payroll_lag=2,
        book="H2_lag2",
    )
    lag_pos, lag_ex = position_book(lag_trades, False, book="H2_payroll_lag_2")
    lag_dev = [row for row in lag_pos if row.trade.window == "development"]
    lag_val = [row for row in lag_pos if row.trade.window == "validation"]
    strict_pos, strict_ex = position_book(trades, True, book="H2_strict_before")
    strict_dev = [row for row in strict_pos if row.trade.window == "development"]
    strict_val = [row for row in strict_pos if row.trade.window == "validation"]
    lag_nets = np.array([row.signed_net_bp() for row in lag_dev], dtype=np.float64)
    strict_nets = np.array([row.signed_net_bp() for row in strict_dev], dtype=np.float64)
    variants: list[dict[str, object]] = [
        {
            "name": "H2",
            "family": "pre_registered",
            "window": "development",
            "n_trades": len(dev),
            "mean_net_bp": dev_block["mean_net_bp"],
            "sharpe_per_trade": dev_block["sharpe_per_trade"],
            "in_deflated_sharpe": True,
        },
        {
            "name": "H2_payroll_lag_2",
            "family": "robustness",
            "window": "development",
            "n_trades": len(lag_dev),
            "mean_net_bp": float(np.mean(lag_nets)),
            "sharpe_per_trade": per_trade_sharpe(lag_nets),
            "in_deflated_sharpe": True,
        },
        {
            "name": "E1_h2_strict_before_entry_month",
            "family": "exploratory",
            "window": "development",
            "n_trades": len(strict_dev),
            "mean_net_bp": float(np.mean(strict_nets)),
            "sharpe_per_trade": per_trade_sharpe(strict_nets),
            "in_deflated_sharpe": True,
        },
    ]
    trials = [
        ("H2", per_trade_sharpe(dev_nets), dev_nets),
        ("H2_payroll_lag_2", per_trade_sharpe(lag_nets), lag_nets),
        ("E1_h2_strict_before_entry_month", per_trade_sharpe(strict_nets), strict_nets),
    ]
    h2: dict[str, object] = {
        "development": dev_block,
        "validation": val_block,
        "coefficients": {
            "development_last_trade": _coef_view(dev[-1]),
            "validation_last_trade": _coef_view(val[-1]),
            "end_of_development": fit_through(trades, date(2018, 12, 1)),
            "end_of_validation": fit_through(trades, date(2022, 12, 1)),
        },
        "robustness": {
            "payroll_lag_2": {"development": _h2_block(lag_dev), "validation": _h2_block(lag_val)},
        },
        "exploratory_strict_before_entry_month": {
            "development": _h2_block(strict_dev),
            "validation": _h2_block(strict_val),
            "note": "settled sample is contract month < entry month, not <= entry month",
        },
        "kill_criteria": _h2_kill(
            float(dev_block["mean_net_bp"]),
            float(val_block["mean_net_bp"]),
            float(dev_block["nw_t"]),
            float(val_block["nw_t"]),
        ),
        "trades": [_public_h2(row) for row in positioned],
    }
    return h2, variants, trials, [*excluded, *lag_ex, *strict_ex]


def build_sr3(
    frame: pd.DataFrame, sofr: pd.Series
) -> tuple[dict[str, object], list[dict[str, object]], list[Exclusion]]:
    """SR3 validation only. Quarters do not overlap, so the NW floor is zero."""
    cells: dict[str, object] = {}
    variants: list[dict[str, object]] = []
    excluded: list[Exclusion] = []
    for k in range(1, 5):
        built, excl = build_sr3_trades(frame, sofr, k)
        excluded.extend(excl)
        if not built:
            cells[f"k{k}"] = {"quarters_ahead": k, "n_trades": 0}
            continue
        nets = _net_array(built, fee_bp=FEE_BP_SR3)
        block = headline(_gross_array(built), nets, 1, annualization_months=3 * k)
        block["quarters_ahead"] = k
        block["fee_bp"] = FEE_BP_SR3
        cells[f"k{k}"] = block
        variants.append(
            {
                "name": f"SR3_k{k}",
                "family": "pre_registered",
                "window": "validation",
                "n_trades": len(built),
                "mean_net_bp": block["mean_net_bp"],
                "sharpe_per_trade": block["sharpe_per_trade"],
                "in_deflated_sharpe": False,
            }
        )
    cells["note"] = (
        "Entered at the SR3 month-end 3k months before a Mar/Jun/Sep/Dec expiration. "
        "Realized rate is compounded SOFR on the quarter ending that contract's third Wednesday. "
        "USD 25 per bp, so the USD 2.50 fee is 0.10 bp. Not in the development Sharpe family."
    )
    return cells, variants, excluded


def _clean(value: object) -> object:
    """JSON values. Non-finite floats become null. Floats are rounded to 10 decimals."""
    if isinstance(value, dict):
        return {str(key): _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        out = float(value)
        return None if not math.isfinite(out) else round(out, 10)
    if isinstance(value, date):
        value = value.isoformat()
    if value is None or isinstance(value, str):
        return value
    msg = f"cannot encode {type(value).__name__}"
    raise TypeError(msg)


def _final_gap(frame: pd.DataFrame, carry: dict[date, float], last: date) -> float:
    """Largest absolute gap, in bp, between the EFFR average and an exchange final."""
    gaps = [
        (
            realized_effr_pct(carry, last, row.expiration.year, row.expiration.month)
            - (100.0 - float(row.settle_px))
        )
        * 100.0
        for row in frame.loc[frame["is_final"]].itertuples(index=False)
        if realized_effr_pct(carry, last, row.expiration.year, row.expiration.month) is not None
    ]
    return max(abs(gap) for gap in gaps)


def _sr3_final_gap(frame: pd.DataFrame, sofr: pd.Series) -> tuple[float, int]:
    """Max gap, in bp, between compounded SOFR and a quarterly SR3 next-session mark."""
    gaps: list[float] = []
    for row in frame.loc[frame["is_final"]].itertuples(index=False):
        if row.expiration.month not in (3, 6, 9, 12):
            continue
        start, end = sr3_reference_quarter(row.expiration)
        realized = compounded_sofr_pct(sofr, start, end)
        if realized is None:
            continue
        exchange = 100.0 - float(row.settle_px)
        gaps.append((realized - exchange) * 100.0)
    if not gaps:
        return 0.0, 0
    return max(abs(gap) for gap in gaps), len(gaps)


def _write_figures(trades: list[Trade]) -> None:
    """Two figures: per-trade net bp, and each window's cumulative sum of those trades."""
    cache = HERE / "_mplconfig"
    cache.mkdir(exist_ok=True)
    os.environ["MPLCONFIGDIR"] = str(cache)
    from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: PLC0415
    from matplotlib.figure import Figure  # noqa: PLC0415

    dev = [row for row in trades if row.window == "development"]
    val = [row for row in trades if row.window == "validation"]
    fig = Figure(figsize=(10.0, 4.5))
    ax = fig.add_subplot(111)
    for book, color, label in ((dev, "#1f4e79", "development"), (val, "#b85c38", "validation")):
        ax.scatter(
            [row.contract_month for row in book],
            [row.net_bp() for row in book],
            s=14,
            c=color,
            label=label,
        )
    ax.axhline(0.0, color="black", linewidth=0.6)
    ax.set_title("H1, six months ahead: net excess return by contract month")
    ax.set_xlabel("Contract month")
    ax.set_ylabel("Net excess return (bp of rate)")
    ax.legend()
    fig.tight_layout()
    FigureCanvasAgg(fig).print_png(HERE / "excess_return_by_contract_month.png")
    fig2 = Figure(figsize=(10.0, 4.5))
    ax2 = fig2.add_subplot(111)
    for book, color, label in ((dev, "#1f4e79", "development"), (val, "#b85c38", "validation")):
        ax2.plot(
            [row.contract_month for row in book],
            np.cumsum([row.net_bp() for row in book]),
            color=color,
            label=label,
        )
    ax2.axhline(0.0, color="black", linewidth=0.6)
    ax2.set_title("H1 cumulative sum of per-trade net returns, each window from zero")
    ax2.set_xlabel("Contract month")
    ax2.set_ylabel("Cumulative net excess return (bp of rate)")
    ax2.legend()
    fig2.tight_layout()
    FigureCanvasAgg(fig2).print_png(HERE / "cumulative_net_pnl.png")
    shutil.rmtree(cache, ignore_errors=True)


def main() -> None:
    """Recompute ZQ-1, write results.json and the two figures, and print the verdicts."""
    zq, dropped = keep_longest_instrument(load_settle("ZQ"))
    carry, last = carried_rate(load_macro("effr"))
    gap = _final_gap(zq, carry, last)
    if gap > 0.05:
        msg = f"EFFR average misses an exchange final by {gap} bp"
        raise RuntimeError(msg)
    realized = {
        (year, month): rate
        for year, month in ((d.year, d.month) for d in iter_months(date(2010, 1, 1), VAL_END))
        if (rate := realized_effr_pct(carry, last, year, month)) is not None
    }
    payroll = {(d.year, d.month): float(v) for d, v in load_macro("payems").items()}
    trades, excluded = build_zq_trades(
        zq, realized, payroll, horizon=PRIMARY_N, entry_rule="month_end", payroll_lag=1
    )
    h1, variants, trials, excluded = build_h1(zq, realized, payroll, trades, excluded)
    h2, h2_variants, h2_trials, excluded = build_h2(trades, zq, realized, payroll)
    sr3_frame, sr3_dropped = keep_longest_instrument(load_settle("SR3"))
    sofr = load_macro("sofr")
    sr3_gap, sr3_gap_n = _sr3_final_gap(sr3_frame, sofr)
    sr3, sr3_variants, sr3_ex = build_sr3(sr3_frame, sofr)
    variants = [*variants, *h2_variants, *sr3_variants]
    check = causality_self_check(zq, realized, payroll)
    payload = {
        "signal": "ZQ-1",
        "researcher": "grok",
        "h1": h1,
        "h2": h2,
        "sr3_validation": sr3,
        "n_variants_evaluated": len(variants),
        "variants": variants,
        "excluded_trades": [_public_ex(row) for row in [*excluded, *sr3_ex]],
        "deflated_sharpe_best": deflated_sharpe_block([*trials, *h2_trials]),
        "self_check": check,
        "data_problems": {
            "dropped_instrument_ids": dropped,
            "sr3_dropped_instrument_ids": sr3_dropped,
            "effr_final_max_abs_bp": gap,
            "sr3_final_max_abs_bp": sr3_gap,
            "sr3_final_n": sr3_gap_n,
            "zq_extract_starts": "2010-06-07",
        },
    }
    h1["deflated_sharpe_best"] = payload["deflated_sharpe_best"]
    (HERE / "results.json").write_text(json.dumps(_clean(payload), indent=1) + "\n")
    _write_figures(trades)
    print("H1", h1["kill_criteria"]["verdict"], "H2", h2["kill_criteria"]["verdict"])
    print(
        "VARIANTS",
        len(variants),
        "SELF_CHECK",
        check["n_entries_tested"],
        "GAP",
        round(gap, 6),
        "SR3_GAP",
        round(sr3_gap, 6),
        sr3_gap_n,
    )
    for scratch in (HERE / "_probe.py", HERE / "_probe_sr3.py"):
        scratch.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
