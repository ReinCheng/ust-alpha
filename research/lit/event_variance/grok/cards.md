# Event variance premium in Treasury and SOFR options (Grok, 2026-12-07)

Read on 2026-12-07. No account was created and no terms page was accepted. A number below is from a page that rendered on that read. A search snippet that was not on a rendered page is not used. Where a paywall or a login stopped the article, only the sentences that rendered are used. My own ratios are labeled as mine. They are not printed in the papers.

The candidate rule, called EVP-1 in an internal note, sells a one-day at-the-money straddle on the 10-year weekly option at the settlement before an employment-report Friday or an FOMC Wednesday, delta-hedges, and holds to expiry. This card is the public evidence for that design. It is not a backtest.

## 1. Papers, and the line "t 4.3"

No opened paper prints a t-statistic of 4.3, or the words "t 4.3", for a payroll-day variance premium in ZN options.

The internal note that uses that phrase is `research/signals/QUEUE_proposal_2026-12-04b.md` (4 December 2026). In the ranking it says a peer-reviewed paper has an incremental payroll-day variance premium in ZN options "at about t 4.3", and it does not name the paper in that sentence. Later on the same page the note prints Wright's Table 5: employment, 10-year, coefficient 0.077 with standard error 0.018. The ratio 0.077 / 0.018 is 4.28, which rounds to 4.3. That ratio is the note's arithmetic. Wright does not report it.

The paper that matches the design is Jonathan H. Wright, "Event-day Options", NBER Working Paper 28306, December 2020. The PDF opened is https://www.nber.org/papers/w28306.pdf. NBER working papers are not peer-reviewed. The NBER landing page, opened the same day, lists a published version: Jonathan H. Wright, 2025, "Event-Day Options", *Journal of Time Series Analysis* 46(6), pages 1085–1097, first published 27 January 2025, DOI 10.1111/jtsa.12819. The Wiley PDF was not opened. Whether the journal reprints Table 5 unchanged is unverified.

### Wright, NBER WP 28306, the text that was read

Design, from the PDF. Friday weeklies on 5-year, 10-year and 30-year Treasury futures, and on E-mini S&P 500 futures, since 2011, expiring at 2 p.m. Central. Wednesday weeklies on the same underlyings since 2017. Implied variance is the settlement the night before expiry. The event dummy is that night: an employment report for a Friday expiry, an FOMC announcement for a Wednesday expiry. November FOMC meetings that ended on a Thursday are excluded. CPI is not in the paper. Implied variance is not annualised. It is in price, not yield. Realised variance is the sum of squared five-minute log futures returns on the expiry day. He does not trade a straddle and he does not delta-hedge. Costs are not subtracted.

Table 2. Extra implied variance on the event, coefficient γ in equation (3.1), Newey–West lag 6. Standard error in parentheses. Employment sample January 2011–August 2020. FOMC sample June 2017–August 2020.

| Event | 5-year | 10-year | 30-year | S&P 500 |
|---|---|---|---|---|
| FOMC | 0.042** (0.018) | 0.066*** (0.011) | 0.144*** (0.025) | 0.241** (0.115) |
| Employment | 0.055*** (0.016) | 0.233*** (0.037) | 0.631*** (0.086) | 0.423* (0.223) |

The prose says the 10-year FOMC coefficient "is 0.065 percentage points". The table cell is 0.066. He says 0.065 "corresponds to a standard deviation of 25 basis points in price terms" and, with duration "around 6 years", "a little more than 4 basis points" in yield. One, two and three asterisks are 10, 5 and 1 percent.

Table 5. Coefficient γ in equation (4.2), same samples and the same Newey–West lag. He calls γ the average variance risk premium.

| Event | 5-year | 10-year | 30-year | S&P 500 |
|---|---|---|---|---|
| FOMC | 0.019 (0.020) | 0.031** (0.015) | 0.116*** (0.034) | 0.248*** (0.076) |
| Employment | 0.028*** (0.010) | 0.077*** (0.018) | 0.177*** (0.046) | 0.204** (0.100) |

The 10-year employment cell is the one behind the internal "t 4.3". My ratio of that cell to its standard error is 4.28. My ratio for the 10-year FOMC cell is 2.07. My ratio for the 30-year FOMC cell is 3.41. The 5-year FOMC cell is not starred.

