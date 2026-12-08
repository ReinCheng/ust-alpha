# K1 DAILYML-1: walk-forward ridge and tree forecast of 5-session ZN returns (batch 25)

**Verdict: reject at L0, all three variants. No book candidate.**

Run id `claude-r0-20261208`. Cost is desk-v1 at USD 3k DV01 per order, through the harness. Each sample was a separate run that read data only up to its own end. Nothing dated 2025 or later was read.

## Rulings (written before any return was computed)

- **R1 Clock.** The decision for session t is taken at 14:30 New York on t. Every input enters only if it was public by then.
  - The 15:00 Treasury mark of t closes after 14:30. So Treasury features use marks up to t-1. Settlements, the STIR strip and option IV are normally those of t-1.
  - The harness executes the row at the 15:00 mark of t. So the trained target (ZN from mark t to mark t+5) is exactly the return that is traded.
  - Checked in the data: every ZN mark closes after 14:30.
- **R2 Target.**
  - The target is the sum of the harness's ZN `long_ret_bp` over the 5 sessions after t. A roll gap counts as 0.
  - A training row is used only if its label was known before the refit's cutoff. This removes the 5 overlapping labels.
- **R3 Walk-forward.**
  - Refit every 21 ZN sessions, starting 2013-01-02.
  - Expanding window from 2010-06-07.
  - Features are standardised on the training rows only.
- **R4 Ridge penalty** (the card does not set one). At each refit, alpha is chosen from 10^0 to 10^5 (11 values). The choice uses 5-fold contiguous cross-validation inside the training window, with 5 rows removed on each side of each test fold. The intercept is not penalised.
- **R5 Tree model.** LightGBM and XGBoost are not in the locked environment. I used scikit-learn's `GradientBoostingRegressor` with the card's settings: depth 3, 200 trees, learning rate 0.05, subsample 0.8. The random seed is fixed at 20261208.
- **R6 S2** is the mean of the two forecasts, in bp.
- **R7 Threshold.**
  - A variant trades only when |forecast| is above the median |forecast| of the latest 252 forecasts, including the current one.
  - At least 21 forecasts are needed first, so every variant is flat for the first 20 sessions of 2013.
  - The literal reading (wait for all 252) would leave 2013 flat; see Doubts.
- **R8 Tranches.** Each session adds a tranche of sign/5 units, held for 5 sessions. The position is the sum of the last five tranches, between -1 and +1 unit.
- **R9 Features.** There are 49; the full definitions are in the code. Two choices go beyond the card:
  - **Slope levels:** no futures yield level exists before 2018. The level is the GSW par slope at the latest GSW date public by the cutoff (ten-weekday lag), plus the futures yield-slope change since that date.
  - **Treasury yield changes:** these use a DV01 taken 11 sessions earlier, so the curve behind it was already public.
- **R10 Missing values.**
  - An as-of value is carried for at most 10 days for daily inputs, 90 days for CFTC (shutdown backlogs) and 31 days for the GSW anchor.
  - A feature is used in a refit only if it is present on at least 90% of the training rows.
  - Training rows with a gap are dropped.
  - A gap at forecast time is set to the training mean.
  - Nothing is ever filled from later data.
- **R11 Windows.**
  - The card's development is the out-of-sample period 2013-01-02 to 2018-12-31.
  - The L0 gates are the harness's. The 2010-12 sub-period is empty, so 2013-15 and 2016-18 must both be positive. The per-trade MDE uses 6.0 years.
  - The harness's full window (2010-06 onward, flat before 2013) is reported beside it.
- **R12 Book admission** uses the batch 16 rule on development 2013-18 plus validation. For recent, the same checks are reported for information only.
- **R13 Calendars** (sessions, FOMC, BLS, auctions, option expiries) are read only up to each sample's end.
- **R14 Multiple testing.** Holm adjustment over H1, S1 and S2. H1 alone decides.

## Features used and dropped

