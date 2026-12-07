# Public reference series for 10-year Treasury futures implied volatility

Read on 2026-12-07. No account was created, no terms page was accepted, and no licensed history file was downloaded. A figure below is from a page that rendered on that read. Where a page did not give a fact, the card says **not found**.

Our series, in `research/data_reports/zn_option_iv.md`, is a Black-76 at-the-money price implied volatility of options on 10-year note futures. The stored column is an annual decimal. Constant maturity is 7 or 30 elapsed days. The mark clock is 14:00 Chicago, on settlement prices. The project's daily yield volatility in basis points is

```text
daily_yield_bp = price_iv_decimal * 10000 / (6.3 * sqrt(252))
```

The 6.3 is the project's modified-duration proxy, not the CTD duration that day. `sqrt(252)` is about 15.8745, so `6.3 * sqrt(252)` is about 100.009 and one annual price-vol percent point is about 0.9999 daily yield basis points. That numerical near-match is an accident of the 6.3 and the 252-day step. It is not a property of TYVIX, CVOL, or MOVE.

## 1. Cboe/CBOT 10-year Treasury Note Volatility Index (TYVIX, originally VXTYN)

### What was disseminated

Cboe and CME announced on 23 May 2013 that Cboe had begun disseminating the CBOE/CBOT 10-year U.S. Treasury Note Volatility Index, ticker `VXTYN`. The press release says the index applies the Cboe VIX methodology to CME Group's 10-year U.S. Treasury note futures options. Antonio Mele and Yoshiki Obayashi of Applied Academics contributed. The same release points to `www.cboe.com/VXTYN`.

https://www.cboe.com/TYVIX returned **404** on this read. The old `VXTYN` page was not re-fetched.

Later contract text uses two tickers. A CFE filing effective 15 January 2015 (submission text in the CFTC file below) lists futures ticker `VXTY` and cash ticker `VXTYN`. The CFE rule chapter deleted in 2020 lists futures `VXTY` and cash index `TYVIX`, and gives the contract multiplier as $1,000 times the index (a level of 14 is a $14,000 contract). Mele's June 2025 note calls the index TYVIX and says it was originally `VXTYN`.

FRED's series id is still `VXTYN`. The FRED title is "CBOE 10-Year Treasury Note Volatility Futures (DISCONTINUED)". The 2015 filing uses `VXTYN` for the cash index and `VXTY` for the futures. The prints are on the scale of a percentage volatility index (the last print is 4.71), which matches the cash index in the CFE multiplier example and does not look like a futures contract month. This card treats the FRED series as the cash index under its old ticker, and flags the word "Futures" in the FRED title as FRED's label, not as a second identification.

### Methodology, units, tenor

The 23 May 2013 release: the index is the VIX methodology applied to 10-year note futures options.

The 2015 CFE filing: the `VXTYN` index uses real-time mid-quotes of CBOT options on 10-year note futures (`OZN`) and is "designed to reflect investor's consensus view of the expected volatility of CBOT 10-Year Treasury Note futures (TY futures) over the next 30 calendar days." The calculation uses at-the-money and out-of-the-money options. Time to expiration is "a fraction of a year (or 30/365 in the formula)." The index is 100 times a square root. The special quotation used to settle the futures uses CBOT daily settlement prices of the same options, with a different strike-inclusion rule. That special quotation is not the daily close.

Cboe's SRVIX white paper, which thanks Mele and Obayashi for their work on this index, says SRVIX is a basis-point interest-rate volatility and "this is in contrast to the Cboe/CBOT 10-Year US Treasury Note Volatility Index ('TYVIX'), which is quoted as a percentage price volatility." The same paper says VIX and TYVIX interpolate across listed expiries to hold a constant maturity; SRVIX does not, because swaption dealers quote fixed maturity and tenor lengths.

Mele (page dated by its suggested citation as June 2025) calls TYVIX a measure of expected **price** volatility from options on 10-year Treasury note futures. He writes that price volatility in this market is not automatically model-free: the numeraire, the mismatch between option maturity and the underlying futures, and American exercise all matter, and he points to Mele and Obayashi (2015, chapter 4) for the treatment Cboe adopted. This card does not re-derive that book. The Springer page was not opened.

Taken together, from the pages that rendered:

