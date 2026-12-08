# L0 batch 24 (Claude agent M): frozen long-basis rules on the recent window 2023-2024

- Run id `claude-r3-20261208`.
- Window: `recent` 2023-01-01..2024-12-31, each rule simulated once.
- Cost `desk-v1`, four orders at USD 3k DV01. Parameters never printed.
- Script sha256 `4ed861d4…3485`. It imports the batch 19c and batch 19 main screens unchanged.
- Trial rows use sample `validation` with the note "recent 2023-2024", because the repository validator does not accept `recent`.

## Verdict

| test | R1 LBASIS-2/H1/irr20 | R2 LBASIS-1/H1/uncond10 |
|---|---|---|
| Net > 0 and floored t >= 1.0 | -0.0033 bp/day, t -0.01: **fail** | +0.810 bp/day, t 0.19: **fail** |
| Net > 0 in 2023 and in 2024 | 2023 -1.60, 2024 0.0 (no trades): **fail** | 2023 +134.2, 2024 +271.6: pass |
| Net without the best 5 days > 0 | -0.297 bp/day: **fail** | -5.72 bp/day: **fail** |
| Gross >= 3x round trip | -0.242 vs 0.078 (-3.1x): **fail** | 0.253 vs 0.075 (3.37x): pass |
| Cost stress (desk-v1 doubled, SOFR + 10 bp) | -0.0048 bp/day: **fail** | +0.088 bp/day: pass |

Both rules fail. Each is closed until the sealed 2025+ years.

Full figures:

| | R1 | R2 |
|---|---|---|
| Trades | 5 | 2,281 |
| Gross per trade (bp) | -0.242 | +0.253 |
| Net per trade (bp) | -0.320 | +0.178 |
| USD/day net | -10 | +2,430 |
| USD/day gross | -7 | +3,454 |
| Floored SE (bp/day) | 0.277 (iid) | 4.37 (iid; NW10 1.41, NW21 1.12) |
| Daily SD (bp) | 6.1 | 97.7 |
| Net hit rate | 0% | 61% |

R2 with the R1 marking fix (diagnostic only): +0.833 bp/day, t 0.20, without the best 5 days -5.55. Same pass/fail.

## Last date read

| source | last date |
|---|---|
| Basis table | 2024-12-31 |
| FedInvest | 2024-12-31 |
| Futures marks | 2024-12-31 |
| SOFR | 2024-12-30 |
| EOM-1 replay | 2024-12-31 |

Nothing dated 2025 or later was read.

## Rulings (R40-R45, written before any 2023-2024 return)

- **R40. Rules unchanged.**
  - R1 is batch 19c with its R30-R38: the 20 bp filter on the 13:00 decision row, and the early-close marking fix on the daily series.
  - R2 is batch 19 B1 H1 with R1-R19. No filter. Its daily series is over all sessions, as batch 19 registered it; the marking-fix series is a diagnostic.
  - Both: CF hedge, 10 sessions, FND-2 rule, SOFR financing, desk-v1 four orders, 18b spike rule.
- **R41.** Sessions are FedInvest dates 2023-01-03..2024-12-31, flat to flat. A trade whose exit is after the window is not entered.
- **R42. Holidays.** The skill's `bond_holidays` for 2023-2025 plus Columbus and Veterans Days, minus any day with FedInvest prices.
- **R43. Early closes.**
  - The 2023-2024 dates in `cashrv.windows.EARLY_CLOSES`.
  - Plus any FedInvest session with no 15:30 front futures mark in any root. From data availability this adds 2023-04-07 and 2024-03-29 (Good Fridays).
- **R44. Tests.** As specified, with the floored SE = max(iid, NW10, NW21).
- **R45. Diagnostics.** By root and year; carry vs net-basis split (R19); financing effect (R36); EOM-1 proxy (R37/R37a).

## Calendar

- 501 sessions, 487 full.
- Holidays in the window: the 21 weekdays with no FedInvest prices. Columbus Day 2023 and 2024 and Veterans Day 2024 are closed. Veterans Day observed on 2023-11-10 has prices, so it stays a session.
- **Listed early closes look right:**
  - 2023-04-06, 05-26, 07-03, 11-24, 12-22, 12-29.
  - 2024-03-28, 05-24, 07-03, 11-29, 12-24, 12-31.
  - Three of them have no 15:30 futures mark at all: 2023-11-24, 2024-11-29, 2024-12-24.
- **Missing from the list:**
  - Good Friday 2023-04-07 and Good Friday 2024-03-29. The bond market was open, but futures had no 15:30 mark. Added by R43.
  - The same holds for 2021-04-02, which batch 19c treated as a full session (daily-series effect only).

## Round trips per trade (stated before returns)

| | ZT | ZF | ZN | TN | ZB | UB |
|---|---|---|---|---|---|---|
| bp per trade | 0.070 | 0.068 | 0.084 | 0.068 | 0.076 | 0.084 |

