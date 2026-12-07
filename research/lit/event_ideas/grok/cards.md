# Event and mechanism cards (Grok, 2026-12-07)

Scope: strategies in Treasury futures, SOFR futures, or Fed funds futures that a desk could add as sleeves. The book already admits one sleeve, the month-end duration bid. Costs are about one tick per round trip at USD 3k DV01.

A card is here only if it is not the rule already studied under the ids in the brief. Cousins that were studied are in the last section, with the reason they are not proposed again.

Four tests, applied strictly:

- (a) a named counterparty or a mechanism that says who loses and why they keep doing it
- (b) a known clock or a public event
- (c) a net Sharpe or a t-statistic in a paper, a central-bank note, or a credible practitioner source, on a sample that includes years after 2010
- (d) the price leg can be built from 1-minute Treasury futures (ZT, ZF, ZN, TN, ZB, UB), SR3, ZQ, ZN option open interest, auction results, Fed operations, and the BLS, 10:00, and FOMC calendars

"Yield bp" is a basis point of yield. "Price bp" is a basis point of price return. They are not the same. On a 10-year note with modified duration near 7 to 8, 1 yield bp is on the order of 7 to 8 price bp. That conversion is a scale check.

Only the first card clears all four tests with a futures t-statistic I could read off the page. The next cards clear three and fail or weaken one. They are ranked by the net Sharpe a sleeve could plausibly have after one tick, then by how different the rule is from the studied list. None of them is a Sharpe 2 sleeve on its own. The target book Sharpe of 2 to 3 still has to come from breadth.

My own Sharpe arithmetic is labeled as mine. It is not in the papers.

## Rank

| Rank | Card | Clears | What I would expect after one tick |
|---|---|---|---|
| 1 | Pre-FOMC overnight, Tokyo open to London close, long ZN | (a) weak, (b) (c) (d) | Gross Sharpe near 0.6 on 2004–2025 futures arithmetic; live edge may have moved to the announcement day after March 2022 |
| 2 | Post-GFC path after a Fed shock: follow easings, fade the later part of tightenings | (a) (b) (d); (c) qualitative only | Unknown. Overlaps the studied post-FOMC drift. A sign restriction, not a new book |
| 3 | Size the release jump by disagreement and policy uncertainty | (b) (d) partial; (a) weak; (c) direction only | Not a slow residual. A gate on studied release trades |
| 4 | FOMC minutes, three weeks after the meeting | (b) (d); (a) weak; (c) volatility, not a trading t-stat | Near zero. Minutes surprises are the smallest FOMC print |
| 5 | ECB decision day, US yields follow Bunds inside two hours | (b) (c) prose; (a) weak; (d) fails without Bunds | Near zero if the entry is after the two-hour window |
| 6 | Quarter-end repo spike, then the next day's funding ease | (a) (b) (d); (c) is cash SOFR, not a futures t-stat | The futures cousin was already rejected |
| 7 | Mortgage convexity: sell duration after a large yield rise | (a) strong; (b) partial; (c) not opened; (d) fails | No verified futures Sharpe. Do not size it |

## 1. Long ZN from the Tokyo open on day −2 to the London close on day −1

**Rule.** On each scheduled FOMC meeting, buy the front ZN at 19:00 New York on the calendar day two sessions before the statement (day −2), and sell it at 12:00 New York on the day before the statement (day −1). Flat before the statement. One tick of cost at that day's price. No filter on the first pass.

**Mechanism.** Pan and Peng treat the day before the statement as a term-premium day, not a policy-rate day. Over that 24-hour window the 10-year zero-coupon yield falls and the 3-month-ahead federal funds futures rate rises. The term premium, not the expected short rate, accounts for the yield decline in their decomposition. The futures price rises from the Tokyo open and peaks at the London close, then gives some of it back into the New York afternoon of day −1. Who pays: an account that is short duration, or that cuts duration to reduce event risk, during the hours when the premium is being compressed. They keep doing it because the meeting is a real uncertainty and reducing risk into it is a risk-management choice. The paper does not name a single dealer, fund, or official account. The Tokyo and London clocks are when the futures return accumulates. They are not an identified order-flow print.

