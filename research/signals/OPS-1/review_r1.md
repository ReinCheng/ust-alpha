# OPS-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`, finished 01:04) and Codex
(`codex/`, dispatched 02:40 after README Amendment 1 of 01:05), from
`research/briefs/signal_ops1_study.md`. Study level L1. Grok and Antigravity are pending in
`research/signals/pending_studies.toml`.

## The two studies trade the same 984 pairs

| | Codex | Claude |
|---|---|---|
| H1 development: pairs / days with a pair | 532 / 515 | 532 / 515 |
| H1 development: gross / net bp per pair | +0.268 / **+0.185** | +0.268 / **+0.185** |
| H1 development: net bp per day; NW t [days in the series] | +0.129; **3.65** [764] | +0.191; **3.61** [515] |
| H1 validation: pairs / days with a pair | 452 / 368 | 452 / 368 |
| H1 validation: gross / net bp per pair | +0.199 / **+0.115** | +0.199 / **+0.115** |
| H1 validation: net bp per day; NW t [days in the series] | +0.129; **1.67** [405] | +0.142; **1.76** [368] |
| Stress `tick-v1`, net bp per pair, development / validation | −0.104 / −0.150 | −0.104 (t −2.1) / −0.150 (t −2.2) |
| Benchmark (b): H1 − matched days, development (t) [pairs matched] | +0.207 (2.34) [370] | +0.207 (2.34) [370] |
| Benchmark (b), validation (t) [pairs matched] | +0.126 (1.20) [299] | +0.126 (1.20) [299] |
| Validation without 2020-03-12..04-30, net per pair (t) | +0.080 (1.17) | +0.080 (1.18) |
| Leave-one-year-out t, development / validation | 3.07..3.66 / 0.30..2.00 | 3.08..3.62 / 0.32..2.11 |
| Deflated Sharpe, H1 development | 0.58 (H1 + 6 secondaries) | 0.80 (7 rules) |
| Kill criteria 1, 2, 3 | pass, pass, pass | pass, pass, pass |

**Is the agreement genuine?** Yes, as an implementation check. Matching Claude's `pairs_table` to
Codex's daily positions: the same 984 (date, purchased future, hedge, direction) tuples, none in one
list only, and the daily gross agrees on all 883 traded days to 0.0001 bp (Claude rounds to four
decimals). The operation accounting is the same (1,592 rows = 935 mapped + 657 excluded, incl. 288
covering no deliverable and 92 March-April 2020 rows with no unpurchased hedge). The two scripts
are independent: four generic lines in common out of about 440 and 550, different helpers (Codex
uses the skill toolkit `qar.py`), different statistics code. Two limits on what this agreement
proves:

- **Common-mode inputs.** Both read the same frozen extract and the same registration: fixed
  durations for the hedge ratio, the shortest-deliverable sector proxy, the extract's `is_front`, the
  operation table. Any error there is shared and invisible to a comparison. Grok and Antigravity,
  reading the same extract and brief, will share them too; only the buyback holdout uses new prices.
- **Not fully blind on one convention.** Amendment 1 (written after Claude's study, before Codex's
  dispatch) fixed the sign typo in definition 7 and said Claude had used that reading, and labelled
  secondary 4 a non-tradable diagnostic. No number was disclosed and the sign is the only reading
  consistent with the mechanism, so this does not weaken the match; it is recorded.

**Where they differ.**

- **Daily series (the NW t).** Section 3 asks for the NW t "on the daily series of operation days".
  Codex keeps every eligible operation day, scoring 249 development and 37 validation days with no
  tradable pair as zero (764 and 405 days; lag 6 and 5); Claude uses days with at least one pair
  (515 and 368; lag 5). Codex's reading is the more literal. Both pass kill criterion 1 (t 3.65 and
  3.61); the decision metric, net per pair, is identical. The L2 brief should fix the reading.
- **Secondaries.** Claude reports net per day, Codex net per pair; S1 (outright) t 4.82 and 4.78,
  S2 (08:44 entry) 2.12 and 2.12, S3 (give-back) 2.06 and 2.06, S5 (MBS) −1.14 and −1.14, S6
  (purchases only) 4.03 and 4.12. S4 (size by par accepted) differs by construction: Claude
  normalises by the median of operations covering any future (495 days, t 2.37), Codex by the same
  future (237 pairs with enough history, t 6.16). S4 uses par accepted, published after the close,
  so it is a diagnostic in both (Amendment 1), not a candidate rule.
- **Overnight / intraday split.** Claude uses the 15-minute fallback for the 08:59 mark (all pairs:
  0.141 / 0.128 bp gross in development); Codex requires the exact bar (519 pairs: 0.146 / 0.131).
  Same picture: about half the edge is in place by 09:00.
- Exit fallbacks: 6 F exits (Claude) against 8 pairs (Codex), counted differently; returns agree.
- Deflated Sharpe: Codex's trial set includes S4 (t 6.16), which raises the hurdle; neither is
  above 0.95.

## Critique

Both studies follow definitions 1-8 and the windows; both corrupt every close after each exit and
every par amount (keeping its side of USD 100 million) and show unchanged pairs and returns. No
look-ahead in prices. Points that remain:

1. **Schedule timing (look-ahead in the event list).** Entry is 15:00 on the session before the
   operation, so the rule assumes the operation was known then. The extract has operation results,
   not schedule vintages with release times. In March-April 2020 the Desk announced day by day
   (section 6); the diagnostic without 2020-03-12..04-30 keeps validation positive (+0.080 per pair)
   but at t 1.17-1.18. Outside 2020, a schedule released at or after 15:00 the day before the first
   operation of a period would also be a look-ahead; neither study could check it.
