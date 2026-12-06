# ONI-1 · Holdout plan (fixed before the run)

Written by Claude on 2026-12-06, after round 1 (`review_r1.md`), the L2 studies (`review_l2.md`),
the Fable review (`research/audit/fable_review_2026-12-05/ONI-1.md`, KEEP) and the overnight cost
note (`cost_overnight/REPORT.md`), and **before any ONI-1 statistic dated 2023-01-01 or later was
computed** by anyone. Writing this plan and testing the script read no price, flow or return dated
in the holdout. This file and `holdout_oni1.py` are committed and pushed before the script runs;
the run happens once and its result is reported as it is. It covers the nine points
`review_l2.md` lists for this file.

## 1. The frozen rule and how identity is checked

**Rule: ONI-1 H1 as registered** (`README.md` sections 1-2 and 7, Amendments 1-2; no round 2).
The DV01-weighted tick-rule imbalance of ZT, ZF, ZN, ZB and UB over 13:00-15:59 New York of session
t, scaled by its expanding standard deviation (at least 250 earlier sessions); if |z| ≥ 1.28, a
position of −sign(z) × USD 3k DV01 in the ZN front of session t + 1 from the open of the first bar
at or after 18:30 (15-minute fallback) to the close of the 02:59 bar (15-minute fallback), same
contract, no return across the 17:00-18:00 break. Candidate `ONI-1/H1/base`.

**The code is the round-1 code, not a rewrite.** `holdout_oni1.py` imports
`claude/study.py` unchanged (it refuses to run unless the file's SHA-256 is
`938f0686…26b137a5`, the hash recorded in `claude/results.json`) and calls its own functions in
the order its `run()` calls them: `session_dates`, `load_flows`, `load_bars`, `build_signals`,
`build_night`, `tick_lookup`, `overnight_returns`, `scored_index`, `all_books`, `window_stats`.
Only the study's data reader changes: the study extract stops at 2022-12-31, so the script rebuilds
the same tables from the main data tree with the SQL of `scripts/study_extract_carry1.py` (ZN
1-minute bars, all hours, the session's front and second contract by `rolls_volume`; the session
table) and `scripts/study_extract_ofi1.py` (tick-rule flow from `features/v1/tickflow_1m`, 07:00-16:00
New York on weekdays, front and second contract), into a temporary directory deleted at exit, and
hands them to the study through an object with the reader's four functions. Desk cost: the private
table, `desk_cost.load(...)["ZN"].round_trip_bp(3)`, never written. LIQ-1's rows use LIQ-1's
round-1 `claude/study.py` the same way (SHA-256 `66034f88…5d7e2904e`).

**Identity check (stage 0, run inside the holdout run and by `--dry-run-dev`).** The rebuilt store
for sessions before 2023-01-01 must reproduce `claude/results.json` field by field, before any
holdout row is read: for development and validation, sessions, trades, long share, gross, net per
trade and per session, daily NW t, Sharpe, hit rate, the `tick-v1` stress (mean and t) and the
session accounting (signals, below threshold, entry and exit fallbacks, the signal without bars,
the early closes); and the stage-1 counting code must find the same signals and scored sessions as
the pipeline. Any difference stops the run with nothing of the holdout read.

**Dry run, 2026-12-06** (`--dry-run-dev`, development and validation only; output
`holdout_dryrun_dev.json`): every compared field identical, no difference.

| | development | validation |
|---|---|---|
| trades | 387 | 173 |
| gross / net per trade (bp) | +0.218551 / **+0.164211** | +0.263597 / **+0.209257** |
| daily NW t | 2.179508 | 1.776262 |
| `tick-v1` stress per trade | −0.008704 | +0.043219 |
| slope of the overnight return on z (White t) | −0.113 (−3.38), 1,885 sessions | −0.169 (−2.64), 999 |
| gross, entry 30 / 60 minutes later | 0.182 / 0.185 | 0.265 / 0.280 |
| LIQ-1 Delta per session (NW t) | +0.008045 (1.41) | −0.004514 (−0.71) |

The slope and late-entry lines reproduce the Fable review's diagnostics, and the LIQ-1 lines
reproduce LIQ-1's `decision.json`, so those code paths are checked too. The whole holdout code path
(stage 0, stage 1, claim, stage 2, result and report, the refusal of a second run, the stage-1 stop)
was also run once with validation dates 2019-01-01 .. 2022-12-20 standing in for the holdout and
outputs written outside the repository; it reproduced validation (173 trades, +0.209257). The quote
replay has no quotes outside the holdout, so its fill logic was checked on synthetic quotes with
known answers (`replay_self_test`, passed); its data reader runs for the first time in the run.

