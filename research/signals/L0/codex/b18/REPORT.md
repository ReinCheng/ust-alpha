# B18 Cash Treasury relative value

Development, 2018-01-02 through 2020-12-31. Run `codex-r0-20261208` uses the
[batch registration](../../batch_2026-12-08_b18_cash.md) at `f34136a` and the
[FedInvest audit](../../../../data_reports/fedinvest.md).

## Rulings frozen before returns

1. FedInvest price dates are the survey session calendar. No lookback in cash prices or futures
   marks starts before the sample. Auction history, prior published funding and prior published
   GSW are reference state available at the first session. Date labels are civil dates. Event
   times are UTC with the New York clock applied explicitly.
2. Use actual calendar days divided by 365.25 for remaining maturity. Use the published auction
   calendar and the cash library's auction-day convention for on-the-run status. Reopenings
   keep the same on-the-run CUSIP. For signals, require the survey release by 13:00. Screen for
   entry and exit EOD prices only in execution. An unavailable selected fill stays unpriced
   with its own count. No runner-up is substituted.
3. Fit on the full survey-eligible cross-section. Use full-rank fits, ascending tau-grid order
   and the first exact SSE tie. Use sample SD and the preceding 60 market survey sessions for
   each CUSIP. Missing and ineligible observations contribute zero observations to the minimum
   of 40. A zero SD leaves surprise undefined. Break ranking ties by ascending CUSIP.
4. Hold the selected hedge root fixed. Charge cash orders at the bucket nearest remaining
   maturity on each actual order day, with midpoint ties going to the shorter bucket. Base
   round-trip quotes assume both cash orders stay in that bucket. Add two hedge orders for
   every interior roll. Use the desk library at USD 3,000 DV01 for every order.
5. Use the cash library's weekday T+1 settlement. Use street accrued on the maturity's
   semiannual schedule and credit coupons in the interval (entry settlement, exit settlement].
   Use the maturity and fixed coupon as recorded. Odd first coupons and a holiday-adjusted
   settlement schedule are outside this convention. Take the cash price DV01 from the
   street yield at entry with a symmetric 1 bp shock and hold that exposure for sizing.
6. Realized financing uses each rate's effective night, simple actual/360, and the entry
   dirty price until exit settlement. The last applicable rate covers non-publication nights.
   Apply EFFR for nights starting before 2018-04-03, including April 2. Apply SOFR from
   April 3. A gap over four calendar days between applicable rates is unpriceable. Short cash
   earns general collateral funding, so the short results are an upper bound.
7. Price futures from the bar starting at 15:29 New York. Use the front panel and the
   harness's previous-mark roll. Take the new contract's own exact mark on that day.
   When that mark is missing, the harness closes the old contract and starts the next
   segment on its first exact mark. Count the gap and both orders. A new position on a roll
   mark opens in the carried contract. A position ending there only closes. Fix the futures
   DV01 at entry with the library's synthetic CTD proxy and the GSW publication lag.
8. Keep the registered horizons on the survey calendar. Missing exact entry or exit marks
   make the selected trade unpriceable. An interior marking gap posts the same-contract
   movement at the next observed mark. Futures moves and roll costs on a futures-only
   session post on the next survey day. Daily P&L includes flat survey days. Entry, exit
   and roll costs post on their order days. Positions have fractional face and contract
   quantities for DV01 matching. Trades extending beyond the sample stay unpriced.
9. Run the C0 checks in registration order and stop at the first failed or undefined check.
   The first control holds the predecessor of the auction-day on-the-run 10y. Switch at the
   first jointly marked session on or after the new-issue auction. Use the long-equivalent
   ZN leg for the positive correlation. Correlate gross daily pairs where both legs had marks
   on both adjacent survey days and the futures leg had no roll gap.
10. The placebo draws one long per hedge bucket per survey day. The seeded draws run in date
    and hedge maturity order, with CUSIPs sorted within a bucket. It uses 10-session holds,
    with independently drawn orders allowed to overlap.
    Use a lag-10 Newey–West standard error for the ratio of daily entry-cohort gross P&L to
    cohort trade counts. This allows dependence across days and within an entry cohort.
    Net's deviation from minus mean actual round-trip cost must satisfy the same 2 SE band.
11. The EOM-1 control buys at the mark three survey sessions before the month's last survey
    day and exits at that last mark. Pick the nearest eligible 5y in cash cost bucket 5 on
    the entry decision. Compare funded cash gross with a long ZF benchmark on paired days
    inside the positions. Use the registered B18 clock and roll convention for the comparison.
