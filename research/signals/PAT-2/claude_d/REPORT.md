# PAT-2 screener D (Claude, run `claude-r1-20261208`): chart patterns on 2-hour, 4-hour and daily bars

Second independent build of the multi-day part of PAT-2 (`research/signals/PAT-2/README.md`), from
the README and sections 1-3 of
`research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md` (default parameters only).
No other PAT-2 screener folder was read. Code: `run_d.py` (stages), `pat2d_data.py` (data, bars,
clock), `pat2d_detect.py` (zigzag and CP01-CP24), `pat2d_sim.py` (fills and daily P&L); tests in
`test_run_d.py` (21 known-answer and causality tests).

Order of work, as the README requires: sections 1 and 2 below (rulings, integrity counts and the
geometry plots) were written from the `counts` stage, which computes no return, before stage 1 was
run. Timestamps are in `results.json` (`counts_stage.written_at`, `stage1.written_at`,
`stage2.started_at`).

## 1. Rulings where the texts are silent or ambiguous (fixed before any return)

Data and clock

- **R1 Data.** One-minute bars of the front contract only (`rolls_volume.parquet` `front_id`, the
  volume leader) for ZN (decides), ZT, ZF, ZB, UB. Stage 1 reads sessions 2010-06-07..2018-12-31 and
  nothing later. Stage 2 reads sessions 2018-01-01..2024-12-31 (2018 only as lookback for patterns
  running into 2019; trades start 2019-01-01). Nothing dated 2025 or later is opened (the loader
  refuses it; tested). Minutes starting at or after 17:00 New York are dropped (a few a year).
- **R2 Session.** A Globex session d runs from 18:00 New York on d-1 to 17:00 on d.
- **R3 Bars.** 2-hour and 4-hour bars are anchored at 18:00, all hours; the last bar of a session is a
  stub ending at 17:00 (2h: 16:00-17:00; 4h: 14:00-17:00). A bar is known at its scheduled end. The
  daily bar of session d holds the minutes that start before 15:00 on d and is known at the 15:00
  mark (TA-3); the 15:00-17:00 minutes belong to no daily bar, because a daily high and low through
  17:00 would contain prices after a 15:00 decision.
- **R4 Ticks.** ZF 1/128, ZN 1/64, ZB and UB 1/32 point. ZT is 1/128 before 2019-01-14 and 1/256
  from then: the outright price grid in our data changes on that date (checked on prices, no return
  involved), so the ZT tick is looked up by date (PROCESS 2b).
