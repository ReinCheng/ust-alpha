# VOL-1 · Option-implied yield skewness and next-month ZN

**Reject H1 on the priced sample.** Development earned **+1.11 yield bp per observed
month** after desk costs, including flats. The 36 priced trades earned **+2.32 bp per trade**
with a Newey–West t of **0.82**, below the registered 1.50 cutoff. Validation priced 10 of 17
signaled trades and lost money when its best trade was removed. The missing fills leave the
full-sample effects unidentified. [Pre-registration and Amendment 1](../README.md)

## H1 results

| Entry window | Months with signal / observed | Trades priced / signaled | Gross bp/trade | Desk net bp/trade | Stress bp/trade | Desk net NW t | Hit rate | Desk net USD/trade | Desk net bp/month | Desk net USD/month |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development, Jul 2010–Dec 2018 | 78 / 75 | 36 / 39 | +2.37 | +2.32 | +2.14 | 0.82 | 47.2% | +6,949 | +1.11 | +3,336 |
| Validation, Jan 2019–Nov 2022 | 47 / 40 | 10 / 17 | +2.38 | +2.32 | +2.15 | 0.55 | 40.0% | +6,973 | +0.58 | +1,743 |

Development scheduled 102 months and used the first 24 for normalization. The observed monthly
means include 39 development flats and 30 validation flats at zero. The 3 and 7 unpriced trades
have unknown P&L and are omitted from the means. The priced H1 trades incurred zero in-hold
rolls. The trade-level HAC lags were 3 and 2. Desk net and stress are each measured at USD
3k DV01 per order. [Results and monthly ledger](results.json)

| Desk net concentration | Best entry, bp | Mean without best, bp | Worst entry, bp | Mean without worst, bp | Leave-one-out NW t |
| --- | --- | ---: | --- | ---: | ---: |
| Development | 2014-12-31, +52.61 | +0.88 | 2015-01-30, −29.81 | +3.23 | 0.32 to 1.13 |
| Validation | 2022-03-31, +48.18 | −2.77 | 2022-06-30, −35.21 | +6.49 | −0.90 to 1.17 |

The three unpriced development trades would need to average about −27.80 bp to bring the
full mean to zero. The seven unpriced validation trades would need to average only −3.32 bp.
The pricing gaps are tied to the calendar and contract changes, so the available trades have
no guarantee of representing all signaled trades.

| Entry year | Trades priced / signaled | Desk net bp/trade | Desk net bp/observed month |
| --- | ---: | ---: | ---: |
| 2012 | 1 / 1 | −13.10 | −2.18 |
| 2013 | 5 / 6 | +0.82 | +0.37 |
| 2014 | 4 / 6 | +13.95 | +5.58 |
| 2015 | 10 / 10 | +4.31 | +3.59 |
| 2016 | 5 / 5 | +3.20 | +1.33 |
| 2017 | 4 / 4 | −6.31 | −2.10 |
| 2018 | 7 / 7 | +0.40 | +0.24 |
| 2019 | 4 / 5 | −3.81 | −1.39 |
| 2020 | 1 / 4 | −2.90 | −0.32 |
| 2021 | 2 / 4 | +4.06 | +0.81 |
| 2022 through Nov | 3 / 4 | +11.09 | +3.33 |

I reconstructed the final EOM-1 ZN rule in the same extract, long from E−3 to E using its
regular-session calendar, first-notice contract rule and one-tick-plus-fee net P&L. I aligned
each VOL-1 exit month with the month in which EOM-1 earned its P&L, retaining known flats.
Pearson r was **+0.38** over 75 development pairs and **−0.41** over 40 validation pairs.
The change in sign and limited number of priced validation trades give little evidence about
the stability of this relationship. [EOM-1 protocol](../../EOM-1/README.md) · [EOM-1 final](../../EOM-1/FINAL.md)

## Registered gates

| Gate | Verdict |
| --- | --- |
| 1. Development | Triggered on priced trades. Mean net was positive and t 0.82 fell below 1.50. Every leave-one-out t also fell below 1.50. |
| 2. Validation | Passed the positive-mean threshold on priced trades. The full-window verdict depends on seven unavailable outcomes, and the priced mean was negative without the best trade. |
| 3. Holdout | Ineligible after Gate 1. December 2022 was used as an exit month only. The one-time holdout remains reserved for Claude. |

