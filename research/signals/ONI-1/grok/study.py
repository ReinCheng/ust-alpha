"""ONI-1 round 1: extreme afternoon strip imbalance and the ZN overnight reversal.

The pre-registration is ``research/signals/ONI-1/README.md``. This script reads the ONI-1
extract only, scores development and validation, and does not touch the holdout. A decision
uses flow minutes that have ended by 16:00 ET and earlier sessions only. The overnight
return uses one front contract and does not cross the 17:00-18:00 break or a roll.

Yield bp of a long is ``1e4 * (exit - entry) / entry / 6.3``. Desk results are at USD 3k
DV01 per order only.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew

from ustalpha.eval.desk_cost import load as load_desk_cost
from ustalpha.studies import oni1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
RUN_ID = "grok-r1-20261205"

DURATION_ZN = 6.3
POINT_USD_ZN = 1_000.0
THRESHOLD = 1.28
MIN_HISTORY = 250
DECISION_K = 3.0
FEE_USD = 2.50
ANNUALIZER = 252
ROOTS = ("ZT", "ZF", "ZN", "ZB", "UB")
DV01_CONTRACT = {"ZT": 40.0, "ZF": 48.0, "ZN": 70.0, "ZB": 150.0, "UB": 230.0}
DEV_START, DEV_END = date(2010, 6, 7), date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2022, 12, 31)

ENTRY_LO, ENTRY_HI = 18 * 60 + 30, 18 * 60 + 45
EXIT_LO, EXIT_HI = 2 * 60 + 44, 2 * 60 + 59
LONDON_LO, LONDON_HI = 2 * 60, 2 * 60 + 15
MORNING_LO, MORNING_HI = 7 * 60 + 44, 7 * 60 + 59
AFTER_LO, AFTER_HI = 13 * 60, 13 * 60 + 15
AFTER_END_LO, AFTER_END_HI = 15 * 60 + 44, 15 * 60 + 59
FLOW_LO, FLOW_HI = 13 * 60, 15 * 60 + 59
SETTLE_LO, SETTLE_HI = 14 * 60, 14 * 60 + 59


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleSpec:
    """One evaluated candidate. Entry and exit clocks are New York minutes."""

    candidate_id: str
    mode: str
    entry_lo: int
    entry_hi: int
    exit_lo: int
    exit_hi: int
    evening_entry: bool
    source: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Scored:
    """A rule's book, in memory. Prices are not stored here."""

    candidate_id: str
    daily: pd.DataFrame
    trades: pd.DataFrame
    exclusions: dict[str, int]
    development: dict[str, object]
    validation: dict[str, object]


def _sha256(path: Path) -> str:
    """Hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dates(values: pd.Series) -> pd.Series:
    """Calendar dates, preserving the index."""
    return pd.to_datetime(values).dt.date


def _date_index(index: pd.Index) -> pd.Index:
    """Python dates. An empty index stays empty so a RangeIndex is not parsed as time."""
    if len(index) == 0:
        return pd.Index([])
    converted = pd.to_datetime(pd.Series(index.to_list()))
    return pd.Index(converted.dt.date.tolist())


def _dated_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Copy with a calendar-date index. Group-by can upcast dates to timestamps."""
    if frame.empty:
        return frame.copy()
    out = frame.copy()
    out.index = _date_index(out.index)
    return out


def _ny_parts(ts: pd.Series) -> tuple[pd.Series, pd.Series]:
    """New York minute-of-day and calendar date for UTC timestamps."""
    local = ts.dt.tz_convert(NY)
    minute = local.dt.hour * 60 + local.dt.minute
    return minute, local.dt.date


def in_minutes(minute: np.ndarray, lo: int, hi: int) -> np.ndarray:
    """True when a bar start falls in ``[lo, hi]`` minutes from midnight."""
    return (minute >= lo) & (minute <= hi)


def long_yield_bp(entry: np.ndarray, exit_: np.ndarray) -> np.ndarray:
    """Yield bp earned by a long ZN. Positive when the futures price rises.

    Missing or non-positive entry prices stay NaN. Only a fill, after the decision,
    calls this.
    """
    out = np.full(np.shape(entry), np.nan, dtype=np.float64)
    ok = (entry > 0.0) & np.isfinite(entry) & np.isfinite(exit_)
    out[ok] = 1e4 * (exit_[ok] - entry[ok]) / entry[ok] / DURATION_ZN
    return out


def dv01_usd(price: np.ndarray) -> np.ndarray:
    """USD per yield bp of one ZN at ``price``, from duration 6.3.

    One basis point is ``6.3 * price * 1e-4`` points, and one point is USD 1,000.
    """
    return DURATION_ZN * price * POINT_USD_ZN * 1e-4


def nw_lag(n_obs: int) -> int:
    """Newey-West lag ``max(floor(4 (T/100)^(2/9)), 2)``."""
    if n_obs <= 1:
        return 2
    raw = math.floor(4.0 * (n_obs / 100.0) ** (2.0 / 9.0))
    return max(raw, 2)


def nw_t(values: np.ndarray) -> float:
    """Newey-West t of the mean, Bartlett kernel. NaN under 10 points or zero variance.

    The variance divisor is T, as in ``ustalpha.eval.desk_cost.nw_t``. The lag adds the
    pre-registered floor of 2.
    """
    series = np.asarray(values, dtype=np.float64)
    series = series[np.isfinite(series)]
    n_obs = len(series)
    if n_obs < 10:
        return math.nan
    centered = series - series.mean()
    variance = float(centered @ centered) / n_obs
    for lag_k in range(1, nw_lag(n_obs) + 1):
        weight = 1.0 - lag_k / (nw_lag(n_obs) + 1.0)
        variance += 2.0 * weight * float(centered[lag_k:] @ centered[:-lag_k]) / n_obs
    if variance <= 0.0:
        return math.nan
    return float(series.mean() / math.sqrt(variance / n_obs))


def expanding_z(rsv: pd.Series) -> pd.Series:
    """``RSV / sample sd of strictly earlier RSV``. NaN until 250 earlier values."""
    ordered = rsv.sort_index()
    if not ordered.index.is_unique:
        msg = "RSV index has duplicate sessions"
        raise RuntimeError(msg)
    values = ordered.to_numpy(dtype=np.float64)
    if not np.isfinite(values).all():
        msg = "RSV contains a non-finite value"
        raise RuntimeError(msg)
    n_obs = len(values)
    count = np.arange(n_obs, dtype=np.float64)
    sum_prior = np.concatenate([np.zeros(1), np.cumsum(values)[:-1]])
    sumsq_prior = np.concatenate([np.zeros(1), np.cumsum(values * values)[:-1]])
    variance = np.full(n_obs, np.nan)
    usable = count >= 2
    ss = sumsq_prior[usable] - (sum_prior[usable] ** 2) / count[usable]
    variance[usable] = ss / (count[usable] - 1.0)
    sd = np.sqrt(np.maximum(variance, 0.0))
    z = np.full(n_obs, np.nan)
    ok = (count >= MIN_HISTORY) & (sd > 0.0)
    z[ok] = values[ok] / sd[ok]
    return pd.Series(z, index=ordered.index, name="z")


def position_weight(z: np.ndarray, mode: str) -> np.ndarray:
    """Position in units of USD 3k DV01. Positive is long ZN."""
    if mode == "threshold":
        weight = np.zeros(len(z), dtype=np.float64)
        take = np.isfinite(z) & (np.abs(z) >= THRESHOLD)
        weight[take] = -np.sign(z[take])
        return weight
    if mode == "long_only":
        weight = np.zeros(len(z), dtype=np.float64)
        take = np.isfinite(z) & (z <= -THRESHOLD)
        weight[take] = 1.0
        return weight
    if mode == "continuous":
        return np.clip(-z / 2.0, -1.0, 1.0)
    if mode == "always_long":
        return np.ones(len(z), dtype=np.float64)
    msg = f"unknown position mode {mode}"
    raise ValueError(msg)


