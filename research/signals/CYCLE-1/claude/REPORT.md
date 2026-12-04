# CYCLE-1 · Claude study, round 1

This study tests the Cieslak-Povala cycle (the 5-year yield against trend inflation) on
next-month ZF. It follows the pre-registration (`research/signals/CYCLE-1/README.md`). Code is in
`study.py`, numbers in `results.json`, and trial records in `trials.jsonl`
(run `claude-r1-20261204`, code sha256 `3e7762a0…`).

All P&L is monthly, in yield bp per unit, where one unit is USD 3k DV01 (× 3,000 = USD). Net is
gross minus the `desk-v1` cost at USD 3k DV01 per order. No other order size was computed.

**Verdict: rejected at kill criterion 1.**
- Development: mean net −2.49 bp/month, NW t −1.38.
- Validation passes its own criterion: +3.40 bp/month, NW t 0.83.
- The rule is short ZF in 89% of development months and 98% of validation months, so it is mostly
  a short-duration bet.
- It adds nothing measurable over a level-only value rule. H1 minus level-value is +0.25 bp
  (t 0.41) in development and +0.85 bp (t 0.83) in validation.

## (a) What I did, and every deviation

**Data.** `ustalpha.studies.cycle1`, with `USTALPHA_DATA_DIR` set to the cycle1 extract:
- ZF and ZN 1-minute bars;
- GSW parameters, read with `ustalpha.data.gsw.zero_yield`;
- core CPI (FRED CPILFESL);
- the extract's session calendar.

No holdout row exists in the extract, and none was sought.

**Steps.**

1. **Marks (C1).** For each root, session and contract, the mark is the close of the last bar that
   starts between 14:00 and 14:59 New York on the session's own day. At every decision this was
   the 14:59 bar.
   - The grid is the set of sessions whose front contract has a mark.
   - Daily returns are single-contract: `1e4 (P_d/P_prev − 1)/D`, with D = 4.1 for ZF and 6.3 for
     ZN.
   - The position over (a, next a] is held in the next grid session's front contract. It therefore
     rolls at 15:00 on the session before the extract's front switches.
   - No return spans two contracts. No return is missing inside the grid. 84 returns per root span
     a session without a mark.
2. **Decisions.** The last grid session of each month, at 15:00 New York. That gives 151 months,
   2010-06 to 2022-12:
   - 103 development months (decisions 2010-06-30 .. 2018-12-31);
   - 47 validation months (decisions 2019-01-31 .. 2022-11-30);
   - 1 listed month: the last decision (2022-12-30) has no next mark in the extract.

   The identity 151 = 103 + 47 + 1 is asserted in code.
3. **History.** Every month from 1971-08 up to the decision: 467 months at the first decision, 617
   at the last.
   - Each month uses the latest GSW row with a fit and `available_at` ≤ 15:00 New York on its
     month-end date. The curve was 14 days old at the median decision and at most 17 days old.
   - Each month uses core CPI through month M − 1.
   - y5 computed from the GSW parameters matches the published SVENY05 to within 0.005 bp.
4. **Trend inflation.** π_m = 100 ln(CPI_m / CPI_{m−12}), and
   τ_M = Σ_{i=0}^{119} ν^i π_{M−1−i} / Σ ν^i, with ν = 0.9868 (0.98 for S4).
5. **Cycle.** At each decision M:
   - regress y5 on [1, τ] by OLS over history months up to and including M;
   - c_M is the residual at M, and z = c_M / sd(residuals);
   - the H1 position is w = clip(z, −1, 1) units of ZF.
6. **Costs.**
   - Each decision trades |Δw| orders. A roll trades |w_old| + |w_new| orders (2|w| when w is
     unchanged).
   - Each order pays the desk cost at USD 3k DV01.
   - Stress (`tick-v1`): one tick plus USD 2.50 per contract per round trip, half charged on each
     order. Ticks are looked up by id, symbol and date: ZF 1/4 of a 32nd, ZN 1/2 of a 32nd.