**The sign of equation (4.2) does not match the prose.** I read the equation on the PDF page, not only in the text layer. It is printed as

RVt − IVt = α + lags + γ Et + εt.

A positive γ on that left-hand side means realised variance exceeds implied variance by more on event days. That is a loss to a seller of variance. The prose says the premia "are estimated to be positive" and that, for five- and ten-year futures on FOMC days, "about half of the typical increase in options-implied variance is a variance risk premium". Half of the Table 2 10-year FOMC cell 0.066 is 0.033, next to the Table 5 cell 0.031. My ratio of Table 5 to Table 2 is about 0.47 for 10-year FOMC and about 0.33 for 10-year employment (0.077 / 0.233). The "half" and the "small share" sentences match those ratios only if γ is the part of the implied-variance increase that is not matched by higher physical variance. That reading is the opposite of the printed left-hand side. The journal PDF was not opened, so I cannot say whether the journal corrected the equation. A short straddle earns this coefficient only under the prose reading.

Other facts on the same PDF. Table 1, 2019 average daily volume, from the CME 2019 Options Review: Friday 10-year 140,064; Wednesday 10-year 21,262. Two-year Friday weeklies had 2019 average daily volume of 142 and were dropped because settlements were often the minimum tick. Figure 1, as described in the text: 10-year FOMC event standard deviation around 45 basis points in price at the March 2018, June 2019 and June 2020 meetings; jobs-day 10-year standard deviation around 50 basis points in price until the end of 2016, then lower. He does not call that a decay of the premium. He says uncertainty about the Fed's reaction to payrolls likely declined after large-scale asset purchases. On FOMC days the Treasury futures realisation "was never in either the top decile" or the bottom decile of the option-implied distribution. Strikes before 2016 were 50 cents; after that, 25 cents on the five- and ten-year. Options expire at 3 p.m. New York, so the press conference, which starts at 2:30, is truncated.

He does not report a sample that starts in 2015, a CPI row, a delta-hedged profit, or a cost.

### Implied-volatility crush in Treasury options, not a one-day premium

These papers measure the drop in implied volatility after the release. They do not estimate realised minus implied on the event day.

**Beber and Brandt, NBER Working Paper 9914, August 2003**, PDF opened: https://www.nber.org/system/files/working_papers/w9914/w9914.pdf. Published as Alessandro Beber and Michael W. Brandt, 2006, "The effect of macroeconomic news on beliefs and preferences: Evidence from the options market", *Journal of Monetary Economics* 53(8), 1997–2039. The journal PDF was not opened. The working paper uses tick transactions in CBOT options on Treasury bond futures, January 1995–December 1999, American options, open-outcry hours. Ten releases, including CPI, non-farm payrolls and FOMC. The abstract says announcements "reduce the uncertainty implicit in the second moment" of the option-implied state-price density "regardless of the content of the news". The regression table that would give the size of that drop did not render as numbers I could copy, so no coefficient is quoted. This is a 30-year bond-futures option, not a 10-year weekly, and the sample ends in 1999. It is not net of costs and it is not a delta-hedged holding to expiry.

**Beber and Brandt, 2009, "Resolving Macroeconomic Uncertainty in Stock and Bond Markets", *Review of Finance* 13, 1–45.** Wright cites this paper for the VIX falling after FOMC meetings. The PDF was not opened. No figure from it is used.

**Ederington and Lee, 1996, "The Creation and Resolution of Market Uncertainty: The Impact of Information Releases on Implied Volatility", *Journal of Financial and Quantitative Analysis* 31(4), 513–539.** The JSTOR abstract and the Cambridge abstract rendered. The full text did not. The abstracts say the implied standard deviations are from "T-Bond, Eurodollar, and Deutschemark options", and that scheduled releases, "such as the employment report and the PPI", are impounded in the pre-release implied standard deviation, which then declines. Sample years, the size of the decline, and a t-statistic were not on the pages that rendered.

Wright also cites Amengual and Xiu (2018) and Andersen, Fusari and Todorov (2017) for equity or S&P weekly options after FOMC. Those PDFs were not opened. They are not Treasury-option results.

