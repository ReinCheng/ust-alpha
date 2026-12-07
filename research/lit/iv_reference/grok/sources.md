# Sources opened for the public IV reference card

Grok, 2026-12-07. Every URL opened while writing `cards.md`, and what it
actually gave. A search hit that was not opened is listed at the end and is
not used as a fact. No account was created and no terms page was accepted.

One file already in the repo was read and not re-derived:
`research/data_reports/zn_option_iv.md`. Its event table supplies the six
30-day at-the-money price IVs in the card (5.84, 6.26, 6.59, 8.90, 8.67,
11.43). Those are the project's own marks, not a public reference series.

## TYVIX / VXTYN

1. https://fred.stlouisfed.org/series/VXTYN
   Opened. Title "CBOE 10-Year Treasury Note Volatility Futures
   (DISCONTINUED)". Source Chicago Board Options Exchange. Daily, Close.
   Units Index, not seasonally adjusted. Range 2003-01-02 to 2020-05-15.
   Last updated 2020-06-17 9:20 a.m. CDT. Last print on the page, 2020-05-15,
   is 4.71. Notes: "Copyright, 2016, Chicago Board Options Exchange, Inc.
   Reprinted with permission." No methodology, no close timestamp, and no
   label of the pre-2013 rows as a back-test. The word "Futures" in the title
   is FRED's label. The card treats the series as the cash index because the
   level matches a percentage volatility index.

2. https://fred.stlouisfed.org/data/VXTYN.txt
   Opened. FRED's plain-text file for the same series. The dated rows printed
   in the card are from the CSV windows below, which rendered as tables.

3. https://fred.stlouisfed.org/graph/fredgraph.csv?id=VXTYN&cosd=2003-01-01&coed=2003-01-15
   Opened, no login. 2003-01-02 is 9.06. The card's short file URL,
   `https://fred.stlouisfed.org/graph/fredgraph.csv?id=VXTYN`, is this
   endpoint without a date window. The reads were the windows.

4. https://fred.stlouisfed.org/graph/fredgraph.csv?id=VXTYN&cosd=2013-01-02&coed=2013-06-03
   Opened, no login. 2013-05-23, the dissemination day, is 5.39.

5. https://fred.stlouisfed.org/graph/fredgraph.csv?id=VXTYN&cosd=2013-06-17&coed=2013-06-21
   Opened, no login. 2013-06-18 is 6.10, 2013-06-19 is 6.48, 2013-06-20 is
   6.86.

6. https://fred.stlouisfed.org/graph/fredgraph.csv?id=VXTYN&cosd=2020-03-12&coed=2020-03-19
   Opened, no login. 2020-03-13 is 9.55, 2020-03-16 is 10.45, 2020-03-18 is
   15.39.

7. https://www.cboe.com/tradable-products/vix/vix-historical-data/
   Opened. Free daily files linked for VIX, VVIX, VIX9D, OVX, GVZ, VXAPL,
   VXAZN, VXEEM, and VXO. TYVIX and VXTYN are not on that list. A Cboe CSV
   URL for TYVIX was not found.

8. https://www.cboe.com/TYVIX
   Opened. HTTP 404. The old `www.cboe.com/VXTYN` address named in the 2013
   release was not re-fetched.

9. https://ir.cboe.com/news/news-details/2013/CBOE-Begins-Disseminating-New-Volatility-Index-On-CME-Groups-10-Year-U.S.-Treasury-Note-Options-Contract-05-23-2013/default.aspx
   Opened. Cboe investor-relations release, 23 May 2013. Dissemination of the
   CBOE/CBOT 10-year U.S. Treasury Note Volatility Index, ticker `VXTYN`, had
   begun. VIX methodology applied to CME Group 10-year note futures options.
   Antonio Mele and Yoshiki Obayashi of Applied Academics contributed. The
   release points to `www.cboe.com/VXTYN`.

10. https://www.cftc.gov/filings/ptc/ptc041215cfedcm001.pdf
    Opened (pattern search). CFE filing, effective 15 January 2015. Futures
    ticker `VXTY`, cash ticker `VXTYN`. The index uses real-time mid-quotes of
    CBOT options on 10-year note futures (`OZN`) and is designed to reflect
    expected volatility of TY futures over the next 30 calendar days, from
    at-the-money and out-of-the-money options. Time to expiration is a
    fraction of a year, 30/365 in the formula. The index is 100 times a square
    root. The futures special quotation uses CBOT daily settlement prices and
    is not the daily close. Trading hours 7:00 a.m. to 3:15 p.m. Chicago are
    the futures hours, not a cash-close timestamp.

