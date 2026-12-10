# Round 52 scout: execution, netting, sizing and instrument choice for CLOCKWF-1

Claude scout, 2026-12-10. Lens: can the net Sharpe of CLOCKWF-1, the only book we hold, rise
without changing which cells it selects? No new return backtest of an alternative rule was run.
The shares below come from the frozen machine (`research/signals/L0/claude/b42_recon/clockwf1_frozen.py`,
sha256 `8a0b623d...`, default sealed run, test years 2013-2024). It was imported unchanged and
split into gross and cost. It reproduces the frozen net Sharpe exactly (0.5792 and 1.0405). The
scratch script is not committed. Desk-v1 only. Every cost figure is a rounded share of gross; no
cost level is written here.

## 1. How much cost takes, and whether netting is already applied

**Cost as a share of gross (desk-v1, netted, as the frozen book charges it):**

| year | cost / gross | net Sharpe | gross Sharpe |
|---|---|---|---|
| 2013 | about 100% (gross barely positive) | -0.02 | 0.42 |
| 2014 | 29% | 0.80 | 1.13 |
| 2015 | 50% | 0.15 | 0.29 |
| 2016 | 11% | 1.36 | 1.53 |
| 2017 | 40% | 0.41 | 0.69 |
| 2018 | 23% | 0.93 | 1.21 |
| 2019 | 10% | 1.46 | 1.61 |
| 2020 | 5% | 2.62 | 2.76 |
| 2021 | 11% | 0.83 | 0.93 |
| 2022 | 8% | 0.69 | 0.75 |
| 2023 | 29% | 0.26 | 0.36 |
| 2024 | 16% | 0.78 | 0.93 |
| **2013-2018** | **27%** | **0.58** | **0.79** |
| **2019-2024** | **9%** | **1.04** | **1.15** |
| 2025-2026 (from the capacity report, already read) | about 9% | 1.25 | 1.37 |

**The ceiling on execution:** if every order were free, net Sharpe would equal gross Sharpe.
Any cost-only change can therefore add at most **+0.21 (2013-2018) and +0.11 (2019-2024)**.
A bar of "+0.1 in both periods" cannot be met in 2019-2024 by cutting cost unless the cost goes
almost to zero.

**Where the cost goes** (shares of the 2013-2024 cost):
- By window: mark-to-mark windows (W1, W4, untimed W2) about 52%; W2 (exits at T-1) about 28%;
  W3 (entries at T+1) about 21% (unnetted attribution).
- By order minute after netting: about **74% at the 15:00 marks**, about **26% at release
  minutes** (T-1 and T+1), in both periods.
- By instrument: outrights about 51%, DV01-neutral pairs (two legs) about 44%, the red SR3 pack
  about 5%.
- Rolls inside a hold: about 1-3% of the netted cost.