12. C1 chooses one extreme on each applicable side and skips a CUSIP locked by an existing
    scheduled hold across both sides. The lock includes the exit session. Longs get priority for simultaneous
    conflicts. Each cutoff diagnostic changes only the symmetric long threshold in H1.
    The delay runs each original ranking on the same decision date, shifting entry and exit
    by one survey session without re-ranking. C2 ranks on the first survey session, allowing
    distinct monthly orders to overlap. Project 21 weekdays with the weekday settlement
    convention, then hold the latest rate actually released by 13:00 constant for the
    forecast. Compute expected coupon accrual and financing from the survey dirty price and
    survey DV01. Use the unchanged fitted curve for the yield roll-down. For S1, regress on
    today's residual within each hedge bucket, with an intercept and at least three bonds.
13. The year sign and share gates use daily net totals by P&L date. A non-positive development
    total fails the share test. The gross hurdle uses actual mean cost, including rolls.
    The delay checks mean daily net. Holm uses one-sided normal-tail p-values from lag-10
    daily net t statistics and the registered hypotheses only. Undefined p-values count as
    one in the adjustment. Holm results are reported beside the five registered gates.
14. Attribute trade breakdowns by entry year, entry cash bucket, hedge root and cash side.
    The residual path uses observed post-entry survey residuals and reports the available count
    at each horizon. Aggregate impulse paths use the selected bond and hedge, with five
    sessions on either side of the registered hold where priced. Bands use lag-10 cohort
    standard errors. Exposure uses trailing 120 complete days for the monthly PCA and
    trailing 120 days for realized daily regressions, with a 60-observation regression minimum.
    Undefined statistics are omitted from the trial ledger.

## Pre-mortem

C1 could lose when dealer balance sheet stays constrained. A cheap issue can stay cheap through
March 2020, and richer issues can be expensive to borrow. C2 could lose when the curve steepens
or when a futures delivery basket decouples from the held bond. Flat front-end yields in 2020
leave little roll-down there. The futures hedge removes entry DV01. Slope, basis and changing
duration can still drive daily P&L. The prior-session volume roll is an accounting convention at
15:30. Full-session volume on that same day comes in later.

## Run results

## C0 ENG-1

Base desk-v1 round trip at USD 3,000 DV01 per order. The table excludes interior rolls.

| Cash bucket (years) | Hedge | Round trip (bp) | Round trip (USD) |
| ---: | --- | ---: | ---: |
| 2 | ZT | 0.06982 | 209.46 |
| 3 | ZT | 0.06470 | 194.10 |
| 3 | ZF | 0.06848 | 205.44 |
| 5 | ZF | 0.06774 | 203.22 |
| 7 | ZF | 0.06962 | 208.86 |
| 7 | ZN | 0.08430 | 252.90 |
| 7 | TN | 0.07058 | 211.74 |
| 10 | TN | 0.06762 | 202.86 |
| 10 | ZB | 0.05646 | 169.38 |
| 20 | ZB | 0.07618 | 228.54 |
| 20 | UB | 0.09426 | 282.78 |
| 30 | UB | 0.08388 | 251.64 |
| 10 | ZN | 0.08134 | 244.02 |
| 5 | Unhedged | 0.02808 | 84.24 |

**First off-the-run 10y versus ZN**. Pass. Measured 0.9787. The check requires at least 0.90.

| Metric | Value |
| --- | ---: |
| cash futures correlation | 0.9787 |
| paired days | 715.0000 |
| correlation 2018 | 0.9864 |
| correlation 2019 | 0.9874 |
| correlation 2020 | 0.9814 |

**Seeded 10-session placebo**. Pass. Measured 1.7378. The check requires at most 2.00.

| Metric | Value |
| --- | ---: |
| trades | 3876.0000 |
| gross bp per trade | 0.3041 |
| net bp per trade | 0.2228 |
| round trip bp | 0.0813 |
| gross se bp | 0.1750 |
| absolute gross se | 1.7378 |

Coverage. missing exact futures endpoint: 562. missing carried contract at the futures entry mark: 2. outside development: 60.

**Unhedged month-end 5y versus ZF**. Pass. Measured 0.9888. The check requires at least 0.80.

