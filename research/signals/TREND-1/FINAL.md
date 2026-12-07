# TREND-1 · Final aggregation (Claude, 2026-12-07)

**Decision: rejected at the development gate (kill criteria 1 and 2).** Stage closed, verdict
rejected, use none. The declared holdout (2023-01..2026-11) was not run and stays unread.

## The test

Daily multi-speed trend following in the 10-year note future (ZN), with the Ultra 10-year (TN) as
the first secondary: a fixed blend of four EWMA crossover speeds (8/32 to 64/256 sessions, Carver's
EWMAC with development-only scalars), volatility-scaled position capped at +-3 units, 0.5-unit
buffer, traded at the 15:00 New York mark with a one-minute fill, USD 3k DV01 per unit, cost
`desk-v1`. Development 2010-06..2018, validation 2019-2022 (`README.md`).

## How we got here

1. Owner request 2026-12-07: study technical analysis and trend following for TY and UXY. Intraday
   bar rules had already failed (2,650 settings) because a tick costs more than the 5-60 minute
   move; at the daily horizon the question is pure predictability.
2. Pre-registered with prior development Sharpe 0-0.4 (README) and the extract cut before 2023.
3. Two independent round-1 studies (Claude agent, Codex) agree to the second decimal on every
   headline (`review_r1.md`).

## Result (ZN H1, bp a session per USD 3k DV01, desk-v1)

| Window | Net (Claude / Codex) | NW t | Sharpe | Alpha vs always-long |
|---|---|---|---|---|
| Development | +0.005 / +0.009 | 0.04 / 0.08 | about 0 | -0.051 / -0.044 |
| Validation 2019-22 | +0.347 / +0.343 | 1.73 / 1.64 | 0.86 / 0.82 | positive (+0.33) |
| Validation without 2022 | +0.286 / +0.263 | 1.30 / - | - | - |

Every speed, both Donchian breakouts, long-only, and ZT/ZF/ZB/UB/TN show the same pattern: zero in
2010-2018, positive in 2019-2022. Holm-adjusted development p = 1.00 for all secondaries.

## Kill criteria

| # | Criterion | Result |
|---|---|---|
| 1 | Development net > 0 with NW t >= 1.0 | fails (t 0.04 / 0.08) |
| 2 | Development alpha vs always-long > 0 | fails (-0.05) |
| 3 | Validation > 0 with and without 2022 | passes |
| 4 | No year above 50% of net | passes (2022 is 40%) |

## Reading

Trend in Treasury futures paid in the 2019-2022 regime of large one-way rate moves and not in the
2011-2018 range. That is the published pattern for time-series momentum in bonds (strong in long
trends, near zero in ranges), but the pre-registration judged development first, and development
shows no edge. A trend sleeve as a crisis diversifier would need its own pre-registration judged
inside the book; it is not opened.

## Files

`README.md` (pre-registration), `claude/` and `codex/` (studies, results, trials, figures),
`review_r1.md`, this file, `decision.json`.