## Slates

**R1.** 5 intents, 5 trades: ZN 3, TN 2. All entered in 2023 Q1. None in 2024.

**R2.** 2,977 intents, 2,281 trades.
- By root: ZT 378, ZF 380, ZN 381, TN 379, ZB 380, UB 383.
- Skipped: 544 by the FND rule, 72 early closes, 27 failed fills, 53 with no in-window exit.
- No forced exits in either rule.

## By root and year (R2; net bp per trade)

| root | 2023 | 2024 | all | net sum (bp) |
|---|---|---|---|---|
| ZT | +0.34 | +0.89 | +0.61 | +229.4 |
| ZF | +0.20 | +0.16 | +0.18 | +69.4 |
| ZN | +0.12 | +0.13 | +0.12 | +46.1 |
| TN | +0.08 | +0.05 | +0.06 | +24.0 |
| UB | +0.06 | +0.08 | +0.07 | +25.8 |
| ZB | +0.07 | -0.01 | +0.03 | +11.2 |

By entry year: 2023 +0.144 (1,184 trades), 2024 +0.215 (1,097 trades).

**R1 by root:** ZN -0.14 (3 trades), TN -0.58 (2 trades).

## Carry vs net-basis change (bp per trade)

| rule | carry | net-basis change | gross |
|---|---|---|---|
| R2 | -0.585 | +0.838 | +0.253 |
| R1 | +0.11 | -0.35 | -0.24 |

**R2 carry by root:** ZT -2.32, UB -0.40, ZF -0.37, TN -0.19, ZN -0.19, ZB -0.06.

**R2 net-basis change by root:** ZT +2.99, ZF +0.62, UB +0.55, ZN +0.39, TN +0.32, ZB +0.16.

In 2023-2024 the CTD's implied repo sat far below SOFR, so long basis paid carry. The net basis then moved in the position's favour by more than the carry.

**R2 by decision spread (net bp per trade):**

| spread bucket | trades | net bp per trade |
|---|---|---|
| < -20 bp | 1,980 | +0.20 |
| -20 to 0 bp | 254 | +0.11 |
| 0 to 20 bp | 42 | -0.21 |
| >= 20 bp | 5 | -0.32 |

This is the opposite ordering to the 2018-2020 pattern that motivated LBASIS-2.

## Financing effect (realized nightly SOFR vs decision SOFR held flat)

**R2.** About 0 overall (-0.00002 bp per trade; realized SOFR +0.1 bp vs the decision SOFR).

| quarter | extra financing cost (bp/trade) | SOFR change over hold |
|---|---|---|
| 2023 Q1 | 0.045 | +6 bp (hikes) |
| 2023 Q2 | 0.026 | +3 bp (hikes) |
| 2023 Q3 | 0.026 | +3 bp (hikes) |
| 2023 Q4 | 0.002 | 0 |
| 2024 Q1 | -0.003 | 0 |
| 2024 Q2 | -0.001 | 0 |
| 2024 Q3 | -0.050 | -6 bp (cuts: a gain) |
| 2024 Q4 | -0.071 | -8 bp (cuts: a gain) |

**R1.** 0.039 bp per trade of extra financing cost (+5.8 bp SOFR change).

## Correlation with EOM-1 (combo1 replay proxy)

- R1: 0.000 (23 EOM-1 days with a value).
- R2: -0.008 (24 days).
- R1 vs R2 daily net: 0.62.

## Figures

1. Cumulative daily net of R1 and R2.
2. Net sum by root and year, one panel per rule.

## Doubts

- **R1 could barely be tested.** The +20 bp filter fired five times in two years. Its failure says little about the carry idea in this regime, except that the 2018-2020 ordering by spread (high spread, high net) did not hold in 2023-2024.
- **R2 fails on daily noise, not on per-trade economics.**
  - Five days in 2023 carry 829, 811, 585, 579 and 437 bp: 2023-12-14, 03-24, 03-16, 04-10, 03-20, inside the March 2023 bank stress and around the December FOMC.
  - Per trade, R2 is positive in both years and in 11 of 12 root-years.
  - The daily SD of 98 bp is likely driven by the cash close being marked earlier than the 15:30 futures mark on big-move days; this is a hypothesis, not shown.
  - 2023-04-10 follows the 2023-04-07 Good Friday, where the futures leg was carried forward (R2 has no marking fix).
  - Under the registered statistics R2 fails. A per-trade or clock-matched test would be a new rule, not a re-reading of this one.
- **R2's edge is concentrated in ZT.** ZT is 56% of net (+229 of +406 bp), and in 2024 alone ZT nets +0.89 bp per trade.
- **The recent window was opened after the rules were frozen.** No rule was changed. The only 2023-2024 statistic seen before the run was the ZT 2023 median spread named in the batch file.
