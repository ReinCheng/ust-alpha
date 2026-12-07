# STIR Futures Strip Rebuild Fixes

Code and known-answer test implementation for the 7 fixes specified from
`research/signals/L0/agy/stirstrip_review/REVIEW.md`. No data under `data/` was modified and
`scripts/build_stir_strip.py:main()` was not executed; all tests use small synthetic frames and
in-memory DuckDB.

## Summary of Fixes

| # | Fix | Files & lines changed | Known-answer test(s) (failed before, passed after) |
|---|---|---|---|
| 1a | **Session calendar from marked CME settlements, capped at last statistics date** (`SESSIONS_SQL`, `load_sessions`, `main`, `_report`) | `scripts/build_stir_strip.py:62-85`, `168-172`, `533-535`, `684-691` | `tests/scripts/test_build_stir_strip.py::test_sessions_use_marked_settlements_and_cap_at_last_statistics_date` |
| 1b | **`three_month_stir_changes` carries `previous` across unmarked sessions** (PROCESS 2b; preserves switch boundary blank) | `src/ustalpha/data/stir_strip.py:148-149`, `247-310` | `tests/data/test_stir_strip.py::test_rate_change_series_uses_root_source_and_carries_across_unmarked_session`, `test_declared_source_series_is_causal` |
| 2a | **`forward_position` column in builder** (rank among live quarterly contracts with `reference_start > trade_date`, masked to `<NA>` when unmarked; `position` preserved for backward compatibility; accruing stub & decaying DV01 documented) | `scripts/build_stir_strip.py:190-205`, `561-567` | `tests/scripts/test_build_stir_strip.py::test_forward_position_skips_accruing_sr3_stub_and_aligns_with_ge` |
| 2b | **Library structures use `forward_position`** (`strip_structures`, `daily_structure_changes`, `three_month_stir_changes` match CME listed SR3 packs 2-5/6-9/10-13/14-17 and align GE pos `k` with SR3 forward pos `k`; fail-closed if `forward_position` missing; accruing stub & decaying DV01 documented) | `src/ustalpha/data/stir_strip.py:1-18`, `44-96`, `130-211`, `247-310` | `tests/data/test_stir_strip.py::test_sr3_structures_use_forward_position_and_align_with_ge_at_switch` |
| 3 | **`live_order` on `2023-04-14` orders by `contract_month`** (tie-break `last_trade_date, contract_key`) so `GE\|2023-06` remains slot 1 ahead of converted Sept 2023+ contracts | `scripts/build_stir_strip.py:118-123`, `556-558`; `src/ustalpha/data/stir_strip.py:85-86` | `tests/scripts/test_build_stir_strip.py::test_conversion_seam_orders_by_contract_month_keeping_june_front`, `test_conversion_caps_stale_alias_and_keeps_serial_and_missing_mark` |
| 4 | **Unmarked expiring front holds slot 1 through `last_trade_date`** (`position = live_position` when marked, `NULL` when unmarked; front roll occurs uniformly on the day after `last_trade_date` for every quarter) | `scripts/build_stir_strip.py:124-129`, `558-560` | `tests/scripts/test_build_stir_strip.py::test_unmarked_expiring_front_keeps_roll_on_day_after_ltd`, `test_conversion_caps_stale_alias_and_keeps_serial_and_missing_mark` |
| 5 | **`weights_asof="t" \| "t-1"` in `daily_structure_changes` (and `three_month_stir_changes`)** with default `"t"` unchanged, explicit `ValueError` on invalid values, and rate-bp sign convention documented (`+change_bp` = rate rose / IMM price fell; long-futures P&L = `-change_bp`) | `src/ustalpha/data/stir_strip.py:4-7`, `41`, `163-274` | `tests/data/test_stir_strip.py::test_daily_structure_changes_weights_asof_t_minus_1_and_rate_bp_sign` |
| 6 | **Crossover on marked dates only, latest revision (`arg_max` + `max(ts_recv)`), matched forward 1-8 quarters** (`GE` 1-8 vs `SR3` `forward_position` 1-8; no hard-coded switch date) | `scripts/build_stir_strip.py:145-158`, `276-293`, `618-633` | `tests/scripts/test_build_stir_strip.py::test_crossovers_use_marked_dates_latest_revision_and_matched_forward_quarters` |
| 7 | **41-hour cutoff retained with `friday_final_missing` note** in the coverage report text, reporting Friday marked rows lacking `settle_final` and `cleared_volume` | `scripts/build_stir_strip.py:506-511`, `546-555` | `tests/scripts/test_build_stir_strip.py::test_report_documents_friday_final_missing_and_41h_cutoff` |

## Detailed Notes on Behavior Changes

1. **Fail-closed `forward_position` requirement (`src/ustalpha/data/stir_strip.py:130-145`):**
   `_quarterlies` now requires `forward_position` (alongside `family`, `contract_key`, `rate_pct`)
   and raises `ValueError` if missing, preventing silent fallback to the offset accruing-stub ranks
   if called against a pre-rebuild parquet snapshot.
