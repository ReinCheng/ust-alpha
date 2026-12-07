# Stress losses and practice of selling Treasury option volatility

Read on 2026-12-07. No account was created and no terms page was accepted. Every figure below is from a page that rendered on that read, or from a page already opened the same day for `research/lit/gemini_app/grok_dr35/check.md` and cited there. A search snippet that was not on a rendered page is not used as a fact. Where a paywall cut the article, only the sentences that rendered are used.

This card is for a later pre-registration of VRP-1: selling delta-hedged at-the-money options on 10-year (`OZN`), and possibly 5-year (`OZF`) and bond (`OZB`) Treasury futures, 5 to 45 days to expiry, marked from daily settlements. It is not a backtest. Heston and Todorov, and Choi, Mueller and Vedolin, are not re-derived. Their bounds are the ones already recorded in `research/lit/gemini_app/grok_dr35/check.md`. Ticks, fees and exercise are in `research/lit/option_costs/grok/cards.md`.

MOVE in this card is the ICE BofA MOVE index, a yield-volatility level. A MOVE print is not a profit or a loss of a short option book.

## 1. Named stress episodes

No opened page gave a profit and loss for a delta-hedged at-the-money short of `OZN`, `OZF` or `OZB` in any episode below. What rendered is a volatility level, a cash-market range, or a loss on a different book (OTC swaptions, structured-note hedges, or a covered call on the TLT ETF).

### May–June 2013, taper tantrum

A May–June 2013 peak in MOVE, and a realized-versus-implied print for 10-year futures options, were **not found**.

The only opened MOVE print near the episode is on yieldcurve.pro, dated 2 October 2026, table 1. That table is “the day the more stressed index peaked,” using ICE MOVE and Cboe VIX via Yahoo Finance. The 2013 row is **5 July 2013, MOVE 117.9, VIX 14.9**. That date is after the 22 May speech and the June FOMC. The page does not call 117.9 the tantrum peak. Karsten Kagels, on the opened MOVE note at kagels-trading.com, says he will not use Yahoo to overturn an ICE high. The 117.9 figure is a Yahoo reconstruction on the day yieldcurve.pro’s rule picked, not an ICE tantrum peak and not a strategy result.

### 15 October 2014, flash rally

Liberty Street Economics, Michael Fleming, Frank Keane, Ernst Schaumburg and others, 20 July 2015, “The U.S. Treasury Market on October 15, 2014”:

> The 37-basis-point trading range in the ten-year Treasury note on October 15 was highly unusual.

The same page says retail sales at 8:30 a.m. New York time were well before the round trip, the event window studied is 9:33–9:45 a.m., volume was a record, trading was continuous, and short positions in US interest rates had been unwinding into that day. A MOVE level and an implied-volatility level were **not on that page**. The joint staff report linked from it was **not opened**. A 16 basis-point drop inside 9:33–9:45 was a search snippet and did not render, so it is not used.

https://treasuryandrisk.com/2014/10/15/why-treasuries-rallied-big/ returned a reprint stub. The article body did not render. A MOVE of 74.6 from an earlier snippet is **not verified**.

### March 2020

Kagels’s opened note gives a Yahoo Finance close of MOVE at **163.7 on 9 March 2020**. yieldcurve.pro’s table 1 prints **124.5 on 16 March 2020**, the day its rule says the more stressed of MOVE and VIX peaked (VIX 82.7 that day). That 124.5 is not the Covid MOVE peak. Kagels’s caveat on Yahoo applies to both.

A realized-versus-implied comparison for 10-year futures options in March 2020 was **not found**. A short-volatility fund loss, an option-income ETF loss, or a bank desk’s option loss for that month was **not found** on a page that rendered. Pages that describe the March 2020 cash “dash for cash” and the basis-trade unwind were not used: they are a different trade.

Heston and Todorov’s opened sample runs into 2020. The prior check records no Treasury subperiod Sharpe for March 2020.

### 2022, CPI and FOMC shocks

Bloomberg, as republished by Wealth Management on 8 November 2022 (Lee and McCormick, “Wall Street’s Alchemists Turbocharged Wild Swings in Treasuries”):

- MOVE “last month” (October 2022) **breached 160**, then was **128** on the Monday of the article, “almost double its five-year average,” near the highest since the aftermath of the financial crisis.
- Range accruals were estimated at **$40 billion** outstanding. Dealers had sold options to hedge them. After the curve inverted, “they were losing more on their hedges than they were making on their long-vol exposures.”
- Formosa callable US-dollar notes were “over **$200 billion** outstanding.” Investors in those notes were selling an option. Issuance drying up removed a supply of volatility.

