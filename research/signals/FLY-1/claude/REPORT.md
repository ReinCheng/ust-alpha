# FLY-1 round 1: Claude's study

Researcher: Claude (`claude-r1-20261204`). Code: `study.py` (sha256 in `results.json`). Data: the
CARRY-1 extract via `ustalpha.studies.fly1`. Costs: `desk-v1` at USD 3k DV01 per order on every leg
(decision), `tick-v1` (stress). All P&L is in yield bp per fly unit per week (one unit = long ZF USD
6k DV01 as two USD 3k orders, short ZT and ZN USD 3k each); x 3,000 = USD.

**Verdict: reject.** Development net is +0.086 bp a week, NW t 0.53 (kill criterion 1 needs t of at
least 1.5). Validation net is −0.140 bp a week (criterion 2 needs it above zero). Neither the six
secondary tests nor the sensitivity rescue it.

## (a) What I did, and every deviation

1. **Marks and returns** (TSM-1 section 1, `PROCESS.md` 2b, C1). For each root, session and
   contract, the mark is the close of the last 1-minute bar starting 14:00-14:59 New York on the
   session's own day. This is normally the 14:59 bar. Two weekly decisions (2017-05-26 and
   2018-11-30) used an earlier bar for one leg. A fly's **grid** is the set of sessions on which all
   three legs' fronts have a mark. That is 3,141 of 3,238 sessions; the 97 off-grid sessions (holiday
   and half sessions) are the same for every leg, and they are listed in `results.json`. Leg returns
   are single-contract, from the previous grid mark to this one in this session's front:
   r = 1e4 (P_d/P_prev − 1)/D, with D = 1.9, 4.1, 6.3, 13.5. The contract held over (a, next a] is
   the front of the next grid session. A leg therefore rolls at 15:00 on the session before the
   extract's front switches. No return spans two contracts, and no return is missing inside the
   grid. Ticks are looked up by instrument id, symbol and date together.
2. **Decisions.** The last grid session of each ISO week (656 weeks, none without a mark). S5 uses
   the last grid session of each month.
3. **Curve inputs** at 15:00 New York on each decision. The GSW row is the latest one with
   `available_at` at or before the decision (its age is 14-15 days). EFFR is the latest observation
   whose next Federal Reserve business day is on or before the decision date. I use the Fed holiday
   calendar as the New York business-day calendar, as CARRY-1 did. Zero yields come from
   `ustalpha.data.gsw.zero_yield` at 1.9, 4.2, 7.0 and 17 years. The fly yield is
   F = 2y(4.2) − y(1.9) − y(7.0) in bp. The fly carry is C = 2c(4.2) − c(1.9) − c(7.0), with c(T)
   from CARRY-1 section 1 item 1: `100 [h (y(T) − r) + (T − h)(y(T) − y(T − h))]/T`, h = 1/12, r =
   EFFR.
4. **Signal and position** exactly as section 1 items 4-7. V is F minus the mean of the 260 weekly
   F values ending at t (at least 104). z_V and z_C divide V and C by the standard deviation (ddof 1)
   of strictly earlier decisions' values (at least 104). As written, C is not demeaned. S is
   (z_V + z_C)/2. The target is clip(S, −1, 1). The held weight moves to the target only when the gap
   is at least 0.25.
