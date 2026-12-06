# ONI-1 · Review of the L2 studies (Claude, 2026-12-06)

The two L2 studies of kill criterion 4 (`README.md` section 7; `PROCESS.md` sections 1, 2 and 2a):
Grok (`grok/`, run `grok-r1-20261205`, taken in today) and Antigravity (`gemini/`, run
`gemini-r1-20261206`). Both from `research/briefs/signal_oni1_study.md`, on the same extract as
round 1 (`data/studies/oni1`). Read beside `review_r1.md` and the Fable review
(`research/audit/fable_review_2026-12-05/ONI-1.md`, recommendation KEEP). Holdout not read by
anyone.

## Line by line against round 1

Desk cost `desk-v1`, USD 3k DV01 per order; per trade unless stated.

| | Claude r1 | Codex r1 | Grok L2 | Antigravity L2 |
|---|---|---|---|---|
| H1 development: trades | 387 | 387 | 387 | **386** |
| gross / net bp per trade | +0.219 / +0.164 | +0.219 / +0.164 | +0.219 / +0.164 | +0.216 / +0.162 |
| daily NW t (lag) [sessions in the series] | 2.18 (7) [1,944] | 2.17 (7) | 2.17 (7) [1,892] | 2.14 (7) [1,884] |
| annual Sharpe, daily net | 0.78 | 0.79 | 0.79 | 0.78 |
| H1 validation: trades | 173 | 173 | 173 | 173 |
| gross / net bp per trade | +0.264 / +0.209 | same | +0.264 / +0.209 | +0.264 / +0.209 |
| daily NW t [sessions] | 1.78 [1,033] | 1.78 | 1.78 [1,001] | 1.78 [999] |
| stress `tick-v1`, development / validation | −0.009 / +0.043 | −0.009 / +0.043 | −0.009 / +0.043 | −0.011 / +0.043 |
| long / short net, development | +0.276 (181) / +0.066 (206) | same | +0.276 (181) / +0.066 (206) | +0.271 (180) / +0.066 (206) |
| leave-one-year-out t, development | 1.34 .. 2.61 | | 1.33 .. 2.60 | 1.29 .. 2.57 |
| leave-one-year-out t, validation | 0.91 .. 2.55 | | 0.91 .. 2.56 | 0.91 .. 2.56 |
| best / worst trade, development | +4.13 / −6.95 | | +4.13 / −6.95 | +4.13 / −6.95 |
| price fade (b), dev / val net (t) | +0.116 (0.62) / +0.765 (2.43) | | same | same |
| H1 − (b), validation (t) | −0.050 (−1.33) | | −0.050 (−1.33) | −0.050 (−1.33) |
| always long (c), development net (t) | +0.049 (1.31) | | +0.049 (1.36) | +0.058 (1.54) |
| corr(RSV, afternoon move), dev / val | 0.54 / 0.49 | | 0.56 / 0.50 | 0.54 / 0.50 |
| share of H1 gross earned 02:00-03:00, dev | 30% | | 30% | 30% |
| S1 long only: net (t), Holm p | +0.276 (2.87), 0.012 | | +0.276 (2.87), 0.012 | +0.271 (2.81), 0.015 |
| S2 / S3 / S4 / S5 / S6 daily t | 0.29 / 0.27 / 1.62 / 1.26 / 2.10 | | 0.29 / 0.27 / 1.63 / 1.26 / 2.10 | 0.26 / 0.22 / 1.63 / 1.22 / 2.07 |
| deflated Sharpe, H1 development | 0.79 (9 trials) | | 0.78 (9) | 0.78 (7 trials; 9 trials 0.78) |
| kill 1 / 2 / 3 | pass / pass / watch cap | same | pass / pass / watch cap | pass / pass / watch cap |

**Grok reproduces round 1 to the third decimal on every line**, as the Fable review found when it
re-ran Grok's script (1,679 fields, no difference). The session counts in the daily series differ
by reading only (Claude scores half-days as zero sessions; Grok and Antigravity leave them out);
the decision metric, net per trade, is the same.

**Antigravity differs by exactly one development trade.** The signal of 2014-10-02 (z −1.40, long)
is traded by Claude, Codex and Grok (+1.13 bp net) and dropped by Antigravity as
`missing_next_session_vendor_gap`: the extract has no session row for 2014-10-03 (the vendor gap
listed in `configs/data_quality.csv`), but the overnight bars of that session's 18:30 entry and
02:59 exit exist. Definition 4 drops a trade only when a bar is missing beyond the 15-minute
fallback, so the other three readings are the registered one. Removing that trade from round 1
gives (0.164 × 387 − 1.135) / 386 = +0.162, Antigravity's number; S1, S5 and S6 move by the same
trade. Antigravity also drops scored sessions without entry or exit bars (7 in development) from
the series instead of listing them as zeros. No kill criterion moves.

Antigravity adds one independent diagnostic the Fable review asked the holdout to count: the yearly
standard deviation of the imbalance and the trigger count (0.061 and 20 triggers in 2022, against
0.069-0.103 and 21-68 in 2011-2021; `results.json`, `diagnostics.annual_rsv_dispersion`). It
confirms Fable finding 5 (the signal fires less often lately) from a blind study.

## Blindness

- **Antigravity: blind by construction.** Its worktree (`oni1-gemini`) was a sparse checkout that
  excluded `ONI-1/claude`, `codex`, `grok`, `review_r1.md`, `decision.json`, the intake manifests,
  `trials.jsonl`, `FINAL.md` and `HOLDOUT*` (the fix Fable finding 4 asked for). Other signals'
  folders were visible (SEAS-2 among them), as for every worker.