No dollar desk profit and loss is on that page. A CPI-day or FOMC-day realized-minus-implied number for Treasury futures options was **not found**.

### March 2023, SVB

Three secondary pages already opened for the prior check print the same ICE BofA MOVE peak: **198.7 on 15 March 2023** (Diamond Hill, from a Bloomberg chart; SoFi’s March 2023 lookback) and **198.71** (SIFMA, as relayed by Finadium). Those URLs are in `grok_dr35/check.md`. The level was not re-fetched for this card. It is a volatility level.

ICE, March 2023, “A duration crisis for markets” (Amanda Hindlian and Harley Bassman). MOVE “hit its highest level in over 13 years.” Bassman:

> The components of the MOVE have been realizing about 175, coincident with a MOVE Index of 160 to 180. Since the MOVE is a measure of the projected volatility over the next month, and the MOVE is still clipping well above 150, this implies the market believes volatility will not abate soon.

“A MOVE above 150 implies continued risk.” He calls the episode a duration crisis, distinct from the 2008–09 credit crisis. “Realizing about 175” is Bassman on the MOVE components (yield volatility of the basket). It is not a measured realized volatility of 10-year futures options, and it is not a dollar result.

IFR, issue 2486, 3–9 June 2023, Christopher Whittall, opened the same day: sources familiar said Goldman’s interest-rate options desk **“lost hundreds of millions of dollars”** around the March 2023 reversal. Goldman declined to comment. That is not a filed dollar. The desk is swaptions and interest-rate options, not an `OZN` straddle book. The same article: the top 25 banks made **US$2.7 billion** trading interest-rate options and non-linear rates in the first quarter of 2023 (Vali Analytics), more than double a year earlier; nearly **US$10 trillion** notional year to date, up 82 percent versus 2022 (ISDA); the 2-year Treasury yield fell **61 basis points on 13 March 2023** (Refinitiv); daily 2-year moves exceeded 20 basis points more often that March than in September 2008.

Directional CTA and hedge-fund losses in Treasuries and SOFR futures, reported by Reuters and the Financial Times around SVB, are shorts of the rate. They are not short volatility. They are not used as a VRP-1 loss.

yieldcurve.pro’s table 1 prints MOVE **182.6 on 20 March 2023** (VIX 24.1), again the day its stressed-index rule fired, via Yahoo. That is a different date and a different source from the 198.7 ICE print.

### April 2025, tariff shock

Income Research + Management, “Fixed Income Market Update,” April 2025, data as of 30 April 2025, Bloomberg as the page’s market source:

> Rate volatility spiked in the first week of the month as the MOVE Index increased from 101 to nearly 140, the highest level since October 2023, before ending the month at 112.

The same note: the 30-year yield rose 11 basis points on the month to 4.68 percent; the 2-year fell 28 basis points to 3.61 percent. Kagels’s Yahoo close of **139.9 on 8 April 2025** is the same week. A strategy profit and loss was not on either page.

https://www.reuters.com/markets/global-markets-stress-graphic-pix-2025-04-04/ returned a script wall. A MOVE of 125.71 on Friday 4 April 2025 did not render and is **not verified**.

### 2026

Risk.net, 24 November 2026, “Interest rate derivatives house of the year: Natixis,” which rendered in full:

> The outbreak of the war in Iran on February 28 wrong-footed most interest rate dealers. Interest rate caps sold to corporate borrowers and hedged with swaptions left the Street short payer skew – the difference between at- and out-of-the-money options on US interest rates. When swaptions vol surged in March, some of the industry’s biggest names took heavy losses.

No dollar loss is in that article. Natixis had sold **billions of dollars in notional** of caps struck at around **5 percent**. The article’s point is that Natixis’s US-dollar rates volatility desk had its best month of the year, because it hedged with Saudi riyal caps rather than with at-the-money dollar swaptions. This is an OTC cap and swaption book. It is not an `OZN` straddle.

The linked Risk.net piece, Becker and Baird-Remba, 15 June 2026, “How vol eruption blew up Goldman’s rates book,” rendered only the standfirst and the first sentences, then a subscription wall:

> Losses linked to interest rate hedges sold to corporate clients are thought to have played a part in Goldman Sach’s fixed income, currencies and commodities (Ficc) division missing earnings expectations by nearly $1 billion in the first quarter.

