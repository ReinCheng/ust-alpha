# PAT-2 screener B: chart patterns on intraday bars (5, 15, 30, 60 minutes)

**Verdict: no setting passes.** Over the 192-setting ZN family, Romano-Wolf rejects nothing
(Hansen SPA p 0.57, BH set empty), on ZN and on every replication contract. The five stage-2
settings (the five best by t; each had 3-15 development trades) all fail on 2019-2024. Pattern
confirmations do mark busier moments (more volume and somewhat higher volatility in the next hour),
but the direction after them does not pay at desk-v1 or desk-v2.

Run `claude-r1-20261208`, Claude (screener B, independent second build). Pre-registration:
`research/signals/PAT-2/README.md`; rules: `research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md`
sections 1-3, default parameters only. Code: `run_b.py` with `pat2b_data.py` (bars), `pat2b_detect.py`
(pivots and CP01-CP24), `pat2b_sim.py` (fills); tests `test_run_b.py`. No other PAT-2 screener
folder was read.

## Part 1. Integrity counts (written before any return was computed)

Development sessions 2010-06-07..2018-12-31 (2,203 sessions per contract), front contract by volume,
actual prices, no pattern or trade across a roll. Nothing from 2019 or later was read for this part.

What the columns mean: **detected** = shapes that met the pattern's detection rules (definitions in
ruling R19); **confirmed** = breakout closes (the catalogue's confirmation event, before any entry
filter); **eligible** = confirmations that pass every entry filter (precedence, volume, regular
session, 08:20-14:30 window, quiet windows, stop geometry and the 3 x ATR risk cap). Eligible is not
yet the trade count: one position at a time per setting is applied in the simulation.

### ZN, development: detected / confirmed / eligible by bar size

| pattern | det 5m | conf 5m | elig 5m | det 15m | conf 15m | elig 15m | det 30m | conf 30m | elig 30m | det 60m | conf 60m | elig 60m |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CP01 | 101 | 59 | 6 | 31 | 16 | 4 | 18 | 12 | 1 | 32 | 23 | 2 |
| CP02 | 74 | 37 | 2 | 32 | 17 | 0 | 17 | 11 | 0 | 32 | 23 | 1 |
| CP03 | 801 | 199 | 0 | 266 | 65 | 0 | 152 | 37 | 0 | 240 | 51 | 0 |
| CP04 | 755 | 186 | 0 | 238 | 67 | 0 | 115 | 30 | 0 | 190 | 51 | 0 |
| CP05 | 1172 | 359 | 0 | 410 | 119 | 0 | 236 | 52 | 0 | 418 | 96 | 0 |
| CP06 | 1085 | 321 | 0 | 344 | 109 | 0 | 185 | 60 | 0 | 381 | 114 | 0 |
| CP07 | 36 | 22 | 4 | 13 | 9 | 0 | 8 | 8 | 4 | 18 | 12 | 1 |
| CP08 | 38 | 29 | 9 | 10 | 6 | 0 | 6 | 4 | 2 | 22 | 16 | 3 |
| CP09 | 95 | 75 | 27 | 33 | 26 | 11 | 23 | 21 | 8 | 47 | 39 | 9 |
| CP10 | 364 | 107 | 17 | 107 | 28 | 7 | 57 | 20 | 5 | 131 | 25 | 7 |
| CP11 | 1942 | 727 | 120 | 886 | 370 | 45 | 455 | 193 | 19 | 580 | 286 | 2 |
| CP12 | 516 | 180 | 47 | 284 | 126 | 15 | 195 | 84 | 6 | 339 | 144 | 0 |
| CP13 | 172 | 102 | 34 | 62 | 42 | 12 | 38 | 26 | 8 | 87 | 58 | 9 |
| CP14 | 158 | 99 | 30 | 35 | 22 | 2 | 17 | 8 | 3 | 58 | 37 | 11 |
| CP15 | 74 | 14 | 0 | 28 | 5 | 0 | 29 | 5 | 0 | 33 | 8 | 0 |
| CP16 | 99 | 6 | 2 | 13 | 3 | 0 | 6 | 1 | 0 | 16 | 2 | 0 |
| CP17 | 7187 | 304 | 3 | 2363 | 123 | 4 | 1237 | 64 | 1 | 2158 | 82 | 1 |
| CP18 | 126 | 55 | 18 | 51 | 20 | 3 | 23 | 6 | 1 | 68 | 27 | 8 |
| CP19 | 702 | 657 | 16 | 391 | 382 | 1 | 514 | 308 | 21 | 64 | 64 | 0 |
| CP20 | 12 | 5 | 0 | 0 | 0 | 0 | 3 | 3 | 0 | 0 | 0 | 0 |
| CP21 | 6691 | 4515 | 1755 | 6691 | 3952 | 1669 | 6691 | 3559 | 1598 | 6786 | 3112 | 1971 |
| CP22 | 16301 | 5517 | 2424 | 12479 | 4166 | 1885 | 11256 | 3825 | 1729 | 10504 | 3879 | 2078 |
| CP23 | 9619 | 998 | 8 | 3553 | 427 | 14 | 1921 | 250 | 13 | 3359 | 406 | 16 |
| CP24 | 244 | 244 | 11 | 76 | 76 | 2 | 57 | 57 | 1 | 98 | 98 | 4 |