- **Grok: not blind by construction.** Its second and third dispatches (12-05 00:53 and 04:36) ran in
  a worktree at a commit that already held `claude/`, `codex/`, `review_r1.md` and `decision.json`.
  A search of its three run logs finds those names only in the prompt text, no read; its session
  accounting differs from both round-1 scripts. Taken as a genuine replication, with that caveat
  (Fable finding 4).

## Code and records

- Causality: both studies corrupt prices after 15:00 (flow after 16:00) and show unchanged positions
  (Grok: rebook; Antigravity: 10 probe dates, maximum difference 0.0). Ticks looked up by instrument
  id, symbol and date in both. Costs: two `desk-v1` orders; stress one tick + USD 2.50.
- **Antigravity's `REPORT.md` is missing.** The agent's last message says it was waiting on its
  final `study.py` run; the run finished (`results.json` and `trials.jsonl` at 08:08) but no report
  was written. Every number above, the kill criteria and the verdict (`watch`) are in its
  `results.json`. A short report from those outputs (no rerun) can be asked for; the review does not
  depend on it.
- **Antigravity's scratch files** (taken in as they were, through `intake_worker.py`; no report
  relies on them; `study.py` imports none): `_check_2020_and_fnd.py`, `_check_ambiguities.py`,
  `_check_sensitivities.py`, `_inspect.py`, `_inspect_deep.py`, `_inspect_details.py`,
  `_prototype.py`. Their lint findings (long lines, long functions) are listed as per-file ignores
  in `pyproject.toml`, not edited.
- `gemini/study.py`: the runner's lint auto-fix (12-06 09:35) had already changed it after the run
  (for example `int(len(...))` to `len(...)`), so its SHA-256 differs from the `code_sha256` in
  `results.json`; at intake one line was re-wrapped by `ruff format` (abstract syntax tree unchanged).
  Both recorded in `intake_gemini.json` (`post_intake_changes`). Its remaining lint findings are
  per-file ignores, as for other worker scripts frozen after they ran.
- Grok's tool folders: none inside `grok/` (the `.grok/sandbox.toml` at the worktree root is out of
  scope and was not copied).
- **Privacy.** Grok's `daily.csv` carried a per-row `tick-v1` stress net, which reveals the entry
  price: the column was removed (26,378 rows; `intake_grok.json`, `redactions`, SHA-256 of the
  redacted file). Gross and desk net per row at USD 3k stay (public per `PROCESS.md` section 8).
  Antigravity's `results.json` has no per-row price or stress (best and worst trades carry gross
  and net only).
- Trials: 54 Grok and 54 Antigravity records appended to `trials.jsonl` (156 in all).

## L2 outcome

Four independent implementations, two of them blind by construction, agree: H1 passes kill
criteria 1 and 2 at the desk cost, and kill criterion 3 caps it at **watch** (development stress
−0.009, or −0.011 in Antigravity's reading). Under kill criterion 4 ONI-1 goes to its one holdout
run by Claude (`[oni1]`, 2023-01-01..2026-11-20, unread). Stage *holdout*, verdict *watch*, use
*none*. No round 2 on signal variants (Fable section 4: H1 stays the decision rule; S1 is H1's long
half plus the overnight drift and is not frozen as a follow-up).

### What `HOLDOUT.md` must contain before the run (not written here)

From the Fable review section 4 and `cost_overnight/REPORT.md`:

1. The decision lines unchanged: mean net ≤ 0 at `desk-v1` rejects; otherwise `watch` by the
   kill-3 cap (`validated` cannot be reached while kill 3 binds); the gate, cost ID and USD 3k
   decision size stated.
2. **Stage 1, flow only, before any price is joined:** the number of signals and the yearly
   standard deviation of the imbalance in 2023-2026, the power they imply, and the stop rule
   (fewer than about 60 signals: close without reading prices), written into the file before
   stage 2.
3. Reported beside the decision line, all declared in advance: gross and its NW t; net at
   `tick-v1`; net at full crossing on both orders (0.223 bp a side at the one-tick spread, the stress
   line from `cost_overnight/REPORT.md`) and with one side crossed; the slope of the overnight return
   on z over all scored sessions; each side against the window's own unconditional overnight
   return; entry 30 and 60 minutes later; by year.
4. The overnight cost reading fixed before the run: per the desk's confirmation (note of 12-06 in
   `cost_overnight/REPORT.md`), `desk-v1` stands as the overnight decision cost; the one-tick
   spread and displayed depth at 18:30 (98% of seconds cover a 3k order) are the evidence. Record
   the 2025-12..2026-11 top-of-book read as prior exposure in `configs/holdouts.toml` `[oni1]`
   (prices in the footprint read for cost, unconditional on the signal).
5. For 2025-12 onward (the quotes held): the same trades filled from real quotes, marketable and
   resting.
6. The price-fade benchmark and the joint flow-and-price regression, labelled a reused read for the
   SEAS-2 reopen-reversal lead; and the dated amendment Fable asks for (prior exposure completed
   with SEAS-2 round 2; ONI-1, its price fade and the SEAS-2 lead declared one family whose
   2023-2026 conditional overnight ZN footprint is spent by this run).
7. LIQ-1's rows as post-rejection reports only (Amendment 2), desk and crossed-spread lines.
8. The use rule fixed before the run: `use` stays *none* and no dollar figure enters
   `CONCLUSIONS.md` or COMBO-1 unless the holdout gross exceeds the overnight cost; a positive
   holdout at the desk cost only gives *watch* with use *forward watch* (shadow-traded with real
   quotes); a holdout gross at or below the cost closes it.
9. The script committed first, the window claimed once with `holdout_once.py`, the receipt recorded.
