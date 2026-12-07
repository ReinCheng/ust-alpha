# INTRA-2 holdout A (2019-2022), run once

Run 2026-12-07T10:58:23Z at commit `900a024e269fbfcce49242c5ff91d5ec2542c2d6` by `holdout_intra2.py` (plan `HOLDOUT.md`, engine `claude/intra2.py` unchanged). Money in multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); the cost itself is not written. Signs: a forecast > 0 predicts a yield rise (short ZN).

## Decision

**rejected** (stage L2): gate 1 fails on both horizons: the result goes to the website as the efficiency finding for event minutes.

| horizon (thresholds) | gate 1 IC | gate 2 event-day net (RT) | gate 3 net/trade (RT) | gate 4 years IC > 0 | gate 5 IC vs M0 |
|---|---|---|---|---|---|
| h30 primary | 0.024 (t 0.55; needs 2) fail | 0.248 (NW t 0.26; needs 1.65) fail | 0.42 fail | 2 of 4 fail | 0.024 vs M0 -0.042 pass |
| h30 Holm first | 0.024 (t 0.55; needs 2.24) fail | 0.248 (NW t 0.26; needs 1.96) fail | 0.42 fail | 2 of 4 fail | 0.024 vs M0 -0.042 pass |
| h15 Holm second, not tested (first failed) | 0.018 (t 0.36; needs 2) fail | 0.593 (NW t 0.77; needs 1.65) fail | 0.96 pass | 3 of 4 pass | 0.018 vs M0 -0.032 pass |

Holm: one-sided gate-1 p h30 0.2911, h15 0.3588; order h30 then h15; pass h30 fail, h15 fail. The h30 decision uses the primary row (unadjusted thresholds); h15 uses Holm.

## Events and hygiene

| year | BLS kept / cand. | auction kept / cand. | FOMC kept / cand. | drops |
|---|---|---|---|---|
| 2010 | 29 / 29 | 42 / 42 | 5 / 5 | - |
| 2011 | 52 / 52 | 71 / 71 | 8 / 8 | - |
| 2012 | 50 / 52 | 68 / 68 | 8 / 8 | half_day 1, zn_roll_day 1 |
| 2013 | 52 / 52 | 68 / 69 | 8 / 8 | missing_zn_bar 1 |
| 2014 | 50 / 52 | 67 / 69 | 8 / 8 | missing_zn_bar 2, half_day 1, no_zn_session 1 |
| 2015 | 51 / 52 | 70 / 70 | 8 / 8 | half_day 1 |
| 2016 | 52 / 52 | 66 / 67 | 8 / 8 | missing_zn_bar 1 |
| 2017 | 51 / 52 | 67 / 67 | 8 / 8 | no_zn_session 1 |
| 2018 | 51 / 52 | 68 / 68 | 8 / 8 | zn_roll_day 1 |
| 2019 | 52 / 52 | 67 / 67 | 8 / 8 | - |
| 2020 | 51 / 52 | 74 / 75 | 7 / 7 | half_day 1, no_zn_session 1 |
| 2021 | 51 / 52 | 79 / 79 | 8 / 8 | half_day 1 |
| 2022 | 52 / 52 | 79 / 79 | 8 / 8 | - |

Weekend rows removed from rolls: 6E 1, 6J 1, CL 1, ES 1, GC 1, NQ 1, ZB 1, ZF 1, ZN 1, ZT 1. Half days in 2019-2022: 2 events dropped (fixed list only 0, observed bars only 1, both 1); by list rule good_friday 1.

## Horizon 30 minutes (c = 0.01), reported beside the decision

IC 0.024 (t 0.55, n 536, weeks 193); M0 -0.042 (t -0.88); full minus M0 0.066.

| rule | trades | trades/yr | hit (gross) | gross/trade | net/trade | event-day net mean | NW t | best day | worst day | mean without 5 best days |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 274 | 68.5 | 0.500 | 1.42 | 0.42 | 0.248 | 0.26 | 118.5 | -125.9 | -0.743 |
| stress cost x2 | 274 | 68.5 | 0.500 | 1.42 | -0.58 | -0.339 | -0.35 | 117.5 | -126.9 | -1.323 |
| secondary abs(f) >= 3 RT | 334 | 83.5 | 0.536 | 2.08 | 1.08 | 0.773 | 0.76 | 118.5 | -125.9 | -0.213 |
| M0 primary | 237 | 59.2 | 0.506 | -0.20 | -1.20 | -0.608 | -0.67 | 74.2 | -125.9 | -1.305 |

