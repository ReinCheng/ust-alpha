# EOM-1 · Holdout plan (fixed before the holdout is read)

Written by Claude on 2026-11-30 after round 2 (Codex, Grok, Claude). **No data from the holdout
window 2022-07-01..2026-10-31 has been read for any purpose.** This file and the holdout script
are committed before the script runs; the run happens once and its result is reported as it is.

Gemini's round 2 could not run (its Antigravity quota resets around 2026-12-03). On the owner's
instruction the holdout runs without it; Gemini will later re-run and check the whole study in one
pass. Its round-2 result cannot change the decision below, which is fixed now.

## Decision: the pre-registered primary

Long ZN from 15:00 New York on E-3 to 15:00 on E (E = last trading day of the month), under
amendments 1-3 of `README.md`: trading days trade to at least 13:00 New York on their own date;
the contract is the entry session's front unless its first notice day is on or before E, then the
entry session's second; a month without an entry or exit price in that contract is excluded and
listed. Cost: one tick of the contract on the entry date + USD 2.50, at the entry price.

Round 2 reproduced it identically in three studies: development 103 months, +17.35 price bps per
month net (t 4.17); validation 41 months, +15.85 (t 1.90).

Rule (README section 6): holdout mean net ≤ 0 → **reject**; otherwise **validated** if the holdout
NW t ≥ 1.0, else **watch**.

## Reported beside it, never deciding: the merged refinement

| proposer | refinement | development yield bp (t) | validation yield bp (t) |
|---|---|---|---|
| Claude | ZF, last 5 days | +3.77 (5.02) | +2.84 (2.29) |
| Grok | ZF, last 3 days | +3.03 (4.28) | +2.96 (2.39) |
| Codex | ZB, last 3 days | +2.24 (3.99) | +2.15 (2.18) |

Merged: **ZF over the last 3 trading days, 15:00 to 15:00**, same contract rule and costs. Two of
three proposals chose ZF and two chose the 3-day hold; it changes only the contract relative to the
pre-registered rule, so it adds the least new selection. Picking the best development number
(Claude's 5-day) would add a search choice the holdout has to pay for.

## Also reported

The other-days 3-day placebo; the result by calendar year; 1.5-tick costs; a replay against the
displayed bid and offer at 15:00 (bbo-1s, available from 2025-11-30) for the months it covers.

## Power, written down now

52 holdout months; a per-month standard deviation of about 40 price bps on ZN gives a standard
error near 5.5 pbps, so a true +16 would show t ≈ 2.9 and a true +8 (half the effect) t ≈ 1.5.

Note 2026-12-06 (Fable review 2026-12-05, error 2; result of record unchanged): the holdout script
kept a session only if it had more than 300 one-minute bars on its own date. The CME outage of
2025-11-28 failed that count, so the November 2025 month was scored with E = 2025-11-26 and entry
2025-11-21 instead of E = 2025-11-28 and entry 2025-11-24. The correct month was not computed
(holdout rows are not re-read). The review's bound: the holdout t reaches 1.00 only if the correct
window earned about 40 price bps more than the mis-dated one. See `FINAL.md`, Fable review section.
