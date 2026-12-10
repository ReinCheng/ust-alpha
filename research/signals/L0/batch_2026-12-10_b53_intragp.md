# L0 batch 53: INTRAGP-1, the intraday level forecast traded with partial adjustment (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return or IC of this card was computed.
Source: `research/ideas/deep_2026-12-10/INTRADAY_GP.md` section 5 (binding as written there, except where this
file says otherwise) and `research/STRATEGY_2026-12-10.md`. Two independent Claude builds (Codex is out of
quota until 2026-12-14).

## Card INTRAGP-1

- **Question.** Does a walk-forward forecast of the Treasury level, traded with a fixed partial-adjustment and
  no-trade-band rule, earn net Sharpe >= 1.0 at desk-v1 at USD 3k DV01 per unit?
- **Prior exposure (disclosed).** INTRA-1 read this footprint's IC on 2019-2026-11, including 2025-26 (its
  holdout B, IC about -0.007). The 2023-24 IC of INTRA-1's own forecast is known (about 0.0135). The rule
  constants below were chosen on INTRA-1's seen 2016-18 years by the research agent. 2025-26 is a reused
  holdout for this family: it is NOT read in this batch; only a forward ledger can validate.
- **Target (fit).** Level return: mean of the ZN and ZF front-contract 30-minute yield changes, each divided
  by its trailing 60-session sd at the same clock time (causal).
- **Traded.** H1: ZN. S1: ZF. S2: 50/50 DV01 ZN+ZF.
- **Features.** INTRA-1 input blocks A-E exactly as frozen in `research/signals/INTRA-1/` (reuse its feature
  code; no new inputs).
- **Models (fixed, no tuning).** (a) ridge, lambda = 100 x n; (b) sign-ensemble: mean over inputs of
  sign(training univariate slope) x z-score, rescaled by the training regression of the target on it;
  (c) INTRA-1 M2 (HistGradientBoosting, 300 iterations, settings frozen). Primary forecast f = equal-weight
  mean of the three, each z-scored by its own in-sample fitted sd. Each model alone: S3, S4, S5. Holm over
  S1-S5. Annual expanding refit from 2010-06-07; first out-of-sample year 2014.
- **Trading rule (constants fixed now).** x* = f / sd_fit, clipped to +-3 units (1 unit = USD 3k DV01). At each
  5-minute decision 08:30-14:25 New York: if |x* - x| > 0.5 then x <- x + 0.2 x (x* - x - 0.5 x sign(x* - x)),
  else hold. Fill at the close of minute t+1. Flat at 14:55. Drop roll days, half days and thin sessions as
  INTRA-1 did.
- **Cost.** Decision: desk-v1 on |change in x| at the per-order rate (each order at its own size inside the
  fitted range). Stress: 2x desk-v1, and tick-v1. desk-v2 is not used here.
- **Windows.** Development 2010-06..2018 (decision years 2014-18), validation 2019-2022, recent 2023-2024.
  Seal 2025-01-01: no IC or return on or after it.

## Stage 0 (kill before any money)

Primary forecast Spearman IC on the ZN 30-minute return (decision-time aligned, as INTRA-1): pooled
2014-2018 >= 0.020 AND pooled 2023-2024 >= 0.020. If either fails in either build, stop: no money is computed,
and the IC table (dev, val, recent, by year; models S3-S5 too) is the result. Both builds must agree on the
stage-0 verdict (forecast correlation between builds >= 0.95 per year).

## Pass (only if stage 0 passes; all must hold)

Development: net Sharpe >= 1.0, daily NW t >= 2.0, no year above 40% of net, net > 0 without the best 1% of
days. Validation: net Sharpe >= 0.7 with >= 3 of 4 years positive. Recent: net Sharpe >= 0.5. Net > 0 in all
three windows at 2x desk-v1, and in development and validation with a one-bar-later fill. Daily correlation
with CLOCKWF-1's 2013-2024 book reported (< 0.3 expected). Both builds agree (verdict; Sharpe within 0.2).
Report the beta to ZN's daily return and the long share. **If it passes:** a forward ledger beside BOOK-3 from
the next session; no 2025-26 read.

## Who screens what

- A: `claude/b53a/`, run id `claude-r0-20261210`. B: `claude/b53b/`, run id `claude-r1-20261210`.
- Trial ids `INTRAGP-1/<arm>/<build>` (arms H1, S1..S5, IC0 for stage 0).

## Results

Filled 2026-12-10 by Claude after intake of both builds (`claude/b53a`, `claude/b53b`; REPORT.md files written by
Claude from the agents' final messages). **Rejected at stage 0 by both builds; no money was computed.** The two
forecast series correlate 0.996-0.998 in every year 2014-2024 (checked by Claude), so the builds agree.

| Pooled Spearman IC, ZN 30 min | 2014-18 | 2019-22 | 2023-24 | gate |
|---|---|---|---|---|
| primary f, build A | 0.0192 | 0.0214 | 0.0142 | fail |
| primary f, build B | 0.0125 | 0.0270 | 0.0111 | fail |
| M2 alone (S5), A / B | 0.0330 / 0.0321 | 0.0260 / 0.0269 | 0.0146 / 0.0141 | fail (recent) |

The 2023-24 leg fails for every model and blend (best 0.0146); 2022 is negative for every arm and 2024 about
zero. Ridge and the sign-ensemble add nothing to INTRA-1's gradient-boosting model (they pull the blend down in
2014-18). The A/B gap in 2014-18 comes from centring the model z-scores (A centres, B does not) and the 14:25
slot. Conclusion: the trading-rule gap identified in the deep search is real, but the intraday forecast itself
has decayed below the IC that any rule needs (about 0.020 for net 1.0); the forecast lane is closed on data held.
