# G10 government-bond futures: data, prices, and contract facts

Read on 2026-12-07. No account was created, no terms were accepted, and no trial or purchase was started. Every number below comes from a page or PDF that rendered. Where a page was only a title, a JavaScript shell, or a search snippet, the card says **not found** and does not use the snippet as a fact.

This note is a data map for a possible book in Eurex euro government-bond futures, ICE gilt futures, JPX 10-year JGB futures, ASX 3-year and 10-year bond futures, Montréal Exchange CGB, and the short-rate futures named in the brief (ICE Three Month Euribor `I`, ICE Three Month SONIA `SO3`, Eurex Three-Month Euribor `FEU3`, Eurex Three-Month €STR `FST3`). It is not a signal study and it does not pick a book.

## How to read the prices

- **Usage price** is Databento's published floor in US dollars per uncompressed gigabyte. The portal is the only place that returns a dollar total for a schema and a date range. That tool was not used, because using it needs an account.
- **List price** is a figure printed on a vendor page that rendered.
- **Quote** means the seller does not print a number on a page that rendered.
- **Tick value in USD** is an exchange tick or index-point value converted at the ECB euro reference rates for 2026-12-04. It is not a yield DV01. No opened page gave a cheapest-to-deliver bond, its modified duration, and a futures settlement on the same date, so no yield DV01 is stated.
- **Confidence** in the closing table: High means a spec PDF or a clean HTML table was read. Medium means the fact is on a rendered page but the study cost still needs a quote, or a table lost its column labels. Low means the intraday vendor or the history start was not on a rendered page.

ECB reference rates, `eurofxref-daily.xml`, cube date **2026-12-04**: USD 1.0801, JPY 173.95, GBP 0.83413, AUD 1.6444, CAD 1.5412, each per 1 euro. Derived USD per local currency, shown to four decimals: GBP 1.2949, AUD 0.6568, CAD 0.7008, JPY 0.006209. Arithmetic is `1.0801` divided by the local-per-euro rate.

## Vendors that cover more than one family

### Databento

