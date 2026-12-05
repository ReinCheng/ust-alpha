from datetime import date
from pathlib import Path
from runpy import run_path

import numpy as np
import pandas as pd
import pytest

from ustalpha.data._duckdb import connect_utc
from ustalpha.eval.lookahead import assert_causal
from ustalpha.factors.option_iv import SERIES_PATTERN, WEEKLY_FAMILIES, series_pattern
from ustalpha.factors.option_oi import (
    MESSAGE_KEY,
    ZF_OPTIONS,
    ZN_OPTIONS,
    attach_definitions,
    collapse_open_interest,
    coverage_table,
    expiry_table,
    map_product_definitions,
    next_session,
    receipt_hours,
    resolve_duplicate_ids,
)

UTC = "UTC"


def _definition(known_at, **overrides):
    return {
        "root": "ZN1",
        "instrument_id": 7,
        "raw_symbol": "ZN1M4 C1100",
        "instrument_class": "C",
        "strike_price": 110.0,
        "underlying": "ZNU4",
        "underlying_id": 20,
        "expiration": "2024-06-07T21:00:00Z",
        "activation": "2024-05-10T21:00:00Z",
        "definition_at": known_at,
        "security_update_action": "A",
        **overrides,
    }


def _message(trade_date, receipt, quantity, *, sequence=1, **overrides):
    return {
        "option_root": "ZN1",
        "instrument_id": 7,
        "raw_symbol": "ZN1M4 C1100",
        "trade_date": trade_date,
        "ts_recv": pd.Timestamp(receipt, tz=UTC),
        "sequence": sequence,
        "quantity": quantity,
        "ref_date_inferred": False,
        **overrides,
    }


def test_series_pattern_reproduces_the_iv_constant_and_maps_zf():
    assert series_pattern("OZN", WEEKLY_FAMILIES) == SERIES_PATTERN
    assert set(ZF_OPTIONS.roots) >= {"OZF", "VF1", "GF4", "WF2", "HF3", "ZF5"}
    zf = pd.DataFrame(
        [
            _definition(
                "2024-05-10T12:00:00Z",
                root="VF2",
                raw_symbol="VF2M4 P1087",
                instrument_class="P",
                strike_price=108.75,
                underlying="ZFU4",
            ),
            _definition(
                "2024-05-10T12:00:00Z",
                root="OZF",
                instrument_id=8,
                raw_symbol="OZFN4 C1100",
                underlying="ZFU4",
            ),
        ]
    )
    mapped = map_product_definitions(zf, ZF_OPTIONS)
    assert mapped["family"].tolist() == ["ZF", "ZF"]
    assert dict(zip(mapped["option_root"], mapped["weekday_label"], strict=True)) == {
        "VF2": "monday",
        "OZF": "serial_monthly",
    }
    with pytest.raises(ValueError, match="invalid OZF option terms"):
        map_product_definitions(pd.DataFrame([_definition("2024-05-10T12:00:00Z")]), ZF_OPTIONS)


def test_definition_join_uses_the_version_known_at_receipt():
    defs = map_product_definitions(
        pd.DataFrame(
            [
                _definition("2024-05-10T12:00:00Z"),
                _definition(
                    "2024-05-20T12:00:00Z",
                    expiration="2024-06-06T21:00:00Z",
                    security_update_action="M",
                ),
                _definition("2024-06-07T23:00:00Z", security_update_action="D"),
            ]
        ),
        ZN_OPTIONS,
    )
    oi = collapse_open_interest(
        pd.DataFrame(
            [
                _message(date(2024, 5, 8), "2024-05-09T01:30:00", 5),  # before any definition
                _message(date(2024, 5, 15), "2024-05-16T01:30:00", 10),  # first version
                _message(date(2024, 5, 20), "2024-05-20T12:00:00", 12),  # exact receipt: new
                _message(date(2024, 6, 6), "2024-06-08T01:30:00", 0),  # after the deletion
                _message(date(2024, 6, 7), "2024-06-08T02:00:00", 0),  # after revised expiry
                _message(date(2024, 5, 28), "2024-05-27T23:00:00", 3),  # received too early
            ]
        )
    )
    joined = attach_definitions(oi, defs).set_index("trade_date")
    assert joined.loc[date(2024, 5, 8), "reject"] == "no_definition"
    assert joined.loc[date(2024, 5, 15), "expiry_date"] == date(2024, 6, 7)
    assert pd.isna(joined.loc[date(2024, 5, 15), "reject"])
    assert joined.loc[date(2024, 5, 20), "expiry_date"] == date(2024, 6, 6)
    assert pd.isna(joined.loc[date(2024, 6, 6), "reject"])
    assert joined.loc[date(2024, 6, 6), "definition_at"] == pd.Timestamp("2024-05-20T12:00Z")
    assert joined.loc[date(2024, 6, 7), "reject"] == "after_expiry"
    assert joined.loc[date(2024, 5, 28), "reject"] == "before_trade_date"


