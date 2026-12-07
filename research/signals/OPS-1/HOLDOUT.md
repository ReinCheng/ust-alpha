# OPS-1 · Holdout plan (fixed before the holdout is read)

Written by Claude on 2026-12-07, after round 2 (Claude and Codex chose R1) and Antigravity's blind
replication of H1 and R1 (`agy_rep/REPORT.md`, identical numbers). **No bar dated 2023-01-01 or
later has been read for OPS-1 for any purpose; no buyback-conditioned statistic has ever been
computed.** The buyback operation table was read only for counts (below). This file and the
holdout script are committed before the script runs; the run happens once, by Claude, and its
result is reported as it is.

## Window and events (README section 2, `[ops1]` holdout 2024-05-01..2026-11-20)

Every Treasury buyback in `data/ops/tsy_buybacks.csv` with `security_type` "Nominal Coupons",
`operation_type` "Liquidity Support" or "Cash Management", operation date in the window and
`total_par_amt_accepted` > 0. Counted from the table (dates, types, buckets and close times only):
139 nominal-coupon buybacks in the window; close times 14:00 New York for almost all.

**Range.** `maturity_bucket` "a to b" (units Mo or Y; decimals allowed, e.g. 7.5Y) is converted to
dates from the operation date: maturityRangeStart = date + a, maturityRangeEnd = date + b (months as
calendar months; years as 12 months; 7.5Y = 90 months). **Exit** = `operation_close_time_est`
(New York) on the operation date; **direction** +1 (the Treasury buys). Definitions 2-8 of the
README and Amendments 1-2 otherwise unchanged: sector S_F(d), coverage, purchased futures of a day
(all buybacks of the day; a future covered by any buyback that day is purchased), hedge G = the
nearest future that no buyback of the day covers, entry = 15:00 mark of the session before d,
exit = close of the bar starting one minute before the close time, one unit USD 3k DV01 per leg,
durations ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5, desk-v1 four orders per pair,
tick-v1 stress. The eligible-day series: every buyback date in the window, a day with no tradable
pair counting zero (Amendment 2).

## Two rules, run together once

1. **H1** (the registered rule): every purchased future of the day with its hedge.
2. **R1** (round 2 choice, Amendment 4; Claude = Codex; replicated blind): H1 restricted to pairs
   whose purchased future F is UB, with H1's own hedge rule.

## Decision (README section 7.4, fixed)

For each rule separately: mean net per pair <= 0 → **reject**; otherwise **validated** if the NW t
of the daily net series of eligible days >= 1.0, else **watch**. If R1 is rejected, the long-end
rule stays a forward watch for the next Fed purchase programme that covers 20-30 years (Amendment
3). The BOOK ledger (`research/book/ledger.md`) uses R1's verdict: a reject removes OPS-1 R1 from the
book.

**Power, written now.** R1 needs UB covered: buckets reaching 25 years from a delivery month (in the
table: "20Y to 30Y", "10Y to 30Y", "7.5Y to 30Y"), about 40 days. With a pair sd of about 2 bp and
the development mean of +0.25 bp net, the expected t is about 0.8: the t >= 1.0 bar for `validated`
will be met only if the effect is at least as large as in development. H1 has about 139 eligible
days. A buyback is a different buyer from the Fed (the Treasury buys off-the-run issues, usually
announced a week ahead), so a null here does not reject the Fed-purchase mechanism outright; it
rejects the rule for use on buybacks.

## Reported beside the decision, never deciding

Pairs and days; gross, net and tick-v1 per pair; USD per pair at USD 3k DV01; hit rate; best and
worst day and the mean without the five best days; by year (2024, 2025, 2026); by operation type
(Liquidity Support, Cash Management); by bucket; buybacks on coupon auction days apart (AUC-1b's
holdout read UB on auction days); the overnight (15:00 to 08:59 close) and intraday (08:59 to exit)
parts; benchmark (b) matched non-buyback days d +/- 7 and 14 sessions with no buyback; the pair from
the exit to the 15:00 mark of day d (give-back).

## Code and data

Holdout extract: `scripts/study_extract_ops1_holdout.py` builds `data/studies/ops1_holdout/` (the six
roots' 1-minute bars and rolls for sessions 2024-04-01..2026-11-20, the buyback rows of the window,
the desk cost at USD 3k DV01). Script: `research/signals/OPS-1/holdout_ops1.py`, which reuses the
round-1 and round-2 pair code (`claude/study.py`, `claude_r2/round2.py`) and adds only the buyback
adapter; its tests run the adapter on synthetic rows and check that the shared pair code reproduces
the round-2 validation numbers. The commit hash of the script is recorded in the result file.

## Pre-run note (2026-12-07, written after the code was built and before it runs)

Facts from the extract (counts and dates only; no price or return of the window has been read):
- **137 eligible days, not 139.** Two rows fail the pre-registered "par accepted > 0" filter
  (2024-07-17 par null, 2024-07-24 par 0). Every eligible day has exactly one buyback.
- **R1 has at most 30 days, not about 40.** Inside the window the only bucket reaching UB is "20Y to
  30Y" (30 rows); "10Y to 30Y" and "7.5Y to 30Y" occur only before it. Expected t with the
  development effect falls to about 0.7. The decision rule is unchanged.
- Both rules' NW t uses all 137 buyback days with pair-less days at zero (Amendment 2, as round 2
  did for R1); the t on days with a pair is reported beside it.
- Benchmark (b) excludes every buyback day of any type in the span; events in the last two weeks
  find few matched days because the extract ends 2026-11-20.
- Month arithmetic clamps to the month's last day; a coupon auction day is a nominal note or bond
  auction. Groups with fewer than 5 pairs omit tick-v1 figures (privacy, as round 2).
- The script refuses to run unless its code and this file equal HEAD, checks that its H1 rebuild
  reproduces the round-2 validation numbers to 1e-9 (test), and writes `holdout/results.json` in
  exclusive-create mode with the commit hash and the SHA-256 of the three scripts.
