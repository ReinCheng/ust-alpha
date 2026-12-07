"""Known answers for catalogue indicators, timing, and joint inference."""

import numpy as np
import pandas as pd
import pytest
from engine import Signal, clock_for, replay
from inference import bh, family_tests, newey_west_sd, stationary_indices, stepdown
from market import BAR_SIZES, OHLCV, Calendar, Market, aggregate, minute_tape, wall_minutes
from patterns import flag, geometry
from scan import assemble_bar_rules, registered_rules
from session_rules import intermarket, multi_timeframe, session_rules, value_area
from technical import bar_rules, ema, rsi, sar, slope_t, supertrend, true_range, wilder

from ustalpha.eval.lookahead import assert_causal


def _market(prices: pd.DataFrame) -> Market:
    index = pd.DatetimeIndex(prices.index)
    local = index.tz_convert("America/New_York")
    dates = pd.DatetimeIndex(local.normalize().date, tz="UTC")
    ids, days = pd.factorize(dates)
    spells = np.cumsum(np.r_[True, np.arange(1, len(days)) == 24], dtype=np.int64)
    return Market(
        minutes=prices.assign(session=ids, spell=spells[ids], minute=wall_minutes(index)),
        dates=pd.DatetimeIndex(days),
        spells=spells,
    )


def _ohlcv(index: pd.DatetimeIndex) -> pd.DataFrame:
    rng = np.random.default_rng(873)
    close = 103 + np.cumsum(rng.normal(0, 0.075, len(index)))
    open_ = close + rng.normal(0, 0.037, len(index))
    return pd.DataFrame(
        {
            "open": open_,
            "close": close,
            "high": np.maximum(open_, close) + rng.uniform(0, 0.08, len(index)),
            "low": np.minimum(open_, close) - rng.uniform(0, 0.08, len(index)),
            "volume": rng.integers(20, 200, len(index)).astype(float),
        },
        index=index,
    )


def _series_frame(rules: dict[str, Signal]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            f"{rule}_{field}": series
            for rule, signal in rules.items()
            for field in ("entry", "exit_long", "exit_short", "lower", "upper")
            if (series := getattr(signal, field)) is not None
        }
    )


@pytest.fixture(scope="module")
def minute_prices() -> pd.DataFrame:
    """Create a 27-session toy panel with a roll and uneven minute volumes."""
    cuts = [
        pd.date_range(day + pd.Timedelta(hours=13), periods=7 * 60, freq="min")
        for day in pd.bdate_range("2018-02-01", periods=27, tz="UTC")
    ]
    return _ohlcv(pd.DatetimeIndex(cuts[0].append(cuts[1:])))


def test_indicator_known_answers() -> None:
    """Check exact seed, smoothing, and indicator values on hand calculations."""
    assert ema(pd.Series([1.0, 2.0, 3.0, 4.0]), 3).iloc[2:].to_list() == [2.25, 3.125]
    average = wilder(pd.Series([2.0, 4.0, 6.0, 8.0, 10.0]), 3)
    np.testing.assert_allclose(average, [np.nan, np.nan, 4, 16 / 3, 62 / 9])
    mixed = rsi(pd.Series([10.0, 11.0, 10.0, 12.0, 11.0]), 3)
    np.testing.assert_allclose(mixed, [np.nan, np.nan, np.nan, 75, 600 / 11])
    assert rsi(pd.Series([2.0, 2.0, 2.0]), 2).iloc[-1] == 50
    assert slope_t(pd.Series([1.0, 3.0, 5.0, 7.0]), 4).iloc[-1] == np.inf
    bars = pd.DataFrame(
        {
            "high": [11.0, 12.0, 15.0],
            "low": [9.0, 10.0, 14.0],
            "open": [10.0, 11.0, 14.0],
            "close": [10.0, 11.0, 14.0],
        }
    )
    np.testing.assert_allclose(true_range(bars), [2, 2, 4])
    np.testing.assert_allclose(sar(bars), [np.nan, 9, 9])
    np.testing.assert_allclose(supertrend(bars, pd.Series([1.0, 1.0, 1.0])), [-1, -1, 1])


