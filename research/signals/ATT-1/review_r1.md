# ATT-1 · Review of round 1 (Claude, 2026-12-03)

Two of four studies are in (Claude, Codex); Grok and Antigravity follow when their quotas return.

## Agreement

| per trade, bp | Claude | Codex |
|---|---|---|
| H1 fade high attention, development | +0.66 (t 0.48), 42 trades | +0.28 (t 0.21), 43 |
| H1 validation | −2.72 (t −1.45) | −2.72 (t −1.45) |
| H2 follow low attention, development | −2.79 (t −1.90) | −2.65 (t −1.80) |
| H2 validation | −0.96 | −0.76 |

Both reject H1 and H2. The development difference in H1 is one trade (2011-09-14, −15.6 bp, in
Codex's sample, not in Claude's: Codex's attention baseline admits it). Both find the same two
facts: high-attention moves kept going in 2022-2024 (H1 loses), and low-attention moves partly
reverse (H2 loses), the opposite of the working paper's drift.

## Convention C1

Attention baseline: the previous 20 sessions with no 08:30 BLS release of any type (including import
prices and ECI), each with a positive 06:00-08:25 volume; an event needs all 20. Both studies report
H1 and H2 under C1.

## Round 2 (Amendment 1, fixed now)

At most ten variants per researcher, declared before scoring, picked on development; the pick
reaches the holdout only if development net > 0 with NW t ≥ 1.5 and validation net > 0. Allowed
directions: a fade of large release-day moves regardless of attention (the reversal the two primary
rules both point at), with attention only as a filter; entry T+1 or T+2 at 15:00, exit T+3 to T+5;
a regime condition known at entry (the federal funds target range moved in the previous six
months, or not); CPI and payrolls separately; ZN, ZF, ZB. No consensus-forecast data (not held).

## Expectation

A general reversal of large moves would contradict the inflation-era evidence (moves persisted);
any pick will be fragile and regime-dependent, and the holdout (2024-01..2025-07) falls in the
post-2024 low-sensitivity regime.

## Correction (2026-12-06, at close)

The Fable review (`research/audit/fable_review_2026-12-05/ATT-1.md`, section 2, items 2-3) found
that the H1 development difference is not caused by Codex's attention baseline: attention on
2011-09-14 is identical in both studies (1.306 against a cut of 1.246). Claude's script drops the
three events without a 20-morning baseline before computing the expanding median of |S|, against
README 1.3 ("all earlier events"); Codex's reading is the literal one, so the H1 development number
of record is Codex's +0.28 (t 0.21) (`codex/REPORT.md`). Convention C1 changed nothing. "2022-2024"
above means 2022-03..2023-12 (the extract ends 2023-12-29).
