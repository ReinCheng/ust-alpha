#!/usr/bin/env python3
"""Fetch the Federal Reserve Board's speech and testimony listings into ``data/speeches/`` (SPK-1).

Usage: uv run --locked python scripts/fetch_fed_speeches.py [--out DIR] [--no-pdf] [--start 2010]

Sources (federalreserve.gov, public, no key; one request at a time with a short sleep; generic client
name; every response is cached under ``raw/`` so a rerun only fetches what is missing):

- ``/json/ne-speeches.json`` and ``/json/ne-testimony.json``: the feeds behind the site's speech
  filter (``/newsevents/speeches-testimony.htm``). One row per item: date and clock time (New York,
  no zone given), speaker with title, title, venue, link.
- The yearly listing pages linked from that page (``/newsevents/<y>-speeches.htm``,
  ``<y>speech.htm``, ``<y>testimony.htm``, ``<y>-testimony.htm``): date only; used to check that the
  feed is complete.
- Each item's own page and its PDF (``/newsevents/speech/files/<slug>.pdf``): the PDF's cover line
  "For release on delivery, 12:15 p.m. EST" gives the release clock time WITH its time zone.
- ``/json/calendar.json``: the Board's public calendar (2017 on): scheduled time of speeches,
  discussions (no prepared text) and testimony.

Writes (local, never committed):

- ``fed_board_speeches.csv``: one row per speech or testimony dated from ``--start``; columns
  ``kind, date, time_feed_et, time_pdf, tz_pdf, time_pdf_et, time_et, time_source, time_usable,
  time_flag, ts_utc, role, speaker, title, venue, url, prerecorded, listed_in_year_page,
  in_blackout, blackout_meeting, fomc_statement_day, fomc_minutes_day, note``.
- ``board_calendar.csv``: the calendar's Speeches and Testimony entries (date, time, kind, title).
- ``fetch_log.json``: request counts, failures and source URLs.

Blackout (FOMC Policy on External Communications of Committee Participants, adopted 2011-06-22):
from 00:00 New York on the second Saturday before a scheduled meeting begins to 23:59 New York on the
day after it ends. For meetings before 2017-01-31 the start is the Tuesday of the week before the
meeting week (the earlier rule as reported by a secondary source; not confirmed in a Fed document).
Meetings: the scheduled statement dates of ``configs/calendars/fomc_events.csv`` named in
``configs/calendars/fomc_dates.csv`` (a "26-27" name is a two-day meeting).
"""

import argparse
import csv
import html
import io
import json
import re
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from datetime import time as dt_time
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[1]
SITE = "https://www.federalreserve.gov"
UA = "research-client"
SLEEP = 0.4
NY = ZoneInfo("America/New_York")
FOMC_DATES = REPO / "configs" / "calendars" / "fomc_dates.csv"
FOMC_EVENTS = REPO / "configs" / "calendars" / "fomc_events.csv"
RULE_2017 = date(2017, 1, 31)  # blackout start moved to the second Saturday before
FEEDS = {"speech": "/json/ne-speeches.json", "testimony": "/json/ne-testimony.json"}
LISTING_INDEX = "/newsevents/speeches-testimony.htm"
CALENDAR = "/json/calendar.json"
CHI, DEN, LA = (ZoneInfo(f"America/{c}") for c in ("Chicago", "Denver", "Los_Angeles"))
# US labels name a region and are read as its wall clock on that date (covers carry occasional
# EST/EDT slips, e.g. "EST" in late March); other labels are fixed UTC offsets.
ZONES: dict[str, ZoneInfo | timedelta] = {
    **dict.fromkeys(("EST", "EDT", "ET"), NY),
    **dict.fromkeys(("CST", "CDT", "CT"), CHI),
    **dict.fromkeys(("MST", "MDT", "MT"), DEN),
    **dict.fromkeys(("PST", "PDT", "PT"), LA),
    "GMT": timedelta(0),
    "BST": timedelta(hours=1),
    "CET": timedelta(hours=1),
    "CEST": timedelta(hours=2),
    "JST": timedelta(hours=9),
}
TIME_RE = re.compile(
    r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>[ap])\.?\s?m\.?\s*"
    r"(?P<tz>E[SD]?T|C[SD]?T|M[SD]?T|P[SD]?T|GMT|BST|CET|CEST|JST)?\b"
    r"|(?P<noon>noon)\s*(?P<tz2>E[SD]?T)?",
    re.IGNORECASE,
)
ROLES = (  # first match wins; the title at the time of the item
    (re.compile(r"^Vice Chair(man)? for Supervision\b"), "Vice Chair for Supervision"),
    (re.compile(r"^Vice Chair(man)?\b"), "Vice Chair"),
    (re.compile(r"^Chair(man)? Pro Tempore\b"), "Chair"),
    (re.compile(r"^Ch(ai|ia)r(man)?\b"), "Chair"),  # one 2011 row reads "Chiarman"
    (re.compile(r"^Governor\b"), "Governor"),
)


