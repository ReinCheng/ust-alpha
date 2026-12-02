---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

returns.csv has one column, r, of simple returns. Using the latex-research-report skill, compute the per-period Sharpe ratio, Lo's iid standard error, and the 95 percent confidence interval. Write sharpe.md. State that the standard error is for the per-period ratio under iid returns, and that multiplying a monthly Sharpe ratio by the square root of 12 is not valid in general.

Input files: returns.csv
