# L0 batch 54: Treasury ETF flows and the ECB clock (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of these cards was computed, after the owner
approved downloading free public data (2026-12-10): Treasury ETF shares outstanding (`docs/DATA.md` section 4,
`data/derived/etf_shares/v1/etf_shares.parquet`, local only) and the ECB decisions calendar
(`configs/calendars/ecb_decisions.csv`). No index-extension history is freely available (Bloomberg Terminal
only), so no index card is carded. Two independent builds per card.

## Card ETFWF-1: walk-forward machine on Treasury ETF flows (new family `flow.etf_creations`)

Card author: Claude (no scout; the design reuses the CLOCKWF-1 machine and its lessons).

- **Mechanism.** Net creations of Treasury ETFs are investor demand for duration that authorised participants
  meet by buying (or hedging and later buying) bonds; redemptions the reverse. If the hedge unwinds or the
  demand persists over days, prices keep moving after the flow is public (continuation); if flows chase past
  returns, the price may revert. The machine learns the sign per cell and must beat placebos.
- **Flow.** For fund f on date t: dDV01_f,t = (shares_out_split_adj_t - shares_out_split_adj_t-1) x nav_t-1 x
  D_f x 1e-4 (USD per bp; positive = investors bought duration). Fixed durations D_f (approximate effective
  durations, fixed now, never fitted): TLT 17, TLH 11.5, SPTL 16, TBT -34 (a -2x fund on 20y+: creations sell
  duration); IEF 7.5, IEI 4.5, GOVT 6, SPTI 5; SHY 1.9, SPTS 1.9, SHV 0.3, SGOV 0.1. TIP excluded (real rates).
  Missing shares on a date: that fund's flow is 0 for the date and the next difference spans the gap.
- **Segments (3 "clocks" x 2 signs = 6 clocks).** LONG = TLT, TLH, SPTL, TBT; MID = IEF, IEI, GOVT, SPTI;
  SHORT = SHY, SPTS, SHV, SGOV. For each segment, F_t = sum of dDV01 over its funds; z_t = F_t / sd(F over the
  previous 250 dated observations, ending at t-1). Clock IN_seg fires when z_t >= 1.5, OUT_seg when z_t <= -1.5.
- **Timing (conservative).** A value dated t is public by the morning of t+1. Event day D = the first session
  after date t. Windows from 15:00 New York marks: V1 mark D to mark D+1; V2 mark D to mark D+3; V3 mark D to
  mark D+5. Overlapping events in one cell are averaged (as RULEWF-1).
- **Instruments.** CLOCKWF-1's 12 (ZT, ZF, ZN, TN from 2016-01-11, ZB, UB, the five DV01-neutral pairs, the red
  SR3/ED pack); USD 3k DV01 per unit. 6 clocks x 3 windows x 12 = 216 cells.
- **Machine (CLOCKWF-1 unchanged).** Each January, per clock, keep the cell with the highest training NW t
  (automatic lag) if t >= 2.5, net mean > 0 in both training halves, >= 30 training events; position = sign of
  the training mean (continuation or reversal). Equal risk across held cells, one scale a year, netting
  (`research/signals/L0/claude/b42_recon/clockwf1_frozen.py` sizing, netting and cost code). Training from the
  first date with 250 prior observations (about 2008 for the iShares funds; SPDR, GOVT and SGOV join when they
  have 250 observations); test years 2013-2024; decision on 2019-2024.
- **Placebo.** 200 runs; each segment's z series is shifted circularly by its own random offset of at least 250
  observations (clock definitions, thresholds and machine unchanged). Must beat the 95th percentile.
- **Pass (all).** 2019-2024 Sharpe >= 0.7; daily NW t (lag 10) >= 2.0; >= 4 of 6 years positive; above the
  placebo 95th percentile; daily correlation with CLOCKWF-1's 2019-2024 book < 0.3; equal-risk sum with
  CLOCKWF-1 above CLOCKWF-1 alone on 2019-2024; mean gross per held event >= 3x the desk-v1 round trip; both
  builds agree (verdict; Sharpe within 0.15).
