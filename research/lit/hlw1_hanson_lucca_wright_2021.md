# Hanson, Lucca and Wright (2021), "Rate-Amplifying Demand and the Excess Sensitivity of Long-Term Rates": notes for HLW-1

Claude, 2026-12-03. Pre-registration reading for HLW-1 / GK-401 (`research/signals/QUEUE_proposal_2026-12-03.md` §17).
No market data was read.

- Journal: *QJE* 136(3), 2021, 1719-1781, DOI 10.1093/qje/qjab011 (https://ideas.repec.org/a/oup/qjecon/v136y2021i3p1719-1781..html).
- Texts read in full:
  - NY Fed Staff Report 810, revised April 2021, with the internet appendix (https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr810.pdf).
  - The Harvard DASH open-access copy of the QJE article (https://dash.harvard.edu/server/api/core/bitstreams/c044803d-9860-48de-8237-576efcf66166/content).
    Its tables use Roman numerals (Table I = SR Table 1, and so on). The coefficients checked (Table III) are identical in both.
- Page numbers below are SR 810 printed pages; "App." is the internet appendix inside SR 810.

## Findings

1. **What is regressed. It is not 2-year on 10-year.** The baseline regressions (§1, p. 4) are:
   - eq. 1.1: y10(t+h) − y10(t) = a + β_h·[y1(t+h) − y1(t)];
   - eq. 1.2: the same with the 10-year *instantaneous forward* f10.
   - Inputs: GSW zero-coupon yields (nominal; real and inflation compensation from TIPS after 2000). Observations are end-of-month (or daily).
   - The short rate is the **1-year** yield. The 2-year (and 3- and 6-month) appear only as robustness (App. Table A.2).
   - h = daily, then 1, 3, 6 and 12 months.
   - Newey-West standard errors with lag ⌈1.5h⌉; p-values from Kiefer-Vogelsang fixed-b asymptotics (p. 5).
2. **Samples.**
   - August 1971 to December 1999 vs January 2000 to December 2019, monthly (N = 341 and 239-228).
   - Daily: 7,062 and 5,002 observations (App. Table A.2).
   - The break date is about 1999-2000 by Andrews sup-Wald tests and rolling windows (pp. 5-6, Figs. 2-3).
   - The authors read the break as a *gradual* change, not a discrete one.
3. **Key coefficients (Table 1, p. 32). 10-year yield on 1-year yield:**
   - Pre-2000: 0.56 / 0.46 / 0.48 / 0.50 / 0.56 (daily / 1m / 3m / 6m / 12m).
   - Post-2000: **0.87 / 0.66 / 0.44 / 0.34 / 0.23**.
   - For the 10-year forward (Panel B), post-2000: 0.49 / 0.26 / 0.06 / −0.02 / **−0.13**.
   - With the **2-year** as the short rate (App. Table A.2), post-2000: daily 0.87, monthly 0.78, annual 0.34. Pre-2000: 0.65 / 0.57 / 0.68.
4. **The reversal: local projections (eq. 2.3, p. 8; Table 3, p. 34).**
   - Regression: z(t+h) − z(t) on L_t, S_t, ΔL_t = L_t − L_{t−1} and ΔS_t (monthly), where L = y1 and S = y10 − y1.
   - Post-2000 coefficients on ΔL at h = 3 / 6 / 9 / 12 months:
     - 10-year yield: −0.11 / **−0.36\*** / −0.41\* / −0.20;
     - 10-year forward: **−0.30 / −0.52 / −0.71 / −0.74** (all p < 0.01);
     - slope S: **−0.77 / −1.23 / −1.74 / −1.90** (all p < 0.01);
     - level L: +0.66 / +0.86 / +1.33 / +1.70.
   - Pre-2000: nothing significant at h ≤ 9.
   - Magnitude in the authors' words (pp. 1 and 9): a 100 bp monthly rise in the 1-year lifts the 10-year 66 bp; 36 bp of it (more than half) is expected to reverse within 6 months.
   - The 6-month 10-year *yield* reversal has p = 0.07 only. The forward and slope reversals are strong.
5. **Where the reversal comes from.**
   - After a short-rate rise, short rates keep rising (level momentum, Fed gradualism; p. 9), and the curve flattens even more.
   - Net result: long yields fall back, and the **slope flattens predictably**.
   - In forwards, the effect is hump-shaped with its peak at about the 4-year forward. Yield changes are about flat beyond 5 years (App. Fig. A.3, pp. 18-19).
   - So 5-year and 10-year long legs should behave similarly, while the 30-year is not specifically supported.
6. **Return predictability, 10-year excess returns (eq. 2.5; Table 4, p. 35).**
   - Post-2000, a 100 bp rise in L over the prior 6 months predicts +166 bp 3-month excess return (p < 0.01, column 6). Pre-2000 there is none.
   - Untabulated: the predictability "generally dissipates after k = 6 months" (p. 9). **That is the reversal horizon: about 3-6 months, not days.**
7. **The implied trading rule, tested by the authors (App. A.2.5 and Table A.9, App. p. 20).**
   - Each month, hold the *slope-mimicking portfolio* (weights +1 on 1-year zeros and −0.1 on 10-year zeros, return ≈ ΔS/0.9; App. p. 12).
   - Position: long (steepener) if L fell over the last h months, short (flattener) if it rose. A variant scales the position by −(L_t − L_{t−h}).
   - Rebalanced monthly.
   - Post-2000 Sharpe, sign rule: h = 1 / 3 / 6 / 12 gives **0.43 / 0.53 / 0.63 / 0.58**; linear rule 0.36 / 0.56 / 0.43 / 0.42.
   - Pre-2000: −0.09 to 0.22.
   - These are gross, in-sample, with no costs and no t-statistics printed.
8. **Robustness (pp. 6-7; App. A.1).**
   - Results are similar with non-overlapping changes and Hansen-Hodrick errors (App. Table A.3).
   - Similar for swap, corporate and MBS yields (App. Table A.1), and for Canada, Germany and the UK (App. Table A.5).
   - Ending the post-2000 sample in **December 2008**: β_day = 0.77, β12 = 0.20 (p. 6), so the result is not driven by the zero lower bound.
   - Using the 1-year rather than the overnight rate also avoids that ZLB problem.
   - **No separate post-2008 or post-2013 subsample is reported.** Rolling 10-year windows of β12 − β1 (App. Fig. A.2) stay negative through the latest windows, which end in 2019. Exact values were not tabulated: **unverified**.
9. **Announcement days (§5.1, pp. 25-26; Table 7, p. 38).**
   - A monthly "news" index sums 1-year changes on FOMC, payrolls, CPI, PPI, retail sales and housing release days.
   - Controlling for the total monthly ΔL, announcement-day moves reverse *just as much* as other days.
   - FOMC-day moves reverse *more*: post-2000 coefficient −0.99 (p < 0.05) at 3 months and −0.74 (p < 0.1) at 6 months, from 1982 on.
10. **Mechanisms (§4; Tables 5-6).**
    - Evidence supports the mortgage refinancing channel and investor extrapolation (bond fund flows).
    - Reach-for-yield gets little support (App. Table A.10).
11. **Follow-ups found.**
    - Hillenbrand, "The Fed and the Secular Decline in Interest Rates", *RFS* 38(4), 2025, 981-1013 (https://ideas.repec.org/a/oup/rfinst/v38y2025i4p981-1013..html).
      Its abstract says nearly all of the 1989+ decline in long yields occurred in 3-day FOMC windows, i.e. persistent, not reversed.
      That sits in tension with finding 9. Only the abstract was read.
    - No study was found that re-tests the HLW reversal on 2020-2026 data (the hiking cycle). A Liberty Street post of July 2022 on the 2022 sell-off (seen only in a search summary, not read) does not appear to test it.
      **Out-of-sample status after 2019: unknown.**

## Implications for our pre-registration

**Parameters to fix in advance**

- **Primary (paper-faithful) rule, H1.**
  - At a fixed day each month (not month-end, which is EOM-1 territory; for example the 10th business day), compute ΔL_h = change in the 2-year yield over the prior h months.
  - Use a declared front-end proxy: ZT-implied or GSW 2-year. The paper used the 1-year. Declare the 2-year as our deviation, supported by App. Table A.2.
  - Hold a DV01-neutral ZT-ZN position of sign −sign(ΔL_h): flattener after a rise, steepener after a fall. Hold one month.
  - Declare h ∈ {1, 3, 6} with one primary (h = 6, the paper's best sign-rule Sharpe), and count every h.
- **The proposal's rule (2-session impulse above the 90th percentile, 20-session hold) is an extrapolation.** The paper tests *no* daily-impulse forecast, only the contemporaneous daily β. Keep it as H1b, labelled exploratory, with its threshold and hold (10 / 20 / 60) declared.
- **Long leg.** ZN as primary. Support for ZF is as strong (finding 5). Do not make ZB or UB primary.
- **FOMC handling.** The proposal skips FOMC windows, but the paper's FOMC-day impulses reverse *most* (finding 9). Declare both versions:
  - include FOMC-day moves in ΔL (paper-faithful);
  - exclude them (to keep FOMC-1 separate).
  - State which one is primary before running anything.

**Pitfalls**

- **Horizon mismatch.** The edge accrues over 3-6 months and decays after 6 (findings 4 and 6). A 20-session hold catches only the start. The 1-month h = 1 sign rule had the lowest Sharpe (0.43).
- **The slope flattening is partly level momentum** (finding 5).
  - With a 2-year short leg, the ZT leg is not the policy rate, so the momentum part is partly inside our own short leg.
  - Expect less than the paper's 1s10s effect.
- **Regime risk.**
  - The effect is post-2000 only. Its strength is tied to refinancing elasticity, which was low in 2023-2026 at high mortgage rates.
  - It is untested after 2019. Hillenbrand points the other way for FOMC moves.
  - The holdout (2023-2026) is the hardest regime for it.
- **Overlap.**
  - An HLW flattener after hikes and a carry steepener can coexist or offset, so record the correlation with CARRY-1.
  - Opposite sign to curve momentum.
- **Statistics.** The paper uses overlapping monthly windows with Kiefer-Vogelsang p-values. Our test should use non-overlapping holds, or HAC/fixed-b errors that match.

**Expected edge per trade (own arithmetic from Table 3, post-2000; treat as an upper bound)**

- Per +10 bp monthly rise in the short rate, the 10y-1y slope flattens about 7.7 bp over 3 months and 12 bp over 6 months.
- The 10-year forward falls about 3 bp (3m) to 5 bp (6m).
- For a one-month hold, prorated: roughly **2-4 bp** of 2s10s flattening per 10 bp impulse.
- After the 2-year-leg dilution and post-2019 decay: **1-2 bp** is the planning figure, against about 0.2 bp of desk cost for two legs. That is 5-10x, consistent with the proposal.
- Noise is large: 2s10s monthly SD of several bp, and post-2000 slope adjusted R² is only 0.16 / 0.24 at 3 / 6 months, much of it from the level and slope controls (Table 3). Power comes from the number of months or events, not from size per trade.
