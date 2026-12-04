# Brief: SUP-1 supply table and study extract (Codex, 2026-12-04)

Read `AGENTS.md`, `CONTRIBUTING.md`, `research/signals/PROCESS.md` (sections 2, 2b, 3, 8) and the
pre-registration `research/signals/SUP-1/README.md` (section 1 defines everything below). This is a
data job: build inputs, compute no strategy statistic, never correlate anything with futures returns,
and do not compute X or z (the studies do).

## Inputs (already fetched; read-only)

- `data/supply/mspd_market.csv` (`scripts/fetch_supply.py`): MSPD table 3 by CUSIP from 2001, USD
  millions (`security_class2_desc` is the CUSIP; check that for Notes and Bonds).
- `data/supply/soma_tsy.csv`: SOMA Treasury holdings by CUSIP, the last weekly as-of date of each
  month from 2003-07, par in USD; `securityType` NotesBonds, Bills, TIPS, FRNs.
- `data/macro/gdp.csv` (FRED `GDP`, quarterly SAAR, USD bn, latest vintage).
- The GSW curve through `ustalpha.data.gsw` (rows usable from `available_at`).

## Build (`src/ustalpha/factors/supply.py` + `scripts/build_supply.py`)

A monthly table, one row per MSPD month end e (2003-07 .. latest), with the publication time of each
input stated and tested:
1. `mspd_published`: the MSPD for month end e is usable from 16:00 New York on the fourth business
   day of the next month (state the rule; if Fiscal Data gives a publication date, use it instead).
2. For nominal Notes and Bonds outstanding at e: private par = MSPD outstanding − SOMA par of the same
   CUSIP on the last SOMA as-of date ≤ e (log CUSIPs held by SOMA but absent from MSPD, and SOMA par
   above outstanding; never negative private par). Modified duration of each security at e from its
   coupon and maturity, priced off the latest GSW zero curve usable at `mspd_published` (state
   day-count and coupon conventions; a security maturing within a month gets its time to maturity).
   The 10-year par duration from the GSW 10-year par yield at the same curve.
3. Columns: e, mspd_published, soma_asof, gsw_curve_date, n_securities, coupons_gross_par,
   coupons_private_par, tye_gross, tye_private (USD; Σ par × duration / 10-year par duration),
   bills_gross, bills_private (SOMA Bills netted), gdp_quarter, gdp_usd (the latest quarter usable at
   the decision after `mspd_published`: a quarter ending in month q is usable from the end of month
   q + 2), ratio_gross = tye_gross / gdp, ratio_private = tye_private / gdp.

## Extract (`scripts/study_extract_sup1.py` → `data/studies/sup1/`)

A copy of `data/studies/carry1/` plus `supply/monthly.parquet` with rows whose `mspd_published` is
before 2023-01-01, and `MANIFEST.json` (windows `[sup1]`, sources, spans, counts). Reader
`src/ustalpha/studies/sup1.py` (pattern: `src/ustalpha/studies/cycle1.py`, alias the CARRY-1 tables)
with `supply()`.

## Tests and report

- Synthetic fixtures: duration of a known bond against a closed form; SOMA netting (including a CUSIP
  held above outstanding); the publication rules; the extract cut; a reader test in
  `tests/data/test_study_extract.py`.
- `research/data_reports/sup1_supply.md`: sources, rules, reconciliation (the MSPD total of Notes
  plus Bonds against the table's own "Total Marketable" structure; SOMA NotesBonds total by year
  against the NY Fed's published total if available), coverage by year (counts and shares), and a
  plain-language paragraph. Aggregates only (USD bn by year end is fine: public data). No futures
  prices in any committed file.
- Add the build and extract scripts to `docs/SCRIPTS.md`.

## Where to write

`src/ustalpha/factors/supply.py`, `scripts/build_supply.py`, `scripts/study_extract_sup1.py`,
`src/ustalpha/studies/sup1.py`, `tests/**`, `docs/SCRIPTS.md`, `research/data_reports/sup1_supply.md`,
`data/features/v1/supply/**`, `data/studies/sup1/**`. Raw data is read-only. Never print or write the
desk cost parameters. Finish with `make format && make check`.
