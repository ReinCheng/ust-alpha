# AUC-1b · Long-end auction pressure on UB: pre-registration for the one holdout run

Written by Claude on 2026-11-30 after round 2 of AUC-1 (`review_r1.md`, the four `*/REPORT.md`),
**before any data from the holdout window 2024-08-01..2026-11-20 was read for any purpose.** This
file is committed before the holdout script runs; the run happens once and its result is reported
whatever it is.

## Why this design

Round 2 produced four proposals, each chosen on development data only (171 variants searched in
total: Claude 24, Codex 48, Gemini 49, Grok 50). The gate written in the review before the search:
development net NW t ≥ 2.5 and validation net > 0.

| proposer | design | development net (t) | validation net (t) | gate |
|---|---|---|---|---|
| Gemini | 5/10/20/30-year auctions on UB; short 10:00-12:59, long 13:05-13:55 | +0.382 (2.79) | +0.347 (2.17) | pass |
| Codex | 10-year reopenings on UB; long 13:05-13:30 | +0.336 (2.66) | +0.072 (0.44) | pass |
| Claude | 10/20/30-year auctions on UB; short 10:00-12:59, long 13:05-16:05 | +0.419 (1.88) | +0.356 (1.40) | fail |
| Grok | 10/30-year auctions on UB; long 13:05-14:05 | +0.209 (2.03) | -0.075 (-0.52) | fail |

Chosen: **Gemini's design, unchanged.** It is the broadest (290 development auctions against 51
for Codex's), its pre-auction leg is significant in both windows, it was reproduced independently
by Claude's code (development +0.346, t 2.53; validation +0.369, t 2.28; the small difference is
which 5-year auctions count: original term here), and it survives 1.5-tick costs in both windows.
Codex's design is a 51-auction subgroup whose edge disappears when the exit moves from 13:30 to
13:15. No piece of one proposal is grafted onto another: that would be a new, untested selection.

What the design rests on: the auction supply pressure of FRBNY SR 1188 shows up across the curve,
and UB has the lowest cost per basis point of yield (one tick plus fees is about 0.11 bp per leg
against 0.23 on ZN and 0.21 on ZF), so trading every long-ish auction in UB keeps more of the
gross. The post-leg ends at 13:55, before the 14:00 FOMC-minutes release, and catches the fast
part of the rebound that round 1 found.

## Specification (fixed)

1. **Events.** Nominal fixed-coupon auctions in `configs/calendars/treasury_auctions_notes_bonds.csv`
   with original term 5, 10, 20 or 30 years and competitive close 13:00 New York. Excluded: FOMC
   statement days (scheduled or unscheduled), early-close sessions (no ZN trade from 14:00),
   Databento degraded days, `configs/data_quality.csv` exclude rows (this includes 2025-11-28),
   offerings below USD 1 billion (contingency tests). FOMC-minutes days stay in.
2. **Contract.** The UB front contract of the session (`rolls_volume`), one contract all day.
3. **Pre-leg.** Short one DV01 unit at the first trade at or after close − 180 min; buy back at
   the last trade before close − 1 min (10:00:00 and 12:59:00).
4. **Post-leg.** Long one DV01 unit at the first trade at or after close + 5 min; sell at the last
   trade before close + 55 min (13:05:00 and 13:55:00).
5. **P&L.** Price bps of each leg divided by 18.5 (yield-equivalent bp); short pre, long post.
6. **Costs.** Per leg one tick of that contract on that date plus USD 2.50, at the leg's entry
   price, divided by 18.5. Stress: 1.5 ticks.
7. **Window.** Holdout 2024-08-01..2026-11-20 (declared in `configs/holdouts.toml` before AUC-1
   started). Auction dates come from Treasury FiscalData and, for auctions FiscalData has not yet
   published (after 2026-10-08), from TreasuryDirect's same-day auction query.
8. **Statistics.** Mean net per auction, NW t (lag floor(4(T/100)^(2/9))), per leg, per tenor,
   without minutes days, at 1.5 ticks; control days as in the AUC-1 round-2 conventions (same
   weekday a week before and after, no note or bond auction of any kind, FOMC statement, early
   close, degraded or quality-excluded session), same clocks, same contract.

## Holdout kill list (fixed now)

1. Mean net ≤ 0 → **reject** AUC-1b.
2. Pre-leg mean ≤ 0 → **reject** (the mechanism the design rests on is absent).
3. Mean net without FOMC-minutes days ≤ 0 → **reject**.
4. Control-day mean gross ≥ 50% of the auction mean gross with control t ≥ 2, or auction-minus-
   control gross ≤ 0 → **reject**.
5. Mean net at 1.5 ticks ≤ 0 → **reject** as a spread-crossing trade.

If none fires: holdout mean net ≥ 0.15 bp with NW t ≥ 1.0 → status `validated` (next step:
paper trading with a replay against quoted bid and offer); otherwise `watch`.

Diagnostic, not a kill: from 2025-11-28 the free plan has UB quotes (bbo-1s). For holdout auctions
from that date, replay each leg against the displayed bid and offer at the four clocks and report
the realised spread against the one-tick assumption.

Power, written down now: about 150 holdout auctions with a per-auction standard deviation near
2.3-2.6 bp give a standard error near 0.2 bp; a true effect of +0.35 bp would show t ≈ 1.7. A
negative holdout mean is therefore informative; a positive one is supporting, not proof.
