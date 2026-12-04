# INTL-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other. Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/week per unit (NW t) [weeks] | −0.072 (−0.23) [447] | −0.085 (−0.27) [447] |
| H1 validation, net (NW t) [weeks] | +0.692 (1.43) [208] | +0.693 (1.43) [208] |
| Mean abs. weight; long share (dev) | 0.584; 61% | 0.585; 61% |
| Kill criterion 1 | reject | reject |

The studies agree to 0.001 bp in validation and 0.013 bp in development.

## What it teaches

- **The paper replicates in its own sample, not in ours.** Claude's study reruns Kim and Ochoa's
  regression with same-date US and foreign yields: 2000-2019 beta −2.05 (NW t −3.0), close to the
  paper's −1.67 (t −2.54); over 2010-2018 alone −0.72 (t −0.9).
- **A timing mismatch inflates the in-sample fit.** The registered tradable version pairs a GSW US
  yield about two weeks old (its publication lag) with foreign yields one day old; that doubles the
  fitted beta and quadruples R-squared without being earnable. It is not look-ahead (the causality
  check passes), but it means the forecast is partly a stale-data artefact.
- **Validation is better (t 1.43, and +0.97 bp over the matched long benchmark, t 1.70), all outside
  event hours, as the paper finds.** It is after the paper's sample. It does not rescue the rule:
  development decides, and validation can only veto.
- H1's position correlates 0.65-0.78 with US yields against their own history (a CYCLE-1-style level
  bet, which CYCLE-1 showed does not pay after 2010). S4 (Germany and UK only) has t 1.63 but is long
  99% of weeks: a duration bet.

## Possible follow-up (not queued; needs its own registration)

The same question with a same-day US 10-year from ZN (or a daily curve without a publication lag)
paired with same-day foreign closes; the development window would then be fresh only if the
pre-registration fixes the rule before any statistic of the new pairing is computed. Recorded here
because validation was the strongest of today's rejected studies.

## Decision

Verdict **rejected** (kill criterion 1, both studies), use none. Not raised to L2. Stage stays *in
review* until Grok and Antigravity report; the holdout stays unspent.
