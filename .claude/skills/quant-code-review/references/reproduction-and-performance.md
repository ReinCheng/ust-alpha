# Reproduction and performance

## Reproduce the run

Capture the code revision and diff, configuration, exact command, input snapshot or content
digests, the universe and calendar versions, dependency lock and seed ownership. Record the
time range, data-vintage rules and exclusions as run metadata. Link the output to that manifest
and record every evaluated variant where the research protocol requires a trials log.
[Arnott, Harvey and Markowitz, *A Backtesting Protocol in the Era of Machine Learning*](https://people.duke.edu/~charvey/Research/Published_Papers/G138_A_backtesting_protocol.pdf#page=1)

| Failure | Example | Known-answer check |
| --- | --- | --- |
| QCR501 implicit or shared RNG | `default_rng()` draws fresh entropy. `np.random.normal(...)` draws from process-global state. | Run with a seeded `Generator` or explicit seed in two fresh processes using the same ordered fixture. Require identical keys and draws for the same environment. Perturb unrelated RNG calls and check the research stream stays unchanged. |
| Data or config drift | The loader reads `latest.csv`, ambient defaults, an updated universe or a revised macro series. | Replay with a small fixed snapshot and check the manifest's digests against inputs. Change an old source row and require the digest or verified input version to change. Use a pinned historical vintage and check the pre-release value at the decision cutoff. |
| Unstable ordering or environment | Iteration through a set assigns different random streams to assets, or a dependency changes group defaults. | Shuffle arrival order when the contract makes it irrelevant and rerun with a stable sort and tie policy. Compare keyed results, categorical order, dtypes and valid rows. Rerun against the locked versions first and measure the effect of any changed environment. |

Pass seeds or generators through the public entry point and derive explicit per-job streams for
parallel simulations. Pin NumPy, the bit generator, the environment and call order when exact
replay matters. Document acceptable floating-point tolerances when exact equality is inappropriate.
[NumPy RNG compatibility policy](https://numpy.org/doc/stable/reference/random/compatibility.html)

## Profile and check equivalence

| Lead | Candidate hotspot | Test and measurement |
| --- | --- | --- |
| QCR601 | `iterrows()` or row-wise `apply` over the entire panel. `iterrows()` can upcast mixed row values. | Check integer IDs, NA behavior and order on a small mixed-dtype fixture. Compare a grouped/vectorized implementation with the reference, then profile at representative panel and window sizes. |
| QCR602 | `pd.concat` repeatedly appends to an ever larger result inside a loop. | Compare identical inputs with a list of chunks and one final concat. Test empty and mixed-dtype chunks, duplicate keys and strict order. Compare dtypes and values, since type promotion can depend on batching. Measure elapsed time and peak memory at `n` and `2n`. |
| Manual | A many-to-many join silently expands rows or computes rolling windows across instruments. | Use a duplicate-key fixture with known join cardinality and assert the allowed relation. Check row count, group resets, time keys and P&L after the optimization. |

Profile the stage that actually dominates runtime on representative shapes, data types and group
sizes. Keep fixtures small and deterministic for correctness tests. Record workload, platform,
elapsed time, peak memory and output equivalence in any performance finding. Stateful execution
can require ordered iteration and a per-event ledger. [pandas `iterrows`](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.iterrows.html), [pandas performance guide](https://pandas.pydata.org/docs/user_guide/enhancingperf.html)
