# L0 batch 31: benchmark clocks and forced flows not yet used (pre-registration)

Written 2026-12-08 (pushed 15:42 New York; an earlier header gave 15:45 by mistake) by Claude, before any return of these cards was computed. Why this
batch: the aggregator test (`research/book/AGGREGATOR_2026-12-08.md`) showed that sleeves chosen on
development and validation decay to a book Sharpe of about 0.4 out of sample; the families that held
were forced flows on fixed clocks (month-end, FOMC day, the 15:00 settlement) and order flow. A scout
agent listed untested cards in those families without computing any return
(`research/ideas/gap_scan_2026-12-08/CARDS.md`). This batch takes five of them.

## Binding rules

The rule text of each card is the section named below in
`research/ideas/gap_scan_2026-12-08/CARDS.md` (H1, secondaries, exclusions, data, report items),
unchanged except for the common rules here, which win where they differ.

| card | CARDS.md section | lane |
|---|---|---|
| SETREV-1 (fade the 14:55-15:00 settlement push, 15:00:30 to 15:15) | Rank 1 | futures, 1-second bars |
| CLOSE16-1 (fade the 15:55-16:00 push, 16:00:30 to 16:45) | Rank 2 | futures, 1-second bars |
| LDNFIX-1 (fade the push into London 16:00, L+30 s to L+30 min) | Rank 4 | futures, 1-second bars |
| SWEEP-1 (fade one-second sweeps of 2+ ticks outside news, t+5 s to t+10 min) | Rank 6 | futures, 1-second bars |
| MMF397-1 (notes richen as they cross 397 days to maturity, money-fund eligibility) | Rank 3 | cash, FedInvest |

## Common rules

- **Seal.** Nothing dated 2025-01-01 or later is read: every read of `data/norm/v1/ohlcv-1s/` and
  `data/cash/fedinvest/` filters on the partition year and session date before loading, and a test
  asserts the latest date loaded is before 2025-01-01.
- **Windows.** Futures cards: development 2010-06-07..2018-12-31, validation 2019-2022, recent
  2023-2024. MMF397-1: development 2018-01-02..2020-12-31, validation 2021-2022, recent 2023-2024. All
  three read in one run and reported apart.
- **Costs.** desk-v1 at USD 3k DV01 per order through the existing helpers (`ustalpha.eval.desk_cost`,
  `ustalpha.cashrv`); never print cost parameters. Report a one-tick-per-side stress for the futures
  cards and a 2x cost stress for MMF397-1.
- **Gates.** L0 (PROCESS section 1) on development; book admission (batch 16) on development and
  validation; and, new from this batch, a book candidate must also have net > 0 in recent. Cards
  under 100 development trades are underpowered and cannot pass L0 on t alone.
- **Family.** SETREV-1, CLOSE16-1 and LDNFIX-1 are one family for admission (at most one enters a
  book; the others are reported with their correlations).
- **Citations.** The scout had no network; its citations are not verified. They are context, not
  evidence; nothing in a verdict rests on them.
- **Clock and P&L.** ET clock from tz-aware UTC timestamps; 1-second bars are labelled by start
  (`ts` = second start); "the last trade at or before T" is the close of the last bar with volume
  starting before T. P&L in bp of yield per USD 3k DV01 (REL-1 convention), front contract, no trade
  across a roll. Where a file is silent, numbered rulings in REPORT.md before any return.

## Who screens what

Two independent Claude background agents per lane (Codex and Antigravity are out of quota until
2026-12-14 and about 2026-12-13); neither may read the other's folder.
- Futures cards (SETREV-1, CLOSE16-1, LDNFIX-1, SWEEP-1): `research/signals/L0/claude/b31a/` (run id
  `claude-r0-20261208`) and `research/signals/L0/claude/b31b/` (run id `claude-r1-20261208`, second
  independent implementation).
- MMF397-1: `research/signals/L0/claude/b31c/` (`claude-r0-20261208`) and
  `research/signals/L0/claude/b31d/` (`claude-r1-20261208`).

## Results

Four independent Claude screens (A and B for the futures cards, C and D for MMF397-1), each from the
card text alone. Each cell: trades (or event dates), net bp per trade, floored daily t (MMF397-1:
t clustered by date). Desk-v1 at USD 3k DV01.

| card (H1) | screen | development | validation | recent |
|---|---|---|---|---|
| SETREV-1 | A | 104, -0.03 (-0.59) | 59, -0.33 (-2.85) | 28, +0.32 (1.02) |
| SETREV-1 | B | 76, -0.02 (-0.28) | 49, -0.22 (-1.84) | 23, +0.19 (1.13) |
| CLOSE16-1 | A | 95, -0.13 (-1.59) | 53, -0.06 (-0.39) | 18, -0.31 (-1.91) |
| CLOSE16-1 | B | 88, -0.11 (-1.24) | 52, -0.08 (-0.54) | 18, -0.31 (-1.91) |
| LDNFIX-1 | A | 55, +0.06 (0.38) | 42, +0.11 (0.54) | 15, -0.22 (-0.43) |
| LDNFIX-1 | B | 51, +0.01 (0.08) | 42, +0.13 (0.60) | 13, -0.15 (-0.32) |
| SWEEP-1 | A | 3,392, +0.01 (1.03) | 1,888, -0.06 (-3.09) | 915, -0.02 (-0.63) |
| SWEEP-1 | B | 3,341, +0.01 (0.62) | 1,852, -0.05 (-2.39) | 890, -0.02 (-0.53) |
| MMF397-1 | C | 68 dates, -0.49 (-1.73) | 45, +0.74 (1.66) | 45, -0.47 (-0.88) |
| MMF397-1 | D | 70 dates, -0.38 (-1.29) | 46, +0.33 (0.67) | 46, -0.31 (-0.60) |

The pairs agree on every sign. Trade counts differ where the screens read the text differently
(SETREV-1: B excludes month-end days E-3..E from H1, A keeps them and reports them apart).

**Decision (Claude, 2026-12-08): all five cards rejected at L0; no book candidate.**
- SETREV-1: the settlement push is not given back. Both screens find it continues after 15:00
  (the fade loses in validation, and B's longer exits at 15:30 and 16:00 lose in development with t
  -2.3 and -2.0). That continuation is a results-informed lead for a later card, labelled as such.
- CLOSE16-1: no reversal after the 16:00 close, even before costs.
- LDNFIX-1: 51-55 development trades (2010-2014 Fed operations closing near 11:00 exclude whole
  years); the ZF secondary was the batch's best development arm (+0.26-0.27 bp, t 1.8-1.9) but is zero
  or negative in validation and recent. The London-clock falsification had 0-7 trades per window.
- SWEEP-1: one-second sweeps did revert in 2010-2014 and stopped after; gross is about 1.1-1.2x the
  round trip; a 60-second delay turns it negative.
- MMF397-1: no richening at the 397-day line in any window; the bill-hedged variant is a front-end
  curve bet (-5 bp an event in 2022), as IDXOUT-1 was.
- Every futures arm loses in every window under the one-tick-per-side stress.

Process notes: screen B read UB and TN desk-v1 costs through the private table's loader (the
batch-30 extract lacks those roots) and checked the shared roots match; no parameter is printed.
TN 1-second partitions for 2013-2015 are missing locally.
