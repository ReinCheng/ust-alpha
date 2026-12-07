# CME Treasury futures options: ticks, fees, exercise, margin, size

Read on 2026-12-07. No account was created and no terms page was accepted. Every figure below is from a page or a spreadsheet that rendered. A search snippet that was not on a rendered page is not used as a fact. Where a table’s columns did not stay attached to their headers, the card says so and does not pretend the cell was read under a label.

Scope: standard options on 10-year note futures (Globex `OZN`, clearing code 21, CBOT Rulebook Chapter 19A) and on 5-year note futures (Globex `OZF`, clearing code 25, Chapter 20A), including the weekly cycles those chapters cover. This is a fact card for a later pre-registration. It is not a backtest.

One point of either underlying futures contract is $1,000 per contract. That is Rule 19A01.C and Rule 20A01.C, each pointing at the futures point value.

## 1. Tick size and price rules

### 10-year options (`OZN` and the 10-year weeklies in Chapter 19A)

Rule 19A01.C, as rendered from the rulebook PDF on 2026-12-07:

- The minimum price fluctuation is one sixty-fourth (1/64) of one point, equal to **$15.625 per option contract**.
- A position may instead be initiated or liquidated at any price from **$1.00 to $15.00 per contract, in $1.00 steps**, unless the current cabinet advisory says otherwise. These are cabinet prices. They sit below one standard tick. They are for a deep out-of-the-money option, not for an at-the-money premium.
- If the option is quoted in volatility, the minimum fluctuation is one tenth of one percent per annum (the rule’s examples are 9.9, 10.0, 10.1, 10.2).

There is no premium threshold in Rule 19A01.C that switches the outright tick from 1/64 to a half tick. A half-tick schedule of the equity-index kind (a smaller tick only when the premium is below a stated price) was **not found** for `OZN`.

Cabinet on Globex is not the full $1 to $15 range. CBOT Market Regulation Advisory RA 2101-1, advisory date 30 August 2021, effective on the trade date 1 October 2021, restates the Globex cabinet and says those Globex values are not changed by that notice:

| Product | Codes in the notice | Globex cabinet |
|---|---|---|
| 10-year note options | 21 / `OZN`, weeklies TY1–5 / ZN1–5 | Cab 7, **$7.00** |
| 5-year note options | 25 / `OZF`, weeklies FV1–5 / ZF1–5 | Cab 4, **$4.00** |

The same notice says variable cabinet increments ($1 steps across the range in the product chapter) are supported only for exchange-of-options-for-options under Rule 538 and for block trades under Rule 526 submitted via CME Direct. Globex stays at the single cabinet above.

The English contract-specs HTML (`…/10-year-us-treasury-note/specs/options`) did not render (a style shell only; a direct fetch failed). It is not used. The rulebook and RA 2101-1 are the sources for the tick and the Globex cabinet.

A Globex notice dated **25 November 2026**, “Settlement tick change for U.S. Treasury options”, lists `OZN` and the 10-year Monday-to-Friday weeklies (`VY1–5`, `GY1–5`, `WY1–5`, `HY1–5`, `ZN1–5`) with a current maximum decimal precision of 6, shown as 100.015625, and a future precision of 7, shown as 100.0078125. 100.015625 is 1/64 of a point. 100.0078125 is half of that. The rendered text has no effective date, and it is a settlement-precision notice, not a replacement of Rule 19A01.C. As of this read, the rulebook minimum is still 1/64. Whether trading in half ticks has started is **not verified**.

### 5-year options (`OZF` and the 5-year weeklies in Chapter 20A)

Rule 20A01.C, same read:

- The minimum price fluctuation is **one half of 1/64 of one point, equal to $7.8125 per option contract**.
- Cabinet prices in the chapter run from **$1.00 to $7.00 in $1.00 steps**, unless the cabinet advisory says otherwise.
- Volatility quotes use the same one-tenth of one percent step as the 10-year.

Globex cabinet is Cab 4, **$4.00**, from RA 2101-1, not the full $1 to $7 range. The same EOO and CME Direct block exception applies.

History that was actually on a rendered page:

