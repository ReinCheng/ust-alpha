# CLOCKWF-1R, build B

Run id `claude-r1-20261210`; code `clockwf1r_b.py` (sha256 b43b1e3b…; switches `Repairs`); trial ids `CLOCKWF-1R/<arm>/B` (68 rows; samples development = 2013-18, validation = 2019-24, reused holdout = 2025-26). REPORT written by Claude from the build agent's final message. No cost figure printed or written.

## Step 0 (frozen arm)

Exact: 2013-18 0.5792, 2019-24 1.0405, 2025-26 1.2527; placebo pct 94.5 / 100.0 (p95 0.6544 / 0.4387), frozen placebo re-run with the same seed.

## Rulings not fixed by the card

- Hole days are sessions with `has_mark = False` on every root including the SR3/ED red pack (its settlement return kept so spanning windows sum correctly); Treasury roots have no row, so the next session's return spans the hole.
- Invalid if a hole is the W1/W4 entry or exit mark, the W2 D-1 mark or event day, or the W3 event day; month-end, quarter-end and the 15th computed on sessions including the holes.
- Releases: dates only (ISM 2015-08-03 keeps 10:00). USD 1bn floor applies to all auctions incl. TIPS.

## Defect counts (2010-06..2026-11)

- **Holes:** month_end 2 re-dated (2020-02-26 -> 02-28, 2020-06-29 -> 06-30); quarter_end 1; recovered nfp/ism_svc 2014-10-03, cb_conf 2020-06-30, auc_7y 2020-02-27; invalid events per window: month_end 1/2/-/2, quarter_end 0/1/-/1, fomc_minutes 2/1/0/0, nfp 0/1/1/1, ism_mfg 2/2/0/1, ism_svc 2/1/1/1, cb_conf 0/1/1/2, auc_2y/5y 0/0/0/1, auc_7y 0/1/1/1, auc_10y 1/0/0/0.
- **Tenor:** auc_2y +10; auc_3y +1; auc_5y +8/-7; auc_7y -11; auc_10y -2; auc_20y -1; auc_tips -1 (test auctions; release minute 11:00 disappears).
- **Releases:** ism_mfg 9 January re-dates (2018-26); ism_svc 9 January re-dates + 3 recovered (2015-04-06, 2018-12-06, 2026-04-06); cb_conf 8 re-dates + 2 recovered (2012-12-27, 2018-12-27).

## Results (desk-v1 + tick-v1; NW t lag 10)

| arm | 2013-18 Sharpe | 2019-24 Sharpe |
|---|---|---|
| frozen | 0.5792 | 1.0405 |
| holes only | 0.5319 | 0.7597 |
| tenor only | 0.5168 | 0.9470 |
| releases only | 0.5373 | 1.0720 |
| **full** | **0.4163** | **0.8604** |

| full, window | Sharpe | NW t | mean bp/session | years > 0 | sessions | placebo pct (p95) |
|---|---|---|---|---|---|---|
| 2013-18 | 0.4163 | 1.14 | 0.01339 | 5/6 | 1500 | 92.0 (0.4506) |
| 2019-24 | 0.8604 | 2.23 | 0.07897 | 6/6 | 1501 | 99.5 (0.4563) |
| 2025-26 (record only) | 1.1989 | 1.64 | 0.03209 | 2/2 | 475 | - |

Full by year 2019-24: 1.32, 2.55, 0.50, 0.49, 0.55, 0.57; 2025 1.47, 2026 0.90 (frozen 1.59, 0.79). Held cells per year 2013-24, full: 9, 6, 14, 12, 11, 11, 13, 12, 13, 11, 13, 11 (frozen 9, 6, 14, 11, 11, 13, 13, 13, 13, 11, 15, 12).

## Held cells, frozen vs full

20 of 252 (year, clock) slots differ (92.1% agree): 2016 auc_5y -/W1 ZT-ZF; 2017 auc_5y W4 ZT/W3 ZF-ZN; 2018 ism_svc W1 ZT/-; 2018 auc_2y W3 ZN/W4 ZF-ZN; 2018 auc_7y W3 ZT/-; 2019 cb_conf W1 ZT-ZN/W1 ZB; 2019 auc_2y W3 ZN/W4 ZF-ZN; 2020 fomc_minutes W1 ZT-ZN/-; 2020 auc_5y W4 ZT/W4 ZF; 2020 auc_7y W3 ZF/W4 ZT; 2021 auc_5y W4 ZT/W4 ZF; 2023 month_end W1 ZF/W1 ZT; 2023 ism_svc W2 UB/-; 2023 cb_conf W1 ZB/W1 ZN; 2023 auc_5y W4 ZT/-; 2023 auc_7y W4 UB/W4 ZF; 2024 cb_conf W1 ZT-ZN/-; 2024 auc_2y W4 ZF-ZN/-; 2024 auc_3y W2 ZN-ZB/W2 ZT; 2024 auc_5y -/W1 ZT-ZN. 2025-26: 2 of 42 differ (cb_conf). Single arms vs frozen: holes 6, tenor 12, releases 5 slots.

## Decision (build B)

Repaired 2019-24 Sharpe 0.86 (>= 0.70), placebo pct 99.5 (>= 95): FINAL headline not replaced; record 0.86 beside 1.04; no status change; BOOK-3 uses the repaired calendars.

## Caveats

The holes repair matters most: alone it takes 2019-24 to 0.76 (below the red team's 0.91 from dropping seven 2020 events), because it also changes training sets and selection in 2018, 2020 and 2022-24; the releases repair partly offsets it. 2013-18 placebo pct falls to 92.0 (not in the decision rule). Seals: default part read through 2024-12-31; post-pass part (frozen and full only) through 2026-11-27. Ruff clean; 10 pytest tests pass; inherited strict-mypy debt.
