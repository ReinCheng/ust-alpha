# INTRA-1 holdout A (2019-2022), run once

Run 2026-12-07T11:26:53Z at commit `7fbee0e3bfd84d392bbdb397983e738273987dde` by `holdout_intra1.py` (plan `HOLDOUT.md`, engine `claude/intra1.py` unchanged; model M2_iter=300 at both horizons). Money in multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); the cost itself is not written. Signs: a forecast > 0 predicts a price rise (long ZN).

## Decision

**rejected** (stage L2, use forecast-layer candidate): Amendment A1, IC without money: gates 1 and 4 pass while gate 2 or 3 fails on h30, h15; rejected as a stand-alone sleeve. Next: holdout B (2023-01-01..2026-11-20) once with the same code, gates 1 and 4 only; if B confirms, the frozen forecast may feed BOOK v2 netting and EXEC-1 timing (never a sleeve with its own risk); otherwise the forecast is closed.

| horizon (thresholds) | gate 1 IC | gate 2 daily net (RT) | gate 3 net/trade (RT) | gate 4 years IC > 0 |
|---|---|---|---|---|
| h30 primary | 0.0242 (t 2.84; needs 2) pass | -1.908 (NW t -1.27; needs 1.65) fail | -0.64 fail | 3 of 4 pass |
| h15 Holm first | 0.0221 (t 4.01; needs 2.24) pass | -2.960 (NW t -2.10; needs 1.96) fail | -0.66 fail | 3 of 4 pass |
| h30 Holm second, not tested (first failed) | 0.0242 (t 2.84; needs 2) pass | -1.908 (NW t -1.27; needs 1.65) fail | -0.64 fail | 3 of 4 pass |

Holm: one-sided gate-1 p h15 0.0000, h30 0.0023; order h15 then h30; pass h15 fail, h30 fail. Amendment A1 (gates 1 and 4 under the same Holm order): h15 pass, h30 pass. The h30 decision uses the primary row (unadjusted thresholds); h15 uses Holm.

## Reproduction of round 6 (hygiene off, development only, before any holdout row)

| h | chosen | pooled IC 2016-18 (t) | matrix hashes 2016-18 |
|---|---|---|---|
| 15 | M2_iter=300 | 0.0200 (3.29) | equal to `claude/results.json` |
| 30 | M2_iter=300 | 0.0233 (2.57) | equal to `claude/results.json` |

## Sessions and hygiene

Weekend rows removed from rolls: 6E 1, 6J 1, CL 1, ES 1, GC 1, NQ 1, ZB 1, ZF 1, ZN 1, ZT 1. Half days in the predicted years: 36 ZN sessions dropped (fixed list only 4, engine rule only 24, both 8); list-only dates: 2019-07-03, 2019-12-31, 2020-12-31, 2021-12-31. `days_to_me` (roll table against extract) differs on 0 kept sessions of the predicted years (0 in all years).

| year | sessions | roll | half day | coverage | kept |
|---|---|---|---|---|---|
| 2019 | 258 | 4 | 9 | 0 | 245 |
| 2020 | 259 | 4 | 11 | 0 | 244 |
| 2021 | 259 | 4 | 9 | 0 | 246 |
| 2022 | 258 | 4 | 7 | 0 | 247 |

## Horizon 30 minutes, reported beside the decision

IC 0.0242 (se 0.0085, t 2.84, n 70704, sessions 982); by year 2019 0.0343 (t 2.19), 2020 0.0523 (t 3.37), 2021 0.0374 (t 2.40), 2022 -0.0194 (t -1.13); year-demeaned (diagnostic) 0.0193. Tuning IC 2016-2018 with hygiene 0.0247 (t 2.69).

| rule | trades | trades/day | hit (gross) | gross/trade | net/trade | daily net mean | NW t | best day | worst day | mean without 5 best days | one bar later net/trade |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 2935 | 2.99 | 0.471 | 0.36 | -0.64 | -1.908 | -1.27 | 356.0 | -266.5 | -3.183 | -0.78 |
| stress (two round trips) | 2935 | 2.99 | 0.471 | 0.36 | -1.64 | -4.897 | -3.18 | 346.0 | -274.5 | -6.146 | -1.78 |
| secondary abs(f) >= 3 RT | 1613 | 1.64 | 0.474 | -0.04 | -1.04 | -1.704 | -1.33 | 372.5 | -274.1 | -2.933 | -1.09 |

Primary rule: 5.98 orders a day at USD 3k DV01; long share 0.62; correlation of daily P&L with ZN's own daily return 0.071; hit rate net 0.471; worst day 2020-03-06, best day 2020-03-12.

