# XMOM-1 | Independent Codex study

**Reject H1 under the registered gates.** H1 earned **+0.930 yield bp per eligible development
month** after desk costs (Newey–West t **0.53**) and **−0.669 bp** in validation (t **−1.06**).
It lagged own-bond TSMOM in both windows. H1b and H1c also failed the development gate.
Only 14 of 50 scheduled H1 validation holds were measurable, and 13 of the 14 were flat.
The verdict is for the registered implementation on the available sample.

## Registered decisions and gates

All means include covered flat months at zero. An excluded month contributes neither a return
nor an observation. P&L in yield bp is positive for a profitable position. USD figures use
USD 3,000 DV01, with USD per day equal to the monthly mean divided by 21.

| Rule | Window | Scheduled / covered | Long / short / flat | Changes | Gross bp | Desk net bp | Stress net bp | Net NW t | Net annual Sharpe | Net hit rate | Net USD/month | Net USD/day |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | Development | 91 / 47 | 0 / 24 / 23 | 4 | +0.938 | +0.930 | +0.896 | +0.53 | +0.26 | 29.8% | +2,790 | +133 |
| H1 | Validation | 50 / 14 | 1 / 0 / 13 | 2 | −0.663 | −0.669 | −0.695 | −1.06 | −0.93 | 0.0% | −2,007 | −96 |
| H1b | Development | 91 / 82 | 5 / 77 / 0 | 12 | −1.236 | −1.251 | −1.319 | −0.65 | −0.25 | 50.0% | −3,754 | −179 |
| H1b | Validation | 50 / 39 | 12 / 27 / 0 | 19 | +0.295 | +0.271 | +0.167 | +0.05 | +0.03 | 59.0% | +814 | +39 |
| H1c | Development | 91 / 82 | 5 / 0 / 77 | 5 | +0.282 | +0.280 | +0.273 | +1.22 | +0.30 | 4.9% | +840 | +40 |
| H1c | Validation | 50 / 39 | 12 / 0 / 27 | 7 | −1.293 | −1.302 | −1.342 | −0.42 | −0.19 | 15.4% | −3,905 | −186 |

Net bp per active month, development and validation respectively, were **+1.821 / −9.366** for
H1, **−1.251 / +0.271** for H1b and **+4.594 / −4.230** for H1c. Their active-month hit rates
were 58.3% / 0.0%, 50.0% / 59.0% and 80.0% / 50.0%.

| Rule | 1. Development net > 0 and NW t ≥ 1.5 | 2. Validation net > 0 | 3. Holdout | Verdict |
|---|---|---|---|---|
| H1 | Fail, t 0.53 | Fail, −0.669 bp | Ineligible | **Reject** |
| H1b | Fail, −1.251 bp and t −0.65 | Pass, +0.271 bp | Ineligible | **Reject** |
| H1c | Fail, t 1.22 | Fail, −1.302 bp | Ineligible | **Reject** |

The final February 28 decision settled on March 17, 2023 at 15:00 New York and counts as one
short month. H1 was flat. H1b and H1c each earned +72.067 net bp in that hold. Dropping that
single observation takes H1b's validation mean to −1.618 bp and H1c's to −3.232 bp. H1's
validation loss came entirely from its January 2019 long.

## Benchmarks and concentration

| Benchmark | Window | Covered months | Gross bp | Desk net bp | Stress net bp | Net NW t | Net annual Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|
| Own-bond TSMOM | Development | 47 | +3.254 | +3.239 | +3.174 | +1.33 | +0.65 |
| Own-bond TSMOM | Validation | 14 | +6.015 | +5.995 | +5.905 | +1.03 | +0.61 |
| Buy and hold | Development | 85 | +2.817 | +2.803 | +2.742 | +1.41 | +0.52 |
| Buy and hold | Validation | 41 | −3.067 | −3.085 | −3.163 | −0.59 | −0.33 |
| H1 minus TSMOM | Development | 47 | −2.317 | −2.309 | −2.278 | −1.20 | −0.65 |
| H1 minus TSMOM | Validation | 14 | −6.678 | −6.664 | −6.600 | −1.15 | −0.68 |

Dates in the concentration table refer to the month of the decision. The leave-one-out t range
uses deletions with defined t-statistics. Deleting the one active H1 validation month leaves
only zero returns and an undefined t-statistic.

