# EMR-1 · Holdout plan (fixed before the holdout is read)

Written by Claude on 2026-12-07 after round 1 (Claude and Codex agree on all 152 months), the red
team (Grok, `grok_redteam/redteam.md`) and the blind replication (Antigravity, `agy_rep/`, identical
numbers). **No ZF or ZN bar and no ES bar dated 2023-03-18 or later has been read for EMR-1.** This
file and the holdout script are committed before the script runs; the run happens once, by Claude, and
its result is reported as produced.

## Window and rule (README sections 1, 2 and 7; Amendment 1)

- Month ends E with E's date in 2023-03..2026-10 (44 expected), clock c = 16:00 New York for every
  holdout month (definition 1); ES marks at 15:54 (close of the bar starting c − 6 minutes); ZF mark =
  open of the 1-minute bar starting at c; month end, E+1, contract, signal, position, returns, costs and
  stress exactly as definitions 2-10 and Amendment 1 (a degraded session counts when its marks exist).
- The signal for March 2023 uses the ES mark on E of February 2023 (2023-02-28) as its start: the
  extract therefore starts 2023-02-15, and the February 2023 trade itself (a validation month) is not
  scored again.
- H1 decides: **desk-v1**, USD 3k DV01 per order, two orders a trade.

## Decision (README section 7, fixed)

1. mean net ≤ 0 → **rejected**;
2. NW t of the net series (lag max(floor(4(T/100)^(2/9)), 2)) < 1.0 → **rejected**;
3. mean net of the long trades (ES month down) ≤ 0 → **rejected** (only with at least 5 long
   trades; with fewer the note says the conditional leg could not be checked);
4. otherwise → **watch**, use **forward watch**. No `validated` from the holdout; validation needs the
   forward ledger (gates 5-6).

## Reported beside the decision, never deciding

README section 3 per trade statistics, long and short separately, by year, `tick-v1` stress;
benchmark (b) constant short ZF and **H1 minus (b) with its NW t** (red team finding 1); **mean and t
without the best five trades and leave-one-year-out t** (finding 2); S1 (15:00 clock throughout, ES
14:55), S2 (ZN), S3 (slope), Holm one-sided over the three; the 10:00 split, the stock-bond
correlation split, quarter-end months, the 14:55 vs 15:55 sign disagreement count; every trade (E,
E+1, side, gross; no prices).

**Power (README section 4, unchanged):** s.d. about 6.2 bp a trade, standard error about 0.93 bp on 44
trades; the holdout can reject or put the rule on watch, never validate it. Prior stated in the README:
about one in three that it passes the watch gate.

## Code and data

Holdout extract: `scripts/study_extract_emr1_holdout.py` builds `data/studies/emr1_holdout/` with the
layout of `data/studies/emr1/` (ES 1-minute bars, ZF and ZN front and second contract 1-minute bars
07:00-17:00 New York, sessions, instruments, quality rows, desk cost at USD 3k DV01 for ZF and ZN) for
sessions 2023-02-15..2026-11-20. Script: `research/signals/EMR-1/holdout_emr1.py`, which calls the
round-1 trade function `codex/study.py:emr1_trades` (shared by both studies and the blind replication)
on that extract, adds only the window filter and the report, writes `holdout/results.json` and
`holdout/REPORT.md` once (exclusive create), refuses to run unless its code and this file equal HEAD,
and records the commit hash. Its tests check that the same call on `data/studies/emr1/` reproduces the
round-1 numbers (development 102 trades, +1.699 net, NW t 4.31; validation 50, +1.625, t 1.64).