- CBOT RA0701-1, advisory date **3 December 2007**, effective 29 November 2007, gives this example: the standard minimum tick in Five-Year Treasury Note options is **1/64 of one point ($15.625)**, and a cabinet trade may be from Cab 1 ($1.00) to Cab 15 ($15.00). On the electronic system at that time, cabinet trades could occur only at Cab 1 ($1.00).
- The current chapter is half of 1/64 ($7.8125), and Globex cabinet is $4.00. The effective date of the cut from 1/64 to half of 1/64 was **not found**. No rendered page gave a year-by-year tick table for 2010–2026.

No rendered page showed a further cut, after the current half-tick, that applies only when the 5-year premium is below a threshold.

### What is the same for both, and what the weeklies use

Chapters 19A and 20A each cover quarterly options (March, June, September, December), serial options (the other eight months), and weekly options. A quarterly option exercises into the futures of the same delivery month. A serial option exercises into the next quarterly futures. A weekly exercises into the quarterly futures the exchange names when it lists that weekly, and every weekly expires before the quarterly option on that futures month.

Strike spacing, from Special Executive Report S-7578R, dated 24 February 2016, effective for trade date **7 March 2016**. The exhibit’s header row was damaged in the text extract. The cells that rendered:

- `OZN`: **1/4 of one point** in the column for weeklies and the nearest serial or quarterly, and **1/2 of one point** in the column for all other expirations.
- `OZF`: **1/4 of one point** in the column that rendered for all weekly, serial, and quarterly expirations. A second, different spacing for deferred 5-year expirations was **not** in the cells that rendered.

The current FAQ “New Treasury options for each day of the week”, opened the same day, says weekly strikes are 1/4 of one point for 5-year, 10-year, and Ultra 10-year. The live strike-listing spreadsheet was **not opened**. Rule 19A01.E, as rendered on this read, says transactions and exercise are conducted as set forth in the Strike Price Listing and Exercise Procedures Table. Special Executive Report S-9826, dated 28 September 2026, says that table is adopted effective Monday 19 October 2026, pending CFTC review, for the CBOT Treasury option chapters including 19A and 20A. The table’s own strike and exercise cells did not render from that report. S-7578R remains a 2016 listing notice, not a proof that no later change exists. The commodity codes in S-9826 for Friday 10-year weeklies are TY1–TY5. The FAQ’s Globex roots for those weeklies are ZN1–5. Those are different code fields. The 11 November volume report’s “TY2” is the commodity-code form.

Weekly Globex roots, from that FAQ:

| Tenor | Monday | Tuesday | Wednesday | Thursday | Friday |
|---|---|---|---|---|---|
| 5-year | VF1–5 | GF1–5 | WF1–5 | HF1–5 | ZF1–5 |
| 10-year | VY1–5 | GY1–5 | WY1–5 | HY1–5 | ZN1–5 |

Tuesday and Thursday weeklies are described there with first Tuesday expirations on 17 June 2025 and 24 June 2025. Monday–Thursday weeklies list two expirations at a time, each with about 14 days to expiry at listing. Friday weeklies list three at a time, each with about 28 days at listing. The original launch date of Friday weeklies was **not found** in this pass. S-7578R already discusses weekly options in February 2016, so Friday weeklies are older than the Tuesday and Thursday set.

A Chinese product page that did render (`cmegroup.com/cn-s/…/10-year-us-treasury-note.html`) still describes open outcry hours and a 7:00 p.m. Chicago expiry. RA 2101-1 is explicit that it was issued with the 30 September 2021 closure of the trading floor. That Chinese options block is stale. It is not used for the current tick.

## 2. Bid-ask width

**Not found**, for at-the-money `OZN` or `OZF`, for weekly, one-month, or quarterly expirations, for any time of day, and for 2020, 2022, and 2023.

Pages that rendered and do not contain that width:

- The 11 November 2026 Treasury Market Overview (section 6) has volume and open interest, not quotes.
- The U.S. Treasury product page says futures and options have “tight bid/ask spreads” and does not give a tick count.
- CBOT Chapters 19A and 20A set the minimum tick. A minimum tick is the smallest legal price step. It is not the width of the market.
- Keyword search on X for `OZN` or “treasury options” with “spread”, “bid ask”, or “ticks” did not return a desk post that stated a width in ticks. The hits were unrelated uses of those words.
- Web search for a measured Treasury-futures-option spread returned futures papers and cash-Treasury threads, not an option quote study. No Datamine or academic top-of-book table for these options rendered with a number.