def holm(p_values: list[float]) -> list[float]:
    """Holm adjusted p-values, in the input order."""
    order = sorted(range(len(p_values)), key=lambda i: p_values[i])
    adjusted = [1.0] * len(p_values)
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def one_sided_p(t_stat: float) -> float:
    """Normal one-sided p for the alternative that the mean is positive."""
    if not math.isfinite(t_stat):
        return math.nan
    return float(norm.sf(t_stat))


def _sharpe_annual(daily: np.ndarray) -> float:
    """``sqrt(252)`` times the per-session Sharpe of a daily net series."""
    per_session = _sharpe_per_session(daily)
    if not math.isfinite(per_session):
        return math.nan
    return per_session * math.sqrt(ANNUALIZER)


def _sharpe_per_session(daily: np.ndarray) -> float:
    """Sharpe of one session, not annualised. Input to the deflated Sharpe."""
    if len(daily) < 2:
        return math.nan
    sd = float(np.std(daily, ddof=1))
    if not sd > 0.0:
        return math.nan
    return float(np.mean(daily) / sd)


def deflated_sharpe(sharpes: list[float], chosen: float, daily: np.ndarray) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) probability that ``chosen`` beats the null of N trials.

    ``sharpes`` are the per-session Sharpes on the development sample. Skew and kurtosis
    are taken from ``daily``.
    """
    clean = np.asarray([item for item in sharpes if math.isfinite(item)], dtype=np.float64)
    n_trials = len(clean)
    n_obs = len(daily)
    blank = {"n_trials": float(n_trials), "dsr": math.nan}
    if n_trials < 2 or n_obs < 10 or not math.isfinite(chosen):
        return blank
    variance = float(np.var(clean, ddof=1))
    euler = 0.5772156649015329
    sr0 = math.sqrt(max(variance, 0.0)) * (
        (1.0 - euler) * float(norm.ppf(1.0 - 1.0 / n_trials))
        + euler * float(norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
    )
    excess = float(kurtosis(daily, fisher=True, bias=False))
    skewness = float(skew(daily, bias=False))
    se_sq = (1.0 - skewness * chosen + (excess + 2.0) / 4.0 * chosen**2) / (n_obs - 1)
    if se_sq <= 0.0:
        return {"n_trials": float(n_trials), "sr0": sr0, "dsr": math.nan}
    return {
        "n_trials": float(n_trials),
        "sr_per_session": chosen,
        "sr0": sr0,
        "variance_of_trial_sharpes": variance,
        "dsr": float(norm.cdf((chosen - sr0) / math.sqrt(se_sq))),
    }


def _load_sessions() -> pd.DataFrame:
    """CME sessions. A session whose last bar starts before 16:00 ET is a half-day."""
    raw = oni1.sessions()
    last_hour = pd.to_datetime(raw["last_bar_ny"]).dt.hour.to_numpy()
    days = _dates(raw["session_date"])
    out = pd.DataFrame(
        {
            "session_date": days,
            "half_day": last_hour < 16,
            "weekday": pd.to_datetime(days).dt.day_of_week.to_numpy(),
        }
    )
    out = out.sort_values("session_date").reset_index(drop=True)
    if not out["session_date"].is_unique:
        msg = "duplicate CME session dates"
        raise RuntimeError(msg)
    return out


def _prepare_flow(root: str) -> tuple[pd.DataFrame, int]:
    """Afternoon flow rows for one root, and the latest New York minute in the extract.

    The returned frame contains only bar starts in 13:00-15:59 ET. A row at 16:00 or
    later cannot enter an imbalance.
    """
    flow = oni1.tickflow_1m(root)
    minute, _ = _ny_parts(flow["ts"])
    extract_max = int(minute.max())
    keep = in_minutes(minute.to_numpy(), FLOW_LO, FLOW_HI)
    frame = pd.DataFrame(
        {
            "session_date": _dates(flow.loc[keep, "session_date"]).to_numpy(),
            "instrument_id": flow.loc[keep, "instrument_id"].to_numpy(),
            "symbol": flow.loc[keep, "symbol"].to_numpy(),
            "minute": minute.loc[keep].to_numpy(),
            "buy": flow.loc[keep, "buy_volume"].to_numpy(dtype=np.float64),
            "sell": flow.loc[keep, "sell_volume"].to_numpy(dtype=np.float64),
            "unsigned": flow.loc[keep, "unsigned_volume"].to_numpy(dtype=np.float64),
        }
    )
    key = ["session_date", "instrument_id", "symbol", "minute"]
    duplicated = int(frame.duplicated(key).sum())
    if duplicated:
        msg = f"{root} has {duplicated} duplicate contract-minutes in the afternoon window"
        raise RuntimeError(msg)
    return frame, extract_max


def _aggregate(frame: pd.DataFrame, lo: int, hi: int) -> pd.DataFrame:
    """DV01 inputs by session for bar starts in ``[lo, hi]``."""
    part = frame.loc[in_minutes(frame["minute"].to_numpy(), lo, hi)]
    if part.empty:
        return pd.DataFrame(columns=["buy", "sell", "unsigned", "n_minutes", "max_minute"])
    grouped = part.groupby("session_date", sort=True)
    sums = grouped[["buy", "sell", "unsigned"]].sum()
    return sums.assign(n_minutes=grouped["minute"].nunique(), max_minute=grouped["minute"].max())


def _rsv(sums: dict[str, pd.DataFrame], roots: tuple[str, ...], half_days: set[date]) -> pd.Series:
    """DV01-weighted ``(buy - sell) / (buy + sell)``. Half-days are left undefined."""
    dated = {root: _dated_frame(sums[root]) for root in roots}
    index = dated[roots[0]].index
    for root in roots[1:]:
        index = index.union(dated[root].index)
    index = _date_index(index)
    if not index.is_unique:
        msg = "RSV session index is not unique"
        raise RuntimeError(msg)
    signed = np.zeros(len(index), dtype=np.float64)
    gross = np.zeros(len(index), dtype=np.float64)
    for root in roots:
        weight = DV01_CONTRACT[root]
        aligned = dated[root].reindex(index)
        buy = aligned["buy"].fillna(0.0).to_numpy(dtype=np.float64)
        sell = aligned["sell"].fillna(0.0).to_numpy(dtype=np.float64)
        signed += weight * (buy - sell)
        gross += weight * (buy + sell)
    values = np.full(len(index), np.nan)
    ok = gross > 0.0
    values[ok] = signed[ok] / gross[ok]
    series = pd.Series(values, index=index, name="rsv")
    keep = [day for day in series.index if day not in half_days and np.isfinite(series.loc[day])]
    return series.loc[keep].sort_index()


def _front_clocks() -> pd.DataFrame:
    """ZN front bars on the clocks the rules read."""
    bars = oni1.bars_1m("ZN")
    minute, calendar = _ny_parts(bars["ts"])
    needed = (
        minute.between(ENTRY_LO, ENTRY_HI)
        | minute.between(LONDON_LO, EXIT_HI)
        | minute.between(MORNING_LO, MORNING_HI)
        | minute.between(AFTER_LO, AFTER_HI)
        | minute.between(AFTER_END_LO, AFTER_END_HI)
    )
    keep = bars["is_front"].to_numpy() & needed.to_numpy()
    out = pd.DataFrame(
        {
            "session_date": _dates(bars.loc[keep, "session_date"]).to_numpy(),
            "minute": minute.loc[keep].to_numpy(),
            "instrument_id": bars.loc[keep, "instrument_id"].to_numpy(),
            "symbol": bars.loc[keep, "symbol"].to_numpy(),
            "open": bars.loc[keep, "open"].to_numpy(dtype=np.float64),
            "close": bars.loc[keep, "close"].to_numpy(dtype=np.float64),
            "calendar_date": calendar.loc[keep].to_numpy(),
        }
    )
    out = out.sort_values(["session_date", "minute", "instrument_id"]).reset_index(drop=True)
    duplicated = int(out.duplicated(["session_date", "minute"]).sum())
    if duplicated:
        msg = f"{duplicated} duplicate ZN front minutes on a study clock"
        raise RuntimeError(msg)
    return out


def _pick(bars: pd.DataFrame, lo: int, hi: int, *, last: bool) -> pd.DataFrame:
    """Earliest or latest front bar with minute in ``[lo, hi]``."""
    window = bars.loc[in_minutes(bars["minute"].to_numpy(), lo, hi)]
    if window.empty:
        return window.copy()
    picker = "max" if last else "min"
    chosen = window.groupby("session_date", sort=False)["minute"].transform(picker)
    return window.loc[window["minute"].eq(chosen)].reset_index(drop=True)


def _tick_table() -> pd.DataFrame:
    """Definitions for a tick lookup by instrument id, symbol and date."""
    columns = ["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"]
    raw = pd.read_parquet(oni1.study_dir() / "instruments.parquet", columns=columns)
    return raw.rename(columns={"raw_symbol": "symbol", "min_price_increment": "tick"})


def _attach_ticks(trades: pd.DataFrame, definitions: pd.DataFrame) -> pd.DataFrame:
    """One tick per trade. Fails closed when id, symbol and date do not agree on one tick."""
    if trades.empty:
        return trades.assign(tick=pd.Series(dtype=np.float64))
    merged = trades.merge(definitions, on=["instrument_id", "symbol"], how="left")
    hold = pd.to_datetime(merged["hold_date"])
    inside = hold.ge(pd.to_datetime(merged["first_seen"])) & hold.le(
        pd.to_datetime(merged["last_seen"])
    )
    matched = merged.loc[inside.fillna(False).to_numpy(), ["signal_date", "tick"]]
    counts = matched.groupby("signal_date")["tick"].nunique()
    covered = set(matched["signal_date"]) == set(trades["signal_date"])
    if not covered or bool((counts != 1).any()):
        msg = "tick lookup did not return one tick per trade"
        raise RuntimeError(msg)
    one = matched.drop_duplicates("signal_date")
    return trades.merge(one, on="signal_date", how="left")


def _stress_bp(entry: np.ndarray, tick: np.ndarray, weight: np.ndarray) -> np.ndarray:
    """One tick plus USD 2.50 a contract, in book yield bp, scaled by absolute weight.

    The tick and the contract DV01 both use the entry price. This is the stress cost,
    used instead of the desk cost.
    """
    tick_bp = 1e4 * tick / (entry * DURATION_ZN)
    fee_bp = FEE_USD / dv01_usd(entry)
    return np.abs(weight) * (tick_bp + fee_bp)


def _order_cost_bp() -> float:
    """Desk yield-bp cost of one USD 3k DV01 ZN order. Parameters are not returned."""
    model = load_desk_cost(oni1.study_dir() / "desk_cost.toml")["ZN"]
    return float(model.order_cost_bp(DECISION_K))


def _decisions(
    sessions: pd.DataFrame,
    rsv: pd.Series,
    z: pd.Series,
    *,
    mode: str,
    drop_half_days: bool,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Intended position on every session. The position does not read a price."""
    base = sessions.copy()
    days = base["session_date"].tolist()
    # The session after the extract's last date is the holdout. A sentinel hold date
    # matches no bar, so that decision stays in the book as a flat or a listed no-trade.
    base["hold_date"] = [*days[1:], date(1900, 1, 1)]
    base["rsv"] = rsv.reindex(base["session_date"]).to_numpy()
    base["z"] = z.reindex(base["session_date"]).to_numpy()
    reason = np.array(["scored"] * len(base), dtype=object)
    if drop_half_days:
        reason[base["half_day"].to_numpy()] = "half_day"
    no_input = base["rsv"].isna().to_numpy() & (reason == "scored")
    reason[no_input] = "no_input"
    burn = base["z"].isna().to_numpy() & base["rsv"].notna().to_numpy() & (reason == "scored")
    reason[burn] = "burn_in"
    exclusions = {name: int((reason == name).sum()) for name in ("half_day", "no_input", "burn_in")}
    scored = base.loc[reason == "scored"].copy()
    scored["weight"] = position_weight(scored["z"].to_numpy(dtype=np.float64), mode)
    keep = ["session_date", "hold_date", "z", "rsv", "weight"]
    return scored[keep].rename(columns={"session_date": "signal_date"}), exclusions


