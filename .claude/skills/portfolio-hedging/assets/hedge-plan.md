# Hedge Plan and Risk Sign-Off Template

Complete this plan before sizing a hedge or evaluating out-of-sample effectiveness. Any change to
thresholds, hedge instruments, or rebalancing bands after seeing results must be logged as a
revision.

## 1. Objective and Scope
- **Portfolio / Book**: _(e.g., OTR/off-the-run UST cash book, IG corporate credit sleeve, multi-asset)_
- **Hedge goal**: _(Duration neutral / Key-rate matched / PC1-PC3 neutral / Minimum-variance / Beta neutral)_
- **Accounting / Reporting regime**: _(Economic risk only / ASC 815 fair-value or cash-flow / IFRS 9)_
- **Target residual risk budget**: _(e.g., |Net DV01| <= $500/bp, |PC2| <= $250/bp, OOS tracking error <= 15 bp/day)_

## 2. Exposure Inventory and Sign/Unit Conventions
- **Primary risk units**: `_dv01_usd` ($/bp, + = long duration), `_bp` (yield change), `_usd` (P&L)
- **Hedge ratio sign convention**: `hedged_pnl = unhedged_pnl - h * hedge_instr_pnl` (positive `h` = short hedge)
- **Portfolio holdings source**: _(file/table, pricing date, clean vs dirty convention, day count)_
- **Known nonlinearities / options**: _(callable bonds, MBS negative convexity, futures delivery option / CTD switch)_

## 3. Eligible Hedge Instruments
| Instrument | Venue / Spec | Unit DV01 / Beta | Liquidity & Est. Cost (ticks or bps) | Basis Risk Notes |
|---|---|---|---|---|
| _(e.g., ZN front)_ | CME 10Y Note | `DV01_CTD / CF` | 0.5 tick + fees | CTD switch near 6% yield |
| | | | | |

## 4. Model Specification (Causal Only)
- **Deterministic sensitivities**: Analytical / bump-and-revalue (`bump_bp = 1.0`), key-rate vertices `[0.5, 1, 2, 3, 5, 7, 10, 20, 30]`.
- **Statistical estimator** _(if PCA or min-var)_:
  - Input series: **changes / returns** (never price or yield levels)
  - Estimator: _(OLS / Ridge lambda=... / EWMA halflife=... / Rolling window=...)_
  - Causality rule: parameters fit strictly on `<= t - 1` before scoring `t`
  - Train / OOS split date: _(YYYY-MM-DD)_

## 5. Roll Schedule (Futures Only)
- **Target roll window**: _(e.g., 5-8 business days before First Notice Day)_
- **Roll sizing rule**: DV01-matched (`roll_ratio = DV01_front / DV01_back`), never 1-for-1 contracts
- **CTD check**: verify front and back CTDs and flag if `|roll_ratio - 1| > 3%` or `IRR_gap < 25 bp`

## 6. Rebalancing Policy and Cost Budget
- **Policy**: _(Static / Periodic every N days / Threshold band |h - h*| > delta)_
- **Transaction cost assumption**: _(base cost and 1.5x-2x stress cost)_
- **Turnover / cost ceiling**: _(max annual turnover or max bps drag)_

## 7. Effectiveness Gates and Kill / Review Triggers
| Gate | Threshold (default) | Measured On | Action if Breached |
|---|---|---|---|
| Data integrity | 0 blocking issues | Full sample | `FIX_DATA` before sizing |
| Variance reduction (VR) | >= 75% (`EFFECTIVE`), >= 50% (`MARGINAL`) | OOS | Re-specify hedge instruments |
| OLS R-squared | >= 0.75 (ASC 815: >= 0.80) | OOS | Flag cross-hedge basis risk |
| Dollar-offset corridor | 80%-125% (when denominator reliable) | Cumulative & rolling | Review hedge ratio / accounting |
| Tail CVaR (95%) | Reduced vs unhedged | OOS | Add convexity / tail hedge |
| IS-to-OOS degradation | <= 20 pp VR drop | IS vs OOS | Flag regime breakdown |
