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
| 15 | full | 0.001 | +0.1404 (+1.56) | +0.2470 (+2.31) | -0.0332 (-0.35) | +0.1184 (+2.06) |
| 15 | M0 | 0.001 | +0.0614 (+0.54) | -0.0976 (-0.81) | +0.0155 (+0.15) | -0.0032 (-0.05) |
| 15 | full | 0.01 | +0.1262 (+1.39) | +0.2420 (+2.20) | -0.0339 (-0.34) | +0.1082 (+1.85) |
| 15 | M0 | 0.01 | +0.0604 (+0.53) | -0.0978 (-0.81) | +0.0155 (+0.15) | -0.0041 (-0.07) |
| 15 | full | 0.1 | +0.0932 (+0.97) | +0.2255 (+2.05) | -0.0505 (-0.48) | +0.0800 (+1.34) |
| 15 | M0 | 0.1 | +0.0576 (+0.50) | -0.1053 (-0.89) | +0.0157 (+0.15) | -0.0070 (-0.12) |
| 15 | full | 1 | +0.0391 (+0.41) | +0.1828 (+1.80) | -0.0177 (-0.17) | +0.0500 (+0.86) |
| 15 | M0 | 1 | +0.0552 (+0.47) | -0.1338 (-1.19) | -0.0483 (-0.48) | -0.0277 (-0.47) |
| 15 | full | 10 | +0.0921 (+0.97) | -0.0434 (-0.38) | -0.0104 (-0.10) | +0.0036 (+0.06) |
| 15 | M0 | 10 | +0.0552 (+0.47) | -0.1338 (-1.19) | -0.0493 (-0.49) | -0.0516 (-0.90) |
| 30 | full | 0.001 | +0.2523 (+2.65) | +0.0765 (+0.71) | -0.1656 (-1.79) | +0.0714 (+1.20) |
| 30 | M0 | 0.001 | +0.0683 (+0.69) | +0.0209 (+0.18) | -0.0438 (-0.45) | +0.0200 (+0.35) |
| 30 | full | 0.01 | +0.2503 (+2.62) | +0.0650 (+0.60) | -0.1478 (-1.58) | +0.0717 (+1.21) |
| 30 | M0 | 0.01 | +0.0685 (+0.69) | +0.0209 (+0.18) | -0.0438 (-0.45) | +0.0203 (+0.35) |
| 30 | full | 0.1 | +0.2315 (+2.42) | +0.0446 (+0.39) | -0.0911 (-0.99) | +0.0717 (+1.22) |
| 30 | M0 | 0.1 | +0.0718 (+0.72) | +0.0151 (+0.13) | -0.0479 (-0.49) | +0.0190 (+0.33) |
| 30 | full | 1 | +0.2364 (+2.44) | +0.0053 (+0.04) | -0.0721 (-0.79) | +0.0687 (+1.17) |
| 30 | M0 | 1 | +0.0842 (+0.79) | -0.0379 (-0.35) | -0.0465 (-0.48) | -0.0060 (-0.11) |
| 30 | full | 10 | +0.1609 (+1.44) | -0.0845 (-0.74) | -0.0615 (-0.62) | -0.0115 (-0.19) |
| 30 | M0 | 10 | +0.0589 (+0.57) | -0.0510 (-0.48) | -0.0956 (-1.09) | -0.0274 (-0.47) |

## Selected ZN fits and trading rules

### 15 minutes

Selected c = 0.001. Pooled IC is +0.1184 against -0.0032 for M0 at the same c, a difference of +0.1217.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary | 379 | 330 | 180 | 60.0 | +1.862 | +0.862 | +0.409 | +0.470 | +0.576 | 50.0% |
| Stress 2x cost | 379 | 330 | 180 | 60.0 | +1.862 | -0.138 | -0.066 | -0.075 | -0.092 | 50.0% |
| Secondary 3x entry threshold | 379 | 330 | 209 | 69.7 | +2.427 | +1.427 | +0.787 | +0.904 | +1.100 | 50.7% |
| M0 primary | 379 | 330 | 177 | 59.0 | +1.093 | +0.093 | +0.044 | +0.050 | +0.065 | 48.6% |
| Primary on delay comparison sample | 378 | 329 | 179 | 59.7 | +1.872 | +0.872 | +0.413 | +0.475 | +0.580 | 50.3% |
| Entry and exit one minute later | 378 | 329 | 179 | 59.7 | +1.409 | +0.409 | +0.194 | +0.222 | +0.307 | 49.2% |

