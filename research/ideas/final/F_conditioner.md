# F_conditioner: Conditioners and regime filters (gate or size other trades)

86 ranked ideas (170 verified entries incl. duplicates), 20 rejected by peers. Scoring rule: `scripts/build_final_list.py`.


## Tier 1 (29)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | CX-010 | Pre-release jump hazard | 2/0/0 | 1.00 | A | 1-5 | ? | databento_buy |  | GK-098 |
| 2 | GK-178 | The same balance-sheet model flipped sign in 2008 versus 2020 | 2/0/0 | 0.93 | A | regime conditioner | no | paid_other |  | GK-173, GK-418, CL-027, GK-172, GM-155, CL-015, GM-136, GK-167, GK-174, GM-152, GK-001, GK-407, CL-026, GK-177, GM-135, GM-263, GK-034, CX-023 |
| 3 | GK-185 | Arbitrage spreads co-move only about 22 percent | 2/0/0 | 0.93 | A | regime conditioner | no | bloomberg |  | GK-186 |
| 4 | GK-409 | Coupon-settlement repo beta is about 10 bp only when Fed liquidity is scarce | 1/0/0 | 0.86 | B | daily conditioner | yes | free |  | GK-408, GK-410, GM-269 |
| 5 | GK-417 | Do not run bond momentum at the six- to twelve-month horizon | 1/0/0 | 0.86 | B | daily conditioner | yes | have_databento |  |  |
| 6 | GK-010 | Foreign-dealer tri-party withdrawal on the turn | 1/1/0 | 0.85 | A | daily conditioner | ? | free |  | CL-018, GK-311, GK-012, GM-303, GK-009, CX-232, GK-310, GK-404, GK-272, GK-273, GK-260, GK-013, CL-019, GK-261, GK-015 |
| 7 | CX-005 | Queue recovery failure | 1/1/0 | 0.85 | A | 5-15 | ? | databento_buy |  | GM-034, GM-035 |
| 8 | CX-011 | Discount flow after a detected jump | 1/1/0 | 0.85 | A | 5-15 | ? | databento_buy |  |  |
| 9 | CX-041 | Kalshi policy-distribution compression | 1/1/0 | 0.85 | A | 5-30 | ? | paid_other |  | GM-277 |
| 10 | CX-074 | Seconds spent with a depleted trading side | 1/1/0 | 0.85 | A | 5-15 | yes | have_databento |  | GK-115, GM-098 |
| 11 | CX-076 | Rolling liquidity-shock half-life | 1/1/0 | 0.85 | A | 5-30 | yes | have_databento |  |  |
| 12 | CX-095 | Use futures to flag stale Treasury option marks | 1/1/0 | 0.85 | A | 5-15 | no | databento_buy |  |  |
| 13 | CX-096 | Executable parity gaps as a liquidity alarm | 1/1/0 | 0.85 | A | 5-15 | no | databento_buy |  |  |
| 14 | CX-138 | Known flow events that improve hedge execution | 1/1/0 | 0.85 | A | 5-20 min | yes | have_databento |  |  |
| 15 | GK-011 | Sponsored-repo mix adds about 2bp to quarter-end SOFR | 1/1/0 | 0.85 | A | daily conditioner | ? | free |  |  |
| 16 | CL-032 | Liquidity residual: depth relative to what volatility predicts | 2/1/0 | 0.84 | B | 5-60 | yes | have_databento |  | GK-006 |
| 17 | CL-024 | The equity overnight drift died after 2021: re-test any rates overnight-drift idea before using it | 2/1/0 | 0.82 | A | overnight | no | have_databento |  | CL-025, GM-309, GM-077, CX-057 |
| 18 | GK-413 | Geared Treasury ETF rebalance is a small swap with dealers, not a UB print | 1/0/0 | 0.81 | D | daily conditioner | yes | free |  |  |
| 19 | GK-414 | Do not express stablecoin bill demand in the coupon curve | 1/0/0 | 0.80 | C | daily conditioner | no | free |  |  |
| 20 | GK-169 | Sponsored-repo growth flags the basis because OTR/OFR arb is matched | 1/1/0 | 0.78 | A | weekly conditioner | no | free |  | GK-003, GK-170, GM-137, GM-146, GK-175, CL-017, GK-071, GM-252, GK-035, GK-072, CX-126, GK-004, GK-107 |
| 21 | GM-162 | Hu-Pan-Wang Fitted-Curve Noise Dispersion as Intermediary Capital Stress Gate | 1/1/0 | 0.78 | A | daily conditioner | no | paid_other |  | GK-179 |
| 22 | CX-012 | Dealer-capacity stress beyond volatility | 1/1/0 | 0.71 | B | weekly conditioner | ? | free |  | GK-314 |
| 23 | CX-014 | Cross-segment repo balance-sheet premium | 1/1/0 | 0.71 | B | daily conditioner | ? | free |  |  |
| 24 | CX-020 | Money-fund lending above IORB | 1/1/0 | 0.71 | B | weekly conditioner | ? | unknown |  |  |
| 25 | CX-024 | Pension-funded-status receiver regime | 1/1/0 | 0.71 | B | monthly conditioner | ? | bloomberg |  |  |
| 26 | CX-206 | Policy skew as a next-session front-end asymmetry | 1/1/0 | 0.71 | B | daily conditioner | no | paid_other |  | GM-265 |
| 27 | CX-036 | Minutes-specific execution risk | 0/2/0 | 0.70 | A | 1-5 | ? | have_databento |  | CX-075 |
| 28 | GM-115 | Pre-Policy-Meeting T-2 Adverse-Selection & PIN Peak Conditioned by Forecast Dispersion | 0/2/0 | 0.70 | A | 5-30 | yes | have_databento |  |  |
| 29 | GM-125 | Time-Varying Extreme Tail-Index (Hill Estimator) Risk-Regime Indicator in Bond Futures | 0/2/0 | 0.70 | A | daily conditioner | yes | have_databento |  |  |

