# Backtest specification

| Decision | Assumption and evidence |
| --- | --- |
| Instrument, venue, session calendar, contract or security identifier | |
| Raw price units, tick, lot, contract multiplier, book and quote currencies | |
| Signal input and latest availability, decision clock and latency | |
| Order release, fill model, time-in-force and exit window | |
| Initial NAV, rebalance schedule, target units and sizing data availability | |
| Fill eligibility, VWAP participation, limit miss and seed | |
| Fees, spread, slippage and impact inputs, plus stress assumptions | |
| Rolls or actions, accrued, coupon/dividend, FX and funding | |
| Retrain clock, label readiness, gap and features fit within each fold | |
| NAV sampling, turnover denominator and final open inventory policy | |
| Hand-worked checks with expected quantities, costs and NAV | |

## Results to preserve

Save the simulation inputs or their provenance, configuration, order log, ledger, reconciliation,
metrics and forecast log where applicable. Record assumptions that materially change the result and
the difference under the predeclared stress case.
