# L0 batch 24b (Claude agent M): LBASIS-1 H1 with the weekly-cohort statistic

- Run id `claude-r4-20261208`; candidate `LBASIS-1/H1/uncond10`.
- Cost `desk-v1`, four orders at USD 3k DV01. Parameters never printed.
- Script sha256 `504d0d1d…d81d`. It imports the batch 19 main, 19c and 24 screens unchanged.
- Validation 2021-2022 was read once for this rule and is the test. Development 2018-2020 and recent 2023-2024 were recomputed from the screened trade lists and are reported only.

## Verdict

**Validation fails all four tests. LBASIS-1 H1 is rejected, and the unconditional long basis is closed.**

| test | validation 2021-2022 | pass |
|---|---|---|
| Cohort mean > 0 and cohort t >= 1.0 | -0.126 bp/trade, NW2 SE 0.052, t **-2.41** (85 cohorts) | no |
| Net per trade > 0 in 2021 and in 2022 | 2021 -0.059, 2022 -0.192 | no |
| Gross per trade >= 3x round trip | -0.047 vs 0.075 (-0.63x) | no |
| Cost stress net per trade > 0 | -0.275 | no |

Other validation figures:
- 2,267 trades. Net per trade -0.122 bp (USD -366 per trade). Hit rate 41%. 40% of cohorts positive.
- Daily view with the marking fix (information only): -0.568 bp/day (USD -1,705/day), daily t -0.13, daily SD 96 bp.

## All windows (the same numbers; only validation decides)

| window | trades | cohorts | cohort mean (bp) | cohort t | net/trade by entry year | gross/RT | stress net/trade | tests passed |
|---|---|---|---|---|---|---|---|---|
| Development 2018-2020 | 3,411 | 135 | +0.170 | 1.73 | 2018 -0.082, 2019 +0.222, 2020 +0.326 | 2.99x | -0.006 | 1 of 4 |
| **Validation 2021-2022** | 2,267 | 85 | **-0.126** | **-2.41** | 2021 -0.059, 2022 -0.192 | -0.63x | -0.275 | **0 of 4** |
| Recent 2023-2024 | 2,281 | 89 | +0.161 | 2.53 | 2023 +0.144, 2024 +0.215 | 3.37x | +0.019 | 4 of 4 |
| Pooled 2018-2024 | 7,959 | 309 | +0.086 | 1.70 | (by year as above) | | | |

Pooled net per trade is +0.080 bp.

## By root (cohort mean bp, cohort t)

| root | development | validation | recent | pooled |
|---|---|---|---|---|
| ZT | +0.549 (2.26) | -0.360 (-1.86) | +0.580 (2.81) | +0.307 (2.21) |
| ZF | +0.230 (2.52) | -0.059 (-1.17) | +0.166 (3.34) | +0.132 (2.87) |
| ZN | +0.125 (1.58) | -0.095 (-2.08) | +0.113 (2.77) | +0.061 (1.53) |
| TN | +0.049 (0.69) | -0.130 (-2.08) | +0.043 (1.10) | -0.002 (-0.06) |
| ZB | -0.014 (-0.19) | -0.107 (-3.23) | +0.023 (0.33) | -0.029 (-0.73) |
| UB | +0.038 (0.67) | -0.023 (-0.97) | +0.050 (0.82) | +0.025 (0.79) |

**Validation net per trade by root and year:**

| root | 2021 | 2022 |
|---|---|---|
| ZT | +0.013 | -0.694 |
| ZF | -0.010 | -0.118 |
| ZN | -0.068 | -0.157 |
| TN | -0.156 | -0.059 |
| ZB | -0.084 | -0.123 |
| UB | -0.047 | -0.008 |

## Carry vs net-basis change (bp per trade)

| window | carry | net-basis change | gross |
|---|---|---|---|
| Development | +0.107 | +0.153 | +0.26 (SOFR-era trades only, 3,123) |
| Validation | +0.083 | -0.130 | -0.047 |
| Recent | -0.585 | +0.838 | +0.253 |

The sign of the net-basis change, not the carry, decides each window. In 2021-2022 the net basis moved against long basis by more than the carry earned.

## Round trips per trade (stated before returns, all windows)

| | ZT | ZF | ZN | TN | ZB | UB |
|---|---|---|---|---|---|---|
| bp per trade | 0.070 | 0.068 | 0.084 | 0.068 | 0.076 | 0.084 |

## Slates and calendars

**Validation.**
- 500 sessions, 487 full.
- R43 added one early close: 2021-04-02 (Good Friday, no 15:30 futures mark).
- 2,267 trades: ZT 370, ZF 377, ZN 378, TN 380, ZB 380, UB 382.
- Skipped: 571 by the FND rule, 72 early closes, 17 failed fills, 54 with no in-window exit.

**Development** (as batch 19).
- 750 sessions, 3,411 trades.
- Two full sessions have no 15:30 mark in any root: 2020-02-27 and 2020-06-30. They were kept as full sessions, the calendar this trade list was screened on.

**Recent** (as batch 24).
- 501 sessions, 2,281 trades.
- R43 added 2023-04-07 and 2024-03-29 as early closes.

## Last date read

| window | basis table | FedInvest | futures marks | SOFR |
|---|---|---|---|---|
| Validation | 2022-12-30 | 2022-12-30 | 2022-12-30 | 2022-12-29 |
| Development | 2020-12-31 | 2020-12-31 | 2020-12-31 | 2020-12-30 |
| Recent | 2024-12-31 | 2024-12-31 | 2024-12-31 | 2024-12-30 |

The validation run read nothing dated 2023 or later.

## Rulings (R50-R54, written before any validation return)

- **R50. Rule.** Batch 19 B1 H1 with R1-R19, unchanged.
- **R51. Calendars.**
  - Development keeps its screened calendar.
  - Recent uses batch 24's R42-R43.
  - Validation uses 19c's R33 holidays and the SIFMA early closes, plus R43: a FedInvest session with no 15:30 front mark in any root is an early close.
- **R52. Cohort statistic.**
  - A cohort is the ISO week (year, week) of entry; its value is the mean net bp per trade. Weeks with no trades are skipped.
  - The statistic is the mean over cohorts in time order.
  - SE = Bartlett long-run SD with lag 2, divided by sqrt(number of cohorts).
  - Pooled: the three windows' cohorts in time order. By root: the root's trades only.
- **R53. Tests.**
  - Net per trade by year uses the entry year.
  - Stress net per trade = the trade's summed P&L with desk-v1 doubled and SOFR + 10 bp.
- **R54.** Trial rows use the samples `development`, `validation` and `recent`. Finite values only; no nulls in results.

## Figures

1. Weekly entry cohorts, 2018-2024, with the validation window shaded and a 13-week mean.
2. Net per trade by root and entry year.

## Doubts

- **The trade looks regime-bound, not structural.** It made money in 2019-2020 and 2023-2024 and lost in 2018 and 2021-2022.
  - The losing years include the low-rate, QE-heavy 2021 and the hiking year 2022.
  - The winning years include the 2020 dash for cash and the 2023-2024 basis-trade boom.
  - The pooled t of 1.70 is weaker than any single good window. It is concentrated in ZT and ZF.
- **Recent 2023-2024 passes every test but decides nothing.** It is reported only, and the rule was frozen after seeing 2018-2022 overall. One good window between two bad ones is not evidence of a persistent edge.
- **The cohort statistic works as intended.** Validation's daily SD is 96 bp, yet the cohort SE is 0.05 bp per trade. The validation failure is not a noise artifact: cohort t -2.41, negative in every root.
