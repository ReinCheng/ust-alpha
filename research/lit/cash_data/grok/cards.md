# Cash Treasury, repo, and basis data: what exists and what it costs

Read on 2026-12-07. No account was created, no terms gate was accepted, and no trial or purchase was started. Every number below comes from a page, PDF, or public API response that rendered. A search snippet that was not followed by a successful open is not a fact. Where a page was only a title, a JavaScript shell, a 404, or a failed fetch, the card says **not found**.

This note is a data map for cash Treasury prices, repo, futures basis inputs, SOFR swap rates, auctions, and mortgage convexity proxies. It is not a signal study and it does not pick a book.

## How to read the prices

- **List price** is a dollar figure printed on a page that rendered.
- **Free** means the page offers a download or an API without a printed fee. A terms-of-use link can still apply. None was accepted.
- **Quote** means the seller describes the product and points at a sales contact, a licence, or a signup, and prints no dollar amount.
- **Not found** means no rendered page stated the fact.
- **Confidence** in the closing table: High means a clean official page or API field list was read. Medium means the fact is on a rendered page but the study cost still needs a quote, or two official sentences disagree. Low means the history start, the grain, or the price did not render.

## 1. Cash Treasury quotes and trades

### CME DataMine, BrokerTec on-the-run notes and bonds

Opened: the CME client-systems wiki page [BrokerTec U.S. Treasuries](https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457421032/BrokerTec+US+Treasuries). The page says it was updated Oct 20. The year is not printed. It describes files sold from CME DataMine.

What it contains. Tick files for the on-the-run 2-year, 3-year, 5-year, 7-year, 10-year, 20-year, and 30-year notes and bonds. The intro says "six different maturities" and then names those seven. Three products:

| Dataset | What the wiki says it is | Grain and clock | History on the date table |
|---|---|---|---|
| Top of book | Best bid and offer, sizes, yields, last trade, cumulative volume. CSV. | Every update. Millisecond timestamps. The file header example is labeled EST. | 2y, 3y, 5y, 7y, 10y, 30y from **2014-12-01**. 20y from **2020-05-21**. |
| Depth of book | Same fields plus five bid levels and five ask levels, VWAP, and volume-weighted average yield. | Every update. Millisecond. EST label. | Same dates as top of book. |
| Full order book | Two files per tenor per day: orders and trades. Before 2021-02-01 a third workup file existed. Orders carry CUSIP, add/delete/alter, and a price in 256ths. | Microsecond timestamps. EST label. | 2y, 5y, 10y, 30y from **2000-06-29**. 3y from **2003-05-07**. 7y from **2009-03-02**. 20y from **2020-05-21**. |

The same page's FAQ disagrees with the table: it says depth and top of book "are available from July 2014." The table's first day is 2014-12-01. Both sentences are on the rendered page. Use the table's date unless CME confirms the July start.

Other facts on that page:

- Full order book is an extract from the BrokerTec platform. Top and depth are an output of the market-data feed.
- On 2021-02-01 the US platform moved to CME Globex. Workup details stopped. Some order and trade fields changed.
- Daily files: top and depth around 6 p.m. EST, full order book around 10 p.m. EST. A daily subscription does not include the back history. Bought files stay available for 30 days.
- Average daily zip size printed on the page: top of book 2 to 5 MB per tenor, depth 2 to 5 MB per tenor, full order book 2 to 10 MB per tenor.
- Sample CSVs are linked for 2018-01-08 (2-year) and 2021-05-04 (5-year).

Price. **Not found.** The wiki does not print a dollar amount. Three DataMine catalog URLs were opened (`category=CA01` and two dataset hashes). Each returned no body, so dollar amounts that appear only in a search index for those URLs are not used. A study total is a **quote** from the DataMine catalog after an account, which was not created.

What this file is not. The rendered schema is the seven on-the-run coupon tenors. Bills, when-issued, and off-the-run CUSIPs are not columns in that schema. A separate live market-data description (not the historical-file wiki) was not opened far enough to price a when-issued feed. The BrokerTec fact-card PDF did not download.