## Registered secondary family

| Development rule | Trades priced / signaled | Gross bp/trade | Desk net bp/trade | Stress bp/trade | NW t | One-sided p | Holm p |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| S1. ZF | 34 / 39 | +1.76 | +1.72 | +1.55 | 0.59 | 0.277 | 0.689 |
| S2. Always in, −sign(z) | 71 / 78 | +2.84 | +2.78 | +2.61 | 1.62 | 0.053 | 0.316 |
| S3. Three-month hold | 26 / 39 | +4.91 | +4.82 | +4.53 | 0.84 | 0.200 | 0.689 |
| S4. ISK residualized on ATM IV | 31 / 33 | +3.01 | +2.96 | +2.78 | 1.22 | 0.112 | 0.560 |
| S5. H1 below the prior ATM IV median | 24 / 26 | +4.14 | +4.09 | +3.91 | 0.95 | 0.172 | 0.689 |
| S6. High variance premium | 0 / 0 | — | — | — | — | — | 1.000 |

| Desk net concentration | Best entry, bp | Mean without best, bp | Worst entry, bp | Mean without worst, bp | Leave-one-out NW t |
| --- | --- | ---: | --- | ---: | ---: |
| S1 | 2014-12-31, +50.45 | +0.24 | 2013-08-30, −28.38 | +2.63 | 0.09 to 0.91 |
| S2 | 2016-10-31, +54.09 | +2.05 | 2013-04-30, −36.69 | +3.35 | 1.19 to 1.98 |
| S3 | 2015-12-31, +62.23 | +2.53 | 2013-01-31, −38.79 | +6.57 | 0.48 to 1.14 |
| S4 | 2014-12-31, +52.61 | +1.30 | 2015-01-30, −29.81 | +4.05 | 0.43 to 1.67 |
| S5 | 2014-12-31, +52.61 | +1.98 | 2017-08-31, −21.15 | +5.19 | 0.51 to 1.24 |
| S6 | No trades | — | — | — | — |

Seven variants were evaluated, with six tests in the secondary Holm family. Of 96 available
raw S6 premiums, 75 were positive. The 72 standardized signals peaked at +0.609 on
2016-01-29, below +0.84. The unavailable test used p = 1 in Holm. The best adjusted p was 0.316 for S2. The
deflated Sharpe probabilities were 0.658 for H1 and 0.771 for S5, the highest-Sharpe
development cell. I used seven trials and the dispersion of the six defined per-trade
Sharpes. Different trade samples and overlapping S3 tranches make that comparison
descriptive. The JSON contains year-level and gross and stress concentration statistics
for each cell. [Results](results.json) · [Trial log](trials.csv)

## Implementation and coverage

- **Options.** I ranked quarterly and serial OZN by elapsed calendar days to expiry within the
  inclusive 14–60 day range. Ties go to the earlier expiry, then series and underlying. I dropped
  the selected row if either wing was flagged or the reversal was unavailable. Each decision
  used the last five remaining trade dates published by 14:59 New York. The z-score used the
  sample standard deviation of at least 24 earlier month-ends. Position +1 means long ZN and
  position −1 means short. [Option panel methods](../../../data_reports/zn_option_iv.md)
- **Futures.** I used the last CME session date of each calendar month and the close of the minute
  starting at 14:59 New York as the 15:00 mark. The series starts in the volume front or the
  second contract as of the front's first notice. A change in that effective contract splits
  the hold into same-contract segments. A trade ending on the switch day closes the held
  contract at that clock. I used the repository duration proxies, 6.3 years for ZN and 4.1 years
  for ZF, at each segment's opening mark. This measures yield-equivalent P&L, with positive bp
  denoting profit. Each segment pays two desk orders or one tick plus USD 2.50 per contract under
  stress. Three-month tranches have independent fills and costs. [Duration convention](../../CRV-1/README.md)
- **Clock and roll gaps.** An unavailable 15:00 fill leaves the trade unpriced. This includes
  the development Thanksgiving early closes and the May 2021 Memorial Day session. On
  2020-02-28 the front's last bar before 15:00 started at 08:59 even though the all-contract
  calendar shows trading later that session. All 50 volume
  switches in each root lose the outgoing contract from the extract on the switch session.
  The first-notice rule sometimes moves the effective switch earlier, while both series are
  still present. Even then, 21 of 50 effective ZN switches and 27 of 50 effective ZF switches
  lack the outgoing 15:00 mark. Eighteen rolls were priced in the retained S3 tranches.
  The code records each required missing mark by date and order role. [Fill coverage](results.json)