7. **Statistics, benchmarks, diagnostics and the secondary family** follow the registration. The
   Newey-West lag is 4 in development and 3 in validation.
8. **Causality self-check (passed).**
   - Corrupted at each of the 151 decisions: every bar close from 15:00 New York that day on, every
     GSW row with `available_at` after that time, and every CPI month from the decision month on.
   - The whole pipeline then reran: marks, calendar, signals and positions.
   - Nothing changed at any earlier decision: the z of H1, S1, S4 and the level-value rule, every
     variant's decision weight, and every grid position path (80,332 values compared).
   - Positive controls at 7 decisions: corrupting the GSW row usable at the decision, or the CPI
     of month M − 1, changes z.

**Deviations, and choices the registration left open:**

- **Residual sd.** ddof = 2 (the regression standard error). The registration is silent. With 467
  or more points, the effect is a factor below 1.001.
- **Monthly P&L.** The sum of the daily 15:00-to-15:00 single-contract returns (the TSM-1
  convention). In the 100 months without a roll, the compounded single-contract monthly return
  differs from it by 0.009 bp on average and 0.66 bp at most (`data_checks`).
- **Decision session.** Under C1, the last session with a ZF mark. In 7 months the last calendar
  session had no mark, and the decision moved 1-2 sessions earlier: 2010-12, 2013-11, 2014-11,
  2019-11, 2020-02, 2020-06 and 2021-05. ZN uses the same decision sessions (asserted).
- **Month-ends before 2010-06.** The last GSW observation date with a fit in the month. This is a
  calendar of dates only; no values are used.
- **S1, the paper's factor.** My choices:
  - Cycles c^(n) for n = 1, 2, 5, 7, 10 are the residuals of the regressions run at decision M,
    over history months t ≤ M.
  - The dependent variable is the average over n ∈ {1, 2, 5, 7, 10} of
    rx^(n)_t = n·y_n(t) − (n−1)·y_{n−1}(t+12) − y_1(t), for t ≤ M − 12 only.
  - rx^(1) is identically 0. It scales the average by 4/5 and leaves z unchanged.
  - The fitted value at M (with its intercept, not demeaned) is divided by the sd of the fitted
    series from that same regression over t ≤ M.

  This is the multi-cycle regression the registration names. The paper's preferred factor uses
  c^(1) and the average cycle instead. The five cycles are highly collinear, so their
  coefficients alternate in sign (`regression_coefficients`).
- **S2** keeps the 5-year cycle z and trades ZN.
- **S3** takes z from the previous month-end. It enters at the 15:00 mark of the first grid session
  of the month and exits at the fourth-last grid session. It pays |w| on entry, |w| on exit, and
  any roll.
- **Level-value benchmark.** z = (y5_M − mean of y5 over t ≤ M) / sd(y5 over t ≤ M, ddof 1).
- **Deflated Sharpe.** Computed over all 7 evaluated candidates: H1, S1-S4 and both benchmarks.
- **Causality check.** Bars are corrupted in the mark-window frame (14:00-14:59 bars), which holds
  every price the pipeline reads. Bars outside it are dropped before any computation.
- **Extra diagnostics, reported and not tested:**
  - H1's gross split between the EOM-1 window (15:00 on the fourth-last session to the month-end
    mark) and the rest of the month;
  - the correlation of z with the next-month ZF return.
- **Disclosure.** While I was debugging, a scratch run printed validation-window means for S1-S4.
  They informed no choice and are not reported here. The secondary family is development-only.

## (b) Results and verdict on each kill criterion

**H1** (`results.json` → `h1`)

