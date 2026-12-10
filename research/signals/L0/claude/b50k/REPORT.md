# L0 batch 50 screen K: TVRP-1 (Treasury variance risk premium, weekly ZN)

Independent build K (run id `claude-r0-20261210`) of card TVRP-1 in
`research/signals/L0/batch_2026-12-10_b50_advisers2.md`, from the card text and the batch 31 common
rules only (build L was not read). Code: `run_b50k.py`; tests: `test_run_b50k.py`. P&L in yield bp
per USD 3k DV01 unit; costs desk-v1 per unit of position change (`ustalpha.eval.desk_cost`,
parameters never shown). Options are inputs only: no option position is taken.

## Rulings (written before any result was computed)

- **R1** calendar: master sessions are the sessions with a ZN 15:00 New York mark (harness marks.treasury_marks, the CLOCKWF-1 calendar); 'previous 252 sessions' and 'next 22 sessions' count master sessions. A week is an ISO week (Monday-Sunday); the week's last session is its last master session (exchange calendar, known in advance).
- **R2** implied vol: the target_days = 30 rows of features/v1/zn_option_iv/constant_maturity. Their atm_iv_ann is already the 30-calendar-day constant-maturity ATM price IV: total variance (days x IV^2, ACT/365) interpolated linearly in time between the nearest listed expiries bracketing 30 days (near <= 30 <= far; ustalpha.factors.option_iv.constant_maturity_iv); no further interpolation. IV_t = the IV of the latest valuation with available_at at or before 15:00 New York of session t (in practice the previous trade date's 15:00 valuation, published 12:00-13:00 New York the next day). Missing if that IV is missing or the valuation's trade date is more than 7 calendar days before t. The stale and zero-OI flags are not used.
- **R3** realised variance: ZN front = the contract of the session's harness 15:00 mark (instrument_id), 1-minute bars from norm/v1/ohlcv-1m. Price at grid time T = close of the last bar (labelled by start) starting before T and at or after T - 30m, same session date; T = 08:20, 08:25, ..., 15:00 New York (80 log returns; the 15:00 price is the mark). RV_t = sum of squared finite returns x 80 / n, n >= 60, else missing.
- **R4** HAR: RV_d = RV_t, RV_w = mean RV over t-4..t (>= 4 finite), RV_m = mean RV over t-21..t (>= 17 finite); target = mean RV over t+1..t+22 (>= 18 finite). OLS with an intercept. The fit used in calendar year Y uses every row from 2010-06-07 whose 22nd forward session is dated before Y (its target is fully realised by the end of Y-1); the 2012 fit is the card's first fit (2010-06..2011-12). Forecast = 252 x the fitted mean daily RV (annual variance); a non-positive forecast is kept and counted.
- **R5** VRP_t = IV_t^2 - HAR forecast_t (annual decimal variance). The 08:20-15:00 RV omits overnight variance and IV is ACT/365: both level gaps are absorbed by the rolling z.
- **R6** normaliser warm-up: a 2012 z needs 252 earlier VRP values, but the card's first fit covers 2012 onward only. VRP for 2011 sessions is computed with a January 2011 fit on 2010-06-07..2010-12 rows (all earlier data, causal) and used only as z history; no position before 2012. Sensitivity H1from2013 (not in Holm): z only from card-fit VRP, so trading starts in 2013.
- **R7** z_t = (VRP_t - mean) / sd (ddof 1) over the finite VRP of the previous 252 master sessions (strictly before t), at least 200 finite; else missing.
- **R8** timing: decisions at the 15:00 mark of the week's last session, executed at that mark (card: 'each Friday at 15:00'), held to the next decision mark. Same-mark execution assumes the signal is computed at the mark; the only input from the final minutes is the last 5-minute squared return (sign-free, one of 80 in one day's RV). Sensitivity H1lag (not in Holm): the same decisions executed at the next master session's mark. A decision session with z missing places no order (position unchanged); flat before the first z.
- **R9** arms: H1 ZN units = clip(z, -2, 2) / 2 (unit = USD 3k DV01), weekly; S1 units = sign(z) if |z| > 1 else 0, weekly; S2 ZF +u and ZB -u with u as H1 (z > 0: steepener, DV01-neutral), weekly; S3 the H1 rule at every master session's mark.
- **R10** simulation: the harness engine conventions (ustalpha.screen.engine), re-implemented so that the post-pass read can run: P&L of a session = units held after the previous mark x long_ret_bp (RISK-1 GSW DV01, yield bp per USD 3k DV01; a roll-gap NaN counts 0); cost = desk-v1 order cost per unit (DeskCost.order_cost_bp at USD 3k) x |change in units| (cost per unit of position change); at a roll the whole position is exited and re-entered (cost x (|u_prev| + |u_new|)). Each leg trades at its own mark of the decision session (its next own mark if missing). Each window is simulated flat to flat (the target in force is entered at the window's first mark; everything is closed at its last). The sealed run asserts equality with engine.simulate on validation and recent.
- **R11** stress: desk-v1 replaced by one tick plus USD 1.25 per contract per order side, per unit: (tick + 1.25 / point value) x 100 / DV01 of the order's session (ZN 1/64, ZF 1/128, ZB 1/32 point).
- **R12** statistics: weeks = ISO weeks with a session in the window; per-week numbers = window total / weeks; per unit turnover = window total / traded units (non-roll |change|, legs summed); gross/RT = total gross / total non-roll desk-v1 cost (gross per unit round trip over the unit round trip); mean |position| = mean over window sessions of |units held| (S2: the ZF leg). Floored daily t = mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) of the daily net (all window sessions, flat days 0).
- **R13** L0 gates on development 2012-2018: floored t >= 2; net > 0 in at least 2 of the 3 sub-periods 2012, 2013-15, 2016-18 (batch 31 boundaries, first cut by the card's start); gross/RT >= 3; validation MDE = 2 x sd(development weekly net) / sqrt(validation weeks) <= development mean weekly net; at least 100 active weeks (a position held).
- **R14** admission (batch 16) on development and validation: net > 0 in both; development floored t >= 1; daily mean without the five best days > 0 in both; largest calendar-year share of net <= 40% (development) and <= 60% (validation); daily correlation with the library EOM-1 H1 proxy (ustalpha.screen.reference.eom1_mtm) < 0.3 on pooled development and validation days. Plus recent net > 0 (batch 31).
- **R15** CLOCKWF-1: the frozen machine (sha256 checked), full book, test years 2019-2024; correlation with the arm's daily net from one continuous 2012-2024 simulation on the CLOCKWF-1 calendar days of 2019-2024 (no position = 0). A pass needs < 0.3.
- **R16** card pass = H1 passes L0, admission, recent net > 0 and CLOCKWF-1 correlation < 0.3. Holm within the card across H1, S1, S2, S3 per window (two-sided normal p of the floored t); a secondary never passes the card; sensitivities are outside Holm.
- **R17** IC: Pearson (and Spearman) correlation, per window, of z on decision sessions with the next holding period's ZN return (sum of long_ret_bp from the decision mark to the next week's decision mark, bp per unit); decisions dated in the window.
- **R18** seal: every reader filters by partition year and by date <= 2024-12-31 before use (IV rows also by available_at; the GSW curve is cut before any DV01); the latest date loaded is recorded and must be before 2025-01-01. --post-pass-read is refused unless results.json records an H1 pass; it loads to 2026-11-30 and reports 2025-01-01..2026-11-30.

