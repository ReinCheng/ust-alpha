# TSM-1 Round 1 — Codex

**Reject H1 at the development gate.** The weekly ZT trend rule earned −0.231 yield bp after
desk costs in development (Newey–West t = −1.32), and it lost money gross. Validation earned
+0.147 bp (t = 0.45). Its best week contributed almost the entire validation gain. All five
secondary tests had negative development means. The L2 gate was not reached and the holdout
stayed sealed.

## Registered results

Figures are yield bp per eligible week unless otherwise specified. USD results use USD 3,000
DV01. Hit rates include flat weeks at zero. The position-change count includes entries, exits to
flat and reversals at included decisions. A roll with the same target leaves that count alone.

| Sample | Eligible / scheduled | Long / short / flat | Position changes | Gross | Desk net | NW t (lag) | Annual Sharpe | Hit rate | USD/week | USD/session held | Tick stress net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 378 / 447 | 26.7% / 20.9% / 52.4% | 103 | −0.225 | −0.231 | −1.32 (5) | −0.47 | 23.3% | −694 | −141 | −0.296 |
| Validation | 171 / 209 | 15.8% / 25.7% / 58.5% | 41 | +0.152 | +0.147 | +0.45 (4) | +0.19 | 20.5% | +442 | +89 | +0.119 |

Development long and short weeks averaged −0.266 bp (101 weeks) and −0.766 bp (79), respectively.
Validation long weeks averaged −0.663 bp (27) and short weeks +0.980 bp (44). All 198 development
flats and 100 validation flats came from incomplete 21-session histories. The annualization in
the table uses 52 weeks, and USD per session is total eligible P&L divided by the number of
session-to-session intervals held or tracked while flat (1,864 development and 849 validation).

| Kill criterion | Result | Decision |
| --- | --- | --- |
| 1. Development mean above zero and NW t at least 1.5 | −0.231 bp and −1.32 | **Reject.** Both conditions failed. |
| 2. Validation mean above zero | +0.147 bp | Pass on the registered sign condition. |
| 3. L1 to L2 | Development failed | Not reached. The holdout mean and t thresholds remain unevaluated. |

With 378 eligible weeks, the independence approximation puts the Sharpe needed for t = 1.5
near 0.56, versus about 0.5 in the power plan. Dependence and the large flat share further limit
what the sample says about smaller effects. The six-trial deflated Sharpe probabilities for H1
were 0.004 in development and 0.295 in validation.

## Benchmark and diagnostics

The always-long ZT benchmark uses identical eligible weeks and pays for rolls. The difference
is computed week by week. The FOMC diagnostic drops periods containing a scheduled or unscheduled
statement from the realized P&L series. Its date interval is open at entry and closed at exit,
which assigns statements on an exit date to the exposure held before that day's mark.

| Sample | Always long net (NW t) | H1 minus always long (NW t) | H1 ex-FOMC net (NW t) | FOMC weeks removed | H1 net vs. ZT yield-change correlation |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | +0.215 (+0.76) | −0.446 (−1.37) | −0.200 (−1.01) | 69 | +0.016 |
| Validation | −1.488 (−1.89) | +1.635 (+1.67) | +0.234 (+0.51) | 33 | +0.255 |

The validation benchmark loss accounts for most of the relative advantage. The validation
paired t ranges from −0.04 to +2.25 when omitting one year at a time. The ex-FOMC result is
weak in both windows, with a positive validation mean across 138 eligible weeks.

## Secondary family

Only development decisions were scored. P-values are one-sided Student t tails of the registered
Newey–West statistic, with T−1 degrees of freedom, adjusted across the five tests by Holm.
The DSR uses the cross-trial standard deviation of annualized Sharpe ratios across H1 and S1–S5.
I converted that dispersion back to each rule's observation frequency, and carried the
development dispersion into the H1 validation calculation. The benchmark, stress and diagnostics
are descriptive. DSR assumes independent observations in its sampling approximation.

| Rule | Eligible / scheduled | Unit | Desk net | NW t | Annual Sharpe | Raw p | Holm p | DSR |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| S1 ZF | 378 / 447 | bp/week | −0.062 | −0.19 | −0.07 | 0.575 | 1.000 | 0.067 |
| S2 Monthly decisions | 48 / 103 | bp/month | −1.557 | −2.57 | −1.10 | 0.993 | 1.000 | <0.001 |
| S3 Long only | 378 / 447 | bp/week | −0.071 | −0.57 | −0.21 | 0.715 | 1.000 | 0.028 |
| S4 63 sessions | 378 / 447 | bp/week | −0.030 | −0.38 | −0.16 | 0.649 | 1.000 | 0.037 |
| S5 Scaled | 378 / 447 | bp/week | −0.115 | −0.94 | −0.34 | 0.827 | 1.000 | 0.012 |

S2 had 16 active months and 32 flat months. S4 had 43 active weeks and 335 flat weeks.
These rules had especially limited exposure to the mechanism they were intended to test.

## Concentration

