# Batch 16 positioning and dealer sleeves

All four primaries failed L0 and book admission. M6 had no scorable development releases. M7 lost money in both windows. The positive validation net for M8 and M9 disappeared after removing the five best days. [Batch brief](../../batch_2026-12-07_b16_sleeves.md) · [L0 process](../../../PROCESS.md) · [Book rules](../../../../BOOK_2026-12-07.md)

## Primary results

D is development (2010-06-07 to 2018-12-31). V is validation (2019-01-01 to 2022-12-31). Returns are yield bp per USD 3,000 DV01 on each leg, or rate bp for STIR. Daily means include flat sessions. Turnover is target-change units per session. The harness merges consecutive exposure with the same sign into one trade. [Full results](results.json) · [Trial rows](trials.jsonl)

| Card | Window | Trades | Gross bp/trade | Net bp/trade | Net bp/day | NW t | Ann. Sharpe | Turnover | Best 5 trades / days share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| M6 TFFAM-1 | D | 0 | — | — | 0.0000 | — | — | 0.000 | — |
| M6 TFFAM-1 | V | 19 | -3.055 | -3.115 | -0.0593 | -0.77 | -0.32 | 0.037 | — |
| M7 TFFSTIR-1 | D | 14 | -0.884 | -1.623 | -0.0105 | -0.20 | -0.07 | 0.013 | — |
| M7 TFFSTIR-1 | V | 4 | -93.875 | -94.850 | -0.3760 | -2.56 | -1.35 | 0.008 | — |
| M8 FRINV-1 | D | 39 | -0.223 | -0.303 | -0.0055 | -0.25 | -0.08 | 0.071 | — |
| M8 FRINV-1 | V | 15 | +0.682 | +0.594 | +0.0089 | +0.25 | +0.12 | 0.060 | 493% / 417% |
| M9 CUST-1 | D | 49 | -1.656 | -1.720 | -0.0393 | -0.63 | -0.20 | 0.044 | — |
| M9 CUST-1 | V | 22 | +3.132 | +3.068 | +0.0676 | +0.71 | +0.37 | 0.044 | 237% / 138% |

Concentration shares require positive total net and can exceed 100% when other trades or days lose money. A dash marks an undefined statistic.

| H1 net bp per trade (trade count) | D long | D short | V long | V short |
|---|---:|---:|---:|---:|
| M6 | — (0) | — (0) | -6.02 (8) | -1.00 (11) |
| M7 | +0.45 (11) | -9.24 (3) | -124.55 (2) | -65.15 (2) |
| M8 | -2.65 (24) | +3.45 (15) | -1.74 (10) | +5.25 (5) |
| M9 | -0.81 (21) | -2.40 (28) | +6.65 (10) | +0.08 (12) |

For M8, long means long ZB and short ZF. Short means the opposite curve position.

## Verdict checks

The L0 t hurdle is 2.0. The harness also requires a positive 2016–18 mean. The MDE uses expected validation trade count and development trade volatility. Its hurdle is the development mean net per trade. [Harness verdict rules](../../../../../src/ustalpha/screen/verdict.py)

| H1 L0 check | M6 | M7 | M8 | M9 |
|---|---:|---:|---:|---:|
| Development NW t ≥ 2.0 | — fail | -0.20 fail | -0.25 fail | -0.63 fail |
| Positive in at least two development sub-periods | 0/3 fail | 2/3 pass | 2/3 pass | 1/3 fail |
| Positive in 2016–18 | Fail | Fail | Pass | Pass |
| Gross ≥ 3× round trip | — fail | -1.47× fail | -3.23× fail | -30.48× fail |
| Validation MDE ≤ development net bp per trade | — fail | 19.89 vs -1.62 fail | 3.67 vs -0.30 fail | 7.31 vs -1.72 fail |
| **L0 verdict** | **Fail** | **Fail** | **Fail** | **Fail** |

