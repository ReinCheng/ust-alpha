"""Known answers for SWSP-1's execution clock, features, hedge and accounting."""

from datetime import UTC

import numpy as np
import pandas as pd
import pytest
from screen_b15_codex import (
    COUPON_KEYS,
    DV01_USD,
    STIR_DV01_USD,
    TREASURY_SQL,
    VARIANTS,
    Market,
    Orders,
    Strip,
    _schedule_ticket,
    _with_utc_day,
    coupon_inventory,
    dealer_asof,
    entry_slot,
    exit_slot,
    independent_episodes,
    mark_pnl,
    mark_times,
    p_holm,
    signal_side,
    spread_asof,
    spread_pnl_bp,
    strip_contracts_per_delivery,
    strip_fill_cost_bp,
)

from ustalpha.data._duckdb import connect_utc
from ustalpha.eval.lookahead import assert_causal


def test_clock_new_york_and_strict_input_boundary() -> None:
    """A 15:00 publication misses its own mark and DST changes the UTC mark hour."""
    days = pd.DatetimeIndex(["2016-03-11", "2016-03-14", "2016-03-15"], tz=UTC)
    marks = mark_times(days)
    assert marks.strftime("%H:%M").tolist() == ["20:00", "19:00", "19:00"]
    assert entry_slot(marks, marks[0], marks[0] - pd.Timedelta(seconds=1)) == 0
    assert entry_slot(marks, marks[0], marks[0]) == 1
    assert entry_slot(marks, marks[0], marks[0], delay=1) == 2
    assert entry_slot(marks[1:], marks[0], marks[0]) == 0
    with pytest.raises(ValueError, match="future publication"):
        entry_slot(marks, marks[0], marks[1])


def test_clock_uses_completed_minute_and_c1_fallback() -> None:
    """Reject the 15:00 opening bar and use the last completed print since 14:00."""
    with connect_utc() as con:
        con.execute(
            """
            CREATE TABLE rates_1m AS
            SELECT 'ZF' AS root, 2016 AS year, day AS session_date, bar AS ts,
                bar + INTERVAL 1 MINUTE AS available_at, 7 AS instrument_id, 'ZFH6' AS symbol,
                price AS close, false AS degraded
            FROM (VALUES
                (DATE '2016-03-11', TIMESTAMPTZ '2016-03-11 19:58:00+00', 101.0),
                (DATE '2016-03-11', TIMESTAMPTZ '2016-03-11 19:59:00+00', 102.0),
                (DATE '2016-03-11', TIMESTAMPTZ '2016-03-11 20:00:00+00', 999.0),
                (DATE '2016-03-14', TIMESTAMPTZ '2016-03-14 18:52:00+00', 103.0),
                (DATE '2016-03-14', TIMESTAMPTZ '2016-03-14 19:00:00+00', 999.0),
                (DATE '2016-03-15', TIMESTAMPTZ '2016-03-15 00:30:00+00', 999.0),
                (DATE '2016-03-15', TIMESTAMPTZ '2016-03-15 17:59:00+00', 101.0)
            ) AS bars(day, bar, price)
            """
        )
        marks = con.execute(
            TREASURY_SQL,
            {
                "start_day": pd.Timestamp("2016-03-11").date(),
                "end_day": pd.Timestamp("2016-03-15").date(),
                "start_at": pd.Timestamp("2016-03-11", tz=UTC),
                "end_at": pd.Timestamp("2016-03-16", tz=UTC),
            },
        ).df()
    assert marks["close_px"].tolist() == [102.0, 103.0]
    assert marks["eligible_minutes"].tolist() == [2, 1]


def test_utc_convention_for_duckdb_nanosecond_releases() -> None:
    """Interpret DuckDB's naive nanosecond timestamp representation as UTC at the read boundary."""
    frame = pd.DataFrame(
        {
            "day": pd.to_datetime(["2016-03-10"]),
            "available_at": pd.to_datetime(["2016-03-11 20:00"]),
        }
    )
    adapted = _with_utc_day(frame)
    assert adapted.loc[0, "available_at"] == pd.Timestamp("2016-03-11 20:00", tz=UTC)


