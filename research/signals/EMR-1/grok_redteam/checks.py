"""Red-team checks for EMR-1 on the development and validation windows.

Reads bars only through ``ustalpha.studies.emr1``. Rebuilds the registered trades with the
Claude and Codex trade functions, then measures shared sizing, calendar, concentration, sleeve
overlap, data-quality and entry-minute facts. Writes aggregate ``results.json`` next to this
file. Does not read a holdout window and does not record a price level.

Run from the repo root: ``.venv/bin/python research/signals/EMR-1/grok_redteam/checks.py``
"""

import importlib.util
import itertools
import json
import math
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.studies import emr1

NY = ZoneInfo("America/New_York")
REPO = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
ZF_DURATION = 4.1
ZN_DURATION = 6.3
DEV_END = date(2018, 12, 31)
VAL_END = date(2023, 2, 28)
# EOM-1's holdout starts 2022-07-01; FOMC-1's and EQS-1's start 2023-01-01.
# P&L joins stop before those dates. Calendar overlap uses dates through VAL_END only.
EOM_PNL_END = date(2022, 6, 30)
FOMC_PNL_END = date(2022, 12, 31)
MDP2_END = date(2015, 11, 19)
MIN_1000 = 10 * 60
MIN_1500 = 15 * 60
MIN_1600 = 16 * 60
CLOCK_MINUTES = frozenset({MIN_1000, MIN_1500, MIN_1600, MIN_1500 - 1, MIN_1600 - 1})
BarKey = tuple[float, float, float, float, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tape:
    """Lookups for the path check. Raw prices never leave the check."""

    indexed: dict[tuple[date, int, int], BarKey]
    lasts: dict[tuple[date, int], tuple[int, float]]
    priors: dict[tuple[date, int, int], tuple[int, float]]
    minute_median: pd.Series
    instruments: pd.DataFrame
    tick_of: Any


def _load_module(name: str, path: Path) -> ModuleType:
    """Load a study module by file path so the two ``study.py`` files stay distinct."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _as_date(value: object) -> date:
    """Coerce a cell to a calendar date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return pd.Timestamp(value).date()


def _date_series(values: pd.Series) -> pd.Series:
    """Calendar dates, preserving an object column of ``date`` values."""
    if values.dtype == object:
        return values.map(_as_date)
    return pd.to_datetime(values).dt.date


def nw_lag(n: int) -> int:
    """Newey-West lag from EMR-1 README section 3: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(values: np.ndarray) -> float:
    """Newey-West t of the mean, Bartlett weights, series already in date order.

    Same estimator as ``research/signals/EMR-1/claude/study.py`` ``nw_t`` (divide the
    autocovariance by T, lag at least 2). Returns NaN when fewer than 3 finite points.
    """
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    resid = v - v.mean()
    acc = float(resid @ resid) / n
    lag = min(nw_lag(n), n - 1)
    for k in range(1, lag + 1):
        acc += 2.0 * (1.0 - k / (lag + 1)) * float(resid[k:] @ resid[:-k]) / n
    if acc <= 0:
        return math.nan
    return float(v.mean() / math.sqrt(acc / n))


def series_stats(values: np.ndarray) -> dict[str, float | int]:
    """Mean, sum, sample s.d., iid t and Newey-West t of a trade series."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n == 0:
        return {
            "n": 0,
            "mean": math.nan,
            "sum": math.nan,
            "sd": math.nan,
            "iid_t": math.nan,
            "nw_t": math.nan,
        }
    sd = float(v.std(ddof=1)) if n > 1 else math.nan
    iid = float(v.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0 else math.nan
    return {
        "n": n,
        "mean": float(v.mean()),
        "sum": float(v.sum()),
        "sd": sd,
        "iid_t": iid,
        "nw_t": nw_t(v),
    }


def ols_hac(y: np.ndarray, x: np.ndarray) -> dict[str, float]:
    """OLS of y on [1, x] with a Bartlett HAC t for the intercept and the slope.

    The intercept is the mean of y at x = 0, not the mean left after subtracting beta times x
    (that residual still has mean equal to the unconditional mean).
    """
    n = len(y)
    if n < 5 or not np.isfinite(x).all() or not np.isfinite(y).all():
        return {
            "n": n,
            "alpha": math.nan,
            "alpha_t": math.nan,
            "beta": math.nan,
            "beta_t": math.nan,
        }
    xm = np.column_stack([np.ones(n), x])
    q = xm.T @ xm / n
    beta = np.linalg.solve(q, xm.T @ y / n)
    u = y - xm @ beta
    lag = min(nw_lag(n), n - 1)
    score = xm * u[:, None]
    meat = score.T @ score / n
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1)
        gamma = score[k:].T @ score[:-k] / n
        meat += weight * (gamma + gamma.T)
    var = np.linalg.inv(q) @ meat @ np.linalg.inv(q) / n
    se = np.sqrt(np.clip(np.diag(var), 0.0, None))
    alpha_t = float(beta[0] / se[0]) if se[0] > 0 else math.nan
    beta_t = float(beta[1] / se[1]) if se[1] > 0 else math.nan
    return {
        "n": n,
        "alpha": float(beta[0]),
        "alpha_t": alpha_t,
        "beta": float(beta[1]),
        "beta_t": beta_t,
    }


def hedge_residual(y: np.ndarray, x: np.ndarray, beta: float) -> np.ndarray:
    """P&L left after removing a loading on ``x`` (the intercept, if any, stays in ``y``)."""
    return y - beta * x


def _r2(y: np.ndarray, fitted: np.ndarray) -> float:
    """Ordinary R-squared of ``fitted`` against ``y``. NaN when ``y`` does not vary."""
    total = float(((y - y.mean()) ** 2).sum())
    if total <= 0 or not np.isfinite(total):
        return math.nan
    resid = y - fitted
    return 1.0 - float(resid @ resid) / total


def no_intercept_beta(y: np.ndarray, x: np.ndarray) -> float:
    """Slope of y on x through the origin. NaN when x has no variation."""
    denom = float(x @ x)
    if denom <= 0 or not np.isfinite(denom):
        return math.nan
    return float(y @ x) / denom


def _jsonable(value: object) -> object:
    """JSON types only. Non-finite floats become null. No price field is passed in."""
    if isinstance(value, dict):
        out: object = {str(key): _jsonable(item) for key, item in value.items()}
    elif isinstance(value, list | tuple):
        out = [_jsonable(item) for item in value]
    elif isinstance(value, bool | np.bool_):
        out = bool(value)
    elif isinstance(value, np.integer | int):
        out = int(value)
    elif isinstance(value, np.floating | float):
        number = float(value)
        out = None if not math.isfinite(number) else round(number, 6)
    elif isinstance(value, date):
        out = value.isoformat()
    elif value is None or isinstance(value, str):
        out = value
    else:
        msg = f"cannot encode {type(value).__name__}"
        raise TypeError(msg)
    return out


def _window_name(day: date) -> str:
    """Development through 2018-12-31, validation through 2023-02-28. Later dates are refused."""
    if day <= DEV_END:
        return "development"
    if day <= VAL_END:
        return "validation"
    msg = f"trade date {day} is outside development and validation"
    raise ValueError(msg)


def _prepare_trades(frame: pd.DataFrame, *, cost_bp: float) -> pd.DataFrame:
    """Traded H1 months with a window label and net = gross minus the round-trip cost."""
    traded = frame.loc[frame["reason"].isna()].copy()
    entry = _date_series(traded["e"])
    exit_ = _date_series(traded["e1"])
    if bool((entry > VAL_END).any()):
        msg = "ledger contains an entry after the validation end"
        raise ValueError(msg)
    out = traded.assign(
        e=entry,
        e1=exit_,
        e_prev=_date_series(traded["e_prev"]),
        window=entry.map(_window_name),
        year=entry.map(lambda day: day.year),
        gross_bp=traded["gross_bp"].astype(float),
        long_bp=traded["long_bp"].astype(float),
        side=traded["side"].astype(int),
        x_pct=traded["x_pct"].astype(float),
        instrument_id=traded["instrument_id"].astype(int),
        front_on_e=traded["front_on_e"].astype(int),
        contract=traded["contract"].astype(str),
        clock=traded["clock"].astype(str),
        net_bp=traded["gross_bp"].astype(float) - cost_bp,
    )
    return out.reset_index(drop=True)


def _by_window(frame: pd.DataFrame, window: str) -> pd.DataFrame:
    """Rows of one window, with a fresh index."""
    return frame.loc[frame["window"].eq(window)].reset_index(drop=True)


def _net_stats(frame: pd.DataFrame) -> dict[str, float | int]:
    """Net-bp summary of a trade frame."""
    return series_stats(frame["net_bp"].to_numpy(dtype=np.float64))


def normalize_bars(bars: pd.DataFrame) -> pd.DataFrame:
    """Add New York minute and calendar dates. The trade functions are not given this frame."""
    local = bars["ts"].dt.tz_convert(NY)
    return bars.assign(
        session_date=pd.to_datetime(bars["session_date"]).dt.date,
        minute=(local.dt.hour * 60 + local.dt.minute).astype(int),
        ny_date=local.dt.date,
        instrument_id=bars["instrument_id"].astype(int),
    )


def agreement(claude_h1: pd.DataFrame, codex_h1: pd.DataFrame) -> dict[str, float | int]:
    """Largest gross gap and date/side/contract mismatches between the two ledgers."""
    left = claude_h1.loc[:, ["month", "e", "e1", "side", "contract", "gross_bp"]]
    kept = codex_h1["exclusion_reason"].isna()
    right = codex_h1.loc[kept, ["month", "e_plus_1", "side", "contract", "gross_bp"]]
    right = right.assign(e_plus_1=_date_series(right["e_plus_1"]), side=right["side"].astype(int))
    joined = left.merge(right, on="month", how="outer", indicator=True, suffixes=("_c", "_x"))
    both = joined.loc[joined["_merge"].eq("both")]
    gross_gap = (both["gross_bp_c"] - both["gross_bp_x"]).abs()
    exit_gap = [
        _as_date(a) != _as_date(b) for a, b in zip(both["e1"], both["e_plus_1"], strict=True)
    ]
    return {
        "claude_trades": len(left),
        "codex_trades": int(right["month"].nunique()),
        "matched_months": len(both),
        "unmatched_months": int((joined["_merge"] != "both").sum()),
        "max_abs_gross_bp": float(gross_gap.max()) if len(both) else math.nan,
        "side_mismatches": int((both["side_c"] != both["side_x"]).sum()),
        "contract_mismatches": int((both["contract_c"] != both["contract_x"]).sum()),
        "exit_date_mismatches": int(sum(exit_gap)),
    }


def concentration(frame: pd.DataFrame) -> dict[str, Any]:
    """Net share of the best day, the best five days and the best year, plus leave-one-year-out."""
    net = frame["net_bp"].to_numpy(dtype=np.float64)
    years = frame["year"].to_numpy(dtype=int)
    total = float(net.sum())
    order = np.argsort(net)[::-1]
    best = float(net[order[0]])
    best5 = float(net[order[:5]].sum())
    year_sum = {int(year): float(net[years == year].sum()) for year in sorted(set(years))}
    best_year = max(year_sum, key=year_sum.get)
    dropped_years = []
    for year in sorted(set(years)):
        kept = net[years != year]
        stats = series_stats(kept)
        dropped_years.append({"year": int(year), "year_sum_net_bp": year_sum[int(year)], **stats})
    # Boolean masks keep date order. Newey-West on a size-sorted series is not the trade t.
    drop_best = np.ones(len(net), dtype=bool)
    drop_best[int(order[0])] = False
    drop_five = np.ones(len(net), dtype=bool)
    drop_five[order[:5]] = False
    without_best = series_stats(net[drop_best])
    without_best5 = series_stats(net[drop_five])
    share = (lambda part: part / total) if total != 0 else (lambda _part: math.nan)
    return {
        "total_net_bp": total,
        "best_day_net_bp": best,
        "best_day_share": share(best),
        "best_five_share": share(best5),
        "best_year": best_year,
        "best_year_sum_net_bp": year_sum[best_year],
        "best_year_share": share(year_sum[best_year]),
        "without_best_day": without_best,
        "without_best_five": without_best5,
        "without_best_year": series_stats(net[years != best_year]),
        "leave_one_year_out": dropped_years,
    }


def level_exposure(h1: pd.DataFrame, zn_raw: pd.DataFrame) -> dict[str, Any]:
    """Regress ZF P&L on the same-window 10-year move, and on the same-sign ZN trade.

    The 10-year yield change is ``-`` ZN's unsigned long return at the study duration 6.3, using
    ZN's E+1 front and the same clocks (Claude S2). A with-intercept beta does not change the
    unconditional mean. The no-intercept residual does: it is the P&L left after a hedge fit on
    development and applied unchanged to validation.
    """
    zn_cols = zn_raw.loc[zn_raw["reason"].isna(), ["month", "gross_bp", "long_bp"]].rename(
        columns={"gross_bp": "zn_gross_bp", "long_bp": "zn_long_bp"}
    )
    joined = h1.merge(zn_cols, on="month", how="inner")
    if len(joined) != len(h1):
        msg = "ZN ledger does not cover every ZF trade"
        raise ValueError(msg)
    out: dict[str, Any] = {
        "corr_zf_zn_gross": {},
        "on_dy10": {},
        "on_same_sign_zn": {},
        "zf_long_on_dy10": {},
        "zf_long_on_zn_long": {},
    }
    betas: dict[str, float] = {}
    dev = _by_window(joined, "development")
    for name, column in (("dy10", None), ("zn", "zn_gross_bp")):
        y = dev["gross_bp"].to_numpy(dtype=np.float64)
        x = (
            -dev["zn_long_bp"].to_numpy(dtype=np.float64)
            if column is None
            else dev[column].to_numpy(dtype=np.float64)
        )
        betas[name] = no_intercept_beta(y, x)
    for window in ("development", "validation"):
        part = _by_window(joined, window)
        y = part["gross_bp"].to_numpy(dtype=np.float64)
        long_bp = part["long_bp"].to_numpy(dtype=np.float64)
        dy = -part["zn_long_bp"].to_numpy(dtype=np.float64)
        zn_long = part["zn_long_bp"].to_numpy(dtype=np.float64)
        zn_gross = part["zn_gross_bp"].to_numpy(dtype=np.float64)
        cost = float((part["gross_bp"] - part["net_bp"]).mean())
        fit = ols_hac(y, dy)
        # Within-window slope: mean(y - beta x) equals the intercept. Net subtracts the round trip.
        orthogonal = hedge_residual(y, dy, fit["beta"]) - cost
        # Development no-intercept beta, applied unchanged.
        # This is the hedge a later window inherits.
        inherited = hedge_residual(y, dy, betas["dy10"]) - cost
        corr = float(np.corrcoef(y, zn_gross)[0, 1]) if len(y) > 2 else math.nan
        out["corr_zf_zn_gross"][window] = corr
        out["on_dy10"][window] = {
            "with_intercept": fit,
            "r2": _r2(y, fit["alpha"] + fit["beta"] * dy),
            "orthogonal_net": series_stats(orthogonal),
            "dev_beta": betas["dy10"],
            "residual_net_dev_beta": series_stats(inherited),
            "mean_dy10_bp": float(dy.mean()),
        }
        out["on_same_sign_zn"][window] = {
            "dev_beta": betas["zn"],
            "residual_net": series_stats(hedge_residual(y, zn_gross, betas["zn"]) - cost),
            "zn_gross": series_stats(zn_gross),
        }
        out["zf_long_on_dy10"][window] = ols_hac(long_bp, dy)
        out["zf_long_on_zn_long"][window] = ols_hac(long_bp, zn_long)
    par = _par_gross(h1)
    out["par_convention_gross"] = {
        window: series_stats(par[h1["window"].eq(window).to_numpy()])
        for window in ("development", "validation")
    }
    return out


def _par_gross(h1: pd.DataFrame) -> np.ndarray:
    """Gross in par points per unit duration: side * 100 * (exit - entry) / 4.1.

    The registered gross is side * 10^4 * (exit/entry - 1) / 4.1. A constant duration rescales
    neither comparison's t; the two formulas differ by the price-versus-par weighting. Prices are
    not returned.
    """
    entry = h1["entry_price"].to_numpy(dtype=np.float64)
    exit_ = h1["exit_price"].to_numpy(dtype=np.float64)
    side = h1["side"].to_numpy(dtype=np.float64)
    return side * 100.0 * (exit_ - entry) / ZF_DURATION


def gap_factor(marks: Any, start: date, end: date) -> float:
    """Product of new-contract first open over old-contract last close between two ES marks.

    ``es_return_pct`` drops this factor (definition 5). Multiplying it back is the return that
    keeps the roll gap. A value of 1 means no ES contract change on the path.
    """
    day = marks.es_day
    if start not in day.index or end not in day.index:
        return math.nan
    span = [d for d in day.index if start < d <= end]
    factor = 1.0
    contract = day.loc[start, "contract"]
    prev = start
    for session in span:
        row_contract = day.loc[session, "contract"]
        if row_contract != contract:
            old_close = float(day.loc[prev, "last_close"])
            new_open = float(day.loc[session, "first_open"])
            if old_close == 0:
                return math.nan
            factor *= new_open / old_close
            contract = row_contract
        prev = session
    return factor


def es_gap_check(h1: pd.DataFrame, marks: Any) -> dict[str, Any]:
    """Months whose ES sign flips if the contract-change gap is kept, and the P&L if those flip."""
    pairs = zip(h1["e_prev"], h1["e"], strict=True)
    factors = [_gap_or_nan(marks, start, end) for start, end in pairs]
    factor = np.asarray(factors, dtype=np.float64)
    x = h1["x_pct"].to_numpy(dtype=np.float64)
    with_gap = 100.0 * ((1.0 + x / 100.0) * factor - 1.0)
    flipped = np.sign(x) != np.sign(with_gap)
    flipped &= np.isfinite(factor) & (np.sign(x) != 0) & (np.sign(with_gap) != 0)
    changed = np.isfinite(factor) & ~np.isclose(factor, 1.0)
    net = h1["net_bp"].to_numpy(dtype=np.float64)
    gross = h1["gross_bp"].to_numpy(dtype=np.float64)
    cost = gross - net
    # A sign flip replaces gross with -gross and keeps the round-trip cost.
    flipped_net = np.where(flipped, -gross - cost, net)
    windows = h1["window"].to_numpy()
    near_month_end = _switches_near_marks(h1, marks)
    return {
        "months_with_es_contract_change": int(changed.sum()),
        "sign_flips": int(flipped.sum()),
        "max_abs_dropped_es_return_pct": _max_dropped(x, with_gap, changed),
        "switches_within_two_days_of_a_mark": near_month_end,
        "net_if_flipped_signs_corrected": {
            window: series_stats(flipped_net[windows == window])
            for window in ("development", "validation")
        },
    }


def _gap_or_nan(marks: Any, start: object, end: object) -> float:
    return gap_factor(marks, _as_date(start), _as_date(end))


def _max_dropped(registered: np.ndarray, with_gap: np.ndarray, changed: np.ndarray) -> float:
    if not changed.any():
        return 0.0
    return float(np.nanmax(np.abs(with_gap[changed] - registered[changed])))


def _switches_near_marks(h1: pd.DataFrame, marks: Any) -> int:
    """ES contract changes whose first new day is within two calendar days of E or E_prev."""
    day = marks.es_day
    contracts = day["contract"].astype(str)
    switch_days = [
        idx
        for idx, prev in zip(contracts.index[1:], contracts.iloc[:-1], strict=False)
        if contracts.loc[idx] != prev
    ]
    marks_used = set(h1["e"]).union(set(h1["e_prev"]))
    return sum(any(abs((switch - mark).days) <= 2 for mark in marks_used) for switch in switch_days)


def clock_index(bars: pd.DataFrame) -> dict[tuple[date, int, int], BarKey]:
    """Open, high, low, close, volume at the minutes the checks use."""
    keep = bars.loc[bars["minute"].isin(CLOCK_MINUTES)]
    out: dict[tuple[date, int, int], BarKey] = {}
    for session, iid, minute, opn, high, low, close, volume in zip(
        keep["session_date"],
        keep["instrument_id"],
        keep["minute"],
        keep["open"],
        keep["high"],
        keep["low"],
        keep["close"],
        keep["volume"],
        strict=True,
    ):
        out[(session, int(iid), int(minute))] = (
            float(opn),
            float(high),
            float(low),
            float(close),
            float(volume),
        )
    return out


def last_bar(bars: pd.DataFrame) -> dict[tuple[date, int], tuple[int, float]]:
    """Last New York minute and its close for each session and contract."""
    ordered = bars.sort_values("ts", kind="mergesort")
    tail = ordered.groupby(["session_date", "instrument_id"], sort=False).tail(1)
    return {
        (session, int(iid)): (int(minute), float(close))
        for session, iid, minute, close in zip(
            tail["session_date"], tail["instrument_id"], tail["minute"], tail["close"], strict=True
        )
    }


def prior_to_clock(bars: pd.DataFrame) -> dict[tuple[date, int, int], tuple[int, float]]:
    """Last bar before 15:00 and before 16:00: minute and close, by session and contract."""
    out: dict[tuple[date, int, int], tuple[int, float]] = {}
    ordered = bars.sort_values("minute", kind="mergesort")
    for clock in (MIN_1500, MIN_1600):
        before = ordered.loc[ordered["minute"] < clock]
        tail = before.groupby(["session_date", "instrument_id"], sort=False).tail(1)
        for session, iid, minute, close in zip(
            tail["session_date"],
            tail["instrument_id"],
            tail["minute"],
            tail["close"],
            strict=True,
        ):
            out[(session, int(iid), clock)] = (int(minute), float(close))
    return out


def front_minute_median(bars: pd.DataFrame) -> pd.Series:
    """Median front-contract volume by New York minute, across sessions."""
    front = bars.loc[bars["is_front"].astype(bool)]
    return front.groupby("minute", sort=False)["volume"].median()


def _yield_bp(side: int, start: float, end: float) -> float:
    if start == 0:
        return math.nan
    return side * 1e4 * (end / start - 1.0) / ZF_DURATION


def path_and_liquidity(h1: pd.DataFrame, bars: pd.DataFrame, tape: _Tape) -> dict[str, Any]:
    """Split each hold into same-session, to 10:00, and after 10:00, and score the entry minute.

    Simple yield-bp legs do not add to the compounded gross. The recorded gap is that remainder,
    not a failed identity.
    """
    rows = [_one_path(trade, tape) for trade in h1.itertuples(index=False)]
    detail = pd.DataFrame(rows)
    clock_rows = bars["minute"].isin([MIN_1500, MIN_1600])
    misdated = int((bars.loc[clock_rows, "session_date"] != bars.loc[clock_rows, "ny_date"]).sum())
    dup = int(bars.duplicated(["session_date", "instrument_id", "minute"]).sum())
    legs = {}
    liquidity = {}
    for window in ("development", "validation"):
        part = detail.loc[detail["window"].eq(window)]
        legs[window] = {
            name: series_stats(part[name].to_numpy(dtype=np.float64))
            for name in ("same_session_bp", "to_1000_bp", "after_1000_bp", "leg_sum_bp")
        }
        gap = (part["leg_sum_bp"] - part["gross_bp"]).abs()
        legs[window]["max_abs_leg_sum_minus_gross_bp"] = float(gap.max())
        liquidity[window] = _liquidity_block(part)
    by_clock = {
        clock: _liquidity_block(detail.loc[detail["clock"].eq(clock)])
        for clock in ("15:00", "16:00")
    }
    all_minutes = _all_session_minute(bars)
    return {
        "legs": legs,
        "liquidity_by_window": liquidity,
        "liquidity_by_clock": by_clock,
        "all_sessions_front": all_minutes,
        "clock_bars_whose_ny_date_differs_from_session_date": misdated,
        "duplicate_session_contract_minute_rows": dup,
        "entry_volume_zero": int(detail["entry_volume_zero"].sum()),
        "entry_gap_over_1_minute": int((detail["minutes_since_prior"] > 1).sum()),
        "entry_gap_over_30_minutes": int((detail["minutes_since_prior"] > 30).sum()),
        "roll_entry_vs_front": _roll_block(detail),
        "detail_for_subsets": detail,
    }


def _one_path(trade: Any, tape: _Tape) -> dict[str, Any]:
    clock = MIN_1600 if trade.clock == "16:00" else MIN_1500
    key = (trade.e, int(trade.instrument_id), clock)
    exit_key = (trade.e1, int(trade.instrument_id), clock)
    ten = (trade.e1, int(trade.instrument_id), MIN_1000)
    prior = tape.priors.get((trade.e, int(trade.instrument_id), clock))
    entry = tape.indexed[key]
    exit_ = tape.indexed[exit_key]
    last_minute, last_close = tape.lasts[(trade.e, int(trade.instrument_id))]
    ten_bar = tape.indexed.get(ten)
    same = _yield_bp(int(trade.side), entry[0], last_close)
    to_ten = math.nan if ten_bar is None else _yield_bp(int(trade.side), last_close, ten_bar[0])
    after = math.nan if ten_bar is None else _yield_bp(int(trade.side), ten_bar[0], exit_[0])
    tick = tape.tick_of(tape.instruments, int(trade.instrument_id), str(trade.contract), trade.e)
    entry_range_ticks = (entry[1] - entry[2]) / tick
    exit_range_ticks = (exit_[1] - exit_[2]) / tick
    half_range_bp = 0.5 * (
        _yield_bp(1, entry[0], entry[0] + (entry[1] - entry[2]))
        + _yield_bp(1, exit_[0], exit_[0] + (exit_[1] - exit_[2]))
    )
    median = float(tape.minute_median.get(clock, math.nan))
    volume_ratio = (
        float(entry[4] / median) if median and math.isfinite(median) and median > 0 else math.nan
    )
    return {
        "month": trade.month,
        "window": trade.window,
        "clock": trade.clock,
        "e": trade.e,
        "e1": trade.e1,
        "gross_bp": float(trade.gross_bp),
        "net_bp": float(trade.net_bp),
        "side": int(trade.side),
        "roll_entry": bool(int(trade.front_on_e) != int(trade.instrument_id)),
        "same_session_bp": same,
        "to_1000_bp": to_ten,
        "after_1000_bp": after,
        "leg_sum_bp": math.nan if ten_bar is None else same + to_ten + after,
        "no_post_mark_trade": last_minute <= clock,
        "entry_range_ticks": float(entry_range_ticks),
        "exit_range_ticks": float(exit_range_ticks),
        "half_range_cost_bp": float(half_range_bp),
        "entry_volume_ratio": volume_ratio,
        "entry_volume_zero": bool(entry[4] == 0),
        "minutes_since_prior": math.nan if prior is None else float(clock - prior[0]),
        "open_equals_prior_close": bool(prior is not None and entry[0] == prior[1]),
        "calendar_gap_days": int((trade.e1 - trade.e).days),
    }


def _liquidity_block(part: pd.DataFrame) -> dict[str, float | int]:
    if part.empty:
        return {"n": 0}
    entry_ticks = part["entry_range_ticks"].to_numpy(dtype=np.float64)
    half = part["half_range_cost_bp"].to_numpy(dtype=np.float64)
    net_half = part["gross_bp"].to_numpy(dtype=np.float64) - half
    return {
        "n": len(part),
        "median_entry_range_ticks": float(np.nanmedian(entry_ticks)),
        "median_exit_range_ticks": float(np.nanmedian(part["exit_range_ticks"])),
        "share_entry_range_gt_1_tick": float(np.mean(entry_ticks > 1)),
        "share_entry_range_gt_2_ticks": float(np.mean(entry_ticks > 2)),
        "median_entry_volume_ratio_vs_front_minute": float(
            np.nanmedian(part["entry_volume_ratio"])
        ),
        "net_at_half_bar_range": series_stats(net_half),
        "share_roll_entry": float(part["roll_entry"].mean()),
        "share_no_trade_after_mark": float(part["no_post_mark_trade"].mean()),
        "median_minutes_since_prior_bar": float(np.nanmedian(part["minutes_since_prior"])),
        "share_open_equals_prior_close": float(part["open_equals_prior_close"].mean()),
    }


def _roll_block(detail: pd.DataFrame) -> dict[str, Any]:
    roll = detail.loc[detail["roll_entry"]]
    other = detail.loc[~detail["roll_entry"]]
    return {
        "n_roll_entry": len(roll),
        "roll_median_entry_volume_ratio": (
            float(np.nanmedian(roll["entry_volume_ratio"])) if len(roll) else math.nan
        ),
        "other_median_entry_volume_ratio": (
            float(np.nanmedian(other["entry_volume_ratio"])) if len(other) else math.nan
        ),
        "roll_median_entry_range_ticks": (
            float(np.nanmedian(roll["entry_range_ticks"])) if len(roll) else math.nan
        ),
        "other_median_entry_range_ticks": (
            float(np.nanmedian(other["entry_range_ticks"])) if len(other) else math.nan
        ),
        "net_without_roll_entries": {
            window: series_stats(
                other.loc[other["window"].eq(window), "net_bp"].to_numpy(dtype=np.float64)
            )
            for window in ("development", "validation")
        },
    }


def _all_session_minute(bars: pd.DataFrame) -> dict[str, float]:
    front = bars.loc[bars["is_front"].astype(bool)]
    out: dict[str, float] = {}
    for minute, label in ((MIN_1500, "15:00"), (MIN_1600, "16:00")):
        part = front.loc[front["minute"].eq(minute)]
        range_ticks_proxy = (part["high"] - part["low"]) / part["open"].where(part["open"] != 0)
        # Range over price, in bp of price, avoids publishing a tick schedule. Times 1e4.
        out[f"{label}_median_volume"] = float(part["volume"].median())
        out[f"{label}_median_range_price_bp"] = float((1e4 * range_ticks_proxy).median())
        out[f"{label}_n"] = float(len(part))
    return out


def session_spans(h1: pd.DataFrame, sessions: list[date]) -> dict[str, Any]:
    """Trades that skip a session, span a weekend, or are not the month's last session."""
    index = {day: i for i, day in enumerate(sessions)}
    between = []
    for entry, exit_ in zip(h1["e"], h1["e1"], strict=True):
        if entry not in index or exit_ not in index:
            between.append(-1)
        else:
            between.append(index[exit_] - index[entry] - 1)
    gap = np.asarray(between, dtype=int)
    calendar = np.asarray([(b - a).days for a, b in zip(h1["e"], h1["e1"], strict=True)], dtype=int)
    last_of_month = _last_session_flag(h1, sessions)
    net = h1["net_bp"].to_numpy(dtype=np.float64)
    windows = h1["window"].to_numpy()
    friday = np.asarray([day.weekday() == 4 for day in h1["e"]], dtype=bool)

    def subset(mask: np.ndarray) -> dict[str, Any]:
        return {
            window: series_stats(net[(windows == window) & mask])
            for window in ("development", "validation")
        }

    return {
        "trades_skipping_a_session": int((gap > 0).sum()),
        "trades_missing_from_session_list": int((gap < 0).sum()),
        "calendar_gap_days_counts": {
            str(key): int(count)
            for key, count in zip(*np.unique(calendar, return_counts=True), strict=True)
        },
        "net_when_next_session": subset(gap == 0),
        "net_when_session_skipped": subset(gap > 0),
        "net_when_calendar_gap_1": subset(calendar == 1),
        "net_when_calendar_gap_ge_3": subset(calendar >= 3),
        "net_friday_entry": subset(friday),
        "net_not_friday_entry": subset(~friday),
        "e_is_not_last_session_of_month": int((~last_of_month).sum()),
        "net_drop_non_last_session": subset(last_of_month),
        "skipped_or_early_months": h1.loc[(gap > 0) | (~last_of_month), "month"]
        .astype(str)
        .tolist(),
    }


def _last_session_flag(h1: pd.DataFrame, sessions: list[date]) -> np.ndarray:
    by_month: dict[tuple[int, int], date] = {}
    for day in sessions:
        by_month[(day.year, day.month)] = day
    return np.asarray([by_month.get((day.year, day.month)) == day for day in h1["e"]], dtype=bool)


def quality_and_condition(h1: pd.DataFrame, bars: pd.DataFrame) -> dict[str, Any]:
    """Quality-file flags and Databento condition labels on E and E+1, plus the MDP2 split."""
    quality = pd.read_csv(emr1.study_dir() / "quality.csv")
    touched = _quality_touching(quality, h1)
    degraded, condition_info = _condition_dates(emr1.study_dir() / "dataset_condition.parquet")
    dates = set(h1["e"]).union(set(h1["e1"]))
    degraded_hits = sorted(day for day in dates if day in degraded)
    mask = h1["e"].map(lambda day: day in degraded) | h1["e1"].map(lambda day: day in degraded)
    mdp = h1["e"].map(lambda day: day <= MDP2_END).to_numpy()
    net = h1["net_bp"].to_numpy(dtype=np.float64)
    windows = h1["window"].to_numpy()
    flagged = _isolated_clock_bars(h1, bars)
    return {
        "quality_rows_touching_trades": touched,
        "condition_file": condition_info,
        "degraded_condition_dates_on_e_or_e1": [day.isoformat() for day in degraded_hits],
        "net_without_degraded_condition_days": {
            window: series_stats(net[(windows == window) & ~mask.to_numpy()])
            for window in ("development", "validation")
        },
        "mdp2_through_2015_11_19": {
            "inside": {
                window: series_stats(net[(windows == window) & mdp])
                for window in ("development", "validation")
            },
            "after": {
                window: series_stats(net[(windows == window) & ~mdp])
                for window in ("development", "validation")
            },
        },
        "flagged_clock_bars": flagged,
    }


def _quality_touching(quality: pd.DataFrame, h1: pd.DataFrame) -> list[dict[str, Any]]:
    rows = []
    trade_days = [
        (month, entry, exit_)
        for month, entry, exit_ in zip(h1["month"], h1["e"], h1["e1"], strict=True)
    ]
    for record in quality.itertuples(index=False):
        if record.root not in {"*", "ZF", "ZN", "ES"}:
            continue
        start, end = date.fromisoformat(record.date_from), date.fromisoformat(record.date_to)
        if end < date(2010, 6, 1) or start > VAL_END:
            continue
        months = [
            month
            for month, entry, exit_ in trade_days
            if start <= entry <= end or start <= exit_ <= end
        ]
        if months or record.action == "exclude":
            rows.append(
                {
                    "date_from": record.date_from,
                    "date_to": record.date_to,
                    "root": record.root,
                    "action": record.action,
                    "reason": record.reason,
                    "trade_months": months,
                }
            )
    return rows


def _condition_dates(path: Path) -> tuple[set[date], dict[str, Any]]:
    """Degraded dates on or before the validation end, plus the file's in-sample labels.

    Dates after the validation end are not counted. The file can contain later rows; they are
    not part of this check.
    """
    if not path.is_file():
        return set(), {"present": False}
    frame = pd.read_parquet(path)
    columns = {name.lower(): name for name in frame.columns}
    date_name = columns.get("date") or columns.get("day") or columns.get("ts")
    condition_name = columns.get("condition") or columns.get("status")
    info: dict[str, Any] = {"present": True, "columns": [str(name) for name in frame.columns]}
    if date_name is None or condition_name is None:
        info["usable"] = False
        return set(), info
    dates = pd.to_datetime(frame[date_name]).dt.date
    labels = frame[condition_name].astype(str)
    in_sample = dates.map(lambda day: day <= VAL_END)
    counts = labels.loc[in_sample].str.lower().value_counts()
    info["usable"] = True
    info["in_sample_label_counts"] = {str(key): int(value) for key, value in counts.items()}
    bad = in_sample & labels.str.lower().str.contains("degrad")
    return set(dates.loc[bad]), info


def _isolated_clock_bars(h1: pd.DataFrame, bars: pd.DataFrame) -> list[dict[str, Any]]:
    """Clock-bar context for the quality-file days the studies still trade."""
    watched = {date(2020, 2, 28), date(2020, 6, 30), date(2020, 2, 27), date(2014, 10, 3)}
    front = bars.loc[bars["is_front"].astype(bool) & bars["session_date"].isin(watched)]
    out = []
    for day, group in front.groupby("session_date", sort=True):
        minutes = set(group["minute"].astype(int))
        clock = MIN_1500 if MIN_1500 in minutes else (MIN_1600 if MIN_1600 in minutes else None)
        bar = None if clock is None else group.loc[group["minute"].eq(clock)].iloc[0]
        prev = (
            group.loc[group["minute"] < clock].sort_values("minute")
            if clock is not None
            else group.iloc[0:0]
        )
        jump = math.nan
        if bar is not None and not prev.empty:
            jump = 1e4 * (float(bar["open"]) / float(prev.iloc[-1]["close"]) - 1.0) / ZF_DURATION
        trade = h1.loc[h1["e"].eq(day) | h1["e1"].eq(day), "month"]
        out.append(
            {
                "session": day.isoformat() if isinstance(day, date) else str(day),
                "n_front_bars": len(group),
                "has_1500": MIN_1500 in minutes,
                "has_1600": MIN_1600 in minutes,
                "clock_volume": None if bar is None else float(bar["volume"]),
                "jump_from_previous_bar_yield_bp": jump,
                "trade_months": trade.astype(str).tolist(),
            }
        )
    return out


def sleeve_overlap(h1: pd.DataFrame, sessions: list[date]) -> dict[str, Any]:
    """Clock-time overlap with the live sleeves, and P&L correlation before their holdouts.

    FOMC-1 is long from 15:00 on T-2 to 15:00 on T+1. EOM-1 is long from 15:00 on E-3 to 15:00
    on E. EMR-1 is open from its clock on E to the same clock on E+1. A shared timestamp is a
    handoff, not an overlap. Published P&L is used only through 2022-06-30 (EOM-1) and
    2022-12-31 (FOMC-1). EQS-1 decisions stop at 2022-09. No sleeve holdout row is kept.
    """
    index = {day: i for i, day in enumerate(sessions)}
    regular = _regular_days()
    return {
        "fomc1": _clock_overlap(h1, _fomc_holds(regular, index), index, "fomc"),
        "eom1": _clock_overlap(h1, _eom_holds(regular, index), index, "eom"),
        "eqs1": _eqs_corr(h1),
        "ops1": _ops_overlap(h1),
    }


def _regular_days() -> list[date]:
    """EOM-1 trading days: regular sessions that trade to at least 13:00 New York."""
    frame = emr1.sessions()
    days = _date_series(frame["session_date"])
    work = frame.assign(_day=days)
    if "regular" in work.columns:
        work = work.loc[work["regular"].astype(bool)]
    if "last_hm_own_date" in work.columns:
        work = work.loc[work["last_hm_own_date"].astype(str) >= "13:00"]
    return sorted(set(work["_day"].tolist()))


def _shift(regular: list[date], day: date, steps: int) -> date | None:
    """The regular session ``steps`` away from ``day``. None when ``day`` is not regular."""
    try:
        pos = regular.index(day)
    except ValueError:
        return None
    nxt = pos + steps
    if nxt < 0 or nxt >= len(regular):
        return None
    return regular[nxt]


def _coerce_dates(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    """Keep calendar dates as ``datetime.date``. DataFrame construction promotes them."""
    out = frame.copy()
    for col in columns:
        if col in out.columns:
            out[col] = _date_series(out[col])
    return out


def _stamp(index: dict[date, int], day: date, minute: int) -> int | None:
    """Session-index clock. Half-open intervals on this clock do not cross a calendar gap."""
    pos = index.get(day)
    if pos is None:
        return None
    return pos * 1_440 + minute


def _fomc_holds(regular: list[date], index: dict[date, int]) -> pd.DataFrame:
    """Scheduled FOMC-1 windows through 2022-12-31, with that study's net yield bp."""
    calendar = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv")
    calendar = calendar.loc[calendar["scheduled"].astype(int).eq(1)].copy()
    calendar["date"] = pd.to_datetime(calendar["date"]).dt.date
    calendar = calendar.loc[calendar["date"].map(lambda day: day <= FOMC_PNL_END)]
    pnl = pd.read_csv(
        REPO / "research" / "signals" / "FOMC-1" / "claude" / "events_h1.csv",
        usecols=["date", "window", "net_bp"],
    )
    pnl["date"] = pd.to_datetime(pnl["date"]).dt.date
    pnl = pnl.loc[
        pnl["window"].isin(["development", "validation"])
        & pnl["date"].map(lambda day: day <= FOMC_PNL_END)
    ]
    rows = []
    for day in calendar["date"]:
        start, end = _shift(regular, day, -2), _shift(regular, day, 1)
        if start is None or end is None:
            continue
        if _stamp(index, start, MIN_1500) is None or _stamp(index, end, MIN_1500) is None:
            continue
        rows.append(
            {
                "event": day,
                "lo_day": start,
                "lo_min": MIN_1500,
                "hi_day": end,
                "hi_min": MIN_1500,
                "month_key": f"{day.year:04d}-{day.month:02d}",
            }
        )
    holds = _coerce_dates(pd.DataFrame(rows), ("event", "lo_day", "hi_day"))
    if holds.empty:
        return holds
    return holds.merge(
        pnl.rename(columns={"date": "event", "net_bp": "other_net_bp"}),
        on="event",
        how="left",
    )


def _eom_holds(regular: list[date], index: dict[date, int]) -> pd.DataFrame:
    """EOM-1's three-session long. Published net is attached only through 2022-06-30."""
    pnl = pd.read_csv(
        REPO / "research" / "signals" / "EOM-1" / "claude" / "events_zn.csv",
        usecols=["month", "month_end", "window", "net_bp"],
    )
    pnl["month_end"] = pd.to_datetime(pnl["month_end"]).dt.date
    pnl = pnl.loc[
        pnl["window"].isin(["development", "validation"])
        & pnl["month_end"].map(lambda day: day <= EOM_PNL_END)
    ]
    published = {
        _as_date(day): str(month) for month, day in zip(pnl["month"], pnl["month_end"], strict=True)
    }
    by_month: dict[tuple[int, int], date] = {}
    for day in regular:
        if day <= VAL_END:
            by_month[(day.year, day.month)] = day
    rows = []
    replaced = 0
    for key in sorted(by_month):
        exit_ = by_month[key]
        month_key = f"{key[0]:04d}-{key[1]:02d}"
        published_exit = next((day for day, label in published.items() if label == month_key), None)
        if published_exit is not None and published_exit != exit_:
            exit_ = published_exit
            replaced += 1
        start = _shift(regular, exit_, -3)
        if (
            start is None
            or _stamp(index, start, MIN_1500) is None
            or _stamp(index, exit_, MIN_1500) is None
        ):
            continue
        rows.append(
            {
                "event": exit_,
                "lo_day": start,
                "lo_min": MIN_1500,
                "hi_day": exit_,
                "hi_min": MIN_1500,
                "month_key": month_key,
            }
        )
    holds = _coerce_dates(pd.DataFrame(rows), ("event", "lo_day", "hi_day"))
    if holds.empty:
        return holds
    merged = holds.merge(
        pnl.rename(columns={"month": "month_key", "net_bp": "other_net_bp"}),
        on="month_key",
        how="left",
    )
    merged.attrs["published_exit_replacements"] = replaced
    return merged


def _score_trade(
    trade: Any,
    index: dict[date, int],
    lo: np.ndarray,
    hi: np.ndarray,
    pack: tuple[np.ndarray, np.ndarray, np.ndarray],
) -> dict[str, Any]:
    """One EMR trade against every sleeve hold. A shared endpoint is not an overlap."""
    other, events, exit_days = pack
    clock = MIN_1600 if trade.clock == "16:00" else MIN_1500
    start = _stamp(index, trade.e, clock)
    end = _stamp(index, trade.e1, clock)
    blank: dict[str, Any] = {
        "overlap": False,
        "klass": None,
        "overlap_pair": None,
        "without_pnl": False,
        "touch": False,
        "later": False,
        "handoff_pair": None,
    }
    if start is None or end is None or end <= start:
        return blank
    live = (start < hi) & (lo < end)
    touch = start == hi
    later = np.fromiter(
        (trade.e == day and start > at for day, at in zip(exit_days, hi, strict=True)),
        dtype=bool,
        count=len(hi),
    )
    klass = None
    overlap_pair = None
    without = False
    if live.any():
        hit_events = set(events[live])
        if trade.e in hit_events:
            klass = "event_on_e"
        elif trade.e1 in hit_events:
            klass = "event_on_e1"
        else:
            klass = "other_overlap"
        known = other[live]
        known = known[np.isfinite(known)]
        if known.size == 0:
            without = True
        else:
            overlap_pair = (str(trade.window), float(trade.net_bp), float(known.sum()))
    handoff_pair = None
    hand = touch | later
    if hand.any():
        known = other[hand]
        known = known[np.isfinite(known)]
        if known.size:
            handoff_pair = (str(trade.window), float(trade.net_bp), float(known.sum()))
    return {
        "overlap": bool(live.any()),
        "klass": klass,
        "overlap_pair": overlap_pair,
        "without_pnl": without,
        "touch": bool(touch.any()),
        "later": bool(later.any()),
        "handoff_pair": handoff_pair,
    }


def _clock_overlap(
    h1: pd.DataFrame, holds: pd.DataFrame, index: dict[date, int], kind: str
) -> dict[str, Any]:
    """Positive-length overlap, mark handoff, and P&L correlation on each."""
    if holds.empty:
        return {"clock_overlap_trades": 0}
    replacements = int(holds.attrs.get("published_exit_replacements", 0))
    lo_raw = [
        _stamp(index, day, minute)
        for day, minute in zip(holds["lo_day"], holds["lo_min"], strict=True)
    ]
    hi_raw = [
        _stamp(index, day, minute)
        for day, minute in zip(holds["hi_day"], holds["hi_min"], strict=True)
    ]
    keep = [
        start is not None and end is not None and end > start
        for start, end in zip(lo_raw, hi_raw, strict=True)
    ]
    holds = holds.loc[keep].reset_index(drop=True)
    lo = np.asarray([stamp for stamp, flag in zip(lo_raw, keep, strict=True) if flag], dtype=int)
    hi = np.asarray([stamp for stamp, flag in zip(hi_raw, keep, strict=True) if flag], dtype=int)
    if holds.empty:
        return {"clock_overlap_trades": 0}
    other = (
        holds["other_net_bp"].to_numpy(dtype=np.float64)
        if "other_net_bp" in holds.columns
        else np.full(len(holds), np.nan)
    )
    events = holds["event"].to_numpy()
    overlap_pairs: list[tuple[str, float, float]] = []
    handoff_pairs: list[tuple[str, float, float]] = []
    classes = {"event_on_e": 0, "event_on_e1": 0, "other_overlap": 0}
    n_overlap = 0
    n_touch = 0
    n_later_same_session = 0
    n_overlap_without_pnl = 0
    exit_days = holds["hi_day"].to_numpy()
    for trade in h1.itertuples(index=False):
        scored = _score_trade(trade, index, lo, hi, (other, events, exit_days))
        n_overlap += int(scored["overlap"])
        if scored["klass"] is not None:
            classes[str(scored["klass"])] += 1
        if scored["overlap_pair"] is not None:
            overlap_pairs.append(scored["overlap_pair"])
        n_overlap_without_pnl += int(scored["without_pnl"])
        n_touch += int(scored["touch"])
        n_later_same_session += int(scored["later"])
        if scored["handoff_pair"] is not None:
            handoff_pairs.append(scored["handoff_pair"])
    same_month = _same_month_corr(h1, holds, kind)
    return {
        "holds": len(holds),
        "published_exit_replacements": replacements,
        "clock_overlap_trades": n_overlap,
        "overlap_class_counts": classes,
        "overlaps_without_published_pnl": n_overlap_without_pnl,
        "trades_that_start_at_the_other_exit": n_touch,
        "trades_that_start_later_the_same_session": n_later_same_session,
        "pnl_corr_on_clock_overlap": _corr_pairs(overlap_pairs),
        "pnl_corr_on_handoff": _corr_pairs(handoff_pairs),
        "same_month_pnl_corr": same_month,
    }


def _corr_pairs(pairs: list[tuple[str, float, float]]) -> dict[str, Any]:
    """Pearson correlation of the two P&L columns, by EMR window."""
    out: dict[str, Any] = {}
    for window in ("development", "validation"):
        sample = [(left, right) for name, left, right in pairs if name == window]
        if len(sample) < 3:
            out[window] = {"n_joint_with_pnl": len(sample), "corr": math.nan}
            continue
        xs = np.asarray([left for left, _ in sample], dtype=np.float64)
        ys = np.asarray([right for _, right in sample], dtype=np.float64)
        out[window] = {"n_joint_with_pnl": len(sample), "corr": float(np.corrcoef(xs, ys)[0, 1])}
    return out


def _same_month_corr(h1: pd.DataFrame, holds: pd.DataFrame, kind: str) -> dict[str, Any]:
    """Correlation of EMR's session with the sleeve's published P&L in the same month."""
    if "month_key" not in holds.columns or "other_net_bp" not in holds.columns:
        return {}
    other = holds.loc[holds["other_net_bp"].notna(), ["month_key", "other_net_bp"]]
    if kind == "fomc":
        other = other.groupby("month_key", sort=False)["other_net_bp"].sum().reset_index()
    else:
        other = other.drop_duplicates("month_key")
    merged = h1.assign(month_key=h1["month"].astype(str)).merge(other, on="month_key", how="inner")
    out: dict[str, Any] = {"n_months": len(merged)}
    for window in ("development", "validation"):
        part = merged.loc[merged["window"].eq(window)]
        if len(part) < 3:
            out[window] = {"n": len(part), "corr": math.nan}
            continue
        out[window] = {
            "n": len(part),
            "corr": float(np.corrcoef(part["net_bp"], part["other_net_bp"])[0, 1]),
        }
    return out


def _eqs_corr(h1: pd.DataFrame) -> dict[str, Any]:
    """EQS-1's three-month book, decisions through 2022-09, against the same EMR month."""
    book = pd.read_csv(REPO / "research" / "signals" / "EQS-1" / "codex" / "book.csv")
    book = book.loc[book["window"].isin(["development", "validation"])].copy()
    book["book_month"] = book["book_month"].astype(str)
    book = book.loc[book["book_month"] <= "2022-09"]
    merged = h1.assign(month=h1["month"].astype(str)).merge(
        book.loc[:, ["book_month", "window", "exposure_units", "net_bp"]].rename(
            columns={"book_month": "month", "window": "eqs_window", "net_bp": "eqs_net_bp"}
        ),
        on="month",
        how="inner",
    )
    out: dict[str, Any] = {
        "n_months": len(merged),
        "note": (
            "EQS-1 net is the three-month STIR book for that decision month, "
            "not the shared session."
        ),
    }
    for window in ("development", "validation"):
        part = merged.loc[merged["window"].eq(window)]
        if len(part) < 3:
            out[window] = {"n": len(part), "corr": math.nan}
            continue
        out[window] = {
            "n": len(part),
            "corr_same_month": float(np.corrcoef(part["net_bp"], part["eqs_net_bp"])[0, 1]),
            "months_emr_long_and_eqs_open": int(
                ((part["side"] == 1) & (part["exposure_units"] > 0)).sum()
            ),
            "months_eqs_open": int((part["exposure_units"] > 0).sum()),
        }
    return out


def _ops_overlap(h1: pd.DataFrame) -> dict[str, Any]:
    """Days shared with OPS-1's published pairs. The table has gross bp, not the desk net."""
    path = REPO / "research" / "signals" / "OPS-1" / "claude" / "results.json"
    if not path.is_file():
        return {"correlation": None, "reason": "OPS-1 claude results.json is absent"}
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("pairs_table")
    if not isinstance(rows, list):
        return {"correlation": None, "reason": "OPS-1 claude results have no pairs_table"}
    frame = pd.DataFrame(rows)
    if not {"date", "window", "gross_bp"}.issubset(frame.columns):
        return {"correlation": None, "reason": "OPS-1 pairs_table lacks date, window or gross_bp"}
    frame = frame.loc[frame["window"].isin(["development", "validation"])].copy()
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    frame = frame.loc[frame["date"].map(lambda day: day <= VAL_END)]
    by_day = frame.groupby("date", sort=False)["gross_bp"].sum()
    op_days = set(by_day.index)
    pairs: list[tuple[str, float, float]] = []
    n_share = 0
    for trade in h1.itertuples(index=False):
        shared = [day for day in op_days if trade.e <= day <= trade.e1]
        if not shared:
            continue
        n_share += 1
        pairs.append(
            (str(trade.window), float(trade.net_bp), float(sum(by_day[day] for day in shared)))
        )
    return {
        "published_pair_rows": len(frame),
        "operation_days": len(op_days),
        "trades_whose_hold_contains_an_operation_day": n_share,
        "pnl_note": (
            "OPS gross bp summed on operation dates inside E..E+1. "
            "The published table has no desk net."
        ),
        "pnl_corr": _corr_pairs(pairs),
    }


def subset_stats(h1: pd.DataFrame, mask: pd.Series) -> dict[str, Any]:
    """Net statistics on the rows where ``mask`` is true, by window."""
    kept = h1.loc[mask]
    return {
        window: _net_stats(_by_window(kept, window)) for window in ("development", "validation")
    }


def first_session_split(h1: pd.DataFrame, sessions: list[date]) -> dict[str, Any]:
    """E+1 is the first session of its calendar month (ISM day is that session) or a later one."""
    first: dict[tuple[int, int], date] = {}
    for day in sessions:
        first.setdefault((day.year, day.month), day)
    is_first = np.asarray([first.get((day.year, day.month)) == day for day in h1["e1"]], dtype=bool)
    return {
        "e1_is_first_session_of_its_month": subset_stats(h1, pd.Series(is_first, index=h1.index)),
        "e1_is_later": subset_stats(h1, pd.Series(~is_first, index=h1.index)),
        "n_e1_inside_entry_month": int(
            sum(
                a.year == b.year and a.month == b.month
                for a, b in zip(h1["e"], h1["e1"], strict=True)
            )
        ),
    }


def benchmark_split(h1: pd.DataFrame) -> dict[str, Any]:
    """Constant short versus the sign's contribution. H1 minus the short is zero on short months."""
    cost = (h1["gross_bp"] - h1["net_bp"]).to_numpy(dtype=np.float64)
    short_net = -h1["long_bp"].to_numpy(dtype=np.float64) - cost
    signed = h1["net_bp"].to_numpy(dtype=np.float64) - short_net
    windows = h1["window"].to_numpy()
    out: dict[str, Any] = {}
    for window in ("development", "validation"):
        mask = windows == window
        part = h1.loc[mask]
        out[window] = {
            "h1_net": series_stats(part["net_bp"].to_numpy(dtype=np.float64)),
            "constant_short_net": series_stats(short_net[mask]),
            "h1_minus_short_net": series_stats(signed[mask]),
            "long_net": series_stats(
                part.loc[part["side"].eq(1), "net_bp"].to_numpy(dtype=np.float64)
            ),
            "short_net": series_stats(
                part.loc[part["side"].eq(-1), "net_bp"].to_numpy(dtype=np.float64)
            ),
            "n_long": int((part["side"] == 1).sum()),
            "n_short": int((part["side"] == -1).sum()),
        }
    return out


def clock_block(h1: pd.DataFrame, r0: pd.DataFrame, cost_bp: float) -> dict[str, Any]:
    """H1 against the 15:00 clock (R0) on the same months. The post-2021 block is the difference."""
    kept = r0.loc[r0["reason"].isna(), ["month", "gross_bp"]]
    r0_net = kept.assign(r0_net=lambda frame: frame["gross_bp"] - cost_bp)
    joined = h1.merge(r0_net.loc[:, ["month", "r0_net"]], on="month", how="left")
    late = joined.loc[joined["month"].astype(str) >= "2021-01"]
    early_mask = joined["window"].eq("validation") & joined["month"].astype(str).lt("2021-01")
    early_val = joined.loc[early_mask]
    jan = joined.loc[joined["month"].astype(str).eq("2021-01")]
    dec = joined.loc[joined["month"].astype(str).eq("2020-12")]
    return {
        "validation_h1": _net_stats(_by_window(joined, "validation")),
        "validation_r0_15h": series_stats(
            joined.loc[joined["window"].eq("validation"), "r0_net"].to_numpy(dtype=np.float64)
        ),
        "validation_24m_through_2020": series_stats(early_val["net_bp"].to_numpy(dtype=np.float64)),
        "from_2021_01_h1": series_stats(late["net_bp"].to_numpy(dtype=np.float64)),
        "from_2021_01_r0": series_stats(late["r0_net"].to_numpy(dtype=np.float64)),
        "sign_disagreements_h1_vs_r0_from_2021": _sign_diff_count(late, r0),
        "january_2021_e_prev": None if jan.empty else jan.iloc[0]["e_prev"].isoformat(),
        "december_2020_e": None if dec.empty else dec.iloc[0]["e"].isoformat(),
    }


def _sign_diff_count(late: pd.DataFrame, r0: pd.DataFrame) -> int:
    other = r0.set_index("month")["x_pct"]
    signs = [
        np.sign(x) != np.sign(other.get(month, np.nan))
        for month, x in zip(late["month"], late["x_pct"], strict=True)
    ]
    return int(sum(signs))


def pre10_identity(h1: pd.DataFrame) -> dict[str, float]:
    """The 10:00 split should add to the gross, up to a remainder the studies store."""
    both = h1.loc[h1["pre10_bp"].notna() & h1["post10_bp"].notna()]
    gap = (both["pre10_bp"] + both["post10_bp"] - both["gross_bp"]).abs()
    widest = float(gap.max()) if len(both) else math.nan
    return {"n": float(len(both)), "max_abs_pre_plus_post_minus_gross_bp": widest}


def quarter_split(h1: pd.DataFrame) -> dict[str, Any]:
    """Quarter-end months (March, June, September, December) against the other months."""
    end = h1["e"].map(lambda day: day.month in {3, 6, 9, 12})
    return {"quarter_end": subset_stats(h1, end), "other_months": subset_stats(h1, ~end)}


def duration_invariance(h1: pd.DataFrame) -> dict[str, Any]:
    """A constant duration rescales gross and a proportional cost, so the t is unchanged."""
    gross = h1["gross_bp"].to_numpy(dtype=np.float64)
    cost = (h1["gross_bp"] - h1["net_bp"]).to_numpy(dtype=np.float64)
    windows = h1["window"].to_numpy()
    out: dict[str, Any] = {}
    for duration in (3.5, 4.1, 5.0):
        scale = ZF_DURATION / duration
        net = gross * scale - cost * scale
        out[str(duration)] = {
            window: series_stats(net[windows == window]) for window in ("development", "validation")
        }
    return out


def ledger_hygiene(h1: pd.DataFrame) -> dict[str, int]:
    """Shared sign, order and uniqueness checks on the rebuilt H1 ledger."""
    implied = np.where(h1["x_pct"].to_numpy(dtype=np.float64) > 0, -1, 1)
    entry = list(h1["e"])
    exit_ = list(h1["e1"])
    backward = sum(left >= right for left, right in zip(entry, exit_, strict=True))
    disordered = sum(left >= right for left, right in itertools.pairwise(entry))
    return {
        "duplicate_months": int(h1["month"].duplicated().sum()),
        "side_disagrees_with_minus_sign_x": int((h1["side"].to_numpy() != implied).sum()),
        "entry_after_exit": int(backward),
        "entry_dates_not_strictly_increasing": int(disordered),
    }


def regime_table(h1: pd.DataFrame) -> dict[str, Any]:
    """PROCESS.md section 2c regimes that fall inside development and validation."""
    bands = (
        ("2010-2015", date(2010, 1, 1), date(2015, 12, 31)),
        ("2016-2018", date(2016, 1, 1), date(2018, 12, 31)),
        ("2019-2021", date(2019, 1, 1), date(2021, 12, 31)),
        ("2022-2023-02", date(2022, 1, 1), VAL_END),
    )
    out: dict[str, Any] = {}
    for name, start, end in bands:
        mask = h1["e"].map(lambda day, lo=start, hi=end: lo <= day <= hi)
        out[name] = _net_stats(h1.loc[mask])
    return out


def run() -> dict[str, Any]:
    """Run every check and return the aggregate document."""
    claude_path = REPO / "research" / "signals" / "EMR-1" / "claude" / "study.py"
    codex_path = REPO / "research" / "signals" / "EMR-1" / "codex" / "study.py"
    claude = _load_module("emr1_claude_study", claude_path)
    codex = _load_module("emr1_codex_study", codex_path)
    zf = emr1.bars_1m("ZF")
    zn_bars = emr1.bars_1m("ZN")
    es = emr1.xbars_1m("ES")
    start, end = date(2010, 7, 1), VAL_END
    claude_h1 = claude.emr1_trades(
        zf, es, root="ZF", clock="registered", es_mark="clock-5", start=start, end=end
    )
    claude_r0 = claude.emr1_trades(
        zf, es, root="ZF", clock="15:00", es_mark="14:55", start=start, end=end
    )
    claude_zn = claude.emr1_trades(
        zn_bars, es, root="ZN", clock="registered", es_mark="clock-5", start=start, end=end
    )
    codex_h1 = codex.emr1_trades(
        zf, es, root="ZF", clock="registered", es_mark="clock-5", start=start, end=end
    )
    cost_bp = float(claude.desk_trade_cost_bp(emr1.study_dir() / "desk_cost.toml", "ZF"))
    h1 = _prepare_trades(claude_h1, cost_bp=cost_bp)
    marks = claude.build_marks(zf, es)
    zf_n = normalize_bars(zf)
    sessions = sorted(set(zf_n["session_date"]))
    indexed = clock_index(zf_n)
    lasts = last_bar(zf_n)
    priors = prior_to_clock(zf_n)
    medians = front_minute_median(zf_n)
    instruments = emr1.instruments()
    tape = _Tape(
        indexed=indexed,
        lasts=lasts,
        priors=priors,
        minute_median=medians,
        instruments=instruments,
        tick_of=claude.tick_of,
    )
    path = path_and_liquidity(h1, zf_n, tape)
    detail = path.pop("detail_for_subsets")
    base = {window: _net_stats(_by_window(h1, window)) for window in ("development", "validation")}
    return {
        "sample": {
            "development_trades": int((h1["window"] == "development").sum()),
            "validation_trades": int((h1["window"] == "validation").sum()),
            "first_e": h1["e"].iloc[0].isoformat(),
            "last_e": h1["e"].iloc[-1].isoformat(),
            "baseline_net": base,
            "baseline_gross": {
                window: series_stats(_by_window(h1, window)["gross_bp"].to_numpy(dtype=np.float64))
                for window in ("development", "validation")
            },
        },
        "hygiene": ledger_hygiene(h1),
        "agreement": agreement(h1, codex_h1),
        "baseline_vs_iid": base,
        "duration_constant_invariance": duration_invariance(h1),
        "level_exposure": level_exposure(h1, claude_zn),
        "benchmark": benchmark_split(h1),
        "clock": clock_block(h1, claude_r0, cost_bp),
        "concentration_development": concentration(_by_window(h1, "development")),
        "concentration_validation": concentration(_by_window(h1, "validation")),
        "session_spans": session_spans(h1, sessions),
        "first_session_split": first_session_split(h1, sessions),
        "quarter_split": quarter_split(h1),
        "regimes": regime_table(h1),
        "es_gap": es_gap_check(h1, marks),
        "pre10_adds_to_gross": pre10_identity(h1),
        "path_and_liquidity": path,
        "half_range_net_by_window": {
            window: series_stats(
                (
                    detail.loc[detail["window"].eq(window), "gross_bp"]
                    - detail.loc[detail["window"].eq(window), "half_range_cost_bp"]
                ).to_numpy(dtype=np.float64)
            )
            for window in ("development", "validation")
        },
        "quality": quality_and_condition(h1, zf_n),
        "sleeves": sleeve_overlap(h1, sessions),
        "january_2021_lookback_note": {
            "rule": (
                "Definition 5 evaluates the previous month end at this month's clock. "
                "January 2021 is the only month where that is not December's own E."
            ),
        },
    }


def main() -> None:
    """Write ``results.json`` and print the baseline, the hedge and the clock block."""
    document = run()
    text = json.dumps(_jsonable(document), indent=2) + "\n"
    (OUT / "results.json").write_text(text, encoding="utf-8")
    headline = {
        "sample": document["sample"],
        "agreement": document["agreement"],
        "benchmark": document["benchmark"],
        "clock": document["clock"],
        "level_dy10_dev": document["level_exposure"]["on_dy10"]["development"],
        "level_zn_dev": document["level_exposure"]["on_same_sign_zn"]["development"],
        "level_zn_val": document["level_exposure"]["on_same_sign_zn"]["validation"],
        "corr": document["level_exposure"]["corr_zf_zn_gross"],
        "concentration_dev_shares": {
            key: document["concentration_development"][key]
            for key in ("best_day_share", "best_five_share", "best_year", "best_year_share")
        },
        "es_gap_flips": document["es_gap"]["sign_flips"],
        "fomc_overlap": document["sleeves"]["fomc1"]["clock_overlap_trades"],
        "eom_overlap": document["sleeves"]["eom1"]["clock_overlap_trades"],
    }
    print(json.dumps(_jsonable(headline), indent=2))


if __name__ == "__main__":
    main()
