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
| 15 | 0.001 | full | 0.140 (1.55) | 0.235 (2.12) | -0.042 (-0.44) | 0.111 (1.92) | 379 |
| 15 | 0.01 | full | 0.122 (1.33) | 0.232 (2.06) | -0.038 (-0.38) | 0.103 (1.74) | 379 |
| 15 | 0.1 | full | 0.090 (0.93) | 0.210 (1.85) | -0.047 (-0.44) | 0.076 (1.27) | 379 |
| 15 | 1 | full | 0.036 (0.38) | 0.170 (1.63) | -0.014 (-0.13) | 0.047 (0.82) | 379 |
| 15 | 10 | full | 0.093 (0.98) | -0.047 (-0.41) | -0.008 (-0.08) | 0.003 (0.05) | 379 |
| 15 | 0.001 | M0 | 0.061 (0.54) | -0.098 (-0.81) | 0.016 (0.15) | -0.003 (-0.05) | 379 |
| 15 | 0.01 | M0 | 0.060 (0.53) | -0.098 (-0.81) | 0.016 (0.15) | -0.004 (-0.07) | 379 |
| 15 | 0.1 | M0 | 0.058 (0.50) | -0.105 (-0.89) | 0.016 (0.15) | -0.007 (-0.12) | 379 |
| 15 | 1 | M0 | 0.055 (0.47) | -0.134 (-1.19) | -0.048 (-0.48) | -0.028 (-0.47) | 379 |
| 15 | 10 | M0 | 0.055 (0.47) | -0.134 (-1.19) | -0.049 (-0.49) | -0.052 (-0.90) | 379 |
| 30 | 0.001 | full | 0.250 (2.62) | 0.074 (0.68) | -0.163 (-1.76) | 0.070 (1.18) | 379 |
| 30 | 0.01 | full | 0.249 (2.61) | 0.061 (0.57) | -0.143 (-1.53) | 0.072 (1.22) | 379 |
| 30 | 0.1 | full | 0.229 (2.39) | 0.047 (0.41) | -0.089 (-0.96) | 0.072 (1.23) | 379 |
| 30 | 1 | full | 0.239 (2.47) | 0.003 (0.03) | -0.071 (-0.77) | 0.068 (1.17) | 379 |
| 30 | 10 | full | 0.162 (1.45) | -0.085 (-0.74) | -0.063 (-0.63) | -0.012 (-0.20) | 379 |
| 30 | 0.001 | M0 | 0.068 (0.69) | 0.021 (0.18) | -0.044 (-0.45) | 0.020 (0.35) | 379 |
| 30 | 0.01 | M0 | 0.068 (0.69) | 0.021 (0.18) | -0.044 (-0.45) | 0.020 (0.35) | 379 |
| 30 | 0.1 | M0 | 0.072 (0.72) | 0.015 (0.13) | -0.048 (-0.49) | 0.019 (0.33) | 379 |
| 30 | 1 | M0 | 0.084 (0.79) | -0.038 (-0.35) | -0.047 (-0.48) | -0.006 (-0.11) | 379 |
| 30 | 10 | M0 | 0.059 (0.57) | -0.051 (-0.48) | -0.096 (-1.09) | -0.027 (-0.47) | 379 |

**Choice** (highest pooled 2016-2018 out-of-sample IC (ties: larger c)): c = 0.001 at 15 minutes, c = 0.01 at 30 minutes.

Standardised input-matrix hash per predicted year (full model, h30 fit; rows in event order, columns in the canonical order, rounded to 1e-8): 2016 `c87458677bd52a28`, 2017 `d04a0be30fbec51c`, 2018 `8ee0c84bd25caeb0`.

## Chosen c = 0.001, horizon 15 minutes (tuning window, seen)

- IC 0.111 (t 1.92, n 379); M0 at the same c -0.003 (t -0.05); full minus M0 0.114.

| rule | trades | trades/yr | hit (gross) | gross/trade (RT) | gross t | net/trade (RT) | event-day net mean (RT) | NW t | best day (RT) | worst day (RT) | ex-best-5 mean (RT) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 178 | 59.3 | 0.494 | 1.78 | 1.22 | 0.78 | 0.423 | 0.52 | 78.2 | -78.0 | -0.495 |
| stress cost x2 | 178 | 59.3 | 0.494 | 1.78 | 1.22 | -0.22 | -0.117 | -0.14 | 77.2 | -79.0 | -1.024 |
| secondary |f| >= 3 RT | 211 | 70.3 | 0.498 | 2.04 | 1.58 | 1.04 | 0.667 | 0.80 | 78.2 | -78.0 | -0.302 |
| fill one bar later | 177 | 59.0 | 0.486 | 1.32 | 1.07 | 0.32 | 0.174 | 0.24 | 71.3 | -102.4 | -0.581 |
| M0, primary | 177 | 59.0 | 0.486 | 1.09 | 0.73 | 0.09 | 0.050 | 0.07 | 74.6 | -80.2 | -0.785 |

