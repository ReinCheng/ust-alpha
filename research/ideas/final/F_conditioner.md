# F_conditioner: Conditioners and regime filters (gate or size other trades)

112 ranked ideas (171 verified entries incl. duplicates), 0 rejected by peers. Scoring rule: `scripts/build_final_list.py`.


## Tier 1 (27)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | also covers |
|---|---|---|---|---|---|---|---|---|---|
| 1 | CL-032 | Liquidity residual: depth relative to what volatility predicts | 1/0/0 | 0.94 | B | 5-60 | yes | have_databento | GK-006 |
| 2 | CL-008 | MBS convexity amplification conditioner | 1/0/0 | 0.93 | A | daily conditioner | ? | free | GK-047, GK-048, GK-049, GK-050 |
| 3 | GK-175 | Basis traders are most of hedge-fund Treasury risk and repo | 1/0/0 | 0.93 | A | weekly conditioner | no | paid_other | GK-004, GK-071, GK-035, GK-072 |
| 4 | GK-116 | Local lunch hole raises price impact | 1/0/0 | 0.93 | A | 5-30 | yes | have_databento | GK-062 |
| 5 | GK-173 | Since 2024 the basis book stalled and the swap trade grew the repo | 1/0/0 | 0.93 | A | quarterly conditioner | no | free | GM-136, GK-172, GK-174, GM-152 |
| 6 | GK-178 | The same balance-sheet model flipped sign in 2008 versus 2020 | 1/0/0 | 0.93 | A | regime conditioner | no | paid_other |  |
| 7 | GM-162 | Hu-Pan-Wang Fitted-Curve Noise Dispersion as Intermediary Capital Stress Gate | 1/0/0 | 0.93 | A | daily conditioner | no | paid_other | GK-179 |
| 8 | GK-185 | Arbitrage spreads co-move only about 22 percent | 1/0/0 | 0.93 | A | regime conditioner | no | bloomberg | GK-186 |
| 9 | GM-028 | Rolling Intraday Kyle's Lambda (Price Impact Slope) | 1/0/0 | 0.86 | B | 5-30 | ? | have_databento | GK-117, GM-029 |
| 10 | GK-014 | Year-end turn is pre-funded in late November | 1/0/0 | 0.80 | C | daily conditioner | ? | bloomberg |  |
| 11 | CX-005 | Queue recovery failure | 0/0/0 | 0.70 | A | 5-15 | ? | databento_buy | GM-034, GM-035 |
| 12 | CX-010 | Pre-release jump hazard | 0/0/0 | 0.70 | A | 1-5 | ? | databento_buy | GK-098 |
| 13 | CX-011 | Discount flow after a detected jump | 0/0/0 | 0.70 | A | 5-15 | ? | databento_buy |  |
| 14 | CX-036 | Minutes-specific execution risk | 0/0/0 | 0.70 | A | 1-5 | ? | have_databento |  |
| 15 | CX-041 | Kalshi policy-distribution compression | 0/0/0 | 0.70 | A | 5-30 | ? | paid_other | GM-277 |
| 16 | CX-074 | Seconds spent with a depleted trading side | 0/0/0 | 0.70 | A | 5-15 | yes | have_databento | GM-098, GK-115 |
| 17 | CX-075 | High-volume releases with poor executable depth | 0/0/0 | 0.70 | A | 5-15 | yes | have_databento |  |
| 18 | CX-076 | Rolling liquidity-shock half-life | 0/0/0 | 0.70 | A | 5-30 | yes | have_databento |  |
| 19 | CX-095 | Use futures to flag stale Treasury option marks | 0/0/0 | 0.70 | A | 5-15 | no | databento_buy |  |
| 20 | CX-096 | Executable parity gaps as a liquidity alarm | 0/0/0 | 0.70 | A | 5-15 | no | databento_buy |  |
| 21 | CX-097 | Liquidity divergence around options-market participation shifts | 0/0/0 | 0.70 | A | daily conditioner | no | free |  |
| 22 | CX-138 | Known flow events that improve hedge execution | 0/0/0 | 0.70 | A | 5-20 min | yes | have_databento |  |
| 23 | GK-011 | Sponsored-repo mix adds about 2bp to quarter-end SOFR | 0/1/0 | 0.70 | A | daily conditioner | ? | free |  |
| 24 | GM-030 | Roll Implicit Effective Bid-Ask Spread & Serial Covariance Regime | 0/1/0 | 0.70 | A | 5-30 | ? | have_databento | GK-119, GK-118 |
| 25 | GM-027 | VPIN (Volume-Synchronized Probability of Informed Trading) | 0/1/0 | 0.70 | A | 5-30 | ? | have_databento |  |
| 26 | GM-115 | Pre-Policy-Meeting T-2 Adverse-Selection & PIN Peak Conditioned by Forecast Dispersion | 0/1/0 | 0.70 | A | 5-30 | yes | have_databento |  |
| 27 | GM-125 | Time-Varying Extreme Tail-Index (Hill Estimator) Risk-Regime Indicator in Bond Futures | 0/1/0 | 0.70 | A | daily conditioner | yes | have_databento |  |