2. **The USD 100 million filter and S4 use par accepted** (known after the close); Claude shows the
   H1 pair list is unchanged when amounts are scrambled within their side of the threshold, so H1 is
   not driven by it. Eight 2016-17 test-size operations (USD 200-400 million) pass the filter
   (6 pairs, immaterial).
3. **Front choice.** Both legs use the contract that is front on day d, chosen by the previous
   session's full volume (after the 15:00 entry): a leg switched on 9 development and 9 validation
   pairs (Codex). Project convention (`PROCESS.md` 2b); low risk, but the L2 studies should report H1
   without those 18 pairs.
4. **Concentration in UB.** UB pairs (almost all against ZB) carry 72% of development and 67% of
   validation net P&L (Codex). The pair is built with fixed durations (UB 18.5, ZB 13.5); Claude's
   wider benchmark (every non-operation session within ±30 days: −0.026 bp per pair) argues against a
   duration-mismatch drift, but a CTD-duration hedge was not tested.
5. **Validation is thin.** Year by year: 2019 −0.33, 2020 +0.08, 2021 +0.24, 2022 −0.01 bp per pair;
   leaving 2021 out drops the t to 0.30-0.32; benchmark (b) is not beaten significantly (t 1.20).
6. **Costs.** The net exists only at the desk cost: at `tick-v1` both windows lose (t about −2). The
   exit is at the operation's close, when results are published; `desk-v1` is fitted on ordinary
   fills, so the desk net is an upper bound. The stress is not a kill criterion in this registration,
   so it does not cap the verdict, but it must be reported at every later stage.
7. Claude computed the SUP-1 diagnostic from SUP-1's published `results.json` (not in the extract;
   correlation −0.50 over months); Codex reported it unavailable. Diagnostic only.
8. Sales are untested in effect (15 development pairs, −0.34 bp; none in validation).

## Kill criteria (both studies, `desk-v1`, USD 3k DV01 per order)

1. **Development** (mean net per pair ≤ 0 or NW t of the daily net < 1.5 → reject): +0.185 bp, t 3.65
   (Codex) / 3.61 (Claude). **Pass.**
2. **Validation** (mean net per pair ≤ 0 → reject): +0.115 bp (t 1.67 / 1.76). **Pass.**
3. **Benchmark** (H1 must exceed (b) in development, else at most watch): +0.207 bp, t 2.34. **Pass**;
   no cap from this criterion.
4. **L1 → L2**: criteria 1-2 pass, so Grok and Antigravity study it blind, then one buyback holdout run.

## What it teaches

- The first official-flow result in the library: on Fed coupon-purchase days the future in the
  purchased sector richens against its unpurchased neighbour from 15:00 the day before to the
  operation's close, by about 0.27 bp gross (about 8% of D'Amico and King's 3.5 bp security-level
  effect, near the tenth the registration set as the floor). It does not appear on nearby
  non-operation days.
- Against section 6's expectation, about half of it is in place overnight, before 09:00.
- It is small: below one tick, alive only at the desk cost, and validation rests on 2021.

## What the next stage requires

1. **Brief update before dispatch** (wording only, no rule change, recorded as an amendment):
   the daily series includes every eligible operation day (flat days as zero), the Amendment 1 sign,
   S4's normaliser, the 08:59 mark fallback; report H1 without the 18 front-switch pairs and without
   2020-03-12..04-30.
2. **L2 studies:** Grok and Antigravity, blind, from the same brief and extract
   (`pending_studies.toml`).
3. **Holdout (Claude, once, after both L2 studies):** the buyback rule declared in the README
   (section 2) and `configs/holdouts.toml` `[ops1]`: every Treasury nominal coupon buyback
   ("Liquidity Support" and "Cash Management", par accepted > 0) 2024-05-01..2026-11-20, the
   operation's `maturity_bucket` as the range, its close time as the exit, direction +1,
   definitions 2-8 otherwise unchanged; buybacks on auction days (AUC-1b's holdout footprint)
   reported separately; 2023-01..2024-04 is a gap. Plan and script committed before the run, the
   window claimed once with `holdout_once.py`, receipt in `HOLDOUT.md`. Gate: mean net ≤ 0 → reject;
   `validated` if NW t ≥ 1.0, else `watch`. The holdout tests a related flow (the Treasury buying
   older issues), not the same programme: a pass is transfer evidence, a failure does not refute the
   QE result alone.

## Privacy at intake

Codex's `results.json` listed, for each operation day, both the gross and the desk net
(`daily[].gross_bp` and `daily[].net_bp`); their difference is the day's desk cost, from which the
per-order cost at USD 3k could be backed out. Intake removed `net_bp` from every daily record
(`--strip-key '^net_bp$'`, 1,169 values); gross, positions and the `tick-v1` stress stay. Claude's
`pairs_table` carries gross and stress only (nothing removed). Aggregate means and t statistics are
the pre-registered statistics and stay. Tool caches left in Codex's folder (`.pytest-tmp`,
`.mypy-cache`, `.pytest-cache`, `.ruff-cache`, `.uv-cache`, `.validation-tmp`, `.coverage`; the cause of
its `GATE FAILED` line in `runs/ops1_r1.log`) were deleted before intake.

## Decision

Round 1 passes kill criteria 1-3 in both studies. Verdict **watch** until the holdout (thin
validation, negative tick stress, deflated Sharpe 0.58-0.80), use none, stage *in study*. Next:
the brief update, Grok and Antigravity (L2), then the buyback holdout once.
