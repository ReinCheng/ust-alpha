# CLOCKMIN-1, L0 batch 47, screen R (Claude, `claude-r0-20261210`)

Pre-registration: `research/signals/L0/batch_2026-12-10_b47_clockplus.md` (card CLOCKMIN-1).
Machine: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, imported unchanged; the runner
asserts its sha256 (`8a0b623d...`). Code: `run_b47r.py` (sha256 in `results.json`). Tests:
`test_run_b47r.py` (9 tests: synthetic bars and books; one reads the written output). Outputs:
`results.json`, `trials.jsonl`. Reproduce from the repository root (about 40 s with 200 placebos):

    uv run --locked python research/signals/L0/claude/b47r/run_b47r.py
    uv run --locked pytest research/signals/L0/claude/b47r/test_run_b47r.py

Everything below is an aggregate. No price levels or cost parameters are given. Screen S's build
was not read.

## 1. Rulings (the `DATA_RULINGS` block of `run_b47r.py`, fixed before the first return)

**R1 Seal.** Test years 2013-2024 go through the frozen `make_config`, which refuses any later year
before anything is read (tested). Every read is cut at 2024-12-31:
- the frozen `load_inputs` (harness 15:00 marks through the public readers, sample `recent`;
  calendar CSVs, GSW curve and buyback file cut on load);
- this file's minute query: `session_date <= 2024-12-31` inside the SQL and year partitions
  through 2024 (a synthetic 2025 bar is shown not to come back, tested).

Every frame passes the frozen `guard()`, which raises on a later row, and the run fails if any
input's latest date is after 2024-12-31. Latest date loaded by any input: 2024-12-31. 2025-2026 is
never read; no post-pass read exists in this script.

**R2 Clocks and release minutes.** The 18 timed clocks of the frozen calendars, with the frozen
event sessions and release minutes T unchanged: FOMC statement, FOMC minutes (14:00), NFP, CPI,
PPI, ECI + import prices, ISM manufacturing, ISM services, Conference Board, 2/3/5/7/10/20/30-year
nominal auctions, TIPS auctions, refunding. Release minutes in use: 08:30, 09:00, 10:00, 11:00,
11:30, 12:30, 13:00, 14:00, 14:15.

**Auction close minutes.** T is the competitive close (`closing_time_comp`, 11:30 or 13:00), as in
the frozen machine, not the results release. Results come out a few minutes after the close, so
they fall inside M3; M1 and M2 end before the close.

**R3 Bar timing.** One-minute bars are stamped at their start (rates_1m panel `ts`, norm/v1
`ts_event`); the bar starting at minute m closes at m+1. The price at minute tau is the close of the
last bar starting in [tau-15, tau-1], so it is known at tau.

| point | bars used (start minute) |
|---|---|
| T-60 (M1 entry) | T-75 .. T-61 |
| T-15 (M2 entry) | T-30 .. T-16 |
| T-1 (M1, M2 exit) | T-16 .. T-2 (the bar starting at T-1, which may hold release trades, is never used: frozen W2 rule) |
| T+1 (M3 entry) | the first bar starting T .. T+13 (frozen W3 forward rule: the first price after the release minute) |
| T+15 (M3 exit, M4 entry) | T .. T+14 |
| T+60 (M4 exit, M5 entry) | T+45 .. T+59 |
| e = min(T+180, 15:00) (M5 exit) | e-15 .. e-1 |

A post-release price never uses a bar that starts before T. Minutes are New York wall-clock
minutes on the session date.

**R4 Missing minutes.**
- No bar in a point's range means no price. The event is then invalid for that instrument: it is
  neither trained on nor traded, and no other bar or contract is substituted.
- A price up to 15 minutes old is used as is; an unchanged price is a zero return.
- The event also needs the session's 15:00 mark row (frozen `has_mark`, which carries the contract
  and DV01) and a finite cost.
