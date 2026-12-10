# OTRPRE-1R, build C (from b33c)

Run id `claude-r0-20261210`; trial ids `OTRPRE-1R/old/C`, `OTRPRE-1R/fixed/C`; code `run_b55c.py` (sha256 `6485064c…`). REPORT written by Claude from the build agent's final message.

## Change

One switch in the frozen `b33c/run_b33c.py` on what counts as a new issue (`new_issues(auctions, otr)`):
- `old`: the frozen rule, `events.new_coupon_issues`.
- `fixed`: also counts nominal reopenings whose `security_term` matches `^k-Year$` (k = 2, 3, 5, 7, 10), filed under tenor k; drops `offering_amt_usd` < USD 1bn.

In C's code the table (`ctx.issues`) feeds R12 (events and P) and R8 (on-the-runs kept out of hedge brackets). Only OTRPRE-1 H1 runs (registered maturity bracket, desk-v1 + SOMA fee; EOM-1 proxy zeroed as in the PRESAMPLE wrapper). Nothing after 2024-12-31 read; no cost figure printed.

## Step 0: reproduction with `old`

C's recorded pre-sample figures reproduce exactly: 126 trades, 100 dates, net +0.361232 bp, clustered t 3.502, CR1 t 4.393, **floored daily t 2.154620**, 2x cost +0.301, delay +0.392, 1,626 sessions, identical skip counts. The `old` arm on 2018-2024 matches batch 33 exactly.

## Events added and P changed by `fixed`

Added new issues, pre-sample: 2-year 2015-05-26, 2015-08-25, 2015-09-22, 2015-11-04, 2016-02-23, 2017-04-25, 2017-10-24; 5-year 2013-08-28, 2013-09-25, 2017-11-27, 2017-12-27. Added 2018-2024: 2-year 2019-03-26, 2019-04-23; 5-year 2019-03-27, 2019-05-28, 2022-01-25; 3-year 2019-11-05.
P changed: pre-sample 5y 2013-10-29; 2y 2015-06-23, 2015-11-23, 2016-03-28, 2017-05-23, 2017-11-27; 2018-2024 5y 2018-01-24, 2019-04-24, 2019-06-26, 2022-02-23; 2y 2019-05-28; 3y 2019-12-09. Removed: none.
The USD 1bn filter has no effect here (the test auctions carry "9-Year 11-Month"/"19-Year 11-Month" terms). Pre-sample trades 126 -> 133 (10 only in `fixed`, 3 only in `old`).

## Results (H1, net = desk-v1 + SOMA fee)

| window | arm | trades (dates) | net bp/event | clustered t | CR1 t | floored daily t | years > 0 | 2x cost | delay (per trade) |
|---|---|---|---|---|---|---|---|---|---|
| pre-sample 2011-07..2017-12 | old | 126 (100) | +0.361 | 3.50 | 4.39 | 2.15 | 5/7 | +0.301 | +0.392 |
| pre-sample 2011-07..2017-12 | **fixed** | **133 (104)** | **+0.332** | **3.34** | **4.43** | **2.14** | **5/7** | **+0.272** | **+0.420** |
| dev 2018-20 | old | 74 (53) | +0.418 | 3.37 | 3.44 | 1.15 | 3/3 | +0.359 | +0.364 |
| dev 2018-20 | fixed | 79 (53) | +0.391 | 3.30 | 3.73 | 1.22 | 3/3 | +0.332 | +0.372 |
| val 2021-22 | old | 39 (32) | +0.259 | 1.18 | 0.41 | 0.14 | 2/2 | +0.198 | +0.215 |
| val 2021-22 | fixed | 38 (32) | +0.282 | 1.29 | 0.51 | 0.17 | 2/2 | +0.222 | +0.247 |
| recent 2023-24 | old / fixed | 32 (26) | +0.263 | 1.53 | 1.43 | 0.28 | 2/2 | +0.202 | +0.338 |

Pre-sample `fixed` by year: 2011 -0.484, 2012 -0.060, 2013 +0.463, 2014 +0.252, 2015 +0.591, 2016 +0.316, 2017 +0.560.

## Decision (build C)

Repaired pre-sample: floored t 2.14 >= 2.0, net > 0, > 0 at 2x cost and with delay: build C passes its half. The card needs both builds; build D decides. The fix barely moved C (2.15 -> 2.14).

## Caveats

R8 also changes in C's wiring; delay is per trade (frozen statistic); the 2017-12-27 reopening changes P for the 2018-01-24 event; 2018-24 differences come from 1-9 trades and decide nothing. Checks: ruff clean, pytest 4/4.
