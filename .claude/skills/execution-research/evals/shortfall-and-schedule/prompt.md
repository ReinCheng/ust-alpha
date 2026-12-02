---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Our execution report claims fills are healthy because average fill prices are close to interval VWAP, yet live portfolio returns lag our paper backtest by roughly 9 bps per trade. First, decompose implementation shortfall across parent_orders.csv and child_fills.csv in bps (reconciling delay cost, arrival execution cost, opportunity cost on unfilled quantity, and explicit fees, plus permanent vs temporary impact or spread vs drift). Second, for a new 5,000-unit parent order over horizon T=1.0 with sigma=0.03, gamma=1e-7, eta=2e-6, risk aversion lambda=1e-3, and expected intraday volumes in volume_profile.csv, compare TWAP, VWAP, 15% POV, and discrete Almgren-Chriss. Put the findings and recommendation in report.md.

Input files: parent_orders.csv, child_fills.csv, volume_profile.csv
