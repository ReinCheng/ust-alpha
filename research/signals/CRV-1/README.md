# CRV-1 · Intraday curve and butterfly mean reversion: pre-registration

Written by Claude on 2026-12-01, before any curve or butterfly return of the data below was computed
for this question. Changes after this point go under "Amendments" with a date and a reason.

Category: Curve and relative value › Curve and butterfly.

```
name / family / version: CRV-1 / rv.intraday_curve_reversion / v1
lineage:        catalog ideas CX-067 (curve entries need both legs to confirm), CX-103 (curve flow vs
                duration flow), GM-017; desk practice (DV01-neutral steepeners and flies faded after
                flow-driven moves). Evidence is weak: no peer-reviewed study of intraday Treasury
                futures curve reversion was found; the Gemini Deep Research report of 2026-12-01
                (unverified) lists naive intraday curve and butterfly reversion as a post-2010 dead
                end. This study tests it because it is uncorrelated with outright duration and can
                fire many times a day.
mechanism:      Large one-sided flows in one tenor (hedging, auctions, index and convexity flows)
                push a curve or fly away from its recent level; arbitrageurs restore it over minutes
                to hours, unless the move is driven by news about the path of policy.
question:       Does a large intraday move of a DV01-neutral curve or butterfly revert enough to pay
                the desk's execution cost on every leg?
target:         H1: 2s10s (ZT vs ZN). P&L in yield bp per trade and USD at USD 3k DV01 per leg.
inputs+latency: 1-minute trade bars (known at the bar's end); a decision at minute end t trades at
                the open of the bar starting at t.
universe/time:  trading days 2010-06 .. 2022-12 (TN from 2016-01-12).
landing shape:  book A/B (minutes to hours), several trades a day per structure.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York. Data: the SEAS-1 extract (`ustalpha.studies.crv1` reads it), 1-minute bars of
the front and second contract of ZT ZF ZN TN ZB UB, 07:00-16:00, 2010-06-07 .. 2022-12-31.

1. **Trading day, contract, prices**: as in SEAS-1 and OFI-1 (regular sessions trading to 15:00; the
   front, or the second from the front's first notice day; entry at the open of the minute after
   the decision, exit at the open of the exit minute, else the last close before it).
2. **Leg return** in yield bp per unit long: price bps / duration (ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4,
   ZB 13.5, UB 18.5).
3. **Structures** (DV01-neutral, USD 3k DV01 per leg; a positive value means the curve flattened, the
   long leg outperformed):
   - curves: x = r_long − r_short for 2s10s (ZT, ZN), 2s5s (ZT, ZF), 5s10s (ZF, ZN), 10s30s (ZN, ZB),
     5s30s (ZF, UB);
   - flies: x = 2 r_belly − r_short − r_long for 2s5s10s (ZT, ZF, ZN) and 5s10s30s (ZF, ZN, ZB), the
     belly at USD 6k DV01, each wing at USD 3k.
4. **Signal**: the structure's move over the L minutes ending at t, m_L(t) (sum of leg returns),
   divided by the standard deviation of m_L at the decision clocks of the previous 20 trading days
   (at least 10): z_L(t).
5. **Decision clocks**: every minute end from 08:35 to 14:55, excluding 08:29-08:35 and, on FOMC
   statement days, 13:59-14:30. One position per structure at a time.
6. **H1 trade**: 2s10s, L = 60; when |z_60| ≥ 2, take position −sign(z_60) in the structure (fade
   the move) for h = 60 minutes.
7. **Costs (decision)**: every leg pays the desk's all-in cost for two orders of its DV01 (the fly
   belly at USD 6k). **Stress**: one tick + USD 2.50 per contract round trip on every leg.
8. **Daily series**: the sum of a day's net trade P&L (zero without a trade); statistics on it.

## 2. Windows (`configs/holdouts.toml`, `[crv1]`)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | all design work |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | run once, by Claude, from the full data |

The extract has no bar from 2023-01-01 on. The SEAS-1 holdout run read 2023-2026 single-contract
returns in a few fixed windows (14:30-15:00, 14:55-15:00, 11:00-11:30); no curve or fly statistic of
that period was ever computed.

## 3. Statistics

Per window: trades, trades a day, net per trade (yield bp per USD 3k leg unit), daily net (bp and
USD), Newey-West t on the daily series, hit rate, annualised Sharpe, gross, the one-tick stress;
concentration lines; by year. **Placebo**: the H1 rule with the signal of a random earlier day (1-20
back) at the same clock.

## 4. Secondary family (development; every variant counted; Holm, deflated Sharpe)

Structures (7) × L (15, 60, 180 minutes) × h (15, 60 minutes, to 15:00) × threshold |z| (1.5, 2.5) ×
direction (fade; follow) = 252 cells. Conditioners on H1 (two-sided): auction days of the short or
long leg's tenor, 08:30 release days, FOMC days, the last trading days of the month, trailing 20-day
realised volatility of the structure above its median. 257 tests.

**Desk view** for every cell positive in development and validation: the max-P&L size per leg and the
Sharpe at USD 1k-10k DV01 per leg.

## 5. Expectations written down now

A DV01-neutral structure moves less than an outright, while it pays the cost on two or three legs:
a 2s10s round trip at USD 3k per leg costs about twice an outright ZN round trip. Reversion must be
strong and fast to pay. Most likely to survive: large z, longer L and h, flies (the most mean-reverting
structures), and days without macro news.

## 6. Power

H1 fires a few times a day; with about 2,100 development days a mean of 0.02 bp a day with a daily
standard deviation of 0.5 bp gives t ≈ 1.8: the test is informative only for edges of that size or
larger.

## 7. Kill criteria (decisions at the desk cost, USD 3k DV01 per leg)

1. **Development:** daily net ≤ 0 or NW t < 2.0 → reject.
2. **Validation:** daily net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`.

The one-tick stress and the placebo are reported beside every decision.

## Amendments

**2026-12-01, after round 1 (`review_r1.md`).** All four studies reject H1 (development t about
−2.5 at the desk cost). None of the changes below moves an H1 number.

1. Conventions C1-C4 of `review_r1.md` apply to every study.
2. A follow-up design (CRV-1b), chosen in round 2 on development only from at most 20 declared
   variants per researcher and merged by Claude, may use the holdout once if, at the desk cost (each
   leg at its own DV01), its development daily net NW t is at least 2.5 and its validation daily net
   mean is positive. Holdout rule for CRV-1b: daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`. The one-tick stress is reported beside it.
