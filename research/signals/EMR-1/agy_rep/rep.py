"""Blind replication of EMR-1 H1 from pre-registration README and PROCESS.md only.

Implements H1 (Equity month-end reversal in ZF futures, one session mark-to-mark)
strictly from ``research/signals/EMR-1/README.md`` (including Amendment 1) and
``research/signals/PROCESS.md`` sections 2b and 3, reading only the frozen EMR-1
extract via ``ustalpha.studies.emr1`` and ``ustalpha.eval.desk_cost.load``.

Outputs written to ``research/signals/EMR-1/agy_rep/``:
- ``results.json``
- ``REPORT.md``
- ``trials.jsonl``
- ``trades.csv``

No raw vendor prices, volumes, or private desk-cost parameters are written to any
output file.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import emr1

NY_TZ = "America/New_York"
ZF_DURATION = 4.1
DECISION_DV01_K = 3.0
DECISION_DV01_USD = 3_000.0
TICK_V1_FEE_USD_PER_CONTRACT = 2.50
ZF_DOLLARS_PER_POINT = 1_000.0
TRADES_PER_YEAR = 12.0
CORR_WINDOW_SESSIONS = 63
CORR_MIN_PERIODS = 20

DEV_START_MONTH = (2010, 7)
DEV_END_MONTH = (2018, 12)
VAL_START_MONTH = (2019, 1)
VAL_END_MONTH = (2023, 2)
CLOCK_16_START_MONTH = (2021, 1)

CANDIDATE_ID = "EMR-1/H1"
RUN_ID = "agy-rep-20261207"
OUT_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeRecord:
    """One executed EMR-1 H1 trade (no raw prices retained for public outputs)."""

    month: str
    window: str
    clock_ny: str
    e_prev_date: dt.date
    e_date: dt.date
    e_next_date: dt.date
    contract_id: int
    contract_symbol: str
    rolled_at_entry: bool
    es_ret: float
    side: int
    gross_bp: float
    desk_cost_bp: float
    net_bp: float
    tick_v1_cost_bp: float
    tick_v1_net_bp: float
    bench_short_gross_bp: float
    bench_short_net_bp: float
    h1_minus_b_bp: float
    gross_before_10_bp: float
    gross_after_10_bp: float
    gross_after_10_additive_bp: float
    corr_63: float | None
    corr_63_n: int
    corr_63_strict: float | None
    corr_63_es_chained: float | None
    corr_62_rets: float | None
    is_quarter_end: bool
    mark_1455_1555_disagree: bool
    ts_signal_mark_utc: pd.Timestamp
    ts_entry_mark_utc: pd.Timestamp
    ts_exit_mark_utc: pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class ExclusionRecord:
    """A calendar month in a window that did not produce a trade, with reason."""

    month: str
    window: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SkippedSessionNote:
    """A month where the extract's last calendar-month session lacked a required mark."""

    month: str
    window: str
    clock_ny: str
    chosen_e_date: str
    skipped_last_date: str
    zf_has_mark: bool
    es_has_mark: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class PreparedMarketData:
    """Pre-indexed daily marks and contract tables derived purely from raw bars."""

    zf_front_15: pd.DataFrame
    zf_front_16: pd.DataFrame
    zf_all_15: pd.DataFrame
    zf_all_16: pd.DataFrame
    zf_all_10: pd.DataFrame
    es_day: pd.DataFrame
    both_15_dates: tuple[dt.date, ...]
    both_16_dates: tuple[dt.date, ...]
    zf_15_dates: tuple[dt.date, ...]
    zf_16_dates: tuple[dt.date, ...]
    zf_all_dates: tuple[dt.date, ...]
    es_all_dates: tuple[dt.date, ...]
    daily_rets_15_drop: pd.DataFrame
    daily_rets_16_drop: pd.DataFrame
    daily_rets_15_chain: pd.DataFrame
    daily_rets_16_chain: pd.DataFrame


def ym_str(year: int, month: int) -> str:
    """Format (year, month) as YYYY-MM."""
    return f"{year:04d}-{month:02d}"


