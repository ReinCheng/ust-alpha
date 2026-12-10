# CLOCKWF-2, screen G (b44g, Claude, run `claude-r0-20261209`)

Pre-registration: `research/signals/L0/batch_2026-12-09_b44_clockwf2.md`. Machine: a copy of the
frozen `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (sha256 `8a0b623d...`) in which
only the lists grow (`run_b44g.py`, `LISTS_V2`); `LISTS_V1` reruns CLOCKWF-1 through the same code.
Selection, training lag (automatic), sizing (equal risk, one scale a year), netting, costs (desk-v1
at USD 3k DV01, tick-v1 for the packs; never written) and the placebo are the frozen ones. Every
input is cut at 2024-12-31; any test year after 2024 is refused before anything is read; there is
no post-pass read. Aggregates only.

Section 1 was written from `run_b44g.py --counts` (sessions and calendars only) before any return
of any cell was computed.

## 1. Clocks, counts and rulings (written before any return)

### Event counts per added clock and calendar year (master sessions = days with a ZN 15:00 mark)

Data start 2010-06; test years 2013-2024 (training uses every earlier year). The two replaced
clocks are shown for reference.

| clock | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | total | dropped (no mark) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fomc_statement (replaced) | 5 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 7 | 8 | 8 | 8 | 8 | 116 | 0 |
| auc_tips (replaced) | 5 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 13 | 12 | 12 | 12 | 12 | 174 | 0 |
| fomc_sep | 0 | 0 | 5 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 3 | 4 | 4 | 4 | 4 | 52 | 0 |
| fomc_nonsep | 5 | 8 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 64 | 0 |
| auc_tips5 | 1 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 4 | 5 | 4 | 4 | 4 | 4 | 50 | 0 |
| auc_tips10 | 3 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 87 | 0 |
| auc_tips30 | 1 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 2 | 2 | 2 | 2 | 2 | 2 | 37 | 0 |
| bill_short (4-, 6-, 8-week) | 30 | 52 | 52 | 53 | 52 | 52 | 52 | 52 | 53 | 53 | 84 | 85 | 52 | 79 | 101 | 902 | 6 |
| bill_13_26 | 29 | 52 | 51 | 53 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 53 | 758 | 4 |
| bill_52 | 7 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 14 | 13 | 13 | 13 | 13 | 13 | 13 | 190 | 0 |
| frn | 0 | 0 | 0 | 0 | 12 | 12 | 12 | 12 | 12 | 13 | 12 | 12 | 13 | 12 | 11 | 133 | 1 |
| claims | 30 | 52 | 52 | 52 | 52 | 51 | 52 | 52 | 52 | 52 | 51 | 52 | 52 | 52 | 52 | 756 | 4 |
| first_session | 7 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 175 | 0 |
| fomc_blackout | 5 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 7 | 8 | 8 | 8 | 8 | 116 | 0 |
| fnd | 2 | 4 | 4 | 3 | 3 | 4 | 4 | 4 | 4 | 3 | 3 | 4 | 4 | 4 | 3 | 53 | 5 |
| cot | 29 | 52 | 51 | 46 | 50 | 51 | 52 | 51 | 50 | 41 | 50 | 51 | 52 | 51 | 51 | 728 | 16 |

No clock was dropped: every added clock could be built from files on disk or a published rule.
Clock list of CLOCKWF-2: 19 CLOCKWF-1 clocks + 14 added = 33 clocks; 6 windows; 17 instruments.

### Rulings (also in `RULINGS_B44G` of the script and in `results.json`)

- **G1 Lists only.** Frozen rulings 1-12 hold. Ruling 13's post-pass read is removed.
- **G2 Bills** come from `data/cash/securities/auctions.parquet` (`security_type == bill`).
  - The tenor is `security_term`, the auctioned tenor. `original_security_term` names the first issue
    of a reopened bill (a 13-week bill is a reopened 26-week bill), so it is not used.
  - bill_short = 4- and 8-week bills plus the 6-week bill. The file records the 6-week bill as the
    42-day cash management bill (2020-2021, 2023-2024).
  - Left out: every other CMB and the 17-week bill (2022 on), because the pre-registration does not
    list them.
  - Close time: `close_time_et`, or 11:30 when it is missing (none is missing 2009-2024). The close
    is 11:30 on most days, sometimes 10:00 or 13:00.
  - One event per session, at the earliest close of that clock's auctions that day.
- **G3 FRN.** `security_type == frn` (2-year FRN, new issues and reopenings, from 2014-01). Close
  time from the file (11:30; 13:00 on some days).
- **G4 TIPS.** TIPS in `treasury_auctions_notes_bonds.csv` are split by `original_security_term`
  into 5-, 10- and 30-year clocks, which replace `auc_tips`. The two 2009 20-year TIPS reopenings
  are in no clock, which does not matter because they fall before the data. Close time is
  `closing_time_comp`.
- **G5 FOMC SEP.** fomc_sep = the statements dated in `sep_medians.csv` (SEP released with the
  statement, 2012-01 on); fomc_nonsep = every other statement of the frozen clock (scheduled or
  not).
  - The pooled `fomc_statement` clock is replaced by the two. This reads "a separate clock from
    non-SEP statements" as a split, parallel to the TIPS row.
  - The three 2011 statement-day SEPs (before the file starts) count as non-SEP.
  - With 4 SEP statements a year, fomc_sep reaches 30 training events only around 2020.
- **G6 Initial claims.** Every Thursday at 08:30; Wednesday when the Thursday is a federal holiday
  (pandas `USFederalHolidayCalendar`, observed dates: Thanksgiving, plus Christmas, New Year,
  Independence Day and Veterans Day when they fall on a Thursday). Built by date from the DOL rule.
  Days with other 08:30 BLS releases are kept.
  - Dropped (no 15:00 mark): Christmas Eve Wednesdays, and 2020-02-27, a vendor gap that also drops
    a bill auction, a COT release and the 2020-02-28 FND.
- **G7 first_session.** The first master session of each calendar month (untimed).
- **G8 FOMC blackout.** Scheduled meetings only (`fomc_events.csv` scheduled = 1).
  - First day of the meeting: the day before the statement for a two-day meeting, the statement
    date for a one-day meeting (from the meeting label).
  - The blackout starts at midnight ET on the second Saturday before the first day (Fed policy on
    external communications). The event is the next master session (untimed).
- **G9 First notice day (FND).** The FND of the quarterly Treasury futures is the last CBOT business
  day of February, May, August and November (CME rule, `ustalpha.studies.roll2.first_notice_day`);
  untimed.
  - On a master session the FND is that month's month-end session, so this clock is a subset of
    month_end dates.
  - When the FND is the Friday after Thanksgiving (no 15:00 mark: 2013, 2014, 2019, 2024), it is
    dropped under the frozen rule, as is the 2020-02-28 vendor gap.
- **G10 Commitments of Traders (COT).** As-of dates come from the CFTC TFF files on disk (only the
  2009-2024 partitions are read). The release date follows the repo's published-rule function
  `ustalpha.data.positioning.cot_release_date`:
  - normally the Friday of the as-of week, at 15:30;
  - the next federal business day when a federal holiday falls between the as-of date and that
    Friday.
  - The 2013 and 2018-2019 shutdown backlogs have no per-report dates (the library gives only an
    upper bound), so those 16 releases are dropped.
  - Releases after 2024-12-31 are cut.
  - Releases on Good Friday (no futures session) are dropped under the frozen no-mark rule; these
    are most of the 16 no-mark drops.
- **G11 Releases after the mark.** COT comes out at 15:30, after the 15:00 mark.
  - W3 (release + 1 minute to mark D) does not exist for it, because mark D comes before the
    release.
  - W2 runs from mark D-1 to 15:29 on D. It spans mark D with no roll: the contract held into
    mark D is the one exited at 15:29.
- **G12 Windows and instruments.**
  - Windows: W0 = mark D-5 to mark D-3; W5 = mark D+2 to mark D+5. Both are mark-to-mark, like W1
    and W4.
  - STIR packs: the white (positions 1-4) and green (9-12) GE/SR3 packs are built exactly like the
    red pack (harness `stir_pack_marks`, legs fixed at entry, tick-v1).
  - Flies ZT/ZF/ZN and ZF/ZN/ZB have legs +0.25 / -0.5 / +0.25 unit (DV01 1:-2:1, one unit of
    absolute DV01). The ZN/UB spread is +0.5 / -0.5.
  - TN starts 2016-01 as frozen.
- **G13 Non-session dates.** A clock date that is not a master session is dropped (frozen).
  Duplicates on one session count once.
- **G14 New-only book.** The CLOCKWF-2 book restricted to the held cells whose clock, window or
  instrument is not in the CLOCKWF-1 lists; sizes are unchanged.
  - The split clocks (fomc_sep, fomc_nonsep and the three TIPS tenors) count as new clocks.
  - A stricter variant that counts split-clock cells on old windows and instruments as old is
    reported for information.
- **G15 Placebo, frozen.** Fake dates are drawn from sessions that are no real date of any clock
  in the run's list. With the weekly clocks (claims, COT, three bill clocks) that pool shrinks from
  73-88 free sessions a year (CLOCKWF-1) to **7-25 a year** (CLOCKWF-2), so fake calendars hold far
  fewer events than the real ones.
  - This is the frozen rule, applied as written; it is the deciding placebo.
  - A sensitivity placebo (each clock avoids only its own dates, otherwise the same) is reported
    and never decides.
- **Dates known before entry.** Every added clock date is known before its earliest entry (W0 =
  mark D-5):
  - claims, COT, first_session, blackout and FND are built by date from published rules;
  - SEP meetings are on the Fed's annual calendar.
  - Bills are announced about 2 business days before the auction and FRN and TIPS 4-5 days before,
    so W0 and W1 often enter before the announcement. The dates are still known in advance from
    Treasury's regular cycle and tentative schedule: 13/26-week every Monday, 4/8-week weekly,
    52-week every fourth week, FRN monthly and TIPS on the quarterly tentative auction schedule.
  - This is the same convention CLOCKWF-1 used for coupon auctions. Announced sizes and results are
    never used.

## 2. Results (walk-forward test years 2013-2024; decision 2019-2024)

Run: `uv run --locked python research/signals/L0/claude/b44g/run_b44g.py` (about 10 minutes with 3 x
200 placebo calendars). Cells defined: CLOCKWF-2 3,247 (33 clocks x 6 windows x 17 instruments,
less W3 of the 6 untimed clocks and of COT); CLOCKWF-1 rerun 972. Book NW t at lag 10 (frozen
ruling 8). Placebo percentile = share of 200 fake-calendar Sharpes below the real one.

### Books

| book | period | Sharpe | NW t | years > 0 | placebo pct (p95) | gross Sharpe |
|---|---|---:|---:|---:|---:|---:|
| **CLOCKWF-2** | **2019-2024** | **0.81** | **1.94** | **5/6** | **100 (0.60)** | 0.94 |
| CLOCKWF-2 | 2013-2018 | 0.41 | 1.08 | 4/6 | 38.5 (0.59) | 0.63 |
| CLOCKWF-1 lists, this code | 2019-2024 | **1.0405** | 2.75 | 6/6 | 100 (0.44) | 1.15 |
| CLOCKWF-1 lists, this code | 2013-2018 | 0.58 | 1.59 | 5/6 | 94.5 (0.65) | 0.79 |
| new-only cells | 2019-2024 | 0.36 | 0.90 | 4/6 | 44.5 (0.75) | 0.50 |
| new-only cells | 2013-2018 | 0.29 | 0.77 | 4/6 | 27.0 (0.57) | 0.50 |
| new-only, strict (split clocks as old) | 2019-2024 | 0.32 | 0.79 | 4/6 | - | 0.45 |
| CLOCKWF-2 ex month-end | 2019-2024 | 0.82 | 1.96 | 5/6 | - | 0.96 |
| CLOCKWF-2, training lag 10 (variant) | 2019-2024 | 0.52 | 1.23 | 5/6 | - | - |

- **The CLOCKWF-1 rerun reproduces the frozen machine exactly.** The full book's 2019-2024 Sharpe is
  1.0405, with NW t 2.7499 and 6/6 years positive. 2013-2018 gives 0.5792, with placebo percentile
  94.5. Lag 10 gives 0.4551. All of these match `clockwf1_frozen_results.json`.
- By year, CLOCKWF-2 full: 2013 -0.39, 2014 1.07, 2015 0.78, 2016 0.82, 2017 0.63, 2018 -0.93,
  2019 1.12, 2020 2.65, 2021 0.97, 2022 -0.31, 2023 0.15, 2024 1.74.
- Held cells per year: 17-26 (CLOCKWF-1: 6-15). In each year, 12-16 of the held cells are new.

### Placebo

- **Frozen placebo (deciding).** The pool of free sessions is 7-25 a year, so fake calendars hold
  only 57% as many events as the real ones (ruling G15). The 100th percentile in 2019-2024 is
  measured against fake calendars that are thinner than the real book, so it is weak evidence.
- **Sensitivity placebo** (each clock avoids only its own dates; full event counts; never deciding):
  - full book: 98.0th percentile in 2019-2024 (p95 0.56) and 95.5 in 2013-2018;
  - new-only book: 88.5 in 2019-2024 and 88.0 in 2013-2018.

### Cells most often held (12 test years; sign = trade direction chosen by training)

| cell | new? | years held (of 12) | of 2019-2024 | sign |
|---|---|---:|---:|---:|
| fomc_minutes / W5 / UB | yes (W5) | 10 | 6 | + |
| cpi / W4 / ZN-UB | yes (ZN/UB) | 8 | 5 | - |
| auc_2y / W3 / ZN | no | 7 | 3 | + |
| fomc_nonsep / W4 / ZN-ZB | yes (split) | 6 | 6 | + |
| bill_13_26 / W2 / ZT-ZF | yes | 6 | 4 | - |
| ppi / W2 / UB | no | 6 | 6 | + |
| quarter_end / W1 / ZT | no | 6 | 5 | + |
| month_end / W1 / ZF | no | 6 | 4 | + |
| auc_5y / W0 / ZN-ZB | yes (W0) | 6 | 2 | - |
| bill_short / W1 / UB | yes | 6 | 2 | + |
| claims / W4 / UB | yes | 6 | 2 | + |
| eci_import / W1 / ZF-ZN-ZB fly | yes | 6 | 1 | - |

In 2020-2023 the SEP and non-SEP clocks both hold W4 ZN/ZB. Every cell listed was held with one
sign in every year it was held.

### Verdict against the pre-registration (rules 1 and 2; rule 3 is the reconciliation with b44h)

| rule | needed | CLOCKWF-2 (b44g) | |
|---|---|---|---|
| 1 Sharpe | >= 1.2 | 0.81 | fail |
| 1 NW t | >= 2.5 | 1.94 | fail |
| 1 years positive | >= 5 of 6 | 5 | pass |
| 1 placebo | > 95th pct | 100 (frozen; 98.0 sensitivity) | pass |
| 2 Sharpe above CLOCKWF-1 | > 1.04 (rerun 1.0405) | 0.81 | **fail** |
| 2 new-only book positive | mean > 0 | +0.36 Sharpe (t 0.90) | pass |

**CLOCKWF-2 fails in screen G.** Widening the lists lowers the 2019-2024 Sharpe from 1.04 to
0.81. In 2013-2018 the book is below the placebo median (38.5th percentile).

### Reading

- **Breadth is not adding here.** With 3.3 times as many cells, the per-clock choice of the highest
  training t picks more noise:
  - new instruments and windows displace old winners: CPI W4 moves from ZN/ZB to ZN/UB, auc_5y
    moves from W4 ZT to W0 ZN/ZB in some years, and NFP moves to W0 or W5 in some years;
  - several of the new cells fade after they are chosen (2018 -0.93, 2022 -0.31).
- **The new-only book is positive but weak** (Sharpe 0.36, t 0.90; below the median of its frozen
  placebo, 88.5th percentile under the sensitivity placebo). Its strongest repeated cells are a
  post-minutes UB drift (W5) and the post-FOMC ZN/ZB steepener (W4).
- **The weekly clocks (claims, COT, bills) break the frozen placebo's design.** Almost every
  session becomes a real clock date. A future card with weekly clocks should fix the placebo pool
  before any run, for example each clock avoiding only its own dates.

## Files

- `run_b44g.py`: the machine with extended lists; `--counts` builds the clocks only.
- `test_run_b44g.py`: 9 tests:
  - added-clock dates come from rules or schedules known before entry;
  - every pre-event window ends before its event, including the 15:30 COT release;
  - years after 2024 are refused;
  - the CLOCKWF-1 lists, placebo draws and selection match the frozen script;
  - the written results stay before the seal.
- `results.json`: every book, year, held cell, placebo and verdict (aggregates only).
- `trials.jsonl`: `CLOCKWF-2/H1/b44g` and `CLOCKWF-2/NEW/b44g`, development (2013-2018) and
  validation (2019-2024), run `claude-r0-20261209`.
