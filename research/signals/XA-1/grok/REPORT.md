# XA-1 · Grok

<!-- ROUND2 -->
## Round 2

**Verdict: reject.** Round 2 declared 20 variants before scoring and selected R17 (GC leading ZF, L 15, h 15, |z| >= 4) as the highest development desk-net t (2.24). 17 of the 20 have a positive development daily net. The next development t is 2.18 on R09. The pick earns 0.0392 bp a day in development (Sharpe 0.73, 118 USD a day at USD 3k DV01, 0.38 trades a day, t 2.24) and -0.0315 bp a day in validation (Sharpe -0.42, t -0.81, -95 USD a day). Before cost the same trades earn 0.0541 bp a day in development (t 3.07) and -0.0143 bp a day in validation (t -0.38). One tick plus USD 2.50 changes the daily net to -0.0247 bp in development and -0.1057 bp in validation. Entering one minute later, and keeping the original exit, changes the development daily net to 0.0241 bp (t 1.40) and the validation daily net to -0.0311 bp (t -0.92). The rule fails the holdout gate. The holdout stays unspent. This is the outcome written down before the scores.

### Declared before any score

Round 2 of XA-1, written before any round-2 score. Each variant is the pre-registered catch-up: position sign(gap) when |z| is at least the cut, one position at a time. Clocks, beta and z match round 1: 08:35-14:55 New York, 13:59-14:30 removed on scheduled FOMC statement days, OLS with an intercept on the non-overlapping L-minute clocks of the previous 20 sessions, at least 10 sessions, today excluded. L is 15 for every variant, because every development-positive family cell in round 1 had L = 15. Leaders are 6J, GC and 6E. Targets are ZF and UB. Holds are 15 or 30 minutes. Cuts are |z| = 3 or |z| = 4. The grid is every leader-target pair at |z| = 3 for both holds (12), every pair at |z| = 4 with a 15-minute hold (6), and 6J into ZF and into UB at |z| = 4 with a 30-minute hold (2). GC and 6E at |z| = 4 with a 30-minute hold are left out so the list stays at 20. Entry is the open of the decision minute. Exit is the open h minutes later, or the last close before it when that open is missing. A missing entry open drops the signal before it can block a later minute. An exit may fall after 15:00 when the decision is late. That is the round-1 engine, and it is not filtered. P&L is yield bp per unit long at USD 3k DV01 per order. The daily series sums the day's net trades and records zero when the day has no trade. Development is 2010-06-07 through 2018-12-31. Validation is 2019-01-01 through 2022-12-31. The windows are never pooled. The holdout is not in this extract and is not read.

Expected outcome, written in `round2_declared` before the scoring process: Rejected. Round 1's gross H1 edge is about +0.025 yield bp a trade, smaller than the desk round trip, and the best development family cell (6J leading ZF, L 15, h 15, |z| >= 2.5) has a desk-net t near 1.1 and a negative validation mean. These 20 variants ask whether a larger gap or a 30-minute hold raises the edge per trade by enough to clear a development Newey-West t of 2.5 and a positive validation mean. The likely result is that the trade count falls faster than the edge rises, development t stays below 2.5, and the gate fails. Clearing the gate would still sit below the desk's annual Sharpe target of 2-3: on about 2,100 development days a Sharpe of 2 is a t near 6 when days are weakly dependent.

Pick rule: Highest development Newey-West t of the daily desk-net series. Ties break toward the higher development daily net, then the earlier variant id. Validation, the stress, the one-minute delay, concentration and the by-year split are not inputs to the pick. A non-finite t cannot win a tie against a finite t.

Gate: Pass when the development desk-net Newey-West t is at least 2.5 and the validation desk-net daily mean is positive.

One-minute-later entry: Reported for the picked rule only. The position decided at clock k is entered at the open of clock k+1 and exited at the original exit, the open of clock k+h. The hold shortens by one minute. This is a latency check. It is not a searched variant and it does not change the pick or the gate.

The list below is the development score of that frozen list. Validation was summarised only for the pick, after this table was written to `round2_development_locked`. The bold row is the pick. Rows stay in declaration order.

