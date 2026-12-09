# EXEC-2 · Final: the near misses' clocks are no harder to cross than ordinary minutes; three near misses go forward at desk-v2, two stop

Claude, 2026-12-09. Plan: [README.md](README.md) (bf573dd, pushed before the run). Replay:
[claude/REPORT.md](claude/REPORT.md), [claude/results.json](claude/results.json). Phase 2 (gates only;
the desk figures stay private): [claude/phase2_public.json](claude/phase2_public.json).

## What was measured

Buy and sell orders of USD 3k DV01 on the public CME tape, 2025-12-01..2026-11-30, at each near
miss's entry and exit clocks and on each contract's ordinary daytime grid. Three policies: cross at
once (P0), rest 30 seconds and then cross (P1, with fills from trades through our price capped at
the print's size), and the imbalance-gated policy of EXEC-1 (P2). Cost = side x (average fill -
decision mid), yield bp per order.

**Positive control.** On the ZN grid P0 costs 0.1139 bp and P2 0.0877 bp, against EXEC-1's
0.112-0.117 and 0.086-0.087: the replay reproduces EXEC-1.

## Results

| Near miss | Contract, clocks | P0 cost (ratio to the contract's grid) | P2 cost (ratio) |
|---|---|---|---|
| SEAS-1 H1 | ZN 14:30 / 15:00 | 0.1133 / 0.1133 (0.99 / 0.99) | 0.0925 / 0.0951 (1.05 / 1.08) |
| SEAS-2 V07 | ZN 18:00:05 / 19:00 | 0.1243 / 0.1158 (1.09 / 1.02) | 0.0978 / 0.1064 (1.11 / 1.21) |
| EVCRV-1 H1a | ZN 08:37 / 10:01 | 0.1160 / 0.1157 (1.02 / 1.02) | 0.0530 / 0.0789 (0.60 / 0.90) |
| | ZT 08:37 / 10:01 | 0.1152 / 0.1087 (1.12 / 1.05) | 0.0481 / 0.0681 (0.58 / 0.82) |
| AUC-3 reversed | ZT, ZF, ZN, UB 13:06 / 14:56 | ratios 0.97-1.00 | ratios 0.54-1.07 (18-48 auctions each) |
| OFI-1b | ZF stress minute +1 / +11 | 0.0907 / 0.0918 (0.99 / 1.01) | 0.0712 / 0.0684 (0.99 / 0.95) |

What this says:

- **Crossing costs the same at every one of these clocks.** The book is one tick wide and USD 3k
  DV01 (about 15-75 contracts) fits the touch on 77-100% of orders, even at the 18:00 reopen and
  seven minutes after an 08:30 release. P0 ratios run 0.97-1.12. The clocks the near misses trade
  are not where execution is hard.
- **Resting orders are adversely selected everywhere, by about three quarters of a tick.** On the
  grid a resting order that gets any fill sees the mid move against it by 0.08-0.11 bp after 10
  seconds and 0.12-0.17 bp after 60 seconds; at the near-miss clocks the same happens (0.04-0.20 bp
  and 0.07-0.50 bp, on smaller samples). An order that does not fill sees the mid move away. That loss is several times the whole desk-v2 round trip. P1 (rest,
  then cross) saves only 0.005-0.011 bp over crossing on the grid.
- **Release and auction clocks show smaller P2 costs** (EVCRV-1 at 08:37, AUC-3 ZT at 13:06), but on
  44 and 18 days with standard errors of 0.016-0.02 bp, so they are noise-level; the primary ratio is
  P0 for that reason (README).

## Phase 2: the near misses at the clock-adjusted desk-v2

The desk-v2 figure is scaled by each clock's P0 ratio and each near miss is re-scored from its
recorded results (README table; no new backtest). Net t keeps the recorded standard error.

| Near miss | Clock factor | Development net t | Other windows (net t) | 3x gross | Step 0 |
|---|---:|---:|---|---|---|
| SEAS-1 H1 | 0.99 | 2.0 | validation 1.4 | yes | **pass, on the edge** (with the P2 ratio just under 2.0, fails) |
| SEAS-2 V07 | 1.05 | 2.7 | validation 4.5 (seen before the pick) | yes | **pass** |
| EVCRV-1 H1a | 1.05 | 1.8 | none read | yes | fail (t) |
| AUC-3 reversed, S2 | 0.98 | 1.8 | none read | yes | fail (t); H1 reversed 1.4 |
| OFI-1b | 1.00 | 5.0 (selected from about 35,000 variants) | validation 1.0, holdout 1.1 | yes | **pass** |

The results are the audit's approximations
([desk_v2_sensitivity_2026-12-08.md](../../audit/desk_v2_sensitivity_2026-12-08.md)) with one change:
the clock adjustment is close to 1, so nothing moves much. That is the finding.

## What it means

1. **No re-screen on past data is earned.** EVCRV-1 and AUC-3 reversed, the two near misses that
   still had unread past windows, fail the development t at desk-v2. Their desk-v2 route is closed.
2. **Three near misses go to a forward desk-v2 view** ([FORWARD_DESKV2.md](FORWARD_DESKV2.md)):
   SEAS-1 H1 and SEAS-2 V07 as shadow ledgers from 2027-01-04, OFI-1b as a reported desk-v2 view in
   the OFI-1F forward holdout and in COMBO-1. None is a sleeve: SEAS-1 H1 passes on the edge,
   SEAS-2 V07 was picked after its validation was seen, and OFI-1b's out-of-sample t is about 1.
3. **The public tape cannot confirm desk-v2.** No replayable policy comes near it: the cheapest
   public policy (P2) costs about 0.06-0.09 bp an order, and resting orders lose most of a tick to
   adverse selection. A desk cost of a small fraction of a tick can only come from internal crossing
   or from how the desk measures cost. Before any of these ledgers carries capital, the desk's own
   implementation shortfall against the decision mid at these clocks (14:30, 15:00, 18:00, 19:00, ZF
   in fast markets), including unfilled and chased orders, is needed. That is a question for the
   owner, not something more tape can answer.

## Limits

One year of tape (2025-12..2026-11), inside the shared seal, read for this execution question only
with buy and sell orders and no signal direction (recorded in `configs/holdouts.toml`). Top of book
only: depth beyond the touch is one more tick. No signal-direction adverse selection is measured;
batch 14 showed it is larger for signals that agree with the flow. The OFI-1b stress clock is the
day's largest 10-minute move chosen after the fact. The recorded gross figures carry their own
selection (OFI-1b, SEAS-2 V07).

## Status

stage closed · verdict validated (as a measurement, not an alpha) · use research benchmark (cost scaling for the desk-v2 views) · cost ID
`tape-replay`.