| slice | IC (t) | n | trades | gross/trade | net/trade | event-day net mean | NW t |
|---|---|---|---|---|---|---|---|
| bls | 0.006 (0.08) | 206 | 99 | -0.97 | -1.97 | -0.945 | -0.52 |
| auction | -0.056 (-0.99) | 299 | 150 | 2.80 | 1.80 | 0.904 | 1.24 |
| fomc | 0.127 (0.65) | 31 | 25 | 2.60 | 1.60 | 1.291 | 0.34 |
| 2019 | -0.021 (-0.29) | 127 | 61 | 3.10 | 2.10 | 1.154 | 0.98 |
| 2020 | 0.165 (2.01) | 132 | 58 | 3.46 | 2.46 | 1.208 | 1.37 |
| 2021 | 0.113 (1.27) | 138 | 72 | 0.44 | -0.56 | -0.336 | -0.18 |
| 2022 | -0.036 (-0.39) | 139 | 83 | -0.38 | -1.38 | -0.969 | -0.33 |

| quintile | n | forecast mean bp | realised mean bp (se) |
|---|---|---|---|
| Q1 | 108 | -0.676 | -0.053 (0.165) |
| Q2 | 107 | -0.254 | -0.085 (0.081) |
| Q3 | 107 | -0.149 | -0.142 (0.082) |
| Q4 | 107 | -0.012 | -0.139 (0.130) |
| Q5 | 107 | 0.407 | 0.065 (0.188) |

Coefficients (z-scored inputs; top 8 by abs value in the last fit; all in `results.json`):

| input | fit 2019 (n 1094) | fit 2020 (n 1221) | fit 2021 (n 1353) | fit 2022 (n 1491) |
|---|---|---|---|---|
| rx_ZF | 0.4191 | 0.4703 | 0.4394 | 0.3898 |
| rx_ZN | -0.2861 | -0.2899 | -0.2798 | -0.2941 |
| rx_ZT | -0.1428 | -0.2189 | -0.1940 | -0.1932 |
| rx_ZN_x_bls | 0.1353 | 0.1452 | 0.1345 | 0.1732 |
| twist_TB | 0.1426 | 0.1607 | 0.1553 | 0.1725 |
| rx_ZN_x_auction | 0.1007 | 0.1042 | 0.0965 | 0.1131 |
| rx_GC | 0.1113 | 0.0931 | 0.0917 | 0.0926 |
| rx_ES | 0.0449 | 0.0426 | 0.0504 | -0.0854 |
| intercept | -0.1069 | -0.1153 | -0.1149 | -0.1132 |

## Horizon 15 minutes (c = 0.001), reported beside the decision

IC 0.018 (t 0.36, n 536, weeks 193); M0 -0.032 (t -0.67); full minus M0 0.050.

| rule | trades | trades/yr | hit (gross) | gross/trade | net/trade | event-day net mean | NW t | best day | worst day | mean without 5 best days |
|---|---|---|---|---|---|---|---|---|---|---|
| primary | 287 | 71.8 | 0.491 | 1.96 | 0.96 | 0.593 | 0.77 | 113.8 | -82.5 | -0.252 |
| stress cost x2 | 287 | 71.8 | 0.491 | 1.96 | -0.04 | -0.022 | -0.03 | 112.8 | -83.5 | -0.863 |
| secondary abs(f) >= 3 RT | 251 | 62.8 | 0.502 | 2.30 | 1.30 | 0.697 | 1.02 | 97.9 | -82.5 | -0.011 |
| M0 primary | 239 | 59.8 | 0.510 | 1.31 | 0.31 | 0.157 | 0.21 | 129.0 | -115.8 | -0.610 |

| slice | IC (t) | n | trades | gross/trade | net/trade | event-day net mean | NW t |
|---|---|---|---|---|---|---|---|
| bls | -0.015 (-0.22) | 206 | 83 | 0.38 | -0.62 | -0.252 | -0.24 |
| auction | -0.026 (-0.43) | 299 | 177 | 1.67 | 0.67 | 0.399 | 0.78 |
| fomc | 0.122 (0.58) | 31 | 27 | 8.75 | 7.75 | 6.750 | 2.22 |
| 2019 | -0.153 (-1.47) | 127 | 62 | -0.52 | -1.52 | -0.850 | -0.67 |
| 2020 | 0.102 (1.01) | 132 | 64 | 1.20 | 0.20 | 0.111 | 0.11 |
| 2021 | 0.181 (2.11) | 138 | 78 | 2.70 | 1.70 | 1.102 | 0.91 |
| 2022 | 0.019 (0.19) | 139 | 83 | 3.72 | 2.72 | 1.913 | 0.86 |

