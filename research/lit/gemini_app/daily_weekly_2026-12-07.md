# Gemini Deep Research #29: daily-to-weekly predictors for Treasury and SOFR futures from free data

Read 2026-12-07 (Gemini app, Deep Research, Neon High). Title of the report: "Systematic
Daily-to-Weekly Alpha in US Treasury and SOFR Futures: Post-2015 Evidence, Free-Data Architecture,
and the Sharpe 2.0 Ceiling". This is Claude's summary; every number below is the report's (or the
paper it cites) and is unverified until a study checks it. Sharpe figures are the report's own
"desk estimates", not results.

## Headline

- Post-2015 evidence agrees with our rejections: price-only time-series momentum, naive 2s10s
  carry, standard auction concessions, naive refunding drift, option skew, threshold rebalancing,
  roll-period spreads and symmetric cross-asset reversals are not credible net of cost.
- What survives clusters in four places: calendar-isolated uncertainty and funding-turn events,
  cross-border yield spillovers, asymmetric monetary-expectation errors (the "Fed put" in front-end
  futures after equity drawdowns), and balance-sheet and flow dislocations (swap spreads, mutual
  fund outflows, TIPS auctions).
- Its estimate for the top ten new rules plus three upgrades of our survivors: net Sharpe about
  0.8-1.3 in normal regimes, 0.6-0.9 in stress. Sharpe 2 from stacked daily signals is blocked by
  low breadth (about 1.3 independent bets a day on the curve) and correlation ceilings; its route to
  more breadth is intraday event execution (more than 250 micro-events a year).
- Macro surprises (CESI levels, lagged NFP/CPI surprises): no post-2015 peer-reviewed daily alpha;
  prices absorb headline surprises fast.

## Ranked top ten (report's rules, events a year, its Sharpe estimate)

1. **Pre-refunding announcement (pre-TRA) drift**: long ZB/UB (or ZN/TN) on day t-1 before the
   quarterly refunding announcement, exit 17:00 ET same day; scale up when fiscal stress or TYVY
   implied vol is high. Cited: Wang and Zhao (WP, 1991-2023) +12.6 bp 10-year, +24.3 bp 30-year on
   the pre-TRA day, t 2.5-3.3. 4 a year; 0.35-0.55. Failure: first-Friday NFP on t-1.
   (Our REF-1 tested refunding-day drift and was rejected, gain gone after 2018; this is the day
   before, a different clock.)
2. **US-foreign 10-year spread mean reversion**: weekly, US 10y minus GDP-weighted Bund/Gilt/JGB
   10y, orthogonalised on US 10y-3m and Aaa spread (Kim and Ochoa style), 2-year rolling z clipped at
   +/-2; long ZN/TN when US is abnormally wide; hold one week. 52 a year; 0.35-0.60. Free data with
   a one-day lag (foreign central banks).
3. **Asymmetric "Fed put" in front-end futures**: when the 20-day S&P 500 excess return is below
   -1.5 sd (about a 5-7% drawdown) and 5y5y breakeven has not risen more than 15 bp, go long an
   equal-DV01 strip of 3rd-6th quarterly SR3 (or ZT) for 2-4 weeks, exit when equities recover half.
   Cited: Cieslak (2018 RFS); Steffensen, Schrimpf and Schmeling (Danmarks Nationalbank WP 175):
   a 10% S&P drop predicts +24 bp front-end excess return, t -3.8 to -4.4, out of sample p <= 0.01
   at 3-12 months; sample ends 2019, so an inflation-regime filter is needed. 8-15 a year; 0.35-0.55.
4. **Quarter-end and year-end SOFR-EFFR turn**: ten business days before quarter-end score
   tightness (positive 10-day TGA build, ON RRP below USD 100 billion, falling reserves / NY Fed
   reserve demand elasticity); when the priced turn premium (SR1 vs ZQ, or turn month vs neighbours)
   is below its regime median, sell the quarter-end SR1 against adjacent SR1 or ZQ into the turn.
   Cited: Voigt (WP 2026), 1,986 days 2018-2026, threshold near USD 1.64 trillion of reserves; turn
   spikes +1.3 bp month-end, +2.9 quarter-end, +7.1 year-end. 4-12 a year; 0.35-0.60.
5. **Conditional post-FOMC drift**: at 14:35 on FOMC days, trade the direction of the
   high-frequency policy surprise (SR3 4Q-12Q, ZT/ZF) for one day, only when policy uncertainty or
   statement dissimilarity is above its 16-meeting median. About 4 a year; 0.30-0.50.
