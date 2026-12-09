# OFI-1 · Trade-flow imbalance in Treasury futures: pre-registration

Written by Claude on 2026-12-01, before any return of the windows below was computed for this
question (the calibration year was examined by the round-3 quick tests; see section 2). Changes
after this point go under "Amendments" with a date and a reason.

Category: Order flow and microstructure › Trade flow.

```
name / family / version: OFI-1 / microstructure.trade_flow_imbalance / v1
lineage:        ideas GK-115, CX-056, GK-113, GK-114, CX-314, GM-311 (order flow); round-3 quick test
                of GK-115 on the 2025-08..2026-11 1-second panel (order-flow continuation that flips
                to reversal after large 5-minute moves, t -4.1; seen data, not evidence).
evidence:       Brandt and Kavajecz (JF 2004): Treasury order-flow imbalances explain up to 26% of
                daily yield changes on non-announcement days, with a lasting price effect. Green (JF
                2004) and Pasquariello and Vega (JFE 2007): order flow carries more information
                around announcements and when beliefs are dispersed. Cont, Kukanov and Stoikov (J.
                Financial Econometrics 2014): order-flow imbalance moves prices linearly and at once.
                Fleming, Mizrach and Nguyen (J. Financial Markets 2018): BrokerTec order flow and
                depth. These show impact; whether flow PREDICTS the next minutes' return is open.
mechanism:      Institutions split large orders over minutes, so signed flow is persistent and its
                price pressure continues (continuation); liquidity providers who absorbed a burst of
                one-sided flow are repaid as prices revert (reversal after large moves).
question:       Does the signed trade-flow imbalance of the last minutes predict the next minutes'
                return of Treasury futures enough to pay the desk's execution cost?
target:         H1: ZN. P&L in yield bp per trade and USD at USD 3k DV01 per order.
inputs+latency: 1-minute bars and signed volume per minute (known at the minute's end); a decision
                at minute end t trades at the open of the bar starting at t (the first trade after
                t) and exits at the open of the bar starting at t + h.
universe/time:  OFI-1L 2010-06-07 .. 2022-12-31 (tick-rule flow); OFI-1F 2025-12-01 .. 2026-11-27
                (true aggressor flow).
landing shape:  book A (minutes), many trades a day.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York. Data from the study extract (`ustalpha.studies.ofi1`).

1. **Trading day**: a regular session (more than 300 one-minute ZN bars) with a bar at or after 14:59
   on its own date (as in SEAS-1).
2. **Contract**: the session's front (`rolls_volume`), or its second if the front's first notice day
   is on or before the session. TN only from 2016-01-12 (the earlier TN is another product).
3. **Signed volume** in minute m: B_m − S_m. OFI-1L: the **tick rule on 1-second bars**
   (`tickflow_1m`; the sign of each second's price change, a zero change keeping the last sign).
   Against true aggressor flow in 2025-12..2026-11 its one-minute imbalance correlates 0.58 (ZN),
   0.49 (ZT, ZF), 0.48 (ZB), 0.45 (UB) and 0.37 (TN). OFI-1F: true aggressor flow (`flow_1m`).
4. **Imbalance** over the L minutes ending at t: I_L(t) = Σ (B − S) / Σ (B + S), in [−1, 1]; NaN if
   no volume.
5. **Threshold**: |I_L(t)| at or above the 80th percentile of |I_L| at the decision clocks of the
   previous 20 trading days (at least 10 days of history; causal).
6. **Decision clocks**: every minute end from 08:35 to 14:55 (the 08:30 data minute and the minutes
   after the 15:00 settlement are excluded). One position at a time: no new entry while a position
   is open.
7. **Prices**: entry at the open of the 1-minute bar starting at t; exit at the open of the bar
   starting at t + h (if missing, the close of the last bar before t + h); the trade is dropped if
   the entry bar is missing. Return in yield bp = price bps / duration (ZT 1.9, ZF 4.1, ZN 6.3,
   TN 8.4, ZB 13.5, UB 18.5).
8. **Costs (decision)**: the desk's realized all-in cost for two orders of USD 3k DV01
   (`desk_cost.toml`). **Stress**: one tick + USD 2.50 per contract round trip.
9. **Daily series**: the sum of a day's net trade P&L (zero on days without a trade). Statistics on
   the daily series; trade counts reported beside.

## 2. Windows (`configs/holdouts.toml`, `[ofi1]`)

| window | dates | flow | use |
|---|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | tick rule | all OFI-1L design |
| validation | 2019-01-01 .. 2022-12-31 | tick rule | confirm |
| **holdout (OFI-1L)** | 2023-01-01 .. 2025-07-31 | tick rule | run once, by Claude |
| buffer | 2025-08-01 .. 2025-11-30 | | unused (seen by the quick tests) |
| calibration (OFI-1F) | 2025-12-01 .. 2026-11-27 | true aggressor | design of the true-flow rule; seen by the quick tests |
| **forward holdout (OFI-1F)** | 2026-12-01 .. 2027-02-26 | true aggressor | data not yet recorded; run once |

The extract removes every session from 2023-01-01 to 2025-11-30. No order-flow statistic of
2023-01..2025-07 was ever computed; the SEAS-1 holdout read 14:30-15:00 prices of those days for a
different question.

## 3. H1 (decides OFI-1L's status)

ZN, L = 5, h = 5, **continuation**: when |I_5(t)| passes the threshold, take position sign(I_5(t))
from the open of the bar starting at t to the open of the bar starting at t + 5 minutes.

**H2 (reversal after large moves, from GK-115)**: ZN, L = 5, h = 5; when the 5-minute return to t is
in the top decile of its previous-20-day distribution at decision clocks (absolute value), take
position −sign(I_5(t)). Reported with its own Holm adjustment; it does not decide the status.

## 4. Statistics

Per window: trades, trades a day, mean net per trade (yield bp), daily net (yield bp and USD at
USD 3k DV01), Newey-West t on the daily series (lag floor(4(T/100)^(2/9))), hit rate, annualised
Sharpe (√252), gross, the one-tick stress; concentration lines (median day, 5% winsorised mean,
largest day and the mean without it, leave-one-out t range); by year.

**Flow beyond price.** Tick-rule flow is partly a function of the price path. Reported beside H1: the
same rule using sign(5-minute return) instead of sign(I_5) (price momentum), and a regression of the
next 5-minute return on I_5 and the past 5-minute return together. If the flow adds nothing beyond
the return, the finding is a price pattern, not an order-flow one.

**Placebo**: the H1 rule with the flow of a randomly shifted day (the same clock, a day drawn from
the previous 20) must earn nothing.

## 5. Secondary family (development; every variant counted; Holm, deflated Sharpe)

Contracts (ZT, ZF, ZN, TN, ZB, UB, equal-DV01 basket of the four from ZF to UB: 7) × L (1, 5, 15) ×
h (1, 5, 15, 30) × threshold (80th, 95th percentile) × direction (continuation; reversal after large
moves) = 336 cells. Conditioners on H1 (two-sided): time of day (08:35-10:30, 10:30-13:30,
13:30-14:55), scheduled 08:30 release days, FOMC statement days (14:00-14:55), trailing 20-day
realised volatility above its median, the last five minutes before the settlement (14:50-14:55
decisions). 341 tests.

**Desk view** for every cell that is positive in development and validation: the size that maximises
net USD P&L (`desk_cost.max_pnl_size`) and the Sharpe at USD 1k-20k DV01 per order.

## 6. Expectations written down now

At h = 5 the ZN round trip at the desk cost is about 0.05 bp of yield, while the standard deviation
of a 5-minute ZN return is about 0.25 bp: H1 needs a hit rate near 58% or a large conditional mean to
pay. The literature documents contemporaneous impact; predictability beyond a minute is likely weak,
and the tick rule halves the information. A positive result is most likely at longer h or with the
threshold at the 95th percentile, and in the calibration year with true flow.

## 7. Kill criteria (decisions at the desk cost, USD 3k DV01 per order)

1. **Development** (OFI-1L, H1): daily net ≤ 0 or NW t < 2.0 → reject.
2. **Validation**: daily net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`.
4. **OFI-1F** (true flow): a rule fixed in round 2 from the calibration year (at most 20 declared
   variants per researcher) is tested once on the forward holdout when 2026-12-01 .. 2027-02-26 has
   been recorded: daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5, else `watch`.

