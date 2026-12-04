# Brief: ES option tail panel and the TAIL-1 study extract (Codex, 2026-12-04)

Read `AGENTS.md`, `CONTRIBUTING.md`, `research/signals/PROCESS.md` (sections 2, 2b, 3, 8) and the
candidate card **22 TAIL-1** in `research/signals/QUEUE_proposal_2026-12-04.md`. This is a data
job: build inputs, compute no strategy statistic. Do not correlate anything with Treasury returns.

## What to build

1. **Normalised ES option data.** The raw Databento GLBX files for E-mini S&P 500 options are under
   `data/databento/E/cross_opt_main` (2010-2013) and `data/databento/E/cross_opt_main_split`
   (2013-2026): `ohlcv-1d`, `statistics` (settlements, open interest) and `definition`. Follow how
   the ZN option panel was built (`src/ustalpha/factors/option_iv.py`, `scripts/build_option_iv.py`,
   `docs/DATA_LAYOUT.md`): map option definitions to their ES futures underlyings point in time,
   keep European-style quarterly, serial and end-of-month/weekly ES options (state which roots and
   series you include and why), and use daily settlement prices.
2. **Daily panel** `data/features/v1/es_option_tail/` (gitignored): for each CME trading date and
   expiry with 8-45 calendar days to expiry: the matching ES futures settlement F, time to expiry,
   Black-76 implied volatility per strike from settlements (discount with the EFFR or SOFR available
   that day; state which), ATM implied volatility, and the quality flags below.
3. **Monthly measures at month ends** (last CME trading date of each month, at settlement):
   - ATM implied volatility interpolated to 30 days;
   - **LJV**, the left jump tail variation of Bollerslev, Todorov and Xu (2015, JFE, "Tail risk
     premia and return predictability") as used by Rubin and Ruzzi (2020, working paper): from out-of-
     the-money put prices with strikes below F·exp(−3·σ_ATM·√τ), interpolated to 30 days. Implement
     the paper's estimator (cite the equation you use); if the paper's estimator cannot be built from
     settlement data, implement the closest documented version and say exactly what differs;
   - a simple 25-delta put skew (25-delta put IV minus ATM IV) at 30 days;
   - counts: strikes used, expiries used, and flags.
4. **Quality checks first** (report them): stale settlements (unchanged for many days while F moved),
   zero or minimum-tick settlements for deep out-of-the-money puts, put-call parity breaks between
   matched strikes, days with too few tail strikes (state the minimum you require and how a month
   without a valid LJV is handled: never filled with later data).
5. **Study extract** `scripts/study_extract_tail1.py` → `data/studies/tail1/`: a copy of
   `data/studies/carry1/` (ZT, ZF, ZN, ZB bars to 2022-12-31; desk cost table; GSW; EFFR) plus
   `es_tail/monthly.parquet` with month ends before 2023-01-01 only, plus `MANIFEST.json`. Add
   `[tail1]` to `configs/holdouts.toml` with the CARRY-1 dates (development 2010-06-07..2018-12-31,
   validation 2019-01-01..2022-12-31, holdout 2023-01-01..2026-11-20) and a prior-exposure comment
   (no equity-option-conditioned Treasury statistic was ever computed; XMOM-1 used ES returns).
   Reader `src/ustalpha/studies/tail1.py` (pattern: `src/ustalpha/studies/cycle1.py`) with
   `es_tail()` returning the monthly table; add a reader test to `tests/data/test_study_extract.py`.
6. **Report** `research/data_reports/es_option_tail.md`: sources, filters, the estimator, quality
   statistics (counts and shares only), coverage by year, and a plain-language paragraph. Aggregates
   only: no option or futures prices, no implied-volatility values per strike in any committed file;
   a by-year table of mean ATM IV and mean LJV is fine.

## Tests

Synthetic fixtures only (`tests/factors/` or `tests/options/`): Black-76 inversion round trip; the
LJV estimator on a synthetic surface with a known answer; the 30-day interpolation; the stale and
zero-settlement flags; the extract drops every month end on or after 2023-01-01.

## Where to write

`src/ustalpha/factors/` (an ES tail module, or a generalisation of `option_iv.py` that keeps the ZN
panel's output identical), `scripts/build_es_option_tail.py`, `scripts/study_extract_tail1.py`,
`src/ustalpha/studies/tail1.py`, `tests/**`, `configs/holdouts.toml` (the `[tail1]` section only),
`research/data_reports/es_option_tail.md`, `data/features/v1/es_option_tail/**`,
`data/studies/tail1/**`. Raw data is read-only. Never print or write the desk cost parameters.
Finish with `make format && make check`.
