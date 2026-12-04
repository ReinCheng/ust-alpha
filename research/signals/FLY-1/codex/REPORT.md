# FLY-1 · Codex independent study, round 1

**Reject H1.** The registered ZT–ZF–ZN butterfly earned **+0.130 bp per week** in development (Newey–West t **0.81**) and **−0.139 bp per week** in validation (t **−0.61**) at `desk-v1`. It missed the development t threshold of 1.5 and the validation requirement of positive mean net P&L. The holdout is ineligible under the registered gates.

## Primary result and benchmark

P&L is in yield bp per study unit, with USD 3,000 per bp. `tick-v1` replaces `desk-v1` in the stress column. The static benchmark holds one long-belly unit and pays for rolls over the same scored intervals as H1.

| Window and book | Weeks | Gross bp/wk | Desk net bp/wk | Net USD/wk | Stress net bp/wk | NW t | Annual Sharpe | Hit rate | Mean abs. weight | Turnover units/yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development H1 | 239 | +0.140 | +0.130 | +389 | +0.073 | +0.81 | +0.30 | 51.0% | 0.629 | 1.508 |
| Development static | 239 | +0.125 | +0.112 | +337 | +0.043 | +0.52 | +0.21 | 52.7% | 1.000 | 0.000 |
| Validation H1 | 208 | −0.129 | −0.139 | −416 | −0.182 | −0.61 | −0.32 | 47.6% | 0.496 | 2.247 |
| Validation static | 208 | +0.051 | +0.038 | +113 | −0.018 | +0.13 | +0.06 | 55.3% | 1.000 | 0.000 |

The paired H1 increment was +0.017 bp/week in development (t +0.13, 95% HAC interval [−0.240, +0.275]) and −0.177 bp/week in validation (t −0.39, interval [−1.074, +0.721]). H1's own intervals were [−0.183, +0.443] and [−0.586, +0.309]. Validation was negative before trading costs. The development gain over static becomes negative when its best week is removed.

| Window and series | Best decision and bp | Mean ex. best | Worst decision and bp | Mean ex. worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development H1 | 2015-03-13, +9.588 | +0.090 | 2015-01-30, −12.120 | +0.181 | [0.05, 1.14] |
| Development static | 2015-12-31, +11.834 | +0.063 | 2016-11-04, −17.199 | +0.185 | [−0.06, 0.98] |
| Development H1 − static | 2016-11-04, +12.635 | −0.036 | 2018-11-09, −7.872 | +0.051 | [−0.36, 0.91] |
| Validation H1 | 2022-03-18, +14.526 | −0.210 | 2022-11-04, −12.214 | −0.080 | [−1.49, −0.17] |
| Validation static | 2020-03-13, +17.823 | −0.048 | 2022-03-18, −17.189 | +0.121 | [−0.33, 1.01] |
| Validation H1 − static | 2022-03-18, +31.716 | −0.331 | 2022-06-24, −25.612 | −0.054 | [−1.22, −0.01] |

| Decision year | Weeks | H1 desk net bp/wk | Static desk net bp/wk | H1 − static bp/wk |
|---|---:|---:|---:|---:|
| 2014 | 30 | +0.038 | +0.041 | −0.003 |
| 2015 | 53 | +0.562 | +0.555 | +0.007 |
| 2016 | 52 | −0.040 | −0.286 | +0.246 |
| 2017 | 52 | +0.251 | +0.115 | +0.136 |
| 2018 | 52 | −0.209 | +0.098 | −0.308 |
| 2019 | 52 | −0.212 | +0.472 | −0.683 |
| 2020 | 53 | +0.044 | +0.504 | −0.460 |
| 2021 | 52 | −0.413 | −0.841 | +0.427 |
| 2022 | 51 | +0.026 | +0.007 | +0.019 |

Omitting any one validation year leaves the H1 mean and its paired increment negative. The detailed gross, stress, and net concentration and year breakdowns are in [results.json](results.json).

