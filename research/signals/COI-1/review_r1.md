# COI-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month per unit (NW t) [months] | +2.665 (2.28) [103] | +2.667 (2.28) [103] |
| H1 validation, net (NW t) [months] | −6.324 (−2.06) [47] | −6.324 (−2.06) [47] |
| Kill criteria 1 and 2 | pass, reject | pass, reject |

The two studies agree to 0.002 bp; both deferred seven unmarked month ends to the next mark (C1: an unmarked session is skipped and the next return spans it).

## What it teaches

- **Development passes, validation fails hard.** The rule shorts ZN when commodity open interest grows fast. Open interest did not grow fast in 2021-2022, so H1 was long ZN in all eleven scored 2022 months and lost through the bond selloff. Without the worst validation month it still loses 5.0 bp a month.
- **Prices beat open interest after 2018.** The same rule on the 12-month commodity return earned +6.07 bp a month in validation (t 2.21, Claude); H1 trailed it by 12.4 bp a month. Hong and Yogo's finding that open interest drives out returns (1966-2008) does not hold in 2019-2022.
- S6 (energy and metals only) had Holm p 0.047 in development (Claude), a development-only result that cannot change the verdict.
- A lesson for the queue: a slow macro predictor can pass 2010-2018 and then fail on the 2022 inflation shock; validation with 2022 in it is a real test, not a formality.

## Decision

Verdict **rejected** (kill criterion 2, both studies), use none. Stage stays *in review* until Grok and Antigravity report; the holdout stays unspent.
