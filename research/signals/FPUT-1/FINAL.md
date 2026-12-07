# FPUT-1 · Final aggregation (Claude, 2026-12-07)

**Decision: H1 `rejected` at the development gate (round 1). The holdout (2022-01-01..2026-08-20)
was not run and stays unread.** Stage closed, verdict rejected, use none.

## The rule

After a 20-session S&P 500 futures drawdown with z < −1.5 against its trailing year, buy the front
2-year future (ZT) at the 15:00 New York mark and hold it for 60 Treasury sessions, one position at
a time, at USD 3k DV01 per order with the desk cost (README sections 1-5). Mechanism: money markets
learn the Fed's reaction function slowly, so the front end keeps rallying after an equity drawdown
(Gemini Deep Research #29 rule 3; Grok's slow-sleeve cards ranked it first).

## Two independent builds agree

| Window | Trades | Mean net yield bp a trade (Claude / Codex) | Simple t | Daily NW t (lag 20) | Gate |
|---|---|---|---|---|---|
| Development 2010-06..2017 | 12 | +4.74 / +4.74 | 0.83 | 0.85 | **fail** (needs t >= 1.0) |
| Validation 2018-2021 | 5 | +9.24 / +9.32 | 0.51 | 0.66 | pass (mean > 0) |

- 17 trades in each build; 16 identical to three decimals. The 2018-10-11 trade differs by 0.39 bp
  because one ZT mark was missing: Claude took the earlier bar (PROCESS 2b C1), Codex the next print
  up to 15:03. The verdict does not depend on it.
- Development earns what holding ZT earns anyway: the unconditional 60-session hold makes +4.43 bp
  (+2.89 bp on sessions where z is defined). The drawdown adds 0.3-1.9 bp, a tenth of the 14 bp the
  test can detect (README section 4).
- Validation rests on one trade (2020-02-25, +58.17 bp; without it −2.99 bp), and 91% of its gross
  falls inside FOMC-1 windows, which another sleeve already trades.
- Every sensitivity (one bar later, re-entry on an exit day, counting every session) leaves the
  development NW t between 0.83 and 0.85.

## What the secondaries say (reported, never deciding)

- ZF, same trigger: development +9.42 bp (NW t 0.93), validation +16.66 (NW t 1.11).
- SR3 strip, 3rd-6th contracts, from 2018-06: four validation trades, +35.21 bp (NW t 1.43). Codex
  could price only one of the four SR3 trades from the front-only roll marks, so this row rests on
  Claude's build alone.
- Across the four trades all three share, SR3 > ZF > ZT in yield bp. That order fits the mechanism
  (the policy-path segment moves most), and the zero lower bound explains the flat ZT in 2011-15.
  It is a pattern seen after the result on four trades, mostly 2020. A test of the policy-path
  segment would be a new registration with its own holdout, not a rescue of FPUT-1.

## Lessons

1. The pre-registration was honest about power (about 12 development trades, MDE about 14 bp), and
   the result is what low power predicts: a mean the size of the drift with t below 1.
2. Slow, one-trade-a-quarter sleeves cannot be validated on 15 years of history. They add to a book
   only if the mechanism is strong; this one did not show it in development.
3. The README lacked the counterparty and power-gate card fields required since 2026-12-06; future
   slow-sleeve cards must carry them.

## Files

`README.md` (pre-registration) · `claude/` (REPORT, fput1.py, tests, trades, results) · `codex/`
(same) · `decision.json`.
