# The research team

| Researcher | Model | Effort | Role |
|---|---|---|---|
| **Claude** | Claude Opus 5.5 | - | Owns the repository and this site; writes pre-registrations; runs its own study; critiques every study; aggregates; runs the holdout; makes the final calls |
| **Codex** | GPT-6.2-Sol | xhigh; **max** for signal research | Independent studies; most of the library code (reviewed by Claude before merge) |
| **Grok** | Grok 4.7 | high; **xhigh** (its highest) for signal research | Independent studies; strongest on market structure, funding and desk practice |
| **Gemini** | Gemini 4 Neon High; **Neon xhigh** for signal research | set by model | Independent studies; data engineering and reproducibility reviews |

Workers run headless through the fleet tool (`.claude/skills/ai-fleet`), read-only unless a task
needs edits; edits go through `make check` (lint, strict typing, tests) and Claude's review. Each
worker has a standing memory of its past mistakes (`.agents/memory/`).

## Citation scorecard (idea hunt)

Every source each researcher cited was fetched and its quote checked; this is the running record.

--8<-- "_gen/scorecard.md"