def test_catalogue_grid_and_donchian() -> None:
    """Check registered count and a breakout that cannot include its own high."""
    rules = registered_rules()
    assert len(rules) == 82
    assert sum(map(len, rules.values())) == 256
    assert rules["I02"] == (60,)
    assert rules["X02"] == (15,)
    index = pd.date_range("2018-01-02 13:00", periods=22, freq="5min", tz="UTC")
    ohlcv = _ohlcv(index)
    ohlcv.loc[:, ["open", "close", "high", "low"]] = [100.0, 100.0, 100.125, 99.875]
    ohlcv.loc[index[-2], ["open", "close", "high", "low"]] = [100.0, 101.0, 101.25, 99.875]
    ohlcv.loc[index[-1], ["open", "close", "high", "low"]] = [101.0, 99.0, 101.0, 98.875]
    bars = _market(ohlcv).minutes
    donchian = bar_rules(bars)["T07"]
    assert donchian.entry.to_list() == [0] * 20 + [1, -1]
    assert donchian.exit_long is not None
    assert donchian.exit_long.iloc[-1]


def test_profile_and_pattern_known_answers() -> None:
    """Check profile expansion, chart geometry variants and the flag pole/channel."""
    assert value_area(
        np.array([100.0, 101.0, 102.0, 103.0]), np.array([10.0, 30.0, 45.0, 15.0]), 1
    ) == (101, 102)
    assert value_area(np.array([100.0, 101.0, 102.0]), np.array([30.0, 40.0, 30.0]), 1) == (
        100,
        101,
    )
    values = np.array(
        [
            [102.0, 100.0, 105.0, 100.0, 102.0],
            [98.0, 100.0, 95.0, 100.0, 98.0],
            [104.0, 100.0, 103.0, 101.0, 102.0],
            [104.0, 101.0, 105.0, 100.0, 106.0],
            [104.0, 101.0, 104.1, 101.1, 104.2],
        ]
    )
    positions = np.tile([0, 5, 10, 16, 24], (len(values), 1))
    hs, broad, triangle, rectangle, double = geometry(values, positions, np.array([1, -1, 1, 1, 1]))
    assert hs.tolist() == [True, True, False, False, False]
    assert broad.tolist() == [False, False, False, True, False]
    assert triangle.tolist() == [False, False, True, False, False]
    assert rectangle.tolist() == [False, False, False, False, True]
    assert double[-1]
    index = pd.date_range("2018-01-02 13:00", periods=17, freq="5min", tz="UTC")
    close = np.r_[np.linspace(100.0, 105.0, 11), [104.9, 104.8, 104.7, 104.6, 104.5, 105.25]]
    span = np.r_[np.full(11, 0.4), [0.4, 0.3, 0.2, 0.15, 0.1, 0.1]]
    flag_bars = pd.DataFrame(
        {"high": close + span / 2, "low": close - span / 2, "close": close}, index=index
    )
    result = flag(flag_bars, pd.Series(1.0, index=index))
    assert result.entry.to_list() == [0] * 16 + [1]
    assert result.lower is not None
    assert result.lower.iloc[-1] == pytest.approx(104.45)


def _day() -> pd.DataFrame:
    return _ohlcv(pd.date_range("2018-06-13 12:00", periods=7 * 60, freq="min", tz="UTC"))


