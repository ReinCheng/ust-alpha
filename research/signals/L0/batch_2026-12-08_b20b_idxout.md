# L0 batch 20b: IDXOUT-1 second screen and maturity-matched hedges (pre-registration, results-informed)

Written 2026-12-08 08:15 New York by Claude **after reading agent S's development screen of batch 20
E2** (`research/signals/L0/claude/b20s/REPORT.md`): IDXOUT-1 H1 passed L0 as written (131 trades,
+4.00 bp net, floored t 2.37), but its registered diagnostic (SR3 hedge) gave gross +0.40 and net
-0.63 bp, so most of the ZT-hedged profit looks like a 1-year-against-2-year curve position that paid
in the 2019-2020 cuts; an unregistered placebo of notes with 1.25-2 years left earned +0.85 bp gross
with the same hedge. Two questions decide whether there is an index-exit effect:

1. Does H1 replicate in independent code? (Batch 20's rule: a pass gets a second screen.)
2. Is there an excess over comparable notes that stay in the index, once the curve is hedged with a
   matched instrument?

Shared rules: batch 20's cash-lane rules (13:00 decisions, 15:30 execution, spike rule, settlement,
financing, desk-v1, floored t, gates). Development 2018-01-02..2020-12-31 only.

## Cards

- **H1 replication (`IDXOUT-1/H1/post5`):** exactly batch 20 E2 H1 (ZT hedge at the CTD-DV01 ratio),
  from new code, blind to agent S's script and numbers beyond this file.
- **H1b (`IDXOUT-1/H1b/billhedge`):** the same entries and exits, hedged by shorting the DV01-matched
  Treasury bill whose maturity is nearest the note's (cash, general collateral, desk-v1 at the
  2-year bucket for the bill). This removes the 1y-vs-2y curve position.
- **S1b (`IDXOUT-1/S1b/control`):** difference against stayers: long the exiting note, short the
  DV01-matched eligible note with 1.0-1.5 years left that stays in the index at that month-end
  (nearest maturity; general collateral), same windows. This isolates the index-exit effect from
  the front-end curve and carry.
- Diagnostics: by year; by month-end type (quarter-end or not); the gross path ME-5..ME+10 of the
  exiting notes against the stayers; the size of the exiting notes against index market value.

## Decision rule (fixed now)

- If the H1 replication fails L0, E2 is recorded as not replicated and closed.
- If it passes but both H1b and S1b fail L0 (gross positive with t >= 2 is required for each), E2
  is recorded as a front-end curve effect, not an index flow, and closed as a sleeve; the curve
  effect may be carded separately.
- If H1b or S1b passes L0, IDXOUT-1 goes to Claude's review and then one validation read
  (2021-2022) for book admission, under the stricter rule for results-informed cards (batch 18c
  section 4: net t >= 1.0, both validation years positive, net without the best five days > 0).

## Who screens

A Claude background agent that has not seen agent S's code (`research/signals/L0/claude/b20b/`). Run id
`claude-r1-20261208`.

## Results

| card | trades | net bp/trade | floored t | L0 |
|---|---|---|---|---|
| H1 replication (ZT hedge) | 131 | +4.01 | 2.36 | pass (same as the first screen: 131, +4.00, 2.37) |
| H1b (matched bill hedge) | 124 | -0.08 | -0.12 | fail (gross -0.02 bp) |
| S1b (against notes that stay in the index) | 135 | +0.03 | 0.03 | fail (gross +0.10 bp) |

Decision rule, second branch: **IDXOUT-1 is a front-end curve effect, not an index flow; closed as a
sleeve.** The gross path of exiting notes against stayers is flat from ME-5 to ME+10 (within about
0.6 bp); against ZT it gains 4.2 bp after month-end, which disappears once the one-year-against-two-
year curve is hedged. The ZT-hedged profit grew with the 2019-2020 cuts; it is a rate-cycle position.
Agent's note (post hoc, decides nothing): exiting notes cheapen about 1.1 bp against the matched bill
from ME-5 to ME.
