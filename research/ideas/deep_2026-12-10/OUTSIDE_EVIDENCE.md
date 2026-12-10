# Outside evidence: routes to Sharpe 2-3 in Treasury and STIR futures (2026-12-10)

Research agent report (web search, no backtests), saved by Claude from the agent's final message. Unverified
items are marked. The fundamental-law ceilings are arithmetic, not backtests.

## 1. Bottom line

- **No public source reports a net Sharpe of 1.5 or more for a systematic Treasury or STIR futures strategy
  that a non-colocated desk can run.** The high Sharpe ratios on record belong to latency-ranked market
  makers and aggressive HFTs (median E-mini HFT Sharpe about 4.3, CFTC draft of Baron, Brogaard, Hagströmer
  and Kirilenko). The edge comes from speed and queue position, not forecasting; no Treasury-specific profit
  figures were found.
- **The best documented intraday rates effect is already in our dead list.** Baltussen et al. (JFE 2021):
  gross Sharpe 1.62 for a 16-contract bond-futures basket on the rest-of-day to last-30-minutes signal, no
  costs. Our TA-SCAN wave 2 tested it as M02; it failed. Auction-day pressure (NY Fed SR 1188) reports no
  trading Sharpe; our AUC lane covers it.
- **Optimal trading on weak forecasts keeps Sharpe; it does not create it.** In Gârleanu-Pedersen's own test
  the optimal policy beat the best static rule by about 20-35% net (0.54 vs 0.44; 0.45 vs 0.33) from gross
  near 0.6. INTRA-1's IC about 0.024 with about 12 independent 30-minute bets a day has a gross IR ceiling of
  about 1.3; at the 2023-26 IC of about 0.007 the ceiling is about 0.4.
- **Microstructure signals are real but live at seconds and in queue state.** Their realistic use here is an
  execution overlay on existing sleeves (timing, passive vs aggressive), not a standalone sleeve.
- **The one lane with breadth and a mechanism that 1-minute data can still test is intraday SOFR/ZQ strip
  residuals** (practitioner cointegration model; no published Sharpe). Sharpe 2-3 most likely needs breadth:
  many weak, uncorrelated sleeves plus cash and basis lanes; nothing points to one futures signal.

## 2. Routes ranked by credibility x fit to our data

| # | Route | Horizon | Outside evidence | Reported Sharpe / IC | Fit to our data | Credibility x fit | Tested here? |
|---|---|---|---|---|---|---|---|
| 1 | Microprice / queue-imbalance execution overlay on existing sleeves | 1-30 s | Strong (Gould-Bonart; Stoikov; Lehalle et al. on Bund futures; QB in production) | Classification gains; benefit is cost saved | Medium: top-of-book 2025-11..2026-12 | High | Partly (EXEC-1/2; batch 14 adverse selection) |
| 2 | Intraday SOFR/ZQ strip residual reversion (cointegration/PCA on front two years) | 1-60 min | Medium-weak (QB Eurodollar cointegration; Wharton forecast paper, unverified) | None published | Medium: stale deferred 1-min closes; quotes 13 months | Medium | Partly (STIRLEAD-1, batch 13); cross-sectional strip residual looks untested |
| 3 | Cross-tenor / cross-market lead-lag at 1 s | ms-s | Strong existence, arbitraged at near-zero offsets | None (HFT rent) | Low: needs ms timestamps | Low-medium | gk151 at 1 min; XA-1 |
| 4 | Gârleanu-Pedersen / no-trade band on a combined weak forecast | any | Strong theory; JF 2013 | Net 0.54 vs 0.44 static | High (portfolio layer) | Medium (multiplier) | Yes: AGG-1, CASHPANELGP-1 |
| 5 | Auction-cycle intraday pressure conditioned on dealer constraints and order flow | hours | Strong existence (SR 1188) | None | Medium | Medium-low | AUC-1, AUCSECT-1 |
| 6 | Daily 4 pm index-strike flow (non-month-end) and settlement window | 15:55-16:05 ET | Volume concentration documented (Liberty Street 2026-09); price effects not studied | None | High: 1-min and 1-s data | Medium-low | Month-end versions only |
| 7 | Rest-of-day to last-30-min momentum | 30 min | Strong (JFE 2021) | Gross only | High | Low (failed here) | TA wave 2 M02 |
| 8 | First-seconds event trading | ms-s | Strong existence; profits small | Gross | Low (no surprises, no colocation) | Low | INTRA-2, event drifts |
| 9 | Market making | sub-second | The real prop-firm Sharpe | E-mini median 4.3 | None | Low (not our business) | No |