def test_capture_exact_fills_reversal_and_hard_cutoff() -> None:
    """Check minute availability, repeated sides, reversal, and cutoff at 14:55."""
    raw = _day()
    market = _market(raw)
    grid = aggregate(market, 5)
    tape = minute_tape(market)
    calendar = Calendar(fomc_dates=market.dates[:0], auction_dates=market.dates[:0])
    entry = pd.Series(0, index=grid.index)
    entry.loc[grid["minute"].isin([500, 505, 865])] = np.array([1, -1, 1])
    result = replay(
        Signal(entry=entry, flip=True),
        clock_for(grid, tape, market.dates, calendar, quiet=False),
        6.3,
    )
    assert result.minutes.tolist() == [5, 360, 29]
    paid = [tape.close_at(m)[0] for m in (501, 506, 866)]
    closed = [tape.close_at(m)[0] for m in (506, 866, 895)]
    expected = 10_000 / 6.3 * np.array([1, -1, 1]) * (np.array(closed) / paid - 1)
    np.testing.assert_allclose(result.gross_bp, expected, atol=1e-12)
    assert result.cutoff_proxies == 0
    raw.loc[pd.Timestamp("2018-06-13 18:55", tz="UTC"), list(OHLCV)] *= 1.11
    changed = _market(raw)
    other_grid = aggregate(changed, 5)
    other = replay(
        Signal(entry=entry, flip=True),
        clock_for(other_grid, minute_tape(changed), changed.dates, calendar, quiet=False),
        6.3,
    )
    np.testing.assert_array_equal(result.gross_bp, other.gross_bp)


def test_quiet_cutoffs_missing_print_and_late_entry() -> None:
    """Check strict quiet flattening, stale mark use, and the last-fill entry gate."""
    prices = _day().drop(index=pd.Timestamp("2018-06-13 13:28", tz="UTC"))
    market = _market(prices)
    grid = aggregate(market, 5)
    tape = minute_tape(market)
    calendar = Calendar(fomc_dates=market.dates, auction_dates=market.dates)
    entry = pd.Series(1, index=grid.index)
    trades = replay(
        Signal(entry=entry), clock_for(grid, tape, market.dates, calendar, quiet=True), 6.3
    )
    assert trades.minutes.tolist() == [28, 118]
    assert trades.cutoff_proxies == 1
    entry = pd.Series(grid["minute"].eq(870).astype(np.int8), index=grid.index)
    late = replay(
        Signal(entry=entry), clock_for(grid, tape, market.dates, calendar, quiet=False), 6.3
    )
    assert late.minutes.size == 0


def test_timed_holds_and_roll_assembly() -> None:
    """Check a 30-wall-minute exit between hour closes and indicator reset at a roll."""
    market = _market(_day())
    grid = aggregate(market, 60)
    cal = Calendar(fomc_dates=market.dates[:0], auction_dates=market.dates[:0])
    entry = grid["minute"].eq(540).astype(np.int8)
    trades = replay(
        Signal(entry=entry, hold_minutes=30),
        clock_for(grid, minute_tape(market), market.dates, cal, quiet=False),
        6.3,
    )
    assert trades.minutes.tolist() == [30]
    index = pd.date_range("2018-01-02", periods=50, freq="5min", tz="UTC")
    bars = _market(_ohlcv(index)).minutes.assign(spell=np.repeat([0, 1], repeats=25))
    assert assemble_bar_rules(bars)["T19"].entry.iloc[25:37].eq(0).all()


@pytest.mark.parametrize("size", BAR_SIZES)
def test_bar_rule_causality(size: int) -> None:
    """Perturb every future input and truncate independently on each rule grid."""
    index = pd.date_range("2018-01-02 12:05", periods=630, freq=f"{size}min", tz="UTC")
    prices = _ohlcv(index)

    def decisions(panel: pd.DataFrame) -> pd.DataFrame:
        return _series_frame(assemble_bar_rules(_market(panel).minutes))

    assert_causal(decisions, prices, cut_points=3, seed=1024)


def test_session_and_multitimeframe_causality(minute_prices: pd.DataFrame) -> None:
    """Perturb the minute tape feeding level and cross-grid decisions."""

    def decisions(panel: pd.DataFrame) -> pd.DataFrame:
        market = _market(panel)
        five, fifteen, sixty = (aggregate(market, size) for size in (5, 15, 60))
        fixed = session_rules(five, market, minute_tape(market), 1 / 64)
        multi = multi_timeframe(five, fifteen, sixty)
        return _series_frame(fixed | multi)

    assert_causal(decisions, minute_prices, cut_points=5, seed=721)


