# CARRY-1 · Weekly Treasury futures curve carry

**Reject.** H1 lost **0.035 yield bp per week** after desk costs in development and **0.699 bp per week** in validation. Development's gain over the static steepener had a Newey–West t of **0.84**. In validation H1 trailed the steepener by **0.271 bp per week**. Both registered kill criteria triggered. The holdout was ineligible and remains unrun.

## H1 and the static steepener

P&L is in yield-equivalent bp per week at USD 3,000 DV01 per leg. Time in the flattener is the share of scored holding weeks. USD per trading day divides the window's total net P&L by its subsequent exchange sessions.

| Window by decision date | Scheduled | Trade weeks | Flat | Excluded | Reversals | Flattener | Leg rolls | Trading days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development, 2010-06-07 to 2018-12-31 | 447 | 447 | 0 | 0 | 18 | 44.3% | 68 | 2,201 |
| Validation, 2019-01-01 to 2022-12-31 | 209 | 208 | 0 | 1 | 13 | 63.5% | 32 | 1,031 |

The sole exclusion was the decision on **2022-12-30**. Its 15:00 mark closed the position from 2022-12-23. The extract had no later mark for a new position. Weeks with an unchanged position count as trade weeks. The 2018-12-28 to 2019-01-04 holding week belongs to development by its decision date. H1 stays live at the boundary, and the secondary books end at the 2019-01-04 mark.

| Window | Series | Mean bp/week | NW t | Annual Sharpe | Hit rate | USD/week | USD/trading day |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | H1 gross | −0.024 | −0.07 | −0.025 | 48.5% | −72 | −15 |
| Development | **H1 desk net** | **−0.035** | **−0.11** | **−0.036** | 48.5% | −104 | −21 |
| Development | H1 stress net | −0.102 | −0.31 | −0.106 | 47.7% | −307 | −62 |
| Development | Static steepener desk net | −0.481 | −1.52 | −0.499 | 43.6% | −1,443 | −293 |
| Development | H1 less static, paired desk net | +0.446 | +0.84 | +0.279 | 24.6% | +1,339 | +272 |
| Validation | H1 gross | −0.686 | −1.50 | −0.713 | 50.0% | −2,059 | −415 |
| Validation | **H1 desk net** | **−0.699** | **−1.53** | **−0.726** | 50.0% | −2,097 | −423 |
| Validation | H1 stress net | −0.755 | −1.64 | −0.782 | 49.5% | −2,264 | −457 |
| Validation | Static steepener desk net | −0.429 | −0.97 | −0.444 | 44.2% | −1,286 | −259 |
| Validation | H1 less static, paired desk net | −0.271 | −0.43 | −0.218 | 34.1% | −812 | −164 |

In development, H1's net correlation with the static net was −0.370 and its correlation with the weekly change in the GSW 10-year zero yield was −0.326 (439 matched weeks). In validation these correlations were +0.175 and −0.043 (202 matched weeks). The yield diagnostic matches both endpoint observation dates and uses pairwise complete weeks. The static benchmark's gross and stress results are in [results.json](results.json).

### Concentration

The parenthesized figure is the mean bp/week with the named week removed. The t range refits Newey–West after removing each week in turn. Dates label decisions.

| Window and series | Best week, bp (mean without) | Worst week, bp (mean without) | Leave-one-out NW t |
| --- | --- | --- | ---: |
| Development H1 gross | 2011-08-05 +25.45 (−0.081) | 2013-06-14 −29.94 (+0.043) | −0.26 to +0.14 |
| Development H1 desk net | 2011-08-05 +25.45 (−0.092) | 2013-06-14 −29.94 (+0.032) | −0.30 to +0.10 |
| Development H1 stress net | 2011-08-05 +25.45 (−0.160) | 2013-06-14 −29.94 (−0.035) | −0.51 to −0.11 |
| Development static desk net | 2013-06-14 +29.94 (−0.549) | 2011-08-05 −25.45 (−0.425) | −1.81 to −1.35 |
| Development paired desk net | 2011-08-05 +50.90 (+0.333) | 2013-06-14 −59.88 (+0.582) | +0.65 to +1.16 |
| Validation H1 gross | 2022-04-29 +20.48 (−0.789) | 2020-03-06 −33.08 (−0.530) | −1.79 to −1.23 |
| Validation H1 desk net | 2022-04-29 +20.48 (−0.801) | 2020-03-06 −33.08 (−0.543) | −1.82 to −1.26 |
| Validation H1 stress net | 2022-04-29 +20.48 (−0.857) | 2020-03-06 −33.08 (−0.598) | −1.94 to −1.38 |
| Validation static desk net | 2020-03-06 +33.08 (−0.590) | 2021-11-26 −20.14 (−0.333) | −1.33 to −0.75 |
| Validation paired desk net | 2020-06-05 +30.53 (−0.419) | 2020-03-06 −66.15 (+0.048) | −0.66 to +0.08 |