A one-tick market is the narrowest the `OZN` rule allows ($15.625). Whether the at-the-money market is one tick, two ticks, or wider, and whether that changed in 2020–2023, is **not found**. Cabinet prices are not a bid-ask fact for a 5-to-45-day at-the-money option. Those premiums are many ticks, not $1 to $15.

## 3. Fees per contract

### Where the schedule lives

The CME Group clearing-and-trading fees page, opened 2026-12-07, says exchange fees depend on membership, product, volume, and venue. For CBOT it links:

- Fee schedule effective **1 December 2026** (xls and pdf), “pending any relevant CFTC regulatory review periods.”
- https://www.cmegroup.com/company/files/cbot-fee-schedule-2026-12-01.xls
- https://www.cmegroup.com/company/clearing-fees.html

The October 2026 fee-change notice (SER 9799R, 2 September 2026) says member and non-member transaction fees for CBOT Treasury options change on 1 October 2026. The dollar table inside that PDF did not render as text. The 1 December 2026 workbook is the file the fees page calls current, and it is the one read below.

The workbook’s financial sheet is “CBOT Financial Product Fee Schedules as of December 1, 2026”. The header row is stored across several lines, so a dollar amount could not be read under a printed column title. Two parts of the same workbook are readable without that guess, and one row can be matched to a broker table that does name the product.

### Rates that are labeled in the workbook

Non-trades sheet, “CBOT Non-Trades & Other Fee Schedules as of December 1, 2026”:

| Line as printed | Member | Delegate | Non-member |
|---|---:|---:|---:|
| Exercise, assignment, and futures from exercise or assignment | $0.10 | $0.25 | $0.55 |
| Cash settlement / delivery | $0.10 | $0.25 | $0.55 |

The sheet then has higher product-specific rows (fertilizer, Bloomberg commodity index, and others). No Treasury-only exercise row appears. The $0.10 / $0.25 / $0.55 row is the general line.

Other lines on that sheet, not split by membership except as noted:

- Expired options: **$0.10**. The cell is a single number.
- Give-up surcharge: **$0.06**, “all products”, charged to the executing firm for all give-up transactions, except when both sides of the give-up have the same guaranteeing firm.
- Position transfers: $0.10, both sides, capped at $2,500 per clearing firm per transfer.
- Position adjustments: $0.10, minimum $1.00 per adjustment, not charged if incurred the next business day as a result of exercise or assignment, capped at $5,000 per firm per day.
- Facilitation fee for a financial-product trade through the Global Command Center: **$0.00**. The agricultural or equity facilitation fee on the same sheet is $0.85.

Volume-discount block, labeled in words. “On a tiered basis, the Exchange Fee for electronically traded U.S. Treasury Futures and Options (Non-Member Execution Only) will be reduced for trading volumes exceeding designated monthly average daily volume thresholds. Futures and Options are accumulated separately when determining threshold levels.”

The only row that rendered under that heading is Type 2, account owner “Equity Members/Firms”, platform Electronic, trading rights of the individual executing the trade “Non-Member”:

| | Monthly average daily threshold (sides) | Exchange fee rate | Discount |
|---|---|---:|---:|
| Futures | 0–20,000 | $0.24 | none |
| Futures | 20,001–40,000 | $0.21 | $0.03 |
| Futures | 40,001–60,000 | $0.19 | $0.05 |
| Futures | above 60,000 | $0.17 | $0.07 |
| Options | 0–5,000 | $0.23 | none |
| Options | 5,001–10,000 | $0.20 | $0.03 |
| Options | 10,001–15,000 | $0.18 | $0.05 |
| Options | above 15,000 | $0.16 | $0.07 |

“Sides” is the workbook’s word. This row is an equity-member firm with a non-member executing. It is not the Section 5 “Non-Members” row below. A research book that does not trade thousands of option sides a day would sit in the 0–5,000 band if this row is the one that applies to it. Which customer legal status maps to this row, rather than to the $0.85 figure below, was **not found** as a sentence on the sheet.