def test_intermarket_causality(minute_prices: pd.DataFrame) -> None:
    """Change either market's future prints without changing prior I01 or I02 decisions."""
    panel = minute_prices.join(_ohlcv(pd.DatetimeIndex(minute_prices.index)).add_prefix("es_"))

    def decisions(prices: pd.DataFrame) -> pd.DataFrame:
        bond = _market(prices.loc[:, list(OHLCV)])
        equity = _market(prices.filter(regex=r"^es_").rename(columns=lambda name: name[3:]))
        by_size = {
            f"I{i:02}": intermarket(
                aggregate(bond, size), bond.dates, aggregate(equity, size), equity.dates, size
            )
            for i, size in enumerate((15, 60), start=1)
        }
        return _series_frame(by_size)

    assert_causal(decisions, panel, cut_points=5, seed=887)


@pytest.mark.parametrize(("size", "hold"), [(15, 15), (60, 30)])
def test_intermarket_trigger_known_direction(size: int, hold: int) -> None:
    """A large ES rally and small Treasury selloff imply a Treasury short."""
    dates = pd.bdate_range("2018-01-03", periods=21, tz="UTC")
    starts = [
        pd.date_range(day + pd.Timedelta(hours=13), periods=5, freq=f"{size}min") for day in dates
    ]
    index = starts[0].append(starts[1:])
    es_history = np.where(np.arange(80) % 2 == 0, 0.003, -0.003)
    noise = np.where(np.arange(80) % 3 == 0, 0.00005, -0.00005)
    bond_history = -0.5 * es_history + noise
    outcomes = []
    for history, event in ((bond_history, -0.003), (es_history, 0.012)):
        returns = np.r_[history, [event, 0.0, 0.0, 0.0]].reshape(21, 4)
        closes = 100 * np.column_stack([np.ones(len(dates)), np.cumprod(1 + returns, axis=1)])
        outcomes.append(
            pd.DataFrame(
                {
                    "session": np.repeat(np.arange(len(dates)), 5),
                    "spell": 1,
                    "close": closes.ravel(),
                },
                index=index,
            )
        )
    signal = intermarket(outcomes[0], dates, outcomes[1], dates, size)
    assert signal.hold_minutes == hold
    assert signal.entry.loc[starts[-1][1]] == -1
    assert signal.entry.loc[: starts[-1][0]].eq(0).all()


def test_multiple_testing_known_answers() -> None:
    """Check exact stepdown, BH, lag-5 SE and stationary bootstrap behavior."""
    observed = np.array([3.0, 2.0, 1.0])
    bootstrap = np.array([[1.0, 0.0, 3.0], [2.0, 1.0, 0.0], [0.0, 2.5, 0.5], [0.0, 0.0, 0.0]])
    np.testing.assert_allclose(
        stepdown(observed, bootstrap, np.ones(3, dtype=bool)), [0.4, 0.6, 0.6]
    )
    np.testing.assert_allclose(
        bh(np.array([0.01, 0.04, 0.03, 1.0])), [0.04, 0.0533333333, 0.0533333333, 1]
    )
    assert newey_west_sd(np.array([[1.0], [-1.0]]))[0] == pytest.approx(np.sqrt(1 / 6))
    sample = stationary_indices(60, 500, 6)
    assert (sample == stationary_indices(60, 500, 6)).all()
    assert ((sample[:, :-1] + 1) % 60 == sample[:, 1:]).mean() == pytest.approx(0.80, abs=0.03)
    rng = np.random.default_rng(1)
    strong = np.column_stack([rng.normal(1, 0.5, 200), np.zeros(200), rng.normal(-1, 0.5, 200)])
    tests = family_tests(strong)
    assert tests.rw_reject.tolist() == [True, False, False]
    assert tests.q_bh[1] == 1
    assert tests.spa_best == 0
    assert tests.spa_p < 0.01
