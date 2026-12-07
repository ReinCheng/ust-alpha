# INTRA-1 round 1 development results

**2016-2018 is seen tuning data and provides no confirmatory evidence.** No holdout was read. The choices below are provisional pending agreement with the independent build. The registration defines the timing, model grid and choice rule. [INTRA-1 pre-registration](../README.md)

Block F is a secondary refit at the ZN-selected configuration.

| Block F input | 2016-2018 sessions with a value |
| --- | --- |
| zn_oi_near | 681 |
| zn_call_minus_put_oi_near | 681 |
| zn_oi_gamma_near | 121 |

## Session screen

| Root | Extract sessions | Kept | Roll | Half day | Low coverage | Weekend | No daytime bars |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ZN | 2203 | 2101 | 34 | 56 | 11 | 1 | 0 |
| ZF | 2203 | 2095 | 34 | 57 | 16 | 1 | 0 |
| ZB | 2203 | 2095 | 34 | 56 | 17 | 1 | 0 |

`grid_counts.csv` gives the annual decision and label counts. `matrix_summary.csv` gives ZN raw-input summaries for each horizon and year.

## 15-minute target

Maximum pooled IC selects **M2, 1000**. Cells show Spearman IC (bootstrap t). M1 values are penalty multipliers of training row count. M2 values are iteration counts.

| Model | Value | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- | --- |
| M1 | 1 | 0.01018 (0.91) | 0.01228 (1.14) | 0.02576 (2.48) | 0.01576 (2.43) |
| M1 | 10 | 0.01045 (0.92) | 0.02045 (2.09) | 0.02521 (2.50) | 0.01805 (2.94) |
| M1 | 100 | 0.01191 (1.08) | 0.02376 (2.54) | 0.02585 (2.54) | 0.01822 (2.87) |
| M1 | 1000 | 0.01221 (1.11) | 0.02411 (2.59) | 0.02602 (2.54) | 0.01020 (1.41) |
| M1 | 10000 | 0.01225 (1.12) | 0.02414 (2.59) | 0.02603 (2.54) | 0.00780 (1.07) |
| M2 | 100 | 0.02512 (2.44) | 0.01036 (1.06) | 0.01715 (1.79) | 0.01770 (2.97) |
| M2 | 300 | 0.02547 (2.50) | 0.00777 (0.81) | 0.02023 (2.01) | 0.01828 (3.07) |
| M2 | 1000 | 0.02189 (2.44) | 0.01362 (1.22) | 0.02254 (2.28) | 0.01972 (3.43) |

Selected pipeline by target. The ZF and ZB rows use the same selected configuration.

| Target | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- |
| ZN | 0.02189 (2.44) | 0.01362 (1.22) | 0.02254 (2.28) | 0.01972 (3.43) |
| ZF | 0.02842 (2.87) | 0.01361 (1.18) | 0.03458 (3.30) | 0.02660 (4.30) |
| ZB | 0.01953 (2.01) | 0.01110 (0.96) | 0.02129 (2.38) | 0.01684 (2.85) |
| ZN + F | 0.01674 (1.79) | 0.03002 (2.73) | 0.02116 (1.96) | 0.02265 (3.75) |

RT is one round trip for the target root. P&L days are complete daily P&L observations over eligible tuning days. Turnover is USD DV01 of orders per eligible day.

