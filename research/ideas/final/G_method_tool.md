# G_method_tool: Methods, tools and data (not a trade by themselves)

17 ranked ideas (53 verified entries incl. duplicates), 17 rejected by peers. Scoring rule: `scripts/build_final_list.py`.


## Tier 1 (2)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GK-117 | Do not fit Kyle lambda across the print | 1/1/0 | 0.78 | A | 5-30 | yes | have_databento |  | GM-028, GM-029 |
| 2 | CX-050 | Cost-gated shrinkage across weak UST signals | 1/1/0 | 0.71 | B | 15-30 | ? | have_databento |  |  |

## Tier 2 (3)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GM-058 | Two Sigma Regime-Weighted Linear + GBDT Ensembling & Missingness Signals | 1/1/1 | 0.64 | B | 5-30 | ? | have_databento |  |  |
| 2 | CX-060 | Penalize tail-driven factor selection | 1/1/0 | 0.51 | D | 5-30 | yes | have_databento |  |  |
| 3 | CX-058 | Prediction averaging across sparse basis models | 0/2/0 | 0.50 | C | 30 | no | paid_other |  |  |

## Tier 3 (12)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GM-025 | AFML Triple-Barrier Labeling & Meta-Labeling (MlFinLab Pattern) | 0/1/1 | 0.49 | B | 5-30 | ? | have_databento |  |  |
| 2 | GM-054 | Jane Street Autoencoder Denoising & Multi-Horizon Auxiliary Target MLP | 0/1/1 | 0.49 | B | 5-60 | ? | have_databento |  |  |
| 3 | GM-026 | Fixed-Width Window Fractional Differentiation (FFD) | 0/1/1 | 0.42 | C | 5-60 | ? | have_databento |  |  |
| 4 | GM-055 | Jane Street 2025 Real-Time Online Learning & Lagged Responder Adaptation | 0/1/1 | 0.42 | C | 5-30 | ? | have_databento |  |  |
| 5 | GM-033 | catch22 Compact Canonical Time-Series Feature Set | 0/1/1 | 0.41 | B | 5-30 | ? | have_databento |  | GM-032 |
| 6 | GM-024 | VectorBT High-Throughput Parameter-Sensitivity & Walk-Forward Sweep Engine | 0/1/1 | 0.36 | D | 5-30 | ? | have_databento |  |  |
| 7 | GM-036 | DRIFT Duration-Neutral Mean-Reverting Treasury Futures Portfolio | 0/1/1 | 0.36 | D | 15-60 | ? | have_databento |  | GM-173 |
| 8 | GM-047 | FRED + ALFRED Vintage Point-in-Time Macro MCP Server | 0/1/1 | 0.36 | D | daily conditioner | ? | free |  |  |
| 9 | GM-021 | Microsoft Qlib Alpha158 / Alpha360 Feature Factory | 0/1/1 | 0.35 | C | 5-30 | ? | have_databento |  | GM-020 |
| 10 | CX-062 | Burstiness of quote replenishment times | 0/1/1 | 0.29 | D | 5-15 | no | databento_buy |  |  |
| 11 | GM-174 | Hagan-West Monotone-Convex Curve Calibration & Cross-Market Bund/UST Basis Engine | 0/1/1 | 0.29 | D | daily analytics / signal engine | no | bloomberg |  | CX-150 |
| 12 | CX-061 | Match signal memory to its forecast horizon | 0/1/1 | 0.21 | D | 5-30 | yes | have_databento |  |  |

## Rejected by peers (17)

