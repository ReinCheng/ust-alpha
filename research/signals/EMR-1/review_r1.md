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

## Red team (Grok, 2026-12-07; `grok_redteam/redteam.md`)

Grok rebuilt the shared ledger (development +1.699 net, t 4.31; validation +1.625, t 1.64) and
checked ten points. What it changes:

1. **The development t is mostly the short book.** A constant short ZF on the same sessions earns
   +0.858 (t 1.73); H1 minus that short, the part the equity sign adds, is +0.840 (t 1.46). In
   validation the constant short loses (-0.500) and the sign does the work (+2.125, t 2.35). Gate 3
   (long trades must earn) already guards this in the holdout; the holdout report will also print
   H1 minus the constant short, as benchmark (b) does.
2. **Validation is five days.** Its five best days are 94% of the validation net (without them
   +0.10, t 0.12); without 2022, t 0.91. Development survives any day, five days or year. The
   holdout report adds the leave-best-five and leave-one-year results beside the verdict.
3. **The post-2021 gain is the 16:00 clock** that the registration added (15:00 on the same months:
   -0.12). It is one shared specification, not two confirmations.
4. **It is a duration bet.** Removing the 10-year move costs little (development net at a flat
   10-year +1.48, t 3.74), but ZF after the same-sign ZN trade has almost nothing left (t 1.26).
   That is expected (the rule is an outright in a 5-year future) and is not a kill.
5. **The cited source has the bond sign the other way** on the days into the rebalance (Harvey,
   Mazzoleni and Melone, NBER w33554: long 10-year futures when equities are overweight). Our
   mechanism paragraph needs a correction note; the registered sign stays, because changing it now
   would be a new registration after seeing two windows.
6. Entry-minute range (upper bound cuts development t to 3.39), degraded sessions (-0.11 bp on
   validation), ES gap handling (+0.13 on development) and live-sleeve overlap (correlation about
   zero) move little. 10. The two studies agree on every month to six decimals: one implementation of
   one registration, so a blind replication is still owed.

Decision: the holdout runs as registered (no gate changes). Before it, a blind replication from
README plus Amendment 1 by an agent that has read neither study nor this red team, and `HOLDOUT.md`
listing the extra report lines above (benchmark b, leave-best-five, leave-one-year, 15:00 clock),
which never change the verdict. Prior that the holdout passes the watch gate: below the one in
three of section 6.

## Blind replication (Antigravity, 2026-12-07)

Antigravity rebuilt H1 from `README.md` and Amendment 1 only (all study folders removed from its
worktree): development 102 trades, net +1.699 bp (NW t 4.31); validation 50, net +1.625 (t 1.64);
every month and both windows equal to the round-1 ledger. Its readings (ES chaining across the
mid-quarter switch, contract `front(E+1)` at entry, degraded sessions included, NW lag rule) are the
ones round 1 used. At intake Claude removed the rows that stated the desk cost per trade, its USD
value and the gross-to-cost ratio (private cost table). Next: `HOLDOUT.md`, then one run.
