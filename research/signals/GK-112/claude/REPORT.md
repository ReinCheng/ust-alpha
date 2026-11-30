# GK-112 study: Claude

## Round 2 (after `../review_r1.md`)

Changes, all from the review's conventions: per-root exclusions (old TN contract before 2016-01-12,
the 2014-10-03 vendor gap); the 24-event scale restarts after the holdout gap (seen keeps 39 events,
all in 2026); causal half-tick floor when the trailing median is zero; costs use the tick valid on
each date (ZT's tick halved in 2019, so pre-2019 ZT costs double: 0.79 vs 0.48 bps round trip) and
each event's own price; headline means are per eligible event (flats count as zero), per-trade means
alongside; volatility tercile cut points fixed on development.

| window | events | trades | gross | net per event | net per trade | NW t | IC |
|---|---|---|---|---|---|---|---|
| development | 465 | 420 | -3.22 | **-5.43** | -6.02 | **-3.86** | -0.098 |
| validation | 207 | 190 | -0.68 | -3.09 | -3.37 | -1.03 | -0.034 |
| seen (2026 only) | 39 | 36 | +10.18 | +6.95 | +7.53 | +0.75 | +0.21 |

Verdict unchanged: **reject**. Kill criterion 4 is not applicable (no positive baseline).

**Part B, continuation.** 36 variants searched on development only (roots ZF ZN ZB UB x horizons
2/3/5 min x {continuous +z1, +sign when |z1| >= 1, >= 2}, 1 s delay). The first-minute direction
does continue in gross terms (+0.3 to +3.3 bps), but no variant clears one tick plus fees: the best
development cell is UB, 3 min, |z1| >= 2: +0.22 bps net per event (t 0.50; validation +0.58, t 0.59);
31 of 36 cells are negative net in development. **My proposal: do not pre-register a stand-alone
continuation trade.** If the merged proposal (GK-112C) is run, it should be UB/ZB only, big moves only
(|z1| >= 2), 3-5 minutes, and it needs a passive or better execution model than crossing a full
spread; at a one-tick round trip it is not tradable on this evidence.

---

Script: `study.py` (reads only the study extract; holdout absent), results `results.json`, per-event
table `events_zn.csv` (returns, scale, signal and cost; trade-price columns are kept only in the local study folder), figures `path_zn.png`, `cum_net_zn.png` (`figures.py`).

## (a) What I did

Exactly the pre-registered pipeline (`../README.md` section 1), from front-contract 1-second bars:
P_- = last trade in [08:25, 08:30); P_1 = last trade in [08:30, 08:31); r_1 in price bps;
z_1 = r_1 / median |r_1| of the previous 24 events (past only), clipped to ±5; s = -z_1; entry = first
trade at or after 08:31:01; exit = last trade before 08:31:01 + 30 min; cost per unit of |s| = one
full quoted spread (median of the front contract at 08:31-09:01 on release days, 2025-11-28 on:
**1 tick for every root**) + USD 2.50 fees. Excluded: degraded days, the exchange-incident blacklist,
roll sessions, mornings with no trade in [08:25, 08:30). Causal self-check (bars after 08:31:00
multiplied by 1.5; the signal inputs are unchanged): passed.

Deviations: none in the primary spec. The volatility tercile uses the event's own trailing scale
(sigma, past 24 events) ranked against its expanding history, so the split is causal.

## (b) Primary result (ZN, s = -z_1, h = 30 min, 1 s delay)

| window | events | gross bps | net bps | NW t | hit | IC (Spearman) | slope fwd on r_1 |
|---|---|---|---|---|---|---|---|
| development 2010-2019 | 420 | -3.57 | **-6.02** | **-3.85** | 39% | -0.10 | +0.07 |
| validation 2020-2023 | 190 | -0.74 | -3.37 | -1.03 | 41% | -0.03 | +0.01 |
| seen 2025-08..2026-11 | 58 | +4.77 | +1.96 | +0.29 | 47% | +0.16 | -0.04 |

Kill criteria: (1) **triggered**: development mean net < 0 with t = -3.85. (2) triggered: the
validation sign is also negative. (3) not triggered: the non-release placebo has no gross effect.
(4) not applicable: no positive effect to decay. **Verdict: reject GK-112 (first-minute reversal).**

## (c) Robustness, placebos, decay, multiple testing

- All six roots and every release type have negative gross P&L for the reversal in development
  (ZT -0.95 ... UB -6.6 bps); the sign is the same in validation, smaller. The effect is stronger
  before 2015-11-20 (gross -5.0 bps) than after (-1.3 bps).
- Placebo, 08:30 on 1,976 non-release weekdays: gross +0.10 bps (nothing). Release days at a random
  minute 09:30-11:00: gross +0.96 bps, t -1.7 net (nothing).
- Delay 1 s / 5 s / 60 s: gross -3.6 / -3.4 / -2.4 bps: the continuation is front-loaded.
- Secondary family: 216 variants (6 roots x 3 horizons x 4 forms x 3 delays, development). None
  has a positive mean net; the best has t = -0.09; deflated Sharpe 0.002.

## (d) Data issues

- Spreads are 1 tick at the median for all roots in the 2025-26 quote sample; applying that to
  2010-2019 is optimistic for the wider-spread early years, which only makes the rejection stronger.
- Event count: 420 of ~570 ZN development mornings survive (24 burn-in, roll sessions, degraded
  days). No duplicate or backward timestamps in the windows used.
- The round-3 quick test (44 events in the seen sample) suggested reversal; the seen sample still
  shows a small, insignificant reversal (+1.96 net, t 0.3). It was noise relative to 16 years.

## (e) What I would change

The price path (figure) shows the move after the first minute is small on average and, if anything,
continues for 1-3 minutes, then goes flat. A **continuation** variant is a new hypothesis found by
looking at this data, so it cannot be validated on the development or validation windows. If pursued
it needs its own pre-registration with the untouched holdout (2024-01..2025-07) and data after
2026-11-20 as the only confirmation; given the post-2015 decay (gross -1.3 bps for reversal, i.e.
+1.3 for continuation, against a 1.4 bps round-trip cost), it is unlikely to survive costs.

## (f) Plain-language explanation

At 08:30 New York time the US government publishes inflation and jobs data. Treasury futures jump in
the first minute. The signal measured that jump (last trade before 08:30 to last trade in the first
minute), divided it by the typical size of such jumps on the previous 24 release mornings, and bet
on the opposite direction for 30 minutes, starting one second after the first minute closed. Over
2010-2023 the bet lost money after costs: on average the market did not take back its first-minute
move; it kept it, and sometimes extended it for a minute or two.