| id | leader | target | h | |z| | trades/day | bp/day | t | Sharpe | USD/day |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | 6J | ZF | 15 | 3 | 1.28 | 0.0320 | 1.29 | 0.46 | 96 |
| R02 | 6J | ZF | 30 | 3 | 0.98 | 0.0218 | 0.74 | 0.26 | 66 |
| R03 | 6J | ZF | 15 | 4 | 0.61 | 0.0358 | 2.10 | 0.66 | 108 |
| R04 | 6J | ZF | 30 | 4 | 0.45 | 0.0173 | 0.80 | 0.27 | 52 |
| R05 | 6J | UB | 15 | 3 | 1.20 | 0.0082 | 0.40 | 0.14 | 25 |
| R06 | 6J | UB | 30 | 3 | 0.94 | 0.0150 | 0.55 | 0.19 | 45 |
| R07 | 6J | UB | 15 | 4 | 0.53 | 0.0035 | 0.26 | 0.08 | 11 |
| R08 | 6J | UB | 30 | 4 | 0.41 | -0.0076 | -0.43 | -0.14 | -23 |
| R09 | GC | ZF | 15 | 3 | 0.97 | 0.0502 | 2.18 | 0.70 | 151 |
| R10 | GC | ZF | 30 | 3 | 0.82 | 0.0339 | 1.24 | 0.41 | 102 |
| R11 | GC | UB | 15 | 3 | 0.94 | 0.0128 | 0.63 | 0.23 | 38 |
| R12 | GC | UB | 30 | 3 | 0.81 | 0.0331 | 1.17 | 0.43 | 99 |
| R13 | 6E | ZF | 15 | 3 | 1.09 | 0.0307 | 1.29 | 0.43 | 92 |
| R14 | 6E | ZF | 30 | 3 | 0.88 | 0.0203 | 0.76 | 0.26 | 61 |
| R15 | 6E | UB | 15 | 3 | 1.02 | 0.0077 | 0.38 | 0.13 | 23 |
| R16 | 6E | UB | 30 | 3 | 0.85 | 0.0294 | 1.06 | 0.39 | 88 |
| **R17** | GC | ZF | 15 | 4 | 0.38 | 0.0392 | 2.24 | 0.73 | 118 |
| R18 | GC | UB | 15 | 4 | 0.29 | -0.0003 | -0.02 | -0.01 | -1 |
| R19 | 6E | ZF | 15 | 4 | 0.45 | 0.0234 | 1.31 | 0.44 | 70 |
| R20 | 6E | UB | 15 | 4 | 0.36 | -0.0055 | -0.39 | -0.14 | -17 |

### The pick, desk cost, USD 3k DV01 per order

| window | days | trades | trades/day | daily net bp | t | Sharpe | USD/day | stress bp/day |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| development | 2142 | 804 | 0.38 | 0.0392 | 2.24 | 0.73 | 118 | -0.0247 |
| validation | 1001 | 435 | 0.43 | -0.0315 | -0.81 | -0.42 | -95 | -0.1057 |

Hit rate (development, validation): 0.522, 0.451. Mean net per trade: 0.1045 bp, -0.0725 bp.

Gross, same trades, zero cost. This is a diagnostic. It was not a variant and it did not enter the pick.

| window | trades | mean bp/trade | daily bp | t | Sharpe | USD/day |
| --- | --- | --- | --- | --- | --- | --- |
| development | 804 | 0.1442 | 0.0541 | 3.07 | 1.00 | 162 |
| validation | 435 | -0.0329 | -0.0143 | -0.38 | -0.19 | -43 |

One-minute-later entry at the desk cost. The exit clock stays the original one.

| window | trades | trades/day | daily net bp | t | Sharpe | USD/day |
| --- | --- | --- | --- | --- | --- | --- |
| development | 829 | 0.39 | 0.0241 | 1.40 | 0.47 | 72 |
| validation | 451 | 0.45 | -0.0311 | -0.92 | -0.46 | -93 |

### Concentration, by year, and how far this goes

Development: median 0.0000 bp, 5% winsorised mean 0.0347 bp, largest absolute day 2010-11-10 at 9.90 bp, mean without that day 0.0346 bp, leave-one-out t on the 20 largest days from 2.07 to 2.45.

Validation: median 0.0000 bp, 5% winsorised mean -0.0013 bp, largest absolute day 2021-02-25 at -14.52 bp, mean without that day -0.0170 bp, leave-one-out t on the 20 largest days from -1.17 to -0.46.

