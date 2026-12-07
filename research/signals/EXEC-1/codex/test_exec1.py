"""Known-answer tests for EXEC-1's synthetic orders, clocks and inference."""

from collections import Counter
from datetime import date, time
from math import sqrt

import numpy as np
import pandas as pd
import pytest
from exec1 import (
    BP_PER_RETURN,
    NS_PER_MIN,
    NS_PER_S,
    POLICIES,
    SIZES,
    TICK_POINTS,
    Fill,
    Floats,
    Ints,
    PassiveRow,
    Quotes,
    Side,
    Top,
    Trades,
    _bootstrap_counts,
    _clock_ns,
    _day_markouts,
    _event_window,
    _markout_calculator,
    _mean_bp,
    _median_se_bp,
    _replay_day,
    contract_dv01_usd,
    cross_now,
    imbalance_cross,
    order_cost_bp,
    overlaps_event,
    queue_fills,
    rest_then_cross,
    trailing_vol_bp,
)

from ustalpha.eval.lookahead import assert_causal

LEVEL = 110.0  # Synthetic tape only.


def _top(bid_qty: int = 4, ask_qty: int = 4, bid_points: float = LEVEL) -> Top:
    return Top(
        bid_points=bid_points, ask_points=bid_points + TICK_POINTS, bid_qty=bid_qty, ask_qty=ask_qty
    )


def _trades(*rows: tuple[int, float, int, int]) -> Trades:
    return Trades(
        time_ns=np.array([r[0] for r in rows], dtype=np.int64),
        price_points=np.array([r[1] for r in rows], dtype=np.float64),
        qty=np.array([r[2] for r in rows], dtype=np.int64),
        aggressor=np.array([r[3] for r in rows], dtype=np.int64),
    )


def _quotes(stamps: Ints, bids: Floats) -> Quotes:
    return Quotes(
        time_ns=stamps,
        bid_points=bids,
        ask_points=bids + TICK_POINTS,
        bid_qty=np.full(len(bids), 4, dtype=np.int64),
        ask_qty=np.full(len(bids), 4, dtype=np.int64),
        valid=np.ones(len(bids), dtype=np.bool_),
    )


@pytest.mark.parametrize("side", [1, -1])
def test_p0_crosses_touch_then_one_tick_worse(side: Side) -> None:
    """P0 allocates both directions between display and one extra tick."""
    top = _top(bid_qty=3, ask_qty=4)
    touch, display = (top.ask_points, 4) if side == 1 else (top.bid_points, 3)
    assert cross_now(side, 2, top, 100) == (
        Fill(time_ns=100, qty=2, price_points=touch, kind="cross"),
    )
    assert cross_now(side, 10, top, 100) == (
        Fill(time_ns=100, qty=display, price_points=touch, kind="cross"),
        Fill(time_ns=100, qty=10 - display, price_points=touch + side * TICK_POINTS, kind="cross"),
    )


@pytest.mark.parametrize("side", [1, -1])
def test_queue_behind_uses_only_contra_volume_after_join(side: Side) -> None:
    """Exact queue depletion, a same-side trade and an unknown side earn zero fill."""
    top = _top()
    limit = top.bid_points if side == 1 else top.ask_points
    tape = _trades(
        (0, limit, 100, -side),  # At join is already in the historical tape.
        (1, limit, 2, -side),
        (2, limit, 100, side),
        (3, limit, 100, 0),
        (4, limit, 2, -side),  # Exactly reaches the displayed size ahead.
        (5, limit, 3, -side),
        (6, limit, 99, -side),  # At expiry is ineligible for passive execution.
    )
    assert queue_fills(tape, side, 10, top, joined_ns=0, expires_ns=6) == (
        Fill(time_ns=5, qty=3, price_points=limit, kind="queue"),
    )


@pytest.mark.parametrize("side", [1, -1])
def test_trade_through_consumes_remaining_at_our_limit(side: Side) -> None:
    """A strict through print finishes P1 at its limit, regardless of print size or side."""
    top = _top()
    limit = top.bid_points if side == 1 else top.ask_points
    tape = _trades((101, limit, 6, -side), (102, limit - side * TICK_POINTS, 1, 0))
    assert queue_fills(tape, side, 10, top, joined_ns=100, expires_ns=103) == (
        Fill(time_ns=101, qty=2, price_points=limit, kind="queue"),
        Fill(time_ns=102, qty=8, price_points=limit, kind="through"),
    )


