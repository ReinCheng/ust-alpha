# BOOK sleeve ledger, version 1

Built 2026-12-07 by `scripts/build_book_ledger.py` from the design in `research/BOOK_2026-12-07.md sections 2-3`. Every number is an aggregate of daily net P&L in yield bp per session per USD 3k DV01 unit (baskets: USD 3k DV01 on every leg), net of the sleeve's decision cost at USD 3k DV01 per order, booked on the exit session; flat sessions count. Only the development and validation windows of `configs/holdouts.toml` are used; a holdout already run appears as `holdout_spent` and its stream never enters admission; only the published verdict of a decision holdout already run counts, and only to exclude (a failed holdout, its own or one on the same trades). No daily series is committed.

**These windows were used to choose and judge every sleeve, so the book's Sharpe on them is optimistic.** The book's evidence is its own pre-registered holdout and forward ledger (BOOK section 2), not this table.

Sleeves built: 51. Variants skipped: 15 (listed at the end). Admitted: 2.

## Admission rule

not excluded by a decision holdout already run and failed (its own, or one on the same trades or events; HOLDOUTS.md); mechanism; pre-registered rule; net mean > 0 in development AND validation; development NW t >= 1.0; mean without the 5 best days > 0 in both; no calendar year > 40% of the pooled development+validation net; correlation (all shared sessions, >= 250) with every admitted sleeve < 0.3; evaluated in order of development NW t.

## Version-1 book

Sleeves: EOM-1 ZF, OPS-1 H1. Book windows by calendar: development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31; a sleeve outside its own development/validation coverage is flat in the book.

| | sessions | mean bp/session/unit | sd | Sharpe | NW t | worst day bp |
|---|---:|---:|---:|---:|---:|---:|
| development | 2199 | +0.0762 | 0.682 | +1.77 | +5.40 | -7.90 |
| validation | 1034 | +0.0725 | 0.882 | +1.30 | +2.61 | -4.63 |

| sleeve | weight | risk share | cost ID | holdout already run (reported only) |
|---|---:|---:|---|---|
| EOM-1 ZF | 0.300 | 0.500 | desk-v1 (desk view of a tick-v1 study) | read, t +1.22 (refinement, reported never deciding) |
| OPS-1 H1 | 0.700 | 0.500 | desk-v1 | passed, t +1.23 (validated (thin; gate t >= 1.0; ex-best-5 about 0)) |

Ledoit-Wolf shrinkage 1.000 on 3067 sessions covered by every sleeve; 20% risk cap infeasible with 2 sleeves (needs at least 5); equal risk kept. Weights sum to one (P&L per USD 3k DV01 unit of total allocation); scaling to a target daily sd leaves Sharpe unchanged.

Netting: daily level only: minute positions are not in the committed outputs, so no netting is applied and each sleeve pays its own cost (conservative where sleeves overlap). Sessions on which two admitted sleeves trading a common root are both active: EOM-1 ZF | OPS-1 H1 253.

Leave one out:

| left out | dev Sharpe | dev mean | val Sharpe | val mean | val worst day |
|---|---:|---:|---:|---:|---:|
| EOM-1 ZF | +1.14 | +0.0455 | +0.81 | +0.0505 | -6.61 |
| OPS-1 H1 | +1.39 | +0.1499 | +1.15 | +0.1417 | -19.71 |

Correlation of admitted sleeves (all shared sessions):

| | EOM-1 ZF | OPS-1 H1 |
|---|---:|---:|
| EOM-1 ZF | +1.000 | +0.006 |
| OPS-1 H1 | +0.006 | +1.000 |

### Desk-v1 sleeves only (information)

Every admitted sleeve is costed at desk-v1; the desk-only book is the book above.

## What it takes to reach USD 5k a day

Arithmetic only, from the book's mean net bp per session per unit: one unit is USD 3k DV01 of total allocation (weights sum to one; a basket sleeve's share carries USD 3k DV01 on each of its legs), so one bp on one unit is USD 3,000. Units = 5,000 / (mean bp x 3,000); DV01 = units x USD 3,000. No claim is made about capacity, market impact or cost at that size: every cost here is the decision cost at USD 3k DV01 per order, and these are the windows the sleeves were chosen on.

| book | window | mean bp/session/unit | USD/session/unit | units for USD 5k | DV01 (USD) | daily sd at that size (USD) |
|---|---|---:|---:|---:|---:|---:|
| book v1 | development | +0.0762 | 229 | 21.9 | 65,577 | 44,751 |
| book v1 | validation | +0.0725 | 217 | 23.0 | 68,979 | 60,856 |

## Admission sensitivity (information only)

- Without the holdout check (the first ledger): OPS-1 R1, EOM-1 ZF, AUC-1b, LIQ-1 H1.
- With AUC-1 treated as unspent (its own H1 was never run on its holdout; AUC-1b, its round-2 design on the same auctions, was, and failed): EOM-1 ZF, OPS-1 H1, AUC-1.
  That book: development Sharpe +1.90, mean +0.0711 bp, worst day -5.59; validation Sharpe +1.43, mean +0.0677 bp, worst day -6.16.

## Every sleeve

Dev and val: sessions / active sessions, mean net bp per session, sqrt(252) Sharpe, NW t, mean without the 5 best days. `year` is the largest share of pooled dev+val net from one calendar year. `corr` is the largest correlation with a sleeve admitted before it. `holdout` is a decision holdout already run: `failed` excludes the sleeve (check 'holdout spent and failed'); `passed`, `watch` and `read` are reported only. Rows are in admission order (development NW t, highest first).

