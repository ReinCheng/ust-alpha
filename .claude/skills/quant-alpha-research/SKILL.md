---
name: quant-alpha-research
description: >-
  Reusable, fail-closed workflow for researching a quantitative trading signal or factor in any
  market (equities, futures, rates, FX, crypto; intraday to monthly): pre-registration, data
  validation, causal feature construction, statistical tests (IC, Newey-West, PSR, deflated Sharpe,
  multiple testing, PBO), out-of-sample design (dev/validation/holdout, walk-forward, purged k-fold),
  transaction costs and capacity, robustness tests, and a generated report with a verdict. Ships
  tested Python scripts for every deterministic calculation. Use it whenever someone asks whether a
  signal, factor, anomaly, alpha, strategy or backtest result is real, wants to evaluate or validate
  one, compares many parameter settings, sees a suspiciously high Sharpe, or needs a research report
  on a signal, even if they do not say "skill". Triggers: alpha, signal, factor, anomaly, backtest,
  IC, Sharpe, overfitting, out-of-sample, look-ahead, data snooping, 因子, 信号, 阿尔法, 回测,
  样本外, 过拟合, 交易成本, 稳健性, 量化研究.
license: Apache-2.0
compatibility: Python 3.11+ with numpy, pandas, scipy (pytest for the tests).
metadata:
  version: "1.0"
---

# Quant alpha research

A signal is false until it survives every gate below. The workflow is ordered so that cheap checks
that kill bad ideas (data, look-ahead, costs) come before expensive ones, and so that the data that
decides (validation, holdout) is never used to design.

The deterministic work is done by `scripts/qar.py` (validate, causality, stats, sharpe, mtest, pbo,
pipeline) and `scripts/simulate.py` (data with known answers). Use them instead of re-deriving
formulas: they are tested (`tests/test_qar.py`) and give the same numbers every time.

```bash
Q=<this skill's directory>/scripts
python $Q/qar.py --help                 # every subcommand
python $Q/qar.py pipeline data.csv --mode panel --dev-end 2018-12-31 --val-end 2021-12-31 \
       --horizon 1 --cost-bps 5 --n-trials 12 --out study/   # -> study/report.md, results.json
```

Input table: one row per (date, asset) for a cross-sectional signal (`--mode panel`) or per date
for a time-series signal (`--mode ts`), with columns `date`, `asset` (panel), `signal` (known at
`date`), `fwd_ret` (decimal return that starts after the decision and lasts `horizon` periods),
optionally `available_at`, `price`. Build this table first; it forces the timing to be explicit.

## Match the depth to the question
A quick question ("is this Sharpe real?", "check this data", "why is this backtest so good?")
needs the one or two checks that decide it: run `validate`, `causality`, `sharpe`/`mtest`/`pbo` or
the pipeline, then answer. A full study (a new signal for production) needs every stage below.
Do not run every test by reflex: each extra diagnostic costs time and is one more thing to
explain. Always state what you did not check.

## Workflow

### 1. Frame and pre-register (before any result)
Fill in `assets/preregistration.md`: hypothesis, mechanism, exact definitions, timing, universe,
windows, cost model with a stress cost, statistics, the full list of variants you will try (their
count is N), expectations and kill criteria. Estimate power (t ≈ mean/sd × sqrt(n)); if the
expected effect cannot reach t ≈ 2 in development, say the study can only reject. A written plan is
what makes a later "it worked" believable. Details: `references/validation.md`.

### 2. Validate the data
`python $Q/qar.py validate data.csv` and fix every `block` issue (duplicates, point-in-time
violations, non-positive prices, unparseable dates) before computing any statistic; read the
`warn` items (stale runs, extreme values, survivorship). Checklist and timestamp conventions:
`references/data-and-features.md`.

### 3. Build features causally and prove it
Only trailing, expanding or same-timestamp operations; no centred windows, negative shifts,
backfills or full-sample statistics. Run `qar.py causality data.csv --fn features.py:build` (or
`qar.causality_check` in a test) on every feature function. A feature that fails is a bug, not a
signal.