| Rule | Window | Best month (net bp) | Mean without best | Worst month (net bp) | Mean without worst | Leave-one-out t range |
|---|---|---|---:|---|---:|---:|
| H1 | Development | 2017-12 (+30.51) | +0.29 | 2018-11 (−37.81) | +1.77 | +0.19 to +1.21 |
| H1 | Validation | 2019-02 (0.00, tied) | −0.72 | 2019-01 (−9.37) | 0.00 | −1.07 to −1.01 |
| H1b | Development | 2016-10 (+49.04) | −1.87 | 2011-06 (−46.71) | −0.69 | −1.05 to −0.39 |
| H1b | Validation | 2022-02 (+75.04) | −1.70 | 2022-08 (−73.25) | +2.21 | −0.34 to +0.41 |
| H1c | Development | 2015-08 (+22.64) | +0.004 | 2015-09 (−15.20) | +0.47 | +0.02 to +1.51 |
| H1c | Validation | 2023-02 (+72.07) | −3.23 | 2022-08 (−73.25) | +0.59 | −1.08 to +0.33 |
| TSMOM | Development | 2011-06 (+46.67) | +2.29 | 2018-11 (−37.79) | +4.13 | +1.05 to +1.88 |
| TSMOM | Validation | 2023-01 (+58.04) | +1.99 | 2023-02 (−72.11) | +12.00 | +0.24 to +2.76 |
| Buy and hold | Development | 2014-12 (+50.48) | +2.24 | 2016-10 (−49.08) | +3.42 | +1.14 to +1.86 |
| Buy and hold | Validation | 2023-02 (+72.07) | −4.96 | 2022-02 (−75.04) | −1.29 | −0.96 to −0.28 |
| H1 minus TSMOM | Development | 2013-04 (+32.12) | −3.06 | 2011-06 (−46.67) | −1.34 | −1.64 to −0.92 |
| H1 minus TSMOM | Validation | 2023-02 (+72.11) | −12.72 | 2023-01 (−58.04) | −2.71 | −3.01 to −0.32 |

The table below gives covered months, active months and desk-net yield bp per covered month
by decision year. The full breakdown for benchmarks and secondary cells is in [results.json](results.json).

| Year | H1 covered / active / net bp | H1b covered / active / net bp | H1c covered / active / net bp |
|---|---|---|---|
| 2011 | 6 / 0 / 0.00 | 7 / 7 / −17.83 | 7 / 0 / 0.00 |
| 2012 | 12 / 0 / 0.00 | 12 / 12 / −0.74 | 12 / 0 / 0.00 |
| 2013 | 9 / 5 / −0.38 | 10 / 10 / −2.51 | 10 / 0 / 0.00 |
| 2014 | 0 / 0 / — | 9 / 9 / −3.42 | 9 / 0 / 0.00 |
| 2015 | 0 / 0 / — | 9 / 9 / +1.33 | 9 / 2 / +0.83 |
| 2016 | 0 / 0 / — | 11 / 11 / +4.71 | 11 / 2 / +1.11 |
| 2017 | 8 / 8 / +8.11 | 12 / 12 / +3.14 | 12 / 0 / 0.00 |
| 2018 | 12 / 11 / −1.48 | 12 / 12 / −1.20 | 12 / 1 / +0.28 |
| 2019 | 10 / 1 / −0.94 | 10 / 10 / −13.23 | 10 / 1 / −0.93 |
| 2020 | 0 / 0 / — | 7 / 7 / −5.66 | 7 / 1 / +0.34 |
| 2021 | 0 / 0 / — | 9 / 9 / +10.91 | 9 / 0 / 0.00 |
| 2022 | 2 / 0 / 0.00 | 11 / 11 / +6.40 | 11 / 8 / −5.25 |
| 2023 | 2 / 0 / 0.00 | 2 / 2 / +6.98 | 2 / 2 / +6.98 |

| Rule | Window | TSMOM net | ZF-implied yield change | EOM-1 ZN net |
|---|---|---:|---:|---:|
| H1 | Development | +0.704 (47) | +0.715 (47) | −0.273 (47) |
| H1 | Validation | +0.129 (14) | −0.170 (14) | +0.284 (13) |
| H1b | Development | +0.005 (47) | +0.932 (82) | −0.205 (82) |
| H1b | Validation | −0.989 (14) | −0.066 (39) | −0.075 (38) |
| H1c | Development | −0.057 (47) | −0.177 (82) | +0.291 (82) |
| H1c | Validation | −0.810 (14) | −0.729 (39) | +0.049 (38) |

Correlations pair each series by hold month, with sample counts in parentheses. For EOM-1 I
matched the published three-session ZN trade by exit calendar month using EOM-1's registered
research costs. The March 17 stub ends before the corresponding EOM-1 trade. Cash five-year
yields were unavailable in the extract. The reported proxy is the negative of ZF's chained
forward price return divided by 4.1 and converted to yield bp. Its association with P&L is
partly mechanical.
[EOM-1 study](../../EOM-1/FINAL.md)