- **R5 Entry clock.** Catalogue 3.3's first bullet ("entries only at decision times inside
  08:20-14:30") is read as applying to every book. 2-hour bars then decide at the 10:00, 12:00 and
  14:00 closes; 4-hour bars at 10:00 and 14:00. Daily bars decide at the 15:00 mark (the
  catalogue's table in 3.2 and TA-3); the 14:30 limit would forbid every daily entry, so the daily
  mark is exempt. The quiet windows block entries (08:00-09:00 and 09:30-10:30 every day,
  12:30-13:30 on coupon-auction days, FOMC days from the earlier of 13:30 and 30 minutes before the
  statement to the end of the day). So the 10:00 closes never enter: the multi-day book enters at
  12:00 and 14:00 (2h), 14:00 (4h) and 15:00 (daily), and not at 14:00 or 15:00 on FOMC days.
  Positions are held through events and overnight (3.3). The trigger-timeframe alternative is not
  used (it is an alternative).
- **R6 Variant.** The README registers the event rule on entries for the multi-day book; the "all"
  variant (catalogue 3.5 is "a suggestion") is not run. The ZN family is 24 patterns x 3 bar sizes x
  2 hypotheses = 144 settings.
- **R7 Skips.** No entries on early-close or holiday sessions (last minute starts before 16:00), on
  the last two sessions of a front contract or on the first session of the next (3.3). Roll dates
  are treated as a known calendar (they follow the notice calendar within days).
- **R8 Segments.** Each run of sessions with one front contract is a segment. ATR, zigzag and every
  pattern state restart in each segment ("no pattern across a roll"). On daily bars a segment is
  about 63 sessions and ATR(14) needs 14 of them, so daily patterns longer than about 45 bars cannot
  form. This is the registered rule, not a bug.
- **R9 Relative volume.** `RVOL = V / median(V of the same bar slot over the prior 20 sessions)`,
  today excluded, on the front series (volume only, across rolls). Entries near rolls are blocked
  anyway (R7).

Common machinery

- **R10 Zigzag.** At bar t the reversal test compares bar t's low (high) with the running extreme
  through t-1, using `A[t]` (ATR of bar t-1) and `k = 2`; only if it does not reverse does bar t
  extend the extreme. The state is undetermined until the first reversal; if both sides reverse on
  one bar, the earlier extreme is confirmed. A pivot is usable from its confirmation bar on.
- **R11 ATR.** Wilder ATR(14) on the segment's bars; first defined at the 15th bar.
- **R12 Candidate life.** A pivot pattern is built on the bar that confirms its last pivot and may
  confirm on that same bar. Any new pivot voids pending pivot patterns and the new pivot set is
  evaluated afresh (G7), except the cup with handle, which only a new pivot of the rim kind voids
  (the handle low is normally confirmed before the breakout). Expiry: `max(3, floor(L0/2))` bars
  after the last pivot's confirmation, `L0` = that bar minus the first pivot's extreme bar.
  Triangles and wedges are also void after the apex.
- **R13 Filters.** Confirmation: a close beyond the boundary by one tick. Targets fill only on a trade
  through by one tick.
- **R14 Precedence (G7).** Only the chain G7 names: CP01/CP02 > CP05/CP06 > CP03/CP04 > CP23, same bar
  and direction. Other patterns are separate settings and may trade the same bar.
- **R15 Time stops.** `L` = confirmation bar minus the first pivot's extreme bar, at least 6, at most
  78 bars (daily: at most 20, catalogue 3.4). CP11/CP12: pole start to confirmation. CP19: 20 bars.
  CP21/CP22: 12 bars. CP23: twice the bars between the last two pivots.

Patterns

- **R16 Boundary patterns (CP07-CP10, CP13-CP15).** From the last 9 down to 5 consecutive pivots, the
  largest window that meets every rule. Lines run through the first and last pivot of each kind; a
  pivot touches its line within 0.25 ATR. White space is checked at the end of each leg. Pokes are
  closes strictly outside the lines from the first pivot to the creation bar (at most one). CP15 has
  no length in its entry: G8's 10-63 bars is used.
- **R17 Wedges.** CP13 and CP14 are void after the apex, as triangles ("traps as CP07").
- **R18 Prior trend.** Time symmetry of H&S: no gap between pivots above 2.2 times the mean gap.
  Prior trend: the extreme over the L bars before the first pivot inside the segment; a pattern
  starting at the segment's first bar has no prior trend and is not detected (CP01-CP06).
- **R19 Channels (CP18).** Exactly the last three trend pivots (lows for an up channel), the line
  through the last two, the third within 0.25 ATR of it; the channel line is parallel through the
  extreme opposite pivot since the first trend pivot and at least two opposite pivots touch it. Mode
  A only. Stop: the last opposite pivot plus a tick; target: the channel width from the break.
- **R20 Cup with handle (CP16).** Rims and bottom are three consecutive pivots. Handle bars run from
  the right rim plus one to t-1: 3 to cup/4 bars; any handle low below the cup's half depth voids it.
  Stop: the handle low minus a tick. The inverted cup is the mirror and pooled in CP16. One pending
  cup at a time (the most recent).
- **R21 Rounding (CP17).** Evaluated only on the first close beyond a lip since the lip; the lip is the
  most recent confirmed pivot that fits; the bowl is the closes from the lip to t-1. Stop: the last
  confirmed opposite pivot in the bowl's right half; if none, the signal is not traded. Rounding tops
  are two-way: down on a close below the left lip, up on a close above the dome's high. Pooled.
- **R22 Gaps (CP19).** A gap is a bar whose low is above the prior bar's high (mirror), on the 2h, 4h
  or daily series itself (mostly the 18:00 reopen). Types, in this order: breakaway (20-bar range at
  most 3 ATR and the close beyond it), exhaustion (gap-bar close at least 3 ATR beyond the 20-bar SMA
  of closes, or a second gap the same way within 20 bars), runaway (a close beyond the 20-bar
  Donchian channel in the last 10 bars, plus a breakaway gap or a close beyond the previous
  same-kind pivot in the last 20 bars, and a range above 3 ATR), else common (not traded). Breakaway
  target: range edge plus range height; runaway target: gap centre plus the distance from the last
  opposite pivot to the centre; exhaustion is faded on a close back across the prior bar's extreme
  within 5 bars, stop beyond the post-gap extreme, target the last opposite pivot before the gap.
  Volume filter on breakaways only. CP19's "detected" = typed gap bars plus exhaustion fills.
- **R23 Islands (CP20).** Island of 1-10 bars; the two gap zones overlap by at least one tick; prior
  trend: the close before gap 1 at least the island height above the lowest low of the 11 bars
  before (mirror). Time stop: island length plus one, at least 6.
- **R24 Key levels (CP21).** Prior session RTH (08:20-15:00) high and low, prior Globex session high
  and low, prior ISO week's RTH high and low, today's overnight (18:00-08:19) high and low from 08:20
  on, and the round grid (ZT 1/8, ZF 1/4, ZN 1/2, ZB and UB 1 point). A level from another contract is
  not used. A level above the session's first open is an upside level, below it a downside level.
  The first close beyond a level consumes it for the session, also outside the entry window. Several
  levels at once: one trade at the level nearest the close. Stop 1.0 ATR back through the level;
  target 2R from the close.
- **R25 Failed breakouts (CP22).** Setups: CP21's still-fresh levels with the previous close on the
  near side, round levels between the previous close (or open) and the poke, and the most recent
  confirmed pivot whose extreme is at least 5 bars old. The poke bar is bar 0 of K = 3; an excursion
  above 1.0 ATR or a close beyond by a tick kills the setup; a close back inside by a tick confirms.
  Several at once: the level nearest the close. Stop: the excursion extreme plus a tick; target: the
  last confirmed opposite pivot. One setup per level per session (per pivot).
- **R26 Swing structure (CP23).** The last four pivots hold two highs and two lows; both rising is an
  uptrend state (a close below the last low sells), both falling a downtrend state.
- **R27 Busted patterns (CP24).** Parents: confirmed CP01-CP10 and CP13-CP15 (after precedence),
  traded or not. Within the parent's length L, a move of 0.5 Ht from the breakout level kills the
  bust; a close beyond the parent's opposite side (head, highest peak, opposite line or edge) by a
  tick confirms. Stop beyond the post-breakout extreme; target the opposite side plus Ht. Pooled.
- **R28 Flags and pennants (CP11, CP12).** Pole start: the last confirmed pivot. Pole end: the running
  extreme of the current zigzag leg, frozen after 4 bars without a new extreme; pole at most 15 bars
  and at least 4 ATR. Flag lines are OLS fits on the flag bars (pole end + 1 to t-1); "flat" is a
  slope within 0.05 ATR per bar; "tight" is no flag close outside the fitted lines; flag height at
  most half the pole. A new extreme beyond the pole end, a retracement above 50% or a close beyond
  the flag's far extreme ends the pole. Pennants use converging OLS lines (upper slope < 0 < lower
  slope) and a falling bar range: with `k = 2` there are almost never 4 pivots inside 15 bars.
  Volume filter on for both. Bull and bear pooled.
