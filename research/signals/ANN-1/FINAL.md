# ANN-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criterion 1: development NW t 1.30 < 1.5), stage closed, use none.**
Holding ZN long from the 15:00 mark before an employment, CPI or PPI release to the 15:00 mark on
the release day, away from FOMC-1 and EOM-1 days, earns about the announcement premium Savor and
Wilson (JFQA 2013) report, +0.44 bp of yield an event after the desk's cost in 2010-2018, but with a
t-statistic below the registered gate. The round-1 "pass" of 2026-12-05 rested on dropping one large
loss (the 2013-07-05 payroll) by a reading of "the previous session" that does not fit the extract;
it is withdrawn. The 08:30 holdout (2024-01-01..2025-07-31) was not read and stays unspent for
ATT-1 and GK-112.

## What was tested

Pre-registration `README.md` (2026-12-04, level L1 on the fast track; Amendment 1 of 2026-12-05).
H1: long ZN, USD 3k DV01, from the 15:00 mark of the session before each release day of the
Employment Situation, CPI or PPI to the 15:00 mark of the release day; a release day inside
FOMC-1's hold, on an FOMC statement day, or in a month's last three sessions is excluded. Decision
cost `desk-v1` (two orders); stress `tick-v1`. Development 2010-06-07..2018-12-31, validation
2019..2023. Kill 1: development mean net ≤ 0 or NW t < 1.5; kill 2: validation mean net ≤ 0; kill 3:
a pass raises it to L2.

## Studies

Claude and Codex (round 1, 2026-12-04, blind to each other), Grok (the L2 study, run
`grok-r1-20261206`, after Amendment 1; not blind by construction, `review_l2.md`). Antigravity was
not run: the Fable review recommended closing, and its study was removed from the queue. All three
agree on every common event to 0.01 bp (`review_r1.md`, `review_l2.md`).

| | Claude r1 | Codex r1 | Grok L2 |
|---|---|---|---|
| reading of "the previous session" | last session with a 15:00 mark | previous weekday of a synthetic calendar (Amendment 1) | previous session in the extract's own session list |
| development: events, net bp (NW t) | 265, +0.442 (1.30) | 264, +0.519 (1.54) | 265, +0.442 (1.30) |
| validation: events, net bp (NW t) | 163, +0.160 (0.30) | 162, +0.220 (0.41) | 162, +0.220 (0.41) |
| `tick-v1` stress, development | +0.27 | +0.346 | +0.269 |
| kill 1 | reject | pass by 0.04 | reject |

Sources: `review_l2.md` (table "Line by line against round 1"), `grok/REPORT.md` section (b).

## Why it is rejected

The whole difference between the studies is one event: the payroll of 2013-07-05, the largest
development loss (−19.90 bp net, `review_l2.md`). Amendment 1 dropped it on the ground that its
previous session was a July 4 half-session without a 15:00 mark. The Fable review (finding E1)
showed the extract has **no 2013-07-04 session at all**: the previous session in the data is
2013-07-03, which has both marks, and a desk following the rule would have bought at 15:00 on July 3.
Grok's L2 study, the third implementation, reads the registered text on the extract exactly that
way and fails kill 1 (t 1.30). A reading adopted after the results, resting on a wrong description
of the data, cannot carry a pass by 0.04 (`review_l2.md`, "L2 outcome"). 2019-07-05 is a different
case (the 2019-07-04 half-session exists and has no 15:00 mark) and is dropped by every literal
reading.

## Key numbers (Grok L2, the record of the L2 run; `grok/REPORT.md`)

| | development | validation |
|---|---:|---:|
| events | 265 | 162 |
| mean gross / desk net, bp | 0.496 / 0.442 | 0.274 / 0.220 |
| NW t, net (lag 4) | 1.30 | 0.41 |
| hit rate | 0.525 | 0.543 |
| annualised daily Sharpe | 0.44 | 0.16 |
| USD per event / per year at 3k | 1,325 / 40,150 | 660 / 20,860 |
| `tick-v1` stress, net (t) | 0.269 (0.79) | 0.044 (0.08) |

