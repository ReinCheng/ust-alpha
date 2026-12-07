# Sources opened for the cash Treasury, repo, and basis data map

Read on 2026-12-07. "Rendered" means the body, the PDF text, or the API JSON was read. "Shell" means the response was a title or the words "No content found." "Empty" means the fetch returned no body. Search snippets that were not followed by a successful open are not listed and were not used as facts in `cards.md`.

No account was created, no terms gate was accepted, and no trial or purchase was started.

## CME BrokerTec and DataMine

| URL | Result | What it supported |
|---|---|---|
| https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457421032/BrokerTec+US+Treasuries | Rendered. "Updated Oct 20," year not printed. | Top of book, depth, and full order book for the seven on-the-run coupon tenors. Table starts 2014-12-01 (20y 2020-05-21) and full order book from 2000-06-29. FAQ also says July 2014. Globex move 2021-02-01. File sizes and the 30-day retention. No dollar price. Sample CSV links on the page were not fetched. |
| https://www.cmegroup.com/market-data/cme-group-benchmark-administration/brokertec-us-treasury-benchmarks.html | Rendered | Four daily fixings (11:00, 15:00, 16:00, 17:00 EST). Licence is a contact. No dollar amount and no history start. |
| https://www.cmegroup.com/market-data/browse/files/brokertec-us-treasury-data-fact-card.pdf | Fetch failed. Request error. | Not used. |
| https://datamine.new.cmegroup.com/catalog?category=CA01 | Shell. "No content found." | Catalog dollars not used. |
| https://datamine.new.cmegroup.com/catalog/dataset/1a27d03777d0696c2ebd92213ca6203a | Shell. Same failure. | Catalog dollars and snippet dates not used. |
| https://datamine.new.cmegroup.com/catalog/dataset/8c7a6b4e862bd56aa11d21d033dd7034 | Shell. Same failure. | Catalog dollars and snippet dates not used. |

## Databento

| URL | Result | What it supported |
|---|---|---|
| https://databento.com/futures/interest-rate | Rendered | "U.S. Treasuries" block is futures (ZT, ZF, ZN, ZB, and related). CME Globex "Since 2010" is futures. The page says cash BrokerTec, Nasdaq, and Fenics UST, and FINRA TRACE corporate bonds, are planned. |
| https://databento.com/docs/venues-and-datasets | Rendered | Listed datasets are equities, equity options, and futures, including `GLBX.MDP3`. No BrokerTec or cash Treasury dataset. |

## FINRA TRACE

The two FINRA pages in the first fetch returned an empty body. Each was opened again and then rendered. The notice URLs below were opened once.

| URL | Result | What it supported |
|---|---|---|
| https://www.finra.org/finra-data/fixed-income/about-treasuries | Empty, then rendered. | End-of-day on-the-run nominal-coupon trades from 2024-03-25. The "up to 10 years" sentence starts on that date. Not a pre-2024 public tape. |
| https://www.finra.org/filing-reporting/trace/data/trace-treasury-aggregates/about | Empty, then rendered. | Aggregate contents and the weekly clock that the page still describes. |
| https://www.finra.org/filing-reporting/trace/pricing | Rendered | Aggregates at no charge. The pricing menu also lists the real-time feed, display, enterprise, redistribution, end-of-day, and snapshot lines used only as menu context. |
| https://www.finra.org/rules-guidance/notices/24-06 | Rendered | Professional end-of-day fee $750 per month, tax-exempt $250 per month. Size caps $250 / $150 / $50 million by original maturity. |
| https://www.finra.org/filing-reporting/trace/historic-academic-data | Rendered | Historic Treasury file: from 2019-01-01, six-month delay, quarterly, pipe-delimited, uncapped, $2,000 per year and $2,000 set-up ($500 and $1,000 tax-exempt). Academic product on this page is corporate bonds at $500, not Treasuries. |
| https://www.finra.org/media-center/newsreleases/2024/finra-enhances-post-trade-transparency-us-treasury-securities-market | Rendered. Release 28 March 2024. | Regulatory collection from 2017-07-10. Depository institutions reporting from 2022-09-21. |
| https://www.finra.org/filing-reporting/trace/now-available-weekly-aggregated-reports-and-statistics-us-treasury | Rendered | Weekly public aggregates. First published week 2020-02-29 through 2020-03-07. Public from 2020-03-10. |
| https://www.finra.org/filing-reporting/trace/enhancements-weekly-aggregated-reports-statistics-us-treasury-securities | Rendered | 2021-05-04 backfill of weeks to January 2019. The added ">10 and <=20 years" category is not in that backfill. Restatement of the weeks ending 2021-01-22 through 2021-04-16. |
| https://www.finra.org/filing-reporting/trace/enhancements-weekly-aggregated-reports-statistics-jan2023 | Rendered | Daily and monthly reports from 2023-01-03. Last weekly report 2023-01-04. API for the new reports from 2023-01-20. |