| Rule | Trades | P&L days | Trades/day | Gross/trade RT | Net/trade RT | Net/day RT | Net NW t | Gross NW t | Net hit rate | Turnover | Missed entries | Unpriced exits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ZN primary | 2139 | 733/734 | 2.914 | 0.8307 | -0.1693 | -0.4937 | -0.61 | 2.89 | 0.4537 | 17485 | 3 | 1 |
| ZN 3 RT | 1197 | 734/734 | 1.631 | 0.9933 | -0.0067 | -0.0110 | -0.02 | 2.32 | 0.4553 | 9785 | 1 | 0 |
| ZN later entry | 2141 | 732/734 | 2.917 | 0.6405 | -0.3595 | -1.0541 | -1.34 | 2.30 | 0.4540 | 17501 | 0 | 2 |
| ZN tick-v1 | 2139 | 733/734 | 2.914 | 0.8307 | -3.3882 | -9.8826 | -10.63 | 2.89 | 0.3204 | 17485 | 3 | 1 |
| ZF primary | 2041 | 728/734 | 2.781 | 1.3313 | 0.3313 | 0.9094 | 0.95 | 3.75 | 0.4776 | 16684 | 6 | 6 |
| ZF 3 RT | 1938 | 729/734 | 2.640 | 1.4065 | 0.4065 | 1.1262 | 1.21 | 3.99 | 0.4827 | 15842 | 3 | 5 |
| ZF later entry | 2034 | 727/734 | 2.771 | 1.3017 | 0.3017 | 0.8865 | 1.02 | 4.08 | 0.4731 | 16627 | 9 | 7 |
| ZF tick-v1 | 2041 | 728/734 | 2.781 | 1.3313 | -3.6887 | -10.2240 | -9.04 | 3.75 | 0.3740 | 16684 | 6 | 6 |
| ZB primary | 2409 | 728/731 | 3.295 | 1.0250 | 0.0250 | 0.0854 | 0.05 | 2.12 | 0.4630 | 19773 | 7 | 3 |
| ZB 3 RT | 3221 | 727/731 | 4.406 | 0.7963 | -0.2037 | -0.7927 | -0.47 | 2.10 | 0.4625 | 26438 | 14 | 4 |
| ZB later entry | 2404 | 721/731 | 3.289 | 0.9053 | -0.0947 | -0.2362 | -0.15 | 1.98 | 0.4683 | 19732 | 10 | 10 |
| ZB tick-v1 | 2409 | 728/731 | 3.295 | 1.0250 | -3.9377 | -12.9905 | -7.90 | 2.12 | 0.3628 | 19773 | 7 | 3 |
| ZN + F primary | 1989 | 733/734 | 2.710 | 0.8448 | -0.1552 | -0.4373 | -0.64 | 3.29 | 0.4567 | 16259 | 2 | 1 |
| ZN + F 3 RT | 1134 | 733/734 | 1.545 | 1.1173 | 0.1173 | 0.1651 | 0.25 | 2.55 | 0.4748 | 9270 | 1 | 1 |
| ZN + F later entry | 1989 | 732/734 | 2.710 | 0.6074 | -0.3926 | -1.0665 | -1.62 | 2.48 | 0.4529 | 16259 | 1 | 2 |
| ZN + F tick-v1 | 1989 | 733/734 | 2.710 | 0.8448 | -3.3847 | -9.1878 | -10.43 | 3.29 | 0.3290 | 16259 | 2 | 1 |

Worst day 2016-09-02, -117.8443 RT. Best day 2016-01-27, 2.62% of positive daily net. Best event-overlap trade 24.6974 RT, 0.23% of positive trade net.
Daily net mean without the best 1% of trades -2.1100 RT. Daily net P&L correlation with the root's daily return 0.0776.

Daily net mean in RT after omitting each tuning year.

| Omitted year | Net/day |
| --- | --- |
| 2016 | -0.4872 |
| 2017 | -0.5115 |
| 2018 | -0.4823 |

Forecast deciles on all scored ZN decisions.

| Decile | Decisions | Realized mean (yield bp) |
| --- | --- | --- |
| 1 | 5253 | -0.0258 |
| 2 | 5253 | -0.0208 |
| 3 | 5253 | -0.0037 |
| 4 | 5253 | 0.0045 |
| 5 | 5253 | 0.0036 |
| 6 | 5252 | -0.0016 |
| 7 | 5252 | 0.0124 |
| 8 | 5252 | 0.0170 |
| 9 | 5252 | 0.0259 |
| 10 | 5252 | 0.0135 |

Priced primary trades by decision hour, New York time.

| Hour | Trades | Gross RT | Net RT |
| --- | --- | --- | --- |
| 08:00 | 182 | 2.8955 | -179.1045 |
| 09:00 | 346 | 338.4934 | -7.5066 |
| 10:00 | 407 | 360.0713 | -46.9287 |
| 11:00 | 360 | 74.9652 | -285.0348 |
| 12:00 | 282 | 334.7778 | 52.7778 |
| 13:00 | 356 | 443.9233 | 87.9233 |
| 14:00 | 205 | 220.9906 | 15.9906 |

