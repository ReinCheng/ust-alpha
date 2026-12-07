# VOL-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (kill criterion 1: development NW t < 1.5 in all three studies), use none,
decided at `desk-v1`, USD 3k DV01 per order. Stage closed.** The 25-delta risk reversal of one-month
10-year note options (ISK = −rr25), standardised at each month-end, was used to go short ZN after
high yield skew and long after low skew for one month. The sign matches Bauer and Chernov (high skew,
lower bond returns), but the edge is about +3.2 bp of yield a trade in 2012-2018 with t about 1.2,
which is what the paper's own coefficients imply for this weak form of the signal and is too small to
be told apart from zero in 39 trades. No round 2. The holdout (2023-01..2026-10) was not used.

## What was tested

Pre-registration `README.md` (2026-12-03, Amendment 1 before the extract; Amendment 2 on
2026-12-06 corrects the lineage, no rule change). At 15:00 New York on each month's last trading day:
the OZN expiry nearest 30 days (14-60), ISK = −rr25, mean of the last five settlements available by
14:59, z-scored against all earlier month-ends (at least 24). Short ZN if z ≥ +0.84, long if
z ≤ −0.84, otherwise flat; hold to the next month-end 15:00. Development month-ends 2010-07..2018-12
(first z in 2012-07), validation 2019-01..2022-11, holdout 2023-01..2026-10 removed from the extract.

## Round 1 (three studies; `review_r1.md`)

Desk net at USD 3k DV01 per order, bp of yield per trade, Newey-West t, [trades].

| | Claude (`claude/REPORT.md`) | Codex (`codex/REPORT.md`) | claude-b (`claude-b/REPORT.md`) |
|---|---|---|---|
| H1 development | +3.20 (1.23) [39] | +2.32 (0.82) [36 of 39 priced] | +3.23 (1.25) [39] |
| H1 validation | +2.24 (0.47) [17] | +2.32 (0.55) [10 of 17 priced] | −3.06 (−0.85) [15 of 17 priced] |
| Kill 1 (development net ≤ 0 or t < 1.5) | fires | fires | fires |

The three studies trade the same 39 development signals (31 long, 8 short). The Fable review
re-ran Claude's script (identical output) and matched the three ledgers: the same position in every
common month, per-trade gross within 0.57 bp. Validation differs only by which trades each study
could price: Claude priced all 17 (+2.24); claude-b left out two vendor-degraded months (−3.06; its
substitute that prices all 17 gives +2.26, t 0.48); Codex left 7 unpriced. Kill 1 has already fired,
so validation does not decide.

## Robustness

- **Concentration.** Development carries one trade, 2014-12 (+52.6 bp); without it the mean is +1.90
  (`claude/REPORT.md`). Validation without its best trade (2022-03, +48.4) is −0.64.
- **Stress (one tick plus USD 2.50).** Claude's stress line (+3.12 development, +2.14 validation in
  `claude/REPORT.md`) is wrong: `claude/study.py:373` takes the tick as the median
  `min_price_increment` over every instrument of the root, calendar spreads included, which gives
  ZN half its tick (Fable review of ATT-1, `research/audit/fable_review_2026-12-05/ATT-1.md`,
  section 2, item 1, which names this line). The numbers of record are claude-b's (fixed outright
  ticks, checked against the instrument file): +3.05 (t 1.18) in development, −3.28 (t −0.91) in
  validation on 15 trades, +2.04 with all 17 priced; and Codex's +2.14 and +2.15 on its priced
  trades. The verdict does not depend on the stress: the cost is about 0.1 bp against a gross of
  about 3 bp a trade.
- **Correlation of signal and return** is small: −0.13 (development) and −0.23 (validation) in
  Claude's study; Spearman −0.086 and −0.062 in claude-b's.
- **Secondaries** (development only, Holm over six): none robust. S4 (ISK residualised on ATM
  implied volatility) passed in Claude's in-sample-residual construction (+8.31, t 3.23, Holm p 0.004)
  but not in the out-of-sample constructions of Codex (+2.96, t 1.22) and claude-b (+2.60, t 1.58):
  a threshold artefact.
- **Overlap with EOM-1.** The correlation changes sign between windows (Codex +0.38 and −0.41): H1 is
  long most development months and short most validation months.

## What the Fable review added (`research/audit/fable_review_2026-12-05/VOL-1.md`: PASS)

1. **Lineage corrected.** The README quoted t −2.83 and −2.40 as one-to-three-month results for ISK
   alone; in the paper both are three-month regressions with the yield-curve factors as controls.
   ISK alone has t about −1.9. Corrected in README Amendment 2.
2. **Validation is not blind for any registered form**, not only S4-type rules: Claude's script also
   printed S2 (always in, validation +4.66, t 1.44) and S3 (three-month tranches, +3.29, t 2.14).
3. **The test was the paper's weak form.** Skew orthogonal to the yield curve over three months is a
   different bet in our data (same quintile position in 39% of the months in which either trades),
   but the paper's coefficients cap it at an in-sample annual Sharpe of about 0.3 to 0.45, and our
   months are mostly the paper's own sample (107 of 125 ledger months fall inside it). A frozen
   study of that form would pass development about one time in four if the effect is real, and the
   46 clean holdout months could not confirm it (smallest effect detectable with 80% power about
   9.5 bp a month, four to six times the paper's). Normalising the risk reversal by ATM volatility is
   the same bet (z correlation 0.95).
4. **Minor code points, none changing the verdict:** the entry contract and roll day use the next
   session's volume-based front (a one-session look-ahead in contract choice, not direction; at
   most 0.57 bp a trade); the mark is the open of the 15:00 bar with no staleness limit; Codex's lower
   t is a coverage effect (its ten unpriced trades earned +14.2 bp on average in development on
   Claude's prices).
5. Recommendation: close; cancel the owed Grok and Antigravity studies (done, `pending_studies.toml`).

## What stays unspent

The holdout 2023-01..2026-10 has never been read with option data. Its month-end 15:00 ZN prices were
read by EOM-1's holdout (`configs/holdouts.toml`, `[vol1]`). It remains available to a different
option family; it is not available to any VOL-1 or residualised-skew rule as independent evidence of
this question, because a run would carry a likelihood ratio of about 2 (Fable review, section 4).

## Lessons for the textbook

1. A published predictor reproduced inside the paper's own window is not out-of-sample support: in
   the 18 ledger months after the paper's sample the always-in rule earns −0.5 bp a month.
2. Read the regression that produced the headline t: here it was conditional on the yield curve and
   at three months, not the unconditional one-month signal we tested.
3. A slow regime indicator (z autocorrelation 0.64 at one month) gives few independent calls: H1 is in
   effect three calls in 2012-2022, so 39 trades overstate the sample.
4. Write down the power before the test (README section 4 did): a pass needed about 6 bp a trade
   against a literature estimate of 2.8-4.5.

## Reproduce

```bash
uv run --locked python scripts/study_extract_vol1.py
uv run --locked python research/signals/VOL-1/claude/study.py
uv run --locked python research/signals/VOL-1/codex/study.py
uv run --locked python research/signals/VOL-1/claude-b/study.py
```
