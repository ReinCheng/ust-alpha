#!/usr/bin/env python3
"""Write the rule-based 10:00 ET release calendar ``configs/events/us_1000_rule_releases.csv``.

Usage: uv run --locked python scripts/build_calendar_1000.py

Three releases at 10:00 New York whose dates follow published rules (PRE-1 pre-registration):
- ``ism_mfg``: ISM Manufacturing Report On Business, the first business day of the month;
- ``ism_svc``: ISM Services (Non-Manufacturing) Report On Business, the third business day;
- ``cb_conf``: Conference Board Consumer Confidence Index, the last Tuesday of the month.
Business days are weekdays outside US federal holidays. ISM often moves its January reports
later; January ISM rows are written with ``rule_status = "january_uncertain"`` so that a study
can exclude them. A last Tuesday that is a federal holiday (Christmas 2012 and 2018) is written with
``rule_status = "holiday_moved"``: the Conference Board published on another day. The file is built from rules alone, before any price is read; a wrong date
adds noise, not bias. Months 2010-01 .. 2026-12.
"""

from __future__ import annotations

import csv
import sys

import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay

from ustalpha.config import CONFIG_DIR

OUT = CONFIG_DIR / "events" / "us_1000_rule_releases.csv"
NAMES = {
    "ism_mfg": "ISM Manufacturing Report On Business",
    "ism_svc": "ISM Services Report On Business",
    "cb_conf": "Conference Board Consumer Confidence Index",
}
RULES = {
    "ism_mfg": "first business day of the month",
    "ism_svc": "third business day of the month",
    "cb_conf": "last Tuesday of the month",
}


def rows(
    first: str = "2010-01", last: str = "2026-12"
) -> list[tuple[str, str, str, str, str, str]]:
    """Calendar rows (event, name, date, time_et, rule, rule_status)."""
    bday = CustomBusinessDay(calendar=USFederalHolidayCalendar())
    hol = set(USFederalHolidayCalendar().holidays(f"{first}-01", f"{last[:4]}-12-31"))
    out = []
    for month in pd.period_range(first, last, freq="M"):
        start = month.start_time
        days = pd.date_range(start, month.end_time.normalize(), freq=bday)
        tuesdays = pd.date_range(start, month.end_time.normalize(), freq="W-TUE")
        jan = "january_uncertain" if month.month == 1 else "rule"
        for key, day, status in (
            ("ism_mfg", days[0], jan),
            ("ism_svc", days[2], jan),
            ("cb_conf", tuesdays[-1], "holiday_moved" if tuesdays[-1] in hol else "rule"),
        ):
            out.append((key, NAMES[key], day.date().isoformat(), "10:00", RULES[key], status))
    return sorted(out, key=lambda r: (r[2], r[0]))


def main() -> int:
    """Write the calendar."""
    data = rows()
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["event", "name", "date", "time_et", "rule", "rule_status"])
        w.writerows(data)
    print(f"{OUT.name}: {len(data)} rows")
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
