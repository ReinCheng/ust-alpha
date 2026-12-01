# FOMC-1 · Holdout plan (fixed before the holdout is read)

Written by Claude on 2026-11-30 after round 2 (Codex, Grok, Claude). **No data from the holdout
window 2023-01-01..2026-10-31 has been read for any FOMC statistic.** This file and
`holdout_fomc1.py` are committed before the script's holdout mode runs; it runs once and its result
is reported as it is. Gemini's rounds will run later (quota) and cannot change the decision.

## Decision: the pre-registered H1 primary

Long ZN from 15:00 New York on T-2 to 15:00 on T+1, T = the statement day of each scheduled
meeting (31 meetings, 2023-02-01 to 2026-10-28), under the README's definitions and amendments:
trading days trade to at least 13:00 New York on their own date; the contract is the entry
session's front unless its first notice day is on or before the exit day, then the entry session's
second; never spliced; a meeting without an entry or exit price is excluded and listed. Cost: one
tick of the contract on the entry date + USD 2.50, at the entry price.

Rule (README section 7): holdout mean net ≤ 0 → **reject**; otherwise **validated** if the holdout
NW t ≥ 1.0, else **watch**. H2 is rejected and is not run.

Three studies agree on development (69 meetings, +9.89 price bps, t 1.031) and validation (31,
+11.12, t 1.004). The script's `--check-development` mode reproduced the development numbers from
the main data store (not the study extract) before this plan was written; its full mode, run on
development only, reproduced the refinement below.

## Reported beside it, never deciding

**The merged round-2 refinement.**

| proposer | refinement | development | validation (seen) |
|---|---|---|---|
| Claude | equal-DV01 ZF/ZN/ZB/UB basket, only when the 2-year rallied into the meeting | +3.41 bp per trade (t 1.45, 35) | +1.90 bp (t 0.98, 10) |
| Codex | ZN, only when the 2-year rallied into the meeting | +24.44 pbps per trade (t 1.37, 35) | +16.90 (t 1.20, 10) |
| Grok | ZN, skip meetings with payrolls or CPI inside the hold | +19.82 pbps (t 1.55, 49) | +5.14 (t 0.41, 27) |

Merged: **ZN, 15:00 on T-2 to 15:00 on T+1, only when the sum of the 20 one-day ZT returns ending
at the entry clock is positive (convention C2).** Two of three proposals chose the trend filter and
two of three kept ZN; it changes one thing relative to the primary. Reported per trade and per
eligible meeting (a flat meeting counts as zero), with the C5 concentration lines.

**Also reported:** the non-overlapping and overlapping meetings (month end, C6); C5 concentration
lines for the primary; 1.5-tick costs; by year; the other-days 3-day placebo (gross); a replay
against the displayed bid and offer at 15:00 (bbo-1s, 2025-11-30 on: the 8 meetings from
December 2025). After the run, the desk view (PROCESS.md step 6) re-prices the same trades with the
desk's execution cost.

## Power, written down now

31 meetings; a per-meeting standard deviation of about 65 price bps gives a standard error near
11.7, so the full published effect (+11) would show t ≈ 0.9 and `validated` needs a mean of about
+12 or more. The likely outcomes under a real effect are `watch` or `validated`; under no effect,
`reject` about half the time.
