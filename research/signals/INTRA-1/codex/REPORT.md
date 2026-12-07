# INTRA-1 round 1 development results

**2016-2018 is the seen tuning sample.** The run used the frozen development extract. Model choices are provisional pending independent matrix reconciliation. [INTRA-1 pre-registration](../README.md)

Block F is a secondary refit at the ZN-selected configuration.

| Block F input | 2016-2018 sessions with a value |
| --- | --- |
| zn_call_minus_put_oi_near | 717 |
| zn_oi_gamma_near | 717 |

## Session screen

| Root | Extract sessions | Kept | Roll | Half day | Low coverage | Weekend | No daytime bars |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ZN | 2203 | 2101 | 34 | 56 | 11 | 1 | 0 |
| ZF | 2203 | 2095 | 34 | 57 | 16 | 1 | 0 |
| ZB | 2203 | 2095 | 34 | 56 | 17 | 1 | 0 |

`grid_counts.csv` gives the annual decision and label counts. `matrix_summary.csv` gives ZN raw-input summaries for each horizon and year.

## Reconciliation with Claude, step 2

The comparison uses the original Codex run on the same frozen extract. A-E selects one model per horizon by pooled tuning IC. The Block F refits use those selections.

- **R4, scheduled clocks.** FOMC uses 12:30 and 14:15 where recorded in training. Coupon auctions use their recorded close, including 11:30. The extract labels some FRNs `Note`, so the floating-rate flag also filters them. In tuning, 792 minutes-to and 378 minutes-since auction values changed, along with 63 event flags at 15 minutes and 126 at 30. Fed Treasury operations use their recorded close times.
- **R6, as-of returns and labels.** The last close within each endpoint's session and front contract feeds A-E returns, targets and the simulated fills. Finite raw `ret_ZT_1m` rose from 41,851 to 52,848 tuning rows. Missing ZN tuning labels fell from 323 to 0 at 15 minutes and from 325 to 0 at 30 minutes. Eligibility still uses observed bar coverage.
- **R8, sparse state windows.** An absent bar carries the close and contributes zero volume. Finite raw tuning rows rose from 49,464 to 52,848 for `rv30_rel` and from 49,541 to 52,848 for `vol30_rel`.
- **F3, registered columns.** Dropping total near-ATM OI reduced Block F from three inputs to two, calls less puts and OI-weighted gamma.
- **F4, next contract.** The dated volume schedule supplied the next contract for 36 tuning sessions. Calls less puts coverage rose from 681 to 717 sessions.
- **F2 and F5, timely IV and common option set.** 590 tuning sessions used an earlier published IV for at least one series. 54 used the timely median for at least one series with no published IV of its own. Measuring time to expiry at 08:20 and computing unsigned gamma for the same options as calls less puts raised gamma coverage from 121 to 717 sessions. Calls and puts both contributed positive gamma in the original build as well.
- **Retained conventions.** IC uses the non-circular five-session bootstrap. The 30-minute trade rule stops decisions at 14:20. ZF and ZB keep the ZN curve residual inputs.

| Horizon | Inputs | Pooled IC before → after | Primary daily net NW t before → after |
| --- | --- | --- | --- |
| 15m | A-E | 0.01972 → 0.02000 | -0.61 → 0.25 |
| 30m | A-E | 0.02706 → 0.02326 | 0.27 → 0.19 |
| 15m | A-F | 0.02265 → 0.01932 | -0.64 → 1.63 |
| 30m | A-F | 0.02678 → 0.02266 | 0.99 → 0.92 |

## 15-minute target

Maximum pooled IC selects **M2, 300**. Cells show Spearman IC (bootstrap t). M1 values are penalty multipliers of training row count. M2 values are iteration counts.

