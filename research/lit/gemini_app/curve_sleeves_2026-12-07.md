# DR#44: post-2018 evidence for slower curve, butterfly and STIR futures signals (2026-12-07)

Gemini app Deep Research (Neon High), chat "Treasury Curve Strategy Research", report "Post-2018
Evidence for Slower US Treasury Curve, Butterfly, and STIR Futures Signals", finished 19:11. Read by
Claude in the app; notes below are Claude's summary (no text copied beyond short quotes). Citations
not yet source-checked: a Grok check is queued. Several 2025-2026 working papers and blogs are cited;
treat every number as unverified until the check.

## Headline

- No audited net-of-cost post-2018 backtest of a US-only DV01-neutral futures curve or fly rule
  exists in public work. Evidence splits three ways: (a) credible post-2018 US structural support,
  (b) support mainly from multi-country or vendor-simulated studies, (c) pre-2018 anomalies that
  decayed.
- Strongest post-2018 US support, by the report: QRA pre-announcement drift and 1-15 day
  supply-shock slope persistence (FRB Kansas City RWP 26-04; Hartley and Rigon 2025; a pre-TRA
  working paper); quarter-end repo spikes gated by liquidity (FEDS Notes June 2025); and equity-
  drawdown front-end expectation errors (Schmeling, Schrimpf and Steffensen 2022, JFE).
- Weaker support: macro-filtered slope trend (vendor and AQR notes) and PCA-neutral butterfly
  reversion (theory from NBER WP 32472, five-factor cash pricing; no futures Sharpe).
- Decayed or broken: auction-cycle concessions (halved intraday since 2015; vanish in futures once
  month-end days are removed), raw TFF leveraged-fund positioning (contaminated by the basis trade,
  USD 0.8-1.2 trillion), Cochrane-Piazzesi forward regressions (negative out-of-sample R2), swap
  Vasicek RV (Sharpe collapsed out of sample 2012-2021).

## Family notes (report's claims)

1. Carry and roll-down: Martens et al. (FAJ 2019) duration-neutral curve carry across 10-13
   markets 1985-2014; correlation 0.70 with betting-against-beta; near-zero correlation with
   month-end extension.
2. Curve momentum: Sihvonen (2024, Review of Finance) one-month momentum lives in level (PC1) at
   the front end; Martellini et al. (2022, JFI) no cross-sectional momentum, but cross-sectional
   reversal at 6-12 months (Sharpe 0.23-0.34, NW t 4.1). Newfound (2019, simulated futures):
   slope trend works at 4-8 month lookbacks; curvature trend fails.
3. Model-based RV (CP factor, Vasicek swap RV): fails out of sample.
4. PCA-neutral fly reversion: 5-20 day half-lives, 12-26 round trips a year, 10-20 independent
   bets a year; at about 0.47 bp round trip, cost drag about 0.17 Sharpe post-2018 and 0.34
   pre-2018 (low vol). Naive 50/50 flies carry slope exposure; PC1/PC2 neutralising is required.
5. TFF positioning: not a standalone entry; crowding filter at most.
6. Supply (QRA, auction cycle, bill share): QRA supply surprise of +1% of GDP steepens 10y-3m by
   7-20 bp, persisting over about 15 business days (FRB KC RWP 26-04).
7. Month-end and quarter-end: EOM 2s10s flattener 0.07-0.13 bp a month net (thin); quarter-end
   SOFR-on-RRP spikes since 2017, zero in 2020-2022 QE, back from late 2022; no net Sharpe for
   SR1-ZQ trades; SR1 started 2018-05-07.

## Ranked rules (report's own specification, summarised)

1. Macro-filtered slope trend on 2s10s and 5s30s: half price trend (63- and 126-day DV01-neutral
   steepener return, vol-scaled, clipped at 2) plus half macro (ALFRED core CPI z minus
   unemployment gap z: overheating flattens); rebalance every 10 trading days with a 0.25 buffer.
2. PCA-orthogonal fly reversion (2s5s10s, 5s10s30s): 252-day PCA on GSW yields, residual z on a
   126-day window; enter |z| >= 1.75 if ADF p < 0.10, half-life 3-25 days, |z| covers 4x cost, the
   Hu-Pan-Wang noise guard is off and no month-end belly guard; exit at |z| <= 0.25 or 20 days,
   stop at 3.5.
3. QRA: pre-TRA one-day flattener, then a 15-day steepener/flattener after the refunding
   announcement on the sign of the supply surprise (4 events a year; 16 in 2019-2022).
4. (a) Equity-drawdown front-end steepener: Friday 15:00, S&P 21-day return <= -5% and EFFR >= 1%
   → long ZT vs ZN steepener plus ZQ 6th-9th month vs 1st month, hold 20 days. (b) Post-FOMC 5s30s:
   if the 2-year GSW yield moves >= 6 bp on the FOMC day, trade 5s30s flattener (hawkish) or
   steepener (dovish) from T+1 to T+20.
5. TFF crowding (risk filter rather than entry).
Addendum (post-2018 only, cannot pass our development window): SR1-ZQ quarter-end repo basis,
gated on ON RRP below USD 500bn and falling, SOFR-EFFR rising.

Costs quoted (non-member, one tick, yield bp round trip): ZT 0.24-0.27, ZF 0.21-0.24, ZN 0.27-0.28,
ZB 0.28, UB 0.18, SR3 pack about 0.35-0.39. Our desk-v1 numbers stay the reference; these are not used.

## Claude's reading

- Overlaps with work already queued: rule 1 price part = SLOPEMOM-1 (batch 16, M15), macro part =
  ECON-1 (batch 15, L3); rule 3 supply part = QRASIZE-1 (batch 16, M5); rule 5 = TFF-1 (batch 15).
- New for L0 batch 17 (futures data we hold): FLYPCA-1 (rule 2, on futures-implied or GSW yields,
  traded in ZT/ZF/ZN and ZF/ZN/UB), EQDD-1 (rule 4a; note DR#41 said the equity-drawdown premium
  failed in 2022-23 without a gate, so EFFR >= 1% is the gate), FOMCDRIFT-1 (rule 4b), PRETRA-1
  (the one-day pre-refunding flattener in rule 3).
- The report's 2010-2018 restriction is sensible: GSW yields are a smoothed curve, so a fly residual
  on GSW is partly fit noise; trade it in futures and score it on futures P&L only.
- Rule 1's 0.25 buffer and its 50/50 weights are free choices; freeze them before looking.

## Source check (Antigravity, 2026-12-07 night)

Grok was out of balance, so Antigravity (Gemini 4 Neon High, read mode) checked the twelve claims:
`research/lit/gemini_app/agy_check/dr44_check.md` (sources in `dr44_sources.md`). Eight are marked
verified and four partly verified. Caveat: the headless run had web search only and could not open
pages or PDFs, so "verified" rests on search summaries, not on reading the source tables. Treat
numbers from this report as leads until a page is opened.