| Registered kill criterion | Verdict |
|---|---|
| 1 · Development mean net above zero and NW t at least 1.5 | **Fail.** Mean +0.130 bp/week, t 0.81. Even the highest leave-one-year-out t was 1.14. |
| 2 · Validation mean net above zero | **Fail.** Mean −0.139 bp/week and the gross mean was also negative. |
| 3 · Holdout mean net above zero, with t at least 1 for `validated` | **Ineligible.** The first two gates failed. |

## Registered development family

S5 uses monthly P&L. Each other row uses weekly P&L. Holm adjusts the six one-sided normal p-values from the HAC t-statistics. The deflated Sharpe probabilities use all seven hypotheses, including H1. I estimated cross-trial dispersion on annualized development Sharpes, then translated the hurdle into each candidate's native sampling period. The moment-based deflation is descriptive given dependence and the different warm-ups. It was 0.419 for H1 in development and 0.076 in validation using the development hurdle.

| Candidate | Periods | Gross bp | Desk net bp | Stress net bp | NW t | Annual Sharpe | Raw p | Holm p | Deflated Sharpe probability |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| S1 · GSW value | 239 | +0.153 | +0.143 | +0.091 | +0.87 | +0.32 | 0.192 | 0.958 | 0.434 |
| S2 · GSW carry | 343 | −0.003 | −0.018 | −0.100 | −0.10 | −0.03 | 0.539 | 1.000 | 0.132 |
| S3 · ZF–ZN–ZB | 239 | +0.018 | +0.007 | −0.034 | +0.05 | +0.02 | 0.482 | 1.000 | 0.207 |
| S4 · PCA hedge | 239 | −0.083 | −0.095 | −0.164 | −1.00 | −0.40 | 0.841 | 1.000 | 0.042 |
| S5 · Monthly | 55 | +0.402 | +0.363 | +0.150 | +0.64 | +0.22 | 0.261 | 1.000 | 0.350 |
| S6 · Futures-index value | 239 | +0.136 | +0.126 | +0.069 | +1.17 | +0.45 | 0.122 | 0.729 | 0.545 |

| Candidate | Best decision and bp | Mean ex. best | Worst decision and bp | Mean ex. worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| S1 | 2015-12-31, +11.443 | +0.096 | 2015-01-30, −12.120 | +0.195 | [0.03, 1.08] |
| S2 | 2013-09-13, +12.810 | −0.056 | 2013-06-14, −22.608 | +0.048 | [−0.43, 0.59] |
| S3 | 2015-03-27, +9.399 | −0.032 | 2015-05-29, −8.272 | +0.042 | [−0.38, 0.27] |
| S4 | 2014-11-28, +6.595 | −0.123 | 2014-12-05, −8.668 | −0.059 | [−1.48, −0.09] |
| S5 | 2014-12-31, +20.023 | −0.001 | 2015-01-30, −15.833 | +0.663 | [0.13, 1.15] |
| S6 | 2016-11-04, +11.383 | +0.078 | 2014-08-15, −6.984 | +0.155 | [0.67, 1.40] |

S6 had the strongest t-statistic and a positive mean after its best week is omitted. Its Holm p-value was 0.729. S5's largest month accounts for its entire desk-net mean. S2 starts in 2012 because it only needs the carry warm-up. Annual breakdowns and the exact audit counts for all six candidates are in [results.json](results.json).

## Exposure and comparison with the literature

| Pearson correlation with H1 desk net | Development | Validation |
|---|---:|---:|
| Change in 2-year yield proxy, −r(ZT) | −0.618 | +0.304 |
| Change in 2s10s yield slope, r(ZT) − r(ZN) | −0.565 | +0.231 |
| FOMC statement flag (37 and 37 weeks) | +0.022 | −0.035 |
| Nominal 5-year note auction flag (54 and 45 weeks) | −0.022 | −0.042 |
| Trailing 12-week change of GSW fly yield | +0.043 | −0.142 |