| | development | validation |
|---|---|---|
| months | 103 | 47 |
| mean \|w\| / mean w | 0.84 / −0.81 | 0.78 / −0.77 |
| share long / short / at the ±1 cap | 0.11 / 0.89 / 0.62 | 0.02 / 0.98 / 0.55 |
| sign changes | 1 | 2 |
| orders per month | 0.61 | 0.60 |
| mean gross (bp) | −2.47 | +3.41 |
| **mean net (bp), NW t** | **−2.49, −1.38** | **+3.40, +0.83** |
| net under stress (bp), NW t | −2.54, −1.41 | +3.35, +0.82 |
| annual Sharpe (net) | −0.48 | +0.54 |
| hit rate | 0.47 | 0.55 |
| USD per month at one unit | −7,461 | +10,200 |
| best / worst month (bp) | +49.7 / −49.4 | +75.5 / −73.3 |
| mean without best / without worst | −3.00 / −2.03 | +1.83 / +5.07 |
| leave-one-year-out t range | −1.77 .. −0.49 | −0.33 .. +1.87 |

**By year** (mean net bp, mean w in brackets):

| year | net bp (mean w) | year | net bp (mean w) |
|---|---|---|---|
| 2010 | −4.8 (−1.00) | 2017 | +1.6 (−0.65) |
| 2011 | −15.3 (−0.98) | 2018 | +0.9 (+0.10) |
| 2012 | −0.7 (−1.00) | 2019 | −3.2 (−0.62) |
| 2013 | +0.6 (−1.00) | 2020 | −8.0 (−1.00) |
| 2014 | −6.8 (−0.98) | 2021 | +7.6 (−1.00) |
| 2015 | −1.9 (−0.94) | 2022 | +18.5 (−0.44; 11 months) |
| 2016 | +3.1 (−0.94) | | |

Cost is negligible: about 0.6 orders a month, so gross and net differ by about 0.01 bp a month.

**Benchmarks** (reported, not tests)

| | development net, t | validation net, t |
|---|---|---|
| (a) always long ZF | +2.74, +1.41 | −2.93, −0.62 |
| (b) level-only value | −2.74, −1.41 (short every month, mean \|w\| 1.00) | +2.55, +0.56 (short every month, mean \|w\| 0.94) |
| **H1 − level value** | **+0.25, t +0.41** | **+0.85, t +0.83** |
| H1 − always long | −5.22, t −1.41 | +6.33, t +0.72 |

- H1's monthly net correlates 0.94 (development) and 0.95 (validation) with the level-value rule.
  Their weights correlate 0.63 and 0.74.
- The trend-inflation anchor adds nothing detectable over the simpler rule "the 5-year yield is
  below its 1971-onward mean, so be short".
- Both rules are, in effect, short ZF for twelve years.

**Diagnostics**
- **Momentum.** The correlation of w with the sign of 21-session ZF momentum is −0.13 in
  development (102 months with momentum defined) and +0.02 in validation. The signs agree in 45%
  and 49% of months.
- **EOM-1 overlap.** EOM-1 is a calendar rule active in the last 3 sessions of every month, which
  lie inside every H1 holding month.
  - H1 is long while EOM-1 is active in only 11% of development months and 2% of validation months.
  - So H1 is almost always short through the month-end duration bid.
  - Development: H1 makes −2.44 bp a month gross in the EOM-1 window and −0.03 bp outside it.
  - Validation: −2.58 bp inside the window and +5.99 bp outside it.
  - Almost all of H1's development loss comes from being short into the month-end extension.
- **z itself.**
  - Mean z is −1.14 in both windows; its sd is 0.64 (development) and 0.69 (validation).
  - |z| > 1 in 62% and 55% of months.
  - The correlation of z with the next-month ZF return is +0.02 (development) and +0.07
    (validation): the right sign, but tiny.
- **Regression coefficients** (`regression_coefficients`):
  - b̂ rises from 1.33 (2010-06) to 1.46 (2014-12), 1.50 (2018-12) and 1.55 (2022-11).
  - R² stays between 0.85 and 0.87.
  - The intercept falls from +0.89 to −0.42.
  - b̂ under S4 is close (1.28 → 1.51).
