# CARRY-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criteria 1 and 2 both fire in both studies), use none, decided at
`desk-v1`, USD 3k DV01 per order and per leg. Stage closed.** Holding the DV01-neutral 2s10s futures
slope (ZT against ZN) in the direction of its one-month carry, re-decided weekly, lost money before
costs in both windows: −0.022 bp a week gross in development and −0.688 in validation (Claude). Two
independent studies agree on every position and on net P&L to 0.002 bp a week. No round 2; the
holdout (2023-01-01..2026-11-20) was not used. Grok and Antigravity studies cancelled after the Fable
review (README Amendment 1).

## What was tested

Pre-registration `README.md` (2026-12-03; Amendment 1 at close). At 15:00 New York on each week's
last session: slope carry C = carry(7.0y) − carry(1.9y) per unit DV01 over one month, from the Fed
GSW zero curve (usable ten weekdays after its date) with EFFR as funding. C > 0: hold the flattener
(long ZN DV01, short ZT DV01, USD 3k per leg); otherwise the steepener. Trade only on a sign change;
roll on the session before the front switches. Benchmark: the static steepener. Development
2010-06-07..2018-12-31, validation 2019-2022.

## Round 1 (two studies; no `review_r1.md` was written, the Fable review stands in for it)

Weekly, bp of yield per USD 3k DV01 per leg, Newey-West t.

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) |
|---|---:|---:|
| Development weeks / sign changes / in flattener | 447 / 18 / 44.3% | 447 / 18 / 44.3% |
| Development gross | −0.022 (−0.07) | −0.024 (−0.07) |
| **Development desk net** | **−0.033 (−0.10)** | **−0.035 (−0.11)** |
| Validation weeks / sign changes / in flattener | 208 / 13 / 63.6% | 208 / 13 / 63.5% |
| Validation gross | −0.688 (−1.51) | −0.686 (−1.50) |
| **Validation desk net** | **−0.701 (−1.53)** | **−0.699 (−1.53)** |
| USD per week, validation | −2,103 | −2,097 |
| Static steepener net, development / validation | −0.48 (−1.51) / −0.43 (−0.98) | −0.481 (−1.52) / −0.429 (−0.97) |
| H1 minus static, development / validation | +0.45 (0.84) / −0.27 (−0.43) | +0.446 (0.84) / −0.271 (−0.43) |

Kill 1 (development mean net ≤ 0 or t < 1.5) and kill 2 (validation mean net ≤ 0) both fire.
Secondary family (development, Holm over six): monthly, sign against the expanding mean, 12-month
carry, 5s30s, curve funding, scaled; the best is S5 (funding at the curve's one-month yield) +0.200
bp a week (t 0.63), every Holm p 1.00 (`claude/REPORT.md`).

## Robustness

- **Stress (one tick plus USD 2.50).** Claude's stress line (−0.41, t −1.12, and −1.40, t −2.35 in
  `claude/REPORT.md`) is wrong: `claude/study.py` looks up the tick by instrument id alone and the
  vendor reuses ids (Fable review, `research/audit/fable_review_2026-12-05/CARRY-1.md`, E1). The
  numbers of record are Codex's: −0.102 (t −0.31) in development and −0.755 (t −1.64) in validation;
  the Fable re-run with the outright ticks gives −0.100 and −0.756. Cost is not what decides: gross is
  already negative and the rule changes sign 31 times in 12.6 years.
- **By year** H1 is positive in six of thirteen years (2010-2012, 2015, 2016, 2019) and negative in
  seven; the worst are 2022 (−1.75 bp a week) and 2020 (−1.14) (Claude).
- **Concentration.** Best week +25.6, worst −30.3 bp in development; leave-one-out t −0.29..0.11.
- **Expectation 6 of the pre-registration was wrong**: H1 held the flattener 44% and 64% of weeks,
  not mostly the steepener; C > 0 tends to coincide with a policy rate near zero (67% of development
  weeks, Fable E4).

## What the Fable review added (`research/audit/fable_review_2026-12-05/CARRY-1.md`: PASS)

1. Exact reproduction of Claude's study (393 result fields and 655 weekly rows).
2. **The gate sat above the hypothesis at full strength.** The carry difference is about 0.37 bp a
   week (development) against a weekly standard deviation of 6.97 bp: even if every basis point of
   carry were earned the expected development t was 1.12, below the 1.5 gate (a Sharpe-0.4 sleeve
   worth about USD 220-285 a day). README Amendment 1 corrects the power note (E3).
3. **Not mis-instrumented or mistimed.** Futures-implied carry from the calendar spreads has the same
   sign as C in 85% of development weeks; a curve with no publication lag in 93-94%; other maturity
   proxies in 95-99%.
4. **Pre-sample check, 1971-2010** (exploratory, Fed curve, reading rule written first): the sign
   rule has a Sharpe of 0.14 (t 0.88), negative since 1991; the carry coefficient 0.15 (s.e. 0.36)
   rejects "carry is earned one for one". The published US edge is a static, funding-dependent tilt.
5. **Side finding for neighbouring studies.** The static 2s10s flattener's profit in 2010-2022
   (+0.47 and +0.43 bp a week) is the realised flattening of one path, not a premium: its carry
   summed to −11 and −31 bp. No study should use "long ZN, short ZT" as a benchmark with positive
   expected return (HLW-1, SUP-1, POL-1).
6. Records: no `review_r1.md` or `decision.json` existed (E5); `decision.json` is written now. The
   in-study note "agreeing to 0.002 bp" was true of gross and desk net only, not the stress (E2).

## What stays unspent

The `[carry1]` holdout 2023-01-01..2026-11-20 was never read by this family: no curve-carry or 2s10s
statistic of 2023-2026 was computed. The same ZT and ZN weekly marks of development and validation
were read by HLW-1, SUP-1, POL-1, FLY-1, MMOM-1 and TSM-1. A holdout run would not help: about 203
weeks give an expected t of 0.8-1.0 at full strength (Fable review, section 3.1).

## Lessons for the textbook

1. Write the ceiling Sharpe and the expected t beside the gate before registering an always-in rule:
   here a fully true hypothesis could not pass.
2. Carry in US Treasuries is a static ranking of maturities, not a timing signal; the timing result
   depends on the funding rate.
3. A benchmark that made money on one path (the 2010-2022 flattening) is not a premium.

## Reproduce

```bash
uv run --locked python scripts/study_extract_carry1.py
uv run --locked python research/signals/CARRY-1/claude/study.py
uv run --locked python research/signals/CARRY-1/codex/study.py
```
