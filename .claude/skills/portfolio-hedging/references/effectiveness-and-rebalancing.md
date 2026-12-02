# Hedge Effectiveness, Accounting Corridors, and Rebalancing

## 1. Core Effectiveness Metrics

Let $u_t$ be the unhedged portfolio P&L (or return), $h_t$ be the hedge-leg P&L (already signed to
offset $u_t$, i.e. $h_t = -\hat{r}_{\text{ratio},t-1} \cdot f_t$), and $e_t = u_t + h_t$ be the
net hedged P&L.

- **Variance Reduction (VR)**:
  $$\text{VR} = 1 - \frac{\operatorname{Var}(e)}{\operatorname{Var}(u)}$$
  Can be **negative** out of sample if a mis-sized or wrong-sign hedge amplifies risk!
- **Volatility Reduction**:
  $$\text{VolR} = 1 - \frac{\operatorname{Std}(e)}{\operatorname{Std}(u)}$$
  Always report alongside VR: $\text{VR} = 75\%$ corresponds to $\text{VolR} = 50\%$.
- **Residual Tracking Error**: $\operatorname{Std}(e)$ (per period and annualized via $\sqrt{252}$
  for daily data).
- **Regression $R^2$ and Slope**: regress $-h_t$ (or unit hedge instrument $f_t$) on $u_t$.
  Measures both correlation strength ($R^2$) and whether the realized hedge ratio matches unity
  (slope $\approx 1.0$ when $h_t$ is already scaled).
- **Tail-Risk Reduction**: compare 95% VaR, 95% CVaR (Expected Shortfall), and max drawdown of
  $e_t$ versus $u_t$. A hedge with high normal-day $R^2$ can still fail in the tails (e.g., credit
  spreads widening during a Treasury rally, or negative convexity near a CTD switch).

## 2. Dollar-Offset Ratio, ASC 815, and IFRS 9

- **Cumulative Dollar-Offset Ratio**:
  $$\text{DO}_{\text{cum}} = -\frac{\sum_{t=1}^{T} h_t}{\sum_{t=1}^{T} u_t}$$
  **Small-denominator trap**: When $\sum u_t \approx 0$ (flat market over the window), tiny basis
  noise produces wild ratios like $-400\%$ or $+1200\%$. Always pair dollar-offset with a minimum
  denominator guard (e.g., flag unreliable whenever $|\sum u_t| < 0.25 \cdot \operatorname{Std}(u)\sqrt{T}$)
  and evaluate regression $R^2$ alongside it.

- **US GAAP (ASC 815)**:
  - Requires a hedge to be "highly effective" prospectively and retrospectively.
  - Established quantitative audit practice uses the **80%–125%** bright-line corridor for
    dollar-offset, and for regression tests typically **$R^2 \ge 0.80$** with regression slope
    inside **0.80–1.25**.
  - Breaching effectiveness can force hedge de-designation (derivative mark-to-market hits earnings
    without offset).

- **IFRS 9**:
  - Eliminated the rigid 80%–125% bright-line test.
  - Requires three principles-based criteria: (1) an **economic relationship** between hedged item
    and hedging instrument, (2) **credit risk does not dominate** value changes, and (3) the
    designated **hedge ratio** matches what risk management actually uses.
  - Explicitly permits **rebalancing** the hedge ratio without forcing de-designation when the
    underlying economic relationship shifts.

## 3. Rebalancing Policies and Cost-Benefit Tradeoffs

Hedge ratios drift over time because bond modified duration changes with yield (convexity/gamma),
time passes (aging/rolldown), positions accrue P&L, or statistical betas shift.

Compare three rebalancing disciplines on historical or simulated paths (`scripts/hedge_report.py rebalance`):

1. **Static**: set $h_0$ once and hold. Zero rebalancing cost, maximum drift / tracking error.
2. **Periodic (Calendar)**: rebalance every $K$ periods (e.g., weekly $K=5$ or monthly $K=21$).
   Simple operationally, but trades unnecessarily in quiet markets and reacts late to sudden jumps.
3. **Threshold (No-Trade Band)**: rebalance only when $|h_{\text{current}} - h^*_t| > \delta$ (e.g.,
   $\delta = 5\%$ or $10\%$ of notional/DV01). Concentrates trading when drift is genuinely costly
   and usually dominates periodic rebalancing net of transaction costs.

**Practical rule**: Never rebalance daily on noisy rolling-OLS estimates without a threshold band
or EWMA smoothing; estimation jitter turns transaction costs into a guaranteed drag that exceeds
the marginal variance reduction.

## 4. Fail-Closed Verdict Thresholds

Default gates in `scripts/hedge_report.py` (always evaluated on **out-of-sample** periods when
`--oos-start` is supplied):

- `FIX_DATA`: duplicate/unsorted dates, NaNs, zero-variance hedge leg, or wrong-sign hedge series.
- `INEFFECTIVE`: OOS VR $< 50\%$, OOS $R^2 < 0.50$, or hedged volatility $\ge$ unhedged volatility.
- `MARGINAL`: $50\% \le \text{OOS VR} < 75\%$, OOS VR drops $> 20$ percentage points below IS, or
  ASC 815 corridor fails despite economic variance reduction.
- `EFFECTIVE`: OOS VR $\ge 75\%$, OOS $R^2 \ge 0.75$, 95% CVaR reduced, and clean data audit.