| Metric | Value |
| --- | ---: |
| cash futures correlation | 0.9888 |
| paired days | 93.0000 |
| correlation 2018 | 0.9924 |
| correlation 2019 | 0.9896 |
| correlation 2020 | 0.9814 |

Coverage. missing exact futures endpoint: 2.

## CRES-1

Short cash P&L is an upper bound under general collateral financing.

Base desk-v1 round trip at USD 3,000 DV01 per order. The table excludes interior rolls.

| Cash bucket (years) | Hedge | Round trip (bp) | Round trip (USD) |
| ---: | --- | ---: | ---: |
| 2 | ZT | 0.06982 | 209.46 |
| 3 | ZT | 0.06470 | 194.10 |
| 3 | ZF | 0.06848 | 205.44 |
| 5 | ZF | 0.06774 | 203.22 |
| 7 | ZF | 0.06962 | 208.86 |
| 7 | ZN | 0.08430 | 252.90 |
| 7 | TN | 0.07058 | 211.74 |
| 10 | TN | 0.06762 | 202.86 |
| 10 | ZB | 0.05646 | 169.38 |
| 20 | ZB | 0.07618 | 228.54 |
| 20 | UB | 0.09426 | 282.78 |
| 30 | UB | 0.08388 | 251.64 |

### CRES-1/H1/long10

837 priced trades. Gross 0.8623 bp, net 0.7845 bp and mean round trip 0.0778 bp per trade. Mean net 0.8755 bp per survey day. Mean net USD 2626.51 per survey day.

| Gate | Measured value | Result |
| --- | ---: | --- |
| Daily net t ≥ 2 | 1.3631 | Fail |
| Projected validation t ≥ 2 | 1.1130 | Fail |
| At least two positive years and max share ≤ 60% | 0.6164 | Fail |
| Gross / actual round trip ≥ 3 | 11.0783 | Pass |
| One-session delayed daily net > 0 | 0.9207 | Pass |

Positive years 3. One-sided Holm p 0.2593.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | 28.2768 |
| 2019 | 223.5868 |
| 2020 | 404.7634 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 182 | 4.0589 | -2.5595 | 1.4994 | 1.4253 |
| Cash 3 | 204 | 3.9078 | -2.9122 | 0.9956 | 0.9229 |
| Cash 5 | 125 | 4.8079 | -4.4829 | 0.3250 | 0.2532 |
| Cash 7 | 119 | 4.8134 | -3.8736 | 0.9397 | 0.8513 |
| Cash 10 | 56 | 5.0030 | -4.4877 | 0.5153 | 0.4442 |
| Cash 20 | 80 | 2.4432 | -2.5055 | -0.0622 | -0.1491 |
| Cash 30 | 71 | 8.4504 | -7.4724 | 0.9780 | 0.8881 |
| Hedge TN | 49 | 5.7082 | -5.1052 | 0.6031 | 0.5305 |
| Hedge UB | 107 | 6.6548 | -6.1060 | 0.5488 | 0.4574 |
| Hedge ZB | 51 | 1.6439 | -1.5449 | 0.0990 | 0.0209 |
| Hedge ZF | 236 | 4.4485 | -3.9892 | 0.4593 | 0.3857 |
| Hedge ZN | 92 | 3.8627 | -2.8913 | 0.9714 | 0.8800 |
| Hedge ZT | 302 | 4.3195 | -2.8933 | 1.4262 | 1.3531 |
| Side long | 837 | 4.5225 | -3.6601 | 0.8623 | 0.7845 |

Unpriced orders. missing exact futures endpoint: 132.

### CRES-1/S1/ls10

1643 priced trades. Gross 0.1955 bp, net 0.1182 bp and mean round trip 0.0773 bp per trade. Mean net 0.2588 bp per survey day. Mean net USD 776.51 per survey day.

| Gate | Measured value | Result |
| --- | ---: | --- |
| Daily net t ≥ 2 | 0.8425 | Fail |
| Projected validation t ≥ 2 | 0.6879 | Fail |
| At least two positive years and max share ≤ 60% | 1.2867 | Fail |
| Gross / actual round trip ≥ 3 | 2.5279 | Fail |
| One-session delayed daily net > 0 | 0.3860 | Pass |

