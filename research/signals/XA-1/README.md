# XA-1 · Cross-asset moves leading Treasury futures: pre-registration

Written by Claude on 2026-12-01, before any cross-asset or rates return of the data below was
computed for this question. Changes after this point go under "Amendments" with a date and a reason.

Category: Cross-asset › Lead-lag.

```
name / family / version: XA-1 / crossasset.lead_lag_catchup / v1
lineage:        catalog cross-asset ideas (equity, oil, FX leading rates); evidence: Dobrev and
                Schaumburg (Fed IFDP, 2015 and later): S&P 500 e-mini futures lead cash Treasuries by
                milliseconds across the Chicago-New Jersey corridor, little lag beyond; Hu, Jin and
                Pan (2025, unverified citation from the Gemini report): the stock-bond correlation
                turned from negative to positive after 2021; Kurov, Sancetta, Strasser and Wolfe
                (2019): Treasury futures drift before some releases. Minute-level lead-lag between
                equity and Treasury futures is expected to be small; the test asks whether any of it
                survives the desk's cost.
mechanism:      News reaches the deepest market first (equity index futures, oil, the yen); rates
                futures catch up through slower, larger orders. A gap between the rates move and the
                move implied by the recent stock-bond relationship closes over the next minutes.
question:       Does the gap between a Treasury future's last-minutes move and the move implied by
                equity (or oil, gold, FX) futures predict the Treasury future's next minutes, enough
                to pay the desk's execution cost?
target:         H1: ZN led by ES. P&L in yield bp per trade and USD at USD 3k DV01 per order.
inputs+latency: 1-minute trade bars (known at the bar's end); a decision at minute end t trades the
                rates future at the open of the bar starting at t.
universe/time:  trading days 2010-06-07 .. 2022-12-31.
landing shape:  book A (minutes), several trades a day.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York; data from the study extract (`ustalpha.studies.xa1`).

1. **Rates side** as in SEAS-1, OFI-1 and CRV-1: regular sessions trading to 15:00; the front, or the
   second from the front's first notice day; leg return in yield bp per unit long = price bps /
   duration; entry at the open of the minute starting at t, exit at the open of the minute starting
   at t + h (else the last close before it).
2. **Leader**: the previous day's most traded outright of ES (H1), NQ, CL, GC, 6E or 6J; its return
   r_X,L(t) = last close of minute t−1 over the last close of minute t−L−1, minus 1, in bps.
3. **Implied move**: β(t) × r_X,L(t), where β is the slope of the target's L-minute yield-bp return
   on the leader's L-minute return at the non-overlapping L-minute decision clocks of the previous 20
   trading days (OLS with intercept; at least 10 days). β is negative when stocks and bond prices
   move against each other (most of 2010-2020) and positive when they move together.
4. **Gap**: g(t) = β(t) r_X,L(t) − r_target,L(t) in yield bp; z(t) = g(t) divided by the standard
   deviation of g at the decision clocks of the previous 20 trading days.
5. **Decision clocks**: every minute end from 08:35 to 14:55, skipping 13:59-14:30 on FOMC statement
   days; one position at a time.
6. **H1 trade**: ZN, leader ES, L = 5, h = 5: when |z| ≥ 2, take position sign(g) (the rates future
   catches up with the implied move).
7. **Costs (decision)**: the desk's all-in cost for two orders of USD 3k DV01 on the rates future (the
   leader is not traded). **Stress**: one tick + USD 2.50 per round trip.
8. **Daily series**: the sum of a day's net trade P&L; statistics on it.

## 2. Windows (`configs/holdouts.toml`, `[xa1]`)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | all design work |
| validation | 2019-01-01 .. 2022-12-31 | confirm (includes the 2021-2022 change of the stock-bond relationship) |
| holdout | 2023-01-01 .. 2026-11-20 | run once, by Claude |

No cross-asset statistic of 2023-2026 was ever computed; the SEAS-1 holdout read rates returns of
that period in a few fixed windows for a different question.

## 3. Statistics

As in OFI-1: trades, trades a day, net per trade, daily net (bp and USD at USD 3k DV01), Newey-West
t on the daily series, hit rate, annualised Sharpe, gross, the stress; concentration lines; by year.
**Placebo**: the H1 rule with the leader's move of a random earlier day (1-20 back) at the same clock.
**Contrast**: the same rule with β fixed at zero (pure reversal of the target's own move), so the
leader's contribution is visible.

## 4. Secondary family (development; every variant counted; Holm, deflated Sharpe)

Leaders (ES, NQ, CL, GC, 6E, 6J: 6) × targets (ZF, ZN, UB: 3) × L (1, 5, 15) × h (1, 5, 15) × |z|
(1.5, 2.5) = 324 cells. Conditioners on H1 (two-sided): the sign of β (stocks and bonds moving
together or apart), 08:30 release days, FOMC days, time of day (08:35-10:30, 10:30-13:30,
13:30-14:55), the leader's trailing 20-day volatility above its median. 330 tests. **Desk view** for
every cell positive in development and validation.

## 5. Expectations written down now

Equity and Treasury futures are among the most connected markets; at one minute most of the lead
should be gone. The gap partly measures the target's own overshoot, so the β = 0 contrast matters.
Most likely to survive: large gaps (|z| ≥ 2.5), L = 1, and fast-moving days. The desk round trip on
ZN (about 0.05 bp) sets the bar.

## 6. Power

H1 should fire a few times a day; over about 2,100 development days, a mean of 0.02 bp a day with a
daily standard deviation of 0.5 bp would give t ≈ 1.8.

## 7. Kill criteria (decisions at the desk cost, USD 3k DV01 per order)

1. **Development:** daily net ≤ 0 or NW t < 2.0 → reject.
2. **Validation:** daily net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`.

## Amendments

## Amendment 1 (2026-12-02): round 2

Round 1 (four studies and an independent audit, `review_r1.md`) rejects H1: the gross edge is real
(Claude: +0.026 bp a trade, t 5.5 in development) but smaller than the desk round trip, so every
window loses after costs (development −0.218 bp a day, t −5.87; validation −0.373, t −5.63). Round 2
asks whether a larger-gap, longer-hold or different-leader version earns more per trade than it
costs. Each researcher declares at most 20 variants in code before scoring, aimed at: larger gaps
(|z| 3-4), 15-30 minute holds, the leaders that cleared zero in development (6J, GC, 6E per Grok),
and the targets with the lowest cost per bp (ZF, UB). Pick: highest development desk-net t.
Holdout gate: development desk-net NW t ≥ 2.5 and validation desk net > 0; otherwise rejected.
Conventions C1-C5 of OFI-1's review apply (decision size USD 3k DV01 per order; results at other
sizes private).
