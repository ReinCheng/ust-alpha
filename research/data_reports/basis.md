# Daily Treasury futures basis, v1

The December 8, 2026 build produced 902,050 security rows across nine annual partitions. The
futures roll schedule spans January 2, 2018 through November 30, 2026. The latest paired quotes
are November 25 for the 15:30 snapshot and November 27 for the 11:30 snapshot. The build uses
the `rates_1m/v2` panel, normalized outright minutes, the volume roll table, the FedInvest cash
table and security master, and the New York Fed reference rates.

## Deliverable grade and conversion factors

The reference point is the first calendar day of the named delivery month. New issues enter on
their original issue date. For contracts with a reopening provision, the issue date of the first
qualifying reopening can admit an older CUSIP whose original tenor was too long. The build uses
Treasury auction terms to identify those reopenings. Bills, TIPS, FRNs and STRIPS are outside the
fixed-principal, fixed-coupon grades.

| Globex root | Security and original term | Remaining term at delivery month | CF rounding | CME rule |
| --- | --- | --- | --- | --- |
| ZT | Notes up to 5y 3m, including qualifying reopenings | 1y 9m through 2y, in whole months | 1 month | [CBOT 21](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/II/21.pdf) |
| Z3N | Notes up to 7y, including qualifying reopenings | 2y 9m through 3y, in whole months | 1 month | [CBOT 39](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/III/39.pdf), [SER-8592](https://www.cmegroup.com/notices/ser/2020/05/SER-8592.pdf) |
| ZF | Notes up to 5y 3m, including qualifying reopenings | At least 4y 2m, in whole months | 1 month | [CBOT 20](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/II/20.pdf) |
| ZN | Notes up to 10y. Qualifying reopenings from March 2026 delivery | At least 6y 6m through June 2023 delivery. From September 2023, 6y 6m through 7y 9m after three-month rounding, or strictly under 8y before rounding | 3 months | [CBOT 19](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/II/19.pdf), [SER-9102](https://www.cmegroup.com/notices/ser/2022/12/SER-9102.pdf), [SER-9520](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/02/ser-9520.pdf) |
| TN | Notes up to 10y. Qualifying reopenings from March 2026 delivery | At least 9y 5m, measured before CF rounding | 3 months | [CBOT 26](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/III/26.pdf), [SER-9520](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/02/ser-9520.pdf) |
| ZB | Bonds of any original term | At least 15y to maturity or first call and under 25y to maturity | 3 months | [CBOT 18](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/II/18.pdf) |
| UB | Bonds of any original term | At least 25y to maturity | 3 months | [CBOT 40](https://www.cmegroup.com/content/dam/cmegroup/rulebook/CBOT/III/40.pdf) |

Z3N's 7-year cap took effect for the July 13, 2020 trade date. The first held Z3N session in this
build is July 14, 2020. The older 5y 3m cap applied to pre-change trading, outside the held sample.
The published rulebook reserves the exchange's right to exclude specific issues. The file
reconstructs the rule-based basket from the held master and reopenings. [CME SER-8592](https://www.cmegroup.com/notices/ser/2020/05/SER-8592.pdf)

The conversion factor is the 6% notional clean-price factor. Coupon is rounded to the nearest
one-eighth percentage point with ties up. Remaining term is rounded down before applying the
semiannual formula. For a callable ZB the conversion term ends at first call. Tests matched
21 published four-decimal look-up values, one eligible issue per root in June 2021, March 2024
and June 2026. The test comments give the CUSIP and workbook cell. The workbook sheets are
`2-Year Note Table`, `3-Year Note Table`, `5-Year Note Table`, `10-Year Note Table` for ZN and TN,
and `Classic Bond & Ultra Bond Table` for ZB and UB. These are published coupon-and-term values
applied to dated contracts. Daily exchange basket files were unavailable for a historical
membership reconciliation. [CME formula](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html), [CME look-up tables](https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-conversion-factor-lookup-tables.html), [Workbook copy used for the tests](https://github.com/jlipworth/jl-lseg-toolkit/blob/master/imports/treasury-futures-conversion-factor-look-up-tables.xls), [Daily exchange archive](https://www.cmegroup.com/ftp/settle/TCF/)

## Mark and financing conventions

- The front is the prior-session-volume front from `rolls_volume.parquet`, priced from the front
  minute panel. The next leg is the quarterly expiry immediately after that front, priced from
  its own normalized outright bars. This preserves the intended tenor even if the roll table's
  volume-ranked second contract is missing or farther out. Scheduled baskets with an absent
  quote stay in the panel with missing derived metrics. [Local data layout](../../docs/DATA_LAYOUT.md)
- The 11:30 survey pairs FedInvest `buy_px` with the close of the 11:29 New York bar. EOD pairs
  `eod_px` with the last completed close from 15:00 through 15:30 New York, which normally uses
  the 15:29 bar. This adopts the local cash RV afternoon window. The input cash clocks are
  estimates of the cash snapshots. [FedInvest timing audit](fedinvest.md)
- `available_at` is the later of the cash release and futures availability, both in UTC. Cash
  release comes from the FedInvest table at 13:00 New York on the price date for the survey and
  at 13:00 on the next price date for EOD. The upstream cash reader projects the next weekday
  for the final held cash date. The futures mark becomes available at minute completion or at
  the front panel's later timestamp. Without either clock, `available_at` is null. [FedInvest release convention](fedinvest.md)
- Cash settles T+1 on the Fedwire Securities calendar. Delivery is the last business day of the
  contract month for ZN, TN, ZB and UB, or the third business day of the next month for ZT, Z3N
  and ZF. The short-note delivery calendar allows Good Friday in April, whereas the long
  contracts stop delivery by the preceding business day when Good Friday is at March month-end.
  Coupon accrual follows scheduled semiannual dates and actual/actual periods. A coupon due
  on a Fedwire closure pays the next Fedwire day. The calculations credit coupons after cash
  settlement through the delivery date, including a payment on delivery day. [CME delivery process](https://www.cmegroup.com/trading/interest-rates/us-treasury-futures-delivery-process.html), [CME March 2024 calendar](https://www.cmegroup.com/notices/clearing/2024/02/Chadv24-055.pdf), [CME March 2026 correction](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/08/ser-9590.pdf), [Fedwire calendar](https://www.frbservices.org/about/holiday-schedules/), [31 CFR Part 356](https://www.govinfo.gov/content/pkg/CFR-2025-title31-vol2/xhtml/CFR-2025-title31-vol2-part356.html)
- For each snapshot the financing rate is the latest published SOFR, BGCR or TGCR fixing with
  publication at or before `available_at` and observation date at or before the session. EOD can
  use a same-session fixing published the next morning. The 11:30 survey normally uses the prior
  fixing. EFFR is recorded separately. Rates are fixed overnight references run flat to delivery.
  CUSIP-specific specials, term repo and variation margin are outside this calculation. [New York Fed rate definitions and timing](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates)

In price points per $100 par, let \(G = P_{\mathrm{clean}} - F \times CF\). Cash income \(I\) is
accrued at delivery minus accrued at settlement plus coupons received. Let \(H\) be the dirty
cash price times days to last delivery, less each coupon times its remaining days to delivery,
all divided by 360. Then carry is \(I-rH\) at decimal rate \(r\), net basis is \(G-I+rH\), and
implied repo is \((I-G)/H\). The denominator lets coupons reduce financed principal for the
rest of the delivery window. Repo rates and repo spreads in the file are annualized bp.

The CTD is the highest implied-repo bond among priced deliverables, with equal values resolved
by CUSIP order. `n_deliverables`, `n_priced` and `n_implied_repo` count eligible rows, valid paired
quotes, and valid financing intervals respectively. Contract-level values repeat across the
basket. `ctd_switch` compares the previous scheduled session for the same dated contract and
snapshot, including when that contract moves from next to front. The flag is null when either
CTD is unavailable at the current row's release. DV01 reprices the CTD at its cash yield plus
and minus half a yield bp, scales to the contract face ($200,000 for ZT and Z3N, $100,000
otherwise), then divides the cash DV01 by its conversion factor for futures DV01. [CME explanation of cash DV01 and conversion factors](https://www.cmegroup.com/articles/2026/calibrating-treasury-link-dv01-weighted-spreads.html)

## Coverage and implied repo minus SOFR

Implied-repo spread percentiles for 2025 and later are sealed (the shared holdout starts 2025-01-01
since the owner opened 2023-2024 on 2026-12-08); only coverage counts are shown for those years.

Sessions are the number of days with a roll-table front, the denominator for each contract
position and clock. Counts under EOD and Survey show contract-days with a priced basket.
Spread percentiles combine front and next within each root year and clock, one observation per
priced contract-day with a usable SOFR fixing. The percentile order is 5th, median, 95th, in bp.

| Root | Year | Sessions | EOD front / next | Survey front / next | EOD SOFR pairs | EOD p05 / p50 / p95 | Survey SOFR pairs | Survey p05 / p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ZT | 2018 | 258 | 247 / 78 | 238 / 28 | 240 | -10.0 / 12.5 / 31.0 | 198 | -14.1 / 9.5 / 27.1 |
| ZT | 2019 | 258 | 248 / 105 | 247 / 33 | 353 | -13.6 / 14.8 / 42.6 | 280 | -19.7 / 10.1 / 37.9 |
| ZT | 2020 | 259 | 247 / 65 | 247 / 26 | 312 | 4.6 / 15.7 / 46.3 | 273 | -7.6 / 8.7 / 22.5 |
| ZT | 2021 | 259 | 249 / 52 | 239 / 20 | 301 | -14.7 / 6.0 / 18.0 | 259 | -22.1 / 0.2 / 11.0 |
| ZT | 2022 | 258 | 248 / 67 | 249 / 29 | 315 | -60.3 / 24.6 / 69.0 | 278 | -108.9 / 13.1 / 57.2 |
| ZT | 2023 | 258 | 248 / 81 | 249 / 34 | 329 | -256.7 / -84.8 / -33.9 | 283 | -270.1 / -112.4 / -46.6 |
| ZT | 2024 | 259 | 248 / 82 | 245 / 37 | 330 | -230.5 / -75.4 / -32.1 | 282 | -260.4 / -92.3 / -43.3 |
| ZT | 2025 | 258 | 246 / 78 | 247 / 34 | 324 | sealed | 281 | sealed |
| ZT | 2026 | 237 | 225 / 92 | 224 / 38 | 317 | sealed | 262 | sealed |
| Z3N | 2020 | 122 | 114 / 6 | 36 / 3 | 120 | 1.5 / 12.1 / 30.6 | 39 | -7.4 / 5.7 / 10.9 |
| Z3N | 2021 | 259 | 249 / 18 | 119 / 4 | 267 | -5.2 / 7.1 / 20.2 | 123 | -10.9 / -0.6 / 10.7 |
| Z3N | 2022 | 258 | 247 / 19 | 196 / 11 | 266 | -13.7 / 34.9 / 93.3 | 207 | -19.4 / 21.9 / 89.6 |
| Z3N | 2023 | 258 | 247 / 23 | 156 / 9 | 270 | -89.9 / -39.3 / 1.5 | 165 | -99.2 / -48.2 / 1.1 |
| Z3N | 2024 | 259 | 247 / 20 | 192 / 10 | 267 | -141.5 / -63.3 / -35.3 | 202 | -160.5 / -69.8 / -40.1 |
| Z3N | 2025 | 258 | 245 / 28 | 186 / 3 | 273 | sealed | 189 | sealed |
| Z3N | 2026 | 237 | 225 / 15 | 135 / 5 | 240 | sealed | 140 | sealed |
| ZF | 2018 | 258 | 247 / 81 | 248 / 41 | 245 | -6.1 / 26.6 / 49.6 | 217 | -9.2 / 19.8 / 45.0 |
| ZF | 2019 | 258 | 248 / 96 | 249 / 33 | 344 | -10.0 / 18.5 / 41.0 | 282 | -12.6 / 11.4 / 35.6 |
| ZF | 2020 | 259 | 247 / 84 | 249 / 30 | 331 | 1.4 / 13.5 / 40.8 | 279 | -10.8 / 7.7 / 23.3 |
| ZF | 2021 | 259 | 249 / 69 | 249 / 27 | 318 | -4.6 / 5.3 / 14.3 | 276 | -10.3 / 0.5 / 8.2 |
| ZF | 2022 | 258 | 248 / 86 | 249 / 38 | 334 | -68.4 / 30.9 / 79.1 | 287 | -99.4 / 22.0 / 61.0 |
| ZF | 2023 | 258 | 248 / 88 | 249 / 44 | 336 | -133.4 / -27.4 / 7.4 | 293 | -142.9 / -41.0 / -0.7 |
| ZF | 2024 | 259 | 248 / 77 | 249 / 36 | 325 | -86.5 / -22.9 / 6.2 | 285 | -102.9 / -31.2 / -1.8 |
| ZF | 2025 | 258 | 246 / 85 | 249 / 43 | 331 | sealed | 292 | sealed |
| ZF | 2026 | 237 | 225 / 86 | 226 / 48 | 311 | sealed | 274 | sealed |
| ZN | 2018 | 258 | 247 / 134 | 249 / 48 | 284 | -4.3 / 25.7 / 50.8 | 222 | -3.5 / 21.9 / 49.1 |
| ZN | 2019 | 258 | 248 / 140 | 250 / 46 | 388 | -21.3 / 15.0 / 39.1 | 296 | -23.3 / 6.7 / 33.3 |
| ZN | 2020 | 259 | 247 / 110 | 249 / 39 | 357 | -0.9 / 15.1 / 46.6 | 288 | -17.9 / 5.5 / 24.4 |
| ZN | 2021 | 259 | 249 / 135 | 250 / 44 | 384 | -9.5 / 5.0 / 17.5 | 294 | -15.0 / -2.5 / 6.0 |
| ZN | 2022 | 258 | 248 / 148 | 249 / 59 | 396 | -15.1 / 50.2 / 120.2 | 308 | -27.1 / 39.3 / 93.9 |
| ZN | 2023 | 258 | 248 / 145 | 249 / 53 | 393 | -137.7 / -13.4 / 21.9 | 302 | -126.8 / -22.7 / 13.6 |
| ZN | 2024 | 259 | 248 / 136 | 250 / 53 | 384 | -73.4 / -24.2 / -1.9 | 303 | -77.4 / -29.3 / -6.2 |
| ZN | 2025 | 258 | 246 / 147 | 249 / 54 | 393 | sealed | 303 | sealed |
| ZN | 2026 | 237 | 225 / 147 | 226 / 58 | 372 | sealed | 284 | sealed |
| TN | 2018 | 258 | 247 / 43 | 238 / 30 | 219 | -5.7 / 21.4 / 47.5 | 201 | -6.0 / 16.3 / 44.2 |
| TN | 2019 | 258 | 248 / 40 | 240 / 28 | 288 | -43.7 / 0.5 / 24.7 | 268 | -46.7 / -8.9 / 20.0 |
| TN | 2020 | 259 | 247 / 50 | 244 / 27 | 297 | -51.8 / -14.3 / 26.6 | 271 | -69.0 / -20.9 / 5.6 |
| TN | 2021 | 259 | 249 / 53 | 249 / 28 | 302 | -93.7 / -40.6 / -15.0 | 277 | -107.4 / -49.7 / -19.4 |
| TN | 2022 | 258 | 248 / 42 | 249 / 27 | 290 | -104.7 / 5.1 / 58.0 | 276 | -122.8 / -0.9 / 54.0 |
| TN | 2023 | 258 | 248 / 55 | 248 / 35 | 303 | -149.0 / -31.7 / 12.8 | 283 | -173.6 / -41.0 / 6.1 |
| TN | 2024 | 259 | 248 / 54 | 247 / 29 | 302 | -98.7 / -24.6 / -2.4 | 276 | -113.9 / -33.9 / -9.8 |
| TN | 2025 | 258 | 246 / 54 | 249 / 36 | 300 | sealed | 285 | sealed |
| TN | 2026 | 237 | 225 / 59 | 225 / 41 | 284 | sealed | 266 | sealed |
| ZB | 2018 | 258 | 247 / 119 | 249 / 38 | 275 | -2.5 / 25.3 / 47.3 | 215 | -17.4 / 9.5 / 32.4 |
| ZB | 2019 | 258 | 248 / 109 | 248 / 41 | 357 | -20.7 / 15.5 / 39.1 | 289 | -28.1 / -1.1 / 24.1 |
| ZB | 2020 | 259 | 247 / 91 | 249 / 36 | 338 | -13.8 / 5.8 / 200.7 | 285 | -32.9 / -12.3 / 7.7 |
| ZB | 2021 | 259 | 249 / 104 | 250 / 32 | 353 | -1.1 / 13.9 / 43.9 | 282 | -17.1 / -4.4 / 4.9 |
| ZB | 2022 | 258 | 248 / 113 | 249 / 40 | 361 | 22.3 / 72.9 / 131.6 | 289 | -40.8 / 22.8 / 75.5 |
| ZB | 2023 | 258 | 248 / 108 | 246 / 35 | 356 | -89.3 / -0.4 / 46.4 | 281 | -164.8 / -52.8 / 0.4 |
| ZB | 2024 | 259 | 248 / 137 | 248 / 36 | 385 | -52.9 / -9.0 / 31.7 | 284 | -126.8 / -50.9 / -12.6 |
| ZB | 2025 | 258 | 246 / 149 | 248 / 40 | 395 | sealed | 288 | sealed |
| ZB | 2026 | 237 | 225 / 135 | 224 / 49 | 360 | sealed | 273 | sealed |
| UB | 2018 | 258 | 247 / 51 | 248 / 27 | 227 | -16.9 / 17.2 / 53.1 | 206 | -35.2 / 4.9 / 41.4 |
| UB | 2019 | 258 | 248 / 52 | 246 / 30 | 300 | -91.8 / -20.0 / 28.9 | 276 | -111.4 / -31.8 / 18.1 |
| UB | 2020 | 259 | 247 / 55 | 248 / 25 | 302 | -86.1 / -19.0 / 179.0 | 273 | -125.6 / -40.9 / 8.7 |
| UB | 2021 | 259 | 249 / 45 | 250 / 26 | 294 | -112.1 / -39.4 / -15.0 | 276 | -148.5 / -57.0 / -31.0 |
| UB | 2022 | 258 | 248 / 44 | 249 / 29 | 292 | -246.4 / -26.7 / 43.6 | 278 | -296.3 / -59.5 / 16.9 |
| UB | 2023 | 258 | 248 / 57 | 247 / 27 | 305 | -439.5 / -137.6 / -41.6 | 274 | -505.0 / -176.9 / -66.5 |
| UB | 2024 | 259 | 248 / 53 | 250 / 35 | 301 | -374.8 / -145.4 / -19.6 | 285 | -438.1 / -166.3 / -33.7 |
| UB | 2025 | 258 | 246 / 56 | 248 / 32 | 302 | sealed | 280 | sealed |
| UB | 2026 | 237 | 225 / 60 | 226 / 35 | 285 | sealed | 261 | sealed |

## CTD identity stability

The first two columns report switches as a share of observations with a prior comparable
session. The last column matches morning and afternoon CTDs within the same dated contract
and date. All three columns include the front and the next contract.

| Root | EOD switches / comparisons | Survey switches / comparisons | Same CTD across clocks / paired days |
| --- | ---: | ---: | ---: |
| ZT | 189 / 2,622 (7.2%) | 145 / 2,239 (6.5%) | 2,236 / 2,437 (91.8%) |
| Z3N | 48 / 1,593 (3.0%) | 38 / 698 (5.4%) | 975 / 1,057 (92.2%) |
| ZF | 36 / 2,703 (1.3%) | 37 / 2,355 (1.6%) | 2,493 / 2,526 (98.7%) |
| ZN | 372 / 3,080 (12.1%) | 232 / 2,412 (9.6%) | 2,342 / 2,633 (88.9%) |
| TN | 5 / 2,472 (0.2%) | 1 / 2,284 (0.0%) | 2,445 / 2,447 (99.9%) |
| ZB | 405 / 2,883 (14.0%) | 218 / 2,330 (9.4%) | 2,145 / 2,518 (85.2%) |
| UB | 166 / 2,471 (6.7%) | 112 / 2,307 (4.9%) | 2,320 / 2,451 (94.7%) |

## Comparison with the synthetic CTD DV01

Comparison uses priced EOD fronts and the synthetic CTD from `ustalpha.risk.dv01`. Both DV01
series are in USD per yield bp for one contract's par. The proxy's price bp per yield bp is
scaled by contract face divided by 10,000. The latest GSW curve stamped strictly before the
session is used, under the ten-weekday publication allowance in the local GSW reader. Differences
are computed within each matched day before taking percentiles. The Z3N median is shown for its
1,574 EOD front observations. The library supports the other six roots in this build.
[GSW timing and methodology](gsw_curve.md)

| Root | Matched days | CTD-based median | Synthetic median | Difference p05 / p50 / p95 | Median relative difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| ZT | 2,206 | 39.37 | 35.52 | 1.51 / 3.87 / 6.30 | 10.97% |
| Z3N | 0 | 59.09 | — | — | — |
| ZF | 2,206 | 46.16 | 43.24 | 1.02 / 2.60 / 4.26 | 5.97% |
| ZN | 2,206 | 72.55 | 69.67 | -2.16 / 2.21 / 4.54 | 3.30% |
| TN | 2,206 | 105.56 | 101.90 | -3.57 / 2.30 / 7.93 | 2.28% |
| ZB | 2,206 | 164.74 | 163.47 | -52.74 / 2.01 / 16.39 | 1.43% |
| UB | 2,206 | 259.92 | 258.75 | -84.39 / 2.68 / 30.95 | 1.03% |

## Data gaps and checks

- The held rolls carry 2,304 sessions on the six long-history roots and 1,651 on Z3N. Of 15,475
  scheduled contract-days per position, EOD priced 14,810 fronts and 4,811 nexts. The survey
  priced 14,255 fronts and 2,012 nexts. For deferred contracts that eventually become the front
  in the held sample, EOD coverage is 87.4% in the 14 calendar days before the switch and
  20.7% earlier. Survey coverage is 67.6% and 2.9%, respectively.
  EOD coverage includes fallback marks, which account for 1,192 matched fronts and 3,150
  matched deferred snapshots. The latest held roll date has no matching afternoon or morning
  marks.
- Seventy-seven of the 2,304 common futures sessions have no same-day FedInvest price table in the
  local table. EOD has a verified paired date through November 25, 2026, before the Thanksgiving
  holiday and early close. The survey pairs through November 27, except Z3N through November 24.
  All eligible CUSIPs have paired prices on the 35,888 contract-date-snapshot baskets with a CTD.
- SOFR, BGCR and TGCR start with the April 2, 2018 effective date. There are 921 CTD snapshots
  without those fixings. EFFR has a published value on all CTD snapshots. FedInvest provides
  observed cash reference levels, and the timing match for low-volume deferred bars can be
  coarse. Short financing intervals magnify price differences in the annualized repo tails.
- Partition audits checked unique basket keys, issue-date eligibility, the two-leg publication
  maximum, the funding observation and publication bounds, and futures DV01 equal to cash
  DV01 divided by CF. Two builds produced byte-identical annual partitions. All 4,157 distinct
  dated factor inputs matched both repository skill calculators, and all 256 delivery dates
  matched the repository delivery helper with the Fedwire holiday convention.

## Reproduction

The builder defaults to `data/derived/basis/v1/year=<Y>/part.parquet` under its input data root.
It creates a new version directory and writes zstd-compressed annual parts together. An existing
output directory is rejected. The validation build used the shared data tree as a read-only
source and a temporary output directory.

```sh
uv run --locked python scripts/build_basis.py --data-dir "$BASIS_INPUT_DATA" \
  --panel-version v2 --output-dir /tmp/treasury-basis-v1
```

The part key is `(session_date, root, contract_month, snapshot, cusip)` with `snapshot` equal to
`survey` or `eod`. The contract-month and session fields are calendar labels. Market timestamps
and release clocks are UTC. The derived rows carry basis, carry, funding, delivery and CTD
fields, with source price levels omitted.
