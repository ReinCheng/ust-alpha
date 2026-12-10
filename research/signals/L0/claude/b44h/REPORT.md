# CLOCKWF-2, screen H (b44h): breadth extension of the frozen clock book

Claude, 2026-12-09, run id `claude-r1-20261209`. Binding text: `research/signals/L0/batch_2026-12-09_b44_clockwf2.md`.
Machine: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (sha256 `8a0b623d...`), copied to
`run_b44h.py` with only its lists extended (`CLOCKS`, `WINDOWS`, `INSTRUMENTS`; the CLOCKWF-1 lists
stay in the file as `LISTS_V1` and run through the same code). Screen G (`claude/b44g/`) was not read.
Aggregates only: no price level, no trade ledger, no cost parameter. Every input is cut at
2024-12-31; test years after 2024 are refused; there is no post-pass read in this batch.

## Part 1. Written before any return was computed

Part 1 was written from `counts.json` (`run_b44h.py --counts-only`). That mode loads the session
calendar and the calendar files and builds the clocks. It computes no return.

### Rulings

The full text is in `RULINGS_B44H` inside the script. The frozen machine's rulings 1-12 still
apply.

1. **Lists.** CLOCKWF-2 uses 33 clocks, 6 windows and 17 instruments.
   - Clocks: CLOCKWF-1's 21 clocks, minus the pooled FOMC-statement clock and the pooled TIPS
     clock (both are split, below), plus 14 added clocks.
   - Windows: W0 (mark D-5 to mark D-3), W1-W4 as frozen, and W5 (mark D+2 to mark D+5).
   - Instruments: CLOCKWF-1's 12, plus ZN/UB, two flies and two STIR packs.
   - Cells defined: see Part 2.
2. **FOMC SEP split.** The SEP clock holds the scheduled statements that CLOCKWF-1's statement
   clock uses, when the statement date is a `release_date` in `sep_medians.csv` (from 2012-01-25).
   - All other statements form `fomc_nonsep`.
   - The pooled clock is **replaced**, not kept beside the SEP clock: the pre-registration calls SEP
     statements "a separate clock from non-SEP statements".
   - The three 2011 press-conference meetings that published projections count as non-SEP,
     because the file starts in 2012.
3. **TIPS split.** TIPS auctions are split by original term into 5-, 10- and 30-year
   (`treasury_auctions_notes_bonds.csv`; reopenings keep the original term). Release minute =
   `closing_time_comp`. The split replaces the pooled TIPS clock. The 5-, 10- and 30-year counts
   sum to the pooled count (174).
4. **Bill and FRN close times.** Source: `data/cash/securities/auctions.parquet`, cut by SQL at
   2024-12-31. Cash-management bills are excluded.
   - **The auction's term is `security_term`.** The file's `original_security_term` is the CUSIP's
     first term: most 4-week and 13-week auctions reopen 26-week or 52-week CUSIPs, and since
     2018-2022 the 4- and 8-week auctions reopen 8-, 17- or 22-week CUSIPs.
   - The clocks: `bill_short` = 4-, 6- and 8-week (the file has no 6-week auction before 2025);
     `bill_13_26` = 13- and 26-week; `bill_52w` = 52-week; `frn` = FRN auctions. The 17-week bill
     is in no list.
   - One event per date. Release minute = the earliest `close_time_et` among that date's auctions
     of the clock; 11:30 if missing (none is missing from 2009).
   - Close times seen: 10:00, 10:30, 11:00, 11:30 and 13:00 (table below).
5. **Claims holiday shifts.** Claims are released every Thursday at 08:30. When the Thursday is a
   federal holiday, the release is the Wednesday before. Holidays come from pandas
   `USFederalHolidayCalendar` (observed dates, with Columbus Day, Veterans Day and, from 2021,
   Juneteenth).
   - 22 releases are shifted to a Wednesday:
     - Thanksgiving every year;
     - Independence Day in 2013, 2019 and 2024;
     - Veterans Day in 2010 and 2021;
     - Christmas and New Year's Day in 2014.
   - Days with an 08:30 BLS release are kept.
