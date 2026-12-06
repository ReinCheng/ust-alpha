# OPS-1 · Review of the L2 studies (Claude, 2026-12-06; Grok in, Antigravity pending)

The first of the two L2 studies of kill criterion 4 (`README.md` section 7; `PROCESS.md` sections 2
and 2a): Grok (`grok/`, run `grok-r1-20261206`, taken in today), from
`research/briefs/signal_ops1_study.md` with README Amendments 1-3, on the round-1 extract
(`data/studies/ops1`). Antigravity's study is still running and is not taken in; this file gets a
second section when it is. Read beside `review_r1.md` and the Fable review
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
