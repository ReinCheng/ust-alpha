# INTRA-1 · Holdout B plan (fixed before holdout B is read)

Written by Claude on 2026-12-07 after holdout A (`FINAL.md`, `holdout_a/REPORT.md`): gates 1 and 4
passed on both horizons, gates 2 and 3 failed, so Amendment A1 applies and holdout B tests the IC
only. **No bar dated 2023-01-01 or later has been read for INTRA-1.** This file and the code are
committed and pushed before the run; the run happens once, by Claude.

## Frozen choices (unchanged from `HOLDOUT.md`)

Engine `claude/intra1.py` at 6e46071; model M2, 300 iterations, all hyperparameters and seed as in
`HOLDOUT.md`; inputs A-E (block F reported only); hygiene 1-4 of `HOLDOUT.md` (weekend rows,
fixed half-day list plus the engine rule, `days_to_me` from the reference roll table, calendars to
the window end). Walk-forward: forecast year Y in 2023, 2024, 2025 and 2026 (to 2026-11-20) from a
model fitted on every kept session from 2010-06-07 to 31 December Y-1 (holdout A years enter the
fits as past data; nothing about A changes a choice).

Data: a new extract `data/studies/intra1_hb/` with the layout of `intra1_ha` for sessions
2010-06-07..2026-11-20, checked equal to `intra1_ha` before 2023-01-01. The forward window
(from 2026-12-08) is not extracted.

## Decision (Amendment A1)

Primary horizon h = 30: **confirm** if gate 1 (IC > 0, session-block bootstrap t >= 2.0) and
gate 4 (IC > 0 in at least 3 of the 4 years 2023, 2024, 2025, 2026-to-11-20) both hold. h = 15 is
judged the same way under the Holm order of `HOLDOUT.md` (the horizon with the smaller gate-1 p
first at t >= 2.24, the other at 2.0 only if the first confirms; h = 30's own decision uses 2.0).

- Confirmed on a horizon: INTRA-1's frozen forecast at that horizon becomes a **book input**
  (verdict watch, use combination candidate): it may be used to net and time the orders of admitted
  sleeves (BOOK v2, EXEC-1), at no added round trip, never as a sleeve with its own risk. Its use is
  then judged on the book's forward ledger.
- Not confirmed on either horizon: INTRA-1 is closed (verdict rejected, use none), and the
  efficiency finding for intraday ZN is published with both holdouts.

Gates 2 and 3, the decile table, ZF and ZB replication, block F, the Codex check and book
correlations are reported beside the decision and never decide.

## Power

Holdout B has about 960 sessions (2023-2026-11-20); at the holdout A IC (about 0.024) and its
standard error (0.0085 at 30 minutes, 0.0055 at 15), the expected t is about 2.8 and 4.0, so a
confirmation is the more likely outcome if the IC is stable; 2022-like years (IC below zero) would
break gate 4.

## Run

```
uv run --locked python scripts/study_extract_intra1_holdout.py --holdout-b
uv run --locked python research/signals/INTRA-1/holdout_intra1.py --run-holdout-b-once
```

The script refuses without the flag, refuses if `holdout_b/results.json` exists, refuses unless
this file, `HOLDOUT.md`, the README and the engine equal HEAD, and writes `holdout_b/REPORT.md` and
`holdout_b/results.json` with the commit hash and SHA-256s.

## Pre-run notes (2026-12-07, before the run; from the code build)

1. Extract `data/studies/intra1_hb/` (sessions 2010-06-08..2026-11-20) equals `intra1_ha` on every
   row before 2023-01-01. The 2026 option partitions run to 2026-11-30 in the source and are cut at
   2026-11-20 (rows checked equal to the source); three auction rows and three Fed operation rows
   after 2026-11-20 are cut from the calendars.
2. On the B extract (development rows only) the wrapper reproduces round 6 exactly (h15 IC 0.0200
   t 3.29, h30 0.0233 t 2.57, M2 300, identical matrix hashes).
3. The run also refuses unless `holdout_a/results.json` equals HEAD and records the A1 outcome.
4. 2026 (to 11-20) counts as one of the four years of gate 4, as planned. Reported-only items
   (Codex check, block F, book correlations) first touch B data at the run; an error there is
   recorded and does not stop the run or change the decision.
5. Stage and use after the run are set in `decision.json` by Claude: confirmed -> verdict watch, use
   combination candidate (book input), stage closed for the holdout phase; not confirmed -> closed,
   rejected, none.
