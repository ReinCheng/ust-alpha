# Sources opened for the G10 data map

Read on 2026-12-07 unless the row gives the document's own date. "Rendered" means the body or the PDF text was read. "Shell" means the response was only a title or a single word. Search snippets that were not followed by a successful open are not listed as sources and were not used as facts in `cards.md`.

No account was created, no terms gate was accepted, and no trial or purchase was started.

## Databento

| URL | Result | What it supported |
|---|---|---|
| https://databento.com/futures | Rendered | Eurex historical from $5.00/GB, since 2025. ICE Europe Financials from $10.00/GB, since 2018. OSE "Coming soon". Named examples FGBL, FGBX, I, SO3, R. No ASX or MX futures dataset on the page. |
| https://databento.com/docs/datasets/xeur-eobi | Rendered | Dataset `XEUR.EOBI`. Schema list. Statistics include settlement, cleared volume, open interest. Hour bands 08:00–17:30, 17:30–22:00 and 01:00–08:00 CET. |
| https://databento.com/docs/datasets/ifll-impact | Rendered | Dataset `IFLL.IMPACT`. Futures at full order depth, options to MBP-10. Settlement official flag. Symbol example for Three Month Euribor. Trading day crosses 00:00 UTC. No start date on this page. |
| https://databento.com/blog/introducing-ice-europe-financials | Rendered. Blog date 2 December 2025. | History begins 2018-12-23. Long, medium and short gilts, Euribor, SONIA, SOFR STIRs, Swapnotes. Plans from $199/month. |
| https://databento.com/docs/venues-and-datasets | Rendered | Confirms `XEUR.EOBI` and `IFLL.IMPACT`. No ASX, JPX or MX bond-futures dataset. |
| https://databento.com/docs/portal/live-data | Rendered | 2026 live licence fees. Eurex personal included with Standard. Eurex commercial €1,817 non-display and €3,074 distribution. ICE Europe Financials $740 per location plus $123 per terminal. These are live fees, not historical usage. |
| https://databento.com/venues | Rendered | Equity and reference venue directory. Not a futures-history source. ASX and TSE appear as cash venues only. |
| https://databento.com/catalog/xeur/XEUR.EOBI | Shell. Body was the word "Databento". | No schema price, no exact start day, no gigabyte count. |
| https://databento.com/catalog/ifll/IFLL.IMPACT | Shell. Same failure. | No schema price and no gigabyte count. |

## Eurex contract specs

| URL | Result | What it supported |
|---|---|---|
| https://www.eurex.com/resource/blob/5161678/f3adab3e23bc3a57a9a70daa3a8e7d48/data/factsheet-fixed-income-futures.pdf | Rendered. Footer June 2026. | EUR 100,000 notional. Ticks and tick values for FGBS, FGBM, FGBL, FGBX, FBTS, FBTM, FBTP, FOAM, FOAT. Delivery and last-trading rules. 2025 volume and ADV, with the Schatz ADV pair left unused because it does not reconcile. Bloomberg codes. |
| https://www.eurex.com/ex-en/markets/int/long-term-interest-rates/fix | Rendered | Aggregate volume comment for 2026. Intraday last prices had no calendar date and were not used. |
| https://www.eurex.com/resource/blob/5019416/8d6381bea25112955a33a8432d365e40/data/factsheet-three-month-EURIBOR-futures-and-options.pdf | Rendered. Footer April 2026. | FEU3: EUR 2,500 × index, tick 0.0025 = EUR 6.25, hours 07:20–22:00 CET, month list, last-trading and EDSP rules, vendor codes. Fee table is an exchange transaction fee. |
| https://www.eurex.com/resource/blob/4150680/85011721bb6e34ffede5fd4fc9e30131/data/factsheet-ESTR-futures-options.pdf | Rendered. Footer April 2026. | FST3: launch 23 January 2023, EUR 2,500 × index, tick EUR 6.25, hours, nine serials plus quarterlies to 25 quarters, LTD and 19:00 CE(S)T close, EDSP at 09:00 CET. FEMP noted so it is not confused with FST3. |

