"""OFI-1b and OFI-1F variant list. Declared before any return is read.

The book token ``CHEAP`` is resolved from the desk cost model alone: the full-sample
root, excluding TN, with the lowest round-trip yield bp at USD 3k DV01.
"""

from __future__ import annotations

from typing import Any

from ustalpha.eval.desk_cost import DeskCost

TRAIL = 20
MIN_HIST = 10
STRIP: tuple[str, ...] = ("ZT", "ZF", "ZN", "ZB", "UB")
CHEAP_POOL: tuple[str, ...] = STRIP
MIN_TRADES_DEV = 100
MIN_TRADES_CAL = 40
# id, norm, L, zcut, h, delay, direction, book
ROWS: tuple[tuple[str, str, int, float, int, int, str, str], ...] = (
    ("b01", "sv", 10, 3.0, 10, 1, "fade", "CHEAP"),
    ("b02", "sv", 10, 3.0, 30, 1, "fade", "CHEAP"),
    ("b03", "sv", 10, 4.0, 10, 1, "fade", "CHEAP"),
    ("b04", "sv", 10, 4.0, 30, 1, "fade", "CHEAP"),
    ("b05", "sv", 10, 2.5, 10, 1, "fade", "CHEAP"),
    ("b06", "sv", 5, 3.0, 10, 1, "fade", "CHEAP"),
    ("b07", "sv", 15, 3.0, 10, 1, "fade", "CHEAP"),
    ("b08", "sv", 10, 3.0, 15, 1, "fade", "CHEAP"),
    ("b09", "imb", 10, 3.0, 10, 1, "fade", "CHEAP"),
    ("b10", "imb", 10, 3.0, 30, 1, "fade", "CHEAP"),
    ("b11", "imb", 10, 4.0, 10, 1, "fade", "CHEAP"),
    ("b12", "sv", 10, 3.0, 10, 0, "fade", "CHEAP"),
    ("b13", "sv", 10, 3.0, 30, 0, "fade", "CHEAP"),
    ("b14", "sv", 10, 4.0, 10, 0, "fade", "CHEAP"),
    ("b15", "imb", 10, 3.0, 10, 0, "fade", "CHEAP"),
    ("b16", "sv", 10, 3.5, 10, 1, "fade", "CHEAP"),
    ("b17", "sv", 10, 3.0, 10, 1, "fade", "basket4"),
    ("b18", "sv", 10, 3.0, 10, 1, "continuation", "CHEAP"),
    ("b19", "sv", 10, 2.5, 30, 1, "fade", "CHEAP"),
    ("b20", "imb", 5, 3.0, 10, 1, "fade", "CHEAP"),
)

SELECTION = (
    "Design window only. Among variants with at least the trade floor, "
    "pick the largest Newey-West t of daily desk-net. Ties break toward a higher "
    "z cut, then a longer hold, then a one-minute entry delay, then a smaller id. "
    "OFI-1b uses development and a floor of 100 trades. OFI-1F uses the calibration "
    "year and a floor of 40 trades. Validation is not an input."
)


def variant_dicts(cheap: str) -> list[dict[str, Any]]:
    """Expand the grid. ``CHEAP`` becomes the cost-model root. No returns are used."""
    if cheap not in CHEAP_POOL:
        msg = "cheap book is outside the full-sample strip"
        raise ValueError(msg)
    out: list[dict[str, Any]] = []
    for row in ROWS:
        book = cheap if row[7] == "CHEAP" else row[7]
        out.append(
            {
                "id": row[0],
                "norm": row[1],
                "L": row[2],
                "zcut": row[3],
                "h": row[4],
                "delay": row[5],
                "direction": row[6],
                "book": book,
            }
        )
    if len(out) != 20:
        msg = f"expected 20 variants, got {len(out)}"
        raise RuntimeError(msg)
    return out


def cheapest_root(models: dict[str, DeskCost]) -> str:
    """Full-sample root with the lowest desk round trip at USD 3k DV01. TN is excluded."""

    def key(root: str) -> tuple[float, int]:
        return (float(models[root].round_trip_bp(3.0)), CHEAP_POOL.index(root))

    return min(CHEAP_POOL, key=key)
