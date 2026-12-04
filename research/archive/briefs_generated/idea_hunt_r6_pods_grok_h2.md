THIS RUN (Grok, half 2 of 2): the brief below is unchanged, but cover only STRATEGY AREAS 5-8 (STIR, rates vol, event and flow trading, how pods run the book) and the firms' role in them; another run covers areas 1-4. Return 20-40 objects numbered from GK-551. Write the answer in one pass and close each fenced block before starting the next; you have a hard 300-second answer deadline, so keep searching short.

ROLE: market researcher, round 6 of the idea hunt. This brief is sent WORD FOR WORD to all four
researchers (Codex, Grok, Gemini, Claude); your answers will be compared and cross-checked.

ID PREFIX AND FIRST NUMBER (use your own row): Codex CX-401, Grok GK-501, Gemini GM-401,
Claude CL-101. Number upward from there.

Follow the attached CONTRACT.md, CONTRACT_r3.md, CONTRACT_r4.md and CONTRACT_r6.md exactly. KNOWN_r6.md
lists the 736 ideas we already hold.

QUESTION: what do the famous hedge-fund pods and rates funds actually trade in US rates? Search the
whole public internet, in every language you can, and bring back each strategy with a verifiable
source, who it is tied to, its size, how it makes money and how it blows up.

FIRMS TO COVER (at least these; add others you find):
- Multi-manager platforms: Citadel (and Citadel Global Fixed Income), Millennium, Point72, Balyasny,
  ExodusPoint, Schonfeld, Verition, Hudson Bay, LMR, Eisler, Squarepoint, Jain Global, Walleye,
  Marshall Wace, Garda, and the bank-alumni platforms.
- Rates and macro funds: Brevan Howard, Rokos, Capula, Symmetry, Alphadyne, Element, Tudor, Caxton,
  Haidar, Graham, Kedalion, Arini, Laurion, Pharo, D. E. Shaw macro, Bridgewater, and Asian/European
  rates RV shops.

STRATEGY AREAS (each deeply, not one object each):
1. Cash-futures basis (long cash / short futures on repo): sizing, leverage and haircuts, sponsored
   and uncleared repo, CTD and delivery options, roll, the March 2020 unwind, margin changes, central
   clearing, the 2023-2025 boom and estimates of its size.
2. Swap spreads and invoice spreads: the 2024-2025 long-swap-spread trade (eSLR bets), the April 2025
   unwind, SOFR swaps vs futures, asset swaps.
3. Cash RV: on/off-the-run, fitted-curve rich/cheap by CUSIP, 20-year sector, old 30s, STRIPS, TIPS vs
   nominals, bills vs SOFR, new-issue and auction cycles, buyback-eligible bonds.
4. Curves and flies: DV01-neutral steepeners/flatteners and butterflies in cash and futures, carry and
   roll-down, data and supply-driven curve trades, cross-market RV (UST vs Bund, Gilt, JGB, ACGB).
5. STIR: SOFR and Fed Funds futures and options, FOMC meeting-date pricing, packs and flies, turn and
   quarter-end trades, SOFR-FF basis, cross-currency basis, Fed balance-sheet (QT end, RRP, SRF) trades.
6. Rates volatility: Treasury and SOFR options, swaptions, vol RV, event straddles, gamma and skew.
7. Event and flow trading: CPI/NFP/FOMC, auctions, refunding, month-end index extension, LDI and
   pension, Japanese lifers, mortgage convexity hedging, CTA positioning, ETF and LETF flows.
8. How pods run the book: stop-loss and drawdown rules, DV01 and VaR limits, holding periods, typical
   Sharpe, capacity, leverage from prime brokers and repo, why their trades crowd together, and what
   happens when several platforms cut the same risk at once.

WHERE TO LOOK (all of these; report counts in `## Where I searched`):
- Press: Bloomberg, FT, WSJ, Reuters, Risk.net, Institutional Investor, Hedge Fund Alert, Business
  Insider, Absolute Return, eFinancialCareers, Nikkei, Caixin, Korean and European financial press.
- Official and research: Fed (FSR, FEDS Notes), NY Fed (Liberty Street), OFR (hedge fund monitor,
  briefs), SEC Form PF statistics, CFTC TFF, BIS Quarterly Review, IMF GFSR, BoE, FSB, TBAC, academic
  papers on the basis trade, swap spreads, hedge-fund Treasury holdings.
- Practitioners: podcasts and transcripts (Odd Lots, Macro Hive, Top Traders Unplugged, Market Huddle,
  Bloomberg Masters in Business, Capital Allocators), conference talks, books by ex-rates traders,
  Substack newsletters, X threads by rates traders, LinkedIn posts.
- Forums and communities: Wall Street Oasis, Reddit (r/quant, r/fixedincome, r/hedgefund,
  r/financialcareers, r/bonds), Blind, QuantNet, Elite Trader, Glassdoor interview reports, Zhihu
  知乎, Xueqiu 雪球, WeChat articles that have a public URL, Japanese note.com and 5ch, Korean blogs.
- Job ads that describe a rates pod's strategy (they often name instruments and holding periods).

DEPTH BAR:
- Prefer the specific over the generic: a named firm, a size ($bn, DV01, leverage), a date, a
  holding period, a loss, a rule ("5% drawdown, half the capital cut").
- For every pod strategy, also look for the footprint we could observe in data (CFTC leveraged-fund
  shorts, CME open interest, OFR repo data, swap-spread and basis moves, auction allotments to
  investment funds), and the dated episodes when the trade crowded or unwound.
- For each object, `signal_definition` must turn the strategy into something we can test causally on
  US rates: either the trade itself, or a signal from the footprint (e.g. "fade swap spreads after a
  3-sigma one-day widening while CFTC leveraged shorts are above the 90th percentile").
- Where sources disagree (e.g. on the size of the basis trade), report both.

QUANTITY: 40-80 objects. Self-judge every one honestly. Answer in English except evidence_quote
(original language). Read-only: do not edit files or run commands that change anything.
