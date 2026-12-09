# L0 batch 39 screen A (Claude): ISSLOCK-1, corporate bond supply days and rate-lock selling

Binding: `research/signals/L0/batch_2026-12-09_b39_isslock.md`, the common rules of
`batch_2026-12-08_b31_clocks.md` and book admission of `batch_2026-12-07_b16_sleeves.md`. Context
only: `research/ideas/unconventional_2026-12-08/forums_newsletters.md` section M2. Run id
`claude-r0-20261209`, cost `desk-v1` at USD 3k DV01, stress one tick per side. Code `run_b39a.py`,
tests `test_run_b39a.py`. Windows: development 2010-06-07..2018-12-31, validation 2019-2022,
recent 2023-2024, read in one run and reported apart. Nothing dated 2025-01-01 or later is read.

## Rulings (written before any return was computed)

The batch file is silent or ambiguous on the points below. Each ruling was fixed before the first
run. Before writing them, only these were read: the filing file's row count, forms, date range and
duplicates, and which ZN sessions in 2010-2013 have full day bars (a calendar check; no price change
and no filing count by day).

1. **Filing file.** The first line is a `#` comment and is skipped as a line. The file is not read
   with a comment character, because 48 company names contain `#` and would be cut. Rows dated on
   or after 2025-01-01 are dropped before any use (a test checks this). Exact duplicate
   (form, file name) rows are dropped, keeping the earliest filing date (6 rows; 4 of them repeat a
   filing on a later date, all in 2011-2012). The file name holds the CIK, so a filing listed under
   two CIKs (an issuer and a co-registrant) stays as two rows, as the instruction implies.
2. **Business days.** From 2010-06-07: the ZN full sessions, that is session dates with a front
   1-minute bar between 08:20 and 15:00 New York and a last bar before 17:00 that starts at or
   after 15:00 (batch 31 screen A, ruling 7). CME holiday short sessions (for example Martin Luther
   King Day) and CME early closes (the day after Thanksgiving, December 24) are therefore not
   business days. Columbus Day and Veterans Day are full CME sessions and are business days,
   although EDGAR is closed there (C = 0). Before 2010-06-07 we hold no ZN bars. For 2009-01-01 to
   2010-06-04 the list is a proxy: weekdays, without US federal holidays other than Columbus Day
   and Veterans Day, without Good Friday, the day after Thanksgiving and December 24. On 2010-06-07
   to 2013-12-31 this proxy matches the ZN list on every day except 2012-10-29 (Hurricane Sandy).
   The proxy only feeds the 250-day history of the first year.
3. **Shelf exclusion.** A CIK is excluded on calendar day D if it has more than 50 rows of the four
   kept forms dated D-91..D-1 (91 calendar days, D excluded). All rows count, also those dated on
   non-business days. The count needs 91 days of history, so C exists from 2009-04-02 (the file
   starts with 2009 Q1).
4. **C(D).** For a business day D: the number of distinct CIKs, not excluded on D, with at least
   one FWP dated D. A business day with no such FWP has C = 0. Filings dated on a non-business day
   (for example the day after Thanksgiving) belong to no C; their count is reported.
5. **Heavy.** D is heavy if C(D) >= the 80th percentile (numpy linear interpolation) of C over the
   250 business days before D, D excluded. D needs 250 earlier business days with a C. The share
   of heavy days is reported (diagnostic 1); it can exceed 20% when values tie.
6. **Trading day and window.** The trade is on D+1, the next business day after D, decided on
   filings dated D or earlier. The event belongs to the window of D+1. A heavy D whose D+1 is after
   2024-12-31 has no trade.
7. **Exclusions on D+1.** (a) Every date in `configs/calendars/fomc_events.csv` (scheduled and
   unscheduled statements). (b) Coupon-auction result days: every `auction_date` in
   `configs/calendars/treasury_auctions_notes_bonds.csv` (nominal notes and bonds, TIPS and FRNs,
   reopenings included; FRN auctions close at 11:30, inside the H1 window). (c) Data hygiene, as
   batch 31 screen A: `configs/data_quality.csv` rows 2014-10-03 (exclude) and the vendor-gap flags
   2020-02-27, 2020-02-28 and 2020-06-30. No other day is excluded.
