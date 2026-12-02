---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

We have two tasks before trusting a new Treasury futures execution pipeline (tick size 0.015625). First, audit fills_dirty.csv and quotes_dirty.csv before computing any TCA: list every blocking and warning data defect with counts, and state whether TCA should proceed or block. Second, run a causal FIFO queue-position simulation on the clean tables lob_orders.csv, lob_quotes.csv, and lob_trades.csv (30s markout, cancel fallback) and compare filled versus missed orders and passive posting versus immediate aggressive crossing. Write all findings to report.md.

Input files: fills_dirty.csv, quotes_dirty.csv, lob_orders.csv, lob_quotes.csv, lob_trades.csv
