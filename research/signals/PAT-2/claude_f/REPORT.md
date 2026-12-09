# PAT-2 part L (price levels), screener F (claude-r1-20261208)

Status: done. The rulings below were written before any return was computed; then the counts
were computed (step `counts`), then L1/L2 on development, then L3 stage 1 (which froze the stage-2
list), then L1/L2 on 2019-2022 and 2023-2024, then L3 stage 2 once.

## Short answer

- **L1 (bounce at a level): no Osler effect.** Treasury futures do not stop at round numbers or at
  prior highs and lows more often than at random levels. The excess bounce rate of all levels
  together is between -0.8 and +0.3 percentage points on every contract and sample (Osler found +4
  to +6 in FX). The few
  significant cells do not repeat across samples, and round numbers on ZN and ZF bounced *less* than
  random levels in 2019-2022.
- **L2 (move after a crossing): no cascade in the direction of the cross.** After a round number is
  crossed, the next 15 minutes are larger in absolute size than after a random-level crossing
  (development z 3.0 ZN, 2.4 ZF, 4.4 ZB; validation 3.8, 3.0, 2.3), but the signed move in the
  crossing direction is not larger (z between -2.1 and +1.6). The speed is there; the direction is not.
- **L3 (CP21 and CP22 as trading rules): rejected.** No ZN setting of the 28 passes Romano-Wolf
  (all adjusted p >= 0.99; SPA p 0.85); none has a development net t above 1. The five stage-2
  settings (all H2, the fades) all fail stage 2: pooled 2019-2024 floored t between -1.74 and -0.25
  at desk-v1, none positive in both periods, none with gross >= 3x the round trip. Desk-v2 changes
  nothing (best pooled stage-2 floored t 0.11).
- **H1 (trade the level as practitioners do) loses before cost on every intraday bar size**, for
  both the breakout (CP21) and the failed breakout (CP22), on all three contracts. Much of the loss is
  the catalogue's stop fill (one tick of slippage on each stop, about 0.25 bp of yield on ZN) against a
  gross edge that is about zero.

## Rulings (fixed before any return; where the README and catalogue are silent)

Data and clock
1. Contracts: ZN decides; ZF and ZB replicate (the brief gives only these three roots; ZT and UB
   are not run). Front contract per session from `data/ref/v1/rolls_volume.parquet` (`front_id`),
   actual prices, no back-adjustment. One-minute bars `ohlcv-1m`, years 2010-2024 only; every
   loaded row is checked to be dated before 2025-01-01. The one-second bars are not used (touch
   precision is one minute: a touch is dated at the close of the minute in which it happened).
2. All prices are handled as integer ticks (ZN 1/64, ZF 1/128, ZB 1/32 of a point; checked on the
   data: every front price in 2010, 2015, 2020 and 2024 lies on that grid).
3. Clock: New York wall time. A session runs 18:00 (previous calendar day) to 17:00 on its session
   date. RTH = 08:20-15:00. Overnight (ON) = 18:00-08:19, known at 08:20.
4. No level across a roll: prior-session levels exist only if the prior session had the same front
   contract; prior-week levels only if every session of the prior ISO week had the same front. The
   first session of each contract has no prior levels and is left out of L1 and L2.

Levels
5. Level types: PRTH_H/L (prior session's RTH high/low), PGLX_H/L (prior Globex day high/low),
   PWK_H/L (prior completed ISO week's RTH high/low), ON_H/L (today's 18:00-08:19 high/low),
   R_HANDLE (whole points), R_HALF (half points that are not whole). Groups: ROUND = handles and
   halves; PRIOR = the eight high/low levels; ALL = both. In a group a price that is two types at once
   is counted once per session.
6. L3 (CP21, CP22) uses the catalogue's contract-scaled round grid: ZN every 1/2 point, ZF every 1/4
   point, ZB every full point (32 ticks in each case).

L1 (bounce) and L2 (crossing)
7. Event times: minutes whose close lies in 08:21-14:30 (so the 2-hour outcome ends by 16:30, inside
   the session). Main sample: all such minutes. Secondary: the catalogue's quiet windows removed
   (08:00-09:00, 09:30-10:30, coupon-auction days 12:30-13:30, FOMC days from min(13:30, statement
   - 30 minutes)).
8. Touch (L1): the previous minute's close is strictly on one side of the level (above: the level is
   support; below: resistance); the minute's low (support) or high (resistance) comes within one tick
   of the level (passing through counts). Bounce at h = 15 and 30 minutes: the close of the minute
   ending h minutes after the touch minute's close is not beyond the level (at the level counts as not
   beyond). Missing minutes: last close at or before that time in the session.
