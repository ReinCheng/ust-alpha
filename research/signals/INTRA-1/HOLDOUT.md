# INTRA-1 · Holdout A plan (fixed before the holdout is read)

Written by Claude on 2026-12-07 after round 1 and the two-step reconciliation. Both builds agree:
all six round-6 matrix hashes (h 15 and 30 x 2016-2018) are identical, and both choose M2
(gradient boosting) with 300 iterations at both horizons (`review_r1.md`). Antigravity's review
found no look-ahead and the corruption test passed (`review_agy/REVIEW.md`). **No bar dated
2019-01-01 or later has been read for INTRA-1.** This file and the holdout code are committed and
pushed before the code runs; the run happens once, by Claude, and its result is reported as
produced.

## Frozen choices

| Item | Value |
|---|---|
| Engine | `research/signals/INTRA-1/claude/intra1.py` as of commit 6e46071 (unchanged since); the holdout wrapper imports it and changes no input, model or rule |
| Model | M2 `HistGradientBoostingRegressor`, 300 iterations, max depth 3, learning rate 0.05, l2 1.0, early stopping off, min samples per leaf 2000, seed 20261207; the same at h = 15 and h = 30 (both builds) |
| Inputs | blocks A-E (primary) exactly as the engine builds them, including the step-2 readings (R4 actual scheduled times, FRN excluded; no decision at 14:25 for h = 30). Block F (options) is secondary: reported, never decides |
| Walk-forward | forecast year Y in 2019, 2020, 2021, 2022 from a model fitted on every kept session from 2010-06-07 to 31 December Y-1 (expanding; README section 1); winsorisation and z-scores from each fit's training rows |
| Trade rule | primary: sign(forecast) when abs(forecast) is at or above the 90th percentile of abs in-sample fitted forecast of the model that made it; one open position per horizon; flat by 14:55; desk-v1, USD 3k DV01 per order, two orders a trade |
| Data | extract `data/studies/intra1_ha/` (`scripts/study_extract_intra1_holdout.py`): the layout of `data/studies/intra1/` (10 roots, front by volume, rolls, the BLS, coupon auction, FOMC and Fed Treasury operation calendars, ZN options, desk cost at 3k) for sessions 2010-06-07 up to, not including, 2023-01-01, checked equal to `intra1` before 2019. Holdout B (2023-01-01..2026-11-20) is not extracted |

## Data hygiene fixed now (from the reviews; no input, model or rule changes)

1. Weekend rows are removed from `rolls.parquet` before the engine sees them (the engine already
   drops them as `non_weekday`; the filter makes it explicit).
2. Half days: a session is dropped if it is on a fixed list (the day after Thanksgiving,
   24 December, 31 December, 3 July when a weekday, Good Friday) **or** the engine's rule drops it
   (no ZN bar closing in 14:55-15:00, or coverage). The count dropped by each rule is reported. The
   development choice was made with the engine's rule alone; the list only removes sessions that
   rule should already drop.