The one-tick stress and the placebo are reported beside every decision.

## Amendments

**2026-12-01, after round 1 (`review_r1.md`).** All four studies reject H1 (development NW t about
−41 at the desk cost; validation and the calibration year on true flow also lose). None of the
changes below moves an H1 number.

1. Conventions C1-C5 of `review_r1.md` apply to every study.
2. A follow-up design on tick-rule flow (OFI-1b), chosen in round 2 on development only from at most
   20 declared variants per researcher and merged by Claude, may use the OFI-1L holdout
   (2023-01..2025-07) once if, at the desk cost, its development daily net NW t is at least 2.5 and
   its validation daily net mean is positive. Holdout rule for OFI-1b: daily net ≤ 0 → reject;
   `validated` if NW t ≥ 1.5, else `watch`. The one-tick stress is reported beside it.
3. Kill 4 (OFI-1F) is unchanged: one rule per researcher fixed in round 2 from the calibration year,
   merged by Claude into one rule before 2026-12-01 data is read, tested once on the forward holdout.

**Amendment 2026-12-09 (EXEC-2, reported view only).** The OFI-1F forward holdout (2026-12-01 ..
2027-02-26) reports a clock-adjusted `desk-v2` net line beside its registered cost
(`research/signals/EXEC-2/FORWARD_DESKV2.md`). The holdout's rule, cost and verdict are unchanged.
