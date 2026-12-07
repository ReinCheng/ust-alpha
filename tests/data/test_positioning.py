import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from ustalpha.data import positioning as pos
from ustalpha.data.funding import write_table

# CFTC 2026 release schedule (dates marked * are holiday delays), checked 2026-12-06:
# https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm
DELAYED_2026 = {
    date(2025, 12, 30): date(2026, 1, 5),
    date(2026, 6, 16): date(2026, 6, 22),
    date(2026, 6, 30): date(2026, 7, 6),
    date(2026, 11, 10): date(2026, 11, 16),
    date(2026, 11, 24): date(2026, 11, 30),
    date(2026, 12, 22): date(2026, 12, 28),
}


def test_release_rule_reproduces_the_2026_schedule() -> None:
    tuesday = date(2025, 12, 30)
    while tuesday <= date(2026, 12, 22):
        expected = DELAYED_2026.get(tuesday, tuesday + timedelta(days=3))
        assert pos.cot_release_date(tuesday) == (expected, False), tuesday
        tuesday += timedelta(days=7)


def test_release_rule_shutdowns_and_guard() -> None:
    assert pos.cot_release_date(date(2025, 10, 21)) == (date(2025, 12, 2), False)
    assert pos.cot_release_date(date(2019, 1, 15)) == (date(2019, 3, 8), True)
    assert pos.cot_release_date(date(2013, 10, 8)) == (date(2013, 11, 8), True)
    # Monday as-of date in a holiday week (Christmas 2018 fell in the shutdown; use 2012).
    assert pos.cot_release_date(date(2012, 12, 24)) == (date(2012, 12, 31), False)
    with pytest.raises(ValueError, match="Thursday"):
        pos.cot_release_date(date(2026, 12, 3))


def test_tff_available_at_in_utc() -> None:
    out = pos.tff_available_at(pd.Series(pd.to_datetime(["2026-12-01", "2019-01-08"], utc=True)))
    assert list(out["available_at"]) == [
        pd.Timestamp("2026-12-04 20:30", tz="UTC"),
        pd.Timestamp("2019-03-08 20:30", tz="UTC"),
    ]
    assert list(out["release_estimated"]) == [False, True]


@pytest.mark.parametrize(
    ("vendor", "name"),
    [
        ("Open_Interest_All", "open_interest_contracts"),
        ("Dealer_Positions_Long_All", "dealer_long_contracts"),
        ("Change_in_Lev_Money_Short_All", "chg_lev_money_short_contracts"),
        ("Pct_of_OI_Asset_Mgr_Long_All", "pct_oi_asset_mgr_long_pct"),
        ("Traders_Tot_All", "traders_tot_count"),
        ("Conc_Net_LE_4_TDR_Long_All", "conc_net_le_4_tdr_long_pct"),
        ("NonRept_Positions_Short_All", "nonrept_short_contracts"),
    ],
)
def test_tff_column_names(vendor: str, name: str) -> None:
    assert pos.tff_column_name(vendor) == name


HEADER = (
    "Market_and_Exchange_Names,As_of_Date_In_Form_YYMMDD,Report_Date_as_YYYY-MM-DD,"
    "CFTC_Contract_Market_Code,CFTC_Market_Code,CFTC_Region_Code,CFTC_Commodity_Code,"
    "Open_Interest_All,Dealer_Positions_Long_All,Lev_Money_Positions_Short_All,"
    "Pct_of_Open_Interest_All,Traders_Tot_All,Contract_Units,CFTC_SubGroup_Code,"
    "FutOnly_or_Combined\n"
)


def _text(*rows: str) -> str:
    return HEADER + "".join(rows)


