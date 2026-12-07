# Red-team brief: <ID> (role: <you>, red team)

You are the red team for signal <ID> (`research/signals/PROCESS.md` section 3). The researchers'
studies are in `research/signals/<ID>/` (README.md is the pre-registration; claude/, codex/ and any
other study folders hold their code, REPORT.md and results.json; review_*.md are Claude's reviews).
You may read all of them. Your job is **not** to estimate the effect again. It is to find what the
studies share that could be wrong, so that a common-mode error cannot pass as agreement.

Write only inside `research/signals/<ID>/<you>_redteam/`:
- `redteam.md` (required): findings first, ranked by how much each could change the verdict. For
  every finding: what you checked, the exact file and line or the computation, what you found, and
  how much it moves the development or validation net mean or t (a number, or "not measurable").
  End with a table of every check you ran, including the ones that found nothing.
- `checks.py` (optional): code for the checks, runnable as `.venv/bin/python checks.py`, reading data
  only through the study's reader (`ustalpha.studies.<key>` via `USTALPHA_DATA_DIR`).
- `results.json` (optional): aggregate numbers only.

Attack at least these (PROCESS.md section 3 and 2c):
1. **DV01 and duration proxy**: how each study sizes and hedges legs; whether a fixed or stale DV01
   leaves level exposure; regress the trade P&L on the same-window change of the 10-year yield and
   report the beta and the P&L left after removing it.
2. **Roll and session boundaries**: any trade that spans a roll, a session break, a holiday or a
   half day; contract choice on roll days.
3. **Concentration**: share of the development net from the best day, best five days and best
   year; the result without each calendar year.
4. **Overlap with live sleeves**: days shared with FOMC-1, EOM-1, EQS-1, OPS-1; the correlation of
   daily P&L on joint days.
5. **Data errors**: missing bars, stale prints, duplicated or misdated events, calendar sources.
6. **Cost at the trading minute**: is the minute traded unusually wide or thin (event minute,
   close, open)? Use the listed tick and the study's own volume or spread fields; never the private
   desk cost table (you cannot read it and must not ask for it).
7. **Shared assumptions in the pre-registration** that every study copied (sign, timing, event
   list, sample split) and whether the source paper supports them.

No web access in this run (a fetch ends the run): cite only sources already in the repo
(`research/lit/`, the README's references). Do not create scratch or probe files (you cannot delete them in a headless run); put every check in
`checks.py`. Tools: read files directly and run checks with `.venv/bin/python`; do not run `git` (headless runs refuse it; the
history you need is in the study folders and `research/trials.csv`).

Never: run or read any holdout window (the extract does not contain it; do not look for it
elsewhere), write outside your folder, touch `data/private`, `.env` or credentials, publish per-row
price levels (returns in bp are fine), or invent citations. Cite sources with URLs.
Finish with `make format && make check` passing for your folder.
