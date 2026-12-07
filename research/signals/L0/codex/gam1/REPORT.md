# GAM-1 ZN option gamma regime

**Stop at L0.** The high-gamma fade earned -0.086 yield bp net per trade over 380 development trades. Its daily Newey-West t was -1.51.

## Returns and inference

| Window | Rule | N | N_eff | Gross yield bp | Net yield bp | Trade NW t (0) | Daily NW t (5) | Largest day share |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| development | H1 | 380 | 351.1 | -0.031 | -0.086 | -1.57 | -1.51 | 11.2% |
| development | S1 | 257 | 257.0 | -0.029 | -0.084 | -1.03 | -1.07 | 27.1% |
| development | benchmark | 1140 | 1011.7 | 0.001 | -0.054 | -1.44 | -1.35 | 14.9% |
| development | S2 | 637 | 637.0 | -0.061 | -0.061 | -0.62 | -0.63 | 36.7% |
| 2011-12 | H1 | 86 | 81.5 | 0.028 | -0.027 | -0.27 | -0.26 | 84.2% |
| 2011-12 | S1 | 60 | 60.0 | -0.072 | -0.127 | -0.71 | -1.04 | 54.0% |
| 2011-12 | benchmark | 246 | 216.3 | -0.033 | -0.087 | -1.07 | -1.00 | 23.1% |
| 2011-12 | S2 | 146 | 146.0 | -0.045 | -0.045 | -0.22 | -0.28 | 150.7% |
| 2013-15 | H1 | 114 | 84.3 | -0.122 | -0.176 | -1.64 | -1.40 | 18.1% |
| 2013-15 | S1 | 111 | 111.0 | 0.028 | -0.026 | -0.23 | -0.25 | 106.1% |
| 2013-15 | benchmark | 403 | 312.5 | -0.036 | -0.090 | -1.51 | -1.33 | 13.3% |
| 2013-15 | S2 | 225 | 213.7 | -0.094 | -0.094 | -0.60 | -0.59 | 33.6% |
| 2016-18 | H1 | 180 | 180.0 | -0.002 | -0.056 | -0.71 | -0.76 | 29.1% |
| 2016-18 | S1 | 86 | 68.5 | -0.074 | -0.128 | -0.85 | -0.76 | 53.0% |
| 2016-18 | benchmark | 423 | 404.6 | 0.050 | -0.004 | -0.08 | -0.07 | 496.4% |
| 2016-18 | S2 | 266 | 222.3 | -0.075 | -0.075 | -0.44 | -0.41 | 88.3% |

S2 is the difference between high- and low-gamma fade means, in yield bp. Its N counts both groups. Each fade pays the same round trip, which cancels in the contrast.

| Window | High N | Low N | S2 gross difference | Session bootstrap 95% interval | Valid draws |
| --- | ---: | ---: | ---: | ---: | ---: |
| development | 380 | 257 | -0.061 | [-0.256, 0.136] | 2000 |
| 2011-12 | 86 | 60 | -0.045 | [-0.418, 0.325] | 2000 |
| 2013-15 | 114 | 111 | -0.094 | [-0.397, 0.213] | 2000 |
| 2016-18 | 180 | 86 | -0.075 | [-0.438, 0.306] | 2000 |

## Impulse path

Gross cumulative yield bp in the trade direction from the entry close. The vertical line marks the registered exit at +60 minutes. Bands are pointwise 95% intervals. S2 plots the high-minus-low fade path. Each minute's observation count is in the results.

![GAM-1 development impulse paths and 95% intervals](impulse.png)

## Validation power projection and L0 gates

| Rule | Expected validation N | Expected validation N_eff | MDE, yield bp |
| --- | ---: | ---: | ---: |
| H1 | 177.4 | 163.9 | 0.166 |
| S1 | 120.0 | 120.0 | 0.239 |
| benchmark | 532.1 | 472.2 | 0.116 |
| S2 | 297.3 | 297.3 | 0.287 |

| Registered gate | Result |
| --- | --- |
| H1 net daily NW t ≥ 2.0 | Fail |
| H1 positive net mean in at least two of three sub-periods | Fail |
| H1 gross mean at least three desk round trips | Fail |
| H1 validation MDE at most the development net mean | Fail |
| S2 high-minus-low gross fade mean > 0 | Fail |
| H1 mean net above the unconditional fade | Fail |

## Gamma coverage

The extract has 2203 sessions from 2010-06-08 through 2018-12-31. 2183 have positive gamma mass and 1983 have enough rank history. 226 gamma sessions have no weekly series, and 0 sessions have no usable chain.

| Per session with gamma mass | Min | Median | Max |
| --- | ---: | ---: | ---: |
| Series | 1 | 3.0 | 7 |
| Distinct strike levels | 23 | 64.0 | 127 |
| Distinct series-strike pairs | 28 | 106.0 | 324 |
| Weekly series | 0 | 2.0 | 5 |
| Age of oldest OI in calendar days | 1 | 3.0 | 139 |

Gamma snapshots on 747 sessions include an OI observation more than seven calendar days old. 0 sessions have at least one selected strike-side with no known underlying settlement.

