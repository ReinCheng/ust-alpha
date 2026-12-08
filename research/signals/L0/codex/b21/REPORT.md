# Batch 21 cash screen

Run `codex-r0-20261208` covers CTDRICH-1 and OLDOTR-1 on 2018-01-02 through 2020-12-31. H1 decides each card.

## Rulings fixed before returns

1. **Calendars.** Use the CBOT first-notice calendar already in ROLL-2. Count the FND offsets and OLDOTR holds on scheduled FedInvest bond-market sessions, including early closes. A missing survey does not move a signal day. Skip entries on early closes. Apply the 18b rule to move an exit to a full session and to defer a missing or spiking cash mark. For CTDRICH, count any exit on or after FND separately. Stay inside the development window. [CME delivery process](https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-delivery-process.html)
2. **CTD decision.** Test every quarterly delivery and each root covered by basis v1. Require the expiring contract to be the basis table's volume front at FND-10. Use its same-day survey basket and CTD only if the 11:30 pairing is public by 13:00 New York. Freeze the selected CUSIP and CF. Measure the implied-repo gap to the second-ranked finite value in that basket, with ties included in the at-most-5 bp group. Tabulate baskets with no measured runner-up separately. [Basis audit and contract rules](../../../../data_reports/basis.md)
3. **CTD cash hedge.** The CTD can be on- or off-the-run. For the shorts, use 18b's off-the-run eligibility and stale-quote filter. Exclude the current delivery basket and any issue already known to qualify by last delivery from a reopening announced before the decision day. Rank by strict shorter and longer remaining maturity, breaking ties by CUSIP. Freeze the nearest pair at 13:00. Require its 15:30 modified durations to bracket the CTD and both order sizes to fit desk-v1. Skip the entry if either wing fails. Short cash earns general collateral less the timely SOMA fee above 5 bp. [New York Fed securities lending](https://www.newyorkfed.org/markets/desk-operations/securities-lending)
4. **CTD futures hedge.** Short the same dated future through exit, including past a volume switch. Use the fixed CF times cash face divided by futures face for the contract count. Allow fractional contracts as in the cash engine. Cost the leg at its survey CTD-based DV01. A root without desk-v1 contributes only to H1. Use the last completed outright close from 15:00 to 15:30 New York. Report use of a close before 15:30 on book entry or exit. [CME conversion factors](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html)
5. **Old on-the-run.** Map original nominal issues in each registered tenor by actual issue date. Ignore reopenings. Require the replacement and its predecessor to be public by the decision, and the replacement still to be the latest issued of that tenor. Start the 20-year track at its May 2020 return. Treat its first issue as having no live predecessor. Use +5 or +0 sessions from issue and hold 10 sessions. Apply the coupon universe and stale-quote rules with an exception for the intended first off-the-run. Require an available BUY quote and 1.5 to 30 years remaining. [Treasury auction records](https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query)
6. **Old on-the-run futures hedge.** Use the six cash-lane maturity buckets. Take the bucket future and the adjacent root on the side of the bond's maturity relative to the actual CTD. Choose the roots from same-day survey rows by 13:00. Match the cash bond's entry DV01 and duration using 15:30 cash risk and the futures' survey CTD risk. Use the bucket future alone if the neighbour is unavailable, the durations do not bracket or a bracket order falls outside the desk-v1 fit. Log the fallback. Use each day's volume front at 15:30. Roll on the first full session with the changed front and mark both dated contracts. Keep entry contract quantities fixed between orders. [Basis audit](../../../../data_reports/basis.md)
7. **Accounting and stress.** Size the long cash bond at USD 3,000 DV01. Use 18b's dirty-price, coupon, T+1 and ACT/360 engine with SOFR and pre-SOFR EFFR. Apply the same cash spike rule to every leg. Cost each entry, exit and roll through desk-v1 at its leg size. State mean round trips before calculating returns. Stress every desk order at twice cost and add 10 bp to long cash SOFR funding. Keep the short credit and SOMA charge as in the base case. [FedInvest timing audit](../../../../data_reports/fedinvest.md)
8. **Gates and book checks.** Use the batch 20 cash gates. Compute t on daily marks including flat sessions, with the largest of iid, NW(10) and NW(21) SE. Use net by mark year for the two-positive-years gate and require positive net outside March and April 2020. Shift each filled trade and its actual exit one survey session for the delay check. Preserve the names and hedge weights, or the original CF for a dated future. Count unfilled shifts as flat in the original cohort. Session-one share is defined when gross is positive. Report the six-open-trades-per-hedge-bucket cap, with older trades kept. Under 100 fills is underpowered. The projected validation MDE is informational and uses development daily volatility. Compare with the admitted ZN EOM-1 proxy on matched development dates, using the futures harness's 15:00 clock. Report full, both-active and volatile-day correlations. For the sleeve track require the development book checks and apply batch 20's t-only exception. [Book admission](../../../../BOOK_2026-12-07.md)
9. **Data and controls.** Reuse the documented 18b D0 and C0 passes for the cash snapshot and accounting baseline. Check the calendar, issue mapping, 13:00 cutoff, dated rolls and CF accounting with known answers before these cards. Report the data skips. Limit results to aggregates. [Batch 18b controls](../../batch_2026-12-08_b18b_cash.md)

