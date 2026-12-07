# EMR-1 H1 Blind Replication (`agy_rep`)

- **Run ID**: `agy-rep-20261207`
- **Candidate ID**: `EMR-1/H1`
- **Script SHA-256**: `1e94c19bd66984becc8f566a3eaa6f7cee391e4651d0c156420ba8a3f79bb212`
- **Rule source**: `research/signals/EMR-1/README.md` (including Amendment 1) and `research/signals/PROCESS.md` sections 2b & 3 only.
- **Data source**: `ustalpha.studies.emr1` (extract ending `2023-03-17`; holdout rows physically absent) and `desk_cost.toml` via `ustalpha.eval.desk_cost.load` at USD 3k DV01 per order only.
- **Pooling**: Development (`2010-07..2018-12`) and validation (`2019-01..2023-02`) are reported strictly separately and never pooled.

## Implementation readings and ambiguities checked

1. **ES month return chaining (Definition 5)**: Implemented literally — chain across sessions inside one ES contract and drop only `old_last_close -> new_first_open` on the mid-quarter ES contract switch. For `2021-01`, `E_{2020-12}(16:00)` = `2020-12-31`.
2. **ZF contract roll at entry (Definition 7 & PROCESS 2b)**: Trade contract `k = front(E+1)` from `k`'s mark on `E` to `k`'s mark on `E+1` (no fallback). Across 152 traded months, 26 enter in the new front on `E` (development: 25, validation: 1).
3. **Sessions with degraded flags (Amendment 1 & Definition 10)**: Included whenever required ZF and ES marks exist (non-available dates touched: `2020-02-28`, `2020-07-01`; `quality.csv` touches are listed below and never used to exclude).
4. **NW t lag (Section 3)**: `lag = max(floor(4 * (T/100)^(2/9)), 2)` with Bartlett weights (`lag = 4` for development T=102, `lag = 3` for validation T=50).
5. **10:00 ET split (Section 3)**: Primary uses simple returns (`P_10/P_E - 1` and `P_{E+1}/P_10 - 1` divided by 4.1); the additive decomposition `(P_{E+1} - P_10)/P_E` is reported alongside it.
6. **63-session stock-bond correlation (Section 3)**: Primary uses Pearson correlation of daily ES and ZF price returns at clock `c(m)` over the 63 daily returns ending at `E` (ZF same-contract `front(s)`, ES roll days dropped, `min_periods=20`). Three alternatives (strict 63 sessions, ES roll chained, 62 returns = 63 dates) are reported in the tables below.

## Development window (2010-07 .. 2018-12)

### Primary statistics (H1, ZF at USD 3k DV01 per order)

| Metric | Gross | Desk-v1 Net | Tick-v1 Stress Net |
|---|---:|---:|---:|
| Trades (long / short / excluded) | 102 (29 / 73 / 0) | 102 (29 / 73 / 0) | 102 (29 / 73 / 0) |
| Mean return (bp / trade) | +1.7382 | +1.6986 | +1.5279 |
| Mean USD / trade (USD 3k DV01) | +5,215 | +5,096 | +4,584 |
| Mean USD / year (12 trades/yr) | +62,577 | +61,149 | +55,005 |
| Median (bp / trade) | +1.8233 | +1.7837 | +1.6136 |
| S.d. (bp / trade) | 4.6897 | 4.6897 | 4.6889 |
| Hit rate (> 0) | 60.8% | 60.8% | 60.8% |
| NW t (lag = 4) | +4.416 | +4.315 | +3.886 |
| Annualised Sharpe (sqrt(12)) | +1.284 | +1.255 | +1.129 |

- Best trade: **2010-11** (E = 2010-11-30, side -1): gross +16.218 bp, net +16.178 bp. Mean without best: net **+1.5552 bp** (gross +1.5949 bp).
- Worst trade: **2011-10** (E = 2011-10-31, side -1): gross -8.547 bp, net -8.586 bp. Mean without worst: net **+1.8004 bp** (gross +1.8401 bp).
- Leave-one-year-out NW t range: net **[+3.715 (excl. 2018), +4.537 (excl. 2012)]**; gross [+3.812 (excl. 2018), +4.632 (excl. 2012)].

### Long vs short trades separately (desk-v1 net and gross)