| Model | Value | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- | --- |
| M1 | 1 | 0.01201 (1.12) | 0.01387 (1.30) | 0.02346 (2.31) | 0.01595 (2.54) |
| M1 | 10 | 0.01282 (1.17) | 0.02133 (2.17) | 0.02501 (2.51) | 0.01910 (3.19) |
| M1 | 100 | 0.01443 (1.35) | 0.02379 (2.53) | 0.02603 (2.57) | 0.01938 (3.09) |
| M1 | 1000 | 0.01473 (1.38) | 0.02388 (2.55) | 0.02619 (2.57) | 0.00948 (1.30) |
| M1 | 10000 | 0.01477 (1.38) | 0.02390 (2.55) | 0.02620 (2.57) | 0.00810 (1.11) |
| M2 | 100 | 0.02095 (2.05) | 0.00789 (0.77) | 0.02148 (2.22) | 0.01714 (2.88) |
| M2 | 300 | 0.02196 (2.15) | 0.01040 (0.99) | 0.02785 (2.72) | 0.02000 (3.29) |
| M2 | 1000 | 0.02035 (2.07) | 0.01402 (1.24) | 0.02154 (2.23) | 0.01901 (3.20) |

Selected pipeline by target. The ZF and ZB rows use the same selected configuration.

| Target | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- |
| ZN | 0.02196 (2.15) | 0.01040 (0.99) | 0.02785 (2.72) | 0.02000 (3.29) |
| ZF | 0.03139 (2.97) | 0.00881 (0.89) | 0.03015 (2.82) | 0.02492 (4.02) |
| ZB | 0.00817 (0.71) | -0.00725 (-0.72) | 0.02105 (2.24) | 0.00695 (1.09) |
| ZN + F | 0.02118 (2.11) | 0.01737 (1.66) | 0.02004 (2.05) | 0.01932 (3.29) |

RT is one round trip for the target root. P&L days are complete daily P&L observations over eligible tuning days. Turnover is USD DV01 of orders per eligible day.

| Rule | Trades | P&L days | Trades/day | Gross/trade RT | Net/trade RT | Net/day RT | Net NW t | Gross NW t | Net hit rate | Turnover | Missed entries | Unpriced exits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ZN primary | 2134 | 734/734 | 2.907 | 1.0736 | 0.0736 | 0.2140 | 0.25 | 3.60 | 0.4508 | 17444 | 0 | 0 |
| ZN 3 RT | 257 | 734/734 | 0.350 | 2.6821 | 1.6821 | 0.5890 | 1.24 | 1.96 | 0.5136 | 2101 | 0 | 0 |
| ZN later entry | 2134 | 734/734 | 2.907 | 0.6692 | -0.3308 | -0.9618 | -1.21 | 2.41 | 0.4545 | 17444 | 0 | 0 |
| ZN tick-v1 | 2134 | 734/734 | 2.907 | 1.0736 | -3.1569 | -9.1782 | -9.46 | 3.60 | 0.3322 | 17444 | 0 | 0 |
| ZF primary | 1942 | 734/734 | 2.646 | 0.6691 | -0.3309 | -0.8754 | -0.92 | 1.85 | 0.4598 | 15875 | 0 | 0 |
| ZF 3 RT | 638 | 734/734 | 0.869 | 2.2630 | 1.2630 | 1.0978 | 1.42 | 2.48 | 0.4843 | 5215 | 0 | 0 |
| ZF later entry | 1942 | 734/734 | 2.646 | 0.4698 | -0.5302 | -1.4029 | -1.54 | 1.36 | 0.4490 | 15875 | 0 | 0 |
| ZF tick-v1 | 1942 | 734/734 | 2.646 | 0.6691 | -4.3456 | -11.4974 | -9.97 | 1.85 | 0.3496 | 15875 | 0 | 0 |
| ZB primary | 2411 | 731/731 | 3.298 | 0.6335 | -0.3665 | -1.2089 | -0.83 | 1.42 | 0.4575 | 19789 | 0 | 0 |
| ZB 3 RT | 887 | 731/731 | 1.213 | 1.6603 | 0.6603 | 0.8012 | 0.84 | 2.08 | 0.4656 | 7280 | 0 | 0 |
| ZB later entry | 2411 | 731/731 | 3.298 | 0.6408 | -0.3592 | -1.1847 | -0.83 | 1.47 | 0.4604 | 19789 | 0 | 0 |
| ZB tick-v1 | 2411 | 731/731 | 3.298 | 0.6335 | -4.3359 | -14.3007 | -9.22 | 1.42 | 0.3550 | 19789 | 0 | 0 |
| ZN + F primary | 1957 | 734/734 | 2.666 | 1.4532 | 0.4532 | 1.2083 | 1.63 | 5.05 | 0.4645 | 15997 | 0 | 0 |
| ZN + F 3 RT | 245 | 734/734 | 0.334 | 2.4007 | 1.4007 | 0.4675 | 1.00 | 1.71 | 0.5102 | 2003 | 0 | 0 |
| ZN + F later entry | 1957 | 734/734 | 2.666 | 1.2184 | 0.2184 | 0.5824 | 0.83 | 4.44 | 0.4711 | 15997 | 0 | 0 |
| ZN + F tick-v1 | 1957 | 734/734 | 2.666 | 1.4532 | -2.7748 | -7.3981 | -8.60 | 5.05 | 0.3439 | 15997 | 0 | 0 |

