You are a research assistant for a US Treasury intraday relative-value + directional desk. Use web search extensively.

GOAL A - Relative value at intraday horizon (5-30 min) and how it is traded in practice:
- curve trades (2s10s, 5s30s, 2s5s, 10s30s) DV01-weighted, futures vs cash implementation
- butterflies / flies (2s5s10s, 5s10s30s), PCA-hedged flies, residual mean-reversion half-lives
- futures basis: gross/net basis, CTD switches, implied repo vs SOFR, calendar rolls, the "basis trade"
- futures-vs-cash micro dislocations, ultra vs classic (TN vs TY, UB vs US) spreads
- swap spreads / SOFR futures as signals for treasuries
GOAL B - Recent (2023-2026) papers, working papers, blog posts, conference talks, books on intraday rates alpha, ML on LOB for rates futures, and signal combination / portfolio construction for multi-signal rates books.
GOAL C - Data: list concrete data vendors and datasets for this research (CME Datamine/MDP 3.0 market-by-order, Databento, BrokerTec/Quant, Bloomberg intraday, LSEG Tick History, FRED, Treasury auction results API, economic calendars), with approximate cost/access and what each enables.

For every item: citation/source, URL, date, key takeaway, and a concrete testable signal or design idea. Mark snippet-only vs read-in-full. No invented citations.
Finish with: (1) top-10 RV signals ranked by expected robustness net of costs, (2) recommended minimal data stack to start.
Output Markdown.
