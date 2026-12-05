# VVR-1 round 1 · Codex

**Reject H1 at L1.** ZF earned **+0.953 yield bp per month** net in development with
Newey–West t **1.03**, below the required **1.50**. Validation earned **+1.414 bp per month**.
The paired gain from including volume changed sign between the two windows.
[Pre-registration](../README.md)

## Registered rule and accounting

I used each equity row's UTC availability time for the complete session. In this extract it is
17:00 New York, after the 15:59 bar closes. Each row entered the first 15:00 month-end decision
strictly after it became available. This assigns the last equity session of a month to the next
decision. The 16:00 clock in the registration overview describes the close used for returns.
Full-session volume requires the later timestamp. I used the same-contract ES close pair and
the matched daily ES plus MES dollar turnover, with MES entering from May 6, 2019. A day enters
both monthly means when both the return and combined turnover are usable. The volatility-only
benchmark uses that same daily sample. [Extract builder](../../../../scripts/study_extract_vvr1.py)

The first full input month was July 2010. The first tranche opened in July 2011. A tranche expires
at the twelfth subsequent month-end decision and the sum of live tranches is the next target.
Results book gross mark-to-mark P&L and orders in the calendar month of the mark. July 2011 enters
with its opening cost and zero gross P&L. January 2019 carries its live development tranches into
validation. December 2022 includes its scheduled rebalance at the December 30 mark and uses
mark-to-market treatment at the extract cutoff.

C1 uses the 14:59 bar close, with the last available bar from 14:00 through 14:59 as fallback.
When the session calendar specifies a month-end with no C1 mark, I form the signal at the
scheduled 15:00, carry the position, and execute at the first subsequent C1 mark. This is the
execution convention for the seven scheduled dates in the coverage table below. A return into a
roll mark uses the contract held into that mark. The next return starts from the new contract's
mark on that same day. A mark-to-mark price return is multiplied by 10,000 and divided by the
registered fixed duration, with positive yield-bp P&L for a long position when price rises.
[Shared conventions](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews)

I charged the absolute change in target at the `desk-v1` cost for one USD 3,000 DV01 order. A roll
charges both legs on carried inventory, then any same-mark target change trades the new
contract. The `tick-v1` stress splits one tick plus USD 2.50 per native-contract round trip evenly
between the two orders, using each leg's own price and tick matched by instrument ID, symbol and date.
The always-long benchmark starts at the same July 2011 decision. Monthly long, short and flat
shares use post-decision targets. Monthly rows also give the mean pre-return position across
that month's valid marks. [Cost convention](../../PROCESS.md#3-costs-which-model-decides-and-its-version)

## H1 and benchmarks

P&L is in yield bp per calendar month at USD 3,000 DV01. Both windows use the registered
automatic Newey–West lag of 3. The second t column uses lag 12. Sharpe is the monthly
mean divided by the sample standard deviation, annualized by √12. A hit is a strictly positive
net month. The paired difference compares net P&L on the same calendar months.

| Rule | Window | Months | Gross bp | Desk net bp | Stress net bp | Desk net USD | NW t | Lag-12 t | Net Sharpe | Net hit |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | Dev. | 90 | +0.961 | +0.953 | +0.917 | +2,859 | 1.03 | 1.03 | 0.35 | 44.4% |
| H1 | Val. | 48 | +1.423 | +1.414 | +1.378 | +4,243 | 0.64 | 0.68 | 0.40 | 50.0% |
| Always long | Dev. | 90 | +1.567 | +1.554 | +1.496 | +4,662 | 0.94 | 0.97 | 0.30 | 51.1% |
| Always long | Val. | 48 | −2.783 | −2.796 | −2.854 | −8,389 | −0.60 | −0.46 | −0.35 | 47.9% |
| Volatility only | Dev. | 90 | +1.303 | +1.296 | +1.267 | +3,889 | 1.67 | 1.83 | 0.58 | 43.3% |
| Volatility only | Val. | 48 | +0.505 | +0.497 | +0.461 | +1,490 | 0.23 | 0.27 | 0.13 | 50.0% |
| H1 − volatility only | Dev. | 90 | — | −0.343 | — | −1,029 | −0.81 | −0.80 | −0.26 | 31.1% |
| H1 − volatility only | Val. | 48 | — | +0.918 | — | +2,754 | 1.70 | 1.38 | 0.84 | 45.8% |