| Side | N | Mean Gross (bp) | Mean Net (bp) | Mean Net (USD) | Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) | NW t (gross) | Ann. Sharpe (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Long (ES fell, s=+1) | 29 | +1.4775 | +1.4378 | +4,313 | +2.3343 | 5.1759 | 55.2% | +1.677 | +1.723 | +0.962 |
| Short (ES rose, s=-1) | 73 | +1.8418 | +1.8022 | +5,407 | +1.5770 | 4.5160 | 63.0% | +4.044 | +4.133 | +1.382 |

### Benchmark (b) constant short and H1 minus (b)

| Series | N | Mean Gross (bp) | Mean Net (bp) | Mean Net (USD) | USD / Year | S.d. (bp) | Hit Rate (net) | NW t (net) | Ann. Sharpe (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Benchmark (b): constant short ZF | 102 | +0.8981 | +0.8584 | +2,575 | +30,904 | 4.9224 | 56.9% | +1.726 | +0.604 |
| H1 minus (b) (costs cancel) | 102 | +0.8401 | +0.8401 | +2,520 | +30,245 | 5.6127 | n/a | +1.465 | +0.519 |

### By calendar year (assigned by E)

| Year | N | Long | Short | Mean Gross (bp) | Mean Net (bp) | Sum Net (bp) | S.d. (bp) | Hit Rate (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010 | 6 | 1 | 5 | +0.998 | +0.958 | +5.75 | 8.567 | 33.3% |
| 2011 | 12 | 6 | 6 | +1.935 | +1.895 | +22.75 | 5.329 | 58.3% |
| 2012 | 12 | 3 | 9 | +0.275 | +0.236 | +2.83 | 2.951 | 50.0% |
| 2013 | 12 | 2 | 10 | +0.758 | +0.718 | +8.61 | 4.919 | 33.3% |
| 2014 | 12 | 3 | 9 | +2.906 | +2.866 | +34.40 | 5.118 | 66.7% |
| 2015 | 12 | 6 | 6 | +1.812 | +1.773 | +21.27 | 5.457 | 66.7% |
| 2016 | 12 | 4 | 8 | +1.708 | +1.668 | +20.02 | 4.219 | 66.7% |
| 2017 | 12 | 0 | 12 | +1.740 | +1.700 | +20.40 | 4.287 | 75.0% |
| 2018 | 12 | 4 | 8 | +3.142 | +3.102 | +37.22 | 2.784 | 83.3% |

### Descriptions (not gates)

#### 10:00 ET split (gross bp on E+1)

| Leg | N | Mean Gross (bp) | Median (bp) | S.d. (bp) | Hit Rate | NW t |
|---|---:|---:|---:|---:|---:|---:|
| Mark on E -> 10:00 open on E+1 | 102 | +1.2810 | +1.1293 | 4.0878 | 63.7% | +2.866 |
| 10:00 open on E+1 -> Mark on E+1 (simple) | 102 | +0.4564 | +0.3115 | 3.1604 | 56.9% | +1.182 |
| 10:00 open on E+1 -> Mark on E+1 (additive, /P_E) | 102 | +0.4572 | +0.3114 | 3.1589 | 56.9% | +1.185 |

- Share of total gross mean realized before 10:00 ET: **73.7%**.

#### Stock-bond correlation split (63 sessions ending at E, causal)

Primary reading: Pearson correlation of daily ES and ZF mark-to-mark price returns at clock `c(m)` over the 63 daily returns ending at `E` (ZF uses `front(s)` same-contract returns; ES roll days dropped; `min_periods=20` so early months with fewer than 63 prior sessions still use all available causal history). Three sensitivity readings are shown beside it.

| Reading / Bucket | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary (ES roll drop, min 20): corr < 0 | 92 | 26 / 66 | +1.5510 | +1.5114 | +1.4979 | 4.5764 | 59.8% | +3.769 |
| Primary (ES roll drop, min 20): corr >= 0 | 10 | 3 / 7 | +3.4604 | +3.4208 | +4.1972 | 5.6030 | 70.0% | +3.474 |
| Alt A (strict 63 sessions): corr < 0 | 90 | 25 / 65 | +1.6188 | +1.5791 | +1.4979 | 4.5125 | 60.0% | +3.896 |
| Alt A (strict 63 sessions): corr >= 0 | 10 | 3 / 7 | +3.4604 | +3.4208 | +4.1972 | 5.6030 | 70.0% | +3.474 |
| Alt A (strict 63 sessions): insufficient history | 2 | - | - | - | - | - | - | (2010-07, 2010-08) |
| Alt B (ES roll chained): corr < 0 | 91 | 26 / 65 | +1.5285 | +1.4888 | +1.4883 | 4.5966 | 59.3% | +3.700 |
| Alt B (ES roll chained): corr >= 0 | 11 | 3 / 8 | +3.4737 | +3.4340 | +3.5667 | 5.3157 | 72.7% | +3.757 |
| Alt C (62 returns = 63 dates): corr < 0 | 91 | 26 / 65 | +1.5285 | +1.4888 | +1.4883 | 4.5966 | 59.3% | +3.700 |
| Alt C (62 returns = 63 dates): corr >= 0 | 11 | 3 / 8 | +3.4737 | +3.4340 | +3.5667 | 5.3157 | 72.7% | +3.757 |

#### Quarter-end vs non-quarter-end months

| Bucket | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Quarter-end (Mar/Jun/Sep/Dec) | 34 | 10 / 24 | +0.7307 | +0.6911 | +1.0292 | 3.9975 | 52.9% | +1.276 |
| Other months | 68 | 19 / 49 | +2.2420 | +2.2023 | +2.3264 | 4.9508 | 64.7% | +4.332 |

#### 14:55 vs 15:55 ES mark sign disagreement (count only)

- All months in development (102 months): **1** month(s) disagree (2016-04).
- Clock-16:00 months (`2021-01+`, 0 months): **0** month(s) disagree (none).

## Validation window (2019-01 .. 2023-02)

### Primary statistics (H1, ZF at USD 3k DV01 per order)

| Metric | Gross | Desk-v1 Net | Tick-v1 Stress Net |
|---|---:|---:|---:|
| Trades (long / short / excluded) | 50 (17 / 33 / 0) | 50 (17 / 33 / 0) | 50 (17 / 33 / 0) |
| Mean return (bp / trade) | +1.6647 | +1.6251 | +1.4529 |
| Mean USD / trade (USD 3k DV01) | +4,994 | +4,875 | +4,359 |
| Mean USD / year (12 trades/yr) | +59,931 | +58,503 | +52,305 |
| Median (bp / trade) | +1.2361 | +1.1964 | +1.0326 |
| S.d. (bp / trade) | 7.0747 | 7.0747 | 7.0746 |
| Hit rate (> 0) | 58.0% | 58.0% | 56.0% |
| NW t (lag = 3) | +1.684 | +1.644 | +1.470 |
| Annualised Sharpe (sqrt(12)) | +0.815 | +0.796 | +0.711 |

- Best trade: **2022-06** (E = 2022-06-30, side +1): gross +18.694 bp, net +18.654 bp. Mean without best: net **+1.2776 bp** (gross +1.3172 bp).
- Worst trade: **2019-07** (E = 2019-07-31, side -1): gross -17.180 bp, net -17.219 bp. Mean without worst: net **+2.0097 bp** (gross +2.0493 bp).
- Leave-one-year-out NW t range: net **[+0.913 (excl. 2022), +2.453 (excl. 2023)]**; gross [+0.962 (excl. 2022), +2.499 (excl. 2023)].

### Long vs short trades separately (desk-v1 net and gross)

| Side | N | Mean Gross (bp) | Mean Net (bp) | Mean Net (USD) | Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) | NW t (gross) | Ann. Sharpe (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Long (ES fell, s=+1) | 17 | +3.1255 | +3.0858 | +9,257 | +1.3734 | 8.2876 | 58.8% | +2.422 | +2.453 | +1.290 |
| Short (ES rose, s=-1) | 33 | +0.9123 | +0.8726 | +2,618 | +0.7158 | 6.3703 | 57.6% | +0.678 | +0.709 | +0.475 |

### Benchmark (b) constant short and H1 minus (b)

| Series | N | Mean Gross (bp) | Mean Net (bp) | Mean Net (USD) | USD / Year | S.d. (bp) | Hit Rate (net) | NW t (net) | Ann. Sharpe (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Benchmark (b): constant short ZF | 50 | -0.4606 | -0.5002 | -1,501 | -18,008 | 7.2569 | 48.0% | -0.592 | -0.239 |
| H1 minus (b) (costs cancel) | 50 | +2.1253 | +2.1253 | +6,376 | +76,511 | 9.9326 | n/a | +2.346 | +0.741 |

### By calendar year (assigned by E)

| Year | N | Long | Short | Mean Gross (bp) | Mean Net (bp) | Sum Net (bp) | S.d. (bp) | Hit Rate (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 12 | 2 | 10 | +1.797 | +1.758 | +21.09 | 7.260 | 75.0% |
| 2020 | 12 | 4 | 8 | +1.556 | +1.517 | +18.20 | 2.477 | 50.0% |
| 2021 | 12 | 3 | 9 | +0.857 | +0.817 | +9.81 | 3.341 | 58.3% |
| 2022 | 12 | 7 | 5 | +4.471 | +4.431 | +53.17 | 10.809 | 58.3% |
| 2023 | 2 | 1 | 1 | -10.469 | -10.508 | -21.02 | 0.460 | 0.0% |

### Descriptions (not gates)

#### 10:00 ET split (gross bp on E+1)

| Leg | N | Mean Gross (bp) | Median (bp) | S.d. (bp) | Hit Rate | NW t |
|---|---:|---:|---:|---:|---:|---:|
| Mark on E -> 10:00 open on E+1 | 50 | +1.8089 | +1.2893 | 5.1857 | 68.0% | +3.084 |
| 10:00 open on E+1 -> Mark on E+1 (simple) | 50 | -0.1448 | +0.1582 | 4.5699 | 50.0% | -0.241 |
| 10:00 open on E+1 -> Mark on E+1 (additive, /P_E) | 50 | -0.1441 | +0.1576 | 4.5736 | 50.0% | -0.240 |

- Share of total gross mean realized before 10:00 ET: **108.7%**.

#### Stock-bond correlation split (63 sessions ending at E, causal)

Primary reading: Pearson correlation of daily ES and ZF mark-to-mark price returns at clock `c(m)` over the 63 daily returns ending at `E` (ZF uses `front(s)` same-contract returns; ES roll days dropped; `min_periods=20` so early months with fewer than 63 prior sessions still use all available causal history). Three sensitivity readings are shown beside it.

| Reading / Bucket | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary (ES roll drop, min 20): corr < 0 | 35 | 12 / 23 | +2.5817 | +2.5420 | +2.2672 | 6.1343 | 65.7% | +2.637 |
| Primary (ES roll drop, min 20): corr >= 0 | 15 | 5 / 10 | -0.4747 | -0.5144 | -1.7146 | 8.7629 | 40.0% | -0.307 |
| Alt A (strict 63 sessions): corr < 0 | 35 | 12 / 23 | +2.5817 | +2.5420 | +2.2672 | 6.1343 | 65.7% | +2.637 |
| Alt A (strict 63 sessions): corr >= 0 | 15 | 5 / 10 | -0.4747 | -0.5144 | -1.7146 | 8.7629 | 40.0% | -0.307 |
| Alt B (ES roll chained): corr < 0 | 35 | 12 / 23 | +2.5817 | +2.5420 | +2.2672 | 6.1343 | 65.7% | +2.637 |
| Alt B (ES roll chained): corr >= 0 | 15 | 5 / 10 | -0.4747 | -0.5144 | -1.7146 | 8.7629 | 40.0% | -0.307 |
| Alt C (62 returns = 63 dates): corr < 0 | 35 | 12 / 23 | +2.5817 | +2.5420 | +2.2672 | 6.1343 | 65.7% | +2.637 |
| Alt C (62 returns = 63 dates): corr >= 0 | 15 | 5 / 10 | -0.4747 | -0.5144 | -1.7146 | 8.7629 | 40.0% | -0.307 |

#### Quarter-end vs non-quarter-end months

| Bucket | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | Median Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Quarter-end (Mar/Jun/Sep/Dec) | 16 | 6 / 10 | +4.3990 | +4.3593 | +3.6426 | 6.8440 | 62.5% | +1.754 |
| Other months | 34 | 11 / 23 | +0.3781 | +0.3384 | +0.6461 | 6.9063 | 55.9% | +0.282 |

#### 14:55 vs 15:55 ES mark sign disagreement (count only)

- All months in validation (50 months): **2** month(s) disagree (2020-01, 2022-05).
- Clock-16:00 months (`2021-01+`, 26 months): **1** month(s) disagree (2022-05).

#### Validation clock sub-periods (2019-2020 at 15:00 vs 2021-2023 at 16:00)

| Sub-period | N | Long / Short | Mean Gross (bp) | Mean Net (bp) | S.d. (bp) | Hit Rate (net) | NW t (net) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019-01..2020-12 (15:00 clock) | 24 | 6 / 18 | +1.6768 | +1.6371 | 5.3066 | 62.5% | +1.705 |
| 2021-01..2023-02 (16:00 clock) | 26 | 11 / 15 | +1.6536 | +1.6140 | 8.4966 | 53.8% | +1.074 |

## Causality self-check

Corrupted every ZF OHLC price strictly after each trade's exit mark (`ts > ts_exit_mark_utc`) and every ES OHLC price strictly after each trade's signal mark (`ts > ts_signal_mark_utc`, including the remaining minutes of day `E` itself and all later sessions) in a reverse-chronological sweep across all 152 trades, plus 8 full-pipeline re-preparations from corrupted raw tables (covering window boundaries and the 2021 clock switch) and entry-time ZF corruption (`ts > ts_entry_mark_utc`) checks for signal and 63-session correlation invariance.

| Check | Result |
|---|---|
| Overall pass | **PASS** |
| Trades verified (exit ZF + signal ES corruption) | 152 / 152 |
| Full-pipeline rebuild checkpoints verified | 8 |
| Entry-time ZF corruption checkpoints (signal + corr_63) | 8 |
| Max abs diff in ES return | 0.0e+00 |
| Max abs diff in gross bp | 0.0e+00 |
| Max abs diff in net bp | 0.0e+00 |
| Max abs diff in corr_63 | 0.0e+00 |

## Month-end accounting, skipped sessions, and data-quality flags

- **Assertion**: every calendar month end in development (102 months) and validation (50 months) is accounted for: **152 traded + 0 excluded = 152**.
- **Excluded months**: none (0 in development, 0 in validation).

### Months where the last session in the extract lacked a required mark (skipped under Def 4)

| Month | Window | Clock | Chosen E | Skipped Last Date | ZF Had Mark | ES Had Mark |
|---|---|---|---|---|---|---|
| 2010-12 | development | 15:00 | 2010-12-30 | 2010-12-31 | False | True |
| 2013-11 | development | 15:00 | 2013-11-27 | 2013-11-29 | False | False |
| 2014-11 | development | 15:00 | 2014-11-26 | 2014-11-28 | False | False |
| 2014-12 | development | 15:00 | 2014-12-30 | 2014-12-31 | True | False |
| 2019-11 | validation | 15:00 | 2019-11-27 | 2019-11-29 | False | False |
| 2020-06 | validation | 15:00 | 2020-06-29 | 2020-06-30 | False | True |
| 2021-05 | validation | 16:00 | 2021-05-28 | 2021-05-31 | False | False |

### `quality.csv` rows touching E or E+1 (listed per Def 10, never excluded)

| Range | Root | Schema | Action | Trades Touched | Months | Reason |
|---|---|---|---|---:|---|---|
| 2010-06-07..2015-11-19 | * | ohlcv-1m | flag | 64 | 2010-07..2015-10 | MDP 2 era: spread-leg (system-priced) prints can enter OHLCV bars; settlements carry no final flag |

### Non-available `dataset_condition.parquet` dates touching E or E+1 (included per Amendment 1)

| Month | Window | E Date | E Condition | E+1 Date | E+1 Condition |
|---|---|---|---|---|---|
| 2020-02 | validation | 2020-02-28 | degraded | 2020-03-02 | available |
| 2020-06 | validation | 2020-06-29 | available | 2020-07-01 | degraded |

_Redacted by Claude at intake (2026-12-07): rows giving the desk cost per trade, its USD value and the gross-to-cost ratio were removed (the desk cost table is private; PROCESS section 3)._
