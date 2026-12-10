# ETFWF-1 · build A (Claude, claude-r0-20261210)

Rule: batch_2026-12-10_b54_etfecb.md (ETFWF-1). The build agent could not write .md files; Claude wrote this
summary from its final message. Rulings 1-17 are in `RULINGS` in `run_b54a.py`; numbers in `results.json`.

**Verdict: rejected.** The machine holds no cell in 2019-2024 (best training t 2.17-2.22, below 2.5), so the
book is flat over the decision period; in 2013-2018 it held two cells and lost.

| | 2013-18 | 2019-24 |
|---|---|---|
| Sharpe | -0.41 | 0.00 (flat) |
| NW t (lag 10) | -0.82 | 0.00 |
| Years positive | 0/6 | 0/6 |
| Placebo percentile | 16.5 | 55.0 |
| Daily corr with CLOCKWF-1 | 0.13 | 0.00 |
| Equal-risk sum vs CLOCKWF-1 alone | 0.11 vs 0.58 | 1.04 vs 1.04 (not above) |

Held: 2013 IN_LONG/V3/ZN continuation (net -47.3 bp), 2015 IN_SHORT/V3/ZT continuation (-8.0 bp).
Report rows: R1 flows vs prior 5-session returns weak (|corr| <= 0.16; MID mildly chases price in 2019-24);
R2 threshold 1.0: 2019-24 Sharpe 0.01 (t 0.02, placebo pct 60.5); threshold 2.0: -0.13; R3 iShares only:
flat in 2019-24. Data caveat: some one-day share-count spikes (z up to 66) look like file glitches; the card
sets no filter, so they were kept. CLOCKWF-1 1.0405 reproduced exactly. Seal: inputs cut at 2024-12-31.
