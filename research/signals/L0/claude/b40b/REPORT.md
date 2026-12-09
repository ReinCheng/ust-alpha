# Batch 40 screen B (claude-r1-20261209): QEPOST-1R and STRIPNET-1 S1 on the 2011-2017 cash history

Compiled by Claude (orchestrator) from this folder's `results.json` and the screen agent's final
message: the agent's tool setup refused to write a report file, so the agent saved its rulings,
development check and gap counts to `results.json` before any pre-sample return was computed.
Code: `run_b40b.py` (copy of `claude/b35b/run_b35b.py` with a `presample` sample and a `reverse`
switch); tests: `test_run_b40b.py` (28 pass).

## Development check (2018-2020, read before in batch 35)

The copied code reproduces batch 35 screen B exactly (290 operations, net -0.1717 bp). Reversed
gross plus original gross is 0.0 on all 2,113 trades; the cost difference is 0.

## Data gaps and rulings (written before the pre-sample run)

- Front and next CTDs: the stored list starts in 2018. Proxy: for each root and the two nearest
  delivery months, the two lowest-duration deliverable notes, with a four-session lookback (covers
  92.3% of the real CTDs on development; used only for exclusions, so it excludes more).
- Early closes 2011-2017: the standard holiday rule (reproduces the 2018-2024 list exactly), plus
  Good Friday where FedInvest priced it (2012, 2015) and 2012-10-29 (Sandy). Not checked against
  SIFMA's archive.
- Financing: EFFR every night (SOFR starts 2018-04).
- Complete: SOMA lending fees, MSPD STRIPS (80 months), FedInvest (1,626 sessions), operation
  details, auction history.

## Results, pre-sample 2011-07-01..2017-12-29 (one run)

| card | events | net bp/event | floored daily t | years > 0 | net at 2x cost | delay | pass |
|---|---|---|---|---|---|---|---|
| QEPOST-1R | 379 operations (373 dates) | -0.145 | -4.66 | 0 of 4 | -0.209 | -0.162 | no |
| STRIPNET-1 S1 | 134 pairs (64 months) | +0.038 | -0.22 | 3 of 7 | -0.019 | +0.072 | no |

Reported beside: QEPOST-1 in the card's original direction, gross +0.082 bp (exactly minus the
reversed gross), net +0.019, floored t 0.60; reversed card's residual-controlled intercept -0.13 bp
(t -3.2); reversed path d+1..d+20 falls to -0.31 bp (t -7.2); Twist sales mirror 18 events, net
-0.64 bp. In 2011-2014 the CUSIPs the Fed bought did not cheapen after its operations, unlike
2018-2022.
