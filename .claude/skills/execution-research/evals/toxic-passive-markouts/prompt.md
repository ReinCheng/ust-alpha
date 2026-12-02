---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

My intraday 10-year Treasury futures (TY, tick size 0.015625) strategy has an expected gross alpha of about 0.8 ticks per one-way trade. Our passive fills look cheap because they capture +0.5 ticks against fill-time mid, so I want to switch execution to 100% passive. Analyze fills.csv and quotes.csv in ticks, split passive versus aggressive markouts from 100ms out to 60s, and write report.md answering: (1) does switching to 100% passive improve execution, and (2) does the 0.8-tick signal survive realistic and 1.5x stress execution costs (assuming a 50% passive fill probability if passive-only)?

Input files: fills.csv, quotes.csv
