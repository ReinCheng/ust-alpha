# L0 batch 43 screen F: CASHPANEL-WF-1 (Claude, build F)

Pre-registration: `research/signals/L0/batch_2026-12-09_b43_breadth2.md`; exact rule:
card 6 of `research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`. Candidate
`CASHPANEL-WF-1/H1/b43f`,
run `claude-r1-20261209`. Code: `run_b43f.py`; tests: `test_run_b43f.py`.

## Data rulings (written before any return was computed)

- R1 sample: FedInvest prices 2011-07-01..2024-12-31 (the loader asserts the latest date is before 2025-01-01). SOMA lending, reference rates and FedInvest are read by year partition 2011-2024 only; the SOMA weekly, MSPD strips and buyback CSVs and the auction and security tables are filtered to dates before 2025-01-01 right after reading.
- R2 prices and clock: features use the 13:00 FedInvest buy/sell mid (published 13:00 New York, before the 15:30 decision). Entry and exit are marked at the FedInvest end-of-day price of the session (published the next day; a proxy for a 15:30-16:00 fill, 2.5 hours after the feature snapshot). Dirty prices, yields and DV01 use T+1 settlement on the bond-market holiday calendar (ustalpha.cashrv.windows).
- R3 universe: MARKET BASED NOTE/BOND, non-callable, finite coupon, remaining 1.5-30 years at the session, a 13:00 mid and an end-of-day mark that day, 13:00 and end-of-day yields within 10 bp of each other (bad-quote screen of ustalpha.cashrv.pnl), and not the current on-the-run issue of its original tenor (2, 3, 5, 7, 10, 20, 30 years; on-the-run from the auction date, cash.on_the_run_panel). Buckets: [1.5, 3), [3, 5), [5, 7), [7, 10), [10, 20), [20, 30] remaining years (the card's 2-3 bucket starts at the universe floor 1.5).
- R4 curve: Nelson-Siegel-Svensson dirty-price fit of each session's universe (curve.fit_nss) with one tau pair frozen from curve.TAU_GRID by the smallest summed squared residual (bp) on every 5th session of 2011-07..2013-12, before the first test year. Residual = fitted minus market price over DV01, bp (positive = cheap).
- R5 residual z (3 features): z_w = (residual today - mean of the previous w sessions' residuals) / standard deviation of the previous 60 sessions' residuals, w = 5, 20, 60 (minimum 5, 15, 40 observations; standard deviation minimum 40).
- R6 age = years since original issue (security master). Sessions to the next auction of the bond's original tenor = business days to the earliest auction (new or reopening) of that tenor already announced by the session; if none is announced, the last auction of the tenor plus the median of its previous 6 gaps (causal projection). Off-the-run rank = number of newer new issues of the tenor auctioned by the session. Reopened = 1 if any reopening of the CUSIP was auctioned by the session.
- R7 index flag (the card's entry and exit flags as one signed feature): +1 if the bond was first issued in the current or previous calendar month (it enters the Bloomberg Treasury index at that month-end or did at the last), -1 if its remaining maturity falls below one year at the coming month-end; the exit side is structurally 0 in a 1.5-30 year universe. This keeps the card's count of 15 features.
- R8 coupon minus par yield = coupon minus the bond's own 13:00 yield (percent; the par yield at its maturity plus its residual). Distance to de minimis = 13:00 clean mid minus (100 - 0.25 x complete years to maturity), price points.
- R9 SOMA share = percentOutstanding of the weekly NY Fed SOMA holdings, usable from the as-of Wednesday + 2 calendar days (H.4.1 is released Thursday 16:30); a CUSIP absent from a listed week is 0. SOMA lending par = par accepted at the latest SOMA securities-lending operation published by 15:30 (0 if the CUSIP was not lent). Stripped share = stripped / outstanding in MSPD table 5 (keyed by the bond CUSIP), usable from the record month-end + 10 calendar days.
- R10 basket and CTD flag: 2 if the bond is the cheapest to deliver of a front ZT, ZF, ZN, TN (contract months from 2016-03) , ZB or UB contract, 1 if only deliverable, 0 otherwise; baskets and conversion factors from ustalpha.data.basis.deliverable_basket; CTD proxy = smallest 13:00 clean mid over conversion factor among deliverables priced that session (on-the-run issues included); front = the first quarterly month whose first day is more than 5 calendar days after the session. The derived basis panel starts in 2018 and is not used.
- R11 carry plus roll-down over 14 calendar days, bp of yield: carry = (coupon x h - dirty x GC x h x 365.25/360) / DV01 with GC the latest published rate dated before the session (EFFR before 2018-04-02, SOFR after), roll-down = 100 x (NSS zero yield at T - zero yield at T - h).
- R12 ranking: every feature is ranked within bucket and date (average ties) and mapped linearly to [-1, 1]; a missing feature is 0 (the middle rank).
- R13 target and P&L: total return from end-of-day t to end-of-day t+10 sessions per 100 par = dirty change + coupons paid - entry dirty x GC over the financed nights (ACT/360, realised rates), divided by entry DV01 = bp of yield. Target = that return minus the bucket mean of the same session (equal DV01 basket). End-of-day marks missing for up to 3 sessions are carried forward; a position whose path still has a gap is dropped (counted).
- R14 models: sklearn Ridge (intercept) and HistGradientBoostingRegressor (max_depth 3, max_iter 200, learning_rate 0.05, no early stopping, fixed seed), forecasts averaged with equal weight. The ridge penalty is chosen once from {0.1 ... 1e4} by mean daily Spearman IC on inner validation 2017-2018 after fitting on 2012-2016 (embargoed); the tree's settings are the card's. Because the penalty saw 2017-2018, the 2014-2018 test years carry that small exposure; they are for information only.
- R15 walk-forward: for test year Y, training rows are every session from 2012-01-01 whose 10-session target ends on or before the last session of Y-1 (the 10-session embargo); one fit per year, applied to every entry of Y. Test years 2014-2024; development 2014-2018, validation (decision) 2019-2024.
- R16 trading: entries on each calendar week's last session; per bucket with at least 6 candidates, long the 3 highest and short the 3 lowest forecasts (ties by CUSIP), each leg USD 3k DV01 at entry, exit after 10 sessions (two overlapping tranches). Entries whose exit falls after 2024-12-31 are not taken. P&L is attributed to the entry year.
- R17 costs: one desk-v1 order per leg at entry and at exit, at USD 3k DV01, cost bucket UST{2,3,5,7,10,20,30}YR from the bond's remaining maturity (curve.cash_bucket) on the order date; 2x cost stress doubles every order. Shorts pay the SOMA lending fee of the latest operation before entry (bp a year on entry dirty, ACT/360; 0 if not lent), i.e. are financed at GC minus the fee. Parameters are never printed or written.
- R18 statistics: daily book P&L (sum of live positions) over the span of each period's entries; annualised Sharpe = mean / sd x sqrt(252); NW t from ustalpha.eval.desk_cost.nw_t on the daily net series; a year is positive if the net P&L of positions entered in it is > 0.
- R19 placebo: 100 runs, each permuting the 15-feature vectors across CUSIPs within every date (training and test rows alike), refitting the 2019-2024 walk-forward with the frozen settings and trading it identically; the gate is the actual 2019-2024 net Sharpe above the 95th percentile of the placebo net Sharpes.
- R20 OPS-1: no statistic is conditioned on a buyback day. Entries on Treasury nominal-coupon buyback days from 2024-05-01 are skipped (none in 2024 fall on a week's last session; the count is reported). Positions are held through buyback days like any other day.
## Results (run `claude-r1-20261209`, written after the rulings above)

Latest date loaded 2024-12-31 (seal 2025-01-01 asserted). Frozen NSS taus (3.0, 8.0); ridge penalty
1.0 (inner-validation daily IC 0.048 for penalties 0.1-10, 0.045 at 1e4: flat). 3,377 sessions,
753,463 eligible bond-days, 703 weekly entries, 20,466 legs (0 dropped for mark gaps); no entry fell
on an OPS-1 buyback day (29 buyback days, 0 skipped). USD figures are per USD 3k DV01 a leg
(six pairs per bucket-week, six buckets).

| period (entry years) | Sharpe gross | Sharpe net | NW t net | net USD / yr | gross bp / pair | net bp / pair | years > 0 |
|---|---:|---:|---:|---:|---:|---:|---:|
| development 2014-2018 (information) | 0.27 | -0.14 | -0.33 | -60k | 0.043 | -0.021 | 3 of 5 |
| validation 2019-2024 (decision) | 0.78 | 0.48 | 1.32 | +312k | 0.178 | 0.111 | 3 of 6 |
| validation, 2x cost | | 0.19 | 0.52 | +123k | | | |

By entry year (net Sharpe; net USD total):

| year | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sharpe net | -1.35 | -0.84 | 1.26 | 0.03 | 1.05 | 1.34 | 1.43 | -0.23 | -0.02 | 0.63 | -0.03 |
| net USD | -799k | -379k | +495k | +12k | +372k | +399k | +1,015k | -118k | -13k | +587k | -16k |

Placebo (100 runs, feature vectors permuted across CUSIPs within each date, 2019-2024 refit): net
Sharpe median -0.88, 95th percentile -0.42, maximum -0.24; the actual 0.48 is above every run
(percentile 100).

## Decision

| gate (2019-2024) | value | pass |
|---|---:|---|
| net Sharpe >= 0.7 | 0.48 | no |
| NW t >= 2 | 1.32 | no |
| >= 4 of 6 years positive | 3 | no |
| above placebo 95th percentile | 0.48 vs -0.42 | yes |

**Fail (build F).** The model ranks bonds better than chance (gross Sharpe 0.78, gross NW t 2.1,
far above every placebo), but the edge of about 0.18 bp a pair is earned mostly in 2019, 2020 and
2023; 2021, 2022 and 2024 are flat after costs, and the 2x cost stress leaves t 0.5. 2014-2015
lose. Per the pre-registration, a pass would also need build E to agree.
