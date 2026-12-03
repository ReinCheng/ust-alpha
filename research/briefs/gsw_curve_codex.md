# Brief: Fed GSW yield-curve data layer (Codex, 2026-12-03)

Read AGENTS.md, CONTRIBUTING.md, docs/DATA_LAYOUT.md first; they are binding.

## Goal
Make the Federal Reserve's daily nominal yield curve (Gürkaynak, Sack and Wright 2007, FEDS
2006-28; file `feds200628.csv` from https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv)
a clean, documented, causal input for a future carry and roll-down study (CARRY-1, not yet
pre-registered). The raw file is already downloaded at `data/curves/feds200628.csv` (local, never
committed). This is a DATA task: compute no return, P&L, IC or any statistic of futures prices or of
future yield changes conditioned on a signal.

## Do
1. `scripts/fetch_gsw_curve.py`: standard-library downloader to `data/curves/feds200628.csv` (source
   URL and download time in a sidecar `.json`), so the file can be refreshed; do not run it (the file
   is there).
2. `src/ustalpha/data/gsw.py`: parse the file (skip the preamble; `NA` -> NaN), return a tidy daily
   frame with `date`, the zero-coupon yields SVENY01..SVENY30 (percent, continuously compounded),
   par yields SVENPY01..SVENPY30, the parameters BETA0..BETA3, TAU1, TAU2, and an `available_at`
   column. Publication lag: the file is a staff research product updated with a delay (often weekly);
   we have no vintage history, so set `available_at` conservatively (document the rule you choose,
   e.g. the date plus a fixed lag of N business days) and state the look-ahead risk of revisions.
   Helpers: `zero_yield(frame, maturity_years)` from the Svensson parameters for any maturity, and
   `carry_rolldown_bp(frame, maturity_years, horizon_months)` = the standard carry plus roll-down of
   a par/zero position from the curve's own shape (document the formula and cite it, e.g. Koijen,
   Moskowitz, Pedersen and Vrugt, JFE 2018, section on bonds).
3. `tests/data/test_gsw.py`: parser on a small synthetic file; Svensson formula against the file's
   own SVENY columns (tolerance stated); `available_at` monotone and after `date`; an assert_causal
   style test that no helper uses rows after the as-of date.
4. `research/data_reports/gsw_curve.md`: coverage (first/last date, missing days, maturities
   available by year: long maturities start later), gaps, the lag rule, revision caveats, how the
   curve compares with CME Treasury futures delivery baskets (which maturities map to ZT/ZF/ZN/TN/ZB/UB),
   and a short note on what a carry study can and cannot use. Aggregate facts only; no data rows.

## Scope
Write only: scripts/fetch_gsw_curve.py, src/ustalpha/data/gsw.py, tests/data/test_gsw.py,
research/data_reports/gsw_curve.md, docs/SCRIPTS.md (one row). Run `make format && make check`.