| year | trades | net/trade | daily net mean | NW t |
|---|---|---|---|---|
| 2019 | 524 | 0.32 | 0.680 | 0.31 |
| 2020 | 725 | 0.83 | 2.477 | 1.00 |
| 2021 | 439 | 0.34 | 0.609 | 0.38 |
| 2022 | 1247 | -2.24 | -11.314 | -2.55 |

| hour NY | trades | gross/trade | net sum |
|---|---|---|---|
| 8 | 215 | 0.11 | -191.3 |
| 9 | 472 | -0.00 | -472.6 |
| 10 | 536 | -1.34 | -1251.7 |
| 11 | 453 | 1.22 | 99.2 |
| 12 | 507 | 1.19 | 97.6 |
| 13 | 563 | 0.77 | -128.1 |
| 14 | 189 | 0.86 | -27.0 |

| decile | n | forecast mean bp | realised mean bp (t) |
|---|---|---|---|
| 1 | 7071 | -0.1707 | -0.0406 (-2.32) |
| 2 | 7070 | -0.0575 | -0.0077 (-0.65) |
| 3 | 7070 | -0.0268 | -0.0262 (-2.51) |
| 4 | 7071 | -0.0085 | -0.0193 (-1.89) |
| 5 | 7070 | 0.0068 | -0.0369 (-3.52) |
| 6 | 7070 | 0.0215 | -0.0103 (-0.96) |
| 7 | 7071 | 0.0377 | -0.0229 (-1.98) |
| 8 | 7070 | 0.0578 | 0.0246 (2.05) |
| 9 | 7070 | 0.0870 | 0.0333 (2.55) |
| 10 | 7071 | 0.1605 | 0.0052 (0.31) |

## Horizon 15 minutes, reported beside the decision

IC 0.0221 (se 0.0055, t 4.01, n 70704, sessions 982); by year 2019 0.0241 (t 2.51), 2020 0.0337 (t 3.27), 2021 0.0402 (t 4.14), 2022 -0.0054 (t -0.45); year-demeaned (diagnostic) 0.0206. Tuning IC 2016-2018 with hygiene 0.0220 (t 3.56).

| rule | trades | trades/day | hit (gross) | gross/trade | net/trade | daily net mean | NW t | best day | worst day | mean without 5 best days | one bar later net/trade |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 4412 | 4.49 | 0.463 | 0.34 | -0.66 | -2.960 | -2.10 | 239.6 | -336.0 | -3.958 | -0.67 |
| stress (two round trips) | 4412 | 4.49 | 0.463 | 0.34 | -1.66 | -7.453 | -5.04 | 227.6 | -350.0 | -8.414 | -1.67 |
| secondary abs(f) >= 3 RT | 545 | 0.55 | 0.484 | 0.65 | -0.35 | -0.192 | -0.30 | 174.3 | -169.3 | -0.891 | -0.80 |

Primary rule: 8.99 orders a day at USD 3k DV01; long share 0.61; correlation of daily P&L with ZN's own daily return 0.101; hit rate net 0.463; worst day 2022-10-13, best day 2020-03-11.

| year | trades | net/trade | daily net mean | NW t |
|---|---|---|---|---|
| 2019 | 731 | 0.29 | 0.868 | 0.60 |
| 2020 | 1088 | 0.16 | 0.723 | 0.24 |
| 2021 | 638 | 0.50 | 1.293 | 0.94 |
| 2022 | 1955 | -1.85 | -14.629 | -3.84 |

| hour NY | trades | gross/trade | net sum |
|---|---|---|---|
| 8 | 352 | 1.64 | 223.5 |
| 9 | 798 | -0.53 | -1218.3 |
| 10 | 940 | -0.65 | -1554.1 |
| 11 | 710 | 0.99 | -9.0 |
| 12 | 600 | 1.21 | 128.5 |
| 13 | 742 | 0.64 | -263.7 |
| 14 | 270 | 0.21 | -213.3 |

| decile | n | forecast mean bp | realised mean bp (t) |
|---|---|---|---|
| 1 | 7071 | -0.0894 | -0.0283 (-2.29) |
| 2 | 7070 | -0.0316 | -0.0031 (-0.36) |
| 3 | 7070 | -0.0150 | -0.0158 (-2.13) |
| 4 | 7071 | -0.0053 | -0.0142 (-2.00) |
| 5 | 7070 | 0.0028 | -0.0106 (-1.50) |
| 6 | 7070 | 0.0107 | -0.0082 (-1.11) |
| 7 | 7071 | 0.0196 | 0.0136 (1.62) |
| 8 | 7070 | 0.0312 | 0.0108 (1.24) |
| 9 | 7070 | 0.0483 | 0.0021 (0.22) |
| 10 | 7071 | 0.0963 | 0.0040 (0.33) |

