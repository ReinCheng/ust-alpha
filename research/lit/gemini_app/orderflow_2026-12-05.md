# Gemini Deep Research #22: order flow and liquidity provision in Treasury futures (2026-12-05)

Asked in the Gemini app (Deep Research, Neon High) on 2026-12-05 13:50; plan read and confirmed by
Claude; report "Order-Flow and Liquidity-Provision Effects in US Treasury Futures and Cash Markets
(2005-2026)". Read by Claude on 2026-12-05 23:50 (main text skimmed, ranked rules 1, 3 and 5 read;
rules 2 and 4 only from the summary table). Gemini's claims, unverified.

## Main findings
1. **Standalone short-horizon order-flow alpha does not survive a one-tick cost.** Order-book and
   order-flow imbalance predict the next price change, but the effect decays inside 1-30 seconds;
   at 1-minute to daily horizons, signed flow explains 20-48% of contemporaneous price changes but
   does not predict later continuation or reversal large enough to beat a tick. No post-2020
   peer-reviewed study shows a 1-60 minute OBI or signed-volume strategy in CME Treasury futures
   that survives costs unconditionally (consistent with our OFI-1 result).
2. **Flow impact is permanent, not transitory, in normal times** (Brandt and Kavajecz 2004;
   Pasquariello and Vega 2007; Jiang, Lo and Verdelhan 2011): no next-day reversal to harvest.
3. **Late-day effects.** Adrian, Capponi, Fleming, Vogt and Zhang (2020): dealers flatten
   inventory toward the 17:30 BrokerTec close. Hendershott, Livdan and Rösch (JFE 2020):
   front-month ZF earned +1.0 price bp by day (t 3.59) and −0.6 at night, 1996-2013 - below a tick.
   Boyarchenko, Larsen and Whelan (RFS 2023) overnight drift is an equity result and decayed after
   publication. Baltussen, Da, Lammers and Martens (JFE 2021): last-30-minute intraday momentum from
   hedging demand, present in bond futures to 2020; conditional on gamma; untested after 2020.
4. **Liquidity provision pays mainly when dealers are constrained** (SLR, VaR limits: Li, Petrasek
   and Tian, JFE 2026): price concessions rise with dealer risk use and in high volatility.
5. **Decayed anomalies:** the multi-day auction cycle (Lou, Yan and Zhang 2013) fell by more than
   half after 2015 and is gone in 2010-2026 futures once month ends are excluded (supports Fable's
   view of AUC-2); the overnight drift; the pre-FOMC drift in Treasuries; ETF rebalancing pressure.
6. **Cost asymmetry:** a one-tick round trip is about 0.2 bp of yield in ZT/ZF, 0.25 bp in ZN and
   less per bp in UB, so longer contracts have lower hurdles per bp of yield moved.

## Ranked rules (Gemini)
1. Month-end duration-extension rally (ZF/ZN/UB long from T−3 into the last day) - this is our
   EOM-1 (alive; Fable KEEP).
2. Late-day hedging-driven intraday momentum (Baltussen et al. 2021), gamma-conditioned.
3. Stress-conditioned single-leg auction concession (short UB/ZF before 30Y/5Y auctions, long
   after), gated on dealer risk capacity - AUC-1 family (Fable PASS).
4. (table only) a curve or cross-tenor flow rule.
5. Uncertainty-conditioned pre-FOMC day −1 duration long (Pan and Peng 2025 WP), inflation veto;
   lowest conviction; touches FOMC-1's window.

## What we take from it
- Confirms OFI-1's Fable PASS: no unconditional order-flow edge at our horizons.
- The live leads are conditional: liquidity provision when dealers are constrained (LIQ-1, being
  pre-registered) and Baltussen-style late-day hedging momentum (candidate card; check overlap with
  SEAS-1 and ONI-1 first).
- No new evidence for the auction cycle; supports a single holdout run for AUC-2 only.
