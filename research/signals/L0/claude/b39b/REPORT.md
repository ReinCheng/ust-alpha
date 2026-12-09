# L0 batch 39, screen B (Claude, run `claude-r1-20261209`): ISSLOCK-1

Second independent implementation, written from `research/signals/L0/batch_2026-12-09_b39_isslock.md`
(binding), the common rules of `batch_2026-12-08_b31_clocks.md`, book admission from
`batch_2026-12-07_b16_sleeves.md`, and section M2 of
`research/ideas/unconventional_2026-12-08/forums_newsletters.md` (context only). Screen A's folder was
not read. Earlier screen-B folders were read only for clock, bar-loading and cost conventions.

## Rulings (written before any filing count, return or correlation was computed)

1. **Seal.** The EDGAR file is read in chunks and every row with `date_filed >= 2025-01-01` is
   dropped from each chunk before anything else uses it; `date_filed` must match `YYYY-MM-DD`
   exactly. Calendars are cut before 2025-01-01. 1-second bars are opened only from partitions
   `year <= 2024` and filtered on `session_date < 2025-01-01` in the scan. A guard raises on any
   loaded date on or after the seal; a test checks it.
2. **Filings.** The first line (a `#` comment) is skipped. Kept forms: 424B2, 424B3, 424B5, FWP
   (any other form raises). Exact duplicate `(form, file_name)` rows are dropped (first kept); the
   number dropped, and how many of them differ in another field, are reported. One row = one filing
   of one CIK; a filing listed under several CIKs (co-registrants) counts once for each CIK, as the
   index lists it.
3. **Shelf exclusion.** CIK k is excluded on day D if it has more than 50 rows of the kept forms
   dated D-91..D-1 (the 91 calendar days strictly before D). The count is recomputed for every D.
   Filings dated on any calendar day (business or not) count in it. C(D) is defined only from
   2009-01-02 + 91 days (2009-04-03), the first day with a full 91-day look-back in the file.
4. **C(D).** The number of distinct CIKs with at least one FWP row dated D that are not excluded on
   D. Filings dated on a day that is not a business day (ruling 5) never enter any C; their count is
   reported.
5. **Business days.** The ZN sessions of `ref/v1/rolls_volume.parquet` (root ZN, before the seal),
   which start on 2010-06-08. Before that date (needed for the 250-day look-back and for D =
   2010-06-07) business days are the weekdays except CME full closures: 2009-04-10 and 2010-04-02
   (Good Friday), 2009-12-25, 2010-01-01. A business day with no kept filing at all (EDGAR closed,
   for example Columbus or Veterans Day while CME trades) has C = 0 and stays in the history, as
   written ("C over the previous 250 business days"); the count of such days is reported.
6. **Heavy.** For business day D with C defined on D and on each of the previous 250 business
   days: p = (number of the 250 below C(D) + half the number equal) / 250. D is heavy if p >= 0.8
   and C(D) > 0. The realised heavy share is reported against 20%.
7. **Trading day.** D+1 = the next business day after D. Its decision uses only filings dated D or
   earlier (C(D) uses filings dated D-91..D). Each arm trades on D+1 if D is heavy. Windows are
   assigned by D+1: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, one
   run, reported apart.
8. **Exclusions.** D+1 is not traded if it is an FOMC statement day (any row of
   `configs/calendars/fomc_events.csv`, scheduled or not) or a coupon-auction day (any
   `auction_date` of `configs/calendars/treasury_auctions_notes_bonds.csv`: nominal notes and bonds,
   TIPS and FRNs; the results come out that day). Counts reported per reason.
9. **S3 and the 08:30 window.** The batch says the 08:30-08:35 window is outside every arm's window,
   but S3 (08:25 to 15:00) spans it. S3 is traded as its rule is written (entry at 08:25). A
   labelled diagnostic, never decisive and outside Holm, enters at 08:35 instead.
