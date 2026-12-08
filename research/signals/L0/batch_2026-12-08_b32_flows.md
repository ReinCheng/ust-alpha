# L0 batch 32: option exercise, weekly bill reopenings and margin-call selling (pre-registration)

Written 2026-12-08 16:10 New York by Claude, before any return of these cards was computed. The last
three cards of the scout list (`research/ideas/gap_scan_2026-12-08/CARDS.md`, no returns computed
there), run next to batch 31 to keep the search broad.

## Binding rules

The rule text of each card is its section in `research/ideas/gap_scan_2026-12-08/CARDS.md`
(H1, secondaries, exclusions, data), unchanged except for the common rules of batch 31
(`batch_2026-12-08_b31_clocks.md`: seal, windows, costs and stresses, gates including recent net > 0,
unverified citations, clock and P&L conventions), which apply here word for word.

| card | CARDS.md section | lane |
|---|---|---|
| EXLIQ-1 (trade against the exercised option deltas after Treasury option expiry, 15:01 to 16:55) | Rank 5 | futures (options used as inputs only; the desk does not trade options) |
| BILLREOP-1 (reopened 13-week bill against its neighbour, auction day to the session after settlement) | Rank 7 | cash, FedInvest |
| MARGIN-1 (fade a big day on which open interest fell, next day 10:00 to 15:00) | Rank 8 | futures |

Added for MARGIN-1: open interest of day d is used only from its `open_interest_at` timestamp; a test
asserts that no entry precedes it.

## Who screens what

Two independent Claude background agents, each screening all three cards:
`research/signals/L0/claude/b32a/` (run id `claude-r0-20261208`) and
`research/signals/L0/claude/b32b/` (run id `claude-r1-20261208`). Neither may read the other's folder.

## Results

(to be filled after the screens)