H1's mean absolute target was **0.481** in development and **0.403** in validation. The
long, short and flat shares were **38.9%, 52.2%, 8.9%** and **60.4%, 31.3%, 8.3%**,
respectively. Volatility-only mean absolute targets were 0.367 and 0.410. The paired
validation gain falls to **+0.138 bp/month** with 2022 removed, with t **0.48**.

| Net rule and window | Best month (bp) | Mean without best | Worst month (bp) | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| H1 dev. | Jan 2016 (+32.15) | +0.603 | Jan 2015 (−33.40) | +1.339 | [0.31, 1.65] |
| H1 val. | Mar 2022 (+50.36) | +0.373 | Sep 2022 (−24.48) | +1.965 | [0.06, 0.97] |
| Always long dev. | Jan 2015 (+50.10) | +1.009 | Nov 2016 (−49.66) | +2.129 | [0.53, 1.32] |
| Always long val. | Mar 2020 (+73.25) | −4.415 | Mar 2022 (−75.54) | −1.249 | [−1.55, 1.01] |
| Volatility only dev. | Dec 2018 (+31.14) | +0.961 | Aug 2017 (−12.95) | +1.456 | [1.02, 1.85] |
| Volatility only val. | Mar 2022 (+37.77) | −0.296 | Sep 2022 (−36.72) | +1.288 | [−0.15, 0.52] |
| H1 − volatility only dev. | Nov 2016 (+16.54) | −0.533 | Jan 2015 (−25.05) | −0.066 | [−1.88, −0.08] |
| H1 − volatility only val. | Mar 2022 (+12.59) | +0.669 | Aug 2019 (−6.85) | +1.083 | [0.48, 2.13] |

The H1 leave-one-year-out lag-12 t ranges were [0.31, 1.77] and [0.07, 1.19]. Those
calculations preserve the calendar gap left by the omitted year. The yearly means show the
importance of the 2022 selloff to the validation comparison.

| Year | Months | H1 net bp/mo | Always long | Volatility only | H1 − volatility only |
|---|---:|---:|---:|---:|---:|
| 2011 | 6 | +0.25 | +10.59 | +0.25 | 0.00 |
| 2012 | 12 | +1.43 | +2.59 | +0.82 | +0.61 |
| 2013 | 12 | +1.01 | −3.61 | +1.56 | −0.54 |
| 2014 | 12 | −2.23 | +5.18 | −0.65 | −1.58 |
| 2015 | 12 | −3.46 | +2.82 | −1.09 | −2.36 |
| 2016 | 12 | +4.81 | +0.58 | +2.70 | +2.10 |
| 2017 | 12 | +0.04 | −0.14 | +0.84 | −0.80 |
| 2018 | 12 | +5.42 | −1.06 | +5.42 | 0.00 |
| 2019 | 12 | +2.78 | +4.87 | +3.20 | −0.42 |
| 2020 | 12 | −2.31 | +11.59 | −2.27 | −0.04 |
| 2021 | 12 | −0.20 | −5.29 | −1.08 | +0.88 |
| 2022 | 12 | +5.39 | −22.36 | +2.13 | +3.26 |

### Kill criteria

| Gate | Requirement | Result |
|---|---|---|
| 1. Development | Net > 0, automatic-lag t ≥ 1.50 and lag-12 t ≥ 1.00 | **Reject.** Net and lag 12 cleared their thresholds. Automatic-lag t was 1.03. |
| 2. Validation | Net > 0 | **Pass the standalone criterion** at +1.414 bp/month. |
| 3. L1 to L2 | Both gates clear before blind replication and a one-time holdout | **Ineligible.** Holdout performance and the conditional TAIL-1 merge are unevaluated. |

The paired volatility-only comparison is a benchmark under the final registration. The
earlier queue card described incremental value as a falsifier. [Queue card](../../QUEUE_proposal_2026-12-04b.md)

## Secondary family and diagnostics