## Tier 2 (35)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | CX-307 | Shared implied liquidity in Treasury spread execution | 1/0/0 | 0.66 | D | 5-30 min | no | databento_buy |  |  |
| 2 | GK-275 | EFR keeps SOFR futures and swaps from diverging | 1/1/0 | 0.66 | D | execution filter | no | bloomberg |  | GK-276 |
| 3 | GK-014 | Year-end turn is pre-funded in late November | 1/1/0 | 0.65 | C | daily conditioner | ? | bloomberg |  |  |
| 4 | GK-282 | Low reserves delay the Fedwire Funds median payment by about an hour | 0/2/0 | 0.62 | A | daily conditioner | yes | free |  | GK-053, CX-019 |
| 5 | GM-092 | Lower-Bound Forward-Guidance Tenor-Sensitivity Reweighting Regime | 0/2/0 | 0.62 | A | daily conditioner | no | free |  | CX-234 |
| 6 | GM-093 | Bank Reserve-Buffer & Duration-Gap Net-Worth Transmission Conditioner | 0/2/0 | 0.62 | A | 30-60 | no | free |  | CX-249 |
| 7 | GM-097 | Incomplete Money-Market Hike Pass-Through Under Excess Liquidity & Collateral Scarcity | 0/2/0 | 0.62 | A | daily conditioner | no | free |  |  |
| 8 | GM-179 | Canadian CGB Basis-Trade Crowding ($51B/Month) as Cross-Market Global Basis Spillover Signal | 0/1/0 | 0.62 | A | 1-5 days | no | bloomberg |  |  |
| 9 | GM-239 | Inflation- vs Growth-Uncertainty Decomposition of Short-Rate Implied Volatility | 0/2/0 | 0.62 | A | 2-10 days | yes | paid_other |  |  |
| 10 | GM-243 | Collateral-Eligibility Segmentation in Repo Intermediation (MMF vs Dealer Flexibility) | 0/1/0 | 0.62 | A | 3-10 days | no | free |  | GM-249 |
| 11 | GK-095 | Stock-bond hedge breakdown as a regime | 1/1/0 | 0.59 | D | daily conditioner | ? | have_databento |  |  |
| 12 | GK-023 | eSLR headroom cut auction-day intraday volatility | 0/2/0 | 0.57 | C | daily conditioner | ? | have_databento |  | CX-013 |
| 13 | CX-133 | Term-premium disagreement gate for curve trades | 0/2/0 | 0.56 | B | 10-30 min with daily conditioner | no | unknown |  | GK-168, GM-160, GK-101 |
| 14 | CX-235 | Inflation-premium wedge between two- and ten-year OIS | 0/2/0 | 0.56 | B | daily conditioner | no | bloomberg |  |  |
| 15 | CX-252 | Mortgage spread residual after stripping refinancing option value | 0/2/0 | 0.56 | B | 1-2 sessions | no | bloomberg |  |  |
| 16 | GK-312 | G-SIB scores cut year-end derivatives by 3 to 5 percent | 0/2/0 | 0.56 | B | 10-15 days | no | paid_other |  |  |
| 17 | GM-079 | Three-Dimensional Intraday Liquidity Decomposition (Costs, Activity, Elasticity) | 0/2/0 | 0.56 | B | 5-30 | yes | have_databento |  | GM-099 |
| 18 | GM-182 | Short-Dated Collateral Repo Specialness Peak During Tightening Cycles (BoE Gilt Transfer) | 0/1/0 | 0.56 | B | regime conditioner | no | paid_other |  |  |
| 19 | GM-280 | Composite Money-Market Rate Deviation Index (O/N Repo + 1W FX Swap vs Policy Rate) | 0/2/0 | 0.56 | B | 1-5 days | no | paid_other |  |  |
| 20 | CX-097 | Liquidity divergence around options-market participation shifts | 0/1/1 | 0.55 | A | daily conditioner | no | free |  |  |
| 21 | GM-030 | Roll Implicit Effective Bid-Ask Spread & Serial Covariance Regime | 0/1/1 | 0.55 | A | 5-30 | ? | have_databento |  | GK-119, GK-118 |
| 22 | GM-027 | VPIN (Volume-Synchronized Probability of Informed Trading) | 0/1/1 | 0.55 | A | 5-30 | ? | have_databento |  |  |
| 23 | GK-031 | Fed blackout: no new speaker impulse after the second Saturday | 0/2/0 | 0.51 | D | daily conditioner | ? | free |  |  |
| 24 | GK-122 | Roll flow hides in TAS calendar spreads | 0/2/0 | 0.51 | D | daily conditioner | no | databento_buy |  |  |
| 25 | GK-154 | Roll tails are a front-end problem | 0/2/0 | 0.51 | D | daily conditioner | yes | have_databento |  | GK-152, GK-143 |
| 26 | GK-153 | Spot DV01 tails and forward DV01 tails disagree | 0/2/0 | 0.51 | D | daily conditioner | no | bloomberg |  |  |
| 27 | GK-126 | April 2025: Treasury yields up, Bund yields down | 0/2/0 | 0.50 | C | daily conditioner | no | paid_other |  | CX-224, GK-105 |
| 28 | GK-020 | Bill-supply surge did not cheapen bills versus SOFR | 0/2/0 | 0.50 | C | daily conditioner | ? | free |  |  |
| 29 | GK-124 | Unexpected Treasury supply lifts Bund yields for about 10 days | 0/2/0 | 0.50 | C | about 10 days | no | paid_other |  | GK-125 |
| 30 | GK-139 | China 10y basis mean-reversion won; the 5y lost | 0/2/0 | 0.50 | C | daily conditioner | no | bloomberg |  | GK-140 |
| 31 | GK-205 | A new ultra future's first-year fee holiday is a liquidity subsidy | 0/2/0 | 0.50 | C | first year after listing | no | free |  |  |
| 32 | GK-292 | China calendar-spread beta to price flipped sign after 2023 | 0/2/0 | 0.50 | C | regime filter | no | databento_buy |  |  |
| 33 | GK-416 | Turn MBS convexity signals off while borrowers are locked in | 0/1/0 | 0.50 | C | daily conditioner | no | free |  |  |
| 34 | GM-194 | Transaction-Based vs Indicative-Quote Yield Curve Residual Filter (Bank Indonesia 2026 Transfer) | 0/2/0 | 0.50 | C | daily data-hygiene filter | no | paid_other |  |  |
| 35 | GM-236 | SOMA Market-Function Purchase Regime Switch (Liquidity Stress vs Macro QE) | 0/2/0 | 0.50 | C | 1-5 days | no | free |  |  |

