# COI-1 study report: Claude, round 1 (run `claude-r1-20261204`)

All numbers come from `study.py` → `results.json`. The decision cost is `desk-v1` at USD 3k DV01 per
order, and the stress is `tick-v1`. Returns are monthly, in yield bp per unit, where one unit is USD
3k DV01. Development and validation are always reported separately and never pooled.

## (a) What I did, and every deviation

I implemented the pre-registration (`../README.md`) as written. Sections 1 to 7 map to the code as
follows:

- **Open interest (OI).** `monthly_oi()` gives the CFTC table already joined to each month-end
  decision (1990-01 .. 2022-12). I check that every row was released strictly before its decision
  and that every OI value is positive.
- **Growth.** For each root, x = log(OI_t / OI_{t-1}). A root counts only after it has 13 decisions
  with a report. Entry dates are 1991-01 for most roots, NG 1991-05, HE 1997-05 and RB 2007-02;
  `data_checks` lists them all. Within each sector I take the median growth over the roots that have
  both values. Overall growth is the mean over the sectors present. g is the mean of the last 12
  overall growths. z is the expanding z-score of g against earlier g values from 1991, with at least
  60 of them. The first z is in 1996, so z is defined at every study decision.
- **H1.** The target is w = clip(−z, −1, 1) units of ZN. The rule trades only when
  |target − held| ≥ 0.25. The position starts flat before the 2010-06 decision and the path runs
  continuously from development into validation.
- **Marks, returns and rolls** follow PROCESS 2b (C1):
  - The mark is the 14:59 bar of the front contract, or the last bar from 14:00 to 14:59.
  - The grid is the set of marked sessions.
  - A daily return stays within one contract: `1e4 (P_d/P_prev − 1)/D`.
  - The position held after session a is in the front contract of the next grid session. It
    therefore rolls at 15:00 on the session before the switch.
  - A month's P&L is the sum of the daily returns over [fill_k, fill_k+1).
  - Summing daily returns and compounding over a month differ by 0.002 bp on average and by at most
    0.74 bp, measured on 99 always-long months without a roll.
- **Costs.** A trade costs |Δw| orders. A roll costs |w_old| + |w_new| orders, which is 2|w| when
  the weight is unchanged. Each order pays the desk cost at 3k. The stress cost per order is half of
  (one tick + USD 2.50 per contract). Ticks are looked up by instrument id, symbol and date.
- **Benchmarks, diagnostics, the 6 secondary tests (development only, Holm one-sided), the deflated
  Sharpe over all 9 evaluated variants, and the kill criteria** are all in `results.json`.
- **Causality self-check.** At each of the 151 decisions I replace with noise every input dated
  after that decision: ZT, ZF and ZN closes from 15:00, CFTC rows released at or after the decision,
  CME daily OI available at or after it, and commodity marks of later decisions. I then re-run the
  whole pipeline. Every z, decision weight and grid position path at or before the cutoff is
  unchanged (91,808 values compared). Three positive controls each changed the z they target at
  6 of 6 checked decisions: tripling the CFTC OI, the last CME OI, or the commodity marks usable at
  the decision. Months add up exactly: 151 decisions = 103 development + 47 validation + 1 listed.
  The listed month is 2022-12, which has no next 15:00 mark in the extract.

Deviations and interpretations (none chosen after seeing results):

1. **Decisions without a 15:00 ZN mark.** Seven decisions have no mark: 2010-12-31, 2013-11-29,
   2014-11-28, 2019-11-29, 2020-02-28, 2020-06-30 and 2021-05-31. For these, the order fills at the
   first later marked session, one session late.
   - I did not fill at the previous marked session. That would have been look-ahead: for
     2021-05-31, the report the decision uses was released at 15:30 New York on 2021-05-28, after
     that day's 15:00 mark.
   - The same seven sessions apply to ZT and ZF.
2. **Missing commodity marks.** The commodity-return signal (benchmark b, S4) is undefined at 7
   decisions where the month-end commodity marks are missing (holidays and early closes), or are
   missing 12 months earlier: 2013-11, 2014-11, 2015-11, 2019-11, 2020-11, 2021-05 and 2022-05.
   - The rule keeps its position at those decisions; the month is still scored.
   - Benchmark b and S4 become active at 2012-06, as registered: 12 months for the return plus 12
     earlier values for z.
