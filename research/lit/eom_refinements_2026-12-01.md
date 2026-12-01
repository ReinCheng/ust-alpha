# Month-end Treasury flows: refinements for EOM-1 (Grok, 2026-12-01)

Grok's web research (brief `research/briefs/eom_extension_research.md`); every claim is Grok's reading of the sources it opened (URLs at the end). Use: candidate refinements for an EOM-1 follow-up (EOM-2), each to be pre-registered before testing.

## 1. Where the projected extension comes from, and how early it is known

Bloomberg keeps two universes. The Returns Universe is frozen for the month and is what index returns are calculated on. The Projected Universe is updated every day and becomes the next Returns Universe on the last business day. That is the object dealers mean by the month-end extension: the jump in index option-adjusted duration when the projected set replaces the old one. The rule is in the Bloomberg fixed-income methodology (rebalancing section): https://data.bloomberglp.com/professional/sites/27/Fixed-Income-Index-Methodology.pdf. The same two-universe language is in the US Treasury index factsheet: https://assets.bbhub.io/marketing/sites/6/5_Factsheet-US-Treasury.pdf.

**There is no free public monthly history for 2010–2026.** A paid Bloomberg index license (terminal fields on the Projected Universe, or the data license) is the direct source. Academic users have not released the file. Martinetti, Soebhag and Verwijmeren (SSRN 7601879, 12 October 2026) say they use duration data “from various sources” for 2003–2024 and do not post the series: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879.

What can be built cheaply, from public inputs, for the **US Treasury** index (bills, STRIPS, TIPS and SOMA holdings are out; minimum maturity is one year):

| Piece | When it is known | Source |
|---|---|---|
| Bonds that will fall through 1 year | First business day of the month. Bloomberg flags them then, rather than on the day they cross 1 year. | Methodology PDF, “Index Flags” discussion, same URL as above |
| New notes and bonds | The day after the auction announcement, typically 3–5 business days before the auction, and before the determination date | Bloomberg lockout note, 24 September 2024: https://assets.bbhub.io/professional/sites/27/2024-09-24-Month-End-Lockout-Client-Announcement-FINAL.pdf |
| SOMA float adjustment | Weekly. NY Fed SOMA reports are usually out Thursday around 4:30 p.m. New York; Bloomberg applies them to the Projected Universe typically on Friday. Auction takedowns by the Fed are removed at issue. | Methodology PDF, float-adjustment section |
| Final membership | Through July 2025, at month-end. From the August 2025 Returns Universe, locked at T−2. The April 2025 start was postponed. | 24 Sep 2024 note above; postponement: https://assets.bbhub.io/professional/sites/27/2025_02_06-Month-End-Freeze-Update1.pdf |
| Final duration weights | Still use month-end prices. A duration-targeted composite is not fully fixed at the T−2 lock. | Same February 2025 note, “Index Definitions Using Price Dependent Values” |
| US Treasury amount-outstanding updates | On or before T−3 | US Treasury Fixed Maturity suite, April 2025: https://assets.bbhub.io/professional/sites/27/BBG-UST-Fixed-Mat-Suite.pdf |

The **US Aggregate** extension is harder. Mortgage-backed securities duration depends on a prepayment model and on prices, so a large part of the Agg number is not known until late. The Treasury index extension is mostly the calendar: time decay, bonds dropping out, and announced supply.

Street point estimates are in dealer notes and in rates headlines, not in a database. They are often out by the morning of the last trading day, and for a refunding month the big 10-year and 30-year additions are known weeks earlier. Examples actually read:

| Month-end the note refers to | Projected extension | How early | URL |
|---|---|---|---|
| January 2020 (note dated 24 Jan 2020, so before month-end) | US Treasuries 0.07 year; MBS 0.06; euro government bonds 0.10. The body says the gilt index was rising 0.29 year. The headline also prints “Gilts −0.29Y”. Those two signs disagree; do not use the gilt figure. | At least a week before 31 Jan 2020 | https://www.linkedin.com/pulse/itc-month-end-extensions-asset-rebalancing-forecasts-david-fuller |
| 31 July 2026 | 0.06 year, “rebalancing at 4pm” | Morning of the last trading day | https://x.com/beth_stanton/status/2083156991929733531 |
| 30 November 2026 | 0.10 year, “rebalancing at 4pm” | Morning of the last trading day | https://x.com/beth_stanton/status/2127384474497487006 |

