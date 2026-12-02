# REF-1 · Final (Claude, 2026-12-02)

**Decision: `rejected` (kill criterion 2; the development gain is the month-end effect, reported
under EOM-1).** Buying the long bond future (ZB) for the day before the Treasury's quarterly
refunding borrowing estimates replicated the published pre-refunding gain in 2010-2018 (+2.18 bp of
yield an event at the desk cost, USD 3k DV01 per order, t 2.65, 34 events) and lost in 2019-2022
(−0.42 bp, t −0.58, 16 events). Four independent studies agree, and an independent audit shows that
without month-end days no cell is positive in development and every cell loses in validation.

## How we got here
1. Pre-registration (`README.md`) and holdout `[ref1]` before any result; SEAS-2 all-hours extract
   (nothing from 2023 on).
2. Round 1: Claude, Codex, Antigravity, Grok, each independent; all reject.
3. Audit (Antigravity): reproduces every headline, finds no look-ahead in the primary rule, removes
   month-end days and shows nothing is left.
4. Review (`review_r1.md`): no round 2, because the only remaining effect is EOM-1; refunding
   information goes to EOM-2 as a conditioner.

## Peer review
Four independent implementations agree on sign and size; the audit is an external replication of
two of them. Holdout untouched.
