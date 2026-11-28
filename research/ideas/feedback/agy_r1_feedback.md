ROLE: you submitted the ideas below in round 1 of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 25 entries FAILED.
You are accountable for each one.

For EACH id below do exactly one of:
- FIX: re-open the real source, then output the corrected full JSON object with the SAME id
  (correct url, a quote copied verbatim from that url, correct doi/arXiv, honest read_level and grade);
- RETRACT: if you cannot find a source that supports the idea, retract it.

Do not add new ideas. Do not change ids. Never invent a source to save an idea; a retraction is
fine, a second failed citation is recorded as a failure on your scorecard.

OUTPUT FORMAT (exactly):
1. one ```jsonl block with the corrected objects (same schema as round 1, attached contract);
2. one line `RETRACT: <id>, <id>, ...` (or `RETRACT: none`);
3. one line per id: `<id>: <what was wrong and what you changed>`.

FAILURES

- GM-001 [unverifiable] Session VWAP Trend-Cross Breakout
  url: https://ssrn.com/abstract=4631351
  doi_or_arxiv: -
  your quote: "initiates long positions when price is above the VWAP and short positions when it falls below the VWAP"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-002 [quote_not_found] Event-Anchored VWAP (AVWAP) Deviation
  url: https://www.luxalgo.com/library/indicator/anchored-vwap/
  doi_or_arxiv: -
  your quote: "Anchored VWAP (AVWAP) is a volume-weighted average price whose calculation starts at a bar you choose"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-003 [unverifiable] 5-Minute Opening Range Breakout (ORB) with Relative Volume Filter
  url: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4729284
  doi_or_arxiv: -
  your quote: "Opening Range Breakout"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-006 [unverifiable] Market Profile (TPO) Value Area & Acceptance/Rejection
  url: https://www.cmegroup.com/education/glossary.html
  doi_or_arxiv: -
  your quote: "Market Profile is an analytical tool that organizes price and time information to reveal trends and patterns"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-007 [dead] Cumulative Volume Delta (CVD) Price-Flow Divergence
  url: https://bookmap.com/knowledge-base/cumulative-volume-delta/
  doi_or_arxiv: -
  your quote: "Cumulative Volume Delta (CVD) shows the cumulative difference between buying and selling aggressor volume over time."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-008 [dead] Bollinger-inside-Keltner (TTM) Volatility Squeeze
  url: https://quanterlab.com/research/the-calm-before-more-calm-the-ttm-squeeze-the-bollinger-squeeze-and-volatility-clustering-in-twenty-years-of-s-p-500-stocks
  doi_or_arxiv: -
  your quote: "Does a big move follow a squeeze? Not much."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-009 [dead] Short-Lookback RSI / Stochastic / Williams %R Mean Reversion
  url: https://statoasis.com/overfit/rsi-vs-stochastic-vs-williams
  doi_or_arxiv: -
  your quote: "Which oscillator you pick barely matters; which setup you trade does."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-011 [quote_not_found] Ichimoku Cloud (Tenkan/Kijun/Kumo) Multi-Horizon Midpoint Trend
  url: https://doi.org/10.17549/gbfr.2022.27.5.17
  doi_or_arxiv: 10.17549/gbfr.2022.27.5.17
  your quote: "We show that the Ichimoku Cloud can forecast stock returns in the U.S., Canada, Germany, and U.K."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-015 [id_mismatch] Rolling Hurst Exponent & LOB Imbalance Relaxation Regime Filter
  url: https://arxiv.org/abs/0712.2910
  doi_or_arxiv: arXiv:0712.2910
  your quote: "we calculate the Hurst exponent and inverse statistics for the price time series taken from a range of futures indices"
  problem: your DOI/arXiv id resolves to a DIFFERENT work. (detail: id resolves to: Applications of physical methods in high-frequency futures markets)
- GM-016 [id_mismatch] Real-Time Order-Flow Markov Entropy Volatility State Variable
  url: https://arxiv.org/abs/2512.15720
  doi_or_arxiv: arXiv:2512.15720
  your quote: "conditioning on entropy below the 5th percentile increases subsequent 5-minute absolute returns by a factor of 2.89"
  problem: your DOI/arXiv id resolves to a DIFFERENT work. (detail: id resolves to: Hidden Order in Trades Predicts the Size of Price Moves)
- GM-017 [quote_not_found] Intraday Realized Skewness & Realized Kurtosis Across Curve Tenors
  url: https://doi.org/10.1016/j.jfineco.2015.02.009
  doi_or_arxiv: 10.1016/j.jfineco.2015.02.009
  your quote: "Does realized skewness predict the cross-section of equity returns"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-018 [unverifiable] Overnight-to-Intraday (CO-OC) Gap Reversal in Futures
  url: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2730304
  doi_or_arxiv: -
  your quote: "Market Closure and Short-Term Reversal"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-021 [quote_not_found] Microsoft Qlib Alpha158 / Alpha360 Feature Factory
  url: https://github.com/microsoft/qlib
  doi_or_arxiv: arXiv:2009.11189
  your quote: "Alpha158 is a tabular dataset. Each feature are carefully designed by human"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-023 [dead] pandas-ta Extended Intraday Volatility & Volume Feature Library
  url: https://github.com/twopirllc/pandas-ta
  doi_or_arxiv: -
  your quote: "Pandas TA is an easy to use Python 3 Pandas Extension with 130+ Indicators"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-028 [quote_not_found] Rolling Intraday Kyle's Lambda (Price Impact Slope)
  url: https://doi.org/10.2307/1913210
  doi_or_arxiv: 10.2307/1913210
  your quote: "Continuous Auctions and Insider Trading"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-029 [quote_not_found] Intraday Amihud Illiquidity Ratio & Curve Liquidity Spread
  url: https://doi.org/10.1016/S1386-4181(01)00024-6
  doi_or_arxiv: 10.1016/S1386-4181(01)00024-6
  your quote: "Illiquidity and Stock Returns: Cross-Section and Time-Series Effects"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-060 [quote_not_found] Numerai Feature Neutralization & Era Boosting for Regime Robustness
  url: https://github.com/numerai/example-scripts
  doi_or_arxiv: -
  your quote: "Learn how to measure feature risk and control it with feature neutralization."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-062 [quote_not_found] Polymarket CLOB Real-Time Macro, Tariff & Policy Probability Feed
  url: https://docs.polymarket.com/
  doi_or_arxiv: -
  your quote: "Official documentation for developers building with Polymarket"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-064 [unverifiable] CME DataMine BrokerTec Cash UST & MDP 3.0 Historical Tick Archive
  url: https://www.cmegroup.com/market-data/datamine-historical-data.html
  doi_or_arxiv: -
  your quote: "robust historical data across CME Group's diverse futures and options products, including settlements, market by order, PCAP, and cash markets"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-065 [unverifiable] CME Treasury CVOL (Implied Volatility, Skew & Up/Down Variance) Feed
  url: https://www.cmegroup.com/market-data/cme-group-volatility-indexes.html
  doi_or_arxiv: -
  your quote: "a robust measure of 30-day implied volatility derived from deeply liquid options on Treasury futures"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-067 [unverifiable] Bloomberg Event-Driven Feeds (EDF) Machine-Readable Macro & News Analytics
  url: https://www.bloomberg.com/professional/product/event-driven-feeds/
  doi_or_arxiv: -
  your quote: "deliver real-time, machine-readable data—including breaking headlines, exclusive global coverage, structured financial data, news analytics"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-069 [unverifiable] Accern (Wand AI) Unstructured Financial & Macro NLP Event Extraction
  url: https://accern.com/
  doi_or_arxiv: -
  your quote: "The Accern NoCodeNLP Platform empowers citizen data scientists to extract insights from unstructured text data"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: URLError: <urlopen error [SSL: TLSV1_ALERT_INTERNAL_ERROR] tlsv1 alert internal error (_ssl.c:1035)>)
- GM-074 [quote_not_found] Nasdaq Data Link (Quandl) & Quiver Quantitative Alt-Data Feeds
  url: https://www.quiverquant.com/api/
  doi_or_arxiv: -
  your quote: "Alternative Data API for Investors | Congress, Insider and 13F Trades"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-076 [dead] Unusual Whales & SpotGamma Intraday Options Flow / Dealer Gamma Exposure (GEX)
  url: https://unusualwhales.com/api
  doi_or_arxiv: -
  your quote: "100+ endpoints for options flow, dark pool, congressional trading, Greek exposure, volatility, stock fundamentals"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-077 [unverifiable] NY Fed Overnight Drift & Asymmetric Inventory-Risk Reversal Conditioner
  url: https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3546173
  doi_or_arxiv: -
  your quote: "The Overnight Drift"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
