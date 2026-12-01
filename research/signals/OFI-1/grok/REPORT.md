# OFI-1 · Grok study

Trade-flow imbalance in Treasury futures. Decision at the desk cost, USD 3k DV01 per order.
H1 is rejected. It is not eligible for the holdout.

## (a) What was done

The study follows the pre-registration in `research/signals/OFI-1/README.md`.

A trading day is a regular ZN session (more than 300 one-minute bars) with a ZN bar at or
after 14:59 New York on that session date. The contract is the volume-roll front, or the
second contract when first notice is on or before the session. TN is used only from
2016-01-12. Imbalance over L minutes ending at t is signed volume over total volume.
A decision at minute-end t, from 08:35 to 14:55, uses only minutes that have ended by t
and enters on the open of the bar that starts at t. The exit is the open at t+h. One
position at a time, and the book is flat overnight. The threshold is the stated percentile
of the absolute signal at decision clocks on the previous 20 sessions in the same history
segment, and it needs 10 earlier sessions. Development and validation share that segment.
The calibration year is its own segment, so its threshold does not use 2022.
P&L is yield bp: 10,000 times the price change, divided by the entry price and by the
fixed duration. The daily series sums that day's trades and is zero when the day has none.
Statistics use that daily series. The stress is one tick plus USD 2.50 per contract, at
that bar's price and that day's tick. Desk-cost parameters are used in memory and are not
written down.

Windows, counted before the 10-session warmup: development 2,142 sessions
(2010-06-08 .. 2018-12-31), validation 1,000 (2019-2022), calibration 248
(2025-12-01 .. 2026-11-25 in this extract). Scored sessions are 2,132, 1,000 and 238.

Then, labelled exploratory, 430 further rules were ranked on development annual Sharpe
only, among rules with at least 250 trades. The winner's validation was reported after
the rank was fixed. Finally H1 and that winner were run on the calibration year with
true aggressor flow and, on the same days, with the tick rule.

A self-check corrupted every ZN bar and both flows from one decision minute onward.
The five-minute imbalance at that minute was unchanged. A window that included the
corrupted minute did change, so the check has power. The minute was 2010-11-29, clock
index 40, ZN, L = 5.

### Deviations

- Holm covers 336 family cells, 7 conditioners and H2: 344 tests. The pre-registration
  said 341. Price momentum and the placebo are reported beside the family and are not
  inside the Holm count. `n_variants_evaluated` is 344 + 2 + 430 = 776.
- The basket is the equal-weight mean of ZF, ZN, ZB and UB. TN is left out because it
  starts on 2016-01-12. Each basket leg is charged a USD 3k DV01 round trip, and the
  book's yield bp is the mean of the four legs.
- A DV01-neutral curve is long one future and short the other, each at USD 3k DV01.
  The yield-bp P&L is the difference, and the two round trips are added.
- Reversal cells, including H2, fire when the absolute past return is at or above its
  own percentile and take minus the sign of flow. They do not also require a large
  imbalance. H2 uses the 90th percentile. The family grid uses the 80th and the 95th.
- The past return is the open at t−L to the close of the bar that ends at t.
- A missing exit open uses the last close whose bar starts in [t, t+h), on the same
  contract. A trade with no entry open is dropped.
- A new entry is allowed at the exit clock. Positions do not cross the close.
- Sessions before 10 in-segment days have no threshold and are omitted from the daily
  mean. They are not scored as structural zeros.
- The first trading day in the extract is 2010-06-08.
- Gross yield bp is not stored. The desk round trip is not a field of `results.json`.
- `trials.csv` in this folder has one development row per evaluated rule. The
  repo-level trials log belongs to Claude.
- Realised-volatility "high" is known before the session: the prior 20-session
  standard deviation of the ZN 08:35-open to 15:00-open yield move, above the median
  of earlier values of that same series (at least 60). FOMC filters use scheduled
  statement dates. The clock window is 14:00-14:55. Release days are the 08:30 dates
  in the BLS calendar.

## (b) Results and kill verdicts

### H1

ZN, L = 5, h = 5, continuation, 80th percentile of |I_5|. Desk cost, USD 3k DV01.

