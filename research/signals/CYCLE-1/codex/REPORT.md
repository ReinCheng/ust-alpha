# CYCLE-1 round 1 · Codex

**Reject H1 at L1.** Development lost 2.49 yield bp per month net at USD 3k DV01, with a Newey–West t of −1.38. Validation cleared its positive-mean gate at +3.42 bp per month, with t = +0.84. The mean in validation falls to −1.17 bp when the 2022 decision year is removed. The L2 trigger requires both gates to pass. The holdout stayed sealed. [Pre-registration](../README.md)

## H1 results

All results are per scheduled decision month with a completed hold, at USD 3,000 DV01 per unit. Positive P&L means a gain. The year and month labels refer to the decision, which starts the forward hold.

| Window | Scored / scheduled | Gross bp | Desk net bp | Tick stress net bp | Desk net USD | NW t (lag) | Ann. Sharpe | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 103 / 103 | −2.473 | −2.485 | −2.538 | −$7,456 | −1.384 (4) | −0.487 | 47.6% |
| Validation | 47 / 48 | +3.435 | +3.423 | +3.371 | +$10,269 | +0.839 (3) | +0.564 | 57.4% |

| Window | Mean absolute weight | Long / short / flat | Best decision (bp) | Mean without best | Worst decision (bp) | Mean without worst | Leave-one-year-out NW t |
|---|---:|---:|---|---:|---|---:|---:|
| Development | 0.842 | 10.7% / 89.3% / 0% | 2016-10-31 (+49.58) | −3.00 | 2014-12-31 (−49.41) | −2.03 | −1.78 to −0.50 |
| Validation | 0.784 | 2.1% / 97.9% / 0% | 2022-02-28 (+75.54) | +1.86 | 2020-02-28 (−47.26) | +4.52 | −0.33 to +1.88 |

| Decision year | Months | H1 desk net bp/month | NW t |
|---|---:|---:|---:|
| 2010 | 7 | −4.76 | −0.45 |
| 2011 | 12 | −15.34 | −3.01 |
| 2012 | 12 | −0.72 | −0.23 |
| 2013 | 12 | +0.57 | +0.11 |
| 2014 | 12 | −6.73 | −1.77 |
| 2015 | 12 | −1.90 | −0.50 |
| 2016 | 12 | +3.09 | +0.56 |
| 2017 | 12 | +1.57 | +0.68 |
| 2018 | 12 | +0.90 | +1.10 |
| 2019 | 12 | −3.14 | −0.97 |
| 2020 | 12 | −8.00 | −1.24 |
| 2021 | 12 | +7.62 | +1.69 |
| 2022 | 11 | +18.46 | +2.69 |

The pre-registration expected a strongly positive cycle in 2022. H1 was short on ten of the eleven scored 2022 decisions. Its one long position followed the October 31 decision, at +0.307 units. The realized direction explains the selloff gains. An independent calculation using the covariance formula for the OLS slope reproduced all 151 H1 z-scores. A separate dated-contract reconstruction reproduced gross P&L in the four extreme months above and in the June 2020 missing-mark month.

| Kill criterion | Finding |
|---|---|
| Development mean net > 0 and NW t ≥ 1.5 | **Fail.** Both thresholds were missed, and every leave-one-year-out development t was negative. |
| Validation mean net > 0 | **Pass.** The leave-2022-out t is −0.33. |
| Both gates pass to advance from L1 to L2 | **Trigger inactive.** The development result decides the L1 verdict. |

The registered power estimate of about 0.51 annual Sharpe for t = 1.5 assumes independent months and roughly 103 development decisions. Serial dependence can change that hurdle.

## Benchmarks and diagnostics

The two figures next to each extreme date give that month's result in bp and the mean without it in bp/month. The paired H1 gain over level-only is small relative to its sampling uncertainty, and the development gain changes sign without its best month. [By-year benchmark results](results.json)

