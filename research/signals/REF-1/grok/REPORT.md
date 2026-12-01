# REF-1 · Pre-refunding gains in Treasury futures (Grok)

Decision: **reject**. Validation mean is non-positive. On development the positive mean sits in the month-end days. Reported as **EOM-1**.

## (a) What was done

H1 is long the ZB contract from the 15:00 mark on the trading day before D to the 15:00 mark
on D. D is the last regular trading day before `estimates_date` in
`configs/calendars/treasury_refunding.csv`. The 15:00 mark is the close of the 1-minute bar
that starts at 14:59 New York. The contract is the front, or the second from the front's
first-notice day, chosen on the exit session and held for the whole trade (SEAS-1). Return
is price bps divided by duration 13.5. The desk round trip is two orders of USD 3k DV01.
The stress is one tick plus USD 2.50 per contract for the round trip, converted at that
event's entry price and the tick valid on the entry date. Development is TRA dates
2010-06-07 through 2018-12-31 (34 events). Validation is 2019-01-01 through 2022-12-31
(16 events). The holdout is not in the extract and was not run.

Deviations, all labelled. The session file has no regular-day flag, so a regular day is a
weekday with a ZN front bar at 14:59. The executable fill (open of the 15:00 bar) is a
sensitivity beside H1. Basket cells put USD 3k DV01 in total, split equally across the legs.
The coupon-size sign is the change in nominal note and bond offering amounts between the
two previous refunding quarters in `treasury_auctions_notes_bonds.csv`, which is public
before D. It is an example of issuance news known before D, not the TBAC recommendation.
The debt-ceiling flag is a fixed list of statutory episodes, a proxy for the paper's
within-1-percent definition, which needs a debt-stock series this extract does not have.
An FOMC-in-the-prior-five-sessions flag is included because Table 11 of the paper puts the
cash effect there. The morning clock (07:30-12:00 on D) is included because the paper's
intraday path rises mainly in the morning. Thresholds were not fit on returns. t is the
plain t. Family Holm uses development one-sided p-values. Contrasts use two-sided p-values.

## (b) Results and kill verdicts

- Development, desk cost: n=34, mean net 2.181 yield bp (USD 6542 per event; at four events a year, USD 26167 a year and USD 104 per business day), t=2.65, hit rate 0.79, median 2.910, largest 12.27 (mean without it 1.875, t 2.38), smallest -12.02, annual Sharpe 0.91. Bootstrap 95% for the mean [0.49, 3.74]. Gross mean 2.210 yield bp (29.8 price bp). Stress mean 2.036 yield bp (t 2.48, USD 6107 per event).
- Validation, desk cost: n=16, mean net -0.418 yield bp (USD -1253 per event; at four events a year, USD -5013 a year and USD -20 per business day), t=-0.58, hit rate 0.56, median 0.109, largest 4.17 (mean without it -0.724, t -1.03), smallest -6.46, annual Sharpe -0.29. Bootstrap 95% for the mean [-1.83, 0.92]. Gross mean -0.388 yield bp (-5.2 price bp). Stress mean -0.549 yield bp (t -0.76, USD -1646 per event).
- Development, 15:00 open fill: n=34, mean net 2.147 yield bp (USD 6442 per event; at four events a year, USD 25767 a year and USD 102 per business day), t=2.60, hit rate 0.79, median 2.956, largest 12.27 (mean without it 1.840, t 2.33), smallest -12.02, annual Sharpe 0.89. Bootstrap 95% for the mean [0.50, 3.66]. Gross mean 2.177 yield bp (29.4 price bp). Stress mean 2.002 yield bp (t 2.43, USD 6007 per event).
- Validation, 15:00 open fill: n=16, mean net -0.411 yield bp (USD -1233 per event; at four events a year, USD -4933 a year and USD -20 per business day), t=-0.56, hit rate 0.50, median 0.057, largest 4.34 (mean without it -0.728, t -1.03), smallest -6.65, annual Sharpe -0.28. Bootstrap 95% for the mean [-1.79, 0.93]. Gross mean -0.382 yield bp (-5.2 price bp). Stress mean -0.542 yield bp (t -0.74, USD -1626 per event).

Kill 1 (development mean > 0 and t >= 1.5): pass.
Kill 2 (validation mean > 0): fail.
Kill 3 is the holdout and was not run. Annual Sharpe uses four events a year.
The desk's target is an annual Sharpe of 2-3 and about USD 3k a day on USD 3k of DV01.

### Development events