Removing the worst development week raises desk net to +0.032 bp/week and leaves the t below the 1.5 gate. Removing the week of the largest validation loss raises the paired mean just above zero. Absolute H1 validation net stays negative after every single-week deletion.

### Year by year

Each mean is in bp/week. Full concentration and yearly statistics for H1, the benchmark, the paired result, and all six secondaries are in [results.json](results.json).

| Decision year | Weeks | Reversals | Flattener | H1 gross | H1 desk net | H1 stress | Static desk net | H1 less static | H1 net NW t |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010 | 30 | 1 | 96.7% | +0.238 | +0.228 | +0.160 | +0.062 | +0.166 | +0.13 |
| 2011 | 52 | 4 | 84.6% | +1.183 | +1.169 | +1.080 | −2.236 | +3.405 | +0.88 |
| 2012 | 52 | 0 | 100.0% | +0.788 | +0.781 | +0.738 | −0.795 | +1.575 | +0.88 |
| 2013 | 52 | 0 | 100.0% | −1.004 | −1.011 | −1.055 | +0.997 | −2.008 | −0.91 |
| 2014 | 52 | 5 | 32.7% | −0.467 | −0.483 | −0.582 | −1.265 | +0.782 | −0.70 |
| 2015 | 53 | 0 | 0.0% | +0.014 | +0.007 | −0.036 | +0.007 | 0.000 | +0.01 |
| 2016 | 52 | 2 | 1.9% | +0.262 | +0.251 | +0.186 | +0.146 | +0.105 | +0.30 |
| 2017 | 52 | 6 | 5.8% | −0.851 | −0.869 | −0.980 | −0.749 | −0.120 | −1.76 |
| 2018 | 52 | 0 | 0.0% | −0.268 | −0.275 | −0.321 | −0.275 | 0.000 | −0.52 |
| 2019 | 52 | 5 | 92.3% | +0.480 | +0.464 | +0.393 | −0.669 | +1.133 | +1.06 |
| 2020 | 53 | 4 | 84.9% | −1.132 | −1.145 | −1.200 | +0.143 | −1.289 | −1.33 |
| 2021 | 52 | 3 | 71.2% | −0.381 | −0.393 | −0.443 | +0.189 | −0.581 | −0.40 |
| 2022 | 51 | 1 | 3.9% | −1.724 | −1.734 | −1.779 | −1.408 | −0.326 | −1.58 |

The flattener dominated in 2010–2013 and 2019–2021. The steepener dominated in 2022, when H1 was long ZT in 49 of 51 scored weeks. H1 lost money before costs in each window, and the direction changes were too sparse to establish a reliable timing benefit.

## Development secondary family

All six cells use the same 447 weekly observations, including any warm-up flats. Each p is one-sided for positive desk-net mean. Holm covers the six registered secondaries. The deflated Sharpe probability uses the dispersion of the seven registered strategies' unannualized development Sharpes. The benchmark and cost stress are diagnostics. H1's deflated probabilities were 0.270 in development and 0.033 in validation, using the same development-only dispersion.

| Development rule | Flat weeks | Reversals | Gross bp/week | Desk net bp/week | Stress bp/week | NW t | Raw p | Holm p | Deflated probability |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Month-end decisions | 2 | 10 | −0.102 | −0.111 | −0.169 | −0.35 | 0.638 | 1.000 | 0.199 |
| Sign vs prior expanding mean | 1 | 19 | −0.021 | −0.032 | −0.102 | −0.10 | 0.539 | 1.000 | 0.272 |
| Sign of 12 month-end observations | 51 | 1 | +0.171 | +0.165 | +0.124 | +0.56 | 0.287 | 1.000 | 0.511 |
| Weekly 5s30s sign | 0 | 0 | +0.062 | +0.057 | +0.032 | +0.22 | 0.414 | 1.000 | 0.382 |
| GSW one-month funding | 0 | 26 | +0.211 | +0.198 | +0.120 | +0.62 | 0.267 | 1.000 | 0.537 |
| Carry over prior expanding SD | 2 | 17 | +0.024 | −0.058 | −0.578 | −0.19 | 0.577 | 1.000 | 0.243 |

