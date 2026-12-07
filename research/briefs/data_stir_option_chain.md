# Brief: STIR option settlement chain and Globex spread measurement (Codex, 2026-12-07)

Role: data engineering. **No option P&L, no strategy, no backtest.** Output is a point-in-time
settlement chain for Eurodollar and SOFR futures options, a coverage report, and a spread report,
so that a later pre-registration (VRP-2, a delta-hedged short-volatility rule on SOFR options) can be
written on known data.

> **On hold (2026-12-07).** The desk cannot trade options on futures, SOFR options included, so VRP-2 is dropped. This brief is kept for a later build only if a futures signal needs option-implied inputs (implied volatility, skew, event-implied moves). Read `AGENTS.md`, `CONTRIBUTING.md` (2a), `research/signals/PROCESS.md`
before writing code.

## Inputs (local, read-only)

- `data/norm/v1/definition`, `statistics`, `trades` for roots `GE`, `GE0`, `GE2`-`GE5` (Eurodollar
  options and mid-curves, 2010-2023), `SR3`, `S0`, `S2`-`S5` (SOFR options and mid-curves), `SR1`.
  First take an inventory: which option roots, families (quarterly, serial, mid-curve, weekly) and
  years each root holds, and which futures roots hold the underlying marks.
- Contract facts: `research/lit/stir_options/README.md` and `grok/cards.md` (expiry clocks, the
  2023 seam, tick grid, settlement method). Where the data disagree with the cards, report it.
- The Treasury option chain as the pattern to copy: `scripts/build_option_chain.py`,
  `scripts/build_option_iv.py` (the settlement ranking `MARKS_SQL`),
  `src/ustalpha/data/option_chain.py`, `src/ustalpha/data/option_chain_coverage.py`,
  `research/data_reports/option_chain.md` and the review fixes
  `research/data_reports/review_agy/OPTION_CHAIN_FIXES.md` (F1-F11 and the decade series cycle).
  Every one of those fixes applies here too.

## What to build

1. `scripts/build_stir_option_chain.py` writing
   `data/features/v1/stir_option_chain/root=<option root>/year=*/part.parquet`: one row per
   (trade_date, live contract), same columns as the Treasury chain where they apply
   (`contract_key`, `available_at`, settlement and its flags, `unchanged_from_prev`,
   `future_settle_px` of the **underlying futures named by the definition** (`underlying_id`), open
   interest, cleared volume, `calendar_dte`, `time_to_expiry_days`, `intrinsic_px`, `delta_source`).
   Reuse the shared code; generalise it rather than copy it.
2. **Normal (Bachelier) model**, not Black-76: implied normal volatility in basis points a year
   (`iv_bp_ann`) and a signed undiscounted futures delta, on index prices (100 minus rate). Put the
   pricing and inversion functions in `src/ustalpha/factors/` with known-answer tests (put-call
   parity, a textbook value, the zero-vol and deep in-the-money limits, round trip). Same 3% flat
   discount and the same IV window (1 calendar day to 120 days) as the Treasury chain, unless the
   inventory shows a reason to differ (say so).
3. **Expiry clocks.** Eurodollar quarterly options expire with their futures (11:00 London);
   SOFR options of every family and Eurodollar serials and mid-curves expire on the Friday before the
   third Wednesday. Take `expiry_at` from the definition and check it against those rules; report every
   mismatch. A SOFR quarterly option's underlying futures does **not** expire on the option expiry.
4. **Mid-curves.** Map each mid-curve option to its underlying through the definition, never by
   symbol (`GE0` in our files may be `E0` in CME documents). Report the months-forward of each
   mid-curve root as observed in the data.
5. **The 2023 seam.** Add a boolean `ed_conversion_seam` for Eurodollar contracts converted to SOFR
   for trade date 2023-04-17 (Eurodollar futures and options September 2023 onward and the
   mid-curves). The chain never links a Eurodollar `contract_key` to an SR3 one. Report how the data
   show the conversion (do converted contracts stop on 2023-04-14? do May/June 2023 run to expiry?).
6. **Coverage report** `research/data_reports/stir_option_chain.md` in the style of
   `option_chain.md`: rows, keys, duplicates (must be zero), settlement-flag mix by year,
   theoretical share, sessions without futures marks, and for each root and family the share of
   expiries with a complete at-the-money path from 30 to 5 days, plus median open interest and
   volume at the money and at 20 delta (|delta| 0.12-0.25) by year. Aggregates only: no per-row
   prices or price levels.
7. **Spread measurement for SOFR options.** Generalise `scripts/measure_option_spreads.py` (keep its
   Treasury output unchanged) to SR3 and S0 trades (2025-11-30 onward) with the Bachelier model and
   the right tick per date and expiry group (0.0025 or 0.005, the 2025-09-22 change), and append a
   SOFR section to `research/data_reports/option_spreads.md` (or a sibling report). Underlying mid:
   the SR3 futures from `bbo-1s` if held, else the last SR3 futures trade, and say which.

## Rules

- Point in time: `available_at` exactly as the Treasury chain (trade date + 41 h); nothing in the
  chain may use a later publication.
- Paths you may write: `scripts/build_stir_option_chain.py`, `scripts/measure_option_spreads.py`,
  `src/ustalpha/data/**`, `src/ustalpha/factors/**`, `tests/**`,
  `research/data_reports/stir_option_chain.md`, `research/data_reports/option_spreads.md`.
  Run the build against the main data directory (`USTALPHA_DATA_DIR`), write the chain under
  `data/features/v1/stir_option_chain` only, and never touch other data.
- `make format && make check` must pass. Write a short `RUN_NOTES.md` at the worktree root: what you
  built, row counts, every place the data disagreed with the cards, open questions.
- No web access needed; no accounts, no downloads, no commits (Claude commits).
