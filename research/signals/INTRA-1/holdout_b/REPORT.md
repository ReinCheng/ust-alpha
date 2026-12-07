# INTRA-1 holdout B (2023-01-01..2026-11-20), run once

Run 2026-12-07T11:50:25Z at commit `0ac3329ac1883a7b59a7980417929a4ea0413d84` by `holdout_intra1.py` (plan `HOLDOUT_B.md` with `HOLDOUT.md`, engine `claude/intra1.py` unchanged; model M2_iter=300 at both horizons, fitted each January on every kept session from 2010-06-07). 2026 runs to 2026-11-20. Money in multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT); the cost itself is not written. Signs: a forecast > 0 predicts a price rise (long ZN).

## Decision (Amendment A1: gates 1 and 4 only)

**rejected** (stage closed, use none): Amendment A1 on holdout B: gates 1 and 4 do not confirm on either horizon; INTRA-1 is closed. Next: publish the efficiency finding for intraday ZN with both holdouts.

| horizon (thresholds) | gate 1 IC | gate 4 years IC > 0 (IC by year) | decision |
|---|---|---|---|
| h30 primary (unadjusted) | 0.0069 (t 0.78; needs 2) fail | 2 of 4 (2023 0.0309, 2024 -0.0037, 2025 0.0277, 2026 -0.0416) fail | not confirmed |
| h15 Holm first | 0.0074 (t 1.27; needs 2.24) fail | 3 of 4 (2023 0.0173, 2024 0.0040, 2025 0.0229, 2026 -0.0197) pass | not confirmed |

Holm order (smaller one-sided gate-1 p first): h15 p 0.1021, h30 p 0.2182; h15 first at t >= 2.24, h30 at t >= 2 only if the first confirms. Gates 1 and 4 under that order: h15 fail, h30 fail. The h30 decision uses its own unadjusted gate 1 (t >= 2.0).

### Gates 2 and 3 (reported only; they never decide on holdout B)

| horizon (thresholds) | gate 1 IC | gate 2 daily net (RT) | gate 3 net/trade (RT) | gate 4 years IC > 0 |
|---|---|---|---|---|
| h30 primary | 0.0069 (t 0.78; needs 2) fail | -1.260 (NW t -0.98; needs 1.65) fail | -0.52 fail | 2 of 4 fail |
| h15 Holm first | 0.0074 (t 1.27; needs 2.24) fail | -2.282 (NW t -1.75; needs 1.96) fail | -0.55 fail | 3 of 4 pass |

## Reproduction of round 6 (hygiene off, development only, before any holdout row)

| h | chosen | pooled IC 2016-18 (t) | matrix hashes 2016-18 |
|---|---|---|---|
| 15 | M2_iter=300 | 0.0200 (3.29) | equal to `claude/results.json` |
| 30 | M2_iter=300 | 0.0233 (2.57) | equal to `claude/results.json` |

## Sessions and hygiene

Weekend rows removed from rolls: 6E 1, 6J 1, CL 1, ES 1, GC 1, NQ 1, ZB 1, ZF 1, ZN 1, ZT 1. Half days in the predicted years: 40 ZN sessions dropped (fixed list only 5, engine rule only 27, both 8); list-only dates: 2023-07-03, 2024-07-03, 2024-12-31, 2025-07-03, 2025-12-31. `days_to_me` (roll table against extract) differs on 15 kept sessions of the predicted years (15 in all years).

| year | sessions | roll | half day | coverage | kept |
|---|---|---|---|---|---|
| 2023 | 258 | 4 | 10 | 0 | 244 |
| 2024 | 259 | 4 | 11 | 0 | 244 |
| 2025 | 258 | 4 | 12 | 0 | 242 |
| 2026 | 231 | 3 | 7 | 0 | 221 |

## Horizon 30 minutes, reported beside the decision

IC 0.0069 (se 0.0089, t 0.78, n 68472, sessions 951); by year 2023 0.0309 (t 1.98), 2024 -0.0037 (t -0.23), 2025 0.0277 (t 1.55), 2026 -0.0416 (t -2.29); year-demeaned (diagnostic) 0.0071. Tuning IC 2016-2018 with hygiene 0.0247 (t 2.69).

| rule | trades | trades/day | hit (gross) | gross/trade | net/trade | daily net mean | NW t | best day | worst day | mean without 5 best days | one bar later net/trade |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 2316 | 2.44 | 0.475 | 0.48 | -0.52 | -1.260 | -0.98 | 211.7 | -221.3 | -2.101 | -0.48 |
| stress (two round trips) | 2316 | 2.44 | 0.475 | 0.48 | -1.52 | -3.696 | -2.86 | 201.7 | -232.3 | -4.518 | -1.48 |
| secondary abs(f) >= 3 RT | 929 | 0.98 | 0.497 | 0.81 | -0.19 | -0.181 | -0.18 | 211.7 | -198.4 | -1.011 | -0.55 |