@dataclass(slots=True, kw_only=True)
class Item:
    """One speech or testimony row of the output table."""

    kind: str
    date: str
    time_feed_et: str
    time_pdf: str = ""
    tz_pdf: str = ""
    time_pdf_et: str = ""
    time_et: str = ""
    time_source: str = ""
    time_usable: bool = False
    time_flag: str = ""
    ts_utc: str = ""
    role: str
    speaker: str
    title: str
    venue: str
    url: str
    prerecorded: bool
    listed_in_year_page: bool = False
    in_blackout: bool = False
    blackout_meeting: str = ""
    fomc_statement_day: bool = False
    fomc_minutes_day: bool = False
    note: str = ""


class Fetcher:
    """Polite cached GETs through curl (OS trust store): one at a time, a short sleep after each."""

    def __init__(self, raw: Path) -> None:
        self.raw = raw
        self.requests = 0
        self.failures: list[str] = []

    def get(self, path: str, cache: str) -> bytes | None:
        """Return the body of ``SITE + path`` (cached at ``raw/cache``); None on HTTP failure."""
        target = self.raw / cache
        if target.is_file():
            return target.read_bytes()
        cmd = ["/usr/bin/curl", "-sS", "-L", "--retry", "3", "-m", "120", "-A", UA]
        cmd += ["-w", "\n%{http_code}", SITE + path]
        out = subprocess.run(cmd, capture_output=True, check=False).stdout
        self.requests += 1
        time.sleep(SLEEP)
        body, _, code = out.rpartition(b"\n")
        if code.strip() != b"200":
            self.failures.append(f"{code.decode().strip()} {path}")
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        return body


def clean(text: str) -> str:
    """Unescape HTML entities (twice: the feeds double-escape) and squeeze whitespace."""
    return " ".join(html.unescape(html.unescape(text)).split())


def parse_feed_time(stamp: str) -> tuple[str, str]:
    """``'11/20/2026 12:15:00 PM'`` -> (``'2026-11-20'``, ``'12:15'``); a date alone -> time ``''``."""
    stamp = stamp.strip()
    for fmt, has_time in (("%m/%d/%Y %I:%M:%S %p", True), ("%m/%d/%Y", False)):
        try:
            t = datetime.strptime(stamp, fmt)
        except ValueError:
            continue
        return t.date().isoformat(), t.strftime("%H:%M") if has_time else ""
    msg = f"unparsed feed date {stamp!r}"
    raise ValueError(msg)


def role_of(speaker: str) -> str:
    """Board title at the time (Chair, Vice Chair, Vice Chair for Supervision, Governor) or Staff."""
    for pattern, role in ROLES:
        if pattern.search(speaker):
            return role
    return "Staff"


def pdf_release_time(pdf: bytes) -> tuple[str, str]:
    """(``'HH:MM'`` 24h, zone) from the cover's release line; ``('', '')`` if none is found."""
    from pypdf import PdfReader  # noqa: PLC0415 (only needed when PDFs are parsed)

    try:
        text = PdfReader(io.BytesIO(pdf)).pages[0].extract_text() or ""
    except Exception:  # a malformed PDF means "no time", never a crash
        return "", ""
    head = " ".join(text.split())[:400]
    anchor = re.search(r"release|embargo", head, re.IGNORECASE)
    if anchor is None:
        return "", ""
    m = TIME_RE.search(head, anchor.start())
    if m is None or m.start() - anchor.end() > 60:
        return "", ""
    if m.group("noon"):
        return "12:00", (m.group("tz2") or "").upper()
    hour = int(m.group("h")) % 12 + (12 if m.group("ap").lower() == "p" else 0)
    return f"{hour:02d}:{int(m.group('m') or 0):02d}", (m.group("tz") or "").upper()


def to_et(clock: str, zone: str, day: str) -> str:
    """New York clock (``HH:MM``) of ``clock`` in ``zone`` on ``day``; ``''`` if unknown or another day."""
    if not clock or zone not in ZONES:
        return ""
    h, m = map(int, clock.split(":"))
    tz = ZONES[zone]
    tzinfo = tz if isinstance(tz, ZoneInfo) else timezone(tz)
    local = datetime.combine(date.fromisoformat(day), dt_time(h, m), tzinfo=tzinfo)
    ny = local.astimezone(NY)
    return ny.strftime("%H:%M") if ny.date().isoformat() == day else ""


