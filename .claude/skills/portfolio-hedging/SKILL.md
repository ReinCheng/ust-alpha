---
name: portfolio-hedging
description: >-
  Fail-closed workflow and deterministic Python toolkit for hedging fixed-income and multi-asset
  portfolios: bond price, yield, duration, DV01, and convexity; CME Treasury futures DV01 via exact
  conversion factor, implied repo, and cheapest-to-deliver (CTD); key-rate DV01 (KRD/KR01); yield
  curve PCA (level, slope, curvature) and causal PCA-neutral hedges; DV01-neutral curve and
  butterfly weights; minimum-variance, beta, and cross-hedge ratios; hedge effectiveness (variance
  reduction, dollar-offset, ASC 815/IFRS 9), rebalancing bands, and futures roll. Use whenever
  hedging bonds, futures, or multi-asset books, sizing DV01/KRD/CTD/roll ratios, or auditing hedge
  effectiveness. Triggers: hedge, hedging, DV01, duration, convexity, CTD, conversion factor, key
  rate, KRD, PCA hedge, butterfly, min-var hedge, beta hedge, cross hedge, hedge effectiveness,
  roll, 对冲, 久期, 凸性, 基点价值, 最便宜可交割, 关键利率久期, 最小方差对冲, 展期, 套期保值.
license: Apache-2.0
compatibility: Python 3.11+ with numpy, pandas, scipy (pytest for the tests).
metadata:
  version: "1.0"
---

# Portfolio Hedging

A hedge is ineffective until its risk reduction survives out of sample, after rebalancing costs,
and across non-parallel curve moves and regime shifts. This skill provides a fail-closed workflow
and tested deterministic scripts for fixed-income and multi-asset hedging.

**Related skills in this repo (link, do not duplicate):**
- Signal validation, HAC inference, and OOS gates: `.claude/skills/quant-alpha-research/SKILL.md`
- UST contract specs, sessions, and alpha gates: `.claude/skills/ust-alpha-research/SKILL.md` and
  `references/instruments.md`
- Cost-aware QP sizing and risk-budget combination: `.claude/skills/ust-portfolio-optimizer/SKILL.md`

## Deterministic scripts (`scripts/`)

Run all calculations via the tested scripts instead of hand-coding formulas:

```bash
H=<this skill's directory>/scripts
uv run --locked python $H/bond_risk.py --help       # bond price/YTM/DV01/convexity, curve & fly weights
uv run --locked python $H/futures_ctd.py --help     # CME CF, IRR/BNOC/CTD, futures DV01, roll ratio
uv run --locked python $H/key_rate.py --help        # Ho (1992) KR01/KRD profile & multi-tenor hedge
uv run --locked python $H/pca_hedge.py --help       # Litterman-Scheinkman PCA & causal walk-forward hedge
uv run --locked python $H/minvar_hedge.py --help    # OLS/Ridge/EWMA min-var, beta, & causal cross-hedge
uv run --locked python $H/hedge_report.py --help    # effectiveness, ASC 815/IFRS 9, rebalancing report
uv run --locked python $H/ph_simulate.py --help        # synthetic datasets with known answers
```

### Mandatory sign and unit conventions
- **Yields & yield changes**: explicit units (`_bp` or decimal); bond P&L satisfies
  $\Delta P \approx -\text{DV01} \cdot \Delta y_{\text{bp}} + \tfrac{1}{2} C_{\$}(\Delta y)^2$.
- **DV01 (`_dv01_usd`)**: positive for a long bond or long future (dollar gain for a 1 bp drop in
  yield). To neutralize a long portfolio (`+DV01`), take a **negative** (short) hedge position.
- **Minimum-variance hedge ratio $h^*$**: $e_t = r_{\text{target},t} - h^* r_{\text{hedge},t}$, so
  $h^* > 0$ means **short** $h^*$ units of the hedge instrument per unit of long target.