## Results

Computed after the rulings above. Units: yield bp per USD 3k DV01 unit; positions are fractional
units; "wk" = per ISO week of the window (total / weeks); "unit TO" = per unit of position traded
(rolls excluded); gross/RT = gross over the non-roll desk-v1 cost (gross per unit round trip over
the unit round trip); floored t on the daily net. Holm: two-sided, across H1, S1, S2, S3 per
window. Sensitivities (R6, R8) are outside Holm and cannot pass the card.

Code sha256 `8ddd3efb088a6eaa...`; latest date loaded 2024-12-31; simulator equals `ustalpha.screen.engine` on validation and recent (max |daily net difference| 0.0).

| arm | window | weeks (active) | mean abs pos | gross bp/wk | net bp/wk | gross bp/unit TO | net bp/unit TO | floored t | gross/RT | net stress bp/wk | Holm p |
|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | development | 366 (365) | 0.38 | -0.08 | -0.09 | -0.32 | -0.35 | -0.34 | -11.7 | -0.14 | +1.000 |
| H1 | validation | 209 (209) | 0.41 | +0.27 | +0.26 | +1.05 | +1.02 | +0.43 | +38.7 | +0.20 | +1.000 |
| H1 | recent | 105 (105) | 0.39 | +1.27 | +1.26 | +4.24 | +4.21 | +1.82 | +156.0 | +1.18 | +0.277 |
| S1 | development | 366 (119) | 0.32 | -0.32 | -0.33 | -1.19 | -1.22 | -1.09 | -43.9 | -0.39 | +1.000 |
| S1 | validation | 209 (70) | 0.34 | +0.25 | +0.24 | +0.98 | +0.95 | +0.37 | +36.1 | +0.19 | +1.000 |
| S1 | recent | 105 (31) | 0.29 | +1.08 | +1.07 | +3.23 | +3.20 | +1.30 | +118.9 | +0.98 | +0.578 |
| S2 | development | 366 (365) | 0.38 | +0.05 | +0.04 | +0.10 | +0.08 | +0.30 | +6.0 | -0.06 | +1.000 |
| S2 | validation | 209 (209) | 0.41 | +0.16 | +0.15 | +0.31 | +0.28 | +0.45 | +17.7 | +0.04 | +1.000 |
| S2 | recent | 105 (105) | 0.39 | +0.10 | +0.09 | +0.17 | +0.15 | +0.26 | +10.1 | -0.06 | +0.793 |
| S3 | development | 366 (366) | 0.40 | -0.17 | -0.18 | -0.26 | -0.29 | -0.67 | -9.6 | -0.32 | +1.000 |
| S3 | validation | 209 (209) | 0.41 | -0.03 | -0.05 | -0.05 | -0.08 | -0.08 | -2.0 | -0.18 | +1.000 |
| S3 | recent | 105 (105) | 0.39 | +0.94 | +0.92 | +1.29 | +1.26 | +1.15 | +47.3 | +0.73 | +0.578 |
| H1lag (sens.) | development | 366 (365) | 0.38 | -0.01 | -0.02 | -0.06 | -0.09 | -0.09 | -2.2 | -0.08 | - |
| H1lag (sens.) | validation | 209 (209) | 0.41 | -0.01 | -0.02 | -0.05 | -0.08 | -0.03 | -1.7 | -0.08 | - |
| H1lag (sens.) | recent | 105 (105) | 0.39 | +1.11 | +1.10 | +3.62 | +3.59 | +1.61 | +133.4 | +1.01 | - |
| H1from2013 (sens.) | development | 366 (313) | 0.31 | -0.05 | -0.06 | -0.22 | -0.25 | -0.24 | -8.1 | -0.11 | - |
| H1from2013 (sens.) | validation | 209 (209) | 0.41 | +0.27 | +0.26 | +1.05 | +1.02 | +0.43 | +38.7 | +0.20 | - |
| H1from2013 (sens.) | recent | 105 (105) | 0.39 | +1.27 | +1.26 | +4.24 | +4.21 | +1.82 | +156.0 | +1.18 | - |

