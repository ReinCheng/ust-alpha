from datetime import date
from math import exp
from pathlib import Path
from statistics import NormalDist

import pandas as pd
import pytest
from scripts.build_option_chain import PRODUCTS, iv_builder, load_definitions, year_chain

from ustalpha.data._duckdb import connect_utc
from ustalpha.data.option_chain import model_marks
from ustalpha.data.option_chain_coverage import write_coverage
from ustalpha.data.reference import ACTUAL, CLEARED_VOLUME, FINAL, OPEN_INTEREST, SETTLE
from ustalpha.factors.option_iv import ACT_DAYS_PER_YEAR, black76_price

ZN = PRODUCTS[0]
CALL = "WY4M4 C1100"
PUT = "WY4M4 P1100"


def _definition(
    symbol: str,
    received: str,
    *,
    instrument_id: int = 8,
    underlying: str = "ZNU4",
    underlying_id: int = 20,
    strike: float = 110.0,
    activation: str = "2024-06-07T00:00Z",
    expiry: str = "2024-06-26T19:00Z",
    action: str = "A",
) -> dict[str, object]:
    receipt = pd.Timestamp(received)
    series, leg = symbol.split()
    return {
        "root": series[:3],
        "instrument_id": instrument_id,
        "raw_symbol": symbol,
        "ts_recv": receipt,
        "ts_event": receipt,
        "instrument_class": leg[0],
        "leg_index": 0,
        "strike_price": strike,
        "underlying": underlying,
        "underlying_id": underlying_id,
        "expiration": pd.Timestamp(expiry),
        "activation": pd.Timestamp(activation),
        "security_update_action": action,
    }


def _stat(
    day: date,
    received: str,
    *,
    symbol: str = CALL,
    instrument_id: int = 8,
    flags: int = FINAL | ACTUAL,
    stat: int = SETTLE,
    px: float | None = 0.375,
    quantity: int | None = None,
    undated: bool = False,
) -> dict[str, object]:
    receipt = pd.Timestamp(received)
    return {
        "root": symbol[:3],
        "year": receipt.year,
        "instrument_id": instrument_id,
        "symbol": symbol,
        "ts_recv": receipt,
        "ts_ref": pd.NaT if undated else pd.Timestamp(day, tz="UTC"),
        "sequence": 1,
        "stat_type": stat,
        "stat_flags": flags,
        "price": px,
        "quantity": quantity,
        "update_action": 1,
    }


def _futures(days: list[date], *, px: float = 110.0, underlying_id: int = 20) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": days,
            "underlying": "ZNU4",
            "underlying_id": underlying_id,
            "future_settle_px": px,
            "future_settle_at": [
                pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=20) for day in days
            ],
            "future_settle_flags": FINAL | ACTUAL,
        }
    )


def _build(
    definitions: list[dict[str, object]],
    stats: list[dict[str, object]],
    futures: pd.DataFrame,
) -> pd.DataFrame:
    with connect_utc() as con:
        con.register("norm_definition", pd.DataFrame(definitions))
        con.register("norm_statistics", pd.DataFrame(stats))
        con.register("future_marks", futures)
        con.register("option_definitions", load_definitions(con, ZN))
        return year_chain(con, ZN, iv_builder._valuation_calendar(futures))