Primary trade-aligned signed cumulative move in 2016-2018.

| Minutes from entry | Trades with mark | Gross mean RT | 95% lower | 95% upper |
| --- | --- | --- | --- | --- |
| -30 | 2135 | 3.0730 | 1.6823 | 4.4088 |
| -25 | 2139 | 2.9635 | 1.7391 | 4.0807 |
| -20 | 2137 | 2.5456 | 1.4904 | 3.5413 |
| -15 | 2137 | 3.1774 | 2.2251 | 4.1217 |
| -10 | 2133 | 3.1824 | 2.4122 | 3.9199 |
| -5 | 2138 | 2.5606 | 2.0774 | 3.0224 |
| 0 | 2139 | 0.0000 | 0.0000 | 0.0000 |
| 5 | 2136 | 0.6572 | 0.3083 | 1.0455 |
| 10 | 2137 | 0.8167 | 0.3297 | 1.3466 |
| 15 | 2138 | 0.8307 | 0.3189 | 1.3914 |
| 20 | 2134 | 0.8257 | 0.2252 | 1.4549 |
| 25 | 2137 | 0.6783 | 0.0378 | 1.3814 |
| 30 | 2136 | 0.5986 | -0.1258 | 1.3796 |
| 35 | 2137 | 0.6675 | -0.1863 | 1.5929 |
| 40 | 2137 | 0.7273 | -0.2135 | 1.7249 |
| 45 | 2133 | 0.9779 | -0.0801 | 2.0742 |

Top 15 inputs by loss in ZN pooled IC after permutation.

| Input | Mean IC drop | SD across shuffles |
| --- | --- | --- |
| to_auction | 0.003184 | 0.000363 |
| pos_day_range | 0.002740 | 0.001966 |
| ret_ES_60m | 0.002667 | 0.001010 |
| resid_zn_60m | 0.002595 | 0.000868 |
| ret_ES_15m | 0.002223 | 0.000251 |
| since_auction | 0.002006 | 0.001049 |
| ret_ZF_sprev15 | 0.001985 | 0.000913 |
| ret_ZN_sprev15 | 0.001820 | 0.000695 |
| ret_ZB_15m | 0.001790 | 0.000611 |
| ret_ZT_s0820 | 0.001642 | 0.000160 |
| ret_ZN_15m | 0.001521 | 0.000766 |
| ret_6E_s0820 | 0.001495 | 0.000967 |
| ret_6E_60m | 0.001451 | 0.000756 |
| ret_CL_15m | 0.001415 | 0.001027 |
| ret_GC_s0820 | 0.001308 | 0.000588 |

Standardised ZN matrix hashes.

| Year | SHA-256, float32 | SHA-256, rounded to six decimals |
| --- | --- | --- |
| 2016 | `fd903b95f0c6253b4da4da9c5e3fb137cb941e18db806904e3e879fcdf590bac` | `387b90059004f4105559b0dd62821d290cce9eb5e704c8356f787454565fb569` |
| 2017 | `86ed5f199f243ed59b3cc732d2cac79aca339a49f875140ccdf8b3a3055a31ec` | `05f2a0b4ca60a60f7cb96fffd0bbb9445b24041a9beaaae1f9625a0ad7194805` |
| 2018 | `05368a8fefd62ceb9f9ec4db809dcccd5c09f1816e92ee6ef8efee050225aadc` | `592d76b7cd7787df4a7f96775e78e1773302fa09662c969e0eb7a188c301b9d2` |

## 30-minute target

Maximum pooled IC selects **M2, 300**. Cells show Spearman IC (bootstrap t). M1 values are penalty multipliers of training row count. M2 values are iteration counts.

