# ZQ-1 · Grok

Both hypotheses are **reject**. H1 fails the development mean and the 2016–2018 slice. Its validation mean is positive only on the letter of the rule. H2’s development mean is positive and its validation mean is not. The 2023–2026 holdout was not run: the extract stops on 2022-12-30, and criteria 1–3 do not all pass. Every number below is from `results.json`, rewritten by `study.py` on this extract.

The causality check passed on all 145 development and validation six-month entries: corrupting every settlement after the entry date left the entry futures rate and the H2 position unchanged. The calendar-day EFFR average matches the 68 exchange finals to 0.0484 bp. Thirteen quarterly SR3 next-session marks match backward compounded SOFR to 0.0049 bp.

## (a) What was done

Entry is the last ZQ session of calendar month t, for the contract whose expiration month is t+n. The realized rate is the calendar-day average of official EFFR, with the previous business day’s rate on non-business days. A weekday after the last print is missing. A weekend after the last print takes that print, which is how December 2022 (ending on a Saturday) is filled. Excess return in bp of rate is the futures rate at entry minus that average, which is `100 * (P_final - P_entry)`. Cost is that contract’s own tick on the entry date plus USD 2.50 once. Every six-month entry in this extract has a 0.0025 tick, so the cost is 0.31 bp (0.25 + 0.06). The 0.06 bp fee is 2.50 / 41.666…, one bp of a USD 5 million 30-day contract. Annualized mean is the per-trade mean times 12/n.

Windows are by contract month: development 2010-12 through 2018-12 (97 trades at n = 6), validation 2019-01 through 2022-12 (48). Contract months from 2023-01 are listed as `holdout_not_in_extract` and are not priced. One instrument is kept per expiration, the id with the most rows.

H2 fits `rx = a + b f + c ΔNFP` by OLS on every earlier n = 6 trade whose contract month is on or before the entry month and whose payroll growth is known. The current trade’s contract month is six months later, so it is not in its own sample. `f` is the futures rate in percent. `ΔNFP` is 10,000 times the 12-month log change in latest-vintage PAYEMS for reference month t−1, in bp. The position is the sign of the fitted value. There is no cost hurdle. Trading starts once 36 contracts have settled. The first H2 trade is the May 2014 contract, entered 2013-11-29, with exactly 36 settled trades. Development H2 has 56 trades (35 long, 21 short). Validation has 48 (33 long, 15 short).

Newey–West t-statistics use statsmodels HAC with its default small-sample correction. The lag is `max(floor(4*(T/100)^(2/9)), n−1)`, then capped at T−2 if a fit requires it. Headlines use lag 5. One-sided p-values (normal, not Student-t) are for strategy cells whose sign is fixed positive. Two-sided p-values are for contrasts. Holm is the step-down adjustment over the 17 pre-registered development tests. The per-trade Sharpe is mean over sample standard deviation, not annualized. The 5% winsorised mean uses the 5th and 95th percentiles of that same window. Leave-one-out recomputes the Newey–West t after dropping each trade.

The deflated Sharpe follows Bailey and López de Prado (2014) with the cross-sectional variance of the 16 development trial Sharpes, Pearson kurtosis, and Euler’s constant 0.5772156649. The 16 are H1 at n = 1..12, H2, H2 with payroll lagged two months, the day-15 entry, and the exploratory strict-settlement rule. Cost stresses, calendar slices, the five contrasts, and the four SR3 books are counted as variants and kept out of that variance. Overlapping returns make T too large, so the probability is optimistic on that axis. A second hurdle uses the null variance `1/(T−1)`.

Twenty-eight variants were evaluated. `research/trials.csv` was not updated: this brief allows files only under `research/signals/ZQ-1/grok/`.

### Deviations, and why

