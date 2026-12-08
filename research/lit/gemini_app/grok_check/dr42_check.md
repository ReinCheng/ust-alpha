# Source check of Gemini Deep Research #42 (client flow)

Checked 2026-12-07 against pages opened that day. Quotes are under 15 words and are copied from the page. This is a source check, not legal advice. Numbers are gross of trading costs unless the source says otherwise.

The note being checked is `research/lit/gemini_app/client_flow_2026-12-07.md`.

## 1. Harvey, Mazzoleni and Melone (2025)

**Verdict: PARTLY**

The paper exists. Campbell R. Harvey, Michele G. Mazzoleni, and Alessandro Melone, "The Unintended Consequences of Rebalancing", NBER Working Paper 33554, March 2025, revised January 2026. PDF opened: <https://www.nber.org/system/files/working_papers/w33554/w33554.pdf>. SSRN record, last revised 8 March 2026: <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5172097>.

What it says. A simulated 60/40 book, S&P 500 and the 10-year Treasury note, is marked with daily futures returns from 1997 to 2023. The regression sample in Figure 2 and Table 1 is 10 September 1997 to 17 March 2023. Two signals, Threshold and Calendar, are known at the close. The introduction states that a one-standard-deviation Threshold (Calendar) move "increase[s] bond returns of about 4 bps (2 bps)" the next day, and cuts equity returns by about 16 (17) bp. The dependent variable in the reported regressions is the next-day S&P 500 futures return minus the 10-year Treasury-note futures return, not the bond future alone. Table 1, column 1, has a Threshold coefficient of −0.4144 with a heteroskedasticity-consistent standard error of 0.1148, so a t-statistic near 3.6 on that spread. The text says the averaged Threshold signal has a t-statistic "exceeding 4". Figure 2 plots calibration t-statistics that pass through about −2.8 and −3.1 at some bands; those are not the bond-only t-statistics. Effects revert within about two weeks. A front-running book of the two futures has a Sharpe ratio "exceeding 1" over 1997–2023. The introduction's equity figure is the gross next-day futures return. No cost haircut is applied to the 2 bp and 4 bp bond figures.

Supports the claim on the paper, the 60/40 design, the 1997–2023 futures sample, and next-day 10-year Treasury futures returns of about +2 bp (Calendar) and +4 bp (Threshold) per one standard deviation. Does not support "|t| about 2.8–3.1" as the bond-return t-statistics. Those values appear only as intermediate points on the equity-minus-bond calibration chart. The preferred spread t-statistics in the text are larger.

## 2. Hartley and Schwarz (2019)

**Verdict: PARTLY**

The paper exists. Jonathan Hartley and Krista Schwarz, "Predictable End-of-Month Treasury Returns", 22 November 2019. SSRN: <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3440417>. PDF opened: <https://www.kristaschwarz.com/EOM.pdf>.

What it says. Sample January 1990 to the end of 2018. Coupon Treasury excess returns are concentrated in the last few days of the month. The abstract says a long Treasury position "for just the last few days" has "a high annualized Sharpe ratio of around 1". The introduction says that Sharpe is "after accounting for transactions costs". Table 3, cash zeros, last five days, annualized Sharpe: 1.00 (2-year), 0.98 (5-year), 0.84 (10-year). Table 8, top panel, is 100 times the average return on a long futures position held only over the last *t* days, in percentage points per month, not annualized. At *t* = 5 the entries are 0.15 (5-year), 0.22 (10-year), and 0.33 (30-year), each marked significant. That is 15, 22, and 33 bp per month. The table note does not say those futures returns are net of costs, and Table 8 does not report a futures Sharpe ratio. Annualized futures returns on the longest contracts, held only over the last few days, "can exceed 3 percentage points".

Supports +15/+22/+33 bp in 5-year, 10-year, and 30-year futures over the last five trading days. "Sharpe about 1.0" is the authors' summary for the cash coupon strategy, and Table 3's 10-year five-day Sharpe is 0.84. It is not a futures Sharpe.

## 3. Fleming, Nguyen and Rosenberg (2024), NY Fed Staff Report 299

**Verdict: PARTLY**