- **Used:** all 49, on 100% of forecast sessions. No forecast-time value had to be filled.
- **Dropped:** the four 60-session Treasury changes, in the first 4 refits only (early 2013). The ZN panel starts on 2010-06-07, so about 71 early sessions have no 60-session history, which is below the 90% coverage rule.
- **Held for the whole period:**
  - ZN option IV and the risk reversal, from 2010-06.
  - TN, which enters the CFTC sum in 2016 when it was listed.

## Out-of-sample IC (Spearman, forecast against the 5-session ZN return)

| year | ridge (H1) | gbm (S1) | avg (S2) |
|---|---|---|---|
| 2013 | -0.04 | 0.02 | 0.02 |
| 2014 | -0.12 | 0.07 | 0.07 |
| 2015 | -0.16 | -0.07 | -0.08 |
| 2016 | -0.27 | -0.01 | -0.02 |
| 2017 | -0.07 | -0.01 | -0.02 |
| 2018 | -0.28 | 0.11 | 0.11 |
| 2019 | 0.02 | 0.03 | 0.03 |
| 2020 | -0.08 | -0.04 | -0.05 |
| 2021 | -0.05 | 0.03 | 0.04 |
| 2022 | -0.12 | -0.12 | -0.14 |
| 2023 | -0.15 | 0.03 | 0.02 |
| 2024 | 0.12 | 0.10 | 0.11 |
| pooled dev / val / recent | -0.07 / +0.12 / -0.01 | 0.04 / -0.01 / 0.06 | 0.04 / 0.00 / 0.06 |

## Results per variant (bp per USD 3k DV01 unit)

| | window | trades | net bp/trade | NW t | Sharpe | USD/day |
|---|---|---|---|---|---|---|
| H1 ridge | dev 2013-18 | 23 | -0.26 | -0.06 | -0.03 | -12 |
| | val 2019-22 | 26 | +7.33 | 1.40 | 0.70 | +573 |
| | recent 2023-24 | 35 | +0.72 | 0.24 | 0.18 | +151 |
| S1 gbm | dev | 102 | -0.00 | -0.00 | -0.00 | -1 |
| | val | 68 | -0.24 | -0.15 | -0.07 | -50 |
| | recent | 33 | +2.30 | 1.00 | 0.64 | +456 |
| S2 avg | dev | 91 | +0.41 | 0.39 | 0.15 | +74 |
| | val | 56 | -0.62 | -0.30 | -0.14 | -104 |
| | recent | 33 | +2.47 | 1.03 | 0.67 | +490 |

**L0 gates on development 2013-18:**

| gate | H1 ridge | S1 gbm | S2 avg |
|---|---|---|---|
| net NW t >= 2 | fail (-0.06) | fail (-0.00) | fail (0.39) |
| sign right in 2 of 3 sub-periods | fail | fail (2013-15 negative) | pass (both positive) |
| 2016-18 positive | fail | pass | pass |
| gross >= 3x round trip | fail (-17x) | pass (3.5x) | pass (38x) |
| per-trade MDE <= dev mean per trade | fail (7.2 vs -0.26) | fail (2.3 vs -0.00) | fail (2.7 vs 0.41) |

The harness's full-window view (2010-06 to 2018) fails every variant the same way.

**Book admission (development 2013-18 plus validation):**

| check | H1 ridge | S1 gbm | S2 avg |
|---|---|---|---|
| dev mean > 0 | fail | fail | pass |
| val mean > 0 | pass | fail | fail |
| dev NW t >= 1 | fail | fail | fail (0.39) |
| dev mean without best 5 days > 0 | fail | fail | fail |
| val mean without best 5 days > 0 | pass | fail | fail |
| dev year share <= 40% | fail | fail | fail (93%) |
| val year share <= 60% | fail (60.5%) | fail | fail |
| EOM-1 correlation < 0.3 | pass (0.16) | pass (0.09) | pass (0.15) |

No variant is a book candidate.

**Recent checks (information only):**

