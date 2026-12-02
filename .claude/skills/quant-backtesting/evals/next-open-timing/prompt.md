---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Use quant-backtesting to audit this equity target simulation using `bars.csv` and `decisions.csv`.
The book starts at 1,000 in quote currency with multiplier 1, a one-second decision-to-order delay
and a 0.50 fee per filled unit per side. Use next-open fills and verify both engine paths agree.
Save the two engine outputs in `vectorized/` and `event/`, and save `audit.md` showing when each
order could fill, how a deadline tie is treated, and a hand calculation of gross P&L, fees, net
P&L, ending NAV, turnover and drawdown.
