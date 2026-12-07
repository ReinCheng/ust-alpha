"""Independent round-one implementation of the EMR-1 pre-registration."""

import csv
import hashlib
import json
import math
from bisect import bisect_left, bisect_right
from dataclasses import asdict, dataclass, fields, replace
from datetime import date
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.testing import assert_frame_equal

from ustalpha.eval import desk_cost
from ustalpha.studies import emr1

NY = ZoneInfo("America/New_York")
FIRST_E = date(2010, 7, 1)
LAST_E = date(2023, 2, 28)
LAST_DEV_E = date(2018, 12, 31)
EXTRACT_START = date(2010, 6, 7)
EXTRACT_END = date(2023, 3, 17)
RUN_ID = "codex-r1-20261206"
PRICE_COLUMNS = ("open", "high", "low", "close")

type Floats = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class RateMark:
    """The UTC start and open in contract points of a selected rates bar."""

    ts: pd.Timestamp
    instrument_id: int
    contract: str
    price: float


@dataclass(frozen=True, slots=True, kw_only=True)
class RateMarks:
    """Exact-clock bars, with separate lookups for the front and any dated contract."""

    by_contract: dict[tuple[date, int, str], RateMark]
    front: dict[date, RateMark]
    front_days: tuple[date, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class EquityMark:
    """The availability of a completed ES bar in UTC and its close in points."""

    ready_ts: pd.Timestamp
    price: float


@dataclass(frozen=True, slots=True, kw_only=True)
class EquityMarks:
    """ES closes at one clock and switches indexed by the first day of the new contract."""

    by_day: dict[date, EquityMark]
    switches: dict[date, tuple[float, float]]

    def return_pct(self, start: date, end: date) -> float:
        """Compound same-contract price ratios from start to end, in percent."""
        switches = [prices for day, prices in self.switches.items() if start < day <= end]
        starts = [self.by_day[start].price, *(new_open for _, new_open in switches)]
        ends = [*(old_close for old_close, _ in switches), self.by_day[end].price]
        # Exact ratios on the tick grid keep a mathematically flat chain at x == 0.
        ratio = math.prod(Fraction(b) / Fraction(a) for a, b in zip(starts, ends, strict=True))
        return float(100 * (ratio - 1))


@dataclass(frozen=True, slots=True, kw_only=True)
class MonthTrade:
    """One decision month, with UTC fill times and signed gross P&L in yield bp."""

    month: str
    clock: str
    e: date | None = None
    e_plus_1: date | None = None
    es_start_session: date | None = None
    signal_ready_ts: pd.Timestamp | None = None
    contract: str | None = None
    instrument_id: int | None = None
    x_pct: float | None = None
    side: int | None = None
    entry_ts: pd.Timestamp | None = None
    exit_ts: pd.Timestamp | None = None
    gross_bp: float | None = None
    exclusion_reason: str | None = None


def _duration(root: str) -> float:
    match root:
        case "ZF":
            return 4.1
        case "ZN":
            return 6.3
        case _:
            raise ValueError(f"EMR-1 does not define a duration for {root!r}")


def _check_bars(bars: pd.DataFrame, required: set[str], label: str) -> None:
    if missing := required.difference(bars.columns):
        raise ValueError(f"{label} bars missing: {sorted(missing)}")
    if bars.empty:
        raise ValueError(f"{label} bars are empty")
    if not isinstance(bars["ts"].dtype, pd.DatetimeTZDtype):
        raise ValueError(f"{label} bars require timezone-aware timestamps")


def _at_minute(bars: pd.DataFrame, hour: int, minute: int, columns: list[str]) -> pd.DataFrame:
    # The extract uses New York clocks at whole-hour UTC offsets throughout its history.
    candidates = bars.loc[bars["ts"].dt.minute.eq(minute), columns]
    local = candidates["ts"].dt.tz_convert(NY)
    at_clock: pd.Series = local.dt.hour.eq(hour) & local.eq(local.dt.floor("min"))
    selected: pd.DataFrame = candidates.loc[at_clock]
    return selected


def _rate_marks(rates: pd.DataFrame, hour: int) -> RateMarks:
    columns = ["ts", "session_date", "instrument_id", "symbol", "open", "is_front"]
    _check_bars(rates, set(columns), "rates")
    selected = _at_minute(rates, hour, 0, columns)
    by_contract: dict[tuple[date, int, str], RateMark] = {}
    front: dict[date, RateMark] = {}
    for ts, session, instrument_id, symbol, price, is_front in selected.itertuples(
        index=False, name=None
    ):
        day = pd.Timestamp(session).date()
        mark = RateMark(
            ts=pd.Timestamp(ts).tz_convert("UTC"),
            instrument_id=int(instrument_id),
            contract=str(symbol),
            price=float(price),
        )
        key = (day, mark.instrument_id, mark.contract)
        if key in by_contract or (is_front and day in front):
            raise ValueError(f"duplicate rates mark on {day} at {hour:02d}:00")
        by_contract[key] = mark
        if is_front:
            front[day] = mark
    return RateMarks(by_contract=by_contract, front=front, front_days=tuple(sorted(front)))


def _equity_switches(es: pd.DataFrame) -> dict[date, tuple[float, float]]:
    # Chronological sessions are contiguous. Each day has one selected ES contract.
    days = es["session_date"].to_numpy()
    day_changes = np.flatnonzero(days[1:] != days[:-1]) + 1
    ids = es["instrument_id"].to_numpy()
    if ((ids[1:] != ids[:-1]) & (days[1:] == days[:-1])).any():
        raise ValueError("ES has multiple instrument ids within a New York date")
    first = es.take(np.r_[0, day_changes])
    last = es.take(np.r_[day_changes - 1, len(es) - 1])
    keys = ["instrument_id", "symbol"]
    if not np.array_equal(first[keys].to_numpy(), last[keys].to_numpy()):
        raise ValueError("ES has multiple contracts within a New York date")
    new = first.iloc[1:]
    old = last.iloc[:-1]
    switches = (new[keys].to_numpy() != old[keys].to_numpy()).any(axis=1)
    return {
        pd.Timestamp(day).date(): (float(old_close), float(new_open))
        for day, old_close, new_open in zip(
            new["session_date"].to_numpy()[switches],
            old["close"].to_numpy()[switches],
            new["open"].to_numpy()[switches],
            strict=True,
        )
    }


def _equity_marks(
    es: pd.DataFrame, hour: int, switches: dict[date, tuple[float, float]]
) -> EquityMarks:
    selected = _at_minute(es, hour - 1, 54, ["ts", "session_date", "close"])
    if selected["session_date"].duplicated().any():
        raise ValueError(f"duplicate ES mark for {hour:02d}:00 rates clock")
    return EquityMarks(
        by_day={
            pd.Timestamp(day).date(): EquityMark(
                ready_ts=pd.Timestamp(ts).tz_convert("UTC") + pd.Timedelta(minutes=1),
                price=float(price),
            )
            for ts, day, price in selected.itertuples(index=False, name=None)
        },
        switches=switches,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketMarks:
    """Marked rates and ES sessions and the last jointly marked session of each month."""

    rates: RateMarks
    equity: EquityMarks
    month_ends: dict[pd.Period, date]


def _market_marks(
    rates: pd.DataFrame, es: pd.DataFrame, clock: str, es_mark: str
) -> dict[str, MarketMarks]:
    _check_bars(es, {"ts", "session_date", "instrument_id", "symbol", "open", "close"}, "ES")
    ordered_es = es if es["ts"].is_monotonic_increasing else es.sort_values("ts")
    switches = _equity_switches(ordered_es)
    equity_15 = _equity_marks(ordered_es, 15, switches)
    hours = (15,) if clock == "15:00" else (15, 16)
    output: dict[str, MarketMarks] = {}
    for hour in hours:
        rm = _rate_marks(rates, hour)
        eq = equity_15 if hour == 15 or es_mark == "14:55" else _equity_marks(es, hour, switches)
        month_ends = {pd.Period(day, freq="M"): day for day in rm.front_days if day in eq.by_day}
        output[f"{hour:02d}:00"] = MarketMarks(rates=rm, equity=eq, month_ends=month_ends)
    return output


def _trade_clock(month: pd.Period, mode: str) -> str:
    return "16:00" if mode == "registered" and (month.year, month.month) >= (2021, 1) else "15:00"


def _month_trade(month: pd.Period, clock: str, market: MarketMarks, duration: float) -> MonthTrade:
    e = market.month_ends.get(month)
    row = MonthTrade(month=str(month), clock=clock, e=e)
    if e is None:
        return replace(row, exclusion_reason="no_joint_month_end_mark")
    rates, equity = market.rates, market.equity
    next_index = bisect_right(rates.front_days, e)
    e_plus_1 = rates.front_days[next_index] if next_index < len(rates.front_days) else None
    previous = market.month_ends.get(month - 1)
    row = replace(row, e_plus_1=e_plus_1, es_start_session=previous)
    if previous is None:
        return replace(row, exclusion_reason="no_previous_month_mark")
    x_pct = equity.return_pct(previous, e)
    side = int(x_pct < 0) - int(x_pct > 0)
    row = replace(row, x_pct=x_pct, side=side, signal_ready_ts=equity.by_day[e].ready_ts)
    if side == 0:
        return replace(row, exclusion_reason="zero_es_return")
    if e_plus_1 is None:
        return replace(row, exclusion_reason="no_next_front_mark")
    exit_ = rates.front[e_plus_1]
    row = replace(row, contract=exit_.contract, instrument_id=exit_.instrument_id, exit_ts=exit_.ts)
    entry = rates.by_contract.get((e, exit_.instrument_id, exit_.contract))
    if entry is None:
        return replace(row, exclusion_reason="no_entry_mark_in_exit_front")
    if equity.by_day[e].ready_ts + pd.Timedelta(minutes=5) > entry.ts or entry.ts >= exit_.ts:
        raise ValueError(f"signal or fill timestamps out of order for {month}")
    gross_bp = side * 1e4 * (exit_.price / entry.price - 1) / duration
    return replace(row, entry_ts=entry.ts, gross_bp=gross_bp)


def emr1_trades(
    rates: pd.DataFrame,
    es: pd.DataFrame,
    *,
    root: str,
    clock: str,
    es_mark: str,
    start: date,
    end: date,
) -> pd.DataFrame:
    """Construct the registered monthly trade ledger from extract-format one-minute bars.

    Args:
        rates: ZF or ZN bars, including both front and second contract, with UTC interval starts.
        es: ES bars for the selected contract on each New York date, with UTC interval starts.
        root: CME outright root, ZF or ZN, matching the supplied rates bars.
        clock: `registered` for the historical switch or `15:00` for the fixed New York clock.
        es_mark: `clock-5` for the matching mark or `14:55` for the fixed New York ES mark.
        start: Inclusive first eligible E date. Supply prior-month data for the ES anchor.
        end: Inclusive last eligible E date. Supply the next rates mark for the final exit.

    Returns:
        One row per eligible month, including exclusions and missing marks. `x_pct` is the ES
        percentage return available at `signal_ready_ts`. `side` is +1 long, -1 short or 0 flat.
        `entry_ts` and `exit_ts` are UTC bar starts, and `gross_bp` is signed P&L in yield bp.
    """
    if clock not in {"registered", "15:00"} or es_mark not in {"clock-5", "14:55"}:
        raise ValueError(f"unregistered clock or ES mark: {clock!r}, {es_mark!r}")
    if start > end:
        raise ValueError("start must be no later than end")
    duration = _duration(root)
    marks = _market_marks(rates, es, clock, es_mark)
    months = pd.period_range(start, end, freq="M")
    rows = [
        _month_trade(month, hour, marks[hour], duration)
        for month, hour in zip(months, (_trade_clock(m, clock) for m in months), strict=True)
    ]
    frame = pd.DataFrame.from_records(
        [asdict(row) for row in rows if row.e is None or start <= row.e <= end],
        columns=[field.name for field in fields(MonthTrade)],
    )
    return frame.assign(
        entry_ts=pd.to_datetime(frame["entry_ts"], utc=True),
        exit_ts=pd.to_datetime(frame["exit_ts"], utc=True),
        signal_ready_ts=pd.to_datetime(frame["signal_ready_ts"], utc=True),
        instrument_id=frame["instrument_id"].astype("UInt32"),
        side=frame["side"].astype("Int8"),
    )


def _windowed(ledger: pd.DataFrame) -> pd.DataFrame:
    # E is within its calendar month. For rows with no E, retain the intended month's label.
    month_end = pd.to_datetime(ledger["month"]) + pd.offsets.MonthEnd()
    assigned = pd.to_datetime(ledger["e"]).fillna(month_end)
    return ledger.assign(
        window=np.where(assigned.le(pd.Timestamp(LAST_DEV_E)), "development", "validation"),
    )


def _by_window(ledger: pd.DataFrame, sample: str) -> pd.DataFrame:
    return ledger.loc[ledger["window"].eq(sample)]


def _traded(ledger: pd.DataFrame) -> pd.DataFrame:
    return ledger.loc[ledger["exclusion_reason"].isna()]


def _lag(n: int) -> int:
    return int(max(math.floor(4 * (n / 100) ** (2 / 9)), 2))


def _hac_sum(scores: Floats) -> float:
    # Bartlett HAC, without a finite-sample degrees-of-freedom correction.
    center = scores - scores.mean()
    lag = _lag(len(center))
    return float(center @ center) + 2 * sum(
        (1 - k / (lag + 1)) * float(center[k:] @ center[:-k])
        for k in range(1, min(lag, len(center) - 1) + 1)
    )


def _nw_t(values: Floats) -> float | None:
    if len(values) < 2:
        return None
    total = _hac_sum(values)
    return float(values.sum() / math.sqrt(total)) if total > 0 else None


class SeriesStats(TypedDict):
    """Summary of a chronological series of trade P&L in yield bp."""

    n: int
    mean_bp: float | None
    median_bp: float | None
    sd_bp: float | None
    hit_rate: float | None
    nw_t: float | None
    nw_lag: int | None
    annualized_sharpe: float | None
    mean_usd_per_trade: float | None
    annualized_usd_at_12_trades: float | None


def _stats(series: pd.Series) -> SeriesStats:
    values = series.dropna().to_numpy(dtype=np.float64)
    n = len(values)
    mean = float(values.mean()) if n else None
    sd = float(values.std(ddof=1)) if n > 1 else None
    usd = 3000 * mean if mean is not None else None
    return {
        "n": n,
        "mean_bp": mean,
        "median_bp": float(np.median(values)) if n else None,
        "sd_bp": sd,
        "hit_rate": float((values > 0).mean()) if n else None,
        "nw_t": _nw_t(values),
        "nw_lag": _lag(n) if n > 1 else None,
        "annualized_sharpe": math.sqrt(12) * mean / sd if mean is not None and sd else None,
        "mean_usd_per_trade": usd,
        "annualized_usd_at_12_trades": 12 * usd if usd is not None else None,
    }


def _extreme(trades: pd.DataFrame, key: str, *, best: bool) -> dict[str, str | float | None] | None:
    if trades.empty:
        return None
    values = trades[key].to_numpy(dtype=np.float64)
    pos = int(values.argmax() if best else values.argmin())
    row = trades.iloc[pos]
    pnl_bp = float(values[pos])
    return {
        "month": str(row["month"]),
        "e": str(row["e"]),
        "pnl_bp": pnl_bp,
        "mean_without_bp": float((values.sum() - pnl_bp) / (len(values) - 1))
        if len(values) > 1
        else None,
    }


def _full_stats(trades: pd.DataFrame, key: str) -> dict[str, object]:
    years = trades["month"].str[:4]
    stats = _stats(trades[key])
    leave_out = {
        year: _nw_t(trades.loc[years.ne(year), key].to_numpy(dtype=np.float64))
        for year in sorted(years.unique())
    }
    ts = [t for t in leave_out.values() if t is not None]
    return {
        **stats,
        "best_trade": _extreme(trades, key, best=True),
        "worst_trade": _extreme(trades, key, best=False),
        "leave_one_year_out_nw_t_range": [min(ts), max(ts)] if ts else None,
        "leave_one_year_out_nw_t": leave_out,
    }


def _cost_view(trades: pd.DataFrame, *, full: bool = False) -> dict[str, object]:
    desk_bp = float(trades["cost_bp"].mean()) if not trades.empty else None
    tick_bp = float(trades["stress_cost_bp"].mean()) if not trades.empty else None
    return {
        "gross": _full_stats(trades, "gross_bp") if full else _stats(trades["gross_bp"]),
        "desk_v1_net": _full_stats(trades, "net_bp") if full else _stats(trades["net_bp"]),
        "tick_v1_net": _full_stats(trades, "stress_net_bp")
        if full
        else _stats(trades["stress_net_bp"]),
        "mean_desk_round_trip_cost_bp": desk_bp,
        "mean_desk_round_trip_cost_usd": 3000 * desk_bp if desk_bp is not None else None,
        "annualized_desk_round_trip_cost_usd_at_12_trades": 36000 * desk_bp
        if desk_bp is not None
        else None,
        "mean_tick_round_trip_cost_bp": tick_bp,
        "mean_tick_round_trip_cost_usd": 3000 * tick_bp if tick_bp is not None else None,
        "annualized_tick_round_trip_cost_usd_at_12_trades": 36000 * tick_bp
        if tick_bp is not None
        else None,
    }


def _trade_summary(trades: pd.DataFrame) -> dict[str, object]:
    years = trades["month"].str[:4]
    by_year = {
        year: {**_cost_view(group), "total_net_usd": float(3000 * group["net_bp"].sum())}
        for year, group in trades.groupby(years, sort=True)
    }
    return {
        **_cost_view(trades, full=True),
        "trade_count": len(trades),
        "long": _cost_view(trades.loc[trades["side"].eq(1)]),
        "short": _cost_view(trades.loc[trades["side"].eq(-1)]),
        "by_year": by_year,
    }


def _tick_definitions() -> pd.DataFrame:
    # Same table as emr1.instruments(), projected and filtered before loading its 22.8M rows.
    frame = pd.read_parquet(
        emr1.study_dir() / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "root",
            "min_price_increment",
            "first_seen",
            "last_seen",
        ],
        filters=[("root", "in", ["ZF", "ZN"]), ("instrument_class", "=", "F")],
    )
    return frame.assign(
        first_seen_day=pd.to_datetime(frame["first_seen"], utc=True).dt.date,
        last_seen_day=pd.to_datetime(frame["last_seen"], utc=True).dt.date,
    )


def _tick_at(ticks: pd.DataFrame, root: str, mark: RateMark, day: date) -> float:
    matched = ticks.loc[
        ticks["root"].eq(root)
        & ticks["instrument_id"].eq(mark.instrument_id)
        & ticks["raw_symbol"].eq(mark.contract)
        & ticks["first_seen_day"].le(day)
        & ticks["last_seen_day"].ge(day),
        "min_price_increment",
    ].unique()
    if len(matched) != 1 or not math.isfinite(matched[0]) or matched[0] <= 0:
        raise ValueError(f"no unique positive tick for {root} {mark.contract} on {day}")
    return float(matched[0])


def _costs(
    ledger: pd.DataFrame,
    markets: dict[str, MarketMarks],
    ticks: pd.DataFrame,
    root: str,
    round_trip_bp: float,
) -> pd.DataFrame:
    trades = _traded(ledger)
    entry_marks = [
        markets[clock].rates.by_contract[e, instrument_id, symbol]
        for e, clock, instrument_id, symbol in trades[
            ["e", "clock", "instrument_id", "contract"]
        ].itertuples(index=False, name=None)
    ]
    duration = _duration(root)
    tick_v1 = pd.Series(
        [
            1e4 * (_tick_at(ticks, root, mark, day) + 2.50 / 1000) / (duration * mark.price)
            for day, mark in zip(trades["e"], entry_marks, strict=True)
        ],
        index=trades.index,
        dtype=float,
    )
    return ledger.assign(
        cost_bp=pd.Series(round_trip_bp, index=trades.index, dtype=float),
        net_bp=trades["gross_bp"] - round_trip_bp,
        stress_cost_bp=tick_v1,
        stress_net_bp=trades["gross_bp"] - tick_v1,
    )


def _slope(trades: pd.DataFrame) -> dict[str, int | float | None]:
    x = trades["x_pct"].to_numpy(dtype=np.float64) / 10
    long_return = (trades["side"] * trades["gross_bp"]).to_numpy(dtype=np.float64)
    xc = x - x.mean()
    yc = long_return - long_return.mean()
    sxx = float(xc @ xc)
    if len(x) < 2 or sxx == 0:
        return {"n": len(x), "slope_bp_per_10pct": None, "nw_t": None, "nw_lag": None}
    slope = float(xc @ yc) / sxx
    score_sum = _hac_sum(xc * (yc - slope * xc))
    return {
        "n": len(x),
        "slope_bp_per_10pct": slope,
        "nw_t": slope * sxx / math.sqrt(score_sum) if score_sum > 0 else None,
        "nw_lag": _lag(len(x)),
    }


def _benchmark(trades: pd.DataFrame) -> dict[str, object]:
    unconditional_short_bp = -trades["side"] * trades["gross_bp"]
    benchmark = trades.assign(
        gross_bp=unconditional_short_bp,
        net_bp=unconditional_short_bp - trades["cost_bp"],
        stress_net_bp=unconditional_short_bp - trades["stress_cost_bp"],
    )
    paired = trades["gross_bp"] - benchmark["gross_bp"]
    long_pnl = trades.loc[trades["side"].eq(1), "gross_bp"]
    if not math.isclose(float(paired.sum()), 2 * float(long_pnl.sum()), abs_tol=1e-10):
        raise AssertionError("paired benchmark did not reconcile to twice the long-leg P&L")
    return {"constant_short": _cost_view(benchmark), "h1_minus_constant_short": _stats(paired)}


def _correlations(market: MarketMarks, duration: float) -> pd.Series:
    rates, equity = market.rates, market.equity
    days = [day for day in rates.front_days if day in equity.by_day]
    pairs: list[tuple[float, float]] = []
    for previous, current in pairwise(days):
        later = rates.front[current]
        earlier = rates.by_contract.get((previous, later.instrument_id, later.contract))
        y_bp = 1e4 * (later.price / earlier.price - 1) / duration if earlier else np.nan
        pairs.append((equity.return_pct(previous, current), y_bp))
    values = pd.DataFrame(pairs, index=pd.Index(days[1:]), columns=["equity_pct", "long_rates_bp"])
    return values["long_rates_bp"].rolling(63, min_periods=63).corr(values["equity_pct"])


def _descriptive_rows(
    trades: pd.DataFrame,
    markets: dict[str, MarketMarks],
    rates: pd.DataFrame,
) -> pd.DataFrame:
    morning = _rate_marks(rates, 10)
    corr = {clock: _correlations(market, _duration("ZF")) for clock, market in markets.items()}
    splits: list[float] = []
    correlations: list[float] = []
    cols = ["e", "e_plus_1", "clock", "instrument_id", "contract", "side"]
    for e, e_plus_1, clock, instrument_id, contract, side in trades[cols].itertuples(
        index=False, name=None
    ):
        entry = markets[clock].rates.by_contract[e, instrument_id, contract]
        mid = morning.by_contract.get((e_plus_1, instrument_id, contract))
        bp = side * 1e4 * (mid.price / entry.price - 1) / _duration("ZF") if mid else np.nan
        splits.append(bp)
        correlations.append(corr[clock].get(e, np.nan))
    return trades.assign(
        entry_to_10_bp=splits,
        ten_to_exit_bp=trades["gross_bp"] - splits,
        correlation=correlations,
    )


def _sign_differences(trades: pd.DataFrame, market: MarketMarks) -> dict[str, object]:
    rows = trades.loc[trades["clock"].eq("16:00")]
    equity = market.equity
    different: list[str] = []
    missing: list[str] = []
    cols = ["month", "e", "es_start_session", "x_pct"]
    for month, e, start, x_pct in rows[cols].itertuples(index=False, name=None):
        if e not in equity.by_day or start not in equity.by_day or pd.isna(x_pct):
            missing.append(month)
            continue
        fixed = equity.return_pct(start, e)
        if np.sign(fixed) != np.sign(x_pct):
            different.append(month)
    return {
        "n_compared": len(rows) - len(missing),
        "different_count": len(different),
        "different_months": different,
        "unavailable_months": missing,
    }


def _descriptions(trades: pd.DataFrame) -> dict[str, object]:
    rho = trades["correlation"]
    quarter_end = trades["e"].map(lambda day: day.month % 3 == 0)
    return {
        "10h_split": {
            "entry_to_10h": _stats(trades["entry_to_10_bp"]),
            "10h_to_exit": _stats(trades["ten_to_exit_bp"]),
            "missing_10h_months": trades.loc[trades["entry_to_10_bp"].isna(), "month"].tolist(),
        },
        "stock_bond_correlation": {
            "positive": _cost_view(trades.loc[rho.gt(0)]),
            "negative": _cost_view(trades.loc[rho.lt(0)]),
            "zero": _cost_view(trades.loc[rho.eq(0)]),
            "unclassified_months": trades.loc[rho.isna(), "month"].tolist(),
        },
        "quarter_end": _cost_view(trades.loc[quarter_end]),
        "other_months": _cost_view(trades.loc[~quarter_end]),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class R0Target:
    """A published R0 row, with the optional published sample standard deviation."""

    count: int
    mean_bp: float
    nw_t: float | None = None
    sd_bp: float | None = None


def _identity_line(gross: pd.Series, target: R0Target) -> dict[str, object]:
    stats = _stats(gross)
    deltas: dict[str, float | None] = {}
    observed: dict[str, int | float | None] = {"count": stats["n"]}
    tolerances = {"mean_bp": 0.01, "nw_t": 0.02, "sd_bp": 0.01}
    for key, value, reference in (
        ("mean_bp", stats["mean_bp"], target.mean_bp),
        ("nw_t", stats["nw_t"], target.nw_t),
        ("sd_bp", stats["sd_bp"], target.sd_bp),
    ):
        if reference is not None:
            deltas[key] = value - reference if value is not None else None
            observed[key] = value
    matches = stats["n"] == target.count and all(
        delta is not None and abs(delta) <= tolerances[key] for key, delta in deltas.items()
    )
    return {
        "target": asdict(target),
        "observed": observed,
        "difference_observed_minus_target": {"count": stats["n"] - target.count, **deltas},
        "matches": matches,
    }


def _identity(ledger: pd.DataFrame) -> dict[str, dict[str, object]]:
    r0 = _traded(ledger).set_index("month")["gross_bp"]
    validation = r0.loc["2019-01":]
    return {
        "development": _identity_line(
            r0.loc[:"2018-12"], R0Target(count=102, mean_bp=1.683, nw_t=4.26)
        ),
        "validation": _identity_line(
            validation, R0Target(count=50, mean_bp=1.268, nw_t=1.16, sd_bp=8.53)
        ),
        "development_on_141": _identity_line(
            r0.loc["2011-06":"2018-12"], R0Target(count=91, mean_bp=1.722, nw_t=4.09, sd_bp=4.43)
        ),
        "pooled_141_only": _identity_line(
            r0.loc["2011-06":], R0Target(count=141, mean_bp=1.561, nw_t=3.29, sd_bp=6.18)
        ),
        "validation_2021_01_on_15h": _identity_line(
            r0.loc["2021-01":], R0Target(count=26, mean_bp=-0.08)
        ),
        "validation_moment_reconciliation": _validation_moments(validation),
    }


def _validation_moments(gross: pd.Series) -> dict[str, object]:
    # Under one changed observation, delta(sum of squares) = 2 * old * delta + delta**2.
    # Bound old algebraically using rounding of the published moments. No prices are repriced.
    n = len(gross)
    if n != 50:
        return {"applicable": False}
    mu_min, mu_max = 1.2675, 1.2685
    sd_min, sd_max = 8.525, 8.535
    delta_min, delta_max = n * mu_min - float(gross.sum()), n * mu_max - float(gross.sum())
    if delta_min <= 0:
        return {"applicable": False}
    obs_sq = float(gross.pow(2).sum())
    square_min = (n - 1) * sd_min**2 + n * mu_min**2 - obs_sq
    square_max = (n - 1) * sd_max**2 + n * mu_max**2 - obs_sq
    if square_min <= 0:
        return {"applicable": False}
    old_min = square_min / (2 * delta_max) - delta_max / 2
    old_max = square_max / (2 * delta_min) - delta_min / 2
    return {
        "applicable": True,
        "target_minus_observed_sum_bp_interval": [delta_min, delta_max],
        "required_observed_bp_interval_if_one_month_differed": [old_min, old_max],
        "observed_months_in_interval": gross.index[gross.between(old_min, old_max)].tolist(),
    }


def _coverage_audit(
    ledger: pd.DataFrame,
    market: dict[str, MarketMarks],
    calendar: tuple[date, ...],
    rates: pd.DataFrame,
) -> dict[str, object]:
    last_cme = {str(day)[:7]: day for day in calendar}
    front_last_ts = rates.loc[rates["is_front"]].groupby("session_date")["ts"].max()
    entry_moves: list[dict[str, object]] = []
    exit_moves: list[dict[str, object]] = []
    marked = ledger.dropna(subset=["e"])[["month", "clock", "e", "e_plus_1"]]
    for month, clock, e, e_plus_1 in marked.itertuples(index=False, name=None):
        marks = market[clock]
        final = last_cme[month]
        if e != final:
            last_bar = front_last_ts.get(final, pd.NaT)
            entry_moves.append(
                {
                    "month": month,
                    "clock": clock,
                    "e": e,
                    "last_cme_session": final,
                    "e_plus_1": e_plus_1,
                    "last_cme_has_front_mark": final in marks.rates.front,
                    "last_cme_has_es_mark": final in marks.equity.by_day,
                    "last_front_bar_start_ny": (
                        last_bar.tz_convert(NY).strftime("%H:%M") if pd.notna(last_bar) else None
                    ),
                }
            )
        if pd.notna(e_plus_1):
            skipped = calendar[bisect_right(calendar, e) : bisect_left(calendar, e_plus_1)]
            if skipped:
                exit_moves.append({"month": month, "e_plus_1": e_plus_1, "no_front_mark": skipped})
    return {
        "months_e_before_last_cme": entry_moves,
        "exit_session_skips": exit_moves,
        "excluded_months": ledger.loc[
            ledger["exclusion_reason"].notna(),
            ["month", "window", "e", "e_plus_1", "exclusion_reason"],
        ].to_dict(orient="records"),
    }


def _quality_audit(ledger: pd.DataFrame) -> list[dict[str, object]]:
    records = []
    with (emr1.study_dir() / "quality.csv").open(newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            first, last = date.fromisoformat(row["date_from"]), date.fromisoformat(row["date_to"])
            touches = ledger.loc[
                ledger["e"].between(first, last) | ledger["e_plus_1"].between(first, last), "month"
            ].tolist()
            if touches:
                records.append({**row, "touching_months": touches})
    return records


def _roll_audit(
    trades: pd.DataFrame,
    markets: dict[str, MarketMarks],
    rolls: pd.DataFrame,
    root: str,
) -> dict[str, object]:
    calendar = {
        pd.Timestamp(day).date(): (int(instrument_id), str(symbol))
        for day, instrument_id, symbol in rolls.loc[
            rolls["root"].eq(root), ["session_date", "front_id", "front_symbol"]
        ].itertuples(index=False, name=None)
    }
    early = []
    equity_switch_count = 0
    cols = [
        "month",
        "clock",
        "e",
        "e_plus_1",
        "es_start_session",
        "instrument_id",
        "contract",
        "entry_ts",
        "exit_ts",
    ]
    for month, clock, e, e_plus_1, start, instrument_id, contract, entry_ts, exit_ts in trades[
        cols
    ].itertuples(index=False, name=None):
        market = markets[clock]
        key = (instrument_id, contract)
        exit_mark = market.rates.front[e_plus_1]
        entry_mark = market.rates.by_contract[e, *key]
        if (
            key != calendar[e_plus_1]
            or key != (exit_mark.instrument_id, exit_mark.contract)
            or entry_mark.ts != entry_ts
            or exit_mark.ts != exit_ts
        ):
            raise AssertionError(f"contract/clock mismatch on {month}")
        if key != calendar[e]:
            early.append(month)
        equity_switch_count += sum(start < day <= e for day in market.equity.switches)
    return {
        "same_dated_rates_contract_both_marks": len(trades),
        "opened_next_front_before_switch": early,
        "es_contract_gaps_removed_in_monthly_paths": equity_switch_count,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class PricePerturbations:
    """Original and deterministically distorted OHLC arrays on a sorted UTC bar index."""

    bars: pd.DataFrame
    ts: pd.DatetimeIndex
    future_values: dict[str, Floats]

    @classmethod
    def from_bars(cls, bars: pd.DataFrame) -> PricePerturbations:
        """Precompute positive, non-uniform distortions for every OHLC field."""
        ordered = bars if bars["ts"].is_monotonic_increasing else bars.sort_values("ts")
        factor = 2 + (np.arange(len(ordered)) % 17) / 3
        return cls(
            bars=ordered,
            ts=pd.DatetimeIndex(ordered["ts"]),
            future_values={
                key: ordered[key].to_numpy(dtype=np.float64) * factor for key in PRICE_COLUMNS
            },
        )

    def after(self, cutoff: pd.Timestamp) -> tuple[pd.DataFrame, int]:
        """Keep opens through cutoff and other bar prices of previously completed bars."""
        last_open = int(self.ts.searchsorted(cutoff, side="right"))
        last_completed = int(self.ts.searchsorted(cutoff, side="left"))
        keep = (last_open, last_completed, last_completed, last_completed)
        changed = {key: self.future_values[key].copy() for key in PRICE_COLUMNS}
        for key, index in zip(PRICE_COLUMNS, keep, strict=True):
            changed[key][:index] = self.bars[key].to_numpy(dtype=np.float64)[:index]
        return self.bars.assign(**changed), 4 * len(self.bars) - sum(keep)


def _causality(h1: pd.DataFrame, rates: pd.DataFrame, es: pd.DataFrame) -> dict[str, object]:
    rz, ex = PricePerturbations.from_bars(rates), PricePerturbations.from_bars(es)
    decisions = h1.columns.difference(
        ["gross_bp", "cost_bp", "net_bp", "stress_cost_bp", "stress_net_bp", "window"]
    ).tolist()
    price_checks = dict.fromkeys(("ES", "ZF"), 0)
    trades = _traded(h1)
    dates = trades[["month", "e", "entry_ts", "exit_ts"]]
    for month, e_day, entry_ts, exit_ts in dates.itertuples(index=False, name=None):
        earlier = h1.loc[h1["month"].le(month)]
        for cutoff, cols in (
            (entry_ts, decisions),
            (exit_ts, [*decisions, "gross_bp"]),
        ):
            r, changed_r = rz.after(cutoff)
            e, changed_e = ex.after(cutoff)
            checked = emr1_trades(
                r, e, root="ZF", clock="registered", es_mark="clock-5", start=FIRST_E, end=e_day
            )
            assert_frame_equal(
                earlier[cols].reset_index(drop=True), checked[cols], check_exact=True
            )
            price_checks["ZF"] += changed_r
            price_checks["ES"] += changed_e
    return {
        "trade_entry_cutoffs_passed": len(trades),
        "trade_exit_cutoffs_passed": len(trades),
        "ohlc_values_distorted_across_replays": price_checks,
        "comparison": "All H1 months through each cutoff's trade month, exact equality.",
        "metadata_assumption": "Bar availability, timestamps, and front-contract flags held fixed.",
        "pnl": (
            "Gross is identical. The desk charge is fixed and tick stress uses the "
            "protected entry open and dated tick."
        ),
    }


def _load_bars() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    manifest = emr1.manifest()
    if manifest["study"] != "EMR-1" or manifest["span"] != [
        EXTRACT_START.isoformat(),
        "2023-03-20",
    ]:
        raise ValueError("round one requires the frozen EMR-1 development and validation extract")
    zf, zn, es = emr1.bars_1m("ZF"), emr1.bars_1m("ZN"), emr1.xbars_1m("ES")
    for label, frame, key in (
        ("bars_1m/ZF", zf, "ZF"),
        ("bars_1m/ZN", zn, "ZN"),
        ("xbars_1m/ES", es, "ES"),
    ):
        lo, hi = frame["session_date"].min(), frame["session_date"].max()
        if len(frame) != manifest["counts"][label] or not EXTRACT_START <= lo <= hi <= EXTRACT_END:
            raise ValueError(f"{key} does not match the frozen extract count or session bounds")
    return zf, zn, es


@dataclass(frozen=True, slots=True, kw_only=True)
class StudyLedgers:
    """The three registered trade ledgers and prerequisite matched sessions."""

    r0: pd.DataFrame
    h1: pd.DataFrame
    s1: pd.DataFrame
    s2: pd.DataFrame
    r0_marks: dict[str, MarketMarks]
    h1_marks: dict[str, MarketMarks]
    s2_marks: dict[str, MarketMarks]


def _ledgers(
    zf: pd.DataFrame, zn: pd.DataFrame, es: pd.DataFrame, r0: pd.DataFrame
) -> StudyLedgers:
    h1 = _windowed(
        emr1_trades(
            zf, es, root="ZF", clock="registered", es_mark="clock-5", start=FIRST_E, end=LAST_E
        )
    )
    s2 = _windowed(
        emr1_trades(
            zn, es, root="ZN", clock="registered", es_mark="clock-5", start=FIRST_E, end=LAST_E
        )
    )
    r0_marks = _market_marks(zf, es, "15:00", "14:55")
    h1_marks = _market_marks(zf, es, "registered", "clock-5")
    s2_marks = _market_marks(zn, es, "registered", "clock-5")
    ticks = _tick_definitions()
    models = desk_cost.load(emr1.study_dir() / "desk_cost.toml")
    zf_cost = 2 * models["ZF"].order_cost_bp(3.0)
    zn_cost = 2 * models["ZN"].order_cost_bp(3.0)
    return StudyLedgers(
        r0=r0,
        h1=_costs(h1, h1_marks, ticks, "ZF", zf_cost),
        s1=_costs(r0, r0_marks, ticks, "ZF", zf_cost),
        s2=_costs(s2, s2_marks, ticks, "ZN", zn_cost),
        r0_marks=r0_marks,
        h1_marks=h1_marks,
        s2_marks=s2_marks,
    )


def _checks(
    ledgers: StudyLedgers, zf: pd.DataFrame, zn: pd.DataFrame, es: pd.DataFrame
) -> dict[str, object]:
    calendar = tuple(sorted(pd.to_datetime(emr1.sessions()["session_date"]).dt.date.unique()))
    rolls = emr1.rolls()
    h1, r0, s2 = ledgers.h1, ledgers.r0, ledgers.s2
    before_2021 = h1["month"].lt("2021-01")
    assert_frame_equal(h1.loc[before_2021, r0.columns], r0.loc[before_2021], check_exact=True)
    months = pd.period_range(FIRST_E, LAST_E, freq="M").astype(str).tolist()
    for candidate in (h1, r0, s2):
        if candidate["month"].tolist() != months:
            raise AssertionError("a registered ledger is missing a calendar month")
        if not candidate["exclusion_reason"].isna().equals(candidate["gross_bp"].notna()):
            raise AssertionError("a month has both gross P&L and an exclusion, or neither")
    return {
        "h1_equals_r0_before_2021": int(before_2021.sum()),
        "h1_calendar": _coverage_audit(h1, ledgers.h1_marks, calendar, zf),
        "r0_s1_calendar": _coverage_audit(r0, ledgers.r0_marks, calendar, zf),
        "s2_calendar": _coverage_audit(s2, ledgers.s2_marks, calendar, zn),
        "h1_quality_rows_touching_e_or_exit": _quality_audit(h1),
        "r0_s1_quality_rows_touching_e_or_exit": _quality_audit(r0),
        "s2_quality_rows_touching_e_or_exit": _quality_audit(s2),
        "h1_rolls": _roll_audit(_traded(h1), ledgers.h1_marks, rolls, "ZF"),
        "r0_s1_rolls": _roll_audit(_traded(r0), ledgers.r0_marks, rolls, "ZF"),
        "s2_rolls": _roll_audit(_traded(s2), ledgers.s2_marks, rolls, "ZN"),
        "h1_causality": _causality(h1, zf, es),
    }


class Trial(TypedDict):
    """One metric per named candidate and window in the owner-facing trial ledger."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def _trials(
    ledgers: StudyLedgers, identity: dict[str, dict[str, object]], code_hash: str
) -> list[Trial]:
    records: list[Trial] = []
    for sample in ("development", "validation"):
        r0, h1, s1, s2 = (
            _traded(_by_window(rows, sample))
            for rows in (ledgers.r0, ledgers.h1, ledgers.s1, ledgers.s2)
        )
        slope = _slope(h1)["slope_bp_per_10pct"]
        short_bp = -h1["side"] * h1["gross_bp"] - h1["cost_bp"]
        identity_ok = bool(identity[sample]["matches"])
        rows = (
            (
                "R0/fable-15h",
                "gross_bp_per_trade",
                float(r0["gross_bp"].mean()),
                len(r0),
                "none",
                identity_ok,
            ),
            ("H1/base", "net_bp_per_trade", float(h1["net_bp"].mean()), len(h1), "desk-v1", True),
            (
                "S1/clock-15h",
                "net_bp_per_trade",
                float(s1["net_bp"].mean()),
                len(s1),
                "desk-v1",
                True,
            ),
            ("S2/zn", "net_bp_per_trade", float(s2["net_bp"].mean()), len(s2), "desk-v1", True),
            ("S3/slope", "slope_bp_per_10pct", slope, len(h1), "none", slope is not None),
            (
                "B/const-short",
                "net_bp_per_trade",
                float(short_bp.mean()),
                len(short_bp),
                "desk-v1",
                True,
            ),
        )
        records.extend(
            Trial(
                candidate_id=f"EMR-1/{name}",
                run_id=RUN_ID,
                sample=sample,
                metric=metric,
                value=value,
                unit="yield bp per 10% ES" if name == "S3/slope" else "yield bp per trade",
                n_obs=n,
                cost_id=cost_id,
                code=code_hash,
                status="ok" if ok else "failed",
                note="Seen-window identity check."
                if ok
                else "R0 aggregate exceeds the registered identity tolerance.",
            )
            for name, metric, value, n, cost_id, ok in rows
        )
    return records


def _json_default(value: object) -> str | None:
    if value is pd.NaT:
        return None
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"unexpected JSON value of type {type(value).__name__}")


def _summaries(
    ledgers: StudyLedgers,
    zf: pd.DataFrame,
) -> tuple[dict[str, object], dict[str, object]]:
    descriptions = _descriptive_rows(_traded(ledgers.h1), ledgers.h1_marks, zf)
    h1_results: dict[str, object] = {}
    secondary_results: dict[str, object] = {}
    for sample in ("development", "validation"):
        h1 = _traded(_by_window(ledgers.h1, sample))
        h1_results[sample] = {**_trade_summary(h1), "benchmark_b": _benchmark(h1)}
        secondary_results[sample] = {
            "s1_clock_15h": _trade_summary(_traded(_by_window(ledgers.s1, sample))),
            "s2_zn": _trade_summary(_traded(_by_window(ledgers.s2, sample))),
            "s3_slope": _slope(h1),
            "descriptions": _descriptions(_by_window(descriptions, sample)),
        }
    h1_results["validation_16h_description"] = _trade_summary(
        _traded(ledgers.h1.loc[ledgers.h1["clock"].eq("16:00")])
    )
    h1_results["es_mark_sign_disagreements"] = _sign_differences(
        ledgers.h1, ledgers.r0_marks["15:00"]
    )
    return h1_results, secondary_results


def main() -> None:
    """Run the seen-window identity check and write derived results beside this script."""
    zf, zn, es = _load_bars()
    r0 = _windowed(
        emr1_trades(zf, es, root="ZF", clock="15:00", es_mark="14:55", start=FIRST_E, end=LAST_E)
    )
    identity = _identity(r0)
    ledgers = _ledgers(zf, zn, es, r0)
    h1, secondaries = _summaries(ledgers, zf)
    checks = _checks(ledgers, zf, zn, es)
    output = {
        "a_r0_identity": identity,
        "b_h1_seen_not_evidence": h1,
        "c_secondaries_and_descriptions_seen_not_evidence": secondaries,
        "d_checks": checks,
    }
    source = Path(__file__).resolve()
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    (source.parent / "results.json").write_text(
        json.dumps(output, indent=2, default=_json_default, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    public_cols = [
        "month",
        "e",
        "e_plus_1",
        "window",
        "clock",
        "contract",
        "side",
        "x_pct",
        "gross_bp",
        "cost_bp",
        "net_bp",
        "exclusion_reason",
    ]
    ledgers.h1.to_csv(
        source.parent / "trades.csv", index=False, columns=public_cols, float_format="%.12g"
    )
    (source.parent / "trials.jsonl").write_text(
        "".join(
            json.dumps(record, allow_nan=False) + "\n"
            for record in _trials(ledgers, identity, digest)
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