def test_definition_clock_and_final_first_publication_cutoff():
    thursday, friday, monday = (date(2024, 6, day) for day in (13, 14, 17))
    definitions = [
        _definition(CALL, "2024-06-12T16:00Z"),
        _definition(CALL, "2024-06-14T19:00:00.000001Z", underlying_id=21),
        _definition(PUT, "2024-06-13T19:00:00.000001Z", instrument_id=9),
    ]
    time_years = 12 / ACT_DAYS_PER_YEAR
    px = float(black76_price(110.0, 110.0, time_years, 0.12, True))
    timely = [
        _stat(friday, "2024-06-14T20:00Z", flags=ACTUAL),
        _stat(friday, "2024-06-15T04:00Z", px=px),
        _stat(friday, "2024-06-15T05:00Z", flags=ACTUAL, px=1.0),
        _stat(friday, "2024-06-15T11:00Z", stat=OPEN_INTEREST, quantity=0, undated=True),
        _stat(friday, "2024-06-15T11:00Z", stat=CLEARED_VOLUME, quantity=3),
    ]
    later = [
        _stat(friday, "2024-06-15T17:00Z", px=2.0),
        _stat(friday, "2024-06-15T17:00Z", stat=OPEN_INTEREST, quantity=20),
    ]
    futures = pd.concat(
        [_futures([thursday, friday, monday]), _futures([monday], underlying_id=21, px=111.0)],
        ignore_index=True,
    )
    chain = _build(definitions, timely + later, futures)
    friday_call = chain.loc[chain["trade_date"].eq(friday) & chain["side"].eq("C")].iloc[0]
    assert chain.loc[chain["trade_date"].eq(thursday), "side"].tolist() == ["C"]
    assert friday_call["underlying_id"] == 20
    assert friday_call["settle_at"] == pd.Timestamp("2024-06-15T04:00Z")
    assert friday_call["available_at"] == pd.Timestamp("2024-06-15T17:00Z")
    assert friday_call["settle_px"] == pytest.approx(px)
    assert bool(friday_call["settle_final"])
    assert not bool(friday_call["settle_theoretical"])
    assert friday_call["open_interest"] == 0
    assert friday_call["cleared_volume"] == 3
    assert friday_call["iv_ann"] == pytest.approx(0.12, abs=1e-9)
    assert friday_call["futures_delta"] == pytest.approx(NormalDist().cdf(0.06 * time_years**0.5))
    monday_call = chain.loc[chain["trade_date"].eq(monday) & chain["side"].eq("C")].iloc[0]
    assert monday_call["underlying_id"] == 21
    assert monday_call["future_settle_px"] == pytest.approx(111.0)
    prefix = _build(definitions[:1], timely, futures.loc[futures["trade_date"].le(friday)])
    pd.testing.assert_series_equal(
        prefix.loc[prefix["trade_date"].eq(friday)].iloc[0], friday_call, check_names=False
    )


def test_expiry_session_keeps_mark_for_version_live_just_before_early_close():
    previous, expiry = date(2024, 6, 25), date(2024, 6, 26)
    expiry_at = "2024-06-26T17:00Z"
    definitions = [
        _definition(CALL, "2024-06-21T00:00Z", expiry=expiry_at, activation="2024-06-26T16:00Z"),
        _definition(CALL, expiry_at, expiry=expiry_at, action="D"),
    ]
    stats = [_stat(expiry, "2024-06-26T18:00Z")]
    chain = _build(definitions, stats, _futures([previous, expiry]))
    assert chain["trade_date"].tolist() == [expiry]
    mark = chain.iloc[0]
    assert mark["calendar_dte"] == 0
    assert mark["settle_px"] == pytest.approx(0.375)
    assert mark["iv_status"] == "outside_iv_window"
    assert pd.isna(mark["futures_delta"])


def test_theoretical_mark_retains_price_and_unknown_legacy_flag():
    dates = [date(2015, 11, 19), date(2015, 11, 20), date(2015, 11, 23)]
    at = pd.to_datetime(dates, utc=True)
    quotes = _futures(dates).assign(
        strike_px=110.0,
        side="P",
        settle_at=at + pd.Timedelta(hours=21),
        available_at=at + pd.Timedelta(hours=41),
        time_to_expiry_days=10.0,
        calendar_dte=10,
        settle_px=0.375,
        settle_flags=[0, FINAL, ACTUAL],
        open_interest=0,
        cleared_volume=0,
        open_interest_at=at,
        cleared_volume_at=at,
    )
    result = model_marks(quotes)
    assert result["settle_px"].tolist() == pytest.approx([0.375] * 3)
    assert pd.isna(result.loc[0, "settle_final"])
    assert pd.isna(result.loc[0, "settle_theoretical"])
    assert result.loc[0, "futures_delta"] < 0
    assert bool(result.loc[1, "settle_final"])
    assert bool(result.loc[1, "settle_theoretical"])
    assert result.loc[1, "iv_status"] == "theoretical"
    assert pd.isna(result.loc[1, "iv_ann"])
    assert pd.isna(result.loc[1, "futures_delta"])
    assert not bool(result.loc[2, "settle_final"])
    assert not bool(result.loc[2, "settle_theoretical"])
    assert result.loc[2, "futures_delta"] < 0


