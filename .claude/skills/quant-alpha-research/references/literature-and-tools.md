# Literature and open-source tools

Citations are given so they can be looked up; check the exact page or equation before quoting.

## Contents
1. Research protocol and false discoveries
2. Sharpe inference and overfitting
3. Cross-validation for financial data
4. Predictability, replication and decay
5. Costs and impact
6. Factor and signal construction
7. Open-source projects (what to reuse, when)

## 1. Research protocol and false discoveries
- Arnott, Harvey and Markowitz (2019), "A Backtesting Protocol in the Era of Machine Learning",
  Journal of Financial Data Science 1(1): 64-74. Checklist: motivation, multiple testing, data
  integrity, cross-validation, model dynamics, complexity, research culture.
- Harvey, Liu and Zhu (2016), "... and the Cross-Section of Expected Returns", Review of Financial
  Studies 29(1): 5-68. t > 3 for new factors.
- Harvey and Liu (2015), "Backtesting", Journal of Portfolio Management 42(1). Sharpe haircuts.
- White (2000), "A Reality Check for Data Snooping", Econometrica 68(5). Hansen (2005), "A Test for
  Superior Predictive Ability", Journal of Business and Economic Statistics 23(4). Romano and Wolf
  (2005), "Stepwise Multiple Testing as Formalized Data Snooping", Econometrica 73(4).
- Holm (1979); Benjamini and Hochberg (1995); Benjamini and Yekutieli (2001).

## 2. Sharpe inference and overfitting
- Lo (2002), "The Statistics of Sharpe Ratios", Financial Analysts Journal 58(4).
- Bailey and López de Prado (2012), "The Sharpe Ratio Efficient Frontier", Journal of Risk 15(2):
  PSR and minimum track record length.
- Bailey and López de Prado (2014), "The Deflated Sharpe Ratio", Journal of Portfolio Management
  40(5).
- Bailey, Borwein, López de Prado and Zhu (2017), "The Probability of Backtest Overfitting",
  Journal of Computational Finance 20(4) (SSRN 2326253): CSCV and PBO.
- Bailey, Borwein, López de Prado and Zhu (2014), "Pseudo-Mathematics and Financial Charlatanism",
  Notices of the AMS 61(5): minimum backtest length.

## 3. Cross-validation for financial data
- López de Prado (2018), Advances in Financial Machine Learning (Wiley): purged k-fold with
  embargo, combinatorial purged CV, triple-barrier labels, meta-labelling, feature importance.
- Newey and West (1987), Econometrica 55(3); Andrews (1991) for bandwidth choice.
- Politis and Romano (1994), "The Stationary Bootstrap", JASA 89(428).

## 4. Predictability, replication and decay
- Welch and Goyal (2008), RFS 21(4): equity premium predictors fail out of sample. Campbell and
  Thompson (2008), RFS 21(4): out-of-sample R².
- McLean and Pontiff (2016), "Does Academic Research Destroy Stock Return Predictability?",
  Journal of Finance 71(1): returns about 32% lower after publication.
- Hou, Xue and Zhang (2020), "Replicating Anomalies", RFS 33(5).
- Chen and Zimmermann (2022), "Open Source Cross-Sectional Asset Pricing", Critical Finance Review:
  open replication code and data for hundreds of predictors.
- Jensen, Kelly and Pedersen (2023), "Is There a Replication Crisis in Finance?", Journal of
  Finance 78(5).

## 5. Costs and impact
- Almgren, Thum, Hauptmann and Li (2005), "Direct Estimation of Equity Market Impact", Risk.
- Tóth et al. (2011), "Anomalous Price Impact and the Critical Nature of Liquidity in Financial
  Markets", Physical Review X 1: square-root law.
- Frazzini, Israel and Moskowitz (2018), "Trading Costs", working paper (SSRN): costs from real
  institutional trades.
- Novy-Marx and Velikov (2016), "A Taxonomy of Anomalies and Their Trading Costs", RFS 29(1).
- Cont, Kukanov and Stoikov (2014), "The Price Impact of Order Book Events", Journal of Financial
  Econometrics 12(1): order-flow imbalance (contemporaneous impact).

## 6. Factor and signal construction
- Grinold (1989), "The Fundamental Law of Active Management", JPM 15(3); Grinold and Kahn (2000),
  Active Portfolio Management.
- Kakushadze (2016), "101 Formulaic Alphas", Wilmott: short-horizon price-volume formulas.
- Gu, Kelly and Xiu (2020), "Empirical Asset Pricing via Machine Learning", RFS 33(5).

## 7. Open-source projects

| project | use it for | note |
|---|---|---|
| alphalens-reloaded (stefan-jansen, Apache-2.0) | cross-sectional factor tear sheets: IC, quantile returns, turnover | equity-style panels; daily; no costs or multiple-testing |
| pyfolio-reloaded / empyrical-reloaded | performance tear sheets, risk metrics | report layer only |
| Microsoft Qlib | end-to-end ML factor research, data handlers, model zoo, backtest | heavy; equity-centric; good for ML pipelines |
| vectorbt | fast vectorised parameter sweeps | sweeps make trial counting essential |
| zipline-reloaded, backtrader | event-driven backtests with order simulation | slower; good for execution logic |
| statsmodels | HAC/Newey-West regressions, tests | inference layer |
| arch (K. Sheppard) | bootstrap (stationary, circular), SPA / Reality Check, Romano-Wolf step-down | use for formal data-snooping tests |
| skfolio, Riskfolio-Lib, cvxpy | portfolio construction and risk | after signal research |
| mlfinlab (Hudson and Thames) | López de Prado methods | check its current licence before use |

`scripts/qar.py` covers the deterministic core with numpy, pandas and scipy only, so a study runs
anywhere; reach for the projects above when you need their breadth (tear sheets, ML pipelines,
formal SPA tests). When you use one, still apply this skill's gates: none of them counts your trials
or guards your holdout.
