"""Desk-realized execution cost: a per-order linear cost model in bp of yield per unit DV01.

Model (one order): ``cost_bp(k) = c1 + c2 * k``, with ``k`` the order's DV01 in USD thousands and
costs as positive numbers (the source table stores them negative: paid). The cost is all-in
(platform, exchange and clearing fees included). The USD cost of one order is
``1000 * k * cost_bp(k)``; a round trip is two orders.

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

import numpy as np
import numpy.typing as npt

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

    def trade_pnl_usd(self, gross_bp: float, dv01_k: float, orders: int = 2) -> float:
        """Expected USD P&L of one trade of ``orders`` orders earning ``gross_bp`` before costs."""
        return 1000.0 * dv01_k * (gross_bp - orders * self.order_cost_bp(dv01_k))

    def max_pnl_size(self, gross_bp: float, orders: int = 2) -> tuple[float, float]:
        """Order size (USD k DV01, inside the fitted range) that maximises expected USD P&L.

        With ``n`` orders per trade the P&L ``1000 k (g - n c1 - n c2 k)`` peaks at
        ``k* = (g - n c1) / (2 n c2)`` when the cost rises with size; otherwise at the largest
        fitted size. Returns ``(k, pnl_usd)``; ``(0, 0)`` when the edge does not cover the fixed
        cost.
        """
        if gross_bp <= orders * self.c1_bp:
            return 0.0, 0.0
        if self.c2_bp_per_k > 0:
            k = (gross_bp - orders * self.c1_bp) / (2.0 * orders * self.c2_bp_per_k)
            k = min(max(k, self.dv01_min_k), self.dv01_max_k)
        else:
            k = self.dv01_max_k
        return k, self.trade_pnl_usd(gross_bp, k, orders)


def nw_t(x: npt.ArrayLike) -> float:
    """Newey-West t of the mean, Bartlett weights, lag floor(4 (T/100)^(2/9)); NaN under 10 obs."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def trade_stats(net: npt.ArrayLike, per_year: float) -> dict[str, float]:
    """n, mean, NW t, hit rate, per-trade and annualised Sharpe of a per-trade net series."""
    v = np.asarray(net, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) == 0:
        return {"n": 0}
    sd = float(v.std(ddof=1)) if len(v) > 1 else math.nan
    sr = float(v.mean()) / sd if sd > 0 else math.nan
    return {"n": len(v), "mean": float(v.mean()), "nw_t": nw_t(v),
            "hit_rate": float((v > 0).mean()), "sharpe_trade": sr,
            "sharpe_annual": sr * math.sqrt(per_year)}  # fmt: skip


DECISION_K = 3.0  # USD k DV01 per order: the only size whose desk-cost results are public


def decision_view(
    gross_bp: npt.ArrayLike, cost_bp: npt.ArrayLike, per_year: float
) -> dict[str, dict[str, float]]:
    """Gross and desk-net statistics of one window at the decision size (owner-approved public).

    ``gross_bp`` is the per-trade gross in bp of yield, ``cost_bp`` the trade's desk cost at
    ``DECISION_K`` (all orders of the trade; a scalar or one value per trade). USD figures are per
    USD 3k DV01 of risk.
    """
    g = np.asarray(gross_bp, dtype=float)
    c = np.broadcast_to(np.asarray(cost_bp, dtype=float), g.shape)
    ok = np.isfinite(g)
    g, c = g[ok], c[ok]
    out = {"gross": trade_stats(g, per_year), "net": trade_stats(g - c, per_year)}
    for v in out.values():
        if v.get("n"):
            v["usd_per_trade"] = v["mean"] * 1000 * DECISION_K
            v["usd_per_year"] = v["usd_per_trade"] * per_year
    return out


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
