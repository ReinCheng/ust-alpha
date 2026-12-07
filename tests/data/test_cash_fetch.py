import gzip
import io
import json
from datetime import date
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs

import pytest

from scripts import fetch_fedinvest as fetch

FIXTURES = Path(__file__).parent / "fixtures"
PAGE = (FIXTURES / "fedinvest_2026-12-03.html").read_bytes()
FORM = b'<form><input type="hidden" name="_csrf" value="form-token" /></form>'


class _Response(io.BytesIO):
    def __init__(self, status: int, body: bytes) -> None:
        super().__init__(body)
        self.status = status
        self.headers = Message()


def _redirect() -> HTTPError:
    headers = Message()
    headers["Location"] = fetch.DETAIL_URL
    return HTTPError(fetch.FORM_URL, 302, "Found", headers, io.BytesIO(b""))


def _refused(code: int) -> HTTPError:
    return HTTPError(fetch.FORM_URL, code, "Refused", Message(), io.BytesIO(b"no"))


class _Opener:
    """Plays a fixed script of responses and records each request."""

    def __init__(self, replies: list[_Response | HTTPError]) -> None:
        self.replies = replies
        self.requests: list[tuple[str, dict[str, list[str]], dict[str, str]]] = []

    def open(self, request: object, timeout: float) -> _Response:
        data = getattr(request, "data", None)
        form = parse_qs(data.decode()) if data else {}
        self.requests.append((request.full_url, form, dict(request.header_items())))  # type: ignore[attr-defined]
        reply = self.replies.pop(0)
        if isinstance(reply, HTTPError):
            raise reply
        return reply


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch.time, "sleep", lambda _: None)


def _session(replies: list[_Response | HTTPError]) -> tuple[fetch.FedInvestSession, _Opener]:
    opener = _Opener(replies)
    session = fetch.FedInvestSession(min_interval_s=0)
    session._opener = opener  # type: ignore[assignment]
    return session, opener


def test_session_gets_form_posts_with_token_and_follows_with_referer() -> None:
    session, opener = _session(
        [_Response(200, FORM), _redirect(), _Response(200, PAGE), _redirect(), _Response(200, PAGE)]
    )
    assert session.fetch_day(date(2026, 12, 3)) == PAGE
    get_form, post, detail = opener.requests[:3]
    assert get_form[0] == fetch.FORM_URL
    assert post[1] == {
        "priceDate": ["2026-12-03"],
        "_csrf": ["form-token"],
        "submit": ["Show Prices"],
    }
    assert detail[0] == fetch.DETAIL_URL
    assert detail[2]["Referer"] == fetch.FORM_URL
    assert "ustalpha" in detail[2]["User-agent"]
    # The next date reuses the session and the token from the detail page.
    session.fetch_day(date(2026, 12, 2))
    assert opener.requests[3][1]["_csrf"] == ["fixture-token"]
    assert len(opener.requests) == 5


def test_a_second_403_stops_the_run() -> None:
    session, opener = _session(
        [_Response(200, FORM), _refused(403), _Response(200, FORM), _refused(403)]
    )
    with pytest.raises(fetch.RefusedError, match="HTTP 403"):
        session.fetch_day(date(2026, 12, 3))
    assert len(opener.requests) == 4  # one session renewal, no further retries


def test_429_stops_at_once() -> None:
    session, _ = _session([_Response(200, FORM), _refused(429)])
    with pytest.raises(fetch.RefusedError, match="HTTP 429"):
        session.fetch_day(date(2026, 12, 3))


def test_server_errors_are_retried() -> None:
    session, opener = _session(
        [_Response(200, FORM), _refused(503), _redirect(), _Response(200, PAGE)]
    )
    assert session.fetch_day(date(2026, 12, 3)) == PAGE
    assert len(opener.requests) == 4


def test_weekdays() -> None:
    days = list(fetch.weekdays(date(2026, 12, 4), date(2026, 12, 8)))
    assert days == [date(2026, 12, 4), date(2026, 12, 7), date(2026, 12, 8)]


def test_save_day_keeps_every_copy_and_marks_missing_eod(tmp_path: Path) -> None:
    stale = PAGE.replace(b"<td>98.171683</td>", b"<td>0.000000</td>")  # two EOD cells
    first = fetch.save_day(tmp_path, date(2026, 12, 3), PAGE)
    assert first["status"] == "prices"
    assert first["rows"] == 7
    assert first["eod_rows"] == 7
    assert first["path"] == "html/2026/2026-12-03.html.gz"
    second = fetch.save_day(tmp_path, date(2026, 12, 3), stale)
    assert second["path"] != first["path"]
    assert second["eod_rows"] == 5
    assert gzip.decompress((tmp_path / str(first["path"])).read_bytes()) == PAGE
    with pytest.raises(RuntimeError, match="shows prices for 2026-12-03"):
        fetch.save_day(tmp_path, date(2026, 12, 4), PAGE)


def test_done_dates_refetches_pages_without_eod(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.jsonl"
    assert fetch.done_dates(manifest) == set()
    records = [
        {"date": "2026-12-02", "status": "prices"},  # old record without eod_rows: final
        {"date": "2026-12-03", "status": "prices", "eod_rows": 0},
        {"date": "2026-12-04", "status": "prices", "eod_rows": 0},
        {"date": "2026-12-04", "status": "prices", "eod_rows": 465},
        {"date": "2026-11-26", "status": "no_prices", "eod_rows": 0},
    ]
    manifest.write_text("".join(json.dumps(r) + "\n" for r in records))
    assert fetch.done_dates(manifest) == {date(2026, 12, 2), date(2026, 12, 4), date(2026, 11, 26)}


def test_fetch_appends_the_manifest_and_stops_when_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = {date(2026, 12, 3): PAGE}

    def fake_fetch_day(self: fetch.FedInvestSession, day: date) -> bytes:
        if day not in pages:
            raise fetch.RefusedError("HTTP 429")
        return pages[day]

    monkeypatch.setattr(fetch.FedInvestSession, "fetch_day", fake_fetch_day)
    assert fetch.fetch([date(2026, 12, 3)], tmp_path) == 0
    assert fetch.fetch([date(2026, 12, 3)], tmp_path) == 0  # resumes: nothing to do
    assert len((tmp_path / "manifest.jsonl").read_text().splitlines()) == 1
    assert fetch.fetch([date(2026, 12, 4), date(2026, 12, 3)], tmp_path) == 3
    assert fetch.fetch([date(2026, 12, 3)], tmp_path, refetch=True) == 0
    assert len((tmp_path / "manifest.jsonl").read_text().splitlines()) == 2


def test_import_pages_files_by_heading_and_skips_duplicates(tmp_path: Path) -> None:
    src = tmp_path / "saved"
    src.mkdir()
    (src / "Historical Prices.html").write_bytes(PAGE)
    (src / "copy.htm").write_bytes(PAGE)
    (src / "empty.html").write_bytes(b"<html><body>no table</body></html>")
    (src / "notes.txt").write_text("ignored")
    raw = tmp_path / "raw"
    counts = fetch.import_pages(src, raw)
    assert counts == {"imported": 1, "skipped_no_date": 1, "skipped_duplicate": 1}
    lines = (raw / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["date"] == "2026-12-03"
    assert record["source"] == "manual"
    assert gzip.decompress((raw / record["path"]).read_bytes()) == PAGE
    assert fetch.import_pages(src, raw)["skipped_duplicate"] == 2
