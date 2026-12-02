---
name: quant-backtesting
description: >-
  Build, repair, or audit quantitative strategy backtests. Use this skill whenever a task asks
  for a backtest engine, execution simulation, fill or exit timing, position sizing from targets,
  trading costs, trade-level P&L reconciliation, NAV and turnover, or walk-forward retraining.
  Run the included vectorized and event-driven engines on known-answer cases. Supports next-bar,
  VWAP and limit fills and futures, bond, FX and equity accounting. Triggers include backtest,
  look-ahead, fill model, slippage, roll, DV01, accrued interest, rebalance, walk-forward, 回测,
  撮合, 成交, 前视偏差, 滑点, 换月, 久期, 应计利息, 调仓, 滚动训练, 盈亏归因.
metadata:
  version: "1.0"
---

# Quantitative backtesting

A backtest should explain every change in cash, inventory and NAV from timestamped orders, fills
and marks. Use the bundled engine for one instrument sleeve at a time. It requires Python 3.11+,
NumPy 2 and pandas 2.2+. Apply
[$quant-alpha-research](../../../.claude/skills/quant-alpha-research/SKILL.md) for feature causality,
statistical inference, multiple testing, validation splits and holdout decisions.

```bash
QB=.claude/skills/quant-backtesting/scripts  # set to this skill's scripts directory
uv run --locked python "$QB/backtest.py" --help
uv run --locked python "$QB/backtest.py" run bars.csv decisions.csv \
  --kind futures --multiplier 1000 --initial-cash-base 100000 \
  --latency 1s --fee-quote-per-unit 2 --engine vectorized --out study/
uv run --locked python "$QB/backtest.py" reconcile study/ledger.csv --initial-cash-base 100000
uv run --locked python "$QB/walk_forward.py" --help
```

For an in-memory run, add the skill's `scripts/` directory to the Python module search path and
use `backtest.simulate` with `backtest.Costs`. Pass its ledger to `accounting.reconcile_ledger`
and `accounting.performance_metrics`.

## Workflow

1. **Write the simulation contract.** Use [the backtest specification](assets/backtest-spec.md).
   Name each instrument and price convention, session and roll calendar, order rule, inventory
   units, sizing point, exit policy, book currency and funding assumptions. Specify costs and
   which input would justify each fill. Record an independent toy answer before reading results.
2. **Prove the clock.** Store UTC bar start and end, the latest input availability and the actual
   decision time. Check `available_at <= decision_ts`, then add order latency. A completed bar
   supplies its close at `bar_end` or later. Use the first eligible open at or after order release.
   For a hard deadline, the opening timestamp must be strictly earlier, and a VWAP or limit
   simulation needs the entire bar to end by the deadline. Submit exits so they can execute within
   the stated window. Test exact deadline equality and perturb all data after the cutoff to confirm
   earlier decisions and fills are identical. [Timing and schemas](references/timing-and-schema.md)
3. **Build a next-open baseline.** Express rebalance instructions as signed absolute unit targets.
   Size from contemporaneously available prices, FX and NAV. A missing decision holds the actual
   position. `target_units=0` requests an exit. Choose the vectorized path for full next-open fills
   and compare its ledger with `--engine event` under the same assumptions. Use the event path
   when a pending order can miss or when it takes the whole bar to establish the fill.
   [Execution and costs](references/execution-and-costs.md)
4. **Book the actual instruments.** Use dated-contract price differences and multipliers for
   futures cash variation. Close the old contract and open the new one with two executable fills.
   Use dirty bond prices and explicit coupon or carry cash flows, actual equity fills and declared
   treatment of corporate actions, and quote currency cash and current FX for translation. Keep
   signed position DV01 alongside actual money P&L. [Accounting](references/accounting.md)
5. **Replay each retrain in order.** Use `walk_forward.py` for a rolling or expanding train window.
   Compute `label_ready_at` from the last observation and publication delay needed by the label.
   Fit preprocessing and the model within each train slice using labels strictly available before
   the first test decision. Predict once per test row, then convert predictions to targets under the
   declared sizing and fill clock. [Retraining and metrics](references/retraining-and-metrics.md)
6. **Reconcile before comparing performance.** Check quantity, quote cash, inventory and NAV
   identities on the hand ledger and the full sample. Include a flat case, a buy and sell, a miss,
   a boundary and an adverse cost. Confirm that a reversal trades the full change in position and
   that execution costs and fees enter once. Open positions at the final mark require an explicit
   mark-only policy. Segment boundaries always require an executable flattening fill.
   [Reconciliation worksheet](assets/toy-reconciliation.md)
7. **Report under the tested assumptions.** Preserve `orders.csv`, `ledger.csv`, `summary.json`,
   the spec and any forecast log. Report end NAV, market and carry P&L, execution and fees, FX
   translation, total return, drawdown, traded turnover and eligible-order fill rates. State the
   denominator for any fill or trade statistic. Supply a sampling frequency before annualizing.
   Rerun realistic and stressed cost/fill assumptions and disclose the missing evidence for fills.

## Pick the simulation depth

| Situation | Approach |
| --- | --- |
| Targets known in advance of the eligible open, deterministic full fills | Vectorized baseline and event cross-check |
| Bar VWAP, participation caps, missed limits, explicit time-in-force | Event loop, with one eligible bar per order |
| Shared capital, legging, working-order queues, partial fills, tick sequencing, changing contract scale | Extend with the needed event and cash state, then repeat the toy reconciliation |

Default fill convention for the event loop: an order larger than its bar's participation cap is
rejected in full (`insufficient_volume`), not partly filled, unless the brief says partial fills are
allowed; state the convention in the audit, because a partial-fill convention changes the ledger.

Use [the source notes](references/literature-and-tools.md) to choose a larger engine or substantiate
execution and accounting assumptions. The tests and eval inputs are synthetic. Run
`uv run --locked pytest .claude/skills/quant-backtesting/tests -q` in this workspace.
