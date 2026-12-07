# INTRA-1 round 1: Claude build (development only)

Run `claude-intra1-r1-20261207` (2026-12-07T07:38:21+00:00). Pre-registration `../README.md`; brief `runs/briefs/intra1_r1.md`. Code `intra1.py`, tests `test_intra1.py`.

**2016-2018 is the tuning window: it chose the model and is seen data, not evidence. Only holdout A (2019-2022) decides.**

Costs: desk-v1 at USD 3k DV01 per order, shown only as multiples of the round trip (rt).

## Grid

| year | sessions | dropped roll | dropped half day | dropped coverage | kept | decisions |
|---|---|---|---|---|---|---|
| 2010 | 148 | 2 | 5 | 1 | 140 | 10080 |
| 2011 | 258 | 4 | 7 | 0 | 247 | 17784 |
| 2012 | 258 | 4 | 8 | 1 | 245 | 17640 |
| 2013 | 252 | 4 | 2 | 1 | 245 | 17640 |
| 2014 | 255 | 4 | 4 | 3 | 244 | 17568 |
| 2015 | 259 | 4 | 9 | 0 | 246 | 17712 |
| 2016 | 258 | 4 | 7 | 2 | 245 | 17640 |
| 2017 | 257 | 4 | 7 | 1 | 245 | 17640 |
| 2018 | 258 | 4 | 8 | 2 | 244 | 17568 |
| all | 2203 | 34 | 57 | 11 | 2101 | 151272 |

## Walk-forward out-of-sample IC (Spearman; t = IC / session-block bootstrap sd)

### h = 15 minutes

| model | 2016 | 2017 | 2018 | pooled 2016-18 | t pooled | pooled, forecast demeaned by year (diagnostic) |
|---|---|---|---|---|---|---|
| M1_lambda=1 | 0.0122 (t 1.16) | 0.0139 (t 1.34) | 0.0238 (t 2.34) | 0.0162 | 2.57 | 0.0160 |
| M1_lambda=10 | 0.0131 (t 1.23) | 0.0213 (t 2.19) | 0.0252 (t 2.52) | 0.0193 | 3.20 | 0.0189 |
| M1_lambda=100 | 0.0148 (t 1.42) | 0.0239 (t 2.51) | 0.0262 (t 2.58) | 0.0195 | 3.08 | 0.0206 |
| M1_lambda=1000 | 0.0151 (t 1.45) | 0.0240 (t 2.52) | 0.0263 (t 2.58) | 0.0096 | 1.29 | 0.0209 |
| M1_lambda=10000 | 0.0151 (t 1.46) | 0.0240 (t 2.51) | 0.0263 (t 2.58) | 0.0082 | 1.09 | 0.0209 |
| M2_iter=100 | 0.0238 (t 2.35) | 0.0071 (t 0.67) | 0.0193 (t 1.97) | 0.0171 | 2.81 | 0.0170 |
| M2_iter=300 **(chosen)** | 0.0231 (t 2.32) | 0.0108 (t 1.02) | 0.0269 (t 2.65) | 0.0202 | 3.28 | 0.0203 |
| M2_iter=1000 | 0.0174 (t 1.81) | 0.0149 (t 1.25) | 0.0238 (t 2.44) | 0.0189 | 3.07 | 0.0184 |

### h = 30 minutes

