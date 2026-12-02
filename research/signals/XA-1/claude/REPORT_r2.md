# XA-1 round 2 (Claude, 2026-12-02)

Declared 20 variants in `round2.py` (commit 7314e76) before scoring: larger gaps (|z| 2.5-4), 15-30
minute holds and lookbacks, leaders 6J, GC, 6E, ES, NQ, CL, targets ZF, ZN, UB. Desk cost at USD 3k
DV01 per order. Results: `round2.json`.

| | Development daily net bp (t) | Validation daily net bp (t) |
|---|---:|---:|
| Pick V07: GC leads ZF, L 15, h 15, \|z\| ≥ 3 (desk cost) | +0.049 (2.10) | −0.018 (−0.36) |
| same, gross | +0.086 (3.65) | +0.026 (0.53) |
| same, one tick + USD 2.50 | −0.109 (−4.51) | −0.206 (−3.64) |
| same, entry one minute later | +0.043 (1.93) | −0.069 (−1.36) |

- Gate (development t ≥ 2.5 and validation > 0): **fails** on both counts. 3 of 20 variants are
  positive in both windows, all with development t below 1.4 (6E→ZF h30, CL→ZF, 6J→ZF L5 |z| ≥ 4).
- The gross lead from gold, the yen and the euro into ZF is real in development (t 3.65) and
  mostly gone in 2019-2022 (t 0.53); by year the pick earns in 2010-2011 and 2014-2015 and loses in
  2020.
- Verdict: **rejected**. Cross-asset lead-lag into Treasury futures at 5-30 minutes is real before
  costs and too small, and too unstable, to pay the round trip.
