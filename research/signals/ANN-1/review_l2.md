# ANN-1 · Review of the L2 study and close (Claude, 2026-12-06)

The Grok study (`grok/`, run `grok-r1-20261206`), started as an L2 study after the round-1 pass on
README Amendment 1, from `research/briefs/signal_ann1_study.md`, on the ATT-1 extract. The Fable
review (`research/audit/fable_review_2026-12-05/ANN-1.md`) recommends **PASS: close**; Antigravity's
study was removed from the queue on that basis and Grok's run, already in progress, is kept as the
record of the L2 run. The 08:30 holdout (2024-01-01..2025-07-31) was not read by anyone.

## Line by line against round 1

Desk cost `desk-v1`, USD 3k DV01 per order, two orders an event; NW t across events (lag 4).
Readings of "the previous session" as in the Fable review: A = last session with a 15:00 mark
(Claude, blind); B = previous weekday of a synthetic calendar (Codex, blind; Amendment 1);
C = previous session in the extract's own session list (the literal text on the data named).

| | Claude r1 (A) | Codex r1 (B) | Grok L2 |
|---|---|---|---|
| reading | A | B | **C** (states it: 2013-07-04 is not a session in the extract) |
| H1 development: events | 265 | 264 | 265 |
| gross / net bp per event | +0.496 / +0.442 | net +0.519 | +0.496 / +0.442 |
| NW t | 1.30 | 1.54 | **1.30** |
| H1 validation: events | 163 | 162 | 162 |
| net bp per event (NW t) | +0.160 (0.30) | +0.220 (0.41) | +0.220 (0.41) |
| stress `tick-v1`, development / validation | +0.27 / | +0.346 / | +0.269 / +0.044 |
| 2013-07-05 payroll (−19.90 net) | traded | dropped | traded (entry 2013-07-03) |
| 2019-07-05 payroll | traded | dropped | dropped (2019-07-04 half-session, no 15:00 mark) |
| best / worst development event | | | 2011-07-08 +15.94 / 2013-07-05 −19.90 |
| leave-one-year-out t, development | | | 0.61 .. 1.94 |
| validation without 2022-11-10 (+31.42) | about 0 | | +0.026 |
| release − non-release, development (Welch t) | +0.63 (1.76) | +0.73 (2.05) | +0.691 (1.92) |
| by series, development: NFP / CPI / PPI | −0.07 / +0.51 / +0.93 | | −0.066 / +0.506 / +0.932 (t 1.68) |
| secondaries: best development t, Holm | none survives | none survives | S3 ZF t 1.48, Holm 0.42; none survives |
| S6 pre-release, development net (t) | about 0 | | +0.015 (0.08) |
| deflated Sharpe, H1 development | | | 0.69 (7 trials) |
| kill 1 (dev net > 0 and t ≥ 1.5) | reject | pass by 0.04 | **reject** |
| kill 2 (val net > 0) | pass | pass | pass |

Grok's event returns agree with round 1 on every common event (its development set equals Claude's,
its validation set Codex's). It is the third implementation and the first written after Amendment
1, and it reads the registered text on the extract exactly as the Fable review's finding E1 does:
the extract has no 2013-07-04 session, so the previous session of the 2013-07-05 payroll is
2013-07-03, which has both marks; the event is traded and kill criterion 1 fails (t 1.30). It
names the conflict with Amendment 1's example in its report. 2019-07-05 is a different case and is
dropped by all three literal readings. Grok also lists 2014-10-03 (a payroll Friday with no session
row) and five Good Fridays as drops, and reports the release-minus-other difference near the
literature size and not significant.

## Blindness

**Not blind by construction.** Grok's worktree (`ann1-grok`, at 95d9588) held `ANN-1/claude`,
`codex`, `review_r1.md` (with the addendum) and `decision.json`, and the brief carried Amendment 1.
A search of its four run logs finds those files named only in the prompt, no read. Its reading
departs from the amendment the brief told it to follow, which argues against copying; but it cannot
count as a blind vote between readings.

## Code and records

- Causality: every mark replaced, and separately every price after each entry, leaves events,
  exclusions and positions unchanged. Ticks by instrument id, symbol and date. Accounting: 488
  calendar days = 427 traded + 53 excluded + 8 listed drops.
- Files: `REPORT.md`, `results.json`, `study.py`, `trials.jsonl`, `h1_net.png`. No scratch files,
  no tool folders (`.grok/sandbox.toml` at the worktree root: out of scope, not copied). `study.py`
  passes `ruff check` and `ruff format --check` as taken in.
- **Privacy.** `results.json` lists events with gross and desk net at USD 3k (public under
  `PROCESS.md` section 8); no per-row price or stress. Nothing removed.
- Trials: 32 Grok records appended to `trials.jsonl` (62 in all).

## L2 outcome: closed, rejected

With the Fable review (PASS) and Grok's study as the record of the L2 run: **kill criterion 1 is
not passed.** Development +0.442 bp an event, t 1.30, with the 2013-07-05 payroll held from the last
15:00 mark before it (the exchange's trade date and the trade a desk would have held); +0.519, t
1.54, only when that event is dropped on a session the data do not contain. Amendment 1's
description of 2013-07-05 ("after the July 4 half-session") is wrong for this extract (Fable E1),
and a reading chosen after the results cannot carry a pass by 0.04. Stage **closed**, verdict
**rejected**, use **none**; not raised further; no holdout run (the 08:30 window stays unspent for
ATT-1 and GK-112). Antigravity's study is not owed.

What the study shows, for the page: release days beat other days by about +0.6 bp (the published
size of Savor and Wilson; +0.45 weekday-matched per Fable), not significant in 13.5 years, and the
long-only release-day trade does not clear the desk's gate. The CPI-and-PPI subset is not a reopen
(seen in both windows, best of several subsets; Fable section 3).

Records still carrying Amendment 1's wording (Fable E5) to correct at the FINAL: the brief
(`research/briefs/signal_ann1_study.md`), `QUEUE.md`, and the 2026-12-05 row of
`research/trials.csv` (kept as history; today's row records the correction). FINAL, page and
registry entry follow.
