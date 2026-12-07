"""Daily and weekly OHLCV bar builder and ``ustalpha.ta`` engine adapter for TAD-1.

Builds per-contract and causal ratio-chained continuous daily/weekly/monthly OHLCV bars from the
L0 batch-10 one-minute extract (``data/studies/l0b10``) and adapts ``ustalpha.ta`` rules to daily
and weekly bars without modifying ``src/ustalpha/ta/``:

- **Clock and mark (PROCESS 2b C1):** per contract and session, ``open`` is the first one-minute
  bar of the session, ``high``/``low``/``volume`` aggregate all one-minute bars closing at or
  before 15:00:00 New York (strictly causal at the 15:00 decision mark; post-15:00 bars are
  excluded), and ``close`` is the 14:59 New York bar close (fallback: last bar in 14:00-14:59
  New York of the same session and contract). Sessions without a 14:00-14:59 mark (holiday early
  closes, vendor gaps, Sunday phantom rows) are skipped.
- **TN filter:** TN rows with ``session_date < 2016-01-11`` belong to an older contract and are
  dropped.
- **Rolls and continuous bars:** positions roll at 15:00 New York on the marked session before the
  front contract switches. A return never spans two contracts. Continuous OHLCV bars are chained
  forward causally by exact same-contract mark-price ratios so indicators warm up across rolls
  without lookahead or roll jumps, while raw front-contract OHLC stays available for round-number
  rules.
- **Weekly and monthly bars:** aggregated from continuous daily bars by ISO week (ending on the
  week's last marked session, normally Friday 15:00 New York) and calendar month.
- **Fills and costs:** decision at the 15:00 New York mark of session ``t``; fill one minute later
  at the 15:00 bar close (15:01 New York, forward-filled from the 15:00 mark inside the same
  session and contract if the 15:00 bar is missing, matching ``ustalpha.ta.engine._price_at``).
  P&L is in yield bp per USD 3k DV01 using ``ustalpha.ta.engine.DURATION``; decision cost is
  ``desk-v1`` per order at USD 3k DV01 from ``desk_cost.toml`` (never printed); stress cost is
  ``tick-v1`` (one tick plus USD 2.50 per contract per round trip).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.ta import engine as eng
from ustalpha.units import spec as contract_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
TN_START_DATE: Final = date(2016, 1, 11)
MARK_WINDOW_START_MIN: Final = 14 * 60
MARK_BAR_START_MIN: Final = 14 * 60 + 59
FILL_BAR_START_MIN: Final = 15 * 60
MARK_TOD_NY: Final = 15 * 60
FEE_USD_PER_CONTRACT_RT: Final = 2.50
DAILY_MAX_HOLD: Final = 20
WEEKLY_MAX_HOLD: Final = 12
DAILY_BAR_MINUTES: Final = 1440
WEEKLY_BAR_MINUTES: Final = 5 * DAILY_BAR_MINUTES
MONTHLY_BAR_MINUTES: Final = 21 * DAILY_BAR_MINUTES

DURATION: Final[dict[str, float]] = dict(eng.DURATION)
RAW_COLS: Final = ("ts", "session_date", "instrument_id", "open", "high", "low", "close", "volume")
CONTRACT_DAILY_COLS: Final = (
    "session_date",
    "instrument_id",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "n_minutes",
    "mark_is_fallback",
    "fill_price",
    "fill_time",
    "fill_is_fallback",
    "close_time",
)
TA_BAR_COLS: Final = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "session_date",
    "instrument_id",
    "n_minutes",
    "tod_ny",
    "on_day",
)


class Horizon(StrEnum):
    """Decision horizon of a TAD-1 setting."""

    DAILY = "daily"
    WEEKLY = "weekly"


def _ny_utc(day: date, hour: int, minute: int) -> pd.Timestamp:
    """Convert a New York wall-clock time on ``day`` to a tz-aware UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(hour, minute)), tz=NY).tz_convert("UTC")


def _as_date_array(series: pd.Series) -> npt.NDArray[np.object_]:
    """Return a 1D object array of ``datetime.date`` from a date or datetime Series."""
    if series.empty:
        return np.empty(0, dtype=object)
    first = series.iloc[0]
    if isinstance(first, date) and not isinstance(first, datetime):
        return series.to_numpy(dtype=object)
    return pd.to_datetime(series).dt.date.to_numpy(dtype=object)


