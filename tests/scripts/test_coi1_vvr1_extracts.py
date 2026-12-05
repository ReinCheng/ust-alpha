import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from scripts import study_extract_coi1 as coi
from scripts import study_extract_vvr1 as vvr

CUTOFF = date(2023, 1, 1)


def _ny(value: str) -> pd.Timestamp:
    return pd.Timestamp(value, tz="America/New_York").tz_convert("UTC")


@pytest.mark.parametrize(
    ("report", "released"),
    [
        ("1990-01-15", None),
        ("1990-01-31", "1990-02-12 15:30"),
        ("1991-01-15", "1991-01-24 15:30"),
        ("1992-10-06", "1992-10-16 15:30"),
        ("1992-10-13", "1992-10-16 15:30"),
        ("2014-12-23", "2014-12-30 15:30"),
        ("2018-12-31", "2019-02-05 15:30"),
        ("2021-06-15", "2021-06-21 15:30"),
        ("2022-08-23", "2022-08-26 15:30"),
        ("2022-11-22", "2022-11-28 15:30"),
    ],
)
def test_cot_release_time(report: str, released: str | None) -> None:
    issues = coi._release_calendar(pd.DataFrame({"report_date": [pd.Timestamp(report)]}))
    assert issues["release_time"].tolist() == ([] if released is None else [_ny(released)])


def test_cot_uses_supplied_release_and_requires_strictly_before_decision() -> None:
    reports = pd.DataFrame(
        {
            "report_date": ["2022-08-16", "2022-08-23"],
            "market": "CRUDE OIL, LIGHT SWEET - NEW YORK MERCANTILE EXCHANGE",
            "code": "067651",
            "open_interest": [1, 2],
            "release_date": [None, "2022-08-29"],
        }
    )
    decision_times = [
        _ny(f"{day} {minute}")
        for day, minute in (
            ("2022-08-26", "15:00"),
            ("2022-08-29", "15:30"),
            ("2022-08-29", "15:31"),
        )
    ]
    decisions = pd.DataFrame(
        {"decision_time": decision_times, "decision_date": [t.date() for t in decision_times]}
    )
    out = coi.monthly_oi(reports, decisions, CUTOFF)
    assert out.loc[out["root"].eq("CL"), "open_interest"].tolist() == [1, 1, 2]
    assert out.loc[out["root"].eq("CL"), "release_time"].tolist() == [
        pd.Timestamp("2022-08-19T19:30:00Z"),
        pd.Timestamp("2022-08-19T19:30:00Z"),
        pd.Timestamp("2022-08-29T19:30:00Z"),
    ]


def test_grain_predecessor_units_and_rejected_gasoline_splice() -> None:
    reports = pd.DataFrame(
        {
            "report_date": ["1997-12-16", "1997-12-16", "1998-01-13"],
            "market": [
                "CORN - CHICAGO BOARD OF TRADE",
                "UNLEADED GASOLINE, N.Y. HARBOR - NEW YORK MERCANTILE EXCHANGE",
                "CORN - CHICAGO BOARD OF TRADE",
            ],
            "code": ["002601", "111652", "002602"],
            "open_interest": [20, 2, 6],
        }
    )
    days = [date(1997, 12, 31), date(1998, 1, 30)]
    decisions = pd.DataFrame(
        {"decision_date": days, "decision_time": [_ny(f"{day} 15:00") for day in days]}
    )
    out = coi.monthly_oi(reports, decisions, CUTOFF)
    corn = out.loc[out["root"].eq("ZC")]
    assert corn["code"].tolist() == ["002601", "002602"]
    assert corn["open_interest"].tolist() == [4, 6]
    assert out.loc[out["root"].eq("RB"), "open_interest"].isna().all()


def _write_parts(data: Path, bars: pd.DataFrame, stats: pd.DataFrame, rolls: pd.DataFrame) -> None:
    for schema, frame in (("ohlcv-1m", bars), ("statistics", stats)):
        part = data / "norm" / "v1" / schema / "year=2022" / "part.parquet"
        part.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(part, index=False)
    ref = data / "ref" / "v1"
    ref.mkdir(parents=True)
    rolls.to_parquet(ref / "rolls_volume.parquet", index=False)


