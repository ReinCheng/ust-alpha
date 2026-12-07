"""Known-answer tests for wave-2 levels, trade timing and causal positions."""

from dataclasses import replace
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from day import prepare
from execution import Broker, Exit, ExitKind, targets
from inference import rw_stepdown, stationary_indices, validation_mde
from market import (
    END,
    OVERNIGHT,
    RTH,
    Calendar,
    Floats,
    Session,
    anchored_vwap,
    london_start,
    point_of_control,
    value_area,
    vwap_bands,
)
from patterns import Prior, camarilla, hook, inside_day, nr, stretch, turtle, with_history
from scan import SETTINGS, run_rules

from ustalpha.eval.lookahead import assert_causal


def _ranged(widths: list[int]) -> Floats:
    return np.asarray([[100, 100 + width / 2, 100 - width / 2, 100, 10] for width in widths])


def _session(rth: Floats | None = None) -> Session:
    return Session(
        day=date(2018, 3, 15),
        segment=1,
        tick=0.25,
        rth=np.tile([100.0, 100.0, 100.0, 100.0, 10.0], (RTH, 1)) if rth is None else rth,
        overnight=np.full((OVERNIGHT, 5), np.nan),
        post_rth=np.full((120, 5), np.nan),
    )


def _calendar() -> Calendar:
    return Calendar(
        release_0830=frozenset({date(2018, 3, 15)}), statements={}, auctions=frozenset()
    )


def test_nr4_nr7_and_ties() -> None:
    """Use strict comparisons on the stated trailing windows."""
    data = _ranged([3, 10, 5, 6, 8, 7, 4])
    assert nr(data, 4)
    assert not nr(data, 7)
    assert nr(_ranged([7, 10, 5, 6, 8, 7, 4]), 7)
    assert not nr(_ranged([7, 10, 5, 4, 8, 7, 4]), 4)
    assert not nr(_ranged([4, 10, 5, 6, 8, 7, 4]), 7)


def test_inside_day_and_hooks() -> None:
    """Test inside inequalities and both named hook directions with a narrow range."""
    prior = [100.0, 110.0, 90.0, 100.0, 10.0]
    assert inside_day(np.asarray([prior, [100, 109, 91, 98, 10]]))
    assert not inside_day(np.asarray([prior, [100, 110, 91, 98, 10]]))
    assert not inside_day(np.asarray([prior, [100, 109, 90, 98, 10]]))
    assert hook(np.asarray([prior, [89, 102, 88, 101, 10]])) == -1
    assert hook(np.asarray([prior, [111, 112, 98, 99, 10]])) == 1
    assert hook(np.asarray([prior, [89, 106, 86, 101, 10]])) == 0
    assert hook(np.asarray([prior, [90, 102, 89, 101, 10]])) == 0


def test_stretch_uses_the_nearer_extreme() -> None:
    """Use ten minima of open-to-extreme distances, including ones on both sides."""
    history = np.asarray(
        [[100, 116, 84, 100, 10]]
        + [
            [100, 100 + i, 80, 100, 10] if i % 2 else [100, 120, 100 - i, 100, 10]
            for i in range(1, 11)
        ],
        dtype=np.float64,
    )
    assert np.isnan(stretch(history[:9]))
    assert stretch(history) == pytest.approx(5.5)


def test_turtle_uses_most_recent_extreme_and_four_session_age() -> None:
    """Yesterday has age one and a recent tied extreme disqualifies an entry."""
    history = _ranged([1] * 20)
    history[-4, 2] = 98
    history[-5, 1] = 102
    assert turtle(history) == (98, 102)
    history[-3, 2] = 98
    low, high = turtle(history)
    assert np.isnan(low)
    assert high == 102


def test_volume_profile_value_area() -> None:
    """Allocate volume over inclusive ticks and grow value from POC, lower tick first on ties."""
    bars = np.asarray(
        [[100, 102, 100, 101, 30], [101, 101, 101, 101, 20], [103, 103, 103, 103, 10]]
    )
    assert point_of_control(bars, 1.0) == 101
    assert value_area(bars, 1.0) == (100, 101, 102)
    tied = np.asarray([[100, 101, 100, 101, 10]])
    assert point_of_control(tied, 1.0) == 100