| year | mean daily bp |
| --- | --- |
| 2010 | 0.0746 |
| 2011 | 0.1397 |
| 2012 | -0.0011 |
| 2013 | -0.0755 |
| 2014 | 0.0358 |
| 2015 | 0.0431 |
| 2016 | 0.1357 |
| 2017 | 0.0530 |
| 2018 | -0.0384 |
| 2019 | -0.0363 |
| 2020 | -0.0772 |
| 2021 | -0.1147 |
| 2022 | 0.1024 |

Share of trades whose exit is after 15:00: development 0.019, validation 0.028.

Deflated Sharpe of the pick on the 20 development daily Sharpes: 0.7758. The amendment's gate does not use this number. It is the multiple-testing diagnostic for a pick that is the maximum of 20.

Duplicate minutes (ZF, UB, 6J, GC, 6E): {'ZF': 0, 'UB': 0, '6J': 0, 'GC': 0, '6E': 0}. Tick fallbacks (ZF, UB): {'ZF': 0, 'UB': 0}.

Every figure in this section is at USD 3k DV01 per order. Desk-cost parameters are not written. The holdout was not read.
<!-- /ROUND2 -->


## Round 1

**Verdict: reject.** H1 (ES leading ZN, 5-minute gap, |z| ≥ 2, hold 5 minutes) loses money after the desk cost in development and in validation. Kill rule 1 fires (development daily net below zero, Newey-West t below 2). Kill rule 2 fires as well (validation daily net below zero). The holdout was not run. No family cell and no exploratory variant is positive in both windows. The deflated Sharpe of the best cell in each search is numerically zero.

The gross H1 path is positive in development (annual Sharpe 1.92, t 5.55) and weaker in validation (Sharpe 0.75, t 1.51). The desk cost reverses the sign in both windows. One tick plus USD 2.50 reverses it by a wide margin. The cumulative paths are in `h1_cumulative_usd.png`: gross rises through both windows, net falls throughout, and the vertical line is the first validation day.

## (a) What I did, and every deviation

The study recomputes from the XA-1 extract. `study.py` calls `core.py` and `stats.py`. A causal self-check passed: corrupting every ES and ZN bar from the decision clock onward leaves that clock's beta, trailing standard deviation and z unchanged; corrupting the whole day leaves beta and the trailing standard deviation unchanged; corrupting the bar that ends at the decision changes z.

**Clocks.** Minute k is the bar that starts at the decision. k runs from 95 to 475, which is 08:35 through 14:55 New York. On a scheduled FOMC statement day, k from 419 to 450 (13:59 through 14:30) is removed from the decision set, from the beta sample and from the z sample. An L-minute return at k is the close of minute k−1 over the close of minute k−L−1, in price bps. The target's yield-bp return is that price return divided by the fixed duration. A long position gains when the future's price rises. Entry is the open of minute k. Exit is the open of minute k+h, or the close of minute k+h−1 when that open is missing. One entry blocks the next h−1 minutes on the clock index, so an FOMC hole does not shorten the hold. A missing entry open drops the signal before it can block a later minute.

**Beta and z.** Beta is the OLS slope with an intercept of the target's L-minute yield-bp return on the leader's L-minute price return, at the non-overlapping decision clocks of the previous 20 trading days, with at least 10 days and a positive x-variance. Today is excluded. z is the gap divided by the sample standard deviation of the gap on all decision clocks of the previous 20 days. Each historical day's gap uses that day's own beta. H1 is ZN, leader ES, L = 5, h = 5, position sign(gap) when |z| ≥ 2.

**P&L.** Yield bp per unit long equals price bps divided by duration (ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5). The book is USD 3k DV01 per order. USD per day is the day's net yield bp times 3,000. The daily series includes days with no trade as zeros. Newey-West t is `ustalpha.eval.desk_cost.nw_t`. Annual Sharpe is the daily mean over the sample standard deviation, times √252. Development is 2010-06-07 through 2018-12-31 and validation is 2019-01-01 through 2022-12-31. The windows are never pooled. The desk cost is loaded from the extract and is not written out. The stress is one tick plus USD 2.50 per round trip, converted at that minute's open and at the tick valid for the traded instrument on that day.

