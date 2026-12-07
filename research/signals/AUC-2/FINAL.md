# AUC-2 · Final (Claude, 2026-12-06)

**Decision: `watch` by the letter of the registration (kill criteria 1-5 passed in round 1; the
holdout was declared and not run), stage closed, use none. Stopped for futility by README
Amendment 2 after the Fable review.** `watch` here means "passed its development gates on the
2010-2011 auctions; not pursued", not "promising". The DV01-neutral short of the long-end future
against ZN into each 30-year (and, from 2020-05, 20-year) auction earned +1.04 bp an event in
2010-2018 after the desk's cost, but 62% of that profit came from 15 auctions in 2010-2011; over the
156 events of 2012-2022 it earned +0.25 bp (t 0.6). The registered holdout could not have separated
a small auction effect from a drift of the spread, so it was not spent: the 2023-2026 window stays
unread for this family and footprint.

## What was tested

Pre-registration `README.md` (2026-12-05, level L2 on the fast track; Amendment 1 of 2026-12-05,
readings only; Amendment 2 of 2026-12-06, stop). H1: from the 15:00 mark five sessions before each
30-year auction (20-year from 2020-05) to the 15:00 mark of auction day, short USD 3k DV01 of UB
(30-year) or ZB (20-year) and long USD 3k DV01 of ZN; windows holding an FOMC statement or one of a
month's last three sessions are excluded. Decision cost `desk-v1` (four orders, about 0.10 bp an
event); stress `tick-v1`. Development 2010-06-07..2018-12-31 (30-year auctions only), validation
2019..2022, holdout 2023-01-01..2026-11-20 (needing H1 and secondary 6 both positive).

Kill criteria: (1) development mean net ≤ 0 or NW t < 1.5; (2) 2015-2018 mean net ≤ 0; (3) H1 minus
matched non-auction weeks ≤ 0; (4) validation mean net ≤ 0; (5) `tick-v1` development net ≤ 0 caps
at watch; (6) holdout.

## Studies

Claude and Codex, round 1 (2026-12-05), blind to each other, trade the same 171 events and agree to
5×10⁻⁵ bp (`review_r1.md`). Grok and Antigravity (the L2 studies) were not run: Amendment 2 removed
them after the Fable review, whose own implementation is a third match event by event.

## Key numbers (both studies, desk cost, bp of yield per event; `review_r1.md`, `claude/REPORT.md`)

| sample | events | net (NW t) | gate |
|---|---:|---|---|
| development 2010-2018 | 96 | +1.041 (2.04) | kill 1 passes |
| development 2010-2014 | 48 | +1.864 (2.33) | |
| development 2015-2018 | 48 | +0.218 (0.40) | kill 2 passes; −0.047 without 2015-05-14 |
| H1 − matched non-auction weeks, development | 46 | +1.468 (1.61) | kill 3 passes |
| validation 2019-2022 | 75 | +0.006 (0.01) | kill 4 passes by USD 18 an event; −0.358 without 2022-11-10 |
| `tick-v1` stress, development | 96 | +0.796 | kill 5 passes; −0.021 in 2015-2018, −0.247 in validation |

Validation by tenor: 30-year +0.37 (46 events), 20-year −0.57 (t −0.79, 29 events). Secondary 6
(T−5 to T−1, the part no earlier study had read) +1.054 (t 2.39) in development and +0.180 (t 0.33)
in validation. The full inverted V (S2, into the auction and back out) +2.243 (t 2.51, Holm p
0.036-0.043) in development. Deflated Sharpe of H1, 0.40-0.86. USD 3,122 an event in development,
USD 18 in validation, at USD 3k DV01 (`claude/REPORT.md`).

What the round-1 review found beyond the gates (`review_r1.md`, Critique):

- Validation passes on one CPI day (2022-11-10, +26.91), when ZN rallied far more than UB: the hedge
  leg, not the long end, made the gain.
- The fixed-duration hedge loads −0.26 on the window's ZN yield change (NW t −4.3): the spread gains
  when yields fall.
- The hedge carries its own auction: every kept 30-year window contains the 10-year auction, usually
  at T−1, so H1 measures the 30-year concession net of the 10-year one.
- The step into auction day adds nothing (−0.01 in development); the move sits in T−5..T−1.

