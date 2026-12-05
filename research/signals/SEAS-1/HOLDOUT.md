# SEAS-1 · Holdout plan (fixed before the run)

Written by Claude on 2026-12-01 after round 2 and before any 2023-2026 return of this question was
computed. Script: `holdout_seas1.py` (committed with this file). It runs once, on
2023-01-01 .. 2026-11-20, from `data/studies/seas1_full` (`scripts/study_extract_seas1.py
--holdout-run`; Claude only). `--check-development` must first reproduce the round-2 development
numbers of the decision rule.

## Decision rule: SEAS-1b (README amendment 2)

Claude and Grok each picked the same rule from their own declared round-2 variants (Claude 16,
Grok 20), and both pass the gate (development desk net t 3.37 and 3.16; validation mean positive).
Codex's 16 variants had no volatility sizing; its pick is reported below. The merged rule:

- **Contract:** UB, the session's front, or its second when the front's first notice day is on or
  before the session (C1). The previous close is the previous trading day's 15:00 price in the same
  contract.
- **Signal:** r = P(14:30) / P(previous 15:00) − 1; price at a clock = close of the last 1-minute
  bar starting before the clock.
- **Size:** sign(r) × min(|r| / s, 2), s = standard deviation of the previous 60 values of r (at
  least 40); flat until then. Every trading day, scheduled FOMC days included.
- **Trade:** enter at 14:30, exit at 15:00. Size 1 = USD 3k DV01.
- **Cost (decision):** the desk's all-in cost for two orders of USD 3k × size DV01 each
  (per order c1 + c2 × DV01, so larger days cost more per unit); stress: one tick + USD 2.50 per
  contract round trip.
- **Verdict:** mean net ≤ 0 → reject; `validated` if NW t ≥ 1.5, else `watch`.

## Reported beside it, never deciding

1. Codex's pick: UB, sign(r) only, scheduled FOMC days skipped.
2. One minute of latency: signal from the 14:29 price, fill at the 14:30 price.
3. Where the money is: the same positions exited at 14:55, and the 14:55 → 15:00 part alone.
4. **SEAS-1c, exploratory** (Codex round 1, chosen from 8,598 development rules; validation
   desk Sharpe 2.51): TN; at 14:55 trade the common sign of P(14:55)/P(previous 15:00) − 1 and
   P(08:50)/P(previous 15:00) − 1 if |P(14:55)/P(previous 15:00) − 1| is at least one standard
   deviation of its previous 60 values; exit at 15:00; USD 3k DV01. A positive holdout with
   t ≥ 1.5 makes it a candidate for its own pre-registration on forward data with quotes, not a
   validated signal.
5. H1 (ZN, sign, 14:30 → 15:00; already rejected) for context.
6. Concentration lines, by year, the one-tick stress, the 11:00 → 11:30 placebo on UB.
7. Desk view: net P&L and Sharpe at USD 1k-20k DV01 per order, and the max-P&L size.

## Amendment (2026-12-03, after the run; verdict unchanged)

The published desk-cost figures of the sized rule (SEAS-1b and its variants) priced each order at
its own size (USD 0-6k DV01 for weights 0-2). Results of one rule at several order sizes reveal the
desk's private cost curve, so the public figures are restated with each order charged the cost of a
USD 3k order times its weight (`holdout_seas1.py` `net`, rerun 2026-12-03 on the same data and
positions; the size-dependent figures stay in `data/private/desk_view/holdout_seas1.json`). SEAS-1b:
development +0.069 bp a day (t 3.37), validation +0.048 (t 1.15), holdout −0.034 (t −1.62; was
−0.037, t −1.76). Unit-size rules (H1, the Codex pick, SEAS-1c, the placebo) are unchanged. The
Amendment-2 gate was passed under both conventions, and the holdout verdict (reject) is the same.
Item 7 above (desk views by size) is private.

## Correction (2026-12-05, results audit, finding C1)

The amendment above replaced the published figures of the single run after the run. Because the
desk's per-unit cost rises with order size, charging a weight-2 order (USD 6k DV01) twice the cost
of a USD 3k order under-charges it, and the rule's orders are then no longer priced as the decision
rule above fixed before the run. The original single run of 2026-12-01 is the result of record:
SEAS-1b development +0.065 bp a day (t 3.21), validation +0.044 (t 1.05), **holdout −0.037
(t −1.76; −USD 111 a day)**, as in `research/trials.csv`; its output is restored as
`holdout_seas1_run_of_record.json` (from commit a608849). `holdout_seas1.json` keeps the 2026-12-03
restatement (−0.034, t −1.62), which is shown only as a labelled restatement; the run of record
is reproduced by `holdout_seas1.py` as of commit a608849 (the current script gives the
restatement). Verdict unchanged: rejected.