| # | sleeve | variant | cost | dev sess/act | dev mean | dev SR | dev t | dev ex5 | val sess/act | val mean | val SR | val t | val ex5 | year | corr | holdout | result | failing checks |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| 1 | OPS-1 R1 | `OPS-1/R1/base` | desk-v1 | 2156/565 | +0.0328 | +2.07 | +5.88 | +0.0274 | 1034/255 | +0.0339 | +1.41 | +2.82 | +0.0195 | 0.23 | — | failed -0.48 | not admitted | holdout spent and failed |
| 2 | EOM-1 ZF | `EOM-1/merged/ZF-3d` | desk-v1 | 2199/421 | +0.1499 | +1.39 | +4.20 | +0.1104 | 904/168 | +0.1417 | +1.15 | +2.20 | +0.0373 | 0.17 | — | read +1.22 | **admitted** | — |
| 3 | OFI-1b | `OFI-1/OFI1b/v01` | desk-v1 | 2142/841 | +0.0556 | +1.40 | +4.01 | +0.0436 | 1001/353 | +0.0128 | +0.28 | +0.54 | -0.0119 | 0.31 | -0.02 | watch +0.84 | not admitted | val mean ex best 5 > 0 |
| 4 | EOM-1 | `EOM-1/H1/base (ZN)` | desk-v1 | 2212/421 | +0.1363 | +1.25 | +3.79 | +0.1002 | 900/168 | +0.1222 | +0.99 | +1.90 | +0.0208 | 0.17 | +0.97 | watch +0.88 | not admitted | corr with admitted < 0.3 |
| 5 | EMR-1 H1 | `EMR-1/H1/base` | desk-v1 | 2174/212 | +0.0799 | +1.18 | +3.54 | +0.0532 | 1088/106 | +0.0743 | +0.77 | +1.60 | +0.0039 | 0.22 | -0.01 | failed -0.69 | not admitted | holdout spent and failed; pre-registered rule |
| 6 | OPS-1 H1 | `OPS-1/H1/base` | desk-v1 | 2163/846 | +0.0455 | +1.14 | +3.52 | +0.0332 | 1034/525 | +0.0505 | +0.81 | +1.60 | +0.0150 | 0.30 | +0.01 | passed +1.23 | **admitted** | — |
| 7 | SEAS-2c | `SEAS-2/c/UB-1800-0000` | desk-v1 | 1926/1237 | +0.0878 | +1.33 | +3.50 | +0.0648 | 991/981 | +0.1185 | +0.90 | +1.70 | +0.0503 | 0.48 | +0.02 | failed -1.08 | not admitted | holdout spent and failed; pre-registered rule; no year > 40% of net |
| 8 | AUC-1b | `AUC-1/b/gemini-UB` | desk-v1 | 2211/290 | +0.0639 | +1.17 | +3.41 | +0.0449 | 1443/248 | +0.0860 | +1.23 | +3.10 | +0.0556 | 0.17 | +0.03 | failed -1.25 | not admitted | holdout spent and failed |
| 9 | SEAS-1b | `SEAS-1/b/UB-zsize` | desk-v1 | 2101/2082 | +0.0687 | +1.21 | +3.37 | +0.0533 | 1001/994 | +0.0484 | +0.57 | +1.15 | -0.0119 | 0.39 | +0.03 | failed -1.76 | not admitted | holdout spent and failed; val mean ex best 5 > 0 |
| 10 | SEAS-1c | `SEAS-1/SEAS-1c_TN_1455` | desk-v1 | 2211/185 | +0.0077 | +1.09 | +3.29 | +0.0054 | 1034/271 | +0.0430 | +2.47 | +3.63 | +0.0317 | 0.29 | +0.09 | read +1.38 | not admitted | pre-registered rule |
| 11 | REF-1 H1 | `REF-1/H1/base` | desk-v1 | 2175/68 | +0.0341 | +0.83 | +2.47 | +0.0147 | 1034/32 | -0.0065 | -0.29 | -0.59 | -0.0192 | 0.39 | +0.25 | — | not admitted | val mean > 0; val mean ex best 5 > 0 |
| 12 | AUC-1 | `AUC-1/H1/base` | desk-v1 | 2208/386 | +0.0599 | +0.78 | +2.40 | +0.0361 | 1440/317 | +0.0456 | +0.51 | +1.29 | +0.0128 | 0.20 | +0.02 | failed -1.25 | not admitted | holdout spent and failed |
| 13 | LIQ-1 H1 | `LIQ-1/H1/vix-ratio` | desk-v1 | 1953/387 | +0.0426 | +0.85 | +2.33 | +0.0262 | 1034/173 | +0.0319 | +0.65 | +1.43 | +0.0045 | 0.37 | -0.04 | failed -0.22 | not admitted | holdout spent and failed |
| 14 | GK-112C | `GK-112/C/gemini-basket` | desk-v1 | 2435/128 | +0.0766 | +0.72 | +2.23 | +0.0375 | 1034/63 | +0.0461 | +0.24 | +0.48 | -0.0727 | 0.51 | +0.02 | — | not admitted | pre-registered rule; val mean ex best 5 > 0; no year > 40% of net |
| 15 | ONI-1 H1 | `ONI-1/H1/base` | desk-v1 | 1953/387 | +0.0325 | +0.78 | +2.18 | +0.0230 | 1034/173 | +0.0350 | +0.84 | +1.78 | +0.0127 | 0.28 | -0.04 | failed -0.22 | not admitted | holdout spent and failed |
| 16 | EQS-1 H1 | `EQS-1/H1/base` | tick-v1 | 2152/1513 | +0.0224 | +0.70 | +2.07 | +0.0044 | 970/410 | +0.0373 | +0.81 | +1.61 | -0.0008 | 0.30 | +0.18 | — | not admitted | val mean ex best 5 > 0 |
| 17 | COI-1 H1 | `COI-1/H1/base` | desk-v1 | 2196/2196 | +0.1231 | +0.68 | +2.03 | +0.0338 | 1034/1034 | -0.2833 | -0.97 | -1.98 | -0.4371 | — | +0.24 | — | not admitted | val mean > 0; val mean ex best 5 > 0; no year > 40% of net |
| 18 | FOMC-1 H1-ZT | `FOMC-1/H1/zt-trend-merged` | desk-v1 | 2169/140 | +0.0654 | +0.66 | +1.94 | +0.0137 | 1034/40 | +0.0275 | +0.56 | +1.14 | -0.0160 | 0.62 | +0.01 | read +1.13 | not admitted | val mean ex best 5 > 0; no year > 40% of net |
| 19 | AUC-2 H1 | `AUC-2/H1/base` | desk-v1 | 2191/584 | +0.0456 | +0.64 | +1.90 | +0.0136 | 1034/415 | +0.0004 | +0.00 | +0.01 | -0.0698 | 0.41 | -0.00 | — | not admitted | val mean ex best 5 > 0; no year > 40% of net |
| 20 | ANN-1 H1 | `ANN-1/H1/base` | desk-v1 | 2207/477 | +0.0530 | +0.44 | +1.34 | +0.0200 | 1292/291 | +0.0202 | +0.12 | +0.27 | -0.0660 | 0.46 | -0.00 | — | not admitted | val mean ex best 5 > 0; no year > 40% of net |
| 21 | FOMC-1 H1 | `FOMC-1/H1/base` | desk-v1 | 2212/276 | +0.0544 | +0.45 | +1.33 | +0.0037 | 1034/124 | +0.0580 | +0.54 | +1.09 | -0.0222 | 0.65 | +0.05 | passed +1.22 | not admitted | val mean ex best 5 > 0; no year > 40% of net |
| 22 | ROLL-2 H1 | `ROLL-2/H1/base` | spread-v1 | 2162/325 | +0.0047 | +0.44 | +1.28 | -0.0002 | 1034/152 | +0.0034 | +0.50 | +1.02 | -0.0022 | 0.49 | -0.00 | — | not admitted | dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 23 | SUP-1 H1 | `SUP-1/H1/base` | desk-v1 | 2196/2196 | +0.0454 | +0.42 | +1.25 | +0.0014 | 1034/1034 | +0.1171 | +0.83 | +1.70 | +0.0135 | 0.32 | +0.32 | — | not admitted | corr with admitted < 0.3 |
| 24 | FOMC-1 H2 | `FOMC-1/H2/base` | desk-v1 | 1624/26 | +0.0140 | +0.44 | +1.13 | -0.0033 | 1034/31 | -0.0064 | -0.14 | -0.28 | -0.0335 | 0.60 | -0.00 | — | not admitted | val mean > 0; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 25 | VVR-1 H1 | `VVR-1/H1/base` | desk-v1 | 1916/1895 | +0.0462 | +0.36 | +1.00 | -0.0211 | 1034/1014 | +0.0579 | +0.36 | +0.74 | -0.0742 | 0.45 | +0.09 | — | not admitted | dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 26 | VOL-1 H1 | `VOL-1/H1/base` | desk-v1 | 1590/828 | +0.0754 | +0.39 | +0.98 | -0.0497 | 1034/397 | +0.0417 | +0.21 | +0.42 | -0.1274 | 0.48 | +0.15 | — | not admitted | dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 27 | SPK-1 H1 | `SPK-1/H1/base` | desk-v1 | 2212/153 | +0.0053 | +0.22 | +0.68 | -0.0045 | 1034/51 | +0.0057 | +0.23 | +0.47 | -0.0127 | 0.54 | +0.01 | — | not admitted | dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 28 | XMOM-1 H1 | `XMOM-1/H1/base` | desk-v1 | 1441/924 | +0.0486 | +0.25 | +0.60 | -0.0661 | 1088/409 | +0.1595 | +0.82 | +1.71 | -0.0162 | 0.67 | +0.03 | — | not admitted | dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 29 | ATT-1 H1 | `ATT-1/H1/base` | desk-v1 | 1975/210 | +0.0141 | +0.19 | +0.55 | -0.0217 | 1292/128 | -0.0610 | -0.50 | -1.03 | -0.1211 | — | +0.00 | — | not admitted | val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 30 | FLY-1 H1 | `FLY-1/H1/base` | desk-v1 | 1184/1184 | +0.0182 | +0.21 | +0.49 | -0.0187 | 1034/1034 | -0.0292 | -0.32 | -0.67 | -0.0793 | — | +0.06 | — | not admitted | val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 31 | SEAS-1 H1 | `SEAS-1/H1_ZN_sign` | desk-v1 | 2211/2102 | +0.0088 | +0.15 | +0.43 | -0.0101 | 1034/980 | +0.0141 | +0.21 | +0.43 | -0.0162 | 1.45 | +0.03 | failed -1.76 | not admitted | holdout spent and failed; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 32 | SEP-1 H1 | `SEP-1/H1/base` | tick-v1 | 1789/1761 | +0.0183 | +0.12 | +0.33 | -0.0611 | 1022/1008 | -0.1479 | -0.43 | -0.86 | -0.2790 | — | +0.00 | — | not admitted | val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 33 | MMOM-1 H1 | `MMOM-1/H1/base` | desk-v1 | 1949/1949 | +0.0026 | +0.02 | +0.05 | -0.0607 | 1034/1023 | -0.1587 | -0.84 | -1.72 | -0.2554 | — | +0.00 | — | not admitted | val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 34 | INV-1 H1 | `INV-1/H1/base` | desk-v1 | 1948/1118 | +0.0020 | +0.02 | +0.05 | -0.0368 | 1034/590 | -0.0760 | -0.51 | -1.04 | -0.1656 | — | +0.01 | — | not admitted | val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 35 | POL-1 H1 | `POL-1/H1/base` | desk-v1 | 2196/2196 | -0.0003 | -0.00 | -0.01 | -0.0620 | 1034/1034 | -0.0537 | -0.48 | -0.98 | -0.0925 | — | +0.15 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 36 | CARRY-1 H1 | `CARRY-1/H1/base` | desk-v1 | 2209/2209 | -0.0041 | -0.02 | -0.06 | -0.0547 | 1034/1034 | -0.1464 | -0.74 | -1.58 | -0.2286 | — | +0.02 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 37 | OPX-1 H1 | `OPX-1/H1/base` | desk-v1 | 2050/77 | -0.0016 | -0.05 | -0.14 | -0.0165 | 1034/80 | -0.0029 | -0.05 | -0.10 | -0.0430 | — | +0.02 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 38 | STIR-1 H3 | `STIR-1/H3/base` | tick-v1 | 1158/154 | -0.0038 | -0.12 | -0.27 | -0.0211 | 517/70 | -0.0105 | -1.55 | -2.27 | -0.0119 | — | +0.00 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 39 | INTL-1 H1 | `INTL-1/H1/base` | desk-v1 | 2204/2204 | -0.0213 | -0.11 | -0.35 | -0.0758 | 1034/1034 | +0.1480 | +0.64 | +1.35 | +0.0279 | 0.91 | +0.01 | — | not admitted | dev mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; no year > 40% of net |
| 40 | HLW-1 H1 | `HLW-1/H1/base` | desk-v1 | 2077/2077 | -0.0273 | -0.16 | -0.45 | -0.0903 | 1034/1034 | +0.0093 | +0.05 | +0.11 | -0.0978 | — | +0.00 | — | not admitted | dev mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 41 | SPK-1 H2 | `SPK-1/H2/base` | desk-v1 | 2212/161 | -0.0081 | -0.17 | -0.55 | -0.0249 | 1034/55 | -0.0010 | -0.02 | -0.04 | -0.0365 | — | +0.00 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 42 | TAIL-1 H1 | `TAIL-1/H1/base` | desk-v1 | 1936/1915 | -0.0470 | -0.24 | -0.67 | -0.1252 | 1034/948 | -0.2304 | -1.00 | -2.06 | -0.2847 | — | +0.00 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 43 | ZQ-1 H1 | `ZQ-1/H1/base` | tick-v1 | 2196/2196 | -0.0331 | -0.25 | -0.75 | -0.0682 | 1034/1034 | +0.0597 | +0.07 | +0.15 | -0.5489 | — | +0.06 | — | not admitted | dev mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 44 | SEAS-3 H1 | `SEAS-3/H1/base` | desk-v1 | 2152/985 | -0.0433 | -0.27 | -0.79 | -0.1098 | 1034/464 | -0.1681 | -0.59 | -1.19 | -0.3284 | — | +0.00 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 45 | RREV-1 H2 | `RREV-1/H2/base` | spread-v1 | 2162/325 | -0.0031 | -0.29 | -0.84 | -0.0077 | 1034/152 | -0.0087 | -1.28 | -2.64 | -0.0102 | — | +0.00 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 46 | STIR-1 H2 | `STIR-1/H2/base` | tick-v1 | 1148/148 | -0.0047 | -0.42 | -0.90 | -0.0103 | 517/59 | -0.0127 | -1.66 | -2.44 | -0.0129 | — | +0.01 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 47 | PFD-1 H1 | `PFD-1/H1/base` | desk-v1 | 1942/1317 | -0.0565 | -0.32 | -0.90 | -0.1243 | 1034/673 | +0.0326 | +0.12 | +0.24 | -0.1829 | — | -0.00 | — | not admitted | dev mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 48 | STIR-1 H1 | `STIR-1/H1/base` | tick-v1 | 1164/1164 | -0.0169 | -0.47 | -1.00 | -0.0371 | 517/517 | -0.0187 | -1.39 | -2.03 | -0.0270 | — | +0.02 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 49 | CYCLE-1 H1 | `CYCLE-1/H1/base` | desk-v1 | 2196/2196 | -0.1167 | -0.47 | -1.41 | -0.2057 | 1034/1034 | +0.1546 | +0.53 | +1.07 | -0.0549 | — | +0.01 | — | not admitted | dev mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 50 | TSM-1 H1 | `TSM-1/H1/base` | desk-v1 | 2189/2181 | -0.0851 | -0.53 | -1.65 | -0.1161 | 1034/1018 | +0.1341 | +0.43 | +0.84 | -0.0458 | — | +0.07 | — | not admitted | dev mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |
| 51 | ATT-1 H2 | `ATT-1/H2/base` | desk-v1 | 1990/195 | -0.0491 | -0.67 | -1.90 | -0.0777 | 1292/142 | -0.0194 | -0.16 | -0.36 | -0.0792 | — | +0.00 | — | not admitted | dev mean > 0; val mean > 0; dev NW t >= 1; dev mean ex best 5 > 0; val mean ex best 5 > 0; no year > 40% of net |

