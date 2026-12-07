# INTRA-2 round 1 · Codex

The development extract produced 1106 candidate calendar rows and 1095 eligible ZN events. **2016-2018 is seen and supplies no confirmatory evidence.**

| Year | Candidates | Kept |
|---:|---:|---:|
| 2010 | 76 | 76 |
| 2011 | 131 | 131 |
| 2012 | 128 | 126 |
| 2013 | 129 | 128 |
| 2014 | 129 | 126 |
| 2015 | 130 | 129 |
| 2016 | 128 | 126 |
| 2017 | 127 | 126 |
| 2018 | 128 | 127 |

The excluded rows were 2 `half_day`, 4 `missing_exit`, 2 `no_session`, 1 `overlap`, 2 `roll_day`.
20160912-1300-auction listed 9-Year 11-Month, 3-Year in source order. The first calendar row's term is used if eligible.

## Tuning IC grid

Each cell is Spearman IC (calendar-week bootstrap t). Full-model pooled IC chooses c.

| Hold min | Model | c | 2016 | 2017 | 2018 | Pooled |
|---:|---|---:|---:|---:|---:|---:|
| 15 | full | 0.001 | +0.1409 (+1.57) | +0.2501 (+2.34) | -0.0375 (-0.40) | +0.1196 (+2.09) |
| 15 | M0 | 0.001 | +0.0610 (+0.53) | -0.0983 (-0.82) | +0.0155 (+0.15) | -0.0035 (-0.06) |
| 15 | full | 0.01 | +0.1264 (+1.39) | +0.2465 (+2.25) | -0.0353 (-0.36) | +0.1102 (+1.89) |
| 15 | M0 | 0.01 | +0.0592 (+0.52) | -0.0983 (-0.82) | +0.0155 (+0.15) | -0.0043 (-0.07) |
| 15 | full | 0.1 | +0.0913 (+0.95) | +0.2291 (+2.08) | -0.0498 (-0.47) | +0.0811 (+1.36) |
| 15 | M0 | 0.1 | +0.0576 (+0.50) | -0.1053 (-0.89) | +0.0151 (+0.15) | -0.0077 (-0.13) |
| 15 | full | 1 | +0.0392 (+0.41) | +0.1854 (+1.84) | -0.0173 (-0.17) | +0.0495 (+0.86) |
| 15 | M0 | 1 | +0.0552 (+0.47) | -0.1338 (-1.19) | -0.0483 (-0.48) | -0.0279 (-0.48) |
| 15 | full | 10 | +0.0938 (+0.98) | -0.0416 (-0.36) | -0.0153 (-0.15) | +0.0029 (+0.05) |
| 15 | M0 | 10 | +0.0552 (+0.47) | -0.1338 (-1.19) | -0.0493 (-0.49) | -0.0515 (-0.90) |
| 30 | full | 0.001 | +0.2509 (+2.63) | +0.0773 (+0.72) | -0.1673 (-1.81) | +0.0719 (+1.21) |
| 30 | M0 | 0.001 | +0.0696 (+0.70) | +0.0209 (+0.18) | -0.0438 (-0.45) | +0.0203 (+0.35) |
| 30 | full | 0.01 | +0.2453 (+2.58) | +0.0635 (+0.58) | -0.1479 (-1.57) | +0.0704 (+1.19) |
| 30 | M0 | 0.01 | +0.0684 (+0.69) | +0.0209 (+0.18) | -0.0438 (-0.45) | +0.0196 (+0.34) |
| 30 | full | 0.1 | +0.2315 (+2.41) | +0.0420 (+0.37) | -0.0909 (-0.98) | +0.0707 (+1.21) |
| 30 | M0 | 0.1 | +0.0709 (+0.71) | +0.0151 (+0.13) | -0.0479 (-0.49) | +0.0189 (+0.33) |
| 30 | full | 1 | +0.2327 (+2.38) | +0.0044 (+0.04) | -0.0699 (-0.76) | +0.0673 (+1.15) |
| 30 | M0 | 1 | +0.0838 (+0.79) | -0.0379 (-0.35) | -0.0465 (-0.48) | -0.0060 (-0.11) |
| 30 | full | 10 | +0.1607 (+1.43) | -0.0841 (-0.74) | -0.0624 (-0.62) | -0.0121 (-0.20) |
| 30 | M0 | 10 | +0.0589 (+0.57) | -0.0510 (-0.48) | -0.0956 (-1.09) | -0.0274 (-0.47) |

