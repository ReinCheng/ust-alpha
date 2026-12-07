# INTRA-2 round 1 (Claude): event-local walk-forward forecast for ZN

Development only (extract `intra1`, sessions to 2018-12-31). **2016-2018 is the tuning window: it is seen, it chose c, and nothing in this report is evidence.** The decision is holdout A (2019-2022), run once by Claude. Money is in multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); the cost itself is not written. Signs: `y_h` is the ZN yield change (bp, + = yield up); a forecast > 0 is a short ZN trade earning sign(f) x y_h; a long ZN position earns -y_h.

## Events

| year | BLS kept / cand. | auction kept / cand. | FOMC kept / cand. | drops |
|---|---|---|---|---|
| 2010 | 29 / 29 | 42 / 42 | 5 / 5 | - |
| 2011 | 52 / 52 | 71 / 71 | 8 / 8 | - |
| 2012 | 50 / 52 | 68 / 68 | 8 / 8 | half_day 1, zn_roll_day 1 |
| 2013 | 52 / 52 | 68 / 69 | 8 / 8 | missing_zn_bar 1 |
| 2014 | 51 / 52 | 67 / 69 | 8 / 8 | missing_zn_bar 2, no_zn_session 1 |
| 2015 | 51 / 52 | 70 / 70 | 8 / 8 | half_day 1 |
| 2016 | 52 / 52 | 66 / 67 | 8 / 8 | missing_zn_bar 1 |
| 2017 | 51 / 52 | 67 / 67 | 8 / 8 | no_zn_session 1 |
| 2018 | 51 / 52 | 68 / 68 | 8 / 8 | zn_roll_day 1 |

Total: 1105 candidates, 1095 kept; drops missing_zn_bar 4, half_day 2, zn_roll_day 2, no_zn_session 2.

Training-window (2010-06..2015) target sd, bp: y_15: all 1.35 (n 716), bls 1.41, auction 1.04, fomc 2.69; y_30: all 1.73 (n 716), bls 1.74, auction 1.32, fomc 3.68.

## Out-of-sample IC per c (walk-forward, 2016-2018)

Spearman IC of forecast vs realised y_h; t from the calendar-week block bootstrap (2,000 draws).

| h | c | model | IC 2016 (t) | IC 2017 (t) | IC 2018 (t) | pooled IC (t) | n |
|---|---|---|---|---|---|---|---|
| 15 | 0.001 | full | 0.140 (1.56) | 0.247 (2.31) | -0.033 (-0.35) | 0.118 (2.06) | 379 |
| 15 | 0.01 | full | 0.126 (1.39) | 0.242 (2.20) | -0.034 (-0.34) | 0.108 (1.85) | 379 |
| 15 | 0.1 | full | 0.093 (0.97) | 0.225 (2.05) | -0.051 (-0.48) | 0.080 (1.34) | 379 |
| 15 | 1 | full | 0.039 (0.41) | 0.183 (1.80) | -0.018 (-0.17) | 0.050 (0.86) | 379 |
| 15 | 10 | full | 0.092 (0.97) | -0.043 (-0.38) | -0.010 (-0.10) | 0.004 (0.06) | 379 |
| 15 | 0.001 | M0 | 0.061 (0.54) | -0.098 (-0.81) | 0.016 (0.15) | -0.003 (-0.05) | 379 |
| 15 | 0.01 | M0 | 0.060 (0.53) | -0.098 (-0.81) | 0.016 (0.15) | -0.004 (-0.07) | 379 |
| 15 | 0.1 | M0 | 0.058 (0.50) | -0.105 (-0.89) | 0.016 (0.15) | -0.007 (-0.12) | 379 |
| 15 | 1 | M0 | 0.055 (0.47) | -0.134 (-1.19) | -0.048 (-0.48) | -0.028 (-0.47) | 379 |
| 15 | 10 | M0 | 0.055 (0.47) | -0.134 (-1.19) | -0.049 (-0.49) | -0.052 (-0.90) | 379 |
| 30 | 0.001 | full | 0.252 (2.65) | 0.077 (0.71) | -0.166 (-1.79) | 0.071 (1.20) | 379 |
| 30 | 0.01 | full | 0.250 (2.62) | 0.065 (0.60) | -0.148 (-1.58) | 0.072 (1.21) | 379 |
| 30 | 0.1 | full | 0.231 (2.42) | 0.045 (0.39) | -0.091 (-0.99) | 0.072 (1.22) | 379 |
| 30 | 1 | full | 0.236 (2.44) | 0.005 (0.04) | -0.072 (-0.79) | 0.069 (1.17) | 379 |
| 30 | 10 | full | 0.161 (1.44) | -0.084 (-0.74) | -0.061 (-0.62) | -0.011 (-0.19) | 379 |
| 30 | 0.001 | M0 | 0.068 (0.69) | 0.021 (0.18) | -0.044 (-0.45) | 0.020 (0.35) | 379 |
| 30 | 0.01 | M0 | 0.068 (0.69) | 0.021 (0.18) | -0.044 (-0.45) | 0.020 (0.35) | 379 |
| 30 | 0.1 | M0 | 0.072 (0.72) | 0.015 (0.13) | -0.048 (-0.49) | 0.019 (0.33) | 379 |
| 30 | 1 | M0 | 0.084 (0.79) | -0.038 (-0.35) | -0.047 (-0.48) | -0.006 (-0.11) | 379 |
| 30 | 10 | M0 | 0.059 (0.57) | -0.051 (-0.48) | -0.096 (-1.09) | -0.027 (-0.47) | 379 |

