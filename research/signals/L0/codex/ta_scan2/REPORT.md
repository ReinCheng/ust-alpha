# TA-SCAN wave 2 · Codex independent screen

## Results

**Advance to L1** · W17/all, W17/quiet.
Cross-contract leads at the RW threshold · W20/quiet (ZB, UB).

Run `codex-r0-20261207` · code `c581756ddf843051` · 90 settings per contract · 450 trials · registered combined count **2,650**.

| Root | Sessions | RW rejections | BH q ≤ 0.10 | SPA p | Highest daily net t | Net t |
|---|---:|---:|---:|---:|---|---:|
| ZF | 2,202 | 2 | 5 | 0.000 | W17/quiet | 9.46 |
| ZN | 2,202 | 2 | 4 | 0.000 | W17/quiet | 9.04 |
| TN | 766 | 2 | 2 | 0.000 | W17/quiet | 6.77 |
| ZB | 2,202 | 3 | 3 | 0.000 | W17/quiet | 9.48 |
| UB | 2,202 | 6 | 7 | 0.000 | W17/quiet | 11.40 |

### ZN settings

Gross, net and validation MDE are in yield bp per trade. Daily MDE is in yield bp per eligible session. A dagger marks a same-day adaptation.

| Rule / variant | Trades | Gross | Net | Daily net t | RW p | BH q | Val. MDE | Daily MDE |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| W17/quiet | 1,112 | 0.759 | 0.704 | 9.04 | 0.000 | 0.000 | 0.221 | 0.1116 |
| W17/all | 1,121 | 0.781 | 0.726 | 7.37 | 0.000 | 0.000 | 0.275 | 0.1399 |
| W18/quiet | 505 | 0.316 | 0.262 | 2.80 | 0.196 | 0.076 | 0.268 | 0.0615 |
| W20/quiet | 373 | 0.392 | 0.338 | 2.64 | 0.284 | 0.094 | 0.367 | 0.0622 |
| W44/quiet | 40 | 0.927 | 0.872 | 2.40 | 0.450 | 0.147 | 0.893 | 0.0162 |
| W07/quiet | 77 | 0.299 | 0.245 | 1.13 | 1.000 | 1.000 | 0.643 | 0.0225 |
| W01/quiet | 1,752 | 0.085 | 0.031 | 0.73 | 1.000 | 1.000 | 0.131 | 0.1040 |
| W09/all | 10 | 0.327 | 0.273 | 0.48 | 1.000 | 1.000 | 1.743 | 0.0079 |
| W35/quiet | 52 | 0.080 | 0.026 | 0.41 | 1.000 | 1.000 | 0.194 | 0.0046 |
| W10/all | 300 | 0.105 | 0.050 | 0.37 | 1.000 | 1.000 | 0.397 | 0.0542 |
| W20/all | 399 | 0.113 | 0.059 | 0.34 | 1.000 | 1.000 | 0.504 | 0.0914 |
| W07/all | 77 | 0.143 | 0.089 | 0.25 | 1.000 | 1.000 | 1.041 | 0.0364 |
| W44/all | 45 | 0.159 | 0.105 | 0.25 | 1.000 | 1.000 | 1.171 | 0.0239 |
| W04/quiet | 231 | 0.084 | 0.029 | 0.25 | 1.000 | 1.000 | 0.347 | 0.0364 |
| W19/quiet | 1,545 | 0.057 | 0.003 | 0.05 | 1.000 | 1.000 | 0.145 | 0.1021 |
| W02/quiet † | 631 | 0.053 | -0.001 | -0.02 | 1.000 | 1.000 | 0.257 | 0.0738 |
| W09/quiet | 10 | 0.007 | -0.048 | -0.12 | 1.000 | 1.000 | 1.264 | 0.0057 |
| W06/quiet | 126 | 0.032 | -0.022 | -0.14 | 1.000 | 1.000 | 0.443 | 0.0254 |
| W33/quiet | 637 | 0.043 | -0.011 | -0.28 | 1.000 | 1.000 | 0.119 | 0.0345 |
| W21/all † | 418 | 0.020 | -0.034 | -0.30 | 1.000 | 1.000 | 0.326 | 0.0619 |
| W42/quiet | 213 | 0.017 | -0.038 | -0.36 | 1.000 | 1.000 | 0.315 | 0.0304 |
| W38/quiet | 750 | 0.031 | -0.024 | -0.63 | 1.000 | 1.000 | 0.111 | 0.0379 |
| W24/quiet | 691 | 0.024 | -0.031 | -0.63 | 1.000 | 1.000 | 0.146 | 0.0459 |
| W05/quiet | 214 | -0.017 | -0.071 | -0.66 | 1.000 | 1.000 | 0.304 | 0.0296 |
| W24/all | 847 | 0.005 | -0.050 | -0.72 | 1.000 | 1.000 | 0.220 | 0.0846 |
| W13/quiet | 65 | -0.083 | -0.138 | -0.80 | 1.000 | 1.000 | 0.521 | 0.0154 |
| W28/all | 968 | 0.014 | -0.040 | -0.83 | 1.000 | 1.000 | 0.146 | 0.0643 |
| W40/all | 250 | -0.158 | -0.212 | -1.07 | 1.000 | 1.000 | 0.519 | 0.0589 |
| W03/quiet | 387 | -0.037 | -0.091 | -1.08 | 1.000 | 1.000 | 0.254 | 0.0447 |
| W23/all | 955 | -0.037 | -0.091 | -1.20 | 1.000 | 1.000 | 0.219 | 0.0948 |
| W02/all † | 691 | -0.113 | -0.167 | -1.39 | 1.000 | 1.000 | 0.344 | 0.1078 |
| W08/quiet | 3 | -1.526 | -1.581 | -1.39 | 1.000 | 1.000 | 2.474 | 0.0034 |
| W21/quiet † | 175 | -0.105 | -0.159 | -1.43 | 1.000 | 1.000 | 0.336 | 0.0267 |
| W33/all | 2,002 | -0.000 | -0.055 | -1.43 | 1.000 | 1.000 | 0.115 | 0.1045 |
| W22/quiet † | 166 | -0.083 | -0.138 | -1.51 | 1.000 | 1.000 | 0.268 | 0.0202 |
| W30/all | 2,044 | -0.008 | -0.062 | -1.51 | 1.000 | 1.000 | 0.121 | 0.1122 |
| W42/all | 811 | -0.066 | -0.120 | -1.57 | 1.000 | 1.000 | 0.234 | 0.0863 |
| W31/all | 118 | -0.042 | -0.097 | -1.57 | 1.000 | 1.000 | 0.181 | 0.0097 |
| W04/all | 234 | -0.260 | -0.315 | -1.62 | 1.000 | 1.000 | 0.559 | 0.0595 |
| W43/quiet | 559 | -0.037 | -0.091 | -1.64 | 1.000 | 1.000 | 0.166 | 0.0421 |
| W12/quiet † | 55 | -0.360 | -0.414 | -1.67 | 1.000 | 1.000 | 0.720 | 0.0180 |
| W08/all | 4 | -3.165 | -3.219 | -1.92 | 1.000 | 1.000 | 1.742 | 0.0032 |
| W32/all | 468 | -0.081 | -0.135 | -1.98 | 1.000 | 1.000 | 0.207 | 0.0440 |
| W13/all | 69 | -0.315 | -0.370 | -1.98 | 1.000 | 1.000 | 0.567 | 0.0178 |
| W06/all | 126 | -0.439 | -0.493 | -2.00 | 1.000 | 1.000 | 0.701 | 0.0401 |
| W19/all | 1,574 | -0.114 | -0.169 | -2.14 | 1.000 | 1.000 | 0.228 | 0.1630 |
| W28/quiet | 856 | -0.023 | -0.078 | -2.15 | 1.000 | 1.000 | 0.108 | 0.0420 |
| W30/quiet | 1,811 | -0.014 | -0.068 | -2.28 | 1.000 | 1.000 | 0.091 | 0.0749 |
| W40/quiet | 210 | -0.218 | -0.273 | -2.43 | 1.000 | 1.000 | 0.329 | 0.0314 |
| W03/all | 389 | -0.318 | -0.372 | -2.55 | 1.000 | 1.000 | 0.435 | 0.0769 |
| W23/quiet | 536 | -0.101 | -0.155 | -2.64 | 1.000 | 1.000 | 0.172 | 0.0419 |
| W22/all † | 335 | -0.260 | -0.314 | -2.75 | 1.000 | 1.000 | 0.333 | 0.0507 |
| W38/all | 1,897 | -0.049 | -0.103 | -2.81 | 1.000 | 1.000 | 0.112 | 0.0969 |
| W12/all † | 59 | -0.786 | -0.840 | -2.85 | 1.000 | 1.000 | 0.823 | 0.0221 |
| W43/all | 1,648 | -0.059 | -0.114 | -2.86 | 1.000 | 1.000 | 0.123 | 0.0924 |
| W18/all | 553 | -0.269 | -0.323 | -2.96 | 1.000 | 1.000 | 0.316 | 0.0795 |
| W05/all | 218 | -0.510 | -0.564 | -3.00 | 1.000 | 1.000 | 0.538 | 0.0532 |
| W45/all | 1,959 | 0.011 | -0.043 | -3.12 | 1.000 | 1.000 | 0.039 | 0.0349 |
| W45/quiet | 1,899 | 0.013 | -0.041 | -3.32 | 1.000 | 1.000 | 0.035 | 0.0304 |
| W15/quiet † | 256 | -0.301 | -0.356 | -3.32 | 1.000 | 1.000 | 0.296 | 0.0344 |
| W15/all † | 286 | -0.455 | -0.509 | -3.48 | 1.000 | 1.000 | 0.433 | 0.0563 |
| W34/all | 531 | -0.207 | -0.261 | -3.64 | 1.000 | 1.000 | 0.205 | 0.0494 |
| W27/all | 328 | -0.102 | -0.157 | -3.71 | 1.000 | 1.000 | 0.121 | 0.0180 |
| W27/quiet | 292 | -0.107 | -0.161 | -3.79 | 1.000 | 1.000 | 0.122 | 0.0161 |
| W16/all | 866 | -0.086 | -0.140 | -4.21 | 1.000 | 1.000 | 0.100 | 0.0392 |
| W31/quiet | 68 | -0.052 | -0.106 | -4.28 | 1.000 | 1.000 | 0.063 | 0.0020 |
| W01/all | 1,757 | -0.263 | -0.317 | -4.32 | 1.000 | 1.000 | 0.214 | 0.1705 |
| W26/all | 1,209 | -0.143 | -0.198 | -4.60 | 1.000 | 1.000 | 0.122 | 0.0668 |
| W16/quiet | 785 | -0.093 | -0.148 | -4.78 | 1.000 | 1.000 | 0.094 | 0.0334 |
| W26/quiet | 1,043 | -0.131 | -0.185 | -4.93 | 1.000 | 1.000 | 0.106 | 0.0503 |
| W34/quiet | 517 | -0.224 | -0.279 | -5.71 | 1.000 | 1.000 | 0.143 | 0.0335 |
| W36/quiet | 316 | -0.086 | -0.140 | -6.04 | 1.000 | 1.000 | 0.066 | 0.0094 |
| W35/all | 2,190 | 0.014 | -0.040 | -6.09 | 1.000 | 1.000 | 0.020 | 0.0199 |
| W41/all | 1,198 | -0.069 | -0.123 | -6.58 | 1.000 | 1.000 | 0.053 | 0.0288 |
| W36/all | 353 | -0.094 | -0.149 | -6.70 | 1.000 | 1.000 | 0.064 | 0.0103 |
| W29/quiet | 344 | -0.256 | -0.310 | -6.70 | 1.000 | 1.000 | 0.134 | 0.0210 |
| W41/quiet | 816 | -0.089 | -0.143 | -6.82 | 1.000 | 1.000 | 0.061 | 0.0225 |
| W29/all | 403 | -0.276 | -0.330 | -7.21 | 1.000 | 1.000 | 0.130 | 0.0237 |
| W37/all | 2,017 | -0.058 | -0.112 | -7.57 | 1.000 | 1.000 | 0.046 | 0.0418 |
| W14/quiet | 217 | -0.519 | -0.574 | -8.36 | 1.000 | 1.000 | 0.155 | 0.0153 |
| W14/all | 288 | -0.481 | -0.535 | -8.39 | 1.000 | 1.000 | 0.148 | 0.0194 |
| W39/quiet | 1,293 | -0.160 | -0.214 | -8.81 | 1.000 | 1.000 | 0.071 | 0.0415 |
| W11/all | 1,822 | -0.210 | -0.264 | -8.87 | 1.000 | 1.000 | 0.079 | 0.0655 |
| W39/all | 1,844 | -0.173 | -0.227 | -9.64 | 1.000 | 1.000 | 0.070 | 0.0584 |
| W37/quiet | 653 | -0.198 | -0.253 | -9.83 | 1.000 | 1.000 | 0.075 | 0.0224 |
| W11/quiet | 1,567 | -0.224 | -0.278 | -11.89 | 1.000 | 1.000 | 0.061 | 0.0435 |
| W10/quiet | 0 | — | — | — | 1.000 | 1.000 | — | — |
| W25/all † | 0 | — | — | — | 1.000 | 1.000 | — | — |
| W25/quiet † | 0 | — | — | — | 1.000 | 1.000 | — | — |
| W32/quiet | 0 | — | — | — | 1.000 | 1.000 | — | — |