| | development | validation |
|---|---:|---:|
| scored days | 2,132 | 1,000 |
| trades | 60,969 | 28,423 |
| trades / day | 28.60 | 28.42 |
| mean net / trade, yield bp | −0.0664 | −0.0628 |
| daily net, yield bp | −1.898 | −1.786 |
| USD / day at USD 3k DV01 | −5,695 | −5,357 |
| Newey-West t | −41.42 | −24.99 |
| hit rate | 34.5% | 33.8% |
| annual Sharpe | −15.45 | −14.17 |
| stress daily net, yield bp | −6.852 | −6.615 |
| stress t | −82.54 | −45.94 |
| stress annual Sharpe | −39.27 | −36.03 |

Concentration, development daily net: median −1.805 bp, 5% winsorised mean −1.889,
largest day +5.86 (mean without it −1.902), smallest day −10.08 (mean without it
−1.895). Leave-one-out t stays in [−41.96, −41.11]. Validation: median −1.793,
winsorised mean −1.801, largest day +7.71, smallest day −10.56, leave-one-out t in
[−25.82, −24.46].

Every calendar year is a loss. Development daily net runs from −2.18 bp (2011) to
−1.78 bp (2012 and 2018). Validation runs from −1.92 bp (2019) to −1.62 bp (2020).
2010 has 133 scored sessions. Dropping 17 degraded sessions leaves development at
−1.900 bp/day (t −41.37) and validation at −1.785 (t −24.94).

**Kill 1: reject.** Development daily net is below zero and the Newey-West t is below 2.
**Kill 2 would also reject:** validation daily net is below zero. H1 is not eligible
for the holdout. The deflated Sharpe of this negative result, against the 344
pre-registered statistics, is 0.

### H2

Reversal after a large five-minute move does not pay either. Development: 36,583
trades, 17.16 a day, daily net −0.580 bp, t −10.88, Sharpe −4.09, USD/day −1,739,
hit rate 42.0%. Validation: 17,082 trades, daily net −0.755 bp, t −8.00, Sharpe −4.49.
Stress Sharpes are −17.1 and −15.8. Holm p = 1. H2 does not decide the status. It
fails on its own numbers.

## (c) Comparison with the literature

The pre-registration names five papers. This run had no network, so those citations
were not re-fetched and no DOI or URL is added here.

Brandt and Kavajecz (Journal of Finance, 2004) show that Treasury order-flow imbalance
explains a large share of daily yield changes and that the price effect lasts.
Green (Journal of Finance, 2004) and Pasquariello and Vega (Journal of Financial
Economics, 2007) find that order flow carries more information around announcements
and when beliefs are dispersed. Cont, Kukanov and Stoikov (Journal of Financial
Econometrics, 2014) find that order-flow imbalance moves prices at once and roughly
linearly. Fleming, Mizrach and Nguyen (Journal of Financial Markets, 2018) document
BrokerTec flow and depth in the cash market.

Those papers are about contemporaneous impact. This test is about the next one to
thirty minutes, after the flow is already public, on futures, and after a round trip.
The regression in section (d) puts a small negative coefficient on I_5 once the past
return is included. That is the opposite of a continuation that would pay the desk.
The announcement and FOMC slices in the same section are losses or, for the thin FOMC
slice, too small to measure. The tick rule is only a partial stand-in for aggressor
flow: on the calibration year the one-minute imbalances correlate 0.65 (ZN, 93,052
minutes, 248 sessions). The pre-registration stated 0.58 for ZN. The two figures are
the same conclusion: the tick rule keeps a large share of the aggressor sign and
throws the rest away. On true flow, H1 still loses (the calibration table in section (f)).

The development standard deviation of the next five-minute ZN yield move is 0.42 bp.
The pre-registration expected about 0.25 bp. The wider move does not create a trade
that survives the cost: the conditional mean of H1 is negative.

## (d) Family, conditioners, placebo, flow beyond price

### Family

336 cells: six outright roots plus the four-leg basket, L in {1, 5, 15}, h in
{1, 5, 15, 30}, percentile in {80, 95}, continuation or reversal. One cell has a
positive development daily net. None is positive in both windows. No cell with a
positive development t has a Holm p below 0.05. The best continuation Sharpe in the
family is −1.30 (ZB, L = 15, h = 30, 95th percentile).

