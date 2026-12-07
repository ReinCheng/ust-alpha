# TA-SCAN · Codex development screen

<!-- scan results begin -->

**No ZN setting passes to L1.**
The development scan evaluated 2,560 settings.
ZN has 0 Romano-Wolf rejections at 5% and 0 BH rejections at 10%.
The breadth rule identifies 0 cross-contract leads.

## Contract families

| Root | Sessions | RW rejects | BH rejects | SPA p | SPA best | Cutoff proxies |
|---|---:|---:|---:|---:|---|---:|
| ZN | 2,203 | 0 | 0 | 0.9840 | P02/60m/all | 12,405 |
| ZF | 2,203 | 0 | 0 | 0.9595 | K06/5m/quiet | 16,662 |
| TN | 767 | 0 | 0 | 0.7566 | R09/15m/all | 34,058 |
| ZB | 2,203 | 0 | 0 | 0.9645 | V06/15m/all | 17,100 |
| UB | 2,203 | 0 | 0 | 0.9420 | P06/30m/quiet | 39,945 |

## Top 20 ZN settings by daily net t

Hansen's SPA p for the whole ZN family is **0.9840**. Gross and net columns are yield bp per trade. MDE is yield bp per eligible day.

| Rule | Bar | Variant | Trades | Gross | Net | Net t | RW p | RW? | BH q | MDE |
|---|---:|---|---:|---:|---:|---:|---:|---|---:|---:|
| P02 | 60m | all | 166 | 0.399 | 0.344 | 2.014 | 0.9965 | No | 1.0000 | 0.0381 |
| K04 | 5m | quiet | 31 | 0.290 | 0.236 | 1.799 | 0.9995 | No | 1.0000 | 0.0054 |
| R05 | 60m | quiet | 1,101 | 0.126 | 0.071 | 1.748 | 0.9995 | No | 1.0000 | 0.0603 |
| S05 | 5m | quiet | 861 | 0.140 | 0.086 | 1.687 | 1.0000 | No | 1.0000 | 0.0586 |
| T14 | 60m | all | 274 | 0.290 | 0.236 | 1.672 | 1.0000 | No | 1.0000 | 0.0519 |
| V01 | 5m | all | 396 | 0.171 | 0.116 | 1.608 | 1.0000 | No | 1.0000 | 0.0385 |
| S07 | 5m | all | 1,504 | 0.149 | 0.094 | 1.392 | 1.0000 | No | 1.0000 | 0.1368 |
| K04 | 5m | all | 38 | 0.243 | 0.188 | 1.371 | 1.0000 | No | 1.0000 | 0.0070 |
| P02 | 60m | quiet | 116 | 0.250 | 0.196 | 1.370 | 1.0000 | No | 1.0000 | 0.0223 |
| K06 | 15m | all | 3 | 1.417 | 1.362 | 1.312 | 1.0000 | No | 1.0000 | 0.0042 |
| V06 | 15m | all | 1,712 | 0.122 | 0.067 | 1.311 | 1.0000 | No | 1.0000 | 0.1177 |
| V06 | 30m | all | 1,293 | 0.140 | 0.086 | 1.201 | 1.0000 | No | 1.0000 | 0.1238 |
| K06 | 15m | quiet | 3 | 1.093 | 1.038 | 1.093 | 1.0000 | No | 1.0000 | 0.0038 |
| K04 | 60m | all | 1 | 0.584 | 0.530 | 1.001 | 1.0000 | No | 1.0000 | 0.0007 |
| K04 | 60m | quiet | 1 | 0.584 | 0.530 | 1.001 | 1.0000 | No | 1.0000 | 0.0007 |
| V01 | 60m | all | 188 | 0.257 | 0.202 | 1.000 | 1.0000 | No | 1.0000 | 0.0511 |
| V01 | 5m | quiet | 309 | 0.103 | 0.048 | 0.998 | 1.0000 | No | 1.0000 | 0.0200 |
| P06 | 30m | quiet | 26 | 0.270 | 0.216 | 0.893 | 1.0000 | No | 1.0000 | 0.0084 |
| K02 | 30m | all | 396 | 0.120 | 0.066 | 0.763 | 1.0000 | No | 1.0000 | 0.0459 |
| S05 | 5m | all | 1,187 | 0.115 | 0.061 | 0.723 | 1.0000 | No | 1.0000 | 0.1346 |