- **R29 Counting.** "Detected" = candidates built (pivot patterns), first valid flag or pennant shape
  per pole, typed gaps, islands, failed-breakout setups, CP24 parents watched; for CP17 and CP21
  detection and confirmation coincide. "Confirmed" = a close beyond the boundary (after precedence).

Trading and accounting

- **R30 Entry fill.** The close of the first minute that starts at or after the confirmation bar's
  close (skip if none within 30 minutes).
- **R31 Stops and targets** run on one-minute bars from the minute after the fill. Stop: the minute
  trades at or through it; fill at the worse of the stop and the minute's open, plus one tick. Target:
  fill at the target when the minute trades through it by one tick. Both in one minute: the stop.
- **R32 Time stop** fills like an entry after the close of bar `t + L`. Forced exit at the 15:00 mark
  of the contract's last front session (roll) or of the window's last session.
- **R33 Risk cap.** The structural stop must lie on the losing side within 3 ATR of the confirmation
  close; a target already passed at that close is not traded.
- **R34 Consequence of R33.** Double and triple tops and bottoms (CP03-CP06) can never trade: the
  minimum depth of 3 ATR puts the stop beyond the highest peak more than 3 ATR from any close below
  the valley (tested). Reported, not altered: the cap and the minimum size are both defaults.