### 4. Measure on development only
`qar.py stats` or the pipeline's development window: IC mean, ICIR and Newey-West t (panel) or the
predictive-regression β and t (series); quantile returns and monotonicity; gross and net Sharpe;
turnover; breakeven cost. Use Newey-West lags ≥ horizon − 1 or non-overlapping sampling. Compare
against `references/statistics.md` §7: an IC above 0.1 or a Sharpe above 3 means look for a bug.

### 5. Out-of-sample
Confirm on validation with the rule frozen. For fitted models use walk-forward or purged k-fold
with embargo (`qar.walk_forward`, `qar.purged_kfold`); never random k-fold on time series. The
holdout runs once (`--holdout-run` keeps a ledger and refuses a second run).

### 6. Costs and capacity
Net of a realistic cost and of the stress cost; breakeven ≥ 2× the assumed cost; capacity from a
square-root impact model at the time of day the trade happens. Passive fills are adversely
selected; event times are costlier. `references/costs.md`.

### 7. Robustness and multiple testing
Permutation/placebo test, block-bootstrap CI, subperiods, concentration, parameter neighbourhood,
timing shifts, universe drops; DSR with the honest trial count, Holm/BY haircut, PBO on the full
grid of configurations (`qar.py pbo grid.csv`). `references/robustness.md`.

### 8. Decide and report
The pipeline writes `report.md` with a gate table and a verdict: FIX_DATA, SUSPICIOUS (an IC above
0.1 or a net Sharpe above 3 while the features are not shown causal: hunt for look-ahead before
anything else), REJECT, WATCH, PROMISING (eligible for one holdout run) or VALIDATED. Pass
`--features-causal yes` only after `qar.py causality` passed on the real feature code; the
statistical gates alone cannot see look-ahead (a leaky feature passes all of them). Gates (change them only in the
pre-registration): development net t ≥ 2.0, validation net > 0, DSR ≥ 0.95, permutation p ≤ 0.05,
breakeven ≥ 2× cost, ≥ 60% of years positive, PBO < 0.5, holdout net > 0 with t ≥ 1.5. Add to the
generated report: what was done and every deviation, the plain-language explanation, what would
change the verdict, and the next experiment. Record every trial (failures too) in a trials log.

## Improvement rounds
After the registered rule is tested, one disciplined improvement round: at most about 20 variants,
declared in code and committed before scoring, a pre-declared pick rule, a stricter gate
(development t ≥ 2.5 and validation > 0) to earn the holdout, neighbours of the pick reported, and
every variant counted in N. See `references/validation.md` §5.

## Before trusting any pipeline, test it on known answers
`python $Q/simulate.py panel --ic 0.03 --decay-after 2019-12-31 --out sim.csv` (a real signal that
dies), `simulate.py grid --out grid.csv` (200 noise strategies), `simulate.py dirty --out dirty.csv`
(injected data problems). Your pipeline must find the signal, reject its decay out of sample, call
the noise grid overfit, and flag every injected problem.

## Report to people
Short: the verdict, one table (development, validation, holdout: mean, t, net Sharpe, breakeven),
the two or three reasons, and the next step. Depth goes in the files. Report failures with the same
care as wins; a documented dead end saves the next researcher a month.

## References (load when needed)
- `references/statistics.md`: IC, Newey-West, PSR/DSR/MinTRL, multiple testing, PBO, resampling, rules of thumb.
- `references/validation.md`: pre-registration, windows, OOS designs, trial counting, improvement rounds, verdicts.
- `references/data-and-features.md`: data checklist, timestamps and labels, causal features, the causality test.
- `references/costs.md`: cost models, breakeven, capacity, execution traps, private cost models.
- `references/robustness.md`: robustness test table and replication.
- `references/pitfalls.md`: 20 failures with symptoms and fixes.
- `references/literature-and-tools.md`: key papers and open-source projects (alphalens, Qlib, vectorbt, arch, ...).
