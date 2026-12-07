# DR#36: Treasury option volatility selling for a desk without a balance sheet (Gemini Deep Research, 2026-12-07)

Prompt (submitted about 09:20 on Neon High after a fallback-model plan was refused, plan confirmed,
report read about 10:20): how to harvest the Treasury futures option variance premium on an
exchange-only desk, which payoff, tenor, hedge, sizing and kill rules, with net evidence after 2010.
Report title: "Harvesting the US Treasury Option Volatility Risk Premium on a Zero-Balance-Sheet Desk
(2010-2026)". Read on screen (about 91k characters, of which about two thirds are the source list);
some passages between screens were not seen. Numbers are the report's, with its own labels; none is
verified yet (Grok check pending). Several "modeled" figures (stress losses per USD 1M vega, SPAN
margins, friction shares) are the report's own Black-76 arithmetic, not measurements.

## What it says

- **Evidence limit, stated by the report:** no peer-reviewed study gives net Sharpe ratios for listed
  CME Treasury options over 2021-2026; published option-return studies end 2014-2020 (one weekly-OTM
  paper to 2023-02 without strategy Sharpes). Everything after 2020 is the report's projection.
- **Payoff matters more than anything else.** Heston and Todorov (2024, working paper; 10-year and
  30-year CBOT, 2006-2020, 28-day): a daily delta-hedged variance portfolio earns a gross Sharpe of
  about **2.97** on 10-year options, while the **ATM straddle benchmark earns +0.29 (10-year) and
  -0.21 (30-year)**; the report notes the paper does not say whether that straddle is delta-hedged.
  Dew-Becker, Giglio and Kelly (2021; 19 CME option markets 1983-2015): the premium is for realized
  jumps (gamma), about twice as large in OTM strangles as in ATM straddles; the vega (uncertainty)
  premium is near zero. Bakshi, Crosby, Gao and Hansen (2023, 2025; 630 weekly OZN cycles 2011-2023):
  buyers of both OTM calls and OTM puts earn negative excess returns. Choi, Mueller and Vedolin (2017):
  variance-swap replication Sharpe "almost two", significant after costs and margin.
- **Tenor:** one month. Calibrated to an average implied-over-realized gap of about 15% (0.85 vol
  points on one-month OZN), two ticks plus fees and hedging eat about 21% of the gross premium on a
  one-month OZN straddle held to expiry, about 16% on OZF (half tick), 32% (OZN) on one-week options,
  and 74% on one-day event straddles (FOMC/CPI/NFP), which the report rejects for a non-member.
  Three-month options carry little gamma premium; use them only as the long leg of calendars.
- **Moneyness:** 20-25 delta short strangles capped with 5-delta long wings rather than 50-delta
  straddles. Wings give back about 15-20% of calm-month credit and cut modeled worst-day stress loss
  by 55-71% and initial SPAN margin by about 72%. Mechanical stop-losses (equity/ETF study of 481k
  trades) lower Sharpe; hold to expiry and keep permanent wings.
- **Hedge:** once a day near the 14:00 CT settlement in the option's own quarterly future, with a
  deadband (about ±10% of net delta); intraday re-hedging bleeds in whipsaws (2014-10-15). Own
  futures-to-variance correlation is about zero for 10-year (+0.01) and +0.16 for 30-year (Heston and
  Todorov), so no directional tilt.
- **Exercise detail:** Monday-Thursday weeklies exercise automatically off the 14:00 CT futures
  settlement with no contrary instructions; Friday weeklies and monthlies allow contrary instructions
  after the settlement, so a short near-the-money option can be exercised against the seller on a
  14:00-16:00 move. The report's fix: close near-the-money shorts (within 0.5 point) by 13:30 CT on
  expiry day. Backtests must use the 14:00 CT settlement clock.
- **Weekly listing dates:** Friday weeklies from January 2011; Wednesday weeklies from 2017-06-05;
  Monday from 2023-10-30; Tuesday and Thursday from 2025-06-15. A nearest-expiry rule must not splice
  them.
- **Regime filters (each with its pitfall):** implied minus forecast realized volatility; term
  structure (cut entries when one-month over three-month IV exceeds about 1.15, stop above 1.25);
  rolling MOVE or IV percentile instead of fixed levels; no new short gamma just before FOMC, CPI or
  payrolls.
