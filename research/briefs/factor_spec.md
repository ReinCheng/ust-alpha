You are a senior quant researcher at a rates hedge fund. Do NOT edit files; answer in your final message only.

Write a precise, implementation-ready FACTOR SPECIFICATION for intraday (5-30 minute horizon) alpha in US Treasuries.
Instruments: CME futures TU, 3Y(Z3N), FV, TY, TN(UXY), TWE, US, WN(UB) and on-the-run cash 2y,3y,5y,7y,10y,20y,30y.
Assume available data: 1-second (or tick) top-of-book + trades for futures (aggressor side known), level-2 depth (10 levels), cash OTR mid yields from BrokerTec (1s), ES and NQ futures, USDJPY, Bund (FGBL) futures, SOFR futures, an economic-calendar table (event time, actual, consensus), and the auction calendar.

Produce 40+ factors grouped by family:
order flow / microstructure; momentum & reversal (multi-scale); cross-asset lead-lag; cross-tenor lead-lag; event-conditioned (pre/post macro releases, auctions, FOMC); seasonality (time-of-day, day-of-week, month-end, roll); volatility/liquidity regime (conditioners, not direct alpha); curve/fly RV (PCA residuals, z-scores); basis/CTD/implied repo.

For each factor give a YAML entry with keys:
  name, family, formula (exact, with window lengths and normalization), inputs, sample_freq, target (which instrument/structure and horizon: 5m/10m/15m/30m forward DV01-normalized return), expected_sign, economic_rationale, known_pitfalls (lookahead, stale quotes, roll, event contamination), tradable_as (outright / curve / fly / basis).
Then define: (a) the canonical TARGET construction (DV01-normalized forward returns in bp, roll-adjusted futures, handling of session breaks), (b) a feature-normalization standard (rolling robust z-score, causal only), (c) a list of 10 'conditioning variables' for regime-dependent signal weights.
Output as one Markdown document with YAML code blocks.
