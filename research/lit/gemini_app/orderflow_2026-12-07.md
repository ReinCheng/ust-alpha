# Gemini Deep Research #28: order-book and order-flow alpha in CME Treasury futures, 1-30 minutes

Read 2026-12-07 in the Gemini app (Neon High, Deep Research), report "Order-Book and Order-Flow Alpha
in CME US Treasury Futures at 1-30 Minute Horizons". Summary by Claude. Every number is the report's
claim and is **unverified**; the per-rule gross sizes below are the report's own desk estimates, not
published results. No project data or cost figures were sent to Gemini.

## Headline

- Most microstructure signals in the literature (L1 imbalance, micro-price skew, single-asset OFI,
  cash-futures lead-lag) do not survive a 100 ms to 1 s latency and the one-tick spread: they decay
  in seconds and belong to co-located HFT. With 100 ms-1 s latency the desk loses less than 1-2% of a
  5-30 minute signal, but nearly all of a sub-second one.
- The report agrees with our tests: mechanical one-minute price-only rules and fixed-horizon
  reversals show no gross edge in ZN, because order-flow price impact in Treasuries is mostly
  permanent (no short-horizon reversal; e.g. the "Reversals" working paper; Fleming, Mizrach and
  Nguyen 2018 on BrokerTec permanent impact).
- What may survive at 5-30 minutes: (1) depth-scaled, curve-wide trade-sign imbalance (institutional
  orders split over minutes); (2) cross-tenor lead-lag from liquid ZN/ZF into thinner ZB/UB; (3)
  conditional replenishment after a liquidity vacuum and Stage-2 post-macro flow; (4)
  regime-conditioned spillover from ES and SR3.
- The 2020-26 period is reported as better for 5-30 minute flow signals than 2010-19 (higher
  volatility, wider ranges), while costs per signal fell.

## Literature anchors (as cited by the report)

- Fleming and Remolona (1999): two-stage price adjustment after releases (instant jump, then minutes
  of order-flow-driven discovery).
- Menkveld, Sarkar and van der Wel (2012): about 24% of price discovery through customer order flow
  in the 15 minutes after a release.
- Cont, Kukanov and Stoikov (2014); Cont, Cucuringu and Zhang (2023): OFI and integrated multi-level
  OFI explain contemporaneous returns well; forecasting power is small and short.
- Brogaard, Hendershott and Riordan (2019): limit orders and cancellations carry about 30% of price
  discovery.
- Moallemi and Yuan (2016); Lalor and Swishchuk (2024/26): queue position in large-tick books is
  worth about the spread; most passive fills in ZN are adverse (calibrated non-adverse fill
  probability about 0.2).
- Pan et al. (2025), Indriawan, Jiao and Tse (2019): ES-ZN 5-minute lead-lag flips sign with the
  stock-bond correlation regime (2010-19 vs 2022+).
- Le Coz et al. (2024), FEDS 2018-065: cross-impact from liquid to thin tenors.

## The report's nine "testable" rules (all need data we do not hold)

| # | Rule | Data needed | Hold | Report's gross estimate | Events a year |
|---|---|---|---|---|---|
| 1 | Depth-scaled curve-wide trade-sign imbalance (ZT-UB aggressive DV01 flow over L1-L5 depth) | trades + mbp-10 | 5-20 min | 1.1-1.8 ticks | 600-900 |
| 2 | Belly-to-long-end lead-lag (ZN/ZF flow -> UB/ZB) | trades + mbp-10 | 5-15 min | 1.3-2.2 ticks | 450-700 |
| 3 | Post-depletion replenishment fade (liquidity vacuum, two-stage) | mbp-10 | minutes | not read in full | - |
| 4 | Stage-2 post-macro order-flow continuation (non-jump releases) | trades + mbp-10 | 10-30 min | 2.0-3.5 ticks | 120-200 |
| 5 | Passive-wall absorption / exhaustion | mbp-10 | minutes | - | - |
| 6 | Cancel-skew plus trade-skew breakout | mbp-10 | 5-15 min | 1.0-1.5 ticks | 500-800 |
| 7 | European / pre-US liquidity drift 02:00-08:15 ET | trades + mbp-10 | 15-30 min | 1.1-1.7 ticks | 300-500 |
| 8 | Regime-conditioned ES -> ZN spillover | ES mbp-1 | 5-20 min | 1.1-1.8 ticks | 350-550 |
| 9 | SR3 policy-path flow -> ZT/ZF continuation | SR3 mbp-1 | - | - | - |

Costs assumed by the report: aggressive entry plus passive exit about 0.7-0.9 ticks a round trip.
Its advice: start with rules 1, 2 and 3 on ZN, TN, ZF, UB with walk-forward splits 2014-19 vs
2022-26, then add ES and SR3 feeds for rules 8-9; charge conservative FIFO queue fills on passive
legs.

The report also lists what is HFT-owned and should not be attempted: standalone L1 queue imbalance
and micro-price crossing, single-asset OFI at seconds, iceberg front-running, mechanical
calendar-spread arbitrage, and unconditional mean reversion or naive passive market making.

## What it means for us

- It is consistent with 14 of 14 L0 cards failing on one-minute bars: the remaining candidate edges
  are in signed aggressor flow and depth, which our data lacks. We hold `bbo-1s` (top of book each
  second with last-trade side, covering only 9-16% of volume) for 2025-08..2026-11 only, and
  one-minute bars since 2010 (`docs/DATA.md`).
- Needed to test rules 1, 2, 4, 6, 7: Databento GLBX.MDP3 `trades` (or `tbbo`) and `mbp-10` for ZT, ZF,
  ZN, TN, ZB, UB, with history back to at least 2019 (DATA.md items 1-3); ES and SR3 `mbp-1` for
  rules 8-9. This is a purchase decision for the owner.
- The gross sizes (1-3 ticks a trade) are the report's estimates; past experience here (OFI-1) is
  that such estimates shrink sharply under honest fills.
