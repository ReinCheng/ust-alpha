# L0 batch 14: passive and faster execution of R05 and ZN's 5-minute reversal (Claude)

Run `claude-r0-20261207`. The pre-registration `research/signals/L0/batch_2026-12-07_b14_passive.md`
binds. Code is `screen_b14.py` (its sha256 is in `results.json` and every trials row). Units are yield
bp per trade or per day at USD 3k DV01 per order (`desk-v1`), ZN duration 6.3, tick 1/64. Newey-West
lag 5. Nothing dated 2023-01-01 or later was read: every reader filters at read time and asserts it.
Screened by a Claude (Opus) agent; report saved by Claude from the agent's final message.

## Decision

| card | decided on | result | one-sided p of deciding t | Holm p (2 H1s) |
|---|---|---|---|---|
| P1 R05-PAS | validation 2019-2022, E1 | **fail** (all 4 rules fail) | 0.986 (t −2.20) | 1.00 |
| P2 REV5-PAS | development, E1 | **fail** (all 5 rules fail); validation not read | 1.00 (t −19.29) | 1.00 |

No secondary passes Holm inside its card: every Holm p is 1.00 in the decision sample. Neither card
goes to a second screen or the holdout.

## Data and skipped sessions

**P1 inputs:**
- One-minute bars are the `l0b7` extract for development (2,674,092 ZN bars).
- For 2019-2022 the bars were built the same way, from `norm/v1/ohlcv-1m` and
  `ref/v1/rolls_volume.parquet` (1,339,504 bars). They are cached locally, outside the repo.
- `rolls_volume` matches the `l0b7` rolls on all 2,203 development sessions.
- The FOMC and coupon-auction calendars come from `configs/calendars`; they equal the `l0b7`
  calendars in development.
- One TA-engine run covers 2010-2022, so CCI carries across 2018/2019 inside a contract. The engine
  is causal, so development is unchanged.

**P2 inputs:** the XA-1 extract (its trading days and front-or-second contract) and the scheduled
FOMC days in `configs`.

**Fills:** `norm/v1/ohlcv-1s` ZN, 07:00-15:30 New York, the signal's own contract each session. The
one-second limit equals the one-minute close at the decision in 100% of orders (P1 1,738 + 837, P2
14,447).

**Skipped sessions** apply to every policy of a card:

| card | sample | sessions | used | no one-second bars | no trade before decision | no trade after |
|---|---|---|---|---|---|---|
| P1 | development | 2,202 | 2,174 | 0 | 0 | 28 |
| P1 | validation | 1,034 | 1,018 | 0 | 0 | 16 |
| P2 | development | 2,142 | 2,142 | 0 | 0 | 0 |

All 44 P1 skips are early-close holiday sessions. On these the engine forces the exit at the last bar
(12:00-13:15), and no one-second trade follows it, so E1 and E2 cannot fill.

## E0 reconciliation

**R05 against wave 1** (development, before any skip): 1,767 trades, gross +0.1506, net +0.0963, daily
t 1.597, over 2,202 eligible sessions. This matches wave 1 exactly. On the common sessions R05 has
1,738 trades, gross +0.164, net +0.110, t 1.80. The 29 dropped trades averaged −0.65 bp net.

**ZN reversal against XA-1:**
- XA-1's own fill (open of the next minute) with its every-minute sd gives 16,356 trades, gross
  +0.0235. XA-1's published contrast is 16,273 trades, gross about +0.023.
- The gap comes from XA-1's β=0 gap, which is NaN wherever an ES minute is missing.
- This card's pre-registered non-overlapping sd gives 14,447 trades, gross +0.0214.

## P1 R05-PAS (ZN 60-minute CCI fade, all hours)

### Development (spent; reported beside the decision)

