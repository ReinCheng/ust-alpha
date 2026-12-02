# Queue-Position and Fill-Probability Models

## Contents
1. Why mid-price and touch-fill backtests fail
2. FIFO queue dynamics and cancellation bounds
3. Pro-rata allocation mechanics
4. Order-entry latency and race conditions
5. Micro-price, order-book imbalance, and adverse selection gap

## 1. Why mid-price and touch-fill backtests fail

Two classic backtest bugs dramatically overstate passive profitability:
1. **Mid-price fills**: assuming a limit order fills at `(bid + ask)/2` assumes zero spread, zero
   adverse selection, and 100% fill probability—impossible in a lit LOB.
2. **Naive touch fills ("filled whenever trade price <= limit")**: ignores the queue of resting
   orders ahead of you. In a large-tick futures contract (e.g., TY/ZN or FV/ZF with 300+ contracts
   at best bid), a 20-contract trade at the bid does *not* fill a new order at the back of the
   queue. Your order only fills after all `q_ahead` contracts are executed or canceled, OR if price
   trades strictly through your limit.

## 2. FIFO queue dynamics and cancellation bounds

In a strict price-time priority (FIFO) book, a resting buy limit order placed at the prevailing
best bid $B$ joins the back of the queue with initial queue ahead $q_{\text{ahead}}(0) = D_{\text{bid}}(t_{\text{entry}})$.
If the order is price-improving ($P_{\text{limit}} > B$ and $< A$), it creates a new level with
$q_{\text{ahead}}(0) = 0$.

When trades occur at $P_{\text{limit}}$ with volume $V$:
- If $V \le q_{\text{ahead}}$: $q_{\text{ahead}} \leftarrow q_{\text{ahead}} - V$ (no fill yet).
- If $V > q_{\text{ahead}}$: overflow $V - q_{\text{ahead}}$ fills our order up to remaining size,
  and $q_{\text{ahead}} \leftarrow 0$.
- If any trade or ask quote prints **strictly through** $P_{\text{limit}}$ (e.g., trade at
  $< P_{\text{limit}}$ for a buy), FIFO guarantees our level was cleared, so our remaining quantity
  is filled at $P_{\text{limit}}$.

### Handling L1 depth cancellations (when L3 order-by-order data is unavailable)
With L1/L2 snapshots, when resting depth at $P_{\text{limit}}$ drops by $\Delta D > 0$ *without* a
matching trade, we cannot observe whether the canceled orders were ahead of us or behind us.
Following standard LOB simulation practice (Moallemi & Yuan 2017; `hftbacktest` probabilistic queue
models), `scripts/queue_sim.py` brackets fill probability with three explicit models:

| Model | Rule when depth drops from $D_{\text{prev}}$ to $D_{\text{new}}$ | Bias |
|---|---|---|
| `conservative` | $q_{\text{ahead}} \leftarrow \min(q_{\text{ahead}}, D_{\text{new}})$ (cancels assumed behind us first) | Lower bound on fill rate |
| `proportional` | $q_{\text{ahead}} \leftarrow \max\bigl(0,\, q_{\text{ahead}} - \Delta D \cdot \frac{q_{\text{ahead}}}{D_{\text{prev}}}\bigr)$ | Unbiased under uniform cancel hazard |
| `optimistic` | $q_{\text{ahead}} \leftarrow \max(0,\, q_{\text{ahead}} - \Delta D)$ (cancels assumed ahead of us) | Upper bound on fill rate |

**Rule**: Always report `conservative` and `proportional` results side by side. A passive strategy
that only works under `optimistic` cancellation assumptions is not credible.

## 3. Pro-rata allocation mechanics

In pro-rata or threshold pro-rata books (such as CME Treasury calendar and inter-commodity
spreads), resting orders at the touch receive a proportional share of every incoming market order
without waiting for earlier orders to clear completely:

$$\text{Fill}_i \approx V \cdot \frac{q_i}{D_{\text{others}} + q_i}.$$

Implications for execution research:
- Pro-rata gives partial fills immediately even from the back of the queue, reducing pure speed
  advantage relative to FIFO.
- However, displaying large size attracts partial fills on toxic institutional sweeps as well as
  benign flow, and exchange-specific rules (top-order priority, minimum allocation, FIFO residual
  rounding) affect small orders. Check the exchange rulebook for the exact spread contract.

## 4. Order-entry latency and race conditions

An order triggered by market data timestamped at $t_{\text{decision}}$ can never reach the matching
engine before:

$$t_{\text{entry}} = t_{\text{decision}} + \delta_{\text{feed}} + \delta_{\text{compute}} + \delta_{\text{order}}.$$

In `scripts/queue_sim.py`, `--latency-ms` shifts order arrival strictly to `entry_ts = decision_ts + latency_ms`:
- If the book moved favorably during latency (e.g., ask dropped to our buy limit), our order
  becomes **marketable at entry** and executes aggressively—never credited with passive spread
  capture.
- If the book moved away during latency, our limit rests *behind* the touch and waits for a
  reversal (which is frequently adversely selected).
- Always run a latency sensitivity sweep (e.g., `1ms, 5ms, 25ms, 100ms`) for high-frequency
  passive rules; if performance collapses at `+25ms`, it is latency alpha rather than durable edge.

## 5. Micro-price, order-book imbalance, and adverse selection gap

As shown by Cont & de Larrard (2013) and Stoikov (2018), the top-of-book queue imbalance
$I = \frac{D_{\text{bid}} - D_{\text{ask}}}{D_{\text{bid}} + D_{\text{ask}}}$ strongly predicts the
direction of the next tick change:
- Posting passively on the **thin side** (low $D_{\text{bid}}$ relative to $D_{\text{ask}}$) gives
  short `q_ahead` and high fill probability, *precisely because the bid is about to break*.
- Posting passively on the **thick side** gives long `q_ahead` and low fill probability, because
  the price is likely to tick up away from you.

This creates the **adverse selection gap** reported by `queue_sim.py`:

$$\text{SelectionGap} = \mathbb{E}\bigl[\mu_{\text{decision}}(h) \mid \text{Unfilled}\bigr] - \mathbb{E}\bigl[\mu_{\text{decision}}(h) \mid \text{Filled}\bigr].$$

A large positive `adverse_selection_gap` proves that passive fills are systematically selected from
losing trades while winning trades escape unfilled. Unless spread capture minus adverse selection
more than compensates for the missed winners (or fallback crossing cost), cross aggressively or
condition passive posting on favorable queue imbalance / low short-horizon toxicity.