### Section 5 non-member Globex row, matched rather than labeled

The Section 5 line “Non-Members / Globex” rendered as twelve amounts, in this order:

$0.65, $0.80, $0.87, $0.95, $0.85, $0.30, $0.96, $0.56, $0.70, $0.99, $0.70, $1.00.

Interactive Brokers’ CBOT exchange-fee recovery page, opened the same day, labels a non-member column (its Tier I) and says, subject to its own caveat, that the rates generally reflect non-member rates charged by Globex and in some cases may be higher or lower than the exchange. Its labeled non-member amounts, in the order printed:

| IBKR product group | Non-member |
|---|---:|
| U.S. Treasury futures, ZF (and the same $0.65 on Z3N and ZT) | $0.65 |
| U.S. Treasury futures, ZN, TN | $0.80 |
| U.S. Treasury futures, ZB, TWE | $0.87 |
| U.S. Treasury futures, UB | $0.95 |
| U.S. Treasury options, symbols ZB, ZF, ZN, ZT, UB, TN | **$0.85** |
| Micro Treasury futures, 2YY, 5YY, 10Y, 30Y, MWN, MTN | $0.30 |
| Other financial, ZQ | $0.96 |
| Interest-rate swap futures, N1U, F1U, B1U | $0.56 |

The first eight workbook amounts match that list in order. On that match, the Globex non-member exchange fee for the Treasury options group is **$0.85 per contract**. `OZN` and `OZF` are in the symbol list IBKR prints (ZN and ZF). A second read of the same workbook showed the header wrapped over several lines. The words that rendered are Treasury futures groups (2-year and 3-year with 5-year, 10-year with Ultra 10-year, 20-year with 30-year, Ultra Bond), then Treasury options, micro Treasury futures, Fed Funds futures, and further swap and credit columns. The non-member Globex row is the twelve amounts above, and the fifth is $0.85, which is the Treasury-options place in that wrapped header and the IBKR label. It is still a wrapped header, not one unwrapped cell whose only text was “Treasury Options”. The member rows of the same sheet have a different count of amounts (ten on the individual-member Globex line, twelve on the non-member line), so a member dollar is not taken from “the fifth cell”.

IBKR’s other columns for the same Treasury-options group, same caveat: equity firms $0.14, trading members $0.32, electronic corporate $0.45, IIP $0.54. Give-up surcharge on that page: $0.06, which matches the workbook. Regulatory recovery on that page: $0.01 for non-members and IIP, $0.00 for members in tiers II–IV, described as the NFA assessment. That $0.01 matches the NFA figure below. It is a broker recovery line, not the NFA bylaw.

The same IBKR page does not print a block rate. On the second read, the non-member block line in the financial sheet is a single amount, $1.01, on the row marked Block(1)(2). Notes (1) and (2) on that sheet are Eris swap-option block add-ons, not a Treasury-option schedule. A Treasury-option block fee was **not read** as its own cell.

CME’s October 2026 Rates Recap, data as of 1 October 2026, says: “Effective October 1, the block fee for Treasury options was reduced by $0.40 for all members and non-members,” and points at the clearing-fees page rather than printing the new level. The reduction is a fact on that page. The dollar level after the cut is **not found**. Globex versus block for these options is therefore a known $0.40 cut on 1 October 2026, not a verified pair of rates.

Clearing is not a separate positive line in the 1 December 2026 financial sheet that rendered. IBKR’s worked futures example on its commission page prints “Clearing Fee USD 0.00” inside a one-contract example (the example is an ES future, not an `OZN` option: execution $0.85 + exchange $1.38 + clearing $0.00 + regulatory $0.00 = $2.24). A separate CME clearing fee for Treasury options, on top of the exchange fee, was **not found**.

### NFA assessment

NFA assessment-fee FAQ, opened 2026-12-07:

- As of **1 July 2026**, the assessment on exchange-traded options is **$0.01 per side**. The futures assessment is $0.01 per side.
- From **1 July 2027**, both go to $0.02 per side.
- “Per trade” for an option is a purchase or a sale. It does not include exercise or expiration. If the option is exercised, the assessment is then charged on the underlying futures transaction on a round-turn basis.
- The FCM must invoice the assessment on a line separate from commission.

