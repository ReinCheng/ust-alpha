# CLOCKWF-1R, build A

Run id `claude-r0-20261210`; code `clockwf1r.py` (sha256 `e60c5c37…8c1af9`; rulings in `REPAIR_RULINGS`); trial ids `CLOCKWF-1R/<arm>/A` (52 rows). REPORT written by Claude from the build agent's final message. No cost figure printed or written.

## Step 0 (frozen arm)

Exact: 2013-18 Sharpe 0.5792 (NW t 1.5949, placebo pct 94.5, p95 0.6544); 2019-24 1.0405 (2.7499, 100.0, 0.4387); 2025-26 1.2527 (1.7888).

## Rulings

- R1 holes: the four days are master sessions with no mark on any base, red pack included (settlement returns continuous); events never re-dated (Feb-2020 month-end 02-28; June-2020 month-end and quarter-end 06-30); a timed W2 whose event falls on a hole is invalid (2 events: cb_conf 2020-06-30, auc_7y 2020-02-27); hole days allowed in the placebo pool.
- R2 tenor: the < USD 1bn drop also applies to TIPS and FRNs.
- R3 releases: dates only (ISM 2015-08-03 keeps 10:00); all 56 fix rows verified and matched.

## Events changed

- **Holes:** month_end 2 re-dated, quarter_end 1; added nfp, ism_svc (2014-10-03), cb_conf (2020-06-30), auc_7y (2020-02-27); invalid window-events as in build B's table (identical counts).
- **Tenor:** 19 auctions relabelled, 5 test auctions dropped: auc_2y +10, auc_3y +1, auc_5y +8/-7, auc_7y -11, auc_10y -2, auc_20y -1, auc_tips -1.
- **Releases:** 31 events moved: ism_mfg 9 (Januaries 2018-26); ism_svc 12 (+3 recovered); cb_conf 10 (+2 recovered: 2012-12-27, 2018-12-27; Decembers 2017, 2020-25, 2012-11-01 Sandy).

## Results (desk-v1, USD 3k DV01, daily net book)

| arm | window | Sharpe | NW t | mean bp/session | years > 0 | placebo pct (p95) |
|---|---|---|---|---|---|---|
| frozen | 2013-18 | 0.5792 | 1.59 | 0.0195 | 5/6 | 94.5 (0.65) |
| frozen | 2019-24 | 1.0405 | 2.75 | 0.0927 | 6/6 | 100.0 (0.44) |
| holes | 2013-18 / 2019-24 | 0.5319 / 0.7597 | 1.46 / 2.05 | 0.0178 / 0.0733 | 5 / 6 | - |
| tenor | 2013-18 / 2019-24 | 0.5168 / 0.9470 | 1.40 / 2.46 | 0.0167 / 0.0822 | 5 / 6 | - |
| releases | 2013-18 / 2019-24 | 0.5373 / 1.0720 | 1.50 / 2.85 | 0.0182 / 0.0966 | 5 / 6 | - |
| **full** | 2013-18 | **0.4163** | 1.14 | 0.0134 | 5/6 | 92.0 (0.45) |
| **full** | 2019-24 | **0.8604** | 2.23 | 0.0790 | 6/6 | **99.5** (0.46) |
| full | 2025-26 (record only) | 1.1989 | 1.64 | 0.0321 | 2/2 | - |

Full by year 2019-24: 1.32, 2.55, 0.50, 0.49, 0.55, 0.57. Without month-end (full): 0.25 / 0.98 / 1.15. Held cells per year as in build B.

## Held cells, frozen vs full

20 of 252 (year, clock) slots differ (92.1% agree); the list is identical to build B's. 2025-26: 2 of 42 differ (cb_conf 2025 none; 2026 W1/ZB).

## Decision (build A)

Repaired 2019-24 Sharpe 0.8604 >= 0.70 and placebo pct 99.5 >= 95: FINAL headline unchanged; no status change; 2025-26 1.20 recorded only; BOOK-3 uses the repaired calendars and tenor rule.

## Caveats

Holes are the largest defect (alone 0.76, below the red team's 0.91, because they also change selection). 2013-18 weakens to 0.42 (placebo pct 92.0; no bar). W2 hole-day invalidation is a ruling (a literal reading would keep 2 events valid in W2). The frozen code's pack return after a hole missed the hole-day settlement move; the holes arm fixes this as a side effect. With holes on, the same placebo seed draws different dates. Ruff clean; 7 pytest tests pass.