Positive years 1. One-sided Holm p 0.2593.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | -27.0810 |
| 2019 | -28.5682 |
| 2020 | 249.7766 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 404 | -0.7166 | 0.8412 | 0.1246 | 0.0495 |
| Cash 3 | 367 | 1.0323 | -0.6803 | 0.3520 | 0.2813 |
| Cash 5 | 264 | 0.2878 | -0.2592 | 0.0286 | -0.0444 |
| Cash 7 | 253 | 0.9657 | -0.5939 | 0.3718 | 0.2846 |
| Cash 10 | 85 | 1.5002 | -1.1718 | 0.3285 | 0.2572 |
| Cash 20 | 157 | -1.0123 | 0.8044 | -0.2079 | -0.2927 |
| Cash 30 | 113 | 2.8221 | -2.4261 | 0.3960 | 0.3071 |
| Hedge TN | 77 | 1.5398 | -1.1345 | 0.4053 | 0.3330 |
| Hedge UB | 172 | 2.1126 | -1.9394 | 0.1732 | 0.0825 |
| Hedge ZB | 106 | -1.8345 | 1.6365 | -0.1980 | -0.2757 |
| Hedge ZF | 473 | 0.7240 | -0.5533 | 0.1707 | 0.0971 |
| Hedge ZN | 190 | 0.4057 | -0.0340 | 0.3717 | 0.2811 |
| Hedge ZT | 625 | -0.0158 | 0.2235 | 0.2077 | 0.1347 |
| Side long | 828 | 4.5031 | -3.6656 | 0.8375 | 0.7596 |
| Side short | 815 | -3.7195 | 3.2628 | -0.4567 | -0.5335 |

Unpriced orders. missing exact futures endpoint: 254. missing carried contract at the futures entry mark: 1.

### CRES-1/S2/long5

935 priced trades. Gross 0.4758 bp, net 0.4006 bp and mean round trip 0.0752 bp per trade. Mean net 0.4994 bp per survey day. Mean net USD 1498.27 per survey day.

| Gate | Measured value | Result |
| --- | ---: | --- |
| Daily net t ≥ 2 | 1.2464 | Fail |
| Projected validation t ≥ 2 | 1.0177 | Fail |
| At least two positive years and max share ≤ 60% | 0.5712 | Pass |
| Gross / actual round trip ≥ 3 | 6.3293 | Pass |
| One-session delayed daily net > 0 | 0.5094 | Pass |

Positive years 3. One-sided Holm p 0.2593.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | 23.0327 |
| 2019 | 137.5740 |
| 2020 | 213.9608 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 200 | 1.8124 | -1.1947 | 0.6177 | 0.5463 |
| Cash 3 | 221 | 2.2388 | -1.5783 | 0.6604 | 0.5910 |
| Cash 5 | 147 | 2.3252 | -2.1580 | 0.1673 | 0.0982 |
| Cash 7 | 133 | 1.9089 | -1.3220 | 0.5870 | 0.5016 |
| Cash 10 | 57 | 2.4851 | -2.0868 | 0.3983 | 0.3302 |
| Cash 20 | 99 | 1.2095 | -1.1548 | 0.0546 | -0.0321 |
| Cash 30 | 78 | 4.8604 | -4.2887 | 0.5717 | 0.4860 |
| Hedge TN | 52 | 2.7678 | -2.3638 | 0.4040 | 0.3348 |
| Hedge UB | 123 | 3.6570 | -3.3325 | 0.3244 | 0.2352 |
| Hedge ZB | 59 | 0.7926 | -0.5928 | 0.1998 | 0.1223 |
| Hedge ZF | 271 | 2.4662 | -2.0647 | 0.4015 | 0.3311 |
| Hedge ZN | 104 | 1.2369 | -0.6837 | 0.5532 | 0.4642 |
| Hedge ZT | 326 | 2.0122 | -1.3809 | 0.6313 | 0.5614 |
| Side long | 935 | 2.2390 | -1.7632 | 0.4758 | 0.4006 |

Unpriced orders. missing exact futures endpoint: 157. missing carried contract at the futures entry mark: 2.

### CRES-1/D/cut1p5