**Netting: already applied.** Ruling 4 and `ledger()` in the frozen code sum the signed quantity
of every order with the same root, dated contract and minute across all clocks and cells. Pair
legs net against outrights in the same contract. Inner 15:00 marks of multi-day holds cancel
unless a roll falls there. Netting cuts the unnetted cost by only **about 3-4%** (netted/unnetted
0.96 in 2013-2018, 0.97 in 2019-2024). Cross-clock overlaps on the same contract and minute are
rare, so little is left to gain from it. Training uses each cell's unnetted cost, which is slightly
conservative for selection. `research/book/AGG-WF-1.md` is a different object: it combines 53 sleeve
daily streams at the daily level, does no minute netting (`research/book/ledger.md`: "no netting
is applied") and does not contain CLOCKWF-1.

**The largest execution risk is release-minute fills, not desk cost.** The red-team M4 stress
adds extra slippage to every non-mark order: half a tick takes 2013-2018 from 0.58 to 0.38 and
2019-2024 from 1.04 to 0.92. That is larger than the whole desk-v1 effect in 2019-2024. About a
quarter of the netted order quantity sits at T-1 and T+1.

## 2. Recommended execution-only card (one; no second card clears the bar)

### CLOCKEXEC-1: release legs moved to a quiet minute

**Rule.** The frozen machine runs unchanged: same calendars, cells, training statistic,
selection, signs, equal-risk weights and yearly scale. The code asserts that the held lists equal
the frozen ones byte for byte. Only the fill minute of release-adjacent legs changes:
- timed W2 cells exit at the close of the bar starting at **T-6** (price at T-5), not T-1;
- W3 cells enter at the close of the first bar starting at or after **T+4** (price at T+5), not
  T+1;
- k = 5 minutes is fixed now on market-structure grounds: it leaves the release minute and the
  minute after it. It is not tuned. k = 2 and k = 10 are reported and never decide.
- Untimed W2 and all W1 and W4 legs are unchanged (15:00 marks). Netting stays as frozen: same
  root, contract and minute.

**Step 0, measurement (execution only, no returns).** On the `tbbo` and `mbo` tape
(2025-11-30 onward), measure the quoted half-spread and top-of-book depth of ZT, ZF, ZN, TN, ZB
and UB at T-1, T+1, T-5 and T+5 around the book's timed clocks, against ordinary minutes. This
uses the same method as EXEC-2. It produces the ratio of release-leg cost to ordinary-minute cost
at k = 1 and k = 5, which calibrates the stress below. It reads spreads, not returns, so it spends
nothing. If the tape is too thin, the red-team half tick at T±1 and a quarter tick at T±5 apply,
fixed now.

**Evaluation windows.** Walk-forward test years 2013-2018 and 2019-2024 only. Seal at 2025-01-01.
2025-2026 is not read.

**Pass rule (all must hold; both builds agree to 0.01 of Sharpe):**
1. At frozen desk-v1 (no extra slippage), net Sharpe falls by no more than 0.05 in each period.
   The quiet-minute legs must not destroy the gross.
2. Under the step-0 release stress (each leg charged its measured or fixed extra slippage), net
   Sharpe is at least the frozen book's stressed Sharpe **+0.10 in both periods**.
3. Selection, signs and weights are identical to the frozen machine (asserted).

A pass does not amend BOOK-3. Under `research/book/FORWARD_BOOK-3.md`, any machine change
restarts the forward window, so a pass becomes a **shadow execution variant** reported beside
BOOK-3 from 2027-01-04, with T±1 and T±5 fills recorded separately.

**Honest prior.**
- At frozen cost the expected change is about 0 (plus or minus 0.05). W2 and W3 cells are about
  40% of held cell-years, and CLOCKMIN-1 found no tradable edge in T+1..T+15, which suggests the
  first minutes carry little of the edge. The W2 pre-release drift in T-5..T-1 is unknown.
- Under the stress, the gain is at most what the T±1 slippage removes: about 0.12 (2019-2024) and
  about 0.20 (2013-2018) at half a tick.
- Probability of passing: about 30%.
- If it passes, it protects about 0.1 of realistic Sharpe. It does not raise the Sharpe in the
  frozen accounting, and it does not move the book toward 2-3.

## 3. Dropped ideas

- **Listed inter-commodity spreads for the five pairs (ics-v1).** Pairs carry about 44% of the
  cost, but ICS-1 (`research/signals/L0/batch_2026-12-07_intraday.md`) found the listed round trip
  dearer than two outright legs at desk cost: the spread tick is coarse against the curve DV01.
  It would also lose netting against outrights.
- **More netting, or holding through adjacent windows.** Exact-minute netting already captures
  same-contract, same-minute overlaps. It saves only 3-4%, so the remaining room is tiny. Holding
  through the gap between two clocks' windows adds exposure that nothing selected, which makes it a
  selection change.
- **Roll avoidance** (entering the deferred contract when a hold spans a roll). Rolls are 1-3% of
  cost, so the gain is below 0.01 of Sharpe.
- **Cheaper equivalent root** (ZN for TN, ZB for UB). This changes the curve point and the return,
  so it changes the trade rather than its execution.
- **Equal risk per year** (an ex-ante yearly scale instead of the min(sd/c) scale). The realised
  daily sd of the book varies about 7x across years (2013 about 0.2 of the 2019-2024 level, 2022
  about 1.35). A rough approximation from the published per-year Sharpes gives about +0.03
  (2013-2018) and +0.07 (2019-2024). That is below the bar, and since it is now results-informed it
  can no longer be cleanly pre-registered. CLOCKVOL-1 (sizing) already failed.
- **desk-v2.** This is a cost ID, not a rule. BOOK-3 already reports the clock-adjusted desk-v2
  view, and its gain is bounded by the gross-net gap (at most 0.11 in 2019-2024).
- **Settlement-price execution at the 15:00 marks.** About three quarters of the cost is at the
  marks, and the backtest already fills at the mark price. A question for the desk (not verified
  here): is a settlement-price order type available for these contracts, and at what all-in cost?
  No historical cost exists to evaluate it on 2013-2024.
- **Actual-order-size costing.** Charging each fractional order at its own size adds about +0.01
  (capacity report). It changes the accounting, not the execution.
- **No-trade band and contract rounding.** Positions change only when a whole cell enters or exits,
  so a band drops whole events, which is a P&L change. Rounding to contracts is a realism cost, not
  a gain.
- **Passive or limit fills at marks or releases.** Batch 14 found passive fills adversely selected.

## 4. Concentration and book admission

**Clock concentration.** The figures below use each clock's own netted ledger, as a share of the
book net. The shares need not sum to exactly one because of cross-clock netting.

| | 2013-2018 | 2019-2024 |
|---|---|---|
| largest clock, share of net | month-end 30% | 3-year auction 23% |
| top three clocks, share of net | 59% (month-end, CPI, PPI) | about 49% (3y auction, ISM mfg, month-end or 5y auction) |
| clocks with positive net | 11 of 19 held | 14 of 19 held |
| effective number of clocks (inverse HHI, positive shares) | about 8 | about 9 |
| largest risk share (covariance with the book) | 7-year auction 21% | month-end 17% |
| leave-one-clock-out Sharpe range | 0.45 (no month-end) to 0.64 | 0.82 (no 3y auction) to 1.16 |
| best day, share of net | 16% | 13% |
| net kept without the five best days | about one third | about three fifths |

The book is spread across about nine clocks. Its 2019-2024 result does not hinge on one clock: the
worst drop is the 3-year auction, to 0.82. 2013-2018 leans on month-end, which drops it to 0.45
when removed.

**Admission under the book rules** (BOOK section 7b and the `research/book/ledger.md` rule,
treating 2013-2018 as development and 2019-2024 as validation, as in `decision.json`):

| check | result |
|---|---|
| mechanism, pre-registered rule, holdout not failed | yes (2025-2026 read: watch, t 1.76) |
| net mean > 0 in development and validation | yes |
| development NW t >= 1.0 | yes (1.59) |
| mean without the 5 best days > 0 in both | yes |
| no year > 40% of pooled net | yes (largest 32%) |
| no year > 40% of development net | **no: 2016 is 49% of 2013-2018 net** |
| no year > 60% of validation net | yes (2020, 39%) |
| correlation with admitted EOM-1 < 0.3 | yes on all sessions (0.16); 0.48 on the 139 sessions both are active (PROCESS section 9 disclosure; month-end overlap) |
| book test: holdout Sharpe >= 1.0 with t >= 2.0 | **no: 1.25 with t 1.76** |

By the letter, CLOCKWF-1 misses one sleeve check (the 2016 share of development net) and the book
holdout t. Its standing is the one already recorded: `forward watch`.

## 5. Files read

`AGENTS.md`; `research/signals/PROCESS.md` (sections 2c, 3, 9, 10); `research/BOOK_2026-12-07.md`;
`research/signals/CLOCKWF-1/FINAL.md`, `decision.json`, `review_redteam/REVIEW.md` (M4, cost and
netting notes); `research/book/AGG-WF-1.md`; `research/book/ledger.md` (admission rule);
`research/book/FORWARD_BOOK-3.md`; `research/book/clockwf1_capacity/REPORT.md` and
`clockwf1_capacity_results.json`; `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` and
`clockwf1_frozen_results.json`; `research/signals/L0/batch_2026-12-10_b47_clockplus.md`;
`research/signals/L0/batch_2026-12-09_b45_clockcash.md`;
`research/signals/L0/batch_2026-12-07_intraday.md` (ICS-1); `research/signals/EXEC-2/FORWARD_DESKV2.md`;
`data/book/v1/daily_streams.parquet` (EOM-1 and FOMC-1 streams, correlation only).