The paper exists. Michael J. Fleming, Giang Nguyen, and Joshua V. Rosenberg, "How Do Treasury Dealers Manage Their Positions?", Federal Reserve Bank of New York Staff Reports no. 299, August 2007, revised March 2024. Page: <https://www.newyorkfed.org/research/staff_reports/sr299.html>. PDF opened: <https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf>. Journal version: *Journal of Financial Economics* 158 (2024), <https://doi.org/10.1016/j.jfineco.2024.103885>. A 21 March 2022 draft was also opened: <https://sites.pitt.edu/~awkoch/DI.pdf>.

What the March 2024 staff report says. Primary-dealer Treasury positions, weekly, 4 July 1990 to 30 December 2020. Weekly excess returns, in basis points, are regressed on inventory changes, in billions of dollars, split into issuance-driven and other, plus five Cochrane–Piazzesi forward rates (equation 7, Table 7). The text says a $1 billion increase in issuance-driven inventory "predicts a 0.18 bps increase" in the 6-month bill's excess return and "a 3.23 bps increase" in the 10-year note's excess return the following week. Same-week issuance coefficients are mostly insignificant. The next-week issuance coefficient is positive and significant, and it scales with duration. Non-issuance flow is different. The same-week coefficient is positive and significant for the notes. The text's example is a contemporaneous 1.74 bp rise in the 10-year excess return per $1 billion. The next-week non-issuance coefficient is insignificant: the information "appears to be incorporated on a timely basis". These are predictive regressions of excess returns, not a net trading strategy. The 2022 draft's corresponding 10-year example is 3.51 bp, so the coefficient moved in revision.

The triple +0.544, +2.569, and +4.853 bp per $1 billion in the 2-year, 5-year, and 10-year was not in the March 2024 PDF or the March 2022 draft. The 10-year figure the report itself states is 3.23 bp, not 4.853. The claim that non-issuance changes "are not predictive" matches only the next week. The same week they are predictive. A t-statistic band of 0.48–0.65 for the non-issuance term was not in the text.

## 4. Fleming, Liu and Nguyen (2026), NY Fed Staff Report 1188

**Verdict: PARTLY**

The paper exists. Michael J. Fleming, Weiling Liu, and Giang Nguyen, "Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions", Staff Reports no. 1188, March 2026, revised October 2026, <https://doi.org/10.59576/sr.1188>. Page: <https://www.newyorkfed.org/research/staff_reports/sr1188.html>. PDF opened: <https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf>. SSRN: <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6447502>.

What it says. Interdealer trades and quotes in on-the-run Treasuries, 1991–2024, in a six-hour window around the auction. Yield pressure is the pre-auction yield change minus the post-auction yield change. Table 2, Panel A: over 1991–2024 the six-hour yield deviation "ranges from about 0.7 to 1.2 bps" across maturities, significant at 1 percent. Pre-auction run-up is 0.36–0.63 bp for most maturities. Post-auction reversal is −0.32 to −0.75 bp for most maturities. The 30-year post-auction move is negligible. A 10-day window averages roughly 2–5 bp, so the six-hour window is about a quarter of that. Panel B splits 1991–2006, 2007–2014, and 2015–2024. Pressure is strongest in 2007–2014, "ranging from 0.9 to 1.7 bps". In 2015–2024 it is "less than half the earlier magnitudes". F-tests find a significant decline after 2014 for the 3-year and 10-year notes. These are yield changes, not a net trading profit.

The exact band 0.68–1.19 bp was not in the text. The paper's own full-sample sentence is "about 0.7 to 1.2 bps". A decline of "about 0.75 bp" from 2007–14 to 2015–24 was not stated. The number 0.75 bp appears as the top of the full-sample post-auction reversal range, which is a different object. The direction, a material drop after 2014 to less than half, is in the paper.

## 5. Czech, Huang, Lou and Wang (2021), JFE

**Verdict: PARTLY**

The paper exists. Robert Czech, Shiyang Huang, Dong Lou, and Tianyu Wang, "Informed trading in government bond markets", *Journal of Financial Economics* 142(3), December 2021, 1253–1274, <https://doi.org/10.1016/j.jfineco.2021.05.049>. LSE record: <https://researchonline.lse.ac.uk/id/eprint/108504/>. The numbers below are from Bank of England Staff Working Paper No. 871 (the working-paper version), PDF opened: <https://www.bankofengland.co.uk/-/media/boe/files/working-paper/2020/informed-trading-in-government-bond-markets.pdf>. Authors' summary: <https://bankunderground.co.uk/2020/09/15/informed-trading-in-government-bond-markets/>.