1106 priced trades. Gross 0.7016 bp, net 0.6232 bp and mean round trip 0.0784 bp per trade. Mean net 0.9190 bp per survey day. Mean net USD 2756.98 per survey day.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | 25.5613 |
| 2019 | 263.4163 |
| 2020 | 400.2683 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 212 | 3.6920 | -2.3641 | 1.3278 | 1.2543 |
| Cash 3 | 239 | 3.2749 | -2.2843 | 0.9906 | 0.9181 |
| Cash 5 | 175 | 4.9206 | -4.5424 | 0.3783 | 0.3064 |
| Cash 7 | 183 | 4.3758 | -3.7901 | 0.5857 | 0.4967 |
| Cash 10 | 80 | 4.5910 | -4.5002 | 0.0908 | 0.0203 |
| Cash 20 | 115 | 2.1637 | -2.1829 | -0.0193 | -0.1076 |
| Cash 30 | 102 | 6.7204 | -5.9435 | 0.7769 | 0.6875 |
| Hedge TN | 69 | 5.5054 | -5.3516 | 0.1539 | 0.0815 |
| Hedge UB | 150 | 4.9983 | -4.5211 | 0.4772 | 0.3852 |
| Hedge ZB | 78 | 2.2047 | -2.1778 | 0.0270 | -0.0517 |
| Hedge ZF | 315 | 4.2155 | -3.7050 | 0.5105 | 0.4370 |
| Hedge ZN | 148 | 3.8280 | -3.3145 | 0.5135 | 0.4218 |
| Hedge ZT | 346 | 3.8522 | -2.5376 | 1.3145 | 1.2421 |
| Side long | 1106 | 4.0948 | -3.3932 | 0.7016 | 0.6232 |

Unpriced orders. missing exact futures endpoint: 170.

### CRES-1/D/cut2p5

512 priced trades. Gross 1.2250 bp, net 1.1476 bp and mean round trip 0.0775 bp per trade. Mean net 0.7834 bp per survey day. Mean net USD 2350.21 per survey day.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | 21.0642 |
| 2019 | 125.8004 |
| 2020 | 440.6883 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 112 | 4.3288 | -2.5741 | 1.7547 | 1.6826 |
| Cash 3 | 125 | 5.0500 | -3.1280 | 1.9220 | 1.8485 |
| Cash 5 | 80 | 4.0619 | -3.6864 | 0.3755 | 0.3043 |
| Cash 7 | 69 | 6.3157 | -5.2217 | 1.0940 | 1.0049 |
| Cash 10 | 29 | 6.8610 | -5.7042 | 1.1568 | 1.0861 |
| Cash 20 | 50 | 1.5243 | -1.6121 | -0.0878 | -0.1744 |
| Cash 30 | 47 | 9.0542 | -7.8679 | 1.1863 | 1.0974 |
| Hedge TN | 26 | 8.4166 | -7.1561 | 1.2605 | 1.1882 |
| Hedge UB | 71 | 6.5937 | -5.9173 | 0.6764 | 0.5857 |
| Hedge ZB | 29 | 0.4741 | -0.3321 | 0.1419 | 0.0647 |
| Hedge ZF | 146 | 5.1503 | -4.5863 | 0.5640 | 0.4904 |
| Hedge ZN | 55 | 5.6772 | -4.1921 | 1.4851 | 1.3939 |
| Hedge ZT | 185 | 4.3925 | -2.3478 | 2.0447 | 1.9726 |
| Side long | 512 | 5.0343 | -3.8092 | 1.2250 | 1.1476 |

Unpriced orders. missing exact futures endpoint: 87. missing carried contract at the futures entry mark: 1.

### H1 residual path

| Session since entry | Mean residual (bp) | Observations |
| ---: | ---: | ---: |
| 0 | 0.9399 | 837 |
| 1 | 0.4921 | 837 |
| 2 | 0.4266 | 837 |
| 3 | 0.3780 | 837 |
| 4 | 0.3450 | 837 |
| 5 | 0.3227 | 837 |
| 6 | 0.3145 | 836 |
| 7 | 0.2913 | 836 |
| 8 | 0.2688 | 836 |
| 9 | 0.2521 | 836 |
| 10 | 0.2484 | 836 |
| 11 | 0.2652 | 835 |
| 12 | 0.2709 | 833 |
| 13 | 0.2748 | 832 |
| 14 | 0.2606 | 827 |
| 15 | 0.2179 | 826 |
| 16 | 0.1831 | 825 |
| 17 | 0.1951 | 824 |
| 18 | 0.1879 | 823 |
| 19 | 0.1805 | 821 |
| 20 | 0.1818 | 819 |

![Mean gross path around entry and exit](cres-1_path.png)

H1 daily curve exposure. n days 241.0000. mean beta level 0.1503. mean beta slope -2.5499. level residual daily net bp 2.0249. level residual daily nw t 1.1062. The aggregate file also records regime and concentration measures.