**Contrasts.** Beta = 0 uses g = −(target return), the same |z| ≥ 2 rule, the same hold and the same one-position rule. The reported contrast is the Newey-West t of H1's daily net minus that rule's daily net, two-sided. The placebo draws one integer lag from 1 to 20 for each session (`numpy` Generator seed 7), replaces that session's leader return with the same clock on the lagged session, and keeps the real beta and the real trailing standard deviation. A lag that falls off the start of the sample is missing and does not fire.

**Family.** 6 leaders × ZF, ZN, UB × L in {1, 5, 15} × h in {1, 5, 15} × |z| in {1.5, 2.5} = 324 catch-up cells. H1's cut of 2 is not one of those two cuts. Seven Welch tests on H1's development trades, two-sided: sign of beta, 08:30 release days, FOMC days, three time buckets (08:35–10:30, 10:30–13:30, 13:30–14:55), and ES trailing 20-day volatility above its expanding median known from prior days. Holm uses one-sided normal p-values for the 324 cells and the two-sided Welch p-values for the seven contrasts, 331 tests in one step-down. The family deflated Sharpe uses 324 trials and the cross-sectional variance of those 324 development daily Sharpes (Bailey and López de Prado 2014). The claimed Sharpe is the per-day Sharpe of the tradable cell with the highest development annual Sharpe.

**Exploratory search, labelled EXPLORATORY.** The ranking was fixed before reading the grid: a cell is eligible when development has at least 150 trades, at least 0.25 trades a day and a positive daily net; the winner is the eligible cell with the highest development annual Sharpe, then the higher Newey-West t. Validation is not in the score. 596 variants:

| kind | count | rule |
|---|---:|---|
| continuation | 216 | minus the catch-up sign; ES, NQ, CL × ZN, ZF, UB × L 1, 5, 15 × h 1, 5, 15, 30 × \|z\| 2, 2.5 |
| catchup_z2 | 161 | catch-up at \|z\| = 2 on the family universe, except the exact H1 cell |
| leader_only | 96 | z of beta × leader return, the target's own move left out; ES, NQ × ZN, UB × L 1, 5 × h 1, 5, 15, 30 × \|z\| 1.5, 2, 2.5 |
| leader_dominates | 36 | catch-up only when \|beta × leader return\| > \|target return\|; ES × ZN, UB × L 1, 5, 15 × h 5, 15, 30 × \|z\| 2, 2.5 |
| long_h | 18 | ES → ZN catch-up, L 1, 5, 15 × h 30, 60 × \|z\| 1.5, 2, 2.5 |
| other_target | 9 | ES, L = 5, \|z\| = 2, h 5, 15, 30 on ZT, TN, ZB |
| basket | 36 | equal-DV01 ZF+ZN+ZB+UB; ES, NQ × L 1, 5, 15 × h 5, 15, 30 × \|z\| 2, 2.5 |
| mean_es_nq | 6 | mean of the ES and NQ z-scores on ZN, L = 5, h 5, 15, 30, \|z\| 2, 2.5 |
| mean_es_nq_cl | 6 | mean of ES, NQ and CL z-scores, same holds and cuts |
| agree_es_nq | 3 | ES and NQ both \|z\| ≥ 1.5 and the same sign, h 5, 15, 30 |
| h1_filter | 7 | H1 kept only on beta < 0, beta > 0, non-release days, release days, non-FOMC days, high leader vol, low leader vol |
| sized | 2 | H1 weight min(\|z\|/2, cap) for (cut, cap) = (2, 2) and (1.5, 2) |

`n_variants_evaluated` = 324 + 596 = 920. The exploratory deflated Sharpe uses all 920 development daily Sharpes. Every exploratory row is stored under `exploratory.searched` in `results.json`.

**Deviations from the pre-registration and from the skill note.**

