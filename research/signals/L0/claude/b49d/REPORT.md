# L0 batch 49 screen D: CASHPANEL-GP (Claude, build D)

Pre-registration: `research/signals/L0/batch_2026-12-10_b49_advisers.md` (card
CASHPANEL-GP). Base code: batch 43 build F (`claude/b43f/run_b43f.py`); only the trading
rule changes (R21-R28). Candidate `CASHPANELGP-1/H1/b49d`, run `claude-r1-20261210`.
Code: `run_b49d.py`; tests: `test_run_b49d.py`.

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
- R21 (batch 49, the only change) trading rule: R1-R15 are unchanged; the model now forecasts every eligible row of each test year (same yearly fits). Each session t, w*_t = +1 unit (USD 3k DV01) on the 3 highest and -1 on the 3 lowest forecasts of every bucket with at least 6 candidates, 0 elsewhere. aim_t = lam aim_{t-1} + (1 - lam) w*_t, lam = 0.5^(1/10) (10-session half-life, aim = 0 before the first test year), so aim_t uses w* up to t only. Held book x_t = x_{t-1} + 0.10 (aim_t - x_{t-1}), traded at the end-of-day mark of t (R2) and held to the end-of-day mark of t + 1. The book runs continuously from the first session of 2014 to 2024-12-31 with no forced unwind at the end; P&L belongs to the session on which it is earned (not to an entry year). Both constants were fixed by the pre-registration, not tuned.
- R22 costs and financing of the new rule: one desk-v1 order per CUSIP per session at the traded size |x_t - x_{t-1}| x USD 3k DV01, bucket UST{2,...,30}YR from the bond's remaining maturity that session (last known value if the mark is missing), cost = the bucket's desk-v1 line at that size (DeskCost.order_cost_bp: used as is below the fitted minimum size, floored at 0; refused above the fitted maximum); 2x stress doubles every order. Daily return per unit long = (dirty change + coupons - dirty x realised GC over the financed nights) / DV01 at t; shorts also pay the SOMA lending fee known at t (R17 lookup, each session) on dirty over the nights to t + 1. Parameters are never printed or written.
- R23 statistics of the new rule: daily net P&L on every session of the period's calendar years; Sharpe and NW t as R18; a year is positive if its calendar-year net P&L is > 0. Turnover = sum over sessions and CUSIPs of |x_t - x_{t-1}| x USD 3k DV01 per year, and that divided by the mean gross DV01 held; for the old rule two 1-unit orders per leg and each leg held 10 sessions.
- R24 placebo of the new rule: as R19 (100 runs, feature vectors permuted across CUSIPs within every date, frozen settings, seed fixed), but each placebo book starts at the first session of 2018 from shuffled 2018 forecasts so that 2019 opens warmed up as in the actual run; the gate compares 2019-2024 net Sharpes.
- R25 OPS-1 under the new rule: on Treasury nominal-coupon buyback days from 2024-05-01 the book does not trade (x_t = x_{t-1}; the aim still updates); the count is reported.
- R26 reproduction: the old rule (R16-R18) is rerun first from the same forecasts restricted to each week's last session; it must reproduce b43f's published 2019-2024 net Sharpe 0.48.
- R27 missing marks: a held position whose next end-of-day mark is missing after the 3-session fill earns 0 that day (position-days and units reported).
- R28 post-pass read: the post-pass stage is refused unless --post-pass-read is given and this build's results.json records a pass. It then reads cash data to 2026-11-30 (seal 2026-12-01), keeps the ridge penalty of results.json, refits the walk-forward for 2024-2026 (2024 only warms the book up) and reports 2025-2026 with the same rule. Not run in the screen.
## Results (run `claude-r1-20261210`, written after the rulings above)

Latest date loaded 2024-12-31 (seal 2025-01-01 asserted). Frozen NSS taus (3.0, 8.0); ridge penalty 1.0 (as b43f). 3,377 sessions, 753,463 eligible bond-days, 994 CUSIPs. The new book did not trade on 29 OPS-1 buyback sessions; 562,397 held position-days had a missing next mark (total size 0.000 units of USD 3k DV01, i.e. long-decayed tails in bonds that later matured or lost their mark; P&L set to 0). USD figures are per USD 3k DV01 unit of target (one unit per leg).

Reproduction (R26): the old rule from the same forecasts reproduces b43f exactly: 2019-2024 net Sharpe 0.48 (published 0.48) and 2014-2018 -0.13 (the b43f table rounds the same value, -0.135, to -0.14).

| rule, period | Sharpe gross | Sharpe net | NW t net | net USD / yr | Sharpe net 2x cost | years > 0 | traded k DV01 / yr | mean gross held k DV01 | turnover / yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| old (b43f), 2014-2018 (information) | 0.27 | -0.13 | -0.33 | -60k | -0.54 | 3 of 5 | 11,189 | 222 | 50.3 |
| new (GP), 2014-2018 (information) | -0.18 | -0.23 | -0.55 | -40k | -0.28 | 3 of 5 | 875 | 95 | 9.2 |
| old (b43f), 2019-2024 (decision) | 0.78 | 0.48 | 1.32 | +312k | 0.19 | 3 of 6 | 11,142 | 223 | 50.0 |
| new (GP), 2019-2024 (decision) | 0.48 | 0.44 | 1.14 | +119k | 0.40 | 4 of 6 | 977 | 93 | 10.5 |

New rule by calendar year (net Sharpe; net USD total):

| year | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sharpe net | -1.35 | -0.47 | 0.02 | 0.33 | 1.21 | 0.69 | 1.57 | 1.63 | -0.08 | 0.41 | -0.75 |
| net USD | -338k | -79k | +2k | +49k | +165k | +64k | +367k | +329k | -21k | +175k | -207k |

Placebo (100 runs, R24, 2018 warm-up): 2019-2024 net Sharpe median -0.49, 95th percentile 0.06, maximum 0.18; the actual 0.44 is at percentile 100.

## Decision

| gate (2019-2024) | value | pass |
|---|---:|---|
| net Sharpe >= 0.7 | 0.44 | no |
| NW t >= 2.0 | 1.14 | no |
| >= 4 of 6 years positive | 4 | yes |
| above placebo 95th percentile | 0.44 vs 0.06 | yes |
| positive at 2x cost | Sharpe 0.40 | yes |

**Fail (build D).** Partial adjustment does what it is meant to do on cost: turnover falls from
about 50 to about 10 times the book a year, the cost drag on 2019-2024 falls from about 0.30 to
0.04 Sharpe, and the book now survives 2x cost (0.40). But the slow aim (10-session EWMA, then
10% a day) also dilutes a 10-session forecast: gross Sharpe falls from 0.78 to 0.48 (gross NW t
2.1 to 1.2), so net Sharpe is 0.44 (NW t 1.14), below 0.48 for the old rule and far from 0.7. The
ranking remains real (above every placebo run), and the 2014-2018 information years stay negative
(-0.23). Per the pre-registration a pass would also need build C to agree; the post-pass read of
2025-2026 is not allowed and was not run.
