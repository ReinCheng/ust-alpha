# ONI-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` by its one holdout run (mean net −0.033 bp a trade at `desk-v1`, daily NW t
−0.22, 172 trades in 2023-2026), stage closed, use none.** After a one-sided afternoon in the
Treasury futures strip, fading it in ZN from the 18:30 reopen to 03:00 earned +0.16 bp a trade in
development and +0.21 in validation at the desk's cost, and all four independent studies agreed to
the third decimal. In the holdout the gross effect was gone (+0.021 bp a trade) and the overnight
return no longer moved with the imbalance (slope t 0.20). The family
`order_flow.overnight_inventory_reversal` (ONI-1 H1, its price-fade benchmark and the SEAS-2 reopen
lead) has spent its 2023-2026 footprint; its next evidence can only be forward.

## What was tested

Pre-registration `README.md` (2026-12-04, level L1 on the fast track, raised to L2 after round 1;
Amendments 1-3, none a rule change). Signal: the DV01-weighted tick-rule imbalance of ZT, ZF, ZN,
ZB and UB over 13:00-15:59 New York, scaled by its expanding standard deviation (at least 250
earlier sessions). H1: if |z| ≥ 1.28, take −sign(z) × USD 3k DV01 in the ZN front from the first
bar at or after 18:30 to the close of the 02:59 bar (15-minute fallbacks; same contract). Decision
cost `desk-v1` (two orders); stress `tick-v1`. Development 2010-06-07..2018-12-31 (first signal
mid-2011), validation 2019..2022, holdout 2023-01-01..2026-11-20.

Kill criteria: (1) development mean net ≤ 0 or daily NW t < 1.5; (2) validation mean net ≤ 0; (3) a
non-positive development `tick-v1` net caps the verdict at watch; (4) after L2, one holdout run:
mean net ≤ 0 rejects.

## Studies (development and validation)

| | Claude r1 | Codex r1 | Grok L2 | Antigravity L2 |
|---|---|---|---|---|
| development trades | 387 | 387 | 387 | 386 |
| gross / net bp per trade | +0.219 / +0.164 | +0.219 / +0.164 | +0.219 / +0.164 | +0.216 / +0.162 |
| daily NW t | 2.18 | 2.17 | 2.17 | 2.14 |
| validation net (NW t), 173 trades | +0.209 (1.78) | same | +0.209 (1.78) | +0.209 (1.78) |
| `tick-v1` stress, development | −0.009 | −0.009 | −0.009 | −0.011 |
| kill 1 / 2 / 3 | pass / pass / watch cap | same | same | same |

Source: `review_l2.md`. Antigravity's one-trade difference is the 2014-10-02 signal, whose next
session is missing from the extract's session list although its overnight bars exist; the other
three readings are the registered one. Antigravity, blind by construction, wrote no `REPORT.md`;
its numbers are in `gemini/results.json`. Grok was not blind by construction (its run logs show no
read of the round-1 folders).

Round 1 already showed the weak points (`review_r1.md`): at one tick per round trip the development
edge was gone; the long side (after selling) carried it (+0.276, t 2.87); in validation the same
rule on the afternoon price move earned more (+0.765, t 2.43).

## The overnight cost

`cost_overnight/REPORT.md` (Codex, from ZN one-second quotes 2025-12-01..2026-11-30, unconditional
on the signal): at 18:30 the spread is one tick in 99.94% of seconds and displayed size covers a
USD 3k order on both sides in 98.23% of them; crossing at the half-spread costs 0.2232 bp a round
trip, 4.1 times the desk figure. The desk confirmed that `desk-v1` is its average all-in cost against
the mid, about two-thirds crossing, so it stood as the decision cost and crossing both sides became
the stress line of the holdout.

## The holdout (one run, 2026-12-06; `HOLDOUT.md`, `HOLDOUT_RESULT.json`, `holdout_report.md`)

The plan and script were committed before the run (76a88cb). The script imports the round-1
`claude/study.py` unchanged (hash-checked) and first reproduced development and validation field by
field (`holdout_dryrun_dev.json`). Stage 1 counted signals from flow alone before any price was
read: 172 signals (83 long, 89 short) in 1,006 scored sessions, more than the 80-150 the plan
expected (`holdout_stage1.json`).

**The first attempt crashed** (claim at 19:39:51 UTC, `HOLDOUT_CLAIM_crash1.json`): in the quote
replay, a line reported beside the decision, quote timestamps without a time zone met UTC trade
clocks. Nothing was written or printed and no number was seen (`HOLDOUT.md` section 10a). After a
one-line fix (no rule, window, cost or gate changed) the run was executed once more from commit
50e52d7 (claim 19:40:59 UTC, `HOLDOUT_CLAIM.json`); its result is the result of record.

