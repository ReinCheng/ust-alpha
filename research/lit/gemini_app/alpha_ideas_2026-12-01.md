# Gemini app: ranked testable ideas (2026-12-01) — UNVERIFIED

Source: the Gemini desktop app's Deep Research report "Intraday Return Predictability in CME U.S.
Treasury Futures" (2026-12-01), followed by a request for a ranked list of testable rules. Read off
the screen by Claude and summarised; numbers and citations are **Gemini's and unverified**. Gemini has
invented citations before; check every source before it enters a pre-registration. Items 11-12, 16,
20-21 and 25 were only partly legible and are omitted or summarised from fragments.

Gemini's own "post-2010 out-of-sample evidence" flag is given in brackets.

| # | Idea | Rule (as stated) | Hold | Key source (as cited) | Reported effect | Our status |
|---|---|---|---|---|---|---|
| 1 | Cross-tenor multi-level OFI | 10-level depth-normalised OFI across six tenors, queue-weighted, enter passively at L1 08:30-15:45, exit 5-15 min | 5-15 min | Cont, Cucuringu and Zhang (2023); Fleming, Mizrach and Nguyen (2018); others | contemporaneous R² 22-40%; next-period Sharpe not reported [mixed] | OFI-1: trade-flow version rejected at desk cost; depth (L2) not tested |
| 2 | Month-end index duration extension | long duration the last 1-3 days of the month, into the 16:00 index strike | 1-3 days | Hartley and Schwarz (2019); NY Fed Liberty Street (2025, 2026) | last-3-day returns: ZT +1.2, ZF +3.8, ZN +5.2, UB +11.3 bps/day (t 3.5-4.7) [yes] | EOM-1: watch; DESK-1 reviews say it pays at desk cost |
| 3 | Intraday auction cycle, flow-gated | short the auctioned tenor 10:30-12:58 on pre-auction selling, long 13:02-16:00 | ~6 h | Fleming, Liu and Nguyen (NY Fed SR 1188) | 0.5-0.8 bp yield swing, t 2.0-3.4 [yes] | AUC-1: watch; AUC-1b rejected on holdout |
| 4 | 60/40 rebalancing front-running | when equities outperform bonds (threshold) or in the last 4 days of the month, long ZN (short ES) 15:00-16:00 to next day | 1 day | Harvey, Mazzoleni and Melone (2025) | +1 SD threshold: ZN +4 bps next day, t -2.5 to -2.8; ES/ZN Sharpe > 1 (1997-2023) [mixed] | not tested |
| 5 | Gamma-conditioned close momentum | SEAS-1 rule only when overnight and daytime moves agree and dealer gamma is negative | 30 min | Baltussen et al. (2021); Park and Zhao (2025) | bond futures slope 1.90 (t 6.0) [mixed] | SEAS-1: rejected on holdout; gamma filter not tested (no options-gamma data) |
| 6 | Liquidity-fragility breakout | OFI over depth, continuation in high-volatility regime, reversion otherwise | 5-30 min | Dobrev, Liu, Kim and Rodriguez (Fed Note 2025) | price-impact slope doubles in high volatility; Sharpe not reported [mixed] | needs depth data |
| 7 | Roll-window calendar-spread market making | passive in reduced-tick calendar spreads before first intention day, tilted by CFTC positioning | days | (partly legible) | — | not tested |
| 8 | Overnight US-foreign yield-spread reversion | when the US 10y minus Bund/Gilt/JGB spread widens overnight, long US futures 07:30-16:00 | hours to 1 week | Kim and Ochoa (Fed FEDS 2021) | 1-week β 20.8 (t 4.7) [mixed] | not tested (needs foreign yields) |
| 9 | Pre-refunding long-end drift | long ZB/UB the business day before each quarterly refunding announcement, 08:00-17:00 | 1 day, 4 a year | Wang and Zhao (2025) | 10y +12.6 bps, 30y +24.3 bps average; 30y Sharpe > 4 [mixed] | **not tested; candidate** |
| 10 | ECB information-shock filter | follow same-sign ECB information shocks into the US session | 1-3 days | Jarocinski (2022) | 1 bp ECB shock -> US 1y +0.3-0.7 bp [mixed] | not tested |
| 13 | Post-FOMC SR3 strip leading ZT/ZF | trade ZT/ZF on SR3 flow 14:15-15:30 FOMC days | 15-75 min | Jensen (2026) | Sharpe not reported [no] | not tested; FOMC-1 H2 (statement vs presser) rejected |
| 14 | Pre-FOMC day -1 drift | long the long end the day before FOMC, sized by uncertainty | 1 day, 8 a year | Pan and Peng (2025) | 10y -0.71 bps (t 2.2) [mixed] | overlaps FOMC-1 H1 (validated, thin) |
| 15 | Post-close multi-day reversal of last-half-hour surges | fade extreme r_LH over 1-3 days | 1-3 days | Baltussen et al. (2021) | 3-day β -19.6 (t -2.2) [weak] | not tested |
| 17 | Trade-at-settlement order-flow momentum | trade in the direction of TAS imbalance 14:55-15:00 | 30 s-15 min | Pirrong (2023) | Treasury figures not reported [no] | needs TAS data |
| 18 | Day-long / night-flat session seasonality | long ZB/UB in US hours, flat overnight, gated by stock-bond correlation | ~7 h | Hendershott, Livdan and Rösch (2020); Hu, Jin and Pan (2025) | ZB day +1.2 bps (t 2.0) vs night -0.3; UB day +3.3 [mixed] | SEAS-2 H2 (overnight reversal) rejected; day-vs-night not tested |
| 19 | Fed purchase-operation flow (crisis only) | long matching futures before NY Fed purchase operations in stress | 30 min | D'Amico et al. (2024); Song and Zhu (2018) | 2020: ~1 bp, larger in 20-30y [mixed; dormant] | not tested |
| 21 | Asia-Europe transition seasonality | hold 19:00/20:00-03:00 ET (or 01:30-03:30 after weak closes) | hours | Boyarchenko, Larsen and Whelan (NY Fed SR 917) | equity futures only; Treasury effect not reported [no] | SEAS-2: no stable overnight hour except the 18:00 reopen |
| 22 | EIA crude inventory spillover | trade Treasuries against the 10:30 Wednesday oil shock | 15-20 min | Alquist, Ellwanger and Jin (2020) | sign break after 2008; small [no] | not tested |
| 23 | Unconditional overnight-plus-first-half-hour momentum | sign of r_ONFH into the close | 30 min | Baltussen et al. (2021); Rosa (2022) | fails out of sample [no] | SEAS-1 family (r_ONFH) agrees: no |
| 24 | Multi-day auction cycle (5 days pre and post) | short 5 days before each auction, long 5 days after | 10 days | Lou, Yan and Zhang (2013); Somogyi, Wallen and Xu (2025) | collapsed after 2010 [no] | not tested; evidence says gone |

## What it adds to our queue

Large per-trade edges with a known calendar and little execution cost per bp: **#9 pre-refunding
long-end drift** (four a year, tens of bp claimed), **#4 60/40 rebalancing** (daily signal, 1-day
hold), **#18 day versus night** (one round trip a day, several bp), **#14 pre-FOMC day** (eight a
year). All need their citations checked first.
