---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Use quant-backtesting on `training.csv` and `bars.csv`. Retrain a rolling historical-mean model
of `label` with three candidate train rows, two test rows per fit, and a one-row gap. Train on
labels available strictly before the cutoffs and save `forecasts.csv` with the training audit.

At each fold's first forecast, use its value as the absolute share target for one equity sleeve.
Use a buy limit of 99 for the first fold and VWAP with a 25% bar-volume cap for the next two.
Flatten at the final bar's open. The book starts at 1,000 with no latency, fees, or adverse price
adjustments. Run limit miss rates of 0% and 100% with identical target decisions. Save the order
and ledger files in `baseline/` and `stressed/` and summarize the result and its assumptions in
`audit.md`.