| Model | Value | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- | --- |
| M1 | 1 | 0.01398 (0.90) | -0.00002 (-0.00) | 0.02895 (1.98) | 0.01458 (1.69) |
| M1 | 10 | 0.01327 (0.88) | 0.00720 (0.55) | 0.02205 (1.54) | 0.01463 (1.79) |
| M1 | 100 | 0.01283 (0.86) | 0.01075 (0.86) | 0.02081 (1.47) | 0.01352 (1.57) |
| M1 | 1000 | 0.01276 (0.86) | 0.01134 (0.91) | 0.02070 (1.47) | 0.00671 (0.69) |
| M1 | 10000 | 0.01275 (0.86) | 0.01139 (0.92) | 0.02071 (1.47) | 0.00221 (0.23) |
| M2 | 100 | 0.03059 (2.04) | -0.00394 (-0.26) | 0.04004 (2.83) | 0.02306 (2.62) |
| M2 | 300 | 0.03240 (2.09) | 0.01525 (1.04) | 0.03320 (2.21) | 0.02706 (3.07) |
| M2 | 1000 | 0.02031 (1.29) | 0.02919 (1.92) | 0.02905 (1.91) | 0.02565 (2.84) |

Selected pipeline by target. The ZF and ZB rows use the same selected configuration.

| Target | 2016 | 2017 | 2018 | pooled |
| --- | --- | --- | --- | --- |
| ZN | 0.03240 (2.09) | 0.01525 (1.04) | 0.03320 (2.21) | 0.02706 (3.07) |
| ZF | 0.04472 (2.99) | 0.01873 (1.26) | 0.04222 (2.88) | 0.03644 (4.11) |
| ZB | 0.02097 (1.48) | -0.01319 (-0.82) | 0.03439 (2.46) | 0.01389 (1.58) |
| ZN + F | 0.03163 (2.30) | 0.02860 (1.88) | 0.01913 (1.33) | 0.02678 (3.22) |

RT is one round trip for the target root. P&L days are complete daily P&L observations over eligible tuning days. Turnover is USD DV01 of orders per eligible day.

| Rule | Trades | P&L days | Trades/day | Gross/trade RT | Net/trade RT | Net/day RT | Net NW t | Gross NW t | Net hit rate | Turnover | Missed entries | Unpriced exits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ZN primary | 1435 | 730/734 | 1.955 | 1.1369 | 0.1369 | 0.2352 | 0.27 | 2.47 | 0.4843 | 11730 | 4 | 4 |
| ZN 3 RT | 1161 | 732/734 | 1.582 | 1.5858 | 0.5858 | 0.9227 | 1.14 | 3.02 | 0.4953 | 9490 | 1 | 2 |
| ZN later entry | 1436 | 730/734 | 1.956 | 0.7583 | -0.2417 | -0.3144 | -0.37 | 1.89 | 0.4658 | 11738 | 1 | 4 |
| ZN tick-v1 | 1435 | 730/734 | 1.955 | 1.1369 | -3.0915 | -6.0579 | -6.52 | 2.47 | 0.3599 | 11730 | 4 | 4 |
| ZF primary | 1321 | 724/734 | 1.800 | 1.4160 | 0.4160 | 0.7604 | 0.69 | 2.28 | 0.4783 | 10798 | 3 | 10 |
| ZF 3 RT | 1802 | 723/734 | 2.455 | 1.4574 | 0.4574 | 1.1566 | 0.81 | 2.47 | 0.4796 | 14730 | 10 | 11 |
| ZF later entry | 1323 | 728/734 | 1.802 | 1.5222 | 0.5222 | 0.9630 | 0.89 | 2.49 | 0.4715 | 10815 | 5 | 6 |
| ZF tick-v1 | 1321 | 724/734 | 1.800 | 1.4160 | -3.6028 | -6.4886 | -5.86 | 2.28 | 0.4012 | 10798 | 3 | 10 |
| ZB primary | 1483 | 722/731 | 2.029 | 0.9488 | -0.0512 | -0.1221 | -0.09 | 1.37 | 0.4661 | 12172 | 15 | 9 |
| ZB 3 RT | 2322 | 723/731 | 3.176 | 1.5916 | 0.5916 | 1.7414 | 1.15 | 3.20 | 0.4823 | 19059 | 16 | 8 |
| ZB later entry | 1484 | 723/731 | 2.030 | 0.5524 | -0.4476 | -0.8219 | -0.59 | 0.86 | 0.4709 | 12181 | 7 | 8 |
| ZB tick-v1 | 1483 | 722/731 | 2.029 | 0.9488 | -4.0096 | -8.1424 | -5.83 | 1.37 | 0.3996 | 12172 | 15 | 9 |
| ZN + F primary | 1190 | 732/734 | 1.621 | 1.4816 | 0.4816 | 0.8063 | 0.99 | 2.93 | 0.4798 | 9728 | 1 | 2 |
| ZN + F 3 RT | 1009 | 732/734 | 1.375 | 1.6124 | 0.6124 | 0.9554 | 1.16 | 2.77 | 0.4965 | 8248 | 1 | 2 |
| ZN + F later entry | 1189 | 731/734 | 1.620 | 1.1731 | 0.1731 | 0.3109 | 0.42 | 2.54 | 0.4696 | 9719 | 1 | 3 |
| ZN + F tick-v1 | 1190 | 732/734 | 1.621 | 1.4816 | -2.7434 | -4.3970 | -5.06 | 2.93 | 0.3813 | 9728 | 1 | 2 |