- **Sizing:** size in normal (bp) vega, not price vega (1% of price vol is 53.6 bp of yield vol on
  OZT, 24.3 on OZF, 17.1 on OZN, 8.2 on OZB at late-2026 levels); caps on initial SPAN margin (15-20%
  of equity) and on a modeled March-2020 / March-2023 shock loss (10-15% of NAV).
- **Correlations:** no published correlation with month-end or FOMC duration trades; equity short-vol
  correlation is mild unconditionally and rises to 0.6-0.7 in inflation or liquidity panics (2022,
  April 2025, March 2026).
- **Three rules it proposes to test first** (its "expected net Sharpe" figures are projections from
  pre-2020 papers, not results): (1) a staggered one-month 20-delta/5-delta iron condor, 65% OZN /
  35% OZF, daily hedge, with regime gates (0.75-1.25); (2) a vega-neutral one-month/three-month ATM
  calendar spread (0.65-1.15); (3) a regime-gated put-skew risk reversal plus butterfly (0.70-1.20).

## Claude's reading for VRP-1

1. The ATM straddle in the VRP-1 draft is the structure with the weakest published evidence
   (Heston-Todorov +0.29 gross on 10-year, -0.21 on 30-year). The premium sits in the wings. Before
   freezing, H1 becomes a daily delta-hedged one-month **short 20-delta strangle with long 5-delta
   wings** on OZN, held to expiry; the ATM straddle becomes a secondary (the classic benchmark of
   Choi, Mueller and Vedolin). No option P&L has been computed, so this is a design choice from
   literature, not from data.
2. OZB is dropped from the secondaries (negative ATM evidence, smallest normal vega per contract);
   one-day and one-week options are dropped (costs eat most of the premium at two ticks).
3. Regime gates are not in H1: each threshold would be a tuned choice. A single term-structure gate
   can be a secondary.
4. The 14:00 CT clock of the chain is the right one; the contrary-instruction risk on Friday-expiring
   options is a limitation of a settlement backtest (stated in VRP-1).
5. The report's "modeled" stress losses and margin numbers are not used.

## Grok's check of the sources (2026-12-07, `grok_dr36/check.md`)

- **Heston and Todorov** (working paper): the 2.97 is the 10-year daily delta-hedged variance portfolio
  (28-day, gross, 2006-2020; 30-year 1.41). The ATM straddle column is a long straddle, Sharpe -0.29
  (10-year) and +0.21 (30-year); the paper does not say it is delta-hedged. Data from IVolatility,
  "observed prices", not settlements. Partly supported.
- **Dew-Becker, Giglio and Kelly** (JFE 2021): "about twice as large" for strangles is across 19 CME
  markets, not a Treasury-only ratio; vega premium near zero for financial underlyings as a group.
  Partly supported.
- **Bakshi, Crosby, Gao (and Hansen)**: negative OTM call and put returns confirmed (JFE 2023
  abstract); the 2019 draft (CME settlements, 1991-2018, 27-day cycles, unhedged) prints buyer losses
  per cycle of about 41% (puts) and 11% (calls) at 1% out of the money, 71% and 76% at 3%, 93% and 91%
  at 5%. The "630 weekly cycles 2011-2023" was not found.
- **Choi, Mueller and Vedolin** (RoF 2017): variance-swap Sharpe "just below two", above one after the
  bid-ask; the **delta-hedged 10-year ATM straddle earns about -7% a month for the buyer, Sharpe about
  1.05 (t 4.91)**, sample to May 2012.
- No measured post-2012 P&L of a short hedged OTM Treasury strangle or condor was found.
- Exercise rules and listing dates confirmed (Tuesday/Thursday weeklies first traded 2025-06-16).

Effect on VRP-1: the case for the OTM strangle over the straddle rests on the unhedged buyer losses
rising with moneyness (Bakshi et al.) and the cross-market gamma result, not on a Treasury hedged
comparison; the hedged ATM straddle has its own pre-2012 evidence (Sharpe about 1). Both stay in the
registration (H1 strangle, S1 straddle).
