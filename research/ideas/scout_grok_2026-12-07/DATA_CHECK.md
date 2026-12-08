# Public-data check, 7 December 2026

One section per lead. A URL below was fetched or returned as a search extract this check. Where a page did not open, that is said in the section. No price path was downloaded.

## 1. Peng and Pan, unemployment attention

What a test needs. The Fisher, Martineau, and Sheng unemployment attention index, dated at least three days before each scheduled FOMC meeting. Peng and Pan set a dummy to 1 when that reading is above its median. Their Table 1, row "MAI Urate" on day −3, is mean 0.06, standard deviation 0.96, minimum −1.22, median −0.11, maximum 4.64, N = 234. Those moments match a standardized series. The raw unemployment index is a percentage and is not on that scale.

Where. Author page: https://sites.google.com/site/shengjinfei/data. GitHub mirror: https://github.com/charlesmartineau/mai_rfs. The daily file used here is https://raw.githubusercontent.com/charlesmartineau/mai_rfs/main/MAI%20Data/monetary%20and%20unemployment%20updated%20to%202025/MAI_Daily.csv. Columns in that file: date, monetary_ni, unemp_v3_ni, monetary_wi, unemp_v3_wi. The same folder has not-demeaned, demeaned, standardized, and monthly copies. The month-average denominator is described in the UBC thesis PDF https://open.library.ubc.ca/media/download/pdf/24/1.0348752/4. That PDF was not re-read in full this turn. The constant within-month step is from the CSV itself. The Oxford PDF https://academic.oup.com/rfs/article-pdf/35/11/5057/46558642/hhac011.pdf returned a Cloudflare "Just a moment" page and was not read. The HTML record is https://academic.oup.com/rfs/article/35/11/5057/6535733.

Free or not. The CSV is a public download. The GitHub repository has no LICENSE file. CITATION.cff asks for a citation of Fisher, Martineau, and Sheng (2022). There is no stated right to republish the series.

Span. NYT rows start 1980-06-01. The paper puts the WSJ series at 1984-01-01. That 1984 boundary was not re-read in the CSV this turn. The README says the file runs through December 2025. The last row read in the fetched CSV was 2025-10-20, and the file continued past that window, so the last date was not confirmed. 2010–2022 sits inside the file. The updated daily file has no composite column. The composite lives in the RFS-original folder and stops in 2020. Unemployment attention for 2021–2022 is only in the updated file.

Release timing. This is one revised file, not an ALFRED vintage. Commit history on https://github.com/charlesmartineau/mai_rfs/commits/main/: original file December 2021; extended through 2022 on 2023-07-31; 2023 added on 2024-06-24; on 2026-01-10 the WSJ monetary series for July–December 2020 was corrected and the file was extended. The lag from the last month in the file to the commit is months to more than a year. A value dated 2015 was not public on that date in this file.

Two construction limits. The denominator is that publication's average article count over the whole calendar month that contains day t. In the CSV the day-to-day step is constant inside a month (June 1980 one step, July 1980 another). A print on the 1st already uses the month's average, which is not known on the 1st. Rebuilding a causal daily index needs the article counts. Those NYT and WSJ archives are not a free bulk file. Peng and Pan do not say which file they used, or whether the median is the full sample. A causal test should use the not-demeaned unemployment column and a median fixed on data already released before the meeting.

Verdict. TESTABLE WITH CAVEAT. Daily and monthly unemployment attention for 2010–2022 is free. It is a revised series with an irregular update lag, a within-month denominator, and no licence file. It is not a real-time vintage.

## 2. Gao, Hu, Li, and Liu, hedging pressure

What a test needs. Their object is a model futures risk premium (no-arbitrage term structure, latent factors, GARCH), then a regression of that premium on trader positions. The premium is not a public series. A test that uses only positions is a translation, not their regression.

Where. Journal of Banking and Finance, volume 186, May 2026, DOI 10.1016/j.jbankfin.2026.107669. https://www.sciencedirect.com/science/article/pii/S0378426626000439. SSRN 6754141: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6754141.

What opened. An extract of the ScienceDirect page opened earlier the same day. A direct fetch of that URL this turn returned a captcha ("Are you a robot?", reference a667bafd4c521016). The SSRN page returned "Just a moment" and was not read. Tenor digits in the earlier extract were stripped by the page. No regression table, t-statistic, or Sharpe was in that extract, and none opened this turn.