| TRA | pre-TRA day D | net yield bp | net USD | month-end |
|---|---|---:|---:|---|
| 2010-08-02 | 2010-07-30 | 10.55 | 31650 | yes |
| 2010-11-01 | 2010-10-29 | 4.42 | 13247 | yes |
| 2011-01-31 | 2011-01-28 | 4.38 | 13146 | yes |
| 2011-05-02 | 2011-04-29 | 1.87 | 5599 | yes |
| 2011-08-01 | 2011-07-29 | 12.27 | 36820 | yes |
| 2011-10-31 | 2011-10-28 | 8.01 | 24016 | yes |
| 2012-01-30 | 2012-01-27 | 3.21 | 9637 | yes |
| 2012-04-30 | 2012-04-27 | 2.25 | 6745 | yes |
| 2012-07-30 | 2012-07-27 | -12.02 | -36063 | yes |
| 2012-10-29 | 2012-10-26 | 6.44 | 19322 | yes |
| 2013-02-04 | 2013-02-01 | -3.26 | -9769 | no |
| 2013-04-29 | 2013-04-26 | 4.82 | 14467 | yes |
| 2013-07-29 | 2013-07-26 | 3.77 | 11313 | no |
| 2013-11-04 | 2013-11-01 | -5.70 | -17091 | no |
| 2014-02-03 | 2014-01-31 | 1.88 | 5644 | yes |
| 2014-04-28 | 2014-04-25 | 2.38 | 7138 | no |
| 2014-08-04 | 2014-08-01 | 3.17 | 9516 | no |
| 2014-11-03 | 2014-10-31 | -2.48 | -7445 | yes |
| 2015-02-02 | 2015-01-30 | 3.82 | 11457 | yes |
| 2015-05-04 | 2015-05-01 | -9.02 | -27067 | no |
| 2015-08-03 | 2015-07-31 | 3.85 | 11549 | yes |
| 2015-11-02 | 2015-10-30 | 2.50 | 7487 | yes |
| 2016-02-01 | 2016-01-29 | 4.89 | 14666 | yes |
| 2016-05-02 | 2016-04-29 | 2.82 | 8445 | yes |
| 2016-08-01 | 2016-07-29 | 4.64 | 13933 | yes |
| 2016-10-31 | 2016-10-28 | -1.17 | -3508 | yes |
| 2017-01-30 | 2017-01-27 | 2.75 | 8255 | yes |
| 2017-05-01 | 2017-04-28 | 1.33 | 4004 | yes |
| 2017-07-31 | 2017-07-28 | 3.00 | 9013 | yes |
| 2017-10-30 | 2017-10-27 | 2.43 | 7287 | yes |
| 2018-01-29 | 2018-01-26 | -3.44 | -10314 | no |
| 2018-04-30 | 2018-04-27 | 4.36 | 13081 | yes |
| 2018-07-30 | 2018-07-27 | 1.27 | 3805 | yes |
| 2018-10-29 | 2018-10-26 | 4.14 | 12430 | no |

### Validation events

| TRA | pre-TRA day D | net yield bp | net USD | month-end |
|---|---|---:|---:|---|
| 2019-01-28 | 2019-01-25 | -3.52 | -10568 | no |
| 2019-04-29 | 2019-04-26 | 2.17 | 6517 | yes |
| 2019-07-29 | 2019-07-26 | 0.12 | 362 | no |
| 2019-10-28 | 2019-10-25 | -2.78 | -8335 | no |
| 2020-02-03 | 2020-01-31 | 2.38 | 7154 | yes |
| 2020-05-04 | 2020-05-01 | -1.05 | -3159 | no |
| 2020-08-03 | 2020-07-31 | 0.10 | 293 | yes |
| 2020-11-02 | 2020-10-30 | -1.24 | -3705 | yes |
| 2021-02-01 | 2021-01-29 | -3.99 | -11965 | yes |
| 2021-05-03 | 2021-04-30 | 0.41 | 1237 | yes |
| 2021-08-02 | 2021-07-30 | 2.65 | 7949 | yes |
| 2021-11-01 | 2021-10-29 | 1.70 | 5104 | yes |
| 2022-01-31 | 2022-01-28 | 1.46 | 4380 | yes |
| 2022-05-02 | 2022-04-29 | -2.82 | -8448 | yes |
| 2022-08-01 | 2022-07-29 | 4.17 | 12524 | yes |
| 2022-10-31 | 2022-10-28 | -6.46 | -19392 | yes |

## (c) Comparison with Wang and Zhao