- Unit: percentage price volatility of 10-year note **futures**, not a yield volatility.
- Tenor: 30 calendar days.
- Year fraction in the 2015 formula: 365.
- Construction: VIX-style, at- and out-of-the-money options, not a Black-76 inversion at one strike.
- Spot inputs: real-time mid-quotes. Futures expiry uses a settlement-price special quotation.

The clock of the daily value on FRED is **not found**. FRED says "Daily, Close" and does not give a timestamp. The 2015 specification's trading hours (7:00 a.m. to 3:15 p.m. Chicago) are the hours of the futures on the index, not a statement that the cash close is 15:15 Chicago.

### Start, end, and what is still free

Live dissemination began 23 May 2013 (Cboe release). FRED's date range for `VXTYN` is 2 January 2003 through 15 May 2020, frequency daily close, units "Index", source Chicago Board Options Exchange, last updated 17 June 2020 9:20 a.m. CDT. The series page shows 15 May 2020 as 4.71. The notes line is "Copyright, 2016, Chicago Board Options Exchange, Inc. Reprinted with permission."

The CSV endpoint returned rows with no login. Windows read on this date:

| observation_date | VXTYN |
| --- | ---: |
| 2003-01-02 | 9.06 |
| 2013-05-23 | 5.39 |
| 2013-06-18 | 6.10 |
| 2013-06-19 | 6.48 |
| 2013-06-20 | 6.86 |
| 2020-03-13 | 9.55 |
| 2020-03-16 | 10.45 |
| 2020-03-18 | 15.39 |

File URL, which served those rows:

https://fred.stlouisfed.org/graph/fredgraph.csv?id=VXTYN

Cboe's own historical-data page, opened the same day, links free daily files for VIX, VVIX, VIX9D, OVX, GVZ, VXAPL, VXAZN, VXEEM, and VXO. TYVIX is not on that list. A Cboe CSV URL for TYVIX was **not found**.

The FRED file contains prints before 23 May 2013, including 9.06 on 2 January 2003 and 5.39 on the announcement day. No Cboe document opened here says whether that earlier segment is a back-calculation. Do not treat a pre-23 May 2013 row as a value Cboe was disseminating that day.

CFE ceased listing any `VXTY` futures on 3 April 2020 and deleted the rule chapter effective 8 June 2020 (CFE-2020-013). The FRED index continues through 15 May 2020, after the futures listing stopped. A Cboe notice that the cash index itself stopped on 15 May 2020 was **not found**. What is in hand is FRED's "DISCONTINUED" label, the last date, and Mele's statement that TYVIX "is no longer actively disseminated, although remaining available via FRED" and was "discontinued in 2020."

A separate Cboe notice dated 3 January 2018 says that after the close on Friday 5 January 2018, dissemination over the CSMI (MDI) feed ceases for a list that includes the Cboe First, Second, and Third Month 10-Year Treasury Note Volatility Indexes, tickers `TYVIX1`, `TYVIX2`, and `TYVIX3`. That notice is the term-structure indexes. It is not the headline 30-day index.

### Conversion onto our scale

```text
price_iv_decimal = VXTYN / 100
daily_yield_bp   = (VXTYN / 100) * 10000 / (6.3 * sqrt(252))
```

A FRED print of 6.10 is a price IV of 0.0610 and a project daily yield volatility of about 6.10 basis points. The second step uses our fixed 6.3-year duration and a 252-day divisor on a volatility that the 2015 formula annualizes with a 365-day year. Both steps are the project convention. TYVIX itself is not a yield volatility and not an at-the-money Black volatility.

Level comparison with our 30-day at-the-money price IV, in percent, on six dates already published in `zn_option_iv.md`:

| Trade date | Our 30-day ATM price IV (%) | FRED VXTYN |
| --- | ---: | ---: |
| 2013-06-18 | 5.84 | 6.10 |
| 2013-06-19 | 6.26 | 6.48 |
| 2013-06-20 | 6.59 | 6.86 |
| 2020-03-13 | 8.90 | 9.55 |
| 2020-03-16 | 8.67 | 10.45 |
| 2020-03-18 | 11.43 | 15.39 |

On these six dates the FRED print is higher, by 0.22 to 3.96 percentage points. The 18 March 2020 gap is the large one. This is a spot check of levels and dates. It is not a validation. The clocks differ (our 14:00 Chicago settlement versus a FRED close whose timestamp was not found), and the estimators differ (Black-76 at the money versus a VIX-style strip). A higher strip than the at-the-money is what a smile produces. The card does not split the 18 March gap across those causes.

