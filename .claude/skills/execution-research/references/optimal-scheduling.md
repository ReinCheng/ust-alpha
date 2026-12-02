# Optimal Child-Order Scheduling

## Contents
1. The impact-versus-risk trade-off
2. Almgren-Chriss (2000/2001) discrete model and efficient frontier
3. Incorporating alpha decay / expected drift
4. TWAP, VWAP, and POV schedules compared
5. Market resilience (Obizhaeva-Wang) and square-root impact
6. Choosing a schedule in practice

## 1. The impact-versus-risk trade-off

Executing a parent order of size $X$ over horizon $T$ faces two opposing costs:
- **Trade too fast** $\Rightarrow$ high **temporary market impact** (sweeping multiple book levels,
  paying wide spreads, signaling urgency).
- **Trade too slowly** $\Rightarrow$ high **timing risk** (variance of unexecuted inventory while
  the market moves) and **alpha decay** (losing a short-lived predictive edge).

## 2. Almgren-Chriss (2000/2001) discrete model and efficient frontier

Split horizon $T$ into $N$ equal intervals of length $\tau = T/N$. Let $x_0 = X$, $x_N = 0$, and
child trade $n_j = x_{j-1} - x_j$ in interval $j = 1, \dots, N$.

Under linear permanent impact $g(v) = \gamma v$ and linear temporary impact
$h(v) = \varepsilon \operatorname{sgn}(v) + \eta v$, with effective temporary impact
$\tilde{\eta} = \eta - \frac{1}{2}\gamma\tau > 0$:

$$E[\text{IS}(x)] = \frac{1}{2}\gamma X^2 + \varepsilon \sum_{j=1}^N |n_j| + \frac{\tilde{\eta}}{\tau} \sum_{j=1}^N n_j^2, \qquad
  V[\text{IS}(x)] = \sigma^2 \tau \sum_{j=1}^{N-1} x_j^2.$$

Minimizing the mean-variance objective $U(x) = E[\text{IS}(x)] + \lambda V[\text{IS}(x)]$ gives:
- For $\lambda = 0$: **uniform TWAP** ($n_j = X / N$) minimizes expected linear temporary impact.
- For $\lambda > 0$: exact closed-form hyperbolic-sine trajectory:
  $$\tilde{\kappa}^2 = \frac{\lambda \sigma^2}{\tilde{\eta}}, \qquad
    \kappa = \frac{1}{\tau}\operatorname{arccosh}\!\left(\frac{\tilde{\kappa}^2 \tau^2}{2} + 1\right), \qquad
    x_j = \frac{\sinh(\kappa(T - t_j))}{\sinh(\kappa T)} X.$$

The urgency parameter $\kappa$ has units of inverse time; $\ln(2)/\kappa$ is the trading
half-life. Sweeping $\lambda \ge 0$ (`scripts/schedule.py frontier`) traces the **efficient
frontier** of minimum expected shortfall for every variance budget.

## 3. Incorporating alpha decay / expected drift

If the order is driven by an alpha signal with expected adverse drift $\alpha(t) > 0$ (price
moving in the trade's direction while you wait), delaying inventory $x_j$ adds drift cost
$\sum_{j=1}^{N-1} \alpha_j \tau x_j$ to $E[\text{IS}]$.
- Even a risk-neutral trader ($\lambda = 0$) now **front-loads** execution to capture the edge
  before it decays (`schedule.py ac --alpha-drift ... --alpha-halflife ...`).
- When alpha half-life is shorter than a few intervals, slow schedules (TWAP/VWAP) forfeit most of
  the edge; either compress $T$, front-load aggressively, or pass the forecast into a multi-period
  portfolio optimizer (see `ust-portfolio-optimizer` §4 on Gârleanu-Pedersen trading rates).

## 4. TWAP, VWAP, and POV schedules compared

| Schedule | Rule | Best used when | Main failure mode |
|---|---|---|---|
| **TWAP** | Equal slices $n_j = X/N$ | Flat liquidity profile, low risk aversion, no strong alpha decay | Over-participates during lunch/quiet lulls; misses fast alpha |
| **VWAP** | Proportional to causal expected volume curve $w_j$ | Benchmarking against intraday volume; U-shaped equity or UST session volume | Vulnerable to volume-curve forecast error; lags urgent alpha; easily gamed as a benchmark |
| **POV** | $n_j = \min(\pi V_j, x_{j-1})$ capped at participation $\pi$ | Keeping footprint bounded (typically $\pi \le 5\text{–}15\%$) in uncertain liquidity | **Completion risk**: if volume dries up, leaves an unfilled tail incurring opportunity cost |
| **Almgren-Chriss** | Mean-variance (and drift) optimal trajectory | Managing explicit impact vs volatility risk and alpha decay | Sensitive to $\eta, \sigma, \lambda$ calibration; linear impact understates extreme-clip nonlinearity |

**Causal volume curve rule**: build the intraday volume profile $w_j$ strictly from **trailing
historical days** (excluding the current day and separating regular days from FOMC/NFP/auction or
equity rebalance days). Using same-day realized volume to schedule VWAP is look-ahead bias.

## 5. Market resilience (Obizhaeva-Wang) and square-root impact

Two empirical refinements beyond basic linear Almgren-Chriss matter in LOB markets:
1. **LOB resilience (Obizhaeva & Wang 2013)**: liquidity consumed by a trade replenishes gradually
   over time. When resilience is finite, the optimal trajectory combines an initial discrete block,
   continuous trading matched to replenishment flow, and a terminal block—not purely uniform
   slicing.
2. **Square-root temporary impact (Almgren et al. 2005; Tóth et al. 2011; Bouchaud et al. 2018)**:
   empirically, per-unit impact scales sub-linearly as $Y \sigma \sqrt{Q / V}$ (total cost
   $\propto Q^{1.5}$). `scripts/schedule.py` reports a per-slice square-root diagnostic
   `sqrt_impact_total` alongside linear Almgren-Chriss cost and raises `pov_warning` whenever any
   slice exceeds `15%` of expected interval volume.

## 6. Choosing a schedule in practice

1. **Check order size vs top-of-book depth first**: if $X$ is a small fraction of touch depth
   (e.g., 5–20 contracts in TY/ZN), slicing over 30 minutes only adds timing risk and alpha decay.
   Compare immediate execution (`queue_sim.py` / `markout_tca.py`) before building a multi-slice
   schedule.
2. **Calibrate $\eta$ and $\gamma$ from realized fills (`shortfall.py`)**, not guesses, and check
   stability across volatility regimes.
3. **Always run `schedule.py compare`** on the same causal volume profile so TWAP, VWAP, POV, and
   Almgren-Chriss are judged on the exact same cost, variance, completion rate, and participation
   metrics.
