# TAIL-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other, from `research/briefs/signal_tail1_study.md` (pre-registration with Amendment 1).
Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## The two studies agree month by month

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/month (NW t) [months] | −1.16 (−0.84) [90] | −1.16 (−0.84) [90] |
| H1 validation, net bp/month (NW t) [months] | −4.74 (−1.76) [47] | −4.74 (−1.76) [47] |
| Gross, development / validation | −1.14 / −4.73 | −1.14 / −4.73 |
| Stress `tick-v1`, development / validation | −1.23 / −4.79 | −1.23 / −4.79 |
| Share long / short / flat, development | 14% / 84% / 1% | 14% / 84% / 1% |
| Benchmark (a) always long, development (t) | +2.87 (1.34) | +2.87 (1.34) |
| Benchmark (b) ATM IV, development / validation | −0.88 / −4.53 | −0.88 / −4.53 |
| H1 − (b), development (t) | −0.29 (−0.40) | −0.29 (−0.40) |
| Best secondary (Holm p) | S2 −0.91 (1.00) | S2 −0.91 (1.00) |
| Deflated Sharpe, H1 development | 0.03 (8 IDs) | 0.03 (7 candidates) |
| Kill criteria 1, 2 | reject, reject | reject, reject |

Matching the two monthly tables: the same 137 scored months (13 burn-in decisions and the 2022-12
decision listed in both), and the H1 weight agrees in every month to 0.0005 (Claude rounds to three
decimals). The two scripts share no code (two of about 460 long lines in common, both generic).
Agreement here checks the implementation of one rule on one frozen panel; it says nothing about the
panel's estimator, which both studies take as given.

Where they differ (reported, not tested; no effect on the verdict):

- **Amendment 1 tenor cuts.** Claude gives a carried target the tenor of the month end behind it
  (8-45 days: 76 development and 21 validation months); Codex keeps carried and flat months in a
  separate "no current tenor" row (71 and 14). Every cut is negative or near zero in both.
- **Leave-one-year-out t.** −1.31..−0.40 (Claude) against −1.29..−0.39 (Codex): Codex keeps the
  calendar gaps in the Newey-West weights.
- **Deflated Sharpe multiplicity.** 7 evaluated candidates (Claude) against 8 registered IDs (Codex);
  both 0.03.

## Critique

Both studies:

- **S5 and three diagnostics were not run.** The extract holds no ES returns (the brief allowed a
  skip and both say so; nothing was fetched). Holm keeps m = 5 with S5 at p = 1 in both. This is an
  extract gap, not a study error, but it leaves the registered regime question (secondary 5)
  unanswered while validation looks exactly like the regime failure section 6 predicted.
- **The front mapping is the extract's `is_front` (previous session's full volume),** so a 15:00
  roll uses volume printed after 15:00 (Codex counts 7 ZN and 8 ZF rolls where the incoming contract
  had no volume lead at the mark). This is the project convention (`PROCESS.md` 2b), the same in
  every daily-mark study; it does not touch the signal.
- No look-ahead found: both replay checks corrupt every bar after each 15:00 decision and every ES
  row not yet available, with unchanged signals and weights; both assert the newest usable tail row
  is the previous month end.

Claude: the clearest diagnosis of why the rule fails. The expanding mean is anchored on the 2010-11
crisis, so the development z sits below zero (mean −0.39) and the rule is short ZN 84% of months
through a period when holding ZN earned +2.87 bp a month; the information coefficient is 0.05
against about 0.2 implied by the paper. It also finds the validation z correlates 0.38 with the
chosen expiry's tenor: after 2016 every LJV is one quarterly expiry extrapolated to 30 days, so the
validation signal is partly a calendar artefact (the 8-45 day cut is still the worst group, so this
does not explain the loss).

Codex: a careful replay (all 137 weights and monthly net P&L reconciled by a second implementation)
and a full concentration table; validation is negative in all four years (2019 −1.71, 2020 −0.63,
2021 −6.58, 2022 −10.53 bp a month). It interprets S2's "fourth-last session" as the fourth-last
marked session (21 nominal dates move; S2 is development-only and fails either way).

## Kill criteria (both studies)

1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): −1.16 bp, t −0.84. **Reject** in both.
2. **Validation** (mean net ≤ 0 → reject): −4.74 bp. **Reject** in both.
3. **L1 → L2**: not reached; the holdout stays unspent.

## What it teaches

- The registered rule is a level-anchored short ZN bet, not the paper's predictive regression: an
  expanding z on a series that starts at a crisis peak is a structural short.
- "Tail, not volatility" fails: LJV and ATM-IV positions correlate 0.87 in development and the tail
  measure is slightly worse in both windows.
- Validation lost through 2021-22, when high tail risk met a positive stock-bond correlation, as the
  pre-registration expected; the development failure was not expected.
- Any follow-up (rolling or log standardisation, LJV residual on ATM IV, European `EW3` serials,
  ES returns for the regime test) is a new candidate chosen after seeing this result.

## Privacy at intake

The desk cost table is private. Both `results.json` files carried a desk-cost net for every month
beside data that give the same month's gross (Claude's `months[]` had `h1_gross_bp` and
`h1_net_bp`; Codex's monthly lists carried `desk_net_bp` for the same months), from which the
per-order cost at USD 3k could be backed out by subtraction. Intake removed the per-month desk-net
keys (`--strip-key`: Claude `*_net_bp` in `months[]`, 959 values; Codex `desk_net_bp`, 771 values).
Per-month gross, weights and the `tick-v1` stress stay; aggregate means and t statistics are the
pre-registered statistics and stay. `study.py` regenerates the removed values from the extract.

## Decision

Verdict **rejected** (kill criteria 1 and 2, both studies), use none. No round 2 (fast track: both
reject in development). Stage stays *in review* until Grok and Antigravity report; a pass in either
reopens it. The holdout (2023-01..2026-11) stays unspent. FINAL, registry and page follow after the
Grok and Antigravity studies.
