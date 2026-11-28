# UST intraday alpha - roadmap

End goal: a library of validated 5-30 minute signals for UST cash (2y-30y OTR) and futures (TU-WN), combined by a cost-aware optimizer into outright-duration, curve, fly and basis books.

## Phase 0 - Tooling (done)
- Project skills: `ust-alpha-research`, `ust-factor-library`, `ust-portfolio-optimizer`, `ai-fleet`.
- Fleet: Claude orchestrates Codex (GPT-6.2-Sol xhigh), Grok 4.7 (high) and Antigravity (Gemini 4 Neon High) via `fleet.py`.
- First fleet run: literature map (Grok), practitioner/RV/data survey (Antigravity), factor spec (Codex) → `research/lit/`.

## Phase 1 - Data (blocking; user decision needed)
Minimum viable stack:
1. CME futures, all 8 contracts: 1s bars or tick with aggressor side + top-of-book (+ depth if possible), 3-5+ years. Options: Databento (CME MDP3, pay-per-use), CME DataMine, or the user's desk feed.
2. Cash OTR mids at 1s-1m (BrokerTec via LSEG/Bloomberg/desk), same window.
3. Cross-asset: ES, NQ, SR3 (SOFR futures), FGBL, USDJPY at 1s-1m.
4. Event calendar with actual/consensus and timestamps; auction results (TreasuryDirect / Fiscal Data API, free); CTD/conversion factors per contract.
Deliverable: `src/data/` loaders → clean parquet in `data/clean/`, G0 data-trust report.

## Phase 2 - Targets and harness
- `src/targets.py`: DV01-normalized forward bp moves for every instrument, curve and fly; roll and session masks.
- `src/eval/`: IC/decay/quantile/HAC t, walk-forward + purged CV, placebos, delay tests, cost model, trials logging, DSR/PBO.
- Codex implements it from a brief; Claude reviews; Antigravity + Grok do a goldfish review.

## Phase 3 - Factor sweep (parallel, by family)
Order of attack: order flow (A) → cross-tenor / futures-cash (D) → cross-asset (C) → event and auction (E) → momentum/reversal (B) → curve/fly RV (H) → basis (I). Conditioners (G) are added as interactions.
Each family is one brief to one worker; every result passes through the gates and gets logged in `research/trials.csv`.

## Phase 4 - Combination and optimizer
Ridge/IC-weighted baseline → regime-conditioned → online RLS. Risk model (EWMA + PCA), cvxpy optimizer with costs, Gârleanu-Pedersen trading speed. Separate duration / curve-fly / basis books.

## Phase 5 - Paper trading
Live-data paper trading ≥ 4 weeks, with drift monitoring and per-signal attribution. Any live trading is the user's decision and action.
