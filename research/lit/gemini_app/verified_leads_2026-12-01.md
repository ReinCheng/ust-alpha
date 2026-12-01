# Verification of Gemini's leads (Grok, 2026-12-01)

Grok (web search) checked the sources behind the leads in `alpha_ideas_2026-12-01.md`; brief `research/briefs/verify_gemini_leads.md`. Every claim below is Grok's reading of the sources it opened (URLs listed at the end).

I'll verify each citation against the papers themselves and pull the exact rules, sample windows, and statistics a desk would pre-register. Searching the six leads in parallel.

The papers exist. Next I will open the PDFs and check the claimed magnitudes, clocks, and t-statistics against the text.

The five named papers exist. Three of Gemini’s trading rules match the papers’ numbers, with the instrument or the clock wrong. Two rules attach the right paper to the wrong statistic. Nothing below is a published futures strategy with a post-2015 holdout.

## 1. Pre-refunding long-end drift

**Verdict: partly verified.** The cash-bond magnitudes are in the paper. The futures clock is not.

**Source opened:** Chen Wang and Kevin Zhao, “Pre-Refunding Announcement Gains in U.S. Treasurys,” draft 16 July 2025. First version 18 March 2024. PDF: https://chenwang.one/files/pretra.pdf. SSRN 4764295. Not a journal article. The author’s page says *Review of Financial Studies*, revise-and-resubmit; I did not open a journal version.

**What the paper actually tests.** Long cash Treasuries on the business day before each quarterly Treasury Refunding Announcement (TRA), four times a year, flat otherwise. Hand-collected TRAs, 1991–2023, 129 announcements (p. 12). The announcement itself is typically 15:00. The day of the TRA and the day after have insignificant coefficients (Section 4.1, regression (1)).

The intraday chart is not a futures rule. Figure 1 uses Tradeweb bid-ask midpoints on 10-year cash notes during New York hours, 07:30–17:00 ET, sample 2006–2023. The price rise starts shortly after the New York open and is largely done by the close. The x-axis is labeled from 08:00, but the tested window is 07:30–17:00. Treasury futures appear only as the underlying of an implied-volatility series.

**Effect, quoted.** Page 2: 10-year notes earn 12.6 bps on pre-TRA days, about 11% of their annual return on these four days. Thirty-year bonds earn 24.3 bps, “over 12 times their daily average on other days,” and those four days are “over 15% of the 30-year bond’s total annual return.” A long-only-on-these-days 30-year strategy “yields an annualized Sharpe ratio exceeding four.”

Table 2 (p. 13): 10-year 12.6 bps on pre-TRA days versus 1.8 bps on other days. Thirty-year 24.3 versus 1.9. Thirty-year standard deviation 84.4 bps on pre-TRA days versus 89.4 on other days. The regression increment, not the raw mean, is +10.8 bps at the 10-year and +22.3 bps at the 30-year, and the paper calls both statistically significant (p. 14). I could not read the t-statistics off the table grid. Page 18: an equal-weighted maturity book has a 27% annualized mean excess return, 6% standard deviation, Sharpe 4.65. With a 4 bp cost taken from Lou, Yan, and Zhang (2013), the paper says that Sharpe stays near 4. Those Sharpes are for a book that is invested four days a year.

**Post-2015.** No 2016–2023 column. The effect is larger later, inside samples that include the post-2015 years. Table 6: 30-year pre-TRA return 17.4 bps in 1991–2001 and 27.6 bps in 2002–2023; 10-year 6.5 then 15.5. Over 2004–2023, with day-of-week and end-of-month controls, the incremental pre-TRA return is about 13.5 bps (10-year) and 16.7 bps (30-year) (p. 22). Figure 1 is 2006–2023.

**Pre-register, if tested.** Instrument: TY and US (and WN) front contracts, not the cash note the paper uses. Entry: first New York print on the business day before the TRA, or 07:30 ET to match Figure 1. Exit: 17:00 ET the same day. Do not hold through the 15:00 announcement; the paper’s announcement-day coefficient is insignificant and there is no reversal. Fix the TRA calendar before looking at returns. About four events a year, so 2010–2025 is roughly 60 events. The paper’s own 2002–2023 and 2006–2023 windows already contain those years, so a 2010 start is not a clean holdout.

