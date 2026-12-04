# POL-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month per unit (NW t) [months] | +0.011 (0.01) [103] | −0.011 (−0.01) [103] |
| H1 validation, net (NW t) [months] | −1.253 (−0.90) [47] | −1.174 (−0.84) [47] |
| Mean abs. weight (dev); long-curve share | 0.620; 50% | 0.620; 50% |
| Kill criteria 1 and 2 | reject, reject | reject, reject |

The positions are identical (mean |w| equal to 1e-12); the 0.02-0.08 bp differences come from how
seven missing month-end marks were handled (Codex delayed the rebalance to the next common mark;
Claude used the C1 fallback within the session and moved 2020-06-30 to 06-29). Neither changes a
verdict.

## What it teaches

- **Fiscal-policy uncertainty carries no curve premium at a one-month horizon after 2010.** Gross
  development P&L is +0.02 to +0.04 bp a month; the position is long the curve half the time.
- **The static curve beats it.** H1 minus the static long-ZN/short-ZT position: −1.23 bp (t −1.05) in
  development and −2.30 bp (t −2.70) in validation (Claude). The rule mostly removed the curve's own
  steepening premium. The VIX version does no better.
- **The P&L is the ZT leg's.** In Codex's leg attribution the ZT leg earns and the ZN leg loses: the
  2010-2015 zero lower bound did not pin the front as much as expected (ZT moved less than 1 bp in at
  most one month a year).
- Position correlation with CARRY-1's rebuilt carry sign is 0.59 in development: in 2010-2014 both are
  long the steep curve.
- No secondary survives Holm (Codex: all adjusted p = 1.000; Claude's best, the daily index averaged
  over 21 sessions, +1.20 bp, t 1.03, Holm p 0.90). S1 (monetary-policy uncertainty) is significantly
  negative (t −1.57): the opposite of the paper's sign at the long end.

## Data notes

The extract carries a session dated 2018-08-05 (a Sunday) with no marks (CARRY-1 extract; logged for
the extract owner, no effect here). The EPU file is the 2026-12-04 revised vintage, not real time.

## Decision

Verdict **rejected** (kill criteria 1 and 2, both studies), use none. Not raised to L2. Stage stays *in
review* until Grok and Antigravity report; the holdout stays unspent.