| Development desk net | Best week, bp (mean without) | Worst week, bp (mean without) | Leave-one-out NW t |
| --- | --- | --- | ---: |
| Month-end decisions | 2011-08-05 +25.45 (−0.168) | 2013-06-14 −29.94 (−0.044) | −0.57 to −0.15 |
| Sign vs prior expanding mean | 2013-06-14 +29.85 (−0.099) | 2011-06-24 −21.72 (+0.016) | −0.31 to +0.05 |
| Sign of 12 month-end observations | 2011-08-05 +25.45 (+0.108) | 2013-06-14 −29.94 (+0.232) | +0.38 to +0.83 |
| Weekly 5s30s sign | 2010-09-10 +16.17 (+0.021) | 2011-09-16 −22.46 (+0.107) | +0.08 to +0.42 |
| GSW one-month funding | 2011-08-05 +25.45 (+0.142) | 2013-06-14 −29.94 (+0.266) | +0.46 to +0.87 |
| Carry over prior expanding SD | 2011-08-05 +25.36 (−0.115) | 2013-06-14 −30.03 (+0.009) | −0.41 to +0.03 |

GSW funding had the highest development t in the family at 0.62. The 5s30s strategy held a steepener in every week, so its return comes from that exposure. The 12-month average reversed once. All six adjusted p-values were 1.000.

## Registered decisions

| Criterion | Outcome | Evidence |
| --- | --- | --- |
| Reject if development mean net ≤ 0 or NW t < 1.5 | **Triggered** | −0.035 bp/week, t −0.11. Both conditions failed the gate. |
| Reject if validation mean net ≤ 0 | **Triggered** | −0.699 bp/week. |
| Holdout only after both gates pass. Reject at mean net ≤ 0. A positive mean with t ≥ 1.0 validates, otherwise watch. | **Ineligible** | Both earlier gates triggered. |

## Implementation and verification

- **Signal and clock.** I evaluated the registered one-month yield-over-funding and roll-down formula on the latest usable GSW Svensson row at 1.9 and 7.0 years, and at 4.2 and 17 years for 5s30s. The row's `available_at` had to be at or before 15:00 New York. EFFR became usable at 09:00 on the next New York Fed business day. The calendar accounts for Reserve Bank Fridays before a fixed-date Saturday holiday. Positive long-end-minus-short-end carry held the flattener, which is long ZN and short ZT on equal DV01. Zero or negative carry held the steepener. [GSW data report](../../../data_reports/gsw_curve.md) · [Federal Reserve nominal curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm) · [FRED EFFR](https://fred.stlouisfed.org/series/EFFR)
- **Marks and rolls.** Each 15:00 mark uses the last completed same-session one-minute bar, ordinarily the close of the bar stamped 14:59. I retained stale same-session marks when an exact mark was unavailable and charged any scheduled order at the resulting mark. The earlier mark can be hours old in an early close or data gap. Positions carry overnight and through exchange breaks. Each leg rolls at the mark of the session before its next front starts. I added the dated-contract segment returns on either side of a roll and applied the registered fixed price-return durations. Weekly P&L is assigned by the starting decision date. [Pre-registration](../README.md) · [CME Treasury futures conventions](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)
- **Costs.** H1 pays one order per leg to establish and liquidate the book at the two sample endpoints. Reversals and rolls each pay two orders per applicable leg. When both events coincide, the simulation books the roll first and charges both. The static benchmark pays rolls only. The scaled cell pays its absolute weekly weight times the registered round trip plus rolls weighted by the incumbent position. Stress is one historical outright tick plus USD 2.50 per contract per round trip, scaled using the fixed-duration DV01 at the mark. The ZT price grid shows the smaller tick starting with the 2019-01-14 trading session, so the stress calculation uses the coarser grid before that date. [CME Treasury futures conventions](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)
- **Weekly inference.** Monthly and weekly decisions use a common weekly P&L clock. The monthly cell changes at month-end even when it lands within a weekly interval. The 12-month average includes the latest month-end value available at the decision. The expanding mean uses strictly earlier weekly decisions. Scaling uses strictly earlier observations and their sample standard deviation. Warm-up weeks stay flat until the rule is defined. I used the registered Bartlett Newey–West lag rule, with lags 5 and 4 in the full development and validation windows respectively. Sharpe annualization uses 52 weeks. The deflated probability is a multiple-testing diagnostic based on weekly moments. Newey–West is the serial-dependence-adjusted inference for the gates and the paired benchmark comparison.
- **Causality and reconciliation.** At 656 weekly and 59 additional development month-end cutoffs I perturbed every unavailable GSW and EFFR row, recomputed features, and compared the decision history through that cutoff. I also perturbed all four futures price fields and replayed their projection into the mark tables with each cutoff's unavailable suffix. The mark selector uses only timestamps and contract keys, so the projection implements the same suffix perturbation without copying nearly six billion bar-cutoff pairs. Carried weights and dated positions at the cutoffs were identical. The repository's `assert_causal` also checked nine feature-panel truncations and corruptions. Synthetic checks cover release equality, missing published curve coverage, the minute deadline, and a roll coincident with a reversal. A separate replay matched every scored H1 week's direction, gross, desk net and stress P&L, and the static desk net. A separate HAC regression and Holm implementation matched the reported inference.