8. **The 08:30 note and S3.** The batch says the 08:30-08:35 release window is outside every arm.
   That holds for H1, S1 and S2. S3 runs 08:25 to 15:00 and so spans 08:30. S3 is traded as
   written. As information only, S3 is also reported apart on days with and without an 08:30 BLS
   release (`configs/events/us_bls_0830_2009_2026.csv`).
9. **Clock and bars.** ts is the bar start in UTC, converted to New York with `zoneinfo`. px(T) =
   the close of the last front-contract bar that starts before T on the session date (batch 31).
   The front is `front_id` of `data/ref/v1/rolls_volume.parquet` for the session; a session with no
   front (2010-06-07) has no price. 1-minute bars are used: for a whole-minute T, the last 1-minute
   bar starting before T closes on the same trade as the last 1-second bar starting before T. The
   run checks this on ZN 1-second bars for 2012 and 2021 at every clock. A price is valid only if
   its bar starts within 300 s before T; otherwise the event is dropped and counted.
10. **Fills and P&L.** The decision is known overnight, before every clock, so entry = px(start)
    and exit = px(end), both from one contract in one session (no trade crosses a roll). If the
    exit bar is the entry bar, gross is zero. Gross bp = side x 10^4 x (exit / entry - 1) / D with
    D = ZN 6.3, ZF 4.5 (REL-1), bp of yield per USD 3k DV01. H1, S2 and S3 are short (side -1); S1
    is long.
11. **Costs.** Net = gross minus a desk-v1 round trip at USD 3k DV01 through
    `ustalpha.eval.desk_cost` and `data/studies/l0b30/desk_cost.toml`; parameters are never
    printed. Stress: one tick per side (ZN 1/64, ZF 1/128) plus USD 1.25 per contract per side, in
    bp at the entry price. desk-v2 is computed only if `UST_DESK_V2_BP` is set, printed to the
    console and never written to a file.
12. **Statistics.** Per event: mean gross, mean net, iid t (event t). Daily series: net summed per
    business day of the window, zero on the others; floored daily t = mean / max(iid, NW lag 10,
    NW lag 21). By year; top-5 share = the five best days' net over the window's total net (only
    when the total is positive); gross / round trip.
13. **Holm.** Two-sided normal p of the floored daily t of H1, S1, S2 and S3 on development,
    Holm-adjusted over the four. Validation and recent are given for information.
14. **L0 gates (development).** Floored t >= 2.0; net > 0 in 2 of 3 sub-periods (2010-06-07..2012,
    2013-15, 2016-18); mean gross >= 3x the round trip; validation MDE = 2 x sd(net per event) /
    sqrt(4 x development events per year) <= development mean net. Under 100 development events:
    underpowered.
15. **Book admission** (batch 16 plus batch 31). Net > 0 in development and validation;
    development floored t >= 1.0; mean daily net without the five best days > 0 in each of the two;
    the largest calendar year <= 40% of development net and <= 60% of validation net; daily
    correlation with the EOM-1 proxy < 0.3 on pooled development and validation days; recent net
    > 0. Only H1 can be admitted; the checks are shown for every arm.
16. **EOM-1 proxy.** `ustalpha.screen.reference.eom1_mtm` per window (the shared harness series),
    joined to the arm's daily net on common dates.
17. **Diagnostic 1 (persistence).** Over business days D where D and D+1 both have a heavy flag:
    P(D+1 heavy | D heavy) against the unconditional heavy share and against 20%, by window of D.
18. **Diagnostic 2 (same-day oracle, not tradable).** On heavy D itself, with the exclusions of
    ruling 7 applied to D: short ZN 10:30-12:30 and long ZN 14:00-15:00, gross bp per event and
    event t; the same moves on eligible non-heavy days as a baseline. It uses the day's own
    filings, which are known only after the close.
19. **Diagnostic 3 (shelves).** By window of D: the mean number of excluded CIKs per business day,
    the number of distinct CIKs ever excluded, and the share of FWP rows (and of all kept rows)
    dated on business days that excluded CIKs filed.
20. **Extra diagnostic (not tradable).** H1 events split by whether D+1 itself turned out heavy,
    to test the stated mechanism (heavy D predicts a heavy D+1).

## Data checks

- Seal: the latest date loaded from any source (filings, bars, EOM-1 proxy) is 2024-12-31. No bar
  partition after 2024 was opened; filing rows dated 2025-01-01 or later are dropped on read (test).