### What is not a replacement series

Mele writes that TYVIX was replaced in 2024 by a later Cboe design, and he separates two tickers. `VXTLT` is price volatility from options on U.S. Treasury ETFs, in particular the iShares 20+ Year Treasury Bond ETF (TLT). `VIXTLT` is the basis-point version, `100 * V / D`, with `D` an estimate of the ETF's modified duration. Neither is an implied volatility of options on 10-year note futures.

Cboe Global Indices notice C2026070102, 1 July 2026, says calculation of `VIXTLT` ceases prior to the open on Friday 31 July 2026. Mele's page still describes `VIXTLT` as maintained in real time. The cessation notice is the later primary document for that ticker. The `VXTLT` dashboard URL was opened and did not render a methodology or a history file.

## 2. CME Group CVOL (TYVL, TYVY, and the 5-year and bond twins)

### Tickers

CME Group Benchmark Administration's CVOL methodology (version table through 1.7.1, tenorselection change dated 18 March 2026) lists, for interest rates:

| Contract | Tenor group | Price index | Yield index | ATM (price / yield) |
| --- | --- | --- | --- | --- |
| 2-year T-note (`OZT`) | 3 | `TUVL` | `TUVY` | `TUAM` / `TUAY` |
| 5-year T-note (`OZF`) | 4 | `FVVL` | `FVVY` | `FVAM` / `FVAY` |
| 10-year T-note (`OZN`) | 4 | `TYVL` | `TYVY` | `TYAM` / `TYAY` |
| 30-year T-bond (`OZB`) | 4 | `USVL` | `USVY` | `USAM` / `USAY` |

Each single product also has up-variance, down-variance, skew, and convexity symbols in the same table (`TYUP`, `TYDN`, `TYSK`, `TYCV` on the 10-year price side; `TYUY`, `TYDY`, `TYSY`, `TYCY` on the yield side). The curve aggregates are `TPVL` (price: `TUVL`, `FVVL`, `TYVL`, `USVL`) and `TVL` (yield: `TUVY`, `FVVY`, `TYVY`, `USVY`), weighted by dollar vega open interest. The CME FAQ describes the Treasury aggregate as 2-year, 5-year, 10-year, and 30-year.

Ultra 10-year and Ultra bond CVOL tickers were **not found** in that interest-rate table.

The same symbols appear on the CME client-systems wiki for the end-of-day dataset (`TYVL` as "10-Year T-Note Futures (Price Volatility)", `TYVY` as the yield volatility, `USVL` / `USVY` as the 30-year).

### Methodology, units, tenor, clock

The FAQ: CVOL is a 30-day forward implied volatility from options on the underlying future, an "annualized standard deviation as used in typical option pricing models." One or two expiries are time-weighted in variance to 30 days, then square-rooted. The end-of-day benchmark "is calculated once per day, after regular trading session closes, and uses option and future settlement prices." The live index is every 15 seconds and is a different incorporation of the far wing. For a cross-check of our settlement marks, the end-of-day index is the one that uses settlement prices.

The methodology PDF gives the single-tenor formula as

```text
sigma_N = 100 * sqrt( (2/T) * sum_i (delta_K_i / F_N^2) * exp(R_N * T_N) * O_Ki )
```

`T` is "the amount of time as a fraction of a year (365 days)" from the calculation time to expiry. Inputs are final pre-clearing settlement prices of the calls and puts, the futures settlement (replaced by a put-call parity synthetic if it disagrees with the published future by more than two option ticks), and a CME-clearing SOFR discount factor. Options included are calls with strike at or above the futures price and puts with strike at or below it, with positive settlement prices. Strikes that sit at the minimum tick for three in a row are tapered (100 percent, 50 percent, 25 percent) and anything beyond is dropped.

So the published **price** index (`TYVL`, `FVVL`, `USVL`, `TUVL`) is 100 times an annualized standard deviation of the futures price, with the year counted in 365-day fractions. It is a whole-strip variance, not our Black-76 at-the-money.

The FAQ calls the estimator "simple variance" or "Gaussian variance" and distinguishes it from log variance, on the argument that simple variance allows a negative underlying. The formula printed in the methodology divides by `F^2` and scales by 100, which is the return-variance form. This card uses the printed formula for the unit. The two descriptions are both CME's.