def load_front_map(rolls: pd.DataFrame, root: str, *, start: date | None = None) -> dict[date, int]:
    """Build ``{session_date: front_instrument_id}`` for one root from ``rolls.parquet``.

    Args:
        rolls: table with ``root``, ``session_date``, and ``front_id`` columns.
        root: CME futures root (e.g. ``"ZN"``, ``"TN"``).
        start: earliest session date to keep. Defaults to ``2016-01-11`` for ``"TN"``.

    Returns:
        Mapping from session date to front contract ``instrument_id``.
    """
    cutoff = TN_START_DATE if (start is None and root == "TN") else start
    sub = rolls.loc[rolls["root"] == root, ["session_date", "front_id"]].dropna(subset=["front_id"])
    dates = _as_date_array(sub["session_date"])
    ids = sub["front_id"].to_numpy(dtype=np.int64)
    return {
        d: int(inst)
        for d, inst in zip(dates.tolist(), ids.tolist(), strict=True)
        if cutoff is None or d >= cutoff
    }


def load_order_cost_bp(extract_dir: Path, root: str) -> float:
    """Return the desk-v1 cost per single order at USD 3k DV01 (yield bp) from the extract.

    Args:
        extract_dir: path to the study extract containing ``desk_cost.toml``.
        root: CME futures root covered by ``desk_cost.toml``.

    Returns:
        Positive per-order cost in bp of yield at USD 3k DV01.
    """
    models = desk_cost.load(extract_dir / "desk_cost.toml")
    if root not in models:
        msg = f"root {root!r} missing from desk_cost.toml"
        raise KeyError(msg)
    return models[root].order_cost_bp(desk_cost.DECISION_K)


def load_extract_root(extract_dir: Path, root: str) -> tuple[pd.DataFrame, dict[date, int], float]:
    """Load one root's 1-minute bars, front-contract roll map, and USD 3k per-order desk cost.

    Drops TN rows prior to ``2016-01-11`` automatically.
    """
    raw = pd.read_parquet(extract_dir / "bars_1m" / f"root={root}" / "part.parquet")
    if root == "TN":
        sd = _as_date_array(raw["session_date"])
        raw = raw.loc[sd >= TN_START_DATE].reset_index(drop=True)
    rolls = pd.read_parquet(extract_dir / "rolls.parquet")
    front = load_front_map(rolls, root)
    order_cost = load_order_cost_bp(extract_dir, root)
    return raw, front, order_cost