## ICE contract specs

| URL | Result | What it supported |
|---|---|---|
| https://www.ice.com/api/productguide/spec/37650336/pdf | Rendered. PDF date 7 December 2026. | Long Gilt `R`: £100,000, 4% notional coupon, tick 0.01 = £10, three quarterlies, LTD and 11:00 stop, delivery at seller's choice, maturity 8y9m–13y, £1.5 billion minimum. |
| https://www.ice.com/publicdocs/futures/ICE_Medium_Gilt_Future_Factsheet.pdf | Rendered. © 2026, no day. | Medium Gilt `H`: hours 08:00–18:00 London, £100,000, 4%, tick 0.01 = £10, two quarterlies, deliverable 4y to 6y3m. No ADV. |
| https://www.ice.com/api/productguide/spec/37612650/pdf | Rendered. PDF date 7 December 2026. | Short Gilt `G`: 1y6m–3y3m, 3% notional coupon from December 2011, tick 0.01 = £10, two quarterlies. Note that all times are London. |
| https://www.ice.com/api/productguide/spec/37650337/pdf | Rendered. PDF date 7 December 2026. | Ultra Long Gilt `U`: 28–37 years, 4%, tick 0.02 = £20, three quarterlies. |
| https://www.ice.com/products/38527986/three-month-euribor-futures | Rendered | Euribor `I`: €2,500 × index, tick 0.005 = €12.50, month count, LTD 10:00, EDSP rule and the 4.5225 example. Hours table lost city labels. |
| https://www.ice.com/api/productguide/spec/68361266/pdf | Rendered. PDF date 7 December 2026. | SONIA `SO3`: £2,500 × index, front-month tick 0.0025 = £6.25, otherwise 0.005 = £12.50, LTD 18:00 London, accrual dates, rounding. Formula body did not extract. |

## Japan, Australia, Canada exchanges and retail data

| URL | Result | What it supported |
|---|---|---|
| https://www.jpx.co.jp/english/derivatives/products/jgb/jgb-futures/01.html | Rendered. Face-value cell garbled. | 10-year JGB future listed 19 October 1985. Standardised 6%, 10-year. Deliverable window, March cycle, LTD and delivery-date rule. Quote JPY 0.01 per JPY 100. Tick value in yen not confirmed. |
| https://www.jpx.co.jp/english/derivatives/rules/trading-hours/index.html | Rendered. Grid is messy. Timezone word absent. | JGB morning, afternoon and night clocks used in the card. |
| https://jpx-jquants.com/en | Rendered | Free ¥0, Light ¥1,650, Standard ¥3,300, Premium ¥16,500 per month, tax included. Premium card includes futures and options OHLC and up to 20 years. Lower cards do not list futures. Equity minute add-on ¥5,500 is not described as covering futures. |
| https://www.asx.com.au/markets/trade-our-derivatives-market/overview/interest-rate-derivatives/bond-derivatives | Rendered | YT and XT face, coupon, tick, approximate dollar tick, cash-settlement sampling times, two quarter months, July 2025 tick change, session clocks in AEST/AEDT. |
| https://www.m-x.ca/en/markets/interest-rate-derivatives/cgb | Rendered. Timezone word absent. | CGB size, 6% coupon, tick C$10, delivery standard, notice window, LTD rule, hours as printed, 250-contract reporting level. |
| https://www.m-x.ca/en/trading/data/historical | Rendered | Daily summaries: five days on screen, CSV up to six months, CGB in the dropdown. Not the official end-of-day source. Times and sales by email. No dollar price. |

## Portara

| URL | Result | What it supported |
|---|---|---|
| https://portaracqg.com/pricing-tick-level-1-data/ | Rendered | Trades-only, level-1 and second-bar one-off prices, size bands, and the note that pre-2014 ticks are minute resolution. |
| https://portaracqg.com/pricing/ | Shell. Title only, fetched twice. | Minute and daily list prices not used. |
| https://portaracqg.com/faq/ | Shell. Title only. | FAQ prices not used. |

