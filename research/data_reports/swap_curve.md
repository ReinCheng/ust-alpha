# USD swap curves and swap spreads from CME futures

The build derives USD SOFR and three-month LIBOR par rates from quarterly SR3 and GE
futures. It pairs them with GSW Treasury par yields, CME Micro Treasury Yield futures,
and synthetic delivery yields from Treasury futures. The local snapshot produced
31,654 par rates, 60,924 spreads and 5,849 Eris comparisons. The 2-, 3- and 5-year
SOFR settlements have the broadest coverage. SOFR has eleven 7-year settlements
and no 10-year observations at the liquidity cutoff.

## Inputs and contracts

The data come from the existing Databento `GLBX.MDP3` minute bars, UTC daily bars,
instrument definitions and statistics, via `ustalpha.data.store`. The data plan
records a personal-use Standard licence. Databento directs users to the dataset
licensing terms for redistribution rights. The report publishes aggregate diagnostics,
with the underlying panels kept in the local data tree. GSW is the Federal Reserve
staff's daily nominal coupon curve. It fits off-the-run nominal Treasuries and
excludes the on-the-run and first-off-the-run issues. [Databento feed specifications](https://databento.com/docs/datasets/glbx-mdp3) · [Databento licensing](https://databento.com/pricing/) · [Local data plan](../../docs/DATA_PLAN_STANDARD.md) · [Federal Reserve GSW curve](https://www.federalreserve.gov/data/nominal-yield-curve.htm)

- **SR3** is quoted as 100 less the ACT/360 annualized, compounded overnight SOFR rate
  for the reference quarter. The symbol's quarterly month is the start month. The
  contract expires near the next IMM date. **GE** is quoted as 100 less the three-month
  USD LIBOR fixing for spot settlement on its IMM date. The fixing occurs two London
  business days earlier. The builder reads listing year and month from the dated
  definition to handle symbol reuse and the GE conversion expiry changes.
  [CME SR3 reference quarters](https://www.cmegroup.com/articles/2024/sr3-tbf3-exposure-periods.html) · [CME Eurodollar specifications](https://www.cmegroup.com/content/dam/cmegroup/education/files/eurodollar-futures-foundational-concepts.pdf#page=10)
- **Eris SOFR** replicates an annual fixed-versus-compounded-SOFR swap per USD 100,000.
  Its date code names the effective quarter. A long receives fixed and pays SOFR.
  Price is `100 + A + B - C`, with `A` the remaining swap NPV in points, `B` past
  net coupon payments and `C` accrued price alignment interest. A price point is
  USD 1,000. For conversion to a clean par quote, remove unpaid coupon accrual from
  `A`, convert to dollars, divide by the matched clean coupon PV01 in USD per bp,
  and subtract the result from the contract coupon in bp. The family maps
  1/2/3/4/5/7/10/12/15/20/30 years to
  YIA/YIT/YIC/YID/YIW/YIB/YIY/YII/YIL/YIO/YIE. CME launched the SOFR contracts for
  the October 5, 2020 trade date. Earlier effective dates on long-dated contracts in
  the definition file reflect backdated swaps.
  [CBOT chapter 62](https://www.cmegroup.com/rulebook/CBOT/III/62.pdf) · [CME launch notice](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2020/07/SER-8625.pdf) · [Eris par-rate calculation](https://www.erisfutures.com/parrate)
- **Treasury–Eris** packages buy the Eris receiver and sell the dated Treasury
  future. ETU is two YIT against one ZT, EWV is YIW versus ZF, EBN is YIB versus ZN,
  and EYT is YIY versus TN. Each has a 1.0 quote price ratio. With `P` a price in
  points, the Type IV quote is
  `(P_eris - P_eris_prev_settle) - (P_treasury - P_treasury_prev_settle)`.
  ETU's quantity ratio accounts for ZT's larger notional. A positive quote means
  Eris outperformed the Treasury leg since those reference settlements. A level in
  rate units requires reconstructing the Eris price with both prior settlements
  and the current Treasury price, converting it as above, and subtracting the
  Treasury yield.
  [CME Treasury–Eris primer](https://www.cmegroup.com/articles/2024/trading-swap-spreads-with-futures-a-primer-for-eristreasury-swap-spreads.html) · [CME June 2025 price and quantity ratios](https://www.cmegroup.com/trading/interest-rates/files/ics-ratios-2025-06.pdf#page=8) · [Eris package conversion](https://www.erisfutures.com/parrate)
- An Eris calendar buys the earlier effective quarter and sells the later quarter
  of the same tenor at a one-for-one price difference. Listed Eris tenor spreads
  quote prior-settlement-relative price moves at the exchange's published price
  ratio. MAC SOFR futures deliver a cleared swap. Above 100, the floating-rate
  payer owes the fixed-rate payer USD 1,000 times the difference from 100 at
  delivery. Below 100, the payment runs in the opposite direction.
  [CME Eris calendar spreads](https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457323606/Eris%2BSwap%2BFutures%2Bon%2BCME%2BGlobex) · [CME Eris inter-commodity spreads](https://www.cmegroup.com/education/articles-and-reports/eris-sofr-swap-futures-inter-commodity-spreads) · [CME MAC SOFR specifications](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2020/07/SER-8625.pdf#page=5)

## Inventory

The catalogue identifies each outright and exchange-defined spread by root,
Databento instrument ID and symbol. It includes the first and last definition
receipts, expiration and first and last observed dates. The table counts dated
identities with trades and all dated definitions. Date ranges include statistics-only
observations. The bar columns give active dates and the median total bars on those
dates, summed across contracts. Minute dates are CME sessions and vendor daily dates
are UTC dates. The OI column gives dates with a report and the median sum of the
reported contract OI on those dates. Blank OI remains missing.

| Root | Traded / defined | First to last observation | Minute days / median bars | UTC daily days / median bars | OI days / median reported OI |
| --- | ---: | --- | ---: | ---: | ---: |
| GE | 4,046 / 7,927 | 2010-06-07 to 2023-06-20 | 3,353 / 20,723 | 4,034 / 324 | 3,290 / 10,843,324 |
| SR3 | 1,611 / 3,234 | 2018-04-20 to 2026-11-30 | 2,211 / 18,387 | 2,585 / 162 | 2,170 / 6,912,477 |
| YIT | 55 / 123 | 2020-09-18 to 2026-11-27 | 1,170 / 3 | 1,172 / 1 | 1,555 / 20,654 |
| YIC | 51 / 127 | 2020-09-18 to 2026-11-27 | 898 / 2 | 898 / 1 | 1,556 / 12,096 |
| YIW | 57 / 135 | 2020-09-18 to 2026-11-27 | 1,140 / 5 | 1,140 / 1 | 1,515 / 32,922 |
| YIB | 41 / 143 | 2020-09-18 to 2026-11-27 | 513 / 2 | 513 / 1 | 1,261 / 16,265 |
| YIY | 49 / 155 | 2020-09-18 to 2026-11-27 | 833 / 3 | 833 / 1 | 1,367 / 80,042 |
| YIE | 3 / 149 | 2020-09-18 to 2026-11-27 | 7 / 1 | 7 / 1 | 871 / 2,273 |
| ETU | 18 / 38 | 2024-02-23 to 2026-11-27 | 195 / 2 | 195 / 1 | 0 / — |
| EWV | 27 / 40 | 2023-11-03 to 2026-11-27 | 523 / 2 | 523 / 1 | 0 / — |
| EBN | 25 / 40 | 2023-11-03 to 2026-11-27 | 232 / 1 | 232 / 1 | 0 / — |
| EYT | 29 / 40 | 2023-11-03 to 2026-11-27 | 514 / 2 | 514 / 1 | 0 / — |
| T1S | 0 / 92 | 2020-09-18 to 2026-11-27 | 0 / — | 0 / — | 0 / — |
| F1S | 3 / 92 | 2020-09-18 to 2026-11-27 | 5 / 2 | 5 / 1 | 21 / 44 |
| S1S | 0 / 90 | 2020-09-18 to 2026-11-27 | 0 / — | 0 / — | 0 / — |
| N1S | 2 / 92 | 2020-09-18 to 2026-11-27 | 3 / 1 | 3 / 1 | 19 / 9 |
| E1S | 0 / 90 | 2020-09-18 to 2026-11-27 | 0 / — | 0 / — | 0 / — |
| B1S | 0 / 92 | 2020-09-18 to 2026-11-27 | 0 / — | 0 / — | 0 / — |

GE and SR3 account for 186 and 104 traded outright identities, respectively.
The snapshot contains dated definitions for the six Eris outright roots above.
The other five announced Eris SOFR tenor roots and the listed Eris tenor-pair
roots have no dated definitions in the snapshot. The six MAC codes represent
2-, 5-, 7-, 10-, 20- and 30-year SOFR swaps in table order.
[CME launch notice](https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2020/07/SER-8625.pdf)

The all-CME daily files had missing symbol mappings. The build recovered 1,671,663
positive-volume bars using an instrument ID with exactly one definition covering
the bar's UTC date. `bars_1d_remapped` identifies those counts. The minute marks
and liquidity screen use their separately identified source records. All 7,430
recovered September 2024 SR3 and Eris-family daily bars matched the UTC volume
and close aggregated from the minute tape.

## Construction and timing

The 15:00 New York mark uses each dated contract's last completed traded minute in
`[14:00, 15:00)` local time. The bar starting at 15:00 is outside the window. A
contract without a print within the window leaves a missing mark. `available_at`
is 15:00 ET for this mark. This is an interval-end estimate because aggregate bars
carry the interval start. The settlement uses `daily_stats.settle_px` at its
recorded `settle_at`. The reference view prefers the final flag and otherwise
retains the last reported settlement. Products can have different settlement
clocks, and a final update can arrive that evening or at a later replay. For each
tenor the last of the required publications governs the curve's availability.
The median recorded settlement lag from 15:00 ET was 4.44 hours. The 95th
percentile was 47.08 hours, including weekend publication and replays.
[Databento aggregate bars](https://databento.com/docs/schemas/ohlcv) · [Databento settlement statistics and timestamps](https://databento.com/docs/datasets/glbx-mdp3)

The strip starts at the first quarterly IMM on or after the observation date.
The spot-to-IMM stub uses that quarter's forward, held flat to the valuation date.
This avoids mixing already-fixed SOFR into the first projected quarter. Every
required contract has at least 100 open contracts in the most recently published
prior session OI, with a maximum OI age of seven calendar days. Publication must be
by 15:00 ET or the settlement receipt if earlier. An absent, stale or sub-threshold
quarter ends that day's continuous strip. The builder leaves maturities beyond its
end empty. The GE and SR3 samples overlap. The market switch is the April 17, 2023
session after CME's conversion weekend. `primary_benchmark` identifies GE before
that date and SR3 from then on. `conversion_session` identifies the switch date
when a curve is present. [CME GE-to-SR3 conversion](https://www.cmegroup.com/media-room/press-releases/2023/4/24/cme_group_completeskeymilestonesinconversionofeurodollarfutureso.html)

Each interval with futures-implied forward `f` in decimal and actual day fraction
`a = days / 360` adds a discount multiplier `1 / (1 + f*a)`. Discount factors are
log-linearly interpolated inside the strip. For a spot-start swap, the par coupon is
`(1 - D(T)) / sum(a_fixed * D(payment))`. The SOFR curve uses annual ACT/360 fixed
payments. GE uses semiannual 30/360 fixed payments and a single LIBOR projection
and discount curve. Both use unadjusted IMM and coupon dates and omit spot and
payment lags. The LIBOR curve therefore also carries term bank credit and
single-curve discounting error. [CME SOFR futures-to-swap example](https://www.cmegroup.com/articles/2025/price-and-hedging-usd-sofr-interest-swaps-with-sofr-futures.html) · [Bank of Canada swap-curve construction](https://www.oar-rao.bank-banque-canada.ca/record/859/files/wp00-17.pdf)

The base mark uses unadjusted futures rates. `convexity_bias_bp` is the positive
amount by which a simple illustrative adjustment lowers the par coupon. The
sensitivity subtracts `0.5 * sigma**2 * T1 * T2` from each decimal futures
forward, using 100 bp per square-root year for the normal short-rate volatility
and ACT/365 time from valuation. The approximation applies the Ho–Lee expression
to both strips without calibrating a stochastic model or modeling backward-looking
SOFR-specific convexity. [John Hull, Technical Note 1](https://www-2.rotman.utoronto.ca/~hull/TechnicalNotes/TechnicalNote1.pdf)

| Tenor | GE 15:00 | GE settlement | SR3 15:00 | SR3 settlement | Median convexity bias at settlement, GE / SR3 (bp) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 years | 3,053 | 3,134 | 1,389 | 2,083 | 0.67 / 0.67 |
| 3 years | 3,050 | 3,134 | 1,310 | 1,466 | 1.50 / 1.50 |
| 5 years | 3,038 | 3,134 | 1,182 | 1,264 | 4.12 / 4.11 |
| 7 years | 876 | 2,836 | 0 | 11 | 7.93 / 7.99 |
| 10 years | 6 | 688 | 0 | 0 | 15.39 / — |

GE coverage begins June 8, 2010 and ends April 14, 2023. SR3 settlements reach
two years on June 13, 2018, three years on February 3, 2021, and five years on
November 18, 2021. The eleven 7-year settlements are from December 5–19, 2022.
The latest SR3 mark and settlement in the snapshot are November 25 and 27, 2026.
On April 14, 2023, the last overlapping session, the 5-year GE settlement par rate
was 29.68 bp above the SR3 one. That difference illustrates the size of a
possible benchmark jump from splicing the two curves.

## Treasury legs

For **GSW**, the builder subtracts the same-date, same-tenor `SVENPY` par yield and
uses the GSW reader's ten-weekday publication estimate. Historical GSW revisions
remain a consideration for replay studies. For **CME Yield futures**, the nearby
2YY, 5YY and 10Y prices are quoted directly in percent yield and reference the
on-the-run Treasury for the monthly fixing. The build starts them at the August
16, 2021 launch and uses the nearest monthly contract with a same-session trade
known by the mark. This also filters carried settlements for untraded contracts.
There is no overlap between a supported 10-year strip and 10Y. For **deliverable
futures**, the prior-volume roll table selects ZT, Z3N, ZF, ZN and TN for the 2-,
3-, 5-, 7- and 10-year sectors. TN records before the January 11, 2016 Ultra
10-Year launch are excluded. The conversion inverts a synthetic 6% semiannual
bond with a fixed short-end basket term of 21, 33, 50, 78 or 113 months at delivery.
Actual CTD yield, financing and delivery options require dated deliverable cash
inputs. All spread records use the later of the two legs' availability.
[GSW availability and revisions](gsw_curve.md) · [CME Yield futures](https://www.cmegroup.com/articles/2024/micro-treasury-futures-vs-yield-futures.html) · [Yield futures launch](https://www.cmegroup.com/notices/electronic-trading/2021/08/20210809.html) · [Ultra 10-Year launch](https://www.cmegroup.com/tools-information/lookups/advisories/ser/SER-7551.pdf) · [CME Treasury delivery grades](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html)

Each cell below gives the number of paired dates and the 5th, 50th and 95th
percentile of CME yield less GSW yield in bp. The Treasury-leg gap is the negative
of the corresponding swap-spread gap. Each mark and tenor counts overlapping
GE and SR3 dates once.

| CME source | Tenor | 15:00 dates | 15:00 P05 / median / P95 | Settlement dates | Settlement P05 / median / P95 |
| --- | --- | ---: | ---: | ---: | ---: |
| Yield futures | 2 years | 768 | −12.66 / −5.05 / +3.57 | 1,009 | −12.96 / −4.59 / +3.72 |
| Yield futures | 5 years | 157 | −7.24 / −0.46 / +2.96 | 417 | −7.65 / −1.46 / +3.58 |
| Delivery proxy | 2 years | 3,947 | −15.89 / −6.85 / +11.51 | 4,041 | −15.98 / −6.87 / +11.51 |
| Delivery proxy | 3 years | 1,567 | −22.37 / −7.77 / +4.86 | 1,600 | −22.36 / −7.79 / +4.83 |
| Delivery proxy | 5 years | 3,933 | −61.30 / −36.02 / −4.03 | 4,016 | −61.31 / −36.20 / −4.19 |
| Delivery proxy | 7 years | 875 | −42.25 / −30.84 / −14.35 | 2,805 | −48.91 / −32.62 / −16.69 |
| Delivery proxy | 10 years | 0 | — | 6 | −56.16 / −55.11 / −47.98 |

The 5YY settlement distribution has a long tail. The largest positive gap was
127.59 bp on September 12, 2024. The settlement matched the sole traded minute
for that contract that session, at 03:32 ET.
The `15:00` sample requires a trade in the final hour and had tighter dispersion.

## Eris and listed spread checks

Eris outright rows use the nearest forward-starting quarterly contract with a
same-session trade. Listed rows use the package's own dated legs, including
different effective and delivery months, and the immediately preceding observed
Treasury session. The reconstruction requires positive settlements for both legs
that were already published when the package's last included minute completed.
The gap below subtracts the standalone Eris mark from the package-implied Eris
mark. A residual can reflect the time between the last trades of the three
contracts. The table uses matched 15:00 marks and includes all dated packages on
each matched date. The last column gives the median and sample size when the
last completed leg bars were at most five minutes apart.

| Package | Quotes / dates | Median leg skew (min) | P05 / median / P95 (price points) | Median at ≤5 min (points, n) |
| --- | ---: | ---: | ---: | ---: |
| ETU | 40 / 40 | 28.5 | −0.054 / 0.000 / +0.031 | −0.0028 (7) |
| EWV | 93 / 91 | 28 | −0.068 / −0.003 / +0.058 | −0.0031 (12) |
| EBN | 29 / 28 | 31 | −0.165 / −0.015 / +0.096 | +0.0019 (5) |
| EYT | 72 / 70 | 33 | −0.156 / −0.007 / +0.111 | −0.0112 (13) |

A clean Eris level requires its dated coupon, previous net payments, unpaid
accrual, price alignment interest and clean PV01. The Databento price and
statistics snapshot provides zero complete historical rows of those analytics.
The builder accepts an `--eris-analytics` Parquet with unique `date, symbol`
keys, `coupon_bp`, `past_payments_px`, `alignment_interest_px`, `unpaid_accrual_px`,
`pv01_usd`, and a timezone-aware `available_at`. With it, the output includes
outright rate, package-implied rate, and the corresponding Treasury spreads and
curve gaps. These level fields are empty in the current build. [CME Eris analytics fields and release cycles](https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457222980/Eris%2BPAI%2BDataset) · [Eris price-to-par formula](https://www.erisfutures.com/parrate)

Before the Eris effective date, paid and unpaid coupons are zero. For these
contracts, the change proxy divides the price move since the prior settlement by
the previous SR3 strip's estimated coupon PV01 and reverses the sign. For a
USD 100,000 swap, the PV01 estimate is USD 10 times the strip annuity in years.
The proxy sets one-session price-alignment drift to zero and uses a spot annuity
for the forward swap. The strip must have the same dated legs on both observations.
For the listed packages, subtracting the same dated Treasury yield change from
both swap changes leaves the same gap between changes.

| Comparison with SR3 change | Mark | Matched quotes | Mean gap (bp) | P05 / median / P95 (bp) |
| --- | --- | ---: | ---: | ---: |
| YIT outright | 15:00 | 260 | −0.27 | −2.63 / −0.11 / +1.71 |
| YIC outright | 15:00 | 133 | 0.00 | −2.06 / −0.06 / +2.29 |
| YIW outright | 15:00 | 371 | −0.06 | −1.46 / −0.08 / +1.72 |
| YIT outright | Settlement | 1,102 | −0.10 | −1.01 / −0.08 / +0.73 |
| YIC outright | Settlement | 771 | −0.07 | −0.77 / −0.07 / +0.60 |
| YIW outright | Settlement | 999 | −0.05 | −0.62 / −0.06 / +0.51 |
| YIB outright | Settlement | 2 | 0.00 | −0.38 / 0.00 / +0.37 |
| ETU package | 15:00 | 39 | −0.21 | −1.36 / −0.19 / +0.40 |
| EWV package | 15:00 | 93 | −0.09 | −0.63 / −0.07 / +0.34 |

EBN, EYT and YIY have no paired SR3 change observations. Finally, the input values
from Eris's August 29, 2024 EYT example imply an Eris rate of 337.07 bp and a
spread of −49.33 bp using its CTD yield of 386.40 bp. The page displays −46.7 bp,
a 2.63 bp discrepancy from its own inputs. The synthetic TN inversion gives
427.05 bp at the example's Treasury futures price, 40.65 bp above the stated
CTD yield. That difference matters for invoice spread levels. [Eris worked EYT example](https://www.erisfutures.com/parrate)

## Public level and sign checks

The table compares published levels with the same-date settlement-strip spread
over GSW in yield bp (strip levels are kept local; only the spread is shown). FRED's discontinued DSWP10 is an 11:00 ET three-month-LIBOR swap
fixing and DGS10 is the H.15 constant-maturity Treasury series. The filings give
their own benchmark Treasury snapshots. Clock differences and issue selection
both contribute to the gaps. [FRED DSWP10 levels](https://fred.stlouisfed.org/data/DSWP10) · [FRED DSWP10 fixing convention](https://fred.stlouisfed.org/series/DSWP10) · [FRED DGS10 levels](https://fred.stlouisfed.org/data/DGS10)

| Date | Benchmark and tenor | Public swap / Treasury / spread (bp) | Strip spread vs GSW (bp) | Public source |
| --- | --- | ---: | ---: | --- |
| 2015-01-21 | LIBOR 10y | 194 / 187 / +7 | +23.17 | FRED |
| 2015-09-17 | LIBOR 10y | 229 / 221 / +8 | +11.74 | FRED |
| 2015-09-30 | LIBOR 10y | 201 / 206 / −5 | — | FRED |
| 2016-03-01 | LIBOR 10y | 163 / 183 / −20 | −14.25 | FRED |
| 2020-03-31 | LIBOR 5y | 52 / 38 / +14 | +3.60 | [Arlington 10-Q](https://www.sec.gov/Archives/edgar/data/1209028/000156459020024109/ai-10q_20200331.htm) |
| 2020-03-31 | LIBOR 10y | 72 / 67 / +5 | — | [Arlington 10-Q](https://www.sec.gov/Archives/edgar/data/1209028/000156459020024109/ai-10q_20200331.htm) |
| 2024-09-30 | SOFR 5y | 325 / 356 / −31 | −32.26 | [AGNC 10-K](https://www.sec.gov/Archives/edgar/data/1423689/000142368925000007/agnc-20241231.htm) |
| 2024-12-31 | SOFR 5y | 404 / 438 / −34 | −30.05 | [AGNC 10-K](https://www.sec.gov/Archives/edgar/data/1423689/000142368925000007/agnc-20241231.htm) |

The 61 usable GE 10-year GSW settlement spreads in 2015 were all positive
(median +21.59 bp), ending September 17. All six paired dates from February 23
through March 1, 2016 were negative (median −14.22 bp). The 2015 crossing falls
between those samples. The illustrative convexity adjustment changes the sign on
15 of the 61 2015 dates, including September 17. A separate coverage check that
allowed any reported OI still found no 10-year strips during 2019–2020. It added
nine dates in March 2018 and yielded +5.26 bp on September 30, 2015, when FRED
showed −5 bp. This supports leaving the observations outside the liquidity screen
out of the panel. [New York Fed 2015–16 spread history](https://www.newyorkfed.org/research/epr/2018/epr_2018_negative-swap-spreads_boyarchenko.html)

Public sources show a negative 10-year spread at several 2019 quarter-ends and
during the March 2020 Treasury selloff, followed by a rebound near zero. Arlington
reported +5 bp at the March 2020 quarter-end. The 10-year strip has no data for
2017–2020 at the published cutoff. The available 7-year GE spreads are a separate
tenor and show medians of +6.44, +15.01, −0.14 and +3.62 bp in 2017–2020.
[Arlington 10-Q](https://www.sec.gov/Archives/edgar/data/1209028/000156459020024109/ai-10q_20200331.htm) · [Treasury advisory committee chart](https://www.treas.gov/system/files/221/CombinedChargesforArchivesQ12021.pdf#page=80) · [St. Louis Fed annual spread averages](https://www.stlouisfed.org/on-the-economy/2025/oct/are-u-s-treasuries-still-convenient)

## Research use

Use settlement versus GSW for a broad daily 2–5 year cash-benchmark comparison.
For decision inputs, take the spread only after its `available_at` and retain
the observation date to measure staleness. The GSW file's revision history limits
strict historical replay. Use the 15:00 strip and the same-date Yield futures
where a study needs a contemporaneous futures-only proxy, especially at 2 years.
For changes, require the same dated contract across marks and keep GE and SR3
within their own regimes. The synthetic Treasury delivery series can support
same-contract change checks. Its level gaps and missing CTD and financing inputs
make it unsuitable for valuing invoice spreads. The Eris change comparison is
usable for 2–5 year validation. Historical 7–10 year level research requires an
independent swap level source with better coverage.

## Local outputs

Run `uv run --locked python scripts/build_swap_curve.py` against the existing store.
The default is the data root's `swaps/v1`. `--data` selects the read-only source,
`--output` selects a new destination, and `--start` and `--end` select an inclusive
start and exclusive end. Tables are written as zstd Parquet in one completed build.
The manifest records the GSW input hash, observation bounds and panel counts.
The verification build used June 7, 2010 through December 7, 2026 as its date
bounds, with December 8 exclusive and the destination outside the worktree.

| Table | Primary key and main values |
| --- | --- |
| `inventory_contracts.parquet` | Root, instrument ID and symbol. The catalogue includes definitions with no observations, first/last listing and data dates, expiry, count of traded dates, bar and OI coverage. |
| `inventory_daily/year=…` | Root, instrument ID, symbol and date. Counts of distinct positive-volume minute starts by CME session and of vendor daily bars by UTC date, including the remapped count. OI and cleared volume in contracts have individual receipt times. Minute counts use 17:00 ET for release and UTC daily counts use the following midnight. |
| `par_swap/year=…` | Observation date, benchmark, mark and tenor. Par rate and convexity sensitivity in bp, terminal discount factor, annuity in years, and dated strip symbols with minimum OI. |
| `swap_spread/year=…` | Par key plus Treasury source. Swap less Treasury in bp, with each leg's availability, and the futures root and contract when applicable. |
| `eris_comparison/year=…` | Date, mark, comparison kind, root and symbol. Matched contracts, price gaps in points, basis-point proxies, reference rates where available, and separate constituent timestamps. |

`ustalpha.data.swaps.par_swap` and `swap_spread` return long-form records over a
half-open range. For historical decisions, pass a timezone-aware `asof` to enforce
the release time or use `available_at` in a backward as-of join for a vector of
decisions. The default Treasury source is GSW, with `cme_yield_future` and
`cme_delivery_proxy` available explicitly.

The built Parquet tables had unique primary keys and nonmissing UTC availability
times. All published discount factors and annuities were positive, all rates
and spreads were finite, and each spread's release matched its later component.
The synthetic tests cover the 15:00 bar boundary in both daylight and standard
time, deferred settlement marks, GSW release timing, gaps in the strip, dated
daily bar identities, and the two-leg package conversion.
