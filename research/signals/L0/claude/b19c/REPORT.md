# L0 batch 19c (Claude): LBASIS-2 H1, long basis when implied repo − SOFR >= +20 bp

- Run id `claude-r2-20261208`; candidate `LBASIS-2/H1/irr20`.
- Cost `desk-v1`, four orders at USD 3k DV01. Parameters never printed.
- Script sha256 `346892a6…2c04`. It imports the batch 19 main screen unchanged (sha256 `29acb414…aa4`).
- The rule is results-informed. Validation, read once, is the test. Development is in-sample and reported only.

## Verdict

**Validation 2021-2022: fails all five tests. LBASIS-2 is rejected.** The long-basis line is closed until the sealed 2023+ data is due.

| test | validation | pass | development (in-sample) |
|---|---|---|---|
| Net > 0 and floored t >= 1.0 | -0.331 bp/day, t -0.08 | no | +0.532 bp/day, t 1.80 |
| Net > 0 in each year | 2021: 0.0 (no trades); 2022: -161.7 bp | no | 2018 +23.1, 2019 +119.5, 2020 +246.5 |
| Net without the best 5 days > 0 | -5.66 bp/day | no | +0.120 bp/day |
| Gross >= 3x round trip | -0.255 vs 0.0745 bp/trade (-3.4x) | no | 0.847 vs 0.0748 (11.3x) |
| Cost stress (desk-v1 doubled, SOFR + 10 bp) | -0.495 bp/day | no | +0.422 bp/day |

Validation detail:
- Floored SE 3.94 = iid (NW10 1.21, NW21 0.87). Daily SD 87 bp.
- USD/day net -994, gross -769.
- Net per trade -0.329. Hit rate 37%.

Development detail:
- 504 trades, 732 full sessions.
- Net per trade +0.772. USD/day net +1,595.
- March-April 2020 alone: +230.8 bp. t without March-April 2020: 2.26.

## Last date read

| window | basis table | FedInvest | futures marks | SOFR |
|---|---|---|---|---|
| Development | 2020-12-31 | 2020-12-31 | 2020-12-31 | 2020-12-30 |
| Validation | 2022-12-30 | 2022-12-30 | 2022-12-30 | 2022-12-29 |

EOM-1 replay: read to 2022-12-30. Nothing dated 2023 or later was read.

## Rulings added (R30-R38 written before any validation return; R37a after the first run, diagnostic only)

- **R30.** Batch 19 main-screen code and its rulings R1-R19, unchanged (CF hedge, 10-session hold, FND-2 rule, SOFR financing, desk-v1).
- **R31. Filter.** Take an H1 intent only if the decision row's `ctd_irr_minus_sofr_bp` >= 20.
  - That spread uses the latest SOFR published by the row's 13:00 availability.
  - The run asserts `sofr_available_at` <= 13:00 New York.
  - A missing spread means no trade.
- **R32.** Each window is simulated flat to flat on its own sessions. A trade whose exit falls after the window's end is not entered.
- **R33. Validation calendar.**
  - Holidays: the skill's `bond_holidays` for 2021-2023 plus Columbus and Veterans Days, minus any day with FedInvest prices.
  - Early closes: the SIFMA 2 p.m. list (2021-04-01, 05-28, 07-02, 11-26, 12-23, 12-31; 2022-04-14, 05-27, 07-01, 11-25, 12-23, 12-30).
- **R34. Marking fix (daily series only).** Early-close P&L moves to the next full session. One row per full session. A trailing early close must carry zero (asserted).
- **R35. The five tests.** As specified. "Each year" means the daily net sum per calendar year must be > 0.
- **R36. Hiking effect.** Realized nightly SOFR financing minus financing at the decision SOFR held flat over the same nights, on the entry dirty price, in bp per unit DV01.
- **R37. EOM-1 proxy.** The combo1 replay of EOM-1 desk-net daily, zero on missing days, moved to full sessions.
- **R37a.** The proxy's value on the trailing early close 2022-12-30 is dropped.
- **R38.** No nulls in results; finite trial rows only.

## Calendar checks (validation)

- **Early closes with no 15:30 futures mark:** 2021-11-26 and 2022-11-25. They are handled by R34.
- **Full session with no mark in any root:** 2021-04-02. The futures leg is carried forward that day.
- **Development equivalents:**
  - Six early closes with no mark.
  - Two full sessions with no mark: 2020-02-27 and 2020-06-30.

