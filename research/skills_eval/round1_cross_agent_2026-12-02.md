# Cross-agent skill evaluation, round 1 (2026-12-02): mostly invalid, partly informative

Design: 7 skills × 1 case × 3 agents (Codex, Grok, Antigravity) × with/without the skill = 42 runs,
each in a clean workspace outside the repo (`scripts/skill_eval.py`). Graded by Claude against each
case's `graders/` assertions.

## What went wrong (harness, not skills)

| Problem | Runs affected | Fix for round 2 |
|---|---|---|
| Antigravity could not run Python (headless "command" permission auto-denied) and returned nothing | all 14 Antigravity runs | run Python through `uv run --project <repo>`, which Antigravity is allowed to use |
| Grok tried to write scripts to `/tmp` (denied) and stopped without output | 13 of 14 Grok runs | tell workers to write only inside the workspace |
| Workers read the skill (and in one Grok run the graders) from the main repository during "without skill" runs | Codex: quant-backtesting, ust-market-microstructure; Grok: at least quant-backtesting | instruct "read nothing outside this folder"; grading now checks every log for skill or grader paths and discards contaminated runs |
| Codex hit its usage limit | Codex latex-research-report (both runs) | rerun |
| The repository contract (run `make check`) was appended to tasks in folders with no Makefile | all runs (Codex ignored it) | the task tells workers to skip it |
| Grader error: the CTD assertion named `ZN_DELIV_6Y9M`, the eligible note with the *lowest* implied repo rate (3.83%) | portfolio-hedging | corrected to `ZN_DELIV_7Y9M` (4.47%, lowest net basis), checked by hand |

## Valid results: four clean Codex pairs

| Skill (case) | With skill | Without | Time with / without | Reading |
|---|---:|---:|---:|---|
| quant-alpha-research (leaky feature) | 3/3 | 3/3 | 265 s / 360 s | both catch the centred window and the false Sharpe 2.23; with the skill the report adds a perturbation causality test and break-even costs |
| quant-code-review (feature clock) | 3/3 | 2/3 | 486 s / 302 s | both find all three timing bugs; only the skill run proposes the availability assertion and a full perturbation table |
| execution-research (toxic passive markouts) | 5/5 | 4/5 | 521 s / 319 s | both reject 100% passive; only the skill run reports Newey-West uncertainty on markouts and a survival verdict |
| portfolio-hedging (CTD and roll) | 5/5 | 5/5 | 696 s / 491 s | both correct (7Y9M CTD, CTD-DV01/CF sizing, DV01-ratio roll 0.906, 1-for-1 drift −5,078 $/bp) |

Codex with the skills: 16/16 assertions; without: 14/16. The skills made Codex's answers more
complete on uncertainty and testing, at about 40% more time on three of four cases. The cases are
too easy to separate a strong model from itself on the main answer; round 2 needs harder cases.

## Not yet decided

No skill is removed on this evidence: the only clean data are four Codex pairs on easy cases. The
decision rule stays as in `PLAN.md` (keep a skill if it helps most agents, or saves time at equal
accuracy). Round 2: the same seven cases plus one harder case per skill, all three agents, with the
harness fixes above, and a contamination check in grading.
