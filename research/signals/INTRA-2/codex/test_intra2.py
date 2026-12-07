"""Known-answer tests for the INTRA-2 calendar, fitting and trading paths."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest
from intra2 import (
    CROSS,
    DURATION,
    EVENT_TYPES,
    FEATURES,
    MINUTE,
    Event,
    EventType,
    Market,
    Standardizer,
    _matrix_summary,
    assemble_features,
    event_frame,
    feature_block,
    outcomes,
    pnl,
    select_events,
    walk_forward,
)
from pandas.testing import assert_frame_equal, assert_series_equal

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta import bars as tabars


def _event(day: date, hour: int, minute: int, kind: EventType = "bls") -> Event:
    label = {"bls": "cpi", "auction": "10-Year", "fomc": "fomc"}[kind]
    ny = datetime.combine(day, time(hour, minute), tabars.NY)
    return Event(e=pd.Timestamp(ny).tz_convert("UTC"), type=kind, kind=label)


def _market(days: Sequence[date]) -> Market:
    front = dict.fromkeys(days, 42)
    raw = []
    for j, day in enumerate(days):
        evening = datetime.combine(day - timedelta(days=1), time(18), tabars.NY)
        afternoon = datetime.combine(day, time(15, 5), tabars.NY)
        index = pd.date_range(evening, afternoon, freq="min").tz_convert("UTC")
        wave = np.sin(np.arange(len(index)) / (2.0 + j / 2.0))
        price = 100.0 + np.arange(len(index)) / 1_000 + wave / 500
        raw.append(
            pd.DataFrame(
                {
                    "ts": index,
                    "session_date": day,
                    "instrument_id": 42,
                    "open": price,
                    "high": price + 0.01,
                    "low": price - 0.01,
                    "close": price,
                    "volume": np.abs(wave) * 100 + j * 10 + 50,
                }
            )
        )
    bars = tabars.minute_bars(tabars.front_only(pd.concat(raw), front))
    return Market(bars=bars, front=front)


def _panel(calendar: pd.DataFrame, markets: Mapping[str, Market]) -> pd.DataFrame:
    blocks = [feature_block(calendar, markets[root], root)[1] for root in (*DURATION, *CROSS)]
    return assemble_features(calendar, blocks)


def test_event_bar_clock_and_pnl_sign() -> None:
    """Name each bar start explicitly and reconcile short, long, and flat P&L."""
    day = date(2018, 6, 1)
    event = _event(day, 8, 30)
    assert event.e == pd.Timestamp("2018-06-01 12:30", tz="UTC")
    calendar = event_frame([event])
    market = _market([day])
    prices = {
        -30: 102.0,
        -1: 100.0,
        0: 97.0,
        1: 99.0,
        2: 101.0,
        3: 91.0,
        16: 110.0,
        17: 98.0,
        18: 120.0,
        32: 103.0,
        33: 86.0,
    }
    known = pd.Series({event.e + (offset + 1) * MINUTE: price for offset, price in prices.items()})
    close = known.reindex(market.bars.index).combine_first(market.bars["close"])
    market = replace(market, bars=market.bars.assign(close=close))
    used = feature_block(calendar, market, "ZN")[0].iloc[0]
    labels = outcomes(calendar, market, "ZN").iloc[0]
    assert used["rx_ZN"] == pytest.approx((1 - 99 / 100) * 10_000 / 6.3)
    assert used["pre30_ZN"] == pytest.approx((1 - 100 / 102) * 10_000 / 6.3)
    assert labels["y_15"] == pytest.approx((1 - 98 / 101) * 10_000 / 6.3)
    assert labels["y_30"] == pytest.approx((1 - 103 / 101) * 10_000 / 6.3)
    assert labels["late_y_15"] == pytest.approx((1 - 120 / 91) * 10_000 / 6.3)

    forecast = pd.DataFrame(
        {
            "forecast_bp": [1.0, -1.0, 0.25],
            "target_bp": [0.25, 0.25, 1.0],
            "primary_threshold_bp": [0.5] * 3,
        },
    )
    ledger = pnl(forecast, 0.125)
    assert ledger["side_yield"].tolist() == [1.0, -1.0, 0.0]
    assert ledger["gross_rt"].tolist() == [2.0, -2.0, 0.0]
    assert ledger["net_rt"].tolist() == [1.0, -3.0, 0.0]
    assert pnl(forecast, 0.125, cost_multiple=2.0)["net_rt"].tolist() == [0.0, -4.0, 0.0]


def test_overlap_last_bar_roll_and_short_session() -> None:
    """Keep touching holding windows and the 14:59 bar, and skip overlapping holds."""
    days = [date(2018, 6, day) for day in (4, 5, 6, 7)]
    calendar = event_frame(
        [
            _event(days[0], 12, 30, "fomc"),
            _event(days[0], 12, 59, "auction"),
            _event(days[0], 13, 0, "auction"),
            _event(days[1], 14, 27, "fomc"),
            _event(days[1], 14, 28, "fomc"),
            _event(days[2], 8, 30),
            _event(days[3], 8, 30),
        ]
    )
    market = _market(days)
    regular = market.bars.loc[
        market.bars["session_date"].ne(days[3]) | market.bars["tod_ny"].lt(13 * 60 + 16)
    ]
    market = replace(market, bars=regular, roll_days=frozenset({days[2]}))
    labels = outcomes(calendar, market, "ZN")
    audit = select_events(calendar, market, labels)
    assert audit["kept"].tolist() == [True, False, True, True, False, False, False]
    assert audit["drop_reason"].tolist() == [
        "",
        "overlap",
        "",
        "",
        "late_exit",
        "roll_day",
        "half_day",
    ]
    assert labels["late_y_30"].isna().iloc[3]


@pytest.mark.parametrize(
    ("missing_start_offset", "reason"),
    [(0, "missing_reaction"), (2, "missing_fill"), (17, "missing_exit")],
)
def test_required_zn_minutes_stay_missing(missing_start_offset: int, reason: str) -> None:
    """Reject a missing anchor, fill or either exit on the common ZN sample."""
    day = date(2018, 7, 11)
    event = _event(day, 8, 30)
    calendar = event_frame([event])
    market = _market([day])
    missing_close = event.e + (missing_start_offset + 1) * MINUTE
    market = replace(market, bars=market.bars.drop(missing_close))
    audit = select_events(calendar, market, outcomes(calendar, market, "ZN"))
    assert audit["drop_reason"].tolist() == [reason]


def test_all_inputs_are_causal() -> None:
    """Corrupt every later OHLCV value, then check the repo's truncation test as well."""
    days = [date(2018, 7, day) for day in (9, 10, 11, 12, 13)]
    calendar = event_frame(
        [release for day in days for release in (_event(day, 8, 30), _event(day, 13, 0, "auction"))]
    )
    market = _market(days)
    roots = (*DURATION, *CROSS)
    base = _panel(calendar, dict.fromkeys(roots, market))
    decision = pd.DatetimeIndex(calendar["e"])[4] + 2 * MINUTE
    later = market.bars.index > decision
    fields = ["open", "high", "low", "close", "volume"]
    rng = np.random.default_rng(27)
    corrupted = {}
    for root in roots:
        bars = market.bars.copy()
        bars.loc[later, fields] = rng.uniform(10.0, 500.0, size=(int(later.sum()), len(fields)))
        corrupted[root] = replace(market, bars=bars)
    earlier = calendar["e"] + 2 * MINUTE <= decision
    assert_frame_equal(base.loc[earlier], _panel(calendar, corrupted).loc[earlier])

    def factor_frame(bars: pd.DataFrame) -> pd.DataFrame:
        panel = _panel(calendar, dict.fromkeys(roots, replace(market, bars=bars)))
        return panel.set_axis(pd.DatetimeIndex(calendar["e"]) + 2 * MINUTE)

    assert tuple(base.columns) == FEATURES
    assert_causal(factor_frame, market.bars)