Dates are decision dates. Parentheses give the full sample's mean with that observation removed.
The unit is yield bp per week except for S2, which is per month. The last column gives the range
of Newey–West t-statistics across leave-one-decision-year-out samples.

| Desk net series | Sample | Best date | Best (mean ex-best) | Worst date | Worst (mean ex-worst) | Leave-one-year-out t |
| --- | --- | --- | ---: | --- | ---: | ---: |
| H1 | Development | 2015-10-30 | +13.53 (−0.268) | 2016-03-24 | −13.59 (−0.196) | [−1.62, −0.84] |
| H1 | Validation | 2022-10-28 | +24.94 (+0.0016) | 2022-11-04 | −29.50 (+0.322) | [−0.16, +1.22] |
| Always long | Development | 2016-03-24 | +13.57 (+0.180) | 2011-01-28 | −21.41 (+0.273) | [+0.33, +1.28] |
| Always long | Validation | 2022-11-04 | +29.48 (−1.670) | 2022-06-03 | −40.11 (−1.261) | [−2.33, −0.06] |
| H1 minus always long | Development | 2015-10-30 | +27.08 (−0.519) | 2016-03-24 | −27.16 (−0.376) | [−2.05, −0.89] |
| H1 minus always long | Validation | 2022-10-28 | +49.88 (+1.352) | 2022-11-04 | −58.97 (+1.992) | [−0.04, +2.25] |
| H1 ex-FOMC | Development | 2015-10-30 | +13.53 (−0.244) | 2016-03-24 | −13.59 (−0.156) | [−1.32, −0.45] |
| H1 ex-FOMC | Validation | 2022-04-14 | +21.80 (+0.077) | 2022-11-04 | −29.50 (+0.451) | [−0.04, +0.77] |
| S1 ZF | Development | 2013-06-14 | +37.81 (−0.163) | 2016-11-04 | −33.86 (+0.028) | [−0.50, +0.33] |
| S2 Monthly decisions | Development | 2013-03-28 | +4.10 (−1.677) | 2011-03-31 | −23.76 (−1.084) | [−2.93, −1.94] |
| S3 Long only | Development | 2014-10-02 | +10.11 (−0.098) | 2016-05-13 | −13.58 (−0.035) | [−1.25, +0.10] |
| S4 63 sessions | Development | 2013-08-30 | +8.96 (−0.054) | 2013-09-13 | −13.12 (+0.004) | [−1.08, +1.62] |
| S5 Scaled | Development | 2015-10-30 | +11.85 (−0.147) | 2016-03-24 | −13.59 (−0.079) | [−1.49, −0.29] |

H1's validation mean under tick stress falls to −0.027 bp after removing its best week.
The full annual, concentration and side breakdowns are in [results.json](results.json).

| Decision year | Eligible weeks | H1 gross | H1 desk net | H1 stress net | Desk NW t |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2010 (partial) | 24 | −0.420 | −0.425 | −0.475 | −0.79 |
| 2011 | 45 | −0.109 | −0.114 | −0.167 | −0.19 |
| 2012 | 41 | −0.146 | −0.151 | −0.204 | −0.66 |
| 2013 | 49 | +0.235 | +0.227 | +0.134 | +0.70 |
| 2014 | 45 | −0.365 | −0.372 | −0.443 | −0.53 |
| 2015 | 41 | −0.090 | −0.095 | −0.148 | −0.23 |
| 2016 | 45 | −0.711 | −0.719 | −0.817 | −1.65 |
| 2017 | 45 | +0.324 | +0.320 | +0.270 | +0.78 |
| 2018 | 43 | −0.890 | −0.894 | −0.942 | −1.38 |
| 2019 | 44 | −0.736 | −0.740 | −0.767 | −1.14 |
| 2020 | 41 | +0.068 | +0.065 | +0.047 | +0.48 |
| 2021 | 43 | +0.567 | +0.560 | +0.519 | +1.35 |
| 2022 | 43 | +0.725 | +0.721 | +0.695 | +0.69 |

## Implementation and data limits

- I used the extract's session calendar and selected each period's last trading session before
  checking its prices. The 14:59 New York bar ends at the decision, and the fallback searches
  back to 14:00 within that session and dated contract. The return ending at a switch uses the
  incoming contract on both dates, with the prior session's incoming mark as the starting price.
  I required every consecutive daily return in the 21- or 63-session window. When a decision mark
  is absent, the simulation carries its prior signed target until the next markable decision.
- I used complete holding-period paths for H1 and the benchmark. An unavailable endpoint,
  missing adjacent-session return or incomplete roll pair can exclude a period. The counts
  reconcile as 447 = 101 long + 79 short + 198 flat + 69 excluded in development, and
  209 = 27 + 44 + 100 + 38 in validation. The replay still updates exposure at markable
  decisions inside excluded periods. Reported P&L and costs come from the included periods.
  The exit for the 2018-12-28 decision is 2019-01-04,
  with P&L assigned by decision date. The final measured hold ends on 2022-12-30 and liquidates
  at that mark. The 2022-12-30 decision is separately listed as having no next decision in the
  extract. The code records overlapping exclusion reasons and the dates of every unavailable
  daily front mark.