- **R35 One position at a time** per setting (pattern x bar x contract x hypothesis).
- **R36 H2 (fade).** The opposite side, H1's target as its stop and H1's stop as its target, the same
  time stop and forced exits, its own one-position rule.
- **R37 P&L.** Yield bp per USD 3k DV01 unit: side x price change x yield bp per point (GSW DV01 dated
  before the entry session, RISK-1). Marked at every 15:00 mark; each piece booked on the session of
  its end minute; one order at entry and one at exit, each charged on its session.
- **R38 Costs.** desk-v1 at USD 3k DV01 per order decides. desk-v2 (a flat per-order cost on every
  contract) is supplied at run time, never written, and reported beside desk-v1.

Statistics and decision

- **R39 Daily series.** Calendar = sessions with a 15:00 mark in the window; flat days are zero. t =
  Newey-West lag 10; floored t = mean / max(iid SE, NW lag 10, NW lag 21) (batch 19c).
- **R40 Family test.** Romano-Wolf stepdown on the ZN family of 144 settings at desk-v1, stationary
  bootstrap (mean block 10 sessions, 2,000 draws, seed 20261208), studentised with NW lag 10
  (`ustalpha.ta.stats.family_test`); settings without trades have no t and are left out. Hansen SPA
  and BH q from the same call; the same test on each replication contract (reported). The README's
  family is the whole PAT-2 family including the intraday screens; this screener tests only its
  multi-day part. `run_d.py stage1 --dump-daily <path outside the repo>` writes the ZN daily matrix
  for the family-wide test at the merge.
- **R41 Stage-2 selection.** ZN settings rejected by Romano-Wolf at 5%, plus the five best ZN settings
  by development net NW t (desk-v1).
- **R42 Stage 2.** One run, refused a second time and refused if the code changed after stage 1. The
  detector runs every pattern internally (precedence and CP24 need them); only the stage-2 settings
  are simulated and recorded. Pass: pooled 2019-2024 ZN daily net mean > 0; floored t >= 2.0 and
  Holm-adjusted one-sided p <= 0.05 across the stage-2 settings; daily net mean positive in both
  2019-2022 and 2023-2024; gross per trade >= 3 times the desk-v1 round trip; at least one of ZT, ZF,
  ZB, UB with a positive pooled daily net mean. The 25% count agreement with screener C is checked at
  the merge.