What the working paper says. ZEN regulatory data, virtually all secondary gilt trades, August 2011 to December 2017. A long-short of gilts sorted on the previous day's hedge-fund order flow: the top tercile beats the bottom by "1.28 bps (t-statistic = 2.80)" the next day and "2.88 bps (t-statistic = 3.16)" over the next five days. Annualized Sharpe of that long-short is 1.2 in the introduction. By the end of month one the spread is an insignificant 1.32 bp. By the end of month two it is −1.28 bp (t = −0.31). The introduction calls this a complete reversal after two months. The published abstract says the one-to-five-day forecast "is then fully reversed in the following month". Mutual-fund flow has no meaningful one-day or one-week forecast (0.45 bp, t = 0.95, the next day). The spread is 6.47 bp by the end of month one and 15.61 bp by the end of month two. A sort on the previous month's mutual-fund flow earns 27.52 bp the next month (t = 3.96), Sharpe 1.5. The abstract's horizon for mutual funds is "one to two months", and "this return pattern does not revert in the following year". These are long-short gilt returns, not a net-of-cost backtest. The market is gilts, not Treasuries.

The 1.28 bp and 2.88 bp figures, the one-day and five-day horizons, and a reversal inside one to two months match the working paper. "Mutual-fund flow predicts 1–12 months" does not. The stated forecast horizon is one to two months. The extra fact is that the one-to-two-month pattern does not reverse over the next year.

## 6. Menkveld, Sarkar and van der Wel

**Verdict: PARTLY**

The paper exists. Albert J. Menkveld, Asani Sarkar, and Michel van der Wel, "Macro News, Risk-Free Rates, and the Intermediary: Customer Orders for Thirty-Year Treasury Futures", Federal Reserve Bank of New York Staff Reports no. 307, November 2007. Page: <https://www.newyorkfed.org/research/staff_reports/sr307.html>. PDF opened: <https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr307.pdf>. Published as "Customer Order Flow, Intermediaries, and Discovery of the Equilibrium Risk-Free Rate", *Journal of Financial and Quantitative Analysis* 47(4), 2012, 821–849. SSRN: <https://papers.ssrn.com/sol3/papers.cfm?abstract_id=966059>.

What the staff report says. CBOT 30-year Treasury futures audit trail, 1994 through 1997, 42.5 million trades. The events are 8:30 U.S. macro announcements (MMS), 377 announcement days, compared with non-announcement days. In the fifteen minutes after the announcement, customer order flow accounts for part of the move in the 30-year rate. The introduction: of the explained 15-minute rate-change variance, "76.0% is immediate and 24.0% is due to" orthogonalized customer flow, after removing feedback trading. The abstract's summary of the same fact is "about one-third relative to the instantaneous effect". An econstor copy of this staff report, <https://www.econstor.eu/bitstream/10419/60709/1/551404965.pdf>, states that the announcement-day regression "explains 36.6% of price change variance" and that 24.0% of that explained part is customer flow. A later direct open of the econstor file was blocked by a bot check, so the 36.6% figure rests on that earlier extract. The 36.6% string was not found in the NY Fed PDF extract. This is a variance split around announcements, not a net trading profit. Own-account profits of intermediaries who see customer flow are higher. The sample is 1994–1997, not a post-2018 or all-day 08:30 result.

The 24% and the R-squared near 36% are in the paper, but 24% is the share of explained variance, not 24% of total rate variance. The window is the 15 minutes after 8:30 announcements.

## 7. JPMorgan Chase Institute (2022), TIPS client flow

**Verdict: VERIFIED**

The study exists. Chris Wheat, George Eckerd, Shantanu Banerjee, and Melissa O'Brien, "Reading Inflation Expectations from the Treasury Market: Insights from Institutional Investor Trading Activity", JPMorgan Chase Institute, 29 March 2022. PDF opened: <https://www.jpmorganchase.com/content/dam/jpmc/jpmorgan-chase-and-co/institute/pdf/treasury_inflation_pdf.pdf>.

