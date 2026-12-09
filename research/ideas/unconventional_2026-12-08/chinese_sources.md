# Chinese-language sources: trading methods for bond futures that could transfer to CME Treasuries

Written 2026-12-08 by a Claude scout agent. No return was computed. Every claim below is the
source's own claim and is unverified. Each URL was opened unless the entry says it came from a
search-result snippet.

## What was searched and what was found

- **Channels tried:** broker and futures-house research (CICC 中金固收, 东证期货, 国泰君安, 国泰海通,
  国信, 华安, 银河, 国投期货, 南华期货, 建信期货) on sina / sohu / fxbaogao / bigquant mirrors; 雪球;
  知乎; B站; 东方财富 and 同花顺 public pages; CFFEX education; wallstreetcn; TradingView Chinese pages.
- **What turned out useful:** nearly every usable rule came from sell-side or futures-house quant
  notes on CFFEX 国债期货 (T/TF/TS/TL). Retail-practitioner channels (雪球, 知乎, B站) had nothing
  specific to bond futures that could be read without a login. What they did have was about stock 做T
  or commodity scalping, with no rules on the page. Examples:
  - B站 "8-25 rose穴居人策略简单讲解。头皮模型" (https://www.bilibili.com/video/BV14RepzCEwF/,
    2025-08-25): title only, no description, chapters or subtitles exposed.
  - 雪球 search hits were stock day-trading posts (e.g. https://www.xueqiu.com/1816672923/289520201).
  - A TradingView ZN "rectangle breakout" idea (https://cn.tradingview.com/chart/ZN1%21/CZOefRuR-10Y-T-Notes-Futures-ZN1-Day-Trading,
    2020-07-05) has no stop, target or bar size, and PAT-2 already covers rectangle breakouts.
- **Dead ends:** several fxbaogao pages return 404 to a fetcher (5560280, 5479462, 5544258,
  5211842). Their content below comes from search-index abstracts, and the entry says so. The 东证期货
  PDF at file.iyanbao.com is image-only, so its rule text is from the search-index snippet. Chan
  theory (缠论) and Elliott wave (波浪理论) searches found no futures backtest, only indicator scripts
  and theory. There is a look-ahead warning on Chan pivots (https://cn.tradingview.com/ideas/chanlun/).
  The repo's wave-2 note already excludes Elliott wave as non-mechanical. Nothing further.

## Repo checks used for the novelty verdicts

`research/trials.csv`; `research/signals/L0/batch_*.md`, mainly:
- batch 4 (`2026-12-06d`, quiet intraday momentum M01-M03);
- batches 7/8/10 (`2026-12-07_ta*`, TA-SCAN, W01-W45 incl. W45 = the Chinese bond intraday momentum
  paper, TAD-1, CHART-1);
- batch 19 (LBASIS, ROLLFV);
- batch 31/34 (SETREV, CLOSE16, SETMOM).

Also `research/lit/technical_analysis/grok/wave2.md` and `research/signals/PAT-2/README.md`, which
covers 24 chart patterns plus round numbers and prior highs and lows.

Clock convention below: New York time. ZN RTH 08:20-15:00 and the settlement window
14:59:30-15:00. CFFEX day session for comparison: 09:30-11:30 and 13:00-15:15 Beijing.

---

## A. Methods ranked for testing

### A1. Tail-reversal persistence, "2 of the last 3 days" (CICC 尾盘反转)

- **Source:** 【中金固收 · 专题】国债期货尾盘反转策略——固收量化探索系列, CICC fixed income
  (陈健恒, 张亦弛, 范阳阳, 东旭), 2022-07-22,
  https://finance.sina.cn/2022-07-22/detail-imizirav5010732.d.html
- **What they do:**
  - Instrument: 10y T, active contract.
  - Split each day into four windows: A = open-14:00, B = 14:00-14:25, C = 14:25-14:50,
    D = 14:50-15:15. Use the average price in each window.
  - A bullish tail reversal is B avg < A avg and D avg > C avg. A bearish one is the mirror.
  - Signal: today shows a reversal, and at least 2 of the last 3 days showed one in the same direction.
  - Entry at the average of the first 5 minutes of the next session; exit at that day's close.
  - Variants:
    - two consecutive days: fewer trades (169 vs 304), higher hit rate;
    - close entry: average of the last 2 minutes, hold to the next close;
    - weak reversals (乙2, 甲3) carried most of the profit.
  - Their rationale: "smart money" positions late because the cash market and data releases continue
    after the futures close.
- **Claims (unverified):**
  - 304 trades, 2016-01 to 2022-06;
  - next-day up probability about 57% after the 2-of-3 pattern;
  - cumulative 10.44 per 100 yuan for open entry, 12.58 for close entry;
  - no Sharpe, no costs;
  - the last 2 minutes trade under about 1,000 lots.
- **Candidate rule for ZN** (ZF/ZB/UB replicate):
  - Instrument and data: front ZN by volume, 1-minute bars, RTH only.
  - Windows: A = 08:20-13:45, B = 13:45-14:10, C = 14:10-14:35, D = 14:35-15:00. D ends at
    settlement. Use window VWAP if volume is available, else the mean of closes.
  - Bullish day: B < A and D > C. Bearish day: the mirror.
  - Known when: 15:00 of day d.
  - Entry: long on day d+1 when day d is bullish and at least 2 of d-1..d-3 are bullish. Fill at
    the mean of the 08:20-08:25 closes. This is before the 08:30 releases; also report an 08:31-08:35
    entry.
  - Exit: 15:00 close of d+1.
  - Variant: enter at the 14:58-15:00 mean of day d and exit at the 15:00 close of d+1.
  - Exclusions: FOMC statement days, because 14:00 sits inside window B.
  - Expected count: about 30-50 signals a year per root.
- **Data:** CME 1-minute bars 2010-2024, which the repo holds.
- **Closest repo tests:**
  - SEAS-1: sign of previous close to 14:30, held 14:30-15:00.
  - SETMOM-1, SETREV-1 and CLOSE16-1: same-day pushes into 15:00 and 16:00.
  - cx057: 15:45-15:55 sign to 07:00-07:30.
  - SEAS-2 round 2: reopen hour after a falling close.
  - None of these conditions on a multi-day pattern of the intraday shape, and none holds through
    the next RTH session.
- **Novelty vs repo:** new as a rule.
- **Transfer caveat:** the CGB rationale does not carry over. Cash CGBs trade on after the futures
  close and data come out after the close. ZN trades almost 23 hours a day and US data come out at
  08:30 inside the session. Any US effect would have to come from settlement-window positioning.
  Treat it as a cheap structural test, not a mechanism-backed one.

### A2. Net basis as a directional timing signal for the outright future (东证期货 / 银河固收)

- **Sources:**
  - 东证期货, 国债期货量化系列十：国债日频择时的整理与优化 (徐凡, 陈宫泽凡), 2025-11-11,
    https://fxbaogao.com/detail/5144578
  - 【中国银河固收】国债期货定价逻辑、交易特征与单边策略实践, 2026-01-16, listed in
    https://finance.sina.com.cn/wm/2026-03-09/doc-inhqivtq0038866.shtml
  - Mechanism note from 南华期货 国债日报 2021-01-14 (search snippet): in a bear market, hedgers and
    futures shorts push the basis up. https://www.nanhua.net/cmsbigfile/2021/01/5198349f-f5b8-4ff8-bf95-06138add57d1/国债日报210114.pdf
- **What they do:**
  - 东证 builds basis factors:
    - CTD basis, the mean basis of active bonds, and volume-weighted basis;
    - "deep" versions aggregated by expiry or by day, with CTD switches removed.
  - 东证 then turns each factor into a 1/0/-1 signal with moving-average-cross rules and combines it
    with other families. Basis was among the families with the most effective single factors.
  - 银河 reads the net basis as "sentiment deviating from fair value" and reports a unilateral
    (outright) strategy on it.
- **Claims (unverified):**
  - 东证 10y composite (basis, risk assets, member positions), out of sample: 4.72% a year,
    Sharpe 2.26, max drawdown 1.02%.
  - 东证 basis family alone, 2025: Sharpe about 1.68 (search snippet).
  - 银河: "excess returns over the main contract", no numbers on the page.
- **Candidate rule for ZN** (ZF/ZB/UB/ZT replicate):
  - Instrument and clock: daily, front ZN, decided at 15:00 on day d.
  - Net basis: CTD net basis in 32nds, as `LBASIS-1` builds it (FedInvest clean price, settlement,
    CF, carry at SOFR or GC). FedInvest prices for day d may not be time-aligned with 15:00; use the
    day d-1 basis to stay causal.
  - Signal: s = sign(MA5(NB) - MA20(NB)), the 东证 discretisation.
  - Pre-register both directions:
    - H1: net basis rising means futures are being sold by hedgers, so be short ZN.
    - H2: contrarian, net basis rising means futures are cheap, so be long ZN.
  - Entry at the 15:00 settlement. Hold 5 sessions, overlapping tranches, or until s flips.
  - Exclusions: FND-10 onwards (delivery-option and roll noise) and CTD-switch days.
- **Data:** FedInvest daily cash prices, settlements and CTD tools are all held (LBASIS-1 and
  ROLLFV-1 built them).
- **Closest repo tests:**
  - LBASIS-1/2 traded the basis itself (long basis).
  - ROLLFV-1 traded the calendar spread against CTD fair value.
  - CRES-1 traded cash curve residuals.
  - None used basis richness or cheapness to time the outright future.
- **Novelty vs repo:** new as a predictor; it reuses the existing basis build.

### A3. Calendar-spread pressure during the roll as a signal for the outright (国信 跨期价差)

- **Source:** 国信固收 国债期货专题报告一览, item "跨期价差大幅上行背后的原因及启示" (2019-03-01),
  summary page 2019-10-11, https://www.sohu.com/a/346222950_729274
- **What they say:**
  - A big rise in the near-minus-far calendar spread during the roll came from deep futures discount
    plus reverse cash-and-carry.
  - Shorts dominated the roll, and late in the roll shorts were "squeezed".
  - In 2016-04, 2016-12 and 2019-03 the bond market was weak during and after a large spread rise.
- **Claims (unverified):** anecdotal. Three episodes, no statistics.
- **Candidate rule for ZN, ZF, ZB and UB:**
  - Spread: SS = front minus next on the settlement-spread series, which the repo already holds
    (ROLL-2).
  - Signal, measured from FND-15 to FND-5: if the change in SS is in the top quintile of its trailing
    12-roll distribution for that root, and OI migration to the deferred is ahead of the median pace,
    that is "shorts rolling aggressively".
  - Trade: at the FND-5 15:00 mark, short the new front (deferred) outright. Hold 10 sessions.
  - Mirror for the bottom quintile: long.
  - Pool the roots on the roll date, about 60 roll dates in 2010-2024. That is low power and should
    be stated up front.
- **Data:** 1-minute bars and settlements for both contracts, OI, FND calendar. All held.
- **Closest repo tests:**
  - ROLL-2: short the spread FND-10 to FND-2.
  - RREV-1: spread momentum or reversal, trading the spread.
  - ROLLFV-1: spread vs CTD fair value.
  - All of them traded the spread, never the outright.
- **Novelty vs repo:** new as a directional predictor; the spread series exists.
- **Transfer caveat:** the CGB mechanism leans on persistent futures discount and hard cash
  shorting. In the US the roll is dominated by asset managers long and basis traders short, and the
  sign of "spread rich" may mean the opposite. Hence both directions pre-registered.

### A4. Opening volume-price anomaly that the day does not reverse, then multi-day continuation (国泰海通)

- **Sources:**
  - 国泰海通证券, 如何识别国债期货盘中的"量化"博弈特征, 2026 Q2, https://www.fxbaogao.com/detail/5560280.
    The page 404s to a fetcher; content from the search-index abstract.
  - Companion 国泰海通期债早间观察 债市中的量化资金行为分析策略识别与推演, 2026-07-27,
    https://www.fxbaogao.com/detail/5563650 (opened).
- **What they do:**
  - Nine price-volume indicators detect "quant-like" days on TL: volume anomalies, concentrated
    trading, large prints and price jumps. The definitions are behind the paywall.
  - Anomalies are classified by time: open, intraday or tail.
  - Opening anomalies that are not met by a quick opposite force tend to continue into the next days.
    Intraday and tail anomalies predict little.
  - Long-side quant money holds until an opposite signal. Short-side money takes profit fast.
- **Claims (unverified):**
  - 14 trigger days in TL from 2026 Q2.
  - Same-direction share at 1/3/5/10 days: 56% / 73% / 73% / 54%.
  - Effect lasts about 3-5 days.
  - The authors themselves say it is "not a stable next-day signal".
- **Candidate rule for ZN** (UB and ZF replicate):
  - Opening window: 08:20-08:50.
  - Trigger: volume at least 3x the median of the same window over the prior 20 sessions, and
    |return| z at least 2 against the same window's trailing 60-session sd.
  - Exclude days with a scheduled 08:30 or 10:00 release, FOMC and auctions. The CGB anomaly is not
    news-driven, and the US version must not be either.
  - Confirmation, known at 15:00: the 15:00 close keeps at least 50% of the 08:20-08:50 move.
  - Entry at 15:00 in the move's direction. Hold 3 sessions (primary), with 1 and 5 as secondaries.
  - Asymmetry test from the source: longs held to 5 sessions, shorts to 1.
- **Data:** 1-minute bars. Held.
- **Closest repo tests:**
  - VOLREV-1: 15-minute move with relative volume, 30-minute hold.
  - GK-112 / GK-112C: release first-minute moves.
  - gk127: ZB 08-09 range break.
  - CTA-1 and TREND-1: daily trend.
  - None conditions a multi-day hold on a non-news opening volume shock.
- **Novelty vs repo:** new horizon; the intraday pieces are already tested.

### A5. Price and open interest accelerating together, "增仓上涨" (国泰君安 GP-mined Indicator0)

- **Sources:**
  - 国泰君安 数量化专题报告, 交易维度下的国债期货短周期策略 (陈奥林, 刘昺轶), 2022-04-17,
    https://fxbaogao.com/detail/3137360
  - The general 四种组合 folklore (增仓上涨 / 增仓下跌 / 减仓上涨 / 减仓下跌), e.g.
    https://licai.cofool.com/ask/qa_6962143.html. That page is low quality; it is cited only for the
    folk rule.
  - 国信 "期货持仓量分析" item in https://www.sohu.com/a/346222950_729274.
- **What they do:**
  - Genetic programming on T and TF minute bars mined Indicator0: go long when multi-bar highs and
    lows accelerate upward and OI rises at an accelerating rate; go short on the mirror.
  - Indicator0 is one of ten mined indicators combined by RF/GBDT/NN, with volatility-scaled
    continuous positions.
- **Claims (unverified):** out of sample (2021 onwards) "far better than equal weight". No numbers on
  the page.
- **Candidate rule for ZN** (daily; all roots replicate):
  - Inputs on day d: RTH high H, low L, and aggregate OI across listed ZN contracts (to neutralise
    the roll).
  - Timing: CME preliminary OI for d is out on the morning of d+1, so decide at the 15:00 mark of d+1.
  - Long if:
    - ΔH and ΔL > 0 for the last 2 sessions;
    - Δ²H and Δ²L > 0;
    - ΔOI > 0 for 2 sessions and Δ²OI > 0.
  - Short if price falls on the same conditions with OI rising.
  - Hold 3 sessions. Exclusions: roll windows (FND-15..FND+2) and FOMC weeks.
  - Secondary: the bare 四种组合 sign rule, sign(ΔP) when ΔOI > 0, else flat.
- **Data:** settlements and OI. Held.
- **Closest repo tests:**
  - COI-1: commodity OI, monthly.
  - CTACRD-1, TFF-1 and TFFAM-1: CFTC positions.
  - TREND-1: price-only trend.
  - No test found of a contract's own daily OI combined with its price path.
- **Novelty vs repo:** new.
- **Caveat:** ZN OI is dominated by basis-trade and asset-manager positions that change for
  non-directional reasons, so the "new money is directional" reading is weaker than in CGB futures.

### A6. Footprint stacked imbalance score on 30-second bars (CICC 订单流)

- **Source:** 【中金固收·量化】国债期货订单流交易策略初探——固收量化探索系列, CICC (张亦弛, 陈健恒,
  东旭, 范阳阳), 2022-12-08, https://finance.sina.cn/2022-12-08/detail-imqmmthc7503665.d.html
  (mirror: https://www.sohu.com/a/615287451_121118716)
- **What they do:**
  - Estimate aggressive buy and sell volume per price level from 0.5-second 5-level CFFEX snapshots.
    CFFEX gives no trade-by-trade data.
  - Bucket into 30-second footprints.
  - An "imbalance" is one side's aggressive volume at least N times the other's at adjacent levels.
    A "stack" is M or more consecutive imbalanced levels. Demand stacks score +1, supply stacks -1.
  - When in a position, an adverse stack scores F times.
  - Enter when the score leaves 0, exit when it flips sign, fill 30 seconds after the signal, flat
    each day.
  - Recommended N = 3, M = 4, F = 2.
  - The authors rejected 1-minute bars as too slow.
- **Claims (unverified):**
  - T main continuous, 2016-01 to 2022-07, Level-1 version with filter: 2,271 trades, win rate
    47.16%, profit/loss ratio 1.255, cumulative 22.3 per 100 yuan, max drawdown 2.26.
  - No costs, no Sharpe.
- **Candidate rule for ZN:**
  - Bars: 1-second bars. Sign each second's volume by tick rule against the previous second's close
    and assign it to the close price.
  - Buckets: 30-second footprints, RTH quiet hours (the batch-4 quiet filter).
  - Imbalance: buy volume at p vs sell volume at p minus 1 tick, ratio ≥ 3.
  - Stack: M = 2, because ZN rarely spans 4 ticks in 30 seconds outside events. Report M = 3.
  - Score, entry and exit as the source. Fill at the next 30-second bucket close. Flat at 14:55.
- **Data:** 1-second bars are held. True aggressor side and order book are not held before 2025, so
  the tick-rule footprint is an approximation, as CICC's own estimate was.
- **Closest repo tests:**
  - OFI-1: 5-minute tick-rule flow continuation, dev t -40.8.
  - OFI-1b: fade strip flow, watch.
  - gk151: ZF imbalance leads ZN; flagged "retest at 1s if ever".
  - Wave 2 "not counted": footprint and low-volume-node rules had no thresholds. CICC gives them.
- **Novelty vs repo:** variant of OFI-1 in a new form (price-level stacking with a path-dependent
  score). The OFI-1 result makes the prior poor at desk cost.

---

## B. Methods already tested in the repo, or only weakly new

| # | Source (title, URL, date) | What they do / claim (unverified) | US adaptation | Data held? | Novelty vs repo |
|---|---|---|---|---|---|
| B1 | 东证期货 国债期货月度跟踪 / 金融工程 (PDF, image-only; rules from search-index snippet), https://file.iyanbao.com/pdf/707a4-8fd391b2-51ac-4e77-bf86-c47f54bde8d8.pdf, file date 2024-03-07 | 日内动量: signal from the first 30 min, enter at the first 5-min VWAP after the first 30 min, exit at the 5-min VWAP before the close | ZN: sign(08:20-08:50) → enter at the 08:50-08:55 VWAP → exit at the 14:55-15:00 VWAP | yes | Already tested: M01 (batch 4) and W45 (Zhang, Wang and Li's Chinese bond intraday momentum, gross about zero). Only the VWAP fills differ. |
| B2 | same PDF | 尾盘动量: signal built before 15:00, enter in the last 5 min, exit 5 min after the next open (overnight) | ZN: sign(13:00-14:55) → enter at 14:55-15:00 → exit at the next 08:20-08:25 mean (or at the 18:00-18:05 reopen) | yes | Variant of cx057, SETMOM-1, ONI-1 and SEAS-2 round 2. The repo's overnight evidence (ONI-1 fade, SEAS-2 R2 long after a falling close) points the other way: reversal, not momentum. Low priority. |
| B3 | 国信 "债市高开（低开）后的机会", https://www.sohu.com/a/346222950_729274 (summary 2019-10-11) | After a big gap open, T continues one way; split AM/PM | ZN: if the 15:00→08:20 gap is large, follow it 08:20-15:00 | yes | Already tested as the mirror of SEAS-2 H2 (overnight reversal 08:20-15:00, val -0.178, so continuation was positive in already-seen validation). GAP-1 tested the Monday reopen gap fade. |
| B4 | 国信 周内效应和日内效应 (same page) | M-shaped intraday CGB returns: rallies around 10:00 and 14:30; pre-lunch 5 min strong; weekday effects by regime (bull: Thu/Fri up; bear: Mon/Tue down) | Hour-of-day book; day-of-week × regime | yes | Hour book already tested (SEAS-1, SEAS-2). Day-of-week × regime is untested but high snooping risk. The lunch effect does not transfer (no US lunch break). |
| B5 | 国信 经济金融数据公布时点的短期机会 (same page); CICC 通过经济数据预期差进行国债期货交易, 2022-06-02, http://vip.stock.finance.sina.com.cn/q/go.php/vReport_Show/kind/lastest/rptid/707573715261/index.phtml (body garbled) | Data above or below consensus → bonds move about 15 min; claimed win rate above 80%, mean above 0.10% | ZN 08:30 surprise sign → 15 min | **no consensus held** | Cannot test as written. The proxies are tested: GK-112 / GK-112C (first-minute sign, reverses) and INTRA-2 (rejected in holdout). |
| B6 | 国信 债券一级发行对期货短期交易的影响 (same page) | CGB auction yield vs the prior day's yield → futures direction around the 11:35 cutoff | Auction stop vs the prior close or 13:00 → ZN/ZF 13:01-15:00 | yes (auction results, FedInvest) | Already tested: AUC-3 (dealer-share surprise, wrong sign), AUCRES-1, AUCRV-1, AUC-1/2. |
| B7 | 国信 期货会员持仓分析 (same page); 国泰期货 分机构类型净持仓 (search snippet), https://www.fxbaogao.com/detail/4922834 | Rising net member/institution positions continue | CFTC TFF by category | yes (weekly) | Already tested: TFF-1, TFFAM-1, TFFSTIR-1, CTACRD-1. |
| B8 | 国信 收益率曲线投资交易笔记 (same page) | The funding rate (R007) leads the 10-1Y spread by about 19 trading days (2010-2018; 20 episodes); a funding × fundamentals 4-quadrant for 10-5Y and 10-2Y | 20-day change in SOFR−IORB or GC → ZT/ZN DV01-neutral steepener/flattener for 20 sessions | partly (SOFR from 2018; Fed operations held) | Variant of HLW-1, SLOPEMOM-1 and the STIR family. US funding is administered, so the transfer is weak. |
| B9 | 华安证券 利率周记 跨期价差策略在国债期货的应用 (周林冲, 洪子彦), 2025-09-09, https://fxbaogao.com/detail/5050816 | Calendar spread = funding + difference in delivery-option value; CTD-switch risk widens it; T spread has risen more often since 2024 | Spread vs CTD-switch probability | yes | Already tested: ROLL-2, RREV-1, ROLLFV-1. |
| B10 | wallstreetcn 美债反转还要等多久?CTA空头已达极端 (李佳, reporting JPMorgan), https://wallstreetcn.com/articles/3783190 (10/08, year not shown) | JPM trend model z near -2.5 to -3 means crowded CTA shorts; reversal would force short covering | EWMAC blend z beyond ±2.5, then a sign change → fade | yes | Variant of CTA-1 (trend-flip), CTACRD-1 (COT crowding fade) and TREND-1. |
| B11 | 东证期货 国债日频择时 (5144578, above), 风险资产 family | Equity risk premium, A-share breadth and option indicators time bonds (stock-bond seesaw) | ES daily breadth or drawdown → ZN next day | yes (ES) | Variant of XA-1 (intraday ES lead, rejected) and EQS-1 / EQDD-1. |
| B12 | 国泰君安 Indicator1 (3137360, above) | Long when the ask-one amount falls | Best-ask size | **no (book only from 2025)** | Not testable 2010-2024. |
| B13 | 东证 / bigquant 国债期货的"隔日反转"效应及择时策略构建, https://bigquant.com/square/paper/47922c03-f08e-4cbf-8e47-f5d3c081ba7b (2025-07-21); 国债期货量化系列七 (王冬黎, 文梦维, 2024-06-17), https://www.fxbaogao.com/detail/4349867 and https://bigquant.com/square/paper/2d1fa52c-26c6-4045-8c44-4268857c7f73 | Overnight reversal + weekday + intraday momentum composite: 7.11% a year, Sharpe about 2. Mid- and high-frequency factors (尾盘, 开盘缺口, 日内): TF out-of-sample Sharpe up to 2.54 | Rules not public | — | Too little detail to write a rule. The components map to SEAS-2, GAP-1, M01 and W45, all tested. |

## C. Chinese-market mechanisms that do not transfer

- **Price limits (涨跌停):** CFFEX daily limits (TS 0.5%, TF 1.2%, T 2%, TL 3.5%) shape tail and next-day
  behaviour. CME Treasuries have no comparable daily limit.
- **Lunch break and two-session day:** the "five minutes before the lunch close" effect and
  AM/PM-split gap rules (国信) have no US analog.
- **The cash market keeps trading after the futures close, and data come out after the close:** this
  is the core rationale for CICC tail reversal and for 东证 tail momentum. ZN trades almost 23 hours
  and US data come out at 08:30 inside RTH. Only settlement-window mechanics transfer.
- **Daily broker-level position disclosure (会员持仓):** CFTC is weekly and by category only. Rules
  that use named seats (国泰海通 lists Huatai, Everbright and others) cannot be built.
- **Hard to short cash, VAT/tax effects on CTD, and persistent futures discount:** these drive the
  Chinese basis, calendar-spread and reverse-arbitrage behaviour. US repo and specials markets differ,
  so the sign of A2 and A3 must be pre-registered both ways.
- **PBOC 09:20 open-market-operation announcements and R007/DR007 dynamics:** the US analogs (Fed
  operations, SOMA, repo facilities) are already in OPS-1, QE batches and the STIR family.
- **Auction design (CGB/CDB auctions with an intraday cutoff at 11:35; CDB results inside the
  session):** the US 13:00 auctions are already well covered.
- **Investor mix (banks and insurers as cash holders, a retail-heavy and prop-quant futures book),
  and A-share policy-news seesaw days:** regime-specific; treat any CGB statistic as a hypothesis
  only.

## D. The five most promising, in order

1. **A1 CICC tail-reversal persistence (2 of 3 days → next RTH):** new, 1-minute data held, cheap
   to run. Weak mechanism transfer.
2. **A2 net basis as an outright timing signal (东证 / 银河):** new use of the existing LBASIS
   build. Daily, data held. Both signs pre-registered.
3. **A4 non-news opening volume shock that is not reversed, then a 3-session hold (国泰海通):** new
   horizon. 1-minute data.
4. **A3 roll calendar-spread pressure → outright direction (国信):** new predictor on the existing
   ROLL-2 spread series. Low power (about 60 roll dates).
5. **A5 price and OI accelerating together (国泰君安 Indicator0 / 增仓上涨):** new. Settlements
   and OI are held.

A6 (CICC footprint stacking on 1-second bars) is the only order-flow idea with explicit thresholds.
OFI-1 makes its prior poor at desk cost.