def meetings() -> list[tuple[date, date, str]]:
    """Scheduled FOMC meetings as (first day, last day, name)."""
    with FOMC_EVENTS.open() as f:
        scheduled = {r["date"] for r in csv.DictReader(f) if r["scheduled"] == "1"}
    out = []
    with FOMC_DATES.open() as f:
        for row in csv.DictReader(f):
            if row["kind"] != "statement" or row["date"] not in scheduled:
                continue
            end = date.fromisoformat(row["date"])
            days = 2 if "-" in row["meeting"].split("Meeting")[0] else 1
            out.append((end - timedelta(days=days - 1), end, row["meeting"].strip()))
    return out


def blackout_start(first_day: date) -> date:
    """First day of the blackout before a meeting starting on ``first_day``.

    From 2017-01-31: the second Saturday before the first day (Saturday = weekday 5). Before: the
    Tuesday of the week before the meeting week.
    """
    if first_day >= RULE_2017:
        back = (first_day.weekday() - 5) % 7 or 7
        return first_day - timedelta(days=back + 7)
    return first_day - timedelta(days=first_day.weekday() + 6)


def fomc_flags(items: list[Item]) -> None:
    """Set blackout and FOMC-day flags in place."""
    meets = meetings()
    with FOMC_DATES.open() as f:
        rows = list(csv.DictReader(f))
    statement = {r["date"] for r in rows if r["kind"] in {"statement", "unscheduled_statement"}}
    minutes = {r["date"] for r in rows if r["kind"] == "minutes"}
    for it in items:
        d = date.fromisoformat(it.date)
        it.fomc_statement_day = it.date in statement
        it.fomc_minutes_day = it.date in minutes
        for first, last, name in meets:
            if blackout_start(first) <= d <= last + timedelta(days=1):
                it.in_blackout, it.blackout_meeting = True, name
                break


def year_listings(fetch: Fetcher, index: bytes, start: int) -> set[str]:
    """Item links found on the yearly listing pages from ``start`` (to check the feeds)."""
    pages = sorted(
        set(re.findall(rb'href="(/newsevents/(\d{4})-?(?:speech|speeches|testimony)\.htm)"', index))
    )
    links: set[str] = set()
    for page, year in pages:
        if int(year) < start:
            continue
        body = fetch.get(page.decode(), f"listings/{Path(page.decode()).name}")
        if body is not None:
            links |= {
                m.decode()
                for m in re.findall(rb'href="(/newsevents/(?:speech|testimony)/[^"#]+\.htm)"', body)
            }
    return links


def finish_time(it: Item) -> None:
    """Choose the release clock (PDF with a US zone, else the feed's New York clock) and flag it."""
    it.time_pdf_et = to_et(it.time_pdf, it.tz_pdf, it.date)
    if it.time_pdf_et:
        it.time_et, it.time_source = it.time_pdf_et, "pdf"
        it.time_flag = "agree" if it.time_pdf_et == it.time_feed_et else "pdf_differs_from_feed"
    elif it.time_feed_et:
        it.time_et, it.time_source = it.time_feed_et, "feed"
        if it.time_pdf and not it.tz_pdf:
            it.time_flag = "pdf_time_no_zone"
        elif it.time_pdf:
            it.time_flag = "pdf_zone_not_converted"
        else:
            it.time_flag = "feed_only_no_zone"
    else:
        it.time_flag = "no_time"
    it.time_usable = bool(it.time_et) and it.time_et != "00:00"
    if it.time_usable:
        h, m = map(int, it.time_et.split(":"))
        y, mo, d = map(int, it.date.split("-"))
        it.ts_utc = datetime(y, mo, d, h, m, tzinfo=NY).astimezone(ZoneInfo("UTC")).isoformat()


