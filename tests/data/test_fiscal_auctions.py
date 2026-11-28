import json
from datetime import date
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import pytest

from ustalpha.data.fiscal_auctions import AUCTIONS_URL, fetch_auctions, tidy_auctions

FIXTURE = Path(__file__).parent / "fixtures" / "fiscal_auctions_sample.json"
SHARES = ["dealer_share", "direct_share", "indirect_share"]


@pytest.fixture
def auction_rows() -> list[dict[str, str]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_tidy_parses_units_dates_and_reopenings(auction_rows) -> None:
    actual = tidy_auctions(auction_rows)
    first, reopening = actual.iloc[0], actual.iloc[1]

    assert len(actual) == len(auction_rows)
    assert first["cusip"] == reopening["cusip"] == "91282CQW2"
    assert first["security_type"] == "Note"
    assert reopening["security_term"] == "9-Year 10-Month"
    assert pd.api.types.is_bool_dtype(actual["reopening"])
    assert not first["reopening"]
    assert reopening["reopening"]
    assert first["auction_date"] == pd.Timestamp("2026-02-11")
    assert first["issue_date"] == pd.Timestamp("2026-02-17")
    assert first["maturity_date"] == pd.Timestamp("2036-02-15")
    assert first["offering_amt_usd"] == 42_000_000_000.0
    assert first["total_tendered_usd"] == 112_120_000_000.0
    assert first["total_accepted_usd"] == 44_500_000_000.0
    assert first["soma_accepted_usd"] == 2_500_000_000.0
    assert actual.filter(like="_usd").dtypes.eq("float64").all()
    assert first["bid_to_cover"] == pytest.approx(2.61)
    assert reopening["high_yield_pct"] == pytest.approx(4.295)
    assert reopening["int_rate_pct"] == pytest.approx(4.25)


def test_est_edt_and_nonstandard_close(auction_rows) -> None:
    actual = tidy_auctions(auction_rows)

    assert str(actual["announced_at_utc"].dt.tz) == "UTC"
    assert str(actual["results_at_utc"].dt.tz) == "UTC"
    assert actual.loc[0, "announced_at_utc"] == pd.Timestamp("2026-02-04 16:00Z")
    assert actual.loc[1, "announced_at_utc"] == pd.Timestamp("2026-04-02 15:00Z")
    assert actual.loc[0, "results_at_utc"] == pd.Timestamp("2026-02-11 18:02Z")
    assert actual.loc[1, "results_at_utc"] == pd.Timestamp("2026-04-08 17:02Z")
    assert actual.loc[4, "results_at_utc"] == pd.Timestamp("2026-10-28 15:32Z")


def test_bidder_shares_exclude_soma(auction_rows) -> None:
    actual = tidy_auctions(auction_rows)
    first = actual.loc[0, SHARES]

    assert first.tolist() == pytest.approx([6.0 / 42.0, 7.4 / 42.0, 28.5 / 42.0])
    assert first.sum() == pytest.approx(41.9 / 42.0)
    assert actual.loc[1, SHARES].sum() == pytest.approx(38.87 / 39.0)


@pytest.mark.parametrize("soma_accepted", ["null", "44500000000", "45000000000"])
def test_shares_require_positive_known_denominator(auction_rows, soma_accepted) -> None:
    auction_rows[0]["soma_accepted"] = soma_accepted
    assert tidy_auctions(auction_rows).loc[0, SHARES].isna().all()


def test_pending_auction_keeps_announced_terms_and_missing_results(auction_rows) -> None:
    actual = tidy_auctions(auction_rows)
    pending = actual.loc[actual["cusip"].eq("91282CSF8")].iloc[0]

    assert pending["offering_amt_usd"] == 39_000_000_000.0
    assert pending["announced_at_utc"] == pd.Timestamp("2026-12-03 16:00Z")
    assert pending["results_at_utc"] == pd.Timestamp("2026-12-09 18:02Z")
    assert pending.loc["total_tendered_usd":"indirect_share"].isna().all()


def test_literal_null_and_missing_timing_on_completed_auction(auction_rows) -> None:
    historical = {**auction_rows[3], "announcemt_date": "null", "reopening": "null"}
    actual = tidy_auctions([historical]).iloc[0]

    assert actual["security_type"] == "TIPS"
    assert pd.isna(actual["announced_at_utc"])
    assert pd.isna(actual["results_at_utc"])
    assert pd.isna(actual["reopening"])
    assert pd.isna(actual["direct_bidder_accepted_usd"])
    assert actual["high_yield_pct"] == pytest.approx(1.655)


def test_auction_key_deduplicates_identical_rows_and_rejects_conflicts(auction_rows) -> None:
    first = auction_rows[0]

    assert len(tidy_auctions([first, first.copy()])) == 1
    with pytest.raises(ValueError, match="Conflicting Fiscal Data rows"):
        tidy_auctions([first, {**first, "high_yield": "5.000000"}])


def _response(rows, total_pages: int = 1) -> BytesIO:
    return BytesIO(json.dumps({"data": rows, "meta": {"total-pages": total_pages}}).encode())


def test_fetch_paginates_using_inclusive_bounds(auction_rows) -> None:
    pages = []

    def fake_open(url: str, *, timeout: float) -> BytesIO:
        assert url.split("?", 1)[0] == AUCTIONS_URL
        assert timeout > 0
        query = parse_qs(urlsplit(url).query)
        assert query["filter"] == [
            "auction_date:gte:2026-02-11,auction_date:lte:2026-04-08,security_type:in:(Note,Bond)"
        ]
        assert query["sort"] == ["auction_date"]
        assert query["page[size]"] == ["10000"]
        page = int(query["page[number]"][0])
        pages.append(page)
        return _response([auction_rows[page - 1]], total_pages=2)

    actual = fetch_auctions(
        date(2026, 2, 11), date(2026, 4, 8), security_types=("Note", "Bond"), session=fake_open
    )

    assert pages == [1, 2]
    pd.testing.assert_frame_equal(actual, tidy_auctions(auction_rows[:2]))


def test_fetch_selects_floating_rate_notes_by_flag(auction_rows) -> None:
    def fake_open(url: str, *, timeout: float) -> BytesIO:
        query = parse_qs(urlsplit(url).query)
        assert query["filter"] == ["auction_date:gte:2026-01-01,security_type:in:(Note)"]
        return _response([auction_rows[0], auction_rows[4]])

    actual = fetch_auctions(date(2026, 1, 1), security_types=("FRN",), session=fake_open)

    assert actual["security_type"].tolist() == ["FRN"]
    assert pd.isna(actual.loc[0, "high_yield_pct"])
    assert pd.isna(actual.loc[0, "int_rate_pct"])


def test_fetch_retries_rate_limit_and_server_error(auction_rows) -> None:
    errors = iter([429, 503])
    waits = []
    urls = []

    def fake_open(url: str, *, timeout: float) -> BytesIO:
        urls.append(url)
        code = next(errors, None)
        if code is not None:
            raise HTTPError(url, code, "try again", None, None)
        return _response(auction_rows[:1])

    actual = fetch_auctions(date(2026, 2, 11), session=fake_open, sleep=waits.append)

    assert len(actual) == 1
    assert len(urls) == 3
    assert len(set(urls)) == 1
    assert waits == [1, 2]


@pytest.mark.parametrize(("status", "expected_waits"), [(404, []), (500, [1, 2, 4, 8])])
def test_fetch_raises_nonretryable_and_exhausted_http_errors(status, expected_waits) -> None:
    waits = []
    calls = []

    def fake_open(url: str, *, timeout: float) -> BytesIO:
        calls.append(url)
        raise HTTPError(url, status, "failure", None, None)

    with pytest.raises(HTTPError, match=str(status)):
        fetch_auctions(date(2026, 2, 11), session=fake_open, sleep=waits.append)

    assert waits == expected_waits
    assert len(calls) == len(waits) + 1
