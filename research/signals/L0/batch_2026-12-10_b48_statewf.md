# L0 batch 48: STATEWF-1, the walk-forward machine on market states instead of clocks (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of this card was computed.

## Why

The one book that held on unseen years (CLOCKWF-1) is a machine that picks cells from a structured
menu using earlier years only, under a strict eligibility rule and a placebo. Single state-based cards
(trend, volatility, positioning, cross-asset, funding) all failed one at a time; none was ever run
through such a machine. STATEWF-1 does that. It is a different family from the clock book (its
cells are conditioned on observable market states, not dates), so its unseen years 2025-2026 are
still available for one clean read.

## Rule

- **States (20), each known at the 15:00 New York mark of session D, from data on disk, with each
  source's publication lag applied:** ZN 20-session return; ZN 20-session realized volatility; 2s10s
  futures-implied slope 20-session change; ZN 5-session return; ES 5-session return; VIX level; VIX
  5-session change; CL 5-session return; 6E 5-session return; 10-year breakeven 20-session change
  (FRED, lagged one day); swap spread (2-5y swaps minus GSW) 20-session change; SOFR (EFFR before
  2018-04) minus the IORB/IOER rate; ON RRP 20-session change; TGA 20-session change; TFF
  leveraged-fund net ZN position z-score (weekly, available the Monday after the Friday release);
  TFF asset-manager net ZN position z-score; daily EPU index 20-session mean; ZN option implied
  volatility (where held; else dropped); the ZN-ZF 5-session relative return; primary-dealer net
  coupon position z-score (weekly, lagged as published).
- **State cells:** for each state, its top tercile and bottom tercile, terciles computed on the
  trailing 750 sessions known at D (no full-sample cut points).
- **Horizons:** H1 the D mark to the D+1 mark; H5 the D mark to the D+5 mark (a new H5 position each
  qualifying day, positions overlap and are netted).
- **Instruments:** CLOCKWF-1's twelve (ZT, ZF, ZN, TN, ZB, UB, the five DV01-neutral pairs, the SR3/ED
  red pack). Cells: 20 states x 2 terciles x 2 horizons x 12 instruments = 960.
- **Machine:** CLOCKWF-1's, unchanged in spirit: each January, a cell is eligible if its training
  Newey-West t (automatic lag, on the daily P&L of the cell) is at least 2.5, its mean has the same
  sign in both halves of training, and it has at least 250 active training sessions; at most one cell
  per state (the highest training t); equal risk with one scale a year; netting of same-instrument
  orders; desk-v1 at USD 3k DV01 (tick-v1 for the pack); trade sign = sign of the training mean.
- **Walk-forward:** training from 2010-06 (or each state's first available date); test years
  2013-2024; decision on 2019-2024.
- **Placebo:** 200 runs in which every state series is circularly shifted by an independent random
  offset of at least 250 sessions (keeps each state's persistence, breaks its timing), through the
  same machine.

## Pass rule

1. 2019-2024 Sharpe >= 0.7, NW t >= 2.0, at least 4 of 6 years positive, above the placebo's 95th
   percentile;
2. daily correlation with CLOCKWF-1's 2019-2024 book below 0.3, and the equal-risk sum above
   CLOCKWF-1 alone;
3. both builds agree.

**If it passes:** the frozen machine is read once on 2025-01-01..2026-11-30 by Claude (a clean,
unseen window for this family). Gate: Sharpe > 0 over 2025-2026 with both years reported. A pass
makes it a forward-ledger candidate beside BOOK-3.

## Who screens what

Two Claude agents, independent builds: T (`claude/b48t/`, `claude-r0-20261210`) and U
(`claude/b48u/`, `claude-r1-20261210`). Seal at 2025-01-01 (a test asserts it). Every state's source,
publication lag and any state dropped for lack of data are written before results.

## Results

(filled after the screens)
