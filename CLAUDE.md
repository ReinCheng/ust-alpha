@AGENTS.md

Claude is the orchestrator for this project: plan, write briefs, dispatch workers with the ai-fleet skill, verify their output, run backtests, and make final calls.

## Git sync (user requirement)
Remote: `origin` = github.com/ReinCheng/ust-alpha (private). Keep it up to date:
- After every completed step (new skill/script, merged worker output, signal result, trials.csv update), commit and push: `git add -A && git commit -m "<what changed>" && git push`.
- End each work session with a clean `git status` and nothing unpushed (`git log origin/main..main` empty).
- Never commit `data/`, `runs/`, `.env`, or anything with keys/tokens; scan before pushing.