def build_contract_daily_bars(
    raw: pd.DataFrame,
    *,
    root: str | None = None,
    start: date | None = None,
) -> pd.DataFrame:
    """Aggregate one-minute bars into per-contract daily OHLCV bars at the 15:00 New York mark.

    Values at a daily bar's ``close_time`` (15:00:00 New York, UTC) use strictly one-minute bars
    of that contract and session closing at or before 15:00:00 New York. ``fill_price`` is the
    close of the 15:00 New York bar (closing 15:01:00 New York), forward-filled from the 15:00
    mark within the same contract and session when the 15:00 bar is absent.

    Args:
        raw: one-minute bars with ``RAW_COLS`` (tz-aware UTC ``ts`` bar start).
        root: optional root name; when ``"TN"`` and ``start`` is None, rows before ``2016-01-11``
            are dropped.
        start: optional earliest ``session_date`` to keep.

    Returns:
        DataFrame with ``CONTRACT_DAILY_COLS`` sorted by ``(session_date, instrument_id)``.
        Sessions without a 14:00-14:59 New York bar for a contract are omitted for that contract.

    Raises:
        ValueError: if required columns are missing, ``ts`` is not UTC, or duplicate
            ``(instrument_id, ts)`` bars exist.
    """
    missing = [c for c in RAW_COLS if c not in raw.columns]
    if missing:
        msg = f"one-minute bars miss columns {missing}"
        raise ValueError(msg)
    if raw.empty:
        return pd.DataFrame(columns=list(CONTRACT_DAILY_COLS))
    if str(raw["ts"].dt.tz) != "UTC":
        msg = "ts must be tz-aware UTC"
        raise ValueError(msg)

    sd_all = _as_date_array(raw["session_date"])
    cutoff = TN_START_DATE if (start is None and root == "TN") else start
    keep = np.ones(len(raw), dtype=bool) if cutoff is None else (sd_all >= cutoff)
    work = pd.DataFrame(
        {
            "ts": pd.DatetimeIndex(raw["ts"].loc[keep]).as_unit("ns"),
            "session_date": sd_all[keep],
            "instrument_id": raw["instrument_id"].loc[keep].to_numpy(dtype=np.int64),
            "open": raw["open"].loc[keep].to_numpy(dtype=float),
            "high": raw["high"].loc[keep].to_numpy(dtype=float),
            "low": raw["low"].loc[keep].to_numpy(dtype=float),
            "close": raw["close"].loc[keep].to_numpy(dtype=float),
            "volume": raw["volume"].loc[keep].to_numpy(dtype=float),
        }
    )
    if work.empty:
        return pd.DataFrame(columns=list(CONTRACT_DAILY_COLS))

    work = work.sort_values(["instrument_id", "session_date", "ts"], kind="stable").reset_index(
        drop=True
    )
    if work.duplicated(subset=["instrument_id", "ts"]).any():
        msg = "duplicate (instrument_id, ts) one-minute bars"
        raise ValueError(msg)

    ny = pd.DatetimeIndex(work["ts"]).tz_convert(NY)
    ny_day = np.asarray(ny.tz_localize(None).normalize().date, dtype=object)
    tod_start = np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64)
    sd = work["session_date"].to_numpy(dtype=object)
    on_day = ny_day == sd
    before_day = ny_day < sd

    in_daily = before_day | (on_day & (tod_start <= MARK_BAR_START_MIN))
    in_mark_win = on_day & (tod_start >= MARK_WINDOW_START_MIN) & (tod_start <= MARK_BAR_START_MIN)
    is_1500 = on_day & (tod_start == FILL_BAR_START_MIN)

    daily_rows = work.loc[in_daily].assign(
        _tod_start=tod_start[in_daily], _in_mark=in_mark_win[in_daily]
    )
    if daily_rows.empty:
        return pd.DataFrame(columns=list(CONTRACT_DAILY_COLS))

    grouped = daily_rows.groupby(["session_date", "instrument_id"], sort=True)
    agg = grouped.agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        n_minutes=("close", "size"),
        _has_mark=("_in_mark", "any"),
        _last_tod=("_tod_start", "last"),
    )
    agg = agg.loc[agg["_has_mark"]].reset_index()
    if agg.empty:
        return pd.DataFrame(columns=list(CONTRACT_DAILY_COLS))

    fill_rows = work.loc[is_1500, ["session_date", "instrument_id", "close"]].rename(
        columns={"close": "_fill_1500"}
    )
    agg = agg.merge(fill_rows, on=["session_date", "instrument_id"], how="left")
    fill_missing = agg["_fill_1500"].isna()
    fill_price = np.where(fill_missing, agg["close"].to_numpy(dtype=float), agg["_fill_1500"])

    uniq_days = sorted(set(agg["session_date"].tolist()))
    close_map = {d: _ny_utc(d, 15, 0) for d in uniq_days}
    fill_map = {d: _ny_utc(d, 15, 1) for d in uniq_days}

    out = pd.DataFrame(
        {
            "session_date": agg["session_date"].to_numpy(dtype=object),
            "instrument_id": agg["instrument_id"].to_numpy(dtype=np.int64),
            "open": agg["open"].to_numpy(dtype=float),
            "high": agg["high"].to_numpy(dtype=float),
            "low": agg["low"].to_numpy(dtype=float),
            "close": agg["close"].to_numpy(dtype=float),
            "volume": agg["volume"].to_numpy(dtype=float),
            "n_minutes": agg["n_minutes"].to_numpy(dtype=np.int64),
            "mark_is_fallback": (agg["_last_tod"].to_numpy(dtype=np.int64) != MARK_BAR_START_MIN),
            "fill_price": np.asarray(fill_price, dtype=float),
            "fill_time": pd.DatetimeIndex([fill_map[d] for d in agg["session_date"].tolist()]),
            "fill_is_fallback": fill_missing.to_numpy(dtype=bool),
            "close_time": pd.DatetimeIndex([close_map[d] for d in agg["session_date"].tolist()]),
        }
    )
    return out.sort_values(["session_date", "instrument_id"], kind="stable").reset_index(drop=True)