1. The Holm family has 331 tests. The pre-registration says 330. Each named conditioner is its own test, including the three time-of-day buckets and the volatility split. I did not drop one to force the count to 330.
2. Sessions are kept only when `regular` is true and the last bar is at or after 14:59. The extract's first session is 2010-06-08, so the written start date 2010-06-07 is not in the sample. Development has 2,142 days and validation 1,001.
3. The FOMC skip uses scheduled statement dates only (review convention C2) and the fixed window 13:59–14:30, including statements whose printed time is not 14:00 or 14:15.
4. The placebo shifts the leader by one random earlier session per day. Beta and the trailing standard deviation stay the real ones. It is not a redraw of an independent day at every minute.
5. TN is traded only from 2016-01-12. The pre-TN code is a different contract.
6. `research/trials.csv` is outside the folder this study is allowed to write. Every variant is in `results.json` instead.
7. A sized book scales P&L and the USD 3k unit cost by the weight. It does not reprice the size-dependent part of the desk cost at the scaled DV01. Neither sized cell was eligible.
8. The basket charges each leg its desk round trip on an equal share of the USD 3k DV01. The basket's yield-bp P&L is the mean of the four legs. A missing leg drops the trade.
9. Days before beta and z exist stay in the daily series as zeros. Ten development days have no finite beta.
10. The MDP 2 split (through 2015-11-19, and development after that date) is a diagnostic. It was not a searched variant and it did not enter the ranking.
11. Yield bp per unit long follows the pre-registration (price bps / duration). The generic skill formula, which is positive when yields rise, is the opposite sign. The negative development betas (93.6% of days) match the pre-registration's description of stocks and bond prices moving against each other.

## (b) Results and kill verdicts

H1 at the desk cost, USD 3k DV01. Full precision is in `results.json`.

| | development | validation |
|---|---:|---:|
| days | 2,142 | 1,001 |
| trades | 17,173 | 8,758 |
| trades a day | 8.02 | 8.75 |
| mean net per trade, bp | −0.0297 | −0.0434 |
| hit rate | 0.435 | 0.431 |
| daily net, bp | −0.2380 | −0.3796 |
| USD a day at USD 3k DV01 | −714 | −1,139 |
| Newey-West t | −6.43 | −5.74 |
| annual Sharpe | −2.27 | −2.92 |

Gross, same trades:

| | development | validation |
|---|---:|---:|
| mean per trade, bp | +0.0247 | +0.0110 |
| daily, bp | +0.1976 | +0.0958 |
| USD a day | +593 | +287 |
| Newey-West t | +5.55 | +1.51 |
| annual Sharpe | +1.92 | +0.75 |

The hit rate is the same gross and net: the desk cost does not change the sign of an H1 trade. The daily net and the daily gross have opposite signs in both windows, so the desk round trip is larger than the gross edge. One tick plus USD 2.50:

| | development | validation |
|---|---:|---:|
| daily net, bp | −1.627 | −1.861 |
| USD a day | −4,880 | −5,584 |
| Newey-West t | −28.0 | −17.9 |
| annual Sharpe | −12.1 | −11.4 |
| hit rate | 0.271 | 0.269 |

**Kill.** Development daily net is below zero and the Newey-West t is below 2, so rule 1 rejects. Validation daily net is below zero, so rule 2 rejects. Verdict `reject`. The rule is not eligible for the holdout.

**Concentration, desk cost.** Development median −0.074 bp, 5% winsorised mean −0.231 bp. The largest day is 2014-10-15 at −11.59 bp; the mean without it is −0.233 bp. Leave-one-out t on the 20 largest days stays between −6.68 and −6.18. Validation median −0.141 bp, winsorised mean −0.360 bp. The largest day is 2022-06-24 at +17.48 bp; removing that winning day makes the mean −0.397 bp. Leave-one-out t stays between −6.13 and −5.46. The loss is not one day.

**By year, desk cost, mean daily bp.** 2010 +0.027 (from 8 June only). 2011 −0.099, 2012 −0.235, 2013 −0.193, 2014 −0.180, 2015 −0.343, 2016 −0.579, 2017 −0.091, 2018 −0.335, 2019 −0.288, 2020 −0.314, 2021 −0.260, 2022 −0.658. Every full year loses.

**MDP 2 diagnostic, development, desk cost.** Through 2015-11-19: 1,366 days, 7.71 trades a day, −0.181 bp a day, t −3.78, Sharpe −1.61. After that date: 776 days, 8.56 trades a day, −0.338 bp a day, t −6.09, Sharpe −3.83. Both halves lose. The later half loses more.

**What the fires are.** Of H1 fires with a non-zero target return, 98.7% have sign(gap) equal to the opposite of the target's own 5-minute return. The rule is, almost trade for trade, a fade of ZN's own move. Development beta is negative on 93.6% of the 2,132 days with a finite beta (median −0.0226). Validation beta is negative on 73.3% of days (median −0.0077). The median stays negative. The relationship is less stable in 2019–2022.

