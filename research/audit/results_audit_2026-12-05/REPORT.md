# Results audit, 2026-12-05 (independent referee: Claude sub-agent; saved by the orchestrator)

Scope: every published result as of HEAD `759bff4`. The referee edited no file and committed nothing
(its environment refused report files, so the orchestrator saved this text verbatim in substance).
Desk cost parameters were not read. Numbers are at USD 3k DV01 per order or at `tick-v1`. Issue
table: `issues.csv`. Counts: **2 critical, 10 major, 16 minor.**

## Method
1. Read `AGENTS.md`, `PROCESS.md`, `CONCLUSIONS.md`, `registry.toml`, `in_study.toml`, `trials.csv`;
   per signal the README (kill criteria, amendments), review_r1, FINAL, HOLDOUT, decision.json,
   holdout and desk-view JSONs, worker REPORT and results; EN and ZH pages, `findings.md`,
   peer-review STATUS and referee reports; COMBO-1 (claude REPORT and book.json, codex REPLAY,
   SIZED, FORWARD).
2. Cross-checked each headline (mean, t, n, USD, Sharpe) across results, review, decision, FINAL,
   registry or in_study, trials, EN and ZH, and applied each kill rule to the numbers.
3. Arithmetic: USD = bp × 3,000; price bps ÷ duration = yield bp; annual Sharpe ≈ t/√years; trade
   counts against the calendar.
4. Git: README first commit against first results commit; holdout plan against holdout result; cited
   hashes against the current history; amendment and convention dates against the results they
   decide.
5. Re-runs (scripts copied to a scratch folder): ONI-1 Claude (1,139 fields), COI-1 (3,448), HLW-1
   (549), ANN-1 (902): zero differences. ONI-1's code is causal.
6. Every decimal in `website_zh` appears in the matching EN page.

## Overall judgement
Arithmetic and reproducibility are sound; the six holdouts were each run after their plan was
committed; no study was promoted against its rules. The problems are two wrong or superseded
published numbers (C1, C2), verdicts or holdout spends resting on rules read or written after
results were seen (M1-M3), and summaries that mix cost bases, keep superseded claims or overstate
independence (M4-M6). FOMC-1's `validated` follows its frozen gate, but t ≥ 1.0 is weak evidence
across six holdout runs.

## Critical
- **C1. SEAS-1b holdout re-scored after the single run, with under-charged cost.**
  `SEAS-1/HOLDOUT.md:46-48`: rerun 2026-12-03 (7e54956) charged orders of 0-6k DV01 the 3k cost ×
  weight; per-order cost in bp rises with size, so weight-2 orders are under-charged and the
  decision size is no longer 3k per order. Restated −0.034 (t −1.62) is published; the original
  −0.037 (t −1.76) stays in `trials.csv:45`. Verdict (rejected) unchanged. Fix: original run is
  the result of record; label the restatement.
- **C2. OFI-1b concentration misstated.** `OFI-1/FINAL.md:23-24` says the largest day is "a
  quarter" of the holdout total: 8.41 / 19.88 bp = 42% (the page says 42%). Fix: 42%.

## Major
- **M1. AUC-1 `watch` although kill 2 fired.** Validation −0.094 (`FINAL.md:31-33`) triggers kill 2
  (`README.md:129`); the `watch` clause (`README.md:136`) covers kill 1 only; AUC-1b holdout gross
  +0.028 (t 0.12), auction minus control −0.167. Fix: rejected as a trade, development existence
  result as a note (or a dated amendment explaining why kill 2 does not apply).
- **M2. SEAS-2 holdout spent on SEAS-2c**, a new contract and window mined from the trial ledger after
  validation (Amendment 2, `README.md:119-150`), against Amendment 1 (`:117`) and `PROCESS.md:61-62`;
  `FINAL.md:45-46` (a Grok pass reopens the holdout) contradicts `:70`. Fix: SEAS-2c its own
  follow-up ID; family holdout spent; Grok judged on a forward window.
- **M3. ANN-1 gate decided by a convention added after results.** Codex t 1.54 vs Claude t 1.30, the
  whole difference being 2013-07-05 (`review_r1.md:16-29`); the registered text (`README.md:35-39`:
  an event without both marks is dropped) supports Codex; C1 entered the brief in bf41bbc after both
  results. Only one dropped payroll is in development ("two" in `in_study.toml:153-154`). Fix: dated
  amendment; the literal reading passes by 0.04; fix the reading before Grok and Antigravity.
- **M4. Mixed cost bases** in `CONCLUSIONS.md:5-7,14-15` and `findings.md:39`: the FOMC-1 row is the
  `tick-v1` figure (desk: 22.5 pbps, t 1.29); EOM-1 shows the desk t 1.07 beside `watch`, the
  decision-cost figure being +0.94 bp, t 0.88. Fix: decision-cost figures with the desk view beside.
- **M5. "Different days, nearly uncorrelated" is wrong** (`CONCLUSIONS.md:45-46`, `findings.md:72`):
  FOMC meetings inside the EOM window 25/69 development, 12/31 validation, 13/31 holdout; about 97% of
  FOMC validation profit from those; correlation +0.34 on shared sessions.
- **M6. COMBO-1 delay claim superseded**: `claude/REPORT.md:59,78-79` (455 → 473) vs
  `codex/REPLAY.md` (447 → 423). Mark superseded.
- **M7. Pre-registration order not auditable**: README-to-results 3-14 minutes for CRV-1, XA-1, REB-1,
  VOL-1, SEAS-2, CARRY-1, ANN-1. Fix: push the pre-registration before dispatch and log dispatch
  times.
- **M8. Dead hashes in FINALs** after the history rewrite: AUC-1 (8060f55, 610ebfc, 91f47d1,
  be12fac), EOM-1 (9810f46, 5492f7f, ad9ba3d, e2bccb3), FOMC-1 (a9bc22d, 89eade9, c8f6143), SEAS-1
  (6984150), ZQ-1 (8949d25).
- **M9. VOL-1 and CARRY-1 missing from `trials.csv`.**
- **M10. VOL-1 unreviewed validation disagreement** (Claude +2.24, Codex +2.32 with 10 of 17 trades
  priced, Claude-b −3.06); S4 validation seen. Fix: review_r1; mark validation seen.

## Minor
m1 holdout "always weaker" (FOMC-1 rose); m2 "four agreed to the last digit" overstated; m3 fast-track
studies described as four studies + holdout; m4 "three on watch" vs four listed; m5 COMBO Sharpe basis
(optimal weights vs stated sizes ≈ 1.04); m6 FOMC-1 "flat 2025-2026" (2026 −15.2); m7 TSM-1 "before
costs" quotes net t; m8 ONI-1 USD/session rests on desk-v1 overnight; m9 OFI-1b event-time cost floor
not quantified; m10 EOM-1/FOMC-1 trading days from realized bars; m11 GK-112C `watch` without a gate;
m12 FOMC-1 Antigravity "blind" though after the holdout; m13 `validated` should carry multiplicity
context; m14 FLY-1 power note weeks; m15 HLW-1/XMOM-1 Codex coverage rule non-comparable; m16 COMBO-1
"size buys dollars not Sharpe" non-monotone.
