# Peer review of everything (owner's request, 2026-12-02)

Every piece of work gets (1) an independent check by someone who did not produce it and (2) a
written conclusion. Referee reports are saved here as `<item>__<referee>.md`; Claude answers each
point (fix or rebut) in `<item>__response.md`. Status lives in `STATUS.md`.

## A. Signal studies (conclusion = FINAL.md + registry status + paper)
| Signal | Independent checks already done | Conclusion | Still to do |
|---|---|---|---|
| GK-112 | 4 studies agree | FINAL: rejected (GK-112C watch) | referee the paper (Codex) |
| AUC-1 | 4 studies agree; holdout of AUC-1b | FINAL: watch (AUC-1b rejected) | referee the paper (Codex) |
| EOM-1 | 4 studies, round 2 by 3, holdout | FINAL: watch | referee the paper (Grok) |
| FOMC-1 | 3 studies (Antigravity missing), holdout | FINAL: H1 validated, H2 rejected | Antigravity replication; referee (Codex) |
| ZQ-1 | 4 studies (Antigravity filed 2026-12-02); holdout never run (corrected 2026-12-06, Fable review) | FINAL: rejected | Antigravity replication; referee (Antigravity) |
| SEAS-1 | 3 studies (Antigravity missing), holdout | FINAL: rejected | Antigravity replication; referee (Antigravity) |
| CRV-1 | 4 studies, round 2 by 4, audit of V18 | FINAL: rejected | add round-2 results to FINAL; referee (Antigravity) |
| OFI-1 | 4 studies, round 2 by 4, blind replication | holdout plan committed | one holdout run; FINAL; paper; referee (Codex) |
| REF-1 | 4 studies, audit | FINAL: rejected (= EOM-1) | paper; referee (Grok) |
| XA-1 | 4 studies, audit | round 2 queued | round 2 (4); FINAL; paper; referee |
| SEAS-2 | 4 studies, audit | round 2 queued | round 2 (4); FINAL; paper; referee |

## B. Tools and infrastructure
| Item | Independent check | Conclusion |
|---|---|---|
| Skills (8 built, 1 third-party) | with/without evaluation by Codex, Grok, Antigravity (`scripts/skill_eval.py`); workflow skill cross-reviewed by Codex and Antigravity | keep / improve / remove per skill in `research/skills_eval/` |
| Data update (2026-12-02) | every download quoted at $0; manifest; v2 panel built, v1 untouched | data audit notebook re-run on v2 (Claude) |
| Code cleanup (Codex) | Claude reviews the diff; `make check`; notebooks re-run | merge or revert, logged in `docs/archive/CLEANUP_2026-12.md` |
| Python 3.15 upgrade | `make check`, strict site build, 11 notebooks executed | done (commit 6b7a677) |
| Website redesign | checked in browser (desktop, phone, dark); referees read the papers | done; papers follow |
| Gemini Deep Research (12 runs) | each transcript marked unverified; key citations to check | verify the citations each conclusion relies on |

## C. Referee report format (all referees)
Summary of the claim; every number checked against the study files (list mismatches with
file:line); method concerns (look-ahead, multiple testing, costs, privacy rule); does the conclusion
follow from the evidence; recommendation (accept / minor revision / major revision / reject) with
the changes required. Plain English, at most 80 lines.
