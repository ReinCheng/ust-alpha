# Timing and universe

## Trace availability through the entry point

Name `observed_at`, `available_at`, `decision_at`, `order_ready_at`, `entry_at` and `exit_at`.
Assign bar start and end separately. The effective observation period of a fundamental or macro
print can precede the first release and each revision. Track the availability of the actual
vintage used. A daily vintage can constrain availability by date. Intraday use also needs the
release time, receive time or a justified lag. [St. Louis Fed FRED and ALFRED real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)

Check `latest_input_available_at <= decision_at`, including the order of events with identical
timestamps. Use a full timestamp batch for a synchronous cross-section. Start any executable
outcome at or after order readiness, including declared latency. A bar close becomes available
at the end of the bar plus any reporting latency. A feed can stamp the same bar at its start.
[Databento OHLCV timestamps](https://databento.com/docs/schemas/ohlcv), [LEAN timeslices and time frontier](https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/time-modeling/timeslices)

Compare two fresh runs with matching inputs through a decision time. In one run, remove inputs
available after the cutoff. In another, change future values, membership, identifier labels,
missingness or revisions. Compare output keys, values and missingness through the cutoff. Cut
between complete timestamp batches and repeat at release, roll, session and refit boundaries.
Use comparators with an explicit tolerance and keep the fit and join calls inside the test.
[Freqtrade differential look-ahead analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/)

When available, reuse `qar.causality_check` for numeric future perturbations and
`ustalpha.eval.lookahead.assert_causal` for local feature corruption, truncation and mutation
checks. Independently test publication-time joins and output keys where the feature test receives
already-joined data. Inspect data upstream of the feature for forward adjustment and revisions.
[Quant alpha research causality reference](../../../../.claude/skills/quant-alpha-research/references/data-and-features.md), [repository causality helper](../../../../src/ustalpha/eval/lookahead.py)

## Known-answer cases

| Lead | Bug example | Test that exposes it |
| --- | --- | --- |
| QCR101 | `x.rolling(3, center=True).mean()` at the middle of `[1, 2, 3]` uses `3`. | Change the final value to `30`. The centre moves from `2` to `11`. A two-row trailing mean at the middle stays `1.5`. |
| QCR102 | `x.shift(-1)` feeds a position, or a negative `diff` feeds a predictor. | Change the next price from `3` to `30` and require the earlier position to stay fixed. Trace the same pattern in a forward target and prove scoring alone consumes it. |
| QCR103 | `x.bfill()` fills a pre-release gap in `[NA, 7]`. | Truncate at the missing row, then change the later observation to `70`. An unavailable observation stays missing or takes a declared preexisting fallback in both runs. |
| QCR104 | `x - x.mean()` spans the whole series, or a scaler fits on the concatenated train/test frame. | With train `[2, 6]` and test `[100]`, the learned train mean is `4`. Change the test row to `1000`. The train transform and fitted mean must match the original run. A synchronized same-time cross-sectional statistic has a different axis and needs its own availability test. |
| QCR105 | A nearest/as-of match picks an unreleased print, or a backward join uses `observed_at`. | At decision `t`, use one release available at `t−10s` and another at `t+2s` whose observation time precedes `t`. The match is the `t−10s` release for the same series. Flip the future value and test the as-of result again. |
| QCR106 | `bars[bar_start <= deadline]` selects the deadline bar's close. | Set `[12s, 13s)` close to `91` and `[13s, 14s)` close to `123`. A `13s` deadline and a completed-close rule give `91`. Try deadlines just before and after `13s`. With irregular bars or missing intervals, compare actual end/availability times. |
| QCR201 / QCR202 | A wide-panel `dropna(axis=1)` removes an asset after a future gap, or a current roster filters all history. | At the first decision both X and Y are eligible. X's terminal return is `−40%` and Y returns `+6%`. The equal-weight return is `−17%`. The terminal roster yields `+6%`. Add a late entrant and verify it appears only once known and effective. |

Use a backward as-of join on availability with sorted keys, entity grouping and a stale-match
policy. Test an unmatched entity, equal-time cases and duplicate right keys. For a model fit,
enforce the historical fit cutoff on label readiness as well as feature timestamps.
[pandas `merge_asof`](https://pandas.pydata.org/docs/reference/api/pandas.merge_asof.html), [scikit-learn preprocessing pitfalls](https://scikit-learn.org/stable/common_pitfalls)

Require stable security or dated-contract IDs, membership effective time and known time, and
terminal returns, settlement or conversion where applicable. Audit whose outcomes disappear
when filtering `dropna` or joining with `inner`. Shumway documents omitted negative delisting
returns in historical CRSP data. Daniel, Sornette and Wohrmann analyze look-ahead when benchmark
constituents come from the end of the test period. [Shumway, *The Delisting Bias in CRSP Data*](https://doi.org/10.1111/j.1540-6261.1997.tb03818.x), [Daniel et al., *Look-Ahead Benchmark Bias in Portfolio Performance Evaluation*](https://arxiv.org/abs/0810.1922)
