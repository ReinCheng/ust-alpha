# CLOCKCASH-1 screen J (b45j): CLOCKWF-1's frozen machine on cash Treasury spreads

Claude (agent J), 2026-12-09, run `claude-r1-20261209`, candidate `CLOCKCASH-1/H1/b45j`. Binding
text: `research/signals/L0/batch_2026-12-09_b45_clockcash.md`. Built independently of screen I
(b45i was not read). Machine: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, imported
unchanged after its sha256 is checked (`8a0b623d...`, the Amendment 2 version). Run
`uv run --locked python research/signals/L0/claude/b45j/run_b45j.py` from the repo root;
tests `uv run --locked pytest research/signals/L0/claude/b45j -q`.

## Data rulings (written before any result of this card was computed)

1. **Machine.** From the frozen script, unchanged: the master calendar (sessions with a ZN 15:00
   mark), the 21 clocks and their event sessions, `select_year` (training NW t with the automatic
   lag >= 2.5, same sign in both halves, n >= 30, one cell per clock by highest t, trade sign =
   sign of the training mean gross), `size_year` (equal risk, one scale a year), `ledger`
   (orders of one instrument at one mark netted), `period_stats`, `sharpe` and `placebo_clocks`.
   New here: the four daily windows, the 12 instruments and their data.
2. **Windows.** W1 eod D-3 to eod D-1; W2 eod D-1 to eod D; W4 eod D to eod D+2; W5 eod D+2 to eod
   D+5, counted in master sessions. 21 x 4 x 12 = 1,008 cells. An event belongs to the test year
   of its entry session; training for year Y uses events that exited before 1 January Y.
3. **Cash prices.** FedInvest `eod_px` (clean, per 100, about 15:30 New York) of nominal notes and
   bonds, 2011-07-01 to 2024-12-31, used only on master sessions. If a CUSIP has no price on a
   session, the next priced session's return spans it. FedInvest prices on non-master days (for
   example early-close days without a ZN 15:00 mark) are not used.
4. **On-the-run switch dates.** For each original term (2, 5, 10, 30 years): new issues only
   (reopenings and cash management bills dropped, notes and bonds pooled, term rounded, issued
   from 2005 on: older issues are never on the run after 2011-07, and the 1984-1986 records hold
   pairs of issues with the same dates). On
   session t, the on-the-run issue is the latest new issue whose **issue date** is on or before t.
   The first off-the-run is the new issue auctioned just before it. The master's own
   `on_the_run` switches on the auction date, but FedInvest has no when-issued prices: every new
   2-, 5-, 10- and 30-year issue of 2011-2024 is priced from its issue date (one 2-year and one
   5-year from the next day). Legs are fixed at the event's entry session and held to exit, even
   if a new issue settles inside the window.
5. **Missing first off-the-run.** An event with no price for any leg at entry or exit is not
   valid for that cell. The FedInvest history starts 2011-07, when every tenor already had an
   older issue, so the first off-the-run is always defined. The audit counts are in
   `results.json` (`data.cash`).
6. **Cash P&L (bp per unit of DV01, long).** From priced session p to session i:
   (clean_i + accrued_i + coupons paid - clean_p - accrued_p - dirty_p x financing) / DV01_p.
   - DV01 comes from the eod street yield at settlement. Each leg is reset to one unit of DV01 at
     every mark, without an order.
   - Settlement is T+1 on weekdays, skipping US federal holidays. Accrued interest and coupons
     are taken on that settlement date (regular coupons; odd first coupons are not modelled).
   - Financing is ACT/360 over the nights between the two settlement dates, at EFFR before
     2018-04-02 and SOFR from then on. Each night uses that date's rate, or the last published
     rate if none.
   - A short leg earns the financing (its P&L is the negative of the long P&L) and pays the SOMA
     securities lending weighted average fee on every night whose operation date lists that
     CUSIP (no floor).
7. **SOMA fee in the machine.** The training statistic uses the gross carry P&L and order costs,
   because the fee depends on the trade's sign, which training chooses. The book ledger charges
   the fee on each CUSIP's net short position on every listed night.