def test_remainder_crosses_current_touch_at_t() -> None:
    """The partial fill stands and the residual crosses the deadline book."""
    expiry = 5 * NS_PER_S
    top = _top()
    later = _top(ask_qty=2, bid_points=LEVEL + 2 * TICK_POINTS)
    tape = _trades((1, top.bid_points, 7, -1), (expiry, top.bid_points, 100, -1))
    full_path = queue_fills(tape, 1, 10, top, joined_ns=0, expires_ns=expiry + NS_PER_S)
    assert rest_then_cross(full_path, 1, 10, later, expiry) == (
        Fill(time_ns=1, qty=3, price_points=top.bid_points, kind="queue"),
        Fill(time_ns=expiry, qty=2, price_points=later.ask_points, kind="cross"),
        Fill(time_ns=expiry, qty=5, price_points=later.ask_points + TICK_POINTS, kind="cross"),
    )
    assert rest_then_cross(full_path, 1, 2, later, expiry) == (
        Fill(time_ns=1, qty=2, price_points=top.bid_points, kind="queue"),
    )


@pytest.mark.parametrize(
    ("bid_qty", "ask_qty", "buy_cross", "sell_cross"),
    [
        (14, 6, True, False),
        (6, 14, False, True),
        (13, 7, False, False),
        (7, 13, False, False),
        (10, 10, False, False),
    ],
)
def test_p2_branches_on_side_and_strict_imbalance(
    bid_qty: int, ask_qty: int, buy_cross: bool, sell_cross: bool
) -> None:
    """Imbalance thresholds are strict and reflected by order side."""
    top = _top(bid_qty=bid_qty, ask_qty=ask_qty)
    assert imbalance_cross(1, top) is buy_cross
    assert imbalance_cross(-1, top) is sell_cross


def test_cost_and_dv01_units() -> None:
    """Crossing is positive and resting at a favorable price is negative for either side."""
    top = _top()
    mid = top.mid_points
    half_spread_bp = TICK_POINTS / 2 * BP_PER_RETURN / mid
    assert order_cost_bp(cross_now(1, 8, top, 0), 1, mid) == pytest.approx(2 * half_spread_bp)
    assert order_cost_bp(cross_now(-1, 8, top, 0), -1, mid) == pytest.approx(2 * half_spread_bp)
    bid_fill = Fill(time_ns=1, qty=1, price_points=top.bid_points, kind="queue")
    ask_fill = Fill(time_ns=1, qty=1, price_points=top.ask_points, kind="queue")
    assert order_cost_bp((bid_fill,), 1, mid) == pytest.approx(-half_spread_bp)
    assert order_cost_bp((ask_fill,), -1, mid) == pytest.approx(-half_spread_bp)
    assert contract_dv01_usd(100.0) == pytest.approx(63.0)


def test_event_boundaries_and_decision_cohorts() -> None:
    """Use New York event minutes inclusive through e+5 and the registered INTRA-1 grid."""
    day = date(2026, 3, 10)
    event = _event_window(day, time(8, 30))
    open_ns = _clock_ns(day, time(8))
    assert open_ns == pd.Timestamp("2026-03-10 12:00:00", tz="UTC").value
    assert not overlaps_event((event,), event.start_ns - NS_PER_S, event.start_ns - 1)
    assert overlaps_event((event,), event.start_ns - NS_PER_S, event.start_ns)
    assert overlaps_event((event,), event.end_ns - 1, event.end_ns + NS_PER_S)
    assert not overlaps_event((event,), event.end_ns, event.end_ns + NS_PER_S)

    stamps = np.arange(open_ns - 30 * NS_PER_MIN, _clock_ns(day, time(15)) + 1, NS_PER_S)
    quotes = _quotes(stamps, np.full(len(stamps), LEVEL))
    audit: Counter[str] = Counter()
    orders, _, _ = _replay_day(day, quotes, _trades(), (event,), audit)
    assert audit["kept_clocks"] == 82
    assert audit["kept_intra_clocks"] == 70
    assert len(orders) == 82 * len(POLICIES) * len(SIZES) * 2
    grid = {r["decision_ns"] for r in orders}
    assert _clock_ns(day, time(8, 25)) in grid
    assert _clock_ns(day, time(8, 30)) not in grid
    assert _clock_ns(day, time(8, 35)) not in grid
    assert _clock_ns(day, time(8, 40)) in grid
    assert _clock_ns(day, time(14, 55)) in grid
    assert _clock_ns(day, time(15)) not in grid


