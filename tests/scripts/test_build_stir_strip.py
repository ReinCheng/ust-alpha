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
    assert seam["live_position"].tolist() == [2]
    assert seam["position"].tolist() == [2]
    assert (
        panel.loc[panel["trade_date"].eq(monday), "contract_key"].tolist().count("GE|2023-09") == 0
    )
    assert "SR3|2023-09" in panel["contract_key"].tolist()
    serial = panel.loc[panel["symbol"].eq("GEJ3") & panel["trade_date"].eq(friday)].iloc[0]
    assert serial["is_serial"]
    assert serial["position"] == 1
    assert panel.loc[panel["symbol"].eq("GEM3"), "position"].isna().all()
    assert panel.loc[
        panel["symbol"].eq("GEM3") & panel["trade_date"].eq(friday), "live_position"
    ].tolist() == [1]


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


def test_sessions_use_marked_settlements_and_cap_at_last_statistics_date():
    thu = date(2026, 11, 26)  # US holiday: trades exist, only OI/vol, no settle
    fri = date(2026, 11, 27)  # Last statistics date with valid settle
    sat = date(2026, 11, 28)  # Weekend: must be excluded
    mon = date(2026, 11, 30)  # Trailing tape-only session after last stats date
    tue = date(2026, 12, 1)  # Late settlement arriving >= 41h cutoff: must be excluded
    wed = date(2026, 11, 25)  # Regular marked session
    marks = [
        _mark("SR3", "SR3Z6", 1, wed, "2026-11-25 21:00", price=96.0),
        _mark("SR3", "SR3Z6", 1, thu, "2026-11-26 22:00", q=10),
        _mark("SR3", "SR3Z6", 1, fri, "2026-11-27 21:00", price=96.1),
        _mark("SR3", "SR3Z6", 1, sat, "2026-11-28 21:00", price=96.1),
        _mark("SR3", "SR3Z6", 1, tue, "2026-12-02 17:00", price=96.2),
    ]
    bars = pd.DataFrame(
        [
            {
                "root": "SR3",
                "symbol": "SR3Z6",
                "session_date": d,
                "volume": 50,
                "ts_event": pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=15),
            }
            for d in (wed, thu, fri, mon, tue)
        ]
    )
    with connect_utc() as con:
        con.register("norm_statistics", pd.DataFrame(marks))
        con.register("norm_ohlcv_1m", bars)
        builder.load_sessions(con, roots=("SR3",))
        sessions = con.execute(
            "SELECT root, trade_date FROM stir_sessions ORDER BY trade_date"
        ).df()
    assert sessions["trade_date"].dt.date.tolist() == [wed, fri]