def build_contract_weekly_bars(contract_daily: pd.DataFrame) -> pd.DataFrame:
    """Aggregate per-contract daily bars into per-contract weekly OHLCV bars (ISO weeks).

    Each weekly bar uses the first marked session's open, max high, min low, last marked session's
    15:00 mark close (Friday, or the last marked session when Friday is a holiday), and sum volume.
    """
    if contract_daily.empty:
        return pd.DataFrame(
            columns=[
                "session_date",
                "instrument_id",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "n_minutes",
                "n_sessions",
                "fill_price",
                "fill_time",
                "close_time",
            ]
        )
    work = contract_daily.sort_values(["instrument_id", "session_date"], kind="stable")
    iso = [d.isocalendar() for d in work["session_date"].tolist()]
    wk_df = work.assign(
        _iso_year=[x[0] for x in iso],
        _iso_week=[x[1] for x in iso],
    )
    g = wk_df.groupby(["instrument_id", "_iso_year", "_iso_week"], sort=True)
    agg = g.agg(
        session_date=("session_date", "last"),
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        n_minutes=("n_minutes", "sum"),
        n_sessions=("close", "size"),
        fill_price=("fill_price", "last"),
        fill_time=("fill_time", "last"),
        close_time=("close_time", "last"),
    ).reset_index()
    cols = [
        "session_date",
        "instrument_id",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "n_minutes",
        "n_sessions",
        "fill_price",
        "fill_time",
        "close_time",
    ]
    return (
        agg.loc[:, cols]
        .sort_values(["session_date", "instrument_id"], kind="stable")
        .reset_index(drop=True)
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _ContractBar:
    """Typed single-contract daily bar record used for causal continuous chaining."""

    open: float
    high: float
    low: float
    close: float
    volume: float
    n_minutes: int
    mark_is_fallback: bool
    fill_price: float
    fill_time: pd.Timestamp
    fill_is_fallback: bool
    close_time: pd.Timestamp


def _index_contract_bars(contract_daily: pd.DataFrame) -> dict[tuple[date, int], _ContractBar]:
    """Index per-contract daily bars by ``(session_date, instrument_id)``."""
    sds: list[date] = contract_daily["session_date"].tolist()
    insts: list[int] = contract_daily["instrument_id"].to_numpy(dtype=np.int64).tolist()
    opens: list[float] = contract_daily["open"].to_numpy(dtype=float).tolist()
    highs: list[float] = contract_daily["high"].to_numpy(dtype=float).tolist()
    lows: list[float] = contract_daily["low"].to_numpy(dtype=float).tolist()
    closes: list[float] = contract_daily["close"].to_numpy(dtype=float).tolist()
    vols: list[float] = contract_daily["volume"].to_numpy(dtype=float).tolist()
    nmins: list[int] = contract_daily["n_minutes"].to_numpy(dtype=np.int64).tolist()
    mfbs: list[bool] = contract_daily["mark_is_fallback"].to_numpy(dtype=bool).tolist()
    fpxs: list[float] = contract_daily["fill_price"].to_numpy(dtype=float).tolist()
    fts = list(pd.DatetimeIndex(contract_daily["fill_time"]))
    ffbs: list[bool] = contract_daily["fill_is_fallback"].to_numpy(dtype=bool).tolist()
    cts = list(pd.DatetimeIndex(contract_daily["close_time"]))
    return {
        (d, inst): _ContractBar(
            open=o,
            high=h,
            low=lo,
            close=c,
            volume=v,
            n_minutes=nm,
            mark_is_fallback=mfb,
            fill_price=fp,
            fill_time=ft,
            fill_is_fallback=ffb,
            close_time=ct,
        )
        for d, inst, o, h, lo, c, v, nm, mfb, fp, ft, ffb, ct in zip(
            sds,
            insts,
            opens,
            highs,
            lows,
            closes,
            vols,
            nmins,
            mfbs,
            fpxs,
            fts,
            ffbs,
            cts,
            strict=True,
        )
    }


def build_continuous_daily_bars(
    contract_daily: pd.DataFrame,
    front: Mapping[date, int],
    *,
    strict_rolls: bool = True,
) -> pd.DataFrame:
    """Build causal ratio-chained continuous daily OHLCV bars from per-contract daily bars.

    Every continuous close-to-close return equals the exact same-contract mark return:
    when the front contract switches from ``c_prev`` on session ``d_{t-1}`` to ``c_curr`` on
    session ``d_t``, the causal scale factor is multiplied by
    ``close(d_{t-1}, c_prev) / close(d_{t-1}, c_curr)`` so that
    ``cont_close[t] / cont_close[t-1] == close(d_t, c_curr) / close(d_{t-1}, c_curr)``.
    Every column at row ``t`` depends strictly on bars timestamped at or before ``t``.

    Args:
        contract_daily: output of ``build_contract_daily_bars``.
        front: mapping ``session_date -> front instrument_id``.
        strict_rolls: if True, raise ``ValueError`` when a new front contract lacks a 15:00 mark
            on the prior marked session (the roll session).

    Returns:
        DataFrame indexed by UTC ``close_time`` (15:00:00 New York), containing both the standard
        ``ustalpha.ta`` bar columns (with ``instrument_id = 0`` for continuous-segment rule
        compatibility) and raw front-contract / roll-execution metadata columns.
    """
    if contract_daily.empty:
        msg = "contract_daily is empty"
        raise ValueError(msg)

    lookup = _index_contract_bars(contract_daily)
    sessions = sorted(d for d, inst in front.items() if (d, int(inst)) in lookup)
    if not sessions:
        msg = "no marked front-contract daily bars"
        raise ValueError(msg)

    scale = 1.0
    prev_day: date | None = None
    prev_inst = -1
    prev_bar: _ContractBar | None = None
    records: list[dict[str, object]] = []
    close_times: list[pd.Timestamp] = []

    for d in sessions:
        inst = int(front[d])
        bar = lookup[(d, inst)]
        rolled = False
        prev_same_fill = np.nan
        if prev_day is not None and prev_bar is not None:
            if inst == prev_inst:
                prev_same_fill = prev_bar.fill_price
            else:
                rolled = True
                prev_new = lookup.get((prev_day, inst))
                if prev_new is None:
                    if strict_rolls:
                        msg = (
                            f"roll on {prev_day} -> {d}: new contract {inst} has no 15:00 mark "
                            f"on roll session {prev_day}"
                        )
                        raise ValueError(msg)
                else:
                    scale *= prev_bar.close / prev_new.close
                    prev_same_fill = prev_new.fill_price

        records.append(
            {
                "open": bar.open * scale,
                "high": bar.high * scale,
                "low": bar.low * scale,
                "close": bar.close * scale,
                "volume": bar.volume,
                "session_date": d,
                "instrument_id": np.int64(0),
                "n_minutes": np.int64(bar.n_minutes),
                "tod_ny": np.int64(MARK_TOD_NY),
                "on_day": True,
                "front_instrument_id": np.int64(inst),
                "raw_open": bar.open,
                "raw_high": bar.high,
                "raw_low": bar.low,
                "raw_close": bar.close,
                "scale_factor": scale,
                "fill_price": bar.fill_price,
                "fill_time": bar.fill_time,
                "mark_is_fallback": bar.mark_is_fallback,
                "fill_is_fallback": bar.fill_is_fallback,
                "rolled_from_prev": rolled,
                "prev_same_fill_price": prev_same_fill,
            }
        )
        close_times.append(bar.close_time)
        prev_day, prev_inst, prev_bar = d, inst, bar

    out = pd.DataFrame(records, index=pd.DatetimeIndex(close_times, name="close_time"))
    return out.astype(
        {
            "instrument_id": np.int64,
            "n_minutes": np.int64,
            "tod_ny": np.int64,
            "on_day": bool,
            "front_instrument_id": np.int64,
            "mark_is_fallback": bool,
            "fill_is_fallback": bool,
            "rolled_from_prev": bool,
        }
    )


def _aggregate_continuous(
    cont_daily: pd.DataFrame, group_keys: list[tuple[int, int]]
) -> pd.DataFrame:
    """Aggregate continuous daily bars into coarser period bars (weekly or monthly)."""
    if cont_daily.empty:
        msg = "cont_daily is empty"
        raise ValueError(msg)
    work = cont_daily.assign(
        _k0=[k[0] for k in group_keys],
        _k1=[k[1] for k in group_keys],
        _ct=cont_daily.index,
    )
    g = work.groupby(["_k0", "_k1"], sort=True)
    agg = g.agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
        session_date=("session_date", "last"),
        instrument_id=("instrument_id", "last"),
        n_minutes=("n_minutes", "sum"),
        n_sessions=("close", "size"),
        front_instrument_id=("front_instrument_id", "last"),
        raw_open=("raw_open", "first"),
        raw_high=("raw_high", "max"),
        raw_low=("raw_low", "min"),
        raw_close=("raw_close", "last"),
        scale_factor=("scale_factor", "last"),
        fill_price=("fill_price", "last"),
        fill_time=("fill_time", "last"),
        close_time=("_ct", "last"),
    ).reset_index(drop=True)
    # Mark whether a contract roll occurred strictly inside the period (after its first session).
    has_mid_roll = (
        work.groupby(["_k0", "_k1"], sort=True)["front_instrument_id"].nunique().to_numpy() > 1
    )
    n = len(agg)
    out = agg.assign(
        tod_ny=np.full(n, MARK_TOD_NY, dtype=np.int64),
        on_day=np.ones(n, dtype=bool),
        period_has_roll=has_mid_roll,
    )
    out.index = pd.DatetimeIndex(out.pop("close_time"), name="close_time")
    return out