## Selected ZN fits and trading rules

### 15 minutes

Selected c = 0.001. Pooled IC is +0.1196 against -0.0035 for M0 at the same c, a difference of +0.1231.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary | 379 | 330 | 179 | 59.7 | +1.801 | +0.801 | +0.378 | +0.434 | +0.535 | 50.3% |
| Stress 2x cost | 379 | 330 | 179 | 59.7 | +1.801 | -0.199 | -0.094 | -0.108 | -0.133 | 50.3% |
| Secondary 3x entry threshold | 379 | 330 | 210 | 70.0 | +2.273 | +1.273 | +0.705 | +0.810 | +0.991 | 50.0% |
| M0 primary | 379 | 330 | 177 | 59.0 | +1.093 | +0.093 | +0.044 | +0.050 | +0.065 | 48.6% |
| Primary on delay comparison sample | 378 | 329 | 178 | 59.3 | +1.811 | +0.811 | +0.382 | +0.439 | +0.539 | 50.6% |
| Entry and exit one minute later | 378 | 329 | 178 | 59.3 | +1.387 | +0.387 | +0.182 | +0.210 | +0.290 | 49.4% |

Primary gross mean is +0.977 RT per event-day with NW t +1.208. The trade-level gross NW t is +1.259.

| Slice | Events | Trades | IC | Net/trade RT | Net/day RT | NW t |
|---|---:|---:|---:|---:|---:|---:|
| auction | 201 | 100 | -0.0008 | +1.239 | +0.616 | +1.420 |
| bls | 154 | 60 | +0.0965 | -0.375 | -0.146 | -0.119 |
| fomc | 24 | 19 | +0.1530 | +2.207 | +1.747 | +0.385 |
| 2016 | 126 | 67 | +0.1409 | +3.732 | +2.213 | +1.426 |
| 2017 | 126 | 57 | +0.2501 | +1.507 | +0.774 | +0.706 |
| 2018 | 127 | 55 | -0.0375 | -3.502 | -1.817 | -1.355 |

| Forecast quintile | Events | Mean forecast yield bp | Mean realized yield bp |
|---:|---:|---:|---:|
| 1 | 76 | -0.444 | -0.188 |
| 2 | 76 | -0.229 | -0.056 |
| 3 | 76 | -0.150 | -0.145 |
| 4 | 76 | -0.038 | -0.002 |
| 5 | 75 | +0.280 | +0.139 |

Best day 2016-08-16, +78.171 RT. Worst day 2016-02-05, -77.980 RT. Best event 20160816-0830-bls, +78.171 RT. Best-day and best-event shares of positive pooled net in percent are +54.5 and +54.5. Excluding the five best days gives -0.483 RT per day with NW t -0.683.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best 1% of trades flattened | 379 | 330 | 177 | 59.0 | +0.946 | -0.054 | -0.025 | -0.029 | -0.037 | 49.7% |
| Excluding 2016 | 253 | 217 | 112 | 56.0 | +0.047 | -0.953 | -0.422 | -0.492 | -0.552 | 43.8% |
| Excluding 2017 | 253 | 219 | 122 | 61.0 | +1.471 | +0.471 | +0.227 | +0.262 | +0.243 | 48.4% |
| Excluding 2018 | 252 | 224 | 124 | 62.0 | +3.709 | +2.709 | +1.333 | +1.500 | +1.558 | 58.1% |

### 30 minutes