| Desk net measure | Window | Bp/month (NW t) | Best decision (result / mean without) | Worst decision (result / mean without) | Leave-one-year-out NW t |
|---|---|---:|---|---|---:|
| Always-long ZF | Development | +2.738 (+1.41) | 2014-12-31 (+50.10 / +2.27) | 2016-10-31 (−49.66 / +3.25) | +0.60 to +1.75 |
| Always-long ZF | Validation | −2.929 (−0.62) | 2020-02-28 (+47.26 / −4.02) | 2022-02-28 (−75.54 / −1.35) | −1.32 to +0.68 |
| Level-only value | Development | −2.739 (−1.42) | 2016-10-31 (+49.58 / −3.25) | 2014-12-31 (−50.10 / −2.27) | −1.75 to −0.60 |
| Level-only value | Validation | +2.552 (+0.56) | 2022-02-28 (+75.54 / +0.97) | 2020-02-28 (−47.26 / +3.64) | −0.69 to +1.29 |
| H1 minus always-long | Development | −5.223 (−1.42) | 2016-10-31 (+99.23 / −6.25) | 2014-12-31 (−99.51 / −4.30) | −1.80 to −0.56 |
| H1 minus always-long | Validation | +6.352 (+0.73) | 2022-02-28 (+151.09 / +3.21) | 2020-02-28 (−94.52 / +8.54) | −0.52 to +1.58 |
| H1 minus level-only | Development | +0.254 (+0.41) | 2018-11-30 (+42.78 / −0.16) | 2018-08-31 (−21.43 / +0.47) | −0.14 to +0.78 |
| H1 minus level-only | Validation | +0.871 (+0.85) | 2022-10-31 (+26.03 / +0.32) | 2022-07-29 (−19.25 / +1.31) | −0.56 to +1.46 |

H1 weights correlated −0.130 with the sign of the trailing 21 marked ZF returns in development (102 pairs) and +0.014 in validation (47 pairs). The June 2010 decision lacked 21 returns. Each scored H1 hold overlapped the following month's EOM-1 window. H1 was long during that window in 11/103 development months and 1/47 validation months. [TSM-1](../../TSM-1/README.md) · [EOM-1](../../EOM-1/README.md)

## Development secondary family

Each row scores 103 months. One-sided p-values use the upper Student-t tail of the monthly HAC statistic, with T−1 degrees of freedom as an approximation. Holm covers these four tests. [By-year secondary results](results.json)

| Variant | Desk net bp/month | NW t | One-sided p | Holm p | Best decision (result / mean without) | Worst decision (result / mean without) | Leave-one-year-out NW t |
|---|---:|---:|---:|---:|---|---|---:|
| S1 · Multi-maturity factor | +0.766 | +0.829 | 0.205 | 0.818 | 2010-11-30 (+37.93 / +0.40) | 2012-03-30 (−24.63 / +1.01) | +0.26 to +1.32 |
| S2 · ZN | −2.688 | −1.374 | 0.914 | 1.000 | 2016-10-31 (+54.82 / −3.25) | 2011-07-29 (−53.89 / −2.19) | −1.76 to −0.45 |
| S3 · Hold outside EOM-1 | −0.805 | −0.471 | 0.681 | 1.000 | 2016-10-31 (+52.91 / −1.33) | 2016-05-31 (−45.82 / −0.36) | −0.86 to +0.38 |
| S4 · Inflation decay 0.98 | −2.539 | −1.397 | 0.917 | 1.000 | 2016-10-31 (+49.58 / −3.05) | 2014-12-31 (−50.10 / −2.07) | −1.79 to −0.52 |

The development deflated Sharpe probability is 0.005 for H1 and 0.351 for S1. It uses the empirical dispersion of monthly Sharpe ratios across H1 and the four tested alternatives. The validation H1 probability is 0.629 using the same development dispersion. The two descriptive benchmarks bring the ledger to seven candidate IDs and ten candidate-window records. [Trial ledger](trials.jsonl)

## Replay, data and departures