Figures below are from the 16 July 2025 draft (https://chenwang.one/files/pretra.pdf,
SSRN 4764295), as extracted in `research/lit/ref1_wang_zhao_2025.md`. This run did not
re-open the PDF. Table 2: 30-year pre-TRA mean +24.33 price bp (t 3.27, N=129, 1991Q4-2023).
Table 2 Panel B: 30-year yield change -1.71 bp. Table 3: pre-TRA coefficient +22.25 price bp
(implied t 2.99). With day-of-week and end-of-month controls (last five trading days) the
30-year coefficient is +14.78 (implied t 1.88). The 2002-2023 mean is +27.55 price bp (t 2.85).
The paper has no Treasury futures backtest. Its intraday path, on Tradeweb mids, rises from
the New York open on the pre-TRA day and does not reverse at the Monday 15:00 release.

This study's development gross is 29.8 price bp (2.21 yield bp). That is the same sign as +24.3 price bp and
the same order as the 2002-2023 cash mean of +27.6. Validation gross is -5.2 price bp. The futures sample is 2010-2022 only,
so validation still sits inside the paper's cash sample. The futures mean over 2019-2022
is negative. That window is a later slice of the paper's sample. The post-paper test is the holdout.
The holdout, which is partly after the paper, was not run.

## (d) Family, placebo, and the month-end overlap with EOM-1

The placebo is the same ZB settlement trade on the trading day before every other Monday
in each TRA's month. Placebo days that land on a real pre-TRA day are dropped.

- Placebo, development: n=128, mean net -0.290 yield bp (USD -869 per event; at four events a year, USD -3476 a year and USD -14 per business day), t=-0.69, hit rate 0.52, median 0.123, largest 12.53 (mean without it -0.391, t -0.95), smallest -15.24, annual Sharpe -0.12. Bootstrap 95% for the mean [-1.10, 0.51]. Gross mean -0.260 yield bp (-3.5 price bp). Stress mean -0.433 yield bp (t -1.03, USD -1299 per event).
- Placebo, validation: n=59, mean net -1.219 yield bp (USD -3656 per event; at four events a year, USD -14626 a year and USD -58 per business day), t=-1.99, hit rate 0.44, median -0.365, largest 8.02 (mean without it -1.378, t -2.29), smallest -12.91, annual Sharpe -0.52. Bootstrap 95% for the mean [-2.41, -0.03]. Gross mean -1.189 yield bp (-16.1 price bp). Stress mean -1.350 yield bp (t -2.21, USD -4051 per event).

Month-end means D is one of the last three regular trading days of its month, the EOM-1
window (enter at the prior close, exit on the last session, three sessions of P&L).
The paper's control is the last five trading days, reported beside it.

### development

- Last three sessions: n=26, mean 3.157 yield bp, t=3.68, stress mean 3.013 (t 3.52)
- Earlier in the month: n=8, mean -0.993 yield bp, t=-0.56, stress mean -1.141 (t -0.65)
- Last five sessions: n=30, mean 2.965 yield bp, t=3.82, stress mean 2.820 (t 3.64)
- Outside the last five: n=4, mean -3.701 yield bp, t=-1.44, stress mean -3.846 (t -1.49)

### validation

- Last three sessions: n=12, mean 0.046 yield bp, t=0.05, stress mean -0.086 (t -0.10)
- Earlier in the month: n=4, mean -1.808 yield bp, t=-2.19, stress mean -1.936 (t -2.34)
- Last five sessions: n=15, mean -0.375 yield bp, t=-0.49, stress mean -0.508 (t -0.66)
- Outside the last five: n=1, mean -1.053 yield bp, t=n/a, stress mean -1.162 (t n/a)

The pre-registered family has 30 cells (ZN, TN, ZB, UB, equal-DV01 basket of those four; settlement-to-settlement, 07:30-15:00 on D, and through the Monday 15:00 release; month-end days kept or excluded). 22 have a positive development mean. 3 survive Holm at 5% (one-sided p, development): `ZN|settle|kept`, `ZN|ny|kept`, `TN|ny|kept`. Each cell's Holm p-value is in `results.json`.

- `ZN|settle|kept`: development mean 2.947 (t 3.20, n=34), validation mean -0.648 (t -0.72, n=16), Holm p 0.043.
- `ZN|ny|kept`: development mean 2.259 (t 3.33, n=34), validation mean 0.159 (t 0.19, n=15), Holm p 0.031.
- `TN|ny|kept`: development mean 3.100 (t 4.49, n=10), validation mean 0.467 (t 0.49, n=13), Holm p 0.023.

