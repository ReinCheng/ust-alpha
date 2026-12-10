# L0 batch 42 screen A (Claude): CLOCKWF-1, a walk-forward clock book

Binding: `research/signals/L0/batch_2026-12-09_b42_breadth.md` and SCOUT_BREADTH card 1 ("Exact
rule"). Code `run_b42a.py`, tests `test_run_b42a.py`, numbers `results.json`, trials `trials.jsonl`
(run `claude-r0-20261209`). Independent build: screen B (`b42b`) was not read. Nothing dated
2025-01-01 or later was loaded (latest date loaded is recorded in `results.json` and tested); the
card's post-pass 2025-2026 read is not part of this screen.

## Rulings (written before any return was computed)

1. **Clock count.** The card says "20 clocks" but its list names 21 (month-end, quarter-end,
   mid-month 15th, FOMC statement, FOMC minutes, NFP, CPI, PPI, ECI + import prices, ISM
   manufacturing, ISM services, Conference Board, seven nominal auction tenors, TIPS auctions,
   refunding statement). The list is binding and no clock may be added or removed after a result,
   so all 21 are used: at most 21 cells held.
2. **Calendar files.** Every file the card names is on disk. FOMC statements: scheduled meetings
   of `configs/calendars/fomc_events.csv` with their statement times (it carries times;
   `fomc_dates.csv` does not); FOMC minutes: `fomc_dates.csv` kind `minutes`. Auctions:
   `treasury_auctions_notes_bonds.csv`, floating-rate notes excluded, nominal clocks by
   `original_security_term` (reopenings stay in their tenor), TIPS = `inflation_index_security`
   Yes (all tenors, one clock), time = `closing_time_comp`. BLS 08:30 file: `empsit`, `cpi`, `ppi`,
   and `eci` + `ximpim` (one clock). 10:00 file: `ism_mfg`, `ism_svc`, `cb_conf`. A clock date
   that is not a marked session (no 15:00 ZN mark: holiday or early close) is dropped; counts are
   in `results.json`.
3. **Windows.** Marks = the harness 15:00 New York marks (`ustalpha.screen.marks`, close of the
   last 14:00-14:59 bar; CME settlement time). W1 mark D-3 to mark D-1; W2 mark D-1 to the price at
   the event minute (last trade of the bars starting in the 30 minutes before it); W3 from the
   price one minute after the event (last trade up to and including the release-minute bar) to
   mark D; W4 mark D to mark D+2. Untimed clocks (month-end, quarter-end, 15th): W2 = mark D-1 to
   mark D and W3 is undefined (no event minute), so those 36 cells do not exist: 21 x 4 x 12 - 36
   = 972 cells.
4. **FOMC minutes time.** Not in the file; released at 14:00 New York throughout 2010-2024.
5. **Refunding statement 2013 Q1** has no time in the file; the then-current 09:00 is used.
6. **Sizing.** Equal risk: a held cell's base position (outright +1 unit; pair +1/-1 unit; pack +1
   unit) is scaled by r / (training sd of net per event), r per test year = the largest value that
   keeps every held cell's summed absolute DV01 at or below one USD 3k unit. One cell per clock, so
   the per-clock cap holds; an event of a cell that would overlap that cell's previous open window
   is skipped (counted).
7. **Legs.** ZT, ZF, ZN, TN (from 2016-01-11), ZB, UB: harness `treasury_marks` (GSW DV01 at entry,
   rolls at the 15:00 mark of the last session of a contract, charged as exit + entry). Intraday
   prices come from the same contract's `rates_1m` panel bars (contract checked against the mark).
   Red pack: harness `stir_pack_marks((5, 8))` (GE to 2022-06-06, then SR3; legs fixed at entry;
   reform share charged as roll); intraday pack prices are the minute closes of the four legs held
   into the session from `norm/v1/ohlcv-1m` (GE/SR3), against their own settlement rates. A leg row
   dated off the ZN calendar invalidates the next calendar return (no window crosses it).
8. **Costs.** desk-v1 per order at USD 3k DV01 (`ustalpha.eval.desk_cost`, decision size) for
   Treasury legs, tick-v1 (`marks.stir_order_cost_bp`) for the pack; never written. Training uses
   the unnetted round trip per event (plus rolls inside the window). The book nets orders of the
   same leg at the same minute before cost and charges rolls with the harness engine rule.
9. **OPS-1 footprint.** Any event whose window (start to end session, inclusive) touches a
   Treasury buyback operation day from 2024-05-01 (`data/ops/tsy_buybacks.csv`) is dropped, in
   training, test and placebo.
10. **Walk-forward.** Test year Y uses events whose window closed before 1 January Y. Data start
    2010-06-08. Trade sign = sign of the training mean gross; net = sign x gross - round trip;
    eligible when n >= 30, Newey-West t (lag 10, harness `newey_west_t`) of net >= 2.5, and the
    net mean is positive in both halves (first floor(n/2) events, rest). Per clock the eligible cell
    with the highest t is held.
11. **Book statistics.** Daily net P&L on every calendar session (zero when flat); Sharpe =
    mean / sd x sqrt(252); NW t lag 10 on the daily series; a year is positive when its net sum is
    positive. Decision on test years 2019-2024; 2013-2018 is information.
