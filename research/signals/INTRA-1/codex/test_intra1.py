"""Synthetic checks of close timing, causal inputs, walk-forward fits and study statistics."""

import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from typing import Final

import intra1 as study
import numpy as np
import pandas as pd
import pytest
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta import bars as ta_bars

ROOTS: Final = (*study.TREASURIES, *study.CROSS_ASSETS)
OHLCV: Final = ("open", "high", "low", "close", "volume")
FIELDS: Final = tuple(f"{root}_{field}" for root in ROOTS for field in OHLCV)
EMPTY_CAL: Final = study.Calendar(minutes={}, refund_weeks=frozenset())


def _schedule(dates: Sequence[date], ids: Sequence[int] | None = None) -> pd.DataFrame:
    return pd.DataFrame(
        {"front_id": 1 if ids is None else ids, "rolled": False}, index=pd.Index(list(dates))
    )


def _grid(dates: tuple[date, ...]) -> study.Grid:
    slots = np.arange(study.LAST_MINUTE - study.FIRST_MINUTE + 1, dtype=float)
    prices = np.repeat((100.0 + slots * 0.01)[None, :], len(dates), axis=0)
    return study.Grid(
        root="ZN",
        dates=dates,
        all_dates=dates,
        prices=prices,
        times=study._local_times(dates, study.DECISIONS),
        status=pd.Series("kept", index=dates),
    )


def _toy_panel(grid: study.Grid, horizon: int) -> study.Panel:
    raw = pd.DataFrame({"x": np.arange(len(grid.times), dtype=float)}, index=grid.times)
    return study.Panel(
        grid=grid,
        horizon=horizon,
        raw=raw,
        filled=raw.copy(),
        target_bp=study._target(grid, horizon),
    )


def _minute_bars(
    values: pd.DataFrame,
    session_date: pd.Series,
    ids: pd.Series,
) -> pd.DataFrame:
    raw = values.assign(
        ts=pd.DatetimeIndex(values.index) - pd.Timedelta(minutes=1),
        session_date=session_date.reindex(values.index),
        instrument_id=ids.reindex(values.index),
    )
    return ta_bars.minute_bars(raw)


