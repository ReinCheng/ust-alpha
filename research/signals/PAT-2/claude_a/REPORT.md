# PAT-2 screener A (intraday bars 5, 15, 30, 60 minutes): report

Run `claude-r0-20261208`, Claude agent A. Code: `run_a.py` (sha256 in `results.json` and every
row of `trials.jsonl`), tests `test_run_a.py`. Binding texts: `../README.md` and
`research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md` sections 1-3, default
parameters only. Written independently: no other PAT-2 screener folder was read.

Sections 1-3 were written after the detection counts and geometry plots and **before any return
was computed**. Section 4 onward was added after.

## 1. What was built

- One-minute front-by-volume bars of ZN (decides), ZT, ZF, ZB, UB, years 2010-2018 for stage 1;
  2018 (lookback only) to 2024 for stage 2. The loader refuses any year from 2025 and checks the
  latest session is before 2025-01-01.
- Causal bars, the ATR zigzag (each pivot dated at its extreme and at its confirmation), and the
  24 catalogue patterns CP01-CP24 at default parameters. Each pattern is one setting per bar size,
  with its mirror pooled where the catalogue pools it (CP01 tops and CP02 bottoms stay separate,
  as numbered). H1 follows the confirmed breakout; H2 fades it.
- Fills on one-minute bars, desk-v1 cost at USD 3k DV01 per order (decides), desk-v2 reported as
  net values only.

## 2. Rulings where the texts are silent (fixed before any return)

