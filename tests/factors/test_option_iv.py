from datetime import date
from math import erf, exp, sqrt
from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

from ustalpha.data._duckdb import connect_utc
from ustalpha.eval.lookahead import assert_causal
from ustalpha.factors.option_iv import (
    black76_implied_volatility,
    black76_price,
    constant_maturity_iv,
    constant_maturity_panel,
    expiry_panel,
    map_option_definitions,
    yield_vol_bp_per_day,
)


@pytest.mark.parametrize(
    ("is_call", "known_price"), [(True, 8.146939470169434), (False, 3.270389910027770)]
)
def test_black76_off_atm_known_price_and_inverse(is_call, known_price):
    # F=100, K=95, T=0.5, sigma=20%, r=5%; independent NormalDist evaluation.
    px = float(black76_price(100, 95, 0.5, 0.2, is_call, rate=0.05))
    iv = float(black76_implied_volatility(known_price, 100, 95, 0.5, is_call, rate=0.05))
    assert px == pytest.approx(known_price, abs=1e-12)
    assert iv == pytest.approx(0.2, abs=1e-11)


def test_black76_atm_closed_form_and_bounds():
    f, t, vol, rate = 110.0, 7 / 365, 0.08, -0.01
    px = f * exp(-rate * t) * erf(vol * sqrt(t / 8))
    np.testing.assert_allclose(black76_price(f, f, t, vol, [True, False], rate=rate), px)
    np.testing.assert_allclose(
        black76_implied_volatility(px, f, f, t, [True, False], rate=rate), vol, atol=1e-11
    )
    lower, upper = exp(-0.03 * t) * 10, exp(-0.03 * t) * f
    settlements = [lower - 0.001, lower, upper, upper + 0.001, np.nan]
    iv = black76_implied_volatility(settlements, f, 100.0, t, True)
    np.testing.assert_array_equal(iv, [np.nan, 0.0, np.nan, np.nan, np.nan])
    assert float(black76_price(f, 100, 0, vol, True)) == 10.0
    with pytest.raises(ValueError, match="positive"):
        black76_price(f, 0, t, vol, True)


def _definition(known_at, **overrides):
    return {
        "root": "ZN4",
        "instrument_id": 5,
        "raw_symbol": "ZN4M4 P1100",
        "instrument_class": "P",
        "strike_price": 110.0,
        "underlying": "ZNU4",
        "underlying_id": 20,
        "expiration": "2024-06-28T21:00:00Z",
        "activation": "2024-06-10T21:00:00Z",
        "definition_at": known_at,
        "security_update_action": "A",
        **overrides,
    }


def test_mapping_uses_dated_underlying_and_keeps_version_boundaries():
    base = _definition("2024-06-10T18:00:00Z")
    changed = _definition(
        "2024-06-11T19:00:00Z", expiration="2024-06-27T21:00:00Z", security_update_action="M"
    )
    deleted = _definition("2024-06-20T19:00:00Z", security_update_action="D")
    reused = _definition(
        "2034-06-12T12:00:00Z",
        underlying_id=200,
        expiration="2034-06-23T21:00:00Z",
        activation="2034-06-12T01:00:00Z",
    )
    serial = _definition("2024-06-10T18:00:00Z", root="OZN", raw_symbol="OZNN4 P1100")
    mapped = map_option_definitions(pd.DataFrame([changed, reused, base, serial, deleted]))
    weekly = mapped.loc[mapped["option_root"].eq("ZN4")]
    assert weekly["family"].tolist() == ["friday"] * 3
    assert weekly["underlying"].tolist() == ["ZNU4"] * 3
    assert weekly["underlying_id"].tolist() == [20, 20, 200]
    assert weekly["expiry_date"].tolist() == [
        date(2024, 6, 28),
        date(2024, 6, 27),
        date(2034, 6, 23),
    ]
    assert weekly["listed_from"].iloc[0] == pd.Timestamp(base["activation"])
    assert weekly["definition_until"].iloc[1] == pd.Timestamp(deleted["definition_at"])
    assert mapped["family"].iloc[0] == "serial_monthly"


def _smile():
    trade_date = date(2024, 6, 12)
    valuation = pd.Timestamp("2024-06-12T19:00:00Z")
    known = pd.Timestamp("2024-06-13T00:00:00Z")
    cutoff = pd.Timestamp("2024-06-13T17:00:00Z")
    f = 100.25
    t = 30.0
    return pd.DataFrame(
        [
            {
                "trade_date": trade_date,
                "option_root": "OZN",
                "series": "OZNN4",
                "expiry_at": valuation + pd.Timedelta(days=t),
                "expiry_date": date(2024, 7, 12),
                "underlying": "ZNU4",
                "underlying_id": 20,
                "family": "serial_monthly",
                "time_to_expiry_days": t,
                "valuation_at": valuation,
                "available_at": cutoff,
                "future_settle_px": f,
                "future_settle_at": known,
                "future_settle_flags": 3,
                "instrument_id": 100 + i,
                "strike_px": strike,
                "side": side,
                "settle_px": float(black76_price(f, strike, t / 365, vol, side == "C")),
                "settle_at": known,
                "settle_flags": 3,
                "open_interest": 10,
                "open_interest_at": known,
                "cleared_volume": 5,
                "cleared_volume_at": known,
                "unchanged_from_prev": False,
            }
            for i, (strike, side, vol) in enumerate(
                (strike, side, vol)
                for strike in (94, 96, 98, 100, 100.5, 102, 104, 106)
                for side, vol in (("C", 0.08), ("P", 0.10))
            )
        ]
    )