Quotes from that extract, each under 15 words. The page text was "monthly closing prices of CBOT -year" note futures and the bond future. The dash is the stripped digit. Do not fill in 2, 5, 10, or 30. Positions: "commercial and noncommercial" from the legacy COT. Positions: "asset managers, dealers, and leveraged funds" from the TFF. Sign: commercial and asset-manager net longs are "negatively related" to the model premium. Leveraged funds and dealers are "positively related." The extract also says those last two groups are net short on average. Sample in the extract: monthly closes, March 2000–June 2022, futures with maturity of 1–9 months. The opened relation is contemporaneous with the model premium. A next-month horizon was not in the extract.

CFTC files that can rebuild the position side, all free.

Legacy COT, commercial versus noncommercial, covers the paper's March 2000–June 2022 window. The 13 June 2006 archive https://www.cftc.gov/files/dea/cotarchives/2006/futures/deacbtlf061306.htm lists "2-YEAR U.S. TREASURY NOTES - CHICAGO BOARD OF TRADE Code-042601" and "10-YEAR U.S. TREASURY NOTES - CHICAGO BOARD OF TRADE Code-043602."

TFF categories are a separate report. Press release 5857-10, 22 July 2010, https://www.cftc.gov/PressRoom/PressReleases/5857-10: "CFTC Begins Publishing New Large-Trader Report for Financial Futures Markets." Four categories: Dealer/Intermediary, Asset Manager/Institutional, Leveraged Funds, Other Reportables. Press release 5943-10, 6 December 2010, https://www.cftc.gov/PressRoom/PressReleases/5943-10: on Friday 3 December 2010 the CFTC "made available more than four years of history." Explanatory notes, https://www.cftc.gov/marketreports/commitmentsoftraders/ssLINK/tfmexplanatorynotes: "Historical data for the TFF report will soon be available back to June 13, 2006." That sentence is the wording on the notes page. The December 2010 release is the history drop. TFF categories do not exist for March 2000 through 12 June 2006. A Tuesday dated June 2006 in the history file was not public until 3 December 2010.

Press release 5737-09, 19 October 2009, https://www.cftc.gov/PressRoom/PressReleases/5737-09, is the disaggregated commodity report, not the TFF. It backcasts categories and should not be used as the Treasury TFF file.

Bulk catalogs: https://publicreporting.cftc.gov/Commitments-of-Traders/Legacy_All and the TFF futures-only catalog gpe5-46if. The "last updated" stamps on those catalog pages are current metadata, not the paper's sample.

Release timing. Both reports are Tuesday open interest, published with the legacy COT. An official clock such as 3:30 p.m. Eastern was not opened on a CFTC page this check, so no clock is stated here.

Verdict. TESTABLE WITH CAVEAT for a position translation on the free legacy COT over March 2000–June 2022, and on the TFF only from the 13 June 2006 history, with the December 2010 publication date respected. The model-premium regression is NOT TESTABLE. Tenor digits and table coefficients did not open.

## 3. Li and Rockinger, PMI gate

What a test needs. Their PMI, the 20th and 80th percentiles they use as low and high states, and a release time early enough for that month's one-month excess-return forecast.

Where. December 2025 draft, http://wp.lancs.ac.uk/fofi2026/files/2026/03/FoFI-2026-125-Yao-Li.pdf. The PDF opened. Cover: "First Draft. Do not cite. Do not disseminate."

Which PMI. Section 4.2: "We obtained directly the US Purchasing Manager's Index (PMI) from Refinitv/LSEG on 30 Sep 2025." The data section does not print "ISM" or "S&P Global." Figure 3 is the PMI from July 1961 to December 2024. Low state: below the 20th percentile, 48.7. High state: above the 80th percentile, 58.1. Those cuts are quantiles of that plotted sample. Page 5: "PMI data is available around the first and third business days of the month." Page 4 says the retained series "are not revised."

The July 1961 start rules out the S&P Global manufacturing PMI as the plotted series. S&P's comparison page says its manufacturing history starts in 2007 and the ISM history starts in 1948 (https://www.spglobal.com/market-intelligence/en/news-insights/research/sp-global-pmi-and-ism-survey-comparisons). A direct fetch of that S&P URL this turn was "Access Denied." The 2007 and 1948 lines are from the search extract only. An ISM history table, "1948 - Present," is in the 2013 archive https://web.archive.org/web/20131224165222/http://www.ism.ws/ISMReport/content.cfm?ItemNumber=10752 (search extract). The current ISM data portal was not opened, so a free download from ISM today is not confirmed.