## Round trips before returns

| Rule | Root or issue tenor | Orders at 13:00 | Fills | Mean desk-v1 bp/trade |
| --- | --- | --- | --- | --- |
| CTDRICH-1/H1/fnd10 | TN | 9 | 0 | — |
| CTDRICH-1/H1/fnd10 | ZB | 12 | 1 | 0.073 |
| CTDRICH-1/H1/fnd10 | ZF | 12 | 8 | 0.052 |
| CTDRICH-1/H1/fnd10 | ZN | 12 | 1 | 0.055 |
| CTDRICH-1/H1/fnd10 | ZT | 12 | 12 | 0.059 |
| CTDRICH-1/S1/fut | TN | 9 | 9 | 0.068 |
| CTDRICH-1/S1/fut | UB | 12 | 12 | 0.084 |
| CTDRICH-1/S1/fut | ZB | 12 | 12 | 0.076 |
| CTDRICH-1/S1/fut | ZF | 12 | 12 | 0.068 |
| CTDRICH-1/S1/fut | ZN | 12 | 12 | 0.084 |
| CTDRICH-1/S1/fut | ZT | 12 | 12 | 0.070 |
| OLDOTR-1/H1/plus5 | 10y | 10 | 10 | 0.105 |
| OLDOTR-1/H1/plus5 | 20y | 2 | 2 | 0.081 |
| OLDOTR-1/H1/plus5 | 2y | 34 | 34 | 0.070 |
| OLDOTR-1/H1/plus5 | 30y | 10 | 10 | 0.131 |
| OLDOTR-1/H1/plus5 | 3y | 31 | 31 | 0.075 |
| OLDOTR-1/H1/plus5 | 5y | 33 | 33 | 0.067 |
| OLDOTR-1/H1/plus5 | 7y | 36 | 36 | 0.083 |
| OLDOTR-1/S1/plus0 | 10y | 11 | 11 | 0.084 |
| OLDOTR-1/S1/plus0 | 20y | 2 | 2 | 0.081 |
| OLDOTR-1/S1/plus0 | 2y | 30 | 30 | 0.070 |
| OLDOTR-1/S1/plus0 | 30y | 12 | 12 | 0.104 |
| OLDOTR-1/S1/plus0 | 3y | 35 | 35 | 0.069 |
| OLDOTR-1/S1/plus0 | 5y | 30 | 30 | 0.068 |
| OLDOTR-1/S1/plus0 | 7y | 33 | 33 | 0.089 |

## Results

### CTDRICH-1/H1/fnd10

**Rejected at L0.** Underpowered. Gross +0.039 and net **+0.017 bp per eligible decision**, including unfilled orders. Net was +0.045 bp per fill. 22 of 57 instructions filled across 12 notice or issue dates. Gross daily t was +0.134. Annualised daily Sharpe was +0.034. Gross gave back part of the first session's gain over the rest of the hold.

