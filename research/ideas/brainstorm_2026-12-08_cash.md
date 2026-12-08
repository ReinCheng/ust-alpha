# Brainstorm 2026-12-08: signals the new cash data makes testable

Written by Claude on 2026-12-08 after batches 18-18c (CRES-1 closed) and with batch 19 (basis) in
screening. New data since 2026-12-07: FedInvest prices for every CUSIP 2018-2026 (bills, notes,
bonds, TIPS, FRNs), the daily basis table (CTD, implied repo, CTD-based futures DV01), the cash
engine `src/ustalpha/cashrv/`. Each idea names who is forced to trade (or what risk is paid), the
data, and whether it is carded now. Lessons applied: hedge the duration (the book already has EOM-1
for month-end duration), avoid shorting single CUSIPs unless specials are charged, prefer many events,
and check the cost against desk-v1 before anything else.

| # | Idea | Who is forced / what is paid | Data | Status |
|---|---|---|---|---|
| 1 | IDXIN-1: new issues richen into the month-end index rebalance | passive index funds buy each month's new issues at the month-end close | FedInvest, auctions | batch 20 |
| 2 | IDXOUT-1: notes crossing one year to maturity cheapen into month-end and recover | index funds sell issues leaving the index at month-end; money funds buy later | FedInvest, master | batch 20 |
| 3 | REOPEN-1: a reopened issue recovers after the new supply settles | dealers distribute the reopening over days | FedInvest, auctions | batch 20 |
| 4 | NEWISS-1: a new on-the-run issue gains a liquidity premium in its first weeks | liquidity and repo demand concentrate in the new issue | FedInvest, auctions | batch 20 |
| 5 | BILLSR3-1: 3-6 month bills against SOFR futures after supply shocks | money funds absorb bill supply with a lag | FedInvest bills, SR3 strip, auctions | batch 20 |
| 6 | CMB-1: cash-management bills come cheap at issue | Treasury issues off-cycle at short notice | FedInvest bills, auctions | batch 20 |
| 7 | SECLEND-1: rising SOMA lending demand for a CUSIP predicts it richens | shorts must borrow the issue (specialness) | SOMA securities lending, FedInvest | batch 20 |
| 8 | HUMP20-1: the 20-year sector cheap to its wings reverts | the 20-year has thin natural demand; dealers warehouse it | FedInvest, basis table | batch 20 |
| 9 | COUPON15-1: duration bid before mid-month coupon and principal payments | holders reinvest coupons and maturing principal | calendar, futures | batch 20 |
| 10 | SLOPEPOOL-1: curve momentum pooled over four curves, volatility-scaled | trend in term premium (SLOPEMOM-1 was the closest miss) | futures | batch 20 |
| 11 | LBASIS-1: long-basis carry | asset managers pay for futures leverage | basis table | batch 19 |
| 12 | ROLLFV-1: calendar roll against CTD fair value | asset managers roll at any price | basis table | batch 19 |
| 13 | TIPSSEAS-1: TIPS index-ratio seasonal carry against nominal futures | known CPI accrual is under-priced in breakevens | FedInvest TIPS, CPI NSA | next (needs index ratios) |
| 14 | TIPSAUC-1: TIPS cheapen before their auctions and recover | dealers take down TIPS supply | FedInvest TIPS, auctions | next |
| 15 | FRNDM-1: FRN discount margin against bills reverts | FRN demand comes from a narrow money-fund base | FedInvest FRN, bill auction rate | next |
| 16 | CTDRICH-1: the CTD richens to its neighbours into delivery | shorts need the CTD to deliver | basis table | next |
| 17 | CTDSW-1: basis of the second-cheapest when a CTD switch nears | delivery option value moves with yields | basis table | next |
| 18 | QEBASIS-1: enter long basis just after a quarter-end implied-repo spike | dealer balance sheets reopen after quarter-end | basis table, SOFR | next (after B1) |
| 19 | BILLTAX-1: bills maturing just after corporate tax dates richen | corporates park cash for tax payments | FedInvest bills | next |
| 20 | BILLMMF-1: bills richen when large bill paydowns hit money funds | money funds must reinvest maturing bills | auctions, MSPD | next |
| 21 | TGA-1: a rising Treasury General Account cheapens bills | reserves drain, repo firms | TGA (DTS), FedInvest bills | next (needs DTS) |
| 22 | QEBUY-1: CUSIPs the Fed's purchase algorithm favours richen | the Fed buys cheap issues within a sector | SOMA holdings by CUSIP | next (2020 only in development) |
| 23 | OLDOTR-1: the old on-the-run cheapens after the new issue settles; buy it once it has | liquidity migrates; then it is cheap | FedInvest, auctions | next |
| 24 | FLYCASH-1: cash-fitted 2s5s10s fly reversion executed in futures | dealer inventory in the belly | NSS fits, futures | next (FLYPCA-1 failed in futures) |
| 25 | IDXDUR-1: month-end index duration extension measured from the actual CUSIP universe | index funds extend duration | FedInvest, master | next (a better EOM-1 size signal) |
| 26 | BILLCURVE-1: kinks around FOMC meeting dates in the bill curve | bills straddling a meeting embed its expected move | FedInvest bills, ZQ | next |
| 27 | SPECIALS-1: on-the-run richness against SOMA lending fees | specialness value is priced late | FedInvest, SOMA lending | next |
| 28 | STRIPS-1 | (not tradable here: no STRIPS prices) | | out |
| 29 | DEBTCEIL-1: X-date bill kinks | debt-limit risk | FedInvest bills, MSPD | out of development (2019 only; 2023 sealed) |
| 30 | INVSPRD-1: invoice spreads | swaps are not traded | | out |

Ranking for batch 20: events per year, mechanism strength, independence from EOM-1, FOMC-1 and
OPS-1, and whether the engine already prices it. Ideas 1-10 go now; 13-27 queue for batch 21.