### Eurodollar options, and the absence of a SOFR event premium

**Bauer, Lakdawala and Mueller.** The PDF opened is Federal Reserve Bank of San Francisco Working Paper 2019-12, "Market-Based Monetary Policy Uncertainty", this version 20 February 2021: https://www.frbsf.org/wp-content/uploads/wp2019-12.pdf. The published article is *Economic Journal* 132(644), May 2022, DOI 10.1093/ej/ueab086. The journal PDF was not opened. Numbers below are from the February 2021 working paper, including its appendix.

The uncertainty measure is the model-free conditional standard deviation of future three-month LIBOR, from Eurodollar futures and options. It is not a Treasury futures option. Baseline sample: 197 scheduled FOMC announcements, January 1994–September 2020, excluding July 2007–June 2009. Table 2: the one-year measure falls by 0.016 percentage points on those days, t-statistic −8.94 (White). The text calls this "1.6 basis points". Uncertainty falls on 188 of 229 announcements in the wider set that includes unscheduled meetings (82 percent). Appendix D.3: the employment report is associated with a decline of 0.8 basis points, "about half" the scheduled-FOMC decline of 1.6 basis points. No CPI coefficient of that size was in the sentences read.

Appendix C compares option-implied FOMC jump volatilities with the historical standard deviation of three-month LIBOR changes on FOMC days, "only 1.5 bps". Table C.3 is the trading rule closest to EVP-1, on Eurodollar options rather than ZN weeklies. At-the-money straddles, close the day before a scheduled meeting to the close on the meeting day. Not delta-neutral: the text says a delta-neutral book "is possible but in our case not necessary". Settlement prices. Transaction costs "not systematically" included. Sample as above, 197 meetings for ED1–ED5 and 194 for ED6.

Long-straddle relative returns, in percent. The Sharpe ratio in the table is for the short straddle, annualised by multiplying the per-meeting Sharpe by 8.

| Contract | Mean, percent | t-statistic | Short Sharpe |
|---|---|---|---|
| ED1 | −9.1 | −10.8 | 2.2 |
| ED2 | −4.5 | −10.5 | 2.1 |
| ED3 | −3.0 | −9.2 | 1.8 |
| ED4 | −2.3 | −7.8 | 1.6 |
| ED5 | −2.1 | −8.0 | 1.6 |
| ED6 | −1.6 | −6.8 | 1.4 |

Absolute returns, which are in basis points of the rate, have means around −1.3 to −1.4. For ED1 the absolute mean is −1.3 basis points, t-statistic −10.2, short Sharpe 2.1. The text says quoted bid-ask spreads on the near contracts are "typically on the order of 0.5 to 1.0 basis points" and "eat up most of the returns". A split of the straddle Sharpe at 2015 was not in the paper. A footnote says unreported pre-crisis and post-crisis samples are "very similar", with "slightly larger Sharpe ratios before" the crisis.

**SOFR options.** No opened paper estimates an event variance premium, or a short-straddle return, in SOFR options around payrolls, CPI or FOMC. The San Francisco Fed series page, opened the same day and marked updated 30 November 2026, says the Bauer–Lakdawala–Mueller calculation uses Eurodollar futures and options until September 2022 and "SOFR futures and options starting in October 2022". That page does not report an event premium. https://www.frbsf.org/research-and-insights/data-and-indicators/market-based-monetary-policy-uncertainty/

### What is not an event-day premium

**Choi, Mueller and Vedolin, author version November 2016, "Bond Variance Risk Premiums".** Opened at https://wrap.warwick.ac.uk/id/eprint/94008/1/WRAP-bond-variance-risk-premiums-Mueller-2017.pdf. Published *Review of Finance* 21(3), 1 May 2017, 987–1022. The Oxford PDF was not opened. This is the unconditional variance premium in quarterly and serial Treasury futures options, not an announcement dummy.

