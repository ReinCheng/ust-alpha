# SEAS-1 · Intraday momentum into the 15:00 close: pre-registration

Written by Claude on 2026-12-01, before any return on the data below was computed for this
question. Changes after this point go under "Amendments" with a date and a reason.

Category: Calendar and flows › Intraday seasonality.

```
name / family / version: SEAS-1 / intraday.close_momentum / v1
lineage:        idea family "intraday momentum" (catalog: market intraday momentum); evidence:
                Baltussen, Da, Lammers and Martens, "Hedging demand and market intraday momentum",
                Journal of Financial Economics 142 (2021) 377-403. 60+ futures, 1974-2020; US
                Treasury futures TU, FV, TY, US, UB with trading hours 08:20-15:00 New York.
mechanism:      Hedgers who are short gamma (option market makers, leveraged-ETF rebalancers,
                portfolio insurers) must trade with the day's move, much of it into the close; late
                informed trading and infrequent rebalancing add to it. The return from the previous
                close to 30 minutes before today's close (r_ROD) predicts the last 30 minutes (r_LH).
                Government bond futures, pooled: slope 1.90 (t 5.97), out-of-sample R2 0.60%; the
                timing strategy sign(r_ROD) on a 1/N portfolio of 16 bond futures: 2.16% a year,
                volatility 1.33%, Sharpe 1.62, right on 55% of days, before costs. The effect reverts
                over the following days.
question:       Does intraday momentum into the 15:00 settlement pay in US Treasury futures in
                2010-2026, after the desk's execution cost, and how far can it be pushed?
target:         H1 (decides the status): ZN, position sign(r_ROD) from 14:30 to 15:00 every trading
                day. P&L in bp of yield (price bps / 6.3) and USD at USD 3k DV01 per order.
inputs+latency: 1-minute trade bars (known at the bar's end); the trade decision uses prices up to
                the bar that starts at 14:29.
universe/time:  trading days 2010-06 .. 2026-11 that trade to 15:00 New York.
landing shape:  book A/B (intraday, 30-60 minutes), one trade a day per contract.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times New York. Data from the study extract (`ustalpha.studies.seas1`).

1. **Trading day** t: a regular CME session with a bar starting at or after 14:59 on its own date
   (early closes, US holiday half sessions and Good Friday sessions are excluded). The previous
   close is the 15:00 price of the previous trading day.
2. **Price at a clock** = close of the last 1-minute bar starting strictly before the clock.
3. **Contract**: the front contract of session t (`rolls`; the entry session's second if the
   front's first notice day is on or before t). The previous close is taken in the same contract.
4. **Signals**: r_ROD = P(t, 14:30) / P(t−1, 15:00) − 1; r_ONFH = P(t, 08:50) / P(t−1, 15:00) − 1
   (the paper's first half hour after the 08:20 open).
5. **H1 trade**: at 14:30 take position sign(r_ROD) (long if positive, short if negative, flat if
   zero); exit at 15:00. Return in price bps, yield bp = price bps / 6.3.
6. **Costs (decision)**: the desk's realized all-in execution cost (`desk_cost.toml` in the extract;
   per order cost_bp = c1 + c2 × size, size in USD thousands of DV01) for two orders of USD 3k DV01
   (the owner's risk budget). **Stress**: one tick + USD 2.50 per round trip (the research cost of
   earlier studies). The desk cost applies: 14:30 and 15:00 are ordinary, liquid times (the 15:00
   settlement is the most liquid minute of the day).
7. **USD**: net yield bp × 3,000 per trade at USD 3k DV01.

## 2. Windows (`configs/holdouts.toml`, `[seas1]`)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | all design work (inside the paper's sample) |
| validation | 2019-01-01 .. 2022-12-31 | confirm; the paper's sample ends 2020-05 |
| holdout | 2023-01-01 .. 2026-11-20 | run once, by Claude, after publication |

The extract removes every bar from 2023-01-01 on. Earlier studies read some 15:00 prices of
2023-2026 (EOM-1 and FOMC-1 holdouts on month-end and FOMC-window days) and early quick tests the
2025-08..2026-11 1-second panel; no intraday-momentum statistic was computed.

## 3. Statistics

Per day: mean net (yield bp), Newey-West t (lag floor(4(T/100)^(2/9))), hit rate, annualised
Sharpe (√252), mean USD per day at USD 3k DV01, mean gross, the 1-tick stress. Concentration lines
(median, 5% winsorised mean, largest day and the mean without it, leave-one-out t range). By year.

**Placebo**: the same rule on a non-closing half hour (11:00-11:30, signal = previous close to
11:00): if it earns as much, the effect is generic intraday autocorrelation, not the close.

## 4. Power, written down now

The paper's pooled bond Sharpe of 1.62 is for 16 contracts; for one contract a gross annual Sharpe
near 1 would give development t ≈ 2.9 (about 2,100 days) and holdout t ≈ 2.0 (about 970 days).

## 5. Secondary family (development; every variant counted; Holm, deflated Sharpe)

Contract (ZT, ZF, ZN, TN, ZB, UB, equal-DV01 basket of ZF ZN ZB UB: 7) × predictor (r_ROD, r_ONFH,
both agree: 3) × target window (14:30-15:00, 14:00-15:00, 14:45-15:00: 3) × sizing (sign; sign ×
min(|z|, 2) with z = r_ROD over its trailing 60-day standard deviation: 2) = 126 cells.
Conditioners on H1 (two-sided contrasts): FOMC statement days; 08:30 payroll or CPI days; the
last three trading days of the month; |r_ROD| in the top tercile of its trailing year; trailing
20-day realised volatility above its trailing median. 131 tests.

Robustness (reported): the 1-tick stress for every headline; 2010-2014 / 2015-2018; Mondays and
Fridays; the MDP2 era split at 2015-11-19.

## 6. Expectations written down now

Development is inside the paper's sample and should show the effect if it exists in US Treasury
futures; per contract it will be weaker than the paper's 16-contract portfolio. At the research
cost (one tick, about 0.23 bp of yield per round trip on ZN) a 30-minute trade with an edge of a
fraction of a basis point likely loses; at the desk cost it may not. The holdout is after the
paper's publication.

## 7. Kill criteria (fixed now; decisions at the desk cost, USD 3k DV01 per order)

1. **Development:** mean net ≤ 0 or NW t < 2.0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`.
The 1-tick stress and the placebo are reported beside every decision.

## Amendments

**2026-12-01, after round 1 (`review_r1.md`).** Codex, Grok and Claude reject H1 (development t
0.42 at the desk cost). None of the changes below moves an H1 number.

1. Conventions C1-C4 of `review_r1.md` apply to every study.
2. A follow-up design (SEAS-1b), chosen in round 2 on development only from at most 20 declared
   variants per researcher and merged by Claude, may use the holdout once if, at the desk cost and
   USD 3k DV01 per order, its development net NW t is at least 2.5 and its validation net mean is
   positive. Holdout rule for SEAS-1b: mean net ≤ 0 → reject; `validated` if NW t ≥ 1.5, else
   `watch`. The one-tick stress is reported beside it.
