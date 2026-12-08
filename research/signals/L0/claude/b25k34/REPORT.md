# L0 batch 25, cards K3 VMDUR-1 and K4 WKD-2 (Claude)

- **Run id:** `claude-r0-20261208`, 2026-12-08.
- **Pre-registration:** `research/signals/L0/batch_2026-12-08_b25_new.md`. Sleeve gates are from batch 16.
- **Engine:** the shared harness `ustalpha.screen`, with `desk-v1` costs at USD 3k DV01 per unit.
- **Files:** code `screen_b25k34.py`, tests `test_screen_b25k34.py`, numbers in `results.json`, 441 rows in `trials.jsonl` (samples development, validation and recent; no nulls). Figures: `fig1_vmdur_cumulative.png` and `fig2_wkd2_nights.png`.
- **Units:** yield bp per USD 3k DV01 unit. USD/day is at one unit.
- **What was read:** each window once, through one `run_card` call per variant. Nothing dated 2025 or later.

## Rulings

These were written in the code docstring before any return was computed. Before that, only the ZN and ZF marked-session calendars (dates only) had been read.

**General**

- **R1:** Everything runs through the harness:
  - 15:00 New York marks; a decision trades at the first mark strictly after it is known.
  - Rolls at 15:00 the session before the switch.
  - `desk-v1` per order.
  - Newey-West lag 10 on daily net; Sharpe on 252 sessions.
  - Each window is simulated flat to flat.
- **R2:** Each window is read once. Diagnostics reuse the same simulations.

**K3 VMDUR-1**

- **R3 (volatility measure):** dy is the harness daily yield change of the traded root. RV is the mean of dy squared over the last 20 marked sessions, with at least 15 valid values.
- **R4 (weekly rebalance):** The decision is taken on the first marked session of each ISO week, so no calendar foresight is needed. It trades at the next session's 15:00 mark, usually Tuesday.
- **R5 (scaling and position):**
  - c_t = 1 / mean(1/RV) over the 156 weekly decisions ending at t (about three years).
  - Managed leg = c_t/RV_t. The constant long is the trailing average of that same expression, which is exactly 1 unit.
  - H1 position = c_t/RV_t − 1.
  - The 3-year window is strict. There is no trade before 156 defined RVs exist, and no expanding-window fallback.
- **R6:** No cap on size. I report the largest position, the largest order and the share of orders above USD 10k DV01.
- **R7:** The managed leg and the constant leg are each also simulated alone through the harness.
- **R8 (verdicts):**
  - L0 uses the harness development gates.
  - Book admission needs all of these:
    - the harness development + validation admission;
    - on recent: net > 0, net without the five best days > 0, and no year above 60%;
    - EOM-1 correlation below 0.3 on all three windows pooled.
  - H1 (ZN) decides. S1 (ZF) gets Holm over {H1, S1}.

**K4 WKD-2**

- **R9 (calendar):**
  - The calendar is the ZN marked sessions.
  - Market holidays: US federal holidays, Good Friday, Hurricane Sandy (2012-10-29 and 10-30) and 2018-12-05 (national day of mourning).
  - A weekday with a ZN mark counts as open even if it is a federal holiday. This covers Columbus Day, Veterans Day, 2021-06-18 and 2021-12-31.
- **R10 (event nights):**
  - An event is the night after a marked session s when the days before the next marked session s' include a weekend or a market holiday.
  - An unmarked weekday that is not a holiday (an early close or a vendor gap) is held through, but never creates an event by itself. Only 2020-06-30 is affected.
  - The control is a Tuesday whose next marked session is Wednesday.
- **R11 (hold):**
  - Hold +1 ZN from the mark of s to the mark of s'.
  - Back-to-back events, such as a holiday followed by a weekend, are held as one trade with one round trip.
  - An event whose exit falls outside its window is dropped. This affects the last session of 2018, of 2022, and 2024-12-31, whose exit would fall in sealed 2025.
