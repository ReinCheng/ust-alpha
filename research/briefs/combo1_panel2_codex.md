# Brief: COMBO-1 panel, part 2 (Codex, 2026-12-03)

Read AGENTS.md, CONTRIBUTING.md and your own first-pass report research/signals/COMBO-1/panel_report.md
(committed). The code is scripts/build_combo1_panel.py and src/ustalpha/combo/panel.py.

## Goal
Complete the panel so the five-survivor combination can be measured: add DAILY gross and desk-net
series (USD 3k DV01 per order; a sized rule pays |weight| x the 3k round trip; every basket leg at 3k)
for
1. OFI-1b (merged v01, research/signals/OFI-1/FINAL.md and HOLDOUT.md): development, validation and
   the OFI-1L holdout, from the extract `$USTALPHA_DATA_DIR/studies/ofi1_full` and the committed
   holdout code `research/signals/OFI-1/holdout_ofi1.py` (its holdout is already USED and published;
   recomputing its daily series is allowed, but your aggregates must reproduce the published ones in
   holdout_ofi1.json and the round-2 development numbers to the stated precision; if they do not,
   stop and report the difference rather than adjusting anything).
2. SEAS-1b and SEAS-2c (rejected, reference only) from `studies/seas1_full` and `studies/seas2_full`
   with their committed holdout scripts' logic, reconciled the same way to the restated published
   aggregates (SEAS-1b: research/signals/SEAS-1 FINAL/holdout JSON after the 2026-12-03 restatement;
   SEAS-2c: research/signals/SEAS-2/holdout_seas2c.json).
3. AUC-1 holdout: leave it unavailable (AUC-1b's holdout is a different rule); GK-112C holdout stays
   unopened: do not read 08:30 events after its validation end.

Then update panel_report.md: inventory, correlations (all sessions and both-active), overlap, and the
equal-risk combinations: (a) all five survivors on development and validation; (b) the survivors
with holdout series (FOMC-1 H1, EOM-1, OFI-1b) on all three windows; (c) the same with flats only
when active (report both). Weights frozen from development only. Report gross and desk net per day,
Sharpe, USD per day at USD 3k DV01. Add a short section on how far each set is from the owner's
target (about 1 bp of yield a day at Sharpe 2-3) and what breadth that implies (number of
independent sleeves of the observed quality).

## Where to write
The panel data: write to `data/combo1/daily_pnl.parquet` inside YOUR worktree (gitignored);
the read-only bundle is $USTALPHA_DATA_DIR. Code/tests/report only in: scripts/build_combo1_panel.py,
src/ustalpha/combo/**, tests/combo/**, research/signals/COMBO-1/**. Aggregates only in the report;
never a result at another order size. Run `make format && make check`.