S1 takes an arithmetic mean of the constituent VVR levels before the log change. It includes RTY
as soon as covered, in the July 2017 input bucket. That changes the basket entering the
year-over-year comparison. S2 subtracts the mean of earlier decisions and divides by their
sample standard deviation, requires 24 earlier finite signals, clips at ±1, and opens the first
scaled tranche in July 2013. S3 holds a single position for one decision interval. S4 and S5
apply H1 weights to ZN and ZT.

| Development test | Months | Desk net bp/mo | NW t | Lag-12 t | One-sided p | Holm p | Holm p, lag 12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1 Equity basket | 90 | −0.196 | −0.20 | −0.20 | 0.579 | 0.579 | 0.581 |
| S2 Expanding z-score | 66 | +1.394 | 1.56 | 1.82 | 0.059 | 0.295 | 0.172 |
| S3 One-month hold | 90 | +1.845 | 1.12 | 1.42 | 0.132 | 0.526 | 0.310 |
| S4 ZN | 90 | +0.966 | 1.01 | 0.99 | 0.155 | 0.526 | 0.482 |
| S5 ZT | 90 | +0.538 | 0.80 | 0.73 | 0.212 | 0.526 | 0.482 |

| Secondary | Best month (bp) | Mean without best | Worst month (bp) | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| S1 | Dec 2013 (+29.29) | −0.528 | Jan 2015 (−50.10) | +0.364 | [−0.82, 0.49] |
| S2 | Jan 2016 (+34.29) | +0.887 | Aug 2017 (−11.01) | +1.584 | [0.56, 1.85] |
| S3 | Jan 2015 (+50.10) | +1.302 | Jun 2016 (−41.41) | +2.331 | [0.31, 1.46] |
| S4 | Jan 2016 (+31.27) | +0.626 | Jan 2015 (−34.68) | +1.367 | [0.30, 1.74] |
| S5 | Dec 2018 (+27.54) | +0.235 | Jan 2015 (−18.77) | +0.755 | [−0.002, 1.53] |

The five one-sided p-values use the upper normal tail of the HAC t-statistic and test for
positive net mean. The smallest Holm-adjusted p is 0.295. S2 excludes 24 more warm-up months
than H1 and its t falls to 0.56 under one annual exclusion. The conventional deflated Sharpe
probabilities for H1, using all eight evaluated rules, were **0.470** in development and
**0.519** in validation. With the six hypothesis rules they were 0.476 and 0.523. The
cross-trial dispersion was fit on the rules' common development months, July 2013 through
December 2018, and carried into the validation calculation. Conventional deflated Sharpe
uses the count of observed months and ignores dependence from overlapping tranches.

The H1 target's Pearson correlation with the 12-month ES return sign was **−0.459**
in development and **−0.363** in validation. This is the diagnostic proxy, built by summing
available same-contract 15:59 ES log returns across the preceding 12 decision buckets.
Exact XMOM-1 reconstruction requires its 14:55 marks and its chain of pre-switch roll
marks, which are unavailable in this extract. Under the decomposition
`S = Δlog(mean |r|) − Δlog(mean dollar volume)`, the two signed contributions agree in
**21/90 (23.3%)** and **12/48 (25.0%)** of months. The raw volatility and volume changes
agree in 76.7% and 75.0% of months. [XMOM-1 registration](../../XMOM-1/README.md)

## Data coverage and checks

- The Treasury calendar contains 3,238 sessions with 3,141 valid C1 marks per root. ZF and ZN
  used the 14:59 bar on every marked session. ZT used two fallbacks. All 50 scheduled roll
  anchors per root carry a valid mark for each leg and the eligible returns reconcile by
  contract. The front map chooses the next session's front using the previous session's
  full volume. The registered roll at 15:00 on the preceding marked session treats that
  map as given. This leaves a timing limitation for live execution because the map uses
  information collected through the full session. [Roll reference](../../../../src/ustalpha/data/reference.py)
- The ES table has 3,048 same-contract close pairs in 3,239 rows. The decision inputs use
  3,046 pairs after an unusable MES launch-day mark and the final equity row released after
  the last decision. Full input months have at least 16 matched ES pairs. The extract flags
  96 shortened equity sessions. Missing endpoint pairs can also affect the following trading
  day. Available pairs determine both means without imputing prices or turnover.
  [Extract coverage](../../../data_reports/coi1_vvr1_extracts.md)
