# INTL-1 · Independent L1 replication

**Reject H1 at the development gate.** The mean was below zero before costs, and the
desk-net Newey–West t-statistic missed the 1.5 threshold. Validation cleared its positive-mean
gate and beat the matched-exposure long benchmark. L2 promotion, the conditional CYCLE-1 merge,
and the holdout gate were inapplicable to this run.

## Weekly results

P&L is in yield-equivalent bp per week at USD 3,000 DV01 per unit. The hit rate counts strictly
positive desk-net weeks, including flat weeks in the denominator. Sharpe is annualized at 52 weeks.

| Sample | Weeks | Gross | Desk net | Tick stress net | Desk net USD/week | NW t | Sharpe | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 447 | −0.067 | **−0.072** | −0.086 | −215 | **−0.23** | −0.08 | 49.9% |
| Validation | 208 | +0.697 | **+0.692** | +0.677 | +2,077 | **+1.43** | +0.61 | 51.9% |

| Sample | Mean absolute position | Long / short / flat | Rebalance weeks | Mean absolute change | Mean order units incl. rolls |
|---|---:|---:|---:|---:|---:|
| Development | 0.584 | 61.1% / 38.7% / 0.2% | 82 | 0.070 | 0.161 |
| Validation | 0.628 | 60.1% / 39.9% / 0.0% | 44 | 0.085 | 0.182 |

The always-long benchmark holds 0.584 units in both samples. This matches H1's realized development
mean absolute exposure and is a retrospective comparison in development. H1 minus the benchmark
uses paired weekly desk-net differences.

| Sample | Long benchmark, bp/week | Bench NW t | H1 minus benchmark, bp/week | Paired NW t |
|---|---:|---:|---:|---:|
| Development | +0.442 | +1.54 | −0.514 | −1.09 |
| Validation | −0.271 | −0.51 | +0.963 | +1.70 |

| Desk-net series | Sample | Best week starting / bp | Mean without best | Worst week starting / bp | Mean without worst | Leave-one-year-out t range |
|---|---|---|---:|---|---:|---:|
| H1 | Development | 2010-12-03 / +31.00 | −0.141 | 2011-07-01 / −22.20 | −0.022 | [−0.52, +0.55] |
| H1 | Validation | 2022-11-04 / +29.93 | +0.551 | 2022-07-01 / −25.62 | +0.819 | [+0.64, +1.81] |
| Long benchmark | Development | 2011-08-05 / +20.67 | +0.397 | 2013-06-14 / −24.25 | +0.498 | [+0.78, +1.90] |
| Long benchmark | Validation | 2020-02-26 / +32.75 | −0.431 | 2022-03-18 / −23.17 | −0.160 | [−1.18, +0.91] |
| H1 minus long | Development | 2013-06-14 / +51.74 | −0.631 | 2011-10-28 / −35.96 | −0.434 | [−1.51, −0.10] |
| H1 minus long | Validation | 2022-03-18 / +44.98 | +0.751 | 2020-06-05 / −30.28 | +1.114 | [+0.68, +2.90] |

Bartlett Newey–West uses the registered lag formula, giving 5 in development and 4 in validation.
The one-sided 95% upper bound for the development mean is +0.451 bp/week. The sample leaves room
for a small positive mean. The preregistration estimated power from only a handful of spread
cycles and a scaled paper t of roughly 1.65. The H1 deflated Sharpe probabilities are 0.108 and
0.702. Both use the dispersion of weekly Sharpes across the six development rules, with each
sample's own weekly return moments. The benchmark is descriptive. [Preregistration](../README.md)

### By decision year