### Confirmed in development, all bar sizes together, by contract

| pattern | ZN | ZT | ZF | ZB | UB |
|---|---:|---:|---:|---:|---:|
| CP01 | 110 | 46 | 117 | 110 | 142 |
| CP02 | 88 | 39 | 95 | 102 | 128 |
| CP03 | 352 | 184 | 380 | 373 | 439 |
| CP04 | 334 | 187 | 394 | 389 | 424 |
| CP05 | 626 | 353 | 625 | 622 | 736 |
| CP06 | 604 | 343 | 640 | 684 | 773 |
| CP07 | 51 | 61 | 52 | 53 | 72 |
| CP08 | 55 | 45 | 73 | 54 | 62 |
| CP09 | 161 | 37 | 170 | 187 | 210 |
| CP10 | 180 | 123 | 183 | 201 | 253 |
| CP11 | 1576 | 415 | 1606 | 1655 | 1594 |
| CP12 | 534 | 128 | 568 | 572 | 701 |
| CP13 | 228 | 73 | 212 | 228 | 268 |
| CP14 | 166 | 92 | 244 | 228 | 257 |
| CP15 | 32 | 5 | 32 | 33 | 49 |
| CP16 | 12 | 1 | 16 | 13 | 14 |
| CP17 | 573 | 355 | 643 | 631 | 707 |
| CP18 | 108 | 73 | 68 | 80 | 94 |
| CP19 | 1411 | 1528 | 1476 | 1289 | 3593 |
| CP20 | 8 | 6 | 13 | 12 | 321 |
| CP21 | 15138 | 10162 | 15818 | 16527 | 18922 |
| CP22 | 17387 | 6925 | 18429 | 19283 | 22806 |
| CP23 | 2081 | 943 | 2244 | 2255 | 2634 |
| CP24 | 475 | 178 | 484 | 519 | 650 |

Full table (every pattern x bar x contract, with the count dropped by each entry filter): `counts.csv`.

### What the counts say (sanity)

- **Shapes are rare, as a trader would expect.** On ZN 15-minute bars there are 16 confirmed
  head-and-shoulders tops in 8.5 years, 65 double tops, 9 ascending triangles; the multi-pivot
  shapes with tight touch rules (CP07, CP08, CP15, CP16, CP20) are tens over all bar sizes. This is
  far from the 4-6 a day of the old LMW build (audit section 2.2). Breakout and level rules (CP11
  flags, CP19 gaps, CP21, CP22, CP23) give hundreds to thousands.
- **ZT has fewer shapes**: its tick is large against its range, and ZT shapes more often fail the
  ATR-scaled height rules. **UB has many more gaps and islands** (CP19, CP20), almost all from thin
  bars in 2010-2015, when UB traded little overnight and in the first minutes of RTH.
