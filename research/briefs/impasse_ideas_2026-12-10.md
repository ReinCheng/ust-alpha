ROLE: senior quantitative researcher giving a second opinion. You have no chat history; this brief is
all the context. Read the files named below if you can; do not edit anything.

CONTEXT: We research alpha for a US Treasury desk. Tradable: CME Treasury futures (ZT, Z3N, ZF, ZN,
TN, ZB, UB), cash Treasuries, SOFR futures, Fed funds futures. NOT tradable: options (inputs only),
foreign bonds. Target: a book of many uncorrelated sleeves with annual Sharpe 2-3, about USD 5k a day.
The desk's execution cost is very low (a ZN round trip at USD 3k DV01 is about 0.05 bp of yield;
larger orders cost more). The owner will not buy new data and cannot export Bloomberg data, so
**everything must come from data we already hold**.

Data on disk (2010-2024 unless stated; 2025-01-01 onward is sealed except for one-time pre-registered reads):
- futures 1-second and 1-minute bars for all Treasury roots, ES, CL, 6E, 6J, ZQ, SR3/Eurodollar strip;
  tick trades and top of book only for 2025-12..2026-12 (no history);
- FedInvest daily cash CUSIP prices 2011-07..2024 (300-390 CUSIPs a day), the Treasury securities
  master and auction results, Fed operations by CUSIP, Treasury buybacks, SOMA holdings, MSPD STRIPS;
- macro and funding: FRED series (VIX, TIPS breakevens, payrolls, CPI), NY Fed rates, SOMA securities
  lending, FR 2004 dealer positions and fails, OFR repo, ON RRP, the Daily Treasury Statement (TGA,
  tax receipts), CFTC TFF positioning, option chains and implied vols (inputs), Fed speeches text,
  FOMC calendar and SEP medians, BLS and 10:00 release calendars (dates and times only, no consensus
  forecasts), SEC EDGAR filing index, EPU index, foreign 10-year yields.

What 48 screening batches (about 3,000 rules, two independent builds each recently) found:
- Hand-designed sleeves overfit: books chosen on 2010-2022 score Sharpe 3.3-3.6 in sample and about
  0.3-0.45 on unseen 2023-2026.
- The only family that held out of sample is price-insensitive flow on public clocks (month-end
  index extension, FOMC, auctions).
- **CLOCKWF-1 held**: a machine that each January picks, from earlier years only, one cell per public
  clock out of 21 clocks x 4 windows x 12 futures instruments (strict rule: training Newey-West t
  >= 2.5, same sign in both halves) earned Sharpe 1.04 in 2019-2024 and 1.25 on unseen 2025-2026
  (t 1.76). A red-team audit found no bug; honest range about 1.1-1.6 on clean years. Edge about
  0.73 bp an event against an event sd of 6.2 bp: limited by noise, not cost; about USD 280 a day at
  3k DV01 a cell.
- The same machine on 19 market states (trend, volatility, equities, VIX, oil, dollar, funding,
  positioning) earned 0.90-1.06 in 2019-2024, uncorrelated with the clock book, but only 0.11-0.54
  on unseen 2025-2026.
- Failed: widening the clock menu (more noise), volatility sizing, ensembles of settings, minute
  windows around events, the clock machine on cash spreads (cost-bound), a cash cross-sectional
  ridge model (real ranking, but net Sharpe 0.4 after cash costs), every technical-analysis family,
  order-flow fades, curve/fly value, carry, momentum, positioning, macro composites, cross-asset
  leads, auction and supply cards, Fed-operation and STRIPS cards, filings, Treasury cash flows,
  text tone of speeches, repo/fails/reserve data.

TASK: Tell us how to find the most alpha with the data above. Specifically:
1. What are we doing wrong or missing in method (design, statistics, combination, sizing, risk)?
2. Give 5-10 concrete research directions we have NOT tried, each with: the mechanism or reason it
   could hold out of sample, the exact data it uses from the list above, a rule or a machine design,
   why it would be uncorrelated with the clock book, the expected edge per trade against cost, and
   how to test it honestly (we have no unseen historical years left for the clock and state
   families; new families may still use one pre-registered read of 2025-2026).
3. Is Sharpe 2-3 realistic with this data? If not, what is the realistic ceiling and what would
   change it?

CONSTRAINTS: no look-ahead; cite only sources you are sure exist (URL if you have one); be specific
and critical; say plainly when an idea is speculative.

OUTPUT: Markdown, sections 1-3 as above, under 1,500 words.