12. **Ex-month-end book.** Primary: the held cells of the month-end and the quarter-end clocks are
    removed (both are month-end dates and the EOM-1 mechanism); sizes of the other cells unchanged,
    no replacement. Also reported: only the month-end clock removed.
13. **Placebo.** 200 fake calendars (seed 20261209): per clock, year and weekday, the same count of
    dates drawn without replacement from sessions that carry no real clock date (union over the 21
    clocks); each fake date keeps the minute of a real event of its group. If a (year, weekday)
    pool is too small, the rest are drawn from the same year's other non-clock sessions (count
    reported). Each calendar runs through the same cells, walk-forward, sizing, netting and costs.
    The real Sharpe's percentile is the share of placebo Sharpes strictly below it.

## Data checks (before results were read)

- Calendar 2010-06-08..2024-12-31; latest date loaded 2024-12-31. 972 cells. Clock events after
  mapping: 57-233 per clock (20-year auctions and the refunding statement are the thinnest); 18
  dates dropped as off-calendar (NFP 5, ISM services 3, Conference Board 3, CPI 2, 5Y 2, 7Y 2, 2Y 1).
- Intraday reconciliation: for every leg and event minute, (mark D-1 to minute) + (minute + 1 to
  mark D) correlates 0.94-0.999 with the harness daily return (the gap is the release minute
  itself). TN exists from 2016-01-11 only; pack minute prices are available on 99% of sessions.
- 37 OPS-1 buyback days in 2024-05..12 excluded. Placebo: 149 fake dates per calendar (about 4.6%
  of events) fell back to another weekday of the same year (ruling 13), because some weekday pools
  of non-clock sessions are small (for example nine non-clock Wednesdays in 2019).

## Results (aggregates; bp per USD 3k DV01 unit, net of netted desk-v1 / tick-v1 costs)

Walk-forward: 43-73 of 972 cells eligible per year; 12-15 cells held per year (161 cell-years; median
training t 3.16, median training n 75, median training net 1.0 bp per event). Windows of the held
cells: W1 65, W2 36, W4 36, W3 24; the red pack was held twice (2014). Two events skipped for
overlap.

| book | test years | Sharpe | NW t (lag 10) | years positive | placebo percentile (Sharpe) |
|---|---|---:|---:|---:|---:|
| full (H1) | 2019-2024 (decision) | 0.37 | 0.93 | 4 / 6 | 95.5 |
| full | 2013-2018 (information) | 0.19 | 0.50 | 3 / 6 | 85.5 |
| ex month-end and quarter-end | 2019-2024 | 0.32 | 0.79 | 4 / 6 | 94.0 |
| ex month-end and quarter-end | 2013-2018 | -0.01 | -0.03 | 3 / 6 | 70.5 |
| ex month-end clock only | 2019-2024 | 0.38 | 1.00 | 4 / 6 | - |
| ex month-end clock only | 2013-2018 | 0.03 | 0.07 | 3 / 6 | - |

Placebo (200 fake calendars, same machine), book Sharpe percentiles 5 / 50 / 95 / 99:
2019-2024 full -0.69 / -0.18 / 0.35 / 0.60; ex-month-end -0.71 / -0.18 / 0.38 / 0.59.
2013-2018 full -0.86 / -0.23 / 0.38 / 0.70. The placebo median is negative: selection on noise
plus costs loses money, so the real machine sits about 0.55 Sharpe above the placebo median.

Full book by test year (Sharpe; cells held): 2013 -0.25 (11), 2014 1.60 (13), 2015 -0.73 (15),
2016 0.39 (13), 2017 -0.04 (12), 2018 0.61 (15), 2019 -0.01 (15), 2020 2.39 (13), 2021 -0.24 (14),
2022 0.48 (12), 2023 0.18 (15), 2024 0.76 (13). 2020 and 2022 carry about 88% of the 2019-2024
net sum.

Cells held most often (years out of 12): CPI W4 ZN/ZB 9; 3Y auction W2 ZN/ZB 7; 7Y auction W3 ZF
6; NFP W1 ZB 6; Conference Board W1 ZT/ZN 5; month-end W1 ZF 5 (the EOM-1 cell); then 2Y auction
W3 ZN, 30Y auction W1 TN, 5Y auction W4 ZT, ISM manufacturing W1 ZT, month-end W2 ZT, PPI W2 UB,
quarter-end W1 ZF 4 each. Selection is unstable: most clocks change cell from year to year.

## Verdict

**CLOCKWF-1 H1 fails.** 2019-2024 Sharpe 0.37 (bar 0.7) and NW t 0.93 (bar 2.0) fail; 4 of 6
years positive and the placebo percentile 95.5 (bar: above 95th) pass. The ex-month-end book is
positive in 2019-2024 (Sharpe 0.32, t 0.79) but near zero in 2013-2018, and is at the placebo's
94th percentile. Reading: the walk-forward machine beats fake calendars by a margin near the 95th
percentile, so public clocks carry some selectable structure, but the book's out-of-sample Sharpe is
about 0.3-0.4, the same ceiling AGG-WF-1 found, concentrated in two years. No post-pass 2025-2026
read is due. Trials: `trials.jsonl` (69 rows; H1, S1 ex month-end and quarter-end, S2 ex month-end
clock only).
