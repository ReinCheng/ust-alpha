# <ID> · <plain-language name>: pre-registration

Written on <date>, before any result for this question was computed. Changes go under
"Amendments" with a date and a reason.

```
name / family / version:
hypothesis:        one sentence, falsifiable
mechanism:         who is forced to trade / what information is slow, and why it persists
target:            instrument(s), structure, horizon h, units (e.g. bp of yield, decimal return)
signal:            exact formula, inputs, lookbacks, normalisation
decision clock:    when the signal is computed; latency; entry price (next bar open or later)
exit:              rule and clock (last bar starting strictly before the deadline)
universe:          point-in-time membership rule; sessions; exclusions (events, rolls)
data snapshot:     source, extract name, date range, known issues
windows:           development <a..b> | validation <c..d> | holdout <e..f> (removed from the extract)
costs:             decision cost model and units; stress cost
statistics:        headline (e.g. daily net mean, NW t, lags); secondary
secondary family:  every variant that will be tried, with the count (this is N for DSR)
expectations:      what we expect to see and why, written now
power:             expected mean / s.d. -> t over the development window
kill criteria:     1. development: net mean <= 0 or NW t < 2.0 -> reject
                   2. validation: net mean <= 0 -> reject
                   3. robustness: DSR < 0.95, PBO > 0.5, breakeven < 2x cost -> watch
                   4. holdout (once): net <= 0 -> reject; t >= 1.5 -> validated, else watch
```

## Amendments

(none yet)
