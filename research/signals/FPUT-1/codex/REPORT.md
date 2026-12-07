# FPUT-1 round 1

**Round 1 verdict is reject.** The development gate returned reject and the validation gate returned pass.

### Pre-mortem

The pre-registration puts the minimum detectable effect near 14 yield bp per trade.
The two-year yield had limited room to fall from 2011 to 2015, which weakens the development test.
The mechanism predicts losses when inflation constrains easing during an equity drawdown.
The registered 2022 and 2023 check belongs to the holdout. Conditional duration returns alone
cannot identify expectation errors, their counterparty, or the contribution of term premia.
[Pre-registration](../README.md)

### Implementation

- ES marks are from the latest same-session bar starting from 14:00 through 14:59 New York.
  The decision is stamped 15:00. The last 20 ES-session returns need 18 observations.
  An ES front change leaves a missing return. The prior 252 ES sessions need 200 observations
  of the 20-session sum, and the normalization uses the sample standard deviation. Both
  rolling windows can start once their minimum valid counts are met.
- The execution clock follows the README's 15:00 **bar start**. Its close becomes available at
  15:01. When the bar is missing, the first print through the 15:03 bar supplies the Treasury
  mark. This preserves entry latency. Sessions without a mark at that clock are skipped on the
  ZT Treasury calendar. This adapts PROCESS's earlier-bar fallback and applies one common
  60-session clock to ZT, ZF, and SR3. A position is still open at the ES decision on its exit day.
  After the cutoff prevents a scheduled exit, the position stays flat and every later eligible
  breach with the same issue is counted.
- The README specifies a long position and writes yield change using a price return. I read
  that price term as a price decline, so a segment earns
  `10^4 * (exit price - entry price) / (entry price * D)` yield bp. Daily marks use the segment
  denominator and reconcile to the segment total. ZT uses the registered 1.9-year proxy. ZF
  uses the repository's fixed 4.1-year proxy.
  [Repository duration convention](../../../../src/ustalpha/studies/roll2.py)
- A front switch leaves only the old contract's prior marked close and the new contract's
  switch-day close in the extract. The roll decision and both orders stay on the switch day.
  The old order uses its prior mark as a stale price proxy, so its unobserved move into the
  switch contributes zero. An entry on a switch day uses the new front. A scheduled exit on
  a switch day uses the old position's stale mark for its single closing order. Same-clock
  roll execution remains unverified. [Extract schema](../../../../scripts/l0_extract.py)
- ZT and ZF use desk-v1 at USD 3,000 DV01 per order. Entry, exit and roll orders are debited
  on their order dates. The daily NW series uses Bartlett weights and lag 20 on net bp.
  Flat sessions are zero. The full life of a trade follows its trigger cohort,
  so the development tape can extend into validation while the
  validation tape treats those days as flat. Simple t uses the sample standard deviation
  across nonoverlapping trades. Hit rate is the share with positive net P&L.
