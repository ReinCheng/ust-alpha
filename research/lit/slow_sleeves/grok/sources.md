# Sources for the slow-sleeve cards

Each entry is a source used in `cards.md`. The one-line note is what that source is used for there. A paper named in the cards and not opened has no URL.

## Rule 1, pre-refunding day

- Wang and Zhao, "Pre-Refunding Announcement Gains in U.S. Treasurys," SocArXiv. https://doi.org/10.31235/osf.io/xucf8 — The paper behind the pre-TRA price rise. The yield numbers in the cards come from the desk extraction of the 16 July 2025 draft, not from a re-typing of this PDF.
- Wang and Zhao, NBER conference introduction. https://users.nber.org/~confer/conf_papers/2510/f251029/f251029.pdf — States the 12.6 bp (10-year) and 24.3 bp (30-year) figures as price returns.
- Wang and Zhao, author PDF of the 16 July 2025 draft. https://chenwang.one/files/pretra.pdf — The draft whose Table 2 Panel B the desk extraction reads as −1.54 and −1.71 yield bp.
- `research/lit/ref1_wang_zhao_2025.md` — Desk extraction of those yield changes, the end-of-month control (30-year coefficient about +14.8 price bp), and the 2002–2023 30-year price mean of +27.55 bp (t 2.85).
- `research/signals/REF-1/FINAL.md` — Long ZB on the pre-TRA session: development +2.18 yield bp (t 2.65, 34 events), validation −0.42 (t −0.58, 16 events). Rejected. The "different clock" claim is this clock.
- `research/signals/REF-1/grok/REPORT.md` — The month-end split used in the card: 26 of 34 development events in the last three sessions, +3.16 yield bp (t 3.68), and the excess over other month-end days.

## Rule 2, US minus foreign 10-year

- Kim and Ochoa, "International Yield Spillovers," FEDS 2021-001. https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf — Weekly, 2000–2019: 100 bp wider US–foreign 10-year predicts −1.67 bp next week (NW t −2.54); with controls about −3.62; R-squared rises from 0.55 percent to 1.53 percent. Sample ends December 2019.
- Kim and Ochoa, *Journal of Financial and Quantitative Analysis* 58(8), 2023, 3613–3643. https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/international-yield-spillovers/4770A84FF0F8E4AC20D32BE15E21C4B7 — Journal version of the same paper. The coefficient used in the card is the FEDS text.
- `research/signals/INTL-1/README.md` and `research/signals/INTL-1/decision.json` — The futures implementation: development −0.085 yield bp a week (NW t −0.27). Rejected before the positive validation sign could be used.

## Rule 3, front end after an equity drawdown

- Cieslak, "Short-Rate Expectations and Unexpected Returns in Treasury Bonds," *Review of Financial Studies* 31(9), 2018. https://doi.org/10.1093/rfs/hhy051 — One-year horizon. In downturns the Fed eases by more than the public expected. Not a 20-day SR3 rule. Gemini's citation of this as the Fed-put trading paper is the wrong paper.
- Cieslak and Vissing-Jorgensen, "The Economics of the Fed Put," *Review of Financial Studies* 34(11), 2021. https://doi.org/10.1093/rfs/hhaa116 — Negative stock returns in the intermeeting period predict accommodation. The policy response, not a futures holding-period return.
- Schmeling, Schrimpf and Steffensen, Danmarks Nationalbank Working Paper 175, 13 April 2021. https://www.nationalbanken.dk/media/0xanbu2c/mpee-wp-175.pdf — Falling stocks predict higher excess returns on fed-funds futures and OIS; the link is asymmetric; the term premium is negligible. The horizon is the contract maturity. "+24 bp" and t of −3.8 to −4.4 were not on this PDF.
- Schmeling, Schrimpf and Steffensen, BIS Working Paper 996, January 2022. https://www.bis.org/publ/work996.htm — Same paper. The open page does not contain the +24 bp figure.
- Schmeling, Schrimpf and Steffensen, *Journal of Financial Economics* 146(3), 2022, 841–858. https://doi.org/10.1016/j.jfineco.2022.09.005 — Journal version. The abstract does not state +24 bp or those t-statistics.

## Rule 4, quarter-end SOFR–EFFR

