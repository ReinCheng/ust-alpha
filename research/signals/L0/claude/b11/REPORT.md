# L0 batch 11 screen (Claude): I3 VOLREV-1, I4 GAMMA-2, I5 STIRLEAD-1

Cards I3-I5 of `research/signals/L0/batch_2026-12-07_intraday.md`. Code `screen_b11.py` (13 tests in
`test_screen_b11.py`), numbers `results.json`, records `trials.jsonl` (426 rows). Report text
written by the screening agent; filed by Claude at intake.

**Verdict: all three cards fail every part of the pass rule and stop at L0.** GAMMA-2 and STIRLEAD-1
carry small real gross edges, a quarter to two fifths of the round trip, and most of each happens
before the one-minute-delayed fill. VOLREV-1's sign is the opposite of the card's prior.

**Units and statistics.** Development sessions 2010-06-07..2018-12-31. Costs `desk-v1` at USD 3k DV01
per order. Bp = yield bp per USD 3k DV01 with the `ta/engine.py` duration proxies (ZT 1.9, which the
engine lacks). Net t = Newey-West (lag 5) on the daily net series, every eligible session counted,
zero on days without a trade.

## Implementation choices (fixed before reading results)

- Each session's front contract (`rolls.parquet`) on a grid of New York close-time minutes,
  forward-filled within the session. Decision at minute c fills at the close of c+1; exit at fill +
  hold, capped at 15:00 and the session's last bar. One position at a time per rule and root.
- Event windows: no entry with decision minute in [E, E+10) for I3 and I4, [E, E+3] for I5. Events:
  BLS 08:30 releases, coupon auction closes (13:00 plus the few 11:30 closes) and FOMC statements.
  The extract has no 10:00 calendar, so 10:00-10:10 is excluded every session in all three cards; the
  calendar holds only BLS 08:30 releases (no Census, BEA or claims).
- Stress: one tick plus USD 2.50 per contract per round trip; ticks read from the price grid (ZT and
  ZF 1/128, ZN 1/64, ZB and UB 1/32). ZT shows 1/128 throughout 2010-18 while `units.py` says 1/256
  (known library issue).
- Validation MDE: 2.0 x sd(net per trade) / sqrt(4 years x development trades per year).
- I4 gamma: Black-76 at each strike's `iv_ann` and `time_to_expiry_days`; dollar gamma = gamma x OI x
  USD 1,000 per point x F^2/100; calls and puts within 1 point of the underlying settlement in the two
  nearest monthly expiries expiring after 09:00. Chain = latest trade date with `available_at` <=
  09:00 New York and positive OI. In this extract `available_at` is trade date + 41 hours and Friday
  trade dates have no OI, so the chain is 2 days old Wednesday-Friday and 4-5 days old Monday-Tuesday
  (sessions by age: 2 days 1,250; 4 days 415; 5 days 430; other 108). Strikes without IV are 43% of
  near-money rows but 0.5% of their OI. G_t = raw / rolling 60-session median; causal terciles from the
  previous 250 sessions (full-sample terciles reported as a reading only).
- I4 base rule: at each minute close 09:00-14:30, fade a 5-minute move beyond 1.5 x the sd of 5-minute
  moves over the previous 20 sessions; hold 15 minutes.
- I5 inputs: reds = GE quarterlies 5-8 ranked by last trading day (checked by hand on sample dates);
  reds' 1-minute change = mean change of (100 - price) in bp; sd over the previous 20 sessions; beta =
  OLS slope over the previous 60 sessions of the target's 1-minute yield change on the reds' change.

## I3 VOLREV-1 (fade if relative volume < 0.8, follow if > 2.0, hold 30 minutes)

| | trades | gross bp/trade | net bp/trade | net NW t | gross / round trip |
|---|---|---|---|---|---|
| **H1 ZN** | 2,623 | -0.031 | -0.085 | **-4.05** | -0.57 |
| ZN fade leg | 621 | -0.073 | -0.127 | -3.53 | -1.34 |
| ZN follow leg | 2,002 | -0.018 | -0.072 | -2.88 | -0.33 |
| ZF | 2,473 | -0.022 | -0.062 | -3.21 | -0.55 |
| ZB | 2,448 | -0.033 | -0.063 | -3.20 | -1.12 |
| UB | 2,559 | -0.037 | -0.084 | -4.30 | -0.77 |