### Gross by rule group

Trade-weighted gross yield bp per trade, pooling both calendar variants.

| Rule group | ZF | ZN | TN | ZB | UB |
|---|---:|---:|---:|---:|---:|
| Crabel (W01-W11) | -0.055 | -0.130 | -0.108 | -0.052 | 0.073 |
| Raschke / Connors (W12-W17) | 0.224 | 0.197 | 0.259 | 0.165 | 0.250 |
| Williams (W18-W20) | 0.067 | 0.022 | 0.012 | -0.013 | 0.102 |
| Taylor (W21-W22) | -0.081 | -0.101 | -0.213 | -0.080 | -0.088 |
| Market Profile (W23-W31) | -0.036 | -0.056 | -0.045 | -0.036 | -0.011 |
| VWAP / delta (W32-W37) | -0.021 | -0.052 | -0.059 | -0.037 | -0.017 |
| London / OR / Camarilla / gapper (W38-W44) | -0.075 | -0.083 | -0.044 | -0.053 | -0.029 |
| Bond momentum (W45-W45) | 0.003 | 0.012 | -0.009 | 0.007 | 0.010 |

### ZN rule diagnostics

| Diagnostic | Observations | Gross bp, ticks or fraction | Net bp |
|---|---:|---:|---:|
| all W15 08:30 release | 54 | -0.426 | -0.481 |
| all W15 other days | 232 | -0.461 | -0.516 |
| all W26 first IB break | 1209 | 0.799 | — |
| all W37 same-side R08 | 2017 | 0.048 | — |
| all W42 open to H3 ticks | 811 | 9.267 | — |
| all W42 timed alternative | 811 | -0.041 | -0.096 |
| quiet W15 08:30 release | 48 | -0.353 | -0.407 |
| quiet W15 other days | 208 | -0.289 | -0.344 |
| quiet W26 first IB break | 1043 | 0.797 | — |
| quiet W37 same-side R08 | 653 | 0.104 | — |
| quiet W42 open to H3 ticks | 213 | 10.980 | — |
| quiet W42 timed alternative | 213 | 0.020 | -0.034 |