The one positive development cell is TN, reversal, L = 15, h = 30, 95th percentile
of the absolute past return. Development, 743 sessions from 2016: 1,905 trades,
2.56 a day, daily net +0.046 bp, t 0.81, Sharpe 0.45, USD/day +138, hit rate 48.2%.
The same cell on the one-tick stress is −0.263 bp/day (t −4.52). Validation: 2,725
trades, daily net −0.219 bp, t −2.69, Sharpe −1.38, USD/day −658. Holm p = 1.
There is no desk-view size table, because no cell is positive in both windows.

### Conditioners on H1

Two-sided tests. A very small p here belongs to a large negative t. It says the loss
is stable.

| slice | dev trades/day | dev bp/day | dev t | val bp/day | val t | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| 08:35–10:30 | 5.87 | −0.381 | −15.95 | −0.284 | −7.93 | ~0 |
| 10:30–13:30 | 14.43 | −0.979 | −32.17 | −0.944 | −19.93 | ~0 |
| 13:30–14:55 | 8.50 | −0.554 | −26.46 | −0.587 | −19.86 | ~0 |
| 08:30 release days | 5.25 | −0.373 | −14.58 | −0.354 | −9.70 | ~0 |
| scheduled FOMC, 14:00–14:55 | 0.04 | −0.004 | −1.02 | +0.003 | +0.43 | 1 |
| high trailing RV | 11.55 | −0.774 | −12.50 | −1.157 | −12.31 | ~0 |
| 14:50–14:55 | 0.68 | −0.036 | −6.34 | −0.045 | −5.27 | ~0 |

The FOMC slice is 77 development trades and 26 validation trades. Its mean is about
zero because the sample is thin, not because a different mechanism appears.

### Placebo and flow beyond price

The placebo keeps the real H1 threshold and replaces today's flow with the same clock
on one earlier session drawn from the previous 20 (seed 1). Development: daily net
−1.478 bp, t −32.00, Sharpe −10.77, 28.37 trades a day. Validation: −1.478 bp,
t −20.42, Sharpe −9.91. A random day's flow, traded this often, also loses. H1 loses
somewhat more (−1.90 versus −1.48 in development).

Price momentum uses sign of the past five-minute return with the same percentile rule.
Development −2.066 bp/day, t −31.11, Sharpe −12.11. Validation −2.094, t −19.78,
Sharpe −11.31. On the actual H1 entries, the daily gap between the flow sign and the
past-return sign is −0.008 bp (t −0.46) in development and +0.018 bp (t +0.60) in
validation. Flow does not beat the price path it partly repeats.

Clustered regression of the next five-minute yield bp on I_5 and the past five-minute
yield bp, every fifth clock: development coefficient on I_5 is −0.0058 (t −2.43) and
on the past return −0.026 (t −4.90), R² 0.00096 against 0.00092 for the return alone
(163,793 rows). Validation: I_5 −0.0067 (t −2.16), past return −0.020 (t −2.70),
R² 0.00064 against 0.00059 (76,699 rows). The flow term is a small reversal, and it
adds almost nothing to the fit.

## (e) Data problems

- 3,495 ZN sessions in the extract, 3,494 regular, 3,390 trading days, 3,389 of them
  with a bar at exactly 14:59. The first trading day is 2010-06-08 and the last in
  the extract is 2026-11-25. Sessions from 2023-01-01 through 2025-11-30 are absent.
- ZN held-contract panel: 1,822,570 rows, 32 second-contract days, no missing
  contract, no missing tick, no minute with a trade and no flow, no duplicate
  minute. The other roots were built with the same rule.
- Seventeen trading sessions are marked degraded. Removing them does not change H1.
- True aggressor flow exists only in the calibration year. Unsigned volume on that
  file is often missing; the imbalance uses buy plus sell.
- One-minute |I| is often 1, so for L = 1 the 80th and 95th percentiles sometimes
  select the same trades. Those family rows match each other in `trials.csv`.
