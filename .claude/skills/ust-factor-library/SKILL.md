---
name: ust-factor-library
description: Catalog of candidate intraday (5-30 minute) alpha factors for US Treasury cash and futures - order flow, momentum/reversal, cross-asset and cross-tenor lead-lag, macro-event and auction effects, seasonality, regime conditioners, curve/fly relative value and futures basis. Use when brainstorming, prioritizing or implementing UST factors, or when the user asks what signals to research next.
---

# UST intraday factor library

Seed catalog. Each entry is a hypothesis, not a result; status lives in
`research/ideas/final/` (ranked ideas by holding-period book) and `research/trials.csv`. Detailed formulas from the
research workers are merged into `references/factors_detailed.md`.
Test with the `ust-alpha-research` protocol.

Priority = (evidence in literature) × (data we can get) × (survives costs at 5-30m).

## A. Order flow & microstructure (outright; highest priority)
1. **Signed trade flow imbalance (OFI_trades)**: Σ aggressor-signed volume over 1/5/15m, normalized by rolling volume. Literature: order flow explains a large share of yield changes and is partly persistent.
2. **Book OFI (Cont-Kukanov-Stoikov)**: Σ Δbid size at best − Δask size, multi-level (1-5), per window.
3. **Depth imbalance**: (bid depth − ask depth)/(sum) over top-k levels; microprice − mid in ticks.
4. **Cross-contract flow**: flow in TY predicting FV/US and vice versa; aggregate DV01-weighted flow across the strip.
5. **Large-trade / iceberg detection**: signed volume from prints > p95 size.
6. **Absorption**: high flow with no price change (passive replenishment) → reversal or breakout conditioned on depth.

## B. Momentum / reversal (multi-scale)
7. Short-horizon reversal of 1-5m moves in non-event, low-flow conditions (liquidity provision).
8. Continuation of 15-60m moves when accompanied by flow and volume (information).
9. Intraday momentum: return from 18:00 (or 08:20) to 10:30 predicting the 14:00-15:00 window; first-30-min-after-data predicting the next 30m.
10. Trend strength / variance ratio as conditioner for 7 vs 8.

## C. Cross-asset lead-lag
11. ES/NQ returns over last 1-5m → UST (risk-on/off; sign and beta regime-dependent; rolling beta).
12. USDJPY, Bund (FGBL) / Gilt during London hours → TY/FV.
13. SOFR futures (SR3) front strip → TU/FV (policy path repricing first appears in STIR).
14. Oil / breakevens (TIPS) during inflation-sensitive regimes.
15. Residual lead-lag: UST return minus beta × leader return (catch-up of the lagging asset).

## D. Cross-tenor & futures-cash
16. Which tenor leads: TU/FV leading during policy news, US/WN during supply/term-premium news; trade the laggard.
17. Futures-vs-cash micro dislocation: cash OTR yield implied by futures (via CTD/basis) vs actual cash mid; revert within minutes.
18. Ultra vs classic (TN vs TY, WN vs US) spread deviation from rolling hedge ratio.

## E. Event-conditioned
19. Macro surprise response: post-release continuation in the first 5-30m scaled by standardized surprise; overreaction reversal after extreme surprises.
20. Pre-announcement drift (e.g. pre-FOMC), position squaring before 08:30.
21. Auction cycle: concession build into 13:00 auction, post-auction reversal; tail/stop-through (vs WI at 13:00) → next 30m.
22. Refunding announcement, Treasury borrowing estimates, Fed speakers (with a news feed).

## F. Seasonality / flows
23. Time-of-day return and vol profile (use as conditioner and for cost-aware timing).
24. Month-end index extension into the Bloomberg index strike → long-end bid, give-back after; quarter-end. Strike is **16:00 ET since 2021-01-14** (15:00 before): split samples at that date. Membership is fixed 2 business days before month-end (2-day lockout since Sep 2024).
25. Roll-week dynamics in calendar spreads and outright pressure.
26. CME 15:00 settlement window effects.

## G. Regime conditioners (gate/scale other signals, not standalone)
27. Realized vol (5m/1h/1d), MOVE, VIX.
28. Liquidity: spread in ticks, top-of-book depth, depth resilience.
29. Event proximity flags; session regime; trend vs mean-revert regime (HMM or variance ratio).
30. Positioning proxies: CFTC TFF (weekly, slow), futures OI changes.

