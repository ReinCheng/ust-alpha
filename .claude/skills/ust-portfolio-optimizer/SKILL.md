---
name: ust-portfolio-optimizer
description: Combine many intraday UST signals into forecasts and turn them into cost-aware DV01 positions across cash OTRs and Treasury futures (outright duration, curve, fly, basis) with a mean-variance / multi-period optimizer. Use when building the signal-combination model, the risk model, the optimizer, position sizing, or execution-venue choice (cash vs futures).
---

# UST signal combination and optimizer

Pipeline: factors → per-instrument alpha forecasts (bp over h) → risk model →
cost-aware optimizer → target positions (DV01 per instrument) → contracts / face.

## 1. Forecast layer (signals → expected bp move)

- Work in **yield space, bp**, per tradable "point": TU, 3Y, FV, TY, TN, TWE, US, WN and cash 2/3/5/7/10/20/30.
- For each target instrument i and horizon h: `alpha_i = Σ_k b_ik * z_k` where z are causal z-scored factors. **Sign: `alpha_i` is the expected yield change in bp (positive = yields up).**
- Fit with purged walk-forward: start with ridge / elastic net on factors; alternatives: IC-weighted combination `w ∝ Σ_IC⁻¹ · IC` (Grinold-Kahn, shrink Σ_IC), online recursive least squares with forgetting factor (half-life 5-20 days) for drift, gradient boosting (LightGBM) only once linear baselines are solid.
- Regime conditioning: interact factors with conditioners (vol tercile, session, event flag) or fit separate weights per regime with shrinkage to the pooled fit.
- Calibrate: forecast should be unbiased (slope of realized on forecast ≈ 1 OOS). Shrink toward zero otherwise.
- Multi-horizon: blend 5/15/30m forecasts into one alpha with weights by decay; track alpha half-life τ per signal family (used in step 4).

## 2. Risk model

- Covariance of bp changes across all points at bar frequency: EWMA (half-life ~1-5 days of bars) + Ledoit-Wolf shrinkage; intraday vol profile scaling by time-of-day; event-day multiplier.
- Factor structure: rolling PCA (level, slope, curvature) estimated causally; residual idiosyncratic variance per point.
- Cash vs futures basis risk: model futures yield = CTD yield + basis noise term.

## 3. Positions and units

- Decision variable x = DV01 ($/bp) per instrument (positive = long duration = long price).
- Contracts = x / DV01_per_contract (futures DV01 = CTD DV01 / CF, refreshed daily); cash face = x / (DV01 per $1mm) × 1mm.
- P&L per bar = −Σ x_i · Δy_i (bp).

## 4. Optimizer (each bar)

```
maximize   −α'x − (γ/2) x'Σx − Σ_i [ c_i |x_i − x0_i| + κ_i (x_i − x0_i)² ]
subject to |1'x| ≤ L_dv01           (net duration limit; 0 for RV books)
           |B'x| ≤ L_pca             (PC1/PC2/PC3 exposure limits)
           |x_i| ≤ cap_i             (size vs liquidity, e.g. ≤ k × top-of-book DV01)
           Σ|x_i − x0_i| ≤ T_max     (turnover)
```
- Expected P&L is −α'x because P&L = −x·Δy: a positive yield forecast (α > 0) favours a short (x < 0). Unit test: one instrument, α = +2bp, costs 0.5bp → optimum x < 0.
- c_i = half-spread + fees in $/DV01 traded; κ_i = impact from depth. Solve with cvxpy + OSQP/Clarabel (QP, sub-millisecond for ~15 instruments).
- **Multi-period (Gârleanu-Pedersen)**: trade toward an aim portfolio at rate a = f(γ, κ, τ); fast-decaying alpha gets less weight in the aim. Practical form: x_new = x0 + a·(x* − x0), a tuned by OOS net Sharpe.
- No-trade band: skip trades whose expected alpha over h < 1.5 × cost.
- Books: run (1) outright duration book, (2) curve/fly book with net DV01 = 0 and PC1 = 0, (3) basis book; combine at the risk-budget level so each is evaluated separately.

## 5. Venue choice

For the same yield exposure choose the instrument with the lowest cost per unit of expected alpha: futures for outright duration, cash for 7y/20y points and precise flies, futures + cash for basis. Encode via c_i and the forecast mapping between cash points and futures (beta of futures to its CTD point).

## 6. Evaluation

- Backtest the full stack (forecast → optimizer → fills at mid ± half-spread, fees, optional queue model) on walk-forward OOS forecasts only.
- Report per book: net Sharpe, bp/day, turnover, avg holding, max DD, cost share of gross, exposure to PC1-3, P&L by session/event.
- Attribution: P&L by signal family via forecast decomposition α = Σ b_k z_k.
- Paper-trade ≥ 4 weeks before any live consideration. This project produces research and signals; execution and live orders are the user's decision and action.