| arm | dev sub-period net (2012 / 2013-15 / 2016-18) | L0 gates failed | val MDE bp/wk | batch 16 checks failed | recent net > 0 | corr EOM-1 (dev+val) | corr CLOCKWF-1 2019-24 | all gates |
|---|---|---|---|---|---|---|---|---|
| H1 | -16.8 / -0.8 / -14.4 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean | +0.68 | dev_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.14 | +0.09 | fail |
| S1 | -8.0 / -59.5 / -53.7 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean | +0.84 | dev_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.13 | +0.12 | fail |
| S2 | +3.6 / +15.5 / -4.0 | t_ge_2, val_mde_le_dev_mean | +0.37 | dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40 | True | +0.14 | +0.18 | fail |
| S3 | -8.1 / -39.6 / -19.8 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean | +0.72 | dev_net_gt_0, val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.16 | +0.12 | fail |
| H1lag | -5.1 / -4.6 / +1.1 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean | +0.67 | dev_net_gt_0, val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.13 | +0.05 | fail |
| H1from2013 | +0.0 / -6.5 / -14.4 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean | +0.62 | dev_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.17 | +0.09 | fail |

| window | decisions | IC Pearson | IC t | IC Spearman |
|---|---|---|---|---|
| development | 363 | -0.003 | -0.05 | +0.031 |
| validation | 208 | +0.059 | +0.84 | +0.036 |
| recent | 103 | +0.133 | +1.35 | +0.162 |

HAR rows by fit year: 2011: 105, 2012: 356, 2013: 605, 2014: 855, 2015: 1104, 2016: 1354, 2017: 1605, 2018: 1855, 2019: 2104, 2020: 2354, 2021: 2602, 2022: 2853, 2023: 3103, 2024: 3352 ; non-positive forecasts: 0.
- development: 1748 sessions, IV missing 51, RV missing 0, z missing 51, mean z -0.13, share |z| > 1 0.32.
- validation: 999 sessions, IV missing 22, RV missing 0, z missing 22, mean z +0.62, share |z| > 1 0.33.
- recent: 499 sessions, IV missing 12, RV missing 0, z missing 12, mean z -0.38, share |z| > 1 0.29.

H1 net by year (bp): 2012: -16.8, 2013: +3.4, 2014: -33.7, 2015: +29.5, 2016: -31.6, 2017: -8.4, 2018: +25.6, 2019: +34.6, 2020: +58.5, 2021: +42.8, 2022: -81.4, 2023: +106.0, 2024: +26.7

## Verdict

**TVRP-1 fails at L0 (card_pass false; build K).** H1 loses in development (net -0.09 bp per week,
floored t -0.34; negative in 2012 and 2016-18, about flat in 2013-15) and is
gross-negative, so the 3x round-trip gate fails; admission fails on development net, t, the
ex-best-five means and year concentration (2022 alone loses 81 bp in validation). The
IC of z with the next week's ZN return is about zero in development (-0.003, Spearman +0.03),
+0.06 in validation and +0.13 in recent (t 1.35, 103 decisions): the only positive window is the
newest and short. No secondary rescues it: S2 (5s30s steepener) passes the sub-period and gross
gates but its t is 0.30; S1 and S3 lose in development. The validation gain depends on same-mark
execution: H1lag (one session later) is flat in development and validation. Correlations are low
(EOM-1 0.14, CLOCKWF-1 0.09), but the card has no edge to diversify. The post-pass read is not
allowed (the refusal is tested) and was not run.
