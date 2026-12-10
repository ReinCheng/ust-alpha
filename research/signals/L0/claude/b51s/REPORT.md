# OPXCLK-1 and the CASHDAY-1 report row, screen S (b51s, Claude, run `claude-r0-20261210`)

Pre-registration: `research/signals/L0/batch_2026-12-10_b51_ruleflows.md` (card OPXCLK-1 and the
CASHDAY-1 report row), binding rules `research/ideas/round51_2026-12-10/SCOUT_CLOCKS.md` cards A and
C. Machine: the frozen `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, imported unchanged
by path after a sha256 check (`8a0b623d...`, the Amendment 2 freeze). Code `run_b51s.py`, tests
`test_run_b51s.py`. Walk-forward test years 2013-2024; every input is cut at 2024-12-31 and any test
year after 2024 is refused before anything is read (the frozen refusal; this script has no
post-pass flag). Aggregates only: no price level, no trade ledger, no cost parameter.

## 1. Rulings (written before any return was computed)

Machine
- **S1 Frozen machine.** Calendar, clocks 1-21, cells, windows, training statistic (automatic NW
  lag), eligibility (n >= 30, t >= 2.5, both halves net > 0), one cell per clock, equal-risk sizing
  with one scale r_Y per test year, OPS-1 footprint, netted ledger, costs (desk-v1 at USD 3k DV01,
  tick-v1 for the pack; never written) and placebo generator are the frozen functions. The only
  change is the clock list: the frozen `CLOCKS` tuple is extended to 22 (`opx` last) while the
  22-clock machine runs, so `select_year` can hold an OPX cell. Selection, sizing and the ledger
  are otherwise untouched; the year scale r_Y is the minimum over all held cells, OPX included.
- **S2 Reproduction first.** The 21-clock frozen run is recomputed in the same process and must give
  2013-2018 Sharpe 0.5792 and 2019-2024 Sharpe 1.0405 (4 dp); otherwise the script stops.

The OPX clock
- **S3 Expiry date.** Business days = the machine's master sessions (days with a ZN 15:00 mark),
  as the card says ("built by rule on the machine's master calendar"). For each calendar month with
  sessions, L = its last session. The expiry Friday is the latest calendar Friday F of that month
  with at least two sessions s with F < s <= L. The event session D = F if F is a session, else the
  last session before F. One untimed event per month (the expiring options settle on the 15:00
  futures settlement, the mark).
- **S4 Windows.** Only W1 (mark D-3 to mark D-1) and W2 (mark D-1 to mark D), the frozen untimed
  spans; W3 and W4 are not built. An event's window is dropped (neither trained nor traded) when
  its exit session is after ME - 3, where ME is the last session of D's month: this removes W2 when
  D = ME - 2 and nothing else under S3. 2 windows x 12 instruments = 24 cells (996 in all).
  Implemented by setting the frozen cell's validity mask to false for those events.

Gates (2019-2024 decides; 2013-2018 reported)
- **S5 Book.** The 22-clock book's statistics are the frozen `period_stats` (daily net on every
  session, flat = 0, Sharpe x sqrt(252), NW t lag 10, a year positive when its summed net > 0).
  Gate 1: 2019-2024 Sharpe >= the reproduced CLOCKWF-1 Sharpe (1.0405, of which the batch's 1.04 is
  the rounding).
- **S6 OPX sub-book.** The legs of the held OPX cells only, at their 22-clock weights, through the
  frozen ledger on their own (netting within the sub-book). Statistic: its summed 2019-2024 daily
  net, bp per USD 3k DV01 unit (0 when no OPX cell is held). Its Sharpe is reported. Gate 2: net > 0
  and above the 90th percentile (numpy linear) of each placebo below.
- **S7 Frozen placebo.** The frozen `placebo_clocks` on all 22 real clocks (seeds 20261209 + k,
  k < 200; fake OPX dates keep the real count per year and weekday, drawn off every real clock
  date), the 22-clock machine with S4's windows and drop rule applied to the fake OPX dates (their
  own month-end). The placebo statistic is each run's fake-OPX sub-book net, as S6. Reported only
  (not deciding): the same with only the OPX clock faked and the 21 real clocks kept, and the full
  22-clock book's percentile.
- **S8 Shifted-Friday placebo.** Two runs of the 22-clock machine with the OPX clock replaced by the
  S3 Friday minus 7 and minus 14 calendar days (session before if not a session), same windows and
  drop rule. The 90th percentile of the two sub-book nets is the linear-interpolated value
  (low + 0.9 x (high - low)); exceeding both is also reported.
- **S9 Ex-month-end-overlap book.** The card does not define it beyond its name. S4 already removes
  every OPX window that would overlap a month-end window (OPX W1 for D = ME - 2 ends at the ME - 3
  mark, where month-end W1 starts: they share a mark, not an interval); the count of traded OPX
  windows overlapping any month-end W1, W2 or W4 interval is reported and should be 0. The judged
  book is therefore the 22-clock book without the month-end clock's cells (the frozen `ex_month_end`
  book, sizes unchanged). Gate 3: its 2019-2024 Sharpe >= 0.80. The book without month-end and
  quarter-end is reported.
- **S10 Verdict.** Pass in this build = gates 1-3. "Both builds agree" is judged at intake against
  screen T. No 2025-2026 read in any case.

CASHDAY-1 report row (no gate; frozen 21-clock run as it stands, no reselection)
- **C1 Split month.** A month whose last calendar day is not a master session. Its cash day is the
  first session after its month-end session (ME + 1). Normal months: the cash day is ME.
- **C2 Per-event net.** For each test year, the held `month_end` cell (one per year) and each of its
  traded test events: held sign x gross - standalone cost (entry + exit + rolls), bp per USD 3k DV01
  unit, unweighted (the frozen training net). Split vs normal: means, counts, and the difference
  from an OLS of the event net on a split dummy with a Newey-West (Bartlett) standard error at the
  automatic lag floor(4 (n/100)^(2/9)), events in time order. Reported for 2013-2024 pooled and for
  2013-2018 (development) and 2019-2024 (validation).
- **C3 Path.** For every month-end event of the held cell's test years, the held instrument (legs
  as the frozen `INSTRUMENTS`) and the held sign: the signed gross mark-to-mark steps ending at
  sessions ME - 1, ME, ME + 1 and ME + 2 (step k = mark k - 1 to mark k). W2 = step ME; W4 = steps
  ME + 1 and ME + 2 (it holds the split months' cash day ME + 1). Reported for split and normal
  months with the difference and its NW t as in C2. A step is used only when every leg has a mark
  on both sessions; the next month's sessions after 2024-12-31 are not read (a December 2024 event
  lacking them drops from the W4 rows).

## 2. Results (`results.json`, `trials.jsonl`; code sha256 `7e880436...`)

**Reproduction.** The frozen 21-clock run gives 2013-2018 Sharpe 0.5792 and 2019-2024 Sharpe 1.0405,
exactly the frozen record; 972 cells (996 with the OPX clock).

**The OPX clock.** 175 events (2010-06 to 2024), 144 in 2013-2024, 12 a year, the scout's counts.
Sessions before month-end: 2: 26, 3: 28, 4: 44, 5: 56, 6: 21. 160 events are Fridays; 11 are
Wednesdays (Novembers in which the expiry Friday is the day after Thanksgiving, which has no 15:00
mark, so S3 takes the session before) and 4 Thursdays (Good Fridays). 12 events fall on a CLOCKWF-1
clock day (the scout counted 4 on its slightly different session list). No traded OPX window overlaps
a month-end W1, W2 or W4 interval (0, as S4 implies).

**No OPX cell is ever held.** In no test year does any of the 24 OPX cells reach the training gate
(t >= 2.5 with both halves positive). The best training t per year is 0.88-1.73 in 2013-2020 and
2.24 (2021, W2 TN), 1.98, 2.36 (2023, W1 ZN/ZB) and 1.87 in 2022-2024. The 22-clock book is therefore
identical to CLOCKWF-1.

| book (22 clocks) | 2013-2018 Sharpe | NW t | years > 0 | 2019-2024 Sharpe | NW t | years > 0 |
|---|---:|---:|---:|---:|---:|---:|
| full | 0.58 | 1.59 | 5/6 | 1.04 (1.0405) | 2.75 | 6/6 |
| ex month-end (S9, judged) | 0.45 | 1.21 | 5/6 | 1.09 | 2.87 | 6/6 |
| ex month-end and quarter-end | 0.42 | 1.13 | 5/6 | 1.07 | 2.72 | 6/6 |

NW t at lag 10 on the daily net. Full book against the frozen placebo (200 fake 22-clock calendars):
percentile 94.0 (2013-2018) and 100 (2019-2024).

**OPX sub-book.** Net 0.00 bp in both periods (no cell held, no session active).
- Frozen placebo: fake-OPX sub-book net is exactly 0 in 91.5% of placebos in 2019-2024 (75.5% in
  2013-2018); its 90th percentile is 0.00 bp, and the real 0.00 sits at percentile 50.25 (55.75).
  OPX-only fake (reported): the same, percentile 50.25 (53.75).
- Shifted-Friday placebo, 2019-2024: one week earlier +3.32 bp, two weeks earlier 0.00 (90th
  percentile 2.99 bp). 2013-2018: -2.95 and -0.81.

**Gates (2019-2024)**

| gate | value | result |
|---|---|---|
| 1. 22-clock Sharpe >= CLOCKWF-1 (1.0405) | 1.0405 (identical book) | pass (trivially) |
| 2. OPX sub-book net > 0 | 0.00 bp | **fail** |
| 2. above frozen-placebo p90 | 0.00 vs 0.00 | **fail** |
| 2. above shifted-Friday p90 | 0.00 vs 2.99 bp | **fail** |
| 3. ex-month-end-overlap book >= 0.80 | 1.09 | pass |

**Verdict, this build: OPXCLK-1 fails** (gate 2: the clock never earns a cell). Agreement with
screen T is judged at intake. No forward ledger, and no 2025-2026 read.

## 3. CASHDAY-1 report row (frozen CLOCKWF-1 run, no gate)

Held month-end cells: W2 ZT (2013, 2016, 2017, 2024), W1 ZF (2014, 2018-2021, 2023), W2 ZF/ZN
(2015), W1 ZT (2022). Split months on the master calendar: 53 in 2010-06..2024, 44 traded events in
2013-2024 (the scout counted 50 / 42 on its session list). Per event, bp per USD 3k DV01 unit, NW t
(automatic lag) on split minus normal:

| | 2013-2024 split / normal | diff (t) | 2013-2018 diff (t) | 2019-2024 diff (t) |
|---|---|---:|---:|---:|
| held cell per-event net | 0.24 / 1.19 (n 44 / 99) | -0.95 (-1.03) | +1.23 (1.77) | -3.03 (-2.00) |
| step to ME-1 | -0.09 / 0.26 | -0.35 (-0.39) | +1.82 (3.21) | -2.46 (-1.64) |
| W2: step to ME | 0.23 / 1.15 | -0.92 (-1.43) | +0.32 (0.67) | -2.14 (-1.85) |
| step to ME+1 (split months' cash day) | -1.14 / 0.84 | -1.98 (-1.55) | -1.21 (-1.44) | -2.89 (-1.27) |
| step to ME+2 | 1.15 / -0.33 | +1.48 (1.33) | -0.17 (-0.20) | +3.04 (1.52) |
| W4: ME to ME+2 | 0.01 / 0.51 | -0.50 (-0.30) | -1.37 (-1.22) | +0.15 (0.05) |

Path rows are the held instrument's signed gross mark-to-mark steps (no cost). One normal-month
event lacks its W4 steps (December 2024: the next sessions are after the seal).

**Reading.** No clear split. Pooled over 2013-2024 the held month-end cells earn less in split
months (0.24 vs 1.19 bp, t -1.03), but the sign flips between the halves (+1.23 in 2013-2018,
-3.03 in 2019-2024, t -2.00 only in the later half), and the gap sits mostly before the cash day
(ME-1 and ME steps), not on it. On the split months' cash day (ME+1) the held direction loses about
1.1 bp on average and the next session gains it back (ME+2), so W4 shows no difference (t -0.30).
With about 44 split events the minimum detectable effect is about 2.7 bp; nothing pooled reaches
it. The data do not separate an index-extension flow from a cash-reinvestment flow; the month-end
clock should stay as it is (any change would be forward-only and separately pre-registered).

## 4. Reproduce

    uv run --locked python research/signals/L0/claude/b51s/run_b51s.py
    uv run --locked pytest research/signals/L0/claude/b51s -q

About two minutes with 200 placebos. Lint: `ruff format --check` and `ruff check` clean.
