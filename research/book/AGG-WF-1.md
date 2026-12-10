# AGG-WF-1 · A walk-forward aggregator over every recorded sleeve (pre-registration)

Claude, 2026-12-09, before any walk-forward statistic was computed. The owner asked how high an
aggregated signal can go on the data we hold, and to keep iterating. AGGREGATOR_2026-12-08 showed
that books **hand-picked** on development and validation score 3.3-3.6 in sample and 0.35-0.46 on the
spent holdouts. This study asks whether a **mechanical** rule that picks and weights sleeves using only
past data does better.

## Data

`data/book/v1/daily_streams.parquet` (local, built by `scripts/build_book_ledger.py`): 53 sleeves,
net bp per session per USD 3k DV01 unit at desk-v1, each sleeve only on the sessions its study
covered. Coverage: about 50 sleeves 2010-2022, 14-18 in 2023-2024. Sessions with no row for a sleeve
are "not available" (the sleeve is out of the book that year), not zero.

## Walk-forward

For each year Y = 2013 .. 2024: training = every session before 1 January Y. A sleeve is eligible
in Y if it has at least 500 training sessions and a row in Y. Weights are fixed for the whole year.
The out-of-sample stream is the concatenation of each year's book P&L (bp per session per unit of
total allocation; weights sum to one in risk units).

Four rules, fixed now (W1 decides):

| rule | selection on training data | weights |
|---|---|---|
| **W1** | Newey-West t (10 lags) of the daily net >= 1.0; one sleeve per family (ID before the first space: `FOMC-1 H1` and `FOMC-1 H1-ZT` are one family), the family's highest training t | equal risk: 1 / training sd, normalised |
| W2 | none: every eligible sleeve | equal risk |
| W3 | as W1 | proportional to shrunk Sharpe t / (t + 2) x Sharpe, divided by training sd; no sleeve above 20% of risk when 5 or more are in |
| W4 | as W1 with t >= 2.0 | equal risk |

## Report

Annualised Sharpe (sqrt 252), mean, Newey-West t, worst day, number of sleeves, by year and for
2013-2018, 2019-2022, 2023-2024 and 2013-2024; the sleeves W1 holds each year.

## Reading

- Informational. The sleeve rules themselves were designed after seeing 2010-2022 (their
  development and validation windows), so walk-forward weighting removes the **selection among
  sleeves**, not the selection inside each rule; 2013-2022 is still optimistic. 2023-2024 is the
  cleanest part but holds only the sleeves whose studies covered it.
- If W1's 2019-2024 Sharpe is at least 1.5 with a positive 2023-2024, W1 becomes the book's proposal
  for a forward ledger. Otherwise the result fixes the aggregator's ceiling on today's sleeves, and
  the search goes back to finding sleeves.

Code: `scripts/agg_wf1.py`; output `research/book/agg_wf1_results.json` (aggregates only).

## Results (Claude, 2026-12-09)

Annualised Sharpe (Newey-West t), out-of-sample stream of the walk-forward:

| rule | 2013-2018 | 2019-2022 | 2023-2024 | 2013-2024 |
|---|---|---|---|---|
| W1 | 2.3 (5.54) | 2.29 (4.15) | 1.66 (2.47) | 2.09 (7.07) |
| W2 | 1.46 (3.57) | 1.81 (3.69) | 1.16 (1.78) | 1.5 (5.29) |
| W3 | 2.25 (5.72) | 2.91 (4.75) | 1.72 (2.56) | 2.34 (7.67) |
| W4 | 2.15 (5.6) | 2.33 (3.86) | 1.45 (2.14) | 2.04 (6.94) |

W1 holds 20-23 sleeves a year in 2019-2022 and 9-11 in 2023-2024 (`agg_wf1_results.json`).

**Literal reading.** W1's 2019-2024 Sharpe is above 1.5 and 2023-2024 is positive, so by the rule
above W1 becomes a proposal for a forward ledger.

**Diagnostic added after the run (not registered): 2025-2026.** The streams of nine sleeves continue
through 2026-11 (their one-time holdouts, already spent and read). Extending the same walk-forward:

| rule | 2025-2026 | 2023-2026 | 2013-2026 |
|---|---|---|---|
| W1 | -1.80 (-2.15) | 0.29 (0.54) | 1.56 (5.41) |
| W2 | -1.42 (-1.71) | -0.14 (-0.26) | 0.96 (3.43) |
| W3 | -1.19 (-1.34) | 0.44 (0.78) | 1.84 (6.20) |
| W4 | -1.51 (-1.69) | 0.32 (0.58) | 1.64 (6.94) |

Per sleeve (Sharpe by year on the spent holdouts): the settlement-momentum family worked in
2023-2024 and broke in 2025-2026 (SEAS-1 H1 3.26, 2.30, -0.78, -1.94; SEAS-1b 1.06, 0.96, -2.97,
-4.10; SEAS-1c 1.80, 1.72, 0.94, -1.67); FOMC-1 faded (1.40, 1.03, 0.10, -1.43); EOM-1 held best
(0.04, 0.87, 1.39, -0.45; ZF 0.09, 0.69, 1.49, 0.08).

**What it means.**
- 2013-2022 Sharpes of 2-3 are not out of sample: the sleeve rules were designed on those years.
  Walk-forward weighting removes the selection among sleeves, not the selection inside each rule.
- On data no rule had seen (2023-2026, nine frozen sleeves), the walk-forward book earns about 0.3
  (W1) to 0.4 (W3): the same ceiling as the hand-picked books (0.35-0.46). The aggregator works; the
  sleeves underneath are weak and several decayed in 2025-2026.
- W1 goes to the forward ledgers as registered (it overlaps BOOK-2), with this warning attached.
  Reaching Sharpe 2-3 needs sleeves that hold out of sample, not a better combiner.