6. **20-year auction hedged curve**: DV01-neutral short ZB / long ZN from t-6 to t-1 before each
   20-year auction, flip at t-1 to long ZB / short ZN until t+4. Cited +17.0 bp ex-month-end gross
   (t 2.5; +8.2 net) 2020-2026. 12 a year; 0.30-0.50. (Close to our AUC-1/AUC-2 family.)
7. **Free-data economic trend composite**: growth (WEI, GDPNow revisions), inflation (T10YIE,
   5y5y), policy (13-week change in ZT yield vs SR3) and risk sentiment (S&P excess, HY OAS),
   equal-risk, biweekly, vol-scaled; short duration when growth, inflation and risk strengthen.
   13-26 a year; 0.35-0.55 (AQR "economic trend" style).
8. **Dealer-conditioned swap-spread mean reversion**: Eris SOFR minus TN/UB implied swap spread,
   2-year z below -1.5 and dealer net coupon inventory residual (NY Fed primary dealer stats, 8-day
   lag) rising: long TN/UB, pay-fixed Eris, 2-4 weeks; off when OFR repo minus SOFR exceeds 15 bp.
   Cited Hanson, Malkhozov and Venter (2024). 13-26 a year; 0.30-0.50. (Uses our new D3 data.)
9. **Bond mutual fund outflow reversal**: ICI weekly taxable bond flows below -1.5 sd and LQD/IEF
   at a NAV discount; after one positive ZN day go long ZN/ZB for 5-10 days. Cited Huang, Jiang, Liu
   and Liu (2021); Ma, Xiao and Zeng (2022 RFS). 10-20 a year; 0.25-0.45.
10. **TIPS auction liquidity**: long TIPS (or TIP ETF) / short DV01-matched ZF or ZN from 13:05 on
    auction day to t+5. 12 a year; 0.25-0.45 hedged with cash TIPS, lower with futures only.

## Upgrades proposed for our survivors

- FOMC-1: condition on labour-market attention (Pan and Peng 2025: the day -1 pre-FOMC rally is
  -1.61 bp in high-attention regimes vs -0.01 in low; VIX and MOVE do not predict it).
- Month-end: overlay the 60/40 equity-bond drift (Harvey, Mazzoleni and Melone 2025: pension
  rebalancing peaks in the last four trading days excluding the last; coefficient +0.036, t 2.83).
- Buybacks (OPS-1): target the 5-7 year belly (ZF/ZN) and use offer-to-max and fill ratios after
  the operation to choose continuation or fade from t+1 to t+3 (Cabossioras, Selgrad and Wiegand
  2026).

## Combination advice (repeats DR#16)

Equal risk (HERC or clusters) not mean-variance; Ledoit-Wolf shrinkage on at least five years,
negative correlations floored at zero; per-contract stochastic-volatility scaling rather than a
fixed portfolio vol target; net forecasts per contract with a 10-15% no-trade band; regime
circuit-breakers for repo stress and MBS convexity.

## Free data map (report's)

FRED (H.15 rates, SOFR, EFFR, RRPONTSYD, H.4.1 reserves, T10YIE, WEI, mortgage rate; ACM/THREEFYTP10
re-estimated, so use ALFRED vintages), Treasury FiscalData (DTS/TGA next business day by 16:00;
auctions; buybacks), NY Fed Markets API, CFTC TFF (positioning: weak standalone, basis-trade
confounded since 2021), OFR monitors, ICI weekly flows. Not free: CVOL indices, international
intraday bond prices, ETF NAV history, MBS OAS, TRACE basis flows.

## What we take

- New L0/L1 candidates with our data: (1) pre-TRA day drift (needs the refunding calendar; check
  against REF-1 before carding), (3) Fed-put front-end rule (SR3 and ES daily held), (4) SOFR turn
  (SR1/ZQ held), (2) US-foreign spread (foreign yields from central-bank files, free), (8) swap-spread
  reversion (D3 swap curve now built; dealer positions free).
- Already ours or close: 6 (AUC-1/AUC-2), 5 (FOMC-1 family), month-end overlay (EMR-1, whose red
  team found the cited bond sign the other way), buyback belly (OPS-1 round 3 idea; not a variant now).
- Events per year are small (4-52): power first, as the L0 lesson says.
