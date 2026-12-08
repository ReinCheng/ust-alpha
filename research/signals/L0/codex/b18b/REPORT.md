# L0 cash relative value, batches 18b and 18c

Development is 2018-01-02 through 2020-12-31. Run `codex-r1-20261208` uses `desk-v1`. Batch 18b is the decision run for the futures-hedged design. Batch 18c was designed after batch 18's development screen. [18b registration](../../batch_2026-12-08_b18b_cash.md), [18c registration](../../batch_2026-12-08_b18c_cash.md), [red-team review](../../agy/b18_review.md).

## Rulings frozen before returns

1. FedInvest price dates form the survey calendar. Settlement uses the audited bond-market calendar, with the seven additional full closures the FedInvest coverage audit finds in development. The early closes cover the Thursday before Good Friday, the session before Memorial Day and Independence Day, the Friday after Thanksgiving, Christmas Eve and New Year's Eve. Early closes count in survey lookbacks and holds. Move any planned order due at an early close to the next full session, except new signal entries, which are skipped. Calendar and price dates are New York civil dates. Event timestamps are UTC. [FedInvest audit](../../../../data_reports/fedinvest.md), [FedInvest prices](https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate), [SIFMA holiday recommendations](https://www.sifma.org/resources/general/holiday-schedule/).
2. Track new issues by original tenor. At 13:00 exclude the latest auctioned issue, any issue already auctioned and still when-issued, and the two latest issued CUSIPs. This keeps the live issue and its predecessor excluded during the gap. Reopenings leave the original issue order in place. Activate 20y at its May 2020 return. Previous-survey price means the immediately previous date, even if the bond was then excluded. For the stale filter use the 11:30 close of today's front contract on both dates, with the causal DV01 proxy from the previous date. If the exact morning pair is unavailable, the stale flag is unobserved. Report that coverage. [Treasury auction records](https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query).
3. D0 uses the audit's 50 same-contract day pairs per clock and searches all available minute ends. Repeat the 2018 audit for the four original on-the-run comparators. The off-the-run profiles use equal-weight within-CUSIP yield changes across all eligible names present in the same bucket on consecutive survey days. Each bucket-day contributes one change. Run profiles after the stale exclusion. Report all stale numerators, the eligible bond-day denominator before the filter, and the denominator on observed moves of at least 2 bp. Use the audit's two-neighbour 25 bp spike test on eligible rows. Use the holiday-aware settlement in all yield conversions.
4. The NSS curve discounts each semiannual coupon and principal by `exp(-zero_yield * time)`. Use actual calendar days divided by 365.25 for terms to cash flows. Weight by inverse squared survey modified duration within the bucket and normalize each bucket to one. Start each grid fit from weighted least squares on that day's survey yields and require convergence. Use grid order for exact loss ties. Residual is fitted dirty price less observed dirty price divided by survey DV01. Use sample SD over the previous 60 survey dates and require 40 eligible residuals. Zero SD gives an undefined score.
5. Break score and maturity ties by ascending CUSIP. Process buckets in maturity order. Holds include the exit session at the 13:00 decision. A candidate already held as a main or hedge leg is skipped. The first eligible runner-up can then be selected. The second-rank diagnostic skips the first available candidate. Keep each day's main orders fixed before checking execution. A missing or rejected fill consumes that day's slot. Reserve same-day intended longs before choosing fair short candidates. The long-short diagnostic has a long sleeve and a mirror sleeve with one slot each per bucket.
6. Mark a cash leg by its EOD clean price, accrued interest and settled coupons. An unverified intrahold EOD mark carries forward the last verified clean quote and continues to accrue. A missing BUY comparator blocks entry and is treated as a flagged mark for exit and daily marking. For a multi-leg trade require all legs to pass together. If a scheduled exit has missing prices, start the spike rule on the first full session with all EOD prices. If its spike check fails, try the next three full sessions and use the third complete mark if forced. If a forced date lacks a mark, close on the next complete EOD. Report any exit that cannot be priced by the window boundary as unresolved and fail the screen. Charge coupons for `entry_settle < coupon_date <= exit_settle`, with the same regular coupon schedule as the audit.
7. Fix cash quantity and futures quantity at execution. Use symmetric 1 bp street-price bumps on the entry EOD yield. Use synthetic CTD maturities 21, 50, 78, 113, 180 and 300 months from the DV01 model's below-6% branch. For futures slope matching use the library's quote-relative duration (DV01 divided by quoted price times 100). Choose the adjacent root on the bond's side of the bucket future's proxy maturity. A pair that cannot bracket duration with positive weights falls back to the bucket future. Keep the registered entry DV01 fixed across the trade for sizing, including through rolls where both contracts share the root proxy. Use the last bar ending from 15:00 to 15:30 inclusive for each contract. Missing either roll mark stops the run. On a shortened survey session with no mark, carry the futures value forward and post the intervening same-contract move at the next mark. Futures-only sessions post to the next survey mark, using their own calendar date for costs.
8. For cash brackets, search for the nearest fair candidate on each side in remaining maturity at the decision. Use EOD durations for sizing. Fall back to the single nearest fair candidate if the pair cannot be sized with positive in-range orders. Check strikes against all selected legs. A nearest fair candidate whose price or spike check fails leaves the order unfilled. No farther hedge is substituted based on EOD. Apply the three-year limit to each side of the pair. The single nearest fair fallback has no distance limit. Reuse fair shorts across trades when eligible. Charge each leg's orders separately.
9. Finance the entry dirty price for actual settlement nights over 360. EFFR applies before 2018-04-02 and SOFR applies from that night. Carry the last print only over nights with no new rate and require coverage. For SOMA, use the effective funding date's published CUSIP fee. A Friday print covers that repo interval's weekend nights. The 18b short diagnostic requires publication by 13:00. For 18c require publication by 15:30 before the overnight funding period. Use the highest published fee if a CUSIP has duplicate finite fees. Missing CUSIP fees on a covered day contribute zero. Report the share of short legs that had a fee above 5 bp on at least one financed night. Funding stress adds 10 bp to SOFR-funded long cash nights.
10. Apply desk-v1 to each actual order size and cash bucket. Split-hedge costs are expressed per unit of the main bond's 3k DV01. Weight all leg costs by their share of that DV01. Refuse sizes outside either end of the fitted range. Compare the stressed cash order cost with the nonnegative survey half-spread in exact yield bp. Double desk-v1 on March-April 2020 order dates, including futures orders. An unavailable survey half-spread is an unpriced cash stress observation and prevents a stress pass. Round trips by bucket are stated before P&L; the gross hurdle uses realized mean costs, including interior rolls.
11. C0.1 compares a one-session long cash position with the long-equivalent bucket future. Choose the eligible bond nearest proxy CTD maturity inside that bucket and report pair coverage. C0.4 uses the primary 18b bracket hedge with seeded draws in date and maturity order over CUSIPs sorted ascending. Each draw is independent. Check daily gross Bartlett NW lag 10 and reconcile order and roll costs. The holdout MDE uses the placebo's gross daily sample SD in aggregate book bp. C0.5 follows the previous cash replica. It holds a 5y cash bond for the last three survey sessions each month, with the same execution rules. Compare long-equivalent cash and ZF on paired days.
12. Base decisions include flat survey days. Use the maximum of sample-iid, NW lag 10 and NW lag 21 SE. A capped rerun skips new orders while six older main trades remain open in a bucket. Allocate regime results by daily P&L date and trade summaries by entry date. Shift each filled trade's entry and exit by one survey session for the delay with its same instruments and DV01 shares. Execute with the usual marks. A shifted trade without a valid fill contributes zero to the delay mean and has its own count. Report session-one gross share only when full-hold gross is positive. Secondary gates are descriptive at the secondary's horizon. Only the secondaries in each batch receive Holm-adjusted one-sided normal p-values.
13. Report the residual path through session 20 with observed counts. The same-day EOD residual uses the decision curve and survey DV01, so only the price source changes. For the basis proxy use the same eligible CUSIPs on adjacent survey sessions and their bucket future, with signed cash and futures returns in comparable yield bp. Use 120-day trailing PCA and exposure windows with a 60-observation minimum for exposure estimation. Keep raw prices, positions and private cost parameters out of the artifacts.
14. A futures vendor outage suspends orders at that clock. Hold the same dated contract across an unmarked session. The previous full close is the roll date when a scheduled holiday has no 15:30 mark. If both contracts cannot be marked on the scheduled full roll close, execute on the next front session if both can be marked then. Otherwise stop. In development the scheduled February 27, 2020 roll is executable on February 28 in all six roots. June 30, 2020 has no in-window close in any of the six roots. Futures-hedged orders due to close on an outage date wait for the next available mark. No cash-only trade depends on the futures mark for execution. [Local market data quality log](../../../../../configs/data_quality.csv).