## Why the holdout was not run (Amendment 2)

The Fable review (`research/audit/fable_review_2026-12-05/AUC-2.md`, recommendation **PASS: close**)
re-ran Claude's study (all 184 × 29 event cells identical) and rebuilt the 171 events with its own
code. By year the net is +4.10 (2010), +4.12 (2011), then −0.99, +1.88, +1.18, +2.17, −0.38, +0.20,
−1.12 (2018) (also `claude/REPORT.md`):

| period | events | mean net (NW t) | median | share positive |
|---|---:|---|---:|---:|
| 2010-2011 | 15 | +4.11 (3.25) | +2.17 | 80% |
| 2012-2014 | 33 | +0.84 (0.95) | 0.00 | 52% |
| 2015-2018 | 48 | +0.22 (0.40) | −0.09 | 48% |
| 2019-2022 | 75 | +0.01 (0.01) | −0.61 | 45% |
| 2012-2022 pooled | 156 | +0.25 (0.59) | −0.26 | 47% |

Each window's mean rests on one macro shock to the curve, not a supply story: the window entered
45 minutes after the November 2010 asset-purchase statement (2010-11-10, +17.2), the May 2015
global long-end sell-off (+12.7) and the November 2022 CPI day (+26.9). A simulation from the seen
events with the holdout's mix (43 thirty-year, 46 twenty-year events) shows the registered holdout
gate passes 42% of the time with no auction effect and returns `validated` 16% of the time; a drift
of the spread of half a bp per window (validation had one, downward) lifts that to 81% and 53%. A
pass would not have been evidence of an auction effect, and a fail would not have been evidence
against a 0.5 bp one. At +0.25 to +0.5 bp an event the prize is about USD 36-140 a trading day at
USD 3k DV01.

Three best-form variants, each declared with a bar before it was computed (pooled 2012-2022 NW t ≥
2.0 and both later periods positive), all missed it:

| variant | pooled 2012-2022 net (NW t) | note |
|---|---|---|
| exit at 12:59 on auction day (before the results) | +0.48 (1.21) | the spread gives back 0.22 bp from 12:59 to 15:00 |
| level-neutral hedge (beta from earlier non-auction windows) | +0.53 (1.45) | gross |
| UB against ZB (30-year events, the nearest clean hedge) | +0.45 (1.93) | 2015-2018 −0.04; noise 2.3 bp an event against 5.5 |

UB against ZB is the one form with a usable signal-to-noise ratio (all seen events +0.54, t 2.47),
but it is one of about ten rules now scored on these events and its later half is not positive; the
reviewer does not propose it.

Smaller corrections from the review: `claude/REPORT.md` says the grid has 3,236 sessions; the
results file and Codex say 3,141 (already noted in `review_r1.md`). The power note's holdout
standard error (0.69 bp) and cost (0.2 bp) were conservative: about 0.47 bp and 0.10 bp.

## What stays unspent

The 2023-01-01..2026-11-20 holdout (89 events expected; the auction-day session of the 25 30-year
events from 2024-08 had already been read by AUC-1b) and the forward window from 2026-12-01. With
AUC-1 (intraday) rejected, the auction-pressure family in Treasury futures is closed at both
horizons. A UB-against-ZB follow-up would be its own registration, judged once on the 43 unspent
30-year events at t ≥ 2.

## Lessons for the textbook

1. A gate passed by the letter can carry no information: kill 4 passed by USD 18 an event, less
   than the cost difference between a 30-year and a 20-year event.
2. Look at the effect by year before calling it "a 2010-2014 effect that faded": here it was 15
   crisis-period auctions.
3. A holdout gate tested against zero cannot separate the effect from the spread's own drift; give
   the holdout the same benchmark development had, or do not spend it.
4. The hedge leg is part of the hypothesis: ZN carries the 10-year auction inside nearly every
   30-year window and twice the noise of the nearest clean hedge.

## Reproduce

```bash
uv run --locked python scripts/study_extract_auc2.py
uv run --locked python research/signals/AUC-2/claude/study.py
uv run --locked python research/signals/AUC-2/codex/study.py
```

Both read `data/studies/auc2` (reader `ustalpha.studies.auc2`), which holds no session from
2023-01-01 on.
