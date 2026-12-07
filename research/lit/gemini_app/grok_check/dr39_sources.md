# Sources opened for the DR#39 claim check

Read on 2026-12-07. "Rendered" means the body, or a pattern search that returned the cited sentences, was read. "Partial" means only part of the file came back, or a table split from its header. "Failed" means the fetch did not return usable text. A search hit that never became one of these fetches is listed at the end and was not treated as an opened page.

The claim object is `research/lit/gemini_app/intraday_edges_2026-12-07.md`. No account was created, no terms gate was accepted, and no trial was started. Findings are in `dr39_check.md`.

## 1. Liberty Street, "Treasury Trading at the Close"

| URL | Result | What it supported |
|---|---|---|
| https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/ | Rendered. Fetch cut after the bibliography (30,720 of 39,514 bytes). Article body was in the returned portion. | Dyer, Fleming and Shachar, Liberty Street Economics, 22 September 2026, DOI 10.59576/lse.20260922 (linked from the post; the DOI page was not fetched on its own). BrokerTec on-the-run notes and bonds. Month-end 15:55–16:05 share 11.6 percent in 2021 and 20.4 percent in 2025. All-day 16:00 share 2.5 percent (2021) and 3.5 percent (2025). Month-end 15:00 share 8.1 percent (2016) and 12.1 percent (2020). Bloomberg USD strike moved 3 p.m. to 4 p.m. on 14 January 2021. In 2025, month-end 15:45–16:15 is "more than one quarter" of daily activity. Volume shares, not a futures price. |
| https://www.callan.com/blog/bloomberg-barclays-pricing-time/ | Rendered. | Kyle Fekete, posted 16 March 2021. "On Jan. 14" the USD index close moved from 3 p.m. to 4 p.m. ET. Names the US Aggregate, Long Government/Credit, US High Yield and US TIPS. One afternoon example: on 26 February, 30-year yields "declined just over 7 basis points" between 15:00 and 16:00. Not a month-end rule. |
| https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879 | Failed. Direct fetch returned only "Just a moment...". | Soebhag, Verwijmeren and Martinetti, "Buying Duration." The 1.19 bp last-day figure and the 0.07 bp other-day figure in `dr39_check.md` are from a search rendering of the abstract, not from this fetch. The PDF was not opened. Sample years and the clock of the peak were not read. |

## 2. Weekly Treasury options

| URL | Result | What it supported |
|---|---|---|
| https://www.cmegroup.com/content/dam/cmegroup/notices/ser/2025/05/ser-9566.pdf | Rendered by pattern search. Spec tables in the text layer are scrambled. Termination lines are clean. | SER-9566, 20 May 2025. Tuesday and Thursday weekly Treasury options. "Effective Sunday, June 15, 2025 for trade date Monday, June 16, 2025." Termination "on Tuesday of the contract week at 2:00 p.m. Central Time," and the same clock on Thursday. Automatic exercise "with no allowance for contrary instruction." |
| https://www.cmegroup.com/articles/faqs/faq-new-treasury-options-for-each-day-of-the-week.html | First full fetch failed ("error sending request"). A later pattern search returned the expiration section. Rendered for that section. | Monday–Thursday weeklies cease at 2:00 p.m. CT. "Contrary instructions will not be allowed." Friday weeklies trade until 4:00 p.m. CT and allow contrary instructions. Example Tuesday expiries 17 June and 24 June 2025. No ZN return and no 13:30–15:00 hedge flow. |

## 3. Drift bursts

| URL | Result | What it supported |
|---|---|---|
| https://arxiv.org/html/2601.08974v2 | Rendered by pattern search of the HTML. | Christensen, Oomen and Renò, "The drift burst hypothesis." ZN, January 2012–December 2017, 1,542 days, clock 01:00–15:15 Chicago, test every five seconds. Table 3 counts at critical values 4.0 and 4.5: 105 and 46. Table 4, critical value 4.0, all events: n = 105, slope −0.25 (t −5.30), R² 21.3 percent, 65.7 percent reverse. Without the top decile (not a news filter): n = 95, slope −0.16 (t −3.09), 64.2 percent reverse. Critical value 4.5: slope −0.29 (t −3.89, n = 46) and −0.13 (t −1.76, n = 41) without the top decile. Volume asymmetry in the main text is E-mini S&P 500. The online appendix was not opened. The abs page and the journal PDF were not fetched. |

## 4. SOFR publication and quarter-ends

| URL | Result | What it supported |
|---|---|---|
| https://www.newyorkfed.org/markets/reference-rates/sofr | Rendered. | SOFR "at approximately 8:00 a.m. ET." Volume-weighted median of the previous business day's overnight Treasury repo. Links to the additional-information page. Does not itself state a 14:30 revision time. |
| https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html | Rendered. | Bostrom, Bowman, Rose and Xia, FEDS Notes, 6 June 2025, DOI 10.17016/2380-7172.3787 (the DOI was not fetched as a second page). SOFR minus ON RRP: +7 bp at end-March 2023; "as much as 25 basis points" at the following September and year-end; 2017 month-ends "regularly rose 5 to 10 basis points." Figure 1 windows are plus or minus two business days. December 2024 composition effect about 2 bp from sponsored lending. Daily cash rates. No SR1 price, no ZQ price, no session clock. |

## 5. Staff Report 1188