- Each root had 97 missing afternoon front marks among 3,238 session labels and seven mapped
  rolls with incomplete mark pairs. ZT used two stale fallbacks, at most two
  minutes old. The calendar includes a one-bar Sunday label on 2018-08-05, the initial session
  without ZT or ZF front bars on 2010-06-07, and partial outages around 2020-02-27, 2020-02-28 and
  2020-06-30. Shortened holiday sessions account for much of the remaining missingness.
  The repository flags potential spread-leg prints in the pre-2015-11-19 OHLCV feed.
  [Data-quality register](../../../../configs/data_quality.csv)
- At a mark where both a target change and a roll occur, I close the old position and open
  the new target once each. I assign openings to the week entered and closings to the week
  exited, so a fully flat week earns exactly zero. The same rule applies at month boundaries.
  For scaling I use the sample standard deviation of earlier available signals, and set weight
  to zero until at least two such signals and a positive standard deviation are available.
  Stress charges half the round trip on each leg, using the mark's price and the fixed duration
  to convert to yield bp. ZT uses the older tick through the prior session of 2019-01-14, the
  first session with prices on the finer grid in the extract. The historical tick date is
  inferred from the bars. ZF uses the same tick throughout.
- The registered 15:00 roll convention uses the next session's mapped front, which is based on
  full prior-session volume. The volume leader observable by 15:00 would have called a ZT
  change on 2013-02-27 and 2014-08-28 ahead of the mapping. The mapped ZF roll on 2022-11-28 had a
  different leader at 15:00 and falls outside S1's evaluated window. These discrepancies limit
  the inference about executable contract selection. The reported P&L uses the registered
  roll convention. The same-mark fills are an execution assumption. The signal and signed DV01
  target use only completed bars through their decision. [Front-map construction](../../../../src/ustalpha/data/reference.py)
- The raw-price check perturbed all four OHLC fields for every bar completing after each
  cutoff and verified exact equality of the prior signals and signed positions. It covered 715
  ZT cutoffs and 447 ZF cutoffs, for 4,626,915,404 and 4,982,025,588 price-value/cutoff pairs,
  respectively. A synthetic check covered DST, the exact close boundary, same-contract roll
  endpoints, order accounting and lagged scaling. A second calculation reconciled H1's eligible
  counts and gross and net means, plus the always-long net means. Newey–West uses the ordered
  eligible observations, including for filtered series and leave-one-year-out summaries.

The items above specify boundary and accounting conventions where the registration leaves a
choice. I used the frozen rules, windows, costs and gates. The monthly trial log uses
`net_bp_per_month` to match the registered unit, and each candidate/window has one record with
the NW t in its note. [Pre-registration](../README.md) · [Trial log](trials.jsonl)

## Literature comparison and round 2

Sihvonen finds that the prior month's return forecasts the next month's US Treasury bond return,
with a stronger effect at shorter maturities and after positive months. H1 tests a weekly hold
in 2-year futures. S2 moves to a monthly hold and S3 isolates positive signals. Neither earns a
positive development mean. The 48 complete monthly holds, substantial missing-mark flats and the
later futures sample limit the comparison with the paper's 1971–2019 Treasury bond sample.
[Sihvonen, *Review of Finance* (2024)](https://econpapers.repec.org/RePEc:oup:revfin:v:28:y:2024:i:3:p:805-830.)

Huang, Li, Wang and Zhou challenge standard pooled time-series momentum inference and compare
its profits with historical-mean strategies. The always-long ZT comparison asks a related
question about the value of timing direction. H1 underperformed the benchmark in development.
In validation the paired spread mainly reflects avoiding a losing long position, and its
leave-one-year-out t crosses zero. This experiment gives weak evidence for a repeatable timing
premium in this futures sample. [Huang et al., *Journal of Financial Economics* (2020)](https://econpapers.repec.org/RePEc:eee:jfinec:v:135:y:2020:i:3:p:774-794)

Round 2 is unwarranted on these results. If the study is reopened after independent review, my
first change would be a separately registered comparison on complete, point-in-time marks with a
roll schedule known by 15:00. That would test whether the current loss depends on holiday and
data-outage censoring, before considering signal changes. A fairer test of the paper would
pre-register a cash Treasury monthly replication on a longer history.

## Plain language

The rule bought two-year Treasury futures after their prices had risen over about a month and
sold them after prices had fallen. It lost money in the earlier sample even before trading
costs. It earned a little in the later sample, nearly all from one week. Simply holding the
futures did worse in that later period, when the rule spent much of its time flat or short.
The registered test calls for rejecting the rule on this evidence.

Run from the repository root with `USTALPHA_DATA_DIR` pointing at the frozen extract.

```sh
PYTHONDONTWRITEBYTECODE=1 uv run --locked python research/signals/TSM-1/codex/study.py
```

The offline repository gate passed with 562 tests. Four tests requiring data outside the study
extract were deselected alongside the repository's network exclusion. Strict mypy also passed on
`study.py`. A second run reproduced `results.json` and `trials.jsonl` byte for byte.
