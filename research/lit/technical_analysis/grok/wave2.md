# TA-SCAN wave 2 (Grok): setups not in the wave-1 catalogue

Written 2026-12-07. Web and X research only. No code, no market data, no backtest.

Scope: mechanical technical rules used, or published with fixed parameters, on horizons from about five minutes to one day, that a Treasury futures book could run on ZN, ZF, ZB, UB, TN or on Bund or gilt futures. Wave 1 (`../catalogue.md`) already has the textbook trend, oscillator, volatility, candlestick and chart-pattern families, plus session VWAP, floor pivots at R1/S1, the 80% value-area rule, a 30-minute opening range, the initial-balance break that exits on a return inside the balance, NR7 as a break of that bar, the inside bar, the gap fade versus the prior 15:00 close, and the Gao and Baltussen last-half-hour rules. Those are not repeated.

## How to read a rule

Shared conventions, so they are not restated under every ID:

- **Clock.** Treasury RTH in this note is 08:20–15:00 America/New_York, the window CME uses as the US session reference and the window Perfiltrade uses for bond futures. Daily patterns (Crabel, Taylor, 80-20, Turtle Soup, hooks) are computed on that RTH session bar, not on a Globex daily bar. Crabel's bond examples are from the pit session. Using 08:20 as the open is an adaptation to the electronic session, stated here once.
- **Bars.** Five-minute bars aligned to the hour, unless the source names another size. A 30-minute bracket is the TPO period implied by ShadowTrader's spike definition ("the last 30 minute session").
- **Flat.** Where a source gives an intraday exit, that exit is used. Where it gives none, the test convention is a flat at 14:55 New York. That clock is this project's intraday book, not the source's, and each such rule says so.
- **Numbers.** A threshold written by the source is quoted. A threshold this note adds, because the source was qualitative, is marked **not in the source**.
- **Ticks.** "Five ticks" means five minimum price increments of the contract under test. On ZN that increment is one half of 1/32 of a point.

**Counted rules: 45 (W01–W45).** A later section lists ideas that were seen and left out of the count because they are not mechanical, the page did not confirm them, or the parameters are not the source's.

## 1. Crabel opening-range family