1. Holdout status is `not_run`. The extract has no settlement after 2022-12-30, and the brief reserves that window for Claude.
2. Expanding medians use strictly earlier entries. The current point is excluded. They are not frozen at the end of development, because the pre-registration says expanding. There is no extra burn-in, which would be a tuned threshold.
3. H2 regresses gross excess return, the quantity the pre-registration defines before costs. Costs are subtracted after the sign is chosen, in either direction.
4. The futures rate is in percent and payroll growth is in bp. The sign of the fitted value is unchanged if either regressor is rescaled. Coefficients are stored so another study can reconcile a different scaling. Positions should match if the only difference is scale.
5. The settled sample includes a contract month equal to the entry month, the literal reading of “contract month ≤ t”. E1 drops that month. It is exploratory, counted in the 28, and included in the deflated-Sharpe cross-section. It is not a replacement for H2.
6. SR3 is one sentence in the pre-registration. The implementation enters at the last SR3 session of the month 3k months before a March, June, September, or December expiration, k = 1..4, validation expirations only. The realized rate is compounded SOFR on `[third Wednesday of M−3, third Wednesday of M)`, Actual/360. That identity is what the next-session mark equals. Successive quarters do not overlap, so the Hansen–Hodrick floor is zero; the printed lag of 2 is the `4*(T/100)^(2/9)` term at T = 16. Annualization uses 3k months. The USD 2.50 fee is 0.10 bp because the SR3 contract is USD 25 per bp. That dollar value is the CME contract spec, not a field in the extract.
7. Horizons n = 1..12 and the five contrasts are development only. Validation was not computed for n other than 6. The zero-lower-bound split is reported on both windows because section 3 asks for it on the primary book.
8. The 1.5-tick stress and the 2010–2015 and 2016–2018 slices are the same positions under a different cost or a subset. Putting them into the Sharpe cross-section would shrink the variance and weaken the penalty. They are counted and excluded from it.
9. Winsorisation, the largest and smallest trade, and the leave-one-out t range describe the same series. They are not extra variants.
10. The exchange final is an audit. P&L uses the unrounded EFFR average, including for the 68 months that have a final.

## (b) Primary results and kill criteria

### H1, long the six-month contract

| window | n | mean net bp | median | NW t | lag | hit | gross | cost | ann. | Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| development | 97 | −0.4995 | +1.3567 | −0.2495 | 5 | 0.598 | −0.1895 | 0.31 | −0.999 | −0.051 |
| validation | 48 | +1.5351 | −0.5729 | +0.0873 | 5 | 0.438 | +1.8451 | 0.31 | +3.070 | +0.026 |

Development concentration: 5% winsorised mean −0.513 bp, so the negative mean is not one print. Largest trade +19.92 bp, mean without it −0.712. Smallest and most extreme −27.41 bp, mean without it −0.219. Leave-one-out t stays between −0.359 and −0.115.

Validation concentration: 5% winsorised mean +2.804 bp. Largest trade +143.92 bp, and the mean without it is −1.494 bp. Smallest −134.31 bp, mean without it +4.425. The most extreme trade is the +143.92. Leave-one-out t runs from −0.090 to +0.266. The median is negative and the hit rate is 44%.

Kill criteria:

1. Development mean ≤ 0 or NW t < 1. **Fail.** Mean −0.50 bp, t −0.25.
2. Validation mean ≤ 0. **Pass on the letter of the rule.** Mean +1.54 bp. The median is negative, and removing the single largest trade flips the mean to −1.49 bp. The winsorised mean stays positive. The rule is not rewritten. The pass is one episode against another.
3. Development contract months 2016–2018, mean net ≤ 0. **Fail.** n = 36, mean −7.144 bp, median −7.536, t −1.903, hit 0.306. Leave-one-out t stays between −2.281 and −1.793.
4. Holdout. **Not run.**

**H1 verdict: reject.**

### H2, sign of the real-time forecast

| window | n | long | short | mean net bp | median | NW t | hit | ann. | Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| development | 56 | 35 | 21 | +1.5763 | +1.4610 | +0.5000 | 0.625 | +3.153 | +0.132 |
| validation | 48 | 33 | 15 | −9.8018 | −3.5799 | −0.6169 | 0.292 | −19.604 | −0.166 |

