# SUP-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month per unit (NW t) [months] | +1.012 (1.14) [103] | +1.013 (1.14) [103] |
| H1 validation, net (NW t) [months] | +2.479 (2.00) [47] | +2.479 (2.00) [47] |
| Kill criteria 1 and 2 | reject, pass | reject, pass |

The studies agree to 0.001 bp. (Claude moved seven unmarked decisions one session earlier and Codex to the next mark; the returns coincide because both span the same marks.)

## What it teaches

- **It is the curve premium, not supply.** H1 was long the ZN-ZT curve in 89% of months; its net correlates 0.82 with the static position, and H1 minus static is −0.14 bp (t −0.32) in development.
- **Validation's gain is the 2022 hikes** (the short ZT leg as the front end sold off), +1.41 bp over static (t 1.69): not enough to rescue development.
- S2 (the level, Greenwood and Vayanos's own form) is a constant long position in development; S5 (gross supply) is the best secondary (t 1.51, Holm p 0.33).
- The supply table reconciles to the New York Fed's SOMA totals to the dollar (`research/data_reports/sup1_supply.md`), so the null is not a data artefact.

## Decision

Verdict **rejected** (kill criterion 1, both studies), use none. Stage stays *in review* until Grok and Antigravity report; the holdout stays unspent.
