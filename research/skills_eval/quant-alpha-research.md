# quant-alpha-research: evaluation record

## Iteration 1 (2026-12-02), Claude (Opus 5.5), 4 cases, with vs without the skill

Cases (simulated data with known answers, `.claude/skills/quant-alpha-research/evals/`):
decaying-panel-factor (real factor that dies after mid-2018), noise-grid-overfit (best of 200 noise
strategies), dirty-data-audit (7 duplicates, 11 look-ahead rows, stale run, +500% return, 15-day
gap), leaky-feature-backtest (centred rolling window; leaky Sharpe 2.23, causal 0.05).

| | with skill | without skill |
|---|---|---|
| assertions passed | 22/22 (100%) | 22/22 (100%) |
| mean time per task | 170 s | 99 s |
| mean tokens per task | 85k | 71k |

Reading:
- No accuracy gain for Claude on these cases: a frontier model already knows IC, Newey-West, DSR,
  PBO and the causality check. The cases do not discriminate; harder ones are needed.
- The skill cost about 70% more time and 19% more tokens (reading references, running the whole
  pipeline plus extra diagnostics).
- With the skill the answers were more uniform and auditable: gate tables, verdict labels, explicit
  trial counts and DSR sensitivity, holdout left unused and said so, deviations recorded.
- Defect found: the pipeline alone labelled the leaky rule PROMISING. Fixed: SUSPICIOUS verdict
  (IC > 0.1 or net Sharpe > 3 without a passed causality check) and a `--features-causal` flag;
  test added.
- Efficiency fix: SKILL.md now says to match the depth to the question.

Static review page (local, not committed: 16 MB with embedded inputs):
`runs/skill_evals/quant-alpha-research-iteration-1.html`.

## Next
- Iteration 2 with harder cases (overlapping horizons and persistent regressors, undisclosed trial
  counts, survivorship, label/bar misalignment) and the fixes above.
- Cross-agent runs: Codex, Grok and Antigravity on the same cases with and without the skill.
- Decision rule (PLAN.md): keep if it helps most agents or saves time at equal accuracy.
