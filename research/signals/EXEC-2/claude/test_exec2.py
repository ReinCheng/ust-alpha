"""Known-answer tests for the EXEC-2 replay (hand-made tapes, no data files)."""

import exec2 as e
import numpy as np
import pytest

from ustalpha.book.mtm_sources import DURATION

NS = e.NS


def quotes(rows: list[tuple[int, float, float, int, int]]) -> e.Quotes:
    """Quotes from (second, bid, ask, bid size, ask size) rows."""
    t, bid, ask, bq, aq = zip(*rows, strict=True)
    return e.Quotes(
        t=np.asarray(t, dtype=np.int64) * NS,
        bid=np.asarray(bid, dtype=np.float64),
        ask=np.asarray(ask, dtype=np.float64),
        bq=np.asarray(bq, dtype=np.int64),
        aq=np.asarray(aq, dtype=np.int64),
        ok=np.ones(len(t), dtype=np.bool_),
    )


def trades(rows: list[tuple[float, float, int, int]]) -> e.Trades:
    """Trades from (second, price, size, aggressor) rows."""
    t, px, qty, aggr = zip(*rows, strict=True)
    return e.Trades(
        t=np.asarray([int(x * NS) for x in t], dtype=np.int64),
        px=np.asarray(px, dtype=np.float64),
        qty=np.asarray(qty, dtype=np.int64),
        aggr=np.asarray(aggr, dtype=np.int64),
    )


TICK = 1 / 64
Q = quotes([(100, 110.0, 110.0 + TICK, 50, 40), (130, 110.0, 110.0 + TICK, 50, 40)])


def test_durations_match_book_ledger() -> None:
    """Durations match book ledger."""
    for root, d in e.DURATION.items():
        assert d == DURATION[root]


def test_asof_never_looks_ahead_and_rejects_stale() -> None:
    """Asof never looks ahead and rejects stale."""
    assert Q.at(99 * NS) == -1
    assert Q.at(100 * NS) == 0
    assert Q.at(129 * NS) == 0
    assert Q.at(165 * NS) == -1  # 35 s after the last quote


def test_p0_walks_one_tick_beyond_touch() -> None:
    """P0 walks one tick beyond touch."""
    res = e.simulate("P0", 1, 60, t0=100 * NS, q=Q, tr=trades([(200.0, 110.0, 1, 1)]), tick=TICK)
    assert res is not None
    # 40 at the ask (half a tick above mid), 20 one tick higher (1.5 ticks above mid)
    assert res.cost_points == pytest.approx((40 * 0.5 + 20 * 1.5) * TICK / 60)


def test_queue_then_fill_at_limit() -> None:
    """Queue then fill at limit."""
    tape = trades([(100.05, 110.0, 30, -1), (101.0, 110.0, 30, -1), (102.0, 110.0, 30, -1)])
    # first print is inside the latency (ignored); 50 ahead: the second print uses 30,
    # the third uses the last 20 and fills 10
    got = e.passive_fills(
        tape, 1, 20, limit=110.0, ahead=50, start_ns=100 * NS + e.LATENCY_NS, end_ns=130 * NS
    )
    assert got == 10


def test_trade_through_is_capped_by_print_size() -> None:
    """Trade through is capped by print size."""
    tape = trades([(101.0, 110.0 - TICK, 3, -1)])
    assert (
        e.passive_fills(tape, 1, 20, limit=110.0, ahead=50, start_ns=100 * NS, end_ns=130 * NS) == 3
    )


def test_unspecified_and_same_side_prints_ignored() -> None:
    """Unspecified and same side prints ignored."""
    tape = trades([(101.0, 110.0, 500, 0), (102.0, 110.0, 500, 1)])
    assert (
        e.passive_fills(tape, 1, 20, limit=110.0, ahead=0, start_ns=100 * NS, end_ns=130 * NS) == 0
    )


def test_p1_unfilled_crosses_at_deadline() -> None:
    """P1 unfilled crosses at deadline."""
    res = e.simulate("P1", -1, 10, t0=100 * NS, q=Q, tr=trades([(200.0, 110.0, 1, 1)]), tick=TICK)
    assert res is not None
    assert res.passive_qty == 0
    assert res.cost_points == pytest.approx(0.5 * TICK)


def test_size_and_bp_conversion() -> None:
    """Size and bp conversion."""
    assert e.contracts(112.0, "ZN") == round(3000 / (112.0 * 1000 * 6.3 / 1e4))
    assert e.to_bp(TICK, 112.0, "ZN") == pytest.approx(TICK / 112.0 * 1e4 / 6.3)