## (c) Comparison with the evidence

The pre-registration expected a minute-level lead to be small. It cites Dobrev and Schaumburg (Fed IFDP, 2015 and later) for S&P 500 e-mini futures leading cash Treasuries by milliseconds across the Chicago–New Jersey corridor, with little lag beyond that. This run had no network, so that paper was not re-opened; the citation is the pre-registration's, and I did not check a URL. The measured minute-level gap agrees with that expectation once the desk cost is charged. Before cost, development still shows a gross reversal edge. The beta = 0 contrast puts almost all of that edge on ZN's own move.

| | development | validation |
|---|---:|---:|
| beta = 0 daily net, bp | −0.2528 | −0.3839 |
| beta = 0 Newey-West t | −6.88 | −5.90 |
| beta = 0 trades a day | 8.00 | 8.94 |
| H1 minus beta = 0, bp a day | +0.0148 | +0.0043 |
| paired Newey-West t (two-sided p) | 0.58 (0.56) | 0.11 (0.91) |

The leader's contemporaneous print changes the daily net by about one and a half hundredths of a basis point in development. That difference is well inside noise in both windows.

Kurov, Sancetta, Strasser and Wolfe (2019), again as named in the pre-registration and not re-fetched here, report drift in Treasury futures before some releases. The H1 08:30-release split does not separate those days (Welch t 0.51). A catch-up after a five-minute gap is a different trade from a pre-release drift.

Hu, Jin and Pan (2025) is marked unverified in the pre-registration (a citation carried from a Gemini report). I do not use it as evidence. The claim as written there is that the stock-bond correlation turned from negative to positive after 2021. In this sample the median beta of ZN on ES is still negative in 2019–2022. The share of days with a negative beta falls from 0.936 to 0.733. That is a weaker negative price relationship, and it is not a positive median.

The pre-registration's power sketch (0.02 bp a day, daily standard deviation 0.5 bp, t about 1.8 over about 2,100 days) is not the binding constraint. H1 fires about eight times a day and the development t is −6.4. The estimate is precise.

## (d) Family, conditioners, placebo

**Placebo, desk cost.** Development: 30,017 trades, 14.01 a day, −0.502 bp a day, t −10.75, Sharpe −4.01. Validation: 12,013 trades, 12.00 a day, −0.498 bp a day, t −7.10, Sharpe −3.66. Replacing today's ES return with an earlier day's return makes the rule fire more often and lose more. It does not manufacture the gross H1 edge, and it does not rescue the net result. H1 and the placebo are both losses after the desk cost.

**Family, 324 cells, desk cost.** Every cell has at least 150 trades and at least 0.25 trades a day. Six cells have a positive development daily net. None of them has a development Newey-West t of 2 or more. The best one-sided p-value in the family is 0.129. Every Holm p-value, strategy cells and conditioners together, is 1. The deflated Sharpe of the best cell, with 324 trials, is about 10⁻²²⁹.

The development-best cell is 6J leading ZF, L = 15, h = 15, |z| ≥ 2.5. Development: 4,545 trades, 2.12 a day, +0.0345 bp a day, t 1.13, Sharpe 0.41, +104 USD a day. Validation: 2,119 trades, 2.12 a day, −0.0781 bp a day, t −1.39, Sharpe −0.63, −234 USD a day. The desk view is empty: zero cells are positive in both windows.

Development-positive family cells, and the one cell that is positive only in validation:

| leader | target | L | h | \|z\| | dev bp/day | dev t | dev Sharpe | val bp/day | val t |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 6J | ZF | 15 | 15 | 2.5 | +0.0345 | 1.13 | 0.41 | −0.0781 | −1.39 |
| GC | ZN | 15 | 15 | 2.5 | +0.0166 | 0.57 | 0.20 | −0.0543 | −1.08 |
| 6E | ZF | 15 | 15 | 2.5 | +0.0071 | 0.26 | 0.08 | −0.1144 | −1.97 |
| 6E | ZN | 15 | 15 | 2.5 | +0.0067 | 0.23 | 0.07 | −0.1625 | −2.87 |
| GC | ZF | 15 | 15 | 2.5 | +0.0053 | 0.19 | 0.07 | −0.0118 | −0.22 |
| 6J | ZN | 15 | 15 | 2.5 | +0.0015 | 0.05 | 0.02 | −0.1625 | −2.87 |
| 6E | ZF | 5 | 15 | 2.5 | −0.0335 | −1.01 | −0.35 | +0.0384 | 0.51 |

