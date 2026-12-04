> Worker: grok (grok-4.7), run runs/20261127-215031_data-design-multiasset. Design opinion, not evidence; vendor facts spot-checked by Claude in docs/archive/DATA_STRATEGY.md.

I'll verify vendor limits, history depth, and prices against primary pages, then answer each question with citations and a clear recommendation.

Yahoo Finance cannot be the multi-year 1-minute store for this project. One-minute bars are the right default resolution for 5–30 minute Treasury research. What you still need, and only on the contracts you trade, is a one-time trade-tape rollup to 1-minute signed volume, open interest and a real roll calendar, plus the event calendar. Your existing 1-second book is already enough to build the cost model.

The 10–16% “side” figure is an aggregation problem, not evidence that flow is missing. A last trade inside a 1-second bar is a small piece of that second’s volume. CME marks the aggressor on the trade, so summing every print into a minute recovers the flow. Extend the history backward in 1-minute data. Do not widen it sideways into ETF prices.

## 1. Is 1-second or tick data needed?

For a 5–30 minute horizon, no as a default, and yes in three narrow places.

| Use | Minimum that is honest | What 1-minute bars throw away |
|---|---|---|
| (a) Feature construction | 1-minute OHLCV for every conditioner. On the traded UST futures only: 1-minute signed volume, trade count, VWAP, and a 1-minute BBO snapshot (bid, ask, sizes). Daily open interest and settlement. | Sub-minute book imbalance and queue. Those are the signals that already died at roughly a 0.57 bps-of-price cross. Also the path of the spread inside the minute. |
| (b) Labels | 1-minute is enough if the clock is defined. Decision at minute \(t\) close. Fill at \(t{+}1\) open or at a VWAP you computed from prints. Label is the return from \(t{+}1\) to \(t{+}1{+}h\). | Nothing important for a 15-minute return, provided the event minute is not inside the feature window. A bar stamped 08:30 that contains the CPI print is look-ahead if you treat it as “pre-release.” |
| (c) Costs and fills | Not a tick archive. A cost schedule by product and time of day, estimated once from the 1-second BBO you already have (2025-08-01 to 2026-11-20, 07:00–17:00 ET). Add a separate, much wider spread for the release minute and the auction minute. | The quote in the second you would actually have been hit. A minute-end BBO on a CPI day is the calm quote after the hole, so it understates cost. |
| (d) Event windows | 1-minute for the shape: pre-8:30 drift, the auction concession into 13:00 ET, the 15:00 futures settlement, the 16:00 index strike. 1-second only for the release minute and the auction minute, and only if the strategy trades the impulse rather than the surrounding half hour. | The first 1–30 seconds, which is where the jump and the spread blowout sit. That is an execution question. It is not required to test a 5–30 minute hypothesis. |

**Cheap middle ground.** This is the right stack:

- 1-minute OHLCV everywhere, full electronic session, raw contracts.
- 1-minute signed volume on ZT, Z3N, ZF, ZN, TN, ZB, UB only, built by summing the trade tape (`side` × size), then discarding the tape.
- 1-minute BBO on those same eight roots (Databento `bbo-1m` is a subsampled top of book plus last sale, not every quote).
- Keep the 1-second BBO you already paid for. Use it to tabulate spread and depth by minute-of-day and by event type. Do not buy five more years of 1-second data for ES, oil, ETFs, or crypto.

Empty intervals are omitted on Databento OHLCV, so “no bar” means no trade, not a zero return. Forward-fill the mid only with an explicit staleness limit.

**What fails if the whole project drops to 1-minute OHLCV with no tape.** You lose the two effects the literature actually supports at this horizon: post-news aggressor flow, and flow when depth is thin. Unsigned volume cannot tell those apart from two-way noise. You also cannot tell a roll gap from a return unless you keep individual expiries.

**On the 0.57 bps.** Near a futures price of 110, one ZN tick (\(1/2\) of \(1/32\)) is about 1.4 bps of price. One ZT tick is about 0.35 bps. One ZB/UB tick (\(1/32\)) is about 2.5 bps near 120. So 0.57 bps of price sits between a 2-year tick and a 10-year tick. It is large enough to kill book-imbalance signals and small enough that a real auction or payroll move can still pay for a cross. The cost has to be per contract. A single bps number applied to WN and to TU will green-light the wrong book.