Worst day 2016-02-05, -200.7486 RT. Best day 2016-01-08, 2.86% of positive daily net. Best event-overlap trade 24.6974 RT, 0.23% of positive trade net.
Daily net mean without the best 1% of trades -1.4168 RT. Daily net P&L correlation with the root's daily return 0.1277.

Daily net mean in RT after omitting each tuning year.

| Omitted year | Net/day |
| --- | --- |
| 2016 | -1.2479 |
| 2017 | 0.9842 |
| 2018 | 0.9044 |

Forecast deciles on all scored ZN decisions.

| Decile | Decisions | Realized mean (yield bp) |
| --- | --- | --- |
| 1 | 5285 | -0.0279 |
| 2 | 5285 | -0.0060 |
| 3 | 5285 | -0.0095 |
| 4 | 5285 | -0.0039 |
| 5 | 5285 | 0.0088 |
| 6 | 5285 | 0.0042 |
| 7 | 5285 | 0.0036 |
| 8 | 5285 | 0.0181 |
| 9 | 5284 | 0.0134 |
| 10 | 5284 | 0.0231 |

Priced primary trades by decision hour, New York time.

| Hour | Trades | Gross RT | Net RT |
| --- | --- | --- | --- |
| 08:00 | 177 | 260.2567 | 83.2567 |
| 09:00 | 325 | 479.2627 | 154.2627 |
| 10:00 | 386 | 270.4793 | -115.5207 |
| 11:00 | 336 | 291.2105 | -44.7895 |
| 12:00 | 257 | 331.7510 | 74.7510 |
| 13:00 | 444 | 366.8973 | -77.1027 |
| 14:00 | 209 | 291.2399 | 82.2399 |

Primary trade-aligned signed cumulative move in 2016-2018.

| Minutes from entry | Trades with mark | Gross mean RT | 95% lower | 95% upper |
| --- | --- | --- | --- | --- |
| -30 | 2134 | 2.7895 | 1.3987 | 4.0594 |
| -25 | 2134 | 2.8611 | 1.6466 | 3.9639 |
| -20 | 2134 | 2.7237 | 1.7385 | 3.6349 |
| -15 | 2134 | 3.3266 | 2.4205 | 4.1864 |
| -10 | 2134 | 3.8862 | 3.0944 | 4.6344 |
| -5 | 2134 | 3.4665 | 2.9596 | 4.0185 |
| 0 | 2134 | 0.0000 | 0.0000 | 0.0000 |
| 5 | 2134 | 0.5962 | 0.2474 | 0.9594 |
| 10 | 2134 | 0.9222 | 0.4813 | 1.3991 |
| 15 | 2134 | 1.0736 | 0.5172 | 1.6491 |
| 20 | 2134 | 0.8179 | 0.1987 | 1.4329 |
| 25 | 2134 | 0.8494 | 0.1166 | 1.6036 |
| 30 | 2134 | 0.5937 | -0.2518 | 1.4675 |
| 35 | 2134 | 0.6759 | -0.2422 | 1.6157 |
| 40 | 2134 | 0.6343 | -0.3632 | 1.6505 |
| 45 | 2134 | 0.7079 | -0.3743 | 1.8056 |

