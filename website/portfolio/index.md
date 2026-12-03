# Portfolio: combining signals

!!! info "Status"
    No signal has passed the gates yet, so there is nothing to combine. This page describes the
    method fixed in advance (from the `ust-portfolio-optimizer` skill); the combined backtest appears
    here once at least two signals are validated.

## From signals to positions

```mermaid
flowchart LR
    S1["signal 1<br/>forecast"] --> B["blend<br/>(IC-weighted ridge)"]
    S2["signal 2"] --> B
    S3["signal n"] --> B
    B --> A["expected yield change α<br/>per instrument, per horizon"]
    R["risk model<br/>EWMA + PCA (level, slope, curvature)"] --> O
    A --> O["cost-aware optimizer"]
    C["cost model<br/>spread, fees, impact"] --> O
    O --> X["DV01 positions<br/>futures and curves"]
```

1. **Forecasts.** Each validated signal produces an expected change in yield (bp) per instrument
   over its horizon, with the decision time and the instrument attached.
2. **Blend.** Forecasts are combined with weights proportional to their out-of-sample information
   coefficient, shrunk towards equal weights (ridge), refit only on past data.
3. **Risk.** Covariance of yield changes from an exponentially weighted estimate, regularised with a
   level-slope-curvature factor model.
4. **Optimizer.** Positions $x$ in DV01 maximise expected P&L minus risk and trading cost:

    $$
    \max_x \; -\alpha^\top x \;-\; \tfrac{\lambda}{2}\, x^\top \Sigma x \;-\; \text{cost}(x - x_{\text{prev}})
    $$

    (the minus sign: a forecast of higher yields means lower prices, so a short duration position
    earns money), subject to DV01, curve and gross limits.

5. **Backtest.** Walk-forward: every input is refit on past data only; costs are charged on every
   trade; results are reported per signal and combined.

## Combined backtest

*Pending: appears when two or more signals are validated.*