| policy | trades/day | passive share entry / exit | mean secs to fill entry (passive only) | gross | paid per round trip (× E0) | net/trade | daily net (t) | stress A net (daily t) | stress B net |
|---|---|---|---|---|---|---|---|---|---|
| E0 | 0.80 | 0 / 0 | – | +0.164 | 0.054 (1.00) | +0.110 | +0.088 (1.80) | −0.063 (−1.04) | −0.291 |
| **E1** | 0.80 | 0.54 / 0.53 | 19.1 (5.8) | +0.062 | 0.042 (0.77) | +0.020 | +0.016 (0.33) | −0.166 (−2.73) | −0.271 |
| E2 | 0.80 | 0 / 0 | 1.8 | +0.184 | 0.054 (1.00) | +0.130 | +0.104 (2.10) | −0.043 (−0.70) | −0.271 |
| S1 E1 T10 | 0.80 | 0.41 / 0.41 | 9.5 (1.9) | +0.087 | 0.045 (0.83) | +0.042 | +0.034 (0.69) | −0.141 (−2.31) | −0.275 |
| S2 E1 T60 | 0.80 | 0.63 / 0.62 | 30.9 (11.1) | +0.045 | 0.040 (0.74) | +0.005 | +0.004 (0.08) | −0.183 (−3.01) | −0.268 |
| S3 rest on entry only | 0.80 | 0.54 / 0 | 19.1 | +0.118 | 0.048 (0.89) | +0.070 | +0.056 (1.15) | −0.109 (−1.80) | −0.276 |
| S4 E1, quiet variant | 1.23 | 0.55 / 0.53 | 18.9 | −0.016 | 0.042 | −0.058 | −0.072 (−2.13) | −0.244 | −0.348 |

### Validation 2019-2022 (decides)

| policy | trades/day | passive share entry / exit | mean secs to fill entry (passive only) | gross | paid per round trip (× E0) | net/trade | daily net (t) | stress A net (daily t) | stress B net |
|---|---|---|---|---|---|---|---|---|---|
| E0 | 0.82 | 0 / 0 | – | −0.051 | 0.054 (1.00) | −0.105 | −0.086 (−1.13) | −0.275 (−2.96) | −0.499 |
| **E1** | 0.82 | 0.52 / 0.53 | 19.8 (6.3) | −0.164 | 0.042 (0.78) | −0.206 | −0.169 (−2.20) | −0.388 (−4.14) | −0.495 |
| E2 | 0.82 | 0 / 0 | 1.3 | −0.044 | 0.054 (1.00) | −0.099 | −0.081 (−1.06) | −0.269 (−2.87) | −0.493 |
| S1 T10 | 0.82 | 0.39 / 0.37 | 9.2 | −0.135 | 0.045 | −0.180 | −0.148 (−1.93) | −0.359 | −0.497 |
| S2 T60 | 0.82 | 0.62 / 0.63 | 31.9 | −0.178 | 0.040 | −0.218 | −0.179 (−2.33) | −0.402 | −0.487 |
| S3 entry only | 0.82 | 0.52 / 0 | 19.8 | −0.112 | 0.048 | −0.160 | −0.132 (−1.71) | −0.336 | −0.502 |
| S4 quiet | 1.32 | 0.52 / 0.53 | 19.8 | −0.127 | 0.042 | −0.169 | −0.222 (−4.33) | −0.351 | −0.457 |

### By year and sub-period (mean daily net, bp)

| policy | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| E0 | −0.098 | +0.250 | −0.120 | +0.323 | −0.038 | +0.080 | +0.265 | +0.059 | −0.006 | −0.196 | +0.061 | −0.128 | −0.083 |
| E1 | −0.123 | +0.170 | −0.190 | +0.222 | −0.097 | +0.026 | +0.181 | −0.027 | −0.075 | −0.274 | −0.015 | −0.220 | −0.171 |
| E2 | −0.033 | +0.256 | −0.136 | +0.341 | +0.011 | +0.128 | +0.252 | +0.054 | +0.007 | −0.192 | +0.056 | −0.118 | −0.074 |

| policy | dev 2010-12 | dev 2013-15 | dev 2016-18 | val 2019-20 | val 2021-22 |
|---|---|---|---|---|---|
| E0 | +0.028 | +0.121 | +0.106 | −0.066 | −0.106 |
| E1 | −0.035 | +0.050 | +0.027 | −0.143 | −0.195 |
| E2 | +0.039 | +0.159 | +0.104 | −0.067 | −0.096 |

### Long and short (net per trade, per-trade t)

| policy | development long | development short | validation long | validation short |
|---|---|---|---|---|
| E0 | +0.177 (2.09) | +0.040 (0.45) | −0.198 (−1.68) | −0.009 (−0.07) |
| E1 | +0.070 (0.85) | −0.033 (−0.38) | −0.318 (−2.64) | −0.091 (−0.65) |
| E2 | +0.192 (2.20) | +0.064 (0.72) | −0.201 (−1.68) | +0.006 (0.04) |

### Concentration (PROCESS 2c)

