# Fable review of every studied signal (2026-12-05): brief

The owner asked that the strongest model (Fable 5.2, extra-high effort) review every signal studied so
far and give one recommendation per signal: **PASS** (close it for good: no study worth running),
**REOPEN** (there is a real chance: specify the next study), or **KEEP** (the signal is alive: say
what the next step should be and whether the current plan is right). The owner treats this
recommendation as final, so be rigorous, independent and honest; do not defer to the earlier
verdict, and do not reopen anything just to be hopeful.

## What to read
- `AGENTS.md`, `research/signals/PROCESS.md` (process, costs, holdout identity, status fields),
  `research/CONCLUSIONS.md`, `research/audit/results_audit_2026-12-05/REPORT.md`.
- Everything in `research/signals/<ID>/`: README (pre-registration and amendments), every study
  folder (claude, codex, grok, gemini: REPORT, results, code), review_r1, round 2, FINAL, HOLDOUT,
  decision.json; the website page `website/signals/<id>.md` if it exists; the signal's rows in
  `research/trials.csv`; related literature in `research/lit/` (including `gemini_app/`).
- Neighbouring signals that share the mechanism or the data window.

## What to do
1. **Verify the result.** Check that the studies implement the pre-registration, that the code is
   causal (no look-ahead), that costs are applied as PROCESS section 3 says, and that the verdict
   follows the kill rules. You may re-run the study code against its extract (see Data) to check a
   number. List every error you find with file and line, and say whether it changes the verdict.
2. **Judge the idea, not only the test.** Was the economic mechanism tested in its best form, or was
   the test too narrow, wrongly timed, wrongly instrumented, badly powered, or killed by a cost or
   convention choice? What does the literature (verify any citation you rely on) say that the study
   missed? Is there a materially different, better-founded version (instrument, horizon, conditioning
   state, event subset, execution) that has NOT been tested and whose motivation does not come from
   peeking at the failed results?
3. **Recommend.** Exactly one of PASS / REOPEN / KEEP. For REOPEN, give a pre-registerable sketch:
   the hypothesis and mechanism, the exact rule (instrument, clock, signal, holding period), data we
   hold, which windows are still clean (never reuse a spent holdout; name the windows already read),
   expected effect size versus a cost of about 0.1 bp of yield per round trip, power (events, MDE),
   and how you guard against data mining given the results already seen. For KEEP, say what the next
   step is and anything wrong with the current plan. For PASS, say why no version is worth a study.

## Data (read only)
Study extracts live in `data/studies/<key>/` (key = the ID in
lower case without the dash, e.g. `eom1`), read through `ustalpha.studies.<key>` with
`USTALPHA_DATA_DIR` set to that folder. Holdout-period rows are removed from extracts; never try to
obtain them and never run a holdout (holdouts are run once by the orchestrator only). Do not read
`data/private/`, `~/.config`, `.env` files or any credential. The desk cost table is private: never
write its parameters; results at USD 3k DV01 per order are fine.

## Where to write
Only inside `research/audit/fable_review_2026-12-05/`: your report `<ID>.md`, and any scratch scripts
or outputs in `research/audit/fable_review_2026-12-05/<ID>_work/`. Edit nothing else. Do not commit.
No vendor prices or local paths in the report.

## Report format (`<ID>.md`)
```
# <ID>: Fable review (2026-12-05)
RECOMMENDATION: PASS | REOPEN | KEEP
One-paragraph reason.
## 1. What was tested and the result (short)
## 2. Verification (errors found, with file:line; effect on verdict)
## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)
## 4. Recommendation in detail (REOPEN sketch / KEEP next step / PASS reason)
## 5. Confidence and what would change my mind
```
Plain, precise English. Reply to the orchestrator with: the ID, the recommendation, and two or
three sentences of reason.