| model | 2016 | 2017 | 2018 | pooled 2016-18 | t pooled | pooled, forecast demeaned by year (diagnostic) |
|---|---|---|---|---|---|---|
| M1_lambda=1 | 0.0136 (t 0.96) | 0.0022 (t 0.16) | 0.0259 (t 1.80) | 0.0141 | 1.69 | 0.0138 |
| M1_lambda=10 | 0.0132 (t 0.94) | 0.0095 (t 0.72) | 0.0210 (t 1.47) | 0.0149 | 1.85 | 0.0146 |
| M1_lambda=100 | 0.0131 (t 0.95) | 0.0135 (t 1.09) | 0.0202 (t 1.44) | 0.0144 | 1.67 | 0.0154 |
| M1_lambda=1000 | 0.0130 (t 0.95) | 0.0142 (t 1.16) | 0.0202 (t 1.44) | 0.0088 | 0.90 | 0.0155 |
| M1_lambda=10000 | 0.0130 (t 0.95) | 0.0143 (t 1.17) | 0.0202 (t 1.44) | 0.0031 | 0.32 | 0.0155 |
| M2_iter=100 | 0.0301 (t 2.16) | -0.0044 (t -0.31) | 0.0309 (t 1.98) | 0.0199 | 2.31 | 0.0196 |
| M2_iter=300 **(chosen)** | 0.0375 (t 2.43) | 0.0079 (t 0.56) | 0.0247 (t 1.53) | 0.0243 | 2.72 | 0.0242 |
| M2_iter=1000 | 0.0223 (t 1.43) | 0.0227 (t 1.56) | 0.0206 (t 1.26) | 0.0221 | 2.45 | 0.0214 |

## Choice

- h = 15: **M2_iter=300** (highest pooled 2016-2018 walk-forward OOS Spearman IC among M1 x 5 penalties and M2 x 3 iteration counts, per horizon (README section 2)).
- h = 30: **M2_iter=300** (highest pooled 2016-2018 walk-forward OOS Spearman IC among M1 x 5 penalties and M2 x 3 iteration counts, per horizon (README section 2)).

Money of every spec (primary rule; reported, never used to choose):

| h | model | trades/day | gross/trade (rt) | net/trade (rt) | daily net bp | NW t |
|---|---|---|---|---|---|---|
| 15 | M1_lambda=1 | 2.50 | 0.85 | -0.15 | -0.0198 | -0.52 |
| 15 | M1_lambda=10 | 2.72 | 0.66 | -0.34 | -0.0495 | -1.12 |
| 15 | M1_lambda=100 | 2.88 | 0.75 | -0.25 | -0.0392 | -0.93 |
| 15 | M1_lambda=1000 | 2.89 | 0.76 | -0.24 | -0.0377 | -0.88 |
| 15 | M1_lambda=10000 | 2.90 | 0.76 | -0.24 | -0.0380 | -0.89 |
| 15 | M2_iter=100 | 2.76 | 0.78 | -0.22 | -0.0336 | -0.74 |
| 15 | M2_iter=300 | 2.94 | 1.20 | 0.20 | 0.0317 | 0.74 |
| 15 | M2_iter=1000 | 3.16 | 1.04 | 0.04 | 0.0065 | 0.13 |
| 30 | M1_lambda=1 | 1.60 | 0.96 | -0.04 | -0.0039 | -0.09 |
| 30 | M1_lambda=10 | 1.79 | 0.53 | -0.47 | -0.0454 | -1.08 |
| 30 | M1_lambda=100 | 1.94 | 0.45 | -0.55 | -0.0584 | -1.30 |
| 30 | M1_lambda=1000 | 1.96 | 0.44 | -0.56 | -0.0600 | -1.38 |
| 30 | M1_lambda=10000 | 1.97 | 0.47 | -0.53 | -0.0569 | -1.30 |
| 30 | M2_iter=100 | 1.91 | 0.62 | -0.38 | -0.0400 | -0.88 |
| 30 | M2_iter=300 | 1.84 | 0.66 | -0.34 | -0.0335 | -0.64 |
| 30 | M2_iter=1000 | 1.99 | 1.23 | 0.23 | 0.0245 | 0.46 |

## Chosen model: tuning-window money statistics (seen, not evidence)

### h = 15: M2_iter=300

| rule | trades | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | daily net bp | USD/day at 3k | daily net NW t | worst day |
|---|---|---|---|---|---|---|---|---|---|
| primary (top decile of in-sample abs forecast) | 2155 | 2.94 | 1.20 | 0.20 | 0.463 | 0.0317 | 95 | 0.74 | 2016-09-02 (-8.74 bp) |
| secondary (abs forecast >= 3 rt) | 246 | 0.34 | 3.43 | 2.43 | 0.565 | 0.0442 | 133 | 1.63 | 2016-09-02 (-5.02 bp) |