| policy (development) | best day, share of net | lowest leave-one-year-out t | net without best 1% of trades (18) |
|---|---|---|---|
| E0 | 10% | 1.12 | +0.020, t 0.37 |
| E1 | 53% | – | −0.072, t −1.31 |
| E2 | – | 1.43 | +0.031, t 0.57 |

Validation E1 is negative in every leave-one-year-out cut (t −1.43 to −2.47). The development edge
sits in a few large trades and in longs.

### Decision rules (validation, E1)

| rule | value | result |
|---|---|---|
| daily net NW t ≥ 2.0 | t −2.20 | fail |
| positive in ≥ 3 of 4 years | 0 of 4 | fail |
| gross ≥ 3× paid round trip | gross −0.164 vs paid 0.042 (−3.9×) | fail |
| holds at stress | daily mean at stress A −0.319 (B −0.407) | fail |

R05 also loses under E0 and E2 in validation (gross −0.05). The wave-1 development edge does not carry
out of sample under any execution policy.

## P2 REV5-PAS (ZN 5-minute fade, |z| ≥ 2, hold 5 minutes): development

| policy | trades/day | passive share entry / exit | mean secs to fill entry (passive only) | gross | paid per round trip (× E0) | net/trade | daily net (t) | stress A net (daily t) | stress B net |
|---|---|---|---|---|---|---|---|---|---|
| E0 (one-minute delay) | 6.74 | 0 / 0 | – | +0.007 | 0.054 (1.00) | −0.047 | −0.320 (−8.84) | −0.221 (−25.8) | −0.449 |
| **E1** | 6.74 | 0.44 / 0.54 | 21.9 (7.9) | −0.088 | 0.043 (0.79) | −0.131 | −0.882 (−19.29) | −0.316 (−28.0) | −0.432 |
| E2 | 6.74 | 0 / 0 | 1.8 | +0.021 | 0.054 (1.00) | −0.033 | −0.222 (−6.22) | −0.207 (−24.3) | −0.435 |
| S1 T10 | 6.74 | 0.30 / 0.36 | 9.7 (2.9) | −0.049 | 0.047 | −0.096 | −0.647 (−15.7) | −0.277 | −0.431 |
| S2 T60 | 6.74 | 0.54 / 0.64 | 36.6 (13.9) | −0.109 | 0.041 | −0.150 | −1.008 (−20.9) | −0.337 | −0.430 |
| S3 entry only | 6.74 | 0.44 / 0 | 21.9 | −0.031 | 0.049 | −0.080 | −0.542 (−14.1) | −0.259 | −0.437 |
| S4 08:35-11:00 clocks | 4.02 | 0.46 / 0.56 | 21.2 | −0.093 | 0.043 | −0.135 | −0.543 (−17.5) | −0.320 | −0.432 |

**By year:** E1 is negative in all 9 years (−0.67 to −1.14 bp a day). E2 and E0 are positive only in
2010 (+0.116 and +0.031).

| policy | 2010-12 | 2013-15 | 2016-18 |
|---|---|---|---|
| E1 | −0.952 | −0.767 | −0.936 |
| E2 | −0.165 | −0.170 | −0.323 |

**Long and short (E1):** long −0.128 (t −18.1), short −0.133 (t −18.4). Under E2: long −0.028, short
−0.038.

**Concentration:** the losses are spread evenly. For E1 the best day is about 0.5% of the negative
total, and every leave-one-year-out t is −17 or below.

**Rules (development, E1):**

| rule | value | result |
|---|---|---|
| daily net t ≥ 2.0 | −19.3 | fail |
| ≥ 2 of 3 sub-periods positive | 0 of 3 | fail |
| 2016-18 positive | −0.936 | fail |
| gross ≥ 3× paid | gross −0.088 | fail |
| validation MDE ≤ development mean | 0.121 vs −0.882 | fail |

Validation 2019-2022 was **not read**: the pre-registered gate stops after a development fail.

## Adverse selection: passively filled trades against the same trades under E2

**P1 development, E1:**
- Trades with a passive entry (938): gross +0.119 under E1 against +0.241 under E2, a difference of
  −0.121.
- Trades with a passive exit (924): a difference of −0.146.
- Trades whose entry did not fill passively earned +0.118 gross under E2.
- Entry markouts of passive fills: −0.116 bp at 10 s, −0.110 at 60 s, −0.075 at 300 s. Crossed
  entries: +0.005, +0.023, +0.029.
- Validation looks the same: a passive-entry difference of −0.107, and passive markouts of −0.116,
  −0.117 and −0.097.