def iter_months(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    """Return inclusive list of (year, month) pairs from start to end."""
    out: list[tuple[int, int]] = []
    y, m = start
    while (y, m) <= end:
        out.append((y, m))
        if m == 12:
            y, m = y + 1, 1
        else:
            m += 1
    return out


def prev_month(year: int, month: int) -> tuple[int, int]:
    """Return the calendar month immediately preceding (year, month)."""
    return (year - 1, 12) if month == 1 else (year, month - 1)


def clock_for_month(year: int, month: int) -> str:
    """Registered index clock c(m): 15:00 up to 2020-12, 16:00 from 2021-01."""
    return "16:00" if (year, month) >= CLOCK_16_START_MONTH else "15:00"


def window_for_month(year: int, month: int) -> str:
    """Assign window by the month of E per README section 2."""
    ym = (year, month)
    if DEV_START_MONTH <= ym <= DEV_END_MONTH:
        return "development"
    if VAL_START_MONTH <= ym <= VAL_END_MONTH:
        return "validation"
    msg = f"Month {ym_str(year, month)} is outside development and validation windows"
    raise ValueError(msg)


def normalize_session_date(series: pd.Series) -> pd.Series:
    """Ensure session_date values are Python datetime.date objects."""
    if series.empty:
        return series
    first = series.iloc[0]
    if isinstance(first, dt.date) and not isinstance(first, dt.datetime):
        return series
    return pd.to_datetime(series).dt.date


def build_daily_corr_returns(
    both_dates: Sequence[dt.date],
    zf_front: pd.DataFrame,
    zf_all: pd.DataFrame,
    es_day: pd.DataFrame,
    es_col: str,
    *,
    es_roll_mode: str,
) -> pd.DataFrame:
    """Build causal daily ES and ZF mark-to-mark return series on common mark dates.

    ZF daily return on session s_t uses front(s_t) on (s_{t-1}, s_t), never crossing
    contracts (PROCESS.md section 2b). ES daily return uses same-contract mark-to-mark
    returns; on ES contract switches, ``es_roll_mode="drop"`` leaves the roll day NaN
    while ``es_roll_mode="chained"`` drops only old last_close -> new first_open.
    """
    records: list[tuple[dt.date, float, float]] = []
    zf_open = zf_all["open"]
    for i in range(1, len(both_dates)):
        d_prev = both_dates[i - 1]
        d_cur = both_dates[i]

        k_cur = int(zf_front.loc[d_cur, "instrument_id"])
        if (d_prev, k_cur) in zf_open.index:
            p_prev = float(zf_open.loc[(d_prev, k_cur)])
            p_cur = float(zf_open.loc[(d_cur, k_cur)])
            r_zf = p_cur / p_prev - 1.0
        else:
            r_zf = math.nan

        id_prev = int(es_day.loc[d_prev, "instrument_id"])
        id_cur = int(es_day.loc[d_cur, "instrument_id"])
        if id_prev == id_cur:
            r_es = float(es_day.loc[d_cur, es_col]) / float(es_day.loc[d_prev, es_col]) - 1.0
        elif es_roll_mode == "drop":
            r_es = math.nan
        elif es_roll_mode == "chained":
            r_es = compute_es_chained_return(es_day, d_prev, d_cur, es_col)
        else:
            msg = f"Unknown es_roll_mode: {es_roll_mode}"
            raise ValueError(msg)
        records.append((d_cur, r_es, r_zf))

    if not records:
        return pd.DataFrame(columns=["r_es", "r_zf"])
    return pd.DataFrame(records, columns=["date", "r_es", "r_zf"]).set_index("date")


def compute_es_chained_return(
    es_day: pd.DataFrame,
    d_start: dt.date,
    d_end: dt.date,
    mark_col: str,
) -> float:
    """Compute ES return from mark on d_start to mark on d_end per Definition 5.

    Chained across intermediate sessions inside one ES contract; at any change of
    the day's ES contract, the move from the old contract's last close of the
    earlier day to the new contract's first open of the later day is dropped.
    Uses only bars up to the signal mark on d_end (never d_end's last_close).
    """
    sub = es_day.loc[d_start:d_end]
    if sub.empty or d_start not in sub.index or d_end not in sub.index:
        msg = f"Missing ES daily rows for span {d_start}..{d_end}"
        raise ValueError(msg)
    start_mark = float(sub.loc[d_start, mark_col])
    end_mark = float(sub.loc[d_end, mark_col])
    if not (math.isfinite(start_mark) and math.isfinite(end_mark)):
        msg = f"Missing ES {mark_col} mark at {d_start} or {d_end}"
        raise ValueError(msg)

    inst_ids = sub["instrument_id"].to_numpy(dtype=np.int64)
    first_opens = sub["first_open"].to_numpy(dtype=np.float64)
    last_closes = sub["last_close"].to_numpy(dtype=np.float64)

    ratio = 1.0
    seg_start = start_mark
    prev_id = int(inst_ids[0])
    prev_last_close = float(last_closes[0])

    for i in range(1, len(inst_ids)):
        cur_id = int(inst_ids[i])
        if cur_id != prev_id:
            ratio *= prev_last_close / seg_start
            seg_start = float(first_opens[i])
            prev_id = cur_id
        prev_last_close = float(last_closes[i])

    ratio *= end_mark / seg_start
    return ratio - 1.0


def _extract_zf_clock(zf: pd.DataFrame, hm: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Extract front-contract and all-contract ZF mark tables at NY clock ``hm``."""
    sub = zf[zf["hm"] == hm]
    all_tbl = sub.set_index(["session_date", "instrument_id"])[["symbol", "open", "ts"]]
    if all_tbl.index.has_duplicates:
        msg = f"Duplicate ZF ({hm}) bars for same (session_date, instrument_id)"
        raise ValueError(msg)
    front_sub = sub[sub["is_front"]].set_index("session_date")[
        ["instrument_id", "symbol", "open", "ts"]
    ]
    if front_sub.index.has_duplicates:
        msg = f"Multiple ZF front contracts at {hm} on same session_date"
        raise ValueError(msg)
    return front_sub.sort_index(), all_tbl.sort_index()


def _build_es_day_table(es: pd.DataFrame) -> pd.DataFrame:
    """Build daily ES summary table with 14:54 and 15:54 marks."""
    if es.groupby("session_date")["instrument_id"].nunique().max() > 1:
        msg = "ES bars contain more than one contract on a single session_date"
        raise ValueError(msg)
    es_day = (
        es.groupby("session_date", sort=True)
        .agg(
            instrument_id=("instrument_id", "first"),
            symbol=("symbol", "first"),
            first_open=("open", "first"),
            last_close=("close", "last"),
        )
        .sort_index()
    )
    es_1454 = es[es["hm"] == "14:54"].set_index("session_date")
    es_1554 = es[es["hm"] == "15:54"].set_index("session_date")
    if es_1454.index.has_duplicates or es_1554.index.has_duplicates:
        msg = "Duplicate ES mark bars on same session_date"
        raise ValueError(msg)
    es_day["mark_15"] = es_1454["close"]
    es_day["ts_mark_15"] = es_1454["ts"]
    es_day["mark_16"] = es_1554["close"]
    es_day["ts_mark_16"] = es_1554["ts"]
    return es_day


def prepare_market_data(zf_bars: pd.DataFrame, es_bars: pd.DataFrame) -> PreparedMarketData:
    """Extract NY-clock marks and daily ES summary tables from 1-minute UTC bars."""
    req_zf = {"ts", "session_date", "instrument_id", "symbol", "open", "is_front"}
    req_es = {"ts", "session_date", "instrument_id", "symbol", "open", "close"}
    if not req_zf.issubset(zf_bars.columns):
        msg = f"ZF bars missing columns: {sorted(req_zf - set(zf_bars.columns))}"
        raise ValueError(msg)
    if not req_es.issubset(es_bars.columns):
        msg = f"ES bars missing columns: {sorted(req_es - set(es_bars.columns))}"
        raise ValueError(msg)

    zf = zf_bars.sort_values(["ts", "instrument_id"]).copy()
    es = es_bars.sort_values(["ts", "instrument_id"]).copy()
    zf["session_date"] = normalize_session_date(zf["session_date"])
    es["session_date"] = normalize_session_date(es["session_date"])
    zf["hm"] = zf["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")
    es["hm"] = es["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")

    zf_front_15, zf_all_15 = _extract_zf_clock(zf, "15:00")
    zf_front_16, zf_all_16 = _extract_zf_clock(zf, "16:00")
    _, zf_all_10 = _extract_zf_clock(zf, "10:00")
    es_day = _build_es_day_table(es)

    es_15_dates = set(es_day.dropna(subset=["mark_15"]).index)
    es_16_dates = set(es_day.dropna(subset=["mark_16"]).index)
    both_15_dates = tuple(sorted(set(zf_front_15.index) & es_15_dates))
    both_16_dates = tuple(sorted(set(zf_front_16.index) & es_16_dates))

    return PreparedMarketData(
        zf_front_15=zf_front_15,
        zf_front_16=zf_front_16,
        zf_all_15=zf_all_15,
        zf_all_16=zf_all_16,
        zf_all_10=zf_all_10,
        es_day=es_day,
        both_15_dates=both_15_dates,
        both_16_dates=both_16_dates,
        zf_15_dates=tuple(sorted(zf_front_15.index)),
        zf_16_dates=tuple(sorted(zf_front_16.index)),
        zf_all_dates=tuple(sorted(set(zf["session_date"]))),
        es_all_dates=tuple(sorted(set(es["session_date"]))),
        daily_rets_15_drop=build_daily_corr_returns(
            both_15_dates, zf_front_15, zf_all_15, es_day, "mark_15", es_roll_mode="drop"
        ),
        daily_rets_16_drop=build_daily_corr_returns(
            both_16_dates, zf_front_16, zf_all_16, es_day, "mark_16", es_roll_mode="drop"
        ),
        daily_rets_15_chain=build_daily_corr_returns(
            both_15_dates, zf_front_15, zf_all_15, es_day, "mark_15", es_roll_mode="chained"
        ),
        daily_rets_16_chain=build_daily_corr_returns(
            both_16_dates, zf_front_16, zf_all_16, es_day, "mark_16", es_roll_mode="chained"
        ),
    )


def find_month_end(year: int, month: int, valid_dates: Sequence[dt.date]) -> dt.date | None:
    """Last session in calendar month (year, month) present in valid_dates."""
    cands = [d for d in valid_dates if d.year == year and d.month == month]
    return cands[-1] if cands else None


def find_next_session(e_date: dt.date, zf_dates: Sequence[dt.date]) -> dt.date | None:
    """First session strictly after e_date present in zf_dates."""
    for d in zf_dates:
        if d > e_date:
            return d
    return None


def lookup_contract_tick(
    instruments_zf: pd.DataFrame,
    contract_id: int,
    symbol: str,
    trade_date: dt.date,
) -> float:
    """Look up a contract's tick by (instrument_id, raw_symbol, trade_date)."""
    td = pd.Timestamp(trade_date)
    mask = (
        (instruments_zf["instrument_id"] == contract_id)
        & (instruments_zf["raw_symbol"] == symbol)
        & (instruments_zf["first_seen"].dt.normalize() <= td)
        & (instruments_zf["last_seen"].dt.normalize() >= td)
    )
    matched = instruments_zf.loc[mask, "min_price_increment"].dropna().unique()
    if len(matched) != 1:
        msg = (
            f"Expected unique tick for ({contract_id}, {symbol}, {trade_date}), "
            f"found {matched.tolist()}"
        )
        raise ValueError(msg)
    tick = float(matched[0])
    if tick <= 0.0:
        msg = f"Non-positive tick {tick} for ({contract_id}, {symbol}, {trade_date})"
        raise ValueError(msg)
    return tick


def compute_corr_window(
    daily_rets: pd.DataFrame,
    e_date: dt.date,
    n_window: int,
    *,
    min_periods: int,
    require_full_window: bool = False,
) -> tuple[float | None, int]:
    """Causal correlation of daily ES and ZF returns over the last n_window rows <= e_date."""
    sub = daily_rets.loc[:e_date].tail(n_window)
    if require_full_window and len(sub) < n_window:
        return None, len(sub.dropna())
    valid = sub.dropna()
    n_valid = len(valid)
    if n_valid < min_periods:
        return None, n_valid
    val = float(valid["r_es"].corr(valid["r_zf"]))
    return (val if math.isfinite(val) else None), n_valid


def _check_skipped_last_session(
    year: int,
    month: int,
    *,
    window: str,
    clock: str,
    e_date: dt.date,
    market: PreparedMarketData,
    zf_front: pd.DataFrame,
    es_col: str,
) -> SkippedSessionNote | None:
    """Record when the calendar month's last extract session lacked a required mark."""
    cal_dates = [
        d
        for d in (*market.zf_all_dates, *market.es_all_dates)
        if d.year == year and d.month == month
    ]
    if not cal_dates:
        return None
    last_cal = max(cal_dates)
    if last_cal == e_date:
        return None
    return SkippedSessionNote(
        month=ym_str(year, month),
        window=window,
        clock_ny=clock,
        chosen_e_date=e_date.isoformat(),
        skipped_last_date=last_cal.isoformat(),
        zf_has_mark=last_cal in zf_front.index,
        es_has_mark=bool(
            last_cal in market.es_day.index and pd.notna(market.es_day.loc[last_cal, es_col])
        ),
    )


def _compute_trade_corrs(
    market: PreparedMarketData,
    e_date: dt.date,
    *,
    use_16: bool,
) -> tuple[float | None, int, float | None, float | None, float | None]:
    """Compute primary and sensitivity causal 63-session stock-bond correlations."""
    daily_drop = market.daily_rets_16_drop if use_16 else market.daily_rets_15_drop
    daily_chain = market.daily_rets_16_chain if use_16 else market.daily_rets_15_chain
    corr_63, corr_63_n = compute_corr_window(
        daily_drop, e_date, CORR_WINDOW_SESSIONS, min_periods=CORR_MIN_PERIODS
    )
    corr_63_strict, _ = compute_corr_window(
        daily_drop,
        e_date,
        CORR_WINDOW_SESSIONS,
        min_periods=CORR_MIN_PERIODS,
        require_full_window=True,
    )
    corr_63_es_chained, _ = compute_corr_window(
        daily_chain, e_date, CORR_WINDOW_SESSIONS, min_periods=CORR_MIN_PERIODS
    )
    corr_62_rets, _ = compute_corr_window(
        daily_drop, e_date, CORR_WINDOW_SESSIONS - 1, min_periods=CORR_MIN_PERIODS
    )
    return corr_63, corr_63_n, corr_63_strict, corr_63_es_chained, corr_62_rets


def _check_1455_1555_disagreement(
    market: PreparedMarketData,
    year: int,
    month: int,
) -> bool:
    """Return True if 14:55 and 15:55 ES month returns disagree in sign."""
    py, pm = prev_month(year, month)
    e_prev_15 = find_month_end(py, pm, market.both_15_dates)
    e_cur_15 = find_month_end(year, month, market.both_15_dates)
    e_prev_16 = find_month_end(py, pm, market.both_16_dates)
    e_cur_16 = find_month_end(year, month, market.both_16_dates)
    if e_prev_15 is None or e_cur_15 is None or e_prev_16 is None or e_cur_16 is None:
        return False
    r_15 = compute_es_chained_return(market.es_day, e_prev_15, e_cur_15, "mark_15")
    r_16 = compute_es_chained_return(market.es_day, e_prev_16, e_cur_16, "mark_16")
    return (r_15 > 0.0) != (r_16 > 0.0) if (r_15 != 0.0 and r_16 != 0.0) else (r_15 != r_16)


def evaluate_month_trade(
    year: int,
    month: int,
    market: PreparedMarketData,
    instruments_zf: pd.DataFrame,
    zf_desk_round_trip_bp: float,
) -> tuple[TradeRecord | None, ExclusionRecord | None, SkippedSessionNote | None]:
    """Evaluate a single calendar month under the registered EMR-1 H1 rule."""
    m_str = ym_str(year, month)
    win = window_for_month(year, month)
    clock = clock_for_month(year, month)
    use_16 = clock == "16:00"

    both_dates = market.both_16_dates if use_16 else market.both_15_dates
    zf_dates = market.zf_16_dates if use_16 else market.zf_15_dates
    zf_front = market.zf_front_16 if use_16 else market.zf_front_15
    zf_all = market.zf_all_16 if use_16 else market.zf_all_15
    es_col = "mark_16" if use_16 else "mark_15"
    es_ts_col = "ts_mark_16" if use_16 else "ts_mark_15"

    py, pm = prev_month(year, month)
    e_prev = find_month_end(py, pm, both_dates)
    e_date = find_month_end(year, month, both_dates)
    if e_prev is None:
        return (
            None,
            ExclusionRecord(month=m_str, window=win, reason=f"no_prev_month_end_at_{clock}"),
            None,
        )
    if e_date is None:
        return (
            None,
            ExclusionRecord(month=m_str, window=win, reason=f"no_month_end_at_{clock}"),
            None,
        )

    skipped_note = _check_skipped_last_session(
        year,
        month,
        window=win,
        clock=clock,
        e_date=e_date,
        market=market,
        zf_front=zf_front,
        es_col=es_col,
    )
    e_next = find_next_session(e_date, zf_dates)
    if e_next is None:
        return (
            None,
            ExclusionRecord(month=m_str, window=win, reason=f"no_next_session_at_{clock}"),
            skipped_note,
        )

    k_e = int(zf_front.loc[e_date, "instrument_id"])
    k_next = int(zf_front.loc[e_next, "instrument_id"])
    sym_next = str(zf_front.loc[e_next, "symbol"])
    if (e_date, k_next) not in zf_all.index:
        return (
            None,
            ExclusionRecord(
                month=m_str,
                window=win,
                reason=f"front_of_E_plus_1_({sym_next})_missing_mark_at_E_{e_date.isoformat()}",
            ),
            skipped_note,
        )

    es_ret = compute_es_chained_return(market.es_day, e_prev, e_date, es_col)
    if es_ret == 0.0:
        return (
            None,
            ExclusionRecord(month=m_str, window=win, reason="es_month_return_zero"),
            skipped_note,
        )
    side = -1 if es_ret > 0.0 else 1

    p_entry = float(zf_all.loc[(e_date, k_next), "open"])
    p_exit = float(zf_all.loc[(e_next, k_next), "open"])
    if (e_next, k_next) not in market.zf_all_10.index:
        msg = f"Missing 10:00 mark on {e_next} for contract ({k_next}, {sym_next})"
        raise ValueError(msg)
    p_10 = float(market.zf_all_10.loc[(e_next, k_next), "open"])

    raw_zf_bp = 1e4 * (p_exit / p_entry - 1.0) / ZF_DURATION
    gross_bp = side * raw_zf_bp
    net_bp = gross_bp - zf_desk_round_trip_bp
    tick = lookup_contract_tick(instruments_zf, k_next, sym_next, e_date)
    tick_v1_cost_bp = (
        1e4 * tick / p_entry + 1e4 * TICK_V1_FEE_USD_PER_CONTRACT / (ZF_DOLLARS_PER_POINT * p_entry)
    ) / ZF_DURATION
    bench_short_gross_bp = -raw_zf_bp
    bench_short_net_bp = bench_short_gross_bp - zf_desk_round_trip_bp

    corr_63, corr_63_n, corr_63_strict, corr_63_es_chained, corr_62_rets = _compute_trade_corrs(
        market, e_date, use_16=use_16
    )

    trade = TradeRecord(
        month=m_str,
        window=win,
        clock_ny=clock,
        e_prev_date=e_prev,
        e_date=e_date,
        e_next_date=e_next,
        contract_id=k_next,
        contract_symbol=sym_next,
        rolled_at_entry=(k_next != k_e),
        es_ret=es_ret,
        side=side,
        gross_bp=gross_bp,
        desk_cost_bp=zf_desk_round_trip_bp,
        net_bp=net_bp,
        tick_v1_cost_bp=tick_v1_cost_bp,
        tick_v1_net_bp=gross_bp - tick_v1_cost_bp,
        bench_short_gross_bp=bench_short_gross_bp,
        bench_short_net_bp=bench_short_net_bp,
        h1_minus_b_bp=net_bp - bench_short_net_bp,
        gross_before_10_bp=side * 1e4 * (p_10 / p_entry - 1.0) / ZF_DURATION,
        gross_after_10_bp=side * 1e4 * (p_exit / p_10 - 1.0) / ZF_DURATION,
        gross_after_10_additive_bp=side * 1e4 * ((p_exit - p_10) / p_entry) / ZF_DURATION,
        corr_63=corr_63,
        corr_63_n=corr_63_n,
        corr_63_strict=corr_63_strict,
        corr_63_es_chained=corr_63_es_chained,
        corr_62_rets=corr_62_rets,
        is_quarter_end=(month in {3, 6, 9, 12}),
        mark_1455_1555_disagree=_check_1455_1555_disagreement(market, year, month),
        ts_signal_mark_utc=pd.Timestamp(market.es_day.loc[e_date, es_ts_col]),
        ts_entry_mark_utc=pd.Timestamp(zf_all.loc[(e_date, k_next), "ts"]),
        ts_exit_mark_utc=pd.Timestamp(zf_all.loc[(e_next, k_next), "ts"]),
    )
    return trade, None, skipped_note


def run_h1_trades(
    market: PreparedMarketData,
    instruments_zf: pd.DataFrame,
    zf_desk_round_trip_bp: float,
    months: Sequence[tuple[int, int]],
) -> tuple[list[TradeRecord], list[ExclusionRecord], list[SkippedSessionNote]]:
    """Run H1 across all requested months and assert exhaustive accounting."""
    trades: list[TradeRecord] = []
    exclusions: list[ExclusionRecord] = []
    skipped_notes: list[SkippedSessionNote] = []

    for year, month in months:
        trade, excl, skip = evaluate_month_trade(
            year, month, market, instruments_zf, zf_desk_round_trip_bp
        )
        if skip is not None:
            skipped_notes.append(skip)
        if trade is not None:
            trades.append(trade)
        elif excl is not None:
            exclusions.append(excl)
        else:
            msg = f"Month {ym_str(year, month)} produced neither a trade nor an exclusion"
            raise RuntimeError(msg)

    if len(trades) + len(exclusions) != len(months):
        msg = (
            f"Month accounting mismatch: {len(trades)} traded + {len(exclusions)} excluded "
            f"!= {len(months)} calendar months"
        )
        raise RuntimeError(msg)
    return trades, exclusions, skipped_notes


def nw_t_stat(values: npt.ArrayLike) -> float:
    """Newey-West t-statistic of the mean with Bartlett lag max(floor(4*(T/100)^(2/9)), 2)."""
    v = np.asarray(values, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    lag = max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)
    eff_lag = min(lag, n - 1)
    e = v - float(v.mean())
    s = float(e @ e) / n
    for k in range(1, eff_lag + 1):
        weight = 1.0 - k / (eff_lag + 1)
        s += 2.0 * weight * float(e[k:] @ e[:-k]) / n
    if s <= 0.0:
        return math.nan
    return float(v.mean() / math.sqrt(s / n))


def clean_float(x: float | None) -> float | None:
    """Convert non-finite floats to None for strict JSON serialisation."""
    if x is None or not math.isfinite(x):
        return None
    return float(x)


def basic_series_stats(values: Sequence[float]) -> dict[str, Any]:
    """Compute mean, median, sd, hit rate, NW t, and annualised Sharpe (sqrt(12))."""
    arr = np.asarray(values, dtype=np.float64)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n == 0:
        return {
            "n": 0,
            "mean_bp": None,
            "median_bp": None,
            "sd_bp": None,
            "hit_rate": None,
            "nw_t": None,
            "sharpe_ann": None,
        }
    mean_v = float(arr.mean())
    med_v = float(np.median(arr))
    sd_v = float(arr.std(ddof=1)) if n > 1 else math.nan
    hit_v = float((arr > 0.0).mean())
    t_v = nw_t_stat(arr)
    sr_v = (
        (mean_v / sd_v) * math.sqrt(TRADES_PER_YEAR)
        if (math.isfinite(sd_v) and sd_v > 0.0)
        else math.nan
    )
    return {
        "n": n,
        "mean_bp": clean_float(mean_v),
        "median_bp": clean_float(med_v),
        "sd_bp": clean_float(sd_v),
        "hit_rate": clean_float(hit_v),
        "nw_t": clean_float(t_v),
        "sharpe_ann": clean_float(sr_v),
    }


def summarize_subset(trades: Sequence[TradeRecord]) -> dict[str, Any]:
    """Summarize gross and desk-v1 net performance for a trade subset."""
    n = len(trades)
    if n == 0:
        return {
            "n": 0,
            "n_long": 0,
            "n_short": 0,
            "gross": basic_series_stats([]),
            "net": basic_series_stats([]),
            "mean_net_usd": None,
            "net_usd_per_year": None,
        }
    gross_vals = [t.gross_bp for t in trades]
    net_vals = [t.net_bp for t in trades]
    net_stats = basic_series_stats(net_vals)
    mean_net = net_stats["mean_bp"]
    mean_net_usd = DECISION_DV01_USD * mean_net if mean_net is not None else None
    return {
        "n": n,
        "n_long": sum(1 for t in trades if t.side > 0),
        "n_short": sum(1 for t in trades if t.side < 0),
        "gross": basic_series_stats(gross_vals),
        "net": net_stats,
        "mean_net_usd": clean_float(mean_net_usd),
        "net_usd_per_year": clean_float(
            mean_net_usd * TRADES_PER_YEAR if mean_net_usd is not None else None
        ),
    }


def _compute_by_year_and_loyo(
    trades: Sequence[TradeRecord],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build calendar-year summary rows and leave-one-year-out NW t ranges."""
    years = sorted({t.e_date.year for t in trades})
    by_year: list[dict[str, Any]] = []
    loyo_rows: list[dict[str, Any]] = []
    for y in years:
        y_trades = [t for t in trades if t.e_date.year == y]
        rem_trades = [t for t in trades if t.e_date.year != y]
        y_gross = [t.gross_bp for t in y_trades]
        y_net = [t.net_bp for t in y_trades]
        by_year.append(
            {
                "year": y,
                "n": len(y_trades),
                "n_long": sum(1 for t in y_trades if t.side > 0),
                "n_short": sum(1 for t in y_trades if t.side < 0),
                "mean_gross_bp": clean_float(float(np.mean(y_gross))),
                "mean_net_bp": clean_float(float(np.mean(y_net))),
                "sum_net_bp": clean_float(float(np.sum(y_net))),
                "sd_bp": clean_float(float(np.std(y_net, ddof=1))) if len(y_net) > 1 else None,
                "hit_rate_net": clean_float(float(np.mean([v > 0.0 for v in y_net]))),
            }
        )
        loyo_rows.append(
            {
                "omitted_year": y,
                "n_remaining": len(rem_trades),
                "net_nw_t": clean_float(nw_t_stat([t.net_bp for t in rem_trades])),
                "gross_nw_t": clean_float(nw_t_stat([t.gross_bp for t in rem_trades])),
                "net_mean_bp": clean_float(float(np.mean([t.net_bp for t in rem_trades]))),
            }
        )

    loyo_net_valid = [r for r in loyo_rows if r["net_nw_t"] is not None]
    loyo_gross_valid = [r for r in loyo_rows if r["gross_nw_t"] is not None]
    loyo_net_min = min(loyo_net_valid, key=lambda r: float(r["net_nw_t"]))
    loyo_net_max = max(loyo_net_valid, key=lambda r: float(r["net_nw_t"]))
    loyo_gross_min = min(loyo_gross_valid, key=lambda r: float(r["gross_nw_t"]))
    loyo_gross_max = max(loyo_gross_valid, key=lambda r: float(r["gross_nw_t"]))
    loyo_summary: dict[str, Any] = {
        "net_t_min": loyo_net_min["net_nw_t"],
        "net_t_min_omitted_year": loyo_net_min["omitted_year"],
        "net_t_max": loyo_net_max["net_nw_t"],
        "net_t_max_omitted_year": loyo_net_max["omitted_year"],
        "gross_t_min": loyo_gross_min["gross_nw_t"],
        "gross_t_min_omitted_year": loyo_gross_min["omitted_year"],
        "gross_t_max": loyo_gross_max["gross_nw_t"],
        "gross_t_max_omitted_year": loyo_gross_max["omitted_year"],
        "by_omitted_year": loyo_rows,
    }
    return by_year, loyo_summary


def _build_descriptions(trades: Sequence[TradeRecord], mean_gross_bp: float) -> dict[str, Any]:
    """Build README section 3 descriptive splits for one window."""
    before_10_stats = basic_series_stats([t.gross_before_10_bp for t in trades])
    after_10_stats = basic_series_stats([t.gross_after_10_bp for t in trades])
    after_10_add_stats = basic_series_stats([t.gross_after_10_additive_bp for t in trades])

    def split_by_corr(attr: str) -> dict[str, Any]:
        neg = [
            t for t in trades if (getattr(t, attr) is not None and float(getattr(t, attr)) < 0.0)
        ]
        pos = [
            t for t in trades if (getattr(t, attr) is not None and float(getattr(t, attr)) >= 0.0)
        ]
        missing = [t for t in trades if getattr(t, attr) is None]
        return {
            "corr_negative": summarize_subset(neg),
            "corr_non_negative": summarize_subset(pos),
            "missing_months": [t.month for t in missing],
        }

    disagree_all = [t.month for t in trades if t.mark_1455_1555_disagree]
    disagree_2021_plus = [
        t.month for t in trades if t.clock_ny == "16:00" and t.mark_1455_1555_disagree
    ]
    clock_15_trades = [t for t in trades if t.clock_ny == "15:00"]
    clock_16_trades = [t for t in trades if t.clock_ny == "16:00"]

    return {
        "split_10_00_gross": {
            "before_10_00": before_10_stats,
            "after_10_00": after_10_stats,
            "after_10_00_additive": after_10_add_stats,
            "share_before_10_00": clean_float(
                (float(before_10_stats["mean_bp"]) / mean_gross_bp)
                if (before_10_stats["mean_bp"] is not None and mean_gross_bp != 0.0)
                else math.nan
            ),
        },
        "stock_bond_corr_63": {
            "primary_es_roll_drop_min20": split_by_corr("corr_63"),
            "alt_strict_63_sessions": split_by_corr("corr_63_strict"),
            "alt_es_roll_chained": split_by_corr("corr_63_es_chained"),
            "alt_62_returns": split_by_corr("corr_62_rets"),
        },
        "quarter_end_split": {
            "quarter_end": summarize_subset([t for t in trades if t.is_quarter_end]),
            "non_quarter_end": summarize_subset([t for t in trades if not t.is_quarter_end]),
        },
        "es_mark_1455_vs_1555_sign_disagreement": {
            "count_all_months": len(disagree_all),
            "months_all": disagree_all,
            "count_clock_16_months_2021_plus": len(disagree_2021_plus),
            "months_clock_16_2021_plus": disagree_2021_plus,
            "n_clock_16_months": len(clock_16_trades),
        },
        "clock_subperiods": {
            "clock_15_00": summarize_subset(clock_15_trades),
            "clock_16_00": summarize_subset(clock_16_trades),
        },
    }


def summarize_window(
    window: str,
    trades: Sequence[TradeRecord],
    exclusions: Sequence[ExclusionRecord],
) -> dict[str, Any]:
    """Compute every README section 3 statistic for one window (never pooled)."""
    if not trades:
        msg = f"No trades in window {window}"
        raise ValueError(msg)

    gross_arr = np.array([t.gross_bp for t in trades], dtype=np.float64)
    cost_arr = np.array([t.desk_cost_bp for t in trades], dtype=np.float64)
    net_arr = np.array([t.net_bp for t in trades], dtype=np.float64)
    tick_cost_arr = np.array([t.tick_v1_cost_bp for t in trades], dtype=np.float64)
    tick_net_arr = np.array([t.tick_v1_net_bp for t in trades], dtype=np.float64)
    bench_gross_arr = np.array([t.bench_short_gross_bp for t in trades], dtype=np.float64)
    bench_net_arr = np.array([t.bench_short_net_bp for t in trades], dtype=np.float64)
    diff_b_arr = np.array([t.h1_minus_b_bp for t in trades], dtype=np.float64)

    n = len(trades)
    long_gross_sum = sum(t.gross_bp for t in trades if t.side > 0)
    if abs(float(diff_b_arr.mean()) - 2.0 * long_gross_sum / n) > 1e-10:
        msg = "Algebraic identity check failed for H1 - (b)"
        raise RuntimeError(msg)

    mean_gross_bp = float(gross_arr.mean())
    mean_cost_bp = float(cost_arr.mean())
    mean_net_bp = float(net_arr.mean())
    mean_tick_net_bp = float(tick_net_arr.mean())
    mean_bench_net_bp = float(bench_net_arr.mean())
    mean_diff_b_bp = float(diff_b_arr.mean())

    best_idx = int(np.argmax(net_arr))
    worst_idx = int(np.argmin(net_arr))
    by_year, loyo_summary = _compute_by_year_and_loyo(trades)
    nw_lag_used = max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)

    return {
        "window": window,
        "month_range": [trades[0].month, trades[-1].month],
        "n_trades": n,
        "n_long": sum(1 for t in trades if t.side > 0),
        "n_short": sum(1 for t in trades if t.side < 0),
        "n_excluded": len(exclusions),
        "n_rolled_at_entry": sum(1 for t in trades if t.rolled_at_entry),
        "nw_lag": nw_lag_used,
        "gross": {
            **basic_series_stats(gross_arr.tolist()),
            "mean_usd": mean_gross_bp * DECISION_DV01_USD,
            "usd_per_year": mean_gross_bp * DECISION_DV01_USD * TRADES_PER_YEAR,
        },
        "desk_v1_cost": {
            "mean_cost_bp": mean_cost_bp,
            "mean_cost_usd": mean_cost_bp * DECISION_DV01_USD,
            "cost_usd_per_year": mean_cost_bp * DECISION_DV01_USD * TRADES_PER_YEAR,
            "gross_to_cost_ratio": clean_float(
                mean_gross_bp / mean_cost_bp if mean_cost_bp > 0.0 else math.nan
            ),
        },
        "net_desk_v1": {
            **basic_series_stats(net_arr.tolist()),
            "mean_usd": mean_net_bp * DECISION_DV01_USD,
            "usd_per_year": mean_net_bp * DECISION_DV01_USD * TRADES_PER_YEAR,
        },
        "extremes": {
            "best_trade": {
                "month": trades[best_idx].month,
                "e_date": trades[best_idx].e_date.isoformat(),
                "side": trades[best_idx].side,
                "gross_bp": trades[best_idx].gross_bp,
                "net_bp": trades[best_idx].net_bp,
            },
            "worst_trade": {
                "month": trades[worst_idx].month,
                "e_date": trades[worst_idx].e_date.isoformat(),
                "side": trades[worst_idx].side,
                "gross_bp": trades[worst_idx].gross_bp,
                "net_bp": trades[worst_idx].net_bp,
            },
            "mean_net_without_best_bp": float(np.delete(net_arr, best_idx).mean()),
            "mean_net_without_worst_bp": float(np.delete(net_arr, worst_idx).mean()),
            "mean_gross_without_best_bp": float(np.delete(gross_arr, best_idx).mean()),
            "mean_gross_without_worst_bp": float(np.delete(gross_arr, worst_idx).mean()),
        },
        "leave_one_year_out": loyo_summary,
        "by_year": by_year,
        "tick_v1_stress": {
            "mean_cost_bp": float(tick_cost_arr.mean()),
            **basic_series_stats(tick_net_arr.tolist()),
            "mean_usd": mean_tick_net_bp * DECISION_DV01_USD,
            "usd_per_year": mean_tick_net_bp * DECISION_DV01_USD * TRADES_PER_YEAR,
        },
        "by_side": {
            "long_es_down": summarize_subset([t for t in trades if t.side > 0]),
            "short_es_up": summarize_subset([t for t in trades if t.side < 0]),
        },
        "benchmark_b_constant_short": {
            "gross": {
                **basic_series_stats(bench_gross_arr.tolist()),
                "mean_usd": float(bench_gross_arr.mean()) * DECISION_DV01_USD,
                "usd_per_year": float(bench_gross_arr.mean()) * DECISION_DV01_USD * TRADES_PER_YEAR,
            },
            "net_desk_v1": {
                **basic_series_stats(bench_net_arr.tolist()),
                "mean_usd": mean_bench_net_bp * DECISION_DV01_USD,
                "usd_per_year": mean_bench_net_bp * DECISION_DV01_USD * TRADES_PER_YEAR,
            },
            "h1_minus_b": {
                **basic_series_stats(diff_b_arr.tolist()),
                "mean_usd": mean_diff_b_bp * DECISION_DV01_USD,
                "usd_per_year": mean_diff_b_bp * DECISION_DV01_USD * TRADES_PER_YEAR,
            },
        },
        "descriptions": _build_descriptions(trades, mean_gross_bp),
    }


def collect_quality_and_degraded_touches(
    trades: Sequence[TradeRecord],
    quality_df: pd.DataFrame,
    dataset_condition_df: pd.DataFrame,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """List quality.csv and degraded dataset_condition rows touching E or E+1 (never drop)."""
    q_rows = quality_df.copy()
    q_rows["d_from"] = pd.to_datetime(q_rows["date_from"]).dt.date
    q_rows["d_to"] = pd.to_datetime(q_rows["date_to"]).dt.date

    quality_touches: list[dict[str, Any]] = []
    for _, q in q_rows.iterrows():
        root = str(q["root"])
        if root not in {"*", "ZF", "ES"}:
            continue
        d_from: dt.date = q["d_from"]
        d_to: dt.date = q["d_to"]
        hit_months = [
            t.month
            for t in trades
            if (d_from <= t.e_date <= d_to) or (d_from <= t.e_next_date <= d_to)
        ]
        if hit_months:
            quality_touches.append(
                {
                    "date_from": str(q["date_from"]),
                    "date_to": str(q["date_to"]),
                    "root": root,
                    "schema": str(q["schema"]),
                    "action": str(q["action"]),
                    "reason": str(q["reason"]),
                    "n_trades_touched": len(hit_months),
                    "first_month": hit_months[0],
                    "last_month": hit_months[-1],
                }
            )

    dc_bad = dataset_condition_df[dataset_condition_df["condition"] != "available"].copy()
    dc_map: dict[dt.date, str] = {
        pd.Timestamp(row["date"]).date(): str(row["condition"]) for _, row in dc_bad.iterrows()
    }
    degraded_touches: list[dict[str, Any]] = []
    for t in trades:
        e_cond = dc_map.get(t.e_date)
        e1_cond = dc_map.get(t.e_next_date)
        if e_cond is not None or e1_cond is not None:
            degraded_touches.append(
                {
                    "month": t.month,
                    "window": t.window,
                    "e_date": t.e_date.isoformat(),
                    "e_condition": e_cond or "available",
                    "e_next_date": t.e_next_date.isoformat(),
                    "e_next_condition": e1_cond or "available",
                }
            )
    return quality_touches, degraded_touches


def _assert_monotonic_trades(baseline_trades: Sequence[TradeRecord]) -> None:
    """Assert strict chronological ordering of trade entry, exit, and signal timestamps."""
    for i in range(1, len(baseline_trades)):
        prev_t = baseline_trades[i - 1]
        cur_t = baseline_trades[i]
        if not (prev_t.ts_exit_mark_utc < cur_t.ts_entry_mark_utc < cur_t.ts_exit_mark_utc):
            msg = f"Non-monotonic trade exit/entry timestamps at {prev_t.month} -> {cur_t.month}"
            raise RuntimeError(msg)
        if not (prev_t.ts_signal_mark_utc < cur_t.ts_signal_mark_utc):
            msg = f"Non-monotonic signal timestamps at {prev_t.month} -> {cur_t.month}"
            raise RuntimeError(msg)


def _verify_single_trade_from_corrupted(
    base: TradeRecord,
    zf_work: pd.DataFrame,
    es_work: pd.DataFrame,
    zf_desk_round_trip_bp: float,
) -> tuple[float, float, float]:
    """Recompute one trade directly from future-corrupted ZF/ES bar frames."""
    es_span = es_work[
        (es_work["session_date"] >= base.e_prev_date) & (es_work["session_date"] <= base.e_date)
    ]
    es_hm = "15:54" if base.clock_ny == "16:00" else "14:54"
    es_day_sub = es_span.groupby("session_date", sort=True).agg(
        instrument_id=("instrument_id", "first"),
        first_open=("open", "first"),
        last_close=("close", "last"),
    )
    es_day_sub["mark"] = es_span[es_span["hm"] == es_hm].set_index("session_date")["close"]
    re_es_ret = compute_es_chained_return(es_day_sub, base.e_prev_date, base.e_date, "mark")
    re_side = -1 if re_es_ret > 0.0 else 1

    # Verify ZF entry, exit, and 10:00 open from corrupted zf_work
    zf_e_row = zf_work[
        (zf_work["session_date"] == base.e_date)
        & (zf_work["instrument_id"] == base.contract_id)
        & (zf_work["hm"] == base.clock_ny)
    ]
    zf_e1_row = zf_work[
        (zf_work["session_date"] == base.e_next_date)
        & (zf_work["instrument_id"] == base.contract_id)
        & (zf_work["hm"] == base.clock_ny)
    ]
    zf_10_row = zf_work[
        (zf_work["session_date"] == base.e_next_date)
        & (zf_work["instrument_id"] == base.contract_id)
        & (zf_work["hm"] == "10:00")
    ]
    p_in = float(zf_e_row["open"].iloc[0])
    p_out = float(zf_e1_row["open"].iloc[0])
    p_10 = float(zf_10_row["open"].iloc[0])
    re_gross = re_side * 1e4 * (p_out / p_in - 1.0) / ZF_DURATION
    re_net = re_gross - zf_desk_round_trip_bp
    re_b10 = re_side * 1e4 * (p_10 / p_in - 1.0) / ZF_DURATION
    re_a10 = re_side * 1e4 * (p_out / p_10 - 1.0) / ZF_DURATION

    if (
        re_side != base.side
        or re_es_ret != base.es_ret
        or re_gross != base.gross_bp
        or re_net != base.net_bp
        or re_b10 != base.gross_before_10_bp
        or re_a10 != base.gross_after_10_bp
    ):
        msg = f"Causality mismatch on trade {base.month}"
        raise AssertionError(msg)
    return abs(re_es_ret - base.es_ret), abs(re_gross - base.gross_bp), abs(re_net - base.net_bp)


def _verify_entry_time_causality(
    zf_bars: pd.DataFrame,
    es_bars: pd.DataFrame,
    baseline_trades: Sequence[TradeRecord],
    checkpoint_indices: Sequence[int],
    rng: np.random.Generator,
) -> int:
    """Verify signal and 63-session correlation when ZF bars after entry are corrupted."""
    ohlc_cols = ["open", "high", "low", "close"]
    for idx in checkpoint_indices:
        base = baseline_trades[idx]
        zf_cut_df = zf_bars.copy()
        es_cut_df = es_bars.copy()
        zf_after_entry = zf_cut_df["ts"] > base.ts_entry_mark_utc
        es_after_sig = es_cut_df["ts"] > base.ts_signal_mark_utc
        zf_cut_df.loc[zf_after_entry, ohlc_cols] = rng.uniform(
            500.0, 999.0, size=(int(zf_after_entry.sum()), 4)
        )
        es_cut_df.loc[es_after_sig, ohlc_cols] = rng.uniform(
            50_000.0, 99_999.0, size=(int(es_after_sig.sum()), 4)
        )
        m_corrupt = prepare_market_data(zf_cut_df, es_cut_df)
        year, month = (int(p) for p in base.month.split("-"))
        use_16 = base.clock_ny == "16:00"
        both = m_corrupt.both_16_dates if use_16 else m_corrupt.both_15_dates
        py, pm = prev_month(year, month)
        e_prev_c = find_month_end(py, pm, both)
        e_date_c = find_month_end(year, month, both)
        if e_prev_c != base.e_prev_date or e_date_c != base.e_date:
            msg = f"Entry-time causality mismatch on dates for {base.month}"
            raise AssertionError(msg)
        es_col = "mark_16" if use_16 else "mark_15"
        ret_c = compute_es_chained_return(m_corrupt.es_day, e_prev_c, e_date_c, es_col)
        daily_drop = m_corrupt.daily_rets_16_drop if use_16 else m_corrupt.daily_rets_15_drop
        corr_c, _ = compute_corr_window(
            daily_drop, e_date_c, CORR_WINDOW_SESSIONS, min_periods=CORR_MIN_PERIODS
        )
        if ret_c != base.es_ret or corr_c != base.corr_63:
            msg = f"Entry-time causality mismatch on signal/corr for {base.month}"
            raise AssertionError(msg)
    return len(checkpoint_indices)


def run_causality_self_check(
    zf_bars: pd.DataFrame,
    es_bars: pd.DataFrame,
    instruments_zf: pd.DataFrame,
    zf_desk_round_trip_bp: float,
    baseline_trades: Sequence[TradeRecord],
) -> dict[str, Any]:
    """Corrupt every ZF price after exit and every ES price after signal mark; verify identity."""
    rng = np.random.default_rng(20261207)
    _assert_monotonic_trades(baseline_trades)

    zf_work = zf_bars.sort_values(["ts", "instrument_id"]).copy()
    es_work = es_bars.sort_values(["ts", "instrument_id"]).copy()
    zf_work["session_date"] = normalize_session_date(zf_work["session_date"])
    es_work["session_date"] = normalize_session_date(es_work["session_date"])
    zf_work["hm"] = zf_work["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")
    es_work["hm"] = es_work["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")

    ohlc_cols = ["open", "high", "low", "close"]
    zf_ts = zf_work["ts"]
    es_ts = es_work["ts"]
    zf_prev_cutoff: pd.Timestamp | None = None
    es_prev_cutoff: pd.Timestamp | None = None

    n_trades = len(baseline_trades)
    checkpoint_indices = sorted(
        {
            i
            for i in (0, n_trades // 4, n_trades // 2, 101, 102, 125, 126, n_trades - 1)
            if 0 <= i < n_trades
        }
    )
    checkpoint_set = set(checkpoint_indices)

    max_es_diff = max_gross_diff = max_net_diff = max_corr_diff = 0.0
    full_pipeline_checked = 0
    for idx in range(n_trades - 1, -1, -1):
        base = baseline_trades[idx]
        cur_zf_cut, cur_es_cut = base.ts_exit_mark_utc, base.ts_signal_mark_utc
        zf_band = (
            (zf_ts > cur_zf_cut)
            if zf_prev_cutoff is None
            else ((zf_ts > cur_zf_cut) & (zf_ts <= zf_prev_cutoff))
        )
        es_band = (
            (es_ts > cur_es_cut)
            if es_prev_cutoff is None
            else ((es_ts > cur_es_cut) & (es_ts <= es_prev_cutoff))
        )
        if zf_band.any():
            zf_work.loc[zf_band, ohlc_cols] = rng.uniform(
                500.0, 999.0, size=(int(zf_band.sum()), 4)
            )
        if es_band.any():
            es_work.loc[es_band, ohlc_cols] = rng.uniform(
                50_000.0, 99_999.0, size=(int(es_band.sum()), 4)
            )
        zf_prev_cutoff, es_prev_cutoff = cur_zf_cut, cur_es_cut

        if idx in checkpoint_set:
            year, month = (int(p) for p in base.month.split("-"))
            corrupted_market = prepare_market_data(
                zf_work.drop(columns=["hm"]), es_work.drop(columns=["hm"])
            )
            chk_trade, chk_excl, _ = evaluate_month_trade(
                year, month, corrupted_market, instruments_zf, zf_desk_round_trip_bp
            )
            if chk_excl is not None or chk_trade is None:
                msg = f"Causality failure: corrupted future broke trade {base.month}: {chk_excl}"
                raise AssertionError(msg)
            _assert_trade_equal(base, chk_trade)
            if base.corr_63 is not None and chk_trade.corr_63 is not None:
                max_corr_diff = max(max_corr_diff, abs(base.corr_63 - chk_trade.corr_63))
            full_pipeline_checked += 1

        d_es, d_g, d_n = _verify_single_trade_from_corrupted(
            base, zf_work, es_work, zf_desk_round_trip_bp
        )
        max_es_diff = max(max_es_diff, d_es)
        max_gross_diff = max(max_gross_diff, d_g)
        max_net_diff = max(max_net_diff, d_n)

    entry_checked = _verify_entry_time_causality(
        zf_bars, es_bars, baseline_trades, checkpoint_indices, rng
    )
    return {
        "passed": True,
        "all_trades_checked": n_trades,
        "full_pipeline_checkpoints_checked": full_pipeline_checked,
        "entry_time_signal_corr_checkpoints_checked": entry_checked,
        "max_abs_es_ret_diff": max_es_diff,
        "max_abs_gross_bp_diff": max_gross_diff,
        "max_abs_net_bp_diff": max_net_diff,
        "max_abs_corr_63_diff": max_corr_diff,
    }


def _assert_trade_equal(expected: TradeRecord, actual: TradeRecord) -> None:
    """Assert exact identity between baseline and future-corrupted trade outputs."""
    if (
        expected.e_date != actual.e_date
        or expected.e_next_date != actual.e_next_date
        or expected.contract_id != actual.contract_id
        or expected.side != actual.side
        or expected.es_ret != actual.es_ret
        or expected.gross_bp != actual.gross_bp
        or expected.net_bp != actual.net_bp
        or expected.tick_v1_net_bp != actual.tick_v1_net_bp
        or expected.gross_before_10_bp != actual.gross_before_10_bp
        or expected.gross_after_10_bp != actual.gross_after_10_bp
        or expected.corr_63 != actual.corr_63
    ):
        msg = f"Trade {expected.month} changed under future corruption: {expected} != {actual}"
        raise AssertionError(msg)


def write_trades_csv(path: Path, trades: Sequence[TradeRecord]) -> None:
    """Write trades.csv with month, E date, side, gross bp, net bp only (no prices)."""
    rows = [
        {
            "month": t.month,
            "e_date": t.e_date.isoformat(),
            "side": t.side,
            "gross_bp": f"{0.0 if t.gross_bp == 0.0 else t.gross_bp:.6f}",
            "net_bp": f"{0.0 if t.net_bp == 0.0 else t.net_bp:.6f}",
        }
        for t in trades
    ]
    pd.DataFrame(rows).to_csv(path, index=False)


def build_trial_records(
    dev_summary: Mapping[str, Any],
    val_summary: Mapping[str, Any],
    script_sha256: str,
) -> list[dict[str, Any]]:
    """Build JSONL trial records for development and validation windows."""
    records: list[dict[str, Any]] = []
    for sample, summary in (("development", dev_summary), ("validation", val_summary)):
        n_obs = int(summary["n_trades"])
        items: list[tuple[str, float | None, str, str, str]] = [
            (
                "gross_mean_bp",
                summary["gross"]["mean_bp"],
                "bp",
                "gross",
                "H1 gross mean per trade",
            ),
            ("gross_nw_t", summary["gross"]["nw_t"], "t", "gross", "H1 gross NW t"),
            (
                "desk_cost_bp",
                summary["desk_v1_cost"]["mean_cost_bp"],
                "bp",
                "desk-v1",
                "ZF round-trip desk cost at USD 3k DV01",
            ),
            (
                "gross_to_cost_ratio",
                summary["desk_v1_cost"]["gross_to_cost_ratio"],
                "ratio",
                "desk-v1",
                "H1 gross mean divided by desk-v1 round-trip cost",
            ),
            (
                "net_mean_bp",
                summary["net_desk_v1"]["mean_bp"],
                "bp",
                "desk-v1",
                "H1 net mean per trade at USD 3k DV01",
            ),
            (
                "net_mean_usd",
                summary["net_desk_v1"]["mean_usd"],
                "usd",
                "desk-v1",
                "H1 net mean USD per trade at USD 3k DV01",
            ),
            (
                "net_usd_per_year",
                summary["net_desk_v1"]["usd_per_year"],
                "usd_per_year",
                "desk-v1",
                "H1 annualised USD net P&L (12 trades/yr) at USD 3k DV01",
            ),
            (
                "net_median_bp",
                summary["net_desk_v1"]["median_bp"],
                "bp",
                "desk-v1",
                "H1 net median per trade",
            ),
            (
                "net_sd_bp",
                summary["net_desk_v1"]["sd_bp"],
                "bp",
                "desk-v1",
                "H1 net standard deviation per trade",
            ),
            (
                "net_hit_rate",
                summary["net_desk_v1"]["hit_rate"],
                "fraction",
                "desk-v1",
                "H1 net hit rate",
            ),
            (
                "net_nw_t",
                summary["net_desk_v1"]["nw_t"],
                "t",
                "desk-v1",
                f"H1 net NW t (lag={summary['nw_lag']})",
            ),
            (
                "net_sharpe_ann",
                summary["net_desk_v1"]["sharpe_ann"],
                "sharpe",
                "desk-v1",
                "H1 net annualised Sharpe (sqrt(12))",
            ),
            (
                "tick_v1_net_mean_bp",
                summary["tick_v1_stress"]["mean_bp"],
                "bp",
                "tick-v1",
                "H1 tick-v1 stress net mean per trade",
            ),
            (
                "tick_v1_net_nw_t",
                summary["tick_v1_stress"]["nw_t"],
                "t",
                "tick-v1",
                "H1 tick-v1 stress net NW t",
            ),
            (
                "tick_v1_net_sharpe_ann",
                summary["tick_v1_stress"]["sharpe_ann"],
                "sharpe",
                "tick-v1",
                "H1 tick-v1 stress annualised Sharpe",
            ),
            (
                "benchmark_b_net_mean_bp",
                summary["benchmark_b_constant_short"]["net_desk_v1"]["mean_bp"],
                "bp",
                "desk-v1",
                "Constant-short benchmark (b) net mean per trade",
            ),
            (
                "h1_minus_b_mean_bp",
                summary["benchmark_b_constant_short"]["h1_minus_b"]["mean_bp"],
                "bp",
                "desk-v1",
                "H1 minus constant-short benchmark (b) mean per trade",
            ),
            (
                "h1_minus_b_nw_t",
                summary["benchmark_b_constant_short"]["h1_minus_b"]["nw_t"],
                "t",
                "desk-v1",
                "H1 minus constant-short benchmark (b) NW t",
            ),
        ]
        for metric, value, unit, cost_id, note in items:
            records.append(
                {
                    "candidate_id": CANDIDATE_ID,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "n_obs": n_obs,
                    "cost_id": cost_id,
                    "code": script_sha256,
                    "status": "ok",
                    "note": note,
                }
            )
    return records


def fmt(value: float | None, digits: int = 3, signed: bool = False) -> str:
    """Format a numeric statistic cleanly for Markdown."""
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{value:+.{digits}f}" if signed else f"{value:.{digits}f}"


def fmt_usd(value: float | None) -> str:
    """Format a USD figure cleanly for Markdown."""
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{value:+,.0f}"


def fmt_pct(value: float | None) -> str:
    """Format a fraction as percentage for Markdown."""
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{100.0 * value:.1f}%"


def _render_window_descriptions(window: str, n_trades: int, desc: Mapping[str, Any]) -> list[str]:
    """Render descriptive split tables for one window."""
    sp10 = desc["split_10_00_gross"]
    b10 = sp10["before_10_00"]
    a10 = sp10["after_10_00"]
    a10_add = sp10["after_10_00_additive"]
    lines: list[str] = [
        "",
        "### Descriptions (not gates)",
        "",
        "#### 10:00 ET split (gross bp on E+1)",
        "",
        "| Leg | N | Mean Gross (bp) | Median (bp) | S.d. (bp) | Hit Rate | NW t |",
        "|---|---:|---:|---:|---:|---:|---:|",
        (
            f"| Mark on E -> 10:00 open on E+1 | {b10['n']} | {fmt(b10['mean_bp'], 4, True)} | "
            f"{fmt(b10['median_bp'], 4, True)} | {fmt(b10['sd_bp'], 4)} | "
            f"{fmt_pct(b10['hit_rate'])} | {fmt(b10['nw_t'], 3, True)} |"
        ),
        (
            f"| 10:00 open on E+1 -> Mark on E+1 (simple) | {a10['n']} | "
            f"{fmt(a10['mean_bp'], 4, True)} | {fmt(a10['median_bp'], 4, True)} | "
            f"{fmt(a10['sd_bp'], 4)} | {fmt_pct(a10['hit_rate'])} | {fmt(a10['nw_t'], 3, True)} |"
        ),
        (
            f"| 10:00 open on E+1 -> Mark on E+1 (additive, /P_E) | {a10_add['n']} | "
            f"{fmt(a10_add['mean_bp'], 4, True)} | {fmt(a10_add['median_bp'], 4, True)} | "
            f"{fmt(a10_add['sd_bp'], 4)} | {fmt_pct(a10_add['hit_rate'])} | "
            f"{fmt(a10_add['nw_t'], 3, True)} |"
        ),
        "",
        f"- Share of total gross mean realized before 10:00 ET: "
        f"**{fmt_pct(sp10['share_before_10_00'])}**.",
        "",
        "#### Stock-bond correlation split (63 sessions ending at E, causal)",
        "",
        "Primary reading: Pearson correlation of daily ES and ZF mark-to-mark price returns at "
        "clock `c(m)` over the 63 daily returns ending at `E` (ZF uses `front(s)` same-contract "
        "returns; ES roll days dropped; `min_periods=20` so early months with fewer than 63 "
        "prior sessions still use all available causal history). Three sensitivity readings "
        "are shown beside it.",
        "",
        "| Reading / Bucket | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | "
        "Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    corr_map = desc["stock_bond_corr_63"]
    for label, key in (
        ("Primary (ES roll drop, min 20)", "primary_es_roll_drop_min20"),
        ("Alt A (strict 63 sessions)", "alt_strict_63_sessions"),
        ("Alt B (ES roll chained)", "alt_es_roll_chained"),
        ("Alt C (62 returns = 63 dates)", "alt_62_returns"),
    ):
        blk = corr_map[key]
        for b_lbl, b_key in (("corr < 0", "corr_negative"), ("corr >= 0", "corr_non_negative")):
            s = blk[b_key]
            lines.append(
                f"| {label}: {b_lbl} | {s['n']} | {s['n_long']} / {s['n_short']} | "
                f"{fmt(s['gross']['mean_bp'], 4, True)} | {fmt(s['net']['mean_bp'], 4, True)} | "
                f"{fmt(s['net']['median_bp'], 4, True)} | {fmt(s['net']['sd_bp'], 4)} | "
                f"{fmt_pct(s['net']['hit_rate'])} | {fmt(s['net']['nw_t'], 3, True)} |"
            )
        if blk["missing_months"]:
            miss_str = ", ".join(blk["missing_months"])
            lines.append(
                f"| {label}: insufficient history | {len(blk['missing_months'])} | "
                f"- | - | - | - | - | - | ({miss_str}) |"
            )

    qe = desc["quarter_end_split"]
    lines.extend(
        [
            "",
            "#### Quarter-end vs non-quarter-end months",
            "",
            "| Bucket | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | "
            "Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            *(
                f"| {label} | {qe[key]['n']} | {qe[key]['n_long']} / {qe[key]['n_short']} | "
                f"{fmt(qe[key]['gross']['mean_bp'], 4, True)} | "
                f"{fmt(qe[key]['net']['mean_bp'], 4, True)} | "
                f"{fmt(qe[key]['net']['median_bp'], 4, True)} | "
                f"{fmt(qe[key]['net']['sd_bp'], 4)} | "
                f"{fmt_pct(qe[key]['net']['hit_rate'])} | {fmt(qe[key]['net']['nw_t'], 3, True)} |"
                for label, key in (
                    ("Quarter-end (Mar/Jun/Sep/Dec)", "quarter_end"),
                    ("Other months", "non_quarter_end"),
                )
            ),
        ]
    )

    dis = desc["es_mark_1455_vs_1555_sign_disagreement"]
    m_all = ", ".join(dis["months_all"]) if dis["months_all"] else "none"
    m_16 = (
        ", ".join(dis["months_clock_16_2021_plus"]) if dis["months_clock_16_2021_plus"] else "none"
    )
    lines.extend(
        [
            "",
            "#### 14:55 vs 15:55 ES mark sign disagreement (count only)",
            "",
            f"- All months in {window} ({n_trades} months): "
            f"**{dis['count_all_months']}** month(s) disagree ({m_all}).",
            f"- Clock-16:00 months (`2021-01+`, {dis['n_clock_16_months']} months): "
            f"**{dis['count_clock_16_months_2021_plus']}** month(s) disagree ({m_16}).",
            "",
        ]
    )

    if window == "validation":
        c15 = desc["clock_subperiods"]["clock_15_00"]
        c16 = desc["clock_subperiods"]["clock_16_00"]
        lines.extend(
            [
                "#### Validation clock sub-periods (2019-2020 at 15:00 vs 2021-2023 at 16:00)",
                "",
                "| Sub-period | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | "
                "S.d. (bp) | Hit Rate (net) | NW t (net) |",
                "|---|---:|---:|---:|---:|---:|---:|---:|",
                (
                    f"| 2019-01..2020-12 (15:00 clock) | {c15['n']} | "
                    f"{c15['n_long']} / {c15['n_short']} | "
                    f"{fmt(c15['gross']['mean_bp'], 4, True)} | "
                    f"{fmt(c15['net']['mean_bp'], 4, True)} | {fmt(c15['net']['sd_bp'], 4)} | "
                    f"{fmt_pct(c15['net']['hit_rate'])} | {fmt(c15['net']['nw_t'], 3, True)} |"
                ),
                (
                    f"| 2021-01..2023-02 (16:00 clock) | {c16['n']} | "
                    f"{c16['n_long']} / {c16['n_short']} | "
                    f"{fmt(c16['gross']['mean_bp'], 4, True)} | "
                    f"{fmt(c16['net']['mean_bp'], 4, True)} | {fmt(c16['net']['sd_bp'], 4)} | "
                    f"{fmt_pct(c16['net']['hit_rate'])} | {fmt(c16['net']['nw_t'], 3, True)} |"
                ),
                "",
            ]
        )
    return lines


def render_window_section(w: Mapping[str, Any]) -> list[str]:
    """Render one window's complete README section 3 tables in Markdown."""
    title = w["window"].capitalize()
    gross = w["gross"]
    cost = w["desk_v1_cost"]
    net = w["net_desk_v1"]
    ext = w["extremes"]
    loyo = w["leave_one_year_out"]
    tick = w["tick_v1_stress"]
    sides = w["by_side"]
    bench = w["benchmark_b_constant_short"]
    counts = f"{w['n_trades']} ({w['n_long']} / {w['n_short']} / {w['n_excluded']})"
    tick_cost_usd = tick["mean_cost_bp"] * DECISION_DV01_USD
    best = ext["best_trade"]
    worst = ext["worst_trade"]
    b_net = bench["net_desk_v1"]
    b_diff = bench["h1_minus_b"]

    lines: list[str] = [
        f"## {title} window ({w['month_range'][0]} .. {w['month_range'][1]})",
        "",
        "### Primary statistics (H1, ZF at USD 3k DV01 per order)",
        "",
        "| Metric | Gross | Desk-v1 Net | Tick-v1 Stress Net |",
        "|---|---:|---:|---:|",
        f"| Trades (long / short / excluded) | {counts} | {counts} | {counts} |",
        (
            f"| Mean return (bp / trade) | {fmt(gross['mean_bp'], 4, True)} | "
            f"{fmt(net['mean_bp'], 4, True)} | {fmt(tick['mean_bp'], 4, True)} |"
        ),
        (
            f"| Mean cost (bp / trade, round trip) | 0.0000 | "
            f"{fmt(cost['mean_cost_bp'], 4)} | {fmt(tick['mean_cost_bp'], 4)} |"
        ),
        (
            f"| Mean cost (USD / trade, USD 3k DV01) | 0 | "
            f"{fmt(cost['mean_cost_usd'], 0)} | {fmt(tick_cost_usd, 0)} |"
        ),
        (
            f"| Mean cost (USD / year, 12 trades/yr) | 0 | "
            f"{fmt(cost['cost_usd_per_year'], 0)} | {fmt(tick_cost_usd * TRADES_PER_YEAR, 0)} |"
        ),
        (
            f"| Mean USD / trade (USD 3k DV01) | {fmt_usd(gross['mean_usd'])} | "
            f"{fmt_usd(net['mean_usd'])} | {fmt_usd(tick['mean_usd'])} |"
        ),
        (
            f"| Mean USD / year (12 trades/yr) | {fmt_usd(gross['usd_per_year'])} | "
            f"{fmt_usd(net['usd_per_year'])} | {fmt_usd(tick['usd_per_year'])} |"
        ),
        (
            f"| Median (bp / trade) | {fmt(gross['median_bp'], 4, True)} | "
            f"{fmt(net['median_bp'], 4, True)} | {fmt(tick['median_bp'], 4, True)} |"
        ),
        (
            f"| S.d. (bp / trade) | {fmt(gross['sd_bp'], 4)} | "
            f"{fmt(net['sd_bp'], 4)} | {fmt(tick['sd_bp'], 4)} |"
        ),
        (
            f"| Hit rate (> 0) | {fmt_pct(gross['hit_rate'])} | "
            f"{fmt_pct(net['hit_rate'])} | {fmt_pct(tick['hit_rate'])} |"
        ),
        (
            f"| NW t (lag = {w['nw_lag']}) | {fmt(gross['nw_t'], 3, True)} | "
            f"{fmt(net['nw_t'], 3, True)} | {fmt(tick['nw_t'], 3, True)} |"
        ),
        (
            f"| Annualised Sharpe (sqrt(12)) | {fmt(gross['sharpe_ann'], 3, True)} | "
            f"{fmt(net['sharpe_ann'], 3, True)} | {fmt(tick['sharpe_ann'], 3, True)} |"
        ),
        "",
        (
            f"- Gross / desk-v1 cost ratio: **{fmt(cost['gross_to_cost_ratio'], 2)}x**; "
            f"rolls at entry (`front(E+1) != front(E)`): **{w['n_rolled_at_entry']}**."
        ),
        (
            f"- Best trade: **{best['month']}** (E = {best['e_date']}, side {best['side']:+d}): "
            f"gross {fmt(best['gross_bp'], 3, True)} bp, net {fmt(best['net_bp'], 3, True)} bp. "
            f"Mean without best: net **{fmt(ext['mean_net_without_best_bp'], 4, True)} bp** "
            f"(gross {fmt(ext['mean_gross_without_best_bp'], 4, True)} bp)."
        ),
        (
            f"- Worst trade: **{worst['month']}** (E = {worst['e_date']}, "
            f"side {worst['side']:+d}): gross {fmt(worst['gross_bp'], 3, True)} bp, "
            f"net {fmt(worst['net_bp'], 3, True)} bp. Mean without worst: net "
            f"**{fmt(ext['mean_net_without_worst_bp'], 4, True)} bp** "
            f"(gross {fmt(ext['mean_gross_without_worst_bp'], 4, True)} bp)."
        ),
        (
            f"- Leave-one-year-out NW t range: net "
            f"**[{fmt(loyo['net_t_min'], 3, True)} (excl. {loyo['net_t_min_omitted_year']}), "
            f"{fmt(loyo['net_t_max'], 3, True)} (excl. {loyo['net_t_max_omitted_year']})]**; "
            f"gross [{fmt(loyo['gross_t_min'], 3, True)} "
            f"(excl. {loyo['gross_t_min_omitted_year']}), "
            f"{fmt(loyo['gross_t_max'], 3, True)} (excl. {loyo['gross_t_max_omitted_year']})]."
        ),
        "",
        "### Long vs short trades separately (desk-v1 net and gross)",
        "",
        "| Side | N | Mean Gross (bp) | Mean Net (bp) | Mean Net (USD) | Median Net (bp) | "
        "S.d. (bp) | Hit Rate (net) | NW t (net) | NW t (gross) | Ann. Sharpe (net) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        *(
            f"| {label} | {sides[key]['n']} | "
            f"{fmt(sides[key]['gross']['mean_bp'], 4, True)} | "
            f"{fmt(sides[key]['net']['mean_bp'], 4, True)} | "
            f"{fmt_usd(sides[key]['mean_net_usd'])} | "
            f"{fmt(sides[key]['net']['median_bp'], 4, True)} | "
            f"{fmt(sides[key]['net']['sd_bp'], 4)} | "
            f"{fmt_pct(sides[key]['net']['hit_rate'])} | "
            f"{fmt(sides[key]['net']['nw_t'], 3, True)} | "
            f"{fmt(sides[key]['gross']['nw_t'], 3, True)} | "
            f"{fmt(sides[key]['net']['sharpe_ann'], 3, True)} |"
            for label, key in (
                ("Long (ES fell, s=+1)", "long_es_down"),
                ("Short (ES rose, s=-1)", "short_es_up"),
            )
        ),
        "",
        "### Benchmark (b) constant short and H1 minus (b)",
        "",
        "| Series | N | Mean Gross (bp) | Mean Net (bp) | Mean Net (USD) | USD / Year | "
        "S.d. (bp) | Hit Rate (net) | NW t (net) | Ann. Sharpe (net) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        (
            f"| Benchmark (b): constant short ZF | {b_net['n']} | "
            f"{fmt(bench['gross']['mean_bp'], 4, True)} | {fmt(b_net['mean_bp'], 4, True)} | "
            f"{fmt_usd(b_net['mean_usd'])} | {fmt_usd(b_net['usd_per_year'])} | "
            f"{fmt(b_net['sd_bp'], 4)} | {fmt_pct(b_net['hit_rate'])} | "
            f"{fmt(b_net['nw_t'], 3, True)} | {fmt(b_net['sharpe_ann'], 3, True)} |"
        ),
        (
            f"| H1 minus (b) (costs cancel) | {b_diff['n']} | "
            f"{fmt(b_diff['mean_bp'], 4, True)} | {fmt(b_diff['mean_bp'], 4, True)} | "
            f"{fmt_usd(b_diff['mean_usd'])} | {fmt_usd(b_diff['usd_per_year'])} | "
            f"{fmt(b_diff['sd_bp'], 4)} | n/a | {fmt(b_diff['nw_t'], 3, True)} | "
            f"{fmt(b_diff['sharpe_ann'], 3, True)} |"
        ),
        "",
        "### By calendar year (assigned by E)",
        "",
        "| Year | N | Long | Short | Mean Gross (bp) | Mean Net (bp) | Sum Net (bp) | "
        "S.d. (bp) | Hit Rate (net) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        *(
            f"| {row['year']} | {row['n']} | {row['n_long']} | {row['n_short']} | "
            f"{fmt(row['mean_gross_bp'], 3, True)} | {fmt(row['mean_net_bp'], 3, True)} | "
            f"{fmt(row['sum_net_bp'], 2, True)} | {fmt(row['sd_bp'], 3)} | "
            f"{fmt_pct(row['hit_rate_net'])} |"
            for row in w["by_year"]
        ),
    ]
    lines.extend(_render_window_descriptions(w["window"], w["n_trades"], w["descriptions"]))
    return lines


