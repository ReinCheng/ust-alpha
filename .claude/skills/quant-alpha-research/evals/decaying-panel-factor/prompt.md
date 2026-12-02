---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I built a daily stock-selection factor and tuned it on 2013-2017 data. factor_panel.csv has one row per date and stock: date, asset, signal (known at the close of date), fwd_ret (the next day's return, decimal). Is this factor real, and would it make money after costs of about 5 bps per side? Use 2018-2019 as the out-of-sample check. Put your findings in report.md.

Input files: factor_panel.csv