The listed conventions resolve mark, warm-up, and cost details left open in the registration. Strategy definitions, windows and gates follow the registration. The seven trial records are in `trial_log` in [results.json](results.json) for the owner's central ledger.

## Data and execution limits

- Of 3,238 session labels, one was the single Sunday print on 2018-08-05 at 17:59 New York. I excluded that label from the trading calendar. The four roots lack a joined volume front on the extract's first Monday, 2010-06-07. The first scored decision on 2010-06-11 has both marks. Five ZN closes fall off its outright grid in the raw extract. All decision and roll marks pass the grid check.
- Of 656 weekly marks, 25 were stale in ZT and 23 in ZN. Both legs' longest gap was 360 minutes on 2020-02-28, despite ZN trading later in the session. One H1 reversal, on 2019-11-29, used early-close marks on both legs. Eight ZT and six ZN roll dates used a stale mark on at least one contract. Results on those dates represent marked P&L with modeled costs. Actual orders would require a clock during the trading session and evidence of fills.
- The roll audit holds the extract's realized front labels fixed. It proves invariance to future **prices** under that schedule. On 2022-11-28 the incoming ZN and ZF contracts had yet to lead cumulative session volume at the assumed roll mark. A live implementation would need a roll schedule known in advance. [CME delivery process](https://www.cmegroup.com/trading/interest-rates/files/us-treasury-futures-delivery-process.pdf)
- The GSW observations used for weekly decisions were 14–15 calendar days old. EFFR observations were 1–2 days old. The available extract ends with GSW observation date 2022-12-16 and EFFR observation date 2022-12-30. Publication lags guard routine availability. Revised curve data can still differ from what a trader saw on the day. Some GSW 10-year changes are missing at holidays or near the late-2022 extract boundary. [Federal Reserve release and revision notes](https://www.federalreserve.gov/data/nominal-yield-curve.htm)
- Fixed maturities and durations approximate the contract's cheapest-to-deliver exposure. EFFR and the GSW zero curve proxy financing and roll-down. Contract-specific repo, delivery options, and changing DV01 could affect both the carry sign and the book's realized exposure. [GSW data report](../../../data_reports/gsw_curve.md) · [CME Treasury futures conversion factors](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html)

## Comparison with Koijen et al.

Koijen, Moskowitz, Pedersen and Vrugt report an annual Sharpe of 0.68 for US Treasury carry across maturities and 0.31 for US maturity timing versus the expanding mean. Their cross-country 10y–2y slope carry reports a Sharpe of 1.03. The US maturity results use duration-scaled cash portfolios across six maturities over 1971–2012. CARRY-1 uses one US slope, actual dated futures returns, a weekly clock, fixed duration proxies, EFFR financing, and desk costs. The paired comparison here measures the incremental value of switching direction. Long stretches in one position and weak paired inference are consistent with the paper's finding that most of its US maturity carry performance came from the static maturity ranking. [Koijen et al., 2018](https://doi.org/10.1016/j.jfineco.2017.11.002) · [Manuscript, Tables 2, 5 and 6](https://research-api.cbs.dk/ws/files/57294842/lasse_heje_pedersen_et_al_carry_acceptedmanuscript.pdf)

## Round 2

I would first pre-register a calendar known in advance for holiday marks and contract rolls. With dated deliverable baskets, conversion factors and point-in-time repo, I would test a single CTD-based carry definition on the same 2s10s pair, with matched DV01 and paired net P&L versus the static steepener as the main timing statistic. That would test whether carry measured on the actual contracts adds value. The existing secondary results give little reason to tune the threshold or rebalance frequency. No round-two variants were scored.

## In plain language

The rule looks at how much each side of the Treasury curve would earn over a month if yields stayed where they were. It holds the side with better carry and switches only when that advantage changes sign. The shifts in actual yields were large enough to leave the rule losing money in both samples. It did better than a permanent steepener in the first sample and worse in the second. That record fails the agreed test for trying it on the untouched years.

## Reproduction

With `USTALPHA_DATA_DIR` pointing to the bounded CARRY-1 extract, run from the repository root.

```bash
uv run --locked python research/signals/CARRY-1/codex/study.py
```