## 2. The holdout and its identity

- **Window:** `configs/holdouts.toml` `[oni1]`, holdout **2023-01-01 .. 2026-11-20** by signal
  session; the last trade (signal 2026-11-20) exits at 03:00 on 2026-11-23. Bars and the session
  table are read to 2026-11-29 only to find each signal's next session; flow is read to 2026-11-20.
- **Family:** `order_flow.overnight_inventory_reversal`. **Declared now, as the Fable review asks:**
  ONI-1 H1, its price-fade benchmark (b) and the SEAS-2 reopen-reversal lead (long ZN 18:00-19:00
  after a falling 15:00-17:00 close, `SEAS-2/FINAL.md`) are one family. After this run the
  2023-2026 footprint of overnight ZN returns conditioned on the US afternoon (flow or price) is
  spent for all three; their forward test is registered together (from December 2026).
- **Footprint:** ZN 18:30-03:00 (and 19:00 / 19:30 entries) after a 13:00-16:00 strip imbalance;
  ZN 13:00-16:00 price moves (benchmark b).
- **Prior exposure, completed** (README section 2 listed the first three):
  OFI-1's holdout read strip flow and ZF 10-minute returns in US hours 2023-01..2025-07; SEAS-2c's
  holdout read UB and ZB 18:00-00:00 returns 2023-2026 (unconditional; the evening drift is gone);
  SEAS-1's holdout read 14:30-15:00. SEAS-2 round 2 scored a price-conditioned overnight reversal in
  ZN on the same development and validation windows two days before ONI-1 was registered (Fable
  finding 2): validation is weak confirmation and this holdout is the first fully independent test.
  `cost_overnight/` read ZN top of book at 18:30 (and 09:30, 18:00, 19:00, 20:00) on every session
  2025-12-01 .. 2026-11-30, unconditional on any signal and with no return computed: prices in the
  footprint read for cost only. Antigravity's L2 study counted the imbalance's yearly dispersion to
  2022 (finding 5, the signal fires less often lately). No 2023-2026 ONI-1 signal, trade or
  conditional return has been computed.

## 3. Procedure (one run)

1. **Before the run (orchestrator):** record the 18:30 quote read and the family declaration of
   section 2 in `configs/holdouts.toml` `[oni1]` comments and as README Amendment 3 (no rule
   change); commit and push them with this file and the script. The script refuses to run unless
   `HOLDOUT.md`, `holdout_oni1.py` and both frozen study files are tracked, unchanged and contained
   in a remote branch; it refuses if `HOLDOUT_RESULT.json` or `HOLDOUT_CLAIM.json` exists.
2. **Optional, recommended:** `--stage1-only` runs stages 0 and 1 (no price) and writes
   `holdout_stage1.json`; commit it before the full run. The full run recomputes stage 1 and stops
   if it differs from a committed `holdout_stage1.json`.
3. **The run:** `uv run --locked python research/signals/ONI-1/holdout_oni1.py` (main checkout,
   or `USTALPHA_DATA_DIR` = the main data tree).
   - **Stage 0:** the identity check of section 1 (development and validation only).
   - **Stage 1, flow only:** the store holds no price column (the script asserts it); from flow
     and bar times it counts the holdout's weekday sessions, early closes, sessions without flow,
     scored sessions, **signals** (long after selling, short after buying), the same by year with
     the yearly standard deviation of the imbalance, per-root flow coverage, and the power those
     counts imply (section 8). It prints the expected range, **80-150 signals** (Fable finding 5;
     LIQ-1's note assumed about 200), and writes `holdout_stage1.json` before any price is read.
     **Stop rules:** fewer than **60 signals** → close without reading prices (verdict stays
     `watch`, untested; use `none`); any root missing flow on more than 1% of scored sessions →
     stop, fix the data, rerun (no price has been read).
   - **Claim:** `HOLDOUT_CLAIM.json` is created (exclusive) before the first price is loaded. From
     here the holdout is spent; a crash is recorded in this file by the owner, never silently
     rerun.
   - **Stage 2:** prices; the decision line and every line of section 4; checks that the stage-2
     z equals stage 1's; writes `HOLDOUT_RESULT.json` (exclusive) and `holdout_report.md`.
4. **Receipt:** the result carries the commit, the SHA-256 of this file, the script and both study
   files, the start and end times and the store's row counts; it is copied into section 10 below.

`quant-signal-fleet/scripts/holdout_once.py` (named in `PROCESS.md` step 7) needs a custodian
ledger, a separately mounted protected data root, a frozen interpreter snapshot and qualification
and blind-replay receipts, none of which exists in this repository; no earlier holdout used it. The
once-only claim is enforced instead by the committed-and-pushed check, the exclusive claim file and
the refusal to run twice.

## 4. Reported beside the decision line (declared now; none decides the verdict)

All per trade at USD 3k DV01 per order unless stated, with the daily series (zero on sessions
without a trade) and its NW t (lag max(floor(4(T/100)^(2/9)), 2)), USD per session.

1. **Gross** per trade and its daily NW t.
2. **Stress lines:** `tick-v1` (registered stress: one tick + USD 2.50 per contract);
   **both sides crossed**, 0.2232 bp per round trip (the median 18:30 half-spread of 0.1116 bp per
   order, `cost_overnight/REPORT.md`, before fees); **one side crossed** (half the desk round trip
   plus 0.1116 bp).
3. **Slope:** the 18:30-03:00 ZN long return on z over every scored holdout session, OLS with White
   t (the most powerful single statistic: −3.38 and −2.64 so far).
4. **Each side against the window's own unconditional overnight return** (long after selling and
   short after buying, excess over the all-session mean, with a t).