- **The 3 x ATR risk cap removes CP03-CP06 and CP15 completely.** These patterns require a depth of
  at least 3 x ATR and put the stop beyond the extreme, so the stop is always more than 3 x ATR
  from a confirmation close: 0 eligible on ZN (1 on all contracts and bar sizes together for CP03
  and CP04). With default parameters they are zero-trade settings (as K05/K06 were in wave 1), not
  failed ones. A "risk cap off" sensitivity (a catalogue alternative) is reported in Part 3 and never
  decides (ruling R9). The risk cap also removes about a third of CP01, CP23 and CP24.
- **Quiet windows remove the most confirmations** (08:00-09:00 and 09:30-10:30 every day, auction
  and FOMC afternoons): for CP21/CP22 about 40%, for CP19 gaps about 60% (most RTH gaps are at
  08:20-08:35). The volume filter removes about three quarters of flag and pennant breakouts
  (RVOL >= 1.5 is rare on a flag breakout bar).
- **Geometry plots** (`plots/CPxx_zn.png`, 24 files): ten ZN confirmations per pattern sampled with a
  fixed seed across bar sizes, bars drawn only up to the confirmation bar (no outcome shown):
  pivots (red circles), the pattern's lines (blue), the stop (orange dashes) and the breakout level
  and side (green arrow). I inspected the sheets of CP01, CP05, CP09, CP10, CP11, CP17, CP18 and
  CP19, and enlarged single examples of CP07, CP11 and CP22: necklines, triangle lines, rectangle
  edges, flag channels, bowls and level pokes sit where a chartist would draw them, and pivots sit
  on bar extremes. The other sheets were not inspected one by one. Causality is tested in code
  (`test_run_b.py`: confirmations up to bar t are identical with the later bars removed).
- **Cross-build check.** The README requires ZN confirmed counts within 25% of screener A for each
  pattern and bar size; I have not seen A's counts (independence), so this check is left to the
  reviewer. The **confirmed** columns above are the numbers to compare.

### Numbered rulings (where the catalogue or README is silent or ambiguous)