5. **Costs.** For each leg, the orders are |pos_new − pos_old|. When the leg rolls at that mark they
   are |pos_old| + |pos_new|, so a roll alone is 2|w| (the belly's position is 2w, so it counts two).
   A change of |Δw| therefore pays 4|Δw| orders. Each order pays the desk's per-order cost at USD 3k
   DV01. The stress pays half of (one tick + USD 2.50 per contract) per order. The entry at the first
   scored decision is charged. The close at the extract's last mark (2022-12-30) is charged to the
   last scored week.
6. **Statistics** per week, by window, never pooled. NW lag max(floor(4(T/100)^(2/9)), 2) = 4.
   Concentration and leave-one-year-out t are reported beside every headline. There is a by-year
   view. Holm (one-sided, normal p from the NW t) runs across the six secondary tests. The deflated
   Sharpe uses 8 trials: H1, S1-S6 and the presample sensitivity.
7. **Causality self-check.** Cutoffs are all 741 decisions of every variant. At each cutoff I
   randomise three inputs: every 14:00-14:59 bar close starting at or after 15:00 New York on the
   cutoff, the parameters of every GSW row available after the decision, and every EFFR value usable
   after the cutoff date. Then I rerun the whole pipeline. S, z_V, z_C, the held weight and the leg
   multipliers of every variant at decisions on or before the cutoff are identical (1,999,350
   decision values compared). Three positive controls show the check can fail; each changes the
   signal at 12 of 12 control dates:
   - corrupting the latest usable GSW row changes H1's S;
   - corrupting the latest usable EFFR value changes S2's S;
   - corrupting prices from the 14:59 bar on changes S6's S.

   The week identity holds: 656 calendar weeks = 448 scored + 207 warm-up + 1 last decision (no next
   mark in the extract) + 0 without a common mark.

**Deviations and interpretations (all decided before seeing any P&L, except where noted):**

- **The 104-minimum is ambiguous in the pre-registration, and I read it strictly.** Section 1 says V
  needs 104 trailing F values. It also says z_V needs an expanding standard deviation over at least
  104 earlier decisions. Taken literally, z_V first exists at the 208th weekly decision, 2014-05-30.
  The note in section 2 ("about mid-2012", "about 335 scored weeks") assumes both minimums run in
  parallel. That cannot hold for z_V without a history before the sample. H1 follows the section 1
  definitions. It scores from 2014-05-30: 240 development weeks, not 335. This lowers power: t = 1.5
  over 4.6 years needs a net Sharpe of about 0.70, not 0.59. I also report one **sensitivity**
  (`FLY-1/H1/presample-sens`; not a test, but counted in the deflated Sharpe). It is H1 with a weekly
  GSW/EFFR history from 2000-07 (last Fed business day of each ISO week before the futures sample)
  for the trailing mean and both scales. It is scored from the 105th futures decision (2012-06-08),
  the start the note describes. I chose this design before looking at its P&L.
- Secondary variants are each scored from their own first defined signal. S2 (carry only) starts
  2012-06-08 (343 weeks). S1, S3, S4, S5 and S6 start 2014-05-30.
- **S4 (PCA).** I take the 3x3 covariance of the 52 weekly leg returns (bp per unit DV01) ending at
  the decision, all realised by its mark. The belly multiplier is fixed at 2. The wings solve
  E′a = 0 for the top two eigenvectors. The weights are recomputed only when the fly trades (when
  the band fires), not every week. The wings average −1.26 (ZT) and −1.25 (ZN) per unit, so S4 is
  net short about 0.5 unit of DV01. That is what level-neutrality in yield-change space needs when
  the wings move less than the belly.
- **S5** computes the signal at month-end against the weekly history. V uses the 260 weekly F on or
  before the date, and the scales use weekly values strictly before it.
- **S6** uses the cumulative weekly long-belly futures return index I. It sets V = −(I − trailing
  mean of I), so a fly that fell below its mean is cheap and the rule goes long the belly. Carry is
  unchanged.
- The deflated Sharpe uses per-week Sharpe ratios. S5's is its annual Sharpe divided by √52.
- The benchmark runs from H1's first scored week and includes the entry order.
- The 12-week momentum diagnostic is the correlation of F_t − F_t−12 with the next week's long-belly
  return, plus a gross one-unit rule w = −sign(ΔF12): if F rose, the belly cheapened, and momentum
  shorts it. It is a diagnostic, not a trial.
- I also deliver a weekly table, `weeks.csv`. It has dates, weights, z-scores, flags and derived
  returns only.

## (b) Results (desk-v1 at USD 3k DV01 per order, every leg)

**H1**

| window | weeks | mean abs w | turnover (units/yr) | trades | gross bp/wk | net bp/wk | NW t | Sharpe | stress bp/wk | USD/wk (1 unit) |
|---|---|---|---|---|---|---|---|---|---|---|
| development (2014-05-30..2018-12-28) | 240 | 0.62 | 1.39 | 18 | +0.096 | **+0.086** | **0.53** | 0.21 | +0.032 | +258 |
| validation (2019-01-04..2022-12-23) | 208 | 0.49 | 2.25 | 23 | −0.130 | **−0.140** | **−0.61** | −0.32 | −0.185 | −421 |

Concentration:
- Development: best week +9.6 bp, worst −12.1 bp. The mean is +0.046 without the best week and
  +0.137 without the worst. Leave-one-year-out t runs from −0.35 to 0.84. By year (net bp, NW t):
  2014 −0.19 (−0.29), 2015 +0.56 (1.09), 2016 −0.09 (−0.50), 2017 +0.23 (0.89), 2018 −0.21 (−1.35).
- Validation: best +14.5, worst −12.2. Leave-one-year-out t runs from −1.46 to −0.17. By year: 2019
  −0.22 (−2.15), 2020 +0.05 (0.35), 2021 −0.41 (−1.23), 2022 +0.02 (0.03).

H1 held the long belly in 76% of development weeks: all of 2014-2016 and 90% of 2017. It was short
in 2018 and in 76% of validation weeks.

**Benchmark: static long-belly fly** (one unit, rolls only, over H1's weeks):

| window | gross | net | NW t | H1 − static (bp/wk) | NW t | corr(H1, static) |
|---|---|---|---|---|---|---|
| development | +0.095 | +0.082 | 0.38 | +0.004 | 0.03 | 0.84 |
| validation | +0.051 | +0.037 | 0.13 | −0.178 | −0.39 | −0.37 |

H1's development result is the static long-belly fly. It is the same weekly P&L (correlation 0.84)
with the same mean, and it adds nothing (t 0.03). In validation the signal turned short, and it
lost to the static fly.

**Secondary family** (development only; Holm one-sided across six):

| test | weeks | mean abs w | gross | net bp | NW t | one-sided p | Holm p |
|---|---|---|---|---|---|---|---|
| S1 value only | 240 | 0.56 | +0.118 | +0.108 | 0.65 | 0.26 | 1.00 |
| S2 carry only | 343 | 0.79 | +0.001 | −0.014 | −0.07 | 0.53 | 1.00 |
| S3 ZF-ZN-ZB, belly ZN | 240 | 0.77 | −0.003 | −0.014 | −0.09 | 0.54 | 1.00 |
| S4 PCA-neutral weights | 240 | 0.62 | −0.297 | −0.309 | −1.88 | 0.97 | 1.00 |
| S5 monthly (per month) | 56 | 0.63 | +0.324 | +0.286 | 0.49 | 0.31 | 1.00 |
| S6 futures-fly value | 240 | 0.46 | +0.124 | +0.113 | 1.01 | 0.16 | 0.94 |

None passes. The deflated Sharpe probability for H1's development is 0.25 across 8 trials.

**Sensitivity (presample history, scored from 2012-06-08):**
- Development: 343 weeks, net +0.145 bp, NW t 0.96, mean abs w 0.51.
- Validation: net −0.082, t −0.41.

Even the longer, earlier-starting reading misses t 1.5, and it is negative out of sample.

**Diagnostics** (reported, not tests):
- **Level and slope exposure.** H1's weekly net correlates with the weekly 2-year yield-change proxy
  (−r_ZT) at −0.60 in development and +0.28 in validation. With the 2s10s change proxy the
  correlations are −0.57 and +0.20. The 1:2:1 DV01 fly is not level- or slope-neutral in this
  sample: the belly has the largest beta to level moves (the front end was pinned at the zero
  bound). A long-belly position is therefore a disguised long-duration, flattening-sensitive trade.
  The PCA-neutral version (S4) removes that exposure. It loses (t −1.88), which suggests that the
  small positive gross in development was level beta, not curvature premium.
- **FOMC weeks.** Development: 37 weeks, mean +0.27 vs +0.05 in other weeks. Validation: 34 weeks,
  −0.33 vs −0.10. The correlation with the flag is ±0.03.
- **5-year auction weeks.** Development: 55 weeks, +0.05 vs +0.10. Validation: 48 weeks, −0.46
  (t −1.17) vs −0.04. Validation losses lean toward auction weeks, the week the belly is supplied,
  but not significantly.
- **12-week momentum of F.** Its correlation with next week's long-belly return is −0.03
  (development) and +0.04 (validation). The gross momentum rule earns +0.07 (t 0.28) and −0.18
  (t −0.69). There is no momentum, as Brooks and Moskowitz report.

**Kill criteria:**
1. Development: mean net +0.086 > 0, but NW t 0.53 < 1.5 → **reject**.
2. Validation: mean net −0.140 ≤ 0 → **reject**.
3. Holdout: not to be run, because 1 and 2 fail.

## (c) Comparison with the literature

- **Brooks and Moskowitz (2017), "Yield Curve Premia"** (cross-country real-time butterflies, Table
  IX Panel C): value Sharpe 0.77, carry 1.15, value+carry 1.16, momentum 0.04. Here, US futures from
  2014 to 2018 give:
  - value + carry net Sharpe 0.21 (gross about 0.23);
  - value alone 0.25, and from the futures index (S6) 0.41;
  - carry alone −0.03.

  Validation is −0.32. The value leg is the only part with the right sign, at about a third of the
  published Sharpe. Carry, their strongest style, has none. Three differences could explain the gap.
  - Their premium is a cross-country average; a single country's fly is much noisier.
  - Our sample is mostly zero-bound or policy-path years, when the 2s5s10s fly traded the
    hiking path rather than slow arbitrage capital.
  - Our carry uses EFFR funding and fixed maturity proxies on a smoothed Svensson curve, so the
    fly's carry is small and close to a static tilt (mean z_C +0.2).

  Their finding of no momentum is reproduced.
- **Duarte, Longstaff and Yu (2007)**: swap-curve butterflies against a two-factor affine fit,
  1988-2004, Sharpe 0.52-0.76 after costs. Their "value" is a cross-sectional model residual, entered
  at 5-10 bp deviations and held to convergence. Ours is a time-series deviation from a five-year
  mean. That deviation absorbs slow regime shifts in curvature (zero bound to hikes), which a model
  residual would not, and it showed no reliable mean reversion here. Their sample predates the zero
  bound and QE. Their own title warns that the returns are "nickels in front of a steamroller" with
  negative skew; our validation losses (2019, 2021) are of that kind. They were not tail events,
  though: losses were spread across weeks.

## (d) Data problems

- **The pre-registration is ambiguous about the 104-week minimums** (section a), and the stated
  sample (about 335 development weeks) is not reachable under the section 1 definitions. H1 has 240.
- **Fixed proxies.** The maturity proxies (4.2 and 7.0) and durations (4.1 and 6.3) are fixed, with
  no CTD data. The ZF and ZN CTDs drift by about half a year across contracts and with rate levels.
  The GSW fly therefore measures curvature at points the futures do not exactly track, which weakens
  the link between F and the traded fly (S6 avoids this and does slightly better).
- **GSW is smoothed.** The Svensson fit is smooth across 2-10 years, and F is partly a property of
  the functional form. The rows are 14-15 days old at the decision under the conservative
  10-weekday lag.
- **Switch sessions are louder.** Median absolute returns on the extract's switch sessions are 1.2
  to 1.8 times other sessions (ZT 1.87 vs 1.49 bp; ZN 4.86 vs 3.03). This is the same pattern TSM-1
  found (month starts). All new-contract marks on roll sessions are 14:59 bars, so these are genuine
  single-contract returns, not splices.
- **Marks.** Two weekly decisions used a mark before 14:59 for one leg (C1 fallback). No other
  issues: no missing return inside the grid, no week without a common mark.

## (e) What I would change in round 2

These need declaring before any scoring, at most ten.

1. **Settle the 104 ambiguity** with an amendment, or adopt the presample history (GSW from the
   1990s, EFFR from 2000) as the H1 definition, so development starts in 2010 or 2012 as intended.
2. **Make the fly actually level- and slope-neutral** by beta-hedging the 1:2:1 DV01 fly to the
   2-year and 2s10s changes (estimated on earlier weeks), and keep the DV01 neutrality too. S4 was a
   pure PCA neutralisation that left net DV01; the clean test of a curvature premium hedges both.
3. **Measure value as a model residual** (Duarte, Longstaff and Yu): the 5-year GSW yield minus the
   value implied by a two-factor fit of 2 and 10 years, or the PCA-3 score, rather than a five-year
   time-series mean.
4. **Use futures-implied yields** (the CTD yield of each contract, or the futures fly itself as in S6)
   for value and carry. S6 was the only variant with t near 1.
5. **Report risk-scaled sizing.** Scale by the fly's trailing realised volatility so 2020 and 2022 do
   not dominate. This is reported, not a decision change.

## (f) In plain words

The idea was to buy the 5-year future against the 2-year and 10-year whenever the 5-year looked
cheap on the Fed's curve and earned more carry than its neighbours, and to sell it in the opposite
case. From mid-2014 to 2018 this made a tiny profit, about USD 260 a week per unit. That was
indistinguishable from simply always owning the 5-year against its neighbours, and statistically
indistinguishable from zero. From 2019 to 2022 the rule mostly bet against the 5-year and lost about
USD 420 a week. The "curvature" trade also turned out to carry hidden exposure to moves in short-term
rates. When that exposure is hedged away, the profit disappears. The published cross-country
evidence for this premium does not show up in US Treasury futures in 2014-2022, so FLY-1 H1 is
rejected.