## Gross mean per trade by family

Yield bp, weighted by trade count across settings. A dash represents zero trades.

### All

| Family | Bar | ZN | ZF | TN | ZB | UB |
|---|---:|---:|---:|---:|---:|---:|
| T | 5m | -0.003 | 0.007 | -0.016 | 0.011 | 0.006 |
| T | 15m | 0.016 | 0.009 | -0.038 | 0.032 | 0.028 |
| T | 30m | -0.023 | -0.039 | -0.041 | 0.029 | 0.033 |
| T | 60m | 0.000 | -0.013 | -0.092 | 0.033 | 0.050 |
| R | 5m | 0.004 | 0.000 | 0.007 | 0.001 | -0.001 |
| R | 15m | -0.012 | 0.000 | 0.025 | -0.023 | -0.017 |
| R | 30m | 0.017 | 0.010 | 0.059 | -0.011 | -0.014 |
| R | 60m | 0.020 | 0.014 | 0.088 | -0.023 | -0.027 |
| V | 5m | -0.014 | -0.004 | -0.001 | -0.001 | 0.002 |
| V | 15m | 0.025 | 0.011 | 0.002 | 0.030 | 0.013 |
| V | 30m | 0.011 | -0.001 | -0.029 | 0.048 | 0.035 |
| V | 60m | 0.029 | -0.002 | -0.069 | 0.017 | 0.034 |
| S | 5m | -0.004 | 0.000 | -0.005 | 0.023 | 0.020 |
| M | 5m | 0.020 | 0.024 | -0.030 | 0.019 | 0.036 |
| U | 5m | -0.015 | -0.003 | -0.018 | 0.001 | -0.004 |
| U | 15m | 0.001 | 0.014 | -0.025 | 0.022 | 0.017 |
| U | 30m | -0.001 | 0.033 | -0.051 | 0.018 | 0.024 |
| U | 60m | 0.040 | 0.049 | -0.022 | 0.038 | 0.019 |
| K | 5m | -0.002 | -0.006 | 0.013 | -0.000 | 0.007 |
| K | 15m | -0.015 | -0.008 | -0.009 | -0.003 | -0.002 |
| K | 30m | 0.016 | -0.004 | 0.052 | 0.013 | 0.007 |
| K | 60m | -0.096 | -0.027 | 0.084 | 0.047 | 0.032 |
| P | 5m | 0.002 | 0.008 | -0.005 | 0.007 | 0.005 |
| P | 15m | -0.014 | -0.003 | -0.040 | 0.011 | 0.013 |
| P | 30m | -0.004 | -0.011 | 0.030 | 0.014 | 0.041 |
| P | 60m | 0.066 | -0.038 | -0.068 | 0.012 | 0.040 |
| X | 5m | 0.007 | 0.010 | -0.018 | 0.007 | 0.012 |
| X | 15m | 0.018 | -0.050 | -0.106 | 0.065 | 0.042 |
| I | 15m | 0.028 | 0.012 | 0.050 | 0.029 | 0.047 |
| I | 60m | -0.481 | -0.104 | -3.318 | -0.329 | -0.188 |

### Quiet