The correlation of trailing fly-yield momentum with the subsequent unpositioned fly return is +0.003 in development and +0.040 in validation. Yield momentum has the opposite sign to price momentum. Event flags use statements and nominal note auctions inside the actual mark-to-mark holding interval, excluding its start and including its end. [FOMC event calendar source](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/) · [Treasury auction data](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/)

The registered −1, +2, −1 weights sum to zero in proxy DV01. Against a linear yield shock in the registered maturity proxies, their signed weighted maturity is −0.5 years. Approximate durations, changing deliverables and sign-varying positions can further affect realized exposure. The front-end and slope correlations are large in development and flip sign in validation. The backtest gives little basis for treating H1 as a reliably factor-neutral sleeve. The covariance-PCA alternative explicitly neutralizes two estimated directions and lost money in development.

Brooks and Moskowitz's 2017 working paper reports annual Sharpe ratios of 0.77 for value, 1.15 for carry, 1.16 for the multi-style fly, and 0.04 for momentum in cross-country real-time portfolios. Here the combined domestic futures rule reached +0.30 in development and −0.32 in validation. The near-zero unpositioned yield-momentum correlations are consistent with the paper's weak momentum result. The global portfolios, instruments and risk aggregation differ from this one-market constant-duration futures proxy. The paper figures are those documented in the queue evidence, Table IX Panel C. [Brooks and Moskowitz, *Yield Curve Premia*](https://conference.nber.org/conf_papers/f96333/f96333.pdf)

Duarte, Longstaff and Yu report after-cost Sharpes of 0.52–0.76 for swap flies over 1988–2004. Their strategy entered on 5–10 bp dislocations from a two-factor affine curve and could hold until convergence or 12 months. FLY-1 ranks a fitted Treasury fly against its own history, adds carry, and uses smaller, more frequent marked adjustments. The markets, triggers and holding horizons limit the inference from the weaker domestic futures results. [Duarte, Longstaff and Yu, author manuscript](https://escholarship.org/uc/item/6zx6m7fp)

## Implementation, coverage and interpretation

- **Warm-up and dating.** Value subtracts the mean of up to 260 strictly earlier weekly fly observations, with a minimum of 104. Its scale needs 104 strictly earlier, valid value observations. Carry uses its own earlier carry standard deviation. I used sample standard deviations and divided the raw value and carry by their scales without additional centering. These literal nested requirements put the first eligible H1 decision on **2014-06-06**, versus about mid-2012 in the registration's sample note. Development reconciles as 447 scheduled = 208 warm-up + 239 scored. Validation reconciles as 209 scheduled = 208 scored + the 2022-12-30 terminal decision, which lacked a succeeding weekly mark. The last development decision closes on 2019-01-04. S5's 2018-12-31 decision closes on 2019-01-31. Both are attributed by the registered decision-date rule. The shorter development history raises the independent-returns Sharpe requirement from about 0.59 to about 0.70 for t = 1.5. The reported gate uses HAC.
- **Publication and proxies.** The GSW fit comes from the last usable row with finite fitted parameters and the extract's `available_at`. The latest timestamped row lacked a fit at 23 of the 716 checked timestamps, so those decisions used the preceding valid fit. EFFR becomes usable at 09:00 New York the next Federal Reserve business day. Weekly decisions use one-month carry at 1.9, 4.2 and 7.0 years. S3 uses 4.2, 7.0 and 17.0 years. The futures-return duration proxies are fixed at 1.9, 4.1, 6.3 and 13.5. GSW is a historical snapshot subject to revisions, and proxy carry uses EFFR as common funding. [Federal Reserve GSW data and FAQ](https://www.federalreserve.gov/data/nominal-yield-curve.htm) · [EFFR series](https://fred.stlouisfed.org/series/EFFR)
- **Marks and gaps.** C1 yielded 3,141 marks per root across 3,238 extract sessions. The 97 unmarked sessions per root include shortened sessions, the start-date gap on 2010-06-07, and an isolated extract session tagged Sunday 2018-08-05. ZT used the 14:00–14:59 fallback on 2017-05-26 and 2018-11-30. For 23 week-end and three month-end decisions without a joint mark, I used the scheduled 15:00 information cutoff and deferred the modeled trade to the next common C1 mark. The prior inventory earns the same-contract return spanning the gap. This specifies the interaction between the last-session decision clock and C1. Results include all eligible periods, including flat ones. Filled intervals can vary around holidays.
- **Roll and execution bookkeeping.** All 50 switches per root had incoming and outgoing C1 marks on the last marked session before the switch. Returns through that mark use the old contract and subsequent returns use the new contract. Each roll charges the outgoing inventory as prescribed. If a scheduled rebalance shares the mark, I applied it next in the incoming contract and charged its change separately. `desk-v1` uses the fixed USD 3k DV01 per order on each leg, with the belly represented by two orders. `tick-v1` allocates half a round trip to each side, with contract DV01 from the execution mark and fixed duration, and tick lookup by instrument ID, symbol and date. Scores are marked through the final available exit and carry inventory across the development–validation boundary. The prescribed front schedule is historical and uses previous-session electronic volume. The scheduled pre-switch 15:00 roll can precede the end of that volume measurement. The test treats those roll dates as fixed and the mark as a model fill.
- **Secondary choices.** S4 applies the H1 signal to the covariance PCA hedge from 52 completed weekly return changes ending strictly before the decision. Weights are rescaled to the two-order belly, and hedge changes incur costs at the same fixed per-order size even inside the scalar band. S5 keeps the weekly anchor and scales and evaluates the current macro inputs at the exact month-end session. S6 sets value to the prior weekly index mean minus the current cumulative same-contract fly return index and combines it with GSW carry. These choices resolve timing and scaling details of the registered secondaries.
- **Inference and verification.** Newey–West uses the registered lag floor and Bartlett weights. Sharpe uses 52 or 12 observations per year and turnover annualizes the sum of absolute scalar changes. Gross, desk net, and stress net all reconcile to daily inventory and costs. Hand-calculated fixtures cover the 15:00 bar boundary, the incoming roll mark, the holiday gap, the rebalance band, the two warm-ups, and the funding release calendar. The raw causality check replays all 716 distinct weekly and monthly cutoff timestamps, corrupting each future OHLC value, unreleased curve row and unreleased EFFR observation. It confirmed that the earlier signals, hedge ratios and positions agree. The repository's separate truncation and corruption check ran at 15 cutoffs. Both raw replays and the market clock hold the extract's instrument and roll metadata fixed.

## Round 2 and plain-language result

I would keep this as a rejection under the fast-track procedure. If independent review reopens the study, I would predeclare one mechanism-led follow-up: a traded-futures value signal with point-in-time contract durations and a predetermined two-factor hedge. It would test whether stale cash-curve inputs and imperfect hedging explain the result. S6's t of 1.17 and Holm p of 0.729 warrant checking that mechanism under a fresh registration if the project pursues it. They give little basis for a promotion from this sample.

The trade buys the middle of the Treasury curve when it looks cheap or earns more carry, while taking opposing positions in shorter and longer futures. It averaged about $389 a week in the development period at the study's order size, with too much variation to meet the planned threshold. It then averaged a $416 weekly loss in validation and trailed the simple long-middle position. The recent, reserved sample stays sealed for this decision.

Run `uv run --locked python research/signals/FLY-1/codex/study.py` from the repository root with `USTALPHA_DATA_DIR` pointing to the isolated extract. The script writes [results.json](results.json) and [trials.jsonl](trials.jsonl). The ledger has two single-metric rows per candidate-window pair, 20 rows total. The six variants have development records, and H1 and the benchmark each have development and validation records.