Top 15 inputs by loss in ZN pooled IC after permutation.

| Input | Mean IC drop | SD across shuffles |
| --- | --- | --- |
| to_auction | 0.003109 | 0.000333 |
| ret_ZB_5m | 0.002394 | 0.001284 |
| since_auction | 0.002312 | 0.001574 |
| ret_ZB_60m | 0.002235 | 0.001017 |
| resid_zn_60m | 0.002137 | 0.001242 |
| ret_ES_60m | 0.002103 | 0.000559 |
| pos_day_range | 0.001997 | 0.001912 |
| ret_ZT_sprev15 | 0.001763 | 0.000570 |
| ret_6E_s0820 | 0.001599 | 0.000517 |
| ret_GC_s0820 | 0.001429 | 0.000646 |
| ret_CL_15m | 0.001089 | 0.000678 |
| ret_ES_5m | 0.001064 | 0.001051 |
| on_range_bp | 0.000874 | 0.000567 |
| since_bls | 0.000816 | 0.000691 |
| ret_ZT_s0820 | 0.000717 | 0.000359 |

Standardised ZN matrix hashes.

| Year | SHA-256, float32 | SHA-256, rounded to six decimals |
| --- | --- | --- |
| 2016 | `7021faa9e50043d2b5b0e93a6ba1574a71c0c40d289e386203ac72fa11d12aa1` | `ef1dec41e64d52769545d3a02f95b71fd60abab71017335ee2293e4d61886853` |
| 2017 | `6c19986f46c8256023d60b3ba7860d7a83eafbfc0b6737c49531f07d8a2e70a7` | `c13fb8d83a98e6706eef5cf4709afe5544e1905c20b9a315605f3b6313883e72` |
| 2018 | `f2a4961dd1646ec3cab541935fa6de7b70d6829d9e5ff0ebf553093af9ced6a2` | `efea26188724683ab5f85fc8bb87bc73b1e8762510a5a8f8f8059c9d41283fd4` |

## 30-minute target

Maximum pooled IC selects **M2, 300**. Cells show Spearman IC (bootstrap t). M1 values are penalty multipliers of training row count. M2 values are iteration counts.

| Model | Value | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- | --- |
| M1 | 1 | 0.01400 (0.97) | 0.00165 (0.12) | 0.02535 (1.76) | 0.01382 (1.67) |
| M1 | 10 | 0.01357 (0.94) | 0.00913 (0.69) | 0.02074 (1.47) | 0.01486 (1.86) |
| M1 | 100 | 0.01317 (0.92) | 0.01298 (1.03) | 0.02009 (1.43) | 0.01433 (1.69) |
| M1 | 1000 | 0.01313 (0.92) | 0.01359 (1.09) | 0.02009 (1.44) | 0.00871 (0.90) |
| M1 | 10000 | 0.01312 (0.92) | 0.01366 (1.09) | 0.02009 (1.44) | 0.00302 (0.31) |
| M2 | 100 | 0.03074 (2.17) | -0.00330 (-0.23) | 0.03052 (2.06) | 0.02067 (2.43) |
| M2 | 300 | 0.03495 (2.21) | 0.00969 (0.66) | 0.02283 (1.42) | 0.02326 (2.57) |
| M2 | 1000 | 0.02251 (1.41) | 0.02361 (1.64) | 0.02099 (1.31) | 0.02225 (2.48) |