- Share of real timed events valid, all years: ZT, ZF, ZN, ZB, UB 0.999-1.000 in M1-M4 and 0.92 in
  M5 (the M5 gap is the 14:00 clocks, R5); TN 0.62 (listed from 2016-01-11); pack 0.98-1.00 in
  M1-M4, 0.91 in M5.

**R5 Windows.** M1 T-60 to T-1; M2 T-15 to T-1; M3 T+1 to T+15; M4 T+15 to T+60; M5 T+60 to
min(T+180, 15:00).
- M5 is undefined when T+60 >= 15:00 (FOMC statements and minutes at 14:00 or 14:15).
- Only M5 is cut. M4 of a 14:15 statement (2010-2012, training only) runs to 15:15.
- Every window lies inside one session and uses the contract held into that session's 15:00 mark
  (frozen `into`), so no roll is crossed.
- An event is traded in the test year of its session and trains year Y if its session is before
  1 January Y.
- 18 clocks x 5 windows x 12 instruments = 1,080 cells.

**R6 Returns and pair legs at minute level.**
- Treasury outrights: (exit price - entry price) x 100 / DV01 at the previous 15:00 mark (the
  frozen pre/post convention), in bp per USD 3k DV01 unit.
- DV01-neutral pairs: 0.5 unit long / 0.5 short of two outrights over the same minutes (frozen
  `INSTRUMENTS`). A pair is valid only when both legs have both prices.
- Red pack: the four GE/SR3 legs (positions 5-8) held into the session's mark (the frozen pack
  legs). Each leg's (exit - entry) / 0.01 in bp, averaged. Valid only if all four legs have both
  prices.