| Family | Bar | ZN | ZF | TN | ZB | UB |
|---|---:|---:|---:|---:|---:|---:|
| T | 5m | 0.006 | 0.010 | 0.006 | 0.012 | 0.012 |
| T | 15m | 0.005 | 0.004 | -0.013 | 0.015 | 0.024 |
| T | 30m | -0.020 | -0.020 | -0.033 | 0.006 | 0.019 |
| T | 60m | -0.021 | -0.019 | -0.042 | -0.005 | 0.013 |
| R | 5m | -0.002 | -0.004 | -0.006 | -0.004 | -0.005 |
| R | 15m | -0.004 | -0.006 | 0.000 | -0.010 | -0.019 |
| R | 30m | 0.016 | 0.013 | 0.031 | -0.002 | -0.015 |
| R | 60m | 0.031 | 0.022 | 0.045 | 0.009 | -0.006 |
| V | 5m | -0.010 | -0.008 | 0.003 | -0.000 | -0.004 |
| V | 15m | 0.005 | 0.013 | 0.019 | 0.018 | 0.006 |
| V | 30m | -0.001 | 0.004 | 0.004 | 0.034 | 0.032 |
| V | 60m | -0.012 | -0.015 | 0.001 | -0.005 | 0.009 |
| S | 5m | -0.004 | -0.004 | 0.015 | 0.011 | 0.003 |
| M | 5m | 0.007 | 0.016 | -0.026 | 0.006 | 0.028 |
| U | 5m | -0.011 | 0.001 | -0.010 | 0.003 | 0.001 |
| U | 15m | -0.005 | 0.000 | -0.018 | 0.016 | 0.018 |
| U | 30m | 0.008 | 0.019 | -0.049 | 0.005 | 0.015 |
| U | 60m | 0.003 | 0.007 | -0.026 | 0.014 | 0.018 |
| K | 5m | 0.002 | -0.011 | 0.009 | -0.001 | 0.006 |
| K | 15m | -0.024 | -0.021 | -0.001 | -0.010 | -0.012 |
| K | 30m | 0.016 | 0.032 | 0.062 | 0.031 | -0.014 |
| K | 60m | -0.003 | -0.019 | 0.061 | 0.074 | 0.023 |
| P | 5m | 0.005 | 0.014 | 0.004 | 0.008 | 0.005 |
| P | 15m | 0.002 | -0.006 | 0.008 | 0.011 | 0.014 |
| P | 30m | -0.004 | 0.017 | 0.008 | 0.002 | 0.045 |
| P | 60m | 0.011 | -0.014 | -0.025 | 0.015 | 0.023 |
| X | 5m | 0.006 | 0.008 | -0.018 | 0.005 | 0.010 |
| X | 15m | -0.048 | -0.078 | -0.005 | -0.004 | 0.007 |
| I | 15m | 0.015 | 0.013 | 0.073 | 0.010 | 0.030 |
| I | 60m | 0.079 | 0.130 | — | 0.119 | 0.303 |

Reproduce with `uv run --locked python research/signals/L0/codex/ta_scan/scan.py` and the frozen development extract in `USTALPHA_DATA_DIR`.

[Technical-analysis catalogue](../../../../lit/technical_analysis/catalogue.md) · [L0 batch 7 pre-registration](../../batch_2026-12-07_ta.md)

<!-- scan results end -->

## Readings fixed before scoring

- **Clock and sample.** The extract's roll table defines the eligible sessions and dated front.
  Changes of front ID or symbol reset indicator history. Within a spell, indicators use all
  observed bars unless the rule is session-specific. Fixed bins contain only observed minutes.
  A bar is available at its scheduled end. An ordinary fill requires the exact next minute's
  close, and the fill time controls entry eligibility. Cancel a missing entry. Carry an unfilled
  exit to the next decision with an available fill. For a scheduled intraday or quiet cutoff use
  the latest observed close at or before the cutoff in that trading window as the price proxy if
  the cutoff minute is absent. Mark the scheduled exit at its cutoff time and count these
  proxies. Quiet windows start at 08:00, 09:30, 12:30 on coupon auction days and 13:30 on FOMC
  days. Flatten one minute before the start and allow entries again at the end. FOMC dates and
  coupon auction dates determine the day flags, with the catalogue's fixed clock. The BLS and
  timed FOMC files add no windows. Count zero P&L on eligible dates with no fills.
- **Position and accounting.** Signal rules use the position actually filled. A regime can
  enter again when the window reopens. Crosses and completed patterns must occur afresh. A plain
  exit takes precedence over a new entry, with same-fill reversal only for rules marked flip.
  Occurrences after the entry window may still close a position. A timed bar exit counts observed
  completed bars from the signal bar. Gross is signed percentage price change divided by the
  registered duration, expressed in yield bp of P&L per unit DV01. A reversal closes one trade
  and opens another with a cost on each side. Net hit rate requires strictly positive net P&L.