Selected pipeline by target. The ZF and ZB rows use the same selected configuration.

| Target | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- |
| ZN | 0.03495 (2.21) | 0.00969 (0.66) | 0.02283 (1.42) | 0.02326 (2.57) |
| ZF | 0.04220 (2.83) | 0.01518 (1.07) | 0.03550 (2.53) | 0.03273 (3.80) |
| ZB | 0.01910 (1.26) | -0.01926 (-1.22) | 0.02304 (1.59) | 0.00801 (0.89) |
| ZN + F | 0.03034 (2.01) | 0.02335 (1.71) | 0.01445 (0.91) | 0.02266 (2.63) |

RT is one round trip for the target root. P&L days are complete daily P&L observations over eligible tuning days. Turnover is USD DV01 of orders per eligible day.

| Rule | Trades | P&L days | Trades/day | Gross/trade RT | Net/trade RT | Net/day RT | Net NW t | Gross NW t | Net hit rate | Turnover | Missed entries | Unpriced exits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ZN primary | 1380 | 734/734 | 1.880 | 1.0896 | 0.0896 | 0.1685 | 0.19 | 2.33 | 0.4732 | 11281 | 0 | 0 |
| ZN 3 RT | 1089 | 734/734 | 1.484 | 1.3265 | 0.3265 | 0.4845 | 0.61 | 2.41 | 0.4757 | 8902 | 0 | 0 |
| ZN later entry | 1380 | 734/734 | 1.880 | 0.7796 | -0.2204 | -0.4143 | -0.47 | 1.63 | 0.4696 | 11281 | 0 | 0 |
| ZN tick-v1 | 1380 | 734/734 | 1.880 | 1.0896 | -3.1363 | -5.8966 | -6.43 | 2.33 | 0.3667 | 11281 | 0 | 0 |
| ZF primary | 1259 | 734/734 | 1.715 | 1.6174 | 0.6174 | 1.0590 | 0.93 | 2.42 | 0.4805 | 10292 | 0 | 0 |
| ZF 3 RT | 1724 | 734/734 | 2.349 | 1.1461 | 0.1461 | 0.3432 | 0.26 | 2.01 | 0.4797 | 14093 | 0 | 0 |
| ZF later entry | 1259 | 734/734 | 1.715 | 1.8249 | 0.8249 | 1.4149 | 1.21 | 2.66 | 0.4837 | 10292 | 0 | 0 |
| ZF tick-v1 | 1259 | 734/734 | 1.715 | 1.6174 | -3.4053 | -5.8410 | -4.97 | 2.42 | 0.4003 | 10292 | 0 | 0 |
| ZB primary | 1510 | 731/731 | 2.066 | 0.9893 | -0.0107 | -0.0221 | -0.02 | 1.53 | 0.4728 | 12394 | 0 | 0 |
| ZB 3 RT | 2322 | 731/731 | 3.176 | 1.0954 | 0.0954 | 0.3031 | 0.17 | 1.89 | 0.4724 | 19059 | 0 | 0 |
| ZB later entry | 1510 | 731/731 | 2.066 | 0.8873 | -0.1127 | -0.2327 | -0.17 | 1.31 | 0.4702 | 12394 | 0 | 0 |
| ZB tick-v1 | 1510 | 731/731 | 2.066 | 0.9893 | -3.9703 | -8.2012 | -5.99 | 1.53 | 0.4093 | 12394 | 0 | 0 |
| ZN + F primary | 1132 | 734/734 | 1.542 | 1.4568 | 0.4568 | 0.7045 | 0.92 | 2.89 | 0.4673 | 9253 | 0 | 0 |
| ZN + F 3 RT | 968 | 734/734 | 1.319 | 1.9730 | 0.9730 | 1.2832 | 1.72 | 3.36 | 0.4824 | 7913 | 0 | 0 |
| ZN + F later entry | 1132 | 734/734 | 1.542 | 1.1591 | 0.1591 | 0.2453 | 0.32 | 2.27 | 0.4567 | 9253 | 0 | 0 |
| ZN + F tick-v1 | 1132 | 734/734 | 1.542 | 1.4568 | -2.7621 | -4.2598 | -5.22 | 2.89 | 0.3684 | 9253 | 0 | 0 |

