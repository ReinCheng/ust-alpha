# ANN-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other, from `research/briefs/signal_ann1_study.md`. Grok and Antigravity are pending in
`research/signals/pending_studies.toml`.

## The two studies agree on every common event

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/event (NW t) [events] | +0.519 (1.54) [264] | +0.442 (1.30) [265] |
| H1 validation, net (NW t) [events] | +0.220 (0.41) [162] | +0.160 (0.30) [163] |
| Development under the tick stress | +0.346 | +0.27 |
| Kill criterion 1 | pass (by 0.04) | reject |

Matching the two event lists (Claude's `events.csv`, Codex's `results.json`): 426 events are in both,
and on every one the gross return agrees to 0.01 bp. The whole difference is **two events Codex
dropped and Claude traded: the NFP releases of 2013-07-05 and 2019-07-05**. Codex took the CME
"session" of July 4 (a holiday half-session with no afternoon) as the session before the release,
found no 15:00 mark, and dropped the event. Claude took July 3, the last session with a 15:00 mark.
Both July 3 sessions have complete 14:00-14:59 bars. 2013-07-05 is Claude's worst development event
(−19.9 bp, the taper-era payroll); removing it alone lifts Claude's mean from +0.44 to +0.52.

## Ruling

The convention fixed after TSM-1 and HLW-1 applies (**C1**: a session without a 15:00 mark is
skipped; it is not a reason to drop a trade), and the bond market was closed on July 4. Claude's
reading is the registered rule; Codex's pass depends on a coverage artefact removing one large loss.
**H1 is rejected at kill criterion 1 (development NW t 1.30 < 1.5).**

What the studies do show, consistently:

- Release days beat other days: release minus non-release is about +0.6 bp in both windows (Claude:
  Welch t 1.76 in development), the direction and rough size of Savor and Wilson. But outside FOMC
  and month-end days, holding ZN long on ordinary days lost money (−0.19 bp a day in development), so
  the long-only release-day trade earns less than the difference.
- By series (Claude, development): PPI +0.93 (t 1.68), CPI +0.51, NFP −0.07. Not a registered
  hypothesis; not chased.
- Validation is positive only through one event (2022-11-10, the soft CPI: +31 bp); without it the
  mean is about zero.

## Decision

Verdict **rejected**, use none. Not raised to L2. Grok and Antigravity still run it (with C1 in the
brief) because the result sits near the gate; a pass in either reopens the question with a new
holdout choice before any holdout data are read. Stage stays *in review* until then.

## Addendum (2026-12-05, results audit, finding M3): the ruling above is withdrawn

The ruling applied convention C1, which entered the brief (bf41bbc) after both results were seen.
README Amendment 1 (2026-12-05) states that the pre-registered drop rule binds: an event whose
previous CME session (a holiday half-session included) has no 15:00 mark is listed and dropped.
Under that literal reading both studies drop the same two events (2013-07-05 in development,
2019-07-05 in validation; one in each window, not "two post-July-4 payrolls" in development as
written in the summaries).

Claude's study re-scored under the literal reading (its own `events.csv` with the two events
removed and its own Newey-West t; the published figures reproduce to the third decimal, so no rerun
of `study.py` was needed):

| | Codex | Claude (literal reading) |
|---|---|---|
| H1 development, net bp/event (NW t) [events] | +0.519 (1.54) [264] | +0.519 (1.54) [264] |
| H1 validation, net (NW t) [events] | +0.220 (0.41) [162] | +0.220 (0.41) [162] |
| Development under the tick stress | +0.346 | +0.346 |
| Kill criterion 1 (development net ≤ 0 or NW t < 1.5) | pass (by 0.04) | pass (by 0.04) |
| Kill criterion 2 (validation net ≤ 0) | pass | pass |

**Round 1 outcome: ANN-1 passes round 1** (kill criteria 1 and 2 pass in both studies). By kill
criterion 3 and `PROCESS.md` sections 1 and 2a it is raised from L1 to L2: Grok and Antigravity study
it blind from the same brief (now stating the literal reading), and a holdout (the 08:30 holdout or a
forward window) is chosen before any holdout data are read. Verdict `watch`, use none, stage *in
study*. The pass is thin and the caveats above stand: the development t clears the gate by 0.04 only
because one large loss (2013-07-05, −19.9 bp) is dropped by a data rule; validation is positive only
through 2022-11-10 (+31 bp); the power note says a pass needs a premium about twice the published one.
