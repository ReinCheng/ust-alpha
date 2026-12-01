"""Desk-realized execution cost: a per-order linear cost model in bp of yield per unit DV01.

Model (one order): ``cost_bp(k) = c1 + c2 * k``, with ``k`` the order's DV01 in USD thousands and
costs as positive numbers (the source table stores them negative: paid). The USD cost of one order
is ``1000 * k * cost_bp(k)``; a round trip is two orders.

The parameters are private to the owner and live outside version control in
``data/private/execution_cost_desk.toml`` (``load``); this module holds only the arithmetic. The
fit covers order sizes ``dv01_min_k..dv01_max_k``; sizes outside that range are refused unless the
caller asks for extrapolation explicitly.

Used for the "desk view" of every signal that earns money under the research cost model: net P&L
at the desk cost, the best Sharpe over the signal's development grid at that cost, and the order
size that maximises expected USD P&L per trade (``max_pnl_size``).
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

from ustalpha.config import DATA_DIR

PRIVATE_FILE = DATA_DIR / "private" / "execution_cost_desk.toml"


@dataclass(frozen=True, slots=True)
class DeskCost:
    """Cost model of one instrument (positive costs, bp of yield)."""

    name: str
    c1_bp: float  # cost per order at zero size
    c2_bp_per_k: float  # extra cost per USD 1k of order DV01 (may be negative in the fit)
    dv01_min_k: float
    dv01_max_k: float
    root: str | None = None  # CME root for futures (ZT, ZF, ZN, TN, ZB, UB)

    def order_cost_bp(self, dv01_k: float, *, extrapolate: bool = False) -> float:
        """Cost of one order of ``dv01_k`` (USD thousands of DV01), bp of yield, floored at 0."""
        if dv01_k < 0:
            msg = "order size must be non-negative"
            raise ValueError(msg)
        if not extrapolate and dv01_k > self.dv01_max_k:
            msg = f"{self.name}: {dv01_k}k DV01 is above the fitted range ({self.dv01_max_k}k)"
            raise ValueError(msg)
        return max(self.c1_bp + self.c2_bp_per_k * dv01_k, 0.0)

    def round_trip_bp(self, dv01_k: float, *, extrapolate: bool = False) -> float:
        """Entry plus exit, bp of yield."""
        return 2.0 * self.order_cost_bp(dv01_k, extrapolate=extrapolate)

    def round_trip_pbps(self, dv01_k: float, duration: float) -> float:
        """Entry plus exit in price bps for a contract of the given (fixed) duration."""
        return self.round_trip_bp(dv01_k) * duration

    def trade_pnl_usd(self, gross_bp: float, dv01_k: float) -> float:
        """Expected USD P&L of one round trip earning ``gross_bp`` of yield before costs."""
        return 1000.0 * dv01_k * (gross_bp - self.round_trip_bp(dv01_k))

    def max_pnl_size(self, gross_bp: float) -> tuple[float, float]:
        """Order size (USD k DV01, inside the fitted range) that maximises expected USD P&L.

        With round-trip cost ``2 (c1 + c2 k)`` the P&L ``1000 k (g - 2 c1 - 2 c2 k)`` peaks at
        ``k* = (g - 2 c1) / (4 c2)`` when the cost rises with size; otherwise at the largest fitted
        size. Returns ``(k, pnl_usd)``; ``(0, 0)`` when the edge does not cover the fixed cost.
        """
        if gross_bp <= 2.0 * self.c1_bp:
            return 0.0, 0.0
        if self.c2_bp_per_k > 0:
            k = (gross_bp - 2.0 * self.c1_bp) / (4.0 * self.c2_bp_per_k)
            k = min(max(k, self.dv01_min_k), self.dv01_max_k)
        else:
            k = self.dv01_max_k
        return k, self.trade_pnl_usd(gross_bp, k)


def sharpe_per_trade(gross_bp_mean: float, gross_bp_sd: float, cost_bp: float) -> float:
    """Per-trade Sharpe of a strategy after a fixed round-trip cost (bp of yield)."""
    if not gross_bp_sd > 0:
        return math.nan
    return (gross_bp_mean - cost_bp) / gross_bp_sd


def parse(text: str) -> dict[str, DeskCost]:
    """Parse the TOML table (costs stored negative = paid) into positive-cost models."""
    raw = tomllib.loads(text)["instruments"]
    out: dict[str, DeskCost] = {}
    for name, v in raw.items():
        m = DeskCost(
            name=name,
            c1_bp=-float(v["cost1"]),
            c2_bp_per_k=-float(v["cost2"]),
            dv01_min_k=float(v["dv01_min_k"]),
            dv01_max_k=float(v["dv01_max_k"]),
            root=v.get("root"),
        )
        out[name] = m
        if m.root:
            out[m.root] = m
    return out


def load(path: Path | None = None) -> dict[str, DeskCost]:
    """The private desk table keyed by instrument name and, for futures, by CME root."""
    p = path or PRIVATE_FILE
    if not p.is_file():
        msg = f"desk cost table not found at {p} (private; not in the repository)"
        raise FileNotFoundError(msg)
    return parse(p.read_text())