3. **S3 seed.** CME growth first exists at 2010-07, because the CME table starts on 2010-06-07 and
   growth needs a month-earlier level. The seed is therefore CFTC overall growth through 2010-06,
   one month later than the "2010-05" in the registration.
   - Root entry in S3 follows the CFTC 13-report rule. Requiring 13 months of CME data would have
     left S3 undefined until 2011-06.
   - KE has no CME OI before 2013-12, so it enters S3 at 2014-01.
4. **Commodity return** is the 12-month log change of the extract's front-contract mark. It is a
   spliced front series, so calendar spreads at the rolls are included. It is not an investable
   excess return: the extract has no second-contract marks.
5. **Benchmark (a)** takes its size from H1's development mean |w| (0.559), as registered. That is
   an in-sample size, so it is excluded from the causality comparison.
6. **The level diagnostic** is the GSW 10-year at the decision minus the mean of every earlier usable
   daily GSW 10-year since 1971, rather than a mean over month-ends.

## (b) Results and verdict

H1, monthly, net at desk-v1 at 3k per order:

| window | months | mean \|w\| | long / short | gross bp | net bp | NW t | Sharpe (ann.) | stress net bp | USD/month |
|---|---|---|---|---|---|---|---|---|---|
| development | 103 | 0.56 | 58% / 42% | 2.68 | **2.67** | **2.28** | 0.71 | 2.62 | 8,000 |
| validation | 47 | 0.80 | 85% / 15% | −6.30 | **−6.32** | **−2.06** | −1.04 | −6.38 | −18,971 |

How concentrated the development result is:

- **Extremes.** The best month is +50.0 bp and the worst −34.6 bp. The mean is 2.20 without the
  best month and 3.03 without the worst.
- **Leave one year out.** The NW t ranges from 1.42 to 2.79.
- **By year.**
  - 2011 earned +9.4 bp/month.
  - 2014, 2016 and 2018 each earned about +4.2 to +4.8.
  - 2010, 2013 and 2015 were slightly negative.
- **Validation by year.** 2019 +3.7, 2020 −2.6, 2021 −10.9, 2022 −16.2. The rule was long (z < 0)
  through the 2022 sell-off.

Benchmarks (reported, not tests), as net bp and NW t:

- **(a) Always long at 0.559 units.** Development 1.72 (t 1.49); validation −1.18 (t −0.47). H1
  minus (a): development +0.95 (t 0.57); validation −5.15 (t −2.50).
- **(b) The H1 rule on the commodity-return z (from 2012-06).** Development 1.80 (t 1.60, 79
  months); validation **+6.07 (t 2.21)**. H1 minus (b) on common months: development +0.34 (t 0.29,
  79 months); validation **−12.39 (t −2.42)**.
- Open interest therefore adds nothing over the 12-month commodity return in development, and loses
  heavily to it in validation.

Diagnostics:

- **Correlation of w with the level-value signal** (GSW 10-year minus its expanding mean): −0.23 in
  development and +0.08 in validation.
- **IC.** The correlation of −z with next month's ZN return is +0.19 in development and −0.34 in
  validation.
- **Commodity-return z.** z correlates with the commodity-return z at 0.72 in development and 0.54
  in validation.
- **CFTC versus CME growth, 2010-2022.** The median per-root correlation of monthly x is 0.65 (range
  0.21 for ZS to 0.88 for HE). The correlation of g is 0.92 over 139 months. In development, the S3
  z correlates with the H1 z at 0.89.

Secondary family (development only; one-sided NW p; Holm over 6):

| test | months | net bp | NW t | p | Holm p |
|---|---|---|---|---|---|
| S1 Treasury OI | 103 | −0.54 | −0.59 | 0.72 | 0.72 |
| S2 ZT | 103 | 1.58 | 2.19 | 0.014 | 0.071 |
| S3 CME OI | 103 | 1.82 | 1.80 | 0.036 | 0.071 |
| S4 OI + commodity return | 79 | 2.48 | 2.16 | 0.015 | 0.071 |
| S5 ZF | 103 | 2.50 | 2.09 | 0.018 | 0.071 |
| S6 energy + metals | 103 | 2.93 | 2.41 | 0.008 | **0.047** |

S2, S3 and S5 are the same signal or close to it, so the family is highly dependent and Holm is
conservative here. The deflated Sharpe of H1 in development, over 9 trials, is 0.76 (monthly SR 0.20
against an SR0 of 0.14).

