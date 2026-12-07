# HLW-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criterion 1 in both studies), use none, decided at `desk-v1`, USD 3k DV01
per order and per leg. Stage closed.** A DV01-neutral ZT-ZN flattener after the 2-year rose over six
months (steepener after it fell), re-decided monthly, loses before costs in 2010-2018: net −0.60 bp
of yield a month (NW t −0.43, Claude) and −0.333 (t −0.22, Codex), and trails simply holding the
flattener by about 2.9 bp a month. The faithful forms of Hanson, Lucca and Wright's rule fail too,
and in the paper's own data the timing effect is a 2000-2009 result. No round 2. The holdout
(2023-01..2026-11) was not used.

## What was tested

Pre-registration `README.md` (2026-12-04, L2, fast track; Amendment 1 at close). ΔL = the ZT-implied
change in the 2-year yield over the last 126 sessions (−Σ ZT daily returns, yield bp). On the 10th
trading session of each month at 15:00 New York: flattener (long ZN DV01, short ZT DV01, USD 3k per
leg) if ΔL > 0, steepener if ΔL < 0; hold to the next decision. Benchmark: the static flattener.
Development 2010-06-07..2018-12-31 (decisions from 2010-12), validation 2019-2022; data from the
CARRY-1 extract.

## Round 1 (`review_r1.md`, with its correction of 2026-12-06)

Monthly desk net at USD 3k DV01 per leg, bp of yield (NW t) [months].

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---|---|
| H1 development | −0.60 (−0.43) [97] | −0.333 (−0.22) [91] |
| H1 development, gross | −0.55 (−0.39) | −0.279 |
| H1 validation | +0.23 (0.12) [48] | +2.442 (1.59) [47, 6 flat; not the registered rule] |
| Share of development months in the flattener | 34% | 32% |
| Static flattener, development | +2.29 (1.73) | +2.552 (1.80) |
| H1 minus static, development | −2.89 (−1.21) | −2.884 (−1.13) |
| S6 impulse rule, development per trade | +1.39 (1.08) [55 trades] | +1.391 (1.08) [55] |

Kill 1 fires in both. Claude's H1 is about USD −1,794 a month in development. Seven secondaries (look-backs 21,
63, 252; ZF long leg; scaled; the impulse rule; the GSW 1-year): smallest Holm p 0.98 (Claude) and
0.976 (Codex). Codex keeps missing marks inside the 126-session window, which leaves H1 flat from
March to August 2020; its validation figure is not a second estimate.

## Robustness

- **Stress (one tick plus USD 2.50 per leg).** Claude's stress line (−2.52, t −1.52, development;
  −2.80, t −1.21, validation in `claude/REPORT.md`) is wrong: `claude/study.py:146-152` looks the
  tick up by instrument id alone and the vendor reuses ids, so another product's tick is used in
  1,262 (ZT), 1,962 (ZF) and 929 (ZN) of 3,141 sessions (Fable review, `research/audit/fable_review_2026-12-05/HLW-1.md`,
  section 2, item 1). With the contract's own tick the review finds −0.92 in development and +0.03 in
  validation; the impulse rule +0.64 a trade (t 0.49), not −4.58. Codex: −0.564 in development (a
  little low: it uses today's ZT tick for every date) and +2.243 in validation on its coverage. Cost
  is 0.05 bp a month; the rule loses before costs.
- **Signs and legs** checked against the Fed's zero curve: ZN against the 7-year zero correlates
  0.995, ZT against the 2-year 0.98-0.99 (Fable review).
- **Decision day.** Days 1, 5, 15, 20 and the last give development t between −1.4 and +0.5.

## What the Fable review added (`research/audit/fable_review_2026-12-05/HLW-1.md`: PASS)

1. Exact re-runs of both studies (718 and 4,957 fields) and an independent rebuild to 0.0005 bp.
2. **The test was weaker than registered.** The paper's Table A.9 rows are swapped: the sign rule's
   six-month Sharpe in the paper's sample is 0.43, not 0.63; and the registered ΔL had the wrong sign
   against the true 2-year change in 41 of 97 development months (README Amendment 1).
3. **Faithful forms fail.** The GSW 2-year sign, the paper's linear rule with the 2-year or the
   paper's own 1-year short rate: best development t 1.27, timing value over the static flattener
   zero or negative every time.
4. **The source effect ended before our sample.** On the paper's own construction the linear rule's
   timing t is 2.4 in 2000-2009 and 0.6 in 2010-2019. The mechanism, a long end that gives back after
   short rates rise, has the wrong sign after 2010 (the 10-year bond's one-month return after a
   short-rate rise goes from +0.33 in the paper to −1.36, t −2.8, in 2010-2022).
5. **What paid in 2020 and 2022 was the 2-year continuing to move**: front-end momentum, the TSM-1
   question, already closed.
6. **The static flattener's profit is not a premium** (see also the CARRY-1 Fable review): it is the
   realised flattening of 2010-2022, and a benchmark rather than a signal.

## What stays unspent

The `[hlw1]` holdout 2023-01-01..2026-11-20 was never run. No curve statistic of 2023-2026 was
computed; one related number exists (FOMC-1's holdout published ZN's meeting-window return by the
sign of ZT's 20-session return). With 47 months its expected t at a realistic Sharpe of 0.2-0.4 is
0.4-0.8: no rule has earned it and a run would mean little.

## Lessons for the textbook

1. Check that the registered signal measures what the paper measures: chained futures returns carry
   roll-down, so "the ZT-implied 2-year change" is not the 2-year yield change.
2. Re-derive a headline table from the paper's own data before using it for power: here two rows
   were swapped.
3. Split the source's sample by period: an effect that lived in 2000-2009 can be gone before the
   test window starts.

## Reproduce

```bash
uv run --locked python scripts/study_extract_carry1.py   # HLW-1 reads the CARRY-1 extract
uv run --locked python research/signals/HLW-1/claude/study.py
uv run --locked python research/signals/HLW-1/codex/study.py
```