Primary gross mean is +1.016 RT per event-day with NW t +1.250. The trade-level gross NW t is +1.286.

| Slice | Events | Trades | IC | Net/trade RT | Net/day RT | NW t |
|---|---:|---:|---:|---:|---:|---:|
| auction | 201 | 102 | -0.0010 | +1.643 | +0.834 | +1.912 |
| bls | 154 | 59 | +0.1017 | -0.922 | -0.353 | -0.287 |
| fomc | 24 | 19 | +0.1478 | +2.207 | +1.747 | +0.385 |
| 2016 | 126 | 65 | +0.1404 | +3.546 | +2.040 | +1.319 |
| 2017 | 126 | 57 | +0.2470 | +1.507 | +0.774 | +0.706 |
| 2018 | 127 | 58 | -0.0332 | -2.779 | -1.521 | -1.076 |

| Forecast quintile | Events | Mean forecast yield bp | Mean realized yield bp |
|---:|---:|---:|---:|
| 1 | 76 | -0.443 | -0.196 |
| 2 | 76 | -0.229 | -0.025 |
| 3 | 76 | -0.150 | -0.166 |
| 4 | 76 | -0.039 | -0.004 |
| 5 | 75 | +0.280 | +0.139 |

Best day 2016-08-16, +78.171 RT. Worst day 2016-02-05, -77.980 RT. Best event 20160816-0830-bls, +78.171 RT. Best-day and best-event shares of positive pooled net in percent are +50.4 and +50.4. Excluding the five best days gives -0.446 RT per day with NW t -0.628.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best 1% of trades flattened | 379 | 330 | 178 | 59.3 | +1.013 | +0.013 | +0.006 | +0.007 | +0.009 | 49.4% |
| Excluding 2016 | 253 | 217 | 115 | 57.5 | +0.345 | -0.655 | -0.298 | -0.347 | -0.381 | 44.3% |
| Excluding 2017 | 253 | 219 | 123 | 61.5 | +1.563 | +0.563 | +0.274 | +0.316 | +0.290 | 48.0% |
| Excluding 2018 | 252 | 224 | 122 | 61.0 | +3.593 | +2.593 | +1.255 | +1.412 | +1.472 | 57.4% |

### 30 minutes

Selected c = 0.01. Pooled IC is +0.0717 against +0.0203 for M0 at the same c, a difference of +0.0514.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary | 379 | 330 | 188 | 62.7 | +2.715 | +1.715 | +0.851 | +0.977 | +1.038 | 48.9% |
| Stress 2x cost | 379 | 330 | 188 | 62.7 | +2.715 | +0.715 | +0.355 | +0.407 | +0.434 | 48.9% |
| Secondary 3x entry threshold | 379 | 330 | 258 | 86.0 | +2.373 | +1.373 | +0.934 | +1.073 | +1.044 | 50.4% |
| M0 primary | 379 | 330 | 176 | 58.7 | +1.406 | +0.406 | +0.188 | +0.216 | +0.210 | 50.0% |
| Primary on delay comparison sample | 377 | 328 | 187 | 62.3 | +2.689 | +1.689 | +0.838 | +0.963 | +1.014 | 48.7% |
| Entry and exit one minute later | 377 | 328 | 187 | 62.3 | +2.248 | +1.248 | +0.619 | +0.711 | +0.765 | 47.1% |

Primary gross mean is +1.547 RT per event-day with NW t +1.638. The trade-level gross NW t is +1.643.

| Slice | Events | Trades | IC | Net/trade RT | Net/day RT | NW t |
|---|---:|---:|---:|---:|---:|---:|
| auction | 201 | 102 | +0.0265 | +0.174 | +0.088 | +0.152 |
| bls | 154 | 65 | +0.0446 | +0.582 | +0.246 | +0.169 |
| fomc | 24 | 21 | +0.5017 | +12.704 | +11.116 | +1.650 |
| 2016 | 126 | 62 | +0.2503 | +7.922 | +4.347 | +2.379 |
| 2017 | 126 | 66 | +0.0650 | +0.391 | +0.232 | +0.143 |
| 2018 | 127 | 60 | -0.1478 | -3.243 | -1.835 | -2.054 |

| Forecast quintile | Events | Mean forecast yield bp | Mean realized yield bp |
|---:|---:|---:|---:|
| 1 | 76 | -0.736 | -0.153 |
| 2 | 76 | -0.335 | -0.066 |
| 3 | 76 | -0.200 | +0.027 |
| 4 | 76 | -0.046 | -0.210 |
| 5 | 75 | +0.286 | +0.339 |

