# OPS-1 · Buyback holdout result (run once)

Run 2026-12-07T08:03:22Z by `holdout_ops1.py` at commit `445a2fd0e44012cfed10d9feda804417e4dab04b`; plan
`HOLDOUT.md`; decision README section 7.4 at `desk-v1`, USD 3k DV01 per order.
Eligible buyback days: 137 (2024-05-01..2026-11-20).

| rule | pairs | days with pair | gross bp/pair | net bp/pair | tick-v1 net bp/pair | NW t (daily, all eligible days) | USD/pair net | verdict |
|---|---|---|---|---|---|---|---|---|
| H1 | 127 | 127 | 0.218 | 0.139 | -0.225 | 1.23 | 418 | **validated** |
| R1 | 30 | 30 | 0.019 | -0.058 | -0.355 | -0.48 | -173 | **reject** |

Beside the decision (never deciding):

- **H1**: hit rate 0.53; without the five best days net -0.003 bp/pair (t -0.03); overnight 0.061 and intraday 0.157 bp/pair gross; minus benchmark (b) 0.433 bp/pair (t 3.70); held-on exit to 15:00 0.016 bp/pair.
- **R1**: hit rate 0.43; without the five best days net -0.266 bp/pair (t -2.28); overnight 0.215 and intraday -0.195 bp/pair gross; minus benchmark (b) 0.142 bp/pair (t 1.31); held-on exit to 15:00 0.007 bp/pair.

By year, operation type, bucket, coupon-auction days, by future, the best and worst
days and the per-pair returns: `results.json`. The BOOK ledger uses R1's verdict.
