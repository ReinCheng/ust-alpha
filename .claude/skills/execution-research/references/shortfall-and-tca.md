# Implementation Shortfall and Transaction Cost Analysis (TCA)

## Contents
1. Perold (1988) paper-vs-real Implementation Shortfall
2. Exact four-part decomposition and finer Kissell (2006) splits
3. Decision price vs arrival price vs interval VWAP benchmarks
4. Practical post-trade TCA workflow and diagnostics
5. Confidentiality and cost-model disclosure

## 1. Perold (1988) paper-vs-real Implementation Shortfall

Perold (1988) defined **Implementation Shortfall (IS)** as the performance difference between a
hypothetical *paper portfolio* (filled instantaneously at the decision price $P_d$ with zero cost)
and the *actual realized portfolio* (filled partially or fully at average price $\bar{P}$ with
explicit fees $F$, with any unfilled portion valued at end-of-window price $P_e$).

For a parent order of side $s \in \{+1, -1\}$, target quantity $Q > 0$, filled quantity
$Q_{\text{fill}} \in [0, Q]$, unfilled quantity $Q_{\text{unfill}} = Q - Q_{\text{fill}}$, and
explicit fees $F$:

$$\text{PnL}_{\text{paper}} = s \cdot Q \cdot (P_e - P_d), \qquad \text{PnL}_{\text{real}} = s \cdot Q_{\text{fill}} \cdot (P_e - \bar{P}) - F,$$

$$\text{IS}_{\text{total}} = \frac{\text{PnL}_{\text{paper}} - \text{PnL}_{\text{real}}}{Q}.$$

Positive $\text{IS}_{\text{total}}$ always means real performance lagged paper performance (cost).

## 2. Exact four-part decomposition and finer Kissell (2006) splits

Introducing the **arrival price** $P_a$ (mid-price when the order reaches the execution desk or
router at $t_a \ge t_d$), $\text{IS}_{\text{total}}$ decomposes with **zero residual**:

$$\text{IS}_{\text{total}} =
\underbrace{\frac{Q_{\text{fill}}}{Q} \cdot s \cdot (P_a - P_d)}_{\text{1. Delay cost}}
+ \underbrace{\frac{Q_{\text{fill}}}{Q} \cdot s \cdot (\bar{P} - P_a)}_{\text{2. Execution / Trading cost}}
+ \underbrace{\frac{Q_{\text{unfill}}}{Q} \cdot s \cdot (P_e - P_d)}_{\text{3. Opportunity cost}}
+ \underbrace{\frac{F}{Q}}_{\text{4. Explicit fees}}.$$

`scripts/shortfall.py` verifies `reconciliation_error = total_is - (delay + execution + opportunity + fees)`
on every order (`< 1e-12` in unit tests).

### Finer splits of Execution / Trading Cost
Following Kissell & Glantz (2003) and Kissell (2006), execution cost vs arrival can be further
unbundled when additional reference prices are recorded:
1. **Permanent vs Temporary Impact** (using post-trade reversion price $P_{\text{post}}$, e.g. mid
   5–30 minutes after the last fill):
   $$\text{Permanent} = \frac{Q_{\text{fill}}}{Q} \cdot s \cdot (P_{\text{post}} - P_a), \qquad
     \text{Temporary} = \frac{Q_{\text{fill}}}{Q} \cdot s \cdot (\bar{P} - P_{\text{post}}).$$
   High temporary impact with quick reversion means the algo traded too aggressively relative to
   instantaneous liquidity; high permanent impact means either strong information/alpha in the
   order or footprint leakage.
2. **Spread vs Intraday Drift** (using causal mid $m_i$ at each child fill $i$):
   $$\text{SpreadCost} = \frac{1}{Q}\sum_i q_i s (p_i - m_i), \qquad
     \text{IntradayDrift} = \frac{1}{Q}\sum_i q_i s (m_i - P_a).$$
   This separates passive/aggressive microstructure execution from price drift while the parent
   order was working.

## 3. Decision price vs arrival price vs interval VWAP benchmarks

| Benchmark | What it measures | Blind spot / gaming risk |
|---|---|---|
| **Decision price ($P_d$)** | Full strategy implementation drag (signal -> PM -> desk -> fills -> misses) | Requires logging exact signal/decision timestamp |
| **Arrival price ($P_a$)** | Execution desk / algo quality after order release | Hides pre-release delay cost (`P_a - P_d`) |
| **Interval VWAP** | Execution relative to volume-weighted average market price during the window | **Easily gamed**: trading slowly or dominating volume moves VWAP toward your own fills, hiding both market impact and opportunity cost! |

**Rule**: Never judge an execution algo solely by VWAP slippage. Always report **Decision IS** (or
**Arrival IS** when decision time is unavailable) including **Opportunity Cost** on unfilled
orders.

## 4. Practical post-trade TCA workflow and diagnostics

When auditing live or paper fills:
1. **Weight properly**: report both **target-quantity-weighted** (economic P&L impact) and
   **equal-weighted** (typical order behavior) averages, plus standard errors across independent
   parent orders.
2. **Diagnose by component**:
   - Large `delay_cost` $\Rightarrow$ engineering, batching, or signal-to-order latency bottleneck
     (fixing the algo will not solve it).
   - Large `opportunity_cost` with low `fill_rate` $\Rightarrow$ limit prices too passive or POV
     cap too tight during directional alpha moves.
   - Large `temporary_impact` / `spread_cost` $\Rightarrow$ crossing too aggressively or clips too
     large for top-of-book depth; test child slicing (`schedule.py`) or conditional passive posting.
   - Large `explicit_fee_cost` $\Rightarrow$ venue routing / maker-taker tier review.
3. **Slice by regime**: split TCA by order size bucket (% of ADV or multiples of top-of-book depth),
   time of day (e.g., London open, 08:30 ET macro releases, 13:00 ET Treasury auctions, 15:00 ET
   CME settlement, equity open/close), and realized volatility tercile.

## 5. Confidentiality and cost-model disclosure

If TCA is fitted on proprietary desk fills, follow `quant-alpha-research/references/costs.md` §6:
keep size-by-size cost tables and capacity caps private so realized desk cost curves cannot be
reverse-engineered from published research reports.