3. `days_to_me` (Antigravity's finding 1): counted from the ZN weekday sessions of the reference
   roll table `data/ref/v1/rolls_volume.parquet`, which runs past the window, not from the
   extract's last session. Holdout A ends on 31 December, so on A the two counts should agree; the
   wrapper reports every session where they differ and uses the roll-table count. Holdout B (ends
   2026-11-20) needs this fix.
4. Calendars: the engine's loaders stop at 2018-12-31; the wrapper carries thin copies with the
   end date 2022-12-31 (same logic, including the refunding-week flag from 10-year new-issue
   auctions in February, May, August and November).
5. With fixes 1-3 switched off, the wrapper must reproduce the round-6 development result exactly
   (tuning IC, t, chosen model and the six matrix hashes) before it predicts any holdout row; it
   refuses otherwise. With them on, the tuning IC is reported beside round 6.
6. The Codex build (`codex/intra1.py` at commit bacd1e0) runs on the same extract **as a check
   only**: its holdout IC per horizon is reported beside Claude's and plays no part in the decision.

## Decision (README section 5, with one amendment written now)

Primary horizon h = 30. **Pass** (stage L2, verdict watch) only if all hold on holdout A:
1. IC > 0 with session-block bootstrap t >= 2.0 (non-circular moving blocks of 5 sessions, 2,000
   draws, seed fixed in the code; step-2 reading);
2. mean daily net P&L > 0 with NW t >= 1.65 (5 lags; sessions without a trade count as zero);
3. net per trade >= 0.5 x the round trip;
4. IC > 0 in at least 3 of the 4 years 2019-2022.

h = 15 is judged by the same gates with Holm over the two horizons, implemented as in INTRA-2:
h = 30 is decided at the thresholds above; h = 15 needs gate 1 t >= 2.24 and gate 2 NW t >= 1.96
if its gate-1 p is the smaller of the two, else the unadjusted thresholds only after h = 30 passes.

**Outcomes.**
- Reject if gate 1 fails on both horizons: INTRA-1 is closed and the result goes to the website as
  the efficiency finding for intraday ZN.
- Pass on a horizon: verdict watch; holdout B is run once with the same code (all four gates,
  years 2023-2026). `validated` needs A, B and 120 forward sessions with net NW t >= 2.0 joined.
- **Amendment A1 (2026-12-07, written before any holdout row is read): IC without money.** If
  gate 1 (and gate 4) pass on a horizon while gate 2 or 3 fails, INTRA-1 is rejected as a stand-alone
  sleeve, and the forecast is recorded as a *forecast-layer candidate*: holdout B is then run once
  to test gates 1 and 4 only. If B confirms them, the frozen forecast may be used as an input to
  the book's netting and execution timing (BOOK v2, EXEC-1), never as a sleeve with its own risk.
  If B fails, the forecast is closed. Why: README section 4 already named this as the most likely
  outcome, and an IC of about 0.02 is worth having only where it acts on trades the book makes
  anyway (it is too small to pay a round trip of its own).

## Reported beside the decision, never deciding

IC and net by year; realised mean by forecast decile; gross and net per trade; trades per day;
turnover; hit rate; best and worst day and the mean without the five best days; long share and the
correlation of daily P&L with ZN's own daily return; P&L by time of day; a one-bar-later fill; the
stress cost (two round trips); the secondary rule (abs(forecast) >= 3 round trips); block F
(IC with and without); the same frozen pipeline on ZF and ZB (blocks C and E use the replicated
root, as both builds coded it); correlation of daily net P&L with the book streams EOM-1 ZF,
OPS-1 H1 and FOMC-1 H1 (`data/book/v1/daily_streams.parquet`, its SHA-256 recorded); the Codex-build
IC check.

## Power (README section 4, unchanged)

About 1,000 sessions and 12 non-overlapping 30-minute targets a session: IC standard error about
0.011, minimum detectable IC about 0.028. Break-even needs IC about 0.035 at 30 minutes and 0.050
at 15 minutes. The development tuning IC was 0.0233 (t 2.6) at 30 minutes and 0.0200 (t 3.3) at
15 minutes, both seen while choosing the model. Expected outcome written in the README: the IC
test passes at 0.02-0.04 while the money test fails; under Amendment A1 that leads to holdout B
for the IC only.

## Run

```
uv run --locked python scripts/study_extract_intra1_holdout.py
uv run --locked python research/signals/INTRA-1/holdout_intra1.py --run-holdout-once
```

The script refuses without the flag, refuses if `holdout_a/results.json` exists, refuses unless
this file, the README and the engine equal HEAD, writes `holdout_a/REPORT.md` and
`holdout_a/results.json` with the commit hash and the SHA-256 of the engine, the wrapper and this
file.

## Pre-run notes (2026-12-07, before the run; from the code build)

1. Development reproduction (`holdout_intra1.py --dev-check`, development rows only): with the
   hygiene off, round 6 is reproduced exactly at both horizons (all eight specs' pooled IC within
   6e-7, M2 300 chosen, identical matrix hashes and grid counts; h = 15 IC 0.0200 t 3.29, h = 30 IC
   0.0233 t 2.57). With the hygiene on (731 tuning sessions instead of 734): h = 15 IC 0.0220
   t 3.56, h = 30 IC 0.0247 t 2.69. The model stays as frozen above.
2. The half-day list drops 10 development sessions the engine's rule kept (five 3 July and five
   31 December sessions, 2012-2018; three of them in 2016-2018). `days_to_me` from the roll table
   equals the engine's value on every development session. One weekend row per root is removed.
3. Holm as implemented (the INTRA-2 code): h = 30 is decided by its four gates at the unadjusted
   thresholds; for h = 15, the horizon with the smaller gate-1 p is tested first at 2.24 / 1.96 and
   the other at 2.0 / 1.65 only if the first passes (ties to h = 30). "Gate 1 fails on both" uses
   the threshold Holm assigned h = 15. Amendment A1 uses the same order for gates 1 and 4 (h = 30:
   its unadjusted gates 1 and 4).
4. Reported-only items are each wrapped so that an error is recorded in the report rather than
   stopping the one run. The Codex check may differ on 2020 Fed operation clocks (the Codex build
   counts a subset of the operation types); development was identical (731 sessions, forecast
   correlation 1.0). In the ZF and ZB replications `days_to_me` uses the ZN roll-table sessions.
5. On development the decision function already returns Amendment A1's branch (IC passes, money
   fails) at both horizons: that is the expected holdout outcome written in the README.