Data: 30-year from October 1982, 10-year from May 1985, 5-year from June 1990, all through May 2012. Baseline results June 1990–May 2012. One-month short variance swap, excess return about 27.6 percent a month on 10-year futures (t-statistic 12.71), 21.2 percent on 30-year (t 8.98), 18.7 percent on 5-year (t 6.61). Annualised Sharpe "just below two". The long one-month delta-hedged at-the-money 10-year straddle "is around −7%" with t-statistic 4.91 and annualised Sharpe "around 1.05". Bid-ask spreads cut variance-swap average returns "by around 3%" and leave Sharpe ratios "above one". The sample ends in May 2012, before Friday weeklies and before 2015. It is not an event-day test.

**Londono and Samadi, International Finance Discussion Paper 1376, this version June 2023.** PDF opened: https://www.federalreserve.gov/econres/ifdp/files/ifdp1376.pdf. This is daily options on the S&P 500, January 2017–May 2023, not Treasury futures options. An internal note had described a 44 percent variance-premium gap as a result for 5-year and 10-year Treasury options. The paper that prints the 44 percent is this equity paper. The introduction says variance risk premia for options spanning FOMC releases are "44% larger than for control options." The body says variance risk premia are "up to 63 basis points larger (FOMC), a 44% increase from control options." At-the-money implied volatility is 44 basis points (GDP) to 134 basis points (FOMC) above neighbouring expirations. The variance risk premium is implied variance minus a trailing average of five-minute realised variance. Costs of trading the premium are not subtracted. The AEA 2024 program link named in the internal note was not opened as a paper.

## 2. The same facts, one row per source

"Gross" means the paper does not subtract a bid-ask. "Post-2015" means a reported coefficient whose sample is entirely after 2015, or a reported split at 2015. A sample that merely overlaps 2015 is marked "overlaps".

| Source | Sample | Contract | Gross or net | Delta-hedged | Size | Statistic | After 2015 |
|---|---|---|---|---|---|---|---|
| Wright 2020, Table 5, NBER PDF | Employment Jan 2011–Aug 2020; FOMC Jun 2017–Aug 2020 | CME Friday and Wednesday weeklies on 5y, 10y, 30y Treasury futures | Gross of costs | No. Five-minute realised variance versus the night-before implied variance | 10y employment γ 0.077; 10y FOMC γ 0.031. Units are non-annualised price variance, percentage points | Newey–West SE 0.018 and 0.015. My ratios 4.28 and 2.07. He does not print a t | FOMC sample is entirely after 2015. Employment overlaps 2015. No split. CPI not estimated |
| Beber and Brandt 2003 WP (JME 2006) | Jan 1995–Dec 1999 | CBOT options on Treasury bond futures | Not a premium | No | Uncertainty falls after the release. Coefficient not copied: the table did not render | Not quoted | No. Sample ends 1999 |
| Ederington and Lee 1996 | Years not on the abstract | T-bond, Eurodollar, and Deutschemark options | Not a premium | No | Pre-release implied standard deviation falls after scheduled news | Not on the pages opened | No |
| Bauer, Lakdawala, Mueller, SF WP Feb 2021, Table C.3 | Jan 1994–Sep 2020, ex Jul 2007–Jun 2009 | Eurodollar options, ED1–ED6 | Gross. Text says 0.5–1.0 bp spreads would eat most of the absolute return | Not delta-neutral | ED1 long straddle −9.1 percent, absolute −1.3 bp | t −10.8 (relative), short Sharpe 2.2 | Overlaps. No 2015 split. Unreported pre/post-crisis Sharpes "slightly larger" before the crisis |
| Bauer et al., Table 2 | Same 197 scheduled meetings | Eurodollar options, one-year uncertainty | A change in implied uncertainty, not a trading profit | No | −1.6 bp on FOMC days; employment −0.8 bp in Appendix D.3 | t −8.94 on the −1.6 bp | Overlaps. SEP meetings in 2012–2018 account for most of the drop in that window |
| Choi, Mueller, Vedolin, Nov 2016 author version | Jun 1990–May 2012 | 5y, 10y, 30y Treasury futures options, one month | Variance-swap returns cut by about 3 percent of return for the spread; straddle figure in the introduction is before that sentence | Yes for the straddle | Long 10y delta-hedged ATM straddle about −7 percent a month | t 4.91, Sharpe about 1.05 | No. Ends May 2012. Not an event dummy |
| Londono and Samadi, IFDP 1376, Jun 2023 | Jan 2017–May 2023 | Daily S&P 500 options | Gross | No trade | FOMC-spanning variance risk premium 44 percent, or up to 63 bp, above neighbours | Clustered by release date. The t-statistic was not in the sentences read | Yes, but it is equity, not Treasury |

