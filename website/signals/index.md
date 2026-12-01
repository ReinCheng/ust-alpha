# Signals

Every signal we research, grouped by the direction the research starts from (a big category, then
a subcategory), with its current status and headline numbers. Each name says what the signal does;
the code after it (`EOM-1`, `FOMC-1`, ...) is the short ID used in the repository. Numbers appear only once a
study is logged in the [trials log](../research/trials.md); a signal that fails a gate stays here as
<span class="badge rejected">rejected</span>, with the reason, so the same idea is not tested twice.

--8<-- "_gen/signals_table.md"

## What every signal page contains

1. **The idea**: what the signal says and why the market should behave that way (mechanism, sources).
2. **Data in**: exactly which tables and fields are read, and when each value is knowable.
3. **Step by step**: every transformation from raw data to the signal, with the library code that
   does it and a diagram of the data flow.
4. **The decision**: when to buy, when to sell, size, entry and exit times.
5. **Costs and execution**: spread, fees, latency, slippage assumptions.
6. **Results**: development, validation and the one-time holdout, net of costs.
7. **Robustness**: subsamples, placebo tests, parameter stability, delay decay.
8. **Risks and kill criteria**: what would make us stop trusting it.
9. **How we got here**: the four independent studies, the critique, the revisions, the final choice.
10. **Reproduce**: the notebook and the commands.