“Thought to have played a part” and “missing earnings expectations” are the words on the page. A confirmed short-volatility loss, and an `OZN` loss, were not in the sentences that rendered. The standfirst says dealers were short payer skew from corporate and hedge-fund flows, and then the Iran war.

A 2026 MOVE close (including a search-board print of 90.43 on 4 December 2026) was **not opened** and is not used. Bassman’s May 2024 ICE interview, below, is a general rule of thumb from 2024. It is not a 2026 stress print.

## 2. Track records after 2012

A net Sharpe, a worst month, and a drawdown for a systematic delta-hedged at-the-money short of Treasury **futures** options, covering 2013, March 2020, 2022, March 2023 and April 2025, were **not found**.

What does exist, and what it is:

**Heston and Todorov, and Choi, Mueller and Vedolin.** Already checked. Not re-opened. From `grok_dr35/check.md`: the long variance portfolio’s annualised Sharpe is **−2.97** (10-year) and **−1.41** (30-year), sample January 2006 to October 2020 in the caption that rendered, gross of the bid-ask, with no Treasury subperiod for March 2020. A short of that portfolio flips the sign. Choi, Mueller and Vedolin: one-month Treasury variance swaps, annualised Sharpe “just below two” before costs and **1.1 to 2.4** after the historical bid-ask, sample ending **May 2012**. Their delta-hedged at-the-money straddle Sharpe is **0.5** (30-year) to **1.1** (10-year), which is not the variance-swap Sharpe. Neither study is a net-of-spread track record through the episodes in section 1.

**Bakshi, Crosby and Gao, AFA slides, 30 December 2019** (the later Journal of Financial Economics paper adds Hansen; the publisher page and the SSRN abstract did not render on this pass). The slides construct option returns from CME **settlement** prices:

\[
z = \frac{\text{payoff}}{\text{settlement premium}} - 1
\]

for puts and calls struck about 1, 3 and 5 percent out of the money, and for a straddle. Average returns of the **long** option, in percent. 90 percent bootstrap confidence interval in parentheses. SD is the slide’s standard-deviation column.

| Book | Moneyness | Average, percent | 90 percent interval | SD | Observations |
|---|---|---|---|---|---|
| 10-year futures, puts | 5 percent | −93 | −99 to −81 | 110 | 330 |
| 10-year futures, puts | 1 percent | −41 | −54 to −26 | 160 | 330 |
| 10-year futures, straddle |  | −11 | −18 to −3 | 80 | 330 |
| 10-year futures, calls | 1 percent | −11 | −27 to +6 | 180 | 330 |
| 30-year futures, straddle |  | −9 | −16 to −2 | 80 | 337 |
| 30-year futures, calls | 1 percent | −3 | −22 to +18 | 220 | 337 |

A negative average on the long option is the sign a seller wants. These are not delta-hedged returns, not a Sharpe, and not a drawdown. The 1 percent call interval includes zero. Sample start and end dates are **not on the slide**. The holding period is from the settlement date to expiry. The slides do not say that expiry is inside 5 to 45 days. The 2023 journal abstract, seen only as a search extract because ScienceDirect and SSRN did not open, says average excess returns of out-of-the-money puts and calls are negative, unconditionally and conditional on economic states. No Sharpe was in that extract.

**iShares 20+ Year Treasury Bond BuyWrite Strategy ETF (TLTW).** Summary prospectus dated 27 February 2026, Form 497K, periods ended **31 December 2025**. Inception date printed in the table: **18 August 2022**. The fund holds the iShares 20+ Year Treasury Bond ETF and writes one-month call options, tracking the Cboe TLT 2% OTM BuyWrite Index. The index strike is the listed strike closest to **102 percent** of TLT one day before the roll, or closest to 100 percent if the 102 percent premium would be below five basis points of TLT. Total annual fund operating expenses **0.35 percent** (management fee 0.20, acquired-fund fees 0.15).

| | One year | Since inception |
|---|---|---|
| Return before taxes | 11.28 percent | −1.16 percent |
| After taxes on distributions | 6.99 percent | −5.25 percent |
| After taxes on distributions and sale | 6.58 percent | −2.59 percent |
| Cboe TLT 2% OTM BuyWrite Index | 12.46 percent | −0.26 percent |
| ICE BofA US Broad Market Index | 7.15 percent | 2.82 percent |

