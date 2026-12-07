# What every study must deliver (included in every study brief from 2026-12-07)

Binding source: `research/signals/PROCESS.md` sections 2, 2c, 3 and 9. This page is the worker's
checklist. It describes; only the pre-registration's kill criteria decide.

## Before you compute anything
- Read the card fields **counterparty, expression, power gate, regimes and execution** in the
  pre-registration. If you think the counterparty story is wrong, or the power gate fails on our
  data, say so in REPORT section (e) before the results.
- Write the **pre-mortem** in your REPORT's first section: in which years and under which conditions
  should this rule lose money, if the mechanism is right? Then check it.

## Your role
- **Mechanism researcher (Claude):** sections 1, 3, 4, 5 below in depth; the mechanism's
  fingerprints (monotonic across tenors? larger with size? absent on placebo dates?).
- **Implementation researcher (Codex):** the registered rule exactly, the pure trade function the
  holdout will call, costs and stress, section 6 in depth.
- **Red team (Grok or Antigravity):** do not re-estimate the effect. Attack: duration/DV01 proxy,
  roll and session boundaries, data errors, single-day concentration, overlap with live sleeves
  (FOMC-1, EOM-1, EQS-1, OPS-1), cost at the trading minute, look-ahead. Write `redteam.md`.
- **Blind replicator:** from the README and amendments alone, rebuild the frozen rule and match the
  development trades one by one.

## Deliverables beside the registered statistics (PROCESS 2c)
1. **Impulse-response figure**: mean cumulative target return from well before the signal to well
   after the exit, with bands; by regime. First figure of the report.
2. **Gross-edge register**: gross mean, gross t and gross/cost ratio for H1 and each secondary, in
   `trials.jsonl` with metric names starting `gross_` (even when net fails).
3. **Exposure**: for a pair, curve, fly or basket, the P&L's beta to the level (ZN or causal PCA1)
   and slope (PCA2), and H1 on the level-residual P&L.
4. **Concentration**: share of P&L from the best day and best event; leave-one-year-out; without the
   best 1% of trades.
5. **Regime table**: 2010-15, 2016-18, 2019-21, 2022-23 (and 2024-26 only in the holdout run).
6. **Execution sensitivity**: entry one bar later; at release, auction or fixing minutes, a cost from
   that minute's spread and depth where `bbo-1s`/`tbbo` exist; listed spread vs legged for spreads.
7. **Normalisers**: rolling or cross-sectional; any expanding-window z-score needs a reason.

## Never
Per-trade price levels, desk cost parameters, local paths or keys in any output; extra variants
beyond the registration (write them as proposals in section (e) instead).