@pytest.fixture
def inputs(tmp_path: Path) -> Path:
    carry = tmp_path / "studies" / "carry1"
    carry.mkdir(parents=True)
    (carry / "MANIFEST.json").write_text(
        json.dumps(
            {
                "study": "CARRY-1",
                "span": ["2010-06-07", "2023-01-01"],
                "counts": {},
            }
        )
    )
    (carry / "quality.csv").write_bytes(b"date,flag\n2022-12-30,fixture\n")
    holiday, prior, last, future = map(
        date.fromisoformat, ("2022-11-25", "2022-12-29", "2022-12-30", "2023-01-02")
    )
    pd.DataFrame({"session_date": [holiday, prior, last]}).to_parquet(
        carry / "sessions.parquet", index=False
    )
    cot = tmp_path / "cftc"
    cot.mkdir()
    (cot / "cot_legacy_futures.csv").write_text(
        "# fixture\nreport_date,market,code,open_interest\n"
        "2022-12-20,COPPER- #1 - COMMODITY EXCHANGE INC.,085692,1\n"
        "2022-12-27,COPPER- #1 - COMMODITY EXCHANGE INC.,085692,2\n"
        "2023-01-03,COPPER- #1 - COMMODITY EXCHANGE INC.,085692,3\n"
    )
    bars = pd.DataFrame(
        [
            ("ES", 1, "ESZ2", holiday, "2022-11-25 13:14", 1, 1),
            ("ES", 1, "ESZ2", prior, "2022-12-28 17:59", 9, 100),  # outside session
            ("ES", 1, "ESZ2", prior, "2022-12-28 18:00", 1, 1),
            ("ES", 1, "ESZ2", prior, "2022-12-29 15:59", 2, 2),
            ("ES", 2, "ESH3", prior, "2022-12-29 15:59", 3, 3),
            ("ES", 3, "ESZ2-ESH3", prior, "2022-12-29 15:59", 9, 100),  # spread
            ("ES", 1, "ESZ2", prior, "2022-12-29 16:59", 1, 4),
            ("ES", 1, "ESZ2", prior, "2022-12-29 17:00", 9, 100),  # outside session
            ("ES", 2, "ESH3", last, "2022-12-30 15:58", 4, 3),  # fallback after roll
            ("ES", 2, "ESH3", last, "2022-12-30 16:00", 9, 2),
            ("ES", 2, "ESH3", future, "2023-01-02 15:59", 9, 100),
            ("CL", 4, "CLF3", last, "2022-12-30 13:59", 9, 1),
            ("CL", 4, "CLF3", last, "2022-12-30 14:55", 5, 1),
            ("CL", 5, "CLG3", last, "2022-12-30 14:59", 9, 1),
            ("CL", 4, "CLF3", last, "2022-12-30 15:00", 9, 1),
            *[
                (root, i, f"{root}H3", last, "2022-12-30 15:59", 1, 1)
                for i, root in enumerate(("MES", "NQ", "YM"), start=6)
            ],
        ],
        columns=["root", "instrument_id", "symbol", "session_date", "ts_event", "close", "volume"],
    )
    bars["ts_event"] = bars["ts_event"].map(_ny)
    rolls = pd.DataFrame(
        [
            ("ES", holiday, 1, "ESZ2"),
            ("ES", prior, 1, "ESZ2"),
            ("ES", last, 2, "ESH3"),
            ("ES", future, 2, "ESH3"),
            ("CL", last, 4, "CLF3"),
        ],
        columns=["root", "session_date", "front_id", "front_symbol"],
    )
    stats = pd.DataFrame(
        [
            (4, "CLF3", prior, "2022-12-29 15:00", 3, 0),  # settlement for legacy date inference
            (4, "CLF3", None, "2022-12-30 09:00", 9, 1),
            (4, "CLF3", prior, "2022-12-30 09:04", 9, 2),  # later outright update
            (5, "CLG3", prior, "2022-12-30 09:05", 9, 3),
            (9, "CLH3", prior, "2022-12-29 15:00", 3, 0),
            (9, "CLH3", None, "2022-12-30 09:06", 9, 1),  # OI date inferred from settlement
            (8, "CLF3-CLG3", prior, "2022-12-30 09:06", 9, 99),
            (4, "CLF3", last, "2022-12-30 16:00", 9, 9),  # incomplete before cutoff
            (5, "CLG3", last, "2023-01-03 09:04", 9, 9),
            (4, "CLF3", future, "2023-01-03 09:05", 9, 9),
        ],
        columns=["instrument_id", "symbol", "ts_ref", "ts_recv", "stat_type", "quantity"],
    ).assign(root="CL", update_action=1)
    stats["ts_ref"] = pd.to_datetime(stats["ts_ref"], utc=True)
    stats["ts_recv"] = stats["ts_recv"].map(_ny)
    _write_parts(tmp_path, bars, stats, rolls)
    return tmp_path