Tenor selection 4, which covers the 10-year, 5-year, and bond: if a monthly expiry has DTE exactly 30, that expiry is used alone. Otherwise the near monthly is the one closest to 30 days with `10 <= DTE < 30`, and the far monthly is the one closest to 30 days with DTE above 30 (and above the near). The PDF has fallbacks when a chosen expiry has no settlement. The 30-day mix, written on the variances before the square root, is

```text
sigma_H = sqrt( ((T2 - TH) * sigma_1^2 + (TH - T1) * sigma_2^2) / (T2 - T1) )
```

with `TH` the 30-day horizon.

The at-the-money indicator (`TYAM`) is closer to our object than `TYVL` is. The methodology prices a synthetic at-the-money option (Brenner-Subrahmanyam if the future lands on a strike; otherwise a 50-delta step from the nearest strike) and sets

```text
sigma_atm ≈ 100 * sqrt(2 * pi / T) * O_0 / F
```

with `T` again in 365-day years. That is an approximation to at-the-money implied volatility, not a Black-76 inversion, and it is still on the CVOL tenor rather than on our total-variance interpolation to 30 elapsed days.

Yield indexes (`TYVY` and the twins) are "an annualized basis point (BP) volatility." The glossary defines BP as 0.01 percent. The PDF says the DV01 of the cheapest-to-deliver bond is used, "the change of a bond price for a 1 basis change of the rate associated with that bond," and that the conversion is done at the variance level:

```text
sigma_bp^2 = (F_T^2 / DV01_T^2) * sigma_T^2
```

with that scaling applied inside the 30-day variance mix, using each tenor's own futures price and DV01. Up-variance and down-variance swap sides when the numeraire is the yield, because a call on price is a put on yield. The PDF does not say in one sentence whether `sigma_T` is the decimal volatility or the published index that has already been multiplied by 100. Putting the percentage index (6 rather than 0.06) through `F / DV01` produces basis-point levels on the order of thousands, which is not a Treasury yield volatility. The reading that fits the words "variance calculation" and the displayed factor of 100 outside the square root is that `sigma_T` is the decimal. That reading was not checked against a published `TYVL`/`TYVY` pair, because the history is not a free file. The formula also puts the CTD bond's DV01 next to the futures price and does not mention the conversion factor. Those two ambiguities are open.

Publication clock, methodology section 9.1: settlement prices are available by 7:00 p.m. ET; the indexes are published by 9:00 p.m. ET the same day, on the CME Globex U.S. holiday calendar. If the SOFR rate or the DV01 is missing, the previous day's value is used. The end-of-day index is therefore on the same settlement prices our builder uses, and it is published that evening. It is not a 14:00 Chicago print.

### History, and whether the file is free

CME's 17 November 2020 release: daily publication had begun, first on eight indexes, including the "10-Year Treasury CVOL Index (price and yield volatility indexes)," and "the daily indexes will be available with two years of historical data." The release does not give the first historical date. It says calculations are daily, at the end of the trading session, via the QuikStrike visualizer and CME DataMine.

The FAQ opened on this date: the latest values are on the visualizer, "meant for view-only referential consumption and not for commercial purposes." "Registered users can also download CVOL End-of-Day historical data for each index through CME DataMine," at `https://datamine.cmegroup.com/#/datasets/volindx`. The methodology says historical values for the last two years are on DataMine and QuikStrike "subject to a license agreement."

The client-systems wiki, opened the same day, says two things that do not match. "Up to nine years of history are available to license for each CVOL End of Day index through CME Group DataMine." The FAQ on that wiki says "2 years to start from the 11/2/2020 launch date." This card does not pick one. Both sentences are a license, not a free file.

A free daily history of `TYVL` or `TYVY`, with no account and no terms click, was **not found**.

The wiki links one-day sample CSVs, including a Treasury **yield** aggregate (`TVL`), not `TYVL`:

https://www.cmegroup.com/clearing/files/volindx-tvl-interest-rates-20210526.csv

A fetch of that URL failed on this read. The sample was not opened, so no level from it is used. The wiki's file schema, which is on the page, has `Date`, `FutPrice`, `Var30`, `UpVar30`, `DnVar30`, `Skew1_30`, `Skew2_30`, `Atm30`, `Conv30`, and `SourceDate`. The numeric example next to that schema is repeated for the FX file and is not used here as a Treasury print.

