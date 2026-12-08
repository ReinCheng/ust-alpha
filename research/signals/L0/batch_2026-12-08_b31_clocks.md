# L0 batch 31: benchmark clocks and forced flows not yet used (pre-registration)

Written 2026-12-08 15:45 New York by Claude, before any return of these cards was computed. Why this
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

(to be filled after the screens)