### FCM commission that is published

Interactive Brokers, “Futures and Futures Options”, United States, USD, opened 2026-12-07. The schedule is for futures and futures options together. `OZN` and `OZF` are not in the micro list on that page (that list includes 2YY, 5YY, 10Y, 30Y, MWN, MTN), so the standard schedule is the one that applies on the page as written.

| Monthly volume (contracts) | Tiered | Fixed |
|---|---:|---:|
| 1,000 or fewer | $0.85 | $0.85 |
| 1,001–10,000 | $0.65 | (fixed stays $0.85) |
| 10,001–20,000 | $0.45 | |
| above 20,000 | $0.25 | |

Exchange fees, regulatory fees, and, on the tiered plan, overnight position fees are extra. The page says the fixed plan’s exchange and regulatory fees are also extra. A commission published by another FCM specifically for Treasury options was **not found** on a page that rendered. This $0.85 is one large retail FCM’s published rate, not an industry average.

### What a non-member all-in fee looks like, as arithmetic on the figures above

Using the matched Globex non-member exchange fee, not the equity-member discount row:

- Exchange $0.85 + NFA $0.01 + IBKR commission $0.85 = **$1.71 per contract per fill**.
- A round turn that is opened and closed, with no exercise, is two fills: **$3.42**, plus the bid-ask in section 7.
- Exercise, if it happens, adds the non-member exercise line of $0.55 on the non-trades sheet, and the NFA then assesses the futures round turn rather than a second option trade. That interaction is the NFA FAQ’s rule. A worked Treasury example of the combined charge was **not found**.

If the executing path is the equity-member / non-member-execution row, the options exchange fee in the discount table is $0.23 instead of $0.85, and the all-in figure falls by $0.62. The suggestion in section 7 uses $0.85 because that is the higher of the two rendered non-member figures and the column match is the one IBKR labels as the customer non-member rate.

## 4. Exercise and assignment

Both chapters use the same structure. Citations are 19A for the 10-year and 20A for the 5-year. The CME article “Interest Rate Options Expirations” and the weekly FAQ, both opened, restate the clocks in plain language. Where the article and the rulebook agree, both are cited. The article’s 2:00 p.m. and 4:00 p.m. clocks are not repeated as numbers inside the rule text that rendered. The rule says “the close of trading in the underlying futures” and “the time at which the exchange determines that day’s futures settlement”.

### Style

Rule 19A01.G and Rule 20A01.G: the buyer of a put or a call may exercise on any business day the option is traded, subject to the exercise rule. That is American exercise. A call exercise gives the buyer a long futures position and the seller a short futures position, at the strike, one futures contract per option. A put exercise gives the buyer a short futures and the seller a long futures. The futures are marked to market, under Rule 814, on the day the clearing house accepts the exercise notice.

The notice deadline in the rule is **5:30 p.m. Chicago**, or another time the exchange designates, on the day of exercise.

Rule 19A05 and the closing rule of Chapter 20A: the premium is paid in full to the clearing house by the buyer’s clearing member when the option is bought, or within a reasonable time after. These are not futures-style options. The short receives the premium up front. A measured frequency of early exercise on at-the-money 10-year or 5-year options was **not found**. What the short seller is exposed to, from the rule rather than from a study, is random assignment into a futures position at the strike while a delta hedge, if any, is still the hedge of the option that just ceased to exist.

### Automatic exercise

In the money and out of the money are defined off the daily settlement of the underlying futures on the last trading day. A call is in the money only if that settlement is strictly above the strike. A put is in the money only if it is strictly below. Equal to the strike is at the money.

Quarterly, serial, and Friday weeklies (Rule 19A02.A.1 and 20A02.A.1):