- **Indicators.** Crossings require strictly beyond the current threshold and at or on the other
  side previously. Ties are neutral entries and flip rules retain the position until opposite.
  EMA uses its usual recursive smoothing from the first observation and waits one full span for
  availability. Wilder averages use a simple-average seed. Bollinger variance uses divisor n.
  Prior Donchian extremes exclude the deciding bar. Flat bounded oscillators fire no threshold
  event. For T05, a histogram zero crossing is directional even if MACD confirmation fails on
  exit. T11 uses Wilder DM/TR and ADX. T12 starts from the first two closes and clamps SAR to the
  two preceding extremes. T13 starts with the upper band and then ratchets the active band. T14
  compares the close to the cloud displaced forward 26 bars from its historical calculation.
  T15 Aroon uses ages 0–25 with the latest tied extreme. T16 uses the OLS slope t with intercept.
  T17 seeds KAMA with the prior close before the first 10-bar efficiency estimate. T19 targets
  flat for an exactly zero 12-bar return. T21 uses a 9-bar SMA signal. T22 requires all three
  candles to have the same color and no opposite wick, including equality at the body edge.
- **Oscillators and ranges.** R02 and X01 use the specified two-period price RSI. For R11 and
  R12, compare the indicator on a strict new 20-bar high/low to its value at the previous such
  event on that side. R13 exits on the return through 50. V01 arms on a trailing 120-bar low
  bandwidth and consumes it on the first later close beyond a band. V02 permits NR7 ties and
  tests the next close against the NR7 extremes. V03 keeps the mother range until a close breaks
  it. V04–V06 compare to ATR on the deciding bar. V06 mirrors both the channel and EMA exit.
- **Session levels.** The session rules use 5-minute decisions and at most one filled trade per
  session under the registration's power convention. Range endpoints refer to half-open input
  intervals. S01–S03 use the first close beyond the completed range. S04–S08 use observed prior
  RTH levels in the same roll spell, with the last observed RTH close for the floor pivot. S05
  allows a same-bar excursion or a return from the preceding outside close. S06 uses minutes
  starting 18:00–08:19. S07 uses high/low touches approached from inside. S08 requires a close
  crossing the pivot level. S09–S10 use cumulative one-minute typical price weighted by volume.
  Bands use the volume-weighted population standard deviation. S11 fades the first touch of
  each half-point level from one side, skipping simultaneous two-sided touches, and checks the
  8-tick target on the close relative to the actual fill. S12 crosses the two-tick offset and
  exits back through its frozen round level. S13–S14 approximate volume-at-price by assigning
  minute volume to its close. Start at the lowest tied point of control and add the neighboring
  tick with greater volume, breaking ties downwards, until at least 70% is included. S13 requires
  two consecutive closes inside after an outside open. S14 requires the first 5-minute close to
  remain outside on the opening side. S15 uses the exact 08:20 open and previous 15:00 close,
  enters on the first completed RTH bar while the gap remains unfilled, and exits on a high/low
  touch or the scheduled 11:00 close. S16 takes the latest tied extrema of the preceding 60 bars
  of the current Globex session, compares the swing to current ATR, and requires the previous
  close in the retracement band and the current close moving with the swing. Freeze the swing
  and stop levels at entry. Round-number rules use the CME outright tick for each root.
  [CME Treasury futures specifications](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)
