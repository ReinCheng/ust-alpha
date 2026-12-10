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