- An option that has not been liquidated or exercised is exercised by the clearing house if it expires in the money, and abandoned if it expires at the money or out of the money, unless the buyer’s clearing member delivers contrary instructions.
- Contrary instructions are due by 5:30 p.m. Chicago on the last trading day.
- An unexercised option expires at 5:30 p.m. on the last trading day.
- Last trading day for a quarterly or a serial: the Friday that precedes by at least two business days the last business day of the month before the option’s named month. If that construction is not a business day, the rule’s earlier clause applies (the prior business day). Trading on that day stops at the close of trading in the underlying futures.
- The CME article states the classification price is the **2:00 p.m. Chicago** futures settlement, and that these options keep trading on Globex until **4:00 p.m. Chicago**. A later futures price does not change the in-the-money decision. The article’s example: a 10-year futures settlement of 127.08 makes a 127 call in the money, and a later drop to 126.30 does not undo that.

Monday, Tuesday, Wednesday, and Thursday weeklies (Rule 19A02.A.2 and 20A02.A.2, and the FAQ):

- Trading stops at the time of that day’s futures settlement. The article and the FAQ both say **2:00 p.m. Chicago**.
- Contrary instructions are not allowed.
- In the money: automatic exercise. Out of the money: automatic abandonment.
- At the money: a call is exercised, a put is abandoned.
- If the weekday is an exchange holiday, that weekly is not listed. A Friday weekly whose Friday is a holiday expires on the previous business day, and the Thursday weekly for that Thursday is then not listed.

Assignment (19A02.B and 20A02.B) is random among clearing members with open shorts in that option. The article says clearing members are typically told by 10:00 p.m. Chicago, and that a heavy day can move that time. The assigned futures price is the strike.

A study that is short a Friday or a monthly at-the-money option can still be assigned if the buyer files a contrary instruction on an option the clearing house would have abandoned, or if the futures settlement is even one tick through the strike. A Monday–Thursday weekly that settles exactly at the strike assigns the calls and abandons the puts, with no contrary instruction available.

## 5. Margin

A published SPAN or SPAN 2 initial margin for a short one-month at-the-money `OZN` straddle was **not found**. The 10-year margins HTML did not render. No clearing advisory that rendered in this pass gave a short-option minimum percentage, or a dollar scan range, for product 21 or product 25.

What did render:

- CME Clearing performance-bond advisory 26-326, in the file dated Thursday 1 October 2026, with rates effective after the close of business on Friday 2 October 2026, defines the short-option minimum in those words: a charge only for portfolios concentrated in short options that do not generate a minimum when margins are calculated with the normal 16 SPAN scenarios, equal to a percentage of the outright margin on one underlying futures contract. The short-option-minimum rows that rendered in that file are weather and wind-power futures. No Treasury-note option percentage rendered. Lines in the same file that name “10-YEAR T-NOTE (21)” are inter-commodity spread credits versus FX futures. They are not an option margin and are not used here.
- The U.S. Treasury product page says automatic margin offsets between interest-rate futures and options go up to **90%**, and that the savings figures on that page are as of year-end 2023 and subject to change. That is not a straddle margin.
- The same page says CME–FICC cross-margining has potential savings on cash-versus-futures basis trades of up to 80%. That is a basis-trade claim, not an option-straddle claim.

An option seller posts performance bond on the short option and has already been paid the premium in full (section 4). Turning that into a dollar initial margin for one straddle needs the current SPAN array. It was **not found** on a public page that rendered without a login.

## 6. Volume and open interest

### Annual average

CME Group press release, 5 January 2026, via PR Newswire:

- Record 2025 average daily volume in **10-Year U.S. Treasury Note options: 971,000 contracts**.
- The release does not say whether that 971,000 includes weeklies, serials, and quarterlies together or only `OZN`. It does not give a 5-year options ADV.
- Record 2025 U.S. Treasury futures and options ADV: 8.3 million contracts. That line mixes futures and options.
- Record fourth-quarter 2025 U.S. Treasury options ADV: 1.4 million contracts. Record December 2025 U.S. Treasury options ADV: 1.3 million contracts. Both lines are all Treasury options, not the 10-year alone.

The Treasury product page, opened the same day, still says: “With 1.1 million contracts traded daily in 2023, and 72 expirations listed at a time.” That sentence is all Treasury options, and it is a 2023 figure left on the page.