Primary rule: turnover 17616 USD DV01 a day; long share 0.69; correlation of daily P&L with ZN's daily (15:00-15:00) return 0.173; entry one bar later: net/trade -0.17 rt; best day share of total net 0.410; net/trade without the best 1% of trades -0.38 rt. Correlation with the live sleeves: not computed (no sleeve P&L in the extract).

IC by year: 2016 0.0231 (t 2.32), 2017 0.0108 (t 1.02), 2018 0.0269 (t 2.65); in-sample thresholds (bp): 2016 0.0910, 2017 0.0845, 2018 0.0747; OOS forecast sd 0.0465 bp.

By year (primary rule):

| year | trades | net/trade (rt) | daily net bp | NW t |
|---|---|---|---|---|
| 2016 | 869 | 1.09 | 0.2097 | 2.26 |
| 2017 | 550 | -0.88 | -0.1074 | -1.83 |
| 2018 | 736 | -0.05 | -0.0074 | -0.13 |

P&L by hour of decision (New York, primary rule):

| hour | trades | gross/trade (rt) | net sum bp |
|---|---|---|---|
| 8 | 184 | 1.39 | 3.93 |
| 9 | 319 | 1.95 | 16.53 |
| 10 | 400 | 0.95 | -1.10 |
| 11 | 349 | 1.22 | 4.25 |
| 12 | 256 | 0.64 | -5.00 |
| 13 | 439 | 0.69 | -7.31 |
| 14 | 208 | 2.06 | 11.97 |

Realised target by forecast decile (pooled 2016-2018, yield bp):

| decile | n | forecast mean | realised mean | t |
|---|---|---|---|---|
| 1 | 5285 | -0.0733 | -0.0258 | -2.82 |
| 2 | 5285 | -0.0286 | -0.0120 | -1.59 |
| 3 | 5285 | -0.0138 | -0.0032 | -0.42 |
| 4 | 5284 | -0.0035 | -0.0049 | -0.68 |
| 5 | 5285 | 0.0054 | 0.0003 | 0.05 |
| 6 | 5285 | 0.0140 | 0.0093 | 1.27 |
| 7 | 5284 | 0.0234 | 0.0059 | 0.78 |
| 8 | 5285 | 0.0349 | 0.0103 | 1.38 |
| 9 | 5285 | 0.0521 | 0.0165 | 2.02 |
| 10 | 5285 | 0.0965 | 0.0273 | 2.72 |

Permutation importance (drop in pooled IC, top 15):

| input | IC drop |
|---|---|
| `to_auction` | 0.0029 |
| `ret_ES_60m` | 0.0025 |
| `since_auction` | 0.0025 |
| `pos_day_range` | 0.0022 |
| `ret_ZT_sprev15` | 0.0020 |
| `ret_ZB_5m` | 0.0017 |
| `resid_zn_60m` | 0.0016 |
| `ret_ZB_60m` | 0.0016 |
| `on_range_bp` | 0.0016 |
| `ret_6E_s0820` | 0.0013 |
| `dow` | 0.0012 |
| `ret_ES_5m` | 0.0010 |
| `ret_GC_s0820` | 0.0009 |
| `since_bls` | 0.0007 |
| `ret_ZT_5m` | 0.0007 |

### h = 30: M2_iter=300

| rule | trades | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | daily net bp | USD/day at 3k | daily net NW t | worst day |
|---|---|---|---|---|---|---|---|---|---|
| primary (top decile of in-sample abs forecast) | 1348 | 1.84 | 0.66 | -0.34 | 0.462 | -0.0335 | -101 | -0.64 | 2016-09-02 (-10.12 bp) |
| secondary (abs forecast >= 3 rt) | 1040 | 1.42 | 1.48 | 0.48 | 0.473 | 0.0366 | 110 | 0.82 | 2016-09-02 (-10.12 bp) |

Primary rule: turnover 11019 USD DV01 a day; long share 0.65; correlation of daily P&L with ZN's daily (15:00-15:00) return 0.121; entry one bar later: net/trade -0.54 rt; best day share of total net -0.283; net/trade without the best 1% of trades -1.11 rt. Correlation with the live sleeves: not computed (no sleeve P&L in the extract).