## Calendars, auctions, and FX

| URL | Result | What it supported |
|---|---|---|
| https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html | Rendered. Page stamp 16 December 2026. | Forward Governing Council dates. No statement clock. |
| https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates | Rendered. Updated 21 September 2026. | 2026 and 2027 MPC dates, Bank Rate 4% on the page, MPR months. No announcement clock. Voting workbook linked and not opened. |
| https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm | Rendered | 2026 and 2027 MPM dates. Outlook, summary and minutes release rules. Policy-statement clock not a fixed time on this index. |
| https://www.rba.gov.au/schedules-events/board-meeting-schedules.html | Rendered. Payments-board columns messy. | 2026–2028 Monetary Policy Board date pairs. |
| https://www.rba.gov.au/media-releases/2025/mr-25-02.html | Rendered. Release date 10 February 2025. | 2026 dates and the 2.30 p.m. / 3.30 p.m. clocks. Timezone abbreviation not printed. |
| https://www.bankofcanada.ca/2026/07/bank-canada-publishes-2027-schedule-policy-interest-rate-announcements-other-major-publications/ | Rendered. Release date 27 July 2026. | 2027 dates, reconfirmed September–December 2026 dates, 09:45 ET. |
| https://www.deutsche-finanzagentur.de/en/federal-securities/issuances/issuance-calendar | Rendered up to a jurisdiction notice. Notice not accepted. | Quarterly issuance process, the 8 December 2026 Schatz row, and links to 2026 outlook PDFs and XLSX. |
| https://www.dmo.gov.uk/media/fw0psaes/pr301126.pdf | Rendered. Notice date 30 November 2026. | Q4 2026–27 gilt auction calendar, 10:00 a.m. bidding close, 3:30 p.m. detail announcements, tenders, syndications, one switch. |
| https://www.mof.go.jp/english/policy/jgbs/auction/calendar/2612e.htm | Rendered | December 2026 JGB and bill auction dates. Amounts announced about one week ahead. |
| https://www.aofm.gov.au/program/issuance-program | Rendered. Update date 26 June 2026. | 2026–27 tender pattern, Thursday indexed tenders, midday Friday weekly announcement, three named syndications. |
| https://www.aofm.gov.au/program/forthcoming-transactions | Fetch failed (redirect, then request error). | Not used. The next tender's bid window is not in the cards. |
| https://www.bankofcanada.ca/markets/government-securities-auctions/ | Rendered | Hub for the quarterly bond schedule, historical calls for tenders, and the auction-timetable PDF. The timetable PDF was not opened. |
| https://www.bankofcanada.ca/markets/government-securities-auctions/calls-for-tenders-and-results/bond-auction-schedule/ | Rendered | Three upcoming nominal bond auctions and the Valet `AUC_SCHED` links. |
| https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml | Rendered. Cube date 2026-12-04. | USD 1.0801, JPY 173.95, GBP 0.83413, AUD 1.6444, CAD 1.5412 per euro. Used only to convert tick values. |

## Pages deliberately not used

| Item | Why it is absent |
|---|---|
| LSEG Tick History factsheet, Bloomberg, FirstRate, Algoseek, Deutsche Börse MD+S, ICE data shop, ASX historical-data price page | No price body rendered. Cards say not found rather than quoting a search snippet. |
| Portara product pages for Bund and CGB | Not opened. First dates and file sizes from search indexes were not used. |
| J-Quants API specification page | Not opened. The "since 2008-05-07" line was not used. The homepage prices were used. |
| Month-end index extension files | No public file opened. |
| ECB, BoE, BoJ, RBA and BoC historical decision archives beyond the calendars above | The linked history pages and workbooks were not opened, so archive length is not stated. |