def _assert_fill_clock(trades: pd.DataFrame, *, evening_entry: bool) -> None:
    """One contract, one session, and no path across the 17:00-18:00 break."""
    if trades.empty:
        return
    if not bool(trades["entry_id"].eq(trades["exit_id"]).all()):
        msg = "a return spans two contracts"
        raise RuntimeError(msg)
    hold = pd.to_datetime(trades["hold_date"]).dt.date
    entry_day = pd.to_datetime(trades["entry_calendar"]).dt.date
    exit_day = pd.to_datetime(trades["exit_calendar"]).dt.date
    if evening_entry:
        expected = hold.map(lambda day: day - timedelta(days=1))
        clock = trades["entry_minute"].between(ENTRY_LO, ENTRY_HI)
    else:
        expected = hold
        clock = trades["entry_minute"].between(LONDON_LO, LONDON_HI)
    exit_clock = trades["exit_minute"].between(EXIT_LO, MORNING_HI)
    aligned = entry_day.eq(expected) & exit_day.eq(hold) & clock & exit_clock
    if not bool(aligned.all()):
        bad = trades.loc[~aligned.to_numpy(), ["signal_date", "hold_date", "entry_calendar"]]
        shown = bad.head(3).astype(str).to_dict("records")
        msg = f"a fill is not inside its holding session's overnight leg: {shown}"
        raise RuntimeError(msg)