def test_expiry_panel_atm_straddle_and_25_delta_smile():
    quotes = _smile()
    row = expiry_panel(quotes).iloc[0]
    assert row["lower_strike_px"] == 100
    assert row["upper_strike_px"] == 100.5
    assert row["atm_strike_px"] == 100  # Ties go to the lower strike.
    assert row["atm_straddle_px"] == pytest.approx(
        quotes.loc[quotes["strike_px"].eq(100), "settle_px"].sum()
    )
    assert row["lower_call_iv_ann"] == pytest.approx(0.08)
    assert row["upper_put_iv_ann"] == pytest.approx(0.10)
    assert row["atm_iv_ann"] == pytest.approx(0.09)
    assert row["call25_iv_ann"] == pytest.approx(0.08)
    assert row["put25_iv_ann"] == pytest.approx(0.10)
    assert row["rr25_iv_ann"] == pytest.approx(-0.02)
    assert row["bf25_iv_ann"] == pytest.approx(0.0, abs=1e-10)
    assert row["call25_inner_strike_px"] < row["call25_outer_strike_px"]
    assert row["put25_inner_strike_px"] > row["put25_outer_strike_px"]
    assert row["atm_iv_yield_bp_per_day"] == pytest.approx(0.09 * 10_000 / (6.3 * sqrt(252)))
    assert float(yield_vol_bp_per_day(0.0)) == 0.0


def test_expiry_panel_keeps_listed_strike_when_mark_is_rejected():
    quotes = _smile()
    low_call = quotes["strike_px"].eq(100) & quotes["side"].eq("C")
    low_put = quotes["strike_px"].eq(100) & quotes["side"].eq("P")
    high_call = quotes["strike_px"].eq(100.5) & quotes["side"].eq("C")
    high_put = quotes["strike_px"].eq(100.5) & quotes["side"].eq("P")
    quotes.loc[low_call, "settle_px"] = 0.01  # Below intrinsic.
    quotes.loc[low_put, ["unchanged_from_prev", "open_interest", "cleared_volume"]] = [True, 0, 0]
    quotes.loc[high_call, "settle_at"] = quotes["available_at"].iloc[0]  # Strict cutoff.
    quotes.loc[high_put, "settle_flags"] = 1  # Modern final theoretical.
    quotes.loc[high_put, "open_interest_at"] = quotes["available_at"].iloc[0]
    row = expiry_panel(quotes).iloc[0]
    assert row["lower_call_mark_status"] == "out_of_bounds"
    assert row["upper_call_mark_status"] == "missing"
    assert row["upper_put_mark_status"] == "theoretical"
    assert pd.isna(row["upper_put_zero_oi"])
    assert row["bounds_violations"] == 1
    assert row["lower_put_stale"]
    assert row["lower_put_zero_oi"]
    assert row["upper_strike_px"] == 100.5
    assert np.isnan(row["atm_iv_ann"])
    assert np.isnan(row["atm_straddle_px"])


def test_expiry_panel_exact_strike_and_missing_wings():
    quotes = _smile().loc[lambda d: d["strike_px"].eq(100)].assign(future_settle_px=100)
    quotes["settle_px"] = black76_price(100.0, 100.0, 30 / 365, [0.08, 0.10], [True, False])
    row = expiry_panel(quotes).iloc[0]
    assert row["upper_strike_px"] == row["lower_strike_px"] == 100
    assert row["atm_iv_ann"] == pytest.approx(0.09)
    assert row["atm_straddle_px"] == pytest.approx(quotes["settle_px"].sum())
    assert np.isnan(row["rr25_iv_ann"])


def test_legacy_archive_marks_and_unavailable_futures():
    quotes = _smile().assign(trade_date=date(2013, 6, 12), settle_flags=0)
    assert expiry_panel(quotes)["atm_iv_ann"].iloc[0] == pytest.approx(0.09)
    quotes["future_settle_at"] = quotes["available_at"]
    row = expiry_panel(quotes).iloc[0]
    assert row["no_future_marks"] == len(quotes)
    assert np.isnan(row["future_settle_px"])
    assert np.isnan(row["atm_iv_ann"])


