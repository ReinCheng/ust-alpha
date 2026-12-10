# L0 batch 49, screen B (Claude, run `claude-r1-20261210`): CLOCKEB-1

Binding text: card CLOCKEB-1 in `research/signals/L0/batch_2026-12-10_b49_advisers.md` and the
frozen CLOCKWF-1 machine `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (its rulings in
`RECON.md` there). Independent build: no other batch-49 folder was read. Code: `run_b49b.py`
(sha256 in `results.json` and every `trials.jsonl` row); tests: `test_run_b49b.py`.

## Rulings (written before any CLOCKEB-1 return was computed)

- **E0 Machine.** `run_b49b.py` imports the frozen file unchanged (its sha256 is checked at import
  and must start `8a0b623d`, the hash the batch file names) and uses its loaders, clocks, windows,
  instruments, cells, training split, OPS-1 footprint, netted ledger, books and statistics. It first
  reruns CLOCKWF-1 (primary, automatic training lag) and stops unless the full book reproduces
  2013-2018 Sharpe 0.5792 and 2019-2024 Sharpe 1.0405 (4 decimals). Only the selection and the
  per-clock sizing below are new. No placebo is run (the batch rule needs none).
- **E1 Seal.** Test years 2013-2024 only. The frozen config is built with `post_pass=False`, so every
  input is cut at 2024-12-31 and the frozen `guard` raises on any later row; `run_b49b.py` refuses
  any test year after 2024 before reading anything, and re-asserts that every loaded input's latest
  date is at or before 2024-12-31 (recorded in `results.json`).
- **E2 Cell statistics.** For test year Y and clock c, the training events of a cell are the frozen
  ones (valid, exit session before 1 January Y). Direction = sign of the training mean gross (frozen
  ruling 5); net = direction x gross - cost (unnetted, as frozen); m_k = mean net, s_k = Newey-West
  standard error of that mean with the automatic lag floor(4 (n/100)^(2/9)) (the same estimator as
  `desk_cost.nw_t`, so m_k / s_k equals it), t_k = m_k / s_k. The K cells of the clock are those with
  n >= 30 and s_k > 0 (finite).
- **E3 Shrinkage.** B_c = max(0, 1 - (K - 2) / sum_k t_k^2), capped at 1 (for K <= 2 James-Stein
  does not shrink: B_c = 1). m~_k = B_c m_k. Every one of the K cells enters the sum, including those
  with m_k <= 0.
- **E4 Sign.** "Sign included" is read as: the position's sign is the cell's training direction and
  its weight is proportional to m~_k / s_k^2. A cell needs m~_k > 0: with m_k <= 0 the opposite
  direction earns -|mean gross| - cost < m_k <= 0, so no sign of that cell earns after cost in
  training. Halves rule (card: "same sign in both halves"): the net mean of the first floor(n/2)
  training events and of the rest are both > 0 (the frozen rule, i.e. the same sign as m~_k > 0).
- **E5 One unit of training risk per clock.** Raw weights w_k = m~_k / s_k^2 for the kept cells. The
  clock's training book per event j is sum_k w_k net_kj over the kept cells whose training set holds
  event j (0 otherwise), over the events in any kept cell's training set; sigma_c = its sd (ddof 1).
  Unit-risk weights u_k = w_k / sigma_c. With one kept cell this is 1 / sd, the frozen per-clock
  weight before the year scale.
- **E6 Equal risk across clocks, one scale a year.** As frozen: r_Y = min over clocks with a kept
  cell of 1 / A_c, where A_c = the most summed absolute DV01 the clock holds at one time in year Y
  with weights |u_k| (test-year events of all its kept cells as [entry, exit) intervals, legs not
  netted; a cell's legs sum to one unit), floored at max_k |u_k| (the frozen concurrency floor of
  1). Final weight = r_Y u_k. With one cell per clock this is exactly the frozen r_Y = min sd / conc.
  Clocks with B_c = 0 or no kept cell hold nothing.
- **E7 Book.** Frozen ledger (orders of the same contract at the same minute net before desk-v1 /
  tick-v1 cost, rolls charged), frozen books (full, ex month-end, ex month- and quarter-end), daily
  net on every session, Sharpe x sqrt(252), NW t of the daily net at lag 10 (frozen ruling 8; the
  automatic-lag t is reported), a year positive when its summed net > 0.
- **E8 Pass (batch rule, H1).** Full book Sharpe >= 0.68 on 2013-2018 (CLOCKWF-1 0.58 + 0.10) and
  >= 1.19 on 2019-2024 (1.0405 + 0.15) with NW t (lag 10) >= 2.5 on 2019-2024. Agreement with build A
  is judged at reconciliation, not here.
- **E9 Reported.** For both cards: Sharpe, NW t, years positive per period; for CLOCKEB-1 the
  average number of cells with weight per clock-year (over all 21 clocks, and over clocks holding
  something), B_c by clock and year, and K. Aggregates only: no price level, no ledger, no cost
  parameter.

## Results
Run: `uv run --locked python research/signals/L0/claude/b49b/run_b49b.py` (about 10 s). Code sha256
in `results.json`; frozen machine sha256 `8a0b623d...` checked at import. Every input's latest
loaded date is at or before 2024-12-31 (`results.json` `seal`).

Full book, daily net, desk-v1 at USD 3k DV01 per order, walk-forward test years 2013-2024:

| book | period | Sharpe | NW t (lag 10) | NW t (auto) | years > 0 | cells with weight per clock-year (all 21 clocks) | per holding clock |
|---|---|---:|---:|---:|---:|---:|---:|
| CLOCKWF-1 (frozen, reproduced) | 2013-2018 | 0.58 (0.5792) | 1.59 | 1.58 | 5/6 | 0.56 (12 years) | 1 |
| CLOCKWF-1 (frozen, reproduced) | 2019-2024 | 1.04 (1.0405) | 2.75 | 2.74 | 6/6 | | 1 |
| CLOCKEB-1 | 2013-2018 | 0.45 | 1.13 | 1.12 | 5/6 | 12.6 | 20.9 |
| CLOCKEB-1 | 2019-2024 | 0.72 | 1.88 | 1.89 | 5/6 | 14.7 | 19.5 |

**Verdict (E8): CLOCKEB-1 fails all three gates** (2013-2018 0.45 < 0.68; 2019-2024 0.72 < 1.19;
t 1.88 < 2.5). It is worse than the frozen argmax book in both periods.

Detail (aggregates):

- Clocks holding something per year: 12.7 on average in 2013-2018, 15.8 in 2019-2024 (CLOCKWF-1:
  0.56 x 21 = about 12). Clocks with B_c = 0: about 4.6 a year; coupon15 and refunding never hold,
  CPI holds only in 2023-2024 (B_c below 0.04), FOMC statements only from 2020. K is 33-48 cells per clock once
  training reaches 30 events.
- Shrinkage is moderate (B_c mostly 0.2-0.8: month-end 0.66-0.79, ISM manufacturing 0.41-0.72), so
  after the sign and halves filters a holding clock keeps about 20 cells, most of them the same
  window traded on several correlated instruments. The book is a diversified average of every
  positive cell instead of the single best one.
- By year (Sharpe): 2013 0.22, 2014 2.98, 2015 0.24, 2016 0.55, 2017 -0.24, 2018 0.46, 2019 0.88,
  2020 3.04, 2021 0.16, 2022 -0.26, 2023 0.52, 2024 1.82.
- Ex month-end: 0.19 (2013-2018) and 0.66 (2019-2024); ex month- and quarter-end 0.15 and 0.58
  (CLOCKWF-1 ex month-end 0.45 and 1.09).

Reading: spreading each clock's unit of risk over its ~20 positively shrunk cells dilutes the few
cells with large training t (which the argmax picked) with many low-t cells whose edges do not hold
out of sample. Under these rulings the empirical-Bayes selection does not improve the clock book.
Uncertainty: rulings E4 (sign: no weight for a cell whose directional net mean is not positive) and
E5 (clock risk as the sd of the summed per-event training book) are this build's readings of the
card; build A may read them differently, and the reconciliation should check both first.

Tests: `uv run --locked pytest research/signals/L0/claude/b49b -q` (9 tests: NW se, James-Stein and
EB weights known answers, clock risk and load, reduction to the frozen sizing with one cell per
clock, walk-forward past-only, years after 2024 refused, guard raises on 2025 rows, written outputs
inside the seal and finite). `ruff format` and `ruff check` clean.
