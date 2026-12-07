# Technical analysis: learning path, evidence and the full signal catalogue

Written 2026-12-07 at the owner's request: start from bars and technical analysis rather than the
order book (the owner's experience: order-book imbalance predicts the next tick, not the next five
minutes), learn the field from beginner to advanced, and go through every potential technical
signal systematically. This file is the map; `catalogue.md` lists every rule with its textbook
default parameters; the screen is pre-registered in `research/signals/L0/batch_2026-12-07_ta.md`.

## 1. Learning path

**Beginner: vocabulary and chart reading.**
- J. Murphy, *Technical Analysis of the Financial Markets* (NYIF, 1999): the standard reference for
  trend, support and resistance, chart patterns, moving averages, oscillators, volume and open
  interest, intermarket analysis. Book lists rank it first, for beginner to intermediate.
- M. Pring, *Technical Analysis Explained*: the same ground with more on momentum and cycles.
- StockCharts ChartSchool and the CMT Level I curriculum (theory, markets, indicators, chart
  construction, confirmation, cycles, system testing): free or cheap structured syllabi
  ([CMT program](https://cmtassociation.org/cmt-program)).

**Intermediate: indicators as formulas and patterns as statistics.**
- J. W. Wilder, *New Concepts in Technical Trading Systems* (1978): RSI, ATR, ADX/DMI, Parabolic
  SAR, with the default parameters still used everywhere.
- T. Bulkowski, *Encyclopedia of Chart Patterns*: frequencies and failure rates of chart patterns.
- S. Nison, *Japanese Candlestick Charting Techniques*: candlestick definitions.
- J. Dalton, *Mind over Markets*: Market Profile, value area, initial balance, day types (the
  auction view used by many futures pit and screen traders).

**Advanced: systems, testing and skepticism.**
- P. Kaufman, *Trading Systems and Methods*: trend, mean-reversion and breakout systems as code,
  adaptive averages (KAMA, efficiency ratio), testing practice.
- D. Aronson, *Evidence-Based Technical Analysis* (2007): treats each rule as a hypothesis, data
  mining bias, White's Reality Check; the closest book to how this project works.
- CMT Levels II-III (momentum, oscillators, behavioural finance, integration into decisions).

## 2. What the academic evidence says (short)

- **Daily rules, broad markets.** Brock, Lakonishok and LeBaron (1992) found moving-average and
  range-breakout rules profitable on the Dow 1897-1986. Sullivan, Timmermann and White (1999) showed
  most of that disappears after correcting for data snooping with the Reality Check
  ([paper](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf));
  Bajgrowicz and Scaillet (2012, JFE) found false discoveries dominate and transaction costs remove
  the rest ([RePEc](https://ideas.repec.org/a/eee/jfinec/v106y2012i3p473-491.html)).
- **Futures.** Park and Irwin's survey (2007, J. Econ. Surveys) finds technical rules were
  profitable in FX and commodity futures mainly before the 1990s; their reality-check study of 17
  US futures 1985-2004 finds rules generally not profitable after correcting for data snooping
  ([J. Futures Markets 2010](https://ideas.repec.org/a/wly/jfutmk/v30y2010i7p633-659.html)).
- **FX** is the exception with modern evidence: Hsu, Taylor and Wang (2016) find predictability among
  21,000 rules with a stepwise SPA test, though other studies with the same test find little.
- **Chart patterns.** Lo, Mamaysky and Wang (2000, JF) automate pattern recognition with kernel
  regression and find some patterns carry incremental information in US stocks 1962-96
  ([NBER w7613](https://www.nber.org/papers/w7613)). Their algorithm makes patterns testable.
- **Candlesticks.** Marshall, Young and Rose (2006/07) find no value on Dow stocks; Duvinage, Mazza and
  Petitjean (2013) find none after costs on 5-minute Dow stocks.
- **Intraday momentum is the best-documented intraday technical effect.** Gao, Han, Li and Zhou
  (2018, JFE): the first half-hour return predicts the last half-hour in the S&P 500 ETF.
  Baltussen, Da, Lammers and Martens (2021, JFE): the rest-of-day return predicts the last 30 minutes
  in futures across asset classes 1974-2020, **including 16 bond futures**, attributed to gamma
  hedging by option dealers and leveraged ETFs
  ([working paper](https://www3.nd.edu/~zda/intramom.pdf)).
- **Opening-range breakout.** Zarattini, Barbon and Aziz (2024) report a profitable 5-minute ORB on
  "stocks in play"; independent replications on index futures reproduce the gross edge but find net
  zero ([replication](https://www.mql5.com/en/blogs/post/776235)). A pre-registered replication of 50
  published intraday futures rules with a Reality Check finds the best one fades after publication
  ([GitHub](https://github.com/NostroBenJ/intraday-strategy-replication)).
- **No rigorous study of intraday technical rules on Treasury futures** turned up in our search.
  VWAP, pivot points, Market Profile and Fibonacci have practitioner material only.

**What this means for the scan.** The field has thousands of rules and most published successes do
not survive multiple-testing correction or costs. So the scan must (a) use each rule's textbook
default parameters, never tuned; (b) count every rule, bar size and contract as a trial; (c) judge
the whole family with a data-snooping test (Hansen SPA / Romano-Wolf stepdown, and the false
discovery rate), not the best single t; (d) charge the desk cost on every order.

## 3. Our own results that bear on technical analysis

- MOM-1 (EMA trend) and MOM-2 (30-minute breakout) in quiet ZN hours lost before costs on 1-minute
  bars (`research/signals/L0/claude/REPORT_b4.md`); a midrange-fill check ruled out bid-ask bounce.
- XA-1's gross edge was ZN's own short reversal; OFI-1 (order-flow imbalance) decayed in seconds.
- None of these used 5-60 minute bars, session levels (VWAP, prior-day range, opening range,
  pivots, value area), oscillators, volume, candles or chart patterns. Those are the gaps.

## 4. Families in the catalogue

1. Trend following (moving averages, MACD, channels, ADX, SAR, Supertrend, Ichimoku, regression
   slope, adaptive averages, time-series momentum).
2. Oscillators and mean reversion (RSI, Connors RSI(2), stochastics, Williams %R, CCI, Bollinger %B,
   z-score, IBS, MFI, divergences).
3. Volatility and range (squeeze, NR7, inside bars, range expansion, ATR bands).
4. Session levels and auction (opening range, initial balance, prior-day high/low and close,
   overnight range, floor pivots, VWAP and its bands, Market Profile value area and the 80% rule,
   round numbers, gaps).
5. Intraday momentum (first half-hour to last half-hour; rest-of-day to last 30 minutes).
6. Volume (OBV, volume spikes, Chaikin money flow, accumulation/distribution).
7. Candlesticks (engulfing, hammer and shooting star, doji, three soldiers or crows, stars).
8. Chart patterns by the Lo-Mamaysky-Wang algorithm (head and shoulders, double tops and bottoms,
   triangles, rectangles, broadening) and flags.
9. Multi-timeframe combinations (higher-timeframe trend with lower-timeframe pullback entries).
10. Intermarket (ES, and others if held).

Left out on purpose, because they cannot be written as a rule without discretion: Elliott wave
counts, Gann angles, hand-drawn trendlines. Fibonacci retracements are included once, mechanically.

## Daily and weekly technicals for TY and UXY (Grok, 2026-12-07)

`grok/daily/cards.md` and `grok/daily/sources.md`: outside evidence on bond trend following after
2010, daily rules on Treasury futures, image-based chart reading, conditioning and dated failures
(2010-2018, March 2023). Intake by Claude: the ranked list agrees with TREND-1 (closed, rejected):
the only rule with repeated support is the slow 9-12 month sign, and it must beat always-long on
TY's own price after desk cost; no published TY or UXY evidence supports pattern, oscillator,
pivot or round-number rules. No new L0 card follows from it.
