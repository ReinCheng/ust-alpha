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

8. **Auction post-stop-out reversal, conditioned on pre-auction net selling and dealer takedown.**
   Long at 13:01 after the stop-out when 10:00-12:59 interdealer net selling is elevated (> 1 sd)
   and the dealer allotment is high; exit 30-180 minutes later; ZT-UB. Claimed: Fleming, Liu and
   Nguyen (2026, FRBNY SR 1188) and a futures blog audit (ohlcv.io "treasury-auction-cycle"): cash
   inverted-V swing 0.7-1.2 bp of yield 1991-2024; post-auction move on pre-auction net selling
   beta 1.045 (t 8.9); the effect fell 57% from 1.315 bp (2007-2014) to 0.562 bp (2015-2024); in
   futures 0.5-0.8 bp full sample, about zero after 2020 in ZT/ZF and negative in UB.
9. **Pre-announcement order-flow drift before selected surveyed releases.** Kurov, Sancetta,
   Strasser and Wolfe (2019, JFQA; ECB WP 1901): flow t-30 m to t-5 s before ISM non-manufacturing,
   Conference Board, pending/existing home sales, GDP preliminary, industrial production, retail
   sales captures 44% of the adjustment (2008-2014); no post-2015 test.
10. **Contrarian touch market-making ("Reversals").** Albers, Cucuringu, Howison and Shestopaloff
    (2025, arXiv 2502.18625): quoting against the order-book imbalance survives adverse selection
    where momentum-chasing touch quoting loses; tested on crypto perpetuals, not CME Treasuries.
11. **Top-of-book queue imbalance / micro-price one-tick-ahead.** Gould and Bonart (2016), Lipton,
    Pesavento and Sotiropoulos (2013), Stoikov (2018): predicts the next mid move (AUC 0.75-0.81 on
    large-tick Nasdaq stocks) but the move is at most 1/3 of the spread, and naive ZN touch fills
    suffer -0.42 ticks of post-fill drift (88.8% adverse). Not a standalone trade.
12. **Pre-settlement TAS differential book imbalance (14:30-15:00).** Trade outrights in the
    direction of unmet TAS settlement demand into the 14:59:30-15:00 settlement window. Claimed:
    Pirrong (2023), Almgren (2019), CME SER-8863 (2021; Treasury TAS launched 15 Nov 2021); theory
    only, no empirical Treasury test. Needs TAS data.
13. **Thin-book unidirectional flow-exhaustion fade.** When top-3 depth is below 50% of its 20-day
    time-of-day mean and the 5-minute flow z-score exceeds 2.5 with no macro print, fade once the
    1-minute flow peaks; exit after 15 minutes or on depth recovery; ZN (ZF, ZB). Claimed: FRB FEDS
    Note (Nov 2025) "order flow imbalances and amplification of price movements" and the Oct 15,
    2014 Joint Staff Report: case studies only (7 Apr 2025, 15 Oct 2014). Closest to Gemini's
    OFI-1 strip-flow fade; needs depth (mbp-10).
14. **Gamma-gated close-window momentum.** Baltussen, Da, Lammers and Martens (2021, JFE): rest-of-day
    return predicts the last 30 minutes (16 bond futures 1974-2020, beta 1.90, t 6.0); gated by
    negative dealer gamma and high volatility (Rosa 2022). Post-2021 close shift and post-2022 decay.
15. **Post-macro high-dispersion customer-flow continuation, gated by no initial jump.**
    Menkveld, Sarkar and van der Wel (2012), Pasquariello and Vega (2007), Jiang, Lo and Verdelhan
    (2011), Green (2004): contemporaneous impact only; samples pre-2010.
16. **Post-close 3-day reversal of end-of-day momentum.** Baltussen et al. (2021): 3-day reversal
    slope -19.6 (t -2.2); sample ends May 2020.
17. **Pre-close rebalance fade (leveraged ETF / index).** Qureshi (2026, arXiv 2611.25762): equity
    ETFs only (2021-2026); no Treasury test.
18. **ANTI-RULE: unconditional close-window momentum.** Baltussen et al. (2021) pre-2020 works; Rosa
    (2022) shows unconditional out-of-sample predictability disappears in equity futures; a
    practitioner audit (Vortex Capital Group) reports the 15:00-15:30 late-day momentum died in
    2022.
19. **ANTI-RULE: standalone single-contract lagged OFI (1-30 minutes).** Cont, Cucuringu and Zhang
    (2023): out-of-sample R^2 -0.36 with own-asset lagged OFI; Brandt and Kavajecz (2004); Cont,
    Kukanov and Stoikov (2014).
20. **ANTI-RULE: naive passive two-sided market making in ZN.** DeLise (2024, arXiv 2407.16527);
    Lalor and Swishchuk (2024/2026, arXiv 2409.12721): 199 of 224 fills (88.8%) immediately adverse;
    post-fill drift -0.42 ticks (about -0.09 bp of yield a leg); a third of orders unfilled.

## Claude's reading (2026-12-01)

Gemini's list agrees with our own studies where they overlap:
- **18 (late-day momentum died after 2022)** matches SEAS-1: SEAS-1b passed 2010-2022 and was
  rejected on its 2023-2026 holdout (-0.037 bp a day, t -1.76).
- **19 (own-asset lagged OFI fails)** matches OFI-1 H1 (all four studies: t about -41).
- **8 (auction reversal about zero after 2020 in ZT/ZF)** matches AUC-1b, rejected on its
  2024-2026 holdout (gross about +0.03 bp).
- **13 (fade extreme flow when depth is thin)** is the mechanism behind the one OFI-1 lead (fade
  extreme strip-wide flow in ZF): adding a depth condition is a natural OFI-1F refinement once
  mbp-10 is available.
- **20 (naive passive quoting is adversely selected by about 0.4 ticks)** is a warning for the
  "use passive execution" lesson: passive fills are not free; only signal-conditioned (contrarian,
  item 10) quoting can work. The passive-execution Deep Research now running should quantify it.
- **2 (month-end into the 16:00 close)** independently matches Grok's EOM refinement: the EOM-2
  lead (exit at the 16:00 cash close since 14 Jan 2021) has two sources now.
To verify before use: Hafsi-Lillo-Szymanski (2026), Dyer-Fleming-Shachar (2026), Dobrev-Schaumburg
(2026), Qureshi (2026), the FEDS Note (Nov 2025) and the blog audits (ohlcv.io, Vortex).