- **Causality**: every statistical hedge (PCA, min-var, EWMA) must be estimated strictly on data
  timestamped $\le t-1$ before scoring period $t$. Never run regressions on price/yield levels.

## Workflow

### 1. Define the hedge plan (before sizing)
Fill in `assets/hedge-plan.md`: hedged exposure inventory, risk target (parallel DV01, key-rate
profile, PC1-PC3, or variance/beta), eligible hedge instruments, sign/unit convention, estimation
window, rebalancing band, cost budget, roll schedule, and effectiveness gates.

### 2. Audit inputs and measure exact baseline risk
Before sizing any hedge, inspect cash flows, faces, conventions, and return series:
- **Cash bonds / portfolios**: run `bond_risk.py portfolio bonds.csv` to get clean/dirty price,
  accrued interest, YTM, Macaulay/modified duration, analytical & effective DV01, convexity, and
  parallel stress-shock P&L (-100 to +100 bp, exact vs duration-only vs duration+convexity).
- **Zero-DV01 traps**: a portfolio with net parallel DV01 near zero (e.g., a barbell vs bullet or
  butterfly) can still carry large curve, twist, and convexity risk. Always check Step 4.
- **Curve & butterfly weights**: use `bond_risk.py curve` (2-leg) or `bond_risk.py butterfly`
  (50/50 DV01-neutral or PC1+PC2-neutral weights). See `references/duration-and-convexity.md`.

### 3. Map futures hedges via CTD and conversion factor
Never hedge cash bonds 1-for-1 by face value or assume a static futures DV01:
- Compute the exact CME 6% conversion factor (`futures_ctd.py cf`: 1-month rounding for
  ZT/Z3N/ZF; quarter-month rounding for ZN/TN/TWE/ZB/UB).
- Rank the full deliverable basket (`futures_ctd.py ctd`) by implied repo rate (IRR) and net basis
  (BNOC) to identify the CTD and measure **CTD-switch proximity** (warn if runner-up is within
  25 bp IRR or CTD yield is within 75 bp of 6%).
- Compute $\text{DV01}_{\text{fut}} \approx \text{DV01}_{\text{CTD}} / \text{CF}_{\text{CTD}}$
  and hedge contracts (`futures_ctd.py hedge`). Note delivery-option / negative-convexity caveats
  near switch boundaries (`references/futures-ctd-and-roll.md`).

### 4. Measure and neutralize non-parallel yield-curve risk
When cash flows span multiple maturities or the book holds curve/fly trades:
- **Key-rate DV01 (`key_rate.py`)**: compute Ho (1992) triangular-tent `KR01` and `KRD` across
  standard vertices (e.g., 0.5y–30y). Verify the partition-of-unity check
  $|\sum_j \text{KR01}_j - \text{DV01}_{\text{parallel}}| \approx 0$, then solve multi-instrument
  hedge weights with `key_rate.py hedge` (adding `--ridge` if condition number > 100).
- **Yield-curve PCA (`pca_hedge.py`)**: run PCA on **yield changes in bp** (never levels) with
  canonical sign orientation (PC1 level, PC2 slope, PC3 curvature). Neutralize PC1-PC3 exposures
  with `pca_hedge.py hedge`, then verify true **out-of-sample** stability via causal walk-forward
  (`pca_hedge.py walkforward`). See `references/key-rate-and-pca.md`.

### 5. Size statistical, beta, and cross-hedges causally
When hedging credit, off-the-run bonds, equities, or cross-asset exposures with imperfect proxies:
- Regress **returns or yield changes**, never price or yield levels.
- Estimate OLS, Ridge, or EWMA minimum-variance ratios with Newey-West HAC standard errors
  (`minvar_hedge.py fit`), or compute equity/multi-asset beta hedges (`minvar_hedge.py beta`).