def build_continuous_weekly_bars(cont_daily: pd.DataFrame) -> pd.DataFrame:
    """Build continuous weekly OHLCV bars ending on each ISO week's last marked 15:00 session."""
    keys = [(d.isocalendar()[0], d.isocalendar()[1]) for d in cont_daily["session_date"].tolist()]
    return _aggregate_continuous(cont_daily, keys)


def build_continuous_monthly_bars(cont_daily: pd.DataFrame) -> pd.DataFrame:
    """Build continuous monthly OHLCV bars ending on each calendar month's last marked session."""
    keys = [(d.year, d.month) for d in cont_daily["session_date"].tolist()]
    return _aggregate_continuous(cont_daily, keys)


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyMarket:
    """One root's continuous daily, weekly, and monthly bars prepared for the daily adapter."""

    root: str
    duration: float
    order_cost_bp: float  # desk-v1 cost per single order at USD 3k DV01 (never printed)
    tick: float
    point_usd: float
    daily_bars: pd.DataFrame
    weekly_bars: pd.DataFrame
    monthly_bars: pd.DataFrame
    sessions: tuple[date, ...]
    calendars: eng.Calendars


def build_daily_market(
    root: str,
    raw: pd.DataFrame,
    front: Mapping[date, int],
    order_cost_bp: float,
    *,
    start: date | None = None,
    strict_rolls: bool = True,
) -> DailyMarket:
    """Prepare one root for daily and weekly TAD-1 rule evaluation.

    Args:
        root: CME Treasury futures root (must be in ``DURATION``).
        raw: one-minute bars of every listed contract of ``root``.
        front: ``session_date -> front instrument_id`` map.
        order_cost_bp: desk-v1 cost per order at USD 3k DV01, yield bp (never printed).
        start: optional earliest session date (defaults to ``2016-01-11`` for TN).
        strict_rolls: if True, fail closed if a roll session lacks the new contract's 15:00 mark.

    Returns:
        ``DailyMarket`` ready for ``rule_targets`` and ``simulate_daily``.
    """
    if root not in DURATION:
        msg = f"no duration proxy for {root!r}; expected one of {sorted(DURATION)}"
        raise ValueError(msg)
    if order_cost_bp < 0 or not np.isfinite(order_cost_bp):
        msg = "order_cost_bp must be finite and non-negative"
        raise ValueError(msg)
    cutoff = TN_START_DATE if (start is None and root == "TN") else start
    filtered_front = (
        {d: int(i) for d, i in front.items() if d >= cutoff}
        if cutoff is not None
        else {d: int(i) for d, i in front.items()}
    )
    contract_daily = build_contract_daily_bars(raw, root=root, start=cutoff)
    cont_daily = build_continuous_daily_bars(
        contract_daily, filtered_front, strict_rolls=strict_rolls
    )
    cont_weekly = build_continuous_weekly_bars(cont_daily)
    cont_monthly = build_continuous_monthly_bars(cont_daily)
    fspec = contract_spec(root)
    return DailyMarket(
        root=root,
        duration=DURATION[root],
        order_cost_bp=float(order_cost_bp),
        tick=fspec.tick,
        point_usd=fspec.point_usd,
        daily_bars=cont_daily,
        weekly_bars=cont_weekly,
        monthly_bars=cont_monthly,
        sessions=tuple(cont_daily["session_date"].tolist()),
        calendars=eng.Calendars(fomc_block_from={}, auction_days=frozenset()),
    )