Worst day 2016-09-02, -155.7617 RT. Best day 2016-02-08, 2.87% of positive daily net. Best event-overlap trade 106.6100 RT, 1.16% of positive trade net.
Daily net mean without the best 1% of trades -1.1443 RT. Daily net P&L correlation with the root's daily return 0.1287.

Daily net mean in RT after omitting each tuning year.

| Omitted year | Net/day |
| --- | --- |
| 2016 | -0.5917 |
| 2017 | -0.0378 |
| 2018 | 1.1331 |

Forecast deciles on all scored ZN decisions.

| Decile | Decisions | Realized mean (yield bp) |
| --- | --- | --- |
| 1 | 5285 | -0.0554 |
| 2 | 5285 | -0.0039 |
| 3 | 5285 | 0.0123 |
| 4 | 5285 | -0.0083 |
| 5 | 5285 | -0.0031 |
| 6 | 5285 | 0.0086 |
| 7 | 5285 | 0.0143 |
| 8 | 5285 | -0.0012 |
| 9 | 5284 | 0.0381 |
| 10 | 5284 | 0.0461 |

Priced primary trades by decision hour, New York time.

| Hour | Trades | Gross RT | Net RT |
| --- | --- | --- | --- |
| 08:00 | 100 | 179.2907 | 79.2907 |
| 09:00 | 183 | 418.8477 | 235.8477 |
| 10:00 | 201 | -112.6339 | -313.6339 |
| 11:00 | 226 | 73.8184 | -152.1816 |
| 12:00 | 244 | 387.3454 | 143.3454 |
| 13:00 | 309 | 187.0189 | -121.9811 |
| 14:00 | 117 | 370.0044 | 253.0044 |

Primary trade-aligned signed cumulative move in 2016-2018.

| Minutes from entry | Trades with mark | Gross mean RT | 95% lower | 95% upper |
| --- | --- | --- | --- | --- |
| -30 | 1380 | 1.5196 | 0.1452 | 2.8279 |
| -25 | 1380 | 2.0011 | 0.6240 | 3.3207 |
| -20 | 1380 | 2.3413 | 1.0881 | 3.5432 |
| -15 | 1380 | 3.0766 | 2.0238 | 4.1158 |
| -10 | 1380 | 3.2213 | 2.2913 | 4.0892 |
| -5 | 1380 | 2.8131 | 2.2641 | 3.3477 |
| 0 | 1380 | 0.0000 | 0.0000 | 0.0000 |
| 5 | 1380 | 0.6165 | 0.1932 | 1.0178 |
| 10 | 1380 | 1.0492 | 0.4894 | 1.6505 |
| 15 | 1380 | 1.3592 | 0.5505 | 2.1847 |
| 20 | 1380 | 1.2234 | 0.4200 | 2.1078 |
| 25 | 1380 | 0.9290 | 0.0378 | 1.8860 |
| 30 | 1380 | 1.0896 | 0.1656 | 2.0243 |
| 35 | 1380 | 1.0694 | 0.1297 | 2.1423 |
| 40 | 1380 | 0.8995 | -0.1193 | 2.0191 |
| 45 | 1380 | 1.1686 | 0.1158 | 2.3248 |
| 50 | 1380 | 1.5402 | 0.3713 | 2.7479 |
| 55 | 1380 | 1.5136 | 0.3106 | 2.7580 |
| 60 | 1380 | 1.6016 | 0.2065 | 2.9692 |

Top 15 inputs by loss in ZN pooled IC after permutation.

