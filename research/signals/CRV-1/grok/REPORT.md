# CRV-1 · Grok study

## Round 2


### What changed

The round-1 H1 path is the registered fill: a decision at minute-end t trades at the open of that minute. C1 is explicit in the code and did not move the H1 numbers (`matches_round1` is true). On a scheduled FOMC day the clocks 13:59–14:30 take no new entry. The trailing z scale is the standard deviation of the structure move on decision clocks only, so those minutes are out of the scale as well. The same decision-clock window is the PCA sample. An open trade is not flattened by the blackout.

C2 adds the one-minute-later fill beside H1 and beside the chosen CRV-1b row. The sign stays the sign at the decision. The later fill has to land on a decision clock, so the FOMC blackout and the 14:55 cutoff bind on the order. C3 puts the desk cost, each leg at its own DV01, and the one-tick stress on every headline. C4 applies one-sided Holm to the 20 declared variants. Deflated Sharpe uses Bailey and López de Prado (2014), the per-day Sharpe, and the cross-sectional variance of trial Sharpes ([The Deflated Sharpe Ratio](https://doi.org/10.3905/jpm.2014.40.5.094)). It is reported for the declared set and for the full search.

The 20 variants were written into `results.json` by `crv1b_catalog` before `prepare` ran. Selection uses development only: the highest Newey-West t of daily desk-net P&L among rows with at least 100 development trades. Ties would break to the higher development Sharpe, then to the earlier index. Validation is not an input. One row, the 14:55 overnight fade, has 16 development trades. Its t is 0.60, so the floor does not change the winner.

### H1 under C1–C4

Desk cost, USD 3k DV01 per leg. Yield bp is per that leg unit. USD is bp × 1,000 × 3. Kill rule 1 fires because development daily net is below zero and t is below 2. Kill rule 2 fires because validation daily net is below zero. Decision: **reject**.

| | development | validation |
|---|---|---|
| days | 2,142 | 999 |
| trades | 3,402 | 1,401 |
| trades / day | 1.588 | 1.402 |
| mean net / trade, bp | −0.0470 | −0.0381 |
| daily net, bp | −0.0746 | −0.0534 |
| USD / day | −224 | −160 |
| Newey-West t | −2.66 | −1.09 |
| annual Sharpe | −0.90 | −0.57 |
| daily gross, bp | +0.0687 | +0.0731 |
| one-tick stress, bp / day | −0.986 | −0.593 |
| stress t | −25.41 | −10.04 |

One minute later, same rule. Development gross falls from +0.069 bp a day to +0.052. Validation gross rises from +0.073 to +0.087. Both windows stay negative after the desk cost, and the stress stays largely negative.

| one minute later | development | validation |
|---|---|---|
| trades | 3,377 | 1,399 |
| daily net, bp | −0.0904 | −0.0389 |
| USD / day | −271 | −117 |
| Newey-West t | −3.36 | −0.80 |
| annual Sharpe | −1.11 | −0.42 |
| daily gross, bp | +0.0519 | +0.0875 |
| one-tick stress, bp / day | −0.995 | −0.577 |

The delay is a pre-committed sensitivity of the one pre-registered test. It is not a second strategy cell. Round-1 concentration, the placebo, the family Holm and the family deflated Sharpe are unchanged, because the registered H1 series is unchanged.

### CRV-1b

**Specification.** Fade a large slow DV01-neutral move. The z scale is the previous 20 decision-clock days, at least 10, and it does not use the decision day. Every row except the control skips a day that is a scheduled FOMC statement, an 08:30 release, or an auction of a leg's original tenor (TIPS included, floating-rate auctions excluded). The control is the round-1 cell that was positive in both windows: 2s10s, L = 60, h = 60, |z| ≥ 3, USD 1k per leg, no day filter. The other rows are long-lookback curves and flies, one regression hedge of ZN on ZT, and a causal correlation PCA of ZT, ZF and ZN. Holds are 60 minutes, the same-day 15:00 open, or the next session's 15:00 of the same contract. Unit size is USD 1k DV01, and one fly is also run at USD 3k. A fly weight of 2 means the belly is twice the unit: at USD 1k the 2s5s10s wings are USD 1k DV01 and the belly is USD 2k. USD a day is the structure's yield bp times 1,000 times the unit. Five rows fill one minute late. The PCA weights use the previous 20 days of 1-minute yield changes on decision clocks, standardised inside that window. The curve is the middle component, signed so ZN minus ZT is positive. The curvature is the smallest component, signed so the belly is positive. Each day's weights have L1 norm 2. A corrupted day leaves that day's weights unchanged and moves the next day's weights. That check passed.

**Declared variants.** All are fades. `skip` means the three day filters. `d1` fills one minute later.

| id | structure | L | hold | \|z\| | unit | fill | filter |
|---|---|---|---|---|---|---|---|
| v01 | 2s10s | 60 | 60 min | 3 | 1k | registered | none |
| v02 | 2s10s | 60 | 60 min | 3 | 1k | registered | skip |
| v03 | 2s10s | 60 | 60 min | 3 | 1k | +1 min | skip |
| v04 | 2s10s | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v05 | 2s10s | 180 | to 15:00 | 2.5 | 1k | +1 min | skip |
| v06 | 2s5s | 180 | 60 min | 2.5 | 1k | registered | skip |
| v07 | 2s5s | 180 | 60 min | 2.5 | 1k | +1 min | skip |
| v08 | 2s5s | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v09 | 5s30s | 180 | 60 min | 2.5 | 1k | registered | skip |
| v10 | 5s30s | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v11 | 5s30s | 180 | to 15:00 | 2.5 | 1k | +1 min | skip |
| v12 | 2s5s10s | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v13 | 2s5s10s | 180 | to 15:00 | 2.5 | 1k | +1 min | skip |
| v14 | 2s5s10s | 180 | to 15:00 | 3 | 1k | registered | skip |
| v15 | 5s10s30s | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v16 | 2s5s10s | 180 | to 15:00 | 2.5 | 3k | registered | skip |
| v17 | 2s10s | 180 | next 15:00, 14:55 only | 2.5 | 1k | registered | skip |
| v18 | ZN hedged on ZT | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v19 | PCA curve, ZT ZF ZN | 180 | to 15:00 | 2.5 | 1k | registered | skip |
| v20 | PCA curvature, ZT ZF ZN | 180 | to 15:00 | 2.5 | 1k | registered | skip |

**Results.** Desk cost. Daily net is in yield bp. USD is at the row's own unit. The one-tick column is daily net in yield bp. Gross is daily, development.

| id | dev n | dev bp | dev t | dev Sharpe | dev USD | dev stress | val n | val bp | val t | val USD | val stress | dev gross |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v01 | 744 | +0.0247 | +1.22 | +0.45 | +25 | −0.176 | 436 | +0.0415 | +1.21 | +42 | −0.127 | +0.055 |
| v02 | 410 | +0.0114 | +0.87 | +0.32 | +11 | −0.099 | 260 | +0.0162 | +0.77 | +16 | −0.084 | +0.028 |
| v03 | 413 | +0.0023 | +0.17 | +0.06 | +2 | −0.109 | 257 | +0.0022 | +0.10 | +2 | −0.097 | +0.019 |
| v04 | 284 | −0.0069 | −0.51 | −0.19 | −7 | −0.083 | 135 | −0.0306 | −1.99 | −31 | −0.083 | +0.005 |
| v05 | 281 | −0.0099 | −0.72 | −0.27 | −10 | −0.085 | 135 | −0.0336 | −2.12 | −34 | −0.086 | +0.002 |
| v06 | 529 | +0.0072 | +0.96 | +0.33 | +7 | −0.135 | 254 | −0.0168 | −1.22 | −17 | −0.116 | +0.025 |
| v07 | 524 | +0.0006 | +0.08 | +0.03 | +1 | −0.140 | 253 | −0.0206 | −1.45 | −21 | −0.119 | +0.018 |
| v08 | 320 | +0.0064 | +0.58 | +0.19 | +6 | −0.080 | 142 | −0.0114 | −0.66 | −11 | −0.067 | +0.017 |
| v09 | 372 | −0.0007 | −0.08 | −0.03 | −1 | −0.048 | 232 | +0.0150 | +0.42 | +15 | −0.043 | +0.010 |
| v10 | 233 | +0.0054 | +0.49 | +0.16 | +5 | −0.024 | 127 | −0.0285 | −0.98 | −29 | −0.060 | +0.012 |
| v11 | 232 | +0.0069 | +0.62 | +0.21 | +7 | −0.022 | 126 | −0.0307 | −1.06 | −31 | −0.062 | +0.013 |
| v12 | 324 | +0.0184 | +1.64 | +0.57 | +18 | −0.122 | 162 | −0.0158 | −0.93 | −16 | −0.135 | +0.042 |
| v13 | 320 | +0.0121 | +1.14 | +0.39 | +12 | −0.127 | 162 | −0.0182 | −1.12 | −18 | −0.137 | +0.036 |
| v14 | 159 | +0.0141 | +1.85 | +0.63 | +14 | −0.055 | 90 | −0.0161 | −1.01 | −16 | −0.082 | +0.026 |
| v15 | 374 | +0.0108 | +1.18 | +0.39 | +11 | −0.109 | 207 | −0.0213 | −1.05 | −21 | −0.158 | +0.038 |
| v16 | 324 | +0.0124 | +1.12 | +0.39 | +37 | −0.122 | 162 | −0.0221 | −1.30 | −66 | −0.135 | +0.042 |
| v17 | 16 | +0.0026 | +0.60 | +0.22 | +3 | −0.002 | 11 | −0.0164 | −0.92 | −16 | −0.021 | +0.003 |
| v18 | 237 | −0.0126 | −0.76 | −0.26 | −13 | −0.042 | 130 | −0.0297 | −1.65 | −30 | −0.066 | −0.006 |
| v19 | 347 | −0.0179 | −2.17 | −0.77 | −18 | −0.122 | 132 | −0.0154 | −1.22 | −15 | −0.068 | −0.005 |
| v20 | 288 | −0.0082 | −1.40 | −0.50 | −8 | −0.058 | 168 | −0.0019 | −0.26 | −2 | −0.064 | +0.002 |

The one-tick column is yield bp of the structure, so v12 and v16 share it. The desk-cost yield bp is higher at USD 3k than at USD 1k, which is why v16's development t is 1.12 against v12's 1.64 on the same gross.

The winner is **v14**. Development mean net per trade is +0.191 bp. Validation mean net per trade is −0.178 bp, and validation daily gross is already −0.0019 bp, so the validation loss is in the structure, ahead of the cost. Trades per day are 0.074 in development and 0.090 in validation. At this unit that is USD 14 a day in development and USD −16 a day in validation. The one-minute-later fill of the same design, which was not in the 20 and is counted as a 21st trial, has development daily net +0.0118 bp (t 1.55, Sharpe 0.53, USD 12, 157 trades) and validation −0.0157 bp (t −1.01, USD −16, 90 trades). Its stress is −0.056 and −0.082 bp a day. Most of the development daily net is still there after the delay. Validation stays negative.

Concentration of v14, desk cost. The median day is zero. In development the 5% and 95% quantiles are both zero, because about 7% of days trade, so the 5% winsorised mean is zero. The mean lives in the tails. Leave-one-out t in development stays inside 1.61 to 2.22. It does not reach 2.5.

| | development | validation |
|---|---|---|
| median, bp | 0 | 0 |
| 5% winsor mean, bp | 0 | −0.0077 |
| best day | 2013-05-22, +5.32 | 2020-03-18, +5.16 |
| mean without that day, bp | +0.0117 | −0.0213 |
| t without that day | 1.61 | −1.41 |
| worst day | 2016-02-11, −4.78 | 2021-02-25, −5.66 |
| leave-one-out t | 1.61 to 2.22 | −1.41 to −0.69 |

Holm one-sided p is 0.65 for v14 and 0.96 for v12. Every other cell is 1.00. Nothing in the 20 rejects a zero development mean after the multiplicity correction. Deflated Sharpe of v14 inside the declared set (21 trials, including the extra delay) is 0.41 (z −0.22). The per-day Sharpe is 0.040 against a hurdle of 0.044. Skew is 3.66 and Pearson kurtosis is 87.6. Across the whole question, 252 family cells plus 64 round-1 search rows plus these 21, the deflated Sharpe is 0 (z −38.9, 337 trials).

Three rows are positive in both windows: v01, v02 and v03. v01 is the round-1 cell, t 1.22 and 1.21, USD 25 and 42 a day, stress about −0.18 and −0.13 bp a day. Skipping the news days (v02) keeps the sign and cuts the t to 0.87 and 0.77. Delaying that filtered cell (v03) leaves about USD 2 a day. The regression hedge, both PCA components, and the long 2s10s held to 15:00 lose money in development. The same 2s5s10s fly at USD 3k (v16) has development t 1.12 and validation −0.022 bp a day. The overnight row has 16 development trades and a negative validation mean.

**Gate.** Amendment 2 needs development daily-net t of at least 2.5 and a positive validation daily net, at the desk cost. v14 has t 1.85 and validation daily net −0.0161 bp. `passes_gate` is false. A desk would not trade it. The development Sharpe is 0.63 and the validation Sharpe is −0.52, against a desk target of a Sharpe of 2–3 and about USD 3k a day. The one-tick stress loses in both windows (t −6.48 and −4.39). The holdout stays unused.

H1 is rejected. Development daily net is −0.075 bp (Newey-West t −2.66) and validation daily net is −0.053 bp (t −1.09), both at the desk cost and USD 3k DV01 per leg. Kill rules 1 and 2 both fire. The holdout was not run. The gross fade is positive and about the same size in both windows, and the two-leg desk cost is larger than that gross. The one-tick stress is largely negative. The counted exploratory search does not produce a cell that clears the same development t gate, and its deflated Sharpe is about zero.

The cumulative desk-cost path is `h1_cumulative_net.png`. The dashed line is 2019-01-01.

## (a) What was done, and every deviation

`study.py` rebuilds the study from the SEAS-1 extract via `ustalpha.studies.crv1`. Trading days are regular ZN sessions that print a bar starting at 14:59 New York on that date, inside the pre-registered windows (convention C1 from the SEAS-1 round-1 review). That is 3,141 days, 2010-06-08 through 2022-12-30: 2,142 development and 999 validation. The contract is the front, or the second once the first-notice day has arrived. TN is unused before 2016-01-12. A decision at minute-end t uses only bars that ended by t. The entry is the open of the bar that starts at t. A missing entry open drops the trade. The exit is the open of the exit minute, otherwise the last close before it. Contracts are not spliced inside a trade.

H1 is 2s10s, weights ZT −1 and ZN +1, L = 60, |z| ≥ 2, fade, hold 60 minutes, USD 3k DV01 per leg. Decision clocks are every minute end from 08:35 through 14:55. On scheduled FOMC statement days the clocks 13:59–14:30 are closed to new entries. An open trade is not flattened by that blackout. z is the 60-minute structure move divided by the sample standard deviation of that move at the decision clocks of the previous 20 trading days, at least 10 days. The daily series includes zeros. Statistics are never pooled across development and validation.

The 252-cell family is the pre-registered grid: 7 structures, L in {15, 60, 180}, horizons 15, 60 and to 15:00, thresholds 1.5 and 2.5, fade and follow. Five development conditioners sit on H1. Holm is one family of 257 tests: one-sided p for the strategy cells, two-sided p for the conditioners (C4). Deflated Sharpe follows Bailey and López de Prado (2014), using the per-day Sharpe, the skew, the Pearson kurtosis, and the cross-sectional variance of the trial Sharpes ([The Deflated Sharpe Ratio](https://doi.org/10.3905/jpm.2014.40.5.094)).

The exploratory grid was written down in `build_specs` before any of those variants was run. All 64 rows were evaluated. The reported winner is the highest development annual Sharpe among rows with at least 200 development trades. Validation of that winner is the confirmatory number. The other validation numbers are descriptive.

Deviations from a fully literal reading, all of which are in the code and the results:

1. An empty minute is marked with the last trade within 5 minutes. The entry open is never filled. An exact-minute mark (no stale fill) is a sensitivity, not the primary (C3).
2. The first decision clock is 08:35 inclusive. The FOMC blackout is 13:59–14:30 inclusive and uses scheduled dates. The FOMC conditioner uses every realized statement date (C2).
3. "To 15:00" exits at the open of the 15:00 bar, else the last close before 15:00. A 60-minute hold may exit as late as 15:55, still inside the session. The strict-exit sensitivity, which drops a missing exit open, was run for H1 only. The to-15:00 exit has no strict mode.
4. Month-end is the last trading day of the month. The auction flag is the original term of either leg. Floating-rate auctions are out. TIPS auctions are in. An 08:30 day is any date in `configs/events/us_bls_0830_2009_2026.csv`.
5. Two regular sessions have `last_hm >= 14:59` and no bar starting at 14:59. They are dropped (3,143 versus 3,141).
6. Re-entry is allowed on the exit clock. The one-position rule is a scan over the 540 session clocks, and each step is a vector across days.
7. Eligible-contract days enter the mean. A day with no trade stays a zero. A day with no chosen contract, which is the TN history before the launch, is left out of that structure's mean.
8. The placebo redraws, at each clock, the z of a random earlier day 1–20 back. The seed is 20261201.
9. Trials are in `results.json`. `research/trials.csv` is outside the path this study may write.
10. Desk-view sizes that fall outside the fitted cost range are omitted. The range itself is not written down. Every integer size from USD 1k to 10k per leg fitted for the four cells that were positive in both windows.
11. The exploratory overnight exit is the next session's 15:00 price of the same instrument. A missing next-day price drops the trade. The same-day one-position lock runs only until 15:00, so a new trade can start the next morning before the previous overnight trade has settled. That overlap is confined to the exploratory overnight rows.
12. Regression hedges are one-factor only (ZN on ZT, ZN on ZF, ZB on ZN, UB on ZN). A ratio outside (−5, 5) is dropped before any P&L. A full PCA, and a two-factor hedge of ZN on ZT and ZF, were not estimated.
13. Strength sizing uses `min(|z|/2, 1)`, rounded to 0.05, and was not selected.
14. The family thresholds are 1.5 and 2.5, as pre-registered. The H1 threshold of 2.0 is reported as H1 and is not one of the 252 cells.
15. Concentration and leave-one-out t are on H1, the placebo, and the exploratory winner. The other family cells and the other 63 variants have the headline moments only.
16. The z lookback may use days before the window. It does not use the decision day, and the two windows are not pooled.

The causal self-check passed. Corrupting closes from the decision clock onward leaves that clock's mark and 60-minute move unchanged. Scrambling one day's move leaves that day's standard deviation unchanged. Corrupting one day's bars from clock 200 onward leaves that day's z at 200 unchanged.

## (b) Results and kill verdicts

H1, desk cost, USD 3k DV01 per leg. Yield bp is per that leg unit. USD is bp × 1,000 × 3.

| | development | validation |
|---|---|---|
| days | 2,142 | 999 |
| trades | 3,402 | 1,401 |
| trades / day | 1.588 | 1.402 |
| mean net / trade, bp | −0.0470 | −0.0381 |
| hit rate | 0.490 | 0.464 |
| daily net, bp | −0.0746 | −0.0534 |
| USD / day | −224 | −160 |
| Newey-West t | −2.66 | −1.09 |
| annual Sharpe | −0.90 | −0.57 |
| daily gross, bp | +0.0687 | +0.0731 |
| gross annual Sharpe | 0.84 | 0.78 |

Concentration, desk cost. The median day is zero because many days do not trade. Leave-one-out t stays negative in both windows.

| | development | validation |
|---|---|---|
| median, bp | 0 | 0 |
| 5% winsor mean, bp | −0.0715 | −0.0648 |
| best day | 2010-08-27, +7.94 | 2022-06-15, +8.93 |
| mean without that day, bp | −0.0783 | −0.0625 |
| t without that day | −2.82 | −1.31 |
| worst day | 2014-10-15, −12.27 | 2020-03-10, −10.98 |
| leave-one-out t | −2.82 to −2.55 | −1.31 to −0.93 |

One-tick stress (one tick plus USD 2.50 per contract, round trip, every leg, at that trade's own price and the tick on that date):

| | development | validation |
|---|---|---|
| daily net, bp | −0.986 | −0.593 |
| USD / day | −2,957 | −1,778 |
| Newey-West t | −25.41 | −10.04 |
| annual Sharpe | −10.06 | −5.91 |
| leave-one-out t | −25.92 to −25.24 | −10.70 to −9.86 |

By year, desk cost, daily net bp (t in parentheses): 2010 −0.193 (−1.41), 2011 +0.072 (+0.66), 2012 +0.050 (+0.65), 2013 −0.182 (−2.00), 2014 −0.104 (−1.07), 2015 −0.055 (−0.69), 2016 −0.035 (−0.55), 2017 −0.080 (−1.87), 2018 −0.195 (−3.10), 2019 −0.102 (−2.11), 2020 −0.161 (−1.33), 2021 −0.158 (−1.72), 2022 +0.207 (+1.90). Three years are positive. None has t ≥ 2.

Sensitivities of the same H1 rule, desk cost, do not change the sign or the kill:

| check | development bp / t / Sharpe | validation bp / t / Sharpe |
|---|---|---|
| exact-minute mark | −0.080 / −2.87 / −1.00 | −0.054 / −1.08 / −0.58 |
| strict exit open | −0.068 / −2.44 / −0.84 | −0.055 / −1.11 / −0.58 |
| drop 14 degraded days | −0.074 / −2.64 / −0.90 | −0.054 / −1.08 / −0.57 |
| development through 2015-11-19 (1,366 days) | −0.061 / −1.53 / −0.65 | |
| development after 2015-11-19 (776 days) | −0.099 / −2.97 / −1.72 | |

Kill rule 1: development daily net is below zero and t is below 2. Kill rule 2: validation daily net is below zero. Decision: **reject**. The stress and the placebo, reported in (d), sit beside that decision. Both are worse than H1.

## (c) Comparison with the evidence

The pre-registration, written before any curve or butterfly return of this extract was computed, says that no peer-reviewed study of intraday Treasury-futures curve reversion was found, and that an unverified Gemini Deep Research note of 2026-12-01 called naive intraday curve and butterfly reversion a post-2010 dead end (`research/signals/CRV-1/README.md`). This study did not add citations. The network was closed.

Section 5 of that note expected a DV01-neutral structure to move less than an outright while paying the cost on two or three legs, so reversion would have to be strong and fast. The measured gross is real: about +0.07 bp a day in both windows, gross Sharpe about 0.8, and the placebo gross in development is negative, so the gross is tied to today's move. It is not strong enough. Net of the desk cost the Sharpe is about −0.9 and −0.6. The one-tick stress is an order of magnitude worse, which is what a two-leg spread crossing does to a curve move of this size.

Section 6 said the test can see an edge of about 0.02 bp a day. The observed development mean is larger than that and the t-statistic is informative. The sign is a loss. The desk's target, a Sharpe of 2–3 and about USD 3k a day on USD 3k of DV01, is not met. H1 loses about USD 220 a day in development and USD 160 a day in validation.

## (d) Family, conditioners, placebo

Six of the 252 family cells have a positive development daily net. None has development t ≥ 2. Holm p is 1.0 for every cell and every conditioner. The deflated Sharpe of the best development per-day Sharpe is 0 (z −39.2, 252 trials, 2,142 days). The selected cell is `2s10s | L15 | to 15:00 | |z| ≥ 2.5 | fade`: development +0.066 bp/day, t 1.60, Sharpe 0.53, 1,670 trades; validation −0.094 bp/day, t −1.74, Sharpe −0.78. Validation gross is also negative (−0.027 bp/day). Stress is about −0.38 bp/day in both windows (development stress t −9.0).

The only family cell positive in both windows is `5s30s | L180 | to 15:00 | |z| ≥ 2.5 | fade`:

| | development | validation |
|---|---|---|
| trades | 448 | 214 |
| trades / day | 0.209 | 0.214 |
| daily net, bp | +0.0018 | +0.0029 |
| USD / day at USD 3k | +5.46 | +8.64 |
| Newey-West t | 0.09 | 0.06 |
| annual Sharpe | 0.03 | 0.03 |
| daily gross, bp | +0.020 | +0.022 |
| stress daily net, bp | −0.049 | −0.045 |


Conditioners are two-sided HAC slopes of development H1 daily net on a dummy. High minus low. All Holm p-values are 1.0.

| conditioner | n high | mean high, bp | mean low, bp | diff, bp | t | p |
|---|---|---|---|---|---|---|
| 2y or 10y auction | 249 | −0.032 | −0.080 | +0.048 | 0.59 | 0.55 |
| 08:30 release | 441 | −0.115 | −0.064 | −0.051 | −0.61 | 0.54 |
| realized FOMC | 69 | −0.336 | −0.066 | −0.271 | −0.95 | 0.34 |
| month-end | 103 | −0.219 | −0.067 | −0.152 | −1.13 | 0.26 |
| trailing RV above its median | 803 | −0.080 | −0.071 | −0.009 | −0.14 | 0.89 |

The FOMC point estimate is the largest and it is a worse loss, which matches the mechanism note that a policy-path move should not revert. It is not significant. No conditioner finds a pocket that pays.

Placebo, same H1 rule with another day's z at the same clock:

| | development | validation |
|---|---|---|
| trades | 8,815 | 4,332 |
| daily net, bp | −0.421 | −0.328 |
| Newey-West t | −10.20 | −4.85 |
| annual Sharpe | −3.41 | −2.55 |
| daily gross, bp | −0.050 | +0.063 |
| stress daily net, bp | −2.779 | −1.998 |
| stress t | −53.6 | −26.2 |
| leave-one-out t | −10.44 to −10.07 | −5.66 to −4.49 |

The placebo trades more often because the borrowed z is less clustered, so the one-position lock binds less, and it pays the desk cost more often. In development its gross is negative, so H1's gross reversion is not what a random earlier day produces. After cost the placebo is simply a larger loss. Dropping the best or worst day does not move the t-statistic off a large negative number.

## (e) Data problems

The extract's `quality.csv` matches `configs/data_quality.csv` on the points that touch this sample.

- Sessions from 2023-01-01 on are physically absent. The holdout was not computed.
- 2014-10-03 is a vendor gap (zero Treasury and STIR records) and is not a trading day here. 2014-10-15 is in the sample. It is the worst H1 day in development (the 15 October 2014 move). Removing it makes the development t more negative (−2.82), so the reject does not depend on that day.
- TN before 2016-01-12 is a different contract. 1,398 TN days have no chosen contract. H1 does not use TN. TN variants use the shorter history.
- OHLCV bars through 2015-11-19 can contain spread-leg prints (MDP 2). H1 loses on both sides of that date inside development: −0.061 bp/day (t −1.53) through it, −0.099 (t −2.97) after it.
- Fourteen degraded days fall inside the 3,141 trading days (8 development, 6 validation). Dropping them leaves the H1 headlines unchanged at two decimals.
- No chosen-contract day is missing a tick. Second-contract days are few, because the volume front usually rolls before first notice: ZT 21, ZF 23, ZN 29, TN 9, ZB 29, UB 29.
- A minute with no trade is absent. The primary mark then looks back up to 5 minutes. The exact-minute sensitivity is in (b).

## (f) How far the signal can be pushed

EXPLORATORY. Sixty-four variants, fixed before the run, all evaluated, none infeasible. Six have a positive development Sharpe. The median development Sharpe is −0.68. The selection rule is the highest development annual Sharpe with at least 200 development trades.

The grid, all fades: the H1 neighbourhood (thresholds 1, 2 and 3; holds 15, 30, 60, 120 and to 15:00; leg sizes USD 1k, 3k and 10k); z windows of 60 and 120 days; lookbacks of 30, 90 and 120 minutes; a same-clock level versus a 20- or 60-day trailing mean; the move from 08:35; the move from the previous same-contract 15:00; strength sizing; time-of-day and event filters known at the decision (morning, midday, afternoon, skip scheduled FOMC, skip 08:30, skip auctions, skip all three, high and low trailing RV); six TN and UB structures; two flies at L = 180, |z| ≥ 3, held to 15:00; four one-factor regression hedges at 60 minutes and to 15:00; overnight exits to the next session's 15:00, including a 14:55-only clock.

The winner is `2s10s | L60 | h60 | |z| ≥ 3 | USD 1k per leg`. It is the same trades as the USD 3k row of that signal. The USD 3k row is second. The two rows are one idea evaluated at two sizes.


Development concentration: median 0, winsor mean +0.015, best day 2010-08-27 (+9.60 bp, t falls to 1.04 without it), worst day 2014-10-15 (−12.05 bp, t rises to 1.61 without it), leave-one-out t 1.04 to 1.61. Validation concentration: winsor mean −0.006, best day 2020-03-09 (+10.96 bp, mean without it +0.031 and t 0.91), worst day 2020-03-10 (−5.59 bp), leave-one-out t 0.91 to 1.36. The raw validation mean is positive. The winsorised validation mean is slightly negative, and one day in March 2020 carries a large share of it.

Desk view of that gross, rescanned from USD 1k to 10k per leg. Development t stays below 2 at every integer size.



Deflated Sharpe of this winner: search only, n = 64, probability about 2×10⁻⁸ (z −5.49). Counting the 252 family cells as well, because those trials were seen, n = 316 and the probability is about 0 (z −37.5). The per-day Sharpe is 0.029 against a multiple-testing hurdle of 0.15 in the search and 0.84 once the family is included. Kurtosis is 48.7, so a few days dominate. Correlated variants make this haircut approximate. It is not a pass under either count.


The next development ranks fail validation or never clear t = 2: the 2s5s10s fly at L = 180, |z| ≥ 3, to 15:00 (development Sharpe 0.35, t 0.99; validation Sharpe −0.70); TN–ZB to 15:00 (0.24 then −0.64); a 120-minute hold at |z| ≥ 3 (Sharpe 0.04 then −0.13). The least bad filter is midday, and it still loses (t −0.49). The least bad hedge is ZN on ZT held to 15:00 (Sharpe −0.23). Level, previous-settle, longer z windows, and strength sizing are below these.

What I would change, and what I would not. I would not send H1 or the |z| ≥ 3 cell to the holdout. H1 fails both kill rules. The best counted variant fails the development t gate, fails the one-tick stress, and has a deflated Sharpe of zero. A second factor or a full PCA was not estimated. The four one-factor hedges that were estimated all lose in development, so I do not have evidence that a richer hedge closes the gap. The gross 60-minute reversion at |z| ≥ 3 has a Sharpe near 1 before cost and near 0.5 after the desk cost, with t near 1.2 in each window. That is the furthest this pre-registered question moved. Reaching t = 2 at that Sharpe needs a much longer sample than 2010–2018, and the validation t is the same size. A design that does not cross the spread on two legs is a different trade and would need its own pre-registration.

## (g) Plain language

Fading a large intraday move in the Treasury curve does earn a small gross profit, and that profit shows up again in 2019–2022. Paying the desk's real execution cost on both legs wipes it out, and paying one tick on both legs loses a lot of money. A higher bar, |z| of 3 instead of 2, and a smaller order, leave a thin profit of a few tens of dollars a day on USD 1k of DV01 per leg, with a statistical t of about 1.2 and a deflated Sharpe of zero after the search. The one butterfly that is positive both before and after 2019 makes about USD 5–9 a day and dies at one tick. Nothing in this study is a book the desk should trade. The decision is reject.