10. **Clock.** Tz-aware UTC timestamps converted to New York. 1-second bars, labelled by their
    start (the 1-minute schema carries the 2010-2015 spread-leg flag in `configs/data_quality.csv`).
    "The last trade at or before T" is the close of the last 1-second bar with volume > 0 of the
    traded contract, on the session dated D+1, starting strictly before T (T = 08:25, 08:35, 10:30,
    12:30, 14:00, 15:00 New York). A mark whose bar starts more than 300 seconds before T is
    missing; the event is then not traded (counted). This covers early closes and the vendor-gap
    days of `data_quality.csv`.
11. **Contract.** The front of session D+1 in `rolls_volume` (the prior session's volume leader,
    known at entry). Entry and exit are on the same contract in the same session, so no trade
    crosses a roll.
12. **Units.** Gross bp = side x 10^4 x (exit / entry - 1) / Dur, Dur = 6.3 (ZN), 4.5 (ZF): bp of
    yield per USD 3k DV01 (REL-1). Side -1 for H1, S2, S3 (short), +1 for S1 (long).
13. **Costs.** Net = gross minus two desk-v1 orders at USD 3k DV01 (`ustalpha.eval.desk_cost`, the
    l0b30 extract). Stress, in place of desk-v1: one tick per side (ZN 1/64, ZF 1/128 of a point)
    plus USD 1.25 per contract per side, in bp at the entry price. desk-v2 only if `UST_DESK_V2_BP`
    is set; its value is never written. No cost parameter is printed.
14. **Statistics.** Each trade's P&L is booked on D+1. The daily ledger is every business day (ZN
    session) in the window, zero on days without a trade. Floored daily t = mean / max(iid, NW lag
    10, NW lag 21) SE. Event t = iid t of per-event net. Top-5 share = five best events' net over
    the window's total net (undefined when total net <= 0). Gross / round trip = mean gross over the
    desk-v1 round trip.
15. **Holm.** Two-sided normal p of the development floored daily t of each of the four arms (H1,
    S1, S2, S3), Holm-adjusted over the four. H1 alone decides; the secondaries are reported.
16. **L0 gate** (development, decided on H1, reported for every arm): at least 100 events; floored
    daily t >= 2.0; net > 0 in at least 2 of the 3 sub-periods 2010-12, 2013-15, 2016-18; gross >=
    3x the round trip; validation MDE = 2.0 x development per-event net sd / sqrt(development events
    x 4 / development years) <= development mean net.
17. **Book admission** (batch 16 plus batch 31, decided on H1): net > 0 in development and
    validation; development floored daily t >= 1.0; net without the five best sessions > 0 in each
    of the two windows; no calendar year above 40% (development) or 60% (validation) of the
    window's net (fails when net <= 0); |daily correlation with the EOM-1 proxy| < 0.3 on
    development and validation together; recent net > 0.
18. **EOM-1 proxy.** Long ZN one unit from the 15:00 mark of E-3 to the 15:00 mark of E (E = last
    ZN session of the calendar month), booked daily: the returns of E-2, E-1 and E, each on that
    session's front contract against the same contract's 15:00 mark of the previous session; a
    missing mark gives zero that day. Gross, yield bp. Correlation with each arm's daily net over
    all business days of the windows.
19. **Diagnostics** (never decisive). (1) Persistence: among D with D and D+1 both ranked, P(D+1
    heavy | D heavy) against the unconditional heavy share, by the window of D. (2) Same-day
    oracle, not tradable: on heavy D that are ZN sessions and not excluded under ruling 8, short ZN
    10:30 to 12:30 and long ZN 14:00 to 15:00 on D itself (front of D), gross; the same moves on
    ranked non-heavy D as the baseline. (3) Shelf exclusion: distinct CIKs excluded on at least one
    business day of the window, mean excluded FWP filers per business day, and the share of FWP
    rows dated on business days of the window that were filed by CIKs excluded on that day.

## Run

One run of `run_b39b.py` (sha256 `95ff797dd3ec...714042a3`, written in `results.json` and every trials
row) read all three windows. A first run of the code before `make format` and a lint-only refactor
(moving the arm loop into a function, `.at` to `.loc`) gave identical numbers; the recorded run is
the final code. Tests: `test_run_b39b.py`, 17 known-answer tests on synthetic data, all pass;
`make format && make check` pass. Outputs: `results.json` (aggregates only) and `trials.jsonl`
(164 rows, cost id `desk-v1`, run `claude-r1-20261209`, no nulls). desk-v2 was not reported:
`UST_DESK_V2_BP` was not set.