The tape and calendars flag 69 scheduled FOMC sessions, 1422 coupon-auction clocks, 61 early-close or truncated sessions and 34 front changes. These counts can overlap.

## Judgment calls and doubts

| Item | Implementation and uncertainty |
| --- | --- |
| Card precedence | The fixed 14:00 decision exits at 15:01 NY. The overview says holds end by 15:00. The fixed c+61 fill takes precedence. The card also sets the first reported split to 2011-12, projects validation to 2019-22 and uses a minute impulse path. The full development statistic includes 2010. |
| Point-in-time OI | Each series, expiry, underlying, strike and side uses its latest reference-date OI whose first receipt precedes 08:00 NY. A missing update can carry an older strike forward. The archive alone cannot distinguish stale OI from unchanged OI. |
| Underlying marks | Use the most recent reference-date settlement for each dated underlying, with settlement publication and the source row's OI receipt both strictly before 08:00. Skip strike-sides without a known settlement. |
| Gamma | Apply the inclusive 1 to 45 NY calendar-date filter and ACT/365 time to the exact expiry timestamp. Use zero discounting because the card supplies no rate. Calls and puts both add and every eligible strike enters the sum. The mass is unsigned and does not identify dealer positioning. |
| Realized volatility | Annualize the sample standard deviation of prior exact 15:00 close returns in 20 trailing sessions by the square root of 252. Omit unavailable marks and returns across front changes. After a 20-session warm-up the sample can contain fewer than 20 returns and needs at least two. |
| Rank and large moves | Use the share of past log gamma observations at or below the current value. The move median uses the last 60 sessions at that clock, including otherwise excluded events where the same-contract r60 is observable. A zero r60 gives no direction. |
| Session exclusions | Exclude every scheduled-statement day, and the afternoon clocks on all note and bond auction dates in the supplied calendar. Infer short or truncated sessions from the absence of a daytime close between 15:00 and 17:15 NY. This tape proxy can conflate early closure and missing data. The first session has no previous front id in the extract. |
| Gaps and fills | Require the exact signal, entry and exit closes. Six or more consecutive absent minute bars invalidate the relevant span. A filled entry reserves the position through c+61 even if its subsequent outcome is discarded for a gap. The minute closes assume executable prices plus desk-v1 at USD 3k DV01 per order. |
| Benchmark and S2 | The unconditional fade includes middle and unranked sessions. High and low regimes are fixed by session, so H1 and the sign-reversed gross S1 path give S2's two fades on the corresponding benchmark schedules. The benchmark comparison uses mean net per trade and is shown alongside the card's five enumerated gates. |
| Inference and concentration | H1 uses daily NW lag 5 for the t gate. Daily t uses session P&L sums including zero-trade sessions. N_eff matches the daily-HAC mean variance to trade variance, capped at N. Largest day share is the biggest signed contribution in the total's direction divided by that total. Offsetting days can make the share exceed 100%. S2 uses session sums of the two groups' centered contributions for HAC and gross payoff contributions for the largest share. |
| Bands | The impulse path uses the available same-session marks at each minute with no interpolation or crossing a long gap. Its pointwise bands use daily NW lag 5. S2's endpoint also has a 2,000-draw percentile session bootstrap that preserves within-session trades and does not preserve serial dependence. |
| Validation MDE | Project development N and N_eff to four years at the observed rate across the full extract, including warm-up. Use observed development volatility and compare the H1 MDE to the net mean. For S2 use the contrast's larger trade or daily standard error scaled to four years. These projections depend on stable trade rates and dispersion. |

## Reproduction

Run `codex-gam1-20261207` used the ZN development-only extract. Manifest SHA-256 `b7fee9c9c94b41aea39fff242aeb707d8caec616091d6a0ea2c4eab34219d708`. Script SHA-256 `96f01992a3858ddeea5347c7e1f9be4f830228600ee3e79606865460bcbea1c7`.

```sh
uv run --locked python research/signals/L0/codex/gam1/gam1.py
```

Set `USTALPHA_DATA_DIR` to the frozen GAM-1 extract for that command. The results file contains every impulse minute and per-session chain counts. [Results](results.json) · [Net trade ledger](trades.csv) · [Trial log](../../trials.jsonl)

[GAM-1 card](https://github.com/ReinCheng/ust-alpha/blob/51dd860947df88675a52ad987714e54240be20ba/research/signals/L0/batch_2026-12-07_gam.md) · [Batch conventions](https://github.com/ReinCheng/ust-alpha/blob/51dd860947df88675a52ad987714e54240be20ba/research/signals/L0/batch_2026-12-06.md) · [Extract builder](https://github.com/ReinCheng/ust-alpha/blob/51dd860947df88675a52ad987714e54240be20ba/scripts/study_extract_gam1.py) · [Option OI builder](https://github.com/ReinCheng/ust-alpha/blob/51dd860947df88675a52ad987714e54240be20ba/scripts/build_option_oi.py)

[FOMC calendar source](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/) · [Coupon auction calendar source](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)
