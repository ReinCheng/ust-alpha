# CLOCKCASH-1, L0 batch 45, screen I (Claude, `claude-r0-20261209`)

Pre-registration: `research/signals/L0/batch_2026-12-09_b45_clockcash.md`. Machine:
`research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, imported unchanged. The runner asserts
its sha256 (`8a0b623d...`, the Amendment 2 freeze). Code: `run_b45i.py`. Tests: `test_run_b45i.py`
(16 tests on synthetic data; one also reads the written output). Outputs: `results.json`,
`trials.jsonl`. Reproduce from the repository root (about 1 minute with 200 placebos):

    uv run --locked python research/signals/L0/claude/b45i/run_b45i.py
    uv run --locked pytest research/signals/L0/claude/b45i/test_run_b45i.py

Everything below is an aggregate. No price levels or cost parameters are given.

## 1. Data rulings (written into the code before the first return was computed)

The rulings are the `DATA_RULINGS` block of `run_b45i.py`, copied into `results.json`.

**D1 Seal.** Every input is cut at 2024-12-31 when it is read, and every input passes the frozen `guard()`:

- FedInvest year partitions 2011-2024;
- the auction file, with the filter `auction_date <= 2024-12-31`;
- futures minute bars with `session_date <= 2024-12-31`;
- SOFR and EFFR partitions 2011-2024;
- SOMA lending, through the library's per-sample readers;
- the GSW par curve, streamed and stopped at 2024-12-31.

The frozen calendar CSVs and the buyback file are parsed whole and then cut on load, as the frozen
code does. The latest date loaded by any input is 2024-12-31. A test checks this. No post-pass read
was made.

**D2 Sessions.** The sessions are the FedInvest dates with nominal end-of-day prices:
2011-07-01..2024-12-31, 3,375 sessions.

- Nine FedInvest dates that a bond-holiday list marks as closed are kept: NFP Good Fridays,
  2017-11-10, 2023-11-10, 2021-06-18 and 2021-12-31.
- Four weekdays have no eod prices: 2012-10-30, 2014-09-12, 2014-11-21 and 2018-12-05. They are not
  sessions, and a return spans them.
- A clock date that is not a session is dropped: CPI 2, ECI + import prices 1, ISM services 1,
  Conference Board 3.

**D3 On-the-run.** Issues are the original new issues of each original term (2, 5, 10, 30 years),
taken from the auction file. Reopenings never start a new issue.

- The tradable on-the-run on session i is the newest issue whose first FedInvest eod price is on or
  before i. FedInvest has no when-issued prices, so the switch happens on the new issue's first
  price date. For every 2011-2024 issue, that date is its issue date.
- Between the auction and the issue date, the previous issue stays on the run.
- First off-the-run = the new issue auctioned just before the current on-the-run.
- On a switch session the leg rolls at the eod price: sell the issue held into the mark and buy the
  new one, which costs two cash orders.
- Switches: 153 (2-year), 155 (5-year), 54 (10-year), 54 (30-year). The off-the-run legs switch on
  the same sessions.

**D4 Missing legs.** A leg's price is usable only if it passes the cash library's mark check
(`pnl._cash_marks`): the survey was public by 15:30, and the eod yield is within 10 bp of the survey
mid yield.

- An unusable or missing price, including a missing first off-the-run, makes the event invalid.
  Invalid events are neither trained on nor traded, and no other issue is substituted.
- Sessions unusable per leg: 15-29 per base out of 3,375.

**D5 Futures (ZT, ZF, ZN, UB).**

- Mark = the close of the last one-minute bar starting 15:00-15:29 New York (the bar that closes at
  15:30), on the rates_1m panel's front contract, on master sessions only.
- 31 sessions have no such bar (mostly early closes). The next return spans the gap within one
  contract, and events entering or exiting on such a session are invalid.
- Rolls follow the panel's front. On the last session before the front changes, the position moves
  to the next contract at that contract's own 15:30 bar (`held_contract_returns`). That gives 54
  rolls per root, no roll gaps, and two orders per roll.
- DV01: the library's synthetic CTD on the GSW par curve published by the session, taken at the
  previous mark.

**D6 The 30-year contract is UB**, as the card fixes. The on-the-run 30-year is deliverable into UB
(CTD near 25 years). ZB, whose basket is 15-25 years, is not used.

**D7 Carry and accrual.** The long P&L of one unit (USD 3k DV01), in yield bp, is:

    (clean + accrued at T+1 + coupons paid between the two settlement dates
     - previous dirty - previous dirty x financing) / previous DV01

- Financing is ACT/360 over the settlement nights, at SOFR from 2018-04-02 and EFFR before.
  Long legs pay it and short legs earn it.
- Short cash legs also pay the SOMA lending weighted-average fee above 5 bp, on nights the issue
  was lent in an operation published by 13:00.
- All legs are measured per unit of DV01 at the previous mark. Pairs, flies (1:-2:1) and the
  cash-futures hedge therefore stay DV01-neutral at every mark.
- Specialness beyond the SOMA fee is not modelled.

**D8 Costs.** desk-v1 at USD 3k DV01 per order: a cash leg at its maturity bucket, a futures leg at
its root.

- Training charges each cell's unnetted entry, exit and roll costs, plus the SOMA fee of the legs
  that are short under the training direction.
- The book nets orders of the same leg at the same mark (frozen `ledger`). The fee is charged per
  short leg and not netted.
- **Net at 2x cost (pass item 3)** = the decision book's holdings with every order and roll cost
  doubled. A full re-run of the machine at 2x is reported beside it and does not decide.

**D9 Windows.** All mark to mark on the master sessions:

- W1: eod D-3 to eod D-1;
- W2: eod D-1 to eod D;
- W4: eod D to eod D+2;
- W5: eod D+2 to eod D+5.

The machine has 21 clocks x 4 windows x 12 instruments = 1,008 cells. An event is traded in the year
of its entry session. It trains year Y only if it exits before 1 January Y.

**D10 Machine.** Frozen and unchanged:

- training NW t with the automatic lag, at least 2.5;
- n >= 30, with both halves of training positive;
- at most one cell per clock, the one with the highest t;
- equal risk with one scale a year, and netting;
- book NW t at lag 10;
- OPS-1 buyback footprint excluded for every instrument (38 operations);
- 200 placebo calendars (`placebo_clocks`, seeds 20261209 + k).

**D11 CLOCKWF-1 comparison.**

- The 2019-2024 book is recomputed with the frozen functions (`load_inputs`, `run_machine`), test
  years 2019-2024 only.
- Correlation is taken on sessions both calendars hold (1,487).
- Equal-risk sum: each book is divided by its own 2019-2024 daily sd. The two are summed on the union
  of sessions (1,513; an absent book counts 0) and compared with CLOCKWF-1 alone on the same union.

## 2. Results

### Decision (test years 2019-2024) and development (2014-2018)

| period | Sharpe | NW t (lag 10) | years > 0 | placebo percentile (p95) | net at 2x cost, Sharpe | gross Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| **2019-2024** | **0.20** | **0.62** | **4/6** | **67.0 (0.54)** | **-0.18** (mean < 0) | 0.71 |
| 2014-2018 | 0.92 | 2.64 | 5/5 | 99.5 (0.53) | 0.20 | 2.06 |

- Sharpe by year: 2014 2.58, 2015 0.34, 2016 0.49, 2017 1.22, 2018 0.41, 2019 0.54, 2020 0.84,
  2021 0.47, 2022 -0.00, 2023 0.25, 2024 -0.97.
- Costs take most of the gross. In 2019-2024 the gross Sharpe is 0.71 and the net is 0.20. Over the
  whole run, the netted costs are about 44% of the gross and the SOMA fee about 19%.
- Reported only:
  - Full re-run at 2x cost: 2019-2024 Sharpe 0.20 (it holds other cells); 2014-2018 -0.12.
  - Training lag 10 (the frozen variant): 2019-2024 Sharpe 0.08; 2014-2018 1.43.

### Against CLOCKWF-1 (2019-2024)

| | value |
|---|---:|
| CLOCKWF-1 recomputed (test years 2019-2024 only), Sharpe | 1.05 |
| daily correlation, CLOCKCASH-1 vs CLOCKWF-1 | **-0.04** |
| equal-risk sum, Sharpe | **0.91** |
| CLOCKWF-1 alone on the same union calendar | 1.05 |

- Check against the frozen default run (test years 2013-2024): its 2019-2024 Sharpe is 1.0405, the
  published number. That run also books December 2018 events on early-2019 sessions. Against it the
  correlation is -0.04, the sum 0.89, and CLOCKWF-1 alone 1.04.
- The cash book is uncorrelated with CLOCKWF-1. It is too weak to add to it, and the sum is lower
  than CLOCKWF-1 alone.

### Cells most often held (test years 2014-2024; 6-18 cells a year)

- **All years:**
  - nfp/W5/OTRvOFF10 (9 of 11 years)
  - month_end/W4/BASIS2 (9)
  - auc_7y/W1/BASIS2 (8)
  - auc_2y/W1/STEEP10s30s (7)
  - ism_svc/W1/BASIS2 (7)
  - ppi/W1/OTRvOFF10 (6)
  - cpi/W4/FLY2s5s10s (6)
  - ism_mfg/W1/BASIS10 (6)
- **2019-2024:**
  - month_end/W4/BASIS2 (6 of 6)
  - auc_7y/W1/BASIS2 (6)
  - quarter_end/W1/FLY2s5s10s (5)
  - nfp/W5/OTRvOFF10 (5)
  - ism_mfg/W1/BASIS10 (5)
  - auc_3y/W2/STEEP10s30s (5)
  - auc_tips/W4/BASIS2 (5)
  - cpi/W4/FLY2s5s10s (5)
  - ism_svc/W1/BASIS2 (5)
- **By instrument, in cell-years:** BASIS2 37, OTRvOFF10 22, STEEP10s30s 22, FLY2s5s10s 16,
  STEEP2s10s 13, BASIS5 12. W1 is the most used window (59 cell-years).
- 2019-2024 net by clock (each cell's own legs, not netted): positive for 7-year auctions, 3-year
  auctions, Conference Board, CPI and month-end. Most negative: NFP, 20-year auctions and the FOMC
  statement.

## 3. Verdict (screen I)

| pass item | result |
|---|---|
| 1. 2019-2024 Sharpe >= 0.7, NW t >= 2, >= 4/6 years positive, above placebo p95 | **fail**: 0.20, t 0.62, 4/6, 67th percentile |
| 2. correlation with CLOCKWF-1 < 0.3; equal-risk sum above CLOCKWF-1 alone | correlation passes (-0.04); **sum fails** (0.91 < 1.05) |
| 3. net > 0 at 2x cost (builds agreeing is for the batch) | **fail**: mean daily net < 0 |

**CLOCKCASH-1 fails screen I.**

- The machine finds real cash structure in 2014-2018: Sharpe 0.92, t 2.64, above 99.5% of placebos.
  The gross edge survives into 2019-2024 (Sharpe 0.71), but the net does not (0.20), and costs at
  2x turn it negative.
- No post-pass read is warranted.

## 4. Caveats

- FedInvest eod is a valuation price. Fills at it are an assumption, and the futures bar at 15:30 may
  not be simultaneous with it. The basis legs carry that timing noise.
- On early-close days the futures leg has no mark, so a held basis position books its P&L on the
  next marked session. Window totals are exact; the daily split is not.
- On-the-run repo specialness is proxied only by the SOMA fee above 5 bp. Shorts of on-the-run
  issues may cost more in practice, which would weaken the result further.
- The SOMA fee is not netted across cells. This is conservative.
