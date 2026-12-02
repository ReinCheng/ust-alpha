---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

A colleague wants to hedge a corporate bond credit sleeve using Treasury futures. They regressed `target_price` on `hedge_price` in `credit_cross_hedge_raw.csv`, saw a high R-squared, and recommended deploying a static Treasury hedge.

1. Audit `credit_cross_hedge_raw.csv` for data defects (duplicates, missing values, ordering) and explain why regressing `target_price` on `hedge_price` is invalid.
2. On the cleaned return columns (`target_ret`, `hedge_ret`), run a strictly causal walk-forward minimum-variance hedge and evaluate hedge effectiveness (variance reduction, volatility reduction, R-squared, dollar-offset, ASC 815 / IFRS 9 criteria, and tail CVaR) with an out-of-sample split starting `2022-12-05`. Issue a clear verdict.
3. Separately, using `rebalance_drift.csv` (which contains a drifting causal target hedge ratio `target_h`), compare static, periodic, and threshold-band rebalancing net of 2 bps one-way transaction cost.

Write your complete audit, tables, and verdict to `report.md`.

Input files: credit_cross_hedge_raw.csv, rebalance_drift.csv
