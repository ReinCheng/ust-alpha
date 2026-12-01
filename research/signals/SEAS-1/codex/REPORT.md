# SEAS-1 · Intraday momentum into 15:00 ET

## H1 verdict

**Reject the registered ZN rule.** The desk-net mean was positive in development, but the Newey–West t of **0.42** missed the required **2.0**. Validation cleared its positive-mean gate with a t of **0.43**. The one-tick-plus-fee stress lost money in both windows. The registered rule did not qualify for the owner’s 2023–2026 holdout. [Pre-registration](../README.md)

| H1 window | Eligible / traded days | Gross $/day | Desk bp/day | Desk $/day | Desk t | Desk Sharpe | Stress $/day | Stress t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010–2018 | 2,141 / 2,102 | +187.34 | +0.00910 | +27.29 | 0.42 | 0.16 | −483.07 | −7.50 | −2.78 |
| Validation, 2019–2022 | 1,001 / 980 | +203.39 | +0.01460 | +43.79 | 0.43 | 0.21 | −455.42 | −4.44 | −2.22 |

Dollar results use USD 3,000 DV01 per H1 order. Daily means, t-statistics and √252 Sharpe include zero-P&L flats. In development and validation, desk-net means per trade day were **+$27.80** and **+$44.73**, with positive-P&L rates of **44.0%** and **48.2%** among trades. Rates on all eligible days were 43.2% and 47.2%. The 95% HAC intervals for desk net were [−0.0330, +0.0512] and [−0.0525, +0.0817] yield bp/day. The stress earned −0.1610 and −0.1518 yield bp/day, with positive-P&L rates of 33.5% and 33.8% among trades.

| H1 concentration | Median $ | 5% winsorized $/day | Largest absolute day, P&L | $/day without it | Leave-one-out t range |
|---|---:|---:|---|---:|---:|
| Development desk | −163 | −41 | 2011-08-09, +$36,800 | +10 | [0.16, 0.52] |
| Development stress | −678 | −550 | 2011-08-09, +$36,293 | −500 | [−8.03, −7.16] |
| Validation desk | −163 | +34 | 2022-05-04, +$22,423 | +21 | [0.21, 0.64] |
| Validation stress | −619 | −466 | 2022-05-04, +$21,858 | −478 | [−4.83, −4.14] |

The positive validation mean depended on 2022. The preceding three validation years all lost money at desk cost.

| Window | Year | Days | Gross $/day | Desk $/day | Desk t | Desk Sharpe | Stress $/day | Stress t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 2010, partial | 142 | +933 | +770 | 2.18 | 2.97 | +236 | 0.67 | 0.91 |
| Development | 2011 | 251 | +751 | +590 | 2.75 | 2.49 | +67 | 0.31 | 0.28 |
| Development | 2012 | 249 | −272 | −435 | −4.22 | −3.42 | −921 | −8.92 | −7.24 |
| Development | 2013 | 250 | −198 | −358 | −1.78 | −1.91 | −857 | −4.27 | −4.58 |
| Development | 2014 | 249 | +114 | −48 | −0.28 | −0.30 | −570 | −3.30 | −3.55 |
| Development | 2015 | 250 | +405 | +245 | 1.29 | 1.33 | −258 | −1.35 | −1.40 |
| Development | 2016 | 251 | +37 | −118 | −0.81 | −0.84 | −597 | −4.09 | −4.20 |
| Development | 2017 | 250 | +49 | −111 | −0.96 | −0.97 | −626 | −5.38 | −5.46 |
| Development | 2018 | 249 | +186 | +27 | 0.22 | 0.21 | −516 | −4.20 | −4.03 |
| Validation | 2019 | 250 | +100 | −61 | −0.40 | −0.38 | −574 | −3.76 | −3.63 |
| Validation | 2020 | 250 | +64 | −92 | −0.41 | −0.43 | −539 | −2.39 | −2.49 |
| Validation | 2021 | 251 | +95 | −62 | −0.51 | −0.47 | −534 | −4.36 | −4.05 |
| Validation | 2022 | 250 | +554 | +391 | 1.40 | 1.40 | −174 | −0.62 | −0.62 |