IC by year: 2016 0.0375 (t 2.43), 2017 0.0079 (t 0.56), 2018 0.0247 (t 1.53); in-sample thresholds (bp): 2016 0.1603, 2017 0.1462, 2018 0.1303; OOS forecast sd 0.0810 bp.

By year (primary rule):

| year | trades | net/trade (rt) | daily net bp | NW t |
|---|---|---|---|---|
| 2016 | 631 | 0.35 | 0.0494 | 0.44 |
| 2017 | 285 | 0.18 | 0.0112 | 0.14 |
| 2018 | 432 | -1.68 | -0.1617 | -2.37 |

P&L by hour of decision (New York, primary rule):

| hour | trades | gross/trade (rt) | net sum bp |
|---|---|---|---|
| 8 | 94 | 0.26 | -3.77 |
| 9 | 189 | 1.75 | 7.74 |
| 10 | 190 | -0.01 | -10.48 |
| 11 | 215 | -0.40 | -16.34 |
| 12 | 227 | 1.28 | 3.42 |
| 13 | 291 | 0.40 | -9.53 |
| 14 | 142 | 1.57 | 4.38 |

Realised target by forecast decile (pooled 2016-2018, yield bp):

| decile | n | forecast mean | realised mean | t |
|---|---|---|---|---|
| 1 | 5285 | -0.1345 | -0.0572 | -4.70 |
| 2 | 5285 | -0.0507 | -0.0135 | -1.26 |
| 3 | 5285 | -0.0249 | 0.0116 | 1.16 |
| 4 | 5284 | -0.0063 | -0.0004 | -0.03 |
| 5 | 5285 | 0.0096 | -0.0105 | -1.02 |
| 6 | 5285 | 0.0249 | 0.0153 | 1.52 |
| 7 | 5284 | 0.0411 | 0.0181 | 1.79 |
| 8 | 5285 | 0.0607 | 0.0070 | 0.65 |
| 9 | 5285 | 0.0898 | 0.0391 | 3.52 |
| 10 | 5285 | 0.1604 | 0.0379 | 2.79 |

Permutation importance (drop in pooled IC, top 15):

| input | IC drop |
|---|---|
| `to_auction` | 0.0030 |
| `ret_ES_s0820` | 0.0023 |
| `ret_ZT_sprev15` | 0.0022 |
| `vol30_rel` | 0.0022 |
| `ret_ZB_5m` | 0.0018 |
| `ret_ES_5m` | 0.0016 |
| `since_auction` | 0.0016 |
| `ret_ZF_sprev15` | 0.0015 |
| `resid_zn_60m` | 0.0013 |
| `since_bls` | 0.0013 |
| `pos_day_range` | 0.0012 |
| `ret_CL_60m` | 0.0012 |
| `ret_ES_60m` | 0.0011 |
| `ret_ZT_s0820` | 0.0011 |
| `to_fomc` | 0.0010 |

## Replication on ZF and ZB (same frozen pipeline; never decides)

| root | h | model | IC 2016 | IC 2017 | IC 2018 | IC pooled (t) | net/trade (rt) | daily net NW t |
|---|---|---|---|---|---|---|---|---|
| ZF | 15 | M2_iter=300 | 0.0362 | 0.0025 | 0.0282 | 0.0242 (3.85) | 0.11 | 0.30 |
| ZF | 30 | M2_iter=300 | 0.0442 | 0.0107 | 0.0393 | 0.0334 (3.92) | 0.60 | 0.94 |
| ZB | 15 | M2_iter=300 | 0.0071 | -0.0105 | 0.0207 | 0.0060 (0.95) | -0.72 | -1.78 |
| ZB | 30 | M2_iter=300 | 0.0077 | -0.0200 | 0.0279 | 0.0043 (0.48) | -0.32 | -0.46 |

## Block F (secondary; never decides)

