# FOMC-1 study: Claude

## Round 2 (after `../review_r1.md`)

Changes: C1 the placebo blackout anchors the Sunday 2020-03-15 statement to the next trading day
(validation placebo now 711 windows, as Codex); C2 the H-F3 trend is the sum of the 20 one-day ZT
returns ending at 15:00 on T-2, each priced in its day's contract (all 20 links needed); C3 the H2
P+30 and P+90 cells use the P+60 regime, and H2 also reports the mean per eligible meeting; C4
Holm with one-sided p-values for strategy cells; C5 concentration lines. None changes a primary
number.

| H1 primary (ZN, 15:00 T-2 to 15:00 T+1) | n | net pbps (t) | median | 5% winsorised (t) | largest event | without it (t) | leave-one-out t |
|---|---|---|---|---|---|---|---|
| development | 69 | +9.89 (1.03) | +10.18 | +10.21 (1.26) | +237.2 (2011-08-09) | +6.55 (0.80) | 0.80 to 1.37 |
| validation | 31 | +11.12 (1.00) | +16.53 | +12.64 (1.20) | +125.0 (2020-06-10) | +7.33 (0.71) | 0.64 to 1.42 |

Kill criteria unchanged: 1-4 do not fire; **H1 is eligible for the holdout**. H2 stays rejected
(validation -2.42 per trade; per eligible meeting +3.60 in development). Under C2, H-F3 is +24.4
(n 35) versus -8.7 (n 30), Welch t 1.99; with one-sided Holm no cell or conditioner survives (best
H1 cell Holm p 0.46; deflated Sharpe of the best 0.77).

**Part B, my refinement.** 12 variants declared before the run: contract (ZN, ZF, equal-DV01
basket of ZF ZN ZB UB) x window (T-1..T+1, T-1..T) x filter (none; the C2 trend positive, i.e. the
2-year rallied into the meeting). Pick: the highest development net t with at least 25 meetings.

| variant (development) | n | net | NW t |
|---|---|---|---|
| ZN T-1..T+1, no filter (the primary) | 69 | +9.89 pbps (+1.57 bp) | 1.03 |
| ZN T-1..T+1, trend filter | 35 | +24.44 pbps (+3.88 bp) | 1.37 |
| ZN T-1..T, no filter | 69 | +8.97 pbps | 1.38 |
| ZF T-1..T, no filter | 69 | +4.92 pbps | 1.41 |
| **basket T-1..T+1, trend filter** | 35 | **+3.41 bp** | **1.45** |
| (all 12 in `results.json`) | | | |

Selected: **equal-DV01 basket, 15:00 on T-2 to 15:00 on T+1, only when the 2-year has rallied over
the 20 trading days before entry.** Development +3.41 bp of yield per meeting (t 1.45, hit 69%,
cost 0.18 bp; without 2011-08-09 +2.58, t 1.29); validation (seen) +1.90 bp (t 0.98) on only 10
meetings, because the 2-year rallied into few meetings in 2019-2022. Why a desk would trade it:
one decision per meeting, known two days ahead; the basket spreads the bet across the curve; the
filter keeps it to meetings the market already prices as dovish, when the papers' mechanism (cuts
and a lower path) operates. Honest caveat: the filter halves the sample and the gain in t is
small (1.03 to 1.45); the evidence for H1 in any form stays thin.

---

## Round 1

Script `study.py` (reads only the study extract and the public calendars in `configs/`), results
`results.json`, per-event tables `events_h1.csv` and `events_h2.csv` (derived columns only, no
prices), figures `profile_fomc1.png`, `cum_net_fomc1.png` (`figures.py`).

## (a) What I did

The pre-registration as written (`../README.md`). Calendar: regular CME sessions trading to at least
13:00 New York; T = statement day of each scheduled meeting from `fomc_events.csv`; the contract is
the entry session's front unless its first notice day (last trading day of the month before
expiry) is on or before the exit day. I compute the first notice day from the contract symbol, not
from the exit month (the EOM-1 shortcut "exit month = month before expiry" is wrong for FOMC
windows, which end early in the month). Price at a clock = close of the last 1-minute bar starting
before it. Costs: one tick + USD 2.50 at the entry price. The causal self-checks pass for both
hypotheses (entry prices and H2 directions unchanged after corrupting every bar from the entry
minute on). No deviations. Excluded: the 7 unscheduled statements in the span (listed in
`results.json`); no scheduled meeting lacks a price.

## (b) Primary results

**H1** (long ZN, 15:00 on T-2 to 15:00 on T+1):

| window | meetings | gross pbps (t) | cost | net pbps (t) | net yield bp | hit |
|---|---|---|---|---|---|---|
| development 2010-06..2018-12 | 69 | +11.33 (1.18) | 1.44 | **+9.89 (1.03)** | +1.57 | 61% |
| validation 2019..2022 | 31 | +12.54 (1.13) | 1.42 | +11.12 (1.00) | +1.77 | 52% |