## Run results

## D0

Pass. All 22 covered EOD profiles peak within 15:00-16:00 New York.

| Selection | Bucket | Year | BUY best | SELL best | EOD best | EOD pairs | EOD R² |
| --- | --- | ---: | --- | --- | --- | ---: | ---: |
| eligible | ZT | 2018 | 11:29 | 11:29 | 15:28 | 161 | 0.9656 |
| eligible | ZT | 2019 | 11:30 | 11:30 | 15:30 | 201 | 0.9872 |
| eligible | ZT | 2020 | 11:27 | 11:14 | 15:03 | 232 | 0.7026 |
| 2018 on-the-run | ZT | 2018 | 11:39 | 11:39 | 15:34 | 101 | 0.8867 |
| eligible | ZF | 2018 | 11:30 | 11:30 | 15:30 | 224 | 0.9902 |
| eligible | ZF | 2019 | 11:30 | 11:30 | 15:30 | 236 | 0.9947 |
| eligible | ZF | 2020 | 11:30 | 11:30 | 15:28 | 229 | 0.9427 |
| 2018 on-the-run | ZF | 2018 | 11:30 | 11:30 | 15:30 | 173 | 0.9824 |
| eligible | ZN | 2018 | 11:30 | 11:30 | 15:30 | 232 | 0.9920 |
| eligible | ZN | 2019 | 11:30 | 11:30 | 15:30 | 238 | 0.9957 |
| eligible | ZN | 2020 | 11:33 | 11:33 | 15:30 | 236 | 0.9819 |
| 2018 on-the-run | ZN | 2018 | 11:30 | 11:30 | 15:30 | 208 | 0.9737 |
| eligible | TN | 2018 | 11:30 | 11:30 | 15:29 | 162 | 0.9950 |
| eligible | TN | 2019 | 11:30 | 11:30 | 15:30 | 196 | 0.9947 |
| eligible | TN | 2020 | 11:30 | 11:30 | 15:29 | 205 | 0.9845 |
| eligible | ZB | 2018 | 11:30 | 11:30 | 15:30 | 212 | 0.9936 |
| eligible | ZB | 2019 | 11:30 | 11:30 | 15:30 | 225 | 0.9952 |
| eligible | ZB | 2020 | 11:30 | 11:30 | 15:30 | 226 | 0.9835 |
| 2018 on-the-run | ZB | 2018 | 11:29 | 11:29 | 15:30 | 195 | 0.9681 |
| eligible | UB | 2018 | 11:30 | 11:30 | 15:30 | 200 | 0.9967 |
| eligible | UB | 2019 | 11:30 | 11:30 | 15:30 | 224 | 0.9921 |
| eligible | UB | 2020 | 11:30 | 11:30 | 15:30 | 236 | 0.9947 |