CME 3-year specs, verified on the CME page: Globex code `Z3N`, face $200,000, tick \(1/8\) of \(1/32\) = $7.8125. [3-Year T-Note specs](https://www.cmegroup.com/markets/interest-rates/us-treasury/3-year-us-treasury-note.contractSpecs.html) — verified on page. The other tick sizes are the long-standing CBOT schedule — memory, stable, but confirm in `definition` rather than hard-coding.

**Clock correction.** CME Treasury daily settlement is 13:59:30–14:00:00 Chicago time, which is 15:00 ET. [CME settlement times](https://www.cmegroup.com/market-data/settlements/settlements-details.html) — verified on page. Bloomberg moved the strike time on its USD fixed-income indices from 15:00 ET to 16:00 ET on 14 January 2021. NY Fed, [Treasury Trading at the Close](https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/) — verified on page. Those are two different events. Month-end research that marks everything at 16:00 will mix the futures settlement with the index strike.

`TWE` is not a live CME contract. The live curve is `ZT` (TU), `Z3N` (3Y), `ZF` (FV), `ZN` (TY), `TN`, `ZB` (US), `UB` (WN).

## 2. Yahoo Finance

Usable as a scratchpad. Not usable as the directory.

**History, as Yahoo and yfinance actually enforce it**

| Interval | What you can get | Tag |
|---|---|---|
| 1s | Not a Yahoo interval. | User-measured, and consistent with the yfinance interval list. |
| 1m | About the last 30 days, and only about 7–8 days per request. | User-measured (~8 days). Same rule in [yfinance issue #356](https://github.com/ranaroussi/yfinance/issues/356) (7 days inside ~30). Verified on the issue page. |
| 2m, 5m, 15m, 30m, 90m | Last 60 days. The current docstring says “Intraday data cannot extend last 60 days.” 30m is fetched as 15m and resampled. | Verified on [yfinance.download](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html). 5m error text “must be within the last 60 days” in [issue #1120](https://github.com/ranaroussi/yfinance/issues/1120). |
| 60m, 1h | About 730 days has been Yahoo’s behavior for years. | The current official docstring does **not** state 730 days. It is in a long-standing community summary of the Yahoo chart API ([Stack Overflow](https://stackoverflow.com/questions/76605981/can-not-download-6-months-tsla-with-interval-of-1-minute-in-yfinance)). Confirm with one call before you depend on it. |
| 1d, 1wk, 1mo | Deep daily history. | Verified as a valid interval; depth is per symbol. |

**Quality, symbol by symbol**

- `auto_adjust=True` is now the yfinance default. [README](https://github.com/ranaroussi/yfinance/blob/main/README.md) — verified. Adjusted OHLC is what you want for a total-return ETF study and what you do not want as a substitute for an unadjusted futures price. `TMF` and `TBT` are daily-reset leveraged products. Their adjusted close is not a Treasury return.
- `ZN=F`, `ES=F`, `CL=F` are opaque front-month stitches. No published roll rule, no open interest, unreliable volume, no aggressor, no bid/ask. They will not match your Databento `ZN` series across rolls.
- `^TNX` is the Cboe 10-year yield index, scaled by 10 (45.2 means 4.52%), not the Treasury par yield and not tradable. Daily research yields should be FRED `DGS10` or a Bloomberg `GT10 Govt`. Memory of the `^TNX` scale; the symbol’s existence on Yahoo is common knowledge, not re-fetched this session.
- `^MOVE` is the ICE BofA MOVE index. ICE sells it as a licensed series, daily and intraday, history since 1996. [ICE developer catalog](https://developer.ice.com/fixed-income-data-services/catalog/ice-data-indices-move-index) — verified. Yahoo’s series has no volume and is not a research feed. A third-party page shows a daily-like OHLC ([stocknear](https://stocknear.com/index/%5EMOVE/history)); do not treat that as the ICE print.
- `DX-Y.NYB` is a Yahoo copy of the ICE dollar index, not the ICE feed and not the `DX` future.
- Missing minutes, stale last prices on thin ETFs (`GOVZ`, `ZROZ`), and session mix-ups (regular vs extended) are normal. There is no exchange-grade correction process.

**Terms and rate limits**

yfinance states it is not affiliated with Yahoo, is for research and education, and that “the Yahoo finance API is intended for personal use only,” and it points at Yahoo’s terms. [yfinance README](https://github.com/ranaroussi/yfinance/blob/main/README.md) — verified. There is no official public Finance API (retired in 2017 — memory, consistent with the README’s framing). Rate limits are not documented; the practical failure is HTTP 429. A secondary write-up of the Yahoo terms quotes a ban on automated collection and on building a database that competes with Yahoo ([hproxy](https://hproxy.com/blog/proxies-for-yahoo-finance)). I did not re-open the legal HTML this session, so that sentence is secondary. Practical consequence: a personal notebook is how people use it; a repository you might publish, share, or refresh forever will break, and shipping the bars would be a redistribution problem.

**The role it can have**

- Daily bars for a quick look at ETF splits, dividends, and whether a series is even alive.
- A 60-day 5-minute prototype that is thrown away.
- Optionally, a forward capture of 1-minute bars from today, if you accept that it can stop any morning and that those bars stay inside a private store.

**What fails if you rely on it.** You cannot build a five-year panel, so you cannot hold out CPI, NFP, FOMC, or auctions (about 8–12 events a year; your current 16 months is already too short). You cannot align futures rolls, you cannot sign the flow, you cannot audit a print, and any result is non-reproducible the day Yahoo changes a symbol. `TLT`/`IEI`/`GOVZ` also do not answer the question your Databento `ZN` tape is for.

## 3. Sources for multi-year 1-minute data

Prices move. Anything marked secondary was read from a page that claims to have transcribed the vendor, not from the vendor’s rendered price table itself. Databento’s live price table is JavaScript; the per-GB rates for `GLBX.MDP3` did not come through. **Do not apply the OPRA per-GB rates to CME.** Run `metadata.get_cost` and believe that number.

### Databento (you already have the account)

| Fact | Detail | Tag |
|---|---|---|
| CME | Dataset `GLBX.MDP3`. Futures and options from June 2010. Full order detail from May 2017. Schemas include `ohlcv-1m`, `ohlcv-1s`, `trades` (with side), `bbo-1m`, `bbo-1s`, `tbbo`, `mbp-1`, `definition`, `statistics`. | [GLBX docs](https://databento.com/docs/venues-and-datasets/glbx-mdp3) — verified. |
| Billing | Usage-based historical is $/uncompressed GB, no monthly fee, historical only. New accounts get $125, expiring in 6 months. Batch download is billed once and re-downloadable for 30 days. CSV costs the same as binary. | [Pricing](https://databento.com/pricing), [credits FAQ](https://databento.com/docs/faqs/usage-pricing-and-data-credits) — verified. |
| CME plans | Standard $199/mo from 22 Jun 2026 (was $179). Plus $1,750/mo. Unlimited $4,500/mo. Live data requires a plan. | [Pricing-update blog](https://databento.com/blog/updates-to-subscription-pricing) — verified. |
| What Standard includes | Third-party transcriptions of the pricing page: 16+ years of L0 (OHLCV, definition, statistics, status), about 1 year of L1, about 1 month of L2/L3, then pay per GB. | [APIs.io transcription, 2026-10-28](https://apis.io/plans/databento/databento-plans-pricing/), [stockmarketstack](https://stockmarketstack.com/tools/databento) — secondary. Confirm in the portal. |
| OHLCV convention | `ts_event` is the start of the bar. No print if no trade. | [OHLCV schema](https://databento.com/docs/schemas-and-data-formats/ohlcv) — verified. |
| `bbo-1m` | Last bid, ask, and sale on a 1-minute clock. Derived from MBP-1. This is the cheap depth feature. | [BBO blog](https://databento.com/blog/bbo-schemas) — verified. |
| Equities | `EQUS.MINI`: composite trades, BBO, OHLCV, no exchange fees. History from **28 Mar 2023 only**. Too short for the 5-year store. | [Launch blog](https://databento.com/blog/databento-us-equities-mini-now-available) — verified. |
| Eurex | `XEUR.EOBI` (Bund, Bobl, Schatz, BTP). History from **10 Mar 2025 only**. Usage “starting at $5/GB.” Plans from $199/mo. Useless for a 5-year Bund study. | [Eurex blog](https://databento.com/blog/eurex-now-available) — verified. |
| ICE | `IFEU.IMPACT`, `NDEX.IMPACT` historical from 23 Dec 2018 (2024 blog). `IFLL.IMPACT` is the financials feed (Gilts, SONIA) and is a separate dataset; I did not verify its start date. Unlimited-tier license fees on the 2026 price list are $2,500/mo for several ICE venues. | [ICE blog](https://databento.com/blog/ice-futures-market-data), [venues](https://databento.com/docs/venues-and-datasets), [price blog](https://databento.com/blog/updates-to-subscription-pricing) — verified. |
| VIX futures | `XCBF.PITCH` from 4 Nov 2018. Usage “starting at $27/GB.” This is VX, not the VIX index. | [CFE blog](https://databento.com/blog/introducing-cboe-futures-exchange-cfe) — verified. |
| Not on the venue list I pulled | Spot FX, cash Treasuries, JGB (OSE), MOVE, a long VIX **index** history. | [Venues](https://databento.com/docs/venues-and-datasets) — verified as far as that list goes. |

Size, so the quote has a scale. A DBN OHLCV record is on the order of a few dozen bytes — memory of the layout. Ten years of 1-minute bars, full Globex day, one liquid root, all outright expiries, is a few hundred MB. The trade tape for `ZN` is one to two orders of magnitude larger. Quote `trades` before you request it. Aggregate to 1-minute signed volume immediately and do not keep the tape unless the quote is trivial.

### Massive (formerly Polygon.io)

Current docs live at massive.com.

| Product | Price and depth | Tag |
|---|---|---|
| Stocks minute flat files | Starter $29/mo, 5 years. Developer $79/mo, 10 years, trades included, quotes not included. Advanced $199/mo, all history back to 10 Sep 2003, trades and NBBO. Window is rolling from the request date. | [Minute flat files](https://massive.com/docs/flat-files/stocks/minute-aggregates), [how much history](https://massive.com/knowledge-base/article/how-much-historical-stock-data-does-massive-have) — verified. |
| Futures (CME, CBOT, NYMEX, COMEX) | Starter $29/mo, 2 years, minute and second aggs, no trades. Developer $79/mo, 5 years, plus trades and top of book. Advanced $199/mo, “7+ years,” real-time, depth. Archive starts **3 Apr 2017**. Individual plans are non-professional. | [Futures pricing](https://www.massive.com/pricing?product=futures), [history table](https://massive.com/knowledge-base/article/how-much-historical-stock-data-does-massive-have) — verified. |
| FX | Aggregates from 25 Sep 2009. Starter reaches all history. I did not capture the currencies-tab dollar price. | Same history article — verified on coverage, not on the FX dollar price. |
| Crypto | From 1 Nov 2013. Starter reaches all history. Dollar price not captured. | Same article — verified on coverage. |
| Indices | From **14 Feb 2023** only. VIX, SPX, DJI, RUT are not on the free indices tier. | Same article, plus the linked VIX note — verified. |
| License | Individual-use on the futures plans I opened. Redistribution of a research repo would need the business tier. Download while subscribed; the window moves forward every day. | Pricing page — verified for “individual use / non-pros.” |

Massive futures overlap your Databento account and stop in 2017, with no aggressor advantage over `GLBX.MDP3`. Use Databento for futures. Massive Developer is the sensible US ETF/equity minute archive if you want SIP bars from a real feed without a one-time bulk buy.

### FirstRate Data

The product that matches this project is the “130 most active futures” bundle: 1-minute, 5-minute, 30-minute, 1-hour, daily; continuous and **individual contracts**; from about Jan 2007/2008 through the present; CME, ICE, Eurex. Zero-volume minutes omitted. Timestamps US Eastern, bar start. Three continuous versions (unadjusted, absolute-adjusted, ratio-adjusted), rolled at midnight ET. Updates $59.95/mo after one free month. [Bundle page](https://firstratedata.com/b/29/) and [readme](https://firstratedata.com/_readme/futures.txt) — verified. The page did not show the one-time dollar price in text (button only). A Nov 2026 third-party guide lists “Stocks Complete” at $499.95 — [marketparquet](https://marketparquet.com/guides/historical-intraday-data-providers) — secondary, and that is the stock bundle, not futures.

License: perpetual, internal use, derivative research may be published, raw bars may not be redistributed. [License](https://firstratedata.com/about/license) — verified.

Use their **individual contracts**, never the midnight continuous. A midnight roll is not the Treasury liquidity roll, and a ratio adjustment corrupts anything you later turn into a yield. No bid/ask and no aggressor. This is the cheap 2008–2017 backfill for Bund (`FGBL`), Gilt (their ticker `G`), and the CME curve if a Databento `ohlcv-1m` quote is somehow ugly. It cannot build signed flow.

VX specifically: 1-minute from 5 Aug 2008, then $99.95/year for updates. [VX page](https://firstratedata.com/i/futures/VX) — verified.

### Kibot

| Item | Price | Tag |
|---|---|---|
| ES 1-minute, full history on file | $110 one-time | [Homepage](https://www.kibot.com/) — verified. |
| SPY+QQQ 1-minute, full history | $125 | Same — verified. |
| All-ETF 10-second package (includes 1-minute) | $1,580, history since 2009 | [ETF page](https://www.kibot.com/historical-data/all-etfs-10-second-intraday-data.html) — verified. |
| All intraday + daily, stocks/ETFs/futures/FX/indexes | $2,400, “one year of download access” | [Buy page](https://www.kibot.com/buy.html) — verified. |
| Premium subscription | $139/mo, and only **4 years** of minute history | Same — verified. |

The homepage also says one payment and the files are yours. Read the license before buying: ownership of the CSV you downloaded, versus the right to re-download, are different sentences on that site. No order book. Fine as a cheap ES/SPY check, not as the Treasury tape.

### Dukascopy

Free `.bi5` tick files, bid and ask, from their own datafeed. URL pattern `https://datafeed.dukascopy.com/datafeed/{SYMBOL}/{YEAR}/{MONTH}/{DAY}/{HOUR}h_ticks.bi5`. [Format write-up](https://www.pythontutorials.net/blog/decompress-and-read-dukascopy-bi5-tick-files/) — secondary, but the host is Dukascopy’s. This is a broker book, not primary FX. Good enough for a 1-minute EURUSD/USDJPY return and for a narrow study of the 16:00 window. It is not a license to republish, and it is not the WM fix.

### Tiingo

Power is $30/mo on a 15 Oct 2026 transcription of tiingo.com/about/pricing (free tier 50 requests/hour). [AlgoData Index](https://algodataindex.com/vendors/tiingo/) — secondary. Official docs show an intraday endpoint and a newer “24x5 consolidated” feed; they do not state a multi-year start date on the page I opened. [Tiingo docs](https://www.tiingo.com/documentation/equity-realtime-stock-data) — verified that the endpoint exists. The older IEX feed is one venue. Not the archive.

### Alpaca

Historical bars endpoint supports `1Min` through daily, feeds `sip`, `iex`, `boats`, `otc`. [Alpaca bars](https://docs.alpaca.markets/us/reference/stockbars) — verified. A May 2026 secondary page says Basic is 200 requests/min on IEX, and Algo Trader Plus is $99/mo for SIP at 10,000 requests/min ([AI Fin Hub](https://aifinhub.io/articles/alpaca-api-rate-limits/)). Another guide says free history back to 2016 excluding the latest 15 minutes ([marketparquet](https://marketparquet.com/guides/historical-intraday-data-providers)) — secondary. Useful if you already trade there. Not the research archive.

### IBKR

Historical bars of 30 seconds or less older than six months are unavailable. Expired futures older than two years after expiry are unavailable. Pacing on small bars is 60 requests per 10 minutes; 1-minute and larger have had the hard cap lifted but heavy use is throttled. [IBKR limitations](https://www.interactivebrokers.com/docs/tws-api/doc/md/market-data-limitations) and [TWS historical limitations](https://interactivebrokers.github.io/tws-api/historical_limitations.html) — verified. IB is explicit that it is not a market-data vendor. Redistribution is not allowed — memory of the market-data agreement. Use it to spot-check a contract, not to fill the lake. You cannot rebuild a clean pre-2024 expired-Treasury panel from it.

### Cboe, MOVE, FRED, Treasury, CFTC

| Source | What you get | What you do not | Tag |
|---|---|---|---|
| Cboe VIX daily CSV | Daily OHLC, 1990–present. `https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv`. Also VVIX, VIX9D, OVX, GVZ. | Intraday VIX. That is DataShop, quote-only; no public price. | [Cboe historical page](https://www.cboe.com/tradable-products/vix/vix-historical-data/) — verified. Disclaimer: furnished without a guarantee. |
| ICE MOVE | Licensed. Daily and intraday. Since 1996. | A free research-grade print. | [ICE catalog](https://developer.ice.com/fixed-income-data-services/catalog/ice-data-indices-move-index) — verified. Price: not published. |
| FRED / ALFRED | Free API key. Daily constant-maturity yields, TIPS, breakevens. ALFRED vintages via `realtime_start` / vintage dates. | Anything intraday. | [fredapi docs](https://github.com/mortada/fredapi) describe the vintage model — verified. Series such as `DGS2`, `DGS10`, `T10YIE`, `DFII10` — memory of the IDs; they are stable. |
| Treasury Fiscal Data | Auctions from 15 Nov 1979. Upcoming auctions only from 8 Mar 2024. No API key. Public domain. Base `https://api.fiscaldata.treasury.gov/services/api/fiscal_service/`. | Intraday prices. When-issued tick history. | [Auctions dataset](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/), [upcoming](https://fiscaldata.treasury.gov/datasets/upcoming-auctions/) — verified. Confirm field names in the data dictionary before coding; you want auction time, term, high yield, bid-to-cover, and accepted amounts by bidder class. |
| CFTC COT | Weekly, free, dealer vs asset manager vs leveraged funds. | A 5–30 minute feature. The Tuesday 15:30 ET release is an event. | Memory of the report schedule. Index: [cftc.gov](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm) — not re-fetched this session. |

### Bloomberg (the seat you already pay for)

Uniquely good for, and not worth buying elsewhere if the seat can export it: OTR CUSIP and when-issued history, CTD and conversion factor, futures basis net of carry, index duration and month-end weights, `ECO` consensus and surprise as of the morning of the release, `GT` par yields, swap spreads, and a daily MOVE close.

The Terminal agreement is a display license. Limited export for the seat-holder’s own analysis is normal use. Warehousing the terminal into a shared or published database is a different product (Data License) and is priced like one. I am not quoting your order form — memory of the standard agreement. Read it before a bulk `BLPAPI` pull. One justified pull: the macro surprise history and a CTD/conversion-factor table. Do not use Excel to download 1-minute bars you can buy properly.

### Minimal stack vs full stack

**Minimal (do this, and stop).**

1. Databento `GLBX.MDP3`, usage-based, after a cost quote: `ohlcv-1m` + `definition` + `statistics` for `ZT Z3N ZF ZN TN ZB UB ES NQ CL GC 6E 6J SR3`, individual outrights, full session, back to 2016 or 2018. `trades` only for the seven Treasury roots, rolled up to 1-minute signed volume, then dropped.
2. Keep your existing 1-second BBO. Build a spread-by-time-of-day table from it.
3. Free: FRED/ALFRED daily curve, Treasury auction API, Cboe VIX daily, CFTC COT.
4. Bloomberg, one pull: ECO surprises and CTD/conversion factors.
5. Dukascopy 1-minute `EURUSD` and `USDJPY` only if you want spot as well as `6E`/`6J`.

That is a few hundred dollars if the quote looks like normal CME bar pricing, dominated by the `ZN`/`ZB`/`UB` trade tape. If `trades` quotes high, buy `trades` for `ZN` only and use unsigned 1-minute volume elsewhere.

**Full (only after a baseline event strategy shows a pulse on the minimal panel).**

- Massive Stocks Developer, $79/mo, long enough to download 10 years of minute bars for the ETF list, then cancel. Or FirstRate ETF bundle if you want a perpetual file and the checkout price is sane.
- FirstRate futures bundle as the 2008–2017 backfill for Bund, Bobl, Schatz, Gilt, and any CME root whose Databento quote you skipped. Store individual contracts.
- Databento `XCBF.PITCH` `ohlcv-1m` for `VX`, or the FirstRate VX file from 2008.
- ICE `IFLL` only if a portal quote for Gilt `ohlcv-1m` from 2018 is small. Otherwise FirstRate.
- Do not subscribe to Eurex on Databento for history. It starts in March 2025.
- Skip Kibot’s $2,400 bundle, Tiingo, and an IBKR harvest.

## 4. Feature universe

Fifty series, grouped by the job they do. “Resolution” is what the hypothesis needs, not what the vendor’s finest file is.

| Role | Series | Source and symbol | Resolution | Hypothesis for UST |
|---|---|---|---|---|
| Direct, trade these | 2y `ZT`, 3y `Z3N`, 5y `ZF`, 10y `ZN`, ultra 10y `TN`, classic bond `ZB`, ultra `UB` | Databento `GLBX.MDP3` | 1-minute OHLCV + signed volume + daily OI | The outright, the curve, the fly, and the flow. Front contract by your own OI rule. |
| Curve points, slow | Par yields 2s/5s/10s/30s, TIPS, breakevens | FRED `DGS2 DGS5 DGS10 DGS30 DFII10 T10YIE`; Bloomberg `GT` if you need intraday yield | Daily; PIT via ALFRED where revised | Level and slope regime. Not a 15-minute signal. |
| STIR | 3-month SOFR `SR3`, Fed Funds `ZQ` | Databento GLBX | 1-minute on `SR3` front and the first three quarterly; daily OI | Policy-path shock. Leads the 2y on payrolls and FOMC. `ZQ` is the meeting-date instrument. |
| Global rates | Bund `FGBL`, Bobl `FGBM`, Schatz `FGBS` | FirstRate individual contracts for history; Databento `XEUR.EOBI` only after Mar 2025 | 1-minute during Europe hours | Europe leads the US open. A lagged Bund return after the US cash open is mostly gone; the overnight Bund move is the feature. |
| Global rates | Long gilt | FirstRate `G` (confirm ICE code) | 1-minute | Same, smaller. |
| Global rates | 10y JGB | Not on Databento. Bloomberg or a JPX file. Skip rather than scrape. | Daily is enough at first | Asia risk and BOJ days. Intraday JGB is a later project. |
| Equities, beta | `ES`, `NQ`, `RTY`/`YM` optional | Databento GLBX, same pull | 1-minute | Contemporaneous risk beta. A lagged ES return as a standalone 15-minute forecast is a weak effect in this decade. Use ES as a conditioner and as a hedge, and test the residual. |
| Equities, cash proxy | `SPY`, `QQQ`, `IWM` | Massive minute, later | 1-minute only for the 16:00 window | Cash-session and ETF-flow residue after ES is included. Redundant with ES for the open-to-15:00 beta. |
| Oil | `CL` (WTI). Brent only if you study European hours. | Databento GLBX | 1-minute | Inflation and growth impulse into breakevens and the long end. |
| Gold | `GC` | Databento GLBX | 5-minute or 1-minute | Real-rate / risk-off conditioner. Slow. |
| FX | `6E`, `6J` | Databento GLBX | 1-minute | Dollar and Japan-rates channel. Same-clock as Treasuries, which spot is not. |
| FX spot | `EURUSD`, `USDJPY` | Dukascopy, 1-minute | 1-minute around 15:30–16:30 only | WM 16:00 fix spillover. Do not build a second full FX lake. |
| Dollar index | ICE `DX` future, or a 6E/6J basket | ICE `IFUS` if the quote is small; else the basket | 1-minute | One dollar factor, not both DXY and the basket. |
| Credit | `HYG`, `LQD`, `EMB` optional | Massive minute when you buy it | 1-minute in US hours | Risk-on / credit-impulse conditioner. HYG often lags ES; test it only as a residual. |
| Credit futures | CFE `IBHY`, `IBIG` | Databento `XCBF.PITCH` from Nov 2018 | Daily or 5-minute | Cleaner than the ETF if the history is long enough. Check liquidity before using 1-minute. |
| Vol, equities | VIX index daily; `VX` front future | Cboe CSV; Databento or FirstRate for `VX` | Daily VIX; 5-minute VX | Regime. VIX level buckets the Treasury beta to ES. Intraday VIX index is not worth DataShop until the regime split works on the daily close. |
| Vol, rates | MOVE daily; CME CVOL only if it is cheaply in `statistics` | Bloomberg daily MOVE, or ICE if you license it | Daily | Rates-vol regime. 1-minute MOVE will not change a 15-minute UST model. |
| Inflation | 5y and 10y breakeven (FRED daily); `TIP` vs `IEF` only as a noisy intraday proxy | FRED; Massive later for the ETF pair | Daily truth; 1-minute ETF only as a diagnostic | Oil and breakevens into the long end. The ETF pair is a bad breakeven. |
| Crypto | CME `BTC` future, already on GLBX. Skip spot at first. | Databento, same pull, 5-minute | 5-minute | Risk regime on a few historic weekends and CPI days. Not a core factor. Binance spot is free if you ever need it; it is a lower priority than SR3. |
| Treasury ETFs | Keep **one** long price: `TLT`. Volume and shares outstanding for `IEF`, `IEI`, `SHY`, `GOVT`, `TIP`. | Massive, not Yahoo, when you get there | 1-minute volume; daily shares | See the redundancy note below. |
| Convexity / retail | `GOVZ` or `ZROZ` (pick one), `TMF`, `TBT` | Massive | 1-minute volume, raw not adjusted | Levered-ETF rebalance into the close on large-down days. Price return is not a rates factor. |
| Positioning | CFTC COT, Treasury futures and 10y cash equivalent if you use the newer disaggregated reports | CFTC weekly | Weekly, lagged to the release | Regime and the Tuesday release event. Stale by Wednesday morning. |
| Dealer balance sheet | Primary-dealer positions, NY Fed | NY Fed weekly PDF/CSV | Weekly | Inventory regime behind “flow when the book is full.” Memory of the report; confirm the current file layout. |
| Auctions | Nominal and TIPS schedule, high yield, bid-to-cover, bidder mix | Fiscal Data API plus Bloomberg WI if you export it | Event, second-stamped at 13:00 ET | Inverted-V: concession into the auction, reversal after. WI–futures basis is the part Yahoo cannot see. |
| Macro calendar | Consensus, actual, release time, revision | Bloomberg `ECO`, one pull | Event | Pre-release drift and post-print signed flow. FRED is the actual after revision, which is the wrong object. |
| Index event | Month-end flag, 15:00 ET settlement, 16:00 ET strike, plus the 14 Jan 2021 break | Calendar you build | Flags | Two flows, not one. Weights from Bloomberg index duration if you export them. |

**ETFs versus futures.** `TLT` is not `ZN` and it is not even `UB`. It is a coupon basket, duration in the high teens, pays a dividend, and trades a cash session. `IEF` is not `ZN`. `IEI` is not `ZF`. `SHY` is not `ZT`. `GOVT` is a curve average. `GOVZ`/`ZROZ`/`EDV` are strips, longer than the ultra bond. `TBT`/`TMF` are path-dependent.

Use an ETF when the hypothesis is about the ETF: creation/redemption (daily shares outstanding), the 16:00 cash print, retail volume, or the levered rebalance. `TLT` options open interest is a conditioner the future does not have; Massive’s own example recently showed on the order of 14 million `TLT` contracts of open interest ([their OI post](https://massive.com/blog/historical-open-interest-expands-massives-options-data/)) — verified as their illustration, not as your series. Do not use an ETF total return as the label for a futures trade.

## 5. Repository layout

One canonical panel, many vendors behind it. The vendor is an attribute of the bronze file, never of a feature name.

**Bronze / silver / gold**

- `bronze/` is immutable, as the vendor shipped it, checksummed, with the request id and the cost. Partition `asset_class/source/schema/symbol/date=YYYY-MM-DD`. Never rewrite.
- `silver/` is canonical columns only: `ts_utc` (bar start, UTC), `canonical_id`, `open high low close`, `vwap`, `volume`, `buy_volume`, `sell_volume`, `n_trades`, `bid`, `ask`, `bid_sz`, `ask_sz`, `open_interest`, `settle`, `source`, `schema_version`. Nulls stay null. No forward fill here.
- `gold/panel_1m/` is one row per `(ts_utc, canonical_id)` for the research universe, partitioned by month. A separate `gold/events/` and `gold/features/` sit on top.

**As-of join.** Decision clock is America/New_York, stored as UTC. For a decision at time \(t\), the feature is the last silver row with `ts_available <= t` and `t - ts_available <= max_stale` (1 minute for a traded future, 15 minutes for a thin ETF, 1 day plus the publication lag for FRED). No backward fill. No joining two sessions on a calendar date. Europe bars stay on their own timestamps so a 03:00 ET Bund return can explain the 08:00 ET Treasury open.

**Symbol master.** `canonical_id` like `cme.zn`, `cme.es`, `eurex.fgbl`, `arcx.tlt`, `fred.dgs10`. A vendor map (`databento: ZN.FUT`, `firstrate: ZN`, `yahoo: ZN=F`) is config. The master holds multiplier, tick size, currency, calendar id, and the roll rule id. Rolls are a table you compute from silver open interest and volume, with the switch date frozen once published. Databento’s `.c.0` / `.v.0` continuous symbols are a convenience for a quote, not a stored series.

**Corporate actions.** Futures: store unadjusted contract prices only. Adjustments live in a view. ETFs: store raw and a split-dividend adjusted version in different columns. Levered ETFs never go through the adjusted column into a rates feature.

**Calendars.** One table per venue (CME Globex, NYSE cash, LSE, Eurex, OSE) with open, close, halt, early close, and the maintenance hour (CME 17:00–18:00 ET). Settlement time and index-strike time are columns on the US rates calendar, and they differ. Macro releases and auctions are events with a timestamp and a vintage, not holidays.

**Macro vintages.** ALFRED `realtime_start` is the availability time. Bloomberg consensus is stored as `(release_id, asof_ts, consensus, actual_first_print)`. Never overwrite the first print with a revision.

**Feature store.** Name features `namespace.name`, with a contract: inputs, decision timestamp, max staleness, and the code version. A feature that uses the 08:30 bar to predict a post-08:30 return is rejected by a unit test that shifts one CPI timestamp by one minute. Labels live in a different namespace from features so a join cannot silently use the same bar.

**Vendor swap.** A small adapter (`get_bars(canonical_id, start, end, schema)`) returns the silver schema. Yahoo versus Databento versus Massive is a YAML change for a given `canonical_id` and date range. Features call `canonical_id` only. That is what makes “Yahoo now, Databento later” a config change. It is also why starting in Yahoo is still a bad idea: the history is not there, so the config change does not backfill the past.

**Session scope.** Ingest the full Globex session. Your current 07:00–17:00 ET cut drops the overnight return, which is the channel through which Bund, gilt, and USDJPY actually reach the US open. You can still restrict labels to 08:00–16:00 ET.

## 6. Disagreements, and the first step

1. **Yahoo cannot carry this repository.** The history cap is 30–60 days for the intervals you would trade on. The symbols you named (`ZN=F`, `^TNX`, `^MOVE`, `TLT`) are either the wrong instrument or an unlicensed, un-audited copy. Daily Yahoo is a toy. It is not a research directory.
2. **“No need for 1-second” is right for the label and wrong for the flow feature.** The robust 5–30 minute effects you already cited are flow, inventory, and the clock. Unsigned 1-minute ETF bars contain none of the first two. The 10–16% side coverage is what you get when you keep the last trade in a second instead of summing the tape. Fix the aggregation. Do not buy a tick lake, and do not throw the tape away.
3. **Sixteen months cannot hold out an event strategy, and 07:00–17:00 ET is the wrong cut.** CPI/NFP/FOMC/auctions need several cycles, which means 2018 or earlier. The information from Europe arrives before 07:00 ET. Extend `ZN` backward over the full session before you add `GOVZ`.
4. **Treasury ETFs are a different trade.** Using `TLT` or `IEI` as the curve duplicates duration you already have in `UB` and `ZN`, adds dividends and NAV noise, and will not match futures PnL after the 0.57 bp cost. Keep ETFs for shares outstanding, 16:00 volume, and `TMF`/`TBT` rebalance. Keep futures for the label.
5. **Breadth will manufacture lead-lags.** At 5–30 minutes, ES, USDJPY, and oil mostly move with Treasuries, not ahead of them, once you are past the millisecond lag. A 60-name panel of lagged returns will look good in sample and fail the same way the microstructure pod failed. Condition on the contemporaneous factor. Spend the degrees of freedom on the auction, the release, the two month-end clocks, and signed Treasury flow when the book is thin.

**First step.** In the Databento portal, price one batch and buy it only if the number is boring: `GLBX.MDP3`, `ohlcv-1m` + `definition` + `statistics`, parent outrights `ZT, Z3N, ZF, ZN, TN, ZB, UB, ES, 6J, 6E, CL, SR3`, 2018-01-01 through today, full session. Price `trades` for `ZN` alone for the same window. If that second number is acceptable, add `ZF`, `ZB`, and `UB`. Aggregate trades to 1-minute buy volume, sell volume, and VWAP in the download job. From the 1-second BBO you already have, write a static table of median half-spread by contract and by minute of day, with a separate row for 08:30 and 13:00. Then measure three baselines on the longer history, with the cost table turned on: auction inverted-V, the hour before 08:30 on CPI/NFP days, and month-end behavior at 15:00 ET versus 16:00 ET. If those three are flat after cost, more ETFs will not rescue them.