def test_spread_z_uses_the_latest_available_and_its_prior_window() -> None:
    """Three prior bp marks have mean 2 and sample SD 1, even after a late prior release."""
    dates = pd.date_range("2010-07-01", periods=5, tz=UTC)
    releases = dates + pd.to_timedelta([0, 0, 2, 0, 0], unit="D")
    src = pd.DataFrame(
        {"day": dates, "available_at": releases, "spread_bp": [1.0, 2.0, 3.0, 0.5, 20.0]}
    )
    cutoffs = pd.DatetimeIndex([dates[3], dates[4] - pd.Timedelta(nanoseconds=1), dates[4]])
    view = spread_asof(src, cutoffs, window=3)
    assert view["z"].iloc[:2].isna().all()
    assert view["z"].iloc[-1] == pytest.approx(
        (20 - (2 + 3 + 0.5) / 3) / np.std([2, 3, 0.5], ddof=1)
    )
    assert view["latest_at"].iloc[-1] == dates[4]

    src.loc[4, "available_at"] = dates[4] + pd.Timedelta(days=1)
    state = spread_asof(src, dates, window=3)
    assert state["z"].iloc[-1] == pytest.approx(-1.5)
    assert state["latest_at"].iloc[-1] == dates[4]
    assert state["observed_on"].iloc[-1] == dates[3]


def test_dealer_coupon_buckets_and_median_restart() -> None:
    """A new break needs 52 comparable priors, and above/below/equal states are strict."""
    weeks = pd.date_range("2010-06-02", periods=106, freq="W-WED", tz=UTC)
    releases = weeks + pd.Timedelta(days=8, hours=20, minutes=15)
    raw = pd.DataFrame(
        {
            "day": weeks,
            "available_at": releases,
            "value_usd_mn": [*range(52), 80, *range(52), -10],
            "series_break": ["SBP2013"] * 53 + ["SBN2013"] * 53,
        }
    )
    cutoffs = pd.DatetimeIndex(
        [releases[52] - pd.Timedelta(seconds=1), releases[52], releases[53], releases[-1]]
    )
    state = dealer_asof(raw, cutoffs)
    np.testing.assert_allclose(state["condition"], [np.nan, 1.0, np.nan, -1.0])
    assert signal_side([-1.5, 1.5, 1.5, -1.5], [1, -1, 0, np.nan]).tolist() == [1, -1, 0, 0]
    assert signal_side([-1.5, 1.5], None).tolist() == [1, -1]

    bucket_rows = [
        {
            "day": weeks[j],
            "available_at": releases[j],
            "value_usd_mn": float(i + 1),
            "series_break": segment,
            "keyid": key,
        }
        for j, (segment, keys) in enumerate(COUPON_KEYS.items())
        for i, key in enumerate((*keys, "PDPOSGST-TOT"))
    ]
    report = coupon_inventory(pd.DataFrame(bucket_rows))
    assert report["value_usd_mn"].tolist() == [10.0, 21.0, 21.0]


def test_features_are_causal_by_publication_timestamp() -> None:
    """Corrupt and truncate future publications without changing earlier Friday inputs."""
    weeks = pd.date_range("2010-06-02", periods=95, freq="W-WED", tz=UTC)
    releases = weeks + pd.Timedelta(days=8, hours=20, minutes=15)
    series = np.arange(len(weeks), dtype=float)
    frame = pd.DataFrame(
        {
            "day": weeks,
            "spread_bp": series**2,
            "value_usd_mn": series,
            "series_break": "SBP2013",
        },
        index=releases,
    )

    def features(data: pd.DataFrame) -> pd.DataFrame:
        cutoffs = pd.DatetimeIndex(data.index)
        source = data.assign(available_at=cutoffs)
        return pd.DataFrame(
            {
                "z": spread_asof(source, cutoffs, window=8)["z"],
                "condition": dealer_asof(source, cutoffs, window=8)["condition"],
            },
            index=cutoffs,
        )

    assert_causal(features, frame)


@pytest.mark.parametrize(("quarters", "size"), [(20, 6), (8, 15)])
def test_dv01_and_strip_tick_cost(quarters: int, size: int) -> None:
    """Allocate USD 3,000/bp across deliveries and charge the tick and fee at every fill."""
    quantity = strip_contracts_per_delivery(quarters)
    assert quantity == size
    assert quantity * quarters * STIR_DV01_USD == DV01_USD
    ticks_px = np.full(quarters, 0.005)
    ticks_px[0] = 0.0025
    expected_bp = ((quarters - 1) * 0.5 + 0.25) / quarters + 2.50 / 25
    assert 2 * strip_fill_cost_bp(ticks_px) == pytest.approx(expected_bp)


