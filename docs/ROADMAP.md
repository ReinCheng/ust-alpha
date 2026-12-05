# Roadmap

End goal: validated signals for a US Treasury desk, filed by holding-period book (A intraday 5-60m
through E weeks+), combined into duration, curve, fly, basis, cash-RV and STIR books. The owner's
target is an annual Sharpe of 2-3 earning about USD 3k a day on USD 3k DV01. Any live trading is the
owner's decision and action.

## Where things stand (2026-12-04)

- One rule validated (FOMC-1 H1, thinly), two on watch (EOM-1, OFI-1b), the rest rejected (AUC-1
  corrected from watch to rejected by the 2026-12-05 results audit):
  [Findings](https://reincheng.github.io/ust-alpha/findings/).
- In study: STIR-1, ATT-1, REB-1, VOL-1, CARRY-1, XMOM-1 and COMBO-1
  ([in_study.toml](../research/signals/in_study.toml)).
- Breadth, not a better single signal, is the route to the target; combinations are judged only on
  a trade-level replay and a forward window ([process](../research/signals/PROCESS.md), section 9).

## Phases

1. **Now: breadth.** Finish the open studies; then TSM-1 (L1), HLW-1 (L2), ANN-1 (L1) as carded in
   the [queue](../research/signals/QUEUE.md).
2. **COMBO-1.** Trade-level replay at 3k done (2026-12-04, validation USD 447 a session, Sharpe
   1.06). Next: the same replay at larger book limits (money against risk), then freeze the
   combination and start a forward window.
3. **Forward and paper trading.** At least four weeks per frozen rule or book, with drift monitoring
   and per-signal attribution.

## Owner decisions

- 2026-12-04: research may use more than USD 3k DV01 of risk (PROCESS.md section 3, risk budget).
  Verdicts stay at 3k per order; sizing above it is a portfolio-use question. Breadth is still the
  route to the Sharpe; size is the route to the dollars.

## Where to find things

Process (single source): [PROCESS.md](../research/signals/PROCESS.md) ·
queue: [QUEUE.md](../research/signals/QUEUE.md) · statuses:
[registry.toml](../research/signals/registry.toml) · trials: [trials.csv](../research/trials.csv) ·
data: [DATA_LAYOUT.md](DATA_LAYOUT.md), [SCRIPTS.md](SCRIPTS.md).

History: the original November roadmap ([archive/ROADMAP_2026-11.md](archive/ROADMAP_2026-11.md)),
data strategy ([archive/DATA_STRATEGY.md](archive/DATA_STRATEGY.md)) and the December cleanup
record ([archive/CLEANUP_2026-12.md](archive/CLEANUP_2026-12.md)).
