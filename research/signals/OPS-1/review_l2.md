# OPS-1 · Review of the L2 studies (Claude, 2026-12-06; Grok, then Antigravity)

The first of the two L2 studies of kill criterion 4 (`README.md` section 7; `PROCESS.md` sections 2
and 2a): Grok (`grok/`, run `grok-r1-20261206`, taken in today), from
`research/briefs/signal_ops1_study.md` with README Amendments 1-3, on the round-1 extract
(`data/studies/ops1`). Antigravity's study (`gemini/`) was taken in later the same day: its section
and the L2 conclusion are at the end of this file. Read beside `review_r1.md` and the Fable review
(`research/audit/fable_review_2026-12-05/OPS-1.md`, recommendation KEEP). Buyback holdout not read.

## Line by line against round 1

Desk cost `desk-v1`, USD 3k DV01 per leg (four orders a pair); NW t on all eligible operation days,
flat days as zero (Amendment 2; Claude's round-1 t on days with a pair in brackets).

| | Claude r1 | Codex r1 | Grok L2 |
|---|---|---|---|
| H1 development: pairs / days with a pair / eligible days | 532 / 515 / [515] | 532 / 515 / 764 | 532 / 515 / 764 |
| gross / net bp per pair | +0.268 / +0.185 | +0.268 / +0.185 | +0.268 / +0.185 |
| daily NW t (lag) | [3.61] | 3.65 (6) | 3.65 (6) |
| H1 validation: pairs / days / eligible days | 452 / 368 / [368] | 452 / 368 / 405 | 452 / 368 / 405 |
| gross / net bp per pair | +0.199 / +0.115 | +0.199 / +0.115 | +0.199 / +0.115 |
| daily NW t (lag) | [1.76] | 1.67 (5) | 1.67 (5) |
| stress `tick-v1` net per pair, dev / val | −0.104 / −0.150 | −0.104 / −0.150 | −0.104 / −0.150 (daily t −2.09 / −2.33) |
| benchmark (b): H1 − matched days, dev (t) [pairs] | +0.207 (2.34) [370] | +0.207 (2.34) [370] | +0.207 (2.33; 2.34 on matched days) [370] |
| benchmark (b), validation (t) [pairs] | +0.126 (1.20) [299] | same | +0.126 (1.17) [299] |
| validation without 2020-03-12..04-30, net (t) | +0.080 (1.18) | +0.080 (1.17) | +0.080 (1.17) |
| leave-one-year-out t, dev / val | 3.08..3.62 / 0.32..2.11 | 3.07..3.66 / 0.30..2.00 | 3.07..3.66 / 0.30..2.00 |
| overnight / intraday gross, development | 0.141 / 0.128 | 0.146 / 0.131 (519 pairs) | 0.141 / 0.128 |
| S1 outright, daily t | 4.82 | 4.78 | 4.78 (+0.715 net per pair) |
| S2 08:44 entry / S3 give-back, t | 2.12 / 2.06 | 2.12 / 2.06 | 2.12 / 2.06 |
| S4 size by par (diagnostic), t | 2.37 (any future) | 6.16 (same future, 237 pairs) | 2.38 (same future, ≥ 10 earlier, 480 pairs) |
| S5 MBS / S6 purchases only, t | −1.14 / 4.03 | −1.14 / 4.12 | −1.14 / 4.09 |
| deflated Sharpe, H1 development | 0.80 (7 rules) | 0.58 | 0.82 (7, observed dispersion) / 0.97 (null) |
| operation accounting | 1,592 = 935 + 657 | same | 1,592 = 935 + 657 |
| kill 1 / 2 / 3 | pass / pass / pass | pass / pass / pass | pass / pass / pass |

**Grok reproduces round 1 on every decision line** (the same pairs, gross, net, stress, matched-day
excess and accounting). Differences are readings, all disclosed in its report:

- S4 follows Amendment 2's normaliser (same future, at least 10 earlier operations, clip kept):
  480 pairs, t 2.38, between the two round-1 constructions. S4 stays a diagnostic.
- Front-switch pairs: 23 under Grok's definition (traded contract not front on the entry session)
  against round 1's 18. Without them: development +0.166 (t 3.25), validation +0.130 (t 1.97).
  The rolls are not the result.
- The SUP-1 correlation is left blank (no supply table in the extract), as Codex did.

## Amendment 3 reports (new in L2)

1. **By purchased future.** UB: development 278 pairs, +0.254 net (t 6.65); validation 129 pairs,
   +0.271 (t 3.11). The other 254 development pairs: +0.109. Validation is spread more widely: ZF
   +0.393 (t 2.94, 60 pairs) is the strongest, ZB −0.290 (t −1.77), ZN −0.097. This is Fable's
   finding 3 recomputed independently (Fable, UB hedged with ZB only: +0.233, t 6.3, 272 pairs;
   +0.288, t 4.1, 121 pairs; Grok's UB row also holds 6 and 8 UB pairs with another hedge).
2. **Same pairs on other-sector purchase days (control).** Gross −0.040 bp in development and
   −0.010 in validation (net −0.125, t −3.07; −0.093, t −2.31; templates reused across days, so not an
   independent test). Agrees with Fable's control (−0.067 and −0.050 for UB/ZB at fixed clocks).
3. **Cumulative path around the close** (`grok/path_around_close.png`, all pairs): development
   0.141 at 08:59, **0.268 at the exit**, 0.202 thirty minutes later, 0.118 at the same day's 15:00,
   −0.019 at the next session's 15:00 (peak at the close, then given back). Validation 0.118,
   **0.199**, 0.189, 0.178, **0.179**: the level holds into the next afternoon. Fable's UB/ZB-only
   path gives back part of the validation peak (+0.43 at the close, +0.29 at 15:00, +0.16 next
   morning); the difference is the pair mix (all pairs against UB/ZB), to be settled in round 2.

## Blindness

**Not blind by construction.** Grok's worktree (`ops1-grok`, at 3d311ce) held `OPS-1/claude`,
`codex`, `review_r1.md` and `decision.json`, and the brief's Amendment 2 states round-1 readings
(764 / 405 days, the 18 front-switch pairs). A search of its four run logs finds those files named
only in the prompt, no read; its front-switch count (23) and S4 (480 pairs) differ from both
round-1 studies, which a copy would not do. Taken as a replication with that caveat. On a
deterministic rule on a shared extract its value is in the independent Amendment 3 reports, as
Fable said; the common-mode inputs (sector proxy, fixed durations, `is_front`, the operation table)
are shared by all studies and are not tested by any of them.

## Code and records

- Causality: every price after each exit corrupted, all 1,968 entry and exit marks unchanged; par
  accepted changed, H1 map unchanged. Costs: four `desk-v1` orders at each root's cost; stress one
  tick + USD 2.50 per contract on both legs, tick by instrument id, symbol and session.
- **Scratch files** (taken in as they were; the REPORT does not rely on them; `study.py` imports
  none): `_map_check.py`, `_new_main.py` (a replacement `main()` that `_splice_main.py` spliced into
  `study.py`; not runnable alone), `_schema.json`, `_schema_probe.py`, `_splice_main.py`,
  `_summarize.py`, `_tick_probe.py`, `probe.py`, `probe2.py`, `probe3.py`. Their lint findings
  (undefined names in the fragment, one long line, one `open`) are per-file ignores in
  `pyproject.toml`, not edited. `study.py` passes `ruff check` and `ruff format --check` as taken in.
- No tool folders inside `grok/` (`.grok/sandbox.toml` at the worktree root: out of scope, not copied).
- **Privacy.** `results.json` lists 984 pairs with gross, desk net, overnight and intraday gross;
  Grok left the per-pair stress out itself (it identifies the entry price). Gross and net at USD 3k
  are public (`PROCESS.md` section 8); nothing removed. No desk-table parameter is printed.
- Trials: 30 Grok records appended to `trials.jsonl` (64 in all).

## L2 outcome (so far)

Grok confirms round 1: kill criteria 1-3 pass; verdict **watch**, use none, stage *in study*.
Antigravity's L2 study is still running; it is taken in and added here before anything else
moves. Then, per Amendment 3 and the Fable review: **round 2 by Claude and Codex** (at most ten
variants declared before scoring, chosen on development only, validation as veto, `tick-v1`
beside every number: the long-end sleeve UB against ZB, risk-weighted H1, the close-to-next-15:00
fade), the chosen variant registered under its own ID before the buyback run, and H1 and that
variant scored in **one** holdout claim (`[ops1]`, Treasury buybacks 2024-05-01..2026-11-20), with
the power table and the meaning of each outcome written into `HOLDOUT.md` first. Whatever the
buybacks show, the long-end rule on Fed operations becomes a forward watch for the next Fed
coupon-purchase programme that covers 20-30 years.

---

# Antigravity's L2 study (Claude, 2026-12-06)

The second L2 study: Antigravity (`gemini/`, run `gemini-r1-20261206`, `gemini-4-neon-high`;
deliverables written 14:44-14:48 in `runs/20261206-143219-83453_ops1-r1-gemini`), from the same
brief, README Amendments 1-3 and extract. Its gate failed on lint only; Claude moved eight scratch
scripts (`_inspect*.py`, `_audit*.py`) out to `runs/ops1_gemini_scratch/` and added a file-level
`ruff: noqa` line to `study.py` (12-06 19:35-19:45) before intake. Taken in with
`scripts/intake_worker.py OPS-1 gemini … --strip-key '^net_stress_bp$'` (`intake_gemini.json`).
Buyback holdout not read.

## Four studies, line by line

Desk cost `desk-v1`, USD 3k DV01 per leg (four orders a pair); NW t on all eligible operation days,
flat days as zero (Amendment 2; Claude's round-1 t on days with a pair in brackets).

| | Claude r1 | Codex r1 | Grok L2 | Antigravity L2 |
|---|---|---|---|---|
| H1 development: pairs / days with a pair / eligible days | 532 / 515 / [515] | 532 / 515 / 764 | 532 / 515 / 764 | 532 / 515 / 764 |
| gross / net bp per pair | +0.268 / +0.185 | +0.268 / +0.185 | +0.268 / +0.185 | +0.268 / +0.185 |
| daily NW t (lag) | [3.61] | 3.65 (6) | 3.65 (6) | 3.65 (6) |
| H1 validation: pairs / days / eligible days | 452 / 368 / [368] | 452 / 368 / 405 | 452 / 368 / 405 | 452 / 368 / 405 |
| gross / net bp per pair | +0.199 / +0.115 | +0.199 / +0.115 | +0.199 / +0.115 | +0.199 / +0.115 |
| daily NW t (lag) | [1.76] | 1.67 (5) | 1.67 (5) | 1.67 (5) |
| stress `tick-v1` net per pair, dev / val | −0.104 / −0.150 | −0.104 / −0.150 | −0.104 / −0.150 | −0.104 / −0.150 (daily t −2.09 / −2.33) |
| benchmark (b): H1 − matched days, dev (t) [pairs] | +0.207 (2.34) [370] | +0.207 (2.34) [370] | +0.207 (2.33) [370] | +0.207 (2.33; 2.34 on 357 matched days) [370] |
| benchmark (b), validation (t) [pairs] | +0.126 (1.20) [299] | same | +0.126 (1.17) [299] | +0.126 (1.17; 1.20) [299] |
| validation without 2020-03-12..04-30, net (t) | +0.080 (1.18) | +0.080 (1.17) | +0.080 (1.17) | +0.080 (1.17), 397 pairs |
| leave-one-year-out t, dev / val | 3.08..3.62 / 0.32..2.11 | 3.07..3.66 / 0.30..2.00 | 3.07..3.66 / 0.30..2.00 | 3.07..3.66 / 0.30..2.00 |
| overnight / intraday gross, development | 0.141 / 0.128 | 0.146 / 0.131 (519 pairs) | 0.141 / 0.128 | 0.141 / 0.128 |
| UB bought: dev pairs, net (t) | (72% of net, Codex) | 72% of net | 278, +0.254 (6.65) | 278, +0.254 (6.65); 71.9% of net |
| UB bought: val pairs, net (t) | (67% of net) | 67% of net | 129, +0.271 (3.11) | 129, +0.271 (3.11); 67.1% of net |
| S1 outright, daily t | 4.82 | 4.78 | 4.78 | 4.78 (+0.715 net per pair) |
| S2 08:44 entry / S3 give-back, t | 2.12 / 2.06 | 2.12 / 2.06 | 2.12 / 2.06 | **2.20** (532 pairs) / 2.06 |
| S4 size by par (diagnostic), t | 2.37 (any future) | 6.16 (same future, 237 pairs) | 2.38 (480 pairs) | 2.38 (480 pairs) |
| S5 MBS / S6 purchases only, t | −1.14 / 4.03 | −1.14 / 4.12 | −1.14 / 4.09 | −1.14 / 4.12 |
| deflated Sharpe, H1 development | 0.80 (7 rules) | 0.58 | 0.82 / 0.97 | 0.81 (7 rules) |
| operation accounting | 1,592 = 935 + 657 | same | same | 1,592 = 1,028 mapped + 270 non-coupon + 6 small + 288 no future; 1,028 − 92 no hedge − 1 missing bar = 935 |
| kill 1 / 2 / 3 | pass / pass / pass | pass / pass / pass | pass / pass / pass | pass / pass / pass |

**Antigravity reproduces round 1 and Grok on every decision line.** Checked from its own rows, not
its report: `results.json` lists the 984 pairs; they are the same (date, purchased future, hedge,
direction) tuples as Claude's `pairs_table` and Grok's `pairs` (none in one list only), with the
same exit clocks; gross agrees with Grok to 5e-7 bp and with Claude to 5e-5 (Claude rounds to four
decimals), net with Grok to 5e-7. Recomputed from those rows with the eligible-day calendar of the
extract (coupon purchases and sales, par accepted ≥ USD 100 million): development 764 days, NW t
3.648 (lag 6); validation 405 days, t 1.669 (lag 5); the per-pair NW t 3.65 / 1.75. The report's
headline claims (dev +0.18 bp t 3.65, val +0.12 t 1.67, UB dev t 6.65, val t 3.11) all hold. The UB
t is on the series of UB days (one UB pair a day, so the same as per pair); on all 764 / 405
operation days with non-UB days as zero it is 6.39 / 2.96. UB against ZB only (the Fable cut):
272 pairs +0.233 (t 6.33) and 121 pairs +0.288 (t 4.06), Fable's 6.3 and 4.1.

`study.py` as taken in reproduces `results.json` and `trials.jsonl` exactly (Claude reran it on
the extract, 10 seconds; every value equal to 1e-9, all 30 trial records equal). Only the recorded
`code_sha256` (`839f45f6…`) differs from the file's hash (`6c42c460…`): the file was edited after
the 14:44 run (Antigravity's lint-fix attempt at 17:49 and Claude's `noqa` line), with no change
to any output.

### Differences and their causes

1. **S2 (08:44 entry): t 2.20 on 532 pairs against 2.12 on 521.** Eleven development pairs have no
   trade in the 08:44 bar; Antigravity takes the last bar of 08:30-08:44 (all eleven have one in
   08:41-08:43), the others drop them. The README gives no fallback for this mark; both readings
   are defensible. S2 is not a candidate rule.
2. **Intraday part as its own return.** Antigravity computes the intraday part as the simple
   return from the 08:59 mark to the exit; Claude and Grok take gross minus overnight. Single pairs
   differ by up to 0.042 bp; the means agree to four decimals (0.128 / 0.081) and the compounding
   residual is −0.0003 bp. Codex's 0.146 / 0.131 is its exact-bar rule (519 pairs), as in round 1.
3. **Front-switch pairs: both definitions.** 18 pairs flagged `rolled` on day d (Amendment 2's
   count) and 23 pairs entered on the second contract at the session before (Grok's definition;
   the same 23 tuples). Without the 18: development +0.164 (t 3.21), validation +0.108 (t 1.56).
   Without the 23: +0.166 (t 3.25) and +0.130 (t 1.97), Grok's numbers. The five extra pairs are
   2012-09-04 (two), 2019-12-02 and 2020-03-02 (two); the last is a four-day hold across the
   degraded 2020-02-27/28 sessions, validation's worst day (−6.61 bp).
4. **Path to the next session's 15:00.** Antigravity links day d's 15:00 to the next session's
   15:00 on the next session's front contract; Grok stays on the same contract and drops pairs
   without a mark. All pairs: development −0.005 against −0.019, validation +0.186 against +0.179.
   Every earlier landmark is equal to three decimals.
5. **Other-sector control by future.** Antigravity runs each purchased future's own template on
   days the Fed bought neither leg (one per day); Grok pools all templates over days (1,894 and
   4,690 pair-days). Both are about zero gross: UB/ZB −0.016 (dev, 179 days) and −0.057 (val, 169
   days), against Grok's pooled −0.040 / −0.010 and Fable's UB/ZB −0.067 / −0.050.
6. **Sharpe annualisation.** Operation days per calendar year (90.75 / 101.25): 1.16 / 0.82, against
   Grok's 1.24 / 1.02. Not a gate.
7. **SUP-1 diagnostic computed**, as Claude did, from SUP-1's public `results.json`: monthly
   position correlation −0.74 (dev) / −0.48 (val), P&L correlation about zero (−0.001 / +0.008).
   Claude's round-1 figure was −0.50 on a different position definition. Diagnostic only.
8. **Labels.** The report's verdict "PASS TO HOLDOUT" and "L2 blind replication complete" overstate:
   kill criteria 1-3 pass, the verdict stays watch under criterion 3's evidence and Amendment 3
   (round 2 first), and the study was not blind (below). Its explanation of the validation ZB loss
   (−0.290 bp, the May 2020 20-year relaunch in ZB's deliverable range) is a conjecture, not tested.

## Amendment 3 reports, now from two studies

1. **By purchased future.** Identical to Grok. New in Antigravity: **UB is the only future whose
   `tick-v1` stress net is positive in both windows** (+0.030 dev, +0.107 val per pair; ZF +0.069 in
   validation only). The long-end sleeve is the only one that clears a tick, barely.
2. **Other-sector control** (difference 5): UB/ZB earns nothing on other-sector purchase days in
   either window; ZF/ZN in validation −0.142 gross (t −1.93) on other days against +0.486 when ZF
   is bought.
3. **Path around the close, by sleeve** (gross bp; 08:59, close, close + 30 min, day d 15:00, next
   session 15:00):

   | | 08:59 | close | +30 min | day d 15:00 | next 15:00 |
   |---|---|---|---|---|---|
   | dev, all 532 | 0.141 | 0.268 | 0.204 | 0.118 | −0.005 |
   | dev, UB 278 | 0.226 | 0.332 | 0.279 | 0.186 | 0.032 |
   | val, all 452 | 0.118 | 0.199 | 0.190 | 0.178 | 0.186 |
   | val, UB 129 | 0.194 | 0.350 | 0.300 | 0.203 | 0.042 |

   This settles the open point in Grok's section: **the UB pair peaks at the close and gives the
   gain back by the next afternoon in both windows**, as Fable's UB/ZB path showed. The validation
   level that holds in the all-pairs path comes from the belly (ZF +0.559, TN +0.426 at the next
   session's 15:00), not from the long end. About two thirds of UB's gain is in place by 08:45
   (0.218 of 0.332 in development).

## Blindness

**Not blind by construction, by a gap in the sparse checkout.** The `ops1-gemini` worktree excluded
`OPS-1/claude`, `codex`, `grok`, `review_r1.md`, `decision.json`, the intake manifests,
`trials.jsonl`, `FINAL.md` and `HOLDOUT*`, but not **`review_l2.md`**: the worktree was moved to
`main` at b245a86 at 12:33, after the Grok intake (4e7ecc7, 10:00), so the successful 14:32 run
had this file, with every round-1 and Grok number, in its tree. The prompt told it not to read
other researchers' folders; the Antigravity log records the prompt, not tool calls, so a read can
be neither shown nor excluded. What argues for an independent implementation: 984 rows of pair
returns that a summary file cannot supply, a 2,200-line script with its own helpers, and its own
readings where the others differ (S2 fallback, intraday return, next-session roll, per-future
control). What may have been influenced is framing (reporting both the 18 and 23 front-switch
sets, the UB emphasis). Taken as a replication with that caveat, the same standing as Grok's.
**Fix for later dispatches:** add `research/signals/<ID>/review_*.md` to the sparse-checkout
exclusions (ai-fleet worktree setup).

## Code and records

- Causality (its own checks): every intraday bar after each exit corrupted, 984 pairs unchanged;
  all marks and bars after four cutoffs corrupted, earlier pairs unchanged; par accepted scaled on
  all 1,316 eligible operations, H1 unchanged, S4 changed; both legs on `front_id(d)` asserted.
- Costs: `desk-v1` at USD 3k for each root, four orders a pair; stress one tick (by instrument id,
  symbol and date, including the 2019 ZT tick change) plus USD 2.50 per contract, both legs.
- Data findings it adds: 2020-02-28 degraded (480 bars; the ZN/ZF pair dropped and listed);
  2014-10-03 has no bars (one MBS day dropped from S5); 257 pre-2016 TN rows in `rolls.parquet`
  belong to an earlier product (filtered); the 2016-17 test operations of USD 200-400 million pass
  the filter (6 pairs, as round 1 found).
- **Privacy at intake.** `results.json` listed the 984 pairs with gross, desk net, `tick-v1` net,
  overnight and intraday; `study.py` computes the stress cost from each leg's **entry price**
  (`tick / entry_price` plus the fee over the contract's price value), so gross minus `net_stress_bp`
  backs out a price level per pair. Intake removed **`h1_pairs[].net_stress_bp` (984 values)**;
  nothing else. Kept: per-pair gross, desk net (constant per root pair at USD 3k, as in Grok's
  intake), overnight and intraday returns; all aggregate statistics, including stress means by year,
  future and control (some groups hold 2-3 pairs or 2 days: averages over four to six legs, which
  identify no single price). No price, mark, desk-table parameter or local path is in the four files.
  The same per-row stress exists in files taken in earlier: Claude's
  `claude/results.json` `pairs_table[].stress_net_bp` (984) and Codex's `daily[].stress_net_bp`
  (1,169 days), next to per-row gross. Flagged for Claude's decision, not changed here.
- Trials: 30 Antigravity records appended to `trials.jsonl` (94 in all).

## L2 conclusion

Four implementations (two round-1, two L2; none blind by construction for L2, see the two
blindness notes) trade the same 984 pairs and agree on every decision number: kill criteria 1-3
pass at `desk-v1` (development +0.185 bp a pair, t 3.65; validation +0.115, t 1.67; +0.207 over
matched days, t 2.33). **The watch verdict stands**: `tick-v1` is negative in both windows (t about
−2.1 and −2.3), validation is t 1.17 without March-April 2020 and about 0.3 without 2021, deflated
Sharpe 0.58-0.82, and two thirds or more of the net is UB against ZB, a pair that peaks at the
close and is flat by the next afternoon in both windows. Use none; stage *in study*; L2 is
complete. Next is round 2 (Amendment 3), then one buyback holdout run with H1 and the chosen
variant.

## Round 2 under Amendment 3: what to declare

From the four studies' section (e) proposals. At most ten variants, declared and committed before
any is scored, scored on development only (2010-08..2018-12); validation can only veto (net per
pair ≤ 0 → out); `tick-v1` and the per-future split beside every number; every variant logged and
counted with the seven round-1 rules in the deflated Sharpe. H1 is not changed and runs in the
holdout as registered.

| # | variant | source |
|---|---|---|
| R1 | **Long end**: H1 restricted to purchased F = UB (H1's hedge rule; ZB on 272 of 278 development pairs) | Amendment 3; Antigravity (e)1; Grok, Fable |
| R2 | **Long end, duration hedge**: R1 with the hedge ratio from a duration known at entry (modified duration of a par bond at each leg's sector maturity S_F(d) on the extract's GSW curve) instead of the fixed 18.5 / 13.5 | Claude (e)1; Codex (deliverable maturity) |
| R3 | **Long end with the give-back**: R1, then at the close reverse to short the pair until day d's 15:00 mark (eight `desk-v1` orders) | Amendment 3; Antigravity (e)3; S3 |
| R4 | **Risk-weighted H1**: each pair sized by inverse trailing volatility (SD of the pair's 15:00-to-15:00 return over the 60 sessions before entry, normalised so the median pair is one unit, clipped to 0.25-2 units; 4·w orders) | Amendment 3; Antigravity (e)4 |
| R5 | **Risk-weighted with the give-back**: R4 plus R3's reversal leg on every pair | Amendment 3 |
| R6 | **Low tick cost**: H1 without pairs that have a ZT leg (ZT's tick is the largest against its duration; development `tick-v1` net −0.62 bp a ZT pair) | Claude (e)4 |
| R7 | **H1, entry conventions repaired**: contract chosen on the entry session and held to the exit (Codex), and no entry when the session before is not the previous exchange session (vendor gap; Antigravity (e)5) | Codex; Antigravity (e)5 |

Seven variants; three slots stay unused (fewer trials, lower hurdle). R1-R5 are the three
directions Amendment 3 names; R6 and R7 are a cost subset and a convention repair of H1, kept
because both were proposed in round 1 before the L2 results. **Selection rule, declared
with the list:** the variant with the highest development daily NW t of desk net (all eligible
operation days, flat days as zero) among those with development `tick-v1` net per pair > 0; if
none clears the stress, the highest t, labelled desk-cost-only. Purchases only is automatic in the
holdout (every buyback is a purchase), so S6 is not a variant.

**Not in round 2** (each needs data not in the extract or a new registration): entry at the
schedule's announcement and schedule vintages (Codex, Claude (e)3); S4 sized by the announced
maximum (Claude (e)2); a sector map by the CTD's maturity, which changes the event set (Claude
(e)3); a paired quote replay of costs (Codex); an earlier exit inside the window (Grok); a belly
ZF/ZN sleeve, whose strength is seen in validation only (development t 1.24), so choosing it now
would use validation (a follow-up registration with NY Fed SR 1183 as the prior, labelled
validation-seen). Before the holdout, `HOLDOUT.md` counts the buybacks whose range covers UB's
sector (operation rows only, no prices) and states the power for R1-R3 and H1.

## Red team (Grok, 2026-12-06; `grok_redteam/redteam.md`)

First red team under the revised PROCESS (section 3). It attacked the shared assumptions, not the
estimate; all four studies share one sector map, one fixed duration table and one operation file.

- **Concentration.** Validation's +0.115 is +0.028 without 2021, which carries 86% of validation
  net. The red team's "without the five best days" t (1.08 development, 0.24 validation) was a
  computation error: `checks.py` (`concentration`) removed the days from a series sorted by value,
  so the Newey-West t ran on a sorted series. In time order it is **2.72** development and **0.58**
  validation (round 2, Claude; the means agree). Both written kills still pass.
- **The hedge sits inside the purchase.** In validation the median hedge future has 50% of its
  basket inside the day's purchase range (UB/ZB). Replacing such hedges with the nearest future
  under 10% overlap raises the mean: +0.295 development, +0.252 validation. The edge is not made by
  the dirty hedge; a clean-hedge rule is the first round-2 candidate.
- **Level exposure is small** (beta 0.07 on the 10-year move; the residual mean exceeds the raw).
- **Timing**: more than half the gross accrues overnight; the intraday slice alone is about zero
  after cost in validation.
- No data errors found that would fake the t; rolls, holidays and overlap with live sleeves do not
  produce the mean.

Round 2 (Amendment 3 candidates) must report the five-day and leave-one-year deletions next to the
registered gates, and should test the clean-hedge rule above as one of its declared variants.

## Round 2 result (Claude, 2026-12-06; `claude_r2/REPORT.md`)

Under Amendment 4 the selection rule chooses **R1, the long end** (H1 on days UB is the purchased
future; the hedge is ZB on 272 of 278 pairs): development +0.254 bp a pair net (daily t 6.39;
`tick-v1` +0.030, t 0.77), validation +0.271 (t 2.96). Without the five best development days t
5.86; leave-one-year-out 4.88-6.45; two thirds of the gross accrues overnight, before the operation
opens. R2 and R8 also clear the tick stress but rank lower; R3, R4, R6, R7 fail it; R5 is vetoed by
validation (-0.001). H1 reproduces round 1 exactly. Caveats written by the study: R1 is
validation-seen (the UB split was reported on both windows before Amendment 3), it is narrow (about
33 trades a year in purchase years) and clears the tick stress by little. Noted, not a variant: UB
with a clean hedge earns +0.472 desk, +0.239 tick in development (needs its own registration).

Next: Codex round 2 on the same list (Amendment 3 names Claude and Codex), then a blind replication
of R1 by an agent that wrote no round-2 code, then the buyback holdout (H1 and R1, one run).

## Round 2 result (Codex, 2026-12-07; `codex_r2/REPORT.md`)

Codex's own code chooses **R1** by the same rule with the same numbers: development +0.2543 bp a
pair net (daily t 6.39, 278 pairs, 272 UB/ZB; `tick-v1` +0.0298, t 0.77), validation +0.2715
(t 2.96); without the five best days t 5.86, leave-one-year-out 4.88-6.45, 68% of the gross
overnight. Every rule's development table matches Claude's to the fourth decimal except R5's
validation (+0.005, t 0.08, against Claude's -0.001), which is vetoed either way. Deflated Sharpe
probability over 15 distinct rules: 0.9994. Caveat stated by Codex: its reads were broader than the
brief and showed Claude's round-2 summary, so the agreement is an independent recomputation, not a
blind choice.

Next: a blind replication of R1 by an agent that wrote no round-2 code and has not read either
round-2 report, then `HOLDOUT.md` (power table and outcome meanings, committed first), then one
buyback holdout run with H1 and R1.

## Blind replication of R1 (Antigravity, 2026-12-07; `agy_rep/REPORT.md`)

Antigravity rebuilt H1 and R1 from the README and amendments alone, in a worktree without the other
studies, reviews or `in_study.toml` (the gate's only failure, `test_causal_map`, is that missing
file; its own 7 tests pass in the main repository). Every number matches round 2: R1 development
+0.2543 bp net per pair (daily NW t 6.39; tick-v1 +0.030), validation +0.2715 (t 2.96), 278 and 129
pairs; H1 development +0.185 (t 3.65), validation +0.116 (t 1.67). It accounts for all 1,592 rows
of the operations file, and corrupting every post-exit bar changes no result (984 pairs). Its own
notes: with the 08:59 cut (Amendment 2) 68% of R1 development gross is overnight, against 57% at
08:20; validation without its five best days keeps +0.050 per day. R1 is replicated: the next step
is `HOLDOUT.md` for the buyback holdout (H1 and R1 as registered), committed before the one run.