What it says. De-identified institutional trades in TIPS "vis-à-vis J.P. Morgan". Footnote 7 says the book's market share "averaged about 5 percent". Purchases of $1 billion in 10-year equivalents are associated with breakeven increases "from just above 0 to 5.5 basis points", rising with the volatility of daily breakeven changes (Figure 3). Below-average volatility has an "imperceptible" effect. A central case near average volatility is "1 to 2 basis points per $1 billion". From 2013 to 2019, a one-standard-deviation purchase moves the 10-year breakeven by less than a quarter of a basis point, against an average daily change of about 2 bp. Figure 4 applies the 2013–19 price-impact coefficient to later aggressive-buyer flows. Those flows account for about 30 bp of the 160 bp rise in breakevens from June 2020 through October 2021. The figure caption says those flows "add predictive power" over the COVID period. The text also says high volatility "may have" made "the in-sample period less applicable out-of-sample". The association is a same-day price-impact regression with controls for nominal yields, oil, and the VIX, not a costed trading rule.

This supports a 2022 Institute study of one dealer's TIPS client flow and breakevens. The stronger reading, that the flow predicts breakevens out of sample only in 2020–2021, is not what the paper says. Impact is larger when volatility is high, in sample, and the COVID exercise reapplies the 2013–19 coefficient.

## 8. Kerssenfischer, Lucke and Scherrieble (2026)

**Verdict: PARTLY**

The paper exists. Mark Kerssenfischer (Deutsche Bundesbank), Konrad Lucke (Goethe University), and Willy Scherrieble (Deutsche Bundesbank), "Anatomy of a safe asset: Bund market structure and reform", Deutsche Bundesbank Discussion Paper 36/2026, 6 November 2026, <https://doi.org/10.71734/DP-2026-36>. Page opened: <https://www.bundesbank.de/en/publications/research/discussion-papers/anatomy-of-a-safe-asset-bund-market-structure-and-reform-1007074>. A March 2026 conference draft is listed at NBER as "Bunds". The econstor PDF <https://www.econstor.eu/bitstream/10419/344827/1/1988712211.pdf> returned a bot wall on direct open. The abstract below is from the Bundesbank page and from the econstor record returned in search.

What the Bundesbank page says. Non-anonymous MiFID I and MiFID II transaction reports for German Bunds "since 2008". The page discusses the 2020 dash for cash, the 2023 flight to quality, and "the 2025 repricing" after news on German borrowing. "Hedge fund and official sector buying predicts a lasting rise" in a bond's price relative to the German curve. Official-sector buying is read as reserve management, not private information: they buy bonds that cheapened the day before. Those two sectors "do not" pay the highest immediate execution costs. Households pay the highest effective half-spreads. The page says the half-spread "is an immediacy cost, not simply a charge for adverse selection". The abstract's phrase for the same ranking is that hedge funds and official accounts "carry the most permanent price-relevant flow".

The authors, the year, Bund client-identified flow, a start in 2008, and episodes through 2025 match. The word "toxicity" is not on the page that was opened. The paper's own conclusion is that the sectors with the most permanent impact do not pay the highest half-spreads. A closed sample label "2008–2025" is not stated. The page says "since 2008" and uses 2025 events.

## 9. The four arXiv papers

**Verdict: VERIFIED**

All four identifiers resolve. Each is about request-for-quote or dealer-to-client quoting. None is a U.S. Treasury cash study.

- arXiv:2506.18147. Paloma Marín, Sergio Ardanza-Trevijano, and Javier Sabio, "Causal Interventions in Bond Multi-Dealer-to-Client Platforms", submitted 22 June 2025. <https://arxiv.org/abs/2506.18147>. Multi-dealer-to-client bond platforms. Clients request quotes from several dealers. Empirical set is BBVA request-for-quote activity in European government bonds. A generative model matches LightGBM (ROC-AUC 0.742 versus 0.743).
- arXiv:2508.20225. Alexander Barzykin, Philippe Bergault, Olivier Guéant, and Malo Lemmel, "Optimal Quoting under Adverse Selection and Price Reading", submitted 27 August 2025, revised 7 August 2026 (v6). <https://arxiv.org/abs/2508.20225>. Dealers answering electronic request-for-quote flow. Two risks: informed traders, and "price reading", in which the dealer's own quotes reveal inventory.
- arXiv:2604.20406. Alexander Barzykin and Axel Ciceri, "Bond Market Making with a Hit-Ratio Target", submitted 22 April 2026, revised 27 July 2026 (v2). <https://arxiv.org/abs/2604.20406>. Over-the-counter bond market making on a size ladder, with a target for the size-weighted hit ratio.
- arXiv:2608.02002. Alexander Barzykin, "Hawkes-Driven OTC Market Making: Volterra-Riccati Approximation", submitted 3 August 2026, revised 25 August 2026 (v2). <https://arxiv.org/abs/2608.02002>. Over-the-counter market making in which request-for-quote arrivals follow a Hawkes kernel. The motivation stated in the abstract is spot foreign-exchange request-for-quote data, not bonds.