def test_anchored_vwap_and_sigma() -> None:
    """Use only bars on or after the anchor and weight completed HLC3 by volume."""
    bars = np.asarray([[90, 90, 90, 90, 100], [10, 14, 8, 11, 2], [10, 16, 10, 13, 6]])
    line = anchored_vwap(bars, 1)
    np.testing.assert_allclose(line, [np.nan, 11, 12.5])
    _, sigma = vwap_bands(bars, 1)
    np.testing.assert_allclose(sigma, [np.nan, 0, np.sqrt(0.75)])
    np.testing.assert_allclose(anchored_vwap(bars[:2], 1), line[:2])


def test_camarilla() -> None:
    """Use the prior close as center, the prior span for thirds/fourths and H/L for fifths."""
    levels = camarilla(110, 100, 104)
    assert (levels.h3, levels.h4, levels.h5) == pytest.approx((106.75, 109.5, 114.4))
    assert (levels.l3, levels.l4, levels.l5) == pytest.approx((101.25, 98.5, 93.6))


def test_entry_and_flat_boundaries() -> None:
    """The forced close uses the bar ending at 14:55 and the quiet boundary stays flat."""
    session = _session()
    session.rth[END - 1] = [102, 102, 102, 102, 10]
    session.rth[END] = [140, 140, 140, 140, 10]
    broker = Broker(session)
    fill = broker.market(1, 369)
    assert fill is not None
    assert fill.minute == 369
    assert broker.market(1, 370) is None
    assert broker.market(1, 380, late=True) is not None
    trade = broker.exit(fill)
    assert trade.end == 395
    assert trade.exit_price == 102
    assert not trade.marked
    quiet = Broker(session, _calendar().quiet_windows(session.day))
    assert quiet.market(1, 39) is None
    assert quiet.market(1, 94) is None
    allowed = quiet.market(1, 40)
    assert allowed is not None
    assert quiet.exit(allowed).end == 95


def test_working_stop_order_execution() -> None:
    """Resolve the first eligible stop and give the protective stop priority within a minute."""
    session = _session()
    session.rth[4] = [100, 105, 100, 104, 10]
    session.rth[6] = [100, 103, 100, 103, 10]
    session.rth[7] = [103, 107, 97, 100, 10]
    session.rth[8] = [100, 107, 97, 100, 10]
    broker = Broker(session)
    fill = broker.paired_stops(102, 98, 5)
    assert fill is not None
    assert (fill.minute, fill.side, fill.price) == (6, 1, 102.25)
    trade = broker.exit(fill, Exit(stop=98, target=106))
    assert trade.reason == ExitKind.STOP
    assert trade.exit_price == 97.75
    assert trade.gross_bp(6.3) == pytest.approx((97.75 - 102.25) / 102.25 * 10_000 / 6.3)
    at_open = broker.paired_stops(102, 98, 7)
    assert at_open is not None
    assert (at_open.side, at_open.minute) == (1, 7)
    assert broker.paired_stops(102, 98, 8) is None
    assert broker.paired_stops(102, 98, 5, preference=-1) is None


def test_w01_on_synthetic_range() -> None:
    """W01 posts after the first five minutes and retains the opposite Stretch stop."""
    session = _session()
    session.rth[:5] = [100, 101, 99, 100, 10]
    session.rth[5] = [100, 101, 100, 101, 10]
    session.rth[6] = [101, 103, 101, 102, 10]
    session.rth[8] = [100, 101, 97, 99, 10]
    day = prepare(session, Prior(bars=_ranged([2] * 10)), _calendar())
    trade = run_rules(day, Broker(session))[1][0]
    assert (trade.entry.minute, trade.entry.price, trade.exit_price) == (6, 102.25, 97.75)