**Why this is not FOMC-1.** FOMC-1 holds the futures settlement-to-settlement changes of day −1, the announcement day, and day +1, through the statement. This rule is one overnight slice, and it is flat before the statement. It does not take the announcement jump or the press conference.

**Events a year.** Eight scheduled meetings.

**Reported size.** Pan and Peng, "The Pre-FOMC Drift in Long-Term Treasury Bonds," draft of 2 June 2026 (https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf).

- Daily zeros, Table 1. On the pre-FOMC day, 250 observations, the 10-year zero-coupon yield change averages −0.79 bp (standard deviation 5.20 bp). The same table's non-event mean is −0.01 bp on 7,570 days. The footnote in the introduction gives the t-statistic on the −0.79 bp as −2.39. The same footnote says the 10-year term-premium component changes by −0.71 bp. The t-statistic on that component was not in the fragment I could read.
- The 2-year change on the same day is −0.25 bp and the 3-month-ahead funds futures rate changes by +0.33 bp (Table 1). The long end and the policy rate disconnect.
- Futures, Figure 2, January 2004 to June 2025, scheduled meetings only. The average 10-year Treasury futures return from 19:00 New York on day −2 to 12:00 New York on day −1 is about 7.26 bp, t-statistic 2.82. From 12:00 to 17:00 New York on day −1 the average return is about −2.05 bp, t-statistic −1.76. The paper says "return" and "basis points." It does not say these 7.26 bp are yield bp. A 0.79 yield-bp decline is the same order as 6 to 8 price bp, so 7.26 lines up with a price return.

**My Sharpe arithmetic, not theirs.** Take 7.26 price bp, t = 2.82, and about 170 scheduled meetings from January 2004 to June 2025 (8 a year for 21.5 years). The per-meeting standard deviation is about 7.26 × √170 / 2.82 ≈ 34 price bp. Eight meetings a year give an annual mean near 58 price bp and an annual standard deviation near 95 price bp, so a gross Sharpe near 0.6. One ZN tick is 1/2 of 1/32 of a point. At a futures price near 110 that is about 1.4 price bp. Subtracting one tick leaves a net Sharpe near 0.5 if the 2004–2025 mean is the live mean. It is not a forecast.

**After publication, and the 2022 break.** The draft is not a journal article yet, so there is no post-publication sample. Inside the draft, the three-day pattern changes in March 2022. Before that date the yield decline inside the three-day window is concentrated on the day before the announcement. After March 2022 the 10-year yield decline is on the announcement day and, they say, largely during the press conference. I did not find a t-statistic for the Tokyo-to-London window split at March 2022. If the overnight bid moved onto the press conference, this rule's live mean is smaller than 7.26 price bp, and the announcement-day piece is already inside FOMC-1.

**Data still lacking.** Nothing for the unconditional rule. The unemployment-attention filter in the earlier SSRN abstract (a larger yield decline when attention is high) needs a news-attention series this desk does not hold. I did not re-find the 1.50 bp conditioned figure in the 2 June 2026 draft pages I extracted, so that filter is not part of the rule above.

**What would kill it.** A development sample of the Tokyo-to-London window whose net mean is at or below zero, or a post-March 2022 mean that is flat once the press-conference day is excluded.

## 2. After a Fed shock, follow easings and fade the later part of tightenings

**Rule, as the note actually supports.** On the day after a scheduled FOMC statement, sign a multi-week ZN hold with the sign of the statement-day move in the 2-year sector (ZT or the 2-year yield). Since the financial crisis the note's claim is not a symmetric drift. Easing shocks are followed by persistently lower yields. Tightening shocks lift yields for a limited number of weeks and are followed by declines. Term premiums fall after both signs. A symmetric "follow the 2-year move for 50 days" is the studied rule (PFD-1). The different rule is: follow only easings; after a tightening, take the later decline rather than the initial rise.