The chosen spec per horizon refitted with the two option inputs appended (blocks A-F, 72 inputs), same walk-forward, standardisation, seed and trade rules. 2016-2018 is the tuning window: it chose the model and is seen data, not evidence. Only holdout A (2019-2022) decides. Readings 18-21 define the inputs.

Inputs: 2101 kept sessions; OI date = the previous session in 0.975 of them (at most 3 sessions skipped); IV date = the previous session in 0.188, two sessions back in 0.786 (the IV file is stamped about noon of the next day); next-contract options used on 121 sessions; missing (set to 0): `f_oi_cp_atm1` 0.0033, `f_gamma_oi` 0.0038.

| h | model | IC 2016 | IC 2017 | IC 2018 | IC pooled (t) | IC pooled A-E (t) | IC with F less A-E (t) |
|---|---|---|---|---|---|---|---|
| 15 | M2_iter=300+F | 0.0218 | 0.0188 | 0.0228 | 0.0211 (3.40) | 0.0202 (3.28) | 0.0009 (0.38) |
| 30 | M2_iter=300+F | 0.0318 | 0.0178 | 0.0202 | 0.0236 (2.62) | 0.0243 (2.72) | -0.0007 (-0.18) |

| h | model | rule | trades/day | gross/trade (rt) | net/trade (rt) | hit (net) | daily net bp | daily net NW t | one bar later net/trade (rt) |
|---|---|---|---|---|---|---|---|---|---|
| 15 | M2_iter=300+F | primary | 2.96 | 1.16 | 0.16 | 0.455 | 0.0265 | 0.59 | -0.15 |
| 15 | M2_iter=300+F | secondary k=3 | 0.36 | 2.79 | 1.79 | 0.532 | 0.0354 | 1.39 | 1.10 |
| 15 | M2_iter=300 | primary | 2.94 | 1.20 | 0.20 | 0.463 | 0.0317 | 0.74 | -0.17 |
| 15 | M2_iter=300 | secondary k=3 | 0.34 | 3.43 | 2.43 | 0.565 | 0.0442 | 1.63 | 1.50 |
| 30 | M2_iter=300+F | primary | 1.86 | 1.66 | 0.66 | 0.475 | 0.0663 | 1.37 | 0.09 |
| 30 | M2_iter=300+F | secondary k=3 | 1.44 | 2.10 | 1.10 | 0.474 | 0.0865 | 1.98 | 0.64 |
| 30 | M2_iter=300 | primary | 1.84 | 0.66 | -0.34 | 0.462 | -0.0335 | -0.64 | -0.54 |
| 30 | M2_iter=300 | secondary k=3 | 1.42 | 1.48 | 0.48 | 0.473 | 0.0366 | 0.82 | 0.04 |

Permutation importance of the F inputs (drop in pooled IC; rank of 72):

- h = 15: `f_gamma_oi` 0.0009 (rank 15); `f_oi_cp_atm1` -0.0004 (rank 62). Top 5 with F: `to_auction` 0.0027, `since_auction` 0.0021, `resid_zn_60m` 0.0021, `ret_6E_s0820` 0.0021, `ret_ZT_sprev15` 0.0019.
- h = 30: `f_gamma_oi` 0.0019 (rank 7); `f_oi_cp_atm1` 0.0004 (rank 29). Top 5 with F: `to_auction` 0.0029, `vol30_rel` 0.0024, `ret_ZB_5m` 0.0023, `resid_zn_60m` 0.0022, `ret_ZT_sprev15` 0.0021.

## Matrix hashes (standardised, per predicted year)

- h = 15, 2016: float32 `c3c8c602d0157887`, round5 `f1e3d7301f569fa5`
- h = 15, 2017: float32 `7b8da33ca209d032`, round5 `f712bde41bba489d`
- h = 15, 2018: float32 `2e0d86a1c26bd871`, round5 `173845215e06dbe9`
- h = 30, 2016: float32 `e91808375441c71a`, round5 `d8e6408ac72367f2`
- h = 30, 2017: float32 `917012f2b1186eec`, round5 `2dc467ff207d74d3`
- h = 30, 2018: float32 `13d9cbe62653296a`, round5 `04edac69027a5cfb`

