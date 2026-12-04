# Brief: COI-1 and VVR-1 study extracts (Codex, 2026-12-04)

Read `AGENTS.md`, `CONTRIBUTING.md`, `research/signals/PROCESS.md` (sections 2, 2b, 3, 8) and the two
pre-registrations `research/signals/COI-1/README.md` and `research/signals/VVR-1/README.md`. This is
a data job: build inputs, compute no strategy statistic. Do not correlate anything with Treasury
returns, and do not compute the signals (g, z, VVR, S): the studies do that.

## COI-1 extract (`scripts/study_extract_coi1.py` → `data/studies/coi1/`)

1. A copy of `data/studies/carry1/` (unchanged).
2. `cot/monthly_oi.parquet`: for each month-end decision (15:00 New York on the last CME trading
   session of the month, 1990-01 .. 2022-12) and each root in COI-1 section 1.3 plus ZT, ZF, ZN, ZB,
   UB: the open interest of the latest CFTC legacy futures-only report RELEASED before the decision
   (report date = Tuesday; release = the Friday after at 15:30 New York; use the CFTC's published
   release schedule if one is in the data, else Tuesday + 3 days, moved later by holidays where the
   CFTC moved them: state what you did and test it), with columns decision time (UTC), root, code,
   report date, release time, open interest. Input: `data/cftc/cot_legacy_futures.csv` (from
   `scripts/fetch_cftc_cot.py`; already fetched). Codes: CL 067651, HO 022651, RB 111659, NG 023651,
   GC 088691, SI 084691, HG 085692, PL 076651, PA 075651, ZC 002602, ZS 005602, ZW 001602,
   KE 001612, ZL 007601, ZM 026603, ZO 004603, LE 057642, HE 054642, GF 061641, ZT 042601,
   ZF 044601, ZN 043602, ZB 020601, UB 020604. Verify each against the market name; where a root's
   CFTC history starts late (grains 1998, RB 2006, HE 1996), look for a predecessor code that the
   CFTC names as the same contract and join it only if it is the same contract (list every join and
   every refusal in the report).
3. `cme/daily_oi.parquet`: per root and CME trade date 2010-06-07 .. 2022-12-31, total open interest
   over all outright expiries from `data/norm/v1/statistics` with its publication time (`store`'s
   conventions: OI for trade date d prints the next morning), so a study can apply `stats_asof`
   logic; plus counts of expiries.
4. `cme/month_end_marks.parquet`: per commodity root and month-end decision 2010-06 .. 2022-12, the
   front contract's 14:59 New York bar close (fallback 14:00-14:59 per `PROCESS.md` 2b C1; front by
   the store's volume rule; record the symbol) for the 12-month commodity return benchmark. Prices are
   local data only (never committed).
5. `MANIFEST.json` (windows from `[coi1]`, sources, roots, codes, joins, spans) and reader
   `src/ustalpha/studies/coi1.py` (pattern: `src/ustalpha/studies/cycle1.py`, alias the CARRY-1
   tables) with `monthly_oi()`, `daily_oi()`, `month_end_marks()`.

## VVR-1 extract (`scripts/study_extract_vvr1.py` → `data/studies/vvr1/`)

1. A copy of `data/studies/carry1/` (unchanged).
2. `equity/daily.parquet`: per root in ES, MES, NQ, YM (and RTY if `data/norm/v1/ohlcv-1m` holds
   it; say which) and CME equity session (18:00 New York the evening before to 17:00), 2010-06-07 ..
   2022-12-31: session date, front symbol (the store's volume-based front), the front's 15:59 bar
   close and the previous session's 15:59 close of the SAME contract (so a return never crosses a
   roll), contracts traded over the session summed over all outright expiries (calendar spreads
   excluded), and the contract multiplier (ES 50, MES 5, NQ 20, YM 5, RTY 50). Flag sessions with
   missing 15:59 bars (fallback: the last bar 15:00-15:59, flagged) and holiday-shortened sessions.
3. `MANIFEST.json` and reader `src/ustalpha/studies/vvr1.py` with `equity_daily(root)`.

## Both

- Add a reader test for each to `tests/data/test_study_extract.py` (pattern of the cycle1 test) and
  synthetic-fixture tests for the release-time rule and the "no row after 2022-12-31" cut
  (`tests/data/` or `tests/scripts/`).
- Report `research/data_reports/coi1_vvr1_extracts.md`: sources, rules, joins, coverage by root and
  year (row counts, first and last dates, missing shares), and a plain-language paragraph. Counts and
  shares only: no open interest, prices or volumes in any committed file.
- Add rows for both scripts to `docs/SCRIPTS.md` (the "study extracts" table).

## Where to write

`scripts/study_extract_coi1.py`, `scripts/study_extract_vvr1.py`, `src/ustalpha/studies/coi1.py`,
`src/ustalpha/studies/vvr1.py`, `tests/**`, `docs/SCRIPTS.md`,
`research/data_reports/coi1_vvr1_extracts.md`, `data/studies/coi1/**`, `data/studies/vvr1/**`. Raw
data is read-only. Never print or write the desk cost parameters. Finish with
`make format && make check`.
