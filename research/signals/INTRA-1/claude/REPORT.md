# INTRA-1 round 1: Claude build (development only)

Run `claude-intra1-r1-20261207` (2026-12-07T08:35:46+00:00). Pre-registration `../README.md`; brief `runs/briefs/intra1_r1.md`. Code `intra1.py`, tests `test_intra1.py`.

**2016-2018 is the tuning window: it chose the model and is seen data, not evidence. Only holdout A (2019-2022) decides.**

Costs: desk-v1 at USD 3k DV01 per order, shown only as multiples of the round trip (rt).

## Grid

| year | sessions | dropped non-weekday | dropped roll | dropped half day | dropped coverage | kept | decisions |
|---|---|---|---|---|---|---|---|
| 2010 | 148 | 0 | 2 | 5 | 1 | 140 | 10080 |
| 2011 | 258 | 0 | 4 | 7 | 0 | 247 | 17784 |
| 2012 | 258 | 0 | 4 | 8 | 1 | 245 | 17640 |
| 2013 | 252 | 0 | 4 | 2 | 1 | 245 | 17640 |
| 2014 | 255 | 0 | 4 | 4 | 3 | 244 | 17568 |
| 2015 | 259 | 0 | 4 | 9 | 0 | 246 | 17712 |
| 2016 | 258 | 0 | 4 | 7 | 2 | 245 | 17640 |
| 2017 | 257 | 0 | 4 | 7 | 1 | 245 | 17640 |
| 2018 | 258 | 1 | 4 | 7 | 2 | 244 | 17568 |
| all | 2203 | 1 | 34 | 56 | 11 | 2101 | 151272 |

## Walk-forward out-of-sample IC (Spearman; t = IC / session-block bootstrap sd)

### h = 15 minutes

| model | 2016 | 2017 | 2018 | pooled 2016-18 | t pooled | pooled, forecast demeaned by year (diagnostic) |
|---|---|---|---|---|---|---|
| M1_lambda=1 | 0.0120 (t 1.12) | 0.0139 (t 1.30) | 0.0235 (t 2.31) | 0.0160 | 2.55 | 0.0158 |
| M1_lambda=10 | 0.0128 (t 1.17) | 0.0213 (t 2.18) | 0.0250 (t 2.51) | 0.0191 | 3.19 | 0.0187 |
| M1_lambda=100 | 0.0144 (t 1.35) | 0.0238 (t 2.53) | 0.0260 (t 2.57) | 0.0194 | 3.09 | 0.0204 |
| M1_lambda=1000 | 0.0147 (t 1.38) | 0.0239 (t 2.55) | 0.0262 (t 2.57) | 0.0095 | 1.30 | 0.0206 |
| M1_lambda=10000 | 0.0148 (t 1.38) | 0.0239 (t 2.55) | 0.0262 (t 2.57) | 0.0081 | 1.11 | 0.0206 |
| M2_iter=100 | 0.0209 (t 2.05) | 0.0079 (t 0.77) | 0.0215 (t 2.22) | 0.0171 | 2.88 | 0.0167 |
| M2_iter=300 **(chosen)** | 0.0220 (t 2.15) | 0.0104 (t 0.99) | 0.0279 (t 2.72) | 0.0200 | 3.29 | 0.0200 |
| M2_iter=1000 | 0.0203 (t 2.07) | 0.0140 (t 1.24) | 0.0215 (t 2.23) | 0.0190 | 3.20 | 0.0186 |

### h = 30 minutes

| model | 2016 | 2017 | 2018 | pooled 2016-18 | t pooled | pooled, forecast demeaned by year (diagnostic) |
|---|---|---|---|---|---|---|
| M1_lambda=1 | 0.0140 (t 0.97) | 0.0017 (t 0.12) | 0.0253 (t 1.76) | 0.0138 | 1.67 | 0.0135 |
| M1_lambda=10 | 0.0136 (t 0.94) | 0.0091 (t 0.69) | 0.0207 (t 1.47) | 0.0149 | 1.86 | 0.0146 |
| M1_lambda=100 | 0.0132 (t 0.92) | 0.0130 (t 1.03) | 0.0201 (t 1.43) | 0.0143 | 1.69 | 0.0152 |
| M1_lambda=1000 | 0.0131 (t 0.92) | 0.0136 (t 1.09) | 0.0201 (t 1.44) | 0.0087 | 0.90 | 0.0153 |
| M1_lambda=10000 | 0.0131 (t 0.92) | 0.0137 (t 1.09) | 0.0201 (t 1.44) | 0.0030 | 0.31 | 0.0153 |
| M2_iter=100 | 0.0307 (t 2.17) | -0.0033 (t -0.23) | 0.0305 (t 2.06) | 0.0207 | 2.43 | 0.0202 |
| M2_iter=300 **(chosen)** | 0.0350 (t 2.21) | 0.0097 (t 0.66) | 0.0228 (t 1.42) | 0.0233 | 2.57 | 0.0231 |
| M2_iter=1000 | 0.0225 (t 1.41) | 0.0236 (t 1.64) | 0.0210 (t 1.31) | 0.0223 | 2.48 | 0.0218 |

## Choice

- h = 15: **M2_iter=300** (highest pooled 2016-2018 walk-forward OOS Spearman IC among M1 x 5 penalties and M2 x 3 iteration counts, per horizon (README section 2)).
- h = 30: **M2_iter=300** (highest pooled 2016-2018 walk-forward OOS Spearman IC among M1 x 5 penalties and M2 x 3 iteration counts, per horizon (README section 2)).

Money of every spec (primary rule; reported, never used to choose):