5. **Entry 30 and 60 minutes later** (first bar at or after 19:00 / 19:30 within 15 minutes; same
   exit): gross and net.
6. **By year:** sessions, trades, net per trade and per session, stress, NW t; gross per trade;
   long and short trades; best and worst trade with the mean without each; leave-one-year-out t.
7. **Benchmarks, labelled a reused read for the SEAS-2 lead:** the price fade (b), always long
   18:30-03:00 (c), H1 minus (b) on common sessions with NW t, and the joint regression of the
   overnight return on the flow z and the price z (White t).
8. **Diagnostics:** share of H1 gross earned 02:00-03:00; correlation of the imbalance with the
   afternoon move; session accounting (fallbacks, missing bars, early closes).
9. **Real quotes, 2025-11-30 onward** (`norm/v1/bbo-1s`, clean quotes only: ask > bid > 0, no
   bad-timestamp or bad-book flag): every holdout H1 trade inside the quote span, from the quote at
   the entry bar's start and at the exit bar's end (last quote in the preceding 60 seconds):
   mid-to-mid gross; **marketable** net (buy at the offer, sell at the bid, + USD 2.50 per
   contract); **resting** net (rest at the near touch for 15 minutes from entry, and from 02:45 to
   03:00 for the exit; filled at that price if the opposite touch reaches it or the own touch moves
   through it, else cross at the end of the 15 minutes); fill shares, mean spreads, implied round
   trip costs. Expect about 20-35 trades: descriptive only. The resting rule is a quote-based
   approximation (queue position unknown; a level vanishing through cancellations counts as a fill),
   so it flatters resting fills.

## 5. Decision line (unchanged from README section 7, kill 4)

Judged at **`desk-v1`, USD 3k DV01 per order** (two orders per trade), on the holdout mean net per
trade of H1:

- mean net ≤ 0 → **rejected**; use `none`; stage closed.
- mean net > 0 → **watch**. Kill 3 binds (development `tick-v1` −0.009 bp), so `validated` cannot be
  reached whatever the t; the result records whether NW t ≥ 1.0 would have given it.

The desk confirmed (note of 2026-12-06 in `cost_overnight/REPORT.md`) that `desk-v1` is its average
all-in cost and a fair overnight decision cost if the same execution is used: the 18:30 spread is
one tick 99.9% of the time and displayed size covers a 3k order 98% of the time. It stays the
decision cost; the crossed lines are the stress.

## 6. Use rule (fixed now; the Fable review: a watch at the desk cost alone is not a dollar sleeve)

- **Rejected** (net ≤ 0 at `desk-v1`): use `none`; the family's 2023-2026 footprint is spent.
- **Watch, use `forward watch`:** net > 0 at `desk-v1`, but the sleeve test below fails. No dollar
  figure enters `CONCLUSIONS.md`, COMBO-1 or any combined book; the "about USD 100 a session"
  figure is not booked anywhere. ONI-1 is shadow-traded from December 2026 with real quotes
  (marketable and resting, logged per order) and, from then on, true aggressor flow, together with
  the price fade and the SEAS-2 lead (section 2).