def cap_hold(target: npt.ArrayLike, max_hold: int) -> FloatArray:
    """Cap every uninterrupted non-zero target run at ``max_hold`` bars (causal).

    Once a contiguous run of identical non-zero target values exceeds ``max_hold`` bars, the
    capped target returns ``0.0`` until the raw target either flips sign or goes flat and starts a
    fresh run. Holding ``+1`` for ``k`` bars (indices ``e .. e + k - 1``) produces an exit at bar
    ``e + k``, i.e. a hold duration of ``k`` bars.
    """
    if max_hold <= 0:
        msg = "max_hold must be positive"
        raise ValueError(msg)
    arr = np.asarray(target, dtype=float)
    out = np.zeros(len(arr), dtype=float)
    prev = 0.0
    run = 0
    for i, val in enumerate(arr.tolist()):
        if val == 0.0:
            run = 0
            out[i] = 0.0
        elif val != prev:
            run = 1
            out[i] = val
        else:
            run += 1
            out[i] = val if run <= max_hold else 0.0
        prev = val
    return out


def expand_weekly_target(weekly_target: pd.Series, daily_bars: pd.DataFrame) -> FloatArray:
    """Expand a weekly-bar target Series onto the daily session index causally.

    Each daily session takes the last weekly decision made at or before its 15:00 mark (0.0 before
    the first completed weekly bar).
    """
    if not isinstance(weekly_target.index, pd.DatetimeIndex):
        msg = "weekly_target must have a DatetimeIndex"
        raise ValueError(msg)
    left = pd.DataFrame({"t": pd.DatetimeIndex(daily_bars.index)})
    right = pd.DataFrame(
        {"t": pd.DatetimeIndex(weekly_target.index), "v": weekly_target.to_numpy(dtype=float)}
    )
    merged = pd.merge_asof(left, right, on="t", direction="backward")
    return merged["v"].fillna(0.0).to_numpy(dtype=float)


def _ta_view(bars: pd.DataFrame) -> pd.DataFrame:
    """Return a clean copy of the standard ``ustalpha.ta`` bar columns for rule functions."""
    return bars.loc[:, list(TA_BAR_COLS)].copy()


