# Literature and tools

## Execution research

- Almgren and Chriss distinguish temporary and permanent impact and balance trading costs with
  the price risk of working an order over time. The bundled adverse price scenario is a simple
  sensitivity calculation. [Optimal Execution of Portfolio Transactions](https://www.risk.net/journal-risk/2161150/optimal-execution-portfolio-transactions)
- Tóth and coauthors study concave price impact of large orders. A square-root sensitivity needs
  venue, order size and volume-window calibration before use on a particular instrument.
  [Anomalous Price Impact and the Critical Nature of Liquidity in Financial Markets](https://arxiv.org/abs/1105.1694)
- Lo, MacKinlay and Zhang fit limit-order execution times using actual orders and compare them
  with executions inferred from market data. Lo separately develops Sharpe scaling under serial
  dependence. [Author publication page with both papers](https://alo.mit.edu/publications/page/18/)

## Industry conventions

- CME describes daily cash variation, the delivery-based conversion from cash bond risk to
  futures risk, and the migration of activity around a Treasury futures roll. Use the relevant
  dated contract specifications and settlement rules when auditing money.
  [Mark-to-market](https://www.cmegroup.com/education/courses/introduction-to-futures/mark-to-market), [Treasury analytics](https://www.cmegroup.com/tools-information/quikstrike/quikstrike-treasury-analytics-user-guide.html), [Pace of the Roll](https://www.cmegroup.com/trading/paceoftheroll/user-guide.html)
- TreasuryDirect gives pricing and cash-flow conventions for marketable securities. BIS defines
  spot exchange as a two-currency transaction with spot settlement.
  [Treasury pricing](https://treasurydirect.gov/marketable-securities/understanding-pricing/), [BIS Spot](https://data.bis.org/help/glossary?item=Spot)

## Open-source implementations

- Backtrader shows how next-open market orders and simulated bar-based limits differ. LEAN
  documents data availability at bar end and stale-data restrictions in its equity fill model.
  [Backtrader execution](https://www.backtrader.com/blog/posts/2015-08-08-order-creation-execution/order-creation-execution/), [LEAN clock](https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/time-modeling/periods), [LEAN fills](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/supported-models/equity-model)
- VectorBT supports orders specified as arrays and callbacks that depend on evolving state. Its
  shared-cash case exposes the importance of execution sequence across symbols.
  [VectorBT portfolio API](https://vectorbt.dev/api/portfolio/base/)
- scikit-learn exposes a row-count gap for a chronological split. Financial labels also need an
  explicit availability cutoff when their observation windows or release delays vary.
  [TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)