- **R43 Diagnostics (ZN, development, all confirmed signals).** Lo-Mamaysky-Wang: returns from the
  fill minute to the same clock time 1 and 5 sessions later (same contract), standardised by the
  mean and SD of all bars of the same slot; up and down confirmations against all standardised
  unconditional returns, two-sample Kolmogorov-Smirnov. Volatility: |1-session return| over the
  slot's mean. Volume: mean RVOL of the next three bars over the slot's mean.
- **R44 Trials.** `candidate_id` = `PAT-2/<H1|H2>/<CP>-<bar>-<root>`; stage-2 rows carry sample
  `validation` with a note that they pool 2019-2024.

## 2. Integrity counts (development 2010-06-07..2018-12-31, before any return)

Full table per pattern, bar size and contract: `counts.csv` (detected, confirmed, superseded,
long/short, and why confirmed patterns cannot be entered). ZN, `detected / confirmed / entry
candidates` (entry candidates pass the clock, volume, stop, risk-cap and target checks; the
one-position rule comes later):

| pattern | 2h | 4h | daily |
|---|---|---|---|
| CP01 H&S top | 28 / 16 / 3 | 10 / 5 / 1 | 0 / 0 / 0 |
| CP02 inverse H&S | 18 / 12 / 1 | 13 / 11 / 0 | 0 / 0 / 0 |
| CP03 double top | 153 / 22 / 0 | 51 / 7 / 0 | 6 / 1 / 0 |
| CP04 double bottom | 107 / 22 / 0 | 41 / 5 / 0 | 3 / 2 / 0 |
| CP05 triple top | 256 / 63 / 0 | 141 / 33 / 0 | 3 / 0 / 0 |
| CP06 triple bottom | 190 / 61 / 0 | 78 / 26 / 0 | 3 / 0 / 0 |
| CP07 ascending triangle | 17 / 10 / 3 | 5 / 3 / 0 | 1 / 1 / 0 |
| CP08 descending triangle | 8 / 6 / 0 | 9 / 5 / 0 | 0 / 0 / 0 |
| CP09 symmetrical triangle | 32 / 23 / 7 | 12 / 8 / 2 | 1 / 1 / 0 |
| CP10 rectangle | 66 / 20 / 2 | 25 / 7 / 0 | 1 / 0 / 0 |
| CP11 flag | 104 / 46 / 0 | 27 / 17 / 0 | 5 / 4 / 0 |
| CP12 pennant | 77 / 38 / 0 | 19 / 8 / 0 | 2 / 2 / 0 |
| CP13 rising wedge | 38 / 21 / 2 | 22 / 13 / 1 | 1 / 0 / 0 |
| CP14 falling wedge | 34 / 20 / 0 | 11 / 6 / 0 | 0 / 0 / 0 |
| CP15 broadening | 15 / 1 / 0 | 14 / 3 / 0 | 0 / 0 / 0 |
| CP16 cup with handle | 5 / 1 / 0 | 1 / 1 / 0 | 0 / 0 / 0 |
| CP17 rounding | 42 / 42 / 0 | 16 / 16 / 0 | 0 / 0 / 0 |
| CP18 channel break | 19 / 11 / 1 | 11 / 5 / 1 | 1 / 0 / 0 |
| CP19 gaps | 134 / 15 / 0 | 51 / 5 / 1 | 19 / 2 / 2 |
| CP20 island | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| CP21 key-level break | 4,591 / 4,591 / 949 | 3,809 / 3,809 / 732 | 1,306 / 1,306 / 1,199 |
| CP22 failed breakout | 10,335 / 3,112 / 576 | 9,950 / 2,939 / 490 | 7,687 / 1,354 / 831 |
| CP23 swing break | 1,904 / 207 / 7 | 904 / 112 / 8 | 67 / 9 / 1 |
| CP24 busted pattern | 297 / 47 / 5 | 132 / 16 / 0 | 5 / 0 / 0 |