- **Month-end features.** At 15:00 New York, I took the latest supported GSW fit with `available_at` at or before the decision, evaluated the five-year zero yield, and used core CPI through the preceding observation month. The 120 observations of year-on-year log CPI inflation are discounted at 0.9868. Each OLS fit includes the current decision as specified. Its fitted residual SD is the sample SD across that fit's residuals. The level benchmark uses the mean and sample SD of earlier five-year observations under the brief's earlier-decisions convention. Selected H1 slope estimates were 1.326 in June 2010, 1.497 in December 2018, 1.515 in June 2020, and 1.549 in November 2022. [Federal Reserve GSW curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm) · [FRED CPILFESL](https://fred.stlouisfed.org/series/CPILFESL)
- **Historical calendar and vintage limits.** The 617 regression dates start in August 1971. The first 466 use the last New York weekday of the month as a proxy because the supplied CME calendar starts in June 2010. In the study period the selected five-year curve observations were 14 to 17 calendar days old. GSW's `available_at` is a modeled publication lag. The curve and CPI inputs are current-vintage snapshots of historical observations. Actual release delays, historical revisions and holiday differences before June 2010 remain unresolved. [GSW data notes](../../../data_reports/gsw_curve.md)
- **Missing marks and S3 timing.** Both markets had 3,141 usable marks out of 3,238 sessions. Each usable front mark came from the completed 14:59 bar. Seven scheduled month-end marks were missing, three in development and four in validation. I kept those decisions on the registered calendar and executed the change at the next usable mark, carrying the previous weight through the gap. S3 takes the prior month-end target into the next month. Its three development entries on missing Labor Day marks moved to the next eligible mark. Five fourth-last exits fell on scheduled Memorial Day, Thanksgiving or Black Friday early closes and moved to the preceding eligible 15:00 mark to preserve the EOM-1 boundary. [Shared C1 conventions](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews) · [Dates and coverage](results.json)
- **Returns, rolls and costs.** I summed single-contract daily percentage price returns expressed in yield bp at fixed duration 4.1 for ZF and 6.3 for ZN. Both contract marks were present on the preceding valid session for all 50 mapped rolls in each root. I booked each continuous roll on the pre-rebalance weight with two orders and charged the absolute position change separately on the incoming contract when the events shared a mark. S3 runs flat outside its window, so it liquidates the old contract when its exit shares a roll mark. The stress uses half of one dated outright tick plus half the USD 2.50 round-trip fee per side, with the leg's price and duration conversion. Desk costs use only the approved USD 3k DV01 order size. Portfolios start flat and use a continuous mark-to-market ledger across the sample boundary. The December 30, 2022 target has no January 2023 exit in the extract and is the sole validation exclusion for H1 and the benchmarks. November P&L ends at the December mark, with mark-only terminal treatment. [Registered return convention](../../TSM-1/README.md) · [Cost rules](../../PROCESS.md#3-costs-which-model-decides-and-its-version)
- **Roll-clock limitation.** I used the required frozen front mapping. It picks the next front from the preceding full session's volume, while the simulated roll occurs at 15:00 on that preceding valid session. On 8 ZF and 7 ZN roll dates the incoming contract had yet to lead the outgoing contract in volume at the simulated mark. Both prices were present on those dates. Executability of the mapped timing using information available at that mark remains open. [Front selection code](../../../../src/ustalpha/data/reference.py)
- **Causality and reconciliation.** At each of the 151 decisions, I corrupted every future OHLC bar in ZF and ZN and verified identical marked returns through the cutoff, including the returns used for momentum. I separately corrupted all then-unavailable GSW rows and CPI observations and rebuilt all signal and weight histories. Summed over cutoffs, this covered 667,439,606 future bar perturbations, 246,281 GSW row perturbations and 11,325 CPI perturbations. The library's causal corruption and truncation checks, synthetic timing and cost fixtures, daily-to-monthly ledger reconciliation, and scheduled-versus-scored counts also passed. The fixed roll/contract metadata were held constant in the price corruption check. [Study code](study.py) · [Audit counts](results.json)

## Comparison with Cieslak and Povala

Cieslak and Povala find predictive content in the component of Treasury yields left after removing trend inflation. Their published study uses a longer history through 2011 and emphasizes bond excess returns at annual horizons. H1 maps a single five-year residual to a clipped ZF position for a month after 2010. S1 is closer to their factor construction. It fits dated residuals for 1, 2, 5, 7 and 10 years to the mean 12-month zero-coupon log excess return over the one-year yield. Each training return enters once its ending month-end curve is usable. The forecast is divided by the sample SD of earlier dated forecasts before clipping, and then trades the same one-month ZF horizon as H1. S1's positive development mean has Holm p = 0.818. The L1 result concerns the monthly futures translation and leaves the original annual-horizon finding open. [Cieslak and Povala, *Expected Returns in Treasury Bonds*, RFS 2015](https://ideas.repec.org/a/oup/rfinst/v28y2015i10p2859-2901..html)

## Round 2 and reproduction

If the owner reopens the study, I would first reconcile the seven missing month-end executions and the simultaneous roll-and-resize accounting across independent replays. Dated CPI and GSW vintages and a roll calendar knowable by 15:00 would resolve the largest timing uncertainties. An annual-horizon test of the paper's factor would merit its own registration and power calculation.

With `USTALPHA_DATA_DIR` pointing at the frozen CYCLE-1 extract, run `uv run --locked python research/signals/CYCLE-1/codex/study.py`. The script regenerates `results.json` and `trials.jsonl`. `--self-test` runs the synthetic checks alone.

## In plain language

The rule buys Treasury futures when the five-year yield is high relative to what slow-moving inflation would suggest, and sells when it is low. It sold for most of this study. That cost money in the earlier sample and helped when bonds fell in 2022. Its slight advantage over using the yield level alone was imprecise. The earlier losses were sufficient to reject the rule under the registered test.