Contrasts are two-sided, then Holm-adjusted across this list.

- h1_minus_placebo: t=2.67, p=0.010, Holm p=0.060
- month_end_minus_rest: t=2.11, p=0.060, Holm p=0.299
- last5_minus_rest: t=2.48, p=0.076, Holm p=0.305
- settle_minus_ny: t=0.80, p=0.429, Holm p=0.857
- through_minus_settle: t=0.37, p=0.717, Holm p=0.857
- mark_minus_open: t=1.44, p=0.160, Holm p=0.479

## (e) Data problems

Trading days with a 14:59 ZN bar: 3141. Session rows in the extract: 3238. Weekends and sessions without a 14:59 bar (early closes, holidays, the thin Sunday row) are not
regular days. H1 has a finite ZB mark on all 34 development and 16 validation events.
Tick fallbacks: 0. TN before 2016-01-12 is excluded (the old TN code is a different contract). TRA Mondays with no 15:00 session, so the through-release exit is missing: ['2012-10-29']. The 2012-10-29 miss is the Sandy closure. `instruments.contract_multiplier` is an int32
sentinel, so the stress fee uses the SEAS-1 face amounts. First notice is the last weekday
of the month before delivery, which ignores exchange holidays.

## (f) How far the signal can be pushed

The search evaluated 204 variants. Rule: max development plain t among size 3k variants with n>=12; validation unused. The selected cell is `ZB|settle|only_me|k3` (root ZB, clock settle, filter only_me, USD 3.0k DV01). Deflated Sharpe of that cell, using the cross-sectional
variance of the trial Sharpes and the full trial count, is 0.057.

- Selected cell, development: n=26, mean net 3.157 yield bp (USD 9472 per event; at four events a year, USD 37886 a year and USD 150 per business day), t=3.68, hit rate 0.88, median 3.108, largest 12.27 (mean without it 2.793, t 3.45), smallest -12.02, annual Sharpe 1.44. Bootstrap 95% for the mean [1.38, 4.72]. Gross mean 3.187 yield bp (43.0 price bp). Stress mean 3.013 yield bp (t 3.52, USD 9040 per event).
- Selected cell, validation: n=12, mean net 0.046 yield bp (USD 137 per event; at four events a year, USD 549 a year and USD 2 per business day), t=0.05, hit rate 0.67, median 0.936, largest 4.17 (mean without it -0.330, t -0.37), smallest -6.46, annual Sharpe 0.03. Bootstrap 95% for the mean [-1.73, 1.65]. Gross mean 0.075 yield bp (1.0 price bp). Stress mean -0.086 yield bp (t -0.10, USD -258 per event).

Validation of the selected cell was not used to choose it. Cells with fewer than 12
development events stay in the ranking and in the deflated-Sharpe count, and the rule
bars them from selection, which is why a four-event coupon-up cell can lead the t table.
Sizing variants (USD 1k, 1.5k and 6k on H1) are inside the count. A larger order changes
the desk net in yield bp. Annual Sharpe still scales with the square root of four events
a year. USD 3k a day on USD 3k of DV01 would require a much larger edge per event than
this quarterly trade has shown.

Top cells by development t (validation shown only as a report):

| cell | dev n | dev mean bp | dev t | val n | val mean bp | val t |
|---|---:|---:|---:|---:|---:|---:|
| `LONG|settle|coupon_up|k3` | 4 | 3.353 | 4.54 | 7 | -0.333 | -0.47 |
| `ZB|settle|coupon_up|k3` | 4 | 3.665 | 4.50 | 7 | -0.496 | -0.69 |
| `TN|ny|all|k3` | 10 | 3.100 | 4.49 | 13 | 0.467 | 0.49 |
| `UB|settle|coupon_up|k3` | 4 | 3.021 | 4.19 | 7 | -0.190 | -0.27 |
| `BASKET|ny|all|k3` | 9 | 3.064 | 4.00 | 12 | 0.348 | 0.36 |
| `TN|morning|all|k3` | 9 | 2.443 | 3.79 | 13 | 0.637 | 0.66 |
| `ZB|settle|only_me|k3` | 26 | 3.157 | 3.68 | 12 | 0.046 | 0.05 |
| `LONG|settle|only_me|k3` | 26 | 3.053 | 3.49 | 12 | 0.144 | 0.17 |
| `LONG|ny|debt|k3` | 4 | 2.794 | 3.45 | 3 | 2.458 | 1.20 |
| `ZT|settle|all|k3` | 34 | 1.559 | 3.43 | 16 | -0.904 | -0.95 |
| `ZB|ny|only_me|k3` | 24 | 2.670 | 3.43 | 12 | 1.040 | 1.19 |
| `ZF|settle|all|k3` | 34 | 2.885 | 3.39 | 16 | -0.582 | -0.59 |