## Tier 3 (22)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GK-116 | Local lunch hole raises price impact | 2/0/0 | 0.93 | A | 5-30 | yes | have_databento | drop | GK-062 |
| 2 | CX-089 | Quote retreat without a volume surge | 1/1/0 | 0.71 | B | 5-20 | yes | have_databento | drop |  |
| 3 | CL-016 | Crowded hedge-fund steepeners as a flattening-squeeze risk | 0/3/0 | 0.49 | B | 1-5 days | yes | free |  | CX-127 |
| 4 | GM-052 | Optiver Realized-Vol Winning Features: Multi-Subwindow WAP RV & Cross-Instrument kNN Aggregation | 0/1/1 | 0.49 | B | 5-30 | ? | have_databento |  |  |
| 5 | CL-005 | Insurer-driven end-of-month return pattern (coupon Treasuries, futures, swaps) | 0/2/1 | 0.46 | B | daily conditioner | ? | have_databento |  |  |
| 6 | GK-016 | Year-end ON RRP jump means private cash is full | 0/1/1 | 0.42 | C | daily conditioner | ? | free |  |  |
| 7 | CX-045 | Beige Book wages versus demand divergence | 0/1/1 | 0.41 | B | daily conditioner | ? | free |  |  |
| 8 | GM-073 | Google Trends Macro Search-Volume Nowcasting (Unemployment & Inflation) | 0/1/1 | 0.41 | B | daily conditioner | ? | free |  | CX-046 |
| 9 | CX-047 | Satellite shipping supply disruption | 0/1/1 | 0.41 | B | weekly conditioner | ? | free |  |  |
| 10 | CX-147 | Small quote deterioration versus large-order capacity | 0/1/1 | 0.41 | B | 5-30 min | no | paid_other |  |  |
| 11 | GM-004 | OHLCV Intraday Momentum & Breakout Falsification Gate | 0/1/1 | 0.41 | B | 5-75 | ? | have_databento |  |  |
| 12 | GM-031 | SADF / GSADF Structural Break (Explosive Trend) Detector | 0/1/1 | 0.41 | B | 15-60 | ? | have_databento |  |  |
| 13 | GM-257 | Overnight Benchmark Flatlining Regime as Front-End Basis Vol Collapse Indicator | 0/1/1 | 0.41 | B | 2-10 days | no | free |  |  |
| 14 | CX-068 | Stress a one-leg fill before entering curve trades | 0/2/0 | 0.36 | D | 5-30 | yes | have_databento |  | GM-086 |
| 15 | CX-084 | Roll crossover can change the source of venue-wide risk | 0/2/0 | 0.36 | D | 5-20 | no | databento_buy |  |  |
| 16 | CX-090 | Low-float CTD on the incoming contract | 0/2/0 | 0.36 | D | daily conditioner | no | paid_other |  | GK-285 |
| 17 | GM-015 | Rolling Hurst Exponent & LOB Imbalance Relaxation Regime Filter | 0/1/1 | 0.35 | C | 5-30 | ? | have_databento |  |  |
| 18 | GM-317 | Segmented-Arbitrage Dual-State Allocator: Routing Specialist Cash-RV vs Funding-Arbitrage Risk Gates | 0/0/1 | 0.33 | A | 1-10 days | no | bloomberg |  |  |
| 19 | CX-064 | Equal-return paths with different travel distances | 0/1/1 | 0.29 | D | 5-20 | yes | have_databento |  | GK-150 |
| 20 | CX-065 | Volume concentration during a completed signal window | 0/1/1 | 0.29 | D | 5-20 | yes | have_databento |  |  |
| 21 | GK-148 | Bund 128.5 to 130 as a repeated sell zone | 0/1/1 | 0.23 | E | daily conditioner | no | paid_other |  |  |
| 22 | CX-083 | Negotiated-block activity versus screen participation | 0/1/1 | 0.21 | D | 5-30 | no | databento_buy |  |  |