- **Concentration.** Best development event 2011-07-08 (+15.94), worst 2013-07-05 (−19.90); the
  mean is 0.383 without the best and 0.519 without the worst; leave-one-year-out t 0.61..1.94.
  Validation without 2022-11-10 (+31.42, a soft CPI print) is +0.026.
- **By series, development:** payrolls −0.066 (t −0.11), CPI +0.506 (t 0.90), PPI +0.932 (t 1.68).
- **Benchmark (reported, not a test):** release minus non-release days +0.691 bp in development
  (Welch t 1.92), +0.575 in validation (t 0.91); the non-release long hold lost in both windows
  (−0.249, t −1.88; −0.354, t −1.77).
- **Secondaries (six, Holm):** none survives; the closest is ZF (S3) at development t 1.48, validation
  t 0.33; the pre-release form (S6) is +0.015 (t 0.08). Deflated Sharpe of H1, 0.69 over seven trials.

## Robustness and what the Fable review added

The Fable review (`research/audit/fable_review_2026-12-05/ANN-1.md`, recommendation **PASS: close**)
re-ran both round-1 scripts (byte-identical or field-identical) and recomputed the 428 event returns
from the bars (largest difference 0.0005 bp). Its points, beyond E1 above:

- Under the amended reading, removing any one of 67 of the 264 events (25%) puts t below 1.5: the
  margin is not a margin.
- The release itself (08:29-08:35) earns nothing in development (−0.01 gross) and loses in validation
  (−0.54); the positive mean sits after the release in one window and the night before in the other.
  By series the ranking is the reverse of the risk resolved (payrolls lowest).
- Matched by weekday, release minus other days is +0.59 (t 1.5) in development and +0.45 (t 1.3)
  pooled: about the published size, not significant in 13.5 years.
- The unspent window holds about 55 events; a literature-sized premium has an expected t of 0.4
  there, so the holdout could not have settled the question. At the literature size the sleeve is
  worth about USD 130 a trading day at USD 3k DV01, Sharpe about 0.3.
- Smaller items: the two studies' month-end blackouts differ on 13 days (no release day among
  them); an unscheduled-statement exclusion that could look ahead excluded nothing (E3); nine
  holiday mornings 2012-2014 are missing from the vendor history and should be flagged in
  `configs/data_quality.csv` (E6); registration order is not auditable (E7, audit M7).

## What stays unspent

The 08:30 holdout 2024-01-01..2025-07-31 (declared for GK-112 and ATT-1; nothing of it was read for
ANN-1). Any later announcement-premium rule is a new registration; the most useful one would add
data (a long daily sample before 2010, or consensus forecasts for a surprise-adjusted test), not
another reading of this one.

## Records still carrying Amendment 1's wording

Fable finding E5: `research/briefs/signal_ann1_study.md`, `research/signals/QUEUE.md` and the
2026-12-05 row of `research/trials.csv` repeat the "after the July 4 half-session" description for
2013-07-05. The trials row is history; the 2026-12-06 row records the correction. This FINAL,
`decision.json`, the registry entry and the page state the corrected reading.

## Lessons for the textbook

1. A gate passed by 0.04 on a data-labelling choice is not a pass. When two blind studies read an
   ambiguous clause differently, report both and let the trade a desk would actually have held
   decide.
2. A pre-registration should name the session calendar it means (the exchange's trade dates, or
   the data's session list); holiday mornings missing from a vendor history change "the previous
   session".
3. The announcement premium in Treasury futures since 2010 is about the published size (0.4-0.7 bp
   an event) and indistinguishable from zero in 13.5 years; the power note said so before the data
   were read.

## Reproduce

```bash
uv run --locked python research/signals/ANN-1/claude/study.py
uv run --locked python research/signals/ANN-1/codex/study.py
uv run --locked python research/signals/ANN-1/grok/study.py
```

All three read the ATT-1 extract (`data/studies/att1`, reader `ustalpha.studies.ann1`), from which
every bar from 2024-01-01 on is absent.
