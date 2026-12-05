# VVR-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month per unit (NW t) [months] | +0.953 (1.03) [90] | +0.995 (1.12) [89] |
| H1 validation, net (NW t) [months] | +1.414 (0.64) [48] | +1.248 (0.58) [48] |
| Kill criteria 1 and 2 | reject, pass | reject, pass |

The 0.04-0.17 bp differences come from the first tranche month (Codex scores one more month) and the handling of seven unmarked month ends. Neither changes a verdict.

## What it teaches

- **Volume adds nothing.** The same rule on equity volatility alone did as well or better in development (+1.16 bp a month against +1.00, Claude; volume cost 0.34 bp, Codex). The paper's point, that volatility *relative to volume* matters, does not survive in ES futures.
- Validation is positive only because of 2022 (without it +0.14 bp, Codex; without March 2022 +0.20, Claude).
- As registered, the test had little power (an expected t near 0.5); the rejection does not refute the paper's stock-level result.
- Data note: before 2015-11-20 ES outright volume may include some spread volume (MDP 2); it cannot be measured in the extract.

## Decision

Verdict **rejected** (kill criterion 1, both studies), use none. Stage stays *in review* until Grok and Antigravity report; the holdout stays unspent.