Development concentration: winsorised mean +1.697. Largest +19.92, mean without it +1.243. Smallest −27.41, mean without it +2.103. Leave-one-out t stays positive, +0.394 to +0.711.

Validation concentration: winsorised mean −8.533. Largest +143.92, mean without it −13.07. Smallest −134.31, mean without it −7.15. Leave-one-out t stays negative, −0.901 to −0.476.

The development mean is not a successful short of 2017. That year is −14.60 bp with a hit rate of 0.083, worse than H1’s −13.81, so the book was long. It was short in 2018: +11.73 bp, hit rate 1.0, against H1’s −12.35. In validation it was short through 2019 (−15.33 bp, hit 0.25, against H1’s +14.71) and long through 2022 (the year equals H1’s −64.73 bp, hit 0.083). 2020 is +41.78 bp, hit 0.50, against H1’s +57.09. 2021 equals H1.

Coefficients at the last development trade (December 2018 contract, 91 settled): intercept +6.590, futures slope −13.293 bp per percent, payroll slope −0.00887 bp per bp of log payroll growth, position −1. Through every contract settled by December 2018 (97): intercept +5.983, futures −9.004, payroll −0.0126. At the last validation trade (139 settled): intercept −0.150, futures +8.546, payroll −0.00334, position +1. Through December 2022 (145): intercept +2.264, futures +0.271, payroll −0.0175. The payroll slope stays small and negative. The futures slope is large and negative at the end of development and about zero by the end of validation. Piazzesi and Swanson’s futures-rate slope had the other sign.

Kill criteria:

1. Development mean ≤ 0. **Pass.** Mean +1.58 bp. The t-statistic is not part of this rule. It is +0.50.
2. Validation mean ≤ 0. **Fail.** Mean −9.80 bp.
3. Holdout. **Not run.**

**H2 verdict: reject.**

## (c) Comparison with Piazzesi and Swanson