- Filings kept: 1,270,991 rows after the 6 duplicates. 10,543 rows (1,736 of them FWPs) are dated
  on non-business days and belong to no C (ruling 4).
- Business days: 3,998 (356 proxy days in 2009-01-01..2010-06-04, then ZN full sessions). The proxy
  differs from the ZN list in 2010-06-07..2013 only on 2012-10-29 (Sandy) and 2010-06-07 (the rolls
  file has no front for that session, so it has no bars and is not a business day).
- C exists from 2009-04-02; the heavy flag from 2010-04-05. Mean C (distinct non-shelf CIKs with an
  FWP) is 10.1 a day in development, 8.6 in validation, 8.1 in recent.
- Clock: px(T) from 1-minute bars equals px(T) from 1-second bars at every clock on every ZN session
  of 2012 (1,270 prices) and 2021 (1,278 prices): 0 mismatches. No clock price is off the tick grid
  (ZN, ZF).
- Events: 835 heavy days D have a D+1 in the list. 10 of those D+1 fall before 2010-06-07 (no bars,
  outside every window). Of the rest, 325 D+1 are excluded: 309 coupon-auction result days and 24
  FOMC days (they overlap); no data-quality day. Kept: development 313, validation 114, recent 73.
  No kept event lacks a price.
- desk-v2 is not reported: `UST_DESK_V2_BP` was not set.

## Results

desk-v1 at USD 3k DV01. Events; mean gross and net bp per event; event t (iid, per event); floored
daily t = mean / max(iid, NW10, NW21) of the daily series; net under the one-tick stress and its
floored t; gross / round trip. Top-5 share is shown only when the window total is positive.

| arm | window | events | gross | net | event t | daily t | stress net (t) | gross/RT | top-5 share |
|---|---|---|---|---|---|---|---|---|---|
| H1 zn-pre (short 10:30-12:30) | dev | 313 | -0.16 | -0.22 | -2.08 | -1.84 | -0.58 (-4.87) | -3.0 | n/a |
| | val | 114 | +0.10 | +0.04 | 0.27 | 0.26 | -0.32 (-1.89) | 1.8 | 3.96 |
| | recent | 73 | -0.08 | -0.13 | -0.53 | -0.49 | -0.56 (-1.98) | -1.4 | n/a |
| S1 zn-post (long 14:00-15:00) | dev | 313 | -0.13 | -0.18 | -3.02 | -2.98 | -0.55 (-8.20) | -2.4 | n/a |
| | val | 114 | +0.05 | -0.00 | -0.02 | -0.02 | -0.36 (-3.16) | 1.0 | n/a |
| | recent | 73 | +0.16 | +0.11 | 0.84 | 0.83 | -0.32 (-2.27) | 3.0 | 1.37 |
| S2 zf-pre (short ZF 10:30-12:30) | dev | 313 | -0.16 | -0.20 | -2.37 | -2.17 | -0.49 (-5.26) | -3.9 | n/a |
| | val | 114 | +0.05 | +0.01 | 0.05 | 0.05 | -0.29 (-1.88) | 1.2 | 22.5 |
| | recent | 73 | -0.04 | -0.08 | -0.32 | -0.29 | -0.41 (-1.52) | -1.0 | n/a |
| S3 zn-day (short 08:25-15:00) | dev | 313 | +0.19 | +0.14 | 0.60 | 0.60 | -0.23 (-1.03) | 3.5 | 1.42 |
| | val | 114 | +0.46 | +0.40 | 1.11 | 1.07 | +0.04 (0.12) | 8.4 | 1.17 |
| | recent | 73 | -0.78 | -0.84 | -1.22 | -1.12 | -1.26 (-1.66) | -14.4 | n/a |

**By year (development net bp per event).** H1: negative in 8 of 9 years (2013 is the one positive
year). S1: negative in 8 of 9 (2017 about zero). S2: negative in 8 of 9 (2013 positive). S3: positive
in 2013, 2015 and 2016 only; 2013 and 2016 carry it. Validation: H1 positive in 2019, 2021 and 2022;
S3 is carried by 2021-2022. Recent: H1 and S2 lose in 2024; S3 loses heavily in 2024.

**Holm over the four arms (development, two-sided).** S1 0.011, S2 0.090, H1 0.133, S3 0.552. The
one arm that is significant after Holm, S1, has the wrong sign: ZN falls from 14:00 to 15:00 on the
day after a heavy day, against the unwind story.

