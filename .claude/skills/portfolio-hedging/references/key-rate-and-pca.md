# Non-Parallel Yield-Curve Risk: Key-Rate DV01 and PCA Hedging

Parallel duration (`DV01`) assumes the entire yield curve shifts by an identical number of basis
points. A duration-neutral barbell vs bullet or butterfly has $\text{DV01} = 0$ yet can suffer
severe losses when the curve twists or bows. Two complementary frameworks manage non-parallel risk:
deterministic **Key-Rate DV01 (KRD/KR01)** and empirical **Principal Component Analysis (PCA)**.

## 1. Ho (1992) Key-Rate Durations and Key-Rate DV01

Introduced by Thomas S. Y. Ho (1992, *Journal of Fixed Income*) and closely related to Reitano's
(1992, *Journal of Portfolio Management*) partial durations:

1. Choose sorted key maturity vertices $T_0 < T_1 < \dots < T_{m-1}$ on the zero (spot) curve
   (standard US Treasury grid: `0.5, 1, 2, 3, 5, 7, 10, 20, 30` years).
2. Define a **triangular tent basis function** $\phi_j(t)$ for each vertex $T_j$:
   - Interior ($0 < j < m-1$): $\phi_j(T_j) = 1$, linear down to $0$ at $T_{j-1}$ and $T_{j+1}$,
     and $0$ outside $[T_{j-1}, T_{j+1}]$.
   - First vertex ($j = 0$): $\phi_0(t) = 1$ for $t \le T_0$, linear to $0$ at $T_1$, $0$ above.
   - Last vertex ($j = m-1$): $\phi_{m-1}(t) = 0$ for $t \le T_{m-2}$, linear to $1$ at $T_{m-1}$,
     and $1$ for $t \ge T_{m-1}$.
3. **Partition-of-unity identity**: $\sum_{j=0}^{m-1} \phi_j(t) = 1$ for every $t > 0$.
4. Bump the zero curve $\mathbf{z}$ by $\pm \Delta y \cdot \boldsymbol{\phi}_j$ ($\Delta y = 1\text{ bp}$):
   $$\text{KR01}_j = \frac{P(\mathbf{z} - \Delta y \boldsymbol{\phi}_j) - P(\mathbf{z} + \Delta y \boldsymbol{\phi}_j)}{2}, \qquad
   \text{KRD}_j = \frac{\text{KR01}_j}{P(\mathbf{z}) \Delta y}$$
5. **Reconciliation check (mandatory)**: By partition of unity,
   $$\sum_{j=0}^{m-1} \text{KR01}_j = \text{DV01}_{\text{parallel}} + O(\Delta y^2)$$
   Always check this sum; a discrepancy > 0.1% flags an interpolation, compounding, or shift bug.

### Multi-Instrument Key-Rate Hedging

Given target portfolio vector $\mathbf{d} \in \mathbb{R}^m$ (`KR01` per vertex) and hedge instrument
unit-KR01 matrix $H \in \mathbb{R}^{m \times k}$, choose hedge quantities $\mathbf{w} \in \mathbb{R}^k$:

$$\mathbf{w} = -\arg\min_{\mathbf{w}} \left( \| \mathbf{d} + H \mathbf{w} \|_2^2 + \lambda \|\mathbf{w}\|_2^2 \right)
= -(H^\top H + \lambda I)^{-1} H^\top \mathbf{d}$$

- If $\text{cond}(H) > 100$ (e.g., hedging with closely spaced tenors like 7y and 10y simultaneously),
  unregularized weights ($\lambda = 0$) blow up into huge offsetting longs/shorts with high carry
  and spread cost. Add ridge penalty $\lambda > 0$ or space hedge instruments across wider buckets
  (e.g., 2y, 5y, 10y, 30y).

## 2. Litterman & Scheinkman (1991) Yield-Curve PCA

Litterman and Scheinkman (1991, *Journal of Fixed Income*) showed that three orthogonal factors
explain ~95%–99% of US Treasury yield-curve variance:

- **PC1 (Level, ~80%–90% of variance)**: roughly parallel shift across maturities.
- **PC2 (Slope, ~7%–15%)**: steepening/flattening (short and long yields move in opposite directions).
- **PC3 (Curvature / Butterfly, ~1%–4%)**: belly moves opposite to short and long wings.

### Estimation Rules (Fail-Closed)
1. **Always use yield changes** ($\Delta \mathbf{y}_t = \mathbf{y}_t - \mathbf{y}_{t-1}$ in bp),
   never yield levels. Levels are near-integrated and produce spurious loadings.
2. **Covariance vs correlation PCA**: Covariance PCA weights tenors by actual bp volatility
   (matching dollar P&L risk directly); correlation PCA standardizes every tenor to unit variance
   and can over-weight quiet or noisy ends. Default to **covariance PCA** for DV01 hedging unless
   explicitly normalizing across mixed units.
3. **Canonical sign orientation**: Eigenvectors are unique only up to $\pm 1$. Fix deterministic
   signs so rolling windows stay comparable:
   - PC1: mean loading $> 0$ (yields up)
   - PC2: long-tenor loading minus short-tenor loading $> 0$ (steepener)
   - PC3: average wing loading minus belly loading $> 0$ (wings up / belly richens)
4. **Strict causality**: Never fit full-sample PCA across train + test. In walk-forward evaluation,
   estimate $\Sigma_t$ and $V_t$ using only changes up to $t$, compute $\mathbf{w}_t$, and apply
   $\mathbf{w}_t$ to $\Delta \mathbf{y}_{t+1}$.

### PCA-Neutral Hedging

If portfolio P&L is $\text{P\&L} \approx -\mathbf{d}^\top \Delta \mathbf{y} = -(V^\top \mathbf{d})^\top \mathbf{f}$,
then $\mathbf{e}_{\text{target}} = V_K^\top \mathbf{d} \in \mathbb{R}^K$ is the portfolio's exposure
to the first $K$ principal components (USD per +1 bp factor shock). Given hedge instruments with
tenor-DV01 matrix $H \in \mathbb{R}^{m \times k}$ and factor-exposure matrix $B = V_K^\top H$:

$$B \mathbf{w} = -\mathbf{e}_{\text{target}}$$

- $k = K$ (e.g., 3 liquid instruments — 2y, 10y, 30y — hedging PC1, PC2, PC3): exact solution
  $\mathbf{w} = -B^{-1} \mathbf{e}_{\text{target}}$.
- $k > K$: minimum-norm solution $\mathbf{w} = -B^\top (B B^\top)^{-1} \mathbf{e}_{\text{target}}$.
- $k < K$ or regularized: ridge/least-squares $\mathbf{w} = -(B^\top B + \lambda I)^{-1} B^\top \mathbf{e}_{\text{target}}$.

### When to Choose Key-Rate vs PCA Hedging
- **Key-Rate (KR01)** is model-free (no historical covariance estimation error), ideal when matching
  known liability buckets or when you have one hedge instrument per sector (2y/5y/10y/30y).
- **PCA** needs fewer hedge instruments (3 instruments neutralize 98%+ of curve variance across 9+
  tenors) and naturally matches empirical curve co-movement (e.g., beta-weighted butterflies),
  but loadings drift across monetary-policy regimes—always verify with rolling causal walk-forward.

Use `scripts/key_rate.py` (`profile`, `hedge`) and `scripts/pca_hedge.py` (`fit`, `hedge`, `walkforward`).