| check | H1 ridge | S1 gbm | S2 avg |
|---|---|---|---|
| mean > 0 | pass | pass | pass |
| without best 5 days > 0 | fail | fail | pass (barely) |
| no year above 60% of net | fail (2024 = 355%) | fail (2024 = 92%) | fail (2024 = 105%) |
| EOM-1 correlation < 0.3 | pass | pass | pass |

**Holm (development):** raw two-sided p is 0.95 (H1), 1.00 (S1) and 0.70 (S2). All are 1.0 after adjustment.

**Correlation of daily net between variants:** ridge-gbm 0.20, ridge-avg 0.34, gbm-avg 0.96.

## Feature importances

- **Ridge.** Cross-validation chose alpha = 10^5, the top of the grid, at every development refit; the lowest value across all refits was 3.2k. The coefficients are tiny: at most about 0.07 bp per standard deviation over all refits. So the ridge forecast is essentially the training-mean 5-session return, and H1 is in effect a long-ZN drift bet. In development all 23 of its trades were long.
  - Largest coefficients: CL 20-session return (-), option-expiry flag (+), 2s10s level (+), payrolls/CPI flag (-), sessions to month-end (-).
- **Gradient boosting** (mean importance, 2013-24): 2s10s level, 5s30s level, leveraged-fund CFTC z, 6J 20-session return, 5s30s 20-session change, 6E and CL 20-session returns, ZT 60-session change, ZN risk reversal, STIR 3-month 20-session change.
  - Most of these are slow-moving levels. That suggests it is fitting regimes, not a repeatable edge.

## Turnover

| | dev | val | recent |
|---|---|---|---|
| H1 units/year | 4.9 | 12.0 | 25.5 |
| S1 units/year | 16.7 | 25.1 | 26.2 |
| S2 units/year | 15.9 | 22.7 | 25.8 |
| H1 share of sessions with a position | 39% | 77% | 70% |
| S1 / S2 share of sessions with a position | 68-81% | | |

Costs are small against gross. The failure is the gross itself.

## Correlation with EOM-1

Daily correlation, the higher of the mark-to-market and booked measures, per window:

| | dev | val | recent | pooled dev+val |
|---|---|---|---|---|
| H1 | 0.24 | 0.11 | 0.11 | 0.16 |
| S1 | 0.03 | 0.13 | 0.06 | 0.09 |
| S2 | 0.11 | 0.18 | 0.07 | 0.15 |

All are below 0.3.

## Causality checks

- **Synthetic test:** corrupting or dropping every market row published after a cutoff never changes an earlier feature row (three cutoffs).
- **Real-data test:** the same check on the real development inputs, at cutoffs in 2013 and 2016.
- **Walk-forward test:** corrupting later features, and labels not yet known, never changes an earlier forecast (ridge and gbm).
- **Reproducibility across runs:** the development, validation and recent runs give identical forecasts on shared dates. The only exception is the last two weeks of a window (at most 0.37 bp), because calendar flags are read only up to the window's end.

## Doubts

- **Ridge alpha at the grid edge.** A wider grid would only push the forecast closer to the training mean. The conclusion (no linear signal) would not change.
- **H1 validation profit is not forecast skill.** Its +7.3 bp/trade comes mostly from being long through 2020. Its pooled validation IC of +0.12 sits beside negative or near-zero IC in every single year. That points to forecast level shifts between years, so the pooled number should not be read as skill.
- **Recent is positive for S1 and S2 (t about 1.0)** but nearly all of it is 2024, and it was read once. It does not offset failed development and validation.
- **R7 threshold.** The literal 252-forecast warm-up would make 2013 flat. I did not run that variant.
- **Slope levels** rely on the latest GSW file vintage, which can revise history.
- **The 14:30 clock** makes Treasury features one session old. This is a conservative choice; a same-mark execution would need a sub-minute feature clock.
- **Other inputs:** the option IV panel predates the F1 fix (ATM 30-day IV should be unaffected). CFTC weights use a fixed DV01 per contract. The tree model was run with one seed only.
- **Trade counts are small** (23 to 102 per window). The harness counts a trade as a run of same-sign positions, so trades are long.