- **Report rows (never decide).** R1: correlation of each segment's F_t with the prior 5-session ZN/ZB return
  (do flows chase price?). R2: the same machine with thresholds 1.0 and 2.0. R3: flows of one family only
  (iShares).
- **If it passes.** One read of 2025-01-01..2026-11-30 by Claude with the frozen code (this family has never
  read it), logged in the holdout ledger; read pass rule Sharpe > 0 with the 2019-2024 sign.
- **Honest prior.** About 8%. For: a public, daily, sized flow series the record never used. Against: flows are
  mostly arbitrage-driven and small relative to the futures market; flow-chasing makes them a lagged price
  signal, and price-rule events (RULEWF-1) failed.

## Card ECBCLK-1: ECB decision as a timed clock (clock family; no 2025-26 read)

Binding rule: `research/ideas/round52_2026-12-10/SCOUT_FOREIGN.md` section 2. Frozen `clockwf1_frozen.py` with
the clock list extended to 22: scheduled ECB decisions only (`scheduled` = 1 in `ecb_decisions.csv`), timed at
`release_time_utc` converted to New York time; windows W2 (mark D-1 to the price one minute before release)
and W3 (first price after the release minute to mark D) only; 24 new cells; everything else unchanged.

**Pass (2019-2024 decision; 2013-2018 reported):** the 22-clock book's Sharpe >= CLOCKWF-1's 1.0405; the
ECB-held-cells sub-book net > 0 and above the 90th percentile of both the frozen fake-calendar placebo and the
shifted-Thursday placebo (same weekday one and two weeks later, off ECB weeks, same minute); both builds agree.
If no ECB cell is ever eligible: "no change". A pass means a forward-only shadow variant beside BOOK-3.
Prior about 4%.

## Common rules

Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, seal 2025-01-01 (only
Claude may read past it, only as pre-registered above). desk-v1 via `ustalpha.eval.desk_cost` (never printed
or written), tick-v1 for the pack. Builds never write a cost level, a local path or vendor data (the ETF file
values themselves stay in `data/`; only aggregates go into results).

## Who screens what

- ETFWF-1: A (`claude/b54a/`, `claude-r0-20261210`) and B (`claude/b54b/`, `claude-r1-20261210`).
- ECBCLK-1: C (`claude/b54c/`, r0) and D (`claude/b54d/`, r1).

Trial ids `<ID>/<arm>/<build>` (one hyphen in the ID, alphanumeric arm).

## Results

Filled 2026-12-10 by Claude after intake of all four builds (`claude/b54a` .. `claude/b54d`; REPORT.md files
written by Claude from the agents' final messages). **Both cards fail; both builds agree on each. No 2025-2026
read is triggered. CLOCKWF-1 remains the only held book.**

| card | build | 2013-18 Sharpe | 2019-24 Sharpe | key fact | verdict |
|---|---|---|---|---|---|
| ETFWF-1 | A / B | -0.41 / -0.41 | 0.00 / 0.00 (no cell held) | best 2019-24 training t 2.17-2.47 < 2.5; placebo pct 55 / 60; 2013 and 2015 holdings lost | rejected |
| ECBCLK-1 | C / D | 0.5792 / 0.5792 | 1.0405 / 1.0405 | no ECB cell eligible in any year (best training t 1.46-2.18); ECB sub-book 0 | no change (rejected as an addition) |

Notes:
- ETFWF-1 report rows: flows of medium-maturity ETFs mildly chase past prices after 2019 (correlation about
  +0.15-0.19 with the prior 5-session ZN/ZB return); long and short segments are weak. Threshold 1.0: 2019-24
  Sharpe 0.01; threshold 2.0: -0.13; iShares only: nothing held. Some one-day share-count spikes look like file
  glitches (kept; the card set no filter). The two builds also found that the SPDR NAV in the clean table is not
  split-adjusted; both divided it by the split factor (ruling), so the flow series agree.
- ECBCLK-1: 134 scheduled ECB decisions to 2024 (release 07:45 New York for most; 08:15 from 2022-07); W3/ZN
  gross per event about -0.6 to -1.0 bp, t about -1, noise as the scout expected.
- Data follow-up: the clean ETF table's `nav` column should carry a split-adjusted twin
  (`nav_split_adj`) before any later use.