## Readings

Choices the README and brief leave open, fixed before the tuning result was read:

1. **Clock.** Bars are placed at their close; offsets count minutes from 18:00 New York of the
   previous calendar day. Prices are forward-filled inside a session and contract only.
2. **Fill and exit.** Fill at the close of the minute ending t+1, exit at the close of the minute
   ending t+1+h (README section 1). The 14:25 decision at h = 30 therefore exits at 14:56, one
   minute after the "flat by 14:55" in the README; the literal target definition is kept.
3. **Dropped sessions** (in this order): `roll` = ZN front differs from the previous session's;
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
   closing in (08:20, t]. Both positions are clipped to [0, 1] ("0-1" in the README);
   `on_range_bp` = (high / low - 1) x 1e4 / 6.3.
8. **Events:** BLS 08:30 releases (every row of `us_bls_0830.csv`); coupon auctions at their
   `closing_time_comp` (13:00, a few 11:30), floating-rate notes excluded; FOMC statements with
   `scheduled = 1` at `statement_et`; Fed Treasury operations at `closeTime`, agency-debt
   operations excluded. `since_E` counts an event at t itself (0); `to_E` only events after t;
   `evt_in_h` = any event in (t, t+1+h].
9. **days_to_me** = ZN sessions after today in the same calendar month; **refund_wk** = the
   ISO week (Mon-Fri) of a February, May, August or November original 10-year note auction.
10. **prev_target_h** = the target of the latest grid decision t' with t'+1+h <= t (t' = t-20 at
    h = 15, t-35 at h = 30), same session. **sum_ret5_session** = the running sum over the
    session's grid times up to t of sign(`ret_ZN_5m`) (the count of up minus down 5-minute
    intervals since 08:25); read "signed" as the sign. This is the reading most likely to differ
    from the other build.
11. **Standardisation:** 1st/99th percentiles by numpy's linear interpolation on training rows,
    then mean and population sd of the clipped training values; an input with zero training sd
    is set to 0. Missing after the in-session forward fill becomes 0.
12. **Models:** sklearn `Ridge(alpha = lambda x n_train)` with an intercept, on the raw target
    (yield bp, not winsorised); `HistGradientBoostingRegressor` exactly as registered (squared
    error, other settings at sklearn defaults, random_state 20261207).
13. **Choice:** per horizon, the spec with the highest pooled 2016-2018 IC (README: "one model
    per horizon").
14. **IC bootstrap:** circular moving blocks of 5 consecutive kept sessions, ceil(S/5) blocks per
    draw truncated to S sessions, 2000 draws, seed 20261207 (same draws for every spec); ranks are
    recomputed in each draw; t = IC / bootstrap sd.
15. **Trade rule:** a decision at t is skipped while a position is open (t < its exit minute
    t'+1+h); the threshold is the 90th percentile of |fitted| on the training rows of the fit that
    made the forecast. Net = gross - one round trip (two orders at USD 3k DV01).
16. **Matrix hash:** SHA-256 of the standardised rows of each predicted year (columns in the
    order of `input_names`, rows by session then time), as float32 bytes and as float64 rounded to
    5 decimals.
17. **Replication (ZF, ZB):** the same code with the traded root replaced: target, block C, block
    E, dropped sessions and the residual use the replicated root (residual on ZT and ZN for ZF, on
    ZF and ZN for ZB); blocks A, B and D unchanged; model and hyperparameter frozen from ZN.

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
21. **`f_gamma_oi`** = sum over the same options of (+1 call, -1 put) x OI x Black-76 gamma per
    point of the futures, with F_T, the strike, that series' ATM IV (`atm_iv_ann`; the date's
    median ATM IV when the series has none) and the time from 08:20 on S to `expiry_at` (zero
    rate). It is the calls-less-puts ("dealers long calls, short puts") sign convention; an
    unsigned total would be the other reading. The two inputs are both computed from the same
    near-the-money OI, so they are close to collinear (Spearman about 0.95 over sessions).

## Doubts

- **The choice is close to a coin flip.** At h = 15 the top pooled ICs (M2_iter=300 0.0202,
  M1_lambda=100 0.0195, M1_lambda=10 0.0193, M2_iter=1000 0.0189) differ by much less than one
  bootstrap standard error (about 0.006); at h = 30 M2_iter=300 (0.0243) leads M2_iter=1000
  (0.0221) and M2_iter=100 (0.0199) by under half a standard error. Another build with slightly
  different readings may pick another spec.
- **Pooled IC mixes year-level shifts.** The registered statistic ranks all 2016-2018 decisions
  together. With a heavy ridge penalty the forecast's spread inside a year is tiny next to the
  change of the fitted intercept from one yearly fit to the next, so the pooled IC of
  M1_lambda=1000 and 10000 falls below each of their single-year ICs (the year-demeaned column
  shows what the ranking inside years gives). Read that way, M1_lambda=1000 (0.0209) would be
  chosen at h = 15 instead of M2_iter=300 (0.0203); at h = 30 M2_iter=300 stays first. The choice
  rule follows the README literally; the holdout statistic will pool four yearly fits in the
  same way.
- **Money fails as the README expected.** IC is positive (t 3.3 at 15 minutes, 2.7 at 30) but
  the primary rule's net per trade is +0.20 rt at 15 minutes (daily NW t 0.74, all of it from
  2016; negative in 2017 and 2018; negative one bar later and without the best 1% of trades) and
  -0.34 rt at 30 minutes. Gross per trade is about 1 rt: the edge is the size of the cost, not
  three times it.