Data checks.
- EDGAR file: 1,270,997 rows read, none dated on or after the seal, 6 exact `(form, file_name)`
  duplicates dropped (4 of them differ in another field; the first is kept). Kept: 753,517 424B2,
  194,184 424B3, 94,990 424B5, 228,300 FWP. First filing 2009-01-02; C defined from 2009-04-03;
  first ranked day 2010-03-24, so every development D is ranked.
- 488 FWP rows are dated on days that are not business days and enter no C (ruling 4).
- Business days with no kept filing at all (EDGAR closed while CME traded): 62 in development, 36 in
  validation, 19 in recent; they carry C = 0 (ruling 5).
- Latest date loaded: 2024-12-31 (EDGAR, rolls, ZN and ZF bars); FOMC calendar 2024-12-18; auction
  calendar 2024-12-26. The seal held.

Heavy days and trades. Heavy D by window of D: 470 of 2,204 ranked business days in development
(21.3%), 205 of 1,034 in validation (19.8%), 121 of 517 in recent (23.4%); ties at the cut-off
push the share slightly above 20%. Heavy D+1 not traded: development 159 coupon-auction days and
13 FOMC days, validation 85 and 7, recent 48 and 2; one development heavy day lost a 14:00 or 08:25
mark (S1, S3). Coupon-auction days remove about a third of the heavy D+1, so development has 297-298
events, not the batch's "about 420" heavy days.

## Results

Units: yield bp per event at USD 3k DV01. Net is after desk-v1 (two orders). Event t is the iid t
of per-event net. Floored daily t is the mean of the daily net ledger over every business day of
the window, divided by max(iid, NW10, NW21). Top-5 share is "n/a" when total net <= 0. The one-tick
column is net and floored t under one tick per side plus fees, in place of desk-v1. The last column
is the daily correlation of net with the EOM-1 proxy in that window.

| arm | window | events | gross bp | net bp | event t | floored daily t | top-5 share | gross/RT | one-tick net bp (t) | corr EOM-1 |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 zn-pre | development | 298 | -0.15 | -0.20 | -1.86 | -1.65 | n/a | -2.7 | -0.57 (-4.60) | -0.04 |
| H1 zn-pre | validation | 113 | +0.12 | +0.06 | +0.41 | +0.39 | 2.61 | +2.2 | -0.30 (-1.71) | -0.03 |
| H1 zn-pre | recent | 71 | -0.04 | -0.10 | -0.38 | -0.36 | n/a | -0.8 | -0.52 (-1.85) | -0.02 |
| S1 zn-post | development | 297 | -0.13 | -0.19 | -3.00 | -2.97 | n/a | -2.5 | -0.56 (-8.01) | +0.01 |
| S1 zn-post | validation | 113 | +0.05 | -0.01 | -0.07 | -0.06 | n/a | +0.9 | -0.37 (-3.19) | +0.04 |
| S1 zn-post | recent | 71 | +0.14 | +0.08 | +0.64 | +0.64 | 1.75 | +2.5 | -0.34 (-2.53) | -0.02 |
| S2 zf-pre | development | 298 | -0.13 | -0.17 | -1.97 | -1.80 | n/a | -3.3 | -0.47 (-4.82) | -0.04 |
| S2 zf-pre | validation | 113 | +0.06 | +0.02 | +0.12 | +0.11 | 10.23 | +1.4 | -0.28 (-1.78) | -0.04 |
| S2 zf-pre | recent | 71 | -0.02 | -0.06 | -0.23 | -0.22 | n/a | -0.5 | -0.39 (-1.44) | -0.03 |
| S3 zn-day | development | 297 | +0.10 | +0.04 | +0.18 | +0.18 | 4.94 | +1.8 | -0.33 (-1.41) | -0.06 |
| S3 zn-day | validation | 113 | +0.46 | +0.41 | +1.11 | +1.06 | 1.17 | +8.5 | +0.05 (+0.13) | -0.07 |
| S3 zn-day | recent | 71 | -0.74 | -0.79 | -1.13 | -1.06 | n/a | -13.6 | -1.22 (-1.60) | -0.03 |
| S3 diagnostic, entry 08:35 | development | 297 | +0.04 | -0.01 | | -0.06 | | | | |
| S3 diagnostic, entry 08:35 | validation | 113 | +0.33 | +0.28 | | +0.79 | | | | |
| S3 diagnostic, entry 08:35 | recent | 71 | -0.72 | -0.78 | | -1.61 | | | | |