9. Crossing (L2): previous close at or below the level and close at least one tick above (up), or the
   mirror (down). Outcome: the move in the crossing direction from the crossing close to the close h =
   15, 30, 60, 120 minutes later, in yield bp (price return / duration; ZF 4.4, ZN 6.3, ZB 15, as the
   TA engine) and ticks; also the absolute move ("speed" without sign). Signed move is the headline.
10. One event per level per 30 minutes (after an event, the same level is not counted again until 30
    minutes have passed), the same for real and random levels.
11. Random levels: 50 per session, uniform on the tick grid over the prior Globex day's range widened
    by half its width on each side (known before the session), drawn with a generator seeded by
    (root, session date) so a session's draws never depend on the sample asked for.
12. Inference: excess = level-type rate (or mean move) minus the random-level rate (mean) over the
    same sessions; standard error from a stationary bootstrap of sessions (mean block 5, 1,000 draws,
    fixed seed); z and two-sided p from the normal; also the share of calendar months with a positive
    excess (Osler's month-by-month view). L1 and L2 are diagnostics: no verdict rests on them.

L3 (CP21, CP22): readings of the catalogue
13. Family: CP21 and CP22 x H1, H2 x bars 5, 15, 30, 60 minutes, 2 hours, 4 hours, daily, quiet
    variant (the catalogue default) = 28 settings per contract. "All" is reported as sensitivity only.
    Bars as catalogue 3.2: 5/15/30 minutes RTH only anchored 08:20 (stub bar 14:50-15:00 for 15 and 30
    minutes); 60 minutes, 2 hours, 4 hours all hours anchored 18:00 (stubs at the 17:00 end); daily =
    18:00-15:00, decided at the 15:00 mark (an exception to the 08:20-14:30 entry window, which no daily
    close can meet; as TA-3). Bars, ATR (Wilder 14, value at t-1) and swing pivots never cross a roll.
14. H1 = the rule as practitioners trade it (CP21 follows the break; CP22 fades the failed break).
    H2 = the exact opposite position at the same fill, with the exits swapped: H1's target price
    becomes H2's stop order, H1's stop price becomes H2's limit target; same time stop and session
    exits. Where H1 has no target, H2 has no stop.
15. CP21 "session": the RTH session for 5/15/30-minute bars (open = 08:20 open), the Globex session
    for 60-minute, 2-hour, 4-hour and daily bars (open = 18:00 open). A level is fresh upward if the
    reference price is below it (reference = session open; for ON levels the 08:19 close, their known
    time) and fresh downward if above. The first bar close beyond a fresh level by one tick consumes
    the level for that session, whether or not it can be traded. ON levels can be confirmed only by
    bars closing after 08:20. Identical prices are one level. When one bar confirms several levels,
    the level nearest the close is used.
16. CP21 trade: stop 1.0 x A back through the level; R = |confirmation close - stop|; target 2R from
    the confirmation close; time stop 12 bars; risk cap: skip if R > 3 x A.
17. CP22: levels = the CP21 level set (round lines included) and the most recent confirmed zigzag
    swing high and swing low (k = 2.0 x A, dated at confirmation, used from the bar after it is known
    and when at least 5 bars old). The poke is the first bar whose high (low) reaches one tick beyond a
    level that price is below (above); one setup per level per session (per pivot: once). A setup on
    a session level ends with the session; a pivot setup may run into the next session. The ATR of the
    poke bar (value at the bar before) fixes the 1.0 x A excursion limit; the setup is void when the
    running extreme from the poke through the current bar exceeds it; confirmed when a bar from the
    poke bar to poke + 3 closes back inside by one tick. Stop one tick beyond the extreme reached by the
    confirmation bar. Target: the most recent confirmed opposite swing pivot if it lies beyond the
    confirmation close on the profit side, else no target. Time stop 12 bars; risk cap 3 x A. Several
    confirmations on one bar: the level nearest the close; both directions on one bar: no trade.
18. Entries: decision at the bar close; fill at the close of the first minute starting at or after
    it in the same session (at most 5 minutes later, else no trade). Entry window 08:20-14:30 (daily:
    15:00); quiet variant: no decision inside the windows of ruling 7. No entries on early-close or
    holiday sessions (no minute starting at or after 14:50, or under 300 RTH minutes), on Sunday-dated
    bars, or from two sessions before a roll to the roll session.
19. Exits on one-minute bars from the minute after the fill: stop = worse of the stop and the minute's
    open, plus one tick against; target = the limit price, only if the minute trades through it by one
    tick; stop first when both fall in one minute. Time stop: decision at the close of bar
    confirmation + 12, filled like an entry. Intraday book (5-60 minutes): flat at the close of the
    minute ending 14:55 and, in the quiet variant, at the minute ending at the start of the next
    blocked window. Multi-day book (2 hours, 4 hours, daily): held through events; forced out at the
    minute ending 15:00 on the last session before a roll.
20. One position at a time per setting; a signal whose decision time is before the open trade's exit
    is ignored (the level is still consumed).
21. P&L: gross yield bp = side x (exit / entry - 1) x 1e4 / duration; desk-v1 = two orders at USD 3k
    DV01 (`ustalpha.eval.desk_cost`, never printed); desk-v2 = two orders at the owner's flat figure
    (passed at run time, never written in a committed file). Daily series: net booked on the exit
    session, flat sessions = 0, over every session of the sample. A trade belongs to the sample of its
    entry session.
22. Stage 1 (development 2010-06-07..2018-12-31, data read only to 2018-12-31): Romano-Wolf stepdown
    (stationary bootstrap of sessions, mean block 5, 2,000 draws, Newey-West lag 5), Hansen SPA and BH
    q over the 28 ZN settings of this part (the README's family is all of PAT-2; this screen can only
    test its own part, and the aggregate family test is for the integrator). Stage-2 settings: every
    RW rejection plus the five best ZN settings by development daily net t within this part.
23. Stage 2 (2019-01-01..2024-12-31, read once, only for the stage-2 settings, with a lookback from
    2018-10-01 for ATR, pivots and levels): pass = pooled daily net mean > 0 with floored daily t >= 2.0
    (SE = max of iid, Newey-West lag 10 and lag 21) and Holm-adjusted one-sided p <= 0.05 across the
    stage-2 settings; net mean > 0 in 2019-2022 and in 2023-2024; mean gross per trade >= 3 x the
    desk-v1 round trip; ZF or ZB with a positive pooled 2019-2024 net mean for the same setting. Desk-v1
    decides; desk-v2 is reported beside it.

## Counts before any return (development 2010-06-07..2018-12-31, 2,202 sessions per root)

L3, per bar size: detected / confirmed / eligible signals in the quiet variant (after the risk cap,
the entry window, the quiet windows and the early-close and roll skips; before one-position-at-a-time).
CP21 detections are first closes beyond a fresh level (all are confirmations); CP22 detections are
pokes, confirmations are pokes that closed back inside within three bars.

| root | rule | 5m | 15m | 30m | 60m | 2h | 4h | 1d |
|---|---|---|---|---|---|---|---|---|
| ZN | CP21 | 6162/6162/1958 | 5816/5816/1891 | 5524/5524/1801 | 7114/7114/1661 | 6622/6622/952 | 6192/6192/733 | 4192/4192/1203 |
| ZN | CP22 | 14071/6071/2408 | 9521/4591/1649 | 8353/4340/1497 | 11071/5687/1281 | 9915/5285/789 | 9268/5076/681 | 8515/3068/760 |
| ZF | CP21 | 6444/6444/1999 | 6088/6088/1892 | 5746/5746/1773 | 7334/7334/1675 | 6844/6844/974 | 6329/6329/734 | 4200/4200/1220 |
| ZF | CP22 | 14881/6315/2584 | 9964/4777/1734 | 8744/4556/1571 | 11580/5974/1369 | 10358/5638/857 | 9664/5418/718 | 8919/3305/785 |
| ZB | CP21 | 6591/6591/2128 | 6217/6217/2075 | 5867/5867/1927 | 7426/7426/1784 | 6960/6960/1037 | 6488/6488/784 | 4278/4278/1214 |
| ZB | CP22 | 15135/6770/2795 | 10061/5138/1849 | 8854/4843/1663 | 11610/5970/1421 | 10429/5658/882 | 9745/5469/747 | 8937/3290/753 |

ZN CP21 on 5-minute bars by level type (all detections): round lines 1,634, ON high/low 1,009/949,
prior RTH high/low 764/724, prior Globex high/low 315/302 (most coincide with the RTH levels and are
merged), prior week 269/196. Per-type counts for every rule and size are in `results.json`
(`counts`). Ten geometry plots per rule on ZN (bars up to the confirmation bar, level, stop,
target) are in `plots/`; they show the intended geometry (first close beyond a level; a poke and a
close back inside with the stop beyond the poke's extreme).

L1/L2 events on ZN (touches / crossings, all minutes 08:21-14:30): all levels 28,721 / 18,917;
prior and overnight levels 22,022 / 14,518; round (handles and halves) 7,467 / 4,912; random
levels 102,570 / 67,786. ZF and ZB are similar (ZB has more round-number events because its handle
is closer to its daily range).

## L1: bounce rate at levels against random levels (excess in percentage points)

Bounce = the price is not beyond the level 15 (30) minutes after a touch within one tick. Random
levels bounce 73% (ZN), 71% (ZF), 70% (ZB) of the time at 15 minutes in development: the baseline
is high because prices mean-revert at the minute scale. Excess = level rate minus random rate, z
from a session bootstrap.

| sample | root | ALL 15m | PRIOR 15m | ROUND 15m | ROUND 30m |
|---|---|---|---|---|---|
| development | ZN | -0.2 (z -0.6) | +0.0 (0.1) | -0.7 (-1.3) | +0.0 (0.0) |
| development | ZF | +0.3 (1.0) | +0.4 (1.1) | -0.0 (-0.1) | -0.5 (-0.7) |
| development | ZB | +0.1 (0.4) | +0.4 (1.4) | -0.2 (-0.7) | -0.1 (-0.4) |
| 2019-2022 | ZN | -0.8 (-1.9) | -0.2 (-0.3) | -2.5 (-3.2) | -2.2 (-3.1) |
| 2019-2022 | ZF | -0.0 (-0.1) | +0.7 (1.4) | -3.8 (-3.0) | -3.5 (-3.2) |
| 2019-2022 | ZB | -0.8 (-1.9) | -0.3 (-0.5) | -1.3 (-2.2) | -0.9 (-1.6) |
| 2023-2024 | ZN | -0.3 (-0.5) | -0.1 (-0.2) | -1.0 (-1.1) | +0.5 (0.5) |
| 2023-2024 | ZF | +0.0 (0.0) | +1.0 (1.3) | -2.8 (-2.0) | -0.7 (-0.5) |
| 2023-2024 | ZB | -0.5 (-0.9) | -0.2 (-0.2) | -0.7 (-0.9) | -1.4 (-1.9) |

- Single level types: the prior week's high bounced more than random in development on ZN (+2.3 pp,
  z 2.2) and ZB (+2.7, z 2.4), but not on ZF and not in 2019-2024. Highs (ON, prior RTH, prior
  Globex) tend to show positive excess and lows negative excess in 2019-2022, the years when bond
  futures fell: a resistance holds and a support breaks when the drift is down. This is trend, not a
  level effect (the random levels pool both sides, so they do not remove the drift by side).
- Quiet-window removal does not change the picture (ZN development PRIOR +0.6 pp, z 1.8; ROUND
  -0.5 pp).
- Months with a positive excess (ZN, development): 42-61% by level type, about a coin flip (Osler: all 16 firm-currency
  pairs positive).

## L2: move after a crossing against random-level crossings (yield bp)

Signed = move in the crossing direction; absolute = size without sign. Excess over random-level
crossings in the same sessions.

| sample | root | ROUND signed 15m | ROUND signed 120m | ROUND absolute 15m | PRIOR signed 15m | PRIOR absolute 15m |
|---|---|---|---|---|---|---|
| development | ZN | -0.024 (z -1.8) | -0.011 (-0.4) | +0.039 (z 3.0) | +0.007 (0.8) | -0.023 (-3.9) |
| development | ZF | -0.022 (-1.2) | -0.028 (-0.9) | +0.035 (2.4) | -0.001 (-0.1) | -0.013 (-2.2) |
| development | ZB | +0.002 (0.3) | -0.004 (-0.2) | +0.029 (4.4) | +0.007 (1.2) | -0.004 (-0.8) |
| 2019-2022 | ZN | -0.014 (-0.6) | -0.023 (-0.4) | (z 3.8) | +0.004 (0.4) | (z -1.9) |
| 2019-2022 | ZF | -0.028 (-1.0) | -0.092 (-1.5) | (z 3.0) | +0.024 (2.0) | (z -4.8) |
| 2019-2022 | ZB | -0.005 (-0.4) | -0.047 (-1.6) | (z 2.3) | +0.016 (1.5) | (z -1.7) |
| 2023-2024 | ZN | +0.009 (0.2) | -0.022 (-0.3) | (z 1.5) | -0.015 (-0.7) | (z 0.9) |
| 2023-2024 | ZF | +0.074 (1.6) | +0.117 (1.2) | (z 1.1) | +0.000 (0.0) | (z 0.3) |
| 2023-2024 | ZB | +0.002 (0.1) | -0.025 (-0.7) | (z 0.0) | -0.013 (-0.8) | (z 0.3) |

- Round numbers: crossings are followed by larger moves in either direction (absolute excess
  positive), consistent with stop orders clustered beyond
  round numbers (Osler 2003) adding volatility (z >= 2.3 in the six development and 2019-2022
  cells, 0.0-1.5 in 2023-2024), but the move does not continue in the crossing
  direction on average, so it cannot be traded by following the cross.
- Prior and overnight highs and lows: crossings are followed by *smaller* absolute moves than
  random crossings in development and 2019-2022 (the levels sit near the session's extremes, where
  ranges are already spent), and no signed continuation.

## L3 stage 1 (development, ZN decides; quiet variant; desk-v1 at USD 3k DV01)

Gross and net in yield bp per trade; t = Newey-West t (lag 5) of the daily net series.

| rule | bars | trades H1 | gross H1 | t H1 | gross H2 | t H2 | RW p (H2) |
|---|---|---|---|---|---|---|---|
| CP21 | 5m | 1,626 | -0.134 | -6.95 | -0.039 | -3.59 | 1.00 |
| CP21 | 15m | 1,591 | -0.073 | -3.90 | -0.041 | -2.87 | 1.00 |
| CP21 | 30m | 1,554 | -0.083 | -4.21 | +0.028 | -0.83 | 1.00 |
| CP21 | 60m | 1,533 | -0.108 | -4.77 | +0.051 | -0.10 | 1.00 |
| CP21 | 2h | 815 | -0.356 | -3.25 | +0.044 | -0.08 | 1.00 |
| CP21 | 4h | 603 | -0.505 | -2.96 | +0.147 | +0.48 | 1.00 |
| CP21 | 1d | 255 | -0.226 | -0.40 | +0.017 | -0.05 | 1.00 |
| CP22 | 5m | 2,372 | -0.149 | -10.97 | -0.056 | -6.34 | 1.00 |
| CP22 | 15m | 1,595 | -0.113 | -5.28 | -0.050 | -3.49 | 1.00 |
| CP22 | 30m | 1,442 | -0.067 | -3.61 | -0.043 | -2.99 | 1.00 |
| CP22 | 60m | 1,259 | -0.051 | -2.90 | -0.059 | -3.12 | 1.00 |
| CP22 | 2h | 742 | -0.300 | -3.24 | -0.033 | -0.78 | 1.00 |
| CP22 | 4h | 575 | -0.362 | -2.55 | -0.021 | -0.44 | 1.00 |
| CP22 | 1d | 318 | -0.706 | -1.51 | +0.516 | +0.93 | 0.99 |

- Family of 28 ZN settings: Romano-Wolf rejects none (every adjusted p >= 0.99, H1 all 1.00), BH set
  at q <= 0.10 empty, Hansen SPA p 0.85 for the best (CP22/H2/1d). No setting has net t >= 2 at
  desk-v1; 6 of 28 have positive gross, 2 positive net. At desk-v2, 5 of 28 are net positive and the
  best t is 0.99.
- ZF and ZB give the same picture (best ZF and ZB: CP22/H2/1d, net t 1.75 and 0.98).
- The "all" variant (no quiet windows; sensitivity only) is worse: one ZN setting net positive.
- Why H1 and H2 both lose on intraday bars: the two are opposite positions, so their gross would sum
  to about zero if fills were free. On 5-60 minute bars they sum to -0.06 to -0.21 bp because every stop pays one tick
  plus any gap and every target needs a trade-through. H1 stops out more (36% of CP21 5m trades, 48%
  of CP22 5m trades) than H2, so it pays more. The underlying level edge is about zero.
- Stage-2 list (frozen at the end of stage 1): no RW rejection, so the five best ZN settings by
  development net t: CP22/H2/1d, CP21/H2/4h, CP21/H2/1d, CP21/H2/2h, CP21/H2/60m (all quiet).

## L3 stage 2 (2019-2024, read once, stage-2 settings only)

| setting | ZN trades | ZN gross | ZN net | floored t (pooled) | t 2019-22 | t 2023-24 | ZF net | ZB net | pass |
|---|---|---|---|---|---|---|---|---|---|
| CP22/H2/1d | 204 | -1.18 | -1.24 | -1.60 | -0.32 | -1.80 | +0.26 | -0.09 | no |
| CP21/H2/4h | 397 | -0.02 | -0.07 | -0.25 | +0.02 | -0.38 | -0.11 | -0.18 | no |
| CP21/H2/1d | 177 | -1.09 | -1.14 | -1.12 | -0.15 | -1.53 | -0.14 | -1.34 | no |
| CP21/H2/2h | 529 | -0.28 | -0.33 | -1.74 | -0.60 | -2.01 | -0.36 | -0.17 | no |
| CP21/H2/60m | 1,048 | +0.03 | -0.03 | -0.57 | -0.56 | -0.23 | -0.01 | +0.03 | no |

Every setting fails the first gate (net mean > 0 with floored t >= 2.0), the Holm gate, the
both-periods gate and the 3x gross gate. At desk-v2 the best pooled floored t is 0.11
(CP21/H2/60m). **Verdict: part L is rejected; no setting is a book candidate.**

## Limits and notes

- One-minute touch precision; one-second bars were not used. A touch dated within a minute can be
  off by up to a minute, which matters little at 15-30 minute horizons.
- The random-level control is drawn from the prior day's range and pools both sides; it does not
  remove a drift that helps resistance and hurts support (visible in 2019-2022).
- Romano-Wolf here covers only this part's 28 ZN settings; the README's family is the whole of
  PAT-2, whose correction can only be stricter. The integrator can recompute it from the daily series
  rebuilt by `run_f.py`.
- ZT and UB were not run (the brief gave ZN, ZF and ZB only).
- The CP21 and CP22 readings are this screen's (rulings 13-20); the twin build `claude_e` should be
  compared on ZN confirmed counts (table above) before its numbers and these are read together.
- Code: `code_sha256` in `results.json` is the final, formatted code; stage 2 ran once on the same
  logic before `ruff format` (`stage2_code_sha256`), and the formatted code reproduces counts, L1, L2
  and stage 1 byte for byte.

## Reproduce

From this folder, with `USTALPHA_DATA_DIR` pointing at the data tree and `PAT2_DESK_V2_BP` set to
the owner's desk-v2 cost per order: `uv run --locked python run_f.py counts`, then `l12 development`,
`stage1`, `l12 validation`, `l12 recent`, `stage2` (refuses a second run), `trials`. Tests:
`uv run --locked pytest test_run_f.py`.