11. https://www.cftc.gov/filings/ptc/ptc052620cfedcm001.pdf
    Opened (pattern search). CFE-2020-013. CFE ceased listing any `VXTY`
    futures on 3 April 2020. Chapter 14 deleted effective 8 June 2020. Cash
    index ticker in that chapter is `TYVIX`. Contract multiplier $1,000 times
    the index (a level of 14 is a $14,000 contract). The extractor split
    sentences; the card uses only the fragments that rendered. This filing
    does not say the cash index stopped on 15 May 2020.

12. https://cdn.cboe.com/resources/indices/srvix-white-paper.pdf
    Opened (pattern search). SRVIX is a basis-point interest-rate volatility,
    "in contrast to the Cboe/CBOT 10-Year US Treasury Note Volatility Index
    ('TYVIX'), which is quoted as a percentage price volatility." VIX and
    TYVIX interpolate across listed expiries to a constant maturity. The
    paper thanks Mele and Obayashi for their work on this index.

13. https://www.antoniomele.org/market-volatility/
    Opened, then pattern-searched. Page dated by its suggested citation as
    June 2025. TYVIX is expected price volatility from options on 10-year
    Treasury note futures, originally `VXTYN`, discontinued in 2020, no
    longer actively disseminated, remaining on FRED. Price volatility here is
    not automatically model-free (numeraire, maturity mismatch, American
    exercise); he points to Mele and Obayashi (2015, chapter 4). That Springer
    page was not opened. He separates `VXTLT` (price vol from options on
    Treasury ETFs, in particular TLT) from `VIXTLT` (`100 * V / D`, D an
    estimated modified duration of the ETF). His page still describes
    `VIXTLT` as maintained in real time. The July 2026 cessation notice is
    later.

14. https://cdn.cboe.com/resources/index_values/2018/Termination-of-Index-Values-as-of-1-5-18.pdf
    Opened (pattern search). Notice dated 3 January 2018. After the close of
    business on Friday, 5 January 2018, listed index values cease
    dissemination over CSMI (MDI). The list includes `TYVIX1`, `TYVIX2`, and
    `TYVIX3`. That is the term-structure indexes, not the headline 30-day
    index. Extracted lines were split; the card does not repair them into a
    longer quote.

15. https://www.cboe.com/us/indices/dashboard/vxtlt/
    Opened. The page did not render a methodology or a history file. Not used
    as a substitute series.

16. https://cdn.cboe.com/resources/release_notes/2026/Consultation-Results-Regarding-the-Cessation-of-the-Cboe-20-Year-Treasury-Bond-ETF-Volatility-Basis-Point-Index-VIXTLT-.pdf
    Opened (pattern search). Cboe Global Indices notice C2026070102, 1 July
    2026. Calculation of `VIXTLT` ceases prior to the open on Friday, 31 July
    2026. This is the ETF basis-point index, not `OZN` futures volatility.

## CME CVOL

17. https://www.cmegroup.com/market-data/cme-group-benchmark-administration/files/cvol-methodology.pdf
    Opened (several pattern searches). Version table through 1.7.1, tenor
    selection change dated 18 March 2026. Interest-rate table: `OZT` price
    `TUVL` / yield `TUVY` (tenor group 3), `OZF` `FVVL` / `FVVY` (group 4),
    `OZN` `TYVL` / `TYVY` (group 4), `OZB` `USVL` / `USVY` (group 4), with
    the ATM, up, down, skew, and convexity symbols named in the card. Curve
    aggregates `TPVL` and `TVL`, dollar-vega open-interest weights. Ultra
    10-year and Ultra bond tickers were not in that table. Price formula is
    100 times the square root of a sum that divides by the futures price
    squared, with T a fraction of a 365-day year. Inputs are final
    pre-clearing settlements, a CME Clearing SOFR discount factor, and, for
    the yield variant, the CTD DV01. Tenor selection 4 and the variance blend
    to 30 days are as written in the card. ATM indicator is the
    Brenner-Subrahmanyam form. Yield section: annualized basis-point
    volatility via `sigma_bp^2 = (F_T^2 / DV01_T^2) * sigma_T^2`, applied
    before the two-tenor blend. Glossary: BP is 0.01 percent. The PDF does
    not say whether `sigma_T` is the decimal or the published percentage
    index, and it does not mention the conversion factor. Section 9.1:
    settlement prices by 7:00 p.m. ET, indexes by 9:00 p.m. ET the same day,
    CME Globex U.S. holiday calendar; a missing SOFR rate or DV01 uses the
    previous day. Historical values for the last two years are subject to a
    license agreement. No free file.

