# L0 batch 47, screen Q (Claude, `claude-r1-20261210`): CLOCKVOL-1 and CLOCKENS-1

Pre-registration: `research/signals/L0/batch_2026-12-10_b47_clockplus.md` (cards CLOCKVOL-1 and
CLOCKENS-1). Machine: the frozen CLOCKWF-1 script `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`
(sha256 `8a0b623d...`, rulings in its `RECON.md`), imported unchanged; `run_b47q.py` checks its
hash before use and aborts on a mismatch. Written independently of screen P. Costs desk-v1
(Treasury legs) and tick-v1 (red pack) at USD 3k DV01 per order; no cost parameter and no price
level is written.

## Rulings (written before any CLOCKVOL-1 or CLOCKENS-1 number was computed)

Common
- C1 Machine. Inputs, calendars, cells, walk-forward selection, sizing, netting, costs and the
  OPS-1 footprint are the frozen script's own functions (`make_config`, `load_inputs`,
  `build_cells`, `select_year`, `ledger`, `period_stats`). Only the two changes the cards name are
  made, in this file.
- C2 Reproduction gate. CLOCKWF-1 (automatic training lag, t >= 2.5) is rerun first; if its full
  book's Sharpe differs from the frozen record (2019-2024 1.0405, 2013-2018 0.5792) by more than
  0.0005 the run aborts before either card is computed.
- C3 Seal. Test years 2013-2024 only, through the frozen `make_config` (post_pass=False): a test
  year after 2024 is refused before anything is read, and loading ends 2024-12-31 (the frozen
  readers and `guard`). There is no post-pass flag in this script. `results.json` records each
  input's latest loaded date.
- C4 Pass rule (batch file). Book = the full book (all 21 clocks). Pass when 2019-2024 Sharpe >=
  CLOCKWF-1 + 0.15, 2013-2018 Sharpe >= CLOCKWF-1 + 0.10 and NW t (lag 10, the frozen book
  convention) >= 2.5 on 2019-2024. CLOCKWF-1's values are this run's reproduced, unrounded values
  (they equal the frozen record to 4 decimals). "Both builds agree" is judged at intake against
  screen P, not here. Years positive = years with summed daily net > 0.
- C5 Not run: the placebo (not in these cards' pass rule). The ex-month-end book is reported as
  information only.

CLOCKVOL-1
- V1 "Daily 15:00-to-15:00 net change" = the instrument's mark-to-mark long P&L per USD 3k DV01
  unit (the frozen `Base.r`, the harness `long_ret_bp`; GSW DV01 at the previous mark, inside one
  contract across rolls); the same series the W1 and W4 windows earn. Pairs: 0.5 x leg 1 - 0.5 x
  leg 2 on the same session. Red pack: the pack's own settlement change. "Net" is read as net
  change (price change), not net of cost.
- V2 Known at entry. Mark entries (W1, W2, W4; untimed W2): the window ends with the change into
  the entry mark (session a, inclusive; that change is fixed by the entry price itself). W3 (entry
  one minute after the release on D, before D's mark): the window ends at session D-1.
- V3 v_t = sd (ddof 1) of the last 63 master sessions ending at that session; sessions without a
  valid mark on every leg (or a NaN change) are skipped inside the 63; at least 42 valid changes
  are required, else v_t is undefined.
- V4 v_ref = median of v_t over the cell's training events for the test year (the selection's own
  training set: valid events whose exit session is before 1 January Y), finite v_t only.
- V5 Factor = min(v_ref / v_t, 2) per traded event (no floor); 1 when v_t or v_ref is undefined
  (counted). It multiplies the frozen weight r_Y / sd; cells held, signs, r_Y and sd are unchanged
  (the same cells as CLOCKWF-1 each year, checked). The card's 2x cap replaces the frozen
  one-unit-per-clock bound for this card: a clock may hold up to 2 units.
- V6 Costs at the scaled size: the frozen ledger, which nets orders of one contract at one minute
  before cost.

CLOCKENS-1
- E1 21 machines = training NW lag in {0, 2, 4, auto, 6, 8, 10} x training t threshold in {2.0,
  2.5, 3.0}. Fixed lags use `verdict.newey_west_t` (the frozen `nw_t`), auto = `desk_cost.nw_t`.
  The threshold replaces only the frozen T_MIN = 2.5 (set for the call and restored); n >= 30,
  the halves rule, one cell per clock by highest training t, and per-year equal-risk sizing stay
  frozen, per machine.
- E2 Book = equal-weight average: every machine's legs at its own frozen size / 21, concatenated,
  one ledger, so orders of the same contract at the same minute net across machines before cost.
  A machine with no cell in a year contributes zero but still counts in the 1/21.
- E3 Each machine's standalone book is reported as information; machine (auto, 2.5) must equal
  CLOCKWF-1.

Trials: `trials.jsonl`, ids `CLOCKVOL-1/H1/b47q` and `CLOCKENS-1/H1/b47q`, samples development
(2013-2018) and validation (2019-2024), cost id `desk-v1+tick-v1`.

## Seal

Test years 2013-2024; every input's latest loaded date is on or before 2024-12-31 (`seal` in
`results.json`; latest 2024-12-31). A request for any test year after 2024 is refused by the
frozen `make_config` before any read (tested). 3,640 sessions, 972 cells.