- FOMC attribution uses scheduled statement dates and the union of the registered
  15:00 T-2 through 15:00 T+1 intervals on the Treasury calendar. The attribution splits the
  daily change at the 14:59 bar close when a boundary falls between two marks. A missing
  boundary print uses the prior observed price. The two attribution columns sum to gross P&L.
  [Federal Reserve calendar](https://www.federalreserve.gov/monetarypolicy/fomchistorical2021.htm)
- Benchmark (b) starts at every marked ZT session with room for a 60-session exit, whether
  or not ES can trigger that day. It uses the same roll and cost conventions. Its overlapping
  returns are summarized by means.
- The SR3 strip starts flat in June 2018. It takes ranks 3 through 6 of the unexpired quarterly
  contracts by scheduled expiry, with one-quarter of the DV01 in each leg. IMM Wednesday
  changes the ranks, leaving the shared legs in place. SR3 prices are IMM index points.
  The 15:00 bar close is preferred, with the last print since 14:00 used as a price proxy
  when the exact bar is absent. Missing intermediate marks carry forward within a leg;
  missing order marks leave the scheduled trade unpriced without rescheduling later signals.
  SR3 uses public tick-v1 under PROCESS §3. Sparse prints weaken its execution and attribution
  evidence. [CME SR3 launch specification](https://www.cmegroup.com/market-regulation/rule-filings/2018/04/18-069_1.pdf)
- SR3 exposure uses principal components of ZT and ZF yield changes, estimated on the prior
  252 Treasury sessions with at least 200 paired same-contract returns. Level points toward
  higher yields and slope toward a higher five-year yield. The descriptive regression uses
  both scores and an intercept on priced active days. Residual P&L removes the estimated
  level contribution where the score is available.
- The Treasury execution checks use the 15:01 entry bar and the public tick-v1 cost stress.
  The later-entry sample can lose trades if that exact bar is absent. This extract has
  no bid-offer or depth data for assessing executable size. The tick stress prices each
  leg using its segment's entry DV01 proxy and the historical outright tick.
  [CME ZT tick change](https://www.cmegroup.com/notices/ser/2019/01/SER-8171.pdf)
  [CME ZF tick change](https://www.cmegroup.com/tools-information/lookups/advisories/market-data/Q2008-024.html)

### Impulse response

![ZT gross path by trigger year regime](impulse.png)

Paths are rebased at entry. The bands are pointwise 95% trade-level t intervals.
They are descriptive because the pre-entry and post-exit portions can overlap.
The late sample ends at the extract boundary, so the event count can vary by offset.

### Gate statistics and secondaries

P&L columns are mean yield bp per trade. The development gate requires positive net mean and simple t of at least 1. Validation requires positive net mean.

| Rule | Window | Trades | Gross bp | Gross t | Net bp | Simple net t | Daily NW t | Hit rate | Net bp without best | FOMC gross bp | Outside gross bp |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZT | development | 12 | 4.811902 | 0.843953 | 4.743132 | 0.831935 | 0.845254 | 0.416667 | 1.953329 | 0.754253 | 4.057648 |
| ZT | validation | 5 | 9.393780 | 0.513631 | 9.322020 | 0.509708 | 0.662567 | 0.600000 | -2.888939 | 8.637731 | 0.756049 |
| ZF | development | 12 | 9.500071 | 0.925688 | 9.424056 | 0.918303 | 0.929834 | 0.583333 | 2.955407 | 2.403684 | 7.096387 |
| ZF | validation | 5 | 16.742410 | 0.838598 | 16.663090 | 0.834625 | 1.112689 | 0.600000 | 5.380695 | 10.228272 | 6.514138 |
| SR3 | development | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| SR3 | validation | 1 | 106.750000 | n/a | 106.000000 | n/a | 1.216348 | 1.000000 | n/a | 2.125000 | 104.625000 |

### Overlapping benchmark (b)

| Window | Trades | Gross bp per trade | Net bp per trade | Unpriced |
|---|---:|---:|---:|---:|
| development | 1893 | 4.498079 | 4.428271 | 0 |
| validation | 939 | 4.731458 | 4.661646 | 0 |

### Coverage and position accounting

The extract supplies 2883 ES trigger marks and 2892 ZT sessions, including 6 with later prints. The calendar contributes 92 scheduled statements.

Proxy orders here count delayed Treasury bars and prior-print SR3 fills. The stale old-leg Treasury marks are accounted for under rolls. The SR3 development window predates the contract's registered start.

| Rule | Window | Daily sessions | Daily through | Open-position breaches | After-cutoff drops | No entry session | Unpriced | Rolls | Exit on switch | Proxy orders |
|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| ZT | development | 1893 | 2017-12-29 | 114 | 0 | 0 | 0 | 11 | 0 | 0 |
| ZT | validation | 999 | 2021-12-31 | 106 | 0 | 0 | 0 | 5 | 0 | 1 |
| ZF | development | 1893 | 2017-12-29 | 114 | 0 | 0 | 0 | 11 | 0 | 0 |
| ZF | validation | 999 | 2021-12-31 | 106 | 0 | 0 | 0 | 5 | 0 | 0 |
| SR3 | development | 0 | n/a | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| SR3 | validation | 895 | 2021-12-31 | 74 | 0 | 0 | 3 | 1 | 0 | 4 |

- SR3, 2018-10-11 entry. opening or roll leg on 2018-12-19 has no mark.
- SR3, 2019-05-29 entry. closing or roll leg on 2019-08-22 has no mark.
- SR3, 2021-09-28 entry. opening or roll leg on 2021-09-28 has no mark.

### Execution sensitivity

| Rule | Window | Trades | Net bp | Matched base net bp |
|---|---|---:|---:|---:|
| ZT, later entry | development | 11 | 2.892994 | 2.859079 |
| ZT, tick-v1 | development | 12 | 3.978343 | 4.743132 |
| ZT, later entry | validation | 5 | 9.477069 | 9.322020 |
| ZT, tick-v1 | validation | 5 | 8.733401 | 9.322020 |
| ZF, later entry | development | 12 | 9.422091 | 9.424056 |
| ZF, tick-v1 | development | 12 | 9.101290 | 9.424056 |
| ZF, later entry | validation | 5 | 16.698042 | 16.663090 |
| ZF, tick-v1 | validation | 5 | 16.314029 | 16.663090 |

### Regimes and concentration

| Rule | Trigger years | Trades | Mean net bp |
|---|---|---:|---:|
| ZT | 2010-2015 | 10 | 5.273241 |
| ZT | 2016-2018 | 4 | 4.091999 |
| ZT | 2019-2021 | 3 | 11.475758 |
| ZF | 2010-2015 | 10 | 8.644408 |
| ZF | 2016-2018 | 4 | 12.452099 |
| ZF | 2019-2021 | 3 | 20.050547 |
| SR3 | 2010-2015 | 0 | n/a |
| SR3 | 2016-2018 | 0 | n/a |
| SR3 | 2019-2021 | 1 | 106.000000 |

Shares use positive net contributions as the denominator. Removing the best 1% rounds the count of removed trades up.

| Rule | Window | Best day share | Best trade share | Net bp without best 1% | Net bp leaving out each trigger year |
|---|---|---:|---:|---:|---|
| ZT | development | 0.020366 | 0.298952 | 1.953329 | 2011 (3.512124), 2012 (5.851726), 2013 (6.030143), 2014 (2.404529), 2015 (5.135226), 2016 (1.953329), 2017 (8.014852) |
| ZT | validation | 0.044305 | 0.526071 | -2.888939 | 2018 (11.475758), 2019 (7.407487), 2020 (-2.888939), 2021 (21.832210) |
| ZF | development | 0.014112 | 0.371137 | 2.955407 | 2011 (0.541788), 2012 (11.885889), 2013 (14.141322), 2014 (7.902808), 2015 (12.068166), 2016 (5.088346), 2017 (13.050995) |
| ZF | validation | 0.031461 | 0.425710 | 5.380695 | 2018 (20.050547), 2019 (11.795960), 2020 (5.380695), 2021 (30.272021) |
| SR3 | development | n/a | n/a | n/a | n/a |
| SR3 | validation | 0.209091 | 1.000000 | n/a | 2020 (n/a) |

### SR3 level and slope exposure

| Window | Matched days | Level beta | Slope beta | Residual net bp | Residual simple t | Residual NW t |
|---|---:|---:|---:|---:|---:|---:|
| development | 0 | n/a | n/a | n/a | n/a | n/a |
| validation | 60 | -0.439821 | 0.572141 | 65.844540 | n/a | 1.132225 |

SR3 exposure is descriptive for the priced subset. The extract contains two Treasury tenors, so these principal components describe the front end of the curve.

### Triggers

The table shows breaches evaluated while flat. The complete breach tape is in `results.json`. Scheduled exits are on the common Treasury session calendar.

| Schedule | Window | Trigger session | z | Status | Scheduled exit |
|---|---|---|---:|---|---|
| ZT and ZF | development | 2011-05-27 | -1.531354 | scheduled | 2011-08-23 |
| ZT and ZF | development | 2011-08-24 | -2.608878 | scheduled | 2011-11-17 |
| ZT and ZF | development | 2011-11-28 | -1.616641 | scheduled | 2012-02-24 |
| ZT and ZF | development | 2012-06-01 | -1.552524 | scheduled | 2012-08-27 |
| ZT and ZF | development | 2012-11-07 | -1.600199 | scheduled | 2013-02-07 |
| ZT and ZF | development | 2013-06-17 | -1.648017 | scheduled | 2013-09-11 |
| ZT and ZF | development | 2014-01-27 | -1.883607 | scheduled | 2014-04-23 |
| ZT and ZF | development | 2014-08-01 | -1.545729 | scheduled | 2014-10-28 |
| ZT and ZF | development | 2015-01-28 | -1.584425 | scheduled | 2015-04-24 |
| ZT and ZF | development | 2015-08-21 | -1.876791 | scheduled | 2015-11-16 |
| ZT and ZF | development | 2016-01-06 | -1.722461 | scheduled | 2016-04-04 |
| ZT and ZF | development | 2017-08-21 | -1.508107 | scheduled | 2017-11-14 |
| ZT and ZF | validation | 2018-02-05 | -2.066711 | scheduled | 2018-05-02 |
| ZT and ZF | validation | 2018-10-11 | -2.851960 | scheduled | 2019-01-11 |
| ZT and ZF | validation | 2019-05-29 | -1.766634 | scheduled | 2019-08-22 |
| ZT and ZF | validation | 2020-02-25 | -1.728982 | scheduled | 2020-05-21 |
| ZT and ZF | validation | 2021-09-28 | -1.904250 | scheduled | 2021-12-23 |
| SR3 | validation | 2018-10-11 | -2.851960 | scheduled | 2019-01-11 |
| SR3 | validation | 2019-05-29 | -1.766634 | scheduled | 2019-08-22 |
| SR3 | validation | 2020-02-25 | -1.728982 | scheduled | 2020-05-21 |
| SR3 | validation | 2021-09-28 | -1.904250 | scheduled | 2021-12-23 |

[Trade ledger](trades.csv) · [Results](results.json) · [Trial log](trials.jsonl)

To reproduce from the repo root, point `USTALPHA_DATA_DIR` at the frozen extract and run `uv run --locked python research/signals/FPUT-1/codex/fput1.py`.