- **Published and cross-market rules.** M01–M03 decide on the 5-minute grid at 14:25. The 08:20
  start is the exact minute open, and 08:50, 14:25 and prior 15:00 are exact minute closes. M02
  requires the same roll spell. U02/U03 use the median of the prior 20 sessions at the same
  local bar time within the roll spell. X01 uses the 5-minute grid, X02 the 15-minute grid, and
  X03 the 5-minute grid. Higher-frequency decisions may use the most recent completed same-spell
  higher-timeframe bar, including an exactly simultaneous close. I01 and I02 use 15- and
  60-minute grids respectively, pairing exact completed closes and using the traded root in
  place of ZN for breadth. Fit sample moments on paired close-to-close returns from the prior
  20 completed sessions within both current roll spells. Each return lies within one session
  and contract in both markets.
  I01 centers ES's trigger z-score and uses the raw ES return sign times the correlation sign.
  I02 uses the opposite price directions of the risk-on/off pair, requires each magnitude to
  exceed its own historical standard deviation, and measures the directional beta gap against
  one historical residual standard deviation. Use the specified zero-intercept prediction
  beta times ES return, with beta estimated from covariance and variance. I01/I02 hold wall
  minutes from the entry fill. A missing timed exit print is sought in subsequent minutes up
  to the window cutoff.
- **Candlesticks.** Trend context is all five closes before the pattern above or below their
  own SMA(10). Engulfing requires full inclusion of the previous body and at least one strict
  edge. Hammers/shooting stars use the stated shadow tests and positive body. Doji uses the
  specified preceding five-bar move as its context. Soldiers/crows obey the catalogue's
  continuation direction, with progressively stronger closes, opens inside the preceding
  body, bodies greater than half range and trend-side shadows at most 10% of range. The first
  and third star candles have bodies greater than half range, the middle body is at most half
  the first, its body gaps away from the first, and the third close crosses the first midpoint.
  Piercing/dark cloud uses a gap beyond the prior low/high, a first body greater than half
  range and a second close past midpoint inside that body.
- **Chart patterns.** P01–P05 use a Gaussian Nadaraya–Watson smoother in each trailing 38-bar
  window. Minimize leave-one-out price error over 40 logarithmically spaced bandwidths from
  0.1 to 37 bars with a limiting
  all-neighbor fit, then multiply by 0.3. Detect a turn from the smoothed slope and use the raw
  extremum in the three-bar neighborhood. The last smoothed turn must be on the penultimate
  bar and the final raw pivot must predate the decision. Use the article's five-extrema geometry
  and tolerances. For P05, the first and terminal pivots of that five-extrema sequence must be
  over 22 bars apart, with the terminal pivot the more extreme of the subsequent same-side
  pivots. P01/P02/P05 reverse when confirmed and invalidate at the head or most extreme peak
  or trough. P03 waits for a close beyond the latest peak or trough. P04 uses the full rectangle
  boundaries. A new same-type pattern replaces a pending breakout, and a close back through the
  breached boundary invalidates it. P06 uses the shortest qualifying channel of 5–15 bars, a
  countertrend close displacement of at most half the 10-bar pole, and a negative OLS slope of
  channel bar ranges. The opposite channel edge invalidates the breakout.
  [Lo, Mamaysky and Wang (2000), sections I–II](https://business.columbia.edu/sites/default/files-efs/pubfiles/19268/Lo-Mamaysky_wang_foundations.pdf)
- **Inference.** Use one-sided tests of positive net daily mean. The stationary bootstrap draws
  whole session rows, jointly across settings, with circular blocks of mean length 5 and a fixed
  seed. Romano–Wolf uses centered draws, the full-sample Newey–West studentizers and a monotone
  stepdown. BH uses the one-sided asymptotic Newey–West p-values over all 512 settings, including
  zero-trade settings with p = 1. Hansen's consistent SPA tests the best SPA statistic in the
  contract family against flat. Use the stationary-bootstrap long-run variance for SPA. MDE is
  2 times the daily Newey–West long-run SD over the square root of 1,008 validation sessions,
  carrying forward the development daily trade frequency and dependence. Treat absent or flat
  sub-periods as zero positive signs. Gross-map cells pool trade P&L within each family, size,
  variant and contract. Infer on the full aligned daily series in memory and export only
  per-setting aggregates. The trial log uses one JSON object per setting with all six metrics.
  [Romano and Wolf (2005)](https://doi.org/10.1111/j.1468-0262.2005.00615.x),
  [Hansen (2005)](https://ideas.repec.org/a/bes/jnlbes/v23y2005p365-380.html)
