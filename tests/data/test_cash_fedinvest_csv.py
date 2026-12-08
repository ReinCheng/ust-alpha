import gzip
import json
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest

from ustalpha.data.cash import (
    FEDINVEST_COLUMNS,
    FedInvestParseError,
    add_release_times,
    add_yields,
    build_fedinvest_table,
    parse_fedinvest_csv,
    parse_fedinvest_page,
    prices,
    read_fedinvest_sources,
)

DAY = date(2026, 3, 6)
NOTE = "000000002,MARKET BASED NOTE,0.04125,02/15/2036,,100.25,100.125,100.5"
ROWS = (
    "000000001,MARKET BASED BILL,0,04/30/2026,,0,99.25,99.5",
    NOTE,
    "000000003,MARKET BASED BOND,0.04250,11/15/2055,11/15/2050,98.5,0,98.75",
    "000000004,TIPS,0.01875,01/15/2036,,97.5,97.25,0",
    "000000005,MARKET BASED FRN,0.0012549873,01/31/2028,,100.25,100.125,100.5",
)


def _page(day: date, rows: tuple[str, ...]) -> str:
    header = "".join(f"<th>{column}</th>" for column in FEDINVEST_COLUMNS)
    body = "".join(
        "<tr>" + "".join(f"<td>{value}</td>" for value in row.split(",")) + "</tr>" for row in rows
    )
    return f'Prices For: {day:%B %d, %Y}<table class="data1"><tr>{header}</tr>{body}</table>'


def test_csv_types_dates_prices_and_html_parity() -> None:
    csv = "\ufeff" + "\r\n".join(ROWS).replace("TIPS,", '"TIPS",') + "\r\n\r\n"
    parsed = parse_fedinvest_csv(csv, DAY)
    html_rows = tuple(
        ",".join([cusip, kind, rate, *tail])
        for (cusip, kind, _, *tail), rate in zip(
            (row.split(",") for row in ROWS),
            ("0.000%", "4.125%", "4.250%", "1.875%", "0.125%"),
            strict=True,
        )
    )
    pd.testing.assert_frame_equal(parsed, parse_fedinvest_page(_page(DAY, html_rows), DAY))
    assert parsed["date"].eq(pd.Timestamp(DAY)).all()
    assert parsed["security_type"].tolist() == ["bill", "note", "bond", "tips", "frn"]
    assert parsed["coupon_pct"].tolist() == [0.0, 4.125, 4.25, 1.875, 0.125]
    assert parsed["maturity"].iloc[0] == pd.Timestamp("2026-04-30")
    assert parsed["call_date"].iloc[2] == pd.Timestamp("2050-11-15")
    assert parsed["call_date"].isna().sum() == 4
    assert parsed[["buy_px", "sell_px", "eod_px"]].isna().sum().to_dict() == {
        "buy_px": 1,
        "sell_px": 1,
        "eod_px": 1,
    }
    tips = parsed.iloc[3]
    assert tips["buy_px"] == 97.5
    assert pd.isna(parsed["buy_px"].iloc[0])
    assert pd.isna(parsed["sell_px"].iloc[2])
    assert pd.isna(tips["eod_px"])
    assert add_yields(parsed).filter(like="yield_pct").iloc[4].isna().all()


def test_csv_release_times_use_next_price_date_across_dst() -> None:
    following = date(2026, 3, 9)
    parsed = pd.concat(
        [parse_fedinvest_csv(NOTE, day) for day in (DAY, following)], ignore_index=True
    )
    known = [pd.Timestamp(DAY), pd.Timestamp(following)]
    rows = add_release_times(parsed, known)
    assert rows["buy_sell_available_at"].tolist() == [
        pd.Timestamp("2026-03-06 18:00", tz="UTC"),
        pd.Timestamp("2026-03-09 17:00", tz="UTC"),
    ]
    assert rows["eod_available_at"].tolist() == [
        pd.Timestamp("2026-03-09 17:00", tz="UTC"),
        pd.Timestamp("2026-03-10 17:00", tz="UTC"),
    ]


@pytest.mark.parametrize(
    ("csv", "message"),
    [("000000002,MARKET BASED NOTE", "without eight fields"), ('"unclosed', "malformed")],
)
def test_rejects_malformed_csv(csv: str, message: str) -> None:
    with pytest.raises(FedInvestParseError, match=message):
        parse_fedinvest_csv(csv, DAY)


def _write_inbox(raw: Path, loose_csv: str) -> None:
    inbox = raw / "manual_inbox"
    loose = inbox / "fedinvest_2026-03"
    loose.mkdir(parents=True)
    (loose / f"fedinvest_{DAY}.csv").write_text(loose_csv, encoding="utf-8")
    with ZipFile(inbox / "fedinvest_2026-03.zip", "w") as archive:
        archive.writestr(f"fedinvest_2026-03/fedinvest_{DAY}.csv", NOTE)
        archive.writestr("fedinvest_2026-03-09.csv", NOTE)


def test_build_combines_sources_and_uses_csv_on_overlap(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _write_inbox(raw, NOTE + "\n")
    web_days = [date(2026, 3, 5), DAY]
    body = "000000002,MARKET BASED NOTE,4.125%,02/15/2036,,100.25,100.125,0"
    for day in web_days:
        (raw / f"{day}.html.gz").write_bytes(gzip.compress(_page(day, (body,)).encode()))
    manifest = [
        {
            "date": str(day),
            "status": "prices",
            "rows": 1,
            "path": f"{day}.html.gz",
            "fetched_at_utc": "2026-03-10T00:00Z",
        }
        for day in web_days
    ]
    (raw / "manifest.jsonl").write_text(
        "\n".join(json.dumps(record) for record in manifest), encoding="utf-8"
    )
    master = tmp_path / "securities"
    master.mkdir()
    parse_fedinvest_csv(NOTE, DAY)[
        ["cusip", "security_type", "coupon_pct", "maturity", "call_date"]
    ].to_parquet(master / "securities.parquet")
    sources = read_fedinvest_sources(raw)
    assert sources.duplicate_copies == 1
    assert pd.isna(sources.web[DAY]["eod_px"].iloc[0])

    out = tmp_path / "cash"
    assert build_fedinvest_table(raw, out, master) == {
        "price_dates": 3,
        "no_price_dates": 0,
        "rows": 3,
        "years": 1,
    }
    table = prices(root=out)
    expected_days = pd.to_datetime(["2026-03-05", "2026-03-06", "2026-03-09"])
    assert table["date"].tolist() == list(expected_days)
    assert pd.isna(table["eod_px"].iloc[0])
    assert table["eod_px"].iloc[1:].tolist() == [100.5, 100.5]
    assert table["eod_available_at"].tolist()[:2] == [
        pd.Timestamp("2026-03-06 18:00", tz="UTC"),
        pd.Timestamp("2026-03-09 17:00", tz="UTC"),
    ]


def test_inbox_rejects_disagreeing_zip_and_loose_copies(tmp_path: Path) -> None:
    _write_inbox(tmp_path, NOTE.replace("100.5", "101.5"))
    with pytest.raises(FedInvestParseError, match="copies disagree on 1 price dates: 2026-03-06"):
        read_fedinvest_sources(tmp_path)