The book uses its own Newey–West lag for the development t. EOM-1 correlation uses the larger signed coefficient across the exit-booked ledger and the mark-to-market proxy. Values are pooled across both windows. [Harness verdict rules](../../../../../src/ustalpha/screen/verdict.py)

| H1 book admission check | M6 | M7 | M8 | M9 |
|---|---:|---:|---:|---:|
| D net bp/day > 0 | 0.0000 fail | -0.0105 fail | -0.0055 fail | -0.0393 fail |
| V net bp/day > 0 | -0.0593 fail | -0.3760 fail | +0.0089 pass | +0.0676 pass |
| D book NW t ≥ 1 | — fail | -0.20 fail | -0.24 fail | -0.61 fail |
| D net bp/day without best 5 > 0 | 0.0000 fail | -0.0431 fail | -0.0230 fail | -0.0826 fail |
| V net bp/day without best 5 > 0 | -0.1444 fail | -0.4787 fail | -0.0284 fail | -0.0261 fail |
| D biggest year share ≤ 40% | — fail | — fail | — fail | — fail |
| V biggest year share ≤ 60% | — fail | — fail | 132.5% fail | 67.6% fail |
| EOM-1 exit-booked correlation | +0.001 | +0.018 | +0.015 | -0.059 |
| EOM-1 mark-to-market correlation | -0.122 | +0.074 | -0.019 | -0.067 |
| EOM-1 decision correlation < 0.30 | +0.001 pass | +0.074 pass | +0.015 pass | -0.059 pass |
| **Book admission** | **Fail** | **Fail** | **Fail** | **Fail** |

## Rulings and input coverage

The first executable mark is strictly after the input's UTC release. A trigger sets one unit per leg. A neutral release leaves the hold running. A new trigger replaces the old one and restarts the clock. The latest release wins if two map to one mark. Each sample starts and ends flat in the harness. The curve clock counts each marked session once across its legs. Both curve legs had marks on every included session. Every active roll interval had a same-contract mark. The Treasury sample's first mark was June 8, 2010. STIR started on June 7. The GSW snapshot and exit-booked EOM-1 stream were read through the corresponding sample end. The harness uses its prior-curve-date convention for P&L normalization. [Screen code and rulings](screen_b16_codex.py) · [Shared engine](../../../../../src/ustalpha/screen/engine.py)