Primary rule: 4.87 orders a day at USD 3k DV01; long share 0.48; correlation of daily P&L with ZN's own daily return 0.025; hit rate net 0.475; worst day 2023-03-15, best day 2025-04-07.

| year | trades | net/trade | daily net mean | NW t |
|---|---|---|---|---|
| 2023 | 881 | -0.03 | -0.121 | -0.04 |
| 2024 | 555 | 0.68 | 1.553 | 0.80 |
| 2025 | 453 | 0.39 | 0.726 | 0.34 |
| 2026 | 427 | -4.04 | -7.800 | -3.30 |

| hour NY | trades | gross/trade | net sum |
|---|---|---|---|
| 8 | 264 | 0.34 | -173.1 |
| 9 | 419 | 2.92 | 803.4 |
| 10 | 391 | -0.89 | -740.7 |
| 11 | 316 | 1.88 | 279.4 |
| 12 | 399 | -0.73 | -691.3 |
| 13 | 399 | -0.69 | -672.5 |
| 14 | 128 | 0.97 | -3.8 |

| decile | n | forecast mean bp | realised mean bp (t) |
|---|---|---|---|
| 1 | 6848 | -0.1498 | -0.0532 (-3.06) |
| 2 | 6847 | -0.0607 | -0.0081 (-0.63) |
| 3 | 6847 | -0.0351 | 0.0166 (1.32) |
| 4 | 6847 | -0.0194 | -0.0222 (-1.81) |
| 5 | 6847 | -0.0073 | -0.0178 (-1.47) |
| 6 | 6847 | 0.0039 | -0.0195 (-1.59) |
| 7 | 6847 | 0.0162 | -0.0212 (-1.71) |
| 8 | 6847 | 0.0311 | -0.0032 (-0.24) |
| 9 | 6847 | 0.0537 | 0.0029 (0.20) |
| 10 | 6848 | 0.1145 | 0.0199 (1.17) |

## Horizon 15 minutes, reported beside the decision

IC 0.0074 (se 0.0058, t 1.27, n 68472, sessions 951); by year 2023 0.0173 (t 1.49), 2024 0.0040 (t 0.42), 2025 0.0229 (t 2.08), 2026 -0.0197 (t -1.72); year-demeaned (diagnostic) 0.0077. Tuning IC 2016-2018 with hygiene 0.0220 (t 3.56).

| rule | trades | trades/day | hit (gross) | gross/trade | net/trade | daily net mean | NW t | best day | worst day | mean without 5 best days | one bar later net/trade |
|---|---|---|---|---|---|---|---|---|---|---|---|
| primary | 3953 | 4.16 | 0.449 | 0.45 | -0.55 | -2.282 | -1.75 | 226.6 | -285.3 | -3.312 | -0.91 |
| stress (two round trips) | 3953 | 4.16 | 0.449 | 0.45 | -1.55 | -6.438 | -4.86 | 212.6 | -300.3 | -7.425 | -1.91 |
| secondary abs(f) >= 3 RT | 350 | 0.37 | 0.480 | 1.30 | 0.30 | 0.110 | 0.19 | 245.6 | -117.3 | -0.737 | 1.45 |

Primary rule: 8.31 orders a day at USD 3k DV01; long share 0.45; correlation of daily P&L with ZN's own daily return 0.021; hit rate net 0.449; worst day 2025-04-11, best day 2023-03-16.

| year | trades | net/trade | daily net mean | NW t |
|---|---|---|---|---|
| 2023 | 1550 | -0.06 | -0.398 | -0.11 |
| 2024 | 925 | -0.60 | -2.291 | -1.25 |
| 2025 | 766 | -0.32 | -1.011 | -0.42 |
| 2026 | 712 | -1.78 | -5.742 | -2.96 |

| hour NY | trades | gross/trade | net sum |
|---|---|---|---|
| 8 | 447 | -0.80 | -802.6 |
| 9 | 804 | -0.00 | -805.6 |
| 10 | 737 | 0.84 | -119.5 |
| 11 | 563 | 1.58 | 324.2 |
| 12 | 505 | 0.14 | -433.5 |
| 13 | 652 | 0.26 | -483.7 |
| 14 | 245 | 1.62 | 150.8 |

| decile | n | forecast mean bp | realised mean bp (t) |
|---|---|---|---|
| 1 | 6848 | -0.0860 | -0.0342 (-2.60) |
| 2 | 6847 | -0.0355 | 0.0044 (0.43) |
| 3 | 6847 | -0.0200 | -0.0121 (-1.38) |
| 4 | 6847 | -0.0110 | 0.0070 (0.81) |
| 5 | 6847 | -0.0040 | -0.0160 (-1.92) |
| 6 | 6847 | 0.0025 | -0.0059 (-0.70) |
| 7 | 6847 | 0.0095 | -0.0037 (-0.40) |
| 8 | 6847 | 0.0182 | -0.0004 (-0.05) |
| 9 | 6847 | 0.0316 | 0.0039 (0.37) |
| 10 | 6848 | 0.0738 | -0.0005 (-0.04) |

