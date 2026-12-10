# L0 batch 55: calendar repairs found by the round-55 audit (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return on a repaired calendar was computed.
Scouts: `research/ideas/round55_2026-12-10/` (SCOUT_AUDIT.md, SCOUT_SLOWMACHINE.md, SCOUT_CROSSCLOCK.md).
The slow-factor machine and cross-market clock lenses proposed nothing: both are re-runs of rejected
designs or fail the power gate before any data is read. The audit found three calendar defects in the
held machine and one in a closed near-miss. Both cards here are **repairs and replications, not new
alpha**: no new selection menu, no new family, no window is unsealed.

Defects (checked by Claude against the files):
- **D1.** `clockwf1_frozen.py` (lines ~401-407) files each auction under `original_security_term`. A new
  2-, 3- or 5-year issue that reopens an older 5-, 7- or 10-year note is filed under the old tenor
  (`configs/calendars/treasury_auctions_notes_bonds.csv`, e.g. 2019-03-26 `security_term` 2-Year,
  `original_security_term` 7-Year, `reopening` Yes). USD 25m operational test auctions (2019-06-21,
  2020-07-10, 2021-12-02) are not excluded.
- **D2.** `configs/events/us_1000_rule_releases.csv` dates Conference Board consumer confidence by the
  rule "last Tuesday"; in December the release comes earlier (e.g. file 2020-12-29, actual 2020-12-22;
  file 2024-12-31, actual 2024-12-23).
- **D3.** January ISM dates in the same file are flagged `january_uncertain`, but the machine ignores the
  flag (e.g. ISM manufacturing for December 2021: file 2022-01-03, actual 2022-01-04).
- **Holes.** Vendor data holes: 2014-10-03 (whole day), 2020-02-27 (14:00 hour), 2020-02-28
  (09:00-14:59), 2020-06-30 (after 10:10). The machine builds sessions from ZN 15:00 marks, so these
  days vanish and month-end, NFP and auction clocks are re-dated onto neighbouring sessions.
- **OTRPRE-1 R6/R12.** The batch 33 on-the-run definition counts only non-reopening auctions as new
  issues, so the D1 cases (a new 2- or 5-year issue that is formally a reopening) are dropped and the
  next month's "previous on-the-run" is wrong.

## Card A: CLOCKWF-1R (the held machine on repaired calendars; informational)