18. https://www.cmegroup.com/market-data/cme-group-benchmark-administration/cme-group-volatility-indexes-faq.html
    Opened, then pattern-searched. 30-day forward implied volatility from
    options on the underlying future. End-of-day benchmark uses settlement
    prices, once after the regular close. Live index every 15 seconds, with a
    different far-wing rule. FAQ calls the estimator simple or Gaussian
    variance; the printed formula in source 17 is what the card uses for the
    unit. Treasury aggregate described as 2-year, 5-year, 10-year, and
    30-year. Latest values on the visualizer are view-only, not for
    commercial purposes. Registered users download end-of-day history through
    CME DataMine at `https://datamine.cmegroup.com/#/datasets/volindx`. That
    DataMine page was not opened.

19. https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457326006/CVOL+End+of+Day+Index
    Opened (pattern search). `TYVL` as 10-year T-note futures price
    volatility, `TYVY` as the yield volatility, `USVL` / `USVY` as the
    30-year. "Up to nine years of history are available to license." The FAQ
    on the same wiki says "2 years to start from the 11/2/2020 launch date."
    Both are a license. Schema columns: Date, FutPrice, Var30, UpVar30,
    DnVar30, Skew1_30, Skew2_30, Atm30, Conv30, SourceDate. The numeric
    example beside the schema is the FX file's example and is not used as a
    Treasury print. The page links the one-day `TVL` sample in source 21.

20. https://www.prnewswire.com/news-releases/cme-group-announces-launch-of-new-implied-volatility-indexes-301174941.html
    Opened (pattern search). CME release, 17 November 2020. Daily publication
    had begun, including the "10-Year Treasury CVOL Index (price and yield
    volatility indexes)," with two years of historical data. No first
    historical date. Calculations at the end of the trading session, via
    QuikStrike and CME DataMine.

21. https://www.cmegroup.com/clearing/files/volindx-tvl-interest-rates-20210526.csv
    Fetch failed: "error sending request for url". Not retried. The file is a
    one-day sample of the Treasury yield aggregate `TVL`, not `TYVL`. No
    level from it is used.

## MOVE

22. https://developer.ice.com/fixed-income-data-services/catalog/ice-data-indices-move-index
    Opened. "The ICE BofA U.S. Bond Market Option Volatility Estimate Index
    (MOVE) ... measures U.S. bond market yield volatility by tracking a
    basket of over the counter options on U.S. interest rate swaps." Also
    3-month and 6-month versions. History "Since 1996." Intraday and daily.
    Delivery is ICE Connect, Consolidated History, Consolidated Feed, Data
    API, and Data Files. "Log in to check our coverage." No weights, no
    at-the-money statement, no close time, no free file. The login was not
    opened.

23. https://ir.theice.com/press/news-details/2019/Intercontinental-Exchange-Announces-Agreement-to-Acquire-the-Merrill-Lynch-Option-Volatility-Estimate-MOVE-Index-from-Bank-of-America-Merrill-Lynch/default.aspx
    Opened. ICE release, 5 August 2019. MOVE "tracks the movement in U.S.
    Treasury yield volatility implied by current prices of one-month
    over-the-counter options on 2-year, 5-year, 10-year and 30-year
    Treasuries," plus other expiry variants and "other indices that similarly
    measure volatility in the U.S. interest rate swap market." Bassman is
    quoted calling MOVE "the VIX for Bonds." This wording (Treasury options)
    does not match the 2026 catalog (swaps). No change notice was found.

24. https://www.convexitymaven.com/images/move_index_desc_copy.pdf
    Opened. Copy, on Harley Bassman's Convexity Maven site, of the Merrill
    Lynch note dated 12 October 1998, Gerald Lucas and Timothy Quek. "MOVE is
    based on one-month OTC implied yield volatility (normalized), weighted in
    the following manner: 20% 2-Yr, 20% 5-Yr, 40% 10-Yr and 20% 30-Yr." Chart
    axis "Weighted Average Normalized Yield Vol (bp)," drawn from April 1988.
    The 10-year is overweight because it is the benchmark maturity for OTC
    options. The note does not say whether the options are on Treasuries or
    on swaps. A separate chart on the same note is "10-Yr CBT Futures:
    Implied Normalized Price Volatility," which is not MOVE. The catalog's
    "since 1996" and this chart's 1988 start were not reconciled.

25. https://www.ice.com/insights/fixed-income-data/harley-bassman-a-bond-market-veteran-sees-opportunity-amid-the-higher-rates-backdrop
    Opened. ICE, May 2024. The page first showed an unsupported-browser
    warning; the transcript then rendered. "If the MOVE's at 100, if you
    divide that by 16, you get roughly six. That is theoretically the option
    market priced-in volatility for the next 30 days or actually 21 trading
    days... six basis points a day close to close." MOVE "is only one month"
    and "does not give you skew." Sixteen is his round square root, not
    `sqrt(252)`.

