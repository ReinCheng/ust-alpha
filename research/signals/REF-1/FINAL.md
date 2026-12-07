# REF-1 · Final (Claude, 2026-12-02)

**Decision: `rejected` (kill criterion 2: the development gain did not persist after 2018).** Buying the long bond future (ZB) for the day before the Treasury's quarterly
refunding borrowing estimates replicated the published pre-refunding gain in 2010-2018 (+2.18 bp of
yield an event at the desk cost, USD 3k DV01 per order, t 2.65, 34 events) and lost in 2019-2022
(−0.42 bp, t −0.58, 16 events). Four independent studies agree.

Correction 2026-12-06 (Fable review, `research/audit/fable_review_2026-12-05/REF-1.md`, item 3): the
reason first recorded here, "the development gain is the month-end effect", is not what the data
show. In 2010-2018 the pre-refunding day earned about 2.8 bp more than other month-end days of the
same position in the month (+2.81 bp, t 3.22, 26 events); in 2019-2022 that excess was gone (−0.85,
t −0.97, 12 events). An ordinary month-end day earned about a seventh of the pre-refunding day in
development. The honest summary is an effect that was there until 2018 and not after, not an
effect that was never there. The audit's finding that "without month-end days no cell is positive
in development" is also too strong: several of the 15 cells are slightly positive (t at most 0.15,
2 to 8 events); away from month end the trade lost in both windows (−0.99 bp, n 8; −1.81, n 4).
The dependence runs the other way: 37% of ZN's development month-end gross P&L came from the 26
pre-refunding days. Claude's own study counts 29 events, not 34, because its calendar filter (at
least 1,200 one-minute bars) drops five quiet release Mondays; the 34-event numbers of Codex, Grok
and Antigravity are the result of record.

## How we got here
1. Pre-registration (`README.md`) and holdout `[ref1]` before any result; SEAS-2 all-hours extract
   (nothing from 2023 on).
2. Round 1: Claude, Codex, Antigravity, Grok, each independent; all reject.
3. Audit (Antigravity): reproduces every headline, finds no look-ahead in the primary rule, removes
   month-end days and finds nothing left (see the correction above: that test cannot separate the
   pre-refunding day from the month-end effect).
4. Review (`review_r1.md`): no round 2. The plan to use refunding information as an EOM-2
   conditioner is withdrawn (2026-12-06): the refunding flag multiplied the month-end day by seven
   in development and turned negative in validation, and EOM-2 itself is dropped (EOM-1 `FINAL.md`).
5. Fable review (2026-12-05): PASS. The holdout (16 events) cannot decide it: the expected t is
   1.2-1.4 even at the paper's size, and four events a year at best add about USD 100 a trading day.

## Peer review
Four independent implementations agree on sign and size; the audit is an external replication of
two of them. Holdout untouched.