R1. **H2 (fade).** Same confirmations and entry filters as H1 (including H1's risk cap), opposite
side, same entry fill; the H1 target level becomes the H2 stop and the H1 stop level becomes the H2
target, with the same fill rules; same time stop and session exits. If H1 has no target, H2 has no
stop.

R2. **Bars.** 5, 15, 30 minutes: RTH only, 08:20-15:00 New York, anchored at 08:20 (the 15- and
30-minute grids end with a stub bar closing at 15:00). 60 minutes: all hours on the New York hour
(the 18:00 anchor). Bars never span a session or a contract. ATR and the zigzag run across sessions
inside one front-contract segment; every pattern state resets at the roll.

R3. **Zigzag.** Wilder ATR(14) per segment, the previous bar's value used at bar t. The confirming
bar must come after the extreme bar. After a pivot, the new leg's running extreme starts from the
bars after the pivot. Before the first pivot both directions are tracked; if both confirm on one
bar the older extreme wins.

R4. **Fills and exits.** Entry: last trade at or before one minute after the confirmation bar's
close (the close of the minute starting at the bar close). Stops and targets are checked on the
following one-minute bars: stop fill = worse of the stop and the minute's open, plus one tick;
target fills at the target only when the minute trades through it by one tick; when both happen in
one minute, the stop wins. Time stop: the close of the minute after the close of bar t + L (L
clipped to 6-78 bars). Forced exits at the close of the minute ending 14:55 and, in the quiet
variant, at the start of each quiet window inside the trading day. One position at a time per
setting; a new entry may be decided at or after the previous exit fill; several confirmations on
one bar give one trade.

R5. **Quiet variant decides; the "all" variant is not run.** README: intraday book with the event
quiet windows of catalogue 3.3. The 08:00-09:00 and 09:30-10:30 windows apply on every session
(catalogue text, as wave 1), so the BLS 08:30 calendar is read but cannot change a window. FOMC days
block from the earlier of 13:30 and 30 minutes before the statement; coupon-auction days (all rows
of `treasury_auctions_notes_bonds.csv`) block 12:30-13:30. Decisions only at bar closes in
08:20-14:30.

R6. **Volume (G4).** RVOL uses the front contract's volume against the median at the same
bar-of-day over the prior 20 sessions (at least 10), across rolls (the front by volume carries
comparable volume). Where the filter is on (CP02, CP11, CP12, CP16, CP19 breakaway), it is read on
the first confirmation bar only; a fail means no trade and the pattern is spent.

R7. **Session skips.** No entries on early-close or holiday sessions (no minute in 14:50-15:00, or
fewer than 300 RTH minutes) and from two sessions before the first session of a new front contract
to that session. Bars of skipped sessions still feed the patterns.

R8. **Expiry and voiding (G7).** E = max(3, floor(L/2)) bars after the last pivot's confirmation,
with L from the first pivot to that confirmation. Confirmation is checked from the detection bar
inclusive (a pivot confirmed on the breakout bar is allowed, catalogue CP07 trap). A pending pattern
is void after a close beyond its invalidation level, at the apex (triangles, wedges), or when the
next pivot of the same kind as its last pivot is confirmed (the shape changed; the new pivot set is
evaluated afresh). CP18 is voided by the next main-line pivot; CP23 is a state: any new pivot ends
it and it has no expiry. Several pivot sets of one pattern confirming on the same bar count once
(most pivots kept).

R9. **Precedence (G7).** Applied on the same bar and direction, before any entry filter:
CP01/CP02 > CP05/CP06 > CP03/CP04 > CP23. Dropped counts are in the table.

R10. **Boundary patterns.** CP07-CP10 and CP13-CP15 use the largest n of the last 5-9 pivots that
passes. Lines run through the first and last pivot of each side; every pivot must touch its line
(0.25 ATR). CP09's "at least 4 pivots" and "5 touches" are read together as at least 5 pivots. G2
white space (each leg at least 0.6 of the line gap at the leg's midpoint) and the poke rule (at most
one close outside between the first and last pivot) apply to CP07-CP10 and CP13-CP15; the rectangle
uses its top and bottom. CP15 and CP10 confirm beyond the extreme pivot (CP15 default; CP10 text).

R11. **Flags and pennants.** P0 = the last confirmed opposite pivot; the pole end P1 = the first
bar of the highest high after P0 up to bar t-1 (frozen once the flag has 4 bars); the flag = bars
after P1 to t-1 (4-15 bars); A at the decision bar. Lines by OLS on the flag bars (breakout bar
excluded). "Flat or against the pole" = mean of the two slopes at most +0.05 ATR per bar (mirror for
bear flags). Flag height = flag high minus flag low, at most half the pole. Pennant: upper slope < 0
< lower slope and a falling bar range (OLS), always fitted on bars (the pivot version almost never
has pivots at k_zz inside 4-15 bars). One trade per pole; a close beyond the flag's far extreme
voids the pole. Time stop = pole plus flag duration (clipped 6-78).

R12. **Gaps and islands.** A gap is between consecutive bars of the series (on RTH series this
includes the first RTH bar against the prior session's last RTH bar; on 60-minute bars the Globex
reopen). Types in the order breakaway (20-bar range at most 3 ATR and the close beyond it) ->
exhaustion (close 3 ATR beyond the 20-bar mean including the gap bar, or a second gap the same way
within 20 bars) -> runaway (a close beyond the 20-bar Donchian channel in the last 10 bars, and a
breakaway gap or a close beyond the last confirmed swing pivot in the last 20 bars) -> common (not
traded). A gap bar's close can never lie inside its own gap zone, so breakaway and runaway confirm on
the gap bar. Islands: the most recent first gap within 10 bars; the two gap zones overlap by at
least one tick; prior trend = the close before gap 1 above (below) its 20-bar mean; confirmation =
the gap-2 close beyond the shared zone.

R13. **Units.** Yield bp = side x (exit / entry - 1) x 1e4 / duration, durations ZT 1.9, ZF 4.4,
ZN 6.3, ZB 15, UB 22 (wave-1 proxies; ZT from the book's table).

R14. **CP21.** "Opened beyond" = the last trade at or before 08:20 New York lies beyond the level.
Highs break only upward, lows only downward, round numbers away from the 08:20 price; each level
once per session; prior-session and prior-week levels only from the same contract (else absent);
only bars closing after 08:20 on the session date. Several levels on one bar: one trade at the
nearest level. Stop = level minus (plus) 1.0 ATR, with no extra tick; target = 2R from the
confirmation close.

R15. **CP22.** Levels: the last confirmed swing high/low (first poke after its confirmation, at
least 5 bars after the extreme), the CP21 session levels (first poke in the session, session opened
on the near side) and the nearest round number beyond the session's running high/low since 08:20.
Excursion at most 1.0 ATR (ATR at the poke) from the poke to the confirmation; confirmation on the
poke bar or one of the next three; target = the last confirmed opposite swing pivot, else none. One
confirmation per bar and direction.

R16. **Wrong-side levels.** A target that is not beyond the confirmation close is dropped (time stop
and stop only). A stop that is not on the loss side of the confirmation close counts as a risk-cap
failure (no trade).

R17. **CP16 and CP17.** CP16: the right rim must be a confirmed pivot; a breakout with a handle
shorter than 3 bars voids the cup; the handle may not trade below the cup's half depth; the inverted
cup is pooled with the volume filter on both. CP17: the lip must be confirmed before the crossing
bar; "detected" = the first close beyond a lip 30-126 bars old with every bowl close on the near
side, "confirmed" = the bowl passes the shape tests; the rounding top is traded on its mirror break
(close below the left lip) only; stop = the last confirmed swing pivot in the bowl's right half,
else the bowl extreme.

R18. **CP18.** The last three main-side pivots must be monotone; the trendline runs through the
last two and the first must touch; the channel line runs parallel through the most extreme opposite
pivot after the first main pivot and must be touched by at least two opposite pivots; W = their
distance.

R19. **CP24.** Parents = every confirmed CP01-CP10, CP13-CP15 (before entry filters). The favourable
move is measured from the breakout level on the bars after confirmation up to the bust bar. The far
side = the parent's invalidation level (reversal patterns) or its opposite boundary at t (lines
extended). Stop = the post-breakout extreme plus a tick; target = f x Ht from the bust level; time
stop = the parent's L. One CP24 setting per bar size pools all parents.

R20. **Family.** My share of the PAT-2 family is 24 patterns x 4 bar sizes x 2 hypotheses = 192 ZN
settings. Romano-Wolf (stationary bootstrap of sessions, mean block 5, 2,000 draws, seed 20261208),
Hansen SPA and BH q run over these 192 (the README's full family adds the multi-day settings of
screeners c and d; that can only make the correction stricter, so a non-rejection here stands). The
daily series covers sessions with a minute in 08:20-14:30, zero when flat.

R21. **Minimum count.** A ZN setting whose development eligible-confirmation count (counts.csv,
before the one-position rule) is below 20 is reported as untestable: it stays in the Romano-Wolf
family (its daily series is mostly zeros) but cannot be one of the five "best by t" stage-2 picks.

R22. **Stage 2.** "Floored daily t" = daily mean / max(iid SE, Newey-West lag-10 SE, lag-21 SE)
(`ustalpha.cashrv.cards.se_floor`). Holm over the stage-2 settings on the one-sided normal p of
that t, at 5%, together with t >= 2.0. Gross >= 3x the round trip on pooled 2019-2024 per-trade
gross. Replication: at least one of ZT, ZF, ZB, UB with a positive pooled 2019-2024 daily net mean
for the same setting. Entries only 2019-01-01..2024-12-31.

R23. **Diagnostics.** LMW Kolmogorov-Smirnov: the eligible confirmations' returns from the entry
fill (15 minutes, 1 hour, 1 day = same time on the next session of the same contract), signed by
the breakout direction, against the mixture of same-time-of-day unconditional returns over all
development sessions signed the same way, weighted by the confirmations' times and sides
(one-sample KS against that mixture). Volatility = realised volatility of minute log returns in
the hour after the fill, over its median at the same time in the prior 20 sessions; volume the same
way.

R24. **Plots.** Ten random ZN development confirmations per pattern, bar sizes pooled, one PNG per
pattern (24 files), drawn only up to the confirmation close (no later price is shown).

## 3. Integrity counts before any return (development 2010-06-07..2018-12-31)

`counts.csv` has every pattern x bar x contract. "det" = patterns whose geometry passed (for CP17
the candidate crossings, for CP19 all gaps, for CP21 level breaks, for CP22 pokes, for CP23 trend
states, for CP24 parents examined), "conf" = confirmations, "elig" = confirmations that pass every
entry filter (window and quiet, session skips, risk cap, volume), one per bar. 2,203 sessions.

ZN (detected / confirmed / eligible):

| pattern | 5m det / conf / elig | 15m | 30m | 60m |
|---|---|---|---|---|
| CP01 | 101 / 59 / 6 | 31 / 16 / 4 | 17 / 12 / 2 | 34 / 23 / 2 |
| CP02 | 74 / 37 / 2 | 32 / 17 / 0 | 17 / 11 / 0 | 32 / 23 / 1 |
| CP03 | 798 / 152 / 0 | 265 / 50 / 0 | 150 / 30 / 0 | 238 / 39 / 0 |
| CP04 | 754 / 148 / 0 | 237 / 58 / 0 | 113 / 24 / 0 | 192 / 45 / 0 |
| CP05 | 908 / 272 / 0 | 316 / 94 / 0 | 179 / 39 / 0 | 333 / 71 / 0 |
| CP06 | 869 / 253 / 0 | 252 / 69 / 0 | 143 / 45 / 0 | 292 / 86 / 0 |
| CP07 | 38 / 31 / 6 | 15 / 15 / 2 | 9 / 9 / 4 | 19 / 17 / 1 |
| CP08 | 44 / 35 / 12 | 11 / 9 / 1 | 6 / 6 / 2 | 22 / 18 / 3 |
| CP09 | 120 / 94 / 31 | 40 / 33 / 13 | 24 / 22 / 9 | 51 / 44 / 8 |
| CP10 | 351 / 177 / 26 | 101 / 59 / 16 | 52 / 30 / 7 | 113 / 54 / 16 |
| CP11 | 1548 / 631 / 98 | 693 / 332 / 38 | 335 / 163 / 17 | 456 / 253 / 2 |
| CP12 | 467 / 165 / 41 | 251 / 120 / 14 | 171 / 78 / 5 | 311 / 142 / 0 |
| CP13 | 191 / 142 / 50 | 67 / 58 / 19 | 44 / 35 / 8 | 86 / 71 / 10 |
| CP14 | 165 / 126 / 38 | 38 / 29 / 6 | 18 / 14 / 3 | 63 / 50 / 12 |
| CP15 | 81 / 34 / 0 | 41 / 17 / 0 | 31 / 20 / 0 | 34 / 13 / 0 |
| CP16 | 99 / 6 / 2 | 13 / 3 / 0 | 6 / 1 / 0 | 14 / 2 / 0 |
| CP17 | 4981 / 247 / 3 | 1536 / 102 / 4 | 789 / 56 / 1 | 1407 / 69 / 1 |
| CP18 | 114 / 55 / 21 | 50 / 24 / 4 | 21 / 6 / 2 | 63 / 28 / 8 |
| CP19 | 1966 / 474 / 11 | 1423 / 261 / 5 | 1293 / 159 / 32 | 190 / 57 / 0 |
| CP20 | 12 / 5 / 0 | 0 / 0 / 0 | 2 / 2 / 0 | 0 / 0 / 0 |
| CP21 | 5982 / 4528 / 1747 | 5625 / 3977 / 1664 | 5308 / 3572 / 1598 | 5023 / 3123 / 1980 |
| CP22 | 8970 / 4822 / 2162 | 6161 / 3201 / 1402 | 5666 / 2847 / 1267 | 6057 / 2999 / 1552 |
| CP23 | 9619 / 991 / 8 | 3553 / 424 / 15 | 1923 / 250 / 14 | 3403 / 422 / 18 |
| CP24 | 1620 / 248 / 12 | 539 / 74 / 2 | 301 / 51 / 1 | 576 / 96 / 5 |
| G7 precedence dropped | 244 | 84 | 45 | 71 |


All contracts, all patterns (confirmed / eligible):

|---|---|---|---|---|---|
| ZN | 13732 / 4276 | 9042 / 3209 | 7482 / 2972 | 7745 / 3619 | 2203 |
| ZT | 6972 / 2075 | 5501 / 1836 | 4746 / 1788 | 4945 / 2107 | 2203 |
| ZF | 14505 / 4547 | 9462 / 3323 | 7819 / 3070 | 8088 / 3819 | 2203 |
| ZB | 15159 / 4816 | 9827 / 3603 | 8005 / 3269 | 8138 / 3906 | 2203 |
| UB | 18222 / 5856 | 11226 / 4125 | 9181 / 3698 | 9949 / 4470 | 2203 |


Eligible confirmations per pattern, all four bar sizes, by contract:

|---|---|---|---|---|---|
| CP01 | 14 | 6 | 17 | 21 | 22 |
| CP02 | 3 | 1 | 2 | 12 | 4 |
| CP03 | 0 | 0 | 1 | 0 | 0 |
| CP04 | 0 | 0 | 0 | 0 | 1 |
| CP05 | 0 | 0 | 0 | 0 | 0 |
| CP06 | 0 | 1 | 0 | 0 | 0 |
| CP07 | 13 | 21 | 17 | 13 | 24 |
| CP08 | 18 | 14 | 16 | 15 | 18 |
| CP09 | 61 | 22 | 67 | 73 | 75 |
| CP10 | 65 | 31 | 59 | 59 | 71 |
| CP11 | 155 | 84 | 156 | 174 | 158 |
| CP12 | 60 | 25 | 65 | 60 | 78 |
| CP13 | 87 | 52 | 72 | 88 | 99 |
| CP14 | 59 | 46 | 79 | 67 | 80 |
| CP15 | 0 | 0 | 0 | 0 | 0 |
| CP16 | 2 | 1 | 0 | 0 | 0 |
| CP17 | 9 | 5 | 23 | 13 | 14 |
| CP18 | 35 | 13 | 23 | 23 | 26 |
| CP19 | 48 | 70 | 114 | 93 | 527 |
| CP20 | 0 | 0 | 2 | 1 | 24 |
| CP21 | 6989 | 4548 | 7159 | 7675 | 8799 |
| CP22 | 6383 | 2839 | 6801 | 7106 | 7982 |
| CP23 | 55 | 9 | 56 | 70 | 90 |
| CP24 | 20 | 18 | 30 | 31 | 57 |

What the counts say (before any return):

- **The default risk cap (3 ATR) removes every double top/bottom, triple top/bottom and broadening
  formation, and almost every swing-structure break (CP03-CP06, CP15: 0 eligible on ZN; CP23 8-18).**
  This follows from the defaults, not from code: a double top needs a valley at least 3 ATR deep
  and its stop sits above the higher peak, so the stop is always more than 3 ATR from a close below
  the valley (the risk cap is checked with the ATR of the bar before confirmation, which is rarely
  larger). Median stop distance at confirmation is about 4-6 ATR for these patterns (2015 check).
  The catalogue lists "no cap" only as an alternative; it is applied literally here and these
  settings are untestable at defaults. The other screener should find the same.
- **The entry window removes 60% or more of confirmations** (decisions only at bar closes in
  08:20-14:30 outside quiet windows; on 60-minute bars only the 09:00, 11:00, 12:00, 13:00 and 14:00
  closes qualify).
- **Only 17 ZN pattern x bar cells reach 20 eligible confirmations** (CP09, CP10, CP11, CP12, CP13,
  CP14, CP18 on 5 minutes; CP11 on 15 minutes; CP19 on 30 minutes; CP21 and CP22 on every bar
  size): 34 testable settings of 192. Everything else is reported as untestable (R21).
- CP21 and CP22 dominate the counts (0.6-1.0 eligible a session); the classical shapes are rare on
  intraday Treasury bars once ATR-scaled tolerances, minimum heights and confirmation are imposed
  (for example H&S tops: 59 confirmations in 8.5 years on 5-minute ZN, 6 eligible).
- Islands (CP20) are almost absent on a near-24-hour market (0 on ZN after filters; 24 on UB).
- The geometry plots (`plots/CP*_zn.png`) were checked by eye before returns: pivots sit on bar
  extremes, H&S shapes have a head above both shoulders and a neckline break, triangles and wedges
  converge, flags follow a pole. Flag poles are often one or two bars (08:30 and 10:00 jumps).
- Agreement with screener B on ZN confirmed counts (within 25%) is checked by the orchestrator;
  this screener did not see B's numbers.

## 4. Stage 1: development 2010-06-07..2018-12-31 (desk-v1, USD 3k DV01 per order)

Everything below was computed after sections 1-3 were written. Units: yield bp per trade at USD 3k
DV01; t = Newey-West t (lag 5) of the daily net series over 2,202 sessions (flat days zero).
Romano-Wolf, SPA and BH run over the 192 settings of each contract (R20).

**No ZN setting is rejected by Romano-Wolf; the BH set at q <= 0.10 is empty; Hansen's SPA p for
the best ZN setting is 0.63.** The same holds for every replication contract.

| contract | settings with trades | RW rejections (5%) | BH q <= 0.10 | SPA p (best) | best setting by net t |
|---|---:|---:|---:|---:|---|
| ZN | 130 | 0 | 0 | 0.63 | PAT-2/H2-CP12/zn-15m |
| ZT | 116 | 0 | 0 | 0.34 | PAT-2/H2-CP11/zt-5m |
| ZF | 134 | 0 | 0 | 0.76 | PAT-2/H1-CP23/zf-15m |
| ZB | 128 | 0 | 0 | 0.93 | PAT-2/H1-CP14/zb-60m |
| UB | 140 | 0 | 0 | 0.88 | PAT-2/H1-CP10/ub-60m |

The best-t settings on ZN, ZT, ZF, ZB and UB all rest on 5-18 trades in 8.5 years (ZT's H2-CP11 on
5-minute bars: 48 trades, t 2.85, alone of the five; it is a replication contract and RW p is 1.0
for it too). On ZN, 2 of 130 settings with trades have net t >= 2 (H2-CP09 30m, 9 trades; H2-CP12
15m, 14 trades: both below the 20-confirmation minimum of R21); 2 have gross t >= 2 and 9 have
gross t <= -2.

The 34 testable ZN settings (at least 20 eligible confirmations, R21), sorted by net t; desk-v2 is
shown as net only:

| setting | trades | gross bp/trade | net bp/trade | gross / round trip | daily net t | gross daily t | RW p | desk-v2 net bp/trade |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H2-CP19/zn-30m | 32 | +0.354 | +0.300 | 6.52 | +1.20 | +1.41 | 1.00 | +0.334 |
| H1-CP10/zn-5m | 25 | +0.277 | +0.223 | 5.10 | +0.90 | +1.11 | 1.00 | +0.257 |
| H2-CP18/zn-5m | 18 | +0.242 | +0.188 | 4.46 | +0.70 | +0.90 | 1.00 | +0.222 |
| H2-CP12/zn-5m | 41 | +0.149 | +0.094 | 2.74 | +0.43 | +0.67 | 1.00 | +0.129 |
| H1-CP11/zn-15m | 38 | +0.191 | +0.136 | 3.51 | +0.41 | +0.58 | 1.00 | +0.171 |
| H2-CP09/zn-5m | 31 | +0.032 | -0.023 | 0.58 | -0.09 | +0.12 | 1.00 | +0.012 |
| H1-CP14/zn-5m | 37 | -0.012 | -0.066 | -0.21 | -0.31 | -0.05 | 1.00 | -0.032 |
| H2-CP13/zn-5m | 49 | -0.010 | -0.064 | -0.18 | -0.38 | -0.06 | 1.00 | -0.030 |
| H1-CP09/zn-5m | 31 | -0.102 | -0.156 | -1.87 | -0.59 | -0.38 | 1.00 | -0.122 |
| H2-CP11/zn-5m | 98 | -0.013 | -0.068 | -0.24 | -0.60 | -0.12 | 1.00 | -0.033 |
| H2-CP14/zn-5m | 37 | -0.110 | -0.165 | -2.03 | -0.75 | -0.50 | 1.00 | -0.130 |
| H2-CP21/zn-60m | 1822 | +0.028 | -0.026 | 0.52 | -0.85 | +0.92 | 1.00 | +0.008 |
| H1-CP13/zn-5m | 50 | -0.110 | -0.164 | -2.02 | -0.98 | -0.66 | 1.00 | -0.130 |
| H2-CP21/zn-30m | 1392 | +0.020 | -0.034 | 0.37 | -1.02 | +0.61 | 1.00 | +0.000 |
| H2-CP11/zn-15m | 38 | -0.346 | -0.401 | -6.37 | -1.17 | -1.02 | 1.00 | -0.366 |
| H1-CP12/zn-5m | 41 | -0.252 | -0.307 | -4.64 | -1.34 | -1.11 | 1.00 | -0.272 |
| H1-CP18/zn-5m | 18 | -0.518 | -0.572 | -9.53 | -1.85 | -1.70 | 1.00 | -0.538 |
| H2-CP10/zn-5m | 25 | -0.459 | -0.513 | -8.45 | -1.86 | -1.69 | 1.00 | -0.479 |
| H1-CP19/zn-30m | 32 | -0.451 | -0.505 | -8.30 | -1.90 | -1.71 | 1.00 | -0.471 |
| H1-CP11/zn-5m | 98 | -0.181 | -0.235 | -3.33 | -2.02 | -1.56 | 1.00 | -0.201 |
| H2-CP21/zn-15m | 1425 | -0.033 | -0.087 | -0.60 | -2.50 | -0.94 | 1.00 | -0.053 |
| H2-CP22/zn-30m | 1220 | -0.045 | -0.100 | -0.83 | -2.75 | -1.25 | 1.00 | -0.065 |
| H1-CP22/zn-30m | 1225 | -0.064 | -0.118 | -1.18 | -3.17 | -1.72 | 1.00 | -0.084 |
| H1-CP22/zn-60m | 1532 | -0.055 | -0.109 | -1.01 | -3.25 | -1.64 | 1.00 | -0.075 |
| H2-CP22/zn-60m | 1528 | -0.054 | -0.108 | -0.99 | -3.29 | -1.64 | 1.00 | -0.074 |
| H1-CP21/zn-15m | 1419 | -0.065 | -0.120 | -1.20 | -3.54 | -1.93 | 1.00 | -0.085 |
| H2-CP21/zn-5m | 1486 | -0.044 | -0.099 | -0.82 | -3.69 | -1.66 | 1.00 | -0.064 |
| H2-CP22/zn-15m | 1350 | -0.069 | -0.124 | -1.27 | -3.75 | -2.11 | 1.00 | -0.089 |
| H1-CP21/zn-30m | 1390 | -0.076 | -0.130 | -1.39 | -3.79 | -2.21 | 1.00 | -0.096 |
| H1-CP21/zn-60m | 1820 | -0.081 | -0.136 | -1.50 | -4.31 | -2.59 | 1.00 | -0.101 |
| H1-CP22/zn-15m | 1364 | -0.100 | -0.154 | -1.84 | -4.45 | -2.89 | 1.00 | -0.120 |
| H1-CP21/zn-5m | 1477 | -0.108 | -0.162 | -1.98 | -5.79 | -3.88 | 1.00 | -0.128 |
| H2-CP22/zn-5m | 2108 | -0.057 | -0.112 | -1.05 | -6.07 | -3.14 | 1.00 | -0.077 |
| H1-CP22/zn-5m | 2137 | -0.148 | -0.203 | -2.73 | -10.31 | -7.68 | 1.00 | -0.168 |

Reading:

- **The classical shapes that are testable (triangles, rectangle, flags, pennants, wedges, channel
  breaks, gaps) have 18-98 trades each in 8.5 years.** Their gross per trade spreads from -0.52 to
  +0.35 bp with |gross t| below 1.8: noise around zero. Follow (H1) and fade (H2) of one pattern
  mostly have gross of opposite sign; their sum is below zero by the stop slippage (next point).
- **Key-level breakouts (CP21) and failed breakouts (CP22), the only rules with power (1,200-2,100
  trades), lose on both sides.** Following a level break (H1-CP21) has gross -0.07 to -0.11 bp a
  trade; fading it (H2-CP21) is about zero gross (-0.04 to +0.03), below the cost. Fading a failed
  poke (H1-CP22) loses most (5 minutes: gross -0.15, net t -10.3). H1 plus H2 gross sums to about
  -0.05 to -0.20 bp: the registered fill model charges one tick of slippage on every stop (one ZN
  tick is about 0.2 bp of yield), and with stops 1 ATR away many trades stop out. The fill model is
  the catalogue's (G6) and is kept.
- desk-v2 (net only): 8 of the 34 testable ZN settings are net positive per trade at desk-v2, none
  with daily t >= 2. desk-v2 cannot decide (README).
- Stage-2 settings: Romano-Wolf rejects nothing, so stage 2 holds the five best testable ZN settings
  by development net t: H2-CP19 30m (t 1.20), H1-CP10 5m (0.90), H2-CP18 5m (0.70), H2-CP12 5m
  (0.43), H1-CP11 15m (0.41). Only these were read on 2019-2024.

## 5. Stage 2: 2019-2024, the five stage-2 settings only

The 2019-2024 window was computed once, for the stage-2 list frozen by stage 1 (the five settings
below). Afterwards the whole pipeline was rerun twice from an empty cache only so that the committed
code hash matches the outputs (once after code formatting, once after a docstring edit). **Both
reruns are reproductions: `stage2.json` (and `counts.csv`, `stage1.json`, `diagnostics.json`,
`sensitivity_nocap.json`) came out byte for byte identical, the stage-2 list did not change, and no
other setting was read on 2019-2024.**

| setting (why) | ZN 2019-22: trades, daily net bp, t | ZN 2023-24 | ZN pooled 2019-24: gross bp/trade, floored t, Holm p | ZT / ZF / ZB / UB pooled daily net bp | desk-v2 pooled daily net bp | verdict |
|---|---|---|---|---|---|---|
| H1-CP10/zn-5m (top5) | 4, -0.0034, -1.49 | 3, +0.0146, +1.14 | +0.633, +0.57, 1.00 | -0.0022 / +0.0049 / -0.0012 / +0.0013 | +0.0028 | fail (floored_t_ge_2, holm_p_le_05, val_pos) |
| H1-CP11/zn-15m (top5) | 8, -0.0071, -1.67 | 15, -0.0051, -0.37 | -0.380, -1.11, 1.00 | -0.0085 / -0.0091 / -0.0056 / -0.0060 | -0.0059 | fail (pooled_mean_pos, floored_t_ge_2, holm_p_le_05, val_pos, recent_pos, gross_ge_3x, replication_same_sign) |
| H2-CP12/zn-5m (top5) | 16, -0.0036, -0.73 | 6, +0.0088, +0.82 | +0.094, +0.11, 1.00 | +0.0064 / +0.0065 / +0.0006 / -0.0041 | +0.0010 | fail (floored_t_ge_2, holm_p_le_05, val_pos, gross_ge_3x) |
| H2-CP18/zn-5m (top5) | 5, -0.0017, -1.38 | 2, +0.0015, +0.71 | -0.087, -0.58, 1.00 | -0.0011 / -0.0063 / -0.0024 / -0.0025 | -0.0005 | fail (pooled_mean_pos, floored_t_ge_2, holm_p_le_05, val_pos, gross_ge_3x, replication_same_sign) |
| H2-CP19/zn-30m (top5) | 6, -0.0019, -0.68 | 5, -0.0027, -0.50 | -0.250, -0.82, 1.00 | -0.0033 / -0.0039 / +0.0005 / +0.0027 | -0.0019 | fail (pooled_mean_pos, floored_t_ge_2, holm_p_le_05, val_pos, recent_pos, gross_ge_3x) |

**All five fail.** None is positive in 2019-2022, the pooled floored t is at most 0.57, Holm p is
1.0 for each, and each has 7-23 ZN trades in six years. **No PAT-2 intraday setting passes.**

## 6. Diagnostics (ZN development; eligible confirmations, R23)

Cells with at least 20 eligible confirmations. D = Kolmogorov-Smirnov distance between the
direction-signed post-confirmation returns and the same-time-of-day unconditional returns signed
the same way; "mean signed" in yield bp. Volatility and volume: median ratio to the same time of day
over the prior 20 sessions, and the t of the mean log ratio.

| cell (n) | KS 15m: D, p, mean signed bp | KS 1h | KS 1d | vol after / median | volume after / median |
|---|---|---|---|---|---|
| CP09/5m (31) | 0.126, 0.666, +0.016 | 0.124, 0.677, +0.196 | 0.203, 0.135, +1.348 | 1.05 (t +1.4) | 1.13 (t -0.1) |
| CP10/5m (26) | 0.178, 0.340, -0.042 | 0.168, 0.412, +0.280 | 0.118, 0.823, +0.393 | 1.05 (t +1.4) | 1.18 (t +1.6) |
| CP11/5m (98) | 0.185, 0.002, +0.008 | 0.079, 0.552, +0.010 | 0.105, 0.213, -0.721 | 1.08 (t +4.5) | 1.29 (t +6.8) |
| CP12/5m (41) | 0.193, 0.083, -0.196 | 0.102, 0.751, -0.190 | 0.108, 0.683, +0.096 | 1.10 (t +2.9) | 1.39 (t +6.4) |
| CP13/5m (50) | 0.172, 0.091, +0.035 | 0.090, 0.777, -0.100 | 0.080, 0.880, -0.499 | 1.00 (t +0.4) | 0.94 (t -1.3) |
| CP14/5m (38) | 0.218, 0.047, +0.085 | 0.138, 0.425, -0.183 | 0.137, 0.436, +0.575 | 1.03 (t +1.0) | 1.12 (t +2.0) |
| CP18/5m (21) | 0.307, 0.029, +0.163 | 0.249, 0.123, -0.352 | 0.130, 0.823, +0.086 | 0.99 (t +1.7) | 1.32 (t +2.3) |
| CP21/5m (1747) | 0.109, 0.000, -0.030 | 0.058, 0.000, -0.019 | 0.038, 0.014, -0.211 | 1.06 (t +14.3) | 1.25 (t +19.8) |
| CP22/5m (2162) | 0.163, 0.000, -0.027 | 0.105, 0.000, +0.038 | 0.037, 0.005, +0.114 | 1.03 (t +10.3) | 1.06 (t +8.3) |
| CP11/15m (38) | 0.250, 0.014, +0.200 | 0.107, 0.741, +0.207 | 0.170, 0.199, -0.703 | 1.17 (t +4.4) | 1.59 (t +7.8) |
| CP21/15m (1664) | 0.125, 0.000, -0.014 | 0.074, 0.000, -0.002 | 0.040, 0.009, -0.213 | 1.05 (t +12.9) | 1.20 (t +16.2) |
| CP22/15m (1402) | 0.174, 0.000, -0.002 | 0.110, 0.000, +0.059 | 0.040, 0.022, +0.268 | 1.03 (t +8.4) | 1.04 (t +5.6) |
| CP19/30m (32) | 0.139, 0.525, +0.028 | 0.193, 0.163, -0.031 | 0.184, 0.203, -1.355 | 1.09 (t +2.5) | 1.08 (t +1.5) |
| CP21/30m (1598) | 0.118, 0.000, -0.026 | 0.083, 0.000, +0.018 | 0.035, 0.039, -0.208 | 1.04 (t +10.9) | 1.17 (t +13.5) |
| CP22/30m (1267) | 0.186, 0.000, +0.009 | 0.078, 0.000, +0.021 | 0.031, 0.170, +0.135 | 1.02 (t +6.6) | 1.05 (t +3.8) |
| CP21/60m (1980) | 0.132, 0.000, +0.010 | 0.073, 0.000, -0.027 | 0.031, 0.043, -0.101 | 1.02 (t +8.8) | 1.10 (t +10.5) |

Reading:

- **Lo-Mamaysky-Wang's finding holds in form: after level breaks and failed pokes (CP21, CP22), the
  return distribution differs from the unconditional one at 15 minutes and 1 hour (KS p < 0.001 on
  1,200-2,200 events), but the signed mean is about zero (-0.03 to +0.06 bp).** The difference is in
  the spread, not the direction: realised volatility in the next hour is 1-6% above its same-time
  median and volume 2-25% above. A break of a known level is followed by more activity, which is
  what Osler's order-clustering story predicts, but not by a tradable drift.
- At 1 day, CP21 breaks show a signed mean of about -0.1 to -0.2 bp (KS p 0.01-0.04): a weak
  reversal of the breakout over a day, in line with the literature review. It is small against one
  day's yield volatility, the 1-day windows of several events a day overlap (so the KS p overstates
  the evidence), and it is not a registered rule.
