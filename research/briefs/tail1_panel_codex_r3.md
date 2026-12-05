# Brief: ES option tail panel, revision 2 (Codex, 2026-12-04)

Your revision 1 (this worktree, uncommitted) is accepted in substance. The pre-registration now has
Amendment 1 (`research/signals/TAIL-1/README.md`, read it): American-style options with Black-76,
a tenor window of 8-100 calendar days, and one single-expiry rule for all three measures.

## What to change

1. Window `MIN_DAYS, MAX_DAYS = 8, 100` (keep `TARGET_DAYS = 30`); make the window a builder argument
   with these defaults.
2. 30-day measures: if valid expiries bracket 30 days, interpolate as now; else use the single valid
   expiry nearest to 30 days: LJV per calendar day × 30 (as now), and ATM IV and 25-delta put skew
   held flat in tenor (the expiry's own IVs). If several valid expiries lie on one side of 30 days,
   use the nearest one (do not leave the value null). Record per month end: the tenor used for each
   measure, `extrapolated` flags, and strikes used.
3. Report: update `research/data_reports/es_option_tail.md` (the window change and why; coverage of
   all three measures by year; the distribution of the chosen tenor by year, as counts in 8-45,
   46-75, 76-100 days; quality checks recomputed). Counts and shares only, plus the allowed by-year
   means of ATM IV and LJV. Compute nothing against Treasury returns.
4. Tests: one for the nearest-single-expiry rule on each side of 30 days, one for the window argument.

Do not try to write under the main `data/` directory (your sandbox cannot); Claude will run
`scripts/build_es_option_tail.py` and `scripts/study_extract_tail1.py` after review. Make sure both
run from the main repository with default arguments and print a one-line summary. Finish with
`make format && make check`.