The frozen machine `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, copied, with five changes
and nothing else:
1. **Sessions.** The current ZN-mark sessions plus 2014-10-03, 2020-02-27, 2020-02-28 and 2020-06-30 as
   sessions with no 15:00 mark on any root. Windows count sessions including these days; an event whose
   entry or exit mark falls on a day without a mark is invalid (dropped and counted), never re-dated.
   Early-close days (Good Friday NFP, Christmas Eve, the day after Thanksgiving) are unchanged: they
   are calendar-knowable and the frozen rule stands.
2. **Auction tenor.** `security_term` when `reopening == "Yes"` and `security_term` matches
   `^\d+-Year$`; otherwise `original_security_term` (as before). Drop auctions with `offering_amt`
   below USD 1bn.
3. **Conference Board and ISM dates.** Replace file dates with `actual_date` from
   `configs/events/rule_release_fixes.csv` (verified rows only). That table is built from public press
   releases and news archives, one source URL per row, and is **committed before builds A and B
   start**; neither build may edit it. Unverified rows keep the file date.
4. Clocks, windows, instruments, eligibility (training NW t >= 2.5, same sign both halves, >= 30
   events), lags, costs (desk-v1 via `ustalpha.eval.desk_cost`, never printed), the seed and the
   200-calendar placebo are unchanged.
5. Report, beside the recorded 0.5792 / 1.0405 / 1.25: Sharpe, NW t, held cells per year, and the
   placebo percentile for 2013-18 and 2019-24; and the 2025-26 Sharpe (already read once for this
   family; reported for the record, deciding nothing new). Also each defect alone (holes only, D1 only,
   D2+D3 only) on 2019-24, and the list of held cells that change.

**Decision (fixed now).**
- No upward status change: CLOCKWF-1's verdict and the 2025-26 post-pass read stand.
- If repaired 2019-24 Sharpe < 0.70, or the placebo percentile falls below 95, CLOCKWF-1's FINAL
  headline is replaced by the repaired figure and the owner is told before BOOK-3 starts.
- In every case BOOK-3 (forward from 2027-01-04) uses the repaired calendars and the repaired tenor rule.
- Two builds must agree on held cells for at least 90% of (year, clock) slots; otherwise Claude
  reconciles before anything is written to FINAL.

Prior: repaired 2019-24 in 0.85-1.05 (70%); >= 0.70 (85%).

Builds: A `research/signals/L0/claude/b55a/` (`claude-r0-20261210`), B `claude/b55b/`
(`claude-r1-20261210`). Trial ids `CLOCKWF-1R/<arm>/<build>` with arms `full`, `holes`, `tenor`, `releases`.

## Card B: OTRPRE-1R (the closed near-miss with the on-the-run definition fixed; informational)

OTRPRE-1 (batch 33, short the current on-the-run from new-issue announcement to issue, bracket hedge,
desk-v1 + SOMA fee) was closed by its one-time pre-sample test: floored daily t 1.96 (build D) and 2.15
(build C) against the 2.0 bar. The pre-sample is spent for this footprint; this card only measures
whether the definition error moved that number.

Rules: the frozen batch 33 code (`claude/b33c/run_b33c.py`, `claude/b33d/run_b33d.py`), each build
starting from **a different one** of the two, changing R6 (and R12/R13 where they use it) only:
- a new issue of tenor k is a nominal auction that is not a reopening, **or** a reopening whose
  `security_term` equals k (k in 2, 3, 5, 7, 10 years, matched as `^k-Year$`); test auctions below
  USD 1bn are dropped;
- P (previous on-the-run) = the latest such new issue of tenor k auctioned before A.

Step 0 (before the repaired run): each build reproduces its recorded pre-sample figures with the old
definition (D: net 0.50 bp per event, floored t 1.96; C: floored t 2.15) to rounding, and lists the
events added and the P values changed.

Report: pre-sample 2011-07..2017-12 (events, net per event, floored daily t, clustered t, years
positive, 2x cost, one-session delay) and, beside it, the batch 33 windows 2018-2024; nothing after
2024-12-31 is read.

**Decision (fixed now).** OTRPRE-1 stays closed. If **both** builds give a repaired pre-sample floored
t >= 2.0 with net > 0 at 2x cost and with the delay, a new card OTRPRE-2 may be written for a
**forward ledger only** (no backtest window is left to confirm it). Otherwise the defect is recorded and
nothing opens.

Prior about 30%.

Builds: C `claude/b55c/` from b33c (`claude-r0-20261210`), D `claude/b55d/` from b33d
(`claude-r1-20261210`). Trial ids `OTRPRE-1R/<arm>/<build>` with arms `old`, `fixed`.

## Rules for every build

Detached worktree `../ust-alpha-studies/b55<x>-claude` with a `data` symlink; `uv sync --locked`; no
downloads; desk cost never printed; nothing after 2024-12-31 read except CLOCKWF-1R's already-read
2025-26 line; results written to the build folder (`REPORT.md` written by Claude from the agent's
final message), `results.json`, `trials.jsonl`, code with a test file.

## Results

### Card B: OTRPRE-1R: no change; OTRPRE-1 stays closed

Two builds (C from b33c, D from b33d), each first reproducing its recorded pre-sample figures exactly with
the old definition. Pre-sample 2011-07..2017-12, desk-v1 + SOMA fee, H1:

| build | definition | events / trades | net bp per event | floored daily t | 2x cost | delay |
|---|---|---|---|---|---|---|
| C | old | 126 trades | +0.361 | 2.15 | +0.301 | +0.392 |
| C | fixed | 133 trades | +0.332 | **2.14** | +0.272 | +0.420 |
| D | old | 84 events | +0.496 | 1.96 | +0.440 | +0.524 |
| D | fixed | 88 events | +0.453 | **1.88** | +0.396 | +0.533 |

The fix adds 11 pre-sample new issues (7 two-year, 4 five-year reopenings that are new issues) and
corrects about 6 previous-on-the-run values; most added trades net about zero or below, and one
corrected P turns a +1.97 trade into -0.77. Both builds move **down** (C 2.15 to 2.14, D 1.96 to 1.88).
D is below 2.0, so by the pre-registration nothing opens: the defect is recorded, OTRPRE-1 stays
closed, no OTRPRE-2. The 2018-2024 windows move by 1-9 trades each and decide nothing.
Reports: `claude/b55c/REPORT.md`, `claude/b55d/REPORT.md`.

### Card A: CLOCKWF-1R: repaired 2019-24 Sharpe 0.86; headline kept by the rule

Fix table committed first (4798c26, 56 verified rows). Two builds (A `claude/b55a`, B `claude/b55b`)
each reproduced the frozen 0.5792 / 1.0405 / 1.2527 and placebo percentiles 94.5 / 100 exactly, then
gave **identical** results to four decimals and identical held cells (100% agreement; 20 of 252
(year, clock) slots change from frozen to full).

| arm | 2013-18 Sharpe | 2019-24 Sharpe | notes |
|---|---|---|---|
| frozen | 0.5792 | 1.0405 | reproduction |
| holes only | 0.5319 | 0.7597 | also changes selection in 2018, 2020, 2022-24 |
| tenor only | 0.5168 | 0.9470 | 19 auctions relabelled, 5 test auctions dropped |
| releases only | 0.5373 | 1.0720 | 31 events moved |
| **full** | **0.4163** (t 1.14, placebo pct 92.0) | **0.8604** (t 2.23, placebo pct 99.5) | 2025-26 (record only) 1.1989 (t 1.64) |

Full by year 2019-24: 1.32, 2.55, 0.50, 0.49, 0.55, 0.57. Without month-end: 0.25 / 0.98 / 1.15.

**Decision.** 0.86 >= 0.70 and 99.5 >= 95: CLOCKWF-1's headline and status stand by the pre-registered
rule. Claude records the repaired figures in FINAL.md and on the signal page as the honest
design-period numbers (0.42 / 0.86 / 1.20), and BOOK-3 will use the repaired calendars and tenor
rule. Build rulings that the card did not fix (W2 on a hole day invalid; the USD 1bn floor applied to
TIPS and FRNs; release times kept at 10:00) were made independently and identically by both builds.