- The rare shapes: 4 of 78 KS tests on the 26 cells with 5-19 confirmations have p < 0.05 (about
  the 5% chance gives). Flags and pennants (CP11, CP12) are followed by higher volatility and volume
  (they sit after release poles), again without a signed mean.

## 7. Sensitivity (reported only, never decides): the risk cap off

The catalogue's "no cap" alternative for the patterns the 3-ATR cap blocks (CP01-CP06, CP15, CP17,
CP23, CP24), ZN development: 42 of these settings then have at least 20 trades; their net t runs
from -2.02 to +1.67 (`sensitivity_nocap.json`). The cap is not hiding an edge.

## 8. Verdict and notes for the orchestrator

- **PAT-2 intraday (5, 15, 30, 60 minutes): no setting passes.** Stage 1: no Romano-Wolf rejection
  on ZN (SPA p 0.63) or any replication contract. Stage 2: all five best-by-t settings fail.
- **Integrity:** with the catalogue's defaults, only 17 of 96 ZN pattern x bar cells reach 20 entries
  in 8.5 years. The 3-ATR risk cap makes double and triple tops/bottoms and broadening formations
  untradeable by construction (sections 3 and 7). Compare screener B's ZN confirmed counts with
  `counts.csv` (column `confirmed`) for the 25% rule; settings that disagree are ill-defined.
- **Mechanism evidence:** level breaks are followed by more volatility and volume, not by drift;
  both following and fading them lose after a one-tick stop fill and desk-v1.
- Files: `counts.csv` (integrity counts), `plots/` (24 PNGs), `stage1.json` (every setting, every
  contract), `stage2.json`, `diagnostics.json`, `sensitivity_nocap.json`, `results.json` (summary),
  `trials.jsonl` (5,002 rows: desk-v1 and desk-v2, development, validation, recent; sensitivity rows
  carry a note). Intermediate data lived in a scratch cache outside the repo.
- Reproduce (from the repo root, with the data tree and the private cost inputs set in the
  environment): `run_a.py detect`, `plots`, `stage1`, `stage2`, `diag`, `sens`, `finish`; tests:
  `uv run --locked pytest research/signals/PAT-2/claude_a/test_run_a.py`.
