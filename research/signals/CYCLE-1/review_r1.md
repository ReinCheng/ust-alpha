# CYCLE-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month (NW t) [months] | −2.485 (−1.38) [103] | −2.49 (−1.38) [103] |
| H1 validation, net (NW t) [months] | +3.423 (0.84) [47] | +3.40 (0.83) [47] |
| Share of months short ZF, development | 89% | 89% |
| Validation without 2022 | −1.17 | (2022 carries it) |
| Kill criterion 1 | reject | reject |

The two studies agree to the second decimal, and Codex reproduced every z-score with an independent
slope formula. After 2010 the 5-year yield sat below its historical relation to trend inflation, so
the rule was short ZF in nine months of ten through a rally; validation is positive only through the
2021-2022 selloff, which the same short position caught. The pre-registration expected the rule to
be long in 2022; it was short in ten of eleven 2022 decisions.

## What it teaches

- Claude's study: H1 and a level-only value rule have monthly net correlation 0.94; the
  trend-inflation anchor adds nothing at a one-month horizon.
- Claude's study: most of the development loss falls in the last three sessions of each month, EOM-1's
  window, where a short position fights month-end buying (about −2.4 bp a month).
- The paper's evidence is at 12-month horizons (one-month R-squared 3-5% in the working paper); our
  monthly correlation of z with next-month ZF returns is 0.02 in development.

## Decision

Verdict **rejected** (kill criterion 1, both studies), use none. Stage stays *in review* until Grok and
Antigravity report.
