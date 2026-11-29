ROLE: senior engineer and quant-research lead doing a peer review of this repository (read-only).
The repo is Claude's research library for a US Treasury desk (see AGENTS.md, README.md,
CONTRIBUTING.md). Claude will verify every finding you make, then fix the agreed ones.

YOUR FOCUS (cover it first, then anything else you notice): reproducibility and data engineering: regenerating every committed artifact, generated-vs-hand-written separation, data layer and configs for the coming Databento purchase, CI, and safety of the AI-fleet scripts (permissions, secrets, what workers can touch).

What to read: README.md, AGENTS.md, CLAUDE.md, CONTRIBUTING.md, Makefile, pyproject.toml,
.github/workflows/ci.yml, .pre-commit-config.yaml, docs/, src/ustalpha/ (all), tests/ (all),
scripts/ (all), notebooks/ (skim the code cells), research/README or index files, research/ideas/README.md,
research/ideas/final/README.md, research/quicktests/, research/trials.csv, .claude/skills/*/SKILL.md,
.claude/skills/ai-fleet/scripts/*.py, .agents/memory/*.md.
Skim only (large generated or archived files; do not read them in full): research/ideas/raw/,
research/ideas/verification/, research/ideas/reviews/, research/ideas/by_horizon/, research/ideas/final/*.md,
research/briefs/idea_review_r5_*.md, research/lit/archive/.

Review questions:
1. Structure: can a new researcher find things fast? Is anything in the wrong place (code outside
   src/, logic in scripts that belongs in the library, generated files mixed with hand-written ones,
   too many top-level folders, stale or duplicated docs)? Propose a concrete target layout if needed.
2. Code quality: correctness risks, missing tests for important paths, duplicated logic, weak typing,
   fragile parsing, hidden global state, error handling.
3. Reproducibility: can every committed result be regenerated from the repo with one command per
   artifact? Are generated files clearly marked? Are random seeds, data versions and timestamps recorded?
4. Research protocol readiness for the next phase (turning the ranked ideas into factors and tests):
   what is missing (factor interface, pre-registration, backtest harness, cost model, data layer for
   the Databento purchase, trial logging)? What would you build first?
5. Safety and hygiene: secrets, .gitignore, permissions in the AI-fleet scripts, anything that could
   leak data or credentials or let a worker do more than intended.

OUTPUT (exactly; at most 25 findings, most important first; keep it compact):
## Findings
| # | severity (high/medium/low) | area | file(s):line | problem | concrete fix |
Every finding must name real paths (and lines where useful) so Claude can check it. Do not invent
files. If unsure, say "unsure" in the problem cell.
## Top 5 changes (in order)
## What is good and should stay
Read-only: do not edit files or run commands that change anything.
