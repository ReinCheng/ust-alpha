# Failure catalogue (each one has cost real studies)

| # | pitfall | symptom | fix |
|---|---|---|---|
| 1 | look-ahead at a bar boundary | small, steady, too-good edge | exit = last bar starting strictly before the deadline; entry after the signal bar; synthetic boundary tests |
| 2 | centred / full-sample transforms | features "know" the future | causality check on every feature function |
| 3 | point-in-time violations | fundamentals, revisions, index membership used before release | `available_at` column; as-of joins with publication lag |
| 4 | survivorship | long-only backtests too good | universe from point-in-time membership, delisted names included |
| 5 | overlapping returns with naive t | t-stats 2-3x too big | Newey-West with lags ≥ h − 1 or non-overlapping sampling |
| 6 | undercounted trials | DSR looks fine, live fails | trials log with every variant by everyone |
| 7 | narrow subgroup after a wide search | passes development t, dies out of sample | ≤ 20 declared variants, neighbours, stricter t, validation > 0 |
| 8 | holdout peeking | holdout result "confirms" the design | physical removal, ledger, one run |
| 9 | trailing windows across a removed gap | silent leakage | restart windows after gaps |
| 10 | cut points tuned on all data | quantile filters leak | fix cut points on development |
| 11 | costs at one reference price for all years | wrong net in early years | convert at each trade's own price and tick |
| 12 | passive fills at mid | gross ≈ net, unrealistic | miss rate, adverse markout, stress cost |
| 13 | per-trade vs per-event means | inflated averages | headline per eligible event (flats = 0), per trade beside it |
| 14 | "triggered" kill criterion that does not apply | misleading verdicts | "not applicable" is a valid state |
| 15 | one implementation trusted | calendar gaps, missing-bar conventions undetected | independent replication |
| 16 | stale or revised data | unrealistically smooth signals | vintage data; stale-run checks |
| 17 | unit errors (bps vs %, price vs yield) | absurd magnitudes | units in column names; sanity ranges |
| 18 | results at many sizes from a private cost model | the private model can be solved for | publish one decision size |
| 19 | believing the backtest Sharpe | live Sharpe about half | haircut, DSR, decay expectation |
| 20 | reporting only wins | literature and team repeat dead ends | record and publish failures with the same care |
