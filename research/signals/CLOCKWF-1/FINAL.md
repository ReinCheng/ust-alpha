# CLOCKWF-1 · Final: a walk-forward clock book that held on unseen years

Claude, 2026-12-10. Pre-registration and record: `research/signals/L0/batch_2026-12-09_b42_breadth.md`.

## The rule

Every public clock we hold a calendar for (21: month-end, quarter-end, the 15th, FOMC statements and
minutes, NFP, CPI, PPI, ECI and import prices, ISM manufacturing and services, Conference Board,
each nominal auction tenor, TIPS auctions, the refunding statement) x four windows around the event
(W1 mark D-3 to D-1; W2 mark D-1 to the minute before the event; W3 the minute after to mark D; W4
mark D to D+2) x twelve futures instruments (ZT, ZF, ZN, TN, ZB, UB, five DV01-neutral pairs, the
SR3/ED red pack): 972 cells. Each January a mechanical rule keeps, for each clock, the cell with the
highest training Newey-West t of net per event if that t is at least 2.5 and its sign is the same in
both halves of training (at least 30 events); trades in the sign of the training mean; equal risk
with one scale a year; nets same-instrument orders; desk-v1 at USD 3k DV01 (tick-v1 for the pack).

## Evidence

| years | what the machine had seen | Sharpe | NW t | notes |
|---|---|---|---|---|
| 2013-2018 | earlier years only | 0.58 | 1.59 | 5 of 6 years positive; placebo pct 94.5 |
| 2019-2024 | earlier years only | 1.04 | 2.75 | 6 of 6 years positive; above all 200 fake calendars (p95 0.44) |
| **2025-2026** | **nothing (frozen, read once)** | **1.25** | **1.76** | 2025 1.59, 2026 0.79; 1.20 without the month-end cells |

- The two first builds disagreed (0.37 vs 0.87) because the card did not fix the training lag; an
  audit found identical inputs and three differing rulings; with card-faithful rulings both give
  1.04 (Amendment 1, a disclosed fork, decided before the 2025-2026 read). The lag-10 variant gives
  0.46 on 2019-2024 and 1.30 on 2025-2026.
- Changes that did not help (batches 44, 47): a menu three times wider (0.81-0.85), volatility sizing
  (0.99), an ensemble of 21 settings (0.82), minute windows (0.30). The frozen machine is near the
  top of its family, which also means its 2019-2024 number carries some selection.
- Capacity (`research/book/clockwf1_capacity/REPORT.md`, desk-v1): about USD 280 a day at USD 3k DV01
  a cell and USD 1,600 at 20k in 2019-2024 (USD 110 and 630 in 2025-2026); 0.73 bp gross an event
  against an event sd of 6.2 bp: noise-bound, not cost-bound.
- Holdout ledger: t 1.76 is the largest decision-holdout t so far, above the about 1.49 expected from
  nine pure-noise holdouts, below the 2.0 bar for `validated`.

## Red-team audit (2026-12-10, `review_redteam/REVIEW.md`): no blocker, four majors

No look-ahead in prices or training, no test-year data in selection or sign, no cost-accounting
error; the frozen script reproduces 1.0405 and 1.2527 exactly. Majors and their effect:
1. **Data holes in 2020** (no 15:00 marks on 2020-02-27, 02-28 and 06-30): seven held 2020 events are
   dated with hindsight; dropping them gives 2019-2024 Sharpe 0.91 (t 2.43). No holes in 2025-2026.
2. **"Ex-month-end" was not clean**: ISM manufacturing W1 ends at the month-end mark and late-month
   auction cells overlap the last three sessions; with every overlapping event removed, 2019-2024 is
   0.80 (t 2.18) but 2025-2026 rises to 1.60, so the unseen years are not month-end driven.
3. **2019-2024 is not a clean test**: every post-hoc ruling moved it upward (range 0.37-1.04), and the
   menu was built by people who had studied those years. Only 2025-2026 is clean.
4. **Release-minute fills**: with half a tick of extra slippage on orders at T-1 and T+1, 0.92
   (2019-2024) and 1.16 (2025-2026); with one tick, 0.79 and 1.06.

Honest reading: on the clean years the book earns about 1.1-1.6 depending on slippage and the
month-end overlap; on the design-influenced years about 0.8-1.0.

## Calendar repair (batch 55, 2026-12-10): 2019-2024 is 0.86 on correct calendars

A forensic audit (`research/ideas/round55_2026-12-10/SCOUT_AUDIT.md`) found calendar defects beyond the
red team's 2020 holes: four vendor-hole days (2014-10-03, 2020-02-27, 02-28, 06-30) on which the
machine re-dated events onto neighbouring sessions; auction tenors taken from `original_security_term`,
so new 2-, 3- and 5-year issues that are formally reopenings were filed as 7- or 10-year auctions,
plus three USD 25m test auctions; Conference Board December dates and ISM January dates set by a
rule that the publishers did not follow (verified dates: `configs/events/rule_release_fixes.csv`).
CLOCKWF-1R (`research/signals/L0/batch_2026-12-10_b55_repair.md`) re-ran the frozen machine with all
three repaired; two independent builds agree to four decimals and on every held cell.

| years | frozen | repaired | placebo pct (repaired) |
|---|---|---|---|
| 2013-2018 | 0.58 | 0.42 (t 1.14) | 92.0 |
| 2019-2024 | 1.04 | **0.86** (t 2.23) | 99.5 |
| 2025-2026 (already read; record only) | 1.25 | 1.20 (t 1.64) | - |

Alone, the holes give 0.76, the tenor fix 0.95 and the release fix 1.07 on 2019-2024; 20 of 252
(year, clock) selections change. By the pre-registered rule (replace the headline only below 0.70 or
a placebo percentile below 95) the headline and status stand, but **0.86 is the honest
design-period figure** and BOOK-3 trades the repaired calendars and tenor rule from 2027-01-04.

## Status

stage closed · verdict watch (holdout t 1.76 < 2.0) · use forward watch (BOOK-3 from 2027-01-04) ·
cost ID desk-v1.