- **Deflated Sharpe** of H1 in development, over 7 candidates: DSR = 0.002.

**Secondary family** (development only; one-sided NW p; Holm over 4)

| test | mean net (bp) | NW t | p | Holm p |
|---|---|---|---|---|
| S1 paper's multi-maturity factor (mean \|w\| 0.68, long 14%) | +0.29 | +0.20 | 0.42 | 1.00 |
| S2 ZN instead of ZF | −2.69 | −1.37 | 0.91 | 1.00 |
| S3 no EOM-1 overlap (first to fourth-last session) | −0.75 | −0.47 | 0.68 | 1.00 |
| S4 ν = 0.98 | −2.54 | −1.39 | 0.92 | 1.00 |

None passes.

**Kill criteria**
1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): mean −2.49 bp, t −1.38. **Reject.**
2. **Validation** (mean net ≤ 0 → reject): mean +3.40 bp, t 0.83. It passes on its own, but the
   point is moot. The gain comes from being short in 2021-2022 (+7.6 and +18.5 bp a month), the
   same short bet that lost in 2010-2015.
3. **L1 → L2:** not reached. My result gives no grounds to escalate to Grok or Antigravity or to
   run a holdout.

**Overall: rejected.**

## (c) Comparison with Cieslak and Povala

**Source.** I read the working-paper version, "Understanding bond risk premia": SED 2012 meeting
paper 771, version of 2011-12-24
(https://red-files-public.s3.amazonaws.com/meetpapers/2012/paper_771.pdf; abstract at
https://ideas.repec.org/p/red/sed012/771.html). The RFS 2015 article ("Expected Returns in
Treasury Bonds", RFS 28(10)) is paywalled and I did not read it, so its table numbers may differ.

**Construction: matches.**
- The paper's τ is a discounted moving average of past core CPI inflation. It uses ν = 0.9868
  (standard error 0.0025), estimated from surveys, truncated at N = 120.
- It uses the CPI available at month end: the τ for April uses inflation through March. That is
  our lag.
- Its cycles are residuals of y^(n) on [1, τ]. For the average yield it reports a slope of 1.24
  and R² 0.86 (eq. 10).
- Our 5-year GSW zero over 1971-2010+ gives b̂ 1.33-1.55 and R² 0.85-0.87. The cointegrating fit is
  reproduced.
- The paper says ν between 0.975 and 0.995 gives "negligible quantitative differences". Our S4
  (ν = 0.98) agrees: −2.54 against −2.49 bp.

**Horizon: the gap.**
- The paper's evidence is mostly at 12-month horizons: annual in-sample R² of 42-57% from the
  cycles, and about 30% out of sample (abstract). Its out-of-sample windows start in 1978, 1985
  and 1995 and end in 2009.
- At one month, its Table VIII (CRSP portfolios, 1972-2010) reports a standardised cf coefficient
  of about 0.19-0.20 for the 3-5 year bins (t about 4.3-4.9), with R² of only 0.03-0.04.
- Its error-correction table (Table II) gives a standardised cycle coefficient of −0.21 on the
  next month's change in y5 (t −3.5), with R² 0.06.
- So the paper implies a one-month correlation near 0.2. We measure 0.02 (development) and 0.07
  (validation) between z and the next-month ZF return. That is an order of magnitude lower, though
  imprecise with 103 and 47 months (standard error about 0.10).

**Why it fails after 2010.** The paper's sample ends in 2009-2010.
- From 2010 on, the 5-year yield sat persistently below the level its 1971-onward relation with
  trend inflation implies (zero bound, QE, a lower neutral rate).
- z averaged −1.14, so the rule was short almost throughout.
- The cycle did not revert through rising yields. It reverted, if at all, through the intercept
  drifting down (+0.89 → −0.42) as the regression absorbed the new regime.
- A short position bleeds ZF's positive carry and roll (always long earned +2.7 bp a month in
  development). It also sits against the month-end bid every month.
