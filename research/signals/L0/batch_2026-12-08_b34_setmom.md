# L0 batch 34: the post-settlement continuation (results-informed) and two cash cards (pre-registration)

Written 2026-12-08 (pushed 16:46 New York; an earlier header gave 18:55 by mistake) by Claude, before any return of the new rules was computed.

## Cards

**SETMOM-1 (results-informed).** Batch 31 screen B found that a sharp ZN push into the 15:00
settlement continues afterwards: its SETREV-1 fade, held to 15:30 or 16:00, lost in development (t
-2.3 and -2.0). The rule here is that observation turned around, so its development window is
contaminated and is reported only. The decision rests on validation (2019-2022) and recent
(2023-2024), which no rule of this kind has been chosen on (batch 31 read them only for the 15:15
fade).
- Signal: exactly SETREV-1's (CARDS.md Rank 1): s = ZN change from the last trade at or before
  14:55:00 to the last trade at or before 14:59:59 (1-second bars); z against the previous 60 eligible
  sessions; trade if |z| >= 2; month-end days E-3..E excluded (screen B's reading).
- H1 (`SETMOM-1/H1/zn1600`): position +sign(s) (follow the push) in ZN, USD 3k DV01; entry at the last
  trade of the bar ending 15:00:30; exit at the last trade at or before 16:00:00.
- S1 (`SETMOM-1/S1/zn1530`): exit 15:30. S2 (`SETMOM-1/S2/ub1600`): H1 on UB.
- Pass rule (replacing L0's development gates for this card): validation net > 0 with floored daily
  t >= 2.0, AND recent net > 0; gross >= 3x the round trip in validation; one tick per side stress
  reported. Book admission as batch 31, with validation standing in for development.

**DEMIN-1 and DLVSTAT-1.** Rule text: `research/ideas/gap_scan_2026-12-08/CARDS_round2.md` sections
Rank 8 (DEMIN-1, notes crossing the market-discount de minimis price) and Rank 7 (DLVSTAT-1, notes
entering a futures basket for the first time), with that file's section 2 and batch 31's common
rules. DLVSTAT-1 has about 12 development dates and is underpowered by construction; it is screened
because it is cheap and reported as such.

Common rules: batch 31 (`batch_2026-12-08_b31_clocks.md`): seal 2025-01-01, costs and stresses,
gates including recent net > 0, unverified citations, clock and P&L conventions.

## Who screens what

Two independent Claude background agents, each screening all three cards:
`research/signals/L0/claude/b34a/` (`claude-r0-20261208`) and `claude/b34b/` (`claude-r1-20261208`).

## Results

Two independent Claude screens (A `claude/b34a`, B `claude/b34b`). Each cell: events (cash: trades),
net bp per event, floored daily t. Cash figures: SOMA-fee-charged version.

| card | screen | development | validation | recent |
|---|---|---|---|---|
| SETMOM-1 H1 (ZN to 16:00) | A | 78, +0.30 (1.71), contaminated | 48, -0.07 (-0.22) | 24, -0.09 |
| SETMOM-1 H1 | B | 76, +0.26 (1.47), contaminated | 49, -0.01 (-0.04) | 23, -0.08 (-0.42) |
| SETMOM-1 S2 (UB to 16:00) | A | 95, +0.32 (2.55) | 52, +0.67 (1.24) | 22, +0.08 |
| SETMOM-1 S2 | B | 91, +0.27 (2.10) | 53, +0.62 (1.21) | 21, +0.05 (0.24) |
| DEMIN-1 H1 | A | 222, +0.05 (0.24) | 208, +0.04 | 209, +0.02 |
| DEMIN-1 H1 | B | 111, +0.13 (0.67) | 37, +0.13 (0.11) | 60, -0.11 (-0.08) |
| DLVSTAT-1 H1 | A | 60, +0.11 (0.16) | 38, -0.04 | 43, -0.40 |
| DLVSTAT-1 H1 | B | 63, -0.09 (-0.23) | 35, +0.01 (0.02) | 32, -0.07 (-0.07) |

**Decision (Claude, 2026-12-08): all three cards rejected; no book candidate.**
- SETMOM-1: the continuation after 15:00 that batch 31 saw in development is a 2011-2015 feature; on
  the deciding windows ZN earns about zero (validation -0.01 to -0.07, recent -0.08 to -0.09). The UB
  arm is positive in validation but 2020 carries 93% of it (floored t 1.2) and it fails the one-tick
  stress in recent. Cross-check: B's H1 cut at 15:15 reproduces batch 31's SETREV-1 with the sign
  reversed, so the two batches' code agrees.
- DEMIN-1: gross about 1.8x the round trip, negative under 2x cost and with a delay; the down-crossing
  side the tax story predicts loses. The strict bracket leaves many events unpriced (the two screens
  differ in how many); neither choice changes the verdict.
- DLVSTAT-1: 8-12 event dates per window, as registered; no effect. The basket-leavers arm is
  positive in all three windows in screen A but with floored t below 0.4.
