# L0 batch 43 screen E (Claude): CASHPANEL-WF-1

Pre-registration: `research/signals/L0/batch_2026-12-09_b43_breadth2.md` (binding) and card 6 of
`research/ideas/round42_2026-12-09/SCOUT_BREADTH.md` ("Exact rule" binding where the batch file is
silent). Candidate `CASHPANEL-WF-1/H1/b43e`, run `claude-r0-20261209`, cost `desk-v1`. Code:
`run_b43e.py` (own build; no other b43 folder was read), tests `test_run_b43e.py`.

## Data rulings (written 2026-12-09 before any return, forecast or P&L was computed)

The rulings below are also stored verbatim in `results.json` (`rulings`).

R1 **Windows and seal.** FedInvest prices are read from 2011-07-01 (the cash `presample` window
start) to 2024-12-31, directly through `ustalpha.data.cash.prices`; every reader asserts that the
latest date it returns is before 2025-01-01 (auctions, rates, SOMA lending, SOMA holdings, MSPD,
buybacks included). Training rows start 2012-01-01. Test years 2014-2024 (batch file wins over the
card's 2019 start); development = test years 2014-2018 (information only), validation = test years
2019-2024 (decides).

R2 **Universe.** Nominal notes and bonds (FedInvest `MARKET BASED NOTE/BOND`, no call date, finite
coupon), remaining maturity 1.5-30 years at the decision date, a survey BUY price > 0 released by the
15:30 New York decision clock, and not the current on-the-run issue of its original tenor (tenor =
original term rounded to the nearest of 2, 3, 5, 7, 10, 20, 30 years; on-the-run = the most recently
issued CUSIP of that tenor with issue date <= the decision date; when-issued CUSIPs are not yet
quoted). Six trading buckets by remaining years: [1.5,3), [3,5), [5,7), [7,10), [10,20), [20,30].

R3 **Clock and marks.** Features use data available by 15:30 New York on the decision date (the
11:30 survey BUY price, published 13:00). Entry and exit use the FedInvest end-of-day price of the
session (engine convention of `ustalpha.cashrv.pnl`). A leg can enter only if its entry mark is
"checked" (end-of-day yield within 10 bp of the survey yield, as in `pnl._cash_marks`); along the
hold, unchecked or missing end-of-day prices are carried forward, and the exit session's own price is
used whenever it exists (engine convention). Settlement is T+1 on the FedInvest session calendar
(weekdays without a FedInvest price are closures; 2025-01-01 added for the last session).

R4 **Decision dates and hold.** The decision date of a week is its last FedInvest session (Friday,
or the session before when Friday is closed). Each decision opens one tranche held exactly 10
sessions (exit at the end-of-day mark of decision index + 10), so two tranches overlap. A tranche
whose exit would fall after 2024-12-31 is not opened.

R5 **Curve and residual.** One Nelson-Siegel-Svensson dirty-price curve per session
(`ustalpha.cashrv.curve.fit_nss` with fixed taus) fitted to that session's universe (R2; current
on-the-run excluded; first off-the-run included so that every universe bond has a residual). The
tau pair is frozen once: the `TAU_GRID` pair with the least summed squared residual (yield bp) over
all 2012-2013 sessions (before the first test year). Residual = (fitted - actual dirty price) /
DV01 in yield bp (positive = cheap).