| quintile | n | forecast mean bp | realised mean bp (se) |
|---|---|---|---|
| Q1 | 108 | -0.520 | -0.229 (0.090) |
| Q2 | 107 | -0.185 | -0.050 (0.068) |
| Q3 | 107 | -0.125 | 0.019 (0.061) |
| Q4 | 107 | -0.033 | -0.264 (0.123) |
| Q5 | 107 | 0.228 | 0.038 (0.171) |

Coefficients (z-scored inputs; top 8 by abs value in the last fit; all in `results.json`):

| input | fit 2019 (n 1094) | fit 2020 (n 1221) | fit 2021 (n 1353) | fit 2022 (n 1491) |
|---|---|---|---|---|
| rx_ZF | 0.4274 | 0.4835 | 0.4223 | 0.3793 |
| rx_ZT | -0.1459 | -0.2220 | -0.2197 | -0.2207 |
| rx_ZN | -0.0933 | -0.1821 | -0.2151 | -0.2153 |
| twist_TB | 0.0600 | 0.1005 | 0.1180 | 0.1303 |
| rx_NQ | -0.0551 | -0.0543 | -0.0061 | 0.1189 |
| rx_ES | 0.0877 | 0.0762 | 0.0047 | -0.1114 |
| rx_6J | -0.1459 | -0.1215 | -0.0962 | -0.1051 |
| rx_6E | 0.0518 | 0.0495 | 0.0635 | 0.0799 |
| intercept | -0.0845 | -0.0945 | -0.0957 | -0.0910 |

## Replication on ZF and ZB (frozen pipeline; own round trips)

| root | h | IC (t) | M0 IC (t) | IC by year | trades | net/trade | event-day net | NW t |
|---|---|---|---|---|---|---|---|---|
| ZF | 15 | 0.026 (0.54) | -0.018 (-0.38) | -0.088 / 0.110 / 0.151 / -0.001 | 252 | 0.85 | 0.460 | 0.46 |
| ZF | 30 | 0.050 (1.16) | -0.046 (-0.95) | 0.074 / 0.134 / 0.161 / -0.013 | 270 | 2.88 | 1.673 | 1.22 |
| ZB | 15 | 0.072 (1.34) | -0.033 (-0.72) | -0.036 / 0.123 / 0.210 / 0.034 | 283 | 0.60 | 0.366 | 0.27 |
| ZB | 30 | 0.080 (1.65) | -0.009 (-0.20) | -0.028 / 0.230 / 0.157 / 0.031 | 271 | 5.16 | 3.028 | 2.08 |

## Correlation of event-day net P&L with the FOMC-1 and AUC-1 sleeves (2019-2022)

| h | sleeve | sessions | INTRA-2 event days | both traded | all sessions | sleeve active days | INTRA-2 event days |
|---|---|---|---|---|---|---|---|
| 15 | FOMC-1 | 1034 | 467 | 48 | 0.014 | 0.014 | 0.020 |
| 15 | AUC-1 | 1031 | 467 | 131 | 0.071 | 0.123 | 0.070 |
| 30 | FOMC-1 | 1034 | 467 | 45 | 0.020 | 0.048 | 0.030 |
| 30 | AUC-1 | 1031 | 467 | 122 | 0.021 | 0.024 | 0.021 |

## Codex build on the same extract (a check only; never deciding)

Codex kept 1630 events (fixed half-day list removed 1 after its own rules).

| h | c | n | IC (t) | common with Claude | only Codex | only Claude | max abs forecast difference (bp) |
|---|---|---|---|---|---|---|---|
| 30 | 0.01 | 536 | 0.024 (0.55) | 536 | 0 | 0 | 0.000000 |
| 15 | 0.001 | 536 | 0.018 (0.36) | 536 | 0 | 0 | 0.000000 |

## Provenance

- `holdout_intra2.py` SHA-256 `df9b2fb162eff092e8f62229905b3be453cdc3a5a2b8b3b0e0e6a23df7c5d4b8`
- `claude/intra2.py` SHA-256 `4d858f5db058d6c09f6ab4563063ed9468190747fde9ea8baf676dd3b0194219`
- `codex/intra2.py` SHA-256 `cdbf74b29961f71c43bf6ce77b2d62aed74937b5825b6494234968f3a5075c68`
- `HOLDOUT.md` SHA-256 `01abe32692c991ffe86b68ce85f02281a465b9592a95bae9a721da99e0708804`
- `scripts/study_extract_intra2_holdout.py` SHA-256 `a3f0f6ca17e321b2292a85399483a00982c5405491192f6479b5651d1384ab81`
- `extract MANIFEST.json` SHA-256 `30ea3e7f339547aea4954d1d5c21d6f95e024be5e94b01c9290ae6310f1baad3`
- `book daily_streams.parquet` SHA-256 `f76527e87f9da8d880c9a7538afe23c3250a67ccb0d579d4a1b832d53391f3bd`
