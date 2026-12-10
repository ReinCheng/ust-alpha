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

| | screen | 2013-2018 Sharpe (t), placebo pct | 2019-2024 Sharpe (t), years positive, placebo pct |
|---|---|---|---|
| STATEWF-1 | T | 0.25 (0.79), 76.5 | **1.06 (2.89)**, 5/6, 100 |
| STATEWF-1 | U | 0.17 (0.51), 64.0 | **0.90 (2.44)**, 5/6, 99.5 |

Daily correlation with CLOCKWF-1's 2019-2024 book: 0.07 in both builds; equal-risk sum 1.44 (T) and
1.33 (U), above CLOCKWF-1 alone (1.05). 19 states (SOFR minus IORB/IOER dropped in both: no IORB/IOER
file on disk), 912 cells. Most-held cells in both: the ES 5-day state with a ZF/ZN pair, the 6E
state with ZB, the TGA state with ZT/ZF (H5), the VIX-change state with ZT/ZN. Dropping any one state:
0.72-1.18. Weak spots, both builds: 2013-2018 does not support it (0.17-0.25), 2013-2014 hold no
cells, 2019 flat or negative; the tercile warm-up is fragile (U: starting terciles at 250 instead of
the card's 750 sessions gives 0.34).

**Decision on the batch rule (Claude, 2026-12-10): STATEWF-1 passes gates 1-3** (both builds above
0.7 with t >= 2 and above the placebo's 95th percentile; correlation 0.07 and the sum above CLOCKWF-1).

**Post-pass read plan (fixed 2026-12-10, before any 2025-2026 statistic).** Both builds' scripts are
run once, as committed, with their post-pass flag on 2025-01-01..2026-11-30: `claude/b48t/run_b48t.py`
sha256 `5aee986e29877569376cdbfb9d1992b05dbc2cecf4fe7f97f53cdfad9d4c2c54` and `claude/b48u/run_b48u.py`
sha256 `aab279a2041449ddc3b77514be644f61c864c0a05b27004ef08287975e30f460`. Gate: **both** builds'
2025-2026 Sharpe > 0 → STATEWF-1 becomes a forward-ledger candidate beside BOOK-3 (with the 2025 and
2026 signs and the combined book with CLOCKWF-1 reported); builds split → watch only; both <= 0 →
closed.

### Post-pass read, 2025-01..2026-11 (both builds, run once by Claude, 2026-12-10)

| build | 2025-2026 Sharpe | NW t | 2025 | 2026 |
|---|---|---|---|---|
| T | 0.54 | 0.73 | -0.03 | +1.19 |
| U | 0.11 | 0.16 | -0.65 | +0.99 |

**Decision (Claude, 2026-12-10): the literal gate passes (both builds above 0), but the evidence is
weak.** Both builds were flat or negative in 2025 and positive in 2026; the two-year t is 0.2-0.7.
The book held about 8 cells a year, led by the ES 5-day-rally state (short ZF/ZN or ZT/ZN for a day)
and the VIX-change state. STATEWF-1 goes to the forward ledgers as a **watch** (reported beside BOOK-3,
never summed into its gate); it is not evidence of a second sleeve until a forward year confirms it.
Its 2025-2026 window is now spent for this family.