Selected c = 0.001. Pooled IC is +0.0719 against +0.0203 for M0 at the same c, a difference of +0.0516.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary | 379 | 330 | 186 | 62.0 | +2.942 | +1.942 | +0.953 | +1.095 | +1.141 | 49.5% |
| Stress 2x cost | 379 | 330 | 186 | 62.0 | +2.942 | +0.942 | +0.462 | +0.531 | +0.556 | 49.5% |
| Secondary 3x entry threshold | 379 | 330 | 262 | 87.3 | +2.604 | +1.604 | +1.109 | +1.273 | +1.222 | 50.4% |
| M0 primary | 379 | 330 | 175 | 58.3 | +1.514 | +0.514 | +0.237 | +0.272 | +0.264 | 50.3% |
| Primary on delay comparison sample | 377 | 328 | 185 | 61.7 | +2.917 | +1.917 | +0.941 | +1.081 | +1.116 | 49.2% |
| Entry and exit one minute later | 377 | 328 | 185 | 61.7 | +2.494 | +1.494 | +0.733 | +0.842 | +0.881 | 46.5% |

Primary gross mean is +1.658 RT per event-day with NW t +1.719. The trade-level gross NW t is +1.696.

| Slice | Events | Trades | IC | Net/trade RT | Net/day RT | NW t |
|---|---:|---:|---:|---:|---:|---:|
| auction | 201 | 100 | +0.0285 | +0.488 | +0.243 | +0.417 |
| bls | 154 | 65 | +0.0557 | +0.703 | +0.297 | +0.205 |
| fomc | 24 | 21 | +0.4591 | +12.704 | +11.116 | +1.650 |
| 2016 | 126 | 64 | +0.2509 | +8.577 | +4.858 | +2.613 |
| 2017 | 126 | 65 | +0.0773 | +0.468 | +0.274 | +0.169 |
| 2018 | 127 | 57 | -0.1673 | -3.827 | -2.058 | -2.375 |

| Forecast quintile | Events | Mean forecast yield bp | Mean realized yield bp |
|---:|---:|---:|---:|
| 1 | 76 | -0.745 | -0.134 |
| 2 | 76 | -0.341 | -0.143 |
| 3 | 76 | -0.193 | +0.002 |
| 4 | 76 | -0.034 | -0.078 |
| 5 | 75 | +0.299 | +0.290 |

Best day 2016-04-27, +80.189 RT. Worst day 2016-02-05, -67.483 RT. Best event 20160427-1400-fomc, +80.189 RT. Best-day and best-event shares of positive pooled net in percent are +22.2 and +22.2. Excluding the five best days gives +0.054 RT per day with NW t +0.062.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best 1% of trades flattened | 379 | 330 | 184 | 61.3 | +2.101 | +1.101 | +0.535 | +0.614 | +0.677 | 48.9% |
| Excluding 2016 | 253 | 217 | 122 | 61.0 | -0.538 | -1.538 | -0.742 | -0.865 | -0.907 | 44.3% |
| Excluding 2017 | 253 | 219 | 121 | 60.5 | +3.734 | +2.734 | +1.308 | +1.511 | +1.278 | 48.8% |
| Excluding 2018 | 252 | 224 | 129 | 64.5 | +5.491 | +4.491 | +2.299 | +2.587 | +2.014 | 55.0% |

## Frozen ZF and ZB replications

| Root | Hold min | c | Events | 2016 IC | 2017 IC | 2018 IC | Pooled IC | Bootstrap t | M0 IC | Trades/year | Net/trade RT | Net/day RT | NW t | 2x net/trade RT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZF | 15 | 0.001 | 370 | +0.1758 | +0.2808 | +0.0317 | +0.1528 | +2.827 | -0.0155 | 60.3 | +1.996 | +1.118 | +1.038 | +0.996 |
| ZF | 30 | 0.001 | 370 | +0.2532 | +0.0852 | -0.0151 | +0.1238 | +2.210 | +0.0356 | 60.7 | +3.118 | +1.757 | +1.398 | +2.118 |
| ZB | 15 | 0.001 | 371 | +0.1796 | +0.0398 | -0.0677 | +0.0621 | +1.102 | -0.0080 | 55.3 | +4.948 | +2.543 | +1.858 | +3.948 |
| ZB | 30 | 0.001 | 371 | +0.1854 | +0.0241 | -0.1566 | +0.0309 | +0.541 | -0.0267 | 58.7 | +3.723 | +2.029 | +1.235 | +2.723 |