| id | idea | why |
|---|---|---|
| GM-059 | Ubiquant Pearson-Correlation (IC) Loss & Row-Wise Cross-Feature Moments | codex: Batch IC rewards rankings without regard to trade costs or correlated exposure across tenors. \|\| grok: Training on a batch Pearson IC optimizes a rank correlation and ignores costs, capacity and the sign of the P&L. |
| GM-038 | Numba Systematic Yield-Curve Long/Short Backtesting Suite | codex: A faster engine supplies no predictive feature and duplicates the desk's existing research harness. \|\| grok: A Numba backtester is a software stack, not a signal. |
| GM-039 | ML4T 61-Skill Quant Discipline Library for AI Coding Agents | codex: Agent instructions supply no observable market variable or falsifiable return forecast. \|\| grok: A coding-skill checklist for causal joins is process, not a market idea. |
| GM-042 | PIT-Safe & Lookahead-Auditing Quant Strategy Skill | codex: Point-in-time auditing is mandatory research practice without any standalone forecast. \|\| grok: A lookahead checklist is process, not a forecast. |
| GM-048 | Databento MCP Server & Claude Code Skills | codex: Symbol, date and schema lookup are implementation support without a return forecast. \|\| grok: Symbol-mapping hygiene is ops, not a book. |
| CX-055 | Masked reconstruction of intraday Treasury tape | agy: Masked-reconstruction deep encoder on 30-minute bars is heavily overparameterized for noisy 15m Treasury returns and prone to regime overfitting. \|\| grok: A masked autoencoder of minute bars will fit the clock and the session shape. There is no mechanism. |
| GM-045 | Microsoft RD-Agent(Q) Autonomous Factor-Mining & Hypothesis-Feedback Loop | codex: Repeated agent feedback expands the hypothesis search faster than the holdout can support. \|\| grok: An autonomous hypothesis-to-backtest agent loop will overfit unless the existing causal and trials gates are the product. The loop itself is not an idea. |
| GM-260 | HJM No-Arbitrage Neural State-Space Filter (LSTM + Kalman + AER) for 1-5d Yield Forecasting | codex: A nonlinear state-space build is too large for the available slow sample and lacks an identified edge. \|\| grok: An HJM-LSTM-Kalman forecast of the 1-day and 5-day curve will fit carry in sample. No-arbitrage neural curve models have not earned a book. |
| GM-022 | TA-Lib Canonical C-Accelerated Technical Feature Set | codex: Indicator plumbing creates no novel economic hypothesis. Broad unconstrained screening raises false discovery. \|\| grok: A TA-Lib dump is a feature kitchen sink. |
| GM-043 | LumiBot Multi-Asset & Futures Agent Skills | codex: Reusing roll scaffolding changes the workflow, with no testable alpha contribution. \|\| grok: Roll scaffolding is engineering, not alpha. |
| GM-049 | Alpha Vantage Official MCP Server (Macro & Cross-Asset) | codex: Daily API inputs cannot timestamp the proposed intraday cross-asset signals. \|\| grok: Daily equity APIs are the wrong clock and the wrong cleanliness for UST backs. |
| GM-050 | QuantConnect Official Remote MCP Server | codex: A second backtest platform supplies no new hypothesis and risks inconsistent marks. \|\| grok: A remote backtest server is not a signal. |
| GM-046 | TradingAgents Multi-Agent Bull/Bear Research & Risk Debate Pattern | codex: Bull/bear narratives lack a timestamped, reproducible measure of incremental returns. \|\| grok: A bull-versus-bear language-model debate has no timestamped input and cannot condition a book. |
| CL-012 | Equity trading-skills pack (economic calendar, backtest-expert) | agy: Generic equity tooling/skills pack; not a rates alpha idea or validated UST methodology. \|\| codex: Calendar cross-checks help research hygiene but supply no independent predictor. \|\| grok: A calendar skill and a checklist are not a position. |
| GM-002 | Event-Anchored VWAP (AVWAP) Deviation | codex: Distance from a chosen event VWAP has no stable directional sign or mechanism after release costs. \|\| grok: Anchored VWAP is a retail benchmark, not a Treasury mechanism. |
| GM-007 | Cumulative Volume Delta (CVD) Price-Flow Divergence | codex: Partial aggressor coverage can create false CVD divergence, and simple imbalance is the stronger baseline. \|\| grok: CVD divergence is a retail price-flow overlay with no forced Treasury trader and no cost budget. |
| GM-074 | Nasdaq Data Link (Quandl) & Quiver Quantitative Alt-Data Feeds | codex: Disclosure lags are much longer than the putative transmission to intraday Treasury risk. \|\| grok: Congressional and contract-award feeds print weeks after the fact and have no Treasury-flow mechanism. |