**R7 Costs.** desk-v1 per order at USD 3k DV01 for Treasury legs, tick-v1 for the pack (the frozen
bases' per-session order cost); never written. Training charges each event two unnetted orders per
leg. The book nets orders of the same contract at the same minute before cost (frozen ledger
rule), for example an M3 exit and an M4 entry at T+15 of two clocks on one day.

**R8 Machine (frozen, unchanged).**
- n >= 30, training NW t (automatic lag) >= 2.5, both halves positive.
- One cell per clock, the one with the highest t.
- Equal risk with one scale per test year (no clock above one unit).
- OPS-1 buyback footprint (from 2024-05-01, 38 operations) excluded for Treasury cells.
- Daily book on every master session (flat = 0), Sharpe x sqrt(252), book NW t at lag 10.
- The lag-10 training variant is reported only.

**R9 Placebo.** 200 fake calendars from the frozen `placebo_clocks` (seeds 20261209 + k), drawn for
all 21 real clocks so that fake dates avoid every real clock date, month-end included. The 18 timed
fake clocks keep each year's real release minutes, shuffled, and go through the same machine.
Percentile = share of placebo Sharpes below the real one (ties half).

**R10 CLOCKWF-1 comparison.**
- CLOCKWF-1's daily book is recomputed by the frozen `run_machine` on the same loaded inputs, test
  years 2019-2024 only (primary lag, full book). Both books are on the same master sessions.
- Correlation: Pearson on the 2019-2024 daily nets.
- Equal-risk sum: each book divided by its own 2019-2024 daily sd, then summed; compared with
  CLOCKWF-1 alone.
- Check: the frozen default run (test years 2013-2024) reproduces its published 2019-2024 Sharpe of
  1.0405.

## 2. Results

### Book

| period | Sharpe | NW t (lag 10) | years > 0 | placebo percentile (p95) | gross Sharpe |
|---|---:|---:|---:|---:|---:|
| **2019-2024 (decision)** | **0.30** | **0.81** | **4/6** | **70.0 (0.55)** | 0.61 |
| 2013-2018 | 0.32 | 0.79 | 3/6 | 82.0 (0.57) | 0.80 |

- Sharpe by year: 2013 0.54, 2014 1.43, 2015 -0.60, 2016 2.00, 2017 -1.76, 2018 -0.07, 2019 1.50,
  2020 0.57, 2021 1.18, 2022 -0.77, 2023 0.88, 2024 -1.19.
- Netted costs take about 56% of the gross over 2013-2024. The gross book is itself weak (2019-2024
  gross Sharpe 0.61, t 1.64).
- The placebo distribution is wide: fake calendars reach a 95th percentile of 0.55 in 2019-2024.
  The real book sits at the 70th percentile.
- Training lag 10 (frozen variant, reported only): 2019-2024 Sharpe 0.29, 2013-2018 -0.20.
- 2019-2024 net by clock (each clock's cells alone): the 3-year auction (+18 bp) and TIPS auction
  (+9 bp) carry the book; the 10-year auction, ISM services, 7-year auction and Conference Board
  lose.

### Against CLOCKWF-1 (2019-2024)

| | value |
|---|---:|
| CLOCKWF-1 recomputed (test years 2019-2024 only), Sharpe | 1.05 |
| daily correlation, CLOCKMIN-1 vs CLOCKWF-1 | **0.21** |
| equal-risk sum, Sharpe | **0.87** |
| CLOCKWF-1 alone | 1.05 |

- Check against the frozen default run (test years 2013-2024, CLOCKWF-1 2019-2024 Sharpe 1.0405):
  correlation 0.21, sum 0.86.
- 2013-2018, for information (default run): correlation 0.12, CLOCKWF-1 0.58, sum 0.60.
- Equal-risk sum by year 2019-2024: 1.97, 1.81, 1.16, -0.12, 0.68, -0.10.

### Cells most often held (6-10 cells a year)

- **All test years (2013-2024):**
  - auc_2y/M4/ZN (9 of 12 years)
  - auc_tips/M1/ZF (9)
  - auc_3y/M1/ZT (8)
  - auc_5y/M1/UB (5)
  - fomc_minutes/M3/ZT (5)
  - auc_30y/M2/ZF, auc_10y/M3/ZF, auc_7y/M5/ZF, auc_7y/M5/ZT, ism_svc/M1/ZF, cb_conf/M3/TN (4 each)
- **2019-2024:**
  - auc_3y/M1/ZT (6 of 6)
  - auc_tips/M1/ZF (6)
  - fomc_minutes/M3/ZT (4)
  - cb_conf/M3/TN (4)
  - auc_2y/M4/ZN (4)
- **By window, in cell-years:** M1 34, M3 16, M4 16, M5 13, M2 6.
- **By instrument:** ZF 29, ZT 26, ZN 10, TN 8, UB 7; pairs 5 in total; the pack never.
- The most held cells are mostly auction cells on the short end, often M1 (into the competitive
  close).

## 3. Verdict (screen R)

| pass item (batch rule, CLOCKMIN-1) | result |
|---|---|
| 2019-2024 Sharpe >= 0.7 | **fail** (0.30) |
| NW t >= 2.0 | **fail** (0.81) |
| at least 4 of 6 years positive | pass (4/6) |
| above the 95th percentile of 200 fake calendars | **fail** (70th) |
| daily correlation with CLOCKWF-1 below 0.5 | pass (0.21) |
| equal-risk sum above CLOCKWF-1 alone | **fail** (0.87 < 1.05) |
| both builds agree | pending screen S |

**CLOCKMIN-1 fails screen R.** The minute windows do not repeat CLOCKWF-1's clock effect at minute
resolution:
- the machine's choices are not distinguishable from fake calendars in either period;
- costs take about half of a weak gross;
- the book dilutes CLOCKWF-1 when added at equal risk.

## 4. Caveats

- A price up to 15 minutes old is accepted (R3-R4). How often a stale price was used was not
  counted; only the share of events with any price is (R4).
- The cost model charges a full desk order at every entry and exit, minute windows included. It
  does not model wider spreads in the minutes around a release, so the net may be overstated.
- T for auctions is the competitive close, not the results release (R2). M3 therefore holds the
  few minutes between the close and the results.
