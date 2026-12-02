# Combining many small signals into one book (Gemini Deep Research #11, unverified)

Source: Gemini Deep Research "Systematic Rates Signal Combination" (Gemini app, Neon High,
2026-12-02), transcribed from its compact list (finding | method | number | evidence type |
source). **All numbers and citations are Gemini's and unverified**; several items are labelled
"analytical calibration, 2026", i.e. Gemini's own simulation, not a published result. SR = Sharpe
ratio, MVO = mean-variance optimisation, LW = Ledoit-Wolf shrinkage, FDM = forecast diversification
multiplier, SPO = single-period optimisation, ENB = effective number of bets.

## Combination methods and when each wins out of sample
1. Errors in expected returns dominate MVO failure (about 11 times variance errors, 20 times
   covariance errors) (Chopra and Ziemba 1993).
2. Equal weight (1/N) beats sample MVO on short samples and with costs; MVO needs roughly 250 years
   of data for 25 assets to win; 2-6 times less turnover (DeMiguel, Garlappi and Uppal 2009).
3. Inverse-volatility weights beat 1/N after costs when sleeve risks differ (rates simulation SR
   1.34 vs 1.21) (Kirby and Ostdiek 2012; Gemini simulation).
4. Blending 1/N with an optimiser avoids blow-ups and beats both (Tu and Zhou 2011).
5. Linear shrinkage is enough for small books; nonlinear shrinkage helps at large N (Ledoit and Wolf
   2004, 2017).
6. Weight signals by R⁻¹·IR (their correlation matrix inverse times information ratios), not by
   IC alone; constraints (transfer coefficient 0.3-0.8) erode skill (Clarke, de Silva and Thorley
   2002; Grinold 2010).
7. Ridge (L2) beats LASSO on correlated signals by damping noisy low-variance components (Kozak,
   Nagel and Santosh 2020).
8. Black-Litterman blending suits curve views held with uneven confidence (He and Litterman 1999;
   Kolm and Ritter 2017).
9. Hierarchical risk parity stabilises ill-conditioned clusters, but its real-data edge is unproven
   (López de Prado 2016).
10. With short live histories, risk-only weighting (inverse volatility plus LW) beats MVO that
    estimates means; ridge-type estimates of means win only after 7-10 years (Gemini simulation).

## From forecasts to DV01 positions, with costs
11. Standardise each forecast (average absolute value 10, cap at ±20) and scale the combined
    forecast back up by the forecast diversification multiplier 1/√(w′Rw) (Carver 2016,
    practitioner).
12. Use volatility-adjusted DV01 (cheapest-to-deliver and conversion factor), not flat DV01; three
    principal components explain 99% of curve moves (Litterman and Scheinkman 1991).
13. With proportional costs, trade only to the edge of a no-trade band of width proportional to the
    cube root of the cost; cuts futures turnover 5-30% (Davis and Norman 1990; Carver 2023).
14. Trade partially toward an aim portfolio, weighting fast-decaying signals less: about +20% net
    Sharpe in futures (Gârleanu and Pedersen 2013).
15. Convex single-period optimisation with a spread term and 3/2-power impact solves fast enough to
    run intraday (Boyd et al. 2017).
16. Net signals centrally instead of trading each one in its own silo: +36-40% information ratio in
    US equities (AQR 2017; Boyd et al.).
17. Netting across horizons lets intraday flow carry the slow signals' trades: turnover −68% for ten
    orthogonal signals (Gemini simulation).

## How much Sharpe combination can buy, and when it fails
18. N equal signals of Sharpe s with pairwise correlation ρ combine to s·√(N/(1+(N−1)ρ)), capped at
    s/√ρ as N grows. With s = 0.5 and ρ = 0.10 the cap is 1.58: **a Sharpe of 2 is impossible from
    such signals** (arithmetic).
19. Measure breadth with the effective number of bets (entropy of principal-component risk) on
    synchronised P&L; four factors drove 60% of CTA risk (Meucci 2009).
20. In crises correlations jump from about 0.10 to 0.70-0.95 and book volatility roughly doubles
    (State Street 2021).
21. Rates shocks concentrate on macro releases (about 90% of 2-year jumps); March 2023 moved the
    2-year −120 bp in three days (NY Fed 2023).
22. Square-root impact limits intraday rates capacity even though CME Treasury futures trade about
    USD 696 million of DV01 a day (CME 2026; Bouchaud 2018).