[Replication breakdowns and annual fits](results.json) include root-specific attrition, both rules, stress, slicing and coefficients.

## ZN impulse by development regime

Mean cumulative yield bp from the e-30 bar close with pointwise 95% week-bootstrap bands.

| Bar start relative to e | Training n | Training mean [95% band] | Tuning n | Tuning mean [95% band] |
|---:|---:|---:|---:|---:|
| -30 | 715 | +0.000 [+0.000, +0.000] | 378 | +0.000 [+0.000, +0.000] |
| -15 | 713 | +0.003 [-0.034, +0.042] | 378 | +0.003 [-0.050, +0.056] |
| -5 | 714 | +0.024 [-0.032, +0.082] | 378 | +0.016 [-0.054, +0.084] |
| -1 | 715 | +0.030 [-0.041, +0.097] | 378 | +0.009 [-0.062, +0.077] |
| 0 | 715 | +0.035 [-0.128, +0.201] | 378 | +0.016 [-0.117, +0.147] |
| 1 | 715 | +0.010 [-0.160, +0.192] | 378 | +0.017 [-0.131, +0.165] |
| 2 | 715 | +0.008 [-0.166, +0.183] | 378 | +0.014 [-0.134, +0.162] |
| 5 | 715 | -0.018 [-0.198, +0.175] | 378 | -0.036 [-0.200, +0.129] |
| 10 | 715 | -0.054 [-0.238, +0.138] | 376 | -0.041 [-0.216, +0.128] |
| 17 | 715 | -0.095 [-0.285, +0.105] | 378 | -0.036 [-0.221, +0.140] |
| 25 | 712 | -0.212 [-0.418, -0.001] | 378 | +0.004 [-0.176, +0.184] |
| 32 | 715 | -0.211 [-0.432, +0.000] | 378 | +0.001 [-0.179, +0.187] |
| 40 | 713 | -0.206 [-0.435, +0.014] | 377 | -0.013 [-0.210, +0.181] |
| 45 | 715 | -0.216 [-0.449, +0.011] | 378 | -0.019 [-0.217, +0.178] |

## Annual ZN coefficients

Coefficients map standardized inputs to the event-type-scaled target. Full-precision values, training label cutoffs and type scales are in [results.json](results.json).

### 15 minutes