**P2 development, E1:**
- Trades with a passive entry (6,388): gross −0.132 under E1 against −0.049 under E2, a difference of
  −0.083.
- Trades with a passive exit (7,762): a difference of −0.106.
- Under E2, trades whose entry filled passively earned −0.049, while trades whose entry did not fill
  earned +0.077. Passive fills select the losers.
- Passive entry markouts: −0.102, −0.087, −0.069. Crossed entries: about 0.

**Why passive loses here:** the fill rule fills only after a trade one tick through the limit. One ZN
tick is about 0.2 bp of yield. The fee is about 0.016 bp per order against about 0.027 bp for
`desk-v1`, so the saving is only about 0.011 bp per leg. That cannot pay for being filled after an
adverse move of about half a tick.

**Decision paths (fig1):** P1 has no sharp move after the decision. For P2, the last-trade price
moves in the trade's favour from the decision-second price: +0.018 bp by 2 s and +0.042 by 30 s
(partly bid-ask bounce). This is why E2 beats E0 (gross +0.021 against +0.007). Even E2 earns only
0.39× the round trip.

## Causality

Every one-second bar after each fill second was corrupted and the orders re-filled. No fill changed,
across 1,684 P1 order-rest pairs (all entries in 2014 and 2020, all four rest times) and 576 P2 pairs
(every tenth 2014 entry).

Decisions use one-minute bars only, so corrupting the one-second bars cannot change them. The tests
also check:
- R05 targets are causal (`assert_causal`).
- P2's z ignores minutes at or after k, and later days.
- Known-answer fills: a touch at the limit does not fill, one tick through fills at the limit, and an
  unfilled order crosses at T.

## Deviations, ambiguities and how they were resolved

1. **Decision second:** the bar [τ−1 s, τ). The limit is its last trade, forward-filled. E2's "+1 s" is
   the open of the first one-second bar starting at or after τ, with no added latency. Resting orders
   can fill on bars in [τ, τ+T).
2. **P2 E0** follows the pre-registration literally: a one-minute delay, filled at the close of the
   minute starting at τ. XA-1's own fill (open of the next minute) is reported as a reconciliation; it
   is nearly the same as E2.
3. **P2 sd** uses the pre-registered non-overlapping five-minute clocks (population sd, at least 10
   days and 51 values). XA-1's own code used every minute, which gives 16,356 development trades
   against 14,447 here.
4. **Stress, two readings.**
   - A decides: every order pays half a tick plus USD 1.25. That is `tick-v1` per round trip for
     crossings, and the fee plus half a tick for passive legs.
   - B is reported: an aggressive order pays a full tick plus USD 2.50.
   - Neither reading changes a verdict. `tick-v1` on ZN is about 0.23 bp per round trip, so even E0
     and E2 fail stress in development.
5. **P2 "net t"** is the daily-series NW t (lag 5), as for P1. The per-trade t is in `results.json`
   and also fails.
6. **The passive fill share is much higher than expected:** 39-64%, against the pre-registration's
   "below 21%".
   - Likely cause: when the last trade printed at the far touch, a "rest at the last trade" order
     would really be marketable, and the one-tick-through rule then needs only a trade at the near
     touch. One-second OHLC cannot tell these cases apart.
   - This biases E1 toward cost savings (the fee instead of the desk cost). E1 still loses, so the
     verdict is robust to it.
7. **Forced exits** (14:55, early closes, quiet-window starts) are exit orders whose decision time is
   the forced time. In the quiet variant such an order can rest up to T seconds into the blocked
   window.
8. **Back-to-back P2 trades:** when P2 exits and re-enters the same side at the same clock, two round
   trips are booked (the XA-1 convention).
9. **Holm** uses the one-sided normal p of each card's deciding daily t.
10. **Costs:** the E0 paid cost per round trip (0.054 bp) is the desk round trip at USD 3k DV01. No
    cost parameter is written.
11. **Concentration shares** of best day and best trade have no meaning when the total net is
    negative. They are reported as computed.

## Files

- `screen_b14.py`
- `test_screen_b14.py`
- `results.json` (aggregates only)
- `trials.jsonl` (359 rows; P2 validation rows absent by design)
- `fig1_decision_paths.png`
- `fig2_daily_net_by_year.png`

Rerun from the repo root (about 40 s):
`uv run --locked python research/signals/L0/claude/b14/screen_b14.py`, with `USTALPHA_DATA_DIR` set to
the local data tree.
