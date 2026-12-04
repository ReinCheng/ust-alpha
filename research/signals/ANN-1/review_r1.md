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