- **Secondary conventions.** The IV level is the latest released 30-day constant-maturity ATM
  observation. S4 fits expanding OLS with an intercept on earlier paired months and scales
  the held-out residual by those fitted residuals' sample standard deviation. S5 compares IV
  with the expanding median of earlier months. S6 subtracts 252 times the mean of the last 21
  daily squared log returns from squared annual ATM IV. It uses completed 15:00 session marks
  available before the decision and a common dated contract on each daily return. Selection
  of S3's development months follows the registered entry-month rule. The November and
  December 2018 tranches reach into the primary validation holding period. [Study code](study.py)
- **Verification.** I recomputed all prior and current signals and positions at 149 decision
  cutoffs. Their values were identical after perturbing 1,665,088 future expiry rows, 480,764
  future constant-maturity rows and 2,635,559,488 future OHLC values across the two roots.
  These totals count a row or value again when it is future to more than one cutoff. A separate
  row-by-row calculation matched the H1 skew, z-score and direction at all 149 cutoffs. Synthetic
  checks cover publication equality, past-only scaling, the deadline bar, notice-day rolls,
  missing roll prices, same-contract realized inputs and the minimum HAC lag. [Tests](test_study.py)

## What the option panel can measure

The nearest OZN series existed on 3,238 dates. Of these, 93 had no finite reversal and 128
had a stale wing. Zero selected rows carried a zero-OI wing flag. An absent OI observation is
distinct from zero in the panel. On 33 of the 221 excluded dates, a different eligible series
had usable wings. Every monthly decision had five clean dates, but the oldest observation
was typically seven calendar days old and reached 13 days. The most recent observation
was typically one day old and reached five.

Of 3,238 daily 30-day ATM rows, 101 had missing IV and 439 span two different dated futures.
Among rows with finite IV, 126 have a stale endpoint flag and five have a zero-OI endpoint
flag. Seven monthly decisions had missing ATM IV. The quality screen is defined for the
H1 wings. ATM-related cells used the published constant-maturity series and treated missing
observations as unavailable. Repeated settlements without observed volume are only a proxy
for staleness, legacy theoretical flags are incomplete, and settlement ticks and sparse wings
can distort a 25-delta reversal. [Option panel methods](../../../data_reports/zn_option_iv.md)

## Bauer and Chernov comparison and next study

Bauer and Chernov measure model-free risk-neutral skewness from a range of Treasury futures
option strikes and study its relationship with subsequent Treasury excess returns. The brief
reports a negative return coefficient through the one- to three-month horizons. The background
transcript attributes t statistics of −2.83 and −2.40 to three-month regressions in the full
and 2010–2021 samples. Those table entries remain unverified in this offline study. The
2019–2021 validation months also fall inside the paper's reported sample. H1's sign on priced
trades is consistent with the reported direction. A two-wing proxy, thresholded one-month
futures trades, and desk-cost P&L yield a different estimand from their predictive regression.
[Bauer and Chernov (2024)](https://doi.org/10.1111/jofi.13276) · [Background transcript](../../../lit/gemini_app/options_2026-12-03.md)

For a second round, retain outgoing and incoming contracts through the effective switch
clock and pre-register the holiday fill and matching information cutoff. Reconcile the same
registered sample before retesting. A separate pre-registered measurement would build
model-free skewness from point-in-time OTM strikes, audit smile coverage, and compare a
continuous excess-return regression with the trading rule across declared horizons. The weak
priced development t and the dependence on one validation trade give no basis for promoting
a different threshold from this run.

In plain language, expensive protection against rising yields pointed in the expected
direction on average. The profitable months were too inconsistent for the rule to pass,
and a single April 2022 gain accounted for more than the available validation profits. The
extract also lost trades at early closes and contract switches. The evidence is too weak
to take this rule to the holdout.

With `USTALPHA_DATA_DIR` pointing at the supplied extract, run
`uv run --locked python research/signals/VOL-1/codex/study.py` from the repository root to
regenerate [results.json](results.json) and [trials.csv](trials.csv).
