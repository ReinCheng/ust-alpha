# Peer-review status (updated 2026-12-02 17:40 ET)

Plan and referee format: `PLAN.md`. Responses: `responses_2026-12-02.md`. "Checked" means checked
by someone other than the author. Every paper has now had a referee report and a revision; no
verdict changed.

## A. Signal studies

| Signal | Verdict | Independent checks | Paper | Referee |
|---|---|---|---|---|
| GK-112 | rejected (GK-112C exploratory watch) | 4 studies agree | WP1, revised | Codex (major revision) → revised |
| AUC-1 | watch (AUC-1b rejected on holdout) | 4 studies; holdout | WP2, revised | Codex (major) → revised |
| EOM-1 | watch | 4 studies; round 2 by 3; holdout; quote replay | WP3, revised | Grok (minor) → revised |
| FOMC-1 | H1 validated (passes the registered gate; interval −13 to +55), H2 rejected | **4 studies agree** (Antigravity blind) | WP4, revised | Codex (major) → revised |
| ZQ-1 | rejected | **4 studies agree on H1** (Antigravity blind) | WP5, revised | Antigravity (minor) → revised |
| SEAS-1 | rejected | **4 studies agree** (Antigravity blind: H1 +0.0091, t 0.42) | WP6, revised | Antigravity (minor) → revised |
| CRV-1 | rejected | 4 studies; round 2 by 4; audit | WP7, revised; Figure 1 privacy leak fixed | Antigravity (major) → revised |
| OFI-1 | OFI-1b watch (fragile; holdout interval −0.041 to +0.103) | 4 studies; round 2 by 4; blind rebuild | WP8, revised; basket privacy leak fixed | Codex (major) → revised |
| REF-1 | rejected (= month-end effect) | 4 studies; audit | WP9, revised | Grok (minor) → revised |
| XA-1 | **rejected** | 4 round-1 studies; audit; **4 round-2 studies** (all pick gold or yen → ZF, all lose in validation) | **WP10** | to assign |
| SEAS-2 | **rejected** | 4 round-1 studies; audit; 3 round-2 studies (same pick, dev t 1.41-1.50) | **WP11** | to assign |

Open items listed in the responses (next revision): CRV-1 stress/delay/placebo rows; OFI-1 reconciled
full-search adjustment; FOMC-1 stress-cost field and read-only holdout path; GK-112 variant-level
ledger; AUC-1 notebook cost and overlap disclosure; referees for WP10 and WP11; Grok's SEAS-2
round 2 (quota).

## B. Tools and infrastructure

| Item | Check | Result |
|---|---|---|
| Code cleanup (Codex, 57 files) | diff read; `make check` 511 passed; EOM-1 reproduces exactly | merged |
| Workflow skill `quant-signal-fleet` | SKILL.md and scripts read; 194 tests pass | installed; evaluation pending |
| Data update (panel v2) | audit notebook re-run | passes |
| Skills (7) | two evaluation rounds; clean pairs Codex 27/27 with versus 20/27 without, Grok 8/8 versus 5/8 (`research/skills_eval/summary_2026-12-02.md`) | all kept; four measurably help, three need harder cases; Antigravity runs pending its quota (about 2026-12-08) |
| Privacy | two leaks found by referees (CRV-1 figure; basket results in OFI-1 and XA-1 files) and fixed in the current tree; older commits still contain them | history rewrite awaits the owner's decision |
| Website and papers | browser check and privacy guard on every paper | done |
| Gemini Deep Research #7, #9, #12 transcribed; #13 (SOFR-fed funds basis) started 17:35 | | |
