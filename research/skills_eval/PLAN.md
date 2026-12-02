# Skill program: build, measure, keep or remove

Owner's request (2026-12-02): build a set of reusable Agent Skills with every AI agent, measure
whether each one makes Claude and each agent more effective, keep the ones that help, remove the
ones that Claude and the other agents agree do not.

## Rule applied before building anything (reuse first)
Local skills, then github.com/anthropics/skills, then skills.sh were searched on 2026-12-02:
- No existing skill for quant research, backtesting, market microstructure, execution research,
  portfolio hedging, quant code review or LaTeX reports: build our own.
- frontend-design: official Anthropic skill (Apache-2.0, SKILL.md only, no scripts, about 1.2M
  installs): reuse candidate, install only with the owner's consent after review.
- skill-finder: vercel-labs `find-skills` (MIT, SKILL.md only) tells the agent to install with
  `npx skills add ... -g -y` (no confirmation), which breaks our consent rule: write our own
  `skill-finder` that keeps its search method and adds vetting and consent.

## Who builds what (lead author; the other agents review and evaluate)

| skill | lead | scope in one line |
|---|---|---|
| quant-alpha-research | Claude | signal research workflow: data, features, statistics, OOS, costs, robustness, report |
| quant-backtesting | Codex | correct simulation: timing, fills, fees, P&L accounting, rolls, metrics, reconciliation |
| quant-code-review | Codex | review checklist + static scanner for look-ahead, numerical and trading-logic bugs |
| execution-research | Antigravity | passive vs aggressive, markouts, fill probability, implementation shortfall, schedules |
| portfolio-hedging | Antigravity | DV01, key rates, PCA, futures hedge ratios (CTD), min-variance and cross hedges |
| ust-market-microstructure | Grok | US Treasury cash and futures market structure, venues, sessions, events, conventions |
| latex-research-report | Grok | LaTeX research reports: templates, tables from results, figures, build |
| frontend-design | (reuse official) | website and page design; evaluated on our MkDocs site |
| skill-finder | Claude | find, vet and (with consent) adopt skills; reuse > improve > create |

kdb-q-expert is excluded (owner).

## How each skill is built
Agent Skills standard: `SKILL.md` (workflow, under 500 lines, a description with triggers in
English and Chinese), `scripts/` (deterministic calculations, tested), `references/` (knowledge),
`assets/` (templates), `tests/` (pytest, simulated data), `evals/` (3 cases with simulated inputs
and graders in the skill-creator format). `quant-alpha-research` is the model to copy.

## How each skill is measured
For every skill and every agent (Claude, Codex, Grok, Antigravity):
1. Run the skill's eval cases twice, with the skill and without it, from the same prompt and data.
2. Grade each assertion (pass/fail with evidence), record time and tokens where available.
3. Benchmark: pass rate with vs without, time and tokens with vs without.
4. Each agent also writes a short verdict: did the skill help it, and what would make it better.

Decision: **keep** if the with-skill pass rate is higher for most agents (or equal with clearly less
time/tokens); **improve and re-test** if mixed; **remove** if Claude's evaluation and the other
agents' evaluations agree it does not help. Results: `research/skills_eval/<skill>.md`.
