# POL-1 round 1 · Government policy uncertainty and the ZT–ZN curve

## Verdict

**Reject H1 at L1.** The registered rule earned **+0.011 bp per month** in development
(Newey–West t = 0.010) and **−1.253 bp per month** in validation (t = −0.899).
It fell short of the development threshold of t ≥ 1.5 and the validation threshold
of positive net P&L. Both failures independently reject the rule. The L2 prerequisite
failed and the holdout remains unspent.

P&L is in yield-equivalent bp per monthly decision at USD 3,000 DV01 per leg. A positive
weight is long ZN and short ZT. Dollar P&L is the bp result multiplied by USD 3,000.

| Window | Scored / scheduled | Gross bp/mo | Desk net bp/mo | Stress net bp/mo | Desk net USD/mo | NW lag | NW t | 95% NW interval, bp/mo | Annual Sharpe | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 103 / 103 | +0.041 | +0.011 | −0.177 | +33 | 4 | +0.010 | [−2.14, +2.16] | +0.004 | 46.6% |
| Validation | 47 / 48 | −1.219 | −1.253 | −1.400 | −3,760 | 3 | −0.899 | [−3.99, +1.48] | −0.521 | 63.8% |

Development averaged 0.620 units of absolute exposure, with 50.5% long, 49.5% short
and 46 rebalances. Validation averaged 0.516 units, with 80.9% long, 19.1% short and
31 rebalances. Monthly absolute position changes averaged 0.223 and 0.374 units
respectively, before rolls. Both windows had zero flat months. Validation's higher hit rate coincided with
larger losses. Its January 2021 decision lost 33.77 bp and the other months still
averaged −0.547 bp.

| Window and series | Best decision, bp | Mean without best | Worst decision, bp | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development gross | 2011-07-29, +35.40 | −0.306 | 2010-11-30, −35.06 | +0.385 | [−1.13, +0.47] |
| Development desk net | 2011-07-29, +35.30 | −0.335 | 2010-11-30, −35.06 | +0.355 | [−1.16, +0.44] |
| Development stress net | 2011-07-29, +34.67 | −0.518 | 2010-11-30, −35.06 | +0.165 | [−1.35, +0.28] |
| Validation gross | 2021-06-30, +10.28 | −1.469 | 2021-01-29, −33.68 | −0.513 | [−1.18, −0.50] |
| Validation desk net | 2021-06-30, +10.26 | −1.504 | 2021-01-29, −33.77 | −0.547 | [−1.22, −0.52] |
| Validation stress net | 2021-06-30, +10.21 | −1.652 | 2021-01-29, −34.14 | −0.688 | [−1.39, −0.60] |

All yearly assignments use scheduled decision dates. A December decision earns the
subsequent January's P&L. The Newey–West calculation uses Bartlett weights with the
registered lag rule. Confidence intervals and one-sided p-values use the normal
approximation. Leave-one-year-out results recompute the lag on the retained observations
in order. Hit rates use all scored months as the denominator.

| Window | Decision year | Months | Gross bp/mo | Desk net bp/mo | Stress net bp/mo | Desk net NW t | ZT months with move < 1 bp in magnitude |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 2010 | 7 | −2.93 | −2.96 | −3.15 | −0.44 | 0/7 |
| Development | 2011 | 12 | +8.76 | +8.72 | +8.52 | +3.01 | 0/12 |
| Development | 2012 | 12 | −1.26 | −1.29 | −1.45 | −0.69 | 1/12 |
| Development | 2013 | 12 | −2.39 | −2.43 | −2.65 | −0.79 | 1/12 |
| Development | 2014 | 12 | −3.82 | −3.84 | −4.01 | −2.51 | 0/12 |
| Development | 2015 | 12 | +0.86 | +0.83 | +0.63 | +0.29 | 0/12 |
| Development | 2016 | 12 | +0.93 | +0.89 | +0.66 | +0.25 | 0/12 |
| Development | 2017 | 12 | −0.47 | −0.49 | −0.63 | −0.45 | 0/12 |
| Development | 2018 | 12 | −0.55 | −0.58 | −0.75 | −1.23 | 1/12 |
| Validation | 2019 | 12 | +0.63 | +0.59 | +0.44 | +0.78 | 0/12 |
| Validation | 2020 | 12 | −1.38 | −1.41 | −1.54 | −0.90 | 3/12 |
| Validation | 2021 | 12 | −1.79 | −1.82 | −1.98 | −0.43 | 3/12 |
| Validation | 2022 | 11 | −2.44 | −2.47 | −2.63 | −1.24 | 0/11 |

