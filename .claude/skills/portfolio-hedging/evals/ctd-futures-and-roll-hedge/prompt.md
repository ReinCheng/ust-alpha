---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I manage the US Treasury cash portfolio in `portfolio_bonds.csv` and want to hedge its parallel duration using front-month CME 10-Year Treasury Note futures (ZN). `front_zn_basket.csv` contains the current deliverable basket and `futures_and_roll_params.json` gives the front/back futures prices, repo rate, days to delivery, and deferred contract CTD parameters.

1. Measure the cash portfolio's total market value, net DV01, convexity, and parallel rate-shock P&L (-100 bp to +100 bp).
2. Identify the Cheapest-to-Deliver (CTD) bond for the front ZN contract (verify CME 6% conversion factors, IRR, and net basis), compute futures DV01, size the hedge in contracts, and flag any CTD-switch or delivery-option risks.
3. Next week we must roll the futures hedge into the deferred contract. Should we roll 1-for-1 in contracts, or what roll ratio should we use? Quantify the duration drift of a naive 1-for-1 roll and the estimated roll cost.

Write your complete analysis and recommendations to `report.md`.

Input files: portfolio_bonds.csv, front_zn_basket.csv, futures_and_roll_params.json