- Sub-periods, ZN H1 net per trade: -0.054 / -0.112 / -0.083 (2010-12 / 2013-15 / 2016-18); gross
  +0.001 / -0.058 / -0.028. Fails all five parts of the pass rule.
- Stress net -0.258; entry one minute later net -0.065 (t -3.07); every secondary negative.
- Diagnostic (exploratory, found by looking, not a test): the prior is reversed. Over all qualifying
  moves, low-volume moves continue a little (ZN at 0.5-0.8x volume +0.070 bp, t 1.9) and moves on more
  than 3x volume reverse (ZN -0.077, t -1.9; ZB -0.109, t -2.7; UB -0.123, t -2.9; ZF -0.008). It would
  need its own card, and at about 0.1 bp it is still only about one ZB/UB round trip.

## I4 GAMMA-2 (XA-1 reversal on ZN, top vs bottom gamma tercile, hold 15 minutes)

| | sessions | trades | gross bp/trade | gross t | net bp/trade | net NW t | gross / round trip |
|---|---|---|---|---|---|---|---|
| **H1 top tercile** | 688 | 6,066 | +0.013 | 1.63 | -0.041 | **-5.02** | 0.24 |
| middle tercile | 686 | 6,462 | +0.020 | 2.10 | -0.034 | -3.71 | 0.37 |
| bottom tercile | 668 | 5,765 | +0.016 | 1.73 | -0.038 | -4.07 | 0.30 |
| all days | 2,042 | 18,293 | +0.016 | 3.14 | -0.038 | -7.20 | 0.30 |

- Sub-periods (top tercile): net -0.043 / -0.045 / -0.037; gross +0.012 / +0.009 / +0.017. Fails all
  five parts. Stress -0.214; entry one minute later gross +0.017, net t -4.95. Full-sample terciles:
  top +0.021, bottom +0.006 gross.
- Diagnostic: gamma does not condition the reversal. Top minus bottom gross -0.003 bp (t -0.23); gross
  by G quintile -0.000, +0.026, +0.010, +0.026, +0.021. The reversal is real (all-days gross t 3.1) but
  about 0.3 of the round trip, and most of the bounce (+0.048 bp) happens in the fill minute, which the
  one-minute delay misses; +0.013 comes after the fill.
- Caveat: the chain is 2-5 days old at decision time because of how the extract timestamps it.

## I5 STIRLEAD-1 (reds move > 2 sd and the target lags; trade toward beta x reds, hold 10 minutes)

| | trades | gross bp/trade | gross t | net bp/trade | net NW t | gross / round trip |
|---|---|---|---|---|---|---|
| **H1 ZF** | 13,029 | +0.010 | 2.00 | -0.030 | **-5.98** | 0.25 |
| ZT | 17,109 | +0.014 | 4.37 | -0.021 | -6.58 | 0.40 |
| ZN | 13,365 | +0.014 | 2.59 | -0.040 | -7.30 | 0.26 |

- Sub-periods (ZF): net -0.025 / -0.029 / -0.036; gross +0.014 / +0.011 / +0.003 (fading). ZN 2016-18
  gross -0.006. Fails all five parts. Stress -0.186. Entry one minute later cuts gross to +0.002 (ZF),
  +0.008 (ZT), +0.008 (ZN).
- Diagnostic: the lead is real but gone within the first minute. In the fill minute the target moves
  toward the implied level by +0.014 (ZF), +0.046 (ZT), +0.024 (ZN); after the fill only +0.010 /
  +0.014 / +0.014 remains over 10 minutes. The slope of the next 10 minutes' move on the minute's gap is
  0.03 (ZF, t 1.2), 0.06 (ZT, t 4.3), 0.05 (ZN, t 1.8); a slope of 1 would be full catch-up. One-minute
  betas are small (ZF median 0.12) because GE reds move in half-bp steps and many minutes do not trade.

## Plain language

All three ideas lose money at desk cost. Option gamma does not change how ZN's short moves revert;
Eurodollar futures do lead the Treasury front end, but the catch-up happens inside the first minute,
before a one-minute-delayed order can fill; and the volume rule had the sign backwards. The common
thread with every earlier intraday screen: the predictable part of a minute-scale move is used up
within about a minute, so it belongs to execution (when and how to fill an order we already want), not
to a stand-alone signal.

Intake note (Claude): candidate ids were normalised to `<ID>/<hypothesis>/<variant>` (dashes dropped from the hypothesis part, a fourth segment joined with `_`) and walk-forward rows recorded as sample `development`; values unchanged.