## Tier 2 (51)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | also covers |
|---|---|---|---|---|---|---|---|---|---|
| 1 | GM-052 | Optiver Realized-Vol Winning Features: Multi-Subwindow WAP RV & Cross-Instrument kNN Aggregation | 0/1/0 | 0.64 | B | 5-30 | ? | have_databento |  |
| 2 | CL-024 | The equity overnight drift died after 2021: re-test any rates overnight-drift idea before using it | 0/1/0 | 0.62 | A | overnight | no | have_databento | GM-077, CL-025 |
| 3 | GK-314 | Dealer balance sheet per Treasury dollar is a quarter of 2007 | 0/1/0 | 0.62 | A | weekly conditioner | no | free | CX-012 |
| 4 | GK-282 | Low reserves delay the Fedwire Funds median payment by about an hour | 0/1/0 | 0.62 | A | daily conditioner | yes | free | CX-019, GK-053 |
| 5 | GM-093 | Bank Reserve-Buffer & Duration-Gap Net-Worth Transmission Conditioner | 0/1/0 | 0.62 | A | 30-60 | no | free | CX-249 |
| 6 | GK-027 | Post-auction inventory is gone in three to five days | 0/1/0 | 0.62 | A | daily conditioner | ? | free |  |
| 7 | GK-169 | Sponsored-repo growth flags the basis because OTR/OFR arb is matched | 0/1/0 | 0.62 | A | weekly conditioner | no | free | GK-170 |
| 8 | GM-092 | Lower-Bound Forward-Guidance Tenor-Sensitivity Reweighting Regime | 0/1/0 | 0.62 | A | daily conditioner | no | free |  |
| 9 | GM-097 | Incomplete Money-Market Hike Pass-Through Under Excess Liquidity & Collateral Scarcity | 0/1/0 | 0.62 | A | daily conditioner | no | free |  |
| 10 | GM-239 | Inflation- vs Growth-Uncertainty Decomposition of Short-Rate Implied Volatility | 0/1/0 | 0.62 | A | 2-10 days | yes | paid_other |  |
| 11 | GK-003 | Do not assume a basis-trade unwind when repo is stable | 0/1/0 | 0.57 | C | daily conditioner | ? | free | CL-017, CX-126, GM-252, GK-107 |
| 12 | GK-023 | eSLR headroom cut auction-day intraday volatility | 0/1/0 | 0.57 | C | daily conditioner | ? | have_databento | CX-013 |
| 13 | CL-005 | Insurer-driven end-of-month return pattern (coupon Treasuries, futures, swaps) | 0/1/0 | 0.56 | B | daily conditioner | ? | have_databento |  |
| 14 | CX-049 | Foreign Treasury flow and supply absorption | 0/0/0 | 0.56 | B | monthly conditioner | ? | free | CL-034 |
| 15 | CX-014 | Cross-segment repo balance-sheet premium | 0/0/0 | 0.56 | B | daily conditioner | ? | free |  |
| 16 | CX-018 | QT-conditioned repo sensitivity | 0/0/0 | 0.56 | B | daily conditioner | ? | free |  |
| 17 | CX-020 | Money-fund lending above IORB | 0/0/0 | 0.56 | B | weekly conditioner | ? | unknown |  |
| 18 | CX-024 | Pension-funded-status receiver regime | 0/0/0 | 0.56 | B | monthly conditioner | ? | bloomberg |  |
| 19 | CX-039 | Social-text divergence during Fed communications | 0/0/0 | 0.56 | B | 5-15 | ? | paid_other |  |
| 20 | CX-045 | Beige Book wages versus demand divergence | 0/0/0 | 0.56 | B | daily conditioner | ? | free |  |
| 21 | GM-073 | Google Trends Macro Search-Volume Nowcasting (Unemployment & Inflation) | 0/1/0 | 0.56 | B | daily conditioner | ? | free | CX-046 |
| 22 | CX-047 | Satellite shipping supply disruption | 0/0/0 | 0.56 | B | weekly conditioner | ? | free |  |
| 23 | GM-017 | Intraday Realized Skewness & Realized Kurtosis Across Curve Tenors | 0/1/0 | 0.56 | B | 30-60 (or daily conditioner) | ? | have_databento | CX-056 |
| 24 | CX-087 | Securities-lending relief weighted by official holdings | 0/0/0 | 0.56 | B | 1-2 sessions | no | paid_other | GK-283, GK-284 |
| 25 | CX-089 | Quote retreat without a volume surge | 0/0/0 | 0.56 | B | 5-20 | yes | have_databento |  |
| 26 | CX-133 | Term-premium disagreement gate for curve trades | 0/0/0 | 0.56 | B | 10-30 min with daily conditioner | no | unknown | GK-168, GM-160, GK-101 |
| 27 | CX-147 | Small quote deterioration versus large-order capacity | 0/0/0 | 0.56 | B | 5-30 min | no | paid_other |  |
| 28 | CX-206 | Policy skew as a next-session front-end asymmetry | 0/0/0 | 0.56 | B | daily conditioner | no | paid_other | GM-265 |
| 29 | CX-228 | Policy transmission under concentrated derivatives exposures | 0/0/0 | 0.56 | B | 10-60 with slow state | no | paid_other |  |
| 30 | CX-235 | Inflation-premium wedge between two- and ten-year OIS | 0/0/0 | 0.56 | B | daily conditioner | no | bloomberg |  |
| 31 | CX-252 | Mortgage spread residual after stripping refinancing option value | 0/0/0 | 0.56 | B | 1-2 sessions | no | bloomberg |  |
| 32 | GK-312 | G-SIB scores cut year-end derivatives by 3 to 5 percent | 0/1/0 | 0.56 | B | 10-15 days | no | paid_other |  |
| 33 | GM-004 | OHLCV Intraday Momentum & Breakout Falsification Gate | 0/1/0 | 0.56 | B | 5-75 | ? | have_databento |  |
| 34 | GM-031 | SADF / GSADF Structural Break (Explosive Trend) Detector | 0/1/0 | 0.56 | B | 15-60 | ? | have_databento |  |
| 35 | GM-079 | Three-Dimensional Intraday Liquidity Decomposition (Costs, Activity, Elasticity) | 0/1/0 | 0.56 | B | 5-30 | yes | have_databento | GM-099 |
| 36 | GM-280 | Composite Money-Market Rate Deviation Index (O/N Repo + 1W FX Swap vs Policy Rate) | 0/1/0 | 0.56 | B | 1-5 days | no | paid_other |  |
| 37 | GK-031 | Fed blackout: no new speaker impulse after the second Saturday | 0/1/0 | 0.51 | D | daily conditioner | ? | free |  |
| 38 | GK-122 | Roll flow hides in TAS calendar spreads | 0/1/0 | 0.51 | D | daily conditioner | no | databento_buy |  |
| 39 | GK-154 | Roll tails are a front-end problem | 0/1/0 | 0.51 | D | daily conditioner | yes | have_databento | GK-152, GK-143 |
| 40 | GK-153 | Spot DV01 tails and forward DV01 tails disagree | 0/1/0 | 0.51 | D | daily conditioner | no | bloomberg |  |
| 41 | GK-275 | EFR keeps SOFR futures and swaps from diverging | 0/1/0 | 0.51 | D | execution filter | no | bloomberg | GK-276 |
| 42 | GK-126 | April 2025: Treasury yields up, Bund yields down | 0/1/0 | 0.50 | C | daily conditioner | no | paid_other | CX-224, GK-105 |
| 43 | GK-020 | Bill-supply surge did not cheapen bills versus SOFR | 0/1/0 | 0.50 | C | daily conditioner | ? | free |  |
| 44 | GK-024 | Dealers absorbed basis risk from hedge funds after eSLR | 0/1/0 | 0.50 | C | daily conditioner | ? | free |  |
| 45 | GK-124 | Unexpected Treasury supply lifts Bund yields for about 10 days | 0/1/0 | 0.50 | C | daily conditioner | no | paid_other | GK-125 |
| 46 | GK-139 | China 10y basis mean-reversion won; the 5y lost | 0/1/0 | 0.50 | C | daily conditioner | no | bloomberg | GK-140 |
| 47 | GK-205 | A new ultra future's first-year fee holiday is a liquidity subsidy | 0/1/0 | 0.50 | C | first year after listing | no | free |  |
| 48 | GK-292 | China calendar-spread beta to price flipped sign after 2023 | 0/1/0 | 0.50 | C | regime filter | no | databento_buy |  |
| 49 | GM-015 | Rolling Hurst Exponent & LOB Imbalance Relaxation Regime Filter | 0/1/0 | 0.50 | C | 5-30 | ? | have_databento |  |
| 50 | GM-194 | Transaction-Based vs Indicative-Quote Yield Curve Residual Filter (Bank Indonesia 2026 Transfer) | 0/1/0 | 0.50 | C | daily data-hygiene filter | no | paid_other |  |
| 51 | GM-236 | SOMA Market-Function Purchase Regime Switch (Liquidity Stress vs Macro QE) | 0/1/0 | 0.50 | C | 1-5 days | no | free |  |

