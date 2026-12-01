#!/usr/bin/env python3
"""Fetch public US government calendars into ``configs/calendars/`` (committed, public domain).

Usage: uv run --locked python scripts/fetch_calendars.py [--auctions] [--fomc] [--fomc-times]

1. ``treasury_auctions_notes_bonds.csv``: every Treasury note and bond auction since 2009 from the
   Treasury FiscalData API (``auctions_query``): dates, tenor, closing time, new issue or reopening,
   TIPS/FRN flags, results (high and median yield, bid-to-cover) and awards by bidder class.
   Source: https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/ . Auctions
   newer than FiscalData's last record (it lags by weeks) come from TreasuryDirect's auction query
   (calendar fields and main results; ``source`` says which).
2. ``fomc_dates.csv``: FOMC statement days (scheduled meetings: the last meeting day; unscheduled
   actions: the statement release day) and minutes release days, 2010 onward, parsed from the
   Federal Reserve's calendar pages. Times are not recorded: statement times changed over the years
   (pre-2013 meetings did not all release at 14:00 ET), so use these rows as whole-day flags.
3. ``fomc_events.csv``: every FOMC statement since 2010 with its release time and the start of
   the Chair's press conference (New York clock), scheduled or not, and the SEP flag, from the San
   Francisco Fed's US Monetary Policy Event-Study Database (USMPD, Acosta, Ajello, Bauer, Loria and
   Miranda-Agrippino 2025). Only times and flags are kept, never the database's market data.

Both files carry their source URL per row. Standard library only. No API key, no personal data.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import io
import json
import re
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "configs" / "calendars"
UA = {"User-Agent": "research-client"}
API = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/"
    "auctions_query?filter=auction_date:gte:2009-01-01,security_type:in:(Note,Bond)"
    "&sort=auction_date&page%5Bsize%5D=10000"
)
FED = "https://www.federalreserve.gov/monetarypolicy/"
USMPD = "https://www.frbsf.org/wp-content/uploads/USMPD.xlsx"
USMPD_PAGE = "https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/"
AUCTION_FIELDS = [
    "auction_date",
    "issue_date",
    "security_type",
    "security_term",
    "original_security_term",
    "cusip",
    "reopening",
    "inflation_index_security",
    "floating_rate",
    "closing_time_comp",
    "offering_amt",
    "total_tendered",
    "total_accepted",
    "bid_to_cover_ratio",
    "high_yield",
    "high_discnt_margin",
    "avg_med_yield",
    "low_yield",
    "int_rate",
    "primary_dealer_accepted",
    "direct_bidder_accepted",
    "indirect_bidder_accepted",
    "soma_accepted",
]
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ]
    )
}
MONTHS |= {m[:3]: i for m, i in list(MONTHS.items())}  # 'Jan/Feb 31-1' style headings
MON_RE = "|".join(sorted(MONTHS, key=len, reverse=True))


def get_bytes(url: str) -> bytes:
    """GET ``url`` with certificate verification. Python's CA bundle rejects some .gov chains that
    the operating system trusts; then fall back to curl, which verifies against the OS store."""
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return bytes(r.read())
    except urllib.error.URLError as e:
        if not isinstance(e.reason, ssl.SSLCertVerificationError):
            raise
    out = subprocess.run(
        ["/usr/bin/curl", "-sSf", "-m", "120", "-A", UA["User-Agent"], url],
        capture_output=True,
        check=True,
    )
    return out.stdout


def get(url: str) -> str:
    return get_bytes(url).decode("utf-8", errors="replace")


def auctions() -> int:
    data = json.loads(get(API))
    rows = data["data"]
    if len(rows) != int(data["meta"]["total-count"]):
        msg = f"API returned {len(rows)} of {data['meta']['total-count']} rows (paging)"
        raise SystemExit(msg)
    # results published: FRNs report a discount margin, not a yield, so test the accepted amount
    rows = [r for r in rows if r.get("total_accepted") not in (None, "", "null")]
    fd = "https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/"
    for r in rows:
        r["source"] = fd
    rows += treasurydirect_rows(max(r["auction_date"] for r in rows))
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "treasury_auctions_notes_bonds.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow([*AUCTION_FIELDS, "source"])
        for r in rows:
            w.writerow([("" if r.get(k) in (None, "null") else r.get(k))
                        for k in [*AUCTION_FIELDS, "source"]])  # fmt: skip
    return len(rows)


TD = "https://www.treasurydirect.gov/TA_WS/securities/auctioned?format=json&type="
TD_FIELDS = {  # FiscalData column -> TreasuryDirect field (calendar fields and main results)
    "issue_date": "issueDate",
    "security_type": "securityType",
    "security_term": "securityTerm",
    "original_security_term": "originalSecurityTerm",
    "cusip": "cusip",
    "reopening": "reopening",
    "inflation_index_security": "inflationProtected",
    "floating_rate": "floatingRate",
    "closing_time_comp": "competitiveAuctionCloseTime",
    "offering_amt": "offeringAmount",
    "high_yield": "highYield",
    "primary_dealer_accepted": "primaryDealerBidsAccepted",
    "direct_bidder_accepted": "directParticipantBidsAccepted",
    "indirect_bidder_accepted": "indirectParticipantBidsAccepted",
    "soma_accepted": "somaBidsAccepted",
}


def treasurydirect_rows(after: str) -> list[dict[str, str]]:
    """Note and bond auctions after ``after`` (ISO date) from TreasuryDirect, in FiscalData
    columns. FiscalData publishes results weeks late; TreasuryDirect the same day. Only the
    columns in ``TD_FIELDS`` are filled; ``total_accepted`` is taken as the offering amount."""
    out = []
    for kind in ("Note", "Bond"):
        for x in json.loads(get(TD + kind)):
            day = str(x.get("competitiveAuctionCloseDate", ""))[:10]
            if (
                not day
                or day <= after
                or (not x.get("highYield") and x.get("floatingRate") != "Yes")
            ):
                continue  # not yet auctioned
            row = {k: str(x.get(v, "") or "") for k, v in TD_FIELDS.items()}
            row["issue_date"] = row["issue_date"][:10]
            row["auction_date"] = day
            row["total_accepted"] = row["offering_amt"]
            row["source"] = "https://www.treasurydirect.gov/auctions/auction-query/"
            out.append(row)
    return sorted(out, key=lambda r: (r["auction_date"], r["security_term"]))


def _date(text: str) -> dt.date:
    """'February 17, 2021' or 'Feb 17, 2010' (the 2010 pages abbreviate) to a date."""
    for fmt in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return dt.datetime.strptime(text.replace("Sept ", "Sep "), fmt).date()
        except ValueError:
            continue
    msg = f"unparsed date {text!r}"
    raise ValueError(msg)


def _end_day(year: int, month: str, d1: int, d2: str | None, month2: str | None = None) -> dt.date:
    """Last meeting day. 'Apr/May 30-1' ends on the second month's day; a bare 'April 30-1'
    (no second month) ends in the month after ``month``."""
    if d2 is None:
        return dt.date(year, MONTHS[month], d1)
    e = int(d2)
    if month2 is not None:
        return dt.date(year, MONTHS[month2], e)
    m = MONTHS[month]
    if e < d1:  # crosses a month end
        m, year = (1, year + 1) if m == 12 else (m + 1, year)
    return dt.date(year, m, e)


def _blocks(text: str, year_pages: bool) -> list[tuple[str, str]]:
    """(heading, body) per meeting; headings differ between historical and current pages."""
    if year_pages:
        pat = re.compile(
            rf"((?:{MON_RE})(?:/(?:{MON_RE}))? \d{{1,2}}(?:-\d{{1,2}})?"
            rf"(?: \(unscheduled\))? (?:Meeting|Conference Call)? ?- (\d{{4}}))"
        )
    else:
        pat = re.compile(
            rf"((?:{MON_RE})(?:/(?:{MON_RE}))? \d{{1,2}}(?:-\d{{1,2}})?\*?) (?=Statement|Minutes|\(|Press|Implementation|Projection)"
        )
    heads = list(pat.finditer(text))
    return [
        (m.group(1), text[m.end() : heads[i + 1].start() if i + 1 < len(heads) else len(text)])
        for i, m in enumerate(heads)
    ]


def _rows_from(text: str, year: int, url: str, year_pages: bool) -> list[dict[str, str]]:
    out = []
    for head, body in _blocks(text, year_pages):
        m = re.match(rf"({MON_RE})(?:/({MON_RE}))? (\d{{1,2}})(?:-(\d{{1,2}}))?", head)
        if m is None:
            continue
        unscheduled = "unscheduled" in head or "Conference Call" in head
        has_statement = bool(re.search(r"\bStatement\b", body[:400]))
        meeting = _end_day(year, m.group(1), int(m.group(3)), m.group(4), m.group(2))
        rel = re.search(r"Statement \(Released ([A-Z][a-z]+\.? \d{1,2}, \d{4})", body[:600])
        if not unscheduled:
            out.append(
                {
                    "date": meeting.isoformat(),
                    "kind": "statement",
                    "meeting": head.strip(),
                    "source": url,
                }
            )
        elif has_statement:
            day = _date(rel.group(1).replace(".", "")) if rel else meeting
            out.append(
                {
                    "date": day.isoformat(),
                    "kind": "unscheduled_statement",
                    "meeting": head.strip(),
                    "source": url,
                }
            )
        mins = re.search(r"Minutes[^()]{0,80}\(Released ([A-Z][a-z]+\.? \d{1,2}, \d{4})\)", body)
        if mins:
            out.append(
                {
                    "date": _date(mins.group(1).replace(".", "")).isoformat(),
                    "kind": "minutes",
                    "meeting": head.strip(),
                    "source": url,
                }
            )
    return out  # fmt: skip


def fomc() -> int:
    rows: list[dict[str, str]] = []
    for year in range(2010, 2021):
        url = f"{FED}fomchistorical{year}.htm"
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", get(url))))
        rows += _rows_from(text, year, url, year_pages=True)
    url = f"{FED}fomccalendars.htm"
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", get(url))))
    for m in re.finditer(r"(\d{4}) FOMC Meetings", text):
        year = int(m.group(1))
        if year < 2021:
            continue
        nxt = re.search(r"\d{4} FOMC Meetings", text[m.end() :])
        chunk = text[m.end() : m.end() + nxt.start() if nxt else len(text)]
        rows += _rows_from(chunk, year, url, year_pages=False)
    seen, uniq = set(), []
    for r in sorted(rows, key=lambda r: (r["date"], r["kind"])):
        if (r["date"], r["kind"]) not in seen:
            seen.add((r["date"], r["kind"]))
            uniq.append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "fomc_dates.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, ["date", "kind", "meeting", "source"])
        w.writeheader()
        w.writerows(uniq)
    return len(uniq)


def xlsx_sheet(blob: bytes, sheet: str) -> list[dict[str, str]]:
    """Rows of one worksheet of an .xlsx file as dicts keyed by the header row (standard library)."""
    ns = {
        "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    z = zipfile.ZipFile(io.BytesIO(blob))
    strings = []
    if "xl/sharedStrings.xml" in z.namelist():  # some writers store every string inline instead
        strings = [
            "".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t"))
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns)
        ]
    rels = {
        r.get("Id"): r.get("Target", "")
        for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    }
    book = ET.fromstring(z.read("xl/workbook.xml"))
    target = next(
        rels[s.get(f"{{{ns['r']}}}id")]
        for s in book.iter(f"{{{ns['m']}}}sheet")
        if s.get("name") == sheet
    )
    root = ET.fromstring(z.read("xl/" + target.lstrip("/").removeprefix("xl/")))
    grid: list[list[str]] = []
    for row in root.iter(f"{{{ns['m']}}}row"):
        cells: dict[int, str] = {}
        for c in row.findall("m:c", ns):
            letters = re.match(r"[A-Z]+", c.get("r", "A")).group(0)  # type: ignore[union-attr]
            col = 0
            for ch in letters:
                col = col * 26 + ord(ch) - 64
            v = c.find("m:v", ns)
            text = "" if v is None or v.text is None else v.text
            if c.get("t") == "inlineStr":
                text = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
            elif c.get("t") == "s" and text:
                text = strings[int(text)]
            cells[col - 1] = text
        if cells:
            grid.append([cells.get(i, "") for i in range(max(cells) + 1)])
    head = grid[0]
    return [dict(zip(head, r + [""] * (len(head) - len(r)), strict=True)) for r in grid[1:]]


def excel_time(serial: str) -> dt.datetime:
    """Excel serial day number (1900 system) to a naive datetime, rounded to the minute."""
    t = dt.datetime(1899, 12, 30) + dt.timedelta(days=float(serial))
    return (t + dt.timedelta(seconds=30)).replace(second=0, microsecond=0)


def fomc_events() -> int:
    """Statement release and press-conference start times (New York clock) from the San Francisco
    Fed's US Monetary Policy Event-Study Database. Only the times and flags are kept; the database's
    market-price columns are not copied."""
    blob = get_bytes(USMPD)
    stmts = xlsx_sheet(blob, "Statements")
    pcs = {
        excel_time(r["date_time"]).date(): excel_time(r["date_time"])
        for r in xlsx_sheet(blob, "Press Conferences")
    }
    rows = []
    for r in stmts:
        t = excel_time(r["date_time"])
        if t.year < 2010:
            continue
        pc = pcs.get(t.date())
        rows.append(
            {
                "date": t.date().isoformat(),
                "statement_et": t.strftime("%H:%M"),
                "scheduled": "0" if r["Unscheduled"] == "1" else "1",
                "sep": r["SEP"],
                "press_conference_et": pc.strftime("%H:%M") if pc else "",
                "source": USMPD_PAGE,
            }
        )
    with (OUT / "fomc_events.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--auctions", action="store_true")
    ap.add_argument("--fomc", action="store_true")
    ap.add_argument("--fomc-times", action="store_true")
    a = ap.parse_args()
    both = not (a.auctions or a.fomc or a.fomc_times)
    if a.auctions or both:
        print(f"auctions: {auctions()} rows")
    if a.fomc or both:
        print(f"fomc: {fomc()} rows")
    if a.fomc_times or both:
        print(f"fomc events with times: {fomc_events()} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