8. **Futures front and roll; the 30-year contract.**
   - Contracts: ZT, ZF and ZN for the 2-, 5- and 10-year. The card names UB for the 30-year, and
     UB is used (its CTD is nearest the 30-year on-the-run).
   - Mark: the last close among the front contract's one-minute bars starting 15:00-15:29 New
     York. That is normally the 15:29 bar, so the price is at 15:30, the FedInvest eod time. The
     front comes from the `rates_1m` panel (the previous session's volume leader).
   - Roll: on the front's last marked session, the position moves to the next contract at that
     contract's own 15:00-15:29 close (`norm` one-minute bars), at the cost of two orders. If the
     next contract has no mark, the next return is unknown and the event is invalid.
   - Long P&L = price change x 100 / DV01, with DV01 at the start of each daily interval: the
     RISK-1 synthetic CTD on the GSW curve dated before the session, cut at 2024-12-31.
9. **Instruments.** All DV01 units; the scale is free because sizing is 1/sd.
   - OTR-OFF t: +1 on-the-run, -1 first off-the-run, for t = 2, 5, 10, 30.
   - BASIS t: +1 on-the-run cash, -1 its futures (ZT, ZF, ZN, UB).
   - FLY2s5s10s: +1 / -2 / +1. FLY5s10s30s: +1 / -2 / +1.
   - STEEP2s10s: +1 2y, -1 10y. STEEP10s30s: +1 10y, -1 30y.
   The flies and steepeners use on-the-run cash only.
10. **Costs.** Desk-v1 per order at USD 3k DV01 per leg, times the leg's DV01 share (the belly
    counts twice). Cash legs use the desk cash bucket of the CUSIP's remaining maturity on the
    order session; futures legs use their root. Parameters are never written.
    - Training uses unnetted entry + exit (+ futures roll) costs.
    - The book nets orders of one CUSIP or contract at one mark.
11. **OPS-1.** The frozen footprint applies to every instrument: buybacks from 2024-05-01, from the
    15:00 mark before the operation to its close. Buybacks trade cash Treasuries, so cash
    instruments are inside it.
12. **Book.**
    - Daily net on every master session (flat = 0), Sharpe x sqrt(252), NW t at lag 10.
    - A year is positive if its summed net is positive.
    - The ex-month-end book is reported beside the full book.
    - Decision on 2019-2024; 2014-2018 is reported for information.
    - Placebo: 200 fake calendars (frozen `placebo_clocks`, seed 20261209 + k).
13. **Cost stress (gate 3).** The same held cells with ledger costs doubled. A full re-run with
    costs doubled in training as well is reported beside it.
14. **CLOCKWF-1 comparison.** The frozen `run_machine` on CLOCKWF-1's own inputs, test years
    2019-2024, primary lag, full book. Both books are on the same master sessions.
    - Correlation: daily Pearson over 2019-2024.
    - Equal-risk sum: each book divided by its own 2019-2024 daily sd, then added (ex-post
      scale). A trailing variant scales each year by the previous year's sd.
    - This run of CLOCKWF-1 has test years 2019-2024 only, so 2018 entries that run into 2019 are
      not in it. Its Sharpe therefore differs slightly from the frozen default run (2013-2024).
15. **Seal.**
    - Every input is cut at 2024-12-31 before use: cash prices, auctions, funding rates and SOMA
      lending by year partition and filter, and futures inside the query. `guard()` raises on
      any later row.
    - The frozen loader parses its calendar CSVs and the GSW file whole and cuts them on load
      (its own convention, unchanged).
    - This script has no post-pass mode.

Added after the first (debugging) run, information only, gating nothing:
- In the trailing variant, 2019 is scaled by its own sd, because this run has no 2018 CLOCKWF-1
  book. The first run divided by zero.
- The SOMA fee was about a fifth of the gross in that run, and SOMA's minimum fee (5 bp a year) is
  most of it. So the book is also shown with only the fee above that minimum charged. The minimum
  is SOMA's floor; it is not a market specialness cost.

## Data audit (aggregates)

- 424 CUSIPs were used. On-the-run switches from 2011-07 to 2024: 153 (2-year), 155 (5-year), 54
  (10-year) and 54 (30-year).
- First off-the-run: never missing. Each slot is unpriced on 0.8% of master sessions in 2012-2024;
  these are the master sessions FedInvest does not price (for example Columbus and Veterans Day).
- About 98.7% of events from 2012 on are valid in every instrument.
- Futures 15:30 marks:
  - Every one of the 3,640 master sessions has a mark for each root.
  - The mark comes from the 15:29 bar on 85% (ZT), 97% (ZF), 98% (ZN) and 94% (UB) of sessions.
  - 58 rolls per root, none with a missing next-contract mark.