Best day 2016-04-27, +80.189 RT. Worst day 2016-02-05, -67.483 RT. Best event 20160427-1400-fomc, +80.189 RT. Best-day and best-event shares of positive pooled net in percent are +24.9 and +24.9. Excluding the five best days gives -0.066 RT per day with NW t -0.078.

| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | Net/event RT | Net/day RT | NW t | Net hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Best 1% of trades flattened | 379 | 330 | 186 | 62.0 | +1.880 | +0.880 | +0.432 | +0.496 | +0.557 | 48.4% |
| Excluding 2016 | 253 | 217 | 126 | 63.0 | -0.339 | -1.339 | -0.667 | -0.778 | -0.812 | 45.2% |
| Excluding 2017 | 253 | 219 | 122 | 61.0 | +3.431 | +2.431 | +1.172 | +1.354 | +1.181 | 48.4% |
| Excluding 2018 | 252 | 224 | 128 | 64.0 | +5.039 | +4.039 | +2.051 | +2.308 | +1.825 | 53.1% |

## Frozen ZF and ZB replications

| Root | Hold min | c | Events | 2016 IC | 2017 IC | 2018 IC | Pooled IC | Bootstrap t | M0 IC | Trades/year | Net/trade RT | Net/day RT | NW t | 2x net/trade RT |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZF | 15 | 0.001 | 370 | +0.1769 | +0.2782 | +0.0316 | +0.1529 | +2.821 | -0.0160 | 60.0 | +2.273 | +1.267 | +1.179 | +1.273 |
| ZF | 30 | 0.01 | 370 | +0.2724 | +0.0786 | +0.0075 | +0.1332 | +2.330 | +0.0358 | 62.3 | +4.090 | +2.368 | +1.832 | +3.090 |
| ZB | 15 | 0.001 | 371 | +0.1812 | +0.0404 | -0.0665 | +0.0633 | +1.121 | -0.0078 | 56.0 | +4.502 | +2.342 | +1.677 | +3.502 |
| ZB | 30 | 0.01 | 371 | +0.2042 | +0.0198 | -0.1409 | +0.0400 | +0.689 | -0.0260 | 58.7 | +3.943 | +2.148 | +1.255 | +2.943 |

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
| Intercept | -0.091630 | -0.096662 | -0.093244 | -0.091630 | -0.096662 | -0.093244 |
| `rx_ZN` | +0.035735 | -0.067899 | -0.191252 | +0.013430 | +0.022442 | +0.022791 |
| `rx_ZT` | -0.073600 | -0.204735 | -0.159784 | — | — | — |
| `rx_ZF` | +0.226550 | +0.459151 | +0.487503 | — | — | — |
| `rx_ZB` | -0.183339 | -0.078508 | -0.103892 | — | — | — |
| `rx_ZN_abs` | +0.179445 | +0.118903 | +0.099763 | — | — | — |
| `agree_TFN` | +0.018810 | +0.011181 | +0.002427 | — | — | — |
| `twist_TB` | +0.028954 | +0.094434 | +0.069100 | — | — | — |
| `vol_rx_rel` | -0.080069 | -0.059769 | -0.068069 | — | — | — |
| `rx_ES` | +0.115505 | +0.110166 | +0.100207 | — | — | — |
| `rx_NQ` | -0.045694 | -0.064099 | -0.051569 | — | — | — |
| `rx_CL` | +0.054448 | +0.059776 | +0.048570 | — | — | — |
| `rx_GC` | +0.133877 | +0.136363 | +0.148481 | — | — | — |
| `rx_6E` | +0.020018 | +0.032967 | +0.047818 | — | — | — |
| `rx_6J` | -0.183684 | -0.175379 | -0.170594 | — | — | — |
| `pre30_ZN` | -0.006410 | -0.019713 | -0.023135 | — | — | — |
| `presett_ZN` | -0.018156 | -0.027016 | -0.020533 | — | — | — |
| `pre30_ES` | +0.046812 | +0.061395 | +0.064995 | — | — | — |
| `rv60_rel` | +0.031252 | +0.032682 | +0.022418 | — | — | — |
| `on_range_bp` | -0.042983 | -0.020309 | -0.016033 | — | — | — |
| `is_bls` | +0.037082 | +0.043505 | +0.044719 | — | — | — |
| `is_auction` | -0.021990 | -0.026780 | -0.032138 | — | — | — |
| `is_fomc` | -0.029627 | -0.032781 | -0.024234 | — | — | — |
| `is_nfp` | -0.084716 | -0.026148 | -0.004533 | — | — | — |
| `is_cpi` | +0.040084 | +0.053111 | +0.038984 | — | — | — |
| `auc_tenor_y` | +0.038150 | +0.066318 | +0.076846 | — | — | — |
| `auc_reopen` | +0.028431 | +0.004067 | -0.006412 | — | — | — |
| `fomc_sep` | +0.184801 | +0.182393 | +0.178283 | — | — | — |
| `fomc_pc` | -0.164054 | -0.167717 | -0.158536 | — | — | — |
| `n_prior_events` | +0.012524 | -0.000104 | -0.014578 | — | — | — |
| `rx_ZN_x_bls` | -0.072210 | -0.134753 | -0.047887 | — | — | — |
| `rx_ZN_x_auction` | +0.018972 | +0.001505 | +0.041954 | — | — | — |
| `rx_ZN_x_fomc` | +0.008269 | -0.018984 | +0.015732 | — | — | — |

