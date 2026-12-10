# ETFWF-1 · build B (Claude, claude-r1-20261210)

Rule: batch_2026-12-10_b54_etfecb.md (ETFWF-1). The build agent could not write .md files; Claude wrote this
summary from its final message. Rulings 1-15 and all numbers in `results.json` / `run_b54b.py`.

**Verdict: rejected.** No cell held in 2019-2024 (best training t from 2016 on 1.1-2.47 against 2.5); the book
is flat over the decision period. In 2013-2018 it held IN_LONG/V3/ZN (2013, -47.3 bp) and IN_SHORT/V3/ZT
(2015, -8.0 bp).

| | 2013-18 | 2019-24 |
|---|---|---|
| Sharpe | -0.41 | 0.00 (flat) |
| NW t (lag 10) | -0.82 | 0.00 |
| Years positive | 0/6 | 0/6 |
| Placebo percentile | 16.5 | 60.25 |
| Equal-risk sum vs CLOCKWF-1 alone | - | 1.04 vs 1.04 (not above) |

Report rows: R1 MID flows mildly chase price after 2019 (corr about +0.19 with the prior 5-session ZN/ZB
return), LONG and SHORT weak; R2 threshold 1.0: 2019-24 0.01 (t 0.02), threshold 2.0: -0.13; R3 iShares only:
nothing held 2019-24. CLOCKWF-1 1.0405 reproduced. Seal: inputs cut at 2024-12-31.