### Conversion onto our scale

For the price index, the same map as TYVIX:

```text
price_iv_decimal = TYVL / 100
daily_yield_bp   = (TYVL / 100) * 10000 / (6.3 * sqrt(252))
```

`TYAM / 100` is the better price-vol analogue of our at-the-money series, with the Brenner-Subrahmanyam and tenor differences above. `TYVL / 100` is the whole strip and should sit above `TYAM / 100` when convexity (`TYVL / TYAM`) is above 1, which is how the methodology defines that indicator.

For the yield index, if `TYVY` is the annualized basis-point volatility the PDF describes, the project daily number is

```text
daily_yield_bp = TYVY / sqrt(252)
```

and the project price IV is the inverse of the duration map,

```text
price_iv_decimal = daily_yield_bp * 6.3 * sqrt(252) / 10000
                 = TYVY * 6.3 / 10000
```

That second line replaces CME's that-day CTD DV01 with our fixed 6.3. It is a convention translation, not an identity. `F / DV01` from the CME formula is the duration analogue CME actually uses, and this card does not have a published DV01 series to invert. Dividing a 365-day annualized volatility by `sqrt(252)` is the project's daily step, not CME's.

`FVVL` and `USVL` convert the same way on their own underlyings. They are not a 10-year futures volatility. `TVL` is a vega-weighted yield-volatility basket of 2-year, 5-year, 10-year, and bond, and it does not convert to our 10-year price IV by the 6.3 factor.

## 3. ICE BofA MOVE index

### What the opened pages say it measures

The ICE developer catalog, opened this date: "The ICE BofA U.S. Bond Market Option Volatility Estimate Index (MOVE) is the leading indicator of fixed-income market volatility. It measures U.S. bond market yield volatility by tracking a basket of over the counter options on U.S. interest rate swaps." Versions also track baskets of 3-month and 6-month options. History: "Since 1996." Frequency: intraday and daily. Delivery: ICE Connect, ICE Consolidated History, ICE Consolidated Feed, ICE Data API, ICE Data Files. The page says "Log in to check our coverage." No weights, no at-the-money statement, and no close time are on that page.

ICE's 5 August 2019 acquisition release: MOVE "tracks the movement in U.S. Treasury yield volatility implied by current prices of one-month over-the-counter options on 2-year, 5-year, 10-year and 30-year Treasuries." The same paragraph says ICE would also acquire variations with different expiries "as well as other indices that similarly measure volatility in the U.S. interest rate swap market." Harley Bassman is quoted calling MOVE "the VIX for Bonds."

Merrill Lynch's 12 October 1998 note (Gerald Lucas and Timothy Quek), the desk document that presents the index: "MOVE is based on one-month OTC implied yield volatility (normalized), weighted in the following manner: 20% 2-Yr, 20% 5-Yr, 40% 10-Yr and 20% 30-Yr." The graph is labeled "Weighted Average Normalized Yield Vol (bp)" and the axis runs from April 1988. The 10-year is overweight "since it is the benchmark maturity for OTC options." The note does not say whether those one-month options are on Treasuries or on swaps. A chart on the same note is "10-Yr CBT Futures: Implied Normalized Price Volatility," a separate object from MOVE.

The three pages do not agree. The 2026 catalog says swaps. The 2019 release says Treasury yield options, and mentions swap indexes as other indexes in the family. The 1998 note says one-month OTC normalized yield volatility with weights 20/20/40/20, and its chart starts in 1988 while the catalog says history since 1996. A dated methodology-change notice that reconciles the underlying and the start date was **not found**. The weights 20/20/40/20 were not restated on the catalog page.

Bassman, in the May 2024 ICE interview: "The MOVE Index is a real number. It's not an index per se, it's a real number. If the MOVE's at 100, if you divide that by 16, you get roughly six. That is theoretically the option market priced-in volatility for the next 30 days or actually 21 trading days for the bond market. The market expects six basis points a day close to close every day for 21 days." He also says MOVE "is only one month" and "does not give you skew."

So, from the pages that rendered, and only that far:

