# CLOCKWF-1: reconciliation of screens A (b42a) and B (b42b)

Claude audit, 2026-12-09. Read-only on both builds; nothing committed. Both modules are imported
unchanged and one component is swapped at a time by patching functions inside this process
(`recon.py`, loader `_load.py`, numbers `recon_results.json`; the frozen card-faithful build is `clockwf1_frozen.py`, last section; run
`uv run --locked python research/signals/L0/claude/b42_recon/recon.py`, about 75 s with 200
placebos). Every input is cut before 2025-01-01 (both builds' seal guards asserted). Aggregates only:
no price level and no cost parameter. Judged against the card text (SCOUT_BREADTH card 1, "Exact
rule") and the batch file, not against which answer is larger.

## Headline

- **One component explains most of the gap: the Newey-West lag of the training t.** A uses a fixed
  lag of 10 (the harness default for *daily* series); B uses the automatic lag
  floor(4 (n/100)^(2/9)), which is 3-4 for 30-170 training events. The card says only "training NW t".
  Swap only that and the builds trade places: A goes 0.37 -> 0.99, B goes 0.87 -> 0.41. When the lag
  matches, the builds hold the same cell in 133 of 141 clock-years (auto lag) and 154 of 163 (lag 10).
  As built they agree on 83 of 168.
- Two smaller differences: **sizing** (B caps each cell at min(1/sd, 1/concurrency), so cells
  with sd < 1 bp lose equal risk; A gives every cell equal risk with one scale per test year) and **the
  end of W2** (A ends at the close of the T-1 bar, which is the price at T; on NFP days that bar
  sometimes already holds release trades. B ends at the price at T-1).
- **Corrected to the rulings below, the builds agree: 2019-2024 Sharpe 1.03 (A) and 1.04 (B), NW t
  2.75, 6/6 years positive, above all 200 placebos.** Their daily nets correlate 0.996, and they
  hold the same cell in 140 of 141 clock-years. With lag 10 in place of the automatic lag, the same
  corrected builds give 0.46 / 0.46 (t 1.25, 4/6 years). **The H1 verdict depends on a parameter
  the card did not fix** (see ruling 5 and the lag sweep).

## Component by component

| # | component | A vs B | card follows | effect on 2019-2024 Sharpe |
|---|---|---|---|---|
| 1 | Clock list and event dates | Same. Both use all 21 listed clocks (the card says "20") and 972 cells. Event sessions and release minutes match for every clock and year (counts below) | both | none |
| 2a | W1, W4 (mark to mark) | Same. Per-event returns are identical (corr 1.000, max difference 0) | both | none |
| 2b | W2 end, timed clocks | **Different.** A: last close of bars starting T-30..T-1 (the price at T). B: last close of bars starting T-60..T-2 (the price at T-1) | **B** ("to the minute before the event time") | A -> B's end: +0.09 at lag 10 (0.37 -> 0.46), +0.04 at auto lag |
| 2c | W3 start | Same rule (close of the release-minute bar, the price at T+1). If that bar is missing, A falls back to an earlier, pre-release bar and B takes the next bar. Differs by more than 0.25 bp on 2-30 of about 2,830 events per root (UB most) | B (W3 should start after the release) | negligible (inside the 0.01 gap left after correction) |
| 3a | Outrights, DV01 | Same harness marks, GSW DV01 and rolls | both | none |
| 3b | DV01-neutral pairs | A: +1/-1 unit per leg. B: +0.5/-0.5. Per-event returns are proportional (corr 1.000) | both (scale only) | none once sized by 1/sd. Matters only through B's cap |
| 3c | Red pack | Same (positions 5-8, GE then SR3, per-event corr 1.000, same tick-v1 cost). Rarely held by either build | both | none |
| 4a | Cost per cell (training) | Same. Unnetted entry + exit + rolls in the window, desk-v1 / tick-v1, and per-event cost differs by 0 | both | none |
| 4b | Book netting | Both net the same leg at the same minute before cost and charge rolls. B nets per contract code, A per leg with the harness roll rule | both | none measurable (corrected daily corr 0.996) |
| 5a | Training direction and net | Same: sign of the training mean gross, net = sign x gross - cost | both | none |
| 5b | **Training NW lag** | **Different: A uses a fixed lag of 10, B uses the automatic lag (3-4)** | **card silent.** Ruling: automatic lag (see ruling 5) | **the main cause:** A 0.37 -> 0.99, B 0.87 -> 0.41 |
| 5c | Sign agreement of the halves | Same: first floor(n/2) events and the rest, net mean > 0 in both | both | none |
| 6 | Eligibility | Same: n >= 30, t >= 2.5, training = events whose window closed before 1 January Y | both | none |
| 7 | One cell per clock | Same: highest training t | both | only through the t values (5b) |
| 8a | **Weights and cap** | **Different.** A: units = r_Y / sd, with r_Y set each test year by the tightest clock, so every cell has equal risk. B: min(1/sd, 1/conc), which caps 13 of 141 cell-years at 1 unit (mostly pairs and intraday cells with sd < 1 bp), so those cells have less than equal risk | **A** (the only rule that is equal risk *and* within one unit per clock) | B -> A's sizing: 0.87 -> 1.04. A -> B's cap: 0.37 -> 0.46 (lag 10), 0.99 -> 0.86 (auto lag) |
| 8b | Overlapping events of one cell | A skips them (2 events). B scales by concurrency | B (the card scales; it does not skip) | none |
| 9a | Daily book, annualisation | Same: daily mark-to-market on every session, flat sessions count as 0, Sharpe x sqrt(252), years positive by summed net | both | none |
| 9b | Test-year membership | A: year of event date D. B: year of the entry session. Differs only for W1 windows that start in late December | card silent | B -> by D: +0.03 (0.87 -> 0.90) |
| 9c | Book NW t | A: lag 10. B: automatic (about 7 on 1,500 days) | card silent; the harness L0 gate uses lag 10 on daily net | 0.01-0.03 in t |
| 10 | OPS-1 footprint (2024) | A drops any event whose session span touches a buyback day, in every instrument including the pack. B drops futures events that overlap [15:00 mark before the operation, operation close] | B (the `configs/holdouts.toml [ops1]` footprint). A's rule is a stricter superset | A without it: +0.02 (2024 only). B: none |

Clock events (both builds identical), per year 2013-2024: month-end, 15th, PPI, ISM manufacturing
and 30-year auctions 12 each year; quarter-end and refunding 4; FOMC statement 7-8; minutes 8; ECI +
import prices 16; NFP 11-12; CPI 11-12; ISM services 11-12; Conference Board 11-12; 2-year auctions
8-12; 3-year 11-12; 5-year 9-16; 7-year 11-16; 10-year 12-14; 20-year 0 (2013-2019), then 8-13;
TIPS 12-13. Totals 2010-06..2024: 57 (20-year) to 233 (ECI + import).

W2 evidence: on NFP days the mean absolute 1-minute ZN move in the bar that starts at T-1 is about 3x
the move in the bar at T-2 (CPI 1.6x, FOMC 1.5x, ISM 1.0x). On some 2013 NFP days that bar holds
release trades, and A's and B's W2 returns differ by up to 7 bp. NFP W2 cells correlate only
0.61-0.88 between the builds; all other W2 cells have a median correlation of 0.995.

## Rulings (card-faithful)

1. All 21 listed clocks; 972 cells (both builds already).
2. W2 ends at the price one minute before the event (B). W3 starts at the first price after the
   release minute (B's forward rule). W1 and W4 as built.
3. Pairs are DV01-neutral; the leg scale is free because sizing is by 1/sd.
4. Costs as built in both (they are identical).
5. **Training NW lag: automatic, floor(4 (n/100)^(2/9)) (B).** The card does not fix it. Reasons:
   - The statistic is per event, and the events of one cell do not overlap.
   - `ustalpha.eval.desk_cost` is the module the batch file names for costs, and its per-trade t
     (`nw_t`, used in `trade_stats`) uses this lag.
   - The harness's lag 10 is defined for daily net (`screen/verdict.py`, gate 1). At n = 30-50
     events, a lag of 10 spans a quarter to a third of the sample, so the t that picks the cell
     depends on noisy autocorrelation estimates. For example, A's quarter-end t is 6.4-7.3 at lag
     10 and 3.9-4.4 at the automatic lag.

   **Caveat: this ruling was written after both results were known.** It is a fork, and the book
   is sensitive to it (sweep below).
6. Sizing: equal risk 1/sd, with one common scale per test year so that no clock exceeds one USD 3k
   unit (A). Overlapping events are scaled, not skipped.
7. OPS-1: the `holdouts.toml` footprint (B).
8. Book: daily net on every session, Sharpe x sqrt(252). Book NW t at lag 10 (the harness daily
   gate; the automatic lag gives the same answer to within 0.03).

Lag sweep, 2019-2024 book Sharpe (A with its own sizing, B with constant 1/sd and no cap; nothing
else corrected):

| training lag | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 8 | 10 | 12 | auto |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 0.99 | 1.19 | 1.08 | 0.99 | 0.92 | 0.93 | 0.81 | 0.64 | 0.37 | 0.60 | 0.99 |
| B | 1.00 | 1.04 | 0.93 | 0.84 | 0.70 | 0.81 | 0.70 | 0.48 | 0.45 | 0.54 | 0.87 |

Lag 10 is the low point. Every lag from 0 to 6 gives 0.70-1.19; lags 8-12 give 0.37-0.64.

## Corrected books (2019-2024 decision; 2013-2018 information)

| build | Sharpe | NW t (lag 10) | years > 0 | placebo pct (p95) | 2013-2018 Sharpe | ex-month-end 2019-2024 |
|---|---:|---:|---:|---:|---:|---:|
| A corrected (auto lag, W2 to T-1, no skip; own sizing; own OPS rule) | 1.03 | 2.75 | 6/6 | 100 (0.39) | 0.61 | 1.07 |
| B corrected (auto lag, A's sizing) | 1.04 | 2.75 | 6/6 | 100 (0.44) | 0.58 | 1.09 |
| same with training lag 10: A / B | 0.46 / 0.46 | 1.25 / 1.24 | 4/6 / 4/6 | not run | 0.19 / 0.20 | - |
| for reference: B with constant 1/sd (no cap, no per-year scale) | 0.87 | 2.41 | 6/6 | - | 0.59 | - |

Corrected by year (A / B): 2019 1.27 / 1.46, 2020 2.79 / 2.62, 2021 0.85 / 0.83, 2022 0.73 / 0.69,
2023 0.26 / 0.26, 2024 0.52 / 0.78. The 2024 gap is A's broader OPS-1 rule.

## Reading

- The builds do not disagree on data: clock dates, window returns, pair and pack construction and
  costs match. They disagree on two rules the card leaves loose, the training NW lag and how the
  per-clock cap interacts with equal risk, plus one convention for the W2 end.
- Under the card-faithful rulings, H1 passes in both builds (Sharpe about 1.03, t 2.75, 6/6 years,
  above all 200 placebos; ex-month-end positive). With lag 10 it fails in both (0.46, t 1.25).
- The pass depends on the lag fork and on how the cap scales the book each year:
  - The per-year common scale adds about 0.17 over a constant 1/sd scale. The constant scale gives
    0.87 and still passes.
  - 2020 is the best year in every variant.
  - B's caution about month-end exposure through other clocks still applies.
- Recommendation: before any post-pass read, record the lag choice and the sizing rule as explicit
  amendments to the pre-registration, and show the lag sweep beside the verdict.

## Frozen machine (`clockwf1_frozen.py`)

One self-contained, card-faithful build with the rulings above fixed as constants (its `RULINGS`
block):
- training NW t with the automatic lag (primary); a fixed-lag-10 variant is reported only;
- equal-risk sizing with one scale per test year and no per-cell cap;
- W2 ends at the price one minute before the event, and W3 starts after the release minute;
- overlapping events are scaled, not skipped;
- the `holdouts.toml` OPS-1 footprint is excluded;
- the book's NW t uses lag 10, and the placebo uses 200 calendars.

**sha256 `173e9015db42a3adb65595d1cbacb7e1c46c7e6351190dca96f46ef2554693fa`**. The same hash is
recorded in its output.

How it runs:
- **Default:** `uv run --locked python research/signals/L0/claude/b42_recon/clockwf1_frozen.py`
  takes about 35 s with 200 placebos. It covers test years 2013-2024 and reads through 2024-12-31
  through the harness's public readers (sample `recent`), which refuse later dates. It writes
  `clockwf1_frozen_results.json`.
- **Refusal:** any test year after 2024 is refused before anything is read, unless
  `--post-pass-read` is passed.
- **Post-pass read:** with that flag, loading extends to 2026-11-30 and test years 2025-2026 are
  allowed (they are the default). Each test year trains on everything before it, and the OPS-1
  buyback footprint from 2024-05-01 stays excluded. The output goes to a separate file,
  `clockwf1_postpass.json`. Not run.
- **Tests:** `test_clockwf1_frozen.py` (8 tests, synthetic data) checks:
  - windows end before the event, and the minute-bar query uses the right bars;
  - training uses only earlier years;
  - sizing is equal risk within the per-clock cap;
  - the training lags (automatic and 10);
  - years after 2024 are refused without the flag;
  - the seal guard;
  - only the post-pass read extends loading;
  - the written results stay inside the seal.

Reproduction, default run, 2019-2024 full book:

| | Sharpe | NW t (lag 10) | years > 0 | placebo pct (p95) |
|---|---:|---:|---:|---:|
| primary (automatic lag) | 1.04 | 2.75 | 6/6 | 100 (0.44) |
| variant (lag 10) | 0.46 | 1.24 | 4/6 | - |

- The primary run matches "B corrected" above.
- Primary 2013-2018: 0.58 (t 1.59, placebo percentile 94.5).
- Ex-month-end book, 2019-2024: 1.09 (t 2.87).
- Cells held per year: 6-15.
- H1 gates all pass on the primary run.

Seal:
- Every input's latest loaded date is at or before 2024-12-31 (`seal` in the output).
- Market data are cut inside the queries.
- The calendar CSVs, the GSW curve file and the buyback file are parsed whole and cut on load,
  before use. Screens A and B do the same.

Lint: every Python file in this folder passes `ruff format --check` and `ruff check`.
`recon.py` was refactored (annotations, docstrings, split into functions); its
`recon_results.json` is byte-identical before and after.