Free or not. Refinitiv/LSEG is a paid terminal. FRED no longer carries ISM. St. Louis Fed, 16 June 2016, https://fred.stlouisfed.org/news/2016/06/institute-for-supply-management-data-to-be-removed-from-fred/: "On June 24, FRED will no longer include data from the Institute for Supply Management. All 22 series … will be deleted." The old code was NAPM.

Their percentiles 48.7 and 58.1 use the July 1961–December 2024 distribution. Using those two numbers on a 2010–2022 test uses later data. A causal gate has to cut on percentiles known at the decision date.

Free substitutes with a release clock. Each is a regional survey. None is their Refinitiv PMI.

Philadelphia Manufacturing Business Outlook Survey. Monthly since May 1968. Search extract of https://www.philadelphiafed.org/surveys-and-data/manufacturing-business-outlook-survey: published "after 8:30 a.m." A direct fetch of that path returned 404. ALFRED now points at https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/manufacturing-business-outlook-survey. Readme dated 7 March 2025 names the diffusion indexes from May 1968, including GAC (current general activity): https://www.philadelphiafed.org/-/media/frbp/assets/surveys-and-data/mbos/readme.txt. The user guide says the files are revised annually for seasonal factors. PDF archive since May 1968: https://www.philadelphiafed.org/surveys-and-data/mbos-archives. A June 2025 release PDF prints "Released: June 20, 2025, 8:30 a.m. ET." ALFRED release 351, https://alfred.stlouisfed.org/release/downloaddates?rid=351, lists dates from 2015-06-18 through 2026-11-19. The full date file was not re-read, so the day-of-week pattern is not restated. ALFRED does not cover 2010 through mid-2015.

Empire State Manufacturing Survey. https://www.newyorkfed.org/survey/empire/empiresurvey_overview. "Released at or shortly after 8:30 a.m." Free CSV of diffusion indexes, seasonally adjusted and not. Data from July 2001. First report April 2002. "Each January, all data undergo a benchmark revision to reflect new seasonal factors." The CSV is a revised series. A FRED calendar page labels some 2026 slots at 7:30 a.m. The New York Fed page says 8:30 a.m. Use the New York Fed clock.

Richmond manufacturing survey. https://www.richmondfed.org/region_communities/regional_data_analysis/business_surveys/manufacturing/about. Monthly since November 1993. The survey began in June 1986. "usually released to the public at 10:00 a.m. on the fourth Tuesday of the month." Seasonal adjustment "revised each July." Historical xlsx is linked from that page. The archive page says monthly reports back to January 1994, and asks the reader to contact the survey team for past reports.

Kansas City Tenth District manufacturing survey. Quarterly from October 1994, monthly starting with the July 2001 release. That sentence is in the 7 July 2002 release PDF, https://www.kansascityfed.org/documents/6480/pdf-2002Jul07mfg.pdf. Current release dates, with no clock printed: https://www.kansascityfed.org/surveys/manufacturing-survey/manufacturing-survey-release-dates. A December 2025 release note says new seasonal factors were applied and "historical indexes differ slightly from previously released numbers." The official page that opened does not print an hour. Econoday and TheStreet say 11:00 a.m. ET. Those are secondary calendars, not the Kansas City page. A bulk history file with a stated first row was not opened. Year archives exist, including 2001.

Dallas Texas Manufacturing Outlook Survey. https://www.dallasfed.org/research/surveys/tmos and https://www.dallasfed.org/research/surveys/tmos/data. "Historical data can be downloaded dating back to June 2004," seasonally adjusted and unadjusted xls. "The publishing process begins at 9:30 a.m. CT." The same page says the exact minute is not guaranteed. The 2026 calendar is mostly the last Monday of the month.

Verdict. NOT TESTABLE for the series they downloaded from Refinitiv on 30 September 2025. FRED does not carry ISM after 24 June 2016, and the current ISM portal was not opened. A regional substitute (Philadelphia, Empire, Richmond, Dallas, and Kansas City from July 2001) is TESTABLE WITH CAVEAT: free, monthly, 2010–2022 inside each history above, release clocks as stated, and the downloaded indexes are revised for seasonal factors. That substitute is a different predictor. Kansas City's clock was not on an official page.

## 4. Sun and Tian, quarter-end bill bid

