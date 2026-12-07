import gzip
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.data.cash import (
    FedInvestParseError,
    add_release_times,
    build_fedinvest_table,
    fedinvest_page_date,
    fedinvest_rows,
    fill_terms,
    parse_fedinvest_page,
    prices,
    read_manifest,
    type_from_cusip,
)

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = (FIXTURES / "fedinvest_2026-12-03.html").read_text(encoding="utf-8")
EMPTY = (FIXTURES / "fedinvest_2026-11-26_empty.html").read_text(encoding="utf-8")
EARLY = (FIXTURES / "fedinvest_2008-06-02.html").read_text(encoding="utf-8")


def _master() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": ["912795E72", "912828AF7", "912810DF2"],
            "security_type": ["bill", "tips", "bond"],
            "coupon_pct": [0.0, 3.0, 12.0],
            "maturity": pd.to_datetime(["2008-06-05", "2012-07-15", "2013-08-15"]),
            "call_date": pd.to_datetime([None, None, "2008-08-15"]),
        }
    )


def test_page_date_and_rows() -> None:
    assert fedinvest_page_date(PAGE) == date(2026, 12, 3)
    rows = fedinvest_rows(PAGE)
    assert len(rows) == 7
    assert rows[0] == [
        "912797WE3",
        "MARKET BASED BILL",
        "0.000%",
        "12/08/2026",
        "",
        "0.000000",
        "98.711544",
        "98.722544",
    ]
    assert fedinvest_page_date(EMPTY) == date(2026, 11, 26)
    assert fedinvest_rows(EMPTY) == []
    assert fedinvest_page_date("<html></html>") is None


def test_parse_types_units_and_zero_prices() -> None:
    frame = parse_fedinvest_page(PAGE, date(2026, 12, 3)).set_index("cusip")
    assert frame.loc["912797WE3", "security_type"] == "bill"
    assert frame.loc["91282CRX1", "security_type"] == "note"
    assert frame.loc["912810UY2", "security_type"] == "bond"
    assert frame.loc["91282CRS2", "security_type"] == "frn"
    assert frame.loc["912828V49", "security_type"] == "tips"
    assert frame.loc["91282CRX1", "coupon_pct"] == 5.0
    assert frame.loc["91282CRX1", "maturity"] == pd.Timestamp("2036-11-15")
    assert frame.loc["91282CRX1", "eod_px"] == 98.171683
    # A zero in the source is a missing price, not a price of zero.
    assert np.isnan(frame.loc["912797WE3", "buy_px"])
    assert np.isnan(frame.loc["912828V49", "buy_px"])
    assert frame.loc["912828V49", "sell_px"] == 98.234183
    assert frame["call_date"].isna().all()
    assert (frame["date"] == pd.Timestamp("2026-12-03")).all()


def test_parse_empty_page_has_no_rows() -> None:
    assert parse_fedinvest_page(EMPTY, date(2026, 11, 26)).empty


def test_parse_rejects_wrong_date_and_header() -> None:
    with pytest.raises(FedInvestParseError, match="shows prices for 2026-12-03"):
        parse_fedinvest_page(PAGE, date(2026, 12, 4))
    with pytest.raises(FedInvestParseError, match="unexpected FedInvest header"):
        fedinvest_rows(PAGE.replace("<th>END OF DAY</th>", "<th>CLOSE</th>"))
    with pytest.raises(FedInvestParseError, match="unknown FedInvest security types"):
        parse_fedinvest_page(PAGE.replace(">TIPS<", ">STRIPS<"), date(2026, 12, 3))


def test_early_pages_take_terms_from_the_master() -> None:
    parsed = parse_fedinvest_page(EARLY, date(2008, 6, 2))
    assert parsed["security_type"].isna().all()
    assert parsed["coupon_pct"].isna().all()
    assert parsed["maturity"].isna().all()
    filled = fill_terms(parsed, _master()).set_index("cusip")
    assert filled["terms_from_master"].all()
    assert filled.loc["912828AF7", "security_type"] == "tips"
    assert filled.loc["912828AF7", "coupon_pct"] == 3.0
    assert filled.loc["912810DF2", "call_date"] == pd.Timestamp("2008-08-15")
    assert filled.loc["912795E72", "maturity"] == pd.Timestamp("2008-06-05")


def test_fill_terms_keeps_page_values_and_guesses_unknown_types() -> None:
    parsed = parse_fedinvest_page(PAGE, date(2026, 12, 3))
    filled = fill_terms(parsed, _master())
    assert not filled["terms_from_master"].any()
    pd.testing.assert_series_equal(filled["coupon_pct"], parsed["coupon_pct"])
    early = parse_fedinvest_page(EARLY, date(2008, 6, 2))
    guessed = fill_terms(early, _master().iloc[:0]).set_index("cusip")["security_type"]
    assert guessed["912795E72"] == "bill"
    assert guessed["912810DF2"] == "bond"
    assert pd.isna(guessed["912828AF7"])  # notes and TIPS share the prefix