def test_reused_id_respects_option_symbol_and_current_definition():
    first, second = date(2024, 6, 14), date(2034, 6, 14)
    definitions = [
        _definition(CALL, "2024-06-12T00:00Z"),
        _definition(
            CALL,
            "2034-06-12T00:00Z",
            expiry="2034-06-28T19:00Z",
            underlying_id=21,
        ),
    ]
    stats = [
        _stat(first, "2024-06-14T20:00Z"),
        _stat(second, "2034-06-14T20:00Z", symbol=PUT, px=1.0),
        _stat(second, "2034-06-14T21:00Z", instrument_id=9, px=2.0),
        _stat(second, "2034-06-14T22:00Z", flags=ACTUAL, px=0.25),
    ]
    futures = pd.concat(
        [_futures([first]), _futures([second], underlying_id=21)], ignore_index=True
    )
    chain = _build(definitions, stats, futures)
    assert chain["underlying_id"].tolist() == [20, 21]
    assert chain["settle_px"].tolist() == pytest.approx([0.375, 0.25])
    assert chain["settle_final"].tolist() == [True, False]
    assert chain["expiry_at"].dt.year.tolist() == [2024, 2034]


@pytest.mark.parametrize("scenario", ["complete", "theoretical", "hole"])
def test_fixed_entry_coverage_uses_both_legs_and_expected_settlement_days(
    tmp_path: Path, scenario: str
):
    first, entry, holiday, regular, expiry = (date(2024, 6, day) for day in (7, 10, 11, 12, 17))
    definitions = [
        _definition(
            symbol,
            "2024-06-09T23:00Z",
            instrument_id=instrument_id,
            strike=strike,
            expiry="2024-06-17T19:00Z",
        )
        for symbol, instrument_id, strike in (
            (CALL, 8, 110.0),
            (PUT, 9, 110.0),
            ("WY4M4 C1110", 10, 111.0),
            ("WY4M4 P1110", 11, 111.0),
        )
    ]
    stats = [
        _stat(
            day,
            f"{day}T20:00Z",
            symbol=definition["raw_symbol"],
            instrument_id=definition["instrument_id"],
            px=1.0,
            flags=FINAL if scenario == "theoretical" and day == regular else FINAL | ACTUAL,
        )
        for definition in definitions
        for day in (entry, regular, expiry)
        if not (scenario == "hole" and definition["raw_symbol"] == PUT and day == regular)
    ]
    futures = _futures([first, entry, regular, expiry], px=110.5)
    volume = pd.DataFrame(
        {
            "session_date": [holiday],
            "root": ["ZN"],
            "known_at": pd.to_datetime(["2024-06-11T17:00Z"], utc=True),
            "volume": [10],
        }
    )
    sessions = iv_builder._valuation_calendar(
        futures, volume[["session_date"]].rename(columns={"session_date": "trade_date"})
    )
    with connect_utc() as con:
        con.register("norm_definition", pd.DataFrame(definitions))
        con.register("norm_statistics", pd.DataFrame(stats))
        con.register("session_volume", volume)
        con.register("future_marks", futures)
        con.register("option_definitions", load_definitions(con, ZN))
        chain = year_chain(con, ZN, sessions)
        iv_builder._write_year(chain, tmp_path / "root=ZN", 2024)
        report = tmp_path / "report.md"
        write_coverage(con, tmp_path, report, has_volume=True)
        assert con.execute("SELECT DISTINCT strike_px FROM coverage_atm_legs").fetchall() == [
            (110.0,)
        ]
        assert con.execute(
            "SELECT expects_settlement FROM coverage_sessions WHERE trade_date = ?", [holiday]
        ).fetchall() == [(False,)]
        assert con.execute(
            "SELECT complete, non_theoretical, pre_expiry_delta FROM coverage_paths WHERE hi = 45"
        ).fetchall() == [(scenario != "hole", scenario == "complete", scenario == "complete")]
        assert "Treasury option settlement chain coverage" in report.read_text(encoding="utf-8")


def test_afternoon_actual_settlement_beats_overnight_theoretical_mark():
    """agy review F1: an overnight FINAL-only reference mark is not the day's settlement."""
    friday = date(2024, 6, 14)
    stats = [
        _stat(friday, "2024-06-14T00:15Z", flags=FINAL, px=1.25),
        _stat(friday, "2024-06-14T20:00Z", flags=ACTUAL, px=0.5),
    ]
    chain = _build([_definition(CALL, "2024-06-12T16:00Z")], stats, _futures([friday]))
    mark = chain.loc[chain["trade_date"].eq(friday)].iloc[0]
    assert mark["settle_px"] == pytest.approx(0.5)
    assert not bool(mark["settle_theoretical"])