| h | model | trades/day | gross/trade (rt) | net/trade (rt) | daily net bp | NW t |
|---|---|---|---|---|---|---|
| 15 | M1_lambda=1 | 2.43 | 0.96 | -0.04 | -0.0046 | -0.11 |
| 15 | M1_lambda=10 | 2.66 | 0.54 | -0.46 | -0.0668 | -1.54 |
| 15 | M1_lambda=100 | 2.85 | 0.70 | -0.30 | -0.0462 | -1.11 |
| 15 | M1_lambda=1000 | 2.86 | 0.71 | -0.29 | -0.0453 | -1.07 |
| 15 | M1_lambda=10000 | 2.86 | 0.73 | -0.27 | -0.0420 | -0.99 |
| 15 | M2_iter=100 | 2.77 | 0.59 | -0.41 | -0.0613 | -1.35 |
| 15 | M2_iter=300 | 2.91 | 1.07 | 0.07 | 0.0116 | 0.25 |
| 15 | M2_iter=1000 | 3.12 | 0.78 | -0.22 | -0.0372 | -0.78 |
| 30 | M1_lambda=1 | 1.55 | 0.82 | -0.18 | -0.0154 | -0.37 |
| 30 | M1_lambda=10 | 1.74 | 0.65 | -0.35 | -0.0331 | -0.77 |
| 30 | M1_lambda=100 | 1.87 | 0.54 | -0.46 | -0.0470 | -1.07 |
| 30 | M1_lambda=1000 | 1.89 | 0.65 | -0.35 | -0.0364 | -0.80 |
| 30 | M1_lambda=10000 | 1.89 | 0.60 | -0.40 | -0.0413 | -0.91 |
| 30 | M2_iter=100 | 1.84 | 0.77 | -0.23 | -0.0233 | -0.53 |
| 30 | M2_iter=300 | 1.88 | 1.09 | 0.09 | 0.0092 | 0.19 |
| 30 | M2_iter=1000 | 1.99 | 1.11 | 0.11 | 0.0121 | 0.25 |

## Chosen model: tuning-window money statistics (seen, not evidence)

### h = 15: M2_iter=300

| rule | trades | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | daily net bp | USD/day at 3k | daily net NW t | worst day |
|---|---|---|---|---|---|---|---|---|---|
| primary (top decile of in-sample abs forecast) | 2134 | 2.91 | 1.07 | 0.07 | 0.451 | 0.0116 | 35 | 0.25 | 2016-02-05 (-10.91 bp) |
| secondary (abs forecast >= 3 rt) | 257 | 0.35 | 2.68 | 1.68 | 0.514 | 0.0320 | 96 | 1.24 | 2016-11-10 (-4.36 bp) |

Primary rule: turnover 17444 USD DV01 a day; long share 0.68; correlation of daily P&L with ZN's daily (15:00-15:00) return 0.138; entry one bar later: net/trade -0.33 rt; best day share of total net 0.942; net/trade without the best 1% of trades -0.49 rt. Correlation with the live sleeves: not computed (no sleeve P&L in the extract).

IC by year: 2016 0.0220 (t 2.15), 2017 0.0104 (t 0.99), 2018 0.0279 (t 2.72); in-sample thresholds (bp): 2016 0.0912, 2017 0.0846, 2018 0.0760; OOS forecast sd 0.0466 bp.

By year (primary rule):

| year | trades | net/trade (rt) | daily net bp | NW t |
|---|---|---|---|---|
| 2016 | 877 | 0.87 | 0.1702 | 1.71 |
| 2017 | 551 | -0.59 | -0.0719 | -1.07 |
| 2018 | 706 | -0.41 | -0.0637 | -1.07 |

P&L by hour of decision (New York, primary rule):

| hour | trades | gross/trade (rt) | net sum bp |
|---|---|---|---|
| 8 | 177 | 1.47 | 4.52 |
| 9 | 325 | 1.47 | 8.38 |
| 10 | 386 | 0.70 | -6.28 |
| 11 | 336 | 0.87 | -2.43 |
| 12 | 257 | 1.29 | 4.06 |
| 13 | 444 | 0.83 | -4.19 |
| 14 | 209 | 1.39 | 4.47 |

Realised target by forecast decile (pooled 2016-2018, yield bp):

| decile | n | forecast mean | realised mean | t |
|---|---|---|---|---|
| 1 | 5285 | -0.0741 | -0.0279 | -3.00 |
| 2 | 5285 | -0.0292 | -0.0060 | -0.77 |
| 3 | 5285 | -0.0143 | -0.0095 | -1.28 |
| 4 | 5284 | -0.0042 | -0.0038 | -0.54 |
| 5 | 5285 | 0.0046 | 0.0086 | 1.23 |
| 6 | 5285 | 0.0132 | 0.0042 | 0.60 |
| 7 | 5284 | 0.0225 | 0.0035 | 0.47 |
| 8 | 5285 | 0.0339 | 0.0179 | 2.28 |
| 9 | 5285 | 0.0510 | 0.0136 | 1.66 |
| 10 | 5285 | 0.0963 | 0.0231 | 2.30 |

Permutation importance (drop in pooled IC, top 15):

| input | IC drop |
|---|---|
| `pos_day_range` | 0.0029 |
| `to_auction` | 0.0028 |
| `ret_6E_s0820` | 0.0024 |
| `ret_ES_60m` | 0.0023 |
| `since_auction` | 0.0023 |
| `ret_ZT_sprev15` | 0.0021 |
| `resid_zn_60m` | 0.0019 |
| `ret_ZB_5m` | 0.0017 |
| `ret_ZB_60m` | 0.0016 |
| `since_bls` | 0.0013 |
| `ret_ES_5m` | 0.0012 |
| `on_range_bp` | 0.0011 |
| `ret_GC_s0820` | 0.0010 |
| `dow` | 0.0010 |
| `ret_CL_15m` | 0.0008 |

