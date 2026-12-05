# Federal Reserve Board speeches and testimony (SPK-1)

The 2026-12-05 build has **1,269 items** dated 2010-01-03 .. 2026-12-01: 1,089 speeches and 180
testimonies by the Chair, the Vice Chair, the Vice Chair for Supervision, Governors and Board staff.
**1,197 (94.3%) have a release time with its time zone** read from the cover of the item's own text;
the other 72 carry only the site feed's clock, which is not reliable (below). No futures price was
read for this report. Builder: [`scripts/fetch_fed_speeches.py`](../../scripts/fetch_fed_speeches.py).

## Sources

| Input | Contents | Source |
| --- | --- | --- |
| Speech feed | one row per speech: date and clock (no zone), speaker with title, title, venue, link | [`/json/ne-speeches.json`](https://www.federalreserve.gov/json/ne-speeches.json), behind [Speeches and Testimony](https://www.federalreserve.gov/newsevents/speeches-testimony.htm) |
| Testimony feed | the same for testimony | [`/json/ne-testimony.json`](https://www.federalreserve.gov/json/ne-testimony.json) |
| Yearly listing pages | date, title, speaker (no time); a completeness check | e.g. [2015 speeches](https://www.federalreserve.gov/newsevents/2015-speeches.htm) |
| Item pages and PDFs | the cover line "For release on delivery, 12:15 p.m. EST (2:15 p.m. local time)" | e.g. [Powell, 2018-11-28](https://www.federalreserve.gov/newsevents/speech/powell20181128a.htm) |
| Board calendar | scheduled speeches, discussions and testimony with times | [`/json/calendar.json`](https://www.federalreserve.gov/json/calendar.json) |

The fetcher uses `curl` with a generic client name, one request at a time with a 0.4-second pause,
and caches every response under `data/speeches/raw/` (2,481 requests on the first run, none
failed; a rerun fetches nothing). It reads the cover with `pypdf`.

## Output (`data/speeches/`, not committed)

- `fed_board_speeches.csv`: `kind, date, time_feed_et, time_pdf, tz_pdf, time_pdf_et, time_et,
  time_source, time_usable, time_flag, ts_utc, role, speaker, title, venue, url, prerecorded,
  listed_in_year_page, in_blackout, blackout_meeting, fomc_statement_day, fomc_minutes_day, note`.
- `board_calendar.csv` (681 rows), `fetch_log.json`.

`role` is the Board title on the date (Chair Pro Tempore counts as Chair). `time_et` is the cover
time converted to New York when the cover has one (`time_source = pdf`), else the feed clock
(`time_source = feed`). US zone labels are read as the region's wall clock on that date, because a
few covers print EST after the switch to daylight time; no cover used a non-US zone.

## Counts by year and role

| year | items | Chair | Vice Chair | VC Supervision | Governor | Staff | testimony | cover time | in blackout |
|:-----|--------:|--------:|-------------:|-----------------:|-----------:|--------:|------------:|-------------:|--------------:|
| 2010 |      84 |      36 |            8 |                0 |         32 |       8 |          24 |           77 |             7 |
| 2011 |      76 |      27 |           10 |                0 |         25 |      14 |          28 |           67 |            10 |
| 2012 |      62 |      21 |            4 |                0 |         26 |      11 |          20 |           59 |             7 |
| 2013 |      64 |      21 |            6 |                0 |         33 |       4 |          11 |           59 |             2 |
| 2014 |      55 |      18 |            3 |                0 |         28 |       6 |          14 |           52 |             7 |
| 2015 |      63 |      15 |           16 |                0 |         28 |       4 |           9 |           61 |             7 |
| 2016 |      49 |       9 |           16 |                0 |         23 |       1 |           6 |           47 |             0 |
| 2017 |      60 |      16 |           10 |                1 |         33 |       0 |           5 |           56 |             3 |
| 2018 |      49 |      13 |            2 |               19 |         15 |       0 |           5 |           47 |             2 |
| 2019 |      88 |      20 |           19 |               20 |         26 |       3 |          10 |           85 |             5 |
| 2020 |      64 |      12 |            9 |               13 |         28 |       2 |          11 |           59 |             4 |
| 2021 |      76 |      15 |           12 |               10 |         38 |       1 |           8 |           75 |             1 |
| 2022 |      52 |       9 |            9 |                4 |         30 |       0 |           6 |           44 |             1 |
| 2023 |     104 |      11 |            5 |               16 |         70 |       2 |           9 |          102 |             9 |
| 2024 |     110 |       8 |            6 |               11 |         84 |       1 |           5 |          106 |             5 |
| 2025 |     123 |      14 |           13 |               18 |         78 |       0 |           4 |          118 |             9 |
| 2026 |      90 |       5 |           10 |               28 |         46 |       1 |           5 |           83 |             3 |
| all  |    1269 |     270 |          158 |              140 |        643 |      58 |         180 |         1197 |            82 |

2010 includes January to May, before the SPK-1 development window opens on 2010-06-07.

## Time coverage

- **Cover time with a zone: 1,197 of 1,269 (94.3%).** Chair 93%, Governors 96%, Vice Chair 96%,
  Vice Chair for Supervision 92%, staff 78%. Zones: EDT 798, EST 384, and 15 in Central, Mountain
  or Pacific time.
- **The feed clock agrees with the cover on 1,140 of the 1,197.** It differs on 57, by a median of
  18 minutes but often by hours, mostly before 2016: the feed then often records the posting time
  (for example Bernanke's testimony of 2011-02-17: cover 10:00, feed 17:57). The 72 items with no
  cover time therefore have no reliable time; SPK-1 lists them and does not trade them.
- Clock of the usable times: 53 before 08:00, 261 at 08:00-09:59, 295 at 10:00-11:59, 283 at
  12:00-13:59, 85 at 14:00-14:59, 128 at 15:00-16:59 and 164 at 17:00 or later (dinners, events
  abroad).
- **Scheduled in advance?** The calendar feed holds 2017-03..2022-12 and 2025-01..2026-12 (no
  2023-2024 rows). Of 383 Board-member items of 2017-2022 with a time, 339 (89%) are on the calendar
  on the same date and 300 (78%) at the same clock; of the 16 SPK-1 H1 events of 2017-2018, 13 on
  the same date and 11 at the same clock. Before 2017 the archive cannot show the schedule.
- 44 items are pre-recorded videos (release time = posting time); flagged.

## Blackout and FOMC flags

The blackout runs from 00:00 New York on the second Saturday before a scheduled meeting's first day
to the end of the day after its last day ([FOMC Policy on External Communications of Committee
Participants](https://www.federalreserve.gov/monetarypolicy/files/FOMC_ExtCommunicationParticipants.pdf),
adopted 2011-06-22, reaffirmed 2026-01-27; text read). For meetings before 2017-01-31 the builder
starts it on the Tuesday of the week before the meeting week: a secondary source
([ITC Markets](https://www.itcmarkets.com/?p=342)) says the start moved from "the prior Tuesday" to
the second Saturday in 2017; no Fed document confirming the old rule was found, and items before 2011-06-22 predate the
written policy. Check: under this rule every Chair item inside a blackout is
non-monetary (testimony on supervision, welcoming or opening remarks, community banking, fiscal
sustainability), while Yellen's outlook speech of Monday 2016-06-06 falls just outside. The
federal-holiday Friday exception is not applied. Meetings are the scheduled statement dates of
`configs/calendars/fomc_events.csv` (the 2025-08-22 "statement" row of `fomc_dates.csv` is the
framework-review statement, not a meeting); unscheduled meetings carry no blackout, and the
2026-12 meeting is not yet in the calendar, so items of 2026-11-28..12-01 are not flagged.

82 items fall inside a blackout (55 speeches, 27 testimonies; 22 by the Chair).
`fomc_statement_day` and `fomc_minutes_day` mark the dates of the 14:00 statement and minutes.

## Completeness

Every feed item from 2010 to 2025 appears on its yearly listing page. The 10 that do not: 5 items
with no page link (staff and supervision items, and one 2026 Governor speech) and 5 testimonies of
2026, which has no yearly testimony page yet. Speeches without a prepared text (moderated
discussions, interviews, panels) are not on the Board's speech list at all: the 2017-2022 calendar
shows about 100 "Discussion" entries, so the table misses part of the Chair's public remarks.

## Reserve Bank presidents (optional, not built)

No free source with release times was found. The BIS central bankers' speeches file
([download page](https://www.bis.org/cbspeeches/download.htm), full text and dates since 1996,
updated 2026-10-01) includes many Reserve Bank presidents but has no times and is a selection; it
was not downloaded. FRASER's API needs a key, and the twelve Reserve Banks publish their lists in
different, unstructured formats. Swanson and Jayawickrema's replication files (openICPSR 190488)
need a login.

## Limits

- The cover time is the release time of the text; delivery can start a few minutes later, and
  testimony questions run for hours.
- The feed is the Board's current site; items can be added or retitled later. The raw responses of
  2026-12-05 are kept in `data/speeches/raw/`.
- Roles come from the title in the feed ("Chiarman Ben S. Bernanke", 2011-07-21, is read as
  Chair). Board titles change during a term (Powell: Governor, then Chair Pro Tempore, then Chair);
  the role is the one printed on the item.