| Gate | Development result | Check |
| --- | --- | --- |
| Positive net and t ≥ 2 | +0.001 bp/day, t +0.059 | Fail |
| Two positive years and positive outside March and April 2020 | Positive years 1/3, +0.993 bp outside | Fail |
| Gross at least three times round trip | +0.102 bp/trade gross, +1.796 times cost | Fail |
| Positive delay and first session ≤ 50% | -0.364 bp/trade delayed (22 fills), share +1.073 | Fail |
| Positive stressed net | -0.149 bp/trade | Fail |
| At least 100 trades | 22 | Fail |

| Year | Entries | Gross bp/trade | Net bp/trade | Net bp by mark date | Daily t |
| --- | --- | --- | --- | --- | --- |
| 2018 | 9 | -0.205 | -0.262 | -2.359 | -0.159 |
| 2019 | 7 | +0.633 | +0.576 | +4.034 | +0.725 |
| 2020 | 6 | -0.057 | -0.114 | -0.682 | -0.126 |

| Root, tenor or repo gap | Fills | Gross bp/trade | Net bp/trade |
| --- | --- | --- | --- |
| ZT | 12 | +0.172 | +0.113 |
| Z3N | 0 | — | — |
| ZF | 8 | -0.055 | -0.107 |
| ZN | 1 | +0.200 | +0.145 |
| TN | 0 | — | — |
| ZB | 1 | +0.418 | +0.345 |
| UB | 0 | — | — |
| gap > 5 bp | 21 | +0.111 | +0.054 |
| gap ≤ 5 bp | 1 | -0.082 | -0.141 |

| Book development check | Result | Check |
| --- | --- | --- |
| Positive daily net | +0.001 | Pass |
| Floored t ≥ 1 | +0.059 | Fail |
| Positive daily net without best five days | -0.023 | Fail |
| Largest year share ≤ 0.40 | +4.062 | Fail |
| Absolute EOM-1 correlation < 0.30 | +0.437 | Fail |

EOM-1 correlation uses 741 dates. It was +0.776 on 27 joint active days and -0.043 on 36 large ZN move days. Validation checks were deferred. The projected validation MDE is +0.054 bp/day. The capped ledger had 22 fills and t +0.059. Level and slope betas were -0.004 and -0.012. Level-residual daily t was +0.234. Net without the best 1% of trades was -0.056 bp/trade.

There were 0 hedge fallbacks, 2 deferred exits and 0 forced exits. 2 delivery exits fell on or after FND. 0 futures endpoints used a close before 15:30. SOMA fees applied to 1 of 44 cash shorts.

Skips included TN missing or non-front delivery survey (3), Z3N missing or non-front delivery survey (12), duration outside bracket (21), hedge order outside fitted range (14), no eligible non-deliverable cash bracket (12).

### CTDRICH-1/S1/fut

**Secondary.** Underpowered. Gross +0.095 and net **+0.020 bp per eligible decision**, including unfilled orders. Net was +0.020 bp per fill. 69 of 69 instructions filled across 12 notice or issue dates. Gross daily t was +0.174. Annualised daily Sharpe was +0.021.

| Gate | Development result | Check |
| --- | --- | --- |
| Positive net and t ≥ 2 | +0.002 bp/day, t +0.036 | Fail |
| Two positive years and positive outside March and April 2020 | Positive years 2/3, +1.369 bp outside | Pass |
| Gross at least three times round trip | +0.095 bp/trade gross, +1.264 times cost | Fail |
| Positive delay and first session ≤ 50% | +0.050 bp/trade delayed (69 fills), share +0.398 | Pass |
| Positive stressed net | -0.128 bp/trade | Fail |
| At least 100 trades | 69 | Fail |

| Year | Entries | Gross bp/trade | Net bp/trade | Net bp by mark date | Daily t |
| --- | --- | --- | --- | --- | --- |
| 2018 | 24 | +0.011 | -0.064 | -1.537 | -0.106 |
| 2019 | 23 | +0.199 | +0.124 | +2.848 | +0.576 |
| 2020 | 22 | +0.078 | +0.003 | +0.058 | +0.002 |

