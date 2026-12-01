# OFI-1 · Trade-flow imbalance in Treasury futures: pre-registration (DRAFT)

Draft by Claude, 2026-12-01, before any return on the data below was computed for this question.
It is committed as final (and this line removed) before any study runs. Category: Order flow and
microstructure › Trade flow.

```
name / family / version: OFI-1 / microstructure.trade_flow_imbalance / v1
lineage:        ideas GK-115, CX-056, GK-113, GK-114, CX-314, GM-311 (order flow); evidence to be
                fixed from the literature review in progress (Cont, Kukanov and Stoikov 2014 on
                order-flow imbalance and price impact; Brandt and Kavajecz 2004 and Fleming,
                Mizrach and Nguyen 2018 on Treasury order flow); our round-3 quick test of GK-115 on
                the 2025-08..2026-11 1-second panel (seen data, not evidence).
question:       Does the aggressor-signed trade imbalance of the last minutes predict the next
                minutes' return of Treasury futures enough to pay the desk's execution cost?
target:         ZN (primary); ZT, ZF, TN, ZB, UB secondary. P&L in bp of yield and USD at
                USD 3k DV01 per order.
inputs+latency: aggressor buy and sell volume per minute (tbbo; `features/flow_1m`), known at the
                minute's end; the trade decision at minute t uses flows up to t.
universe/time:  2025-12-01 .. 2026-11-27 for development and validation; the HOLDOUT is new data
                collected from 2026-12-01 (weekly top-up), because the earlier 12 months overlap a
                panel early quick tests already examined.
landing shape:  book A (minutes), many trades a day.
```

To be completed before any study: exact signal (window, normalisation), threshold, holding
period, non-overlap rule, costs (desk at USD 3k DV01 per order; one tick as stress), windows,
family, kill criteria.
