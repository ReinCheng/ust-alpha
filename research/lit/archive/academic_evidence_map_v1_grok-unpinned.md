> ARCHIVED: produced below the model-floor policy (v1). Superseded by the v2 file in research/lit/.

> Source: Grok worker run runs/20261127-211250_lit-academic. Status: worker output, spot-checked by Claude on 2026-11-27 (arXiv 2601.23172, BIS r_qt2512y, NY Fed SR1188, Liberty Street 2024-09 verified to exist; SSRN 7601879 not verifiable by automated fetch). Treat effect sizes as claims until read in full.

I'll build this from primary sources: academic papers and central-bank notes, with effect sizes only where the text actually states them. First I'll scan the repo for existing research context, then search the nine mechanisms in parallel.

The literature supports a small set of 5–30 minute Treasury-futures signals. Most of the famous order-flow results are daily and contemporaneous. Cash-versus-futures leadership is a few milliseconds, and the headline surprise is in the price inside about a minute. What can still clear a futures spread is settlement-window momentum, the month-end duration bid, the auction-day inverted V, and post-news order flow when the book is thin.

Reading labels below: **Full** means the note or the relevant PDF text was read through. **Partial** means abstract plus results sections or tables. **Snippet** means abstract or a secondary extract only. Numbers appear only where the source states them.

## What the horizon filter does

A 5–30 minute futures book cares about a lead, not a contemporaneous regression. Three results kill otherwise attractive stories.

- The cash-futures lead is about 5 milliseconds in both directions, the microwave lag between BrokerTec in Secaucus and CME in Aurora. It is still a millisecond lag in Treasury and equity cash-futures data from 2010–2024 (Dobrev and Schaumburg, Liberty Street Economics, 19 August 2015; Dobrev and Schaumburg, GWU working paper 2026-011). There is no slow “futures will catch up to cash” trade.
- Scheduled news is in the price within about one minute (Balduzzi, Elton, and Green, 2001). On the two largest payroll surprises in the Beechey and Wright (2008) sample, the 10-year move was done inside ten minutes. A 5–30 minute rule that simply follows the headline is late.
- Lucca and Moench (2015) find the pre-FOMC equity drift and explicitly find no such effect in US Treasuries or money-market futures. Indriawan, Jiao, and Tse (2021) also find no pre-FOMC drift in long-term US or German bond futures.

Cost yardstick, desk arithmetic, not a paper: the 10-year note future (TY) ticks in halves of 1/32, $15.625 a contract. One tick is a fraction of a yield basis point. A signal under roughly half a basis point has to be traded passively or only when depth is good. A one-basis-point move with a single round trip can survive.

## 1. Order flow and book imbalance

### Brandt and Kavajecz (2004). Partial (opening pages of the Journal of Finance PDF)

Michael W. Brandt and Kenneth A. Kavajecz, 2004, “Price Discovery in the U.S. Treasury Market: The Impact of Orderflow and Liquidity on the Yield Curve,” *Journal of Finance* 59(6), 2623–2654. https://doi.org/10.1111/j.1540-6261.2004.00711.x

GovPX interdealer cash, daily net order flow, on-the-run curve. Horizon is the day, and the impact is still there two weeks later. On days without major macro announcements, order-flow imbalance accounts for up to 26% of day-to-day yield variation. A one-standard-deviation excess of buying (selling) moves yields down (up) by more than 2.5 basis points, about half the standard deviation of daily yield changes. In low liquidity the same shock is more than 3.3 basis points, adjusted R² up to 26%. They reject an inventory-premium interpretation at that horizon.

**Signal:** on non-announcement days, do not fade signed cash flow inside the hour and expect a snap-back. The paper does not estimate a 5–30 minute forecast. Low depth raises the weight on flow.

### Green (2004). Snippet (abstract)

T. Clifton Green, 2004, “Economic News and the Impact of Trading on Bond Prices,” *Journal of Finance* 59(3), 1201–1233. https://doi.org/10.1111/j.1540-6261.2004.00660.x

GovPX around macro releases. The informational role of trading rises after announcements, more so when the initial price impact is large, the surprise is large, and the public signal is less precise. Horizon is intraday. I did not recover the regression window or coefficients from the abstract.

**Signal:** after a large tier-1 surprise, trade with post-print signed flow rather than fading the print. Treat the coefficient as unknown until re-estimated on CME.

### Pasquariello and Vega (2007). Partial (working-paper PDF result paragraph; published abstract)

Paolo Pasquariello and Clara Vega, 2007, “Informed and Strategic Order Flow in the Bond Markets,” *Review of Financial Studies* 20(6), 1975–2019. https://doi.org/10.1093/rfs/hhm034. Working-paper text: https://webuser.bus.umich.edu/ppasquar/pasquavega.pdf

Daily 2-year, 5-year, and 10-year yields, GovPX order flow, real-time macro news. Unanticipated order flow has a permanent impact on announcement and non-announcement days. A one-standard-deviation abnormal-flow shock cuts yields by 7.19, 10.04, and 6.84 basis points (2y, 5y, 10y) on high forecast-dispersion days, versus 4.08, 4.07, and 2.86 on low-dispersion days. Adjusted R² of daily 5-year yield changes on unanticipated flow is 41.38% when dispersion is high and 9.65% when it is low.

**Signal:** raise the weight on flow, and lower the weight on the headline, when the cross-section of economist forecasts is wide. These basis-point numbers are daily and contemporaneous. They are not a 15-minute forecast.