- Spread daily-return checks while legs are on the run:
  - OTR minus first off-the-run never moves more than 5 bp in a day.
  - Cash minus futures (basis) moves more than 5 bp on 14-23 days per root (at most 17-19 bp).
    These were not filtered (no filter was pre-registered).
- Ledger check: the summed P&L of the held cells equals the ledger gross. SOMA fees were listed on
  about 117k CUSIP-nights.

## Results (decision 2019-2024; 2014-2018 for information)

Full book, daily net at desk-v1:

| period | Sharpe | NW t (lag 10) | years > 0 | placebo pct (p95) | 2x cost Sharpe (same cells / re-selected) | ex-month-end Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| 2014-2018 | 0.74 | 2.03 | 4/5 | 100 (0.33) | 0.09 / -0.09 | 0.80 |
| **2019-2024** | **0.30** | **1.02** | **4/6** | **86.5 (0.44)** | **-0.29 / -0.28** | 0.32 |

- **Sharpe by year:** 2014 1.35, 2015 0.56, 2016 -0.52, 2017 1.39, 2018 1.49, 2019 1.41,
  2020 0.05, 2021 0.47, 2022 -0.33, 2023 1.05, 2024 -0.18.
- **Cells held:** 6-18 a year.
- **Where the P&L goes, 2019-2024** (book units; net = gross - cost - fee): order costs take
  about 53% of the gross, and the SOMA fee about 20% more. Charging only the fee above SOMA's
  5 bp minimum raises the Sharpe only to 0.35 (2014-2018: 0.78).
- **Placebo:** 200 calendars. The fake-date weekday shortfall (29,800) is the same as in the
  frozen machine's own placebo.

Comparison with CLOCKWF-1 (frozen machine, test years 2019-2024):

| | value |
|---|---:|
| CLOCKWF-1 2019-2024 Sharpe (NW t) | 1.05 (2.78) |
| daily correlation, cash book vs CLOCKWF-1 | -0.05 (by year -0.16 to +0.13) |
| equal-risk sum Sharpe (ex-post scale) | 0.99 (t 2.73) |
| equal-risk sum Sharpe (previous-year scale) | 0.90 |

**Cells held most often, 2019-2024** (years held, out of 6):
- 6 years: `ppi/W1/OTR-OFF10`, `ism_svc/W4/OTR-OFF10`, `cb_conf/W1/STEEP2s10s`,
  `auc_3y/W4/OTR-OFF10`, `auc_5y/W4/OTR-OFF5`.
- 5 years: `nfp/W5/OTR-OFF10`, `auc_7y/W5/BASIS2`, `auc_tips/W4/BASIS2`.

Over all test years the 10-year on-the-run premium (OTR-OFF10) is held most (43 cell-years), then
BASIS2 (20) and STEEP2s10s (18). By window: W4 62, W1 45, W5 37, W2 12. Many of these
cell-clock pairings have no clear mechanism (PPI or Conference Board with the 10-year premium);
they look like selected noise, which the placebo percentile supports.

## Verdict (this build)

| gate | result |
|---|---|
| 1. Sharpe >= 0.7 | **fail** (0.30) |
| 1. NW t >= 2.0 | **fail** (1.02) |
| 1. >= 4 of 6 years positive | pass (4/6) |
| 1. above placebo p95 | **fail** (86.5th percentile) |
| 2. correlation with CLOCKWF-1 < 0.3 | pass (-0.05) |
| 2. equal-risk sum > CLOCKWF-1 alone | **fail** (0.99 < 1.05) |
| 3. net > 0 at 2x cost | **fail** (Sharpe -0.29) |
| 3. both builds agree | pending reconciliation with screen I |

**H1 fails in build J.** The cash book is uncorrelated with CLOCKWF-1, but it is too weak to add
to it. 2014-2018 looked promising (0.74, t 2.03, above every placebo), and that strength did not
carry into 2019-2024. Costs take about half the gross even in the decision period, so the edge
does not survive doubled costs. Under the card's pass rule there is no post-pass read of 2025-2026.

Seal: every input's latest loaded date is on or before 2024-12-31 (`results.json` `seal`; a test
asserts it). Outputs: `results.json`, `trials.jsonl` (33 records, `CLOCKCASH-1/H1/b45j`,
`claude-r1-20261209`, development = 2014-2018 test years, validation = 2019-2024). No price level
and no cost parameter is written.