### h = 30: M2_iter=300

| rule | trades | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | daily net bp | USD/day at 3k | daily net NW t | worst day |
|---|---|---|---|---|---|---|---|---|---|
| primary (top decile of in-sample abs forecast) | 1380 | 1.88 | 1.09 | 0.09 | 0.473 | 0.0092 | 27 | 0.19 | 2016-09-02 (-8.46 bp) |
| secondary (abs forecast >= 3 rt) | 1089 | 1.48 | 1.33 | 0.33 | 0.476 | 0.0263 | 79 | 0.61 | 2016-09-02 (-8.46 bp) |

Primary rule: turnover 11281 USD DV01 a day; long share 0.67; correlation of daily P&L with ZN's daily (15:00-15:00) return 0.124; entry one bar later: net/trade -0.22 rt; best day share of total net 1.175; net/trade without the best 1% of trades -0.61 rt. Correlation with the live sleeves: not computed (no sleeve P&L in the extract).

IC by year: 2016 0.0350 (t 2.21), 2017 0.0097 (t 0.66), 2018 0.0228 (t 1.42); in-sample thresholds (bp): 2016 0.1604, 2017 0.1471, 2018 0.1332; OOS forecast sd 0.0820 bp.

By year (primary rule):

| year | trades | net/trade (rt) | daily net bp | NW t |
|---|---|---|---|---|
| 2016 | 628 | 0.66 | 0.0916 | 0.92 |
| 2017 | 296 | 0.48 | 0.0315 | 0.41 |
| 2018 | 456 | -0.95 | -0.0961 | -1.61 |

P&L by hour of decision (New York, primary rule):

| hour | trades | gross/trade (rt) | net sum bp |
|---|---|---|---|
| 8 | 100 | 1.79 | 4.31 |
| 9 | 183 | 2.29 | 12.82 |
| 10 | 201 | -0.56 | -17.04 |
| 11 | 226 | 0.33 | -8.27 |
| 12 | 244 | 1.59 | 7.79 |
| 13 | 309 | 0.61 | -6.63 |
| 14 | 117 | 3.16 | 13.75 |

Realised target by forecast decile (pooled 2016-2018, yield bp):

| decile | n | forecast mean | realised mean | t |
|---|---|---|---|---|
| 1 | 5285 | -0.1347 | -0.0554 | -4.50 |
| 2 | 5285 | -0.0507 | -0.0039 | -0.38 |
| 3 | 5285 | -0.0247 | 0.0123 | 1.19 |
| 4 | 5284 | -0.0063 | -0.0084 | -0.81 |
| 5 | 5285 | 0.0095 | -0.0030 | -0.30 |
| 6 | 5285 | 0.0248 | 0.0086 | 0.88 |
| 7 | 5284 | 0.0414 | 0.0138 | 1.39 |
| 8 | 5285 | 0.0617 | -0.0007 | -0.06 |
| 9 | 5285 | 0.0916 | 0.0378 | 3.32 |
| 10 | 5285 | 0.1640 | 0.0462 | 3.41 |

Permutation importance (drop in pooled IC, top 15):

| input | IC drop |
|---|---|
| `to_auction` | 0.0033 |
| `ret_6J_s0820` | 0.0024 |
| `vol30_rel` | 0.0024 |
| `ret_ZT_sprev15` | 0.0023 |
| `ret_ES_s0820` | 0.0020 |
| `ret_ZB_5m` | 0.0018 |
| `ret_ES_5m` | 0.0014 |
| `ret_ZF_sprev15` | 0.0012 |
| `pos_day_range` | 0.0011 |
| `ret_ES_60m` | 0.0011 |
| `resid_zn_60m` | 0.0010 |
| `since_bls` | 0.0010 |
| `ret_CL_60m` | 0.0009 |
| `min_since_0820` | 0.0009 |
| `ret_ZB_15m` | 0.0009 |

## Replication on ZF and ZB (same frozen pipeline; never decides)

| root | h | model | IC 2016 | IC 2017 | IC 2018 | IC pooled (t) | net/trade (rt) | daily net NW t |
|---|---|---|---|---|---|---|---|---|
| ZF | 15 | M2_iter=300 | 0.0314 | 0.0088 | 0.0301 | 0.0249 (4.02) | -0.33 | -0.92 |
| ZF | 30 | M2_iter=300 | 0.0422 | 0.0152 | 0.0355 | 0.0327 (3.80) | 0.62 | 0.93 |
| ZB | 15 | M2_iter=300 | 0.0082 | -0.0073 | 0.0211 | 0.0069 (1.09) | -0.37 | -0.83 |
| ZB | 30 | M2_iter=300 | 0.0191 | -0.0193 | 0.0230 | 0.0080 (0.89) | -0.01 | -0.02 |

## Block F (secondary; never decides)

The chosen spec per horizon refitted with the two option inputs appended (blocks A-F, 72 inputs), same walk-forward, standardisation, seed and trade rules. 2016-2018 is the tuning window: it chose the model and is seen data, not evidence. Only holdout A (2019-2022) decides. Readings 18-21 define the inputs.

Inputs: 2101 kept sessions; OI date = the previous session in 0.976 of them (at most 3 sessions skipped); IV date = the previous session in 0.188, two sessions back in 0.786 (the IV file is stamped about noon of the next day); next-contract options used on 121 sessions; missing (set to 0): `f_oi_cp_atm1` 0.0033, `f_gamma_oi` 0.0038.