| Root, tenor or repo gap | Fills | Gross bp/trade | Net bp/trade |
| --- | --- | --- | --- |
| ZT | 12 | +0.101 | +0.032 |
| Z3N | 0 | — | — |
| ZF | 12 | +0.177 | +0.109 |
| ZN | 12 | +0.205 | +0.121 |
| TN | 9 | +0.101 | +0.033 |
| ZB | 12 | -0.128 | -0.205 |
| UB | 12 | +0.117 | +0.033 |
| gap > 5 bp | 67 | +0.088 | +0.013 |
| gap ≤ 5 bp | 2 | +0.324 | +0.247 |

| Book development check | Result | Check |
| --- | --- | --- |
| Positive daily net | +0.002 | Pass |
| Floored t ≥ 1 | +0.036 | Fail |
| Positive daily net without best five days | -0.065 | Fail |
| Largest year share ≤ 0.40 | +2.081 | Fail |
| Absolute EOM-1 correlation < 0.30 | +0.061 | Pass |

EOM-1 correlation uses 741 dates. It was +0.142 on 27 joint active days and +0.044 on 36 large ZN move days. Validation checks were deferred. The projected validation MDE is +0.123 bp/day. The capped ledger had 69 fills and t +0.036. Level and slope betas were -0.001 and -0.007. Level-residual daily t was +0.032. Net without the best 1% of trades was +0.001 bp/trade.

There were 0 hedge fallbacks, 11 deferred exits and 0 forced exits. 11 delivery exits fell on or after FND. 20 futures endpoints used a close before 15:30. SOMA fees applied to 0 of 0 cash shorts.

Skips included TN missing or non-front delivery survey (3), Z3N missing or non-front delivery survey (12).

### OLDOTR-1/H1/plus5

**Rejected at L0.** Gross +0.182 and net **+0.103 bp per eligible decision**, including unfilled orders. Net was +0.103 bp per fill. 156 of 156 instructions filled across 68 notice or issue dates. Gross daily t was +0.120. Annualised daily Sharpe was +0.039. Gross gave back part of the first session's gain over the rest of the hold.

| Gate | Development result | Check |
| --- | --- | --- |
| Positive net and t ≥ 2 | +0.021 bp/day, t +0.068 | Fail |
| Two positive years and positive outside March and April 2020 | Positive years 2/3, +9.597 bp outside | Pass |
| Gross at least three times round trip | +0.182 bp/trade gross, +2.293 times cost | Fail |
| Positive delay and first session ≤ 50% | +0.069 bp/trade delayed (149 fills), share +1.847 | Fail |
| Positive stressed net | -0.082 bp/trade | Fail |
| At least 100 trades | 156 | Pass |

| Year | Entries | Gross bp/trade | Net bp/trade | Net bp by mark date | Daily t |
| --- | --- | --- | --- | --- | --- |
| 2018 | 51 | -0.150 | -0.230 | -11.706 | -0.241 |
| 2019 | 51 | +0.490 | +0.409 | +20.073 | +0.879 |
| 2020 | 54 | +0.205 | +0.127 | +7.656 | +0.033 |

| Root, tenor or repo gap | Fills | Gross bp/trade | Net bp/trade |
| --- | --- | --- | --- |
| 10y | 10 | -0.118 | -0.223 |
| 20y | 2 | -0.107 | -0.187 |
| 2y | 34 | +0.514 | +0.444 |
| 30y | 10 | +0.284 | +0.152 |
| 3y | 31 | -0.085 | -0.159 |
| 5y | 33 | +0.214 | +0.147 |
| 7y | 36 | +0.141 | +0.058 |

| Book development check | Result | Check |
| --- | --- | --- |
| Positive daily net | +0.021 | Pass |
| Floored t ≥ 1 | +0.068 | Fail |
| Positive daily net without best five days | -0.304 | Fail |
| Largest year share ≤ 0.40 | +1.253 | Fail |
| Absolute EOM-1 correlation < 0.30 | -0.070 | Pass |

EOM-1 correlation uses 741 dates. It was -0.485 on 96 joint active days and -0.097 on 36 large ZN move days. Validation checks were deferred. The projected validation MDE is +0.771 bp/day. The capped ledger had 156 fills and t +0.068. Level and slope betas were +0.172 and -0.383. Level-residual daily t was +0.187. Net without the best 1% of trades was +0.025 bp/trade.

