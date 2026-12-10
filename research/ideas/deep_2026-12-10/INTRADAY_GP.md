# Intraday forecast + optimal trading: can low IC become Sharpe? (2026-12-10)

Research agent report, saved by Claude from the agent's final message (subagents cannot write .md files).
Data: development extracts only (to 2018-12-31). The 2016-2018 numbers are INTRA-1's tuning years, which
chose the M2-300 model: **seen data, not evidence**. Costs only as ratios (round trip RT, or to gross).

## 0. Answer in five lines

1. **INTRA-1 lost money because of its trading rule, not because its IC was too low.** The top-decile rule
   used 10% of the decisions and paid a full round trip on each 30-minute bet. The same forecast held as a
   smooth position (partial adjustment plus a no-trade band) has a realised **net Sharpe of about 1.3 at
   desk-v1** on 2016-18 (gross about 1.8; cost about 0.3 of gross). The top-decile rule nets about 0.
2. **More tenors add almost nothing**: tenor returns and forecasts move together (correlation 0.6-0.9; about
   1.3 effective targets). Curve factors and the red pack cost 2.5-12x more per unit of move; curve IC about
   0.017.
3. **The binding problem is forecast decay, not cost.** At INTRA-1's out-of-sample ICs the arithmetic gives
   about 1.5 net in 2019-22, about 0.5 in 2023-24 and about -1 in 2025-26 (2022, 2024, 2026 negative IC).
4. **Net 1.5 needs a stable Spearman IC of about 0.026 a year at desk-v1** (0.021 at the desk-v2 ratio); net
   1.0 needs about 0.020 (0.015). Nothing in the record after 2022 reaches this.
5. **GP / no-trade band was never applied to the INTRA-1 forecast: the one gap in the record.** INTRA-1's own
   forecast already fails the recent IC bar (2023-24 mean 0.0135), so any card must first show a new forecast
   with recent IC >= 0.020 before money is computed.

## 1. Why INTRA-1's money failed

Rule: trade sign(forecast) when |forecast| is in the in-sample top decile, hold 30 minutes, one position at a
time (1.9-3 trades a day; 90% of the information never traded). Gross per trade about 1.07-1.09 RT in tuning
(net about 0) and about 0.33 RT in holdout A. The tail of the forecast is its noisiest part (holdout A's top
decile earned less than deciles 8-9). Holdout A's loss came almost entirely from 2022 (IC -0.019).

Never tested: GP or a band on the INTRA-1 forecast. AGG-1 (band on fast on/off edges) and CASHPANEL-GP (aim
slower than the alpha) failed for reasons that do not apply here.

## 2. Fundamental-law budget (development; 2016-18 seen)

| Target | sd30/RT 2010-18 / 2016-18 | IC 30m Spearman / Pearson | Gross SR, proportional |
|---|---|---|---|
| ZN 30m | 17.8 / 14.6 | 0.023 / 0.035 | 2.40 analytic / 2.41 realised |
| ZN 15m | 12.9 / 10.7 | 0.020 / 0.027 | 2.23 |
| ZF 30m | 21.3 / 18.3 | 0.033 / 0.037 | 2.10 |
| ZB 30m | 27.3 / 24.3 | 0.008 / 0.014 | 1.02 |
| PC2 slope / PC3 curvature | 5.7 / 2.7 (2016-18) | curve IC about 0.017 | - |
| SOFR/ED red pack (tick-v1) | 1.5 / 1.2 | - | - |

Gross Sharpe is about 2.4 with IC 0.02 because the position is rebalanced every 5 minutes: the forecast
correlates about 0.022 with each next 5-minute step, 72 steps a day (0.022 x sqrt(18,144) about 3.0, about
2.4 after volatility clustering). Tenor correlations: ZF-ZN 0.94, ZN-ZB 0.89, ZT-ZN 0.70-0.79; eigenvalues
5.25, 0.54, 0.14; PC1 88-90% of variance. The ZF forecast predicts ZN better than ZN's own (0.032 vs 0.024).
A level plus slope book is at most about 1.4 net on the seen years.

## 3. Cost drag and the rule

kappa = cost-to-information ratio (kappa = 1 is desk-v1 on ZN at INTRA-1's tuning IC; about 1/3 is the desk-v2
ratio, reported only). Forecast autocorrelation 0.80 / 0.74 / 0.60 / 0.44 at 5 / 10 / 30 / 60 minutes
(half-life about 16 minutes); the alpha lasts more than an hour (lags 6-11 add 0.23 to the 0.34 30-minute
slope). Slow alpha is why partial adjustment works here.