## Paper comparison

This table reports unpositioned forward ZF price returns from the H1 sample. The paper column
is the pooled gross forward bond-index excess return from Table 1 Panel B.

| Trailing signs (bond, equity) | Paper index-months | Paper mean | Development months | Development ZF mean | Validation months | Validation ZF mean |
|---|---:|---:|---:|---:|---:|---:|
| +, − (H1 long) | 1,856 | +0.31% | 0 | — | 1 | −0.381% |
| −, + (H1 short) | 1,357 | −0.07% | 24 | −0.075% | 0 | — |
| +, + (H1 flat) | 2,980 | +0.20% | 22 | +0.209% | 9 | +0.560% |
| −, − (H1 flat) | 711 | +0.36% | 1 | +0.136% | 4 | +0.301% |

The development short regime had a mean close to the paper's −0.07%. Validation had zero
observations in that regime and one H1 long, which lost. The paper's strongest average bond
return was in the both-negative regime, where its agreement rule is flat. H1c takes those
months as well as the H1 long regime. It had five active development holds, and
its mean was +0.004 bp with the best month removed.
[Pitkäjärvi, Suominen and Vaittinen, JFE 2020, Table 1 Panel B](https://doi.org/10.1016/j.jfineco.2019.02.011)

Section 4.2 applies the same bond-leg sign rule in a portfolio of bond and equity indexes
across 20 countries from January 1980 to December 2016. The authors rescale active weights
each month to match TSMOM capital and report a diversified gross Sharpe of 0.89 versus 0.61.
XMOM-1 uses a fixed DV01 when active and measures one US futures leg at a later clock and
sample. Its paired gross differences versus TSMOM were −2.317 and −6.678 yield bp per month.
The paper provides no standalone US bond-leg Sharpe in its main text. Paper figures are from
the checked full-text notes. [JFE article, §4.2](https://doi.org/10.1016/j.jfineco.2019.02.011) ·
[Full-text notes](../../../lit/xmom1_psv_2020.md)

## Ten registered secondary tests

Development only. One-sided p-values use the upper standard normal tail of the monthly
Newey–West t. Holm uses the ten-test family. The deflated Sharpe uses 11 counted trials
(H1 and the ten secondary specifications), the dispersion of the development monthly
Sharpes and each series' skew and kurtosis. Sample coverage differs by specification. H1's
deflated Sharpe probability was 0.291 in development and 0.003 in validation using the
development trial dispersion. H1b and H1c are separately reported hypotheses under the
registration's counting convention.

| # | Development specification | Covered / active months | Desk net bp | NW t | One-sided p | Holm p | Deflated Sharpe probability |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 1-month agreement | 80 / 37 | +1.743 | +1.30 | 0.097 | 0.970 | 0.491 |
| 2 | 3-month agreement | 72 / 39 | +1.615 | +1.01 | 0.157 | 1.000 | 0.411 |
| 3 | 6-month agreement | 60 / 35 | +0.711 | +0.47 | 0.319 | 1.000 | 0.232 |
| 4 | 9-month agreement | 51 / 26 | +0.936 | +0.71 | 0.239 | 1.000 | 0.309 |
| 5 | 24-month agreement | 23 / 9 | −2.399 | −1.00 | 0.840 | 1.000 | 0.024 |
| 6 | ZN agreement | 45 / 22 | +0.158 | +0.10 | 0.458 | 1.000 | 0.170 |
| 7 | 12–1 momentum | 47 / 23 | −0.312 | −0.22 | 0.586 | 1.000 | 0.101 |
| 8 | Weekly decisions | 33 / 20 | +0.331 | +0.17 | 0.431 | 1.000 | 0.223 |
| 9 | Inverse-volatility agreement | 41 / 24 | +1.053 | +0.53 | 0.299 | 1.000 | 0.313 |
| 10 | 3-month equity-only | 81 / 81 | +0.504 | +0.25 | 0.401 | 1.000 | 0.124 |

The smallest Holm p was 0.970. Both the 1- and 3-month cells had positive unadjusted means and
covered substantially more months than H1. Their performance is conditional on those different
calendar samples. [Trial ledger](trials.csv)

## Implementation and data limits

- I used the last weekday session in the Treasury calendar each month. The calendar begins
  June 8, 2010 and includes one Sunday stub, August 5, 2018, which has neither a ZF nor a ZN
  weekday bar. The signal is the close of the bar starting at 14:54, available at 14:55 New
  York. The fill is the open of the bar starting at 15:00. Windows use decision dates, so a
  December hold can settle in January. Futures returns are compounded excess returns with
  no bill-rate deduction. [XMOM-1 pre-registration](../README.md)
- At Treasury switches I spliced both dated contracts at 15:00 on the preceding session. A
  14:55 signal on that date still uses the old contract. At a simultaneous rebalance and roll,
  the previous holding exits the old contract and the new holding enters the new contract.
  Using the extract's front flags to identify the roll one session earlier is a historical
  convention. Whether the full-session volume-based choice was known by 15:00 on that earlier
  session remains unverified.
- ES has one contract per session. At each switch I retained the return up to the old
  contract's last observed close and resumed from the new contract's first observed open,
  omitting the unobservable move between them. The longest such gap is 63 hours. Six Treasury
  session dates lack an ES contract, including December 31, 2014. Missing intermediate
  month-end marks can cancel algebraically from a multi-month price ratio. Missing endpoints
  or required roll marks invalidate the return.
- ZF had 51 switches, seven with neither exact 15:00 mark on the required prior session.
  ZN had 51 switches and six such gaps. ZF also lacked seven monthly 14:55 marks and six
  monthly 15:00 marks. I excluded holds with missing required inputs and kept each exclusion
  by decision month and cause. Missing paired roll marks affected the holding period or
  lookback of 41 of 44 excluded development months and 34 of 36 excluded validation months
  for H1. The H1b/H1c samples are larger because their forecasts need only ES history.
  The monthly audit records any known forecast position even when its outcome was unmeasurable.
  [Coverage and exclusions](results.json)
- I booked complete runs of measurable holds. The first order opens inventory and the last
  closes it at the run's last exact mark, including the final short hold. At a decision
  boundary the close-side cost belongs to the ending hold and the open-side cost to the new
  hold. A reversal trades two sides, an unchanged position trades zero and a continuing roll
  trades both contracts once. Same-sign resizing trades the difference in absolute weight.
  For stress, each order pays half the round-trip charge of one tick plus USD 2.50 per contract.
  At each fill I computed the fractional DV01-equivalent contract count from the price and
  fixed duration. Gaps force an ex-post break in measured runs. The cost and carry across those
  missing holds are unidentified for a continuously operated strategy.
- Newey–West uses the registered lag rule with the number of covered months as T, and the
  Bartlett weights use actual calendar-month gaps. The mean uses covered months.
  Annualised Sharpe uses √12. For 12–1, I used the span from month t−12 through t−1.
  Weekly decisions use the last Treasury session of a Friday-ending week with their
  lookback anchored to the last scheduled weekly mark on or before the 12-calendar-month
  anniversary. Each weekly hold belongs to its decision month. Only months with all scheduled
  weekly holds measurable enter that cell's statistics (190 of 396 individual holds were
  measurable). For inverse-volatility sizing I used the registration's 20 yield bp monthly
  ZF volatility assumption as the target and the trailing sample standard deviation of twelve
  monthly signal-to-signal returns, capped at a weight of one.
- Causality checks perturbed every future OHLC field on the input tapes at each applicable
  14:55 decision cutoff. Opens become available at bar start and other OHLC fields at
  bar completion. Across 497 ZF, 497 ES and 91 ZN cutoffs, 4.75 billion future values were
  changed counting each cutoff, and all feature values and thus signs were unchanged.
  The repository's truncation and corruption check passed on the actual mark tapes.
  A separate chained-index calculation agreed on all 705 scheduled hypothesis and benchmark
  holds. Synthetic fixtures checked boundary marks, roll price gaps, order counts and HAC.

## Round 2

I would first pre-register a roll rule whose contract selection is known at the execution
clock and whose exact old and new marks have been checked on an exchange calendar. Scheduled
early closes need their own published clock, with a separate rule for sparse ordinary
sessions. I would rerun the original three hypotheses on that coverage and report a paired
comparison with TSMOM before using the registered secondary results to select any refinement.
The size and direction of the missing H1 months matter more here than another variation on the
lookback.

## In plain language

The test asked whether last year's stock and bond trends help choose which way to trade
five-year Treasury futures next month. The combined rule earned a little in the earlier
sample, lost money in the later sample, and trailed the rule that looked only at bond trends.
Missing prices around futures contract changes left only one trade in the later sample, so
the study gives little evidence about how the combined rule behaves across market conditions.

To reproduce with the supplied extract, run
`uv run --locked python research/signals/XMOM-1/codex/study.py` from the worktree. The script writes
[results.json](results.json) and the scoped [trials.csv](trials.csv) ledger for the owner to merge.