## Mechanism, selection and source of each sleeve

| sleeve | mechanism (first sentence of the README or FINAL) | selection | source |
|---|---|---|---|
| OPS-1 R1 | A large price-insensitive buyer in one maturity sector on a pre-announced day. | round-2 pick (Claude = Codex) chosen on development; validation veto | `OPS-1/claude/results.json (pairs_table)` |
| EOM-1 ZF | Bond index providers extend index duration at each month end (new issues enter, aged bonds roll out). | merged round-2 refinement (reported, never deciding) | `re-run EOM-1/claude/study.py month_rows on the eom1 extract; EOM-1/holdout_eom1_months_ZF.csv` |
| OFI-1b | Institutions split large orders over minutes, so signed flow is persistent and its price pressure continues (continuation). | round-2 pick chosen on development (validation veto); holdout run 2026-12-02 | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| EOM-1 | Bond index providers extend index duration at each month end (new issues enter, aged bonds roll out). | registered H1 | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| EMR-1 H1 | Balanced funds rebalance against the month's equity move at month end and the bond leg reverts the next session (Harvey, Mazzoleni and Melone). | found after the fact: development and validation were seen (README section 2) | `EMR-1/claude/trades.csv` |
| OPS-1 H1 | A large price-insensitive buyer in one maturity sector on a pre-announced day. | registered H1 | `OPS-1/claude/results.json (pairs_table)` |
| SEAS-2c | Predictable flows at fixed clocks (Asian and European real-money hedging, the US open, fixings, the 15:00 settlement and the 16:00 cash close) and dealers who lay off inventory at the next liquid hour can leave a small, repeatable drift in some hours. | exploratory, mined from the trial ledger after validation was seen | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| AUC-1b | Auctions add a large, fully anticipated supply of duration. | round-2 pick chosen on development (validation veto); holdout run 2026-11-30, rejected | `re-run of AUC-1/holdout_auc1b.py day_pnl on the auc1 extract (dev/val); AUC-1/holdout_auc1b_events.csv` |
| SEAS-1b | Hedgers who are short gamma (option market makers, leveraged-ETF rebalancers, portfolio insurers) must trade with the day's move, much of it into the close. | round-2 pick chosen on development (validation veto); holdout run 2026-12-01 | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| SEAS-1c | Hedgers who are short gamma (option market makers, leveraged-ETF rebalancers, portfolio insurers) must trade with the day's move, much of it into the close. | exploratory, chosen from 8,598 rules after the SEAS-1 holdout run (HOLDOUTS.md 4a) | `SEAS-1/seas1_days.csv (daily desk net per rule)` |
| REF-1 H1 | Investors demand compensation for issuance (supply) uncertainty that the TRA resolves. | registered H1 | `REF-1/codex/results.json (H1 events, net_desk_bp)` |
| AUC-1 | Auctions add a large, fully anticipated supply of duration. | registered H1 | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| LIQ-1 H1 | ONI-1 and OFI-1b fade one-sided flow: they are paid for supplying immediacy. | registered H1 (a sizing conditioner on ONI-1) | `LIQ-1/claude/results.json (trade_table_H1)` |
| GK-112C | At 08:30 releases the first-minute move is information that the market keeps and extends. | exploratory follow-up chosen with validation results available (COMBO-1 panel report) | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| ONI-1 H1 | Dealers absorb end-of-day imbalance and unload it when liquidity returns at the reopen. | registered H1 | `ONI-1/grok/daily.csv` |
| EQS-1 H1 | After a large equity fall the Fed eases (or delays tightening) by more than the futures price, because investors under-learn its reaction to rare negative shocks. | registered H1 | `EQS-1/claude/book.csv` |
| COI-1 H1 | Producers and users hedge more ahead of stronger activity and inflation. | registered H1 | `COI-1/claude/results.json (months)` |
| FOMC-1 H1-ZT | almost all of the decline in long Treasury yields since 1989 happened in the three trading days around FOMC announcements {T-1, T, T+1}. | merged round-2 refinement fixed in HOLDOUT.md before the holdout (reported, never deciding) | `FOMC-1/codex/results.json (round2_refinement); FOMC-1/holdout_fomc1_events.csv` |
| AUC-2 H1 | A large, fully anticipated supply of long duration. | registered H1 | `AUC-2/claude/events.csv` |
| ANN-1 H1 | Investors demand a premium for bearing the risk of scheduled macro news. | registered H1 | `ANN-1/claude/events.csv` |
| FOMC-1 H1 | almost all of the decline in long Treasury yields since 1989 happened in the three trading days around FOMC announcements {T-1, T, T+1}. | registered H1 | `data/combo1/daily_pnl.parquet (scripts/build_combo1_panel.py)` |
| ROLL-2 H1 | Long holders (asset managers) must sell the expiring contract and buy the next one in a known ten-session window. | registered H1 | `ROLL-2/claude/rolls.csv` |
| SUP-1 H1 | Arbitrageurs with limited risk capacity must absorb the duration that private investors hold. | registered H1 | `SUP-1/claude/results.json (h1_months)` |
| FOMC-1 H2 | almost all of the decline in long Treasury yields since 1989 happened in the three trading days around FOMC announcements {T-1, T, T+1}. | registered H2 | `FOMC-1/claude/events_h2.csv` |
| VVR-1 H1 | When volatility rises relative to volume, uninformed traders have withdrawn ahead of a macro regime shift. | registered H1 | `VVR-1/claude/results.json (h1_monthly)` |
| VOL-1 H1 | When option buyers pay up for protection against a jump in yields (puts on note futures rich against calls), investors' beliefs about higher rates are skewed. | registered H1 | `VOL-1/claude/trades.csv` |
| SPK-1 H1 | The Chair's speeches and testimony carry policy-path news as large as FOMC statements for 2-10 year yields. | registered H1 | `SPK-1/claude/events.csv` |
| XMOM-1 H1 | Slow-moving capital across asset classes: after strong equity years money leaves bonds and rate expectations rise slowly, so past equity returns predict bond returns with a negative sign. | registered H1 | `XMOM-1/claude/results.json (monthly)` |
| ATT-1 H1 | When many traders watch a release, the first reaction overshoots (crowded positioning, dealer hedging) and part of it comes back over the next days. | registered H1 | `ATT-1/claude/trades.csv` |
| FLY-1 H1 | Curvature mispricing is corrected by slow arbitrage capital over weeks to months. | registered H1 | `FLY-1/claude/weeks.csv` |
| SEAS-1 H1 | Hedgers who are short gamma (option market makers, leveraged-ETF rebalancers, portfolio insurers) must trade with the day's move, much of it into the close. | registered H1 | `SEAS-1/seas1_days.csv (daily desk net per rule)` |
| SEP-1 H1 | markets discount the dots as conditional forecasts, so a fresh dot that sits away from the market is absorbed only partly on the day and the market keeps closing the gap over the next quarter. | registered H1 | `SEP-1/claude/events.csv` |
| MMOM-1 H1 | Durham's reading: slow-moving investors and term-premium dynamics make relative performance along the curve persist for months. | registered H1 | `MMOM-1/claude/months.csv` |
| INV-1 H1 | Primary dealers absorb the part of new coupon supply end investors do not take at auction. | registered H1 | `INV-1/claude/holds.csv` |
| POL-1 H1 | Uncertainty about fiscal policy raises the premium investors demand for holding duration and lowers expected short rates. | registered H1 | `POL-1/claude/results.json (h1_months)` |
| CARRY-1 H1 | Carry is the return if the curve does not move: yield over funding plus roll-down. | registered H1 | `CARRY-1/claude/weeks.csv` |
| OPX-1 H1 | If dealers are long gamma at a strike with large open interest, delta hedging sells rallies and buys dips around it, pulling the futures toward the strike into the 15:00 ET (14:00 CT) settlement that sets the expiring options' moneyness. | registered H1 | `OPX-1/claude/days.csv` |
| STIR-1 H3 | SR1 settles on the month's average SOFR, ZQ on the month's average EFFR, both with non-business days taking the last business day's rate. | registered H3 | `STIR-1/claude/trades.csv` |
| INTL-1 H1 | Global investors arbitrage slowly between sovereign markets. | registered H1 | `INTL-1/claude/weeks.csv` |
| HLW-1 H1 | Mortgage refinancing and extrapolating investors amplify the long end's response to short-rate news. | registered H1 | `HLW-1/claude/months.csv` |
| SPK-1 H2 | The Chair's speeches and testimony carry policy-path news as large as FOMC statements for 2-10 year yields. | registered H2 | `SPK-1/claude/events.csv` |
| TAIL-1 H1 | When investors price equity crash risk, they also demand safe assets and accept that bonds earn more later. | registered H1 | `TAIL-1/claude/results.json (months)` |
| ZQ-1 H1 | Fed funds futures are not pure forecasts: buyers (who receive the fixed rate) have earned a premium because the futures rate sat above the rate later realized. | registered H1 | `ZQ-1/claude/trades_h1.csv` |
| SEAS-3 H1 | Investors' risk aversion rises in autumn and falls in spring. | registered H1 | `SEAS-3/claude/holds.csv` |
| RREV-1 H2 | Long holders (asset managers) must sell the expiring contract and buy the next one in a known ten-session window. | registered H2 of the ROLL-2 registration | `ROLL-2/claude/rolls.csv` |
| STIR-1 H2 | SR1 settles on the month's average SOFR, ZQ on the month's average EFFR, both with non-business days taking the last business day's rate. | registered H2 | `STIR-1/claude/trades.csv` |
| PFD-1 H1 | A salient policy-rate surprise moves bond-fund investors with a lag. | registered H1 | `PFD-1/claude/events.csv` |
| STIR-1 H1 | SR1 settles on the month's average SOFR, ZQ on the month's average EFFR, both with non-business days taking the last business day's rate. | registered H1 | `STIR-1/claude/trades.csv` |
| CYCLE-1 H1 | Yields contain a persistent component tied to long-run inflation expectations and a transitory cycle that carries the risk premium. | registered H1 | `CYCLE-1/claude/results.json (months)` |
| TSM-1 H1 | The Fed moves gradually and investors under-forecast how far a cycle will go, so changes in the expected policy path are autocorrelated. | registered H1 | `TSM-1/claude/weeks.csv` |
| ATT-1 H2 | When many traders watch a release, the first reaction overshoots (crowded positioning, dealer hedging) and part of it comes back over the next days. | registered H2 | `ATT-1/claude/trades.csv` |