Piazzesi and Swanson (Journal of Monetary Economics 55(4), 2008, 677–691, https://doi.org/10.1016/j.jmoneco.2008.03.011) report that buying the six-month-ahead Fed funds future at month-end and holding it to settlement earned about +30.7 bp per trade over 1988–2005, HAC t about 2.7–3.7 on 207 months, and about +21 bp per trade after 1994 (about 25–43 bp a year). This study’s development mean is −0.50 bp (t −0.25) and the validation mean is +1.54 bp (t +0.09).

The pre-registration’s power note still holds as a statement about their standard error: a +30.7 bp effect with t = 2.7 on 207 overlapping months would be about t = 1.85 on 97, and +21 bp about t = 1.3. A reject of a near-zero mean is therefore not an underpowered miss of their point estimate under that historical standard error. Under this sample’s own HAC standard error of the mean, about 2.0 bp, a +30 bp mean would sit about 15 standard errors above what is observed. Both statements are true, and they answer different questions.

The 2010–2015 slice is the closest thing to their premium: n = 61, mean +3.422 bp, median +2.511, t +2.931, hit 0.770, about +6.8 bp a year. That is an order of magnitude below the post-1994 +21 bp per trade, and 2016–2018 gives it back.

Their conditioners do not travel. They found a larger premium when payroll growth was weak and when the futures rate was high. Here, payroll growth below its expanding median (H-Z1) has a mean of −11.78 bp against +2.21 bp otherwise (19 versus 77 trades, t −6.49). A futures rate above its expanding median (H-Z2) has −2.85 bp against +2.04 bp (t −1.42). The split that survives multiple testing is the zero lower bound.

That reading matches Diercks and Carl (FEDS Notes, 2019-01-08, https://www.federalreserve.gov/econres/notes/feds-notes/a-simple-macro-finance-measure-of-risk-premia-in-fed-funds-futures-20190108.html): measured against surveys, the premium since 2000 has been about −1 bp a month, and the futures-minus-realized gap has come from surprises rather than a premium a desk can underwrite. Cieslak (Review of Financial Studies 31(9), 2018) is the pre-registration’s third citation for the same mechanism and is not re-estimated here.

## (d) By year, the zero lower bound, conditioners, multiple testing, SR3

### H1 by contract year, net bp

| year | n | mean | NW t | hit |
|---|---:|---:|---:|---:|
| 2010 | 1 | +5.37 | — | — |
| 2011 | 12 | +7.34 | +6.20 | — |
| 2012 | 12 | −0.98 | −0.96 | — |
| 2013 | 12 | +2.43 | +1.55 | — |
| 2014 | 12 | +2.15 | +2.54 | — |
| 2015 | 12 | +6.01 | +2.26 | — |
| 2016 | 12 | +4.72 | +1.82 | — |
| 2017 | 12 | −13.81 | −2.98 | — |
| 2018 | 12 | −12.35 | −5.56 | — |
| 2019 | 12 | +14.71 | +2.03 | 0.75 |
| 2020 | 12 | +57.09 | +2.29 | 0.58 |
| 2021 | 12 | −0.92 | −1.51 | 0.33 |
| 2022 | 12 | −64.73 | −2.96 | 0.08 |

Development hit rates by year are in `results.json` only where the year block stores them. The economic path is the one the pre-registration expected: gains while futures priced a liftoff that came late, losses in the 2017–2018 hikes, a large 2020 gain, and large 2022 losses. The validation average is those last two episodes offsetting.

### Zero lower bound, front futures rate below 0.25% at entry

Development: on the floor, n = 66, mean +3.251 bp, t +3.058. Off the floor, n = 31, mean −8.485 bp, t −2.231. No missing front rate. This is the same split as H-Z5. Kill criterion 3 uses the calendar years 2016–2018, not this flag, and those years fail on their own.

Validation, same flag: on the floor, n = 24, mean −17.75 bp, t −1.41. Off the floor, n = 24, mean +20.82 bp, t +0.93. The sign flips relative to development. The 2019–2020 gains were entered before the floor. The 2022 losses were entered from the floor, into a hiking cycle the futures had not priced. A premium that exists only at the zero lower bound is not what this flag shows in validation either.

### Conditioners, development, two-sided, Holm with the 12 horizons

| test | in / out / undefined | mean in | mean out | difference | t | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| H-Z1 weak payroll | 19 / 77 / 1 | −11.78 | +2.21 | −13.99 | −6.49 | 1.5e−9 |
| H-Z2 high f(6) | 51 / 45 / 1 | −2.85 | +2.04 | −4.89 | −1.42 | 1.00 |
| H-Z3 curve prices hikes | 82 / 15 / 0 | −0.76 | +0.94 | −1.71 | −0.63 | 1.00 |
| H-Z4 easing vs six months earlier | 28 / 63 / 6 | +3.35 | −2.74 | +6.09 | +1.91 | 0.85 |
| H-Z5 f(1) < 0.25% | 66 / 31 / 0 | +3.25 | −8.49 | +11.74 | +2.98 | 0.046 |

H-Z1 and H-Z5 are the two contrasts whose Holm p-values are below 0.05. H-Z1 is the opposite of the published payroll conditioner, and the cell is thin because payroll growth trended up, so few entries fall below a strictly prior expanding median. It is reported. It is not a new rule. H-Z4 does not survive Holm. H-Z5 is the zero-lower-bound result already used in the kill decision.

### Horizons n = 1..12, development only, one-sided, all Holm p = 1

| n | trades | mean net bp | NW t | lag |
|---:|---:|---:|---:|---:|
| 1 | 97 | −0.139 | −0.821 | 3 |
| 2 | 97 | −0.118 | −0.278 | 3 |
| 3 | 97 | −0.133 | −0.190 | 3 |
| 4 | 97 | −0.360 | −0.358 | 3 |
| 5 | 97 | −0.4995 | −0.341 | 4 |
| 6 | 97 | −0.4995 | −0.249 | 5 |
| 7 | 96 | −0.550 | −0.208 | 6 |
| 8 | 95 | −0.402 | −0.117 | 7 |
| 9 | 94 | −0.294 | −0.068 | 8 |
| 10 | 93 | +0.118 | +0.022 | 9 |
| 11 | 92 | +0.534 | +0.083 | 10 |
| 12 | 91 | +1.130 | +0.149 | 11 |

n = 5 and n = 6 have the same mean and the same gross mean at the ten decimals stored in JSON. They are not the same series: medians are +0.851 and +1.357, t-statistics are −0.341 and −0.249, and the extreme trades differ. Longer horizons turn slightly positive with t-statistics near zero. None of the twelve survive Holm. Counts below 97 are missing early entries, not dropped trades: ZQ settlements start on 2010-06-07, so n = 12 cannot be entered for contract months December 2010 through May 2011.

### Robustness

Costs at 1.5 ticks (0.435 bp) leave the same signs: development −0.624 bp, t −0.312; validation +1.410 bp, t +0.080.

Entry on the last session on or before the 15th: development −0.422 bp, t −0.194, hit 0.598, still 97 trades. Validation +2.910 bp, t +0.152, hit 0.479. The mean without the largest validation trade (+141.93 bp) is −0.048 bp.

Payroll lagged two reference months, t−2 against t−14, produces the same positions and the same P&L as H1’s companion H2 in both windows, to the stored ten decimals. It is still one of the 28 variants and one of the 16 Sharpe trials. It is not a second independent test. Lagging the series by a month did not change a sign. Revisions of the latest vintage could still change history; this check does not measure that.

### Multiple testing

The best development per-trade Sharpe among the 16 trials is the exploratory strict rule, E1, at 0.149 on 55 trades. Its deflated Sharpe probability against the cross-sectional hurdle is 0.533. Against the null-variance hurdle it is 0.255. H1’s own deflated Sharpe probability is 0.030, because its Sharpe is negative. E1’s validation mean is −15.29 bp (t −1.11, hit 0.271), worse than H2’s −9.80. The name on the deflated-Sharpe line is not a candidate to trade. The cross-section also contains H2’s payroll-lag twin, whose Sharpe equals H2’s, which slightly shrinks the variance. Overlap makes every probability too high relative to a sample of independent six-month bets.

### SR3, validation only

| k | n | mean net bp | median | t | lag | hit | ann. | mean without largest |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 16 | −0.633 | −1.297 | −0.456 | 2 | 0.375 | −2.53 | −1.56 |
| 2 | 16 | +1.757 | −1.290 | +0.140 | 2 | 0.375 | +3.51 | −8.14 |
| 3 | 16 | +1.070 | −0.295 | +0.041 | 2 | 0.438 | +1.43 | −8.34 |
| 4 | 15 | +5.227 | +1.216 | +0.129 | 2 | 0.600 | +5.23 | −5.09 |

Cost is 0.35 bp on every trade: a 0.25 bp tick plus the 0.10 bp fee. k = 4 is missing March 2019 because SR3 listings in the extract begin 2018-04-27, so there is no March 2018 entry (`no_entry_settlement`). k = 2, 3, and 4 have a positive mean and a t-statistic near zero, and each mean changes sign if the largest trade is removed. k = 4’s smallest trade is −282 bp; the mean without it is +25.8 bp. k = 1 is not a clean forward premium: the entry is the month-end of the month in which the reference quarter starts, so roughly the first two weeks of the quarter are already known. None of this confirms the Fed funds result on SOFR, and none of it is in the development Sharpe family.

## (e) Data problems

- Instrument 140479 (February 2013 expiration, 10 rows, tick 0.005, no open interest, no final) was dropped in favour of the long instrument for that expiration. The two date ranges do not overlap, so no six-month entry changes.
- No SR3 instrument was dropped.
- Exchange finals exist for 68 ZQ months, not for every month from 2010-06 through 2022-12. The EFFR average is used for every month. On the 68, the largest absolute gap is 0.048387 bp, inside the pre-registered 0.05 bp bound. The gap is the exchange print’s rounding, not a different rate.
- Thirteen quarterly SR3 next-session marks, March/June/September/December only, match backward compounded SOFR within 0.004893 bp. A forward quarter does not match those marks. Serial-month SR3 contracts are not traded. The extract’s ten-day window around expiration is why the stored “final” is the next session rather than a print ninety days later, and for this contract that next session is the economic final of the backward quarter.
- ZQ history starts 2010-06-07. Horizons beyond six months miss the early development entries counted in the table above. No other development six-month trade is missing.
- The wide 0.005 tick appears on contracts about four to five years out and on the dropped stub. It is not on any n = 6 entry in this study.
- PAYEMS is the latest vintage, which the pre-registration specifies. It is not a real-time vintage. A revision can rewrite H2’s history. The two-month lag, a crude publication delay, did not flip a position in this sample.
- The 0.25% zero-lower-bound flag and the 2016–2018 calendar slice are different objects. Both are reported. Only the calendar slice is kill criterion 3.
- H-Z1’s raw two-sided p-value is stored as 1e−10 because floats in `results.json` are rounded to ten decimals. The t-statistic is −6.49, so the unrounded p-value is smaller than that. The Holm value 1.5e−9 is the adjusted figure after that rounding.

## (f) What I would change, and why

I would not trade the unconditional long. The post-2008 sample does not reproduce a 30 bp premium. The validation mean is one stretch in 2020 against one stretch in 2022, the median trade in that window lost money, and dropping the largest winner flips the sign. A median or a leave-one-out rule would have failed criterion 2. The pre-registered rule did not, and the verdict stays reject because criteria 1 and 3 fail anyway.

I would not replace H2 with E1. Requiring the contract to have settled before the entry month is what a desk could know if the just-expired month’s average is unpublished on the last trading morning. Development improves slightly (+1.79 bp, t +0.57, n = 55). Validation gets worse (−15.29 bp). The futures-rate slope also has the wrong sign relative to the paper at the end of development and then collapses. Real-time payroll vintages (ALFRED) are the open data question, because the latest vintage can rewrite the regression even though a one-month extra lag did not.

On SR3, a forward-starting book should not include k = 1’s known stub. Entering on the IMM date before the quarter, or reporting k ≥ 2 only, would match the question. Those books are still one trade away from a negative mean.

The validation “mean > 0” rule is weak next to the concentration lines the protocol already requires. I would not change the recorded verdict. I would add a median, or a mean without the largest trade, to the kill criteria before anyone calls a later sample validated.

Overlapping six-month returns make both the Newey–West lag and the deflated Sharpe treat the sample as larger than the number of independent policy episodes. The deflated Sharpe of 0.53 on the best trial is not evidence of a premium.

## (g) For the website

Buying the Fed funds future for the month six months ahead, and holding it until that month’s rate is known, did not earn a reliable premium after costs from 2010 through 2022. The trade made money while the Fed was pinned near zero and the market kept expecting liftoff, and it lost money when the Fed hiked faster than futures had priced, notably in 2017–2018 and in 2022. In the later window the 2020 collapse was a large gain and 2022 was a large loss. The average is slightly positive only because those two stretches offset, and the typical trade in that window lost money. A published rule that goes long or short based on the futures rate and payroll growth did not repair it: the rule was short in 2018, which helped, and it stayed long through 2022 and short through 2019. The study rejects the signal. The 2023–2026 holdout was not in the data.

Figures: `excess_return_by_contract_month.png` is the net bp of each H1 trade. `cumulative_net_pnl.png` is the cumulative sum of those overlapping per-trade nets, each window starting at zero. It is not a funded net asset value.
