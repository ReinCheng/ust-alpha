# L0 batch 51, screen T (Claude, run `claude-r1-20261210`): OPXCLK-1 and the CASHDAY-1 report row

Binding text: card OPXCLK-1 and the CASHDAY-1 report row in
`research/signals/L0/batch_2026-12-10_b51_ruleflows.md`, and cards A and C of
`research/ideas/round51_2026-12-10/SCOUT_CLOCKS.md`. Machine: the frozen CLOCKWF-1 build
`research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (rulings in `RECON.md` there).
Independent build: no other batch-51 folder was read. Code: `run_b51t.py` (sha256 in `results.json`
and every `trials.jsonl` row); tests: `test_run_b51t.py`.

## Rulings (written before any OPXCLK-1 or CASHDAY-1 return was computed)

- **T0 Machine.** `run_b51t.py` imports the frozen file unchanged (sha256 checked at import; it must
  start `8a0b623d`, the Amendment-2 hash; 2013-2024 inputs are identical to the first frozen run).
  It first reruns CLOCKWF-1 (21 clocks, automatic training lag) and stops unless the full book
  reproduces Sharpe 0.5792 (2013-2018) and 1.0405 (2019-2024) to 4 decimals.
- **T1 Seal.** Test years 2013-2024 only. The frozen config is built with `post_pass=False`, so every
  input is cut at 2024-12-31 and the frozen `guard` raises on any later row. `run_b51t.py` refuses
  any test year after 2024 before reading anything and re-asserts that every input's latest loaded
  date is at or before 2024-12-31 (recorded in `results.json`).
- **T2 Business days and the expiry date.** The card builds the clock "by rule on the machine's
  master calendar", so the business days are the master sessions (days with a ZN 15:00 mark). For
  each month: LBD = the month's last master session; the expiry Friday F is the latest calendar
  Friday of the month with at least two master sessions after F and on or before LBD; the event
  session D = F if F is a session, else the latest session before F. Untimed (the 15:00 settlement
  is the mark). One event a month. Early-close days without a 15:00 mark are not sessions; the
  number of months where a weekday non-session lies between F and LBD (where the CME business-day
  count could differ) is reported as a count, not used.
- **T3 Windows and the month-end drop.** Only W1 (mark D-3 to mark D-1) and W2 (mark D-1 to mark D),
  built by the frozen `spans` (untimed rules): 2 x 12 = 24 cells. An OPX event's window whose exit
  session is after ME-3 (ME = the month-end session of D's month, i.e. the frozen `month_end`
  clock) is marked invalid for both training and trading (this drops W2 when D = ME-2). The same
  rule applies to every placebo OPX date (measured against that date's own month-end).
- **T4 Clock-list extension only.** The clock list becomes the 21 frozen clocks plus `opx` (last).
  The frozen module's `CLOCKS` tuple is extended only while the 22-clock machine runs (the frozen
  `select_year` reads it at call time), so selection (one cell per clock, highest training t >= 2.5,
  n >= 30, same-sign halves), equal-risk sizing with one common scale over all 22 clocks, netting,
  OPS-1 footprint, books and statistics are the frozen ones. OPX cells come from the frozen
  `build_cells`, restricted to W1/W2 with T3 applied.
- **T5 22-clock book.** Full book, 2013-2018 and 2019-2024: Sharpe (daily net x sqrt(252)), NW t of
  the daily net at lag 10 (automatic-lag t reported), years positive. Gate 1: 2019-2024 Sharpe >=
  CLOCKWF-1's reproduced 1.0405 (the card's "1.04"; both comparisons are shown).
- **T6 OPX sub-book.** The daily net ledger of the held OPX cells only, at their 22-clock-book weights
  (frozen `book_legs` dropping the other 21 clocks; orders net within the sub-book; frozen costs).
  Statistic = summed net over 2019-2024 (bp per USD 3k DV01 unit); Sharpe and the clock-years with an
  OPX cell held are reported. If no OPX cell is held in 2019-2024 the statistic is 0.
- **T7 Frozen placebo.** The frozen `placebo_clocks` on all 22 real clocks (seed 20261209 + k, 200
  calendars, 3-session margins, real dates of all 22 clocks excluded), the same 22-clock machine
  (T3-T4 on the fake OPX dates). Percentile of the real OPX sub-book net among the placebo OPX
  sub-book nets (ties half, frozen `_pct`); the 22-clock full-book Sharpe percentile is reported too.
- **T8 Shifted-Friday placebo.** The OPX clock replaced by the same rule with F moved 7 and 14
  calendar days earlier (the session before if that day is not a session); the other 21 clocks real;
  the same machine. Two values only, so "above the 90th percentile" = strictly above
  `numpy.percentile(values, 90)` (linear), which with two values is nearly "above both". The weakness
  (two draws) is stated, not repaired.
- **T9 Gate 2.** The OPX sub-book net 2019-2024 > 0 and strictly above the 90th percentile of the
  frozen placebo and of the shifted-Friday placebo.
- **T10 Ex-month-end-overlap book (gate 3).** The frozen `ex_month_end` book of the 22-clock run (the
  month-end clock's cells dropped, sizes unchanged): 2019-2024 Sharpe >= 0.80. The book without
  month-end and quarter-end is reported beside it.
- **T11 Pass.** Gates 1, 2 and 3 all hold. Agreement with build S is judged at reconciliation.
- **C1 CASHDAY-1 split months.** On the frozen CLOCKWF-1 run (21 clocks, primary, no reselection),
  test years 2013-2024: a split month is a month whose last calendar day is not a master session.
  For the held `month_end` cell of each test year: per-event net = sign x gross - standalone cost
  per USD 3k unit (the frozen training definition), test-year events only, grouped by the month of
  the event session D. Reported: n and mean in split and normal months, the difference, and its
  NW t (OLS of per-event net on a split dummy, events in time order, Newey-West with the automatic
  lag floor(4 (n/100)^(2/9))). For 2013-2018, 2019-2024 and 2013-2024.
- **C2 CASHDAY-1 path.** For the same events (held cell's instrument and sign), the signed gross of
  single-session mark-to-mark segments ME-3..ME+2 (frozen `leg_stats` on mark spans), and the
  windows W2 (ME-1 to ME), the cash-day segment (ME to ME+1; the first session of the next month,
  which is the cash day in split months) and W4 (ME to ME+2). Split minus normal with the NW t of
  C1. Descriptive only; no gate.
- **C3 Output.** Aggregates only: no price level, no trade ledger, no cost parameter, no local path.

## Results

Run: `uv run --locked python research/signals/L0/claude/b51t/run_b51t.py` (about 3 minutes with 200
placebos). Code sha256 in `results.json` and `trials.jsonl`; frozen machine sha256 `8a0b623d...`
checked at import. Every input's latest loaded date is at or before 2024-12-31 (`results.json`
`seal`). Tests: 17 pass (`pytest research/signals/L0/claude/b51t`); `ruff format` and `ruff check`
clean.

**Reproduction (T0).** CLOCKWF-1 full book: 2013-2018 Sharpe 0.5792, 2019-2024 Sharpe 1.0405 (NW t
2.75, 6/6 years positive): exact.

**The OPX clock (T2-T3; dates only).**
- 175 events (2010-06 to 2024), 144 in 2013-2024, 12 a year. Sessions before month-end: 2: 26,
  3: 28, 4: 44, 5: 56, 6: 21 (scout: 27 / 24 / 37 / 65 / 22 on a slightly different session list).
  W2 is dropped for the 26 events at ME-2; no W1 is dropped. 12 events fall on a CLOCKWF-1 clock's
  day (the scout counted 4).
- 15 expiries are not on a Friday: 10 day-after-Thanksgiving Fridays (CME expires on that early-close
  session, which has no 15:00 mark, so the rule takes the Wednesday) and 5 Christmas or Good Friday
  holidays (Thursday, as at CME).
- Calendar check: in one month (2020-06) the master calendar lacks 2020-06-30 (no ZN 15:00 mark), so
  the rule gives 2020-06-19 where CME's expiry was 2020-06-26. Three other months would change only
  if Memorial Day counted as a business day (it does not). Kept as ruled (T2), disclosed.

**Training (report only).** No OPX cell was eligible in any test year 2013-2024: the best training t
of the 24 cells per year was 0.88-2.36 (below 2.5 every year; best 2.36, `opx/W1/ZN/ZB`, short, in
2023). So the walk-forward machine never held an OPX cell.

| book (22 clocks) | 2013-2018 Sharpe | NW t | yrs > 0 | 2019-2024 Sharpe | NW t | yrs > 0 |
|---|---:|---:|---:|---:|---:|---:|
| full | 0.5792 | 1.59 | 5/6 | 1.0405 | 2.75 | 6/6 |
| ex month-end (gate 3) | 0.4468 | 1.21 | 5/6 | 1.0850 | 2.87 | 6/6 |
| ex month- and quarter-end | 0.4185 | 1.13 | 5/6 | 1.0684 | 2.72 | 6/6 |
| OPX-held cells only | 0 (never held) | - | - | 0 (never held) | - | - |

The 22-clock book is CLOCKWF-1's book unchanged. Frozen placebo on the 22-clock full book:
percentile 94.0 (2013-2018) and 100 (2019-2024).

| OPX sub-book net, bp per USD 3k unit | 2013-2018 | 2019-2024 |
|---|---:|---:|
| real | 0.00 | 0.00 |
| frozen placebo (200): percentile / p90 / share of placebos holding an OPX cell | 55.8 / 0.00 / 24.5% | 50.3 / 0.00 / 8.5% |
| shifted Friday -7 days (OPX years held) | -2.95 (3) | +3.32 (2) |
| shifted Friday -14 days (OPX years held) | -0.81 (1) | 0.00 (0) |
| shifted-Friday p90 | -1.03 | 2.99 |

**Verdict (2019-2024): fail.**
- Gate 1 (Sharpe >= 1.0405): holds (1.0405), trivially, because the book is unchanged.
- Gate 2: fails on every part. The OPX sub-book net is 0, so it is not positive, not above the frozen
  placebo's p90 (0.00) and not above the shifted-Friday p90 (2.99).
- Gate 3 (ex-month-end >= 0.80): holds (1.085).
- The clock adds no cell. The one-week-earlier Friday placebo was held in two 2019-2024 years and the
  real expiry never was.

## CASHDAY-1 report row (C1-C2; no gate)

Frozen CLOCKWF-1 run. The held month-end cell was W1 (ME-3 to ME-1) in 7 years and W2 (ME-1 to ME)
in 5 years, always ZT, ZF or ZF/ZN. Split months in 2013-2024 (last calendar day not a session):
44, of which one (2020-06) is a data gap and not a real split. Per-event figures are bp per USD 3k
unit; t is the NW t of split minus normal.

| held month-end cells | split: n, mean | normal: n, mean | diff | t |
|---|---|---|---:|---:|
| net, 2013-2018 | 21, +1.77 | 51, +0.55 | +1.23 | 1.77 |
| net, 2019-2024 | 23, -1.16 | 48, +1.88 | -3.03 | -2.00 |
| net, 2013-2024 | 44, +0.24 | 99, +1.19 | -0.95 | -1.03 |

Signed gross path (held cell's instrument and sign), split minus normal, 2013-2024 (2019-2024 in
brackets):
- ME-3 to ME-2: -0.17, t -0.25 (-0.44, t -0.35).
- ME-2 to ME-1: -0.27, t -0.31 (-2.33, t -1.55).
- W2 (ME-1 to ME): -0.92, t -1.44 (-2.17, t -1.87).
- Cash day (ME to ME+1): -1.98, t -1.55 (-2.89, t -1.27). In split months the mean is -1.14 against
  +0.84 in normal months.
- ME+1 to ME+2: +1.48, t 1.33 (+3.04, t 1.52).
- W4 (ME to ME+2): -0.50, t -0.30 (+0.15, t 0.05).

**Reading.**
- Over 2013-2024 the held month-end cells earn less in split months (+0.24 against +1.19 bp, t -1.0).
  The sign flips between the halves: +1.2 bp (t 1.8) in 2013-2018 and -3.0 bp (t -2.0) in 2019-2024.
- In 2019-2024 the edge sits in normal months, where index extension and the cash and settlement day
  coincide. In split months the move into month-end and the cash day are weaker, and the following
  session gives part of it back. This leans toward a cash and settlement component.
- The evidence is not clear:
  - only the 2019-2024 net difference reaches |t| = 2;
  - the earlier half has the opposite sign;
  - the minimum detectable effect is about 2.7 bp.
- Descriptive only. Any change to the month-end clock would need its own forward-only
  pre-registration.
