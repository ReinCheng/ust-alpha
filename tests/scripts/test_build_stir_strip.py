from datetime import date

import pandas as pd
import pytest

from scripts import build_stir_strip as builder
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.reference import ACTUAL, CLEARED_VOLUME, FINAL, SETTLE
from ustalpha.data.stir_strip import read_stir_strip


def _definition(root, symbol, instrument_id, receipt, expiry, *, year, month, tick=0.005):
    at = pd.Timestamp(receipt, tz="UTC")
    return {
        "root": root,
        "raw_symbol": symbol,
        "instrument_id": instrument_id,
        "ts_recv": at,
        "ts_event": at,
        "instrument_class": "F",
        "security_update_action": "A",
        "maturity_year": year,
        "maturity_month": month,
        "activation": at - pd.Timedelta(days=2),
        "expiration": pd.Timestamp(expiry, tz="UTC"),
        "min_price_increment": tick,
    }


def _mark(root, symbol, instrument_id, day, receipt, *, price=None, flags=ACTUAL | FINAL, q=None):
    at = pd.Timestamp(receipt, tz="UTC")
    return {
        "root": root,
        "symbol": symbol,
        "instrument_id": instrument_id,
        "year": at.year,
        "ts_recv": at,
        "ts_ref": pd.Timestamp(day, tz="UTC"),
        "price": price,
        "quantity": q,
        "sequence": 1,
        "stat_type": SETTLE if q is None else CLEARED_VOLUME,
        "stat_flags": flags,
        "update_action": 1,
    }


def _build(con, definitions, marks, days):
    con.register("norm_definition", pd.DataFrame(definitions))
    con.register("norm_statistics", pd.DataFrame(marks))
    sessions = pd.DataFrame(days, columns=["root", "trade_date"])
    con.register("dates", sessions)
    con.execute("""
        CREATE TEMP TABLE stir_sessions AS SELECT *,
            trade_date::TIMESTAMPTZ_NS + INTERVAL 41 HOUR AS available_at,
            timezone('America/Chicago', trade_date::TIMESTAMP + INTERVAL 17 HOUR)
                AS definition_cutoff
        FROM dates
    """)
    builder.load_definitions(con)
    return builder.build_daily(con, min(d for _, d in days), max(d for _, d in days))


def test_published_fields_and_decade_reuse_round_trip(tmp_path):
    root, symbol, iid = "SR3", "SR3Z6", 7
    earlier, current = date(2016, 12, 1), date(2026, 12, 1)
    definitions = [
        _definition(root, symbol, iid, "2016-11-01", "2017-03-14 14:00", year=2016, month=12),
        _definition(root, symbol, iid, "2026-11-01", "2027-03-16 14:00", year=2026, month=12),
        _definition(
            root,
            symbol,
            iid,
            "2026-12-02 01:00",
            "2027-03-16 14:00",
            year=2026,
            month=12,
            tick=0.0025,
        ),
    ]
    marks = [
        _mark(root, symbol, iid, earlier, "2016-12-01 21:00", price=99.5, flags=builder.ROUNDED),
        _mark(root, symbol, iid, current, "2026-12-01 14:59", price=95.01),
        _mark(root, symbol, iid, current, "2026-12-01 15:00", price=95.02, flags=ACTUAL),
        _mark(root, symbol, iid, current, "2026-12-01 21:00", price=96.00, flags=FINAL),
        _mark(root, symbol, iid, current, "2026-12-02 17:00", price=97.00),
        _mark(root, symbol, iid, current, "2026-12-02 16:59:59.999999", q=42),
        _mark(root, symbol, iid, current, "2026-12-02 17:00", q=1000),
    ]
    with connect_utc() as con:
        panel = _build(con, definitions, marks, [(root, earlier), (root, current)])
        builder._write_partitions(con, panel, tmp_path)

    old, new = read_stir_strip(root, path=tmp_path).to_dict("records")
    assert old["contract_key"] == "SR3|2017-03"
    assert new["contract_key"] == "SR3|2027-03"
    assert new["reference_start"] == date(2026, 12, 16)
    assert new["reference_end"] == date(2027, 3, 17)
    assert new["last_trade_date"] == date(2027, 3, 16)
    assert new["tick_px"] == 0.005
    assert new["settle_px"] == 95.02
    assert not new["settle_final"]
    assert new["rate_pct"] == pytest.approx(4.98)
    assert new["cleared_volume"] == 42
    assert old["settle_rounded"]
    assert not old["settle_theoretical"]
    at = pd.Timestamp("2026-12-02 17:00", tz="UTC")
    assert new["available_at"] == at
    assert len(read_stir_strip(root, current, asof=at, path=tmp_path)) == 1
    assert read_stir_strip(
        root, current, asof=at - pd.Timedelta(nanoseconds=1), path=tmp_path
    ).empty


