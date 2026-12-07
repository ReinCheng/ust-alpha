# DR#33 · Portfolio construction for weak systematic US rates sleeves (Gemini Deep Research, 2026-12-07)

Prompt topic: can a book of thin US Treasury futures sleeves reach an annual Sharpe of 2-3 and
about USD 5k a day; how to combine, size and execute (text report, tables only). Read by Claude on
2026-12-07. Numbers below are the report's, with its sources; none is verified by this desk unless
said. The report ran on about 890 web sources; it did not see this desk's data or costs.

## Main claims

1. **Target.** A net Sharpe of 3 from thin US-rates calendar-event sleeves (each 0.3-0.8 in
   backtests) is "almost certainly unachievable"; above about 1.4-1.8 is "structurally improbable"
   without going beyond US rates calendar events.
2. **Decay.** Published out-of-sample and post-publication decay (26% out of sample and 58% after
   publication over 97 anomalies, McLean-Pontiff), multiple-testing haircuts of 50-60% on modest
   Sharpes, and a 73-75% median live drop across 215 bank QIS strategies imply that 0.3-0.8
   research survivors realise about 0.2-0.45 live.
3. **Correlation ceiling.** Three principal components carry about 97-98% of Treasury return
   variance. With average pairwise sleeve correlation 0.05, an infinite number of 0.35-Sharpe
   sleeves caps at 1.57; 0.5-Sharpe sleeves need about 76 sleeves to reach 2.0 and never reach 2.5.
4. **Benchmarks.** Post-2010 systematic futures and single-domain rates benchmarks realise 0.3-0.8
   net (SG CTA 0.56, MPI Barclay Elite Systematic 0.39, BarclayHedge fixed-income arbitrage 0.32
   excess 2022-2026). Books that print 2.2-3.6 (multi-strategy pods, global FI relative-value
   platforms) do it with dozens of teams across asset classes, cash-futures basis, swaps and
   leverage.
5. **Capacity is not the binding constraint at USD 5k a day** for multi-day Treasury futures
   events: at Sharpe 2-3 the active-day risk is about USD 4.4k-11.9k per bp (70-188 ZN contracts),
   below the report's square-root impact thresholds for 1-day to multi-day event trades. The
   bottlenecks are independent breadth, half-tick friction on intraday trades and out-of-sample
   decay.
6. **Construction.** (a) Add non-calendar rates sleeves (carry and roll, curve flies,
   medium-to-long-horizon yield trend) and adjacent G10 rate or macro futures to get 15-25
   independent bets; (b) Ledoit-Wolf shrinkage with an equal-Sharpe prior or hierarchical risk
   parity, no sample means; (c) net overlapping sleeves into one position per contract before
   execution, with hysteresis bands and partial adjustment on continuous signals; (d) size each
   trade by the instrument's conditional yield volatility with explicit active-day DV01 caps, not
   by trailing P&L volatility or Kelly fractions.
7. **Sparse-event sizing trap.** Trailing 20-day P&L vol collapses between events; equalising
   annual dollar vol across sleeves with different duty cycles forces very large single-day bets
   (a 12-day month-end sleeve risks 4.6x a daily sleeve's day). Normalise each event trade by the
   instrument's conditional vol instead.
8. **Volatility targeting** does not raise Sharpe in bonds or rate futures (Harvey et al. 2018)
   but roughly halves vol-of-vol at negligible cost; keep it for risk control.
9. **Execution.** Netting and buy/hold banding are the main cost savers (Novy-Marx and Velikov
   2016; Garleanu and Pedersen 2013). Passive limit orders do not rescue directional futures
   signals (missed-opportunity cost; co-located firms dominate queue priority on CME FIFO
   outrights); claims that execution alone adds a full Sharpe point have no independent evidence.

## Claude's reading (2026-12-07)

This agrees with what the desk's own numbers now say. The Antigravity audit of the sleeve ledger
(`research/book/review_agy/REVIEW.md`) found that the version-1 book's Sharpe of 1.77/1.30 rests
largely on trades from a failed holdout; claim 2 is the same lesson at industry scale. Three
consequences for the plan (`research/BOOK_2026-12-07.md`):

1. **Breadth beyond US Treasury calendar events is required** for Sharpe 2+. Candidates the desk
   can study with data it might hold or buy: carry/roll and curve sleeves on held futures; medium-
   horizon yield trend (TSM-1 and XMOM-1 failed in their forms; the report's form is slower); G10
   rate futures (Bund, Gilt, JGB, Canadian, Australian) and SOFR, which need data the owner would
   have to approve. This is an owner decision (scope and data budget).
2. **Sizing rule for BOOK-1**: conditional instrument yield vol with active-day DV01 caps (claim
   7), which also answers the audit's finding F8 (drought-diluted sd).
3. **EXEC-1 expectations lowered**: execution can cut cost, not create a Sharpe point; netting is
   the main lever, which needs minute-level positions per sleeve.

Nothing is pre-registered from this report.

## Grok's check of the numbers (2026-12-07, `grok_dr33/check.md`)

Survive: the correlation identity (1.57 cap, 76 sleeves), McLean-Pontiff 26%/58%, the QIS
deterioration (Suhonen, Lennkh and Perez 2017: median 73%, 1.20 backtest to 0.31 live; fixed income
at least half), the duty-cycle sizing trap, Harvey et al. 2018 on vol targeting in bonds, the
execution ideas (netting, banding, partial adjustment; Kurth et al. 2026 on passive limits), the
CFTC worked-order cost for ZN, Aurum's FIRV 1.95. Do not survive: "live 0.2-0.45" (the QIS median
implies about 0.08-0.22; 0.2-0.45 is a milder judgment), a flat 50-60% Harvey-Liu haircut, the
0.05 pairwise correlation as a description of US calendar sleeves (they share the level factor),
SG CTA 0.56, MPI 0.39 and Mariner 3.21 (not found), the "halves vol-of-vol" factor. Working rule
for the desk: budget to keep at most about half of a thin backtest Sharpe; breadth must be residual
breadth, not more calendar bets on the level factor.