23. CTA multi-strategy books earn Sharpe 1.1-1.5 with sleeve correlations 0.17-0.4; market-neutral
    multi-manager pods report about 2.8 (AQR 2023; Man 2022).

## Monitoring and retirement
24. Factors lose about a quarter out of sample and more than half after publication (McLean and
    Pontiff 2016; Falck et al. 2021).
25. Deflate backtests for multiple testing: haircuts over 50% for Sharpe 0.4 (Harvey and Liu 2015;
    Bailey and López de Prado 2014).
26. Proving a Sharpe-0.5 signal dead takes decades (sequential test about 19 years; minimum track
    record about 11 years); hard drawdown stops whipsaw healthy sleeves (Man Institute 2025).
27. Use graded rules: pause on execution slippage, track IC with CUSUM, shrink weights by Bayesian
    updating, retire below a hurdle (Mulligan 2024).

## Gemini's recipe for 5-15 signals on a fixed DV01 budget
28. Deflate each backtest (DSR at least 0.90) and standardise forecasts on synchronised daily closes.
29. Span intraday, relative value, carry and trend; make relative-value sleeves neutral to the first
    principal component; admit a signal only if its Sharpe exceeds its correlation with the book
    times the book's Sharpe.
30. Estimate correlations on 2-3 years of daily data with Ledoit-Wolf shrinkage, blended 70/30 with a
    stress correlation floor of +0.50.
31. Weight 50% equal weight and 50% shrinkage-based equal-Sharpe until 5-7 years of live data exist.
32. Tilt toward slow-decaying signals (Gârleanu-Pedersen), scale by a damped FDM, clip forecasts.
33. Size in volatility-adjusted DV01 and pass the target to a capped single-period optimiser with
    separate gross and intraday DV01 limits.
34. Net inside no-trade bands, execute passively or through listed inter-commodity spreads, stand
    aside around macro releases: about −50% turnover.
35. Update weights monthly by Bayesian shrinkage, track IC and slippage, enforce book-level loss
    limits rather than 5% stops per sleeve.

## Claude's reading

**Item 18 is the most important number in all eleven Gemini reports for the owner's target.** If the
signals we have each carry an annual Sharpe of about 0.5 and are 0.10 correlated, no amount of
combining reaches 2; the ceiling is about 1.6. Our current sleeves are at or below that level
(EOM-1 holdout 0.49 at USD 3k, FOMC-1 0.78, OFI-1b about 1.4 in development and much less in
validation), and several share the same calendar days (EOM-1 and REF-1 overlap; FOMC-1 and the 08:30
studies cluster on event days), so their correlation is above 0.10. A Sharpe of 2-3 therefore needs
either individual signals near Sharpe 1 with low correlation, or many more of them: with ρ = 0.05,
twenty signals of Sharpe 0.5 give about 1.6, and forty give about 1.9.

**What COMBO-1 should do (and what it should not):**
- Weights: equal weight blended with inverse volatility under Ledoit-Wolf shrinkage (items 2-5,
  30-31); do not estimate means for the optimiser until there are years of live data (item 1).
- Forecast scaling and DV01 sizing per items 11-12 and 32-33, with the desk's USD 3k DV01 per
  order as the unit and volatility-adjusted DV01 across ZT-UB.
- The largest practical gain is netting (items 16-17, 34): monthly and event signals executed
  through the intraday book's flow, which matters because our desk-cost results show costs, not
  edges, kill most intraday rules.
- Stress: assume correlations of 0.5-0.9 on macro-release and FOMC days (items 20-21) when
  computing the combined Sharpe, not the calm-day average.
- Monitoring: graded retirement rules (items 26-27), not hard stops; our trials log already counts
  N for DSR (item 25).

**Implication for the research queue:** breadth matters more than any single signal. After the
current round-2 work, prioritise signals that are structurally uncorrelated with the calendar
sleeves (OFI-1b order flow, curve relative value that is neutral to the first principal component,
STIR sleeves), and measure their realised correlation on synchronised daily P&L before adding them.

Citations to check first: Kirby and Ostdiek 2012, Kozak, Nagel and Santosh 2020, Gârleanu and
Pedersen 2013, Man Institute 2025, and every "analytical calibration, 2026" item (Gemini's own
simulations).