## Spent holdouts (reported, never used in admission)

| sleeve | sessions/active | mean | Sharpe | NW t |
|---|---:|---:|---:|---:|
| FOMC-1 H1 | 991/125 | +0.1117 | +0.76 | +1.51 |
| EOM-1 | 1121/210 | +0.0532 | +0.49 | +1.03 |
| OFI-1b | 643/224 | +0.0309 | +0.56 | +0.84 |
| SEAS-1b | 971/958 | -0.0339 | -0.91 | -1.62 |
| SEAS-2c | 964/957 | -0.0503 | -0.51 | -1.08 |
| FOMC-1 H1-ZT | 991/52 | +0.0744 | +0.73 | +1.46 |
| SEAS-1 H1 | 1006/960 | +0.0552 | +0.94 | +1.81 |
| SEAS-1c | 1006/260 | +0.0110 | +0.78 | +1.38 |
| EOM-1 ZF | 1121/210 | +0.0745 | +0.64 | +1.35 |
| AUC-1b | 597/109 | -0.0123 | -0.20 | -0.31 |

## Decision holdouts already run (published results; `failed` excludes, the rest reported only)

| sleeve | status | NW t (net) | verdict | source | note |
|---|---|---:|---|---|---|
| FOMC-1 H1 | passed | +1.22 | validated (thin; gate t >= 1.0) | HOLDOUTS.md #3; FOMC-1/FINAL.md | 31 meetings 2023-01..2026-10 |
| EOM-1 | watch | +0.88 | watch | HOLDOUTS.md #2; EOM-1/FINAL.md | net +0.94 bp of yield per month; gate: validated at t >= 1.0 |
| OFI-1b | watch | +0.84 | watch | HOLDOUTS.md #5; OFI-1/FINAL.md | net +0.031 bp a day; gate: net > 0 with t < 1.5 gives watch |
| AUC-1 | failed | -1.25 | rejected (family holdout) | HOLDOUTS.md #1; AUC-1/decision.json; COMBO-1/panel_report.md ('AUC-1b owns the released holdout') | the [auc1] holdout was released to AUC-1b, AUC-1's round-2 design on the same auctions (daily correlation 0.65 here), and failed; AUC-1's own H1 was never run on it. Judgement: treated as spent and failed (sensitivity reported) |
| SEAS-1b | failed | -1.76 | rejected | HOLDOUTS.md #4; SEAS-1/FINAL.md |  |
| SEAS-2c | failed | -1.08 | rejected | HOLDOUTS.md #6; SEAS-2/FINAL.md |  |
| EMR-1 H1 | failed | -0.69 | rejected | HOLDOUTS.md #9; EMR-1/FINAL.md | 44 month ends 2023-03..2026-10: net -0.597 bp a trade; long trades -1.350 |
| ONI-1 H1 | failed | -0.22 | rejected | HOLDOUTS.md #7; ONI-1/HOLDOUT.md | net -0.033 bp per trade, 172 trades, 2023-01..2026-11 |
| LIQ-1 H1 | failed | -0.22 | rejected (same trades as ONI-1) | HOLDOUTS.md #7; LIQ-1/decision.json | LIQ-1 H1 trades ONI-1's overnight trades filtered by the VIX ratio (daily correlation 0.95 here); ONI-1's holdout run, which contains them, failed |
| OPS-1 H1 | passed | +1.23 | validated (thin; gate t >= 1.0; ex-best-5 about 0) | OPS-1/holdout/REPORT.md; OPS-1/HOLDOUT.md | buyback holdout: net +0.139 bp per pair, 127 pairs on 137 days; without the five best days -0.003; 2025 negative |
| OPS-1 R1 | failed | -0.48 | rejected | OPS-1/holdout/REPORT.md; OPS-1/HOLDOUT.md | buyback holdout 2024-05..2026-11: net -0.058 bp per pair, 30 UB pairs |
| FOMC-1 H1-ZT | read | +1.13 | refinement, reported never deciding | FOMC-1/FINAL.md | 13 of 31 meetings traded; per scheduled meeting t 1.29 |
| SEAS-1 H1 | failed | -1.76 | rejected (family holdout) | HOLDOUTS.md #4; SEAS-1/FINAL.md | the [seas1] holdout was used by SEAS-1b, SEAS-1's follow-up design, and failed; H1 was rejected before the holdout and never run on it |
| SEAS-1c | read | +1.38 | not a candidate | HOLDOUTS.md #4a | exploratory re-read of the SEAS-1 holdout window, not an independent holdout |
| EOM-1 ZF | read | +1.22 | refinement, reported never deciding | EOM-1/FINAL.md | +1.41 bp of yield per month on the EOM-1 holdout; would pass EOM-1's gate t >= 1.0 |
| AUC-1b | failed | -1.25 | rejected | HOLDOUTS.md #1; AUC-1/FINAL.md | net -0.281 bp per auction, 109 auctions, 2024-08..2026-11 |

