# Brief: ES option tail panel, revision 1 (Codex, 2026-12-04)

Your first build (this worktree, uncommitted; report `research/data_reports/es_option_tail.md`) is
careful and correct, and it found that the held archive has no European-style ES outrights: only the
legacy American-style quarterly and serial `ES.OPT` outrights. My first brief restricted the
universe to European-style options; that restriction was mine and it is lifted now.

## What to change

1. **Universe.** Include the American-style `ES.OPT` quarterly and serial outrights (calls and puts,
   no spreads or strategies), with the same underlying mapping, clocks, screens and 8-45 day window.
   Keep the European code path (it is used if European data are bought later) and record the
   exercise style per expiry in the daily panel.
2. **Pricing.** Invert Black-76 on the American settlements as the standard approximation for
   options on futures, and quantify the early-exercise bias instead of assuming it away: for each
   month end, compute the Barone-Adesi-Whaley (1987) early-exercise premium for options on futures
   (or a binomial tree with at least 500 steps) at the fitted IV for every put used in LJV, and report
   by year the median and 95th percentile of premium / price and of the implied-volatility change it
   causes. If the 95th percentile of the IV change exceeds 0.5 vol points in any year, de-Americanise
   the settlements (subtract the model premium before inverting) and flag it; say which you did.
3. **Expiries.** With only quarterly and serial expiries, there may be at most one or two expiries in
   8-45 days. State how the 30-day value is formed when only one expiry qualifies (flat extrapolation
   in tenor of the single expiry's LJV per unit time, flagged) and how often each case occurs by year.
   Do not widen the 8-45 day window.
4. **Everything else unchanged**: quality checks first, the minimum of five usable tail strikes,
   the 17:00 Chicago availability, the extract (month ends before 2023-01-01 only), the reader, the
   tests (add one for the American path and one for the early-exercise premium on a known case).
5. **Report.** Update `research/data_reports/es_option_tail.md`: the universe change and why, the
   early-exercise table, coverage and validity by year, and the plain-language paragraph. Aggregates
   only: no option or futures prices and no per-strike IVs in any committed file; a by-year table of
   mean ATM IV and mean LJV is fine. Do not compute any statistic against Treasury returns.

Same paths as the first brief (`research/briefs/tail1_panel_codex.md`, "Where to write"). Rebuild
`data/features/v1/es_option_tail/` and `data/studies/tail1/` in the main data directory (not in
`/tmp`). Finish with `make format && make check`.