R6 **The 15 features (fixed now).** (1-3) residual z at 5, 20 and 60 sessions: today's residual
minus the mean of the previous N sessions' residuals, over their SD (at least 4, 14 and 40 prior
observations). (4) age: years since original issue. (5) sessions to the next auction of the bond's
original tenor: the earliest announced auction (announcement <= t < auction) of that tenor; if none
is announced, the last auction <= t plus one calendar month; capped at 60 and set to 60 when the
projection is not after t. (6) off-the-run rank (1 = first off-the-run). (7) reopening flag: a
reopening auction of this CUSIP announced by t whose issue date is after t. (8) index entry/exit as
one signed flag, live when the next month-end session falls within the 10-session hold: +1 if new
par of this CUSIP (original or reopening issue, announced by t) settles after the previous month-end
and by that month-end (enters the broad index), -1 if the bond's remaining maturity crosses below a
sub-index boundary (3, 5, 7, 10, 20 years) between the previous and the next month-end (leaves the
longer sub-index); the 1-year broad-index exit is outside this universe. (9) coupon minus yield: the
coupon minus the bond's own survey yield (stand-in for the par yield at its maturity). (10) distance
to de minimis: survey clean price minus (100 - 0.25 x whole years to maturity), price points (issue
price taken as par). (11) SOMA share: `percentOutstanding` of the latest weekly SOMA snapshot with
as-of date + 2 calendar days <= t (0 when the CUSIP is absent from that snapshot). (12) SOMA lending
par: par accepted in SOMA securities-lending operations for the CUSIP whose results are available by
15:30 on the operation date, summed over the last 5 sessions to t (availability after 15:30 counts
from the next session). (13) stripped share: MSPD table V portion stripped / outstanding of the
latest month whose data is usable (from the 6th session of the following month); missing = neutral.
(14) futures basket and CTD flag (ordinal 0/1/2): front quarterly contract = first of Mar/Jun/Sep/Dec
whose first day is after t; deliverable baskets by the CME rules (ZT: original term <= 5.25y,
remaining >= 1.75y at the first day and <= 2y at the last day of the delivery month; ZF: original <=
5.25y, remaining >= 4y2m; ZN: original <= 10y, 6.5-10y; TN from the March 2016 contract: original <=
10y, 9y5m-10y; ZB: 15-25y; UB: >= 25y); 2 = the shortest-maturity deliverable of a basket (the CTD
proxy while yields are below the 6% notional coupon, true throughout 2012-2024), 1 = other
deliverable, 0 = none; the maximum over roots. `data/derived/basis/v1` starts in 2018 and is not
used, so the flag is built the same way in every year. (15) carry plus roll-down over 14 calendar
days, yield bp: (coupon x 14/365.25 - GC% x survey dirty price x 14/360 / 100) / DV01 plus
100 x (NSS zero yield at the maturity - at the maturity less 14/365.25 years); GC = the latest EFFR
(before 2018-04-02) or SOFR rate published by 15:30. Every feature is ranked within (date, bucket)
to [-1, 1] with average ties; a missing value ranks 0.

R7 **Target.** A long leg's 10-session P&L per unit of entry DV01, yield bp: change in clean price
plus accrued plus coupons received, minus GC financing of the entry dirty price over the financed
nights (EFFR before 2018-04-02, SOFR after; `ustalpha.cashrv.financing.financing_fractions`), over
the entry end-of-day DV01; minus the equal-DV01 mean of the same quantity over all universe bonds of
its bucket and date with a valid path. Training targets are winsorized at the 1st and 99th
percentiles of the training rows of each fit (not used for any P&L).

R8 **Models and walk-forward.** Ridge (intercept, penalty from {1, 10, 100, 1000, 10000}) and a
histogram gradient-boosted tree (squared loss, depth 3, 200 iterations, learning rate 0.05, no early
stopping, seed 0); the forecast is the plain average of the two. The ridge penalty is chosen once by
the mean within-(date, bucket) Spearman correlation on the 2017-2018 decision dates, training on
2012-01-01 .. 2016 (both with targets ending inside their window); the tree settings are the card's.
This touches the information years 2014-2018 only. For each test year Y (2014-2024) one fit on
decision dates from 2012-01-01 whose 10-session target ends by the last session of Y-1 (the
10-session embargo), forecasting every decision date of Y; nothing is refit inside a year. Training
rows are the decision dates only (one per week).

R9 **Trade.** At each decision date, in each bucket with at least 6 tradable bonds: long the 3
highest and short the 3 lowest forecasts, each leg USD 3k DV01 (DV01-neutral inside the bucket).
Desk-v1 cost per leg order (`ustalpha.eval.desk_cost`, the leg's `ustalpha.cashrv` cash bucket at
entry and at exit, size 3k; never printed); 2x stress doubles every order cost. Longs pay GC; shorts
earn GC minus the SOMA lending fee (published weighted-average fee per CUSIP on the operation date,
full fee, `financing.soma_charges` floor 0); fees are charged as a cost line.

R10 **OPS-1 footprint.** From 2024-05-01, a bond is not tradable in a tranche whose entry-to-exit
sessions contain a Treasury nominal-coupon buyback (Liquidity Support or Cash Management) whose
maturity range (operation date + bucket start .. + bucket end) covers the bond's maturity. The
count of removed candidate legs is reported.

