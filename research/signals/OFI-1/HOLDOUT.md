# OFI-1b · Holdout plan (Claude, 2026-12-02; committed before the run)

**Rule (merged OFI-1b).** Three of the four round-2 studies passed the Amendment-1 gate with the
same construction: Claude `v01`, Antigravity `B13`, Codex's delayed ZF fade. The merged rule is
their common core, exactly `claude/round2.py` variant `v01`: for each of ZT, ZF, ZN, ZB, UB, the
tick-rule signed volume of the last 10 minutes divided by its trailing 20-day same-clock RMS; the
strip score is their mean (at least four contracts present); when |score| ≥ 3 at a decision clock
(08:35-14:55 ET, entries blocked 13:59-14:55 on scheduled FOMC statement days, C1), take the
opposite side in ZF at the next minute's open and hold 10 minutes; one position at a time; USD 3k
DV01 per order at the desk's all-in cost (private parameters).

**Window.** OFI-1L holdout 2023-01-01 .. 2025-07-31 (`configs/holdouts.toml [ofi1]`), never read by
any researcher. Data: `scripts/study_extract_ofi1.py --holdout-run` writes `data/studies/ofi1_full`
(same construction as the extract, holdout added).

**Procedure.** (1) `holdout_ofi1.py --check-development` must reproduce the round-2 development
numbers of `v01` (daily net +0.056 bp, NW t 4.01) from the full extract before any holdout row is
scored. (2) One run: `holdout_ofi1.py`. Writes `holdout_ofi1.json` (aggregates only).

**Decision (fixed now).** Holdout desk net ≤ 0 → `rejected`. Net > 0 with NW t ≥ 1.5 → `validated`;
net > 0 with t < 1.5 → `watch`. Reported beside it, never deciding: one-minute-later entry, the
stress (one tick + USD 2.50), by year, concentration, and the two sibling variants (`B13`'s skip of
14:31-14:55 every day; Codex's one-minute delay).

**OFI-1F** (true aggressor flow) keeps its own forward holdout 2026-12-01 .. 2027-02-26.