| h | model | IC 2016 | IC 2017 | IC 2018 | IC pooled (t) | IC pooled A-E (t) | IC with F less A-E (t) |
|---|---|---|---|---|---|---|---|
| 15 | M2_iter=300+F | 0.0208 | 0.0163 | 0.0254 | 0.0207 (3.53) | 0.0200 (3.29) | 0.0007 (0.26) |
| 30 | M2_iter=300+F | 0.0338 | 0.0158 | 0.0135 | 0.0219 (2.53) | 0.0233 (2.57) | -0.0014 (-0.36) |

| h | model | rule | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | daily net bp | daily net NW t | one bar later net/trade (rt) |
|---|---|---|---|---|---|---|---|---|---|
| 15 | M2_iter=300+F | primary | 2.51 | 1.01 | 0.01 | 0.452 | 0.0017 | 0.04 | -0.42 |
| 15 | M2_iter=300+F | secondary k=3 | 0.33 | 1.94 | 0.94 | 0.490 | 0.0167 | 0.70 | -0.19 |
| 15 | M2_iter=300 | primary | 2.91 | 1.07 | 0.07 | 0.451 | 0.0116 | 0.25 | -0.33 |
| 15 | M2_iter=300 | secondary k=3 | 0.35 | 2.68 | 1.68 | 0.514 | 0.0320 | 1.24 | 0.60 |
| 30 | M2_iter=300+F | primary | 1.55 | 1.99 | 0.99 | 0.483 | 0.0839 | 1.99 | 0.43 |
| 30 | M2_iter=300+F | secondary k=3 | 1.31 | 2.11 | 1.11 | 0.483 | 0.0788 | 2.05 | 0.49 |
| 30 | M2_iter=300 | primary | 1.88 | 1.09 | 0.09 | 0.473 | 0.0092 | 0.19 | -0.22 |
| 30 | M2_iter=300 | secondary k=3 | 1.48 | 1.33 | 0.33 | 0.476 | 0.0263 | 0.61 | -0.07 |

Permutation importance of the F inputs (drop in pooled IC; rank of 72):

- h = 15: `f_oi_cp_atm1` -0.0004 (rank 61); `f_gamma_oi` -0.0015 (rank 72). Top 5 with F: `ret_6E_s0820` 0.0029, `to_auction` 0.0027, `resid_zn_60m` 0.0026, `ret_ES_60m` 0.0024, `ret_ZT_sprev15` 0.0023.
- h = 30: `f_oi_cp_atm1` 0.0006 (rank 22); `f_gamma_oi` -0.0021 (rank 71). Top 5 with F: `to_auction` 0.0030, `ret_ZT_sprev15` 0.0026, `ret_ZB_5m` 0.0024, `vol30_rel` 0.0024, `ret_6J_s0820` 0.0021.

## Matrix hashes (blocks A-E standardised, per predicted year; Codex format)