def test_conversion_caps_stale_alias_and_keeps_serial_and_missing_mark():
    friday, monday = date(2023, 4, 14), date(2023, 4, 17)
    definitions = [
        _definition("GE", "GEU23", 11, "2023-04-10", "2023-09-18 10:00", year=2023, month=9),
        _definition("GE", "GEU3", 12, "2023-04-14 21:10", "2023-04-14 21:30", year=2023, month=9),
        _definition("GE", "GEM3", 13, "2023-04-10", "2023-06-19 10:00", year=2023, month=6),
        _definition("GE", "GEJ3", 14, "2023-04-10", "2023-04-17 10:00", year=2023, month=4),
        _definition("SR3", "SR3M3", 15, "2023-04-10", "2023-09-19 14:00", year=2023, month=6),
    ]
    marks = [
        _mark("GE", "GEU3", 12, friday, "2023-04-14 21:30", price=95),
        _mark("GE", "GEJ3", 14, friday, "2023-04-14 21:30", price=96),
        _mark("GE", "GEU23", 11, monday, "2023-04-17 19:00", price=95),
        _mark("SR3", "SR3M3", 15, monday, "2023-04-17 19:00", price=95),
    ]
    with connect_utc() as con:
        panel = _build(con, definitions, marks, [("GE", friday), ("GE", monday), ("SR3", monday)])
    seam = panel.loc[panel["ed_conversion_seam"]]
    assert seam["contract_key"].tolist() == ["GE|2023-09"]
    assert seam["last_trade_date"].tolist() == [friday]
    assert seam["position"].tolist() == [1]
    assert (
        panel.loc[panel["trade_date"].eq(monday), "contract_key"].tolist().count("GE|2023-09") == 0
    )
    assert "SR3|2023-09" in panel["contract_key"].tolist()
    serial = panel.loc[panel["symbol"].eq("GEJ3") & panel["trade_date"].eq(friday)].iloc[0]
    assert serial["is_serial"]
    assert serial["position"] == 1
    assert panel.loc[panel["symbol"].eq("GEM3"), "position"].isna().all()


def test_volume_crossover_takes_twenty_complete_sessions_and_waits_for_the_last_publication():
    hours = pd.Timedelta(hours=41)
    days = pd.date_range("2026-01-02", periods=25, freq="B", tz="UTC")
    volumes = pd.DataFrame(
        [
            (
                d.date(),
                root,
                position,
                d + hours,
                d + hours + (days[1] - days[0] if i == 20 else hours * 0),
                100 if root == "GE" else 101,
            )
            for i, d in enumerate(days)
            for root in ("GE", "SR3")
            for position in range(1, 9)
            if (i, root, position) != (0, "GE", 6)
        ],
        columns=["trade_date", "root", "position", "available_at", "published_at", "volume"],
    )
    result = builder.find_crossover(volumes, pd.Series(days.date), tuple(range(1, 9)))
    assert result.run_start == days[1].date()
    assert result.run_end == days[20].date()
    assert result.known_at == days[20] + hours + pd.Timedelta(days=3)
    assert result.switch_date == next(d.date() for d in days if d + hours >= result.known_at)