def test_type_from_cusip_prefixes() -> None:
    assert type_from_cusip("912796ZZ1") == "bill"
    assert type_from_cusip("912810UY2") == "bond"
    assert type_from_cusip("91282CRX1") is None


def test_release_times_follow_new_york_clock_and_next_price_date() -> None:
    frame = pd.DataFrame({"date": pd.to_datetime(["2026-07-02", "2026-11-25", "2026-12-04"])})
    known = list(pd.to_datetime(["2026-07-02", "2026-07-06", "2026-11-25", "2026-11-27"]))
    known.append(pd.Timestamp("2026-12-04"))
    out = add_release_times(frame, known)
    assert list(out["buy_sell_available_at"]) == [
        pd.Timestamp("2026-07-02 17:00", tz="UTC"),  # 13:00 EDT
        pd.Timestamp("2026-11-25 18:00", tz="UTC"),  # 13:00 EST
        pd.Timestamp("2026-12-04 18:00", tz="UTC"),
    ]
    assert list(out["eod_available_at"]) == [
        pd.Timestamp("2026-07-06 17:00", tz="UTC"),  # skips the 3 July holiday
        pd.Timestamp("2026-11-27 18:00", tz="UTC"),  # skips Thanksgiving
        pd.Timestamp("2026-12-07 18:00", tz="UTC"),  # last date: next weekday
    ]
    assert (out["eod_available_at"] > out["buy_sell_available_at"]).all()


def _write_raw(raw: Path, name: str, html: str) -> str:
    path = raw / "html" / name[:4] / f"{name}.html.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(html.encode()))
    return str(path.relative_to(raw))


def test_build_and_read_round_trip(tmp_path: Path) -> None:
    raw, out, master_dir = tmp_path / "raw", tmp_path / "cash", tmp_path / "sec"
    master_dir.mkdir()
    _master().to_parquet(master_dir / "securities.parquet")
    stale = PAGE.replace("<td>98.171683</td>", "<td>0.000000</td>")
    records = [
        {
            "date": "2008-06-02",
            "status": "prices",
            "rows": 3,
            "fetched_at_utc": "2026-12-07T00:00Z",
        },
        {"date": "2026-11-26", "status": "no_prices", "rows": 0, "fetched_at_utc": "2026-12-07"},
        {
            "date": "2026-12-03",
            "status": "prices",
            "rows": 7,
            "fetched_at_utc": "2026-12-07T01:00Z",
        },
        {
            "date": "2026-12-03",
            "status": "prices",
            "rows": 7,
            "fetched_at_utc": "2026-12-08T01:00Z",
        },
    ]
    _write_raw(raw, "2008-06-02", EARLY)
    _write_raw(raw, "2026-11-26", EMPTY)
    _write_raw(raw, "2026-12-03", stale)
    records[3]["path"] = _write_raw(raw, "2026-12-03__20261208T010000Z", PAGE)
    (raw / "manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))

    manifest = read_manifest(raw)
    assert len(manifest) == 3
    assert manifest["path"].iloc[-1].endswith("2026-12-03__20261208T010000Z.html.gz")

    summary = build_fedinvest_table(raw, out, master_dir)
    assert summary == {"price_dates": 2, "no_price_dates": 1, "rows": 10, "years": 2}
    assert sorted(p.parent.name for p in out.glob("*/part.parquet")) == ["year=2008", "year=2026"]

    table = prices(root=out)
    assert table.groupby("date").size().to_dict() == {
        pd.Timestamp("2008-06-02"): 3,
        pd.Timestamp("2026-12-03"): 7,
    }
    assert not table.duplicated(["date", "cusip"]).any()
    note = table.set_index("cusip").loc["91282CRX1"]
    assert note["eod_px"] == 98.171683  # the refetched page wins
    assert note["eod_available_at"] == pd.Timestamp("2026-12-04 18:00", tz="UTC")
    recent = prices("2026-01-01", "2026-12-31", cusips=["91282CRX1"], root=out, with_yields=True)
    assert len(recent) == 1
    assert 5.1 < recent["eod_yield_pct"].iloc[0] < 5.35  # synthetic price 1.23 below par
    with pytest.raises(ValueError, match="no FedInvest prices"):
        prices("2020-01-01", "2020-12-31", root=out)
    with pytest.raises(FileNotFoundError):
        prices(root=tmp_path / "missing")


def test_build_needs_the_security_master(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _write_raw(raw, "2026-12-03", PAGE)
    record = {"date": "2026-12-03", "status": "prices", "rows": 7, "fetched_at_utc": "2026-12-07"}
    (raw / "manifest.jsonl").write_text(json.dumps(record) + "\n")
    with pytest.raises(FileNotFoundError, match="security master missing"):
        build_fedinvest_table(raw, tmp_path / "out", tmp_path / "nothing")