**CRES-1 H1** fails development.

## CCARRY-1

Short cash P&L is an upper bound under general collateral financing.

Base desk-v1 round trip at USD 3,000 DV01 per order. The table excludes interior rolls.

| Cash bucket (years) | Hedge | Round trip (bp) | Round trip (USD) |
| ---: | --- | ---: | ---: |
| 2 | ZT | 0.06982 | 209.46 |
| 3 | ZT | 0.06470 | 194.10 |
| 3 | ZF | 0.06848 | 205.44 |
| 5 | ZF | 0.06774 | 203.22 |
| 7 | ZF | 0.06962 | 208.86 |
| 7 | ZN | 0.08430 | 252.90 |
| 7 | TN | 0.07058 | 211.74 |
| 10 | TN | 0.06762 | 202.86 |
| 10 | ZB | 0.05646 | 169.38 |
| 20 | ZB | 0.07618 | 228.54 |
| 20 | UB | 0.09426 | 282.78 |
| 30 | UB | 0.08388 | 251.64 |

### CCARRY-1/H1/m21

194 priced trades. Gross 0.3498 bp, net 0.2616 bp and mean round trip 0.0881 bp per trade. Mean net 0.0677 bp per survey day. Mean net USD 203.02 per survey day.

| Gate | Measured value | Result |
| --- | ---: | --- |
| Daily net t ≥ 2 | 0.5239 | Fail |
| Projected validation t ≥ 2 | 0.4278 | Fail |
| At least two positive years and max share ≤ 60% | 1.2390 | Fail |
| Gross / actual round trip ≥ 3 | 3.9681 | Pass |
| One-session delayed daily net > 0 | 0.0962 | Pass |

Positive years 2. One-sided Holm p 0.4200.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | -28.0704 |
| 2019 | 62.8845 |
| 2020 | 15.9401 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 30 | 6.2665 | -4.7437 | 1.5228 | 1.4422 |
| Cash 3 | 23 | 6.6671 | -6.6468 | 0.0204 | -0.0602 |
| Cash 5 | 11 | 5.4940 | -5.1219 | 0.3721 | 0.2935 |
| Cash 7 | 33 | 6.7741 | -6.4206 | 0.3535 | 0.2527 |
| Cash 10 | 42 | 5.5744 | -5.4951 | 0.0793 | 0.0042 |
| Cash 20 | 55 | 5.7532 | -5.7057 | 0.0475 | -0.0522 |
| Hedge TN | 29 | 8.9323 | -8.7147 | 0.2176 | 0.1373 |
| Hedge UB | 34 | 4.2345 | -4.0950 | 0.1395 | 0.0313 |
| Hedge ZB | 34 | 4.3395 | -4.4898 | -0.1503 | -0.2276 |
| Hedge ZF | 34 | 6.2876 | -6.1535 | 0.1342 | 0.0542 |
| Hedge ZN | 33 | 6.7741 | -6.4206 | 0.3535 | 0.2527 |
| Hedge ZT | 30 | 6.2665 | -4.7437 | 1.5228 | 1.4422 |
| Side long | 194 | 6.0612 | -5.7114 | 0.3498 | 0.2616 |

Unpriced orders. missing exact futures endpoint: 22.

### CCARRY-1/S1/resid_neutral

194 priced trades. Gross 0.4967 bp, net 0.4086 bp and mean round trip 0.0882 bp per trade. Mean net 0.1057 bp per survey day. Mean net USD 317.05 per survey day.

| Gate | Measured value | Result |
| --- | ---: | --- |
| Daily net t ≥ 2 | 0.8065 | Fail |
| Projected validation t ≥ 2 | 0.6585 | Fail |
| At least two positive years and max share ≤ 60% | 0.8505 | Fail |
| Gross / actual round trip ≥ 3 | 5.6344 | Pass |
| One-session delayed daily net > 0 | 0.1375 | Pass |

Positive years 2. One-sided Holm p 0.4200.

| P&L year | Daily net total (yield bp) |
| --- | ---: |
| 2018 | -20.7829 |
| 2019 | 67.4111 |
| 2020 | 32.6354 |