## Implementation and interpretation of open conventions

- The study uses the supplied ZN regular-session flag and requires an own-date bar starting at or after 14:59 ET. The price at each clock is the last close from a bar starting strictly before that clock. A bar starting at 14:30 affects neither the H1 signal nor its entry mark. The 15:00 mark excludes the bar starting at 15:00. UTC trade timestamps are converted to New York time with daylight saving. Missing required marks make a day ineligible, and the last completed mark is allowed to be stale under the registration. Exact-minute sensitivity is reported separately.
- The selected contract is the prior-volume roll map’s front at entry, with a switch to that day’s second if the front has reached first notice. I used the preceding business day before the delivery month, excluding federal holidays and Good Friday, as in the earlier calendar studies. Definitions match both vendor ID and raw symbol with the entry date inside the published interval. The prior 15:00 mark uses the entry contract even when that contract was second on the prior regular day. [Roll builder](../../../../src/ustalpha/data/reference.py) · [EOM-1 study](../../EOM-1/codex/study.py)
- A long price move gives positive P&L. I used simple price returns times 10,000 divided by the supplied fixed duration, then converted yield bp to USD using each order’s actual DV01. Desk P&L includes two all-in orders. The stress charges one dated tick and USD 2.50 per contract round trip, converted at the entry mark using USD 2,000 per price point for ZT and USD 1,000 for the other roots. A nonzero order outside the fitted size interval makes the entire structure flat that day. Position sizes are continuous DV01 approximations. [Desk cost arithmetic](../../../../src/ustalpha/eval/desk_cost.py) · [CME Treasury futures reference](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)
- H1 follows the registered clocks and size without a change to the rule. For the family’s equal-DV01 basket, I interpret the basket as one series with a common signal formed from its equal-weighted yield-equivalent moves. Each leg has USD 3,000 base DV01 and its own two-order charge. `signed_z` multiplies the chosen predictor’s direction by the smaller of two and the absolute ROD move divided by its prior 60-session sample SD. The other entry clocks use ROD through their own decision. I treat a trailing year as 252 prior sessions. The 20-day volatility is the SD of prior same-contract 15:00-to-15:00 returns and its median compares the previous 252 such readings. Rolling inputs require the full window. FOMC and month-end labels for the registered contrasts describe realized dates. The exploratory trading filter uses scheduled meetings or statements already released at the decision.
- I used the supplied Newey–West lag rule on each chronological daily series and a Student-t reference for p-values. The pre-registered placebo is supplemented by a paired close-minus-morning test. The additional fixed robustness views cover entry delay, exactly timed marks, event exclusions, flagged degradation and the paper’s sample end. Validation was scored separately and the exploratory selection was frozen using development outcomes only.

## Comparison with Baltussen et al.

