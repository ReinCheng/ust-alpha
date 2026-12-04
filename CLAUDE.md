@AGENTS.md

Claude is the orchestrator for this project: plan, write briefs, dispatch workers with the ai-fleet skill, verify their output, run backtests, and make final calls.

## Git sync (user requirement)
Remote: `origin` = github.com/ReinCheng/ust-alpha (public; owner decided 2026-12-03 to keep it public). Keep it up to date:
- After every completed step (new skill/script, merged worker output, signal result, trials.csv update), commit and push: `git add -A && git commit -m "<what changed>" && git push`.
- End each work session with a clean `git status` and nothing unpushed (`git log origin/main..main` empty).
- Never commit `data/`, `runs/`, `.env`, or anything with keys/tokens. `git add -A` is safe only because `.gitignore` excludes vendor data and key files and the `scan-secrets` pre-commit hook blocks API keys: never bypass hooks (`--no-verify`), and read `git status` before each commit.
- Secrets live outside the repo (`~/.config/ust-alpha/secrets.env` or the environment), because AI workers can read the whole repo.
- If a hook rewrites files, re-add and commit again with the SAME message.

## Website (user requirement)
Every finished signal study gets a notebook AND a textbook-style page on the website
(`website/signals/<id>.md`, listed in `research/signals/registry.toml`): idea, data in, every
processing step, the decision rule, costs, results, robustness, kill criteria, how we got here,
reproduce. The repo is public and the site is public (GitHub Pages, `.github/workflows/pages.yml`):
never commit or publish vendor data, keys or local paths; only methods, aggregate statistics and
charts. `make site` must pass (strict) before pushing.

## How a signal is studied (current process)
`research/signals/PROCESS.md` is binding. In short: pre-registration (`research/signals/<ID>/README.md`)
and holdout declaration (`configs/holdouts.toml`) before any result; a study extract with the holdout
physically removed (`scripts/study_extract_<id>.py`, reader `ustalpha.studies.<id>`); independent
studies by Codex, Grok, Gemini (Antigravity) and Claude in git worktrees
(`~/Desktop/ust-alpha-studies/<id>-<agent>`, briefs in `research/briefs/` and `runs/briefs/`);
review (`review_r1.md`) with shared conventions and dated amendments; round 2 (each researcher
improves once); holdout plan and script committed before one holdout run; `FINAL.md`, trials log,
registry, notebook and website page. From 2026-12-01 decisions use the desk's realized execution cost
(`ustalpha.eval.desk_cost`; parameters are private and never committed) at USD 3k DV01 per order, with
one tick + USD 2.50 as the stress. Kill criteria and verdicts are judged at USD 3k DV01 per order.
Publication (owner, 2026-12-03): desk-cost results at any order size, by-size views and the
P&L-maximising size may be public (the owner judges the desk's cost to be street-standard); the cost
table file itself (`data/private/execution_cost_desk.toml`) stays uncommitted.

## Python and style
Python 3.15 with uv; dependencies at current releases (floors in `pyproject.toml`, upgraded
2026-12-02 with `uv lock --upgrade`). Every agent writes modern code per `CONTRIBUTING.md` 2a;
skills live in `.claude/skills/` (`.agents/skills` is a symlink to it).

## Fleet roles
Claude orchestrates and keeps every AI busy in its lane: Codex codes and manages data; Grok searches
the web and X for ideas and runs studies; Gemini (Antigravity CLI) reviews and verifies with long
context; the Gemini desktop app runs Deep Research (always confirm its research plan before it
starts). Model floors and flags: `.claude/skills/ai-fleet/SKILL.md`.

## Current state (keep updated; context is finite)
- Research order and why: `research/signals/QUEUE.md`. Status of every signal: `research/signals/registry.toml`.
- The owner's target: an annual Sharpe of 2-3 earning about USD 3k a day on USD 3k of risk.
- Where things stand (2026-12-02): synthesis `research/CONCLUSIONS.md` and the website Findings page;
  peer review `research/peer_review/` (PLAN, STATUS, referee reports, responses). Verdicts: FOMC-1 H1
  validated (thin); EOM-1, OFI-1b, AUC-1, GK-112C watch; GK-112, ZQ-1, SEAS-1, CRV-1, REF-1, XA-1,
  SEAS-2 rejected. Working papers 1-11, each refereed and revised (WP10-11 referees still to assign).
  Baskets are judged with every leg at USD 3k DV01 per order. Survivors combine to about
  USD 600 a day at Sharpe about 1.1: breadth is the route (next: STIR-1 funding basis, Gemini Deep
  Research #12 and #13).
- 2026-12-03: VOL-1 (option skew) H1 rejected by three studies (Grok and Antigravity queued);
  CARRY-1 (2s10s carry) pre-registered, first study rejects, Codex study running; COMBO-1 panel
  part 1 done (survivors uncorrelated), part 2 adds OFI-1b; Gemini DR#16 on combining weak signals
  (`research/lit/gemini_app/combining_2026-12-03.md`): equal risk on shrunk correlations, breadth
  over weighting. Candidate queue: `research/signals/QUEUE_proposal_2026-12-03.md`.
- Studies between pre-registration and FINAL are listed in `research/signals/in_study.toml` (shown
  on Home and Papers as "Studies in progress", with Chinese fields); move a study to
  `registry.toml` when its FINAL and page are written. Home page is styled as a paper's first page
  (owner, 2026-12-03: minimal, academic); keep it that way. Every English page has a Chinese
  counterpart in `website_zh/` (`make site` reports stale ones: update them in the same commit).
- Skill evaluations: `research/skills_eval/` (run with `scripts/skill_eval.py`; always run its
  `contamination` check before grading).
- Claude keeps a fuller checkpoint (running jobs, schedules, pending questions) in its own memory and
  updates both at every milestone.
