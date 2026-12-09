"""Known-answer tests of the L0 batch-36 screen B (``run_b36b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b36b -q``. Synthetic data only. The tests
fix the session clock, the forward fill, the tail-reversal state, bar aggregation, the ATR and the
zigzag's confirmation timing, the 1-second fill rules (stop first, limits through by a tick, P(T)
strictly before T), the settlement touch rule, the floored t, Holm, the calendars and the seal.
"""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b36b.py"
    spec = importlib.util.spec_from_file_location("l0b36b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
S = R.SEC_NS


def test_session_clock() -> None:
    """Slot 0 is 18:00 of the previous day; 08:20 is slot 860; 15:00 is 1260; 17:00 ends."""
    assert R.col(18, 0) == 0
    assert R.col(8, 20) == 860
    assert R.col(15, 0) == 1260
    assert R.col(16, 59) == R.NMIN - 1


def test_session_open_dst() -> None:
    """18:00 New York is 22:00 UTC in summer and 23:00 UTC in winter."""
    days = np.array([R.eday(date(2015, 7, 7)), R.eday(date(2015, 1, 7))], dtype=np.int64)
    hours = (R.session_open_ns(days) // (3600 * S)) % 24
    assert hours.tolist() == [22, 23]


def test_ffill_rows_stays_in_session() -> None:
    """Forward fill never crosses rows and leaves leading gaps empty."""
    a = np.array([[np.nan, 1.0, np.nan], [2.0, np.nan, np.nan]], dtype=np.float32)
    f = R.ffill_rows(a)
    assert np.isnan(f[0, 0])
    assert f[0, 2] == 1.0
    assert f[1].tolist() == [2.0, 2.0, 2.0]


def _grid(c: np.ndarray) -> object:
    n = c.shape[0]
    c32 = c.astype(np.float32)
    return R.Grid(
        root="ZN",
        days=np.arange(n, dtype=np.int64) + 16000,
        iid=np.ones(n),
        o=c32.copy(),
        h=c32 + np.float32(0.25),
        low=c32 - np.float32(0.25),
        c=c32,
        v=np.ones_like(c32),
        cf=R.ffill_rows(c32),
        open_ns=np.arange(n, dtype=np.int64) * 86400 * S,
    )


def test_tail_state() -> None:
    """B below A and D above C is bullish; the mirror is bearish; flat is neither."""
    c = np.full((3, R.NMIN), np.nan)
    a, b, cc, d = R.col(8, 20), R.col(13, 45), R.col(14, 10), R.col(14, 35)
    for row, (va, vb, vc, vd) in enumerate(((10, 9, 9, 10), (10, 11, 11, 10), (10, 10, 10, 10))):
        c[row, a:b] = va
        c[row, b:cc] = vb
        c[row, cc:d] = vc
        c[row, d : R.col(15, 0)] = vd
    assert R.tail_state(_grid(c)).tolist() == [1, -1, 0]


def test_aggregate_five_minutes() -> None:
    """A 5-minute bar takes the first open, the max high, the min low and the last close."""
    c = np.full((1, R.NMIN), np.nan)
    c[0, 0:5] = [1, 2, 3, 2, 1.5]
    c[0, 7] = 4.0
    bars = R.aggregate(_grid(c), 5)
    assert bars.slot.tolist() == [0, 1]
    assert bars.o[0] == 1.0
    assert bars.h[0] == 3.25
    assert bars.low[0] == 0.75
    assert bars.c[0] == 1.5
    assert bars.first_col.tolist() == [0, 7]


def test_atr_uses_previous_bar() -> None:
    """With a constant true range of 1, ATR(14) is 1 from the 15th bar, taken one bar late."""
    n = 20
    h = np.full(n, 2.0)
    lo = np.full(n, 1.0)
    c = np.full(n, 1.5)
    a = R.wilder_atr_prev(h, lo, c, np.ones(n))
    assert np.isnan(a[13])
    assert a[14] == pytest.approx(1.0)
    assert a[19] == pytest.approx(1.0)


def test_atr_restarts_at_roll() -> None:
    """A new contract restarts the ATR."""
    n = 30
    cid = np.r_[np.ones(20), 2 * np.ones(10)]
    a = R.wilder_atr_prev(np.ones(n) * 2, np.ones(n), np.ones(n) * 1.5, cid)
    assert np.isnan(a[20])
    assert np.isnan(a[25])


def test_zigzag_confirmation_time() -> None:
    """A swing high is confirmed at the first later bar whose low is k x ATR below it."""
    h = np.array([10.0, 11, 12, 11.5, 10.5, 9.0, 9.5, 11.5])
    lo = h - 0.5
    atr = np.ones(h.size)
    pv = R.zigzag(h, lo, atr, np.ones(h.size), k=2.0)
    # first: the low of bar 0 (9.5), confirmed when bar 2's high reaches 9.5 + 2
    assert pv.kind.tolist() == [-1, 1, -1]
    assert pv.i_conf[0] == 2
    assert pv.price[1] == 12.0
    assert pv.i_ext[1] == 2
    assert pv.i_conf[1] == 4  # low 10.0 = 12 - 2
    assert pv.price[2] == 8.5
    assert pv.i_ext[2] == 5
    assert pv.i_conf[2] == 7


def _tape(h: list[float], lo: list[float], c: list[float]) -> object:
    n = len(h)
    return R.Tape(
        root="ZN",
        ts=np.arange(n, dtype=np.int64) * S,
        o=np.array(c, dtype=float),
        h=np.array(h, dtype=float),
        low=np.array(lo, dtype=float),
        c=np.array(c, dtype=float),
    )


def test_bracket_stop_first_and_slippage() -> None:
    """Stop and target in the same second: the stop, filled one tick worse."""
    tp = _tape([10.0, 12.0], [10.0, 8.0], [10.0, 10.0])
    ex = R.bracket(tp, 1, 0, 2 * S, 9.0, 11.0, 0.5, 0)
    assert ex.reason == "stop"
    assert ex.px == 8.5


def test_bracket_target_needs_a_tick_through() -> None:
    """A target touched but not traded through by a tick does not fill; then P(T)."""
    tp = _tape([10.0, 11.0, 11.4, 10.0], [9.8] * 4, [10.0, 10.9, 11.0, 10.2])
    ex = R.bracket(tp, 1, 0, 3 * S, math.nan, 11.0, 0.5, 0)
    assert ex.reason == "time"
    assert ex.px == 11.0  # last close before T = 3 s (bar starting at 2 s)
    ex2 = R.bracket(tp, 1, 0, 4 * S, math.nan, 10.5, 0.5, 0)
    assert ex2.reason == "target"
    assert ex2.px == 10.5


def test_bracket_short_stop() -> None:
    """A buy stop of a short is elected at the level and fills a tick above."""
    tp = _tape([10.0, 10.0, 11.0], [9.9, 9.9, 10.5], [10.0, 10.0, 10.8])
    ex = R.bracket(tp, -1, 0, 3 * S, 11.0, math.nan, 0.25, 0)
    assert ex.reason == "stop"
    assert ex.px == 11.25
    assert ex.gap_px == 11.25


def test_price_before_is_strict() -> None:
    """P(T) uses bars starting strictly before T and not before the session open."""
    tp = _tape([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert R.price_before(tp, 2 * S, 0) == 2.0
    assert math.isnan(R.price_before(tp, 2 * S, 2 * S))


def test_limit_fill_and_break() -> None:
    """A buy limit fills when the low trades a tick through; breaks are strict."""
    tp = _tape([10.0, 10.0, 10.0], [9.9, 9.5, 9.0], [10.0, 9.6, 9.2])
    assert R.limit_fill(tp, 1, 10.0, 0, 3 * S, 0.5) == 1
    assert R.limit_fill(tp, 1, 9.5, 0, 3 * S, 0.5) == 2
    assert R.first_break(tp, -1, 9.5, 0, 3 * S) == 2 * S
    assert R.first_break(tp, 1, 10.0, 0, 3 * S) == -1


def test_first_touch_side() -> None:
    """The first near bar and its approach side; a window opening at the level gives none."""
    h = np.array([9.0, 9.5, 9.9, 10.2])
    lo = h - 0.2
    j, side = R.first_touch(h, lo, np.array([10.0, 9.0]), 0.1)
    assert j.tolist() == [2, -1]
    assert side[0] == 1


def test_floored_t_and_holm() -> None:
    """The floored SE is at least the iid SE; Holm is monotone."""
    rng = np.random.default_rng(0)
    x = rng.normal(0.1, 1.0, 500)
    t, se = R.floored_t(x)
    assert se >= np.std(x, ddof=1) / math.sqrt(x.size) - 1e-12
    assert t == pytest.approx(x.mean() / se)
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["b"] == pytest.approx(0.08)
    assert adj["c"] == pytest.approx(0.5)


def test_calendars() -> None:
    """Good Friday dates and the SIFMA list for 2019."""
    assert R.good_friday(2024) == date(2024, 3, 29)
    assert R.good_friday(2019) == date(2019, 4, 19)
    assert date(2019, 11, 29) in R.sifma_early(2019)
    assert date(2019, 7, 3) in R.sifma_early(2019)
    assert date(2019, 5, 24) in R.sifma_early(2019)
    assert date(2019, 12, 24) in R.sifma_early(2019)


def test_outright_pnl_sign() -> None:
    """A short gains when the price falls; the round trip is two orders."""
    costs = dict.fromkeys(R.ROOTS, 0.1)
    tr = R.outright("ZN", [1, 2], [-1.0, 1.0], [100.0, 100.0], [99.0, 99.0], costs)
    assert tr.gross[0] > 0 > tr.gross[1]
    assert tr.rt.tolist() == [0.2, 0.2]


def test_seal() -> None:
    """Partitions of 2025 and sessions on or after 2025-01-01 are refused."""
    with pytest.raises(R.SealError):
        R.read_bars("ZN", 2025, "ohlcv-1m")
    with pytest.raises(R.SealError):
        R.check_sealed([R.eday(date(2025, 1, 2))])
    R.check_sealed([R.eday(date(2024, 12, 31))])