## Fed and Treasury prices, yields, and auctions

| URL | Result | What it supported |
|---|---|---|
| https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate.htm | Rendered | One-date price form. No first date, no column list, no fee. The card links the same form without `.htm`. A POST of the form was not sent. |
| https://www.federalreserve.gov/releases/h15/ | Rendered. Release date 2026-12-04. | Daily yields, not security prices. No swap row. DDP package and page retirement dates. |
| https://www.treasurydirect.gov/auctions/auction-query/ | Rendered | TIPS from 1997. Other types from 1998-07-27. CSV, JSON, TSV, XML. No fee. |
| https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/treasury-securities-auctions-data/ | Rendered | Banner 1979-11-15 through 2026-12-15. Last updated 2026-12-03. Free API. Field table on the HTML was not a complete dictionary. |
| https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?page[size]=1&sort=-auction_date | Rendered JSON | `total-count` 11,154. Newest `auction_date` 2026-10-22 with null `high_yield`. |
| https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query?filter=high_yield:gt:0&sort=-auction_date&page[size]=1 | Rendered JSON | Completed reopening 2026-10-08, CUSIP 912810UW6, `high_yield` 5.618, `high_price` 92.889131, `bid_to_cover_ratio` 2.54, `offering_amt` 22,000,000,000. No when-issued field in the returned labels. |

## Repo reference rates

| URL | Result | What it supported |
|---|---|---|
| https://www.newyorkfed.org/markets/reference-rates/sofr | Rendered | SOFR definition, volume-weighted median, about 8:00 a.m. ET. Specials are filtered, not published by CUSIP. |
| https://www.newyorkfed.org/markets/reference-rates/tgcr | Rendered | TGCR definition. Tri-party data from BNY and the OFR. |
| https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates | Rendered. Updated 2026-10-05. | BGCR equals TGCR plus GCF. The 20 percent lowest-rate DVP trim. DTCC Solutions commercial data before 2022-01-24. |
| https://fred.stlouisfed.org/series/SOFR | Rendered | Series copy of SOFR. |
| https://fred.stlouisfed.org/data/SOFR | Rendered | Observations 2018-04-03 through 2026-12-03. Latest 3.93 percent. |
| https://fred.stlouisfed.org/series/TGCRRATE | Rendered | Series note says BNY only, which disagrees with the New York Fed page. |
| https://fred.stlouisfed.org/data/TGCRRATE.txt | Rendered | Observations 2018-04-02 through 2026-12-03. Latest 3.91 percent. |
| https://fred.stlouisfed.org/series/BGCR | 404. Page cannot be found. | Series id not confirmed. |
| https://fred.stlouisfed.org/data/BGCRRATE | 404. Page cannot be found. | Not used. The id was a guess. |
| https://markets.newyorkfed.org/static/docs/markets-api.html | Shell. Logo only. | API file layout not used. |

## OFR and DTCC

| URL | Result | What it supported |
|---|---|---|
| https://www.financialresearch.gov/short-term-funding-monitor/datasets/repo/ | Rendered | Daily cleared and tri-party rates and volumes by tenor and collateral. Download control. No fee. One-day and two-day lags. Around 3:00 p.m. The CSV behind the button was not opened. |
| https://www.financialresearch.gov/short-term-funding-monitor/documentation/ | Rendered | Monitor documentation used with the DVP methodology. |
| https://www.financialresearch.gov/data/files/2025-08-Methodology-DVP.pdf | Rendered. April 2021, updated August 2025. | Publication from 2020-09-09. First final vintage 2021-06-30. Weighted means. Tenor buckets. Collateral class, not CUSIP. First date inside the file is not printed. |
| https://www.financialresearch.gov/data/collections/non-centrally-cleared-bilateral-repo-data/ | Rendered | Regulatory collection, not a public file. Category 1 from 2024-12-03. Category 2 from 2025-07-01. 2022 pilot of nine dealers. |
| https://www.dtcc.com/products/fi/gcfindex | Redirected to https://www.dtcc.com/market-index-data/charts/dtcc-gcf-repo-index. Body was a title. | Collateral list, start date, and price not used. |
| https://www.dtcc.com/data-services/market-aggregates-and-analytics/treasury-kinetics | Rendered. The card links the same page under `/products-and-services/data-services/...`. | Daily aggregated FICC DVP counts, volumes, and rates. History dating back to 2011. Not described as CUSIP-level. Price is a contact: quote. |