Columns in `input_names` order (identical to Codex's `feature_order`), every grid row of the predicted year in UTC order. Match = the same hash in Codex's `results.json` (f = float32, r = round6, u = UTC times).

| h | year | float32_sha256 | round6_sha256 | utc_ns_sha256 | match with Codex |
|---|---|---|---|---|---|
| 15 | 2016 | `7021faa9e50043d2b5b0e93a6ba1574a71c0c40d289e386203ac72fa11d12aa1` | `ef1dec41e64d52769545d3a02f95b71fd60abab71017335ee2293e4d61886853` | `f63f94421575b655b72044fb9387fc3ac4a1beeb0b1c364208cada07f994cc17` | f:no r:no u:yes |
| 15 | 2017 | `37489e895ea61d6ea9e521b64f8fea5aa526c95d71909ec50522f7f0a388b264` | `c13fb8d83a98e6706eef5cf4709afe5544e1905c20b9a315605f3b6313883e72` | `fb5253567dfea7c8c9f0ec9b46073b4bd099fb9ea7e41815f86b4e758f1d5ae1` | f:no r:no u:yes |
| 15 | 2018 | `f2a4961dd1646ec3cab541935fa6de7b70d6829d9e5ff0ebf553093af9ced6a2` | `efea26188724683ab5f85fc8bb87bc73b1e8762510a5a8f8f8059c9d41283fd4` | `38e724579112fc0e44a2986b75bcf763074f562542433c2946ce8c88458e1275` | f:no r:no u:yes |
| 30 | 2016 | `59bdc8e07b4497eaf61ef93ccf1d8e5b64990160464090a11c4dd5c4aadc2799` | `fcb3c8253f00b8af2792f3faaa15aed08982f8ba7d13a2aaab187b162c057816` | `f63f94421575b655b72044fb9387fc3ac4a1beeb0b1c364208cada07f994cc17` | f:no r:no u:yes |
| 30 | 2017 | `3ce83287fe7825e2bd9b01e58c80d86eec543b9401f74841e71975c14efd58e7` | `ce9c75b544423c547344137b9569f449117262c8ef2c8105101d40cd9548c28d` | `fb5253567dfea7c8c9f0ec9b46073b4bd099fb9ea7e41815f86b4e758f1d5ae1` | f:no r:no u:yes |
| 30 | 2018 | `9be5d1e3a59cb4e745f1118be866f162682de5adf931d2fb181dc956c648700b` | `21ec4ec173e2fa4a2979dd11e589b64bc68dfee8c98ac4d2626c10e99497606f` | `38e724579112fc0e44a2986b75bcf763074f562542433c2946ce8c88458e1275` | f:no r:no u:yes |

## Reconciliation with Codex

Codex's independent build (`../codex/`) was read after both round-1 builds were finished, to
explain each raw input whose per-year sd differed by more than 1%. The rule applied: the reading
that follows README section 1 and the brief literally; where both are silent, the simpler and
more causal one (marked "silent"). Step 1 below lists each cause; step 2 records the lead's
decisions (2026-12-07), which override step 1 where they differ. Readings 2, 3, 7, 8, 10, 14,
15, 16, 17 and 21 below are the agreed ones; the tuning above was rerun with them (A-E, then F).

### Step 2: the lead's decisions (applied; Codex gets the same list)

- **R4 event clocks: actual scheduled times** (overrides step 1). Each event at its time in the
  calendar files: FOMC `statement_et` (12:30 and 14:15 included), auctions at
  `closing_time_comp`; coupon auctions = `security_type` Note or Bond, floating-rate notes
  excluded, TIPS kept. The README's 13:00 / 14:00 are labels; the calendar is causal. Both
  sides change (Claude back to its first reading, now with the security-type filter).
- **F3:** two Block F inputs, as registered; Codex drops its third. **F1** unsigned stays; it was
  changed after the first F result was seen (Doubts); F is secondary and cannot decide.
- **R6, R8, F2, F4, F5:** Claude's readings; Codex adopts them.
- **IC bootstrap:** non-circular overlapping moving blocks of 5 sessions, drawn as in the Codex
  build (reading 14). Claude changes.
- **14:25 decision at h = 30:** never traded, because its exit (14:56) is after the registered
  14:55 flat time; it stays on the forecast grid for the IC and the hashes, as in the Codex build
  (reading 15). Claude changes.
- **ZF/ZB replication:** the frozen pipeline keeps the ZN curve residual (`resid_zn_*`); the
  target and the cost change. Claude changes. Block C (own state), block E and the session
  screen still use the replicated root in both builds (reading 17); "only the target and cost
  change" read literally would also keep C and E on ZN, which neither build does: flagged.
- **Hashes:** per predicted year in the Codex format (reading 16, section "Matrix hashes"), so
  the builds can be compared bitwise once Codex has adopted R6, R8 and the R4 clocks.

### Step 1: causes and first readings

- **R1** (`sum_ret5_session`). Cause: Claude summed the signs of the 5-minute returns from
  08:25; Codex summed the returns from 08:20. Agreed: the running sum of 5-minute ZN yield-bp
  returns, first interval 08:20-08:25 (README: "sum of signed 5m returns"; "signed" = the
  returns carry their sign). Changes: Claude.
- **R2** (`days_to_me`, every `sprev15`, `prev` session lookups). Cause: the extract carries one
  Sunday session row (2018); Claude kept it as a session and dropped it as a half day, so the
  previous session of the next Monday was the Sunday. Agreed: weekday sessions only; weekend
  rows are dropped before anything else (`non_weekday` in `grid_counts.csv`) (silent; simpler).
  Changes: Claude.
- **R3** (`to_bls`, `to_fedop`, `to_auction`, `to_fomc`). Cause: an event exactly at t: Claude's
  `to_E` counted only events after t (so `to_bls` was 480 at every 08:30 decision); Codex gives
  0. Agreed: an event at t is 0 minutes away in both `since_E` and `to_E` (silent; symmetric and
  causal: the event time is scheduled). Changes: Claude.
- **R4** (`since_fomc`, `to_fomc`, `since_auction`, `to_auction`, `evt_in_h`). Cause: Claude
  used each row's actual time (FOMC `statement_et`; auction `closing_time_comp`, FRNs excluded);
  Codex used the README's registered clocks. Step 1 reading: README literally (13:00 on every
  auction row, 14:00 FOMC). Superseded by step 2: actual times; both sides change.
- **R5** (`evt_in_h`). Cause: brief: event in (t, t+1+h]; README: "next h minutes". Agreed: (t,
  t+h] (the README wins over the brief); no event in the extract is off the 5-minute grid, so
  both give the same flags here. Changes: Claude.
- **R6** (`ret_ZT_*`, other `ret_*` by 1-2%, `resid_*`, `sprev15`, targets). Cause: Codex takes
  exact endpoint closes (a missing bar at t or t-k gives a missing return, then the input is
  forward-filled on the grid); Claude takes the last close at or before each endpoint within the
  session. Agreed: last close at or before the endpoint, inside the session and contract (the
  brief's "forward-fill within the session" applied to prices, the TA-SCAN convention the README
  cites); a ZT minute with no trade means no price change, not an unknown one. Changes: Codex.
- **R7** (`on_range_pos`, `day_range_pos`). Cause: zero-width range: Claude 0.5, Codex missing.
  Agreed: missing (silent; a position in an empty range is undefined). Changes: Claude.
- **R8** (`rv30_rel`, `vol30_rel`). Cause: Codex requires all 30 one-minute bars; Claude treats
  a minute with no bar as zero volume and zero return. Agreed: no bar = zero volume and
  unchanged price (silent; the simpler reading, and the one that matches R6). Changes: Codex.
- **R9** (sessions kept). Cause: different half-day tests (Claude: no ZN bar closing in [14:55,
  15:00]; Codex: last daytime close before 15:00 and no day bars). Agreed: either; kept sessions
  are identical in every root and year once R2 is applied. Changes: neither.
- **F1** (`f_gamma_oi`). Cause: Claude signed (calls +, puts -); Codex unsigned. Agreed:
  unsigned sum of OI x gamma (README: "OI-weighted gamma proxy"; a sign convention would have
  been stated). Changes: Claude.