- Unit: annualized implied yield volatility in basis points (normalized, in the 1998 wording). Not a futures price volatility.
- Tenor: one month. Bassman glosses that as about 21 trading days. The catalog also lists 3-month and 6-month versions.
- Basket: 2-year, 5-year, 10-year, and 30-year, weights 20/20/40/20 in the 1998 note. The 10-year is 40 percent of the basket, not the whole index.
- Underlying of the options: Treasury on the 2019 release, interest-rate swaps on the current catalog. Unresolved here.
- Clock of the daily value: **not found** on an official page. The catalog says intraday and daily, and "near intra-day pricing," and does not give a timestamp.

### Free daily history

A free daily MOVE file from ICE, or from another official source, with no account and no terms click, was **not found**. The catalog's delivery paths are ICE products, and the coverage check is behind a login. This search did not open that login.

FRED searches for a MOVE series returned other ICE BofA indexes (corporate total return, yields, spreads) and did not return a MOVE volatility series. A FRED id for MOVE was **not found**. Yahoo Finance was not used. The brief excludes it.

### Conversion onto our scale

MOVE is not a 10-year futures price IV, and the 10-year leg is not published on its own in any page opened here. There is no honest one-line map from a MOVE print to our series.

Bassman's own daily translation of the **basket** is `MOVE / 16`, in yield basis points per day, close to close, for about 21 sessions. Sixteen is his round number for the square root of the trading-day count (`sqrt(256)`), not `sqrt(252)`.

If that basket daily number is then forced through our 6.3 duration as though the basket were a 10-year futures price, the arithmetic is

```text
daily_yield_bp   = MOVE / 16
price_iv_decimal = (MOVE / 16) * 6.3 * sqrt(252) / 10000
```

At MOVE = 100 that expression is about 0.0625, or 6.25 percent annual price IV. Using `sqrt(252)` instead of 16 gives `MOVE * 6.3 / 10000`, which is 0.063 at MOVE = 100. Both numbers are a duration story about a mixed-maturity yield volatility. They are not a check of our 10-year futures IV. Use MOVE as a same-day stress date for the yield-volatility complex. Do not subtract it from `zn_option_iv`.

## 4. Academic series of Treasury futures option implied volatility

A free, documented, daily file of 10-year futures option implied volatilities, covering a long sample and downloadable without an account, was **not found**. What was found is a thesis that builds indexes and does not post them as a series, two papers that use CME option panels and do not post the panel, and a replication zip that was not opened.

### López, Treasury bond volatility indexes (TBVIX)

Raquel López García, *Construction and Analysis of Fixed-Income Volatility Indices*, doctoral thesis, Universidad de Castilla-La Mancha, October 2013. The PDF is public:

https://ruidera.uclm.es/server/api/core/bitstreams/73d23767-1abc-40c9-81b8-f6dc3adf987c/content

Chapter 3 builds three model-free 30-day indexes, `TBVIX(5y)`, `TBVIX(10y)`, and `TBVIX(30y)`, from American options on 5-year note, 10-year note, and 30-year bond futures at the CBOT. Futures prices are from Bloomberg. Option prices are from CME Group. The raw option sample runs from May 1990 (5-year) or January 1986 (10-year and bond) through February 2012. Closing prices of the open-outcry session are used. American values are handled with the Barone-Adesi and Whaley (1987) approximation. The plotted common sample in Figure 6 and Table 13 is 5 January 1993 through 29 February 2012, 3,130 observations. Table 13 means: `TBVIX(5y)` 4.73, `TBVIX(10y)` 7.01, `TBVIX(30y)` 10.39. Those means are on a percentage price-volatility scale (the figure axis is drawn in percent). The thesis introduction says the author learned of `VXTYN` only after the thesis was finished, and that Cboe introduced it in May 2013.

A machine-readable file of the daily `TBVIX(10y)` series was **not found**. The thesis has the chart and the summary statistics. The published paper is Raquel López, "Do stylized facts of equity-based volatility indices apply to fixed-income volatility indices? Evidence from the US Treasury market," *International Review of Financial Analysis* 42 (2015) 292–303. The ScienceDirect article was not opened. The abstract returned by search matches the thesis design (model-free indexes from 5-, 10-, and 30-year Treasury futures options, sample of more than 20 years). No replication archive for that article was found.

`TBVIX(10y)` would convert like TYVIX if a daily file existed: divide by 100 to get our price-IV decimal, then apply the 6.3 formula. The estimator is model-free on American closes, open outcry, fixed 30-day horizon, through February 2012. It is not our Black-76 settlement series.