## Benchmarks and exposures

The same calendar and ledger price the benchmarks. Zero has a constant return and
undefined t. The static flattener holds +0.620 units, the full development mean
absolute H1 weight. This is an exposure-matched retrospective comparison in development
and a frozen weight in validation. The VIX rule uses the same bands on the last close
of the decision month that was usable at 15:00.

| Window | Benchmark | Benchmark desk net bp/mo | Benchmark NW t | H1 less benchmark bp/mo | Paired NW t |
|---|---|---:|---:|---:|---:|
| Development | Zero | 0.000 | — | +0.011 | +0.010 |
| Development | Static curve | +1.217 | +1.416 | −1.206 | −1.041 |
| Development | VIX | +0.168 | +0.183 | −0.157 | −0.140 |
| Validation | Zero | 0.000 | — | −1.253 | −0.899 |
| Validation | Static curve | +1.129 | +1.006 | −2.382 | −2.829 |
| Validation | VIX | −0.055 | −0.032 | −1.199 | −0.761 |

| Window and desk-net series | Best decision, bp | Mean without best | Worst decision, bp | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development static | 2011-07-29, +24.29 | +0.991 | 2010-11-30, −23.40 | +1.458 | [+0.57, +1.78] |
| Development VIX | 2013-05-31, +25.04 | −0.076 | 2013-12-31, −27.47 | +0.439 | [−0.24, +0.65] |
| Development H1 less static | 2016-10-31, +57.05 | −1.777 | 2014-12-31, −29.76 | −0.926 | [−1.70, −0.36] |
| Development H1 less VIX | 2011-04-29, +28.92 | −0.442 | 2013-04-30, −49.13 | +0.323 | [−0.78, +0.48] |
| Validation static | 2022-10-31, +16.47 | +0.795 | 2021-01-29, −20.94 | +1.609 | [+0.44, +1.74] |
| Validation VIX | 2022-10-31, +26.56 | −0.633 | 2021-01-29, −33.78 | +0.679 | [−1.47, +0.85] |
| Validation H1 less static | 2022-03-31, +11.56 | −2.685 | 2022-10-31, −36.18 | −1.647 | [−2.69, −2.13] |
| Validation H1 less VIX | 2019-07-31, +19.27 | −1.644 | 2022-10-31, −46.27 | −0.219 | [−1.35, +1.30] |

The validation shortfall against the static flattener survives removing any single
year. VIX also beats H1 in both windows, with wider uncertainty on the paired differences.

| Window | H1 position correlation with HLW-1 | With CARRY-1 | Gross ZN total bp | Gross ZT total bp | Desk-net ZN total bp | Desk-net ZT total bp |
|---|---:|---:|---:|---:|---:|---:|
| Development | +0.198 | +0.586 | −10.29 | +14.50 | −12.14 | +13.28 |
| Validation | −0.139 | +0.175 | −71.42 | +14.12 | −72.39 | +13.48 |

In development the two gross legs nearly cancel, giving signed shares of −244% for
ZN and +344% for ZT. In validation ZN generated 125% of the gross loss and ZT offset
25%. ZT moved less than 1 bp in only 2 of 67 scored months with decisions in 2010–2015.
The front-leg proxy includes futures carry, contract choice and repricing. This
diagnostic gives little support to treating the early trades as effectively outright ZN.

