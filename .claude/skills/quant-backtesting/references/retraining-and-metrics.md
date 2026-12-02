# Retraining and performance measurement

## Point-in-time fitting

`walk_forward.py` takes chronological `decision_ts`, `available_at`, `label_ready_at` and a numeric
label. `label_ready_at` is the earliest observable completion of the target, including publication
or processing delays. Leave unfinished labels empty. The CLI runs a historical-mean baseline.
The Python `walk_forward` function accepts an exact feature list and a `fit(X_train, y_train)`
callback that returns a predictor for one feature row at a time. Fit transformations such as
scaling, imputation, neutralization, feature selection and model parameters using the training
slice. Compute trailing features from their legitimate available history. Keep external data
access and model selection subject to the same cutoff.

Each fold holds its fitted model fixed. Training windows are expanding by default or rolling
with `--rolling`. `gap` is counted in rows immediately before the first test decision. The label
cutoff then excludes any candidate with an unknown or too-late `label_ready_at`, including equal
timestamps. The last block may be shorter and all test decisions are scored once. Capture fit
runtime through decision/fill latency if it changes the earliest executable trade. For panels,
apply the split to a shared decision clock and keep all assets for a clock event together. The
bundled harness expects one row per clock event. [scikit-learn chronological gap](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)

```bash
uv run --locked python "$QB/walk_forward.py" training.csv --label label_return \
  --train-size 252 --test-size 21 --gap 1 --rolling --out forecasts.csv
```

Keep the training window, purge counts, last observable label and prediction row timestamps in the
forecast artifact. Join forecasts into the decision table by `decision_ts` and translate forecast
values to targets with the declared sizing rule. Keep fold transitions distinct from actual
trading boundaries. Use [$quant-alpha-research](../../../../.claude/skills/quant-alpha-research/SKILL.md)
for research splits, embargo design, feature leakage tests, model selection and final validation.

## Descriptive performance

The fee- and FX-adjusted return is `NAV / previous_NAV - 1`. Include the initial NAV as the first
reference for return and drawdown. Drawdown is the fraction lost relative to the equity peak,
including that initial level. Turnover is absolute executed dirty or contract-price notional in
book currency. The prior-NAV turnover ratio sums each period's traded notional divided by its
starting NAV. Use a separate DV01 or contract measure when price notional does not describe risk.

Report the time span, net P&L, total return, max drawdown, gross/reference and net P&L attribution,
and fill statistics from the order log. Supply `periods_per_year` only after selecting a regular
series of in-scope trading periods, typically session-close NAV with intraday turnover summed
within each session. For irregular event returns, retain unannualized results or build a proper
clock-aligned NAV. On that clock the engine's CAGR uses geometric growth, annual volatility uses
sample standard deviation, and descriptive Sharpe is mean excess return over sample volatility
times the square root of the number of periods per year. State the periodic risk-free rate. Use
the research skill for dependence-aware Sharpe inference. [Lo on Sharpe time aggregation](https://alo.mit.edu/publications/page/18/)

The metrics helper expects positive NAV and a flow-free series. If the book has contributions or
withdrawals, construct cash-flow-adjusted returns before measuring performance. Report missed
orders, flat eligible periods and unfinished trades with their own denominator when using
per-trade metrics. For equal-interval output run `backtest.py metrics ledger.csv --initial-cash-base
100000 --periods-per-year 252` on an already aggregated ledger.
