# Markouts, Adverse Selection, and Venue Microstructure

## Contents
1. Exact TCA and markout identities
2. Reading a markout curve
3. Passive vs aggressive execution mechanics
4. Market-specific rules: CME Treasury futures, cash bonds, and equities
5. Statistical inference on markouts

## 1. Exact TCA and markout identities

Let $s \in \{+1, -1\}$ be trade side (`+1` = buy, `-1` = sell), $P_{\text{fill}}$ the execution
price, $M(t)$ the strictly causal prevailing mid-price at fill time $t$ (latest quote with
$t_{\text{quote}} \le t$), and $M(t + h)$ the causal mid-price at horizon $h > 0$ within the same
session and contract.

Define all cost quantities so **positive = worse execution**, and all markout quantities so
**positive = favorable to the filled position**:

| Quantity | Formula (price units) | Interpretation |
|---|---|---|
| Quoted half-spread | $\frac{1}{2}(A(t) - B(t))$ | Half of prevailing BBO spread |
| Effective cost | $c_{\text{eff}} = s \cdot (P_{\text{fill}} - M(t))$ | Cost vs mid at fill (`+0.5` spread aggressive, `-0.5` passive) |
| Spread capture | $-c_{\text{eff}} = s \cdot (M(t) - P_{\text{fill}})$ | Immediate spread earned vs mid |
| Mid markout | $\mu(h) = s \cdot (M(t+h) - M(t))$ | Signed post-fill mid-price move |
| Adverse selection | $\text{AS}(h) = -\mu(h) = -s \cdot (M(t+h) - M(t))$ | Adverse post-fill move (positive = toxic for passive fills) |
| Fill markout | $\text{MO}(h) = s \cdot (M(t+h) - P_{\text{fill}})$ | Post-fill P&L relative to fill price |
| Realized cost | $c_{\text{real}}(h) = -\text{MO}(h) = s \cdot (P_{\text{fill}} - M(t+h))$ | Net cost after price settles at $t+h$ |

Two algebraic identities hold on every fill and every horizon $h$:

$$c_{\text{eff}} = c_{\text{real}}(h) + \mu(h), \qquad \text{MO}(h) = \text{SpreadCapture} + \mu(h) = -c_{\text{real}}(h).$$

Subtract explicit fees $f$ (positive = fee paid; negative = maker rebate) to obtain net fill
markout $\text{MO}_{\text{net}}(h) = \text{MO}(h) - f$ and total effective cost $c_{\text{eff}} + f$.

## 2. Reading a markout curve

Always inspect the full horizon profile (e.g., `100ms, 1s, 5s, 30s, 60s, 300s`) split by
`liquidity_flag`:

- **Benign passive fill**: spread capture `+0.5` tick at $t=0$, mid markout near `0` across
  horizons $\Rightarrow$ fill markout stays near `+0.5` tick. Passive posting genuinely saves
  spread.
- **Toxically selected passive fill (sniped / picked off)**: spread capture `+0.5` tick at $t=0$,
  but mid markout drops sharply to `-1.0` to `-2.0` ticks within `100ms–5s` $\Rightarrow$ net fill
  markout is deeply negative (`-0.5` to `-1.5` ticks). Looking only at `effective_cost = -0.5`
  would falsely declare passive execution cheap!
- **Informed aggressive fill**: effective cost `+0.5` tick at $t=0$, followed by positive
  $\mu(h) > 0$ (permanent price impact / alpha realization). If $\mu(h)$ exceeds half-spread + fee,
  crossing is net profitable.
- **Temporary over-impact (aggressive)**: $\mu(h)$ jumps immediately at `100ms–1s` and then reverts
  at `30s–300s`. Reversion indicates temporary liquidity consumption (you crossed too large a clip
  at once and should slice via `schedule.py`).

## 3. Passive vs aggressive execution mechanics

Passive posting only beats aggressive crossing when:

$$p_{\text{fill}} \cdot \bigl(\text{SpreadCapture} - \text{AS}(h) - f_{\text{maker}}\bigr) + (1 - p_{\text{fill}}) \cdot \text{MissOutcome} > -\text{AggrCost} - f_{\text{taker}}.$$

Key mechanisms that erode passive advantage (Glosten & Milgrom 1985; Cont & Kukanov 2017):
1. **Conditional toxicity**: you are filled disproportionately when informed flow sweeps your
   level, and missed when the price moves favorably (the winner's curse).
2. **Alpha decay during wait**: for fast-decaying intraday signals (half-life in seconds to
   minutes), waiting in the queue burns more alpha than the half-spread saved.
3. **Fallback crossing penalty**: a `passive-then-cross` order that misses and crosses at `t + TTL`
   often pays a *worse* price than crossing immediately at `t` because the market ran away while
   waiting.

## 4. Market-specific rules

### CME Treasury futures (primary focus: TU/ZT, FV/ZF, TY/ZN, TN, US/ZB, WN/UB)
- **Units**: measure in **ticks** (`--unit ticks`) or **yield bp** (`--unit bp_yield` via daily
  CTD DV01 / conversion factor; see `ust-alpha-research/references/instruments.md`).
- **Large-tick microstructure**: outright Treasury futures are large-tick markets (most of the
  time BBO spread is 1 tick, with hundreds of contracts resting at touch). Queue position is
  valuable (Moallemi & Yuan 2017) and strict **FIFO** applies on outrights.
- **Spreads vs outrights**: CME Globex outrights match via strict FIFO, whereas calendar and
  inter-commodity spreads use **pro-rata / threshold pro-rata (K-algorithm)** variants. Always
  match the simulator engine (`--matching fifo` vs `--matching prorata`) to the instrument.
- **Session & roll boundaries**: CME Globex breaks daily (17:00–18:00 ET). Never measure markouts
  across the daily break or across front-to-back contract rolls.

### Cash US Treasuries (OTR / off-the-run)
- **Venues**: on-the-run (OTR) cash trades on central limit order books (e.g., BrokerTec, Fenics)
  with strict tick increments and fast cross-market arbitrage against CME futures; off-the-run
  bonds and blocks trade predominantly via RFQ / voice dealers where spread depends heavily on size
  and dealer inventory.
- **Units**: always normalize to **bp of yield** (`bp_yield`) or price `32nds`/`ticks` so 2y and
  30y bonds are comparable.

### Equities
- **Fragmentation & maker-taker fees**: US equities trade across multiple lit exchanges and dark
  pools with asymmetric maker rebates and taker fees. Always include explicit venue fees/rebates
  in `net_fill_markout` and use the consolidated NBBO as the causal benchmark quote.
- **Small-tick vs large-tick names**: high-priced small-tick stocks have thin queues and wide
  multi-tick spreads (higher impact per share); low-priced large-tick stocks behave closer to
  futures queues.

## 5. Statistical inference on markouts

Fills from the same parent order or within the same volatility burst are serially correlated.
Never use naive i.i.d. standard errors (`std / sqrt(n)`) to judge whether adverse selection or
markout improvement is real. `scripts/markout_tca.py` computes **Newey-West HAC standard errors**
on the ordered fill markout series; for parent-order studies, also verify significance at the
parent-order level (one observation per independent parent order).