def test_constant_maturity_known_total_variance_and_no_extrapolation():
    iv = float(constant_maturity_iv(7, 5, 0.10, 9, 0.20))
    assert iv == pytest.approx(sqrt((5 * 0.1**2 + 9 * 0.2**2) / 14))
    assert float(constant_maturity_iv(7, 7, 0.2, 7, 0.2)) == pytest.approx(0.2)
    assert np.isnan(float(constant_maturity_iv(7, 8, 0.1, 15, 0.2)))
    assert np.isnan(float(constant_maturity_iv(7, 5, 0.1, np.nan, np.nan)))


def test_constant_maturity_snapshots_are_causal():
    def factor(data):
        sessions = pd.DataFrame(
            {
                "trade_date": (data.index - pd.Timedelta(days=1)).date,
                "available_at": data.index,
                "valuation_at": data.index - pd.Timedelta(hours=22),
            }
        )
        expiries = pd.concat(
            [
                sessions.assign(
                    time_to_expiry_days=days,
                    atm_iv_ann=data[vol].to_numpy(),
                    expiry_at=sessions["valuation_at"] + pd.Timedelta(days=days),
                    option_root=root,
                    series=series,
                    underlying=underlying,
                    underlying_id=uid,
                    atm_iv_stale=False,
                    atm_iv_zero_oi=False,
                )
                for days, vol, root, series, underlying, uid in (
                    (3.0, "near", "ZN1", "ZN1H4", "ZNH4", 10),
                    (10.0, "far", "OZN", "OZNJ4", "ZNM4", 20),
                )
            ]
        )
        return constant_maturity_panel(sessions, expiries, (7,)).set_index("available_at")

    data = pd.DataFrame(
        {"near": 0.10, "far": 0.09}, index=pd.date_range("2024-03-02T17:00Z", periods=14, freq="D")
    )
    assert factor(data)["cross_underlying"].all()
    assert_causal(factor, data)


def test_builder_joins_definitions_and_marks_asof_on_dated_keys():
    script = run_path(str(Path(__file__).resolve().parents[2] / "scripts/build_option_iv.py"))
    calendar, year_quotes = script["_valuation_calendar"], script["_year_quotes"]
    first, second = date(2024, 6, 12), date(2024, 6, 13)
    unsettled_session = date(2024, 6, 14)
    defs = map_option_definitions(
        pd.DataFrame(
            [
                _definition("2024-06-12T23:00:00Z"),
                _definition(
                    "2024-06-10T12:00:00Z",
                    instrument_id=8,
                    raw_symbol="ZN4M4 C1100",
                    instrument_class="C",
                ),
            ]
        )
    )

    def message(symbol, ref, receipt, *, stat=3, flags=3, px=0.375, quantity=None):
        return {
            "root": "ZN4",
            "year": 2024,
            "instrument_id": 8,
            "symbol": symbol,
            "ts_recv": pd.Timestamp(receipt),
            "ts_ref": pd.Timestamp(ref, tz="UTC"),
            "sequence": 1,
            "stat_type": stat,
            "stat_flags": flags,
            "price": px,
            "quantity": quantity,
            "update_action": 1,
        }

    call = "ZN4M4 C1100"
    stats = pd.DataFrame(
        [
            message(call, first, "2024-06-12T20:00Z", flags=2, px=0.25),
            message(call, first, "2024-06-13T00:00Z"),
            message(call, first, "2024-06-13T17:00Z", px=0.5),
            message("ZN4N4 C1100", first, "2024-06-13T01:00Z", px=0.75),
            message(call, second, "2024-06-14T00:00Z"),
            message(call, second, "2024-06-14T14:00Z", stat=9, quantity=0),
            message(call, second, "2024-06-14T18:00Z", stat=9, quantity=10),
        ]
    )
    futures = pd.DataFrame(
        {
            "trade_date": [first, second, second],
            "underlying": "ZNU4",
            "underlying_id": [20, 20, 21],
            "future_settle_px": [110.0, 110.0, 111.0],
            "future_settle_at": pd.to_datetime(
                ["2024-06-13Z", "2024-06-14Z", "2024-06-14Z"], format="%Y-%m-%dZ", utc=True
            ),
            "future_settle_flags": 3,
        }
    )
    with connect_utc() as con:
        con.register("norm_statistics", stats)
        con.register("future_marks", futures)
        con.register("option_definitions", defs)
        quotes = year_quotes(
            con, calendar(futures, pd.DataFrame({"trade_date": [unsettled_session]}))
        )
    first_day = quotes.loc[quotes["trade_date"].eq(first)]
    assert first_day["side"].tolist() == ["C"]
    assert first_day["settle_px"].iloc[0] == 0.375
    second_call = quotes.loc[quotes["trade_date"].eq(second) & quotes["side"].eq("C")].iloc[0]
    assert second_call["future_settle_px"] == 110.0
    assert second_call["open_interest"] == 0
    assert second_call["unchanged_from_prev"]
    unsettled = expiry_panel(quotes).set_index("trade_date").loc[unsettled_session]
    assert unsettled["listed_options"] == 2
    assert pd.isna(unsettled["future_settle_px"])
    assert pd.isna(unsettled["atm_iv_ann"])