| kappa | Best net (gross) | Speed / band (sd) | Turnover, sd-units a day | Cost/gross | Proportional net |
|---|---|---|---|---|---|
| 0.1 | 2.22 (2.35) | 0.3 / 0 | 9.9 | 0.06 | 2.05 |
| 0.33 | 1.99 (2.28) | 0.3 / 0.25 | 6.2 | 0.13 | 1.22 |
| **1.0** | **1.56 (2.09)** | **0.2 / 0.5** | **3.2** | **0.25** | **-1.14** |
| 2.0 | 1.12 | 0.3 / 1.0 | 2.2 | 0.40 | -4.7 |
| 3.0 | 0.79 | 0.3 / 1.5 | 1.2 | 0.49 | -8.2 |

Realised check (recomputed INTRA-1 forecasts, seen years 2016-18):

| Rule | Gross realised (expected) | Net realised | By year 16 / 17 / 18 | Net without best 1% of days |
|---|---|---|---|---|
| ZN, speed 0.2 / band 0.5, kappa 1 | 1.83 (2.09) | **1.28** | 2.15 / 0.04 / 1.02 | 0.60 |
| ZN, speed 0.3 / band 0.25, kappa 1/3 | 2.00 (2.28) | 1.70 | 2.51 / 0.70 / 1.54 | 1.11 |
| ZF, speed 0.2 / band 0.5, kappa 1 | 1.80 (1.82) | 1.41 | 1.90 / 1.00 / 1.16 | 0.71 |
| ZN proportional, kappa 1 | 2.41 (2.40) | -1.25 | | |

Fat tails: the best day is about 17% of net; dropping the top 1% of days halves it.

Implied net at INTRA-1's known out-of-sample ICs (net about 1.83m - 0.55 at desk-v1, m = IC / 0.0233):

| Window | Mean IC (30m) | Implied net, desk-v1 | desk-v2 ratio |
|---|---|---|---|
| 2016-18 (seen) | 0.023 | 1.2 | 1.6 |
| 2019-22 (INTRA-1 holdout A) | 0.026 (2022 -0.019) | 1.5 (2022 about -2.1) | 1.9 |
| 2023-24 (recent) | 0.0135 | 0.5 | 0.9 |
| 2025-26 (INTRA-1 holdout B) | -0.007 | -1.1 | -0.9 |

## 4. IC needed

| Target net Sharpe | IC at desk-v1 | IC at desk-v2 ratio |
|---|---|---|
| 1.5 | 0.026 | 0.021 |
| 1.0 | 0.020 | 0.015 |

ICs of 0.020-0.035 were reached in 2016-2021 (INTRA-1 ZN/ZF; ZF best). Nothing reaches 0.020 after 2022
(INTRA-1 holdout B 0.007; GK-112C, ONI-1, SEAS-1b, OFI-1b decayed too; INTRA-2 0.07-0.12 to 0.02; CHART-2
0.016). Plausibility of net >= 1.0 with a better forecast: roughly 1 in 4, conditional on a recent-IC check.

## 5. Conditional card INTRA-GP-1 (draft)

Level target (mean of ZN and ZF 30-minute yield changes, each scaled by its trailing 60-session sd at the same
clock), INTRA-1 blocks A-E as frozen, equal-weight ensemble of ridge (lambda = 100n), sign-ensemble and INTRA-1
M2, annual expanding refit from 2010-06; trade ZN with x* = f / sd_fit clipped to +-3 units, at each 5-minute
decision 08:30-14:25 move by 0.2 x (gap beyond a 0.5 band), fill at the close of minute t+1, flat at 14:55.
Stage 0 kill: primary Spearman IC >= 0.020 pooled 2014-18 AND >= 0.020 pooled 2023-24, before any money.
Pass: development net >= 1.0, NW t >= 2.0, no year > 40% of net, positive without the best 1% of days;
validation >= 0.7 with >= 3 of 4 years positive; recent >= 0.5; net > 0 at 2x desk-v1 and with a one-bar-later
fill. 2025-26 is a reused holdout (INTRA-1 read it); only a forward ledger can validate. Expected: with
INTRA-1's ICs it would pass development, pass validation with a large 2022 loss and fail recent.

Caveats: every 2016-18 number comes from the window that chose the model; the rule constants were the grid
optimum on that window; costs linear at the 3k rate.