## 3. Key sources

- Gould and Bonart, queue imbalance, https://arxiv.org/abs/1512.03492
- Lehalle, Mounjid and Rosenbaum (Bund futures imbalance), https://arxiv.org/abs/1803.05690
- Lehalle and Neuman, signals in optimal trading, https://arxiv.org/abs/1704.00847
- Cont, Kukanov and Stoikov, OFI, https://arxiv.org/abs/1011.6402 ; Cont, Cucuringu and Zhang, cross-impact
  of OFI, https://arxiv.org/abs/2112.13213 ; Kolm, Turiel and Westray, deep OFI,
  https://papers.ssrn.com/abstract=3900141
- Stoikov micro-price (Quantitative Finance 2018; citation from memory, unverified)
- QB Eurodollar cointegration (practitioner interview, no figures):
  https://www.opalesque.com/OFI1231/Futures_Lab_Interest_rate_futures_have_unique_attributes231.html
- CME implied inter-commodity spreads:
  https://www.cmegroup.com/articles/2023/liquidity-in-implied-inter-commodity-spread-markets.html
- NY Fed, high-frequency cross-market trading (2015):
  https://libertystreeteconomics.newyorkfed.org/2015/08/high-frequency-cross-market-trading-in-us-treasury-markets.html
- Gârleanu and Pedersen, JF 2013, https://www.nber.org/papers/w15205 ; de Lataillade et al., no-trade band,
  https://arxiv.org/abs/1203.5957
- Fleming, Liu and Nguyen, auction pressure, SR 1188, https://www.newyorkfed.org/research/staff_reports/sr1188
- Dyer, Fleming and Shachar, "Treasury Trading at the Close" (2026-09-22):
  https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/ (3:55-4:05 pm = 3.5% of
  daily BrokerTec volume in 2025, 20.4% on month-end days; Bloomberg strike moved to 4 pm in Jan 2021; no price
  analysis)
- Baltussen, Da, Lammers and Martens, JFE 2021, https://www3.nd.edu/~zda/intramom.pdf
- Chordia, Green and Kottimukkalur, RFS 2018,
  https://ideas.repec.org/a/oup/rfinst/v31y2018i12p4650-4687..html
- Baron, Brogaard, Hagströmer and Kirilenko (CFTC draft):
  https://www.cftc.gov/idc/groups/public/@economicanalysis/documents/file/oce_riskandreturn0414.pdf
- Mixon and Tuzun, FEDS 2018-065,
  https://www.federalreserve.gov/econres/feds/price-pressure-and-price-discovery-in-the-term-structure-of-interest-rates.htm

## 4. What our data cannot support, and what would unlock it (named, not bought)

| Blocked route | Why | Unlocking data |
|---|---|---|
| Queue-state signals with multi-year validation | Top-of-book only 13 months; depth 5 weeks | CME MBO/MBP-10 history 2018+ for UST/SR3/ZQ |
| Cash-futures sub-second lead-lag | No cash tick data | BrokerTec order book and trades |
| Event trading on surprises | No consensus | Economist consensus per release (owner decision) |
| Daily-strike / month-end sizing | No intraday client flow | Index rebalancing files; Treasury ETF creations/redemptions (public issuer files) |
| Who trades | No trader-type flow | Not obtainable |
| STIR residuals in deferreds before 2025-11 | Stale 1-min closes | SR3/ZQ top-of-book quote history 2018+ |

## 5. Search record

About 30 web searches and 6 page fetches on 2026-12-10; no private details in any query. Not found: any
Treasury- or SOFR-specific HFT Sharpe; any published net Sharpe for intraday Treasury curve/fly or SOFR strip
RV; any study of price effects at the daily 4 pm strike.