- **R12 (the card's test):** The test pools validation and recent (2019-2024). It passes only if all four hold:
  - (a) mean daily net > 0 and NW t ≥ 1.0;
  - (b) mean net > 0 in 2019-2022 and in 2023-2024;
  - (c) mean daily net without the five best days > 0;
  - (d) gross per trade ≥ 3 × round trip.

  Development is reported only.
- **R13 (control comparison):** The control is a separate harness run, `WKD-2/C1/tuewed`. Event minus control is a Welch t on per-night gross.
- **R14 (book admission):** R12 must pass, plus batch-16 data checks: development as development, the pooled test as validation, and EOM-1 correlation below 0.3.

**Factual note after the run (no rule changed).** I expected K3's first trade around February 2013, assuming data from January 2010. In fact the harness ZN panel starts 2010-06-08, so the first weekly decision is 2013-06-24 and the first held session is 2013-06-26.

## K3 VMDUR-1: fail L0, not a book candidate

| | dev 2013-18 H1 ZN | val H1 | recent H1 | dev S1 ZF | val S1 | recent S1 |
|---|---|---|---|---|---|---|
| trades (sign runs) | 38 | 18 | 8 | 38 | 21 | 6 |
| net bp/trade | −4.96 | +1.67 | −13.85 | −6.63 | +3.33 | −13.06 |
| mean daily net bp | −0.088 | +0.030 | −0.222 | −0.118 | +0.070 | −0.157 |
| NW t net | −2.02 | 0.22 | −0.93 | −2.44 | 0.43 | −0.52 |
| Sharpe | −0.74 | 0.11 | −0.67 | −0.92 | 0.21 | −0.37 |
| USD/day | −264 | +90 | −666 | −353 | +210 | −471 |
| Holm p (H1, S1) | 0.044 | 1.0 | 0.70 | 0.029 | 1.0 | 0.70 |

The development Holm p is small only because the sign is wrong (the timing loses).

**L0 gates (development), H1:** all five fail.
- t −2.02 against 2.0.
- 2 of 3 sub-periods positive: fail. 2010-12 is flat (no data), 2013-15 is −0.091/day, 2016-18 is −0.161/day.
- 2016-18 positive: fail.
- Gross ≥ 3× round trip: fail (gross is negative).
- MDE 7.67 is not ≤ the mean of −4.96.

S1 fails the same five.

**Book admission (H1):**
- Development net > 0: fail (−0.088).
- Validation net > 0: pass (+0.030).
- Development NW t ≥ 1: fail (−1.98).
- Development without the best 5 days > 0: fail (−0.110).
- Validation without the best 5 days > 0: fail (−0.057).
- Development year share ≤ 40%: fail (undefined, because the total is negative).
- Validation year share ≤ 60%: fail (598%, since 2022 is +180 bp against a total of +30 bp).
- Recent net: fail (−0.222).
- Recent without the best 5 days: fail (−0.367).
- Recent year share: fail (undefined).
- EOM-1 correlation: pass. All windows −0.023 (booked), −0.131 (MTM); per window it is at most 0.03 (MTM, development) and −0.26 (MTM, validation).

S1 is similar.

**Managed leg vs constant leg, gross bp summed by year (ZN).** H1 = managed − constant.

| year | managed +c/RV | constant +1 | H1 net |
|---|---|---|---|
| 2013 (from Jun) | −35.1 | −6.4 | −28.8 |
| 2014 | +114.2 | +98.9 | +14.9 |
| 2015 | −30.8 | +23.2 | −54.3 |
| 2016 | −64.2 | +8.0 | −72.5 |
| 2017 | −3.4 | +16.8 | −20.6 |
| 2018 | −36.0 | −9.1 | −27.3 |
| 2019 | +72.7 | +64.2 | +8.3 |
| 2020 | +17.5 | +130.9 | −114.0 |
| 2021 | −91.8 | −48.2 | −44.0 |
| 2022 | −64.0 | −244.0 | +179.8 |
| 2023 | −16.7 | −24.2 | +7.3 |
| 2024 | −201.3 | −83.6 | −118.1 |

- **Managed leg (gross Sharpe):** −0.10 development, −0.26 validation, −1.16 recent.
- **Constant leg (gross Sharpe):** +0.27, −0.26 and −0.45.
- **ZF** shows the same pattern. Its timing loses in every development year (2013-2018).
- **Reading:** scaling ZN by inverse volatility only helped in 2022, when the strategy was short during the sell-off (volatility was high). In calm years it was long at low volatility and lost when rates rose.
- **Sizes:** the largest H1 position was 3.9 units and the largest weekly order 2.0 units. No order was above 10k DV01. For S1, one order in 210 was above it in validation (3.9 units; the largest position was 6.7 units).

## K4 WKD-2: fails the card's test on 2019-2024, not a book candidate

| | dev 2010-18 (seen, reported only) | val 2019-22 | recent 2023-24 | **test 2019-24 pooled** |
|---|---|---|---|---|
| event nights / trades | 457 / 451 | 211 / 209 | 108 / 105 | 319 / 314 |
| net bp/trade | +0.495 | −0.508 | −1.712 | **−0.911** |
| mean daily net bp | +0.104 | −0.106 | −0.360 | −0.191 |
| NW t net | 2.26 | −1.01 | −2.72 | **−2.28** |
| Sharpe | 0.76 | −0.57 | −1.67 | −0.97 |
| USD/day | +313 | −319 | −1,081 | −573 |
| gross / round trip | 10.1 | −8.3 | −30.5 | −15.8 |

**Card test (R12):**
- (a) net > 0 and t ≥ 1.0: **fail** (−0.191, t −2.28).
- (b) 2019-22 positive: **fail** (−0.106). 2023-24 positive: **fail** (−0.360).
- (c) without the best 5 days > 0: **fail** (−0.259).
- (d) gross ≥ 3× round trip: **fail** (−15.8).

All fail.

**Development (seen, information only).** It matches WKD-1: +0.495 net per trade, t 2.26. The L0 gates pass except the MDE (0.648 > 0.495). The effect sits mostly in 2010-2012 (+1.56/trade). Year share 41% (2011).

**Ordinary-night control (Tuesday to Wednesday), net bp per trade:**

| window | control | events |
|---|---|---|
| development | −0.10 (t −0.41) | +0.50 |
| validation | +0.31 (t 0.79) | −0.51 |
| recent | +1.36 (t 1.81) | −1.71 |
| pooled test | +0.66 (t 1.81) | −0.91 |

**Event minus control, per-night gross (Welch t):**

| window | difference | t |
|---|---|---|
| development | +0.59 | 1.78 |
| validation | −0.81 | −1.36 |
| recent | −3.03 | −2.93 |
| pooled test | −1.55 | −2.96 |

**Event mean gross per night by year (bp):**

| year | event | control |
|---|---|---|
| 2019 | −0.11 | +0.84 |
| 2020 | +1.66 | −0.26 |
| 2021 | +0.09 | −0.65 |
| 2022 | −3.49 | +1.52 |
| 2023 | −1.90 | +3.11 |
| 2024 | −1.35 | −0.31 |

In 2022-2024, holding duration over weekends cost money while yields rose. Only 2020 (the flight to safety) was strongly positive.

**Admission (R14):**
- Card test: fail.
- Development net > 0: pass. Development t ≥ 1: pass. Development without the best 5 days: pass.
- Development year share 41% > 40%: fail.
- Test year share: fail (undefined, because the total is negative).
- EOM-1 correlation: pass. All windows 0.166 (MTM), 0.040 (booked); per window, MTM is 0.16-0.18.

**Night counts:**
- Events per window: 457 development, 211 validation, 108 recent.
- Midweek-holiday-only events: 10, 3, 4.
- Events spanning an unmarked non-holiday weekday: 15, 7, 3. These are mostly the Friday after Thanksgiving and Christmas Eve early closes.

## Doubts

- **K3 dev window.** Development only has 2013-06..2018 because of the strict 3-year window and the June 2010 data start. The flat 2010-12 sub-period fails a gate mechanically. The sign is wrong in both other sub-periods anyway, so the verdict does not depend on it.
- **K3 trade count.** The harness counts sign runs as trades (38 in 5.5 years), so per-trade numbers are lumpy. The daily t is the reliable statistic.
- **K3 constant leg.** It is 1 unit by construction of c. If the card meant the realised trailing average of past positions instead, the result would differ slightly. I did not test that, because it would be another variant.
- **K4 market holidays.** They follow the ZN calendar. Veterans Day and Columbus Day, when cash is closed but futures trade, are not holidays. Including them would add about one or two midweek events a year; with three-year averages of about −1 to −3 bp per event night in the test, that would not flip the verdict.
- **K4 control trades.** The control is not a pre-registered trade. Its +1.36 bp per night in 2023-24 (t 1.81, 78% from 2023) is a by-product, not a finding.
- **Shared exposure.** The sign of both cards in 2022-2024 is driven mostly by the long-duration bear market. Neither card is market-neutral in practice. K3's "beta-neutral" holds only on average over its trailing window, not in any given year.