## Block F (options; secondary, never decides)

| h | IC with F (t) | IC with F less without (t) | net/trade with F | daily NW t |
|---|---|---|---|---|
| 30 | 0.0243 (3.02) | 0.0001 (0.04) | -0.80 | -1.34 |
| 15 | 0.0204 (3.52) | -0.0016 (-0.66) | -0.70 | -1.91 |

## Replication on ZF and ZB (frozen pipeline; own round trips; never decides)

| root | h | IC (t) | IC by year | trades | net/trade | daily net mean | NW t |
|---|---|---|---|---|---|---|---|
| ZF | 15 | 0.0237 (4.01) | 0.0277 / 0.0365 / 0.0410 / 0.0033 | 4334 | -0.16 | -0.698 | -0.42 |
| ZF | 30 | 0.0282 (3.12) | 0.0330 / 0.0515 / 0.0641 / -0.0105 | 2758 | -0.07 | -0.190 | -0.10 |
| ZB | 15 | 0.0210 (3.35) | 0.0321 / 0.0258 / 0.0422 / -0.0108 | 4483 | -0.93 | -4.253 | -2.36 |
| ZB | 30 | 0.0191 (2.19) | 0.0187 / 0.0400 / 0.0451 / -0.0253 | 2832 | -0.53 | -1.549 | -0.64 |

## Correlation of daily net P&L with the book streams

| h | stream | common sessions | both traded | all common | stream active days | INTRA-1 trading days |
|---|---|---|---|---|---|---|
| 15 | EOM-1 ZF | 982 | 149 | 0.015 | 0.026 | 0.016 |
| 15 | OPS-1 H1 | 982 | 425 | -0.026 | -0.072 | -0.027 |
| 15 | FOMC-1 H1 | 982 | 113 | 0.038 | 0.111 | 0.039 |
| 30 | EOM-1 ZF | 982 | 140 | 0.020 | 0.025 | 0.021 |
| 30 | OPS-1 H1 | 982 | 391 | -0.053 | -0.118 | -0.056 |
| 30 | FOMC-1 H1 | 982 | 109 | 0.051 | 0.148 | 0.052 |

## Codex build on the same extract (a check only; never deciding)

Codex kept 3073 ZN sessions (the fixed half-day list removed 14 after its own screen).

| h | IC (t) | Claude IC | common sessions | only Codex | only Claude | forecast correlation | max abs difference (bp) |
|---|---|---|---|---|---|---|---|
| 30 | 0.0265 (3.14) | 0.0242 | 982 | 0 | 0 | 0.987388 | 0.097011 |
| 15 | 0.0229 (4.09) | 0.0221 | 982 | 0 | 0 | 0.990078 | 0.067736 |

## Provenance

- `holdout_intra1.py` SHA-256 `31b4bcad587e47f61b7dbb1fcc13c161c8de4056051b36d94c3ca585a043ebc9`
- `claude/intra1.py` SHA-256 `aa88945ed6637463fb2e470082f6ea38cdde1facd1927eb705a257db1bd8b9bf`
- `HOLDOUT.md` SHA-256 `575c58f364ceb3ad47b2ab4c6b5744e72d5cb496a0c10e4a72866fb211c52ae2`
- `README.md` SHA-256 `b70e42b43dbc34306b8f6cf2a8bbf2d67525ba3742351f5c064bf68f90f9408d`
- `codex/intra1.py` SHA-256 `13e966290340c93d7cba1ea77371aa39450cfda41370ba18d8b0ba776646e98a`
- `claude/results.json` SHA-256 `810b33258a1a505145d3b15d93a50a3969ebbf8212c08c79efbe19c297fab5af`
- `scripts/study_extract_intra1_holdout.py` SHA-256 `79b794cef1c888b5355507eff6612bd6b878e124058d5ce05bd8990d9aed92c1`
- `extract MANIFEST.json` SHA-256 `c1236890b81c76962e6bc080c7997039783a88e5937ee8a3fd3699fa94fa46bf`
- `ref rolls_volume.parquet` SHA-256 `b4006c5f65abb3747b1ed9f48b2c920d5702bb8276ea31ed7ee844c6d1697785`
- `book daily_streams.parquet` SHA-256 `f76527e87f9da8d880c9a7538afe23c3250a67ccb0d579d4a1b832d53391f3bd`