Toby Crabel, *Day Trading With Short Term Price Patterns and Opening Range Breakout* (Traders Press, 1990), as quoted and glossed by the pattern notes at [time-price-research](https://time-price-research-astrofin.blogspot.com/2012/04/toby-crabel-definition-of-patterns.html), and his *Technical Analysis of Stocks & Commodities* articles (Opening Range Breakout parts 5, 7 and 8; the part 7 synopsis is on [Traders.com](https://store.traders.com/-v07-c06-orb-pdf.html)). The 1990 book has chapters on bond open-to-close patterns and range expansion in bonds, and part 7 charts December T-bond futures. His 2026 restatement of one baseline is on [his Substack](https://tobycrabel.substack.com/p/opening-range-breakout-a-century).

The blog quotes him: "An average of all percentages under the column labelled NR7 was 64%, NR4 64%, Control 57%, WS4 54% and WS7 52%. The more pronounced the expansion, the smaller the percentage chance of following through in the direction of an ORB. Profits were seven times larger for ORB trades after contractions than after expansions." The same page says that average is his, not a new count, and that the dollar totals it prints (about $710,000 gross on 7,313 contraction trades) are before slippage and commission. This note did not re-read the 1990 book. Those percentages are a pit-era, multi-market gross average, not a ZN result.

**Stretch**, in his words as quoted there: "The Stretch is determined by looking at the previous ten days and averaging the sum of the differences between the open for each day and the closest extreme to the open on each day." For each of the ten sessions take the smaller of (high − open) and (open − low), then average. It is not the ten-day average range.

**ORB**, first-chapter form, quoted: a buy stop one Stretch above the high of the opening range and a sell stop one Stretch below the low. The first stop filled is the position; the other becomes the protective stop. The glossary defines the opening range as the first thirty seconds. Later tests drop Stretch and use a constant distance from the open, with the exit at that day's close, so every pattern is comparable. He also writes that the side traded first is the bias "for the next two to three hours."

### W01. Stretch beyond the opening range

- **Entry.** Opening range = the high and low of the first five minutes of RTH (08:20–08:25). Five minutes is the long end of the "30 seconds to 5 minutes" window in the TASC part 7 synopsis; thirty seconds cannot be built from one-minute bars. Buy stop at OR high + Stretch, sell stop at OR low − Stretch. First fill wins; the other stop is protective. Cancel both if neither fills by 14:55.
- **Exit.** That day's RTH close. The tests he describes have no price target; the measured exit is the close. He also says to move the stop to breakeven within one hour. **Not in the source as a hard rule for bonds:** this note does not add the breakeven move, so the test is the close exit only.
- **Claim.** A move off the open of Stretch size continues often enough to study, and more so after contraction (W03–W07).
- **Other side.** The trader who faded the open, or whose stop sat just beyond the opening range. In Treasuries that is often the account that sold the 08:30 spike.

### W02. Fixed fraction of the ten-day range, from the open

- **Entry.** Let DAR be the average of the last ten completed RTH ranges (high − low), through yesterday. Buy stop at today's RTH open + 0.80 × DAR, sell stop at the open − 0.80 × DAR. First fill wins. No protective stop.
- **Exit.** The next RTH session's open. That is the rule in the 2026 Substack chapter "The Method": "a stretch of 0.80 times the ten-day range, entry on penetration, no stop, exit on the following day's open." He says earlier work used fixed ticks and that he has moved away from those. The same post says the rule was held constant across many futures from 1923 into 2025. It does not publish a Treasury-only line.
- **Claim.** The same expansion idea as W01, measured from the open rather than from a thirty-second range, held overnight.
- **Other side.** Same as W01, plus anyone who flattens at the pit close and re-opens the next morning. The overnight hold fights this project's intraday book. A 14:55 flat would be a different rule.
- **Uncertainty.** 0.80 and "no stop" are the 2026 baseline. They are not the 1990 Stretch rule.

### W03. ORB only after an NR4 day

- **Setup.** Yesterday's RTH range is strictly narrower than each of the previous three RTH ranges. A tie with any of them disqualifies the day. That is his NR4.
- **Entry / exit.** W01 the next session. No trade if yesterday was not NR4.
- **Claim.** He writes that ORB trades the day after an NR4 "tend to coincide with trend day activity." The quoted column average is 64% follow-through versus 57% on any day.
- **Other side.** Breakout sellers who treat a quiet day as the new value. The quiet day is often the session after a data shock, when Treasury locals have already done the business.

### W04. ORB only after an NR7 day

- **Setup.** Yesterday's RTH range is strictly narrower than each of the previous six. His NR7. An NR7 is also an NR4; this rule still fires on NR7 days so the stricter set can be counted separately.
- **Entry / exit.** W01 the next session.
- **Claim.** Same quoted column, 64%, and the sentence that ORB is effective after any day whose range is less than each of the previous six, "whether an inside day or not."
- **Difference from catalogue V02.** V02 breaks the high or low of the narrow bar itself on the next bar. W04 does not trade that bar's extremes. It trades the next session's opening range.
- **Other side.** Same as W03.

### W05. ORB only after an inside day

- **Setup.** Yesterday's RTH high is strictly below the prior RTH high and yesterday's RTH low is strictly above the prior RTH low. His definition, quoted on the same page.
- **Entry / exit.** W01 the next session.
- **Claim.** "The hypothesis is that Inside Days precede trend day activity and consequently successful opening range breakouts."
- **Other side.** The two-sided trade that spent the inside day fading both edges.

### W06. ORB only after an inside day that is also an NR4

- **Setup.** W05 and W03 on the same completed RTH session.
- **Entry / exit.** W01 the next session.
- **Claim.** He treats the combination as the stricter contraction. The page does not give a separate win rate for IDnr4 alone.
- **Other side.** Same as W05, with a tighter coil.

### W07. ORB after a 2-bar narrow range

- **Setup.** The two-session range (higher high minus lower low of the last two completed RTH sessions) is the narrowest such two-session range among the last 20 two-session ranges. His 2BNR. A tie disqualifies.
- **Entry / exit.** W01 the next session.
- **Claim.** The page's reading of the book: a 2BNR does not pick a side; take a two-sided ORB the next session, with Stretch fixed before the open.
- **Other side.** Same contraction story, over two sessions rather than one. Useful when a single NR4 is too common in ZN.

### W08. Bear-hook day, short side only the next session

- **Setup.** Completed RTH bar: open below the prior RTH low, close above the prior RTH close, and range narrower than the prior RTH range. TASC part 7, synopsis: "Bear hook is a day in which the open is below the previous day's low and the close is above the previous day's close with a narrow range relative to the previous day." The synopsis says the article charts December T-bonds and that the next day's open tends to be the high.
- **Entry.** Next session, only the sell stop of W01 (an ORBP: one side). If price trades the long Stretch first, cancel. That cancel is his ORBP rule, quoted on the pattern page: if the market trades to the Stretch in the opposite direction first, the preference is nullified.
- **Exit.** RTH close, as in the ORB tests.
- **Claim.** "There is a tendency for the price action following a Bear Hook to move to the downside." No Treasury-only percentage was on the pages opened.
- **Other side.** Buyers who bought the hook day's reversal close and expect follow-through. The next open, in his T-bond charts, often leaves them long at the high.

### W09. Bull-hook day, long side only the next session

- **Setup.** Open above the prior RTH high, close below the prior RTH close, range narrower than the prior day. TASC part 8 synopsis on [Traders.com](https://technical.traders.com/archive/combo/display5.asp?author=Toby+Crabel): "A bull hook day opens above the previous day's high and closes below the previous day's close with a narrowing range."
- **Entry / exit.** Mirror of W08: only the buy stop, cancel if the short Stretch prints first, exit at the RTH close.
- **Claim.** The part 8 synopsis says the pattern "is a bullish indication and, in most cases, will be followed by a price move to the upside," and then: "as you will see from the tests I ran, this is not always the case." Do not treat the name as a result.
- **Other side.** Shorts who sold the failed gap-up close.

### W10. Open is one extreme of the first five minutes

- **Entry.** If the 08:20–08:25 bar's open is its low (within one tick) and the bar's range is at least one Stretch, buy at the close of that bar. Mirror for a short when the open is the high. This is his "early entry": "a large price movement in one direction within the first five minutes after the open" and "the open should act as one extreme." The one-tick band is **not in the source**; it is there so "the open is the extreme" can be coded.
- **Exit.** Three hours after the fill (his "two to three hours" of bias; this note uses three), or the opposite Stretch, or 14:55, whichever is first. The three-hour cap is the long end of his sentence, not a tested bond exit.
- **Claim.** The side that leaves the open as one extreme is the bias for the next few hours.
- **Other side.** Anyone still working an order on the other side of the open. On an 08:30 day the first five minutes are often still the pre-release range, so this rule mostly describes 08:20–08:25 and will be quiet on release days. That is a feature.

### W11. Missed ORB, re-enter on a one-half retracement

- **Entry.** After a W01 fill would have occurred, if no position was taken, buy a retracement of three-eighths to one-half of the range established since the breakout. Stop beyond the five-eighths retracement of that same range. He allows two such retracements and calls the third treacherous. The pattern page states this as his trade management, not as a separate tested system.
- **Exit.** RTH close.
- **Claim.** A missed breakout can be re-entered on the first pullback; a third pullback is no longer the same trade.
- **Other side.** Late momentum buyers who pay the high of the drive. The retracement is the inventory they will not hold.

## 2. Raschke and Connors

*Street Smarts* (Laurence Connors and Linda Bradford Raschke, 1995/96). This note uses secondary write-ups, not the book. Where those write-ups disagree, the disagreement is in the rule.

### W12. Turtle Soup

- **Entry.** Long: today's RTH trade prints a low below the lowest low of the previous 20 RTH sessions, and that prior 20-session low was made at least four sessions ago. Buy stop 5 ticks above the prior 20-session low, good for today only. Short is the mirror at a 20-session high, sell stop 5 ticks below it. The 5-tick distance is the low end of the "5 to 10 ticks" band repeated by [kagels-trading](https://kagels-trading.com/blog/turtle-soup/), [LuxAlgo](https://www.luxalgo.com/library/concept/turtle-soup/) and [audacity.capital](https://audacity.capital/trading-guides/turtle-soup-trading/). Those pages say the band is the book's; this note did not check the page.
- **Stop.** One tick beyond the new extreme (the day's low for a long), as those summaries agree. The day's low is the low at the time of the fill, not a low printed later.
- **Exit.** The summaries agree there is no fixed target in the public record ("a short hold with a trailing stop"). **Test convention, not in those summaries:** flat at the RTH close. Holding for the trailing stop would be a second rule.
- **Claim.** The Turtle 20-day breakout fails often enough that the failure is the trade. Catalogue T07 is the breakout this rule fades.
- **Other side.** Trend systems and CTAs who buy a 20-day high in Treasury futures, and the stops sitting under the old low. When the break fails, that inventory has to come out.

### W13. 80-20

- **Setup.** On a completed RTH bar, with range = high − low, skip a zero range. Bullish setup: (open − low) / range ≤ 0.20 and (close − low) / range ≥ 0.80. Bearish setup is the swap. [The Right Trader](https://therighttrader.com/learn/trading-strategies/eighty-twenty-setup) states those fractions and says an extra "range at least the 10-day average" filter is theirs, not the book's. This rule does not use that filter. [kagels-trading](https://kagels-trading.com/blog/linda-raschke/) adds a guideline that the next session should trade about 5 to 15 ticks beyond the setup extreme before the reversal; that page presents it as a guideline, and this note does not require a minimum overshoot beyond "trades beyond the extreme."
- **Entry.** Bullish: the next RTH session trades below the setup day's low, then a buy stop at that setup low (the failure back through the level). Bearish mirror. One attempt, that session only.
- **Stop.** Beyond the extreme of the failed push. **Not in the source as a tick count.** Use one tick beyond the session extreme at the fill.
- **Exit.** RTH close of the entry day. The Right Trader's page is an intraday fade. kagels does not give a clock.
- **Claim.** A day that opens at one end of its range and closes at the other does not extend the next day; the extension fails.
- **Other side.** Anyone who bought the setup day's close because it closed on the high. In bonds that close is often the post-data trend day. The next morning's failed push is their stop.

### W14. Holy Grail

- **Setup.** ADX(14) crosses above 30 and is rising. Direction: price has been making highs above the 20-bar EMA (long) or lows below it (short).
- **Entry.** The first later bar whose range touches EMA(20). Buy stop one tick above that bar's high, kept for the next bar only. If it does not fill and price is still at the average, roll the stop to the new bar's high. Short is the mirror. [TradingCoachU](https://www.tradingcoachu.com/adx-indicator-strategy/), which says it is writing the *Street Smarts* rules, says "a buy stop above the high of the previous bar" at the moment of the touch. Other summaries, including [EBC](https://www.ebc.com/forex/holy-grail-trading-setup) and [kagels](https://kagels-trading.com/blog/linda-raschke/), put the stop above the high of the bar that touched. This rule uses the touching bar. The previous-bar reading is the same trade lagged one bar.
- **Stop.** The swing low of the pullback (TradingCoachU: "the newly formed swing low").
- **Exit.** The most recent swing high before the pullback. TradingCoachU also allows a re-entry at the original stop price if stopped, and requires ADX to turn up through 30 again before the next Grail. Both are part of the rule.
- **Claim.** The first pullback to the 20 EMA after ADX exceeds 30 resumes the trend. Raschke has described the same sequence on 15-, 30-, 60- and 120-minute bars (secondary accounts of her December 2003 S&P example). No bond result was on the pages opened.
- **Other side.** The trader who fades the first dip in a rates trend. If the trend is a data repricing, that dip is the late hedger, and the Grail is with the repricing. This repo's own trend tests on quiet ZN hours lost; the rule is still worth a count because the ADX>30 filter is stricter than a plain moving-average cross.

### W15. Momentum Pinball

- **Indicator.** One-day rate of change of the RTH close, M = close − prior close. LBR/RSI = a 3-period RSI of M. [StockFetcher thread quoting the chapter](https://w.stockfetcher.com/sfforums/?mid=76938), [George Pruitt's implementation note](https://georgepruitt.com/connors-raschke-momentum-pinball/), and the [MQL5 article](https://www.mql5.com/en/articles/2825) agree on this.
- **Setup.** Buy day if yesterday's LBR/RSI closed below 30. Sell day if it closed above 70.
- **Entry.** On the buy day, after the first hour of RTH (08:20–09:20), buy stop one tick above that hour's high. Sell stop one tick below that hour's low on a sell day. Stop for a long is the first hour's low. If stopped, one re-entry at the same stop is allowed; a second stop ends the day. Pruitt's code uses a first-hour level and a maximum of two entries.
- **Exit.** If the position is profitable at the RTH close, carry it and exit the next morning. The chapter, as quoted on StockFetcher, says exit on morning follow-through and not later than the close of the following day. **Test convention for "morning":** the 09:20 bar of the next RTH session. That clock is not in the quotes.
- **Claim.** The Taylor buy/sell day can be named by a 3-period RSI of the daily change, and the trade is the break of the next first hour, not the close of the setup day.
- **Other side.** The account that sold the three-day decline into the 08:30 hour and is wrong if the first hour's high breaks. The first hour in Treasuries contains the data window, so the break is often the data bar itself. That is a different economic story from the equity version, and it should be reported separately for 08:30 days.

### W16. The Anti

- **Indicator.** Stochastic with %K length 7, %K smoothing 4, %D length 10. [A scan of the chapter](http://archive.org/download/6.13-binance/5.1%20the%20anti.pdf) and [TradeReign](https://trade-reign.com/linda-raschke-anti-setup) agree on 7, 4 and 10. The archive text says the fast and slow lines should have opposing slopes for at least three days, and the entry is when price turns the fast line back in the direction of the slow line.
- **Entry.** Long: %D is higher than it was three bars ago, %K has been below %D, and %K turns up (%K > %K of the prior bar, after a down bar in %K). Enter at that bar's close. Short is the mirror. The three-bar opposing-slope test is the archive's "at least three days," applied here to whatever bar size is under test.
- **Stop / exit.** The pages consulted do not give a stop or a target. **Test convention, not in the source:** stop beyond the lowest low of the three-bar hook, exit when %K crosses back through %D, and flat at 14:55 if still open.
- **Claim.** Short-term momentum hooks back to the slope of the slower stochastic, and that hook is the end of the pullback.
- **Other side.** The trader who just bought the counter-trend hook. Catalogue R03 is a 14,3,3 stochastic at 20/80. These lengths and this hook are not that rule.

### W17. Three-bar overlap, then the first hour

- **Setup.** On the daily RTH bars, three consecutive sessions whose high-low ranges all overlap one another (each range intersects the previous range). Raschke, in the transcript of [this 26 November 2026 clip](https://www.youtube.com/watch?v=F9GSn63GIbU): she marks "a three-bar triangle or three price bars of overlap" because "the trend has come into balance," and "you can't predict" the direction, "but you do know if it starts trading above that first hour's range or below that first hour's range, you just want to be on board."
- **Entry.** The next RTH session, enter in the direction of the first trade beyond the 08:20–09:20 high or low. One side only, the first side.
- **Stop / exit.** She does not give either in the transcript excerpt. **Test convention:** stop at the midpoint of the three-bar overlap, flat at 14:55.
- **Claim.** A three-bar balance does not tell the side; the break of the next first hour does.
- **Other side.** The two-sided trade inside the coil. The first-hour break is the data or the London handoff forcing a choice.

## 3. Larry Williams

### W18. Oops

- **Entry.** Long: today's RTH open is below yesterday's RTH low. Buy stop at yesterday's low. Short: open above yesterday's high, sell stop at yesterday's high. If price never returns to the prior extreme, there is no trade. [kagels-trading](https://kagels-trading.com/blog/larry-williams/) and [Unger Academy](https://ungeracademy.com/blog/we-tested-larry-williams-oops-pattern-the-results-might-surprise-you) state it this way. Unger's published test was on DAX, not bonds, and they say the edge weakened from late 2022 in that market.
- **Stop.** The session extreme against the position (below the day's low if long), which is how [aiprop's write-up](https://aiprop.com/the-oops-strategy-turning-other-traders-mistakes-into-your-edge/) reads Williams. That stop moves if the session makes a new extreme. **Confirm against the book before a test treats the trailing low as original.**
- **Exit.** Flat at the RTH close. [xtradernet's script](https://www.tradingview.com/script/7Gqs0Sqn-Larry-Williams-Oops-Strategy/) forces that flat and says the original did not.
- **Claim.** A gap through the prior day's range that cannot hold is the trade in the other direction. Williams, in the April 2026 interview clip [Volatility Breakouts and the Oops Reversal](https://www.youtube.com/watch?v=NQxO__tXW5o), says the pattern "hardly ever happens anymore" because there is no overnight gap, and that what remains is mostly the Sunday night session. That is his claim about the modern electronic book, and it cuts against using Oops on a Tuesday 08:20 open in ZN.
- **Other side.** Stops just beyond yesterday's RTH low, run by the gap and then covered if price comes back. On a Treasury data morning the "gap" is often 08:30 versus the prior close, which is catalogue S15 if the reference is the settle, and Oops only if the open is beyond the prior high or low.

### W19. Volatility breakout

- **Entry.** R = yesterday's RTH high − low. Buy stop at today's RTH open + 0.5 × R, sell stop at the open − 0.5 × R. First fill wins. The other stop is the protective stop. [Snappchart](https://www.snappchart.app/blog/strategy-playbooks/larry-williams-trading-strategy) calls 0.5 the common published multiplier and says Williams' entry is "a buy stop at today's open plus a fraction of yesterday's range." [andlil](https://www.andlil.com/cassure-de-volatilite-volatility-breakout-252035.html) records the disagreement: WH SelfInvest's "Larry Williams Volatility Break-out" uses 0.25, and a 2023 Korean study of the S&P uses 0.5. LuxAlgo's [library page](https://www.luxalgo.com/library/concept/volatility-breakout/) says published versions usually set k below 1 and does not crown a single k. This rule uses 0.5 because it is the value those pages most often print, not because Williams' book was opened.
- **Exit.** RTH close. Several write-ups exit then; it is not unique. WH SelfInvest, per andlil, uses a target at twice the band and a forced flat at the end of the day.
- **Claim.** A move away from the open by half of yesterday's range is range expansion and is followed rather than faded.
- **Other side.** The mean-reversion account that sells a half-range push from the open. W02 is the same family with k = 0.80, no stop, and a next-open exit. They should be separate trials, not one optimised k.

### W20. Smash day

- **Entry.** Long setup: an RTH session closes below the prior RTH low. The next session, buy stop at the smash session's high. Short: a close above the prior high, then a sell stop at the smash low. [RoboForex](https://roboforex.com/blog/education/catch-your-smash-day-with-larry-williams/) states the pattern that way. A YouTube retest ([b6RYTEVXBSo](https://www.youtube.com/watch?v=b6RYTEVXBSo)) uses the same stop order and then a bailout after a chosen number of bars; that N was their optimisation, not Williams', and this rule does not use it.
- **Stop.** Beyond the smash bar's extreme (below the smash low for a long).
- **Exit.** RTH close of the entry day. **Not in the RoboForex page as a clock.** They describe the entry as the renewal of the smash extreme and do not fix the exit.
- **Claim.** A close through the prior extreme that immediately fails (the next session takes out the smash bar the other way) reverses.
- **Other side.** Late chase of the smash close. In bonds the smash day is often a data day that closed on the low; the buy stop is the next session reclaiming that day's high.

## 4. Taylor

George Douglas Taylor, *The Taylor Trading Technique* (1950). The mechanical reading below is the one [StoneX](https://futures.stonex.com/blog/the-taylor-trading-technique) publishes (updated 11 August 2025, originally 7 July 2011), not a claim that every sentence of the 1950 book is unambiguous. StoneX says the book is murky and that the useful object is the concept. The triggers below are the ones they do state in order-like language.

StoneX's reason this belongs on a rates book: "Hedging programs in financial futures create self-correcting markets. Buying will create an advance for a few days while hedging takes place to lock in gains and to sell options against a profitable position to earn premium. Straight selling adds to the hedge sales, and a short-term top is created." They describe a 2–4 day buying phase and a 1–3 day selling phase. That is a story about mortgage and asset-swap hedgers, not a measured Treasury result.

### W21. Buy day: reclaim of the prior low

- **Setup.** One to three completed RTH sessions in a row with close < open (their "high-to-low" days). The next session is the buy day.
- **Entry.** Price trades below the prior RTH low, then back above it. Buy at the prior low on the way back. StoneX: "On a classic Buy Day we look to buy when the market trades back above the previous day's low, thus trapping the last sellers."
- **Stop.** **Not in the source.** Test convention: the low of the probe that just failed, one tick below it.
- **Exit.** The next session (their sell day) on a trade at the buy-day session's high, where they say the long is liquidated. If that high is not traded, flat at that next session's close. Carrying overnight is the source's trade, and it is outside a pure intraday book.
- **Claim.** After a short run of high-to-low days, a push under the prior low that fails is the end of the selling auction.
- **Other side.** The last sellers under yesterday's low, and the hedger who is done lifting. StoneX names that hedger.

### W22. Sell-short day: failure above the prior high

- **Setup.** The session after the sell day that follows a W21 buy day (the third day of the cycle as they draw it). Residual momentum is expected to push above the prior high.
- **Entry.** Price trades above the prior RTH high, then back below it. Sell at the prior high on the way back. StoneX: "On a classic Sell Short Day we use a move back below the reference price — usually the previous session high — as a trigger to enter a short position."
- **Stop.** **Not in the source.** Test convention: one tick above the probe high.
- **Exit.** RTH close. They describe a decline after the excess high and do not give a target price.
- **Claim.** The push above the prior high that cannot hold is the excess that ends the rally.
- **Other side.** The last buyer above yesterday's high. The same hedger, now selling.

Inside-day "go with" breaks of the prior high and low are also in the StoneX note. They are catalogue V03. Not given a new ID.

## 5. Market Profile day structure

James Dalton's day types (normal, normal variation, trend, neutral, double distribution) are described by many secondary pages. Those pages do not agree on frequencies. [breakingtrade](https://breakingtrade.com/blog/market-profile-day-types) prints one set; a [trenddaytrading](https://www.trenddaytrading.com/market-profile-trading) page prints another (normal day "2.43%"). Neither page, as opened via search, showed the sample behind the percentage. No frequency from those pages is used below.

ShadowTrader's definitions were opened.

### W23. Look above or below a balance, and fail

- **Balance.** [ShadowTrader, balance rules](https://www.shadowtrader.com/glossary/balance-rules/): "consolidating in a tight range of two or more days." They do not define "tight." **Not in the source:** the box is the high and low of the last two completed RTH sessions. A longer box would be a different trial.
- **Acceptance.** Their rule of thumb, on the same page's definition of acceptance: at least two TPO periods printing in the new area. This note takes a TPO period as 30 minutes, from their spike glossary.
- **Entry.** Price trades above the balance high but a 5-minute bar closes back below that high before two consecutive 30-minute bars have closed entirely above it. Short at that close. Mirror for a look below the balance low.
- **Stop.** The probe extreme. They say "a stop above the high just outside of balance."
- **Exit.** The other end of the balance. They say the target is "the opposing low end of the balance area." Flat at 14:55 if not there.
- **Claim.** "There are strong odds that there will be price rotation back down to the low of the balance area." They also say a look above a prior day's high, or any technical level, is not this pattern. Catalogue S05 is that prior-day rejection. This rule is only the multi-day box.
- **Other side.** Stops and breakout entries just outside a two-day Treasury balance. Those balances are common between releases. The trapped breakout is the inventory.

### W24. Look above or below a balance, and go

- **Entry.** Two consecutive 30-minute bars close entirely outside the W23 box (their acceptance). Enter in the direction of the break at the close of the second bar.
- **Stop.** A close back inside the box.
- **Exit.** Target = the box extreme plus the height of the box, in the direction of the break. Their words: "The target should be double the balance area."
- **Claim.** Acceptance outside a balance continues toward a measured move of the box.
- **Other side.** The responsive seller at the balance high who was right on W23 days and wrong on this one. The two-bracket acceptance is the filter that is supposed to separate them.

### W25. Spike into the last half hour, then the next open

- **Spike.** [ShadowTrader, spike rules](https://www.shadowtrader.com/glossary/spike-rules/): "a set of single prints that are created in the last 30 minute session of the day which form at the top or bottom of a range." **Bar proxy, not their TPO count:** the 14:30–15:00 bar makes the RTH high (a top spike) or the RTH low (a bottom spike), and its range does not overlap the 14:00–14:30 bar. The rest of this rule is written for a top spike; reverse it for a bottom spike.
- **Next session.** Open above the spike: long bias. Enter on the first 5-minute close that is still above the spike high. Stop: a close below the spike low. Open inside the spike: no trade (they say the prices are being accepted as fair, and two-sided trade resumes). Open below the spike: short at the first 5-minute close, stop above the spike high. They say the open below is "more bearish" and is a rejection, and that the prior day can then be read as a selling tail. They say "monitor" for acceptance; the order is this note's reading of that monitor.
- **Exit.** 14:55. Not in their glossary.
- **Claim.** A late spike has not been tested as fair or unfair until the next open. Where the next open sits relative to the spike is the tell.
- **Other side.** The account that chased the 14:30–15:00 push, including TAS and settlement hedging that has to finish at the 15:00 print (see the settlement note in Gaps). The next open is the verdict on that inventory.

### W26. Failed initial-balance auction

- **IB.** 08:20–09:20 high and low. [marketcalls.in](https://www.marketcalls.in/market-profile/market-profile-failed-auction-2.html) (9 October 2015): a failed auction is an IB break that does not hold for more than 30 minutes, after which price travels to the other side of the IB. The examples on that page are Nifty futures, not Treasuries. The page also says, citing Ray Barros, that the failed extreme is expected to be revisited within five days. That five-day claim is not the intraday rule.
- **Entry.** A 5-minute close beyond the IB, then a 5-minute close back inside the IB within 30 minutes of the break. Enter toward the opposite IB extreme at the close back inside.
- **Stop.** The failed extreme.
- **Exit.** The other side of the IB, or 14:55.
- **Claim.** Failure to hold the IB break for 30 minutes leads to a rotation to the other side.
- **Other side.** The data-release chase. The Treasury IB contains 08:30. A break that cannot survive two 15-minute bars is the headline trade giving up. Catalogue S03 enters the same break and exits when price comes back inside, which is the moment this rule enters the other way.

### W27. Wide initial balance: fade the edge

- **Filter.** IB width (09:20) is greater than the average IB width of the prior 20 RTH sessions. [breakingtrade](https://breakingtrade.com/blog/market-profile-day-types) uses "wider or narrower than the 20-day average IB" as the first split. [AlgoStorm](https://algostorm.com/market-profile/) says a wide IB is local-trade dominance and the tactic is to fade the edges back toward the POC or value area.
- **Entry.** Before either IB side has been closed beyond, a 5-minute bar tags the IB high and closes back inside. Short. Mirror at the IB low.
- **Stop.** **Not in the source.** AlgoStorm says "tight risk." Test convention: one tick beyond the IB extreme.
- **Exit.** The developing point of control of today's RTH volume, binned at one tick, as it stands at the signal. If that POC is not yet on the entry side of the midpoint, use the IB midpoint. AlgoStorm names POC or value area, not the midpoint. The midpoint is the fallback.
- **Claim.** A wide first hour that has not been extended is a rotational day; the edge is sold.
- **Other side.** The early momentum account that bought the first-hour high. On a non-release day that high is often the London handoff, not new information.

### W28. Narrow initial balance: take the first extension only

- **Filter.** IB width is below the prior 20-session average IB width. Same 20-day comparison as W27.
- **Entry.** The first 5-minute close beyond the IB, in that direction. Do not fade it.
- **Exit.** A close back inside the IB, or 14:55. This is catalogue S03's exit, restricted to narrow-IB days. The filter is the new piece. AlgoStorm's trend-day line is "stop fading" and buy pullbacks; the pullback entry is not specified tightly enough to code, so the coded trade is the break itself.
- **Claim.** A narrow first hour that then extends is the day the other-timeframe trader showed up. Fading it is the losing side.
- **Other side.** The W27 fader, on the day the filter says not to be that fader.

### W29. Neutral day: both IB sides broken, fade the second

- **Setup.** Both the IB high and the IB low have been traded. [senzoukria](https://senzoukria.com/glossary/market-profile-day-types) and [LuxAlgo's day-type note](https://www.luxalgo.com/library/concept/day-type-taxonomy/) define a neutral day as extension on both sides. LuxAlgo says fading extremes tends to work on normal and neutral days and to fail on trend days. They do not write the order below.
- **Entry.** **Not in the source as an order.** Test reading: after both sides have traded, the next 5-minute close that makes a new session extreme beyond the IB is faded at that close, back toward the IB midpoint.
- **Stop.** The new extreme, one tick beyond. **Not in the source.**
- **Exit.** IB midpoint, or 14:55.
- **Claim.** Both sides have already failed; the next extension is the one to fade.
- **Other side.** The second breakout attempt, after the first one already returned inside the hour.

### W30. Initial-balance break with a one-width target

- **Entry.** A 5-minute close above the IB high, or below the IB low. [journalplus](https://journalplus.co/strategies/market-profile-strategy) states this entry and a stop at the IB midpoint. Their page also mentions a 6–10 point stop for ES. That point stop is not used. It is an equity-index number.
- **Exit.** Target = the broken IB extreme plus one IB width. The same page lists "IB extension target: IB range added to breakout side." Stop at the IB midpoint.
- **Claim.** The first extension travels about one IB width.
- **Difference from S03 and W28.** Same entry family. S03 and W28 exit on a return inside the IB and have no measured target. This one has a target and a midpoint stop, so a trade can win before it would have been stopped by S03's exit, or lose at the midpoint while still outside the IB.
- **Other side.** The hedger who needs to cover into the extension and is done once the move equals the first hour.

### W31. Naked point of control, first touch, rejection only

- **Level.** Yesterday's RTH point of control: the one-tick price with the most RTH volume. It stays "naked" until a later trade prints it. [Ironbeam](https://www.ironbeam.com/futures-volume-profile/) and [OptiNod](https://optinod.com/en/learn/volume-profile-part-1/) describe a naked POC as a prior POC not yet revisited, and as a reaction level on the first return. [TraderInput](https://traderinput.com/research/naked-vpoc/) says the published discussion is about the level being traded again, and that the count does not time an entry or say what price does on contact. This note did not recompute their retest rates and does not quote them.
- **Entry.** The first 5-minute bar that trades the naked POC. If that bar closes back on the side it came from, fade it (short if the approach was from above). If the bar closes through the POC, no trade.
- **Stop.** The far side of the entry bar. **Not in the source.**
- **Exit.** Today's session VWAP from 08:20, or 14:55.
- **Claim.** The first return to an untouched POC is a reaction, not an automatic reversal. The close back is the reaction; a close through is acceptance.
- **Other side.** The inventory that did the most business at that price yesterday and was never retested. In a Treasury session that inventory is often the post-08:30 value that the afternoon never revisited.

## 6. Anchored VWAP, session VWAP, delta from bars

Brian Shannon is the public source for anchoring VWAP at an event rather than at the session open. [Deepvue's summary of his rules](https://deepvue.com/indicators/avwap/) lists five: start at an event that matters, prefer price holding one side of the line, buy a pullback that holds the line, watch for a reclaim, stop at the line. [Financial Wisdom's notes on his guide](https://www.financialwisdomtv.com/post/maximum-trading-gains-using-price-time-volume) list anchors at a high-volume event, a measurable fundamental event "like earnings or fed announcement," a swing high or low, and a gap. Shannon's own clips (for example [nWI0ba98JNs](https://www.youtube.com/watch?v=nWI0ba98JNs)) say he does not buy the first touch; the line is a level of interest, and he wants evidence on a short timeframe that it held. The pages do not fix the price field inside the average. This note uses (high + low + close) / 3. **That choice is not in the pages consulted.**

Catalogue S09 and S10 are the session VWAP from 08:20: trade the cross, or fade a close outside the ±2 standard-deviation band. The rules below are the event anchor, the pullback, and the rejection, which S09/S10 do not state.

### W32. Anchored VWAP from the 08:30 bar, or from the FOMC bar

- **Anchor.** On a day with a scheduled 08:30 New York release, the anchor bar is the 5-minute bar that contains 08:30 (the 08:30–08:35 bar). On an FOMC statement day, the anchor is the 5-minute bar that contains 14:00. No anchor, no trade. The Fed-announcement anchor is the Financial Wisdom summary of Shannon. The 08:30 clock as the Treasury instance of "a measurable fundamental event" is this note's application.
- **Entry.** After the anchor, the first 5-minute bar that tags the anchored VWAP (low at or below it, for a long) and closes back above it, and only if the close of the prior bar was also above it (a pullback, not a first reclaim from below). Short is the mirror. Deepvue's "lighter volume" is not used: they give no multiple.
- **Stop.** A close back through the anchored VWAP. Deepvue: stop at the line.
- **Exit.** That same close, or 14:55. The quiet-hours variant of this project is flat into FOMC; this rule trades after the statement, so it belongs in the all-hours variant only.
- **Claim.** The average price paid since the release is the line the post-release inventory defends or abandons.
- **Other side.** The account that bought the release and is flat at the anchored average. If they defend it, the pullback holds. If they are longer than they want, the line breaks and the rule is stopped. That is the Treasury data trade in VWAP form.

### W33. Anchored VWAP from the overnight extreme

- **Anchor.** The low of the session from 18:00 New York the prior evening to 08:19, if the RTH open is above that low. Anchor the VWAP at the 5-minute bar that made the low. Mirror from the overnight high if the open is below it.
- **Entry / stop / exit.** Same tag-and-close as W32.
- **Claim.** Shannon's swing-low anchor, with the swing defined as the overnight extreme so it is fixed before the RTH open. He does not specify "the Globex low" as the only swing.
- **Other side.** The overnight seller whose average since the low is the line. London hours often make that low.

### W34. Trend-day pullback to VWAP or to +1 sigma

- **Regime.** Session VWAP from 08:20 is at least one tick higher than it was 30 minutes ago, and no 5-minute bar since 09:00 has closed below VWAP. [footprint-lab](https://footprint-lab.com/guides/vwap-trading/) setup 2: "steep VWAP, an opening drive, price holding one side of the line." Their page is written for ES, NQ and gold, and it says the 09:30 reason for VWAP is equity-specific. The regime test above is this note's reading of "steep" and "holding one side." The 30-minute slope window is **not in the source**.
- **Entry.** A 5-minute bar tags VWAP or the +1 standard-deviation band and closes back above VWAP, with a low above the prior bar's low. They also want "returning buy delta." The bar proxy for that delta is a close in the upper half of the bar. **The half-bar proxy is not theirs.** They assume a footprint.
- **Stop.** Below the pullback low.
- **Exit.** A close below VWAP. Their explicit negative rule: do not fade a +2 or +3 sigma tag while this regime holds. That prohibition is part of the rule.
- **Claim.** On a one-sided VWAP day the pullback to the line is the entry, and the outer band is not a fade.
- **Other side.** VWAP-benchmarked buying that was not filled on the drive and steps in on the dip. In Treasuries that buyer is often an execution algo working a duration order, not a view.

### W35. VWAP reclaim or rejection, target the first band

- **Entry.** Reclaim: a bar opens below session VWAP and closes above it. Long, target the +1 sigma band. Rejection: a bar trades up to VWAP and closes back below it. Short, target the −1 sigma band. footprint-lab setup 3. They add an order-flow tell at the line. **Not required here**, because the bar close is the tell they also describe ("failed reclaim" versus "reclaims and holds").
- **Stop.** A close back through VWAP against the position.
- **Exit.** The ±1 sigma target, the stop, or 14:55.
- **Claim.** The cross of VWAP is the change of control, and the first band is the near target.
- **Other side.** The account positioned on the other side of the line. S09 flips on every cross and has no band target. This rule takes one cross and exits at the band.

### W36. Balance day, fade a rejected +2 sigma tag

- **Regime.** Session VWAP has been crossed at least twice since 08:20, and the IB has not been extended. footprint-lab setup 1: "flat VWAP, price has crossed it two or more times, initial balance not extended."
- **Entry.** A bar tags the +2 sigma band and closes back below the +1 sigma band. Short. Mirror at −2 sigma. They want absorption or cumulative-delta divergence at the band as confirmation. W37 is that confirmation as a separate, stricter trial. This rule is the price rejection alone.
- **Stop.** The tag high.
- **Exit.** Session VWAP.
- **Difference from S10.** S10 fades a close outside the band. This rule requires the close to come back inside, and only when VWAP is flat and the IB has not extended.
- **Other side.** The late buyer at the band on a day that has already rotated through VWAP twice.

### W37. Close-location volume diverges at a session high

- **Proxy.** Footprint delta is not in the bar data. The proxy used here, standard close-location value, is CLV = ((close − low) − (high − close)) / (high − low), and signed volume = CLV × volume. Cumulative signed volume is the sum since 08:20. **footprint-lab did not publish this formula.** They ask for cumulative-delta divergence or absorption at the band. [Trader_XO's 20 June 2025 post](https://x.com/Trader_XO/status/1935987140862611936) describes the same tell on a Bitcoin tape ("CVD divergence while OI stays elevated"), not on a Treasury future. The post is cited as the social version of the idea, not as a ZN result.
- **Entry.** Price makes a session high at or above the +2 sigma band, and cumulative signed volume is below its value at the prior session high. Short at that bar's close. Mirror at a session low.
- **Stop.** The new extreme.
- **Exit.** Session VWAP, or 14:55.
- **Claim.** A new high that the bar-proxy "delta" does not confirm is the exhaustion footprint-lab and the X post describe.
- **Other side.** The buyer who paid the high. If the proxy is only the close location, the buyer may still have been real and the rule is just an IBS-style fade (catalogue R08) with a memory. The trial should say so if the proxy and R08 fire together.

## 7. London range, opening-range variants, Camarilla

### W38. Break of the pre-08:20 London range

- **Range.** High and low from 08:00 Europe/London to 08:20 America/New_York. [Perfiltrade](https://www.perfiltrade.com/en/learn/session-high-low-statistics-ten-futures) (updated 1 October 2026) defines London as 08:00–16:30 local, with daylight saving handled, and states that London closes at 11:30 Eastern. They do not give a trade.
- **What they measured, which is not a P&L.** On the 24-hour day, the share of daily highs that fell in the London/New York overlap was 30.4% in ZT (n = 4,184), 27.9% in ZF (n = 4,180), 26.8% in ZN (n = 4,165) and 27.4% in ZB (n = 4,171), from 2010-06-07 to 2026-09-15. Their rough random-walk benchmark for that overlap in Treasuries is about 9%. The rest of the New York session, 11:30–15:00, held 15.1% to 17.5% of highs. They warn that the study says which window the extreme landed in, not that a breakout of the window pays, and that the overlap is two to three hours wide.
- **Entry.** After 08:20, the first 5-minute close beyond the pre-08:20 London high (long) or low (short).
- **Stop.** A close back inside that range.
- **Exit.** 11:30 New York, which is their London close, or the stop.
- **Claim.** The Treasury daily extreme clusters in the overlap more than a flat clock would suggest, so the break of the range London has already built is the direction into that overlap. The claim's second half is this note's hypothesis. Perfiltrade does not make it.
- **Other side.** The London account that is long the top of its own range and has to decide, at the New York data open, whether to hold. A break that sticks forces that inventory out. A failed break of this London range is not a separate ID. W41 fades a failed break of the 08:20–08:35 range, which is a different box.

### W39. Fifteen-minute opening range, enter on the retest

- **Range.** 08:20–08:35 high and low. This is not catalogue S01, which is 08:20–08:50 and enters on the first close beyond the range.
- **Entry.** After 08:35, a 5-minute close beyond the range sets the side. Do not enter there. Enter on the first later bar that tags the broken level and closes back beyond it. [Steady Turtle](https://www.steady-turtle.com/knowledge/opening-range-breakout-strategy) describes the retest, on index futures, and says ZB and ZN "all have tradeable opening ranges" without giving a bond result. A [FuturesTrading comment thread](https://www.reddit.com/r/FuturesTrading/comments/1joy48s/15_minute_opening_range_break_strategy/) describes the same retest on MNQ. Neither is a Treasury study.
- **Stop.** The far side of the retest bar.
- **Exit.** One width of the opening range beyond the entry, or 14:55. **The one-width target is not in those two sources.**
- **Claim.** The break shows the side; the retest is the entry with a tighter stop than the break itself.
- **Other side.** The chaser of the first close beyond the 08:35 range. The retest is their give-back.

### W40. Opening-range break, then a limit at VWAP

- **Range.** Same 08:20–08:35 range.
- **Entry.** A 5-minute close beyond the range sets the side. The entry is a limit at the session VWAP, in that direction only, while price remains beyond the range. [RicoTrades_21, 2 December 2026](https://www.tradingview.com/chart/MNQ1!/th0xXvjB-Anatomy-of-a-real-ORB-VWAP-retest-trade-on-MNQ/), on MNQ: he does not chase the break; he buys the pullback to VWAP. One worked example, not a sample.
- **Stop.** The other side of the opening range. **His example used a stop that survived a dip under the entry; he does not publish a universal stop.** The OR low is this note's choice for a long.
- **Exit.** 14:55. He describes a trail after about +1R in that one trade. The trail is not coded.
- **Claim.** The break is the intent; VWAP is a better price than the break.
- **Other side.** The same chaser as W39, with the added claim that the unfilled VWAP buyer is the bid.

### W41. Failed opening-range break, target VWAP

- **Entry.** A 5-minute close beyond the 08:20–08:35 range, then a 5-minute close back inside the range within the next three bars. Fade toward session VWAP. Steady Turtle: "OR fade into overnight VWAP: when a break fails, the Session VWAP indicator often marks the magnet the reversal pulls toward." They say "overnight VWAP." This rule uses the 08:20 session VWAP. Using the 18:00-anchored VWAP instead is a second trial and is not what is written here.
- **Stop.** The failed extreme.
- **Exit.** VWAP, or 14:55.
- **Claim.** A break of the opening range that immediately returns inside travels back to VWAP.
- **Other side.** The breakout buyer from W39 who is now trapped. Three bars is **not in the source**; it is a bound so "fails" has a clock.

### W42. Camarilla fade of H3 and L3

- **Levels.** From the prior RTH high H, low L and close C, range R = H − L. H3 = C + R × 1.1 / 4, H4 = C + R × 1.1 / 2, L3 and L4 the mirrors. [MyPivots](https://www.mypivots.com/articles/glossary.aspx?qterm=Camarilla%20Pivot%20Points) and [TradingView's pivot documentation as cited by PatternsWizard](https://patternswizard.com/camarilla-pivots/) print this formula. Catalogue S07 is the floor pivot at R1/S1, which uses (H+L+C)/3. Camarilla is centered on the close.
- **Entry.** Only if the RTH open is between L3 and H3. Short a trade at H3, long a trade at L3.
- **Stop.** Beyond H4 for a short, beyond L4 for a long. PatternsWizard's summary of the LuxAlgo note.
- **Exit.** The opposite third level (a short at H3 targets L3), or the RTH close. PatternsWizard's own test description says they sold at H3 and bought back at the close. Both exits should be reported; the counted rule uses the opposite third level, and a 14:55 flat if it is not hit.
- **Claim.** Inside the third levels the day is a range; H3 and L3 are the fades, H4 and L4 are the stops and the breakout lines.
- **Other side.** The trader who treats H3, a small fraction of yesterday's range off the close, as a breakout. In ZN that distance is often a few ticks, so the fade is a settlement-magnet trade in disguise. Costs will dominate if the level is closer than the spread. That is a reason to measure it, not a reason to skip the count.

### W43. Camarilla break of H4 and L4

- **Entry.** A 5-minute close above H4, long; below L4, short. Same formula as W42.
- **Stop.** A close back through H3 (for a long) or L3.
- **Exit.** H5 = (H / L) × C for a long, L5 = C − (H5 − C) for a short, as [MyAlgoMate](https://myalgomate.com/tools/camarilla-calculator) and PatternsWizard print it. Flat at 14:55 if not hit.
- **Claim.** A push through the fourth level is the trend day the H3 fade is not supposed to fight. PatternsWizard notes that the fade fails on trend days and that H4/L4 is the intended catch.
- **Other side.** The W42 fader. The two rules are a pair and will often take opposite sides of the same day. Count both; do not drop one after seeing the other.

### W44. ADX gapper: gap against a strong trend, buy the reclaim

- **Setup.** ADX(12) > 30. For a long, +DI(28) > −DI(28). Today's RTH open is below yesterday's RTH low. [TradingCoachU](https://www.tradingcoachu.com/adx-indicator-strategy/) says this is the *Street Smarts* "ADX Gapper," and [CryptoDataDownload's note](https://www.cryptodatadownload.com/blog/posts/adx-gapper-trading-strategy-filtered-python) prints the same 12 and 28. TradingCoachU's worked examples loosen the gap to the prior close. This rule uses the prior low, which is the sentence in their rules paragraph.
- **Conflict.** A [Trade Loss Tracker summary](https://tradelosstracker.com/library/book/102-street-smarts-high-probability-short-term-trading/extended) describes an ADX gapper that buys a gap in the direction of the trend. A [TradingView port](https://www.tradingview.com/script/KXULpvQ6-ADX-Gapper/) shorts a gap up when −DI > +DI. Those are the opposite trade. This ID follows the "gap against the trend, stop at yesterday's extreme" version because two independent write-ups of the book agree on it. The with-trend version is not given an ID; it would be a second trial if the book is checked.
- **Entry.** Buy stop at yesterday's RTH low. Short is the mirror (open above yesterday's high, −DI > +DI, sell stop at yesterday's high).
- **Stop.** Today's low, once filled (TradingCoachU).
- **Exit.** Their rule: exit before the close, or carry overnight "if it closes strongly." They do not define strongly. **Test convention:** always flat at the RTH close. The overnight carry is not in this trial.
- **Claim.** In a trend already confirmed by ADX and DI, a gap the wrong way that comes back through yesterday's extreme is a pullback, not a reversal.
- **Other side.** The gap-fade crowd. Oops (W18) fades a gap with no trend filter. This rule buys the same gap only when the higher-timeframe direction says the gap is the dip.

## 8. A published bond-futures intraday rule, on a different market

### W45. First fifteen minutes predict the last fifteen

- **Source.** Wei Zhang, Pengfei Wang and Yi Li, "Bond intraday momentum," *Journal of Behavioral and Experimental Finance* 31 (2021), [doi:10.1016/j.jbef.2021.100515](https://doi.org/10.1016/j.jbef.2021.100515). The abstract, repeated on [RePEc](https://ideas.repec.org/a/eee/beexfi/v31y2021ics2214635021000599.html): the first fifteen-minute return predicts the last fifteen-minute return in Chinese Treasury bond futures. The predictive power is stronger on days with low volume, high volatility, a positive first fifteen-minute return, and no news before the session. A [Scribd copy of the article](https://www.scribd.com/document/980253313/Bond-Intraday-Momentum-2021-Journal-of-Behavioral-and-Experimental-Finance) says the main contract is the Chinese five-year, with hours 9:15–15:15 and a lunch break 11:30–13:00, and that they also looked at the two-year and the ten-year. This note did not re-estimate their regression and does not quote a coefficient.
- **Entry, as the US-clock analogue.** At 14:40 New York, take the sign of the 08:20–08:35 return. Flat at 14:55. The Chinese clock is the first and last fifteen minutes of their own session. Mapping those onto 08:20 and 14:40 is an adaptation, and it is not what they estimated.
- **Filters.** They name low volume, high volatility, a positive first return, and no news. They do not, in the abstract, give the volume or volatility cutoff. The counted rule is the sign only. The filters are a second trial once the paper's definitions are copied, not invented.
- **Claim.** In Chinese bond futures, the early return predicts the last fifteen minutes, in the same direction. Catalogue M01 is the first thirty minutes to the last thirty, from equity-index work, and M02 is the rest-of-day return into the last thirty minutes, which Baltussen et al. did estimate on bond futures. This window is fifteen minutes at both ends. It is a different specification, estimated on a different bond market.
- **Other side.** Their interpretation is not fully in the abstract. The equity papers this project already cites (Gao; Baltussen) point at dealers hedging options and at leveraged products into the close. Whether that mechanism exists in Chinese bond futures, or in ZN into 14:55, is not established by the abstract. Rank this as a replication candidate, not as evidence about CME Treasuries.

## Not counted

These were seen and are not in the 45.

- **Elliott wave, Gann angles, hand-drawn trendlines.** The wave-1 note already excludes them. Nothing found makes them mechanical.
- **Wolfe wave and Three Little Indians.** Named in secondary summaries of *Street Smarts*. The pages did not give a rule that can be coded without a discretionary swing count.
- **Low-volume-node traversal.** [Ironbeam](https://www.ironbeam.com/futures-volume-profile/), [Alpha Flow](https://alphaflowtrader.com/volume-profile-trading-guide/) and footprint-lab all say price moves quickly through a low-volume node toward the next high-volume node. None of the pages opened gives the cutoff that makes a bin a "low-volume node." Without that cutoff the rule is a picture.
- **Poor high, as a touch trade.** [beyondcandlesticks](https://beyondcandlesticks.substack.com/p/structural-imperfections-and-subtle) defines a poor high as a session that ends at an extreme with no rejection tail. The page does not give an entry, a stop or a hold. Journalplus's "within 2–3 ES points" is an equity-index distance.
- **Double-distribution trend day.** AlgoStorm says to stop fading and to buy a pullback into single prints. Single prints are not defined on bars in that page.
- **One-time-framing.** Listed in the ShadowTrader glossary index. The definition page was not opened, so no rule is stated.
- **Curve confirmation and a TICK-like breadth of ZT, ZF, ZN, ZB and UB.** No page or X post found states "long ZN only if ZF and ZB agree" with a bar size, a window and an exit. Perfiltrade's relevant fact is the negative one: the four Treasury contracts put their daily highs in the same windows, within about four points of each other. [@AQ_MND, 22 October 2026](https://x.com/AQ_MND/status/2113385900440764679) is a rates desk note, not a signal: after a rally through 5% in the 10-year, "2s/10s finished super flat at 31 / max resistance," and "hedgers just have to know when market profile is going to potentially cause a problem" when a large pile of short-dated Treasury futures calls is run through. That is evidence the words are used on the desk. It is not a rule. A testable sketch, **parameters mine, not counted:** at the close of a 15-minute bar, if ZN, ZF and ZB all have a positive return over that bar, long ZN for the next 15 minutes; if all three are negative, short ZN; otherwise flat. The economic content would be that a 10-year move the 5-year and the bond do not confirm is a local print. Perfiltrade says the extremes arrive together, which is consistent with confirmation being common and therefore cheap, or with it being the real information. The trial would have to say which.
- **A fade into the 15:00 futures settlement.** CME's lead-month procedure, as summarised on the [client-systems page](https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries): if the lead month trades between 13:59:30 and 14:00:00 Central (14:59:30–15:00:00 Eastern), settlement is the VWAP of those trades. TAS exists so a hedger can trade at a spread to that unknown print ([CME TAS FAQ](https://www.cmegroup.com/articles/faqs/faq-trading-at-settlement-tas-for-us-treasury-futures.html)). No source found states a mechanical fade of a deviation from that minute. The cash-market fact is different: Dyer, Fleming and Shachar, [Liberty Street Economics, 22 September 2026](https://ideas.repec.org/p/fip/fednls/103802.html), abstract only, say Treasury cash trading concentrates at index strike times and shifted from about 15:00 to about 16:00 after a provider moved its strike in January 2021. That is not a futures-settlement fade.
- **Chinese 30-year futures, 5‱ in five minutes, and a 500-lot fade.** A search snippet of a [资管云 course page](https://www.ziguanyun.com/course/article/detail/13851) describes following a 5-minute move larger than 5‱ on TL, and fading a 500-lot print. The page itself returned no article text when opened. Not counted.
- **Williams 2-period rate of change on bonds.** The transcript of Raschke's [3 May 2019 webinar](https://www.youtube.com/watch?v=OSgKXNyjOZ4) says she has "a two period rate of change plotted on the bonds, a daily bond chart." The excerpt gives no entry.
- **Bund and gilt.** No mechanical intraday rule with parameters, aimed at FGBL or the long gilt, turned up in this pass. A 2011 Korean-journal abstract on long-gilt seasonality ([KCI](https://www.kci.go.kr/kciportal/ci/sereArticleSearch/ciSereArtiView.kci?sereArticleSearchBean.artiId=ART001616230)) is about the distribution of volume and duration, not a trade.
- **08:30 and 10:00 volatility spikes.** Bollerslev, Cai and Song, *Journal of Empirical Finance* 7 (2000), [PDF](https://public.econ.duke.edu/~boller/Published_Papers/joef_00.pdf), on five-minute US T-bond futures, 1994–1997: absolute returns spike at 08:30 and 10:00 Eastern, and the U-shape across the day is weaker than in equities. That is a fact about when the market moves. It is not an entry.

## What X returned

Searches on Treasury futures, ZN, ZB, Bund, VWAP, opening range, value area and footprint returned mostly macro commentary, equity-index opening-range talk, and crypto. The posts worth keeping:

- [@AQ_MND](https://x.com/AQ_MND/status/2113385900440764679), 22 October 2026. A mortgage and rates close note. Market profile and a flat 2s10s are the language. No order.
- [@Trader_XO](https://x.com/Trader_XO/status/1935987140862611936), 20 June 2025. London-session value, then CVD divergence with open interest still high as an exhaustion tell. The tape is Bitcoin.
- [@MTdepak](https://x.com/MTdepak/status/2129604323617214716), 6 December 2026. A 0DTE checklist: the 15-minute opening range plus VWAP trend, a 5-minute close, volume, structure and a stop. Equity options, not bonds. It is the retail form of W39.
- [@dgoldzz](https://x.com/dgoldzz/status/2129254181634465886), 5 December 2026. An anchored VWAP from the start of a selloff, used as a short-covering target, with a separate remark about deleveraging in Treasury-linked companies. The chart level in the post is a crypto price. The anchor-from-the-event idea is W32's family.

**Gaps on the social lane.** This pass did not find a rates futures trader, a Bund trader or a gilt trader posting a full mechanical setup (entry, stop, exit, bar size) on X. The desk post that is actually about Treasuries is the AQ_MND note, and it is a close commentary.

## The 15 to test first

Ranked for a Treasury futures book at 5 minutes to one day, by how specific the other side is and by whether the source had bonds in mind. Not by how famous the name is. None of these has been run on this repo's data.

1. **W21 and W22, Taylor buy-day and sell-short-day reclaims.** StoneX states the trigger and names the financial-futures hedger: a few days of lifting, then hedge sales that make the excess high. The holding period is one to two sessions, which sits in the slow intraday book and the overnight book. The stop is not in the source and has to be frozen before any test.
2. **W03 and W04, Crabel ORB after NR4 and NR7.** The pattern definitions were published with T-bond examples, and the contraction-versus-expansion comparison is the cleanest control in this list. The 64% figure is a gross, multi-market, pit-era average. The electronic 08:20 open is not the pit open. Test W01 on all days as the control, then W03 and W04 as the filters, and do not tune Stretch.
3. **W26, the failed initial-balance auction.** The Treasury first hour contains 08:30. The rule fades a data break that cannot last 30 minutes and targets the other side of the hour. The other side is the headline chase. Catalogue S03 takes the other side of the same break; report the overlap.
4. **W32, anchored VWAP from the 08:30 bar.** The release is an objective anchor, which is the condition Shannon and the Deepvue summary require. The other side is the post-release inventory at its own average. FOMC at 14:00 is the same rule on a different clock and should be a separate trial, because the quiet-hours book is flat into that window.
5. **W23, look above or below a two-day balance and fail.** ShadowTrader's stop and target are explicit. The "two-day box" is this note's stand-in for "tight," and that choice should be pre-registered, not searched. The other side is the breakout stop just outside a balance. They warn that a prior-day high is not this setup; S05 already covers that.
6. **W38, the pre-08:20 London range, broken during the overlap.** Perfiltrade's ZN number (26.8% of 24-hour highs in the overlap, against a benchmark they put near 9%, n = 4,165) is a location fact, not a strategy result. It is still the best clock evidence in this wave that the London-to-New-York handoff is where the Treasury extreme is made. The trade is a hypothesis laid on top of that fact.
7. **W25, the last-30-minute spike, judged by the next open.** Treasury settlement is a 30-second VWAP at 15:00 Eastern, and TAS exists so hedgers can hit it. A late spike is their inventory. ShadowTrader's three open locations are the rule; the order this note attached to "monitor" should be frozen as written.
8. **W15, Momentum Pinball.** The indicator, the 30/70 levels, the first-hour stop and the one re-entry are unusually complete. On ZN the first hour contains the data. Split the results into 08:30 days and other days before reading a Sharpe.
9. **W12, Turtle Soup.** The other side is a real one: CTA and trend systems that buy a 20-day Treasury breakout. The exit in the public summaries is vague; the counted trial flats at the RTH close, which may cut the trade before the failed breakout has paid. A second, pre-registered exit (for example the next session's close) should be declared as a second trial, not chosen later.
10. **W13, the 80-20.** A trend day that closes on its extreme, faded the next morning when the extension fails. That is the Treasury trend day after a surprise. The 5-to-15-tick overshoot on the kagels page is a guideline and is not in the counted rule.
11. **W41, the failed 15-minute opening range, back to VWAP.** Shorter than S01's 30 minutes, and it fades the failure instead of following the break. The three-bar limit on the failure is this note's clock. The other side is the opening-range breakout buyer, which W39 and W40 are.
12. **W34, the VWAP pullback on a one-sided morning.** The other side is a VWAP execution algo that missed the drive. The 30-minute slope test and the close-location proxy for delta are this note's additions and have to stay labeled. Do not fade the +2 band on the same day; that prohibition is the source's.
13. **W42 and W43, Camarilla H3 fade and H4 break, as a pair.** The levels are a formula off yesterday's close, which in this market is the settlement neighbourhood. H3 is close to the close, so the fade may be smaller than the cost. Report the distance to H3 in ticks before reading the P&L.
14. **W44, the ADX gapper, gap against the trend.** It is the trend-filtered cousin of Oops, and the two secondary traditions disagree about the direction. The counted version is the fade-the-gap-back-into-the-trend version. If the book is checked and the with-trend version is the real one, this ID should be replaced, not quietly flipped.
15. **W45, the Chinese first-fifteen to last-fifteen, replicated on ZN at 08:20 and 14:40.** It is the only rule in the list whose published estimate is on bond futures. The market is the Chinese five-year, with a lunch break and a retail-heavy book. Baltussen's bond-futures result is already M02, on a different window. W45 earns a place because the window is not M01 or M02, and it loses any claim to be evidence until it is re-estimated here.

Left just outside the fifteen, on purpose: W18 Oops, because Williams says the gap has mostly disappeared; W14 Holy Grail and W19 volatility breakout, because this repo's trend and breakout tests on quiet ZN hours already lost and these are stricter versions of that family rather than a new other-side; W02, because the overnight hold is a different book. They stay in the count. They are not the first fifteen to spend a pre-registration on.

## Uncertainty

- *Street Smarts* was not in front of this note. Turtle Soup's 5-to-10 ticks, the Holy Grail bar, the Anti's missing stop, Momentum Pinball's "morning" exit, and the ADX gapper's direction all rest on secondary pages, and those pages disagree on the gapper.
- Crabel's 64% and the seven-times profit line are a historical multi-market gross average, as quoted by a 2012 pattern blog from his work. They are not a costed ZN result, and the opening range he defines as thirty seconds is approximated here by five minutes.
- StoneX says Taylor's book is inconsistent if read as a mechanical system. W21 and W22 use only the triggers that page states.
- ShadowTrader's "tight" balance and "monitor the spike" are qualitative. The two-day box and the entry orders are marked as this note's reading.
- Perfiltrade measures where the extreme printed. It does not measure a breakout's expectancy.
- Zhang, Wang and Li estimate a Chinese contract. The 08:20 / 14:40 mapping is an adaptation.
- The X searches run for this wave did not produce a rates-pod setup with an entry and an exit. Absence of that post is not evidence the setup is unused. It is a gap in what this search returned.