def rule_targets(
    spec: eng.RuleSpec,
    market: DailyMarket,
    horizon: Horizon,
    *,
    max_hold: int | None = None,
) -> FloatArray:
    """Evaluate a ``ustalpha.ta`` ``RuleSpec`` on daily or weekly continuous bars.

    Returns a daily-aligned target array in ``{-1, 0, +1}`` of length ``len(market.daily_bars)``,
    with ``cap_hold`` applied in the rule's native bar unit (20 sessions for daily, 12 weeks for
    weekly by default).
    """
    daily_ta = _ta_view(market.daily_bars)
    weekly_ta = _ta_view(market.weekly_bars)
    monthly_ta = _ta_view(market.monthly_bars)
    by_size: dict[int, pd.DataFrame] = {
        DAILY_BAR_MINUTES: daily_ta,
        WEEKLY_BAR_MINUTES: weekly_ta,
        MONTHLY_BAR_MINUTES: monthly_ta,
    }
    if horizon is Horizon.DAILY:
        bars = daily_ta
        bar_min = DAILY_BAR_MINUTES
        cap = DAILY_MAX_HOLD if max_hold is None else max_hold
    else:
        bars = weekly_ta
        bar_min = WEEKLY_BAR_MINUTES
        cap = WEEKLY_MAX_HOLD if max_hold is None else max_hold

    ctx = eng.Context(
        root=market.root,
        contract=0,
        bar_minutes=bar_min,
        sessions=tuple(bars["session_date"].tolist()),
        bars_by_size=by_size,
        calendars=market.calendars,
        aux={},
    )
    tgt = spec.fn(bars, ctx)
    if not isinstance(tgt, pd.Series) or not tgt.index.equals(bars.index):
        msg = f"{spec.id}: target must be a Series on the bars' index"
        raise ValueError(msg)
    v = tgt.to_numpy(dtype=float)
    if np.isnan(v).any() or not np.isin(v, (-1.0, 0.0, 1.0)).all():
        msg = f"{spec.id}: target values must be -1, 0 or +1 without NaN"
        raise ValueError(msg)

    capped = cap_hold(v, cap)
    if horizon is Horizon.WEEKLY:
        return expand_weekly_target(pd.Series(capped, index=bars.index), market.daily_bars)
    return capped


@dataclass(frozen=True, slots=True, kw_only=True)
class DailySettingResult:
    """Trades (no prices) and daily P&L series (yield bp at USD 3k DV01) of one setting."""

    trades: pd.DataFrame
    daily_net_bp: pd.Series
    daily_gross_bp: pd.Series
    daily_stress_net_bp: pd.Series
    daily_orders: pd.Series


def _stress_order_cost_bp(price: float, market: DailyMarket) -> float:
    """One-way ``tick-v1`` stress cost (half of 1 tick + USD 2.50 per contract RT) in yield bp."""
    fee_pts = FEE_USD_PER_CONTRACT_RT / market.point_usd
    rt_bp = (market.tick + fee_pts) / price * 1e4 / market.duration
    return 0.5 * rt_bp


def _extract_trades(
    market: DailyMarket,
    w: FloatArray,
    *,
    daily_gross: FloatArray,
    fill_px: FloatArray,
    prev_same: FloatArray,
    rolled: BoolArray,
    fill_ns: IntArray,
) -> pd.DataFrame:
    """Build reconciled trade log from daily positions, gross returns, and roll schedule."""
    n = len(w)
    sessions = market.sessions
    trade_rows: list[dict[str, object]] = []
    active_side = 0
    entry_t = -1
    gross_acc = desk_acc = stress_acc = 0.0
    rolls_acc = orders_acc = 0

    for t in range(n):
        w_prev = 0.0 if t == 0 else float(w[t - 1])
        w_new = float(w[t])
        roll_here = (t + 1 < n) and bool(rolled[t + 1])
        open_px = float(prev_same[t + 1]) if roll_here else float(fill_px[t])
        if w_prev != 0.0:
            gross_acc += float(daily_gross[t])

        if w_prev != 0.0 and w_new == w_prev:
            if roll_here:
                rolls_acc += 1
                orders_acc += 2
                desk_acc += 2.0 * market.order_cost_bp
                stress_acc += _stress_order_cost_bp(float(fill_px[t]), market)
                stress_acc += _stress_order_cost_bp(open_px, market)
            continue

        if w_prev != 0.0:
            orders_acc += 1
            desk_acc += market.order_cost_bp
            stress_acc += _stress_order_cost_bp(float(fill_px[t]), market)
            trade_rows.append(
                {
                    "entry_session": sessions[entry_t],
                    "exit_session": sessions[t],
                    "side": active_side,
                    "entry_ns": int(fill_ns[entry_t]),
                    "exit_ns": int(fill_ns[t]),
                    "hold_sessions": t - entry_t,
                    "n_rolls": rolls_acc,
                    "orders": orders_acc,
                    "gross_bp": gross_acc,
                    "net_bp": gross_acc - desk_acc,
                    "stress_net_bp": gross_acc - stress_acc,
                }
            )
            active_side, entry_t = 0, -1
            gross_acc = desk_acc = stress_acc = 0.0
            rolls_acc = orders_acc = 0

        if w_new != 0.0:
            active_side, entry_t = int(w_new), t
            gross_acc = 0.0
            desk_acc = market.order_cost_bp
            stress_acc = _stress_order_cost_bp(open_px, market)
            rolls_acc, orders_acc = 0, 1

    cols = [
        "entry_session",
        "exit_session",
        "side",
        "entry_ns",
        "exit_ns",
        "hold_sessions",
        "n_rolls",
        "orders",
        "gross_bp",
        "net_bp",
        "stress_net_bp",
    ]
    return pd.DataFrame(trade_rows, columns=cols)