The correlations use the latest registered-direction decision from HLW-1's tenth-session
rule and CARRY-1's weekly rule, sampled at H1's scheduled month-end. HLW-1 uses
126 marked ZT returns and starts flat. The carry construction uses the latest usable
complete GSW fit and EFFR from the next business day on a federal holiday calendar. An initial run
stopped on blank GSW fits, which are skipped in the completed diagnostic. [HLW-1 rules](../../HLW-1/README.md),
[CARRY-1 rules](../../CARRY-1/README.md), [Federal Reserve nominal yield curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm).

## Secondary family

All six variants use the 103 development decisions. Holm adjusts one-sided Newey–West
p-values for a positive desk-net mean. The daily EPU variant had the strongest result
at +0.777 bp per month with t = 0.677. Every adjusted p-value was 1.000.

| Variant | Net bp/mo | NW t | One-sided p | Holm p | Best decision, bp | Mean without best | Worst decision, bp | Mean without worst | Leave-one-year-out NW t |
|---|---:|---:|---:|---:|---|---:|---|---:|---:|
| S1 Monetary policy EPU | −1.406 | −1.542 | 0.938 | 1.000 | 2016-10-31, +35.13 | −1.764 | 2012-04-30, −32.52 | −1.101 | [−2.01, −0.89] |
| S2 Daily EPU | +0.777 | +0.677 | 0.249 | 1.000 | 2011-07-29, +39.15 | +0.401 | 2010-11-30, −28.77 | +1.067 | [−0.26, +1.18] |
| S3 ZT outright | −0.153 | −0.214 | 0.585 | 1.000 | 2016-10-31, +19.59 | −0.346 | 2016-05-31, −34.66 | +0.186 | [−1.01, +0.36] |
| S4 ZN outright | −0.118 | −0.070 | 0.528 | 1.000 | 2016-10-31, +54.81 | −0.656 | 2010-11-30, −46.51 | +0.337 | [−1.20, +0.46] |
| S5 Long ZB, short ZF | −0.655 | −0.876 | 0.809 | 1.000 | 2011-08-31, +39.13 | −1.045 | 2010-09-30, −29.75 | −0.370 | [−1.42, −0.30] |
| S6 Trailing 60-month GPU z | −0.284 | −0.249 | 0.598 | 1.000 | 2016-10-31, +35.14 | −0.631 | 2010-11-30, −31.54 | +0.022 | [−0.98, +0.33] |

Across the seven distinct development rules, H1's deflated Sharpe probability was
0.167. The best of the seven was 0.431 for S2. The calculation uses the dispersion of
the seven observed monthly Sharpes and their individual skew and kurtosis. It treats
the months as independent for the Sharpe adjustment, so the HAC inference remains
the decision statistic. The benchmark rules have trial records and sit outside the
seven tested rules. The trial ledger records the mean and t as separate metric rows.

## Implementation and data limitations