def render_report(payload: Mapping[str, Any]) -> str:
    """Render the full Markdown replication report."""
    causality = payload["causality_check"]
    acct = payload["month_accounting"]
    dev = payload["development"]
    val = payload["validation"]
    total_rolled = int(dev["n_rolled_at_entry"]) + int(val["n_rolled_at_entry"])
    degraded_dates = sorted(
        {
            d
            for row in acct["degraded_touches"]
            for d, cond in (
                (row["e_date"], row["e_condition"]),
                (row["e_next_date"], row["e_next_condition"]),
            )
            if cond != "available"
        }
    )
    degraded_str = ", ".join(f"`{d}`" for d in degraded_dates) if degraded_dates else "none"
    excl_list = acct["exclusions"]
    excl_summary = (
        "none (0 in development, 0 in validation)"
        if not excl_list
        else "; ".join(f"{e['month']} ({e['window']}: {e['reason']})" for e in excl_list)
    )
    lines: list[str] = [
        "# EMR-1 H1 Blind Replication (`agy_rep`)",
        "",
        f"- **Run ID**: `{payload['run_id']}`",
        f"- **Candidate ID**: `{payload['candidate_id']}`",
        f"- **Script SHA-256**: `{payload['script_sha256']}`",
        "- **Rule source**: `research/signals/EMR-1/README.md` (including Amendment 1) and "
        "`research/signals/PROCESS.md` sections 2b & 3 only.",
        "- **Data source**: `ustalpha.studies.emr1` (extract ending `2023-03-17`; holdout rows "
        "physically absent) and `desk_cost.toml` via `ustalpha.eval.desk_cost.load` at USD 3k "
        "DV01 per order only.",
        "- **Pooling**: Development (`2010-07..2018-12`) and validation (`2019-01..2023-02`) "
        "are reported strictly separately and never pooled.",
        "",
        "## Implementation readings and ambiguities checked",
        "",
        "1. **ES month return chaining (Definition 5)**: Implemented literally — chain across "
        "sessions inside one ES contract and drop only `old_last_close -> new_first_open` on the "
        "mid-quarter ES contract switch. For `2021-01`, "
        f"`E_{{2020-12}}(16:00)` = `{acct['clock_switch_2021_01_e_prev']}`.",
        "2. **ZF contract roll at entry (Definition 7 & PROCESS 2b)**: Trade contract "
        "`k = front(E+1)` from `k`'s mark on `E` to `k`'s mark on `E+1` (no fallback). Across "
        f"{acct['total_traded']} traded months, {total_rolled} enter in the new front on `E` "
        f"(development: {dev['n_rolled_at_entry']}, validation: {val['n_rolled_at_entry']}).",
        "3. **Sessions with degraded flags (Amendment 1 & Definition 10)**: Included whenever "
        f"required ZF and ES marks exist (non-available dates touched: {degraded_str}; "
        "`quality.csv` touches are listed below and never used to exclude).",
        "4. **NW t lag (Section 3)**: `lag = max(floor(4 * (T/100)^(2/9)), 2)` with Bartlett "
        f"weights (`lag = {dev['nw_lag']}` for development T={dev['n_trades']}, "
        f"`lag = {val['nw_lag']}` for validation T={val['n_trades']}).",
        "5. **10:00 ET split (Section 3)**: Primary uses simple returns (`P_10/P_E - 1` and "
        "`P_{E+1}/P_10 - 1` divided by 4.1); the additive decomposition `(P_{E+1} - P_10)/P_E` "
        "is reported alongside it.",
        "6. **63-session stock-bond correlation (Section 3)**: Primary uses Pearson correlation "
        "of daily ES and ZF price returns at clock `c(m)` over the 63 daily returns ending at "
        "`E` (ZF same-contract `front(s)`, ES roll days dropped, `min_periods=20`). Three "
        "alternatives (strict 63 sessions, ES roll chained, 62 returns = 63 dates) are reported "
        "in the tables below.",
        "",
    ]

    lines.extend(render_window_section(dev))
    lines.extend(render_window_section(val))

    lines.extend(
        [
            "## Causality self-check",
            "",
            "Corrupted every ZF OHLC price strictly after each trade's exit mark "
            "(`ts > ts_exit_mark_utc`) and every ES OHLC price strictly after each trade's "
            "signal mark (`ts > ts_signal_mark_utc`, including the remaining minutes of day `E` "
            "itself and all later sessions) in a reverse-chronological sweep across all "
            f"{causality['all_trades_checked']} trades, plus "
            f"{causality['full_pipeline_checkpoints_checked']} full-pipeline re-preparations "
            "from corrupted raw tables (covering window boundaries and the 2021 clock switch) "
            "and entry-time ZF corruption (`ts > ts_entry_mark_utc`) checks for signal and "
            "63-session correlation invariance.",
            "",
            "| Check | Result |",
            "|---|---|",
            f"| Overall pass | **{'PASS' if causality['passed'] else 'FAIL'}** |",
            (
                f"| Trades verified (exit ZF + signal ES corruption) | "
                f"{causality['all_trades_checked']} / {acct['total_calendar_months']} |"
            ),
            (
                f"| Full-pipeline rebuild checkpoints verified | "
                f"{causality['full_pipeline_checkpoints_checked']} |"
            ),
            (
                f"| Entry-time ZF corruption checkpoints (signal + corr_63) | "
                f"{causality['entry_time_signal_corr_checkpoints_checked']} |"
            ),
            f"| Max abs diff in ES return | {causality['max_abs_es_ret_diff']:.1e} |",
            f"| Max abs diff in gross bp | {causality['max_abs_gross_bp_diff']:.1e} |",
            f"| Max abs diff in net bp | {causality['max_abs_net_bp_diff']:.1e} |",
            f"| Max abs diff in corr_63 | {causality['max_abs_corr_63_diff']:.1e} |",
            "",
            "## Month-end accounting, skipped sessions, and data-quality flags",
            "",
            f"- **Assertion**: every calendar month end in development "
            f"({acct['development_months']} months) and validation ({acct['validation_months']} "
            f"months) is accounted for: **{acct['total_traded']} traded + "
            f"{acct['total_excluded']} excluded = {acct['total_calendar_months']}**.",
            f"- **Excluded months**: {excl_summary}.",
            "",
            "### Months where the last session in the extract lacked a required mark "
            "(skipped under Def 4)",
            "",
            "| Month | Window | Clock | Chosen E | Skipped Last Date | ZF Had Mark | ES Had Mark |",
            "|---|---|---|---|---|---|---|",
            *(
                f"| {note['month']} | {note['window']} | {note['clock_ny']} | "
                f"{note['chosen_e_date']} | {note['skipped_last_date']} | "
                f"{note['zf_has_mark']} | {note['es_has_mark']} |"
                for note in acct["skipped_last_sessions"]
            ),
            "",
            "### `quality.csv` rows touching E or E+1 (listed per Def 10, never excluded)",
            "",
            "| Range | Root | Schema | Action | Trades Touched | Months | Reason |",
            "|---|---|---|---|---:|---|---|",
            *(
                f"| {row['date_from']}..{row['date_to']} | {row['root']} | {row['schema']} | "
                f"{row['action']} | {row['n_trades_touched']} | "
                f"{row['first_month']}..{row['last_month']} | {row['reason']} |"
                for row in acct["quality_touches"]
            ),
            "",
            "### Non-available `dataset_condition.parquet` dates touching E or E+1 "
            "(included per Amendment 1)",
            "",
            "| Month | Window | E Date | E Condition | E+1 Date | E+1 Condition |",
            "|---|---|---|---|---|---|",
            *(
                f"| {row['month']} | {row['window']} | {row['e_date']} | {row['e_condition']} | "
                f"{row['e_next_date']} | {row['e_next_condition']} |"
                for row in acct["degraded_touches"]
            ),
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    """Run the EMR-1 H1 blind replication and write all required artifacts."""
    study_dir = emr1.study_dir()
    zf_bars = emr1.bars_1m("ZF")
    es_bars = emr1.xbars_1m("ES")
    instruments_all = emr1.instruments()
    quality_df = pd.read_csv(study_dir / "quality.csv")
    dc_df = pd.read_parquet(study_dir / "dataset_condition.parquet")

    costs = desk_cost.load(study_dir / "desk_cost.toml")
    zf_desk_round_trip_bp = costs["ZF"].round_trip_bp(DECISION_DV01_K)

    zf_ids = set(zf_bars["instrument_id"].unique().tolist())
    instruments_zf = instruments_all[instruments_all["instrument_id"].isin(zf_ids)].copy()

    market = prepare_market_data(zf_bars, es_bars)

    dev_months = iter_months(DEV_START_MONTH, DEV_END_MONTH)
    val_months = iter_months(VAL_START_MONTH, VAL_END_MONTH)
    all_months = [*dev_months, *val_months]

    trades, exclusions, skipped_notes = run_h1_trades(
        market, instruments_zf, zf_desk_round_trip_bp, all_months
    )
    dev_trades = [t for t in trades if t.window == "development"]
    val_trades = [t for t in trades if t.window == "validation"]
    dev_excl = [e for e in exclusions if e.window == "development"]
    val_excl = [e for e in exclusions if e.window == "validation"]

    if len(dev_trades) + len(dev_excl) != len(dev_months):
        msg = "Development month accounting assertion failed"
        raise RuntimeError(msg)
    if len(val_trades) + len(val_excl) != len(val_months):
        msg = "Validation month accounting assertion failed"
        raise RuntimeError(msg)

    dev_summary = summarize_window("development", dev_trades, dev_excl)
    val_summary = summarize_window("validation", val_trades, val_excl)

    causality = run_causality_self_check(
        zf_bars, es_bars, instruments_zf, zf_desk_round_trip_bp, trades
    )
    quality_touches, degraded_touches = collect_quality_and_degraded_touches(
        trades, quality_df, dc_df
    )

    script_path = Path(__file__).resolve()
    script_sha256 = hashlib.sha256(script_path.read_bytes()).hexdigest()

    jan_2021_trade = next((t for t in trades if t.month == "2021-01"), None)
    clock_switch_e_prev = jan_2021_trade.e_prev_date.isoformat() if jan_2021_trade else "n/a"

    payload: dict[str, Any] = {
        "candidate_id": CANDIDATE_ID,
        "run_id": RUN_ID,
        "script_sha256": script_sha256,
        "decision_size_dv01_usd": DECISION_DV01_USD,
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "development": dev_summary,
        "validation": val_summary,
        "causality_check": causality,
        "month_accounting": {
            "development_months": len(dev_months),
            "validation_months": len(val_months),
            "total_calendar_months": len(all_months),
            "total_traded": len(trades),
            "total_excluded": len(exclusions),
            "clock_switch_2021_01_e_prev": clock_switch_e_prev,
            "exclusions": [
                {"month": e.month, "window": e.window, "reason": e.reason} for e in exclusions
            ],
            "skipped_last_sessions": [
                {
                    "month": s.month,
                    "window": s.window,
                    "clock_ny": s.clock_ny,
                    "chosen_e_date": s.chosen_e_date,
                    "skipped_last_date": s.skipped_last_date,
                    "zf_has_mark": s.zf_has_mark,
                    "es_has_mark": s.es_has_mark,
                }
                for s in skipped_notes
            ],
            "quality_touches": quality_touches,
            "degraded_touches": degraded_touches,
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Write results.json and REPORT.md first per brief instructions
    (OUT_DIR / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (OUT_DIR / "REPORT.md").write_text(render_report(payload), encoding="utf-8")

    # Write trials.jsonl and trades.csv
    trial_rows = build_trial_records(dev_summary, val_summary, script_sha256)
    (OUT_DIR / "trials.jsonl").write_text(
        "\n".join(json.dumps(r) for r in trial_rows) + "\n",
        encoding="utf-8",
    )
    write_trades_csv(OUT_DIR / "trades.csv", trades)


if __name__ == "__main__":
    main()
