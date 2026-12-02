"""Shared validation for the backtest and retraining inputs."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

import numpy as np
import pandas as pd
from numpy.typing import NDArray

Instrument = Literal["futures", "bond", "fx", "equity"]
FILL_MODELS = ("next-bar", "vwap", "limit")


def require_columns(frame: pd.DataFrame, columns: Iterable[str]) -> None:
    """Require a unique column index and all named fields."""
    if not frame.columns.is_unique:
        raise ValueError("duplicate column names")
    missing = sorted(set(columns).difference(frame.columns))
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")


def utc(values: pd.Series, name: str) -> pd.Series:
    """Parse explicit timezone offsets and normalize to UTC at nanosecond resolution."""
    if not isinstance(values.dtype, pd.DatetimeTZDtype):
        if (
            len(values)
            and not values.astype("string").str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", na=False).all()
        ):
            raise ValueError(f"{name} must have an explicit time zone on every row")
        values = pd.to_datetime(values, format="ISO8601", utc=True)
    if values.isna().any():
        raise ValueError(f"{name} cannot contain missing timestamps")
    return values.astype("datetime64[ns, UTC]")


def optional_utc(values: pd.Series, name: str) -> pd.Series:
    """Normalize defined timestamps to UTC, keeping missing timestamps as NaT."""
    return utc(values.dropna(), name).reindex(values.index)


def numbers(frame: pd.DataFrame, name: str, default: float | None = None) -> NDArray[np.float64]:
    """Read finite numerical values, with a default only when the column is absent."""
    if default is not None and name not in frame:
        return np.full(len(frame), default, dtype=float)
    require_columns(frame, [name])
    result = pd.to_numeric(frame[name]).to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(result).all():
        raise ValueError(f"{name} must be finite")
    return result


def segment_starts(bars: pd.DataFrame) -> NDArray[np.bool_]:
    """Flag the first bar and starts of consecutive segment blocks."""
    segments = bars["segment"].to_numpy(dtype=str)
    if not len(segments):
        return np.empty(0, dtype=bool)
    return np.concatenate(([True], segments[1:] != segments[:-1]))


def _identifiers(values: pd.Series, name: str) -> pd.Series:
    labels = values.astype("string")
    if labels.isna().any() or labels.str.strip().eq("").any():
        raise ValueError(f"{name} must have a nonempty identifier on every row")
    return labels


def _prices(bars: pd.DataFrame, columns: list[str], kind: Instrument) -> None:
    for name in columns:
        prices = numbers(bars, name)
        if kind != "futures" and (prices <= 0).any():
            raise ValueError(f"{name} must be positive for {kind}")
        bars[name] = prices


def prepare_bars(bars: pd.DataFrame, kind: Instrument, models: set[str]) -> pd.DataFrame:
    """Validate ordered, non-overlapping UTC intervals and normalize execution prices.

    Args:
        bars: Bar intervals, segment identifiers, prices and optional accounting fields.
        kind: One instrument accounting convention for all segments.
        models: Fill models used by the decisions in this sleeve.

    Returns:
        A normalized copy indexed by integer bar number.
    """
    require_columns(bars, ["bar_start", "bar_end", "segment", "open_px", "close_px"])
    if bars.empty:
        raise ValueError("bars must be nonempty")
    bars = bars.reset_index(drop=True)
    bars["bar_start"] = utc(bars["bar_start"], "bar_start")
    bars["bar_end"] = utc(bars["bar_end"], "bar_end")
    starts = pd.DatetimeIndex(bars["bar_start"]).asi8
    ends = pd.DatetimeIndex(bars["bar_end"]).asi8
    if (ends <= starts).any() or (starts[1:] < ends[:-1]).any():
        raise ValueError("bars must be chronological, non-overlapping, positive-length intervals")
    bars["segment"] = _identifiers(bars["segment"], "segment")
    boundaries = segment_starts(bars)
    if bars.loc[boundaries, "segment"].duplicated().any():
        raise ValueError("each segment must be a single contiguous block")
    if "contract" in bars:
        bars["contract"] = _identifiers(bars["contract"], "contract")
        contract_changes = bars["contract"].ne(bars["contract"].shift()).fillna(False)
        if (contract_changes & ~boundaries).any():
            raise ValueError("a contract change requires a new segment")
    _prices(bars, ["open_px", "close_px"], kind)
    if "limit" in models:
        _prices(bars, ["low_px", "high_px"], kind)
        if (
            (bars["low_px"] > bars[["open_px", "close_px"]].min(axis=1))
            | (bars["high_px"] < bars[["open_px", "close_px"]].max(axis=1))
        ).any():
            raise ValueError("low_px and high_px must bracket both the open and the close")
    if "vwap" in models:
        require_columns(bars, ["vwap_px", "volume_units"])
        volume = numbers(bars, "volume_units")
        if (volume < 0).any():
            raise ValueError("volume_units must be nonnegative")
        bars["volume_units"] = volume
        bars["vwap_px"] = bars["vwap_px"].where(volume > 0, bars["open_px"])
        _prices(bars, ["vwap_px"], kind)
    _validate_accounting_fields(bars, kind)
    return bars


def _validate_accounting_fields(bars: pd.DataFrame, kind: Instrument) -> None:
    accrued = ["accrued_open_px", "accrued_close_px"]
    if kind == "bond":
        for price, accrual in zip(["open_px", "close_px"], accrued, strict=True):
            if (numbers(bars, price) + numbers(bars, accrual) <= 0).any():
                raise ValueError(f"the dirty price {price} + {accrual} must be positive")
    elif any((numbers(bars, name, 0.0) != 0).any() for name in accrued):
        raise ValueError("nonzero accrued prices require bond accounting")
    if (numbers(bars, "fx_to_base", 1.0) <= 0).any():
        raise ValueError("fx_to_base must be positive")
    if (numbers(bars, "dv01_quote_per_unit", 0.0) < 0).any():
        raise ValueError("dv01_quote_per_unit must be a nonnegative long-unit risk magnitude")
    numbers(bars, "cash_flow_quote_per_unit", 0.0)


def prepare_decisions(
    decisions: pd.DataFrame, kind: Instrument, *, use_impact: bool
) -> pd.DataFrame:
    """Normalize ordered point-in-time decisions, extending them with optional order fields.

    Args:
        decisions: Availability and decision timestamps, segment and signed absolute units.
        kind: Futures targets use whole contracts.
        use_impact: Require an ex-ante liquidity estimate for each aggressive order.

    Returns:
        A normalized copy indexed by integer order number.
    """
    require_columns(decisions, ["decision_ts", "available_at", "segment", "target_units"])
    orders = decisions.reset_index(drop=True)
    for name in ("decision_ts", "available_at"):
        orders[name] = utc(orders[name], name)
    if not orders["decision_ts"].is_monotonic_increasing or not orders["decision_ts"].is_unique:
        raise ValueError("decision_ts must be chronological and unique")
    if (orders["available_at"] > orders["decision_ts"]).any():
        raise ValueError("available_at later than decision_ts is look-ahead")
    orders["segment"] = _identifiers(orders["segment"], "segment")
    target = numbers(orders, "target_units")
    if kind == "futures" and (target != np.trunc(target)).any():
        raise ValueError("futures target_units must be whole contracts")
    orders["target_units"] = target
    _validate_order_fields(orders, kind, use_impact)
    return orders


def _validate_order_fields(orders: pd.DataFrame, kind: Instrument, use_impact: bool) -> None:
    orders["fill_model"] = (
        orders["fill_model"].astype("string").fillna("next-bar")
        if "fill_model" in orders
        else "next-bar"
    )
    if not orders["fill_model"].isin(FILL_MODELS).all():
        raise ValueError(f"fill_model must be one of {', '.join(FILL_MODELS)}")
    deadline = orders.get("deadline_ts", pd.Series(pd.NaT, index=orders.index))
    orders["deadline_ts"] = optional_utc(deadline, "deadline_ts")
    if (orders["deadline_ts"] <= orders["decision_ts"]).any():
        raise ValueError("deadline_ts must be strictly after decision_ts")
    limit = orders["fill_model"].eq("limit")
    if limit.any():
        limit_px = numbers(orders.loc[limit], "limit_px")
        if kind != "futures" and (limit_px <= 0).any():
            raise ValueError("limit_px must be positive for cash instruments")
    if use_impact and (~limit).any():
        liquidity = numbers(orders.loc[~limit], "impact_liquidity_units")
        if (liquidity <= 0).any():
            raise ValueError("impact_liquidity_units must be positive")
