# EMR-1 · Review of round 1 (Claude, 2026-12-06)

Two studies, Claude (`claude/`) and Codex (`codex/`), each written alone from
`research/briefs/signal_emr1_study.md` after the pre-registration (ef03400) was pushed. Round 1 is
a code identity check (README section 8), not evidence: the rule was found by search.

## The two studies trade the same 152 months

| | Claude | Codex |
|---|---|---|
| Months, development / validation | 102 / 50 | 102 / 50 |
| Entry E, exit E+1, contract, side | identical in all 152 | identical |
| Largest gross difference | 0.00005 bp | |
| H1 net, development (desk-v1, USD 3k DV01) | +1.699 (NW t 4.31) | +1.699 |
| H1 net, validation | +1.625 (NW t 1.64) | +1.625 |

Long trades (the half the mechanism cares most about, kill 3 in the holdout): development 29 trades,
+1.44 net; validation 17, +3.09. Seen, not evidence.

## R0 (Fable replica) fails its tolerance; why that does not block the holdout

Both match Fable exactly on 2011-06..2018-12 (91 trades) and 2021-01..2023-02 (26), and both miss
Fable's full-window aggregates by the same amounts. Claude traced the validation gap to
2020-02-28, a degraded vendor day with a 15:00 bar: counting it as E (the registration's literal
rule) gives +5.1 bp; skipping it gives Fable's +26.0 bp best trade. The development gap sits in
2010-07..2011-05 (candidates 2010-12, 2011-02, 2011-03). Fable used a ratio-adjusted continuous
index built for XMOM-1, a different code path. Amendment 1 fixes the degraded-session rule before
any holdout work and records the two researchers' agreement as the identity check of record.

## What each study did well and less well

- **Claude**: causality self-check with corrupted future prices and a negative control; R0
  diagnosis down to single days; flagged that per-row stress columns publish entry information
  (stripped at intake) and listed holdout-extract requirements (2023-02-28 bars; ES from 07:00).
- **Codex**: clean pure trade function `emr1_trades` with no I/O, ready for the holdout script; an
  independent replay with a bar-by-bar ES chain reproduced all 152 R0 rows; showed that one
  differing observation cannot reconcile both validation moments, so the gap is more than one day.
- Both wrote gross rows with cost_id "none"; set to desk-v1 at intake with a note.

## Next

1. Red team (Grok or Antigravity, whichever frees first) and a blind replication from README plus
   Amendment 1 (PROCESS.md steps 3 and 7).
2. Holdout plan and script (reusing `codex/study.py:emr1_trades`) committed before the one run.