def test_renamed_symbol_keeps_one_row_per_contract_and_key():
    """agy review F2: a strike-format rename of the same id leaves one live row a day."""
    days = [date(2024, 6, 13), date(2024, 6, 14)]
    renamed = "WY4M4 C11000"
    definitions = [
        _definition(CALL, "2024-06-12T16:00Z"),
        _definition(renamed, "2024-06-13T22:00Z"),
    ]
    stats = [
        _stat(days[0], "2024-06-13T20:00Z"),
        _stat(days[1], "2024-06-14T20:00Z", symbol=renamed),
    ]
    chain = _build(definitions, stats, _futures(days))
    assert chain.groupby("trade_date").size().tolist() == [1, 1]
    assert chain["raw_symbol"].tolist() == [CALL, renamed]
    assert chain["contract_key"].eq(chain["contract_key"].iloc[0]).all()
    assert chain["settle_px"].notna().all()
    # agy review F9: the expiry is a calendar date comparable with the trade date.
    assert chain["expiry_date"].map(type).eq(date).all()


def test_relisted_instrument_id_keeps_the_latest_listing():
    """agy review F2: a new id for the same symbol, series, strike and side supersedes the old."""
    friday = date(2024, 6, 14)
    definitions = [
        _definition(CALL, "2024-06-10T16:00Z", instrument_id=8),
        _definition(CALL, "2024-06-12T16:00Z", instrument_id=9, underlying_id=21),
    ]
    stats = [_stat(friday, "2024-06-14T20:00Z", instrument_id=9)]
    futures = pd.concat(
        [_futures([friday]), _futures([friday], underlying_id=21)], ignore_index=True
    )
    chain = _build(definitions, stats, futures)
    assert chain["instrument_id"].tolist() == [9]
    assert chain["underlying_id"].tolist() == [21]


def test_rounded_preliminary_is_fitted_and_not_theoretical():
    """agy review F5: flag 4 (rounded preliminary) is not the theoretical flag 1."""
    day = date(2016, 6, 3)
    at = pd.to_datetime([day], utc=True)
    time_years = 10 / ACT_DAYS_PER_YEAR
    px = float(black76_price(110.0, 110.0, time_years, 0.1, False))
    quotes = _futures([day]).assign(
        strike_px=110.0,
        side="P",
        settle_at=at + pd.Timedelta(hours=21),
        available_at=at + pd.Timedelta(hours=41),
        time_to_expiry_days=10.0,
        calendar_dte=10,
        settle_px=px,
        settle_flags=[4],
        open_interest=0,
        cleared_volume=0,
        open_interest_at=at,
        cleared_volume_at=at,
    )
    mark = model_marks(quotes).iloc[0]
    assert not bool(mark["settle_theoretical"])
    assert bool(mark["settle_rounded"])
    assert mark["iv_ann"] == pytest.approx(0.1, abs=1e-9)
    assert mark["delta_source"] == "model"


def test_iv_on_last_day_before_early_close_and_intrinsic_and_boundary_delta():
    """agy review F3, F6, F7: early-close eve keeps IV; boundary marks get limit deltas."""
    day = date(2024, 7, 2)
    at = pd.to_datetime([day, day, day], utc=True)
    time_years = 0.9167 / ACT_DAYS_PER_YEAR
    atm = float(black76_price(110.0, 110.0, time_years, 0.1, True))
    quotes = _futures([day, day, day]).assign(
        strike_px=[110.0, 120.0, 100.0],
        side=["C", "C", "C"],
        settle_at=at + pd.Timedelta(hours=21),
        available_at=at + pd.Timedelta(hours=41),
        time_to_expiry_days=0.9167,
        calendar_dte=1,
        settle_px=[atm, 0.0, 10.0 * exp(-0.03 * time_years)],
        settle_flags=ACTUAL | FINAL,
        open_interest=0,
        cleared_volume=0,
        open_interest_at=at,
        cleared_volume_at=at,
    )
    result = model_marks(quotes)
    assert result.loc[0, "iv_ann"] == pytest.approx(0.1, abs=1e-9)
    assert result.loc[0, "delta_source"] == "model"
    assert result.loc[1, "futures_delta"] == 0.0
    assert result.loc[1, "delta_source"] == "boundary_intrinsic"
    assert result.loc[2, "futures_delta"] == 1.0
    assert result["intrinsic_px"].tolist() == pytest.approx([0.0, 0.0, 10.0])