| line (per trade; USD 3k DV01 per order) | trades | mean bp | daily NW t | USD per session |
|---|---:|---:|---:|---:|
| **`desk-v1` (decision)** | 172 | **−0.03306** | −0.22 | −16.96 |
| one side crossed | 172 | −0.11749 | −0.78 | −60.26 |
| both sides crossed (0.2232 bp) | 172 | −0.20192 | −1.35 | −103.57 |
| `tick-v1` (registered stress) | 172 | −0.238516 | −1.59 | −122.34 |
| gross | 172 | +0.02128 | 0.14 | +10.92 |

- Slope of the overnight return on z: +0.01346 bp per unit (White t 0.20, 971 sessions), against
  −0.113 (t −3.38) in development and −0.169 (t −2.64) in validation (`HOLDOUT.md` section 1).
- Long after selling −0.108 net (83 trades), short after buying +0.037 (89): the side that carried
  the effect before now loses. Each side against the window's own overnight drift (+0.086 bp):
  −0.140 and +0.177.
- By year, net per trade: 2023 −0.059 (30), 2024 +0.248 (44), 2025 +0.015 (46), 2026 −0.298 (52).
- Entering 30 or 60 minutes later: gross +0.004 and −0.071.
- Real quotes from 2025-11-30 (58 trades replayed): marketable −0.606 (t −2.34), resting −0.572
  (t −2.19) per trade; one-tick spreads at entry and exit.
- The price fade (b), a reused read for the SEAS-2 lead: −0.070 net per trade.
- LIQ-1 rows, post-rejection reports only: Delta −0.002 bp per session.

Decision line (`README.md` kill 4, `HOLDOUT.md` section 5): mean net ≤ 0 at `desk-v1` → **rejected**;
use none (section 6). Receipt (`HOLDOUT_RESULT.json`): run 2026-12-06 19:40:53..19:41:02 UTC, commit
50e52d7, SHA-256 of `HOLDOUT.md` 213008bb…, of `holdout_oni1.py` 93bca6ba…, of `claude/study.py`
938f0686…. Section 10 of `HOLDOUT.md` (the receipt to be filled after the run) was left blank; the
values are those above.

## What the Fable review added (KEEP, before the holdout)

`research/audit/fable_review_2026-12-05/ONI-1.md` re-ran the Claude, Codex and Grok scripts (no
difference in 1,345, 11,755 and 1,679 fields) and recommended running the one holdout, but only
after three changes, all made: a plan that counts signals before any price and reports gross,
crossed-spread and slope lines; a measured overnight cost; and a use rule fixed in advance (a watch
at the desk cost alone is not a dollar sleeve). Its other findings: prior exposure was understated
(SEAS-2's round 2 scored a price-conditioned overnight ZN reversal on the same windows two days
before registration, so validation was weak confirmation; recorded in Amendment 3); the long side
"carrying it" is partly the unconditional overnight drift; the trade frequency had been falling
(the holdout then held more signals than expected); and in development and validation the fade was
undone by the next US session (from 18:30 to the next US close it earned about nothing), which
pointed to a night session leaning against pressure that resumes, not a concession that restores a
fair price.

## What stays unspent

Nothing in 2023-2026 for this family and footprint. Any ONI-1, price-fade or SEAS-2 reopen rule is
judged on forward data from December 2026, with real quotes and true aggressor flow.

## Lessons for the textbook

1. Four implementations agreeing to the third decimal check the code, not the effect: they all read
   the same development and validation data.
2. A holdout plan that fixes its stress lines, its slope test and its use rule before the run makes
   a negative result unambiguous: every line here is negative or flat.
3. Count before you price: stage 1 established the sample (and that the signal still fired) without
   reading a return.
4. A crash after the claim is recorded, fixed in one line and rerun once from the same commit; the
   crash is part of the record, not hidden.
5. The holdout window followed 2022, when the imbalance's dispersion fell; the equity version of
   the overnight drift also disappeared after 2021 (Boyarchenko, Larsen and Whelan, 2026 blog,
   cited in the Fable review). Effects tied to end-of-day inventory can vanish with market
   structure.

## Reproduce

```bash
uv run --locked python research/signals/ONI-1/claude/study.py
uv run --locked python research/signals/ONI-1/holdout_oni1.py --dry-run-dev
```

The study reads `data/studies/oni1` (no session from 2023 on). The holdout script refuses a second
run: `HOLDOUT_RESULT.json` and `HOLDOUT_CLAIM.json` exist.