| URL | Result | What it supported |
|---|---|---|
| https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf | Rendered by pattern search. July 2026 text layer. The maturity header did not sit on the extracted line with the 2015–2024 row. | Fleming, Liu and Nguyen, Staff Report 1188. Stamp in this layer: March 2026, revised July 2026. Cash on-the-run 2-, 3-, 5-, 7-, 10- and 30-year. Body sample end 25 July 2024; Table 2 caption says 24 July 2024. Six-hour yield pressure "about 0.7 to 1.2 bps." Post-2015 "less than half the earlier magnitudes." 2015–2024 cells read in the paper's maturity order: 0.419***, 0.340*, 0.919***, 0.417*, 0.593*, 0.592. The phrase "0.3–0.9" is not printed. The 30-year cell has no star. Not futures. |

## 6. Dobrev, Schaumburg, Mixon and Tuzun

| URL | Result | What it supported |
|---|---|---|
| https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets/ | Rendered by pattern search. | Dobrev and Schaumburg, 19 August 2015. BrokerTec cash versus CME Treasury futures, October 2014. Peak at "+/-5 milliseconds." Futures lead cash at times, and cash leads futures at other times. No Eurodollar, no SOFR, no one-minute horizon. |
| https://www.federalreserve.gov/econres/feds/files/2018065pap.pdf | Partial. Pattern search returned the abstract and introduction, then cut off (about 20,000 characters). Later tables were not read. | Mixon and Tuzun, FEDS 2018-065, 21 September 2018, DOI 10.17016/FEDS.2018.065. Level discovery "most strongly linked to non-dealer order flow in the 10-year futures contract." Slope linked to "the 10-year futures and the 5-year cash market." Weekly dealer inventories. One passage: dealers "typically short Treasury exposure during the 2001–2013 period." Not STIR, and not a one-minute clock. |

## Named in the check from search extracts, not fetched as a page

These URLs are printed in `dr39_check.md`. No fetch and no pattern search was issued against them. Facts taken from the snippets are marked there as search extracts. They are not opened sources.

| URL | How it was seen | What it was allowed to support |
|---|---|---|
| https://www.nisa.com/wp-content/uploads/2021/05/What-a-Difference-An-Hour-Can-Make_NISA-Investment-Advisors-LLC.pdf | Link inside the 2026 Liberty Street post. Not opened. | Motive for the 4 p.m. strike, as the post describes it. No number was taken from the PDF. |
| https://www.cmegroup.com/education/articles-and-reports/hedging-weekend-event-risk.html | Search extract. | Monday and Wednesday weeklies, when the suite was Monday, Wednesday and Friday, expiring at 14:00 CT with no contrary instructions. Not a full page. |
| https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates | Search extract. The SOFR data page only links to it. | The check's sentence that a revision may be published at about 14:30. That sentence was not on the SOFR page that rendered. |
| https://www.financialresearch.gov/short-term-funding-monitor/datasets/fnyr/ | Search extract. The check says so. | Secured rates about 8 a.m. Eastern; unsecured rates, including EFFR, about 9 a.m. |
| https://www.cmegroup.com/education/articles-and-reports/understanding-sofr-futures.html | Search extract. | SR1:ZQ is one SR1 against one ZQ, quoted as SR1 price minus ZQ price. Contract design. No month-end return. |
| https://www.stirfutures.co.uk/?p=613 | Search extract. Dated in the check as 18 September 2025. | Hypothetical SR1 long versus ZQ short, −15 bp to −10 bp. No sample and no test. |
| https://www.newyorkfed.org/research/staff_reports/sr1188.html | Search listing only. Not fetched. | The listing's "revised October 2026" stamp. Cells in the check are from the July-stamped PDF, not from this HTML. |
| https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6447502 | Search listing of the landing page. Not fetched. | Same title as Staff Report 1188, and a July/October revision note. The SSRN PDF was not opened. |

A CME Interest Rates post on X dated 9 June 2026 is named in the check for a 0.25 spread increment from 15 June 2026. No status URL was opened, so that sentence is a search extract.

## Not opened, and not used as a number

- The Buying Duration PDF behind SSRN 7601879. A German relay (Absolut Research, 13 November 2026) restates 1.19 bp and adds a 2003–2024 sample. That sample is not used.
- Hartley and Schwarz on multi-day end-of-month Treasury returns. Not fetched in this pass.
- The arXiv abstract page `https://arxiv.org/abs/2601.08974`, the ScienceDirect record for DOI 10.1016/j.jeconom.2020.11.004, and the typeset *Journal of Econometrics* PDF. Numbers are from the HTML only.
- The drift-burst online appendix. No ZN volume split and no non-news filter were read.
- A Dobrev–Schaumburg longer draft and slides that mention 10-year cash against Eurodollar futures. Those figures were not opened.
- The 2025 *Journal of Fixed Income* version, DOI 10.3905/jfi.2025.1.212. Search abstract only. Not opened.
- No opened page prints a month-end 15:15–16:00 futures rise, a post-16:00 fade, Gemini's 0.6–1.4 bp, a ZN dealer-gamma move from 13:30 to 15:00, Gemini's 0.25–0.70 bp, an intraday SR1–ZQ result, Gemini's 0.25–0.60 bp, or a one-minute Eurodollar or SOFR lead into ZT or ZF.
