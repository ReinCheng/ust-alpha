# Out-of-sample validation and research discipline

## Contents
1. Pre-registration
2. Windows and the holdout
3. Choosing an out-of-sample design
4. Counting trials
5. Improvement rounds without fooling yourself
6. Promotion ladder

## 1. Pre-registration (before any result is seen)

Write `assets/preregistration.md` filled in: hypothesis and mechanism (who is forced to trade, what
information is slow), exact signal and label definitions, entry and exit timing with latency,
universe and its point-in-time construction, data snapshot, windows, cost model (decision cost and
a harsher stress cost), the statistics to report, the secondary family (every variant that will be
tried, counted), expectations written down, a power estimate, and kill criteria. Later changes go
under a dated "Amendments" heading with the reason. Arnott, Harvey and Markowitz (2019) list the
same ingredients as a backtesting protocol.

Power estimate: with daily mean μ and daily s.d. σ over n days, t ≈ μ/σ × sqrt(n). If the expected
effect cannot reach t ≈ 2 in the development window, say so before starting; the study can only
reject, not confirm.

## 2. Windows and the holdout

Three chronological windows: **development** (all design work), **validation** (confirm the
pre-registered rule and the round-2 pick), **holdout** (run once). Rules:

- The holdout is physically removed from the data the researchers use (a separate extract), not
  merely "not looked at".
- Run it exactly once, by one person, with the plan and script committed first. `qar pipeline
  --holdout-run` writes a ledger and refuses a second run. A second look makes it a validation set;
  declare a new holdout (e.g. future data) instead.
- Trailing windows (z-scores, volatility, betas) restart after any removed gap; they must not
  reach across the holdout.
- Cut points, thresholds and normalisation constants are fixed on development and reused
  unchanged.
- Forward (paper) testing on data that did not exist when the rule was frozen is the best holdout.

## 3. Choosing an out-of-sample design

| situation | design |
|---|---|
| one pre-registered rule, long history | development / validation / holdout split |
| a model with fitted parameters | walk-forward (expanding or rolling), refit at each step, embargo between train and test |
| labels spanning several periods (overlapping horizons) | purged k-fold with embargo (López de Prado 2018): drop training observations whose label window overlaps the test fold, and an embargo after it |
| a grid of configurations | CSCV for PBO on the whole grid, plus DSR for the pick |
| very few events (monthly, FOMC) | leave-one-year-out, event-level bootstrap; accept that power is low |

Never shuffle time series into random k-fold: serial correlation and overlapping labels leak the
test set into training.

## 4. Counting trials

A trial is any configuration whose result you looked at: parameters, filters, universes, horizons,
cost assumptions, earlier hypotheses on the same data, and colleagues' attempts. Keep a trials log
(one row per trial, failures included) and use its count for DSR and multiple-testing haircuts.
When several researchers work on the same idea, the count is shared.

## 5. Improvement rounds without fooling yourself

After the pre-registered rule is tested, an improvement round is allowed if it is disciplined:

1. Declare at most a small set of variants (we use ≤ 20) in code and commit it **before** scoring.
2. Choose the pick by a pre-declared rule (e.g. highest development t).
3. Gate to earn the holdout: development net t ≥ 2.5 (stricter than the original 2.0 because of
   the search) **and** validation net > 0.
4. Report the neighbouring cells of the pick (one step in each parameter) and the parent design;
   a lonely peak is overfit (`qar.neighbourhood`).
5. Count every variant in the trials log.

Narrow subgroup winners found after a wide search (one tenor, one weekday, one 25-minute window)
are the classic failure: they pass a t gate in development and vanish out of sample.

## 6. Promotion ladder (verdicts)

- **FIX_DATA**: blocking data issue; no result is meaningful yet.
- **REJECT**: development t below the gate, or validation not positive, or holdout ≤ 0.
- **WATCH**: passes development and validation but fails a robustness gate (DSR, PBO, permutation,
  breakeven cost, subperiods), or the holdout is positive with t below its threshold.
- **PROMISING**: passes every gate before the holdout; eligible for one holdout run.
- **VALIDATED**: holdout net > 0 with t ≥ the holdout threshold. Still only "not yet falsified":
  monitor live, expect decay (McLean and Pontiff 2016 find about a third lower returns after
  publication).