What a test needs. Daily end-of-day yield or price by CUSIP, for securities with remaining maturity of one year or less, from 2012 through at least 2022. Their file also has duration, amount outstanding, coupon, issue date, maturity date, and security type. Auction sizes come from TreasuryDirect. Holdings come from SEC Form N-MFP. Crane Data fills gaps in holdings and is not free.

Where. July 2026 AFA draft, https://afajof.org/management/viewp.php?n=261604. Data sentence: "For Treasury prices, we use the CRSP daily U.S. Treasury security file from January 2012 to December 2024." SSRN abstract: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6913784.

Table B.1, "Quarter-End Effect on T-Bill Spreads, by Sub-Period." Dependent variable "Spread (pp)." Panel A, pre-Basel III, 2012–2014, QEnd: 0–3m −0.0117 (0.0041); 3–6m −0.0053 (0.0046); 6–12m +0.0053 (0.0070). Panel C, post-MMF reform, October 2016–2024, QEnd: 0–3m −0.0659 (0.0239); 3–6m −0.0458 (0.0234); 6–12m −0.0519 (0.0338). Observations 44,937 / 33,390 / 15,705. The prose near Panel B says the coefficient "becomes markedly more negative" and gives "5.5 basis points at 0–3 months, 5.1 at 3–6 months, and 3.5" before the sentence is cut off. The table unit is percentage points. The prose unit is basis points. Both are left as printed. Figure B.5 is a coarser check: a 26-week spread at month-end, lower in quarter-end months, largest in the 0–3 month bucket, then 3–6 months.

Free or not. CRSP daily Treasury prices on WRDS are not free. That is the paper's price file.

FedInvest historical prices, https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate.htm, is a date form. The page, last updated 15 January 2026, says to enter a date and view prices. It does not state a start year, a column list, or that 2012 is in the file. No CUSIP row was returned. A date form is not a demonstrated bulk download of 2012–2022 CUSIP yields. Those prices are also not the CRSP file.

Treasury bill-rate archives, https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives, list bill-rates-2010-2019.csv, bill-rates-2020-2023.csv, and bill-rates-2002-2023.csv. Those files are constant-maturity bill rates, not CUSIPs. FRED series pages for DTB4WK, DTB3, DTB6, and DTB1YR were not opened this turn, so no FRED start date is stated. The archive file names cover 2010–2022.

Fiscal Data auction files are one yield per auction, not a daily secondary path. The monthly statement of the public debt is outstanding amounts, not daily yields. TRACE Treasury public history starts in 2017, so it misses 2012–2016. Those three limits are from earlier extracts in this check and were not re-opened as full pages this turn.

What a constant-maturity series can show. It can show the coarser fact in Figure B.5: the 26-week bill rate, relative to a shorter bill, is lower in quarter-end months. It cannot show Table B.1's split of 0–3m, 3–6m, and 6–12m inside a CUSIP, and it cannot separate bills from notes and bonds that have aged to under one year. The on-the-run bill inside a maturity bucket changes through the quarter.

Verdict. NOT TESTABLE for the paper's CUSIP design. CRSP is not free, and a free bulk CUSIP yield file for 2012–2022 was not found. A constant-maturity quarter-end dip on the Treasury bill-rate archives is TESTABLE WITH CAVEAT. It matches the 26-week check, not Table B.1.

## 5. Zhang, Hung, and Chiu, jump timing

What a test needs. Their jump rule, the futures contracts, the sample dates, the volatility-timing weights, the rebalance clock, and the cost they subtract.

Where. Journal of Futures Markets 45(4), pages 326–342, first published 20 January 2025, DOI 10.1002/fut.22567. https://onlinelibrary.wiley.com/doi/10.1002/fut.22567. The same abstract is on EconPapers and IDEAS. The Wiley HTML and PDF body did not open.

What the abstract says. Volatility forecasts of US Treasury futures, price jumps across maturities, moderate and sharp interest-rate rising scenarios, and an out-of-sample volatility-timing strategy. Models with jumps "exhibit substantial enhancements." Results are robust to "nonparametric jump tests used in this study, transaction costs, and portfolio rebalancing method." No Sharpe, no contract list, no sample dates, no lookback, no sign, no cost in ticks or dollars, and no rebalance clock. A citation of Fleming, Kirby, and Ostdiek (2003) on a reference list is not their rule.

CME Treasury futures bars on the desk can build jumps. They do not identify which jump test, which contract, or which weight the paper used.

Verdict. NOT TESTABLE. The published rule, the out-of-sample Sharpe, and the cost assumption did not open.