## Tier 3 (34)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | also covers |
|---|---|---|---|---|---|---|---|---|---|
| 1 | CL-016 | Crowded hedge-fund steepeners as a flattening-squeeze risk | 0/1/0 | 0.49 | B | 1-5 days | yes | free | CX-127 |
| 2 | CX-064 | Equal-return paths with different travel distances | 0/0/0 | 0.44 | D | 5-20 | yes | have_databento | GK-150 |
| 3 | CX-065 | Volume concentration during a completed signal window | 0/0/0 | 0.44 | D | 5-20 | yes | have_databento |  |
| 4 | CX-148 | Cash-collateral lending route for scarce Bonos | 0/0/0 | 0.44 | D | 1-2 sessions | no | paid_other |  |
| 5 | CX-152 | New-issue collateral backstop near its size cap | 0/0/0 | 0.44 | D | 1-2 sessions | no | paid_other |  |
| 6 | GK-090 | Inverted forwards are a crash option, not a path | 0/1/0 | 0.44 | D | daily conditioner | ? | bloomberg |  |
| 7 | GK-095 | Stock-bond hedge breakdown as a regime | 0/1/0 | 0.44 | D | daily conditioner | ? | have_databento |  |
| 8 | GK-009 | Quarter-end SOFR spike up to 25bp | 0/0/1 | 0.40 | A | daily conditioner | ? | free |  |
| 9 | GK-148 | Bund 128.5 to 130 as a repeated sell zone | 0/1/0 | 0.38 | E | daily conditioner | no | paid_other |  |
| 10 | CX-071 | Funding-auction price dispersion versus injection size | 0/0/0 | 0.36 | D | 10-30 | no | unknown |  |
| 11 | CX-073 | Member concentration with a disclosure threshold | 0/0/0 | 0.36 | D | daily conditioner | no | unknown |  |
| 12 | CX-079 | Instability of an indicative JGB auction price | 0/0/0 | 0.36 | D | 5-15 | no | paid_other |  |
| 13 | CX-080 | No clearing print as a price-discovery outage | 0/0/0 | 0.36 | D | 5-20 | no | paid_other |  |
| 14 | CX-083 | Negotiated-block activity versus screen participation | 0/0/0 | 0.36 | D | 5-30 | no | databento_buy |  |
| 15 | CX-084 | Roll crossover can change the source of venue-wide risk | 0/0/0 | 0.36 | D | 5-20 | no | databento_buy |  |
| 16 | CX-098 | Korean overnight curve when the spread book is unavailable | 0/0/0 | 0.36 | D | 5-30 | no | paid_other |  |
| 17 | CX-101 | Post-auction dealer purchase option moneyness | 0/0/0 | 0.36 | D | daily conditioner | no | paid_other |  |
| 18 | CX-157 | OAT settlement sparsity and invoice marks | 0/0/0 | 0.36 | D | 5-30 min | no | paid_other |  |
| 19 | CX-253 | Tax-day repo upper tail versus matched unsecured dispersion | 0/0/0 | 0.36 | D | 5-30 min | yes | free | GK-316 |
| 20 | CX-307 | Shared implied liquidity in Treasury spread execution | 0/0/0 | 0.36 | D | 5-30 min | no | databento_buy |  |
| 21 | GK-016 | Year-end ON RRP jump means private cash is full | 0/0/1 | 0.28 | C | daily conditioner | ? | free |  |
| 22 | GK-017 | Heavy settlement-day SOFR spike fades the next session | 0/0/1 | 0.28 | C | daily conditioner | ? | free |  |
| 23 | GM-257 | Overnight Benchmark Flatlining Regime as Front-End Basis Vol Collapse Indicator | 0/0/1 | 0.26 | B | 2-10 days | no | free |  |
| 24 | GK-138 | China 10y basis converges in the 10 sessions before delivery month | 0/0/1 | 0.20 | C | daily conditioner | no | bloomberg |  |
| 25 | GM-016 | Real-Time Order-Flow Markov Entropy Volatility State Variable | 0/0/1 | 0.20 | C | 5-15 | ? | have_databento |  |
| 26 | GM-080 | Central-Bank Tightening Lagged Volatility Expansion Conditioner (2-3 Month Lag) | 0/0/1 | 0.20 | C | daily conditioner | no | free |  |
| 27 | GK-305 | Long-maturity convenience is more negative than the bill's | 0/0/1 | 0.19 | B | weekly conditioner | no | bloomberg |  |
| 28 | GK-096 | Post-inversion steepener as the base case | 0/0/1 | 0.14 | D | daily conditioner | ? | have_databento |  |
| 29 | GM-072 | Truflation Daily Real-Time US Inflation Index (CPI Nowcast Conditioner) | 0/0/1 | 0.14 | D | daily conditioner | ? | paid_other |  |
| 30 | GK-099 | Steepener needs 12 to 13 bp a quarter | 0/0/1 | 0.07 | E | daily conditioner | ? | bloomberg |  |
| 31 | GK-089 | No bad bonds, only a rich price | 0/0/1 | 0.06 | D | daily conditioner | ? | paid_other |  |
| 32 | GK-146 | B3 position limits force a reduction, not just extra margin | 0/0/1 | 0.06 | D | daily conditioner | no | unknown |  |
| 33 | GM-070 | Kpler Real-Time Seaborne Crude & LNG Flows Inflation Conditioner | 0/0/1 | 0.06 | D | daily conditioner | ? | paid_other | GM-071 |
| 34 | GK-060 | Warsh nominal-GDP rule as a 10y level anchor | 0/0/1 | 0.00 | E | daily conditioner | ? | free |  |

## Rejected by peers (0)

| id | idea | why |
|---|---|---|
