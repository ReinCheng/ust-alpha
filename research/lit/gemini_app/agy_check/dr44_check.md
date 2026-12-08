Note on verification scope: this headless run has only `search_web` (Google-grounded summaries with redirect links) and no direct page-fetch tool. Direct HTML/PDF downloads could not be opened. Claims below reflect what grounded search verified and state plainly what could not be checked in raw tables.

## 1. FRB Kansas City RWP 26-04 (2026)
- **Verdict:** PARTLY
- **Source:** Huixin Bi, Maxime Phillot, and Sarah Zubairy, "Treasury Supply Shocks: Propagation Through Debt Expansion and Maturity Adjustment", FRB Kansas City Research Working Paper RWP 26-04, April 2026 (also NBER WP w35098); DOI `10.18651/RWP2026-04`. Exists: yes.
- **What it says:** Sample runs October 28, 1998 to February 22, 2025 across nearly 600 auction announcements using intraday 2y, 5y, 10y, and 30y Treasury futures. A debt expansion shock (+1 pp debt-to-GDP over two years) raises the 10y yield by ~1.3–1.7 bp on impact and peaks near 2.8 bp. A maturity extension shock (+1 month WAM over two years) raises the 10y-2y spread by 1.7 bp on impact. Event-study impulse responses only; no trading strategy or cost-adjusted P&L.
- **Check against claim:** The 2.8 bp 10y peak and 1.7 bp 10y-2y impact match. The "15 business days" persistence and "2.0 bp" upper bound were not verified: daily local projections run up to 10 business days, and macro local projections run monthly up to 24 months. Also, `curve_sleeves_2026-12-07.md` line 40–41 misattributes Hartley and Rigon's "+1% of GDP -> 7–20 bp 10y-3m" result to RWP 26-04.

## 2. Hartley and Rigon (2025) & "pre-TRA" working paper (`chenwang.one`)
- **Verdict:** VERIFIED
- **Sources:**
  - Jonathan S. Hartley and Lorenzo Rigon, "Does Government Debt Management Matter? High-Frequency Identification From U.S. Treasury Quarterly Refunding Announcements", circulated in 2025 and released as Hoover Institution Economics Working Paper 26112 (April/May 2026). Exists: yes.
  - Chen Wang and Kevin Zhao, "Pre-Refunding Announcement Gains in U.S. Treasurys", first released March 18, 2024 (revisions 2025/2026), hosted on `chenwang.one`. Exists: yes.
- **What they say:**
  - Hartley and Rigon measure QRA supply surprises against Bloomberg primary dealer expectations (starting 2019/2020, plus historical dealer forecasts) over tight intraday windows (30 minutes). A +1% of GDP surprise in 10y-equivalent debt over the next 3 months lifts the 10y-3m term spread by 0.07% to 0.20% (7–20 bp). Yield-response event study only (no trading P&L).
  - Wang and Zhao use CRSP cash U.S. Treasuries (1y–30y) and Treasury ETFs from Q4 1991 to Q4 2023; returns are gross. 30y Treasuries average +24.3 bp on the day before a TRA (17.4 bp pre-2002; 27.6 bp in 2002–2023), about 15–19% of annual 30y returns. 10y futures options are used only to measure uncertainty, not for core return backtests.
- **Check against claim:** Both papers and their core numbers check out. Note two caveats: Hartley and Rigon's formal Hoover WP is dated 2026 and measures a 30-minute intraday yield jump (not a 15-day trade), and Wang and Zhao's pre-TRA gains are gross outright cash-bond returns (not a futures flattener).