CME’s October 2026 Rates Recap, data as of 1 October 2026, says September 2026 Treasury options average daily volume was 1.8 million contracts, a record for September and the fifth-highest monthly average on its telling, and that Treasury futures open interest reached 24 million after an increase of 1.2 million contracts. Those lines are all Treasury futures or all Treasury options. They are not an `OZN` figure and they are not split by expiry type.

The 2025 interest-rate liquidity review PDF was not used for a digit. Its options pages are charts. A search extract of a chart caption was not treated as a number.

### One day that rendered in full

CME “Treasury Market Overview”, the file at `cmegroup.com/reports/treasury-market-overview-report.pdf`. The file that rendered is the report for trade date **11 November 2026**. A search index showed a later trade date in the same URL. That later date was not in the file that opened (the file ends on the 11 November open-interest tables). Only 11 November is used.

Volume, calls and puts, as printed:

| Group | Call volume | Put volume | Total |
|---|---:|---:|---:|
| 2-year note options | 6,055 | 10,150 | 16,205 |
| 5-year note options | 66,218 | 55,690 | 121,908 |
| 10-year note options | 240,873 | 168,153 | 409,026 |
| 30-year bond options | 32,362 | 19,000 | 51,362 |
| Ultra bond options | 25 | 3 | 28 |
| Unlabeled row | 60,984 | 77,647 | 138,631 |
| Total | 406,517 | 330,643 | 737,160 |

The unlabeled row sits immediately before the total, and the words “Ultra 10-Year Treasury Note Options” appear under the table in the extract. The row itself has no name. It is **not** assigned to Ultra 10-year here. The addition of the named rows plus that unlabeled row equals the printed total. That check was done. It does not identify the blank row.

Open interest the same day:

| Group | Call OI | Put OI | Total |
|---|---:|---:|---:|
| 2-year note options | 303,727 | 311,274 | 615,001 |
| 5-year note options | 764,940 | 584,890 | 1,349,830 |
| 10-year note options | 1,807,066 | 1,928,603 | 3,735,669 |
| 30-year bond options | 464,162 | 526,411 | 990,573 |
| Ultra bond options | 17,587 | 12,021 | 29,608 |
| Unlabeled row | 671,518 | 518,822 | 1,190,340 |
| All | 4,029,000 | 3,882,021 | 7,911,021 |

Same caveat on the unlabeled row. Named 10-year open interest is 3,735,669 contracts. Named 5-year open interest is 1,349,830.

Largest lines in the top-open-interest table that day:

| Contract as printed | Open interest |
|---|---:|
| 10Y note call, Dec 2026 | 1,309,944 |
| 10Y note put, Dec 2026 | 1,211,193 |
| 5Y note call, Dec 2026 | 435,757 |
| 5Y note put, Dec 2026 | 362,385 |
| 10Y note call, Jan 2027 | 352,868 |
| 10Y note put, Jan 2027 | 309,369 |
| 10Y note put, Mar 2027 | 303,561 |
| 10Y week-2 note call, Nov 2026 (printed TY2) | 264,453 |
| 10Y week-2 note put, Nov 2026 | 259,821 |

One strike, not one expiry: the Dec 2026 108 call had open interest 136,908. The Dec 2026 107 call had 131,469. The Dec 2026 106 call had 123,509.

Volume is concentrated in the front standard month, and weeklies are present but smaller in the rows that made the top list. Dec 2026 10-year call volume 188,745 and put volume 117,870 are the two largest volume lines. Their sum is 306,615, which is 306,615 / 409,026 = 75.0% of that day’s named 10-year options volume. That is one expiry, both rights, not a full split of quarterly versus serial versus weekly. Weekly lines that made the top volume list include a week-2 Nov 2026 put at 44,347, a week-4 call at 19,240, a week-2 call at 16,368, and a week-4 put at 8,004. Those four sum to 87,959. They are not a complete weekly total, because the table is a top list.

The report does not split volume by time of day and does not give vega.

### Capacity against a $3,000 to $30,000 vega position

A vega per at-the-money contract, in dollars per volatility point, was **not found** on a public page. This note does not convert $3,000 of vega into a contract count.

