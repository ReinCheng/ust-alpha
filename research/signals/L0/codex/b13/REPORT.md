# Batch 13 Eurodollar trend and one-month momentum

This L0 screen covers June 7, 2010 through December 31, 2018 for GE quarterly settlements. The ZQ fourth-month secondary uses the same bounds. Run `codex-r1-20261207` evaluates both H1s and all eight registered secondaries at `tick-v1`. All P&L is in rate bp per USD 3,000 DV01, positive when a long gains on a rise in the IMM index. [Batch 13](../../batch_2026-12-07_b13_stir.md) · [Research process](../../../PROCESS.md)

## Hypotheses and power

STRD-1 needs the previous trend to persist after one settlement of delay. Near-zero front rates can compress white-pack moves relative to costs, while policy reversals can hurt reds and greens. SIHV-1 needs short-rate rallies to extend beyond month-end and the next settlement. Fast policy reversals and flat forward rates would weaken this effect. The cards draw on evidence from a multi-market trend basket and zero-coupon Treasury yields, with no identified price-insensitive counterparty in GE. [Research context](../../../../lit/gemini_app/stir_rules_2026-12-07.md) · [Trend study](https://arxiv.org/abs/2607.01550) · [Sihvonen’s summary](https://cepr.org/voxeu/columns/yield-curve-momentum-implications-theory-and-practice)

Dispersion and minimum detectable effect (MDE) were recorded in a power-only run before reading the gross or net means. MDE is `2 × sample SD / √N_eff`. Effective counts use Newey–West variance with lag 10 for daily series and lag 1 for months and completed trades, capped at the observation count. The four-year projection uses development cadence and variance, following batch 12 because batch 13 leaves validation duration open. The gate compares projected validation MDE per completed trade with development net bp per trade. The period estimates show power at the eligible day or month horizon, with flats included for strategy P&L. [Batch 12 power convention](../../claude/b12/screen_b12.py) · [Power gate](../../../PROCESS.md#1-before-pre-registration-the-candidate-card-and-the-study-level)

| Card | Window | Sampling unit | Obs. | SD (bp) | Dev. effective N | Dev. MDE (bp) | Proj. effective N | Proj. MDE (bp) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STRD-1 | Full | Red target / day | 2,153 | 3.882 | 1,979.79 | 0.174 | 925.00 | 0.255 |
| STRD-1 | Full | Net / day | 2,153 | 3.885 | 1,985.30 | 0.174 | 927.58 | 0.255 |
| STRD-1 | Full | Net / completed trade | 25 | 43.566 | 25.00 | 17.426 | 11.68 | 25.495 |
| STRD-1 | 2016–18 | Red target / day | 754 | 3.628 | 625.77 | 0.290 | 836.46 | 0.251 |
| STRD-1 | 2016–18 | Net / day | 754 | 3.625 | 680.09 | 0.278 | 909.07 | 0.240 |
| STRD-1 | 2016–18 | Net / completed trade | 9 | 31.969 | 9.00 | 21.313 | 12.03 | 18.434 |
| SIHV-1 | Full | Red target / day | 2,117 | 3.870 | 1,978.79 | 0.174 | 940.47 | 0.252 |
| SIHV-1 | Full | Net / day | 2,117 | 2.624 | 1,973.24 | 0.118 | 937.83 | 0.171 |
| SIHV-1 | Full | Red target / month | 101 | 17.623 | 101.00 | 3.507 | 48.00 | 5.087 |
| SIHV-1 | Full | Net / month | 101 | 12.095 | 101.00 | 2.407 | 48.00 | 3.492 |
| SIHV-1 | Full | Net / completed trade | 54 | 16.591 | 54.00 | 4.515 | 25.66 | 6.550 |
| SIHV-1 | 2016–18 | Red target / day | 754 | 3.628 | 625.77 | 0.290 | 836.46 | 0.251 |
| SIHV-1 | 2016–18 | Net / day | 754 | 2.186 | 574.02 | 0.182 | 767.29 | 0.158 |
| SIHV-1 | 2016–18 | Red target / month | 36 | 19.444 | 32.32 | 6.841 | 43.20 | 5.917 |
| SIHV-1 | 2016–18 | Net / month | 36 | 11.604 | 36.00 | 3.868 | 48.12 | 3.345 |
| SIHV-1 | 2016–18 | Net / completed trade | 15 | 18.345 | 15.00 | 9.473 | 20.05 | 8.194 |

STRD-1 produced 25 sign spells against the card’s expectation of 60–120 trades. The longest held 536 marked intervals. SIHV-1 had 101 eligible months and traded 54. Its unconditional first-to-last-settlement monthly red target SD was 17.62 bp against the 10 bp assumed on the card. In the 2016–18 trend power estimate, nine spells are complete and one additional spell contributes P&L within the window.

## H1 verdicts

**Both H1s stop at L0.** The daily net t and projected validation power gates fail for each. In the 2016–18 cut, STRD-1 remains positive at stress costs. SIHV-1 loses money at stress costs and with one additional settlement of entry delay.

| L0 rule | STRD-1 | SIHV-1 |
| --- | --- | --- |
| Daily net Newey–West t ≥ 2.0 | **Fail** (0.59) | **Fail** (0.55) |
| Positive net in ≥ 2 of 3 sub-periods | **Pass** (2/3) | **Pass** (2/3) |
| Positive net in 2016–18 | **Pass** (+120.00 bp total) | **Pass** (+5.35 bp total) |
| Gross per trade ≥ 3× pack round trip | **Pass** (8.70×) | **Pass** (3.22×) |
| Projected validation MDE ≤ development net per trade | **Fail** (25.49 bp vs 4.42 bp) | **Fail** (6.55 bp vs 1.28 bp) |
| Advance to L1 | **Fail** | **Fail** |

## Gross, net and stress by year and regime

The eligible-period means include flats. One eligible period is a marked trading day for STRD-1 and a calendar month for SIHV-1. All t statistics use the eligible daily sequence and Bartlett Newey–West lag 10. The window cuts retain the strategy’s prior state and book P&L on each mark date, so a trend spell can contribute to more than one row. Counts in a cut include spells with any contributions there. The 2010 sample starts in June and the first eligible SIHV-1 holding month is August.

### STRD-1

| Window | Periods | Trades | Gross / net total (bp) | Gross / net per day (bp) | Gross / net per trade (bp) | Stress per trade (bp) and t | Gross / net t |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full | 2,153 | 25 | 130.50 / 110.40 | 0.061 / 0.051 | 5.22 / 4.42 | 3.75 (0.50) | 0.70 / 0.59 |
| 2010–12 | 648 | 7 | 45.25 / 39.85 | 0.070 / 0.061 | 6.46 / 5.69 | 5.05 (0.29) | 0.38 / 0.33 |
| 2013–15 | 751 | 10 | -42.25 / -49.45 | -0.056 / -0.066 | -4.22 / -4.95 | -5.54 (-0.57) | -0.44 / -0.51 |
| 2016–18 | 754 | 10 | 127.50 / 120.00 | 0.169 / 0.159 | 12.75 / 12.00 | 11.38 (1.08) | 1.22 / 1.14 |
| 2010–15 | 1,399 | 16 | 3.00 / -9.60 | 0.002 / -0.007 | 0.19 / -0.60 | -1.26 (-0.13) | 0.02 / -0.06 |
| 2010 | 143 | 2 | 52.62 / 51.28 | 0.368 / 0.359 | 26.31 / 25.64 | 25.08 (0.77) | 0.81 / 0.79 |
| 2011 | 252 | 6 | -60.88 / -64.33 | -0.242 / -0.255 | -10.15 / -10.72 | -11.20 (-0.72) | -0.66 / -0.69 |
| 2012 | 253 | 1 | 53.50 / 52.90 | 0.211 / 0.209 | 53.50 / 52.90 | 52.40 (1.55) | 1.59 / 1.57 |
| 2013 | 252 | 3 | -10.88 / -12.67 | -0.043 / -0.050 | -3.62 / -4.23 | -4.73 (-0.31) | -0.24 / -0.28 |
| 2014 | 246 | 7 | -91.12 / -95.33 | -0.370 / -0.388 | -13.02 / -13.62 | -14.12 (-2.06) | -1.94 / -2.01 |
| 2015 | 253 | 2 | 59.75 / 58.55 | 0.236 / 0.231 | 29.88 / 29.28 | 28.78 (0.87) | 0.90 / 0.88 |
| 2016 | 252 | 7 | 35.25 / 31.05 | 0.140 / 0.123 | 5.04 / 4.44 | 3.94 (0.37) | 0.48 / 0.42 |
| 2017 | 251 | 3 | 0.50 / -1.30 | 0.002 / -0.005 | 0.17 / -0.43 | -0.93 (-0.06) | 0.01 / -0.03 |
| 2018 | 251 | 2 | 91.75 / 90.25 | 0.366 / 0.360 | 45.88 / 45.12 | 44.50 (1.63) | 1.68 / 1.65 |

### SIHV-1

| Window | Periods | Trades | Gross / net total (bp) | Gross / net per month (bp) | Gross / net per trade (bp) | Stress per trade (bp) and t | Gross / net t |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full | 101 | 54 | 104.25 / 69.00 | 1.032 / 0.683 | 1.93 / 1.28 | 0.73 (0.32) | 0.83 / 0.55 |
| 2010–12 | 29 | 19 | 121.75 / 109.60 | 4.198 / 3.779 | 6.41 / 5.77 | 5.24 (1.22) | 1.49 / 1.34 |
| 2013–15 | 36 | 20 | -32.75 / -45.95 | -0.910 / -1.276 | -1.64 / -2.30 | -2.85 (-0.89) | -0.52 / -0.72 |
| 2016–18 | 36 | 15 | 15.25 / 5.35 | 0.424 / 0.149 | 1.02 / 0.36 | -0.19 (-0.04) | 0.22 / 0.08 |
| 2010–15 | 65 | 39 | 89.00 / 63.65 | 1.369 / 0.979 | 2.28 / 1.63 | 1.09 (0.41) | 0.85 / 0.61 |
| 2010 | 5 | 4 | 31.38 / 28.82 | 6.275 / 5.765 | 7.84 / 7.21 | 6.67 (0.66) | 0.78 / 0.72 |
| 2011 | 12 | 7 | 75.62 / 71.12 | 6.302 / 5.927 | 10.80 / 10.16 | 9.62 (1.03) | 1.15 / 1.09 |
| 2012 | 12 | 8 | 14.75 / 9.65 | 1.229 / 0.804 | 1.84 / 1.21 | 0.67 (0.21) | 0.57 / 0.38 |
| 2013 | 12 | 6 | -20.75 / -24.65 | -1.729 / -2.054 | -3.46 / -4.11 | -4.65 (-1.05) | -0.78 / -0.93 |
| 2014 | 12 | 7 | -24.75 / -29.55 | -2.062 / -2.463 | -3.54 / -4.22 | -4.79 (-1.05) | -0.79 / -0.94 |
| 2015 | 12 | 7 | 12.75 / 8.25 | 1.062 / 0.687 | 1.82 / 1.18 | 0.64 (0.09) | 0.27 / 0.17 |
| 2016 | 12 | 5 | 4.62 / 1.47 | 0.385 / 0.123 | 0.93 / 0.29 | -0.23 (-0.03) | 0.11 / 0.03 |
| 2017 | 12 | 6 | 2.12 / -1.78 | 0.177 / -0.148 | 0.35 / -0.30 | -0.84 (-0.16) | 0.07 / -0.06 |
| 2018 | 12 | 4 | 8.50 / 5.65 | 0.708 / 0.471 | 2.12 / 1.41 | 0.82 (0.08) | 0.20 / 0.13 |

## Long and short contributions

Both sides use the same eligible daily clock for t. SIHV-1 H1 sends only long orders, so its long results are the H1 rows above and its short contribution is zero. The short leg of its symmetric secondary isolates what the negative-month entries added.

| Rule | Window | Side | Trades | Gross / net total (bp) | Gross / net per trade (bp) | Stress per trade (bp) | Net t |
| --- | --- | --- | --- | --- | --- | --- | --- |
| STRD-1 H1 | Full | Long | 13 | 231.25 / 219.70 | 17.79 / 16.90 | 16.16 | 1.42 |
| STRD-1 H1 | Full | Short | 12 | -100.75 / -109.30 | -8.40 / -9.11 | -9.70 | -1.02 |
| STRD-1 H1 | 2010–15 | Long | 8 | 180.25 / 172.60 | 22.53 / 21.58 | 20.78 | 1.28 |
| STRD-1 H1 | 2010–15 | Short | 8 | -177.25 / -182.20 | -22.16 / -22.77 | -23.29 | -2.53 |
| STRD-1 H1 | 2016–18 | Long | 5 | 51.00 / 47.10 | 10.20 / 9.42 | 8.77 | 0.63 |
| STRD-1 H1 | 2016–18 | Short | 5 | 76.50 / 72.90 | 15.30 / 14.58 | 13.98 | 0.95 |
| SIHV-1 symmetric | Full | Long | 54 | 104.25 / 69.00 | 1.93 / 1.28 | 0.73 | 0.55 |
| SIHV-1 symmetric | Full | Short | 47 | -237.12 / -267.58 | -5.05 / -5.69 | -6.23 | -2.07 |
| SIHV-1 symmetric | 2010–15 | Long | 39 | 89.00 / 63.65 | 2.28 / 1.63 | 1.09 | 0.61 |
| SIHV-1 symmetric | 2010–15 | Short | 26 | -218.75 / -235.70 | -8.41 / -9.07 | -9.61 | -2.40 |
| SIHV-1 symmetric | 2016–18 | Long | 15 | 15.25 / 5.35 | 1.02 / 0.36 | -0.19 | 0.08 |
| SIHV-1 symmetric | 2016–18 | Short | 21 | -18.38 / -31.88 | -0.88 / -1.52 | -2.05 | -0.38 |

## Turnover, costs and red-pack contribution

Each GE leg carries 30 contracts at USD 25 per bp. ZQ position 4 uses 72 contracts at nominal USD 41⅔ per bp. Each fill pays half its contract’s definition tick and USD 1.25 per contract. The stress doubles the tick charge with fees held fixed. When an open pack re-forms, only the departing and entering legs trade. Actual paid cost includes those rolls. The registered 3× gate uses the entry-plus-exit pack round trip, 0.60 bp for both red primaries. SIHV-1’s full-sample gross was 3.22× that round trip and 2.96× actual paid costs. [Tick-v1 definition](../../../PROCESS.md#3-costs-which-model-decides-and-its-version) · [Contract-card reconciliation](../../../../data_reports/stir_strip.md#contract-card-reconciliation)

| Card | Window | Held intervals | Contract sides | Roll contract sides | One-way pack equivalents | Paid bp/trade | Gross / round trip and paid |
| --- | --- | --- | --- | --- | --- | --- | --- |
| STRD-1 | Full | 2,152 | 8,040 | 2,040 | 67.0 | 0.804 | 8.70× / 6.49× |
| STRD-1 | 2010–12 | 647 | 2,160 | 600 | 18.0 | 0.771 | 10.77× / 8.38× |
| STRD-1 | 2013–15 | 751 | 2,880 | 720 | 24.0 | 0.720 | -7.04× / -5.87× |
| STRD-1 | 2016–18 | 754 | 3,000 | 720 | 25.0 | 0.750 | 21.25× / 17.00× |
| STRD-1 | 2010–15 | 1,398 | 5,040 | 1,320 | 42.0 | 0.787 | 0.31× / 0.24× |
| SIHV-1 | Full | 1,069 | 14,100 | 1,140 | 117.5 | 0.653 | 3.22× / 2.96× |
| SIHV-1 | 2010–12 | 382 | 4,860 | 300 | 40.5 | 0.639 | 10.68× / 10.02× |
| SIHV-1 | 2013–15 | 393 | 5,280 | 480 | 44.0 | 0.660 | -2.73× / -2.48× |
| SIHV-1 | 2016–18 | 294 | 3,960 | 360 | 33.0 | 0.660 | 1.69× / 1.54× |
| SIHV-1 | 2010–15 | 775 | 10,140 | 780 | 84.5 | 0.650 | 3.80× / 3.51× |

Each H1 earns all its P&L in reds. The tenor comparison below weights each same-rule white, red and green run by the same USD 3,000 DV01. The signed share divides red P&L by the signed three-run sum. The absolute net share divides the absolute red total by the sum of the three absolute net totals.

| Card | Window | Red share of gross | Red share of net | Red share of absolute net |
| --- | --- | --- | --- | --- |
| STRD-1 | Full | 17.6% | 16.0% | 16.0% |
| STRD-1 | 2010–12 | 12.4% | 11.3% | 11.3% |
| STRD-1 | 2013–15 | 58.7% | 53.6% | 22.4% |
| STRD-1 | 2016–18 | 28.4% | 27.8% | 27.8% |
| STRD-1 | 2010–15 | 1.0% | -3.7% | 3.4% |
| SIHV-1 | Full | 27.5% | 25.3% | 25.3% |
| SIHV-1 | 2010–12 | 31.9% | 31.9% | 31.9% |
| SIHV-1 | 2013–15 | 53.4% | 44.5% | 32.6% |
| SIHV-1 | 2016–18 | 25.9% | 16.8% | 12.2% |
| SIHV-1 | 2010–15 | 27.8% | 26.4% | 26.4% |

## Concentration and robustness

Best day and best event are net P&L on one marked day and one sign spell or holding month, respectively. Shares use total net P&L, so a winning observation can account for more than 100% when other observations offset it. The best-1% deletion removes the top rounded-up number of trades and keeps the daily clock.

| Card | Window | Best day (bp) | % of net | Best event (bp) | % of net | Trades removed | Remaining net (bp) | Remaining t |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| STRD-1 | Full | 19.125 | 17.3% | 139.575 | 126.4% | 1 | -29.175 | -0.17 |
| STRD-1 | 2016–18 | 17.500 | 14.6% | 85.175 | 71.0% | 1 | 34.825 | 0.38 |
| SIHV-1 | Full | 19.125 | 27.7% | 50.000 | 72.5% | 1 | 19.000 | 0.16 |
| SIHV-1 | 2016–18 | 9.625 | 179.9% | 50.000 | 934.6% | 1 | -44.650 | -0.75 |

### Leave one year out

Each cell gives remaining net bp followed by daily NW t.

| Year omitted | STRD-1 full | STRD-1 2016–18 | SIHV-1 full | SIHV-1 2016–18 |
| --- | --- | --- | --- | --- |
| 2010 | 59.13 / 0.34 | — | 40.17 / 0.34 | — |
| 2011 | 174.73 / 1.08 | — | -2.13 / -0.02 | — |
| 2012 | 57.50 / 0.31 | — | 59.35 / 0.48 | — |
| 2013 | 123.08 / 0.68 | — | 93.65 / 0.77 | — |
| 2014 | 205.73 / 1.15 | — | 98.55 / 0.82 | — |
| 2015 | 51.85 / 0.30 | — | 60.75 / 0.53 | — |
| 2016 | 79.35 / 0.46 | 88.95 / 1.21 | 67.52 / 0.58 | 3.87 / 0.07 |
| 2017 | 111.70 / 0.62 | 121.30 / 1.32 | 70.77 / 0.58 | 7.12 / 0.12 |
| 2018 | 20.15 / 0.11 | 29.75 / 0.33 | 63.35 / 0.54 | -0.30 / -0.01 |

### Entry timing and curve exposure

Delay moves each entry one marked settlement later with its original exit. The PC1 and PC2 factors use covariance loadings fit on up to 252 prior GE pack observations, with a 60-day minimum. The residual removes current PC1 times a beta fit on prior eligible observations. The before/after means and t use identical dates in the exposure diagnostic.

| Card | Window | Delayed trades | Base net (bp/trade) | Delayed gross / net (bp/trade) | Delayed stress (bp/trade) | Delayed t |
| --- | --- | --- | --- | --- | --- | --- |
| STRD-1 | Full | 25 | 4.416 | 4.885 / 4.087 | 3.422 | 0.55 |
| STRD-1 | 2016–18 | 10 | 12.000 | 12.050 / 11.300 | 10.675 | 1.08 |
| SIHV-1 | Full | 54 | 1.278 | 1.606 / 0.954 | 0.410 | 0.44 |
| SIHV-1 | 2016–18 | 15 | 0.357 | -0.342 / -1.002 | -1.552 | -0.23 |

| Card | Window | Matched days | PC1 beta | PC2 beta | Matched / residual net (bp/day) | Matched / residual t |
| --- | --- | --- | --- | --- | --- | --- |
| STRD-1 | Full | 2,035 | 0.173 | -0.289 | 0.007 / -0.017 | 0.08 / -0.20 |
| STRD-1 | 2016–18 | 754 | -0.052 | -0.668 | 0.159 / 0.169 | 1.14 / 1.07 |
| SIHV-1 | Full | 2,035 | 0.240 | -0.195 | 0.022 / -0.019 | 0.38 / -0.41 |
| SIHV-1 | 2016–18 | 754 | 0.220 | -0.214 | 0.007 / 0.027 | 0.08 / 0.35 |

## Registered secondaries

Each card has four one-sided Holm-adjusted tests based on the daily net t. The 2016–18 calculation repeats that family on the late subsample as a diagnostic. STRD-1 whites clear 5% after Holm in the full sample (13 spells), with 2016–18 net t of 1.06. The registered H1 verdicts follow the red pack.

### STRD-1

| Window | Variant | Trades | Gross / net (bp/trade) | Stress (bp/trade) | Gross / net t | Gross / round trip | Raw p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full | Whites | 13 | 15.97 / 15.07 | 14.34 | 2.43 / 2.28 | 27.61× | 0.011 | 0.045 |
| Full | Greens | 22 | 18.36 / 17.53 | 16.83 | 1.61 / 1.53 | 30.60× | 0.063 | 0.127 |
| Full | Slow reds | 6 | 55.62 / 54.15 | 52.92 | 1.77 / 1.73 | 92.71× | 0.042 | 0.127 |
| Full | Long-only reds | 13 | 17.79 / 16.90 | 16.16 | 1.50 / 1.42 | 29.65× | 0.077 | 0.127 |
| 2016–18 | Whites | 6 | 10.72 / 9.94 | 9.31 | 1.15 / 1.06 | 18.34× | 0.144 | 0.432 |
| 2016–18 | Greens | 5 | 51.38 / 50.48 | 49.73 | 2.036 / 1.999 | 85.62× | 0.023 | 0.091 |
| 2016–18 | Slow reds | 4 | 5.44 / 4.46 | 3.65 | 0.20 / 0.16 | 9.06× | 0.435 | 0.526 |
| 2016–18 | Long-only reds | 5 | 10.20 / 9.42 | 8.77 | 0.69 / 0.63 | 17.00× | 0.263 | 0.526 |

### SIHV-1

| Window | Variant | Trades | Gross / net (bp/trade) | Stress (bp/trade) | Gross / net t | Gross / round trip | Raw p | Holm p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full | Whites | 56 | 0.87 / 0.25 | -0.27 | 0.82 / 0.23 | 1.50× | 0.408 | 1.000 |
| Full | Greens | 55 | 4.11 / 3.45 | 2.90 | 1.34 / 1.12 | 6.86× | 0.131 | 0.523 |
| Full | Symmetric reds | 101 | -1.32 / -1.97 | -2.51 | -0.73 / -1.10 | -2.19× | 0.864 | 1.000 |
| Full | ZQ fourth month | 44 | 0.11 / -0.45 | -0.95 | 0.25 / -0.98 | 0.20× | 0.838 | 1.000 |
| 2016–18 | Whites | 12 | 0.13 / -0.50 | -1.02 | 0.05 / -0.19 | 0.22× | 0.575 | 1.000 |
| 2016–18 | Greens | 14 | 3.00 / 2.32 | 1.76 | 0.56 / 0.44 | 5.00× | 0.332 | 1.000 |
| 2016–18 | Symmetric reds | 36 | -0.09 / -0.74 | -1.28 | -0.03 / -0.25 | -0.14× | 0.597 | 1.000 |
| 2016–18 | ZQ fourth month | 9 | -2.44 / -3.00 | -3.50 | -1.39 / -1.72 | -4.37× | 0.957 | 1.000 |

## Impulse response

These curves show the average signed gross target move relative to the decision mark or exit mark, with pointwise 95% Newey–West bands across events (lag 3). The dotted line marks the next-settlement entry. Events are grouped by decision year, and each panel requires the complete plotted window. The bands are descriptive given small counts and overlapping paths.

![STRD-1 decision and exit impulse responses](impulse_strd.png)

STRD-1’s 2010–15 sample reverses sharply after entry in the decision-centered cohort. The 2016–18 curve recovers later in the hold window. One spell contributed 126.4% of the full-sample net P&L.

![SIHV-1 decision and exit impulse responses](impulse_sihv.png)

SIHV-1’s 2016–18 decision-centered cohort weakens from −2.20 bp at entry to −5.98 bp 20 marked sessions after the decision. That complete-window cohort contains 14 of the 15 late-sample trades.

## Data guards and timing

1. **Unmarked sessions.** GE retained 2,156 of 2,198 source sessions. All 42 unmarked sessions were omitted, so the next mark earns one return across the gap using the prior held contracts. ZQ retained 2,161 of 2,203 source sessions. Its 2014-10-03 vendor gap is absent from the source calendar, in addition to its 42 recorded unmarked sessions. The known-answer holiday test recovers a single +2 bp return across a skipped mark.
2. **The five early re-formations.** The strip keeps 30 marked-front GE expiries and all five dates with an unmarked expiring front (2017-09-18, 2017-12-18, 2018-03-19, 2018-06-18 and 2018-09-17). The red and green packs roll when their marked ranks shift. The move into that settlement uses the old dated contracts and the next move uses the new ones. The white pack closes the expiring front at its expiry mark where provided and uses the preceding weekday for the five dates fixed in the pre-result review. That white-pack exception uses the audited availability calendar.
3. **Membership fixed as of the starting mark.** Each interval looks up both settles by the starting pack’s `contract_key` and uses those same keys for P&L. The guard test makes old and new legs move by different amounts so using ending ranks would change the answer. A marked day with an incomplete required pack or a missing held-contract endpoint halts the screen.
4. **IMM price sign.** A 0.01-point rise earns +1 bp on a long and −1 bp on a short before costs. The tests reconcile both signs and charge only the changed roll legs.
5. **Settlement coverage.** The query uses settlement and receipt fields, positions, dated contract definitions and definition ticks. Preliminary marks remain eligible, and final flags, open interest and cleared volume play no role in the screen. [Independent strip review](../../agy/stirstrip_review/REVIEW.md)

The bounded reader opens 2010–2018 partitions for GE and ZQ and selects quarterly GE and monthly ZQ only. Decisions wait for the latest required `settle_at` in UTC. The tightest separation for either red H1 is 19.27 hours from one decision’s required receipt to the earliest receipt of the next marked pack. GE is missing six additional regular dates from the source calendar, including December 31, 2014. For SIHV-1 the last usable mark supplies that month’s boundary under the marked-session convention. Using the historical marked calendar and pricing fills at official settlements are research assumptions. The strip supplies no settlement-time depth or actual fills. [Strip construction and coverage](../../../../data_reports/stir_strip.md) · [Daily-mark conventions](../../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews)

## Rule implementation and reproducibility

STRD-1 chains equal-weight pack changes, applies the registered EWMAC blends to the cumulative path, and scales by the recursive unbiased 25-session EWMA standard deviation. The first three marks establish the initial changes and standard deviation. A sign decision executes at the next usable settlement, and the final in-sample mark liquidates any open spell. SIHV-1 uses June 2010 as a month-end anchor. It trades after the first full signal month, from the next month’s first to last usable settlement. Its exact integer grid keeps tied months flat. The accounting audit reconciles every variant to separate dated-contract position, fee and tick calculations.

The receipt-time replay perturbed 278,393,392 GE and 3,892,145 ZQ settlements across cutoffs and checked the forecast and side on every already-known decision. The four-year MDE is a projection from development, and newer regimes and the GE-to-SR3 transition fall outside this sample. The weak full-sample inference and the concentration in long spells limit the standalone conclusion.

[Aggregate results](results.json) contain all ten variants by year, sub-period and side, including power, concentration, red shares, exposure, turnover, stress and delay sensitivity. [Trials register](trials.jsonl) contains 2,896 scalar records with top-level gross-edge metrics for each registered variant. It uses the SHA-256 of [study.py](study.py) as the code identifier.

```sh
UV_OFFLINE=1 UV_NO_SYNC=1 uv run --locked python \
  research/signals/L0/codex/b13/study.py /path/to/features/v1/stir_strip
```

## Secondary gross and net by year and sub-period

Each cell gives trades and gross / net bp per trade. The results file gives the matching daily t, stress and turnover for each cut.

### STRD-1

| Window | Whites | Greens | Slow reds | Long-only reds |
| --- | --- | --- | --- | --- |
| 2010–12 | 5 · 15.21 / 14.44 | 4 · 60.97 / 60.03 | 1 · 255.00 / 253.05 | 4 · 37.53 / 36.63 |
| 2013–15 | 4 · 16.80 / 16.01 | 15 · -6.46 / -7.13 | 3 · 19.00 / 18.00 | 5 · 6.03 / 5.22 |
| 2016–18 | 6 · 10.72 / 9.94 | 5 · 51.38 / 50.48 | 4 · 5.44 / 4.46 | 5 · 10.20 / 9.42 |
| 2010–15 | 8 · 17.91 / 17.03 | 18 · 8.17 / 7.40 | 3 · 104.00 / 102.35 | 8 · 22.53 / 21.58 |
| 2010 | 1 · 61.48 / 60.85 | 3 · 0.75 / 0.10 | 1 · 85.12 / 84.38 | 1 · 68.88 / 67.83 |
| 2011 | 2 · 6.92 / 6.38 | 2 · 78.44 / 77.84 | 1 · 116.38 / 115.78 | 3 · 9.25 / 8.60 |
| 2012 | 4 · 0.18 / -0.36 | 1 · 84.75 / 84.15 | 1 · 53.50 / 52.90 | 1 · 53.50 / 52.90 |
| 2013 | 3 · 1.81 / 1.25 | 5 · -9.75 / -10.35 | 3 · -9.79 / -10.39 | 2 · 1.31 / 0.86 |
| 2014 | 1 · 20.69 / 20.22 | 7 · -15.14 / -15.72 | 1 · 20.88 / 20.27 | 4 · -8.78 / -9.34 |
| 2015 | 2 · 20.55 / 20.04 | 5 · 11.57 / 10.97 | 1 · 65.50 / 64.90 | 1 · 62.62 / 61.73 |
| 2016 | 3 · -3.85 / -4.41 | 2 · 77.88 / 77.27 | 2 · 17.50 / 16.90 | 3 · 6.83 / 6.08 |
| 2017 | 3 · 4.99 / 4.43 | 3 · -1.12 / -1.72 | 3 · -9.08 / -9.68 | 1 · -8.38 / -9.27 |
| 2018 | 2 · 30.45 / 29.80 | 2 · 52.25 / 51.50 | 1 · 14.00 / 13.10 | 1 · 38.88 / 38.12 |

### SIHV-1

| Window | Whites | Greens | Symmetric reds | ZQ fourth month |
| --- | --- | --- | --- | --- |
| 2010–12 | 19 · 0.66 / 0.05 | 21 · 11.77 / 11.12 | 29 · 1.35 / 0.70 | 16 · 0.81 / 0.25 |
| 2013–15 | 25 · 1.37 / 0.75 | 20 · -3.14 / -3.80 | 36 · -4.69 / -5.34 | 19 · 0.74 / 0.18 |
| 2016–18 | 12 · 0.13 / -0.50 | 14 · 3.00 / 2.32 | 36 · -0.09 / -0.74 | 9 · -2.44 / -3.00 |
| 2010–15 | 44 · 1.07 / 0.45 | 41 · 4.49 / 3.84 | 65 · -2.00 / -2.65 | 35 · 0.77 / 0.21 |
| 2010 | 4 · 1.60 / 0.99 | 4 · 12.56 / 11.92 | 5 · 7.72 / 7.07 | 3 · 0.33 / -0.23 |
| 2011 | 7 · -0.42 / -1.05 | 8 · 17.66 / 17.00 | 12 · 1.97 / 1.32 | 9 · 1.50 / 0.94 |
| 2012 | 8 · 1.15 / 0.54 | 9 · 6.18 / 5.53 | 12 · -1.92 / -2.57 | 4 · -0.38 / -0.94 |
| 2013 | 8 · 0.12 / -0.50 | 7 · -4.18 / -4.82 | 12 · -5.54 / -6.19 | 7 · 0.64 / 0.08 |
| 2014 | 9 · 0.63 / -0.00 | 7 · -2.62 / -3.31 | 12 · -4.73 / -5.38 | 6 · 0.25 / -0.31 |
| 2015 | 8 · 3.47 / 2.86 | 6 · -2.54 / -3.19 | 12 · -3.81 / -4.46 | 6 · 1.33 / 0.77 |
| 2016 | 4 · -4.36 / -4.95 | 4 · 4.66 / 4.02 | 12 · -2.04 / -2.69 | 5 · -2.30 / -2.86 |
| 2017 | 5 · -0.10 / -0.72 | 6 · 1.98 / 1.30 | 12 · 0.46 / -0.19 | 3 · -3.33 / -3.89 |
| 2018 | 3 · 6.49 / 5.80 | 4 · 2.88 / 2.16 | 12 · 1.32 / 0.67 | 1 · -0.50 / -1.06 |