## 3. Practitioner pages

No opened CME or broker page reports a realised move against the implied move of a Treasury weekly straddle on payroll, CPI or FOMC days. The public event-volatility calculator asks for a login. No account was created. https://www.cmegroup.com/tools-information/quikstrike/event-volatility-calculator.html

**CME, "Hedging Event Risk with Weekly Treasury Options".** Opened 7 December 2026. The page has no byline date. The charts run through 28 October 2020 and the text says the US election "is less than a week away", so the page is from the last week of October 2020. https://www.cmegroup.com/education/articles-and-reports/hedging-event-risk-with-weekly-treasury-options.html

- "The latter are commonly used for non-farm payroll days." The former are Wednesday weeklies, used for FOMC meetings.
- 2019 weekly Treasury options average daily volume "hit a record 237K", "22%" of all Treasury options volume.
- Wednesday weeklies, "launched in 2017", averaged 52,000 contracts on FOMC days in 2019, against an annual average of 32,000 ("+61%").
- Friday weeklies averaged 418,000 contracts on non-farm payroll days in 2019, against an annual average the same paragraph gives as 204,000. Exhibit 2 on the same page says a record 205,000 a day in 2019. Both figures are on the page.
- Wednesday weeklies expire at 2:00 p.m. Central and do not allow contrary instructions. Friday weeklies allow contrary instructions.
- The numerical examples (a futures price of 138, a call sold for 1.5 points) are labeled hypothetical. They are not a payroll straddle.

**CME, "Hedging Weekend Event Risk with Monday Weekly Treasury Options", author fragment Chris Farran.** Opened the same day. No byline date. The text gives the funds-rate target "as of 1 Nov 2023" and the chart files are named with "23-nov". https://www.cmegroup.com/education/articles-and-reports/hedging-weekend-event-risk.html

- Wednesday weeklies are used for CPI, FOMC and elections. "Friday Weeklies are commonly used for nonfarm payroll (NFP) days".
- Weekly Treasury options average daily volume rose "from about 125,000 contracts in 2020 to 347,000 contracts in 2023".
- ADV on CPI days and on FOMC days is "53% and 13% higher, respectively, than total YTD ADV." The page's next sentence says Friday-weekly "ADV for NFP days is 121% than ADV YTD." Exhibit 5 is titled as Wednesday weeklies against non-farm payroll days. The page does not reconcile the title with the sentence.
- The long-straddle example (call at 3 points, put at 2 points, futures at 109) is hypothetical.

**CME, "Treasury Options Skew June 2025".** A search extract named payrolls on 6 June 2025, CPI on 12 June and the FOMC on 18 June, and a TY CVOL range. The article body was not opened, so those figures are not used.

**X, 5 May 2016, 15:24 UTC, @g_coz.** https://x.com/g_coz/status/728244060599672837

The post is two clauses: "Week 1 atm zn straddle 130.5 strike is 31/33" and "last 6 pre nfp have averaged 39.75".

The post does not say the units. Treasury option premiums on CBOT are quoted in 64ths of a point. Under that convention, 31/33 is a two-tick market in the straddle and 39.75 is the average premium, in 64ths, of the previous six pre-payroll straddles. That unit reading is mine. The post is one observation in May 2016. It is not a bid-ask study.

A Latest search on 7 December 2026 for ZN or Treasury options with payroll, CPI or FOMC and a straddle did not return another post that stated an implied move against a realised move in Treasury options. The other rendered post was an equity CPI note and is not used.

## 4. Bid-ask width of Treasury futures options, 2010–2024

**Not found** as a measured at-the-money width, in ticks, for `OZN` or for 10-year weekly options, in any academic paper or CME liquidity report opened for 2010–2024.

What was opened, and what it is not:

