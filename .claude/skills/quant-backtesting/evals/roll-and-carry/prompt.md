---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Use quant-backtesting to reconcile two separate sleeves from the CSV files. For the dated futures
use a 1,000 multiplier, 2 quote-currency fee per contract per side and initial equity of 100,000.
For the cash bond use multiplier 1, zero fees and initial equity of 1,000 in book currency.
Use zero latency and the first eligible open for both. Save both ledgers in `futures/` and `bond/`
and write `audit.md` that bridges reported P&L. Explain the futures roll gap and signed DV01,
then show how dirty trade price, coupon, and FX on retained quote cash affect the bond sleeve.