- **Signal timing.** GPU is half fiscal policy, a quarter taxes and a quarter government
  spending. H1 expands log GPU from January 1985 through the freshest usable observation
  month, m − 1, inclusive as specified in the formula. S1 and S6 use the same inclusion
  rule for log monetary EPU and the last 60 log GPU observations respectively. The
  standard deviations use n − 1. S2 standardizes the raw 21-session trailing mean
  against earlier monthly decisions. VIX standardizes log closes against earlier monthly
  decisions starting in 1990. Before the extract begins in June 2010, weekdays proxy
  for exchange sessions in the S2 and VIX warm-up. Actual extracted sessions determine
  both series at scored decisions. The indices use the extract's 2026-12-04 EPU vintage,
  so the release lag controls timestamp use while historical revisions remain possible.
  [Baker–Bloom–Davis policy uncertainty indices](https://www.policyuncertainty.com/),
  [FRED VIX close](https://fred.stlouisfed.org/series/VIXCLS).
- **Marks and missing sessions.** Each root had 3,141 front marks in 3,238 calendar
  sessions, with two ZT intrahour fallbacks and all incoming roll marks present. The
  registered 15:00 decision remains fixed when the entire 14:00–14:59 mark window is
  missing. I delayed the basket change until the next common executable C1 mark, so the
  existing position earns the return over that gap. The seven affected pairs were
  2010-12-31 to 2011-01-03, 2013-11-29 to 2013-12-02, 2014-11-28 to 2014-12-01,
  2019-11-29 to 2019-12-02, 2020-02-28 to 2020-03-02, 2020-06-30 to 2020-07-01 and
  2021-05-31 to 2021-06-01. Each pair stays in its scheduled decision window. Initial
  exposure is acquired from flat. State and inventory continue across the development
  boundary. The final scored position is marked at the December 2022 decision without a
  sample-end liquidation charge. The December 2022 decision itself has no next monthly
  mark in the extract and is the sole excluded outcome.
- **Returns, rolls and costs.** Returns sum same-contract daily fractional price
  changes scaled by 10,000 divided by duration, using the four registered duration
  proxies. Fifty rolls per root use the prior marked session's front close and incoming
  contract close.
  The replay rolls carried exposure, then books any simultaneous rebalance in the
  incoming contract. The roll cost goes to the interval ending at that mark and the
  decision turnover to the interval starting there. Desk cost uses the registered
  three-thousand-dollar DV01 order and the proportional order counts on each leg.
  Stress charges half of one tick and half of USD 2.50 per contract on each order side,
  using the trade mark and the tick from the instrument ID, symbol and date. An
  operational limitation is that the extract's front switch uses volume through the
  prior session close, after the 15:00 roll mark. The replay follows the registered
  roll bridge with the extract calendar fixed. An implementable calendar would need
  roll dates known by 15:00.
- **Checks and scope.** The audit shocks every not-yet-usable observation in the
  EPU and VIX inputs and all future raw OHLC cells at each of 151 decision cutoffs. Past derived price
  steps, z-scores and held weights match exactly. The OHLC audit covers 4.90 billion
  cell-cutoff pairs across the four roots. A synthetic ledger checks the deadline bar,
  a fallback mark, a missing session, a reused ID across symbols, a roll plus reversal
  and both cost ledgers. An aborted debug run constructed unused secondary replay rows
  after development before stopping on the GSW diagnostic. I inspected only
  development secondary statistics. The delivered replay includes the first validation
  mark solely to close the final development position.

## Comparison with Leippold and Matthys

Leippold and Matthys link greater policy uncertainty to lower yields and find opposite
short- and long-maturity risk-premium responses in the published abstract. Their 2015
conference draft reports government uncertainty predicting medium- and long-maturity
bond excess returns at a one-year horizon. The one-month trade here uses a news-only GPU
proxy. It omits tax expirations and disagreement about government purchases and measures
marked Treasury futures P&L, after execution costs, with fixed duration proxies. The
registered sign is consistent with a long-end relative premium story, while lower
expected short rates can also support the front leg. Development observations through
2014 overlap the paper's data. The flat development result and negative validation
result limit the case for this particular trade. The published coefficient magnitudes
remain unverified in the local materials, and the sample was designed to detect only
a comparatively strong one-month effect. [Published article](https://doi.org/10.1093/rof/rfac031),
[2015 conference draft](https://www.frbsf.org/economic-research/files/S02_P1_Felix-Matthys.pdf).

## Round 2

The round-one evidence gives no basis for changing the band, horizon or index weights
within POL-1. If blind replication reopens the study, the first changes I would
pre-register are a vintage-based availability check and a roll calendar observable by
15:00. A separate test of the paper's annual-horizon mechanism would need a longer
point-in-time sample and a power calculation that accounts for overlapping returns.

## Plain-language result

The rule bought the long end of the Treasury curve against the short end when fiscal
policy uncertainty was high, and took the opposite side when uncertainty was low.
It roughly broke even in development and lost about USD 3,760 per month in validation
at the stated risk. Simply holding the curve position did better in both periods.
The result gives the desk no reason to use the newspaper index for this monthly trade.

## Reproduce

With the frozen POL-1 extract selected through `USTALPHA_DATA_DIR`, run
`uv run --locked python research/signals/POL-1/codex/study.py` from the worktree root.
The script writes `results.json` and `trials.jsonl` beside itself.