## Reconciliation and notes

- **ANN-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.4417, 265], "validation": [0.1602, 163]}, "published": {"development": [0.442, 265], "validation": [0.22, 162]}, "max_abs_diff": 0.0598}; decision.json gives validation only for Grok's study (162 events); this replay is Claude's (163 events), so the validation comparison is across studies
- **ATT-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.6622, 42], "validation": [-2.7177, 29]}, "published": {"development": [0.66, 42], "validation": [-2.72, 29]}, "max_abs_diff": 0.0023}
- **ATT-1 H2**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-2.7928, 35], "validation": [-0.965, 26]}}
- **AUC-2 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [1.0407, 96], "validation": [0.0059, 75]}, "published": {"development": [1.0407, 96], "validation": [0.0059, 75]}, "max_abs_diff": 0.0}
- **CARRY-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.0325, 447], "validation": [-0.701, 208]}, "published": {"development": [-0.033, 447], "validation": [-0.701, 208]}, "max_abs_diff": 0.0005}
- **TSM-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.4123, 443], "validation": [0.6498, 208]}, "published": {"development": [-0.412, 443], "validation": [0.65, 208]}, "max_abs_diff": 0.0003}
- **FLY-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.0859, 240], "validation": [-0.1402, 208]}, "published": {"development": [0.086, 240], "validation": [-0.14, 208]}, "max_abs_diff": 0.0002}
- **INTL-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.0849, 447], "validation": [0.693, 208]}, "published": {"development": [-0.085, 447], "validation": [0.693, 208]}, "max_abs_diff": 0.0001}
- **HLW-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.5981, 97], "validation": [0.2286, 48]}, "published": {"development": [-0.6, 97], "validation": [0.23, 48]}, "max_abs_diff": 0.0019}; 1 trade dates moved onto the CME session calendar
- **EMR-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [1.6986, 102], "validation": [1.6251, 50]}}
- **EQS-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.5208, 104], "validation": [0.6453, 47]}, "published": {"development": [0.521, 104], "validation": [0.645, 47]}, "max_abs_diff": 0.0003}; a book-month's P&L is booked at month end; months without exposure are flat; 83 trade dates moved onto the CME session calendar
- **INV-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.0085, 182], "validation": [-0.8031, 95]}, "published": {"development": [0.009, 182], "validation": [-0.803, 95]}, "max_abs_diff": 0.0005}
- **MMOM-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.0554, 90], "validation": [-3.4182, 48]}, "published": {"development": [0.0554, 90], "validation": [-3.4182, 48]}, "max_abs_diff": 0.0}
- **OPX-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.0422, 77], "validation": [-0.0369, 80]}, "published": {"development": [-0.0422, 77], "validation": [-0.0369, 80]}, "max_abs_diff": 0.0}
- **PFD-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-1.844, 61], "validation": [1.2142, 30]}, "published": {"development": [-1.844, 61], "validation": [1.214, 30]}, "max_abs_diff": 0.0002}
- **ROLL-2 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.0988, 102], "validation": [0.0736, 48]}, "published": {"development": [0.0988, 34], "validation": [0.0737, 16]}, "max_abs_diff": 0.0001}
- **RREV-1 H2**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.0965, 69], "validation": [-0.2567, 35]}, "published": {"development": [-0.0965, 69], "validation": [-0.2566, 35]}, "max_abs_diff": 0.0001}
- **SEAS-3 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-1.8277, 51], "validation": [-7.2408, 24]}, "published": {"development": [-1.8277, 51], "validation": [-7.2408, 24]}, "max_abs_diff": 0.0}
- **SEP-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.3051, 29], "validation": [-9.0913, 14]}, "published": {"development": [0.3048, 29], "validation": [-9.09, 14]}, "max_abs_diff": 0.0013}; validation coverage extended to the last validation exit 2022-12-13
- **SPK-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.1503, 78], "validation": [0.2099, 28]}, "published": {"development": [0.1503, 78], "validation": [0.21, 28]}, "max_abs_diff": 0.0001}
- **SPK-1 H2**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.2192, 82], "validation": [-0.0353, 30]}, "published": {"development": [-0.2192, 82], "validation": [-0.0353, 30]}, "max_abs_diff": 0.0}
- **STIR-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.3645, 54], "validation": [-0.4025, 24]}, "published": {"development": [-0.366, 54], "validation": [-0.402, 24]}, "max_abs_diff": 0.0015}; 23 trade dates moved onto the CME session calendar
- **STIR-1 H2**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.3006, 18], "validation": [-0.9414, 7]}}
- **STIR-1 H3**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.1995, 22], "validation": [-0.545, 10]}}
- **VOL-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [3.2018, 39], "validation": [2.2401, 17]}, "published": {"development": [3.2, 39], "validation": [2.24, 17]}, "max_abs_diff": 0.0018}
- **ZQ-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.7495, 97], "validation": [1.2851, 48]}, "published": {"development": [-0.75, 97], "validation": [1.29, 48]}, "max_abs_diff": 0.0049}; entry at the entry month's last session, exit at the contract month's last session; 64 trade dates moved onto the CME session calendar
- **ONI-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.1642, 387], "validation": [0.2093, 173]}, "published": {"development": [0.164, 387], "validation": [0.209, 173]}, "max_abs_diff": 0.0003}; holdout run 2026-12-06 (rejected); its trades are not committed per day, so no holdout_spent column
- **LIQ-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.2152, 387], "validation": [0.1907, 173]}}; net = VIX-state weight x ONI-1 unit net; its decision metric is the change against ONI-1
- **COI-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [2.6666, 103], "validation": [-6.3236, 47]}, "published": {"development": [2.667, 103], "validation": [-6.324, 47]}, "max_abs_diff": 0.0004}; 1 trade dates moved onto the CME session calendar
- **CYCLE-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-2.4869, 103], "validation": [3.3999, 47]}, "published": {"development": [-2.49, 103], "validation": [3.4, 47]}, "max_abs_diff": 0.0031}
- **POL-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-0.0107, 103], "validation": [-1.1737, 47]}, "published": {"development": [-0.011, 103], "validation": [-1.174, 47]}, "max_abs_diff": 0.0003}; 1 trade dates moved onto the CME session calendar
- **SUP-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [1.0126, 103], "validation": [2.479, 47]}, "published": {"development": [1.013, 103], "validation": [2.479, 47]}, "max_abs_diff": 0.0004}; 1 trade dates moved onto the CME session calendar
- **XMOM-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.7695, 91], "validation": [3.4704, 50]}, "published": {"development": [0.769, 91], "validation": [3.47, 50]}, "max_abs_diff": 0.0005}
- **VVR-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.9952, 89], "validation": [1.248, 48]}, "published": {"development": [0.995, 89], "validation": [1.248, 48]}, "max_abs_diff": 0.0002}; 39 trade dates moved onto the CME session calendar
- **TAIL-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [-1.1763, 90], "validation": [-4.7552, 47]}, "published": {"development": [-1.165, 90], "validation": [-4.74, 47]}, "max_abs_diff": 0.0152}; committed months carry gross only; net charges a full round trip each month (upper bound on cost)
- **REF-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [2.1805, 34], "validation": [-0.4178, 16]}}
- **OPS-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.1848, 532], "validation": [0.1155, 452]}, "published": {"development": [0.1848, 532], "validation": [0.1155, 452]}, "max_abs_diff": 0.0}
- **OPS-1 R1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.2543, 278], "validation": [0.2715, 129]}, "published": {"development": [0.2543, 278], "validation": [0.2715, 129]}, "max_abs_diff": 0.0}
- **FOMC-1 H2**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.8773, 26], "validation": [-0.2137, 31]}}
- **FOMC-1 H1-ZT**: per-trade net vs decision.json: {"replay_per_trade": {"development": [4.0512, 35], "validation": [2.8465, 10]}}
- **SEAS-1 H1**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.0093, 2102], "validation": [0.0149, 980]}}
- **SEAS-1c**: per-trade net vs decision.json: {"replay_per_trade": {"development": [0.0923, 185], "validation": [0.1642, 271]}}
- **EOM-1 ZF**: tick-v1 replay vs codex round2_refinement: {"replay": {"development": [3.0283, 103], "validation": [2.9552, 41]}, "published": {"development": [2.2395, 103], "validation": [2.1482, 41]}}; per-trade net vs decision.json: {"replay_per_trade": {"development": [3.1993, 103], "validation": [3.1241, 41]}}
- **AUC-1b**: tick-v1 replay vs Gemini round 2 (AUC-1b.md): {"replay": {"development": [0.346, 290], "validation": [0.3694, 248]}, "published": {"development": [0.382, 290], "validation": [0.347, null]}}; per-trade net vs decision.json: {"replay_per_trade": {"development": [0.4874, 290], "validation": [0.5002, 248]}}; AUC-1b.md: Claude's independent replay gave dev +0.346 / val +0.369 (5-year term convention differs)

