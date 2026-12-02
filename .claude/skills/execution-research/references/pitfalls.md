# Execution Research Pitfalls

Fifteen common execution-research errors, their symptoms, and how this skill's workflow prevents
them. For signal-level statistical pitfalls (p-hacking, leakage, PBO), see
`quant-alpha-research/references/pitfalls.md`.

| # | Pitfall | Symptom | Fix |
|---|---|---|---|
| 1 | **Mid-price fill assumption** | Backtest assumes fills at `(bid+ask)/2`; live strategy bleeds half-spread + impact | Always test aggressive crossing at touch + fees first, and model passive fills via `queue_sim.py` |
| 2 | **Naive touch-fill assumption** | Passive limit order assumed filled whenever any trade hits `limit_px`, ignoring queue depth | Track `q_ahead` in FIFO (`queue_sim.py --matching fifo`); only fill after queue clears or price trades through |
| 3 | **Ignoring adverse selection on passive fills** | Passive `effective_cost = -0.5` tick looks great, yet live P&L loses money | Inspect full markout curve (`markout_tca.py markout`) out to 30s–300s and check `realized_cost` |
| 4 | **Survivorship of filled orders (winner's curse)** | Measuring only filled passive orders hides that winning signals went unfilled | Report `missed_decision_markout`, `adverse_selection_gap`, and `opportunity_cost` on unfilled qty |
| 5 | **Look-ahead quote alignment** | Using nearest quote (`direction="nearest"`) or same-bar close as arrival mid | Strictly causal `direction="backward"` (`quote_ts <= fill_ts`) enforced in `markout_tca.py` and `queue_sim.py` |
| 6 | **Zero order-entry latency** | Assuming passive order lands at `decision_ts` before competing HFTs react | Set realistic `--latency-ms`; run a latency sweep (`1ms -> 5ms -> 25ms -> 100ms`) |
| 7 | **Optimistic cancel-ahead bias** | Assuming 100% of L1 depth decreases came from ahead of your queue position | Always bracket fill rates with `conservative`, `proportional`, and `optimistic` cancel models |
| 8 | **Using FIFO for pro-rata instruments (or vice versa)** | Wrong fill rates on CME Treasury calendar/ICS spreads vs outrights | Match `--matching fifo` (outrights, equities) vs `--matching prorata` (CME spreads) |
| 9 | **Dropping unfilled orders from IS** | Arrival slippage looks tiny because hard-to-fill orders were canceled | Include `opportunity_cost = (Q_unfill/Q)*side*(P_end - P_decision)` via `shortfall.py` |
| 10 | **Judging execution only against interval VWAP** | Slow or large orders move VWAP toward their own fills and appear to "beat VWAP" | Always report Decision IS and Arrival IS alongside VWAP slippage |
| 11 | **Hiding decision-to-arrival delay** | Measuring only from desk arrival `P_a` misses alpha decay between signal time `t_d` and order release `t_a` | Log both `decision_px` and `arrival_px` and inspect `delay_cost` separately from `execution_cost` |
| 12 | **Same-day volume profile in VWAP** | Using realized volume of day $d$ to set VWAP weights on day $d$ (look-ahead!) | Build intraday volume curves strictly from trailing historical days (separated by event/normal days) |
| 13 | **Crossing session breaks or contract rolls** | Giant fake markouts at 17:00–18:00 ET CME break or front-to-back roll | Mask horizons crossing gaps `> session_gap_s` and group strictly by `(instrument, contract)` |
| 14 | **Ignoring fees, rebates, and tick-size changes** | Using one static bps assumption across venues or ignoring historical tick changes | Include explicit per-fill fees/rebates and convert units using date-specific tick size / DV01 |
| 15 | **Pooling passive and aggressive fills** | Pooled `effective_cost ≈ 0` hides `-1.0` tick toxic passive fills averaged with `+0.5` tick crosses | Always stratify TCA and markout curves by `liquidity_flag` (`passive` vs `aggressive`) and regime |
