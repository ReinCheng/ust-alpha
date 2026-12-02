"""Contract specs and unit conversions (price bps, yield bp, ticks, USD).

Naming convention used across the library:
``_pbps`` = basis points of *price*, ``_bp`` = basis points of *yield*,
``_ticks`` = exchange ticks, ``_usd`` = dollars, ``_dv01`` = USD per 1bp of yield.
Callers supply the price and DV01 for the contract and time being measured.

Contract specs were taken from CME product pages as working assumptions
(verified 2026-11-27 against the Signal_research tick audit for ZT/ZF/ZN/TN/ZB/UB).
Z3N and TWE values are marked unverified until checked against the CME rulebook.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import numpy.typing as npt

type FloatArray = npt.NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class FuturesSpec:
    """Static spec of a CME Treasury futures contract."""

    root: str
    bloomberg: str
    face_usd: float
    tick: float  # in price points (1 point = 1% of face)
    verified: bool

    @property
    def point_usd(self) -> float:
        """USD value of a 1-point price move for one contract."""
        return self.face_usd / 100.0

    @property
    def tick_usd(self) -> float:
        """USD value of one minimum tick for one contract."""
        return self.tick * self.point_usd


TREASURY_FUTURES: Final[dict[str, FuturesSpec]] = {
    s.root: s
    for s in (
        FuturesSpec("ZT", "TU", 200_000.0, 1 / 256, verified=True),
        FuturesSpec("Z3N", "3Y", 200_000.0, 1 / 256, verified=False),
        FuturesSpec("ZF", "FV", 100_000.0, 1 / 128, verified=True),
        FuturesSpec("ZN", "TY", 100_000.0, 1 / 64, verified=True),
        FuturesSpec("TN", "UXY", 100_000.0, 1 / 64, verified=True),
        FuturesSpec("TWE", "TWE", 100_000.0, 1 / 32, verified=False),
        FuturesSpec("ZB", "US", 100_000.0, 1 / 32, verified=True),
        FuturesSpec("UB", "WN", 100_000.0, 1 / 32, verified=True),
    )
}


def spec(root: str, *, allow_unverified: bool = False) -> FuturesSpec:
    """Return the spec for a CME root (``"ZN"``).

    Raises:
        KeyError: unknown root.
        ValueError: the spec is not yet verified against the CME rulebook (pass
            ``allow_unverified=True`` only for exploratory work, never for P&L).
    """
    try:
        s = TREASURY_FUTURES[root]
    except KeyError:
        msg = f"unknown Treasury futures root {root!r}; known: {sorted(TREASURY_FUTURES)}"
        raise KeyError(msg) from None
    if not s.verified and not allow_unverified:
        msg = f"{root} contract spec is unverified (tick/face); check the CME rulebook first"
        raise ValueError(msg)
    return s


def pbps_to_bp(
    ret_pbps: FloatArray | float, price: FloatArray | float, dv01_usd: float, face_usd: float
) -> FloatArray | float:
    """Convert a price return in bps of price to a yield move in bp.

    A price change of ``ret_pbps`` bps on a contract priced ``price`` (points) is
    ``ret_pbps * 1e-4 * price * face/100`` dollars; dividing by DV01 (USD per bp)
    gives bp of yield. The sign is flipped so that positive = yields up.

    Args:
        ret_pbps: price return in bps of price (positive = price up).
        price: contract price in points.
        dv01_usd: contract DV01 in USD per 1bp of yield (> 0).
        face_usd: contract face value in USD.

    Returns:
        Yield change in bp (positive = yields up).
    """
    if dv01_usd <= 0:
        msg = "dv01_usd must be positive"
        raise ValueError(msg)
    usd = np.asarray(ret_pbps, dtype=np.float64) * 1e-4 * np.asarray(price) * face_usd / 100.0
    out = -usd / dv01_usd
    return float(out) if np.ndim(out) == 0 else out


def ticks_to_pbps(n_ticks: float, root: str, price: float) -> float:
    """Express ``n_ticks`` of contract ``root`` at ``price`` as bps of price."""
    return n_ticks * spec(root).tick / price * 1e4