6. **First session.** The first master session of each calendar month (untimed).
7. **FOMC blackout rule.** Applied to each scheduled statement of ruling 2.
   - Meeting start: the statement date for a one-day meeting, the day before for a two-day
     meeting (read from the meeting label in `fomc_dates.csv`).
   - The blackout starts on the second Saturday before the meeting starts (the Fed's policy on
     external communications). The event is the first master session after that Saturday; the
     clock is untimed.
   - Result: Monday in 103 cases and Tuesday in 13 (after a Monday holiday). The event falls 6-8
     sessions before the statement.
   - The rule is applied to 2010 as well; the policy was written down in 2011.
   - Unscheduled meetings have no blackout.
8. **First notice day rule.** The CME rule: the last CBOT business day of the month before the
   delivery month (`ustalpha.studies.roll2.first_notice_day`, which uses exchange holidays only).
   The clock is untimed.
   - The FND is always the last business day of February, May, August or November. The clock is
     therefore a quarterly subset of the month-end sessions; it is kept because it is listed.
   - Five FNDs have no ZN 15:00 mark and are dropped (frozen ruling 1): the Black Friday early
     closes 2013-11-29, 2014-11-28, 2019-11-29 and 2024-11-29, and 2020-02-28.
9. **COT moved releases.** Release dates come from the as-of dates of the CFTC TFF futures-only
   reports on disk, through `ustalpha.data.positioning.cot_release_date`. Release time 15:30.
   - Rule: the Friday of the as-of week; if a federal holiday falls after the as-of date and on or
     before that Friday, the next federal business day after the Friday (normally a Monday).
   - The rule produces 55 non-Friday releases in 2010-2024.
   - The library says the rule matches the CFTC's 2026 schedule. The CFTC page shows only the
     current year, so older schedules were not checked (stated uncertainty).
   - Reports in the 2013 and 2018-19 shutdown backlogs have only an estimated release date. They
     are dropped, which is why 2013 has 46 events and 2019 has 41.
   - 16 release dates have no ZN 15:00 mark and are dropped: the Good Fridays of 2011-2024 (14,
     including 2020-04-10), 2014-10-03 and 2020-02-28.
10. **Windows for a release after the mark.** COT is released at 15:30, after the 15:00 mark.
    - W3 (from the minute after the release to mark D) would be empty, so it is undefined for
      COT, as it is for untimed clocks.
    - W2 runs from mark D-1 to 15:29 on D (the frozen W2 rule, which here spans mark D).
11. **Dropped dates.** Any clock date without a ZN 15:00 mark is dropped (frozen ruling 1):
    - claims: 2014-12-24, 2015-12-24, 2020-02-27 and 2020-12-24;
    - bill_short: 2012-10-29, 2020-02-27 and 2020-12-24;
    - bill_13_26: 2012-10-29 and 2018-12-24;
    - frn: 2024-12-24.
12. **Instruments.**
    - Flies (DV01 1:-2:1): 0.25 / -0.5 / 0.25 of one unit, so summed absolute DV01 is one unit, as
      for the pairs.
    - ZN/UB: 0.5 / -0.5.
    - White pack (forward positions 1-4) and green pack (9-12): built exactly like the red pack
      (harness `stir_pack_marks`, GE then SR3, legs fixed at entry, leg minute bars, tick-v1).
    - The OPS-1 footprint covers Treasury futures only, so no pack is excluded by it.
13. **New-only book.** The CLOCKWF-2 book restricted to the held cells whose clock, window or
    instrument is outside CLOCKWF-1's lists, at the same sizes.
    - The SEP / non-SEP and TIPS-by-tenor clocks count as new.
    - A strict variant that counts them as old is reported for information.
14. **Pass** (pre-registration), decision years 2019-2024:
    - Sharpe >= 1.2;
    - NW t (lag 10) >= 2.5;
    - at least 5 of 6 years positive;
    - above the 95th percentile of 200 placebo calendars;
    - Sharpe above CLOCKWF-1's 1.04;
    - the new-only book's net positive.

    Gate 3 (both builds agree) is judged against screen G.
