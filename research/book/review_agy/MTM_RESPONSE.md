# Response to the Antigravity review of the book ledger's daily mark-to-market

**Lead:** Claude. **Date:** 2026-12-07. **Review:** `MTM_REVIEW.md` (this folder; Antigravity,
Gemini 4 Neon High). **Subject:** the MTM streams added in f2b4c50 (`src/ustalpha/book/mtm*.py`,
`scripts/build_book_ledger.py --mtm-report`, `research/book/mtm/REPORT.md`).

**Decision.** The MTM view does **not** replace exit-day booking. Ledger v1.1 stays the record
(EOM-1 the only admitted sleeve). MTM remains a diagnostic report until M1-M3 are fixed and the book
statistics carry multi-day risk (M8): max drawdown, worst rolling 5-session loss, and NW t as the
primary test statistic beside any daily Sharpe. That work is queued as ledger v1.2 and will run
before a second sleeve is admitted, because only then does cross-sleeve correlation decide anything.

**Fixed now (one finding, M8 item 3).** `build_daily` filtered open trades with
`study_window != "holdout"`, but `keep_windows` had already renamed spent holdouts to
`holdout_spent`, so spent-holdout trades could count as open for sizing. The filter is now
`study_window in ADMISSION_WINDOWS`, matching `mtm_replay.py`; regression test
`tests/book/test_build_daily_open.py` fails on the old line and passes on the new one. Rebuilding the
ledger gives byte-identical `ledger.md` and `ledger.json`: the only admitted sleeve (EOM-1) has no
spent-holdout trades in its open count, so no committed number moves.

**Accepted, queued for v1.2:** M1 (both-active correlation must use sessions where both sleeves hold
a position, excluding entry-only and flat-weight sessions), M2 (rebuild the six exit-booked sleeves
from fills where the study files allow it; otherwise exclude them from correlation, not only from
MTM), M3 (admission session counts and `n_trades` on straddling or revised trades), M4 (check
intermediate marks, condition the weight-rounding tolerance), M5 (one early-close/missing-mark rule
for both paths), M6 (cost split by actual order timing), M7 (post-15:00 valuation clocks and the
`allow_earlier` roll path), M8 items 1-2 (multi-day risk metrics; report `all_covered` beside
`union`), M9 (edge cases). None changes the v1.1 admission list.
