# PAT-2 screener C: chart patterns on 2-hour, 4-hour and daily bars (multi-day book)

Run `claude-r0-20261208`, Claude (independent build C; no other PAT-2 screener folder was read).
Code: `run_c.py` (phases), `pat2c_bars.py` (minutes, bars, ATR, relative volume),
`pat2c_detect.py` (zigzag and CP01-CP24), `pat2c_sim.py` (entry clock, one-minute fills, 15:00
marking), `test_run_c.py` (known-answer and causality tests). Outputs: `counts.csv`, `plots/` (24
PNGs), `results.json`, `trials.jsonl`. Units: yield bp per USD 3k DV01 of the front contract.
Costs: desk-v1 at USD 3k DV01 per order decides; desk-v2 (a flat per-order cost supplied privately
at run time, never written here) is reported beside it. No cost parameter appears in any file.

Order of work, as the pre-registration requires: sections 1 and 2 (rulings, counts and geometry
plots) were written before any return was computed; sections 3 onward were added after.

## 1. Rulings where the catalogue or the README is silent (fixed before any return)

R1. **Front and segments.** The front of a session is `ref/v1/rolls_volume`'s `front_id` (the
previous session's volume leader). A segment is one contract's run as the front; bars, ATR,
pivots, levels and patterns never cross a segment boundary. The tick is the smallest price step
observed in each contract (ZT 1/256, ZF 1/128, ZN 1/64, ZB and UB 1/32 in these data).

R2. **Bars.** 2-hour and 4-hour bars cover all hours, anchored at 18:00 New York, never across the
17:00-18:00 halt; the last bar of a session is a stub (16:00-17:00 for 2 h, 14:00-17:00 for 4 h).
A bar is known at its nominal end. Daily bars are the Globex session's minutes that start before
15:00, so they close at the 15:00 mark (TA-3); the 15:00-17:00 minutes belong to no daily bar.