15. **Placebo caveat (frozen ruling 11, unchanged).** Fake dates are drawn from sessions that are
    no clock's real date.
    - With weekly clocks on Monday (13/26-week bills), Tuesday or Thursday (short bills), Thursday
      (claims) and Friday (COT), few such sessions remain. Many fake dates therefore come from
      other weekdays, and some fake clocks get fewer events than the real ones.
    - The fake-to-real event ratio per clock is reported in `results.json`.
    - This is the frozen rule applied to a denser calendar. It is not a change.

### Dropped clocks

None. Every added clock could be built from files on disk or a published rule. The 6-week bill has
no auction before 2025, so `bill_short` is 4- and 8-week bills only.

### Event counts per added clock and calendar year

Sessions run from 2010-06-08 to 2024-12-31 (3,640 sessions), so 2010 is a partial year. The last
two rows are the pooled clocks that the splits replace.

| clock | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 | 24 | total | dropped | release times (ET) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| first_session | 7 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 175 | 0 | untimed |
| fomc_sep | 0 | 0 | 5 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 3 | 4 | 4 | 4 | 4 | 52 | 0 | 12:30 x5, 14:00 x47 |
| fomc_nonsep | 5 | 8 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 64 | 0 | 12:30 x3, 14:00 x47, 14:15 x14 |
| fomc_blackout | 5 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 7 | 8 | 8 | 8 | 8 | 116 | 0 | untimed |
| claims | 30 | 52 | 52 | 52 | 52 | 51 | 52 | 52 | 52 | 52 | 51 | 52 | 52 | 52 | 52 | 756 | 4 | 08:30 |
| auc_tips5 | 1 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 4 | 5 | 4 | 4 | 4 | 4 | 50 | 0 | 11:00 x1, 11:30 x4, 13:00 x45 |
| auc_tips10 | 3 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 6 | 87 | 0 | 11:30 x3, 13:00 x84 |
| auc_tips30 | 1 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 2 | 2 | 2 | 2 | 2 | 2 | 37 | 0 | 11:30 x1, 13:00 x36 |
| bill_short | 30 | 52 | 51 | 53 | 52 | 52 | 52 | 52 | 53 | 52 | 51 | 52 | 52 | 52 | 52 | 758 | 3 | 10:00 x13, 11:30 x721, 13:00 x24 |
| bill_13_26 | 29 | 52 | 51 | 53 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 52 | 53 | 758 | 2 | 10:00 x6, 11:30 x749, 13:00 x3 |
| bill_52w | 7 | 13 | 13 | 13 | 13 | 13 | 13 | 13 | 14 | 13 | 13 | 13 | 13 | 13 | 13 | 190 | 0 | 11:30 x164, 13:00 x26 |
| frn | 0 | 0 | 0 | 0 | 12 | 12 | 12 | 12 | 12 | 13 | 12 | 12 | 13 | 12 | 11 | 133 | 1 | 11:00 x1, 11:30 x118, 13:00 x14 |
| fnd | 2 | 4 | 4 | 3 | 3 | 4 | 4 | 4 | 4 | 3 | 3 | 4 | 4 | 4 | 3 | 53 | 5 | untimed |
| cot | 29 | 52 | 51 | 46 | 50 | 51 | 52 | 51 | 50 | 41 | 50 | 51 | 52 | 51 | 51 | 728 | 16 | 15:30 |
| (auc_tips, replaced) | 5 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 12 | 13 | 12 | 12 | 12 | 12 | 174 | 0 | 11:00 x1, 11:30 x8, 13:00 x165 |
| (fomc_statement, replaced) | 5 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 7 | 8 | 8 | 8 | 8 | 116 | 0 | 12:30 x8, 14:00 x94, 14:15 x14 |

Power notes:
- A cell needs at least 30 training events. The quarterly clocks become eligible late:
  - `fnd` and `fomc_sep` can be held from test year 2019 and 2020;
  - `auc_tips30` only from 2022;
  - `frn` from 2017.
- The weekly clocks (claims, bills, COT) can be held in every test year.

Seal at counting time: every input's latest loaded date is on or before 2024-12-31.
- `auctions.parquet`: 2024-12-30;
- `cftc_tff`: 2024-12-31;
- calendar files: on or before 2024-12-31.

## Part 2. Results (written after the full run)