Confirmed patterns, all bar sizes, by contract: ZN 18,149; ZF 18,616; ZB 18,726; UB 20,919; ZT 11,941
(entry candidates 4,825; 4,987; 5,168; 5,487; 3,730). Of the 18,149 ZN confirmations, 12,674 fall
outside the entry clock (R5), 19 fail the volume filter, 259 have no stop or target (CP22 without an
opposite pivot, CP17 without a right-half pivot), 194 are risk-capped and 178 have passed their target.

What the counts say before any return:

- **The classic shapes are rare and almost never tradable on these bars.** Across 2h, 4h and daily
  bars ZN confirms 21 head-and-shoulders tops, 23 inverse, 59 double and 183 triple tops and bottoms
  in eight and a half years, and the entry clock (R5) leaves a few percent of them. CP03-CP06 have
  zero entry candidates by construction (R34). On daily bars the roll reset (R8) leaves almost
  nothing. **Every classic-pattern setting except CP21, CP22 and CP23 has fewer than ten ZN
  development entry candidates per bar size: untestable here, not failed.** Only CP21 (key-level
  breakouts), CP22 (failed breakouts) and, thinly, CP23 carry real samples.
- CP20 (islands) never occurs on ZN, ZF, ZB or ZT; UB has 122, from thin early-UB trading that leaves
  gaps between 2-hour bars (UB also has 323 CP19 confirmations against 10-24 elsewhere). A data
  feature, reported.
- Sub-types on ZN 2h: CP19 gaps 1 breakaway, 7 runaway, 26 exhaustion (7 filled), 93 common; CP23
  1,023 up-states and 881 down-states; CP17 15 bottoms and 27 tops; CP16 3 cups and 2 inverted
  (`results.json`, `counts_stage.sub_type_detections`).

Geometry plots: `plots/geometry_CP01.png` .. `geometry_CP24.png`, ten randomly drawn ZN development
confirmations per pattern (seed 20261208, pooled over bar sizes; fewer when fewer exist: CP15 4,
CP16 2, CP20 none), drawn only up to the confirmation bar: bars, pivots (blue), lines (orange), the
breakout level (dotted), the confirmation close (red triangle), stop (red) and target (green). They
were checked by eye before stage 1: head-and-shoulders show a higher head over a sloping neckline,
triangles and wedges touch both lines, flags are short counter-sloped channels after a steep pole,
rounding patterns are bowls and domes, channels are parallel, busts close beyond the parent's
opposite side. No coding error was found.

## 3. Results

Units: yield bp per trade at USD 3k DV01; t = Newey-West (lag 10) t of the daily net series; net at
desk-v1 unless stated. Full per-setting statistics for all five contracts are in `results.json`
(`stage1.settings`, `stage2.results`); every number is in `trials.jsonl` (3,762 rows).

### 3.1 Stage 1, development 2010-06-07..2018-12-31 (stage 1 ran after sections 1-2)

- **Family test (ZN, 144 settings, desk-v1).** 46 settings have trades. Romano-Wolf rejects **none**;
  Hansen SPA p = 0.94 (best CP13-2h-H1); no BH q <= 0.10. At desk-v2 also none (SPA p 0.94). The
  replication contracts give the same answer: Romano-Wolf rejects nothing on ZT, ZF, ZB or UB (SPA p
  0.95, 0.93, 0.62, 0.78).
- **Sample.** Only 12 ZN settings have 10 or more trades, and they are exactly CP21, CP22 (both
  hypotheses, three bar sizes) - all with 250-810 trades. Every other setting has 0-8 trades (98 of
  144 have none): the classic patterns are untestable on this book (section 2, R5, R8, R34).
- **CP21 key-level breakouts lose when followed.** H1 gross per trade on ZN: 2h -0.29 (807 trades,
  net t -2.65), 4h -0.44 (595, t -2.63), daily -0.16 (253, t -0.28). The 2h follow loses on all five
  contracts (net t -2.1 to -3.8) and in all three sub-periods on ZN (2010-12 t -2.3, 2013-15 -0.2,
  2016-18 -2.0). Fading them (H2) does not pay either: ZN 2h gross +0.03 (t -0.17), 4h +0.18
  (t 0.66), daily -0.11. Much of the H1 loss is friction the fade also pays: 54% of 2h H1 trades end
  at the stop, which fills a tick beyond the worse of the stop and the minute's open (R31).
