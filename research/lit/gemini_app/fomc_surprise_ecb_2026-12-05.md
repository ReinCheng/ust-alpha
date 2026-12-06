# Gemini Deep Research #23: predictable FOMC surprises and ECB information spillovers (2026-12-05)

Asked in the Gemini app (Deep Research, Neon High) on 2026-12-05 23:37; plan read and confirmed by
Claude; report "Systematic Rates Signals Around Central Bank Events: Real-Time FOMC Surprise
Predictability and Transatlantic ECB Information Spillovers". Read by Claude on 2026-12-06 (summary,
key sections and the ranked rule 1; the rule table partly legible). Gemini's claims, unverified.

## Main findings
1. **FOMC surprise predictability is not tradable in real time (MPS-1).** Pre-meeting news explains
   12-20% of the 30-minute surprise in sample (1988-2025), but in Bauer and Swanson's (2023b)
   expanding-window tests and Sastry's (2026, AEJ: Macro) real-time audit the predictable share
   falls to 0.0-1.6% R², gross annual Sharpe 0.20-0.29. After a one-tick cost: deferred SR3/ZQ
   about breakeven to negative (net Sharpe −0.07 to +0.01); ZT +0.12 to +0.25 bp a meeting (net
   Sharpe 0.08-0.16). Since 2022 volatility moved to the 14:30 press conference; Chen (2026) finds
   financial conditions (OFR FSI, Treasury skewness) subsume the Bauer-Swanson predictors.
2. **ECB information shocks spill over to US Treasuries, with a delay (ECB-1).** Pure ECB
   policy shocks have no significant daily spillover; central-bank-information (CBI) shocks, where
   euro rates and equities move together, do: Jarociński (JIE 2022) US 1-year response builds to
   0.86 at h = 4 days at one rotation (t 2.53) but is fragile to the sign-restriction rotation (0.26,
   t 1.47 at another); Dilts Stedman and Hanson (2026 WP) find spillovers peaked 2014-COVID and faded
   after November 2021. Gemini's own conversion: about 0.27 annualised Sharpe in ZN (0.48 on the top
   third of CBI events, about 2.6 trades a year), ZT about 0.10.
3. **EA-MPD is free:** Altavilla et al. (JME 2019), https://www.ecb.europa.eu/pub/pdf/annex/Dataset_EA-MPD.xlsx,
   1999-present, press-release and press-conference windows, updated periodically.

## Ranked rule 1 (Gemini)
Post-ECB CBI continuation in ZN (or TN): sign of the euro OIS change agreeing with the Euro Stoxx
futures change during the ECB press-conference window, enter 10:15 ET, hold to T+3; trade only large
CBI events. Failure modes: rotation fragility, post-2021 fade, euro fiscal stress mimicking CBI.

## What we take from it
- MPS-1 (card 41) dropped: no real-time edge after costs.
- ECB-1 (card 42) possible but weak: about 8 events a year, a third of them large; the effect is
  fragile and faded after 2021; ZN Sharpe at best about 0.3-0.5. Needs the EA-MPD file (public) plus
  Euro Stoxx and Bund futures data (check what we hold) before any card; low priority.
