"""Known-answer tests for the candlestick rules K01-K06."""

import numpy as np
import pandas as pd
import pytest

from tests.ta_b._bars import FakeCtx, mirror, ohlc_bars
from ustalpha.ta.families_b import candles

Row = tuple[float, float, float, float]


def down_prefix(n: int = 15) -> list[Row]:
    """Falling bearish bars: closes 110, 109.5, ..., each opening 0.25 above its close."""
    rows = []
    for k in range(n):
        c = 110.0 - 0.5 * k
        o = c + 0.25
        rows.append((o, o + 0.05, c - 0.05, c))
    return rows


FILL: list[Row] = [(103.1, 103.2, 103.05, 103.15)] * 4


def targets(rule: str, rows: list[Row]) -> np.ndarray:
    bars = ohlc_bars(rows)
    out = candles.RULE_FNS[rule](bars, FakeCtx("ZN", 5, {}))
    assert out.index.equals(bars.index)
    # mirror image gives the opposite signal
    mout = candles.RULE_FNS[rule](mirror(bars), FakeCtx("ZN", 5, {}))
    np.testing.assert_array_equal(mout.to_numpy(), -out.to_numpy())
    return out.to_numpy()


def held(out: np.ndarray, at: int, sign: int) -> None:
    assert (out[:at] == 0).all()
    assert (out[at : at + 3] == sign).all()
    assert out[at + 3] == 0


@pytest.mark.parametrize(
    ("rule", "pattern"),
    [
        # bullish engulfing: black candle, then a white body engulfing it
        ("K01", [(103.0, 103.05, 102.75, 102.8), (102.75, 103.15, 102.7, 103.1)]),
        # hammer: lower shadow 0.4 >= 2 x body 0.1, no upper shadow
        ("K02", [(102.9, 103.0, 102.5, 103.0)]),
        # doji after a 2.5-point fall (ATR about 0.55)
        ("K03", [(102.9, 103.0, 102.8, 102.91)]),
        # morning star: long black, small star gapping below its body, white closing past midpoint
        (
            "K05",
            [
                (103.0, 103.05, 101.95, 102.0),
                (101.9, 101.95, 101.8, 101.85),
                (101.9, 102.75, 101.85, 102.7),
            ],
        ),
        # piercing line: long black, white opening below its low and closing past the midpoint
        ("K06", [(103.0, 103.05, 101.95, 102.0), (101.9, 102.65, 101.85, 102.6)]),
    ],
)
def test_reversal_patterns_after_down_context(rule: str, pattern: list[Row]):
    rows = down_prefix() + pattern + FILL
    out = targets(rule, rows)
    held(out, len(down_prefix()) + len(pattern) - 1, 1)


def test_three_white_soldiers():
    flat: list[Row] = [(100.0, 100.05, 99.95, 100.0)] * 12
    soldiers: list[Row] = [
        (100.0, 100.55, 99.95, 100.5),
        (100.3, 100.95, 100.25, 100.9),
        (100.7, 101.32, 100.65, 101.3),
    ]
    out = targets("K04", flat + soldiers + [(101.3, 101.35, 101.25, 101.3)] * 4)
    held(out, 14, 1)


def test_no_pattern_without_context():
    flat: list[Row] = [(100.0, 100.05, 99.95, 100.0)] * 15
    hammer: list[Row] = [(99.9, 100.0, 99.5, 100.0)]
    out = targets("K02", flat + hammer + FILL)
    assert (out == 0).all()


def test_star_needs_a_gap():
    rows = [
        *down_prefix(),
        (103.0, 103.05, 101.95, 102.0),
        (102.0, 102.05, 101.9, 101.95),  # star body touches the first close: no gap
        (101.9, 102.75, 101.85, 102.7),
        *FILL,
    ]
    assert (targets("K05", rows) == 0).all()


def test_context_uses_only_prior_bars():
    k = candles.Candles(ohlc_bars(down_prefix(20)))
    assert not k.down_ctx[:14].any()  # SMA(10) from bar 9, then five bars of context
    assert k.down_ctx[14:].all()
    assert isinstance(k.avg_body, np.ndarray)
    pd.testing.assert_series_equal(
        pd.Series(k.avg_body[10:]), pd.Series(np.full(10, 0.25)), check_names=False
    )