- Voigt, "Regime Dynamics in Overnight Funding Markets: Modeling the SOFR–EFFR Spread," March 2026. https://conradvoigt.github.io/Regime%20Dynamics%20in%20Overnight%20Funding%20Markets%20SOFR%20vs%20EFFR.pdf — Unpublished. Table 2: quarter-turn mean +2.87 bp (n = 85), year-end mean +7.12 bp (n = 33). Cash fixing, not SR1. The month-end mean was not on the lines read.
- `research/signals/STIR-1/README.md` and `research/signals/STIR-1/FINAL.md` — SR1 against ZQ: development gross +0.25 to +0.42 rate bp, below a two-leg cost of 0.83 to 1.12 rate bp. Rejected, including the quarter-end and low-RRP variants.

## Rule 5, one-day post-FOMC drift

- Brooks, Katz and Lustig, "Post-FOMC Announcement Drift in U.S. Bond Markets," NBER Working Paper 25127, October 2018. https://www.nber.org/papers/w25127 — Per 10 bp funds surprise, same-day 10-year response 1.7 bp, 50-day response 14 bp. Target-change sample through October 2008. No post-2015 result, and not a one-day rule from 14:35.
- `research/signals/PFD-1/README.md` and `research/signals/PFD-1/decision.json` — ZN for 20 sessions after FOMC, signed by the 2-year move: development −1.84 yield bp (NW t −0.95, 61 meetings). Rejected.

## Rule 6, twenty-year auction curve

- Fleming, Liu and Nguyen, Federal Reserve Bank of New York Staff Report 1188. https://doi.org/10.59576/sr.1188 — Cited for the nominal pre-auction rise of 1.61 bp in 2015–2024, not significant, against 5.64 bp in 1991–2006. That cell is AUC-2's reading of appendix Table A2 and was not re-extracted from the PDF in this pass.
- Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets," *Review of Financial Studies* 26(8), 2013. https://doi.org/10.1093/rfs/hht034 — The 2-year, 5-year and 10-year auction cycle, 1980–2008. No 20-year and no year after 2008.
- `research/signals/AUC-2/README.md` and `research/signals/AUC-2/FINAL.md` — Short UB or ZB against ZN into the auction. The 20-year validation leg is −0.57 yield bp (t −0.79, 29 events). Closed. The +17 bp and +8.2 bp figures have no source.

## Rule 7, economic trend

- Brooks, Feilbogen, Ooi and Akant, "Economic Trend," 30 January 2024, SSRN 4710868. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4710868 — Abstract of the multi-asset fundamental-trend paper. Gross of costs. Not a ZN backtest.
- Brooks, Feilbogen, Ooi and Akant, AQR white paper. https://www.aqr.com/-/media/AQR/Documents/White-Papers/Economic-Trend_.pdf — January 1970–December 2022: excess 13.3 percent, Sharpe 1.1. 2010–2019 Sharpe 0.4. 2020–2022 Sharpe 1.2 and correlation with US 10-year bonds −0.5.
- Brooks, "A Half Century of Macro Momentum," AQR, 2017. https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/A-Half-Century-of-Macro-Momentum.pdf — Bond sleeve about 5.6 percent excess a year, Sharpe about 0.5, 1970–2016. The 2010–2016 aggregate Sharpe is 0.7.
- `research/signals/TSM-1/decision.json`, `research/signals/XMOM-1/decision.json`, `research/signals/CYCLE-1/decision.json` — Front-end yield momentum, equity–bond time-series momentum, and a yield-cycle value rule. All rejected. Price or yield cousins, not the AQR composite.

## Rule 8, dealer-conditioned swap spread

- Hanson, Malkhozov and Venter, "Demand-and-Supply Imbalance Risk and Long-Term Swap Spreads," *Journal of Financial Economics* 154, April 2024, 103814. https://doi.org/10.1016/j.jfineco.2024.103814 — Dealer net Treasury positions proxy the intermediated receive-fixed quantity, flipped sign in the crisis, and predict excess returns on the swap-spread trade. The weekly z-score, the 2-to-4-week hold and the OFR off-switch are not in the abstract.
- Hanson, Malkhozov and Venter, SSRN 4301140. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4301140 — Working-paper page of the same article. Regression tables were not on the open page. A discussion slide was read for the sign flip; its URL was not retained, so it is not listed.
- CME Special Executive Report 8625, July 2020. https://www.cmegroup.com/notices/ser/2020/07/SER-8625.pdf — Eris SOFR swap futures listed for trade date 5 October 2020. Notional USD 100,000. No 2010–2017 sample.
- Eris Futures, "Eris SOFR–UST futures swap spreads now live," 18 January 2024. https://www.erisfutures.com/news/eris-sofrust-futures-swap-spreads-now-live — Intercommodity spreads announced live in January 2024, with a first trade the note places in November 2023.
- Clarus Financial Technology, 16 September 2026. https://www.clarusft.com/derivatives-innovation-h1-2026-eris-swap-futures-exceed-10-of-mac-sofr-swaps/ — Eris SOFR open interest reached only USD 3.1 billion during 2022; Eris LIBOR was still USD 22.1 billion; portfolio margining against CME swaps began in February 2023.
- Federal Reserve Bank of New York, primary dealer statistics. https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics — Weekly dealer positions, released Thursday for the week ended the prior Wednesday. The lag in the rule.

