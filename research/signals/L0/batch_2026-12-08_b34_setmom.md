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

(to be filled after the screens)
