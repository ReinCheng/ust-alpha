# G_method_tool: Methods, tools and data (not a trade by themselves) (53 verified ideas)


## alternative_data (1)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-074 | Nasdaq Data Link (Quandl) & Quiver Quantitative Alt-Data Feeds | D | speculative | daily conditioner | paid_other | ? | [Quiver-Quantitative/python-api](https://github.com/Quiver-Quantitative/python-api) |

## basis_repo (4)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GK-141 | Tradable basis uses the touch, not the mid | D | transfer | 5-60 | bloomberg | no | [国债期货 CTD 期现基差套利策略](https://docs.dolphindb.com/zh/tutorials/treasury_futures_ctd_basis_arbitrage.html) |
| GK-142 | Require the basis to clear more than the two-book width | D | transfer | 5-60 | bloomberg | no | [国债期货 CTD 期现基差套利策略](https://docs.dolphindb.com/zh/tutorials/treasury_futures_ctd_basis_arbitrage.html) |
| GK-143 | Basis improvement is not the P&L if DV01 is unmatched | D | transfer | daily conditioner | bloomberg | no | [国债期货 CTD 期现基差套利策略](https://docs.dolphindb.com/zh/tutorials/treasury_futures_ctd_basis_arbitrage.html) |
| GM-037 | Automatic-Differentiation Bond-Future Basis & Key-Rate Risk Engine (Rateslib) | D | direct | 5-60 | databento_buy | ? | [Rateslib: A Fixed Income Library for Python](https://github.com/attack68/rateslib) |

## cash_rv (1)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-175 | Open-Source Nelson-Siegel-Svensson Curve Fitter for Systematic CUSIP Yield Residuals | D | transfer | 3-15 days | free | yes | [nelson_siegel_svensson](https://github.com/luphord/nelson_siegel_svensson) |

## curve_rv (3)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-036 | DRIFT Duration-Neutral Mean-Reverting Treasury Futures Portfolio | D | direct | 15-60 | have_databento | ? | [TreasuryFutureTrading (DRIFT Model)](https://github.com/jerryxyx/TreasuryFutureTrading) |
| GM-038 | Numba Systematic Yield-Curve Long/Short Backtesting Suite | D | direct | 15-60 | have_databento | ? | [quant-research-backtester](https://github.com/hocine-chabane/quant-research-backtester) |
| GM-174 | Hagan-West Monotone-Convex Curve Calibration & Cross-Market Bund/UST Basis Engine | D | transfer | daily analytics / signal engine | bloomberg | no | [yield-curve-bootstrap](https://github.com/tancredeg/yield-curve-bootstrap) |

## event_macro (1)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-047 | FRED + ALFRED Vintage Point-in-Time Macro MCP Server | D | direct | daily conditioner | free | ? | [fred-mcp](https://github.com/mcpwright/fred-mcp) |

## microstructure (1)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| CX-062 | Burstiness of quote replenishment times | D | transfer | 5-15 | databento_buy | no | [High-Frequency Factor Construction Using Order and Trade Dat](https://github.com/YichuanAlex/high_frequency_order_trade_factors) |

## ml_method (24)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GK-117 | Do not fit Kyle lambda across the print | A | transfer | 5-30 | have_databento | yes | [RDP 2025-07: Back to the Futures: Liquidity in Australian Bo](https://www.rba.gov.au/publications/rdp/2025/2025-07/data-and-some-descriptive-statistics.html) |
| CX-050 | Cost-gated shrinkage across weak UST signals | B | transfer | 15-30 | have_databento | ? | [Intraday Market Return Predictability Culled from the Factor](https://public.econ.duke.edu/~boller/Papers/MS_2025.pdf) |
| GM-020 | WorldQuant 101 Formulaic Price-Volume Alphas Adapted to Rates Curve | B | transfer | 5-60 | have_databento | ? | [101 Formulaic Alphas](https://arxiv.org/abs/1601.00991) |
| GM-025 | AFML Triple-Barrier Labeling & Meta-Labeling (MlFinLab Pattern) | B | direct | 5-30 | have_databento | ? | [Advances in Financial Machine Learning](https://www.wiley.com/en-us/Advances+in+Financial+Machine+Learning-p-9781119482086) |
| GM-033 | catch22 Compact Canonical Time-Series Feature Set | B | transfer | 5-30 | have_databento | ? | [catch22: CAnonical Time-series CHaracteristics](https://github.com/DynamicsAndNeuralSystems/catch22) |
| GM-054 | Jane Street Autoencoder Denoising & Multi-Horizon Auxiliary Target MLP | B | direct | 5-60 | have_databento | ? | [Jane Street Market Prediction (Autoencoder + Multi-Target Pi](https://github.com/scaomath/kaggle-jane-street) |
| GM-058 | Two Sigma Regime-Weighted Linear + GBDT Ensembling & Missingness Signals | B | direct | 5-30 | have_databento | ? | [Two Sigma Financial Modeling Challenge](https://www.kaggle.com/c/two-sigma-financial-modeling) |
| GM-059 | Ubiquant Pearson-Correlation (IC) Loss & Row-Wise Cross-Feature Moments | B | direct | 5-30 | have_databento | ? | [Ubiquant Market Prediction](https://www.kaggle.com/competitions/ubiquant-market-prediction) |
| CX-055 | Masked reconstruction of intraday Treasury tape | C | transfer | 15 | have_databento | yes | [债市量化系列之九：国债期货L1高频数据如何引入择时模型](https://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/lastest/rptid/847811756577/index.phtml) |
| CX-058 | Prediction averaging across sparse basis models | C | transfer | 30 | paid_other | no | [固收量化套利策略系列之三：基差预测框架以及期现套利策略构建](https://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/11/rptid/773667836913/index.phtml) |
| GM-021 | Microsoft Qlib Alpha158 / Alpha360 Feature Factory | C | transfer | 5-30 | have_databento | ? | [Qlib: An AI-oriented Quantitative Investment Platform](https://raw.githubusercontent.com/microsoft/qlib/main/examples/benchmarks/README.md) |
| GM-026 | Fixed-Width Window Fractional Differentiation (FFD) | C | direct | 5-60 | have_databento | ? | [Fracdiff: Super-fast Fractional Differentiation](https://github.com/fracdiff/fracdiff) |
| GM-032 | tsfresh Scalable Hypothesis-Tested Time-Series Feature Screening | C | transfer | 5-30 | have_databento | ? | [Time Series FeatuRe Extraction on basis of Scalable Hypothes](https://github.com/blue-yonder/tsfresh) |
| GM-045 | Microsoft RD-Agent(Q) Autonomous Factor-Mining & Hypothesis-Feedback Loop | C | transfer | 5-30 | free | ? | [RD-Agent](https://github.com/microsoft/RD-Agent) |
| GM-046 | TradingAgents Multi-Agent Bull/Bear Research & Risk Debate Pattern | C | speculative | daily conditioner | free | ? | [TradingAgents: Multi-Agents LLM Financial Trading Framework](https://github.com/TauricResearch/TradingAgents) |
| GM-055 | Jane Street 2025 Real-Time Online Learning & Lagged Responder Adaptation | C | direct | 5-30 | have_databento | ? | [Jane Street Real-Time Market Data Forecasting](https://www.kaggle.com/competitions/jane-street-real-time-market-data-forecasting) |
| GM-260 | HJM No-Arbitrage Neural State-Space Filter (LSTM + Kalman + AER) for 1-5d Yield Forecasting | C | transfer | 1-5 days | have_databento | yes | [Arbitrage-Free Bond and Yield Curve Forecasting with Neural ](https://arxiv.org/abs/2511.17892) |
| GM-278 | Distributionally Robust ML + Factor-Augmented Dynamic Nelson-Siegel Yield Curve Forecasting | C | transfer | 1-10 days | free | yes | [forecasting_the_US_treasury_yield_curve (Liu & Cheng 2026 im](https://github.com/chirindaopensource/forecasting_the_US_treasury_yield_curve) |
| CX-060 | Penalize tail-driven factor selection | D | speculative | 5-30 | have_databento | yes | [一种基于订单簿的国债期货日内实时交易方法](https://patents.google.com/patent/CN119295216A/zh) |
| CX-061 | Match signal memory to its forecast horizon | D | speculative | 5-30 | have_databento | yes | [一种基于订单簿的国债期货日内实时交易方法](https://patents.google.com/patent/CN119295216A/zh) |
| GM-023 | pandas-ta Extended Intraday Volatility & Volume Feature Library | D | speculative | 5-30 | have_databento | ? | [pandas-ta-classic](https://pypi.org/project/pandas-ta-classic/) |
| GM-039 | ML4T 61-Skill Quant Discipline Library for AI Coding Agents | D | direct | any | free | ? | [ML4T Agent Skills](https://github.com/ml4t/skills) |
| GM-041 | HyperFrequency Algorithmic Trading & Backtesting Agent Skills | D | speculative | any | free | ? | [HyperFrequency Skills](https://github.com/HyperFrequency/skills) |
| GM-060 | Numerai Feature Neutralization & Era Boosting for Regime Robustness | D | speculative | 5-30 | have_databento | ? | [numerai-tools](https://github.com/numerai/numerai-tools) |

## order_flow (1)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-007 | Cumulative Volume Delta (CVD) Price-Flow Divergence | D | speculative | 5-15 | have_databento | ? | [Cumulative-Volume-Delta](https://github.com/EarnForex/Cumulative-Volume-Delta) |

## other (8)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| CL-012 | Equity trading-skills pack (economic calendar, backtest-expert) | D | speculative | n/a | free | ? | [tradermonty/claude-trading-skills](https://github.com/tradermonty/claude-trading-skills) |
| GM-040 | Claude Trading Skills Multi-Workflow Collection (agiprolabs) | D | speculative | any | free | ? | [Claude Trading Skills](https://github.com/agiprolabs/claude-trading-skills) |
| GM-043 | LumiBot Multi-Asset & Futures Agent Skills | D | transfer | any | free | ? | [lumibot-trading-skills](https://github.com/Lumiwealth/lumibot-trading-skills) |
| GM-044 | LLMQuant & TraderMonty Finance Agent Skill Packs | D | speculative | any | free | ? | [LLMQuant Agent Skills](https://github.com/LLMQuant/skills) |
| GM-048 | Databento MCP Server & Claude Code Skills | D | direct | any | have_databento | ? | [DataBento MCP Server & Skills](https://github.com/Nice-Wolf-Studio/databento-mcp-server) |
| GM-049 | Alpha Vantage Official MCP Server (Macro & Cross-Asset) | D | transfer | daily conditioner | free | ? | [Alpha Vantage MCP Server](https://github.com/alphavantage/alpha_vantage_mcp) |
| GM-050 | QuantConnect Official Remote MCP Server | D | transfer | any | paid_other | ? | [QuantConnect Remote MCP Server](https://github.com/QuantConnect/mcp-server) |
| GM-051 | Polygon.io, Financial Datasets & Open-Market-Data Multi-Provider MCP Servers | D | transfer | daily conditioner | free | ? | [open-market-data](https://github.com/anotb/open-market-data) |

## risk_execution (4)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-034 | hftbacktest Queue-Position-Aware Order Book Imbalance Execution | C | direct | 1-15 | have_databento | ? | [hftbacktest: High-Frequency Trading and Market Making Backte](https://github.com/nkaz001/hftbacktest) |
| GM-024 | VectorBT High-Throughput Parameter-Sensitivity & Walk-Forward Sweep Engine | D | direct | 5-30 | have_databento | ? | [vectorbt](https://github.com/polakowo/vectorbt) |
| GM-035 | NautilusTrader Event-Driven L2 Imbalance & Multi-Venue Architecture | D | direct | 1-15 | have_databento | ? | [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) |
| GM-042 | PIT-Safe & Lookahead-Auditing Quant Strategy Skill | D | direct | any | free | ? | [claude-code-quant-strategy](https://github.com/linhuanheng/claude-code-quant-strategy) |

## stir_policy (1)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| GM-277 | Open-Source ZQ FedWatch Probability Engine (pyfedwatch) for Real-Time FOMC Repricing | D | direct | 5-45 | databento_buy | no | [pyfedwatch: A Python Implementation of the CME FedWatch Tool](https://github.com/ARahimiQuant/pyfedwatch) |

## technical_indicator (4)

| id | idea | grade | rel | horizon | data | test now | source |
|---|---|---|---|---|---|---|---|
| CL-011 | Claude trading-skills pack (indicators, walk-forward, backtest) | D | speculative | 5-30 | have_databento | ? | [agiprolabs/claude-trading-skills](https://github.com/agiprolabs/claude-trading-skills) |
| GM-002 | Event-Anchored VWAP (AVWAP) Deviation | D | speculative | 5-30 | have_databento | ? | [EarnForex/Anchored-VWAP](https://github.com/EarnForex/Anchored-VWAP) |
| GM-022 | TA-Lib Canonical C-Accelerated Technical Feature Set | D | transfer | 5-30 | have_databento | ? | [ta-lib-python](https://github.com/TA-Lib/ta-lib-python) |
| GM-130 | Range Sentiment Profile (Equidistant Price-Row Open-to-Close Variation Accumulation) | E | transfer | 10-30 | have_databento | yes | [Range Sentiment Profile [LuxAlgo]](https://www.tradingview.com/script/5UuBjDYO-Range-Sentiment-Profile-LuxAlgo/) |
