# Eurodollar and SOFR options: contract facts, 2010-2026

Read on 2026-12-07. No account was created, no terms gate was accepted, and nothing was downloaded behind a click-through. Every figure below is from a page or a PDF that rendered. A search snippet that was not on a rendered page is not used. Where a PDF's text extract split a table so that a code no longer sat on the same line as its header, the card says so.

Scope: CME options on Three-Month Eurodollar futures (through the 2023 conversion), options on Three-Month SOFR futures, the mid-curve and weekly cycles those rule chapters describe, and options on One-Month SOFR futures. This is a fact card for a later settlement chain and a delta-hedged short-volatility test. It is not a backtest.

One basis point of a Three-Month Eurodollar or Three-Month SOFR option is 0.01 IMM index points and is worth $25 per contract. That is Rule 452A01.C as restated in Special Executive Report 8720 (9 February 2021) and Rule 460A01.C in the Chapter 460A PDF read on this date. One basis point of a One-Month SOFR option is worth $41.67. That is Rule 461A01.C.

The URLs for every page below are in `sources.md`. The rule chapters opened are [Chapter 460A](https://www.cmegroup.com/rulebook/CME/V/450/460A/460A.pdf) and [Chapter 461A](https://www.cmegroup.com/rulebook/CME/V/450/461A.pdf). Eurodollar option text is from [SER 8720](https://www.cmegroup.com/notices/ser/2021/02/SER-8720.pdf), because the live Chapter 452A PDF was not opened.

## 1. Identity, underlying, expiry, exercise

### 1.1 Eurodollar quarterly and serial options

Chapter 452A, as printed in SER 8720 (effective date of that fallback amendment: Monday 29 March 2021). The live Chapter 452A PDF was not opened. CME's 2024 Form 10-K says Eurodollar contract trading was no longer offered as of June 2023, so a current rulebook chapter is not expected.

Codes, from the strike-increment notice whose header reads "CME GLOBEX/TRADING" and "FLOOR/CLEARING CODE", effective Sunday 13 September 2020 for trade date Monday 14 September 2020:

| Contract | Globex / floor / clearing, as that notice prints them |
|---|---|
| Options on Three-Month Eurodollar futures | GE / ED / ED |
| Options on Three-Month SOFR futures | SR3 / SR3 / SR3 |

SER 8720's own code line for the option is "GE/ED/Put: PE; Call: CE". That third field is a put and a call code, not a third venue. The same SER's futures line is "GE/ED", Chapter 452.

Underlying, Rule 452A01.D in that SER:

- A quarterly standard option (March, June, September, December) exercises into the futures of the same named month. The March option's underlying is the March futures.
- A serial option (the other eight months) exercises into the next March-cycle futures. January or February options underlie the March futures.
- That quarterly futures itself stops trading at 11:00 a.m. London time on the second London bank business day before the third Wednesday of the named month (Rule 45202.G in the same SER). Final settlement of the futures is 100 minus three-month USD ICE LIBOR for that same London business day, rounded to 0.0001 percentage points, ties rounded up (Rule 45203.A).

Expiry of the option, Rule 452A01.J:

- Quarterly standard options stop at the same date and time as that underlying futures.
- Serial options, and quarterly and serial mid-curve options, stop at the close of trading on the Friday before the third Wednesday of the option month. If that Friday is an Exchange holiday, the previous business day. If the underlying futures market does not open that day, expiry moves to the next day it does open.
- Weekly mid-curve options stop at the close on a Friday that is not already a quarterly or serial mid-curve expiry, with the same holiday and closed-market shifts.

The 2022 SOFR options quick guide gives a worked March 2022 pair. The Eurodollar quarterly option, printed as EDH2, expires Monday 14 March 2022 into the March 2022 futures, which the guide also expires on Monday 14 March 2022. The SOFR quarterly option, SR3H2, expires Friday 11 March 2022 into the March 2022 SOFR futures, which the guide expires on Tuesday 14 June 2022. The guide says both represent the March-June term. The guide's own footer says its specifications are superseded by the rules. The rule, not the guide's "Monday", is the expiry clock: the second London bank business day before the third Wednesday, at 11:00 a.m. London. CME's "Trading SOFR Options" article, read the same day, glosses that clock as generally 5:00 a.m. Central and generally a Monday. The article does not discuss the weeks when London and Chicago change clocks on different dates. That gap was not filled from a rendered page.

Exercise, Rule 452A02.A in SER 8720. American. The clearing member must present an exercise notice by 5:30 p.m. Chicago on the day of exercise. An option that is still open at the end of trading is exercised automatically unless contrary instructions reach the Clearing House by 5:30 p.m. Chicago on the last trading day. It is in the money if the underlying futures settlement at termination of trading lies above the strike for a call, or below the strike for a put. An option whose underlying settlement equals the strike is not in the money under that wording. Assignment is random to clearing members with short positions in the series. The resulting futures position is opened at the strike and marked to market under Rule 814 on the day the Clearing House accepts the notice. The notice says corrections to exercises may be accepted after 5:30 p.m. The conditions of that correction window were on a following line that this extract did not keep attached, so they are not restated here.

Because a quarterly Eurodollar option stops at 11:00 a.m. London, the 5:30 p.m. Chicago contrary-instruction deadline falls later the same Chicago calendar day. That sequence is the rule text. A page that states a different contrary-instruction clock for the 11:00 a.m. London expiry was not found.

### 1.2 Eurodollar mid-curve options, one year through five years

Rule 452A01.D.3 through D.7 in SER 8720. For a quarterly mid-curve, the underlying futures expires 12, 24, 36, 48, or 60 calendar months after the option's expiry month, for the one-year through five-year cycles. For a serial or a weekly mid-curve, count those same months forward from the next March-cycle month nearest the option expiry. The one-year serial example in the rule: January or February options underlie the March futures one year later.

The 2022 quick guide's worked row matches that shape. The March 2022 one-year Eurodollar mid-curve, printed as E0H2, expires Friday 11 March 2022 into the March 2023 futures, which the guide expires Monday 13 March 2023, term March-June 2023.

Symbols the 2022 guide prints in the Eurodollar column, beside the SOFR symbols. The column header is "ED OPTIONS". It does not say Globex versus clearing on that small table:

| Cycle | Eurodollar codes on the guide | SOFR codes on the guide |
|---|---|---|
| Standard, and the guide's "standard/weeklies" label on the SOFR side | ED | SR3 |
| 1-year, and weeklies | E0 / E01-5 | S0 / S01-5 |
| 2-year, and weeklies | E2 / EE1-5 | S2 / S21-5 |
| 3-year, and weeklies | E3 / EF1-5 | S3 / S31-5 |
| 4-year | E4 | S4 |
| 5-year | E5 | S5 |

A later vendor table in the same guide is labeled "CME GLOBEX / OPEN OUTCRY" and lists SR3, S0, S2, S3, S4, S5. It does not repeat the Eurodollar mid-curve roots. The guide is copyright 2022 and says the rules supersede it.

New-product summary NP 10-42, dated 13 December 2010, lists a 3-year Eurodollar mid-curve option for trade date 20 December 2010. The notice prints both E3 and GE3, and it uses the phrases "Globex symbol" and "Floor and Clearing symbol". In the text extract those phrases and the two codes are not on one line, so this card does not lock which code is which from that extract alone. What is on the notice in plain words: American exercise, minimum price one-half of one basis point (0.005 = $12.50), expiry on the Friday before the third Wednesday, one Eurodollar futures as the trading unit, and the description that the option expires into a futures three years out the curve. A cabinet price of 0.0025 appears in the price-convention block. The extract's strike sentence is broken. It does show 0.125 over 150 basis points and 0.25 over 550 basis points around the previous futures settlement.

An English page that, in one dated table, labels Globex roots GE0, GE2, GE4, and GE5 for 2010-2023 was not found. The instrument files described in the brief use those roots. They are not contradicted by NP 10-42's GE3, and they are not confirmed by the 2022 guide, which prints E0, E2, E3, E4, E5.

The February 2021 rule text also defines weekly four-year and five-year mid-curves. The 2022 guide's symbol list shows weeklies only for one, two, and three years. A listing notice that those four-year and five-year weeklies actually traded was not found.

### 1.3 Shorter Eurodollar mid-curves

Rule 452A01.D.8 through D.10, same SER. Three-month, six-month, and nine-month mid-curves exercise into the futures 3, 6, or 9 calendar months after the option month (quarterly) or after the next March-cycle month (serial). The rule's serial three-month example: January or February options underlie the June futures. Clearing advisory 18-197 was indexed as the June 2018 listing of TE2, TE3, and TE4. That PDF was not re-read, so those three codes are not used as a fact here. The rule's existence in SER 8720 is the fact.

### 1.4 Three-Month SOFR quarterly, serial, mid-curve, weekly, and monthly options

Chapter 460A, PDF read 2026-12-07. One option is on one Three-Month SOFR futures (Chapter 460). Times in the chapter are Chicago time.

Underlying, Rule 460A01.D. The futures month name is the month in which the futures reference quarter begins, not the month of final settlement. CME's 2022 "Trading SOFR Options" article states that contrast directly: a September Eurodollar option exercised into the September futures that settled the same day, while the September SOFR option exercises into the September futures whose reference quarter runs from the third Wednesday of September to the third Wednesday of December.

- Quarterly standard option: the underlying futures is the one whose reference quarter begins on the third Wednesday of the option's expiry month.
- Serial standard option: the underlying futures is the one whose reference quarter begins on the third Wednesday of the next March-cycle month.
- Quarterly mid-curve: the reference quarter begins 12, 24, 36, 48, or 60 calendar months after the option expiry month, for one-year through five-year.
- Serial and weekly mid-curves: the same counts, measured from the next March-cycle month nearest expiry.
- Monthly options: three nearby and three deferred quarterly underlyings. The nearby reference quarters begin on the third Wednesday of the third, sixth, and ninth calendar months after a defined quarterly anchor. The deferred set uses the fifteenth, eighteenth, and twenty-first calendar months. The rule's March example is specific and should be read from 460A01.D.4 rather than compressed further here.

The 2026 article "SOFR Options: The New Criteria to Hedge Interest Rate Risk" gives the plain-language matches: a December 2026 standard option underlies the December 2026 futures; an October or November 2026 serial underlies December 2026; a December 2026 one-year mid-curve underlies December 2027. Those sentences agree with the rule only if "December futures" means the contract whose reference quarter starts in December. The same article's single sentence on a nearby monthly option expiring in April, "exercisable into the December futures", does not list the three underlyings the rule requires. The rule controls.

Expiry, Rule 460A01.J. Quarterly standard, serial standard, quarterly mid-curve, serial mid-curve, and monthly options stop at the close of trading on the Friday before the third Wednesday. Weekly mid-curves stop at the close on a Friday that is not already a quarterly or serial mid-curve expiry. Holiday and closed-market shifts match the Eurodollar mid-curve wording. The 2026 article says that close is typically the Globex close, and it prints Globex hours of 5:00 p.m. to 4:00 p.m. Central, Sunday through Friday. The rule itself says "close of trading", not "4:00 p.m."

Exercise, Rule 460A02.A. American. Notice by 5:30 p.m. on the day of exercise. Automatic exercise at expiry unless contrary instructions arrive by 5:30 p.m. on the last trading day. In the money means the underlying futures settlement lies strictly above the strike for a call, or strictly below it for a put. Assignment language matches the Eurodollar rule: random, futures opened at the strike, marked under Rule 814.

Product list on the 2026 article, which also matches the codes in Special Executive Report 9826 (28 September 2026, effective Monday 19 October 2026, pending CFTC review) for the rows that report printed:

| Cycle | Codes the 2026 article prints as Globex and open outcry |
|---|---|
| Standard quarterly and serial | SR3 |
| Mid-curves, 1-year through 5-year | S0, S2, S3, S4, S5 |
| Weeklies, 1-year, 2-year, 3-year | S01-S05, S21-S25, S31-S35 |
| Monthly, nearby | 1YH, 1YM, 1YU, 1YZ |
| Monthly, deferred | 2YH, 2YM, 2YU, 2YZ |

Listing counts on that article: 16 quarterlies and four serials for standard options; five quarterlies and four serials for each of the five mid-curves; two weekly expirations for the one-year, two-year, and three-year mid-curves; monthly options on three nearby and three deferred underlyings in each of the nearest eight March quarterly months. The 2022 "Trading SOFR Options" article also listed three-month, six-month, and nine-month SOFR mid-curves, commodity codes TS2, TS3, and TS4. The 2026 article's product list does not name them. Whether they were still listed in 2026 was not found.

Launch. The 2022 article says options on Three-Month SOFR futures were launched on 6 January 2020, on open outcry, Globex, and as blocks via ClearPort. One-Month SOFR options are a different contract, below.

Block minimums printed on the 2026 article, Central time, business days: 1,250 in Asian hours (4:00 p.m. to midnight, and all weekend times), 2,500 in European hours (midnight to 7:00 a.m.), 5,000 in regular hours (7:00 a.m. to 4:00 p.m.). The 2022 quick guide prints a lower set, 2,500 / 1,250 / 625, and says those were lower than Eurodollar. The two CME documents disagree. The later article is the 2026 one. A rulebook block table was not opened, so the 2026 article is a CME page, not a certified rule.

SER 9826 moves strike-listing detail out of Rule 460A01.E into a Strike Price Listing and Exercise Procedures Table, effective 19 October 2026, pending CFTC review. The table's own strike cells did not render from that report. Until that table is read, the strike grid to use is the one printed in the 2026 article: 0.0625 over the first 150 basis points and 0.25 over 550 basis points for the first eight standard expiries (four serial and four quarterly); 0.125 over 150 basis points and 0.25 over 550 for the back twelve quarterlies. One-year and two-year mid-curves use 0.0625 on the first six expiries. Other mid-curve expiries use 0.125. Weeklies use 0.0625 over 150 basis points. The 14 September 2020 notice is the earlier grid: 0.0625 was added, inside 150 basis points, only for four serials and two nearest quarterlies, and mid-curves were unchanged that day.

### 1.5 One-Month SOFR options

Chapter 461A, PDF read the same day. One option is on one One-Month SOFR futures (Chapter 461). CME's article "Exploring options on One-Month SOFR futures" says the options were launched on 4 May 2020, on open outcry, Globex, and as blocks.

Codes in that article: Globex SR1, ClearPort SR1, open outcry S1O, clearing SR1.

The article's listing, as of that paper: the first four serial months. Strikes of 0.0625 for the first ten strikes above and below the at-the-money strike, then 0.125 for the next five strikes further out. The at-the-money strike is the listed strike closest to the previous futures settlement. Rule 461A01.E now points at the same Strike Price Listing and Exercise Procedures Table as the Three-Month options. That table's cells were not read. The May 2020 article is the listing grid that rendered.

Expiry. Rule 461A01.J: standard options terminate on the same date and at the same time as the corresponding futures. The article says the last trading day is the last business day of the contract month, and that trading stops at the close, typically 4:00 p.m. On the last day, Rule 461A01.D says the expiring option ceases at the same time as the futures close that day. The futures chapter's termination clock was not read past that sentence.

Exercise, Rule 461A02.A. Same 5:30 p.m. notice, same automatic exercise absent contrary instructions by 5:30 p.m. on the last trading day. The in-the-money test is "above" and "below", not the word "strictly" used in Rule 460A02.A. Equality is still not in the money.

There is no mid-curve cycle in Chapter 461A.

### 1.6 What was not found on weekly standard options

No rendered page listed a weekly option on the front Three-Month SOFR futures themselves, as distinct from the weekly mid-curves S01-S05, S21-S25, and S31-S35. No rendered page listed a weekly One-Month SOFR option. Eurodollar weeklies in the 2021 rule and the 2022 guide are mid-curve weeklies.

## 2. Tick size and cabinet, and when it changed

Premiums are in IMM index points. 0.01 = 1 basis point. For the three-month contracts, 0.0025 = $6.25 and 0.005 = $12.50. For One-Month SOFR options, 0.0025 = $10.4175. Cabinet is a trade at a price finer than the ordinary tick, or at a fixed dollar cabinet, and the rules differ by product.

### 2.1 Eurodollar options, as the rule stood on 9 February 2021

Rule 452A01.C in SER 8720. This is the grid a backtest of the 2010s and early 2020s has to implement. An earlier date on which this exact grid replaced a coarser one was not found on a rendered page. Market Regulation Advisory RA0803-2 was indexed as already containing the 0.05 premium test. That advisory's HTML was not re-read, so 2008 is not used as an effective date.

Outrights:

1. Quarterly standard options in the nearest March cycle month. If the option is the nearest monthly expiry, the tick is 0.0025. If it is not, the tick is 0.0025 when the premium is not greater than 0.05, and 0.005 when the premium is greater than 0.05.
2. Quarterly standard options in the second-nearest March cycle month, serial options, and three-month mid-curve options. Tick 0.0025 when the premium is not greater than 0.05, and 0.005 when it is greater.
3. All other quarterly standard options, and all other mid-curve options. Tick 0.005. A trade may still occur at 0.0025, whether or not both sides are closing a position. That 0.0025 print is the cabinet for this group.

Spreads and combinations tick at 0.005, except:

- 0.0025 if the spread contains only nearest-March-cycle options and every leg is the nearest monthly expiry.
- 0.0025 if the net premium is between -0.05 and 0.05 inclusive and every leg is in groups 1 or 2 above.

A spread that contains any group-3 option ticks at 0.005. For Rule 813 settlement prices, every option's minimum fluctuation is 0.0025. A volatility quote steps by 0.05 percent.

NP 10-42's 2010 three-year mid-curve was listed at a half-point tick, 0.005 = $12.50, which is the same half tick group 3 still had in 2021, with 0.0025 in the cabinet block of that notice.

The 14 September 2020 strike notice did not change the tick. It changed which expiries received 0.0625 strikes.

### 2.2 Three-Month SOFR options

At launch, the design copied the Eurodollar tick. The 2022 "Trading SOFR Options" article prints that copy in full. Nearest March-cycle quarterly: 0.0025 if it is the nearest monthly expiry, otherwise 0.0025 at a premium not greater than 0.05 and 0.005 above 0.05. Second-nearest quarterly, serials, and all three-month mid-curves: 0.0025 at or under 0.05, and 0.005 above. All other quarterlies and all other mid-curves: 0.005, cabinet 0.0025. The 2022 quick guide says the tick rules were the same as Eurodollar options.

SER 9596, 21 August 2025, amends Rule 460A01.C effective Sunday 21 September 2025 for trade date Monday 22 September 2025. The text extract of the table is damaged. The sentences that survived:

- Before the change, the nearest quarterly, the second-nearest quarterly, the serials, and the monthly options used 0.0025 only when the premium was at or under 0.05, and 0.005 above 0.05, with a cabinet of 0.0025 on the deferred quarterlies.
- After the change, the four nearest quarterlies are 0.0025 with no premium test. Serials and monthly options are 0.0025 with no premium test. All other quarterlies stay at 0.005 with a cabinet of 0.0025.
- The notice says the options with less than one year to expiry are the ones affected, and it excludes mid-curve options under Rules 460A01.D.3 through D.7. Mid-curves were not moved onto the unconditional quarter tick.

Chapter 460A as read on 2026-12-07 is the rule after that amendment, and it is slightly cleaner than the damaged SER table:

1. Four nearest quarterly standard options, all serial standard options, and monthly options: 0.0025 ($6.25), with no premium test.
2. Every other quarterly standard option, and every mid-curve: 0.005 ($12.50). A trade may occur at 0.0025 ($6.25) whether or not both parties are liquidating. That is the cabinet.
3. Spreads tick at 0.005, except a spread made only of group-1 options, which may tick at 0.0025. A spread that includes any group-2 option ticks at 0.005.
4. Settlement prices under Rule 813: 0.0025 for every option.
5. A volatility quote steps by 0.05 percent.

The 2026 article's exhibit matches groups 1 and 2 and the cabinet. Its prose says spreads in the four nearest months, the serials, and the monthlies may be quoted at 0.0025. The rule is narrower: the spread must be composed only of those options.

A research price should not use one tick for every strike and every year. From the January 2020 launch through 19 September 2025, a premium above 0.05 on the front non-nearest expiries was a half-tick market. From 22 September 2025, those front expiries are quarter-tick at any premium. Deferred quarterlies and all mid-curves stayed half-tick, with a 0.0025 cabinet, on both sides of that date.

### 2.3 One-Month SOFR options

Rule 461A01.C. The tick is 0.0025 index points, $10.4175, with no premium threshold in the rule that rendered. Separately, a position may be opened or closed at any whole-dollar premium from $1 to $10 on open outcry or ClearPort (Cab1 through Cab10), or at $5 on Globex (Cab5). Those dollar cabinets sit below one ordinary tick, since one tick is $10.4175. The May 2020 article states the same 0.0025 = $10.4175 tick and does not mention the dollar cabinet. No rendered page gave a later change to the SR1 option tick.

## 3. The Eurodollar-to-SOFR conversion

Primary document: "LIBOR Fallback Specification, Eurodollar to SOFR Conversion for Futures and Options", CME, "as of 2/1/23", opened in full for the economics. The ISDA spread adjustment in that paper is 0.26161, which the paper calls 26.161 basis points, the difference between the LIBOR rate and the SOFR replacement. Final publication of three-month LIBOR is given as 30 June 2023.

Clearing advisory 23-121, the extract that rendered: after the close of business on Friday 14 April 2023, CME converts named Eurodollar futures and options open interest into SOFR positions at a ratio of 1:1, for trade date Monday 17 April 2023. Results use end-of-day positions from Friday 14 April 2023. Early exercise of every option that is being converted is prohibited on Friday 14 April. Early exercise of the May 2023 and June 2023 Eurodollar options is still allowed. The advisory says this is further to Chapters 452 and 452A and SER 9115. SER 9115 itself was not opened.

Contracts the advisory names for conversion:

| Name | Clearing code | Which months |
|---|---|---|
| Eurodollar futures | ED | September 2023 and beyond |
| Eurodollar options | ED | September 2023 and beyond |
| 1-year through 5-year mid-curve options | E0, E2, E3, E4, E5 | June 2023, described as the last contract listed |

May 2023 and June 2023 futures and options stay listed through their own expiry. The advisory's date lines that rendered: May 2023 futures settle 15 May 2023, May 2023 options settle 12 May 2023, June 2023 futures and June 2023 options settle 19 June 2023. CME's 24 April 2023 press release was indexed with the same exclusion and with the phrase that those two months trade until their natural expiry before the 30 June 2023 cessation. That press release was not re-read, so its other figures are not used. The 2024 Form 10-K sentence is the later confirmation that Eurodollar trading was no longer offered as of June 2023.

There is no single last Eurodollar trading day for the whole complex. Converted months stop being Eurodollar positions for trade date 17 April 2023. May 2023 and June 2023 keep trading until the dates above. June 2023 is the last named Eurodollar expiry in the clearing advisory.

The February 2023 implementation-plan PDF also says that April 2023, May 2023, and June 2023 Eurodollar futures and associated options remain listed until expiration. The 11 April 2023 clearing advisory does not name April 2023. The advisory's table is the operational list: standard Eurodollar futures and options from September 2023, and mid-curve codes E0, E2, E3, E4, and E5 through June 2023, which that table calls the last contract listed. A June 2023 mid-curve is on the conversion list. A June 2023 standard option is not. The slides' other sentence, that only positions whose underlying futures expire after 30 June 2023 are in scope, matches that split for a mid-curve and does not put April 2023 on the advisory's table. The advisory controls.

Futures economics, from the 1 February 2023 specification. Each start-of-day Eurodollar position is offset at the prior day's settlement, which is also the final Eurodollar settlement. The same quantity and side is opened in the corresponding SR3 futures. The onset price is the Eurodollar settlement plus 0.26161, rounded to the SR3 minimum tick of 0.0001. The leftover 0.00001 index points is a cash residual on the onset, equal to 0.00001 times quantity times the 2500 multiplier. The worked example: 50 long at a Eurodollar settlement of 99.45 becomes 50 long SR3 at 99.7116, and the residual is -0.00001 times 50 times 2500 = -1.25. The paper says to multiply by -1 for a sell. A FIXML sample in the same paper maps an ED September 2024 future (symbol GEU4, maturity date 16 September 2024) to an SR3 September 2024 future (symbol SR3U4, maturity date 18 December 2024). Same month code. Different final date. That is the reference-quarter naming in section 1.4, not a one-quarter shift of the position.

Option economics, same paper. The Eurodollar option is offset at its prior settlement. The SR3 strike is the Eurodollar strike plus 0.26161, then moved to the nearest standard SR3 strike. Worked example: the 98.50 call becomes a non-standard 98.76161 call, and the nearest standard strike is 98.75. So the 98.50 Eurodollar call maps to the 98.75 SR3 call. The onset premium is set so that the gain or loss in option value is neutralized. The paper says choosing 98.75 rather than 98.76161 changes the option value, and that difference is in the onset price. CME said it would publish a strike-mapping file. That file was not opened.

The February 2023 implementation-plan PDF was opened in full. Some lines are column-shifted. The sentences that stayed attached say the same two steps and add that in all cases the new SOFR option is 25 basis points higher than the original Eurodollar option. They also write the premium differential as the value gap between the SR3 strike and the strike 26.161 basis points away, versus the strike 25 basis points away. The slides say the differential uses the end-of-day settlement methodology. They do not print a formula a backtest can recompute without that day's settlement volatilities.

What a settlement chain has to do at the seam:

- Do not splice an Eurodollar settlement on 14 April 2023 to an SR3 settlement on 17 April 2023 as if they were the same price. The futures level shifts by 0.26161, of which 0.2616 is in the price after rounding to 0.0001 and 0.00001 is cash. On the worked numbers, one long contract has a cash residual of -0.025 dollars (0.00001 times 2500). Sign follows the paper's buy and sell rule.
- Do not splice option premiums across the seam. The strike moves to the nearest standard strike, which the worked example and the slides both put 0.25 above the old strike, and the premium is adjusted by a CME settlement differential so the position value is flat. Without the mapping file or that day's vols, the cash premium adjustment is not recoverable from the strike shift alone.
- Keep May 2023 and June 2023 Eurodollar futures and options on the Eurodollar contract until their own expiry. Do not convert them on 17 April 2023.
- Do not early-exercise, in the simulator, a converting option on 14 April 2023. The clearing advisory prohibits it. May and June 2023 options are the exception.
- After the June 2023 expiry, the Eurodollar option chain is finished. Later dates are SR3, the mid-curves S0-S5, the weeklies, the monthlies, and SR1.
- The expiry calendar changes even for a month that maps one-for-one. A quarterly Eurodollar option died with its futures at 11:00 a.m. London. A quarterly SR3 option dies the Friday before the third Wednesday, at the Globex close, and its futures still has a reference quarter left. A backtest that assumes "option expiry equals futures expiry" is right for quarterly Eurodollar options and wrong for SR3 options.
- Ratio is 1:1. No contract-split was described.

## 4. Daily settlement

Two different processes rendered. They should not be mixed.

Futures, not options. SER 9062, 4 October 2022, effective Sunday 23 October 2022 for trade date Monday 24 October 2022. It amends the daily settlement procedure documents of Three-Month Eurodollar futures, Three-Month SOFR futures, and Three-Month BSBY futures. The SOFR futures text that rendered: all Three-Month SOFR futures are settled from outright and spread bid and ask activity on Globex between 13:59:00 and 14:00:00 Central time. The Eurodollar futures text uses the same one-minute window. From that trade date, SOFR futures no longer take Eurodollar inter-commodity spread activity into the settlement, and Eurodollar futures begin to take SOFR inter-commodity spread activity. This SER is about futures. It does not say how option premiums are set.

Eurodollar options. SER 7733, 22 August 2016, "Eurodollar Options Settlement Methodology". Staff set out-of-the-money settlements from market activity through the day, on Globex, ClearPort, and the floor. Staff are in the Eurodollar option pit from 13:00 to 14:00 Central time to record orders. Eligible orders are listed: out-of-the-money outrights; at-the-money straddles with no contingent futures; equidistant strangles; out-of-the-money or at-the-money call and put spreads; butterflies, iron butterflies, and 1x2 ratios; condors and Christmas trees; outright option versus futures at the market delta; and intermonth at-the-money straddles and out-of-the-money call or put spreads. Orders outside that list are ignored. A spread with two or more legs in the money is ignored. A spread with a cabinet offer on a leg is ignored. Put-call parity is not to be violated, and cost of carry is not to be adjusted. An order must have been openly bid or offered at least two minutes before the close. The notice says settlements should reflect mid-market prices to the greatest extent possible. In-the-money options are settled automatically from put-call parity with the cost of carry. The formula itself is not printed in SER 7733. The notice points at a Confluence page, "Daily Option Settlement Procedures", and at Rule 813. The short address in SER 7733 returned "Page Not Found" on 2026-12-07. The longer address named in the February 2023 implementation plan, [CME, CBOT, NYMEX, COMEX Daily Option Settlement Procedures](https://www.cmegroup.com/confluence/display/EPICSANDBOX/CME%2C+CBOT%2C+NYMEX%2C+COMEX+Daily+Option+Settlement+Procedures), did render. Rule 813, as quoted inside SER 7733, allows an Exchange official to set a settlement that best reflects value at the close when the ordinary method conflicts with other trades, bids, or offers, or when there is no relevant market activity.

That rendered wiki page has a 2024 copyright line. Its Three-Month SOFR section has no effective date. The general method: staff set out-of-the-money settlements from market activity through the day, on Globex, ClearPort, CME Direct, and the floor. Once the underlying futures are settled, implied-volatility skews and that futures settlement are used to derive the option settlements. In-the-money options are settled by the put-call parity equation with the cost of carry. The cost of carry is rounded to the nearest minimum increment of the underlying futures. For every product except E-mini S&P 500 options, the interest rate is the SOFR-curve rate that matches the option's expiration. The page names the parity equation. The algebraic formula did not appear in the text.

Under the heading "3-Month SOFR Options Settlement Guidelines", the eligible-order list matches SER 7733: out-of-the-money outrights; at-the-money straddles with no contingent futures; equidistant strangles; out-of-the-money or at-the-money call and put spreads; butterflies, iron butterflies, and 1x2 ratios; condors and Christmas trees; outright option versus futures at the market delta; and intermonth at-the-money straddles and out-of-the-money call or put spreads. Orders outside the list are ignored. A spread with two or more legs in the money is ignored. A spread with a cabinet offer on a leg is ignored. Put-call parity is not to be violated, and cost of carry is not to be adjusted. An order must have been openly bid or offered at least two minutes before the close. Settlements should reflect mid-market prices whenever possible. In-the-money options stay on the automatic parity method. One-Month SOFR options are not named in that list. The general paragraphs are written for CME, CBOT, NYMEX, and COMEX options. They are the closest rendered procedure for an SR1 option, not a named SR1 rule. Chapter 461A is silent on the fitting method.

[About Settlements](https://www.cmegroup.com/trading/about-settlements.html), read the same day, is a file note for all products, not a STIR rule. Daily option settlements are posted at midnight Central time. The settle column is the price calculated at the end of the trading day. For an instrument with no open interest and no volume, the page says the settlement is for web users only, is not on Market Data Platform, and "are not based on market activity".

So an Eurodollar or Three-Month SOFR option settlement is not, in general, a traded price. Out-of-the-money strikes are fit to eligible orders, and the wiki also derives prices from the skew and the futures settlement. In-the-money strikes are parity values. Rule 460A01.C says that for Rule 813 settlement prices the tick of every Three-Month SOFR option is 0.0025. That is the settlement grid, not a statement that the price is a trade. The implementation plan points at this same end-of-day method for the option premium differential. A strike with no open interest and no volume can still show a web settlement that About Settlements says is not based on market activity. A backtest that treats every settlement as a tradable price will overstate what these pages say.

Final settlement of an expiring option is not a separate cash index. Exercise delivers a futures position at the strike. The futures then has its own daily and final settlement.

## 5. Fees

Exchange fees are from the CME fee workbook "CME Interest Rate Product Fee Schedules as of November 23, 2026", the Interest Rate sheet. Fees are per side, per contract. The sheet has one "Interest Rate Options" column. It does not print a separate rate for SR3, S0, S2, SR1, or a dead Eurodollar option. The 2022 quick guide says SOFR option fees were the same as Eurodollar option fees, and that block fees equaled Globex fees. The November 2026 sheet does not equalize block and Globex for non-members. A year-by-year fee file from 2010 through 2025 was not opened. The rates below are the 23 November 2026 schedule only.

Non-members, the row that includes CTA and hedge-fund incentive-program participants and CBOE members:

| Venue | Interest-rate futures | Interest-rate options |
|---|---|---|
| Open outcry | $0.70 | $0.75 |
| Globex | $1.25 | $0.89 |
| Globex bundles | $0.80 | not applicable |
| EFP, EFR, or block | $1.35 | $0.99 |
| Delivery, exercise, assignment, or futures from exercise | $0.75 | $0.69 |

The same sheet's notes, on the "Other Fees & Discounts" tab of that workbook:

- CME does not assess an NFA fee. NFA is separate.
- Exercises, assignments, and futures created by exercise are charged at customer rates. Member rates apply only if the transactions are allocated to the member account in the fee system.
- No fee is charged for an expired option, or for a fungible offset.
- Give-up surcharge is $0.05 per the executing firm, except when both sides have the same guaranteeing firm. A waiver line says the give-up surcharge is waived for all CME interest-rate options executed on Globex during extended trading hours only, effective 1 June 2014 through 31 January 2027.
- Facilitation through the Global Command Center is $0.00 for an interest-rate product. The $0.85 facilitation fee on that sheet is for agricultural, equity, alternative-investment, or FX trades.
- Volume discount on interest-rate options, for the row whose eligible participants include customers of member firms (non-members). Open-outcry and Globex volume are combined. Futures and options are counted separately. Thresholds are monthly average daily volume in sides. Zero to 22,500: no discount. 22,501 to 45,000: $0.02. 45,001 to 90,000: $0.04. Above 90,000: $0.06. A book that does not trade tens of thousands of option sides a day is in the zero-discount band of this row.

Interactive Brokers' CME Globex fee-recovery page, read the same day, labels a non-member column. "Interest Rate (Options)", symbols ESTR and SOFR3, is $0.89. That matches the workbook's non-member Globex options cell. The page says its charges are meant to cover execution costs including exchange fees, generally reflect the exchange schedule, and in some cases may be higher or lower. It does not print S0, S2, S3, S4, S5, the weeklies, or SR1 on the options line. Those symbols appear, wrongly if read as futures roots, inside the futures list on the same page (S0, S2, S5). This card does not treat that futures list as an option fee. IBKR's regulatory recovery for non-members and IIP, all products, is $0.01. IBKR's give-up surcharge line is $0.05, which matches the workbook, with the ETH interest-rate-option waiver above.

NFA assessment, the NFA FAQ read the same day. As of 1 July 2026, the assessment on exchange-traded options is $0.01 per side, invoiced to customers. From 1 July 2027 it will be $0.02 per side. "Per trade" for an option is a purchase or a sale. It does not include exercise or expiration. If the option is exercised, NFA assesses the underlying futures transaction on a round-turn basis. The FAQ does not print the rate that applied from 2010 through 30 June 2026. That history was not found on the page.

A non-member all-in exchange-plus-NFA cost, on the 23 November 2026 schedule and the post-1 July 2026 NFA rate, with no volume discount:

- Globex option fill: $0.89 exchange + $0.01 NFA = $0.90 per contract per side.
- Block option fill: $0.99 + $0.01 = $1.00 per contract per side.
- Exercise or assignment: $0.69 exchange on the option line. NFA does not assess the exercise as an option trade. NFA then assesses the futures that the exercise creates, on a round-turn, at the futures rate. The futures exchange fee for that new position is the non-member "futures from exercise" cell, $0.75, not the option cell. A worked numerical example that stacks the futures NFA round-turn on top of the $0.69 was not printed on either page.
- Expiration with no exercise: the workbook says no fee for an expired option, and the NFA FAQ excludes expiration from the option assessment.

A broker commission is not an exchange fee. None is added here.

## 6. Liquidity, and the bid-ask

### 6.1 Average daily volume in the CME Form 10-K

Amounts are thousands of contracts per day. The line is "Options" under "Eurodollar futures and options" or under "SOFR futures and options". The 10-K does not split standard options from mid-curves. "Options" in the 10-K means options on futures. The Eurodollar options line therefore includes the mid-curves if CME grouped them there. A footnote that proves the split was not on the page.

From the Form 10-K for the year ended 31 December 2022:

| Line | 2021 | 2022 |
|---|---|---|
| Eurodollar options | 1,059 | 833 |
| SOFR options | 36 | 440 |

From the Form 10-K for the year ended 31 December 2024. The filing says Eurodollar contract trading was no longer offered as of June 2023, so the 2023 Eurodollar options figure is a partial year.

| Line | 2023 | 2024 |
|---|---|---|
| Eurodollar options | 41 | none |
| SOFR options | 1,726 | 1,580 |

In contracts, SOFR options average daily volume was about 36,000 in 2021, 440,000 in 2022, 1,726,000 in 2023, and 1,580,000 in 2024. Eurodollar options were about 1,059,000 in 2021 and 833,000 in 2022, then 41,000 in the partial year 2023.

A 10-K table for 2010 through 2020 was not opened. A 10-K table for full-year 2025 was not opened.

The 2026 CME article says Three-Month SOFR options' average daily volume in 2025 "soar[ed] to 1.14 million contracts", and that open interest in the first quarter of 2026 reached 42 million. The article has no table and does not say whether 1.14 million is standard SR3 only or the whole SOFR option complex. It is lower than the 2024 10-K line of 1.580 million. Both numbers are reported. They are not forced to agree.

### 6.2 One CME overview file, late October 2026

The SOFR market-overview PDF, as it rendered on 2026-12-07, has trade dates through 30 October 2026. Columns that rendered: futures volume, options volume, futures-and-options volume, futures open interest, options open interest, futures-and-options open interest.

| Date or average | Options volume | Options open interest |
|---|---|---|
| 30 October 2026 | 2,092,064 | 36,369,626 |
| Five-day average ending that day | 1,111,819 | 35,643,806 |
| Month-to-date average | 1,064,597 | 35,671,904 |
| Prior-month average | 1,439,286 | 35,139,706 |

The 30 October venue split that rendered: Globex 500,436, floor 1,581,628, block 10,000. Those three sum to the 2,092,064 options total. One Friday with a large floor print is not an annual mix. The most-active-strike block that day includes SR3 calls and S0 calls. A full volume split across S0, S2, S3, S4, S5, the weeklies, and SR1 was not in the rows that rendered.

The article's first-quarter 2026 open interest of 42 million is not the same number as this file's late-October options open interest of about 36 million. The overview is a later date and a defined options column. The article's 42 million is not dated inside the quarter.

### 6.3 At-the-money bid-ask width

Not found, in ticks, for at-the-money Eurodollar options or SOFR options, for any year, any expiry, or any time of day.

Pages that rendered and do not contain that width: Chapter 460A, Chapter 461A, SER 8720, the 2022 and 2026 CME option articles, the 2022 quick guide, the fee workbook, the two 10-Ks, the October 2026 overview, the client-wiki settlement page, and About Settlements. The overview lists trades and sizes. It does not list a bid and an offer.

An X search on 2026-12-07 for SOFR options and Eurodollar options with bid, offer, or spread returned posts about rate views and about option structures, including one post that names a SOFR call spread and a size. None of those posts states a bid-ask width in ticks. They are not used as a width.

A futures marketing line that says SOFR futures are "one tick wide" was not opened, and it would be a futures sentence even if it had been. It is not an option width.

## 7. What a later study should not assume

- One tick for every SOFR option in every year. Before 22 September 2025 the front expiries switched between 0.0025 and 0.005 at a premium of 0.05. After that date the four nearest quarterlies, the serials, and the monthlies are 0.0025 at any premium. Mid-curves and deferred quarterlies stay 0.005, with a 0.0025 cabinet, throughout.
- Eurodollar and SR3 quarterly options share an expiry clock. They do not. See section 1.
- The SR3 futures that an option delivers is the futures that dies the same day. It is the futures whose reference quarter begins in the option's named month, and that futures still has the quarter to run.
- A continuous price across 14-17 April 2023. See section 3. May and June 2023 stay Eurodollar.
- A settlement price is a trade. SER 7733 and the current client wiki use a named list of orders, then a volatility skew and the futures settlement, and fill in-the-money strikes by parity. About Settlements says a price with no open interest and no volume is not based on market activity.
- The non-member Globex fee is the whole cost of a hedge. It is $0.89 plus $0.01 NFA per side on the schedule that was read. Exercise adds the $0.69 option line and then a futures fee, not a second option NFA assessment. A spread crossing is a separate cost and was not measured.

## 8. Open points

- Globex versus clearing for GE0, GE2, GE4, and GE5, year by year, on one English page. NP 10-42 prints E3 and GE3 for the three-year mid-curve in December 2010, with the labels detached in the text extract. The 2022 guide prints E0, E2, E3, E4, E5 without a Globex header.
- The effective date, before 2010, of the Eurodollar 0.05 premium tick. The February 2021 rule has the grid. The date it started was not read.
- The algebraic put-call parity formula. The client wiki names the equation and does not print it. The Three-Month SOFR section of that page has no effective date. One-Month SOFR is not named in the eligible-order list.
- The strike and exercise table adopted by SER 9826 for 19 October 2026. Exhibit 1 of that report did render, and it prints the commodity codes. The strike cells are a separate link that did not render. Rules 460A01.E and 461A01.E now point at the table.
- Whether three-month, six-month, and nine-month SOFR mid-curves (TS2, TS3, TS4 in the 2022 article) were still listed in 2026.
- Whether four-year and five-year Eurodollar weekly mid-curves, which the February 2021 rule text defines, were ever listed. The 2022 guide shows weeklies only through three years.
- NFA assessment from 2010 through 30 June 2026. The FAQ states the rate from 1 July 2026 and the rate from 1 July 2027.
- Exchange fees before the 23 November 2026 workbook. The 2022 guide's "same as Eurodollar" and "block equals Globex" are not the 2026 non-member numbers.
- Annual option ADV and open interest for 2010-2020, and a 10-K line for 2025. The 2025 "1.14 million" sentence has no table.
- Any measured at-the-money bid-ask in ticks.