| Bucket | Year | Eligible before filter | Paired morning marks | ≥2 bp pairs | Stale | BUY spikes | EOD spikes | Gap pairs | Gap p50 / p95 / p99 (bp) | >10 bp |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| TN | 2018 | 2930 | 2650 | 1368 | 0 (0.00%) | 0 | 0 | 2930 | 0.90 / 3.55 / 6.36 | 0 |
| TN | 2019 | 2595 | 2352 | 1529 | 0 (0.00%) | 0 | 0 | 2595 | 1.14 / 4.00 / 5.88 | 0 |
| TN | 2020 | 2040 | 1898 | 1161 | 1 (0.05%) | 0 | 0 | 2039 | 1.31 / 8.59 / 20.25 | 68 |
| UB | 2018 | 7473 | 7173 | 3723 | 0 (0.00%) | 0 | 0 | 7473 | 0.95 / 3.96 / 5.46 | 0 |
| UB | 2019 | 7504 | 7083 | 4112 | 0 (0.00%) | 0 | 0 | 7504 | 1.00 / 3.39 / 5.34 | 0 |
| UB | 2020 | 7530 | 7200 | 4440 | 0 (0.00%) | 0 | 0 | 7530 | 1.16 / 6.66 / 17.63 | 209 |
| ZB | 2018 | 3078 | 2967 | 1671 | 0 (0.00%) | 0 | 0 | 3078 | 0.98 / 3.86 / 5.46 | 0 |
| ZB | 2019 | 3780 | 3601 | 2262 | 0 (0.00%) | 0 | 0 | 3780 | 1.04 / 3.57 / 5.23 | 0 |
| ZB | 2020 | 4794 | 4566 | 2690 | 0 (0.00%) | 0 | 0 | 4794 | 1.17 / 6.40 / 20.32 | 125 |
| ZF | 2018 | 16808 | 16063 | 7697 | 6 (0.04%) | 0 | 0 | 16802 | 0.93 / 3.43 / 6.76 | 11 |
| ZF | 2019 | 16783 | 16110 | 10272 | 5 (0.03%) | 0 | 0 | 16778 | 1.15 / 4.49 / 7.53 | 20 |
| ZF | 2020 | 17158 | 16406 | 6291 | 4 (0.02%) | 0 | 1 | 17154 | 0.89 / 4.59 / 14.28 | 283 |
| ZN | 2018 | 4207 | 4056 | 2145 | 0 (0.00%) | 0 | 0 | 4207 | 0.89 / 3.69 / 6.94 | 0 |
| ZN | 2019 | 4317 | 4179 | 2786 | 0 (0.00%) | 0 | 0 | 4317 | 1.19 / 4.20 / 6.70 | 0 |
| ZN | 2020 | 4261 | 4056 | 2188 | 0 (0.00%) | 0 | 3 | 4261 | 1.23 / 7.25 / 17.30 | 134 |
| ZT | 2018 | 20391 | 17846 | 7122 | 77 (0.38%) | 0 | 0 | 20314 | 0.94 / 3.64 / 6.27 | 31 |
| ZT | 2019 | 19865 | 18745 | 10566 | 71 (0.36%) | 0 | 0 | 19794 | 1.21 / 5.66 / 9.02 | 126 |
| ZT | 2020 | 19354 | 18195 | 4903 | 20 (0.10%) | 0 | 0 | 19334 | 0.94 / 6.27 / 13.07 | 367 |

## C0 ENG-1

Model round trips for the C0 comparison at 3k DV01 in bp. ZT 0.06982, ZF 0.06774, ZN 0.08430, TN 0.06762, ZB 0.05646, UB 0.09426, 5y cash only 0.02808.

### ENG-1/C0/placebo round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 713 | 0.06749 | 0.00515 | 0.07264 |
| ZF | 716 | 0.06920 | 0.00577 | 0.07497 |
| ZN | 715 | 0.07878 | 0.00693 | 0.08570 |
| TN | 713 | 0.06723 | 0.00579 | 0.07302 |
| ZB | 714 | 0.07374 | 0.00405 | 0.07780 |
| UB | 714 | 0.08227 | 0.00615 | 0.08842 |

### 1. Hedge correlation and slope

| Bucket | Attempts | Paired days | Correlation | Cash-on-futures slope | Pass |
| --- | ---: | ---: | ---: | ---: | --- |
| ZT | 710 | 697 | 0.9199 | 0.8813 | yes |
| ZF | 710 | 702 | 0.9856 | 0.9511 | yes |
| ZN | 710 | 703 | 0.9918 | 0.9704 | yes |
| TN | 710 | 696 | 0.9953 | 0.9697 | yes |
| ZB | 710 | 698 | 0.9903 | 1.0475 | yes |
| UB | 710 | 698 | 0.9937 | 1.0930 | yes |

### 2. Known answers and conservation

**Pass.** The tests cover the constant-yield coupon boundary, holiday funding and a paired-contract roll.

### 3. 13:00 causality

**Pass.** The test changes after-cutoff inputs, including day-t EOD, and compares the survey universe, curve coefficients, residuals, scores and entry instructions bit for bit.