R1. **Family.** 24 patterns x 4 bar sizes x H1/H2 = 192 ZN settings; each CP entry is one setting
holding all its sub-types and both breakout sides it lists (CP01 and CP02 are separate entries as
catalogued). Quiet variant only (catalogue default; README "event quiet windows"). Romano-Wolf runs
over these 192: the intraday share of the PAT-2 family. Merging with the multi-day screens (c, d)
can only make the correction stricter.
R2. **CP21 and CP22 are included** (they are CP entries); the part-L test L3 by screeners e and f
is separate.
R3. **H2 (fade)** takes the opposite side at the same fill, uses H1's target as a stop order and
H1's stop as its limit target, with the same time stop and forced exits. If H1 has no target, H2
has no stop.
R4. **Pivots (G1).** Zigzag with k = 2 on bar highs and lows and ATR(14) through t-1. A bar that
makes a new extreme never confirms the previous one; after a confirmation the new leg's extreme is
taken over the bars after the pivot up to the confirming bar. State restarts at each contract.
R5. **Pending patterns** live from the bar on which their last pivot becomes known (confirmation on
that bar is allowed) until the earliest of: expiry E = max(3, L/2) bars (L = known bar of the last
pivot minus the first pivot bar), the bar before the next pivot becomes known (the new pivot set is
judged afresh, G7), an invalidation close, the apex. Exception: the cup (CP16) is not voided by its
own handle pivot.
R6. **Pivot counts and lines.** CP07-CP10, CP13, CP15 use the largest n in 5..9 consecutive pivots
ending at the newest that meets the shape. CP09 needs 5 touches (n >= 5), which also meets "at least
4 pivots". Lines pass through the first and last pivot of each side; a touch is within 0.25 ATR;
every pivot must touch where the catalogue asks for touches. White space: each leg covers >= 60% of
the line distance at the later pivot. Pokes: closes outside the lines from the first pivot to the
bar before the pattern is known, at most one. Lengths are measured between first and last pivot bars.
R7. Triangles and **wedges** are void at the apex (the catalogue says it for triangles; wedge lines
converge too).
R8. **Volume filter** (CP02, CP11, CP12, CP16, CP19 breakaway) is judged on the first close beyond
the boundary; a failing bar consumes the pattern (no later chase). RVOL uses the front series'
same bar-of-day median over the prior 20 sessions (at least 10), not reset at the roll (the
volume-front series stands in for the two-contract sum; entries are blocked around rolls anyway).
R9. **Risk cap literal** (stop more than 3 x ATR from the confirmation close: no trade). It makes
CP03-CP06 and CP15 untradeable with default parameters (see above). Sensitivity "cap off" is
reported, outside the family.
R10. A **fixed-price target already passed** at confirmation (CP13/CP14 first target, CP19 runaway
and exhaustion, CP22 swing target) becomes "no target" (time stop and stop only). A stop on the
wrong side of the confirmation close means no trade.
R11. **Precedence (G7)** on one bar and direction: H&S > triple > double > swing break (CP23),
judged among confirmations that pass their volume filter; the loser is not traded.
R12. **One position at a time** per pattern x bar x contract x hypothesis; signals while it is open
are ignored.
R13. **Entries**: decision at a bar close in 08:20-14:30 New York (inclusive), outside every quiet
window [start, end); regular sessions only (>= 300 RTH minutes and trading at 14:50 or later); no
entry from two sessions before the volume roll through the roll session. Quiet windows (wave-1
reading, which the catalogue says the default follows): 08:00-09:00 and 09:30-10:30 every session;
12:30-13:30 on every note and bond auction date in `treasury_auctions_notes_bonds.csv`; on FOMC
days from min(13:30, statement - 30 minutes) to the close. The BLS file is loaded but adds nothing
to the daily windows.
R14. **Fills**: entries and time stops at the close of the one-minute bar starting at the decision
time; forced exits (14:55 or a window start) at the price at that minute. Stops fill at the worse of
the level and the minute's open plus one tick; targets need a trade-through by one tick; stop first
if both in one minute. The stop level already includes the catalogue's one tick beyond the structure.
R15. **Ticks** by contract from the data (the coarsest of 1, 2 or 4 catalogue ticks on whose grid
every price lies): ZT trades on 1/128 in development, the others as the catalogue.
R16. **Duration proxies**: batch 7 (ZF 4.4, ZN 6.3, ZB 15, UB 22); ZT 1.9 (`ustalpha.book.mtm_sources`).
R17. **Bars**: 5, 15, 30 minutes on the RTH 08:20 grid (the last 15- and 30-minute bars are stubs to
15:00); 60 minutes on the all-hours 18:00 grid. A bar is known at its nominal close time.
R18. **Pattern readings.** CP01/02: neckline through the troughs at their pivot bars; prior trend
over L bars before the left shoulder. CP11/12: pole from the last confirmed opposite pivot to the
leg's extreme (running or confirmed) as of t-1; flag = bars after the pole end through t-1 (4-15);
OLS lines on flag highs and lows; flag: slopes parallel (within 30% of the larger, or both within
0.05 ATR a bar of zero) and mean slope at most +0.05 ATR a bar toward the pole; pennant: upper slope
< 0 < lower slope and falling bar range (the pivot route is not used); one trade per pole. CP16:
handle 3 bars to cup/4, handle low >= cup bottom + depth/2. CP17: lip = confirmed pivot, judged at
its first close beyond the lip (and, for rounding tops, at closes beyond the dome's extreme);
quadratic fit on closes from the lip to t-1, 30-126 bars; most recent valid lip wins; stop = last
confirmed opposite pivot in the right half, none means no trade. CP18: trendline through the last
two rising lows with >= 3 consecutive lows touching; channel line through the highest high since
the first touching low, >= 2 highs touching; mode A. CP19: bar gaps on each series (on RTH series
the first bar of a session against the previous session's last RTH bar is the RTH gap); breakaway =
20-bar range <= 3 ATR and a close above it (target range high + range); runaway = Donchian(20)
close break in the last 10 bars and a breakaway or a close above the last swing high in the last 20
bars (Bulkowski's measuring target from the last swing low); exhaustion = close >= SMA20 + 3 ATR on
the bar before, or a second same-direction gap within 20 bars, faded on a close back across the gap
within 5 bars (target the last swing low before the gap); time stop 20 bars for all three. CP20:
island of 1-10 bars after the most recent gap, second gap below the whole island, shared zone >= 1
tick, prior trend = close before gap 1 above the close 20 bars earlier. CP21: prior RTH, prior
Globex day, prior completed ISO week (RTH) and overnight (18:00-08:19) highs are broken upward and
lows downward, round numbers both ways; first close beyond in the session's RTH bars with the RTH
open on the near side; several levels on one bar: the one nearest the close. CP22: pokes of the same
levels (nearest round level below the poke high) on RTH bars, and of the latest confirmed swing pivot
at least 5 bars old on any bar; previous close on the near side; first poke per level per session;
close back inside on the poke bar or the next 3, excursion <= 1 ATR. CP23: last four pivots,
time stop 2 x the bars between the last two pivots (6-78). CP24: parents CP01-CP10, CP13-CP15 (all
their confirmations); bust = close beyond the opposite side within L bars before the move reaches
0.5 x height; stop = post-breakout extreme; target opposite level +/- height.
R19. **"Detected"** = pivot sets meeting the shape (pivot patterns); poles with a valid flag at some
bar (CP11/12); valid cups (CP16); lips reaching an evaluation (CP17); typed gaps (CP19); valid
islands (CP20); first touches of fresh levels (CP21); pokes (CP22); busts (CP24).
R20. **Daily series**: every session in the sample with data, flat days 0; trades booked on their
session (all intraday); desk-v1 = two orders at USD 3k DV01 per trade.
R21. **Stage-2 statistics**: floored t = mean / max(iid, Newey-West lag 5, 10, 21) standard error
(as batches 18b and 19c); Holm across the stage-2 settings on one-sided normal p at the t = 2.0
level; replication = the same setting's pooled 2019-2024 daily net mean > 0 on at least one of
ZT, ZF, ZB, UB.
R22. **Diagnostics** (ZN development): events = confirmations in regular, non-roll sessions whose
decision time lies in 08:20-14:30 (amended before any diagnostic was read: the first draft used
fully eligible entries, which leaves CP03-CP06 with no events because of the risk cap; volume,
quiet-window, precedence and risk-cap filters are not applied, since the test is about the pattern,
not the trade); returns signed by the H1 direction from the fill price; unconditional = returns
at the same minute of day on 50 random development sessions per event, signed the same way; 1 day =
same minute next session, same contract; post-confirmation volatility = root of the summed squared
one-minute log returns over the next 60 minutes against the median of the prior 20 sessions at the
same minutes; volume likewise.

## Part 2. Stage 1: development 2010-06-07..2018-12-31

Daily net series over 2,203 sessions (flat days 0), desk-v1 at USD 3k DV01, Newey-West t (lag 5),
stationary bootstrap (mean block 5 sessions, 2,000 draws, seed 20261207), as batch 7.

| contract | settings | with a trade | RW rejections (5%) | BH q <= 0.10 | SPA p (best) | best setting | t >= 2 | t <= -2 |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| ZN (decides) | 192 | 126 | 0 | 0 | 0.565 | H2-CP12 15m | 2 | 17 |
| ZT | 192 | 102 | 0 | 0 | 0.593 | H2-CP11 5m | 1 | 17 |
| ZF | 192 | 136 | 0 | 0 | 0.574 | H2-CP19 30m | 2 | 18 |
| ZB | 192 | 124 | 0 | 0 | 0.950 | H1-CP14 60m | 0 | 15 |
| UB | 192 | 134 | 0 | 0 | 0.948 | H1-CP10 60m | 0 | 23 |

- **Few trades.** ZN has 28,625 development trades over the 126 settings that trade, but 27,349
  of them are the level rules CP21 and CP22. Only 26 ZN settings have 30 trades or more. Chart
  shapes proper (CP01-CP18, CP20, CP24) give 0-186 trades per pattern over all four bar sizes
  together, because the shapes are rare (Part 1) and the quiet windows, the 08:20-14:30 window and
  the risk cap remove most confirmations.
- **The level rules lose before cost, in both directions.** CP21 and CP22 on ZN: H1 gross -0.04 to
  -0.15 bp a trade on every bar size (gross t -1.1 to -7.6); H2 gross -0.08 to +0.04. Both sides
  pay the stop rule (worse of the stop and the minute's open, plus one tick; a ZN tick is about
  0.2 bp of yield), so a fade is not the mirror image of a follow.
- **Pooled gross by pattern on ZN** (all bar sizes, bp a trade): H1 CP13 +0.31 (63 trades) and
  CP14 +0.21 (46) are the only H1 rows above +0.05 with more than 20 trades; H2 CP12 +0.27 (68) and
  CP09 +0.15 (55) for the fades. None is close to a family-level result.
- **Five best ZN settings by development net t** (they go to stage 2 by the README rule, because
  Romano-Wolf rejects nothing):

| setting | trades | gross bp/trade | net bp/trade (desk-v1) | net bp/trade (desk-v2) | daily net t (v1 / v2) | RW p |
|---|---:|---:|---:|---:|---:|---:|
| H2-CP12 ZN 15m (fade pennants) | 15 | +0.59 | +0.54 | +0.57 | 2.39 / 2.48 | 0.61 |
| H2-CP09 ZN 30m (fade symmetrical triangles) | 8 | +1.16 | +1.11 | +1.14 | 2.10 / 2.13 | 0.83 |
| H2-CP13 ZN 60m (fade rising wedge breakouts) | 9 | +0.28 | +0.23 | +0.26 | 1.51 / 1.67 | 1.00 |
| H2-CP01 ZN 15m (fade head-and-shoulders top) | 4 | +2.04 | +1.99 | +2.02 | 1.51 / 1.52 | 1.00 |
| H2-CP17 ZN 5m (fade rounding bottom/top) | 3 | +0.45 | +0.40 | +0.43 | 1.48 / 1.51 | 1.00 |

  With 3-15 trades in 8.5 years these t values rest on a handful of days. All five are H2 (fade).
- **desk-v2** (reported, cannot decide): no ZN setting reaches a family rejection; 2 settings have
  daily net t >= 2 at desk-v2 (the same two as at desk-v1). The lower cost cannot help the large
  rules (CP21, CP22), whose gross is already negative.
- **Sensitivity, risk cap off** (catalogue alternative, outside the family, never decides): the
  zero-trade settings CP03-CP06 and CP15 then trade 1-107 times per ZN setting; gross -0.61 to
  +0.57 bp; the best daily net t is 1.77 (H2-CP06 60m, fade triple-bottom breakouts, 53 trades)
  and the worst -2.23 (its H1 mirror). Nothing here would change the verdict.

## Part 3. Stage 2: 2019-2022 (validation) and 2023-2024 (recent), read once

Read once on 2026-12-08, only for the five frozen stage-2 settings (list stored in `results.json`
before the read; the runner refuses a second read). The same code over 2010-2024 reproduces each
setting's development trade count exactly (4, 8, 15, 9, 3). ZN decides; desk-v1 net.

| setting | 2019-22 trades / net bp a trade | 2023-24 trades / net bp a trade | pooled 2019-24 trades / floored t | gates failed | verdict |
|---|---|---|---|---|---|
| H2-CP01 ZN 15m | 0 / - | 1 / +1.29 | 1 / 1.00 | t (Holm), 2019-22 not > 0 | fail |
| H2-CP09 ZN 30m | 3 / +2.59 | 0 / - | 3 / 1.01 | t (Holm), 2023-24 not > 0 | fail |
| H2-CP12 ZN 15m | 8 / -0.34 | 2 / +0.22 | 10 / -0.29 | mean, t, 2019-22, 3x gross | fail |
| H2-CP13 ZN 60m | 3 / +0.21 | 2 / -0.72 | 5 / -0.54 | mean, t, 2023-24, 3x gross | fail |
| H2-CP17 ZN 5m | 2 / +0.05 | 0 / - | 2 / 0.24 | t, 2023-24, 3x gross | fail |

Replication (pooled 2019-24 mean > 0 on another contract) is met by all five (one to four of ZT,
ZF, ZB, UB, each on 1-12 trades), but no setting comes near the t gate on any contract. desk-v2
net does not change a single gate (the t gate is far away). **No PAT-2 intraday setting passes
stage 2.** The stage-2 test has little power: these settings trade 1-10 times in six years.

## Part 4. Diagnostics (ZN development; direction need not pay)

Lo-Mamaysky-Wang test: two-sample Kolmogorov-Smirnov of the signed return after confirmation
against signed returns at the same minute of day on random sessions, at 15 minutes, 1 hour and 1
day, for every pattern x bar size with at least 10 events (74 cells, 222 tests).

- **36 of 222 tests reject at 5% and 17 at 1%** (about 11 and 2 expected by chance). The 1%
  rejections are mostly the level rules (CP21 and CP22 at 15 minutes and 1 hour on all bar sizes),
  plus CP03 and CP24 (5m, 1 day), CP03 (15m, 1 day) and CP11 (15m 1 hour, 30m 1 day). For CP21/CP22
  the conditional mean is within +/-0.03 bp of zero and the difference is in the spread (standard
  deviation 1.1-1.2 times the unconditional): **levels mark more volatile moments, not a
  direction.** The rejections for small cells (tens of events) are not stable across bar sizes or
  horizons.
- **Volatility in the hour after confirmation** against the median of the prior 20 sessions at the
  same minutes: median ratio 1.04 (cells range 0.95-1.16), above 1 in 67 of 74 cells; significant
  (Wilcoxon p below 1%) on every bar size for CP17, CP21, CP22 and CP23, and on 5-minute bars for
  CP05, CP06, CP11, CP12, CP24.
- **Volume in the hour after confirmation**: median ratio 1.16 (0.94-1.53), above 1 in 70 of 74
  cells; strongest for CP17 (rounding patterns, 1.22-1.36), CP21 (1.12-1.23), CP23 (1.18-1.29) and
  the rare triangles and broadening patterns (1.2-1.5, few events).
- Reading: confirmations come with extra trading and a little extra volatility, as the owner's
  "many traders act on them" view predicts, but the price path after them is not tilted in either
  direction enough to pay a desk round trip. This matches waves 1-2 and the literature (breakout
  pushes are small and partly reversed).

## Part 5. Files, reproduction, limits

- `counts.csv` (Part 1, with the count each entry filter drops), `plots/CP01_zn.png` ..
  `plots/CP24_zn.png` (CP20 has a sheet with its 8 ZN confirmations), `results.json` (every
  setting's development statistics on all five contracts with sub-periods, validation MDE, exit
  mix, RW p, BH q; family tests; the cap-off sensitivity on ZN; stage 2 by contract and window;
  diagnostics), `trials.jsonl` (5,702 rows, run `claude-r1-20261208`; every setting is logged,
  zero-trade settings as n = 0; ZN settings carry n, gross, net, daily mean, t, gross t and RW p;
  replication contracts n, gross, net and t; desk-v2 rows give net values only).
- Reproduce: `USTALPHA_DATA_DIR=<data> PAT2B_DESK_V2_BP=<private> uv run --locked python
  research/signals/PAT-2/claude_b/run_b.py counts | stage1 | stage2 | diag | trials`
  (`stage2-dry` runs the stage-2 code on development only). The desk-v2 cost is read from the
  environment and written nowhere. Tests: `uv run --locked pytest
  research/signals/PAT-2/claude_b/test_run_b.py` (14 tests: ATR, tick, zigzag dating, causality of
  the pivot patterns under truncation, a known head-and-shoulders, stop and target fills, H2
  mirror, forced exits, entry window and risk cap, precedence, floored t and Holm).
- Code hash: `results.json` keeps the hash of the code that ran stage 1 and the hash after
  lint-only edits (`code_sha256_final`, used in `trials.jsonl`); all 192 ZN development settings
  were re-simulated with the final code and are identical.
- Limits: (1) the cross-build 25% count check with screener A is still to be done by the
  reviewer; (2) the 3 x ATR risk cap, read literally, makes five patterns untradeable: a design
  issue in the catalogue defaults, reported, not tuned; (3) the stage-2 settings were chosen by t on
  3-15 trades, so stage 2 tests noise; (4) many rulings (R1-R22) are readings; any of them could
  change counts by more than 25% against the other build.