## 2. 60/40 rebalancing front-running

**Verdict: partly verified.** The next-day futures numbers match. “About 2 percentage points” and “AFA paper” do not.

**Source opened:** Campbell R. Harvey, Michele G. Mazzoleni, and Alessandro Melone, “The Unintended Consequences of Rebalancing,” NBER Working Paper 33554, March 2025. https://doi.org/10.3386/w33554. PDF read: https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf. SSRN 5172097. I found no AFA program line for it.

**Rule in the paper.** A simulated 60/40 book in S&P 500 futures and 10-year Treasury-note futures, nearest maturity. Sample 10 September 1997–17 March 2023 (Figure 1 caption). The signal on day t uses weights through t−1.

Two signals, not one trigger:

- Threshold: average of rebalancing signals for drifts δ from 0% to 2.5% in steps of 0.1% (equation (2)). Predictability fades above 2.5%. At δ = 2.5% the book rebalances about once a quarter. A single “about 2 percentage points” rule is not what they trade.
- Calendar: the weight gap predicts only near month-end. Figure 2: predictability peaks in the last four trading days. The gap still sets the sign. Month-end alone is not a long-bonds signal.

When equities are overweight, the predicted trade is short equity futures and long 10-year note futures the next day, and the reverse when equities are underweight.

**Effect, quoted.** Introduction, pp. 4–5: a one-standard-deviation Threshold signal cuts next-day equity futures by about 16 bps and raises bond futures by about 4 bps. The Calendar signal is about −17 bps in equities and +2 bps in bonds. The abstract rounds the equity effect to 17 bps. Both revert within about two weeks. A managed long-short book of S&P 500 futures against 10-year note futures “achieves a Sharpe ratio exceeding 1” over 1997–2023 (p. 5). A search extract of the paper’s Table 6, same sample dates as the figure I read, gives annualized excess return 10.20%, volatility 9.17%, Sharpe 1.11, and CAPM alpha 9.61% (standard error 1.77). I did not render that table page. CXO Advisory’s 20 February 2025 note on an earlier circulation reports gross Sharpe 1.08. The paper says the Sharpe net of the Harvey, Rattray, Van Hemert, et al. (2018) cost assumption stays close to 1. That sentence is from the same table extract, not from the pages I rendered.

**Post-2015.** The introduction says the predictive power “became significant in the early 2000s.” The full sample runs through March 2023. I did not find a post-2015-only row.

**Pre-register.** ES and ZN, nearest contract, signal at the prior close, hold the next cash session. Average the 0–2.5% thresholds on the development sample and freeze them. For the calendar leg, interact the weight gap with the last four sessions only. This is a daily, not a 1-minute, rule. One-minute bars can build the session return. The δ grid was chosen on the full sample; the paper’s own half-sample check still loses predictability above 2.5%, but a desk test should freeze the grid on development data.

## 3. Day versus night Treasury returns

**Verdict: partly verified.** The ZB numbers are real and are in the wrong companion paper. The UB number is the point estimate of an insignificant cell.

**Source opened:** Terrence Hendershott, Dmitry Livdan, and Dominik Rösch, “Asset pricing: A tale of night and day,” *Journal of Financial Economics* 138(3), December 2020, 635–662. DOI 10.1016/j.jfineco.2020.06.006. PDF: https://faculty.haas.berkeley.edu/hender/CAPMday-night.pdf.

