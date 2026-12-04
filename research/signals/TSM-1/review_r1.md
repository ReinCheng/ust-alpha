# TSM-1 · Review of round 1 (Claude, 2026-12-04)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other, from `research/briefs/signal_tsm1_study.md`. Grok and Antigravity are pending in
`research/signals/pending_studies.toml`.

## Agreement

| | Codex | Claude |
|---|---|---|
| H1 development, net bp/week (NW t) [scored weeks] | −0.231 (−1.32) [378, 52% flat] | −0.412 (−1.60) [443, 0% flat] |
| H1 development, gross | −0.225 | −0.401 |
| H1 validation, net (NW t) [weeks] | +0.147 (0.45) [171] | +0.650 (0.71) [208] |
| Always long ZT, development / validation | +0.215 / −1.488 | +0.255 / −0.890 |
| H1 minus always long, development (NW t) | −0.446 (−1.37) | −0.667 (−1.97) |
| Secondary family, best development t | S1 ZF −0.19 | S4 lookback 63 +0.16 |
| Kill criterion 1 | reject | reject |

Both studies reject H1 in development, both find the loss is there before costs, both find H1 trails
simply holding ZT in development, and no secondary variant has a positive development t above 0.2.
Claude's power note: the one-sided 95% upper bound of the development mean is about +0.01 bp a
week (annual Sharpe about 0.02), so the literature's 0.3-0.8 is ruled out for this rule, not merely
undetected.

## The main difference: missing marks

Codex required every consecutive daily return inside the 21-session window, so any holiday
half-session or vendor gap without a 15:00 mark made the signal undefined: 198 of 378 development
weeks (52%) are flat. Claude skipped unmarked sessions and let the next return span them, so no week
is flat. The pre-registration ("fewer than 21 valid returns → flat") supports Claude's reading:
a session without a mark is not a missing return when the next return spans it in one contract.
Shared convention for later studies (added to the brief for Grok and Antigravity):

- **C1 (coverage).** Unmarked sessions are skipped; the next return spans them within one contract
  and counts as one of the 21. A signal is undefined only when fewer than 21 such returns exist.

The difference does not change the verdict: both coverage rules reject, with the same sign.

## Other findings worth keeping

- Validation profits sit in FOMC weeks of 2020 and 2022 (Claude: +4.71 bp in 34 FOMC weeks, −0.14
  in the rest; Codex ex-FOMC +0.23, t 0.51): policy shocks, not a steady trend. Any follow-up is an
  FOMC-conditioned question measured against FOMC-1 H1, with its own registration.
- Claude found that a tick looked up by instrument id alone can be wrong, because Databento reuses
  ids and CME reuses symbols a decade apart (ZTU0 is both 2010 and 2020). Lookups must match id,
  symbol and date. This affects only the `tick-v1` stress. CARRY-1's Claude study uses the id-only
  lookup; its stress figures are to be rechecked at CARRY-1's FINAL (its desk-cost verdict is not
  affected).
- The calendar file dates the 15 March 2020 emergency statement as 2020-03-23 (one diagnostic week).

## Decision

Verdict **rejected** (kill criterion 1, both studies), use none. No round 2 (no rule passes
development). Stage stays *in review* until Grok and Antigravity report (fast track); then FINAL,
page and registry. The holdout (2023-01..2026-11) stays unspent.