**Mechanism.** Adrian, Gelos, Lamersdorf, and Moench point to two accounts. Primary dealers' Treasury duration lines up with the sign of the term-premium response before and after the crisis, and does not explain the whole path. Slow mutual-fund flows after the surprise are their candidate for the persistence. Fund investors who sell or buy duration gradually are the slow side. They keep doing it because flows follow past performance and the salience of the decision, which is the same channel as the studied post-FOMC drift.

**Events a year.** Eight scheduled meetings, split into easings and tightenings. Many meetings have a small surprise and would be flat under a threshold.

**Reported size.** BIS Working Paper 1195, 3 July 2024, sample through 2022 (https://www.bis.org/publ/work1195.htm). The findings page states the post-crisis asymmetry in the words above. The PDF URL returned that same landing page, not the 58-page body. I did not extract a basis-point path, a week count, or a t-statistic from the paper itself. A search snippet that mentioned a 10-week peak and a 1.25 percentage-point response was not on a page I could open, and I am not using it.

**Post-publication.** The note is from July 2024. I did not open a later replication.

**Data still lacking.** None for the sign, which is the statement-day futures move. The dealer-duration and mutual-fund-flow series are not held. They are the mechanism, not the signal.

**Why the expected net Sharpe is not a number.** Without the path, a one-tick cost cannot be compared with the mean. The rule shares its days and its sign with PFD-1, which this desk already ran. Treat it as a sign restriction to test on PFD-1's development window, not as independent breadth. If the post-crisis fact is "term premiums fall after both signs," a long-only hold after every meeting is FOMC-1's three-day window stretched to weeks, which is a different horizon and still the same eight days.

## 3. Gate the release jump by disagreement and policy uncertainty

**Rule the findings support.** On inflation, employment, and GDP releases, the yield-curve jump is smaller when forecasters disagree about the print and larger when uncertainty about the policy path is high. After the post-COVID inflation surge, inflation surprises pick up the amplification that employment surprises used to have. A desk rule that only rides the first minutes of a release when a pre-release uncertainty proxy is high, and that up-weights CPI relative to payrolls after 2021, is the operational version.

**Mechanism.** Hördahl, Kısacıkoğlu, and Xia. Wide disagreement means the print is a noisy signal of future policy, so yields move less. High policy uncertainty means each print carries more weight for the path. No named account is forced to trade. The mechanism is learning, not a balance-sheet constraint. That is a weak (a).

**Events a year.** The six announcement types in the paper are a subset of the 08:30 and 10:00 calendar. On the order of 70 to 90 releases a year if payrolls, CPI, GDP, and the other three they use are counted monthly.

**Reported size.** BIS Working Paper 1361, 16 June 2026, Treasury futures, intraday, 1998–2024 (https://www.bis.org/publ/work1361.htm). I opened the findings page, not the 64-page PDF. The page states the two opposing effects and the post-COVID switch from jobs to inflation. It does not state a coefficient, a t-statistic, or a Sharpe ratio. There is no reported residual after the jump.

**Post-publication.** The paper is the post-COVID evidence. I did not open a later check.

**Data still lacking.** Survey disagreement. A policy-uncertainty index. The futures strip can proxy path uncertainty with a trailing range of ZQ or SR3, and that proxy is not the paper's regressor. The post-COVID switch (listen to CPI, listen less to payrolls) can be tested with the release calendar and ZN alone.

**Expected net Sharpe.** The object they measure is the size of the jump. This desk's ride of the minutes after 08:30 did not survive as a sleeve. A gate can only help if some of the jump is still ahead of the entry time. The paper does not say that. I would not underwrite a sleeve on this card. I would use the post-COVID switch as a pre-registered weight if a release study is reopened: inflation releases, not payrolls, are the ones the 2022–2024 curve treated as policy news.

## 4. FOMC minutes, three weeks after the meeting

**Rule.** Eight times a year, at 14:00 New York, the minutes are released. A signed trade needs the tone. The version that can be built without a vendor score is: read the sign of the ZN move in the first minute after 14:00 and hold that sign until 15:00, or until the futures settlement if the research window is the whole afternoon. That is a continuation rule. It is not what the papers estimate. They estimate the response of yields to a text score over the release day or a 30-minute window, which includes the jump.

**Mechanism.** The minutes are a second draw of the same meeting, released after speeches and data have filled the three weeks. Nechio and Wilson's account is that a tone that differs from the statement revises the path. Readers who traded the statement and then learn that the discussion was more hawkish or more dovish are the ones who reprice. They keep doing it because the minutes are the official record of a discussion the statement compressed. Acosta, Ajello, Bauer, Loria, and Miranda-Agrippino's later evidence is that this second draw is small.

**Events a year.** Eight. The minutes calendar is on the same Federal Reserve page as the meeting calendar.

**Reported size.**

- Nechio and Wilson, FRBSF Economic Letter 2016-37, 19 December 2016, January 2009 to June 2016 (https://www.frbsf.org/wp-content/uploads/el2016-37.pdf). Average absolute daily change in the 5-year yield is about 6.5 bp on statement days, a little under 5 bp on minutes days, and 3 bp on a typical day. Hawkish minutes, relative to the statement, come with higher 5-year yields. For the most dovish bin, the FSO score lines up with a negative or near-zero yield change, and the Prattle score lines up with a small positive change. Figure 3 is described in prose. I did not read bar heights off a clean axis.
- Guerrieri Damati and coauthors, Warwick draft extracted 27 October 2026, minutes from February 1997 to March 2023 (https://warwick.ac.uk/fac/soc/economics/staff/guerrieridamati/fl_project.pdf). A one-standard-deviation increase in future-tone-weighted inflation language raises the 2-year, 5-year, and 10-year yields by 0.8, 0.6, and 0.5 bp. I did not extract the standard errors.
- Acosta, Ajello, Bauer, Loria, and Miranda-Agrippino, FRBSF Working Paper 2025-30, sample through December 2024 (https://www.frbsf.org/wp-content/uploads/wp2025-30.pdf). Since April 2011 the minutes surprise has less than half the volatility of the statement surprise and about a third of the monetary-event surprise. Table 1's text row for April 2011–2024 lists statement, press conference, monetary-event, and minutes surprise volatilities of 2.41, 2.73, 3.05, and 1.10 bp. The post-liftoff row (March 2022–2024) lists 3.52, 4.07, 4.67, and 1.62 bp. These are their normalized policy-surprise units, not ZN yield bp. Minutes surprises have some effect on medium-term yields and no significant effect on long-term forward rates. Risk assets, other than the dollar, do not react systematically. They call the minutes the least informative FOMC communication.

**Post-publication.** The 2016 letter's "sizable" absolute move is the wrong object for a signed sleeve. The 2024 sample in the 2025 working paper is the update, and it says the footprint is small.

**Data still lacking.** A tone score if the signal is the text rather than the first minute of ZN. Prattle is a vendor. The first-minute sign needs only the futures.

**Expected net Sharpe.** A typical minutes surprise of about 1 bp in their factor, and a text effect of 0.5 to 0.8 yield bp per standard deviation, is the whole window. One tick of ZN is already on the order of 0.2 yield bp. A continuation after the first minute is a slice of a small number. I would expect the net mean to be near zero or negative. Eight events a year cannot carry a sleeve even if the gross mean is a few tenths of a yield bp.

## 5. ECB decision days: US yields move with Bunds inside two hours

**Rule the paper supports.** On an ECB announcement day, the change in US Treasury yields over a two-hour futures window is about half the change in German yields over the same window. A trade that buys ZN when Bunds rally during the window, and sells ZN when Bunds sell off, is the regression. A trade that enters after the window, hoping for a further US move, is not what the two-hour and one-day futures coefficients show.

**Mechanism.** Curcuru, De Pooter, and Eckerd. US and German yields reprice the same policy news when the ECB speaks, and the US leg is about half the German leg, similar to the German leg of an FOMC announcement. The losing side is an account that marks one market and not the other during the window. The paper does not name that account. The example they give is Mario Draghi at Sintra on 27 June 2017: the German 10-year yield rose 13 bp and the US 10-year rose 7 bp the same day.

**Events a year.** About eight scheduled ECB decisions. Their sample is every ECB announcement day from December 2005 to December 2017, 159 days.

**Reported size.** International Finance Discussion Paper 1226, April 2018 (https://www.federalreserve.gov/econres/ifdp/files/ifdp1226.pdf). The abstract and the text say about half of the German yield reaction spills into US yields after ECB announcements, estimated with intraday futures so the windows overlap. The post-crisis ECB split they describe is January 2010 to December 2017. A text extract of Table 2 listed a two-hour futures slope of 0.53 (t 7.16) and a one-day futures slope of 0.57 (t 8.15), n = 159. A text extract of the post-crisis ECB panel listed a slope of 0.48 (t 6.08) and an intercept of 0.42 (t 2.36), n = 109. A second fetch of the same PDF did not render those table cells cleanly. Treat the slope digits as read from the PDF text layer, and the "about half" sentence as the part I could re-read in prose. The intercept's unit is the unit of the yield change in that table. I am not converting 0.42 into a trading Sharpe.

The one-day futures slope is only slightly larger than the two-hour slope. I did not see a test that the difference is different from zero. The cash-market slopes at one and two days are larger and are a different instrument. I am not treating that gap as a slow futures drift.

**Post-publication.** The sample ends in December 2017. I did not open a replication on 2018–2026.

**Data still lacking.** Bund futures, or a German yield. They are not in the held set. ZN during European hours is held, so a rule that follows ZN's own move during the ECB window can be built, and that rule is not the paper's regression. XA-1 already looked at cross-asset leads into Treasury futures and the gross edge was ZN's own reversal. An ECB-day filter would have to beat that result. I would not expect it to, because the published pass-through is contemporaneous.

## 6. Quarter-end repo spike, and the ease the next day

**Rule that would be new relative to the index trade.** Into a quarter-end, dealers who window-dress pull cash lending back. SOFR jumps for a day. After the reporting date, the intermediation returns and the jump fades. In futures the jump is a small piece of a monthly or quarterly average, and it is partly priced before the day.

**Mechanism.** Bostrom, Bowman, Rose, and Xia, FEDS Note, 6 June 2025 (https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html). Foreign dealers cut tri-party borrowing. GSIBs cut non-centrally-cleared reverse repo and add repo, which nets the balance sheet. Money funds move lending from tri-party into sponsored repo and into the overnight reverse repo facility. Sponsored trades print at higher rates and are inside SOFR. They keep doing it because quarter-end and month-end reports, and a set of regulatory ratios, are dated. The note says the pattern of dealer quantities has been stable and the rate jump has grown as reserves have fallen. For December 2024 they estimate that the mix shift into sponsored lending, holding quantities at the pre-quarter-end level, accounts for 2 bp of the SOFR move, not most of it.

**Events a year.** Four quarter-ends, plus some month-ends. The note's 2017 month-end range is 5 to 10 bp of SOFR over the ON RRP rate. March 2023 was +7 bp. September 2024 and year-end 2024 reached 25 bp, with SOFR above interest on reserve balances.

**Reported futures t-statistic.** The note has none. It is a cash-market description. This desk's STIR-1 already sold the SR1–ZQ spread on quarter-end contract months. The least-bad development cell in that study was about +0.32 bp with a t-statistic of 0.64, and validation was worse. A 25 bp one-day SOFR spike is about 1 bp on a monthly average if none of it was priced and the contract has about 30 days, before the spread's cost. That is the scale of the futures translation, not a backtest.

**Post-publication.** The note is the 2023–2025 evidence. The futures test on this desk failed before this card was written.

**Data still lacking.** None for SR1 and ZQ. The dealer-level quantities in the note are not needed to trade the calendar.

**Expected net Sharpe.** Low, and the natural futures expression was already rejected. I would not reopen SR1–ZQ on quarter-end months. A Treasury-futures duration trade on the same dates is the month-end sleeve, not a funding sleeve.

## 7. Mortgage convexity: sell Treasury futures after a large yield rise

**Rule practitioners describe.** When primary mortgage rates rise far enough that refinancing stops, mortgage-backed security duration extends. Servicers, real-estate investment trusts, and other hedgers sell Treasury futures or pay fixed in swaps. The selling pushes yields up further. The clock is not a calendar date. It is a large move in the long end, sometimes clustered on a data day.

**Mechanism.** The forced seller is the holder of negative convexity who rehedges as duration extends. They keep doing it because the prepayment option is in the mortgage. The offsetting buyer is whoever warehouses the duration. This is the cleanest named counterparty in the set.

**Events a year.** Not a fixed calendar. Extension episodes are a handful of multi-week selloffs a decade, plus smaller daily rehedges.

**What I could and could not verify.** I did not open a post-2010 paper that reports a t-statistic or a Sharpe ratio for a futures rule of the form "after a yield rise of X bp, the next day continues." The academic claims I found in search (Hanson 2014 on mortgage duration and subsequent bond excess returns; Malkhozov, Mueller, Vedolin, and Venter on mortgage dollar duration and yield volatility) were not opened, so they are not cited as evidence here.

Posts on X describe one 2026 episode and do not report a sample:

- Sushant Kumar, 12 October 2026 (https://x.com/SushantKumarTed/status/2109774045172666467). States a 130 bp rise in the 10-year, mortgage rates near 7.4 percent, MBS underperformance of 96 bp versus duration-matched Treasuries, and hedgers selling Treasury futures. Grade C as a description of one episode. No sample mean.
- Global Markets Investor, 7 October 2026 (https://x.com/GlobalMktObserv/status/2107782032197550438). Lists convexity hedging among the amplifiers of a selloff that took the 10-year to 5.32 percent. Grade C, one episode.
- zeibars, 9 October 2026 (https://x.com/zeibars/status/2108485158655377887). "Convexity hedging is fading. Buy bonds." Grade E. A view, no measurement.

**Data still lacking.** Agency MBS duration or a coupon-level option-adjusted duration. A proxy that uses only a large ZN move is a momentum rule, and this desk's technical-analysis sweep did not find one. HLW-1 faded the long end's excess sensitivity to short-rate moves, which can be the other side of the same episode.

**Expected net Sharpe.** Not estimated. I would not add a sleeve until a paper with a post-2010 t-statistic is opened and the proxy is pre-registered on development data only.

## Not proposed again

These are the studied rules the search kept returning. A new draft that repeats them is not a new sleeve.

- **Three-day FOMC window (day −1, announcement day, day +1).** Hillenbrand's result is FOMC-1's H1. The BIS landing page for the global version of that fact was not needed, because the desk has already run the window.
- **Pre-refunding day.** Wang and Zhao, "Pre-Refunding Announcement Gains in U.S. Treasurys," 30 August 2026 (https://users.nber.org/~confer/conf_papers/2510/f251029/f251029.pdf). This is REF-1. Their cash-bond strategy, long the 30-year on the day before the quarterly primary refunding release, has an average return of 24.3 bp on that day in 1991–2023, and they report an annualized Sharpe ratio above 4 before costs and near 4 after a 4 bp cost taken from Lou, Yan, and Zhang. The intraday figure, 2006–2023, shows the 10-year gain accruing during New York hours on the pre-announcement day and not reversing on the announcement day. Table 6 in the draft says the 10-year pre-announcement return rose from 6.5 bp before 2002 to 15.5 bp in 2002–2023, and the 30-year from 17.4 bp to 27.6 bp. They also say 30-year returns average 60 bp on pre-announcement days when the debt is near the ceiling. This desk's futures study killed the unconditional gain after 2018. I am not proposing the unconditional day again. The debt-ceiling and "TRA just after an FOMC" slices are in the draft. I did not extract a post-2018 futures t-statistic for either slice, so they are not a new card. The conflict between a full-sample cash Sharpe above 4 and a futures kill after 2018 is an open doubt, not a sleeve.
- **Post-FOMC drift signed by the meeting's short-rate move, held for weeks.** Brooks, Katz, and Lustig are PFD-1. Card 2 is only the post-crisis asymmetry, and only as a restriction.
- **Press-conference continuation of the statement.** Acosta and coauthors, Table 1 of the working paper above: the correlation of statement and press-conference surprises is +0.23 before the March 2022 liftoff and −0.27 after it. That sign flip is what FOMC-1's second hypothesis ran into. Not a new rule.
- **Month-end index extension, and the give-back after the strike.** Hartley and Schwarz, and the later index-rebalancing papers, are EOM-1. The give-back is already in that study's record. A short after the strike is the other side of the only admitted sleeve, not breadth.
- **SR1 minus ZQ on quarter-end months and on tax dates.** STIR-1. Card 6 is the cash mechanism, and it says not to reopen the futures spread.
- **Pre-release drift in the 30 minutes before a macro announcement.** Kurov, Sancetta, Strasser, and Wolfe, *Journal of Financial and Quantitative Analysis* 54(1), 2019, 449–479 (https://econpapers.repec.org/RePEc:cup:jfinqa:v:54:y:2019:i:01:p:449-479_00). Nine of twenty market-moving announcements show drift in the direction of the eventual print, starting about 30 minutes before the release, accounting for about 40 percent of the total price adjustment in Treasury futures and equity index futures. That is PRE-1 for the 10:00 releases and the pre-release leg of ATT-1 for 08:30. I did not open a post-2019 replication.
- **Official purchases of a maturity sector, including Treasury buybacks.** OPS-1's holdout is the Treasury buyback program from May 2024. I am not proposing buybacks as a new sleeve. I did not open a buyback paper far enough to quote a yield-bp effect I trust. One extended abstract's multi-basis-point GSW yield response to a roughly $2 billion operation is large relative to the size of the operation, and I could not read the scaling note, so I am not using that figure.
- **Announcement-day premium, auction cycle, rolls, option pinning, time-of-day drift, speeches, dots, and the funding basis as a level.** Already on the studied list.

## Gaps

- Social sources. Keyword search on X for the pre-FOMC bid, for convexity hedging, and for quarter-end funding returned episode notes and calendars, not a measured sample with a t-statistic. The three posts cited under card 7 are the ones with a Treasury mechanism. I did not find a practitioner post that reports a net Sharpe for any rule in the ranked list.
- Japanese fiscal year-end (late March) selling of Treasuries by Japanese banks and life insurers. News accounts exist. I did not open a paper with a return t-statistic. Not a card.
- TBA notification day and mortgage pipeline hedging on a weekly clock. I did not open a post-2010 t-statistic.
- FOMC blackout as its own drift. I did not find a paper. The blackout is already the quiet period around FOMC-1's window.
- Delivery-month wildcard and quality options in the expiring Treasury future. I did not open a post-2010 trading-rule t-statistic. ROLL-2 already covers the calendar spread into the roll.
- Stablecoin demand and bill yields. A December 2026 BIS write-up was in search results and was not opened. The flow is not a calendar, and bill yields are not a futures sleeve without a mapping to ZT or SR1 that I could verify.
- The BIS Working Paper 1195 PDF body, the BIS Working Paper 1361 PDF body, and a clean re-read of IFDP 1226's table cells. Those three gaps are why cards 2, 3, and 5 do not carry a basis-point trading mean.

## What I would pre-register first

Only card 1. Long ZN from 19:00 New York on day −2 to 12:00 New York on day −1, scheduled FOMC meetings, flat before the statement, one tick at that day's price. Development and validation split at March 2022, because the authors say the three-day pattern breaks there, and the split has to be declared before the futures mean is computed on either side. Kill if the pre-2022 net mean is at or below zero. Do not add card 2 until the PDF path is in hand, and do not add it as a second sleeve if its sign agrees with PFD-1.