A companion paper, Pasquariello and Vega, “Strategic Order Flow in the On-the-Run and Off-the-Run Bond Markets” (SSRN, 5 February 2007, https://papers.ssrn.com/sol3/papers.cfm?abstract_id=936650), is daily and finds significant off-the-run versus on-the-run spread differentials, not significant yield differentials once duration, convexity, and repo are controlled. Snippet only. Not a futures-return signal.

### Menkveld, Sarkar, and van der Wel (2012). Partial (2007–08 working papers; 2012 abstract)

Albert J. Menkveld, Asani Sarkar, and Michel van der Wel, 2012, “Customer Order Flow, Intermediaries, and Discovery of the Equilibrium Risk-Free Rate,” *Journal of Financial and Quantitative Analysis* 47(4), 821–849. https://doi.org/10.1017/S0022109012000245

30-year Treasury futures, electronic and open-outcry, customer versus own-account flow around macro announcements. The published abstract: prices reflect part of the announcement immediately, and intermediaries use customer flow afterward to find the rest. The 2007 Tinbergen abstract says that, in the 15 minutes after the news, customer orders account for one-third of the effect relative to the instantaneous move. The June 2008 CFS working paper, after removing feedback trading, puts the customer-flow share at one-fourth of the explained rate change. Informativeness is strongest when analyst forecasts are most dispersed. Dual traders’ own-account trades are more profitable in the first 15 minutes, when customer flow is most informative.

**Signal:** in the 15 minutes after a tier-1 print, follow aggressive flow that looks like customer demand, especially on high-dispersion days. A modern book that sees only the aggressor flag has a proxy, not the pit’s customer flag. This is the cleanest published order-flow result at the target horizon.

### Fleming, Mizrach, and Nguyen (2018). Partial (NY Fed blog, staff-report appendix table, journal highlights)

Michael J. Fleming, Bruce Mizrach, and Giang Nguyen, 2018, “The Microstructure of a U.S. Treasury ECN: The BrokerTec Platform,” *Journal of Financial Markets* 40, 2–22. Staff Report 381, revised March 2017: https://www.newyorkfed.org/research/staff_reports/sr381.html. Blog: https://libertystreeteconomics.newyorkfed.org/2018/12/price-impact-of-trades-and-limit-orders-in-the-us-treasury-securities-market/

BrokerTec on-the-run 2y through 30y, 2010–2011, trade-by-trade VAR(5). Limit orders and trades both move price. Limit-order submissions have a price impact about 4–11% higher than cancellations. Limit orders contribute more to the variance of efficient-price updates than trades, because they vary more. Trades and limit orders are more informative in the 60 minutes after FOMC and after employment, retail sales, GDP, CPI, and PPI than in the same window on other days, and more informative after the release than before it.

Appendix price impacts, in 256ths of a percent of par, per the regression scaling in the appendix (a $100 million market buy in the 5-year raises the price by just over 2/256, a bit more than one cash tick): 5-year buy-trade coefficient 0.0248 and sell −0.0244; 10-year about 0.059. Best-five bid and ask limit-order coefficients are smaller but significant (5-year bid 0.0145, ask −0.0151). A one-standard-deviation trade-flow shock moves price permanently by about 0.2–0.3 standard deviations of the trade-to-trade price change (journal text via ResearchGate extract).

**Signal:** use multi-level book changes, not only signed trades. Add at the touch predicts the same direction as a trade. Raise both coefficients in the hour after FOMC and the 8:30 releases. This is a permanent-impact VAR, not a 5–30 minute R².

### Fleming and Nguyen (2019). Snippet (staff-report abstract)

Michael J. Fleming and Giang Nguyen, 2019, “Price and Size Discovery in Financial Markets: Evidence from the U.S. Treasury Securities Market,” *Review of Asset Pricing Studies* 9(2), 256–295. Staff Report 624: https://www.newyorkfed.org/research/staff_reports/sr624.html

BrokerTec workups. Workup order-flow shocks explain 6–8% of benchmark-note return variation and, across maturities, 10% of the variation in the yield-curve level factor. Client information shows up in workup trades. Public-announcement information shows up in lit (pre-workup) trades.

**Signal:** only if the desk sees workup prints. Lit flow after a number is public-information processing. Workup flow is more likely hidden client interest. Not a forecast from the futures tape alone.

### Dobrev, Liu, Kim, and Rodriguez (2025). Full (FEDS Note text)

Dobrislav Dobrev, Edith Liu, Joon Kim, and Marius Rodriguez, 3 November 2025, “Order Flow Imbalances and Amplification of Price Movements: Evidence from U.S. Treasury Markets,” FEDS Notes. https://doi.org/10.17016/2380-7172.3954

BrokerTec on-the-run cash and CME 10-year futures, 7:00–17:00 ET, March–April 2025, with a depth-volatility history from January 2010. This is a case study, not a regression. On 7 April 2025, just after 10:10, cumulative 10-year futures trade imbalance exceeded $2 billion of selling and then faded over about ten minutes. The 9 April window had a similar volume spike (about ten times the prior-month same-time-of-day average, comparable to 15 October 2014) and a similar depth collapse, but the cumulative imbalance was about two to three times smaller and the price move was much smaller. Futures volume systematically exceeded cash volume. The 31 March 2025 month-end and quarter-end volume spike, with normal depth, did not produce a large yield move.

**Signal:** in a 5–15 minute window, trade with a large one-sided futures imbalance only when depth is already impaired. The same volume with two-sided flow, or with normal depth, is not a trend. Sample is two stress windows. Use it as a state switch, not as a backtested Sharpe.

## 2. Futures versus cash, and which tenor leads

### Mizrach and Neely (2008). Partial (abstract and introduction)

Bruce Mizrach and Christopher J. Neely, 2008, “Information shares in the US Treasury market,” *Journal of Banking & Finance* 32(7), 1221–1233. https://doi.org/10.1016/j.jbankfin.2007.10.007. Working paper: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=928501

GovPX cash versus CME futures, high-frequency returns. I did not confirm the sampling interval in the pages read. From 1999, 5-year and 10-year GovPX information shares typically fail to reach 50%. The 2-year cash share is higher and also falls after 1998. The working-paper abstract: the lower-bound information share of 30-year futures typically exceeds 50% from 1998. Relative bid-ask spreads, trade counts, and realized volatility explain up to 21% of daily information shares. On roughly one quarter of public-information releases the futures share rises, but announcements rarely matter once liquidity is controlled. In a five-market system the 30-year future and the 5-year cash market dominate price discovery.

**Signal:** put the level signal on futures, especially the long end. Give the 5-year cash market a role in slope. Re-estimate. GovPX is the pre-BrokerTec market.

### Brandt, Kavajecz, and Underwood (2007). Partial (archived working-paper extract)

Michael W. Brandt, Kenneth A. Kavajecz, and Shane E. Underwood, 2007, “Price Discovery in the Treasury Futures Market,” *Journal of Futures Markets* 27(11), 1021–1051. https://doi.org/10.1002/fut.20275

Daily cash and futures prices and net order flow. Own-market order flow moves both markets, and the result survives controlling for the other market’s flow. Local (pit market-maker) flow has almost no impact on daily returns. Exchange-member and retail-customer flow does. Repo specialness shifts discovery toward futures because the cash bond is expensive to trade.

**Signal:** when the CTD is on special, trust futures flow more than cash flow. Daily sample, pit-era trader types. The customer-versus-local split is the ancestor of Menkveld, Sarkar, and van der Wel.

### Mixon and Tuzun (2018 / 2025). Partial (CFTC PDF abstract and opening findings)

Scott Mixon and Tugkan Tuzun, September 2018, “Price Pressure and Price Discovery in the Term Structure of Interest Rates,” FEDS Working Paper 2018-65. https://www.cftc.gov/sites/default/files/2019-03/201809%20Mixon%20Tuzun%20-%20ada.pdf. Published *Journal of Fixed Income*, 8 August 2025, https://doi.org/10.3905/jfi.2025.1.212 (published abstract only).

A term-structure model splits yield changes into a near-permanent order-flow piece and a transitory dealer-inventory piece. Net long dealer inventories go with higher yields. Cash inventory presses yields more than futures inventory. Dealers’ typical short Treasury exposure over 2001–2013 lined up with a 10-year yield about 5 basis points lower on average. Price discovery in the level is most strongly tied to non-dealer order flow in the 10-year futures. Slope discovery is tied to 10-year futures and to 5-year cash.

**Signal:** for a curve book, take the level from TY aggressor flow and the slope residual from 5-year cash versus TY. Fade the inventory piece. Follow the order-flow piece. The inventory result is not estimated at 5–30 minutes.

### Dobrev and Schaumburg (2015, 2016, 2026). Partial

Dobrislav Dobrev and Ernst Schaumburg, 19 August 2015, “High-Frequency Cross-Market Trading in U.S. Treasury Markets,” Liberty Street Economics. https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets/

Same authors, 17 February 2016, “High-Frequency Cross-Market Trading and Market Volatility.” https://libertystreeteconomics.newyorkfed.org/2016/02/high-frequency-cross-market-trading-and-market-volatility/

Same authors, “High-Frequency Cross-Market Trading: Model-Free Measurement and Testable Implications,” GWU working paper 2026-011. https://ideas.repec.org/p/gwc/wpaper/2026-011.html (abstract).

Millisecond trades, BrokerTec notes and CME futures, and a 5-year versus 10-year comparison. Cash and futures each lead the other at about ±5 milliseconds. The 5s–10s cash pair trades almost simultaneously (spike at zero lag, on the order of the 0.2 millisecond matching-engine latency). The 5s–10s futures pair is simultaneous but more diffuse. Equity cash-futures activity is asymmetric: S&P futures lead cash. The 2010–2024 paper finds the same microwave-lag spike, stronger in stress and after FOMC, and does not reject independence at distant lags.

**Signal:** none at 5–30 minutes. Use the result as an execution rule. Hedge in the market that is already printing, and do not carry a cash-futures lead as alpha.

### Upper and Werner (2002). Snippet. German Bund, not US

Christian Upper and Thomas Werner, 2002, “Tail Wags Dog? Time-Varying Information Shares in the Bund Market,” Bundesbank discussion paper. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=379400

Bund futures versus cash bonds in 1998. In calm periods the cash bonds contribute 19–33% of efficient-price variation. In the two weeks after the LTCM recapitalization the cash share fell to about zero.

**Signal:** in stress, assume US futures will also take more of the discovery. Analogy only.

## 3. Macro announcements

### Fleming and Remolona (1999). Snippet (abstract)

Michael J. Fleming and Eli M. Remolona, 1999, “Price Formation and Liquidity in the U.S. Treasury Market: The Response to Public Information,” *Journal of Finance* 54(5), 1901–1915. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=152709

GovPX. Two stages. First, a sharp, nearly instantaneous price change with trading volume falling and the spread blowing out. The price does not need a trade. Second, volume surges, volatility stays high, and spreads stay moderately wide while traders work off private disagreements.

**Signal:** the directional jump is the first stage. The 5–30 minute trade is the second stage, and only if post-print flow agrees. Do not pay the announcement spread to chase the headline.

### Balduzzi, Elton, and Green (2001). Snippet (abstract)

Pierluigi Balduzzi, Edwin J. Elton, and T. Clifton Green, 2001, “Economic News and Bond Prices: Evidence from the U.S. Treasury Market,” *Journal of Financial and Quantitative Analysis* 36(4), 523–543. https://doi.org/10.2307/2676223

Intraday interdealer bills, 2-year, 10-year, and 30-year. Seventeen releases move at least one maturity, and the maturity pattern differs. Adjustment generally occurs within one minute. Volatility and volume stay elevated. Spreads widen at the release and are back to normal in five to fifteen minutes. I did not read the surprise coefficients.

**Signal:** no standalone 5–30 minute continuation of the surprise. A practical rule is to avoid crossing the spread in the first minute. Spreads are usable again inside 5–15 minutes, which is when a flow-based entry is cheaper.

### Beechey and Wright (2008). Partial (FEDS PDF extract)

Meredith J. Beechey and Jonathan H. Wright, 2008, “The High-Frequency Impact of News on Long-Term Yields and Forward Rates: Is It Real?,” Finance and Economics Discussion Series 2008-39. https://www.federalreserve.gov/pubs/feds/2008/200839/200839pap.pdf

Five-minute nominal and TIPS yields. On 2 April 2004 (payrolls 208,000 above survey) and 6 August 2004 (193,000 below), the 10-year jump was finished within ten minutes. TIPS yields moved as fast as nominal yields in the five-minute data. Real-activity news hits real rates much more than inflation compensation. A payroll surprise is the example they give.

**Signal:** by ten minutes the level has moved. A 15–30 minute trade needs a different predictor than the surprise itself.

### Andersen, Bollerslev, Diebold, and Vega (2007). Partial (IFDP HTML)

Torben G. Andersen, Tim Bollerslev, Francis X. Diebold, and Clara Vega, 2007, “Real-time price discovery in global stock, bond and foreign exchange markets,” *Journal of International Economics* 73(2), 251–277. https://doi.org/10.1016/j.jinteco.2007.02.004. IFDP 871: https://www.federalreserve.gov/pubs/ifdp/2006/871/ifdp871.htm

Five-minute futures returns: US bond futures over a longer sample, S&P 500 futures from 2 January 1994, European contracts 1 July 1998–31 December 2002. Surprises produce conditional-mean jumps. For bonds, positive real shocks and inflation shocks lower prices in expansions and contractions. Equity responses change sign with the business cycle, which is why the average stock-bond correlation is low. Contemporaneous cross-market links remain after controlling for the news.

**Signal:** use the release as a common jump across TY, Bund, and FX, not as a lead from one to another. I did not extract the basis-point coefficients. Stock-bond correlation is a regime switch, not a 15-minute signal by itself.

### Lucca and Moench (2015). Snippet (abstract)

David O. Lucca and Emanuel Moench, 2015, “The Pre-FOMC Announcement Drift,” *Journal of Finance* 70(1), 329–371. https://doi.org/10.1111/jofi.12196

Large pre-FOMC excess returns in US and international equities. No such effect in US Treasuries or money-market futures. Other major US macro releases do not produce a pre-announcement equity premium either.

**Signal:** do not run the equity pre-FOMC drift in TU, FV, TY, or US.

### Kurov, Sancetta, Strasser, and Wolfe (2019). Snippet (published abstract; working-paper extract for the sample)

Alexander Kurov, Alessio Sancetta, Georg Strasser, and Marketa Halova Wolfe, 2019, “Price Drift Before U.S. Macroeconomic News: Private Information about Public Announcements?,” *Journal of Financial and Quantitative Analysis* 54(1), 449–479. https://www.jstor.org/stable/26592051

E-mini S&P 500 and 10-year Treasury note futures around 30 announcements. The published abstract: 9 of the 20 market-moving releases show substantial informed trading before the official time. Prices move in the direction of the eventual surprise from about 30 minutes prior. That pre-move is about 40% of the total adjustment. The working-paper extract (second-by-second data, January 2008–March 2014) used a slightly different count (7 of 21, about half). Use the published figures. I did not read a post-lockup test.

**Signal:** the public TY return and signed volume from about 8:00 to 8:29 predict the direction of the print. That is a 30-minute signal, and it is also adverse selection against whoever is on the other side. Re-estimate after lockup reform before sizing it. Do not treat a research result about leakage as a license to trade non-public data.

### Hu, Pan, Wang, and Zhu (2022). Snippet. Equities, included because it is often misread as a bond result

Grace Xing Hu, Jun Pan, Jiang Wang, and Haoxiang Zhu, 2022, “Premium for Heightened Uncertainty: Explaining Pre-Announcement Market Returns,” *Journal of Financial Economics* 145(3), 909–936. https://doi.org/10.1016/j.jfineco.2021.09.015

S&P 500 futures, September 1994–May 2018. Pre-announcement equity returns, with no abnormal variance, average 10.1, 9.1, and 7.5 basis points before NFP, ISM, and GDP, measured from the prior 16:00 cash close to five minutes before the release.

**Signal:** none for Treasuries. Lucca and Moench already report the bond null for the FOMC window.

### Indriawan, Jiao, and Tse (2021). Snippet (abstract and highlights)

Ivan Indriawan, Feng Jiao, and Yiuman Tse, 2021, “The FOMC announcement returns on long-term US and German bond futures,” *Journal of Banking & Finance* 123, 106027. https://doi.org/10.1016/j.jbankfin.2020.106027

Transaction-level long-term US Treasury and German Bund futures after the financial crisis. No pre-FOMC drift. A sizable post-announcement drift, in the direction of the policy shock, coincides with more informative post-release order flow and lasts up to 15 days. A strategy that is long after expansionary shocks and short after contractionary shocks has a Sharpe up to four times buy-and-hold. One highlight says about 40% of German and 97% of US Treasury-note realized intraday excess returns on those days come from announcement days. I did not read the table, so treat that split as a highlight, not a verified cell.

**Signal:** after the statement, take the first 15–30 minutes in the direction of the shock only as the start of a slower drift. The published Sharpe is a multi-day holding period. Inside a hard 30-minute mandate, hand the residual to a longer book.

### Jiang, Lo, and Verdelhan (2011). Partial (author PDF opening results)

George J. Jiang, Ingrid Lo, and Adrien Verdelhan, 2011, “Information Shocks, Liquidity Shocks, Jumps, and Price Discovery: Evidence from the U.S. Treasury Market,” *Journal of Financial and Quantitative Analysis* 46(2), 527–551. https://dspace.mit.edu/handle/1721.1/72081

GovPX-era jumps. About 90% of 2-year jumps fall within 10 minutes of a scheduled announcement. Announcement surprises have limited power to explain which announcements jump. Pre-announcement shocks to the spread and to depth predict jump frequency in a probit, after controlling for the surprise. Post-jump order flow is less informative than order flow when the announcement does not jump.

**Signal:** a sudden widening of the spread and a drop in depth in the minutes before 8:30 is a jump warning, not a sign. After a jump, cut the weight on subsequent flow.

## 4. Auction cycle, when-issued, tails

### Lou, Yan, and Zhang (2013). Snippet, plus the summary in Fleming, Liu, and Nguyen

Dong Lou, Hongjun Yan, and Jinfan Zhang, 2013, “Anticipated and Repeated Shocks in Liquid Markets,” *Review of Financial Studies* 26(8), 1891–1912. https://doi.org/10.1093/rfs/hht034

2-year, 5-year, and 10-year notes, January 1980–June 2008, daily. I did not read the paper. Fleming, Liu, and Nguyen (Staff Report 1188), who did, report: yields rise 2–3 basis points in the days into and including the auction, then fall by roughly 2 basis points. Most of the move is inside 3–4 days of a 20-day window. About half of the cumulative changes are significant. The 2-year effect is stronger than the 10-year. Issuance cost 9–18 basis points of auction size (the authors’ own abstract).

**Signal:** the multi-day concession is real and mostly outside a 5–30 minute book. Do not add it on top of the intraday V below or you will double-count.

### Fleming, Liu, and Nguyen (2026). Partial (PDF: abstract, introduction, data section)

Michael J. Fleming, Weiling Liu, and Giang Nguyen, March 2026, revised October 2026, “Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions,” Federal Reserve Bank of New York Staff Report 1188. https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf

GovPX (June 1991–December 2000) and BrokerTec (January 2001–July 2024), one-minute on-the-run quotes, auctions of the next 2y, 3y, 5y, 7y, 10y, and 30y. Yields rise for hours into the auction and reverse after results: an inverted V centered on the auction close and the results release. Average magnitude over that intraday window is 0.7–1.2 basis points across maturities. The same window around FOMC and employment does not produce the inverted V. The effect is smaller in recent years as investment funds buy more at auction and dealer intermediation falls. Depth is higher and volatility is lower than usual before the auction. Volatility spikes at the results and then normalizes.

Net order flow over the three hours before the auction is negative and over the three hours after is positive. Excluding the 30-year, pre-auction selling is $231–377 million and post-auction buying is $112–274 million. The flow-driven component accounts for much of the price pressure. One-minute price impact, day before the auction, runs from 0.046 basis points per $1 billion (2-year) to 1.412 (30-year). Best-quote depth averages $383 million (2-year) versus $8 million (30-year) in that long sample. They separate this from auction underpricing: Goldreich (2007) is cited for about 0.3 basis point of yield underpricing versus when-issued, and they drop a short interval after the results so the reversal is not the tail surprise.

**Signal:** sell the on-the-run (or the matching future) into the auction while net flow is offered, and buy it back after the results, only outside the results print. Condition on dealer balance-sheet tightness and on the flow actually showing up. Skip or shrink it when funds are the marginal buyer. 0.7–1.2 basis points is a few TY ticks, so this works if it is one round trip, not a churn. The path is hours long. The steepest part of the V is the piece that fits 15–30 minutes.

### Sigaux (2024). Snippet. Italy, same mechanism

Jean-David Sigaux, 2024, “Trading ahead of treasury auctions,” *Journal of Banking & Finance* 158, 107032. https://doi.org/10.1016/j.jbankfin.2023.107032. ECB Working Paper 2208: https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2208.en.pdf

Dealer meetings and auction announcements explain a 2.4 basis point yield increase in Italian government bonds in the days ahead of issuance.

**Signal:** none for CME. It supports the supply-uncertainty channel behind Lou, Yan, and Zhang.

When-issued tails are the information channel, not the concession. A stop-through or a tail should be followed, not faded. Staff Report 1188 is explicit that underpricing and the secondary-market V are different objects.

## 5. Intraday momentum, time of day, month-end

### Gao, Han, Li, and Zhou (2018). Partial (JFE text extract). Equities first

Lei Gao, Yufeng Han, Sophia Zhengzi Li, and Guofu Zhou, 2018, “Market intraday momentum,” *Journal of Financial Economics* 129(2), 394–414. https://doi.org/10.1016/j.jfineco.2018.05.009

SPY, 1993–2013, 30-minute bars. The first half-hour return, measured from the previous close, predicts the last half-hour. Predictive R² is 1.6%. Adding the twelfth half-hour (the bin before the last) raises R² to 2.6%. Stronger on volatile days, high-volume days, recession days, and macro-release days. Baltussen, Da, Lammers, and Martens say the result also holds for nine other equity ETFs and one bond ETF. I did not read a bond-ETF coefficient in Gao.

**Signal:** for ES or NQ, first-half-hour (from the prior close) into the last half-hour. For Treasuries, prefer the bond-futures paper below. Gao’s bond evidence is second-hand in what I read.

### Baltussen, Da, Lammers, and Martens (2021). Partial (PDF: introduction, contract list, Tables 2–3 rows)

Guido Baltussen, Zhi Da, Sten Lammers, and Martin Martens, 2021, “Hedging demand and market intraday momentum,” *Journal of Financial Economics* 142(1), 377–403. https://doi.org/10.1016/j.jfineco.2021.04.029. PDF: https://www3.nd.edu/~zda/intramom.pdf

Tick Data futures, December 1974–May 2020, including TU, FV, TY, US, and UB. For those US contracts they set the session at 8:20–15:00 ET from the volume spike and the end of daily settlement, so the last half-hour is 14:30–15:00. The predictor that wins is the rest-of-day return (prior close through 14:30), not only the first half-hour. Pooled government-bond futures: slope on the first-half-hour return is 1.59 (t = 4.65) and 1.66 (t = 4.99), with slopes and adjusted R² multiplied by 100 in the table. When the first-half-hour and rest-of-day returns have the same sign, the rest-of-day slope is 2.00 (t = 6.43) and adjusted R² is 0.91%; the first-half-hour slope is 1.94 (t = 5.04) and adjusted R² is 0.41%. When the signs differ, the rest-of-day slope stays positive (1.32, t = 1.84) and the first-half-hour slope flips and is insignificant. Asset-class timing strategies have annualized Sharpes between 0.87 and 1.73. I did not extract the bond-only Sharpe from Table 6. The last-half-hour return reverts over the next three days in bonds, which they read as transitory hedging pressure rather than information. The pattern is in both 1974–1999 and 2000–2020.

**Signal:** at 14:30 ET, be long the future if the session-to-date return is positive and short if it is negative, and flatten by 15:00. One round trip, in the liquid settlement window. Do not hold it overnight. The bond R² is under 1%, so this is a small edge with a tight spread, not a large basis-point event. Re-estimate on TU, FV, TY, US, and UB alone after 2010 before treating the pooled t-statistic as the live one. Gamma hedging and overnight margin are the stated reasons the demand arrives in the last half-hour.

### Martinetti, Soebhag, and Verwijmeren (2026). Snippet (SSRN abstract). Secondary press summary separated

Amar Soebhag, Patrick Verwijmeren, and Fabio Martinetti, 12 October 2026, “Buying Duration: Index Rebalancing and Price Pressure in Government Bond Markets,” SSRN. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879

Author abstract: major fixed-income indices rebalance at month-end and systematically extend duration. Duration-scaled government-bond futures earn 1.19 basis points on the last trading day versus 0.07 on other days. Month-ends account for 47% of average monthly returns. The effect peaks around the index pricing snapshot, partially reverses afterward, is stronger when the extension is larger and rate volatility is higher, and shifts after Bloomberg changed the index pricing time. A secondary write-up (Absolut Research, 3 November 2026) adds a 2003–2024 US and German futures sample, duration extensions of 0.06–0.09 years, and Treasury-ETF turnover of about 2% on month-end versus under 0.5% on other days. Those three facts are not in the abstract I read.

**Signal:** buy duration into the snapshot and sell part of it in the minutes after. The post-snapshot give-back is the 5–30 minute piece. Confirm the current Bloomberg clock before coding the clock time. One day a month.

### Dyer, Fleming, and Shachar (2024). Snippet (Liberty Street abstract)

Henry Dyer, Michael J. Fleming, and Or Shachar, 24 September 2024, “End-of-Month Liquidity in the Treasury Market,” Liberty Street Economics. https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/

Benchmark cash trading now concentrates on the last business day, and the price impact of trades is smaller that day. They attribute it to passive fixed-income index rebalancing. This is a liquidity fact, not a return premium.

**Signal:** the month-end duration trade in the previous paper is entered in a deeper book. That helps it survive costs. It does not by itself say which way to trade. Dobrev and coauthors’ 31 March 2025 example matches this: a month-end volume spike with normal depth did not move yields.

## 6. Cross-asset lead-lag

What I could verify:

- Andersen, Bollerslev, Diebold, and Vega (2007), above: 5-minute US, German, and UK bond, equity, and FX futures jump together on US news, and stay correlated after the news is controlled for. Contemporaneous, not a lead.
- Indriawan, Jiao, and Tse (2021), above: US and German bond futures both drift after FOMC. Comovement, not a Bund lead.
- Dobrev and Schaumburg (2016): S&P futures lead S&P cash at about +5 milliseconds. That does not say ES leads TY by minutes.

I did not find a paper, with a horizon, a coefficient, and a standard error, that establishes a 5–30 minute lead from ES or NQ, USDJPY, oil, gilt futures, SOFR futures, or swaps into US Treasury futures. Kuttner (2001) and Gürkaynak, Sack, and Swanson are high-frequency policy-surprise papers using federal-funds or Eurodollar futures. They measure the surprise. They are not a SOFR-leads-TY trading rule. I am not filling that gap with practitioner correlations.

**Signal:** none until the desk estimates it. Around an 8:30 release, treat ES, USDJPY, and TY as one jump (Andersen and coauthors), and do not assume a slow equity lead.

## 7. Volatility and liquidity as conditioners

### Nguyen, Engle, Fleming, and Ghysels (2020). Snippet (abstract)

Giang Nguyen, Robert Engle, Michael Fleming, and Eric Ghysels, 2020, “Liquidity and volatility in the U.S. Treasury market,” *Journal of Econometrics* 217(2), 207–229. https://doi.org/10.1016/j.jeconom.2019.12.002. Staff Report 590.

Intraday BrokerTec depth, volume, and volatility in a log-ACD. All three are highly persistent. Volatility’s short-run persistence is lower than depth’s or volume’s. Liquidity and volume help explain volatility. Volatility does not help explain them. In the 2007–09 crisis, and around announcements, each series loads more on its latest observation. They build liquidity-at-risk monitors. No return regression.

**Signal:** a depth or spread shock persists, so a thin book at 8:25 is still a thin book at 8:40. Use it to scale size on the flow and auction signals. It is not a sign.

Brandt and Kavajecz (low liquidity, larger permanent flow impact), Fleming, Mizrach, and Nguyen (higher impact after announcements), Staff Report 1188 (price impact from 0.046 to 1.412 basis points per $1 billion along the curve), and the November 2025 FEDS Note (same volume, very different price path once depth and imbalance differ) are the conditioning evidence. I did not find a paper in which the MOVE index itself predicts 5–30 minute Treasury returns.

## 8. Curve and butterfly mean reversion

I did not find a peer-reviewed estimate of the half-life of a US Treasury butterfly or of a PCA residual at 5–30 minutes, with a t-statistic.

The closest objects are different:

- Mixon and Tuzun: the inventory component of yields is transitory and the order-flow component is not. That is a reason to fade dealer balance-sheet pressure and not to fade informed flow. Horizon is not minutes.
- Brandt and Kavajecz: daily order-flow effects on the curve are still there after two weeks. Fading “the curve went too far” fights that result if the move was flow.
- Staff Report 1188: the auction V is a supply residual that does revert inside the day, and it is not a PCA butterfly.

**Signal:** do not put a generic 2s10s30s z-score fade in the 5–30 minute book on the basis of published US evidence. If it is traded, it is a hypothesis. The published distinction is: fade anticipated supply, follow unanticipated flow.

## 9. Basis, CTD, implied repo, the roll

### Dallas Fed Economics, 15 July 2025. Partial (article extract). Authors not in the extract

“How sensitive is the Treasury cash-futures basis trade to funding condition shifts?,” Federal Reserve Bank of Dallas, 15 July 2025. https://dallasfed.org/research/economics/2025/0715

Even with a full three months to delivery, a 40–50 basis point rise in repo is required to move the basis by about 3 ticks (about 10 basis points of notional, in their words). The basis is much more sensitive to intermediation capacity than to funding. A large gap between implied repo and actual term repo is the symptom of that capacity constraint.

**Signal:** a 5–30 minute wiggle in overnight repo does not move the basis enough to trade. Do not run an implied-repo scalp as an intraday outright. Do watch the basis as a stress flag for the flow signals: when the basis is dislocated, depth in the future is not a reliable liquidity measure.

### Glicoes, Iorio, Monin, and Petrasek (2024). Snippet (note opening and citation block)

Jonathan Glicoes, Benjamin Iorio, Phillip Monin, and Lubomir Petrasek, 8 March 2024, “Quantifying Treasury Cash-Futures Basis Trades,” FEDS Notes. https://doi.org/10.17016/2380-7172.3458

They define an option-adjusted basis net of carry, an annualized yield on a long-CTD, short-futures, term-repo trade, including carry and CTD option value. It is a positioning and profitability measure. It is not a minutes-ahead return regression.

**Signal:** none at 5–30 minutes. Use the series as a slow regime input.

I did not find a tested US Treasury calendar-roll return anomaly. What the contract design implies, and what the Dallas Fed arithmetic supports, is a hygiene rule: in the delivery month and across a CTD switch, a “yield” signal on the front future is contaminated by the delivery option. Roll the signal to the next contract or trade the DV01-weighted butterfly of front versus back only if it is explicitly a roll trade. CME’s own basis notes are educational, not evidence of predictability.

## Gaps, stated as gaps

- No verified 5–30 minute lead from ES, NQ, USDJPY, oil, gilts, SOFR, or swaps into TY.
- No verified intraday US butterfly or PCA-residual half-life.
- No verified post-2014 test of the Kurov pre-release drift.
- No US-only, post-2010 Sharpe for the Baltussen 14:30–15:00 rule in the pages I read.
- Brandt–Kavajecz and Pasquariello–Vega R² numbers must not be pasted onto a 15-minute CME regression.
- Equity order-book papers (Cont, Kukanov, and Stoikov, 2014; Gould and Bonart, 2015) are the right functional form and the wrong market. Fleming, Mizrach, and Nguyen are the Treasury version, and they are impact regressions.

## Top 15 signals for a 5–30 minute UST futures book

Ranked by the chance that a single round trip clears the spread in TU, FV, TY, US, or UB, using only evidence above. Sharpes are the authors’, not a live backtest.

1. **Rest-of-day return into the 14:30–15:00 settlement (Baltussen, Da, Lammers, and Martens).** Pooled bond t-statistics are above 4, the holding period is exactly the last 30 minutes, and US note and bond futures are in the sample with that clock. The edge reverts over the next three days, so the flatten at 15:00 is part of the signal. R² is under 1%. It survives because the spread is tight and you trade once. Re-estimate on US contracts after 2010.

2. **Buy duration into the month-end index snapshot and reduce after it (Soebhag, Verwijmeren, and Martinetti).** 1.19 basis points versus 0.07 on other days, 47% of the average monthly return, with a partial reversal after the snapshot. Dyer, Fleming, and Shachar show price impact is smaller that day, so the cost side helps. Confirm the current snapshot time. Abstract only.

3. **Auction-day inverted V, traded with the flow and outside the results print (Fleming, Liu, and Nguyen).** 0.7–1.2 basis points, inverted V, absent on FOMC and payroll days. Pre-auction net selling of a few hundred million dollars, then net buying. Shrink it when non-dealers are absorbing the auction, which the paper says has been happening. One round trip. The multi-day Lou–Yan–Zhang concession is the same phenomenon and should not be stacked on top.

4. **Fifteen-minute post-announcement customer flow (Menkveld, Sarkar, and van der Wel).** One-fourth to one-third of the announcement effect, in the working papers, arrives through customer flow in the next 15 minutes, more so when forecasts disagree. This is the right horizon. Map “customer” onto whatever the CME feed still distinguishes. If the feed cannot, this signal degrades into signal 5.

5. **One-sided futures imbalance only when depth is already bad (Dobrev, Liu, Kim, and Rodriguez).** The 7 April 2025 sell imbalance, above $2 billion inside roughly ten minutes, moved price. A similar volume spike on 9 April, with a much smaller imbalance, did not. Normal-depth month-end volume did not. Rare, large, and the right side of the cost line when it triggers. It is a case study.

6. **Depth and spread as a size switch on signals 4 and 5 (Fleming–Mizrach–Nguyen, Brandt–Kavajecz, Staff Report 1188).** A $100 million 5-year market buy was about one cash tick in 2010–11. Impact runs from 0.046 basis points per $1 billion in the 2-year to 1.412 in the 30-year in the auction-eve sample. Low liquidity is where flow clears the spread. In a deep book the same flow does not.

7. **Take the level from 10-year futures flow and do not trade a slow cash lead (Mixon–Tuzun, Mizrach–Neely, Dobrev–Schaumburg).** Level discovery sits in non-dealer 10-year futures flow. From 1999 the 5-year and 10-year cash information shares are usually under half. The cash-futures lead is ±5 milliseconds through 2024. The implementable piece is: signal on TY aggressor flow, use 5-year cash only for a slope residual, and never leg “cash leads futures by ten minutes.”

8. **Post-FOMC drift in the direction of the shock, first slice only (Indriawan, Jiao, and Tse).** No pre-drift, in their paper or in Lucca and Moench. Post-statement order flow is more informative and the drift can last days, with a strategy Sharpe up to four times buy-and-hold. For this book, the 15–30 minutes after the statement are the entry, not the whole trade.

9. **Do not pay the announcement spread. Enter the flow trade after spreads mean-revert (Fleming–Remolona, Balduzzi–Elton–Green, Beechey–Wright).** The price jump is inside one minute, and inside ten minutes on the large payroll days Beechey and Wright plot. Spreads are back in 5–15 minutes while volume and volatility stay high. The surviving directional trade is signal 4, entered once the spread has normalized.

10. **Public pre-8:30 drift as a small, compliance-sensitive overlay (Kurov, Sancetta, Strasser, and Wolfe).** About 40% of the adjustment, starting about 30 minutes before the release, on 9 of 20 market-moving announcements, in Treasury futures as well as equity futures. Sample in the working paper is 2008–2014. Re-estimate after lockup changes. Size it only if the live coefficient is still there. The other side of this trade is the informed flow.

11. **High forecast dispersion raises the flow weight (Pasquariello and Vega; same interaction in Menkveld and in Green).** Daily 5-year R² is 41% versus 10%, and the yield response to a one-standard-deviation flow shock is roughly doubled. Use dispersion of economist forecasts as a multiplier on signals 4 and 5. Do not treat 7–10 basis points as a 15-minute expectation.

12. **Pre-announcement depth and spread as a jump filter (Jiang, Lo, and Verdelhan).** About 90% of 2-year jumps are within 10 minutes of scheduled news, and the surprise does a poor job of saying which releases jump. A pre-8:30 drop in depth predicts the jump. After a jump, their order-flow coefficient falls. This keeps signals 4 and 5 from being applied with the wrong size.

13. **Persistence of depth as the holding-period rule (Nguyen, Engle, Fleming, and Ghysels).** Depth, volume, and volatility are highly persistent intraday, and liquidity predicts volatility rather than the reverse. If the book is thin at the release, it is still thin fifteen minutes later, so the impact coefficient from signal 6 stays on. No sign comes from this paper.

14. **Separate the auction tail from the auction V (Staff Report 1188, citing Goldreich’s roughly 0.3 basis point underpricing).** Fade the pre-auction cheapening. Follow the stop-out surprise. Mixing them turns a supply reversal into a fight with information. The V is 0.7–1.2 basis points. The tail is a different, smaller, and same-direction object.

15. **Roll and CTD hygiene, so the other signals are not measured on the wrong instrument (Dallas Fed, 15 July 2025; Glicoes, Iorio, Monin, and Petrasek).** A funding shock large enough to move the basis by about 3 ticks is 40–50 basis points of repo over a quarter. That is not a 5–30 minute alpha. It is a reason to shift signals off the front contract when the CTD is switching or the contract is in delivery. Ignoring that will show up as fake mean reversion in the outright.

Left off on purpose: Gao’s first-half-hour rule as a bond signal (Baltussen’s rest-of-day return dominates it, and the bond R² on the first half-hour is about 0.4%), any ES or USDJPY lead, any butterfly z-score, and any daily order-flow R² used as if it were a 15-minute forecast.
