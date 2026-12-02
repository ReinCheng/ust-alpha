# Literature and Open-Source Tools for Execution Research

Bibliographic citations verified during authoring. For signal-validation and general cost
literature (Almgren et al. 2005; Tóth et al. 2011; Frazzini, Israel & Moskowitz 2018; Cont,
Kukanov & Stoikov 2014), see `.claude/skills/quant-alpha-research/references/literature-and-tools.md`.

## Contents
1. Implementation shortfall and TCA
2. Optimal execution and scheduling
3. Market microstructure, adverse selection, and queue position
4. Comprehensive textbooks
5. Mature open-source projects and data sources

## 1. Implementation shortfall and TCA
- Perold, André F. (1988). "The Implementation Shortfall: Paper versus Reality." *Journal of
  Portfolio Management*, 14(3), 4–9. Defines paper-vs-real implementation shortfall and unifies
  explicit cost, impact, and opportunity cost.
- Kissell, Robert & Morton Glantz (2003). *Optimal Trading Strategies: Quantitative Approaches for
  Managing Market Impact and Trading Risk*. AMACOM. Pre-trade impact modeling, timing risk, and
  unbundled transaction cost management.
- Kissell, Robert (2006). "The Expanded Implementation Shortfall." *The Journal of Trading*, 1(3),
  6–16. Expanded IS decomposition separating delay, trading/impact, timing, and opportunity cost.

## 2. Optimal execution and scheduling
- Almgren, Robert & Neil Chriss (2000/2001). "Optimal Execution of Portfolio Transactions."
  *Journal of Risk*, 3(2), 5–39. Foundational mean-variance optimal liquidation model, permanent
  and temporary impact, and the execution efficient frontier implemented in `scripts/schedule.py`.
- Obizhaeva, Anna A. & Jiang Wang (2013). "Optimal trading strategy and supply/demand dynamics."
  *Journal of Financial Markets*, 16(1), 1–32. DOI: `10.1016/j.finmar.2012.09.001`. Introduces
  intertemporal LOB resilience and shows optimal schedules combine discrete blocks with continuous
  trading.

## 3. Market microstructure, adverse selection, and queue position
- Glosten, Lawrence R. & Paul R. Milgrom (1985). "Bid, Ask and Transaction Prices in a Specialist
  Market with Heterogeneously Informed Traders." *Journal of Financial Economics*. Sequential-trade
  model establishing adverse selection as the fundamental driver of the bid-ask spread.
- Kyle, Albert S. (1985). "Continuous Auctions and Insider Trading." *Econometrica*. Introduces
  Kyle's lambda (price impact of order flow) and strategic order slicing by informed traders.
- Cont, Rama & Adrien de Larrard (2013). "Price dynamics in a Markovian limit order market."
  *SIAM Journal on Financial Mathematics*, 4(1), 1–25. Analytical Markovian queueing model of
  top-of-book dynamics and next-tick move probabilities.
- Cont, Rama & Arseniy Kukanov (2017). "Optimal order placement in limit order markets."
  *Quantitative Finance*, 17(1), 21–39. DOI: `10.1080/14697688.2016.1189832` (`arXiv:1210.1625`).
  Convex optimization of limit vs market order split and multi-venue routing under queue dynamics
  and maker-taker fees.
- Moallemi, Ciamac C. & Kai Yuan (2017). "A Model for Queue Position Valuation in a Limit Order
  Book" (also circulated as "The Value of Queue Position in a Limit Order Book"). Columbia Business
  School working paper. Decomposes FIFO queue value into static spread-vs-adverse-selection and
  dynamic queue-advancement option value; shows queue value rivals the spread in large-tick assets.
- Stoikov, Sasha (2018). "The micro-price: a high-frequency estimator of future prices."
  *Quantitative Finance*, 18(12), 1959–1966. Markov-chain fair value estimator conditioned on
  top-of-book bid/ask queue imbalance.

## 4. Comprehensive textbooks
- Cartea, Álvaro, Sebastian Jaimungal & José Penalva (2015). *Algorithmic and High-Frequency
  Trading*. Cambridge University Press. ISBN-13: `978-1107091146`. Stochastic control for optimal
  execution, VWAP/TWAP, market making, and adverse selection.
- Guéant, Olivier (2016). *The Financial Mathematics of Market Liquidity: From Optimal Execution to
  Market Making*. CRC Press (Chapman & Hall/CRC Financial Mathematics Series). Optimal liquidation
  under general impact functions and HJB market-making models.
- Bouchaud, Jean-Philippe, Julius Bonart, Jonathan Donier & Martin Gould (2018). *Trades, Quotes
  and Prices: Financial Markets Under the Microscope*. Cambridge University Press. Empirical LOB
  microstructure, price formation, and the square-root law of market impact.
- Lehalle, Charles-Albert & Sophie Laruelle. *Market Microstructure in Practice*. World Scientific
  Publishing. Practical execution engineering, fragmentation, smart order routing, and liquidity
  metrics.

## 5. Mature open-source projects and data sources

| Project | Best used for | Notes |
|---|---|---|
| `nkaz001/hftbacktest` | Full L2/L3 tick-level HFT & market-making simulation (Python/Numba & Rust) | Implements feed/order latency and linear/log/power queue-position probability models; use when graduating from L1 studies to full L3 replay |
| `cuemacro/tcapy` | Institutional post-trade TCA reporting & web dashboards (Python) | Covers slippage, implementation shortfall, market impact, and TWAP/VWAP benchmarks (originally FX-focused, extensible to other assets) |
| `jpmorganchase/abides-jpmc-public` | Agent-based discrete-event market simulation (ABIDES) | Simulates an exchange LOB with autonomous agents and latency; useful for testing execution algos under endogenous market impact |
| `nautechsystems/nautilus_trader` | High-performance event-driven backtesting & trading engine (Python/Rust) | Full order lifecycle management and venue simulation for production-grade strategy testing |
| `lobsterdata.com` | Research-grade NASDAQ L3 limit order book event & snapshot data | Standard academic benchmark dataset for equity LOB and queue-position research |

The scripts in this skill (`markout_tca.py`, `queue_sim.py`, `shortfall.py`, `schedule.py`) keep
dependencies minimal (`numpy`, `pandas`, `scipy`) so any execution audit runs deterministically
offline. Graduate to `hftbacktest` or `nautilus_trader` when full L3 message-by-message replay is
needed, while retaining this skill's fail-closed audit, adverse-selection, and alpha-survival
gates.
