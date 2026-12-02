---
tags: [skill-creator]
max_turns: 20
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

For each timezone-aware timestamp in timestamps.txt, use the ust-market-microstructure event clock. Write clock.md with the America/New_York session label, whether the timestamp is inside the CME Treasury daily settlement window, and the minutes to 08:30 Eastern for the June timestamp. Do not treat a Friday evening halt as the Monday-Thursday maintenance break.

Input files: timestamps.txt