Worst day 2016-09-02, -143.3524 RT. Best day 2016-02-08, 3.23% of positive daily net. Best event-overlap trade 110.2642 RT, 1.18% of positive trade net.
Daily net mean without the best 1% of trades -1.1553 RT. Daily net P&L correlation with the root's daily return 0.0758.

Daily net mean in RT after omitting each tuning year.

| Omitted year | Net/day |
| --- | --- |
| 2016 | -0.2032 |
| 2017 | 0.2760 |
| 2018 | 0.6321 |

Forecast deciles on all scored ZN decisions.

| Decile | Decisions | Realized mean (yield bp) |
| --- | --- | --- |
| 1 | 5253 | -0.0564 |
| 2 | 5253 | -0.0109 |
| 3 | 5253 | -0.0048 |
| 4 | 5252 | 0.0031 |
| 5 | 5252 | -0.0069 |
| 6 | 5252 | 0.0083 |
| 7 | 5252 | 0.0061 |
| 8 | 5252 | 0.0293 |
| 9 | 5252 | 0.0408 |
| 10 | 5252 | 0.0378 |

Priced primary trades by decision hour, New York time.

| Hour | Trades | Gross RT | Net RT |
| --- | --- | --- | --- |
| 08:00 | 101 | 115.9947 | 14.9947 |
| 09:00 | 183 | 252.4004 | 69.4004 |
| 10:00 | 239 | 56.5748 | -182.4252 |
| 11:00 | 226 | 159.1091 | -66.8909 |
| 12:00 | 233 | 357.0279 | 124.0279 |
| 13:00 | 319 | 361.2898 | 42.2898 |
| 14:00 | 130 | 324.5700 | 194.5700 |

Primary trade-aligned signed cumulative move in 2016-2018.

| Minutes from entry | Trades with mark | Gross mean RT | 95% lower | 95% upper |
| --- | --- | --- | --- | --- |
| -30 | 1432 | 0.5446 | -0.7550 | 1.8855 |
| -25 | 1435 | 1.1318 | -0.1234 | 2.3608 |
| -20 | 1432 | 1.7605 | 0.6194 | 2.8557 |
| -15 | 1434 | 2.2751 | 1.2917 | 3.2910 |
| -10 | 1432 | 2.6642 | 1.7915 | 3.5343 |
| -5 | 1432 | 2.5800 | 2.0265 | 3.1611 |
| 0 | 1435 | 0.0000 | 0.0000 | 0.0000 |
| 5 | 1432 | 0.6998 | 0.2748 | 1.1484 |
| 10 | 1433 | 1.0655 | 0.4890 | 1.6723 |
| 15 | 1433 | 1.1716 | 0.5338 | 1.8496 |
| 20 | 1429 | 0.6763 | -0.0464 | 1.4510 |
| 25 | 1434 | 1.0334 | 0.2518 | 1.9410 |
| 30 | 1431 | 1.1369 | 0.2923 | 2.0722 |
| 35 | 1435 | 1.1638 | 0.3128 | 2.1528 |
| 40 | 1432 | 1.1293 | 0.1274 | 2.1995 |
| 45 | 1434 | 1.3426 | 0.2986 | 2.5191 |
| 50 | 1432 | 1.6567 | 0.5227 | 2.8900 |
| 55 | 1430 | 1.6159 | 0.3756 | 2.9532 |
| 60 | 1431 | 2.1166 | 0.8229 | 3.4993 |