| Group | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cash 2 | 30 | 6.5479 | -4.7437 | 1.8042 | 1.7236 |
| Cash 3 | 22 | 6.7999 | -6.5803 | 0.2196 | 0.1385 |
| Cash 5 | 12 | 5.5076 | -5.3709 | 0.1367 | 0.0590 |
| Cash 7 | 33 | 6.7209 | -6.4206 | 0.3003 | 0.1995 |
| Cash 10 | 42 | 5.7824 | -5.4951 | 0.2872 | 0.2120 |
| Cash 20 | 55 | 5.9566 | -5.7057 | 0.2509 | 0.1511 |
| Hedge TN | 29 | 9.2335 | -8.7147 | 0.5188 | 0.4383 |
| Hedge UB | 34 | 4.2345 | -4.0950 | 0.1395 | 0.0313 |
| Hedge ZB | 34 | 4.6684 | -4.4898 | 0.1786 | 0.1013 |
| Hedge ZF | 34 | 6.3438 | -6.1535 | 0.1903 | 0.1104 |
| Hedge ZN | 33 | 6.7209 | -6.4206 | 0.3003 | 0.1995 |
| Hedge ZT | 30 | 6.5479 | -4.7437 | 1.8042 | 1.7236 |
| Side long | 194 | 6.2082 | -5.7114 | 0.4967 | 0.4086 |

Unpriced orders. missing exact futures endpoint: 22.

### H1 residual path

| Session since entry | Mean residual (bp) | Observations |
| ---: | ---: | ---: |
| 0 | -1.6089 | 194 |
| 1 | -1.5689 | 194 |
| 2 | -1.6463 | 194 |
| 3 | -1.6294 | 194 |
| 4 | -1.6814 | 194 |
| 5 | -1.6691 | 194 |
| 6 | -1.5729 | 194 |
| 7 | -1.6977 | 194 |
| 8 | -1.6181 | 194 |
| 9 | -1.5720 | 192 |
| 10 | -1.5857 | 191 |
| 11 | -1.5450 | 190 |
| 12 | -1.5546 | 188 |
| 13 | -1.5735 | 188 |
| 14 | -1.5662 | 188 |
| 15 | -1.5578 | 188 |
| 16 | -1.5457 | 188 |
| 17 | -1.5282 | 188 |
| 18 | -1.5049 | 188 |
| 19 | -1.4736 | 188 |
| 20 | -1.4182 | 188 |

![Mean gross path around entry and exit](ccarry-1_path.png)

H1 daily curve exposure. n days 241.0000. mean beta level 0.0781. mean beta slope -0.3155. level residual daily net bp 0.2384. level residual daily nw t 0.7441. The aggregate file also records regime and concentration measures.

**CCARRY-1 H1** fails development.

The C1 and C2 H1 daily net correlation is 0.6756.

## Doubts

The FedInvest audit infers the cash EOD clock from futures co-movement. It finds a weaker 15:30 match in the 2020 front end. The reference curve and funding files are historical snapshots with possible revisions. The hedge uses the synthetic CTD DV01 and the harness roll clock. Short cash earns general collateral financing. Treat short-leg results as an upper bound.

- The placebo earned +0.2228 bp net per trade. The cost-only reference was −0.0813 bp. The
  2 SE band includes that reference. The positive point estimate leaves room for background
  cash–futures return in the screen.
- CRES-1 H1 residuals fell from +0.9399 bp at entry to +0.4921 bp on the next survey and
  +0.2484 bp by session 10. The marked P&L had a daily net t of 1.36. The year 2020
  contributed 61.6% of net, and missing exact futures endpoints excluded 132 of 969 planned
  trades. Both clock alignment and the hedge can influence the apparent edge.
- CCARRY-1 H1 had two positive years. Its 2019 gain was 123.9% of development net because
  2018 lost money. Missing exact futures endpoints excluded 22 of 216 planned trades.
  Its daily net correlation with CRES-1 H1 was 0.676, above the registered expectation of
  less than 0.5.
- The figures show 2018 and 2019–20 within the repository's named regimes. Shading gives
  95% lag-10 cohort intervals. The CRES-1 path rises through the hold, with wider intervals
  in 2019–20. CCARRY-1's interval spans zero at the registered exit.

The FedInvest survey and EOD price sources are documented in the audit.
[FedInvest historical prices](https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate),
[FedInvest program price definitions](https://tfx.treasury.gov/system/files/2024-05/Appendix-1-2-4300.pdf).

Funding and futures risk use the repo's local copies of the New York Fed reference rates and
the Federal Reserve nominal curve.
[New York Fed reference rates](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates),
[Federal Reserve nominal curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm).
