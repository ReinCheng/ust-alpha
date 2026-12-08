# L0 batch 33: delivery scarcity, twin-hedged auction cards and the FOMC window in STIR (pre-registration)

Written 2026-12-08 (pushed 16:25 New York; an earlier header gave 17:40 by mistake) by Claude, before any return of these cards was computed. Source:
scout round 2 (`research/ideas/gap_scan_2026-12-08/CARDS_round2.md`, no returns computed there).
Its main new tool is the same-maturity twin hedge (an older note maturing on the same day as the
traded one), which removes the curve exposure that turned IDXOUT-1, MMF397-1 and BILLREOP-1 into
curve bets.

## Binding rules

Each card's rule is its section in `CARDS_round2.md` (H1, secondaries, data), plus that file's
section 2 (common rules for the futures and cash lanes) and the common rules of batch 31
(`batch_2026-12-08_b31_clocks.md`: seal, stresses, gates including recent net > 0, unverified
citations). Where they differ, batch 31 wins, then section 2, then the card.

| card | CARDS_round2.md section | lane |
|---|---|---|
| SQZ-1 (front open interest over CTD float decides the roll's calendar spread) | Rank 1 | futures, listed calendar spreads |
| FOMCSTIR-1 (FOMC-1's T-2..T+1 window on the SR3/Eurodollar red pack) | Rank 3 | STIR futures, tick-v1 |
| TWINAUC-1 (old same-maturity twin cheapens at the new auction, recovers after issue) | Rank 2 | cash |
| REOPENPRE-1 (short the reopened CUSIP from announcement to the day before the auction) | Rank 4 | cash |
| OTRPRE-1 (short the current on-the-run from the new issue's announcement to issue) | Rank 5 | cash |

**Protected holdout.** SQZ-1 reads front-minus-next calendar spreads at quarterly rolls, the
footprint of ROLL-2's declared, unrun holdout (2023-01-01..2026-11-30, `configs/holdouts.toml
[roll2]`). SQZ-1 therefore reads development and validation only; its recent window stays unread and
it cannot become a book candidate until that holdout is resolved. FOMCSTIR-1 must report its daily
correlation with FOMC-1 H1-ZT; it is the same family and enters a book only in its place.

## Who screens what

Two independent Claude background agents per lane; neither may read the other's folder.
- Futures (SQZ-1, FOMCSTIR-1): `research/signals/L0/claude/b33a/` (`claude-r0-20261208`) and
  `claude/b33b/` (`claude-r1-20261208`).
- Cash (TWINAUC-1, REOPENPRE-1, OTRPRE-1): `claude/b33c/` (`claude-r0-20261208`) and `claude/b33d/`
  (`claude-r1-20261208`).

## Results

Four independent Claude screens (A and B futures, C and D cash). Each cell: events, net bp per event
(cash: SOMA-fee-charged decision version), t (event or date-clustered / floored daily).

| card (H1) | screen | development | validation | recent |
|---|---|---|---|---|
| SQZ-1 | A | 115, -0.53 (-5.29 / -3.39) | 84, -0.37 (-3.93 / -2.85) | not read (ROLL-2 holdout) |
| SQZ-1 | B | 115, -0.53 (-5.29 / -3.47) | 84, -0.37 (-3.93 / -2.91) | not read |
| FOMCSTIR-1 | A | 69, +0.28 (0.30) | 31, +0.51 (0.23) | 16, +10.07 (1.88) |
| FOMCSTIR-1 | B | 69, +0.28 (0.30) | 31, +0.51 (0.23) | 16, +10.07 (1.88) |
| TWINAUC-1 | C | 57, -0.05 (-0.37 / -0.08) | -0.10 | -0.13 |
| TWINAUC-1 | D | 53, -0.05 (-0.37 / -0.16) | 34, +0.09 (0.43 / 0.30) | 15, -0.37 (-2.63 / -0.67) |
| REOPENPRE-1 | C | 28, -0.23 (-1.51 / -1.54) | -0.04 | -0.08 |
| REOPENPRE-1 | D | 3, -0.36 | 2, -0.24 | 4, +0.07 |
| OTRPRE-1 | C | 74, +0.42 (3.37 / 1.15) | +0.26 | +0.26 |
| OTRPRE-1 | D | 46, +0.53 (3.65 / 1.83) | 24, +0.42 (1.48 / 1.07) | 23, +0.50 (2.43 / 1.42) |
| OTRPRE-1 S1 (twin hedge) | C | 87, +0.50 (2.38 / 1.65) | +0.46 | +0.39 |
| OTRPRE-1 S1 (twin hedge) | D | 52, +0.51 (2.36 / 2.17) | 39, +0.46 (2.66 / 1.72) | 39, +0.39 (2.91 / 1.37) |

Event counts differ in the cash lane because the card's strict maturity bracket often cannot bracket
the traded issue's duration (35-90% of events unpriced, depending on the card), and the two screens
drop or keep borderline events differently (C ruling R2, D ruling R5). Both also ran a
duration-chosen bracket as information; it changes no conclusion.

**Decision (Claude, 2026-12-08): all five cards rejected at L0; no book candidate.**
- SQZ-1: loses in every window and root; the scarcity signal is nearly always long the spread, the
  side that loses the roll drift ROLL-2 found (both screens reproduce ROLL-2's spread marks).
- FOMCSTIR-1: FOMC-1's window on the red pack (per-meeting correlation 0.8-0.98, negative intercept
  over FOMC-1); gross 1.5x the round trip.
- TWINAUC-1: gross about zero. REOPENPRE-1: untestable as written (3-28 priced events), flat otherwise.
- **OTRPRE-1 is the cash lane's strongest lead so far, and still fails.** Both screens: positive in
  every year 2018-2024; gross 8-10x the round trip; positive with a one-session delay and at 2x cost;
  correlation with the EOM-1 proxy near zero; the twin-hedged S1 is positive in all three windows in
  both screens (+0.39 to +0.51 bp an event). It fails on power (46-74 development events), on the
  floored daily t (1.15-1.83 for H1, below 2) and on year concentration (2019 is 47% of development
  net, 2022 74% of validation). The premium is lost between the auction and issue, not before the
  auction. Its open risk is the repo special on the shorted on-the-run: the SOMA fee charged only
  0.02-0.20 bp an event, and D's break-even special is about 35-45 bp a year; we hold no CUSIP repo
  data to check it. It goes to the queue as a lead that needs CUSIP-level repo data before any further
  test (owner question on paid data).
