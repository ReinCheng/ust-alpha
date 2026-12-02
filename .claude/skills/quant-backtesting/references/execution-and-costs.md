# Execution, rebalancing and costs

## Fill model assumptions

| Model | Execution reference | Evidence and sensitivity |
| --- | --- | --- |
| `next-bar` | First eligible open, with full size assumed | Check spread and available size near the real opening time. An observed opening print alone does not establish liquidity for the strategy's size |
| `vwap` | Eligible bar's volume-weighted trade price, with full size capped by a fraction of bar volume | Model a schedule committed before the bar. Realized volume controls the simulated fill and is unknown when sizing the order. Stress the participation cap and compare against arrival price |
| `limit` | Buy if `low_px < limit_px` or sell if `high_px > limit_px`, subject to the miss draw, at the limit | A touch, trade-through and actual queue execution are distinct events. Use a seeded conditional miss rate, report its calibration, and stress fill probability and adverse selection |

With `limit`, the engine draws one uniform value per eligible trade-through with nonzero requested
size and models a full fill or a miss. An opening price beyond the limit is still priced at the
limit without price improvement. Fee cash applies to filled size. Use quote and trade sequence,
queue and participation models for production-grade passive fill estimates. An OHLC bar rarely
reveals the order of two triggers in that bar. [Lo, MacKinlay and Zhang](https://alo.mit.edu/publications/page/18/), [LEAN equity fill model](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/supported-models/equity-model)

## Fill-level cost bridge

```text
q = target units - current filled units
aggressive_cost_pbps = half_spread_pbps + slippage_pbps
                     + impact_pbps * sqrt(abs(q) / impact_liquidity_units)
fill_px = reference_px + sign(q) * abs(reference_px) * aggressive_cost_pbps / 10000
money assessed = abs(q) * abs(fill_px + fill accrual) * multiplier
fee_quote = abs(q) * fee_quote_per_unit + money assessed * fee_pbps / 10000
```

`pbps` in these equations means basis points of price or notional. Use costs incremental to the
reference. If the input is already an executable ask or bid, include only residual slippage and
impact beyond that quote. For a VWAP benchmark, calibrate the extra price penalty to the actual
implementation and participation. Leave default zero costs for hand arithmetic and give each real
run its own calibrated and stressed coefficients. The square-root term is a scenario, with its
liquidity window and impact scale supplied by the caller. Estimate from venue and order-size data.
[Almgren and Chriss](https://www.risk.net/journal-risk/2161150/optimal-execution-portfolio-transactions), [Tóth et al.](https://arxiv.org/abs/1105.1694)

Use identical eligible decisions when comparing fill models. Show submitted and attempted orders,
no-bar and deadline expiries, fill fraction conditional on an attempt, and realized trade size.
The CLI counts an attempt when the bar is eligible and the requested change is nonzero. Its
`fill_rate` divides fills by those attempts, including trade-through and volume failures.
Measure adverse markout after recognition and lost opportunities from unfilled trades separately
from actual fees. Portfolio exposure and net P&L should follow the realized position path.

## Rebalance and turnover

Pick a decision cadence and record the quantities already held. Translate weights into units with
as-of NAV, base price and lot size. A reversal from +2 to −3 needs a sale of 5 units. Recompute
turnover from executed absolute notional, counting both entry and exit, and disclose the measure
for leveraged rates positions. Include inactive rebalance dates in periodic NAV returns. At the
portfolio level, declare shared cash, order sequence, financing, capital allocation, legging and
partial-fill rules before aggregating sleeves. [VectorBT portfolio API](https://vectorbt.dev/api/portfolio/base/)