def test_forward_position_skips_accruing_sr3_stub_and_aligns_with_ge(tmp_path):
    launch = date(2018, 5, 10)
    switch = date(2022, 8, 1)
    definitions = [
        # Launch month SR3: reference_start 2018-06-20 > 2018-05-10 (still forward)
        _definition("SR3", "SR3M8", 1, "2018-05-01", "2018-09-18 14:00", year=2018, month=6),
        _definition("SR3", "SR3U8", 2, "2018-05-01", "2018-12-18 14:00", year=2018, month=9),
        # Switch date SR3: SR3M2 accrues from 2022-06-15 <= 2022-08-01; SR3U2/Z2 are forward 1/2
        _definition("SR3", "SR3M2", 3, "2022-01-01", "2022-09-20 14:00", year=2022, month=6),
        _definition("SR3", "SR3U2", 4, "2022-01-01", "2022-12-20 14:00", year=2022, month=9),
        _definition("SR3", "SR3Z2", 5, "2022-01-01", "2023-03-14 14:00", year=2022, month=12),
        # Switch date GE: GEU2/Z2 cover exact same reference quarters as SR3U2/Z2
        _definition("GE", "GEU2", 6, "2022-01-01", "2022-09-19 10:00", year=2022, month=9),
        _definition("GE", "GEZ2", 7, "2022-01-01", "2022-12-19 10:00", year=2022, month=12),
        _definition("GE", "GEQ2", 8, "2022-01-01", "2022-08-15 10:00", year=2022, month=8),
        # Monthly ZQ: forward_position must be NA
        _definition("ZQ", "ZQQ2", 9, "2022-01-01", "2022-08-31 19:00", year=2022, month=8),
    ]
    marks = [
        _mark("SR3", "SR3M8", 1, launch, "2018-05-10 21:00", price=97.8),
        _mark("SR3", "SR3U8", 2, launch, "2018-05-10 21:00", price=97.6),
        _mark("SR3", "SR3M2", 3, switch, "2022-08-01 21:00", price=97.9),
        _mark("SR3", "SR3U2", 4, switch, "2022-08-01 21:00", price=96.8),
        _mark("SR3", "SR3Z2", 5, switch, "2022-08-01 21:00", price=96.5),
        _mark("GE", "GEU2", 6, switch, "2022-08-01 21:00", price=96.6),
        _mark("GE", "GEZ2", 7, switch, "2022-08-01 21:00", price=96.3),
        _mark("GE", "GEQ2", 8, switch, "2022-08-01 21:00", price=97.1),
        _mark("ZQ", "ZQQ2", 9, switch, "2022-08-01 21:00", price=97.6),
    ]
    with connect_utc() as con:
        panel = _build(
            con,
            definitions,
            marks,
            [("SR3", launch), ("SR3", switch), ("GE", switch), ("ZQ", switch)],
        )
        builder._write_partitions(con, panel, tmp_path)

    sr3_launch = read_stir_strip("SR3", launch, date(2018, 5, 11), path=tmp_path)
    assert sr3_launch["position"].tolist() == [1, 2]
    assert sr3_launch["forward_position"].tolist() == [1, 2]

    sr3_sw = read_stir_strip("SR3", switch, date(2022, 8, 2), path=tmp_path)
    ge_sw = read_stir_strip("GE", switch, date(2022, 8, 2), path=tmp_path)
    zq_sw = read_stir_strip("ZQ", switch, date(2022, 8, 2), path=tmp_path)

    stub = sr3_sw.loc[sr3_sw["symbol"].eq("SR3M2")].iloc[0]
    assert stub["position"] == 1
    assert pd.isna(stub["forward_position"])

    sr3_fwd = sr3_sw.dropna(subset="forward_position").sort_values("forward_position")
    ge_q = ge_sw.loc[ge_sw["family"].eq("quarterly")].sort_values("forward_position")
    assert sr3_fwd["position"].tolist() == [2, 3]
    assert sr3_fwd["forward_position"].tolist() == [1, 2]
    assert ge_q["position"].tolist() == [1, 2]
    assert ge_q["forward_position"].tolist() == [1, 2]
    assert sr3_fwd["reference_start"].tolist() == ge_q["reference_start"].tolist()
    assert sr3_fwd["reference_end"].tolist() == ge_q["reference_end"].tolist()
    assert ge_sw.loc[ge_sw["family"].eq("serial"), "forward_position"].isna().all()
    assert zq_sw["forward_position"].isna().all()


def test_conversion_seam_orders_by_contract_month_keeping_june_front():
    friday = date(2023, 4, 14)
    definitions = [
        _definition("GE", "GEM3", 10, "2023-04-10", "2023-06-19 10:00", year=2023, month=6),
        _definition("GE", "GEU3", 11, "2023-04-10", "2023-09-18 10:00", year=2023, month=9),
        _definition("GE", "GEZ3", 12, "2023-04-10", "2023-12-18 10:00", year=2023, month=12),
    ]
    marks = [
        _mark("GE", "GEM3", 10, friday, "2023-04-14 21:00", price=94.9),
        _mark("GE", "GEU3", 11, friday, "2023-04-14 21:00", price=95.0),
        _mark("GE", "GEZ3", 12, friday, "2023-04-14 21:00", price=95.3),
    ]
    with connect_utc() as con:
        panel = _build(con, definitions, marks, [("GE", friday)]).sort_values("live_position")
    assert panel["contract_key"].tolist() == ["GE|2023-06", "GE|2023-09", "GE|2023-12"]
    assert panel["live_position"].tolist() == [1, 2, 3]
    assert panel["position"].tolist() == [1, 2, 3]
    assert panel["forward_position"].tolist() == [1, 2, 3]
    assert panel["ed_conversion_seam"].tolist() == [False, True, True]
    assert panel["last_trade_date"].tolist() == [date(2023, 6, 19), friday, friday]