- **M6 TFFAM-1.** Used futures-only positions and the ordinary CFTC Friday 15:30 New York clock. The screen dropped unconfirmed holiday shifts and the estimated shutdown dates. That removed 52 report dates through development and 79 through validation, including warm-up history. The four-calendar-week change is in the sum of net USD DV01 across all six roots. It uses each report day's own DV01 weights, based on GSW public by that day under the ten-weekday lag and scaled by contract face. Each z-score includes the current change in its 156 usable observations and uses sample standard deviation. TN starts in March 2016. Only 136 retained development reports contain all six roots, so neither variant warmed up. The first score was November 22, 2019. Both validation sides lost. The CFTC and GSW snapshots may contain undated revisions. [CFTC source and release schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm) · [Repo CFTC timing](../../../../data_reports/cftc_tff.md) · [Repo GSW timing](../../../../data_reports/gsw_curve.md)
- **M7 TFFSTIR-1.** Used the same CFTC screen and divided leveraged-fund net contracts by open interest. GE reports govern through June 6, 2022 by observation date. SR3 reports govern after that date. Each root has its own inclusive 156-report distribution, with pre-switch SR3 reports available for warm-up. The two deciles use linear interpolation. A tie at both cutoffs is flat. Bottom-tail releases buy the pack and top-tail releases sell it. The 135 development triggers merged into 14 trades. The 62 validation triggers merged into four trades. Holding intervals overlap heavily, which limits the number of independent observations. The CFTC positions cover each entire root. [Repo CFTC timing](../../../../data_reports/cftc_tff.md) · [Repo STIR strip](../../../../data_reports/stir_strip.md)
- **M8 FRINV-1.** Followed the written sign. High inventory skew buys ZB and sells ZF. The later timestamp of the required buckets governs, including the table's holiday release convention. Used legacy `PDPUSGCSM11NOP` and `PDPUSGCS36NOP` in `SBP2013`. The legacy key descriptions are absent from the snapshot. The legacy nominal buckets plus bills and TIPS reconcile exactly to the total in 221 checked weeks. The later breaks use `PDPOSGSC-G3L6` against `PDPOSGSC-G11` or, from 2022, the sum of `PDPOSGSC-G11L21` and `PDPOSGSC-G21`. The 52-week sample z-score includes the current week and restarts at each break. Only 51 complete weeks of the 2022 break were public by year-end. The 2022 P&L comes from the last hold of the previous break. Validation's best year was 2019. Dealer data are revised snapshots, and the Thursday 16:15 release lag is unverified for older years. [New York Fed primary dealer statistics](https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics) · [Repo dealer timing](../../../../data_reports/primary_dealer.md)
- **M9 CUST-1.** Used absolute four-calendar-week changes in WMTSECL1, with an inclusive 156-week sample z-score. The Wednesday level becomes available Thursday at 16:30 New York. A federal holiday on Thursday moves the assumed release to 16:30 the next federal business day. Exact holiday times and first-release vintages are unavailable. The 237 zero levels through June 2007 were treated as missing. The first scorable release was July 22, 2010. Validation gains came largely from longs. The best year was 2020. [FRED WMTSECL1](https://fred.stlouisfed.org/series/WMTSECL1) · [Federal Reserve H.4.1](https://www.federalreserve.gov/releases/h41/)

## H1 calendar and sub-period P&L

Entries count in the year of entry. This table sums daily net in the year in which it accrues, including for holds spanning year-end. [Full annual and sub-period results](results.json)

| Period | M6 net bp | M7 net bp | M8 net bp | M9 net bp |
|---|---:|---:|---:|---:|
| 2010 | 0.00 | +3.20 | -32.36 | +23.89 |
| 2011 | 0.00 | +7.02 | -21.52 | -80.03 |
| 2012 | 0.00 | +1.85 | +6.27 | -7.22 |
| 2013 | 0.00 | +4.35 | +5.55 | -2.08 |
| 2014 | 0.00 | +31.95 | +13.02 | -26.26 |
| 2015 | 0.00 | 0.00 | 0.00 | -2.74 |
| 2016 | 0.00 | -50.83 | +21.11 | +40.16 |
| 2017 | 0.00 | +20.33 | -4.87 | -23.98 |
| 2018 | 0.00 | -40.60 | +0.98 | -5.99 |
| 2019 | +0.24 | -79.92 | +11.80 | +24.79 |
| 2020 | -30.67 | -50.38 | -3.56 | +45.63 |
| 2021 | +28.50 | 0.00 | -5.67 | -11.33 |
| 2022 | -57.27 | -249.10 | +6.34 | +8.39 |
| **D 2010–12** | **0.00** | **+12.08** | **-47.61** | **-63.36** |
| **D 2013–15** | **0.00** | **+36.30** | **+18.58** | **-31.09** |
| **D 2016–18** | **0.00** | **-71.10** | **+17.22** | **+10.18** |

## Registered secondaries

Holm adjusts the one-sided daily net NW p-values within each card and sample. Each family has one secondary. H1 alone determines both verdicts.

| Card and variant | D net bp/day | D Holm p | V net bp/day | V Holm p |
|---|---:|---:|---:|---:|
| M6 leveraged funds, sign reversed | 0.0000 | — | -0.0651 | 0.735 |
| M7 white pack | +0.0057 | 0.407 | -0.3519 | 0.998 |
| M8 z threshold 1.0 | -0.0332 | 0.829 | -0.0065 | 0.560 |
| M9 ZF | -0.0320 | 0.703 | +0.0873 | 0.167 |

Run from the repo root with `USTALPHA_DATA_DIR` pointing to the local tree.

```sh
uv run --locked python research/signals/L0/codex/b16/screen_b16_codex.py
```