The cells that clear zero in development are all large-gap, 15-minute holds, and they are led by the yen, gold or the euro. ES, NQ and CL do not appear. The pre-registration's best guess was the opposite corner: |z| ≥ 2.5, L = 1, and fast days. L = 1 at the loose cut is where the family loses the most, because it trades most often. ES leading ZF at L = 1, h = 1, |z| ≥ 1.5 loses 1.21 bp a day in development (t −23.0, 38.7 trades a day).

**Conditioners on H1 development trades, two-sided Welch, same Holm.** Means are net yield bp per trade.

| conditioner | trades in | trades out | mean in | mean out | t | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| beta together vs apart | 899 | 16,274 | −0.0067 | −0.0310 | 1.07 | 1 |
| 08:30 release day | 4,805 | 12,368 | −0.0257 | −0.0313 | 0.51 | 1 |
| FOMC day | 658 | 16,515 | −0.0566 | −0.0286 | −0.80 | 1 |
| 08:35–10:30 | 8,523 | 8,650 | −0.0345 | −0.0250 | −1.04 | 1 |
| 10:30–13:30 | 6,264 | 10,909 | −0.0261 | −0.0317 | 0.61 | 1 |
| 13:30–14:55 | 2,386 | 14,787 | −0.0219 | −0.0309 | 0.65 | 1 |
| leader vol above median | 4,682 | 12,491 | −0.0334 | −0.0283 | −0.46 | 1 |

Days when beta is positive lose less per trade (−0.0067 against −0.0310). The t is 1.07. No split survives Holm, and every split has a negative mean on both sides.

## (e) Data problems

The extract has 3,237 sessions and 3,143 trading days after the regular-session and 14:59 filter, from 2010-06-08 through 2022-12-30. Duplicate minutes are zero on all six rate roots and all six leaders. ZN, ZF, ZB and UB resolved a tick on every trading day. ZN's traded-outright increment is 1/64 throughout. ZF is 1/128. ZB and UB are 1/32. ZT takes two values, 1/256 and 1/128; the stress uses the increment valid that day. TN's 1,398 fallback ticks are exactly the trading days before 2016-01-12, when this study does not trade TN. Every later TN day resolved a tick of 1/64.

The extract's quality file flags four items that touch this sample. 2014-10-03 is a vendor gap (no Treasury or STIR records) and is absent from the trading-day index. The MDP 2 era is flagged through 2015-11-19 because spread-leg prints can enter the one-minute bars; both halves of development lose, and the later half loses more. TN before 2016-01-12 is a different contract and is excluded. The original 3-year note is a different contract; this study does not trade it. A Globex incident on 2025-11-28 sits in the holdout, which is not in the extract.

Forward-filled closes carry the last trade across a missing minute inside the session. With no duplicate minutes, that fill is the only way a gap enters a return. Rolls stay between days: each session is one instrument, the front, or the second contract from the front's first-notice day.

## (f) How far the signal can be pushed, and what I would change

It cannot be pushed to an annual Sharpe of 2–3 after the desk cost, and it cannot be pushed to about USD 3k a day on USD 3k of DV01. Gross H1 earns about USD 593 a day in development and USD 287 a day in validation. Net H1 loses about USD 714 and USD 1,139 a day. The gross development Sharpe of 1.92 is the closest the pre-registered rule comes, and validation gross Sharpe is 0.75. Charging the desk cost, or one tick, takes the sign with it.

The search shows where the gross edge lives. All 216 continuation cells lose money in development. All 96 leader-only cells lose money in development. All 161 catch-up cells at |z| = 2 on ZF, ZN and UB lose money in development. All 18 longer ZN holds lose money in development. All seven day-filters of H1 lose money in development; the least bad is "trade only when beta is positive", at −0.0028 bp a day (t −0.32). Both sized books lose money in development. The |z| ≥ 2 book, whose weight is at least 1 and rises with |z|, loses 0.301 bp a day (t −5.81), against H1's −0.238. Averaging ES with NQ, or with NQ and CL, stays negative. Agreement of ES and NQ stays negative. So the gross edge is the catch-up sign, which here is a fade of the rates future's own move, and the leader is not the source of it.