2. **Roll-day behavior of `weights_asof="t-1"` (`src/ustalpha/data/stir_strip.py:194-210`):**
   `_position_changes(..., weights_asof="t-1")` selects legs from `previous`'s `forward_position`
   and looks up each dated `contract_key` across all quarterly rows of `current` (including a
   contract whose `forward_position` just became `<NA>`). Consequently, on IMM Wednesday `SR3`
   `pack_whites` held from `t-1` to `t` remains fully valued because the former forward-1 contract
   is still live and marked as the accruing stub (`position = 1`), whereas `GE` `pack_whites`
   returns `NaN` because the expired `GE` front is absent on `t` while `pack_reds`/`greens`/`blues`
   compute exact `t-1`-fixed returns.
3. **Carry-forward scope in `three_month_stir_changes` (`src/ustalpha/data/stir_strip.py:294-308`):**
   `previous` and `prev_source` are updated only when `current` has at least one marked quarterly
   row (`_has_marked_quarterlies`). All-unmarked holiday sessions or missing-root sessions return
   `NaN` on that date without overwriting `previous`, so the next marked session spans them within
   one contract, while an unmarked session immediately after `switch_date` still keeps the
   `GE -> SR3` boundary blank (`NaN`).
4. **Unchanged out-of-scope raw marks (REVIEW.md Finding 9):**
   Raw settlement values in `MARKS_SQL` were not altered (the 2010-11-05 `GE` serial 306 bp
   flag-4 spike, Day-1 back-month listing marks on `SR1`/`ZQ`, and 2010-2015 MDP-2 `ZQ` front tick
   lag remain as published by CME/Databento).

## Rebuild Verification Checklist (for Claude)

After running `uv run --locked python scripts/build_stir_strip.py` once active studies finish
reading the current strip, verify:

1. **Zero all-unmarked sessions & capped end date:**
   - Every `(root, trade_date)` across `GE`, `SR3`, `SR1`, `ZQ` has at least one non-null
     `settle_px` (0 all-unmarked US holiday sessions; 0 trailing unmarked sessions after the last
     `norm_statistics` date, expected `2026-11-27`).
   - Check whether previously missing regular CME sessions with zero 1m volume (`GE` 6 days in
     2014, `SR3` `2018-05-21`, `SR1` 3 days in 2018) are recovered when present in `norm_statistics`.
2. **`forward_position` alignment & backward compatibility:**
   - `GE` quarterly: `forward_position == position` on 100% of marked rows.
   - `SR3` quarterly: `forward_position` is `<NA>` on every accruing stub row
     (`reference_start <= trade_date`, raw `position == 1`) and equals `1` on launch-month forward
     rows (`2018-05-07..2018-06-19`).
   - On the rebuilt switch date, `GE` `position == k` and `SR3` `forward_position == k` match
     `reference_start` and `reference_end` identically for `k = 1..16`.
   - `SR3` `position == 1` remains the accruing stub; `serial`, `SR1`, and `ZQ` rows all have
     `forward_position == <NA>`.
3. **`2023-04-14` conversion seam:**
   - `GE|2023-06` is `live_position == 1`, `position == 1`, `forward_position == 1` on
     `2023-04-14`, with `ed_conversion_seam == False`; `GE|2023-09..2032-12` occupy `2..39` with
     `ed_conversion_seam == True` and `last_trade_date == 2023-04-14`. Zero `+38` shift on
     `2023-04-17`.
4. **Uniform expiry-day rolls:**
   - On `2017-09-18`, `2017-12-18`, `2018-03-19`, `2018-06-18`, `2018-09-17`, `2022-09-19`,
     `position == live_position` holds on 100% of marked rows across all 4 roots (`0` rows with
     `position != live_position`), and every quarterly front roll occurs strictly on the day after
     `prev_ltd`.
5. **Rebuilt `GE -> SR3` crossover date:**
   - Inspect the newly reported `Switch session` and `Run start` / `20th session` / `Known at (UTC)`
     table in `research/data_reports/stir_strip.md` (expected to move earlier from `2022-08-01`,
     around `2022-07-12` if Fridays `2022-06-17..07-01` also show `SR3` forward 1-8 leading `GE`
     1-8 under `arg_max`, and check whether any late revision shifts `known_at`).
6. **`three_month_stir_changes` & `daily_structure_changes`:**
   - `three_month_stir_changes(..., structure="pack_reds")` has only 2 `NaN` dates on the rebuilt
     stitched series (first session and switch boundary; 0 post-holiday drops).
   - `daily_structure_changes(..., weights_asof="t-1")` matches `t-1`-fixed red packs on roll
     days, and `weights_asof="t"` matches prior default behavior on non-stub legs.
7. **Report `friday_final_missing` note & point-in-time invariants:**
   - `research/data_reports/stir_strip.md` contains the `friday_final_missing` note with actual
     Friday counts and `PUBLICATION_HOURS = 41`.
   - Zero duplicate `(root, trade_date, contract_key)` keys and zero receipts `>= available_at`.