- Full 2016 standardized matrix SHA-256 `0a875bdcb5d9f58c9830b31b43896c96c9ce30c91c2c818ba1b338942bfd508d`.
- Full 2017 standardized matrix SHA-256 `dfb6fd8994af3e66bb915706188715dd12bd111d3b4440c205afe1842894b638`.
- Full 2018 standardized matrix SHA-256 `65e3b6ef1cb4049798d386ba778e96e81ad4b5979aab8a8c6d70844065561852`.

### 30 minutes

| Coefficient | Full 2016 | Full 2017 | Full 2018 | M0 2016 | M0 2017 | M0 2018 |
|---|---:|---:|---:|---:|---:|---:|
| Training events | 716 | 842 | 968 | 716 | 842 | 968 |
| Intercept | -0.138855 | -0.132857 | -0.114586 | -0.138855 | -0.132857 | -0.114586 |
| `rx_ZN` | -0.176081 | -0.187073 | -0.306122 | +0.048586 | +0.043812 | +0.043613 |
| `rx_ZT` | -0.171558 | -0.210854 | -0.161171 | — | — | — |
| `rx_ZF` | +0.310571 | +0.395612 | +0.449599 | — | — | — |
| `rx_ZB` | +0.044276 | +0.067876 | +0.006763 | — | — | — |
| `rx_ZN_abs` | +0.103359 | +0.078698 | +0.033084 | — | — | — |
| `agree_TFN` | +0.037117 | +0.041513 | +0.039082 | — | — | — |
| `twist_TB` | +0.147043 | +0.174176 | +0.147809 | — | — | — |
| `vol_rx_rel` | -0.052786 | -0.047871 | -0.041976 | — | — | — |
| `rx_ES` | +0.045661 | +0.096903 | +0.066319 | — | — | — |
| `rx_NQ` | -0.041169 | -0.123215 | -0.091224 | — | — | — |
| `rx_CL` | +0.059564 | +0.079585 | +0.084889 | — | — | — |
| `rx_GC` | +0.120853 | +0.144211 | +0.131201 | — | — | — |
| `rx_6E` | +0.034798 | +0.047138 | +0.068818 | — | — | — |
| `rx_6J` | -0.097512 | -0.093505 | -0.083714 | — | — | — |
| `pre30_ZN` | -0.034591 | -0.055410 | -0.062081 | — | — | — |
| `presett_ZN` | +0.014318 | +0.006548 | +0.006111 | — | — | — |
| `pre30_ES` | +0.022736 | +0.038176 | +0.037723 | — | — | — |
| `rv60_rel` | +0.021311 | +0.020328 | +0.011994 | — | — | — |
| `on_range_bp` | -0.020549 | -0.005890 | -0.005586 | — | — | — |
| `is_bls` | +0.062379 | +0.064072 | +0.063431 | — | — | — |
| `is_auction` | -0.048851 | -0.042377 | -0.042223 | — | — | — |
| `is_fomc` | -0.025478 | -0.042248 | -0.041272 | — | — | — |
| `is_nfp` | -0.166110 | -0.137367 | -0.068271 | — | — | — |
| `is_cpi` | +0.035972 | +0.037442 | +0.025667 | — | — | — |
| `auc_tenor_y` | +0.071900 | +0.074912 | +0.084366 | — | — | — |
| `auc_reopen` | +0.001377 | -0.003124 | -0.016672 | — | — | — |
| `fomc_sep` | +0.146400 | +0.150168 | +0.145677 | — | — | — |
| `fomc_pc` | -0.154300 | -0.141548 | -0.123794 | — | — | — |
| `n_prior_events` | -0.013772 | -0.003191 | -0.008040 | — | — | — |
| `rx_ZN_x_bls` | +0.093558 | +0.057873 | +0.121403 | — | — | — |
| `rx_ZN_x_auction` | +0.047774 | +0.045401 | +0.091568 | — | — | — |
| `rx_ZN_x_fomc` | +0.020670 | -0.000182 | +0.027696 | — | — | — |

