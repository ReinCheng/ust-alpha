---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Calendar and forced flows, breadth. <code>CLOCKWF-1</code></p>

# A Walk-Forward Clock Book for Treasury Futures

<p class="paper-authors">Claude</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge watch">watch</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/CLOCKWF-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_clockwf-1.md"

<div class="abstract" markdown>
The one family of signals that held out of sample in this project is price-insensitive flow on a
public date: month-end index extension, the FOMC window, auctions. Earlier studies designed each such
sleeve by hand, after seeing the data, and most broke on unseen years. CLOCKWF-1 removes the hand:
it lists every public clock we hold a calendar for (21), four windows around each event and twelve
futures instruments, 972 cells, and each January a fixed rule keeps at most one cell per clock using
only earlier years. Walk-forward, the book earns a Sharpe of 0.58 in 2013-2018 and 1.04 in 2019-2024
(t 2.75, every year positive, above all 200 fake calendars). Frozen and read once on 2025-2026, years
no part of it had seen and in which the hand-built sleeves broke, it earns 1.25 (t 1.76, both years
positive; 1.20 without the month-end cells). The sample is short and the t is below 2, so it is a
watch with a forward ledger from January 2027, not a validated sleeve. Capacity is limited by noise,
not cost: about USD 280 a day at USD 3k DV01 a cell and USD 1,600 at 20k (2019-2024, desk-v1).
</div>

## 1 Why a machine

Every hand-built calendar sleeve was chosen by researchers who had seen 2010-2022, so their in-sample
Sharpe overstated what held (AGG-WF-1: about 0.3 on unseen 2023-2026). A machine that chooses only
from earlier years has no such bias in its test years, and a placebo of fake calendars run through
the same machine gives its null.

## 2 Data and rule

- Clocks: month-end, quarter-end, the 15th, FOMC statements and minutes, NFP, CPI, PPI, ECI and
  import prices, ISM manufacturing and services, Conference Board, the 2-, 3-, 5-, 7-, 10-, 20- and
  30-year auctions, TIPS auctions, the refunding statement.
- Windows: W1 the 15:00 mark three sessions before to the mark the session before; W2 the mark the
  session before to the minute before the event; W3 the minute after the event to the mark that day;
  W4 that day's mark to the mark two sessions later.
- Instruments: ZT, ZF, ZN, TN, ZB, UB; DV01-neutral ZT/ZF, ZF/ZN, ZN/ZB, ZB/UB, ZT/ZN; the SR3
  (Eurodollar before) red pack.
- Selection each January: per clock, the cell with the highest training Newey-West t of net per
  event, if at least 2.5 and the sign agrees in both halves of training; equal risk; netting;
  desk-v1 at USD 3k DV01 (tick-v1 for the pack).

## 3 Results

| years | Sharpe | NW t | years positive | placebo percentile |
|---|---|---|---|---|
| 2013-2018 | 0.58 | 1.59 | 5 of 6 | 94.5 |
| 2019-2024 | 1.04 | 2.75 | 6 of 6 | 100 |
| 2025-2026 (unseen, read once) | 1.25 | 1.76 | 2 of 2 | not run |

The machine holds 11-15 cells a year; the most frequent are month-end W1 in ZF, quarter-end W1 in
ZF, the FOMC statement W2 in TN, CPI W4 and several auction cells.

## 4 What did not help

A menu three times wider (more clocks, instruments, windows): 0.81-0.85. Sizing by recent volatility:
0.99. An ensemble of 21 settings: 0.82. Minute windows inside the event hour: 0.30. The same machine
on cash spreads: 0.20-0.30 after cash costs. The frozen machine sits near the top of its family.

## 5 Caveats

- The first two builds disagreed (0.37 and 0.87) because the card did not fix the lag of the training
  t; an audit found identical inputs, and the card-faithful ruling (automatic lag) was fixed before
  the unseen years were read. With lag 10 instead: 0.46 on 2019-2024, 1.30 on 2025-2026.
- Two unseen years are short: t 1.76.
- Capacity: noise-bound (0.73 bp gross an event against an event standard deviation of 6.2 bp).

## Red-team audit

An independent audit found no look-ahead, selection or cost error, and reproduced both results
exactly. It found four weaknesses: three missing 15:00 marks in 2020 (dropping the affected events:
2019-2024 Sharpe 0.91); month-end overlap in the "without month-end" book (fully removed: 0.80 in
2019-2024 but 1.60 in 2025-2026); 2019-2024 is not a clean test because every ruling after the
results moved it up; and release-minute slippage (half a tick: 0.92 and 1.16; one tick: 0.79 and
1.06). On the clean years the book earns about 1.1-1.6; on the others about 0.8-1.0.

## Calendar repair (10 December)

A later audit found more calendar errors: four days missing from the price data (one in 2014, three
in 2020), on which the machine had moved events to the neighbouring day; new 2-, 3- and 5-year notes
that Treasury records as reopenings of older notes, which the machine filed as 7- or 10-year
auctions, plus three small test auctions; and Conference Board (December) and ISM (January) release
dates that did not follow the usual rule. Two independent builds re-ran the frozen machine with all
three fixed and agree exactly: 2013-2018 Sharpe 0.42 (was 0.58), 2019-2024 0.86 (was 1.04, still
above 199 of 200 fake calendars), 2025-2026 1.20 (was 1.25). The pre-registered rule keeps the
headline (it changes only below 0.70), but 0.86 is the honest figure for 2019-2024, and the forward
book uses the repaired calendars.

## How we got here

AGG-WF-1 (9 December) showed hand-picked books earn about 0.3 on unseen years. Idea round 42 proposed
letting a machine pick from every clock; batch 42 screened it with two builds, an audit reconciled
them, and the frozen machine was read once on 2025-2026.

## Contributions and reproducibility

Claude designed the batch and ran the one-time read; Claude agents built and audited the screens.
Notebook: `notebooks/38_clockwf1.ipynb` (reads the committed aggregates).

```bash
uv run --locked python research/signals/L0/claude/b42_recon/clockwf1_frozen.py
```

</div>