## Rejected by peers (20)

| id | idea | why |
|---|---|---|
| CX-039 | Social-text divergence during Fed communications | agy: Social-media/Twitter divergence during Fed communications suffers from severe bot/noise contamination and paid firehose costs. \|\| grok: Social similarity to the statement is slower and noisier than the statement itself. |
| CX-228 | Policy transmission under concentrated derivatives exposures | agy: Requires confidential regulatory trade-repository derivatives-concentration filings (BoE EMIR style) unavailable to a desk. \|\| grok: Annual derivatives-concentration filings cannot be interacted with a two-minute policy window. |
| GM-016 | Real-Time Order-Flow Markov Entropy Volatility State Variable | codex: Sparse transition cells and bucket sensitivity make entropy hard to estimate across independent intraday regimes. \|\| grok: Markov entropy on one-second states needs a full trade feed we do not have. |
| GM-080 | Central-Bank Tightening Lagged Volatility Expansion Conditioner (2-3 Month Lag) | codex: The 60-day lag and 25 bp threshold are weakly motivated and share little independent variation. \|\| grok: A 60-day lagged two-year change is an arbitrary vol dummy. |
| CX-148 | Cash-collateral lending route for scarce Bonos | agy: Spanish Bono collateral-route switching adds minimal novelty beyond US SOMA/DVP/tri-party borrow optimization already covered. \|\| grok: A Bono collateral-route switch, including a haircut, has no observable US counterpart in specials. |
| CX-152 | New-issue collateral backstop near its size cap | agy: Swedish Riksgalden SEK20bn facility cap does not map cleanly onto US SOMA 90%/25% caps already captured in GM-139/GK-165. \|\| grok: Sweden's special-facility size cap has no US facility whose remaining capacity binds around reopenings. |
| GK-096 | Post-inversion steepener as the base case | agy: Speculative post-inversion steepener bias with arbitrary 20-day lookback; curve steepeners bleed heavy negative carry in inverted regimes. \|\| codex: Curve inversion history changes slowly and the release veto leaves an ordinary fade with additional fitted filters. |
| GM-072 | Truflation Daily Real-Time US Inflation Index (CPI Nowcast Conditioner) | codex: Mismatched CPI baskets can dominate the nowcast wedge and obscure a tradeable release surprise. \|\| grok: Truflation has not been a reliable lead on BLS CPI. Its daily wiggles are not a 5s30s bias. |
| GK-099 | Steepener needs 12 to 13 bp a quarter | agy: Grade E Twitter carry-hurdle heuristic (1.5bp/day share of 13bp/quarter) with no causal intraday alpha. \|\| codex: A quarterly hurdle cannot be pro-rated into a one-day edge. Carry and funding vary by date and package. |
| CX-071 | Funding-auction price dispersion versus injection size | agy: Chinese PBOC multi-price reverse-repo dispersion has no liquid, publicly bucketed US intraday counterpart. \|\| grok: US funding operations do not publish a dispersable book of accepted rates that leads the basis. The foreign-operation transfer has no US print. |
| CX-073 | Member concentration with a disclosure threshold | agy: China CFFEX conditional clearing-member concentration disclosure has no live US CME counterpart. \|\| grok: Clearing-member concentration above a disclosure threshold is too coarse and too late to trade. |
| CX-079 | Instability of an indicative JGB auction price | agy: JGB indicative auction crossing count has rare overlap with active US hours and weak spillover to UST. \|\| grok: Crossings of a JGB indicative auction price do not time a US hedge. |
| CX-080 | No clearing print as a price-discovery outage | agy: JGB failed-auction outage flag is ultra-rare and only relevant if a live JGB-to-UST cross-market model is running. \|\| grok: A JGB uncross flag is the wrong market and a data-quality anecdote. |
| CX-098 | Korean overnight curve when the spread book is unavailable | agy: Korean overnight KTB outright slope residual is too thin and indirect to generate net-of-cost UST signals. \|\| grok: A Korean overnight 3s10s residual, after US front and long futures, has had the US channel removed. There is nothing left to transfer. |
| CX-101 | Post-auction dealer purchase option moneyness | agy: Korean post-auction dealer purchase option has no direct US Treasury equivalent; spillover to UST duration is negligible. \|\| grok: The Korean post-auction dealer purchase option does not exist in the US auction, so the moneyness transfer has nothing to mark. |
| CX-157 | OAT settlement sparsity and invoice marks | agy: Eurex OAT sparse-print fallback settlement mechanic has minimal relevance to highly liquid CME Treasury futures settles. \|\| grok: OAT settlement sparsity is a European cash-market problem. |
| GK-089 | No bad bonds, only a rich price | agy: Unhedged systematic short TY gamma whenever MOVE > 70th pct invites catastrophic convexity blowups in high-vol rate regimes. \|\| codex: High MOVE is compatible with high forward realized vol. A percentile alone cannot price straddle carry. |
| GK-146 | B3 position limits force a reduction, not just extra margin | agy: Explicitly "No live US rule" (Brazilian B3 position-limit reduction); CME accountability notices are not publicly broadcast live. \|\| codex: No observable US liability trigger or timely participant-level notice defines the trade. |
| GM-070 | Kpler Real-Time Seaborne Crude & LNG Flows Inflation Conditioner | codex: Cargo-flow revisions and oil-price mediation leave a weak incremental Treasury link. \|\| grok: Seaborne crude and LNG surprises hit the oil curve first. A paid daily Kpler conditioner will not move breakevens ahead of that. |
| GK-060 | Warsh nominal-GDP rule as a 10y level anchor | agy: Grade E tweet-sourced macro level anchor (nominal GDP vs 10y yield); slow valuation heuristic useless for intraday auction sizing. \|\| codex: A GDP-nowcast-plus-inflation sum is an unstable nominal yield anchor with no auction-specific causal link. |
