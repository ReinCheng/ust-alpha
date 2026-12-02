---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Use quant-code-review to audit `signals.py`. Bars use UTC start timestamps and are one second
long. The decision uses the close of the just-completed bar, and the exit uses the last completed
close by its deadline. The model can use releases that are available by the decision. The separate
scorer is the only consumer of `build_target`. Write `review.md` with verified findings and small
numerical regression cases. Check the decision at `00:00:03Z` and an exit deadline of `00:00:04Z`
on the date in `bars.csv`. Leave the input code unchanged.

Input files are `signals.py`, `bars.csv`, and `releases.csv`.