| Coefficient | Full 2016 | Full 2017 | Full 2018 | M0 2016 | M0 2017 | M0 2018 |
|---|---:|---:|---:|---:|---:|---:|
| Training events | 716 | 842 | 968 | 716 | 842 | 968 |
| Intercept | -0.091469 | -0.096492 | -0.093110 | -0.091469 | -0.096492 | -0.093110 |
| `rx_ZN` | +0.035165 | -0.069706 | -0.192788 | +0.013358 | +0.022332 | +0.022678 |
| `rx_ZT` | -0.074321 | -0.204993 | -0.160343 | — | — | — |
| `rx_ZF` | +0.227248 | +0.459580 | +0.488269 | — | — | — |
| `rx_ZB` | -0.186130 | -0.080482 | -0.105430 | — | — | — |
| `rx_ZN_abs` | +0.178269 | +0.118278 | +0.099136 | — | — | — |
| `agree_TFN` | +0.018774 | +0.011135 | +0.002427 | — | — | — |
| `twist_TB` | +0.028480 | +0.093849 | +0.068628 | — | — | — |
| `vol_rx_rel` | -0.080707 | -0.060409 | -0.068569 | — | — | — |
| `rx_ES` | +0.114800 | +0.109328 | +0.099336 | — | — | — |
| `rx_NQ` | -0.044910 | -0.063172 | -0.050610 | — | — | — |
| `rx_CL` | +0.054240 | +0.059747 | +0.048536 | — | — | — |
| `rx_GC` | +0.132918 | +0.135260 | +0.147586 | — | — | — |
| `rx_6E` | +0.020467 | +0.033221 | +0.047970 | — | — | — |
| `rx_6J` | -0.183791 | -0.175550 | -0.170688 | — | — | — |
| `pre30_ZN` | -0.006439 | -0.019686 | -0.023110 | — | — | — |
| `presett_ZN` | -0.017845 | -0.026906 | -0.020460 | — | — | — |
| `pre30_ES` | +0.046295 | +0.061052 | +0.064703 | — | — | — |
| `rv60_rel` | +0.036725 | +0.037207 | +0.026699 | — | — | — |
| `on_range_bp` | -0.043632 | -0.021094 | -0.016722 | — | — | — |
| `is_bls` | +0.037023 | +0.043366 | +0.044612 | — | — | — |
| `is_auction` | -0.021808 | -0.026680 | -0.031991 | — | — | — |
| `is_fomc` | -0.029882 | -0.032706 | -0.024318 | — | — | — |
| `is_nfp` | -0.084485 | -0.026085 | -0.004530 | — | — | — |
| `is_cpi` | +0.039667 | +0.052725 | +0.038802 | — | — | — |
| `auc_tenor_y` | +0.038215 | +0.066144 | +0.076694 | — | — | — |
| `auc_reopen` | +0.028264 | +0.004032 | -0.006464 | — | — | — |
| `fomc_sep` | +0.183426 | +0.180991 | +0.177070 | — | — | — |
| `fomc_pc` | -0.163019 | -0.166596 | -0.157530 | — | — | — |
| `n_prior_events` | +0.012136 | -0.000288 | -0.014652 | — | — | — |
| `rx_ZN_x_bls` | -0.070049 | -0.132622 | -0.046293 | — | — | — |
| `rx_ZN_x_auction` | +0.020263 | +0.002751 | +0.042962 | — | — | — |
| `rx_ZN_x_fomc` | +0.008400 | -0.018597 | +0.015978 | — | — | — |

- Full 2016 standardized matrix SHA-256 `fe64d87f575b9f96b8fa9ce58d3966a8f24c0baa9d8c14fdc6eebd6f9421fc8d`.
- Full 2017 standardized matrix SHA-256 `52169e16a615acaa1564a8921304e1f57d4851c98236462b6e4d10bc80d3cd6b`.
- Full 2018 standardized matrix SHA-256 `b6625506ad8d8da8eed02545a0d9eed1295ea2ad8d858d6ab948af884a79442c`.

### 30 minutes