The run covers test years 2013-2024, with 200 placebo calendars for each list. Cells defined:
3,247 for CLOCKWF-2 and 972 for CLOCKWF-1. `code_sha256` of `run_b44h.py` is recorded in
`results.json` and `trials.jsonl`. Seal: the latest date loaded from any input is 2024-12-31.

### Verdict: CLOCKWF-2 fails (gates 1 and 2); gate 3 waits for screen G

**Decision years 2019-2024** (daily book, USD 3k DV01 per order, desk-v1 and tick-v1):

| gate | needed | CLOCKWF-2 | result |
|---|---|---:|---|
| Sharpe | >= 1.2 | **0.848** | fail |
| NW t (lag 10) | >= 2.5 | 2.04 | fail |
| years positive | >= 5 of 6 | 5 | pass |
| placebo percentile (200) | > 95 | 100 (p95 0.37) | pass |
| incremental: Sharpe above CLOCKWF-1 | > 1.04 (reproduced 1.0405) | 0.848 | **fail** |
| incremental: new-only book positive | net > 0 | +0.034 bp a session (Sharpe 0.42) | pass |
| builds agree | screen G | - | pending |

**All books by period:**

| book | 2013-2018 Sharpe / t / yrs+ | 2019-2024 Sharpe / t / yrs+ | placebo pct 2013-18 / 2019-24 |
|---|---|---|---|
| CLOCKWF-2 full | 0.41 / 1.08 / 4 | **0.85 / 2.04 / 5** | 47 / 100 |
| CLOCKWF-2 ex month-end | 0.34 / 0.90 / 4 | 0.86 / 2.07 / 5 | - |
| CLOCKWF-2 new-only cells | 0.29 / 0.77 / 4 | 0.42 / 1.05 / 4 | 36 / 82.5 |
| new-only, strict (split clocks counted as old) | 0.30 / 0.78 / 4 | 0.39 / 0.94 / 4 | - |
| CLOCKWF-2, training lag 10 (variant, not deciding) | 0.35 / 0.88 / 4 | 0.54 / 1.27 / 5 | - |
| **CLOCKWF-1 lists through this code** | 0.5792 / 1.59 / 5 | **1.0405 / 2.7499 / 6** | 94.5 / 100 |

**CLOCKWF-1 reproduces exactly.** Run through `run_b44h.py` with its own lists, CLOCKWF-1 matches
`b42_recon/clockwf1_frozen_results.json` in every field: every period statistic, every year, and
every held cell with its sign, training t and weight. The same holds for its placebo: percentiles
94.5 / 100 and p95 0.6544 / 0.4387. The added slots, bases and list parameters change nothing for
the old lists.

**By year (Sharpe of the daily book):**

| year | CLOCKWF-2 | new-only | CLOCKWF-1 | cells held (CLOCKWF-2 / CLOCKWF-1) |
|---|---:|---:|---:|---|
| 2013 | -0.39 | -0.50 | -0.02 | 18 / 9 |
| 2014 | 1.07 | 1.01 | 0.80 | 17 / 6 |
| 2015 | 0.78 | 0.94 | 0.15 | 22 / 14 |
| 2016 | 0.82 | 0.25 | 1.36 | 20 / 11 |
| 2017 | 0.63 | 1.14 | 0.41 | 21 / 11 |
| 2018 | -0.93 | -1.40 | 0.93 | 24 / 13 |
| 2019 | 1.12 | -0.04 | 1.46 | 24 / 13 |
| 2020 | 3.04 | 1.55 | 2.62 | 22 / 13 |
| 2021 | 0.97 | 0.84 | 0.83 | 25 / 13 |
| 2022 | -0.31 | -0.89 | 0.69 | 24 / 11 |
| 2023 | 0.15 | 0.01 | 0.26 | 26 / 15 |
| 2024 | 1.74 | 2.05 | 0.78 | 24 / 12 |

### Incremental comparison with CLOCKWF-1

- **Breadth lowered the Sharpe.** The decision-period Sharpe falls from 1.04 to 0.85, and the
  development Sharpe from 0.58 to 0.41.
- **The selection held more, and newer, cells.**
  - CLOCKWF-2 holds 22-26 cells a year in 2019-2024, against 11-15 for CLOCKWF-1.
  - 85 of the 145 cell-years in that period are new cells. By source: 53 have a new clock, 41 a
    new window and 15 a new instrument (a cell can be new in more than one way).