What the 11 November book does show is that the 10-year complex that day traded 409,026 contracts and had 3.74 million of open interest, and that a single strike held on the order of 100,000 to 140,000 contracts. A position of a few hundred contracts is small next to that strike and next to that day’s volume. Whether $3,000 or $30,000 of vega is a few hundred contracts or several thousand is the conversion that was **not found**. Five-year volume that day was 121,908, with 1.35 million of open interest, so the same qualitative point is weaker there and still does not answer the vega question.

The 2025 average of 971,000 10-year note option contracts a day is the right long-run scale for the complex. It is not a scale for one weekly expiry on a quiet afternoon. That split was **not found**.

## 7. Suggested conservative cost per leg

This section is a suggestion for a pre-registration. It is not a measured half-spread.

Use two pieces, and keep them separate.

**Spread.** No at-the-money width was found. The legal minimum for `OZN` is one tick, $15.625. The legal minimum for `OZF` is one tick, $7.8125. A cost assumption below one tick of the contract being traded would be below the quote grid for any premium that is not a cabinet. Cabinet does not apply to a 5-to-45-day at-the-money premium.

Suggestion, labeled as such: charge **two ticks of that option per leg** to cross, on entry and again on exit, until a quote sample exists.

- `OZN`: 2 × $15.625 = **$31.25 per leg per crossing**. A round trip that crosses both times is **$62.50 per contract** before fees.
- `OZF`: 2 × $7.8125 = **$15.625 per leg per crossing**, and **$31.25** for a round trip that crosses twice.

One tick per crossing is the lower bound allowed by the rule. It is not the suggestion. Two ticks is the conservative choice precisely because the width is unknown. It may still be too small on a weekly, off the U.S. day, or in a large size. Nothing opened here measures that.

**Fees, per fill, non-member, no volume tier.** Exchange $0.85 (the matched Globex figure) + NFA $0.01 + IBKR’s published $0.85 commission = **$1.71 per contract per fill**. A round trip without exercise is **$3.42**. Add the non-member exercise line of $0.55 only on contracts that are exercised or assigned, not on contracts that are sold out.

**One option leg, round trip, crossing both times, no exercise.**

| | Spread suggestion | Fees | All-in suggestion |
|---|---:|---:|---:|
| `OZN` | $62.50 | $3.42 | **$65.92 per contract** |
| `OZF` | $31.25 | $3.42 | **$34.67 per contract** |

A straddle is two option legs. A delta hedge is a further futures fill on each adjustment. This note does not set the futures spread or the futures exchange fee. Those are a different contract.

In ticks of the option itself, the fee is small: $1.71 is 0.11 of an `OZN` tick and 0.22 of an `OZF` tick. The suggestion is dominated by the two-tick spread assumption, which is the part that is not a measurement.

If the account is charged the equity-member non-member-execution options rate of $0.23 instead of $0.85, replace $0.85 with $0.23 in the fee line (all-in fee $1.09 per fill, $2.18 per round trip). The spread suggestion does not change. A study that wants one number before that status is confirmed should keep $0.85.

## Gaps

- At-the-money bid-ask in ticks, by expiry type and by time of day, including any change in 2020, 2022, or 2023: **not found**. X and forum search did not return a usable desk quote.
- The date the 5-year option tick changed from 1/64 ($15.625) to half of 1/64 ($7.8125): **not found**. The 2007 notice still has 1/64. The current rulebook has the half tick.
- Whether the 25 November 2026 settlement-precision notice has taken effect as a trading tick: **not verified**. No effective date rendered. The rulebook still says 1/64 for the 10-year.
- A Treasury-option block fee, read under a header: **not found**. The 1 October 2026 cut of $0.40, members and non-members, is on the October 2026 Rates Recap. The level after that cut is not.
- A SPAN dollar margin for a short one-month at-the-money `OZN` straddle, and the Treasury short-option minimum percentage: **not found**.
- Vega per contract, so a $3,000–$30,000 vega size cannot be turned into contracts from public pages: **not found**.
- 5-year options average daily volume for 2025, and a split of the 971,000 10-year figure into quarterly, serial, and weekly: **not found**.
- The English `OZN` specs page and the 10-year margins page did not render. Facts that would have been read there are taken from the rulebook, the advisories, and the fee workbook instead.