- Wright's PDF gives 2019 average daily volume and says two-year weekly settlements were often the minimum tick. A minimum tick is the price grid. It is not a bid-ask.
- Choi, Mueller and Vedolin say bid-ask spreads reduce one-month variance-swap returns by around 3 percent of the return, June 1990–May 2012. They do not print a width in ticks.
- The 5 May 2016 post above is the only opened quote of a ZN straddle market. It is one strike on one day, and the units are not stated in the post.
- Cash Treasury and Treasury **futures** bid-ask papers that rendered in search (Adrian, Fleming and Vogt; the September 2020 FEDS note on March 2020 quoted spreads) are the futures or the cash note, not the option. They were not used as an option width.
- A CME US Treasury product page appeared in search with the words "tight bid/ask spreads" and no tick count. That page was not opened, so the phrase is not a measured width. The 2024 rates liquidity review that appeared in search is a futures cost, and the PDF was not opened, so it is not quoted.
- Quantitative Brokers, 8 January 2021, "Microstructure of Treasury Futures and Options on Treasury Futures: From 2015 Until Now", is behind a form. The form was not filled in. No figure from it is used.
- Bauer, Lakdawala and Mueller give 0.5 to 1.0 basis points as a typical quoted spread on near-term **Eurodollar** at-the-money options, in the February 2021 working paper. That is not an `OZN` width, and it is in rate basis points, not option ticks.

## 5. Known failures

No opened page gives the profit and loss of a delta-hedged at-the-money short straddle in 10-year Treasury futures options on a named payroll day, on the March 2020 FOMC meetings, or on a 2022 CPI day.

What did render:

**Inside Wright's own sample.** The June 2020 employment report was "over 10 million stronger than expected". He says those COVID surprises "did not produce outsized responses in asset prices", and the options-implied event standard deviation "was not extraordinarily large". That is a large payroll surprise that did not become a large Treasury move. It is not a measured short-straddle loss. March 2020 sits inside the August 2020 end of his sample and is not broken out.

**13 September 2022, CPI.** Two wires, both opened:

- Reuters, 13 September 2022, "U.S. yields jump after CPI surprises to upside in August": the 10-year yield "rose 5.9 basis points to 3.422%". The two-year "spiked to" 3.794%. CPI "rose 0.1%" on the month against a forecast of a 0.1 percent decline, and 8.3 percent on the year against 8.1 percent. https://www.reuters.com/markets/us/treasury-yields-rise-after-cpi-surprises-upside-august-2022-09-13/
- A Reuters market wrap the same afternoon, as rendered on CNBC: the 10-year note "fell 19/32 in price to yield 3.4351%, from 3.362%"; the two-year "fell 10/32 in price to yield 3.7371%, from 3.571%". https://www.cnbc.com/2022/09/13/forex-markets-currencies-us-dollar-inflation-euro-interest-rates.html

The two 10-year closes differ by about 1 basis point, and the reported changes differ. Both are cash yields. Neither is an option result. A futures-option straddle loss that day was not found.

**13 October 2022, CPI.** Reuters, 13 October 2022: the 10-year yield "rose 14 basis points to 4.042%". CPI rose 0.4 percent on the month against a forecast of 0.2 percent. Core CPI was 6.6 percent on the year. https://www.reuters.com/article/world/us-yields-jump-after-hot-cpi-points-to-bigger-rate-hikes-idUSL1N31E196/ Again, a cash yield, not an option profit and loss.

**15 March 2020 and 3 March 2020, emergency FOMC meetings.** A page with an option-implied versus realised variance, or a short-volatility loss in Treasury futures options, was not found on this pass. MOVE index levels and swaption-desk losses are a different book and are not used here.

## Gaps

- The *Journal of Time Series Analysis* PDF of Wright (2025) was not opened. The sign conflict in equation (4.2) of the NBER PDF is unresolved until that PDF, or the author's code, is read.
- Ederington and Lee (1996), Beber and Brandt (2009), and the Oxford PDF of Choi, Mueller and Vedolin were not opened.
- No SOFR-option event premium was found. The San Francisco Fed series uses SOFR options from October 2022 and does not publish the premium.
- No CPI event variance premium in Treasury futures options was found.
- No academic or CME report of the at-the-money `OZN` or weekly bid-ask in ticks for 2010–2024 was found. The social lane was searched. It returned one 2016 straddle quote and no width study.
- X Latest on 7 December 2026 did not return a measured Treasury-option loss on a named event day.