A different product, [BrokerTec U.S. Treasury Benchmarks](https://www.cmegroup.com/market-data/cme-group-benchmark-administration/brokertec-us-treasury-benchmarks.html), is a fixing, not the tick file. Volume-weighted price and yield for the same seven on-the-run tenors, four times a day (11:00, 15:00, 16:00, and 17:00 EST), from trades and executable orders in a 15-minute window on the BrokerTec US1 central limit order book. The 15:00 EST fixing is described as updated on that website. Bloomberg page NEXD is named. Refinitiv codes are "Coming Soon." Licensing is "contact CME Data Sales." No dollar amount and no history start rendered.

### Databento

Opened: [interest-rate futures](https://databento.com/futures/interest-rate) and [venues and datasets](https://databento.com/docs/venues-and-datasets).

Databento does not list a BrokerTec dataset, a cash Treasury dataset, or a Fenics UST dataset. The venue list that rendered is equities, equity options, and futures (CME Globex `GLBX.MDP3`, ICE, Eurex, and others). The interest-rate page's "U.S. Treasuries" block is futures: ZT, ZF, ZN, ZB, plus links to TN, 10Y yield futures, and micro bond futures. It says CME Globex history is "Since 2010." That is futures, not cash.

The same page says Databento is planning to cover "major cash treasury markets like BrokerTec, Nasdaq, and Fenics UST" and corporate bonds through FINRA TRACE. Planned is not available. Cash Treasury price on Databento: **not found**, because the dataset is not listed.

### Tradeweb, Bloomberg, LSEG, ICE Data Services

| Vendor | What rendered | Price | History and grain |
|---|---|---|---|
| Tradeweb | `https://www.tradeweb.com/our-markets/market-data/` returned **404**. | **not found** | **not found** |
| Bloomberg evaluated or tick | No Bloomberg price page was opened. | **not found** | **not found** |
| LSEG / Refinitiv | [Fixed income data catalogue](https://www.lseg.com/en/data-catalogue/fixed-income) rendered (the more specific pricing URL redirected here). It describes evaluated prices, DataScope Select, Tick History, and Datastream. The FAQ says Datastream has up to 120 years across a much wider security set. It does not name a US Treasury tick start date or a dollar price. | **quote** | Treasury-specific start **not found** |
| ICE Data Services evaluated bond prices | Not opened. ICE Swap Rate, a different product, is in the swap section. | **not found** | **not found** |

### FINRA TRACE for Treasuries

Reporting to TRACE and public release are different dates. All of these are on pages that rendered.

| Layer | What it contains | Start | Grain | Price |
|---|---|---|---|---|
| Regulatory reports | FINRA members report Treasury transactions. Not a public file. | Collection from **2017-07-10**, stated on the [28 March 2024 news release](https://www.finra.org/media-center/newsreleases/2024/finra-enhances-post-trade-transparency-us-treasury-securities-market). | Transaction, not public. | Not a data product. |
| Weekly aggregates | Volume in billions of USD by bills, FRNs, nominal coupons, and TIPS; ATS-and-interdealer vs dealer-to-customer; for coupons and TIPS, remaining maturity and on-the-run vs off-the-run. When-issued trades through auction day are excluded. | Public from **2020-03-10** (first week 2020-02-29 through 2020-03-07). On 2021-05-04 FINRA added weeks back to **January 2019**. Weekly format stopped in February 2023; the last weekly report was 2023-01-04 for the week ending 2022-12-30. History files remain. | One row-group per week. Not a trade and not a price, until the later daily file. | **Free.** The [pricing page](https://www.finra.org/filing-reporting/trace/pricing) lists market aggregate statistics at no charge. |
| Daily and monthly aggregates | From 2023-01-03, weekly reports were replaced by daily reports (by 8:00 p.m. ET) and monthly reports. They add trade counts and, for on-the-run nominal coupons, pricing information. The [about page](https://www.finra.org/filing-reporting/trace/data/trace-treasury-aggregates/about) still describes the weekly clock in places. The January 2023 notice is the schedule change. | Daily from **2023-01-03**. | Day and month. Price fields only for on-the-run nominal coupons, and only as described in sample templates that were linked and not opened. | **Free** for the aggregates. |
| End-of-day transactions | Individual trades in **on-the-run nominal coupons** only. Price, size, counterparty type (dealer, customer, affiliate, ATS), an ATS flag, and modifiers. No counterparty identifier. Size is capped in this file. | Dissemination from **2024-03-25**. The [about-treasuries page](https://www.finra.org/finra-data/fixed-income/about-treasuries) says up to 10 years of end-of-day activity "starting March 25, 2024" for securities that traded in the past 10 years. That sentence does not mean a pre-2024 trade tape is in the free grid. | Trade. Next morning for the public grid. Same day for paying professionals. | Public website: **free** for a non-professional's personal, non-commercial use. Professionals: **$750 per month**, or **$250 per month** for a qualifying tax-exempt organization ([Regulatory Notice 24-06](https://www.finra.org/rules-guidance/notices/24-06)). |
| Historic TRACE, Treasuries | The same on-the-run nominal-coupon trades, with **uncapped** sizes, on a six-month delay. The historic set includes both buy-side and sell-side dealer reports. The end-of-day file includes only the sell side of a dealer-dealer trade. | Product from **2024-04-01**. The first file covers **2019-01-01 through 2023-09-30**. Later quarters follow. The historic-data page says Treasury history is released 6 months after the trade, quarterly, pipe-delimited, CUSIP and non-CUSIP versions. | Trade. | **$2,000 per calendar year**, or **$500** for a qualifying tax-exempt organization. One-time set-up **$2,000**, or **$1,000** tax-exempt. The set-up is once per firm across historic TRACE sets, not once per asset class. |
| Academic TRACE | The academic product on the historic-data page is **corporate bonds**, with a masked dealer identifier, 36 months delayed. It does not describe a Treasury academic file. | Corporate only, on that page. | Trade. | Academic corporate: **$500** set-up and **$500** per later calendar year. Redistribution not allowed. |

Size caps in the end-of-day Treasury file, from Notice 24-06, by original maturity: 2-year, 3-year, and 5-year **$250 million**; 7-year and 10-year **$150 million**; 20-year and 30-year **$50 million**. Above the cap the end-of-day file hides the true size. The historic file does not.

On-the-run here means the newest fixed-coupon note or bond of that maturity, from the TRACE close on auction day until the TRACE close on the next auction of that maturity. Bills, STRIPS, TIPS, floating-rate notes, and off-the-run notes are outside this transaction file.

Depository institutions began reporting Treasuries, agency debt, and agency MBS to TRACE on **2022-09-21** (same news release). That is a reporting change, not a new public tape.

A WRDS catalog page for TRACE Treasuries was **not opened**. Whether WRDS resells the historic Treasury file is **not found**.

### FedInvest end-of-day prices, and the free yield curve

[FedInvest historical prices](https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate) rendered as a one-date form: enter a date, view prices. It does not state a first date, a bulk file, a column list, or a fee. Access looks free and needs no account on that page. History start, grain beyond "the date you type," and the column names are **not found** on the page that rendered. A POST of the form was not sent.

[H.15 Selected Interest Rates](https://www.federalreserve.gov/releases/h15/) for **2026-12-04** is a yield release, not a security price. It prints the effective federal funds rate, commercial paper, prime, discount-window primary credit, secondary-market bill rates, nominal constant-maturity yields from 1 month to 30 years, and TIPS constant-maturity yields from 5 years to 30 years. The constant-maturity series are Treasury interpolations of closing bid yields from New York Fed composites. Posted at 4:15 p.m. on business days. No dollar price and no CUSIP. No swap row on this release. XML remains on the Board site. The Data Download Program's preformatted packages are scheduled to retire on **2027-03-31**, and the DDP pages on **2027-07-01**, with FRED named as the replacement path.

## 2. Repo

### SOFR, BGCR, and TGCR

These are overnight **rates in percent**, plus volumes and percentiles on the New York Fed pages. They are not a CUSIP specials tape.

| Series | What the opened page says | First date on a rendered FRED range | Price |
|---|---|---|---|
| SOFR | Volume-weighted median of overnight Treasury repo: tri-party, GCF, and FICC DVP after a trim. Published about 8:00 a.m. ET. [SOFR page](https://www.newyorkfed.org/markets/reference-rates/sofr). | FRED `SOFR`: **2018-04-03** through 2026-12-03. Latest reading on that file: 3.93 percent on 2026-12-03. | **Free** on the New York Fed site and on FRED. |
| TGCR | Overnight specific-counterparty tri-party general collateral, Treasury collateral, Fed as counterparty excluded. [TGCR page](https://www.newyorkfed.org/markets/reference-rates/tgcr). | FRED `TGCRRATE`: **2018-04-02** through 2026-12-03. Latest: 3.91 percent on 2026-12-03. | **Free.** |
| BGCR | Described on the [additional-information page](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates) (last updated 2026-10-05) as TGCR plus GCF. | **Not found.** `BGCR` and `BGCRRATE` on FRED returned an error page. | The methodology is public. A downloaded start date was **not found**. |

Two official sentences disagree and are both printed:

- The New York Fed TGCR page says the rate uses tri-party data from BNY **and** the OFR. The additional-information page says the same, and says that before 2022-01-24 some of the data came from DTCC Solutions under a commercial agreement.
- The FRED `TGCRRATE` note says the rate uses tri-party data from BNY **only**.

The CME SOFR third-party FAQ, which is a different product, says the official SOFR fixing starts **2018-04-02**, one day before the first FRED `SOFR` date. It also points at a New York Fed GC mean before 2014-08-22 and an indicative SOFR from 2014-08-22 to 2018-03-29. Those two earlier pages were not opened. The FAQ itself is the source for those date labels.

SOFR's specials trim, on the additional-information page: each day, 20 percent of the lowest-rate DVP volume is removed before SOFR is computed. That is a filter inside the reference rate. It is not a published CUSIP specials series.

### DTCC GCF Repo Index and Treasury Kinetics

The GCF index URL redirected to a chart page whose body did not render past the title [DTCC GCF Repo Index](https://www.dtcc.com/market-index-data/charts/dtcc-gcf-repo-index). Collateral list, history start, and a downloadable file were **not found** on that render. Price **not found**.

[DTCC Treasury Kinetics](https://www.dtcc.com/products-and-services/data-services/market-aggregates-and-analytics/treasury-kinetics) is a daily summary of aggregated, anonymized FICC DVP repo: trade counts, volumes, dollar amounts, and rates. History "dating back to 2011." It does not say the file is by CUSIP. Price is a contact link: **quote**.

### OFR Short-term Funding Monitor

The public [U.S. Repo Markets Data Release](https://www.financialresearch.gov/short-term-funding-monitor/datasets/repo/) is daily rates and volumes for **centrally cleared** repo (DVP and GCF) and **tri-party** repo, by tenor and by collateral class. A "Download Data Set" control is on the page. No fee is printed.

From the [documentation](https://www.financialresearch.gov/short-term-funding-monitor/documentation/) and the [DVP methodology PDF](https://www.financialresearch.gov/data/files/2025-08-Methodology-DVP.pdf) (April 2021, updated August 2025):

- Preliminary series began daily publication on **2020-09-09**. Centrally cleared data lag one business day. Tri-party lags two business days. Published around 3:00 p.m. on weekdays. Not published on market holidays or government holidays.
- The first final vintage was released **2021-06-30**. Final series are quarterly and are not revised again. Preliminary series can be revised in the final.
- DVP amounts net interdealer-broker matched books. Rates are principal-weighted **means**, not the New York Fed's medians. The OFR page says these rates are not comparable one-for-one with SOFR, BGCR, or TGCR, and are not IOSCO reference rates.
- Tenors: overnight/open, 2 to 7 calendar days, 8 to 30 calendar days, and greater than 30 days. The August 2025 edition replaced a single "under 30 days" bucket with the two shorter buckets.
- Collateral in the public series is an asset class (Treasury, or agency and GSE), not a CUSIP. The source data have CUSIPs. Days that would identify a firm are left blank.
- The PDF does not print the first trade date inside the file. "Publication began 2020-09-09" is not the same as "the file starts on 2020-09-09." The file's first date is **not found**.

[Non-centrally cleared bilateral repo](https://www.financialresearch.gov/data/collections/non-centrally-cleared-bilateral-repo-data/) is a regulatory collection, not a public download. Category 1 reporters (brokers and dealers at or above $10 billion of NCCBR outstanding) began daily reporting no later than **2024-12-03**, 11:00 a.m. ET. Category 2 began no later than **2025-07-01**. The page does not offer a public rate or a public CUSIP file. A 2022 pilot of nine dealers is described. Its microdata are not linked as a download.

### Security-level specials

No public CUSIP-level repo specials file was found on a page that rendered.

- OFR's public series stop at collateral class.
- SOFR drops a slice of low-rate DVP trades and does not publish which CUSIPs were special.
- Treasury Kinetics is aggregated and anonymized, and its price is a quote.
- A vendor specials tape (BrokerTec repo, Tradeweb, Bloomberg) did not render a price or a start date.

Price for security-level specials: **not found**. Treat it as a quote until a catalog page renders.

## 3. Futures basis inputs

### Deliverable baskets and conversion factors

[Treasury Conversion Factors](https://www.cmegroup.com/trading/interest-rates/treasury-conversion-factors.html), updated **2026-11-25**, offers a free XLSX: [TCF.xlsx](https://www.cmegroup.com/trading/interest-rates/files/TCF.xlsx?lastUpdated-2026-11-25). The page says the tables were updated for three new notes: 4-5/8s of November 2028 (2-year), November 2031 (5-year), and November 2033 (7-year). The spreadsheet itself was not opened, so the column layout and whether expired contracts remain in the file are **not found**. Price of the XLSX: **free**. No account wall was on the HTML page.

The page links a conversion calculator and look-up tables. Those links were not opened. A statement that CME keeps a free CUSIP-level basket file for every expired futures contract was **not found**.

### CTD and implied repo

No free historical CTD series and no free historical implied-repo series rendered.

CME's Treasury Analytics / QuikStrike tool is named on other CME pages that were not opened. Its history, its grain, and its price are **not found**. A clearing delivery URL, `https://www.cmegroup.com/clearing/operations-and-deliveries/treasury-delivery.html`, returned **404**.

Implied repo can be computed from a cash price, a futures price, the conversion factor, and the delivery calendar. This note does not supply that formula from a page that was opened in full. The inputs that did render are the current conversion-factor file (free, current list) and the cash and futures prices, which are separate purchases.

### Delivery and notice data

A current public delivery-notice history was **not found**. The delivery URL above is a 404. Price **not found**.

## 4. Swap rates

H.15 does not publish a SOFR swap curve. On the 2026-12-04 release there is no swap row. FRED [`DSWP10`](https://fred.stlouisfed.org/series/DSWP10), the 10-year swap rate, is discontinued. Last printed observation **2016-10-28** at 1.71 percent. The Board discontinued the series as of **2016-10-31**. The note says it was an ISDA mid-market par swap, fixed versus **three-month LIBOR**, collected at 11:00 a.m. Eastern by Garban and published as ISDAFIX. The first date of `DSWP10` is **not found** on that page. Sibling codes `DSWP1`, `DSWP2`, `DSWP3`, `DSWP4`, `DSWP5`, `DSWP7`, and `DSWP30` are listed as discontinued. Their start dates were not opened.

| Source | What rendered | History | Grain | Price |
|---|---|---|---|---|
| H.15 / FRED LIBOR swaps | Par swap vs 3-month LIBOR. Not SOFR. | Discontinued 2016-10-31. Last point 2016-10-28. Start **not found**. | Daily. | **Free** archive on FRED. |
| [ICE Swap Rate](https://www.ice.com/iba/ice-swap-rate) | Mid-price of the fixed leg, and a swap-spread version. USD SOFR is one of the runs, labeled USD SOFR 1100. Standard market sizes are printed for 1y through 10y, 15y, 20y, and 30y. 12y and 25y are dashes for USD SOFR. USD SOFR is expected to be calculated from dealer-to-client venue prices (waterfall level 2) or interpolation (level 3), not yet from executable venue prices (level 1). | Start date **not found**. Time zone of "1100" **not found** on the rendered page. | One fixing per run per business day. | **Quote.** Licence from IBA. Contact `IBA-Licensing@ice.com`. No dollar amount. |
| [CME Term SOFR API](https://www.cmegroup.com/market-data/market-data-api/cme-term-sofr-api.html) | Forward-looking term rate from SOFR futures. Tenors **1, 3, 6, and 12 months**. Not a 2s10s par swap curve. | "Complete history dating back to 2021." The month and day were not printed. New rates about 5:00 a.m. CST. | Daily. | **$25 per month.** |
| CME SOFR third-party zero curve | [FAQ](https://www.cmegroup.com/market-data/faq-sofr-third-party-data.html). A bootstrapped zero curve used for CME interest-rate swap margin. 24 offsets from 1 day to 10,958 days. CSV. Rate is continuous, ACT/365.25. | **2008-06-19 through 2018-05-04.** After 2018-05-04, email `CMEDataSales@cmegroup.com`. | Daily curve. | Dollar price **not found**. The construction uses the SOFR fixing **and** USD LIBOR and the fed-funds OIS curve. It is not a transaction SOFR swap curve. |
| Chatham | [U.S. market rates](https://cf.com/rates/us) rendered with empty rate cells and the labels 2026-12-05, 2026-11-06, and 2025-12-06. History is behind "Chatham ONYX Pro," described as a free signup. | **Not found** without the signup. The signup was not created. | The public page did not show a number. | Dollar price **not found**. |

No rendered page gave a free, CUSIP-free, daily SOFR par swap curve from 2018 or 2021 through 2026 with a stated history start and a stated 2-year to 30-year tenor set. ICE has the benchmark and no public price. CME Term SOFR is the futures-implied term rate at $25 per month, four tenors, back to 2021.

## 5. Auctions and when-issued

### Treasury auction results

Two free official doors, with different start sentences.

[TreasuryDirect auction query](https://www.treasurydirect.gov/auctions/auction-query/): announcement and results. TIPS from the first TIPS auctions in **1997**. Other security types from **1998-07-27**. More fields were added in April 2008 and October 2026. Download as CSV, JSON, TSV, or XML. No fee printed.

[Fiscal Data, Treasury Securities Auctions](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/treasury-securities-auctions-data): the page banner says **1979-11-15 through 2026-12-15**, last updated 2026-12-03, two tables, free API base `https://api.fiscaldata.treasury.gov/services/api/fiscal_service/`. One call to `v1/accounting/od/auctions_query`, sorted by auction date descending, returned `total-count` **11,154** and a newest `auction_date` of **2026-10-22** whose `high_yield` and `bid_to_cover_ratio` were null. A second call filtered to `high_yield` greater than zero returned a completed reopening: auction **2026-10-08**, CUSIP 912810UW6, 29-year 10-month bond, `high_yield` 5.618, `high_price` 92.889131 per 100, `bid_to_cover_ratio` 2.54, `offering_amt` 22,000,000,000, plus primary, direct, and indirect bidder amounts. The banner's December 2026 end date was not the newest row of this endpoint. Result fields can be null on a row that is already in the file. There is no when-issued yield in the field labels returned with those calls. Labels that did render include `high_yield`, `high_price`, `bid_to_cover_ratio`, `price_per100`, bidder splits, `closing_time_comp` (the example was "01:00 PM"), and the XML result filename.

### When-issued prices

A free when-issued price history was **not found**.

- The auction API labels above have the auction stop, not the when-issued quote before the stop.
- The BrokerTec DataMine files that rendered are the on-the-run coupon tenors, not a when-issued file.
- Tradeweb's market-data URL 404'd. Bloomberg and ICE evaluated pages were not opened.

When-issued history is a **quote** until a vendor page renders a start date and a price.

## 6. Mortgage duration and convexity-hedging flow

No public **daily** agency-MBS duration, convexity, or convexity-hedging flow file rendered.

What did render, and what it is not:

| Series | What it is | History | Grain | Price | Why it is not the hedge-flow file |
|---|---|---|---|---|---|
| [Freddie Mac PMMS](https://www.freddiemac.com/pmms) | Primary mortgage rate from loan applications. 30-year fixed 7.21 percent and 15-year 6.50 percent as of 2026-12-03. Weekly XLSX "since 1971." | Weekly back to 1971, as the page states. | Weekly. Thursday noon ET. The survey week is Thursday through Wednesday. | **Free** XLSX. | A borrower rate, not an MBS duration and not a hedge flow. ARMs and points stopped in November 2022. |
| [SOMA holdings](https://www.newyorkfed.org/markets/soma-holdings) | The System Open Market Account. "Historical data for the SOMA's domestic securities holdings are available for download." | Start **not found** on the rendered page. The export table did not render. | Not stated beyond a historical download. | **Free** if the export works. The file was not downloaded. | A holdings stock. The page does not say it contains duration or convexity. |

LSEG's catalogue describes evaluated bond prices and would be the usual home of an index duration. No dollar price and no MBS-duration field list rendered. That path is a **quote**.

## Closing table

| Dataset | Best source that rendered | Start | Grain | Price | Confidence |
|---|---|---|---|---|---|
| BrokerTec on-the-run top of book | CME DataMine, via the client wiki | 2014-12-01 (20y: 2020-05-21). FAQ also says July 2014. | Tick, millisecond, EST label | **quote** | Medium |
| BrokerTec depth, five levels | Same | Same as top of book | Tick, millisecond | **quote** | Medium |
| BrokerTec full order book | Same | 2000-06-29 for 2y, 5y, 10y, 30y. Later for 3y, 7y, 20y. | Tick, microsecond. Orders and trades. | **quote** | Medium |
| BrokerTec 4x daily fixing | CME benchmark page | **not found** | Four fixings a day | **quote** | Medium |
| Cash Treasury on Databento | Not listed. Planned, not sold. | not available | not applicable | **not found** | High |
| Tradeweb cash Treasury | Page 404 | **not found** | **not found** | **not found** | Low |
| Bloomberg cash or evaluated | Not opened | **not found** | **not found** | **not found** | Low |
| LSEG evaluated / tick | LSEG fixed-income catalogue | Treasury tick start **not found** | Evaluated daily and tick products are named | **quote** | Low |
| TRACE Treasury aggregates | FINRA | Weekly from 2020-03-10, backfilled to January 2019. Daily from 2023-01-03. | Week, then day. Volume, counts, and on-the-run prices in the daily file. | **free** | High |
| TRACE on-the-run trades, end of day | FINRA | Dissemination 2024-03-25. Not a pre-2024 public tape. | Trade, next morning, size capped | **free** for non-professional personal use. **$750/month** professional. | High |
| TRACE historic on-the-run trades | FINRA | File content from 2019-01-01. Six-month delay. Uncapped. | Trade | **$2,000/year** plus **$2,000** set-up | High |
| Academic masked TRACE | FINRA page describes **corporate** bonds only | 36-month delay | Trade | **$500/year** after **$500** set-up | High that it is not the Treasury tape |
| FedInvest security prices | TreasuryDirect form | **not found** | One date per query. Columns **not found**. | **free** on the form | Low |
| Constant-maturity yields | H.15 / Treasury via the Board | The 2026-12-04 page does not restate the archive start | Daily yield, not a price | **free** | High |
| SOFR | New York Fed, copy on FRED | FRED from 2018-04-03. CME FAQ says the official fixing starts 2018-04-02. | Daily percent | **free** | High |
| TGCR | New York Fed, copy on FRED | FRED from 2018-04-02 | Daily percent | **free** | High |
| BGCR | New York Fed description | **not found** on a series file | Daily percent, if the file matches the other two | **free** as a methodology. File start **not found**. | Low |
| OFR cleared and tri-party repo | OFR Short-term Funding Monitor | Publication from 2020-09-09. First date inside the file **not found**. | Daily, by tenor and collateral class. Not CUSIP. | **free** | Medium |
| NCCBR microdata | OFR collection | Reporters from 2024-12-03 (category 1) | Transaction, to the OFR | Not a public file | High |
| DTCC GCF Repo Index | DTCC chart page did not render | **not found** | **not found** | **not found** | Low |
| DTCC Treasury Kinetics | DTCC product page | 2011, as the page states | Daily aggregate DVP | **quote** | Medium |
| CUSIP specials | No public file rendered | **not found** | **not found** | **not found** | Low |
| Conversion factors | CME XLSX linked 2026-11-25 | Current list. Expired-contract history **not found**. | Per CUSIP per futures month, inside a file that was not opened | **free** | Medium |
| CTD and implied repo history | Not found | **not found** | **not found** | **not found** | Low |
| Delivery notices | URL 404 | **not found** | **not found** | **not found** | Low |
| SOFR par swap curve | No free curve rendered. ICE Swap Rate is the benchmark. | ICE start **not found** | Daily fixing | ICE: **quote** | Medium |
| LIBOR swap curve on H.15 | FRED `DSWP10` and siblings | Discontinued 2016-10-31. Start **not found**. | Daily | **free** archive | High |
| CME Term SOFR | CME API | "Dating back to 2021" | Daily, 1m/3m/6m/12m | **$25/month** | High |
| CME SOFR zero curve, third party | CME FAQ | 2008-06-19 to 2018-05-04, then email | Daily curve, 24 tenors | **quote** after May 2018. File price **not found**. | Medium |
| Auction results | Fiscal Data API and TreasuryDirect | TreasuryDirect: TIPS 1997, others 1998-07-27. Fiscal Data banner: 1979-11-15. | One row per auction | **free** | High |
| When-issued prices | Not found | **not found** | **not found** | **quote** if a dealer feed exists. Price **not found**. | Low |
| MBS duration or convexity flow | Not found. PMMS is a weekly mortgage rate. | PMMS from 1971 | Weekly rate | PMMS **free**. Duration file **not found**. | High that PMMS is not duration |

## What a study can start from without a purchase

Free and rendered: TRACE aggregates since January 2019 (weekly, then daily), TRACE on-the-run trades since the 2024 dissemination for non-commercial use, H.15 constant-maturity yields, SOFR and TGCR since April 2018, the OFR cleared and tri-party repo monitor since its 2020 publication, the current CME conversion-factor file, Fiscal Data and TreasuryDirect auction results, Freddie Mac's weekly mortgage rate, and the discontinued LIBOR swap archive through October 2016.

Not free, or not rendered, and required for the strategies named in the brief: BrokerTec tick history (quote), a security-level specials tape (not found), a SOFR par swap history with a public price (ICE is a quote; CME Term SOFR is a different object at $25 per month), when-issued prices (not found), a CTD or implied-repo history (not found), and a daily MBS duration (not found).

## Gaps

- DataMine catalog pages returned an empty body, so no BrokerTec dollar total is in this note. An owner with an account can read the catalog. That account was not created.
- The BrokerTec wiki's July 2014 sentence and its 2014-12-01 table were both left standing.
- FedInvest column names and the first available date were not on the form.
- BGCR's FRED id did not resolve. The New York Fed page describes the rate and did not render the time series.
- The OFR download button was not followed into the CSV, so the first date inside the repo file is unknown.
- The GCF Repo Index chart did not render.
- Bloomberg, ICE Data Services evaluated prices, and a working Tradeweb data page were not read.
- The conversion-factor spreadsheet was not opened, so this note does not claim it holds every expired contract.
- WRDS was not opened.
