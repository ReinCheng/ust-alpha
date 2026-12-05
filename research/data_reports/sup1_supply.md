# SUP-1 monthly Treasury supply

The December 4, 2026 build has **281 monthly rows**, from July 2003 through November 2026.
The frozen study extract has **233 supply rows**, through the November 2022 statement published
December 6, 2022. All 281 selected SOMA snapshots reconcile exactly to the New York Fed's
published nominal notes and bonds total. [NY Fed SOMA summary](https://markets.newyorkfed.org/api/soma/summary.json)

## Inputs and timing

| Snapshot | Units and contents | Source |
| --- | --- | --- |
| `supply/mspd_market.csv` | MSPD table 3, marketable Treasury detail and subtotals, USD millions | [Treasury Fiscal Data](https://fiscaldata.treasury.gov/datasets/monthly-statement-public-debt/) |
| `supply/soma_tsy.csv` | Last available weekly snapshot per calendar month, par USD by CUSIP | [NY Fed SOMA holdings](https://www.newyorkfed.org/markets/soma-holdings) |
| `curves/feds200628.csv` | Svensson parameters, continuously compounded zero yields and coupon-equivalent par yields | [Federal Reserve nominal yield curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm) |
| `macro/gdp.csv` | BEA nominal GDP, USD billions at a seasonally adjusted annual rate, latest vintage | [FRED GDP](https://fred.stlouisfed.org/series/GDP) |

- **MSPD.** `e` is the statement's calendar month-end label. The builder sets
  `mspd_published` to 16:00 New York on the fourth business day of the next month. The
  calendar uses observed US federal holidays and the January 2, 2007 and December 5, 2018
  federal closures. The snapshot carries statement dates. Fiscal Data's October 2026 update
  date of November 5 and the scheduled December 4 release both agree with the modeled dates.
  Verified Fiscal Data release dates can be supplied with `--mspd-publications` as an
  `e,publication_date` CSV in ISO date format. [Fiscal Data release calendar](https://fiscaldata.treasury.gov/release-calendar/),
  [OPM federal holidays](https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/),
  [2007 closure](https://www.opm.gov/policy-data-oversight/snow-dismissal-procedures/status-archives/07/1/2/Closed-for-Mourning_165/),
  [2018 closure](https://www.opm.gov/chcoc/published-memos/?TransmittalID=1916)
- **SOMA.** Select the last snapshot with `soma_asof <= e`. The NY Fed's usual schedule is a
  Wednesday snapshot published Thursday afternoon. The build models availability at 16:30 New
  York on the first later federal business day, including for irregular snapshot dates. Every
  selected snapshot was available under that rule by `mspd_published`. Their dates are zero
  to six calendar days before `e`. [NY Fed publication schedule](https://www.newyorkfed.org/newsevents/news/markets/2003/an030501),
  [Federal Reserve weekly release convention](https://www.federalreserve.gov/releases/h41/)
- **GSW.** Use the latest fitted row with a usable 10-year par yield and
  `available_at <= mspd_published`. The [existing loader](gsw_curve.md) uses midnight UTC
  ten weekdays after observation, counting weekday holidays. The selected curves are 14 to 17
  calendar days older than MSPD publication. The SUP-1 data brief uses the MSPD publication
  cutoff for this input, which precedes the month-end curve cutoff described in pre-registration
  section 1. [Fed availability and vintage notes](https://www.federalreserve.gov/data/nominal-yield-curve.htm)
- **GDP.** `gdp_quarter` is the quarter-end date. If that quarter ends in month `q`,
  its value becomes eligible when month `q + 2` has elapsed, at 00:00 New York on the first
  of `q + 3`. For example, March GDP first enters a 15:00 New York month-end decision in June.
  Eligibility is constant within a decision month. Values are converted to USD SAAR and divided
  into TYE for the two unitless ratios. GDP and GSW use the supplied current vintages.
  Their release lags account for publication timing, and historical revisions can still affect
  the values. [FRED GDP](https://fred.stlouisfed.org/series/GDP)

Date labels are stored at midnight UTC, and publication timestamps are converted from New York
time to UTC.

## Par and duration

The Table 3 `Notes` and `Bonds` classes have nine-character CUSIPs in
`security_class2_desc` on every funded detail row. Use positive funded detail with maturity
strictly after `e`. Sum funded reopenings within a month and CUSIP, and check that their
security terms agree. Subtract same-CUSIP SOMA par and floor each security's private balance
at zero. The bill aggregates use the same procedure for `Bills Maturity Value`, matched to
SOMA `Bills`. The duration sums use nominal fixed-coupon notes and bonds.

At `e`, place regular semiannual coupons on the maturity date's day-of-month schedule,
preserving month-end dates for month-end maturities. The first future payment time is half the
actual days to the next coupon divided by the actual days in that full coupon period. Each
subsequent coupon adds half a year. This applies a regular schedule to all issues. It approximates
odd first coupons and uses contractual dates before any payment-day adjustment. A security
maturing by the next calendar month end uses its fractional time to maturity directly.
[Treasury coupon and actual-day conventions](https://www.ecfr.gov/current/title-31/subtitle-B/chapter-II/subchapter-A/part-356/appendix-Appendix%20B%20to%20Part%20356)

Discount the remaining cash flows including principal with the fitted continuous GSW zero
yields at their payment times. Solve for the semiannual yield to maturity that reproduces
the resulting dirty price. Modified duration is the flat-yield present-value-weighted average
payment time divided by `1 + yield / 2`. The 10-year benchmark has 20 equal semiannual periods and
a coupon equal to the same curve's 10-year par yield. Gross and private TYE in USD sum each
security's corresponding par times its duration divided by that benchmark's modified duration.
[GSW model and compounding conventions](https://www.federalreserve.gov/pubs/feds/2006/200628/index.html)

## Reconciliation

- **MSPD nominal.** The 73,165 distinct nominal CUSIP-months sum to the two published
  unmatured Notes and Bonds subtotals within USD 0.01 in every month. To reconstruct
  `Total Marketable`, start with total Notes and Bonds including matured balances, add
  total Bills at maturity value, inflation-indexed Notes and Bonds or consolidated TIPS,
  FRNs, and the Federal Financing Bank line where reported. This matches within USD 1
  for 274 of 281 months. The seven residuals are between USD 0.2 million and USD 1 million
  in absolute value. Use the FRN grand subtotal where the section has multiple totals.
  The May and June 2016 releases label their only FRN subtotal without the usual `Total`
  prefix. [MSPD Table 3](https://fiscaldata.treasury.gov/datasets/monthly-statement-public-debt/detail-of-treasury-securities-outstanding/)
- **MSPD bills.** Funded bill detail agrees with the unmatured bill subtotal in 280 of
  281 months to within USD 1. In June 2012 the detail is USD 25.0001554 billion higher
  than the unmatured subtotal. It is USD 0.425 million below the all-bills total, consistent
  with the small matured balance elsewhere in the snapshot. The build uses the funded
  CUSIP detail for this month as well.
- **SOMA.** Compare the sum of `NotesBonds` par at each selected as-of date with the
  published `notesbonds` field on the exact same date. The maximum difference is USD 0.
  Across all snapshots, 466 nominal holdings and 181 bill holdings had no matching live
  MSPD detail. Of those, 457 nominal holdings and 175 bill holdings had matured by `e`.
  The builder logs unmatched CUSIPs and overholdings by month. The snapshot had zero clipped
  balances. [NY Fed SOMA summary](https://markets.newyorkfed.org/api/soma/summary.json)

## Annual coverage

Dollar columns are USD billions at each year's last covered MSPD month-end. The two
SOMA match shares pool nominal holdings across that year's selected monthly snapshots.
The SOMA year-end column is the same in the detailed holdings and the official summary.
The last row uses November 2026.

| Year | Months | Nominal CUSIPs at end | Nominal par / total marketable | Gross nominal par | Private nominal par | SOMA nominal par | Private TYE | SOMA matched by count | SOMA matched by par |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2003 | 6 | 132 | 69.09% | 2,470.06 | 2,063.89 | 406.17 | 1,111.23 | 99.36% | 98.77% |
| 2004 | 12 | 138 | 68.10% | 2,696.55 | 2,268.07 | 436.43 | 1,194.87 | 98.79% | 97.27% |
| 2005 | 12 | 146 | 67.96% | 2,843.31 | 2,401.70 | 449.59 | 1,221.93 | 99.39% | 98.59% |
| 2006 | 12 | 154 | 67.72% | 2,940.47 | 2,480.56 | 467.86 | 1,268.96 | 99.39% | 98.43% |
| 2007 | 12 | 166 | 67.16% | 3,046.93 | 2,583.10 | 470.98 | 1,305.93 | 99.54% | 98.77% |
| 2008 | 12 | 171 | 58.42% | 3,386.76 | 2,976.27 | 410.49 | 1,456.85 | 99.50% | 99.03% |
| 2009 | 12 | 193 | 67.36% | 4,898.95 | 4,194.80 | 707.65 | 2,226.03 | 99.49% | 99.44% |
| 2010 | 12 | 221 | 72.93% | 6,464.31 | 5,525.89 | 943.38 | 2,945.77 | 99.59% | 99.66% |
| 2011 | 12 | 246 | 76.56% | 7,607.65 | 6,035.27 | 1,575.58 | 3,023.73 | 99.32% | 99.73% |
| 2012 | 12 | 266 | 77.51% | 8,567.20 | 6,996.33 | 1,571.25 | 3,236.28 | 99.33% | 99.92% |
| 2013 | 12 | 280 | 78.27% | 9,289.81 | 7,185.94 | 2,103.87 | 3,413.43 | 99.31% | 100.00% |
| 2014 | 12 | 296 | 78.33% | 9,805.28 | 7,458.57 | 2,346.71 | 3,649.51 | 99.47% | 100.00% |
| 2015 | 12 | 305 | 77.09% | 10,181.56 | 7,834.98 | 2,346.58 | 4,169.13 | 99.60% | 100.00% |
| 2016 | 12 | 303 | 74.79% | 10,411.86 | 8,091.52 | 2,332.04 | 4,625.88 | 99.22% | 99.44% |
| 2017 | 12 | 306 | 74.24% | 10,750.74 | 8,458.90 | 2,309.35 | 5,041.22 | 99.25% | 99.57% |
| 2018 | 12 | 313 | 73.45% | 11,471.50 | 9,406.74 | 2,082.97 | 5,636.92 | 99.22% | 99.12% |
| 2019 | 12 | 312 | 73.78% | 12,308.22 | 10,319.08 | 1,989.14 | 6,080.61 | 99.19% | 99.29% |
| 2020 | 12 | 316 | 66.40% | 13,931.15 | 9,973.94 | 3,989.92 | 6,117.96 | 99.11% | 99.47% |
| 2021 | 12 | 322 | 72.96% | 16,481.95 | 11,666.71 | 4,846.49 | 7,647.05 | 99.24% | 99.43% |
| 2022 | 12 | 327 | 73.43% | 17,577.46 | 12,916.46 | 4,702.35 | 8,956.68 | 99.25% | 99.47% |
| 2023 | 12 | 333 | 68.17% | 17,976.36 | 13,930.88 | 4,077.02 | 9,708.62 | 99.11% | 99.21% |
| 2024 | 12 | 345 | 68.52% | 19,377.04 | 15,747.60 | 3,629.43 | 10,979.94 | 99.36% | 99.44% |
| 2025 | 12 | 350 | 69.00% | 20,885.81 | 17,332.64 | 3,553.17 | 11,641.60 | 99.33% | 99.43% |
| 2026 | 11 | 354 | 67.73% | 22,012.33 | 18,436.93 | 3,597.86 | 12,521.30 | 99.21% | 99.37% |

In plain terms, Treasury's statement tells us how much of each security is outstanding.
The Fed's holdings tell us how much of that same security sits in SOMA. The remaining
par measures supply outside SOMA. Long-maturity bonds usually carry more interest-rate
exposure per dollar than short notes, so the table expresses that exposure in dollars
of a comparable ten-year note. Dividing by annualized GDP puts the exposure on a scale
that can be compared across years.

## Reproduction

```sh
uv run --locked python scripts/build_supply.py
uv run --locked python scripts/study_extract_sup1.py
```

Both commands take `--data-dir` for a shared input root and `--output` for a separate
destination. The extract can take `--supply` for a table outside the input root. It preserves
the CARRY-1 research tables byte for byte, omits its private cost file, and records the SUP-1
windows, source tables, spans and counts. The publication cutoff is strictly before
2023-01-01 00:00 UTC. The December 2022 statement belongs to the next release month.

| Input | SHA-256 |
| --- | --- |
| MSPD | `9aa8eba7efddc25cd4c5be09d2d84ed03fd9a578da358b2c120018d9c320281a` |
| SOMA | `7a45f9f20ae5eb937838900ef7393d5f286ebc1ce40762de42e04f21e2b2df8e` |
| GSW | `87e048ddcd2633558a3c8c0e20f6d9559f2c88299cc40ffe9d31a1c7b59c13b2` |
| GDP | `a22118b3c7a1a638d05d4bd8bf21a4b93d8c82d079e1e24ccc4d4ff2d7288387` |