| Sample | Year | Weeks | Gross bp/week | Desk-net bp/week | Stress bp/week | NW t | Mean absolute position | Short weeks | Long benchmark net bp/week |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 2010 | 30 | +0.318 | +0.312 | +0.291 | +0.14 | 0.724 | 96.7% | +0.483 |
| Development | 2011 | 52 | −1.973 | −1.978 | −1.997 | −2.06 | 0.585 | 100.0% | +2.114 |
| Development | 2012 | 52 | −0.640 | −0.643 | −0.652 | −0.75 | 0.757 | 100.0% | +0.491 |
| Development | 2013 | 52 | +0.662 | +0.657 | +0.642 | +0.76 | 0.491 | 55.8% | −0.522 |
| Development | 2014 | 52 | +0.773 | +0.771 | +0.763 | +1.96 | 0.272 | 0.0% | +1.087 |
| Development | 2015 | 53 | +0.402 | +0.398 | +0.384 | +1.13 | 0.254 | 18.9% | +0.388 |
| Development | 2016 | 52 | −0.199 | −0.203 | −0.216 | −0.38 | 0.335 | 1.9% | −0.110 |
| Development | 2017 | 52 | +0.199 | +0.193 | +0.176 | +0.24 | 0.921 | 0.0% | +0.067 |
| Development | 2018 | 52 | +0.007 | +0.003 | −0.011 | +0.00 | 0.984 | 0.0% | +0.001 |
| Validation | 2019 | 52 | +1.752 | +1.746 | +1.730 | +1.64 | 0.806 | 0.0% | +0.818 |
| Validation | 2020 | 53 | −0.060 | −0.065 | −0.079 | −0.09 | 0.833 | 84.9% | +1.100 |
| Validation | 2021 | 52 | +0.870 | +0.867 | +0.858 | +1.59 | 0.289 | 57.7% | −0.662 |
| Validation | 2022 | 51 | +0.233 | +0.226 | +0.203 | +0.16 | 0.579 | 15.7% | −2.408 |

H1 was short every week in 2011–2012 and long every week in 2017–2018. Its position correlated
+0.65 in development and +0.78 in validation with the US yield less its expanding mean through
the prior decision. Omitting 2019, which overlaps the paper's sample, leaves a positive validation
mean and lowers the NW t to +0.64. Much of the relative gain versus always long came from 2022.

### Development-only secondary family

The five tests use the same 447 weeks. The one-sided p-values use Student t tails with the HAC
standard error and 446 degrees of freedom. Holm adjusts over five tests. Each extreme column
gives the starting date, the week's desk-net bp, and the mean after removing it.

| Rule | Desk net bp/week | NW t | Raw p | Holm p | Best week / bp / mean without | Worst week / bp / mean without | Leave-one-year-out t range |
|---|---:|---:|---:|---:|---|---|---:|
| S1 · Prior 156-week spread z-score | +0.408 | +1.16 | 0.123 | 0.493 | 2012-03-09 / +25.90 / +0.350 | 2011-10-28 / −26.81 / +0.469 | [+0.61, +1.48] |
| S2 · ZF | −0.135 | −0.46 | 0.676 | 0.676 | 2010-12-03 / +32.84 / −0.209 | 2011-07-01 / −23.29 / −0.083 | [−0.76, +0.35] |
| S3 · Equal country weights | +0.304 | +0.80 | 0.212 | 0.637 | 2012-03-09 / +25.90 / +0.246 | 2016-11-04 / −38.01 / +0.390 | [+0.30, +1.09] |
| S4 · Germany and UK | +0.683 | +1.63 | 0.052 | 0.261 | 2011-08-05 / +35.39 / +0.605 | 2013-06-14 / −38.12 / +0.770 | [+1.08, +2.07] |
| S5 · Long ZN, short ZT per positive unit | +0.104 | +0.50 | 0.307 | 0.637 | 2013-06-14 / +20.06 / +0.059 | 2011-09-16 / −16.31 / +0.141 | [+0.11, +1.25] |

S4 has the largest secondary mean and loses nominal strength after the five-test adjustment.
The preregistered decision rests on H1. Annual breakdowns for the benchmark, differences and
secondaries, plus concentration for gross and stress, are in [results.json](results.json).

## Implementation and data limitations

