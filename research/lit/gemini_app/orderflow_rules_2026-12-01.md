# Gemini app, "Treasury Futures Order-Flow Research": ranked rule list (2026-12-01)

Transcribed by Claude from the Gemini app (Deep Research, Neon High). Gemini's ranking by its own
expected net Sharpe at a desk ZN round trip of a few hundredths of a bp. UNVERIFIED: every citation
and number below is Gemini's claim until checked (Gemini's citation accuracy has been 67-100%).

1. **Multi-level queue-state propagator, tactical execution overlay.** Rolling 20-day ridge
   propagator on queue-weighted order-flow imbalance and multi-level queue state, 10:00-16:00 in 24
   fifteen-minute bins; cross when the forecast favours the direction, post passively when balanced;
   ZN, ZF, TN, ZB; holding 10 s to 3.5 min. Claimed: Hafsi, Lillo and Szymanski (2026),
   arXiv 2610.38442; 2025 out-of-sample gain versus aggressive-only execution d = 0.090 in ZN
   (NW t 11.9, 93% of 194 sessions positive), ZB 0.063, ZF 0.071, TN 0.064; passive 50 s posting
   has 22x smaller permanent impact. An execution improvement, not a standalone alpha.
2. **Month-end final-day duration-extension long into the 16:00 close.** Long 1-3 trading days
   before month-end, exit at 16:00 ET on the last day (BrokerTec closing volume concentrates
   15:45-16:00 since the 14 Jan 2021 Bloomberg change); ZF, ZN, TN, ZB, UB. Claimed: Hartley and
   Schwarz (2019/2022); close-shift update Dyer, Fleming and Shachar (2026, Liberty Street
   Economics "treasury-trading-at-the-close", Sep 2026); final-day excess returns 2y +2 bp
   (t 2.0), 5y +8 (t 4.0), 10y +13 (t 4.3), 30y +25 (t 5.0) in price bp, 1990-2018; post-2018
   futures out-of-sample not reported. Matches Grok's EOM refinement (EOM-2 lead).
3. **60/40 threshold + month-end calendar rebalancing.** Harvey, Mazzoleni and Melone (NBER 33554):
   +1 sd threshold signal predicts +4 price bp next-day ZN (t 3.1); calendar x week-4 +2 bp;
   1997-2023. Post-2015 split not reported (Grok found a post-2020 public implementation at gross
   Sharpe 0.38).
4. **Optimal order-book-imbalance execution switching vs TWAP.** Stoikov and Waeber (2016);
   Cartea, Donnelly and Jaimungal (2018): saves about 1/3 of the spread per unit at 1-10 ms latency
   (5-year cash, 2010 eSpeed). Execution, needs low latency.
5. **Cross-tenor/cross-venue integrated OFI via rolling LASSO (incl. 09:30 equity open).**
   Cont, Cucuringu and Zhang (2023, QF); Dobrev and Schaumburg (2026, GWU FORC); Indriawan, Jiao and
   Tse (2019, JFM). Evidence is mostly equities; no direct post-2015 Treasury out-of-sample test.
6. **Deep-learning multi-level OFI term-structure forecast.** Kolm, Turiel and Westray (2023,
   Math Finance): horizon of about two price changes; Nasdaq stocks, no Treasury test.
7. **Pre-FOMC day t-1 long, conditioned on the unemployment Macro Attention Index.** Pan and Peng
   (2024/2025): 10y zero-coupon -0.71 to -0.81 bp (t 2.2-2.4). (Grok's read of the June 2026
   draft: -0.79 bp, t -2.39, 1994-2025; high-MAI meetings -1.5 bp.) Overlaps FOMC-1's used holdout.

(items 8-20 to be transcribed)