### Choi, Mueller, and Vedolin (2017)

Hoyong Choi, Philippe Mueller, and Andrea Vedolin, "Bond Variance Risk Premiums," *Review of Finance* 21(3), 987–1022, 2017. DOI `10.1093/rof/rfw072`. The SSRN abstract (abstract id 1787478) says they use "a large options panel data set on Treasury futures with different tenors" and price a variance swap that is replicated by Treasury futures options. The PDF and any supplement were **not found** as an open file on this search. A posted daily implied-volatility series from that panel was **not found**.

### Bakshi, Crosby, Gao, and Hansen (2023)

Gurdip Bakshi, John Crosby, Xiaohui Gao, and Jorge Wolfgang Hansen, "Treasury Option Returns and Models with Unspanned Risks," *Journal of Financial Economics*, 2023. DOI of the replication deposit: `10.17632/6fmgkf397t.1`. The Mendeley landing text says the deposit "contains all code/data necessary to replicate" the paper and offers one zip, `Code_and_data.zip`, 291 KB, with a README. The zip was not downloaded. A 291 KB archive is not a multi-year strike panel of CME settlements. Whether a daily at-the-money series is inside the README was **not found**, because the archive was not opened.

### Paid exchange and vendor files, not used

CME DataMine is the path CME itself names for CVOL history, and it requires registration and a license (section 2). A separate CME "Interest Rates Option Volatility & Greeks" catalog page was not opened; a search result advertised end-of-day greeks and implied volatility back to January 2020 for a fee. That is not a free academic file, and the fee is not repeated here because the catalog page was not opened. IVolatility's futures-option IV product was likewise only a search result and is not used.

## 5. What can actually cross-check our series

| Series | Same object as our 30-day ATM price IV? | Free daily file without an account? | Overlap with our 2010–2026 settlements |
| --- | --- | --- | --- |
| FRED `VXTYN` / TYVIX | No. 30-day VIX-style futures price vol, percentage. | Yes. CSV URL in section 1. Copyright is Cboe's, reprinted on FRED with permission. | Live from 23 May 2013 through 15 May 2020. Earlier FRED rows are unlabeled. Nothing after 15 May 2020. |
| CME `TYAM` | Nearest. 30-day at-the-money on `OZN` settlements, Brenner-Subrahmanyam, 365-day year. | **Not found.** | Would cover the recent years if licensed. |
| CME `TYVL` | No. Whole-strip price vol on the same settlements. | **Not found.** | Same. |
| CME `TYVY` | No. Annualized yield vol in basis points, CTD DV01. | **Not found.** | Same. |
| MOVE | No. One-month normalized yield vol of a 2s/5s/10s/30s basket. Underlying (Treasury or swap) disagrees across official pages. | **Not found** from ICE or FRED. | Levels would be a stress-date check only. |
| López `TBVIX(10y)` | No. Model-free 30-day price vol from open-outcry closes. | Thesis PDF only. Daily file **not found**. | Ends February 2012. |

The only free daily file that can be lined up against our marks today is FRED `VXTYN`, and only from 23 May 2013 through 15 May 2020, and only as a strip-versus-at-the-money check. The six-day comparison in section 1 is the start of that check. CME `TYAM`, if a license is taken later, is the series that matches our definition most closely. MOVE and `TYVY` are yield volatilities and stay in basis points.

## Gaps

- The timestamp of the FRED `VXTYN` close was not found.
- No Cboe document opened here labels the 2 January 2003–22 May 2013 FRED segment as a back-test or as a live history.
- No Cboe cessation notice for the headline cash index, as distinct from the futures and from `TYVIX1`/`TYVIX2`/`TYVIX3`, was found. The end date used here is FRED's last observation.
- CME's yield conversion was not checked on a published `TYVL`/`TYVY` pair. The sample CSV linked from the wiki did not fetch.
- MOVE's option underlying (Treasury versus swap) and the official start (catalog 1996 versus the 1998 chart from 1988) were not settled by a methodology document.
- X search returned CME's own CVOL commentary and one December 2025 post that still names TYVIX as a live hedge. It did not return a free data file or a desk archive of daily prints. That social lane is thin on purpose: the series live at Cboe, FRED, CME, and ICE, not in a forum thread.
