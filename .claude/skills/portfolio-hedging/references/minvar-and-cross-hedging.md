# Minimum-Variance, Beta, and Cross-Hedging

When hedging an exposure without an exact deliverable or cash-flow match—such as corporate credit
hedged with Treasury futures, an off-the-run bond hedged with on-the-run notes, an equity sleeve
hedged with index futures, or a cross-currency/commodity exposure—analytical DV01 alone leaves
unhedged **basis risk**. Statistical hedging finds the ratio that minimizes hedged return variance.

## 1. Ederington (1979) Minimum-Variance Hedge Ratio

Building on Johnson (1960) and Stein (1961), Ederington (1979, *Journal of Finance*) formulated
the minimum-variance hedge ratio $h^*$ for hedged return $e_t = r_{S,t} - h \, r_{F,t}$:

$$h^* = \arg\min_h \operatorname{Var}(r_S - h r_F) = \frac{\operatorname{Cov}(r_S, r_F)}{\operatorname{Var}(r_F)}
= \rho_{SF} \frac{\sigma_S}{\sigma_F}$$

- **Sign convention**: $h^* > 0$ means **short** $h^*$ units of the hedge instrument per unit of
  long target exposure.
- **Theoretical variance reduction (in-sample)**:
  $$\text{VR} = 1 - \frac{\operatorname{Var}(e)}{\operatorname{Var}(r_S)} = \rho_{SF}^2 = R^2$$
- **Residual basis risk**: $\sigma_e = \sigma_S \sqrt{1 - R^2}$. Even at $\rho = 0.85$ ($R^2 = 0.72$),
  residual volatility is still $\sqrt{1 - 0.72} = 53\%$ of unhedged volatility! Volatility reduction
  ($1 - \sqrt{1 - R^2}$) is much smaller than variance reduction ($R^2$)—always report both.

## 2. Multivariate Cross-Hedging and Ridge Regularization

With $k$ candidate hedge instruments $\mathbf{r}_{F,t} \in \mathbb{R}^k$:

$$\mathbf{h}^* = \Sigma_{FF}^{-1} \Sigma_{FS}$$

**Collinearity trap**: When hedge instruments are highly correlated (e.g., `ZF`, `ZN`, and `ZB`,
or `SPY` and `IVV`), $\Sigma_{FF}$ is near-singular. Unregularized OLS overfits sample noise into
huge offsetting long/short hedge legs that explode out of sample and burn transaction costs.

**Fix — scale-invariant Ridge shrinkage**:

$$\mathbf{h}_{\text{ridge}} = \left(\Sigma_{FF} + \lambda \operatorname{diag}(\Sigma_{FF})\right)^{-1} \Sigma_{FS}$$

Validate $\lambda$ causally via walk-forward OOS variance reduction and check HAC (Newey-West)
standard errors on $\hat{\mathbf{h}}$ (`scripts/minvar_hedge.py`).

## 3. Equity and Multi-Asset Beta Hedging

To move a portfolio of market value $V_p$ from current market beta $\beta_p$ to target beta
$\beta_{\text{target}}$ (typically $0$ for market-neutral) using a futures contract of notional
value $V_{\text{fut}}$ and beta $\beta_{\text{fut}}$ (typically $\approx 1.0$):

$$N_{\text{contracts}} = \frac{(\beta_{\text{target}} - \beta_p) V_p}{\beta_{\text{fut}} V_{\text{fut}}}$$

Check whether the futures price tracks total return or price return (dividend-yield basis) and
remember that equity-bond correlations flip sign across inflation vs growth regimes—never assume a
static stock-bond hedge ratio.

## 4. Time-Varying Hedge Ratios (EWMA / Rolling vs GARCH)

Kroner and Sultan (1993, *JFQA*) showed that conditional covariances vary over time, especially
across volatility and credit-stress regimes. Practical causal estimators:

- **Rolling window OLS** (e.g., 60–120 trading days): simple, transparent, adapts after a lag.
- **EWMA covariance** (half-life 20–40 trading days): faster adaptation to volatility spikes without
  the window drop-off artifact of equal-weighted rolling windows.
- **Multivariate GARCH / DCC** (graduate to `arch` or `statsmodels` when testing parametric dynamics):
  often reduces variance marginally over EWMA, at the cost of higher parameter-estimation noise and
  turnover. Always compare **net of transaction costs** out of sample.

## 5. Mandatory Guardrails for Statistical Hedging

1. **Changes/returns only — never levels**: Regressing price level $S_t$ on $F_t$ yields spurious
   $R^2 > 0.99$ even for weakly linked series because both share a random-walk trend.
2. **Match estimation horizon to holding/rebalance horizon**: A hedge held for 5 days should be
   estimated on 5-day (or HAC-adjusted) changes, not 1-minute returns (which suffer from
   Epps/asynchronous-quote attenuation).
3. **Strict walk-forward OOS**: Estimate $\hat{\mathbf{h}}_{t-1}$ strictly on $\le t-1$, apply to
   period $t$, and charge transaction costs on $|\hat{\mathbf{h}}_{t-1} - \hat{\mathbf{h}}_{t-2}|$.
4. **Watch for flight-to-quality breakdown**: Credit bonds hedged with Treasuries often exhibit
   positive rate correlation in calm markets and **negative** correlation in risk-off crises
   (Treasury yields fall while credit spreads widen), causing the hedge to lose money on both legs.

Use `scripts/minvar_hedge.py` (`fit`, `walkforward`, `beta`) for all calculations above.