- **Why equal risk dilutes the book.** Each added cell takes the same risk as the old ones. The
  new-only book alone earns Sharpe 0.42 (t 1.05), which is below the old cells, so the full book
  weakens. The daily nets of the two books correlate 0.78. The new-only book correlates 0.41 with
  CLOCKWF-1.
- **The new-only book passes gate 2b only as written.** Its net is positive, but it sits at the
  82.5th placebo percentile (p95 0.58), so it does not beat fake calendars.
- **No new cell type adds value on its own here.**
  - STIR packs: white and green pack cells are held only in 2013-2018 (ISM, first session), never
    in 2019-2024.
  - Flies and ZN/UB: held in 15 cell-years.
- **The lag fork still matters.** With training lag 10, CLOCKWF-2 falls to 0.54 (CLOCKWF-1: 0.46).

### Cells held most often (CLOCKWF-2)

2019-2024 (years held of 6):
- 6 years: fomc_minutes/W5/UB (new), fomc_nonsep/W4/ZN/ZB (new), ppi/W2/UB.
- 5 years: cpi/W4/ZN/UB (new), ism_mfg/W1/ZF, quarter_end/W1/ZT.
- 4 years: auc_10y/W1/TN, auc_3y/W2/ZT, bill_13_26/W2/ZT/ZF (new), cb_conf/W1/ZB,
  first_session/W1/ZF (new), fomc_sep/W4/ZN/ZB (new), ism_svc/W0/ZF (new), month_end/W1/ZF.

2013-2024 (years held of 12):
- fomc_minutes/W5/UB: 10.
- cpi/W4/ZN/UB: 8.
- auc_2y/W3/ZN: 7.
- 6 years each: auc_5y/W0/ZN/ZB, bill_13_26/W2/ZT/ZF, bill_short/W1/UB, claims/W4/UB,
  eci_import/W1/ZF/ZN/ZB, fomc_nonsep/W4/ZN/ZB, month_end/W1/ZF, ppi/W2/UB, quarter_end/W1/ZT.

The full lists, with signs, training t and relative weights for each year, are in
`results.json` under `cells_most_held` and `clockwf2_primary_lag_auto.years`.

### Placebo

The frozen rule needs sessions that are no clock's real date. With CLOCKWF-2's weekly clocks
(Monday and Thursday bills, Thursday claims, Friday COT) few remain.
- **Fewer fake events.** The fake claims, bill_short, bill_13_26 and COT clocks get only 25-27%
  of their real events. Most other clocks get 79-100%.
- **Weekday mix lost.** 999,800 fake dates were drawn off their weekday, against 29,800 for
  CLOCKWF-1.
- **The null is degraded.**
  - In 2013-2018 the placebo median Sharpe is +0.42 and the real book sits at the 47th percentile.
  - In 2019-2024 the placebo median is -0.05 and the p95 is 0.37.

The percentile gate therefore passes against a degraded null. This does not change the verdict,
which fails on Sharpe, t and the incremental gate.

### Dropped clocks

None (see Part 1). The 6-week bill has no auction before 2025.

### Uncertainty

- COT release dates rest on the library rule, which was checked only against the 2026 schedule.
- The FOMC blackout rule is applied to 2010 as well, although it was written down in 2011.
- The SEP split replaces the pooled statement clock. If screen G instead keeps the pooled clock and
  adds a SEP clock, the builds will differ in that clock.
- The H1 result again depends on the training-lag fork: lag 10 gives 0.54.

### Reproduce

```
uv run --locked python research/signals/L0/claude/b44h/run_b44h.py --counts-only   # counts.json
uv run --locked python research/signals/L0/claude/b44h/run_b44h.py                 # results.json, trials.jsonl
uv run --locked pytest research/signals/L0/claude/b44h -q
```

`trials.jsonl` holds 49 rows: `CLOCKWF-2/H1/b44h` and `CLOCKWF-2/NEW/b44h`, development (test years
2013-2018) and validation (2019-2024), run `claude-r1-20261209`, status ok, all values finite.