**L0 gates (development).** Every arm fails. H1: t -1.84, sub-periods 1 of 3 positive (2013-15
only), gross below zero, validation MDE 0.30 bp above a negative mean. S1 and S2 fail every gate.
S3 passes two gates (2 of 3 sub-periods positive, gross 3.5x the round trip) and fails t (0.60) and
MDE (0.66 bp against a 0.14 bp mean). No arm is underpowered (313 events each).

**Book admission.** No candidate. H1 fails development net, development t, ex-best-5 in both
windows, the year shares and recent net. S3 (not admissible as a secondary anyway) has net > 0 in
development and validation but fails development t >= 1, ex-best-5 in both windows, the year shares
and recent net. Daily correlation with the EOM-1 proxy (pooled development and validation): H1
-0.04, S1 0.02, S2 -0.04, S3 -0.06; it passes for every arm and does not matter.

## Diagnostics (reported, never decisive)

1. **Persistence.** Heavy supply days do cluster. P(D+1 heavy | D heavy) is 0.39 in development
   (494 heavy D), 0.38 in validation (209) and 0.39 in recent (122), against an unconditional
   heavy share of 0.23, 0.21 and 0.24 and P(D+1 heavy | D not heavy) of 0.18, 0.17 and 0.20. The
   first link of the H1 story holds.
2. **Same-day oracle (not tradable: it uses D's own filings, known only after the close).** On
   heavy days D (development, 291 eligible), short ZN 10:30-12:30 earns -0.07 bp gross (t -0.60)
   against -0.22 bp (t -4.00) on the 1,098 eligible non-heavy days; long 14:00-15:00 earns -0.18 bp
   (t -2.63) against -0.06 bp (t -1.81). So on heavy days ZN rallies less before noon than on other
   days (about +0.16 bp in the lock direction, untested as a difference) and falls more after 14:00
   (the opposite of an unwind). In validation and recent the heavy and non-heavy days are alike
   (all |t| < 1.5). There is at most a faint pre-pricing footprint in 2010-2018 and none after.
3. **Shelf exclusion.** On a typical business day about 20 CIKs (development) and 23 (validation,
   recent) are excluded as structured-note shelves; 40, 27 and 28 distinct CIKs are excluded at
   some point in each window. They file 68% of the FWP rows in development, 86% in validation and
   89% in recent (57%, 86% and 90% of all kept rows). The filter removes most FWPs, so C counts a
   small residual of about 8-10 CIKs a day.

**Extra (not tradable).** H1 split by whether D+1 itself turned out heavy: development +0.17 bp gross
(t 0.85, 107 events) when D+1 was heavy and -0.33 bp (t -2.89, 206) when it was not; validation
-0.23 (t -0.90) and +0.25 (t 1.29); recent -0.51 (t -1.43) and +0.15 (t 0.45). The sign flips
between windows, so even perfect knowledge of D+1's supply gives no stable edge in the H1 window.
S3 on 08:30 BLS days against other days: development -0.27 bp (t -0.61, 113) and +0.45 bp (t 1.80,
200); validation +0.46 and +0.46; recent -1.07 and -0.64.

## Verdict

ISSLOCK-1 is rejected at L0. H1 (short ZN 10:30-12:30 on the day after a heavy FWP day) loses 0.22
bp net per event in development (daily t -1.84), is flat in validation (+0.04, t 0.26) and loses in
recent (-0.13, t -0.49). Its development loss matches the unconditional late-morning ZN rally of
2010-2018 seen on non-heavy days in the oracle, so the screen finds no supply-day effect, only the
background drift. The secondaries fail too: S1 (the post-pricing unwind) is significant after Holm
with the wrong sign, S2 repeats H1 on ZF, and S3 (short the whole day) is positive in development
and validation but weak (t 0.60 and 1.07), carried by a few years, and loses in recent. Every arm
loses in every window under the one-tick stress except S3 in validation. Heavy days do persist
(diagnostic 1), but the EDGAR FWP count, after the shelf filter removes 70-90% of FWPs, does not
identify Treasury selling before pricing on the next day.

Limits: the EDGAR index has no acceptance time and no deal size, so C counts issuers, not par, and
FWPs include equity, ABS and non-benchmark deals; the coupon-auction exclusion (including TIPS and
FRN days) removes 37% of the D+1 days; business days before 2010-06-07 are a proxy calendar.