def test_extract_builds_exclude_holdout_and_copy_carry_tables(inputs: Path) -> None:
    end = date(2022, 12, 30)
    coi_dir, vvr_dir = inputs / "coi1", inputs / "vvr1"
    coi_manifest = coi.build_extract(inputs, coi_dir)
    vvr_manifest = vvr.build_extract(inputs, vvr_dir)
    assert coi_manifest["study"] == "COI-1"
    assert vvr_manifest["equity_roots"] == ["ES", "MES", "NQ", "YM"]
    for output in (coi_dir, vvr_dir):
        source = inputs / "studies" / "carry1"
        for file in ("quality.csv", "sessions.parquet"):
            assert (output / file).read_bytes() == (source / file).read_bytes()
    with pytest.raises(FileExistsError, match="already exists"):
        vvr.build_extract(inputs, vvr_dir)

    monthly = pd.read_parquet(coi_dir / "cot" / "monthly_oi.parquet")
    daily = pd.read_parquet(coi_dir / "cme" / "daily_oi.parquet")
    marks = pd.read_parquet(coi_dir / "cme" / "month_end_marks.parquet")
    equity = pd.read_parquet(vvr_dir / "equity" / "daily.parquet")
    assert monthly["decision_date"].max() == daily["trade_date"].max() == end
    assert marks["decision_date"].max() == equity["session_date"].max() == end
    assert monthly["release_time"].max() < _ny("2022-12-30 15:00")
    assert daily["available_at"].max() < pd.Timestamp(CUTOFF, tz="UTC")
    copper = monthly.loc[monthly["root"].eq("HG") & monthly["decision_date"].eq(end)].iloc[0]
    assert copper["report_date"] == date(2022, 12, 20)
    assert copper["code"] == "085692"
    assert copper["open_interest"] == 1
    cl = daily.loc[daily["root"].eq("CL") & daily["open_interest"].notna()].iloc[0]
    assert cl["open_interest"] == 6
    assert cl["n_expiries"] == 3
    assert cl["available_at"] == _ny("2022-12-30 09:06")
    assert daily.loc[daily["trade_date"].eq(end), "open_interest"].isna().all()
    mark = marks.loc[marks["root"].eq("CL") & marks["decision_date"].eq(end)].iloc[0]
    assert (mark["symbol"], mark["close"], mark["mark_ts"]) == ("CLF3", 5, _ny("2022-12-30 14:55"))
    assert mark["used_fallback"]

    holiday, regular, roll = equity.loc[equity["root"].eq("ES")].itertuples(index=False)
    assert holiday.holiday_shortened
    assert holiday.missing_1559
    assert pd.isna(holiday.close)
    assert regular.volume_contracts == 10  # includes second expiry, excludes spread and halt
    assert not regular.missing_1559
    assert (roll.front_symbol, roll.close, roll.prev_close) == ("ESH3", 4, 3)
    assert roll.missing_1559
    assert roll.used_fallback
    assert not roll.holiday_shortened
    assert roll.available_at == _ny("2022-12-30 17:00")