A cross-provider average, not a month-by-month table: duration extension averages **0.06 to 0.09 years** depending on the index provider, and that average is significant at the 1 percent level (Absolut Research write-up of Martinetti, Soebhag and Verwijmeren, 3 November 2026): https://www.absolut-research.de/detail/n/rebalancing-von-anleiheindizes-als-tradingfaktor.

A desk explanation of the mechanical piece, not a data point: if an index duration starts the month at 4.0 years and nothing is bought, a month of roll-down takes it to about 3.92 (Mortgage News Daily, 18 December 2019): http://www.mortgagenewsdaily.com/postbyid.aspx?PostId=930152.

A Citigroup Reuters note that projected a zero December extension and a publish date of 21 November did not load (https://www.reuters.com/article/idUSN14479606/). It is not used as a dated observation.

## 2. Does a larger extension predict a larger rally?

**Yes in one 2026 paper. The regression slope and its t-statistic were not on any page that opened.** Hartley and Schwarz do not run this regression. They show that the last few days pay, and that life insurers buy on the rebalancing date. They do not interact the return with the size of the extension.

Martinetti, Soebhag and Verwijmeren, “Buying Duration: Index Rebalancing and Price Pressure in Government Bond Markets” (SSRN, 12 October 2026; US and German government-bond futures, 2003–2024):

| Result | Number | Where it was read |
|---|---|---|
| Duration-scaled futures, last trading day | 1.19 bp | Abstract, and the Absolut summary |
| Same, all other days | 0.07 bp | Same |
| Share of the average monthly return earned on the last day | 47% | Same |
| Path | Rises into the pricing snapshot, then partially reverses | Same |
| Extension interaction | “Strengthens with larger duration extensions and higher interest-rate volatility” | Abstract. No coefficient, no t-statistic |
| Average extension | 0.06–0.09 year, significant at 1% | Absolut summary only |
| Futures volume in the 15 minutes before the snapshot | 8.4% of the day’s volume on month-end, 2.7% on other days | Absolut summary |
| US Treasury ETF turnover | About 2% on month-end, under 0.5% on other days | Absolut summary |
| Identification | After Bloomberg moved the US pricing time, US month-end volume and returns moved with it. The German market, whose pricing time did not change, did not move the same way. | Absolut summary |

A secondary summary by Ivan Blanco (19 October 2026) adds two figures that are **not** in the abstract or the Absolut page, so they are unverified against the PDF: about 1.1 bp a year of cost to an index tracker, and about 14 bp a year per unit of duration, before costs, for an investor who can trade the narrow window. https://x.com/iblanco_finance/status/2112208400918393327. The SSRN PDF itself is behind a login; it was not opened.

Hartley and Schwarz, “Predictable End-of-Month Treasury Returns” (22 November 2019; zeros, January 1990–December 2018). PDF: https://www.kristaschwarz.com/EOM.pdf. SSRN: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3440417.

| Result | Number, as printed | t-statistic |
|---|---|---|
| 10-year excess return over the last 3 trading days | 0.25 percent per month, about 3 percent annualized (body). The introduction says “around 20 basis points per month” at the 10-year. Both sentences are in the PDF. | Described as “highly significantly positive.” The table cells did not survive PDF text extraction, so no numeric t is reported here. |
| Sharpe of a long held only for the last few days | Around 1, across maturities, after costs in their cost discussion | Same limitation |
| Other days of the month | Not significantly different from zero, except a smaller positive on the 2-year if the last day or last two days are dropped | As stated by the authors |
| Where it is strongest | Last 3 to 5 days, not the last day alone. The effect rises with maturity. | As stated |
| Hit rate | Positive about 55–70% of the time (their Table 2) | — |
| Subsamples | Positive in every 5-year window in their Table 4, significant in most, including 2015–2018. A break test does not reject stability (p > 0.25). | As stated |
| Quarter-ends and calendar months | Last day is positive in every calendar month at every maturity they show. No month is significant at 1% for all maturities. They do not reject equal means across months (Table 5). | As stated |
| Costs | Typical off-the-run bid-ask 2–3 bp, versus a 10-year gross window on the order of 20–25 bp | Musto, Nini and Schwarz 2018, as cited by Hartley |
| Quantities | Insurers’ net Treasury purchases on the last day exceed any other day, and for the sample the last day alone exceeds the sum of the other days. Insurers who benchmark more tightly buy the bonds that enter the index, on the rebalancing date. The price effect is temporary. Insurers were about 3% of Treasuries at end-2008 ($171bn vs $6.1tn publicly held). | Section 5 of the PDF. Flow t-statistics were not extracted. |
| Bills | Average excess return on 3-month bills over their sample is under 1 bp. This is not a bill effect. | PDF |

A write-up of the same paper with the same 0.25% figure: https://www.cxoadvisory.com/bonds/term-premium-end-of-month-effect/.

## 3. The January 2021 pricing-time change, and where the buying sits now

**What changed.** Bloomberg prices its US-dollar fixed-income indices at 4:00 p.m. ET, not 3:00 p.m. ET. The scope is all USD indices (Aggregate, High Yield, TIPS). Municipals were already at 4:00 p.m. The stated reason is to line the index up with the 4:00 p.m. equity close and with mutual-fund NAV strikes, and to cut tracking error for funds that must price at 4:00.

| Date | Fact | URL |
|---|---|---|
| 30 January 2020 | Bloomberg announced the move and scheduled it for **10 July 2020** | https://www.bloomberg.com/company/press/bloomberg-announces-changes-to-bloomberg-barclays-fixed-income-indices/ and https://www.prnewswire.com/news-releases/bloomberg-announces-changes-to-bloomberg-barclays-fixed-income-indices-300996164.html |
| 14 January 2021 | The change that took effect. NISA, Callan, and the New York Fed all date the implementation to this day, from 3:00 p.m. ET to 4:00 p.m. ET. | NISA, 1 March 2021: https://www.nisa.com/perspectives/what-a-difference-an-hour-can-make/ and the PDF https://www.nisa.com/wp-content/uploads/2021/05/What-a-Difference-An-Hour-Can-Make_NISA-Investment-Advisors-LLC.pdf. Callan: https://www.callan.com/blog/bloomberg-barclays-pricing-time/. NY Fed, below. |
| Delay notice | A Bloomberg notice of the slip from July 2020 to January 2021 was **not** opened. The implementation date is documented by the three sources above. | — |

NISA’s illustration, one Friday: the 30-year yield fell from 2.185% at 3:00 p.m. to 2.112% at 4:00 p.m., more than 7 bp in the hour. Callan cites a move of just over 7 bp in the 30-year between 3:00 and 4:00 p.m. on 26 February (year not stated on the page). Those are single-day examples of how large the hour can be, not average month-end effects.

**CME settlement did not move.** Treasury futures (ZT, Z3N, ZF, ZN, TN, ZB, TWE, UB) daily settlement is the volume-weighted average price of trades from 13:59:30 to 14:00:00 Chicago time, which is 3:00 p.m. ET. https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries and https://www.cmegroup.com/market-data/settlements/settlements-details.html. Before 14 January 2021 the index strike and the futures settlement were the same hour. After that date the index strike is one hour later. Globex is still open at 4:00 p.m. ET, so the futures can be traded around the strike, but the official daily settlement is already fixed.

**Where the volume sits.** Henry Dyer, Michael Fleming and Or Shachar, “Treasury Trading at the Close,” Liberty Street Economics, 22 September 2026. BrokerTec, on-the-run notes and bonds, ten-minute windows, early closes dropped. https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/

| Window | All days | Last trading day of the month |
|---|---|---|
| 2:55–3:05 p.m. ET | 2.3% of daily volume in 2016, 3.4% in 2020, then a plunge in January 2021 | 8.1% in 2016, 12.1% in 2020, then a plunge |
| 3:55–4:05 p.m. ET | 2.5% in 2021, 3.5% in 2025 | 11.6% in 2021, **20.4% in 2025** |

On month-end days in 2025, the half hour from 3:45 to 4:15 p.m. ET is more than a quarter of the day’s BrokerTec volume in the on-the-runs, and about half of that quarter is the five minutes from 3:55 to 4:00 p.m. The 2016 intraday pattern spiked at 3:00 p.m. The 2025 pattern spikes at 4:00 p.m., and from 3:10 p.m. to 5:05 p.m. every five-minute bin is higher than in 2016.

The same post’s predecessors, same authors unless noted:

**“End-of-Month Liquidity in the Treasury Market,” 24 September 2024** (charts revised 8 October 2025; results “somewhat stronger”). BrokerTec benchmark notes and bonds, through 31 July 2024. https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/

- Since 2020, volume on the last trading day is about **46%** higher than the same weekday in the surrounding two weeks. Excluding December, **51%** higher.
- The last trading day of **December** is about **19%** lower, not higher.
- The pattern is essentially absent in daily data before 2015, and it has been growing.
- It is about as strong in the 10-year, which is issued mid-month, as in the 2-year and 5-year, which are issued at month-end. So it is not an auction-day artifact.
- Since 2020, price impact on the last day is about **28%** lower, inside depth about **15%** higher, bid-ask about **2%** narrower.
- Treasury ETF assets grew more than tenfold from 2013 to mid-2024, against about a doubling of Treasuries outstanding.
- Friday volume is about 4% below average in this sample. The last day falls on a Friday about three times as often as on another weekday.

**“End-of-Month Activity Across the Treasury Market,” Fleming, Palash-Mizner and Shachar, 9 October 2025.** FINRA TRACE daily aggregates, 13 February 2023 to 13 June 2025. https://libertystreeteconomics.newyorkfed.org/2025/10/end-of-month-activity-across-the-treasury-market/

| Slice | Volume on the last trading day vs the same weekday nearby |
|---|---|
| All Treasuries | +58% |
| Dealer-to-customer | +73% (table: 72.9) |
| Interdealer | +46% (table: 45.8) |
| Notes and bonds | +63% (62.7). Dealer-to-customer 81.2; interdealer 49.3 |
| Bills | +30% |
| TIPS | +167% (167.4) |
| Floating-rate notes | +220% (219.6). Small base, and the interdealer mean is outlier-sensitive |
| Off-the-run notes and bonds | +104%. Dealer-to-customer +118% |
| On-the-run notes and bonds | +50% |
| Off-the-run, notes/bonds and TIPS together | +108% |
| On-the-run, same | +52% |

Average daily volume in that sample: notes and bonds about $701bn, bills $174bn, TIPS $18bn, FRNs $3bn. Friday volume is about 11% lower. Bloomberg’s write-up of this post repeats the 58% figure: https://www.bloomberg.com/news/articles/2025-10-09/month-end-treasury-trading-trounces-other-days-ny-fed-finds (subscriber page; the takeaway was in the extract).

Corporate TRACE is a cross-check that the same clock change moved customer prints, not a Treasury result. BondWave: the 3:00–3:15 p.m. window was 9.1% of customer corporate volume in 2020 and 4.8% in 2021; the 4:00–4:15 window was 9.0% in 2021 and 12.3% so far in 2025. https://bondwave.com/corporate-bond-volume-shift-more-equitization/

## 4. Other predictable month-end and quarter-end flows

These are separate mechanisms. Some add to a long-duration position. Some go the other way. Effect sizes are what the papers print.

**Pension and balanced-fund rebalancing, sign known in advance.** Harvey, Mazzoleni and Melone, “The Unintended Consequences of Rebalancing,” NBER 33554, March 2025. A 60/40 book of S&P 500 futures and 10-year note futures, 1997–2023. https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf

- A one-standard-deviation **calendar** signal (month-end style): equity returns about **−17 bp** the next day, bond returns about **+2 bp**.
- A one-standard-deviation **threshold** signal (drift beyond a band): equities about **−16 bp**, bonds about **+4 bp**.
- The bond and equity signs are opposite, which is what a rebalance (sell the winner, buy the loser) should do.
- Calendar predictability is present at month-end and absent on other days. Both signals get stronger as quarter-end approaches.
- The price pressure reverses within about two weeks.
- A strategy that trades the signal in futures has a Sharpe above 1 over 1997–2023.
- Their cost estimate for the investors who rebalance is about 8 bp a year, and about $16bn a year if the relevant assets are above $20tn. That is a cost to the rebalancer, not a return to a front-runner.
- The signal is the equity-minus-bond return gap, scaled by weight times one minus weight. It is known before the last day. When equities have outperformed bonds, the flow is into bonds. When equities have underperformed, the flow is out of bonds, which fights the index-extension bid.

The formula and a worked example ($100bn, 60/40, equities +10%, bonds −2%, trade $2.88bn) are in https://www.wealthhubtrading.com/articles/rebalancing-flows-month-end-quarter-end-and-the-pension-bid. Headline dollar amounts from dealers (for example a $23bn equity sell) move with the month and are not a stable parameter. One such note, April 2026, is at https://news.futunn.com/en/post/71965987/goldman-sachs-warns-month-end-equity-and-bond-rebalancing-in. Treat the dollars as that month’s estimate.

**Month-end cash raising, the other direction.** Etula, Rinne, Suominen and Vaittinen, “Dash for Cash,” Review of Financial Studies 33(1), 2020, 75–111. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2528692. Author slides: https://www.aalto.fi/sites/default/files/2021-03/dash4cashpresentation_bi_r.pdf. Institutions that pay pensions and other month-end cash sell assets on T−4, the last day that still settles in time. Equity returns reverse at T−4 (CRSP value-weighted, 1987–2013, on the slides). Bond yields of the 3-year, 10-year and 52-week peak a few days before month-end, so bond returns are high at month-end and at the start of the next month. The slides do not print a basis-point average for the Treasury yield spike; the chart is in basis points and the values were not readable as numbers. Harvey, Mazzoleni and Melone cite this paper for the same cash-raising motive. This flow can sell duration in the days before the index bid. It is a reason to test a late entry rather than a five-day hold.

**Quarter-end bank balance sheets, front end, not the long bond.**

- Jialu Sun and Yuan Tian, “Private Money, Public Debt: Quarter-End Price Pressure in Treasury Bills,” July 2026. Foreign banks cut borrowing from US money funds at quarter-end; the funds buy bills. Short-maturity Treasury yields fall **3–9 bp** on the last day of the quarter versus other days, 2012–2024, with security, policy, auction and issuance controls. A money-fund inflow equal to 1% of the bill market lowers yield spreads by **4.9 bp** (network shift-share). https://afajof.org/management/viewp.php?n=261604
- Benjamin Munyan, “Regulatory Arbitrage in Repo Markets,” 30 December 2015 draft. Non-US banks remove about **$170bn** from US tri-party repo at quarter-end, about 10% of that market, more than double the $76bn drop in the 2008 crisis. https://benny.aeaweb.org/conference/2016/retrieve.php?pdfid=21272&tk=dY7te4DR
- Du, Tepper and Verdelhan, “Deviations from Covered Interest Parity.” One-week CIP deviations jump in the last week of the quarter, one-month deviations in the last month, because those contracts sit on a quarter-end snapshot. European banks report leverage at quarter-end; UK banks use a quarterly average. The conference draft opened here does not print a single “spike of X bp” for the Treasury coupon market. https://www.aeaweb.org/conference/2017/preliminary/paper/ESb5dbs6. SSRN: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2920388

This cluster richens bills and repo and widens the cross-currency basis. It is not evidence for a long in US or WN.

**Japanese fiscal year-end (31 March).** A stable basis-point effect on US coupon yields was not found. One documented episode: from the start of February through 20 March 2021, Japanese investors were net sellers of ¥2.815 trillion ($25.5bn) of foreign bonds, and in February most of the rise in Treasury yields came during Japanese hours (Wall Street Journal, 31 March 2021, Paul J. Davies, Megumi Fujikawa and Frances Yoon): https://www.wsj.com/articles/how-japanese-investors-accelerated-the-treasury-selloff-11617183002. That is a sell, in one window, and it would have worked against a long. Hartley and Schwarz already find the last day positive in March as in every other month, and they do not reject equal month effects. A March dummy is a fair test and, on their evidence, a low-priority one.

Life-insurer fiscal-year commentary in 2025–2026 is about JGBs and hedged foreign bonds, not a measured US Treasury seasonal. Examples read and not used as effect sizes: https://www.reuters.com/markets/wealth/japans-major-life-insurers-plan-trim-yen-bond-holdings-oct-march-2025-10-29/ and https://www.japantimes.co.jp/business/2026/11/25/companies/tokio-marine-boost-currency-overseas-bonds/.

## 5. Ranked refinements for a long-duration futures month-end trade

Each one is decidable with data the desk already has, or with a series that can be built before the trade. Cuts (terciles, vol thresholds) have to be fixed on the development sample and then frozen.

1. **Split the clock on 14 January 2021, and stop judging the trade by the CME settlement alone.** From that date, enter on the last trading day in time to be long into 3:45–4:00 p.m. ET, and exit into or just after the 4:00 p.m. cash strike. Before that date, the same rule is the 3:00 p.m. ET window, which is the futures settlement window (13:59:30–14:00:00 Chicago). After that date a settlement-to-settlement return ends an hour before the strike, and the next settlement mixes the partial reversal with the overnight. Sources: Liberty Street Economics, 22 September 2026; NISA, 1 March 2021; CME settlement procedure; Soebhag, Verwijmeren and Martinetti (the return peaks at the snapshot, partially reverses, and moved when Bloomberg moved the US clock and not the German clock).

2. **Scale by the projected US Treasury extension, known before the trade.** Size up when the projected extension is large, stand down when it is near zero or negative. The sign of the interaction is in Soebhag, Verwijmeren and Martinetti. The slope is not published in the pages opened here, so the first job is to build the series (section 1) and estimate the slope on development data only. Do not use the Aggregate extension for this until the MBS piece is shown to be known early enough. The July 2026 and November 2026 headlines (0.06 and 0.10 year) and the January 2020 ITC print (Treasuries 0.07) are the order of magnitude.

3. **Use the long contracts.** Hartley and Schwarz: the excess return rises with maturity, the 10-year 3-day window is about 0.25% a month, and bill excess returns are under 1 bp. Express the overlay in US and WN (ZB, UB), and test TY and TN as the sector that absorbs a new 10-year in refunding months. The Bloomberg news story of 29 May 2023 states the refunding mechanism (new 10s and 30s entering the Treasury index) but is not a test: https://www.bloomberg.com/news/articles/2023-05-29/long-dated-treasury-futures-rally-in-wake-of-debt-ceiling-accord.

4. **Keep two trades separate.** The Hartley and Schwarz trade is a 3-to-5-day long, Sharpe around 1, gross on the order of 20–25 bp at the 10-year, and it is not only the last afternoon. The Soebhag trade is the last day, and inside that day the last minutes before the strike, with a partial give-back after. An intraday book should test the second. A slower book can keep the first. Adding them without a split will hide which one survives the desk’s cost.

5. **Drop December, and drop early-close month-ends.** Since 2020 the last session of December has had about 19% less volume, not more (Liberty Street Economics, 24 September 2024). The 2026 strike-time study excludes early closes. A month whose last session closes at 1:00 p.m. ET does not have a 4:00 p.m. strike.

6. **Condition on the equity-minus-bond gap, especially at quarter-end.** Harvey, Mazzoleni and Melone: +2 bp of bond return the next day per standard deviation of the calendar signal, +4 bp for the threshold signal, and the calendar effect lives at month-end and strengthens into quarter-end. The gap is known before the last day. When stocks have lagged bonds, this flow is a bond sale and should shrink or flip the long. Their sample is 10-year note futures, so the test belongs on TY first, then on the long end.

7. **Enter late if the multi-day window is kept.** Etula, Rinne, Suominen and Vaittinen: the cash-raising sale is around T−4, and Treasury yields are high a few days before month-end. Hartley and Schwarz still find the premium in the last 3–5 days. The combination to test is a shorter window (last day, or last two) against their 3-day and 5-day baselines, with the entry clock fixed in advance.

8. **Do not import the bill quarter-end into this trade.** Sun and Tian: bill yields fall 3–9 bp on the last day of the quarter. That is a front-end richening from money-fund demand. It is a candidate STIR study. It is not a reason to add US or WN.

9. **A sector tilt inside the long, only if the extension series says which sector is extending.** Customer volume is larger, in percent, in off-the-run notes and bonds (+104%, and +118% dealer-to-customer) than in on-the-runs (+50%) (Liberty Street Economics, 9 October 2025). The liquid expression is still the futures. A curve or fly that is long the sector whose projected index weight rises, and short the sector that is rolling out under 1 year, is the direct index trade. No paper opened here reports a t-statistic for that fly. Rank it under the outright until the sector extension is measured.

10. **Scale by rate volatility only after the extension scale is in.** Soebhag, Verwijmeren and Martinetti say the price pressure is stronger when interest-rate volatility is higher. A trailing futures volatility known before the last day is a legal conditioner. There is no published coefficient. Put it behind the extension interaction so the two are not fit together on the same sample.

11. **March and the Japanese fiscal year, as a negative control.** Hartley and Schwarz do not find March special. The 2021 Japanese selling episode is one window and a sell. Test a March interaction. Expect it to fail. Do not put it in the live rule on the evidence in hand.

12. **Insurer benchmarking, research only.** Hartley and Schwarz show that insurers who track the index buy the bonds that are added, on the rebalancing date. That test needs NAIC CUSIP transactions. It is not a conditioner that is known in real time. Leave it as a check on the mechanism.

## Gaps

- The SSRN PDF of Martinetti, Soebhag and Verwijmeren was not opened. The extension slope, its standard error, and the 1.1 bp and 14 bp figures are missing or second-hand.
- Hartley and Schwarz’s numeric t-statistics are in tables whose text extraction failed. The paper’s own words (“highly significantly positive,” Sharpe around 1, p > 0.25 on breaks) are what is cited.
- No free month-by-month Bloomberg extension file for 2010–2026 was found. The three point estimates above are illustrations, not a sample.
- The Bloomberg notice that moved the pricing change from 10 July 2020 to 14 January 2021 was not found. The implementation date is from NISA, Callan and the New York Fed.
- Japanese, Chinese and Korean desk sources were searched and did not produce a historical extension table or a fiscal-year effect size for US coupons. The social sources that did show up are the Stanton estimates and the Blanco summary of the 2026 paper.
- Etula, Rinne, Suominen and Vaittinen’s Treasury yield chart was not readable as a basis-point average.

## URLs opened

- https://www.kristaschwarz.com/EOM.pdf
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3440417
- https://www.cxoadvisory.com/bonds/term-premium-end-of-month-effect/
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7601879
- https://www.absolut-research.de/detail/n/rebalancing-von-anleiheindizes-als-tradingfaktor
- https://x.com/iblanco_finance/status/2112208400918393327
- https://x.com/SSRN/status/2112967149983498455
- https://x.com/beth_stanton/status/2083156991929733531
- https://x.com/beth_stanton/status/2127384474497487006
- https://www.linkedin.com/pulse/itc-month-end-extensions-asset-rebalancing-forecasts-david-fuller
- http://www.mortgagenewsdaily.com/postbyid.aspx?PostId=930152
- https://data.bloomberglp.com/professional/sites/27/Fixed-Income-Index-Methodology.pdf
- https://assets.bbhub.io/marketing/sites/6/5_Factsheet-US-Treasury.pdf
- https://assets.bbhub.io/professional/sites/27/2024-09-24-Month-End-Lockout-Client-Announcement-FINAL.pdf
- https://assets.bbhub.io/professional/sites/27/2025_02_06-Month-End-Freeze-Update1.pdf
- https://assets.bbhub.io/professional/sites/27/BBG-UST-Fixed-Mat-Suite.pdf
- https://www.bloomberg.com/company/press/bloomberg-announces-changes-to-bloomberg-barclays-fixed-income-indices/
- https://www.prnewswire.com/news-releases/bloomberg-announces-changes-to-bloomberg-barclays-fixed-income-indices-300996164.html
- https://www.nisa.com/perspectives/what-a-difference-an-hour-can-make/
- https://www.nisa.com/wp-content/uploads/2021/05/What-a-Difference-An-Hour-Can-Make_NISA-Investment-Advisors-LLC.pdf
- https://www.callan.com/blog/bloomberg-barclays-pricing-time/
- https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/
- https://libertystreeteconomics.newyorkfed.org/2025/10/end-of-month-activity-across-the-treasury-market/
- https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/
- https://ideas.repec.org/p/fip/fednls/103802.html
- https://x.com/LibertyStEcon/status/1976269222570283490
- https://www.cmegroup.com/market-data/settlements/settlements-details.html
- https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries
- https://bondwave.com/corporate-bond-volume-shift-more-equitization/
- https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf
- https://www.wealthhubtrading.com/articles/rebalancing-flows-month-end-quarter-end-and-the-pension-bid
- https://news.futunn.com/en/post/71965987/goldman-sachs-warns-month-end-equity-and-bond-rebalancing-in
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2528692
- https://www.aalto.fi/sites/default/files/2021-03/dash4cashpresentation_bi_r.pdf
- https://afajof.org/management/viewp.php?n=261604
- https://benny.aeaweb.org/conference/2016/retrieve.php?pdfid=21272&tk=dY7te4DR
- https://www.aeaweb.org/conference/2017/preliminary/paper/ESb5dbs6
- https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2920388
- https://www.wsj.com/articles/how-japanese-investors-accelerated-the-treasury-selloff-11617183002
- https://www.bloomberg.com/news/articles/2025-10-09/month-end-treasury-trading-trounces-other-days-ny-fed-finds
- https://www.bloomberg.com/news/articles/2023-05-29/long-dated-treasury-futures-rally-in-wake-of-debt-ceiling-accord