def test_unmarked_expiring_front_keeps_roll_on_day_after_ltd():
    fri, mon_ltd, tue_roll = date(2017, 9, 15), date(2017, 9, 18), date(2017, 9, 19)
    definitions = [
        _definition("GE", "GEU7", 1, "2017-01-01", "2017-09-18 10:00", year=2017, month=9),
        _definition("GE", "GEZ7", 2, "2017-01-01", "2017-12-18 10:00", year=2017, month=12),
        _definition("GE", "GEH8", 3, "2017-01-01", "2018-03-19 10:00", year=2018, month=3),
    ]
    marks = [
        _mark("GE", "GEU7", 1, fri, "2017-09-15 21:00", price=98.65),
        _mark("GE", "GEZ7", 2, fri, "2017-09-15 21:00", price=98.55),
        _mark("GE", "GEH8", 3, fri, "2017-09-15 21:00", price=98.45),
        # On mon_ltd, expiring front GEU7 has NO settlement mark
        _mark("GE", "GEZ7", 2, mon_ltd, "2017-09-18 21:00", price=98.56),
        _mark("GE", "GEH8", 3, mon_ltd, "2017-09-18 21:00", price=98.46),
        # On tue_roll (day after LTD), GEU7 is expired and GEZ7 rolls to position 1
        _mark("GE", "GEZ7", 2, tue_roll, "2017-09-19 21:00", price=98.57),
        _mark("GE", "GEH8", 3, tue_roll, "2017-09-19 21:00", price=98.47),
    ]
    with connect_utc() as con:
        panel = _build(con, definitions, marks, [("GE", fri), ("GE", mon_ltd), ("GE", tue_roll)])

    ltd_rows = panel.loc[panel["trade_date"].eq(mon_ltd)].sort_values("live_position")
    assert ltd_rows["contract_key"].tolist() == ["GE|2017-09", "GE|2017-12", "GE|2018-03"]
    assert ltd_rows["live_position"].tolist() == [1, 2, 3]
    assert pd.isna(ltd_rows.iloc[0]["position"])
    assert pd.isna(ltd_rows.iloc[0]["forward_position"])
    assert ltd_rows.iloc[1:]["position"].tolist() == [2, 3]
    assert ltd_rows.iloc[1:]["forward_position"].tolist() == [2, 3]

    roll_rows = panel.loc[panel["trade_date"].eq(tue_roll)].sort_values("live_position")
    assert roll_rows["contract_key"].tolist() == ["GE|2017-12", "GE|2018-03"]
    assert roll_rows["position"].tolist() == [1, 2]
    assert roll_rows["forward_position"].tolist() == [1, 2]


