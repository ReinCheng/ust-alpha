# Sources opened for the DR#35 number check

Read on 2026-12-07. "Rendered" means the body or the PDF text was read. "Partial" means only a table, an abstract, or a scrambled text layer came back. "Failed" means the fetch did not return usable text. Search queries that never resolved to one of these URLs are not listed and were not used as facts in `check.md`.

No account was created, no terms gate was accepted, and no trial was started.

## Claim 1. Heston and Todorov

| URL | Result | What it supported |
|---|---|---|
| https://afajof.org/management/viewp.php?n=41580 | Rendered. AFA submission text. | 28-day portfolios held to expiry (29 or 30 days if the 28-day contract is missing). Daily model-free delta sells `2/F^2` of the underlying forward. Non-overlapping windows. Holding to expiry "reduces the impact of transaction costs." Bid-ask data "of poor quality." Table 3: means and standard deviations in percent, Sharpe annualised. Sample caption generally January 2006 to October 2020. Sharpe cells include 2.97 and 1.41 for the 10-year and 30-year after the S&P rows; the text layer dropped the minus signs. |
| https://www.aeaweb.org/conference/2024/program/powerpoint/r5t36dhA | Rendered. ASSA January 2024 slides. | Long hedged variance portfolio. 10-year: mean -25.8 (also -25.79), standard deviation 31.5, Sharpe -2.97. 30-year: mean -14.44, Sharpe -1.41. A comparison row also prints a 10-year variance-swap Sharpe of -3.68. Date rows are misaligned with the paper caption: read in asset order they put CBOT 10-year at February 2006–April 2020 and 30-year at February 2006–March 2020. |
| https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4373509 | Landing page only. | Title variants, 43 pages, posted 4 March 2023, last revised 4 November 2025. The PDF, including that November 2025 revision, did not open. No post-2020 table was read. |

## Claim 2. Choi, Mueller and Vedolin

| URL | Result | What it supported |
|---|---|---|
| https://wrap.warwick.ac.uk/id/eprint/94008/1/WRAP-bond-variance-risk-premiums-Mueller-2017.pdf | Rendered. Accepted manuscript, November 2016. | The file behind every Choi number in `check.md`. Intro: 21.2, 27.6 and 18.7 percent a month (t 8.98, 12.71, 6.61) and an annual Sharpe "just below two." Table III discussion: Sharpe 1.4 (5-year) to 2.7 (10-year) before the bid-ask. Panel C delta-hedged straddles about -3.4 to -7 percent a month on the long, Sharpe 0.5 and 1.1. Table VI after buy-ask/sell-bid: Sharpe 1.1 to 2.4. Margin section: nine times vega notional; 5–10 percent vega notional about 40 percent a year on the 30-year over 22 years. Baseline sample June 1990–May 2012. |
| https://wrap.warwick.ac.uk/id/eprint/94008/ | Rendered. Repository record. | Confirms the manuscript, the authors, and the 2017 publication. Not the source of the table numbers. |
| https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1787478 | Abstract only. | SSRN record for the same paper. No table was on the abstract page. |
| https://academic.oup.com/rof/article/21/3/987/2960063 | Abstract, access wall. | *Review of Finance* 21(3), May 2017, pp. 987–1022, doi:10.1093/rof/rfw072. The typeset journal PDF did not open. Table numbers are from the Warwick manuscript, not from the journal pages. |

## Claim 3. Other variance-premium papers, MOVE, and the tick