Opened: [futures](https://databento.com/futures), [XEUR.EOBI docs](https://databento.com/docs/datasets/xeur-eobi), [IFLL.IMPACT docs](https://databento.com/docs/datasets/ifll-impact), [ICE Europe Financials blog, 2 December 2025](https://databento.com/blog/introducing-ice-europe-financials), [venues and datasets](https://databento.com/docs/venues-and-datasets), [live-data licence table](https://databento.com/docs/portal/live-data). The catalog HTML for `XEUR.EOBI` and `IFLL.IMPACT` returned only the word "Databento", so schema-level dollar totals and an exact Eurex start day were **not found** on those URLs.

| Dataset | What rendered | History on the rendered page | Usage floor | Schemas named on the docs pages |
|---|---|---|---|---|
| `XEUR.EOBI` | Eurex, EOBI plus RDI, FR2 | "Since 2025" on the futures page. A 2010 start was **not found**. | Historical from **$5.00/GB**. Live in paid plans. | MBO, MBP-10, MBP-1, TBBO, trades, BBO-1s, BBO-1m, OHLCV-1s, OHLCV-1m, OHLCV-1h, OHLCV-1d, definition, statistics, status. Statistics include settlement, cleared volume, and open interest. |
| `IFLL.IMPACT` | ICE Futures Europe Financials, iMpact. Futures at full order depth. Options only through MBP-10. | Blog: history begins **2018-12-23**. Futures page: "Since 2018". | Historical from **$10.00/GB**. Plans from **$199/month**. Real-time needs Plus or Unlimited. | Same schema family as above. Settlement carries an official flag. Off-market publisher id `IFLL.IMPACT.XOFF`. |
| OSE | "Coming soon" on the futures page | not available | not applicable | not applicable |
| ASX 24 bond futures, Montréal CGB | not listed on the futures page or the venues-and-datasets page | **not found** | **not found** | **not found** |

Products named on the futures page, not a full product list: Eurex `FGBL`, `FGBX`, `FESX`, `FDAX`, `FVS`; ICE Europe Financials `Z` (FTSE), `I` (Three Month Euribor), `SO3` (Three Month SONIA), `R` (Long Gilt). The ICE blog also names Long, Medium and Short Gilts, SONIA, Euribor, SOFR STIRs and Swapnotes. Euro-OAT, Euro-BTP, Ultra Long Gilt and Eurex €STR were **not** named on those two pages. They may still sit inside the datasets. That was **not found** as a symbol-level statement.

**2010 through 2026 dollar estimate.** Not computable from the pages that rendered.

- Eurex history on Databento does not start in 2010. The published floor is $5.00 per uncompressed gigabyte from 2025. One gigabyte would be $5 before any live licence. A 1-minute or top-of-book file is not one gigabyte by any figure on the page, so that $5 is a unit price, not a study cost.
- ICE Europe Financials starts 2018-12-23, not 2010. The floor is $10.00 per uncompressed gigabyte. The same gap applies: no gigabyte count for `ohlcv-1m` or `mbp-1` was printed.
- Live licence fees on the 2026 live-data page are separate from historical usage. Eurex personal use is included with Standard (up to two devices). Eurex commercial non-display is €1,817 per firm and distribution is €3,074 per firm, with the page pointing at the Deutsche Börse market-data agreement price list. ICE Europe Financials is $740 per location plus $123 per terminal. New users get $125 of free credits. None of these is a historical bar price.

Databento's own note of Eurex hours, on the XEUR docs page, not the contract calendar: regular 08:00–17:30 CET, US hours 17:30–22:00 CET, extended 01:00–08:00 CET for a subset that includes interest-rate futures. In winter (CET = UTC+1) that is 07:00–16:30, 16:30–21:00 and 00:00–07:00 UTC. In summer (CEST = UTC+2) it is 06:00–15:30, 15:30–20:00 and 23:00–06:00 UTC. The page writes "CET" for the clock it describes. Session statistics around 22:00:00 UTC are also described there. ICE docs say the trading day crosses 00:00 UTC. Capture is in Aurora, matching in Chicago.

### Portara / CQG

Opened: [tick and level-1 price table](https://portaracqg.com/pricing-tick-level-1-data/). The minute-and-daily page `https://portaracqg.com/pricing/` and `https://portaracqg.com/faq/` returned only a title. Minute and daily dollar figures that appear in search indexes were **not** used.

Per symbol, one-off, from the rendered table:

| Product | Band | 2014–current, millisecond | 2000–current | Full history | Per historical year |
|---|---|---|---|---|---|
| Trades-only tick | standard, under 150 GB | $695 | $895 | $1,095 | $125, minimum $500 |
| Level-1 (every bid, ask and trade) | small, under 270 GB | $795 | $995 | $1,195 | $250, minimum $750 |
| Second bars, 1–60 seconds, from 2014 | not banded on the row that rendered | $495 for the full file from 2014 | not on that row | $495 from 2014 | $95, minimum $475 |

The same page says pre-2014 ticks are minute resolution. Which G10 bond symbol falls in which size band, and that symbol's first date, was **not found** on a product page that rendered. Treat the table as the published menu, not as a confirmed Bund or gilt invoice.

### Other vendors

| Vendor | What was opened | Price | History and grain |
|---|---|---|---|
| LSEG / Refinitiv Tick History | no factsheet body rendered | **quote / not found** | **not found** on a rendered page |
| Bloomberg | no public price page rendered | **quote / not found** | **not found** |
| Deutsche Börse MD+S / A7 | no price page rendered | **not found** | **not found** on a rendered page |
| ICE data shop | no public historical price page rendered | **not found** | **not found** |
| ASX historical data shop | no price page rendered | **not found** | **not found** |
| TMX Datalinx | not opened past the MX note that official end-of-day data is sold there | **not found** (login would be required to see a price; login was not used) | **not found** |
| FirstRate Data, Algoseek, Barchart | no product page for these contracts rendered a purchase price | **not found** | **not found**. A stale Barchart JGB profile was not used. |
| J-Quants | homepage rendered | see the JGB card | daily futures OHLC on Premium only |

Month-end index extension files (duration or cash weight changes for a month-end bond index) were **not found** as a free public history. No Bloomberg, FTSE Russell or ICE BofA extension file was opened.

---

## Card 1. Eurex euro government-bond futures

Family: Schatz `FGBS`, Bobl `FGBM`, Bund `FGBL`, Buxl `FGBX`, Euro-OAT `FOAT`, mid-term Euro-OAT `FOAM`, short Euro-BTP `FBTS`, mid-term Euro-BTP `FBTM`, long Euro-BTP `FBTP`. Specs from the Eurex fixed-income futures factsheet, footer June 2026: [PDF](https://www.eurex.com/resource/blob/5161678/f3adab3e23bc3a57a9a70daa3a8e7d48/data/factsheet-fixed-income-futures.pdf). The product page [fix](https://www.eurex.com/ex-en/markets/int/long-term-interest-rates/fix) was also opened. Its intraday last-price column had no calendar date, so those prices are not used as a settlement.

### Data

| Path | Earliest date on a rendered page | Grain | Price |
|---|---|---|---|
| Databento `XEUR.EOBI` | Since 2025. Not 2010. | 1-minute and 1-second bars, top of book, full depth, statistics including settlement | From $5.00/GB. Study total **needs a portal quote**. |
| Portara trades-only or level-1 | Menu starts at 2014 for millisecond ticks; older ticks are minute resolution. Symbol start dates **not found** on a rendered product page. | tick, or 1-minute before 2014 | $695 to $1,095 trades-only, or $795 to $1,195 level-1, per symbol, if the file is inside the published size band. Confirm the band. |
| Eurex own historical shop | **not found** as a start date | **not found** | **not found** |
| Free daily settlement and volume | A free long daily file was **not found** on a rendered Eurex statistics page. The factsheet itself prints 2025 yearly volume and average daily volume for several contracts. | yearly and ADV for 2025 | free inside that PDF |

### Contract facts

All of these are EUR 100,000 notional. Quotation is percent of par. Delivery months are the three nearest March, June, September and December contracts, out to nine months. Delivery day is the 10th calendar day of the delivery month, or the next exchange day. Last trading day is two exchange days before the delivery day. The maturing contract closes at 12:30 CET (11:30 UTC in winter, 10:30 UTC in summer). Minimum issue size of deliverables: Germany EUR 4 billion; Italy, France and Spain EUR 5 billion.

| Symbol | Bloomberg | Deliverable window | Notional coupon | Tick | Tick value |
|---|---|---|---|---|---|
| FGBS | DUA | 1.75–2.25 years | 6% | 0.005 | EUR 5 |
| FGBM | OEA | 4.5–5.5 years | 6% | 0.01 | EUR 10 |
| FGBL | RXA | 8.5–10.5 years | 6% | 0.01 | EUR 10 |
| FGBX | UBA | 24–35 years | 4% | 0.02 | EUR 20 |
| FBTS | BTSA | 2.0–3.25 years | 6% | 0.005 | EUR 5 |
| FBTM | MFBA | 4.5–6.0 years | 6% | 0.01 | EUR 10 |
| FBTP | IKA | 8.5–11.0 years | 6% | 0.01 | EUR 10 |
| FOAM | BTAA | 4.5–5.5 years | 6% | 0.01 | EUR 10 |
| FOAT | OATA | 8.5–10.5 years | 6% | 0.01 | EUR 10 |

At the 2026-12-04 ECB rate, EUR 1 = USD 1.0801, so a EUR 10 tick is **USD 10.80**, a EUR 5 tick is **USD 5.40**, and a EUR 20 tick is **USD 21.60**. These are price-tick values. A one-yield-basis-point DV01 needs the futures price and the CTD modified duration on a named day. That pair was **not found**.

Daily settlement price on the factsheet: volume-weighted average price of the minute before 17:15 CET if there are more than five trades, otherwise the combination-book bid and ask for back months. Final settlement at 12:30 CET uses the last-minute VWAP if there are more than ten trades, otherwise the last ten trades if they are not older than 30 minutes.

**Hours.** The factsheet text layer prints both 08:00–19:00 CET and a longer window beginning 01:10 CET (02:10 CEST) and ending 22:00 CET. Column alignment in the text layer is not reliable enough to assign every symbol. Page 3 text does assign the long window to `FOAT` and 08:00–19:00 CET to `FOAM`. Italian and Spanish contracts read as 08:00–19:00 CET in that text layer. Use the Databento hour bands above as the feed description, and treat the per-product factsheet column as **not cleanly read**. 08:00–19:00 CET is 07:00–18:00 UTC in winter and 06:00–17:00 UTC in summer.

**2025 volume** from the same factsheet. Yearly volume divided by ADV is about 254 sessions for every row except Schatz, which is why Schatz ADV is not stated.

| Contract | 2025 volume, million contracts | 2025 ADV, thousand contracts | Volume / ADV, sessions |
|---|---|---|---|
| Bobl FGBM | 213.54 | 840.71 | 254.0 |
| Bund FGBL | 281.56 | 1,108.52 | 254.1 |
| Buxl FGBX | 35.23 | 138.70 | 254.0 |
| Long BTP FBTP | 86.10 | 338.93 | 254.0 |
| Short BTP FBTS | 48.95 | 192.73 | 254.0 |
| French OAT FOAT | 69.54 | 273.76 | 254.0 |
| Schatz FGBS | 183.34 printed | a neighbouring 914.61 does **not** reconcile (183.34 million / 254 ≈ 722 thousand). ADV **not used** | not 254 |
| FOAM, FBTM | **not found** as a reconciled pair | **not found** | |

The product page also said more than 890 million contracts in the first three quarters of 2026 across European government-bond futures, and about 7 million contracts of ADV in September 2026. Those are aggregates, not a per-contract ADV.

---

## Card 2. ICE gilt futures

Family: Long Gilt `R`, Medium Gilt `H`, Short Gilt `G`, Ultra Long Gilt `U`. Specs opened as PDFs dated 7 December 2026 except the Medium Gilt factsheet, which is marked © 2026 and does not print a day.

- Long: [spec PDF](https://www.ice.com/api/productguide/spec/37650336/pdf)
- Medium: [factsheet PDF](https://www.ice.com/publicdocs/futures/ICE_Medium_Gilt_Future_Factsheet.pdf)
- Short: [spec PDF](https://www.ice.com/api/productguide/spec/37612650/pdf)
- Ultra Long: [spec PDF](https://www.ice.com/api/productguide/spec/37650337/pdf)

### Data

| Path | Earliest date | Grain | Price |
|---|---|---|---|
| Databento `IFLL.IMPACT` | 2018-12-23 on the ICE blog, which names long, medium and short gilts. Ultra Long was **not** named there. | full order depth for futures, 1-minute bars, top of book, settlement statistics | From $10.00/GB, plans from $199/month. Study total **needs a portal quote**. |
| Portara | symbol start **not found** on a rendered product page | tick or minute, menu as in the vendor section | menu prices if the file fits the band |
| Free daily | a long official daily settlement file was **not found** | **not found** | **not found** |

### Contract facts

All four are £100,000 nominal, quoted per £100. Delivery is any business day in the delivery month, at the seller's choice. Last trading day is two business days before the last business day of the delivery month. On that day the front month stops at 11:00. The Short Gilt PDF says all times are London unless stated. London is GMT (UTC+0) in winter and BST (UTC+1) in summer, so 11:00 London is 11:00 UTC or 10:00 UTC. First notice day is two business days before the first day of the delivery month. Last notice day is the first business day after last trading. Matching is FIFO. Wholesale types: block, basis, asset allocation. Outstanding expected at least £1.5 billion. EDSP is the London market price at 11:00 on the second business day before settlement day, invoiced with the price factor and accrued coupon.

| Symbol | Deliverable maturity | Notional coupon | Months listed | Tick | Tick value |
|---|---|---|---|---|---|
| G Short | 1 year 6 months to 3 years 3 months | 3% (from the December 2011 delivery month; the PDF still records the earlier 6%) | nearest two quarterlies | 0.01 | £10 |
| H Medium | 4 years to 6 years 3 months, and original term 11 years or less | 4% | nearest two quarterlies | 0.01 | £10 |
| R Long | 8 years 9 months to 13 years | 4% | nearest three quarterlies | 0.01 | £10 |
| U Ultra Long | 28 to 37 years | 4% | nearest three quarterlies | 0.02 | £20 |

USD tick value at the 2026-12-04 cross (USD per GBP 1.2949): £10 is **USD 12.95**, £20 is **USD 25.90**. Yield DV01 was **not found**.

**Hours.** Medium Gilt factsheet: 08:00–18:00 London, which is 08:00–18:00 UTC in winter and 07:00–17:00 UTC in summer. The Long, Short and Ultra spec PDFs do not print the outright session window, only the 11:00 last-trading cutoff. Bloomberg code on the Medium factsheet: `WX`. The factsheet says Long Gilt launched in 1982. It gives no ADV. Charts on that factsheet did not yield a numeric ADV in the text layer. Latest-year ADV for any gilt future: **not found**.

Medium Gilt is cleared at ICE Clear Europe. The factsheet describes an inter-commodity spread versus Long Gilt in a 2:1 ratio.

---

## Card 3. JPX 10-year JGB futures

Opened: [contract outline](https://www.jpx.co.jp/english/derivatives/products/jgb/jgb-futures/01.html) and [trading hours](https://www.jpx.co.jp/english/derivatives/rules/trading-hours/index.html).

### Data

Databento lists OSE as "Coming soon". No historical JGB futures dataset was found there.

[J-Quants](https://jpx-jquants.com/en), read 2026-12-07, is a retail API. Prices are tax included.

| Plan | Monthly price | History on the plan card | Futures |
|---|---|---|---|
| Free | ¥0 | 2 years, 12 weeks delayed, equities-focused | futures OHLC **not** in the Free card bullets |
| Light | ¥1,650 | 5 years | futures OHLC **not** in the Light card bullets |
| Standard | ¥3,300 | 10 years | futures OHLC **not** in the Standard card bullets |
| Premium | ¥16,500 | "All periods offered (up to 20 years)" | card bullet includes "Futures & Options Prices (OHLC)" |

Call limits on the comparison table: Free 5 per minute, Light 60, Standard 120, Premium 500. CSV download is not on Free and is included from Light upward. An equity minute and tick add-on is listed at ¥5,500 per month on Light and above. The homepage does **not** say that add-on includes futures. A start date of a particular day in 2008, and a statement that futures bars are daily only, were in search indexes of other J-Quants pages. Those pages were **not** opened, so the start day is **not found** here. What is found is daily OHLC on the Premium plan, up to 20 years, at ¥16,500 per month.

Intraday JGB history from JPX, LSEG or a tick vendor: **not found** as a rendered price.

### Contract facts

The English outline says the 10-year future is a standardised 6% 10-year JGB, listed 19 October 1985. Deliverable bonds are interest-bearing 10-year JGBs with at least 7 years and less than 11 years remaining. Contract months: three months in the March cycle. Last trading day: the fifth business day before the delivery date. Delivery date is the 20th of the contract month, moved if that day is not a business day. A new month lists on the next business day. Quote unit: JPY 0.01 per JPY 100 face.

The face-value cell on that HTML page did not render cleanly. Both "JPY 100 million" and "JPY 10 million" appeared in the conversion. Tick value in yen is therefore **not confirmed** on the opened page. No USD tick value is stated. Yield DV01 was **not found**.

**Hours** on the trading-hours page, under "JGB Futures / Options on JGB Futures / Interest Rate Futures". The page does not print the word JST. Japan does not use daylight saving, and the exchange sits in Tokyo, so the conversion below uses JST = UTC+9 and is marked as that convention.

| Session | Local clock on the page | UTC at JST = UTC+9 |
|---|---|---|
| Morning order-accept, then regular trade, then close | 8:00–8:45, regular 8:45–11:00, close 11:02 | 23:00–02:02 UTC |
| Afternoon | open 12:30, regular to 15:00, close 15:02 | 03:30–06:02 UTC |
| Night | open 15:30, regular to 5:55, close 6:00 | 06:30–21:00 UTC |

The HTML table is wide and some neighbouring products share the page, so the JGB row was read off the section that matches this pattern. A second pass of the same URL still shows a messy grid. ADV for a latest year: **not found**.

---

## Card 4. ASX 3-year and 10-year bond futures

Opened: [ASX bond derivatives](https://www.asx.com.au/markets/trade-our-derivatives-market/overview/interest-rate-derivatives/bond-derivatives), 2026-12-07.

### Data

No ASX 24 futures dataset was found on Databento's futures page or venues list. A rendered page with a dollar price for ASX 24 historical bars or depth was **not found**. A free multi-year daily settlement file was **not found** on a page that rendered. The ASX page itself is the contract-fact source.

### Contract facts

Both are cash-settled against a basket, not physically delivered. Quote is 100 minus the annual yield, to three decimals. Months: March, June, September, December, up to two quarter months ahead. Expiry settlement is the average of best bid and offer samples at 9:00, 9:45, 10:30 and 11:15, subtracted from 100, published by 12:00 noon on the last trading day. The last-trading-day rule (which calendar day) was **not** explicit on this marketing page.

| Symbol | Face | Coupon | Term | Tick | Exchange's own approximate tick value |
|---|---|---|---|---|---|
| YT 3-year | A$100,000 | 6% per annum | 3 years | 0.005% | about A$15, and the page says this varies with yields |
| XT 10-year | A$100,000 | 6% per annum | 10 years | 0.005% | about A$45, varies with yields |

The page says the 3-year tick was restored to 0.5 basis point from 1 basis point in July 2025, effective for the night session on 18 July 2025 (trade date 21 July 2025). Half a yield basis point is the tick. A one-yield-basis-point scale is about twice the tick value, so about A$30 for YT and about A$90 for XT, **as a scale taken from the exchange approximation**, not as a DV01 measured on a named day.

USD at the 2026-12-04 cross (USD per AUD 0.6568): A$15 is about **USD 9.85**, A$45 is about **USD 29.56**. Both move when yields move. The page says so.

**Hours**, labeled AEST/AEDT on the page. AEST is UTC+10 and AEDT is UTC+11. The page splits the year on the second Sunday in March and the first Sunday in November.

- YT, second Sunday in March through the first Sunday in November: 17:10–07:00 and 08:30–16:30.
- YT, the other part of the year: the night session runs to 07:30, with the same day session.
- XT opens two minutes later (17:12 and 08:32) and closes at the same times.

ADV for the latest year: **not found** on the opened page. Also on the page, and not required: 5-year `VT` and 20-year `LT`.

---

## Card 5. Montréal Exchange CGB (10-year)

Opened: [CGB contract](https://www.m-x.ca/en/markets/interest-rate-derivatives/cgb) and [historical daily summaries](https://www.m-x.ca/en/trading/data/historical).

### Data

No MX futures dataset was found on Databento.

The historical-summaries page shows options and futures daily files. Open interest on the display is the preceding day. The screen shows up to five trading days. CSV download covers up to six months. Times and sales are by email to `marketdata@tmx.com`, which is a quote path, not a list price. The page says these files are **not** the official end-of-day source. Official data is via TMX Datalinx at the same mailbox. The futures dropdown includes CGB, CGF, CGZ, LGB, CRA and COA. No dollar price is printed for the six-month CSV. A Datalinx list price was **not found**, because the store was not opened and a login was not used.

### Contract facts

C$100,000 nominal, 6% notional coupon, quoted per C$100. Tick 0.01 = **C$10**. Physically delivered. Months: March, June, September, December. Trading ceases at 1:00 p.m. on the seventh business day before the last business day of the delivery month. Deliverable remaining maturity is 8 years to 10½ years as of the first day of the delivery month, rounded down to the nearest whole three-month period. Outstanding at least C$3.5 billion, originally issued at 10-year auctions or in re-openings of at least C$3.5 billion in the twelve months before first notice, and issued and delivered on or before the 15th day preceding first delivery notice. First notice runs from the business day before the first business day of the delivery month through the business day before the last business day of the delivery month. Notices before 5:30 p.m., or a time the clearing house sets. Delivery is the next business day and is finished by the last business day of the month. Position reporting level: 250 contracts. Cleared at CDCC.

USD tick value at the 2026-12-04 cross (USD per CAD 0.7008): C$10 is **USD 7.01**. Yield DV01 was **not found**.

**Hours** on the contract page: regular session from 8:00 p.m. on the previous evening, plus or minus 15 seconds, to 4:30 p.m.; early close 1:30 p.m. The page does **not** print a timezone word. Montréal local time is the exchange convention used in older circulars that were not re-opened here, so a UTC conversion is **not** stated as a fact. ADV: **not found**.

---

## Card 6. ICE short-rate futures (Euribor and SONIA)

Second priority in the brief.

### Three Month Euribor, symbol `I`

Opened: [product page](https://www.ice.com/products/38527986/three-month-euribor-futures), 2026-12-07. MIC IFLL. Cash-settled on EMMI Euribor.

Unit: €2,500 times the rate index. The rate index is quoted as 100 minus the rate. A 0.01 move in the index is €25. The tick is 0.005, which is €12.50. One index basis point is the contract's own standardised basis-point value of €25. At EURUSD 1.0801 that is **USD 27.00** per index basis point, and **USD 13.50** per tick. This is not a bond DV01. The page does not print "€1,000,000". The €25 figure matches one basis point on €1,000,000 for a quarter (1,000,000 × 0.0001 × 0.25 = 25), which is the usual reading of this unit. That identity is arithmetic, not a sentence on the page.

Months: March, June, September, December plus four serials; 28 delivery months; the nearest six are consecutive. Last trading day: 10:00, two business days before the third Wednesday of the delivery month. EDSP: 100 minus the EMMI three-month Euribor at 11:00 Brussels (10:00 London) on the last trading day, rounded to 0.001 with a half-down rule. The page's example is 4.5225 rounding to 4.522. Matching: GTBPR.

The hours table lost its city labels in conversion. The clock cells that survived were 20:00–16:00, 01:00–21:00 and 09:00–05:00. City assignment is **not found** on the rendered table. ADV: **not found**.

Databento: `I` is named on the futures page inside `IFLL.IMPACT`, history from 2018-12-23, from $10.00/GB. The docs page uses `I FMM0025!` as the symbol example for Three Month Euribor June 2025.

### Three Month SONIA, symbol `SO3`

Opened: [spec PDF](https://www.ice.com/api/productguide/spec/68361266/pdf), header "ICE Futures Europe December 7, 2026".

Cash-settled on a three-month sterling deposit. Unit: £2,500 times the rate index, quoted as 100.00 minus the rate. A 0.01 move is £25.

| Window | Tick | Tick value |
|---|---|---|
| Front delivery month, from the first business day of the calendar month before last trading day | 0.0025 | £6.25 |
| All other months, and the front month before that window | 0.005 | £12.50 |

USD at 1.2949 dollars per pound: £25 is **USD 32.37** per index basis point, £12.50 is **USD 16.19**, £6.25 is **USD 8.09**. The PDF says the basis-point value is standardised, so a hedge ratio has to adjust for the actual number of days. Day count: Act/365 Fixed.

Delivery months: March, June, September, December, 25 delivery months, named by the start of the accrual period. Last trading day: one business day before the third Wednesday of the next quarterly delivery month. Trading ceases at 18:00 London. EDSP is published the next business day. EDSP equals 100 minus the compounded SONIA rate. The formula body did not extract; the PDF names the inputs and says the rate rounds to the nearest 0.0001, with an exact midpoint rounding up. First accrual date is the third Wednesday of the delivery month. Last accrual date is the calendar day before the third Wednesday of the next quarterly month. The SONIA mark is licensed from the Bank of England. Cleared at ICE Clear Europe. Matching: GTBPR, time-weighting 2. Wholesale: block, basis, asset allocation.

Outright session hours were **not** on this spec, only the 18:00 last-trading cutoff. 18:00 London is 18:00 UTC in winter and 17:00 UTC in summer. ADV: **not found**.

Databento names `SO3` on the futures page inside the same ICE dataset.

---

## Card 7. Eurex short-rate futures (Euribor and €STR)

### Three-Month Euribor, `FEU3`

Opened: [factsheet PDF](https://www.eurex.com/resource/blob/5019416/8d6381bea25112955a33a8432d365e40/data/factsheet-three-month-EURIBOR-futures-and-options.pdf), footer April 2026.

Contract value "EUR 2,500 × rate index". Rate index is 100 minus the rate. Minimum price change 0.0025, equal to **EUR 6.25**. A 0.01 index move is EUR 25, the same standardised quarter-basis-point arithmetic as ICE Euribor. USD 6.75 per tick and USD 27.00 per index basis point at EURUSD 1.0801. Cash settled.

Contract months: up to 72 months. The six next consecutive calendar months, then 22 quarterly months of the March cycle. Named by the start of the forward-looking interest period. Trading hours **07:20–22:00 CET**. In winter that is 06:20–21:00 UTC. In summer, if the exchange keeps the same clock in CEST, it is 05:20–20:00 UTC. The factsheet prints "CET", not "CE(S)T".

Final settlement price at 11:00 CET on the final settlement day: EMMI three-month Euribor, rounded to three decimal places, then subtracted from 100. Last trading day is the final settlement day: two trading days before the third Wednesday of the due-date month, or the prior trading day if EMMI does not fix that day. The maturing future closes at 11:00 CET. Settlement days follow the euro holiday calendar. Minimum block 100 contracts. EFP-Fin basis. Time-pro-rata matching. Vendor codes: Bloomberg `FPA Cmdty`, Reuters `0#FEU3:`. On-book and off-book fees in the PDF are exchange transaction fees, not market-data prices. ADV: **not found**.

Databento coverage of `FEU3` as a named symbol was **not found** on the futures page. The dataset is Eurex-wide from 2025, from $5.00/GB, and whether this product is included still needs the catalog.

### Three-Month €STR, `FST3`

Opened: [factsheet PDF](https://www.eurex.com/resource/blob/4150680/85011721bb6e34ffede5fd4fc9e30131/data/factsheet-ESTR-futures-options.pdf), footer April 2026. Launched 23 January 2023. Underlying is compounded €STR over three months.

| Item | Fact |
|---|---|
| Contract value | EUR 2,500 × rate index |
| Quote | index points, four decimals, 100 minus the rate |
| Tick | 0.0025 index points = EUR 6.25 |
| USD tick / index bp | USD 6.75 / USD 27.00 at the 2026-12-04 rate, same arithmetic as FEU3 |
| Settlement | cash, one exchange business day after the last trading day |
| Months | next nine successive months, then quarter-end months, maximum term 25 quarters |
| Hours | 07:20–22:00 CET (same UTC reading as FEU3) |
| Final settlement | 09:00 CET, 100 minus the compounded €STR over the three-month period, as determined by the ECB |
| Last trading day | the first exchange day before the third Wednesday of the delivery month. Close of the maturing future at 19:00 CE(S)T on that day. Final settlement day is the next exchange day. |
| Block | 100 contracts |
| Codes | Bloomberg `JDBA Cmdty`, Reuters `0#FST3` |
| Exchange fees on the factsheet | on-book EUR 0.29, off-book EUR 0.44 per contract. These are trading fees, not data fees. |

The same PDF specifies ECB-dated €STR futures `FEMP` (maintenance-period accrual, same EUR 2,500 unit and EUR 6.25 tick, hours 07:20–22:00 CET). `FEMP` was not in the brief. It is recorded so it is not confused with `FST3`. ADV for `FST3`: **not found**. Databento symbol-level inclusion: **not found**.

---

## Card 8. Event calendars that rendered

These are free pages. They are forward calendars plus, where stated, a results archive. They are not a single cleaned file of statement timestamps back to 2010. Statement clock times are recorded only when the page prints them.

### ECB

Opened: [monetary-policy meeting calendar](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html), page stamp 16 December 2026. This is a forward schedule of two-day meetings. The monetary-policy decision is on day two. The page also lists non-policy meetings; those are not decision dates. Statement clock time: **not found** on this page. A downloadable history of past decision timestamps: **not found** on this page. Decision days read from the page:

- 2026: 17 December.
- 2027: 4 February, 18 March, 29 April, 10 June, 22 July, 9 September, 28 October, 16 December.
- 2028: 3 February, 23 March, 4 May, 8 June, 20 July, 7 September, 12 October, 7 December.

### Bank of England

Opened: [upcoming MPC dates](https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates), last updated 21 September 2026. Current Bank Rate on that page: 4%. Next date then listed: 17 December 2026. Announcement clock time: **not found** on this page. A voting-history workbook is linked from the page (`mpcvoting.xlsx`). That workbook was **not** opened, so its coverage is **not found**.

- 2026, Thursdays: 5 February, 19 March, 30 April, 18 June, 30 July, 17 September, 5 November, 17 December.
- 2027: 4 February, 18 March, 29 April, 17 June, 29 July, 16 September, 4 November, 16 December.
- Monetary Policy Report months named on the page: February, April, July, November.

### Bank of Japan

Opened: [Monetary Policy Meetings](https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm). The page links statements, summaries and minutes by year, and a past-meetings page. The past-meetings page was **not** opened, so the length of the archive is **not found** beyond "the index exists".

Release rules printed on the page: the Outlook Report's "Bank's View" goes out immediately after the relevant meeting, and the full text at 2:00 p.m. on the next business day. Summary of Opinions at 8:50 a.m. Minutes at 8:50 a.m. The policy-statement clock itself is **not** printed as a fixed time on this index.

- 2026 meeting dates (second day is the statement day already held, except December, which was still listed without a statement link): 22–23 January, 18–19 March, 27–28 April, 15–16 June, 30–31 July, 17–18 September, 29–30 October, 17–18 December.
- 2027: 21–22 January, 17–18 March, 27–28 April, 10–11 June, 21–22 July, 21–22 September, 28–29 October, 16–17 December.

### Reserve Bank of Australia

Opened: [board schedules](https://www.rba.gov.au/schedules-events/board-meeting-schedules.html) and [media release 2025-02, 10 February 2025](https://www.rba.gov.au/media-releases/2025/mr-25-02.html). The release says the outcome is announced at **2.30 p.m.** on the second day, with a media conference at **3.30 p.m.** The release does not print a timezone abbreviation. The Bank is in Sydney. Statement on Monetary Policy goes out with the February, May, August and November decisions. Minutes follow two weeks later. A long archive of past decisions was **not** opened.

Monetary Policy Board dates on the release, for 2026: 2–3 February, 16–17 March, 4–5 May, 15–16 June, 10–11 August, 28–29 September, 2–3 November, 7–8 December. The schedule page also lists 2027 (8–9 February, 22–23 March, 3–4 May, 21–22 June, 9–10 August, 27–28 September, 1–2 November, 13–14 December) and 2028. The HTML columns for Payments System Board dates are messy; those dates are not used.

### Bank of Canada

Opened: [press release, 27 July 2026](https://www.bankofcanada.ca/2026/07/bank-canada-publishes-2027-schedule-policy-interest-rate-announcements-other-major-publications/). All interest-rate announcements at **09:45 ET** (14:45 UTC in winter, 13:45 UTC in summer). The Monetary Policy Report is published with the January, April, July and October announcements.

- Reconfirmed 2026 dates on that release: 2 September, 28 October, 9 December.
- 2027: 27 January, 3 March, 28 April, 2 June, 21 July, 8 September, 27 October, 8 December.

The full 2026 list before September was **not** on this release. It was not taken from secondary sites.

### Auctions

| Issuer | Page opened | What it supports | Clock | History |
|---|---|---|---|---|
| Germany, Finanzagentur | [issuance calendar](https://www.deutsche-finanzagentur.de/en/federal-securities/issuances/issuance-calendar) | Annual programme in the second half of December. Quarters republished at the end of the prior quarter. One visible row: 8 December 2026 Schatz reopening `DE000BU22155`, 4.0 billion euro, coupon 3.00%, maturity 13 December 2028. PDF and XLSX links for the 2026 outlook and later quarter updates are on the page. | auction clock **not found** on the page | The page ends in a jurisdiction notice. The notice was not accepted. A multi-year results archive was **not** opened. |
| United Kingdom, DMO | [press notice PDF, 30 November 2026](https://www.dmo.gov.uk/media/fw0psaes/pr301126.pdf) | Nine gilt auctions in January–March 2027. Close of bidding **10:00 a.m.** Size and further details announced at **3:30 p.m.** on the dates in the notice. Also four programmatic tenders, two syndications, and one switch auction. Amounts on this notice are calendar facts, not a volume study. | 10:00 a.m. close, London | This PDF is one quarter. A single file of all historical auction results was **not** opened. The publications index shows a running set of result notices. |
| Japan, Ministry of Finance | [December 2026 English calendar](https://www.mof.go.jp/english/policy/jgbs/auction/calendar/2612e.htm) | December 2026 auctions include 10-year on 3 December, 30-year on 8 December, 5-year on 10 December, 20-year on 17 December, 2-year on 24 December, plus bills and liquidity-enhancement auctions. Amounts are announced about one week before the auction. The calendar can change. | clock **not found** on this calendar page | One month. Older monthly pages were **not** opened, so archive length is **not found**. |
| Australia, AOFM | [issuance program update, 26 June 2026](https://www.aofm.gov.au/program/issuance-program) | Treasury bond tenders most weeks in 2026–27. One or two Treasury indexed-bond tenders a month, on Thursdays. Treasury note tender most weeks, at least $25 billion on issue. Weekly details at midday on the preceding Friday. Named syndications: a new May 2038 by 30 September 2026, a 2057 after 30 September 2026 and before 30 June 2027, a December 2038 after 31 December 2026 and before 30 June 2027. | midday Friday for the weekly announcement. Tender bid window **not** on this page. | A results archive was **not** opened. The forthcoming-transactions URL failed to fetch, so the next tender's bid window is **not found**. |
| Canada, Bank of Canada | [auctions hub](https://www.bankofcanada.ca/markets/government-securities-auctions/) and [bond auction schedule](https://www.bankofcanada.ca/markets/government-securities-auctions/calls-for-tenders-and-results/bond-auction-schedule/) | Upcoming nominal bonds on the schedule page: 10-year, auction 10 December 2026, maturity 1 December 2036; 2-year, auction 16 December 2026, maturity 1 February 2029; 30-year, auction 17 December 2026, maturity 1 June 2059. CSV, JSON and XML via the Valet group `AUC_SCHED`. The hub links historical calls for tenders and results. | a bid deadline was **not** in the schedule table that rendered. An auction-timetable PDF is linked and was **not** opened. | The results index is the history path. Its start year was **not** measured. |

### Month-end index extensions

**Not found** as a free public series. No exchange page that rendered publishes the projected duration extension of a named government-bond index.

---

## Closing table

Prices are list or floor prices on 2026-12-07. "Needs a quote" means the page does not support a 2010–2026 dollar total. Confidence is about the vendor row, not about the contract spec. Specs in the cards are High unless the card says a cell failed to render.

| Contract | Best rendered vendor | Earliest date on a rendered page | Grain | Estimated price | Confidence |
|---|---|---|---|---|---|
| Eurex FGBS, FGBM, FGBL, FGBX | Databento `XEUR.EOBI` for depth from 2025. Portara menu for a longer trades file, symbol start not confirmed. | Databento: since 2025. Not 2010. | 1-minute, top of book, full depth, settlement statistics | From $5.00/GB. Study total needs a quote. Portara trades-only $695–$1,095 per symbol if the file fits the band. | Medium |
| Eurex FOAT, FOAM | Same Eurex dataset. Symbols were not named on the Databento futures page. | Since 2025 for the dataset. Symbol inclusion not confirmed. | same | same $5.00/GB floor | Medium |
| Eurex FBTS, FBTM, FBTP | Same as FOAT. | Since 2025 for the dataset. Symbol inclusion not confirmed. | same | same | Medium |
| ICE Long, Medium, Short Gilt `R`, `H`, `G` | Databento `IFLL.IMPACT` | 2018-12-23 | full depth, 1-minute, top of book, settlement | From $10.00/GB, plans from $199/month. Study total needs a quote. | Medium |
| ICE Ultra Long Gilt `U` | Spec is public. Databento names long, medium and short, not ultra, on the blog. | Dataset from 2018-12-23. Symbol inclusion not confirmed. | same, if included | same $10.00/GB floor, if included | Low on vendor inclusion, High on the spec |
| JPX 10-year JGB | J-Quants Premium for daily OHLC. No rendered intraday vendor. | Premium card: up to 20 years. Exact start day not found. | daily OHLC. Intraday not found. | ¥16,500 per month, tax included | Medium for daily, Low for intraday |
| ASX YT and XT | No rendered intraday vendor and no rendered daily-file price | **not found** | **not found** | **not found** | Low |
| MX CGB | MX website CSV for a short daily window. Official history is TMX Datalinx. | CSV up to six months. Longer history not found as a price. | daily | CSV price not stated. Official price not found without a login. | Medium for the free window, Low for a research history |
| ICE Euribor `I` and SONIA `SO3` | Databento `IFLL.IMPACT`. Both symbols are named. | 2018-12-23 | full depth, 1-minute, top of book | From $10.00/GB. Study total needs a quote. | Medium |
| Eurex FEU3 and FST3 | Databento `XEUR.EOBI` is the only rendered intraday dataset. Symbols not named on the marketing page. | Since 2025 for the dataset | depth and bars, if included | From $5.00/GB. Study total needs a quote. | Medium |

## What is still open

- A dollar total for 1-minute bars or top of book, for any of these datasets, from the earliest Databento date through 2026.
- Symbol-level confirmation that FOAT, FOAM, the BTP complex, Ultra Long Gilt, FEU3 and FST3 are inside the Databento datasets.
- Portara first dates and file sizes for each symbol. The menu rendered. The product pages did not.
- Schatz 2025 ADV. The factsheet pair does not reconcile.
- Per-contract Eurex session columns, ICE Euribor city labels, the JGB face-value cell, and the MX timezone word.
- Latest-year ADV for gilts, JGB, ASX, CGB, FOAM, FBTM and the short-rate futures.
- A named-day CTD and futures settlement, so no yield DV01.
- Free long daily settlement files for Eurex, ICE, ASX and JPX. J-Quants Premium is the one priced daily path that rendered. MX gives six months and says it is not official.
- LSEG, Bloomberg, FirstRate, Algoseek, Deutsche Börse MD+S and the ICE data shop list prices.
- Month-end index extension history.
- Auction-result archives measured back to a start year. The forward calendars above did render.
