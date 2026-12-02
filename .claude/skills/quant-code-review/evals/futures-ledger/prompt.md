---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Use quant-code-review to audit `book.py`. This is a price-quoted futures book. Positive positions
are long, DV01 is a positive magnitude per contract, and `yield_move_pct` is a change in
percentage points. The multiplier is 1,000 USD per price point per contract. The tape starts with
an open position at the first mark. The only fees in the window are 2 USD per contract on each
of the two roll fills. Use the final open-position mark. Write `review.md` with a hand ledger and
recommendations for reproducible runs and profile-driven performance work. Leave the input code
unchanged.

Input files are `book.py`, `roll_tape.csv`, `mapped_marks.csv`, and `yield_move.csv`.