def test_other_root_carry_is_asof_within_session() -> None:
    """Carry an older same-session close, and map an unavailable feature to z=0."""
    day = date(2018, 6, 1)
    prior = day - timedelta(days=1)
    event = _event(day, 8, 30)
    calendar = event_frame([event])
    market = _market([prior, day])
    decision = event.e + 2 * MINUTE
    missing = replace(market, bars=market.bars.drop(decision))
    raw, carried = feature_block(calendar, missing, "ES")
    endpoints = market.bars["close"].reindex([decision - MINUTE, event.e]).to_numpy(dtype=float)
    previous_close, anchor = endpoints
    assert raw["rx_ES"].isna().iloc[0]
    assert carried.loc[0, "rx_ES"] == pytest.approx(np.log(previous_close / anchor) * 1e4)
    later_only = replace(
        market,
        bars=market.bars.loc[
            (market.bars.index >= decision) | market.bars["session_date"].eq(prior)
        ],
    )
    _, unavailable = feature_block(calendar, later_only, "ES")
    z = Standardizer.fit(pd.DataFrame({"rx_ES": [-10.0, 10.0], "pre30_ES": [-5.0, 5.0]}))
    assert z.transform(unavailable).to_numpy(dtype=float)[0].tolist() == [0.0, 0.0]


def test_pre30_zn_uses_asof_bar_and_summary_uses_filled_input() -> None:
    """Recover a missing e-30 close and retain its missingness in the audit column."""
    day = date(2018, 8, 28)
    event = _event(day, 13, 0, "auction")
    calendar = event_frame([event])
    market = _market([day])
    market = replace(market, bars=market.bars.drop(event.e - 29 * MINUTE))
    raw, filled = zip(
        *(feature_block(calendar, market, r) for r in (*DURATION, *CROSS)), strict=True
    )
    start, end = market.bars.loc[[event.e - 30 * MINUTE, event.e], "close"]
    expected_bp = (1.0 - end / start) * 1e4 / DURATION["ZN"]
    before = assemble_features(calendar, raw)
    after = assemble_features(calendar, filled)
    assert before["pre30_ZN"].isna().iloc[0]
    assert after.loc[0, "pre30_ZN"] == pytest.approx(expected_bp)
    summary = _matrix_summary(calendar, before, after).set_index("input").loc["pre30_ZN"]
    assert summary["n"] == 1
    assert summary["mean"] == pytest.approx(expected_bp)
    assert summary["share_missing"] == 1.0
    assert summary["share_missing_after_bar_carry"] == 0.0


