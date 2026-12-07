# Portfolio: combining signals

!!! info "Status (updated 7 December 2026)"
    Two rules are validated thinly (`FOMC-1`, `OPS-1`, both `use: forward watch`), `EOM-1` is on
    watch, `OFI-1b` and `AUC-2` are closed with `use: none`, and `EQS-1` stays in study as `watch`.
    `COMBO-1` is complete and frozen for 2027 ([Findings](../findings.md)). The active book design
    is now ledger v1.1 (`research/book/ledger.md`) and `research/book/FORWARD_BOOK-1.md`, summarised
    on [The book](../research/book.md).

## Active book design (version 1, 7 December 2026)

From `research/BOOK_2026-12-07.md`, `research/book/ledger.md` (v1.1) and
`research/book/FORWARD_BOOK-1.md`:

- **Weights.** Equal risk per sleeve from development-plus-validation daily standard deviations,
  using a Schäfer-Strimmer shrunk correlation matrix. **No expected-return or IC input** is used
  until 120 forward sessions exist (means are too noisy). A 20% risk cap per sleeve applies once
  five or more sleeves are admitted; same-contract orders at the same minute are netted before cost.
- **Current admission (ledger v1.1).** Out of 53 rebuilt sleeves, **only `EOM-1` (ZN, H1)** passes
  the admission rules (development Sharpe +1.25, validation +0.99). One sleeve is not yet a
  multi-sleeve book: `BOOK-1` reads `COMBO-1`'s frozen 2027 `EOM-1` sleeve as monitoring only and
  activates at the first calendar quarter start with at least two sleeves meeting the frozen joining
  rule.

## Combined backtest: COMBO-1 (complete, frozen for 2027)

`COMBO-1` (`FOMC-1`, `EOM-1`, `OFI-1b`) is complete (`research/signals/COMBO-1/codex/REPLAY.md`,
`SIZED.md`, `FORWARD.md`; full table on [Findings](../findings.md)):

- **Cap book (USD 3k gross DV01 limit):** validation USD 447 a session, Sharpe 1.06 (trade-level
  replay with 15:00 daily marks).
- **Sized book (USD 52k gross DV01 limit):** validation USD 3,730 a session, Sharpe 1.18 (at 1.5 ×
  cost: USD 3,400, Sharpe 1.07).
- **Superseded as active design:** `OFI-1b` was closed (`use: none`) on 6 December 2026 (removal or
  dual reporting to be decided before 4 January 2027), and ledger v1.1 + `FORWARD_BOOK-1.md`
  replace `COMBO-1` as the active book protocol.

## Later optimizer design (version 2, after 120 forward sessions)

The mean-variance design below (from the `ust-portfolio-optimizer` skill, originally fixed in
advance) is deferred until at least 120 forward sessions exist (`research/BOOK_2026-12-07.md`,
section 3):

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