There were 60 hedge fallbacks, 9 deferred exits and 0 forced exits. 0 delivery exits fell on or after FND. 29 futures endpoints used a close before 15:30. SOMA fees applied to 0 of 0 cash shorts.

Skips included no original issue predecessor (1), scheduled entry is an early close (7), scheduled exit outside development (1).

### OLDOTR-1/S1/plus0

**Secondary.** Gross +0.414 and net **+0.337 bp per eligible decision**, including unfilled orders. Net was +0.337 bp per fill. 153 of 153 instructions filled across 69 notice or issue dates. Gross daily t was +0.574. Annualised daily Sharpe was +0.271.

| Gate | Development result | Check |
| --- | --- | --- |
| Positive net and t ≥ 2 | +0.069 bp/day, t +0.467 | Fail |
| Two positive years and positive outside March and April 2020 | Positive years 2/3, +32.617 bp outside | Pass |
| Gross at least three times round trip | +0.414 bp/trade gross, +5.361 times cost | Pass |
| Positive delay and first session ≤ 50% | +0.333 bp/trade delayed (147 fills), share +0.349 | Pass |
| Positive stressed net | +0.159 bp/trade | Pass |
| At least 100 trades | 153 | Pass |

| Year | Entries | Gross bp/trade | Net bp/trade | Net bp by mark date | Daily t |
| --- | --- | --- | --- | --- | --- |
| 2018 | 54 | -0.081 | -0.160 | -4.771 | -0.111 |
| 2019 | 48 | +0.632 | +0.558 | +21.473 | +1.053 |
| 2020 | 51 | +0.734 | +0.655 | +34.852 | +0.349 |

| Root, tenor or repo gap | Fills | Gross bp/trade | Net bp/trade |
| --- | --- | --- | --- |
| 10y | 11 | +0.272 | +0.188 |
| 20y | 2 | -1.551 | -1.632 |
| 2y | 30 | +0.378 | +0.308 |
| 30y | 12 | +0.508 | +0.404 |
| 3y | 35 | +1.166 | +1.096 |
| 5y | 30 | +0.228 | +0.160 |
| 7y | 33 | -0.049 | -0.137 |

| Book development check | Result | Check |
| --- | --- | --- |
| Positive daily net | +0.069 | Pass |
| Floored t ≥ 1 | +0.467 | Fail |
| Positive daily net without best five days | -0.098 | Fail |
| Largest year share ≤ 0.40 | +0.676 | Fail |
| Absolute EOM-1 correlation < 0.30 | -0.145 | Pass |

EOM-1 correlation uses 741 dates. It was -0.459 on 100 joint active days and -0.072 on 36 large ZN move days. Validation checks were deferred. The projected validation MDE is +0.359 bp/day. The capped ledger had 153 fills and t +0.467. Level and slope betas were +0.053 and -0.173. Level-residual daily t was +0.538. Net without the best 1% of trades was +0.229 bp/trade.

There were 56 hedge fallbacks, 2 deferred exits and 0 forced exits. 0 delivery exits fell on or after FND. 31 futures endpoints used a close before 15:30. SOMA fees applied to 0 of 0 cash shorts.

Skips included missing decision-time bucket CTD risk (5), no original issue predecessor (1), scheduled entry is an early close (6), scheduled exit outside development (3).

## Impulse paths

Bands show 95% Newey-West intervals by entry date. The pre- and post-trade paths use the same legs where they have usable marks. The number of trades can change at each offset. The JSON gives those counts.

![Aggregate H1 gross impulse paths](impulse.png)

## Doubts

FedInvest EOD is a valuation proxy. The snapshot clock and executable prices may differ. SOMA fees cover disclosed lending and can miss private repo specials. [FedInvest audit](../../../../data_reports/fedinvest.md)

The basis survey cannot confirm the CUSIP ultimately delivered. TWE is outside basis v1 coverage. Z3N had no usable front delivery survey at entry and has no desk-v1 futures fit. Shared roll dates reduce independent observations for CTDRICH-1. [Basis audit](../../../../data_reports/basis.md)

The old-issue hedge can become a single future when a duration bracket is unavailable. OLDOTR's issue-date secondary survived cost stress, with weak daily t and returns concentrated in its best days. This run used the development window only.