- **Watch, use `combination candidate` (a dollar sleeve):** all of (a) net > 0 at `desk-v1`;
  (b) the **both-sides-crossed line is positive** (holdout gross per trade above 0.2232 bp: the
  edge survives paying the touch on every order); (c) the **slope t is −2.0 or lower** (the effect
  is broad in z, not a few nights). Size: **USD 3k DV01 per order, one position a night**, both
  sides; nothing larger until forward quotes show the evening depth for it (only 3k is measured:
  43 contracts at the touch 98% of the time). The figure booked in COMBO-1 is the crossed line's
  USD per session, not the desk line's, labelled `holdout, crossed-spread stress`. LIQ-1 sizing is
  not used (rejected).

This is stricter than `review_l2.md` item 8 ("gross exceeds the overnight cost"): with `desk-v1`
accepted as the overnight cost that wording would let a desk-cost watch become a dollar sleeve,
which the Fable review and the brief for this plan rule out. Run on validation as a stand-in, these
rules would give `combination candidate` (crossed line +0.040 bp, slope t −2.65, about USD 20 a
session); on development they would give `forward watch` (crossed line −0.005 bp).

## 7. LIQ-1 rows (Amendment 2): post-rejection reports only

LIQ-1 was rejected in round 1 (`LIQ-1/review_r1.md`). On the holdout H1 trades the run computes,
with LIQ-1's own code, w = clip(VIX / its trailing 252-close median, 0.5, 2) with closes dated
strictly before the signal date (`data/macro/vix.csv`), and reports Delta (mean per session and per
trade, NW t), SR(S) against SR(U) with the bootstrap interval, per-unit net and stress, and trades
by state, at `desk-v1` and on the crossed line (Delta is the same on both by construction, since a
constant cost per trade drops out of Σ(w/w̄ − 1)·n; the Sharpe lines differ). They decide nothing
for LIQ-1 or ONI-1. OFI-1b's reused-holdout rows (LIQ-1 H2) are not computed in this run: they
decided nothing even before the rejection, and LIQ-1's review proposed dropping them. Once ONI-1's
holdout aggregates are public, LIQ-1 can be confirmed only on its forward window.

## 8. Power (from the development per-trade sd, 1.48 bp)

| holdout trades | se of the mean | expected t if development net (+0.164) persists | P(net > 0 at `desk-v1`): development gross persists / gross = desk cost / no effect | P(crossed line > 0) if development gross persists |
|---|---|---|---|---|
| 80 | 0.165 bp | 1.0 | 0.84 / 0.50 / 0.37 | 0.49 |
| 150 | 0.121 bp | 1.4 | 0.91 / 0.50 / 0.33 | 0.48 |

So a positive desk line is weak evidence on its own (a one-in-three chance with no effect at all),
and the crossed line is a coin flip even if the development effect is fully real. That is why the
sleeve test also needs the slope, and why a `watch` alone books no dollars. Stage 1 prints the
same table for the actual count.

## 9. What is published

`HOLDOUT_RESULT.json`, `holdout_report.md`, `holdout_stage1.json` and `holdout_dryrun_dev.json`:
aggregates only (counts, means, t statistics, Sharpe ratios, USD at 3k, by year), the session
accounting lists of dates (early closes, missing bars) and the best and worst trade's date and net
bp, as round 1 published them. No price, quote, per-trade row, local path or desk-cost parameter
is written.

## 10. Receipt (filled after the run)

- Commit of this plan and the script: _
- Stage 1 (`holdout_stage1.json`): _ signals (_ long, _ short) in _ scored sessions
- Claim created (UTC): _ ; result written (UTC): _
- SHA-256: `HOLDOUT.md` _ ; `holdout_oni1.py` _
- Verdict / use: _

## 10a. Run log (orchestrator, 2026-12-06)

- 14:39 New York: stage 1 committed (13239b6): 172 signals, no stop rule.
- 14:39 the full run created `HOLDOUT_CLAIM.json` and loaded prices, then crashed in the quote
  replay (a line reported beside, section 4), the last item of stage 2: DuckDB returns the 1-second
  quotes' `ts_recv` without a time zone and the trade clocks are UTC, so a comparison raised
  `TypeError`. The decision is computed before the replay, but nothing was written or printed: no
  `HOLDOUT_RESULT.json`, no report, no number was seen. The claim is kept as
  `HOLDOUT_CLAIM_crash1.json`.
- Fix: `read_quotes` converts `ts_recv` to UTC (one line; no rule, window, cost or gate changed).
  The run is then executed once more from the same commit plus this fix; its result is the result
  of record.