def test_parse_tff_selects_rates_markets() -> None:
    text = _text(
        '"UST 10Y NOTE - CHICAGO BOARD OF TRADE",261124,2026-11-24,043602,CBT,00,043,'
        "5000000,700000,1200000,100.0,300,(CONTRACTS OF $100000),F10,FutOnly\n",
        '"10-YEAR U.S. TREASURY NOTES - CHICAGO BOARD OF TRADE",161227,'
        '"12/27/2016 12:00:00 AM",043602,CBT,00,043,3000000,400000,.,100.0,250,X,F10,FutOnly\n',
        '"AUSTRALIAN DOLLAR - CHICAGO MERCANTILE EXCHANGE",261124,2026-11-24,232741,CME,00,232,'
        "100,1,2,100.0,10,X,F20,FutOnly\n",
        '"NEW SOFR THING - CME",261124,2026-11-24,134999,CME,00,134,1,1,1,100.0,1,X,F10,FutOnly\n',
    )
    frame = pos.parse_tff(text, report_type="futures_only")
    assert list(frame["contract_code"]) == ["043602", "043602", "134999"]
    assert list(frame["contract"].fillna("")) == ["ZN", "ZN", ""]
    assert list(frame["group"]) == ["treasury_10y", "treasury_10y", "sofr"]
    assert frame["report_date"].iloc[0] == pd.Timestamp("2016-12-27", tz="UTC")
    assert pd.isna(frame["lev_money_short_contracts"].iloc[0])
    assert frame["open_interest_contracts"].iloc[1] == 5_000_000
    assert frame["traders_tot_count"].iloc[1] == 300
    assert "pct_of_open_interest" not in " ".join(frame.columns)
    # 2016-12-27 week: Monday 12-26 is the holiday (before the as-of date), release Friday.
    assert frame["available_at"].iloc[0] == pd.Timestamp("2016-12-30 20:30", tz="UTC")
    # 2026-11-24 week: Thanksgiving Thursday, release Monday 2026-11-30.
    assert frame["available_at"].iloc[1] == pd.Timestamp("2026-11-30 20:30", tz="UTC")
    everything = pos.parse_tff(text, report_type="combined", rates_only=False)
    assert len(everything) == 4
    assert set(everything["report_type"]) == {"combined"}


def test_parse_tff_rejects_bad_input() -> None:
    with pytest.raises(ValueError, match="report_type"):
        pos.parse_tff(HEADER, report_type="options")
    with pytest.raises(ValueError, match="missing columns"):
        pos.parse_tff("a,b\n1,2\n", report_type="combined")
    row = '"UST 2Y NOTE - CBT",261124,2026-11-24,042601,CBT,00,042,1,1,1,100.0,1,X,F10,F\n'
    with pytest.raises(ValueError, match="repeats"):
        pos.parse_tff(_text(row, row), report_type="futures_only")
    bad_date = row.replace("2026-11-24", "2026-11-17")
    with pytest.raises(ValueError, match="disagree"):
        pos.parse_tff(_text(bad_date), report_type="futures_only")


def test_read_tff_zip() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("FinFutYY.txt", "caf\xe9".encode("latin-1"))
    assert pos.read_tff_zip(buffer.getvalue()) == "caf\xe9"
    two = io.BytesIO()
    with zipfile.ZipFile(two, "w") as archive:
        archive.writestr("a.txt", "x")
        archive.writestr("b.txt", "y")
    with pytest.raises(ValueError, match="expected one file"):
        pos.read_tff_zip(two.getvalue())


def test_tff_reader_filters(tmp_path: Path) -> None:
    row = '"UST 2Y NOTE - CBT",261124,2026-11-24,042601,CBT,00,042,1,1,1,100.0,1,X,F10,F\n'
    row2 = '"FED FUNDS - CBT",261124,2026-11-24,045601,CBT,00,045,1,1,1,100.0,1,X,F10,F\n'
    frames = [
        pos.parse_tff(_text(row, row2), report_type="futures_only"),
        pos.parse_tff(_text(row), report_type="combined"),
    ]
    write_table(pd.concat(frames, ignore_index=True), tmp_path / "tff", by_year="report_date")
    fut = pos.tff(root=tmp_path / "tff", groups=("fed_funds",), start=date(2026, 1, 1))
    assert list(fut["contract"]) == ["ZQ"]
    assert len(pos.tff("combined", end=date(2026, 12, 31), root=tmp_path / "tff")) == 1
    with pytest.raises(ValueError, match="report_type"):
        pos.tff("options", root=tmp_path / "tff")