## H. Curve / fly relative value (DV01-neutral)
31. PCA-residual reversion: residual of a tenor vs trailing level/slope/curvature fit; trade flies (2s5s10s, 5s10s30s, 5s7s10s) when |z| > k, horizon 15-60m.
32. Curve beta to level: when level moves fast, slope over/under-reacts relative to its rolling beta → revert.
33. Curve momentum after data (2s10s continuation on policy surprises).
34. Auction-tenor cheapening on the curve (e.g. 7y in fly ahead of 7y auction) and richening after.

## I. Futures basis / CTD / repo
35. Net basis and implied repo vs SOFR/GC: extremes revert (slower; mainly a conditioner intraday).
36. CTD switch proximity: changes in futures DV01 / convexity; hedge-ratio drift.
37. Calendar spread (front-back) vs fair value from carry and roll during roll window.

## Evidence-ranked first wave (fleet v2, 2026-11-27, verified)

Sources: `research/lit/academic_evidence_map.md` (Grok 4.7 high), `research/lit/practitioner_rv_and_data.md` (Gemini 4 Neon High), formulas in `references/factors_detailed.md` (Codex GPT-6.2-Sol, 59 YAML factors). Verification: `research/lit/VERIFICATION.md`.

Organizing facts (Grok v2): macro news is priced within ~1 minute (Ederington-Lee 1993; Balduzzi-Elton-Green 2001); cash-futures and equity-Treasury lead-lags are milliseconds (Dobrev-Schaumburg). What is slow enough for 5-30m: inventory and flow — auctions, post-news customer flow, index strikes, pre-release drift.

Outright / event (consensus of both Grok runs + Neon):
1. **Pre-release drift**: sign of futures return t−30m→t−2m before tier-1 releases predicts the move through t+5m (Kurov-Sancetta-Strasser-Wolfe 2019, ~40% of adjustment on 9/20 releases; re-estimate on recent data).
2. **Signed aggressor flow × thin depth**, 5-15m (Brandt-Kavajecz 2004; Pasquariello-Vega 2007; Dobrev et al. 2025): interaction term, scale by forecast dispersion.
3. **Month-end index extension**: long duration into the 16:00 ET strike, fade after (Soebhag et al. 2026, unverified; Dyer-Fleming-Shachar 2024).
4. **Post-news flow continuation**, minutes 1-15 after NFP/CPI/FOMC, signed by aggressor volume, entered after spreads normalize (Menkveld-Sarkar-van der Wel; Green 2004).
5. **Auction inverted V**: concession into 13:00, reversal after; tail/stop-through only as a scale (Fleming-Liu-Nguyen 2026 SR1188, 0.7-1.2bp; Lou-Yan-Zhang 2013).
6. **CME top-of-book imbalance**, 1-10m, strongest right after releases (Fleming-Mizrach-Nguyen 2018).
7. **TU/FV flow leads TY/US/WN on macro days** (Brandt-Kavajecz-Underwood 2007).
8. **Last 30m in the session's direction**, flat overnight (Baltussen-Da-Lammers-Martens 2021).

RV (Neon-ranked): depth-conditioned cross-tenor multi-level OFI on CME ICS (TUT, FYT, NOB; Cont-Cucuringu-Zhang 2023 lagged cross-OFI); auction-tenor fly inverted V; SR3 → TU/FV residual lead-lag; month-end curve flattener into strike; TN-vs-TY (TEX) / UB-vs-US (BOB) dislocation; roll-window calendar deviation; curve-beta catch-up; PCA fly only at |z| > 2.2, 30-60m.

Deprioritized by evidence: cash-leads-futures and ES/USDJPY leads at 5-30m (milliseconds today); first-half-hour momentum; directional trades in the first 15m post-release without a flow signal. Keep as cheap conditioner tests.

## Implementation notes
- Implement each factor as a pure function `f(data_until_t) -> value_t` in `src/ustalpha/factors/<family>.py` with a test that calls `ustalpha.eval.lookahead.assert_causal`.
- Every factor outputs a robust z-score; raw value saved alongside.
- Pre-register each test in `research/signals/<idea-id>/README.md` (template in the ust-alpha-research skill) and log every run in `research/trials.csv`.
