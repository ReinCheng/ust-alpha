# AUC-2 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_auc2_study.md`. The study level is **L2** by
registration; Grok and Antigravity are pending in `research/signals/pending_studies.toml`, and the
holdout runs only after all four studies and round 2 (README section 7, kill 6).

## The two studies trade the same 171 events, to the fourth decimal

| | Codex | Claude |
|---|---|---|
| In scope / kept, development | 103 / 96 | 103 / 96 |
| In scope / kept, validation (30-year + 20-year) | 81 / 75 (46 + 29) | 81 / 75 (46 + 29) |
| Exclusions, development: close not 13:00 / FOMC / no mark | 1 / 5 / 1 | 1 / 5 / 1 |
| Exclusions, validation: offering < USD 1bn / FOMC | 1 / 5 | 1 / 5 |
| H1 development: gross / **net** bp per event (NW t) | +1.143 / **+1.041 (2.04)** | +1.14 / **+1.04 (2.04)** |
| H1 development 2010-2014: net (t) [events] | +1.864 (2.33) [48] | +1.86 (2.33) [48] |
| H1 development 2015-2018 (gate): net (t) [events] | +0.218 (0.40) [48] | +0.22 (0.40) [48] |
| H1 validation: gross / **net** (t) | +0.101 / **+0.006 (0.01)** | +0.10 / **+0.006 (0.01)** |
| Validation net, 30-year / 20-year | +0.370 / −0.571 | +0.37 / −0.57 |
| Stress `tick-v1`, development / 2015-2018 / validation | +0.796 / −0.021 / −0.247 | +0.80 / −0.02 / −0.25 |
| Benchmark (b): H1 − (b), development (t) [events matched] | +1.468 (1.61) [46] | +1.47 (1.61) [46] |
| Benchmark (b), validation (t) [events matched] | +0.097 (0.11) [17] | +0.10 (0.11) [17] |
| Benchmark (c) static carry, development; H1 − (c) | +0.026 gross; +1.117 | +0.03; +1.12 (t 2.19) |
| Benchmark (d) ZF − ZN on H1 windows, development / validation gross | +0.292 / +0.433 | +0.29 / +0.43 |
| Best development event (mean without) | 2010-11-10 +17.19 (+0.871) | 2010-11-10 +17.2 (+0.87) |
| Best validation event (mean without) | 2022-11-10 +26.91 (−0.358) | 2022-11-10 +26.9 (−0.36) |
| Leave-one-year-out t, development / validation | 1.35..2.52 / −0.24..0.19 | 1.35..2.52 / −0.24..0.19 |
| S2 inverted V, development net (t; Holm p) | +2.243 (2.51; 0.036) | +2.24 (2.51; 0.043) |
| S6 T−5 → T−1, development / validation net (t) | +1.054 (2.39) / +0.180 (0.33) | +1.05 (2.39) / +0.18 (0.33) |
| Deflated Sharpe, H1 development | 0.40 (10 candidates), 0.86 (7 rules) | 0.83 (10), 0.86 (7) |
| Kill criteria 1-5 | pass, pass, pass, pass, pass | pass, pass, pass, pass, pass |

**Is the agreement genuine?** Matching `events.csv` of the two folders: the same 184 in-scope
auctions, the same first exclusion for each of the 13 excluded, the same 171 kept events, and gross,
net and stress per event agree to 5×10⁻⁵ bp (Claude rounds to four decimals). The step decomposition,
the level regression (slope −0.264 on the window's ZN yield change in development, intercept +1.06
gross / +0.96 net) and every secondary agree. The scripts are separate code, and Codex also reproduced its own 184
decisions and 171 trades with a second, vectorised calculation (timestamp group maxima and an
intercept-only HAC regression). As in
OPS-1, agreement checks the implementation of one registered rule on one frozen extract: fixed
durations, the exit-front contract rule and the extract's grid are common inputs and would be shared
by Grok and Antigravity too.

**Where they differ** (none touches a kill criterion):

- **Deflated Sharpe.** Both count ten candidates (H1, S1-S6, three benchmarks), but Claude takes the
  cross-trial Sharpe dispersion from the seven rules only (0.83) and Codex from all ten, whose
  benchmark series widen it (0.40). With the seven rules both give 0.86. None is near 0.95.
- **Holm p.** Claude uses Student t tails (S2 0.043, S6 0.048), Codex normal tails (0.036, 0.043);
  both find S2 and S6 under 5% after Holm.