def test_available_at_is_first_receipt_and_revisions_wait_for_their_own_receipt():
    day1, day2, day3 = date(2024, 5, 14), date(2024, 5, 15), date(2024, 5, 17)
    messages = pd.DataFrame(
        [
            _message(day1, "2024-05-15T13:30:00", 90),  # morning revision
            _message(day1, "2024-05-15T01:30:00", 100),  # evening preliminary
            _message(day1, "2024-05-16T13:30:00", 90),  # late repeat
            _message(day2, "2024-05-16T01:30:00", 80),
            _message(day2, "2024-05-16T13:30:00", 80),
            _message(day3, "2024-05-18T01:30:00", 0),
        ]
    )
    out = collapse_open_interest(messages).set_index("trade_date")
    first = out.loc[day1]
    assert first["open_interest"] == 100
    assert first["available_at"] == first["ts_recv"] == pd.Timestamp("2024-05-15T01:30Z")
    assert first["open_interest_last"] == 90
    assert first["last_changed_at"] == pd.Timestamp("2024-05-15T13:30Z")
    assert first["oi_revised"]
    assert (first["oi_messages"], first["oi_values"]) == (3, 2)
    assert not out.loc[day2, "oi_revised"]
    assert out.loc[day2, "last_changed_at"] == pd.Timestamp("2024-05-16T01:30Z")
    assert out.loc[day3, "open_interest"] == 0  # zero OI is kept, distinct from absent
    assert date(2024, 5, 16) not in out.index  # a missing day stays missing
    with pytest.raises(ValueError, match="nonnegative"):
        collapse_open_interest(messages.assign(quantity=-1))


def test_first_received_open_interest_is_causal_in_receipt_time():
    rng = np.random.default_rng(3)
    rows = [
        _message(
            date(2024, 5, 1) + pd.Timedelta(days=int(day)),
            pd.Timestamp("2024-05-02T01:00") + pd.Timedelta(days=int(day), hours=int(hour)),
            int(rng.integers(0, 500)),
            instrument_id=int(instrument),
            raw_symbol=f"ZN1M4 C11{instrument:02d}",
        )
        for day in range(6)
        for instrument in (1, 2, 3)
        for hour in (0, 12)
    ]
    messages = pd.DataFrame(rows).sort_values("ts_recv").set_index("ts_recv", drop=False)

    def first_known(frame: pd.DataFrame) -> pd.DataFrame:
        collapsed = collapse_open_interest(frame.reset_index(drop=True))
        known = frame[MESSAGE_KEY].merge(collapsed, on=MESSAGE_KEY, how="left")
        return (
            known[["open_interest", "available_at"]]
            .assign(available_at=known["available_at"].astype("int64"))
            .set_axis(frame.index)
        )

    assert_causal(first_known, messages)


def test_duplicate_ids_keep_the_latest_listing_and_count_dropped_oi():
    defs = map_product_definitions(
        pd.DataFrame(
            [
                _definition("2024-05-10T12:00:00Z"),
                _definition(
                    "2024-05-12T12:00:00Z",
                    instrument_id=9,
                    activation="2024-05-12T12:00:00Z",
                ),
                _definition(  # the same numeric ID reused for another strike
                    "2024-05-12T12:00:00Z",
                    instrument_id=9,
                    raw_symbol="ZN1M4 C1105",
                    strike_price=110.5,
                    activation="2024-05-12T12:00:00Z",
                ),
            ]
        ),
        ZN_OPTIONS,
    )
    day = date(2024, 5, 14)
    oi = collapse_open_interest(
        pd.DataFrame(
            [
                _message(day, "2024-05-15T01:30:00", 40),
                _message(day, "2024-05-15T01:31:00", 60, instrument_id=9),
                _message(day, "2024-05-15T01:31:00", 5, instrument_id=9, raw_symbol="ZN1M4 C1105"),
            ]
        )
    )
    rows = resolve_duplicate_ids(attach_definitions(oi, defs))
    kept = rows.set_index("strike_px")
    assert len(rows) == 2
    assert kept.loc[110.0, "instrument_id"] == 9
    assert kept.loc[110.0, "open_interest"] == 60
    assert kept.loc[110.0, "available_at"] == pd.Timestamp("2024-05-15T01:31Z")
    assert (kept.loc[110.0, "duplicate_ids"], kept.loc[110.0, "duplicate_open_interest"]) == (2, 40)
    assert (kept.loc[110.5, "duplicate_ids"], kept.loc[110.5, "duplicate_open_interest"]) == (1, 0)
    expiries = expiry_table(defs)
    assert expiries["listed_strikes"].tolist() == [2]
    assert expiries["strike_step_px"].tolist() == [0.5]
    assert expiries["last_trade_date"].tolist() == [date(2024, 6, 7)]


