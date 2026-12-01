# FOMC-1 · Review of round 1 (Claude, 2026-11-30)

Three studies are in: Codex (`max`), Grok (`xhigh`, second launch after a 300-second step timeout)
and Claude. Gemini's Antigravity quota is exhausted until about 2026-12-03; on the owner's
instruction the study goes ahead and Gemini will run and check it later in one pass.

## 1. Agreement

The three independent implementations agree to the last printed digit on every primary number.

| | Codex | Grok | Claude |
|---|---|---|---|
| H1 development: n, net pbps, NW t | 69, +9.89, 1.031 | 69, +9.892, 1.031 | 69, +9.89, 1.03 |
| H1 validation | 31, +11.12, 1.004 | 31, +11.123, 1.004 | 31, +11.12, 1.00 |
| H1 placebo, development (other days, gross) | +1.74 (t 0.88), n 1,603 | +1.68 (t 0.85), n 1,597 | +1.74 (t 0.88), n 1,603 |
| H1 non-overlapping development meetings | 44, +17.13 | 44, +17.13 | 44, +17.13 |
| H2 development: traded, net per trade | 26, +4.43 | 26, +4.43 | 26, +4.43 |
| H2 validation | 31, -2.42 | 31, -2.42 | 31, -2.42 |
| Verdicts | H1 to holdout; H2 rejected | same | same |

The placebo counts differ by a few windows (how a statement on a non-trading day blocks its
neighbours; convention C1). The conditioner H-F3 differs most, because each study measured the
2-year trend differently (convention C2): Codex +28.2 vs -17.7 (HAC t 2.79), Grok +26.4 vs -8.7
(t 1.60), Claude +27.4 vs -10.9 (Welch t 2.40).

## 2. Each study

**Codex.** Strengths: 95% HAC intervals; an additive attribution of the window; synthetic tests of
the clock boundary, the first-notice boundary, dated tick matching and the H2 sign; 4.5 million
bar perturbations in the causal check; data-quality diagnostics (mark ages, the 2014-10-03 session
missing from the extract); the validation split before and after the March 2022 liftoff (ZN
correlation +0.21, then -0.62) and the observation that the 8-meeting rule kept following until
September 2022, losing 86 and 71 pbps in June and November. Found the wrong counts in the
`holdouts.toml` comment. To fix: the H2 headline averages over eligible meetings with zeros for the
warm-up (+3.60) instead of over trades (+4.43; C3); the H-F3 trail ends one session before entry
and drops meetings whose ZT contract leaves the front/second set (C2).

**Grok.** Strengths: the most useful audit of the round. The development mean rests on 2010-2011
(+55 and +91 pbps a meeting; 2012-2018 together lost about 324 pbps), and one window, the
2011-08-09 meeting entered at 15:00 on Friday 5 August 2011, hours before the S&P downgrade of the
United States, earned +237 pbps net. Also: the validation mean sits entirely in the 12 meetings
that overlap month end (+28.0) while the 19 others earned +0.5; the 1.5-tick stress puts the
development t at 0.97; the MDP2 split (same sign before and after 2015-11-19); matched-date
always-follow and always-fade diagnostics for H2; the half-open month-end overlap that reproduces
the pre-registered 25 of 69. To fix: the placebo blocks both neighbours of a non-trading-day
statement (C1); the deflated Sharpe uses 35 trials instead of the 39-test family (C4). Process: the
first launch stopped on a single step longer than 300 seconds; work in short steps.

**Claude.** Strengths: an exploratory check that H-F3 is not momentum (the same ZT signal on 3-day
holds away from FOMC days predicts nothing: development 0.0 vs +4.7, validation -6.5 vs -1.9). To
fix: the placebo dropped the Sunday 2020-03-15 statement from the blackout because it is not a
trading day (C1; three extra validation windows); H-F3 priced the 20-day trend in one contract (C2);
H2's P+30 and P+90 cells used same-horizon correlations for the regime (C3); Holm used two-sided
p-values for strategy cells (C4).

Independent check by Claude of Grok's finding: dropping 2011-08-09 leaves development +6.55
pbps (t 0.80); the median is +10.18 and the 5% winsorised mean +10.21 (t 1.26), so the typical
meeting does earn about +10, and one window decides whether the mean's t is above or below 1.

## 3. Shared conventions (binding for round 2; none changes a primary number)

- **C1 placebo blackout.** A statement on a non-trading day is anchored to the next trading day;
  the blackout is every window with any day within two trading days of an anchor.
- **C2 H-F3 trend.** The sum of the 20 one-day ZT returns (15:00 to 15:00, each day priced in that
  day's contract under the contract rule) ending at the entry clock (15:00 on T-2). All 20 links
  needed, else the meeting is left out of the conditioner (and listed).
- **C3 H2 reporting.** Headline per traded press conference (as pre-registered: the warm-up meetings
  are not trades); per eligible meeting reported beside it. The P+30 and P+90 cells use the P+60
  regime.
- **C4 multiple testing.** Holm with one-sided p-values for strategy cells (the rule fixes the sign)
  and two-sided for contrasts. Deflated Sharpe with n_trials = the Holm family (39 for H1).
- **C5 concentration.** Beside every H1 headline: median, 5% winsorised mean (cut points from that
  window), the largest single event and the mean without it, and the leave-one-out range of t.
- **C6 month-end overlap.** The H1 earned days (T-1, T, T+1) intersect the EOM-1 earned days
  (E-2, E-1, E).

## 4. Round-2 task

**Part A.** Apply C1-C6 and fix the items listed for you. Add a "Round 2" section at the top of
`REPORT.md` listing every change and the primary results with the kill verdicts. H2 is rejected by
all three studies (kill criterion 2); do not retune it.

**Part B: one H1 refinement.** Propose the H1 variant a desk would actually trade, chosen on
development only from at most 20 variants that you declare before running them (list every one in
`results.json`). It must stay a rule known before entry on the scheduled-meeting calendar (for
example a contract, a window, a known-at-entry conditioner such as C2's trend, or a combination).
Report development and validation (validation is seen: say so) with n, mean net pbps, mean net
yield bp, NW t, hit rate, mean cost, and the C5 concentration lines. Write
`results.json["round2_refinement"]` with keys: spec, variants_searched (list), n_variants_searched,
development, validation, concentration, why_a_desk_would_trade_it.

The holdout decision stays on the pre-registered H1 primary. A single merged refinement is
reported on the holdout beside it and never decides the status.