## Block F (options; secondary, never decides)

| h | IC with F (t) | IC with F less without (t) | net/trade with F | daily NW t |
|---|---|---|---|---|
| 30 | 0.0024 (0.28) | -0.0045 (-1.30) | 0.01 | 0.01 |
| 15 | 0.0075 (1.26) | 0.0001 (0.07) | -0.45 | -1.37 |

## Replication on ZF and ZB (frozen pipeline; own round trips; never decides)

| root | h | IC (t) | IC by year | trades | net/trade | daily net mean | NW t |
|---|---|---|---|---|---|---|---|
| ZF | 15 | 0.0110 (1.95) | 0.0135 / 0.0045 / 0.0289 / -0.0059 | 4073 | -0.65 | -2.795 | -1.71 |
| ZF | 30 | 0.0082 (0.97) | 0.0141 / -0.0027 / 0.0373 / -0.0178 | 2354 | -0.89 | -2.208 | -1.21 |
| ZB | 15 | 0.0112 (1.98) | 0.0205 / 0.0059 / 0.0238 / -0.0103 | 3794 | -0.46 | -1.851 | -1.00 |
| ZB | 30 | 0.0021 (0.25) | 0.0219 / 0.0008 / 0.0166 / -0.0456 | 2304 | 0.62 | 1.514 | 0.68 |

## Correlation of daily net P&L with the book streams

| h | stream | common sessions | both traded | all common | stream active days | INTRA-1 trading days |
|---|---|---|---|---|---|---|
| 15 | EOM-1 ZF | 936 | 141 | 0.028 | 0.073 | 0.029 |
| 15 | OPS-1 H1 | 0 | 0 | n/a | n/a | n/a |
| 15 | FOMC-1 H1 | 936 | 110 | 0.061 | 0.167 | 0.062 |
| 30 | EOM-1 ZF | 936 | 134 | 0.015 | 0.038 | 0.017 |
| 30 | OPS-1 H1 | 0 | 0 | n/a | n/a | n/a |
| 30 | FOMC-1 H1 | 936 | 103 | 0.094 | 0.248 | 0.095 |

## Codex build on the same extract (a check only; never deciding)

Codex kept 4024 ZN sessions (the fixed half-day list removed 19 after its own screen).

| h | IC (t) | Claude IC | common sessions | only Codex | only Claude | forecast correlation | max abs difference (bp) |
|---|---|---|---|---|---|---|---|
| 30 | 0.0103 (1.18) | 0.0069 | 951 | 0 | 0 | 0.982755 | 0.185981 |
| 15 | 0.0079 (1.35) | 0.0074 | 951 | 0 | 0 | 0.984666 | 0.078433 |

## Provenance

- `holdout_intra1.py` SHA-256 `e793029659fafa9eafb5c6666d2064eb3d6dc74a5f24b1ee4d4364e3879f8837`
- `claude/intra1.py` SHA-256 `aa88945ed6637463fb2e470082f6ea38cdde1facd1927eb705a257db1bd8b9bf`
- `HOLDOUT.md` SHA-256 `575c58f364ceb3ad47b2ab4c6b5744e72d5cb496a0c10e4a72866fb211c52ae2`
- `HOLDOUT_B.md` SHA-256 `7bdf65686fd55e39fd3b826b8119803ead0dc495f86109d838e41d0d83eff1b3`
- `holdout_a/results.json` SHA-256 `0151b6f78ffe777ae450861b68e5494a53a9ea33c0f36a3b4a231e6ddeb924f2`
- `README.md` SHA-256 `b70e42b43dbc34306b8f6cf2a8bbf2d67525ba3742351f5c064bf68f90f9408d`
- `codex/intra1.py` SHA-256 `13e966290340c93d7cba1ea77371aa39450cfda41370ba18d8b0ba776646e98a`
- `claude/results.json` SHA-256 `810b33258a1a505145d3b15d93a50a3969ebbf8212c08c79efbe19c297fab5af`
- `scripts/study_extract_intra1_holdout.py` SHA-256 `46e0e09be1d7df3d63a9d92e2f24cd8fdbeb06d55e89c1fcbe4a88ed07a86f01`
- `extract MANIFEST.json` SHA-256 `2d1d3c04f7173c7769c91111c08ce974ee598c0af8335ad0f58b2bec12a5bb6d`
- `ref rolls_volume.parquet` SHA-256 `b4006c5f65abb3747b1ed9f48b2c920d5702bb8276ea31ed7ee844c6d1697785`
- `book daily_streams.parquet` SHA-256 `d00f4dbd0c19a80b8e9fe38675ff4c7e59b427e96e1b719f13781d6a4eefdf71`