Top 15 inputs by loss in ZN pooled IC after permutation.

| Input | Mean IC drop | SD across shuffles |
| --- | --- | --- |
| to_auction | 0.003142 | 0.000571 |
| since_bls | 0.002625 | 0.001164 |
| ret_ZF_sprev15 | 0.002602 | 0.000415 |
| ret_NQ_s0820 | 0.002592 | 0.001047 |
| ret_ZB_5m | 0.002504 | 0.000422 |
| ret_ZB_sprev15 | 0.002338 | 0.000973 |
| ret_ZT_s0820 | 0.002283 | 0.000298 |
| since_auction | 0.001886 | 0.001804 |
| ret_ES_5m | 0.001704 | 0.000986 |
| ret_CL_60m | 0.001692 | 0.000243 |
| resid_zn_60m | 0.001636 | 0.001319 |
| vol30_rel | 0.001527 | 0.000833 |
| ret_ZB_15m | 0.001323 | 0.000349 |
| ret_GC_s0820 | 0.001322 | 0.000883 |
| rv30_rel | 0.001286 | 0.000419 |

Standardised ZN matrix hashes.

| Year | SHA-256, float32 | SHA-256, rounded to six decimals |
| --- | --- | --- |
| 2016 | `a8b317f808855ee3b728cf88fc791bb0d1a9ce0101cedbd268ae789b4831f9ae` | `5d21bf70aff5fddf8e9a170b05b4ba343c91bc18566348cc3c45ce3810adbb0e` |
| 2017 | `5f1b79604bf7e224c35524420bb791f3adcdff6fcbbf7f857a6fc235ee62330c` | `d147a9fd764cefd7cb27f3dc43e0bbc68febd834ac23702bec7657bc5069409b` |
| 2018 | `40abff0821504fe7ab4f354eb75cd719824a09e42729c32ac7eee6ca0a6a78a5` | `d61106c96326cb446a0009825854db32b37f3ac4ef49b0a88a7f4b334ddfe5fd` |

## Readings

- **Bars and sample.** TA-SCAN front IDs use prior-session volume. Vendor timestamps are bar starts, so the close becomes available one minute later. For each traded root, session screening uses the roll flag or a changed front ID, then missing daytime data, last observed daytime close before 15:00 New York, then fewer than 360 of the 400 bars starting at 08:20-14:59. The early-close classification uses observed bars and could also flag an outage. Weekends are excluded from the calendar, including the extract's Sunday row. The first front session in the extract is 2010-06-08. Session screening defines the research sample with full-day coverage information. It would require a separately specified live eligibility rule.

- **Grid and flat cutoff.** The registration specifies both a 14:25 decision and 14:55 flat. At 30 minutes the 14:25 target ends at 14:56 after the required one-minute fill delay. That decision remains on the forecast grid and is ineligible for trades. The 30-minute rule's last eligible decision is 14:20. Positions are busy from the scheduled entry until the exit close and decisions during that interval are skipped. Exact entry and exit bars are required for labels. An absent entry close is an unfilled attempt. An absent exit close leaves the trade unpriced and disables new entries that day. Such days are omitted from daily P&L inference. Per-trade economics and hourly sums use priced trades. Turnover counts two orders of USD 3k DV01 per accepted entry and is averaged over all eligible days.

- **A and B.** Use exact close endpoints within one session. The registered `sprev15` is the explicit prior-session mark comparison, using the immediately preceding weekday front session's exact 15:00 close and requiring the same front ID. All intraday returns and targets stay in one session and contract. Auxiliary-root rolls do not exclude the traded root's session. OLS uses an intercept and listwise-complete 5-minute rows pooled over the 60 prior eligible grid sessions. The residual subtracts the two slopes only. Parquet columns are in Databento price units. Treasury inputs use the registered durations and cross-asset inputs are log price bp.