def feed_items(fetch: Fetcher, start: int) -> list[Item]:
    """Rows of the two feeds dated from ``start`` (calendar year), sorted by date and time."""
    items: list[Item] = []
    for kind, path in FEEDS.items():
        body = fetch.get(path, f"feeds/{Path(path).name}")
        if body is None:
            msg = f"feed {path} failed"
            raise RuntimeError(msg)
        for r in json.loads(body.decode("utf-8-sig")):
            if "d" not in r:
                continue  # the trailing {"updateDate": ...} row
            day, clock = parse_feed_time(r["d"])
            if int(day[:4]) < start:
                continue
            speaker, venue = clean(r.get("s", "")), clean(r.get("lo", ""))
            items.append(
                Item(
                    kind=kind,
                    date=day,
                    time_feed_et=clock,
                    role=role_of(speaker),
                    speaker=speaker,
                    title=clean(r.get("t", "")),
                    venue=venue,
                    url=r.get("l", ""),
                    prerecorded=bool(re.search(r"pre-?recorded|via video", venue, re.IGNORECASE)),
                    note=clean(r.get("a", "")),
                )
            )
    return sorted(items, key=lambda it: (it.date, it.time_feed_et, it.url))


def attach_pdf_times(fetch: Fetcher, items: list[Item]) -> None:
    """Read each item's page, find its own PDF and parse the cover's release time (in place)."""
    for n, it in enumerate(items, 1):
        if n % 100 == 0:
            print(f"{n}/{len(items)} items, {fetch.requests} requests", flush=True)
        if not it.url.endswith(".htm"):
            continue
        slug = Path(it.url).stem
        page = fetch.get(it.url, f"pages/{it.kind}/{slug}.htm")
        own = [
            p.decode()
            for p in re.findall(rb'href="([^"]+?\.pdf)"', page or b"")
            if slug.encode() in p
        ]
        if not own:
            continue
        link = own[0] if own[0].startswith("/") else "/" + own[0].split(".gov/", 1)[-1]
        pdf = fetch.get(link, f"pdf/{it.kind}/{slug}.pdf")
        if pdf is not None and pdf.startswith(b"%PDF"):
            it.time_pdf, it.tz_pdf = pdf_release_time(pdf)


def calendar_rows(fetch: Fetcher) -> list[dict[str, str]]:
    """The Board calendar's Speeches and Testimony rows (New York times as published)."""
    cal = fetch.get(CALENDAR, "feeds/calendar.json")
    events = json.loads(cal.decode("utf-8-sig")).get("events", []) if cal is not None else []
    rows = [
        {
            "date": f"{e['month']}-{int(e.get('days') or e.get('day') or 0):02d}",
            "time": clean(e.get("time", "")),
            "type": e["type"],
            "title": clean(e.get("title", "")),
            "description": clean(e.get("description", "")),
            "location": clean(e.get("location", "")),
        }
        for e in events
        if e.get("type") in {"Speeches", "Testimony"} and e.get("month")
    ]
    return sorted(rows, key=lambda r: r["date"])


def write_csv(path: Path, source: str, rows: list[dict[str, object]]) -> None:
    """One CSV with a source comment line."""
    with path.open("w", newline="") as f:
        f.write(f"# source: {source}\n")
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    """Fetch, parse, flag and write the tables."""
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--out", type=Path, default=REPO / "data" / "speeches")
    ap.add_argument("--start", type=int, default=2010, help="first calendar year kept")
    ap.add_argument("--no-pdf", action="store_true", help="skip item pages and PDFs")
    args = ap.parse_args()
    out: Path = args.out
    fetch = Fetcher(out / "raw")
    stamp = date.today().isoformat()

    items = feed_items(fetch, args.start)
    index = fetch.get(LISTING_INDEX, "listings/speeches-testimony.htm") or b""
    listed = year_listings(fetch, index, args.start)
    for it in items:
        it.listed_in_year_page = it.url in listed
    if not args.no_pdf:
        attach_pdf_times(fetch, items)
    for it in items:
        finish_time(it)
    fomc_flags(items)

    out.mkdir(parents=True, exist_ok=True)
    feeds = f"{SITE}{FEEDS['speech']}, {SITE}{FEEDS['testimony']}, item PDFs; fetched {stamp}"
    write_csv(out / "fed_board_speeches.csv", feeds, [asdict(it) for it in items])
    cal = calendar_rows(fetch)
    write_csv(out / "board_calendar.csv", f"{SITE}{CALENDAR}; fetched {stamp}", list(cal))
    log = {
        "fetched": stamp,
        "items": len(items),
        "by_kind": dict(Counter(it.kind for it in items)),
        "time_flags": dict(Counter(it.time_flag for it in items)),
        "not_in_year_pages": [it.url for it in items if not it.listed_in_year_page],
        "calendar_rows": len(cal),
        "requests_this_run": fetch.requests,
        "failures_this_run": fetch.failures,
    }
    (out / "fetch_log.json").write_text(json.dumps(log, indent=1) + "\n")
    print(json.dumps({k: v for k, v in log.items() if k != "not_in_year_pages"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