- **What drives the forecast.** Permutation importance is spread thin (no input above 0.003 IC);
  the top inputs at both horizons are the auction clock (`to_auction`, `since_auction`), which
  may be a time-of-day effect on auction days rather than information. The model is long 65-69%
  of the time and its daily P&L correlates 0.17 (15 minutes) and 0.12 (30 minutes) with ZN's
  own daily return: part of the P&L is a long-duration exposure, not timing.
- **Replication is mixed:** ZF reproduces (pooled IC 0.024 and 0.033, t near 4), ZB does not
  (0.006 and 0.004, 2017 negative).
- **Inputs that carry nothing on this grid:** `to_bls` is always 480 (every BLS release is at
  08:30, the first decision, and `to_E` counts only events after t) and is zeroed by the
  standardiser; `since_fomc` and `to_fomc` are 480 on all but about 8 sessions a year.
- **`sum_ret5_session`** is read as a count of signs; if the other build summed the returns, the
  matrix hashes will differ on that column only (check the per-year summaries first).
- **Target outliers.** The target is not winsorised (the README does not say to); squared-error
  fits are pulled by release minutes. Worst day for both horizons is 2016-09-02 (payrolls).
- Session selection uses the whole session's bar coverage (to 15:00), as registered: it is a
  sample filter that peeks at whether bars exist later that day, not at their values;
  `days_to_me` counts the month's remaining sessions from the extract's session list (a holiday
  calendar known in advance).
- Correlation with the live sleeves is not computed: no sleeve P&L is in the extract.
- **Block F adds nothing to the IC.** With F the pooled IC moves by +0.0009 (t 0.38) at 15
  minutes and -0.0007 (t -0.18) at 30; only `f_gamma_oi` at 30 minutes ranks high in importance
  (7th of 72, 0.0019). The 30-minute primary rule does turn from -0.34 to +0.66 rt net per trade
  (daily NW t 1.37), but with an unchanged IC that is a different draw of which trades cross the
  threshold, not a better forecast: the same refit at 15 minutes loses money against A-E. Read
  it as noise unless the holdout says otherwise (and F never decides).
- **Block F** was added after the A-E result was read (the option data arrived later), so its
  readings 18-21 were fixed with the A-E numbers known, though before any F number was seen.
  The raw OI levels drift with the market's size over 2010-2018 (the training-window
  standardisation does not remove that). The extract's `oi_expiries.parquet` holds contract rows
  dated after 2018 (listings to 2026); it was not read beyond its first rows and nothing here
  uses it.