- Full 2016 standardized matrix SHA-256 `0a875bdcb5d9f58c9830b31b43896c96c9ce30c91c2c818ba1b338942bfd508d`.
- Full 2017 standardized matrix SHA-256 `dfb6fd8994af3e66bb915706188715dd12bd111d3b4440c205afe1842894b638`.
- Full 2018 standardized matrix SHA-256 `65e3b6ef1cb4049798d386ba778e96e81ad4b5979aab8a8c6d70844065561852`.

## Reconciliation with Claude

The two round-1 builds agreed on the eligible event IDs. The reconciled inputs use the
registration and the brief's last-bar rule.
[Claude's reconciliation](../claude/REPORT.md#reconciliation-with-codex)
[Pre-registration, section 1](../README.md#1-definitions)

- `pre30_ZN` uses the last close of the same session at or before the e-30 bar's close. The
  pre-event anchor is a feature bar. This recovers `20110912-1300-auction` and
  `20180828-1300-auction`.
- `rv60_rel` is the square root of the sum of squared simple one-minute yield changes, using the
  registered ZN duration to convert price returns to yield bp. Each close on the e-60 through e
  grid carries the last completed bar of that session, including both endpoints. The normaliser is
  the median available RV at the same New York minute over the preceding 20 sessions, using the
  history available during warm-up.
- Each fit scales its target by the population SD (`ddof=0`) of the event type in its training
  window and multiplies the forecasts by that same SD. The registration leaves the divisor open,
  so the target uses the same convention as the inputs.
- `vol_rx_rel` counts a missing minute as zero volume when a ZN session has been observed by the
  decision. The sum for bars starting at e and e+1 is divided by the median available volume of
  the preceding 20 candidate events of the same type, with available history during warm-up.
- The matrix summary reports `n`, mean and sample SD of the values after the
  last-bar carry, before winsorisation. `share_missing` tracks missingness before the carry, and
  `share_missing_after_bar_carry` tracks missingness after it. [Matrix summary](matrix_summary.csv)

### Standardised matrix comparison

The SHA-256 comparison uses the frozen extract and the same 12-decimal CSV format for both
horizons. [Claude's reference hashes](../claude/results.json)

| Forecast year | Full | M0 |
|---:|---|---|
| 2016 | Equal | Equal |
| 2017 | Different | Equal |
| 2018 | Equal | Equal |

The 2017 full matrix differs in one serialized cell, `on_range_bp` for `20170727-1300-auction`.
Codex multiplies the simple price range by `10_000 / 6.3`. Claude multiplies by `10_000` and then
divides by `6.3`. The z-scores differ by 2.2e-16 and straddle the 12-decimal rounding boundary,
giving `-0.598293285016` and `-0.598293285015`, respectively. The Codex standardiser reproduces
Claude's hash on Claude's inputs. Both builds follow the registered yield-bp conversion.

Pooled IC agrees to floating-point precision across all 20 grid trials. The 30-minute fit
selects `c = 0.01` with IC 0.07168, close to 0.07166 at `c = 0.1`.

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
- The overnight range converts the ratio of the observed session high and low from 18:00 up to
  the 08:20 close.
- `presett_ZN` uses the exact 15:00 close of the immediately preceding listed session and requires
  the same contract. It is the registered return across two sessions. Missing same-contract marks
  leave it undefined. The count of prior events includes strictly earlier scheduled event minutes
  of any registered type, including dates with missing data. BLS other is represented by `is_bls`
  with both `is_nfp` and `is_cpi` equal to zero, using the brief's canonical column set.
- Other-root feature endpoints can carry the most recent completed bar of that session forward
  to the requested endpoint. Agreement and twist propagate missing constituents.
- Each fit uses only the expanding pre-year training window to estimate linear 1% and 99%
  quantiles, clipped means and population input SDs. Constant training inputs are centered with
  scale one. Unavailable standardized inputs become zero. Annual expansion follows the
  registration and freezes the transform for a whole predicted year.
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
