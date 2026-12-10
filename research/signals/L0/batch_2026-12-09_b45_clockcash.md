# L0 batch 45: CLOCKCASH-1, the clock machine on cash Treasury spreads (pre-registration)

Written 2026-12-09 by Claude (push time in git), before any return of this card was computed.

## Why

CLOCKWF-1's machine (walk-forward choice among clock cells, frozen at
`research/signals/L0/claude/b42_recon/clockwf1_frozen.py`) is the only book that held on unseen years
(2025-2026 Sharpe 1.25). CLOCKWF-2 showed that widening its futures menu adds noise. The book needs
a second, uncorrelated source. Cash relative value around the same clocks is a different footprint:
the on-the-run premium, the cash-futures basis and the cash curve move around auctions, month-ends
and releases for reasons futures outrights do not see (OTRPRE-1, the cash lane's most persistent
lead, lived on the auction clock). This card runs the same machine on cash spread instruments.

## Rule

- **Machine:** CLOCKWF-1's, unchanged (training NW t with automatic lag >= 2.5, same sign in both
  halves of training, at least 30 events; at most one cell per clock, the highest training t;
  equal risk with one scale a year; netting; the trade sign is the training mean's sign).
- **Clocks:** CLOCKWF-1's 21 clocks and event dates (from its calendar code).
- **Windows (daily, FedInvest `eod_px`, about 15:30 New York):** W1 eod D-3 to eod D-1; W2 eod D-1 to
  eod D; W4 eod D to eod D+2; W5 eod D+2 to eod D+5. (No intraday windows: cash has one price a day.)
- **Instruments (12), all DV01-neutral at USD 3k DV01 per leg:** for each of the 2-, 5-, 10- and
  30-year tenors: (a) on-the-run minus first off-the-run of the same original tenor; (b) on-the-run
  cash against its futures contract (ZT, ZF, ZN, UB) at the 15:30 one-minute bar, hedge ratio by
  DV01; (c) the 2s5s10s and 5s10s30s on-the-run cash flies (1:-2:1 DV01) and the 2s10s and 10s30s
  on-the-run steepeners (two more). On-the-run status from the securities master as of each date.
- **Costs and carry:** desk-v1 cash buckets per leg (futures legs desk-v1), financing at SOFR (EFFR
  before SOFR), SOMA lending fee on shorts where listed, coupon accrual on cash legs; never printed.
- **Walk-forward:** training from 2011-07 (FedInvest start); test years 2014-2024; decision on
  2019-2024. Placebo: 200 fake calendars through the same machine.

## Pass rule

1. 2019-2024 Sharpe >= 0.7, NW t >= 2.0, at least 4 of 6 years positive, above the placebo's 95th
   percentile;
2. daily correlation with CLOCKWF-1's 2019-2024 book below 0.3, and the equal-risk sum of the two
   books above CLOCKWF-1 alone;
3. both builds agree; net > 0 at 2x cost.

**If it passes:** one read of the sealed cash window 2025-01-01..2026-11-30 with the frozen machine,
run once by Claude (no cash study has spent it; OTRPRE-1's forward ledger starts 2026-12-09). Gate:
Sharpe > 0 over 2025-2026. A pass makes CLOCKCASH-1 a forward ledger beside BOOK-3.

## Who screens what

Two Claude agents, each building the cash instruments independently on top of the frozen machine:
I (`claude/b45i/`, `claude-r0-20261209`) and J (`claude/b45j/`, `claude-r1-20261209`). Seal at
2025-01-01 (a test asserts it). Every data ruling (on-the-run switch dates, missing first
off-the-run, futures front and roll, the 30-year contract choice) is written before results.

## Results

| test years | screen | Sharpe | NW t | years positive | placebo pct | 2x cost Sharpe |
|---|---|---|---|---|---|---|
| 2014-2018 | I | 0.92 | 2.64 | 5/5 | 99.5 | 0.20 |
| 2014-2018 | J | 0.74 | 2.03 | 4/5 | 100 | 0.09 |
| **2019-2024** | I | **0.20** | 0.62 | 4/6 | 67 | -0.18 |
| **2019-2024** | J | **0.30** | 1.02 | 4/6 | 86.5 | -0.29 |

Correlation with CLOCKWF-1's 2019-2024 book: -0.04 (I), -0.05 (J); equal-risk sum 0.91 (I), 0.99
(J), both below CLOCKWF-1 alone (1.05 when recomputed on 2019-2024 test years only).

**Decision (Claude, 2026-12-09): CLOCKCASH-1 rejected; both builds agree. No 2025-2026 read.** Cash
spreads around the clocks carried information in 2014-2018 (above every placebo in both builds) but
it faded in 2019-2024, and desk cash costs plus the SOMA lending fee take about 70% of the gross
(gross Sharpe 0.71 in screen I). It is uncorrelated with the futures clock book but too weak to add
to it. Most-held cells: on-the-run minus off-the-run 10-year around releases and auctions, the
2-year cash-futures basis around month-ends.