### 4. Seeded placebo

**Pass.** 4285 trades across 750 survey days. Daily gross NW t was 1.0772. The limit is |t| < 2. Mean daily gross was 1.40519 bp. Mean daily net was 0.95521 bp. Mean daily paid costs were 0.44998 bp. The cost identity error was -3.79e-16 bp. The four-year holdout MDE was 6.82563 daily book bp.

### 5. Month-end 5y replica

**Pass.** Correlation was 0.9790 across 97 paired days. The threshold is 0.80.

## Batch 18b

### CRES-1/H1b/long10 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 287 | 0.06794 | 0.00424 | 0.07218 |
| ZF | 193 | 0.06866 | 0.00692 | 0.07557 |
| ZN | 102 | 0.07849 | 0.00212 | 0.08061 |
| TN | 82 | 0.06686 | 0.00147 | 0.06833 |
| ZB | 119 | 0.07383 | 0.00365 | 0.07748 |
| UB | 194 | 0.08291 | 0.00952 | 0.09243 |

### CRES-1/H1b/long10

**Rejected at L0.** 977 trades. Net was 0.4016 bp/trade. The capped book had 821 trades and t 0.2384.

| Gate | Observed | Pass |
| --- | --- | --- |
| 1. Positive net and t ≥ 2 | 0.5231 bp/day, t 0.2218, SE 2.3586 bp/day | False |
| 2. Positive regimes | 2018-19 153.6428 bp, 2020 238.6922 bp, ex March-April 2020 205.6775 bp | True |
| 3. Gross ≥ 3x round trip | 0.4796 bp/trade gross, 0.0781 bp/trade cost, 6.1434x | True |
| 4. Delay and session-one share | Shifted gross 0.3299 bp/trade (934/977 fills). Session-one gross share 0.6832 | False |
| 5. Positive cost stress | -1.4108 bp/day net with 0 unpriced stress days | False |

Hedge fallbacks numbered 286. Deferred exits numbered 20 and forced exits numbered 0.

| Entry year | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 357 | 1.4787 | -1.4567 | 0.0220 | -0.0553 |
| 2019 | 402 | 2.3821 | -1.8713 | 0.5108 | 0.4314 |
| 2020 | 218 | 5.9106 | -4.7389 | 1.1717 | 1.0949 |

| Bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| TN | 82 | 0.6672 | -1.1830 | -0.5158 | -0.5841 |
| UB | 194 | 3.6286 | -3.3268 | 0.3018 | 0.2094 |
| ZB | 119 | 1.4368 | -0.9721 | 0.4647 | 0.3872 |
| ZF | 193 | 2.7398 | -2.0787 | 0.6611 | 0.5855 |
| ZN | 102 | 3.2582 | -3.0101 | 0.2482 | 0.1676 |
| ZT | 287 | 3.4259 | -2.5752 | 0.8507 | 0.7785 |

| Cash bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 186 | 3.8759 | -3.3015 | 0.5744 | 0.5003 |
| 3 | 176 | 2.0377 | -0.8004 | 1.2373 | 1.1672 |
| 5 | 94 | 2.5221 | -2.0514 | 0.4706 | 0.3950 |
| 7 | 126 | 4.1883 | -3.9644 | 0.2239 | 0.1423 |
| 10 | 90 | 0.5369 | -1.0189 | -0.4819 | -0.5497 |
| 20 | 195 | 2.3757 | -1.8373 | 0.5384 | 0.4554 |
| 30 | 110 | 3.8006 | -3.7102 | 0.0904 | -0.0047 |

### CRES-1/S2b/long5 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 299 | 0.06792 | 0.00179 | 0.06972 |
| ZF | 206 | 0.06869 | 0.00278 | 0.07147 |
| ZN | 121 | 0.07897 | 0.00135 | 0.08031 |
| TN | 102 | 0.06686 | 0.00080 | 0.06766 |
| ZB | 153 | 0.07377 | 0.00150 | 0.07527 |
| UB | 207 | 0.08293 | 0.00405 | 0.08698 |

### CRES-1/S2b/long5

**Registered secondary. The gates below describe this hold.** 1088 trades. Net was 0.2111 bp/trade. The capped book had 1088 trades and t 0.2455.

| Gate | Observed | Pass |
| --- | --- | --- |
| 1. Positive net and t ≥ 2 | 0.3063 bp/day, t 0.2455, SE 1.2476 bp/day | False |
| 2. Positive regimes | 2018-19 115.7928 bp, 2020 113.9309 bp, ex March-April 2020 129.0589 bp | True |
| 3. Gross ≥ 3x round trip | 0.2862 bp/trade gross, 0.0751 bp/trade cost, 3.8115x | True |
| 4. Delay and session-one share | Shifted gross 0.2038 bp/trade (1041/1088 fills). Session-one gross share 1.0121 | False |
| 5. Positive cost stress | -1.8012 bp/day net with 0 unpriced stress days | False |

Hedge fallbacks numbered 323. Deferred exits numbered 16 and forced exits numbered 1.

| Entry year | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 395 | 0.5917 | -0.4880 | 0.1036 | 0.0298 |
| 2019 | 448 | 1.1422 | -0.8388 | 0.3034 | 0.2270 |
| 2020 | 245 | 3.5990 | -3.0497 | 0.5493 | 0.4745 |

| Bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| TN | 102 | 1.9458 | -2.2362 | -0.2904 | -0.3581 |
| UB | 207 | 2.2589 | -1.9965 | 0.2624 | 0.1754 |
| ZB | 153 | 0.7031 | -0.4979 | 0.2052 | 0.1299 |
| ZF | 206 | 1.4629 | -1.1159 | 0.3470 | 0.2755 |
| ZN | 121 | 0.7633 | -0.7003 | 0.0630 | -0.0173 |
| ZT | 299 | 1.5379 | -0.9484 | 0.5894 | 0.5197 |

| Cash bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 194 | 1.6105 | -1.1300 | 0.4806 | 0.4090 |
| 3 | 182 | 1.2994 | -0.5498 | 0.7496 | 0.6825 |
| 5 | 103 | 0.8961 | -0.7452 | 0.1509 | 0.0795 |
| 7 | 147 | 1.4443 | -1.3753 | 0.0690 | -0.0115 |
| 10 | 112 | 1.8045 | -2.0795 | -0.2750 | -0.3420 |
| 20 | 230 | 1.3674 | -1.0370 | 0.3304 | 0.2505 |
| 30 | 120 | 2.1418 | -2.0510 | 0.0908 | 0.0029 |

### CRES-1/S3b/no2020spring round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 270 | 0.06793 | 0.00451 | 0.07244 |
| ZF | 184 | 0.06854 | 0.00725 | 0.07579 |
| ZN | 91 | 0.07850 | 0.00237 | 0.08087 |
| TN | 76 | 0.06692 | 0.00159 | 0.06851 |
| ZB | 111 | 0.07371 | 0.00391 | 0.07762 |
| UB | 184 | 0.08307 | 0.01004 | 0.09311 |

### CRES-1/S3b/no2020spring

**Registered secondary. The gates below describe this hold.** 916 trades. Net was 0.1805 bp/trade. The capped book had 765 trades and t 0.4882.

| Gate | Observed | Pass |
| --- | --- | --- |
| 1. Positive net and t ≥ 2 | 0.2205 bp/day, t 0.4374, SE 0.5041 bp/day | False |
| 2. Positive regimes | 2018-19 153.6428 bp, 2020 11.7138 bp, ex March-April 2020 206.4759 bp | True |
| 3. Gross ≥ 3x round trip | 0.2589 bp/trade gross, 0.0784 bp/trade cost, 3.3025x | True |
| 4. Delay and session-one share | Shifted gross 0.2100 bp/trade (886/916 fills). Session-one gross share 0.1763 | True |
| 5. Positive cost stress | -1.1201 bp/day net with 0 unpriced stress days | False |

Hedge fallbacks numbered 267. Deferred exits numbered 8 and forced exits numbered 0.

| Entry year | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 357 | 1.4787 | -1.4567 | 0.0220 | -0.0553 |
| 2019 | 402 | 2.3821 | -1.8713 | 0.5108 | 0.4314 |
| 2020 | 157 | 5.8011 | -5.6483 | 0.1527 | 0.0745 |

| Bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| TN | 76 | 1.9462 | -1.8560 | 0.0903 | 0.0218 |
| UB | 184 | 4.0288 | -3.8282 | 0.2006 | 0.1075 |
| ZB | 111 | 0.3196 | -0.4187 | -0.0990 | -0.1766 |
| ZF | 184 | 1.9674 | -1.6441 | 0.3234 | 0.2476 |
| ZN | 91 | 3.6304 | -3.3947 | 0.2357 | 0.1548 |
| ZT | 270 | 2.8859 | -2.4287 | 0.4572 | 0.3848 |

| Cash bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 174 | 3.6377 | -3.1938 | 0.4439 | 0.3694 |
| 3 | 168 | 0.9588 | -0.5061 | 0.4527 | 0.3823 |
| 5 | 92 | 2.3732 | -2.0690 | 0.3042 | 0.2284 |
| 7 | 111 | 4.1370 | -3.9287 | 0.2083 | 0.1262 |
| 10 | 84 | 1.6848 | -1.6160 | 0.0688 | 0.0009 |
| 20 | 182 | 1.3291 | -1.3255 | 0.0036 | -0.0800 |
| 30 | 105 | 5.1550 | -4.9041 | 0.2509 | 0.1553 |

### Secondary p-values

- CRES-1/S3b/no2020spring had one-sided p 0.3309 and Holm p 0.6618.
- CRES-1/S2b/long5 had one-sided p 0.4030 and Holm p 0.6618.

### CRES-1/H1b/long10 paths and exposure

EOD minus survey residual averaged 0.4699 bp. A tau-pair change coincided with 0.2252 of entries.

- 0 sessions after entry. Main residual 1.9843 bp across 977 observations.
- 1 sessions after entry. Main residual 1.4493 bp across 973 observations.
- 5 sessions after entry. Main residual 1.2368 bp across 974 observations.
- 10 sessions after entry. Main residual 1.1601 bp across 967 observations.
- 20 sessions after entry. Main residual 1.0727 bp across 950 observations.

Level beta was 1.5746. Slope beta was -1.8880. Net without level was 1.6559 bp/day. Net after removing level and slope was 1.5489 bp/day. The JSON includes each residual horizon and gross impulse bands by regime.

### CRES-1/D18b/single_future round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 287 | 0.06806 | 0.00438 | 0.07244 |
| ZF | 193 | 0.06827 | 0.00678 | 0.07505 |
| ZN | 102 | 0.08430 | 0.00213 | 0.08643 |
| TN | 82 | 0.06766 | 0.00149 | 0.06914 |
| ZB | 119 | 0.07485 | 0.00396 | 0.07882 |
| UB | 194 | 0.08837 | 0.01029 | 0.09867 |