## Round trips per trade (stated before returns)

| | ZT | ZF | ZN | TN | ZB | UB |
|---|---|---|---|---|---|---|
| bp per trade (both windows) | 0.070 | 0.068 | 0.084 | 0.068 | 0.076 | 0.084 |

## Slate

**Validation.**
- 563 intents at >= 20 bp, 491 trades.
- By root: ZT 90, ZF 100, ZN 130, TN 62, ZB 99, UB 10.
- Skipped: 51 by the FND rule, 8 early closes, 10 failed fills, 3 with no in-window exit.
- No forced exits.
- All 491 trades are in 2022. The spread never reached +20 bp in 2021.

**Development.**
- 615 intents, 504 trades.
- By root: ZT 66, ZF 133, ZN 128, TN 73, ZB 46, UB 58.

## By root and year (validation, all 2022; bp per trade)

| root | trades | gross | net | net sum |
|---|---|---|---|---|
| ZT | 90 | -0.90 | -0.97 | -87.5 |
| ZF | 100 | -0.17 | -0.24 | -24.1 |
| ZN | 130 | -0.14 | -0.22 | -29.1 |
| TN | 62 | -0.18 | -0.25 | -15.4 |
| ZB | 99 | +0.01 | -0.06 | -6.2 |
| UB | 10 | +0.15 | +0.06 | +0.6 |

**By decision spread (net bp per trade):** 20-30 bp -0.21 (118 trades), 30-50 bp -0.29 (206), >= 50 bp -0.46 (167). In development the same buckets rose to +2.97.

**Development, in-sample.**
- Net per trade by root: ZT 2.66, ZF 0.66, ZN 0.46, TN 0.43, ZB 0.40, UB 0.31.
- Net per trade by year: 2018 +0.12 (285 trades), 2019 +0.78 (160), 2020 +3.93 (59, mostly March-April).

## Carry vs net-basis change (bp per trade)

| window | carry | net-basis change | gross |
|---|---|---|---|
| Validation | +0.48 | -0.74 | -0.25 |
| Development | +0.33 | +0.52 | +0.85 |

**Validation by root (carry / net-basis change):**
- ZT +0.98 / -1.88
- ZF +0.44 / -0.62
- ZN +0.43 / -0.57
- ZB +0.34 / -0.32
- TN +0.23 / -0.41
- UB +0.10 / +0.05

The carry was there, as the entry spread promised. The net basis moved against the long-basis position by more than the carry in every root but UB.

## The 2022 hiking effect

- Realized SOFR over the hold averaged 21 bp above the decision SOFR. That cost 0.18 bp per trade of extra financing.
- By quarter (extra cost per trade, SOFR change): 2022Q1 0.07 (+8 bp), Q2 0.19 (+22 bp), Q3 0.24 (+29 bp), Q4 0.11 (+16 bp).
- By root, ZT is largest at 0.42 bp per trade.
- Development averaged 0.03 bp per trade (+4 bp).

So the flat-SOFR implied repo overstated the carry in 2022. But the effect explains only about 0.18 of the 0.33 bp net loss per trade. Without it, gross would still be about -0.07 bp per trade.

## Correlation with EOM-1

Validation daily net vs the EOM-1 proxy: 0.001 (23 EOM-1 days with a value).

## Figures

1. Cumulative daily net per window, development and validation side by side.
2. Validation net sum by root and year.

## Doubts

- **The 2021 test is structural.** The 20 bp filter never fires in 2021: implied repo sat at or below SOFR all year. The rule could only be tested on 2022, a single hiking year.
- **Validation was read twice with a fixed rule.** The first run stopped in the EOM-1 proxy after the tests were saved. R37a changed only that diagnostic, and the rerun reproduced every test number exactly. No rule was changed after seeing validation.
- **Daily statistics are dominated by single days.**
  - 2022 has very large single days: 06-13 +1,064, 09-26 +545, 06-16 +452 bp, and reversals around them.
  - These are probably the FedInvest close being marked earlier than the 15:30 futures mark on big-move days (CPI week, the September gilt crisis); that is a guess, not shown.
  - They make the daily t meaningless. Per-trade and summed results fail on their own.
- **Development "passes" are not evidence.** In-sample, development passes every test, with 2020 carrying 60% of its net. The validation reversal is what a results-informed carry filter tends to produce.
