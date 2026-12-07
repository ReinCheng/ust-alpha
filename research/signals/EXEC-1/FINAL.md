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

P2 crosses at once when the top-of-book imbalance already favours the trade (|I| > 0.3, about 23%
of orders) and otherwise rests at the touch for 30 seconds, then crosses. About 21% of orders fill
passively. Passive fills pay adverse selection of about 0.05 bp by +60 seconds, so the gain is
much less than a full half-spread. Longer rests save more (P1-60s 0.021) but only P2 was the
registered headline. The saving holds in every New York hour and every volatility tercile, largest
in high volatility.

## What it means for the book

- **It is a public-tape result, not a desk fill rate.** The queue is inferred from top of book
  (back of queue, trade-through fills, one extra tick per contract beyond displayed size). Real
  queue position, hidden size and latency can make it better or worse.
- **It does not lower the verdict cost.** `desk-v1` is the desk's realised all-in cost and already
  sits below the P0 crossing cost and close to P2's modelled cost. EXEC-1 says the desk's
  realised cost is plausible for a patient algorithm. It gives no new edge beyond `desk-v1`.
  Verdicts stay at `desk-v1`, USD 3k DV01 per order.
- **Waiting costs alpha.** The measurement uses random-direction orders. A signal whose edge decays
  within 30 seconds of the decision loses part of the saving. For the slow sleeves (EOM-1 and
  similar), the 30-second rest is free.
- **Use:** the book's execution layer is P2 (or the desk's own algorithm) for every non-event
  order. Event-time orders (08:30, auctions, FOMC) stay excluded: P2 was not measured there.

## Status

stage closed · verdict validated (as a measurement) · use research benchmark (the book's execution rule) · cost ID `tape-replay`.