## Rule 9, bond-fund outflows

- Huang, Jiang, Liu and Liu, "Does Liquidity Management Induce Fragility in Treasury Prices?," *Review of Financial Studies* 38(2), February 2025, 337–380. https://doi.org/10.1093/rfs/hhae082 — Published abstract leads with excess volatility and the 2017 liquidity rule, including COVID. Not a 5-to-10-day ZN rule.
- Huang, Jiang, Liu and Liu, SSRN 3689674. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3689674 — Working-paper page of the same article.
- Huang, Jiang, Liu and Liu, December 2021 AEA draft. https://www.aeaweb.org/conference/2023/program/paper/98F3TBZn — One-standard-deviation outflow-induced flow implies a 7.76 bp lower beta-adjusted return in the same month, then a reversal. Monthly cross-section of cash Treasuries, not a futures hold.
- Ma, Xiao and Zeng, "Mutual Fund Liquidity Transformation and Reverse Flight to Liquidity," *Review of Financial Studies* 35(10), 2022, 4674–4711. https://doi.org/10.1093/rfs/hhac007 — March 2020: fund selling about a third of the Treasury yield rise. One crisis, and the reversal coincided with the Fed.
- Investment Company Institute, weekly fund flows. https://www.ici.org/research/stats/flows — Free weekly taxable-bond flows, published with a lag. ETF NAVs are not this series.

## Rule 10, TIPS auction

- Amin and Tédongap, "The changing landscape of treasury auctions," *Journal of Banking and Finance* 148, March 2023, 106714. https://doi.org/10.1016/j.jbankfin.2022.106714 — Full-sample TIPS auction cycle about 6.71 yield bp; 10-year TIPS later half 5.75 bp against 5.20 bp earlier, so the cycle did not shrink. The later half reaches about 2019. Not a 13:05-to-T+5 futures trade.

## Rule 11, the day before FOMC

- Pan and Peng, "The Pre-FOMC Drift in Long-Term Treasury Bonds," draft of 2 June 2026. https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf — Day −1 10-year zero yield falls 0.79 bp (N = 250, sd 5.20); other days about −0.01 bp. Term premium about −0.71 bp (t −2.34). High labour-market attention adds about 1.42 bp. Futures drift is Tokyo on day −2 to London close on day −1. No post-2015 coefficient.
- Pan and Peng, SSRN 4764451. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764451 — Working-paper page. The June 2026 body is the text the card uses for 0.79 bp.
- Pan and Peng, Cavalcade slides. https://en.saif.sjtu.edu.cn/junpan/slide_FOMC_CAP.pdf — The −1.61 coefficient is a regression of pre-FOMC S&P returns on the bond yield change, not a yield change. Gemini's "−1.61 bp versus −0.01" mixes this slope with the non-FOMC daily mean.
- `research/signals/FOMC-1/README.md` — Long ZN from 15:00 T−2 to 15:00 T+1. The day −1 overnight is inside this hold. Pooled +12.86 price bp (plain t 2.10; NW t 1.75).

## Named and not opened

- Lucca and Moench, *Journal of Finance* 2015. Not opened. Named only as the equity pre-FOMC drift that Pan and Peng contrast with the bond drift. No URL.
- Fisher, Martineau and Sheng, macro attention index. Not opened. Named only as the labour-market attention series Pan and Peng condition on. No URL.

## Scope of the screen

- `research/lit/gemini_app/daily_weekly_2026-12-07.md` — Gemini Deep Research #29, the ten rules this screen checks. Its Sharpe column is the report's estimate.
- `research/BOOK_2026-12-07.md` — The book the sleeves would enter: admission on development and validation, correlation with the book under 0.3.
- `research/CONCLUSIONS.md` — Which of the ten already failed on this desk, and which sleeves are still alive (FOMC-1, EOM-1, OPS-1).