| Coefficient | Full 2016 | Full 2017 | Full 2018 | M0 2016 | M0 2017 | M0 2018 |
|---|---:|---:|---:|---:|---:|---:|
| Training events | 716 | 842 | 968 | 716 | 842 | 968 |
| Intercept | -0.138549 | -0.132594 | -0.114390 | -0.138549 | -0.132594 | -0.114390 |
| `rx_ZN` | -0.418288 | -0.425126 | -0.631534 | +0.048912 | +0.044109 | +0.043911 |
| `rx_ZT` | -0.242563 | -0.319348 | -0.249059 | — | — | — |
| `rx_ZF` | +0.445047 | +0.566901 | +0.642706 | — | — | — |
| `rx_ZB` | +0.114451 | +0.157877 | +0.077559 | — | — | — |
| `rx_ZN_abs` | +0.090730 | +0.063691 | +0.014692 | — | — | — |
| `agree_TFN` | +0.038790 | +0.043683 | +0.041139 | — | — | — |
| `twist_TB` | +0.176331 | +0.220794 | +0.177539 | — | — | — |
| `vol_rx_rel` | -0.049089 | -0.042708 | -0.036614 | — | — | — |
| `rx_ES` | +0.044903 | +0.115573 | +0.069433 | — | — | — |
| `rx_NQ` | -0.047859 | -0.147530 | -0.101523 | — | — | — |
| `rx_CL` | +0.060442 | +0.080561 | +0.086487 | — | — | — |
| `rx_GC` | +0.123596 | +0.148085 | +0.134432 | — | — | — |
| `rx_6E` | +0.037626 | +0.049794 | +0.073118 | — | — | — |
| `rx_6J` | -0.109579 | -0.102820 | -0.095120 | — | — | — |
| `pre30_ZN` | -0.038774 | -0.059733 | -0.065939 | — | — | — |
| `presett_ZN` | +0.015679 | +0.006756 | +0.006617 | — | — | — |
| `pre30_ES` | +0.023223 | +0.039193 | +0.038641 | — | — | — |
| `rv60_rel` | +0.026992 | +0.025294 | +0.018001 | — | — | — |
| `on_range_bp` | -0.021930 | -0.007389 | -0.006363 | — | — | — |
| `is_bls` | +0.064319 | +0.066377 | +0.065653 | — | — | — |
| `is_auction` | -0.050491 | -0.044106 | -0.043891 | — | — | — |
| `is_fomc` | -0.026024 | -0.043349 | -0.042331 | — | — | — |
| `is_nfp` | -0.165552 | -0.134896 | -0.064280 | — | — | — |
| `is_cpi` | +0.036012 | +0.038479 | +0.026488 | — | — | — |
| `auc_tenor_y` | +0.074229 | +0.077336 | +0.088261 | — | — | — |
| `auc_reopen` | +0.000523 | -0.004254 | -0.018687 | — | — | — |
| `fomc_sep` | +0.154848 | +0.158038 | +0.153236 | — | — | — |
| `fomc_pc` | -0.167453 | -0.154125 | -0.138049 | — | — | — |
| `n_prior_events` | -0.014040 | -0.002896 | -0.008211 | — | — | — |
| `rx_ZN_x_bls` | +0.193198 | +0.136126 | +0.251976 | — | — | — |
| `rx_ZN_x_auction` | +0.090235 | +0.080062 | +0.150927 | — | — | — |
| `rx_ZN_x_fomc` | +0.046857 | +0.023487 | +0.069445 | — | — | — |

- Full 2016 standardized matrix SHA-256 `fe64d87f575b9f96b8fa9ce58d3966a8f24c0baa9d8c14fdc6eebd6f9421fc8d`.
- Full 2017 standardized matrix SHA-256 `52169e16a615acaa1564a8921304e1f57d4851c98236462b6e4d10bc80d3cd6b`.
- Full 2018 standardized matrix SHA-256 `b6625506ad8d8da8eed02545a0d9eed1295ea2ad8d858d6ab948af884a79442c`.

## Readings

- The [registration](../README.md) governs the build. The calibrated period 2016-2018 is seen
  and supplies no confirmatory evidence. The shared calendar, bars and fixed-size desk-cost
  extract are the only study inputs. The referenced sister study and sleeve outputs were outside
  this independent build. The FOMC-1, AUC-1 and OPS-1 daily correlations remain open.
  [Signal research process](../../PROCESS.md)
- Candidate rows are the five registered BLS codes at 08:30, 13:00 nominal Note and Bond auctions,
  and scheduled FOMC statements timed by the extract. Auction `kind` preserves the calendar term.
  The tenor converts the stated remaining years and months to decimal years. The first calendar
  row wins a tie at a shared auction minute. Both calendar rows retain the canonical identifier in
  `events.csv`, with the second marked as an overlap if both have usable bars. For same-day counts
  and reaction-volume history the calendar counts that identifier once.
- All market lookups use UTC close timestamps. From an event at e, the reaction starts at the
  close of e-1 and ends at the close of e+1, the decision. Fill at the close of e+2 and exit at the
  close of e+2+h. The 14:59 limit refers to the exit bar's start. The qualifying 14:59 bar closes
  at 15:00. The event audit and the two horizons use the same sample, requiring both exact exit
  bars. For overlap the longer holding window governs. An earlier exit and later fill can share
  a close. The first applicable exclusion is missing session, roll, half day, late exit, missing
  reaction, missing fill, missing exit, then overlap. The half-day proxy is the absence of any
  same-day front bar closing at or after 15:00 in the frozen extract. It is an eligibility check
  on historical coverage, with no role in an input or a forecast. The roll schedule chooses the
  front by the previous session's volume.
  [Volume-front construction](../../../../src/ustalpha/data/reference.py)
