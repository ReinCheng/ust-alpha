# Peer-review status (updated 2026-12-02 15:15 ET)

Plan and referee format: `PLAN.md`. Responses: `responses_2026-12-02.md`. "Checked" means checked
by someone other than the author.

## A. Signal studies

| Signal | Verdict | Independent checks done | Paper | Referee | Still open |
|---|---|---|---|---|---|
| GK-112 | rejected (GK-112C watch) | 4 studies agree | WP1, numbers traced | Codex: retry queued 15:36 (usage limit) | referee |
| AUC-1 | watch (AUC-1b rejected on holdout) | 4 studies agree; holdout | WP2, numbers traced | Codex: retry queued 15:36 | referee |
| EOM-1 | watch | 4 studies; round 2 by 3; holdout; quote replay | WP3, **revised after referee** | Grok: minor revision, done | - |
| FOMC-1 | H1 validated (thin), H2 rejected | **4 studies agree** (Antigravity's blind study matches to the last digit) | WP4, numbers traced | Codex: retry queued 15:36 | referee |
| ZQ-1 | rejected | **4 studies agree on H1** (Antigravity blind) | WP5, **revised after referee** | Antigravity: minor revision, done | - |
| SEAS-1 | rejected | 3 studies; holdout | WP6, **revised after referee** | Antigravity: minor revision, done | Antigravity blind study re-running |
| CRV-1 | rejected | 4 studies; round 2 by 4; audit | WP7, **revised after referee; privacy leak in Figure 1 fixed** | Antigravity: major revision, done | three diagnostics rows (stress, delay, placebo) |
| OFI-1 | OFI-1b watch (fragile) | 4 studies; round 2 by 4; blind rebuild | WP8 | Codex: retry queued 15:36 | referee |
| REF-1 | rejected (= month-end effect) | 4 studies; audit | WP9, **revised after referee** | Grok: minor revision, done | - |
| XA-1 | round 2: Claude, Antigravity, Grok all reject (best GC/6J→ZF, dev t 2.10-2.24, validation negative) | 4 round-1 studies; 3 of 4 round-2 | after Codex | after paper | Codex round 2 (retry 15:36); FINAL; paper |
| SEAS-2 | round 2: Claude and Antigravity reject (same pick: reopen hour after a falling close, dev t 1.41) | 4 round-1 studies; 2 of 4 round-2 | after round 2 | after paper | Grok round 2 (re-running), Codex (15:36); FINAL; paper |

All referees so far recommended keeping every verdict. No verdict changed.

## B. Tools and infrastructure

| Item | Check | Result |
|---|---|---|
| Code cleanup (Codex, 57 files) | Claude read the diff; `make check` 511 passed; EOM-1 reproduces exactly | merged (bd56a58) |
| Workflow skill `quant-signal-fleet` | Claude read SKILL.md and scanned the scripts; 194 skill tests pass | installed; evaluation pending |
| Data update (panel v2, to 2026-11-30) | audit notebook re-run: 4 rolls a year, panel = raw minutes, cost $0 | passes; 258 weekly-option requests fail on vendor 504s |
| Skills (7) | round 1: 42 runs; harness failures voided Grok, Antigravity and two Codex baselines; 4 clean Codex pairs 16/16 with versus 14/16 without (`research/skills_eval/round1_cross_agent_2026-12-02.md`) | harness fixed, contamination check added, CTD grader corrected; round 2 (34 runs) queued |
| Website and papers | browser check of every revised paper; privacy guard on all papers | done |
| Gemini Deep Research #7, #9, #12 | transcribed with Claude's reading, unverified | done; #13 (SOFR-fed funds basis, for STIR-1) sent 15:13, plan to confirm |