def _market(times: pd.DatetimeIndex, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    closes = 120.0 + rng.normal(0.0, 0.02, (len(times), len(ROOTS))).cumsum(axis=0)
    volume = rng.uniform(250, 350, closes.shape)
    columns = np.stack([closes, closes + 2.0, closes - 2.0, closes, volume], axis=2)
    return pd.DataFrame(columns.reshape(len(times), len(FIELDS)), columns=FIELDS, index=times)


def test_all_raw_and_filled_inputs_are_causal() -> None:
    """Perturb and truncate completed bars, holding the registered session screen fixed."""
    dates = tuple(pd.bdate_range("2016-02-01", periods=76).date)
    schedule = _schedule(dates)
    fixed_grid = _grid(dates)
    minutes = np.arange(study.FIRST_MINUTE, study.LAST_MINUTE + 1, dtype=np.int64)
    times = study._local_times(dates, minutes)
    session_dates = pd.Series(np.repeat(dates, len(minutes)), index=times)
    ids = pd.Series(1, index=times)
    market = _market(times, 3)
    calendar = study.Calendar(
        minutes={"bls": {dates[-3]: (8 * 60 + 30,)}, "fedop": {dates[-2]: (11 * 60,)}},
        refund_weeks=frozenset((study._monday(dates[-4]),)),
    )

    def features(data: pd.DataFrame) -> pd.DataFrame:
        tapes = {
            root: study.pack_tape(
                _minute_bars(
                    data.loc[:, [f"{root}_{field}" for field in OHLCV]].set_axis(
                        OHLCV,
                        axis=1,
                    ),
                    session_dates,
                    ids,
                ),
                schedule,
                with_state=root == "ZN",
            )
            for root in ROOTS
        }
        grid = replace(fixed_grid, prices=tapes["ZN"].prices)
        panels = study.build_panels(tapes, grid, calendar)
        return pd.concat(
            {
                (h, name): frame
                for h, panel in panels.items()
                for name, frame in (("raw", panel.raw), ("filled", panel.filled))
            },
            axis=1,
        )

    assert_causal(features, market, cut_points=4, seed=study.SEED)
    cutoff = study._local_times((dates[-4],), np.array([10 * 60], dtype=np.int64))[0]
    expected = features(market)
    after = times > cutoff
    changed = market.copy()
    changed.loc[after] = _market(times[after], 11).to_numpy() * 1.37
    actual = features(changed)
    pd.testing.assert_frame_equal(expected.loc[:cutoff], actual.loc[:cutoff], check_exact=True)
    assert expected.loc[cutoff].notna().all()
    assert len(expected.columns) == 4 * 70


def test_session_screen_uses_close_times_coverage_and_the_dated_front() -> None:
    """A roll and a short session drop, while exact 90% coverage keeps a full-day session."""
    dates = tuple(pd.bdate_range("2016-03-10", periods=7).date)
    schedule = _schedule(dates, ids=(1, 1, 1, 2, 2, 2, 2))
    full = np.arange(study.ANCHOR + 1, study.MARK + 1, dtype=np.int64)
    clocks = (full, full[41:], full[:-90], full, full[:0], full[40:], full)
    times = pd.DatetimeIndex(
        np.concatenate(
            [
                study._local_times((day,), clock).asi8
                for day, clock in zip(dates, clocks, strict=True)
            ]
        ),
        tz="UTC",
    )
    lengths = [len(clock) for clock in clocks]
    days = pd.Series(np.repeat(dates, lengths), index=times)
    ids = pd.Series(np.repeat(schedule["front_id"].to_numpy(), lengths), index=times)
    values = pd.DataFrame(110.0, index=times, columns=OHLCV)
    tape = study.pack_tape(_minute_bars(values, days, ids), schedule, with_state=True)
    grid = study.make_grid("ZN", tape, schedule)
    assert grid.status.tolist() == [
        "kept",
        "low_coverage",
        "half_day",
        "roll",
        "no_day_bars",
        "kept",
        "kept",
    ]
    assert grid.dates == (dates[0], dates[5], dates[6])
    assert grid.times[0] == pd.Timestamp("2016-03-10 13:30", tz="UTC")
    assert grid.times[study.N_SLOTS] == pd.Timestamp("2016-03-17 12:30", tz="UTC")
    assert np.isnan(tape.prior_mark[3])
    assert np.isnan(tape.prior_mark[5])
    assert tape.prior_mark[6] == pytest.approx(110.0)


@pytest.mark.parametrize(("horizon", "first_history"), [(15, 4), (30, 7)])
def test_label_and_previous_target_have_distinct_availability(
    horizon: int,
    first_history: int,
) -> None:
    """A label fills next close, and only its completed value can enter short history."""
    grid = _grid((date(2016, 1, 4), date(2016, 1, 5)))
    label = study._target(grid, horizon)
    fill = grid.prices[0, study.SLOT_COLS[0] + 1]
    exit_price = grid.prices[0, study.SLOT_COLS[0] + 1 + horizon]
    expected = (exit_price / fill - 1.0) * 1e4 / 6.3
    assert label[0, 0] == pytest.approx(expected, abs=1e-14)
    past = study._history(grid, label, horizon)["prev_target_h"]
    assert np.isnan(past[:, :first_history]).all()
    np.testing.assert_array_equal(past[:, first_history:], label[:, :-first_history])
    altered = grid.prices.copy()
    altered[:, study.SLOT_COLS[0] + 2 + horizon] *= 1.02
    np.testing.assert_array_equal(
        study._target(replace(grid, prices=altered), horizon)[:, 0], label[:, 0]
    )


def test_event_boundaries_and_session_local_fill() -> None:
    """Scheduled events at t and t+h+1 have distinct clock and flag readings."""
    day, other = date(2016, 5, 11), date(2016, 5, 12)
    grid = _grid((day, other))
    calendar = study.Calendar(
        minutes={"bls": {day: (510,)}, "fedop": {day: (526,)}},
        refund_weeks=frozenset((study._monday(day),)),
    )
    clock = study._clock_features(grid, calendar, 15)
    assert clock["to_bls"][0, 0] == clock["since_bls"][0, 0] == 0
    assert clock["to_fedop"][0, 0] == 16
    np.testing.assert_array_equal(clock["evt_in_h"][:, :2], [[0, 1], [0, 0]])
    assert clock["since_fedop"][1, 0] == 480
    assert clock["days_to_me"][0, 0] == 1
    assert clock["refund_wk"][1, 0] == 1
    raw = pd.DataFrame({"x": np.nan}, index=grid.times)
    raw.loc[grid.times[1], "x"] = 4.0
    filled = study._fill_sessions(raw, grid)["x"]
    assert pd.isna(filled.iloc[0])
    assert filled.iloc[study.N_SLOTS - 1] == pytest.approx(4.0)
    assert filled.iloc[study.N_SLOTS :].isna().all()


def test_every_walk_forward_fit_ignores_predicted_and_later_years() -> None:
    """Perturb all future features and labels and check fit inputs and training thresholds."""
    dates = (
        date(2015, 12, 30),
        date(2015, 12, 31),
        date(2016, 1, 4),
        date(2016, 12, 30),
        date(2017, 1, 3),
        date(2017, 12, 29),
        date(2018, 1, 2),
        date(2018, 12, 31),
    )
    grid = _grid(dates)
    panel = _toy_panel(grid, 30)
    rng = np.random.default_rng(study.SEED)
    labels = rng.normal(size=(len(dates), study.N_SLOTS))
    labels[0, 0] = np.nan
    panel = replace(panel, target_bp=labels)
    spec = study.Spec(model="M1", value=1)
    for year in study.YEARS:
        comes_later = np.asarray([day.year >= year for day in dates], dtype=bool)
        future_rows = np.repeat(comes_later, study.N_SLOTS)
        changed = labels.copy()
        changed[comes_later] = rng.normal(50.0, 100.0, changed[comes_later].shape)
        features = panel.filled.copy()
        features.loc[future_rows] *= 1000.0
        fold = study.annual_fold(panel, year)
        perturbed = study.annual_fold(replace(panel, filled=features, target_bp=changed), year)
        assert fold.audit["n_train"] == int((~future_rows).sum()) - 1
        assert date.fromisoformat(fold.audit["training_last"]).year == year - 1
        assert pd.Timestamp(fold.audit["label_ready_last_utc"]) < pd.Timestamp(
            fold.audit["cutoff_utc"]
        )
        np.testing.assert_array_equal(fold.train_x, perturbed.train_x)
        np.testing.assert_array_equal(fold.train_y, labels[~comes_later].ravel()[1:])
        np.testing.assert_array_equal(fold.train_y, perturbed.train_y)
        np.testing.assert_array_equal(fold.test_rows, perturbed.test_rows)
        assert fold.train_x.dtype == np.float32
        base, _ = study.chosen_forecast((fold,), spec, len(grid.times))
        after, _ = study.chosen_forecast((perturbed,), spec, len(grid.times))
        np.testing.assert_array_equal(base.threshold_bp, after.threshold_bp)


def test_trade_rule_respects_busy_intervals_flat_time_and_flat_days() -> None:
    """Hand-check threshold equality, one position, delayed closes and zero-trade days."""
    grid = _grid((date(2016, 1, 4), date(2016, 1, 5), date(2016, 1, 6)))
    panel = _toy_panel(grid, 30)
    forecast = np.zeros(len(grid.times))
    forecast[[0, 6, 7, study.N_SLOTS - 2, study.N_SLOTS - 1]] = [0.25, 0.26, -0.50, 0.4, 1.0]
    threshold = np.full_like(forecast, 0.25)
    ledger = study.trade_ledger(panel, forecast, threshold)
    slots = np.array([0, 7, study.N_SLOTS - 2])
    np.testing.assert_array_equal(ledger.rows, slots)
    np.testing.assert_array_equal(ledger.side, [1, -1, 1])
    np.testing.assert_allclose(ledger.gross_bp, ledger.side * panel.target_bp[0, slots])
    assert ledger.missing_entry == 0
    stats = study.money_statistics(panel, ledger, 0.25, 0.25)
    assert stats["pnl_sessions"] == 3
    assert stats["daily_net_mean_rt"] == pytest.approx((ledger.gross_bp / 0.25 - 1.0).sum() / 3)
    assert stats["trades_per_day"] == pytest.approx(1.0)
    assert stats["order_turnover_dv01_usd_per_day"] == pytest.approx(6000.0)


def test_missing_exit_preserves_entry_and_excludes_incomplete_day_from_pnl() -> None:
    """An unavailable exit does not erase an entry or free the sleeve prematurely."""
    grid = _grid((date(2016, 1, 4), date(2016, 1, 5)))
    prices = grid.prices.copy()
    prices[0, study.SLOT_COLS[0] + 1] = np.nan
    prices[0, study.SLOT_COLS[1] + 1 + 15] = np.nan
    panel = _toy_panel(replace(grid, prices=prices), 15)
    forecast = np.ones(len(grid.times))
    forecast[study.N_SLOTS :] = 0.0
    ledger = study.trade_ledger(panel, forecast, np.full_like(forecast, 0.5))
    assert ledger.missing_entry == 1
    np.testing.assert_array_equal(ledger.rows, [1])
    assert np.isnan(ledger.gross_bp[0])
    stats = study.money_statistics(panel, ledger, 0.25, 0.25)
    assert stats["unpriced_exits"] == 1
    assert stats["pnl_sessions"] == 1
    assert stats["daily_net_mean_rt"] == pytest.approx(0.0)


def test_session_bootstrap_reranks_exact_ties() -> None:
    """Weighted ranks equal explicit duplication, including tie groups and omitted days."""
    y = np.array([0.0, 0.0, -1.0, 1.0, 1.0, 0.0])
    x = np.array([1.0, 1.0, 0.0, -1.0, 2.0, 2.0])
    ids = np.repeat(np.arange(3), 2)
    counts = np.array([[1, 1, 1], [0, 1, 2], [2, 0, 1]], dtype=np.int32)
    actual = study.bootstrap_rank_correlations(y, x[:, None], ids, counts)[:, 0]
    expected = []
    for weights in counts:
        repeats = weights[ids]
        expected.append(spearmanr(np.repeat(y, repeats), np.repeat(x, repeats)).statistic)
    np.testing.assert_allclose(actual, expected, atol=1e-14)
    draws = study.session_block_counts(11, draws=13)
    np.testing.assert_array_equal(draws.sum(axis=1), np.full(13, 11))
    np.testing.assert_array_equal(draws, study.session_block_counts(11, draws=13))


def test_block_f_uses_previous_front_and_independent_publication_cutoffs() -> None:
    """Late IV leaves gamma missing for that expiry without blocking timely near-ATM OI."""
    prior, day = date(2016, 3, 11), date(2016, 3, 14)
    schedule = _schedule((prior, day))
    early = pd.Timestamp("2016-03-14 12:19:00", tz="UTC")
    late = early + pd.Timedelta(minutes=2)
    expiry = pd.Timestamp("2016-03-23 17:00:00", tz="UTC")
    oi = pd.DataFrame(
        {
            "trade_date": prior,
            "option_root": "OZN",
            "series": ["a", "a", "b", "b", "a", "a"],
            "expiry_at": expiry,
            "underlying_id": [1, 1, 1, 1, 2, 1],
            "side": ["C", "P", "C", "C", "C", "C"],
            "strike_px": [100, 101, 100, 100, 100, 102],
            "future_settle_px": 100.0,
            "available_at": [early, early, early, late, early, early],
            "definition_at": early,
            "future_settle_at": early,
            "open_interest": [10, 5, 2, 50, 40, 30],
        }
    )
    iv = pd.DataFrame(
        {
            "trade_date": prior,
            "option_root": "OZN",
            "series": ["a", "b"],
            "expiry_at": expiry,
            "underlying_id": 1,
            "available_at": [early, late],
            "atm_iv_ann": 0.08,
            "time_to_expiry_days": 20.0,
        }
    )
    panel = _toy_panel(_grid((prior, day)), 15)
    daily = study.option_snapshots(oi, iv, schedule)
    joined = study.with_options(panel, daily)
    cols = list(study.OPTION_FEATURES)
    assert joined.raw.loc[:, cols].iloc[: study.N_SLOTS].isna().all().all()
    total, imbalance, gamma = joined.raw.loc[:, cols].iloc[study.N_SLOTS]
    sqrt_var = 0.08 * math.sqrt(20.0 / 365.0)
    d_call = 0.5 * sqrt_var
    d_put = math.log(100.0 / 101) / sqrt_var + d_call
    expected_gamma = (10 * math.exp(-0.5 * d_call**2) + 5 * math.exp(-0.5 * d_put**2)) / (
        math.sqrt(2 * math.pi) * 100.0 * sqrt_var
    )
    assert (total, imbalance, gamma) == pytest.approx((17.0, 7.0, expected_gamma))
    iv.loc[:, "available_at"] = late
    assert study.option_snapshots(oi, iv, schedule)[cols[-1]].isna().all()


def test_cached_boost_permutations_match_full_public_predict() -> None:
    """Caching unaffected component trees preserves each permuted prediction exactly."""
    rng = np.random.default_rng(4)
    matrix = rng.normal(size=(140, 4)).astype(np.float32)
    target = matrix[:, 0].astype(float) + matrix[:, 1] * 0.5
    model = HistGradientBoostingRegressor(
        max_depth=3, max_iter=12, min_samples_leaf=5, early_stopping=False, random_state=study.SEED
    )
    model.fit(matrix, target)
    valid = rng.uniform(size=len(matrix)) > 0.2
    cached = study._permutation_predictor(model, matrix, valid)
    order = rng.permutation(len(matrix))
    for feature in range(matrix.shape[1]):
        changed = matrix.copy()
        changed[:, feature] = matrix[order, feature]
        np.testing.assert_array_equal(cached(feature, order), model.predict(changed[valid]))