Kill criteria: (1) does not fire, but only just (t 1.03 against a bar of 1.0); (2) does not fire
(+11.1); (3) does not fire (other-days 3-day hold +1.7, t 0.9, against +11.3 gross in FOMC
windows); (4) does not fire (non-overlapping meetings +17.1). **H1 is eligible for the holdout.**

**H2** (follow or fade the statement move at the press-conference start, 60 minutes):

| window | press conferences | traded | follow / fade | net pbps (t) | hit |
|---|---|---|---|---|---|
| development | 32 | 26 | 22 / 4 | +4.43 (1.16) | 62% |
| validation | 31 | 31 | 23 / 8 | **-2.42 (-0.74)** | 48% |

Kill criterion 2 fires: **H2 is rejected.**

## (c) Versus the papers

Hillenbrand's window effect averages about -1.8 bp of 10-year yield per meeting over 1989-2023
(about +11 price bps on ZN). Ours: +11.3 gross in development, +12.5 in validation, the same size,
with t near 1 as the power calculation in the pre-registration said it would be. The cumulative
P&L shows where it comes from: the 2010-2011 meetings (QE2, the 2011 calendar guidance and
Operation Twist: +55 and +91 price bps a meeting) and the 2019-2020 cuts (+42, +32); 2012-2014 and
2021-2022 lost. That is the papers' mechanism (yields fall when the Fed eases or lowers its path),
but it makes the trade a bet on the policy cycle more than a steady premium.

H2 replicates the FRBSF correlations in ZN: the correlation between the statement move and the
press-conference move was positive in 2013 and 2015-2018 (0.4 to 0.9) and 2021 (0.6), negative in
2022 (-0.5). The regime rule therefore follows almost always, and following lost in 2019-2022.

## (d) Placebo, decomposition, month-end, robustness, conditioners, multiple testing

- **Placebo**: 3-day holds far from any FOMC statement: +1.7 (t 0.9) in development, -3.8 in
  validation; excluding month-end days -0.3 and -7.9 (t -2.3). The FOMC window is not the term
  premium.
- **Decomposition** (gross, development / validation): T-2 -1.2 / -9.6, T-1 +6.8 (t 1.7) / +3.6,
  T +3.6 / +8.4, T+1 +0.9 / +0.5, T+2 +4.3 / +1.2. On T: before the statement -1.8 / +3.9,
  statement to 15:00 +5.4 / +4.5. The drift starts the day before the meeting.
- **Month-end overlap** is not the source but it flips: development overlapping -2.8 (n 25),
  non-overlapping +17.1 (n 44); validation overlapping +28.0 (n 12), non-overlapping +0.5 (n 19).
  With 12-44 meetings a cell, these differences are noise (Welch t -1.4).
- **Robustness** (development): 1.5-tick costs +9.3 (t 0.97); 16:00 clock +10.1 (t 1.03); meetings
  with payrolls or CPI in the window dropped +19.8 (t 1.55, n 49); 2010-2015 +10.1, 2016-2018
  +9.4 (t 1.3).
- **Conditioners**: SEP meetings +10.8 vs +9.0; press-conference meetings +4.6 vs +8.1 (2011-2018);
  rates falling into the meeting (ZT up over the 20 days before entry) **+27.4 vs -10.9** (Welch
  t 2.4, Holm p 0.64); month-end overlap above.
- **Family** (35 cells + 4 conditioners, Holm): no cell survives. Best: TN over T..T+1 (2016-2018
  only, 24 meetings) +1.96 bp, t 2.26, Holm p 0.90; deflated Sharpe 0.77. Every ZF to UB cell is
  positive in both windows; ZT is flat.

## (e) Data problems

None that change a number. 2010 has 5 meetings in the span (June onward). TN starts in 2016.

## (f) What I would change

H1's evidence is weak on its own (t 1.0 in each window) but consistent in sign and size with a
30-year literature. The conditioner on recent rate direction is the strongest lead, and it makes
economic sense (the drift is the easing cycle), but it was one of 39 tests and is close to a
momentum rule. EXPLORATORY check (one more variant, 87 in all): on 3-day holds away from FOMC days
the same ZT signal predicts nothing in development (ZT up: 0.0 pbps, t 0.0, n 787; ZT down: +4.7,
t 1.8) and the wrong sign in validation (-6.5 vs -1.9). So it is not momentum: the FOMC window
pays when the market has already been pricing easing into the meeting. That is a candidate for my
round-2 refinement; I would still hold the primary as pre-registered for the holdout.

## (g) Plain-language explanation

Over the past 35 years almost the whole fall in long-term US interest rates happened in the three
days around Federal Reserve meetings. We tested whether buying the 10-year Treasury future two days
before each scheduled Fed decision and selling it the day after still earns money after costs.
From 2010 to 2022 it earned about 10 price basis points a meeting (about 1.6 basis points of
yield), the same size as the published effect, but the trade is noisy: it made its money in the
years the Fed was easing (2010-2011, 2019-2020) and lost when it was not. A second idea, trading
the Chair's press conference according to how it had reacted to recent statements, did not work
after 2018.