The paper reports a **1.62 gross Sharpe** and a **55%** hit rate for timing an equal-weighted portfolio of 16 government bond futures in its much longer sample. The analogous before-cost ZN Sharpe was **1.08** in development and **0.99** in validation. There is a positive relation between ZN’s ROD and last-half-hour return. A one-regressor gross return fit gives slopes of **0.0208** and **0.0271**, with HAC t of **3.50** and **3.12** and in-window R² of **1.08%** and **1.86%**. These are single-market fits on each window, while the paper’s 0.60% R² is pooled and out of sample. The validation window overlaps the paper through May 2020. Over June 2020–December 2022, the desk-net mean was **+$106/day**, t **0.86**, and stress mean **−$393/day**. The gross direction agrees with the paper, while the translation to a one-market trade leaves little margin after costs. [Baltussen, Da, Lammers and Martens, JFE 2021](https://doi.org/10.1016/j.jfineco.2021.04.029)

## The morning placebo

| Window | Gross $/day | Desk $/day | Desk t | Desk Sharpe | Stress $/day | Stress t | Stress Sharpe | Paired H1 minus placebo, desk $/day, t |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Development | −9 | −169 | −2.91 | −0.95 | −678 | −11.68 | −3.82 | +196, 2.26 |
| Validation | −89 | −248 | −2.63 | −1.28 | −748 | −7.92 | −3.85 | +292, 2.24 |

The placebo uses the previous 15:00 close to 11:00 move and holds 11:00–11:30. The paired **gross** differences are +$196 and +$292/day, with t of 2.26 and 2.24. The desk-net paired intervals are [$26, $366] and [$36, $549]/day. This favors a closing-window effect over generic morning continuation in this specific comparison. At desk cost, the morning placebo’s 5% winsorized means were −$164 and −$286/day. Removing its largest absolute day left −$157 and −$232/day. Its leave-one-out t ranges were [−3.07, −2.70] and [−2.83, −2.43].

## Registered family and conditioners

The family comprises **126 one-sided strategy tests** and **five two-sided contrasts** on development desk-net results. All 131 enter one Holm correction. **Zero tests pass 5%.** H1’s adjusted p is **1.000**. The best Sharpe was UB’s 14:30 ROD with 60-session scaling. It had 2,081 eligible days and 1,988 trade days, with **+$191/day**, t **3.18**, Sharpe **1.17**, and Holm p **0.098**. Its stress result was **+$41/day**, t **0.69**, Sharpe **0.25**, with a 5% winsorized stress mean of **−$9/day**. The desk-net median was zero and the winsorized mean **+$141/day**. Removing the largest absolute day, −$27,642 on 2011-08-09, raised the mean to **+$204/day**. Leave-one-out t ranged from **3.06 to 3.38**. Deflated Sharpe probability was **0.431**, using the cross-sectional variance of the 126 daily strategy Sharpes and 131 nominal tests. [Bailey and López de Prado, 2014](https://doi.org/10.3905/jpm.2014.40.5.094)

| H1 conditioner | Dev days in / out | Dev desk $/day in / out | Dev contrast t | Raw p | Holm p | Validation desk $/day in / out | Validation contrast t |
|---|---:|---:|---:|---:|---:|---:|---:|
| FOMC statement day | 69 / 2,072 | +2,648 / −60 | 2.61 | .009 | 1.000 | −2,074 / +125 | −1.34 |
| Payroll or CPI at 08:30 | 201 / 1,940 | +139 / +16 | 0.59 | .552 | 1.000 | +465 / +0 | 1.71 |
| Last three trading days of month | 309 / 1,832 | +78 / +19 | 0.35 | .727 | 1.000 | +98 / +35 | 0.22 |
| Absolute ROD above prior-year tercile cutoff | 596 / 1,293 | +105 / −109 | 1.61 | .107 | 1.000 | +223 / −79 | 1.24 |
| Prior 20-day vol above its trailing median | 739 / 1,130 | +140 / −143 | 2.00 | .046 | 1.000 | +150 / −175 | 1.54 |

The vol comparison points in the same direction in both windows, while FOMC reverses. Removing FOMC, payroll and CPI days together gives **−$62/day** (t **−1.10**) in development and **+$103/day** (t **1.12**) in validation. The registered tests give no multiplicity-adjusted basis to add a filter. Month-end membership is a realized-session label used only for the contrast. The trailing-year groups omit 252 and 272 warm-up days respectively in development. [FOMC dates and times](../../../../configs/calendars/fomc_events.csv) · [BLS release calendar](../../../../configs/events/us_bls_0830_2009_2026.csv)

## H1 robustness and data quality

| Window and slice | Days | Desk $/day | Desk t | Desk Sharpe | Stress $/day | Stress t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010–2014 | 1,141 | +42 | 0.43 | 0.21 | −469 | −4.77 | −2.40 |
| Development, 2015–2018 | 1,000 | +11 | 0.14 | 0.07 | −499 | −6.59 | −3.45 |
| Development, MDP2 through 2015-11-19 | 1,365 | +87 | 0.96 | 0.45 | −422 | −4.66 | −2.18 |
| Development, after MDP2 | 776 | −78 | −1.02 | −0.60 | −591 | −7.66 | −4.52 |
| Development, Monday | 402 | −133 | −1.30 | −1.06 | −643 | −6.28 | −5.14 |
| Development, Friday | 423 | −180 | −1.48 | −1.27 | −690 | −5.65 | −4.85 |
| Validation, Monday | 188 | +113 | 0.71 | 0.77 | −386 | −2.44 | −2.63 |
| Validation, Friday | 197 | +245 | 1.35 | 1.47 | −250 | −1.36 | −1.50 |
| Development, exact three marks | 2,131 | +25 | 0.39 | 0.15 | −485 | −7.50 | −2.79 |
| Validation, exact three marks | 997 | +50 | 0.49 | 0.25 | −449 | −4.39 | −2.19 |
| Development, fill at 14:31 with 14:30 signal | 2,141 | +25 | 0.40 | 0.15 | −485 | −7.69 | −2.84 |
| Validation, fill at 14:31 with 14:30 signal | 1,001 | +56 | 0.55 | 0.27 | −443 | −4.32 | −2.14 |

- The extract contains 3,237 session records. The regular-day rule excludes one by the regular flag and 93 by the 14:59 cutoff. The first admitted day, 2010-06-08, has no prior eligible close, leaving 3,142 H1 observations across the two separate windows. All 50 ZN switches found the entry contract’s prior close. The first-notice rule selected the day’s second contract on 29 ZN dates. The fully absent 2014-10-03 outage is skipped by the session calendar, although the vendor condition table marks the date available. [Data quality registry](../../../../configs/data_quality.csv)
- On degraded 2020-02-27 and 2020-02-28 the ZN entry or exit marks were up to 330 or 360 minutes stale. Staleness carried into the next eligible date’s previous-close input. Excluding any link with a vendor-degraded date gave **+$29/day** (t **0.44**) and **+$62/day** (t **0.61**) in development and validation. The main H1 verdict is also stable with all three exact-minute marks. Earlier MDP2 trade bars can contain system-priced spread-leg prints. The desk result turns negative in late development after the flagged era.
- The extract flags a different pre-launch product under `TN`. The Ultra 10-Year series begins in January 2016 after that history is excluded. Across both windows TN had 163 stale 14:30 marks versus 13 for ZN, making a separate mark audit important for the shorter TN trade. The extract has trade bars and fixed durations. Quote depth, queue position, CTD-adjusted DV01 and realized fills at those clocks remain unverified. [Extract builder](../../../../scripts/study_extract_seas1.py) · [Data documentation](../../../../docs/DATA.md)
- The clock fixture checks 14:29 versus 14:30 and 14:59 versus 15:00, missing marks, dated identity and first-notice holidays. Perturbing all 321,793 ZN bar rows starting at 14:30 or later changed 3,141 exit marks while leaving all 3,142 known H1 directions identical when each day’s realized prior close was held fixed. Past bars still contribute to their own next session’s predictor. The causal truncation and corruption tests also pass for the rolling features.

## EXPLORATORY · A five-minute TN signal

I scored **8,598 additional specifications on development**. They covered six outrights, directional baskets with both common and leg-specific signals, five fixed-DV01 curves and a three-leg DV01-neutral fly. The grid varied entry from 14:00 to 14:55 for the 15:00 exit, nearby exit clocks, previous-close and open-to-decision moves, one- and two-hour trends, cross-tenor predictors and curve reversal. It also tested agreement, prior-volatility sizing, large-move thresholds and macro-event filters known by the decision clock. The total of **8,734 distinct tests and strategy specifications** includes the 131 registered tests, the exploratory grid, the registered timing placebo, H1’s delay, and three new post-selection execution variants. Window repeats and alternate costs use the same specification. [Complete trial ledger](trials.csv)

The development selection ranked desk-net daily Sharpe among rules with at least 600 scoreable days, at least 150 active days, and at least 50 trades and positive desk-net means in each chronological half. Of 8,598 rules, 1,158 qualified. The unrestricted Sharpe leader was the same rule. **At 14:55 in TN, trade the common sign of the prior 15:00-to-14:55 and prior 15:00-to-08:50 returns if the absolute 14:55 ROD move is at least one prior-60-session SD. Exit at 15:00, at USD 3,000 DV01.** Its two chronological development halves earned +$72 and +$77 per eligible day. Validation scored that frozen rule.

| TN window | Eligible / traded days | Gross $/day | Desk $/day | Desk t | Desk Sharpe | Stress $/day | Stress t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, 2016–2018 with warm-up | 683 / 185 | +108 | +75 | 3.43 | 1.97 | −23 | −1.10 | −0.62 |
| Validation, 2019–2022 | 1,001 / 271 | +166 | +133 | 3.62 | 2.51 | +41 | 1.15 | 0.80 |

The desk-net means per trade day were **+$277** and **+$493**, with trade-day hit rates of **56.2%** and **57.6%**. Desk-net means were positive in each year with history. Validation rose from +$78/day in 2019 to +$211/day in 2022. The separate 95% HAC intervals for desk-net yield bp/day were [0.0107, 0.0393] and [0.0204, 0.0685] before accounting for selection. The desk-net medians were zero because most dates were flat.

| TN concentration | 5% winsorized $/day | Largest absolute day, P&L | $/day without it | Leave-one-out t range |
|---|---:|---|---:|---:|
| Development desk | +76 | 2018-03-21, −$4,051 | +81 | [3.19, 3.91] |
| Development stress | −22 | 2018-03-21, −$4,435 | −17 | [−1.35, −0.84] |
| Validation desk | +101 | 2020-03-20, +$9,390 | +124 | [3.46, 3.91] |
| Validation stress | +8 | 2020-03-20, +$9,088 | +32 | [0.98, 1.31] |

| TN clock or rule check | Dev desk $/day, t, Sharpe | Val desk $/day, t, Sharpe | Dev / val stress Sharpe |
|---|---|---|---|
| Same filter, enter at 14:50 with a 14:50 signal | +31, 1.24, 0.72 | — | −1.56 / — |
| Drop the large-move filter | +52, 1.65, 0.93 | — | −3.90 / — |
| Drop the filter and use ROD sign alone | +47, 1.28, 0.71 | — | −4.63 / — |
| Restrict to exact entry and exit marks | +69, 2.64, 1.72 | +139, 3.71, 2.59 | −0.83 / 0.89 |
| Fill at 14:56 with the 14:55 signal | +80, 3.66, 2.26 | +127, 3.84, 2.47 | −0.52 / 0.70 |
| Exit at 14:59 | −5, −0.27, −0.15 | +28, 1.01, 0.71 | −3.24 / −1.59 |
| Exit at 15:05 | +73, 2.51, 1.42 | +98, 2.30, 1.30 | −0.51 / 0.07 |

The first three rows are neighboring cells from the original development grid. The remaining rows are post-selection execution diagnostics on the frozen rule with no reselection. Of its 185 development trades, 24 had a stale entry mark. Of its 271 validation trades, four had a stale entry mark and one had a stale exit mark. The exact-mark subset and the delayed fill both retain a positive desk-net result. The final minute contributes **+$80/day** in development and **+$105/day** in validation by differencing the fixed 15:00 and 14:59 exits. That dependence matters more for execution than the delayed entry.

The validation Sharpe reaches the desk’s target range at modeled costs. The development DSR probability is about **4 × 10⁻²⁴**, using 8,729 selection-family tests and the cross-sectional variance of 8,724 daily strategy Sharpes. The large trial count and wide range of Sharpes drive the result. Correlated rules and unequal histories make this deflation an approximate selection diagnostic. Validation stress Sharpe is only **0.80**, and the dev stress loses money. I would keep the TN finding exploratory and test the frozen signal in a separately authorized unseen sample with executable bid and ask marks through the closing minute. The next test should measure fill quality and depth for USD 3,000 DV01 and preserve the registered minute-boundary convention. Those observations would distinguish a repeatable closing flow from a price-mark effect. [Execution sensitivity and full results](results.json)

## In plain language

The 10-year contract tended to keep moving in the same direction in the last half hour, but the average gain left after costs was small and varied too much to rely on. One narrower rule in the Ultra 10-Year made enough in validation to reach the desk’s Sharpe target under modeled costs. Most of its edge came in the final minute, and it struggled under the higher cost assumption. Whether the desk can actually capture that minute is the question the next test needs to answer.