Net per event by year (events / net bp):
- H1: 2010 28/-0.61, 2011 31/-0.49, 2012 47/-0.23, 2013 30/+0.80, 2014 23/-0.33, 2015 39/-0.30,
  2016 35/-0.18, 2017 35/-0.26, 2018 30/-0.20 | 2019 37/+0.04, 2020 29/-0.40, 2021 27/+0.46,
  2022 20/+0.25 | 2023 31/+0.14, 2024 40/-0.27.
- S1: 2010 28/-0.36, 2011 30/-0.10, 2012 47/-0.21, 2013 30/-0.26, 2014 23/-0.01, 2015 39/-0.20,
  2016 35/-0.29, 2017 35/-0.04, 2018 30/-0.18 | 2019 37/-0.06, 2020 29/+0.01, 2021 27/-0.20,
  2022 20/+0.33 | 2023 31/+0.18, 2024 40/+0.01.
- S2: 2010 28/-0.62, 2011 31/-0.22, 2012 47/-0.12, 2013 30/+0.48, 2014 23/-0.24, 2015 39/-0.32,
  2016 35/-0.11, 2017 35/-0.22, 2018 30/-0.17 | 2019 37/+0.09, 2020 29/-0.41, 2021 27/+0.08,
  2022 20/+0.42 | 2023 31/+0.16, 2024 40/-0.23.
- S3: 2010 28/-0.94, 2011 30/-0.22, 2012 47/-0.04, 2013 30/+1.67, 2014 23/-0.47, 2015 39/+0.09,
  2016 35/+1.14, 2017 35/-0.38, 2018 30/-0.75 | 2019 37/-0.20, 2020 29/+0.02, 2021 27/+1.29,
  2022 20/+0.93 | 2023 31/-0.03, 2024 40/-1.38.

### Holm over the four arms (development, two-sided, floored daily t)

| arm | floored t | p | Holm p |
|---|---|---|---|
| H1 zn-pre | -1.65 | 0.100 | 0.218 |
| S1 zn-post | -2.97 | 0.003 | 0.012 |
| S2 zf-pre | -1.80 | 0.073 | 0.218 |
| S3 zn-day | +0.18 | 0.860 | 0.860 |

The only arm that survives Holm is S1, and it is significant with the wrong sign: buying ZN from
14:00 to 15:00 after a heavy day loses.

### L0 gate (development)

| arm | >= 100 events | floored t >= 2 | 2 of 3 sub-periods > 0 | gross >= 3x RT | val MDE <= dev net | pass |
|---|---|---|---|---|---|---|
| H1 | yes (298) | no (-1.65) | no (1 of 3) | no (-2.7x) | no (MDE 0.32 bp) | **no** |
| S1 | yes (297) | no (-2.97) | no (0 of 3) | no (-2.5x) | no (0.18) | no |
| S2 | yes (298) | no (-1.80) | no (0 of 3) | no (-3.3x) | no (0.25) | no |
| S3 | yes (297) | no (+0.18) | yes (2 of 3) | no (+1.8x) | no (0.68) | no |

Sub-period net per event (2010-12 / 2013-15 / 2016-18): H1 -0.41 / +0.05 / -0.21; S1 -0.22 /
-0.17 / -0.17; S2 -0.28 / -0.04 / -0.16; S3 -0.33 / +0.47 / +0.04.

### Book admission (H1 decides; all arms shown)