def simulate_daily(market: DailyMarket, daily_target: npt.ArrayLike) -> DailySettingResult:
    """Simulate a daily target path with 15:00-bar-close fills, rolls, desk cost and stress cost.

    Decision at the 15:00 New York mark of session ``t`` fills at the 15:00 bar close (15:01 New
    York). Positions open on the session before a front-contract switch roll at that session's
    15:00 fill (paying two orders: close old contract, open new contract), so every return is
    strictly same-contract. Any position open at the final session is closed at the final session's
    15:00 fill so trade-level P&L reconciles exactly with daily mark-to-market P&L.

    Args:
        market: prepared ``DailyMarket``.
        daily_target: array of length ``len(market.daily_bars)`` with values in ``{-1, 0, +1}``.

    Returns:
        ``DailySettingResult`` in yield bp at USD 3k DV01 per order.
    """
    bars = market.daily_bars
    n = len(bars)
    tgt = np.asarray(daily_target, dtype=float)
    if len(tgt) != n:
        msg = f"daily_target length {len(tgt)} != daily_bars length {n}"
        raise ValueError(msg)
    if np.isnan(tgt).any() or not np.isin(tgt, (-1.0, 0.0, 1.0)).all():
        msg = "daily_target values must be -1, 0 or +1 without NaN"
        raise ValueError(msg)

    w = tgt.copy()
    if n > 0:
        w[-1] = 0.0

    fill_px = bars["fill_price"].to_numpy(dtype=float)
    prev_same = bars["prev_same_fill_price"].to_numpy(dtype=float)
    rolled = bars["rolled_from_prev"].to_numpy(dtype=bool)
    fill_ns = pd.DatetimeIndex(bars["fill_time"]).as_unit("ns").asi8.astype(np.int64)

    daily_gross = np.zeros(n, dtype=float)
    daily_stress_cost = np.zeros(n, dtype=float)
    daily_orders = np.zeros(n, dtype=np.int64)

    for t in range(n):
        w_prev = 0.0 if t == 0 else float(w[t - 1])
        w_new = float(w[t])
        if t > 0 and w_prev != 0.0:
            if np.isnan(prev_same[t]):
                msg = f"missing same-contract prior fill price on {market.sessions[t]}"
                raise ValueError(msg)
            daily_gross[t] = w_prev * (fill_px[t] / prev_same[t] - 1.0) * 1e4 / market.duration

        roll_here = (t + 1 < n) and bool(rolled[t + 1])
        if roll_here:
            n_ord = int(abs(w_prev) + abs(w_new))
            open_px = float(prev_same[t + 1])
            s_close = abs(w_prev) * _stress_order_cost_bp(float(fill_px[t]), market)
            s_open = abs(w_new) * _stress_order_cost_bp(open_px, market) if w_new != 0.0 else 0.0
            daily_stress_cost[t] = s_close + s_open
        else:
            n_ord = int(abs(w_new - w_prev))
            daily_stress_cost[t] = n_ord * _stress_order_cost_bp(float(fill_px[t]), market)
        daily_orders[t] = n_ord

    trades = _extract_trades(
        market,
        w,
        daily_gross=daily_gross,
        fill_px=fill_px,
        prev_same=prev_same,
        rolled=rolled,
        fill_ns=fill_ns,
    )
    daily_desk_cost = daily_orders.astype(float) * market.order_cost_bp
    days_idx = list(market.sessions)
    return DailySettingResult(
        trades=trades,
        daily_net_bp=pd.Series(daily_gross - daily_desk_cost, index=days_idx, dtype=float),
        daily_gross_bp=pd.Series(daily_gross, index=days_idx, dtype=float),
        daily_stress_net_bp=pd.Series(daily_gross - daily_stress_cost, index=days_idx, dtype=float),
        daily_orders=pd.Series(daily_orders, index=days_idx, dtype=np.int64),
    )


def run_daily_rule(
    spec: eng.RuleSpec,
    market: DailyMarket,
    horizon: Horizon,
    *,
    max_hold: int | None = None,
) -> DailySettingResult:
    """Run one ``ustalpha.ta`` ``RuleSpec`` on daily or weekly bars and simulate its P&L."""
    tgt = rule_targets(spec, market, horizon, max_hold=max_hold)
    return simulate_daily(market, tgt)
