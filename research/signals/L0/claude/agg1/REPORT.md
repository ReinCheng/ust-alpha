# AGG-1 L0 screen (Claude, run `claude-r0-20261207`, extract l0b11, cost `desk-v1`)

Card I6 of `research/signals/L0/batch_2026-12-07_intraday.md`. Code `agg1.py` (synthetic tests
`test_agg1.py`), numbers `results.json`, records `trials.jsonl` (126 rows). Report text written by
the screening agent; filed by Claude at intake.

**Verdict: H1 fails every pass rule. AGG-1 stops at L0.** Summing five weak intraday edges into one
netted ZN position does not turn them into a positive net, and 2016-18 is clearly negative.

All numbers are yield bp per day per USD 3k DV01 unit; every unit traded pays one desk-v1 order at
USD 3k. Window: the walk-forward out-of-sample years 2012-2018 (1,749 days). t is Newey-West on the
daily series. All five components were built; none was dropped.

## 1. Each component alone, ZN, band 1

| component | gross (t) | net (t) | units traded/day | gross/cost |
|---|---|---|---|---|
| XA-1 own 5-min reversal | +0.092 (2.09) | -0.485 (-9.70) | 21.3 | 0.16 |
| SEAS-1 close | -0.017 (-0.86) | -0.090 (-4.53) | 2.7 | <0 |
| OFI-1b strip fade | +0.040 (2.63) | -0.012 (-0.76) | 1.9 | 0.78 |
| CRV-1 2s10s, ZN leg | +0.030 (0.54) | -0.135 (-2.45) | 6.1 | 0.18 |
| VOLREV-1 (I3) | +0.060 (1.89) | -0.042 (-1.32) | 3.8 | 0.59 |

Walk-forward slopes: XA-1, SEAS-1 and OFI-1b are positive every year and shrink over time; CRV-1 is
about zero; VOLREV-1's slope turns negative from 2014, so the walk-forward flips its sign. SEAS-1 has a
positive training slope but loses gross out of sample.

## 2. Aggregate H1, ZN, band 1

- Gross +0.121 (t 1.43); net **-0.878 (t -9.72)**; Sharpe -3.9.
- 36.8 units traded a day, 16.2 position changes a day, mean |position| 0.64; gross per unit traded
  0.0033 bp; gross is 0.12x cost (the rule needs 3x).
- Sub-periods (net / gross): 2012 -1.203 / +0.086; 2013-15 -0.921 / +0.028; **2016-18 -0.727
  (t -6.22) / +0.227 (gross t 1.99)**. The walk-forward starts in 2012, so the batch's 2010-12
  sub-period is read as 2012 alone.
- By year (net): 2012 -1.20, 2013 -1.09, 2014 -1.11, 2015 -0.56, 2016 -1.11, 2017 -0.31, 2018 -0.77.
- Concentration: every leave-one-year-out t lies between -8.5 and -9.8; without the best 1% of days
  -0.98. Validation MDE 0.22 bp. Entry one bar later: net -0.97, gross +0.03. Stress (one tick plus
  USD 2.50 per round trip): -4.04.
- Impulse path (28,362 position changes): trades fade the previous 5 minutes (+0.26 bp against the
  trade before the fill) and earn only +0.004 to +0.008 bp after it.

## 3. Correlation of component forecasts (ZN)

All pairwise |r| < 0.10 (largest XA-1 with OFI-1b 0.09, CRV-1 with VOLREV-1 0.07). Share of minutes
active: XA-1 10%, SEAS-1 7%, OFI-1b 2%, CRV-1 25%, VOLREV-1 9%. The components are nearly
independent, so overlap is not what sinks the aggregate: the edge per trade is.

## 4. Bands, ZN

| band | gross (t) | net (t) | units traded/day | gross/cost | 2016-18 net |
|---|---|---|---|---|---|
| 0.5 | +0.131 (1.53) | -0.943 (-10.29) | 39.5 | 0.12 | -0.86 |
| 1 | +0.121 (1.43) | -0.878 (-9.72) | 36.8 | 0.12 | -0.73 |
| 2 | +0.135 (1.48) | -0.652 (-6.90) | 28.9 | 0.17 | -0.51 |

## 5. ZF

Band 1: gross +0.002 (t 0.03), net -0.800 (t -10.08), 40.5 units a day; sub-period net 2012 -0.77,
2013-15 -0.74, 2016-18 -0.87. Band 0.5 -0.851, band 2 -0.653. Every ZF component alone is negative
net (best OFI-1b -0.008, gross t 2.16).

## 6. EXEC-1 sensitivity (ZN band 1; sensitivity, not a decision)

A flat per-order saving from passive execution (EXEC-1 FINAL):

| saving per order (bp) | net (t) |
|---|---|
| 0.026 (estimate) | +0.082 (0.97) |
| 0.030 (confirm) | +0.121 (1.43) |
| 0.013 (review's net passive gain) | -0.400 (-4.61) |

Even with near-free execution t stays below 2, and EXEC-1's review says signals that agree with the
book keep less than half of the saving.

## Diagnostics and multiple testing

Holding sigma fixed per day (not registered) does not cut trading (about 39 units a day, net -1.04):
turnover comes from components switching on and off, not from sigma noise. Minimum Holm-adjusted p
across 18 secondaries: 1.0.

## Pass rule

| rule | result |
|---|---|
| net t >= 2 | fails (-9.72) |
| sign in 2 of 3 sub-periods | 0 of 3 |
| positive in 2016-18 | fails |
| gross >= 3x desk round trip | 0.12x |
| validation MDE <= development mean | fails |

## Method choices (interpretations where the card is open; all in the `agg1.py` docstring)

- Each component is its registered position rule with the batch's one-minute fill delay; its forecast
  is a walk-forward slope (regression through the origin of the next one-minute return on that
  position, refit each January on earlier years), so all five share one time scale (bp per minute).
- Sigma: sd of one-minute returns over the last 30 minutes. Lambda: median |w| = 1 over training
  minutes with a non-zero summed forecast.
- SEAS-1: 14:30 decision, fill 14:31, held to 15:00. OFI-1b: ZF's frozen strip signal applied to the
  traded root. CRV-1 for ZF: 2s5s with ZF as the long leg. Duration proxies from `engine.py`, plus ZT
  1.9 from CRV-1's registration.
- Data gaps: no 10:00 release calendar in the extract, so VOLREV-1 blocks 10:00-10:09 daily; each root
  uses its front contract by volume with no first-notice switch.

## Plain language

The five small edges are real in gross terms but tiny once trades fill a minute late. Added together
they make about 0.12 bp a day, while the combined position changes so often that costs are about eight
times that. In 2016-18 the gross rises to about 0.23 bp a day, but net is still -0.73. Aggregating
weak minute-level edges does not pay at desk cost; the lesson for the book is that a sleeve needs a
gross edge per trade of the same order as one order's cost before combination can help.

Intake note (Claude): candidate ids were normalised to `<ID>/<hypothesis>/<variant>` (dashes dropped from the hypothesis part, a fourth segment joined with `_`) and walk-forward rows recorded as sample `development`; values unchanged.