| check | H1 | S1 | S2 | S3 |
|---|---|---|---|---|
| dev net > 0 | no | no | no | yes |
| val net > 0 | yes | no | yes | yes |
| dev floored t >= 1.0 | no | no | no | no |
| ex best five sessions > 0, dev / val | no / no | no / no | no / no | no / no |
| max year share <= 40% dev / 60% val | no / no | no / no | no / no | no / no |
| abs corr with EOM-1 proxy < 0.3 (dev + val) | yes (-0.04) | yes (+0.02) | yes (-0.04) | yes (-0.06) |
| recent net > 0 | no | yes | no | no |
| book candidate | **no** | no | no | no |

The EOM-1 proxy (positive control) earns +0.11 bp a session in development, +0.12 in validation and
+0.03 in recent.

### Diagnostics (never decisive)

1. **Persistence.** Supply clusters, as H1's rationale says. P(D+1 heavy | D heavy) = 0.38 in
   development (470 pairs), 0.39 in validation (205) and 0.38 in recent (121), against an
   unconditional heavy share of 0.21, 0.20 and 0.23 (z 9.0, 6.7, 3.8). After a non-heavy day the
   chance is 0.15-0.19.
2. **Same-day oracle (uses D's own filings; not tradable).** On heavy D (FOMC and coupon-auction
   days removed), ZN short from 10:30 to 12:30 earns -0.13 bp gross in development (276 days, t
   -1.1), +0.08 in validation (119, t 0.5) and +0.01 in recent (68, t 0.0). On non-heavy days the
   same move is -0.19, +0.02 and +0.11, so heavy days do not differ (difference t +0.49, +0.33,
   -0.32). Long 14:00 to 15:00 on heavy D earns -0.19 bp in development (t -2.7), -0.07 in
   validation and -0.08 in recent, against -0.06, -0.08 and -0.05 on other days (difference t
   -1.65, +0.12, -0.17). No rate-lock footprint is visible: yields do not rise more before pricing
   on heavy days, and they do not fall after pricing.
3. **Shelf exclusion.** CIKs excluded on at least one business day: 36 in development, 23 in
   validation, 25 in recent. On an average business day 7.1 (development), 11.0 and 13.3 FWP
   filers are excluded. The excluded CIKs file 68% of FWP rows on business days in development, 86%
   in validation and 89% in recent: structured-note shelves dominate the raw FWP count, and the
   exclusion does most of the work in C. After it, C averages 9.8 (median 9) in development, 8.4
   in validation and 7.8 in recent; heavy days average 18.4, 17.5 and 15.5.

## Verdict of screen B

**ISSLOCK-1 is rejected at L0 and is not a book candidate.**

- H1 (short ZN 10:30-12:30 after a heavy day) loses in development: -0.20 bp net, floored t -1.65,
  gross -2.7x the round trip, positive in one sub-period of three. It fails every L0 rule except the
  event count. It is barely positive in validation (+0.06, t 0.39) and negative in recent (-0.10).
- The secondaries do not rescue it. S2 (ZF) mirrors H1. S1 (the post-pricing unwind) is
  significantly negative in development (t -2.97, Holm p 0.012): yields rise, not fall, from 14:00
  to 15:00 on the day after a heavy day. Reversed, that would be about 2.5x the round trip in
  development but -0.9x in validation, so it does not hold out of sample. S3 (the whole day) is
  flat in development and loses 0.79 bp in recent; entering at 08:35 instead of 08:25 changes little.
- Every arm loses in every window under the one-tick stress except S3 in validation (+0.05).
- The premise that supply clusters holds strongly (diagnostic 1), but the price footprint the
  sources describe is absent even on the heavy day itself with perfect hindsight (diagnostic 2).
  The proxy may be too coarse: EDGAR gives the filing date, not the pricing time, and a count of
  issuers says nothing about deal size or tenor. That is a reading, not a tested claim.
- Differences from the batch text, all fixed before any return: coupon-auction days remove about a
  third of the heavy D+1 (development events 298, not about 420); S3 spans 08:30 although the batch
  says no arm does (traded as written, 08:35 entry reported as a diagnostic).
