# Briefs sent to AI workers

Every prompt Claude sent to Codex, Grok or Gemini, so each result can be traced to the exact
instructions. Templates end in `_template.md`; `generated/` holds briefs assembled from a template
plus a generated packet (`scripts/idea_review.py packet`). The exact text each worker received, with
its standing memory and attachments, is also kept in `runs/<stamp>_<tag>/<agent>.prompt.md`
(local only, not committed).

| files | what |
|---|---|
| `lit_*.md`, `factor_spec.md`, `data_design_multiasset.md` | first fleet runs (literature, factor spec, data design) |
| `impl_fiscal_auctions.md` | the one edit-mode implementation brief so far |
| `idea_hunt_*.md` | idea hunt rounds 1-4 and fix rounds (`r3fix`, `r4fix`) |
| `idea_review_r5_template.md`, `generated/idea_review_r5_*.md` | round-5 cross-review |
| `repo_review_*.md` | repository review 2026-11-29 (answers and triage in `research/archive/repo_review/`) |
