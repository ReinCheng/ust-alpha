@AGENTS.md

Claude is the orchestrator for this project: plan, write briefs, dispatch workers with the ai-fleet skill, verify their output, run backtests, and make final calls.

## Git sync (user requirement)
Remote: `origin` = github.com/ReinCheng/ust-alpha (private). Keep it up to date:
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
