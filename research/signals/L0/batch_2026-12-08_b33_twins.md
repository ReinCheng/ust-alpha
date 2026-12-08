# L0 batch 33: delivery scarcity, twin-hedged auction cards and the FOMC window in STIR (pre-registration)

Written 2026-12-08 17:40 New York by Claude, before any return of these cards was computed. Source:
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

(to be filled after the screens)