def test_crossovers_use_marked_dates_latest_revision_and_matched_forward_quarters():
    all_days = list(pd.date_range("2022-06-13", periods=23, freq="B"))
    holiday = all_days[5].date()  # 2022-06-20 Juneteenth: unmarked in strip
    marked_days = [d.date() for d in all_days if d.date() != holiday]
    run_end = marked_days[19]  # 20th marked session (2022-07-11)
    revised_ts_naive = pd.Timestamp(run_end) + pd.Timedelta(hours=60)
    revised_ts = revised_ts_naive.tz_localize("UTC")

    strip_rows = []
    stat_rows = []
    for d in all_days:
        day = d.date()
        is_hol = day == holiday
        avail = pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=41)
        # Accruing SR3 stub at position=1, forward_position=NA (missing volume must be ignored)
        strip_rows.append(
            {
                "root": "SR3",
                "trade_date": day,
                "contract_key": "SR3|2022-09",
                "instrument_id": 999,
                "symbol": "SR3M2",
                "family": "quarterly",
                "position": None if is_hol else 1,
                "forward_position": pd.NA,
                "settle_px": float("nan") if is_hol else 97.5,
                "available_at": avail,
            }
        )
        for k in range(1, 9):
            ge_sym = f"GE{k}"
            sr3_sym = f"SR3{k}"
            strip_rows.append(
                {
                    "root": "GE",
                    "trade_date": day,
                    "contract_key": f"GE|leg{k}",
                    "instrument_id": 100 + k,
                    "symbol": ge_sym,
                    "family": "quarterly",
                    "position": None if is_hol else k,
                    "forward_position": pd.NA if is_hol else k,
                    "settle_px": float("nan") if is_hol else 96.5,
                    "available_at": avail,
                }
            )
            strip_rows.append(
                {
                    "root": "SR3",
                    "trade_date": day,
                    "contract_key": f"SR3|leg{k}",
                    "instrument_id": 200 + k,
                    "symbol": sr3_sym,
                    "family": "quarterly",
                    "position": None if is_hol else k + 1,
                    "forward_position": pd.NA if is_hol else k,
                    "settle_px": float("nan") if is_hol else 96.6,
                    "available_at": avail,
                }
            )
            if not is_hol:
                t1 = pd.Timestamp(day) + pd.Timedelta(hours=36)
                stat_rows.append(_mark("GE", ge_sym, 100 + k, day, t1, q=100))
                if day == run_end and k == 8:
                    # Earlier message has lower volume (50); latest revision has 250 (> 100)
                    stat_rows.append(_mark("SR3", sr3_sym, 200 + k, day, t1, q=50))
                    stat_rows.append(_mark("SR3", sr3_sym, 200 + k, day, revised_ts_naive, q=250))
                else:
                    stat_rows.append(_mark("SR3", sr3_sym, 200 + k, day, t1, q=150))

    strip = pd.DataFrame(strip_rows).astype({"forward_position": "Int64"})
    with connect_utc() as con:
        con.register("norm_statistics", pd.DataFrame(stat_rows))
        result = builder._crossovers(con, strip)["1-8 total"]

    assert result.paired_sessions == len(marked_days)
    assert result.wins == len(marked_days)
    assert result.run_start == marked_days[0]
    assert result.run_end == run_end
    assert result.known_at == revised_ts
    # run_end + 41h < run_end + 60h <= next marked day + 41h
    assert result.switch_date == marked_days[20]


def test_report_documents_friday_final_missing_and_41h_cutoff(tmp_path):
    thu, fri = date(2026, 11, 26), date(2026, 11, 27)
    definitions = [
        _definition("SR3", "SR3Z6", 1, "2026-11-01", "2027-03-16 14:00", year=2026, month=12),
    ]
    for d in definitions:
        d["min_price_increment_amount"] = 12.5
        d["display_factor"] = 1.0
    marks = [
        _mark("SR3", "SR3Z6", 1, thu, "2026-11-26 21:00", price=96.0, flags=ACTUAL | FINAL),
        _mark("SR3", "SR3Z6", 1, thu, "2026-11-27 12:00", q=100),
        # Friday: preliminary actual mark (FINAL missing), volume arrives Monday (>= 41h cutoff)
        _mark("SR3", "SR3Z6", 1, fri, "2026-11-27 21:00", price=96.1, flags=ACTUAL),
        _mark("SR3", "SR3Z6", 1, fri, "2026-11-30 12:00", q=120),
    ]
    (tmp_path / "norm" / "v1").mkdir(parents=True)
    with connect_utc() as con:
        panel = _build(con, definitions, marks, [("SR3", thu), ("SR3", fri)])
        crossovers = {
            "1-8 total": builder.Crossover(
                first_win=None,
                paired_sessions=0,
                wins=0,
                run_start=None,
                run_end=None,
                known_at=None,
                switch_date=None,
            )
        }
        report = builder._report(con, panel, crossovers, tmp_path)

    assert builder.PUBLICATION_HOURS == 41
    assert "friday_final_missing" in report
    assert "1 of 1 Friday marked rows" in report