| Input | Mean IC drop | SD across shuffles |
| --- | --- | --- |
| ret_ZB_5m | 0.002820 | 0.000443 |
| to_auction | 0.002581 | 0.001447 |
| ret_ZT_sprev15 | 0.002448 | 0.000850 |
| vol30_rel | 0.002370 | 0.000592 |
| since_bls | 0.002358 | 0.001444 |
| resid_zn_60m | 0.001915 | 0.001011 |
| ret_ES_5m | 0.001720 | 0.000763 |
| ret_CL_60m | 0.001658 | 0.000254 |
| ret_6E_s0820 | 0.001565 | 0.000889 |
| ret_ZF_sprev15 | 0.001446 | 0.000195 |
| ret_ZB_sprev15 | 0.001388 | 0.000609 |
| rv30_rel | 0.001343 | 0.000603 |
| ret_NQ_s0820 | 0.001246 | 0.000765 |
| ret_ES_s0820 | 0.000997 | 0.000159 |
| ret_ZB_15m | 0.000985 | 0.000116 |

Standardised ZN matrix hashes.

| Year | SHA-256, float32 | SHA-256, rounded to six decimals |
| --- | --- | --- |
| 2016 | `59bdc8e07b4497eaf61ef93ccf1d8e5b64990160464090a11c4dd5c4aadc2799` | `fcb3c8253f00b8af2792f3faaa15aed08982f8ba7d13a2aaab187b162c057816` |
| 2017 | `634d53840a55b39240a0d199d06fbdc1c9b435229df71f85b816b83923be71eb` | `ce9c75b544423c547344137b9569f449117262c8ef2c8105101d40cd9548c28d` |
| 2018 | `9be5d1e3a59cb4e745f1118be866f162682de5adf931d2fb181dc956c648700b` | `21ec4ec173e2fa4a2979dd11e589b64bc68dfee8c98ac4d2626c10e99497606f` |

## Readings

- **Bars and sample.** TA-SCAN front IDs use prior-session volume. Vendor timestamps are bar starts, so the close becomes available one minute later. For each traded root, session screening uses the roll flag or a changed front ID, then missing daytime data, last observed daytime close before 15:00 New York, then fewer than 360 of the 400 bars starting at 08:20-14:59. The early-close classification uses observed bars and could also flag an outage. Weekends are excluded from the calendar, including the extract's Sunday row. The first front session in the extract is 2010-06-08. Session screening defines the research sample with full-day coverage information. It would require a separately specified live eligibility rule.

- **Grid and flat cutoff.** The registration specifies both a 14:25 decision and 14:55 flat. At 30 minutes the 14:25 target ends at 14:56 after the required one-minute fill delay. That decision remains on the forecast grid and is ineligible for trades. The 30-minute rule's last eligible decision is 14:20. Positions are busy from the scheduled entry until the exit close and decisions during that interval are skipped. The entry and exit prices are the last completed closes as of their scheduled endpoints. The P&L diagnostics use priced trades. Turnover counts two orders of USD 3k DV01 per accepted entry and is averaged over all eligible days.

- **A and B.** Take the last completed close at or before each return endpoint. The registered `sprev15` is the explicit prior-session mark comparison, using the immediately preceding weekday front session's 15:00 as-of close and requiring the same front ID. All intraday returns and targets stay in one session and contract. Auxiliary-root rolls do not exclude the traded root's session. OLS uses an intercept and listwise-complete 5-minute rows pooled over the 60 prior eligible grid sessions. The residual subtracts the two slopes only. Parquet columns are in Databento price units. Treasury inputs use the registered durations and cross-asset inputs are log price bp.

- **C and E.** RV is the square root of the sum of 30 squared one-minute yield-bp returns. Volume sums the same 30 minutes. A minute without a bar carries the price and contributes zero volume. Both divide by the same-slot median of finite values over the preceding 20 eligible sessions. The range uses bar highs and lows, with 18:00-08:20 New York overnight and 08:20 to the decision during the day. Position is clipped to [0, 1] and a zero-width range gives a missing position. The overnight width is high/low - 1 in yield bp. The previous target is the most recent grid label whose scheduled exit is strictly before t. The session sum begins at 08:20 and accumulates as-of-close 5-minute returns.