| URL | Result | What it supported |
|---|---|---|
| https://www.nber.org/system/files/working_papers/w16549/w16549.pdf | Rendered. NBER Working Paper 16549, November 2010. | Trolle and Schwartz, swaption cube, "more than eight years from 2001 to 2010." Volatility risk premium defined as physical minus risk-neutral volatility. No trading Sharpe in the pages that rendered. |
| https://www.nber.org/papers/w16549 | Paper landing. | Same working paper. Not a substitute for the published *Review of Financial Studies* version, which did not open. |
| https://www.sciencedirect.com/science/article/abs/pii/S0378426615001545 | Abstract page. Full article not opened. | Duyvesteyn and de Zwart, *Journal of Banking & Finance* 59, 2015. April 1996–December 2011, four markets. 3-versus-12-month delta-gamma Sharpe 1.35 (return 1.89 percent, t 4.33). Delta-vega Sharpe 0.95 (return 1.14 percent, t 3.69). |
| https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2008841 | Abstract only. | Same Duyvesteyn and de Zwart paper. No extra Sharpe. |
| http://www.topquants.nl/wordpress/wp-content/uploads/2016/04/De-Zwart-Duyvesteyn-Riding-the-swaption-curve.pdf | Slide extract, 18 November 2015 deck. | Repeats the April 1996–2011 window. Does not extend the sample. |
| https://www.aeaweb.org/conference/2017/preliminary/paper/8NA2SfhZ | Rendered. AEA 2017 slides. | Mueller, Sabtchevsky, Vedolin and Whelan. Ex-ante premia in monthly squared percent: equity -13.48; Treasury futures 30-year / 10-year / 5-year -3.24 / -1.59 / -0.54. Levels, not a trading Sharpe. Sample end date did not render. |
| https://www.diamond-hill.com/sitefiles/live/documents/insights/FixedIncomePersp/A-540/2304_Fixed_Income_Monthly_Commentary.pdf | Rendered. | Exhibit 2, source given as Bloomberg: ICE BofA MOVE 198.7 on 15 March 2023. Also 195.0 on 8 October 1998 and 264.6 on 10 October 2008. A vol level, not a strategy P&L. |
| https://www.sofi.com/article/investment-strategy/march-2023-market-lookback/ | Rendered. | MOVE "rose to 198.7 on Mar 15." Same secondary level. |
| https://finadium.com/sifma-march-market-metrics-related-to-us-regional-bank-turmoil/ | Rendered. | SIFMA figure relayed as a peak of 198.71. |
| https://www.axios.com/2023/03/22/treasury-bond-market-volatility-bofa-move-index-fed-meeting | Rendered. | Does not print 198.7. Not used as a number. |
| https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2016/10/SER-7754.pdf | Rendered. | CBOT chapter 19A as copied in the notice. Standard 10-year note options: minimum fluctuation 1/64 of one point, $15.625. Cabinet $1 to $15. |
| https://www.cmegroup.com/rulebook/CBOT/II/20A.pdf | Rendered. | Current chapter 20A. Standard 5-year note options: one half of 1/64 of one point, $7.8125. |
| https://www.cmegroup.com/tools-information/lookups/advisories/market-data/Q2008-035.html | Rendered. | 5-year options cut from 1/64 ($15.625) to one half of 1/64 ($7.8125), effective 3 March 2008. |
| https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note.contractSpecs.options.html | Shell. A few lines. | English specs page did not give a tick. Not used. |
| https://www.cmegroup.com/cn-s/markets/interest-rates/us-treasury/10-year-us-treasury-note.contractSpecs.options.html | Search extract of the Chinese specs page. | 1/64 = $15.625, consistent with SER-7754. The rulebook notice is the cite in `check.md`. |
| https://www.cmegroup.com/markets/interest-rates/us-treasury/5-year-us-treasury-note/specs/options | Rendered. | Monday weekly 5-year options, not the standard quarterly OZF contract. Tick facts in `check.md` come from chapter 20A. |

## Claim 4. FOMC Eurodollar straddles

| URL | Result | What it supported |
|---|---|---|
| https://figshare.com/ndownloader/files/68701426 | Partial, then failed. | First retrieval returned Table C.3 and the paragraph above it. Short Eurodollar straddle Sharpes 2.2, 2.1, 1.8, 1.6, 1.6, 1.4 on ED1–ED6. Means on the long are -9.1, -4.5, -3.0, -2.3, -2.1, -1.6 percent. Annualised by the square root of 8, one-day close to close, small residual delta. A later fetch of the same URL failed. Title, authors and sample dates never rendered. |

## Claim 5. Klingler and Sundaresan, and the swap-spread paper that is not them