def test_receipt_hours_use_the_next_new_york_session():
    sessions = pd.Series([date(2024, 3, 8), date(2024, 3, 11), date(2024, 3, 12)])
    following = next_session(pd.Series([date(2024, 3, 8), date(2024, 3, 12)]), sessions)
    assert following.tolist() == [date(2024, 3, 11), None]
    # Sunday 22:00 UTC before the Monday after the DST change is 18:00 EDT, 6 h before midnight.
    hours = receipt_hours(
        pd.Series(pd.to_datetime(["2024-03-10T22:00Z", "2024-03-11T13:28Z"], utc=True)),
        pd.Series([date(2024, 3, 11), date(2024, 3, 11)]),
    )
    assert hours.round(3).tolist() == [-6.0, 9.467]


def _builder():
    return run_path(str(Path(__file__).resolve().parents[2] / "scripts/build_option_oi.py"))


def test_builder_infers_legacy_dates_and_joins_settlements_on_listing_keys():
    script = _builder()
    defs = map_product_definitions(
        pd.DataFrame(
            [
                _definition(
                    "2012-01-01T00:00:00Z",
                    root="OZN",
                    raw_symbol="OZNH2 C1300",
                    strike_price=130.0,
                    underlying="ZNH2",
                    expiration="2012-02-24T22:00:00Z",
                    activation="2011-11-01T00:00:00Z",
                )
            ]
        ),
        ZN_OPTIONS,
    )

    def stat(receipt, stat_type, *, ref=None, price=None, quantity=None, flags=1, symbol=None):
        return {
            "root": "OZN",
            "year": 2012,
            "instrument_id": 7,
            "symbol": symbol or "OZNH2 C1300",
            "ts_recv": pd.Timestamp(receipt, tz=UTC),
            "ts_ref": pd.Timestamp(ref, tz=UTC) if ref else pd.NaT,
            "sequence": 1,
            "stat_type": stat_type,
            "stat_flags": flags,
            "price": price,
            "quantity": quantity,
            "update_action": 1,
        }

    stats = pd.DataFrame(
        [
            stat("2012-01-11T01:05Z", 3, ref="2012-01-10", price=1.5),
            stat("2012-01-11T07:15Z", 9, quantity=900),  # legacy: no reference date
            stat("2012-01-11T14:48Z", 9, quantity=950),
            stat("2012-01-12T01:05Z", 3, ref="2012-01-11", price=1.25),
            stat("2012-01-12T07:15Z", 9, quantity=970),
            stat("2012-01-12T07:15Z", 9, quantity=5, symbol="OZNH2 C1305"),  # no settled date
            stat("2012-01-13T01:05Z", 3, ref="2012-01-12", price=1.25),  # holiday repeat
            stat("2012-01-13T07:15Z", 9, quantity=970),  # still the 2012-01-11 session
        ]
    )
    futures = pd.DataFrame(
        {
            "family": "ZN",
            "trade_date": [date(2012, 1, 10), date(2012, 1, 11)],
            "underlying": "ZNH2",
            "underlying_id": 20,
            "future_settle_px": [130.5, 130.25],
            "future_settle_at": pd.to_datetime(["2012-01-11T01:00Z", "2012-01-12T01:00Z"]),
            "future_settle_flags": 1,
        }
    )
    with connect_utc() as con:
        con.register("norm_statistics", stats)
        panel, counts = script["year_panel"](con, 2012, defs, futures)
    assert counts["no_trade_date"] == 1
    assert panel["trade_date"].tolist() == [date(2012, 1, 10), date(2012, 1, 11)]
    first = panel.iloc[0]
    assert (first["open_interest"], first["open_interest_last"]) == (900, 950)
    assert first["available_at"] == pd.Timestamp("2012-01-11T07:15Z")
    assert first["ref_date_inferred"]
    assert first["settle_px"] == 1.5
    assert first["future_settle_px"] == 130.5
    assert panel["strike_px"].tolist() == [130.0, 130.0]
    assert panel["oi_messages"].tolist() == [2, 2]
    assert panel["futures_session"].all()
    sessions = futures[["family", "trade_date"]]
    coverage = coverage_table(panel, sessions)
    assert coverage["rows"].tolist() == [2]
    assert coverage["before_0800"].tolist() == [1.0]  # 02:15 ET; the last day has no next session
