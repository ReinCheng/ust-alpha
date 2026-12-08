# L0 batch 24b: LBASIS-1 on 2021-2022 with a trade-level statistic (pre-registration)

Written 2026-12-08 10:06 New York by Claude. LBASIS-1 H1 (batch 19 B1: unconditional long basis,
front CTD against CF-weighted futures, 10 sessions, FND-2 rule, SOFR financing, desk-v1) has been
positive per trade in 2019, 2020, 2023 and 2024 and negative in 2018 (development and recent screens),
but every registered daily statistic was swamped by a few huge daily marks (cash close against the
15:30 futures mark on stress days) that cancel inside trades. The rule has never been run on
2021-2022. This file fixes, before that run, a trade-level statistic and the bar for spending the
2025+ holdout on it.

## Rule

LBASIS-1 H1 exactly as batch 19 B1 (agent M's rulings R1-R19 and R43 calendar treatment), unchanged.

## Statistic (fixed now)

Weekly entry cohorts: every trade belongs to the ISO week of its entry; a cohort's value is the mean
net bp per trade of its trades (each trade USD 3k DV01). The statistic is the mean over cohorts with
a Newey-West standard error, lag 2 (holds of 10 sessions overlap the next two weeks' cohorts). It is
computed for development 2018-2020 and recent 2023-2024 as reported numbers, and for validation
2021-2022 as the test.

## Test (validation 2021-2022, read once for this rule)

All of: cohort mean > 0 with cohort t >= 1.0; net per trade positive in 2021 and in 2022; gross per
trade >= 3x the round trip; cost stress (desk-v1 doubled, SOFR + 10 bp) net per trade > 0. Also
reported: the same statistic by root, the cohort t on all three windows pooled 2018-2024.

**If it passes:** LBASIS-1 H1 goes to Claude's review as the first basis sleeve candidate, and its one
holdout run on 2025-01-01..latest (cohort t >= 2.0 for `validated`, PROCESS section 4) is planned
and pushed before it is run. **If it fails:** the unconditional long basis is closed with the rest.

Screener: Claude agent M. Run id `claude-r4-20261208`.

## Results

**Validation 2021-2022 fails all four tests: weekly-cohort mean -0.126 bp per trade, cohort t -2.41
(85 cohorts); 2021 -0.06 and 2022 -0.19 bp per trade; negative in every root. LBASIS-1 is rejected and
the long-basis line is closed.** Reported only: development cohort t 1.73, recent 2.53, pooled
2018-2024 1.70 (+0.086 bp per trade, carried by ZT and ZF). The trade is regime-bound: it earned in
2019-2020 and 2023-2024 and lost in 2018 and 2021-2022; the sign of the net-basis change, not the
carry, decided each window.