**Choice** (highest pooled 2016-2018 out-of-sample IC (ties: larger c)): c = 0.001 at 15 minutes, c = 0.01 at 30 minutes.

Standardised input-matrix hash per predicted year (SHA-256 in Codex's CSV format, first 16 hex shown, full value in `results.json`): full model 2016 `0a875bdcb5d9f58c`, 2017 `0e7a8003c45a2e31`, 2018 `65e3b6ef1cb40497`; M0 2016 `cf664fcf93274c7e`, 2017 `ac1a26ee7d1b72dd`, 2018 `ac167b5c8e6a2ca2`.

## Chosen c = 0.001, horizon 15 minutes (tuning window, seen)

- IC 0.118 (t 2.06, n 379); M0 at the same c -0.003 (t -0.05); full minus M0 0.122.

| rule | trades | trades/yr | hit (gross) | gross/trade (RT) | gross t | net/trade (RT) | event-day net mean (RT) | NW t | best day (RT) | worst day (RT) | ex-best-5 mean (RT) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 180 | 60.0 | 0.500 | 1.86 | 1.29 | 0.86 | 0.470 | 0.58 | 78.2 | -78.0 | -0.446 |
| stress cost x2 | 180 | 60.0 | 0.500 | 1.86 | 1.29 | -0.14 | -0.075 | -0.09 | 77.2 | -79.0 | -0.982 |
| secondary |f| >= 3 RT | 209 | 69.7 | 0.507 | 2.43 | 1.88 | 1.43 | 0.904 | 1.10 | 78.2 | -78.0 | -0.062 |
| fill one bar later | 179 | 59.7 | 0.492 | 1.41 | 1.14 | 0.41 | 0.222 | 0.31 | 71.3 | -102.4 | -0.533 |
| M0, primary | 177 | 59.0 | 0.486 | 1.09 | 0.73 | 0.09 | 0.050 | 0.07 | 74.6 | -80.2 | -0.785 |

Event days 330; best day share of total net 0.50; net per trade without the best 1% of trades 0.01 RT; leave-one-year-out event-day net mean (RT): without 2016 -0.347, without 2017 0.316, without 2018 1.412.

Forecast quintiles (pooled 2016-2018; realised mean y_h, bp; a working forecast rises from Q1 to Q5):

| quintile | n | forecast mean bp | realised mean bp (se) |
|---|---|---|---|
| Q1 | 76 | -0.443 | -0.196 (0.125) |
| Q2 | 76 | -0.229 | -0.025 (0.084) |
| Q3 | 75 | -0.151 | -0.176 (0.094) |
| Q4 | 76 | -0.041 | 0.014 (0.094) |
| Q5 | 76 | 0.277 | 0.126 (0.152) |

| slice | IC (t) | n | trades | gross/trade (RT) | net/trade (RT) | event-day net mean (RT) | NW t |
|---|---|---|---|---|---|---|---|
| bls | 0.102 (1.08) | 154 | 59 | 0.08 | -0.92 | -0.353 | -0.29 |
| auction | -0.001 (-0.01) | 201 | 102 | 2.64 | 1.64 | 0.834 | 1.91 |
| fomc | 0.148 (0.67) | 24 | 19 | 3.21 | 2.21 | 1.747 | 0.38 |
| 2016 | 0.140 (1.56) | 126 | 65 | 4.55 | 3.55 | 2.040 | 1.32 |
| 2017 | 0.247 (2.31) | 126 | 57 | 2.51 | 1.51 | 0.774 | 0.71 |
| 2018 | -0.033 (-0.35) | 127 | 58 | -1.78 | -2.78 | -1.521 | -1.08 |

Coefficients of each annual fit (z-scored inputs, target scaled by its event-type sd; top 8 by |coef| of the 2018 fit, then the intercept):

| input | fit 2016 (n 716) | fit 2017 (n 842) | fit 2018 (n 968) |
|---|---|---|---|
| rx_ZF | 0.2265 | 0.4592 | 0.4875 |
| rx_ZN | 0.0357 | -0.0679 | -0.1913 |
| fomc_sep | 0.1848 | 0.1824 | 0.1783 |
| rx_6J | -0.1837 | -0.1754 | -0.1706 |
| rx_ZT | -0.0736 | -0.2047 | -0.1598 |
| fomc_pc | -0.1641 | -0.1677 | -0.1585 |
| rx_GC | 0.1339 | 0.1364 | 0.1485 |
| rx_ZB | -0.1833 | -0.0785 | -0.1039 |
| intercept | -0.0916 | -0.0967 | -0.0932 |
| M0 rx_ZN coef | 0.0134 | 0.0224 | 0.0228 |

All coefficients are in `results.json` (`chosen.h*.fits`).

## Chosen c = 0.01, horizon 30 minutes (tuning window, seen)

- IC 0.072 (t 1.21, n 379); M0 at the same c 0.020 (t 0.35); full minus M0 0.051.

| rule | trades | trades/yr | hit (gross) | gross/trade (RT) | gross t | net/trade (RT) | event-day net mean (RT) | NW t | best day (RT) | worst day (RT) | ex-best-5 mean (RT) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 188 | 62.7 | 0.489 | 2.71 | 1.64 | 1.71 | 0.977 | 1.04 | 80.2 | -67.5 | -0.066 |
| stress cost x2 | 188 | 62.7 | 0.489 | 2.71 | 1.64 | 0.71 | 0.407 | 0.43 | 79.2 | -68.5 | -0.629 |
| secondary |f| >= 3 RT | 258 | 86.0 | 0.504 | 2.37 | 1.77 | 1.37 | 1.073 | 1.04 | 80.2 | -67.5 | -0.030 |
| fill one bar later | 187 | 62.3 | 0.471 | 2.25 | 1.45 | 1.25 | 0.707 | 0.77 | 66.0 | -91.9 | -0.224 |
| M0, primary | 176 | 58.7 | 0.500 | 1.41 | 0.74 | 0.41 | 0.216 | 0.21 | 80.2 | -77.8 | -0.809 |

Event days 330; best day share of total net 0.25; net per trade without the best 1% of trades 0.88 RT; leave-one-year-out event-day net mean (RT): without 2016 -0.778, without 2017 1.354, without 2018 2.308.

Forecast quintiles (pooled 2016-2018; realised mean y_h, bp; a working forecast rises from Q1 to Q5):

| quintile | n | forecast mean bp | realised mean bp (se) |
|---|---|---|---|
| Q1 | 76 | -0.736 | -0.153 (0.179) |
| Q2 | 76 | -0.335 | -0.066 (0.081) |
| Q3 | 75 | -0.201 | 0.033 (0.104) |
| Q4 | 76 | -0.048 | -0.207 (0.133) |
| Q5 | 76 | 0.283 | 0.327 (0.145) |

| slice | IC (t) | n | trades | gross/trade (RT) | net/trade (RT) | event-day net mean (RT) | NW t |
|---|---|---|---|---|---|---|---|
| bls | 0.045 (0.49) | 154 | 65 | 1.58 | 0.58 | 0.246 | 0.17 |
| auction | 0.026 (0.36) | 201 | 102 | 1.17 | 0.17 | 0.088 | 0.15 |
| fomc | 0.502 (2.63) | 24 | 21 | 13.70 | 12.70 | 11.116 | 1.65 |
| 2016 | 0.250 (2.62) | 126 | 62 | 8.92 | 7.92 | 4.347 | 2.38 |
| 2017 | 0.065 (0.60) | 126 | 66 | 1.39 | 0.39 | 0.232 | 0.14 |
| 2018 | -0.148 (-1.58) | 127 | 60 | -2.24 | -3.24 | -1.835 | -2.05 |

Coefficients of each annual fit (z-scored inputs, target scaled by its event-type sd; top 8 by |coef| of the 2018 fit, then the intercept):

| input | fit 2016 (n 716) | fit 2017 (n 842) | fit 2018 (n 968) |
|---|---|---|---|
| rx_ZF | 0.3106 | 0.3956 | 0.4496 |
| rx_ZN | -0.1761 | -0.1871 | -0.3061 |
| rx_ZT | -0.1716 | -0.2109 | -0.1612 |
| twist_TB | 0.1470 | 0.1742 | 0.1478 |
| fomc_sep | 0.1464 | 0.1502 | 0.1457 |
| rx_GC | 0.1209 | 0.1442 | 0.1312 |
| fomc_pc | -0.1543 | -0.1415 | -0.1238 |
| rx_ZN_x_bls | 0.0936 | 0.0579 | 0.1214 |
| intercept | -0.1389 | -0.1329 | -0.1146 |
| M0 rx_ZN coef | 0.0486 | 0.0438 | 0.0436 |

All coefficients are in `results.json` (`chosen.h*.fits`).

## Replication: the frozen pipeline on ZF and ZB (tuning window)

| root | h | c | IC (t) | M0 IC (t) | IC 2016 / 2017 / 2018 | trades | gross/trade (own RT) | net/trade (own RT) | event-day net (own RT) | NW t |
|---|---|---|---|---|---|---|---|---|---|---|
| ZF | 15 | 0.001 | 0.150 (2.80) | -0.018 (-0.29) | 0.179 / 0.281 / 0.020 | 181 | 3.15 | 2.15 | 1.184 | 1.15 |
| ZF | 30 | 0.01 | 0.135 (2.39) | 0.027 (0.47) | 0.279 / 0.077 / 0.006 | 191 | 5.80 | 4.80 | 2.827 | 2.11 |
| ZB | 15 | 0.001 | 0.064 (1.15) | -0.007 (-0.12) | 0.182 / 0.047 / -0.072 | 168 | 5.93 | 4.93 | 2.525 | 1.86 |
| ZB | 30 | 0.01 | 0.038 (0.66) | -0.022 (-0.40) | 0.196 / 0.022 / -0.140 | 178 | 4.72 | 3.72 | 2.045 | 1.19 |

ZF and ZB money is in multiples of each root's own round trip.

## Impulse path (h30, chosen c)

Mean of sign(forecast) x (ZN yield at e+k minus yield at the decision e+2), bp (se). After e+3 (the fill) a positive value is the forecast direction realised.

| k (min from e) | -30 | -10 | -1 | 0 | 1 | 2 | 3 | 5 | 10 | 18 | 25 | 33 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mean bp (se) | -0.032 (0.077) | -0.118 (0.073) | -0.151 (0.070) | -0.142 (0.071) | -0.021 (0.031) | 0.000 (0.000) | 0.001 (0.023) | 0.028 (0.035) | 0.101 (0.046) | 0.133 (0.054) | 0.125 (0.059) | 0.138 (0.062) |

## Reconciliation with Codex

Codex's independent build (`../codex/`) was compared event by event after round 1. Event lists
agree exactly (1,095 kept, same ids). For every input that differed, the cause was traced in both
codes and one reading chosen: the literal README section 1 / brief reading, else (README silent)
the simpler and more causal one.

| input | cause of the difference | agreed reading | side that changes |
|---|---|---|---|
| vol_rx_rel | Claude's denominator used only earlier KEPT events and needed 5 of them; Codex used every earlier candidate event of the type, with whatever history exists | README: "the previous 20 events of the same type", i.e. candidates, kept or not; the window counts events and the median uses those with a value; warm-up uses what exists (README silent; simpler) | Claude (done) |
| vol_rx_rel (missing bar) | a missing one-minute bar at e or e+1: Claude 0 volume, Codex NaN | a missing ohlcv-1m bar is a minute without trades, so its volume is 0 (the data's own value, not a fill); no effect on 2010-2018 values | Codex (no effect on development numbers) |
| rv60_rel (warm-up) | Claude needed 10 of the 20 trailing sessions, Codex 1 | README silent: use what exists (simpler) | Claude (done) |
| rv60_rel (unit) | Claude: simple price return x 1e4 / 6.3 (yield bp); Codex: log returns | README's yield-bp conversion for ZN (median effect 3e-5 relative) | Codex |
| rv60_rel (endpoints) | Codex requires exact bars at e-60 and e (else NaN, also inside the trailing medians); Claude uses the as-of grid throughout | brief: a missing feature bar takes the last bar of the session (as-of); one rule for every feature bar is the simpler one | Codex (2 events NaN, 20100813-0830-bls and 20150814-0830-bls; other ratios move up to 7%) |
| pre30_ZN | Codex requires the exact bar starting at e-30 (NaN otherwise); Claude as-of | same as-of rule as every other feature bar (the brief names only reaction, fill and exit bars as exact) | Codex (2 events: 20110912-1300-auction, 20180828-1300-auction) |
| on_range_bp | Claude log(H/L); Codex H/L - 1 | README: yield bp = price return x 1e4 / 6.3, read literally | Claude (done) |
| auc_tenor_y | Claude rounded to the benchmark (9y10m -> 10); Codex decimal years (9.833) | README "tenor in years": the calendar term converted, no rounding rule (simpler) | Claude (done); 2016-09-12 gives 9.917 and reopening = 1 in both |
| rx_ZT, rx_ZF, rx_ZB, rx_6J, rx_GC, rx_CL, twist_TB, agree_TFN; n of rx_ES, rx_NQ, rx_6E, pre30_ES | not a model difference: the values entering the model agree exactly; Codex's `matrix_summary` reports moments BEFORE its as-of carry (exact-bar values only), Claude's after it | `matrix_summary` describes the input as defined (after the as-of rule, before winsorising) | Codex (summary only) |
| presett_ZN | none: values and missing count (13) agree | - | - |

Not inputs, but they move the model: Codex divides the target by the event-type sd with ddof = 1,
Claude with ddof = 0 (the convention both builds use for the input z-scores). The README is
silent; the agreed reading is ddof = 0, the same convention as the inputs (side that changes:
Codex). The bootstrap draws differ in their random stream (t only, never the IC or the choice).

Cross-check of the model code: fed Codex's raw inputs and ddof = 1, this code reproduces Codex's
round-1 grid (pooled IC 0.1196 at 15 minutes, c = 0.001; 0.0719 at c = 0.001 against 0.0704 at
c = 0.01 at 30 minutes, Codex's own numbers). The two builds therefore differ only by the readings
above, and the different 30-minute choice comes from pre30_ZN, rv60_rel and the ddof. The M0
matrix hashes (rx_ZN only) already agree for every year.

After the change, the 30-minute choice is a near tie: pooled IC 0.07139 at c = 0.001, 0.07168 at c = 0.01, 0.07166 at c = 0.1, 0.06869 at c = 1. The registered rule picks the highest, but differences in the fifth decimal are noise; whichever of c = 0.001..0.1 is used, the tuning-window reading is the same.

Per input after the change (raw inputs on kept events; Codex's numbers from its `matrix_summary.csv`; max over years; for the other roots Codex's moments are before its as-of carry, see the last column):

| input | n Claude | n Codex (pre-carry) | Codex share missing after carry | max abs d(mean) | max rel d(sd) |
|---|---|---|---|---|---|
| rx_ZN | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| rx_ZT | 1095 | 1057 | 0.0000 | 0.01152 | 0.0403 |
| rx_ZF | 1095 | 1093 | 0.0000 | 0.00193 | 0.0040 |
| rx_ZB | 1095 | 1092 | 0.0000 | 0.00213 | 0.0040 |
| rx_ZN_abs | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| agree_TFN | 1095 | 1055 | 0.0000 | 0.02963 | 0.0182 |
| twist_TB | 1095 | 1054 | 0.0000 | 0.02381 | 0.0345 |
| vol_rx_rel | 1092 | 1092 | 0.0027 | 0.00000 | 0.0000 |
| rx_ES | 1089 | 1089 | 0.0055 | 0.00000 | 0.0000 |
| rx_NQ | 1089 | 1089 | 0.0055 | 0.00000 | 0.0000 |
| rx_CL | 1092 | 1091 | 0.0027 | 0.00001 | 0.0041 |
| rx_GC | 1090 | 1088 | 0.0046 | 0.02904 | 0.0041 |
| rx_6E | 1089 | 1089 | 0.0055 | 0.00000 | 0.0000 |
| rx_6J | 1089 | 1086 | 0.0055 | 0.01528 | 0.0042 |
| pre30_ZN | 1095 | 1093 | 0.0018 | 0.00467 | 0.0038 |
| presett_ZN | 1082 | 1082 | 0.0119 | 0.00000 | 0.0000 |
| pre30_ES | 1089 | 1089 | 0.0055 | 0.00000 | 0.0000 |
| rv60_rel | 1094 | 1092 | 0.0027 | 0.00361 | 0.0107 |
| on_range_bp | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| is_bls | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| is_auction | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| is_fomc | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| is_nfp | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| is_cpi | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| auc_tenor_y | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| auc_reopen | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| fomc_sep | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| fomc_pc | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| n_prior_events | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| rx_ZN_x_bls | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| rx_ZN_x_auction | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |
| rx_ZN_x_fomc | 1095 | 1095 | 0.0000 | 0.00000 | 0.0000 |

Standardised-matrix hashes against Codex's round-1 run (before Codex adopts the readings above): full 2016: differs; full 2017: differs; full 2018: differs; M0 2016: equal; M0 2017: equal; M0 2018: equal.


## What this says (tuning window, seen, not evidence)

1. **Tuning IC, positive and weak.** 30 minutes (primary): IC 0.072
   (t 1.21) at c = 0.01; 15 minutes: IC 0.118
   (t 2.06) at c = 0.001. Any t near 2 here is optimistic: the same
   three years chose c. Both ICs are close to the README's expectation (section 4: a positive IC
   under t 2 is the most likely result; the holdout MDE is about 0.11, so the 30-minute IC would
   most likely not pass gate 1 on holdout A, and the 15-minute one is at the MDE).
2. **The c choice is weakly determined.** At 30 minutes the pooled IC is flat over c = 0.001..1
   (0.071, 0.072, 0.072, 0.069, -0.011 for c = 0.001, 0.01, 0.1, 1, 10): the choice is
   noise between neighbours. At 15 minutes the IC falls monotonically in c
   (0.118, 0.108, 0.080, 0.050, 0.004), so the chosen c is at the edge of the registered grid (the
   least shrinkage on offer); the grid does not bracket an optimum.
3. **One year carries it.** At 30 minutes the IC is 0.250 in 2016,
   0.065 in 2017 and -0.148 in 2018 (2 of 3
   positive; gate 4 asks 3 of 4). Without 2016 the event-day net mean is -0.778 RT.
4. **Where the IC lives.** FOMC statements: IC 0.502 on
   24 events (t 2.63); BLS
   0.045 and auctions 0.026. The bulk of the
   events (BLS and auctions) carry little forecast, and a few dozen FOMC events cannot support a
   claim on their own.
5. **Not the first-minute ride (on this window).** M0 (the ZN reaction alone) has IC
   0.020 at 30 minutes and -0.003 at 15; the
   full model beats it by 0.051 and 0.122. The impulse path
   shows the forecast sign mostly agrees with the reaction sign (negative values before the
   decision), and the forecast-signed drift after the fill is about +0.1 bp by e+18 and flat after.
6. **What the ridge learnt is a curve composite plus a drift.** In the 2018 fit (30 minutes) the
   largest weights are rx_ZF 0.450, rx_ZN -0.306 and rx_ZT
   -0.161: opposite signs on reactions that are correlated
   0.97 (ZN-ZF) and 0.85 (ZN-ZT) in training, i.e.
   "ride the 5-year's reaction, fade the 10-year's and 2-year's relative to it". The signs are the
   same in all three annual fits, but with this little shrinkage it is the pattern most exposed to
   noise. The intercept is negative in every fit: in 2010-2015 the ZN yield fell after the fill on
   average (mean y_30 -0.221 bp, against an sd near 1.7 bp), so the
   model leans long ZN (0.82 of the 30-minute trades are long). That drift
   did not persist (mean y_30 -0.137, 0.087 and 0.010 bp
   in 2016, 2017 and 2018); long trades grossed 7.82,
   0.08 and -1.77
   RT a trade in those years. The ranking does not come from the lean: with each type's mean
   forecast removed (a diagnostic using the pooled window mean) the IC is
   0.079.
7. **Money (seen).** 30 minutes: 188 trades (62.7 a year),
   gross 2.71 RT and net 1.71 RT a
   trade; event-day net mean 0.977 RT, NW t
   1.04; at cost x 2 the net is 0.71 RT a
   trade (t 0.43); without the five best days the event-day mean is
   -0.066 RT. 15 minutes: net
   0.86 RT a trade, NW t 0.58, best day
   0.50 of the total net. The money is a few large FOMC and 2016
   days, not a steady edge.
8. **ZF replicates better than ZN; ZB worse.** ZF IC 0.135
   (t 2.39) at 30 minutes and 0.150
   (t 2.80) at 15; ZB 0.038 and
   0.064. Replication never decides; it fits a belly signal (rx_ZF
   carries the largest weight), and it was read after the ZN choice was made.

Plain statement: 2016-2018 chose c and was read in full; none of these numbers is evidence. The
decision is holdout A.

## Readings (every choice the README left open)

1. **Sister conventions.** The README says INTRA-1's conventions apply unless it says otherwise; I
   read only `research/signals/INTRA-1/README.md` (a pre-registration, not a study folder) for that,
   and nothing else under `research/signals/` except the allowed TA-SCAN loader.
2. **Event minute and clock.** e is the New York minute of the calendar time. Reaction = close of
   the bar starting e-1 (price at time e) to the close of the bar starting e+1 (time e+2). Decision
   e+2, fill at the close of the bar starting e+2 (time e+3), exit at the close of the bar starting
   e+2+h (time e+3+h). "Exit after 14:59" is read as: the exit bar starts after 14:59 (an exit at
   the 15:00 mark itself is allowed). It never binds in 2010-2018 (latest exit bar 14:47).
3. **Same-minute events are one event.** Two calendar rows of the same type at the same minute are
   merged (event_id is date-minute-type): kind joins the codes with "+", the auction tenor is the
   longer one and the reopening flag is set if either is a reopening. Only 2016-09-12 (3-year and
   10-year reopening, both listed at 01:00 PM in the calendar) is merged; no two BLS rows share a
   date. Doubt: the 3-year auction usually closes at 11:30; the calendar is followed.
4. **Overlap rule.** Holding windows are taken at h = 30 (the longest horizon), so one event list
   serves both horizons. A later event is skipped only if its fill is strictly before the exit of
   the last kept event (touching windows, exit = next fill, are allowed). It never binds here.
5. **Drop order** (first reason wins): no ZN session that day; ZN roll on the day (front contract
   differs from the previous session's); half day (no ZN bar starting 14:00-14:59 New York); exit
   after 14:59; a missing ZN bar at e-1, e+1, e+2, e+17 or e+32 (all five are required so the event
   list is the same for both horizons); overlap. The roll day is computed from `rolls.parquet`
   front ids (front differs from the previous session's). The half-day test flags holiday
   sessions with an early halt and the Good Fridays with an NFP release (2012-04-06, 2015-04-03);
   July 3 sessions trade to 17:00 in the data and are kept. Data gap: the extract has no ZN
   session on 2014-10-03 (an NFP day), so that event is dropped as "no_zn_session"; 2017-04-14
   (CPI on Good Friday) has no session either.
6.**Auctions.** Calendar rows with security type Note or Bond, not TIPS, not FRN, competitive close
   01:00 PM. Tenor in years is the calendar term in decimal years, years + months / 12
   (9y10m -> 9.833; reconciled with Codex); reopening from the calendar flag. Auction rows
   closing at 11:30 are not events.
7. **FOMC.** Rows with scheduled = 1 at `statement_et`; `fomc_sep` from the `sep` column;
   `fomc_pc` = a press-conference time is listed.
8. **Returns.** Treasury roots: simple price return x 1e4 / duration, sign flipped to yield
   (README); cross-asset roots: log return x 1e4 (brief). Prices are the close of the last
   front-contract bar of the same session closing at or before the time (as-of); ZN reaction, fill
   and exit bars must exist exactly.
9. **pre30.** "From e-30 to e-1 (bar closes)" is read as the close of the bar starting at e-30 to
   the close of the bar starting at e-1 (29 minutes, ending at time e).
10. **presett_ZN.** From the close of the 14:59 bar of the previous ZN session (fallback: the last
   bar starting 14:00-14:59 of that session, PROCESS 2b C1) to the close of the bar starting at e-1.
11. **vol_rx_rel.** ZN volume of the two bars starting at e and e+1 (the reaction window), divided
   by the median of the same measure over the previous 20 candidate events of the same type
   (kept or not; the window counts events, the median uses those with a value; whatever history
   exists during warm-up, so only the first event of each type is missing). A missing minute bar
   is a minute without trades and counts as volume 0; a day without a ZN session has no value.
   (Reconciled with Codex: candidate history and warm-up adopted from Codex.)
12. **rv60_rel.** Square root of the sum of squared one-minute ZN yield changes on the as-of grid of
   closes at e-60, e-59, ..., e (60 changes), divided by the median of the same measure at the same
   New York minute over the previous 20 ZN sessions (median of those with a value, any number
   during warm-up; reconciled with Codex). No exact endpoint bar is required: the grid uses the
   as-of rule of reading 8.
13. **on_range_bp.** (max high / min low - 1) x 1e4 / 6.3 (the README's price-return
   conversion; reconciled with Codex) over the ZN bars of the session that start before 08:20
   New York (the session opens at 18:00, 18:30 in 2010, the previous evening).
14. **n_prior_events.** Number of candidate events (any type, kept or not) at earlier minutes of the
   same date.
15. **Interactions** are raw rx_ZN times each type dummy, then winsorised and z-scored like every
   input. Dummies are winsorised too (no effect: their 1st/99th percentiles are 0 and 1).
16. **Standardisation.** Per fit: 1st/99th percentiles (numpy linear interpolation) and mean and sd
   (ddof = 0) of the training rows, NaN ignored; a missing value becomes 0 after z-scoring; an input
   with sd 0 after winsorising is set to 0. The target is divided by its event-type sd (ddof = 0)
   in the training rows; the forecast in bp is the fitted value times that sd. The target is not
   winsorised.
17. **Ridge.** `sklearn.linear_model.Ridge(alpha = c x n_train, fit_intercept=True)` on the scaled
   target. The trade threshold is the median of |in-sample fitted forecast| in bp of the same fit.
18. **c choice.** Per horizon, the c with the highest pooled 2016-2018 out-of-sample IC (ties to the
   larger c). M0 is run at every c and compared with the full model at the same c.
19. **Bootstrap.** Calendar weeks (Monday to Sunday) are resampled with replacement, as many as the
   window holds; 2,000 draws, seed 20261207; t = IC / sd of the bootstrap ICs.
20. **Money.** Event-day P&L = sum of net P&L of the trades of a date with at least one kept event
   (no trade = 0); NW t with 5 lags over event-days in date order. Shown only as multiples of the
   ZN round trip at USD 3k DV01 (RT).
21. **ZF and ZB replication.** The frozen pipeline (same inputs, same c per horizon) with the
   target and cost switched to ZF (duration 4.1) or ZB (13.5); events of a ZF/ZB roll day or
   missing a ZF/ZB fill/exit bar are dropped for that root. M0 there is still rx_ZN only.
22. **Not done.** The correlation of event-day P&L with FOMC-1, AUC-1 and OPS-1 needs their
   ledgers, which the brief puts out of reach (independence); left to Claude at intake. The
   regime table of PROCESS 2c is the per-year table of 2016-2018 (the only out-of-sample years).