The W42 alternative keeps the same entries and protection and uses the scheduled flat in place of the target. The W26 and W37 fractions compare filled signals with the first IB break and the R08 close-location threshold respectively.

Development only. The validation MDE is a projection. Minute OHLC leaves within-minute sequencing and executable volume uncertain. The JSON includes the count of scheduled flats valued from an earlier print.

## Readings fixed before scoring

- **Clock and sample.** UTC bar starts, converted to New York for the session clock. The first print supplies the RTH open. RTH daily aggregates use 08:20–15:00 and enter daily history after 15:00. Intraday bars align to the clock, daily histories reset at front-contract switches, and five-minute indicator windows restart at the RTH open. Missing minutes supply no trades or synthetic volume. Scheduled flats use the last available one-minute close at or before the deadline. If that minute is missing, the prior close is a mark, including on short sessions. Session-day inference includes all dates with RTH data, with zero on flat days. TN starts on 2016-01-11.
- **Orders and time.** A close or a non-stop touch is observed at bar completion and a market order fills at the close of the next exact minute, when present. A working stop can fill from the minute it becomes active, at the stated level plus one adverse tick, with no gap repricing. The entry minute cannot also establish a subsequent exit. If both sides of a two-sided stop order are reached in one minute, the open resolves the order when it already reaches one side. Otherwise that attempt is indeterminate. When a protective stop and target are both reached on a later minute, the stop takes priority. A live target touched within a minute fills at its level, with the opening print on a favorable gap. An intraday deadline uses the close of the minute that ends at the deadline. Strict breaks and returns inside use strict inequalities. Named session rules take one trade a day unless the rule allows another entry.
- **Variants.** Ordinary entry fills are permitted through 14:30, and flats are due by 14:55. W45's explicit 14:40 decision is the late-entry exception. Quiet also masks 08:00–09:00 and 09:55–10:05, 12:30–13:30 on coupon auction dates, and the rest of FOMC statement days from the earlier of 13:30 or 30 minutes before a recorded statement time. Windows block order fills and require a flat by the starting boundary. An unfilled standing stop can work when the window reopens. A consumed first-signal setup is not regenerated after a quiet closure.
- **W01–W11.** W01 keeps its opposite initial stop and uses the scheduled flat for the time exit. W02 has the same-day flat. The narrow ranges are strict, W07 compares the latest two-session span with 19 prior spans, and W08/W09 cancel on an earlier hit of the opposite Stretch, even inside quiet. W10 takes the opposite W01 level and skips a first bar that qualifies in both directions. W11 starts at the hypothetical W01 breakout level, extends to the running favorable extreme, and tests distinct five-minute closes into the 3/8–1/2 retracement band. Its stop is frozen at the 5/8 level when signaled. The first two band visits are eligible.
- **W12–W17.** W12 and W13 arm after the probe minute confirms the break. For a tied Turtle extreme the latest occurrence sets its age. The adverse extreme known before the stop-fill minute, including that minute's opening print, sets the protection. W14 uses Wilder ADX on five-minute bars, with a higher high above the EMA and a close above it on the crossover bar, mirrored for shorts. The established swing is the favorable extreme from crossover through the bar before the first touch. Consecutive EMA tags can replace the working order, keeping the adverse pullback extreme. One protective-stop re-entry can use the original order level. W15 uses Wilder RSI of the changes in daily momentum, a first-hour stop and one stop-out re-entry, with a same-day flat. W16 requires three preceding %K values below %D and declining into a long hook, with %D up from three bars back, mirrored for shorts. Exit is a directional cross back and the stop uses the three-bar extreme including the hook. W17 requires a common three-day overlap, including at a single price, and tests a stop one tick through the first-hour boundary.
- **W18–W25.** W18 uses the adverse extreme known at entry, with the first later strict breach stopping the trade. W19 uses the opposite entry stop as protection. W20 protects one tick beyond the smash bar. W21/W22 are same-day forms: an observed probe arms a reclaim, the first subsequent minute that trades back through the level supplies the decision, and the last known probe extreme supplies the stop. W22's cycle keys off eligibility for a W21 buy day two sessions earlier, independent of its fill. W23/W24 use the box of the last two RTH sessions. Acceptance requires two consecutive full, clock-aligned 30-minute ranges strictly on one side. Acceptance ends a W23 probe until price comes back inside. W24 checks invalidation on 30-minute closes. W25 uses yesterday's completed spike and today's opening location. The with-spike side needs the first qualifying close beyond the spike. The against-spike side uses the first five-minute close. An open on a spike boundary is inside.
- **W26–W31.** W26 starts its clock at the first close beyond each side and uses the worst probe price through the re-entry bar. W27 uses minute volume allocated uniformly over all ticks in each bar's range. The lower tick wins POC and value-area ties. The POC is fixed at the signal when on the entry side of the midpoint. W28 uses the first close beyond the balance. W29 needs both sides strictly extended by a prior completed bar and a new session extreme on a close. W30 uses a one-width target and midpoint touch stop. W31 counts prior post-RTH and current overnight touches as removing the naked POC, uses the prior observed price to determine approach, and follows the text's explicit short on an approach from above that closes back above. The mirror is long.
- **W32–W37.** VWAP uses volume-weighted five-minute HLC3 and population variance. W32 uses the extract's scheduled 08:30 releases and a fixed 14:00 anchor on FOMC statement dates, including dates with other actual statement times. It takes the first qualifying signal across those anchors and is all-only. W33 uses the first occurrence of each overnight extreme and tests the long and short anchors separately. W32/W33 compare the prior close with the VWAP then known. W34 is long-only, starts at 09:00, and requires an actual tag of either line. W35's short rejection approaches the line from below. W36 implements flatness through the two-crossing and unextended-balance conditions. W37 uses zero CLV on a zero-range bar and compares with cumulative signed volume when the prior extreme was first set. A moving VWAP or band used for a touch exit is the latest completed value.
- **W38–W45.** W38 converts the London open with Europe/London and uses the specified 11:30 New York flat. W39 and W40 fix the side on the first opening-range break. W39 measures its target from the fill. W40 uses the latest completed VWAP as the limit trigger while the whole minute remains beyond the range. A minute back at the range cancels the order. The batch's non-stop fill clock supplies the next-minute close. W41 uses the next three five-minute closes. W42 treats the first H3/L3 touch as a one-minute signal with a next-minute close entry, and uses strict H4/L4 breaches for the stop. Its alternative time exit is descriptive. W43 uses the specified H5/L5 touch target. W44 uses prior completed daily Wilder ADX(12) and separately smoothed DI(28). W45 uses the first 15 minutes' open-to-close sign at 14:40 and the common delay.
- **Statistics.** Yield bp P&L is the signed price change divided by entry price and the registered duration proxy, times 10,000. Gross includes adverse ticks on stop fills. Net deducts two desk-v1 orders at USD 3k DV01. The one-sided test is against zero daily net P&L. Newey–West lag 5 studentizes the observed statistic and the centered bootstrap means use its original standard error. Joint stationary resampling has a five-session mean, 2,000 draws and seed 20261207. BH adjusts one-sided normal p-values and SPA uses Hansen's consistent recentering. The four-year validation projection uses 1,008 sessions at the development trade rate. Daily MDE is the projected trade MDE times trades per day. Directional sub-periods require positive daily means in at least two of the three registered periods. No-trade settings remain in the family with p and q of one.

Specifications and citations for rule definitions are in the [wave 2 catalogue](../../../../lit/technical_analysis/grok/wave2.md), [batch 8 registration](../../batch_2026-12-07_ta2.md), and [batch 7 conventions](../../batch_2026-12-07_ta.md). Inference references are [Romano and Wolf (2005)](https://www.ssc.wisc.edu/~bhansen/718/RomanoWolf2005.pdf) and [Hansen (2005)](https://ideas.repec.org/a/bes/jnlbes/v23y2005p365-380.html).

Run from the repository root with `USTALPHA_DATA_DIR` set to the l0b7 extract.

```sh
uv run --locked python research/signals/L0/codex/ta_scan2/scan.py
uv run --locked pytest research/signals/L0/codex/ta_scan2/test_scan.py
```