## 10. Volcker Rule and Treasury futures

**Verdict: PARTLY**

The government-obligations exemption does not cover Treasury futures. A banking entity's own-account futures book is proprietary trading unless another permission applies. Market-making and risk-mitigating hedging are the permissions the agencies name. They are not the only permissions in the statute.

Statute, opened via the House of Representatives text and Cornell: 12 U.S.C. 1851, <https://uscode.house.gov/us/usc/119-149/t12/s1851/> and <https://www.law.cornell.edu/definitions/uscode.php?def_id=12-USC-584569589-1513525925&height=800&iframe=true&term_occur=999&term_src=title%3A12%3Achapter%3A17%3Asection%3A1851&width=840>. Section 1851(d)(1)(A) permits "obligations of the United States or any agency thereof". Section 1851(h)(4) defines proprietary trading to include "any contract of sale of a commodity for future delivery". The permitted-activity list also includes underwriting, market-making, risk-mitigating hedging, and, for a foreign banking entity, trading solely outside the United States.

Regulation. Current OCC text, 12 CFR 44.6(a), opened at <https://www.law.cornell.edu/cfr/text/12/44.6>: the ban "does not apply" to a financial instrument that is "an obligation of, or issued or guaranteed by, the United States". The parallel Board section is 12 CFR 248.6. The 8 August 2022 eCFR snapshot of 248.6 uses the same words: <https://www.ecfr.gov/on/2022-08-08/title-12/section-248.6>. A 2021 compilation of 248.6 carries the amendatory cite "84 FR 62134, Nov. 14, 2019" and still limits paragraph (a) to obligations. The 2019 final rule did not, in the current text, add futures to that list. 12 CFR 44.3, opened at <https://www.law.cornell.edu/cfr/text/12/44.3>, defines a financial instrument to include "a contract of sale of a commodity for future delivery", so the proprietary-trading ban reaches futures.

Preamble of the original final rule. *Federal Register*, 31 January 2014, 79 FR 5536, opened at <https://www.govinfo.gov/content/pkg/FR-2014-01-31/html/2013-31511.htm>. Commenters asked to extend the exemption to "derivatives on government obligations", including "trading in Treasury futures". The agencies answered: "The final rule has not been modified to permit" proprietary trading of "derivatives on U.S. government and agency obligations." They wrote that banking entities may still "make a market" in those derivatives and may use them in "risk-mitigating hedging". They "have not determined to provide an exemption" for proprietary trading in those derivatives.

So the exemption gap is in the statute, the current regulation, and the 2014 preamble, and it survives in the post-2019 text that was opened. The sentence that futures trading "must" sit in market-making or hedging is the agencies' description of the two routes they name. Underwriting, customer-driven trades, and the foreign-outside-the-United-States permission remain on the books for activity that meets those tests.

## What was not verified

- Harvey bond-only t-statistics of 2.8–3.1, and the daily R-squared of 0.7–1.2 percent mentioned in the note's ranked-signal paragraph. The opened PDF states the 2 bp and 4 bp effects and larger t-statistics on the equity-minus-bond spread.
- Fleming–Nguyen–Rosenberg coefficients 0.544, 2.569, and 4.853, and non-issuance t-statistics of 0.48–0.65. The opened March 2024 text says 0.18 bp (6-month bill) and 3.23 bp (10-year) per $1 billion for next-week issuance-driven inventory.
- Fleming–Liu–Nguyen endpoints 0.68 and 1.19, and a 0.75 bp drop from 2007–14 to 2015–24. The opened text says about 0.7 to 1.2 bp, and "less than half" after 2014.
- A mutual-fund forecast horizon of 1 to 12 months in Czech, Huang, Lou, and Wang. The paper says one to two months, with no reversal over the following year.
- Menkveld's 24 percent as a share of total rate variance. It is 24 percent of explained variance. The 36.6 percent R-squared was read from an econstor extract, not re-read from the NY Fed PDF.
- The word "toxicity" in Kerssenfischer, Lucke, and Scherrieble, and a sample end date printed as 2025.
- That no Volcker permission other than market-making and hedging can cover a banking entity's Treasury futures. The agencies name those two. The rule still lists others.
