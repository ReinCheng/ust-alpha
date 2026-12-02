# Peer-review status (updated 2026-12-02 12:40 ET)

Plan and referee format: `PLAN.md`. "Checked" means checked by someone other than the author.

## A. Signal studies

| Signal | Verdict | Independent checks done | Paper | Referee | Still open |
|---|---|---|---|---|---|
| GK-112 | rejected (GK-112C watch) | 4 studies agree | WP1, numbers traced | Codex, queued | referee |
| AUC-1 | watch (AUC-1b rejected on holdout) | 4 studies agree; holdout | WP2, numbers traced | Codex, queued | referee |
| EOM-1 | watch | 4 studies; round 2 by 3; holdout; quote replay | WP3 | Grok, queued | referee |
| FOMC-1 | H1 validated (thin), H2 rejected | 3 studies agree; holdout | WP4, numbers traced | Codex, queued | Antigravity blind study, queued |
| ZQ-1 | rejected | 3 studies; holdout | WP5, numbers traced | Antigravity, queued | Antigravity blind study, queued |
| SEAS-1 | rejected | 3 studies; holdout | WP6, numbers traced | Antigravity, queued | Antigravity blind study, queued |
| CRV-1 | rejected | 4 studies; round 2 by 4; audit of best variant | WP7, numbers traced | Antigravity, queued | referee |
| OFI-1 | OFI-1b watch (fragile) | 4 studies; round 2 by 4; blind rebuild matched 2,019 trades | WP8 | Codex, queued | referee |
| REF-1 | rejected (= month-end effect) | 4 studies; audit | WP9 | Grok, queued | referee |
| XA-1 | round 1 rejected | 4 studies; review | after round 2 | after paper | round 2 running (Codex, Grok, Antigravity), then Claude |
| SEAS-2 | round 1 rejected | 4 studies; review | after round 2 | after paper | round 2 running, then Claude |

Number check (Claude, every paper): every number in each web paper and LaTeX source was matched
against the study files; GK-112, AUC-1 and FOMC-1 (Antigravity) had no untraced number apart from
two reference-list numbers; every new citation in them matches an entry already verified in
`research/lit/`.

## B. Tools and infrastructure

| Item | Check | Result |
|---|---|---|
| Code cleanup (Codex, 57 files) | Claude read the diff; `make check` (511 passed); EOM-1 study re-run reproduces +17.352, t 4.175 exactly | merged (bd56a58) |
| Workflow skill `quant-signal-fleet` (merged from the three agents' drafts by Codex) | Claude read SKILL.md and scanned all scripts (one sandboxed local subprocess, no network); 194 skill tests pass | installed; with/without evaluation still to run |
| Data update (panel v2, data to 2026-11-30) | audit notebook re-run on v2: 4 rolls a year on every contract, panel matches raw minutes exactly, quoted cost $0 | passes; 258 weekly-option requests still fail on vendor 504s (unused) |
| Skills (7 evaluated) | 42 with/without runs by Codex, Grok, Antigravity | Codex's 14 runs done; Grok and Antigravity running; grades in `research/skills_eval/` |
| Python 3.15 upgrade | `make check`, strict site build, notebooks | done |
| Website and papers | browser check of every paper (all formulas render; fixed raw math in HTML captions) | done |
| Gemini Deep Research #7, #9, #12 | transcripts marked unverified; Claude reads and checks key citations | completed 2026-12-02; transcription in progress |
