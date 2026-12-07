# INTRA-2 · Holdout A plan (fixed before the holdout is read)

Written by Claude on 2026-12-07 after round 1. Both builds agree: same 1,095 development events,
matching per-year matrix hashes (one 2017 cell differs at 2e-16), the same pooled IC across the grid
and the same choice of c. Antigravity's review found no look-ahead and the corruption test passed
(`review_r1.md`, `review_agy/REVIEW.md`). **No bar dated 2019-01-01 or later has been read for
INTRA-2.** This file and the holdout code are committed and pushed before the code runs; the run
happens once, by Claude, and its result is reported as produced.

## Frozen choices

| Item | Value |
|---|---|
| Engine | `research/signals/INTRA-2/claude/intra2.py` as of commit 69b15f0 (unchanged since); the holdout wrapper imports it and changes no input, model or rule |
| Penalty | h = 30 (primary): c = 0.01. h = 15: c = 0.001 (both builds, README section 2) |
| Walk-forward | forecast year Y in 2019, 2020, 2021, 2022 from a ridge fitted on every eligible event from 2010-06-07 to 31 December Y-1 (expanding; README section 1) |
| Events | README section 1: 08:30 BLS (`us_bls_0830`), 13:00 nominal coupon auctions (Note or Bond, competitive close 01:00 PM, not TIPS, not FRN), scheduled FOMC at `statement_et` |
| Trade rule | primary: sign(forecast) when abs(forecast) is at or above the median abs in-sample fitted forecast of the model that made it; desk-v1, USD 3k DV01 per order, two orders a trade |
| Data | extract `data/studies/intra2_ha/` (`scripts/study_extract_intra2_holdout.py`): the layout of `data/studies/intra1/` (10 roots, front by volume, rolls, desk cost at 3k, calendars) for sessions 2010-06-07 up to, not including, 2023-01-01. Holdout B (2023-01-01..2026-11-20) is not extracted |

## Data hygiene fixed now (from the review; no input, model or rule changes)

1. Weekend rows are removed from `rolls.parquet` before the engine sees them (the phantom Sunday
   2018-08-05 and any like it).
2. Half days: an event is dropped if its session is on a fixed list (the day after Thanksgiving,
   24 December, 31 December, 3 July when a weekday, Good Friday) **or** the engine's observed-bar
   rule drops it. The count dropped by each rule is reported. The development choice of c was made
   with the observed-bar rule alone; the list only removes sessions that rule should already drop.
3. Common sample: an event needs both exits (h = 15 and h = 30), as in both development builds.
4. The Codex build (`codex/intra2.py` at commit 75efd5d) runs on the same extract **as a check
   only**: its holdout IC per horizon is reported beside Claude's and plays no part in the decision.

## Decision (README section 5, unchanged)

Primary horizon h = 30. **Pass** (stage L2, verdict watch) only if all hold on holdout A:
1. IC > 0 with block-bootstrap t >= 2.0 (calendar-week blocks, 2,000 draws, seed fixed in the code);
2. mean net per event-day > 0 with NW t >= 1.65 (5 lags; event-days without a trade count as zero);
3. mean net per trade >= 0.5 x the round trip;
4. IC > 0 in at least 3 of the 4 years 2019-2022;
5. the full model's IC exceeds M0's IC on the same events.

h = 15 is judged by the same five gates with Holm over the two horizons: the horizon with the
smaller gate-1 p-value is tested at half the level (gate 1 needs t >= 2.24 instead of 2.0, gate 2
needs NW t >= 1.96 instead of 1.65); the other at the unadjusted thresholds only if the first
passes.

**Outcomes.** Reject if gate 1 fails on both horizons; the result goes to the website as the
efficiency finding for event minutes. If gates 1-4 pass and gate 5 fails: reject, reason
"first-minute ride" (GK-112C's record is updated, not reopened). If a horizon passes: verdict watch,
then holdout B is run once with the same code. `validated` needs A, B and 130 forward events with
net NW t >= 2.0 on all three joined (from 2026-12-07 a new registration is validated only at
NW t >= 2.0).

## Reported beside the decision, never deciding

IC and net by event type and by year; M0's IC and the difference; realised mean by forecast
quintile; gross and net per trade; trades a year; hit rate; best and worst day and the mean without
the five best days; the stress cost (two round trips); the secondary rule (abs(forecast) >= 3
round trips); the coefficients of each annual fit; the same frozen pipeline on ZF and ZB; the
correlation of event-day net P&L with FOMC-1 and AUC-1 event days; the Codex-build IC check.

## Power (README section 4, unchanged)

About 540 events; IC standard error about 0.043, minimum detectable IC about 0.11; the money gate
needs about 0.18 bp a trade (an IC near 0.1). The development tuning IC was 0.118 at 15 minutes and
0.072 at 30 minutes, both seen while choosing c. Expected outcome written in the README: a reject or
a positive IC under t 2 is the most likely result.

## Run

```
uv run --locked python scripts/study_extract_intra2_holdout.py
uv run --locked python research/signals/INTRA-2/holdout_intra2.py --run-holdout-once
```

The script refuses without the flag, refuses if `holdout_a/results.json` exists, refuses unless
this file and the engine equal HEAD, writes `holdout_a/REPORT.md` and `holdout_a/results.json` with
the commit hash and the SHA-256 of the engine, the wrapper and this file.

## Pre-run notes (2026-12-07, before the run; from the code build)

1. The half-day list drops one development event the observed-bar rule kept: the 2014-07-03 NFP
   release (a SIFMA early-close day). It is in the training data of every holdout fit. With the
   list and the weekend filter on, the tuning IC is 0.0718 at 30 minutes (round 1: 0.0717) and
   0.1208 at 15 minutes (round 1: 0.1184). With both switched off, the wrapper reproduces round 1
   exactly (IC, t, M0, money and matrix hashes). c stays as frozen above.
2. Holm as implemented: h = 30 is decided by its five gates at the unadjusted thresholds; h = 15 by
   Holm (the horizon with the smaller gate-1 p goes first at 2.24 and 1.96; ties to h = 30). If
   neither horizon passes, the verdict is rejected with the failing gates named; "gate 1 fails on
   both" uses the threshold Holm assigned h = 15.
3. The engine's loaders stop at 2018-12-31, so the wrapper carries thin copies over the longer
   window (same logic); everything else is imported from the unchanged engine. The Codex check reads
   the same extract with its end date set to 2022-12-31 for the run only.
4. Sleeve correlation uses the local book streams (`data/book/v1/daily_streams.parquet`, FOMC-1 H1
   and AUC-1, 2019-2022); its SHA-256 is recorded.