Grace Xing Hu, Zhao Jin, and Jun Pan, “The Stock-Bond Correlation: A Tale of Two Days in the U.S. Treasury Market,” is a different paper (SSRN 4346625, first draft 3 February 2023; a 5 September 2025 draft is at https://en.saif.sjtu.edu.cn/junpan/Correlation.pdf). It does not report day-versus-night futures means.

**Rule the Hendershott paper supports.** It does not backtest “long the day, flat overnight.” It splits front-month Treasury-futures returns into day and night, Thomson Reuters Tick History, 1996–2013, winsorized at 1% and 99% (Table 12 and Table A.2). For stocks, day is open-to-close and night is close-to-open. I did not find a separate clock stated for the futures split in the pages extracted. Equity hours and the old CBOT pit (08:20–15:00 ET) are different, so the clock has to be fixed before any replication.

**Effect, from the table extract of the PDF.** Table A.2, Panel A, “Long” front month, which is the 30-year bond: day +0.012% (t = 2.01), night −0.003% (t = −0.35). That is ZB day +1.2 bps and night −0.3 bps. “Ultralong” front month: day +0.033% (t = 1.48), night −0.011% (t = −0.49). That is UB day +3.3 bps, and it is not significant. The second-front ultralong cell is +0.175% (t = 3.46); the Ultra Bond listed in January 2010, so that cell is a short, thin sample and should not be traded on. Table 12, 5-year front month: day +0.010% (t = 3.59), night −0.006% (t = −1.67). Ten-year front month: day +0.009%, marked significant at 5%, night −0.001% and not marked significant. The 10-year t-statistics were cut off in the extract.

**Hu, Jin, and Pan do not support this rule.** Their “two days” are same-day regimes of the 5-minute S&P–10-year correlation. A March 2025 conference draft (https://users.nber.org/~confer/conf_papers/2187/f218798/f218798.pdf) reports, on bottom-quintile “bond safety” days, stocks −36.20 bps (t = −8.04) and the 10-year Treasury +13.60 bps, and on top-quintile “bond risk” days a Treasury return of −6.05 bps against a full-sample average of +1.52 bps. The sort uses that day’s own 5-minute returns, so it is not a signal known at the open.

**Post-2015.** None in Hendershott, Livdan, and Rösch. Their futures sample ends in 2013. Ultra Bond history inside that sample is about 2010–2013.

**Pre-register.** ZN, ZB, and UB, front month. Define day before touching the data. Two clocks worth writing down separately: equity 09:30–16:00 ET, and the historical pit 08:20–15:00 ET. Flat outside that window. The paper’s evidence is an average return, not a conditional signal. Anything from 2014 on is outside their sample. UB before 2010 does not exist.

## 4. Pre-FOMC day −1 drift

**Verdict: partly verified.** The drift is real. The −0.71 bps figure is the wrong draft and the wrong yield.

**Source opened:** Jun Pan and Qing Peng, “The Pre-FOMC Drift and the Secular Decline in Long-Term Interest Rates,” current draft 2 July 2025 (first draft 31 May 2023). PDF: https://www.cuhk.edu.hk/fin/event/CUHK-RAPS-RCFS-Conference2025/CUHK-RAPS-040.pdf. SSRN 4764451, later retitled “The Pre-FOMC Drift in Long-Term Treasury Bonds.” Not a journal article in what I opened. Author order on the draft is Pan and Peng; SSRN often lists Peng first.

**Rule.** Positive returns on long-term Treasuries on the day before a scheduled FOMC announcement. The window is the 24 hours ending at the close of that day: close of day −2 to close of day −1 (p. 2). That day is the first day of the two-day meeting. This is earlier than the equity pre-FOMC window in Lucca and Moench (2015), which is the 24 hours before the announcement itself. Macro attention scales the size. It is not the baseline.

**Effect in the draft I opened.** Abstract and p. 2: the 10-year zero-coupon yield falls 0.81 bps on that day, against a full-sample average of −0.05 bps. Footnote 2: 0.81 bps, t = 2.42. The 10-year term premium (Adrian, Crump, and Moench) falls 0.65 bps, t = 2.05. The 2-year yield falls an insignificant 0.37 bps. The 3-month-ahead fed-funds futures rate rises 0.33 bps. Abstract: conditional on above-median unemployment Macro Attention Index (Fisher, Martineau, and Sheng, 2022), the 10-year decline rises to 1.61 bps. Cumulative pre-FOMC yield change from June 1989 through December 2022 is −2.96% (p. 2). An earlier draft of 24 July 2024, and the December 2024 Cavalcade slides, report a constant-maturity 10-year change of −0.71 bps with t = −2.18, on 226 scheduled meetings from September 1994 to December 2022. Gemini’s “−0.71 bps, t = 2.2, zero-coupon, 1994–2022” mixes that constant-maturity cell with the zero-coupon label. The July 2025 zero-coupon number is −0.81, t = 2.42.

**Post-2015.** Not split out in the pages I read. The full sample runs through 2022 and therefore includes those years. Kurov, Wolfe, and Gilbert’s result that the equity pre-FOMC drift faded after 2015 is about stocks, not this bond window.

**Pre-register.** Long TY, US, or WN from the close two sessions before the scheduled FOMC to the close on the day before the statement. Unconditional first. The unemployment-MAI split is a second, pre-declared cut, frozen at the development median. Do not use the announcement-day window. That is a different, insignificant bond result in this paper.

## 5. Overnight US–foreign 10-year spread

**Verdict: misrepresented.** The paper and the authors are real. The overnight-to-US-day rule and the two cited betas are not what it estimates.

**Source opened:** Don H. Kim and Marcelo Ochoa, “International Yield Spillovers,” Finance and Economics Discussion Series 2021-001, 11 January 2021 (draft dated 11 December 2020). DOI 10.17016/FEDS.2021.001. PDF: https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf. SSRN 3865403. Published as *Journal of Financial and Quantitative Analysis* 58(8), December 2023, 3613–3643, online 14 December 2022. I read the FEDS text, not the journal typeset.

**What they estimate.** Weekly, January 2000–December 2019. The predictor is the level of the US 10-year zero-coupon yield minus a GDP-weighted average of German, Japanese, and UK 10-year zero-coupon yields. Weights use GDP lagged two quarters. Average weights: Japan 0.45, Germany 0.32, UK 0.23 (p. 20). A wider spread predicts a later decline in the US 10-year, and that predictability sits in the weekly yield change outside US macro and policy announcement windows, not inside them (Table 4, Panels B and C, pp. 23–24). It is not “the spread widened overnight, so sell the US yield during today’s US day.”

They do use overnight yield changes, defined as the move from 17:00 to 08:00 ET, cumulated over the week, as a variance proxy for foreign news (footnote 28, p. 25). High overnight variance makes the weekly predictive coefficient more negative (Table 6). Separately, they build synchronized daily yield changes from 10-year Treasury, Bund, and gilt futures, 12:00 ET to 12:00 ET, January 2010–August 2017, and estimate that foreign shocks account for 20–25% of daily US 10-year variance in that window (pp. 18–19).

**Numbers I could read.** Table 4, Panel A, column 1: coefficient −1.67. A 100 bp wider spread predicts a 1.7 bp decline in the US 10-year over the next week. A one-standard-deviation widening, about 50 bp, maps to about 36 bp over the next year (p. 23). With the usual bond predictors, the weekly coefficient is about −3.62 (p. 23). Equation (24), p. 27, 10-year zero-coupon yield: β = −4.31, t = −3.60, R² = 1.7%. Domestic-news share of 10-year variance falls from about 30% in 1992–1996 to 8% in 2015–2019 (p. 4 of the introduction in the search extract of the same PDF).

I did not find a non-announcement beta of −3.50 (t = −4.24) or a one-week beta of 20.83 (t = 4.68). The weekly magnitudes in the prose are a few basis points per 100 bp of spread, not 20 bp. A 20.83 coefficient would have to be a different object, and I will not assign it to a table I did not read.

**Post-2015.** The predictive sample ends December 2019, so 2015–2019 is inside it, not reported alone. The 2010–2017 futures variance split and the 2015–2019 news-share figure are the explicit late-sample results.

**Pre-register.** Do not code Gemini’s overnight-widening rule as a replication. The paper’s test is weekly: spread at t, US 10-year change over t to t+1 week, and the same change with announcement windows removed. Futures can supply the 12:00-to-12:00 daily change they use for 2010–2017. That is a variance decomposition, not a day-trade.

## 6. Buybacks (2024–2026) and the refunding print

**Verdict: no one-day or intraday futures rule is established.** The price evidence is in off-the-run cash, and it is small. The refunding move that is large is the day before the announcement, which is lead 1, not the 15:00 print.

**2024– program, cash microstructure.** Jing Zhou, “Testing the Liquidity Support Effects of the U.S. Treasury Buyback Program,” IMF Working Paper 2025/088, May 2025. DOI 10.5089/9798229008099.001. https://www.imf.org/-/media/files/publications/wp/2025/english/wpiea2025088-print-pdf.pdf. Liquidity-support buybacks began in May 2024. The operation-day list is released the prior day; offers are taken that afternoon (Figure 1). Being listed raises relative bid and ask prices by about 9 cents; being purchased adds about 4 cents (Table 10, as extracted from the IMF eLibrary text). Bid-ask spreads narrow by a few tenths of a basis point, more at the front end. The on-the-run yield coefficient in that table, about −0.05 bp, is a control, not the treatment. These are cents on off-the-run CUSIPs, not a TY or US futures impulse large enough to clear a tick after costs.

**Official size, no return regression.** Treasury Office of Debt Management, “Buyback Program Update as of September 2025”: 85 operations from 29 May 2024 to 24 September 2025, more than $1 trillion offered, $228.3 billion par purchased. https://www.newyorkfed.org/medialibrary/microsites/tmpg/files/ODM_Treasury_Buyback_1025.pdf. Dealer feedback in the Q3 2024 supplement was that the cumulative liquidity effect was hard to see because the early operations were small. https://home.treasury.gov/system/files/221/TreasurySupplementalQ32024.pdf.

**The old program is not this program.** Connolly and Struby, “Treasury buybacks, the Federal Reserve’s portfolio, and changes in local supply,” *Journal of Banking & Finance* 168, November 2024, 107286. DOI 10.1016/j.jbankfin.2024.107286. That paper is the 2000–2002 buybacks. Prices of purchased and near-substitute bonds rose on settlement dates. Their projection for the new program is “on the order of a third of a basis point” per quarter. I am not using their 95 bp stock-effect sentence as a 2024–2026 trading number. It describes a different program, and the abstract’s yield sign needs the paper’s own table before anyone trades it.

**The refunding announcement print.** Wang and Zhao, Section 4.1: the coefficient on the TRA day itself is insignificant at every maturity, and the pre-TRA gain does not reverse at 15:00. Reuters, 30 July 2025, describes one refunding day on which the long end rallied briefly and then finished with yields higher, alongside a strong GDP print. That is one day, not a study. https://www.reuters.com/business/us-treasury-keeps-notes-bonds-auction-sizes-steady-increases-debt-buybacks-2025-07-30/.

**What is worth pre-registering.** Two separate events. Refunding: the pre-TRA day from lead 1, not the announcement minute. Buybacks: the list-release close to the operation-day close, in the sector futures that match the bucket (TU/FV/TY/US/WN), with the maximum size known from the quarterly schedule. Zhou’s cash evidence says the list, not the fill, is the larger price event, and that the price change is cents. A futures test can be run. I did not find a paper that has already shown a tradable intraday futures effect.

## Summary

| Lead | Verdict | Real source | Rule as written in the source | Effect, t | Post-2015 evidence | 1-minute CME futures since 2010 |
|---|---|---|---|---|---|---|
| 1. Pre-TRA | Partly verified | Wang and Zhao, draft 16 Jul 2025, SSRN 4764295 | Long cash Treasuries the business day before the quarterly TRA. Intraday window 07:30–17:00 ET, Tradeweb mids, not futures | 10y 12.6 bps, 30y 24.3 bps, 1991–2023, 129 events. Regression increments +10.8 and +22.3 bps, called significant; t not read off the grid. 30y Sharpe stated as above 4; equal-weight Sharpe 4.65 | Larger in 2002–2023 (30y 27.6 bps, 10y 15.5) and visible in the 2006–2023 intraday figure. No 2016-only column | Yes, as a translation into TY/US/WN. About four days a year. Not a clean holdout |
| 2. 60/40 | Partly verified | Harvey, Mazzoleni, and Melone, NBER 33554, Mar 2025 | Next-day ES vs ZN. Threshold = average of 0–2.5% drifts. Calendar gap only in the last four sessions | 1 sd Threshold: equities −16 bps, notes +4 bps. Calendar: −17 and +2. Sharpe “exceeding 1,” 1997-09-10 to 2023-03-17. Table extract: Sharpe 1.11 | Inside the sample through Mar 2023. No post-2015 row found. Power “significant from the early 2000s” | Yes. Daily is enough. Freeze the threshold grid on development data |
| 3. Day vs night | Partly verified | Hendershott, Livdan, and Rösch, JFE 2020. Hu, Jin, and Pan is a different paper | Average day return vs night return, front-month futures, 1996–2013. Not a tested strategy | ZB day +1.2 bps (t = 2.01), night −0.3 (t = −0.35). UB day +3.3 bps (t = 1.48), not significant. 5y day +1.0 bp (t = 3.59) | None. Sample ends 2013. UB only from 2010 | Yes for ZN/ZB/UB, and 2014 onward is outside their sample. Fix the day clock first |
| 4. Pre-FOMC day −1 | Partly verified | Pan and Peng, draft 2 Jul 2025, SSRN 4764451 | Close of day −2 to close of day −1 before scheduled FOMC. Cash zero-coupon yield | July 2025 draft: 10y zero-coupon −0.81 bps, t = 2.42. Term premium −0.65, t = 2.05. Above-median unemployment MAI: −1.61 bps. Gemini’s −0.71 is an earlier constant-maturity cell | Included through 2022. No post-2015 split found | Yes, daily TY/US/WN. One-minute bars are optional |
| 5. US–foreign spread | Misrepresented | Kim and Ochoa, FEDS 2021-001; JFQA 2023 | Weekly US 10y minus GDP-weighted Germany/Japan/UK 10y predicts next week’s US yield change, outside announcement windows | −1.67 bp per 100 bp of spread next week; about −3.62 with controls; zero-coupon β = −4.31 (t = −3.60). The −3.50 (t = −4.24) and 20.83 (t = 4.68) cells were not in the pages read | 2015–2019 is inside the weekly sample. Foreign share of daily variance 20–25% in 2010–2017 futures | No for the overnight-then-US-day rule, which is not the paper’s. Yes for their 12:00–12:00 futures change, 2010–2017 |
| 6. Buybacks and refunding print | Not a futures rule | Zhou, IMF WP/25/88 (May 2025); Wang and Zhao on the TRA day; ODM Sept 2025 | List day to operation day, off-the-run cash. TRA-day coefficient is insignificant | Listed bonds: about +9 cents on bid and ask. Purchased: about +4 cents more. Spreads a few tenths of a bp. Refunding print: no significant same-day cash return in Wang and Zhao | This is the 2024–2026 program | A futures test can be written. No paper yet shows an intraday CME effect that survives a tick |

## URLs opened

Fetched and read:

- https://chenwang.one/files/pretra.pdf
- https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf
- https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf
- https://faculty.haas.berkeley.edu/hender/CAPMday-night.pdf
- https://www.cuhk.edu.hk/fin/event/CUHK-RAPS-RCFS-Conference2025/CUHK-RAPS-040.pdf

Used from search extracts, not downloaded in full:

- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295
- https://chenwang.one/publication/pretra/
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5172097
- https://www.nber.org/papers/w33554
- https://www.cxoadvisory.com/calendar-effects/exploiting-predictable-institutional-portfolio-rebalancing/
- https://www.sciencedirect.com/science/article/pii/S0304405X20301732
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4346625
- https://en.saif.sjtu.edu.cn/junpan/Correlation.pdf
- https://users.nber.org/~confer/conf_papers/2187/f218798/f218798.pdf
- https://en.saif.sjtu.edu.cn/junpan/slide_FOMC_CUHK.pdf
- https://en.saif.sjtu.edu.cn/junpan/slide_FOMC_CAP.pdf
- https://users.nber.org/~confer/conf_papers/2099/f209930/f209930.pdf
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764451
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3865403
- https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/international-yield-spillovers/4770A84FF0F8E4AC20D32BE15E21C4B7
- https://www.imf.org/-/media/files/publications/wp/2025/english/wpiea2025088-print-pdf.pdf
- https://www.elibrary.imf.org/view/journals/001/2025/088/article-A001-en.xml
- https://www.newyorkfed.org/medialibrary/microsites/tmpg/files/ODM_Treasury_Buyback_1025.pdf
- https://home.treasury.gov/system/files/221/TreasurySupplementalQ32024.pdf
- https://www.sciencedirect.com/science/article/abs/pii/S0378426624002000
- https://www.reuters.com/business/us-treasury-keeps-notes-bonds-auction-sizes-steady-increases-debt-buybacks-2025-07-30/

The Harvey Sharpe of 1.11 and the Zhou 9-cent and 4-cent price effects are from search extracts of those papers, not from table pages I rendered. Everywhere else, the number is from a page or table extract of a file I opened.