Eight exploratory cells have a positive development daily net. Five meet the sample rule (at least 150 trades and 0.25 a day). Those five, in development rank:

| rule | dev trades/day | dev bp/day | dev t | dev Sharpe | val bp/day | val t | val Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| ES → ZT, L5, h15, \|z\| 2 | 5.09 | +0.0529 | 2.07 | 0.67 | −0.0970 | −1.39 | −0.71 |
| ES → ZT, L5, h30, \|z\| 2 | 3.96 | +0.0171 | 0.59 | 0.20 | −0.1143 | −1.44 | −0.74 |
| NQ → ZF+ZN+ZB+UB, L15, h15, \|z\| 2.5 | 1.66 | +0.0115 | 0.44 | 0.15 | −0.1157 | −2.31 | −1.27 |
| NQ → basket, L15, h30, \|z\| 2.5 | 1.38 | +0.0117 | 0.38 | 0.13 | −0.1240 | −2.16 | −1.03 |
| ES → ZT, L5, h5, \|z\| 2 | 6.91 | +0.0006 | 0.03 | 0.01 | −0.2596 | −3.73 | −2.12 |

The selected rule is the first row. Its gross development path is strong (daily +0.235 bp, t 9.09, Sharpe 2.99, about USD 706 a day) and its gross validation path is ordinary (+0.095 bp, t 1.37, Sharpe 0.70). The desk cost leaves +0.053 bp a day in development (about USD 159) and −0.097 bp a day in validation (about −USD 291). One tick plus USD 2.50 produces Sharpe −16.8 in development and −8.3 in validation. Development concentration: median day is 0, winsorised mean +0.072 bp, largest day 2017-03-15 at −8.98 bp, leave-one-out t from 1.94 to 2.26. Validation median −0.022 bp; the largest day, 2022-06-15 at +19.0 bp, is a win, and removing it makes the mean −0.116 bp. Across 920 trials the deflated Sharpe is about 10⁻²⁰⁹.

Three further development-positive cells fail the sample rule. They are "leader dominates" holds of 30 minutes: ES → UB, L = 1, |z| ≥ 2.5, 115 trades, Sharpe 0.30, validation −0.004 bp; the same rule on ZN, 115 trades, Sharpe 0.06; and ES → UB, L = 1, |z| ≥ 2, 364 trades (0.17 a day), Sharpe 0.004. I would not promote a cell with 115 trades.

Five exploratory cells are positive in validation, and each of them loses money in development. The largest is ES → UB, L = 5, h = 30, |z| ≥ 2, and only on minutes where the implied move exceeds the rates move: validation +0.033 bp a day, t 1.42, Sharpe 0.58, against a development mean of −0.001 bp. The other four are a few thousandths of a basis point a day. None is a confirmation of a development winner.

I would leave the holdout unspent. A redesign that still uses this minute-level gap, another leader, a basket, a strength weight, or the opposite sign is the search above, and it failed its own validation. A different question, pre-registered on its own, would have to leave this mechanism: the minute catch-up is already priced, and what remains is a short-horizon reversal that does not survive the desk's ZN cost. The 15-minute family cells and the ZT 15-minute cell are the least hostile corner, and they still fail the second window and the deflated-Sharpe bar.

## (g) Plain language

We asked whether Treasury futures spend a few minutes catching up with a move that equity, oil, gold or currency futures have already made. On the ten-year contract, led by the S&P future, they do not catch up by enough to pay the desk's real execution cost. Before costs there is a small tendency for a sharp five-minute move in the ten-year to fade, and the equity future adds almost nothing once that fade is accounted for. After costs the strategy loses about USD 700 a day in the design years and about USD 1,100 a day in the later years, on a USD 3,000 risk budget, with a very stable loss across years and across the 2015 data-vendor break. Trying hundreds of other leaders, bonds, horizons and filters does not produce a rule that makes money both before 2019 and after. The closest design-sample rule, a 15-minute fade in the two-year contract, earns about USD 160 a day before 2019 and loses about USD 290 a day after, and a one-tick cost destroys it. This signal should be rejected and should not be shown the holdout.