- Development reconciles to 90 scored plus 13 listed warm-up months. Validation scores all
  48 months. S2 reconciles to 66 scored plus 37 listed warm-up months. The December 2010
  delay preceded the trading sample. Six dates with active signals require the same delayed
  execution rule. The February 2020 session has later bars after the gap, while the June
  2020 snapshot ends at 10:10 New York.

| Scheduled 15:00 | First C1 mark |
|---|---|
| 2010-12-31 | 2011-01-03 |
| 2013-11-29 | 2013-12-02 |
| 2014-11-28 | 2014-12-01 |
| 2019-11-29 | 2019-12-02 |
| 2020-02-28 | 2020-03-02 |
| 2020-06-30 | 2020-07-01 |
| 2021-05-31 | 2021-06-01 |

I perturbed the inputs in every equity row with availability after each of 151 decision
cutoffs and recomputed all earlier signals and targets. An independent prefix check used
`assert_causal`. I also perturbed the complete future OHLC suffix at every decision cutoff
for each replayed root window. The tests held clock and contract flags fixed, re-extracted
C1 prices, and matched earlier Treasury positions and P&L. Synthetic checks cover the
exact bar boundary, delayed execution, same-contract return arithmetic, roll and reversal
charges, tranche expiry and z-score warm-up. A separate replay reproduced H1 and both
benchmarks month by month, including stress and both HAC t-statistics.

## Comparison with Schraeder, Sojli, Subrahmanyam and Tham

The paper uses the yearly change in log equity volatility-to-volume from CRSP stocks to
predict 12-month Treasury excess returns. Its internet appendix, table IA.6, reports
univariate slopes of 0.743 for two-year bonds and 1.756 for five-year bonds, bootstrap p
values of 0.01 and 0.03, and R² around 0.03–0.05 over 1964–2018. The cited controlled
2009–2018 estimate is 0.669 with bootstrap p below 0.001 in table IA.3.
[Journal article](https://doi.org/10.1017/S0022109022000497) · [Internet appendix](https://static.cambridge.org/content/id/urn:cambridge.org:id:article:S0022109022000497/resource/name/S0022109022000497sup001.pdf)

This study uses futures turnover as the proxy for all-stock activity, thresholds the signal
at zero, and scores net ZF P&L monthly. Its validation years begin after the paper's sample.
The 90 development months span about 7.5 years of heavily overlapping 12-month exposures.
The registration's power estimate was t around 0.5 at the paper's effect size. This reject
applies to the registered ES/MES-to-ZF rule. The shorter sample gives little leverage on the
paper's stock-market mechanism.

## Round 2

If review reopens the work, I would freeze the missing-mark execution rule, terminal valuation
and a point-in-time Treasury roll calendar before scoring. For a new hypothesis on the volume
mechanism, I would pre-register the paired gain over the volatility-only rule as the primary
statistic and prioritize a long stock-level turnover history. A common-sample comparison would
be necessary before interpreting the stronger nominal S2 t as evidence for scaling.

## In plain language

The rule asks whether equity volume helps choose when to own five-year Treasury futures.
Its strongest validation month came in March 2022, when the always-long position had its
worst month. Across the earlier sample, a rule based on volatility alone earned more per month.
The evidence for adding turnover depends on which years the rule is tested in.

## Reproduction

Run the command below with `USTALPHA_DATA_DIR` set to the frozen VVR-1 extract and the locked
environment installed.

```sh
UV_OFFLINE=1 UV_NO_SYNC=1 UV_NO_ENV_FILE=1 PYTHONDONTWRITEBYTECODE=1 \
  UV_CACHE_DIR=research/signals/VVR-1/codex/.uv-cache \
  uv run --locked python research/signals/VVR-1/codex/study.py
```

[Monthly results and exclusions](results.json) contain 11 candidate-window evaluations
across eight distinct candidates. [Trial records](trials.jsonl) log two scalars per evaluation
and identify the exact study script by SHA-256.