### Selected-cell development events

| TRA | pre-TRA day D | net yield bp | net USD | month-end |
|---|---|---:|---:|---|
| 2010-08-02 | 2010-07-30 | 10.55 | 31650 | yes |
| 2010-11-01 | 2010-10-29 | 4.42 | 13247 | yes |
| 2011-01-31 | 2011-01-28 | 4.38 | 13146 | yes |
| 2011-05-02 | 2011-04-29 | 1.87 | 5599 | yes |
| 2011-08-01 | 2011-07-29 | 12.27 | 36820 | yes |
| 2011-10-31 | 2011-10-28 | 8.01 | 24016 | yes |
| 2012-01-30 | 2012-01-27 | 3.21 | 9637 | yes |
| 2012-04-30 | 2012-04-27 | 2.25 | 6745 | yes |
| 2012-07-30 | 2012-07-27 | -12.02 | -36063 | yes |
| 2012-10-29 | 2012-10-26 | 6.44 | 19322 | yes |
| 2013-04-29 | 2013-04-26 | 4.82 | 14467 | yes |
| 2014-02-03 | 2014-01-31 | 1.88 | 5644 | yes |
| 2014-11-03 | 2014-10-31 | -2.48 | -7445 | yes |
| 2015-02-02 | 2015-01-30 | 3.82 | 11457 | yes |
| 2015-08-03 | 2015-07-31 | 3.85 | 11549 | yes |
| 2015-11-02 | 2015-10-30 | 2.50 | 7487 | yes |
| 2016-02-01 | 2016-01-29 | 4.89 | 14666 | yes |
| 2016-05-02 | 2016-04-29 | 2.82 | 8445 | yes |
| 2016-08-01 | 2016-07-29 | 4.64 | 13933 | yes |
| 2016-10-31 | 2016-10-28 | -1.17 | -3508 | yes |
| 2017-01-30 | 2017-01-27 | 2.75 | 8255 | yes |
| 2017-05-01 | 2017-04-28 | 1.33 | 4004 | yes |
| 2017-07-31 | 2017-07-28 | 3.00 | 9013 | yes |
| 2017-10-30 | 2017-10-27 | 2.43 | 7287 | yes |
| 2018-04-30 | 2018-04-27 | 4.36 | 13081 | yes |
| 2018-07-30 | 2018-07-27 | 1.27 | 3805 | yes |

### Selected-cell validation events

| TRA | pre-TRA day D | net yield bp | net USD | month-end |
|---|---|---:|---:|---|
| 2019-04-29 | 2019-04-26 | 2.17 | 6517 | yes |
| 2020-02-03 | 2020-01-31 | 2.38 | 7154 | yes |
| 2020-08-03 | 2020-07-31 | 0.10 | 293 | yes |
| 2020-11-02 | 2020-10-30 | -1.24 | -3705 | yes |
| 2021-02-01 | 2021-01-29 | -3.99 | -11965 | yes |
| 2021-05-03 | 2021-04-30 | 0.41 | 1237 | yes |
| 2021-08-02 | 2021-07-30 | 2.65 | 7949 | yes |
| 2021-11-01 | 2021-10-29 | 1.70 | 5104 | yes |
| 2022-01-31 | 2022-01-28 | 1.46 | 4380 | yes |
| 2022-05-02 | 2022-04-29 | -2.82 | -8448 | yes |
| 2022-08-01 | 2022-07-29 | 4.17 | 12524 | yes |
| 2022-10-31 | 2022-10-28 | -6.46 | -19392 | yes |

## (g) Plain language

Being long the 30-year Treasury future from the afternoon before the pre-refunding day until the afternoon of that day made about 2.18 yield bp per event in 2010-2018 after the desk's cost (t 2.65, about USD 104 a business day on USD 3k of DV01). In 2019-2022 the same trade averaged -0.42 yield bp (t -0.58, about USD -20 a business day). Most of those days are also month-end days, which is the EOM-1 window. Four trades a year cannot produce a Sharpe of 2-3 or USD 3k a day at this DV01. The pre-registered decision is reject. Validation mean is non-positive. On development the positive mean sits in the month-end days.