Event days 330; best day share of total net 0.56; net per trade without the best 1% of trades -0.08 RT; leave-one-year-out event-day net mean (RT): without 2016 -0.376, without 2017 0.274, without 2018 1.342.

Forecast quintiles (pooled 2016-2018; realised mean y_h, bp; a working forecast rises from Q1 to Q5):

| quintile | n | forecast mean bp | realised mean bp (se) |
|---|---|---|---|
| Q1 | 76 | -0.442 | -0.170 (0.126) |
| Q2 | 76 | -0.230 | -0.032 (0.083) |
| Q3 | 75 | -0.152 | -0.189 (0.093) |
| Q4 | 76 | -0.042 | 0.006 (0.095) |
| Q5 | 76 | 0.272 | 0.129 (0.151) |

| slice | IC (t) | n | trades | gross/trade (RT) | net/trade (RT) | event-day net mean (RT) | NW t |
|---|---|---|---|---|---|---|---|
| bls | 0.093 (0.99) | 154 | 59 | 0.08 | -0.92 | -0.353 | -0.29 |
| auction | -0.006 (-0.08) | 201 | 100 | 2.52 | 1.52 | 0.756 | 1.75 |
| fomc | 0.153 (0.69) | 24 | 19 | 3.21 | 2.21 | 1.747 | 0.38 |
| 2016 | 0.140 (1.55) | 126 | 64 | 4.45 | 3.45 | 1.957 | 1.27 |
| 2017 | 0.235 (2.12) | 126 | 56 | 2.42 | 1.42 | 0.717 | 0.65 |
| 2018 | -0.042 (-0.44) | 127 | 58 | -1.78 | -2.78 | -1.521 | -1.08 |

Coefficients of each annual fit (z-scored inputs, target scaled by its event-type sd; top 8 by |coef| of the 2018 fit, then the intercept):

| input | fit 2016 (n 716) | fit 2017 (n 842) | fit 2018 (n 968) |
|---|---|---|---|
| rx_ZF | 0.2341 | 0.4642 | 0.4923 |
| rx_ZN | 0.0238 | -0.0776 | -0.2003 |
| fomc_sep | 0.1910 | 0.1867 | 0.1826 |
| rx_6J | -0.1846 | -0.1759 | -0.1711 |
| fomc_pc | -0.1678 | -0.1705 | -0.1615 |
| rx_ZT | -0.0747 | -0.2062 | -0.1601 |
| rx_GC | 0.1336 | 0.1369 | 0.1494 |
| rx_ZB | -0.1798 | -0.0757 | -0.1023 |
| intercept | -0.0916 | -0.0967 | -0.0932 |
| M0 rx_ZN coef | 0.0134 | 0.0224 | 0.0228 |

All coefficients are in `results.json` (`chosen.h*.fits`).

## Chosen c = 0.01, horizon 30 minutes (tuning window, seen)

- IC 0.072 (t 1.22, n 379); M0 at the same c 0.020 (t 0.35); full minus M0 0.052.

| rule | trades | trades/yr | hit (gross) | gross/trade (RT) | gross t | net/trade (RT) | event-day net mean (RT) | NW t | best day (RT) | worst day (RT) | ex-best-5 mean (RT) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 190 | 63.3 | 0.489 | 2.78 | 1.70 | 1.78 | 1.024 | 1.09 | 80.2 | -67.5 | -0.019 |
| stress cost x2 | 190 | 63.3 | 0.489 | 2.78 | 1.70 | 0.78 | 0.448 | 0.48 | 79.2 | -68.5 | -0.588 |
| secondary |f| >= 3 RT | 258 | 86.0 | 0.504 | 2.12 | 1.53 | 1.12 | 0.877 | 0.82 | 80.2 | -69.2 | -0.229 |
| fill one bar later | 189 | 63.0 | 0.471 | 2.30 | 1.50 | 1.30 | 0.743 | 0.81 | 66.0 | -91.9 | -0.187 |
| M0, primary | 176 | 58.7 | 0.500 | 1.41 | 0.74 | 0.41 | 0.216 | 0.21 | 80.2 | -77.8 | -0.809 |