- **Benchmark (c), validation.** Claude reports H1 minus each event's own leg-pair carry (+0.61, t
  0.87); Codex weights the UB-ZN and ZB-ZN carries by event shares (+0.607). Same number.
- **Report slip.** Claude's REPORT says the grid holds "3,236 sessions"; its `results.json` records
  3,141 (`grid_sessions`), the same as Codex and the SEAS-3 and MMOM-1 studies. The text is wrong,
  the computation is not.

## Critique

Both studies implement definitions 1-10 as written: C1 marks (every kept leg used a true 14:59 bar;
no fallback was needed), the grid of ZN front marks, the exclusion order, the exit-front contract
rule (no kept window spans a front switch), four desk orders, the dated tick for the stress. Both
causality replays corrupt every price after each auction-day cut (Codex across all five roots and
every field) and randomise the auction-result columns; positions, sessions, contracts and returns
are unchanged. No look-ahead in prices.

1. **Validation passes by the width of one event.** +0.006 bp an event (USD 18 at the decision
   size) is positive by the letter of kill 4; without 2022-11-10 it is −0.36. That event is a CPI
   day on which ZN rallied about 36 bp against about 9 bp for UB: the spread gained because the hedge
   leg rallied, not because the long end cheapened into supply. The registration names no macro
   filter, so the pass stands, but it carries no evidence for the mechanism.
2. **The 2015-2018 gate (kill 2) passes on one event too.** +0.218 bp (t 0.40); without 2015-05-14
   (+12.65) it is −0.047 (Codex), and under `tick-v1` it is −0.02. The pre-registration's own prior
   (section 6) was "close to zero"; that is what was found.
3. **The fixed-duration hedge is not level-neutral.** The spread's gross loads −0.26 on the window's
   ZN yield change (NW t −4.3, R² 0.26): it gains when yields fall. In development the intercept
   (+1.06 gross) equals the mean, so the edge is not a level bet; in validation the 2022 sell-off
   cost about 0.4 bp an event. This is a construction choice of the registration, not a study error.
4. **The hedge carries its own auction.** Every kept 30-year window (142 of 142) contains the 10-year
   auction, usually at T−1. The step into T−1 is the only one positive in both windows (+0.42
   development, +0.48 validation, t 2.0-2.3), when ZN itself should cheapen; H1 therefore measures
   the 30-year concession net of the 10-year one (as section 6 said). S3 (ZF hedge) keeps 0.76 bp of
   the 1.04 in development (t 1.19).
5. **The step into auction day contributes nothing** (−0.01 development, −0.17 / −0.19 validation).
   The part of the window AUC-1 and AUC-1b already read is not where the edge sits, which is why S6
   (T−5 to T−1, never read) is a holdout gate. S6 is as strong as H1 in development and as weak in
   validation.
6. **Benchmark (b) is thin.** The control windows ten sessions either side often run into month-end
   or FOMC exclusions: 46 of 96 development events and 17 of 75 validation events have a valid control,
   and a control window can be shared by two events. Kill 3 passes on those 46 (t 1.61; leave-one-year-out
   t down to 1.03; +0.83 without the best difference). Benchmark (c) on all five-session windows
   (+1.12, t 2.19) supports the same reading in development.
7. **The 2014-10-03 vendor gap.** The quality row is `exclude`, but the day has no bars, so it is not
   a grid session and exclusion 6 ("covers any of G[i−5..i]") cannot fire; the 2014-10-09 event
   (+6.63 bp) spans it inside one contract, per C1. Both studies keep it, as the letter says;
   without it the development mean would be about 0.98 (Claude). Codex counts seven kept windows in
   each window that span a CME session the grid skipped. The L2 brief should say this explicitly
   so Grok and Antigravity read it the same way.
8. **Calendar look-ahead (both flag it).** Eligibility uses the realised grid, the realised FOMC
   calendar (unscheduled statements) and month-end sessions that a late-month vendor gap could move.
   In practice auction and FOMC dates are known weeks ahead; the risk is small but real for the
   forward window, which needs an as-of rule for unexpected gaps.
9. **Deviations from the pre-registration's counts** (97 → 96 development, 76 → 75 validation) are
   explained: 2010-06-10 has no T−5 session in the extract; 2022-06-22's T−5 moves to 2022-06-14
   (no ZN mark on Juneteenth 2022-06-20), which brings the 2022-06-15 FOMC statement inside the
   window. The registration allowed a difference of one or two.