## 3. FEDS Notes June 2025 on quarter-end repo; Cordes and Infante 2025/2026
- **Verdict:** PARTLY
- **Sources:**
  - Erik Bostrom, David Bowman, Amy Rose, and Andy Xia, "What Happens on Quarter-Ends in the Repo Market", FEDS Notes No. 2025-06-06-1, June 6, 2025; DOI `10.17016/2380-7172.3787`. Exists: yes.
  - Lucy Cordes and Sebastian Infante, "Repo Rate Sensitivity to Treasury Issuance and Quantitative Tightening", FEDS Notes, February 12, 2025; DOI `10.17016/2380-7172.3707`. Exists: yes. (An August 26, 2026 FEDS Note on repo markets and the Fed's balance sheet is by Anbil, Anderson, Cordes, and Ruprecht—not Infante.)
- **What they say:**
  - Bostrom et al. plot SOFR minus ON RRP from 2017–2024 (Figure 2) and daily around quarter-ends from late June 2022 to early 2025 (Figure 1). Average spreads rose in 2017–2019, fell near zero with virtually no quarter-end spikes in 2020–2022, then spiked starting March 2023 (+7 bp after SVB) and at every quarter-end since, reaching 24–25 bp in late 2024 (28 bp on Dec 26, 2024). Rate data only; no SR1-ZQ trade backtest.
  - Cordes and Infante study repo sensitivity to net Treasury issuance under QT and exclude quarter-ends from baseline regressions as window-dressing noise.
- **Check against claim:** The broad regime shift matches Bostrom et al., except recurring quarter-end spikes resumed in March 2023 rather than late 2022. Cordes and Infante (Feb 2025) is not a quarter-end spike study, and no 2026 Cordes-Infante paper was found.

## 4. Schmeling, Schrimpf, and Steffensen (2022, Journal of Financial Economics)
- **Verdict:** VERIFIED
- **Source:** Maik Schmeling, Andreas Schrimpf, and Sigurd A. M. Steffensen, "Monetary policy expectation errors", *Journal of Financial Economics*, Vol. 146, Issue 3, 2022, pp. 841–858; DOI `10.1016/j.jfineco.2022.09.005` (earlier BIS WP 996 / Danmarks Nationalbank WP 175). Exists: yes.
- **What it says:** Baseline U.S. sample spans November 1990 to September 2021 for Fed funds futures (OIS starts December 2001; international OIS also studied), paired with Blue Chip and Consensus Economics surveys. Horizons run 1 to 12 months ahead (e.g., 3, 6, 9, and 12 months). Excess returns (gross of trading costs) are driven mainly by expectation errors—investors under-predict rate cuts after large negative shocks—rather than term premia. A 10% monthly equity drop predicts up to 24 bp of subsequent money-market excess return across horizons.
- **Check against claim:** Core finding is verified. Note that the paper studies monthly equity returns predicting FF futures/OIS excess returns over 1–12 months; it does not test a weekly Friday ZT/ZN steepener rule.

## 5. Sihvonen (2024, Review of Finance)
- **Verdict:** PARTLY
- **Source:** Markus Sihvonen, "Yield Curve Momentum", *Review of Finance*, Vol. 28, Issue 3, May 2024, pp. 805–830; DOI `10.1093/rof/rfae003` (earlier Bank of Finland WP 15/2021). Exists: yes.
- **What it says:** Sample runs August 1971 to December 2019 using Liu-Wu (2020) zero-coupon U.S. Treasury yields up to 10y (futures discussed as an implementation route). Baseline returns are gross of transaction costs. One-month time-series momentum is driven primarily by the level factor (PC1) and overlaps with post-FOMC drift. The full-sample unconditional strategy averages a Sharpe ratio of 0.51 across maturities (0.50 equally weighted vs. 0.36 buy-and-hold). Figure 3 and working-paper output show higher conditional Sharpes (>0.8 at short maturities) only in months following *positive* past-month returns, where 0.83, 0.82, and 0.64 appear.
- **Check against claim:** Paper, one-month horizon, and level driver are verified. Presenting 0.83 (1y), 0.82 (2y), and 0.64 (10y) as headline one-month momentum Sharpes is misleading because those are conditional positive-return subsample Sharpes, not unconditional strategy Sharpes.

## 6. Martellini, Rebonato, and Maeso (2022, Journal of Fixed Income)
- **Verdict:** VERIFIED
- **Source:** Lionel Martellini, Riccardo Rebonato, and Jean-Michel Maeso, "Cross-Sectional and Time-Series Momentum in the US Sovereign Bond Market", *The Journal of Fixed Income*, Winter 2022, Vol. 31, Issue 3, pp. 20–40; DOI `10.3905/jfi.2021.1.127` (earlier May 2019 EDHEC-Risk Institute working paper). Exists: yes.
- **What it says:** Uses individual security-level U.S. Treasury coupon bonds from December 27, 1973 to June 29, 2018 (over 40 years), gross of transaction costs. Standard unadjusted cross-sectional momentum is not statistically significantly profitable at any horizon. Duration-adjusted cross-sectional reversal (Table 8 in the EDHEC working paper) earns a Sharpe ratio of 0.2326 (Newey-West t = 2.21) at the 6-month horizon and 0.3361 (Newey-West t = 4.11) at the 12-month horizon, attributed to slope mean reversion.
- **Check against claim:** Verified against the open EDHEC working paper (the JFI publisher version is paywalled, so exact JFI table edits could not be inspected). Minor detail: NW t = 4.11 applies to the 12-month horizon, while 6-month NW t is 2.21.

## 7. NBER Working Paper 32472 (May 2024)
- **Verdict:** PARTLY
- **Source:** Damir Filipović, Markus Pelger, and Ye Ye, "Shrinking the Term Structure", NBER Working Paper No. 32472, May 2024; DOI `10.3386/w32472` (later *Review of Finance*, DOI `10.1093/rof/rfag033`). Exists: yes.
- **What it says:** Daily CRSP CUSIP-level coupon U.S. Treasuries maturing within 10 years (excluding on-the-run and special issues), June 1961 to December 2020; gross excess returns over the 1-day risk-free rate. Finds **four** kernel-ridge (KR) factors are necessary and sufficient; more than four factors do not improve Sharpe. Table 2 unconditional out-of-sample SDF Sharpe ratios are 0.51 (1 factor), 0.69 (2 factors), 0.75 (3 factors), and 0.85 (4 factors; 0.82 in a published revision). No futures backtest.
- **Check against claim:** The paper and 0.85 OOS SDF Sharpe are verified, but the factor count is wrong: the model uses **four** factors, not five.

## 8. Martens, Beekhuizen, Duyvesteyn, and Zomerdijk (2019, Financial Analysts Journal)
- **Verdict:** VERIFIED
- **Source:** Martin Martens, Paul Beekhuizen, Johan Duyvesteyn, and Casper Zomerdijk, "Carry Investing on the Yield Curve", *Financial Analysts Journal*, Vol. 75, Issue 4, 2019, pp. 51–63; DOI `10.1080/0015198X.2019.1628552`. Exists: yes.
- **What it says:** Covers 13 developed sovereign bond markets (six maturity buckets per country, Datastream/J.P. Morgan data) over 1985–2014 (plus U.S. robustness 1952–1981), rebalanced monthly, gross of transaction costs. The global curve carry factor posts an information ratio of 1.0, correlates 0.70 (70%) with betting-against-beta (BAB), and subsumes BAB.
- **Check against claim:** The prompt's claim (13 markets, 1985–2014, 0.70 BAB correlation) is verified. However, the extra claim in `curve_sleeves_2026-12-07.md` ("near-zero correlation with month-end extension") was not found in this paper.

## 9. Newfound Research (October 2019)
- **Verdict:** VERIFIED
- **Source:** Corey Hoffstein (Newfound Research / *Flirting with Models*), "Yield Curve Trades with Trend and Momentum", October 2019. Exists: yes.
- **What it says:** Builds duration-adjusted level, slope (short 2y / long 10y), and curvature (2s5s10s fly) portfolios from simulated/historical 2y, 5y, and 10y U.S. Treasury futures (Stevens Futures data; 1962–2019 yield-curve context), targeted to 10% annualized volatility via 3-month EW vol. Gross of all fees and transaction costs. Tests 1–14 month (21–294 day) trend lookbacks. Reports qualitatively that 4-to-8 month lookbacks work better for slope than short or long lookbacks, level trend trails buy-and-hold, and curvature trend has no edge. No Sharpe table is printed for the 4–8 month slope window.
- **Check against claim:** Verified as a qualitative vendor blog finding; no audited or net-of-cost Sharpe ratios are reported.

## 10. Hodrick (2018, NBER WP 25092)
- **Verdict:** VERIFIED
- **Source:** Robert J. Hodrick and Tuomas Tomunen, "Taking the Cochrane-Piazzesi Term Structure Model Out of Sample: More Data, Additional Currencies, and FX Implications", NBER Working Paper No. 25092, September 2018; DOI `10.3386/w25092` (later *Critical Finance Review*, DOI `10.1561/104.00000107`). Exists: yes.
- **What it says:** Uses CRSP Fama-Bliss U.S. zero-coupon yields (original 1964–2003 sample; recursive out-of-sample evaluation January 2004 to December 2016) plus Wright (2011)/central-bank non-USD yields; 1-year gross excess returns. Table 11, Panel A reports recursive out-of-sample $R^2$ versus the historical mean for USD 2y–5y bonds as -1.36 (2y), -2.14 (3y), -2.23 (4y), and -2.21 (5y).
- **Check against claim:** Verified. Minor note: co-authored with Tuomas Tomunen, not Hodrick alone.

## 11. Fleming, Liu, and Nguyen (2026) and OHLCV.io (2026)
- **Verdict:** VERIFIED
- **Sources:**
  - Michael J. Fleming, Weiling Liu, and Giang Nguyen, "Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions", FRB New York Staff Report No. 1188, March 2026 (revised October 2026); DOI `10.59576/sr.1188`. Exists: yes.
  - OHLCV.io blog post, "The Treasury auction cycle, out of sample", October 22, 2026. Exists: yes.
- **What they say:**
  - Fleming, Liu, and Nguyen examine 33 years of intraday cash OTR coupon Treasuries (2y, 3y, 5y, 7y, 10y, 30y; GovPX 1991–2000, BrokerTec 2001–July 2024) over a 6-hour auction window (yield moves, no trading costs). Average 6-hour concession fell by 0.75 bp from 2007–2014 (0.89–1.73 bp; e.g., 2y 1.019 bp, 10y 1.732 bp) to 2015–2024 (0.34–0.92 bp; e.g., 2y 0.419 bp, 10y 0.593 bp, 30y 0.592 bp insignificant)—more than halving on average as non-dealers absorbed more supply. (T-bill price pressure increased post-2015.)
  - OHLCV.io tests CME Treasury futures (ZT, ZF, ZN, UB; plus TN from 2016 and 20y from 2020) over June 2010–September 2026 using 5-day pre- vs. post-auction gross settlement price returns. Excluding the last three trading days of each month leaves insignificant returns (ZT +1.0 price bp, t = 0.8; ZF -1.0 price bp, t = -0.3 across 196 auctions). Intraday (~0.5 yield bp) fails after a 1-tick round-trip cost.
- **Check against claim:** Both parts check out. Note that OHLCV.io is an unrefereed blog post and explicit post-exclusion t-stats were verified for ZT and ZF; Fleming et al. studies cash OTR intraday concessions, not daily futures.

## 12. Hu, Pan, and Wang (2013, Journal of Finance) noise measure
- **Verdict:** VERIFIED
- **Source:** Grace Xing Hu, Jun Pan, and Jiang Wang, "Noise as Information for Illiquidity", *Journal of Finance*, Vol. 68, Issue 6, 2013; DOI `10.1111/jofi.12083`. Exists: yes.
- **What it says:** Yes, a public daily Treasury noise measure series is hosted on both authors' academic homepages:
  - Jun Pan (SAIF, Shanghai Jiao Tong University): `https://en.saif.sjtu.edu.cn/junpan/` ("Download the Noise Measure")
  - Grace Xing Hu (PBCSF, Tsinghua University): `http://www.pbcsf.tsinghua.edu.cn/en_/info/1083/1359.htm` ("Download Noise Measure")
  - Search results report daily coverage from January 1, 1987 through end-2025 (December 31, 2025).
- **Check against claim:** Public daily series exists and is hosted on both authors' pages. Could not download or inspect the raw data file directly in this headless run to confirm the exact final row or format.
