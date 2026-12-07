# Response to the Antigravity review of the option settlement chain (2026-12-07)

Review: [OPTION_CHAIN_REVIEW.md](OPTION_CHAIN_REVIEW.md). Fixes written by Claude (Antigravity and
Codex were out of quota), with a regression test for each code change in
`tests/data/test_option_chain.py`. The chain was rebuilt into a fresh directory afterwards and the
report regenerated.

| Finding | Severity | Response |
| --- | --- | --- |
| F1 overnight theoretical mark beats afternoon actual settlement | blocker | Fixed in the shared `MARKS_SQL` (`scripts/build_option_iv.py`): an actual settlement outranks a theoretical one once the flag is readable (2015-11-20), then a message received from 15:00 UTC of the trade date outranks an earlier one, then final over preliminary. Test: `test_afternoon_actual_settlement_beats_overnight_theoretical_mark`. The IV panel predates the fix (note added to `zn_option_iv.md`). |
| F2 2016-03-06 ZB strike rename and 2017 Wednesday re-listings | blocker | Fixed in `CHAIN_SQL`: one live row per (trade date, option root, series, strike, side), latest listing first; new column `contract_key` (`root|series|side|strike`) follows a position across renames and new ids. Tests: `test_renamed_symbol_keeps_one_row_per_contract_and_key`, `test_relisted_instrument_id_keeps_the_latest_listing`. |
| F3 expiry-day OTM settlement convention (1/64 cabinet, then 0) | blocker | Not a code bug; new column `intrinsic_px` (from the futures settlement) and module docstring: the expiry exit is valued at intrinsic, never at the expiry-day option settlement. Test covers `intrinsic_px`. |
| F4 +41 h cutoff strips Friday finals, open interest and volume | material | Kept (it is the causal publication clock). Documented; coverage tables report open interest and volume from Monday-Thursday entries and count Friday-entry legs apart. |
| F5 rounded-preliminary bit (4) read as theoretical | material | Fixed in `model_marks`: rounded-only marks are fitted like actual ones and flagged in `settle_rounded`; `settle_theoretical` excludes them. Test: `test_rounded_preliminary_is_fitted_and_not_theoretical`. |
| F6 no IV at one calendar day before an early-close expiry | material | Fixed: the IV window is `calendar_dte >= 1` and positive time to expiry (up to 120 days). Test: `test_iv_on_last_day_before_early_close_and_intrinsic_and_boundary_delta`. |
| F7 NaN delta on boundary marks | material | Fixed: boundary marks take the intrinsic-limit delta (0 out of the money, +1 / -1 in the money), recorded in `delta_source`. Same test. |
| F8 coverage report distortions | material | Fixed in `option_chain_coverage.py`: expiries keyed without the expiry date (latest date seen), legs followed by `contract_key`, sessions per root, a day counts only with the futures settlement, entry needs a futures settlement, the theoretical flag judged on pre-expiry days, annual marks by trade year, Friday-entry quantities apart, sessions after the last futures mark (2026-11-30) not expected. Found while rebuilding: series codes carry a one-digit year and repeat every decade (`OZBH6` is March 2016 and March 2026), so expiries are keyed by series and a listing cycle (expiry dates more than 180 days apart start a new cycle); `contract_key` is unique among contracts live on a date. Factual errors in the old report corrected in the regenerated text. |
| F9 dtypes (`expiry_date` as timestamp, mixed resolutions, no stale flag) | material | Fixed: `expiry_date` stored as a date, timestamps normalised to ns, new column `unchanged_from_prev`. |
| F10 undiscounted European delta, flat 3% rate | minor | Declared limitation (the delta-hedge error is second order at 30 days); VRP-1 states it. |
| F11 defensive SQL | minor | `isfinite(price) AND price >= 0` for options and `> 0` for futures in the shared SQL. |