Best quarter **9.11 percent**, quarter ended 31 March 2023. Worst quarter **−10.84 percent**, quarter ended 30 September 2023. A Sharpe ratio is **not in the filing**. This is a long position in a 20-year-plus bond ETF plus a short covered call about 2 percent out of the money. The since-inception loss and the worst quarter are mostly the bond. They are not the profit and loss of a delta-hedged at-the-money `OZN` straddle. An OTC Markets HTML of the same filing returned 403 on this pass. The numbers above are from the SEC copy that rendered.

## 3. The event variance premium after 2011

**Jonathan H. Wright, NBER Working Paper 28306, December 2020**, PDF opened the same day. A 2025 journal version was not opened separately. The text layer of the tables is column-scrambled in places. The cells below were checked against the prose. Where the prose and a cell differ, both are given.

Design. Weekly CME options on 5-year, 10-year and 30-year Treasury futures, and on E-mini S&P. Friday weeklies exist since 2011 and expire at 2 p.m. Chicago. Wednesday weeklies exist since 2017. The event dummy is the night before expiry. Implied variance in the regressions is **not annualised**, and it is in percentage points of **price**, not yield. Employment sample: January 2011 to August 2020. FOMC sample: June 2017 to August 2020. **CPI is not in this paper.**

Table 2. Extra options-implied variance on the event, coefficient γ in his equation 3.1, Newey–West lag 6. Standard error in parentheses.

| Event | 5-year | 10-year | 30-year | S&P |
|---|---|---|---|---|
| FOMC | 0.042** (0.018) | 0.066*** (0.011) | 0.144*** (0.025) | 0.241** (0.115) |
| Employment | 0.055*** (0.016) | 0.233*** (0.037) | 0.631*** (0.086) | 0.423* (0.223) |

The prose says the 10-year FOMC coefficient is **0.065**. The table cell reads **0.066**. He says 0.065 is a standard deviation of about **25 basis points in price** (the square root of 0.065 is about 0.255 percentage points) and, with a duration “around 6 years,” a little more than **4 basis points in yield**. The 30-year employment coefficient is more than four times the 30-year FOMC coefficient (0.631 / 0.144 is about 4.4).

Table 3, FOMC types, June 2017 to August 2020, 10-year only. Meeting 0.022*** (0.008). Press conference 0.046** (0.023). Summary of Economic Projections 0.017 (0.026), not significant. Only five meetings in the sample have no press conference, and seven have a press conference and no projections. From the start of 2019 every meeting has a press conference. Options expire at 3 p.m. New York, so the press conference, which starts at 2:30, is truncated.

Table 5, average variance risk premia. The equation is printed as realized variance minus implied variance. The prose says the premia are **positive**, meaning implied above realized. The prose is the one used here, and the printed sign of the equation conflicts with it.

| Event | 5-year | 10-year | 30-year | S&P |
|---|---|---|---|---|
| FOMC | 0.019 (0.020) | 0.031** (0.015) | 0.116*** (0.034) | 0.248*** (0.076) |
| Employment | 0.028*** (0.010) | 0.077*** (0.018) | 0.177*** (0.046) | 0.204** (0.100) |

The 5-year FOMC premium is not significant. His reading: on 5-year and 10-year FOMC days, about half the rise in implied variance is a variance risk premium and about half is higher physical volatility (half of 0.066 is 0.033, next to the 10-year cell 0.031). On 30-year FOMC days most of the rise is a risk premium. On employment days only a small share of the 10-year and 30-year rise is a premium (0.077 / 0.233 is about a third; 0.177 / 0.631 is about 28 percent).

Figure 1, as described in the text. The 10-year FOMC event standard deviation is around **45 basis points in price** (about 7 basis points in yield) at March 2018, June 2019 and June 2020. The jobs-day 10-year standard deviation is around **50 basis points in price** until the end of 2016, and lower after that. He does **not** call that a decay of the variance premium. He says it is more likely that uncertainty about the Fed’s reaction to payrolls declined after quantitative easing. A formal test that the premium decayed was **not in the pages read** (the PDF’s last pages, 26–29, were not read). On FOMC days the Treasury futures realisation was never in the top or bottom decile of the option-implied distribution (his probability-integral-transform check).

2019 average daily volume, which he takes from the CME 2019 Options Review, Table 1. Friday: 5-year 36,332, 10-year 140,064, 30-year 28,228. Wednesday: 6,739, 21,262, 4,258. Two-year Friday weeklies had 2019 average daily volume of 142 and were dropped. Their settlements were often the minimum tick.