- A rates move is the inverse simple price return multiplied by 10,000 and divided by the
  registered duration. The registration's displayed price-return formula omits the inverse
  sign specified by its yield target and the brief. A positive forecast shorts the futures, so gross
  P&L in yield-bp-equivalent units is forecast sign x realized yield change. A long earns minus
  the yield change. Cross-asset inputs use log price returns x 10,000.
- Reaction volume sums the starts e and e+1. Its denominator is the median available volume of
  the preceding 20 calendar events of the same type, independent of label and trade eligibility.
  RV is the square root of the sum of squared one-minute log returns across 61 closes from e-60
  through e. Interior no-print minutes use the last close of that session, with exact first and
  last closes required. The ratio uses the median available RV from the prior 20 listed sessions
  at the same New York time. Both medians use the available history during warm-up. The overnight
  range converts the ratio of the observed session high and low from 18:00 up to the 08:20 close.
- `presett_ZN` uses the exact 15:00 close of the immediately preceding listed session and requires
  the same contract. It is the registered return across two sessions. Missing same-contract marks
  leave it undefined. The count of prior events includes strictly earlier scheduled event minutes
  of any registered type, including dates with missing data. BLS other is represented by `is_bls`
  with both `is_nfp` and `is_cpi` equal to zero, using the brief's canonical column set.
- Other-root feature endpoints can carry the most recent completed bar of that session forward
  to the requested endpoint. The raw CSV moments are before that carry, with `n` counting finite
  observations, `n_kept` counting all kept rows and `sd` using n-1. The final column measures the
  share still missing before standardization. Agreement and twist propagate missing constituents.
- Each fit uses only the expanding pre-year training window to estimate linear 1% and 99%
  quantiles, clipped means and population input SDs. Constant training inputs are centered with
  scale one. Unavailable standardized inputs become zero. Annual expansion follows the
  registration and freezes the transform for a whole predicted year. Training target scales
  are sample SDs by event type. They are multiplied back into fitted and held-out forecasts.
- The selected c maximizes pooled signed tuning IC separately for each horizon. An exact tie goes
  to the larger c. M0 is shown at the selected c and across the registered grid. Spearman uses
  average ranks, recomputed in each of 2,000 resamples of complete observed Monday-to-Sunday New
  York weeks with RNG seed 20261207. The bootstrap t is IC divided by the sample SD of those
  draws. Forecast quintiles have equal counts up to rounding, with time-order ties.
- The primary threshold uses each fit's median absolute training forecast in yield bp. Money is
  normalized by the applicable root's two desk orders at USD 3k DV01. The stress doubles the
  deducted cost on each original trade. The secondary rule uses three round trips as its entry
  threshold and deducts one round trip. Flat eligible events contribute zero. Event-day sums are
  ordered by New York day and Newey-West uses five event-day lags. Hit rate is the fraction of
  trades with positive net P&L. Concentration shares divide by total net only when it is positive.
  The best 1% of trades is rounded up and those trades count as flat in that diagnostic.
- ZF and ZB reuse the ZN feature panel, calendar sample, clock and selected c. Each re-estimates the
  annual model with its own signed yield label, duration, event-type target SD and fixed-size
  desk cost on the root's own eligible intersection. This diagnoses a different traded tenor
  with the same inputs. One-bar-later sensitivity holds positions and holding lengths fixed on
  the common exact-bar sample. The extract supplies OHLCV, so event-minute spread and depth are
  unmeasured. The cost double is the registered execution stress.
- The standardized matrix hashes include the canonical feature order, ordered event IDs and
  their out-of-sample standardized inputs rounded to 12 decimals. The input to SHA-256 is UTF-8
  CSV with a header, LF line endings and 12 decimal places. The impulse diagnostic averages ZN
  yield changes from the e-30 bar close on kept events with both endpoints. The 95% pointwise
  bands resample calendar weeks. Impulse offsets label bar starts, so e+2 is the registered fill.

Reproduce with `uv run --locked python research/signals/INTRA-2/codex/intra2.py` and
`USTALPHA_DATA_DIR` pointing to the frozen development extract.