- **F2** (`f_gamma_oi`). Cause: Codex uses only the prior session's IV published by 08:20, which
  is mostly not yet published (the IV file is stamped about noon of the next day), so gamma is
  often missing; Claude uses the latest IV published by 08:20. Agreed: the latest IV published
  by 08:20 on S (the coordinator's "previous session's values", respecting `available_at`;
  missing on most days is not the registered input). Changes: Codex.
- **F3** (Block F input count). Cause: Codex adds total OI within +/-1 point as a third input.
  Agreed: two inputs (OI calls less puts; gamma proxy), as registered and as the coordinator
  specified. Changes: Codex (flagged for the coordinator).
- **F4** (both F inputs, about 8% of sessions). Cause: Codex reads only options on the previous
  session's ZN front, so between that contract's last option expiry and the futures roll no
  option is live and the inputs are missing; Claude then uses the next contract's options
  (reading 19). Agreed: the traded front's options where any are live, else the next
  contract's (the coordinator: "the traded ZN front where possible"). Changes: Codex.
- **F5** (`f_gamma_oi` level; Codex's mean is about half of Claude's). Cause: the Black-76
  formula is the same, but Codex sums only the options whose own expiry has a timely IV row
  (the others drop out of the sum) and takes the time to expiry from the IV file as of T;
  Claude sums every option counted in `f_oi_cp_atm1`, with the date's median ATM IV for a
  series that has none, and the time from 08:20 on S. Agreed (silent): Claude's, so both F
  inputs cover the same options and a missing IV row does not shrink the proxy. Changes: Codex.
- Not inputs, settled in step 2: the bootstrap blocks, the 14:25 decision at h = 30 and the
  replication residual.

### Comparison after the change (raw inputs, `codex_comparison.csv`)