def test_quote_alignment_never_uses_future_or_skips_invalid_snapshot() -> None:
    """Use a fresh causal interval-end BBO and let a broken latest snapshot block a query."""
    quotes = Quotes(
        time_ns=np.array([0, 2, 5, 50], dtype=np.int64) * NS_PER_S,
        bid_points=np.full(4, LEVEL),
        ask_points=np.full(4, LEVEL + TICK_POINTS),
        bid_qty=np.ones(4, dtype=np.int64),
        ask_qty=np.ones(4, dtype=np.int64),
        valid=np.array([True, False, True, True]),
    )
    targets = np.array([-1, 0, 1, 2, 4, 5, 35, 36, 50], dtype=np.int64) * NS_PER_S
    assert quotes.asof(targets).tolist() == [-1, 0, 0, -1, -1, 2, 2, -1, 3]


def test_trailing_volatility_is_causal() -> None:
    """Perturbing or truncating the future leaves known trailing RV unchanged."""
    index = pd.date_range("2026-03-10 11:30:00", periods=181, freq="1min", tz="UTC")
    data = pd.DataFrame({"bid": LEVEL + TICK_POINTS * (np.arange(len(index)) % 7)}, index=index)

    def feature(frame: pd.DataFrame) -> pd.Series:
        stamps = pd.DatetimeIndex(frame.index).as_unit("ns").asi8
        quotes = _quotes(stamps, frame["bid"].to_numpy(dtype=np.float64))
        vol = trailing_vol_bp(quotes, int(stamps[30]), int(stamps[-1]) + NS_PER_MIN)
        return pd.Series(vol, index=frame.index[30:])

    assert_causal(feature, data)


def test_passive_marks_use_fill_mid_and_censor_event() -> None:
    """A one-tick adverse mid move has a positive adverse-selection measure."""
    day = date(2026, 3, 10)
    start = _clock_ns(day, time(8, 28, 40))
    stamps = np.arange(start, start + 320 * NS_PER_S, NS_PER_S, dtype=np.int64)
    bids = np.full(len(stamps), LEVEL)
    bids[10:11] -= TICK_POINTS
    bids[11:] += TICK_POINTS  # A later quote would reverse the sign.
    quotes = _quotes(stamps, bids)
    row = PassiveRow(
        ts=start + NS_PER_S // 2,
        day=day.isoformat(),
        side=1,
        qty=2,
        fill_px=LEVEL,
        policy="P1-5s",
        size=SIZES[0],
        intra=False,
        liquidity_flag="passive",
    )
    marked = _day_markouts(
        _markout_calculator(),
        [row],
        quotes,
        day,
        (_event_window(day, time(8, 30)),),
        audit=Counter(),
    )
    denominator = LEVEL + TICK_POINTS / 2
    assert marked["adverse_selection_10s_bp"].iloc[0] == pytest.approx(
        TICK_POINTS * BP_PER_RETURN / denominator
    )
    assert marked["fill_markout_10s_bp"].iloc[0] == pytest.approx(
        -TICK_POINTS * BP_PER_RETURN / (2 * denominator)
    )
    assert marked["reason_60s"].iloc[0] == "event"
    assert np.isnan(marked["fill_markout_60s_bp"].iloc[0])


def test_day_clustered_inference_known_answers() -> None:
    """CR1 scores and median bootstrap use days as clusters with unequal order counts."""
    values = np.array([1.0, 3.0, 5.0])
    day = np.array([0, 0, 1], dtype=np.int64)
    mean = _mean_bp(values, day)
    assert mean["mean_bp"] == 3.0
    assert mean["se_bp"] == pytest.approx(sqrt(2 * (2**2 + 2**2)) / 3)
    cluster_samples = ([1.0, 3.0], [5.0])
    boot = [
        np.median(
            [
                value
                for sample, n in zip(cluster_samples, draw, strict=True)
                for value in sample * int(n)
            ]
        )
        for draw in _bootstrap_counts(2)
    ]
    assert _median_se_bp(values, day, 2) == pytest.approx(np.std(boot, ddof=1))