- Always test walk-forward out-of-sample performance (`minvar_hedge.py walkforward`) to expose
  estimation error, collinearity, turnover, and correlation/regime breakdown
  (`references/minvar-and-cross-hedging.md`).

### 6. Manage the roll and rebalancing
- **Quarterly futures roll**: roll ahead of first notice day (typically 5–8 sessions prior) using
  the **DV01-matched roll ratio** `DV01_front / DV01_back` (`futures_ctd.py roll`), not 1-for-1
  contracts. A CTD switch between front and deferred quarters can shift DV01 by >5% on a 1-for-1
  roll. Never compute returns across an unadjusted roll gap.
- **Rebalancing**: compare `static`, `periodic` (e.g., weekly/monthly), and `threshold` (no-trade
  band) rebalancing net of transaction costs (`hedge_report.py rebalance`). Trade off gamma/drift
  tracking error against spread and fee drag (`references/effectiveness-and-rebalancing.md`).

### 7. Audit effectiveness and issue a fail-closed verdict
Run `hedge_report.py evaluate` (passing `--oos-start` whenever a training split exists) to write
`report.md` and `results.json`. It validates data integrity first, then evaluates:
- **Variance reduction (VR)** and **volatility reduction** (IS and OOS)
- **OLS $R^2$**, correlation, realized hedge slope, and residual tracking error
- **Dollar-offset ratio** (with small-denominator guard), **ASC 815** corridor (80%–125%,
  $R^2 \ge 0.80$), and **IFRS 9** economic-relationship criteria
- **Tail-risk reduction**: 95% VaR, 95% CVaR, and max drawdown reduction

Default fail-closed verdicts (override only in `assets/hedge-plan.md`):
- **`FIX_DATA`**: duplicate/unsorted dates, NaNs, zero-variance leg, level-series trap, or sign
  reversal between unhedged and hedge-offset P&L.
- **`INEFFECTIVE`**: OOS VR < 50%, OOS $R^2$ < 0.50, or hedged volatility $\ge$ unhedged.
- **`MARGINAL`**: 50% $\le$ OOS VR < 75%, OOS VR drops > 20 pp below IS, or ASC 815 corridor fails.
- **`EFFECTIVE`**: OOS VR $\ge$ 75%, OOS $R^2 \ge$ 0.75, tail CVaR reduced, and data checks clean.

## Before trusting any pipeline, test on known answers
Use `scripts/ph_ph_simulate.py` to generate synthetic portfolios, CTD baskets, 3-factor yield curves,
and regime-breaking cross-hedges with known truth. Verify your workflow catches zero-DV01 curve
risk, identifies the exact CTD and switch warning, and flags OOS cross-hedge breakdown.

## Report to people
Keep executive summaries concise: (1) verdict (`EFFECTIVE` / `MARGINAL` / `INEFFECTIVE` /
`FIX_DATA`), (2) one risk table (pre- vs post-hedge DV01, PC1-PC3/KRD, IS & OOS VR, tracking error,
CVaR, cost drag), (3) key residual risks (CTD switch, convexity, basis breakdown, roll drift), and
(4) concrete next action. Put full tables and audit logs in `report.md`.

## References (load when needed)
- `references/duration-and-convexity.md`: pricing, DV01, convexity, immunization, curve/fly weights.
- `references/futures-ctd-and-roll.md`: CME 6% CF formula, IRR, net basis, CTD switch, calendar roll.
- `references/key-rate-and-pca.md`: Ho KRD, Reitano partial durations, Litterman-Scheinkman PCA.
- `references/minvar-and-cross-hedging.md`: Ederington min-var, beta hedges, shrinkage, basis risk.
- `references/effectiveness-and-rebalancing.md`: VR, dollar-offset, ASC 815 vs IFRS 9, bands/costs.
- `references/pitfalls.md`: 15 common hedging errors with symptoms, causes, and fixes.
- `references/literature-and-tools.md`: key academic papers, textbooks, and open-source libraries.
