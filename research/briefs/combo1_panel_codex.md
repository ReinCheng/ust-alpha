# Brief: COMBO-1 survivor P&L panel (Codex, 2026-12-03)

Read AGENTS.md and CONTRIBUTING.md first; they are binding.

## Goal
Build the input for COMBO-1 (a book combining the surviving signals): one daily P&L series per
surviving rule, on a common calendar of CME sessions 2010-2026, in yield bp per unit at USD 3k DV01
per order, gross and desk-net, split into the windows each signal used (development, validation,
holdout). Then describe the panel: correlations, overlap of active days, and the naive equal-risk
combination. No new signal, no new rule, no parameter search.

## Survivors (statuses in research/signals/registry.toml; rules in each FINAL.md)
FOMC-1 H1 (validated), EOM-1 (watch), OFI-1b (watch), AUC-1 (watch), GK-112C (watch). Also include,
marked "rejected, reference only", SEAS-1b and SEAS-2c (their holdout series exist). Use exactly the
final rule each FINAL.md names; if a FINAL names several, take the one it calls the decision rule
and list the others.

## How
1. Inventory: for each rule, find the committed per-trade or per-day outputs (CSV/JSON under
   research/signals/<ID>/, including holdout outputs). Prefer committed outputs to recomputation.
   NEVER re-run a holdout script. If a rule has no daily series for some window, recompute it only
   if the committed study code can do it on the extracts under $USTALPHA_DATA_DIR without touching a
   holdout; otherwise list the gap and move on.
2. Costs: desk-net at USD 3k DV01 per order only (`ustalpha.eval.desk_cost`, table
   `$USTALPHA_DATA_DIR/desk_cost.toml`, `order_cost_bp(3.0)`); a basket charges every leg at 3k; a
   sized rule is charged |weight| x the 3k round trip. Never compute or write results at any other
   order size.
3. Write the code as `scripts/build_combo1_panel.py` (+ a reader in `src/ustalpha/combo/panel.py`
   and tests in `tests/combo/test_panel.py` for the calendar alignment and the cost convention).
   The panel itself goes to `$USTALPHA_DATA_DIR/combo1/daily_pnl.parquet` (never committed).
4. Report `research/signals/COMBO-1/panel_report.md`: the inventory table (rule, source file,
   windows covered, trades, gross and desk-net mean per trade and per day at 3k, NW t), the gaps,
   the correlation matrix of daily desk-net (all days, and active days only), how often two rules are
   active on the same day, and the equal-risk combination (each rule scaled to equal ex-ante
   volatility estimated on development only): mean per day, Sharpe, USD per day at USD 3k DV01, by
   window. Aggregate numbers only; no prices, no vendor data, no local paths.

## Scope
Write only: scripts/build_combo1_panel.py, src/ustalpha/combo/**, tests/combo/**,
research/signals/COMBO-1/**. Run `make format && make check` before finishing. State every
assumption and every gap in the report.
