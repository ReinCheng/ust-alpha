# Transaction costs, capacity and execution realism

## Contents
1. Components of cost
2. Models
3. Breakeven cost and the cost gate
4. Capacity
5. Execution realism traps
6. Private cost models

## 1. Components

One-way cost per unit traded = half spread + fees (exchange, clearing, broker, platform) + market
impact + delay/slippage. Round trip = two one-way costs. Holding costs (financing, borrow,
carry/roll) are separate and accrue with time held.

## 2. Models

- **Linear (fixed bps)**: cost = c × turnover. Use the instrument's typical half spread plus fees
  at the time of day the signal trades. Simple, fine for small size.
- **Square-root impact**: cost per unit ≈ Y σ sqrt(Q / V), with σ the daily volatility, Q the order
  size, V the daily volume, Y of order 1 (Almgren, Thum, Hauptmann and Li 2005; Tóth et al. 2011;
  Frazzini, Israel and Moskowitz 2018 estimate costs from a large set of real institutional
  trades). Total impact cost grows with Q^1.5, so it dominates at size. `apply_costs(...,
  impact_coef)` adds impact_coef × turnover^1.5.
- **Realised cost from the desk's own fills**, when available, beats any model. Fit it by
  instrument and size bucket; note the size range it was fitted on.
- **Stress cost**: always report a harsher cost beside the decision cost (e.g. a full spread
  crossing every time), because fill assumptions are the weakest part of most backtests.

## 3. Breakeven cost

breakeven (bps, one-way) = mean gross return per rebalance / mean turnover per rebalance × 10⁴.
It is the cost at which the strategy earns zero. **Gate: breakeven ≥ 2 × the assumed cost.** A
strategy that only works at today's best-case cost will not survive a wider spread, a slower fill
or more size. Novy-Marx and Velikov (2016) show most high-turnover anomalies do not survive
realistic costs; low-turnover ones mostly do.

## 4. Capacity

Capacity is the size at which marginal impact eats the edge. With square-root impact, net P&L as
a function of size Q is roughly g Q − k Q^1.5, maximised at Q* = (2g / 3k)² and zero at
(g/k)². Report capacity at the time of day the trade happens (depth after scheduled news is a
fraction of normal) and never beyond the range the cost model was fitted on.

## 5. Execution realism traps

- Entering at the price of the bar that produced the signal (the signal used that bar's close):
  enter at the next bar or later.
- Exiting with the bar that STARTS at the deadline: use the last bar that starts strictly before.
- Passive (limit) fills are adversely selected: in liquid futures most passive fills are followed
  by an adverse move, and fills are more likely exactly when the signal is wrong. A backtest that
  assumes passive fills at mid with no miss rate is optimistic; model a miss rate and an adverse
  markout, or keep the stress cost.
- Event times (macro releases, auctions, central-bank decisions, open/close auctions): spreads
  widen and depth falls; a normal-time cost is a floor there.
- Costs must be converted at each trade's own price, tick size and fee schedule in force on that
  date, not one reference value for all years.
- Turnover from signal noise: smooth or band the position (trade only when the target moves by
  more than a threshold) and compare net, not gross, results.

## 6. Private cost models

When the realised cost model is confidential, results that let a reader solve for it must stay
private: the same rule's P&L at several sizes, a P&L-maximising size, size caps or the fitted size
range. Publish results at one pre-declared decision size only (gross and net at that size is a
disclosure decision for the owner). Keep private views in a git-ignored folder and add a pre-commit
check for size-by-size tables.
