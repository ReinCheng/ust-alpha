---
name: execution-research
description: >-
  Fail-closed workflow for researching and measuring trade execution in limit-order-book markets
  (CME futures first, also cash bonds and equities): passive versus aggressive entry, causal
  multi-horizon markouts, adverse selection, FIFO and pro-rata queue-position fill simulation,
  Perold/Kissell implementation shortfall decomposition, post-trade TCA from fills and quotes,
  child-order scheduling (Almgren-Chriss, TWAP, VWAP, POV), and judging whether an alpha's edge
  survives execution costs. Ships tested Python scripts for every deterministic calculation. Use
  whenever someone analyzes fills, markouts, slippage, queue position, fill probability, passive
  vs aggressive execution, implementation shortfall, TCA, optimal scheduling, or asks if a strategy
  survives live execution, even without saying "skill". Triggers: execution, markout, TCA,
  slippage, queue position, fill rate, adverse selection, implementation shortfall, Almgren-Chriss,
  TWAP, VWAP, POV, 执行研究, 冲击成本, 滑点, 排队位置, 成交概率, 逆向选择, 执行缺口, 拆单, 交易成本分析.
license: Apache-2.0
compatibility: Python 3.11+ with numpy, pandas, scipy (pytest for tests).
metadata:
  version: "1.0"
---

# Execution research

A backtest that ignores fill mechanics, queue priority, adverse selection, and delay overstates live
P&L. An execution design is unproven until its fills, markouts, shortfall components, and alpha
survival pass every check below.

This skill complements (and does not duplicate) signal validation in `quant-alpha-research`,
Treasury signal protocol in `ust-alpha-research`, and portfolio construction in
`ust-portfolio-optimizer`. Use those skills to validate whether a signal predicts mid-prices; use
this skill to measure what happens between decision time and realized fills.

## Deterministic scripts (use instead of re-deriving formulas)

Every script runs with `numpy`, `pandas`, and `scipy` only, supports `--help`, and is tested on
known-answer simulations (`tests/test_execution_research.py`).

```bash
E=<this skill's directory>/scripts
python $E/markout_tca.py --help   # validate | markout | tca | survival | report
python $E/queue_sim.py --help     # FIFO & pro-rata queue-position fill simulator
python $E/shortfall.py --help     # Perold / Kissell implementation shortfall decomposition
python $E/schedule.py --help      # ac | frontier | twap | vwap | pov | compare
python $E/simulate.py --help      # synthetic LOB, fills, parent orders, volume curves, dirty logs
```

**Sign and unit conventions (state explicitly in every report):**
- `side`: `+1` = BUY, `-1` = SELL.
- **Cost / slippage / shortfall / adverse selection > 0** means WORSE execution.
- **Spread capture / mid markout / fill markout > 0** means FAVORABLE to the filled position.
- Exact identity at every horizon `h`:
  `effective_cost = realized_cost(h) + mid_markout(h)` and
  `fill_markout(h) = spread_capture + mid_markout(h) = -realized_cost(h)`.
- Explicit units via `--unit`: `ticks` (CME Treasury futures primary), `bp_yield` (DV01-normalized
  bonds/futures), or `bps` (equities/general). Timestamps are UTC tz-aware; markouts never cross
  session breaks or contract rolls.

## Workflow

### 1. Write the execution study plan (before measuring)
Fill in `assets/execution-study-plan.md`: instrument and matching engine (FIFO outright vs pro-rata
spread vs cash LOB/RFQ), units, order-entry latency, decision vs arrival clocks, markout horizons,
fallback policy (`cancel` vs `cross`), stress multiplier (default `1.5x`), and kill criteria.

### 2. Audit fill and quote integrity (fail-closed)
Run `python $E/markout_tca.py validate --fills fills.csv --quotes quotes.csv`. Fix every `block`
issue (crossed quotes `bid > ask`, backward timestamps, duplicate `fill_id`, invalid sides,
non-positive prices/quantities, fills before the first quote) before computing any metric. Inspect
`warn` items (locked quotes, stale quotes, fills outside the BBO band). Never drop bad rows
silently.

### 3. Measure markouts, adverse selection, and post-trade TCA
Run `python $E/markout_tca.py report --fills fills.csv --quotes quotes.csv --horizons 0.1,1,5,30,60 --unit ticks --tick-size <tick> --out study/`.
- Always split by `liquidity_flag` (`passive` vs `aggressive`), never report only pooled averages.
- Check the full markout curve (100ms through 60s+): a passive fill that earns `+0.5` tick spread
  capture at `t=0` but suffers `-1.5` ticks mid markout by `+30s` loses `-1.0` tick net (`realized_cost = +1.0`).
- Report Newey-West standard errors and t-statistics on markouts; check explicit fees/rebates.
- Details and instrument specifics (CME Globex FIFO/pro-rata, cash bonds, equities):
  `references/markouts-and-adverse-selection.md`.