## Kill criteria (both studies, `desk-v1`, USD 3k DV01 per order)

1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): +1.041 bp, t 2.04. **Pass.**
2. **Development, 2015-2018** (mean net ≤ 0 → reject): +0.218 bp (t 0.40). **Pass**, barely.
3. **Development benchmark** (H1 − (b) ≤ 0 → reject): +1.468 bp, t 1.61, 46 events. **Pass.**
4. **Validation** (mean net ≤ 0 → reject): +0.006 bp (t 0.01). **Pass**, by USD 18 an event.
5. **Stress** (development net under `tick-v1` ≤ 0 → at most watch): +0.796 bp. **Pass**; no cap.
6. **Holdout**: not run. It needs Claude, Codex, Grok and Antigravity, round 2 closed, then one run:
   H1 net > 0 **and** S6 net > 0, `validated` only if H1 NW t ≥ 1.0.

The pre-registration's rules decide, and every round-1 gate passes in both studies. A post-hoc veto
because the validation pass is fragile would break the registration; the fragility is recorded and
the holdout, with its second gate (S6), is the test that answers it.

## What it teaches

- The pre-auction cheapening of the long end against ZN exists in futures in 2010-2014 (+1.97 bp
  gross an event, t 2.5) and fades after 2015 (+0.32) and in 2019-2022 (+0.10), the decay Staff
  Report 1188 reports for the cash 30-year (6.31 bp in 2007-2014, 1.61 in 2015-2024).
- The concession is spread over T−5 to T−1; auction day adds nothing, which matches AUC-1b's
  finding that the auction-day pattern is gone.
- The full inverted V (S2: into the auction and back out) is the strongest development rule (+2.24
  bp, Holm p 0.04), and new issues beat reopenings in both windows (not registered).
- 20-year auctions on ZB show no concession (validation −0.57, t −0.79).

## What the next stage requires

1. **Brief note before the L2 dispatch** (wording only, no rule change): the 2014-10-03 reading of
   exclusion 6 and C1 (item 7 above); the deflated-Sharpe trial set (seven rules, benchmarks
   reported apart).
2. **Grok and Antigravity** (L2), blind, from the same brief and extract.
3. **Round 2** (optional, Claude and Codex now; PROCESS 2a): at most ten variants each, chosen on
   development only, validation as a veto. Both studies name candidates; Codex keeps H1 frozen and
   names S6 alone; Claude names a beta-neutral hedge, a macro-release filter (needs a release
   calendar in the extract), new issues only, S2 and S3, and expects none to fix the post-2015 decay.
   H1 stays the rule the holdout judges unless round 2 replaces it under PROCESS section 2 step 6.
4. **Holdout** (Claude, once, after the four studies and round 2): `[auc2]`, 2023-01..2026-11-20,
   plan and script committed first, the window claimed with `holdout_once.py`, receipt in
   `HOLDOUT.md`; the 25 30-year events from 2024-08 are mechanism-exposed (AUC-1b), so the split by
   period and tenor is reported beside the gate. Claude's study expects it to fail.

## Privacy at intake

Nothing removed. The desk-cost table and its parameters appear in no file: both studies load the
extract's per-root cost at USD 3k (`desk_cost.toml`, the 3k value only) and write only the per-event
cost at that size (0.102 bp an event for four orders in development), which the owner's rule of
2026-12-03 allows. `events.csv` in both folders carries per-event gross, net and the `tick-v1`
stress cost; no file holds a price (Claude's `lead_marks` / `hedge_marks` columns are mark-type
labels, `c1/c1`). The per-event tick-stress cost is one tick divided by the entry price and the
duration, so an entry mark could be backed out from it to within the rounding; this is the same
exposure OPS-1's committed daily stress carries, and it is left for the orchestrator to decide.
No tool caches were in either folder.

## Decision

Round 1 passes kill criteria 1-5 in both studies (identical results). Verdict **watch** until the
holdout (validation +0.006 bp rests on one CPI day, the 2015-2018 half on one event, tick stress
negative after 2015, deflated Sharpe 0.40-0.86), use none, stage *in study*. Next: the brief note,
Grok and Antigravity (L2), optional round 2, then the holdout once (H1 and S6 both > 0).
