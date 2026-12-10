# RXWF-1 and JSRX-1 · build V (Claude, batch 52)

Rule: batch_2026-12-10_b52_reaction.md (RXWF-1) + round52 SCOUT_REACTION.md cards 1 and 2. The build agent
could not write .md files; Claude wrote this summary from its final message. All rulings, gates, per-year
numbers and held cells are in `results.json` (field `rulings`).

## Verdict

- **RXWF-1: FAIL.** 2019-2024 Sharpe 0.05, NW t 0.13, 3 of 6 years positive, below the s5-permutation p95.
  Only the correlation gate passes (correlation with CLOCKWF-1 about -0.01).
- **JSRX-1: FAIL.** 2019-2024 Sharpe -0.42, NW t -1.07, 0 of 6 years positive. Only the correlation gates pass.

| 2019-2024 unless stated | RXWF-1 | JSRX-1 | S1 (report) | S2 (report) |
|---|---|---|---|---|
| Sharpe | 0.05 | -0.42 | -0.94 | 0.44 |
| NW t (lag 10) | 0.13 | -1.07 | -2.46 | 1.09 |
| Years positive | 3/6 | 0/6 | 2/6 | 5/6 |
| Sharpe 2013-2018 | 0.38 | -0.22 | -0.58 | -0.47 |
| Equal-risk sum with CLOCKWF-1 (alone 1.04) | 0.78 | 0.44 | 0.07 | 1.04 |
| Gross per held event / round trip | 1.65x | negative | negative | 9.5x |

RXWF-1 net bp per year 2013-2024: 2.9, 0.7, 3.4, 0.8, -0.6, 0.7, 6.4, -0.9, -3.1, -9.8, 4.1, 4.6 (the 2021-22
loss came from fades kept from training). Held cells per year 3-8; JSRX-1 0-2. The added eligibility rule
(conditional t above unconditional t) barely bound. The frozen code reproduces CLOCKWF-1's 2019-2024 Sharpe
1.0405. Seal: nothing after 2024-12-31 read; no 2025-2026 read (no pass).