- Our power note said a pass needs an annual Sharpe of about 0.5. The paper's monthly R² of 3-5%
  would mean roughly 0.6-0.8 if it held. It did not hold here.

**The registration's expectations.**
- "2010-2015: short in a rallying market, which would lose." Confirmed: −4.8 to −15.3 bp a month
  in 2010, 2011 and 2014.
- "2022: strongly positive cycle, H1 long into the selloff." Not confirmed. Core inflation rose
  too, so with b̂ ≈ 1.5 the fitted yield rose with it, and z stayed negative (mean w −0.44 in 2022).
- H1 earned +18.5 bp a month in 2022 by being short, not long. The registered mechanism (high
  cycle, then long) did not operate in either window.

## (d) Data problems

1. **GSW vintage.** The GSW file is the latest vintage, and the Fed can revise old fits. The
   10-weekday `available_at` rule approximates release timing; it does not reconstruct vintages.
   The signal is very persistent, so this matters little, but the history is not a strict
   real-time replay.
2. **Stale curve.** Because of the 10-weekday lag, the curve used at each month-end is 14-17 days
   old. The decision sees the mid-month curve, not the month-end curve.
3. **CPI revisions.** CPILFESL is seasonally adjusted, and its seasonal factors are revised for five
   years each February. Only the latest vintage is held. Year-on-year changes are nearly, but not
   exactly, insensitive to this. The paper's argument that CPI is "not subject to revisions"
   applies to the unadjusted series.
4. **Missing marks.** 97 sessions per root have no 14:00-14:59 mark.
   - 7 month-ends moved 1-2 sessions earlier because of this (listed in `data_checks`).
   - 2020-02 and 2020-06 are not holiday-related and look like vendor gaps.
   - The 21-session momentum diagnostic is undefined at the first decision, because the extract
     starts on 2010-06-07.
5. **Month-ends before 2010.** The history before 2010 uses a GSW-date calendar for month-ends.
   This is immaterial for a monthly as-of lookup with a 10-weekday lag.

## (e) What I would change in round 2

Development is negative for H1 and for every secondary test. PROCESS 2a calls for no round 2 if
Claude and Codex both reject.

If a round 2 is run anyway, I would declare these before scoring, all on development:
1. **The paper's own factor:** c^(1) plus the average cycle, which is better conditioned, instead
   of the five collinear cycles. S1 got the coefficient signs right but the fit was unstable.
2. **A demeaned S1 z,** to remove the intercept's average term premium, so that the direction comes
   from the cycle rather than from the mean.
3. **No EOM-1 window** in any duration-value sleeve that would be combined with EOM-1. That is a
   portfolio question, not a new hypothesis: S3 already tested it, and it failed in development.

I would not try a rolling-window or time-varying-intercept cycle under this ID. That is a new
direction (an r*-adjusted anchor, close to HLW-1) and needs its own registration.

My recommendation: close CYCLE-1 as rejected at L1, and record the post-2010 regime break as the
reason.

## (f) In plain language

The idea is that bonds are a bargain when interest rates sit high relative to the inflation
people have grown used to, and bargains tend to pay off later. We measured "high relative to
inflation" with a long, slowly updating average of core inflation, exactly as the published paper
does. Each month we bought or sold 5-year Treasury futures according to it.

What happened:
- Since 2010, rates have been low relative to that inflation history almost all the time, so the
  rule kept betting against bonds.
- From 2010 to 2018 that lost about 2.5 bp a month, roughly USD 7,500 a month at USD 3k per bp,
  with no statistical support.
- From 2019 to 2022 the same bet against bonds made money, mainly in the 2022 selloff.
- The signal hardly moved, and it did no better than the simpler rule "rates are below their
  long-run average, so sell".

The rule fails the pre-registered test. The paper's effect is real over one-year horizons in
1971-2010. It did not show up in monthly trading after 2010.