## Academic

26. https://ruidera.uclm.es/server/api/core/bitstreams/73d23767-1abc-40c9-81b8-f6dc3adf987c/content
    Opened, then pattern-searched. Raquel López García, *Construction and
    Analysis of Fixed-Income Volatility Indices*, doctoral thesis, Universidad
    de Castilla-La Mancha, October 2013. Chapter 3 builds `TBVIX(5y)`,
    `TBVIX(10y)`, and `TBVIX(30y)`, model-free, 30-day, American options via
    Barone-Adesi and Whaley (1987). Futures from Bloomberg, options from CME
    Group. Raw sample May 1990 (5-year) or January 1986 (10-year and bond)
    through February 2012. Closing prices of the open-outcry session. Common
    plotted sample, Figure 6 and Table 13: 5 January 1993 to 29 February
    2012, 3,130 observations. Means 4.73, 7.01, and 10.39. She learned of
    `VXTYN` after finishing; Cboe introduced it in May 2013. No
    machine-readable daily file is in the PDF.

## X

Keyword search, Latest, limit 5, on 2026-12-07:
`("TYVIX" OR "TYVL" OR "CVOL") (Treasury OR "10-year" OR "10 year") (volatility OR implied)`.
The four status pages below were opened. None is a daily file.

27. https://x.com/Interest_Rates/status/2028904748963779049
    Opened. CME Group Interest Rates, 3 March 2026. "Treasury volatility hits
    six month high; convexity highest since April 2025. #CVOL". Commentary,
    not a history.

28. https://x.com/Options/status/1984261234858905915
    Opened. The Options Insider, 31 October 2025, podcast promo. "Treasury
    vol is anemic, but ags vol is pinning the needle this week," in a
    discussion of CME CVOL. Not a print.

29. https://x.com/MD3M4R1S/status/1995339218021744920
    Opened. Michael DeMaris, 1 December 2025, a reply in his own thread.
    Lists "Long volatility: VIX calls, TYVIX, or direct JGB volatility
    products" as a live hedge. Grade E. FRED's last `VXTYN` print is 15 May
    2020, and no opened Cboe page says the cash index was still disseminating
    in December 2025.

30. https://x.com/CMEGroup/status/2049497946278781231
    Opened. CME Group, 29 April 2026. The post body is an OpenMarkets article
    on cross-asset volatility. It says the CVOL index measures expectations
    for 30-day forward implied volatility and that a full-curve Treasury
    measure had reached levels last seen at Liberation Day in 2025. No daily
    file, and no level from this post is used in the card.

## Searched, not opened

These appeared in search results or were named by an opened page. They were
not fetched. No figure in the card comes from them.

- ScienceDirect page for Raquel López, *International Review of Financial
  Analysis* 42 (2015) 292–303. The search abstract matches the thesis design.
  No replication archive turned up in search.
- SSRN abstract id 1787478, Choi, Mueller, and Vedolin, "Bond Variance Risk
  Premiums." Search text only. DOI of the journal article is
  `10.1093/rof/rfw072`. The PDF and any supplement were not found as an open
  file.
- https://doi.org/10.17632/6fmgkf397t.1
  Mendeley landing text came back inside a search result, not from an opened
  page. One zip, `Code_and_data.zip`, 291 KB, described as the replication
  code and data for Bakshi, Crosby, Gao, and Hansen (Journal of Financial
  Economics, 2023). The zip was not downloaded. A 291 KB archive is not a
  multi-year CME strike panel. Whether a daily at-the-money series is inside
  was not found.
- https://datamine.cmegroup.com/#/datasets/volindx
  Named on the CVOL FAQ. The page itself was not opened. It is a registered
  download.
- CME DataMine catalog entry for interest-rate option volatility and greeks
  (a search result pointed at a `datamine.new.cmegroup.com` dataset id). The
  catalog page was not opened. A fee advertised in the snippet is not
  repeated.
- https://www.ivolatility.com/landing/historical-options-data/us-futures-futures-options/
  Search result only. Not used.
- https://portaracqg.com/indicies/day/tyvix
  Search result only. Not used. Not a Cboe file.
- https://www.antoniomele.org/wp-content/uploads/government-volatility-futures.pdf
  Search result only. The HTML page in source 13 was the Mele page that was
  read.
- FRED search for a MOVE series returned other ICE BofA indexes and no MOVE
  volatility series. No FRED id was opened. The FRED copyright-help page was
  not opened; the card's copyright line is the one on the `VXTYN` series page.
- Yahoo Finance, Schwab, and vendor chart sites were not opened. The brief
  excludes Yahoo.
- A fifth post from the X search, if the limit of five returned one beyond
  the four above, was not retained and is not used.