Event days 330; best day share of total net 0.24; net per trade without the best 1% of trades 0.95 RT; leave-one-year-out event-day net mean (RT): without 2016 -0.782, without 2017 1.425, without 2018 2.381.

Forecast quintiles (pooled 2016-2018; realised mean y_h, bp; a working forecast rises from Q1 to Q5):

| quintile | n | forecast mean bp | realised mean bp (se) |
|---|---|---|---|
| Q1 | 76 | -0.738 | -0.153 (0.179) |
| Q2 | 76 | -0.336 | -0.066 (0.081) |
| Q3 | 75 | -0.202 | 0.003 (0.106) |
| Q4 | 76 | -0.049 | -0.221 (0.124) |
| Q5 | 76 | 0.282 | 0.370 (0.150) |

| slice | IC (t) | n | trades | gross/trade (RT) | net/trade (RT) | event-day net mean (RT) | NW t |
|---|---|---|---|---|---|---|---|
| bls | 0.046 (0.51) | 154 | 65 | 1.58 | 0.58 | 0.246 | 0.17 |
| auction | 0.032 (0.44) | 201 | 104 | 1.32 | 0.32 | 0.165 | 0.27 |
| fomc | 0.509 (2.69) | 24 | 21 | 13.70 | 12.70 | 11.116 | 1.65 |
| 2016 | 0.249 (2.61) | 126 | 63 | 9.06 | 8.06 | 4.491 | 2.50 |
| 2017 | 0.061 (0.57) | 126 | 66 | 1.39 | 0.39 | 0.232 | 0.14 |
| 2018 | -0.143 (-1.53) | 127 | 61 | -2.21 | -3.21 | -1.845 | -2.07 |

Coefficients of each annual fit (z-scored inputs, target scaled by its event-type sd; top 8 by |coef| of the 2018 fit, then the intercept):

| input | fit 2016 (n 716) | fit 2017 (n 842) | fit 2018 (n 968) |
|---|---|---|---|
| rx_ZF | 0.3109 | 0.3957 | 0.4500 |
| rx_ZN | -0.1796 | -0.1897 | -0.3082 |
| rx_ZT | -0.1695 | -0.2093 | -0.1598 |
| fomc_sep | 0.1494 | 0.1528 | 0.1477 |
| twist_TB | 0.1457 | 0.1732 | 0.1470 |
| rx_GC | 0.1216 | 0.1452 | 0.1322 |
| fomc_pc | -0.1558 | -0.1429 | -0.1250 |
| rx_ZN_x_bls | 0.0939 | 0.0586 | 0.1218 |
| intercept | -0.1389 | -0.1329 | -0.1146 |
| M0 rx_ZN coef | 0.0486 | 0.0438 | 0.0436 |

All coefficients are in `results.json` (`chosen.h*.fits`).

## Replication: the frozen pipeline on ZF and ZB (tuning window)

| root | h | c | IC (t) | M0 IC (t) | IC 2016 / 2017 / 2018 | trades | gross/trade (own RT) | net/trade (own RT) | event-day net (own RT) | NW t |
|---|---|---|---|---|---|---|---|---|---|---|
| ZF | 15 | 0.001 | 0.148 (2.72) | -0.018 (-0.29) | 0.177 / 0.280 / 0.017 | 182 | 3.21 | 2.21 | 1.226 | 1.16 |
| ZF | 30 | 0.01 | 0.134 (2.38) | 0.027 (0.47) | 0.271 / 0.081 / 0.011 | 191 | 5.22 | 4.22 | 2.489 | 1.79 |
| ZB | 15 | 0.001 | 0.064 (1.14) | -0.007 (-0.12) | 0.186 / 0.042 / -0.071 | 174 | 5.91 | 4.91 | 2.607 | 1.91 |
| ZB | 30 | 0.01 | 0.040 (0.68) | -0.022 (-0.40) | 0.198 / 0.018 / -0.135 | 181 | 4.54 | 3.54 | 1.977 | 1.16 |

ZF and ZB money is in multiples of each root's own round trip.

## Impulse path (h30, chosen c)

Mean of sign(forecast) x (ZN yield at e+k minus yield at the decision e+2), bp (se). After e+3 (the fill) a positive value is the forecast direction realised.

| k (min from e) | -30 | -10 | -1 | 0 | 1 | 2 | 3 | 5 | 10 | 18 | 25 | 33 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mean bp (se) | -0.067 (0.077) | -0.153 (0.073) | -0.177 (0.070) | -0.168 (0.071) | -0.026 (0.031) | 0.000 (0.000) | 0.005 (0.023) | 0.023 (0.036) | 0.088 (0.046) | 0.121 (0.054) | 0.110 (0.059) | 0.122 (0.062) |