## Skipped variants

| variant | signal | reason | published result |
|---|---|---|---|
| GK-112 H1 (`GK-112/H1/base`) | GK-112 | no committed per-trade H1 net at the desk cost; re-run not done | development -5.43 net per trade (t -3.86): cannot pass 'dev mean > 0' |
| OFI-1 H1 (`OFI-1/H1/base`) | OFI-1 | no committed per-day H1 output; re-run not done | H1 continuation rejected by all four studies (FINAL): development net < 0 |
| CRV-1 H1 (`CRV-1/H1/base`) | CRV-1 | only aggregate family cells committed; re-run of the intraday family not done | daily net -0.071 dev (t -2.58) / -0.054 val: fails 'dev mean > 0' |
| XA-1 H1 (`XA-1/H1/base`) | XA-1 | only aggregate family cells committed; re-run not done | daily net -0.218 dev (t -5.87): fails 'dev mean > 0' |
| SEAS-2 H1 (`SEAS-2/H1/hour-book`) | SEAS-2 | only hour-bucket aggregates committed; re-run not done | daily net -0.012 dev (t -0.23): fails 'dev mean > 0' |
| REB-1 H1 (`REB-1/H1/base`) | REB-1 | positions committed without the ZN 15:00 returns; re-run not done | +0.067 dev (t 0.63) / -0.055 val per day: fails 'dev NW t >= 1' and 'val mean > 0' |
| PRE-1 H1 (`PRE-1/H1/base`) | PRE-1 | no committed per-event output; re-run not done | +0.0237 dev / -0.0175 val per event: fails 'val mean > 0' |
| AUC-1 round-2 picks (Codex, Claude, Grok) (`AUC-1/R2/*`) | AUC-1 | not chosen: AUC-1b (Gemini's design) was the one frozen pick (AUC-1b.md) | see AUC-1b.md table |
| ATT-1 round-2 picks (`ATT-1/R2/*`) | ATT-1 | both picks fail validation (registry); round2.json holds aggregates only | registry: both round-2 picks fail validation |
| REB-1 round-2 picks (`REB-1/R2/*`) | REB-1 | both picks fail (registry); aggregates only | registry: both round-2 picks fail |
| XA-1 round-2 picks (`XA-1/R2/*`) | XA-1 | all four lose in validation (registry); aggregates only | registry: all four round-2 picks lose in validation |
| SEAS-2 ZN 18:00-19:00 lead (`SEAS-2/R2/zn-1800`) | SEAS-2 | a lead for a forward test only; chosen after validation t 3.8 was seen (registry) | development t 1.4-1.5 |
| EOM-1 single-proposal refinements (ZF 5d, ZB 3d) (`EOM-1/R2/*`) | EOM-1 | superseded by the merged ZF 3-day refinement (FINAL), which is in the ledger | FINAL: ZF 5d +3.77 t 5.0; ZB 3d +2.24 t 4.0 (price bps, development) |
| INTRA-1 (`INTRA-1/forecast`) | INTRA-1 | round 1 running; no frozen rule or results yet | none |
| COMBO-1 (`COMBO-1/*`) | COMBO-1 | a combination of other sleeves, not a sleeve | panel_report.md |