- **D.** Read `time_et` for BLS, `closing_time_comp` for Note and Bond auctions with floating-rate notes excluded, `statement_et` for scheduled FOMC, and `closeTime` for outright Treasury bill, coupon and TIPS operations. A coincident event gives both distances zero. The event flag covers (t, t+h]. Month end counts intervening weekday Treasury front sessions, including screened-out dates and excluding the decision date. Refunding weeks start Monday and use nominal 10-year auctions in February, May, August and November. Historical schedules are treated as known. The extract does not carry vintage timestamps for announcements or changes.

- **F and replication.** Use timely OI from the preceding Treasury session's ZN front, or from the next contract in the dated volume schedule when the front has no live options. OI, definitions and the futures settlement must be available by 08:20 New York. Both inputs use the same live strikes within one point of that settlement. Gamma sums unsigned OI times Black-76 gamma from the latest timely IV for the series and the time from 08:20 to expiry. A series with no timely IV uses the latest fully published date's median ATM IV. Gamma is missing when there is no timely IV for the proxy. ZF and ZB refit the ZN-selected estimator and parameter with their own grid screen, target, C-state and E-history. A and B retain their registered roots and the curve residual remains a ZN input. Each replication uses its own root's desk round trip.

- **Transforms and inference.** CSV `n` counts finite raw inputs before imputation and `sd` is sample SD. Forward-filling happens on the decision grid within each session. Fit moments use only rows with available, matured training labels. The registered expanding train-fit winsor limits and population-SD z-scores avoid learning the distribution of the test year. Remaining missing z-scores are zero. Hashes use the canonical input order in `feature_order` and the entire standardised year grid in UTC order. The arrays are little-endian float32 in row-major order, with positive zero. A second hash encodes the same values rounded to six decimals as little-endian float64. A third hashes little-endian int64 decision UTC nanoseconds. Pooled IC is computed over all scored decisions. Bootstrap draws sample noncircular overlapping five-session blocks with replacement, truncating to the original session count and re-ranking all sampled observations with midranks. Bootstrap t is IC divided by the sample SD of 2,000 draws. Maximum pooled IC chooses the model. An exact tie takes the first registered grid entry. Decile ties are ordered by decision time to keep counts balanced. Permutation importance shuffles one standardised column within a predicted year, three times with a fixed seed and without refitting. It measures model reliance under these shuffles.

- **Economics and diagnostics.** Round-trip multiples use desk-v1 at USD 3k DV01 per order. The five-lag Newey-West t uses daily net with zero-trade sessions included. Hourly P&L is a sum attributed to the decision hour. Concentration shares use positive net P&L in the stated day or trade denominator. The later-entry sensitivity moves both fills by one bar and keeps the horizon, forecasts and thresholds fixed. The tick-v1 stress charges one contract tick from the library's static contracts table and USD 2.50 per contract, converted with the entry price and duration proxy. The trade-aligned path uses completed entries and as-of closes, with pointwise five-session-block 95% bands. Book-sleeve P&L and intraminute spread and depth are absent from the extract. Daily own-return correlations use the 08:20-15:00 move. The only OOS regime available in this round is 2016-2018.

Event calendar provenance comes from the frozen extract metadata. [BLS release archive](https://www.bls.gov/bls/news-release/empsit.htm), [Treasury auction query](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/), [FRBSF monetary policy event database](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/), [New York Fed Treasury operations](https://www.newyorkfed.org/markets/desk-operations/treasury-securities).

Reproduce from the worktree with `USTALPHA_DATA_DIR` set to the development extract.

```sh
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 uv run --locked python \
  research/signals/INTRA-1/codex/intra1.py
```