- **CP22 failed breakouts.** Following the failure (H1, the practitioner trade) loses: ZN 2h gross
  -0.23 (554 trades, t -2.11), 4h -0.22 (t -1.44), daily -0.34 (t -0.92); it is negative on every
  contract at 2h and 4h. H2 is about zero (ZN daily +0.03, t -0.05; best replication ZF daily H2
  +0.42 gross, t 1.05).
- **Best ZN settings by development t** (the five go to stage 2 by rule R41): CP13-2h-H1 (2 trades,
  t 1.41), CP09-4h-H2 (2, t 1.20), CP23-4h-H1 (8, t 1.16), CP02-2h-H2 (1, t 1.03), CP13-4h-H1 (1,
  t 1.02). These t values rest on one to eight trades; they are not evidence.
- **desk-v2** moves every net by the same small amount and changes no conclusion: the best ZN net t at
  desk-v2 among settings with 30 or more trades is +0.84 (CP21-4h-H2).

### 3.2 Stage 2, 2019-2024, read once for the five stage-2 settings

One run (`results.json` `stage2.started_at` 2026-12-09T02:23:24Z, frozen stage-1 code). ZN trades in
2019-2024: CP13-2h-H1 0, CP09-4h-H2 1, CP23-4h-H1 3, CP02-2h-H2 0, CP13-4h-H1 0. **No setting
passes** (R42): none reaches a floored t of 2 (best ZN floored t 0.76, CP09-4h-H2 on one trade), Holm
p = 1.0 for all five, and only CP09-4h-H2 and CP23-4h-H1 are positive in 2019-2022 and none in
2023-2024 with a trade. Replication contracts hold 0-4 trades per setting.

### 3.3 Diagnostics (ZN, development, all confirmed signals; R43)

- **Lo-Mamaysky-Wang KS test.** 117 tests (pattern x bar x direction x horizon with at least 5
  events). 9 have p < 0.05 and 3 have p < 0.01, about what chance gives (6 and 1 expected). The
  smallest are CP22 2h upward confirmations at 1 session (p 0.0005, n large, mean standardised return
  +0.08) and CP22 4h (p 0.005, +0.06): the failed-breakout signal does shift the next-day
  distribution slightly, but the shift is under a tenth of a standard deviation and does not survive
  the trade's stops and costs (3.1). Everything else is consistent with no difference.
- **Volatility after confirmation.** The 1-session absolute return after CP21 and CP22 confirmations is
  0.97-1.04 of the same-time unconditional mean; classic patterns range 0.80-1.44 on 20-63 events.
  No pattern clearly raises or lowers volatility.
- **Volume after confirmation.** The next three bars' relative volume after CP21 and CP22 is 0.99-1.10
  of the same-time mean; most classic 2h/4h patterns show 1.1-1.26 (more volume after a confirmed
  shape), CP23 1.22-1.24. Volume reacts a little; direction does not.

### 3.4 Verdict of screener D

Nothing in the multi-day PAT-2 family passes, at desk-v1 or desk-v2. The classic shapes (CP01-CP20,
CP24) cannot be tested on this book: they are rare on 2h/4h/daily bars, the registered entry clock
and the roll reset remove most of them, and the risk cap rules out double and triple tops and
bottoms by construction. The two families with real samples, key-level breakouts (CP21) and failed
breakouts (CP22), lose when traded the practitioner's way and are flat when faded. For the merge:
ZN confirmed counts per pattern and bar size are in `counts.csv` (25% agreement check with screener
C), and the ZN development daily matrix can be written with `--dump-daily` for the family-wide
Romano-Wolf.