- **C and E.** RV is the square root of the sum of 30 squared one-minute yield-bp returns. Volume sums the 30 completed one-minute bars. Both require complete windows and divide by the same-slot median of finite values over the preceding 20 eligible sessions. The range uses bar highs and lows, with 18:00-08:20 New York overnight and 08:20 to the decision during the day. Position is clipped to [0, 1] and a zero-width range gives a missing position. The overnight width is high/low - 1 in yield bp. The previous target is the most recent grid label whose scheduled exit is strictly before t. The session sum begins at 08:20 and accumulates completed, observed 5-minute returns.

- **D.** The registered 08:30 BLS, 13:00 coupon and 14:00 scheduled FOMC clocks are applied literally. Some auction and FOMC source rows have historical off-clock times. Fed Treasury operations use recorded close times for outright Treasury bills, nominal coupons and TIPS. A coincident event gives both distances zero. The README specifies events in the next h minutes, so the flag covers (t, t+h]. The worker brief extends this to t+1+h. Every event in the extract falls on the five-minute grid, so both readings yield the same flags here. Month end counts intervening weekday Treasury front sessions, including screened-out dates and excluding the decision date. Refunding weeks start Monday and use nominal 10-year auctions in February, May, August and November. Historical schedules are treated as known. The extract does not carry vintage timestamps for announcements or changes.

- **F and replication.** Block F uses first-published option OI on the previous Treasury session's ZN front, for live options within one price point of its settlement. The OI, definition and settlement each must be available by today's 08:20 New York. Total OI and calls less puts sum the timely rows. The gamma proxy sums unsigned OI times undiscounted Black-76 gamma, using only matching expiries with a published prior-session ATM IV by the same cutoff. Many IV snapshots arrive later, leaving gamma missing on those days. There is no carry from older sessions. ZF and ZB refit the ZN-selected estimator and parameter with their own grid screen, target, C-state and E-history. A and B retain their registered roots and the curve residual remains a ZN input. Each replication uses its own root's desk round trip.

- **Transforms and inference.** CSV `n` counts finite raw inputs before imputation and `sd` is sample SD. Forward-filling happens on the decision grid within each session. Fit moments use only rows with exact, matured training labels. The registered expanding train-fit winsor limits and population-SD z-scores avoid learning the distribution of the test year. Remaining missing z-scores are zero. Hashes use the canonical input order in `feature_order` and the entire standardised year grid in UTC order. The arrays are little-endian float32 in row-major order, with positive zero. A second hash encodes the same values rounded to six decimals as little-endian float64. A third hashes little-endian int64 decision UTC nanoseconds. Pooled IC is computed over all scored decisions. Bootstrap draws sample noncircular overlapping five-session blocks with replacement, truncating to the original session count and re-ranking all sampled observations with midranks. Bootstrap t is IC divided by the sample SD of 2,000 draws. Maximum pooled IC chooses the model. An exact tie takes the first registered grid entry. Decile ties are ordered by decision time to keep counts balanced. Permutation importance shuffles one standardised column within a predicted year, three times with a fixed seed and without refitting. It measures model reliance under these shuffles.

- **Economics and diagnostics.** Round-trip multiples use desk-v1 at USD 3k DV01 per order. The five-lag Newey-West t uses daily net with zero-trade sessions included. Hourly P&L is a sum attributed to the decision hour. Concentration shares use positive net P&L in the stated day or trade denominator. The later-entry sensitivity moves both fills by one bar and keeps the horizon, forecasts and thresholds fixed. The tick-v1 stress charges one contract tick from the library's static contracts table and USD 2.50 per contract, converted with the entry price and duration proxy. The trade-aligned path uses completed entries and exact available closes, with pointwise five-session-block 95% bands. Book-sleeve P&L and intraminute spread and depth are absent from the extract. Daily own-return correlations use the 08:20-15:00 move. The only OOS regime available in this round is 2016-2018.

Event calendar provenance comes from the frozen extract metadata. [BLS release archive](https://www.bls.gov/bls/news-release/empsit.htm), [Treasury auction query](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/), [FRBSF monetary policy event database](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/), [New York Fed Treasury operations](https://www.newyorkfed.org/markets/desk-operations/treasury-securities).

Reproduce from the worktree with `USTALPHA_DATA_DIR` set to the development extract.

```sh
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 uv run --locked python \
  research/signals/INTRA-1/codex/intra1.py
```