R11 **Statistics.** The book's daily P&L (USD at 3k per leg) sums the tranches entered in the
period's test years, by session, from the first entry to the last exit (zero days included).
Sharpe = mean / SD x sqrt(252). NW t = Newey-West t of the daily mean with Bartlett lag 10 (the hold
length); the automatic-lag t of `desk_cost.nw_t` is shown beside. A year is positive when the net P&L
of the tranches entered in it is > 0. Placebo: 100 runs (seed 20261209), each permutes the
feature rows across CUSIPs within every decision date (training and test rows alike), refits the
six 2019-2024 years with the same settings, trades the same rule; the pass needs the actual
2019-2024 net Sharpe above the 95th percentile of the placebo net Sharpes. The placebo is also the
card's shuffled-target control.

R12 **Decision (2019-2024, net of desk-v1).** Pass only if Sharpe >= 0.7, NW t (lag 10) >= 2, at
least 4 of 6 years positive, and above the placebo 95th percentile. 2014-2018 reported for
information. Batch rule: a pass also needs screen F to agree.

## Results

Frozen taus [3.0, 8.0]; ridge penalty 10000.0 (2017-2018 IC by penalty: 1.0: 0.0473, 10.0: 0.0474, 100.0: 0.0494, 1000.0: 0.0541, 10000.0: 0.0660).

| period | pairs | gross bp/pair | RT bp/pair | net bp/pair | net 2x bp/pair | Sharpe gross | Sharpe net | Sharpe net 2x | NW t (10) | NW t (auto) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2014-2018 (info) | 4662 | 0.110 | 0.064 | 0.032 | -0.032 | 0.62 | 0.18 | -0.18 | 0.54 | 0.52 |
| 2019-2024 (decides) | 5463 | 0.228 | 0.067 | 0.145 | 0.078 | 0.58 | 0.37 | 0.20 | 1.57 | 1.53 |

| test year | pairs | net bp/pair | Sharpe net | net USD (3k/leg) | mean IC |
|---|---:|---:|---:|---:|---:|
| 2014 | 900 | -0.199 | -0.99 | -538277 | -0.0400 |
| 2015 | 954 | 0.173 | 0.99 | 495945 | 0.0754 |
| 2016 | 936 | 0.076 | 0.54 | 212304 | 0.0812 |
| 2017 | 936 | 0.002 | 0.02 | 6973 | 0.0418 |
| 2018 | 936 | 0.095 | 0.42 | 266937 | 0.0759 |
| 2019 | 936 | 0.149 | 1.09 | 417241 | 0.0723 |
| 2020 | 951 | 0.373 | 0.88 | 1063360 | 0.0755 |
| 2021 | 936 | -0.023 | -0.08 | -65088 | 0.0383 |
| 2022 | 930 | 0.086 | 0.15 | 239961 | 0.0033 |
| 2023 | 936 | 0.144 | 0.28 | 405753 | 0.0652 |
| 2024 | 774 | 0.136 | 0.68 | 316412 | 0.0674 |

Placebo (100 runs, feature rows shuffled across CUSIPs within each date): mean net Sharpe -0.50, SD 0.16, 95th percentile -0.27; the actual 0.37 sits at the 100th percentile.

Gates (2019-2024, net desk-v1): gate_sharpe_at_least_0p7 = fail; gate_nw_t_at_least_2 = fail; gate_4_of_6_years_positive = pass; gate_above_placebo_p95 = pass; years positive 5 of 6.

**Verdict: FAIL** (screen E alone; batch rule needs screen F to agree).

Counts: decision_rows_test_years 132428, valid_leg_rows_test_years 130552, ops1_removed_candidate_legs 1779, training_rows_with_target 156119; latest date read 2024-12-31.

Feature coverage (share of 2014-2024 decision rows with a present, non-zero raw value): resid_z5 1.00, resid_z20 0.99, resid_z60 0.96, age_years 1.00, sessions_to_auction 1.00, otr_rank 1.00, reopening_pending 0.00, index_entry_exit 0.01, coupon_minus_yield 1.00, de_minimis_distance 1.00, soma_share 0.90, soma_lending_par 0.58, stripped_share 0.54, basket_ctd 0.34, carry_roll_bp 1.00.
