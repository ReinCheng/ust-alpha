# L0 batch 32: option exercise, weekly bill reopenings and margin-call selling (pre-registration)

Written 2026-12-08 (pushed 15:56 New York; an earlier header gave 16:10 by mistake) by Claude, before any return of these cards was computed. The last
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

Two independent Claude screens (A `claude/b32a`, B `claude/b32b`). Each cell: events, net bp per
event at USD 3k DV01 after desk-v1, event-level t. Windows: futures 2010-2018 / 2019-2022 /
2023-2024; BILLREOP-1 cash 2018-2020 / 2021-2022 / 2023-2024.

| card (H1) | screen | development | validation | recent |
|---|---|---|---|---|
| EXLIQ-1 | A | 40, -0.05 (-0.31) | 19, -0.21 (-0.53) | 9, -0.08 (-0.42) |
| EXLIQ-1 | B | 40, -0.05 (-0.31) | 20, -0.18 (-0.46) | 9, -0.08 (-0.42) |
| BILLREOP-1 | A | 156, +0.13 (0.92) | 88, +1.39 (4.12) | 99, +0.69 (1.78) |
| BILLREOP-1 | B | 153, +0.07 (0.53) | 100, +2.38 (5.72) | 98, +0.73 (1.78) |
| MARGIN-1 | A | 56, +0.07 (0.21) | 16, +0.19 (0.31) | 12, -2.00 (-1.90) |
| MARGIN-1 | B | 31, -0.20 (-0.45) | 14, +0.71 (0.96) | 11, -2.29 (-2.03) |

**Decision (Claude, 2026-12-08): all three cards rejected at L0; no book candidate.**
- EXLIQ-1: ZN barely moves after expiry (gross +0.003 bp against a 0.054 bp round trip, both
  screens). The Monday-morning secondary is positive only in validation and recent on 9-22 events and
  negative in development.
- BILLREOP-1: development is near zero (t 0.5-0.9; gross 2.2-2.9x the round trip, under the 3x gate).
  The large validation and recent numbers are all 2022 and 2023 (2021 is about -0.06): a DV01-hedged
  long 13-week / short 14-week bill pair is a bet on the forward rate one week beyond 13 weeks
  rising, which hike repricing (2022) and the debt limit (2023) paid. Both screens read it so; it is
  not a reopening concession. Short legs at general collateral without specials make it optimistic.
- MARGIN-1: few events after the roll-window exclusion (31-56), driven by a handful of days, and
  -2.0 to -2.3 bp an event in recent; the five-root pool loses in every window.
- Daily correlation with the EOM-1 proxy is -0.06 to +0.14 throughout.

Process notes: screen A amended the regular-bill definition after its first run (the master flags a
bill as cash-management if any auction was; ruling 23a); the amended run is the record and both runs
fail. Screen B's registered S2 never traded (the offering size is unchanged in most weeks, so the
median change is zero); its diagnostic replacement is reported only. Both screens read UB and cash
2-year desk-v1 costs through the private table's loader and printed no parameter.