### CRES-1/D18b/short_gc round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 510 | 0.06820 | 0.00420 | 0.07240 |
| ZF | 425 | 0.07054 | 0.00582 | 0.07635 |
| ZN | 258 | 0.07877 | 0.00387 | 0.08264 |
| TN | 149 | 0.06690 | 0.00216 | 0.06906 |
| ZB | 245 | 0.07389 | 0.00383 | 0.07772 |
| UB | 339 | 0.08250 | 0.00763 | 0.09013 |

### CRES-1/D18b/short_soma round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 510 | 0.06820 | 0.00420 | 0.07240 |
| ZF | 425 | 0.07054 | 0.00582 | 0.07635 |
| ZN | 258 | 0.07877 | 0.00387 | 0.08264 |
| TN | 149 | 0.06690 | 0.00216 | 0.06906 |
| ZB | 245 | 0.07389 | 0.00383 | 0.07772 |
| UB | 339 | 0.08250 | 0.00763 | 0.09013 |

### CRES-1/D18b/s1_5 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 466 | 0.06789 | 0.00481 | 0.07270 |
| ZF | 305 | 0.06879 | 0.00569 | 0.07448 |
| ZN | 176 | 0.07851 | 0.00399 | 0.08250 |
| TN | 133 | 0.06685 | 0.00214 | 0.06899 |
| ZB | 203 | 0.07384 | 0.00357 | 0.07741 |
| UB | 301 | 0.08277 | 0.00827 | 0.09104 |

### CRES-1/D18b/s2_5 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 155 | 0.06779 | 0.00208 | 0.06987 |
| ZF | 112 | 0.06862 | 0.00555 | 0.07417 |
| ZN | 54 | 0.07844 | 0.00199 | 0.08043 |
| TN | 52 | 0.06662 | 0.00076 | 0.06738 |
| ZB | 62 | 0.07416 | 0.00314 | 0.07731 |
| UB | 126 | 0.08304 | 0.00810 | 0.09114 |

### CRES-1/D18b/second_rank round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 233 | 0.06771 | 0.00369 | 0.07139 |
| ZF | 155 | 0.06867 | 0.00723 | 0.07590 |
| ZN | 60 | 0.07854 | 0.00091 | 0.07945 |
| TN | 53 | 0.06669 | 0.00155 | 0.06823 |
| ZB | 73 | 0.07445 | 0.00238 | 0.07684 |
| UB | 165 | 0.08302 | 0.00908 | 0.09210 |

### Sensitivities

| Sensitivity | Trades | Net bp/trade | Daily net t | SOMA-charged short share |
| --- | ---: | ---: | ---: | ---: |
| single_future | 977 | 0.4807 | 0.2679 | undefined |
| short_gc | 1926 | 0.0782 | 0.3482 | 0.0000 |
| short_soma | 1926 | 0.0782 | 0.3482 | 0.0166 |
| sofr_plus_10 | 977 | 0.3089 | 0.1706 | undefined |
| s1_5 | 1584 | 0.3949 | 0.2984 | undefined |
| s2_5 | 561 | 0.5478 | 0.2221 | undefined |
| second_rank | 739 | 0.5249 | 0.2322 | undefined |

The mirror sleeve took 961 shorts. Net was -0.25423 bp per short at GC and -0.25426 after the SOMA charge.

## Batch 18c

### CRES-1/H1c/cashhedge10 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 277 | 0.06103 | 0.00000 | 0.06103 |
| ZF | 187 | 0.05437 | 0.00000 | 0.05437 |
| ZN | 97 | 0.05812 | 0.00000 | 0.05812 |
| TN | 77 | 0.05448 | 0.00000 | 0.05448 |
| ZB | 104 | 0.08949 | 0.00000 | 0.08949 |
| UB | 191 | 0.08107 | 0.00000 | 0.08107 |

### CRES-1/H1c/cashhedge10

**Rejected at L0.** 933 trades. Net was 0.2440 bp/trade. The capped book had 796 trades and t 0.3719.

| Gate | Observed | Pass |
| --- | --- | --- |
| 1. Positive net and t ≥ 2 | 0.3035 bp/day, t 0.4953, SE 0.6127 bp/day | False |
| 2. Positive regimes | 2018-19 39.4930 bp, 2020 188.1364 bp, ex March-April 2020 56.2214 bp | True |
| 3. Gross ≥ 3x round trip | 0.3101 bp/trade gross, 0.0661 bp/trade cost, 4.6895x | True |
| 4. Delay and session-one share | Shifted gross 0.1655 bp/trade (890/933 fills). Session-one gross share 0.2541 | True |
| 5. Positive cost stress | -3.4754 bp/day net with 0 unpriced stress days | False |

Hedge fallbacks numbered 618. Deferred exits numbered 24 and forced exits numbered 1.

| Entry year | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 344 | 1.6147 | -1.5049 | 0.1097 | 0.0456 |
| 2019 | 382 | 2.3313 | -2.2002 | 0.1311 | 0.0647 |
| 2020 | 207 | 6.4602 | -5.4867 | 0.9735 | 0.9045 |

| Bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| TN | 77 | 2.0159 | -1.7753 | 0.2406 | 0.1861 |
| UB | 191 | 3.8874 | -3.6657 | 0.2218 | 0.1407 |
| ZB | 104 | 1.5183 | -1.2283 | 0.2899 | 0.2004 |
| ZF | 187 | 2.6486 | -2.3942 | 0.2544 | 0.2000 |
| ZN | 97 | 3.1753 | -2.8820 | 0.2933 | 0.2352 |
| ZT | 277 | 3.3370 | -2.8956 | 0.4414 | 0.3804 |

