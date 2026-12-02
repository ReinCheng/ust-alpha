# Literature and Open-Source Tools

Citations are verified bibliographic references for lookup; check exact equations and market
conventions (e.g., current CME rulebook) before production use.

## 1. Duration, Immunization, and Non-Parallel Curve Risk

- **Macaulay, F. R. (1938)**, *Some Theoretical Problems Suggested by the Movements of Interest
  Rates, Bond Yields and Stock Prices in the United States since 1856*, NBER. Origin of Macaulay
  duration.
- **Redington, F. M. (1952)**, "Review of the Principles of Life-Office Valuations", *Journal of
  the Institute of Actuaries* 78(3): 286–340. Duration and convexity conditions for asset-liability
  immunization.
- **Fisher, L. and R. L. Weil (1971)**, "Coping with the Risk of Interest-Rate Fluctuations:
  Returns to Bondholders from Naive and Optimal Strategies", *Journal of Business* 44(4): 408–431.
  Formalization and empirical tests of bond portfolio immunization.
- **Litterman, R. and J. Scheinkman (1991)**, "Common Factors Affecting Bond Returns", *Journal of
  Fixed Income* 1(1): 54–61. Three-factor PCA decomposition (level, slope, curvature) and
  multi-factor bond hedging.
- **Ho, T. S. Y. (1992)**, "Key Rate Durations: Measures of Interest Rate Risks", *Journal of
  Fixed Income* 2(2): 29–44. Localized key-rate tent shifts, KRD additivity, and non-parallel
  hedging.
- **Reitano, R. R. (1992)**, "Non-Parallel Yield Curve Shifts and Immunization", *Journal of
  Portfolio Management* 18(3): 36–43. Partial durations/convexities and proof that high convexity
  can fail under non-parallel twists.

## 2. Treasury Futures, Basis, and Fixed-Income Textbooks

- **Burghardt, G. D. and T. M. Belton**, *The Treasury Bond Basis: An In-Depth Analysis for
  Hedgers, Speculators, and Arbitrageurs*, 3rd ed., McGraw-Hill (ISBN-13: 978-0071456104).
  Standard practitioner reference for CME 6% conversion factors, implied repo rate, net basis, CTD
  selection, and delivery/wild-card options.
- **Tuckman, B. and A. Serrat (2022)**, *Fixed Income Securities: Tools for Today's Markets*, 4th
  ed., Wiley (ISBN-13: 978-1119835554). Pricing, key-rate risk, repo financing, Treasury futures,
  swaps, and multi-factor hedging.
- **Martellini, L., P. Priaulet, and S. Priaulet (2003)**, *Fixed-Income Securities: Valuation,
  Risk Management and Portfolio Strategies*, Wiley. Curve modeling, immunization, relative-value
  flies, and credit/rate hedging.

## 3. Minimum-Variance, Dynamic Hedging, and Accounting Standards

- **Johnson, L. L. (1960)**, "The Theory of Hedging and Speculation in Commodity Futures",
  *Review of Economic Studies* 27(3): 139–151. Portfolio-choice formulation of futures hedging.
- **Ederington, L. H. (1979)**, "The Hedging Performance of the New Futures Markets", *Journal of
  Finance* 34(1): 157–170. Minimum-variance hedge ratio and variance-reduction measure $R^2$.
- **Kroner, K. F. and J. Sultan (1993)**, "Time-Varying Distributions and Dynamic Hedging with
  Foreign Currency Futures", *Journal of Financial and Quantitative Analysis* 28(4): 535–551.
  Time-varying covariance (VECM-GARCH) dynamic hedging outperforming static OLS out of sample.
- **Accounting standards**: US GAAP **ASC 815** (*Derivatives and Hedging*, quantitative 80%–125%
  dollar-offset / regression $R^2 \ge 0.80$ practice) and **IFRS 9** (*Financial Instruments*,
  principles-based economic relationship, credit-risk dominance, and hedge-ratio rebalancing).

## 4. Open-Source and Source-Available Tools

| Project | Repo / Ecosystem | Best Used For | Licensing & Caveats |
|---|---|---|---|
| **QuantLib** | `lballabio/QuantLib` (`QuantLib-Python`) | Exact holiday calendars, Act/Act ICMA day counts, multi-curve bootstrapping, callable/MBS OAS, bump-and-revalue KRDs | Open source (Modified BSD); verbose C++/SWIG boilerplate |
| **Rateslib** | `attack68/rateslib` (Python + Rust `rateslib-rs`) | Modern rates-desk curve sets, bond futures, IRS, native automatic-differentiation (AD) DV01 & cross-gamma | **Source-available / dual-licensed**: free for academic/home use; commercial use requires paid license |
| **OpenGamma Strata** | `OpenGamma/Strata` | Institutional JVM-based curve building, swap/bond/futures pricing, and bucketed PV01 risk | Open source (Apache-2.0); Java library |
| **Riskfolio-Lib** | `dcajasn/Riskfolio-Lib` | Convex portfolio & hedge optimization (CVaR, tracking error, constraints) on top of `cvxpy` | Open source (BSD-3-Clause); downstream portfolio construction |
| **skfolio** | `skfolio/skfolio` | `scikit-learn`-compatible portfolio risk estimation, shrinkage, and cross-validated optimization | Open source (BSD-3-Clause); downstream optimization |
| **statsmodels / arch** | Python ecosystem | HAC/Newey-West inference, VECM, and bivariate/multivariate GARCH/DCC dynamic hedge models | Open source; use when extending beyond EWMA/ridge |

This skill's `scripts/` implement the core deterministic calculations using only `numpy`, `pandas`,
and `scipy` so workflows run anywhere offline. Graduate to QuantLib or Rateslib when you need full
day-count calendars, exact exchange delivery calendars, or option-adjusted delivery modeling.
