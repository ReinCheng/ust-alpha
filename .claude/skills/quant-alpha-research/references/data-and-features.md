# Data validation and feature construction

## Contents
1. Data validation checklist
2. Timestamps and labels
3. Causal feature construction
4. Normalisation and neutralisation
5. The causality test

## 1. Data validation checklist (run `qar.py validate` first; fix every "block")

| check | why it matters | tool |
|---|---|---|
| duplicate (date, asset) keys | double-counted returns | validate: duplicate_keys |
| timestamps backwards, mixed time zones | wrong ordering = look-ahead | unordered_time; store UTC, convert once |
| point-in-time: `available_at` ≤ decision time | revised or late data used early (e.g. fundamentals restated, macro revisions, index membership decided later) | point_in_time_violation |
| survivorship | universe of today's survivors inflates returns | survivorship_risk; universe churn table |
| stale values (long identical runs) | dead feed, filled-forward prices | stale_runs |
| extreme values (robust z) | bad ticks, unit errors (bps vs %) | extreme_values |
| non-positive prices, inf, NaN share | corrupt rows | nonpositive_price, infinite_values, missing_values |
| gaps in time | missing sessions or vendor outages | time_gaps |
| corporate actions / contract rolls | spurious jumps; never splice a roll gap into a return | check adjusted vs raw; roll calendar |
| holiday and half-day sessions | early closes shift "close" | exchange calendar |
| vendor quirks | e.g. tick-size changes, field definition changes | read the vendor's change notes |

Cross-check the same quantity from two sources or two independent implementations; disagreements
find data bugs that no single check catches.

## 2. Timestamps and labels

- Say what a bar's timestamp means (start or end). Most look-ahead bugs are a one-bar convention
  slip.
- Decision time t: the signal uses data with timestamp ≤ t (and `available_at` ≤ t).
- Label: the return from entry (t + latency, at a price you could trade) to exit (t + latency + h).
  Exit at the last bar that starts strictly before the deadline.
- Overlapping labels (h > rebalance step) need Newey-West lags ≥ h − 1, non-overlapping sampling,
  or purged cross-validation.
- Event studies: event times must be known in advance (a calendar published before the event).

## 3. Causal feature construction

Allowed: lags, trailing rolling windows, expanding windows, exponentially weighted averages,
cross-sectional operations within the same timestamp, as-of joins with a lag ≥ publication delay.
Not allowed: centred windows, `shift(-k)`, `bfill`, full-sample means/volatilities/quantiles,
z-scores with full-sample parameters, interpolation across the future, cut points chosen on the
whole sample, PCA or regressions fitted on the whole sample.

Feature families to consider (domain skills hold the specifics): momentum and reversal at several
horizons; carry and value; flow and order imbalance; volatility and liquidity; cross-asset lead
lag; calendar and event conditioners. Prefer few, mechanism-led features over a large mined set;
every feature you try is a trial.

## 4. Normalisation and neutralisation

- Cross-sectional rank or z-score per date (uses only that date's cross-section: causal).
- Winsorise at cross-sectional quantiles per date, or at trailing-window quantiles.
- Time-series z-score with a trailing window, shifted by one period so the current value is not in
  its own scale.
- Neutralise against known exposures (market beta, sector, size, duration) by a per-date
  regression; report both raw and neutralised results so a factor is not mistaken for alpha.
- Combine signals with weights fitted on development only (or equal weights).

## 5. The causality test

`qar.causality_check(feature_fn, df)` perturbs every row after a cut and checks that features at or
before the cut do not change. It catches centred windows, negative shifts, backfills and
full-sample statistics. Run it on every feature function before any backtest
(`qar.py causality data.csv --fn features.py:build`), and keep it as a unit test.