| Cash bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 176 | 3.9387 | -3.4685 | 0.4703 | 0.4061 |
| 3 | 171 | 1.8339 | -1.4073 | 0.4266 | 0.3715 |
| 5 | 94 | 2.5359 | -2.4437 | 0.0922 | 0.0387 |
| 7 | 120 | 4.0204 | -3.7378 | 0.2826 | 0.2245 |
| 10 | 84 | 1.6862 | -1.4697 | 0.2165 | 0.1621 |
| 20 | 179 | 2.4428 | -2.1311 | 0.3116 | 0.2204 |
| 30 | 109 | 4.3736 | -4.2171 | 0.1565 | 0.0824 |

### CRES-1/S1c/single10 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 282 | 0.06461 | 0.00000 | 0.06461 |
| ZF | 189 | 0.05726 | 0.00000 | 0.05726 |
| ZN | 99 | 0.05968 | 0.00000 | 0.05968 |
| TN | 78 | 0.05483 | 0.00000 | 0.05483 |
| ZB | 105 | 0.09034 | 0.00000 | 0.09034 |
| UB | 191 | 0.08170 | 0.00000 | 0.08170 |

### CRES-1/S1c/single10

**Registered secondary. The gates below describe this hold.** 944 trades. Net was 0.2330 bp/trade. The capped book had 802 trades and t 0.3567.

| Gate | Observed | Pass |
| --- | --- | --- |
| 1. Positive net and t ≥ 2 | 0.2933 bp/day, t 0.4788, SE 0.6125 bp/day | False |
| 2. Positive regimes | 2018-19 39.3025 bp, 2020 180.6562 bp, ex March-April 2020 47.9011 bp | True |
| 3. Gross ≥ 3x round trip | 0.3011 bp/trade gross, 0.0681 bp/trade cost, 4.4200x | True |
| 4. Delay and session-one share | Shifted gross 0.1768 bp/trade (903/944 fills). Session-one gross share 0.2313 | True |
| 5. Positive cost stress | -3.5968 bp/day net with 0 unpriced stress days | False |

Hedge fallbacks numbered 0. Deferred exits numbered 25 and forced exits numbered 1.

| Entry year | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 347 | 1.5397 | -1.4392 | 0.1005 | 0.0339 |
| 2019 | 388 | 2.4551 | -2.3180 | 0.1371 | 0.0689 |
| 2020 | 209 | 6.5100 | -5.5712 | 0.9388 | 0.8681 |

| Bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| TN | 78 | 1.9667 | -1.6569 | 0.3097 | 0.2549 |
| UB | 191 | 3.8810 | -3.6770 | 0.2040 | 0.1223 |
| ZB | 105 | 1.6095 | -1.3600 | 0.2495 | 0.1592 |
| ZF | 189 | 2.5563 | -2.3401 | 0.2162 | 0.1590 |
| ZN | 99 | 3.2771 | -2.9106 | 0.3666 | 0.3069 |
| ZT | 282 | 3.4616 | -3.0439 | 0.4177 | 0.3531 |

| Cash bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 180 | 4.2581 | -3.8699 | 0.3882 | 0.3205 |
| 3 | 173 | 1.6233 | -1.1186 | 0.5047 | 0.4461 |
| 5 | 95 | 2.5010 | -2.5594 | -0.0584 | -0.1148 |
| 7 | 122 | 4.0892 | -3.7342 | 0.3550 | 0.2954 |
| 10 | 86 | 1.7094 | -1.4205 | 0.2889 | 0.2341 |
| 20 | 181 | 2.6051 | -2.3459 | 0.2592 | 0.1669 |
| 30 | 107 | 4.1600 | -3.9960 | 0.1641 | 0.0897 |

### CRES-1/S2c/cashhedge5 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 291 | 0.06111 | 0.00000 | 0.06111 |
| ZF | 203 | 0.05455 | 0.00000 | 0.05455 |
| ZN | 116 | 0.05810 | 0.00000 | 0.05810 |
| TN | 100 | 0.05435 | 0.00000 | 0.05435 |
| ZB | 149 | 0.08947 | 0.00000 | 0.08947 |
| UB | 208 | 0.08085 | 0.00000 | 0.08085 |

### CRES-1/S2c/cashhedge5

**Registered secondary. The gates below describe this hold.** 1067 trades. Net was 0.1254 bp/trade. The capped book had 1067 trades and t 0.4955.

| Gate | Observed | Pass |
| --- | --- | --- |
| 1. Positive net and t ≥ 2 | 0.1784 bp/day, t 0.4955, SE 0.3601 bp/day | False |
| 2. Positive regimes | 2018-19 43.0803 bp, 2020 90.7559 bp, ex March-April 2020 32.4129 bp | True |
| 3. Gross ≥ 3x round trip | 0.1921 bp/trade gross, 0.0667 bp/trade cost, 2.8803x | False |
| 4. Delay and session-one share | Shifted gross 0.1458 bp/trade (1020/1067 fills). Session-one gross share 0.2053 | True |
| 5. Positive cost stress | -3.8776 bp/day net with 0 unpriced stress days | False |

Hedge fallbacks numbered 719. Deferred exits numbered 18 and forced exits numbered 3.

| Entry year | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2018 | 386 | 0.6998 | -0.5601 | 0.1396 | 0.0741 |
| 2019 | 440 | 1.1599 | -1.0571 | 0.1028 | 0.0360 |
| 2020 | 241 | 3.9644 | -3.5249 | 0.4394 | 0.3708 |

| Bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| TN | 100 | 1.5764 | -1.3863 | 0.1901 | 0.1358 |
| UB | 208 | 2.4469 | -2.3502 | 0.0967 | 0.0159 |
| ZB | 149 | 1.0135 | -0.9149 | 0.0986 | 0.0092 |
| ZF | 203 | 1.4613 | -1.2938 | 0.1674 | 0.1129 |
| ZN | 116 | 1.0283 | -0.8265 | 0.2018 | 0.1437 |
| ZT | 291 | 1.7263 | -1.4040 | 0.3223 | 0.2612 |

| Cash bucket | Trades | Cash bp/trade | Hedge bp/trade | Gross bp/trade | Net bp/trade |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 185 | 1.7571 | -1.3746 | 0.3825 | 0.3182 |
| 3 | 182 | 1.4495 | -1.1620 | 0.2876 | 0.2325 |
| 5 | 101 | 0.8927 | -0.9191 | -0.0264 | -0.0802 |
| 7 | 142 | 1.6848 | -1.4682 | 0.2166 | 0.1585 |
| 10 | 110 | 1.4661 | -1.3014 | 0.1647 | 0.1103 |
| 20 | 226 | 1.7306 | -1.5920 | 0.1386 | 0.0471 |
| 30 | 121 | 2.1920 | -2.1557 | 0.0363 | -0.0375 |

### Secondary p-values

- CRES-1/S2c/cashhedge5 had one-sided p 0.3101 and Holm p 0.6202.
- CRES-1/S1c/single10 had one-sided p 0.3160 and Holm p 0.6202.

### CRES-1/H1c/cashhedge10 paths and exposure

EOD minus survey residual averaged 0.4067 bp. A tau-pair change coincided with 0.2240 of entries.

- 0 sessions after entry. Main residual 2.0628 bp across 933 observations.
- 1 sessions after entry. Main residual 1.5229 bp across 929 observations.
- 5 sessions after entry. Main residual 1.2835 bp across 929 observations.
- 10 sessions after entry. Main residual 1.2141 bp across 922 observations.
- 20 sessions after entry. Main residual 1.1199 bp across 907 observations.
- 0 sessions after entry. Cash hedge residual 0.5043 bp across 1248 observations.
- 1 sessions after entry. Cash hedge residual 0.4643 bp across 1242 observations.
- 5 sessions after entry. Cash hedge residual 0.4309 bp across 1241 observations.
- 10 sessions after entry. Cash hedge residual 0.4670 bp across 1238 observations.
- 20 sessions after entry. Cash hedge residual 0.4653 bp across 1221 observations.

Level beta was 0.0116. Slope beta was -0.8984. Net without level was 0.3842 bp/day. Net after removing level and slope was 0.4680 bp/day. The JSON includes each residual horizon and gross impulse bands by regime.

### CRES-1/D18c/s1_5 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 450 | 0.06101 | 0.00000 | 0.06101 |
| ZF | 295 | 0.05452 | 0.00000 | 0.05452 |
| ZN | 158 | 0.05793 | 0.00000 | 0.05793 |
| TN | 119 | 0.05396 | 0.00000 | 0.05396 |
| ZB | 174 | 0.08941 | 0.00000 | 0.08941 |
| UB | 296 | 0.08046 | 0.00000 | 0.08046 |

### CRES-1/D18c/s2_5 round trips before returns

| Bucket | Trades | Entry/exit orders (bp/trade) | Interior rolls (bp/trade) | Round trip (bp/trade) |
| --- | ---: | ---: | ---: | ---: |
| ZT | 152 | 0.06091 | 0.00000 | 0.06091 |
| ZF | 113 | 0.05431 | 0.00000 | 0.05431 |
| ZN | 52 | 0.05794 | 0.00000 | 0.05794 |
| TN | 51 | 0.05486 | 0.00000 | 0.05486 |
| ZB | 54 | 0.09080 | 0.00000 | 0.09080 |
| UB | 122 | 0.08047 | 0.00000 | 0.08047 |

### Sensitivities

| Sensitivity | Trades | Net bp/trade | Daily net t | SOMA-charged short share |
| --- | ---: | ---: | ---: | ---: |
| s1_5 | 1492 | 0.1353 | 0.5567 | 0.0138 |
| s2_5 | 544 | 0.3411 | 0.3970 | 0.0178 |
| soma_floor_0 | 933 | 0.2281 | 0.4631 | 0.7099 |
| soma_no_charge | 933 | 0.2440 | 0.4954 | 0.0000 |

### Cash hedge, basis and funding

18c H1 daily net correlated 0.4092 with 18b H1. Its basis correlation was 0.4461 on 724 days. March-April 2020 net was 171.4080 bp, a share of 0.7530 of development net. 17 of 1248 hedge shorts had a SOMA fee above 5 bp.

## Gross impulse paths

The dashed line marks entry and the dotted line marks the scheduled exit. Shading shows 95% Newey-West bands. The 2016-18 and 2019-21 regimes contribute only their development dates. The plot ends five sessions after the scheduled exit. The JSON includes the smaller cohorts at later horizons from deferred exits.

![Aggregate gross impulse paths for 18b and 18c](impulse_paths.png)

## Doubts

FedInvest EOD is a survey-linked valuation. The clock fit provides limited evidence about executable fills. The futures hedge uses a synthetic CTD. The cash hedge prices only published SOMA fees and uses fractional DV01 quantities. The development sample includes the March 2020 dislocation. Batch 18c is results-informed. The run ended in development. [FedInvest audit](../../../../data_reports/fedinvest.md), [NY Fed securities lending](https://www.newyorkfed.org/markets/desk-operations/securities-lending).
