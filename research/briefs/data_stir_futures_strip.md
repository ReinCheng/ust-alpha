# Brief: STIR futures strip (SR3, SR1, ZQ, Eurodollar) and Globex spread measurement (Codex, 2026-12-07)

Role: data engineering. **No returns analysis, no strategy, no backtest.** The owner confirmed on
2026-12-07 that the desk trades SOFR futures (SR3, SR1, e.g. SFRZ6) and Fed Funds futures (ZQ), and
cannot trade options. SOFR futures sleeves (calendar spreads, packs, bundles, flies, outrights at
daily-to-weekly horizons) need one point-in-time strip that every study reads, instead of each
study extracting its own. Output: the strip, its coverage report and a futures spread report. Read
`AGENTS.md`, `CONTRIBUTING.md` (2a) and `research/signals/PROCESS.md` before writing code.

## Inputs (local, read-only)

- `data/norm/v1/definition`, `statistics`, `ohlcv-1d`, `ohlcv-1m`, `trades` for futures roots
  `SR3`, `SR1`, `ZQ`, `GE` (Eurodollar). First take an inventory: which roots, contract families
  (quarterly, serial) and years each holds, which statistics types (settlement, open interest,
  cleared volume) are present, and whether bbo data exist for any STIR root.
- Contract facts in `research/lit/stir_options/README.md` and `grok/cards.md` apply to the
  futures too: one basis point is 0.01 index points (USD 25 per SR3 and Eurodollar contract,
  USD 41.67 per SR1, USD 41.67 per ZQ), and the 2023-04-14/17 Eurodollar-to-SOFR conversion.
  Where the data disagree with the cards, report it.
- Existing code that already reads these roots, to reuse rather than copy:
  `scripts/study_extract_zq1.py`, `scripts/study_extract_sep1.py`, `scripts/study_extract_fput1.py`,
  `src/ustalpha/data/swaps.py`, `src/ustalpha/data/positioning.py`, and the settlement ranking in
  `scripts/build_option_iv.py` (`MARKS_SQL`) with the review fixes in
  `research/data_reports/review_agy/OPTION_CHAIN_FIXES.md` and `OPTION_CHAIN_FIXES_REVIEW.md`. N5
  there applies here: symbols repeat every ten years, so every key carries the expiry year.

## What to build

1. `scripts/build_stir_strip.py` writing `data/features/v1/stir_strip/root=<root>/year=*/part.parquet`:
   one row per (trade_date, live outright contract) with `contract_key` (root, expiry year, month),
   `instrument_id`, reference period start and end (SR3: the IMM quarter it settles on; SR1 and ZQ:
   the calendar month), `last_trade_date`, the settlement and its flags (same ranking as the option
   chain), `available_at` (trade date + 41 h, as the option chain), open interest, cleared volume,
   `rate_pct = 100 - settle`, `position` (1 = front by last trade date among live quarterlies, 2,
   3, ...; serials flagged and numbered separately), the minimum price increment in force for that
   contract on that date (from the definition, not assumed), and `ed_conversion_seam` for Eurodollar
   contracts converted on 2023-04-17. Never link a Eurodollar key to an SR3 key.
2. `src/ustalpha/data/stir_strip.py`: loaders plus pure functions that build, from one trade
   date's quarterly settlements only, the constant-position structures in basis points: outright
   rate by position 1-16, calendar spreads (position i minus i+1, and the 1-year spreads i minus
   i+4), packs (mean of four consecutive quarterlies: whites 1-4, reds 5-8, greens 9-12, blues
   13-16), bundles (mean of the first n quarterlies, n = 4, 8, 12) and butterflies (i - 2(i+1) +
   (i+2), and pack flies whites - 2 reds + greens). Plus a daily-change helper that **only differences
   the same contract keys across two sessions** (so a roll never creates a jump), returning the
   change of each structure as the weighted sum of same-key changes. Known-answer tests for each:
   a hand-built two-session strip with a roll between the sessions, a missing settlement, a serial
   contract that must not enter the quarterly positions, and the seam.
3. **Roll rule.** Positions are re-ranked each session by `last_trade_date` among live quarterly
   contracts with a settlement. Report how many sessions per year the front changes and whether any
   session has a gap in positions 1-16 (missing contract or settlement).
4. **Eurodollar and SOFR history.** Keep GE and SR3 as separate roots. Additionally provide a
   helper that returns one "three-month STIR" change series with a declared source per session:
   GE changes through a switch date, SR3 changes after it, never a change across the switch. Choose
   the switch date from the data as the first session after which SR3 cleared volume in positions
   1-8 exceeds GE's on 20 consecutive sessions, and report it (and the volume crossover by position).
   No level series is spliced.
5. **Coverage report** `research/data_reports/stir_strip.md`: per root and year: sessions, live
   contracts, duplicate keys (must be zero), settlement-flag mix, sessions with a gap in positions
   1-8 and 1-16, median open interest and cleared volume by position, front-roll count, tick-size
   regimes found in the definition (with dates), and the switch date of step 4. **Aggregates only:
   no prices, rates or price levels by row or by date, and no return, change or volatility
   statistics of any kind** (those belong to the studies and their pre-registrations).
6. **Futures spread measurement.** From Globex `trades` with aggressor side for SR3, SR1 and ZQ
   (2025-11-30 onward), estimate the effective half-spread by contract position with the paired
   estimator of `scripts/measure_option_spreads.py` (consecutive opposite-side trades in one
   contract within 60 s; for futures no delta term), in ticks of the increment in force and in bp,
   with trade-size buckets. Also report, from `definition` and `trades`, whether listed calendar
   spreads and packs/bundles trade as their own instruments in our files and how many trades they
   carry by position. Write `research/data_reports/stir_futures_spreads.md` (aggregates only).
   Keep the Treasury option output of `measure_option_spreads.py` unchanged if you generalise it.

## Rules

- Point in time: nothing in the strip may use a publication later than its `available_at`.
- Paths you may write: `scripts/build_stir_strip.py`, `scripts/measure_stir_spreads.py` (or the
  generalised `scripts/measure_option_spreads.py`), `src/ustalpha/data/**`, `tests/**`,
  `research/data_reports/stir_strip.md`, `research/data_reports/stir_futures_spreads.md`,
  `RUN_NOTES.md`. Run the build against the main data directory (`USTALPHA_DATA_DIR`), write under
  `data/features/v1/stir_strip` only, and never touch other data.
- Declared holdouts (`configs/holdouts.toml`, e.g. `[zq1]`, `[sep1]`, `[fput1]`) cover STIR dates.
  Building the strip and counting rows is allowed; computing any return, change statistic or signal
  on it is not.
- `make format && make check` must pass. Write a short `RUN_NOTES.md` at the worktree root: what you
  built, row counts, the switch date, every place the data disagreed with the cards, open questions.
- No web access needed; no accounts, no downloads, no commits (Claude commits).