| URL | Result | What it supported |
|---|---|---|
| https://www.hec.ca/finance/Fichier/Klingler2019.pdf | Rendered. Draft dated 10 May 2019. Appendix table text layer scrambled. | "How Safe Are Safe Havens?" Appendix B: buy the Treasury, finance in repo, pay fixed in OIS. Sample July 2009–September 2018. Caption says SR (%) is the Sharpe ratio. Digits visible in the scrambled column include -6.5, 8.7, 19, 22.6, 16.9, 16 and 20.9. The figures 0.72 and 0.78 are not in the table. |
| https://www.bis.org/publ/work705.pdf | Failed as a text layer. | Fetch did not yield a page on which the word Sharpe could be read. |
| https://www.bis.org/publ/work705.htm | Rendered. HTML publication page. | BIS Working Paper 705 landing for the *Journal of Finance* pension paper. No Sharpe ratio on the HTML. |
| https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3125014 | Abstract only. | Klingler and Sundaresan pension-demand paper. No Sharpe on the abstract. |
| https://doi.org/10.1111/jofi.12750 | Not opened as full text. | Journal of Finance pointer only. |
| https://www.anderson.ucla.edu/documents/areas/fac/finance/769.pdf | Rendered. | Duarte, Longstaff and Yu. Table 1 swap-spread annualised Sharpes 0.655, 0.571, 0.366, 0.376 and 0.597 equal-weighted, n = 193. Recorded so 0.72–0.78 is not reassigned to this table. |

## Claim 6. Auction cycle

| URL | Result | What it supported |
|---|---|---|
| https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf | Rendered. | Fleming, Liu and Nguyen, Staff Report 1188. Six-hour cash yield pressure about 0.7–1.2 bp, 1991–2024. 2007–2014 is 0.9–1.7 bp. 1991–2006 is 0.7–2.1 bp for most securities. Post-2015 is "less than half the earlier magnitudes." Ten-day window roughly 2–5 bp. Not a futures Sharpe. |
| https://www.newyorkfed.org/research/staff_reports/sr1188.html | Rendered. Staff-report HTML. | Same paper's landing page. The basis-point sentences used in `check.md` are from the PDF. |
| https://eprints.lse.ac.uk/43120/1/Anticipated%20and%20repeated%20shocks%20in%20liquid%20markets(published).pdf | Rendered. This is the URL the text search was issued against. | Lou, Yan and Zhang, published text. Cash sample 1980–2008. Sharpe 1.08. In 1998–2008, Sharpe 1.44, and close to 1 after the bid-ask. No 0.39 and no 0.49. |
| https://researchonline.lse.ac.uk/id/eprint/43120/1/Anticipated%20and%20repeated%20shocks%20in%20liquid%20markets(published).pdf | Same filename and eprint 43120. This is the link written in `check.md`. | LSE's later host for the PDF read at the eprints URL above. Not a second, different paper. |

## What did not open, and what was searched without a matching primary page

- The SSRN PDF for abstract 4373509, including the 4 November 2025 revision.
- The typeset *Review of Finance* PDF of Choi, Mueller and Vedolin.
- Trolle and Schwartz in the *Review of Financial Studies* (2014). The 44–66 percent a month figure is Choi's citation. It is not in the 2010 NBER file that opened.
- The Journal of Finance PDF of Klingler and Sundaresan (2019), and any full text at doi:10.1111/jofi.12750.
- A second fetch of the figshare file 68701426, after the first partial read of Table C.3. Authors and sample dates of that Eurodollar table remain unknown.
- No opened page prints the summary's net band 1.59–2.28 on the Heston portfolio, a margined Choi Sharpe of almost 2, an unconditional Klingler–Sundaresan Sharpe of 0.72–0.78, or a futures auction-cycle net Sharpe of 0.39–0.49.
- No opened page gives a Treasury or SOFR option short-vol P&L for the 2013 taper, March 2020, 2022, March 2023, or April 2025. MOVE at 198.7 is a level from secondary pages that cite Bloomberg or SIFMA.
