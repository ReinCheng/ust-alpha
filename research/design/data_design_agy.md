> Worker: agy (gemini-4-neon-high), run runs/20261127-215031_data-design-multiasset. Design opinion, not evidence; vendor facts spot-checked by Claude in docs/DATA_STRATEGY.md.

Here is an architectural and empirical critique of the data strategy for your 5–30 minute US Treasury alpha repository, grounded in your existing audit ([DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md)), research protocol ([SKILL.md](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/SKILL.md)), and verified vendor specifications.

---

## 1. Is 1-Second / Tick Data Needed for 5–30 Minute Research?

**Short answer:** **No for the ~50 cross-asset conditioners; YES (selectively) for the 6–8 traded US Treasury futures.** Treating all instruments at the same resolution is the core mistake. Your own audit in [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L18-L28) already proved why: aggressive crossing costs ~0.57 bps of price, per-second last-trade side captures only **9.6–15.6%** of volume, and the surviving 5–30m mechanisms are **post-news aggressor flow, flow × thin depth, auction inverted-V, and passive/maker execution**.

Separating the four uses makes the resolution requirement clear:

| Use Case | Minimum Resolution (Traded UST Futures) | Minimum Resolution (Cross-Asset Conditioners) | What You Lose by Dropping to 1-Minute OHLCV Only |
|---|---|---|---|
| **(a) Feature construction** | **1m aggregated from `trades` (signed aggressor flow)** + **1m BBO/depth snapshots** (or `mbp-10` snapshots around events) | **1m OHLCV** (5m adequate for slow regime/vol conditioners; 1d for macro/positioning) | You lose **true aggressor flow (OFI/TFI)**—Lee-Ready/bulk-volume classification from 1m OHLCV has severe classification error in thick-queue Treasury books (`ZT`/`ZF`/`ZN`) where huge volume trades at a static tick without moving close. You also lose spread/depth-thinning state (`flow × thin depth`). |
| **(b) Labels (`y_fwd`)** | **1s BBO mid** at decision time $t+\delta$ ($\delta \in \{1\text{s}, 2\text{s}, 5\text{s}\}$) and horizon $t+\delta+h$ | N/A (not traded) | Using 1m last-trade close introduces **up to ±0.5–1.0 tick bid-ask bounce** (~0.25–0.5 bps on `ZN`/`UB`) directly into the label and **cannot test Gate G2** ([SKILL.md](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/SKILL.md#L52): IC at +5s delay ≥ 70% of base). You cannot tell whether a 5m signal is genuine slow drift or 3-second latency alpha masquerading as a 1m bar close effect. |
| **(c) Execution-cost realism & fills** | **1s BBO + `trades`** (minimum for aggressive spread + passive queue-touch proxy); `mbp-10`/`mbo` on a 3–6m calibration slice for queue-position fills | N/A | 1m OHLCV has **no bid/ask spread**, no top-of-book size (capacity), and cannot simulate passive/maker fills. Because aggressive crossing (~0.57 bps) kills most non-event UST signals, **1m OHLCV forces you into either naive zero-cost backtests or punitive static spread assumptions that blind you to maker alpha**. |
| **(d) Event-window studies** (08:30 CPI/NFP, 13:00 Auctions, 14:00 FOMC) | **Tick (`trades` / `tbbo`) or 1s BBO** inside `[-5m, +30m]` around events | **1m OHLCV** (1s only for `ES`/`SR3`/`6J` if testing immediate post-release shock regimes) | At 08:30:00 and 14:00:00, **spreads widen 3×–10× and 40–70% of the 5m move occurs in seconds 0–15** `[memory]`. A 08:30–08:31 1m bar blends pre-print calm, the 50ms book vacuum, and the post-sweep mean-reversion into one unusable OHLC candle. For 13:00 auctions, results hit the tape around **13:01:15–13:01:45 ET** `[memory]`—a 1m bar blurs pre-result anticipation with post-tail repricing. |

### Is There a Cheap Middle Ground?
Yes—**a two-tier resolution architecture**, with one critical technical caveat:

* **What works as a cheap middle ground:**
  1. **Cross-asset universe (~40–50 instruments):** `1m OHLCV` only (plus daily macro/positioning). Zero tick data needed.
  2. **Traded UST futures (6–8 contracts, multi-year ≥5y):**
     * `ohlcv-1m` + `bbo-1m` (1m mid, spread, top-of-book size) + `statistics` (OI/settlement) for full 23h sessions back to 2019.
     * **`trades` aggregated down to 1-minute signed volume (`buy_vol`, `sell_vol`, `trade_count`, `vwap`)** on your own disk.
     * **`bbo-1s` (or `tbbo`) pulled selectively ONLY for `[-5m, +35m]` around tier-1 events** (CPI, NFP, PCE, FOMC, auctions, month-end 15:50–16:05 ET) + a 6–12 month full-day calibration window for Gate G2 (+5s latency test) and passive-fill modeling.
* **Critical caveat about Databento `bbo-1m`:** Databento's `bbo-1m` captures only the *last* top-of-book quote and *last* trade in each minute ([databento.com](https://databento.com/docs/schemas-and-data-formats/bbo-1m) `[verified]`). It **does NOT give 1-minute signed volume** (just like `bbo-1s` only gave 10–16% of volume). To get true 1m aggressor flow on CME, you must pull `trades` (which includes aggressor `side`, is much smaller than `mbp-10`/`mbo`, and can be immediately rolled up to 1m signed-flow bars in Silver).

---

## 2. Yahoo Finance: Is It Usable for This Project?

**Verdict:** **No for intraday research (5–30m); strictly limited to ad-hoc daily prototyping and sanity checks.** Relying on Yahoo Finance for intraday UST research will fail Gates G0, G1, G3, and G5 in [SKILL.md](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/SKILL.md#L48-L56).

### History Depth Per Interval (`yfinance`)
| Interval | Max History Depth | Request Quirks | Source & Verification |
|---|---|---|---|
| **`1m`** | **~30 days** (single query chunked/capped at ~7–8 days; older docs cite 7d total, newer Yahoo endpoints allow rolling ~30d via 7–8d chunks, matching your measured `yfinance 1.8` behavior) | Empty DF or error beyond limit | [github.com/ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) `[verified]`, [algotrading101.com](https://algotrading101.com/learn/yahoo-finance-api-guide/) `[verified]` |
| **`2m`, `5m`, `15m`, `30m`** | **60 days** | `30m` is actually fetched as `15m` and resampled locally by `yfinance` to bypass an upstream Yahoo bug | [github.com/ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) `[verified]`, [ranaroussi.github.io/yfinance](https://ranaroussi.github.io/yfinance/) `[verified]` |
| **`60m` / `1h`** | **730 days (2 years)** | Too coarse for 5–30m signals | [github.com/ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) `[verified]` |
| **`1d` and coarser** | **Full history (decades)** | Subject to corporate action restatements | [github.com/ranaroussi/yfinance](https://github.com/ranaroussi/yfinance) `[verified]` |

### Data Quality Failure Modes
1. **No Bid/Ask, No Mid, No Signed Volume:** Last-trade OHLCV only. Violates [SKILL.md §3](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/SKILL.md#L43) (*"Use mid prices, not last trade, for returns"*).
2. **Missing Bars, Stale Prints & Pre/Post-Market Gaps:** Thin Treasury ETFs (`GOVZ`, `ZROZ`, `IEI`, `TBT`) frequently have zero-print minutes, silent timestamp omissions, and wide/erratic extended-hours prints (`prepost=True`) that do not represent executable liquidity `[memory]`.
3. **Adjusted vs. Raw ETF Prices:** Yahoo's adjusted close retroactively back-adjusts prices for dividends/distributions (monthly for Treasury ETFs!). Comparing an adjusted ETF price series against unadjusted futures or using `auto_adjust=True` without storing raw price + distribution factors separately corrupts intraday spread/ratio calculations and restates historical feature values every month `[memory]`.
4. **Futures (`ZN=F`, `CL=F`, `ES=F`) Are Unusable for Backtesting:**
   * Yahoo uses **naive/unadjusted front-month splicing** rather than dated contracts or proper back-adjustment, injecting **artificial price jumps on roll dates** ([quantpedia.com](https://quantpedia.com/) `[verified]`, [medium.com](https://medium.com/) `[verified]`).
   * Roll timing is opaque and does not reliably match institutional volume/OI switch dates (`T-1` volume roll) `[verified]`.
   * Zero dated-contract metadata → impossible to map CTD / conversion factor / DV01 per contract.
5. **Index/Yield Tickers Have Structural Quirks:**
   * **`^TNX`:** Cash 10Y yield × 10 (not price; inverse sign to `ZN=F`), subject to cash-vs-futures CTD basis divergence ([cmegroup.com](https://www.cmegroup.com/) `[verified]`, [stackexchange.com](https://quant.stackexchange.com/) `[verified]`). Intraday ticks are irregular/CBOE-quoted, not BrokerTec interdealer mid `[memory]`.
   * **`^MOVE`:** Often delayed, EOD-centric, with irregular or missing intraday updates compared to Bloomberg/ICE `[verified]`.
   * **`DX-Y.NYB`:** Spot composite index with no true exchange volume and settlement/timestamp misalignments vs. CME futures during macro releases `[verified]`.

### Terms of Use, Redistribution & Rate Limits
* **Unofficial Scraper:** Yahoo discontinued its official finance API in 2017; `yfinance` scrapes internal browser JSON endpoints ([algotrading101.com](https://algotrading101.com/learn/yahoo-finance-api-guide/) `[verified]`, [interactivebrokers.com](https://www.interactivebrokers.com/) `[verified]`).
* **ToS:** Yahoo's Terms of Service prohibit unauthorized automated scraping, mass harvesting, commercial use, and redistribution ([legal.yahoo.com](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) `[verified]`).
* **Rate Limits:** Aggressive anti-bot throttling (`HTTP 429 Too Many Requests`) and temporary IP bans occur routinely when polling dozens of symbols `[verified]`.

### What Fails If We Rely on Yahoo, and Its Only Legitimate Role
* **What fails immediately:**
  * **Sample size collapse:** 30–60 days = ~1–2 CPI prints, ~1–2 FOMC meetings, ~1–2 10Y/30Y auctions, and **one single vol regime**. Impossible to pass **G1** (≥70% of months same sign), **G3** (multi-year & vol-regime robustness), **G5** (multiple testing), or the **6-month untouched final holdout**.
  * **Forward-archiving 1m from today is a trap:** It takes 3–5 years before you have enough history for event/regime testing, silently drops days on `429` errors or Yahoo endpoint breakages, and still gives you zero BBO or dated-contract lineage.
* **Right role for Yahoo:** Free **daily (1d)** historical prototyping for ETFs/sectors/equities when testing slow regime features (e.g., 20-day realized equity/bond correlation, ETF drawdown) before replacing the source with Polygon/Massive or Databento in Silver. Nothing more.

---

## 3. Cost-Effective Sources for Multi-Year (≥5y) 1-Minute Multi-Asset Data

### Vendor Matrix

| Vendor | Best Asset Classes | Intraday Resolution & History Depth | Pricing (Approx.) | License / Caveats | Verification |
|---|---|---|---|---|---|
| **Databento** | **CME Futures (`GLBX.MDP3`)**: Rates, STIR, ES/NQ, CL/GC, CME FX (`6E`/`6J`). **CFE (`XCBF.PITCH`)**: VIX futures (`VX`). **ICE (`IFUS.IMPACT`, `IFLL.IMPACT`)**: DXY (`DX`), Gilt/SONIA/Euribor. **US Equities (`XNAS.ITCH`, `EQUS.MINI`, `DBEQ.BASIC`)**. **Eurex (`XEUR.EOBI`)**. | `GLBX.MDP3` since **Jun 2010**; `XCBF.PITCH` since **Nov 2018**; `IFUS.IMPACT` & `IFLL.IMPACT` since **Dec 2018**; `XNAS.ITCH` since **May 2018**; `EQUS.MINI` since **Mar 2023**; `DBEQ.BASIC` since **Apr 2023**; **`XEUR.EOBI` ONLY since Mar 10, 2025!** Schemas: `ohlcv-1m`, `bbo-1m`, `bbo-1s`, `trades`, `tbbo`, `mbp-10`, `statistics`. | **Pay-as-you-go per GB** (no subscription needed for historical; typically ~$0.50–$2.00+/GB for `GLBX.MDP3` lighter schemas, ~$5.00/GB noted for `XEUR.EOBI`; $125 starter credit). `ohlcv-1m` / `bbo-1m` across years costs **pennies to single-digit dollars per symbol**. Live Standard starts ~$179–$199/mo. Use free `metadata.get_cost()` first. | Cleanest institutional-grade schemas, exact dated contracts + continuous symbology, nanosecond UTC timestamps. Internal research use; no redistribution. | [databento.com/pricing](https://databento.com/pricing) `[verified]`, [databento.com/datasets](https://databento.com/datasets) `[verified]` |
| **Massive.com** *(formerly Polygon.io)* | **US Equities & ETFs** (full SIP 100% tape, delisted included), **FX**, **Crypto**, **Indices** (VIX, SPX, etc.), Futures | Stocks: **5y (Starter)**, **10y (Dev)**, **20+y (Adv)** at 1m/1s bars + S3 Flat Files. FX since **2009**, Crypto since **2013**. Futures since **2017**. | **Stocks:** Starter **$29/mo** (5y, 1m/1s + flat files), Dev **$79/mo** (10y + trades), Adv **$199/mo** (20y + quotes/RT). **Currencies (FX+Crypto):** Starter **$49/mo** (10+y + flat files). **Indices:** Starter **$49/mo** / Adv **$99/mo**. **Futures (CME):** Enterprise **~$999/mo** (skip—use Databento!). | Strictly **individual non-professional** license on lower tiers (Business starts ~$2,499/mo). Check ToS regarding data retention if cancelling after bulk flat-file pull. | [massive.com/pricing](https://massive.com/pricing) `[verified]` |
| **FirstRate Data** | **Bulk 1m Multi-Asset Bundles** (ETFs, US Stocks, Continuous Futures, FX, Indices, Crypto) | 1m/5m/30m/1h bars. ETFs/Stocks since **2000** (5,140+ ETFs, 7,000+ delisted stocks); Futures (~130 contracts) since **~2008–2010**; 70 FX crosses; 115 indices; 50 crypto. | **One-time purchase, perpetual local license** (+1–3m free updates; optional ongoing updates ~$60–$100/mo or ~$30–$100/yr depending on bundle). Single tickers $30–$300+; multi-asset bundles typically **a few hundred dollars** (regional checkout via FastSpring). | **No BBO, no signed flow, no dated futures contracts** (continuous rolls can differ from exchange liquidity rolls; community reports occasional duplicate timestamps needing cleaning). Good cheap filler for cross-asset ETF/index/Bund history, NOT for primary UST target modeling. | [firstratedata.com](https://firstratedata.com/) `[verified]`, [reddit.com/r/algotrading](https://www.reddit.com/r/algotrading/) `[verified]` |
| **Kibot** | **US ETFs**, **Continuous Futures**, **FX** | 1m bars: US Stocks/ETFs since **1998**; Continuous Futures (83 symbols) since **2009**; Tick bid/ask since Sep 2009. | **One-time purchase** (custom from **$19**; `ES` 1m ~$110; `SPY+QQQ` ~$125; `EURUSD` ~$56; **All 83 Futures Continuous 1m since 2009 = $520 flat**). Optional update subs: $24–$139/mo. | Headerless CSV; 5 concurrent connections; personal/internal research. Same limitation as FirstRate: continuous-only futures without dated contracts or L1 BBO on 1m bars. | [kibot.com](https://www.kibot.com/) `[verified]` |
| **Dukascopy** | **Spot FX** (USDJPY, EURUSD, GBPUSD, etc.) & **Spot Metals** (XAUUSD) | **Tick-by-tick Bid & Ask + 1m bars** back to ~2003–2007 `[memory]` (multi-year verified). | **$0 (Free)** via official export or OSS bulk fetchers (`duka`, `dukascopy-node` hitting `.bi5` feeds). | Swiss ECN/broker liquidity feed (not CME/EBS interbank), tick volume ≠ global volume, DST/Sunday-open quirks require normalization. Unbeatable free source for 1m FX conditioners. | [dukascopy.com](https://www.dukascopy.com/swiss/english/marketwatch/historical/) `[verified]`, [dukascopy-node.app](https://www.dukascopy-node.app/) `[verified]` |
| **Binance Data Archive** | **Crypto Spot/Perps** (`BTCUSDT`, `ETHUSDT`) | **1m klines** since **Aug 2017** (includes taker-buy base/quote volume!). | **$0 (Free)** bulk monthly/daily ZIP downloads from S3 (`data.binance.vision`). | Public archive; watch USDT vs USD depeg episodes (e.g., Mar 2023) and 2025 timestamp unit change (ms → µs noted in community docs). | [data.binance.vision](https://data.binance.vision/) `[verified]` |
| **Tiingo** | US Equities/ETFs (IEX), Crypto, FX | 1m IEX stocks since **~2017**; EOD 15+y; Crypto/FX intraday. | Free ($0 EOD only); **Power $30/mo** ($300/yr) for intraday; Business $50/mo. | **IEX covers only ~2.5% of US equity volume** `[verified]`—thin ETFs (`GOVZ`, `KRE`, `TIP`) suffer missing 1m bars and noisy OHLC vs SIP. Inferior to Massive Starter ($29/mo) for US ETFs. | [tiingo.com](https://www.tiingo.com/about/pricing) `[verified]` |
| **Alpaca** | US Equities/ETFs | **7+ years** 1m bars. | Free ($0 = **IEX only**); **Algo Trader Plus $99/mo** = full **SIP** (100% tape). | Free tier has the same IEX 2.5%-volume gap problem as Tiingo. At $99/mo SIP, Massive Stocks Developer ($79/mo, 10y + flat files) is cheaper and deeper for historical research. | [alpaca.markets/data](https://alpaca.markets/data) `[verified]` |
| **IBKR Historical** | Multi-asset (Futures, Equities, FX, Global Bonds) | Practical 1m depth limited (~6m–2y depending on exchange/contract; expired futures hard to backfill deeply). | Free with funded brokerage + exchange market-data subscriptions (~$1–$15/mo non-pro per exchange `[memory]`). | **Severe pacing limits:** max **60 requests / 10 min**, 15s cooldown on identical requests, max 6 same-contract requests / 2s, 1,000 points/call on Web API. Terrible for 5y+ multi-asset backfill; useful later for **live paper trading** & ongoing incremental top-ups. | [interactivebrokers.github.io/tws-api](https://interactivebrokers.github.io/tws-api/historical_limitations.html) `[verified]` |
| **Cboe DataShop** | **VIX Futures (`VX`)**, SPX/VIX Options | Tick & EOD multi-year archives. | Dynamic custom cart pricing (account required; tick archives can be hundreds to thousands of dollars). | For `VX` futures 1m/trades back to Nov 2018, **Databento `XCBF.PITCH`** is dramatically cheaper and already in your schema. Only use DataShop if you need full SPX/VIX options chains. | [datashop.cboe.com](https://datashop.cboe.com/) `[verified]` |
| **Eurex DataShop / ICE Direct** | **Bund (`FGBL`)**, Bobl, Schatz, **Gilt (`FLG`)**, Euribor, SONIA | Eurex DataShop EOBI/tick back to **Nov 2013**. | Direct Eurex DataShop ~**€1,500–€2,000+/mo** for broad archives; ICE direct is institutional-priced. | **Skip direct feeds.** Use **Databento `IFLL.IMPACT`** (back to Dec 2018) for ICE Gilt/SONIA/Euribor. For pre-2025 Bund (`FGBL`), Databento `XEUR.EOBI` only starts **Mar 10, 2025**, so backfill 2019–2025 Bund 1m via **FirstRate Data / Kibot** (or use daily Bloomberg Bund + 1m `6E`/`EURUSD` as London-session proxy). | [deutsche-boerse.com](https://www.deutsche-boerse.com/) `[verified]`, [databento.com](https://databento.com/datasets) `[verified]` |
| **FRED / ALFRED** | **Point-in-Time Daily Macro**, Breakevens, Policy/Liquidity | Decades of daily/weekly/monthly series with **exact historical publication vintages** (`realtime_start`, `realtime_end`). | **$0 (Free)** API key. | Essential for zero-lookahead macro levels (CPI/PCE/NFP vintages), `T10YIE`/`T5YIE` breakevens, SOFR, EFFR, ON RRP, TGA, H.4.1 Fed balance sheet. | [api.stlouisfed.org](https://fred.stlouisfed.org/docs/api/fred/series_observations.html) `[verified]` |
| **Treasury Fiscal Data API** | **US Treasury Auctions** (Bills, Notes, Bonds, TIPS, FRNs) | Multi-decade historical auction results + upcoming schedule (`treasury_securities_auctions_v2`, `upcoming_auctions_v2`). | **$0 (Free)**, no API key required. | Gives CUSIP, offering size, high yield, bid-to-cover, dealer/direct/indirect allotments. Still need a WI (When-Issued) yield snapshot at 13:00 ET (from Bloomberg or cash/futures proxy) to compute exact auction tail! | [fiscaldata.treasury.gov](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/) `[verified]` |
| **Bloomberg Terminal** | **Reference, Event & Institutional Fixed Income** (uniquely irreplaceable) | **`IntradayBarRequest` capped at ~140 business days (~6–7 months)**; `HistoricalDataRequest` (EOD) goes back decades. | Already owned (no extra cash cost). | **Windows-only Desktop API** on the Terminal machine (no API via web Anywhere; see [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L49-L51)). Strictly licensed to subscriber—**verify export/storage quotas via `HELP HELP`** and never commit to Git. Uniquely good for: **CTD/conversion factor/futures DV01**, **ECO calendar (timestamp + actual + consensus + prior)**, **MOVE index**, **cash OTR CUSIPs & daily yields**, **ETF daily shares outstanding/flows**, **WI yields**. | [bloomberglp.com](https://www.bloomberg.com/professional/support/api-library/) `[verified]` |

### Recommended Stacks

#### 1. Minimal High-ROI Stack (~$150–$350 one-time backfill + ~$30–$50/mo ongoing)
* **Databento Pay-As-You-Go (core):**
  * `GLBX.MDP3` (2019–present, 23h): `ohlcv-1m` + `bbo-1m` + `statistics` for `ZT, Z3N, ZF, ZN, TN, TWE, ZB, UB, SR3, ES, NQ, CL, GC, 6E, 6J` + native CME ICS spreads (`TUT, FYT, NOB, BOB`).
  * `GLBX.MDP3` `trades` for the 6 core UST futures (`ZT, ZF, ZN, TN, ZB, UB`) to build **true 1m signed aggressor flow**, plus selective `bbo-1s` around tier-1 event windows (check exact cost with `metadata.get_cost()` first!).
  * `XCBF.PITCH` (2019–present): `ohlcv-1m` for `VX` (VIX futures).
  * `IFUS.IMPACT` (2019–present): `ohlcv-1m` for `DX` (DXY futures).
  * `IFLL.IMPACT` (2019–present): `ohlcv-1m` for Long Gilt (`R`/`FLG`) & SONIA/Euribor.
* **Massive.com Stocks Starter ($29/mo):** 5 years of full-SIP 1m flat files for the ~15–20 non-redundant US ETFs (`HYG, LQD, TIP, XLF, KRE, XLU, XHB, TLT, IEF, SHY, SPY`, etc.).
* **Free Institutional-Grade Sources ($0):** **Dukascopy** (1m FX spot), **Binance Vision** (1m BTC/ETH), **FRED/ALFRED** (PIT daily macro/liquidity), **Treasury Fiscal Data API** (all auctions).
* **Bloomberg Terminal (already owned, manual/local export within license):** Daily CTD/conversion factor/futures DV01 table, historical ECO calendar (timestamps + actual + consensus + prior), daily MOVE & cash OTR yields, daily ETF shares outstanding.

#### 2. "Full" Institutional-Lite Stack (~$600–$1,100 backfill + ~$120–$200/mo ongoing)
Everything in the Minimal Stack, plus:
* **Databento `GLBX.MDP3` `mbp-10`** on a targeted 6–12 month slice (plus event days across 2019–present) for depth-conditioned OFI and queue-position maker fill simulation.
* **Databento `XEUR.EOBI`** (Mar 2025–present) + **FirstRate Data Futures Bundle** (one-time) solely to bridge **2019–2025 Bund (`FGBL`) / Bobl (`FGBM`) / JGB** 1m history.
* **Massive.com Stocks Developer ($79/mo)** (10y full-SIP 1m + trades) + **Indices Starter ($49/mo)** (intraday `VIX`, `VVIX`, `SKEW`, `NDX`).
* **CME DataMine / BrokerTec** (optional future upgrade only if moving into cash-vs-futures basis trading—otherwise prohibitively expensive for an individual researcher `[memory]`).

---

## 4. Proposed Cross-Asset Feature Universe (50 Series)

Below is a curated 50-series universe organized by economic mechanism. Every inclusion is tied to a falsifiable hypothesis for 5–30m US Treasury duration, curves, flies, or basis.

### A. Direct US Rates & Policy Path (Targets + Primary Internal Predictors)
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 1–8 | **CME UST Futures** (`ZT, Z3N, ZF, ZN, TN, TWE, ZB, UB`) | Databento `GLBX.MDP3` (dated + `.v.0`) | `1m` + `bbo-1m` + `trades` (1s BBO on events) | **Primary Targets & Core Flow:** Cross-tenor lead-lag (2y vs 10y vs 30y), PCA residuals (curve/fly RV), aggressor flow (TFI), flow × thin depth, CME 15:00 settle anchor. |
| 9–12 | **CME ICS Curve Spreads** (`TUT, FYT, NOB, BOB`) | Databento `GLBX.MDP3` (ICS roots) | `1m` + `bbo-1m` | **Target / Execution Vehicle:** Single-ticket curve execution (avoids paying 2× aggressive crossing spread); direct curve-flow gauge. |
| 13–15 | **Cash OTR Yields** (2Y, 10Y, 30Y + 7Y/20Y) | Bloomberg (`USGG2YR`, `USGG10YR`, `USGG30YR`, OTR CUSIPs) / FRED (`DGS2, DGS7, DGS10, DGS20, DGS30`) | Daily (intraday only last 140d via BBG) | **Regime / Basis Anchor:** Daily cash-futures basis, OTR-vs-old-OTR auction roll concession, CTD switch proximity. |
| 16–18 | **SOFR Futures** (`SR3` front 3–4 quarterly strip: `SR3.c.0..3`, plus `SR1`) | Databento `GLBX.MDP3` | `1m` + `trades` (on FOMC/CPI/NFP) | **Leader / Policy-Path Conditioner:** Front-end (`ZT`/`ZF`) reprices directly off Fed path (`SR3` white/red pack); `SR3` vs `ZN` divergence separates policy shocks from term-premium shocks. |

### B. Global Rates (Overnight & London-to-NY Spillover)
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 19–21 | **Eurex Bund, Bobl, Schatz** (`FGBL`, `FGBM`, `FGBS`) | FirstRate/Kibot (2019–25) + Databento `XEUR.EOBI` (2025+) | `1m` OHLCV | **Leader / Conditioner:** European CPI/ECB/supply shocks during 02:00–11:30 ET drive US–DE spread convergence and NY-open duration mean-reversion/drift. |
| 22 | **ICE Long Gilt** (`R` / `FLG`) | Databento `IFLL.IMPACT` | `1m` OHLCV | **Conditioner:** UK gilt fiscal/BoE vol spillover into long-end `ZB`/`UB` (e.g., LDI-style long-end shocks). |
| 23 | **ICE Euribor / SONIA** (`ER` / `SO3`) | Databento `IFLL.IMPACT` | `1m` OHLCV | **Conditioner:** Global central-bank rate-hike/cut synchronization vs `SR3`. |
| 24 | **10Y JGB Futures** (`JGB` / `JB`) | Bloomberg (daily) / FirstRate or IBKR (`1m` if available) | `5m` or Daily | **Overnight Regime:** Tokyo-session BoJ/YCC repricing setting NY-open gap and USDJPY-rates correlation regime. |

### C. Equities & Rate-Sensitive Sectors
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 25–27 | **Equity Index Futures** (`ES`, `NQ`, `RTY`) | Databento `GLBX.MDP3` | `1m` OHLCV (23h) | **Regime & Hedge-Flow Proxy:** Stock-bond correlation sign (inflation regime = positive, growth/flight-to-quality = negative) conditions every duration signal; `NQ` (long-duration equities) vs `RTY` (rate-sensitive small caps) gauges real-rate vs growth shock. Also captures month-end pension 60/40 rebalance flows into 16:00 ET. |
| 28–31 | **Rate-Sensitive Sector ETFs** (`XLF`, `KRE`, `XLU`, `XHB`) | Massive.com Stocks (`SIP`) | `1m` OHLCV | **Conditioner / Shock Disentangler:** `KRE` (regional banks) flags banking-stress flight-to-safety (`ZT` bull-steepening); `XLU` (utilities) & `XHB` (homebuilders) isolate real-yield/mortgage-rate sensitivity. |

### D. Commodities & Inflation Expectations
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 32–33 | **WTI Crude (`CL`) & Gold (`GC`)** | Databento `GLBX.MDP3` | `1m` OHLCV (23h) | **Conditioner:** `CL` drives intraday breakeven inflation expectations (steepening/bear-flattening); `GC` is the cleanest intraday inverse real-yield & geopolitical flight-to-safety proxy. |
| 34 | **Copper (`HG`)** | Databento `GLBX.MDP3` | `5m` OHLCV | **Regime:** Global growth impulse vs stagflation (distinguishes `CL` up + `HG` up = reflation vs `CL` up + `HG` down = supply shock). |
| 35–36 | **TIPS ETF (`TIP`) & Daily Breakevens (`T5YIE`, `T10YIE`, `T5YIFR`)** | Massive.com (`TIP` 1m) + FRED (daily) | `1m` (`TIP`), Daily (FRED) | **Conditioner:** Intraday `TIP` vs `IEF` relative return proxies real-yield vs breakeven decomposition during CPI/oil shocks. |

### E. Foreign Exchange (24h Macro & Reserve-Manager Flow)
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 37–39 | **USDJPY (`6J` / `USDJPY`), EURUSD (`6E` / `EURUSD`), DXY (`DX`)** | Databento `GLBX.MDP3` (`6J, 6E`) + `IFUS.IMPACT` (`DX`) or Dukascopy (`1m`) | `1m` OHLCV (23h) | **Conditioner / Hedge-Flow Proxy:** `USDJPY` has the tightest structural link to US 10Y yields and Japanese life-insurer FX-hedged UST buying/selling (especially Tokyo fix / London open / 10:00 NY cut); `DX` gauges broad USD funding stress. |
| 40 | **AUDJPY or USDCNH** | Dukascopy | `5m` OHLCV | **Regime:** Asia-session risk appetite & China reserve/macro impulse prior to 07:00 ET NY open. |

### F. Credit, Volatility & Crypto (Risk-Off / Liquidity Stress)
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 41–42 | **Credit ETFs (`HYG`, `LQD`)** | Massive.com (`SIP`) | `1m` OHLCV | **Hedge-Flow Proxy & Regime:** IG corporate issuance rate-locking creates massive **corporate-bond pricing/hedging flows in `ZN`/`ZB`** (dealers sell UST futures when pricing IG deals, buy them back on unwind); `HYG` vs `IEF` isolates credit-spread stress from duration. |
| 43–44 | **VIX Futures (`VX`) & Spot VIX / MOVE** | Databento `XCBF.PITCH` (`VX` 1m) + Bloomberg (`MOVE` daily) | `1m` (`VX`), Daily (`MOVE`) | **Regime Conditioner:** Rate vol (`MOVE`) terciles directly govern spread width, auction concession size, and optimal signal decay (Gate G3 explicitly requires vol-regime bucketing). |
| 45 | **Bitcoin (`BTCUSDT`)** | Binance Vision (`1m` + taker vol) or Databento `GLBX.MDP3` (`BTC`) | `1m` OHLCV | **Conditioner / Weekend Gap:** 24/7 global liquidity & real-rate-sensitive speculative barometer—useful specifically for **Sunday 18:00 ET CME open gap conditioning** and extreme risk-off cascades. |

### G. Treasury ETFs, Positioning, Funding & Event Calendars
| # | Instrument / Series | Best Source + Symbol | Min Resolution | Role & Specific UST 5–30m Hypothesis |
|---|---|---|---|---|
| 46–47 | **Treasury ETFs (`TLT`, `IEF` + daily shares outstanding)** | Massive.com (`1m`) + Bloomberg (`EQY_SH_OUT` / fund flows daily) | `1m` + Daily | **Non-Redundant Flow Proxy Only:** See breakdown below (retail/RIA flow, creation/redemption overhang, 15:00 CME settle vs 16:00 NYSE close basis). |
| 48 | **Funding, Liquidity & Positioning** (`SOFR`, `EFFR`, `RRPONTSYD`, `WTREGEN`, CFTC COT Leveraged/Asset Mgr) | FRED/ALFRED + CFTC weekly CSV | Daily / Weekly (PIT) | **Regime / Carry Conditioner:** Quarter-end repo tightness, TGA build/drawdown (bill supply pressure), and crowded CTA/leveraged-fund positioning amplify post-news squeezes. |
| 49 | **Macro Release Calendar** (CPI, Core CPI, NFP, PCE, Retail Sales, ISM, JOLTS, Claims, GDP, FOMC, Refunding) | Bloomberg `ECO` (historical export) | Exact release second (`ts_release`, `actual`, `consensus`, `prior`) | **Primary Event Alpha Driver:** Pre-release drift (`[-24h, -5m]`), surprise magnitude $(A-C)/\sigma$, post-news aggressor flow conditioning, and mandatory event-window masking. |
| 50 | **Treasury Auction Calendar & Results** (2Y/3Y/5Y/7Y/10Y/20Y/30Y, TIPS, Bills) | Treasury Fiscal Data API + Bloomberg WI yield | Event timestamp (`11:30` / `13:00` ET) | **Primary Event Alpha Driver:** Auction inverted-V (concession sell-off into 13:00 ET, dealer short-covering rally post-13:01 ET conditioned on tail, bid-to-cover, and dealer takedown %). |

### Redundant ETFs vs. When an ETF Is Actually Useful

| Treasury / Macro ETF | Redundant Futures Counterpart | Verdict | When the ETF Is Still Genuinely Useful |
|---|---|---|---|
| **`TLT`, `ZROZ`, `GOVZ`, `EDV`, `TBT`** | `ZB` (US) & `UB` (WN) | **Redundant for intraday price/return features** | **Keep `TLT` only** for: (1) **Daily creation/redemption & shares-outstanding flow** (predicts mechanical AP hedging into 15:00/16:00 ET); (2) **15:00 CME settle vs. 16:00 NYSE MOC divergence**; (3) **Retail/options-dealer gamma proxy** (`TLT` has massive retail options flow that futures options lack). Drop `GOVZ`, `ZROZ`, `TBT` (thin, noisy, leveraged decay). |
| **`IEF`, `IEI`, `SHY`, `GOVT`** | `ZN`, `ZF`, `ZT` | **Redundant** | `IEI` and `GOVT` are illiquid intraday and add zero price discovery over CME futures. Keep `IEF` only as the duration-matched denominator for `TIP/IEF` (intraday breakeven proxy) and `LQD/IEF` (intraday IG spread proxy) during NYSE RTH. |
| **`SPY`, `QQQ`, `IWM`, `GLD`, `USO`** | `ES`, `NQ`, `RTY`, `GC`, `CL` | **Redundant** | Futures trade 23h/day (covering Asia, London, and the critical **08:30 ET macro prints** when ETFs are in thin pre-market!). Use ETFs **only** if studying NYSE 15:50–16:00 MOC imbalance flows. |
| **`HYG`, `LQD`, `TIP`, `XLF`, `KRE`, `XLU`, `XHB`** | *None with liquid intraday futures* | **Keep (Non-Redundant)** | No cheap, liquid 1m futures equivalent exists for credit spreads, TIPS, or rate-sensitive US equity sectors. These are the **highest-value equity/ETF additions** via Massive.com. |

---

## 5. Repository & Data Architecture for a General Multi-Asset Alpha Library

To keep this scalable, leak-free, and vendor-agnostic—while staying compatible with your existing layout in [AGENTS.md](file:///Users/renjuncheng/Desktop/ust-alpha/AGENTS.md) and [configs/data_sources.toml](file:///Users/renjuncheng/Desktop/ust-alpha/configs/data_sources.toml)—use a strict **Medallion (Bronze / Silver / Gold) Parquet + DuckDB architecture**.

### 1. Storage Layout & Partitioning (Avoid Small-File Explosion)
```text
data/                                     # Never committed to git; external read-only roots referenced in configs/
├── reference/                            # Small dimension tables (Parquet/YAML, versioned)
│   ├── dim_instrument.parquet            # Canonical symbol master + vendor mappings + tick/multiplier
│   ├── dim_futures_contract.parquet      # Dated contracts: expiry, FND, CTD, conv_factor, daily_dv01
│   ├── dim_roll_calendar.parquet         # Explicit T-1 volume/OI switch dates & roll_gap per root
│   ├── dim_corporate_actions.parquet     # ETF/stock splits & cash distributions (raw adjustment factors)
│   ├── dim_exchange_calendar.parquet     # Trading hours, holidays, early closes, DST rules per venue
│   ├── pit_macro_releases.parquet        # Bitemporal ECO calendar: release_ts_utc, actual, consensus, prior
│   ├── pit_macro_vintages.parquet        # ALFRED vintages: series_id, obs_date, available_ts_utc, value
│   └── pit_auctions.parquet              # Fiscal Data + WI: auction_ts_utc, result_ts_utc, size, tail, btc
├── bronze/                               # Immutable raw vendor payloads + SHA-256 manifests
│   └── source=<vendor>/dataset=<ds>/schema=<sch>/symbol=<sym>/... (.dbn.zst, .csv.gz, .json)
├── silver/                               # Vendor-agnostic canonical schemas (UTC ns, deduplicated, validated)
│   ├── bars_1m/asset_class=<ac>/symbol=<canonical_id>/year=<YYYY>/part.parquet
│   ├── bbo_1m/asset_class=<ac>/symbol=<canonical_id>/year=<YYYY>/part.parquet
│   ├── signed_flow_1m/asset_class=<ac>/symbol=<canonical_id>/year=<YYYY>/part.parquet
│   ├── tick_1s/asset_class=<ac>/symbol=<canonical_id>/session_date=<YYYY-MM-DD>/part.parquet
│   └── daily_bars/asset_class=<ac>/symbol=<canonical_id>/part.parquet
└── gold/                                 # Research-ready aligned panels & causal feature store
    ├── panels/panel_1m_ust_core/year=<YYYY>/month=<MM>/part.parquet
    ├── panels/panel_1m_cross_asset/year=<YYYY>/month=<MM>/part.parquet
    └── features/<feature_family>/v<N>/year=<YYYY>/month=<MM>/part.parquet
```

* **Key partitioning rule:** **Never partition 1-minute bars by `session_date`!** One symbol × 1 year of 1m bars is ~130k–360k rows (~3–8 MB in ZSTD Parquet). Partitioning 60 symbols × 7 years by day creates **>100,000 tiny files** that destroy DuckDB/Polars scan speed. Partition **1m/daily Silver by `year`** and **tick/1s/`trades`/`mbp-10` by `session_date`**.

### 2. Canonical 1-Minute Panel & Strict Causal As-Of Join
* **Timestamp Convention (Non-Negotiable):** Every timestamp in Silver/Gold is **UTC `timestamp[ns]`** representing **bar close (`bar_end_ts`)** using **left-closed, right-open** aggregation `[t - 60s, t)` so that a row stamped `13:01:00.000000000 UTC` contains strictly events `< 13:01:00` and is **known at `13:01:00`**. Never mix bar-open (Yahoo/Binance) and bar-close (Databento/Bloomberg) conventions—normalize everything to `bar_end_ts` in Bronze→Silver!
* **Master Clock & As-Of Join Across Sessions:**
  * Define the master Gold clock on the **CME Globex 1-minute grid** (Sun 18:01 ET – Fri 17:00 ET, skipping the 17:00–18:00 ET maintenance break).
  * Join every cross-asset Silver stream onto the master clock via **backward as-of join** (`ASOF JOIN` in DuckDB / `join_asof(strategy="backward")` in Polars) on `bar_end_ts >= src_available_ts`, where `src_available_ts = bar_end_ts + source_latency_ms`.
  * Emit three mandatory hygiene columns per cross-asset stream:
    1. `staleness_sec` (`master_ts - matched_src_ts`) — prevents using a 16:00 NYSE ETF close at 08:35 the next morning as if it were fresh!
    2. `is_venue_open` (boolean from `dim_exchange_calendar`) — explicitly separates closed-venue staleness from thin-market no-print bars.
    3. `is_gap_masked` — masks returns crossing session breaks, exchange incidents (like the `2025-11-28` bad-book day in [DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L16)), or data gaps > 2 bars.

### 3. Symbol Master, Roll Calendars & Corporate Actions
* **Never store pre-spliced continuous prices as your only truth.** In Silver, store **dated futures contracts** (`contract_id`, e.g., `ZNZ5`) alongside the canonical root (`ZN`).
* Build `dim_roll_calendar.parquet` deterministically (front contract switches at **T-1 volume/OI crossover**, typically ~5 sessions before First Notice Day per [instruments.md](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/references/instruments.md#L18)).
* In Gold, compute **intra-contract returns strictly within the same `contract_id`** (masking the roll boundary) and convert price changes to **DV01-normalized yield bp** via `dim_futures_contract.parquet` (`-(P(t+δ+h) - P(t+δ)) / dv01_per_price_unit`).
* For ETFs/equities, store **raw unadjusted prices** in Silver and keep `cum_split_factor` + `cash_dividend` in `dim_corporate_actions.parquet`. Compute total-return series dynamically over trailing windows so monthly Treasury ETF distributions never retroactively mutate past Silver files.

### 4. Calendars & Point-in-Time (PIT) Macro Vintages
* Use `exchange_calendars` (CME, XNYS, XEUR, XLON, XTKS, 24/7) to populate `dim_exchange_calendar.parquet` with UTC session bounds and explicit **ET liquidity regime tags** (`asia`, `london`, `ny_pre`, `ny_open`, `ny_midday`, `auction_pm`, `cme_settle`, `late`) plus DST transition flags (critical when US and Europe switch clocks 1–2 weeks apart in March/October!).
* **Bitemporal PIT Rule for Low-Frequency Data:** Every macro release, auction, ALFRED vintage, COT report, and ETF share-count row carries **`obs_date`** (what period it describes) AND **`available_ts_utc`** (the exact second it became publicly known, e.g., `08:30:01 ET` for CPI, `13:01:30 ET` for coupon auction results, `Friday 15:30 ET` for Tuesday CFTC COT, `T+1 07:00 ET` for ETF shares outstanding). Gold joins strictly on `master_ts >= available_ts_utc`.

### 5. Feature Store Conventions & Vendor-Agnostic Config
* **Vendor Abstraction:** Drive Bronze→Silver via `configs/data_sources.toml` + a thin provider adapter interface (`src/data/providers/{databento,massive,dukascopy,binance,fred,fiscaldata,yfinance}.py`) that outputs one identical Silver schema:
  `[canonical_id, contract_id, bar_end_ts, open, high, low, close, volume, vwap, trade_count, source, ingest_run_id]`.
* Switching `HYG` or `TLT` from Yahoo → Massive → Databento becomes a **2-line config edit in `configs/data_sources.toml`** (`provider = "massive"`, `vendor_symbol = "TLT"`) + re-running the Silver builder. Even better, keep two providers on a 10-day overlap to automate **Gate G0 spot-check reconciliation** ([SKILL.md](file:///Users/renjuncheng/Desktop/ust-alpha/.agents/skills/ust-alpha-research/SKILL.md#L50)).
* **Feature Store Rules:** Every feature function takes only causal Silver/Gold frames, declares its `lookback`, `min_history`, and `valid_regimes` in a registry YAML, uses rolling median/MAD z-scoring (`closed='left'`), and writes versioned Gold partitions tagged with git SHA so every row in `research/trials.csv` is bit-for-bit reproducible.

---

## 6. Top 5 Disagreements / Risks With the Current Plan — and Your Single First Step

### Top 5 Disagreements & Risks

1. **False Economy of Dropping to 1-Minute OHLCV on the Traded UST Futures**
   * *The premise:* "For 5–30m signals I don't need 1-second tick-by-tick data."
   * *Why this fails empirically:* That premise is **true for your ~50 cross-asset conditioners**, but **false for your 6–8 traded Treasury futures**. Without `trades` (to compute true 1m signed aggressor flow) and `bbo-1s` (for +1s/+5s latency labels, event-window spreads, and passive-fill modeling), you literally **cannot test the top mechanisms your own literature review identified** (post-news aggressor flow, flow × thin depth, auction execution) and **cannot run Gate G2 (+5s delay test) or Gate G4 (realistic spread/capacity)**.

2. **Building Anything Intraday Around Yahoo Finance (`yfinance`)**
   * *The risk:* Spending engineering time building a Yahoo intraday downloader or forward-archiver gives you only 30–60 days of broken, last-trade-only, roll-corrupted data under an anti-scraping ToS. It cannot support Gate G1/G3/G5 or a 6-month untouched holdout. Use Yahoo strictly for quick daily prototypes—never as a pillar of your intraday data layer.

3. **Breadth-Before-Depth ("Boil the Ocean" Overfitting Risk)**
   * *The risk:* Constructing a 60-instrument multi-asset repository *before* fixing the core UST data gaps (only 16 months of history, consumed holdout, 10–16% signed-flow coverage, missing CTD/DV01, missing ECO/auction calendar) inverts research priority. Remember: your earlier multi-alpha pod failed holdout at **net SR −0.62** ([DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L26)). Adding 50 cross-asset series onto a 16-month UST sample guarantees false positives and kills deflated Sharpe (Gate G5). **Depth of UST history (≥5–7 years, covering 2019–2026 across zero-rate, hiking, banking-stress, and high-vol regimes) beats cross-asset breadth by an order of magnitude.**

4. **Treating Treasury ETFs (`TLT`, `IEI`, `GOVZ`, `ZROZ`, `TBT`) as Core Features**
   * *The risk:* Treasury ETFs are derivative wrappers around the exact duration risk CME futures price 23 hours a day—except ETFs have narrower hours (missing 08:30 ET macro prints in primary liquidity!), wider spreads, monthly dividend jumps, and AP arbitrage lag. Pulling a zoo of Treasury ETFs adds multicollinearity and noise. Keep only non-redundant ETFs (`HYG`, `LQD`, `TIP`, `XLF`, `KRE`, `XLU`, `XHB`) plus `TLT`/`IEF` strictly for daily flow and 15:00-vs-16:00 close-divergence hypotheses.

5. **Ignoring Execution Geometry (Outright Crossing vs. Passive & CME ICS Spreads)**
   * *The risk:* Your prior audit already proved that **~0.57 bps-of-price aggressive crossing wipes out continuous microstructure signals** ([DATA.md](file:///Users/renjuncheng/Desktop/ust-alpha/docs/DATA.md#L27-L28)). Throwing 50 cross-asset features into a regression predicting outright `ZN` mid returns will still die at Gate G4 unless your data schema natively supports **(a) event-concentrated signals with >2–5 bps moves**, **(b) passive/maker fill simulation (requiring BBO + `trades`)**, and **(c) native CME ICS curve spreads (`TUT`/`FYT`/`NOB`/`BOB`)** so curve/fly trades pay one tight spread instead of crossing 2–4 outright legs.

---

### Your Single Recommended First Step

**Before writing any Yahoo scraper or onboarding new equity/ETF vendors, build the 7-year (2019–present) Core Rates + Top Macro Futures backbone on Databento + Free/Bloomberg Reference Tables:**

1. Run Databento's **free** `metadata.get_cost()` on `GLBX.MDP3` (2019-01-01 → present, full 23h Globex session) for:
   * `ohlcv-1m` + `bbo-1m` + `statistics` across **12 core futures** (`ZT, ZF, ZN, TN, ZB, UB, SR3, ES, CL, GC, 6E, 6J` + CME ICS `TUT/FYT/NOB/BOB`),
   * `trades` for the **6 core UST futures** (`ZT, ZF, ZN, TN, ZB, UB`) to immediately aggregate into 1-minute true signed aggressor flow in Silver,
   * `bbo-1s` **strictly around event windows** (`[-5m, +35m]` for CPI, NFP, FOMC, 13:00 coupon auctions, and month-end 15:50–16:05 ET).
2. In parallel (cost = **$0**), pull the **Treasury Fiscal Data Auctions API** (`2019–present`), **FRED/ALFRED** daily liquidity/breakeven vintages, and export from your **Bloomberg Terminal** (after checking export rules via `HELP HELP`) the two things only Bloomberg gives you cleanly: **(a) daily CTD / conversion factor / futures DV01 per dated contract**, and **(b) historical ECO calendar (exact release timestamps + actual + consensus + prior)**.

That single step immediately solves your 16-month sample-size wall, fixes the 10–16% signed-flow bug, unlocks DV01-normalized yield-bp targets, restores a genuine untouched holdout, and lets you test your highest-conviction event & flow hypotheses under Gates G0–G5—**before spending a dollar on broader multi-asset ETF/equity subscriptions.**