**Kill criteria:**

1. **Development: pass.** Net is +2.67 bp > 0 and NW t is 2.28 ≥ 1.5.
2. **Validation: reject.** Net is −6.32 bp ≤ 0.
3. **L1 → L2** does not apply.

**Verdict: reject.**

S6 clearing Holm at 5% in development does not rescue the signal. S6 is a development-only
secondary test, it shares H1's sign and timing, and the hypothesis it belongs to failed validation.

## (c) Comparison with Hong and Yogo (2012)

The registration cites Hong and Yogo's result for 1966-2008: 12-month commodity OI growth predicts
lower 10-year Treasury returns, with a standardised coefficient of −0.32 and a heteroskedasticity-
consistent t of −3.11 (Table 7). It also notes that OI drives out commodity returns.

- **Development, 2010-2018.** The sign survives in this out-of-sample period. The IC of −z is +0.19,
  slightly above the 0.16 the registration's power section required.
- **Validation, 2019-2022.** The relation reverses sharply (IC −0.34). In 2021-2022 commodity OI was
  not growing fast relative to its own history: z averaged −0.26 in 2021 and −1.57 in 2022. So the
  rule stayed long duration while yields rose.
- **Commodity returns did better.** They captured the 2021-2022 inflation shock: z_ret averaged
  +2.1 in 2021. This is the opposite of the paper's finding that OI drives out returns.
- **The registration's expectations.** Section 6 expected fast OI growth, and hence a short, in
  2021-2022. The data contradict that. The other expectation, long in 2015, holds: mean w was +0.89.
- **Index investing.** The registration raised the possibility that index investing after 2004
  changed what OI measures. Margin-driven deleveraging in 2022 is one candidate explanation.
  - I did not test this.
  - I have no source for it in this study, so it is a conjecture.
- **What I do not compare.** I do not reproduce the paper's statistic. Its standardised coefficient
  is not directly comparable to a monthly IC.

## (d) Data problems

- **CFTC release times are reconstructed.** The extract estimates them from schedules and an archive
  snapshot, which may contain later corrections. Report ages at the study decisions are a median of
  9 days and a maximum of 44 (2019-01-31, during the 2018-19 shutdown).
- **Repeated reports.** At 2019-01-31 no new CFTC report had been released since the December
  decision, so all 19 commodity roots reuse that report and x = 0 that month.
- **Coverage gaps.** ZO is missing in parts of 2020 and most of 2022, and PA in 2000-2002. HE, RB
  and UB start late. All of these drop out of the sector median where a value is missing.
- **ZN marks.** 97 sessions have no ZN mark, and 7 of them are decision sessions (deviation 1).
- **Commodity marks.**
  - 164 of 2,869 are missing.
  - 50% use the fallback bar (the last bar before 14:59).
  - KE has no marks before 2013-12.
- **Commodity return.** The spliced front series (deviation 4) adds roll-gap noise, mostly in NG and
  the energy contracts.
- **CME daily OI** lags its decision by a median of 1 day and at most 4.
- **Before 2010-06** the decision calendar is a weekday approximation, which matters only for the
  signal's burn-in.

## (e) What I would change in round 2

H1 is rejected, and round 2 should not rescue it. The useful additions would be:

- An S6 validation read, labelled exploratory. It cannot change the verdict.
- A check that z in 2021-2022 does not depend on the CFTC reconstruction, using CME OI (S3 z in 2022
  is also −1.55, so it probably does not).
- Second-contract commodity marks, so that benchmark (b) becomes a roll-adjusted excess return.
- A look at whether the commodity-return rule (benchmark b, +6.1 bp in validation) deserves its own
  pre-registration as a separate candidate. It was not tested here.

## (f) In plain language

The idea is that when traders hold many more commodity futures contracts than a year ago, the
economy and inflation are heating up, so bond prices should fall and the trade is to short 10-year
Treasury futures. From 2010 to 2018 this worked modestly, about USD 8,000 a month at USD 3k DV01 of
risk. Most of that came from staying long while yields fell, and it was no better than simply
following commodity prices. In 2019-2022 it failed badly: commodity open interest shrank in 2022 just
as inflation took off, so the rule stayed long bonds through the worst bond sell-off in decades and
lost about USD 19,000 a month. The signal is rejected.