def test_w17_protection_already_breached_at_entry() -> None:
    """A midpoint above a long entry makes protection marketable at the first subsequent print."""
    session = _session()
    session.rth[60] = [100, 101, 100, 101, 10]
    session.rth[61] = [100.25, 100.75, 100.25, 100.5, 10]
    prior = Prior(
        bars=np.asarray(
            [[105, 107, 103, 105, 10], [105, 106, 104, 105, 10], [105, 108, 102, 105, 10]],
            dtype=np.float64,
        )
    )
    day = prepare(session, prior, _calendar())
    trade = run_rules(day, Broker(session))[17][0]
    assert trade.reason == ExitKind.STOP
    assert (trade.entry.minute, trade.entry.price, trade.end, trade.exit_price) == (
        60,
        100.5,
        62,
        100.0,
    )


def test_roll_resets_prior_state_and_london_dst() -> None:
    """Reset daily histories at contract switches and use London's own daylight-saving clock."""
    session = _session()
    next_day = replace(session, day=date(2018, 3, 16))
    rolled = replace(session, segment=2, day=date(2018, 3, 19))
    histories = list(with_history([session, next_day, rolled]))
    assert [len(prior.bars) for _, prior in histories] == [0, 1, 0]
    assert london_start(date(2018, 3, 15)) == -260
    assert london_start(date(2018, 3, 28)) == -320


def test_stationary_paths_and_rw_monotonicity() -> None:
    """Check deterministic circular blocks, joint stepdown tails and MDE unit conversion."""
    sample = stationary_indices(40, 20, 13)
    np.testing.assert_array_equal(sample, stationary_indices(40, 20, 13))
    assert np.mean((sample[:, :-1] + 1) % 40 == sample[:, 1:]) > 0.7
    observed = np.asarray([2.0, 1.0, 0.0])
    centered = np.asarray([[0, 0, 0], [2.5, 0, 0], [-1, 1.5, -1], [0, -1, 1], [0, 1.2, -1]])
    np.testing.assert_allclose(rw_stepdown(observed, centered), [1 / 3, 2 / 3, 2 / 3])
    assert validation_mde(np.asarray([-1.0, 1.0]), 20) == pytest.approx(
        (0.2817180849, 0.02817180849)
    )


def test_wave2_targets_are_causal() -> None:
    """Perturb and truncate future minute bars and compare every setting's positions <= t."""
    rng = np.random.default_rng(641)
    close = 100 + np.cumsum(rng.choice([-0.5, -0.25, 0.0, 0.25, 0.5], RTH))
    opening = np.r_[100.0, close[:-1]]
    high, low = np.maximum(opening, close) + 0.25, np.minimum(opening, close) - 0.25
    volume = rng.integers(10, 40, size=RTH)
    t0 = pd.Timestamp(datetime(2018, 3, 15, 12, 21, tzinfo=UTC))
    index = pd.date_range(t0, periods=RTH, freq="min")
    data = pd.DataFrame(np.column_stack([opening, high, low, close, volume]), index=index)
    template = _session()
    template.overnight[-20:] = [100.0, 102.0, 98.0, 99.0, 10.0]
    prior = Prior(bars=_ranged([9] * 19 + [7, 2]), ib_mean=3, pinball=72)
    calendar = _calendar()

    def from_available(frame: pd.DataFrame) -> pd.DataFrame:
        prices = np.full((RTH, 5), np.nan)
        prices[: len(frame)] = frame.to_numpy()
        session = replace(template, rth=prices)
        day = prepare(session, prior, calendar)
        books = {
            "all": Broker(session),
            "quiet": Broker(session, calendar.quiet_windows(session.day)),
        }
        trades = {variant: run_rules(day, broker) for variant, broker in books.items()}
        return pd.DataFrame(
            {
                f"W{rule:02d}/{variant}": targets(trades[variant].get(rule, ()))[1 : len(frame) + 1]
                for rule, variant in SETTINGS
            },
            index=frame.index,
        )

    positions = from_available(data)
    assert int((positions != 0).any().sum()) >= 15
    assert_causal(from_available, data, cut_points=8)