## Futures basis

| URL | Result | What it supported |
|---|---|---|
| https://www.cmegroup.com/trading/interest-rates/treasury-conversion-factors.html | First fetch failed (request error). Opened again and rendered. Updated 2026-11-25. | Free XLSX link for current conversion factors, including the three November 2028 / 2031 / 2033 notes. The XLSX file was not opened. |
| https://www.cmegroup.com/clearing/operations-and-deliveries/treasury-delivery.html | 404 | Delivery and notice history not found. |

## Swap rates

| URL | Result | What it supported |
|---|---|---|
| https://fred.stlouisfed.org/series/DSWP10 | Rendered | 10-year LIBOR par swap, discontinued as of 2016-10-31. Last observation 2016-10-28 at 1.71 percent. Sibling codes named. Start date not on the page. |
| https://www.ice.com/iba/ice-swap-rate | Rendered | USD SOFR 1100 is a licensed fixing. Standard sizes printed. 12y and 25y are dashes. No dollar price, no history start, no timezone on the label "1100." |
| https://www.cmegroup.com/market-data/market-data-api/cme-term-sofr-api.html | Rendered | Term SOFR, 1, 3, 6, and 12 months, history "dating back to 2021," about 5:00 a.m. CST, $25 per month. Not a par swap curve. |
| https://www.cmegroup.com/market-data/faq-sofr-third-party-data.html | Rendered | Zero curve 2008-06-19 through 2018-05-04, then email. Official SOFR fixing labeled from 2018-04-02. Built from SOFR plus LIBOR and the fed-funds OIS curve. No file price. The pre-2018 New York Fed pages named in the FAQ were not opened. |
| https://www.chathamfinancial.com/technology/us-market-rates | Rendered at https://cf.com/rates/us | Empty rate cells. Date labels 2026-12-05, 2026-11-06, and 2025-12-06. History behind a signup that was not created. No dollar price. |

## Mortgage rates and SOMA

| URL | Result | What it supported |
|---|---|---|
| https://www.freddiemac.com/pmms | Rendered | Weekly primary mortgage rate. 30-year 7.21 percent and 15-year 6.50 percent as of 2026-12-03. Weekly XLSX since 1971. Not a duration or a hedge-flow file. |
| https://www.newyorkfed.org/markets/soma-holdings | Rendered | Historical SOMA holdings are described as downloadable. The export did not render. The page does not say the file contains duration or convexity. |

## LSEG and Tradeweb

| URL | Result | What it supported |
|---|---|---|
| https://www.lseg.com/en/data-analytics/financial-data/pricing-and-market-data/fixed-income-pricing-data | Rendered after redirect to https://www.lseg.com/en/data-catalogue/fixed-income | Evaluated prices, DataScope Select, Tick History, and Datastream are named. No US Treasury tick start and no dollar price. Quote. |
| https://www.tradeweb.com/our-markets/market-data/ | 404 | Tradeweb cash Treasury price and history not found. |

## Pages not opened

These were named in search results or as links on a page that did render. They are not sources.

| Item | Why it is absent |
|---|---|
| Bloomberg evaluated or tick pages, ICE Data Services evaluated bond prices, WRDS | Not opened. Cards say not found. |
| BrokerTec sample CSVs and the TCF.xlsx file | Linked from pages that rendered. The files themselves were not fetched. |
| OFR repo CSV, GCF fact-sheet PDF, tri-party methodology PDF | Not opened. The first date inside the OFR file is not stated. |
| New York Fed GC-mean and indicative-SOFR pages named on the CME FAQ | Not opened. The date labels are taken from the FAQ only. |
| DataMine dollar amounts that appear only in a search index | The catalog pages above returned no body, so those amounts are not facts. |