- **Decision and release clocks.** I used the last C1-marked CME session of each Friday-ended
  week at 15:00 New York. In the burn-in, the extract supplies macro history but no futures
  session history, so the last finite GSW observation date proxies the last US trading
  session. There are 544 burn-in decisions from 2000-01-07 to 2010-06-04. This calendar proxy can
  differ from an exchange calendar or a 15:00 trading schedule on holidays. The GSW zero is
  evaluated from the Svensson parameters, then matched on the frozen `available_at`. I interpret
  next business day for foreign releases as the next Monday–Friday date, including weekday
  holidays. The spread subtracts the GDP-weighted Bund, Gilt and JGB yields from the US 10-year
  zero. The Japanese series is a par yield. All GDP weights use current-USD data from year Y−2.
  Source files are snapshot vintages. The assigned release times address publication timing.
  Retrospective revisions remain possible. [Fed GSW data and revision notes](https://www.federalreserve.gov/data/nominal-yield-curve.htm) · [Bundesbank series](https://api.statistiken.bundesbank.de/rest/data/BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A) · [Bank of England IUDSNZC](https://www.bankofengland.co.uk/boeapps/database/) · [Japan MOF historical JGB yields](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/historical/jgbcme_all.csv) · [World Bank GDP](https://data.worldbank.org/indicator/NY.GDP.MKTP.CD)
- **Model and position.** Each fit includes the pair ending at the decision because the
  new GSW row is usable at that time. It pairs the preceding decision's spread with the change
  between the two available GSW rows. The fitted-value scale is the in-sample sample standard
  deviation. H1 clips the negative standardized forecast, starts flat and rebalances at a
  change of at least 0.25. The rule carries its position across the development/validation
  boundary. A hold is assigned by its entry date, including 2018-12-28 to 2019-01-04. S1 uses
  the prior 156 weeks with sample SD. All five secondaries inherit the same deadband.
- **Marks and costs.** I summed daily single-contract price returns multiplied by 10,000 and
  divided by the fixed duration proxies of 1.9 for ZT, 4.1 for ZF and 6.3 for ZN. A bar is usable
  at its minute end. Each root has 50 rolls with both contract marks on the preceding
  marked session. Orders use the dated instrument ID and symbol. ZT switches to its finer
  grid on 2019-01-14 in this extract. The incumbent rolls first and pays both sides. If a
  weekly decision coincides with the roll, the rebalance then takes place in the incoming
  contract. The benchmark pays rolls only. I mark each completed hold to the next decision
  under the registered convention, with no synthetic terminal liquidation. [C1 and cost rules](../../PROCESS.md)
- **Coverage.** All three roots share 3,141 marked sessions out of 3,238 in the extract.
  ZT has two 14:00–14:59 fallbacks, on 2017-05-26 and 2018-11-30. ZF and ZN use the 14:59
  close on every marked session. In 23 weeks the last session in the extract lacks a mark.
  There is also a known full vendor gap on 2014-10-03, so that week used October 2.
  The 2020-02-27 and 2020-02-28 sessions have bars outside the C1 window and the week
  used February 26. Effective earlier decisions and roll dates condition on the extract's
  realized coverage and front sequence. A live replay would need a scheduled roll and an
  explicit response to an unexpected outage. Coverage is 447 of 447 development weeks
  and 208 of 209 validation weeks. The 2022-12-30 decision is excluded from P&L because its
  next mark is outside the frozen extract. [Repository data quality flags](../../../../configs/data_quality.csv)
- **Causality and checks.** At each of 1,200 cutoffs I corrupted all later OHLC values
  across the three traded roots, 40.83 billion OHLC-value/cutoff pairs in total, and checked
  the past marks and decision clock. I also changed every GSW row and foreign yield whose release
  was later than the cutoff, plus GDP years beyond Y−2, and rebuilt the features and positions
  through the cutoff. The tested paths were identical. Boundary fixtures cover the 15:00 close,
  release-time equality, the weekend/DST transition, the deadband, roll continuity and
  costs. The clock tests condition on the observed exchange and proxy calendars. The
  release tests verify the assigned availability rules. A second run reproduced both output
  files byte for byte. An independent regression-based HAC check reproduced both H1 t-statistics.

## Comparison with Kim and Ochoa

The paper's univariate estimate for 2000–2019 is −1.67 bp of next-week 10-year yield change per
100 bp of spread, with NW t −2.54 at 52 lags and R² 0.55%. Our year-end 2019 expanding fit gives
−4.04 bp, NW t −5.67 at 6 lags, and R² 2.94%. The slope starts at −5.55 bp at the end of 2010,
reaches −3.93 bp at the end of 2018, and ends 2022 at −4.11 bp. This reproduces the sign on the
registered publication-clock series. The paper uses a different clock for its cash-yield
observations. Our fitted coefficients describe the history used to train the forecasts.
[Kim and Ochoa, Table 4, FEDS 2021-001](https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf)

The temporal mismatch is large. The newest usable GSW observation is typically 14 calendar days
old, while all three foreign series have a median age of one day. For every one of the 655 scored
holds, the **next** GSW row's observation date was already 5–10 calendar days before the entry
mark. The regression therefore predicts a later publication of an earlier cash move. The
different clocks can explain a stronger fitted slope without a commensurate futures edge.
Walk-forward forecast correlation with the GSW change was +0.103 and +0.201 in development and
validation, and R² versus the expanding historical mean was −0.01% and +3.95%. Correlation with
the forward ZN yield proxy was −0.006 and +0.097. These are descriptive comparisons.

### Event hours

I measured each covered hour from the last same-session close at or before the release to the
last close by the end of the hour, in the actual held contract. The daily mark's starting
price scales both the daily and event returns, so their decomposition adds to H1 gross.
Calendar coverage is 650 of 653 supplied 08:30 hours and 200 of 200 14:00 hours. The latter use
scheduled FOMC statement and minutes dates as a 14:00 proxy. The three missing 08:30 windows are
listed in the results. The supplied calendars carry zero 10:00 events in the study years and lack
other releases. The remainder includes uncatalogued announcements. Signed shares can exceed
100% when contributions offset. [Release files](../../../../configs/events) · [FOMC date file](../../../../configs/calendars/fomc_dates.csv)

| Sample | 08:30 bp/week (signed share) | 10:00 | 14:00 bp/week (signed share) | Other or uncatalogued bp/week (signed share) |
|---|---:|---|---:|---:|
| Development | −0.108 (+161.0%) | Unobserved | +0.089 (−131.8%) | −0.048 (+70.8%) |
| Validation | −0.147 (−21.1%) | Unobserved | +0.150 (+21.5%) | +0.695 (+99.6%) |

Validation gross came mostly from the remainder after the covered event hours offset each other.
Incomplete calendars and the different target clock limit the comparison with the paper's
finding about predictability outside announcements.

## Round 2 and replication

If independent review warrants a follow-up, I would preregister a contemporaneous US 10-year
observation series with dated vintages and a target from the decision mark forward. I would fix
the roll and decision calendars using information known in advance, including a rule for
unexpected missing marks. Comparing the aligned spread with a yield-level-only predictor would
help identify incremental information. The Germany–UK result is a secondary observation with
Holm p = 0.261 and warrants independent confirmation before selection.

In plain language, the rule often anticipated which way the Fed's published number would move
when the next update arrived. The market move behind that update had already happened. For the
Treasury futures trade that could still be made, the rule lost a little money in development
and made money in validation. Under the rule set in advance, the development result rejects it.

Reproduce with `uv run --locked python research/signals/INTL-1/codex/study.py` and
`USTALPHA_DATA_DIR` set to the frozen INTL-1 extract. [trials.jsonl](trials.jsonl) contains both
decision metrics for each of the nine evaluated candidate/window combinations, including the
benchmark. The run leaves the 2023–2026 holdout sealed.