Against the Codex summaries present when this report was written (Codex's step-1 build until Codex reruns with step 2): inputs still listed are those where Codex has not yet adopted a reading (R6, R8, F2, F4, F5, and the R4 actual clocks).

Sessions kept per root and year: 27 of 27 root-years identical.

Of 72 common inputs, 30 differ by more than 1% of Codex's sd in sd or mean in some year (both horizons, 2010-2018); 15 have identical non-missing counts in every year.

| input | max sd diff / sd | max mean diff / sd | n diff (min, max) |
|---|---|---|---|
| `f_gamma_oi` | 0.6961 | 3.3388 | 8208, 15192 |
| `since_fomc` | 0.4961 | 0.0757 | 0, 0 |
| `ret_ZT_1m` | 0.0846 | 0.0106 | 1709, 5317 |
| `ret_ZT_15m` | 0.0729 | 0.0046 | 1756, 5528 |
| `ret_ZT_s0820` | 0.0698 | 0.0447 | 987, 4709 |
| `ret_ZT_5m` | 0.0620 | 0.0054 | 1734, 5446 |
| `vol30_rel` | 0.0587 | 0.0073 | 304, 1453 |
| `ret_ZT_60m` | 0.0570 | 0.0125 | 1774, 5836 |
| `ret_ZT_sprev15` | 0.0344 | 0.0253 | 1167, 3862 |
| `f_oi_cp_atm1` | 0.0285 | 0.0349 | 504, 1800 |
| `to_fomc` | 0.0262 | 0.0161 | 0, 0 |
| `rv30_rel` | 0.0205 | 0.0106 | 313, 1488 |
| `since_auction` | 0.0202 | 0.0144 | 0, 0 |
| `ret_6J_5m` | 0.0185 | 0.0016 | 96, 804 |
| `ret_ZF_1m` | 0.0179 | 0.0017 | 116, 831 |
| `ret_ZF_5m` | 0.0178 | 0.0008 | 121, 796 |
| `ret_6J_15m` | 0.0168 | 0.0005 | 95, 788 |
| `ret_ZF_15m` | 0.0167 | 0.0015 | 114, 783 |
| `evt_in_h` | 0.0159 | 0.0059 | 0, 0 |
| `ret_6J_60m` | 0.0154 | 0.0028 | 91, 767 |
| `ret_ZF_60m` | 0.0149 | 0.0012 | 119, 864 |
| `ret_ES_5m` | 0.0144 | 0.0013 | 0, 76 |
| `ret_NQ_5m` | 0.0139 | 0.0013 | 0, 78 |
| `ret_ZB_sprev15` | 0.0137 | 0.0157 | 256, 788 |
| `ret_ZF_sprev15` | 0.0136 | 0.0156 | 277, 966 |
| `ret_ZB_15m` | 0.0135 | 0.0008 | 85, 670 |
| `ret_ZB_1m` | 0.0131 | 0.0015 | 79, 691 |
| `ret_ZN_sprev15` | 0.0131 | 0.0146 | 126, 699 |
| `ret_ZB_5m` | 0.0127 | 0.0010 | 83, 672 |
| `to_auction` | 0.0069 | 0.0158 | 0, 0 |

In one build only: `zn_oi_near`.

## Readings

Choices the README and brief leave open, fixed before the tuning result was read:

1. **Clock.** Bars are placed at their close; offsets count minutes from 18:00 New York of the
   previous calendar day. Prices are forward-filled inside a session and contract only.
2. **Fill and exit.** Fill at the close of the minute ending t+1, exit at the close of the minute
   ending t+1+h (README section 1). The 14:25 decision at h = 30 would exit at 14:56, after the
   registered 14:55 flat time: it stays on the forecast grid (IC, hashes) but is never traded
   (reconciliation step 2).
3. **Dropped sessions** (in this order): `non_weekday` = a session row dated Saturday or Sunday
   (one in the extract; removed before anything else, so it is never a "previous session");
   `roll` = ZN front differs from the previous session's;
   `half_day` = no ZN bar closing in [14:55, 15:00]; `coverage` = fewer than 360 of the 400
   minutes closing in (08:20, 15:00] have a bar. Counts in `grid_counts.csv`.
4. **Other roots** are read on their own front contract (by volume) for the same session date; a
   session the root lacks gives missing inputs. `sprev15` is missing when the root's front changed
   since the previous session (a return never spans two contracts).
5. **Curve residual betas:** OLS with an intercept of `ret_ZN_5m` on `ret_ZF_5m` and `ret_ZB_5m`
   over every grid row of the previous 60 kept sessions; missing for the first 60 kept sessions.
   The residual is `ret_ZN_w - bF ret_ZF_w - bB ret_ZB_w` (each in its own yield bp).
6. **rv30 / vol30:** rv30 = sqrt of the sum of squared one-minute ZN yield-bp returns over the 30
   minutes ending t; vol30 = ZN volume over the same minutes; each divided by its median at the
   same grid time over the previous 20 kept sessions (missing for the first 20).
7. **Ranges:** overnight = bar highs and lows closing in (18:00, 08:20]; the day's range = bars
   closing in (08:20, t]. Both positions are clipped to [0, 1] ("0-1" in the README); a
   zero-width range gives a missing position;
   `on_range_bp` = (high / low - 1) x 1e4 / 6.3.
8. **Events** (each event's actual scheduled time from the calendar files; the README's
   08:30 / 13:00 / 14:00 are read as labels, reconciliation step 2): BLS releases at `time_et`
   (08:30, every row of `us_bls_0830.csv`); coupon auctions = `security_type` Note or Bond, not
   floating-rate (TIPS kept), at `closing_time_comp` (13:00, some 11:30); FOMC statements with
   `scheduled = 1` at `statement_et` (14:00 from 2013, 14:15 and 12:30 before); Fed Treasury
   operations at their `closeTime`, agency-debt operations excluded. An event at t is 0 minutes
   away in both `since_E` and `to_E`;
   `evt_in_h` = any event in (t, t+h] ("next h minutes"; the brief's t+1+h gives the same flags
   because every event time is on the 5-minute grid).
9. **days_to_me** = ZN sessions after today in the same calendar month; **refund_wk** = the
   ISO week (Mon-Fri) of a February, May, August or November original 10-year note auction.
10. **prev_target_h** = the target of the latest grid decision t' with t'+1+h <= t (t' = t-20 at
    h = 15, t-35 at h = 30), same session. **sum_ret5_session** = the running sum of the
    5-minute ZN yield-bp returns over consecutive intervals from 08:20 to t (08:20-08:25 is the
    first), each with its sign ("signed" returns); missing until one interval has a price.
11. **Standardisation:** 1st/99th percentiles by numpy's linear interpolation on training rows,
    then mean and population sd of the clipped training values; an input with zero training sd
    is set to 0. Missing after the in-session forward fill becomes 0.
12. **Models:** sklearn `Ridge(alpha = lambda x n_train)` with an intercept, on the raw target
    (yield bp, not winsorised); `HistGradientBoostingRegressor` exactly as registered (squared
    error, other settings at sklearn defaults, random_state 20261207).
13. **Choice:** per horizon, the spec with the highest pooled 2016-2018 IC (README: "one model
    per horizon").
14. **IC bootstrap:** non-circular overlapping moving blocks of 5 consecutive scored sessions:
    ceil(S/5) starts per draw, uniform on 0..S-5, all 2000 x ceil(S/5) starts drawn in one call
    with seed 20261207 (the Codex scheme, reconciliation step 2), truncated to S sessions; the
    same draws for every spec; ranks recomputed in each draw (average ranks for ties); t = IC /
    bootstrap sd (ddof 1).
15. **Trade rule:** a decision at t is skipped while a position is open (t < its exit minute
    t'+1+h) and when its exit t+1+h is after 14:55; the threshold is the 90th percentile of
    |fitted| on the training rows of the fit that made the forecast. Net = gross - one round trip
    (two orders at USD 3k DV01).
16. **Matrix hash** (the Codex format): for each predicted year, the standardised A-E matrix of
    every grid row of the year (columns in `input_names` order, identical to Codex's
    `feature_order`; rows by session then time) as little-endian float32 row-major with
    negative zero made positive (`float32_sha256`), the same values as float64 rounded to 6
    decimals (`round6_sha256`), and the rows' decision times as int64 UTC nanoseconds
    (`utc_ns_sha256`).
17. **Replication (ZF, ZB):** the frozen pipeline with the traded root replaced: target, cost,
    dropped sessions, block C and block E use the replicated root; blocks A, B and D and the ZN
    curve residual (`resid_zn_*`, reconciliation step 2) are unchanged; model and hyperparameter
    frozen from ZN.

Block F (secondary; added 2026-12-07 when option data arrived in the extract, after the A-E
result had been read; it changes no choice):

18. **What is published when.** Session S may use only what was published by 08:20 New York on
    S. Open interest: the latest trade date T before S whose ZN-family rows all carry
    `available_at` <= that time (OI for T is stamped about 02:00 New York the next morning, so T
    is the previous session on almost every day). Per-expiry IV: the latest trade date before S
    whose `iv_expiries` rows with a finite `atm_iv_ann` all carry `available_at` <= that time
    (stamped about noon of the next day, so usually two sessions back). Both values are constant
    over the session's grid. `oi_expiries.parquet` and `iv_constant_maturity` are not read.
19. **Which options.** ZN family (OZN quarterly and serial; the weekly roots ZN1, ZN2, ZN4 and,
    from 2017, WY1-WY4), not expired at 08:20 on S, OI > 0, underlying = S's traded ZN front
    (matched by instrument id). Between the front's last option expiry and the futures roll no
    such option is live; then the underlying with the most live OI (the next contract) is used
    (count in the Block F section). The futures price F_T is that underlying's settlement on T
    (`future_settle_px` of the OI rows).
20. **`f_oi_cp_atm1`** = call OI less put OI over strikes with |K - F_T| <= 1 point (contracts,
    every expiry together, not scaled by total OI).
21. **`f_gamma_oi`** = sum over the same options of OI x Black-76 gamma per point of the
    futures (unsigned; reconciliation F1), with F_T, the strike, that series' ATM IV
    (`atm_iv_ann`; the date's median ATM IV when the series has none) and the time from 08:20 on
    S to `expiry_at` (zero rate).

## Doubts

- **The choice is close to a coin flip.** Across the reconciliation the h = 15 choice went
  M2_iter=300 (round 1) -> M2_iter=1000 (step 1) -> M2_iter=300 (step 2). At h = 15
  M2_iter=300 (0.0200) leads M1_lambda=100 (0.0194), M1_lambda=10 (0.0191) and M2_iter=1000
  (0.0190) by a fraction of
  one bootstrap standard error (about 0.006); at h = 30 M2_iter=300 (0.0233) leads M2_iter=1000
  (0.0223) by under a fifth of one. Small reading changes move the choice; the holdout, not
  this ranking, is the test.
- **Pooled IC mixes year-level shifts.** The registered statistic ranks all 2016-2018 decisions
  together. With a heavy ridge penalty the forecast's spread inside a year is tiny next to the
  change of the fitted intercept from one yearly fit to the next, so the pooled IC of
  M1_lambda=1000 and 10000 falls below each of their single-year ICs. Ranked inside years (the
  year-demeaned column) M1_lambda=1000 (0.0206) would be chosen at h = 15 instead of
  M2_iter=300 (0.0200); at h = 30 M2_iter=300 stays first. The README rule is followed.
- **Money fails as the README expected.** IC is positive (t 3.3 at 15 minutes, 2.6 at 30) but
  the primary rule nets +0.07 rt per trade at 15 minutes (daily NW t 0.25) and +0.09 rt at 30
  (t 0.19); gross per trade is about 1.1 rt, so the edge is the size of the cost, not three
  times it. Entry one bar later turns both negative (-0.33 and -0.22 rt), and without the best 1%
  of trades both are negative. The secondary rule (|forecast| >= 3 rt) nets +1.68 rt at 15
  minutes (t 1.24) on only 0.35 trades a day and +0.33 rt (t 0.61) at 30.
- **What drives the forecast.** Permutation importance is spread thin (no input above 0.004 IC);
  the auction clock (`to_auction`, `since_auction`) ranks high at both horizons, which may be a
  time-of-day effect on auction days rather than information. The model is long 67-68% of the
  time and its daily P&L correlates 0.12-0.14 with ZN's own daily return: part of the P&L is a
  long-duration exposure, not timing.
- **Replication is mixed:** ZF reproduces (pooled IC 0.025 and 0.033, t near 4); ZB does not
  (0.007 and 0.008, t about 1, 2017 negative at both horizons).
- **Event clocks** follow the calendar's actual times (step 2); before 2013 FOMC statements
  were at 14:15 or 12:30, so `to_fomc` and `since_fomc` mean slightly different things across
  years. `to_bls` and `since_bls` are 0 at 08:30 on release days and the cap otherwise;
  `since_fomc` and `to_fomc` are at the cap on all but about 8 sessions a year.
- **Target outliers.** The target is not winsorised (the README does not say to); squared-error
  fits are pulled by release minutes. The worst days are 2016-02-05 (15 minutes) and 2016-09-02
  (30 minutes), both payroll days.
- Session selection uses the whole session's bar coverage (to 15:00), as registered: it is a
  sample filter that peeks at whether bars exist later that day, not at their values;
  `days_to_me` counts the month's remaining sessions from the extract's session list (a holiday
  calendar known in advance).
- Correlation with the live sleeves is not computed: no sleeve P&L in the extract.
- **Block F adds nothing to the forecast.** With F the pooled IC moves by +0.0007 (t 0.26) at 15
  minutes and -0.0014 (t -0.36) at 30; `f_gamma_oi` ranks 71st-72nd of 72 and `f_oi_cp_atm1`
  22nd-61st. At 30 minutes the primary rule with F nets +0.99 rt (daily NW t 1.99) against +0.09
  without; with an unchanged IC that is a different draw of which trades cross the threshold,
  not a better forecast (the same refit at 15 minutes does worse than A-E). Noise unless the
  holdout says otherwise; F never decides.
- **Block F was fixed late.** It was added after the A-E result was read (the option data
  arrived later), so readings 18-21 were fixed with the A-E numbers known, though before any F
  number was seen; F1 (unsigned gamma) was changed after the first F result was seen, to agree
  with the Codex build (the lead kept it, step 2). The raw OI levels drift with the market's
  size over 2010-2018. The extract's `oi_expiries.parquet` holds contract rows dated after 2018;
  nothing here uses it.
- **Bitwise comparison is pending.** The UTC-time hashes equal Codex's for every year (same
  sessions and grid rows); the matrix hashes cannot match until Codex adopts R6, R8 and the R4
  actual clocks. Even then the float32 hash can differ in the last bit from a different
  summation order in the standardiser; the round6 hash is the one to compare.
