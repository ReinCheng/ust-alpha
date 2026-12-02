# Statistics for signal research

Formulas behind `scripts/qar.py`, what each number means, and the thresholds the gates use.

## Contents
1. Predictive strength: IC, ICIR, predictive regression
2. Standard errors with serial dependence (Newey-West)
3. Sharpe ratio inference: PSR, DSR, MinTRL
4. Multiple testing: FWER, FDR, haircuts, t > 3
5. Overfitting of the selection process: PBO by CSCV
6. Resampling: block bootstrap, permutation tests
7. Reading the numbers

## 1. Predictive strength

- **IC (information coefficient)**: per period, the cross-sectional correlation between the signal
  at t and the forward return over (t + latency, t + latency + h]. Use Spearman (rank) by default:
  it is robust to outliers and to the signal's scale. Report the mean, the standard deviation,
  **ICIR = mean / sd** (per period) and the Newey-West t of the IC series. Typical equity factor
  ICs are 0.01-0.05; an IC above 0.1 on daily data is a bug until proven otherwise.
- **Fundamental law** (Grinold 1989): IR ≈ IC × sqrt(breadth). Breadth is the number of
  independent bets a year, not the number of trades; correlated assets and overlapping horizons
  reduce it.
- **Time-series signals**: regress fwd_ret on the signal (with intercept); report β and its
  Newey-West t. Out-of-sample, compare against the historical-mean forecast with the
  Campbell-Thompson R²_OS = 1 − Σ(r − r̂)² / Σ(r − r̄_train)² (Welch and Goyal 2008 show most
  predictors fail this).
- **Quantile spread**: mean forward return per signal quantile and the top-minus-bottom spread.
  Monotonicity (rank correlation of quantile index with its mean return) separates a real
  gradient from one lucky tail.

## 2. Serial dependence

Overlapping returns (h-period returns sampled every period) and persistent signals make naive
t-statistics far too large. Use the Newey-West (1987) long-run variance with the Bartlett kernel
and lags ≥ h − 1 (we take the larger of h − 1 and the Andrews rule floor(4 (n/100)^(2/9))). Better
still, sample the strategy every h periods so returns do not overlap (the pipeline does).

## 3. Sharpe ratio inference

All inputs are per-period (not annualised) Sharpe ratios; n is the number of periods.

- Standard error (Lo 2002, iid with higher moments): Var(SR̂) ≈ (1 − γ3 SR + (γ4 − 1)/4 SR²)/(n − 1),
  γ3 = skewness, γ4 = kurtosis (3 for normal).
- **PSR(SR\*)** (Bailey and López de Prado 2012) = Φ((SR̂ − SR\*) sqrt(n − 1) /
  sqrt(1 − γ3 SR̂ + (γ4 − 1)/4 SR̂²)): the probability the true Sharpe exceeds SR\*.
- **DSR** (Bailey and López de Prado 2014) = PSR(SR0) with SR0 the expected maximum Sharpe of N
  unskilled trials: SR0 = sd(SR across trials) × ((1 − γ) Φ⁻¹(1 − 1/N) + γ Φ⁻¹(1 − 1/(N e))),
  γ = 0.5772 (Euler-Mascheroni). Use the real cross-trial dispersion when you have every trial's
  returns; otherwise the toolkit uses 1/sqrt(n − 1) and says so. **Gate: DSR ≥ 0.95.**
- **MinTRL**: periods needed for PSR(SR\*) ≥ 1 − α:
  1 + (1 − γ3 SR + (γ4 − 1)/4 SR²) (z_α / (SR − SR\*))².
- N must count every variant tried by anyone on this data (parameters, filters, universes,
  horizons, cost assumptions, discarded ideas). Under-counting N is the most common way to fool
  yourself.

## 4. Multiple testing

- FWER (any false discovery): Bonferroni p × m; Holm step-down (uniformly better). Romano-Wolf
  (2005) step-down bootstrap handles dependence between tests; White's (2000) Reality Check and
  Hansen's (2005) SPA test ask whether the best of many strategies beats a benchmark.
- FDR (share of false discoveries): Benjamini-Hochberg (1995), valid under independence or
  positive dependence; Benjamini-Yekutieli (2001) for any dependence (more conservative).
- **Harvey, Liu and Zhu (2016)**: with hundreds of published factors, a new factor needs t > 3.0
  (not 2.0). Harvey and Liu (2015) "haircut" the Sharpe: adjust the p-value for the number of
  tests, map back to t, scale the Sharpe by t_adj / t. `qar.haircut_sharpe` does this.

## 5. PBO by CSCV

Bailey, Borwein, López de Prado and Zhu (2017). Take the T × N matrix of per-period returns of all
N configurations tried. Split time into S blocks (S even, e.g. 16). For every way of choosing S/2
blocks as in-sample: pick the configuration with the best in-sample Sharpe; find its rank among
all configurations out-of-sample; λ = logit(rank / (N + 1)). **PBO = P(λ ≤ 0)**: the probability
that the in-sample winner is below the out-of-sample median.

- Noise-only grids give PBO ≈ 0.5 **on average, but one sample varies widely** (in our tests the
  5th-95th percentile was 0.23-0.84 for T = 800, N = 40, S = 10). Treat PBO as a screen: PBO > 0.5
  is a red flag; a low PBO alone does not prove skill.
- Also read the degradation slope (OOS Sharpe on IS Sharpe of the winner; ≤ 0 means selection adds
  nothing) and P(OOS loss).
- The minimum backtest length (Bailey, Borwein, López de Prado, Zhu 2014): with N trials, a
  backtest needs about 2 ln(N) / E[max SR]² years before an annual Sharpe of 1 can be told from
  luck; with 1,000 trials and 5 years of data, an in-sample Sharpe near 1.6 is expected from noise.

## 6. Resampling

- **Block bootstrap** (circular or stationary, Politis and Romano 1994) for confidence intervals
  of means and Sharpe ratios with serial dependence; block length about n^(1/3), longer for
  persistent series.
- **Permutation / placebo** tests break the signal-return link while keeping structure: shuffle
  the signal across assets within each date (panel) or circularly shift it in time (series). The
  p-value is the share of placebo statistics at least as extreme as the observed one. A real signal
  should beat its placebo by a wide margin; if a lagged or random-date placebo works as well, the
  "signal" is a market or calendar effect.

## 7. Reading the numbers

| statistic | weak | interesting | suspicious (check for bugs) |
|---|---|---|---|
| daily cross-sectional IC | < 0.01 | 0.02-0.05 | > 0.10 |
| Newey-West t (one pre-registered test) | < 2 | ≥ 2 (≥ 3 if any search) | > 10 on noisy data |
| annual Sharpe after costs | < 0.5 | 1-2 | > 3 outside HFT market making |
| DSR | < 0.9 | ≥ 0.95 | — |
| PBO | > 0.5 | < 0.2 | — |
| hit rate (sign) | ≈ 50% | 51-55% | > 60% at daily or slower horizons |

Unbelievable results are usually look-ahead, survivorship, a stale price, a timestamp convention
error, or costs left out. See `pitfalls.md`.