## What this says (tuning window, seen, not evidence)

1. **No horizon reaches t 2 on the tuning window.** 30 minutes (primary): IC 0.072
   (t 1.22) at c = 0.01; 15 minutes: IC 0.111
   (t 1.92) at c = 0.001. Both are positive and close to the README's
   expectation (section 4: a positive IC under t 2 is the most likely result; the holdout MDE is
   about 0.11, so an IC of this size would most likely not pass gate 1 on holdout A).
2. **The c choice is weakly determined.** At 30 minutes the pooled IC is flat over c = 0.001..1
   (0.070, 0.072, 0.072, 0.068, -0.012 for c = 0.001, 0.01, 0.1, 1, 10): the choice is
   noise between neighbours. At 15 minutes the IC falls monotonically in c
   (0.111, 0.103, 0.076, 0.047, 0.003), so the chosen c is at the edge of the registered grid (the
   least shrinkage on offer); the grid does not bracket an optimum.
3. **One year carries it.** At 30 minutes the IC is 0.249 in 2016,
   0.061 in 2017 and -0.143 in 2018 (2 of 3
   positive; gate 4 asks 3 of 4). Without 2016 the event-day net mean is -0.782 RT.
4. **Where the IC lives.** FOMC statements: IC 0.509 on
   24 events (t 2.69); BLS
   0.046 and auctions 0.032. The bulk of the
   events (BLS and auctions) carry little forecast, and a few dozen FOMC events cannot support a
   claim on their own.
5. **Not the first-minute ride (on this window).** M0 (the ZN reaction alone) has IC
   0.020 at 30 minutes and -0.003 at 15; the
   full model beats it by 0.052 and 0.114. The impulse path
   shows the forecast sign mostly agrees with the reaction sign (negative values before the
   decision), and the forecast-signed drift after the fill is about +0.1 bp by e+18 and flat after.
6. **What the ridge learnt is a curve composite plus a drift.** In the 2018 fit (30 minutes) the
   largest weights are rx_ZF 0.450, rx_ZN -0.308 and rx_ZT
   -0.160: opposite signs on reactions that are correlated
   0.97 (ZN-ZF) and 0.85 (ZN-ZT) in training, i.e.
   "ride the 5-year's reaction, fade the 10-year's and 2-year's relative to it". The signs are the
   same in all three annual fits, but with this little shrinkage it is the pattern most exposed to
   noise. The intercept is negative in every fit: in 2010-2015 the ZN yield fell after the fill on
   average (mean y_30 -0.221 bp, against an sd near 1.7 bp), so the
   model leans long ZN (0.82 of the 30-minute trades are long). That drift
   did not persist (mean y_30 -0.137, 0.087 and 0.010 bp
   in 2016, 2017 and 2018); long trades grossed 8.02,
   0.08 and -1.74
   RT a trade in those years. The ranking does not come from the lean: with each type's mean
   forecast removed (a diagnostic using the pooled window mean) the IC is
   0.081.
7. **Money (seen).** 30 minutes: 190 trades (63.3 a year),
   gross 2.78 RT and net 1.78 RT a
   trade; event-day net mean 1.024 RT, NW t
   1.09; at cost x 2 the net is 0.78 RT a
   trade (t 0.48); without the five best days the event-day mean is
   -0.019 RT. 15 minutes: net
   0.78 RT a trade, NW t 0.52, best day
   0.56 of the total net. The money is a few large FOMC and 2016
   days, not a steady edge.
8. **ZF replicates better than ZN; ZB worse.** ZF IC 0.134
   (t 2.38) at 30 minutes and 0.148
   (t 2.72) at 15; ZB 0.040 and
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
   01:00 PM. Tenor in years is the benchmark tenor: years + months / 12 rounded (9y10m -> 10,
   29y11m -> 30); reopening from the calendar flag. Auction rows closing at 11:30 are not events.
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
   by the median of the same measure over the previous (up to) 20 KEPT events of the same type
   (bls/auction/fomc); missing (NaN, later 0) when fewer than 5 earlier events exist.
12. **rv60_rel.** Square root of the sum of squared one-minute ZN yield changes on the as-of grid of
   closes at e-60, e-59, ..., e (60 changes), divided by the median of the same measure at the same
   New York minute over the previous 20 ZN sessions; missing when fewer than 10 of them have a
   value.
13. **on_range_bp.** log(max high / min low) x 1e4 / 6.3 over the ZN bars of the session that start
   before 08:20 New York (the session opens at 18:00, 18:30 in 2010, the previous evening).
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