def test_spread_pnl_sign_and_parallel_move() -> None:
    """Treasury price up and short-strip prices down add on widening."""
    # Treasury quote rises 0.1 on a 5 pbps/bp hedge, equivalent to a 2 bp yield fall.
    wider = spread_pnl_bp(
        1,
        treasury_start_px=110.0,
        treasury_end_px=[110.1],
        treasury_dv01_bp=5.0,
        stir_start_px=[99.0, 98.0],
        stir_end_px=[[98.99, 97.97]],
    )
    narrower = spread_pnl_bp(
        -1,
        treasury_start_px=110.0,
        treasury_end_px=[110.1],
        treasury_dv01_bp=5.0,
        stir_start_px=[99.0, 98.0],
        stir_end_px=[[98.99, 97.97]],
    )
    parallel = spread_pnl_bp(
        1,
        treasury_start_px=110.0,
        treasury_end_px=[110.1],
        treasury_dv01_bp=5.0,
        stir_start_px=[99.0, 98.0],
        stir_end_px=[[99.02, 98.02]],
    )
    np.testing.assert_allclose(wider, [4.0], atol=1e-10)
    np.testing.assert_allclose(narrower, [-4.0], atol=1e-10)
    np.testing.assert_allclose(parallel, [0.0], atol=1e-10)


def test_exit_clock_z_horizon_and_censoring() -> None:
    """The entry z cannot exit; the post-entry rules use inclusive mirror thresholds."""
    post = np.array([3, 4, 6], dtype=np.int64)
    z = np.array([0, 0, -0.1, -0.26, -0.25, 0, 0], dtype=float)
    assert exit_slot(post, z, side=1, hold=3, z_exit=True, boundary=None) == (1, "z")
    assert exit_slot(post, -z, side=-1, hold=3, z_exit=True, boundary=None) == (1, "z")
    assert exit_slot(post, z, side=1, hold=2, z_exit=False, boundary=None) == (1, "horizon")
    assert exit_slot(post, z, side=1, hold=30, z_exit=False, boundary="ge_expiry") == (
        2,
        "ge_expiry",
    )
    assert exit_slot(post[:0], z, side=1, hold=30, z_exit=False, boundary="ge_expiry") == (
        -1,
        "ge_expiry",
    )
    assert exit_slot(post, z, side=1, hold=30, z_exit=False, boundary=None) is None


def test_fixed_contract_roll_and_daily_reconciliation() -> None:
    """Stop before a roll price gap and accrue the same fixed strip's daily P&L and costs."""
    days = pd.date_range("2011-03-10", periods=4, freq="B", tz=UTC)
    prices = pd.DataFrame({"GE|2011-06": [99.0, 98.99, 98.98, 98.97]}, index=days)
    strip = Strip(
        prices_px=prices,
        ticks_px=prices * 0 + 0.005,
        entries=pd.DataFrame(),
        expiry=pd.Series({"GE|2011-06": pd.Timestamp("2011-06-13", tz=UTC)}),
    )
    market = Market(
        days=days,
        marks_at=mark_times(days),
        treasury_px=np.array([110.0, 110.1, 130.0, 130.1]),
        dv01_bp=np.full(4, 5.0),
        roll_days=days[2:3],
        strip=strip,
    )
    ticket = _schedule_ticket(
        VARIANTS[0],
        market,
        entry=0,
        friday=market.marks_at[0],
        side=1,
        keys=("GE|2011-06",),
        z=np.full(4, -2.0),
    )
    assert ticket is not None
    assert ticket.exit_reason == "treasury_roll"
    assert ticket.marks.tolist() == [0, 1]
    orders = Orders(
        tickets=(ticket,),
        ready_fridays=market.marks_at[:1],
        censored_fridays=market.marks_at[:0],
        diagnostics={},
    )
    pnl = mark_pnl(market, orders, treasury_round_trip_bp=0.1)
    np.testing.assert_allclose(pnl.gross_bp[:, 0], [0.0, 3.0, 0.0, 0.0], atol=1e-10)
    np.testing.assert_allclose(pnl.net_bp[:, 0], [-0.35, 2.65, 0.0, 0.0], atol=1e-10)
    assert independent_episodes((ticket, ticket)) == 1


def test_holm_is_only_the_secondary_family() -> None:
    """Adjust across three slots, including one with undefined inference."""
    adjusted = p_holm([0.02, 0.01, None])
    assert adjusted[:2] == pytest.approx([0.04, 0.03])
    assert adjusted[2] is None