def test_rv60_uses_simple_yield_moves_and_asof_endpoints() -> None:
    """Use missing-endpoint sessions in the same-clock median during warm-up."""
    days = [date(2018, 7, day) for day in (9, 10, 11)]
    events = [_event(day, 8, 30) for day in days]
    first, second, last = (event.e for event in events)
    prices = pd.Series(
        {
            first - 60 * MINUTE: 100.0,
            first: 110.0,
            second - 61 * MINUTE: 100.0,
            second - MINUTE: 120.0,
            last - 61 * MINUTE: 200.0,
            last - 45 * MINUTE: 180.0,
            last - MINUTE: 216.0,
            last + MINUTE: 1_000.0,
        }
    )
    market = _market(days)
    market = replace(market, bars=market.bars.loc[prices.index].assign(close=prices))
    raw, filled = feature_block(event_frame(events), market, "ZN")
    assert raw["rv60_rel"].isna().all()
    assert pd.isna(filled.loc[0, "rv60_rel"])
    assert filled.loc[1, "rv60_rel"] == pytest.approx(0.2 / 0.1)
    assert filled.loc[2, "rv60_rel"] == pytest.approx(np.hypot(0.1, 0.2) / 0.15)


def test_reaction_volume_counts_missing_minutes_as_zero() -> None:
    """Count no prints as zero volume, and keep absent sessions missing."""
    days = [date(2018, 7, day) for day in (9, 10, 11, 12, 13)]
    events = [_event(day, 8, 30) for day in days]
    first, second, _, fourth, last = (event.e for event in events)
    volumes = pd.Series(
        {
            first + MINUTE: 10.0,
            first + 2 * MINUTE: 30.0,
            second + MINUTE: 80.0,
            last + MINUTE: 30.0,
            last + 2 * MINUTE: 30.0,
        }
    )
    no_prints = [second + 2 * MINUTE, fourth + MINUTE, fourth + 2 * MINUTE]
    market = _market([day for day in days if day != days[2]])
    bars = market.bars.drop(no_prints)
    market = replace(market, bars=bars.assign(volume=volumes.combine_first(bars["volume"])))
    _, filled = feature_block(event_frame(events), market, "ZN")
    assert pd.isna(filled.loc[0, "vol_rx_rel"])
    assert filled.loc[1, "vol_rx_rel"] == pytest.approx(80.0 / 40.0)
    assert pd.isna(filled.loc[2, "vol_rx_rel"])
    assert filled.loc[3, "vol_rx_rel"] == 0.0
    assert filled.loc[4, "vol_rx_rel"] == pytest.approx(60.0 / 40.0)


def test_walk_forward_uses_only_preyear_events_and_available_labels() -> None:
    """Check every fit's cutoff and perturb held-out features and outcomes across years."""
    calendar = event_frame(
        [
            _event(date(year, 1, day), 8, 30, kind)
            for year in range(2013, 2019)
            for day, kind in enumerate(EVENT_TYPES * 2, start=7)
        ]
        + [_event(date(2015, 12, 31), 23, 50)]
    )
    values = np.arange(len(calendar), dtype=float)
    frame = calendar.assign(rx_ZN=np.cos(values), y_30=np.sin(values), late_y_30=np.sin(values))
    result = walk_forward(frame, 30, 0.1, ("rx_ZN",))
    label_ready = frame["e"] + 33 * MINUTE
    assert [fit.predicted_year for fit in result.fits] == [2016, 2017, 2018]
    for fit in result.fits:
        year = fit.predicted_year
        cutoff = _event(date(year, 1, 1), 0, 0).e
        expected = frame["year"].lt(year) & label_ready.lt(cutoff)
        assert fit.n_train == int(expected.sum())
        assert pd.Timestamp(fit.last_train_event_utc) < cutoff
        assert pd.Timestamp(fit.last_train_label_close_utc) == label_ready.loc[expected].max()
        assert pd.Timestamp(fit.last_train_label_close_utc) < cutoff
        for kind in EVENT_TYPES:
            targets = frame.loc[expected & frame["type"].eq(kind), "y_30"].to_numpy(dtype=float)
            assert fit.type_target_sd_bp[kind] == pytest.approx(np.std(targets, ddof=0))

    corrupted = frame.assign(
        rx_ZN=frame["rx_ZN"].where(frame["year"].le(2016), 10_000.0),
        y_30=frame["y_30"].where(label_ready.lt(_event(date(2016, 1, 1), 0, 0).e), 99_000.0),
    )
    first = walk_forward(corrupted, 30, 0.1, ("rx_ZN",), years=(2016,))
    assert first.fits[0] == result.fits[0]
    assert_series_equal(
        first.rows["forecast_bp"], result.rows.loc[result.rows["year"].eq(2016), "forecast_bp"]
    )