def _book(
    signal: pd.DataFrame,
    entry: pd.DataFrame,
    exit_: pd.DataFrame,
    *,
    order_cost: float,
    definitions: pd.DataFrame,
    evening_entry: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join a decision to one contract. A missing bar is a listed zero, not a silent drop."""
    entry_cols = entry.rename(
        columns={
            "session_date": "hold_date",
            "open": "entry_open",
            "minute": "entry_minute",
            "instrument_id": "entry_id",
            "symbol": "entry_symbol",
            "calendar_date": "entry_calendar",
        }
    )
    exit_cols = exit_.rename(
        columns={
            "session_date": "hold_date",
            "open": "exit_open",
            "close": "exit_close",
            "minute": "exit_minute",
            "instrument_id": "exit_id",
            "symbol": "exit_symbol",
            "calendar_date": "exit_calendar",
        }
    )
    joined = signal.merge(
        entry_cols[
            [
                "hold_date",
                "entry_open",
                "entry_minute",
                "entry_id",
                "entry_symbol",
                "entry_calendar",
            ]
        ],
        on="hold_date",
        how="left",
    )
    exit_keep = [
        "hold_date",
        "exit_open",
        "exit_close",
        "exit_minute",
        "exit_id",
        "exit_symbol",
        "exit_calendar",
    ]
    joined = joined.merge(exit_cols[exit_keep], on="hold_date", how="left")
    same_id = joined["entry_id"].eq(joined["exit_id"])
    same_symbol = joined["entry_symbol"].eq(joined["exit_symbol"])
    same = same_id & same_symbol
    entry_px = joined["entry_open"].to_numpy(dtype=np.float64)
    exit_px = joined["exit_close"].to_numpy(dtype=np.float64)
    finite = np.isfinite(entry_px) & np.isfinite(exit_px) & (entry_px > 0.0)
    wanted = joined["weight"].to_numpy(dtype=np.float64)
    filled = (np.abs(wanted) > 0.0) & same.to_numpy() & finite
    long_bp = long_yield_bp(entry_px, exit_px)
    gross = np.zeros(len(joined), dtype=np.float64)
    desk = np.zeros(len(joined), dtype=np.float64)
    gross[filled] = wanted[filled] * long_bp[filled]
    desk[filled] = 2.0 * np.abs(wanted[filled]) * order_cost
    status = np.array(["flat"] * len(joined), dtype=object)
    status[filled] = "trade"
    status[(np.abs(wanted) > 0.0) & ~filled] = "no_bar"
    held = wanted.copy()
    held[~filled] = 0.0
    trades = joined.loc[filled].copy()
    trades["gross_bp"] = gross[filled]
    trades["weight"] = wanted[filled]
    trades["instrument_id"] = trades["entry_id"].to_numpy()
    trades["symbol"] = trades["entry_symbol"].to_numpy()
    trades = _attach_ticks(trades, definitions)
    stress = _stress_bp(
        trades["entry_open"].to_numpy(dtype=np.float64),
        trades["tick"].to_numpy(dtype=np.float64),
        trades["weight"].to_numpy(dtype=np.float64),
    )
    trades["stress_bp"] = stress
    trades["net_bp"] = trades["gross_bp"].to_numpy() - desk[filled]
    trades["stress_net_bp"] = trades["gross_bp"].to_numpy() - stress
    _assert_fill_clock(trades, evening_entry=evening_entry)
    daily = pd.DataFrame(
        {
            "signal_date": joined["signal_date"].to_numpy(),
            "z": joined["z"].to_numpy(dtype=np.float64),
            "rsv": joined["rsv"].to_numpy(dtype=np.float64),
            "weight": held,
            "status": status,
            "gross_bp": gross,
            "net_bp": gross - desk,
            "stress_net_bp": np.zeros(len(joined), dtype=np.float64),
        }
    )
    if len(trades):
        stress_map = trades.set_index("signal_date")["stress_net_bp"]
        daily["stress_net_bp"] = daily["signal_date"].map(stress_map).fillna(0.0).to_numpy()
    return daily, trades


def _partition(n_sessions: int, daily: pd.DataFrame, exclusions: dict[str, int]) -> None:
    """Every session is scored or named. A silent drop fails the run."""
    listed = sum(exclusions.values())
    if n_sessions != len(daily) + listed:
        msg = f"sessions {n_sessions} != scored {len(daily)} + excluded {listed}"
        raise RuntimeError(msg)


def _between(frame: pd.DataFrame, column: str, start: date, end: date) -> pd.DataFrame:
    """Rows with ``column`` inside the inclusive date range."""
    if frame.empty:
        return frame.copy()
    values = frame[column]
    mask = values.map(lambda day: start <= day <= end)
    return frame.loc[mask.to_numpy()].copy()


def _side_block(trades: pd.DataFrame, *, long: bool) -> dict[str, float | int | None]:
    """Per-trade stats for one sign."""
    if trades.empty:
        chosen = trades
    else:
        sign = trades["weight"] > 0 if long else trades["weight"] < 0
        chosen = trades.loc[sign.to_numpy()]
    if chosen.empty:
        return {"n": 0, "mean_net_bp": None, "mean_gross_bp": None, "hit_rate": None}
    net = chosen["net_bp"].to_numpy(dtype=np.float64)
    return {
        "n": len(chosen),
        "mean_net_bp": float(np.mean(net)),
        "mean_gross_bp": float(np.mean(chosen["gross_bp"])),
        "mean_stress_net_bp": float(np.mean(chosen["stress_net_bp"])),
        "hit_rate": float(np.mean(net > 0.0)),
    }


def _loo_t(daily: pd.DataFrame) -> dict[str, float | str | None]:
    """Range of the daily Newey-West t when each signal year is removed."""
    years = pd.to_datetime(daily["signal_date"]).dt.year.to_numpy()
    nets = daily["net_bp"].to_numpy(dtype=np.float64)
    found: list[tuple[int, float]] = []
    for year in sorted(set(years.tolist())):
        t_stat = nw_t(nets[years != year])
        if math.isfinite(t_stat):
            found.append((int(year), t_stat))
    if not found:
        return {"min": None, "max": None, "year_at_min": None, "year_at_max": None}
    low = min(found, key=lambda item: item[1])
    high = max(found, key=lambda item: item[1])
    return {"min": low[1], "max": high[1], "year_at_min": str(low[0]), "year_at_max": str(high[0])}


def _by_year(daily: pd.DataFrame, trades: pd.DataFrame) -> list[dict[str, object]]:
    """Per signal year. The session mean includes flat sessions."""
    years = pd.to_datetime(daily["signal_date"]).dt.year
    rows: list[dict[str, object]] = []
    for year, part in daily.groupby(years, sort=True):
        if trades.empty:
            year_trades = trades
        else:
            trade_years = pd.to_datetime(trades["signal_date"]).dt.year
            year_trades = trades.loc[trade_years.eq(int(year)).to_numpy()]
        trade_net = year_trades["net_bp"].to_numpy(dtype=np.float64)
        net = part["net_bp"].to_numpy(dtype=np.float64)
        rows.append(
            {
                "year": str(int(year)),
                "n_sessions": len(part),
                "n_trades": len(year_trades),
                "mean_net_per_trade_bp": float(np.mean(trade_net)) if len(trade_net) else None,
                "mean_net_per_session_bp": float(np.mean(net)),
                "nw_t": nw_t(net),
                "sharpe_annual": _sharpe_annual(net),
                "share_long": (
                    float(np.mean(year_trades["weight"] > 0)) if len(year_trades) else None
                ),
            }
        )
    return rows


def _concentration(trades: pd.DataFrame) -> dict[str, float | str | None]:
    """Best and worst trade, and the mean of the remaining trades."""
    empty: dict[str, float | str | None] = {
        "best_bp": None,
        "worst_bp": None,
        "best_date": None,
        "worst_date": None,
        "mean_without_best_bp": None,
        "mean_without_worst_bp": None,
    }
    if trades.empty:
        return empty
    net = trades["net_bp"].to_numpy(dtype=np.float64)
    dates = trades["signal_date"].astype(str).to_numpy()
    best_i = int(np.argmax(net))
    worst_i = int(np.argmin(net))
    rest_best = float(np.mean(np.delete(net, best_i))) if len(net) > 1 else math.nan
    rest_worst = float(np.mean(np.delete(net, worst_i))) if len(net) > 1 else math.nan
    return {
        "best_bp": float(net[best_i]),
        "worst_bp": float(net[worst_i]),
        "best_date": str(dates[best_i]),
        "worst_date": str(dates[worst_i]),
        "mean_without_best_bp": rest_best,
        "mean_without_worst_bp": rest_worst,
    }


def window_report(daily: pd.DataFrame, trades: pd.DataFrame) -> dict[str, object]:
    """Headline numbers for one window. Flat scored sessions stay in the daily series."""
    net_d = daily["net_bp"].to_numpy(dtype=np.float64)
    stress_d = daily["stress_net_bp"].to_numpy(dtype=np.float64)
    if len(trades):
        net_t = trades["net_bp"].to_numpy(dtype=np.float64)
        mean_gross = float(np.mean(trades["gross_bp"]))
        mean_net = float(np.mean(net_t))
        mean_stress = float(np.mean(trades["stress_net_bp"]))
        share_long = float(np.mean(trades["weight"].to_numpy() > 0.0))
        hit = float(np.mean(net_t > 0.0))
    else:
        mean_gross = math.nan
        mean_net = math.nan
        mean_stress = math.nan
        share_long = math.nan
        hit = math.nan
    mean_session = float(np.mean(net_d)) if len(net_d) else math.nan
    return {
        "n_sessions": len(daily),
        "n_trades": len(trades),
        "share_long": share_long,
        "share_short": None if not math.isfinite(share_long) else 1.0 - share_long,
        "mean_gross_per_trade_bp": mean_gross,
        "mean_net_per_trade_bp": mean_net,
        "mean_stress_net_per_trade_bp": mean_stress,
        "mean_net_per_session_bp": mean_session,
        "mean_stress_net_per_session_bp": float(np.mean(stress_d)) if len(stress_d) else None,
        "nw_t_daily_net": nw_t(net_d),
        "nw_t_daily_stress": nw_t(stress_d),
        "nw_lag": nw_lag(len(daily)),
        "sharpe_annual": _sharpe_annual(net_d),
        "sharpe_per_session": _sharpe_per_session(net_d),
        "hit_rate": hit,
        "usd_per_trade": None if not math.isfinite(mean_net) else mean_net * 1000.0 * DECISION_K,
        "usd_per_day": (
            None if not math.isfinite(mean_session) else mean_session * 1000.0 * DECISION_K
        ),
        "concentration": _concentration(trades),
        "leave_one_year_out_t": _loo_t(daily),
        "by_year": _by_year(daily, trades),
        "long": _side_block(trades, long=True),
        "short": _side_block(trades, long=False),
        "n_no_bar": int((daily["status"] == "no_bar").sum()) if len(daily) else 0,
        "n_flat": int((daily["status"] == "flat").sum()) if len(daily) else 0,
    }


def _report_on(
    scored_daily: pd.DataFrame, trades: pd.DataFrame, start: date, end: date
) -> dict[str, object]:
    """Window report restricted to signal dates in ``[start, end]``."""
    return window_report(
        _between(scored_daily, "signal_date", start, end),
        _between(trades, "signal_date", start, end),
    )


def _difference_t(left: pd.DataFrame, right: pd.DataFrame) -> dict[str, float | int | None]:
    """Newey-West t of H1 minus the price fade, on sessions both rules score."""
    merged = left[["signal_date", "net_bp"]].merge(
        right[["signal_date", "net_bp"]], on="signal_date", suffixes=("_h1", "_px")
    )
    gap = merged["net_bp_h1"].to_numpy() - merged["net_bp_px"].to_numpy()
    return {
        "n_common_sessions": len(merged),
        "mean_net_bp": float(np.mean(gap)) if len(gap) else None,
        "nw_t": nw_t(gap),
    }


def _london_share(trades: pd.DataFrame, london_open: pd.DataFrame) -> dict[str, float | int | None]:
    """Share of H1 gross book P&L marked from the 02:00 open to the exit close."""
    if trades.empty:
        return {"n_trades": 0, "n_with_0200": 0, "share_of_gross": None}
    mark = london_open.rename(
        columns={"session_date": "hold_date", "open": "london_open", "instrument_id": "london_id"}
    )
    joined = trades.merge(
        mark[["hold_date", "london_open", "london_id"]], on="hold_date", how="left"
    )
    same = joined["london_id"].eq(joined["entry_id"]) & joined["london_open"].notna()
    usable = joined.loc[same.to_numpy()]
    if usable.empty:
        return {"n_trades": len(trades), "n_with_0200": 0, "share_of_gross": None}
    full = usable["gross_bp"].to_numpy(dtype=np.float64)
    leg = usable["weight"].to_numpy() * long_yield_bp(
        usable["london_open"].to_numpy(dtype=np.float64),
        usable["exit_close"].to_numpy(dtype=np.float64),
    )
    total = float(np.sum(full))
    return {
        "n_trades": len(trades),
        "n_with_0200": len(usable),
        "sum_gross_bp": total,
        "sum_0200_0300_gross_bp": float(np.sum(leg)),
        "mean_0200_0300_gross_bp": float(np.mean(leg)),
        "share_of_gross": None if total == 0.0 else float(np.sum(leg) / total),
    }


def _pearson(left: pd.Series, right: pd.Series) -> dict[str, float | int | None]:
    """Pearson correlation on the common finite observations."""
    both = pd.concat([left.rename("a"), right.rename("b")], axis=1, join="inner").dropna()
    if len(both) < 3:
        return {"n": len(both), "correlation": None}
    return {"n": len(both), "correlation": float(np.corrcoef(both["a"], both["b"])[0, 1])}


def _kill(dev: dict[str, object], val: dict[str, object]) -> dict[str, object]:
    """The three pre-registered gates. This study does not run the holdout."""
    dev_net = _as_float(dev, "mean_net_per_trade_bp")
    dev_t = _as_float(dev, "nw_t_daily_net")
    val_net = _as_float(val, "mean_net_per_trade_bp")
    dev_stress = _as_float(dev, "mean_stress_net_per_trade_bp")
    development_fails = dev_net <= 0.0 or dev_t < 1.5
    validation_fails = val_net <= 0.0
    stress_fails = dev_stress <= 0.0
    if development_fails:
        verdict, gate = "rejected", "development: mean net per trade <= 0 or NW t < 1.5"
    elif validation_fails:
        verdict, gate = "rejected", "validation: mean net per trade <= 0"
    elif stress_fails:
        verdict, gate = "watch", "stress: development mean net under tick-v1 <= 0"
    else:
        verdict = "l1_gates_pass"
        gate = (
            "development and validation means positive and development NW t >= 1.5; holdout not run"
        )
    return {
        "development_mean_net_per_trade_bp": dev_net,
        "development_nw_t": dev_t,
        "development_fails": development_fails,
        "validation_mean_net_per_trade_bp": val_net,
        "validation_fails": validation_fails,
        "development_stress_mean_net_per_trade_bp": dev_stress,
        "stress_fails": stress_fails,
        "verdict_on_preregistered_gates": verdict,
        "gate": gate,
        "holdout_run": False,
    }


def _as_int(report: dict[str, object], key: str) -> int:
    """An integer count from a report."""
    value = report[key]
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    msg = f"{key} is not an int"
    raise RuntimeError(msg)


def _as_float(report: dict[str, object], key: str) -> float:
    """A finite float from a report. A missing number is a failed study, not a zero."""
    value = report[key]
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        return float(value)
    msg = f"{key} is not a finite float"
    raise RuntimeError(msg)


def _afternoon_move(start: pd.DataFrame, end: pd.DataFrame, half_days: set[date]) -> pd.Series:
    """ZN front move from the 13:00 open to the 15:59 close, long yield bp."""
    left = start.rename(columns={"open": "px0", "instrument_id": "id0", "symbol": "sym0"})
    right = end.rename(columns={"close": "px1", "instrument_id": "id1", "symbol": "sym1"})
    both = left[["session_date", "px0", "id0", "sym0"]].merge(
        right[["session_date", "px1", "id1", "sym1"]], on="session_date", how="inner"
    )
    same = both["id0"].eq(both["id1"]) & both["sym0"].eq(both["sym1"])
    keep = same.to_numpy() & ~both["session_date"].isin(half_days).to_numpy()
    both = both.loc[keep]
    move = long_yield_bp(
        both["px0"].to_numpy(dtype=np.float64), both["px1"].to_numpy(dtype=np.float64)
    )
    series = pd.Series(
        move, index=_date_index(pd.Index(both["session_date"].tolist())), name="afternoon"
    )
    return series.loc[np.isfinite(series.to_numpy())].sort_index()


def _score_rule(
    spec: RuleSpec,
    sessions: pd.DataFrame,
    sources: dict[str, tuple[pd.Series, pd.Series]],
    bars: pd.DataFrame,
    *,
    order_cost: float,
    definitions: pd.DataFrame,
) -> Scored:
    """Decisions, fills and both windows for one candidate."""
    rsv, scale = sources[spec.source]
    signal, exclusions = _decisions(
        sessions,
        rsv,
        scale,
        mode=spec.mode,
        drop_half_days=spec.source != "always",
    )
    if spec.mode == "always_long":
        signal = signal.assign(weight=1.0, z=np.nan, rsv=np.nan)
    daily, trades = _book(
        signal,
        _pick(bars, spec.entry_lo, spec.entry_hi, last=False),
        _pick(bars, spec.exit_lo, spec.exit_hi, last=True),
        order_cost=order_cost,
        definitions=definitions,
        evening_entry=spec.evening_entry,
    )
    _partition(len(sessions), daily, exclusions)
    return Scored(
        candidate_id=spec.candidate_id,
        daily=daily,
        trades=trades,
        exclusions=exclusions,
        development=_report_on(daily, trades, DEV_START, DEV_END),
        validation=_report_on(daily, trades, VAL_START, VAL_END),
    )


def _coverage(frames: dict[str, pd.DataFrame], extract_max: dict[str, int]) -> dict[str, float]:
    """Aggregate flow coverage. No raw volumes."""
    zn = _aggregate(frames["ZN"], FLOW_LO, FLOW_HI)
    unsigned = 0.0
    gross = 0.0
    for root in ROOTS:
        sums = _aggregate(frames[root], FLOW_LO, FLOW_HI)
        unsigned += float(sums["unsigned"].sum()) if len(sums) else 0.0
        gross += float((sums["buy"] + sums["sell"]).sum()) if len(sums) else 0.0
    return {
        "zn_median_minutes_in_1300_1559": float(zn["n_minutes"].median()) if len(zn) else math.nan,
        "zn_share_with_at_least_150_minutes": (
            float(np.mean(zn["n_minutes"].to_numpy() >= 150)) if len(zn) else math.nan
        ),
        "unsigned_over_buy_plus_sell": unsigned / gross if gross > 0.0 else math.nan,
        "extract_max_ny_minute": float(max(extract_max.values())),
    }


def _fake_late_flow_is_ignored(frame: pd.DataFrame) -> bool:
    """A fabricated 16:00 row with a huge buy does not change the 13:00-15:59 sums."""
    base = _aggregate(frame, FLOW_LO, FLOW_HI)
    extra = frame.iloc[[0]].copy()
    extra["minute"] = 16 * 60
    extra["buy"] = 1.0e12
    bumped = _aggregate(pd.concat([frame, extra], ignore_index=True), FLOW_LO, FLOW_HI)
    return bool(base["buy"].sort_index().equals(bumped["buy"].sort_index()))


def _price_corruption(
    bars: pd.DataFrame,
    sessions: pd.DataFrame,
    rsv: pd.Series,
    scale: pd.Series,
    h1: Scored,
    *,
    afternoon: pd.Series,
    half_days: set[date],
    order_cost: float,
    definitions: pd.DataFrame,
) -> dict[str, bool]:
    """Overwrite prices after 15:00 ET and rebuild the H1 book.

    The decision is rebuilt from flow only. Fills use the corrupted bars. Trade dates
    and signs must match the clean book. Gross P&L must change, and so must the
    afternoon price move, otherwise the corruption did not reach a price the study uses.
    """
    corrupted = bars.copy()
    after_close = corrupted["minute"].to_numpy() > 15 * 60
    corrupted.loc[after_close, "open"] = 80.0
    corrupted.loc[after_close, "close"] = 80.0
    signal, _ = _decisions(sessions, rsv, scale, mode="threshold", drop_half_days=True)
    _, trades = _book(
        signal,
        _pick(corrupted, ENTRY_LO, ENTRY_HI, last=False),
        _pick(corrupted, EXIT_LO, EXIT_HI, last=True),
        order_cost=order_cost,
        definitions=definitions,
        evening_entry=True,
    )
    clean = (
        h1.trades[["signal_date", "weight", "gross_bp"]]
        .merge(
            trades[["signal_date", "weight", "gross_bp"]],
            on="signal_date",
            suffixes=("_clean", "_corrupt"),
            how="outer",
        )
        .sort_values("signal_date")
    )
    same_book = len(clean) == len(h1.trades) == len(trades)
    same_sign = bool(
        np.allclose(
            clean["weight_clean"].to_numpy(dtype=np.float64),
            clean["weight_corrupt"].to_numpy(dtype=np.float64),
            rtol=0.0,
            atol=0.0,
            equal_nan=False,
        )
    )
    gross_moved = not np.allclose(clean["gross_bp_clean"], clean["gross_bp_corrupt"], atol=1e-8)
    new_afternoon = _afternoon_move(
        _pick(corrupted, AFTER_LO, AFTER_HI, last=False),
        _pick(corrupted, AFTER_END_LO, AFTER_END_HI, last=True),
        half_days,
    )
    common = afternoon.index.intersection(new_afternoon.index)
    price_changed = not np.allclose(
        afternoon.loc[common].to_numpy(), new_afternoon.loc[common].to_numpy(), atol=1e-8
    )
    return {
        "positions_unchanged": bool(same_book and same_sign),
        "gross_changes_when_post_1500_prices_change": bool(gross_moved),
        "afternoon_price_changes_when_post_1500_prices_change": bool(price_changed),
    }


def _friday_counts(trades: pd.DataFrame) -> dict[str, int]:
    """How many Friday signals filled, and how many of those fills are Sunday evening."""
    if trades.empty:
        return {"n_friday_trades": 0, "n_friday_entry_on_sunday": 0}
    signal_wd = pd.to_datetime(trades["signal_date"]).dt.day_of_week
    entry_wd = pd.to_datetime(trades["entry_calendar"]).dt.day_of_week
    friday = signal_wd.eq(4)
    return {
        "n_friday_trades": int(friday.sum()),
        "n_friday_entry_on_sunday": int((friday & entry_wd.eq(6)).sum()),
    }


def _self_check() -> None:
    """Known answers for the yield identity, the lag, the z-score, Holm and the flow window."""
    got = float(long_yield_bp(np.array([100.0]), np.array([100.063]))[0])
    if abs(got - 1.0) > 1e-12:
        msg = f"yield identity returned {got}"
        raise RuntimeError(msg)
    if abs(float(dv01_usd(np.array([100.0]))[0]) - 63.0) > 1e-9:
        msg = "duration DV01 at a price of 100 is not 63"
        raise RuntimeError(msg)
    # At T=30 the formula is already 3. The floor of 2 binds only for a very short series.
    if nw_lag(1900) != 7 or nw_lag(30) != 3 or nw_lag(4) != 2:
        msg = "Newey-West lag does not match the pre-registered formula"
        raise RuntimeError(msg)
    rng = np.random.default_rng(0)
    draws = pd.Series(rng.normal(size=400))
    scale = expanding_z(draws)
    if int(scale.notna().sum()) != 400 - MIN_HISTORY:
        msg = "expanding z burn-in length is wrong"
        raise RuntimeError(msg)
    hand = float(draws.iloc[300] / draws.iloc[:300].std(ddof=1))
    if abs(float(scale.iloc[300]) - hand) > 1e-9:
        msg = "expanding z does not match a direct sample sd"
        raise RuntimeError(msg)
    adjusted = holm([0.01, 0.04, 0.03])
    if abs(adjusted[0] - 0.03) > 1e-12 or adjusted[0] > adjusted[2]:
        msg = "Holm adjustment failed its known answer"
        raise RuntimeError(msg)
    minutes = np.array([12 * 60 + 59, 13 * 60, 15 * 60 + 59, 16 * 60])
    if in_minutes(minutes, FLOW_LO, FLOW_HI).tolist() != [False, True, True, False]:
        msg = "the flow window is not 13:00-15:59"
        raise RuntimeError(msg)
    weight = position_weight(np.array([2.0, -2.0, 0.5]), "threshold")
    if not np.array_equal(weight, np.array([-1.0, 1.0, 0.0])):
        msg = "the fade puts the wrong sign on"
        raise RuntimeError(msg)


def _truncate_matches(rsv: pd.Series, scale: pd.Series) -> None:
    """Z through a cut is unchanged when later RSV values are removed."""
    for cut in (date(2014, 6, 30), DEV_END, VAL_END):
        past = rsv.loc[[day for day in rsv.index if day <= cut]]
        again = expanding_z(past)
        original = scale.reindex(again.index)
        if not np.allclose(again.to_numpy(), original.to_numpy(), equal_nan=True):
            msg = f"expanding z changes when sessions after {cut} are removed"
            raise RuntimeError(msg)


def _spec(
    candidate_id: str,
    mode: str,
    source: str,
    *,
    entry: tuple[int, int] = (ENTRY_LO, ENTRY_HI),
    exit_: tuple[int, int] = (EXIT_LO, EXIT_HI),
    evening_entry: bool = True,
) -> RuleSpec:
    """One candidate on the default overnight clocks unless a clock is overridden."""
    return RuleSpec(
        candidate_id=candidate_id,
        mode=mode,
        entry_lo=entry[0],
        entry_hi=entry[1],
        exit_lo=exit_[0],
        exit_hi=exit_[1],
        evening_entry=evening_entry,
        source=source,
    )


def _rules() -> list[RuleSpec]:
    """The pre-registered candidates, in trial order."""
    return [
        _spec("ONI-1/H1/base", "threshold", "strip"),
        _spec("ONI-1/S1/long-only", "long_only", "strip"),
        _spec(
            "ONI-1/S2/0200-0300",
            "threshold",
            "strip",
            entry=(LONDON_LO, LONDON_HI),
            evening_entry=False,
        ),
        _spec("ONI-1/S3/exit0800", "threshold", "strip", exit_=(MORNING_LO, MORNING_HI)),
        _spec("ONI-1/S4/zn-flow", "threshold", "zn"),
        _spec("ONI-1/S5/1400-1500", "threshold", "settle"),
        _spec("ONI-1/S6/continuous", "continuous", "strip"),
        _spec("ONI-1/B/price-fade", "threshold", "price"),
        _spec("ONI-1/B/always-long", "always_long", "always"),
    ]


def _json_ready(value: object) -> object:
    """Strict JSON: NaN becomes null, numpy scalars become Python numbers."""
    out: object
    if isinstance(value, dict):
        out = {str(key): _json_ready(item) for key, item in value.items()}
    elif isinstance(value, list):
        out = [_json_ready(item) for item in value]
    elif isinstance(value, float) and not math.isfinite(value):
        out = None
    elif isinstance(value, np.floating):
        number = float(value)
        out = None if not math.isfinite(number) else number
    elif isinstance(value, np.integer):
        out = int(value)
    elif isinstance(value, date):
        out = value.isoformat()
    else:
        out = value
    return out


def _trial_rows(scored: Scored, code: str) -> list[dict[str, object]]:
    """Three metrics on each window."""
    mapping = (
        ("net_bp_per_trade", "mean_net_per_trade_bp", "bp", "n_trades"),
        ("net_bp_per_session", "mean_net_per_session_bp", "bp", "n_sessions"),
        ("nw_t", "nw_t_daily_net", "t", "n_sessions"),
    )
    rows: list[dict[str, object]] = []
    for sample, report in (("development", scored.development), ("validation", scored.validation)):
        for metric, key, unit, n_key in mapping:
            raw = report[key]
            ok = isinstance(raw, (int, float)) and math.isfinite(float(raw))
            rows.append(
                {
                    "candidate_id": scored.candidate_id,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": float(raw) if ok else None,
                    "unit": unit,
                    "n_obs": _as_int(report, n_key),
                    "cost_id": "desk-v1",
                    "code": code,
                    "status": "ok" if ok else "failed",
                    "note": (
                        "USD 3k DV01 per order; flat scored sessions are zeros in the daily series"
                    ),
                }
            )
    return rows


def _write_daily(path: Path, scored_rules: list[Scored]) -> None:
    """Dates, z, position and derived returns. No prices, volumes or the RSV ratio.

    Five decimal places keep the file under the 2 MB intake cap. ``results.json``
    keeps full precision.
    """
    pieces: list[pd.DataFrame] = []
    for scored in scored_rules:
        part = scored.daily.copy()
        part["rule"] = scored.candidate_id
        part["window"] = part["signal_date"].map(
            lambda day: "development" if day <= DEV_END else "validation"
        )
        pieces.append(part)
    table = pd.concat(pieces, ignore_index=True)
    keep = [
        "rule",
        "window",
        "signal_date",
        "status",
        "z",
        "weight",
        "gross_bp",
        "net_bp",
        "stress_net_bp",
    ]
    rounded = table[keep].sort_values(["rule", "signal_date"]).copy()
    for column in ("z", "weight", "gross_bp", "net_bp", "stress_net_bp"):
        rounded[column] = rounded[column].round(5)
    rounded.to_csv(path, index=False)
    if path.stat().st_size > 2_000_000:
        msg = "daily.csv exceeds the 2 MB intake cap"
        raise RuntimeError(msg)


def _secondary(scored_rules: list[Scored]) -> list[dict[str, object]]:
    """Holm on the six development daily t statistics. Validation is reported, not used."""
    family = [item for item in scored_rules if item.candidate_id.split("/")[1].startswith("S")]
    t_stats = [_as_float(item.development, "nw_t_daily_net") for item in family]
    adjusted = holm([one_sided_p(t_stat) for t_stat in t_stats])
    rows: list[dict[str, object]] = []
    for item, t_stat, p_value in zip(family, t_stats, adjusted, strict=True):
        rows.append(
            {
                "candidate_id": item.candidate_id,
                "development_nw_t": t_stat,
                "one_sided_p": one_sided_p(t_stat),
                "holm_p": p_value,
                "development": item.development,
                "validation": item.validation,
            }
        )
    return rows


def _public_rule(scored: Scored) -> dict[str, object]:
    """The JSON view of one rule. The daily frame stays out of it."""
    return {
        "candidate_id": scored.candidate_id,
        "exclusions": scored.exclusions,
        "development": scored.development,
        "validation": scored.validation,
    }


def _count_dates(values: pd.Series, start: date, end: date) -> int:
    """How many session dates fall in the inclusive window."""
    return sum(1 for day in values.tolist() if start <= day <= end)


def _assert_unit_round_trip(trades: pd.DataFrame) -> None:
    """A full unit pays one positive desk round trip, the same on every such trade.

    The check guards a missed cost or a unit error. It does not record the coefficient.
    """
    if trades.empty:
        msg = "H1 has no trades"
        raise RuntimeError(msg)
    full = np.abs(trades["weight"].to_numpy(dtype=np.float64)) == 1.0
    if not bool(full.any()):
        msg = "H1 has no unit-weight trades"
        raise RuntimeError(msg)
    gross = trades["gross_bp"].to_numpy(dtype=np.float64)[full]
    net = trades["net_bp"].to_numpy(dtype=np.float64)[full]
    paid = gross - net
    if not bool(np.isfinite(paid).all()) or float(np.max(paid) - np.min(paid)) > 1e-9:
        msg = "desk cost is not the same on every unit trade"
        raise RuntimeError(msg)
    if not 0.01 < float(paid[0]) < 1.0:
        msg = "desk round trip on a unit trade is outside the expected yield-bp range"
        raise RuntimeError(msg)


def _fix_always_long(sessions: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Finite placeholders so the unconditional long is not burned in or dropped.

    ``_decisions`` treats a missing z as burn-in and a missing input as no signal.
    Always-long ignores both and trades every session whose overnight bars exist,
    including half-days. The placeholder values are cleared before the book is written.
    """
    days = pd.Index(sessions["session_date"])
    return pd.Series(1.0, index=days), pd.Series(0.0, index=days)


def build() -> None:
    """Score the pre-registered rules and write this folder's files."""
    _self_check()
    sessions = _load_sessions()
    half_days = set(sessions.loc[sessions["half_day"], "session_date"])
    frames: dict[str, pd.DataFrame] = {}
    extract_max: dict[str, int] = {}
    for root in ROOTS:
        frames[root], extract_max[root] = _prepare_flow(root)
    if max(extract_max.values()) > FLOW_HI:
        msg = "the extract contains flow at or after 16:00 ET; the filter must be re-checked"
        raise RuntimeError(msg)
    if not _fake_late_flow_is_ignored(frames["ZN"]):
        msg = "a 16:00 flow row changed the afternoon imbalance"
        raise RuntimeError(msg)
    coverage = _coverage(frames, extract_max)
    strip_sums = {root: _aggregate(frames[root], FLOW_LO, FLOW_HI) for root in ROOTS}
    settle_sums = {root: _aggregate(frames[root], SETTLE_LO, SETTLE_HI) for root in ROOTS}
    rsv = _rsv(strip_sums, ROOTS, half_days)
    rsv_zn = _rsv({"ZN": strip_sums["ZN"]}, ("ZN",), half_days)
    rsv_settle = _rsv(settle_sums, ROOTS, half_days)
    z_strip = expanding_z(rsv)
    _truncate_matches(rsv, z_strip)
    bars = _front_clocks()
    afternoon = _afternoon_move(
        _pick(bars, AFTER_LO, AFTER_HI, last=False),
        _pick(bars, AFTER_END_LO, AFTER_END_HI, last=True),
        half_days,
    )
    always_rsv, always_z = _fix_always_long(sessions)
    sources = {
        "strip": (rsv, z_strip),
        "zn": (rsv_zn, expanding_z(rsv_zn)),
        "settle": (rsv_settle, expanding_z(rsv_settle)),
        "price": (afternoon, expanding_z(afternoon)),
        "always": (always_rsv, always_z),
    }
    order_cost = _order_cost_bp()
    definitions = _tick_table()
    scored_rules = [
        _score_rule(spec, sessions, sources, bars, order_cost=order_cost, definitions=definitions)
        for spec in _rules()
    ]
    by_id = {item.candidate_id: item for item in scored_rules}
    h1 = by_id["ONI-1/H1/base"]
    _assert_unit_round_trip(h1.trades)
    causal = _price_corruption(
        bars,
        sessions,
        rsv,
        z_strip,
        h1,
        afternoon=afternoon,
        half_days=half_days,
        order_cost=order_cost,
        definitions=definitions,
    )
    if not all(causal.values()):
        msg = f"causality self-check failed: {causal}"
        raise RuntimeError(msg)
    dev_days = rsv.index.map(lambda day: DEV_START <= day <= DEV_END)
    val_days = rsv.index.map(lambda day: VAL_START <= day <= VAL_END)
    code = _sha256(Path(__file__))
    trials = [row for item in scored_rules for row in _trial_rows(item, code)]
    results: dict[str, object] = {
        "signal": "ONI-1",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": "desk-v1",
        "decision_dv01_usd": 3000,
        "stress_id": "tick-v1",
        "holdout_run": False,
        "n_variants_evaluated": len(scored_rules),
        "conventions": _conventions(),
        "h1": _public_rule(h1),
        "kill_criteria": _kill(h1.development, h1.validation),
        "benchmarks": _benchmarks(by_id),
        "diagnostics": {
            "rsv_vs_afternoon_price": {
                "development": _pearson(rsv.loc[dev_days], afternoon),
                "validation": _pearson(rsv.loc[val_days], afternoon),
            },
            "ofi1b": (
                "Not rebuilt. The OFI-1 README gives the amendment gate, not the merged "
                "clocks, RMS window, threshold or contract. That rule is in HOLDOUT.md. "
                "A partial rebuild would be a different strategy."
            ),
            "share_of_h1_gross_earned_0200_0300": {
                "development": _london_share(
                    _between(h1.trades, "signal_date", DEV_START, DEV_END),
                    _pick(bars, LONDON_LO, LONDON_HI, last=False),
                ),
                "validation": _london_share(
                    _between(h1.trades, "signal_date", VAL_START, VAL_END),
                    _pick(bars, LONDON_LO, LONDON_HI, last=False),
                ),
            },
            "flow_coverage": coverage,
            "friday_sunday": _friday_counts(h1.trades),
            "causality": causal,
            "expanding_z_matches_truncated_history": True,
            "n_half_days": int(sessions["half_day"].sum()),
            "n_sunday_session_dates": int((sessions["weekday"] == 6).sum()),
            "unique_ticks_used": sorted({float(value) for value in h1.trades["tick"].unique()}),
            "sessions_in_windows": {
                "development": _count_dates(sessions["session_date"], DEV_START, DEV_END),
                "validation": _count_dates(sessions["session_date"], VAL_START, VAL_END),
            },
        },
        "secondary_family": _secondary(scored_rules),
        "deflated_sharpe_h1_development": deflated_sharpe(
            [_as_float(item.development, "sharpe_per_session") for item in scored_rules],
            _as_float(h1.development, "sharpe_per_session"),
            _between(h1.daily, "signal_date", DEV_START, DEV_END)["net_bp"].to_numpy(
                dtype=np.float64
            ),
        ),
    }
    (HERE / "results.json").write_text(json.dumps(_json_ready(results), indent=1) + "\n")
    lines = [json.dumps(_json_ready(row), allow_nan=False) for row in trials]
    (HERE / "trials.jsonl").write_text("\n".join(lines) + "\n")
    _write_daily(HERE / "daily.csv", scored_rules)


def _conventions() -> dict[str, object]:
    """Choices a reader needs beside the numbers. No cost-curve parameters."""
    return {
        "yield_bp": "1e4 * (exit - entry) / entry / 6.3; a long is positive when price rises",
        "z": "RSV / sample sd of earlier RSV, minimum 250; half-days are not in the scale",
        "threshold": THRESHOLD,
        "entry": "earliest ZN front bar starting in 18:30-18:45 ET, filled at its open",
        "exit": "latest ZN front bar starting in 02:44-02:59 ET, filled at its close",
        "half_day": "ZN session whose last bar starts before 16:00 ET",
        "nw_lag": "max(floor(4*(T/100)**(2/9)), 2), Bartlett weights, variance divisor T",
        "annualizer": ANNUALIZER,
        "desk_scaling": (
            "a change of |dw| units pays |dw| orders at the USD 3k cost; a round trip is 2|w|"
        ),
        "stress": (
            "one tick at the entry price plus USD 2.50 per contract, times |w|, "
            "instead of the desk cost"
        ),
        "s5_window": "14:00-14:59 ET as written in the pre-registration",
    }


def _benchmarks(by_id: dict[str, Scored]) -> dict[str, object]:
    """Zero, the afternoon-price fade, and the unconditional overnight long."""
    h1 = by_id["ONI-1/H1/base"]
    price = by_id["ONI-1/B/price-fade"]
    return {
        "zero": "the Newey-West t is the test of the daily mean against zero",
        "price_fade": _public_rule(price),
        "h1_minus_price_fade": {
            "development": _difference_t(
                _between(h1.daily, "signal_date", DEV_START, DEV_END),
                _between(price.daily, "signal_date", DEV_START, DEV_END),
            ),
            "validation": _difference_t(
                _between(h1.daily, "signal_date", VAL_START, VAL_END),
                _between(price.daily, "signal_date", VAL_START, VAL_END),
            ),
        },
        "always_long": _public_rule(by_id["ONI-1/B/always-long"]),
    }


if __name__ == "__main__":
    build()
