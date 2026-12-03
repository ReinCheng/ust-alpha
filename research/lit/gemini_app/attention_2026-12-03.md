# Pre-release attention and the reaction to 08:30 releases (Gemini Deep Research #14, unverified)

Source: Gemini Deep Research "Treasury Futures Macro Attention Effects" (Gemini app, Neon High; sent
2026-12-03 07:05, plan read and started 07:12, report read 08:50), report "Pre-Release Investor
Attention and Post-Announcement Dynamics in U.S. Treasury Futures", transcribed by Claude. **All
numbers and citations are Gemini's and unverified**; Gemini marks which sources are peer-reviewed.
bp = basis point of yield.

## Findings

### The attention effect
1. **Kroner (FEDS 2025-022, working paper):** pre-release attention = Bloomberg Terminal news shares
   by topic (CPI-IA, NFP-IA, Fed-IA), 16 macro releases plus FOMC, 1996-July 2023, on eurodollar
   futures and 2/5/10/30-year Treasury yields. Two-year yield sensitivity to CPI rose from 0.7 to
   5.2 bp in June 2021-July 2023. Over days 0-8 (local projections, Driscoll-Kraay errors):
   high attention (95th percentile) jumps on days 0-2 then reverses on days 2-8; low attention (5th
   percentile) shows "some evidence of underreaction" (drift). Bands shown are 68% and 90%; day-by-day
   Treasury coefficients were not recoverable.
2. Kroner's inflation-swap interaction (166 CPI releases): News × CPI attention +3.02 (t 2.80) at
   1 year, +1.86 (t 3.65) at 2 years, small at 5-30 years; Bloomberg forecast disagreement enters
   negatively (−2.07, t −2.72 at 1 year).
3. **Intraday amplification is the robust part:** pre-release attention (Bitly clicks, 2012-2018,
   79 payroll days) raises 30-minute yield jumps by +2.87 bp (2-year), +3.42 (5-year), +2.66
   (10-year) (Benamar, Foucault and Vega, RFS 2021); weekly-option implied volatility amplifies
   payroll reactions in ZF, ZN, ZB (t −4.7 to −5.1) (Wright, NBER WP 28306).
4. **The multi-day reversal is contested:** Benamar, Foucault and Vega find no post-payroll reversal
   or drift over 1-30 days; Zhou (IMF WP 26/247) finds pass-through about 1.0 into quarterly yields
   (2013-2026), short-rate repricing persisting three months or more and only term premia fading
   within a month; no intraday-to-close reversal in ZF or ZN.
5. **Forecast dispersion dampens jumps** (−3.1 to −3.6 bp post-COVID CPI; −17.6 to −26.0 pre-2020
   payrolls) and the sensitivity to short-rate uncertainty rotated from payrolls (pre-2020) to CPI
   (post-COVID) (Hördahl, Kısacıkoğlu and Xia, BIS WP 1361, 2026).
6. **Regime dependence:** CPI sensitivity of 2-year yields near zero before March 2022, then large,
   then 0.7 bp after the September 2024 cuts (Bauer, Pflueger and Sunderam; Zhou). About 41% of the
   2020-2023 rise in 10-year yields came in 30-minute windows around eight release types (Cieslak,
   McMahon and Pang 2024). The 2020 end of the press-lockup electronics removed much of the
   pre-release drift found by Kurov et al. (2019).

### Attention measures computable before 08:30 with history from 2010 (Gemini's ranking)
7. (1) CME Treasury futures pre-release volume, realized volatility, depth and spread (ZT, ZF, ZN,
   ZB from before 2010; UB from 2010; TN from 2016), normalised against trailing non-release
   mornings; (2) option-implied volatility: monthly/quarterly options, weekly options from 2011,
   MOVE, short-rate uncertainty; (3) Bloomberg forecast dispersion (dampens); (4) recent surprise size;
   (5) news counts (RavenPack, Bloomberg); (6) newspaper attention indices; (7) Google Trends (weekly,
   re-sampled, look-ahead issues); (8) prediction markets (Kalshi from 2021, not usable for 2010).
8. Pre-release option hedging premia (S&P options, not Treasury) are significant before FOMC, payrolls,
   CPI, GDP and claims, not before PPI or retail sales (Londono and Samadi 2023).

### Related drift and reversal evidence
9. Pre-release drift: 7 of 20 releases drift in the right direction from 30 minutes before (ZN,
   2008-2014), 40-50% of the total move (Kurov et al., JFQA 2019); curtailed after the 2020 lockup ban.
10. End-of-day continuation and three-day reversal in bond futures (Baltussen, Da, Lammers and
    Martens, JFE 2021: three-day reversal coefficient −19.6, t −2.2).
