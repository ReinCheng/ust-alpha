# EXEC-1 · Final: passive, imbalance-gated entry saves about a quarter of the crossing cost

Claude, 2026-12-07. Measurement plan: [README.md](README.md). Estimate: [codex/REPORT.md](codex/REPORT.md)
(Codex, 77d931b). Confirm plan: [CONFIRM.md](CONFIRM.md) (f047001, pushed before the run). Confirm
result: [confirm/REPORT.md](confirm/REPORT.md), read once.

## Result

| Window | Days | P0 cost (cross now) | P2 cost (imbalance-gated) | Saving | Day-clustered t |
|---|---:|---:|---:|---:|---:|
| Estimate 2025-12-01..2026-07-31 | 164 | 0.1121 | 0.0860 | 0.0261 | 36.92 |
| Confirm 2026-08-01..2026-11-30 | 82 | 0.1171 | 0.0871 | 0.0300 | 31.37 |

ZN, USD 3k DV01 per order, 5-minute grid 08:00-14:55 New York, event minutes excluded. Yield bp
per order against the decision mid. INTRA-1's clocks give the same answer (confirm 0.0302, t 27.94).
**The registered saving counts: t >= 2 in both windows.**

P2 crosses at once when the top-of-book imbalance already favours the trade (side x I > 0.3, about
23% of orders) and otherwise rests at the touch for 30 seconds, then crosses. About 21% of orders
fill passively under the replay's queue model. The saving holds in every New York hour and every
volatility tercile, largest in high volatility.

## What the saving is made of (after the Antigravity review)

The registered gate passed, but a hostile review
([review_agy/REVIEW.md](review_agy/REVIEW.md), 8 findings, 2 blockers) shows the number overstates
what a live strategy would keep. Claude accepts the findings below.

- **About 55% of P2's saving is imbalance timing, not passive capture** (finding 1). With orders
  placed on both sides at every clock, P2 crosses at once on the side the imbalance is about to move
  against and waits on the side it is about to move for. P2 saves 0.016 bp more than P1-30s while
  filling passively *less* often. A signal that already agrees with the order book (flow, momentum,
  crowded closes) loses most of that half.
- **The passive fills depend on an optimistic rule** (finding 2). About 63% of passive contracts
  come from "trade-through" fills: any print through our limit, even one contract or an
  unspecified-side print, fills the whole 44-46 contract order. Without trade-through fills the
  passive share falls from 21% to about 8%. The net effect of this and of the opposite bias
  (cancellations ahead of us are never credited) is unmeasured.
- **The markouts start too late** (finding 3). They are anchored at the mid at fill time, after
  the book has usually moved a tick against the resting order. Measured from the decision mid,
  passive fills give back about 0.17 bp, not 0.05 bp; the net passive gain is about 0.013 bp an
  order.
- **The t-statistics measure simulator noise, not live uncertainty** (finding 5). Placing a buy and a
  sell at every clock cancels the 30-second mid noise; one random side per clock and multi-day
  clustering would cut t by about half. Model error (findings 1-4) is far larger than the sampling
  error.
- Zero latency, a `ts_recv` join that can credit trades matched just before the decision, a
  one-extra-tick cap on deep crosses, and calendar gaps (11:30 auctions, SIFMA holidays) are
  further, smaller biases (findings 4, 6, 8).

## What it means for the book

- **It does not change the verdict cost, and it does not describe the desk.** `desk-v1` (the desk's
  realised all-in cost, about 0.03 bp an order on ZN at USD 3k DV01, as INTRA-1's README states) is
  far *below* both P0 (0.117) and P2 (0.087). An earlier draft of this page said `desk-v1` sat close
  to P2's cost; that was wrong (review finding 7). The desk's own execution already beats anything
  measured here, so EXEC-1 gives no reason to lower or raise `desk-v1`.
- **Waiting costs alpha.** The orders here have random direction. A signal whose edge decays within
  30 seconds, or that agrees with the order-book imbalance, keeps less of the saving or none.
- **Scope.** Only ZN, 08:00-14:55 New York, non-event minutes. Nothing here covers the 15:00
  settlement window, month-end closes (EOM-1 trades there), other roots, or larger sizes.
- **Use:** a research benchmark only, not the book's execution rule. A follow-up (EXEC-1b) would
  need one signed order per real signal clock, explicit latency on `ts_event`, a capped
  trade-through rule with the three cancellation bounds, decision-anchored markouts, and validation
  of the queue model against CME order-by-order data (held from 2026-10-29). It is worth doing only
  if the desk wants its own algorithm benchmarked; it cannot create a sleeve.

## Status

stage closed · verdict validated (as a measurement of the registered replay; realisable size
disputed, see above) · use research benchmark · cost ID `tape-replay`.
