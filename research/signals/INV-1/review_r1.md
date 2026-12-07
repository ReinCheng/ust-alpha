# INV-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/hold (NW t) [holds, mean w] | +0.009 (0.02) [182, 0.566] | +0.009 (0.02) [182, 0.566] |
| H1 validation, net (NW t) [holds] | −0.800 (−0.97) [94] | −0.80 (−0.98) [95] |
| Placebo, development | +0.279 | +0.04 |
| H1 minus placebo, development (Welch t) | −0.270 (−0.28) | −0.03 (−0.03) |
| Kill criteria 1 and 2 | reject, reject | reject, reject |

The two studies reproduce each other to the third decimal on H1 (one validation hold differs: a
USD 25m Treasury test auction settling 2021-12-06). The placebo differs because its week selection
leaves choices (Codex's placebo weeks may reach a later EOM-1 window; Claude's do not); neither
changes the verdict. No secondary variant has a development t above 0.3.

## Literature

Claude read Fleming, Nguyen and Rosenberg's Table 7: the coefficient (3.23 bp next-week 10-year
excess return) is per USD 1bn of issuance-driven coupon inventory at market value, not duration
weighted; their own Table 10 shows the post-2010 coefficients (0.46 and 0.92) are not significant.
Our futures result agrees: the compensation is gone after the crisis.

## Decision

Verdict **rejected** (kill criteria 1 and 2, both studies), use none. Not raised to L2. Stage stays
*in review* until Grok and Antigravity report. With AUC-1 on watch, the supply family has no second
sleeve.

## Correction (2026-12-06, at close)

From the Fable review (`research/audit/fable_review_2026-12-05/INV-1.md`, section 2, items 1-2):
1. The one validation hold on which the studies differ is not the USD 25m test auction settling
   2021-12-06 (both studies skip it as an overlap). It is the 2020-06-30 cluster: the vendor's bars
   stop at 10:10 that day, so Claude's calendar makes 2020-06-29 the month's last trading day and
   trades the cluster from that mark, while Codex's keeps 06-30 and lists the cluster as too short.
   Validation −0.803 (Claude, 95 holds) against −0.800 (Codex, 94).
2. "With AUC-1 on watch" is stale: AUC-1 has been `rejected` since 2026-12-05.
Stage is now closed (`FINAL.md`); the Grok and Antigravity studies were cancelled. The verdict is
unchanged.