### 4. Simulate passive queue position and the winner's curse
Before assuming passive execution improves net P&L, simulate resting orders against L1/L2 quotes
and trades with realistic latency (`--latency-ms`):
`python $E/queue_sim.py --orders orders.csv --quotes quotes.csv --trades trades.csv --matching fifo --cancel-model proportional --fallback cancel`.
- Run all three cancellation bounds (`conservative`, `proportional`, `optimistic`) to bracket fill
  probability; never trust an optimistic-only fill model.
- Compare `filled_decision_markout` against `missed_decision_markout`. When missed orders move
  favorably and filled orders move adversely (`adverse_selection_gap > 0`), passive posting suffers
  from the winner's curse.
- Compare `passive_strategy_cost` (including opportunity cost on missed fills, or `--fallback cross`
  crossing cost) directly against `immediate_aggressive_cost`. Details: `references/queue-and-fill-models.md`.

### 5. Decompose implementation shortfall (parent & child orders)
For multi-slice or delayed orders, run:
`python $E/shortfall.py --orders parent_orders.csv --fills child_fills.csv --unit bps`.
- Reconcile `total_is = delay_cost + execution_cost + opportunity_cost + explicit_fee_cost` to
  machine precision (`max_reconciliation_error ~ 0`).
- Separate **decision-to-arrival delay** (signal latency / portfolio construction lag) from
  **arrival-to-fill execution cost** (desk/algo performance), and never omit **opportunity cost** on
  unfilled shares (`Q_unfill / Q * side * (P_end - P_decision)`).
- When `post_trade_px` or child `fill_mid_px` is available, inspect permanent vs temporary impact
  and spread vs intraday drift. Details: `references/shortfall-and-tca.md`.

### 6. Optimize child-order scheduling (for size or fast alpha decay)
Compare TWAP, VWAP, POV, and discrete Almgren-Chriss on a causal intraday volume curve:
`python $E/schedule.py compare --qty X --horizon T --sigma s --gamma g --eta e --risk-aversion lam --profile volume_profile.csv`.
- Trace the mean-variance efficient frontier (`schedule.py frontier`) to make the impact-vs-risk
  trade-off explicit.
- When alpha decays quickly (`--alpha-drift`, `--alpha-halflife`), front-load even at low risk
  aversion; when size is small relative to top-of-book depth, check whether slicing adds timing risk
  without reducing temporary impact.
- Inspect `max_participation` (warn above 10–15% of interval volume) and the square-root impact
  diagnostic (`sqrt_impact_total`). Details: `references/optimal-scheduling.md`.

### 7. Test whether alpha survives execution (verdict gate)
Run `python $E/markout_tca.py survival` (or pass `--gross-alpha` to `report`) using realized
aggressive costs, passive spread capture, passive adverse selection, simulated fill probability,
miss policy, alpha half-life, and `1.5x` stress costs.
- **`SURVIVES`**: net edge > 0 under both base and stress costs, and base edge retention >= 40%.
- **`MARGINAL`**: base net > 0, but fails stress or retention < 40% (do not scale without
  improving execution style or reducing turnover).
- **`FAILS_EXECUTION`**: base net <= 0 under realistic fill mechanics.

## Verify tools on known answers before trusting real logs
```bash
python $E/simulate.py dirty --out-dir /tmp/exr_dirty       # must trigger FIX_DATA on all 6 bugs
python $E/simulate.py fills --out-dir /tmp/exr_fills       # recovers -1.0 tick net passive markout
python $E/simulate.py lob --out-dir /tmp/exr_lob           # recovers +4.0 tick adverse_selection_gap
python $E/simulate.py parent-orders --out-dir /tmp/exr_is  # exact IS reconciliation
```

## Report to people
Lead with the verdict (`FIX_DATA`, `SURVIVES`, `MARGINAL`, or `FAILS_EXECUTION`), one compact table
(passive vs aggressive effective cost, 30s markout, fill rate, IS breakdown, base vs 1.5x stress
net edge), the top two drivers of slippage, and the concrete execution change to test next.

## References (load as needed)
- `references/markouts-and-adverse-selection.md`: markout curves, TCA identities, venue mechanics.
- `references/queue-and-fill-models.md`: FIFO vs pro-rata, cancel assumptions, latency, winner's curse.
- `references/shortfall-and-tca.md`: Perold IS, Kissell expanded IS, benchmarks, post-trade audits.
- `references/optimal-scheduling.md`: Almgren-Chriss, Obizhaeva-Wang resilience, TWAP/VWAP/POV, square-root impact.
- `references/pitfalls.md`: 15 execution-research traps with symptoms and fixes.
- `references/literature-and-tools.md`: key academic papers, books, and open-source tools.