11. Post-FOMC drift after target changes (10-year: 1.7 bp on day 1, 14 bp by day 50 per 10 bp
    surprise); none on non-change days.
12. Long-end overreaction to short-rate shocks reverses over 3-9 months (Hanson, Lucca and Wright,
    QJE 2021).
13. A one-tick round trip costs about 0.31-0.46 bp of yield across ZT-UB (Gemini's arithmetic) and
    widens 2-4x in 08:30-08:35; Gemini argues only edges of 1.0-1.5 bp a trade or more are worth
    testing.

## Gemini's ten rules (edges are ex-ante guesses, not backtests)

| # | Rule | Instrument, entry → exit | Condition | Edge (bp) |
|---|---|---|---|---|
| 1 | End-of-day gamma continuation on release days | ZN/TN, 14:30 → 15:00 | 10-year implied vol > 67th pct and the day's move ≥ 1.5 trailing s.d. | 0.8-1.5 |
| 2 | Three-day reversal of high-attention release-day moves | UB/ZN, 15:00 T → 15:00 T+3, fade | news share > 80th pct and \|08:25→15:00 move\| ≥ 8 bp with same-sign 14:30-15:00 | 1.5-3.0 |
| 3 | High-dispersion second-stage continuation | ZF/ZN, 08:35 → 15:00 | survey dispersion > 75th pct, \|surprise\| ≥ 1 s.d., order flow aligned | 1.2-2.5 |
| 4 | Pre-release depth-withdrawal overshoot fade | ZT/ZF, 08:35 → 11:00 | depth shock and jump > 2x surprise-implied, flow not confirming | 0.8-1.8 |
| 5 | Curve-hedged high-attention CPI term-premium reversal | long TN/UB vs short ZT, T+1 15:00 → T+5 15:00 | CPI y/y > 3.55%, EFFR > 0.5%, attention > 90th pct | 1.5-3.5 |
| 6 | Auction-concession relief after releases | TN/UB long, 08:45 → T+2 15:00 | 10/30-year auction within two days, high implied vol, concession ≥ 3 bp | 1.0-2.5 |
| 7 | Kroner outright multi-day fade | ZN/ZF, T+1 15:00 → T+5 15:00, fade | attention ≥ 90th pct, \|surprise\| ≥ 1 s.d., \|move\| ≥ 8 bp | 1.5-3.0 |
| 8 | Low-attention multi-day drift | ZF/ZN, 08:45 → T+5 15:00 with the surprise | news share ≤ 20th pct, pre-release volume < 0.85x normal, \|surprise\| ≥ 1.25 s.d. | 0.8-2.0 |
| 9 | Pre-release informed flow, non-BLS releases | ZN, 08:05 → 08:29:50 | pre-release volume and order flow | 0.4-1.0 |
| 10 | Stressed-regime minute drift with Kalshi | ZT/ZF, 08:32 → 09:00 | MOVE > 110, Kalshi width | 0.3-1.2 |

## Claude's reading

**What ATT-1 can test on data we hold.** Our 08:30 calendar covers the BLS releases (payrolls, CPI,
PPI, import prices, ECI; 880 events since 2009), not retail sales, claims, GDP or PCE. Attention
proxies we hold since 2010: pre-release Treasury futures volume and realized volatility against
trailing non-release mornings (Gemini's most practical proxy), the overnight move, and option prices
(monthly ZN options since 2010, weekly since 2011). We do not hold Bloomberg news shares, survey
dispersion or consensus forecasts, so the "surprise" must be proxied by the first minutes' move (as
in GK-112). Rules 2, 7 and 8 are testable in that form; rule 1 is close to SEAS-1 (rejected); rules
3, 4, 9 and 10 need data we lack.

**The evidence is weaker than the headline.** The robust result (attention amplifies the first
30 minutes) is an intraday effect that GK-112 already found costs too much to fade or follow. The
multi-day part, which is what a cost-sensitive desk could trade, rests on one working paper and is
contradicted by a peer-reviewed one (no reversal after payrolls) and by an IMF paper (full
pass-through). It is also strongly regime-dependent: near zero before 2022, large in 2022-2024,
small again after the 2024 cuts. A pre-registration must therefore state its regime cut in advance
and expect a weak development sample (2010-2018 was mostly a low-sensitivity regime).

**Holdout.** The 08:30 holdout of 2024-01 to 2025-07 (GK-112 never ran it) is still unused for any
multi-day post-release statistic; it falls in the post-2024 low-sensitivity regime, so it is a hard
test.

**Next:** ATT-1 pre-registration around rules 7 and 8 (fade high-attention moves, follow
low-attention moves, over days) with pre-release volume and option-implied volatility as the
attention measures, BLS releases only.