**Decay after Wright, and CPI.** Not found. A successor that re-estimates his event premium on payrolls, CPI or FOMC after August 2020, and reports whether it shrank, was not on a page that opened.

**Kaminska and Roberts-Sklar, Bank of England Staff Working Paper 576, December 2015.** The PDF was not opened. No figure from it is used. From the title and the search extract only: it puts equity variance-risk premia (UK, US, euro area) into a UK gilt term-structure model. That is not a Treasury-futures option event premium, and it is not a post-2011 decay test. It is recorded so the name in the brief is not silently dropped.

A Federal Reserve note on daily S&P 500 options (IFDP 1376, June 2023) appeared in search as an equity result. The PDF was not opened. It is not used as a Treasury-option fact.

## 4. How desks size and hedge a short-volatility book

A published vega limit, stop rule, or out-of-the-money wing hedge for a short `OZN` or `OZF` book was **not found**. A statement that the standard hedge is the daily futures settlement at 2 p.m. Chicago was **not found**.

What did render:

**Hull and White, Fields Institute draft, “Optimal Delta Hedging for Equity Options,” this version 18 October 2015, page 3.** The quote is on the page:

> Option traders usually adjust delta, making it close to zero, at least once a day by trading the underlying asset.

The draft uses ten years of options on stock indices and individual stocks. It is an equity paper. A sentence in search extracts of the 2017 Journal of Banking and Finance version, that dealers usually set delta limits, was **not** on the pages read (1–4 of the Fields draft). It is not used. Nothing on those pages says the hedge is struck at a Treasury futures settlement.

**Natixis, the same Risk.net award page, 24 November 2026.** This is the only opened description of how a rates-volatility desk was actually run through a named stress. It is OTC caps and swaptions, not listed Treasury futures options.

- The dangerous inventory was **short payer skew**: caps sold to corporates, hedged with at-the-money swaptions.
- When the Iran war flipped expected cuts into hikes, dealers short that skew took mark-to-market losses and hedging losses together. Natixis’s trader Mathieu Majorel describes the re-hedging as **vanna**: rates and volatility rose together, so the at-the-money hedge had to be redone.
- There were days in March 2026 when “top left” volatility (about the one-year into one-year point) jumped by **several normal volatility points in a single day**. Fast-money accounts sold at-the-money volatility into that jump. Natixis bought it.
- In July 2026 payer skew was “very rich.” The desk’s choice was to be neutral rather than to fade it or to pay it. In September 2026, after unexpected ECB comments, longer-dated swap volatility jumped and the euro book was roughly flat.
- Michael Haize, head of global markets, on the whole franchise rather than on a Treasury-futures book: value-at-risk limits are **up around 50 percent over five years**, and average usage sits at **about 30 percent**. That is the capacity to warehouse flow. It is not an `OZN` vega cap.
- The article does not give a stop-loss, a wing-hedge ratio, or a hedging clock.

**Harley Bassman, ICE interview, May 2024.** A unit conversion and a liquid-asset rule of thumb, not a desk limit:

> If the MOVE’s at 100, if you divide that by 16, you get roughly six… The market expects six basis points a day close to close every day for 21 days.

> We have seen, realized volatility on the MOVE in the low 100s and thus a MOVE at 110 is not a shock… usually, you see implied vol eight to 12% over realized vol for most liquid assets.

He also says MOVE is only one month, does not give skew, and is not a leading indicator of direction. “It’s sizing is more important than entry level” is his general close. No vega number is attached to it. The eight-to-twelve percent gap is “for most liquid assets.” It is not a measured Treasury-futures option gap in a stress window. His “divide by 16” daily rule is a different statement from other writers’ one-month square-root conversions. They are not collapsed into one formula here.

Daily delta hedging at the settlement remains the **research** convention in the VRP-1 design and in the Heston–Todorov exercise already checked. The pages opened for this card do not show that desks do that, or that they do it only once a day, in Treasury futures options.

## 5. At-the-money bid-ask in `OZN` and `OZF`

**Not found**, again, on this pass. The cost card of the same day already recorded the gap. This pass looked for academic work and for CME liquidity reports.

Pages that rendered and do not contain a width:

- Wright’s NBER PDF uses CME settlements and average daily volume. It does not print a bid or an ask. He notes that 2-year weekly settlements were often the minimum tick. A minimum tick is the price grid (`OZN` is 1/64 of a point, $15.625, in the cost card). It is not a bid-ask.
- The Bakshi, Crosby and Gao slides use CME settlement premiums. They do not print a spread.
- CME marketing pages already opened for the cost card say “tight bid/ask spreads” and give no tick count.
- Searches aimed at CME DataMine option quotes, and at CME liquidity reports for Treasury options, did not return a paper or a report with an at-the-money `OZN` or `OZF` width. No such page was opened, because none was found. OTC rates-option spreads were not substituted.

X, Latest, 7 December 2026. Two searches, one on `OZN` or 10-year option quotes and one on short-volatility Treasury losses, returned posts about unrelated markets (equity index gamma, crypto, a market newsletter). None was a measured `OZN` or `OZF` at-the-money width, and none was a named short-volatility loss in Treasury futures options. Those posts were not opened further. The social lane was searched. It did not supply this fact.

## Three facts for VRP-1 kill criteria

1. **No public profit and loss of this book exists through the stresses.** No opened page gives a delta-hedged at-the-money Treasury-futures short-volatility Sharpe, worst month, or drawdown, net of the bid-ask, through 2013, March 2020, 2022, March 2023 and April 2025. The objects that do exist stop earlier (Choi, May 2012; Heston and Todorov, 2020, gross, no March 2020 Treasury subperiod), are unhedged settlement-to-expiry option returns without a Sharpe (Bakshi slides, 30 December 2019), or are a covered call on TLT. TLTW’s return before taxes is **−1.16 percent since inception** (18 August 2022 through 31 December 2025) and its worst quarter is **−10.84 percent** (quarter ended 30 September 2023). That worst quarter is not an `OZN` straddle drawdown.

2. **The stresses are real as a volatility level, and the dollar losses that were named are other books.** MOVE **breached 160** in October 2022 (Wealth Management, 8 November 2022). It printed **198.7 on 15 March 2023** (prior check). Bassman, March 2023, said the components were realizing about **175** while MOVE was **160 to 180** and still above 150. In April 2025 MOVE went from **101 to nearly 140** in the first week and ended at **112** (Income Research + Management). In March 2023 IFR reported that Goldman’s interest-rate options desk lost **hundreds of millions of dollars**, not a filed number and not an `OZN` book. In March 2026 Risk.net reported **heavy losses** at large dealers who were short US payer skew into the Iran war, and the paywalled Goldman follow-up says corporate-hedge losses are thought to have played a part in FICC **missing first-quarter expectations by nearly $1 billion**. A kill rule that needs this book’s own historical worst month cannot be filled from those pages. A May–June 2013 MOVE peak, and a 15 October 2014 MOVE print, were not found. The 15 October 2014 cash fact that did render is a **37 basis-point** trading range in the 10-year note.

3. **The measured variance premium is one day, the cost is still unknown, and the hedge clock is not a Treasury convention.** Wright’s 10-year FOMC premium is about half of an extra **0.065 to 0.066** percentage points of non-annualised price variance (premium cell **0.031**), on a sample of **June 2017 to August 2020** only. He does not show that it decayed, and he does not measure CPI. The at-the-money `OZN` and `OZF` bid-ask is still **not found**, so a one-tick or two-tick cost has no public anchor. “At least once a day” is Hull and White on equity option traders (Fields draft, 18 October 2015). A 2 p.m. Chicago settlement hedge, a vega limit, and a wing hedge for a listed Treasury book were not found. The only opened desk practice, Natixis in 2026, is an OTC cap and swaption book whose loss mode was short payer skew plus vanna, not a daily-hedged at-the-money straddle.

## Gaps

- X was searched on 7 December 2026 and did not return a measured `OZN` width or a named short-volatility Treasury-futures loss.
- Pages that failed or stopped: treasuryandrisk.com (15 October 2014 body), the Reuters 4 April 2025 stress graphic, the ICE developer MOVE catalog (title stub only), OTC Markets (403), SSRN (challenge page), ScienceDirect (not opened), the Bank of England PDF for Kaminska and Roberts-Sklar (not opened), the joint staff report on 15 October 2014 (not opened), and the 15 June 2026 Goldman Risk.net piece after its first sentences.
- Yahoo MOVE and ICE MOVE disagree, and Kagels says so. Episode peaks in section 1 keep the source on the number.
- 2026 MOVE closes that appeared only on search boards were not opened and are not used.