## Results (full book, daily net, Sharpe x sqrt(252), NW t lag 10)

| book | 2013-2018 Sharpe | NW t | years > 0 | 2019-2024 Sharpe | NW t | years > 0 | batch rule |
|---|---:|---:|---:|---:|---:|---:|---|
| CLOCKWF-1 (reproduced) | 0.579 | 1.59 | 5/6 | 1.040 | 2.75 | 6/6 | reference |
| CLOCKVOL-1 | 0.700 | 1.94 | 5/6 | 0.989 | 2.36 | 6/6 | **fail** |
| CLOCKENS-1 | 0.513 | 1.38 | 4/6 | 0.821 | 2.21 | 5/6 | **fail** |

Thresholds (C4): 2019-2024 Sharpe >= 1.1905, 2013-2018 Sharpe >= 0.6792, 2019-2024 NW t >= 2.5.

- CLOCKWF-1 reproduces the frozen record exactly (1.0405 / 0.5792, t 2.75).
- CLOCKVOL-1: change in Sharpe -0.05 on 2019-2024 (fails +0.15 and t 2.5) and +0.12 on 2013-2018
  (meets +0.10). It fails the batch rule. Daily correlation with CLOCKWF-1 0.86 (2019-2024).
  Factor over 1,606 traded events: mean 0.97, median 0.92, 10th-90th percentile 0.47-1.62,
  4.9% at the 2x cap, none undefined. Ex-month-end book (information): 0.61 / 1.11 against
  CLOCKWF-1's 0.45 / 1.09. Summed net by year is lower than CLOCKWF-1's in 2019, 2021 and
  2022 and higher in 4 of the 6 years 2013-2018.
- CLOCKENS-1: change in Sharpe -0.22 on 2019-2024 and -0.07 on 2013-2018; fails every gate. Daily
  correlation with CLOCKWF-1 0.96. The netted ensemble's cost is 0.96 of the average standalone
  machine's cost; on average 29 distinct cells are held per year across the 21 machines. The
  ensemble averages in the lag 8 and lag 10 machines (2019-2024 Sharpe 0.21-0.47), which pull it
  below the lag 0-6 machines (0.72-1.04).

Standalone machines (information, E3), Sharpe 2013-2018 / 2019-2024:

| lag \ t | 2.0 | 2.5 | 3.0 |
|---|---|---|---|
| 0 | 0.35 / 1.00 | 0.48 / 0.97 | 0.35 / 0.90 |
| 2 | 0.55 / 0.98 | 0.63 / 1.00 | 0.44 / 0.74 |
| 4 | 0.54 / 0.86 | 0.42 / 0.81 | 0.39 / 0.77 |
| auto | 0.55 / 1.00 | 0.58 / 1.04 | 0.42 / 0.78 |
| 6 | 0.57 / 0.84 | 0.55 / 0.82 | 0.53 / 0.72 |
| 8 | 0.40 / 0.46 | 0.29 / 0.44 | 0.27 / 0.23 |
| 10 | 0.28 / 0.40 | 0.20 / 0.46 | -0.06 / 0.21 |

No machine of the grid beats CLOCKWF-1's 2019-2024 Sharpe; the frozen (auto, 2.5) choice is the
grid's best on 2019-2024. The lag fork documented in `RECON.md` shows again: lags 8-10 are much
weaker.

## Verdict

Neither card passes the batch rule. CLOCKVOL-1 improves only 2013-2018; CLOCKENS-1 is worse in
both periods. CLOCKWF-1 stays as frozen. Agreement with screen P is judged at intake.

## Files

`run_b47q.py` (screen), `test_run_b47q.py` (15 tests: hash check, leg builder, volatility only
from changes known at entry, v_ref from training only, cap, every ensemble machine trains on
earlier years only, threshold restore, seal refusal, written-output seal), `results.json`,
`trials.jsonl` (26 rows).