R3. **Entry clock (one variant).** The README sets the multi-day book's "same event rule on
entries"; the catalogue's multi-session default is "no new entries inside event windows". So only
the quiet rule is run (no "all" variant): entries at bar ends inside 08:20-14:30 New York on the
session date and outside 08:00-09:00, 09:30-10:30, 12:30-13:30 on coupon-auction days and, on FOMC
days, from the earlier of 13:30 and 30 minutes before the statement. In practice: 2-hour bars enter
at 12:00 and 14:00, 4-hour bars at 14:00 only (the 10:00 close falls in 09:30-10:30), daily bars at
the 15:00 mark (TA-3's clock; the 08:20-14:30 rule is read as intraday), except on FOMC statement
days. No entries on a session without a 15:00 mark (holidays, early closes; the exchange schedule
is known in advance), on the last two sessions of a contract before its roll, or on the first
session of the new contract. Patterns confirmed at other times are counted but not traded (entries
are events; no stale entries).

R4. **Fills and exits.** Entry at the close of the first one-minute bar starting at or after the
decision (within 5 minutes, same session). Stops run on one-minute bars and fill at the worse of
the stop and that minute's open plus one tick; a target is a resting limit filled at its price only
when a minute trades through it by one tick; a stop and a target in the same minute count as the
stop. Time stop: market exit at the first minute after bar `t + lt` closes, `lt` clipped to 6-78
bars and to 20 sessions on daily bars. Holds run overnight and through events.

R5. **Rolls.** Every open position is closed at the 15:00 mark of its contract's last front
session (one exit order); no position is rolled. At the end of a read (2018-12-31 in stage 1) no
roll is assumed; the window's last mark closes what is open.

R6. **P&L.** Price points times the RISK-1 `bp_per_point` of the session (`ustalpha.screen.marks`,
DV01 dated before the session). Each trade is marked at every 15:00 mark it spans; a piece is booked
on the session whose mark ends it; each order's cost is booked on the session of its fill. The
daily series covers every ZN (or replication contract) session with a mark in the window, zero
when flat. One position at a time per setting (pattern x bar x contract x hypothesis, catalogue G7).

R7. **H1 and H2.** H1 follows the confirmed break with the pattern's stop, target and time stop. H2
fades it: same entry time, opposite side, its stop is H1's target and its target is H1's stop
(levels swapped), same time stop; no stop when H1 has no target. Both use H1's risk cap, so they
see the same candidate trades.

R8. **Risk cap and wrong-side levels.** A trade is skipped when its structural stop is on the wrong
side of the confirmation close or more than 3 ATR from it (catalogue G6 default). A target on the
wrong side of the close is dropped (stop and time stop only).

R9. **Lengths and expiry.** Pattern lengths are measured between the print bars of the first and
last pivots. A pattern must confirm within `max(3, (known bar of last pivot - first pivot)/2)` bars
of its last pivot's known bar (G7). `L` for the time stop is the confirmation bar minus the first
pivot's bar.

R10. **Prior trend** (CP01-CP06, CP16): measured over bars of the same contract before the first
pivot (up to the pattern's length); it fails when no such bar exists.

R11. **Lines** (CP07-CP10, CP13-CP15): lines through the first and last pivots of each side; every
pivot of the window must touch its line within 0.25 ATR; the window is the longest run of the last
5 to 9 pivots that qualifies; white space is checked at each leg's midpoint; pokes are counted on
closes from the first pivot to the detection bar. Triangles and wedges are void at the apex.

R12. **Volume-on patterns** (CP02, CP11, CP12, CP16, CP19 breakaway): a break without RVOL >= 1.5
spends the pattern (no later entry on the same pattern).

R13. **Flags and pennants** (CP11, CP12): the pole is either the running zigzag leg (its extreme
frozen after 4 bars without a new extreme) or the last confirmed leg; flag lines are OLS fits to the
flag's highs and lows on bars before the confirmation bar; "flat or against the pole" means a mean
slope at most 0.05 ATR per bar in the pole's direction. The pennant uses the fitted-line fallback
(upper slope < 0 < lower slope and a falling bar range).

R14. **Cup and rounding** (CP16, CP17): the inverted cup and the rounding top are mirror images; the
rounding top trades only the break of its left lip (the two-way variant is not run). A bowl's stop
is the last confirmed swing on the opposite side in its right half, or the bowl's extreme if none.

R15. **Channel** (CP18 mode A): the trendline runs through the last two of the last three
same-side swings (rising lows for an up channel), the first of the three must touch it, and at
least two opposite swings since then must touch the parallel channel line.

R16. **Gaps and islands** (CP19, CP20): gaps are bar gaps on the bar series, including the 18:00
reopen. Typing order: breakaway, then exhaustion, then runaway. "Trend under way" = a close beyond
the 20-bar Donchian channel within 10 bars and a breakaway or swing break in the same direction
within 20 bars. The breakaway target is measured from the range edge. An island's prior trend is
the close before the island above (below) its 20-bar mean.

R17. **Levels** (CP21, CP22): per session, the prior RTH (08:20-15:00) and Globex highs and lows,
the prior completed week's RTH high and low and the overnight (18:00-08:19, usable after 08:20)
high and low, all from the same contract, and the round grid (ZT 1/8, ZF 1/4, ZN 1/2, ZB and UB 1
point). Daily bars use the prior daily bar, the prior week and the grid. A level is spent at the
first close beyond it in the session, tradable or not. One CP21 signal per bar and direction (the
level nearest the close); one CP22 signal per bar and direction (the highest poked level for a
fade short). A swing pivot's CP22 setup counts only if its first poke comes at least 5 bars after
it printed. A CP22 target that is not beyond the entry is dropped.

R18. **Swing break and busts** (CP23, CP24): CP23's time stop is twice the bars between its last
two pivots (min 6). CP24's parents are all confirmed CP01-CP10 and CP13-CP15 events (before entry
filters); the bust level is the parent's extreme pivot on the far side; the bust must come within
the parent's length.

R19. **Precedence** (G7): on one bar and side, CP01/CP02 > CP05/CP06 > CP03/CP04 > CP23; the lower
shape is not counted.

R20. **Statistics.** Daily net on ZN's development sessions; Newey-West lag 10; Romano-Wolf
stepdown and Hansen SPA with a stationary bootstrap (mean block 10 sessions, 2,000 draws, seed
20261208) and BH q-values, over the family of 24 patterns x 3 bars x 2 hypotheses = 144 ZN settings
(settings without a trade have no variance and drop out). Stage-2 set: Romano-Wolf rejections plus
the five best ZN settings by development net t. Stage 2 (2019-2024, read once): the floored t is the
mean over max(Newey-West SE, iid SE); Holm over the stage-2 ZN settings on one-sided normal p of
the floored t; "replication with the same sign" = a positive pooled 2019-2024 net mean on at least
one of ZT, ZF, ZB, UB.

R21. **Seal.** Stage 1 reads minutes and the roll table through 2018-12-31 only; stage 2 through
2024-12-31; nothing dated 2025 or later is read (the loader refuses it).

R22. **Diagnostics** (ZN, development, every confirmation whatever its time): forward change from
the confirmation close to the close of the same bar-of-day 1 and 5 sessions later (same contract),
in ATR units; Kolmogorov-Smirnov test (one-sample, against the unconditional distribution of the
same bars-of-day mixed in the confirmations' proportions), separately for long and short breaks;
volatility ratio = mean absolute conditional change over the unconditional one; volume = median
RVOL over the next session's bars against the same statistic for all bars.

## 2. Integrity counts and geometry (written before any return)

Development 2010-06-07..2018-12-31 (the data start on 2010-06-08). Full table for all five
contracts: `counts.csv`. "Detected" = shapes armed (pivot patterns), flags qualifying, typed gaps,
islands, level crossings (CP21: equal to confirmed), pokes (CP22) and parents watched (CP24).
"Confirmed" = confirmation events at any time of day. "Entry time" = confirmed at an entry time of
R3. "Risk ok" = also passes the 3-ATR risk cap (R8); this is the pool of candidate trades before
the one-position rule.

ZN, detected / confirmed / at entry time / risk ok:

| pattern | 2h | 4h | daily |
|---|---|---|---|
| CP01 | 22 / 11 / 3 / 1 | 6 / 5 / 0 / 0 | 0 / 0 / 0 / 0 |
| CP02 | 18 / 4 / 1 / 1 | 10 / 2 / 2 / 0 | 1 / 0 / 0 / 0 |
| CP03 | 157 / 18 / 6 / 0 | 58 / 4 / 1 / 0 | 7 / 0 / 0 / 0 |
| CP04 | 111 / 15 / 6 / 0 | 51 / 8 / 3 / 0 | 3 / 2 / 2 / 0 |
| CP05 | 379 / 79 / 17 / 0 | 172 / 34 / 7 / 0 | 6 / 1 / 1 / 0 |
| CP06 | 289 / 71 / 23 / 0 | 123 / 35 / 9 / 0 | 4 / 1 / 0 / 0 |
| CP07 | 24 / 19 / 5 / 4 | 14 / 9 / 1 / 1 | 1 / 1 / 1 / 0 |
| CP08 | 17 / 13 / 2 / 1 | 12 / 6 / 1 / 0 | 0 / 0 / 0 / 0 |
| CP09 | 33 / 28 / 10 / 5 | 22 / 14 / 2 / 2 | 1 / 1 / 0 / 0 |
| CP10 | 108 / 32 / 12 / 8 | 52 / 17 / 4 / 2 | 2 / 0 / 0 / 0 |
| CP11 | 294 / 34 / 0 / 0 | 111 / 6 / 1 / 0 | 15 / 0 / 0 / 0 |
| CP12 | 152 / 25 / 0 / 0 | 70 / 6 / 0 / 0 | 5 / 0 / 0 / 0 |
| CP13 | 56 / 42 / 7 / 5 | 35 / 21 / 6 / 3 | 2 / 1 / 1 / 0 |
| CP14 | 48 / 32 / 6 / 1 | 22 / 15 / 1 / 0 | 1 / 0 / 0 / 0 |
| CP15 | 29 / 7 / 4 / 0 | 26 / 6 / 4 / 0 | 0 / 0 / 0 / 0 |
| CP16 | 2 / 0 / 0 / 0 | 1 / 1 / 0 / 0 | 0 / 0 / 0 / 0 |
| CP17 | 40 / 40 / 5 / 1 | 15 / 15 / 1 / 0 | 0 / 0 / 0 / 0 |
| CP18 | 56 / 23 / 3 / 2 | 26 / 7 / 1 / 1 | 1 / 0 / 0 / 0 |
| CP19 | 40 / 37 / 0 / 0 | 14 / 13 / 0 / 0 | 2 / 2 / 2 / 2 |
| CP20 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| CP21 | 4447 / 4447 / 965 / 957 | 3704 / 3704 / 741 / 740 | 1068 / 1068 / 985 / 985 |
| CP22 | 10666 / 4040 / 814 / 804 | 10007 / 3868 / 745 / 740 | 3783 / 1318 / 1205 / 1203 |
| CP23 | 1889 / 261 / 89 / 19 | 903 / 155 / 44 / 12 | 65 / 7 / 6 / 2 |
| CP24 | 371 / 50 / 12 / 3 | 176 / 14 / 3 / 0 | 7 / 0 / 0 / 0 |

All contracts, confirmed / risk ok (all patterns):

| contract | 2h | 4h | daily |
|---|---|---|---|
| ZN | 9328 / 1812 | 7965 / 1501 | 2402 / 2192 |
| ZT | 6433 / 1417 | 5576 / 1174 | 1730 / 1552 |
| ZF | 9579 / 1920 | 8162 / 1554 | 2546 / 2323 |
| ZB | 9697 / 1995 | 8211 / 1648 | 2504 / 2291 |
| UB | 11094 / 2200 | 9122 / 1752 | 2756 / 2516 |

What the counts say, before any return:

1. **The catalogue's defaults make the reversal patterns untradable.** A double or triple top needs
   a depth of at least 3 ATR and puts its stop above the highest peak, while the entry is below the
   valley: the stop is always more than 3 ATR away, so the default risk cap (G6) vetoes every one
   (CP03-CP06: 0 risk-ok trades out of 75 ZN confirmations at entry times). H&S (CP01, CP02)
   survives only when the shoulders are low: 2 ZN trades in total. This is a property of the rule
   book, not a coding error; the "no cap" alternative would open them but may not decide (README).
2. **The entry clock removes most confirmations on 2 h and 4 h bars.** Only 12:00 and 14:00 (2 h)
   and 14:00 (4 h) are entry times, so about one confirmation in five can be entered. Flags and
   pennants (volume filter on: heavy volume comes at 08:30-10:00, inside the quiet window) and gaps
   (they occur at the 18:00 reopen) have no entry on 2 h bars.
3. **Daily bars with front-only contracts cannot form pivot patterns.** A contract is the front for
   about 63 sessions, ATR(14) needs 14 of them, and a pattern needs 10-63 bars of pivots, so ZN has
   at most two daily confirmations per pivot pattern in 8.5 years. Daily is testable only for the
   level rules (CP21, CP22) and the swing break (CP23).
4. **CP20 (islands) never occurs** on these bars (no two opposite bar gaps within 10 bars sharing a
   price zone), and CP16 (cup with handle) almost never.
5. **Trade counts are dominated by CP21 and CP22** (about 740-1,200 candidate trades per bar size on
   ZN), then CP23 (12-19 risk-ok on 2 h and 4 h). Every other ZN setting has under 10 candidate
   trades: those settings are untestable here (power), whatever their returns.
6. **Replication contracts behave alike** (ZT has fewer confirmations: its tick is a large share of
   its range).
7. **Causality check.** Detection on ZN minutes cut at 2014-06-18 15:37 UTC gives exactly the same
   signals (pattern, bar, side, stop, target) on every complete bar before the cut as detection on
   the full 2010-2018 read, for all three bar sizes (4,553, 3,819 and 1,190 signals).

Geometry: `plots/geometry_CP01.png` .. `geometry_CP24.png`, ten sampled ZN confirmations per
pattern (pooled over bar sizes, fixed seed; fewer where fewer exist; CP20 is empty). Grey bars are
high-low, blue dots the pivots used, orange lines the boundaries or levels, the red triangle the
confirmation close, dotted red and green lines the stop and the target. Checked by eye before any
return: H&S shoulders and necklines, triangle boundaries, wedges, rectangles, flags (a pole then a
short drift against it), bowls (CP17) and busted parents (CP24) have the intended shapes; level
breaks and failed pokes sit on the drawn levels. No coding error was found that would change the
counts.

## 3. Stage 1: development 2010-06-07..2018-12-31 (written after the returns)

Two code corrections were made after a first stage-1 run, both before stage 2 and neither a rule
choice: stop and target prices are now put on the tick grid, rounded away from the entry (the
first run let stops sit at prices that cannot trade, such as "level minus 1 ATR"); and the last
2-hour and 4-hour bar of a session now ends at 17:00 instead of 18:00 (this only moves time-stop
exits that end in that bar). The counts in section 2 were rerun and are identical, and the stage-2
set did not change. All numbers below come from the corrected run.

**Family test on ZN (desk-v1, the decision).** 144 settings; 52 have at least one trade (92 have
none, mostly for the reasons in section 2), and only 12 have 30 or more. Romano-Wolf rejects **0**;
no BH q is at or below 0.10; Hansen SPA p = 0.94 for the best setting (H2-CP19 daily, 2 trades). The
largest development net t is 1.51 and no ZN setting reaches t 2 at desk-v1 or desk-v2. 24 of the 52
traded settings have a positive gross mean, 28 a negative one: a coin toss. ZN trades in all: 6,787.

The 12 ZN settings with at least 30 trades (gross in bp per trade; gross/RT = gross over the desk-v1
round trip; t = Newey-West daily net t):

| setting | trades | gross | gross/RT | t desk-v1 | t desk-v2 |
|---|---|---|---|---|---|
| H1-CP21 (key-level break, follow) 2h | 816 | -0.35 | -6.4 | -3.04 | -2.79 |
| H1-CP21 4h | 595 | -0.51 | -9.4 | -2.92 | -2.74 |
| H1-CP21 daily | 234 | -0.26 | -4.8 | -0.42 | -0.37 |
| H2-CP21 (fade the level break) 2h | 814 | +0.09 | +1.7 | +0.28 | +0.55 |
| H2-CP21 4h | 593 | +0.24 | +4.3 | +0.92 | +1.09 |
| H2-CP21 daily | 231 | +0.13 | +2.4 | +0.10 | +0.14 |
| H1-CP22 (failed breakout, fade) 2h | 748 | -0.35 | -6.4 | -3.78 | -3.46 |
| H1-CP22 4h | 586 | -0.21 | -3.9 | -1.55 | -1.35 |
| H1-CP22 daily | 353 | -0.79 | -14.5 | -1.76 | -1.70 |
| H2-CP22 (follow the poke) 2h | 738 | -0.04 | -0.7 | -0.85 | -0.53 |
| H2-CP22 4h | 584 | -0.16 | -2.9 | -1.18 | -0.99 |
| H2-CP22 daily | 343 | +0.52 | +9.6 | +0.98 | +1.05 |

H1 and H2 are not mirror images: H2 swaps the stop and the target (R7), so a CP21 fade risks 2R
to make 1R. Every other ZN setting has 0-19 trades (CP23 12-19 on 2 h and 4 h; patterns CP01-CP20
and CP24 at most 12, most of them 0-5): their t values rest on a handful of trades and mean nothing.

**Replication contracts** (ZT, ZF, ZB, UB, same 144 settings each): no setting reaches t 2 on any
contract. Following a key-level break on 2-hour bars (H1-CP21) loses on all five contracts (t
-2.1 to -4.8), and so does fading a failed poke (H1-CP22 2h, t -1.2 to -6.0); their H2 versions
are near zero. The daily H1-CP21 is slightly positive on UB, ZB, ZF and ZT (t 0.1-1.2) and
negative on ZN: no consistent sign.

**desk-v2** changes nothing material: the per-trade cost is small against the gross on these
holding periods (mean hold 0.7-1.5 sessions on 2 h and 4 h bars, 3-5.5 on daily), so desk-v2 t values sit within about 0.3 of the
desk-v1 ones (table above). The verdict is a gross-edge verdict, not a cost verdict.

**Stage-2 set (README rule):** no Romano-Wolf rejection, so the set is the five best ZN settings by
development net t: H2-CP19 daily, H1-CP23 daily, H1-CP18 2h, H2-CP09 4h, H1-CP07 2h. Each had only
2-4 development trades. The rule says to carry them "regardless"; it was followed as written,
knowing stage 2 has almost no power on them.

## 4. Stage 2: 2019-2024, read once, stage-2 settings only

The same code was rerun on minutes through 2024-12-31; the development signals of the five
patterns were checked and are identical to stage 1 on every contract (a second causality check).
Trades are counted by the session of entry from 2019-01-02.

| ZN setting | trades 2019-24 | gross bp/trade | net bp/day | floored t | 2019-22 / 2023-24 net | gates passed |
|---|---|---|---|---|---|---|
| H1-CP07 2h | 0 | - | 0 | - | 0 / 0 | none |
| H1-CP18 2h | 3 | -2.32 | -0.005 | -0.98 | - / + | none |
| H1-CP23 daily | 2 | -5.06 | -0.007 | -0.67 | - / 0 | none |
| H2-CP09 4h | 2 | +11.99 | +0.016 | +1.41 | + / + | 4 of 6 (fails t >= 2 and Holm, p 0.40) |
| H2-CP19 daily | 5 | -2.21 | -0.008 | -0.31 | + / - | none |

**No stage-2 setting passes.** The only one positive in both windows (H2-CP09: fading a
symmetrical-triangle break on 4-hour bars, positive on ZF, ZB and UB too) rests on 2 ZN trades in
six years (4 in development, 2 here); its floored t of 1.41 is far from 2 after Holm. Replication
contracts had 0-5 trades per setting.

## 5. Diagnostics (ZN, development, every confirmation at any time of day)

Kolmogorov-Smirnov tests of the 1-day and 5-day forward change after confirmation against the
unconditional change at the same bars-of-day (R22): 91 tests with at least 10 confirmations; 4 have
BH q <= 0.10, all at the 1-day horizon:

- CP22 long (a failed downside poke) on 4 h (q 0.001) and 2 h (q 0.007): the next day rises
  +0.17 to +0.20 ATR on average against +0.07 to +0.10 unconditionally. The reversal after a failed
  break is real in distribution, but small, and the H1-CP22 trade (stop beyond the poke, target at
  the last swing) still loses: the stop is hit first too often.
- CP21 short on 2 h (q 0.10): after a downside level break the next day rises more than usual
  (+0.20 against +0.10 ATR); the follow trade loses, the fade is flat.
- CP13 short on 4 h (q 0.10, 13 cases).

Also, unadjusted: CP23 long breaks (a swing break up after a downtrend) are followed by declines
on 2 h and 4 h (1-day p 0.03 and 0.02; 5-day p 0.08 and 0.04): breaks of swing structure reverse.
At 5 days no test survives BH. **Volatility** after confirmation is close to normal for the level
rules (ratio 0.95-1.07) and noisy for the rare shapes (0.5-1.3 on 10-80 cases). **Volume**: the
confirmation bar has above-normal RVOL for most pivot patterns (median 1.2-2.0) and for gaps (2.8),
but volume over the next session is only slightly above the same-time median (1.0-1.3 against
about 1.06-1.09 for all bars): no lasting flow after confirmation. These are descriptive and do not
change the verdict (README: direction need not pay for the diagnostics).

## 6. Verdict and limits

- **Verdict: reject, H1 and H2, on 2-hour, 4-hour and daily bars.** Romano-Wolf rejects none of 144
  ZN settings, no setting reaches t 2 on any contract in development, and none of the five stage-2
  settings passes on 2019-2024. Nothing here is a book candidate.
- **Integrity (README):** this build's ZN confirmed counts are in section 2 and `counts.csv`. The
  25% agreement check against build D is for the coordinator to run; settings where the builds
  disagree are ill-defined and cannot pass (none passes here anyway).
- **Most of the family is untestable at the catalogue's defaults, not tested and failed:** the
  3-ATR risk cap vetoes every double and triple top or bottom by construction; the quiet entry clock
  leaves one or two entry times a day on 2-hour and 4-hour bars; front-only daily bars leave about
  48 usable sessions per contract, too few for 10-63-bar pivot patterns; islands never occur. Only
  the level rules (CP21, CP22) have power (230-820 trades per setting), and they lose when followed
  and are flat when faded. A fair test of the reversal shapes would need the catalogue's "no cap"
  alternative and back-adjusted or deferred-contract daily bars: new rules, a new registration.
- **Power:** for the level rules on ZN the development MDE (2 x sd / sqrt(trades)) is 0.22-0.42 bp a
  trade on 2-hour and 4-hour bars and 0.9-1.6 bp on daily bars; the measured gross ranges from -0.8
  to +0.5 bp a trade. The other settings have no power (0-19 trades).
- **What a reviewer should check:** my readings in R3 (one entry variant; daily at the 15:00 mark),
  R7 (H2 as swapped levels), R13 (flag pole) and R17 (level sets); the risk-cap finding (section 2,
  point 1); the swap of H1 and H2 exits, which makes H2 a different payoff, not a sign flip.
