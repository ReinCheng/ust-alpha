NOTE FROM CLAUDE: 32 of your 65 round-6 citations failed; 24 are URLs that return 404 (checked again
through archive.org, which has no copy of most of them either, so they are not robot blocks). GM-404 is
the same non-existent Federal Reserve URL you gave for GM-137 in round 4. Your Source log lists
`site:` queries next to URLs, which suggests the URLs were composed rather than returned by search.
Rules from your standing memory apply: for each id, FIX only with a URL your search tool returned in
THIS run and a quote you can see on that page; otherwise RETRACT. A second failure counts against you.

ROLE: you submitted the ideas below in round 6 of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 32 entries FAILED.
You are accountable for each one.

For EACH id below do exactly one of:
- FIX: re-open the real source, then output the corrected full JSON object with the SAME id
  (correct url, a quote copied verbatim from that url, correct doi/arXiv, honest read_level and grade);
- RETRACT: if you cannot find a source that supports the idea, retract it.

Do not add new ideas. Do not change ids. Never invent a source to save an idea; a retraction is
fine, a second failed citation is recorded as a failure on your scorecard.

OUTPUT FORMAT (exactly):
1. one ```jsonl block with the corrected objects (same schema as your original round, attached contract);
2. one line `RETRACT: <id>, <id>, ...` (or `RETRACT: none`);
3. one line per id: `<id>: <what was wrong and what you changed>`.

FAILURES

- GM-404 [dead] Matched-Book Bilateral Repo Funding Advantage for OTR/OFR Cash RV Pods
  url: https://www.federalreserve.gov/econres/notes/feds-notes/recent-developments-in-hedge-funds-treasury-futures-and-repo-positions-is-the-basis-trade-back-20230830.htm
  doi_or_arxiv: -
  your quote: "since repo and reverse-repo are naturally matched, dealers can provide funding through the non-centrally cleared bilateral repo market"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-408 [quote_not_found] Cash-Futures Basis Disconnect & Variation-Margin Spiral Trigger
  url: https://www.financialresearch.gov/working-papers/files/OFRwp-21-01-hedge-funds-and-the-treasury-cash-futures-disconnect.pdf
  doi_or_arxiv: -
  your quote: "potential financial stability risks of the Treasury cash-futures basis trade, an arbitrage of pricing differences between the two Treasury markets."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-412 [dead] Cross-Market Sovereign Basis Spillover via Joint Repo & Futures OI Expansion
  url: https://www.bankofengland.co.uk/speech/2026/october/nathanael-benjamin-speech-at-isda-london-derivatives-trading-and-treasury-forum
  doi_or_arxiv: -
  your quote: "growth in hedge funds' gilt repo borrowing has coincided with increasing futures open interest, consistent with an expansion in basis trading activity."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-418 [unverifiable] Basis-Trade Fragility & Fed Intervention Backstop Asymmetry (Kashyap-Stein)
  url: https://www.imf.org/en/Publications/fandd/issues/2026/03/safeguarding-the-treasury-market-kashyap-stein
  doi_or_arxiv: -
  your quote: "The leading example is the cash-futures "basis trade," whereby a hedge fund buys cash Treasuries, sells Treasury futures, and finances the cash side"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-421 [dead] Simultaneous Leveraged Hedge-Fund Unwind Overwhelming Dealer Absorption
  url: https://publications.banque-france.fr/en/financial-stability-report-2025
  doi_or_arxiv: -
  your quote: "a significant price movement could force funds to unwind positions simultaneously, increasing volatility and weighing further on prices"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-423 [dead] Self-Clearing Hedge-Fund Basis Cost Advantage & Procyclical Margin Cushion
  url: https://www.risk.net/awards/7957631/clearing-house-of-the-year-cme-clearing
  doi_or_arxiv: -
  your quote: "probably will result in the overall cost of the trade coming down a little bit, for those people that can self-clear both futures and repo"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-424 [dead] Brevan Howard Macro Capital Allocation Mix (Directional vs Volatility vs DM Rates RV)
  url: https://www.bhmacro.com/site/assets/files/5469/bh_macro_interim_report_2026.pdf
  doi_or_arxiv: -
  your quote: "Directional, 72.0%. DM Rates, 9.0%. DM Bond RV, 2.9%. Volatility, 15.7%."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-425 [dead] Brevan Howard Derivative-Based DM Rates RV & Standalone Rates Volatility Sleeve
  url: https://www.bhmacro.com/site/assets/files/5469/bh_macro_interim_report_2026.pdf
  doi_or_arxiv: -
  your quote: ""DM Rates": relative value trading in developed interest rate markets, generally using derivative instruments."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-429 [dead] D. E. Shaw 2y/10y/30y Treasury Implied-Volatility Term-Structure Regime Signal
  url: https://www.deshaw.com/pdf/RunningLow.pdf
  doi_or_arxiv: -
  your quote: "presents the implied volatility of interest rates (in basis points) of each of the 2-, 10-, and 30-year U.S. Treasury yields"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-436 [unverifiable] Citadel Securities Firm Executable Off-the-Run UST Stream Compressing Cash RV Edge
  url: https://www.citadelsecurities.com/fixed-income-fx/
  doi_or_arxiv: -
  your quote: "offer a truly innovative 100% firm executable stream for both active and off-the-run U.S. Treasuries on Bloomberg and Tradeweb."
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-437 [dead] Core Mega-Pod Basis-Trade Syndicate (Citadel, Millennium, ExodusPoint, Capula)
  url: https://fortune.com/2023/05/26/hedge-funds-exploit-debt-crisis-basis-trade/
  doi_or_arxiv: -
  your quote: "The list includes Citadel, Millennium Management, ExodusPoint Capital Management and Capula Investment Management, according to people familiar with the matter."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-438 [dead] 10-Year USD Long Swap-Spread Trend & Extreme-Inversion Fade Signal
  url: https://www.hedgeweek.com/dollar-swap-spread-trade-gains-popularity-amid-us-treasury/
  doi_or_arxiv: -
  your quote: "10-year sector, where dollar swap spreads have widened in 19 of the past 26 sessions, peaking at 46 basis points inverted"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-439 [dead] SOFR Call Option Open-Interest Surge for Fed Rate-Cut Tail Hedging
  url: https://www.hedgeweek.com/hedge-funds-increase-rate-cut-hedges-amid-fears-of-fed/
  doi_or_arxiv: -
  your quote: "A surge in open interest in Secured Overnight Financing Rate (SOFR) call options points to growing demand for positions that would benefit"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-442 [dead] External-Pod Consolidation into Mega-Platforms (Jain Global -> Millennium)
  url: https://www.hedgeweek.com/jain-global-to-return-external-capital-and-shift-to-millennium-capital/
  doi_or_arxiv: -
  your quote: "Jain Global is to return external capital and transition to managing money exclusively for Millennium Management, led by Izzy Englander"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-443 [dead] Alphadyne $1.5B June 2021 5s30s Flattening Squeeze & Hawkish-Pivot Reversal
  url: https://markets.businessinsider.com/news/stocks/a-hedge-fund-reportedly-lost-1-5-billion-in-bond-market-short-squeeze-1030691515
  doi_or_arxiv: -
  your quote: "Alphadyne Asset Management, a New York-based hedge fund, reportedly lost $1.5 billion in a bond market short-squeeze"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-445 [dead] Taula Capital Concentrated Cross-Market Rates Drawdown & Spillover Signal
  url: https://www.businessinsider.com/diego-megia-taula-capital-hedge-fund-down-september-2026-10
  doi_or_arxiv: -
  your quote: "Diego Megia's $9 billion hedge fund Taula Capital. The firm's TSO fund — which runs a concentrated strategy that made a large bet on European interest rates"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-446 [dead] Haidar Capital High-Leverage Macro Rates Blowup (>32% Drawdown in March 2023)
  url: https://www.institutionalinvestor.com/article/2f03f7e6-df05-4f0e-b7e3-0597523f2b1d/haidars-hot-start-turns-cold-as-losses-mount-again
  doi_or_arxiv: -
  your quote: "April's loss was the worst since March 2023, when Haidar dropped more than 32 percent."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-447 [dead] Rokos Capital March 2023 Short-Rates Hit (-12%) & 50% Macro Risk-Cut Signal
  url: https://paragonalpha.com/hedge-funds-face-heavy-losses-and-scrutiny-as-market-upheaval-drives-banks-out-of-business/
  doi_or_arxiv: -
  your quote: "Market losses caused London-based Rokos Capital Management's annual decline to reach 12% as of March 24."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-448 [dead] Process-Based Pod Stop-Out & Reload Asymmetric Risk Rule
  url: https://www.efinancialcareers.com/news/2023/10/citadel-millennium-or-life-at-the-big-multistrategy-hedge-funds
  doi_or_arxiv: -
  your quote: "Risk limits are a source of debate and not a gilded cage"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-449 [dead] Macro/RV Rates Pod Churn & Forced Book Handover Risk (Verition)
  url: https://www.efinancialcareers.com/news/2026/10/verition-macro-rates-trader-departures
  doi_or_arxiv: -
  your quote: "Verition trimmed a trading run by two Goldman Sachs traders at the end of last year."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-450 [dead] Three-Tier Treasury Basis Ecosystem (Multi-Manager Pods vs Macro Carry vs HFT Micro-Arb)
  url: https://navnoorbawaresearch.com/p/how-hedge-funds-really-trade-the-30
  doi_or_arxiv: -
  your quote: "Multi-strategy platforms: Citadel, Millennium, ExodusPoint run dedicated "rates relative value" pods with basis as core mandate."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-451 [dead] Multi-Manager 5-7 Person Pod Cap & Crowding-by-Replication Risk
  url: https://navnoorbawaresearch.com/p/how-millennium-citadel-and-point72-structure-pods
  doi_or_arxiv: -
  your quote: "Pods cap at 5–7 people. Beyond this, coordination overhead exceeds incremental alpha."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-452 [unverifiable] Citadel GFI 30-Year Swap-Spread Liquidity Absorption (200-300k DV01 Axes)
  url: https://www.reddit.com/r/quant/comments/1byh10m/how_does_cit_distribute_funds_among_5_groups/
  doi_or_arxiv: -
  your quote: "We would regularly have small axes of 200-300k dv01 in 30y spreads and he would fill them without blinking an eye."
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: no readable text (blocked/JS))
- GM-453 [dead] Millennium Rates Pod P&L Scale & Bank-Alumni Spinout Footprint
  url: https://www.wallstreetoasis.com/forum/trading/best-rates-trading-hedge-funds
  doi_or_arxiv: -
  your quote: "What was Diego Megia's background before getting to MLP?"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-454 [dead] April 2025 'Liberation Day' Swap-Spread Blowup vs Basis-Trade Contagion Warning
  url: https://toptradersunplugged.com/how-bonds-quietly-built-the-modern-world-ft-robin-wigglesworth/
  doi_or_arxiv: -
  your quote: "it was more of a swap spread reds trade blow up than a basis trade blow up."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-455 [quote_not_found] Macro Funds as Structural Net Pay-Fixed Swap Users vs Flipping Quant/RV Pods
  url: https://www.hbs.edu/faculty/Pages/item.aspx?num=64843
  doi_or_arxiv: -
  your quote: "Macro funds have the largest net outstanding positions and primarily pay-fixed, similar to banks and corporations."
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-458 [dead] 20+ Year Principal vs Coupon STRIPS Cash Relative Value
  url: https://www.jennison.com/insights/undressing-the-strips-market
  doi_or_arxiv: -
  your quote: "Treasury STRIPS (Separate Trading of Registered Interest and Principal of Securities) are Treasury securities (notes and bonds) that have been 'stripped'"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-460 [unverifiable] Duration- & Convexity-Neutral Limited-Arbitrage FIRV Persistence Gate
  url: https://macrosynergy.com/research/fixed-income-relative-value/
  doi_or_arxiv: -
  your quote: "The causes of relative value are limited arbitrage capital and aversion to the risk of persistent divergence."
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- GM-462 [dead] Pharo Management Developed-vs-EM Rates Volatility Regime Rotation
  url: https://thehedgefundjournal.com/pharos-25-years-of-emerging-market-macro/
  doi_or_arxiv: -
  your quote: "especially relative to developed markets, where both interest rates and volatility were extremely low"
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-463 [dead] Month-End 0.11-Year Treasury Index Extension vs Supply-Driven Steepening Fade
  url: https://www.interest.co.nz/public-policy/131592/us-treasuries-mixed-curves-steeper-currency-markets-subdued
  doi_or_arxiv: -
  your quote: "10-year notes closed 3bp higher at 4.23%, despite month end buying related to the 0.11 US treasury index extension."
  problem: URL returns 404/410 or the host does not exist. (detail: HTTP 404)
- GM-464 [quote_not_found] 20-Year Treasury Auction Foreign-Demand Drop & Long-End Concession Rebound
  url: https://seekingalpha.com/news/4497350-20-year-treasury-auction-hits-record-yield-as-foreign-demand-plunges
  doi_or_arxiv: -
  your quote: "The $13B auction's 5.420% high yield marks the highest level for the 20-year tenor since its May 2020 reintroduction"
  problem: page fetched, but your evidence_quote does not appear in it.
- GM-465 [unverifiable] Named Star Basis-Trade PMs (ExodusPoint, Millennium, Citadel) Driving UST Futures Volatility
  url: https://www.hankyung.com/article/2023122115147
  doi_or_arxiv: -
  your quote: "엑소더스포인트 캐피털의 펀드매니저 조나단 호프만, 밀레니엄 매니지먼트의 존 보넬로, 시타델의 조나단 티퍼마스 등이다."
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