- The tick rule tracks the price path. Its one-minute imbalance correlates 0.65
  with true aggressor imbalance on the calibration year, so a filter that requires
  the tick-rule sign to disagree with the past return is partly a filter on the
  price path itself. Section (f) shows what that filter does on true flow.

## (f) How far the signal can be pushed

The exploratory search, fixed before looking at validation, covered other lookbacks
(2, 3, 10, 30, 60), other horizons (2, 3, 10, 60), the 90th and 99th percentiles,
z-score cuts at 1, 1.5 and 2 with sign or clipped-z size, volume scaled by its
trailing median, agreement or disagreement with the past return, long-only and
short-only, the four clock blocks, release and non-release days, high realised
volatility, FOMC days, cross-contract flow into ZF, ZN, ZB and UB, six DV01-neutral
curves at two horizons and two percentiles in both directions, cooldown blocks of
15 and 30 minutes, raw-imbalance sizing, and a 60-session threshold window.
430 rules. The rank is the highest development annual Sharpe among rules with at
least 250 trades.

The winner is still a loss. UB, L = 1, h = 5, 80th percentile, continuation, and
only when the flow sign disagrees with the past return. Development: 464 trades,
0.22 a day, daily net −0.0038 bp, t −1.08, Sharpe −0.37, USD/day −11, hit rate
41.4%. The median day is zero. The one-tick stress is −0.019 bp/day (t −5.23).
Validation: 619 trades, 0.62 a day, daily net −0.0134 bp, t −1.26, Sharpe −0.52,
USD/day −40. Stress −0.047 bp/day (t −3.84). Deflated Sharpe against the 430
exploratory Sharpes is 0, and it stays 0 when the 336 family Sharpes are added
to the cross-section. The next eleven development Sharpes are all below −0.5.
The top of a search that never goes positive is the smallest loss, not an edge.

### Calibration year, true flow

Design only. This year was seen by the round-3 quick tests. It is not a holdout.
238 scored sessions.

| rule | flow | trades/day | bp/day | t | Sharpe | USD/day | hit |
|---|---|---:|---:|---:|---:|---:|---:|
| H1 | true | 26.39 | −1.733 | −14.05 | −14.63 | −5,198 | 32.8% |
| H1 | tick | 28.11 | −1.672 | −13.52 | −13.70 | −5,017 | 32.8% |
| exploratory best | true | 5.44 | −0.290 | −8.96 | −8.43 | −869 | 33.5% |
| exploratory best | tick | 0.22 | −0.011 | −1.35 | −1.38 | −33 | 32.7% |

True-flow H1 minus tick-rule H1, same days: −0.060 bp/day, t −0.43. True flow does
not repair the continuation. The exploratory rule minus its tick-rule twin:
−0.278 bp/day, t −8.06. On the tick rule the disagreement filter almost never
fires (52 trades). On true aggressor flow it fires 1,295 times and loses with a
t of −9. The filter was fitting a property of the tick rule.

I would not send H1 to the holdout. I would not declare an OFI-1F candidate from
this calibration year. A slower book, with few round trips and a rule written on
true flow before any new sample, is a different study. Nothing in these 776
variants shows that study where to start.

## (g) Plain language

The idea was to buy a Treasury future after a burst of buying and to sell it after
a burst of selling, and to hold that bet for five minutes. After the desk's real
execution cost, that rule loses about USD 5,700 a day on USD 3,000 of risk in the
2010-2018 sample, and about USD 5,400 a day in 2019-2022. It loses in every year.
A coin-flip version of the same trades also loses, because the rule trades nearly
thirty times a day and each round trip costs money, and the flow forecast itself
is a slight reversal rather than a continuation. Looking at other bonds, other
horizons, curves, and filters did not produce a rule that makes money. Seeing the
true buy and sell orders in the latest year, instead of a sign guessed from the
price ticks, does not help. The signal should be dropped.

## Reproduce

From the repo root, with the OFI-1 extract available to `ustalpha.studies.ofi1`:

```
.venv/bin/python research/signals/OFI-1/grok/study.py
```

The script rewrites `results.json` and `trials.csv` in this folder. It does not
write desk-cost parameters or raw prices.
