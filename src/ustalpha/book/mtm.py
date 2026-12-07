"""Reconcile trade-level daily marks to the exit-date ledger in yield bp."""

import math
from dataclasses import dataclass
from datetime import date
from typing import Final

import numpy as np
import pandas as pd

TOLERANCE_BP: Final = 1e-9
PNL_COLUMNS: Final = ["gross_bp", "net_bp"]


class MarkUnavailableError(ValueError):
    """The study's marks or fill metadata cannot establish a daily P&L path."""


class MarkMismatchError(ValueError):
    """A marked trade does not reconcile to its legacy gross P&L."""

    def __init__(self, error_bp: float) -> None:
        super().__init__("marked gross differs from the exit ledger beyond source precision")
        self.error_bp = error_bp


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeTotal:
    """One legacy ledger row's exit date and gross/net P&L in yield bp."""

    exit_day: date
    gross_bp: float
    net_bp: float


def fixed_gross(
    marks: pd.Series[float], *, entry_px: float, exit_px: float, bp_per_point: float
) -> pd.Series[float]:
    """Daily gross bp of one signed fixed-contract leg, valued in native price points.

    ``marks`` contains all holding sessions, inclusive. Its first value marks the entry session
    after the fill, or is NaN when the fill is at/after the cutoff. Its last value is replaced
    with the actual exit fill. An absent mark carries the previous valuation until the next
    observed mark of the same contract. ``bp_per_point`` includes weight and sign.
    """
    if marks.empty or not np.isfinite([entry_px, exit_px, bp_per_point]).all():
        msg = "a leg needs finite fills, scaling and at least one holding session"
        raise MarkUnavailableError(msg)
    close = marks.copy()
    close.iloc[-1] = exit_px
    close = close.ffill().fillna(entry_px)
    return (close - close.shift(fill_value=entry_px)) * bp_per_point


def reconcile_trade(
    gross: pd.Series[float], legacy: TradeTotal, *, rounding_bp: float = 0.0
) -> tuple[pd.DataFrame, float]:
    """Return one trade's reconciled daily gross/net yield bp and its pre-adjustment error.

    Gross is checked independently against the legacy total to an absolute tolerance of 1e-9
    bp. Where a source explicitly rounded its output, ``rounding_bp`` is the maximum rounding
    error in those units. The verified rounding residual is booked on the exit fill date. The
    existing gross-minus-net cost is split between the two outside fills of the ledger row.
    """
    if gross.empty or not gross.index.is_unique or not gross.index.is_monotonic_increasing:
        msg = "trade gross needs unique ascending holding sessions"
        raise ValueError(msg)
    if not np.isfinite(gross.to_numpy(dtype=float)).all():
        msg = "the marked P&L path has a nonfinite return"
        raise MarkUnavailableError(msg)
    if not (math.isfinite(legacy.gross_bp) and math.isfinite(legacy.net_bp)):
        msg = "legacy row has no finite gross and net to reconcile"
        raise MarkUnavailableError(msg)
    if not math.isfinite(rounding_bp) or rounding_bp < 0:
        msg = "source rounding tolerance must be finite and nonnegative"
        raise ValueError(msg)
    residual_bp = legacy.gross_bp - math.fsum(gross)
    error_bp = abs(residual_bp)
    if error_bp > rounding_bp + TOLERANCE_BP:
        raise MarkMismatchError(error_bp)
    booked = gross.copy()
    if error_bp > TOLERANCE_BP:
        booked.iloc[-1] += residual_bp
    net = booked.copy()
    cost_bp = legacy.gross_bp - legacy.net_bp
    net.iloc[0] -= cost_bp / 2
    net.iloc[-1] -= cost_bp / 2
    if (
        abs(math.fsum(booked) - legacy.gross_bp) > TOLERANCE_BP
        or abs(math.fsum(net) - legacy.net_bp) > TOLERANCE_BP
    ):
        raise MarkMismatchError(error_bp)
    return pd.DataFrame({"gross_bp": booked, "net_bp": net}), error_bp


def booking_delta(marked: pd.DataFrame, legacy: TradeTotal) -> pd.DataFrame:
    """Daily yield-bp adjustment from the reconciled trade to its original exit booking."""
    days = marked.index.union(pd.Index([legacy.exit_day]))
    delta = marked.reindex(days, fill_value=0.0)
    delta.loc[legacy.exit_day, PNL_COLUMNS] -= [legacy.gross_bp, legacy.net_bp]
    delta.index.name = "session_date"
    return delta


def apply_booking_delta(daily: pd.DataFrame, delta: pd.DataFrame) -> pd.DataFrame:
    """Apply summed trade deltas to a daily ledger view on its existing covered sessions."""
    if not delta.index.isin(daily.index).all():
        msg = "some MTM sessions fall outside the sleeve's legacy coverage"
        raise MarkUnavailableError(msg)
    pnl = daily[PNL_COLUMNS] + delta[PNL_COLUMNS].reindex(daily.index, fill_value=0.0)
    return daily.assign(gross_bp=pnl["gross_bp"], net_bp=pnl["net_bp"])
